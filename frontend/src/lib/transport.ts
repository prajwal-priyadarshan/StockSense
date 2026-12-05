/** Every gateway request goes through here, so illustration mode can answer them in the browser. */
export type Transport = (url: string, init: RequestInit) => Promise<Response>;

let current: Transport = (url, init) => fetch(url, init);

export function gatewayFetch(url: string, init: RequestInit): Promise<Response> {
  return current(url, init);
}

export function setTransport(next: Transport): void {
  current = next;
}
