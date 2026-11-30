/* Offline HTML shell. Same data (window.V) and same charts (charts.js) as the Streamlit app.
   No server, no internet. The newest filing is held back and "arrives" as a live alert, like the Kafka replay. */
(function () {
  const V = window.V, U = IE.u, {esc, sgn, chg, fmtD, cls} = U, $ = id => document.getElementById(id);
  const ICON = n => `<span class="ico">${(window.ICONS || {})[n] || ""}</span>`;
  const COS = Object.fromEntries(V.companies.map(c => [c.tk, c]));
  const S = {port: [...V.portfolio], sort: "recent", pq: "", ps: "", fl: "", rg: "1Y"};
  const P = code => V.events[code].p;
  const latest = IE.recent;
  const lc = s => s.charAt(0).toLowerCase() + s.slice(1);

  /* planned arrivals (from data.py): the first is already in, three arrive after the briefing, the last waits for the button */
  const held = [];
  (V.arrivals || []).forEach(({tk, id}) => { const c = COS[tk]; const f = c && c.all.find(x => x.id === id); if (f) held.push({c, f}); });
  const reRecent = c => { const r = c.all.find(f => f.elapsed < V.recentDays); c.recent = r ? r.id : null; };
  held.forEach(({c, f}) => { c.all = c.all.filter(x => x !== f); reRecent(c); });
  let released = 0;
  function arrive(silent) {
    const h = held[released]; if (!h) return; released++;
    const {c, f} = h; f.streamAt = new Date(Date.now() - (silent ? 120e3 : 0)).toISOString();
    c.all.push(f); c.all.sort((x, y) => x.id - y.id); reRecent(c);
    if (!silent) {
      flash = c.tk; sidebar(); if (route().startsWith("overview") || route().startsWith("company/" + c.tk)) render();
      const t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status");
      t.innerHTML = `<div class="t1"><span class="live"></span>New 8-K filing · just now · via the stream</div><div class="t2"><b>${esc(c.name)}</b> · ${esc(f.title)}</div><div class="mute" style="font-size:13px;margin-top:2px">Filings like this usually move a stock about ±${IE.typical(V, f.c).toFixed(1)}% in a week.</div><div class="t3"><button class="btn pri" data-open style="padding:6px 14px;font-size:13px">Open</button><button class="btn" data-x style="padding:6px 14px;font-size:13px">Dismiss</button></div>`;
      const olds = [...document.querySelectorAll(".toast:not(.out)")]; olds.slice(0, -1).forEach(o => o.remove());
      if (olds.length) olds[olds.length - 1].style.top = (24 + 205) + "px";
      document.body.appendChild(t);
      const close = () => { t.classList.add("out"); setTimeout(() => t.remove(), 200); };
      t.querySelector("[data-x]").onclick = close; t.querySelector("[data-open]").onclick = () => { close(); go("company/" + c.tk); };
      setTimeout(close, 14000);
    }
    const b = $("simbtn"); if (b && released >= held.length) { b.disabled = true; b.textContent = "All new filings have arrived"; b.style.opacity = .55; }
  }
  if (held.length) arrive(true);
  let autoStarted = false;
  function startAuto() { if (autoStarted) return; autoStarted = true; [8, 20, 32].forEach(sec => setTimeout(() => { if (released < Math.min(4, held.length)) arrive(); }, sec * 1000)); }

  /* helpers */
  const ago = f => IE.agoText(f);
  const short = f => IE.isJust(f) ? "now" : f.elapsed === 0 ? "today" : f.elapsed + "d";
  const bigger = f => IE.bigger(V, f.c, f.soFar, IE.cmpWindow(f));
  const go = r => { location.hash = "#/" + r; };
  const route = () => (location.hash || "#/overview").slice(2);
  const digest = () => IE.digest(V, S.port);
  let flash = null;
  const spark = (c, n = 21) => { const v = c.P.slice(-(n + 1)).filter(x => x != null); if (v.length < 2) return ""; const lo = Math.min(...v), hi = Math.max(...v), W = 96, H = 32;
    return `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" aria-hidden="true"><path d="M${v.map((x, i) => (i / (v.length - 1) * W).toFixed(1) + " " + (3 + (1 - (x - lo) / ((hi - lo) || 1)) * (H - 6)).toFixed(1)).join("L")}" fill="none" style="stroke:${v[v.length - 1] >= v[0] ? "var(--up)" : "var(--down)"};stroke-width:1.6"/></svg>`; };
  const m1 = c => { const p = c.P.slice(-22).filter(x => x != null); return p.length > 1 ? (p[p.length - 1] / p[0] - 1) * 100 : null; };
  const recentKey = c => { const f = c.all[0]; return f ? (f.streamAt ? 1e15 : 0) + Date.parse(f.accepted) : 0; };
  const SORTS = {recent: (a, b) => recentKey(b) - recentKey(a), move: (a, b) => { const va = latest(a)?.soFar, vb = latest(b)?.soFar; return (vb == null ? -1 : Math.abs(vb)) - (va == null ? -1 : Math.abs(va)); }, az: (a, b) => a.name.localeCompare(b.name)};

  /* sidebar with FLIP slide when the sort changes */
  function sidebar() {
    const r = route(), list = S.port.map(t => COS[t]).sort(SORTS[S.sort]), el = $("colist");
    const before = {}; el.querySelectorAll(".co").forEach(b => before[b.dataset.tk] = b.getBoundingClientRect().top);
    $("cocount").textContent = list.length;
    document.querySelectorAll("#sortseg button").forEach(b => b.setAttribute("aria-pressed", b.dataset.sort === S.sort));
    el.innerHTML = list.map(c => { const f = latest(c), l0 = c.all[0], j = IE.isJust(f);
      return `<button class="co${flash === c.tk ? " flash" : ""}" data-tk="${c.tk}" data-go="company/${c.tk}" aria-current="${r === "company/" + c.tk || r.startsWith("company/" + c.tk + "/")}"><div class="av">${c.tk}${j ? '<span class="live"></span>' : ""}</div><div style="min-width:0"><div class="n">${esc(c.name)}</div>
        <div class="s">${f ? (j ? `<span style="color:var(--accent)">Just in</span> · ` : "") + esc(P(f.c)) : l0 ? `Quiet · last filing ${l0.elapsed}d ago` : "No filings"}</div></div><div class="c">${f ? (f.soFar == null ? '<span class="mute">new</span>' : chg(f.soFar)) + `<div>${short(f)}</div>` : ""}</div></button>`; }).join("");
    flash = null;
    el.querySelectorAll(".co").forEach(b => { const t = before[b.dataset.tk]; if (t == null) return; const d = t - b.getBoundingClientRect().top; if (!d) return;
      b.animate([{transform: `translateY(${d}px)`}, {transform: "none"}], {duration: 260, easing: "cubic-bezier(.65,0,.35,1)"}); });
    document.querySelectorAll("#nav [data-r]").forEach(b => b.setAttribute("aria-current", r.split("/")[0] === b.dataset.r || (b.dataset.r === "events" && r.startsWith("event/")) ? "page" : "false"));
  }

  /* pages */
  const pages = {
    overview() {
      const D = digest(), n = D.withF.length, u = D.unusual[0], nf = D.newest;
      const lead = u ? `<b>${esc(u.c.name)}</b> moved <b class="${cls(u.f.soFar)}">${sgn(u.f.soFar)}</b> against the market after its ${lc(P(u.f.c))}, ${bigger(u.f)} similar past cases.`
        : nf ? `Newest: <b>${esc(nf.c.name)}</b>, ${esc(lc(nf.f.title))} (${ago(nf.f)}). The rest moved within their usual range.` : `None of your companies filed an 8-K in the last ${V.recentDays} trading days.`;
      const reacted = D.withF.filter(x => x.f.soFar != null), avg = reacted.length ? reacted.reduce((a, x) => a + x.f.soFar, 0) / reacted.length : null;
      const rows = reacted.sort((a, b) => a.f.soFar - b.f.soFar), lim = Math.max(5, ...rows.map(x => Math.abs(x.f.soFar)));
      const order = (nf ? [nf] : []).concat(D.moved.filter(x => !nf || x.c !== nf.c));
      return `<div class="kicker">Your portfolio · last ${V.recentDays} trading days · as of ${fmtD(V.asOf)}</div><h1>${n ? `${n} of your ${D.cos.length} companies filed news` : "A quiet month for your companies"}</h1>
        <p class="verdict">${lead}</p><div style="display:flex;gap:10px;margin-top:14px"><button class="btn pri" data-act="briefing">${ICON("sun-horizon")}Play briefing</button><button class="btn" data-go="portfolio">${ICON("list-bullets")}Open portfolio</button></div>
        <div class="grid g3 sec">${[[n, "companies with a new 8-K filing"], [D.unusual.length, "moved more than 3 in 4 similar past cases"], [avg == null ? "—" : chg(avg), "average move since those filings, equal-weighted"]].map(([v, k]) => `<div class="card stat"><div class="v num">${v}</div><div class="k">${k}</div></div>`).join("")}</div>
        <div class="grid g2 sec"><div class="card ie"><h2>Since each latest filing, against the market</h2>${rows.length ? `<div class="hbars">${rows.map(x => { const v = x.f.soFar, w = Math.abs(v) / lim * 50; return `<div class="hb" data-go="company/${x.c.tk}"><b>${x.c.tk}</b><span>${esc(P(x.f.c))}</span><div class="track"><i class="${v >= 0 ? "up" : "down"}" style="${v >= 0 ? "left" : "right"}:50%;width:${w.toFixed(1)}%"></i></div>${chg(v)}</div>`; }).join("")}</div>` : `<p class="sub">No reactions yet.</p>`}<p class="sub" style="font-size:12.5px;margin-top:12px">The company's own move after removing the whole market's move (SPY).</p></div>
          <div class="card ie"><h2>Needs your attention</h2><div class="rows" style="margin-top:6px">${order.slice(0, 5).map(x => `<div class="r" data-go="company/${x.c.tk}"><div class="av">${x.c.tk}${IE.isJust(x.f) ? '<span class="live"></span>' : ""}</div><div><div class="l1">${esc(x.c.name)}</div><div class="l2">${esc(x.f.title)}</div><div class="l3">${ago(x.f)} · ${x.f.soFar == null ? `usually ±${IE.typical(V, x.f.c).toFixed(1)}% in a week` : bigger(x.f) + " similar cases"}</div></div><div class="big">${x.f.soFar == null ? '<span class="mute">new</span>' : chg(x.f.soFar)}</div></div>`).join("") || '<p class="sub">Nothing new.</p>'}</div></div></div>
        <p class="sub" style="font-size:12.5px;margin-top:12px">Portfolio figures are equal-weighted: the app doesn't know how much of each stock you hold.</p>`;
    },
    portfolio() {
      const secs = [...new Set(V.companies.map(c => c.sec))].sort();
      return `<h1>Portfolio</h1><p class="sub">Search by name or ticker, filter by sector, add or remove companies.</p>
        <div class="sec"><input class="search" id="psearch" placeholder="Search companies or tickers, e.g. Nvidia or NVDA" value="${esc(S.pq)}"></div>
        <div id="addback"></div>
        <div class="chips" id="pchips"><button class="chip" data-s="" aria-pressed="${!S.ps}">All sectors</button>${secs.map(s => `<button class="chip" data-s="${esc(s)}" aria-pressed="${S.ps === s}">${esc(s)}</button>`).join("")}</div>
        <div class="card ie" style="padding:6px 18px"><div id="prows"></div></div><p class="sub" style="font-size:12.5px;margin-top:10px">Prices: Yahoo Finance daily closes up to ${fmtD(V.asOf)}. Sparkline: past month.</p>`;
    },
    company(tk, sub, id) {
      const c = COS[tk]; if (!c) return pages.overview(); if (sub === "f") return filing(c, +id);
      const f = latest(c), l0 = c.all[0], inP = S.port.includes(tk);
      const verdict = !f ? (l0 ? `No new 8-K in the last month. The latest was <b>${esc(lc(l0.title))}</b> on ${fmtD(l0.day0)}.` : "No 8-K filings in our data.")
        : f.soFar == null ? `<b>${esc(c.name)}</b> filed ${esc(lc(f.title))} ${ago(f)}. The market reacts from the next session; filings like this usually move a stock about <b>±${IE.typical(V, f.c).toFixed(1)}%</b> in a week.`
        : `Since its ${lc(P(f.c))} ${ago(f)}, <b>${tk}</b> moved <b class="${cls(f.soFar)}">${sgn(f.soFar)}</b> against the market. That is <b>${bigger(f)}</b> similar past cases.`;
      const code = f ? f.c : l0 ? l0.c : "2.02", other = IE.recentCases(V, code).filter(x => x.tk !== tk).slice(0, 8);
      return `<div style="display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap"><div style="display:flex;gap:14px;align-items:center"><div class="av" style="width:48px;height:48px;font-size:12px">${tk}</div><div><h1 style="font-size:30px">${esc(c.name)}</h1><p class="sub">${tk} · ${esc(c.sec)}</p></div></div>
          <button class="btn ${inP ? "" : "pri"}" data-toggle="${tk}">${inP ? ICON("check") + "In portfolio · Remove" : ICON("plus") + "Add to portfolio"}</button></div>
        ${c.warn ? `<div class="warn">${esc(c.warn)}</div>` : ""}<p class="verdict">${verdict}</p>
        ${f ? `<p class="sub">Newest filing: ${esc(f.title)} · filed ${fmtD(f.day0)} · <a href="${IE.edgar(c, f)}" target="_blank" rel="noopener">read it on SEC EDGAR ↗</a></p>` : ""}
        <div class="card ie sec" id="pc"></div>${f ? `<div class="card ie sec" id="rc"></div>` : ""}
        <div class="grid g2 sec"><div class="card ie"><h2>All filings · ${c.all.length}</h2><div class="chips" id="flchips"></div><div class="scroll" id="flist"></div><p class="sub" style="font-size:12.5px">Moves after removing the market's move. Click a row to open the filing.</p></div>
          <div class="card ie"><h2>Past cases at other companies: ${esc(lc(P(code)))}</h2>${caseTable(other)}<button class="btn" style="margin-top:12px" data-go="event/${code}">See every past case ${ICON("arrow-right")}</button></div></div>
        <div class="card ie sec"><h2>How this company connects</h2><p class="sub">Its latest filings, the kinds of news they report, real past cases at other companies, and companies in the same sector.</p><div id="graph" style="margin-top:10px"></div></div>`;
    },
    events() {
      const alias = {"5.02": "ceo cfo executive director fired resign", "2.02": "earnings results revenue profit", "1.01": "deal contract agreement merger", "1.05": "cyber hack breach", "4.02": "restatement accounting", "2.05": "layoffs job cuts", "1.03": "chapter 11"};
      const row = ([k, e]) => `<div class="r" data-go="event/${k}" data-txt="${esc((e.p + " " + e.o + " " + k + " " + (alias[k] || "")).toLowerCase())}"><div class="av" style="font-size:10.5px">${k}</div><div><div class="l1">${esc(e.p)}</div><div class="l3">${esc(e.o)} · ${e.n.toLocaleString()} past filings</div></div><div class="big num">±${IE.typical(V, k).toFixed(1)}%<div class="l3" style="font-weight:400">usual move in a week</div></div></div>`;
      const by = f => Object.entries(V.events).filter(([, e]) => f(e)).sort((a, b) => IE.typical(V, b[0]) - IE.typical(V, a[0]));
      const real = by(e => e.real), small = by(e => e.n > 0 && !e.real), none = Object.entries(V.events).filter(([, e]) => !e.n);
      return `<h1>What usually happens after each kind of news</h1><p class="sub">Every 8-K is tagged with the kind of news it reports. Measured on ${V.filingsTotal.toLocaleString()} real filings from ${V.universe} companies, after removing the whole market's move.</p>
        <div class="sec"><input class="search" id="esearch" placeholder="Search, e.g. CEO, results, deal, cyberattack, bankruptcy"></div>
        <div class="card ie sec"><h2>Measured with many real past filings</h2><div class="rows" id="erows" style="margin-top:6px">${real.map(row).join("")}</div></div>
        ${small.length ? `<div class="card ie sec"><h2>Small samples (fewer than ${V.minCases} past filings): treat with care</h2><div class="rows erows2" style="margin-top:6px">${small.map(row).join("")}</div></div>` : ""}
        ${none.length ? `<div class="card ie sec"><h2>No finished past cases in our data yet</h2><div style="margin-top:10px">${none.map(([k, e]) => `<span class="pill" style="margin:3px">${k} · ${esc(e.p)}</span>`).join("")}</div></div>` : ""}`;
    },
    event(code) {
      const e = V.events[code]; if (!e) return pages.events();
      if (!e.n) return `<button class="crumb" data-go="events">${ICON("arrow-left")}Event types</button><h1>What usually happens after: ${esc(e.p.toLowerCase())}</h1><p class="verdict">There are no finished past cases of this kind in our data before this date.</p>`;
      const down = Math.round(e.down[5]), hits = S.port.map(t => COS[t]).filter(c => c.all.some(f => f.codes.includes(code)));
      return `<button class="crumb" data-go="events">${ICON("arrow-left")}Event types</button><div class="kicker">Form 8-K · Item ${code} · ${esc(e.o)}</div><h1>What usually happens after: ${esc(e.p.toLowerCase())}</h1>
        <p class="verdict">Across <b>${e.n.toLocaleString()} real filings</b> (${e.first.slice(0, 4)}–${e.last.slice(0, 4)}), the stock usually moved about <b>±${IE.typical(V, code).toFixed(1)}%</b> in a week against the market. It fell in ${down}% of cases and rose in ${100 - down}%.${e.real ? "" : ` <span class="pill" style="background:var(--amber-soft);color:var(--amber)">small sample</span>`}</p>
        <div class="card ie sec" id="rc"></div><div class="card ie sec" id="dots"></div>
        <div class="grid g2 sec"><div class="card ie"><h2>Most recent examples</h2>${caseTable(IE.recentCases(V, code).slice(0, 10))}</div><div class="card ie"><h2>In your portfolio</h2><div class="rows">${hits.map(c => `<div class="r" data-go="company/${c.tk}"><div class="av">${c.tk}</div><div><div class="l1">${esc(c.name)}</div><div class="l3">last filed ${fmtD(c.all.find(f => f.codes.includes(code)).day0)}</div></div><div></div></div>`).join("") || '<p class="sub">None of your companies has filed this kind of news.</p>'}</div></div></div>`;
    },
  };
  function caseTable(rows) {
    if (!rows.length) return `<p class="sub">No finished past cases at other companies before this date.</p>`;
    return `<table class="t num"><tr class="h"><td>Company</td><td>Date</td><td class="v">Next day</td><td class="v">1 week</td><td class="v">1 month</td></tr>${rows.map(x => `<tr><td><b>${x.tk}</b></td><td>${fmtD(x.d)}</td>${[1, 5, 20].map(w => `<td class="v">${chg(x.w[w])}</td>`).join("")}</tr>`).join("")}</table>`;
  }
  function filing(c, id) {
    const f = c.all.find(x => x.id === id); if (!f) return pages.company(c.tk);
    const i = c.all.indexOf(f), newer = c.all[i - 1], older = c.all[i + 1], ref = f.w[5] != null ? f.w[5] : f.w[1], win = f.w[5] != null ? 5 : 1;
    const v = ref == null ? `Too early to tell. Filings like this usually move a stock about <b>±${IE.typical(V, f.c).toFixed(1)}%</b> in a week.` : `${win === 5 ? "One week" : "One day"} later the stock was <b class="${cls(ref)}">${sgn(ref)}</b> against the market: <b>${IE.bigger(V, f.c, ref, win)}</b> similar past cases.`;
    return `<button class="crumb" data-go="company/${c.tk}">${ICON("arrow-left")}${esc(c.name)}</button><div class="kicker">Form 8-K · Item ${f.codes.join(", ")} · filed ${fmtD(f.day0)}${IE.isJust(f) ? ` · <span style="color:var(--accent)">just in</span>` : ""}</div>
      <h1>${esc(f.title)}</h1><p class="sub">${esc(c.name)} · ${esc(f.codes.map(k => V.events[k].o).join(" · "))} · <a href="${IE.edgar(c, f)}" target="_blank" rel="noopener">read the filing on SEC EDGAR ↗</a></p><p class="verdict">${v}</p>
      <div class="grid g3 sec">${[[1, "by the next day"], [5, "after 1 week"], [20, "after 1 month"]].map(([k, l]) => `<div class="card stat"><div class="v num">${f.w[k] == null ? '<span class="mute">not yet</span>' : chg(f.w[k])}</div><div class="k">${l}, vs market</div></div>`).join("")}</div>
      <div class="card ie sec"><h2>Share price around this filing</h2><div id="pcf" style="margin-top:8px"></div></div><div class="card ie sec" id="rc"></div>
      <div style="display:flex;justify-content:space-between;gap:12px;margin-top:20px">${older ? `<button class="btn" data-go="company/${c.tk}/f/${older.id}">${ICON("arrow-left")}Earlier: ${esc(older.title)}</button>` : "<span></span>"}${newer ? `<button class="btn" data-go="company/${c.tk}/f/${newer.id}">Later: ${esc(newer.title)}${ICON("arrow-right")}</button>` : ""}</div>`;
  }
  function filingList(c) {
    const kinds = [...new Set(c.all.map(f => f.c))];
    const draw = () => { const rows = c.all.filter(f => !S.fl || f.c === S.fl);
      $("flchips").innerHTML = `<button class="chip" data-fl="" aria-pressed="${!S.fl}">All</button>` + kinds.map(k => `<button class="chip" data-fl="${k}" aria-pressed="${S.fl === k}">${esc(P(k))}</button>`).join("");
      $("flist").innerHTML = `<table class="t num"><tr class="h"><td>Date</td><td>Filing</td><td class="v">Next day</td><td class="v">1 week</td></tr>${rows.map(f => `<tr class="go" data-go="company/${c.tk}/f/${f.id}"><td>${IE.isJust(f) ? "Just in" : fmtD(f.day0)}</td><td>${f.id === c.recent ? '<span class="live" style="margin-right:6px"></span>' : ""}${esc(f.title)}</td><td class="v">${chg(f.w[1])}</td><td class="v">${chg(f.w[5])}</td></tr>`).join("")}</table>`;
      $("flchips").onclick = e => { if (e.target.dataset.fl != null) { S.fl = e.target.dataset.fl; draw(); } }; };
    draw();
  }
  function addback() {
    const others = V.companies.filter(c => !S.port.includes(c.tk)), el = $("addback"); if (!el) return;
    el.innerHTML = others.length ? `<div class="chips" style="align-items:center"><span class="mute" style="font-size:13px;margin-right:4px">Not in your portfolio:</span>${others.map(c => `<button class="chip addchip" data-toggle="${c.tk}" title="Add ${esc(c.name)} to your portfolio">${ICON("plus")}${c.tk} · ${esc(c.name)}</button>`).join("")}</div>` : "";
  }
  function prows() {
    addback();
    const qv = S.pq.toLowerCase(), list = V.companies.filter(c => (qv ? (c.name + " " + c.tk).toLowerCase().includes(qv) : S.port.includes(c.tk)) && (!S.ps || c.sec === S.ps)).sort(SORTS.recent);
    $("prows").innerHTML = list.map(c => { const f = latest(c), l0 = c.all[0], mm = m1(c), inP = S.port.includes(c.tk);
      return `<div class="pr" data-go="company/${c.tk}"><div class="av">${c.tk}${IE.isJust(f) ? '<span class="live"></span>' : ""}</div><div style="min-width:0"><div class="l1" style="font-weight:600">${esc(c.name)} <span class="mute" style="font-weight:400;font-size:13px">${c.tk} · ${esc(c.sec)}</span>${c.warn ? ' <span class="pill" style="background:var(--amber-soft);color:var(--amber)">ticker match unverified</span>' : ""}</div>
        <div style="font-size:14px;color:var(--body)">${f ? `${esc(P(f.c))} · ${f.soFar == null ? '<span class="mute">no reaction yet</span>' : chg(f.soFar) + ' <span class="mute">since filing</span>'}` : `<span class="mute">No new filings · last: ${l0 ? esc(lc(l0.title)) : "none"}</span>`}</div>
        <div style="font-size:12.5px;color:var(--mute)">${f ? (IE.isJust(f) ? `<span style="color:var(--accent)">Just in · ${ago(f)}</span>` : ago(f)) : l0 ? `${l0.elapsed} trading days ago` : ""}</div></div>
        <div class="spk">${spark(c)}</div><div class="px num">$${c.P[c.P.length - 1].toFixed(2)}<small class="${(mm || 0) >= 0 ? "up" : "down"}">${mm == null ? "" : sgn(mm)} 1M</small></div><div class="tg"><button class="btn${inP ? "" : " pri"}" data-toggle="${c.tk}" style="padding:5px 12px;font-size:13px">${inP ? "Remove" : "+ Add"}</button></div></div>`; }).join("") || `<p class="sub" style="padding:14px 0">No companies match. Try a ticker, e.g. ADM.</p>`;
  }

  /* render + wire */
  function render() {
    const r = route(), [p, a, b, c] = r.split("/");
    $("main").innerHTML = `<div class="page ie">${(pages[p] || pages.overview)(a, b, c)}</div>`; $("main").scrollTop = 0; sidebar();
    if (p === "company" && COS[a]) { const co = COS[a];
      if (b === "f") { const f = co.all.find(x => x.id === +c); if (f) { IE.priceChart($("pcf"), V, co, {win: [Math.max(0, f.t - 15), f.t + 30], hl: f.id, go}); IE.reactChart($("rc"), V, f.c, f.w, `${co.tk} ${f.day0.slice(0, 4)}`); } }
      else { IE.priceChart($("pc"), V, co, {range: S.rg, go, onRange: r => S.rg = r}); const f = latest(co); if (f) IE.reactChart($("rc"), V, f.c, f.w[1] == null ? null : f.w, co.tk); filingList(co); IE.companyMap($("graph"), V, co, {go}); } }
    if (p === "portfolio") { prows(); $("psearch").oninput = e => { S.pq = e.target.value; prows(); }; $("pchips").onclick = e => { if (e.target.dataset.s != null) { S.ps = e.target.dataset.s; render(); } }; }
    if (p === "events") $("esearch").oninput = e => document.querySelectorAll("#erows .r, .erows2 .r").forEach(x => x.style.display = x.dataset.txt.includes(e.target.value.toLowerCase()) ? "" : "none");
    if (p === "event" && V.events[a] && V.events[a].n) { IE.reactChart($("rc"), V, a, null, "");
      let w = 5; const d = () => { $("dots").innerHTML = `<div class="top"><div><h2>Every past case</h2><p class="sub">Each dot is one real past filing's move ${U.WL[w]}, after removing the market's move (${Math.min(300, V.events[a].n)} spread over the years, out of ${V.events[a].n.toLocaleString()}). The shaded band holds the middle half.</p></div><div class="seg" id="dseg">${[1, 5, 20].map(x => `<button data-x="${x}" aria-pressed="${w === x}">${U.WS[x]}</button>`).join("")}</div></div>` + IE.dotStrip(V, a, w); $("dseg").onclick = e => { if (e.target.dataset.x) { w = +e.target.dataset.x; d(); } }; }; d(); }
  }
  function toggle(tk, btn) {
    S.port = S.port.includes(tk) ? S.port.filter(t => t !== tk) : [...S.port, tk];
    render(); const nb = document.querySelector(`[data-toggle="${tk}"]`); if (nb) nb.classList.add("confirm");
  }
  addEventListener("hashchange", render);
  $("sortseg").onclick = e => { if (e.target.dataset.sort) { S.sort = e.target.dataset.sort; sidebar(); } };
  document.addEventListener("click", e => {
    const t = e.target.closest("[data-toggle]"); if (t) { e.stopPropagation(); toggle(t.dataset.toggle, t); return; }
    const g = e.target.closest("[data-go]"); if (g) { go(g.dataset.go); return; }
    const r = e.target.closest("[data-r]"); if (r) { go(r.dataset.r); return; }
    const a = e.target.closest("[data-act]"); if (a) a.dataset.act === "search" ? palette() : briefing();
  });

  /* search palette */
  function palette() {
    if ($("pal")) return; const d = document.createElement("div"); d.className = "pal"; d.id = "pal";
    d.innerHTML = `<div class="box ie"><input id="palq" placeholder="Search a company, ticker or kind of news" aria-label="Search"><div class="res" id="palr"></div></div>`; document.body.appendChild(d);
    let sel = 0, items = []; const close = () => { d.classList.add("out"); setTimeout(() => d.remove(), 120); }; d.onclick = e => e.target === d && close();
    const draw = () => { const v = $("palq").value.toLowerCase().trim();
      const cs = V.companies.filter(c => !v || (c.name + " " + c.tk + " " + c.sec).toLowerCase().includes(v)).slice(0, 6);
      const es = Object.entries(V.events).filter(([k, e]) => !v || (e.p + " " + e.o + " " + k).toLowerCase().includes(v) || (/ceo|cfo|fired|resign/.test(v) && k === "5.02")).slice(0, 5);
      items = [...cs.map(c => "company/" + c.tk), ...es.map(([k]) => "event/" + k)]; sel = Math.min(sel, Math.max(0, items.length - 1));
      $("palr").innerHTML = (cs.length ? `<div class="grp">Companies</div>` + cs.map((c, i) => `<button class="it" data-go="company/${c.tk}" aria-selected="${i === sel}"><div class="av">${c.tk}</div><div><div>${esc(c.name)}</div><div class="mute" style="font-size:12.5px">${esc(c.sec)}${S.port.includes(c.tk) ? " · in portfolio" : ""}</div></div></button>`).join("") : "") +
        (es.length ? `<div class="grp">Kinds of news</div>` + es.map(([k, e], i) => `<button class="it" data-go="event/${k}" aria-selected="${i + cs.length === sel}"><div class="av" style="font-size:10px">${k}</div><div><div>${esc(e.p)}</div><div class="mute" style="font-size:12.5px">${e.real ? `usually ±${IE.typical(V, k).toFixed(1)}% in a week` : "not measured yet"}</div></div></button>`).join("") : "") || `<p class="sub" style="padding:14px">Nothing found.</p>`; };
    $("palq").oninput = () => { sel = 0; draw(); };
    $("palq").onkeydown = e => { if (e.key === "ArrowDown") { sel = Math.min(items.length - 1, sel + 1); draw(); e.preventDefault(); } if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); draw(); e.preventDefault(); } if (e.key === "Enter" && items[sel]) { go(items[sel]); close(); } if (e.key === "Escape") close(); };
    d.addEventListener("click", e => { if (e.target.closest("[data-go]")) close(); }); draw(); $("palq").focus();
  }
  document.addEventListener("keydown", e => { if ((e.key === "/" && !/INPUT/.test(document.activeElement.tagName)) || ((e.metaKey || e.ctrlKey) && e.key === "k")) { e.preventDefault(); palette(); } });

  /* briefing overlay */
  function briefing() {
    if ($("stories")) return; const d = document.createElement("div"); d.className = "overlay"; d.id = "stories"; d.innerHTML = `<div class="ie" id="sbox"></div>`; document.body.appendChild(d);
    let h; const done = () => { h && h.stop(); d.classList.add("out"); setTimeout(() => d.remove(), 160); go("overview"); startAuto(); };
    h = IE.briefing($("sbox"), V, {port: S.port, done}); d.onclick = e => { if (e.target === d) done(); };
  }

  /* demo controls */
  const demo = document.createElement("div"); demo.className = "demo";
  demo.innerHTML = `Offline copy · demo date ${fmtD(V.asOf)}${held.length > 1 ? ` <button id="simbtn" title="Makes the next new filing arrive now, as the live stream would">Simulate the newest filing arriving</button>` : ""}`;
  document.body.appendChild(demo); const sb = $("simbtn"); if (sb) sb.onclick = () => arrive();
  render(); if (!/[?&]nobrief/.test(location.search)) briefing(); else startAuto();
})();
