# Product Funnel & User Retention Analyzer (FlowPulse)

An end-to-end **Growth & Core Product Analytics** system analyzing **100,000 users**, **747,179 multi-event clickstream logs**, and **12,607 subscription transactions** using analytical SQL (CTEs, window functions, right-censored cohort queries), Python statistical testing (`pandas`, `numpy`, `scipy.stats`), an interactive self-contained HTML5/SVG dashboard, Power BI star-schema exports + DAX measures, and a 1-page Executive Product Memo.

## Project Structure

```text
product-funnel-retention-analyzer/
├── data/
│   ├── users.csv                      # 100,000 user cohort & segment profiles
│   ├── events.csv                     # 747,179 timestamped clickstream events
│   ├── transactions.csv               # 12,607 paid upgrade transactions
│   └── product_analytics.db           # Indexed SQLite analytical warehouse
├── sql/
│   ├── 01_funnel_segmented.sql        # Strict chronological 4-step conversion funnel
│   ├── 02_cohort_retention_curve.sql  # Right-censored Day 0–30 cohort curves + LAG deltas
│   ├── 03_retention_by_segment.sql    # D1/D7/D30 retention by channel × platform
│   ├── 04_aha_moment_user_level.sql   # Early-behavior feature engineering via window fns
│   ├── 05_leakage_and_mix_shift.sql   # Desktop-parity revenue leakage quantification
│   └── 06_cohort_mix_shift.sql        # Weekly channel share & D7 drift tracking
├── src/
│   ├── generate_data.py               # Seeded vectorized clickstream & billing generator
│   ├── run_sql_pipeline.py            # SQL execution, invariant checks, Power BI exports
│   ├── statistical_analysis.py        # Z-tests, CMH stratification, Kitagawa mix-shift, A/B power
│   └── build_dashboard.py             # Generates interactive HTML5/SVG executive dashboard
├── outputs/
│   ├── dashboard/index.html           # Interactive dashboard (Channel/Platform/Period slicers)
│   ├── powerbi/*.csv                  # Star-schema fact & dimension tables for Power BI
│   └── tables/analytics_summary.json  # Complete statistical summary JSON
├── powerbi/
│   └── POWERBI_SETUP_AND_DAX.md       # Star-schema relationships & production DAX measures
├── docs/
│   └── PRODUCT_MEMO.md                # 1-page PM Memo recommending top 2 experiments
└── tests/
    └── test_pipeline.py               # Automated data, SQL, stats, and artifact tests
```

## Key Analytical Findings

- **Funnel Conversion:** `100,000` Signups → `57,654` Activated (**57.65%**) → `40,835` Core Action (**70.83%**) → `12,607` Paid Upgrades (**30.87%**), yielding **12.61%** end-to-end conversion and **\$1.19M MRR (\$14.24M ARR)**.
- **#1 Drop-Off & \$2.26M Leaked ARR:** `signup → activation` loses **42,346 users**. `mobile_web` (**32.08%**) and `android_app` (**43.43%**) lag `web_desktop` (**72.98%**) by **-40.90 pp** and **-29.55 pp** ($p < 10^{-300}$), creating **\$2,264,048 in leaked ARR** relative to same-channel desktop parity.
- **Cohort Retention & Mix-Shift:** Overall uncensored retention is **D1 = 43.29%**, **D7 = 35.06%**, **D30 = 30.38%**. Kitagawa decomposition shows **86.9%** of the recent **-3.72 pp** D7 retention dip comes from acquisition mix shifting toward `social_ads` (`16.14% → 36.07%`), not product decay.
- **"Aha!" Moment:** Activated users who *invite a teammate or connect an integration within 5 days* (**38.85%** reach) achieve **78.09% D30 retention** vs. **35.49%** without (**+42.60 pp**, 95% CI `[+41.80, +43.39]` pp) and **5.14x** paid upgrade conversion (CMH Stratified Odds Ratio = **6.12**, $p < 10^{-300}$).

## How to Run End-to-End

```bash
python src/generate_data.py
python src/run_sql_pipeline.py
python src/statistical_analysis.py
python src/build_dashboard.py
python -m unittest discover -s tests -v
```

Open `outputs/dashboard/index.html` in any browser to explore the interactive dashboard, or import `outputs/powerbi/*.csv` into Power BI Desktop using `powerbi/POWERBI_SETUP_AND_DAX.md`.
