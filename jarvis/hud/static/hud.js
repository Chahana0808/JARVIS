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

const S = { home: "", topics: ["technology", "india", "world", "business", "sports"], newsTopic: null, sheet: null,
            sheetTimer: null, travel: null, orb: "sleeping", t0: performance.now() };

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

function setTheme(name) {
  document.documentElement.dataset.theme = name;
  store.set("jarvis-theme", name);
}
$("#theme").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "arc" ? "violet" : "arc"));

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
function setOrb(state, detail) {
  S.orb = state;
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
function closeSheet() {
  clearTimeout(S.sheetTimer);
  S.sheet = null;
  $("#overlay").hidden = true;
}
function openSheet(kind, html, autoCloseMs) {
  clearTimeout(S.sheetTimer);
  S.sheet = kind;
  $("#sheet-body").innerHTML = html;
  const ov = $("#overlay"), bar = $("#autoclose-bar");
  if (ov.hidden) { ov.hidden = false; }
  const sheet = $(".sheet");
  sheet.style.animation = "none"; void sheet.offsetWidth; sheet.style.animation = "";
  bar.style.transition = "none"; bar.style.transform = "scaleX(1)";
  $(".autoclose").style.visibility = autoCloseMs ? "visible" : "hidden";
  if (autoCloseMs) {
    requestAnimationFrame(() => requestAnimationFrame(() => { bar.style.transition = `transform ${autoCloseMs}ms linear`; bar.style.transform = "scaleX(0)"; }));
    S.sheetTimer = setTimeout(closeSheet, autoCloseMs);
  }
  countUp($("#sheet-body"));
}
$("#close").addEventListener("click", closeSheet);
$(".scrim").addEventListener("click", closeSheet);
addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });
$(".sheet").addEventListener("mouseenter", () => {           // reading? then don't close it under the reader
  clearTimeout(S.sheetTimer); $(".autoclose").style.visibility = "hidden";
});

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

function newsSheet(d, loading) {
  const body = loading ? `<div class="skeleton">Fetching…</div>` : newsItems(d.items, false);
  return `<h1>Headlines</h1><div class="sub">Topic · <b>${esc(d.topic)}</b></div>${tabsHtml(d.topics || S.topics, d.topic, "stopic")}${body}`;
}

function marketsSheet(d) {
  const cards = d.indices.map((q) => `<div class="m-card"><div class="m-name">${esc(q.name)}</div>
    <div class="px">${numberHtml(q.price, q.price >= 1000 ? 0 : 2)}</div><div class="chg ${q.up ? "up" : "down"}">${sign(q.change)}${Math.abs(q.change).toLocaleString("en-IN")} · ${sign(q.pct)}${Math.abs(q.pct).toFixed(2)}%</div>${spark(q.closes, q.up)}</div>`).join("");
  return `<h1>Markets</h1><div class="sub">${d.asked ? "Your request" : "Indices and your watchlist"} · change since the previous close</div>
    ${cards ? `<div class="m-big">${cards}</div>` : ""}<div class="m-table">${d.stocks.map(quoteRow).join("")}</div>`;
}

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
function refreshAll() { loadWeather(); loadMarkets(); loadNews(S.newsTopic || S.topics[0]); }
setInterval(() => { if (!document.hidden) { loadMarkets(); } }, 2 * 60 * 1000);
setInterval(() => { if (!document.hidden) { loadWeather(); loadNews(S.newsTopic || S.topics[0]); } }, 10 * 60 * 1000);

/* ------------------------------------------------------------------ events from JARVIS */
const FRESH_S = 45;
function onEvent(ev) {
  const { kind, data, t } = ev, fresh = Date.now() / 1000 - t < FRESH_S;
  switch (kind) {
    case "state": setOrb(data.orb, data.detail); break;
    case "emit": {
      const { state, detail } = data;
      if (state === "heard") addLine("you", "You", String(detail).replace(/\s+\((?:second opinion|understood)[^)]*\)\s*$/, ""));
      else if (state === "jarvis") addLine("jarvis", "Jarvis", detail);
      else if (state === "note" || state === "wake") addLine("note", "", `· ${detail}`);
      break;
    }
    case "briefing":
      if (!fresh) break;
      if (data.type === "weather") openSheet("weather", weatherSheet(data), 45000);
      else if (data.type === "news") { S.topics = data.topics || S.topics; openSheet("news", newsSheet(data), 60000); }
      else if (data.type === "markets") openSheet("markets", marketsSheet(data), 45000);
      break;
    case "travel":
      S.travel = { data, t: ev.t };
      if (fresh) openSheet("travel", `<h1>Trip</h1>${travelBlock(data)}`, 30000);
      break;
    case "choices":
      if (data.items && data.items.length) { if (fresh) openSheet("choices", choicesSheet(data), 0); }
      else if (S.sheet === "choices") {
        if (S.travel && Date.now() / 1000 - S.travel.t < 90) openSheet("travel", `<h1>Trip</h1>${travelBlock(S.travel.data)}`, 20000);
        else closeSheet();
      }
      break;
    case "system": onSystem(data); break;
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
    setTheme(store.get("jarvis-theme") || cfg.theme || "arc");
    if (S.home) $("#foot-home").textContent = `Base · ${S.home}`;
  } catch { /* the screen still works with defaults */ }
  setTimeout(() => document.body.classList.remove("booting"), 200);
  connect();
  refreshAll();
})();
