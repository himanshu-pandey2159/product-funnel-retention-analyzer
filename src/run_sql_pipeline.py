"""Executes the analytical SQL pipeline against the SQLite warehouse.

Runs all queries in sql/, validates funnel and censoring invariants, and
exports clean analytical tables and Power BI star-schema CSVs.
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from typing import Dict

import pandas as pd

SQL_OUTPUT_MAP: Dict[str, str] = {
    "01_funnel_segmented.sql": "funnel_segmented.csv",
    "02_cohort_retention_curve.sql": "cohort_retention_curve.csv",
    "03_retention_by_segment.sql": "retention_by_segment.csv",
    "04_aha_moment_user_level.sql": "aha_moment_user_level.csv",
    "05_leakage_and_mix_shift.sql": "leakage_by_segment.csv",
    "06_cohort_mix_shift.sql": "cohort_mix_shift.csv",
}


def validate_outputs(results: Dict[str, pd.DataFrame]) -> None:
    """Assert core analytical invariants across SQL query outputs."""
    funnel = results["01_funnel_segmented.sql"]
    assert (funnel["users_signup"] >= funnel["users_activated"]).all(), "Funnel step 1->2 non-monotonic"
    assert (funnel["users_activated"] >= funnel["users_core_action"]).all(), "Funnel step 2->3 non-monotonic"
    assert (funnel["users_core_action"] >= funnel["users_upgraded"]).all(), "Funnel step 3->4 non-monotonic"

    ret = results["02_cohort_retention_curve.sql"]
    assert (ret["eligible_users"] >= ret["retained_users"]).all(), "Retained exceeds eligible"
    assert ((ret["retention_rate"] >= 0.0) & (ret["retention_rate"] <= 1.0)).all(), "Retention rate out of bounds"

    # Verify right-censoring actually excluded incomplete cohorts at Day 30
    d30 = ret[ret["day_n"] == 30]
    assert d30["cohort_week"].nunique() < ret["cohort_week"].nunique(), (
        "Expected recent cohorts to be censored at Day 30"
    )


def export_powerbi_star_schema(
    results: Dict[str, pd.DataFrame], powerbi_dir: Path
) -> None:
    """Create clean star-schema CSVs ready for direct Power BI Desktop import."""
    powerbi_dir.mkdir(parents=True, exist_ok=True)

    funnel = results["01_funnel_segmented.sql"].copy()
    funnel.to_csv(powerbi_dir / "fact_funnel_segmented.csv", index=False)

    ret_curve = results["02_cohort_retention_curve.sql"].copy()
    ret_curve.to_csv(powerbi_dir / "fact_cohort_retention.csv", index=False)

    ret_seg = results["03_retention_by_segment.sql"].copy()
    ret_seg.to_csv(powerbi_dir / "fact_segment_retention.csv", index=False)

    leakage = results["05_leakage_and_mix_shift.sql"].copy()
    leakage.to_csv(powerbi_dir / "fact_revenue_leakage.csv", index=False)

    mix_shift = results["06_cohort_mix_shift.sql"].copy()
    mix_shift.to_csv(powerbi_dir / "fact_cohort_mix_shift.csv", index=False)

    # Dimension tables for clean Power BI model relationships
    dim_channel = pd.DataFrame(
        {
            "channel": sorted(funnel["channel"].unique()),
            "channel_group": [
                "Paid" if c in ("paid_search", "social_ads") else "Organic / Partner"
                for c in sorted(funnel["channel"].unique())
            ],
        }
    )
    dim_channel.to_csv(powerbi_dir / "dim_channel.csv", index=False)

    dim_platform = pd.DataFrame(
        {
            "platform": sorted(funnel["platform"].unique()),
            "device_category": [
                "Desktop" if p == "web_desktop" else "Mobile"
                for p in sorted(funnel["platform"].unique())
            ],
        }
    )
    dim_platform.to_csv(powerbi_dir / "dim_platform.csv", index=False)


def run_pipeline(project_root: Path) -> Dict[str, pd.DataFrame]:
    db_path = project_root / "data" / "product_analytics.db"
    sql_dir = project_root / "sql"
    tables_dir = project_root / "outputs" / "tables"
    powerbi_dir = project_root / "outputs" / "powerbi"
    tables_dir.mkdir(parents=True, exist_ok=True)

    results: Dict[str, pd.DataFrame] = {}
    with sqlite3.connect(str(db_path)) as conn:
        for sql_file, out_csv in SQL_OUTPUT_MAP.items():
            t0 = time.perf_counter()
            query = (sql_dir / sql_file).read_text(encoding="utf-8")
            df = pd.read_sql_query(query, conn)
            elapsed = time.perf_counter() - t0
            df.to_csv(tables_dir / out_csv, index=False)
            results[sql_file] = df
            print(f"[SQL] {sql_file:<32} -> {len(df):>6,} rows ({elapsed:.2f}s)")

    validate_outputs(results)
    export_powerbi_star_schema(results, powerbi_dir)
    print("SQL pipeline validation passed and Power BI star-schema exports written.")
    return results


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    run_pipeline(project_root)


if __name__ == "__main__":
    main()
