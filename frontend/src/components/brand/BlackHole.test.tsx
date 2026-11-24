import { cleanup, render } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BlackHole } from "./BlackHole";

function fakeContext() {
  const calls: Record<string, number> = {};
  const target: Record<string, unknown> = {};
  const ctx = new Proxy(target, {
    get(_t, prop: string) {
      if (prop === "createRadialGradient") return () => ({ addColorStop: () => {} });
      if (prop in target) return target[prop];
      return (...args: unknown[]) => {
        calls[prop] = (calls[prop] ?? 0) + 1;
        return args;
      };
    },
    set(_t, prop: string, value) {
      target[prop] = value;
      return true;
    },
  });
  return { ctx: ctx as unknown as CanvasRenderingContext2D, calls };
}

function stubSize(width: number, height: number) {
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
    width,
    height,
    top: 0,
    left: 0,
    right: width,
    bottom: height,
    x: 0,
    y: 0,
    toJSON: () => ({}),
  });
}

function stubMotion(reduce: boolean) {
  vi.stubGlobal(
    "matchMedia",
    vi.fn().mockImplementation((query: string) => ({
      matches: reduce && query.includes("reduce"),
      addEventListener: () => {},
      removeEventListener: () => {},
    })),
  );
}

describe("BlackHole", () => {
  let frames: Array<(now: number) => void>;
  let cancelled: number[];

  beforeEach(() => {
    frames = [];
    cancelled = [];
    vi.stubGlobal("requestAnimationFrame", (fn: (now: number) => void) => {
      frames.push(fn);
      return frames.length;
    });
    vi.stubGlobal("cancelAnimationFrame", (id: number) => cancelled.push(id));
    stubSize(800, 600);
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("is decoration: hidden from assistive technology and never takes a click", () => {
    stubMotion(false);
    const { getByTestId } = render(<BlackHole />);
    const wrapper = getByTestId("black-hole");
    expect(wrapper).toHaveAttribute("aria-hidden", "true");
    expect(wrapper.style.pointerEvents).toBe("none");
  });

  it("draws the disk and keeps animating when motion is allowed", () => {
    stubMotion(false);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    render(<BlackHole />);
    expect(frames.length).toBeGreaterThan(0);
    frames.shift()!(16);
    expect(calls.lineTo).toBeGreaterThan(500); // the spiral streaks
    expect(calls.stroke).toBeGreaterThan(100);
    expect(calls.arc).toBeGreaterThanOrEqual(3); // the photon ring and the horizon
    expect(frames.length).toBeGreaterThan(0); // the next frame is already requested
  });

  it("paints one still frame and does not animate under reduced motion", () => {
    stubMotion(true);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    render(<BlackHole />);
    expect(calls.lineTo).toBeGreaterThan(500);
    expect(frames).toHaveLength(0);
  });

  it("stops its animation frame when it is removed", () => {
    stubMotion(false);
    const { ctx } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    const { unmount } = render(<BlackHole />);
    unmount();
    expect(cancelled.length).toBeGreaterThan(0);
  });

  it("does nothing, without throwing, where canvas is unavailable", () => {
    stubMotion(false);
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    expect(() => render(<BlackHole />)).not.toThrow();
    expect(frames).toHaveLength(0);
  });

  it("starts drawing once it gets a size, even if it had none when it mounted", () => {
    // Layout is not always done when the effect runs; waiting for a resize that never comes left
    // the page with a glow and no disk.
    stubMotion(false);
    stubSize(0, 0);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    render(<BlackHole />);
    expect(frames).toHaveLength(0);
    stubSize(800, 600);
    window.dispatchEvent(new Event("resize"));
    expect(frames.length).toBeGreaterThan(0);
    frames.shift()!(16);
    expect(calls.lineTo).toBeGreaterThan(500);
  });

  it("paints a settled disk before the first animation frame, so it never fades in", () => {
    stubMotion(false);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    render(<BlackHole />);
    expect(calls.lineTo).toBeGreaterThan(500); // drawn on mount, before any frame has run
  });

  it("sheds particles when frames take too long, so a slow machine keeps up", () => {
    stubMotion(false);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    let clock = 0;
    vi.spyOn(performance, "now").mockImplementation(() => (clock += 40)); // every draw "takes" 40 ms
    render(<BlackHole />);
    const perFrame: number[] = [];
    for (let i = 0; i < 80; i += 1) {
      const before = calls.lineTo ?? 0;
      frames.shift()!(16 * (i + 1));
      perFrame.push((calls.lineTo ?? 0) - before);
    }
    expect(perFrame[perFrame.length - 1]).toBeLessThan(perFrame[0] * 0.8);
    expect(perFrame[perFrame.length - 1]).toBeGreaterThan(0); // thinner, never gone
  });

  it("keeps every particle when frames are fast", () => {
    stubMotion(false);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    let clock = 0;
    vi.spyOn(performance, "now").mockImplementation(() => (clock += 2)); // 2 ms per draw
    render(<BlackHole />);
    const perFrame: number[] = [];
    for (let i = 0; i < 80; i += 1) {
      const before = calls.lineTo ?? 0;
      frames.shift()!(16 * (i + 1));
      perFrame.push((calls.lineTo ?? 0) - before);
    }
    // The number drawn varies a little with the frame (particles fade at the edges), not by a fifth.
    expect(perFrame[perFrame.length - 1]).toBeGreaterThan(perFrame[0] * 0.8);
  });

  it("draws nothing while it has no size", () => {
    stubMotion(false);
    stubSize(0, 0);
    const { ctx, calls } = fakeContext();
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as never);
    render(<BlackHole />);
    expect(calls.arc ?? 0).toBe(0);
  });
});
