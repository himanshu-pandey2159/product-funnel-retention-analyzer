# Product Analytics Memo: Closing FlowPulse's \$2.26M Activation & Aha! Gap

**To:** VP of Product, Head of Growth  
**From:** Growth & Core Product Analytics  
**Date:** December 14, 2026  
**Scope:** 100,000 signups, 747,179 clickstream events, and 12,607 paid subscriptions (Aug 3 – Nov 30, 2026)

---

## Executive Summary

FlowPulse currently converts **12.61%** of signups into paid subscriptions (**\$1.19M MRR / \$14.24M ARR**, \$94.10 ARPU). Funnel, retention, and causal-stratified analyses reveal three high-leverage findings:

1. **The #1 bottleneck is `signup → activation` on mobile surfaces (`\$2.26M` Leaked ARR):** Overall activation is **57.65%** (`42,346` users lost before activation). `mobile_web` (**32.08%**) and `android_app` (**43.43%**) trail `web_desktop` (**72.98%**) by **-40.90 pp** and **-29.55 pp** ($p < 10^{-300}$). Bringing mobile surfaces to same-channel desktop parity represents **\$2,264,048 in recoverable ARR** (`\$1.21M` on `mobile_web` alone).
2. **Recent D7 retention decline is an acquisition mix-shift, not a product regression:** Blended D7 retention fell **-3.72 pp** between early (W1–W6: **37.03%**) and late (W8–W13: **33.31%**) cohorts. Kitagawa decomposition shows **86.9% (-3.23 pp)** of the drop stems from `social_ads` growing from **16.14% → 36.07%** of signups (which skew heavily toward `mobile_web`), while within-channel retention shifted only **-0.49 pp**.
3. **The "Aha!" moment is early collaboration or integration (`5.14x` upgrade lift):** Among mature activated users ($n = 49,754$), the **38.85%** who *invite a teammate or connect an integration within 5 days* achieve **78.09% D30 retention** vs. **35.49%** without (**+42.60 pp**, 95% CI `[+41.80, +43.39]` pp, **2.20x** lift) and **43.27% paid upgrade** vs. **8.42%** (**5.14x**). This holds inside every `(channel × platform × company_size)` stratum (Cochran–Mantel–Haenszel OR = **6.12**, $p < 10^{-300}$).

---

## Top 2 Recommended Experiments

### 1. EXP-01: Mobile Onboarding Progressive Flow (`mobile_web` & `android_app`)
* **RICE Score:** **24.3** (Rank #1) | **Expected Impact:** **~\$661,020 incremental ARR**
* **Target Segment:** `mobile_web` and `android_app` signups (`35,997` users / 105 days; **35.68%** baseline activation).
* **Hypothesis:** Replacing the desktop-ported multi-field workspace form on mobile with a 2-step progressive flow (1-tap starter template + deferred team configuration) will reduce mobile form abandonment and lift `signup → activation` by **+10.0 pp** (~35% gap closure).
* **Experiment Design:** 50/50 user-randomized A/B test. Detecting an 8.0 pp MDE ($\alpha = 0.05$, 80% power) requires **586 signups per arm** (~4 days of traffic; run a full **14-day window** to cover weekly seasonality and measure downstream D7 retention).
* **Primary & Guardrail Metrics:** Primary = `signup → activation` rate; Guardrails = `activation → core_action` rate (ensuring we don't pull low-intent users across an empty gate), time-to-activate, mobile JS/crash error rate.

### 2. EXP-02: First-Session "Aha!" Launchpad (1-Click Invite + Integration Wizard)
* **RICE Score:** **21.3** (Rank #2) | **Expected Impact:** **~\$2,081,198 incremental ARR**
* **Target Segment:** All newly activated users (`57,654` / 105 days; **38.85%** baseline Aha! completion; **61.15%** miss the Aha! milestone).
* **Hypothesis:** Presenting a contextual 2-step Launchpad immediately after `activation` (1-click Slack/Google integration + pre-populated teammate invite) will convert **15%** of non-Aha activated users into achieving Aha! (`+8.5 pp` Aha! rate), compounding both D30 retention and Pro/Team upgrades.
* **Experiment Design:** 50/50 A/B test triggered at `activation`. Detecting a 4.0 pp MDE on 5-day Aha! completion ($\alpha = 0.05$, 80% power) requires **2,370 activated users per arm** (~9 days to accrue; hold experiment assignment for **30 days** to read out D30 retention and upgrade conversion).
* **Primary & Guardrail Metrics:** Primary = 5-day Aha! completion rate & D30 retention; Guardrails = Day-1 bounce rate, invite opt-out/spam complaints, core workflow completion rate.

---

## Next Steps (4-Week Execution Sequence)
1. **Week 1:** Instrument granular mobile onboarding step-drop events (`form_field_focus`, `oauth_cancel`) and launch **EXP-01** on `mobile_web` + `android_app`.
2. **Week 2–3:** Ship **EXP-02** Launchpad in parallel (orthogonal cohorts or stratified randomization across EXP-01 arms) and pause incremental `social_ads → mobile_web` budget expansion until EXP-01 readout.
3. **Week 4:** Read out 14-day EXP-01 activation/D7 results and interim EXP-02 Aha! lift before full rollout.
