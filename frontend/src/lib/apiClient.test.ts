import { describe, expect, it } from "vitest";
import { withIdempotencyKey } from "./apiClient";

describe("withIdempotencyKey", () => {
  it("adds a key to effectful methods, a different one each time", () => {
    const a = new Headers();
    const b = new Headers();
    withIdempotencyKey("POST", a);
    withIdempotencyKey("put", b);
    expect(a.get("Idempotency-Key")).toBeTruthy();
    expect(a.get("Idempotency-Key")).not.toBe(b.get("Idempotency-Key"));
  });

  it("leaves reads alone", () => {
    const h = new Headers();
    withIdempotencyKey(undefined, h);
    withIdempotencyKey("GET", h);
    expect(h.has("Idempotency-Key")).toBe(false);
  });

  it("keeps a key the caller already chose", () => {
    const h = new Headers({ "Idempotency-Key": "mine" });
    withIdempotencyKey("POST", h);
    expect(h.get("Idempotency-Key")).toBe("mine");
  });
});
