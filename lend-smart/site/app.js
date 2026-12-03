/* Lend Smart showcase page. Every number comes from window.LS (data.js, generated from the pipeline outputs). */
(function () {
  "use strict";
  const LS = window.LS, M = LS.meta;
  const $ = (s) => document.querySelector(s);
  const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
  const NS = "http://www.w3.org/2000/svg";
  const pct = (x, d = 1) => (x * 100).toFixed(d) + "%";
  const usdM = (x, d = 1) => "$" + x.toFixed(d) + "M";
  const P = LS.policies;                       // 0 approve all, 1 scorecard, 2 LC grade, 3 challenger

  // links
  ["#nav-repo", "#hero-repo"].forEach((s) => ($(s).href = `${LS.repo}/tree/main/lend-smart`));
  $("#hero-memo").href = `${LS.blob}/docs/credit_policy_memo.md`;

  // tooltip
  const tip = $("#tip");
  const showTip = (h, x, y) => { tip.innerHTML = h; tip.style.left = x + "px"; tip.style.top = y + "px"; tip.classList.add("show"); };
  const hideTip = () => tip.classList.remove("show");

  // svg helpers
  function el(tag, attrs, parent) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
  function txt(p, x, y, s, cls = "", anchor = "start", extra = {}) { const t = el("text", { x, y, class: cls, "text-anchor": anchor, ...extra }, p); t.textContent = s; return t; }
  function frame(host, H, mg, aria) {
    host.innerHTML = "";
    const W = Math.max(300, host.clientWidth);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": aria }, host);
    return { svg, W, H, iw: W - mg.l - mg.r, ih: H - mg.t - mg.b, mg };
  }
  function yAxis(f, max, step, fmt) {
    const g = el("g", { class: "grid" }, f.svg);
    for (let v = 0; v <= max + 1e-9; v += step) {
      const y = f.mg.t + f.ih - (v / max) * f.ih;
      el("line", { x1: f.mg.l, x2: f.mg.l + f.iw, y1: y, y2: y }, g);
      txt(f.svg, f.mg.l - 8, y + 4, fmt(v), "", "end");
    }
  }
  function table(head, body, num) {
    return `<div style="overflow-x:auto"><table><thead><tr>${head.map((h, i) => `<th class="${num[i] ? "num" : ""}">${h}</th>`).join("")}</tr></thead><tbody>${
      body.map((r) => `<tr class="${r._hl ? "highlight-row" : ""}">${r.cells.map((c, i) => `<td class="${num[i] ? "num" : ""}">${c}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
  }

  // hero stats
  $("#stats").innerHTML = [
    [(M.loans / 1e6).toFixed(2) + "M", `real loans, plus ${(M.applications / 1e6 - M.loans / 1e6).toFixed(1)}M rejected applications`],
    ["+" + usdM(P[1].profit_vs_approve_all_musd), "net profit from approving 25% fewer loans (2015)"],
    ["×" + M.multiplier.toFixed(2), "defaults in the 2008 crisis, same score"],
    ["7", "guardrail checks on every AI-written letter"],
  ].map(([v, l]) => `<div><dd>${v}</dd><dt>${l}</dt></div>`).join("");

  // ---------- 01 slider ----------
  const SE = LS.scoreEconomics;
  const total = SE.reduce((a, r) => ({ loans: a.loans + r.loans, profit: a.profit + r.net_profit_usd }), { loans: 0, profit: 0 });
  $("#cut-label").textContent = M.cutoff;
  const slider = $("#cut");
  slider.value = M.cutoff;
  function kpis(c) {
    const a = SE.filter((r) => r.score >= c);
    const loans = a.reduce((s, r) => s + r.loans, 0), bad = a.reduce((s, r) => s + r.defaults, 0);
    const profit = a.reduce((s, r) => s + r.net_profit_usd, 0) / 1e6, diff = profit - total.profit / 1e6;
    $("#cut-out").textContent = c;
    $("#kpis").innerHTML = [
      [pct(loans / total.loans), "of applicants approved"],
      [loans ? pct(bad / loans) : "-", "default rate (14.9% if all approved)"],
      [usdM(profit), "net profit"],
      [Math.abs(diff) < 0.05 ? usdM(0) : `<span class="${diff > 0 ? "pos" : "neg"}">${diff > 0 ? "+" : "−"}${usdM(Math.abs(diff))}</span>`, "vs approving everyone"],
    ].map(([v, l]) => `<div><b>${v}</b><span>${l}</span></div>`).join("");
    drawScore(c);
  }
  function drawScore(c) {
    const host = $("#chart-score");
    const d = SE.filter((r) => r.score >= 520 && r.score <= 660);
    const f = frame(host, 240, { l: 48, r: 12, t: 12, b: 30 }, "Net profit of 2015 loans by score");
    const lo = Math.min(0, ...d.map((r) => r.net_profit_usd)) / 1e6, hi = Math.max(...d.map((r) => r.net_profit_usd)) / 1e6;
    const ys = (v) => f.mg.t + f.ih * (1 - (v - lo) / (hi - lo));
    const g = el("g", { class: "grid" }, f.svg);
    for (let v = Math.ceil(lo); v <= hi; v += 1) { el("line", { x1: f.mg.l, x2: f.mg.l + f.iw, y1: ys(v), y2: ys(v) }, g); txt(f.svg, f.mg.l - 8, ys(v) + 4, "$" + v + "M", "", "end"); }
    const bw = f.iw / (660 - 520 + 1);
    d.forEach((r) => {
      const x = f.mg.l + (r.score - 520) * bw, v = r.net_profit_usd / 1e6;
      const rect = el("rect", { x: x + 0.5, y: Math.min(ys(v), ys(0)), width: Math.max(1, bw - 1), height: Math.abs(ys(v) - ys(0)),
        fill: r.score >= c ? css("--accent") : css("--neutral-bar") }, f.svg);
      rect.addEventListener("mousemove", (ev) => showTip(`<b>Score ${r.score}</b><br>${r.loans.toLocaleString()} loans · ${pct(r.defaults / r.loans)} defaulted<br>net profit ${usdM(v, 2)}`, ev.clientX, ev.clientY));
      rect.addEventListener("mouseleave", hideTip);
    });
    for (let s = 520; s <= 660; s += 20) txt(f.svg, f.mg.l + (s - 520) * bw, f.H - 8, s, "", "middle");
    el("line", { x1: f.mg.l + (c - 520) * bw, x2: f.mg.l + (c - 520) * bw, y1: f.mg.t, y2: f.mg.t + f.ih, stroke: css("--ink"), "stroke-dasharray": "4 3" }, f.svg);
  }
  slider.addEventListener("input", () => kpis(+slider.value));

  // ---------- 02 policies ----------
  $("#policy-lede").innerHTML = `On the 2015 test year the recession-aware cutoff approved ${pct(P[1].approval_rate, 1)} of applicants, cut defaults from
    ${pct(P[0].default_rate)} to ${pct(P[1].default_rate)}, and raised net profit from ${usdM(P[0].net_profit_musd)} to <b>${usdM(P[1].net_profit_musd)}</b>.
    Lending Club's own grade picks loans with even fewer defaults, but earns less: it turns away high-interest loans that still pay off.`;
  const names = ["Approve all (actual)", "Scorecard ≥ " + M.cutoff, "Lending Club grade", "AI challenger"];
  $("#policy-table").innerHTML = table(["Policy", "Approved", "Defaults", "Net profit"],
    P.map((p, i) => ({ _hl: i === 1, cells: [names[i], pct(p.approval_rate, 1), pct(p.default_rate), `<b>${usdM(p.net_profit_musd)}</b>`] })), [0, 1, 1, 1]);
  function drawCurve() {
    const C = LS.profitCurve, f = frame($("#chart-curve"), 260, { l: 44, r: 14, t: 14, b: 30 }, "Profit curves");
    const max = 70, xs = (a) => f.mg.l + ((a - 0.1) / 0.9) * f.iw, ys = (v) => f.mg.t + f.ih - (v / max) * f.ih;
    yAxis(f, max, 10, (v) => "$" + v + "M");
    [0.2, 0.4, 0.6, 0.8, 1].forEach((a) => txt(f.svg, xs(a), f.H - 8, pct(a, 0), "", "middle"));
    const lines = [["lc_grade_net_profit_musd", "--neutral-bar", "LC grade"], ["scorecard_net_profit_musd", "--accent", "Scorecard"], ["challenger_net_profit_musd", "--price", "AI challenger"]];
    lines.forEach(([k, c]) => el("path", { d: C.map((r, i) => (i ? "L" : "M") + xs(r.approval_rate) + "," + ys(r[k])).join(""), fill: "none", stroke: css(c), "stroke-width": 2.5 }, f.svg));
    const lg = el("g", {}, f.svg);
    const lx = f.mg.l + f.iw * 0.62, ly = ys(28);           // empty area under the curves, bottom right
    lines.forEach(([, c, n], i) => { el("rect", { x: lx, y: ly + i * 18, width: 12, height: 4, fill: css(c) }, lg); txt(lg, lx + 18, ly + 5 + i * 18, n, "lab"); });
    const hit = el("rect", { x: f.mg.l, y: f.mg.t, width: f.iw, height: f.ih, fill: "transparent" }, f.svg);
    hit.addEventListener("mousemove", (ev) => {
      const r = f.svg.getBoundingClientRect(), px = (ev.clientX - r.left) * (f.W / r.width);
      const a = 0.1 + ((px - f.mg.l) / f.iw) * 0.9, row = C.reduce((b, x) => (Math.abs(x.approval_rate - a) < Math.abs(b.approval_rate - a) ? x : b));
      showTip(`<b>${pct(row.approval_rate, 0)} approved</b><br>Scorecard ${usdM(row.scorecard_net_profit_musd)}<br>LC grade ${usdM(row.lc_grade_net_profit_musd)}<br>AI challenger ${usdM(row.challenger_net_profit_musd)}`, ev.clientX, ev.clientY);
    });
    hit.addEventListener("mouseleave", hideTip);
  }

  // ---------- 03 stress ----------
  const S = LS.portfolioStress, get = (b, s) => S.find((r) => r.book.startsWith(b) && r.scenario.startsWith(s));
  $("#stress-h").textContent = `Same score, worse economy: defaults ×${M.multiplier.toFixed(2)} in the 2008 crisis`;
  $("#stress-callouts").innerHTML = [
    [`×${M.multiplier.toFixed(2)}`, `crisis vs calm default rate at the same score (95% range ${M.multLo.toFixed(2)}-${M.multHi.toFixed(2)}, ${M.crisisLoans.toLocaleString()} crisis loans)`],
    [`${usdM(get("Approve", "Normal").net_profit_musd, 0)} → ${usdM(get("Approve", "2008").net_profit_musd, 0)}`, "approve-everyone book, normal vs 2008-style recession"],
    [`${usdM(get("Scorecard", "Normal").net_profit_musd, 0)} → ${usdM(get("Scorecard", "2008").net_profit_musd, 0)}`, "scorecard book: smaller, but earns more in a recession"],
  ].map(([b, s]) => `<div class="callout"><b>${b}</b><span>${s}</span></div>`).join("");
  function drawBand() {
    const B = LS.stressByBand, f = frame($("#chart-band"), 250, { l: 40, r: 10, t: 12, b: 30 }, "Default rate by score band, crisis vs calm");
    const max = 0.4, ys = (v) => f.mg.t + f.ih - (v / max) * f.ih, w = f.iw / B.length;
    yAxis(f, max, 0.1, (v) => Math.round(v * 100) + "%");
    B.forEach((r, i) => {
      const x = f.mg.l + i * w;
      [[r.calm_default, "--neutral-bar", 0.12], [r.crisis_default, "--alert", 0.5]].forEach(([v, c, o]) =>
        el("rect", { x: x + w * o, y: ys(v), width: w * 0.36, height: ys(0) - ys(v), fill: css(c), rx: 3 }, f.svg));
      el("line", { x1: x + w * 0.68, x2: x + w * 0.68, y1: ys(r.crisis_ci_low), y2: ys(r.crisis_ci_high), stroke: css("--ink-2"), "stroke-width": 1.2 }, f.svg);
      const lab = r.score_band.replace("[0, 560)", "<560").replace(", 2000)", "+").replace("[", "").replace(")", "").replace(", ", "-");
      txt(f.svg, x + w / 2, f.H - 8, lab, "", "middle");
      const hit = el("rect", { x, y: f.mg.t, width: w, height: f.ih, fill: "transparent" }, f.svg);
      hit.addEventListener("mousemove", (ev) => showTip(`<b>Score ${lab}</b><br>calm ${pct(r.calm_default)} · crisis ${pct(r.crisis_default)}<br>×${r.multiplier.toFixed(2)} · crisis return ${r.crisis_return_pct.toFixed(1)}%`, ev.clientX, ev.clientY));
      hit.addEventListener("mouseleave", hideTip);
    });
  }
  function drawStress() {
    const f = frame($("#chart-stress"), 250, { l: 44, r: 10, t: 16, b: 30 }, "Projected profit, normal vs recession");
    const max = 160, ys = (v) => f.mg.t + f.ih - (v / max) * f.ih;
    yAxis(f, max, 40, (v) => "$" + v + "M");
    const books = [["Approve", "Approve all"], ["Scorecard", "Scorecard ≥ " + M.cutoff]], scen = [["Normal", "--neutral-bar"], ["2008", "--price"], ["Severe", "--alert"]];
    const gw = f.iw / 2;
    books.forEach(([b, lab], i) => {
      scen.forEach(([s, c], j) => {
        const r = get(b, s), x = f.mg.l + i * gw + gw * (0.12 + j * 0.26), v = r.net_profit_musd;
        el("rect", { x, y: ys(v), width: gw * 0.24, height: ys(0) - ys(v), fill: css(c), rx: 3 }, f.svg);
        txt(f.svg, x + gw * 0.12, ys(v) - 5, "$" + Math.round(v) + "M", "lab", "middle");
      });
      txt(f.svg, f.mg.l + i * gw + gw / 2, f.H - 8, lab, "lab-strong", "middle");
    });
    const lg = el("g", {}, f.svg);
    [["Normal", "--neutral-bar"], ["2008-style", "--price"], ["Severe", "--alert"]].forEach(([n, c], i) => {
      el("rect", { x: f.mg.l + f.iw - 230 + i * 80, y: f.mg.t - 12, width: 10, height: 10, fill: css(c), rx: 2 }, lg);
      txt(lg, f.mg.l + f.iw - 216 + i * 80, f.mg.t - 3, n, "");
    });
  }

  // ---------- 04 vintages ----------
  function drawVintage() {
    const V = LS.vintages, f = frame($("#chart-vintage"), 280, { l: 40, r: 50, t: 12, b: 30 }, "Vintage curves");
    const max = 16, xs = (m) => f.mg.l + (m / 36) * f.iw, ys = (v) => f.mg.t + f.ih - (v / max) * f.ih;
    yAxis(f, max, 4, (v) => v + "%");
    [6, 12, 18, 24, 30, 36].forEach((m) => txt(f.svg, xs(m), f.H - 8, m + "m", "", "middle"));
    const col = { 2012: "--neutral-bar", 2013: "--neutral-bar", 2014: "--muted", 2015: "--accent", 2016: "--price", 2017: "--alert" };
    let lastY = [];
    [2012, 2013, 2014, 2015, 2016, 2017].forEach((y) => {
      const d = V.filter((r) => r.vintage_year === y);
      el("path", { d: d.map((r, i) => (i ? "L" : "M") + xs(r.months_on_book) + "," + ys(r.cum_default_pct)).join(""), fill: "none", stroke: css(col[y]), "stroke-width": y >= 2015 ? 2.6 : 1.8 }, f.svg);
      const e = d[d.length - 1]; let ly = ys(e.cum_default_pct) + 4;
      lastY.filter((p) => Math.abs(p.x - xs(e.months_on_book)) < 4).forEach((p) => { if (Math.abs(p.y - ly) < 12) ly = p.y - 12; });
      lastY.push({ x: xs(e.months_on_book), y: ly });
      txt(f.svg, xs(e.months_on_book) + 6, ly, String(y), y >= 2015 ? "lab-strong" : "lab");
    });
    const p12 = (y) => (V.find((r) => r.vintage_year === y && r.months_on_book === 12) || {}).cum_default_pct;
    const psi = LS.psi.reduce((m, r) => Math.max(m, r.psi_vs_train), 0);
    $("#psi-note").textContent = `At 12 months: 2014 vintage ${p12(2014)}% charged off, 2016 vintage ${p12(2016)}%. Yet the applicant mix barely moved (stability index ≤ ${psi.toFixed(2)}): the economy and borrower behaviour changed, not who applied.`;
  }

  // ---------- 05 AI ----------
  const CH = LS.challenger, t15 = CH.find((r) => r.period.startsWith("test"));
  $("#ch-sub").textContent = `Same application data (no lender grade, rate or instalment). At the same approval rate the challenger earns ${usdM(P[3].net_profit_musd)} vs ${usdM(P[1].net_profit_musd)}.`;
  $("#ch-table").innerHTML = table(["Period", "Scorecard Gini", "AI challenger Gini"],
    CH.map((r) => ({ cells: [r.period.replace(" (never seen)", ""), r.scorecard_gini.toFixed(2), `<b>${r.challenger_gini.toFixed(2)}</b>`] })), [0, 1, 1]);
  function hbars(host, items, color, fmt, aria, maxV) {
    const rowH = 24, f = frame(host, items.length * rowH + 8, { l: 160, r: 44, t: 4, b: 4 }, aria);
    const lo = Math.min(0, ...items.map((d) => d.v)), hi = maxV || Math.max(...items.map((d) => d.v));
    const xs = (v) => f.mg.l + ((v - lo) / (hi - lo)) * f.iw;
    items.forEach((d, i) => {
      const y = f.mg.t + i * rowH;
      txt(f.svg, f.mg.l - 8, y + 15, d.label, "lab", "end");
      el("rect", { x: Math.min(xs(0), xs(d.v)), y: y + 5, width: Math.abs(xs(d.v) - xs(0)), height: 14, fill: typeof color === "function" ? color(d.v) : color, rx: 3 }, f.svg);
      txt(f.svg, d.v >= 0 ? xs(d.v) + 5 : xs(0) + 5, y + 16, fmt(d.v), "");
    });
    if (lo < 0) el("line", { x1: xs(0), x2: xs(0), y1: 0, y2: f.H, stroke: css("--ink-2") }, f.svg);
  }
  const T = LS.titles;
  const titleRow = (s, m) => T.find((r) => r.sample === s && r.method.startsWith(m));
  const llmB = titleRow("B_holdout", "LLM");
  $("#title-table").innerHTML = table(["Method", "Design sample (300)", "Held-out sample (150)"], [
    { cells: ["Keyword rules", pct(titleRow("A_design", "keyword").accuracy_on_covered, 0), pct(titleRow("B_holdout", "keyword").accuracy_on_covered, 0)] },
    { _hl: true, cells: ["LLM (Claude)", llmB ? pct(titleRow("A_design", "LLM").accuracy_on_covered, 0) : "run with API key", llmB ? `<b>${pct(llmB.accuracy_on_covered, 0)}</b>` : "run with API key"] },
  ], [0, 1, 1]) + `<p class="ps">Rules score high on the titles they were written from and much lower on unseen ones: overfitting, measured.</p>`;

  // ---------- 06 validation ----------
  $("#gini-table").innerHTML = table(["Period", "Scorecard", "Lending Club grade"],
    LS.validation.map((r) => ({ cells: [r.period.replace(" (never seen)", ""), r.scorecard_gini.toFixed(2), r.lc_subgrade_gini.toFixed(2)] })), [0, 1, 1]);
  $("#leak-table").innerHTML = table(["Model", "Test Gini"],
    LS.leakage.map((r, i) => ({ _hl: i === 1, cells: [r.model, r.test_gini.toFixed(2)] })), [0, 1]);

  // ---------- 07 method ----------
  const steps = [["Ingest", "2.26M loans + 27.6M rejections; leakage register"], ["Clean", "Outcome, profit, EAD & LGD per loan; finished loans only"],
    ["SQL", "14 DuckDB queries: vintages, funnel, crisis vs calm"], ["Scorecard", "WOE/IV, logistic regression, points, reason codes"],
    ["Validate", "Out-of-time, Gini/KS, calibration, PSI, leakage demo"], ["Strategy", "Recession-aware cutoff, policies, swap sets, loan limits"],
    ["AI", "XGBoost + SHAP, LLM job titles, AI letters + guardrails"], ["Deliver", "Excel calculator, decision app + Gmail, Power BI, memo"]];
  $("#pipeline").innerHTML = steps.map(([b, s]) => `<li><b>${b}</b><span>${s}</span></li>`).join("");
  const links = [["Code", `${LS.repo}/tree/main/lend-smart`], ["Credit policy memo", `${LS.blob}/docs/credit_policy_memo.md`],
    ["Excel scorecard", `${LS.blob}/outputs/Lend_Smart_Scorecard.xlsx`], ["SQL queries", `${LS.blob}/sql/queries.sql`],
    ["Decision app", `${LS.blob}/app/streamlit_app.py`], ["Power BI report", `${LS.blob}/docs/POWERBI_GUIDE.md`],
    ["Interview prep", `${LS.blob}/docs/interview_prep.md`], ["Project 1: Automotive Sentiment & BI", "../"], ["Project 3: Senior AI Analyst", "../senior-ai-analyst/"]];
  $("#links").innerHTML = links.map(([t, h]) => `<a href="${h}">${t} →</a>`).join("");
  $("#footer").innerHTML = `<span>Lend Smart, Survive the Storm · credit risk analytics</span><span><a href="${LS.repo}">GitHub</a> · Lending Club public data, 2007-2018</span>`;

  function drawAll() {
    kpis(+slider.value); drawCurve(); drawBand(); drawStress(); drawVintage();
    hbars($("#chart-shap"), LS.shap.map((r) => ({ label: r.meaning, v: r.share_pct })), css("--price"), (v) => v.toFixed(0) + "%", "SHAP importance");
    hbars($("#chart-occ"), LS.occupation.sort((a, b) => b.actual_minus_predicted_pts - a.actual_minus_predicted_pts)
      .filter((r, i, a) => i < 5 || i >= a.length - 4).map((r) => ({ label: r.group_name.split(" (")[0].split(":")[0], v: r.actual_minus_predicted_pts })),
      (v) => (v > 0 ? css("--alert") : css("--good")), (v) => (v > 0 ? "+" : "") + v.toFixed(1), "Occupation signal");
  }
  drawAll();
  let t; window.addEventListener("resize", () => { clearTimeout(t); t = setTimeout(drawAll, 150); });
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", drawAll);
})();
