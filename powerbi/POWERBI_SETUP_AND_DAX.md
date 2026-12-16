# Power BI Integration Guide & DAX Measures

The SQL pipeline (`src/run_sql_pipeline.py`) exports clean star-schema CSV tables into `outputs/powerbi/` ready for direct Power BI Desktop import (**Get Data → Text/CSV**).

## 1. Star-Schema Data Model

| Table | Role | Grain | Relationship Key |
| --- | --- | --- | --- |
| `dim_channel` | Dimension | 1 row per acquisition channel | `channel` (1:*) |
| `dim_platform` | Dimension | 1 row per platform/device | `platform` (1:*) |
| `fact_funnel_segmented` | Fact | `cohort_week × channel × platform × company_size` | `channel`, `platform` |
| `fact_cohort_retention` | Fact | `cohort_week × day_n` | Standalone / Date |
| `fact_segment_retention` | Fact | `channel × platform` (mature ≥30d cohorts) | `channel`, `platform` |
| `fact_revenue_leakage` | Fact | `channel × platform` | `channel`, `platform` |
| `fact_cohort_mix_shift` | Fact | `cohort_week × channel` | `channel` |

## 2. Production DAX Measures

```dax
Total Signups = SUM(fact_funnel_segmented[users_signup])

Total Activated = SUM(fact_funnel_segmented[users_activated])

Total Core Action = SUM(fact_funnel_segmented[users_core_action])

Total Upgraded = SUM(fact_funnel_segmented[users_upgraded])

Signup to Activation % =
DIVIDE([Total Activated], [Total Signups], 0)

Activation to Core % =
DIVIDE([Total Core Action], [Total Activated], 0)

Core to Upgrade % =
DIVIDE([Total Upgraded], [Total Core Action], 0)

Overall Paid Conversion % =
DIVIDE([Total Upgraded], [Total Signups], 0)

Active MRR (USD) = SUM(fact_funnel_segmented[total_mrr_usd])

Active ARR (USD) = [Active MRR (USD)] * 12

Leaked ARR at Desktop Parity =
SUM(fact_revenue_leakage[leaked_arr_usd])

Blended D30 Retention % =
DIVIDE(
    SUM(fact_segment_retention[d30_retained]),
    SUM(fact_segment_retention[mature_users]),
    0
)
```

## 3. Recommended Report Pages
1. **Executive Funnel & Leakage**: KPI cards, Funnel visual (`Signups → Activated → Core Action → Upgraded`), Channel & Platform slicers, and `Leaked ARR at Desktop Parity` bar chart.
2. **Cohort Retention Matrix**: Matrix visual with `cohort_week` on rows, `day_n` on columns, `retention_rate` formatted as `%` with conditional green fill.
3. **Mix-Shift & Growth Diagnostics**: Line + Stacked Column combo chart showing `channel_share` (`social_ads`) vs `d7_retention_rate` by `cohort_week`.
