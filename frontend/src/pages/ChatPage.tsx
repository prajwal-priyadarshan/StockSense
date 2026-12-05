import { useEffect, useRef, useState, type KeyboardEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { apiFetch, ApiError } from "../lib/apiClient";
import { ChatText } from "../components/chat/ChatText";
import { setChatQuota } from "../queries/useChatQuota";
import { sseFetch } from "../lib/sseFetch";
import { copy } from "../copy";
import { DEMO_MODE } from "../lib/demoMode";
import type { ChatSessionCreated, StartedAnalysis } from "../types/api";
import { Link } from "react-router-dom";

/** Questions the chat can answer, one per kind of thing it knows. They fill the box; the user sends. */
const [FIRST, SECOND, THIRD] = DEMO_MODE ? ["DEMOBANK", "DEMOTECH", "DEMOSTEEL"] : ["RELIANCE", "TCS", "INFY"];
const STARTERS = [
  "Which stocks lean towards re-rating at the 1 day horizon?",
  `What is the belief for ${FIRST} at 5 days?`,
  `Analyse ${SECOND}`,
  `What does the news agent say about ${SECOND}?`,
  `Compare ${SECOND} and ${THIRD}`,
  "How well calibrated is the model?",
];

interface Message {
  role: "user" | "assistant";
  content: string;
  source?: string;
  facts?: string[];
  /** Why the plain facts are shown instead of a model answer, or a note about the data's age. */
  reasons?: string[];
  /** A deep analysis this message started. */
  analysis?: StartedAnalysis | null;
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
            const payload = JSON.parse(evt.data) as {
              source: string;
              reasons?: string[];
              facts: string[];
              analysis?: StartedAnalysis | null;
            };
            setMessages((m) => {
              const next = [...m];
              const last = next[next.length - 1];
              next[next.length - 1] = {
                ...last,
                source: payload.source,
                facts: payload.facts,
                reasons: payload.reasons ?? [],
                analysis: payload.analysis,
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
    <div className="chat">
      <div className="chat-log" aria-live="polite">
        {messages.length === 0 && (
          <div className="chat-empty">
            <p className="muted">Ask about a symbol's belief, forecast, evidence or the screener.</p>
            <div className="starters">
              {STARTERS.map((question) => (
                <button
                  key={question}
                  type="button"
                  data-starter=""
                  disabled={!sessionId}
                  onClick={() => {
                    setDraft(question);
                    boxRef.current?.focus();
                  }}
                >
                  {question}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} data-role={m.role} className={`turn turn--${m.role}`}>
            <div className={`bubble bubble--${m.role}`}>
              {m.role === "assistant" && m.content ? (
                <ChatText text={m.content} facts={m.facts} />
              ) : (
                <p style={{ margin: 0, whiteSpace: "pre-wrap" }}>
                  {m.content || (sending && i === messages.length - 1 ? "…" : "")}
                </p>
              )}
              {m.analysis && (
                <p>
                  <Link to={`/stocks/${m.analysis.symbol}/analysis?run=${encodeURIComponent(m.analysis.workflow_id)}`}>
                    Follow the analysis of {m.analysis.symbol}
                  </Link>
                </p>
              )}
              {m.source && (
                <p className="chat-meta">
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
        className="chat-form"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          ref={boxRef}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={!sessionId || sending}
          placeholder="Ask a question…"
          rows={2}
        />
        <button type="submit" className="btn-cta" disabled={!sessionId || sending || !draft.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
