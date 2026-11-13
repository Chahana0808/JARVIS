/* The big sheets for news: a digest of every section, one topic, one story in depth, plus the loading
   animation, the "story being read" highlight and the live caption. Loaded before hud.js, which supplies
   $, esc, safeUrl, S and the sheet opener (all used only when a function is called). */
"use strict";

const Sheets = (() => {
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const TOPIC_TITLES = { world: "The world", india: "India", politics: "Politics", technology: "Technology", business: "Business", sports: "Sports" };
  const topicTitle = (t) => TOPIC_TITLES[t] || (t ? t.charAt(0).toUpperCase() + t.slice(1) : "Top stories");

  function storyCard(s, i = 0, o = {}) {
    const outlets = (s.also || []).length;
    const freshness = s.hours < 1 ? "new" : s.hours < 6 ? "" : "old";
    return `<article class="story${o.lead ? " lead" : ""}" data-id="${esc(s.id)}" style="animation-delay:${i * 80}ms">
      <div class="eq" aria-hidden="true"><u></u><u></u><u></u><u></u></div>
      <div class="meta"><b>${esc(s.source)}</b><span class="age ${freshness}">${esc(s.age)}</span>${outlets ? `<em class="also">+${plural(outlets, "outlet")}</em>` : ""}</div>
      <h4><a href="${safeUrl(s.link)}" target="_blank" rel="noopener noreferrer">${esc(s.title)}</a></h4>
      ${s.summary ? `<p>${esc(s.summary)}</p>` : ""}
      ${o.paragraphs ? (s.paragraphs || []).map((p) => `<p class="para">${esc(p)}</p>`).join("") : ""}
      ${o.chips && outlets ? `<div class="chips">${s.also.map((a) => `<i>${esc(a)}</i>`).join("")}</div>` : ""}
    </article>`;
  }

  function topicTabs(topics, current) {
    return `<div class="tabs">${topics.map((t) => `<button class="tab${t === current ? " on" : ""}" data-stopic="${esc(t)}">${esc(t)}</button>`).join("")}</div>`;
  }

  /* one topic: the freshest stories, each with its short explanation */
  function list(d, loading) {
    const body = loading ? `<div class="skeleton">Fetching…</div>` : `<div class="story-grid">${d.items.map((s, i) => storyCard(s, i)).join("")}</div>`;
    return `<h1>Headlines</h1><div class="sub">${esc(topicTitle(d.topic))} · <b>newest first</b></div>${topicTabs(d.topics || S.topics, d.topic)}${body}`;
  }

  /* every section at a glance */
  function digest(d) {
    let n = 0;
    return `<h1>The news</h1><div class="sub">Top stories from ${plural(d.sections.length, "section")} · <b>newest first</b></div>
      <div class="digest">${d.sections.map((sec) => `<section class="dsec"><h3>${esc(topicTitle(sec.topic))}</h3>${sec.items.map((s) => storyCard(s, n++)).join("")}</section>`).join("")}</div>`;
  }

  /* one story or subject in depth: the lead story in full, other coverage beside it */
  function deep(d) {
    const sources = d.sources || [];
    return `<h1>${esc(d.subject.length > 80 ? d.subject.slice(0, 78) + "…" : d.subject)}</h1>
      <div class="sub">In depth · <b>${plural(sources.length || 1, "source")}</b>${sources.length ? " · " + esc(sources.slice(0, 6).join(", ")) : ""}</div>
      <div class="deep"><div class="deep-main">${storyCard(d.lead, 0, { lead: true, paragraphs: true, chips: true })}</div>
      <aside><h3>More coverage</h3>${d.items.map((s, i) => storyCard(s, i + 1)).join("") || `<div class="skeleton">Nothing else yet.</div>`}</aside></div>`;
  }

  /* fetching: rings, a scanning line, an unending progress bar */
  function loader(what) {
    return `<div class="loader"><div class="ld-orb"><i></i><i></i><i></i><u></u></div>
      <b>${esc(String(what).toUpperCase())}</b><span>reading the sources…</span><div class="ld-bar"><u></u></div></div>`;
  }

  /* ---------------------------------------------------------------- markets: charts and the read of each */
  let marketData = null, range = 66;                         // trading days shown: 22 = 1M, 66 = 3M, 130 = 6M
  const MOODS = { positive: "Positive", cautious: "Cautious", mixed: "Mixed", negative: "Weak" };
  const num = (v, d) => (v == null ? "—" : Number(v).toLocaleString("en-IN", { minimumFractionDigits: d ?? (Math.abs(v) >= 1000 ? 0 : 2), maximumFractionDigits: d ?? (Math.abs(v) >= 1000 ? 0 : 2) }));
  const arrow = (up) => (up ? "▲" : "▼");
  const dayMonth = (iso) => (iso ? new Date(iso + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : "");

  function smaSeries(values, n) {
    return values.map((_, i) => (i + 1 < n ? null : values.slice(i + 1 - n, i + 1).reduce((a, b) => a + b, 0) / n));
  }

  function chart(q) {
    const hist = q.history && q.history.length > 1 ? q.history : q.closes || [];
    if (hist.length < 2) return "";
    const full = hist, avg = smaSeries(full, 20), n = Math.min(range, full.length), from = full.length - n;
    const pts = full.slice(from), dates = (q.dates || []).slice(-full.length).slice(from), line = avg.slice(from);
    const W = 560, H = 200, L = 8, R = 56, T = 12, B = 24;
    const lo = Math.min(...pts, ...line.filter((v) => v != null)), hi = Math.max(...pts, ...line.filter((v) => v != null)), pad = (hi - lo) * 0.06 || 1;
    const y = (v) => T + (H - T - B) * (1 - (v - (lo - pad)) / (hi - lo + 2 * pad)), x = (i) => L + (W - L - R) * (i / (pts.length - 1));
    const path = (arr) => arr.map((v, i) => (v == null ? "" : `${arr.slice(0, i).some((p) => p != null) ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`)).join("");
    const up = pts[pts.length - 1] >= pts[0], colour = up ? "up" : "down";
    const grid = [0, 1, 2, 3].map((k) => { const v = lo - pad + ((hi - lo + 2 * pad) * (3 - k)) / 3; return `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text x="${W - R + 6}" y="${(y(v) + 4).toFixed(1)}">${num(v, Math.abs(v) >= 1000 ? 0 : 1)}</text>`; }).join("");
    const ticks = [0, 1 / 3, 2 / 3, 1].map((f) => { const i = Math.round((pts.length - 1) * f); return dates[i] ? `<text class="xl" x="${x(i).toFixed(1)}" y="${H - 6}" text-anchor="${f === 0 ? "start" : f === 1 ? "end" : "middle"}">${dayMonth(dates[i])}</text>` : ""; }).join("");
    const lx = x(pts.length - 1), ly = y(pts[pts.length - 1]);
    return `<svg class="mchart ${colour}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" data-n="${pts.length}">
      <defs><linearGradient id="fill-${esc(q.symbol)}-${colour}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--${colour})" stop-opacity=".32"/><stop offset="1" stop-color="var(--${colour})" stop-opacity="0"/></linearGradient></defs>
      <g class="grid">${grid}</g>${ticks}
      <path class="area" d="${path(pts)}L${lx.toFixed(1)} ${H - B}L${L} ${H - B}Z" fill="url(#fill-${esc(q.symbol)}-${colour})"/>
      <path class="avg" d="${path(line)}"/><path class="ln" d="${path(pts)}" pathLength="1"/>
      <circle class="last" cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="4"/><circle class="ping" cx="${lx.toFixed(1)}" cy="${ly.toFixed(1)}" r="4"/>
      <g class="hover" style="display:none"><line class="vx" y1="${T}" y2="${H - B}"/><circle r="4.5"/><text class="tip"></text></g>
      <rect class="hit" x="${L}" y="${T}" width="${W - L - R}" height="${H - T - B}" fill="transparent" data-sym="${esc(q.symbol)}"/>
    </svg>`;
  }

  function barRange(label, low, high, price, fmt = num) {
    if (low == null || high == null || high <= low) return "";
    const pos = Math.max(0, Math.min(100, ((price - low) / (high - low)) * 100));
    return `<div class="rbar"><span>${label}</span><div class="rtrack"><i style="left:${pos.toFixed(1)}%"></i></div><small>${fmt(low)} <b>–</b> ${fmt(high)}</small></div>`;
  }

  function marketCard(q, i) {
    const up = q.up, rsiNote = q.rsi == null ? "" : q.rsi >= 70 ? "stretched up" : q.rsi <= 30 ? "stretched down" : q.rsi >= 55 ? "healthy" : q.rsi <= 45 ? "soft" : "neutral";
    const side = (avg, label) => (avg == null ? "" : `<span class="chip ${q.price > avg ? "up" : "down"}">${label}-day average · ${q.price > avg ? "above" : "below"} ${num(avg)}</span>`);
    return `<article class="mcard" data-id="${esc(q.symbol)}" style="animation-delay:${i * 90}ms">
      <div class="eq" aria-hidden="true"><u></u><u></u><u></u><u></u></div>
      <header><div><b>${esc(q.name)}</b><small>${esc(q.symbol.replace(".NS", "").replace("^", ""))}${q.currency && !q.symbol.startsWith("^") ? " · " + esc(q.currency) : ""}</small></div>
        <div class="mprice"><span class="px">${numberHtml(q.price, q.price >= 1000 ? 0 : 2)}</span><span class="chg ${up ? "up" : "down"}">${arrow(up)} ${num(Math.abs(q.change))} · ${Math.abs(q.pct).toFixed(2)}%</span></div></header>
      <div class="chartbox" data-chart="${esc(q.symbol)}">${chart(q)}</div>
      <div class="mstats">
        ${barRange("DAY", q.day_low, q.day_high, q.price)}${barRange("52 WEEK", q.low52, q.high52, q.price, (v) => num(v, 0))}
        <div class="chips">${side(q.sma20, "20")}${side(q.sma50, "50")}${q.rsi != null ? `<span class="chip ${q.rsi >= 70 ? "down" : q.rsi <= 30 ? "up" : ""}">RSI ${Math.round(q.rsi)} · ${rsiNote}</span>` : ""}
        ${q.ret20 != null ? `<span class="chip ${q.ret20 >= 0 ? "up" : "down"}">1M ${q.ret20 >= 0 ? "+" : "−"}${Math.abs(q.ret20).toFixed(1)}%</span>` : ""}</div>
      </div>
      ${q.analysis ? `<p class="read">${esc(q.analysis)}</p>` : ""}
    </article>`;
  }

  function markets(d) {
    marketData = d;
    const all = [...d.indices, ...d.stocks];
    const moodChip = !d.asked && d.mood ? `<div class="mood m-${esc(d.mood)}"><b>MARKET MOOD · ${esc((MOODS[d.mood] || d.mood).toUpperCase())}</b><span>${esc(d.summary || "")}</span></div>` : "";
    const tabs = [[22, "1M"], [66, "3M"], [130, "6M"]].map(([n, l]) => `<button class="rtab${n === range ? " on" : ""}" data-range="${n}">${l}</button>`).join("");
    return `<div class="mhead"><div><h1>Markets</h1><div class="sub">${d.asked ? "Your request" : "Indices and your watchlist"} · change since the previous close · <b>technical read</b></div></div><div class="rtabs">${tabs}</div></div>
      ${moodChip}<div class="mgrid${all.length === 1 ? " single" : ""}">${all.map(marketCard).join("")}</div>
      <p class="foot">A technical read of recent prices (averages, momentum, ranges). It describes what the charts are doing; it is not a forecast and not financial advice. Prices come from Yahoo Finance and can be delayed or incomplete.</p>`;
  }

  function setRange(n) {
    range = n;
    document.querySelectorAll(".rtab").forEach((b) => b.classList.toggle("on", Number(b.dataset.range) === n));
    if (!marketData) return;
    [...marketData.indices, ...marketData.stocks].forEach((q) => {
      const box = document.querySelector(`[data-chart="${CSS.escape(q.symbol)}"]`);
      if (box) box.innerHTML = chart(q);
    });
  }

  /* crosshair on a chart: the price and date under the pointer */
  function hover(svg, clientX) {
    const q = marketData && [...marketData.indices, ...marketData.stocks].find((s) => s.symbol === svg.querySelector(".hit").dataset.sym);
    if (!q) return;
    const hist = q.history && q.history.length > 1 ? q.history : q.closes, n = Math.min(range, hist.length), from = hist.length - n;
    const box = svg.getBoundingClientRect(), W = 560, L = 8, R = 56, H = 200, T = 12, B = 24;
    const px = ((clientX - box.left) / box.width) * W, i = Math.max(0, Math.min(n - 1, Math.round(((px - L) / (W - L - R)) * (n - 1))));
    const pts = hist.slice(from), lo = Math.min(...pts), hi = Math.max(...pts), pad = (hi - lo) * 0.06 || 1;
    const x = L + (W - L - R) * (i / (n - 1)), yv = T + (H - T - B) * (1 - (pts[i] - (lo - pad)) / (hi - lo + 2 * pad));
    const g = svg.querySelector(".hover"); g.style.display = "";
    g.querySelector(".vx").setAttribute("x1", x); g.querySelector(".vx").setAttribute("x2", x);
    g.querySelector("circle").setAttribute("cx", x); g.querySelector("circle").setAttribute("cy", yv);
    const tip = g.querySelector(".tip"), date = ((q.dates || []).slice(-hist.length)[from + i]) || "";
    tip.textContent = `${num(pts[i])}${date ? "  ·  " + dayMonth(date) : ""}`;
    tip.setAttribute("x", Math.min(x + 8, W - R - 110)); tip.setAttribute("y", Math.max(yv - 10, T + 12));
  }

  document.addEventListener("mousemove", (e) => { const svg = e.target.closest && e.target.closest(".mchart"); if (svg) hover(svg, e.clientX); });
  document.addEventListener("mouseout", (e) => { const svg = e.target.closest && e.target.closest(".mchart"); if (svg && !svg.contains(e.relatedTarget)) svg.querySelector(".hover").style.display = "none"; });
  document.addEventListener("click", (e) => { const t = e.target.closest && e.target.closest(".rtab"); if (t) setRange(Number(t.dataset.range)); });

  /* light up the story being read, dim the rest, bring it into view */
  function focus(id) {
    const body = document.getElementById("sheet-body");
    if (!body) return;
    const cards = body.querySelectorAll("[data-id]");
    body.classList.toggle("has-focus", !!id);
    let target = null;
    cards.forEach((c) => { const on = !!id && c.dataset.id === id; c.classList.toggle("speaking", on); if (on) target = c; });
    if (target) target.scrollIntoView({ block: "center", behavior: "smooth" });
  }

  /* the words being spoken, typed out as a caption along the bottom of the sheet */
  let typing = null;
  function caption(text) {
    const el = document.getElementById("caption");
    if (!el) return;
    clearInterval(typing);
    const words = String(text || "").trim();
    el.classList.toggle("on", !!words);
    if (!words || matchMedia("(prefers-reduced-motion: reduce)").matches) { el.textContent = words; return; }
    let i = 0;
    typing = setInterval(() => { i += 3; el.textContent = words.slice(0, i); if (i >= words.length) clearInterval(typing); }, 28);
  }

  return { list, digest, deep, loader, focus, caption, storyCard, topicTitle, markets, setRange };
})();
