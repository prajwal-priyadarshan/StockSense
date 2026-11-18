/**
 * The live feed client (UI-SPEC §9, REMAINING-WORK J-13 to J-17).
 *
 * One WebSocket per tab, opened only after the first snapshot has loaded. It subscribes to the
 * symbols on screen, handles sequence gaps by asking for a fresh snapshot, reconnects with
 * exponential backoff and jitter (capped at 30 s), and closes itself while the tab is hidden for
 * more than a minute. It holds no data: every update goes out through `onMessage`, and the caller
 * writes it into the query cache.
 */

export interface QuoteMessage {
  type: "quote";
  seq: number;
  ts: string;
  symbol: string;
  ltp: number;
  chg: number;
  vol: number;
}
export interface StatusMessage {
  type: "status";
  seq: number;
  feed: string;
  market: string;
}
export interface AlertMessage {
  type: "alert";
  seq: number;
  alert_id: string;
  rule_id: string;
  subject: string;
  severity: string;
  value: number;
  fired_at: string;
}
export type LiveMessage =
  | QuoteMessage
  | StatusMessage
  | AlertMessage
  | { type: "resync_required"; seq: number }
  | { type: "belief" | "screener" | "order" | "quota"; seq: number };

export interface SocketLike {
  onopen: (() => void) | null;
  onmessage: ((event: { data: string }) => void) | null;
  onclose: (() => void) | null;
  onerror: (() => void) | null;
  send(data: string): void;
  close(): void;
}

export interface LiveSocketOptions {
  url: string;
  onMessage: (message: LiveMessage) => void;
  /** Called when the client must refetch a full snapshot: a gap, a resync request, a reopen. */
  onResync: () => void;
  onStatus?: (state: "connecting" | "open" | "closed") => void;
  createSocket?: (url: string) => SocketLike;
  random?: () => number;
  setTimer?: (fn: () => void, ms: number) => unknown;
  clearTimer?: (handle: unknown) => void;
  now?: () => number;
}

export const MAX_BACKOFF_MS = 30_000;
export const HIDDEN_CLOSE_MS = 60_000;

/** Backoff for the nth consecutive failure (0 based), with full jitter, capped. */
export function backoffDelay(attempt: number, random: () => number = Math.random): number {
  const ceiling = Math.min(MAX_BACKOFF_MS, 500 * 2 ** attempt);
  return Math.round(ceiling / 2 + random() * (ceiling / 2));
}

export class LiveSocket {
  private socket: SocketLike | null = null;
  private channels = new Set<string>();
  private lastSeq: number | null = null;
  private attempts = 0;
  private reconnectTimer: unknown = null;
  private hiddenTimer: unknown = null;
  private stopped = true;
  private readonly o: Required<
    Pick<LiveSocketOptions, "random" | "setTimer" | "clearTimer" | "now" | "createSocket">
  > &
    LiveSocketOptions;

  constructor(options: LiveSocketOptions) {
    this.o = {
      random: Math.random,
      setTimer: (fn, ms) => setTimeout(fn, ms),
      clearTimer: (h) => clearTimeout(h as ReturnType<typeof setTimeout>),
      now: () => Date.now(),
      createSocket: (url) => new WebSocket(url) as unknown as SocketLike,
      ...options,
    };
  }

  /** Subscribe to exactly these channels; the rest are dropped (rows scrolled out of view). */
  setChannels(next: Iterable<string>): void {
    const wanted = new Set(next);
    const added = [...wanted].filter((c) => !this.channels.has(c));
    const removed = [...this.channels].filter((c) => !wanted.has(c));
    this.channels = wanted;
    if (this.isOpen()) {
      if (added.length) this.send({ type: "subscribe", channels: added, last_seq: this.lastSeq });
      if (removed.length) this.send({ type: "unsubscribe", channels: removed });
    }
  }

  start(): void {
    this.stopped = false;
    this.connect();
  }

  stop(): void {
    this.stopped = true;
    this.clearTimers();
    this.socket?.close();
    this.socket = null;
    this.o.onStatus?.("closed");
  }

  /** Call from a `visibilitychange` handler. */
  setVisible(visible: boolean): void {
    if (visible) {
      if (this.hiddenTimer !== null) {
        this.o.clearTimer(this.hiddenTimer);
        this.hiddenTimer = null;
      }
      if (this.stopped && this.reopenOnVisible) {
        this.reopenOnVisible = false;
        this.start();
        this.o.onResync(); // what changed while away is unknown: take a fresh snapshot
      }
    } else if (this.hiddenTimer === null && !this.stopped) {
      this.hiddenTimer = this.o.setTimer(() => {
        this.hiddenTimer = null;
        this.reopenOnVisible = true;
        this.stop();
      }, HIDDEN_CLOSE_MS);
    }
  }
  private reopenOnVisible = false;

  private isOpen(): boolean {
    return this.socket !== null && this.opened;
  }
  private opened = false;

  private connect(): void {
    if (this.stopped) return;
    this.opened = false;
    this.o.onStatus?.("connecting");
    const socket = this.o.createSocket(this.o.url);
    this.socket = socket;
    socket.onopen = () => {
      this.opened = true;
      this.attempts = 0;
      this.o.onStatus?.("open");
      if (this.channels.size) {
        this.send({ type: "subscribe", channels: [...this.channels], last_seq: this.lastSeq });
      }
    };
    socket.onmessage = (event) => this.handle(event.data);
    socket.onclose = () => {
      this.opened = false;
      this.socket = null;
      this.o.onStatus?.("closed");
      this.scheduleReconnect();
    };
    socket.onerror = () => socket.close();
  }

  private handle(raw: string): void {
    let message: LiveMessage;
    try {
      message = JSON.parse(raw) as LiveMessage;
    } catch {
      return; // not ours to interpret
    }
    if (message.type === "resync_required") {
      this.lastSeq = message.seq;
      this.o.onResync();
      return;
    }
    if (typeof message.seq === "number") {
      if (this.lastSeq !== null && message.seq !== this.lastSeq + 1 && message.seq > this.lastSeq) {
        this.o.onResync(); // a message was missed: the cache cannot be trusted past this point
      }
      this.lastSeq = message.seq;
    }
    this.o.onMessage(message);
  }

  private send(payload: unknown): void {
    this.socket?.send(JSON.stringify(payload));
  }

  private scheduleReconnect(): void {
    if (this.stopped) return;
    const delay = backoffDelay(this.attempts++, this.o.random);
    this.reconnectTimer = this.o.setTimer(() => {
      this.reconnectTimer = null;
      this.connect();
      this.o.onResync(); // reconnected: anything could have happened in the gap
    }, delay);
  }

  private clearTimers(): void {
    for (const h of [this.reconnectTimer, this.hiddenTimer]) {
      if (h !== null) this.o.clearTimer(h);
    }
    this.reconnectTimer = this.hiddenTimer = null;
  }
}
