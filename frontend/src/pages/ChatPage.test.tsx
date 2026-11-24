import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ChatPage } from "./ChatPage";

type SseEvent = [event: string, data: unknown];

function sseBody(events: SseEvent[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const [event, data] of events) {
        controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
      }
      controller.close();
    },
  });
}

/** Routes the two chat calls: opening a session, then posting a message that streams `reply`. */
function mockChat(reply: SseEvent[] | { fail: number }) {
  globalThis.fetch = vi.fn().mockImplementation((url: string) => {
    if (String(url).endsWith("/v1/chat/sessions")) {
      return Promise.resolve({ ok: true, status: 201, json: () => Promise.resolve({ session_id: "s1" }) });
    }
    if ("fail" in reply) {
      return Promise.resolve({ ok: false, status: reply.fail, body: null });
    }
    return Promise.resolve({ ok: true, status: 200, body: sseBody(reply) });
  }) as unknown as typeof fetch;
}

function renderChat(queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })) {
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <ChatPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return queryClient;
}

async function ask(question: string) {
  const box = await screen.findByPlaceholderText("Ask a question…");
  await waitFor(() => expect(box).not.toBeDisabled());
  fireEvent.change(box, { target: { value: question } });
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
}

describe("ChatPage", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("offers starter questions that fill the box without sending anything", async () => {
    mockChat([["done", { source: "template", reasons: [], facts: [] }]]);
    renderChat();
    const box = await screen.findByPlaceholderText("Ask a question…");
    await waitFor(() => expect(box).not.toBeDisabled());
    const starters = screen.getAllByRole("button").filter((b) => b.getAttribute("data-starter") !== null);
    expect(starters.length).toBeGreaterThanOrEqual(3);
    fireEvent.click(starters[0]);
    expect(box).toHaveValue(starters[0].textContent);
    // Nothing was sent: only the session was opened.
    const urls = (globalThis.fetch as unknown as ReturnType<typeof vi.fn>).mock.calls.map((c) => String(c[0]));
    expect(urls.some((u) => u.includes("/messages"))).toBe(false);
  });

  it("hides the starters once a conversation has begun", async () => {
    mockChat([
      ["token", { text: "Done." }],
      ["done", { source: "template", reasons: [], facts: [] }],
    ]);
    renderChat();
    await ask("hi");
    await screen.findByText("Done.");
    expect(document.querySelector("[data-starter]")).toBeNull();
  });

  it("renders the model's markdown and citations instead of showing them raw", async () => {
    mockChat([
      ["route", { intent: "belief" }],
      ["token", { text: "A **14 %** chance of a re-rating【F1】." }],
      ["done", { source: "llm", reasons: [], facts: ["rerate 14%"] }],
    ]);
    renderChat();
    await ask("belief for RELIANCE?");
    expect((await screen.findByText("14 %")).tagName).toBe("STRONG");
    expect(document.body.textContent).not.toContain("**");
    expect(screen.getByText("F1")).toHaveAttribute("title", "rerate 14%");
  });

  it("replaces the empty placeholder with the error when the stream fails", async () => {
    mockChat({ fail: 500 });
    renderChat();
    await ask("hello");
    expect(await screen.findByText(/stream failed \(500\)/i)).toBeInTheDocument();
    // One answer bubble for the one question: no leftover empty bubble above the error.
    expect(screen.queryByText("…")).not.toBeInTheDocument();
    const bubbles = document.querySelectorAll("[data-role='assistant']");
    expect(bubbles).toHaveLength(1);
  });

  it("says why the plain facts are shown when the model's answer was not used", async () => {
    mockChat([
      ["token", { text: "TCS over 5 sessions: re-rating probability 14%. [F1]" }],
      ["done", { source: "template", reasons: ["unsupported number 9"], facts: ["x"] }],
    ]);
    renderChat();
    await ask("TCS?");
    expect(await screen.findByText(/model's answer was not used/i)).toBeInTheDocument();
    expect(screen.getByText(/unsupported number 9/i)).toBeInTheDocument();
  });

  it("puts the cursor back in the box after an answer so the next question can be typed", async () => {
    mockChat([
      ["token", { text: "Done." }],
      ["done", { source: "template", reasons: [], facts: [] }],
    ]);
    renderChat();
    await ask("hi");
    await screen.findByText("Done.");
    const box = screen.getByPlaceholderText("Ask a question…");
    await waitFor(() => expect(box).toHaveFocus());
  });

  it("publishes the remaining chat turns so the sidebar can show them", async () => {
    mockChat([
      ["token", { text: "Ok." }],
      ["quota", { dimension: "chat_turns", limit: 20, remaining: 17 }],
      ["done", { source: "template", reasons: [], facts: [] }],
    ]);
    const queryClient = renderChat();
    await ask("hi");
    await waitFor(() =>
      expect(queryClient.getQueryData(["chat-quota"])).toEqual({ limit: 20, remaining: 17 }),
    );
  });
});
