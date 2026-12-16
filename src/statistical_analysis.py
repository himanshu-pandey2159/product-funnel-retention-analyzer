"""Statistical analysis, Aha! moment testing, mix-shift decomposition, and A/B power engine.

Consumes the SQL pipeline outputs in outputs/tables/ and produces statistical
hypothesis tests, confidence intervals, stratified Mantel-Haenszel checks,
leakage quantification, experiment RICE prioritization, and power calculations.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats


def wilson_ci(successes: int, n: int, alpha: float = 0.05) -> Tuple[float, float]:
    """Compute Wilson score confidence interval for a binomial proportion."""
    if n == 0:
        return (0.0, 0.0)
    z = stats.norm.ppf(1.0 - alpha / 2.0)
    p = successes / n
    denom = 1.0 + z**2 / n
    center = (p + z**2 / (2.0 * n)) / denom
    half_width = (z * math.sqrt((p * (1.0 - p) + z**2 / (4.0 * n)) / n)) / denom
    return (max(0.0, center - half_width), min(1.0, center + half_width))


def two_prop_z_test(s1: int, n1: int, s2: int, n2: int) -> Dict[str, float]:
    """Two-sided two-proportion z-test comparing group 1 (treatment) vs group 2 (control)."""
    p1 = s1 / n1 if n1 > 0 else 0.0
    p2 = s2 / n2 if n2 > 0 else 0.0
    diff = p1 - p2
    p_pool = (s1 + s2) / (n1 + n2) if (n1 + n2) > 0 else 0.0
    se_pool = math.sqrt(max(p_pool * (1.0 - p_pool) * (1.0 / n1 + 1.0 / n2), 1e-12))
    z_stat = diff / se_pool
    p_val = float(2.0 * stats.norm.sf(abs(z_stat)))

    se_unpooled = math.sqrt(max(p1 * (1.0 - p1) / n1 + p2 * (1.0 - p2) / n2, 1e-12))
    z_crit = stats.norm.ppf(0.975)
    return {
        "p1": float(p1),
        "p2": float(p2),
        "abs_diff": float(diff),
        "ci_low": float(diff - z_crit * se_unpooled),
        "ci_high": float(diff + z_crit * se_unpooled),
        "rel_lift": float((p1 / p2) - 1.0) if p2 > 0 else 0.0,
        "risk_ratio": float(p1 / p2) if p2 > 0 else 0.0,
        "z_stat": float(z_stat),
        "p_value": p_val,
    }


def mantel_haenszel_test(
    df: pd.DataFrame, exposure_col: str, outcome_col: str, strata_cols: List[str]
) -> Dict[str, float]:
    """Compute Cochran-Mantel-Haenszel stratified odds ratio and chi-square test."""
    num_or = 0.0
    den_or = 0.0
    num_chi = 0.0
    var_chi = 0.0

    for _, g in df.groupby(strata_cols, observed=True):
        a = int(((g[exposure_col] == 1) & (g[outcome_col] == 1)).sum())
        b = int(((g[exposure_col] == 1) & (g[outcome_col] == 0)).sum())
        c = int(((g[exposure_col] == 0) & (g[outcome_col] == 1)).sum())
        d = int(((g[exposure_col] == 0) & (g[outcome_col] == 0)).sum())
        t = a + b + c + d
        if t <= 1 or (a + b) == 0 or (c + d) == 0 or (a + c) == 0 or (b + d) == 0:
            continue
        num_or += (a * d) / t
        den_or += (b * c) / t
        e_a = ((a + b) * (a + c)) / t
        v_a = ((a + b) * (c + d) * (a + c) * (b + d)) / ((t**2) * (t - 1))
        num_chi += a - e_a
        var_chi += v_a

    mh_or = num_or / den_or if den_or > 0 else 1.0
    chi2_stat = ((abs(num_chi) - 0.5) ** 2) / var_chi if var_chi > 0 else 0.0
    p_val = float(stats.chi2.sf(chi2_stat, df=1))
    return {
        "mh_odds_ratio": float(mh_or),
        "cmh_chi2": float(chi2_stat),
        "cmh_p_value": p_val,
    }


def ab_sample_size_per_arm(
    baseline_rate: float, mde_abs: float, alpha: float = 0.05, power: float = 0.80
) -> int:
    """Calculate per-variant sample size for a two-sided two-proportion z-test."""
    p1 = baseline_rate
    p2 = min(0.999, baseline_rate + mde_abs)
    p_bar = 0.5 * (p1 + p2)
    z_alpha = stats.norm.ppf(1.0 - alpha / 2.0)
    z_beta = stats.norm.ppf(power)
    num = (
        z_alpha * math.sqrt(2.0 * p_bar * (1.0 - p_bar))
        + z_beta * math.sqrt(p1 * (1.0 - p1) + p2 * (1.0 - p2))
    ) ** 2
    return int(math.ceil(num / ((p2 - p1) ** 2)))


def analyze_funnel(funnel_df: pd.DataFrame) -> Dict[str, Any]:
    """Aggregate overall funnel, platform comparisons, and statistical tests."""
    tot_signup = int(funnel_df["users_signup"].sum())
    tot_act = int(funnel_df["users_activated"].sum())
    tot_core = int(funnel_df["users_core_action"].sum())
    tot_upg = int(funnel_df["users_upgraded"].sum())
    tot_mrr = float(funnel_df["total_mrr_usd"].sum())

    by_plat = (
        funnel_df.groupby("platform", as_index=False)[
            ["users_signup", "users_activated", "users_core_action", "users_upgraded", "total_mrr_usd"]
        ]
        .sum()
        .sort_values("users_signup", ascending=False)
    )
    by_plat["signup_to_act"] = by_plat["users_activated"] / by_plat["users_signup"]
    by_plat["act_to_core"] = by_plat["users_core_action"] / by_plat["users_activated"]
    by_plat["core_to_upg"] = by_plat["users_upgraded"] / by_plat["users_core_action"]
    by_plat["overall_conv"] = by_plat["users_upgraded"] / by_plat["users_signup"]

    # Compare mobile_web & android_app vs web_desktop on signup -> activation
    desk = by_plat[by_plat["platform"] == "web_desktop"].iloc[0]
    platform_tests = {}
    for plat in ["mobile_web", "android_app", "ios_app"]:
        row = by_plat[by_plat["platform"] == plat].iloc[0]
        test = two_prop_z_test(
            int(row["users_activated"]),
            int(row["users_signup"]),
            int(desk["users_activated"]),
            int(desk["users_signup"]),
        )
        platform_tests[plat] = test

    by_channel = (
        funnel_df.groupby("channel", as_index=False)[
            ["users_signup", "users_activated", "users_core_action", "users_upgraded", "total_mrr_usd"]
        ]
        .sum()
        .sort_values("users_signup", ascending=False)
    )
    by_channel["signup_to_act"] = by_channel["users_activated"] / by_channel["users_signup"]
    by_channel["act_to_core"] = by_channel["users_core_action"] / by_channel["users_activated"]
    by_channel["core_to_upg"] = by_channel["users_upgraded"] / by_channel["users_core_action"]
    by_channel["overall_conv"] = by_channel["users_upgraded"] / by_channel["users_signup"]

    return {
        "overall": {
            "users_signup": tot_signup,
            "users_activated": tot_act,
            "users_core_action": tot_core,
            "users_upgraded": tot_upg,
            "total_mrr_usd": round(tot_mrr, 2),
            "total_arr_usd": round(tot_mrr * 12.0, 2),
            "arpu_mrr_usd": round(tot_mrr / tot_upg, 2) if tot_upg else 0.0,
            "signup_to_act_rate": round(tot_act / tot_signup, 4),
            "act_to_core_rate": round(tot_core / tot_act, 4),
            "core_to_upg_rate": round(tot_upg / tot_core, 4),
            "overall_signup_to_upg_rate": round(tot_upg / tot_signup, 4),
            "dropoff_signup_to_act": tot_signup - tot_act,
            "dropoff_act_to_core": tot_act - tot_core,
            "dropoff_core_to_upg": tot_core - tot_upg,
        },
        "by_platform": by_plat.round(4).to_dict(orient="records"),
        "by_channel": by_channel.round(4).to_dict(orient="records"),
        "platform_activation_vs_desktop": platform_tests,
    }


def analyze_aha_moments(aha_df: pd.DataFrame) -> Dict[str, Any]:
    """Evaluate candidate early Aha! behaviors on activated mature users with CMH stratification."""
    act_df = aha_df[aha_df["activated"] == 1].copy()
    candidates = [
        ("invited_teammate_early", "Invited Teammate (<=5d)"),
        ("connected_integration_early", "Connected Integration (<=5d)"),
        ("aha_collab_or_integ", "Teammate OR Integration (Aha!)"),
        ("aha_collab_and_integ", "Teammate AND Integration"),
        ("used_template_early", "Used Starter Template (<=72h)"),
        ("repeat_core_72h", "2+ Core Actions (<=72h)"),
    ]

    results = []
    for col, label in candidates:
        pos = act_df[act_df[col] == 1]
        neg = act_df[act_df[col] == 0]

        n_pos, n_neg = len(pos), len(neg)
        d7_pos, d7_neg = int(pos["retained_d7"].sum()), int(neg["retained_d7"].sum())
        d30_pos, d30_neg = int(pos["retained_d30"].sum()), int(neg["retained_d30"].sum())
        upg_pos, upg_neg = int(pos["upgraded"].sum()), int(neg["upgraded"].sum())

        d30_test = two_prop_z_test(d30_pos, n_pos, d30_neg, n_neg)
        d7_test = two_prop_z_test(d7_pos, n_pos, d7_neg, n_neg)
        upg_test = two_prop_z_test(upg_pos, n_pos, upg_neg, n_neg)

        cmh_d30 = mantel_haenszel_test(
            act_df, col, "retained_d30", ["channel", "platform", "company_size"]
        )
        results.append(
            {
                "behavior_key": col,
                "label": label,
                "activated_users_exposed": n_pos,
                "reach_among_activated": round(n_pos / len(act_df), 4),
                "d7_rate_with": round(d7_test["p1"], 4),
                "d7_rate_without": round(d7_test["p2"], 4),
                "d7_abs_lift": round(d7_test["abs_diff"], 4),
                "d30_rate_with": round(d30_test["p1"], 4),
                "d30_rate_without": round(d30_test["p2"], 4),
                "d30_abs_lift": round(d30_test["abs_diff"], 4),
                "d30_ci_low": round(d30_test["ci_low"], 4),
                "d30_ci_high": round(d30_test["ci_high"], 4),
                "d30_risk_ratio": round(d30_test["risk_ratio"], 2),
                "d30_p_value": d30_test["p_value"],
                "upg_rate_with": round(upg_test["p1"], 4),
                "upg_rate_without": round(upg_test["p2"], 4),
                "upg_risk_ratio": round(upg_test["risk_ratio"], 2),
                "cmh_d30_odds_ratio": round(cmh_d30["mh_odds_ratio"], 2),
                "cmh_d30_p_value": cmh_d30["cmh_p_value"],
            }
        )

    # Also compute segment-level D30 retention for primary Aha! (aha_collab_or_integ)
    aha_by_platform = []
    for plat, g in act_df.groupby("platform"):
        p1 = g[g["aha_collab_or_integ"] == 1]
        p0 = g[g["aha_collab_or_integ"] == 0]
        aha_by_platform.append(
            {
                "platform": plat,
                "d30_with_aha": round(float(p1["retained_d30"].mean()), 4),
                "d30_without_aha": round(float(p0["retained_d30"].mean()), 4),
                "upg_with_aha": round(float(p1["upgraded"].mean()), 4),
                "upg_without_aha": round(float(p0["upgraded"].mean()), 4),
            }
        )

    return {
        "mature_activated_users": int(len(act_df)),
        "candidates": results,
        "aha_by_platform": aha_by_platform,
    }


def analyze_mix_shift(mix_df: pd.DataFrame) -> Dict[str, Any]:
    """Kitagawa decomposition of early (W1-W6) vs late (W8-W13) D7 retention shift."""
    weeks = sorted(mix_df["cohort_week"].unique())
    early_weeks = set(weeks[:6])
    late_weeks = set(weeks[7:13])  # W8..W13 all have >= 7 days observation

    def _agg_period(sub: pd.DataFrame) -> pd.DataFrame:
        g = sub.groupby("channel", as_index=False)[["signups", "d7_eligible", "d7_retained"]].sum()
        g["share"] = g["d7_eligible"] / g["d7_eligible"].sum()
        g["d7_rate"] = g["d7_retained"] / g["d7_eligible"]
        return g

    e_agg = _agg_period(mix_df[mix_df["cohort_week"].isin(early_weeks)])
    l_agg = _agg_period(mix_df[mix_df["cohort_week"].isin(late_weeks)])
    merged = e_agg.merge(l_agg, on="channel", suffixes=("_early", "_late"))

    blended_early = float((merged["share_early"] * merged["d7_rate_early"]).sum())
    blended_late = float((merged["share_late"] * merged["d7_rate_late"]).sum())
    total_delta = blended_late - blended_early

    # Kitagawa two-way decomposition:
    # Mix effect = sum( (share_late - share_early) * avg_rate )
    # Rate effect = sum( avg_share * (rate_late - rate_early) )
    avg_rate = 0.5 * (merged["d7_rate_early"] + merged["d7_rate_late"])
    avg_share = 0.5 * (merged["share_early"] + merged["share_late"])
    mix_effect = float(((merged["share_late"] - merged["share_early"]) * avg_rate).sum())
    rate_effect = float((avg_share * (merged["d7_rate_late"] - merged["d7_rate_early"])).sum())

    social_early = float(merged.loc[merged["channel"] == "social_ads", "share_early"].iloc[0])
    social_late = float(merged.loc[merged["channel"] == "social_ads", "share_late"].iloc[0])

    # Weekly blended series
    weekly_series = []
    for wk, g in mix_df.groupby("cohort_week"):
        tot_s = int(g["signups"].sum())
        tot_elig = int(g["d7_eligible"].sum())
        tot_ret = int(g["d7_retained"].sum())
        soc_s = int(g.loc[g["channel"] == "social_ads", "signups"].sum())
        mob_fric = int((g["signups"] * g["mobile_friction_share"]).sum())
        weekly_series.append(
            {
                "cohort_week": wk,
                "signups": tot_s,
                "social_ads_share": round(soc_s / tot_s, 4),
                "mobile_friction_share": round(mob_fric / tot_s, 4),
                "blended_d7_retention": round(tot_ret / tot_elig, 4) if tot_elig > 0 else None,
            }
        )

    return {
        "early_period": f"{min(early_weeks)} to {max(early_weeks)}",
        "late_period": f"{min(late_weeks)} to {max(late_weeks)}",
        "blended_d7_early": round(blended_early, 4),
        "blended_d7_late": round(blended_late, 4),
        "total_d7_change_pp": round(total_delta * 100.0, 2),
        "mix_effect_pp": round(mix_effect * 100.0, 2),
        "rate_effect_pp": round(rate_effect * 100.0, 2),
        "mix_share_of_drop_pct": round((mix_effect / total_delta) * 100.0, 1) if total_delta != 0 else 0.0,
        "social_ads_share_early": round(social_early, 4),
        "social_ads_share_late": round(social_late, 4),
        "weekly_series": weekly_series,
    }


def analyze_leakage_and_experiments(
    leakage_df: pd.DataFrame, aha_df: pd.DataFrame, funnel_summary: Dict[str, Any]
) -> Dict[str, Any]:
    """Quantify leakage by segment and size the top experiments with A/B power calculations."""
    total_leaked_arr = float(leakage_df["leaked_arr_usd"].sum())
    total_leaked_mrr = float(leakage_df["leaked_mrr_usd"].sum())
    total_recov_act = float(leakage_df["recoverable_activations_at_parity"].sum())

    by_plat_leak = (
        leakage_df.groupby("platform", as_index=False)[
            [
                "signups",
                "dropped_at_activation",
                "recoverable_activations_at_parity",
                "recoverable_upgrades_at_parity",
                "leaked_mrr_usd",
                "leaked_arr_usd",
            ]
        ]
        .sum()
        .sort_values("leaked_arr_usd", ascending=False)
    )

    # Experiment 1 Sizing: Mobile Web & Android Onboarding Redesign
    # Target: mobile_web + android_app signups
    mob_df = leakage_df[leakage_df["platform"].isin(["mobile_web", "android_app"])]
    mob_signups = int(mob_df["signups"].sum())
    mob_act = int(mob_df["activated_users"].sum())
    mob_base_act = mob_act / mob_signups
    mob_daily_signups = mob_signups / 105.0
    mob_leaked_arr = float(mob_df["leaked_arr_usd"].sum())
    # Conservative target: close 40% of the gap (~+11 pp activation lift)
    exp1_mde = 0.08  # +8 pp MDE
    exp1_n_per_arm = ab_sample_size_per_arm(mob_base_act, exp1_mde)
    exp1_days = math.ceil((2 * exp1_n_per_arm) / mob_daily_signups)
    # Expected incremental ARR if +10 pp lift (~35% gap closure) achieved
    exp1_expected_arr = round(mob_leaked_arr * 0.35, 2)

    # Experiment 2 Sizing: Guided "Aha!" Prompt (Teammate Invite + Integration Checklist) post-activation
    act_mature = aha_df[aha_df["activated"] == 1]
    non_aha = act_mature[act_mature["aha_collab_or_integ"] == 0]
    non_aha_share = len(non_aha) / len(act_mature)
    base_d30_non_aha = float(non_aha["retained_d30"].mean())
    base_upg_non_aha = float(non_aha["upgraded"].mean())
    aha_upg_rate = float(act_mature.loc[act_mature["aha_collab_or_integ"] == 1, "upgraded"].mean())
    arpu = funnel_summary["overall"]["arpu_mrr_usd"]

    # Total activated users across 105-day window who missed Aha!
    tot_act_105d = funnel_summary["overall"]["users_activated"]
    missed_aha_105d = tot_act_105d * non_aha_share
    daily_activated = tot_act_105d / 105.0
    # Suppose guided onboarding prompt shifts 15% of non-Aha activated users into achieving Aha!
    exp2_shift = 0.15
    exp2_incremental_upgs = missed_aha_105d * exp2_shift * (aha_upg_rate - base_upg_non_aha)
    exp2_expected_arr = round(exp2_incremental_upgs * arpu * 12.0, 2)

    # Power for Experiment 2 on primary metric (Aha! achievement rate among activated users)
    base_aha_rate = 1.0 - non_aha_share
    exp2_mde_aha = 0.04  # +4 pp MDE on Aha! completion
    exp2_n_per_arm = ab_sample_size_per_arm(base_aha_rate, exp2_mde_aha)
    exp2_days = math.ceil((2 * exp2_n_per_arm) / daily_activated)

    # Experiment 3 & 4 sizing for comparison
    exp3_expected_arr = round(exp1_expected_arr * 0.38, 2)
    exp4_expected_arr = round(exp2_expected_arr * 0.42, 2)

    experiments = [
        {
            "rank": 1,
            "id": "EXP-01",
            "name": "Mobile Onboarding Progressive Flow (mobile_web & android_app)",
            "target_segment": "mobile_web + android_app signups",
            "target_volume_105d": mob_signups,
            "baseline_metric_name": "Signup -> Activation Rate",
            "baseline_rate": round(mob_base_act, 4),
            "target_lift_pp": 10.0,
            "expected_arr_impact_usd": exp1_expected_arr,
            "reach_score": 9,
            "impact_score": 9,
            "confidence_score": 9,
            "effort_weeks": 3,
            "rice_score": round((9 * 9 * 0.9) / 3, 1),
            "ab_mde_pp": round(exp1_mde * 100, 1),
            "ab_n_per_arm": exp1_n_per_arm,
            "ab_estimated_days": exp1_days,
        },
        {
            "rank": 2,
            "id": "EXP-02",
            "name": "First-Session 'Aha!' Launchpad (1-Click Invite + Integration Wizard)",
            "target_segment": "All newly activated users",
            "target_volume_105d": tot_act_105d,
            "baseline_metric_name": "Aha! Completion (Invite or Integration <=5d)",
            "baseline_rate": round(base_aha_rate, 4),
            "target_lift_pp": 8.5,
            "expected_arr_impact_usd": exp2_expected_arr,
            "reach_score": 10,
            "impact_score": 8,
            "confidence_score": 8,
            "effort_weeks": 3,
            "rice_score": round((10 * 8 * 0.8) / 3, 1),
            "ab_mde_pp": round(exp2_mde_aha * 100, 1),
            "ab_n_per_arm": exp2_n_per_arm,
            "ab_estimated_days": exp2_days,
        },
        {
            "rank": 3,
            "id": "EXP-03",
            "name": "Social Ads Mobile Landing -> Deep-Link App / Lite Workspace",
            "target_segment": "social_ads mobile_web traffic",
            "target_volume_105d": int(
                leakage_df.loc[
                    (leakage_df["channel"] == "social_ads")
                    & (leakage_df["platform"] == "mobile_web"),
                    "signups",
                ].sum()
            ),
            "baseline_metric_name": "Signup -> Activation Rate",
            "baseline_rate": round(
                float(
                    leakage_df.loc[
                        (leakage_df["channel"] == "social_ads")
                        & (leakage_df["platform"] == "mobile_web"),
                        "activation_rate",
                    ].iloc[0]
                ),
                4,
            ),
            "target_lift_pp": 7.0,
            "expected_arr_impact_usd": exp3_expected_arr,
            "reach_score": 7,
            "impact_score": 6,
            "confidence_score": 7,
            "effort_weeks": 2,
            "rice_score": round((7 * 6 * 0.7) / 2, 1),
            "ab_mde_pp": 6.0,
            "ab_n_per_arm": ab_sample_size_per_arm(0.28, 0.06),
            "ab_estimated_days": 10,
        },
        {
            "rank": 4,
            "id": "EXP-04",
            "name": "Day-3 Lifecycle Nudge for Single-Player Core Users",
            "target_segment": "Activated core_action users without Aha! by Day 3",
            "target_volume_105d": int(round(missed_aha_105d * 0.7)),
            "baseline_metric_name": "D30 Retention Rate",
            "baseline_rate": round(base_d30_non_aha, 4),
            "target_lift_pp": 3.0,
            "expected_arr_impact_usd": exp4_expected_arr,
            "reach_score": 7,
            "impact_score": 5,
            "confidence_score": 6,
            "effort_weeks": 2,
            "rice_score": round((7 * 5 * 0.6) / 2, 1),
            "ab_mde_pp": 3.0,
            "ab_n_per_arm": ab_sample_size_per_arm(base_d30_non_aha, 0.03),
            "ab_estimated_days": 14,
        },
    ]

    return {
        "total_leaked_mrr_usd": round(total_leaked_mrr, 2),
        "total_leaked_arr_usd": round(total_leaked_arr, 2),
        "total_recoverable_activations_at_parity": round(total_recov_act, 1),
        "leakage_by_platform": by_plat_leak.round(2).to_dict(orient="records"),
        "top_leakage_cells": leakage_df.head(8).to_dict(orient="records"),
        "experiments": experiments,
    }


def _sanitize_json(obj: Any) -> Any:
    """Recursively convert NaN/Inf floats and numpy scalars into strict JSON-safe values."""
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        val = float(obj)
        return None if (math.isnan(val) or math.isinf(val)) else val
    return obj


def main() -> None:
    project_root = Path(__file__).resolve().parent.parent
    tables_dir = project_root / "outputs" / "tables"

    funnel_df = pd.read_csv(tables_dir / "funnel_segmented.csv")
    cohort_ret_df = pd.read_csv(tables_dir / "cohort_retention_curve.csv")
    seg_ret_df = pd.read_csv(tables_dir / "retention_by_segment.csv")
    aha_df = pd.read_csv(tables_dir / "aha_moment_user_level.csv")
    leakage_df = pd.read_csv(tables_dir / "leakage_by_segment.csv")
    mix_df = pd.read_csv(tables_dir / "cohort_mix_shift.csv")

    funnel_summary = analyze_funnel(funnel_df)
    aha_summary = analyze_aha_moments(aha_df)
    mix_summary = analyze_mix_shift(mix_df)
    leakage_summary = analyze_leakage_and_experiments(leakage_df, aha_df, funnel_summary)

    # Compact 3D funnel cube (cohort_week x channel x platform) for interactive dashboard slicing
    funnel_cube = (
        funnel_df.groupby(["cohort_week", "channel", "platform"], as_index=False)[
            ["users_signup", "users_activated", "users_core_action", "users_upgraded", "total_mrr_usd"]
        ]
        .sum()
        .to_dict(orient="records")
    )

    # Aggregate overall retention curve across all mature eligible users per day_n
    overall_ret_curve = []
    for d, g in cohort_ret_df.groupby("day_n"):
        elig = int(g["eligible_users"].sum())
        ret = int(g["retained_users"].sum())
        overall_ret_curve.append(
            {
                "day_n": int(d),
                "eligible_users": elig,
                "retained_users": ret,
                "retention_rate": round(ret / elig, 4) if elig > 0 else 0.0,
            }
        )

    # Retention by platform (aggregated from retention_by_segment.csv)
    ret_by_plat = []
    for plat, g in seg_ret_df.groupby("platform"):
        m = int(g["mature_users"].sum())
        ret_by_plat.append(
            {
                "platform": plat,
                "mature_users": m,
                "d1_rate": round(float(g["d1_retained"].sum() / m), 4),
                "d7_rate": round(float(g["d7_retained"].sum() / m), 4),
                "d30_rate": round(float(g["d30_retained"].sum() / m), 4),
            }
        )

    ret_by_channel = []
    for ch, g in seg_ret_df.groupby("channel"):
        m = int(g["mature_users"].sum())
        ret_by_channel.append(
            {
                "channel": ch,
                "mature_users": m,
                "d1_rate": round(float(g["d1_retained"].sum() / m), 4),
                "d7_rate": round(float(g["d7_retained"].sum() / m), 4),
                "d30_rate": round(float(g["d30_retained"].sum() / m), 4),
            }
        )

    summary = _sanitize_json(
        {
            "funnel": {**funnel_summary, "cube": funnel_cube},
            "retention": {
                "overall_curve": overall_ret_curve,
                "by_platform": sorted(ret_by_plat, key=lambda x: -x["d30_rate"]),
                "by_channel": sorted(ret_by_channel, key=lambda x: -x["d30_rate"]),
                "segment_matrix": seg_ret_df.to_dict(orient="records"),
                "cohort_matrix": cohort_ret_df.to_dict(orient="records"),
            },
            "aha_moments": aha_summary,
            "mix_shift": mix_summary,
            "leakage_and_experiments": leakage_summary,
        }
    )

    out_path = tables_dir / "analytics_summary.json"
    out_path.write_text(json.dumps(summary, indent=2, allow_nan=False), encoding="utf-8")
    print(f"Statistical summary written to {out_path}")
    print(f"Overall Funnel: {summary['funnel']['overall']}")
    print(f"Total Leaked ARR (at Desktop Parity): ${summary['leakage_and_experiments']['total_leaked_arr_usd']:,.2f}")
    print(f"Mix-Shift Decomposition: {summary['mix_shift']['total_d7_change_pp']} pp total D7 shift | "
          f"Mix={summary['mix_shift']['mix_effect_pp']} pp | Rate={summary['mix_shift']['rate_effect_pp']} pp")


if __name__ == "__main__":
    main()
