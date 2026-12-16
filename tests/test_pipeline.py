"""Automated verification tests for the Product Funnel & User Retention Analyzer."""

from __future__ import annotations

import json
import sqlite3
import unittest
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class TestProductFunnelRetentionPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.db_path = PROJECT_ROOT / "data" / "product_analytics.db"
        cls.tables_dir = PROJECT_ROOT / "outputs" / "tables"
        cls.powerbi_dir = PROJECT_ROOT / "outputs" / "powerbi"
        cls.summary = json.loads(
            (cls.tables_dir / "analytics_summary.json").read_text(encoding="utf-8")
        )

    def test_database_scale_and_tables(self) -> None:
        self.assertTrue(self.db_path.exists())
        with sqlite3.connect(str(self.db_path)) as conn:
            users_cnt = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            events_cnt = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            tx_cnt = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        self.assertEqual(users_cnt, 100_000)
        self.assertGreater(events_cnt, 500_000)
        self.assertGreater(tx_cnt, 10_000)

    def test_funnel_monotonicity(self) -> None:
        funnel_df = pd.read_csv(self.tables_dir / "funnel_segmented.csv")
        self.assertEqual(int(funnel_df["users_signup"].sum()), 100_000)
        self.assertTrue((funnel_df["users_signup"] >= funnel_df["users_activated"]).all())
        self.assertTrue((funnel_df["users_activated"] >= funnel_df["users_core_action"]).all())
        self.assertTrue((funnel_df["users_core_action"] >= funnel_df["users_upgraded"]).all())

    def test_cohort_retention_censoring_and_bounds(self) -> None:
        ret_df = pd.read_csv(self.tables_dir / "cohort_retention_curve.csv")
        self.assertTrue((ret_df["eligible_users"] >= ret_df["retained_users"]).all())
        self.assertTrue(((ret_df["retention_rate"] >= 0) & (ret_df["retention_rate"] <= 1)).all())
        all_cohorts = set(ret_df["cohort_week"].unique())
        d30_cohorts = set(ret_df.loc[ret_df["day_n"] == 30, "cohort_week"].unique())
        # Most recent cohorts must be excluded from Day 30 due to right-censoring
        self.assertLess(len(d30_cohorts), len(all_cohorts))

    def test_aha_statistical_significance(self) -> None:
        cands = {c["behavior_key"]: c for c in self.summary["aha_moments"]["candidates"]}
        aha = cands["aha_collab_or_integ"]
        self.assertGreater(aha["d30_abs_lift"], 0.30)
        self.assertGreater(aha["upg_risk_ratio"], 3.0)
        self.assertGreater(aha["cmh_d30_odds_ratio"], 4.0)
        self.assertLess(aha["cmh_d30_p_value"], 1e-10)

    def test_mix_shift_decomposition_adds_up(self) -> None:
        mx = self.summary["mix_shift"]
        reconstructed = round(mx["mix_effect_pp"] + mx["rate_effect_pp"], 2)
        self.assertAlmostEqual(reconstructed, mx["total_d7_change_pp"], places=1)
        self.assertGreater(mx["mix_share_of_drop_pct"], 50.0)

    def test_dashboard_and_powerbi_outputs_exist(self) -> None:
        html_path = PROJECT_ROOT / "outputs" / "dashboard" / "index.html"
        self.assertTrue(html_path.exists())
        html_text = html_path.read_text(encoding="utf-8")
        self.assertNotIn("__ANALYTICS_JSON__", html_text)
        self.assertIn("FlowPulse", html_text)

        for fname in [
            "fact_funnel_segmented.csv",
            "fact_cohort_retention.csv",
            "fact_segment_retention.csv",
            "fact_revenue_leakage.csv",
            "fact_cohort_mix_shift.csv",
            "dim_channel.csv",
            "dim_platform.csv",
        ]:
            self.assertTrue((self.powerbi_dir / fname).exists(), f"Missing {fname}")


if __name__ == "__main__":
    unittest.main()
