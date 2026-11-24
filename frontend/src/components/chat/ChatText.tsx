import type { ReactNode } from "react";

/**
 * Chat answer text. The model writes light markdown (bold, bullets, numbered points) and cites the
 * facts it used as [F1] or 【F1】; the plain-template fallback is one run-on line of facts, each ending
 * in its citation. Both used to be shown raw. This renders them as React elements only, never as
 * HTML, so nothing the model writes can become markup. No markdown library is added for it: the
 * answers use a small, fixed subset.
 */

type Block =
  | { kind: "p"; text: string }
  | { kind: "ul"; items: string[] }
  | { kind: "ol"; items: string[]; start: number };

const CITATION = /[[【]F(\d+)[\]】]/g;
const BULLET = /^\s*[*•-]\s+(.*\S)\s*$/;
const NUMBERED = /^\s*(\d{1,2})[.)]\s+(.*\S)\s*$/;
// An inline token: **bold**, or one citation marker in either bracket style.
const INLINE = /(\*\*[^*]+?\*\*|[[【]F\d+[\]】])/g;

/** A template answer: no line breaks, and a citation closes each fact. One line per fact. */
function splitCitedFacts(text: string): string[] | null {
  if (text.includes("\n")) return null;
  const parts = text.match(/.+?(?:[[【]F\d+[\]】]\s*)+/g);
  if (!parts || parts.length < 2) return null;
  const rest = text.slice(parts.join("").length).trim();
  return [...parts.map((p) => p.trim()), ...(rest ? [rest] : [])];
}

export function parseBlocks(text: string): Block[] {
  const facts = splitCitedFacts(text.trim());
  if (facts) return [{ kind: "ul", items: facts }];

  const blocks: Block[] = [];
  let paragraph: string[] = [];
  let list: Extract<Block, { kind: "ul" | "ol" }> | null = null;

  const flushParagraph = () => {
    if (paragraph.length) blocks.push({ kind: "p", text: paragraph.join(" ") });
    paragraph = [];
  };
  const flushList = () => {
    if (list) blocks.push(list);
    list = null;
  };

  for (const line of text.split("\n")) {
    const bullet = BULLET.exec(line);
    const numbered = bullet ? null : NUMBERED.exec(line);
    if (bullet || numbered) {
      flushParagraph();
      const kind = bullet ? "ul" : "ol";
      if (list && list.kind !== kind) flushList();
      // A numbered point keeps its own number even when bullets under the previous point ended
      // the list, so "1. ... 2. ... 3." reads that way instead of "1." three times.
      list = list ?? (kind === "ul" ? { kind, items: [] } : { kind, items: [], start: Number(numbered![1]) });
      list.items.push(bullet ? bullet[1] : numbered![2]);
    } else if (!line.trim()) {
      flushParagraph();
      flushList();
    } else {
      flushList();
      paragraph.push(line.trim());
    }
  }
  flushParagraph();
  flushList();
  return blocks;
}

function renderInline(text: string, facts: string[] | undefined): ReactNode[] {
  return text
    .split(INLINE)
    .filter((part) => part !== "")
    .map((part, i) => {
      if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
        return <strong key={i}>{part.slice(2, -2)}</strong>;
      }
      const cited = new RegExp(CITATION.source).exec(part);
      if (cited && cited[0] === part) {
        const n = Number(cited[1]);
        return (
          <sup
            key={i}
            title={facts?.[n - 1]}
            style={{ marginLeft: 2, fontSize: "var(--fs-xs)", color: "var(--text-muted)", cursor: "help" }}
          >
            F{n}
          </sup>
        );
      }
      return part;
    });
}

export function ChatText({ text, facts }: { text: string; facts?: string[] }) {
  const blocks = parseBlocks(text);
  const listStyle = { margin: "var(--s-1) 0", paddingLeft: "var(--s-4)" };
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--s-2)" }}>
      {blocks.map((block, i) => {
        if (block.kind === "p") {
          return (
            <p key={i} style={{ margin: 0 }}>
              {renderInline(block.text, facts)}
            </p>
          );
        }
        const items = block.items.map((item, j) => <li key={j}>{renderInline(item, facts)}</li>);
        return block.kind === "ol" ? (
          <ol key={i} start={block.start} style={listStyle}>
            {items}
          </ol>
        ) : (
          <ul key={i} style={listStyle}>
            {items}
          </ul>
        );
      })}
    </div>
  );
}
