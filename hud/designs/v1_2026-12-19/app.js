// Alfred HUD. Live data arrives once a second from /events (hud/service.py); config.json says
// which panels go where. To add a panel: write a function in PANELS that returns HTML for the
// data, then list its name in config.json. Every value comes from Alfred; a missing one shows "—".
{
const NS = "http://www.w3.org/2000/svg";
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const get = (o, key) => key.split(".").reduce((a, k) => (a == null ? a : a[k]), o);
const dash = v => (v == null || v === "" ? '<span class="none">—</span>' : esc(v));
const pct = (a, b) => (a != null && b ? Math.min(100, Math.round(100 * a / b)) : 0);
const duration = s => s == null ? null : `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
const median = xs => xs.length ? [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)] : null;

let config = null, data = {}, state = "standby", wasOnline = null, onlineUntil = 0;

// ---- panels -----------------------------------------------------------------------------
const panel = (title, small, body, extra = "") => `<div class="panel ${extra}"><h2>${title} <small>${small}</small></h2>${body}</div>`;
const meter = (label, value, fill) => `<div class="row"><span class="label">${label}</span><span class="val">${value}</span></div><div class="meter"><i style="width:${fill}%"></i></div>`;
const rows = (items, cells, empty) => items && items.length
  ? `<table>${items.map(i => `<tr>${cells(i)}</tr>`).join("")}</table>`
  : `<p class="label">${empty}</p>`;

const PANELS = {
  node: d => panel("LOCAL NODE", "RTX 5050",
    meter("VRAM", d.gpu ? `${d.gpu.vram_used} / ${d.gpu.vram_total} GB` : dash(), pct(d.gpu?.vram_used, d.gpu?.vram_total)) +
    meter("SYSTEM RAM", d.ram ? `${d.ram.used} / ${d.ram.total} GB` : dash(), pct(d.ram?.used, d.ram?.total)) +
    `<div class="row"><span class="label">GPU</span><span class="val">${d.gpu ? `${d.gpu.temp} °C · ${d.gpu.util} %` : dash()}</span></div>`),
  schedule: d => panel("TODAY", "IST", rows(
    [...(d.schedule || []), ...(d.reminders || []).filter(r => r.day === today()).map(r => ({ ...r, warn: true }))]
      .sort((a, b) => a.t.localeCompare(b.t)),
    i => `<td class="t${i.warn ? " warn" : ""}">${esc(i.t)}</td><td class="${i.warn ? "warn" : ""}">${i.warn ? "Reminder: " : ""}${esc(i.text)}</td>`,
    d.schedule == null ? "Calendar not connected" : "Nothing scheduled")),
  pulse: d => {
    const lat = d.latency || [], p50 = median(lat), pts = lat.slice(-20);
    const line = pts.length > 1 ? pts.map((v, i) => `${(300 * i / (pts.length - 1)).toFixed(0)},${(44 - Math.min(v / 3, 1) * 40).toFixed(1)}`).join(" ") : "";
    return panel("SYSTEM PULSE", "THIS SESSION",
      `<div class="row"><span class="label">VOICE REPLY p50</span><span class="val">${p50 == null ? dash() : `${p50} s`}</span></div>` +
      `<svg class="spark" viewBox="0 0 300 46" preserveAspectRatio="none" aria-hidden="true"><polyline class="ring glow" stroke-width="1.4" points="${line}"/></svg>` +
      `<div class="row" style="margin-top:10px"><span class="label">BRAIN</span><span class="val">${d.model ? (d.model.loaded ? "LOADED" : "ASLEEP") : dash()}</span></div>` +
      `<div class="row"><span class="label">NETWORK</span><span class="val">${d.online == null ? dash() : d.online ? "ONLINE" : '<span class="err">OFFLINE</span>'}</span></div>`,
      "grow");
  },
  agents: d => panel("AGENTS", `${(d.agents_working || []).length} ACTIVE`, config.agents.map(a => {
    const on = (d.agents_working || []).includes(a);
    return `<div class="agent"><span class="dot${on ? " on" : ""}"></span><span>${esc(a)}</span><span class="${on ? "ok" : "label"}">${on ? "WORKING" : "IDLE"}</span></div>`;
  }).join("")),
  activity: d => panel("ACTIVITY", "LATEST FIRST", rows(d.activity,
    i => `<td class="t">${esc(i.t)}</td><td class="a">${esc(i.agent)}</td><td class="${i.kind === "err" ? "err" : ""}">${esc(i.text)}</td>`,
    "No tool calls yet"), "grow"),
  weather: d => panel("WEATHER", d.weather ? esc(d.weather.place).toUpperCase() : "",
    d.weather ? `<div class="row"><span class="val" style="font-size:24px">${esc(d.weather.now_c)} °C</span><span class="label">${esc(d.weather.now).toUpperCase()} · RAIN ${esc(d.weather.rain)} %</span></div><div class="label">TODAY ${esc(d.weather.min_c)}–${esc(d.weather.max_c)} °C</div>`
      : `<p class="label">${dash()}</p>`),
  approvals: d => d.approvals && d.approvals.length
    ? panel("WAITING ON YOU", `${d.approvals.length} REQUEST${d.approvals.length > 1 ? "S" : ""}`,
      `<p class="q">${esc(d.approvals[0].q)}?</p><p class="how">Say <b>"approve"</b> or <b>"deny"</b>, or use the web chat.</p>`, "ask")
    : panel("APPROVALS", "", `<p class="label">Nothing waiting on you</p>`),
  reminders: d => panel("REMINDERS", `${(d.reminders || []).length} SET`, rows(d.reminders?.slice(0, 3),
    i => `<td class="t">${esc(i.t)}</td><td>${esc(i.text)}${i.day !== today() ? ` <span class="label">${esc(i.day)}</span>` : ""}</td>`,
    'Say "remind me at…"')),
  tasks: d => panel("TASKS", `${(d.tasks || []).filter(t => t.status === "running").length} RUNNING`, rows(d.tasks?.slice(0, 4),
    i => `<td class="t">${esc(i.t)}</td><td class="${i.status === "failed" ? "err" : i.status === "running" ? "" : "ok"}">${i.status === "running" ? "… " : i.status === "done" ? "✓ " : "✗ "}${esc(i.text)}</td>`,
    'Say "…and tell me when it\'s done"')),
  cards: d => panel("REVISION", d.cards ? `${d.cards.due} DUE` : "", rows(d.cards?.next,
    i => `<td class="t">${esc(i.topic)}</td><td>${esc(i.q)}</td>`, 'Say "quiz me" or "save a card"')),
};

const today = () => new Date().toLocaleDateString("en-GB", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short" });

function render() {
  for (const col of ["left", "right", "bottom"])
    $(col).innerHTML = config[col].map(name => (PANELS[name] ? PANELS[name](data) : "")).join("");
  $("trust").textContent = data.trust ?? "—";
  $("llm").textContent = data.model?.name ? data.model.name.split(":")[0].toUpperCase() : "—";
  $("callouts").innerHTML = config.callouts.map(c => {
    const v = get(data, c.key);
    return `<div class="callout${c.side === "l" ? " l" : ""}" style="${esc(c.pos)}"><span class="wire"></span><span class="tag">${esc(c.label)}<span>${v == null ? "—" : esc(v) + esc(c.unit || "")}</span></span></div>`;
  }).join("");
  $("stats").innerHTML = config.stats.map(s => {
    const v = get(data, s.key);
    return `<div class="stat"><span class="label">${esc(s.label)}</span><span class="val">${dash(s.fmt === "duration" ? duration(v) : v)}${v == null ? "" : esc(s.unit || "")}</span></div>`;
  }).join("");
  ring();
}

// ---- the core: real values drive the segments, gauges, agent nodes and readout -------------
const P = (r, deg) => [300 + r * Math.cos((deg - 90) * Math.PI / 180), 300 + r * Math.sin((deg - 90) * Math.PI / 180)];
function buildCore() {
  $("markers").setAttribute("d", [45, 135, 225, 315].map(a => {
    const [x1, y1] = P(286, a - 2.2), [x2, y2] = P(286, a + 2.2), [x3, y3] = P(276, a);
    return `M${x1} ${y1} L${x2} ${y2} L${x3} ${y3} Z`; }).join(" "));
  for (let i = 0; i < 120; i++) {
    const long = i % 10 === 0, [x1, y1] = P(270, i * 3), [x2, y2] = P(long ? 290 : 280, i * 3);
    const l = document.createElementNS(NS, "line");
    Object.entries({ x1, y1, x2, y2, class: "ring", "stroke-width": long ? 1.6 : 0.8, opacity: long ? 0.9 : 0.45 }).forEach(([k, v]) => l.setAttribute(k, v));
    $("ticks").appendChild(l);
  }
  for (let i = 0; i < 48; i++) {
    const [x0, y0] = P(250, i * 7.5 + 0.9), [x1, y1] = P(250, i * 7.5 + 6.6), seg = document.createElementNS(NS, "path");
    seg.setAttribute("d", `M${x0} ${y0} A250 250 0 0 1 ${x1} ${y1}`); seg.setAttribute("stroke-width", 6);
    $("segments").appendChild(seg);
  }
  $("hex").setAttribute("points", config.agents.map((_, i) => P(168, i * 360 / config.agents.length).join(",")).join(" "));
  config.agents.forEach((name, i) => {
    const [cx, cy] = P(168, i * 360 / config.agents.length), c = document.createElementNS(NS, "circle");
    Object.entries({ cx, cy, r: 5, class: "ring", "stroke-width": 1.5, fill: "var(--bg)" }).forEach(([k, v]) => c.setAttribute(k, v));
    c.dataset.agent = name; $("nodes").appendChild(c);
  });
}
function gauge(id, frac) {
  const el = $(id), len = el.getTotalLength();
  el.setAttribute("stroke-dasharray", `${len * Math.max(0, Math.min(frac, 1))} ${len}`);
}
function ring() {
  const vram = data.gpu ? data.gpu.vram_used / data.gpu.vram_total : 0;
  [...$("segments").children].forEach((seg, i) => {
    const lit = i / 48 < vram;
    seg.setAttribute("class", lit ? "ring glow" : "ring"); seg.setAttribute("opacity", lit ? 0.85 : 0.12);
  });
  gauge("gaugeL", data.ram ? data.ram.used / data.ram.total : 0);
  const p50 = median(data.latency || []);
  gauge("gaugeR", p50 == null ? 0 : p50 / config.latency_target_s);
  const working = data.agents_working || [];
  $("nodes").querySelectorAll("circle").forEach(c => {
    const on = working.includes(c.dataset.agent);
    c.setAttribute("fill", on ? "var(--signal)" : "var(--bg)"); c.classList.toggle("glow", on);
  });
  const lat = (data.latency || []).at(-1);
  const R = {
    standby: [`${working.length} / ${config.agents.length}`, "AGENTS ACTIVE"],
    listening: ["● ● ●", "LISTENING"],
    thinking: [`${working.length} / ${config.agents.length}`, "AGENTS WORKING"],
    speaking: [lat == null ? "—" : `${lat} s`, "REPLY LATENCY"],
    looking: ["EYE", "LOOKING AT YOUR SCREEN"],
  }[state] || ["—", ""];
  $("bigReadout").textContent = R[0]; $("subReadout").textContent = R[1];
  $("bigReadout").classList.toggle("err", state === "looking");  // FR-16: red while capturing
}

// ---- CAD viewer (FR-15): the newest drawing or STAAD frame, for viewer_seconds ------------
let shownMtime = 0, dismissedMtime = 0;
function frameSVG(f) {
  const pts = Object.values(f.nodes), xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const span = Math.max(x1 - x0, y1 - y0, 1e-6), s = 440 / span;
  const X = x => 300 + (x - (x0 + x1) / 2) * s, Y = y => 300 - (y - (y0 + y1) / 2) * s;
  const disp = f.disp_mm || {}, maxD = Math.max(1e-9, ...Object.values(disp).map(d => Math.hypot(d[0], d[1])));
  const k = 0.06 * span / (maxD / 1000);  // the biggest movement is drawn as 6 % of the frame
  const at = (n, bent) => { const [x, y] = f.nodes[n], d = bent && disp[n] ? disp[n] : [0, 0];
    return [X(x + d[0] / 1000 * k), Y(y + d[1] / 1000 * k)]; };
  const members = Object.entries(f.members).map(([m, [a, b]]) => {
    const [ax, ay] = at(a), [bx, by] = at(b);
    return `<line class="member${+m === f.max_moment_member ? " hot" : ""}" x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}"/>`; }).join("");
  const bent = f.disp_mm ? Object.values(f.members).map(([a, b]) => {
    const [ax, ay] = at(a, true), [bx, by] = at(b, true);
    return `<line class="bent" x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}"/>`; }).join("") : "";
  const supports = (f.supports || []).map(n => { const [x, y] = at(n);
    return `<path fill="none" class="member" d="M${x} ${y} l-10 16 h20 Z"/>`; }).join("");
  return `<svg viewBox="0 0 600 600">${bent}${members}${supports}</svg>`;
}
function viewer() {
  const c = data.latest_cad, el = $("viewer");
  if (c && state === "listening") dismissedMtime = c.mtime;  // waking Alfred clears the viewer
  const show = c && c.mtime > dismissedMtime && Date.now() / 1000 - c.mtime < config.viewer_seconds;
  el.hidden = !show; $("core").classList.toggle("viewing", !!show);
  if (!show || c.mtime === shownMtime) return;
  shownMtime = c.mtime;
  $("viewerName").textContent = c.name;
  if (c.kind === "board") {
    $("viewerKind").textContent = "WHITEBOARD";
    $("viewerArt").innerHTML = `<div class="board">${c.lines.map(l => `<p>${esc(l)}</p>`).join("")}</div>`;
    $("viewerCheck").textContent = "From Alfred's explanation";
  } else if (c.kind === "drawing") {
    $("viewerKind").textContent = "AUTOCAD DRAWING";
    $("viewerArt").innerHTML = `<img alt="" src="${esc(c.url)}?t=${c.mtime}">`;
    $("viewerCheck").textContent = "Saved in CAD_Projects · verify against the codes before use";
  } else {
    const f = c.frame;
    $("viewerKind").textContent = `STAAD FRAME${f.case ? ` · LOAD CASE ${f.case}` : ""}`;
    $("viewerArt").innerHTML = frameSVG(f);
    $("viewerCheck").textContent = f.sum_reactions_kn == null ? "Not analysed yet"
      : `Σ reactions ${f.sum_reactions_kn} kN vs load ${f.applied_kn ?? "—"} kN · max moment ${f.max_moment_knm} kN·m (member ${f.max_moment_member}, bright)`;
  }
}

// ---- online / offline and the greeting ----------------------------------------------------
const SUB = {
  standby: "ALL SYSTEMS NOMINAL", listening: "GO AHEAD, SIR",
  thinking: "WORKING ON IT", speaking: "SPEAKING",
};
function headline() {
  const online = data.online !== false;  // unknown counts as online until the first check
  if (wasOnline !== null && online && !wasOnline) onlineUntil = Date.now() + 8000;  // just came back
  wasOnline = online;
  document.body.classList.toggle("offline", !online);
  const msg = !online ? "SYSTEMS OFFLINE" : Date.now() < onlineUntil ? "SYSTEMS ONLINE" : "";
  $("netStatus").textContent = msg;
  $("subtitle").textContent = msg || SUB[state] || "";
}

function clock() {
  const d = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" })), p = n => String(n).padStart(2, "0");
  $("clock").textContent = `${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
  $("date").textContent = d.toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short" }).toUpperCase();
  const h = d.getHours();
  $("greeting").innerHTML = `Good ${h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"}, <em>sir</em>.`;
  headline();
}

// ---- motion: calm on standby, alive when working, none when the wallpaper is covered -------
let rot = 0, rot2 = 0, sweepRot = 0, last = performance.now();
const t0 = performance.now(), reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
function frame(now) {
  requestAnimationFrame(frame);
  const fps = data.covered ? 0 : state === "standby" ? config.fps.standby : config.fps.active;
  if (!fps || now - last < 1000 / fps) return;
  const dt = Math.min((now - last) / 1000, 0.5), t = (now - t0) / 1000; last = now;
  if (reduce) return;
  const speed = state === "thinking" ? 40 : state === "standby" ? 0 : 6;
  rot += speed * dt; rot2 -= speed * 1.7 * dt;
  const spin = (id, deg) => $(id).setAttribute("transform", `rotate(${deg} 300 300)`);
  spin("arcs", rot); spin("inner", rot2); spin("ticks", rot * 0.15); spin("bezel", -rot * 0.25);
  spin("dash1", rot * 0.6); spin("dash2", rot2 * 0.4);
  const sweeping = state === "listening" || state === "thinking";
  sweepRot += (sweeping ? (state === "thinking" ? 120 : 45) : 0) * dt;
  spin("sweep", sweepRot); $("sweep").setAttribute("opacity", sweeping ? 1 : 0);
  const breath = state === "standby" ? 0.55 + 0.45 * Math.sin(t * 2 * Math.PI / 4.5) : 1;
  $("pulse").setAttribute("r", 8 + 4 * breath); $("pulse").setAttribute("opacity", 0.5 + 0.5 * breath);
  let d = "M150 300";
  for (let x = 0; x <= 300; x += 6) {
    const amp = state === "listening" ? 18 + 14 * Math.sin(t * 3) : state === "speaking" ? 30 + 20 * Math.sin(t * 7) : 0;
    d += ` L${150 + x} ${300 + Math.sin(Math.PI * x / 300) * amp * Math.sin(x / 9 + t * 9) * Math.sin(x / 23 - t * 4)}`;
  }
  $("wave").setAttribute("d", d);
}

// ---- start --------------------------------------------------------------------------------
fetch("config.json").then(r => r.json()).then(c => {
  config = c; buildCore(); render(); clock(); setInterval(clock, 1000);
  requestAnimationFrame(frame);
  const source = new EventSource("events");
  source.onmessage = e => {
    data = JSON.parse(e.data);
    data.latency_last = (data.latency || []).at(-1) ?? null;
    if (data.state !== state) { state = data.state; document.body.dataset.state = state; $("stateText").textContent = state.toUpperCase(); }
    render(); headline(); viewer();
  };
});
}
