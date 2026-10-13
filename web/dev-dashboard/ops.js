// StockSense operations page client (see ops.html). Vanilla JS. Every value is written with
// textContent or built as DOM nodes, never as HTML from a response.

// The gateway defaults to port 8004. Point the page elsewhere with ?gateway=http://host:port/v1.
const GATEWAY = new URLSearchParams(location.search).get("gateway") || "http://localhost:8004/v1";
// PHASE-06 §16 (2026-10-13): the push gateway's WebSocket now carries fired alerts (channel
// "alerts"), replacing the old fetch-on-tab-open-only view with live delivery.
const PUSH_WS = new URLSearchParams(location.search).get("push") || "ws://localhost:8003/ws";
let token = null;
let activeTab = "screener";
let alertSocket = null;
const liveAlerts = []; // most-recent-first; merged into alertsView with the fetched history
let unseenAlerts = 0;

const $ = (id) => document.getElementById(id);

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  for (const child of children) node.append(child);
  return node;
}

function showError(message) {
  $("error").textContent = message || "";
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(GATEWAY + path, { ...options, headers });
  if (response.status === 401) {
    token = null;
    throw new Error("Signed out: sign in again");
  }
  if (!response.ok) {
    let detail = response.statusText;
    try {
      detail = (await response.json()).detail || detail;
    } catch (_) {
      // keep the status text
    }
    throw new Error(`${response.status}: ${typeof detail === "string" ? detail : JSON.stringify(detail)}`);
  }
  return response.status === 204 ? null : response.json();
}

function pct(value) {
  return (value * 100).toFixed(1) + "%";
}

function probBar(probs) {
  return el("div", { class: "bar", title: `re-rate ${pct(probs.rerate)} · range ${pct(probs.range)} · de-rate ${pct(probs.derate)}` }, [
    el("span", { class: "r", style: `width:${probs.rerate * 100}%` }),
    el("span", { class: "g", style: `width:${probs.range * 100}%` }),
    el("span", { class: "d", style: `width:${probs.derate * 100}%` }),
  ]);
}

function table(headers, rows) {
  const head = el("tr", {}, headers.map((h) => el("th", { text: h })));
  return el("table", {}, [el("thead", {}, [head]), el("tbody", {}, rows)]);
}

function cell(content) {
  const td = el("td");
  if (content instanceof Node) td.append(content);
  else td.textContent = content === null || content === undefined ? "—" : String(content);
  return td;
}

function panel(...nodes) {
  const root = $("panel");
  root.replaceChildren(...nodes);
}

// ---- tabs -------------------------------------------------------------------------------------

function setTab(name) {
  activeTab = name;
  for (const b of document.querySelectorAll("#tabs button")) b.classList.toggle("active", b.dataset.tab === name);
  if (name === "alerts") {
    unseenAlerts = 0;
    updateAlertBadge();
  }
  render();
}

function updateAlertBadge() {
  const badge = $("alert-badge");
  badge.textContent = String(unseenAlerts);
  badge.hidden = unseenAlerts === 0;
}

// ---- live alerts over WebSocket (replaces fetch-only polling, PHASE-06 §16) --------------------

function connectAlertSocket() {
  if (alertSocket) return;
  alertSocket = new WebSocket(PUSH_WS);
  alertSocket.onopen = () => alertSocket.send(JSON.stringify({ type: "subscribe", channels: ["alerts"] }));
  alertSocket.onclose = () => {
    alertSocket = null;
    if (token) setTimeout(connectAlertSocket, 3000); // reconnect while signed in
  };
  alertSocket.onerror = () => alertSocket && alertSocket.close();
  alertSocket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.type !== "alert") return;
    liveAlerts.unshift(message);
    if (activeTab === "alerts") {
      render();
    } else {
      unseenAlerts += 1;
      updateAlertBadge();
    }
  };
}

async function render() {
  showError("");
  if (!token) {
    panel(el("p", { class: "muted", text: "Sign in to load the operations views." }));
    return;
  }
  try {
    await VIEWS[activeTab]();
  } catch (err) {
    showError(err.message);
  }
}

// ---- views ------------------------------------------------------------------------------------

async function screenerView() {
  const horizon = 5;
  const data = await api(`/screener?horizon=${horizon}&limit=15`);
  const list = (title, items) =>
    el("div", {}, [
      el("h2", { text: `${title} (${items.length})` }),
      table(["Symbol", "Score", "Belief", "Why"], items.map((item) =>
        el("tr", {}, [
          cell(item.symbol),
          cell(item.score.toFixed(3)),
          cell(probBar(item.probabilities)),
          cell(item.reasons.join("; ")),
        ]),
      )),
    ]);
  panel(
    el("p", { class: "muted", text: `Horizon ${horizon} sessions. ${data.no_edge} symbols are no-edge and excluded from both lists.` }),
    list("Re-rating", data.rerate),
    list("De-rating", data.derate),
  );
}

let stockSymbol = "INFY";
async function stockView() {
  const box = el("input", { id: "symbol", value: stockSymbol, placeholder: "symbol, for example INFY" });
  const load = el("button", { text: "Load", onclick: () => {
    stockSymbol = box.value.trim().toUpperCase() || stockSymbol;
    render();
  } });
  if (!stockSymbol) return;
  const symbol = stockSymbol;
  const [page, evidence] = await Promise.all([
    api(`/stocks/${encodeURIComponent(symbol)}`),
    api(`/stocks/${encodeURIComponent(symbol)}/evidence?days=30`),
  ]);
  const beliefs = page.beliefs.map((b) =>
    el("div", {}, [
      el("h2", { text: `Belief, ${b.horizon} sessions (as of ${b.issue_date})` }),
      probBar(b.probabilities),
      el("p", {}, [
        el("span", { class: b.no_edge ? "badge noedge" : "badge good", text: b.no_edge ? "no edge" : "actionable" }),
        el("span", { class: "muted", text: `  weight ${b.total_weight.toFixed(2)}` }),
      ]),
      el("ul", {}, b.no_edge_reasons.map((r) => el("li", { text: r }))),
      el("p", { class: "muted", text: "Challenges: " + (b.challenges.length ? b.challenges.join(", ") : "none") }),
    ]),
  );
  const forecasts = table(["Model", "Horizon", "Issued", "Matures", "Close", "80% band (price)"],
    page.forecasts.map((f) => el("tr", {}, [
      cell(f.model), cell(f.horizon), cell(f.issue_date), cell(f.maturity_date), cell(f.issue_close.toFixed(2)),
      cell(`${f.price_quantiles["0.1"]} to ${f.price_quantiles["0.9"]}`),
    ])));
  panel(
    el("div", {}, [box, load]),
    el("h2", { text: `${symbol}: ${page.quote ? "live quote " + page.quote.ltp : "no live quote"}` }),
    ...beliefs,
    el("h2", { text: "Open forecasts" }),
    forecasts,
    el("h2", { text: `Evidence, last 30 days (${evidence.length})` }),
    table(["Date", "Evidence", "Source", "Cluster", "Half-life (sessions)"],
      evidence.slice(0, 60).map((e) => el("tr", {}, [cell(e.valid_date), cell(e.evidence_key), cell(e.source), cell(e.cluster_id), cell(e.half_life_sessions)]))),
  );
}

async function calibrationView() {
  const data = await api("/calibration");
  const rows = data.windows.filter((w) => w.window >= 1000000000 || w.window === 250);
  panel(
    el("p", { class: "muted", text: `${data.resolved_forecasts} resolved forecasts. Coverage is compared with the nominal 50%, 80% and 90%.` }),
    table(["Model", "Horizon", "Window", "n", "Cov 50%", "Cov 80%", "Cov 90%", "CRPS", "Brier"],
      rows.map((w) => el("tr", {}, [
        cell(w.model), cell(w.horizon), cell(w.window >= 1000000000 ? "all" : w.window), cell(w.n),
        cell(pct(w.coverage_50)), cell(pct(w.coverage_80)), cell(pct(w.coverage_90)),
        cell(w.mean_crps.toFixed(6)), cell(w.mean_brier.toFixed(4)),
      ]))),
  );
}

async function proposalsView() {
  const proposals = await api("/proposals");
  const rows = proposals.map((p) => {
    const actions = [];
    if (p.state === "awaiting_approval") {
      actions.push(el("button", { class: "good", text: "Approve", onclick: () => decide(p.proposal_id, "approve") }));
      actions.push(el("button", { class: "danger", text: "Reject", onclick: () => decide(p.proposal_id, "reject") }));
    }
    const failing = (p.risk_results || []).filter((r) => !r.passed).map((r) => `${r.rule}: ${r.message}`);
    return el("tr", {}, [
      cell(p.symbol), cell(p.side), cell(p.quantity), cell(p.limit_price),
      cell(el("span", { class: "badge", text: p.state })),
      cell(failing.length ? failing.join(" | ") : "all risk rules passed"),
      cell(el("span", {}, actions)),
    ]);
  });
  panel(
    el("p", { class: "muted", text: "Paper trading only. Approving sends a signal to the proposal's workflow, which then submits to the simulated broker." }),
    table(["Symbol", "Side", "Qty", "Limit", "State", "Risk results", ""], rows),
  );
}

async function decide(proposalId, decision) {
  try {
    await api(`/proposals/${encodeURIComponent(proposalId)}/${decision}`, { method: "POST" });
    showError(`${decision} sent for ${proposalId}`);
    setTimeout(render, 800);
  } catch (err) {
    showError(err.message);
  }
}

async function portfolioView() {
  const [portfolio, kill, orders] = await Promise.all([api("/portfolio"), api("/killswitch"), api("/orders?limit=20")]);
  const password = el("input", { type: "password", placeholder: "password to change the switch" });
  const reason = el("input", { placeholder: "reason (required)" });
  const toggle = (active) => async () => {
    try {
      const result = await api("/killswitch", {
        method: "POST",
        body: JSON.stringify({ active, reason: reason.value || "set from the operations page", password: password.value }),
      });
      showError(`kill switch ${active ? "on" : "off"}; cancelled ${result.cancelled_orders.length} order(s)`);
      setTimeout(render, 600);
    } catch (err) {
      showError(err.message);
    }
  };
  panel(
    el("h2", { text: `Kill switch: ${kill.active ? "ON" : "off"}` }),
    kill.reason ? el("p", { class: "muted", text: kill.reason }) : el("span"),
    el("div", {}, [password, reason,
      el("button", { class: "danger", text: "Switch on", onclick: toggle(true) }),
      el("button", { class: "good", text: "Switch off", onclick: toggle(false) })]),
    el("h2", { text: `Portfolio (paper): realised ${portfolio.realised_pnl}, unrealised ${portfolio.unrealised_pnl}` }),
    table(["Symbol", "Qty", "Avg cost", "Mark", "Unrealised"],
      portfolio.positions.map((p) => el("tr", {}, [cell(p.symbol), cell(p.quantity), cell(p.average_cost), cell(p.mark), cell(p.unrealised_pnl)]))),
    el("h2", { text: "Recent orders" }),
    table(["Symbol", "Side", "Qty", "State", "Filled", "Avg price"],
      orders.map((o) => el("tr", {}, [cell(o.symbol), cell(o.side), cell(o.quantity), cell(o.state), cell(o.filled_quantity), cell(o.average_price)]))),
  );
}

async function alertsView() {
  const fetched = await api("/alerts?limit=50");
  // Merge alerts delivered live over the WebSocket (liveAlerts, most-recent-first) with the
  // fetched history, de-duplicated by alert_id so a reload or a slow fetch never double-lists
  // one that already arrived live.
  const seen = new Set();
  const merged = [];
  for (const a of [...liveAlerts, ...fetched]) {
    if (seen.has(a.alert_id)) continue;
    seen.add(a.alert_id);
    merged.push(a);
  }
  merged.sort((a, b) => (a.fired_at < b.fired_at ? 1 : -1));
  panel(
    el("p", { class: "muted", text: `Alerts fire once when a condition crosses, and respect each rule's cooldown. Live via WebSocket (${alertSocket && alertSocket.readyState === 1 ? "connected" : "disconnected"}).` }),
    table(["Fired", "Rule", "Subject", "Severity", "Value", "Causes"],
      merged.map((a) => el("tr", {}, [cell(a.fired_at), cell(a.rule_id), cell(a.subject), cell(a.severity), cell(a.value), cell(a.causes.join(", "))]))),
  );
}

let chatSession = null;
async function chatView() {
  const log = el("div", { class: "chat-log", id: "chat-log" }, [el("span", { class: "muted", text: "Ask about a belief, forecast, evidence, the screener or calibration." })]);
  const input = el("input", { placeholder: "for example: belief for INFY over 5 sessions", size: "60" });
  const send = el("button", { text: "Send", onclick: async () => {
    const text = input.value.trim();
    if (!text) return;
    input.value = "";
    try {
      if (!chatSession) chatSession = (await api("/chat/sessions", { method: "POST" })).session_id;
      log.append(el("div", { text: "› " + text }));
      const response = await fetch(`${GATEWAY}/chat/sessions/${chatSession}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
        body: JSON.stringify({ content: text }),
      });
      const raw = await response.text();
      const events = raw.trim().split("\n\n").map((block) => {
        const name = block.split("\n")[0].replace("event: ", "");
        return { name, data: JSON.parse(block.split("\n")[1].replace("data: ", "")) };
      });
      const answer = events.filter((e) => e.name === "token").map((e) => e.data.text).join("");
      const done = events.find((e) => e.name === "done").data;
      log.append(el("div", { text: answer }));
      log.append(el("div", { class: "muted", text: `[${done.source}]${done.reasons.length ? " " + done.reasons.join("; ") : ""}` }));
    } catch (err) {
      showError(err.message);
    }
  } });
  panel(el("div", {}, [input, send]), log);
}

const VIEWS = {
  screener: screenerView,
  stock: stockView,
  calibration: calibrationView,
  proposals: proposalsView,
  portfolio: portfolioView,
  alerts: alertsView,
  chat: chatView,
};

// ---- sign in ----------------------------------------------------------------------------------

$("login").addEventListener("submit", async (event) => {
  event.preventDefault();
  showError("");
  try {
    const result = await fetch(GATEWAY + "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ password: $("password").value }),
    });
    if (!result.ok) throw new Error("sign-in refused");
    token = (await result.json()).token;
    $("password").value = "";
    $("who").textContent = "signed in";
    $("tabs").hidden = false;
    connectAlertSocket();
    render();
  } catch (err) {
    showError(err.message);
  }
});

for (const button of document.querySelectorAll("#tabs button")) {
  button.addEventListener("click", () => setTab(button.dataset.tab));
}
render();
