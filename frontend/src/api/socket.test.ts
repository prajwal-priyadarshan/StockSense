import { describe, expect, it } from "vitest";
import { backoffDelay, HIDDEN_CLOSE_MS, LiveSocket, MAX_BACKOFF_MS, type SocketLike } from "./socket";

class FakeSocket implements SocketLike {
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  sent: unknown[] = [];
  closed = false;
  send(data: string) {
    this.sent.push(JSON.parse(data));
  }
  close() {
    this.closed = true;
    this.onclose?.();
  }
  emit(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) });
  }
}

function setup() {
  const sockets: FakeSocket[] = [];
  const timers: { fn: () => void; ms: number; live: boolean }[] = [];
  const resyncs: number[] = [];
  const messages: unknown[] = [];
  const live = new LiveSocket({
    url: "ws://test",
    onMessage: (m) => messages.push(m),
    onResync: () => resyncs.push(1),
    createSocket: () => {
      const s = new FakeSocket();
      sockets.push(s);
      return s;
    },
    random: () => 0,
    setTimer: (fn, ms) => {
      timers.push({ fn, ms, live: true });
      return timers.length - 1;
    },
    clearTimer: (h) => {
      timers[h as number].live = false;
    },
  });
  return { live, sockets, timers, resyncs, messages };
}
const fire = (t: { fn: () => void; live: boolean }) => t.live && t.fn();

describe("LiveSocket", () => {
  it("subscribes on open and applies channel changes while open", () => {
    const { live, sockets } = setup();
    live.setChannels(["live:INFY", "live:TCS"]);
    live.start();
    sockets[0].onopen?.();
    expect(sockets[0].sent[0]).toMatchObject({ type: "subscribe", channels: ["live:INFY", "live:TCS"] });
    live.setChannels(["live:TCS", "live:SBIN"]);
    expect(sockets[0].sent[1]).toMatchObject({ type: "subscribe", channels: ["live:SBIN"] });
    expect(sockets[0].sent[2]).toEqual({ type: "unsubscribe", channels: ["live:INFY"] });
  });

  it("passes messages through and asks for a snapshot on a sequence gap", () => {
    const { live, sockets, resyncs, messages } = setup();
    live.start();
    sockets[0].onopen?.();
    sockets[0].emit({ type: "quote", seq: 1, symbol: "INFY" });
    sockets[0].emit({ type: "quote", seq: 2, symbol: "INFY" });
    expect(resyncs).toHaveLength(0);
    sockets[0].emit({ type: "quote", seq: 5, symbol: "INFY" }); // 3 and 4 missed
    expect(resyncs).toHaveLength(1);
    expect(messages).toHaveLength(3);
  });

  it("resyncs when the server says so", () => {
    const { live, sockets, resyncs } = setup();
    live.start();
    sockets[0].emit({ type: "resync_required", seq: 0 });
    expect(resyncs).toHaveLength(1);
  });

  it("reconnects with growing, capped backoff and resubscribes with the last seq", () => {
    const { live, sockets, timers, resyncs } = setup();
    live.setChannels(["live:INFY"]);
    live.start();
    sockets[0].onopen?.();
    sockets[0].emit({ type: "quote", seq: 7, symbol: "INFY" });
    sockets[0].close();
    expect(timers[0].ms).toBeLessThanOrEqual(500);
    fire(timers[0]);
    expect(sockets).toHaveLength(2);
    expect(resyncs).toHaveLength(1); // a reconnect always refetches
    sockets[1].onopen?.();
    expect(sockets[1].sent[0]).toMatchObject({ type: "subscribe", last_seq: 7 });
    expect(backoffDelay(30, () => 1)).toBe(MAX_BACKOFF_MS);
    expect(backoffDelay(3, () => 0)).toBeLessThan(backoffDelay(3, () => 1));
  });

  it("closes after a minute hidden and reopens with a fresh snapshot on focus", () => {
    const { live, sockets, timers, resyncs } = setup();
    live.start();
    sockets[0].onopen?.();
    live.setVisible(false);
    expect(timers[0].ms).toBe(HIDDEN_CLOSE_MS);
    fire(timers[0]);
    expect(sockets[0].closed).toBe(true);
    live.setVisible(true);
    expect(sockets).toHaveLength(2);
    expect(resyncs.length).toBeGreaterThan(0);
  });

  it("a quick tab switch keeps the connection", () => {
    const { live, sockets, timers } = setup();
    live.start();
    sockets[0].onopen?.();
    live.setVisible(false);
    live.setVisible(true);
    expect(timers[0].live).toBe(false);
    expect(sockets[0].closed).toBe(false);
  });

  it("stop closes and never reconnects", () => {
    const { live, sockets, timers } = setup();
    live.start();
    live.stop();
    expect(sockets[0].closed).toBe(true);
    expect(timers.filter((t) => t.live)).toHaveLength(0);
  });
});
