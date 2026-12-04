import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { LiveSocket, type LiveMessage } from "./socket";
import type { DashboardResponse } from "../types/api";

const PUSH_URL: string = import.meta.env.VITE_PUSH_URL ?? "ws://localhost:8003/ws";

/**
 * Keeps the dashboard cache's quotes live (J-13, J-15, J-16). It writes updates into the query
 * cache, never into component state, and subscribes only to the symbols it is given. It opens
 * only once `enabled` (the first snapshot has arrived) and takes a fresh snapshot whenever the
 * socket asks for one.
 */
export function useLiveQuotes(symbols: readonly string[], enabled: boolean): void {
  const client = useQueryClient();
  const socketRef = useRef<LiveSocket | null>(null);
  const key = symbols.join(",");

  useEffect(() => {
    if (!enabled) return;
    const socket = new LiveSocket({
      url: PUSH_URL,
      onResync: () => void client.invalidateQueries({ queryKey: ["dashboard"] }),
      onMessage: (message: LiveMessage) => {
        if (message.type !== "quote") return;
        // Every horizon's dashboard cache. The day's change stays measured against the previous
        // close the server used: previous close = old price - old change.
        client.setQueriesData<DashboardResponse>({ queryKey: ["dashboard"] }, (current) =>
          current
            ? {
                ...current,
                quotes: current.quotes.map((q) => {
                  if (q.symbol !== message.symbol) return q;
                  const previous = q.ltp - q.change;
                  const change = message.ltp - previous;
                  return {
                    ...q,
                    ltp: message.ltp,
                    change,
                    change_pct: previous ? (change / previous) * 100 : 0,
                    volume: message.vol,
                    price_source: "live",
                  };
                }),
              }
            : current,
        );
      },
    });
    socketRef.current = socket;
    socket.start();
    const onVisibility = () => socket.setVisible(document.visibilityState === "visible");
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      socket.stop();
      socketRef.current = null;
    };
  }, [enabled, client]);

  useEffect(() => {
    socketRef.current?.setChannels(symbols.map((s) => `live:${s}`));
  }, [key, symbols]);
}
