/** Answers the gateway's `/v1` routes from the invented data, in the browser. */
import { setTransport } from "../lib/transport";
import { allStances, disagreements, evidenceRows, reportsFor } from "./agents";
import { analysisReport, analysisStages, answerFor } from "./answers";
import { alerts, calibration, reliability, trackRecord } from "./track";
import {
  COMPANIES,
  HORIZONS,
  beliefsFor,
  companyFor,
  dailyCloses,
  forecastsFor,
  hasEdge,
  latestSession,
  noEdgeReasons,
  probabilities,
  quoteFor,
  shiftOf,
} from "./market";

const CHAT_LIMIT = 50;
let chatTurns = 0;

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

/** An event stream that sends one event every `delayMs`, in the gateway's wire format. */
function events(list: [string, unknown][], delayMs: number): Response {
  const encoder = new TextEncoder();
  let next = 0;
  const stream = new ReadableStream<Uint8Array>({
    async pull(controller) {
      if (next >= list.length) return controller.close();
      if (delayMs) await new Promise((resolve) => setTimeout(resolve, delayMs));
      const [event, data] = list[next++];
      controller.enqueue(encoder.encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`));
    },
  });
  return new Response(stream, { headers: { "Content-Type": "text/event-stream" } });
}

function screener(horizon: number) {
  const items = COMPANIES.map((c) => {
    const p = probabilities(c, horizon);
    return {
      symbol: c.symbol,
      horizon,
      score: Number((p.rerate - p.derate).toFixed(3)),
      probabilities: p,
      no_edge: !hasEdge(c, horizon),
      reasons: noEdgeReasons(c, horizon),
      shift: shiftOf(p),
    };
  }).sort((a, b) => b.shift - a.shift);
  const edged = items.filter((i) => !i.no_edge);
  return {
    horizon,
    rerate: edged.filter((i) => i.score > 0),
    derate: edged.filter((i) => i.score < 0),
    no_edge: items.length - edged.length,
    items,
  };
}

function systemStatus() {
  const day = latestSession();
  return {
    feed_status: "sample data",
    market_session: "closed",
    source_health: {},
    regime: { label: "calm", probability: 0.86, as_of: day, annualised_vol: 0.118 },
    data: { latest_session: day, sessions_behind: 0, stale: false, last_run_date: day, last_run_finished_at: `${day}T13:10:00Z` },
  };
}

function stockRoute(symbol: string, rest: string): Response {
  const c = companyFor(symbol);
  if (!c) return json({ detail: `${symbol} is not one of the made-up stocks in this illustration.` }, 404);
  if (rest === "agents") return json(reportsFor(c));
  if (rest === "evidence") return json(evidenceRows(c));
  if (rest === "forecasts") return json(forecastsFor(c));
  return json({
    symbol: c.symbol,
    quote: quoteFor(c, HORIZONS[1]),
    bars_1m: [],
    daily_closes: dailyCloses(c),
    forecasts: forecastsFor(c),
    beliefs: beliefsFor(c),
  });
}

export interface DemoOptions {
  /** Pause between streamed events; tests pass 0. */
  delayMs?: number;
}

export async function demoRequest(url: string, init: RequestInit = {}, { delayMs = 180 }: DemoOptions = {}): Promise<Response> {
  const { pathname, searchParams } = new URL(url, "http://demo.invalid");
  const method = (init.method ?? "GET").toUpperCase();
  const path = pathname.replace(/^.*\/v1\//, "");
  const parts = path.split("/").map(decodeURIComponent);
  const horizon = Number(searchParams.get("horizon")) || 1;
  const body = typeof init.body === "string" ? (JSON.parse(init.body) as Record<string, string>) : {};

  if (method === "POST") {
    if (path === "auth/login") return json({ token: "illustration" });
    if (path === "alert-rules") return json({ rule_id: body.rule_id, expression: body.expression });
    if (path === "chat/sessions") return json({ session_id: "demo-session" });
    if (parts[0] === "chat" && parts[3] === "messages") {
      const answer = answerFor(body.content ?? "");
      chatTurns += 1;
      const words = answer.text.match(/\S+\s*/g) ?? [answer.text];
      const chunks: [string, unknown][] = [];
      for (let i = 0; i < words.length; i += 4) chunks.push(["token", { text: words.slice(i, i + 4).join("") }]);
      return events(
        [
          ["route", { intent: answer.intent, symbol: answer.symbol, horizon: answer.horizon }],
          ...chunks,
          ["quota", { limit: CHAT_LIMIT, remaining: Math.max(0, CHAT_LIMIT - chatTurns) }],
          ["done", { source: "illustration", reasons: [], facts: answer.facts, analysis: answer.analysis }],
        ],
        delayMs / 4,
      );
    }
    if (parts[0] === "analysis" && parts[1]) {
      const c = companyFor(parts[1]);
      if (!c) return json({ detail: `${parts[1]} is not one of the made-up stocks in this illustration.` }, 404);
      return json({ workflow_id: `demo-run-${c.symbol}-${horizon}`, status: "started" }, 202);
    }
  }

  if (method === "GET") {
    if (path === "system/status") return json(systemStatus());
    if (path === "dashboard") return json({ market_status: "closed", quotes: COMPANIES.map((c) => quoteFor(c, horizon)), seq: 0 });
    if (path === "screener") return json(screener(horizon));
    if (path === "agents/stances") return json(allStances());
    if (path === "agents/disagreements") return json(disagreements());
    if (path === "alerts") return json(alerts());
    if (path === "calibration") return json(calibration());
    if (path === "track-record") return json(trackRecord());
    if (path === "reliability") return json(reliability());
    if (parts[0] === "stocks" && parts[1]) return stockRoute(parts[1], parts[2] ?? "");
    if (parts[0] === "analysis" && parts[1] === "runs" && parts[3] === "stream") {
      const report = analysisReport(parts[2]);
      if (!report) return events([["error", { detail: "no such sample analysis" }]], 0);
      return events(
        [...analysisStages().map((stage): [string, unknown] => ["stage", { stage }]), ["done", report]],
        delayMs,
      );
    }
  }

  return json({ detail: "This part is not included in the illustration." }, 404);
}

/** Sends every gateway request to the sample data from now on. Nothing leaves the browser. */
export function startDemo(): void {
  setTransport((url, init) => demoRequest(url, init));
}
