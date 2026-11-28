/* The decorations and moving parts of each theme (themes.css has the looks and layouts). Every drawing here is original.
   applyDecor(name) is called by setTheme() in hud.js; it clears the old theme's pieces and starts the new one's. */
(function () {
  const bg = document.getElementById("decor-bg"), front = document.getElementById("decor-front"), centre = document.getElementById("decor-centre");
  let timers = [], snow = null;

  function stop() {
    timers.forEach(t => clearInterval(t) || clearTimeout(t)); timers = [];
    if (snow) { snow.stop(); snow = null; }
    bg.innerHTML = front.innerHTML = centre.innerHTML = "";
  }
  const every = (ms, fn) => timers.push(setInterval(fn, ms));
  const later = (ms, fn) => timers.push(setTimeout(fn, ms));
  const rnd = (a, b) => a + Math.random() * (b - a);
  const pick = list => list[Math.floor(Math.random() * list.length)];

  /* ---------------------------------------------------------------- STARK: helmet, vision curve, scan, target reticles, suit status */
  function stark() {
    bg.innerHTML = `
      <svg class="stark-helmet" viewBox="-200 -240 400 480" aria-hidden="true">
        <path d="M0-226 C120-226 178-140 178-30 C178 70 150 150 96 196 L40 220 H-40 L-96 196 C-150 150-178 70-178-30 C-178-140-120-226 0-226Z"/>
        <path class="plate" d="M-150-120 C-90-176 90-176 150-120"/><path class="plate" d="M-162-60 H162"/>
        <path class="eye" d="M-168-40 C-100-62 100-62 168-40 L160 6 C100-12-100-12-160 6Z"/>
        <path d="M-120 40 V150 M-100 50 V166 M-80 58 V178 M120 40 V150 M100 50 V166 M80 58 V178"/>
        <path d="M-56 70 H56 L44 120 H-44Z"/><path d="M-30 140 H30 M-24 156 H24"/>
        <circle cx="0" cy="-150" r="10"/><path d="M0-226 V-160 M-178-30 H-196 M178-30 H196"/>
      </svg>
      <i class="stark-curve l"></i><i class="stark-curve r"></i>`;
    front.innerHTML = `<div class="stark-scan"></div>
      <div class="stark-suit">
        ${[["ARMOUR", "88%", "96%"], ["POWER", "60%", "92%"], ["THRUST", "8%", "34%"], ["REPULSOR", "20%", "70%"], ["TARGETS", "10%", "45%"]]
          .map(([n, lo, hi]) => `<div>${n}<span><i style="--lo:${lo};--hi:${hi}"></i></span><b>${hi}</b></div>`).join("")}
      </div>`;
    const marks = Array.from({ length: 3 }, (_, i) => {
      const r = document.createElement("div"); r.className = "stark-reticle"; r.innerHTML = `<b></b>`; front.appendChild(r); return r;
    });
    const labels = ["TRACKING", "LOCK", "SCAN", "ANALYSE", "ID ?", "RANGE 4.2 m", "THERMAL", "VECTOR"];
    function move() {
      for (const r of marks) {
        r.classList.remove("lock");
        r.style.left = rnd(8, 88) + "vw"; r.style.top = rnd(14, 82) + "vh";
        r.querySelector("b").textContent = pick(labels) + " " + Math.floor(rnd(100, 999));
        later(1700, () => Math.random() < .5 && r.classList.add("lock"));
      }
    }
    move(); every(4200, move);
  }

  /* ---------------------------------------------------------------- TRON: floor to the horizon, circuit traces, light cycles */
  function tron() {
    bg.innerHTML = `<div class="tron-floor"></div><div class="tron-horizon"></div>
      <svg class="tron-circuit" viewBox="0 0 1600 900" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%" aria-hidden="true">
        ${["M0 140 H260 L300 180 H520", "M1600 120 H1330 L1290 160 H1080", "M0 760 H180 L220 720 H420", "M1600 780 H1400 L1360 740 H1150",
           "M800 0 V60 L840 100 V180", "M60 0 V220 L100 260 V420"].map((d, i) =>
          `<path d="${d}"/><path class="pulse${i % 3 === 2 ? " o" : ""}" d="${d}" style="animation-delay:${-i * 0.7}s"/>`).join("")}
      </svg>
      <i class="tron-bike"></i><i class="tron-bike o"></i>`;
  }

  /* ---------------------------------------------------------------- MISSION: ground track, orbit, elapsed time, GO board, ticker */
  function mission() {
    let dots = "";
    for (let y = 30; y < 600; y += 18)                               // a dotted world (continents roughly where they are)
      for (let x = 20; x < 1180; x += 18) {
        const land = Math.sin(x / 140) * Math.cos(y / 95) + Math.sin((x + y) / 210) > .55;
        if (land) dots += `<circle class="dots" cx="${x}" cy="${y}" r="2.2"/>`;
      }
    let track = "M0 300", track2 = "M0 340";
    for (let x = 0; x <= 1200; x += 20) { track += ` L${x} ${300 + 170 * Math.sin(x / 190)}`; track2 += ` L${x} ${340 + 170 * Math.sin((x - 380) / 190)}`; }
    centre.innerHTML = `
      <svg class="mission-map" viewBox="0 0 1200 620" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        ${dots}<path class="track2" d="${track2}"/><path class="track" id="gtrack" d="${track}"/>
        <circle class="craft" r="6"><animateMotion dur="40s" repeatCount="indefinite"><mpath href="#gtrack"/></animateMotion></circle>
      </svg>
      <svg class="mission-orbit" viewBox="-300 -110 600 220" aria-hidden="true">
        <ellipse id="orb-path" rx="290" ry="90" transform="rotate(-12)"/>
        <circle class="sat" r="7"><animateMotion dur="14s" repeatCount="indefinite" path="M290 0 A290 90 0 1 1 -290 0 A290 90 0 1 1 290 0" rotate="auto"/></circle>
      </svg>
      <div class="mission-met">MISSION ELAPSED<b id="met">T+ 00:00:00</b></div>
      <div class="mission-board">${["WAKE", "SPEECH", "BRAIN", "VOICE", "NET", "SCREEN"].map(n => `<span>${n}</span>`).join("")}</div>
      <div class="mission-ticker"><div id="mission-ticker"></div></div>`;
    const started = Date.now();
    const met = document.getElementById("met");
    every(1000, () => {
      const s = Math.floor((Date.now() - started) / 1000);
      met.textContent = `T+ ${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
    });
    const ticker = document.getElementById("mission-ticker");
    const say = () => ticker.textContent = ["ALL STATIONS NOMINAL", "SPEECH LINK GO", "BRAIN ON LOCAL AND ONLINE STANDBY", "WEATHER GO",
      "MARKETS FEED NOMINAL", "COMMS QUIET", "WAKE WORD ARMED", "CREW: ONE (C)"].sort(() => Math.random() - .5).join("   ·   ");
    say(); every(40000, say);
    const board = centre.querySelectorAll(".mission-board span");
    every(7000, () => { board.forEach(b => b.classList.remove("hold")); if (Math.random() < .4) pick([...board]).classList.add("hold"); });
  }

  /* ---------------------------------------------------------------- CHRISTMAS: snow, lights, tree, gifts, cookies, Santa */
  const GIFT_NOTES = ["Ho ho ho!", "Merry Christmas, C!", "A gift of 0 unread emails", "Hot cocoa, extra marshmallows", "Peace on Earth, and in the inbox",
                      "One more cookie? Go on.", "You've been very nice this year", "Snow day: approved", "Season's greetings from JARVIS"];
  function sparkle(x, y, colours) {
    for (let i = 0; i < 14; i++) {
      const s = document.createElement("i"); s.className = "xmas-spark";
      const a = Math.random() * Math.PI * 2, d = rnd(30, 80);
      s.style.cssText = `left:${x}px;top:${y}px;background:${pick(colours)};--dx:${Math.cos(a) * d}px;--dy:${Math.sin(a) * d - 20}px`;
      document.body.appendChild(s); setTimeout(() => s.remove(), 950);
    }
  }
  function note(host, text) {
    const n = document.createElement("div"); n.className = "xmas-note"; n.textContent = text; host.appendChild(n); setTimeout(() => n.remove(), 3300);
  }
  function snowfall() {
    const canvas = document.createElement("canvas"); canvas.id = "snow"; document.body.appendChild(canvas);
    const ctx = canvas.getContext("2d"); let w, h, flakes, run = true;
    function size() {
      w = canvas.width = innerWidth; h = canvas.height = innerHeight;
      flakes = Array.from({ length: Math.round(w * h / 9000) }, () => ({ x: rnd(0, w), y: rnd(0, h), r: rnd(.8, 3.2), v: rnd(.3, 1.2), s: rnd(0, 6) }));
    }
    size(); addEventListener("resize", size);
    (function frame(t) {
      if (!run) return;
      requestAnimationFrame(frame);
      if (document.hidden) return;
      ctx.clearRect(0, 0, w, h); ctx.fillStyle = "rgba(255,255,255,.85)";
      for (const f of flakes) {
        f.y += f.v; f.x += Math.sin(t / 1600 + f.s) * .4;
        if (f.y > h + 4) { f.y = -4; f.x = rnd(0, w); }
        ctx.globalAlpha = .35 + f.r / 5; ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, 6.2832); ctx.fill();
      }
    })(0);
    return { stop() { run = false; removeEventListener("resize", size); canvas.remove(); } };
  }
  function santa() {
    const s = document.createElement("div"); s.className = "xmas-santa";
    s.innerHTML = `<svg viewBox="0 0 340 90" aria-hidden="true">
      ${[0, 52, 104].map(x => `<g transform="translate(${x} 30)" fill="#c58b5a">
          <ellipse cx="22" cy="18" rx="20" ry="9"/><rect x="8" y="24" width="3" height="16"/><rect x="32" y="24" width="3" height="16"/>
          <circle cx="44" cy="8" r="6"/><path d="M44 2 l-4-10 m4 10 l6-9 m-6 9" stroke="#c58b5a" stroke-width="2" fill="none"/>
          ${x === 104 ? '<circle cx="50" cy="8" r="3" fill="#ff3b30"/>' : ""}</g>`).join("")}
      <path d="M150 50 C170 60 175 46 170 40" stroke="#ffcf5c" stroke-width="1.5" fill="none"/>
      <g transform="translate(176 26)"><path d="M0 26 H86 C96 26 100 18 98 8 L92 0 L70 14 H10 Z" fill="#c8102e" stroke="#ffcf5c" stroke-width="2"/>
        <path d="M-6 34 H96 C104 34 106 30 106 26" stroke="#ffcf5c" stroke-width="3" fill="none"/>
        <circle cx="40" cy="2" r="11" fill="#c8102e"/><circle cx="40" cy="8" r="6" fill="#f3d2b5"/><path d="M30-4 L40-18 L52-4 Z" fill="#c8102e"/>
        <circle cx="40" cy="-18" r="3" fill="#fff"/><path d="M33 10 Q40 20 47 10" fill="#fff"/>
        <rect x="58" y="-8" width="20" height="16" rx="2" fill="#2fbf71" stroke="#ffcf5c"/></g>
      ${Array.from({ length: 9 }, (_, i) => `<circle class="trail" cx="${300 + i * 9}" cy="${58 + (i % 3) * 4}" r="${2 - i * .15}"/>`).join("")}
    </svg>`;
    front.appendChild(s); later(16500, () => s.remove());
  }
  function xmas() {
    const colours = ["#ff4d5e", "#ffcf5c", "#4fe3a1", "#5cc8ff", "#ff9f40"];
    let bulbs = "", d = "M0 10";
    for (let x = 0; x <= 1600; x += 80) d += ` Q${x + 40} 46 ${x + 80} 10`;
    for (let x = 20; x < 1600; x += 40) {
      const y = 10 + 36 * Math.sin(((x % 80) / 80) * Math.PI) * .9;
      bulbs += `<ellipse class="bulb" cx="${x}" cy="${y + 7}" rx="5" ry="7" fill="${colours[(x / 40) % colours.length | 0]}" style="color:${colours[(x / 40) % colours.length | 0]}"/>`;
    }
    front.innerHTML = `<svg class="xmas-lights" viewBox="0 0 1600 60" preserveAspectRatio="none" aria-hidden="true"><path d="${d}"/>${bulbs}</svg>
      <div class="xmas-greeting">SEASON'S GREETINGS · ALL SYSTEMS MERRY</div>`;
    // the tree: a wireframe tree of lit nodes, a star on top; and on the right gifts and a plate of cookies
    let orns = "";
    for (let i = 0; i < 34; i++) {
      const y = rnd(40, 300), half = (y - 20) * .42;
      orns += `<circle class="orn" cx="${120 + rnd(-half, half)}" cy="${y}" r="${rnd(3, 6)}" fill="${pick(colours)}" style="filter:drop-shadow(0 0 5px currentColor);color:inherit"/>`;
    }
    centre.innerHTML = `
      <svg class="xmas-tree" viewBox="0 0 240 340" aria-label="Christmas tree (click it)">
        <rect class="trunk" x="108" y="300" width="24" height="34" rx="3"/>
        <path class="layer" d="M120 20 L190 120 H50 Z"/><path class="layer" d="M120 70 L210 200 H30 Z"/><path class="layer" d="M120 140 L230 305 H10 Z"/>
        <path class="wire" d="M70 110 Q120 130 175 104 M48 190 Q120 220 195 182 M26 290 Q120 320 218 280"/>
        ${orns}
        <path class="star" d="M120 2 l6 13 14 2-10 10 3 14-13-7-13 7 3-14-10-10 14-2z"/>
      </svg>
      <div class="xmas-gifts">
        ${[["#c8102e", "#ffcf5c", 60], ["#2fbf71", "#ff4d5e", 46], ["#5cc8ff", "#ffffff", 52]].map(([box, ribbon, s], i) => `
          <div class="xmas-gift" data-i="${i}"><svg width="${s}" height="${s}" viewBox="0 0 60 60">
            <rect x="6" y="24" width="48" height="34" fill="${box}" rx="2"/><rect x="27" y="24" width="6" height="34" fill="${ribbon}"/>
            <g class="lid"><rect x="2" y="16" width="56" height="10" fill="${box}" rx="2" stroke="rgba(0,0,0,.2)"/><rect x="27" y="16" width="6" height="10" fill="${ribbon}"/>
              <path d="M30 16 C20 2 10 10 30 16 C50 10 40 2 30 16" fill="none" stroke="${ribbon}" stroke-width="3"/></g></svg></div>`).join("")}
        <div class="xmas-gift xmas-cookies"><svg width="74" height="40" viewBox="0 0 74 40">
          <ellipse cx="37" cy="32" rx="35" ry="7" fill="#e9eef2"/>
          <circle cx="24" cy="24" r="10" fill="#c98a4b"/><circle cx="48" cy="24" r="10" fill="#c98a4b"/><circle cx="36" cy="18" r="10" fill="#d9995a"/>
          ${[[21, 21], [27, 26], [45, 22], [50, 27], [34, 15], [39, 19]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.6" fill="#4a2a14"/>`).join("")}
          <circle class="bite" cx="44" cy="10" r="6" fill="#061019"/></svg></div>
      </div>`;
    const tree = centre.querySelector(".xmas-tree");
    tree.addEventListener("click", e => { tree.classList.toggle("fast"); sparkle(e.clientX, e.clientY, colours); });
    centre.querySelectorAll(".xmas-gift").forEach(g => g.addEventListener("click", e => {
      sparkle(e.clientX, e.clientY, colours);
      if (g.classList.contains("xmas-cookies")) { g.classList.toggle("eaten"); note(g, g.classList.contains("eaten") ? "Nom. Santa won't notice." : "Fresh batch!"); return; }
      g.classList.add("open"); note(g, pick(GIFT_NOTES)); setTimeout(() => g.classList.remove("open"), 2600);
    }));
    snow = snowfall();
    later(4000, santa); every(45000, santa);                           // Santa flies past now and then
  }

  const THEMES = { stark, tron, mission, xmas };
  window.applyDecor = function (name) { stop(); (THEMES[name] || (() => {}))(); };
  window.applyDecor(document.documentElement.dataset.theme);
})();
