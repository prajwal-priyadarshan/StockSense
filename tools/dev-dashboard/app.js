// StockSense dev dashboard client (PHASE-02 §6.9). Vanilla JS, no build step, no framework.
// Talks to the gateway (REST, default port 8004) and the push gateway (WebSocket, default 8003).

const GATEWAY_URL = "http://localhost:8004";
const PUSH_WS_URL = "ws://localhost:8003/ws";

let token = null;
let socket = null;
const rows = new Map(); // symbol -> <tr>

const $ = (id) => document.getElementById(id);

function showError(message) {
  $("error").textContent = message || "";
}

function setConnStatus(state) {
  const el = $("conn-status");
  el.textContent = state;
  el.className = "status " + (state === "connected" ? "ok" : state === "disconnected" ? "bad" : "unknown");
}

function setMarketStatus(session) {
  const el = $("market-status");
  el.textContent = "market: " + session;
  el.className = "status " + (session === "normal" ? "ok" : "unknown");
}

function ensureRow(symbol) {
  if (rows.has(symbol)) return rows.get(symbol);
  const tr = document.createElement("tr");
  tr.innerHTML = `<td>${symbol}</td><td class="ltp"></td><td class="chg"></td><td class="vol"></td><td class="rv"></td><td class="vz"></td><td class="belief"></td>`;
  $("quotes").querySelector("tbody").appendChild(tr);
  rows.set(symbol, tr);
  return tr;
}

// PHASE-04 §16 (2026-10-13): the belief panel on the dev dashboard - the operations page
// (ops.html) already showed beliefs via its Stock tab, but the original dashboard (this page)
// did not. Reads GET /v1/dashboard's per-quote `belief` field, itself sourced from the Redis hot
// copy, so no extra request is needed here.
function renderBelief(tr, belief) {
  const cell = tr.querySelector(".belief");
  cell.replaceChildren();
  if (!belief) {
    cell.append(Object.assign(document.createElement("span"), { className: "belief-empty", textContent: "no belief yet" }));
    return;
  }
  const bar = document.createElement("div");
  bar.className = "belief-bar" + (belief.no_edge ? " no-edge" : "");
  bar.title = `re-rate ${(belief.rerate * 100).toFixed(0)}% / range ${(belief.range * 100).toFixed(0)}% / de-rate ${(belief.derate * 100).toFixed(0)}%` + (belief.no_edge ? " (no edge)" : "");
  for (const [cls, value] of [["r", belief.rerate], ["g", belief.range], ["d", belief.derate]]) {
    const span = document.createElement("span");
    span.className = cls;
    span.style.width = `${value * 100}%`;
    bar.append(span);
  }
  cell.append(bar);
}

function renderQuote(symbol, fields) {
  const tr = ensureRow(symbol);
  if ("ltp" in fields) tr.querySelector(".ltp").textContent = fields.ltp;
  if ("chg" in fields) tr.querySelector(".chg").textContent = fields.chg;
  if ("vol" in fields) tr.querySelector(".vol").textContent = fields.vol;
  if (fields.indicators) {
    if ("realized_vol" in fields.indicators) tr.querySelector(".rv").textContent = fields.indicators.realized_vol;
    if ("volume_z_score" in fields.indicators) tr.querySelector(".vz").textContent = fields.indicators.volume_z_score;
  }
  if ("belief" in fields) renderBelief(tr, fields.belief);
}

async function login(password) {
  const response = await fetch(`${GATEWAY_URL}/v1/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  if (!response.ok) throw new Error("login failed");
  const body = await response.json();
  return body.token;
}

async function loadDashboard() {
  const response = await fetch(`${GATEWAY_URL}/v1/dashboard`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!response.ok) throw new Error("failed to load dashboard");
  const body = await response.json();
  setMarketStatus(body.market_status);
  for (const quote of body.quotes) {
    renderQuote(quote.symbol, {
      ltp: quote.ltp,
      chg: quote.change,
      vol: quote.volume,
      indicators: { realized_vol: quote.realized_vol, volume_z_score: quote.volume_z_score },
      belief: quote.belief,
    });
  }
  return body.quotes.map((q) => q.symbol);
}

function connectWebSocket(symbols) {
  socket = new WebSocket(PUSH_WS_URL);

  socket.onopen = () => {
    setConnStatus("connected");
    const channels = symbols.map((s) => `live:${s}`);
    socket.send(JSON.stringify({ type: "subscribe", channels }));
  };

  socket.onclose = () => setConnStatus("disconnected");
  socket.onerror = () => setConnStatus("disconnected");

  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.type === "quote") {
      renderQuote(message.symbol, message);
    } else if (message.type === "status") {
      setMarketStatus(message.market);
    } else if (message.type === "resync_required") {
      loadDashboard().catch((err) => showError(err.message));
    }
  };
}

$("login-btn").addEventListener("click", async () => {
  showError("");
  try {
    token = await login($("password").value);
    const symbols = await loadDashboard();
    connectWebSocket(symbols);
  } catch (err) {
    showError(err.message);
  }
});
