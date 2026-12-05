import { GATEWAY_URL } from "./config";
import { getToken } from "./auth";
import { withIdempotencyKey } from "./apiClient";
import { gatewayFetch } from "./transport";

export interface SseEvent {
  event: string;
  data: string;
}

/**
 * Streams Server-Sent Events from a gateway endpoint that needs a bearer token. The browser's
 * native `EventSource` cannot set an `Authorization` header, and both `/v1/chat/.../messages`
 * (POST) and `/v1/analysis/{id}/stream` need one, so this parses the `text/event-stream` wire
 * format by hand over a `fetch` body reader instead (`services/gateway/.../sse.py`'s `sse_event`
 * writes `event: <name>\ndata: <json>\n\n`).
 */
export async function sseFetch(
  path: string,
  init: RequestInit,
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken();
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) headers.set("Authorization", `Bearer ${token}`);
  withIdempotencyKey(init.method, headers);

  const response = await gatewayFetch(`${GATEWAY_URL}${path}`, { ...init, headers, signal });
  if (!response.ok || !response.body) {
    throw new Error(`stream failed (${response.status})`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sepIndex: number;
    while ((sepIndex = buffer.indexOf("\n\n")) !== -1) {
      const raw = buffer.slice(0, sepIndex);
      buffer = buffer.slice(sepIndex + 2);
      let eventName = "message";
      let data = "";
      for (const line of raw.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (data) onEvent({ event: eventName, data });
    }
  }
}
