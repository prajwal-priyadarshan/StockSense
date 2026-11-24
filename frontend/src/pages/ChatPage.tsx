import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "../lib/apiClient";
import { ChatText } from "../components/chat/ChatText";
import { setChatQuota } from "../queries/useChatQuota";
import { sseFetch } from "../lib/sseFetch";
import { copy } from "../copy";
import type { ChatSessionCreated } from "../types/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  source?: string;
  facts?: string[];
  /** Why the plain facts are shown instead of a model answer, or a note about the data's age. */
  reasons?: string[];
}

/**
 * UI-SPEC §6.5 Chat. `POST /v1/chat/sessions` then `POST /v1/chat/sessions/{id}/messages`
 * (`services/gateway/.../routers/chat.py`), the latter streaming SSE `route`/`token`/`done`
 * events. There is no `GET` to list a session's prior messages, so history only exists for the
 * life of this tab. There is no chat-quota endpoint, but the stream carries a `quota` event with
 * what is left today; it is published to the query cache and shown in the sidebar.
 *
 * The single pane here covers the spec's "one pane on mobile" case; the two-pane citation layout
 * (clicking `[1]` scrolls a right-hand evidence pane) is not built - citations are not yet
 * markers in the streamed text, they are a flat `facts` list on the `done` event, so that
 * interaction has nothing to drive it yet.
 */
export function ChatPage() {
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const bottomRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLTextAreaElement>(null);
  const queryClient = useQueryClient();

  useEffect(() => {
    apiFetch<ChatSessionCreated>("/v1/chat/sessions", { method: "POST" })
      .then((r) => setSessionId(r.session_id))
      .catch((err) => setSessionError(err instanceof ApiError ? err.detail : copy.unexpectedError("n/a")));
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // The box is disabled while an answer streams, which drops focus; give it back so the next
  // question can be typed straight away.
  useEffect(() => {
    if (sessionId && !sending) boxRef.current?.focus();
  }, [sessionId, sending]);

  async function send() {
    if (!sessionId || !draft.trim() || sending) return;
    const content = draft.trim();
    setDraft("");
    setMessages((m) => [...m, { role: "user", content }]);
    setMessages((m) => [...m, { role: "assistant", content: "" }]);
    setSending(true);
    try {
      await sseFetch(
        `/v1/chat/sessions/${sessionId}/messages`,
        { method: "POST", body: JSON.stringify({ content }) },
        (evt) => {
          if (evt.event === "token") {
            const payload = JSON.parse(evt.data) as { text: string };
            setMessages((m) => {
              const next = [...m];
              const last = next[next.length - 1];
              next[next.length - 1] = { ...last, content: last.content + payload.text };
              return next;
            });
          } else if (evt.event === "quota") {
            const payload = JSON.parse(evt.data) as { limit: number; remaining: number };
            setChatQuota(queryClient, { limit: payload.limit, remaining: payload.remaining });
          } else if (evt.event === "done") {
            const payload = JSON.parse(evt.data) as { source: string; reasons?: string[]; facts: string[] };
            setMessages((m) => {
              const next = [...m];
              const last = next[next.length - 1];
              next[next.length - 1] = {
                ...last,
                source: payload.source,
                facts: payload.facts,
                reasons: payload.reasons ?? [],
              };
              return next;
            });
          }
        },
      );
    } catch (err) {
      const message = err instanceof Error ? err.message : copy.unexpectedError("n/a");
      // Put the error where the answer was going to be, instead of leaving an empty bubble above it.
      setMessages((m) => {
        const next = [...m];
        const last = next[next.length - 1];
        if (last && last.role === "assistant" && !last.content) {
          next[next.length - 1] = { ...last, content: message };
          return next;
        }
        return [...next, { role: "assistant", content: message }];
      });
    } finally {
      setSending(false);
    }
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  if (sessionError) {
    return (
      <p role="alert" className="down">
        {sessionError}
      </p>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%", maxHeight: "calc(100vh - 120px)" }}>
      <div style={{ flex: 1, overflow: "auto", display: "flex", flexDirection: "column", gap: "var(--s-3)" }} aria-live="polite">
        {messages.length === 0 && <p className="muted">Ask about a symbol's belief, forecast, evidence or the screener.</p>}
        {messages.map((m, i) => (
          <div key={i} data-role={m.role} style={{ textAlign: m.role === "user" ? "right" : "left" }}>
            <div
              style={{
                display: "inline-block",
                maxWidth: "70%",
                padding: "var(--s-2) var(--s-3)",
                border: m.role === "assistant" ? "var(--border-w) solid var(--border)" : "none",
                borderRadius: "var(--radius)",
                background: m.role === "user" ? "var(--bg-subtle)" : "transparent",
              }}
            >
              {m.role === "assistant" && m.content ? (
                <ChatText text={m.content} facts={m.facts} />
              ) : (
                <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>
                  {m.content || (sending && i === messages.length - 1 ? "…" : "")}
                </p>
              )}
              {m.source && (
                <p className="muted" style={{ margin: "var(--s-1) 0 0", fontSize: "var(--fs-xs)" }}>
                  source: {m.source}
                  {m.source === "template" && m.reasons && m.reasons.length > 0 && (
                    <>
                      {" "}
                      &middot; the model's answer was not used ({m.reasons.join("; ")})
                    </>
                  )}
                </p>
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
        style={{ display: "flex", gap: "var(--s-2)", marginTop: "var(--s-3)" }}
      >
        <textarea
          ref={boxRef}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!sessionId || sending}
          placeholder="Ask a question…"
          rows={2}
          style={{
            flex: 1,
            resize: "vertical",
            padding: "var(--s-2)",
            border: "var(--border-w) solid var(--border-strong)",
            borderRadius: "var(--radius)",
            background: "var(--bg)",
            color: "var(--text)",
          }}
        />
        <button type="submit" disabled={!sessionId || sending || !draft.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
