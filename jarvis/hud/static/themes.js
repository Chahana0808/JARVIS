/* The decorations and moving parts of each theme (themes.css has the looks and layouts). Every drawing here is original.
   applyDecor(name) is called by setTheme() in hud.js; it clears the old theme's pieces and starts the new one's. */
(function () {
  const bg = document.getElementById("decor-bg"), front = document.getElementById("decor-front"), centre = document.getElementById("decor-centre");
  let timers = [], snow = null;

  function stop() {
    timers.forEach(t => { if (typeof t === "object") t.undo(); else { clearInterval(t); clearTimeout(t); } }); timers = [];
    if (snow) { snow.stop(); snow = null; }
    bg.innerHTML = front.innerHTML = centre.innerHTML = "";
  }
  const every = (ms, fn) => timers.push(setInterval(fn, ms));
  const later = (ms, fn) => timers.push(setTimeout(fn, ms));
  const rnd = (a, b) => a + Math.random() * (b - a);
  const pick = list => list[Math.floor(Math.random() * list.length)];

  /* ---------------------------------------------------------------- STARK: armour display. An original helmet drawn round the orb,
     the vision curve, scan lines, many target reticles, a suit-status readout. With her own backdrop picture the drawing steps aside. */
  function stark() {
    const wrap = document.getElementById("orb-wrap");
    const helmet = document.createElement("div");
    helmet.className = "stark-helmet-wrap"; helmet.setAttribute("aria-hidden", "true");
    helmet.innerHTML = `
      <svg class="stark-helmet" viewBox="-260 -300 520 600">
        <defs>
          <linearGradient id="sh-gold" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd27a"/><stop offset=".55" stop-color="#c98a2e"/><stop offset="1" stop-color="#6e4313"/></linearGradient>
          <linearGradient id="sh-red" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff4a3d"/><stop offset=".5" stop-color="#9e1712"/><stop offset="1" stop-color="#3a0605"/></linearGradient>
          <radialGradient id="sh-glow"><stop offset="0" stop-color="#ff5a3d" stop-opacity=".35"/><stop offset="1" stop-color="#ff5a3d" stop-opacity="0"/></radialGradient>
        </defs>
        <circle r="250" fill="url(#sh-glow)"/>
        <path class="shell" fill="url(#sh-red)" d="M0-282 C150-282 236-178 238-40 C240 80 214 182 150 244 L74 282 H-74 L-150 244 C-214 182-240 80-238-40 C-236-178-150-282 0-282Z"/>
        <path class="crest" fill="url(#sh-gold)" d="M0-282 C40-282 62-250 64-214 L40-150 H-40 L-64-214 C-62-250-40-282 0-282Z"/>
        <path class="cheek" fill="url(#sh-gold)" d="M-238-40 C-232 70-206 168-150 236 L-118 200 C-160 140-182 60-186-30Z"/>
        <path class="cheek" fill="url(#sh-gold)" d="M238-40 C232 70 206 168 150 236 L118 200 C160 140 182 60 186-30Z"/>
        <path class="visor" d="M-214-96 C-120-140 120-140 214-96 L200-44 C110-80-110-80-200-44Z"/>
        <path class="seam" d="M-186-30 C-120 0 120 0 186-30 M-150 236 L-96 150 H96 L150 236 M-118 200 L-74 282 M118 200 L74 282"/>
        <path class="vent" d="M-60 196 H60 M-52 214 H52 M-44 232 H44"/>
        <circle class="ring" r="150"/>
      </svg>`;
    wrap.prepend(helmet);
    timers.push({ undo: () => helmet.remove() });
    bg.innerHTML = `<i class="stark-curve l"></i><i class="stark-curve r"></i><div class="stark-grid"></div>`;
    front.innerHTML = `<div class="stark-scan"></div><div class="stark-scan v"></div>
      <div class="stark-suit">
        ${[["ARMOUR", "88%", "96%"], ["POWER", "60%", "92%"], ["THRUST", "8%", "34%"], ["REPULSOR", "20%", "70%"], ["TARGETS", "10%", "45%"]]
          .map(([n, lo, hi]) => `<div>${n}<span><i style="--lo:${lo};--hi:${hi}"></i></span><b>${hi}</b></div>`).join("")}
      </div>`;
    const marks = Array.from({ length: 7 }, () => {
      const r = document.createElement("div"); r.className = "stark-reticle"; r.innerHTML = `<b></b>`; front.appendChild(r); return r;
    });
    const labels = ["TRACKING", "LOCK", "SCAN", "ANALYSE", "ID ?", "RANGE 4.2 m", "THERMAL", "VECTOR", "PING", "PROFILE", "SIGNAL", "MATCH 98%"];
    function move() {
      for (const r of marks) {
        if (Math.random() < .35) continue;                          // (not all at once: a busy, living display)
        r.classList.remove("lock");
        r.style.left = rnd(6, 90) + "vw"; r.style.top = rnd(12, 84) + "vh";
        r.querySelector("b").textContent = pick(labels) + " " + Math.floor(rnd(100, 999));
        later(1500, () => Math.random() < .55 && r.classList.add("lock"));
      }
    }
    move(); every(2600, move);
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

  /* ---------------------------------------------------------------- CHRISTMAS: a bright, snowy holiday night. All drawings original.
     With her own backdrop picture (data/backgrounds/xmas.jpg) the drawn scene steps aside and the snow, fog, lights, Santa, the
     decorated orb and the panel decorations play over her picture. */
  const GIFT_NOTES = ["Ho ho ho!", "Merry Christmas, C!", "A gift of 0 unread emails", "Hot cocoa, extra marshmallows", "Peace on Earth, and in the inbox",
                      "One more cookie? Go on.", "You've been very nice this year", "Snow day: approved", "Season's greetings from JARVIS"];
  const LIGHTS = ["#ff3b3b", "#ffd24a", "#3dff8b", "#4ab8ff", "#ff9a3c"];
  function sparkle(x, y, colours) {
    for (let i = 0; i < 16; i++) {
      const s = document.createElement("i"); s.className = "xmas-spark";
      const a = Math.random() * Math.PI * 2, d = rnd(30, 90);
      s.style.cssText = `left:${x}px;top:${y}px;background:${pick(colours)};--dx:${Math.cos(a) * d}px;--dy:${Math.sin(a) * d - 20}px`;
      document.body.appendChild(s); setTimeout(() => s.remove(), 950);
    }
  }
  function note(host, text) {
    const n = document.createElement("div"); n.className = "xmas-note"; n.textContent = text; host.appendChild(n); setTimeout(() => n.remove(), 3300);
  }
  function snowfall() {                                           // real six-armed snowflakes up close, soft specks far away
    const canvas = document.createElement("canvas"); canvas.id = "snow"; document.body.appendChild(canvas);
    const ctx = canvas.getContext("2d"); let w, h, flakes, run = true;
    function size() {
      w = canvas.width = innerWidth; h = canvas.height = innerHeight;
      flakes = Array.from({ length: Math.round(w * h / 7500) }, () => {
        const kind = Math.random();
        const crystal = kind < .16, near = kind < .05;
        return { x: rnd(0, w), y: rnd(0, h), r: crystal ? (near ? rnd(9, 15) : rnd(4.5, 8)) : rnd(.8, 2.6),
                 v: crystal ? (near ? rnd(1, 1.6) : rnd(.6, 1.1)) : rnd(.3, 1.1), s: rnd(0, 6), a: rnd(0, 6.28), spin: rnd(-.012, .012), crystal, near };
      });
    }
    function crystal(f) {                                         // six arms, each with two little branches, catching the light
      ctx.save(); ctx.translate(f.x, f.y); ctx.rotate(f.a);
      ctx.strokeStyle = `rgba(255,255,255,${f.near ? .8 : .92})`; ctx.lineWidth = f.near ? 1.6 : 1.1; ctx.lineCap = "round";
      ctx.shadowColor = "rgba(220,240,255,.9)"; ctx.shadowBlur = f.near ? 8 : 4;
      for (let i = 0; i < 6; i++) {
        ctx.rotate(Math.PI / 3);
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, -f.r);
        ctx.moveTo(0, -f.r * .55); ctx.lineTo(f.r * .28, -f.r * .78); ctx.moveTo(0, -f.r * .55); ctx.lineTo(-f.r * .28, -f.r * .78);
        ctx.moveTo(0, -f.r * .3); ctx.lineTo(f.r * .18, -f.r * .45); ctx.moveTo(0, -f.r * .3); ctx.lineTo(-f.r * .18, -f.r * .45);
        ctx.stroke();
      }
      ctx.restore();
    }
    size(); addEventListener("resize", size);
    (function frame(t) {
      if (!run) return;
      requestAnimationFrame(frame);
      if (document.hidden) return;
      ctx.clearRect(0, 0, w, h);
      for (const f of flakes) {
        f.y += f.v; f.x += Math.sin(t / 1700 + f.s) * (f.near ? .9 : .4); f.a += f.spin;
        if (f.y > h + 16) { f.y = -16; f.x = rnd(0, w); }
        if (f.crystal) { crystal(f); continue; }
        const g = ctx.createRadialGradient(f.x, f.y, 0, f.x, f.y, f.r);
        g.addColorStop(0, "rgba(255,255,255,.95)"); g.addColorStop(1, "rgba(255,255,255,0)");
        ctx.fillStyle = g; ctx.beginPath(); ctx.arc(f.x, f.y, f.r, 0, 6.2832); ctx.fill();
      }
    })(0);
    return { stop() { run = false; removeEventListener("resize", size); canvas.remove(); } };
  }
  function santa() {                                              // the reindeer in FRONT pulling, the sleigh behind, a trail of stardust
    const s = document.createElement("div"); s.className = "xmas-santa";
    const deer = x => `<g class="deer" transform="translate(${x} 0)">
        <path d="M0 40 C6 30 30 28 42 32 C48 28 52 22 54 16 L60 18 C60 26 56 34 50 38 C46 44 30 46 14 46 C8 46 2 44 0 40Z"/>
        <path d="M56 16 l-3-12 m3 12 l6-10 m-6 10 l11-4 m-14-4 l-5-6" stroke="#20160f" stroke-width="2" fill="none" stroke-linecap="round"/>
        <g class="legs"><path class="l1" d="M10 44 l-8 16"/><path class="l2" d="M16 45 l4 17"/><path class="l3" d="M36 44 l-6 16"/><path class="l4" d="M42 42 l10 14"/></g>
        <path d="M0 40 l-8-6" stroke="#20160f" stroke-width="2.5"/></g>`;
    s.innerHTML = `<svg viewBox="0 0 520 110" aria-hidden="true">
      ${Array.from({ length: 12 }, (_, i) => `<circle class="trail" cx="${70 - i * 9}" cy="${78 + (i % 3) * 3}" r="${2.6 - i * .18}"/>`).join("")}
      <g fill="#20160f">
        <g class="sleigh"><path d="M78 74 H150 C162 74 166 64 162 52 L154 44 L136 60 H86 Z"/><path d="M70 84 H160 C170 84 174 78 172 72" stroke="#20160f" stroke-width="3.5" fill="none" stroke-linecap="round"/>
          <circle cx="112" cy="44" r="11"/><path d="M102 38 L114 22 L126 38 Z"/><rect x="128" y="34" width="22" height="18" rx="3"/></g>
        <path class="reins" d="M150 58 C200 46 240 52 300 50 C360 48 400 50 450 46" stroke="#20160f" stroke-width="1.6" fill="none"/>
        ${deer(220)}${deer(300)}${deer(380)}${deer(460)}
      </g></svg>`;
    front.appendChild(s); later(17000, () => s.remove());
  }
  function shootingStar() {
    const st = document.createElement("i"); st.className = "xmas-shoot";
    st.style.left = rnd(10, 70) + "vw"; st.style.top = rnd(6, 26) + "vh";
    front.appendChild(st); later(1600, () => st.remove());
  }
  function snowball() {                                           // now and then a snowball flies across and bursts into powder
    const b = document.createElement("i"); b.className = "xmas-snowball";
    const fromLeft = Math.random() < .5, endX = rnd(30, 70), endY = rnd(40, 75);
    b.style.cssText = `--x0:${fromLeft ? -4 : 104}vw;--x1:${endX}vw;--y1:${endY}vh`;
    front.appendChild(b);
    later(1100, () => {
      const r = b.getBoundingClientRect(); b.remove();
      for (let i = 0; i < 22; i++) {
        const p = document.createElement("i"); p.className = "xmas-powder";
        const a = Math.random() * Math.PI * 2, d = rnd(20, 70);
        p.style.cssText = `left:${r.left + 10}px;top:${r.top + 10}px;--dx:${Math.cos(a) * d}px;--dy:${Math.sin(a) * d - 10}px;width:${rnd(3, 8)}px;height:${rnd(3, 8)}px`;
        document.body.appendChild(p); setTimeout(() => p.remove(), 1000);
      }
    });
  }
  function twinkles() {                                           // little four-pointed sparkles appearing and fading all over
    for (let i = 0; i < 3; i++) {
      const t = document.createElement("i"); t.className = "xmas-twinkle";
      t.style.cssText = `left:${rnd(2, 98)}vw;top:${rnd(4, 96)}vh;--s:${rnd(.5, 1.3)}`;
      front.appendChild(t); setTimeout(() => t.remove(), 2400);
    }
  }
  function frameLights() {                                        // a string of bulbs all round the edge of the screen
    const n = 64, colours = LIGHTS;
    return `<div class="xmas-frame">${Array.from({ length: n }, (_, i) => {
      const f = i / n, side = Math.floor(f * 4), p = (f * 4) % 1;
      const pos = [[p * 100, 0], [100, p * 100], [100 - p * 100, 100], [0, 100 - p * 100]][side];
      const c = colours[i % colours.length];
      return `<i style="left:${pos[0]}%;top:${pos[1]}%;color:${c};background:${c};animation-delay:${-rnd(0, 2)}s"></i>`;
    }).join("")}</div>`;
  }
  function tree() {                                               // a full, decorated tree: layered boughs, snow, baubles, lights, a star
    let boughs = "", baubles = "", bulbs = "";
    const tiers = [[60, 120, 70], [100, 170, 108], [140, 220, 150], [180, 270, 192], [220, 322, 236]];
    tiers.forEach(([top, bottom, half], i) => {
      boughs += `<path class="bough" d="M150 ${top} C${150 - half * .4} ${top + 30} ${150 - half * .8} ${bottom - 18} ${150 - half} ${bottom} C${150 - half * .5} ${bottom - 8} ${150 + half * .5} ${bottom - 8} ${150 + half} ${bottom} C${150 + half * .8} ${bottom - 18} ${150 + half * .4} ${top + 30} 150 ${top}Z" style="--d:${i}"/>
        <path class="snowline" d="M${150 - half} ${bottom} C${150 - half * .5} ${bottom - 10} ${150 + half * .5} ${bottom - 10} ${150 + half} ${bottom}"/>`;
      for (let k = 0; k < 4 + i; k++) {
        const x = 150 + rnd(-half * .8, half * .8), y = rnd(top + 26, bottom - 6);
        baubles += `<circle class="bauble" cx="${x}" cy="${y}" r="${rnd(4.5, 7.5)}" fill="url(#bl${k % 4})"/>`;
      }
      for (let k = 0; k < 8 + i * 2; k++) {
        const f = k / (7 + i * 2), x = 150 - half * .9 + f * half * 1.8, y = bottom - 14 - Math.sin(f * Math.PI) * 10;
        bulbs += `<circle class="tbulb" cx="${x}" cy="${y}" r="2.4" fill="${LIGHTS[(k + i) % LIGHTS.length]}" style="color:${LIGHTS[(k + i) % LIGHTS.length]};animation-delay:${-rnd(0, 2)}s"/>`;
      }
    });
    return `<svg class="xmas-tree" viewBox="0 0 300 380" aria-label="Christmas tree (click it)">
      <defs>${["#e8202c", "#ffd24a", "#3b8bff", "#ffffff"].map((c, k) => `<radialGradient id="bl${k}" cx=".35" cy=".3"><stop offset="0" stop-color="#fff"/><stop offset=".25" stop-color="${c}"/><stop offset="1" stop-color="#2a0a0a"/></radialGradient>`).join("")}
        <linearGradient id="bough" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2f8f4e"/><stop offset=".6" stop-color="#155a31"/><stop offset="1" stop-color="#0b3a20"/></linearGradient></defs>
      <ellipse cx="150" cy="352" rx="130" ry="14" fill="rgba(255,255,255,.7)"/>
      <rect x="138" y="318" width="24" height="36" fill="#6b4226"/>
      ${boughs}${bulbs}${baubles}
      <path class="star" d="M150 26 l8 17 19 3-14 13 4 19-17-9-17 9 4-19-14-13 19-3z"/>
    </svg>`;
  }
  function xmas() {
    // the drawn scene (behind everything; hidden when she has her own picture)
    bg.innerHTML = `<div class="xmas-scene">
        <div class="xmas-moon"></div>
        <svg class="xmas-hills" viewBox="0 0 1600 420" preserveAspectRatio="none"><path class="far" d="M0 220 C200 150 380 200 560 160 C760 115 960 190 1160 150 C1340 115 1480 150 1600 130 V420 H0Z"/>
          <path class="near" d="M0 300 C240 250 420 300 700 270 C980 240 1240 300 1600 260 V420 H0Z"/></svg>
        <svg class="xmas-pines" viewBox="0 0 1600 300" preserveAspectRatio="none">${Array.from({ length: 22 }, (_, i) => {
          const x = i * 76 + rnd(-20, 20), hgt = rnd(90, 190);
          return `<path d="M${x} ${300 - hgt} L${x + hgt * .28} 300 H${x - hgt * .28}Z" fill="#14402a"/><path d="M${x} ${300 - hgt} L${x + hgt * .12} ${300 - hgt * .62} H${x - hgt * .12}Z" fill="#f4faff" opacity=".9"/>`;
        }).join("")}</svg>
        <svg class="xmas-house" viewBox="0 0 260 220">
          <path d="M20 110 L130 30 L240 110Z" fill="#7a3b1c"/><path d="M8 116 L130 22 L252 116" stroke="#fff" stroke-width="12" fill="none" stroke-linejoin="round"/>
          <rect x="36" y="106" width="188" height="110" fill="#a9592b"/><rect x="36" y="106" width="188" height="110" fill="url(#gb)" opacity=".25"/>
          <defs><pattern id="gb" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M0 8 Q4 4 8 8 T16 8" stroke="#fff" fill="none"/></pattern></defs>
          <rect class="win" x="56" y="130" width="40" height="36" rx="4"/><rect class="win" x="164" y="130" width="40" height="36" rx="4"/>
          <rect x="112" y="150" width="36" height="66" rx="16" fill="#5b2b12"/><circle cx="140" cy="186" r="3" fill="#ffd24a"/>
          ${Array.from({ length: 12 }, (_, k) => `<circle class="hbulb" cx="${40 + k * 16}" cy="${112 + (k % 2) * 3}" r="3.2" fill="${LIGHTS[k % 5]}" style="color:${LIGHTS[k % 5]}"/>`).join("")}
          <path d="M36 216 H224" stroke="#fff" stroke-width="10" stroke-linecap="round"/>
        </svg>
        <div class="xmas-fog"></div><div class="xmas-fog two"></div>
      </div>`;
    // the string of lights along the top, a glowing bulb on each sag
    let bulbs = "", d = "M0 8";
    for (let x = 0; x <= 1600; x += 100) d += ` Q${x + 50} 50 ${x + 100} 8`;
    for (let x = 25, i = 0; x < 1600; x += 50, i++) {
      const y = 8 + 38 * Math.sin(((x % 100) / 100) * Math.PI) * .95;
      const c = LIGHTS[i % LIGHTS.length];
      bulbs += `<g class="bulb" style="color:${c};animation-delay:${-rnd(0, 2)}s"><rect x="${x - 3}" y="${y}" width="6" height="5" fill="#2b3b30"/><ellipse cx="${x}" cy="${y + 13}" rx="6" ry="9" fill="${c}"/></g>`;
    }
    front.innerHTML = frameLights() + `<svg class="xmas-lights" viewBox="0 0 1600 70" preserveAspectRatio="none" aria-hidden="true"><path d="${d}"/>${bulbs}</svg>
      <div class="xmas-greeting">✦ SEASON'S GREETINGS · ALL SYSTEMS MERRY ✦</div>`;
    // centre: the tree, a snowman, presents and cookies (presents and cookies can be clicked)
    centre.innerHTML = `${tree()}
      <svg class="xmas-snowman" viewBox="0 0 120 170" aria-hidden="true">
        <ellipse cx="60" cy="160" rx="50" ry="8" fill="rgba(255,255,255,.6)"/>
        <circle cx="60" cy="122" r="40" fill="url(#sn)"/><circle cx="60" cy="66" r="28" fill="url(#sn)"/><circle cx="60" cy="30" r="20" fill="url(#sn)"/>
        <defs><radialGradient id="sn" cx=".35" cy=".3"><stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#c9dcec"/></radialGradient></defs>
        <rect x="42" y="0" width="36" height="16" rx="2" fill="#1a1a1a"/><rect x="34" y="14" width="52" height="5" rx="2" fill="#1a1a1a"/><rect x="42" y="10" width="36" height="4" fill="#c8102e"/>
        <circle cx="53" cy="27" r="2.4" fill="#1a1a1a"/><circle cx="67" cy="27" r="2.4" fill="#1a1a1a"/><path d="M60 32 L78 36 L60 37Z" fill="#ff8a2a"/>
        <path d="M36 46 C50 54 70 54 84 46 L84 56 C70 62 50 62 36 56Z" fill="#c8102e"/><path d="M72 54 L78 80 L68 80 L66 56Z" fill="#c8102e"/>
        <circle cx="60" cy="66" r="2.6" fill="#1a1a1a"/><circle cx="60" cy="80" r="2.6" fill="#1a1a1a"/>
        <path d="M33 66 L6 48 M87 66 L114 50" stroke="#5b3a1e" stroke-width="3" stroke-linecap="round"/></svg>
      <div class="xmas-gifts">
        ${[["#c8102e", "#ffd24a", 64], ["#1f8f4e", "#ffffff", 50], ["#2f6fe0", "#ffd24a", 56], ["#ffd24a", "#c8102e", 44]].map(([box, ribbon, sz], i) => `
          <div class="xmas-gift" data-i="${i}"><svg width="${sz}" height="${sz}" viewBox="0 0 60 60">
            <defs><linearGradient id="gift${i}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".4" stop-color="${box}"/><stop offset="1" stop-color="#000" stop-opacity=".35"/></linearGradient></defs>
            <rect x="6" y="24" width="48" height="34" fill="${box}" rx="2"/><rect x="6" y="24" width="48" height="34" fill="url(#gift${i})" rx="2"/><rect x="27" y="24" width="6" height="34" fill="${ribbon}"/>
            <g class="lid"><rect x="2" y="16" width="56" height="10" fill="${box}" rx="2"/><rect x="2" y="16" width="56" height="10" fill="url(#gift${i})" rx="2"/><rect x="27" y="16" width="6" height="10" fill="${ribbon}"/>
              <path d="M30 16 C18 0 8 10 30 16 C52 10 42 0 30 16" fill="none" stroke="${ribbon}" stroke-width="3.4"/></g></svg></div>`).join("")}
        <div class="xmas-gift xmas-cookies"><svg width="80" height="44" viewBox="0 0 80 44">
          <ellipse cx="40" cy="36" rx="38" ry="7" fill="#eef3f6"/>
          <circle cx="26" cy="27" r="11" fill="#c98a4b"/><circle cx="52" cy="27" r="11" fill="#c98a4b"/><circle cx="39" cy="20" r="11" fill="#dc9d5c"/>
          ${[[22, 24], [29, 30], [48, 25], [55, 30], [36, 17], [42, 22]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="1.8" fill="#4a2a14"/>`).join("")}
          <circle class="bite" cx="48" cy="11" r="6.5" fill="rgba(0,0,0,.0)" stroke="none"/></svg></div>
      </div>`;
    // the orb in snow and lights: a wreath of bulbs round it, snow on top, a bow
    const wrap = document.getElementById("orb-wrap"), wreath = document.createElement("div");
    wreath.className = "xmas-wreath"; wreath.setAttribute("aria-hidden", "true");
    wreath.innerHTML = `<svg viewBox="-220 -220 440 440">
        <circle r="196" class="garland"/>
        ${Array.from({ length: 28 }, (_, k) => { const a = k / 28 * Math.PI * 2; const c = LIGHTS[k % 5];
          return `<circle class="wbulb" cx="${Math.cos(a) * 196}" cy="${Math.sin(a) * 196}" r="5.5" fill="${c}" style="color:${c};animation-delay:${-rnd(0, 2)}s"/>`; }).join("")}
        <path class="snowcap" d="M-150-128 C-110-176 110-176 150-128 C130-138 112-130 96-140 C80-130 60-142 40-136 C20-146 0-134-20-142 C-40-134-60-146-80-136 C-100-144-124-132-150-128Z"/>
        <g class="bow" transform="translate(0 196)"><path d="M0 0 C-30-26-46-6-30 8 C-18 16-6 6 0 0 C6 6 18 16 30 8 C46-6 30-26 0 0Z" fill="#c8102e"/><circle r="7" fill="#e8344a"/>
          <path d="M-4 6 L-16 34 M4 6 L16 34" stroke="#c8102e" stroke-width="6" stroke-linecap="round"/></g>
      </svg>`;
    wrap.prepend(wreath);
    timers.push({ undo: () => wreath.remove() });
    // every panel gets a decoration: a bauble on its heading, holly in a corner (CSS), snow on top (CSS)
    document.querySelectorAll(".stage-grid .panel").forEach(panel => {
      const holly = document.createElement("i"); holly.className = "xmas-holly"; holly.setAttribute("aria-hidden", "true");
      holly.innerHTML = `<svg viewBox="0 0 40 30"><path d="M4 16 C8 4 18 6 20 14 C22 6 32 4 36 16 C28 14 24 20 20 18 C16 20 12 14 4 16Z" fill="#1f8f4e"/><circle cx="17" cy="18" r="3.4" fill="#e8202c"/><circle cx="23" cy="18" r="3.4" fill="#e8202c"/><circle cx="20" cy="22.5" r="3.4" fill="#ff3b3b"/></svg>`;
      panel.appendChild(holly);
      const lights = document.createElement("i"); lights.className = "xmas-panel-lights"; lights.setAttribute("aria-hidden", "true");
      lights.innerHTML = Array.from({ length: 9 }, (_, k) => `<b style="color:${LIGHTS[k % 5]};background:${LIGHTS[k % 5]};animation-delay:${-rnd(0, 2)}s"></b>`).join("");
      panel.appendChild(lights);
      timers.push({ undo: () => { holly.remove(); lights.remove(); } });
    });
    const treeEl = centre.querySelector(".xmas-tree");
    treeEl.addEventListener("click", e => { treeEl.classList.toggle("fast"); sparkle(e.clientX, e.clientY, LIGHTS); });
    centre.querySelectorAll(".xmas-gift").forEach(g => g.addEventListener("click", e => {
      sparkle(e.clientX, e.clientY, LIGHTS);
      if (g.classList.contains("xmas-cookies")) { g.classList.toggle("eaten"); note(g, g.classList.contains("eaten") ? "Nom. Santa won't notice." : "Fresh batch!"); return; }
      g.classList.add("open"); note(g, pick(GIFT_NOTES)); setTimeout(() => g.classList.remove("open"), 2600);
    }));
    snow = snowfall();
    later(3500, santa); every(40000, santa);                     // Santa
    later(6000, shootingStar); every(9000, shootingStar);       // a shooting star now and then
    later(12000, snowball); every(21000, snowball);             // and a snowball
    every(700, twinkles);                                       // sparkles everywhere
  }

  const THEMES = { stark, mission, xmas };
  window.applyDecor = function (name) { stop(); (THEMES[name] || (() => {}))(); };
  window.applyDecor(document.documentElement.dataset.theme);
})();
