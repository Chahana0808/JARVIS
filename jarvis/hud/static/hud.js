/* J.A.R.V.I.S screen. Plain JavaScript, no libraries. It listens to /events (what JARVIS is doing)
   and draws it; the side panels fetch their own data from /api/... */
"use strict";

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? esc(u) : "#");
const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private window: fine */ } },
};
const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

const S = { home: "", topics: ["technology", "india", "world", "politics", "business", "sports"], newsTopic: null, sheet: null,
            sheetTimer: null, idleTimer: null, focus: null, travel: null, orb: "sleeping", t0: performance.now() };

/* ------------------------------------------------------------------ icons, sparkline, numbers */
const icon = (name, cls = "icon") => `<svg class="${cls}"><use href="#i-${name}"/></svg>`;
const sign = (n) => (n > 0 ? "+" : n < 0 ? "−" : "");

function spark(values, up) {
  if (!values || values.length < 2) return "";
  const lo = Math.min(...values), hi = Math.max(...values), span = hi - lo || 1;
  const pts = values.map((v, i) => [(i / (values.length - 1)) * 100, 27 - ((v - lo) / span) * 24]);
  const line = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("");
  return `<svg class="spark ${up ? "up" : "down"}" viewBox="0 0 100 30" preserveAspectRatio="none">` +
         `<path class="area" d="${line}L100 30L0 30Z"/><path class="line-p" d="${line}"/></svg>`;
}

function numberHtml(value, decimals = 0, extra = "") {
  const text = Number(value).toLocaleString("en-IN", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  return `<span data-to="${value}" data-dec="${decimals}">${extra}${text}</span>`;
}

function countUp(root) {
  if (reduced) return;
  root.querySelectorAll("[data-to]").forEach((el) => {
    const to = Number(el.dataset.to), dec = Number(el.dataset.dec || 0), start = performance.now(), dur = 900;
    const fmt = (v) => v.toLocaleString("en-IN", { minimumFractionDigits: dec, maximumFractionDigits: dec });
    const tick = (now) => {
      const k = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - k, 3);
      el.textContent = fmt(to * eased);
      if (k < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  });
}

function fmtHours(h) {
  if (h == null) return "";
  if (h < 1) return `${Math.max(1, Math.round(h * 60))} min`;
  if (h < 24) { const hh = Math.floor(h), mm = Math.round((h - hh) * 60); return mm && hh < 10 ? `${hh} h ${mm} min` : `${Math.round(h)} h`; }
  const d = Math.floor(h / 24), r = Math.round(h - d * 24);
  return `${d} day${d > 1 ? "s" : ""}${r ? ` ${r} h` : ""}`;
}

/* ------------------------------------------------------------------ clock and theme */
function tickClock() {
  const n = new Date();
  $("#clock").textContent = n.toLocaleTimeString("en-GB");
  $("#date").textContent = n.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
}
setInterval(tickClock, 1000); tickClock();

// The themes, in the order the button goes through them (themes.css). "arc" is the classic look.
const THEMES = { arc: "Classic", stark: "Stark", tron: "Tron", mission: "Mission", xmas: "Christmas" };
function setTheme(name) {
  if (name === "next") {
    const keys = Object.keys(THEMES), at = keys.indexOf(document.documentElement.dataset.theme);
    name = keys[(at + 1) % keys.length];
  }
  if (!THEMES[name]) name = "arc";                       // (an old saved "violet", or a name that is not a theme)
  document.documentElement.dataset.theme = name;
  store.set("jarvis-theme", name);
  const label = $("#theme-name"); if (label) label.textContent = THEMES[name];
  const item = document.querySelector(`#theme-menu li[data-theme="${name}"]`);
  document.querySelectorAll("#theme-menu li").forEach(li => li.classList.toggle("on", li === item));
  if (item) $("#theme-sw").innerHTML = item.querySelector(".sw").innerHTML;
  if (typeof fx !== "undefined") fx.pickColour();        // the particles follow the theme
  if (window.applyDecor) window.applyDecor(name);        // each theme's own drawings and moving parts (themes.js)
}
// The theme picker: a button showing the current look; it opens a list of all five, each with its colours.
(function picker() {
  const box = $("#theme-picker"), btn = $("#theme"), menu = $("#theme-menu");
  const open = on => { menu.hidden = !on; box.classList.toggle("open", on); btn.setAttribute("aria-expanded", String(on)); };
  btn.addEventListener("click", e => { e.stopPropagation(); open(menu.hidden); });
  menu.addEventListener("click", e => { const li = e.target.closest("li"); if (li) { setTheme(li.dataset.theme); open(false); } });
  menu.addEventListener("keydown", e => { const li = e.target.closest("li"); if (li && (e.key === "Enter" || e.key === " ")) { setTheme(li.dataset.theme); open(false); } });
  document.addEventListener("click", () => open(false));
  document.addEventListener("keydown", e => { if (e.key === "Escape") open(false); });
})();

/* ------------------------------------------------------------------ the orb */
const NS = "http://www.w3.org/2000/svg";
const TICKS = 120, BARS = 72, BAR_R = 100;
(function buildOrb() {
  const ticks = $("#ticks");
  for (let i = 0; i < TICKS; i++) {
    const a = (i / TICKS) * Math.PI * 2, big = i % 10 === 0, r1 = big ? 176 : 181, r2 = 188, l = document.createElementNS(NS, "line");
    l.setAttribute("x1", Math.cos(a) * r1); l.setAttribute("y1", Math.sin(a) * r1);
    l.setAttribute("x2", Math.cos(a) * r2); l.setAttribute("y2", Math.sin(a) * r2);
    if (big) l.setAttribute("class", "big");
    ticks.appendChild(l);
  }
  const bars = $("#bars");
  for (let i = 0; i < BARS; i++) bars.appendChild(document.createElementNS(NS, "line"));
})();

const LABELS = {
  sleeping: ["STANDBY", "say “Hey Jarvis”"], ready: ["ONLINE", "at your service"], listening: ["LISTENING", "go ahead"],
  thinking: ["PROCESSING", "one moment"], speaking: ["SPEAKING", ""],
};
async function stopSpeaking() { try { await fetch("/api/stop"); } catch { /* the window may be closing */ } }
$("#stopbtn").addEventListener("click", stopSpeaking);
function setOrb(state, detail) {
  S.orb = state;
  $("#stopbtn").hidden = state !== "speaking";
  $("#orb-wrap").dataset.state = state;
  const [label, fallback] = LABELS[state] || LABELS.ready;
  $("#orb-state").textContent = label;
  $("#orb-detail").textContent = state === "speaking" ? "" : (detail && state !== "sleeping" ? detail : fallback);
}

const barLines = [...document.querySelectorAll("#bars line")];
const barAmp = new Array(BARS).fill(0);
function animateBars(now) {
  requestAnimationFrame(animateBars);
  if (document.hidden) return;
  const t = (now - S.t0) / 1000;
  for (let i = 0; i < BARS; i++) {
    const a = (i / BARS) * Math.PI * 2;
    let target;
    switch (S.orb) {
      case "speaking": target = 5 + 15 * Math.abs(Math.sin(t * 7 + i * 0.55) * Math.sin(t * 3.1 + i * 0.21) + 0.4 * Math.sin(t * 11 + i)); break;
      case "listening": target = 4 + 11 * Math.abs(Math.sin(t * 4.3 + i * 0.9) * Math.cos(t * 1.7 + i * 0.13)); break;
      case "thinking": target = 3 + 10 * Math.max(0, Math.sin(a * 3 - t * 5)) ** 2; break;
      case "ready": target = 3 + 2 * Math.sin(a * 6 + t); break;
      default: target = 2 + 1.2 * Math.sin(a * 4 + t * 0.6);
    }
    barAmp[i] += (target - barAmp[i]) * 0.2;
    const c = Math.cos(a), s = Math.sin(a), l = barLines[i];
    l.setAttribute("x1", c * BAR_R); l.setAttribute("y1", s * BAR_R);
    l.setAttribute("x2", c * (BAR_R + barAmp[i])); l.setAttribute("y2", s * (BAR_R + barAmp[i]));
  }
}
if (!reduced) requestAnimationFrame(animateBars);

/* ------------------------------------------------------------------ background (radar, data streams, particles) */
(function buildBackground() {
  const ticks = $("#radar-ticks");
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * Math.PI * 2, big = i % 6 === 0, r1 = big ? 540 : 550, l = document.createElementNS(NS, "line");
    l.setAttribute("x1", Math.cos(a) * r1); l.setAttribute("y1", Math.sin(a) * r1);
    l.setAttribute("x2", Math.cos(a) * 560); l.setAttribute("y2", Math.sin(a) * 560);
    if (big) l.setAttribute("class", "big");
    ticks.appendChild(l);
  }
  const blips = $("#radar-blips");
  [[-300, -330, 0], [380, -120, 1.6], [150, 410, 3.1], [-420, 150, 2.2], [-90, -450, 4], [330, 300, .8]].forEach(([x, y, d]) => {
    const c = document.createElementNS(NS, "circle");
    c.setAttribute("cx", x); c.setAttribute("cy", y); c.setAttribute("r", 3.5); c.style.animationDelay = `${d}s`;
    blips.appendChild(c);
  });
  let seed = 7;
  const rnd = () => (seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296;
  const hex = (n) => Math.floor(rnd() * 16 ** n).toString(16).toUpperCase().padStart(n, "0");
  const tags = ["SYNC", "NODE", "ECHO", "PING", "LINK", "CORE", "AUTH", "ACK", "MEM", "I/O"];
  const stream = () => {
    const lines = [];
    for (let i = 0; i < 90; i++) lines.push(`${hex(4)} ${hex(4)} ${hex(2)}  ${tags[Math.floor(rnd() * tags.length)]}`);
    const block = lines.join("\n");
    return block + "\n" + block;                    // twice, so the loop has no seam
  };
  $("#stream-l > div").textContent = stream();
  $("#stream-r > div").textContent = stream();
})();

const fx = (function particles() {
  const canvas = $("#fx"), ctx = canvas.getContext("2d");
  let w = 0, h = 0, colour = "34,211,238", dots = [];
  const dpr = Math.min(devicePixelRatio || 1, 1.5);
  function resize() {
    w = innerWidth; h = innerHeight;
    canvas.width = w * dpr; canvas.height = h * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = Math.round(Math.min(90, (w * h) / 22000));
    dots = Array.from({ length: n }, () => ({ x: Math.random() * w, y: Math.random() * h, vx: (Math.random() - .5) * .22, vy: (Math.random() - .5) * .22, r: Math.random() * 1.4 + .5 }));
  }
  function pickColour() {
    const probe = document.createElement("i"); probe.style.color = getComputedStyle(document.documentElement).getPropertyValue("--a").trim();
    document.body.appendChild(probe);
    const m = getComputedStyle(probe).color.match(/\d+/g); probe.remove();
    if (m) colour = `${m[0]},${m[1]},${m[2]}`;
  }
  function frame() {
    requestAnimationFrame(frame);
    if (document.hidden) return;
    ctx.clearRect(0, 0, w, h);
    for (const d of dots) {
      d.x += d.vx; d.y += d.vy;
      if (d.x < 0 || d.x > w) d.vx *= -1;
      if (d.y < 0 || d.y > h) d.vy *= -1;
    }
    for (let i = 0; i < dots.length; i++) {
      const a = dots[i];
      for (let j = i + 1; j < dots.length; j++) {
        const b = dots[j], dx = a.x - b.x, dy = a.y - b.y, dist = dx * dx + dy * dy;
        if (dist < 14000) { ctx.strokeStyle = `rgba(${colour},${(1 - dist / 14000) * .22})`; ctx.lineWidth = .7; ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke(); }
      }
      ctx.fillStyle = `rgba(${colour},.55)`; ctx.beginPath(); ctx.arc(a.x, a.y, a.r, 0, 6.2832); ctx.fill();
    }
  }
  addEventListener("resize", resize);
  resize(); pickColour();
  if (!reduced) requestAnimationFrame(frame);
  return { pickColour };
})();

/* ------------------------------------------------------------------ transcript and activity log */
const stats = { cmds: 0, heardAt: 0 };
const startedAt = Date.now();
setInterval(() => {
  const s = Math.floor((Date.now() - startedAt) / 1000), p = (n) => String(n).padStart(2, "0");
  $("#uptime").textContent = `SESSION ${p(Math.floor(s / 3600))}:${p(Math.floor(s / 60) % 60)}:${p(s % 60)}`;
}, 1000);

function logLine(tag, cls, text) {
  const ul = $("#log"), li = document.createElement("li");
  li.innerHTML = `<time>${new Date().toLocaleTimeString("en-GB")}</time><b class="${cls}">${esc(tag)}</b><span title="${esc(text)}">${esc(text)}</span>`;
  ul.appendChild(li);
  while (ul.children.length > 14) ul.firstChild.remove();
}
function onActivity(state, detail) {
  const text = String(detail || "").replace(/\s+/g, " ").trim();
  if (state === "heard") {
    const m = text.match(/understood in ([\d.]+)s/);
    if (m) $("#st-stt").textContent = `${m[1]} s`;
    stats.heardAt = performance.now();
    logLine("HEARD", "t-you", text.replace(/\s+\((?:second opinion|understood)[^)]*\)\s*$/, ""));
  } else if (state === "understood") {
    stats.cmds++; $("#st-cmds").textContent = stats.cmds;
    logLine("INTENT", "", text.replace(/\s*\(via ([a-z ]+)\)\s*$/, " · $1").replace(/\{.*?\}/, "").trim());
  } else if (state === "jarvis") {
    if (stats.heardAt) { $("#st-lat").textContent = `${((performance.now() - stats.heardAt) / 1000).toFixed(1)} s`; stats.heardAt = 0; }
    logLine("SAID", "t-jarvis", text);
  } else if (state === "wake") logLine("WAKE", "", text);
  else if (state === "note") logLine("NOTE", "t-note", text);
  else if (state === "interrupted") logLine("STOP", "t-note", text);
  else if (state === "listening") logLine("MIC", "", "listening" + (text ? " · " + text : ""));
  else if (state === "sleeping") logLine("IDLE", "", text || "standby");
}

/* ------------------------------------------------------------------ transcript */
function addLine(kind, who, text) {
  const box = $("#transcript"), div = document.createElement("div");
  div.className = `line ${kind}`;
  div.innerHTML = who ? `<b>${esc(who)}</b><span>${esc(text)}</span>` : `<span>${esc(text)}</span>`;
  box.appendChild(div);
  while (box.children.length > 5) box.firstChild.remove();
}

/* ------------------------------------------------------------------ gauges */
function setGauge(id, value, text, warnAt = 70, badAt = 90, invert = false) {
  const g = $(id);
  if (value == null) { g.querySelector("b").textContent = "—"; return; }
  g.querySelector(".val").style.strokeDashoffset = String(100 - Math.max(0, Math.min(100, value)));
  g.querySelector("b").textContent = text ?? `${value}%`;
  g.classList.toggle("bad", invert ? value <= badAt : value >= badAt);
  g.classList.toggle("warn", !g.classList.contains("bad") && (invert ? value <= warnAt : value >= warnAt));
}
function onSystem(d) {
  setGauge("#g-cpu", d.cpu, `${d.cpu}`, 70, 90);
  setGauge("#g-ram", d.ram, `${d.ram}`, 75, 90);
  setGauge("#g-bat", d.battery, d.battery == null ? "—" : `${d.battery}`, 40, 15, true);
  $("#g-bat i").textContent = d.plugged ? "CHARGING" : "BATTERY";
}

/* ------------------------------------------------------------------ the side panels */
const VERDICT_WORD = { good: "Good", okay: "Fair", avoid: "Avoid" };

function renderWeatherSmall(d) {
  const c = d.current;
  $("#w-place").textContent = d.place;
  $("#weather-box").innerHTML = `
    <h2><i></i>Weather <em>${esc(d.place)}</em></h2>
    <div class="w-now">${icon(c.icon)}<div><div class="temp">${numberHtml(c.temp)}<sup>°C</sup></div><div class="desc">${esc(c.label)}</div></div></div>
    <div class="w-meta"><span>${icon("drop", "")}${c.humidity}%</span><span>${icon("wind", "")}${c.wind} km/h</span><span>feels ${c.feels}°</span></div>
    <div class="w-strip">${d.days.map((x) => `
      <div class="w-day v-${x.verdict}" title="${esc(x.label)}: ${esc(x.reason)}"><b>${esc(x.short.toUpperCase())}</b>${icon(x.icon)}<span>${x.max}°</span><small>${x.rain}%</small></div>`).join("")}</div>`;
  countUp($("#weather-box"));
}

function quoteRow(q) {
  const cls = q.up ? "up" : "down";
  return `<div class="m-row"><div class="m-name">${esc(q.name)}<small>${esc(q.symbol.replace(".NS", ""))}</small></div>
    ${spark(q.closes, q.up)}<div class="m-px">${numberHtml(q.price, q.price >= 1000 ? 0 : 2)}<small class="${cls}">${sign(q.change)}${Math.abs(q.pct).toFixed(2)}%</small></div></div>`;
}
function renderMarketsSmall(d) {
  const rows = [...d.indices, ...d.stocks];
  $("#markets-box").innerHTML = `<h2><i></i>Markets <em>NSE · BSE</em></h2>` + (rows.length ? rows.slice(0, 6).map(quoteRow).join("") :
    `<div class="skeleton">No quotes right now.</div>`);
  countUp($("#markets-box"));
}

function newsItems(items, small) {
  return `<ul class="news-list">${items.slice(0, small ? 5 : 8).map((h, i) => `
    <li style="animation-delay:${i * 70}ms"><a href="${safeUrl(h.link)}" target="_blank" rel="noopener noreferrer">${esc(h.title)}<small>${esc(h.source)}${h.age ? " · " + esc(h.age) : ""}</small></a></li>`).join("")}</ul>`;
}
function tabsHtml(topics, current, attr) {
  return `<div class="tabs">${topics.map((t) => `<button class="tab${t === current ? " on" : ""}" data-${attr}="${esc(t)}">${esc(t)}</button>`).join("")}</div>`;
}
function renderNewsSmall(d) {
  S.newsTopic = d.topic;
  $("#news-box").innerHTML = `<h2><i></i>Headlines</h2>${tabsHtml(S.topics, d.topic, "topic")}${newsItems(d.items, true)}`;
}
$("#news-box").addEventListener("click", (e) => {
  const tab = e.target.closest("[data-topic]");
  if (tab) loadNews(tab.dataset.topic);
});

/* ------------------------------------------------------------------ the sheet in front */
const WIDE = new Set(["digest", "deep", "news", "markets"]);       // sheets that are a whole window, not a card
const SYS = new Set(["windows", "confirm", "status", "action", "explain", "wa_overview", "wa_messages", "wa_draft", "mail_draft", "calendar"]);   // system-control sheets (system.js)
function closeSheet() {
  clearTimeout(S.sheetTimer); clearTimeout(S.idleTimer);
  S.sheet = null; S.hover = false;
  Sheets.caption("");
  $(".autoclose").style.visibility = "hidden";
  $("#overlay").hidden = true;
}
/* maxMs is only a safety net. A sheet really goes away when he has finished speaking (see idleClose below), or as soon as
   the question it asked has been answered. */
function openSheet(kind, html, maxMs) {
  clearTimeout(S.sheetTimer); clearTimeout(S.idleTimer);
  const changed = S.sheet !== kind;
  S.sheet = kind;
  $("#sheet-body").innerHTML = html;
  const ov = $("#overlay");
  if (ov.hidden) { ov.hidden = false; }
  const sheet = $(".sheet");
  sheet.classList.toggle("wide", WIDE.has(kind));
  sheet.classList.toggle("sys", SYS.has(kind));
  sheet.classList.toggle("small", kind === "action");
  sheet.classList.toggle("loading", kind === "loading");
  if (changed) { sheet.style.animation = "none"; void sheet.offsetWidth; sheet.style.animation = ""; }
  $(".autoclose").style.visibility = "hidden";
  if (maxMs) S.sheetTimer = setTimeout(closeSheet, maxMs);
  countUp($("#sheet-body"));
  Sheets.focus(S.focus);
}
/* Sheets are visitors (C's rule): they leave by themselves a few seconds after he has finished speaking, and at once when a
   question they asked (which Chrome profile? close these apps?) has been answered. Questions wait for the answer, and a
   sheet you are pointing at stays while you read it. */
const DECISION = new Set(["choices", "confirm", "loading", "wa_draft", "mail_draft"]);       // (a message waiting for her yes stays until it is answered)
const GRACE = { small: 4500, wide: 9000 };                       // milliseconds after the last word (settings: hud.grace_seconds)
function idleClose(ms) {
  clearTimeout(S.idleTimer);
  const bar = $("#autoclose-bar");
  if (!S.sheet || DECISION.has(S.sheet) || S.hover) { $(".autoclose").style.visibility = "hidden"; return; }
  ms = ms || (WIDE.has(S.sheet) || ["explain", "wa_overview", "wa_messages"].includes(S.sheet) ? GRACE.wide : GRACE.small);
  bar.style.transition = "none"; bar.style.transform = "scaleX(1)";
  $(".autoclose").style.visibility = "visible";
  requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.transition = `transform ${ms}ms linear`; bar.style.transform = "scaleX(0)"; }));
  S.idleTimer = setTimeout(closeSheet, ms);
}
$("#close").addEventListener("click", closeSheet);
$(".scrim").addEventListener("click", closeSheet);
addEventListener("keydown", (e) => { if (e.key === "Escape") { if (S.orb === "speaking") stopSpeaking(); else closeSheet(); } });
$(".sheet").addEventListener("mouseenter", () => {           // reading? then don't close it under the reader
  S.hover = true; clearTimeout(S.sheetTimer); clearTimeout(S.idleTimer); $(".autoclose").style.visibility = "hidden";
});
$(".sheet").addEventListener("mouseleave", () => { S.hover = false; if (S.orb !== "speaking") idleClose(3500); });

function weatherSheet(d) {
  const c = d.current, days = d.days;
  const good = days.filter((x) => x.verdict === "good"), okay = days.filter((x) => x.verdict === "okay");
  let verdict = "";
  if (d.trip) {
    const level = good.length ? "good" : okay.length ? "okay" : "avoid";
    const names = (list) => list.map((x) => x.short).join(", ");
    const text = good.length ? `Best days for a trip: <b style="letter-spacing:.06em;color:var(--text)">${esc(names(good))}</b>${okay.length ? ` · fair: ${esc(names(okay))}` : ""}`
      : okay.length ? `No perfect days. Best of them: ${esc(names(okay))}` : "I wouldn't plan a trip just now";
    verdict = `<div class="verdict v-${level}"><b>Trip check</b>${text}</div>`;
  }
  return `<h1>Weather · ${esc(d.place)}</h1><div class="sub">${days.length}-day outlook</div>
    <div class="big-weather">${icon(c.icon)}<div><div class="temp">${numberHtml(c.temp)}<sup>°C</sup></div><div class="desc">${esc(c.label)}</div>
      <div class="w-meta"><span>feels ${c.feels}°</span><span>${icon("drop", "")}${c.humidity}%</span><span>${icon("wind", "")}${c.wind} km/h</span></div></div></div>
    ${verdict}
    <div class="days">${days.map((x, i) => `<div class="day v-${x.verdict}" style="animation-delay:${i * 90}ms">
      <b>${esc(x.short)}</b><small>${esc(x.date.slice(5).replace("-", "/"))}</small>${icon(x.icon)}
      <div><span class="hi">${x.max}°</span><span class="lo">${x.min}°</span></div>
      <div class="rain">${icon("drop", "")}${x.rain}%</div><div class="why">${esc(VERDICT_WORD[x.verdict])} · ${esc(x.reason)}</div></div>`).join("")}</div>`;
}

const newsSheet = (d, loading) => Sheets.list(d, loading);

const marketsSheet = (d) => Sheets.markets(d);

function travelBlock(t) {
  const rows = [["Car", t.car], ["Plane", t.flight], ["Bike", t.bike], ["On foot", t.walk]].filter((r) => r[1] != null);
  const max = Math.max(...rows.map((r) => r[1]));
  return `<div class="route"><span>${esc(t.origin)}</span><span class="arrow"></span><span>${esc(t.destination)}</span></div>
    <div class="sub">about <b>${esc(t.km)} km</b> in a straight line · rough estimates</div>
    <div class="modes">${rows.map(([name, h], i) => `<div class="mode"><b>${name}</b><div class="bar"><span style="width:${Math.max(5, Math.sqrt(h / max) * 100)}%;animation-delay:${i * 120}ms"></span></div><em>${esc(fmtHours(h))}</em></div>`).join("")}</div>`;
}
function choicesSheet(d) {
  const travel = S.travel && Date.now() / 1000 - S.travel.t < 90 ? `<h1>Trip</h1>${travelBlock(S.travel.data)}<div style="height:22px"></div>` : "";
  return `${travel}<h1>${esc(d.title || "Choose one")}</h1><div class="sub">Say “first one”, “second”, a number, or a name</div>
    <div class="choice-grid">${d.items.map((n, i) => `<div class="choice" style="animation-delay:${i * 60}ms"><b>${i + 1}</b><span>${esc(n)}</span></div>`).join("")}</div>`;
}

document.addEventListener("click", async (e) => {
  const tab = e.target.closest("[data-stopic]");
  if (!tab || S.sheet !== "news") return;
  const topic = tab.dataset.stopic;
  openSheet("news", newsSheet({ topic, topics: S.topics }, true), 0);
  try { openSheet("news", newsSheet(await getJson(`/api/news?topic=${encodeURIComponent(topic)}`)), 0); }
  catch { openSheet("news", newsSheet({ topic, topics: S.topics, items: [] }), 0); }
});

/* ------------------------------------------------------------------ data from the server */
async function getJson(url) {
  const r = await fetch(url, { cache: "no-store" });
  const j = await r.json();
  if (!r.ok || j.error) throw new Error(j.error || r.status);
  return j;
}
async function loadWeather() { try { renderWeatherSmall(await getJson("/api/weather")); } catch { /* keeps the last good picture */ } }
async function loadMarkets() { try { renderMarketsSmall(await getJson("/api/markets")); } catch { /* same */ } }
async function loadNews(topic) {
  try { renderNewsSmall(await getJson("/api/news" + (topic ? `?topic=${encodeURIComponent(topic)}` : ""))); }
  catch { $("#news-box").innerHTML = `<h2><i></i>Headlines</h2>${tabsHtml(S.topics, topic, "topic")}<div class="skeleton">The news feed isn't answering.</div>`; }
}
// The calendar panel: her calendars merged, the next seven days (each day: up to three items, coloured by kind).
async function loadCalendar() {
  const box = $("#cal-week"); if (!box) return;
  let d; try { d = await getJson("/api/calendar"); } catch { return; }
  if (!d.configured) { box.innerHTML = `<div class="cal-empty">Connect your calendars: paste their private iCal addresses in config/local_calendar.yaml</div>`; return; }
  $("#cal-src").textContent = (d.sources || []).join(" + ") || "next 7 days";
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  box.innerHTML = d.days.map(day => `<div class="cal-day${day.today ? " today" : ""}${day.items.length ? "" : " free"}">
      <b>${day.dow}<span>${day.day}</span></b>
      ${day.items.slice(0, 3).map(it => `<i class="k-${it.kind}" title="${esc(it.title)} · ${esc(it.cal)}">${it.time ? `<small>${it.time}</small>` : ""}${esc(it.title)}</i>`).join("")}
      ${day.items.length > 3 ? `<em>+${day.items.length - 3} more</em>` : ""}${day.items.length ? "" : "<em>free</em>"}
    </div>`).join("")
    + (d.due && d.due.length ? `<div class="cal-due">DUE SOON · ${d.due.map(x => `${esc(x.title)} <span>${esc(x.day)}</span>`).join(" · ")}</div>` : "");
}
function refreshAll() { loadWeather(); loadMarkets(); loadNews(S.newsTopic || S.topics[0]); loadCalendar(); }
setInterval(() => { if (!document.hidden) loadCalendar(); }, 10 * 60 * 1000);
setInterval(() => { if (!document.hidden) { loadMarkets(); } }, 2 * 60 * 1000);
setInterval(() => { if (!document.hidden) { loadWeather(); loadNews(S.newsTopic || S.topics[0]); } }, 10 * 60 * 1000);

/* ------------------------------------------------------------------ events from JARVIS */
const FRESH_S = 45;
function onEvent(ev) {
  const { kind, data, t } = ev, fresh = Date.now() / 1000 - t < FRESH_S;
  switch (kind) {
    case "state":
      setOrb(data.orb, data.detail);
      if (data.orb === "speaking") { clearTimeout(S.idleTimer); $(".autoclose").style.visibility = "hidden"; } else if (data.orb !== "thinking") idleClose();
      break;
    case "emit": {
      const { state, detail } = data;
      if (fresh) onActivity(state, detail);
      if (state === "heard") addLine("you", "You", String(detail).replace(/\s+\((?:second opinion|understood)[^)]*\)\s*$/, ""));
      else if (state === "jarvis") { addLine("jarvis", "Jarvis", detail); if (fresh && WIDE.has(S.sheet)) Sheets.caption(detail); }
      else if (state === "note" || state === "wake") addLine("note", "", `· ${detail}`);
      break;
    }
    case "loading":
      if (data.what) { if (fresh) { S.focus = null; openSheet("loading", Sheets.loader(data.what), 0); } }
      else if (S.sheet === "loading") closeSheet();
      break;
    case "focus":
      S.focus = data.id;
      Sheets.focus(data.id);
      break;
    case "briefing":
      if (!fresh) break;
      S.focus = null;
      if (data.type === "weather") openSheet("weather", weatherSheet(data), 120000);
      else if (data.type === "news") { S.topics = data.topics || S.topics; openSheet("news", newsSheet(data), 300000); }
      else if (data.type === "digest") { S.topics = data.topics || S.topics; openSheet("digest", Sheets.digest(data), 300000); }
      else if (data.type === "deepdive") openSheet("deep", Sheets.deep(data), 300000);
      else if (data.type === "markets") openSheet("markets", marketsSheet(data), 300000);
      else if (data.type === "windows") openSheet("windows", SystemSheets.windows(data), 90000);
      else if (data.type === "confirm") openSheet("confirm", SystemSheets.confirm(data), 120000);
      else if (data.type === "status") openSheet("status", SystemSheets.status(data), 90000);
      else if (data.type === "action") openSheet("action", SystemSheets.action(data), 30000);
      else if (data.type === "explain") openSheet("explain", SystemSheets.explain(data), 300000);
      else if (data.type === "wa_overview") openSheet("wa_overview", SystemSheets.wa_overview(data), 300000);
      else if (data.type === "wa_messages") openSheet("wa_messages", SystemSheets.wa_messages(data), 300000);
      else if (data.type === "wa_draft") openSheet("wa_draft", SystemSheets.wa_draft(data), 0);
      else if (data.type === "calendar") { openSheet("calendar", SystemSheets.calendar(data), 300000); loadCalendar(); }
      else if (data.type === "mail_draft") openSheet("mail_draft", SystemSheets.mail_draft(data), 0);
      else if (data.type === "dismiss") closeSheet();
      break;
    case "travel":
      S.travel = { data, t: ev.t };
      if (fresh) openSheet("travel", `<h1>Trip</h1>${travelBlock(data)}`, 90000);
      break;
    case "choices":
      if (data.items && data.items.length) { if (fresh) openSheet("choices", choicesSheet(data), 0); }
      else if (S.sheet === "choices") closeSheet();                 // the question was answered: the list goes away
      break;
    case "system": onSystem(data); break;
    case "theme": setTheme(data.name || "next"); break;
  }
}

function connect() {
  const chip = $("#conn"), text = $("#conn-text");
  const es = new EventSource("/events");
  es.onopen = () => { chip.className = "chip on"; text.textContent = "ONLINE"; };
  es.onmessage = (m) => { try { onEvent(JSON.parse(m.data)); } catch (err) { console.error(err); } };
  es.onerror = () => { chip.className = "chip off"; text.textContent = "OFFLINE"; };
}

/* ------------------------------------------------------------------ start */
(async function start() {
  try {
    const cfg = await getJson("/api/config");
    S.home = cfg.home || ""; S.topics = cfg.topics || S.topics;
    setTheme(new URLSearchParams(location.search).get("theme") || store.get("jarvis-theme") || cfg.theme || "arc");
    if (S.home) $("#foot-home").textContent = `Base · ${S.home}`;
    if (cfg.voice) $("#co-voice").textContent = String(cfg.voice).replace(/^[a-z]{2}_/, "");
    if (cfg.brain) $("#co-brain").textContent = String(cfg.brain).split(":")[0];
    if (cfg.wake) $("#co-wake").textContent = cfg.wake;
    if (cfg.grace) { GRACE.small = cfg.grace[0] * 1000; GRACE.wide = cfg.grace[1] * 1000; }
  } catch { /* the screen still works with defaults */ }
  setTimeout(() => document.body.classList.remove("booting"), 200);
  connect();
  refreshAll();
})();
