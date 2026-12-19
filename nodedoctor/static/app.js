"use strict";
const $ = (id) => document.getElementById(id);
const LABEL = { ok: "OK", warn: "Check", fail: "Problem", unknown: "Unknown" };
const HEAD = {
  ok: "Your node is healthy",
  warn: "Your node needs a look",
  fail: "Your node has a problem",
  unknown: "Can't tell yet",
};

function el(tag, attrs = {}, text) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  return n;
}

function renderStatus(s) {
  const r = s.report;
  $("score").dataset.level = r.level;
  $("score-num").textContent = r.level === "unknown" ? "--" : r.score;
  $("headline").textContent = HEAD[r.level] || HEAD.unknown;
  const parts = [];
  if (r.lag !== null && r.lag !== undefined) parts.push(`${r.lag} ledgers behind`);
  if (s.uptime_24h !== null) {
    const fullDay = (s.monitored_seconds || 0) >= 23 * 3600;
    parts.push(`healthy ${s.uptime_24h}% ${fullDay ? "of the last 24 h" : "since monitoring started"}`);
  }
  parts.push(`checked ${new Date(r.checked_at * 1000).toLocaleTimeString()}`);
  $("subline").textContent = parts.join(" · ");
  const ul = $("checks");
  ul.replaceChildren();
  for (const c of r.checks) {
    const li = el("li");
    li.append(el("span", { class: `badge ${c.status}` }, LABEL[c.status] || c.status));
    const d = el("div");
    d.append(el("strong", {}, c.label), el("br"), el("span", { class: "muted" }, c.detail));
    li.append(d);
    ul.append(li);
  }
  $("ai-mode").textContent = s.ai === "ai"
    ? "Uses the AI model you chose at install. Only the check results above are sent."
    : "Uses built-in advice. Pick an AI model in the install settings for a fuller explanation.";
  $("version").textContent = `v${s.version}`;
}

function renderChart(samples) {
  const box = $("chart");
  const pts = samples.filter((p) => p.lag !== null);
  if (pts.length < 2) { box.textContent = "Not enough data yet. Check back in a few minutes."; return; }
  const W = 800, H = 220, L = 44, R = 10, T = 10, B = 26;
  const t0 = pts[0].t, t1 = pts[pts.length - 1].t;
  const maxLag = Math.max(20, ...pts.map((p) => p.lag));
  const x = (t) => L + ((t - t0) / Math.max(1, t1 - t0)) * (W - L - R);
  const y = (v) => T + (1 - v / maxLag) * (H - T - B);
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const add = (tag, a, text) => {
    const n = document.createElementNS(ns, tag);
    for (const [k, v] of Object.entries(a)) n.setAttribute(k, v);
    if (text !== undefined) n.textContent = text;
    svg.append(n); return n;
  };
  add("rect", { class: "band", x: L, y: y(10), width: W - L - R, height: y(0) - y(10) });
  add("line", { class: "axis", x1: L, y1: y(0), x2: W - R, y2: y(0) });
  for (const v of [0, Math.round(maxLag / 2), maxLag]) add("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end" }, v);
  const fmt = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  add("text", { x: L, y: H - 6 }, fmt(t0));
  add("text", { x: W - R, y: H - 6, "text-anchor": "end" }, fmt(t1));
  add("path", { class: "line", d: pts.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)},${y(p.lag).toFixed(1)}`).join("") });
  box.replaceChildren(svg);
}

async function load() {
  try {
    const [s, h] = await Promise.all([fetch("api/status").then((r) => r.json()), fetch("api/history").then((r) => r.json())]);
    renderStatus(s);
    renderChart(h.samples);
  } catch (e) {
    $("headline").textContent = "Node Doctor could not load its data.";
  }
}

$("recheck").addEventListener("click", async (ev) => {
  ev.target.disabled = true;
  try { await fetch("api/check", { method: "POST" }); await load(); } finally { ev.target.disabled = false; }
});

$("diagnose").addEventListener("click", async (ev) => {
  ev.target.disabled = true;
  const out = $("diagnosis");
  out.textContent = "Thinking...";
  try {
    const d = await fetch("api/diagnose", { method: "POST" }).then((r) => r.json());
    out.replaceChildren(el("p", {}, d.summary));
    if (d.steps && d.steps.length) {
      const ol = el("ol");
      d.steps.forEach((s) => ol.append(el("li", {}, s)));
      out.append(ol);
    }
    if (d.note) out.append(el("p", { class: "muted" }, d.note));
  } catch (e) {
    out.textContent = "The doctor could not answer right now.";
  } finally { ev.target.disabled = false; }
});

load();
setInterval(load, 60000);
