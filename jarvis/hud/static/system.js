/* The sheets for system control (Phase 4): what is open, "close these?" confirmation, the state of the laptop, and a
   one-line action card (Bluetooth, volume, lock...). Loaded after sheets.js and before hud.js, which supplies $, esc and
   the sheet opener (only used when a function is called). */
"use strict";

const SystemSheets = (() => {
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const short = (t, n = 64) => (t.length > n ? t.slice(0, n - 1) + "…" : t);
  const GLYPHS = [["jarvis", "J"], ["chrome", "◉"], ["edge", "e"], ["spotify", "♫"], ["whatsapp", "✆"], ["code", "‹›"], ["word", "W"],
    ["excel", "X"], ["powerpoint", "P"], ["notepad", "≡"], ["calculator", "±"], ["terminal", "›_"], ["prompt", "›_"], ["powershell", "›_"],
    ["claude", "✦"], ["zoom", "▣"], ["explorer", "▤"]];
  const glyph = (name) => { const n = String(name).toLowerCase(); const hit = GLYPHS.find(([k]) => n.includes(k)); return hit ? hit[1] : n.replace(/^the /, "").charAt(0).toUpperCase(); };

  /* every open app as a card; the one in front is lit; protected ones carry a lock */
  function windows(d) {
    const apps = d.apps || [];
    const note = d.note ? `<div class="sys-note">${esc(d.note)}</div>` : "";
    const playing = d.playing
      ? `<div class="now-playing"><div class="np-eq" aria-hidden="true"><u></u><u></u><u></u><u></u><u></u></div>
          <div><small>NOW PLAYING · ${esc(d.playing.service)}</small><b>${esc(short(d.playing.title, 90))}</b></div></div>` : "";
    return `<h1>${d.mode === "playing" ? "Now playing" : "Open apps"}</h1>
      <div class="sub">${plural(apps.length, "app")} open${d.mode === "front" ? " · <b>in front</b> is lit" : ""}</div>${note}${playing}
      <div class="app-grid">${apps.map((a, i) => `<div class="app${a.front ? " front" : ""}${a.protected ? " locked" : ""}${a.closing ? " closing" : ""}" style="animation-delay:${i * 55}ms">
          <span class="app-ico">${esc(glyph(a.name))}</span>
          <div><b>${esc(a.name)}</b><small>${esc(short(a.title || "", 44))}${a.windows > 1 ? ` · ${a.windows} windows` : ""}</small></div>
          ${a.protected ? `<i class="lock" title="protected">PROTECTED</i>` : ""}
        </div>`).join("") || `<div class="skeleton">Nothing else is open.</div>`}</div>`;
  }

  /* "close these?": the list, what is being left alone, and the words to say */
  function confirm(d) {
    return `<h1>${esc(d.title || "Close these apps?")}</h1><div class="sub">Needs your word · <b>nothing closes until you say yes</b></div>
      ${d.note ? `<div class="sys-note warn">${esc(d.note)}</div>` : ""}
      <div class="app-grid">${(d.items || []).map((n, i) => `<div class="app closing" style="animation-delay:${i * 55}ms"><span class="app-ico">${esc(glyph(n))}</span><div><b>${esc(n)}</b><small>will be asked to close</small></div></div>`).join("")}</div>
      ${(d.kept || []).length ? `<div class="sys-note">Staying open: ${esc(d.kept.join(", "))}</div>` : ""}
      <div class="say-row"><span class="say yes">say “yes”</span><span class="say no">say “no”</span></div>`;
  }

  /* CPU, memory, storage, battery as rings with the numbers beside them */
  function ring(label, value, unit, detail, warn = 75, bad = 90, invert = false) {
    const cls = value == null ? "" : (invert ? value <= 15 : value >= bad) ? "bad" : (invert ? value <= 40 : value >= warn) ? "warn" : "";
    const off = value == null ? 100 : 100 - Math.max(0, Math.min(100, value));
    return `<div class="stat ${cls}"><svg viewBox="0 0 120 120"><circle class="trk" cx="60" cy="60" r="50"/><circle class="val" cx="60" cy="60" r="50" pathLength="100" style="stroke-dashoffset:${off}"/></svg>
      <b>${value == null ? "—" : value}<em>${unit}</em></b><i>${label}</i><small>${detail}</small></div>`;
  }
  function status(d) {
    const battery = d.battery;
    return `<h1>This laptop</h1><div class="sub">Live · up <b>${esc(d.uptime_h >= 48 ? Math.round(d.uptime_h / 24) + " days" : d.uptime_h + " hours")}</b></div>
      <div class="stat-grid">
        ${ring("Processor", d.cpu, "%", "right now", 70, 90)}
        ${ring("Memory", d.ram.percent, "%", `${d.ram.free} GB free of ${d.ram.total}`)}
        ${ring("Storage", d.disk.percent, "%", `${d.disk.free} GB free of ${d.disk.total}`, 80, 92)}
        ${battery ? ring("Battery", battery.percent, "%", battery.plugged ? "charging" : "on battery", 40, 15, true) : ring("Battery", null, "", "none found")}
      </div>`;
  }

  /* a single action's result: a big word and a line under it */
  function action(d) {
    return `<div class="act ${esc(d.tone || "")}"><div class="act-ico">${esc(d.icon || "◆")}</div>
      <small>${esc(String(d.title || "").toUpperCase())}</small><b>${esc(d.value || "")}</b><span>${esc(d.detail || "")}</span>
      ${d.level != null ? `<div class="act-bar"><u style="width:${Math.max(0, Math.min(100, d.level))}%"></u></div>` : ""}</div>`;
  }

  /* a tutor-style explanation: the topic, a definition, numbered steps, a worked example and the point of it all */
  function explain(d) {
    const steps = (d.steps || []).map((s, i) => `<div class="exp-step" style="animation-delay:${120 + i * 140}ms"><b>${i + 1}</b><span>${esc(s)}</span></div>`).join("");
    return `<h1>${esc(d.topic || "Explained")}</h1><div class="sub">Explained · <b>by the local brain</b></div>
      <div class="exp-def">${esc(d.definition || "")}</div>
      ${steps ? `<div class="exp-steps">${steps}</div>` : ""}
      ${d.example ? `<div class="exp-ex"><small>EXAMPLE</small><pre>${esc(d.example)}</pre></div>` : ""}
      ${d.takeaway ? `<div class="exp-take"><small>THE POINT</small>${esc(d.takeaway)}</div>` : ""}`;
  }

  return { windows, confirm, status, action, explain };
})();
