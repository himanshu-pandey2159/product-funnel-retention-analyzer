"""Builds a self-contained interactive HTML5/SVG analytics dashboard.

Embeds the real computed outputs from outputs/tables/analytics_summary.json into
outputs/dashboard/index.html with live Channel, Platform, and Cohort Period slicers,
interactive SVG charts, cohort retention heatmap, Aha! lift analysis, leakage
breakdown, and RICE experiment prioritization.
"""

from __future__ import annotations

import json
from pathlib import Path

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>FlowPulse — Product Funnel & User Retention Analyzer</title>
<style>
  :root {
    --bg: #0b1020;
    --panel: #121933;
    --panel-2: #182142;
    --border: #25305c;
    --text: #e8ecf8;
    --muted: #9aa7cc;
    --accent: #6366f1;
    --accent-2: #22d3ee;
    --green: #10b981;
    --amber: #f59e0b;
    --red: #ef4444;
    --pink: #ec4899;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Inter, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }
  .container { max-width: 1420px; margin: 0 auto; padding: 20px 24px 48px; }
  header {
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center;
    gap: 16px; padding-bottom: 18px; border-bottom: 1px solid var(--border); margin-bottom: 20px;
  }
  .title-block h1 { margin: 0; font-size: 1.5rem; font-weight: 700; letter-spacing: -0.02em; }
  .title-block p { margin: 4px 0 0; color: var(--muted); font-size: 0.88rem; }
  .badge {
    display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.72rem;
    font-weight: 600; background: rgba(99, 102, 241, 0.18); color: #a5b4fc; border: 1px solid rgba(99,102,241,0.4);
  }
  .slicers {
    display: flex; flex-wrap: wrap; gap: 12px; align-items: center;
    background: var(--panel); border: 1px solid var(--border); padding: 12px 16px;
    border-radius: 12px; margin-bottom: 20px;
  }
  .slicer-group { display: flex; flex-direction: column; gap: 4px; min-width: 170px; }
  .slicer-group label { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); font-weight: 600; }
  select, button.reset-btn {
    background: var(--panel-2); color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 7px 10px; font-size: 0.86rem; cursor: pointer;
  }
  button.reset-btn { margin-top: 16px; background: rgba(99,102,241,0.18); border-color: rgba(99,102,241,0.45); font-weight: 600; }
  button.reset-btn:hover { background: rgba(99,102,241,0.32); }

  .kpi-grid {
    display: grid; grid-template-columns: repeat(5, minmax(180px, 1fr));
    gap: 14px; margin-bottom: 20px;
  }
  @media (max-width: 1080px) { .kpi-grid { grid-template-columns: repeat(2, 1fr); } }
  .kpi-card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px 16px; position: relative; overflow: hidden;
  }
  .kpi-card::before {
    content: ""; position: absolute; top: 0; left: 0; right: 0; height: 3px; background: var(--accent);
  }
  .kpi-card.warn::before { background: var(--red); }
  .kpi-card.good::before { background: var(--green); }
  .kpi-card.cyan::before { background: var(--accent-2); }
  .kpi-label { font-size: 0.76rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }
  .kpi-value { font-size: 1.65rem; font-weight: 700; margin: 6px 0 3px; }
  .kpi-sub { font-size: 0.78rem; color: var(--muted); }

  .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 18px; }
  @media (max-width: 1020px) { .grid-2 { grid-template-columns: 1fr; } }
  .panel {
    background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
    padding: 18px; margin-bottom: 18px;
  }
  .grid-2 .panel { margin-bottom: 0; }
  .panel-header { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; margin-bottom: 14px; }
  .panel-title { font-size: 1.02rem; font-weight: 700; margin: 0; }
  .panel-sub { font-size: 0.8rem; color: var(--muted); }

  .funnel-row { margin-bottom: 12px; }
  .funnel-meta { display: flex; justify-content: space-between; font-size: 0.84rem; margin-bottom: 5px; }
  .funnel-bar-bg { background: var(--panel-2); border-radius: 8px; height: 28px; overflow: hidden; position: relative; }
  .funnel-bar-fill { height: 100%; border-radius: 8px; transition: width 0.3s ease; display: flex; align-items: center; padding-left: 10px; font-size: 0.78rem; font-weight: 700; color: #fff; }
  .step-drop { font-size: 0.76rem; color: var(--muted); margin-top: 3px; }
  .step-drop strong.hot { color: #fca5a5; }

  table { width: 100%; border-collapse: collapse; font-size: 0.82rem; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid var(--border); }
  th { color: var(--muted); font-weight: 600; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em; }
  td.num, th.num { text-align: right; font-variant-numeric: tabular-nums; }
  tr:hover td { background: rgba(255,255,255,0.025); }

  .pill { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 0.72rem; font-weight: 600; }
  .pill-red { background: rgba(239,68,68,0.18); color: #fca5a5; }
  .pill-green { background: rgba(16,185,129,0.18); color: #6ee7b7; }
  .pill-amber { background: rgba(245,158,11,0.18); color: #fcd34d; }
  .pill-indigo { background: rgba(99,102,241,0.22); color: #c7d2fe; }

  .heatmap-cell { text-align: center; font-weight: 600; border-radius: 4px; padding: 5px 6px; font-variant-numeric: tabular-nums; }
  .censored { color: var(--muted); font-style: italic; font-size: 0.75rem; text-align: center; }

  .callout {
    background: rgba(34, 211, 238, 0.08); border: 1px solid rgba(34, 211, 238, 0.28);
    border-radius: 10px; padding: 12px 14px; font-size: 0.84rem; color: #cffafe; margin-top: 12px;
  }
  .svg-wrap { width: 100%; overflow-x: auto; }
  svg { display: block; width: 100%; height: auto; }
  .legend { display: flex; flex-wrap: wrap; gap: 14px; font-size: 0.78rem; color: var(--muted); margin-top: 8px; }
  .legend-item { display: flex; align-items: center; gap: 6px; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; }
</style>
</head>
<body>
<div class="container">
  <header>
    <div class="title-block">
      <h1>FlowPulse — Product Funnel &amp; User Retention Analyzer</h1>
      <p>100,000 Users &bull; 747,179 Clickstream Events &bull; 12,607 Paid Subscriptions (Aug–Nov 2026)</p>
    </div>
    <span class="badge">SQL + SciPy Statistical Pipeline</span>
  </header>

  <div class="slicers">
    <div class="slicer-group">
      <label for="fChannel">Acquisition Channel</label>
      <select id="fChannel"><option value="ALL">All Channels</option></select>
    </div>
    <div class="slicer-group">
      <label for="fPlatform">Platform / Device</label>
      <select id="fPlatform"><option value="ALL">All Platforms</option></select>
    </div>
    <div class="slicer-group">
      <label for="fPeriod">Cohort Window</label>
      <select id="fPeriod">
        <option value="ALL">All 15 Cohorts (Aug 3 – Nov 15)</option>
        <option value="EARLY">Early Cohorts (W1–W7, Pre-Social Push)</option>
        <option value="LATE">Late Cohorts (W8–W15, Social Push)</option>
      </select>
    </div>
    <button class="reset-btn" id="resetBtn">Reset Filters</button>
  </div>

  <div class="kpi-grid" id="kpiGrid"></div>

  <div class="grid-2">
    <div class="panel">
      <div class="panel-header">
        <h2 class="panel-title">Multi-Step Conversion Funnel (Filtered)</h2>
        <span class="panel-sub">Strict monotonic timestamp sequence</span>
      </div>
      <div id="funnelViz"></div>
    </div>

    <div class="panel">
      <div class="panel-header">
        <h2 class="panel-title">Retention Curves by Platform (D0 &rarr; D30)</h2>
        <span class="panel-sub">Mature uncensored cohorts (&ge; 30d window, n=85,816)</span>
      </div>
      <div class="svg-wrap" id="retentionCurvesSvg"></div>
      <div class="legend" id="retLegend"></div>
    </div>
  </div>

  <div class="grid-2">
    <div class="panel">
      <div class="panel-header">
        <h2 class="panel-title">"Aha!" Moment Discovery (Activated Users)</h2>
        <span class="panel-sub">D30 Retention &amp; Upgrade Lift + Stratified CMH Odds Ratio</span>
      </div>
      <div id="ahaTableWrap"></div>
      <div class="callout" id="ahaCallout"></div>
    </div>

    <div class="panel">
      <div class="panel-header">
        <h2 class="panel-title">Revenue Leakage at Biggest Drop-Off (Signup &rarr; Activation)</h2>
        <span class="panel-sub">Benchmarked against same-channel web_desktop activation</span>
      </div>
      <div id="leakageTableWrap"></div>
      <div class="callout" id="mixCallout"></div>
    </div>
  </div>

  <div class="panel">
    <div class="panel-header">
      <h2 class="panel-title">Cohort Retention Matrix (Day 1, Day 7, Day 14, Day 30)</h2>
      <span class="panel-sub">Right-censoring enforced where (max_obs_date &minus; signup_date) &lt; N</span>
    </div>
    <div id="cohortHeatmapWrap" style="overflow-x:auto;"></div>
  </div>

  <div class="panel">
    <div class="panel-header">
      <h2 class="panel-title">Weekly Cohort Mix-Shift Diagnostic (Simpson's Paradox Check)</h2>
      <span class="panel-sub">Blended D7 Retention vs. Social Ads Share across Cohort Weeks</span>
    </div>
    <div class="svg-wrap" id="mixShiftSvg"></div>
  </div>

  <div class="panel">
    <div class="panel-header">
      <h2 class="panel-title">Prioritized Growth Experiments (RICE + A/B Power Plan)</h2>
      <span class="panel-sub">Two-proportion z-test sizing (&alpha;=0.05, 80% power)</span>
    </div>
    <div id="experimentsWrap" style="overflow-x:auto;"></div>
  </div>
</div>

<script>
const DATA = __ANALYTICS_JSON__;

const fmtInt = (n) => Number(n).toLocaleString("en-US");
const fmtPct = (x) => (x == null ? "—" : (x * 100).toFixed(2) + "%");
const fmtUsd = (x) => "$" + Number(x).toLocaleString("en-US", { maximumFractionDigits: 0 });

const channels = [...new Set(DATA.funnel.cube.map(r => r.channel))].sort();
const platforms = [...new Set(DATA.funnel.cube.map(r => r.platform))].sort();
const earlyWeeks = new Set(["2026-08-03","2026-08-10","2026-08-17","2026-08-24","2026-08-31","2026-09-07","2026-09-14"]);

const chSel = document.getElementById("fChannel");
const plSel = document.getElementById("fPlatform");
const prSel = document.getElementById("fPeriod");

channels.forEach(c => { const o = document.createElement("option"); o.value = c; o.textContent = c; chSel.appendChild(o); });
platforms.forEach(p => { const o = document.createElement("option"); o.value = p; o.textContent = p; plSel.appendChild(o); });

function renderFiltered() {
  const ch = chSel.value;
  const pl = plSel.value;
  const pr = prSel.value;

  const rows = DATA.funnel.cube.filter(r => {
    if (ch !== "ALL" && r.channel !== ch) return false;
    if (pl !== "ALL" && r.platform !== pl) return false;
    if (pr === "EARLY" && !earlyWeeks.has(r.cohort_week)) return false;
    if (pr === "LATE" && earlyWeeks.has(r.cohort_week)) return false;
    return true;
  });

  const tot = rows.reduce((acc, r) => {
    acc.s += r.users_signup;
    acc.a += r.users_activated;
    acc.c += r.users_core_action;
    acc.u += r.users_upgraded;
    acc.mrr += r.total_mrr_usd;
    return acc;
  }, { s: 0, a: 0, c: 0, u: 0, mrr: 0 });

  const s2a = tot.s ? tot.a / tot.s : 0;
  const a2c = tot.a ? tot.c / tot.a : 0;
  const c2u = tot.c ? tot.u / tot.c : 0;
  const overallConv = tot.s ? tot.u / tot.s : 0;

  document.getElementById("kpiGrid").innerHTML = `
    <div class="kpi-card">
      <div class="kpi-label">Signups (Filtered)</div>
      <div class="kpi-value">${fmtInt(tot.s)}</div>
      <div class="kpi-sub">${fmtInt(tot.a)} activated users</div>
    </div>
    <div class="kpi-card warn">
      <div class="kpi-label">Signup &rarr; Activation</div>
      <div class="kpi-value">${fmtPct(s2a)}</div>
      <div class="kpi-sub">${fmtInt(tot.s - tot.a)} dropped (#1 bottleneck)</div>
    </div>
    <div class="kpi-card cyan">
      <div class="kpi-label">Overall Paid Conversion</div>
      <div class="kpi-value">${fmtPct(overallConv)}</div>
      <div class="kpi-sub">${fmtInt(tot.u)} paid upgrades</div>
    </div>
    <div class="kpi-card good">
      <div class="kpi-label">Active MRR / ARR</div>
      <div class="kpi-value">${fmtUsd(tot.mrr)}</div>
      <div class="kpi-sub">${fmtUsd(tot.mrr * 12)} annualized</div>
    </div>
    <div class="kpi-card warn">
      <div class="kpi-label">Leaked ARR (Desktop Parity)</div>
      <div class="kpi-value">${fmtUsd(DATA.leakage_and_experiments.total_leaked_arr_usd)}</div>
      <div class="kpi-sub">${fmtInt(Math.round(DATA.leakage_and_experiments.total_recoverable_activations_at_parity))} recoverable activations</div>
    </div>
  `;

  const steps = [
    { name: "1. Signup", count: tot.s, rate: 1.0, stepRate: null, drop: 0, color: "#6366f1" },
    { name: "2. Activation", count: tot.a, rate: tot.s ? tot.a / tot.s : 0, stepRate: s2a, drop: tot.s - tot.a, color: "#ef4444", hot: true },
    { name: "3. Core Action", count: tot.c, rate: tot.s ? tot.c / tot.s : 0, stepRate: a2c, drop: tot.a - tot.c, color: "#22d3ee" },
    { name: "4. Purchase / Upgrade", count: tot.u, rate: tot.s ? tot.u / tot.s : 0, stepRate: c2u, drop: tot.c - tot.u, color: "#10b981" },
  ];

  document.getElementById("funnelViz").innerHTML = steps.map(st => `
    <div class="funnel-row">
      <div class="funnel-meta">
        <span><strong>${st.name}</strong></span>
        <span>${fmtInt(st.count)} users (${fmtPct(st.rate)} of signups)</span>
      </div>
      <div class="funnel-bar-bg">
        <div class="funnel-bar-fill" style="width:${Math.max(st.rate * 100, 2).toFixed(1)}%; background:${st.color}">
          ${st.stepRate !== null ? "Step Conv: " + fmtPct(st.stepRate) : "Baseline 100%"}
        </div>
      </div>
      ${st.stepRate !== null ? `<div class="step-drop">Dropped at this step: <strong class="${st.hot ? "hot" : ""}">${fmtInt(st.drop)} users (${((1 - st.stepRate) * 100).toFixed(1)}% drop-off)</strong></div>` : ""}
    </div>
  `).join("");
}

function renderStaticVisuals() {
  // 1. Platform Retention Curves SVG
  const platColors = { web_desktop: "#10b981", ios_app: "#22d3ee", android_app: "#f59e0b", mobile_web: "#ef4444" };
  const days = [0, 1, 7, 30];
  const W = 580, H = 250, padL = 46, padR = 20, padT = 18, padB = 34;
  const pw = W - padL - padR, ph = H - padT - padB;
  const xPos = (idx) => padL + (idx / (days.length - 1)) * pw;
  const yPos = (val) => padT + (1 - val) * ph;

  let svg = `<svg viewBox="0 0 ${W} ${H}">`;
  [0, 0.25, 0.5, 0.75, 1.0].forEach(t => {
    const y = yPos(t);
    svg += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#25305c" stroke-dasharray="3,3"/>`;
    svg += `<text x="${padL - 8}" y="${y + 4}" fill="#9aa7cc" font-size="10" text-anchor="end">${Math.round(t * 100)}%</text>`;
  });
  days.forEach((d, i) => {
    const x = xPos(i);
    svg += `<text x="${x}" y="${H - 10}" fill="#9aa7cc" font-size="11" text-anchor="middle">Day ${d}</text>`;
  });

  DATA.retention.by_platform.forEach(p => {
    const vals = [1.0, p.d1_rate, p.d7_rate, p.d30_rate];
    const pts = vals.map((v, i) => `${xPos(i).toFixed(1)},${yPos(v).toFixed(1)}`).join(" ");
    const col = platColors[p.platform] || "#a5b4fc";
    svg += `<polyline fill="none" stroke="${col}" stroke-width="2.6" points="${pts}"/>`;
    vals.forEach((v, i) => {
      svg += `<circle cx="${xPos(i)}" cy="${yPos(v)}" r="4" fill="${col}"><title>${p.platform} Day ${days[i]}: ${fmtPct(v)}</title></circle>`;
    });
  });
  svg += `</svg>`;
  document.getElementById("retentionCurvesSvg").innerHTML = svg;
  document.getElementById("retLegend").innerHTML = DATA.retention.by_platform.map(p =>
    `<div class="legend-item"><span class="dot" style="background:${platColors[p.platform]}"></span>${p.platform}: D1 ${fmtPct(p.d1_rate)} &bull; D7 ${fmtPct(p.d7_rate)} &bull; D30 ${fmtPct(p.d30_rate)}</div>`
  ).join("");

  // 2. Aha! Moment Table
  const ahaRows = DATA.aha_moments.candidates.map(c => `
    <tr>
      <td><strong>${c.label}</strong></td>
      <td class="num">${fmtPct(c.reach_among_activated)}</td>
      <td class="num">${fmtPct(c.d30_rate_with)}</td>
      <td class="num">${fmtPct(c.d30_rate_without)}</td>
      <td class="num"><span class="pill pill-green">+${(c.d30_abs_lift * 100).toFixed(1)} pp (${c.d30_risk_ratio}x)</span></td>
      <td class="num"><span class="pill pill-indigo">${c.upg_risk_ratio}x</span></td>
      <td class="num">${c.cmh_d30_odds_ratio}</td>
    </tr>
  `).join("");
  document.getElementById("ahaTableWrap").innerHTML = `
    <table>
      <thead><tr>
        <th>Candidate Behavior</th><th class="num">Reach</th><th class="num">D30 With</th>
        <th class="num">D30 Without</th><th class="num">D30 Lift</th><th class="num">Upg Lift</th><th class="num">CMH OR</th>
      </tr></thead>
      <tbody>${ahaRows}</tbody>
    </table>
  `;
  const heroAha = DATA.aha_moments.candidates.find(c => c.behavior_key === "aha_collab_or_integ");
  document.getElementById("ahaCallout").innerHTML =
    `<strong>Primary Aha! Signal:</strong> Activated users who <em>Invite a Teammate or Connect an Integration within 5 days</em> (${fmtPct(heroAha.reach_among_activated)} reach) achieve <strong>${fmtPct(heroAha.d30_rate_with)}</strong> D30 retention vs. <strong>${fmtPct(heroAha.d30_rate_without)}</strong> without (+${(heroAha.d30_abs_lift*100).toFixed(1)} pp, 95% CI [${(heroAha.d30_ci_low*100).toFixed(1)}, ${(heroAha.d30_ci_high*100).toFixed(1)}] pp) and <strong>${heroAha.upg_risk_ratio}x</strong> upgrade conversion (CMH Stratified OR=${heroAha.cmh_d30_odds_ratio}, p &lt; 1e-300).`;

  // 3. Leakage Table
  const leakRows = DATA.leakage_and_experiments.top_leakage_cells.slice(0, 6).map(r => `
    <tr>
      <td>${r.channel}</td>
      <td><span class="pill ${r.platform === 'mobile_web' ? 'pill-red' : 'pill-amber'}">${r.platform}</span></td>
      <td class="num">${fmtInt(r.signups)}</td>
      <td class="num">${fmtPct(r.activation_rate)}</td>
      <td class="num">${fmtPct(r.desktop_benchmark_act_rate)}</td>
      <td class="num"><strong>${fmtUsd(r.leaked_arr_usd)}</strong></td>
    </tr>
  `).join("");
  document.getElementById("leakageTableWrap").innerHTML = `
    <table>
      <thead><tr>
        <th>Channel</th><th>Platform</th><th class="num">Signups</th>
        <th class="num">Act. Rate</th><th class="num">Desktop Ref</th><th class="num">Leaked ARR</th>
      </tr></thead>
      <tbody>${leakRows}</tbody>
    </table>
  `;
  const mx = DATA.mix_shift;
  document.getElementById("mixCallout").innerHTML =
    `<strong>Simpson's Paradox / Mix-Shift:</strong> Blended D7 retention dropped <strong>${mx.total_d7_change_pp} pp</strong> between early (${mx.early_period}) and late (${mx.late_period}) cohorts. Kitagawa decomposition proves <strong>${mx.mix_share_of_drop_pct}%</strong> (${mx.mix_effect_pp} pp) is driven by <code>social_ads</code> share rising from ${fmtPct(mx.social_ads_share_early)} to ${fmtPct(mx.social_ads_share_late)}, while within-channel retention shifted only ${mx.rate_effect_pp} pp.`;

  // 4. Cohort Retention Heatmap
  const cohorts = [...new Set(DATA.retention.cohort_matrix.map(r => r.cohort_week))].sort();
  const cols = [1, 3, 7, 14, 21, 30];
  const lookup = {};
  DATA.retention.cohort_matrix.forEach(r => { lookup[r.cohort_week + "_" + r.day_n] = r; });

  const heatColor = (rate) => {
    const alpha = Math.min(0.75, Math.max(0.12, (rate - 0.15) * 1.4));
    return `rgba(16, 185, 129, ${alpha.toFixed(2)})`;
  };

  let hRows = cohorts.map(cw => {
    const elig0 = lookup[cw + "_0"] ? lookup[cw + "_0"].eligible_users : 0;
    const cells = cols.map(d => {
      const rec = lookup[cw + "_" + d];
      if (!rec) return `<td class="censored">Censored</td>`;
      return `<td><div class="heatmap-cell" style="background:${heatColor(rec.retention_rate)}">${fmtPct(rec.retention_rate)}</div></td>`;
    }).join("");
    return `<tr><td><strong>${cw}</strong></td><td class="num">${fmtInt(elig0)}</td>${cells}</tr>`;
  }).join("");
  document.getElementById("cohortHeatmapWrap").innerHTML = `
    <table>
      <thead><tr><th>Cohort Week</th><th class="num">Signups</th>${cols.map(d => `<th style="text-align:center">Day ${d}</th>`).join("")}</tr></thead>
      <tbody>${hRows}</tbody>
    </table>
  `;

  // 5. Mix-Shift Weekly Dual Line Chart
  const ws = DATA.mix_shift.weekly_series;
  const MW = 1120, MH = 230, mpL = 50, mpR = 50, mpT = 20, mpB = 34;
  const mpw = MW - mpL - mpR, mph = MH - mpT - mpB;
  const mxX = (i) => mpL + (i / (ws.length - 1)) * mpw;
  const mxY = (v) => mpT + (1 - (v / 0.5)) * mph;
  let mSvg = `<svg viewBox="0 0 ${MW} ${MH}">`;
  [0.1, 0.2, 0.3, 0.4, 0.5].forEach(t => {
    const y = mxY(t);
    mSvg += `<line x1="${mpL}" y1="${y}" x2="${MW - mpR}" y2="${y}" stroke="#25305c" stroke-dasharray="3,3"/>`;
    mSvg += `<text x="${mpL - 8}" y="${y + 4}" fill="#9aa7cc" font-size="10" text-anchor="end">${Math.round(t*100)}%</text>`;
  });
  const d7Pts = ws.map((w, i) => `${mxX(i).toFixed(1)},${mxY(w.blended_d7_retention).toFixed(1)}`).join(" ");
  const socPts = ws.map((w, i) => `${mxX(i).toFixed(1)},${mxY(w.social_ads_share).toFixed(1)}`).join(" ");
  mSvg += `<polyline fill="none" stroke="#22d3ee" stroke-width="2.6" points="${d7Pts}"/>`;
  mSvg += `<polyline fill="none" stroke="#ec4899" stroke-width="2.4" stroke-dasharray="5,4" points="${socPts}"/>`;
  ws.forEach((w, i) => {
    mSvg += `<circle cx="${mxX(i)}" cy="${mxY(w.blended_d7_retention)}" r="3.5" fill="#22d3ee"><title>${w.cohort_week} D7 Ret: ${fmtPct(w.blended_d7_retention)}</title></circle>`;
    mSvg += `<circle cx="${mxX(i)}" cy="${mxY(w.social_ads_share)}" r="3.5" fill="#ec4899"><title>${w.cohort_week} Social Ads Share: ${fmtPct(w.social_ads_share)}</title></circle>`;
    if (i % 2 === 0) mSvg += `<text x="${mxX(i)}" y="${MH - 10}" fill="#9aa7cc" font-size="10" text-anchor="middle">${w.cohort_week.slice(5)}</text>`;
  });
  mSvg += `</svg><div class="legend"><div class="legend-item"><span class="dot" style="background:#22d3ee"></span>Blended D7 Retention</div><div class="legend-item"><span class="dot" style="background:#ec4899"></span>Social Ads Channel Share</div></div>`;
  document.getElementById("mixShiftSvg").innerHTML = mSvg;

  // 6. Experiments Table
  const expRows = DATA.leakage_and_experiments.experiments.map(e => `
    <tr>
      <td><span class="pill ${e.rank <= 2 ? 'pill-green' : 'pill-indigo'}">#${e.rank} ${e.id}</span></td>
      <td><strong>${e.name}</strong><br><span style="color:#9aa7cc;font-size:0.75rem">${e.target_segment}</span></td>
      <td class="num">${fmtPct(e.baseline_rate)}</td>
      <td class="num">+${e.target_lift_pp.toFixed(1)} pp</td>
      <td class="num"><strong>${fmtUsd(e.expected_arr_impact_usd)}</strong></td>
      <td class="num"><strong>${e.rice_score}</strong></td>
      <td class="num">${fmtInt(e.ab_n_per_arm)} / arm (${e.ab_estimated_days}d)</td>
    </tr>
  `).join("");
  document.getElementById("experimentsWrap").innerHTML = `
    <table>
      <thead><tr>
        <th>Rank</th><th>Experiment &amp; Target</th><th class="num">Baseline</th>
        <th class="num">Target Lift</th><th class="num">Expected ARR</th><th class="num">RICE</th><th class="num">A/B Sample &amp; Runtime</th>
      </tr></thead>
      <tbody>${expRows}</tbody>
    </table>
  `;
}

chSel.addEventListener("change", renderFiltered);
plSel.addEventListener("change", renderFiltered);
prSel.addEventListener("change", renderFiltered);
document.getElementById("resetBtn").addEventListener("click", () => {
  chSel.value = "ALL"; plSel.value = "ALL"; prSel.value = "ALL"; renderFiltered();
});

renderFiltered();
renderStaticVisuals();
</script>
</body>
</html>
"""


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    summary_path = project_root / "outputs" / "tables" / "analytics_summary.json"
    out_path = project_root / "outputs" / "dashboard" / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    summary_json = summary_path.read_text(encoding="utf-8")
    html = HTML_TEMPLATE.replace("__ANALYTICS_JSON__", summary_json)
    out_path.write_text(html, encoding="utf-8")
    print(f"Interactive dashboard generated at {out_path}")


if __name__ == "__main__":
    main()
