// Alfred HUD MK II. Live data arrives once a second from /events (hud/service.py); config.json says
// which panels go where. To add a panel: write a function in PANELS that returns HTML for the
// data, then list its name in config.json. Every value comes from Alfred; a missing one shows "—".
{
const $ = id => document.getElementById(id);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const dash = v => (v == null || v === "" ? '<span class="none">—</span>' : esc(v));
const pct = (a, b) => (a != null && b ? Math.min(100, Math.round(100 * a / b)) : 0);
const duration = s => s == null ? null : `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
const median = xs => xs.length ? [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)] : null;
const pad = n => String(n).padStart(2, "0");
const today = () => new Date().toLocaleDateString("en-GB", { day: "2-digit", month: "short" });

let config = null, data = {}, state = "standby", wasOnline = null, onlineUntil = 0;
const gpuHistory = [];

// the stage is drawn at 1920x1200 and scaled to the screen
const stage = $("stage");
const fit = () => stage.style.transform = `translate(-50%,-50%) scale(${Math.min(innerWidth / 1920, innerHeight / 1200)})`;
addEventListener("resize", fit); fit();

// ---- panels -----------------------------------------------------------------------------
const panel = (title, small, body, extra = "") => `<div class="p ${extra}"><h3><span class="lbl">${title}</span><span class="dim">${small}</span></h3>${body}</div>`;
const row = (k, v) => `<div class="row"><span class="k">${k}</span><span>${v}</span></div>`;
const seg = (v, n = 26) => `<div class="seg">${Array.from({ length: n }, (_, i) => `<i class="${i < v * n / 100 ? (v > 85 ? "hot" : "on") : ""}"></i>`).join("")}</div>`;
const meter = (k, v, fill) => row(k, v) + seg(fill);

const PANELS = {
  system: d => panel("System", "LOCAL NODE",
    meter("GPU", d.gpu ? `${d.gpu.util}% · ${d.gpu.temp} °C` : dash(), d.gpu?.util ?? 0) +
    meter("VRAM", d.gpu ? `${d.gpu.vram_used} / ${d.gpu.vram_total} GB` : dash(), pct(d.gpu?.vram_used, d.gpu?.vram_total)) +
    meter("RAM", d.ram ? `${d.ram.used} / ${d.ram.total} GB` : dash(), pct(d.ram?.used, d.ram?.total)) +
    meter("BATTERY", d.battery ? `${d.battery.percent}%${d.battery.plugged ? " · charging" : ""}` : dash(), d.battery?.percent ?? 0) +
    `<canvas id="spark" height="50" style="width:100%"></canvas>`),
  brain: d => {
    const lat = d.latency || [], p50 = median(lat);
    return panel("Brain", d.model ? (d.model.loaded ? "LOADED" : "ASLEEP") : "—",
      row("Model", dash(d.model?.name)) +
      row("Last reply", lat.length ? `${lat.at(-1)} s` : dash()) +
      row("Reply p50", p50 == null ? dash() : `${p50} s`) +
      row("Trust", dash(d.trust)) +
      row("Uptime", dash(duration(d.uptime))));
  },
  cards: d => panel("Revision", d.cards ? `${d.cards.due} DUE` : "",
    `<div style="display:flex;gap:28px;margin-bottom:10px"><div><div class="num">${d.cards ? esc(d.cards.due) : "—"}</div><div class="dim" style="font-size:12px">cards due</div></div>` +
    `<div><div class="num">${d.mail ?? "—"}</div><div class="dim" style="font-size:12px">new mail, 24 h</div></div>` +
    `<div><div class="num">${d.wakes ?? "—"}</div><div class="dim" style="font-size:12px">wakes</div></div></div>` +
    (d.cards?.next?.length ? d.cards.next.slice(0, 4).map(c => row(esc(c.topic), esc(c.q))).join("") : `<div class="dim" style="font-size:13px">Say "quiz me" or "save a card"</div>`),
    "grow"),
  tasks: d => {
    const ts = d.tasks || [];
    return panel("Tasks", `${ts.filter(t => t.status === "running").length} RUNNING`, ts.length
      ? ts.slice(0, 4).map(t => `<div class="task ${t.status}"><div class="row"><span>${t.status === "running" ? "… " : t.status === "done" ? "✓ " : "✗ "}${esc(t.text)}</span><span class="k">${esc(t.t)}</span></div></div>`).join("")
      : `<div class="dim" style="font-size:13px">Say "…and tell me when it's done"</div>`);
  },
  agents: d => panel("Agents", `${(d.agents_working || []).length} ACTIVE`,
    `<div style="display:grid;grid-template-columns:1fr 1fr">${config.agents.map(a =>
      `<div class="agent"><i class="${(d.agents_working || []).includes(a) ? "on" : ""}"></i>${esc(a.toLowerCase())}</div>`).join("")}</div>`),
  activity: d => panel("Activity", "LATEST FIRST", d.activity?.length
    ? `<div class="log">${d.activity.map(i => `<div class="${i.kind === "err" ? "err" : ""}"><span>${esc(i.t)}</span><em>${esc(i.agent)}</em>${esc(i.text)}</div>`).join("")}</div>`
    : `<div class="dim" style="font-size:13px">No tool calls yet</div>`, "grow"),
  schedule: d => {
    const H0 = 6, H1 = 24, x = t => { const [h, m] = t.split(":").map(Number); return Math.max(0, Math.min(100, (h + m / 60 - H0) / (H1 - H0) * 100)); };
    const now = new Date(), nowX = x(`${now.getHours()}:${now.getMinutes()}`);
    const evs = (d.schedule || []).filter(e => /^\d\d:\d\d/.test(e.t));
    const rems = (d.reminders || []).filter(r => r.day === today() && /^\d\d:\d\d/.test(r.t));
    const next = [...evs, ...rems].filter(e => x(e.t) >= nowX).sort((a, b) => a.t.localeCompare(b.t))[0];
    return panel("Schedule · today", d.schedule == null ? "CALENDAR NOT CONNECTED" : `${evs.length} EVENTS`,
      `<div class="tl">${[6, 9, 12, 15, 18, 21, 24].map(h => `<span class="hr" style="left:${(h - H0) / (H1 - H0) * 100}%">${h}</span>`).join("")}` +
      evs.map(e => `<div class="ev" style="left:${x(e.t)}%">${esc(e.t)} ${esc(e.text)}</div>`).join("") +
      rems.map(r => `<div class="ev rem" style="left:${x(r.t)}%">${esc(r.t)} ${esc(r.text)}</div>`).join("") +
      `<div class="now" style="left:${nowX}%"></div></div>` +
      row("Next", next ? `${esc(next.t)} · ${esc(next.text)}` : dash()));
  },
  weather: d => {
    const w = d.weather;
    return panel(`Weather${w ? " · " + esc(w.place) : ""}`, w ? `RAIN ${esc(w.rain)}%` : "",
      w ? `<div style="display:flex;gap:22px;align-items:flex-end"><div class="num" style="font-size:52px">${esc(w.now_c)}°</div>` +
        `<div><div style="font-size:15px">${esc(w.now)}</div><div class="dim" style="font-size:13px">today ${esc(w.min_c)}–${esc(w.max_c)} °C</div></div></div>` +
        row("Rain chance", `${esc(w.rain)}%`)
        : `<div class="dim">${dash()}</div>`);
  },
  reminders: d => panel("Reminders", `${(d.reminders || []).length} SET`, (d.reminders || []).length
    ? d.reminders.slice(0, 5).map(r => row(`${esc(r.t)}${r.day !== today() ? " · " + esc(r.day) : ""}`, esc(r.text))).join("")
    : `<div class="dim" style="font-size:13px">Say "remind me at…"</div>`),
  approvals: d => d.approvals?.length
    ? panel(`<span class="blink">Approval needed</span>`, `${d.approvals.length} WAITING`,
      `<div class="q">${esc(d.approvals[0].q)}?</div><div style="font-size:13px;color:var(--tb)">Say <b style="color:var(--w)">"approve"</b> or <b style="color:var(--w)">"deny"</b>, or use the web chat.</div>`, "appr")
    : panel("Approvals", "", `<div class="dim" style="font-size:13px">Nothing waiting on you</div>`),
};

function render() {
  if (!bootFreeze) for (const col of ["left", "right", "bottom"])  // frozen while the panels rise in
    $(col).innerHTML = config[col].map(name => (PANELS[name] ? PANELS[name](data) : "")).join("");
  const chip = (txt, cls = "") => `<span class="chip ${cls}"><i></i>${txt}</span>`;
  $("chips").innerHTML = chip(`TRUST ${esc(data.trust ?? "—")}`) +
    chip(data.model?.name ? esc(data.model.name.split(":")[0].toUpperCase()) : "LLM —", data.model?.loaded ? "" : "off") +
    chip(data.online === false ? "OFFLINE" : "NET ONLINE", data.online === false ? "warn" : "") +
    (data.approvals?.length ? chip(`${data.approvals.length} APPROVAL`, "warn") : "") +
    (data.camera ? chip("CAMERA ON", "warn") : "");
  if (!!data.camera === $("cam").hidden) {  // open the preview stream only while the camera is on
    $("cam").hidden = !data.camera;
    if (data.camera) $("camImg").src = "/camera.mjpg?" + Date.now(); else $("camImg").removeAttribute("src");
  }
  const lat = data.latency || [];
  $("teleL").innerHTML = `<div class="lbl" style="margin-bottom:6px">Voice</div>STATE<b>${esc(state.toUpperCase())}</b><br>WAKES<b>${dash(data.wakes)}</b><br>LAST<b>${lat.length ? lat.at(-1) + " s" : "—"}</b><br>p50<b>${median(lat) ?? "—"}${lat.length ? " s" : ""}</b>`;
  $("teleR").innerHTML = `<div class="lbl" style="margin-bottom:6px">Link</div>NET<b>${data.online === false ? "DOWN" : data.online ? "OK" : "—"}</b><br>BRAIN<b>${data.model ? (data.model.loaded ? "OK" : "SLEEP") : "—"}</b><br>MAIL<b>${dash(data.mail)}</b><br>TASKS<b>${(data.tasks || []).filter(t => t.status === "running").length}</b>`;
  drawSpark();
}

function drawSpark() {
  const c = $("spark"); if (!c) return;
  const d = devicePixelRatio || 1, w = c.clientWidth, h = 50; c.width = w * d; c.height = h * d;
  const x = c.getContext("2d"); x.scale(d, d);
  x.strokeStyle = getComputedStyle(stage).getPropertyValue("--t"); x.fillStyle = "#3fd8e014"; x.beginPath();
  gpuHistory.forEach((v, i) => { const px = i / Math.max(1, gpuHistory.length - 1) * w, py = h - v / 100 * (h - 12); i ? x.lineTo(px, py) : x.moveTo(px, py); });
  x.stroke(); x.lineTo(w, h); x.lineTo(0, h); x.fill();
  x.fillStyle = "#5f8796"; x.font = "10px JetBrains Mono, Consolas"; x.fillText("GPU · last 2 min", 0, 10);
}

// ---- state: the reactor's glow, the voice wave and the words under the core ---------------
const LOOK = {  // amp drives the core's pulse and the wave; colour tints the reactor
  standby: [.05, "#2a8f99", "ALL SYSTEMS NOMINAL"], listening: [.5, "#3fd8e0", "GO AHEAD"],
  thinking: [.18, "#7aa7ff", "WORKING ON IT"], speaking: [.8, "#e8fcff", "SPEAKING"], looking: [.3, "#ff4d5e", "LOOKING AT YOUR SCREEN"],
};
const look = () => LOOK[state] || LOOK.standby;
function applyState() {
  const [amp, color] = look(), online = data.online !== false;
  const fps = data.covered ? 0 : state === "standby" ? config.fps.standby : config.fps.active;
  window.Reactor?.set({ amp, color: online ? color : "#ff4d5e", fps });
  $("state").textContent = state.toUpperCase();
  document.body.dataset.state = state;
}

function headline() {
  const online = data.online !== false;  // unknown counts as online until the first check
  if (wasOnline !== null && online && !wasOnline) onlineUntil = Date.now() + 8000;  // just came back
  wasOnline = online;
  document.body.classList.toggle("offline", !online);
  const msg = !online ? "SYSTEMS OFFLINE" : Date.now() < onlineUntil ? "SYSTEMS ONLINE" : "";
  $("sub").textContent = msg || look()[2];
}

function clock() {
  const d = new Date();
  $("clock").textContent = d.toLocaleDateString("en-GB", { weekday: "short", day: "2-digit", month: "short" }).toUpperCase() +
    `  ·  ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
  const h = d.getHours();
  $("greeting").textContent = `Good ${h < 12 ? "morning" : h < 17 ? "afternoon" : "evening"}, ${data.address || "sir"}.`;
  headline();
}

// ---- voice wave under the core ------------------------------------------------------------
const wave = $("wave"); let wctx, ww, wh, wt = 0, wlast = 0;
const sizeWave = () => { const d = devicePixelRatio || 1; ww = wave.clientWidth; wh = 100; wave.width = ww * d; wave.height = wh * d; wctx = wave.getContext("2d"); wctx.scale(d, d); };
sizeWave(); addEventListener("resize", sizeWave);
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const waveGate = window.frameGate();
function waveFrame(now) {
  requestAnimationFrame(waveFrame);
  const fps = data.covered ? 0 : state === "standby" ? config?.fps.standby ?? 5 : config?.fps.active ?? 30;
  if (!waveGate(now, fps)) return;
  wt += reduce ? 0 : Math.min((now - wlast) / 1000, .25) * 3.6; wlast = now;
  const [amp, color] = look(), N = 120;
  wctx.clearRect(0, 0, ww, wh);
  for (let i = 0; i < N; i++) {
    const e = Math.sin(i / N * Math.PI), v = (Math.sin(i * .35 + wt * 3) * .5 + .5) * (Math.sin(i * .09 - wt) * .5 + .5) * amp * e;
    const hgt = Math.max(1.5, v * wh * .95);
    wctx.fillStyle = data.online === false ? "#ff4d5e" : color; wctx.globalAlpha = .35 + v;
    wctx.fillRect(i * ww / N, (wh - hgt) / 2, ww / N - 3, hgt);
  }
  wctx.globalAlpha = 1;
}

// ---- hologram (FR-15): the Earth view, or the whiteboard for viewer_seconds ----
let shownMtime = 0, dismissedMtime = 0;
let earthView = null;
function earthPanel() {  // the Earth view takes the hologram panel while it is open
  const e = data.earth, el = $("holo");
  if (!e || !window.holoEarth) { if (earthView) { earthView.stop(); earthView = null; shownMtime = 0; } return false; }
  if (!earthView) { $("holoArt").innerHTML = ""; earthView = window.holoEarth($("holoArt"), e); }
  else earthView.update(e);
  el.hidden = false; $("core").classList.add("away");
  const c = e.center, w = e.weather, q = e.quakes || [];
  $("holoName").textContent = c ? c.name : "EARTH";
  $("holoKind").textContent = `EARTH · ${e.view === "satellite" ? "SATELLITE" : "GLOBE"}` +
    (c ? ` · ${Math.abs(c.latitude).toFixed(2)}°${c.latitude >= 0 ? "N" : "S"} ${Math.abs(c.longitude).toFixed(2)}°${c.longitude >= 0 ? "E" : "W"}` : "");
  $("holoCheck").textContent = [
    w ? `${Math.round(w.now_c)}°C ${w.now} · high ${Math.round(w.max_c)}° low ${Math.round(w.min_c)}° · rain ${w.rain_chance_pct ?? "—"}%` : "",
    q.length ? `${q.length} quakes M2.5+ in 30 days · strongest M${q[0].mag.toFixed(1)} ${q[0].place}` : (e.quakes ? "No recent quakes M2.5+ within 500 km" : ""),
    "NASA Blue Marble · USGS · Open-Meteo"].filter(Boolean).join("  |  ");
  return true;
}
function hologram() {
  if (earthPanel()) return;
  const c = data.board, el = $("holo");
  if (c && state === "listening") dismissedMtime = c.mtime;  // waking Alfred clears it
  const show = c && c.mtime > dismissedMtime && Date.now() / 1000 - c.mtime < config.viewer_seconds;
  el.hidden = !show; $("core").classList.toggle("away", !!show);
  if (!show) { shownMtime = 0; return; }
  if (c.mtime === shownMtime) return;
  shownMtime = c.mtime;
  $("holoName").textContent = c.name; const art = $("holoArt"); art.innerHTML = "";
  $("holoKind").textContent = "WHITEBOARD";
  art.innerHTML = `<div class="board">${c.lines.map(l => `<p>${esc(l)}</p>`).join("")}</div>`;
  $("holoCheck").textContent = "From Alfred's explanation";
}

// ---- boot animation: a blue screen showing Alfred's real start-up steps (voice daemon "boot"
// events) until he is ready, then each panel comes alive in turn, then the reactor ignites as he
// says "All systems running".
let bootFreeze = false, bootPhase = "", bootAt = 0;
const STEP = 0.16;  // seconds between panels
const BOOT_MIN_MS = 1500, BOOT_MAX_MS = 60000;  // never a flash; never stuck if the voice is down
function boot() {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return document.body.classList.remove("boot");
  bootPhase = "screen"; bootAt = performance.now();
}
function bootTick() {  // on every telemetry update while the blue screen is up
  if (bootPhase !== "screen") return;
  const b = data.boot || {}, waited = performance.now() - bootAt;
  if (b.step) $("bootLine").textContent = b.step.toUpperCase();
  $("bootBar").style.width = `${Math.round(100 * (b.progress || 0.1))}%`;
  if (waited > BOOT_MIN_MS && (b.progress >= 1 || waited > BOOT_MAX_MS)) bootPhase = "rise", bootRise();
}
function bootRise() {
  $("boot").classList.add("out");
  {
    render(); bootFreeze = true;  // re-rendering would restart each panel's animation
    const parts = [document.querySelector("header"), ...document.querySelectorAll("#left .p, #right .p, #bottom .p"), $("waveBox")];
    parts.forEach((el, i) => { el.style.animationDelay = `${0.4 + i * STEP}s`; el.classList.add("rise"); });
    const t = 0.4 + parts.length * STEP;
    $("core").style.animationDelay = `${t}s`; $("core").classList.add("ignite");
    setTimeout(() => {
      document.body.classList.remove("boot"); bootFreeze = false; bootPhase = "";
      for (const el of [...parts, $("core")]) { el.classList.remove("rise", "ignite"); el.style.animationDelay = ""; }
      render();
    }, (t + 1.9) * 1000);
  }
}

// ---- start --------------------------------------------------------------------------------
fetch("config.json").then(r => r.json()).then(c => {
  config = c; window.Reactor?.quality(c.quality); render(); applyState(); clock(); setInterval(clock, 1000); boot();
  requestAnimationFrame(waveFrame);
  const hands = new EventSource("hand");  // grabbing the globe or a hologram (voice_daemon/vision.py)
  hands.onmessage = e => { window.handCtl = { ...JSON.parse(e.data), t: performance.now() }; };
  const source = new EventSource("events");
  source.onmessage = e => {
    data = JSON.parse(e.data);
    if (data.gpu) { gpuHistory.push(data.gpu.util); if (gpuHistory.length > 120) gpuHistory.shift(); }
    if (data.state && data.state !== state) state = data.state;
    window.earthFps = data.covered ? 0 : config.fps.active;
    render(); applyState(); headline(); hologram(); bootTick();
  };
});
}
