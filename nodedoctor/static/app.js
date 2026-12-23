"use strict";
const $ = (id) => document.getElementById(id);
const TAG = { ok: "[ OK ]", warn: "[WARN]", fail: "[FAIL]", unknown: "[ ?? ]" };
const HEAD = {
  ok: "Your node is healthy",
  warn: "Your node needs a look",
  fail: "Your node has a problem",
  unknown: "Can't tell yet",
};
const NO_HOST = {
  container: "Not available yet. Install the Node Doctor agent on your Linux node, then click Connect to your Linux node (or Settings › Linux node agent).",
  native: "Host facts are switched off (HOST_STATS).",
  remote: "The agent sent no host facts.",
};
// When a check passes, its row says only this; the numbers live in the panel that owns them
// (ledger, network, container, system). Problems show the full explanation.
const OK_SHORT = {
  sync: "in sync", peer: "reachable", horizon: "answering", history: "answering",
  public: "reachable", container: "running", peers: "connected", disk: "enough space", clock: "synced",
};
const RANK = { fail: 0, warn: 1, unknown: 2, ok: 3 };
const PORT_NAME = { 31401: "horizon", 31402: "peer", 31403: "history" };
// Names of the checks, as the server labels them; "stall" is a pause of the whole Pi network.
const CHECK_LABEL = {
  sync: "Sync", peer: "Peer port", horizon: "Node API (Horizon)", history: "History archive", public: "Pi mainnet",
  container: "Node container", consensus: "Consensus", peers: "Peer connections", disk: "Disk space",
  clock: "Clock sync", stall: "Pi network paused",
};
const whyText = (why) => (Array.isArray(why) ? why : String(why || "").split(","))
  .filter(Boolean).map((id) => I18N.t(CHECK_LABEL[id] || id)).join(", ");
// Dates and times follow the page language, not only the browser's.
const LOC = () => (I18N.lang === "vi" ? "vi-VN" : []);
const POST = { method: "POST", headers: { "Content-Type": "application/json", "X-Node-Doctor": "settings" }, body: "{}" };

function el(tag, attrs = {}, text) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  return n;
}
const plural = (n, w) => `${n.toLocaleString()} ${w}${n === 1 ? "" : "s"}`;
const gb = (b) => (b >= 1e12 ? `${(b / 1e12).toFixed(1)} TB` : `${(b / 1e9).toFixed(b < 1e10 ? 1 : 0)} GB`);
const hhmm = (t) => new Date(t * 1000).toLocaleTimeString(LOC(), { hour: "2-digit", minute: "2-digit" });
function dur(sec) {
  if (sec < 90) return `${sec}s`;
  if (sec < 5400) return `${Math.round(sec / 60)}m`;
  if (sec < 172800) return `${Math.round(sec / 3600)}h`;
  return `${Math.floor(sec / 86400)}d ${Math.round((sec % 86400) / 3600)}h`;
}
const kv = (dl, rows) => dl.replaceChildren(...rows.flatMap(([k, v, cls]) => [el("dt", {}, k), el("dd", cls ? { class: cls } : {}, v)]));
const level = (pct, warn, fail) => (pct >= fail ? "fail" : pct >= warn ? "warn" : "ok");
// Full swap is only a problem when memory is short too: Linux leaves idle pages in swap long
// after the pressure has gone. So the swap bar takes the calmer of its own level and memory's.
function swapLevel(swapPct, memPct) {
  const rank = { ok: 0, warn: 1, fail: 2 };
  const own = level(swapPct, 50, 85);
  if (typeof memPct !== "number") return own;
  const mem = level(memPct, 85, 95);
  return rank[mem] < rank[own] ? mem : own;
}

let nextCheck = 0, skew = 0, lastFacts = null, loading = false;
function setLive(state, text) {
  const l = $("live");
  l.dataset.state = state;
  $("live-text").textContent = text;
}
function beat() {
  const l = $("live");
  l.classList.remove("beat"); void l.offsetWidth; l.classList.add("beat");
}
// Checks every few seconds: poll every second, no panel flash, steady "live" text.
const fast = () => !!(lastStatus && lastStatus.interval < 10);
let histAt = 0;
function tick() {
  if (fast()) { if (!["lost", "busy"].includes($("live").dataset.state)) setLive("ok", `live · every ${lastStatus.interval} s`); return; }
  if (loading || ["lost", "busy"].includes($("live").dataset.state)) return;
  const left = Math.round(nextCheck - (Date.now() / 1000 + skew));
  const narrow = window.innerWidth < 1150;
  setLive("ok", left > 0 ? (narrow ? `live · ${left}s` : `live · next in ${left}s`) : "live · checking...");
}

function renderStatus(s) {
  lastStatus = s;
  if (!$("settings").open) { applyTheme(s.theme); applyFont(s.font); }
  if (s.lang && s.lang !== I18N.lang && I18N.set(s.lang)) { location.reload(); return; }
  const r = s.report;
  lastFacts = s.facts;
  mode = s.mode;
  $("version").textContent = `v${s.version}`;
  const WHERE = {
    native: ["on this node", "Running on the Linux node itself"],
    remote: ["via agent", "Pi Desktop app reading facts from the Linux node's agent"],
    container: ["Pi Desktop app", "Pi Desktop (SoloHost) copy: network checks only"],
  };
  const w = WHERE[s.mode] || WHERE.container;
  $("where").textContent = w[0];
  $("where").title = w[1];
  $("demo").hidden = !s.demo;
  const gl = grafanaLink(s);
  $("open-grafana").hidden = !gl;
  $("open-grafana").title = gl ? `Open Grafana at ${gl} (g)` : "";
  renderMaintenance(s.maintenance);
  const h = s.host || {};
  $("host").textContent = s.node_name ? s.node_name : `host ${h.hostname || (s.mode === "container" ? "pi desktop" : "--")}`;
  $("node").textContent = `node ${r.node || "--"}`;
  nextCheck = r.checked_at + s.interval;
  skew = (s.now || Date.now() / 1000) - Date.now() / 1000;
  $("checked").textContent = `· last check ${new Date(r.checked_at * 1000).toLocaleTimeString(LOC())}`;

  $("score").dataset.level = r.level;
  $("score-num").textContent = r.level === "unknown" ? "--" : r.score;
  $("headline").textContent = r.unreachable ? "Can't reach your node" : (HEAD[r.level] || HEAD.unknown);
  const bits = [];
  if (s.uptime_24h !== null) {
    const fullDay = (s.monitored_seconds || 0) >= 23 * 3600;
    // Uptime = share of checks without a FAILURE. Warnings are counted apart, under the strip.
    bits.push(`uptime ${s.uptime_24h}% ${fullDay ? "of 24 h" : "since monitoring started"}`);
  }
  const okN = r.checks.filter((c) => c.status === "ok").length;
  bits.unshift(okN === r.checks.length ? `all ${okN} checks OK` : `${okN} of ${r.checks.length} checks OK`);
  $("uptime").textContent = bits.join(" · ");
  // First-run help: the Pi Desktop copy that can't reach a node and has no agent yet.
  $("connect").hidden = !(s.mode === "container" && r.unreachable);

  const ul = $("checks");
  ul.replaceChildren();
  const sorted = r.checks.map((c, i) => [c, i])
    .sort((a, b) => (RANK[a[0].status] ?? 2) - (RANK[b[0].status] ?? 2) || a[1] - b[1]).map((x) => x[0]);
  for (const c of sorted) {
    const li = el("li", { class: c.status });
    let text = c.status === "ok" ? (OK_SHORT[c.id] || "ok") : c.detail;
    if (c.id === "peers" && c.status === "ok" && peerText(r, s)) text = peerText(r, s);
    if (c.id === "consensus" && c.status === "ok") {
      // Short enough for the row at every width; the full sentence is the tooltip.
      const m = /^(\d+) of (\d+) validators agree(?:, (\d+) ms behind)?/.exec(c.detail);
      text = m ? `${m[1]} of ${m[2]} agree${m[3] ? ` · ${m[3]} ms` : ""}` : c.detail.replace(/\.$/, "");
    }
    li.append(el("span", { class: `st ${c.status}` }, TAG[c.status] || c.status),
      el("span", { class: "name" }, c.label), el("span", { class: "detail", title: c.detail }, text));
    ul.append(li);
  }
  renderDetails(r);
  renderSystem(s);
  renderContainer(s);
  renderPorts(r, s);
  $("ai-mode").textContent = s.ai === "ai"
    ? "Uses the AI model you chose. Only the check results are sent."
    : "Uses built-in advice. Set an AI model in the settings for a fuller explanation.";
}

function renderDetails(r) {
  const i = r.info || {};
  const rows = [];
  const sync = (r.checks || []).find((c) => c.id === "sync");
  if (sync && sync.status !== "unknown") {
    const lag = r.lag;
    // Green "in sync", red otherwise; a paused Pi network is not the node's fault, so amber.
    const stall = !!i.network_stall_s;
    const ok = sync.status === "ok" && !stall;
    const text = stall ? "waiting · Pi network paused"
      : ok ? "in sync ✓"
      : `NOT in sync ✗${lag != null ? ` · ${plural(lag, "ledger")} behind` : ""}`;
    rows.push(["status", text, `st ${stall ? "warn" : ok ? "ok" : "fail"} strong`]);
  }
  if (r.local_ledger !== null) rows.push(["this node", r.local_ledger.toLocaleString()]);
  if (r.public_ledger !== null) rows.push(["mainnet", r.public_ledger.toLocaleString()]);
  if (r.lag !== null && r.lag !== undefined) rows.push(["behind", plural(r.lag, "ledger"), r.lag > 0 ? "behind-n strong" : "st ok strong"]);
  if (i.last_close_age_s !== undefined) rows.push(["last close", `${dur(i.last_close_age_s)} ago`]);
  if (i.protocol !== undefined) {
    let v = String(i.protocol);
    if (i.network_protocol !== undefined) v += i.network_protocol === i.protocol ? " (= mainnet)" : ` (mainnet ${i.network_protocol})`;
    rows.push(["protocol", v]);
    if (i.supported_protocol !== undefined && i.network_protocol !== undefined) {
      const ok = i.supported_protocol >= i.network_protocol;
      rows.push(["upgrade", ok ? `ready · up to ${i.supported_protocol}` : `UPDATE NODE · supports only ${i.supported_protocol}`, `st ${ok ? "ok" : "fail wrap"}`]);
    }
  }
  if (i.ingest_lag !== undefined) rows.push(["ingest lag", plural(i.ingest_lag, "ledger")]);
  if (i.core_state) rows.push(["core state", i.core_state]);
  if (i.core_version) rows.push(["core", i.core_version]);
  if (i.horizon_version) rows.push(["horizon", i.horizon_version]);
  const dl = $("details");
  dl.replaceChildren();
  if (!rows.length) { dl.append(el("dd", { class: "empty" }, "No node details yet.")); return; }
  for (const [k, v, cls] of rows) dl.append(el("dt", {}, k), el("dd", cls ? { title: v, class: cls } : { title: v }, v));
}

function meter(label, pct, text, warn = 80, fail = 92, lvl = null) {
  const row = el("div", { class: "meter", role: "meter", "aria-label": label, "aria-valuemin": "0",
    "aria-valuemax": "100", "aria-valuenow": String(Math.round(pct)) });
  const bar = el("div", { class: "bar" });
  const fill = el("span", { class: lvl || level(pct, warn, fail) });
  fill.style.width = `${Math.min(100, Math.max(0, pct))}%`;
  bar.append(fill);
  row.append(el("span", { class: "dim" }, label), bar, el("span", { class: "val" }, text));
  return row;
}

let swapCalm = "";
function renderSystem(s) {
  const box = $("system");
  box.replaceChildren();
  const h = s.host;
  const f = s.facts;
  if (!h && !f) { box.append(el("p", { class: "note" }, NO_HOST[s.mode] || NO_HOST.container)); return; }
  if (h && (h.os || h.kernel)) {
    const os = [h.os, h.kernel && `kernel ${h.kernel}`].filter(Boolean).join(" · ");
    box.append(el("p", { class: "sysos", title: os }, os));
  }
  if (h) {
    if (h.load) {
      const pct = (100 * h.load[0]) / (h.cpus || 1);
      box.append(meter("load", pct, `${h.load[0].toFixed(2)} /${h.cpus}`, 70, 100));
    }
    if (h.mem_used_pct !== undefined) box.append(meter("mem", h.mem_used_pct, `${h.mem_used_pct.toFixed(0)}% ${gb(h.mem_total)}`, 85, 95));
    if (h.swap_used_pct !== undefined) {
      const lvl = swapLevel(h.swap_used_pct, h.mem_used_pct);
      const row = meter("swap", h.swap_used_pct, `${h.swap_used_pct.toFixed(0)}% ${gb(h.swap_total)}`, 50, 85, lvl);
      if (lvl === "ok" && h.swap_used_pct >= 50) {
        swapCalm = h.swap_used_pct >= 85 ? "swap is full but memory is free: no action needed" : "";
        row.title = I18N.t("Swap in use while memory is free is normal: Linux leaves idle pages there. It matters only when memory is short too.");
      } else swapCalm = "";
      box.append(row);
    } else swapCalm = "";
  }
  for (const d of (f && f.disks) || []) {
    const name = d.path === "/" ? "disk /" : "data";
    box.append(meter(name, d.used_pct, `${d.used_pct.toFixed(0)}% ${gb(d.free)} free`, 85, 95));
  }
  const line = [];
  if (f && f.clock && f.clock.synced !== undefined && f.clock.synced !== null) line.push(`clock ${f.clock.synced ? "synced (NTP)" : "NOT synced"}`);
  if (h && h.uptime_s) line.push(`up ${dur(h.uptime_s)}`);
  if (line.length) box.append(el("p", { class: "dim small" }, line.join(" · ")));
  if (h && swapCalm) box.append(el("p", { class: "dim small" }, swapCalm));
}

function renderContainer(s) {
  const box = $("container");
  box.replaceChildren();
  const f = s.facts;
  if (!f) { box.append(el("p", { class: "note" }, NO_HOST[s.mode] === NO_HOST.native ? "Helper not installed (FACTS_FILE)." : NO_HOST.container)); return; }
  const c = f.container || {};
  if (c.error) { box.append(el("p", { class: "note" }, c.error)); return; }
  const dl = el("dl", { class: "kv" });
  const st = c.state === "running" ? (c.health === "unhealthy" ? "warn" : "ok") : "fail";
  const add = (k, v, cls) => { dl.append(el("dt", {}, k), el("dd", cls ? { class: cls, title: v } : { title: v }, v)); };
  add("name", c.name || "--");
  add("state", `${c.state}${c.health ? ` (${c.health})` : ""}`, `st ${st}`);
  if (c.started_at && c.state === "running") {
    const age = Math.max(0, Math.round(Date.now() / 1000 - Date.parse(c.started_at) / 1000));
    add("up", dur(age));
  }
  add("restarts", String(c.restarts ?? 0));
  if (c.cpu_pct !== undefined) {
    const cores = s.host && s.host.cpus;
    add("cpu", cores ? `${(c.cpu_pct / 100).toFixed(1)} of ${cores} cores` : `${c.cpu_pct}%`);
  }
  if (c.mem_usage) add("mem", c.mem_usage);
  if (c.errors_10m !== undefined) add("errors", `${c.errors_10m} in 10 min`);
  if (c.image) add("image", c.image.replace(/^.*\//, ""), "wrap");   // long tags wrap instead of being cut
  box.append(dl);
  if (f.stale) box.append(el("p", { class: "st warn small" }, `helper data ${dur(f.age_s)} old`));
}

function peerText(r, s) {
  const i = r.info || {}, c = (s.facts && s.facts.container) || {}, pn = (s.facts && s.facts.pinode) || {};
  if (pn.peers_in !== undefined && (s.facts.collected_at || 0) - (pn.at || 0) < 900) {
    return `${pn.peers_in} incoming · ${pn.peers_out} outgoing`;   // those still connecting: see the tooltip
  }
  if (c.peers_in !== undefined) return `${c.peers_in} incoming · ${c.peers_out} outgoing`;
  if (i.peers_in !== undefined) return `${i.peers_in} incoming · ${i.peers_out} outgoing`;
  if (i.peers_authenticated !== undefined) return `${i.peers_authenticated} connected`;
  return "";
}

function renderPorts(r, s) {
  // Peer counts have one home: the "Peer connections" check. Only when that check is missing
  // (no helper or agent) does the network panel show what the node itself reports.
  const hasCheck = r.checks.some((c) => c.id === "peers");
  const pt = peerText(r, s) || (r.info || {}).peers_error || "";
  $("peers-line").hidden = hasCheck || !pt;
  $("peers").textContent = pt;
  const ul = $("ports");
  ul.replaceChildren();
  const ports = (r.info || {}).ports;
  if (!ports) { ul.append(el("li", { class: "closed" }, r.unreachable ? "node unreachable" : "not scanned")); ul.style.gridTemplateColumns = "1fr"; }
  else {
    ul.style.gridTemplateColumns = "";
    for (const [p, open] of Object.entries(ports)) {
      const li = el("li", { class: open ? "open" : "closed", title: `${p} ${open ? "open" : "closed"}` }, p);
      const b = el("b", {}, open ? (PORT_NAME[p] || "open") : "closed");
      if (open && PORT_NAME[p]) b.setAttribute("data-i18n-skip", "");   // service names stay as they are
      li.append(b);
      ul.append(li);
    }
  }
  const fw = s.facts && s.facts.firewall;
  let t = "Open = accepts a connection from this app. Ports 31401-31403 are the ones the node uses.";
  if (fw && fw.tool === "ufw" && fw.active) t = `ufw active · node ports ${fw.node_ports_allowed ? "allowed" : "NOT allowed"}`;
  else if (fw && fw.tool === "ufw" && fw.active === false) t = "ufw installed but inactive";
  $("fw").textContent = t;
}

function renderHistory(samples) {
  // 24 h health strip, 96 buckets of 15 minutes, worst level wins
  const strip = $("strip");
  strip.replaceChildren();
  const now = Date.now() / 1000, rank = { ok: 1, warn: 2, fail: 3 };
  const buckets = new Array(96).fill(null);
  for (const p of samples) {
    const i = 95 - Math.floor((now - p.t) / 900);
    if (i < 0 || i > 95) continue;
    if (!buckets[i] || (rank[p.level] || 0) > (rank[buckets[i]] || 0)) buckets[i] = p.level;
  }
  for (const b of buckets) strip.append(el("i", b ? { class: b } : {}));
  // Time with a failure and time with a warning, counted apart (uptime counts failures only).
  const spent = { warn: 0, fail: 0 }, by = {};
  samples.forEach((p, i) => {
    if (p.maint || !(p.level in spent)) return;
    const d = Math.min(300, Math.max(0, (i + 1 < samples.length ? samples[i + 1].t : now) - p.t));
    spent[p.level] += d;
    for (const id of String(p.why || "").split(",").filter(Boolean)) by[id] = (by[id] || 0) + d;
  });
  const note = [];
  if (spent.fail >= 1) note.push(`failing ${longDur(Math.round(spent.fail))}`);
  if (spent.warn >= 1) note.push(`warnings ${longDur(Math.round(spent.warn))}`);
  $("strip-note").textContent = samples.length ? (note.join(" · ") || "no failures or warnings") : "no data yet";
  const top = Object.keys(by).sort((a, b) => by[b] - by[a]).slice(0, 3);
  $("strip-note").title = top.length ? `Mostly: ${whyText(top)}` : "";

  // events: level changes, newest first
  const ev = [];
  for (let i = 1; i < samples.length; i++) {
    if (samples[i].level !== samples[i - 1].level) ev.push(samples[i]);
  }
  const ol = $("events");
  ol.replaceChildren();
  if (!ev.length) ol.append(el("li", { class: "dim" }, samples.length ? "No changes in the last 24 h." : "No data yet."));
  for (const e of ev.slice(-8).reverse()) {
    const li = el("li");
    li.append(el("time", {}, hhmm(e.t)), el("span", { class: `st ${e.level}` }, TAG[e.level] || e.level));
    // What it was about: the checks behind a warning or failure, then the lag when there is one.
    const what = [];
    if (e.level === "ok") what.push("all checks OK");
    else if (e.why) what.push(whyText(e.why));
    if (e.lag) what.push(`${plural(e.lag, "ledger")} behind`);
    else if (e.lag === null && e.level !== "ok" && !e.why) what.push("the node gave no ledger");
    li.append(document.createTextNode(` ${what.join(" · ")}`));
    ol.append(li);
  }
  renderChart(samples);
}

function renderChart(samples) {
  const box = $("chart");
  const pts = samples.filter((p) => p.lag !== null);
  if (pts.length < 2) { box.replaceChildren(el("p", { class: "empty" }, "Not enough data yet. Check back in a few minutes.")); return; }
  const W = Math.max(300, box.clientWidth), H = Math.max(80, box.clientHeight);
  const L = 34, R = 8, T = 6, B = 16;
  const t1 = Date.now() / 1000, t0 = t1 - 86400;
  const maxLag = Math.max(20, ...pts.map((p) => p.lag));
  const x = (t) => L + ((t - t0) / (t1 - t0)) * (W - L - R);
  const y = (v) => T + (1 - v / maxLag) * (H - T - B);
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.setAttribute("preserveAspectRatio", "none");
  const add = (tag, a, text) => {
    const n = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(a)) n.setAttribute(k, v);
    if (text !== undefined) n.textContent = text;
    svg.append(n); return n;
  };
  for (const v of [0, Math.round(maxLag / 2), maxLag]) {
    add("line", { class: "grid-l", x1: L, y1: y(v), x2: W - R, y2: y(v) });
    add("text", { x: L - 5, y: y(v) + 4, "text-anchor": "end" }, v);
  }
  for (let k = 0; k <= 4; k++) {
    if (W < 520 && k % 2) continue;
    const t = t0 + (k * 86400) / 4;
    add("text", { x: x(t), y: H - 3, "text-anchor": k === 0 ? "start" : k === 4 ? "end" : "middle" }, k === 4 ? "now" : hhmm(t));
  }
  add("line", { class: "thr", x1: L, y1: y(10), x2: W - R, y2: y(10) });
  const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.lag).toFixed(1)}`).join("");
  add("path", { class: "area", d: `${d}L${x(pts[pts.length - 1].t).toFixed(1)},${y(0)}L${x(pts[0].t).toFixed(1)},${y(0)}Z` });
  add("path", { class: "line", d });
  box.replaceChildren(svg);
  box.setAttribute("aria-label", `Sync lag over the last 24 hours. Now ${pts[pts.length - 1].lag}, peak ${Math.max(...pts.map((p) => p.lag))} ledgers behind.`);
}

let lastHistory = [], lastChecked = 0, misses = 0;
// One slow or dropped poll (laptop sleep, app window hidden, container restart) is normal;
// only call it "lost" after two in a row, and always say why.
async function getJSON(url) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), 15000);
  try {
    const r = await fetch(url, { signal: ctl.signal });
    if (!r.ok) {
      const body = await r.json().catch(() => ({}));
      throw new Error(`the app answered ${r.status}${body.error ? ": " + body.error : ""}`);
    }
    return await r.json();
  } catch (e) {
    if (e.name === "AbortError") throw new Error("the app took over 15 s to answer");
    if (e instanceof TypeError) throw new Error("the app is not answering (stopped, restarting, or the computer slept)");
    throw e;
  } finally {
    clearTimeout(t);
  }
}
async function load() {
  loading = true;
  let s, h;
  try {
    const wantHist = !lastHistory || Date.now() - histAt >= 10000;
    [s, h] = await Promise.all([getJSON("api/status"), wantHist ? getJSON("api/history") : null]);
    if (h) histAt = Date.now();
  } catch (e) {
    loading = false;
    misses += 1;
    const at = lastChecked ? new Date(lastChecked * 1000).toLocaleTimeString(LOC(), { hour: "2-digit", minute: "2-digit" }) : "";
    const age = at ? ` The panels show the result from ${at}.` : "";
    if (misses >= 2) setLive("lost", at ? `connection lost · showing ${at} · retrying` : "connection lost · retrying");
    else setLive("busy", "slow answer · retrying");
    $("live").title = `Can't read the dashboard data: ${e.message}.${age}`;
    return;
  }
  misses = 0;
  $("live").title = "";
  try {
    renderStatus(s);
    if (h) { lastHistory = h.samples; renderHistory(lastHistory); }
  } catch (e) {
    console.error(e);   // a display bug, not a lost connection
  }
  if (s.report.checked_at !== lastChecked) {
    if (lastChecked && !fast()) document.querySelectorAll(".panel").forEach((p) => { p.classList.remove("flash"); void p.offsetWidth; p.classList.add("flash"); });
    lastChecked = s.report.checked_at;
  }
  loading = false;
  if (["lost", "busy"].includes($("live").dataset.state)) setLive("ok", "live");
  if (!fast()) beat();
  tick();
}

async function recheck() {
  const b = $("recheck");
  if (b.disabled) return;
  b.disabled = true;
  b.classList.add("spinning");
  $("recheck-text").textContent = "Checking...";
  setLive("busy", "checking the node...");
  try {
    const r = await fetch("api/check", POST);
    if (!r.ok) throw new Error(r.status);
    await load();
    $("recheck-text").textContent = "Updated";
  } catch (e) {
    setLive("lost", "check failed · retrying");
    $("recheck-text").textContent = "Check now";
  } finally {
    b.disabled = false;
    b.classList.remove("spinning");
    setTimeout(() => { $("recheck-text").textContent = "Check now"; }, 2000);
  }
}

async function diagnose() {
  const b = $("diagnose");
  if (b.disabled) return;
  b.disabled = true;
  const out = $("diagnosis");
  out.replaceChildren(el("p", { class: "dim" }, "Thinking..."));
  try {
    const d = await fetch("api/diagnose", POST).then((r) => r.json());
    out.replaceChildren(el("p", {}, d.summary));
    if (d.steps && d.steps.length) {
      const ol = el("ol");
      d.steps.forEach((s) => ol.append(el("li", {}, s)));
      out.append(ol);
    }
    if (d.note) out.append(el("p", { class: "dim small" }, d.note));
  } catch (e) {
    out.replaceChildren(el("p", {}, "The doctor could not answer right now."));
  } finally { b.disabled = false; }
}

// Peer details: numbers the helper read from the node's local admin port. No addresses.
function renderCore(s) {
  const core = (s.facts || {}).core, list = $("core-list");
  const row = (k, v) => [el("dt", {}, k), el("dd", {}, v)];
  $("core-age").textContent = core && core.at ? `· ${dur(Math.max(0, (s.now || Date.now() / 1000) - core.at))} ago, refreshed every minute` : "";
  if (!core || core.error) {
    list.replaceChildren(...row("", core ? core.error : (s.mode === "container"
      ? "Connect the Node Doctor agent on your Linux node (Settings) to see peer details."
      : "Not available yet (node container not running, or CORE_PEERS=off).")));
    return;
  }
  const rows = [];
  rows.push(...row("connected", `${core.peers_in + core.peers_out} peers · ${core.peers_in} incoming, ${core.peers_out} outgoing${core.pending ? ` · ${core.pending} connecting` : ""}`));
  if ((core.versions || []).length) rows.push(...row("versions", core.versions.map(([v, n]) => `${v} × ${n}`).join(" · ")));
  const extra = [];
  if (core.longest_s) extra.push(`longest connection ${dur(core.longest_s)}`);
  if (core.latency_ms !== undefined) extra.push(`typical delay ${core.latency_ms} ms`);
  if (extra.length) rows.push(...row("quality", extra.join(" · ")));
  if (core.state) rows.push(...row("core state", core.state));
  list.replaceChildren(...rows);
}

// Network: live ledger activity from the node's own Horizon, plus consensus numbers from the helper.
let netTimer = null;
const SVGNS = "http://www.w3.org/2000/svg";
function svgEl(tag, attrs, text) {
  const n = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  return n;
}
function rate(b) { return b >= 1e6 ? `${(b / 1e6).toFixed(1)} MB/s` : `${Math.round(b / 1e3)} kB/s`; }
function renderNetChart(rows) {
  const box = $("net-chart");
  const W = 600, H = 100, n = rows.length, max = Math.max(1, ...rows.map((r) => r[4]));
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none" });
  const bw = W / Math.max(n, 1);
  rows.forEach((r, i) => {
    const h = r[4] ? Math.max(2, (r[4] / max) * (H - 14)) : 1;
    const bar = svgEl("rect", { x: (i * bw + 0.5).toFixed(1), y: (H - h).toFixed(1), width: Math.max(1, bw - 1).toFixed(1), height: h.toFixed(1), class: r[4] ? "" : "empty" });
    bar.append(svgEl("title", {}, `ledger ${r[0].toLocaleString()} · ${plural(r[2], "transaction")} · ${plural(r[4], "operation")}`));
    svg.append(bar);
  });
  svg.append(svgEl("text", { x: 2, y: 10 }, `max ${max}`));
  box.replaceChildren(svg);
  box.setAttribute("aria-label", `Operations per ledger over the last ${n} ledgers, at most ${max}`);
}
function renderNetwork(d) {
  const err = $("net-error");
  err.hidden = !d.error;
  err.textContent = d.error || "";
  const rows = d.ledgers || [];
  if (rows.length) {
    renderNetChart(rows);
    $("net-span").textContent = dur(Math.max(0, rows[rows.length - 1][1] - rows[0][1]));
    $("net-live").textContent = `· ledger ${rows[rows.length - 1][0].toLocaleString()}`;
  } else {
    $("net-chart").replaceChildren();
    $("net-live").textContent = "";
  }
  const a = [];
  if (d.interval_s !== undefined) a.push(["ledger every", `${d.interval_s} s`]);
  if (d.tx_per_ledger !== undefined) a.push(["transactions", `${d.tx_per_ledger} per ledger${d.tx_per_s !== undefined ? ` · ${d.tx_per_s} per second` : ""}${d.failed ? ` · ${d.failed} failed` : ""}`]);
  if (d.ops_per_ledger !== undefined) a.push(["operations", `${d.ops_per_ledger} per ledger`]);
  if (d.capacity !== undefined) a.push(["ledger capacity", `${Math.round(d.capacity * 100)}% used${d.max_tx_set ? ` (room for ${d.max_tx_set.toLocaleString()} operations per ledger)` : ""}`, d.capacity >= 0.9 ? "warn" : ""]);
  if (d.base_fee !== undefined) a.push(["fees", `${d.base_fee} Pi per operation${d.base_reserve !== undefined ? ` · reserve ${d.base_reserve} Pi` : ""}`]);
  kv($("net-activity"), a);
  const c = d.core, b = [];
  $("net-core-age").textContent = c && c.at ? `· read ${dur(Math.max(0, (d.now || Date.now() / 1000) - c.at))} ago` : "";
  if (!c) {
    b.push(["", (lastStatus || {}).mode === "container"
      ? "Connect the Node Doctor agent on your Linux node (Settings) to see consensus details."
      : "Not available yet (node container not running, or CORE_PEERS=off)."]);
  } else {
    const q = c.quorum || {};
    if (q.agree !== undefined) {
      const total = q.agree + (q.missing || 0) + (q.delayed || 0) + (q.disagree || 0);
      const bad = (q.missing || 0) + (q.disagree || 0);
      const parts = [`${q.agree} of ${total} agree`];
      if (q.missing) parts.push(`${q.missing} missing`);
      if (q.delayed) parts.push(`${q.delayed} delayed`);
      if (q.disagree) parts.push(`${q.disagree} disagreeing`);
      if (q.fail_at !== undefined) parts.push(`stops if ${q.fail_at} fail`);
      b.push(["validators", parts.join(" · "), q.fail_at !== undefined && bad >= q.fail_at ? "fail" : bad || q.delayed ? "warn" : ""]);
    }
    if (q.lag_ms !== undefined) b.push(["this node", `${q.lag_ms} ms behind the validators`]);
    const nw = c.network || {};
    if (nw.nodes !== undefined) b.push(["wider quorum", `${nw.nodes} nodes${nw.intersection === true ? " · all groups overlap (safe)" : nw.intersection === false ? " · groups do not overlap" : ""}`, nw.intersection === false ? "fail" : ""]);
    const qw = d.quorum_watch;
    if (qw && typeof qw.since === "number") {
      const when = (t) => new Date(t * 1000).toLocaleString(LOC(), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
      const events = (qw.events || []).slice(-3).reverse();
      if (!events.length) b.push(["quorum changes", `none since ${when(qw.since)}`]);
      for (const e of events) {
        let text = "", cls = "";
        if (e.kind === "set") {
          const same = e.old.total === e.new.total && e.old.fail_at === e.new.fail_at;
          text = same ? `quorum set: other validators, still ${e.new.total}`
            : `quorum set: ${e.old.total} → ${e.new.total} validators${e.new.fail_at !== null && e.new.fail_at !== undefined ? ` (stops if ${e.new.fail_at} fail)` : ""}`;
          cls = "warn";
        } else if (e.kind === "split") { text = "groups stopped overlapping"; cls = "fail"; }
        else if (e.kind === "joined") text = "groups overlap again";
        else text = `wider quorum: ${e.old} → ${e.new} nodes`;
        b.push(["quorum change", `${when(e.t)} · ${text}`, cls]);
      }
    }
    if (c.protocol !== undefined) b.push(["protocol", `node supports ${c.protocol}${d.protocol !== undefined ? ` · network runs ${d.protocol}` : ""}`, d.protocol !== undefined && d.protocol > c.protocol ? "fail" : ""]);
    if (c.contract_tx_max !== undefined) b.push(["smart contracts", `at most ${plural(c.contract_tx_max, "contract transaction")} per ledger`]);
    if (c.apply_ms !== undefined) b.push(["ledger apply", `${c.apply_ms} ms typical${c.apply_p99_ms !== undefined ? ` · ${c.apply_p99_ms} ms slowest 1%` : ""}`]);
    if (c.publish_ok !== undefined) b.push(["history archive", `${c.publish_ok.toLocaleString()} checkpoints published · ${(c.publish_fail || 0).toLocaleString()} failed`, c.publish_fail ? "warn" : ""]);
    if (c.bytes_in_s !== undefined) b.push(["peer traffic", `${rate(c.bytes_in_s)} in · ${rate(c.bytes_out_s || 0)} out`]);
  }
  kv($("net-consensus"), b);
}
// History: uptime per day and incidents for the 7 days kept on this machine.
let histData = null;
const pct = (v) => (v === null || v === undefined ? "no data" : `${v >= 99.995 ? 100 : v.toFixed(v >= 99.9 ? 2 : 1)}%`);
const dayName = (t) => new Date(t * 1000).toLocaleDateString(LOC(), { weekday: "short", day: "numeric", month: "short" });
const when = (t) => new Date(t * 1000).toLocaleString(LOC(), { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const longDur = (s) => (s < 60 ? `${s} s` : s < 3600 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`);
function incidentLasted(i) {
  return longDur(i.duration_s) + (i.ongoing ? ", still going" : i.cut ? " at least (monitoring stopped)" : "");
}
const warnPart = (w) => (w.warn_s >= 60
  ? `warnings ${longDur(w.warn_s)}${(w.warn_why || []).length ? ` (${whyText(w.warn_why)})` : ""}` : "no warnings");
function windowLine(w) {
  if (!w.n) return "no data yet";
  return `uptime ${pct(w.uptime)} · ${plural(w.incidents, "incident")}${w.down_s ? ` · ${longDur(w.down_s)} down` : ""}` +
    ` · ${warnPart(w)}${w.stalls ? ` · ${plural(w.stalls, "network stall")}` : ""}` +
    `${w.false_alarm_s >= 60 ? ` · ${longDur(w.false_alarm_s)} marked as false alarm` : ""} · monitored ${longDur(w.monitored_s)}`;
}
const causeText = (i) => (i.cause === "network" ? "Pi network" : "your node");
const failedText = (i) => (i.stall_only ? "whole network stopped closing ledgers" : (i.checks || []).map((c) => I18N.t(c)).join(", ") || "not recorded");
const SOURCE_NOTE = {
  node: "From the node itself, kept there for 7 days.",
  "this copy": "From this copy only, while it was running: update the Linux node to 0.6.0 or newer to see the node's own 7 days.",
};
function renderHistoryReport(d) {
  histData = d.error ? null : d;
  $("hist-error").hidden = !d.error;
  $("hist-error").textContent = d.error || "";
  $("hist-copy").disabled = !!d.error;
  if (d.error) return;
  $("hist-node").textContent = d.node_name ? `· ${d.node_name}` : "";
  $("hist-source").textContent = SOURCE_NOTE[d.source] || SOURCE_NOTE.node;
  const tone = (w) => ((w.uptime !== null && w.uptime < 99) || w.warn_s >= 3600 ? "warn" : "");
  kv($("hist-summary"), [["last 24 h", windowLine(d.day), tone(d.day)], ["last 7 days", windowLine(d.week), tone(d.week)]]);
  const days = $("hist-days");
  days.replaceChildren();
  d.days.forEach((b, i) => {
    const col = el("div", { class: "histday" });
    const bar = el("div", { class: "histbar", role: "img", "aria-label": `${dayName(b.start + 43200)}: ${b.n ? `${pct(b.uptime)} without a failure, ${warnPart(b)}, monitored ${longDur(b.monitored_s)}` : "not monitored"}` });
    if (b.n) {
      const seg = (cls, grow) => { const n = el("i", { class: cls }); n.style.flexGrow = String(grow); bar.append(n); };
      for (const k of ["fail", "warn", "ok"]) if (b[k]) seg(k, b[k]);
      const span = i === d.days.length - 1 ? d.now - b.start : 86400;
      const off = Math.max(0, span - b.monitored_s - 900);
      if (off > 3600) seg("off", Math.round(b.n * off / Math.max(1, b.monitored_s)));
    } else bar.append(el("i", { class: "off" }));
    bar.title = bar.getAttribute("aria-label");
    col.append(bar, el("span", { class: b.n && b.uptime < 99 ? "warn" : "" }, b.n ? pct(b.uptime) : "no data"),
      el("span", { class: b.warn_s >= 60 ? "warn small" : "dim small" }, !b.n ? "" : b.warn_s >= 60 ? `warn ${longDur(b.warn_s)}` : "no warnings"),
      el("span", { class: "dim small" }, i === d.days.length - 1 ? "today" : dayName(b.start + 43200)));
    days.append(col);
  });
  const body = $("hist-incidents").tBodies[0];
  body.replaceChildren();
  // One list, newest first: failures, warnings, and what was marked as a false alarm.
  const mark = (start, kind, undo) => {
    const b = el("button", { type: "button", class: "linkbtn",
      title: undo ? "Count this period again" : "Count this period as healthy time. It stays listed here and can be undone." },
      undo ? "undo" : "false alarm");
    b.addEventListener("click", () => markFalseAlarm(start, kind, undo, b));
    return b;
  };
  const rows = [];
  for (const i of d.incidents) {
    rows.push({ t: i.start, cls: i.ongoing && i.cause !== "network" ? "fail" : i.cause === "network" ? "net" : "",
      cells: [when(i.start), incidentLasted(i), causeText(i), failedText(i)],
      act: i.cause === "node" && !i.ongoing ? mark(i.start, "fail", false) : null });
  }
  for (const w of d.warnings || []) {
    rows.push({ t: w.start, cls: "warnrow", cells: [when(w.start), longDur(w.duration_s) + (w.ongoing ? ", still going" : ""), "warning", whyText(w.why) || "not recorded"],
      act: w.ongoing ? null : mark(w.start, "warn", false) });
  }
  for (const f of d.false_alarms || []) {
    rows.push({ t: f.start, cls: "net", cells: [when(f.start), longDur(f.duration_s), "marked as false alarm", whyText(f.why) || "not recorded"],
      act: mark(f.start, f.kind, true) });
  }
  rows.sort((a, b) => b.t - a.t);
  for (const r of rows) {
    const tr = el("tr", r.cls ? { class: r.cls } : {});
    tr.append(...r.cells.map((c) => el("td", {}, c)));
    const last = el("td", { class: "act" });
    if (r.act) last.append(r.act);
    tr.append(last);
    body.append(tr);
  }
  $("hist-incidents").hidden = !rows.length;
  $("hist-none").hidden = !!rows.length;
  $("hist-count").textContent = d.incident_count > d.incidents.length ? `latest ${d.incidents.length} of ${d.incident_count}` : "";
}
async function markFalseAlarm(start, kind, undo, button) {
  button.disabled = true;
  $("hist-copied").textContent = "";
  try {
    const r = await fetch("api/false-alarm", { ...POST, body: JSON.stringify({ start, kind, undo }) });
    const out = await r.json();
    if (!r.ok) throw new Error(out.error || "Could not save it.");
    await loadHistoryReport();
    histAt = 0;                         // the 24 h strip on the main page follows on its next refresh
    $("hist-copied").textContent = I18N.t(undo ? "Counted again." : "Marked as a false alarm.");
  } catch (e) {
    button.disabled = false;
    $("hist-copied").textContent = I18N.t(e.message);
  }
}
function historyText(d) {
  const lines = [`Linux Node Doctor ${d.version} · uptime report${d.node_name ? ` · ${d.node_name}` : ""}${d.demo ? " · demo data" : ""}`,
    `Made ${when(d.now)} · ${SOURCE_NOTE[d.source] || SOURCE_NOTE.node}`,
    `Last 24 h:   ${windowLine(d.day)}`,
    `Last 7 days: ${windowLine(d.week)}`, "", "By day (uptime = share of checks without a failure):"];
  d.days.forEach((b) => lines.push(`  ${dayName(b.start + 43200).padEnd(14)} ${b.n ? `${pct(b.uptime).padEnd(7)} ${warnPart(b)} · monitored ${longDur(b.monitored_s)}` : "not monitored"}`));
  lines.push("", d.incidents.length ? "Incidents (newest first):" : "No incidents in the last 7 days.");
  for (const i of d.incidents) lines.push(`  ${when(i.start)} · ${incidentLasted(i)} · ${causeText(i)} · ${failedText(i)}`);
  if ((d.warnings || []).length) lines.push("", "Warnings (newest first):");
  for (const w of d.warnings || []) lines.push(`  ${when(w.start)} · ${longDur(w.duration_s)}${w.ongoing ? ", still going" : ""} · ${whyText(w.why) || "not recorded"}`);
  if ((d.false_alarms || []).length) lines.push("", "Marked as false alarm by the operator (counted as healthy):");
  for (const f of d.false_alarms || []) lines.push(`  ${when(f.start)} · ${longDur(f.duration_s)} · ${whyText(f.why) || "not recorded"}`);
  return lines.join("\n");
}
async function loadHistoryReport() {
  try { renderHistoryReport(await getJSON(`api/report?tz=${new Date().getTimezoneOffset()}`)); }
  catch (e) { renderHistoryReport({ error: "Node Doctor did not answer. Close and try again." }); }
}
function openHistory() {
  if ($("history").open) return;
  $("hist-copied").textContent = "";
  $("history").showModal();
  $("history-close").focus();
  loadHistoryReport();
}
// Trends: load, memory, swap and the node container's CPU and memory over 24 hours or 7 days.
const TREND = [
  { key: "load", title: "load", unit: "", note: "processes wanting the CPU; steady above the core count means the machine is too busy" },
  { key: "mem", title: "memory", unit: "%", top: 100, warn: 90 },
  { key: "swap", title: "swap", unit: "%", top: 100, note: "idle pages parked on disk; high use matters only when memory is short too" },
  { key: "ccpu", title: "container CPU", unit: "%", note: "100% is one full core" },
  { key: "cmem", title: "container memory", unit: "%", top: 100, warn: 90 },
];
let trendHours = 24;
function trendChart(box, pts, key, t0, t1, top, mark) {
  const W = 320, H = 92, L = 30, R = 6, T = 6, B = 15;
  const max = top || Math.max(1, mark || 0, ...pts.map((p) => p[key])) * 1.1;
  const x = (t) => L + ((t - t0) / (t1 - t0)) * (W - L - R), y = (v) => T + (1 - Math.min(v, max) / max) * (H - T - B);
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none" });
  const add = (tag, a, text) => { const n = svgEl(tag, a, text); svg.append(n); return n; };
  const fmt = (v) => (max >= 10 ? Math.round(v) : v.toFixed(1));
  for (const v of [0, max / 2, max]) {
    add("line", { class: "grid-l", x1: L, y1: y(v), x2: W - R, y2: y(v) });
    add("text", { x: L - 4, y: y(v) + 4, "text-anchor": "end" }, fmt(v));
  }
  const days = (t1 - t0) > 86400 * 2;
  for (let k = 0; k <= 2; k++) {
    const t = t0 + (k * (t1 - t0)) / 2;
    const label = k === 2 ? "now" : days ? new Date(t * 1000).toLocaleDateString(LOC(), { day: "numeric", month: "short" }) : hhmm(t);
    add("text", { x: x(t), y: H - 3, "text-anchor": k === 0 ? "start" : k === 2 ? "end" : "middle" }, I18N.t(label));
  }
  if (mark && mark <= max) add("line", { class: "thr", x1: L, y1: y(mark), x2: W - R, y2: y(mark) });
  // A gap in the readings (Node Doctor was off) breaks the line instead of drawing across it.
  const gap = ((t1 - t0) / 288) * 3.5;
  let d = "";
  pts.forEach((p, i) => { d += `${i && p.t - pts[i - 1].t <= gap ? "L" : "M"}${x(p.t).toFixed(1)},${y(p[key]).toFixed(1)}`; });
  add("path", { class: "line", d });
  box.replaceChildren(svg);
}
function renderTrends(d) {
  $("tr-error").hidden = !d.error;
  $("tr-error").textContent = d.error || "";
  $("tr-node").textContent = d.node_name ? `· ${d.node_name}` : "";
  $("tr-24").setAttribute("aria-selected", String(trendHours === 24));
  $("tr-168").setAttribute("aria-selected", String(trendHours === 168));
  const grid = $("tr-charts");
  grid.replaceChildren();
  const series = d.series || [], t1 = d.now || Date.now() / 1000, t0 = t1 - trendHours * 3600;
  let shown = 0;
  for (const m of TREND) {
    const pts = series.filter((p) => typeof p[m.key] === "number");
    const sum = (d.summary || {})[m.key];
    if (pts.length < 2 || !sum) continue;
    shown += 1;
    const mark = m.key === "load" ? d.cpus : m.warn;
    const high = mark && sum.max >= mark;
    const card = el("div", { class: "trcard" });
    const line = el("p");
    const val = (v) => `${m.unit ? Math.round(v) : v.toFixed(2)}${m.unit}`;
    const stat = (name, v, cls) => { const s = el("span", { class: "nowrap" }); s.append(`${I18N.t(name)} `, el("b", cls ? { class: cls } : {}, val(v))); return s; };
    line.append(stat("now", sum.now), " · ", stat("average", sum.avg), " · ", stat("peak", sum.max, high ? "warn" : ""));
    const box = el("div", { class: "chart", role: "img",
      "aria-label": `${m.title}: now ${val(sum.now)}, average ${val(sum.avg)}, peak ${val(sum.max)}` });
    card.append(el("h3", {}, m.key === "load" && d.cpus ? `load (${plural(d.cpus, "core")})` : m.title), line, box);
    if (m.note) card.title = m.note;
    grid.append(card);
    trendChart(box, pts, m.key, t0, t1, m.top, mark);
  }
  $("tr-empty").hidden = !!d.error || shown > 0;
  const notes = [];
  const pd = d.per_day || {};
  if (typeof pd.mem === "number" && pd.mem >= 1) notes.push(`Memory use is rising about ${pd.mem.toFixed(1)} points a day.`);
  if (typeof pd.swap === "number" && pd.swap >= 1) notes.push(`Swap use is rising about ${pd.swap.toFixed(1)} points a day.`);
  if (notes.length) notes.push("If that keeps up, restart the node's container at a quiet time or give the machine more memory.");
  $("tr-note").replaceChildren(...notes.flatMap((n) => [el("span", {}, n), document.createTextNode(" ")]));
}
async function loadTrends() {
  try { renderTrends(await getJSON(`api/resources?hours=${trendHours}`)); }
  catch (e) { renderTrends({ error: "Node Doctor did not answer. Close and try again." }); }
}
function openTrends() {
  if ($("trends").open) return;
  $("trends").showModal();
  $("trends-close").focus();
  loadTrends();
}
$("open-trends").addEventListener("click", openTrends);
$("trends-close").addEventListener("click", () => $("trends").close());
$("tr-24").addEventListener("click", () => { trendHours = 24; loadTrends(); });
$("tr-168").addEventListener("click", () => { trendHours = 168; loadTrends(); });
$("open-history").addEventListener("click", openHistory);
$("history-close").addEventListener("click", () => $("history").close());
$("hist-copy").addEventListener("click", async () => {
  if (!histData) return;
  try { await navigator.clipboard.writeText(historyText(histData)); $("hist-copied").textContent = "Report copied."; }
  catch (e) { $("hist-copied").textContent = "Could not copy in this window."; }
});

async function loadNetwork() {
  try { renderNetwork(await getJSON("api/network")); }
  catch (e) { renderNetwork({ error: "Node Doctor did not answer. Retrying." }); }
}
function openNetwork() {
  if ($("network").open) return;
  $("network").showModal();
  $("network-close").focus();
  loadNetwork();
  netTimer = setInterval(loadNetwork, 5000);
}
$("network").addEventListener("close", () => { clearInterval(netTimer); netTimer = null; });
$("open-network").addEventListener("click", openNetwork);
$("network-close").addEventListener("click", () => $("network").close());

// Feedback: build a report the user can read, then hand off to GitHub in their own browser.
const ISSUES = "https://github.com/Nexus-PVE/node-doctor/issues/new";
function maskText(t) {
  return String(t).replace(/\b\d{1,3}(\.\d{1,3}){3}\b/g, "x.x.x.x").replace(/\b[0-9a-f]{0,4}(:[0-9a-f]{0,4}){3,7}\b/gi, "x:x")
    .replace(/\b[A-Z2-7]{50,}\b/g, "[id]");
}
function buildReport() {
  const s = lastStatus || {}, r = s.report || {}, i = r.info || {}, p = s.platform || {}, f = s.facts || {};
  const lines = [`Linux Node Doctor ${s.version || "?"} · ${s.mode || "?"} mode${s.demo ? " · demo data" : ""}`];
  lines.push(`App runs on: ${[p.os, p.arch, p.python && `Python ${p.python}`].filter(Boolean).join(" · ") || "unknown"}`);
  const node = [i.core_version && `core ${i.core_version}`, i.horizon_version && `horizon ${i.horizon_version}`,
    i.protocol !== undefined && `protocol ${i.protocol}`, (f.container || {}).image && `image ${(f.container.image.split(":")[1] || f.container.image)}`].filter(Boolean);
  lines.push(`Node: ${node.join(" · ") || "no details"}`);
  lines.push(`Health: ${r.score ?? "--"}/100 (${r.level || "unknown"})`);
  const checks = r.checks || [];
  lines.push(`Checks: ${checks.map((c) => `${c.id} ${c.status}`).join(", ") || "none yet"}`);
  for (const c of checks) if (c.status !== "ok") lines.push(`- ${c.label}: ${c.detail}`);
  if (f.age_s !== undefined) lines.push(`Helper data: ${f.age_s}s old${f.stale ? " (stale)" : ""}${f.agent_error ? ` · agent: ${f.agent_error}` : ""}`);
  else lines.push("Helper data: none");
  lines.push(`Browser: ${navigator.userAgent} · ${window.innerWidth}x${window.innerHeight}`);
  return maskText(lines.join("\n")).slice(0, 3000);
}
function openFeedback() {
  const rep = buildReport();
  $("fb-report").textContent = rep;
  const q = encodeURIComponent(rep);
  $("fb-bug").href = `${ISSUES}?template=bug.yml&report=${q}`;
  $("fb-install").href = `${ISSUES}?template=install-problem.yml&report=${q}`;
  $("fb-idea").href = `${ISSUES}?template=idea.yml`;
  $("fb-note").hidden = true;
  $("feedback").showModal();
  $("feedback-close").focus();
}
$("fb-copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText($("fb-report").textContent); }
  catch (e) { const r = document.createRange(); r.selectNodeContents($("fb-report")); getSelection().removeAllRanges(); getSelection().addRange(r); }
  $("fb-copy").textContent = "Copied";
  setTimeout(() => { $("fb-copy").textContent = "Copy report"; }, 1500);
});
// Some shells (Pi Desktop's app window, strict pop-up blockers) refuse to open a new window.
// Try it ourselves; when that fails, copy the link and show it so it can be pasted into a browser.
async function openOutside(ev) {
  ev.preventDefault();
  const a = ev.currentTarget, note = $("fb-note");
  const short = a.href.split("&report=")[0];
  let w = null;
  try { w = window.open(a.href, "_blank"); if (w) w.opener = null; } catch (e) { w = null; }
  let copied = false;
  try { await navigator.clipboard.writeText(a.href); copied = true; } catch (e) { copied = false; }
  note.replaceChildren(
    document.createTextNode(w ? "Opened in your browser. If nothing appeared, " : "This window cannot open your browser. "),
    document.createTextNode((w ? "the" : "The") + (copied ? " link is copied: paste it into your browser's address bar. " : " link could not be copied. Copy it by hand: ")),
    el("code", {}, short));
  note.hidden = false;
}
for (const id of ["fb-bug", "fb-install", "fb-idea"]) $(id).addEventListener("click", openOutside);
$("open-feedback").addEventListener("click", openFeedback);
$("feedback-close").addEventListener("click", () => $("feedback").close());

// Theme: saved in Settings on the server; cached here so the page opens in it without a flash.
const THEMES = ["default", "dracula", "gruvbox", "nord", "green", "paper"];
function applyTheme(t) {
  const name = THEMES.includes(t) ? t : "default";
  if (name === "default") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = name;
  try { localStorage.setItem("nd-theme", name); } catch (e) { /* private mode */ }
}
try { applyTheme(localStorage.getItem("nd-theme")); } catch (e) { /* private mode */ }
$("f-THEME").addEventListener("change", (ev) => applyTheme(ev.target.value));

// Font: "hermes" = the theme's own font (no data-font). Cached like the theme.
const FONTS = ["hermes", "system", "system-mono", "jetbrains", "cascadia", "plex", "source"];
function applyFont(f) {
  const name = FONTS.includes(f) ? f : "hermes";
  if (name === "hermes") delete document.documentElement.dataset.font;
  else document.documentElement.dataset.font = name;
  try { localStorage.setItem("nd-font", name); } catch (e) { /* private mode */ }
}
try { applyFont(localStorage.getItem("nd-font")); } catch (e) { /* private mode */ }
$("f-FONT").addEventListener("change", (ev) => applyFont(ev.target.value));
$("settings").addEventListener("close", () => { if (lastStatus) { applyTheme(lastStatus.theme); applyFont(lastStatus.font); } });

// Settings tabs (WAI-ARIA tabs pattern: arrow keys move between tabs, Home/End jump).
const TABS = [...document.querySelectorAll('#settings [role="tab"]')];
function showTab(tab, focus) {
  for (const t of TABS) {
    const on = t === tab;
    t.setAttribute("aria-selected", on ? "true" : "false");
    t.tabIndex = on ? 0 : -1;
    $(t.getAttribute("aria-controls")).hidden = !on;
  }
  if (focus) tab.focus();
}
function showTabOf(el) {
  const panel = el && el.closest('[role="tabpanel"]');
  const tab = panel && TABS.find((t) => t.getAttribute("aria-controls") === panel.id);
  if (tab) showTab(tab, false);
}
for (const t of TABS) {
  t.addEventListener("click", () => showTab(t, false));
  t.addEventListener("keydown", (e) => {
    const i = TABS.indexOf(t);
    const next = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: TABS.length - 1 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    showTab(TABS[(next + TABS.length) % TABS.length], true);
  });
}
// All tabs get the height of the tallest one (up to what the window allows), so the dialog
// doesn't jump in size when switching tabs.
function sizeTabs() {
  const panels = TABS.map((t) => $(t.getAttribute("aria-controls")));
  const shown = panels.find((p) => !p.hidden);
  for (const p of panels) p.style.height = "";
  let tallest = 0;
  for (const p of panels) { p.hidden = false; tallest = Math.max(tallest, p.scrollHeight); p.hidden = p !== shown; }
  const dlg = $("settings");
  const room = window.innerHeight - 24 - (dlg.offsetHeight - shown.offsetHeight);
  const h = Math.max(120, Math.min(tallest, room));
  for (const p of panels) p.style.height = `${h}px`;
}
window.addEventListener("resize", () => { if ($("settings").open) sizeTabs(); });
// A save error names a field: open the tab that holds it.
function showTabForError(msg, field) {
  // The server names the field; the label text is only a fallback (it may be translated).
  const input = field && document.querySelector(`#settings-form [name="${CSS.escape(field)}"]`);
  if (input) { showTabOf(input); try { input.focus(); } catch (e) { /* hidden field */ } return; }
  for (const lab of document.querySelectorAll("#settings-form label[for]")) {
    const name = lab.textContent.trim();
    if (name && msg.toLowerCase().includes(name.toLowerCase())) { showTabOf(lab); return; }
  }
}

let mode = "container";
const SECRET_HELP = {
  REMOTE_AGENT_TOKEN: ["Token saved and hidden. Leave the field as it is to keep it, paste a new token to replace it, or type - to remove it.", "Paste the token the installer printed."],
  ALERT_WEBHOOK_URL: ["Link saved and hidden. Leave the field as it is to keep it, paste a new link to replace it, or type - to remove it.",
    "Optional. Phone alerts when the node goes down and recovers: an ntfy topic (https://ntfy.sh/your-topic), a Telegram bot link (https://api.telegram.org/bot<token>/sendMessage?chat_id=<id>), or a Discord or Slack webhook."],
};

async function openSettings(focusId) {
  const dlg = $("settings");
  $("settings-error").textContent = "";
  try {
    const v = await fetch("api/settings").then((r) => r.json());
    dlg.dataset.mode = mode;
    for (const el of $("settings-form").elements) {
      if (!el.name) continue;
      el.removeAttribute("aria-invalid");
      if (el.type === "password") {
        el.value = "";
        const [isSet, notSet] = SECRET_HELP[el.name];
        const saved = v[`${el.name}_set`], end = v[`${el.name}_end`];
        // Show what is stored in the field itself, masked: only the last 4 characters, never the start.
        el.placeholder = saved ? (end ? `saved  ••••••••••••…${end}` : "saved  ••••••••••••") : "";
        $(`h-${el.name}`).textContent = saved ? isSet : notSet;
      } else if (v[el.name] !== undefined) {
        el.value = v[el.name];
      }
    }
    if ($("f-DISK_WARN").selectedIndex < 0) $("f-DISK_WARN").value = "85";
    const g = (lastStatus && lastStatus.grafana) || {};
    const found = g.auto ? grafanaLink(lastStatus) : "";
    $("grafana-found").textContent = !g.auto ? "" : found ? `Found now: ${found}.` : "Not found on port 3000 of the Node address right now.";
    loadUpdate();
    const target = typeof focusId === "string" ? $(focusId) : null;
    if (target) showTabOf(target); else showTab(TABS[0], false);
    dlg.showModal();
    sizeTabs();
    (target || TABS[0]).focus();
  } catch (e) {
    setLive("lost", "could not load settings");
  }
}

async function saveSettings(ev) {
  ev.preventDefault();
  const body = {};
  for (const el of $("settings-form").elements) {
    if (el.name && getComputedStyle(el).display !== "none") body[el.name] = el.value;
  }
  const btn = $("settings-save");
  btn.disabled = true;
  $("settings-error").textContent = "";
  try {
    const r = await fetch("api/settings", {
      method: "POST", headers: { "Content-Type": "application/json", "X-Node-Doctor": "settings" }, body: JSON.stringify(body),
    });
    const d = await r.json();
    if (!r.ok) {
      $("settings-error").textContent = d.error || "Could not save.";
      showTabForError(d.error || "", d.field);
      return;
    }
    if (lastStatus && d.THEME) lastStatus.theme = d.THEME;
    if (lastStatus && d.FONT) lastStatus.font = d.FONT;
    const langChanged = d.UI_LANGUAGE && d.UI_LANGUAGE !== I18N.lang;
    const parts = ["Saved."];
    if (d.REMOTE_AGENT_TOKEN_end && body.REMOTE_AGENT_TOKEN) parts.push(`Agent token ends in …${d.REMOTE_AGENT_TOKEN_end}.`);
    if (d.AGENT_URL) parts.push(`Reading facts from ${d.AGENT_URL}.`);
    const msg = $("settings-error");
    msg.classList.add("ok-msg");
    msg.textContent = parts.map((p) => I18N.t(p)).join(" ");
    await new Promise((r) => setTimeout(r, 1200));
    msg.classList.remove("ok-msg");
    msg.textContent = "";
    $("settings").close();
    if (langChanged && I18N.set(d.UI_LANGUAGE)) { location.reload(); return; }
    await recheck();
  } catch (e) {
    $("settings-error").textContent = "Could not save. Is Node Doctor still running?";
  } finally { btn.disabled = false; }
}

// Software update: the Linux install's root service does the work; the page only asks.
let updPoll = null;
function renderUpdate(u) {
  const tag = $("upd-tag");
  const remote = u.mode === "remote";
  const nodeNewer = remote && u.agent_newer;
  tag.hidden = !(u.newer || nodeNewer);
  if (!tag.hidden) tag.textContent = `update ${u.latest}`;
  let line;
  if (!u.latest) line = `Version ${u.version}. Could not check for a newer one (offline, or UPDATE_CHECK=off).`;
  else if (u.newer) line = `Version ${u.version} installed. Version ${u.latest} is available.`;
  else line = `Version ${u.version}: up to date.`;
  if (remote && u.agent_version) {
    line += ` Linux node: ${u.agent_version}${u.agent_newer ? (u.can_update ? " (press Update now)" : " (run once on the node: sudo node-doctor update)") : ""}.`;
  }
  if (u.mode !== "native" && u.newer && !u.self_update) line += " This copy is updated by installing the new image (Pi Desktop: uninstall, then install again).";
  $("upd-line").textContent = line;
  const nodeSt = u.status || {}, ownSt = u.self_status || {};
  const st = u.self_busy || (ownSt.at || 0) > (nodeSt.at || 0) ? ownSt : nodeSt;
  const busy = u.pending || nodeSt.state === "running" || u.self_busy;
  // The button appears only when there is something it can install: this copy, the node, or both.
  const own = u.self_update && u.newer;
  const node = u.can_update && (remote ? u.agent_newer : u.newer);
  const now = $("upd-now");
  now.hidden = !(own || node || busy);
  now.disabled = busy;
  now.textContent = busy ? "Updating..." : (node && !own && remote ? `Update the Linux node to ${u.latest}` : `Update now to ${u.latest}`);
  $("upd-check").disabled = busy;
  $("upd-status").textContent = u.pending && !u.self_busy ? "Starting within a minute..." : (st.message ? `${st.message} (${new Date(st.at * 1000).toLocaleString(LOC())})` : "");
  return busy;
}
async function loadUpdate(force) {
  try {
    const u = await getJSON(force === true ? "api/update?check=1" : "api/update");
    const busy = renderUpdate(u);
    clearTimeout(updPoll);
    if (busy) updPoll = setTimeout(loadUpdate, 5000);
    else if (lastUpdBusy) { lastUpdBusy = false; setTimeout(() => location.reload(), 1500); }
    if (busy) lastUpdBusy = true;
    return u;
  } catch (e) {
    if (lastUpdBusy) updPoll = setTimeout(loadUpdate, 5000);   // the app restarts while updating
    return null;
  }
}
let lastUpdBusy = false;
$("upd-check").addEventListener("click", async () => {
  const b = $("upd-check");
  b.disabled = true; b.textContent = "Checking...";
  const u = await loadUpdate(true);
  b.textContent = "Check for updates";
  if (!u) { b.disabled = false; $("upd-status").textContent = "Could not check right now."; return; }
  const busy = u.pending || (u.status || {}).state === "running" || u.self_busy;
  if (!busy) $("upd-status").textContent = `Checked at ${new Date().toLocaleTimeString(LOC())}.`;
});
$("upd-now").addEventListener("click", async () => {
  $("upd-now").disabled = true;
  try {
    const r = await fetch("api/update", { method: "POST", headers: { "Content-Type": "application/json", "X-Node-Doctor": "settings" }, body: "{}" });
    const d = await r.json();
    if (!r.ok) { $("upd-status").textContent = d.error || "Could not start the update."; $("upd-now").disabled = false; return; }
    lastUpdBusy = true;
    renderUpdate(d);
    $("upd-now").hidden = false; $("upd-now").disabled = true; $("upd-now").textContent = "Updating...";
    if (!d.self_busy) $("upd-status").textContent = "Starting within a minute...";
    updPoll = setTimeout(loadUpdate, 5000);
  } catch (e) { $("upd-status").textContent = "Could not start the update."; $("upd-now").disabled = false; }
});
$("upd-tag").addEventListener("click", () => openSettings("upd-check"));

// Terminal: hand off to the user's own terminal and keys; show Pi's own status report.
let lastStatus = null;
function shellQuote(t) { return /^[A-Za-z0-9_.@:-]+$/.test(t) ? t : `'${t.replace(/'/g, "")}'`; }
function openTerminal() {
  const s = lastStatus || {};
  const ssh = s.ssh || {};
  const target = ssh.target || "";
  const cmd = target ? `ssh ${shellQuote(target)}` : "";
  $("ssh-cmd").textContent = cmd || "ssh (set the SSH login in Settings)";
  $("ssh-copy").disabled = !cmd;
  const open = $("ssh-open");
  if (target && /^[A-Za-z0-9_.@:-]+$/.test(target)) { open.href = `ssh://${target}`; open.removeAttribute("aria-disabled"); }
  else { open.removeAttribute("href"); open.setAttribute("aria-disabled", "true"); }
  $("ssh-note").textContent = (ssh.set ? "" : "Using the node address. Set your SSH login in Settings (e.g. you@192.168.1.20). ") +
    "Open in Terminal works on macOS and most Linux desktops; on Windows, copy the command into PowerShell.";
  renderCore(s);
  const pn = (s.facts || {}).pinode;
  if (pn && (pn.text || pn.error)) {
    $("pn-text").textContent = pn.text || pn.error;
    $("pn-age").textContent = pn.at ? `· ${dur(Math.max(0, (s.now || Date.now() / 1000) - pn.at))} ago, refreshed every 5 min` : "";
  } else {
    $("pn-age").textContent = "";
    $("pn-text").textContent = s.mode === "container"
      ? "Connect the Node Doctor agent on your Linux node (Settings) to see Pi's own pi-node status report here."
      : "Pi's pi-node command was not found on the node, or PINODE_STATUS=off. Node Doctor shows its report here when it is installed.";
  }
  $("terminal").showModal();
  $("terminal-close").focus();
}
$("ssh-copy").addEventListener("click", async () => {
  const t = $("ssh-cmd").textContent;
  try { await navigator.clipboard.writeText(t); }
  catch (e) { const r = document.createRange(); r.selectNodeContents($("ssh-cmd")); getSelection().removeAllRanges(); getSelection().addRange(r); }
  $("ssh-copy").textContent = "Copied";
  setTimeout(() => { $("ssh-copy").textContent = "Copy"; }, 1500);
});
$("open-terminal").addEventListener("click", openTerminal);
$("terminal-close").addEventListener("click", () => $("terminal").close());
$("open-settings").addEventListener("click", openSettings);
$("connect").addEventListener("click", () => openSettings("f-AGENT_URL"));
$("settings-cancel").addEventListener("click", () => $("settings").close());
$("settings-form").addEventListener("submit", saveSettings);
$("recheck").addEventListener("click", recheck);
$("diagnose").addEventListener("click", diagnose);
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey || e.metaKey || e.altKey || /INPUT|TEXTAREA/.test(e.target.tagName)) return;
  if (document.querySelector("dialog[open]")) return;   // keys belong to the open dialog
  if (e.key === "f") { e.preventDefault(); openFeedback(); }
  if (e.key === "g" && grafanaLink(lastStatus)) { e.preventDefault(); openGrafana(); }
  if (e.key === "n") { e.preventDefault(); openNetwork(); }
  if (e.key === "h") { e.preventDefault(); openHistory(); }
  if (e.key === "u") { e.preventDefault(); openTrends(); }
  if (e.key === "t") { e.preventDefault(); openTerminal(); }
  if (e.key === "s") { e.preventDefault(); openSettings(); }
  if (e.key === "r") recheck();
  if (e.key === "d") diagnose();
});
let rt;
window.addEventListener("resize", () => { clearTimeout(rt); rt = setTimeout(() => renderChart(lastHistory), 150); });

load().finally(poll);
loadUpdate();
setInterval(loadUpdate, 30 * 60 * 1000);
// Reads results only; the node is checked on the server's interval.
function poll() { setTimeout(async () => { await load(); poll(); }, fast() ? 1000 : 10000); }
setInterval(tick, 1000);

$("alert-test").addEventListener("click", async () => {
  const btn = $("alert-test"), st = $("alert-status");
  btn.disabled = true;
  st.textContent = "Sending...";
  try {
    const r = await fetch("api/alert-test", { method: "POST", headers: { "Content-Type": "application/json", "X-Node-Doctor": "settings" }, body: "{}" }).then((x) => x.json());
    st.textContent = r.message || r.error || "Done";
  } catch (e) {
    st.textContent = "Could not reach the dashboard.";
  } finally {
    btn.disabled = false;
  }
});

// Nodes: this node plus the agents added on this page. Text only (textContent), no HTML from agents.
let nodesTimer = null;
const LEVEL_TEXT = { ok: "OK", warn: "WARN", fail: "FAIL" };
function renderNodes(d) {
  const tb = $("nodes-table").tBodies[0];
  if (d.error) { $("nodes-live").textContent = d.error; return; }
  $("nodes-live").textContent = `${d.nodes.length} ${d.nodes.length === 1 ? "node" : "nodes"} · ${hhmm(d.now)}`;
  let saved = 0;
  tb.replaceChildren(...d.nodes.map((n) => {
    const tr = el("tr");
    const name = el("td", { class: "strong" }, n.name || n.url || "node");
    if (n.self && n.name !== "This node") name.append(el("span", { class: "dim small" }, " (this one)"));
    tr.append(name);
    if (!n.ok) {
      tr.append(el("td", { class: "st fail" }, "DOWN"), el("td", { colspan: "7", class: "dim" }, n.error || "No answer."));
    } else {
      const lvl = n.level || "unknown";
      const behind = typeof n.lag === "number" ? n.lag.toLocaleString() : "?";
      const proto = n.protocol === undefined || n.protocol === null ? "?" :
        (n.supported_protocol !== null && n.network_protocol !== null && n.supported_protocol < n.network_protocol ? `${n.protocol} UPDATE` : String(n.protocol));
      const peers = n.peers_in === null || n.peers_in === undefined ? "?" : `${n.peers_in} / ${n.peers_out ?? "?"}`;
      const wrong = [...(n.failing || []), ...(n.warning || [])].join(", ") || "nothing";
      tr.append(
        el("td", { class: `st ${lvl}` }, LEVEL_TEXT[lvl] || "?"),
        el("td", {}, n.score ?? "?"),
        el("td", { class: n.lag === 0 ? "st ok" : n.lag > 60 ? "st fail" : n.lag ? "behind-n" : "" }, behind),
        el("td", {}, peers),
        el("td", { class: proto.includes("UPDATE") ? "st fail" : "" }, proto),
        el("td", {}, n.uptime_24h === null || n.uptime_24h === undefined ? "?" : `${n.uptime_24h}%`),
        el("td", { class: "dim" }, n.checked_at ? `${dur(Math.max(0, Math.round(d.now - n.checked_at)))} ago` : "?"),
        el("td", { class: wrong === "nothing" ? "dim" : "" }, wrong));
    }
    const rm = el("td");
    if (!n.self) {
      const idx = saved++;
      const b = el("button", { type: "button", class: "linkbtn", title: `Remove ${n.name || n.url}` }, "remove");
      b.addEventListener("click", () => changeNodes({ remove: idx }));
      rm.append(b);
    }
    tr.append(rm);
    return tr;
  }));
}
async function loadNodes() {
  try { renderNodes(await getJSON("api/nodes")); }
  catch (e) { renderNodes({ error: "Node Doctor did not answer. Retrying." }); }
}
async function changeNodes(body) {
  $("nodes-error").textContent = "";
  try {
    const r = await fetch("api/nodes", { method: "POST", headers: { "Content-Type": "application/json", "X-Node-Doctor": "settings" }, body: JSON.stringify(body) });
    const d = await r.json();
    if (!r.ok) { $("nodes-error").textContent = d.error || "Could not save."; return false; }
    renderNodes(d);
    return true;
  } catch (e) { $("nodes-error").textContent = "Could not reach Node Doctor."; return false; }
}
function openNodes() {
  if ($("nodes").open) return;
  $("nodes").showModal();
  $("nodes-close").focus();
  loadNodes();
  nodesTimer = setInterval(loadNodes, 10000);
}
$("nodes").addEventListener("close", () => { clearInterval(nodesTimer); nodesTimer = null; });
$("open-nodes").addEventListener("click", openNodes);
$("nodes-close").addEventListener("click", () => $("nodes").close());
$("nodes-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ok = await changeNodes({ add: { name: $("n-name").value, address: $("n-address").value, token: $("n-token").value } });
  if (ok) { $("n-name").value = ""; $("n-address").value = ""; $("n-token").value = ""; }
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "m" || e.metaKey || e.ctrlKey || e.altKey || document.querySelector("dialog[open]")) return;
  if (["INPUT", "SELECT", "TEXTAREA"].includes((e.target.tagName || ""))) return;
  e.preventDefault(); openNodes();
});

// Grafana: the link set in Settings, else Grafana found on port 3000 of the node address
// (on the node itself: the host name this page was opened with). Pi Desktop's window can't
// open a browser, so when window.open is refused the link is copied and shown instead.
function grafanaLink(s) {
  const g = (s && s.grafana) || {};
  if (g.url) return g.url;
  if (g.same_host && location.hostname) {
    const h = location.hostname.includes(":") ? `[${location.hostname}]` : location.hostname;
    return `http://${h}:${g.port || 3000}`;
  }
  return "";
}
async function openGrafana() {
  const url = grafanaLink(lastStatus);
  if (!url) return;
  let w = null;
  try { w = window.open(url, "_blank"); if (w) w.opener = null; } catch (e) { w = null; }
  const note = $("grafana-note");
  if (w) { note.textContent = ""; return; }
  let copied = false;
  try { await navigator.clipboard.writeText(url); copied = true; } catch (e) { copied = false; }
  note.textContent = copied ? `This window can't open your browser. Link copied: paste it in your web browser. (${url})` : `Open in your browser: ${url}`;
  setTimeout(() => { note.textContent = ""; }, 12000);
}
$("open-grafana").addEventListener("click", openGrafana);

// Maintenance mode
function renderMaintenance(m) {
  if (!m) return;
  const on = !!m.on;
  $("maint-line").textContent = on ? (m.until ? `On until ${hhmm(m.until)}. Alerts are paused.` : "On until you end it. Alerts are paused.") : "Off.";
  $("maint-start").hidden = on;
  $("maint-len").hidden = on;
  $("maint-end").hidden = !on;
  const badge = $("maint-badge");
  if (badge) {
    badge.hidden = !on;
    badge.textContent = on ? (m.until ? `maintenance until ${hhmm(m.until)}` : "maintenance") : "";
  }
}
async function setMaintenance(minutes) {
  $("maint-status").textContent = "";
  try {
    const r = await fetch("api/maintenance", { method: "POST", headers: { "Content-Type": "application/json", "X-Node-Doctor": "settings" }, body: JSON.stringify({ minutes }) });
    const d = await r.json();
    if (!r.ok) { $("maint-status").textContent = d.error || "Could not change it."; return; }
    if (lastStatus) lastStatus.maintenance = d;
    renderMaintenance(d);
  } catch (e) { $("maint-status").textContent = "Could not reach Node Doctor."; }
}
$("maint-start").addEventListener("click", () => setMaintenance(parseInt($("maint-len").value, 10)));
$("maint-end").addEventListener("click", () => setMaintenance(0));
$("maint-badge").addEventListener("click", () => openSettings());
