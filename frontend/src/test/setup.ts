import "@testing-library/jest-dom/vitest";

/**
 * Unit tests must not touch the network. Pages that open the live feed (the dashboard) would
 * otherwise connect to a real push service on ws://localhost:8003 whenever one is running on the
 * developer's machine, and the test runtime then raises an unhandled error even though every test
 * passes. This socket never connects; tests that exercise the feed inject their own (see
 * `api/socket.test.ts`).
 */
class InertWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  readonly url: string;
  readyState = InertWebSocket.CONNECTING;
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(url: string) {
    this.url = url;
  }

  send(): void {}

  close(): void {
    this.readyState = InertWebSocket.CLOSED;
  }
}

globalThis.WebSocket = InertWebSocket as unknown as typeof WebSocket;

// jsdom does not implement scrolling; pages that scroll a new message into view would throw.
Element.prototype.scrollIntoView = function scrollIntoView(): void {};
