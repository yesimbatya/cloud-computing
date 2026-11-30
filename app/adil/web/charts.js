/* Shared charts. One file for the Streamlit components and the offline HTML.
   Everything works from the view model built by app/adil/data.py (no fetching, no fake data). */
(function () {
  const IE = {};
  const MON = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
  const sgn = (v, d = 1) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d) + "%";
  const q = (a, p) => { if (!a.length) return NaN; const s = [...a].sort((x, y) => x - y), i = (s.length - 1) * p, l = Math.floor(i); return s[l] + (s[Math.ceil(i)] - s[l]) * (i - l); };
  const money = v => "$" + v.toFixed(2);
  const fmtD = s => { const [y, m, d] = s.split("-"); return `${+d} ${MON[m - 1]} ${y}`; };
  const fmtS = s => { const [, m, d] = s.split("-"); return `${+d} ${MON[m - 1]}`; };
  const fmtMY = s => { const [y, m] = s.split("-"); return `${MON[m - 1]} ${y.slice(2)}`; };
  const cls = v => v == null ? "" : v >= 0 ? "up" : "down";
  const chg = v => v == null ? `<span class="mute">—</span>` : `<span class="${cls(v)} num">${sgn(v)}</span>`;
  const line = p => p.map(([x, y], i) => `${i ? "L" : "M"}${x} ${y}`).join("");  // straight segments: only these points are measured
  const WL = {1: "by the next day", 5: "in a week", 20: "in a month"}, WS = {1: "Next day", 5: "1 week", 20: "1 month"};
  IE.u = {esc, sgn, q, money, fmtD, fmtS, cls, chg, WL, WS};

  /* past cases: compact statistics from data.py (percentiles + a spread sample) */
  const _cache = new WeakMap();
  const rowsOf = r => ({tk: r[0], d: r[1], w: {1: r[2], 5: r[3], 20: r[4]}});
  IE.ev = (V, code) => V.events[code] || {n: 0};
  IE.n = (V, code) => IE.ev(V, code).n || 0;
  IE.cases = (V, code) => {  // a sample of up to 300 real past cases, spread over the years
    let m = _cache.get(V); if (!m) { m = {}; _cache.set(V, m); }
    return m[code] ??= (IE.ev(V, code).sample || []).map(rowsOf);
  };
  IE.recentCases = (V, code) => (IE.ev(V, code).recent || []).map(rowsOf);
  IE.typical = (V, code, w = 5) => { const a = IE.ev(V, code).absq; return a ? a[w][50] : NaN; };
  IE.share = (V, code, v, w) => {  // % of past cases with a smaller move than |v|
    const a = IE.ev(V, code).absq; if (!a || v == null) return null; const x = Math.abs(v), p = a[w];
    if (x <= p[0]) return 0; if (x >= p[100]) return 100;
    let i = 1; while (p[i] < x) i++; return Math.round(i - 1 + (x - p[i - 1]) / ((p[i] - p[i - 1]) || 1));
  };
  IE.bigger = (V, code, v, w) => { const p = IE.share(V, code, v, w), n = IE.n(V, code); return p == null ? "" : p >= 100 ? `bigger than all ${n.toLocaleString()}` : `bigger than ${p}% of ${n.toLocaleString()}`; };
  IE.small = (V, code) => { const n = IE.n(V, code); return n > 0 && n < (V.minCases || 30); };
  IE.edgar = (co, f) => `https://www.sec.gov/Archives/edgar/data/${parseInt(co.cik, 10)}/${f.acc.replace(/-/g, "")}/`;
  /* the window that matches how long a filing has been out (for fair comparison with past cases) */
  IE.cmpWindow = f => f.elapsed >= 20 ? 20 : f.elapsed >= 5 ? 5 : 1;
  IE.minsAgo = (iso, now) => Math.max(1, Math.round(((now || Date.now()) - Date.parse(iso)) / 60000));
  IE.isJust = (f, now) => !!(f && f.streamAt && (now || Date.now()) - Date.parse(f.streamAt) < 60 * 60e3);
  IE.agoText = (f, now) => IE.isJust(f, now) ? (f.elapsed === 0 ? `${IE.minsAgo(f.streamAt, now)} min ago` : `arrived ${IE.minsAgo(f.streamAt, now)} min ago · filed ${fmtD(f.day0)}`) : f.elapsed === 0 ? "today" : f.elapsed === 1 ? "1 trading day ago" : `${f.elapsed} trading days ago`;

  /* share price chart with clickable filing markers */
  const RANGES = [["1M", 21], ["6M", 126], ["1Y", 252], ["5Y", 1260], ["Max", 1e9]];
  IE.priceChart = function (el, V, co, opt = {}) {
    let rg = opt.range || "1Y", first = true;
    const draw = () => {
      const P = co.P, n0 = P.length, win = opt.win;
      let from = win ? Math.max(0, win[0]) : Math.max(0, n0 - 1 - RANGES.find(r => r[0] === rg)[1]);
      const to = win ? Math.min(n0 - 1, win[1]) : n0 - 1;
      while (from < to && P[from] == null) from++;
      const step = Math.max(1, Math.ceil((to - from) / 700)), pts = [];
      for (let i = from; i <= to; i += step) if (P[i] != null) pts.push({i, v: P[i]});
      if (pts[pts.length - 1].i !== to && P[to] != null) pts.push({i: to, v: P[to]});
      const n = pts.length, W = 780, H = 300, pl = 6, pr = 64, pt = 16, pb = 30, base = pts[0].v, last = pts[n - 1].v;
      const vs = pts.map(p => p.v), lo0 = Math.min(...vs), hi0 = Math.max(...vs), pad = (hi0 - lo0) * .12 || 1, lo = Math.max(0, lo0 - pad), hi = hi0 + pad;
      const X = k => pl + k / Math.max(1, n - 1) * (W - pl - pr), Y = v => pt + (1 - (v - lo) / (hi - lo)) * (H - pt - pb);
      const day = i => V.cal[co.start + i], col = last >= base ? "var(--up)" : "var(--down)";
      const lbl = win ? `from ${fmtS(day(from))} to ${fmtD(day(to))}` : rg === "Max" ? "since " + day(from).slice(0, 4) : {"1M": "past month", "6M": "past 6 months", "1Y": "past year", "5Y": "past 5 years"}[rg];
      const line = "M" + pts.map((p, k) => X(k).toFixed(1) + " " + Y(p.v).toFixed(1)).join("L");
      const ticks = [0, 1, 2, 3].map(k => lo0 + k * (hi0 - lo0) / 3);
      let xl = ""; for (let j = 0; j < 5; j++) { const k = Math.round(j * (n - 1) / 4), d = day(pts[k].i), s = (to - from) > 1500 ? d.slice(0, 4) : (to - from) > 200 ? fmtMY(d) : fmtS(d); xl += `<text x="${X(k)}" y="${H - 8}" text-anchor="${j === 0 ? "start" : j === 4 ? "end" : "middle"}">${s}</text>`; }
      const long = (to - from) > 400, ty = {};
      const sameDay = {};  // one circle per day: the main filing (lowest id = most important), with a count of the others
      co.all.forEach(f => { if (f.t >= from && f.t <= to) (sameDay[f.t] ??= []).push(f); });
      const fl = Object.values(sameDay).map(g => { const m = g.find(f => f.id === opt.hl) || g.reduce((a, b) => a.id < b.id ? a : b); m._more = g.length - 1; return m; })
        .filter(f => !long || f.id === co.recent || f.id === opt.hl || (f.w[1] != null && Math.abs(f.w[1]) >= (ty[f.c] ??= IE.typical(V, f.c, 1)) * 1.8));
      const near = t => { let bk = 0, bd = 1e9; pts.forEach((p, k) => { const d = Math.abs(p.i - t); if (d <= bd) { bd = d; bk = k; } }); return bk; };
      const mk = fl.map(f => { const k = near(f.t), r1 = f.w[1], c = r1 == null ? "var(--accent)" : r1 >= 0 ? "var(--up)" : "var(--down)", big = f.id === co.recent || f.id === opt.hl;
        return `<g class="mk" data-id="${f.id}" tabindex="0" role="link" aria-label="${esc(f.title)}, ${fmtD(f.day0)}" transform="translate(${X(k).toFixed(1)},${Y(pts[k].v).toFixed(1)})"><circle class="o" r="${big ? 7 : long ? 4.5 : 6}" style="fill:${big ? c : "var(--surface)"};stroke:${c};stroke-width:${long && !big ? 2 : 2.5}"/></g>`; }).join("");
      const head = `<div class="top"><div><div class="pv num" data-pv>${money(last)}</div><div class="pd num" data-pd></div></div>${win ? "" : `<div class="seg" data-rg>${RANGES.map(r => `<button data-range="${r[0]}" aria-pressed="${rg === r[0]}">${r[0]}</button>`).join("")}</div>`}</div>`;
      const svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Share price ${lbl}" class="${first ? "" : "fade"}">
        <defs><linearGradient id="ga" x1="0" x2="0" y1="0" y2="1"><stop offset="0" style="stop-color:${col};stop-opacity:.16"/><stop offset="1" style="stop-color:${col};stop-opacity:0"/></linearGradient></defs>
        ${ticks.map(v => `<line x1="${pl}" x2="${W - pr}" y1="${Y(v)}" y2="${Y(v)}" style="stroke:var(--line)"/><text x="${W - pr + 8}" y="${Y(v) + 4}">${money(v)}</text>`).join("")}
        <path d="${line}L${X(n - 1)} ${H - pb}L${X(0)} ${H - pb}Z" fill="url(#ga)"/><path d="${line}" fill="none" style="stroke:${col};stroke-width:2;stroke-linejoin:round"/>
        ${xl}<g data-xh style="display:none"><line y1="${pt}" y2="${H - pb}" style="stroke:var(--mute)"/><circle r="4.5" style="fill:${col};stroke:var(--surface);stroke-width:2"/></g>
        <rect x="${pl}" y="0" width="${W - pl - pr}" height="${H - pb}" fill="transparent"/>${mk}</svg>`;
      const legend = `<div class="legend"><span><i style="border:2px solid var(--up)"></i>Filing, stock beat the market next day</span><span><i style="border:2px solid var(--down)"></i>Filing, stock lagged the market</span><span><i style="background:var(--accent)"></i>Newest filing</span><span>${long ? "Long ranges show only unusually big reactions." : "Hover a circle for details, click to open it."}</span></div>`;
      const old = el.querySelector(".pwrap svg");
      const render = () => {
        el.innerHTML = head + `<div class="pwrap">${svg}<div class="tip"></div></div>` + legend;
        const s = el.querySelector("svg"), xh = s.querySelector("[data-xh]"), tip = el.querySelector(".tip"), pv = el.querySelector("[data-pv]"), pd = el.querySelector("[data-pd]");
        requestAnimationFrame(() => s.classList.remove("fade"));
        const setHead = (v, l) => { const d = v - base; pv.textContent = money(v); pd.innerHTML = `<span class="${d >= 0 ? "up" : "down"}">${d >= 0 ? "+" : "−"}${money(Math.abs(d))} (${sgn(d / base * 100, 2)})</span><span class="mute">${l || lbl}</span>`; };
        setHead(last);
        const at = e => { const r = s.getBoundingClientRect(), x = (e.clientX - r.left) * W / r.width; return Math.max(0, Math.min(n - 1, Math.round((x - pl) / (W - pl - pr) * (n - 1)))); };
        s.onpointermove = e => { if (e.target.closest(".mk")) return; const k = at(e); xh.style.display = ""; xh.setAttribute("transform", `translate(${X(k)},0)`); xh.querySelector("circle").setAttribute("cy", Y(pts[k].v)); setHead(pts[k].v, fmtD(day(pts[k].i))); tip.classList.remove("on"); };
        s.onpointerleave = () => { xh.style.display = "none"; tip.classList.remove("on"); setHead(last); };
        el.querySelectorAll(".mk").forEach(m => {
          const f = co.all.find(x => x.id === +m.dataset.id);
          const show = () => { xh.style.display = "none"; const tr = m.getAttribute("transform").match(/[-\d.]+/g); tip.style.left = (tr[0] / W * 100) + "%"; tip.style.top = `calc(${tr[1] / H * 100}% - 14px)`;
            tip.innerHTML = `<b>${esc(f.title)}</b><div class="mute">${IE.isJust(f, opt.now) ? "Just in · " + IE.minsAgo(f.streamAt, opt.now) + " min ago" : fmtD(f.day0)} · Item ${f.codes.join(", ")}</div><div>${f.w[1] == null ? (f.soFar == null ? "No market reaction yet" : `So far: <span class="${cls(f.soFar)}">${sgn(f.soFar)}</span> vs market`) : `Next day: <span class="${cls(f.w[1])}">${sgn(f.w[1])}</span>${f.w[5] != null ? ` · 1 week: <span class="${cls(f.w[5])}">${sgn(f.w[5])}</span>` : ""} <span class="mute">vs market</span>`}</div>${f._more ? `<div class="mute">+${f._more} more filing${f._more > 1 ? "s" : ""} that day</div>` : ""}<div class="mute">Click to open</div>`;
            tip.classList.add("on"); };
          m.onpointerenter = show; m.onfocus = show; m.onpointerleave = () => tip.classList.remove("on"); m.onblur = () => tip.classList.remove("on");
          const open = () => opt.go && opt.go(`company/${co.tk}/f/${f.id}`); m.onclick = open; m.onkeydown = e => { if (e.key === "Enter") open(); };
        });
        const sg = el.querySelector("[data-rg]"); if (sg) sg.onclick = e => { e.stopPropagation(); const r = e.target.dataset.range; if (r && r !== rg) { rg = r; first = false; draw(); opt.onRange && opt.onRange(r); } };
        opt.onDraw && opt.onDraw();
      };
      if (old && !first) { old.classList.add("fade"); setTimeout(render, 110); } else render();
      first = false;
    };
    draw();
  };

  /* "How the market reacted to this news before" */
  IE.reactChart = function (el, V, code, mine, name, opt = {}) {
    let sel = opt.window || 5, animate = opt.animate !== false;
    const draw = () => {
      const e = IE.ev(V, code), cs = IE.cases(V, code), ws = [0, 1, 5, 20], pos = [0, .2, .47, 1], W = 780, H = 300, pl = 74, pr = 170, pt = 16, pb = 34;
      if (!e.n) { el.innerHTML = `<h2>${esc(opt.title || "How the market reacted to this news before")}</h2><p class="sub">No finished past cases of this kind before ${fmtD(V.asOf)}.</p>`; opt.onDraw && opt.onDraw(); return; }
      const P = j => ws.map(w => w ? e.q[w][j] : 0), med = P(2), good = P(4), bad = P(0);
      const mv = mine ? ws.map(w => w ? (mine[w] ?? null) : 0) : null, mvals = mv ? mv.filter(v => v != null).map(Math.abs) : [];
      const lim = Math.ceil(Math.max(10, good[3], -bad[3], ...mvals) / 5) * 5, X = i => pl + pos[i] * (W - pl - pr), Y = v => pt + (1 - (Math.max(-lim, Math.min(lim, v)) + lim) / (2 * lim)) * (H - pt - pb);
      const si = ws.indexOf(sel), ln = a => line(a.map((v, i) => [X(i), Y(v)]));
      const inR = cs.filter(x => Math.max(Math.abs(x.w[1]), Math.abs(x.w[5]), Math.abs(x.w[20])) < lim * .92), grey = inR.filter((_, i) => i % Math.max(1, Math.floor(inR.length / 14)) === 0).slice(0, 14);
      let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="How the market reacted to this news before" class="${animate ? "draw" : ""}">`;
      s += `<rect x="${X(0)}" y="${pt}" width="${X(si) - X(0)}" height="${H - pt - pb}" rx="6" style="fill:var(--band);transition:width .25s var(--ease-io)"/>`;
      [lim, 0, -lim].forEach(g => s += `<line x1="${X(0)}" x2="${X(3)}" y1="${Y(g)}" y2="${Y(g)}" style="stroke:var(--line);${g ? "" : "stroke-width:1.5"}"/><text x="${pl - 8}" y="${Y(g) + 4}" text-anchor="end">${g ? (g > 0 ? "+" : "−") + Math.abs(g) + "%" : "0 change"}</text>`);
      ["news", "next day", "1 week", "1 month"].forEach((t, i) => s += `<text x="${X(i)}" y="${H - 10}" text-anchor="${i ? "middle" : "start"}" ${i === si ? 'class="s"' : ""}>${t}</text>`);
      grey.forEach(x => s += `<path class="ln g" pathLength="1" d="${ln(ws.map(w => w ? x.w[w] : 0))}" fill="none" style="stroke:var(--ghost);stroke-width:1.2"/>`);
      s += `<path class="ln b" pathLength="1" d="${ln(good)}" fill="none" style="stroke:var(--up);stroke-width:1.6;stroke-dasharray:5 5"/><path class="ln b" pathLength="1" d="${ln(bad)}" fill="none" style="stroke:var(--down);stroke-width:1.6;stroke-dasharray:5 5"/>`;
      s += `<path class="ln t" pathLength="1" d="${ln(med)}" fill="none" style="stroke:var(--typ);stroke-width:4;stroke-linecap:round"/>`;
      [[good, "var(--up)"], [bad, "var(--down)"], [med, "var(--typ)"]].forEach(([a, c]) => a.forEach((v, i) => { if (i) s += `<circle class="late" cx="${X(i)}" cy="${Y(v)}" r="3.5" style="fill:${c}"/>`; }));
      const lab = (y, t, c) => `<text class="late" x="${X(3) + 10}" y="${y + 4}" style="fill:${c}">${t}</text>`;
      s += lab(Y(good[3]), "a good case (1 in 20)", "var(--up)") + lab(Y(bad[3]), "a bad case (1 in 20)", "var(--down)") + lab(Math.min(Math.max(Y(med[3]), Y(good[3]) + 16), Y(bad[3]) - 16), "typical path", "var(--typ)");
      s += `<line x1="${X(si)}" x2="${X(si)}" y1="${pt}" y2="${H - pb}" style="stroke:var(--mute);stroke-dasharray:2 3"/>`;
      if (mv) { const pp = mv.map((v, i) => [i, v]).filter(p => p[1] != null); if (pp.length > 1) { s += `<path class="ln m" pathLength="1" d="${line(pp.map(([i, v]) => [X(i), Y(v)]))}" fill="none" style="stroke:var(--accent);stroke-width:3.5;stroke-linecap:round"/>`;
        const [li, lv] = pp[pp.length - 1]; s += `<g class="late">` + pp.map(([i, v]) => `<circle cx="${X(i)}" cy="${Y(v)}" r="${i === li ? 6 : 4}" style="fill:var(--accent);stroke:var(--surface);stroke-width:2"/>`).join("") + `<text class="s" x="${X(li) + 10}" y="${Y(lv) - 10}" style="fill:var(--accent)">${esc(name)} ${sgn(lv)}</text></g>`; } }
      s += `</svg>`;
      const mineV = mv ? mv[si] : null, small = IE.small(V, code);
      el.innerHTML = `<div class="top"><div><h2>${esc(opt.title || "How the market reacted to this news before")}</h2><p class="sub">${e.n.toLocaleString()} real past filings of the same kind, ${e.first.slice(0, 4)}–${e.last.slice(0, 4)}, after removing the whole market's move${small ? ` · <b style="color:var(--amber)">small sample: treat with care</b>` : ""}</p></div>
        <div class="seg" data-kw>${[1, 5, 20].map(w => `<button data-w="${w}" aria-pressed="${sel === w}">${WS[w]}</button>`).join("")}</div></div>
        <div style="margin-top:10px">${s}</div>
        <div class="mini" style="grid-template-columns:repeat(${mine ? 4 : 3},1fr)"><div><b class="num">±${e.absq[sel][50].toFixed(1)}%</b><span>typical move ${WL[sel]}</span></div><div><b class="num up">${sgn(e.q[sel][4])}</b><span>a good case (1 in 20)</span></div><div><b class="num down">${sgn(e.q[sel][0])}</b><span>a bad case (1 in 20)</span></div>${mine ? `<div><b class="num" style="color:var(--accent)">${mineV == null ? "not yet" : sgn(mineV)}</b><span>${esc(name)} ${mineV == null ? "(too early)" : WL[sel]}</span></div>` : ""}</div>
        <div class="legend"><span><i class="ln" style="border-color:var(--typ)"></i>typical path</span><span><i class="ln" style="border-color:var(--ghost);border-top-width:2px"></i>some of the past companies</span>${mine ? `<span><i class="ln" style="border-color:var(--accent)"></i>${esc(name)}</span>` : ""}<span>Grey lines: ${cs.length < e.n ? `${Math.min(14, cs.length)} of the ${e.n.toLocaleString()} past filings` : "some past filings"}. Measured at the next day, 1 week and 1 month.</span></div>`;
      el.querySelector("[data-kw]").onclick = ev => { ev.stopPropagation(); if (ev.target.dataset.w) { sel = +ev.target.dataset.w; animate = false; draw(); } };
      opt.onDraw && opt.onDraw();
    };
    draw();
  };

  /* dot strip: every past case as a dot */
  IE.dotStrip = function (V, code, w, mark, W = 640, H = 170) {
    const v = IE.cases(V, code).map(x => x.w[w]); if (!v.length) return "";
    const lim = Math.max(10, Math.ceil(IE.ev(V, code).absq[w][95] / 5) * 5), pad = 26, bw = lim / 14;
    const X = x => pad + (Math.max(-lim, Math.min(lim, x)) + lim) / (2 * lim) * (W - 2 * pad), cnt = {}; v.forEach(x => { const b = Math.round(Math.max(-lim, Math.min(lim, x)) / bw); cnt[b] = (cnt[b] || 0) + 1; });
    const base = H - 30, r = Math.min(5.5, (base - 24) / (Math.max(...Object.values(cnt)) * 2.2)), st = {}, t = IE.typical(V, code, w);
    let s = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Past cases">`;
    s += `<rect x="${X(-t)}" y="14" width="${X(t) - X(-t)}" height="${base - 14}" rx="8" style="fill:var(--band)"/><line x1="${X(0)}" x2="${X(0)}" y1="14" y2="${base}" style="stroke:var(--mute);stroke-dasharray:3 4"/>`;
    [...v].sort((a, b) => a - b).forEach(x => { const b = Math.round(Math.max(-lim, Math.min(lim, x)) / bw); st[b] = (st[b] || 0) + 1; s += `<circle cx="${X(b * bw)}" cy="${base - r - (st[b] - 1) * (2 * r + 1)}" r="${r}" style="fill:${x < 0 ? "var(--down)" : "var(--up)"};opacity:.8"/>`; });
    if (mark != null) { const mx = X(mark), anc = mx < W * .25 ? "start" : mx > W * .75 ? "end" : "middle"; s += `<line x1="${mx}" x2="${mx}" y1="6" y2="${base}" style="stroke:var(--ink);stroke-width:2.5"/><text class="s" x="${mx}" y="${H - 2}" text-anchor="${anc}">This filing ${sgn(mark)}${Math.abs(mark) > lim ? " (off the scale)" : ""}</text>`; }
    [-lim, 0, lim].forEach(t => s += `<text x="${X(t)}" y="${H - 16}" text-anchor="middle">${t > 0 ? "+" : t < 0 ? "−" : ""}${Math.abs(t)}%</text>`);
    return s + `</svg>`;
  };

  /* portfolio digest used by the briefing and the overview */
  IE.recent = co => co.recent == null ? null : co.all.find(f => f.id === co.recent) || null;
  IE.digest = function (V, port, now) {
    const cos = V.companies.filter(c => port.includes(c.tk)), withF = cos.filter(c => IE.recent(c)).map(c => ({c, f: IE.recent(c)}));
    const key = x => (x.f.streamAt ? Date.parse(x.f.streamAt) : 0) * 10 + Date.parse(x.f.accepted) / 1e6;
    const newest = [...withF].sort((a, b) => key(b) - key(a))[0] || null;
    const rest = withF.filter(x => x !== newest), moved = rest.filter(x => x.f.soFar != null).sort((a, b) => Math.abs(b.f.soFar) - Math.abs(a.f.soFar));
    const unusual = moved.filter(x => (IE.share(V, x.f.c, x.f.soFar, IE.cmpWindow(x.f)) ?? 0) >= 75);
    return {cos, withF, newest, moved, top: moved.slice(0, 3), quiet: moved.slice(3).concat(rest.filter(x => x.f.soFar == null)), unusual};
  };

  /* briefing stories */
  IE.briefing = function (el, V, opt = {}) {
    const now = opt.now || Date.now(), D = IE.digest(V, opt.port || V.portfolio, now), nf = D.newest;
    const S = [];
    const head = nf ? `<div class="q"><span><b>${nf.c.tk}</b> ${esc(V.events[nf.f.c].p)}</span>${nf.f.soFar == null ? `<span class="pill acc">${IE.isJust(nf.f, now) ? "Just in" : "New"}</span>` : chg(nf.f.soFar)}</div>` : "";
    S.push(`<div class="kick">Your portfolio · last ${V.recentDays} trading days · as of ${fmtD(V.asOf)}</div><h2 style="margin-top:22px;font-size:34px;line-height:1.1;letter-spacing:-.03em">${D.withF.length} of your ${D.cos.length} companies filed news.</h2>
      <p class="why" style="font-size:17px;margin-top:14px">${D.withF.length ? `${D.unusual.length ? `${D.unusual.length} moved more than most similar past cases.` : "None moved unusually much."}` : "A quiet month."}</p>
      <div class="qlist" style="margin-top:20px">${head}${D.top.map(x => `<div class="q"><span><b>${x.c.tk}</b> ${esc(V.events[x.f.c].p)}</span>${chg(x.f.soFar)}</div>`).join("")}</div>`);
    if (nf) { const f = nf.f, t = IE.typical(V, f.c);
      S.push(`<div class="kick">${IE.isJust(f, now) ? `<span class="pill acc"><span class="live"></span>Just in · ${IE.minsAgo(f.streamAt, now)} min ago</span>` : `Most recent · ${IE.agoText(f, now)}`}</div><div class="tk">${nf.c.tk}</div><div class="mute">${esc(nf.c.name)}</div><div class="ev">${esc(f.title)}</div>
        ${f.soFar == null ? (() => { const e = IE.ev(V, f.c); return `<div class="huge num">±${t.toFixed(1)}%</div><p class="why">No market reaction yet. This is how much filings like this usually moved a stock in a week, after removing the market's move.</p>
          <div class="mini" style="margin-top:12px"><div><b class="num">${(100 - e.down[5]).toFixed(0)}%</b><span>of past cases rose</span></div><div><b class="num up">${sgn(e.q[5][4])}</b><span>a good case (1 in 20)</span></div><div><b class="num down">${sgn(e.q[5][0])}</b><span>a bad case (1 in 20)</span></div></div>
          <p class="why mute" style="font-size:12.5px">Based on ${e.n.toLocaleString()} past filings of the same kind. A range, not a prediction.</p>`; })() : `<div class="huge ${cls(f.soFar)} num">${sgn(f.soFar)}</div><p class="why">so far, after removing the market's move. <b>${IE.bigger(V, f.c, f.soFar, IE.cmpWindow(f)).replace(/^b/, "B")}</b> similar past cases.</p>`}
        <p class="why mute" style="font-size:13px;margin-top:6px">Filed ${fmtD(f.day0)} · Form 8-K Item ${f.codes.join(", ")}</p>`); }
    D.top.forEach((x, i) => { const f = x.f, w = IE.cmpWindow(f);
      S.push(`<div class="kick">Biggest move ${i + 1} of ${D.top.length} · ${IE.agoText(f, now)}</div><div class="tk">${x.c.tk}</div><div class="mute">${esc(x.c.name)}</div><div class="ev">${esc(f.title)}</div>
        <div class="huge ${cls(f.soFar)} num">${sgn(f.soFar)}</div><p class="why">so far, after removing the market's move. <b>${IE.bigger(V, f.c, f.soFar, w).replace(/^b/, "B")}</b> similar past cases.</p><div style="margin-top:10px">${IE.dotStrip(V, f.c, w, f.soFar, 380, 130)}</div>`); });
    S.push(`<div class="kick">Everything else</div><h2 style="margin-top:22px;font-size:28px;line-height:1.15">${D.quiet.length ? `${D.quiet.length} more filing${D.quiet.length === 1 ? "" : "s"}.` : "That's everything."}</h2>
      <div class="qlist" style="margin-top:16px">${D.quiet.map(x => `<div class="q"><span><b>${x.c.tk}</b> ${esc(V.events[x.f.c].p)}</span>${x.f.soFar == null ? '<span class="mute">no reaction yet</span>' : chg(x.f.soFar)}</div>`).join("")}</div>
      <button class="btn pri" data-done style="margin-top:22px;position:relative;z-index:5;pointer-events:auto">Open my portfolio →</button>`);
    let k = 0, timer;
    const finish = () => { clearTimeout(timer); opt.done && opt.done(); };
    const show = n => { k = Math.max(0, n); if (k >= S.length) return finish(); clearTimeout(timer); const dur = k === S.length - 1 ? 60 : 7;
      el.innerHTML = `<div class="story" style="--dur:${dur}s"><div class="bars">${S.map((_, i) => `<span class="${i < k ? "done" : i === k ? "run" : ""}"><i></i></span>`).join("")}</div><button class="x" aria-label="Close briefing" data-x>✕</button>
        <div class="tap"><button aria-label="Previous" data-p></button><button aria-label="Next" data-n></button></div><div class="body">${S[k]}</div><div class="foot">Tap right for next · Esc to close</div></div>`;
      el.querySelector("[data-x]").onclick = finish; el.querySelector("[data-p]").onclick = () => show(k - 1); el.querySelector("[data-n]").onclick = () => show(k + 1);
      const b = el.querySelector("[data-done]"); if (b) b.onclick = finish;
      timer = setTimeout(() => show(k + 1), dur * 1000); opt.onDraw && opt.onDraw(); };
    const key = e => { if (!el.isConnected) return document.removeEventListener("keydown", key); if (e.key === "Escape") finish(); if (e.key === "ArrowRight") show(k + 1); if (e.key === "ArrowLeft") show(k - 1); };
    document.addEventListener("keydown", key); show(0);
    return {stop: () => { clearTimeout(timer); document.removeEventListener("keydown", key); }};
  };

  /* knowledge map (force layout) */
  IE.companyMap = function (el, V, co, opt = {}) {
    const N = [], L = [], add = (id, label, type, x = {}) => { if (!N.find(n => n.id === id)) N.push({id, label, type, ...x}); return id; };
    const me = add(co.tk, co.tk, "company");
    co.all.slice(0, 6).forEach(f => { const fid = add("f" + f.id, (f.id === co.recent ? "New · " : "") + MON[+f.day0.slice(5, 7) - 1] + " " + f.day0.slice(0, 4), "filing", {f}); L.push([me, fid]);
      const e = add("e" + f.c, V.events[f.c].p, "event", {code: f.c}); L.push([fid, e]); });
    Object.keys(Object.fromEntries(co.all.slice(0, 6).map(f => [f.c, 1]))).forEach(code => IE.recentCases(V, code).filter(x => x.tk !== co.tk).slice(0, 4).forEach((x, k) => { const pid = add("p" + code + k, x.tk + " '" + x.d.slice(2, 4), "precedent", {x, code}); L.push(["e" + code, pid]); }));
    V.companies.filter(o => o.sec === co.sec && o.tk !== co.tk).forEach(o => { add(o.tk, o.tk, "peer", {o}); L.push([me, o.tk]); });
    const W = el.clientWidth || 760, H = 420, R = {company: 16, filing: 8, event: 11, precedent: 5, peer: 10};
    const col = {company: "var(--accent)", filing: "var(--ink)", event: "var(--amber)", precedent: "var(--ghost)", peer: "var(--peer)"};
    N.forEach((n, i) => { const a = i * 2.4; n.x = W / 2 + Math.cos(a) * (60 + i * 9); n.y = H / 2 + Math.sin(a) * (60 + i * 7); n.vx = 0; n.vy = 0; });
    const id = Object.fromEntries(N.map(n => [n.id, n])), E = L.map(([a, b]) => [id[a], id[b]]), nb = {};
    E.forEach(([a, b]) => { (nb[a.id] = nb[a.id] || new Set).add(b.id); (nb[b.id] = nb[b.id] || new Set).add(a.id); });
    let drag = null;
    const tick = () => { for (const a of N) { for (const b of N) { if (a === b) continue; const dx = a.x - b.x, dy = a.y - b.y, d = Math.max(1, Math.hypot(dx, dy)), f = 3200 / (d * d); a.vx += dx / d * f; a.vy += dy / d * f; } a.vx += (W / 2 - a.x) * .004; a.vy += (H / 2 - a.y) * .004; }
      for (const [a, b] of E) { const dx = b.x - a.x, dy = b.y - a.y, d = Math.max(1, Math.hypot(dx, dy)), k = (d - 85) * .02; a.vx += dx / d * k; a.vy += dy / d * k; b.vx -= dx / d * k; b.vy -= dy / d * k; }
      for (const n of N) { if (n === drag) continue; n.vx *= .82; n.vy *= .82; n.x = Math.max(20, Math.min(W - 20, n.x + n.vx)); n.y = Math.max(20, Math.min(H - 20, n.y + n.vy)); } };
    for (let i = 0; i < 260; i++) tick();
    el.innerHTML = `<div class="graphwrap"><svg viewBox="0 0 ${W} ${H}">${E.map(() => `<line class="glink" style="stroke:var(--line);stroke-width:1.4"/>`).join("")}
      ${N.map(n => `<g class="gnode" data-id="${n.id}" tabindex="0"><circle r="${R[n.type]}" style="fill:${col[n.type]}"/><text dy="${n.type === "company" ? -R[n.type] - 7 : R[n.type] + 13}" text-anchor="middle" style="${n.type === "company" ? "font-weight:700;font-size:13px;fill:var(--ink)" : ""}">${esc(n.label)}</text></g>`).join("")}</svg>
      <div class="ginfo" data-info>Drag the dots. Hover to see links. Click one for details.</div></div>
      <div class="glegend"><span><i style="background:var(--accent)"></i>This company</span><span><i style="background:var(--ink)"></i>Its latest filings</span><span><i style="background:var(--amber)"></i>Kinds of event</span><span><i style="background:var(--ghost)"></i>Real past cases elsewhere</span><span><i style="background:var(--peer)"></i>Same-sector companies</span></div>`;
    const svg = el.querySelector("svg"), gs = [...svg.querySelectorAll(".gnode")], ls = [...svg.querySelectorAll(".glink")], info = el.querySelector("[data-info]");
    const draw = () => { gs.forEach((g, i) => g.setAttribute("transform", `translate(${N[i].x},${N[i].y})`)); ls.forEach((l, i) => { l.setAttribute("x1", E[i][0].x); l.setAttribute("y1", E[i][0].y); l.setAttribute("x2", E[i][1].x); l.setAttribute("y2", E[i][1].y); }); };
    draw(); let run = 0; const loop = () => { tick(); draw(); if (--run > 0) requestAnimationFrame(loop); };
    const pt = e => { const r = svg.getBoundingClientRect(); return [(e.clientX - r.left) * W / r.width, (e.clientY - r.top) * H / r.height]; };
    const hl = h => { gs.forEach(g => g.style.opacity = !h || g.dataset.id === h || nb[h]?.has(g.dataset.id) ? 1 : .18); ls.forEach((l, i) => l.style.opacity = !h || E[i][0].id === h || E[i][1].id === h ? 1 : .12); };
    const link = (t, h) => `<a data-go="${h}">${t}</a>`;
    gs.forEach((g, i) => { const n = N[i];
      g.onpointerenter = () => hl(n.id); g.onpointerleave = () => !drag && hl(null); g.onfocus = () => hl(n.id); g.onblur = () => hl(null);
      g.onpointerdown = e => { drag = n; g.setPointerCapture(e.pointerId); run = Infinity; requestAnimationFrame(loop); };
      g.onpointermove = e => { if (drag !== n) return; [n.x, n.y] = pt(e); };
      g.onpointerup = () => { drag = null; run = 90; };
      g.onclick = () => {
        if (n.type === "company") info.innerHTML = `<b>${esc(co.name)}</b><div class="mute">${esc(co.sec)} · ${co.all.length} filings in our data</div>`;
        else if (n.type === "peer") info.innerHTML = `<b>${esc(n.o.name)}</b><div class="mute">Same sector</div><div style="margin-top:6px">${link("Open company →", "company/" + n.o.tk)}</div>`;
        else if (n.type === "event") info.innerHTML = `<b>${esc(V.events[n.code].p)}</b><div class="mute">Item ${n.code}</div><div style="margin-top:6px">Typical move in a week ±${IE.typical(V, n.code).toFixed(1)}%. ${link("See past cases →", "event/" + n.code)}</div>`;
        else if (n.type === "precedent") info.innerHTML = `<b>${esc(n.x.tk)}, ${fmtD(n.x.d)}</b><div class="mute">A real past filing of the same kind</div><div style="margin-top:6px">One week later: <span class="${cls(n.x.w[5])}">${sgn(n.x.w[5])}</span></div>`;
        else info.innerHTML = `<b>${esc(n.f.title)}</b><div class="mute">${fmtD(n.f.day0)}</div><div style="margin-top:6px">${link("Open filing →", `company/${co.tk}/f/${n.f.id}`)}</div>`;
        info.querySelectorAll("[data-go]").forEach(a => a.onclick = () => opt.go && opt.go(a.dataset.go));
      };
      g.onkeydown = e => { if (e.key === "Enter") g.onclick(); };
    });
    opt.onDraw && opt.onDraw();
  };

  window.IE = IE;
})();
