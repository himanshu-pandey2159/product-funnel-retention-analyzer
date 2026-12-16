"""Synthetic multi-event clickstream and transaction generator for FlowPulse (SaaS).

Generates realistic user cohorts, multi-step funnel progression, behavioral "Aha!"
signals, multi-day retention activity logs, and subscription transactions, then
loads them into an analytical SQLite database.
"""

from __future__ import annotations

import os
import sqlite3
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

SEED = 42
N_USERS = 100_000
START_DATE = pd.Timestamp("2026-08-03")  # Monday
SIGNUP_DAYS = 105  # 15 weeks: 2026-08-03 through 2026-11-15
OBS_END_DATE = pd.Timestamp("2026-11-30 23:59:59")

CHANNELS = np.array(["organic_search", "paid_search", "social_ads", "referral", "partner_launch"])
PLATFORMS = np.array(["web_desktop", "mobile_web", "ios_app", "android_app"])
COUNTRIES = np.array(["US", "EU", "APAC", "LATAM"])
COMPANY_SIZES = np.array(["solo", "smb", "mid_market"])

PLANS = {
    "pro_monthly": 29.0,
    "team_monthly": 99.0,
    "business_monthly": 249.0,
}


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(x, -20.0, 20.0)))


def generate_users(rng: np.random.Generator) -> pd.DataFrame:
    """Generate 100k user profiles with realistic channel mix-shift over time."""
    user_ids = np.array([f"u_{i:06d}" for i in range(1, N_USERS + 1)])

    # Non-uniform daily signups with mild weekly seasonality and a social_ads push in weeks 8-15
    day_offsets = rng.integers(0, SIGNUP_DAYS, size=N_USERS)
    week_idx = day_offsets // 7

    # Channel mix shifts toward social_ads starting week 7 (classic growth campaign mix-shift)
    channels = np.empty(N_USERS, dtype=object)
    early_mask = week_idx < 7
    late_mask = ~early_mask

    early_probs = [0.34, 0.24, 0.16, 0.16, 0.10]
    late_probs = [0.24, 0.20, 0.36, 0.12, 0.08]
    channels[early_mask] = rng.choice(CHANNELS, size=early_mask.sum(), p=early_probs)
    channels[late_mask] = rng.choice(CHANNELS, size=late_mask.sum(), p=late_probs)

    # Platform depends heavily on acquisition channel (social_ads skews mobile_web/android)
    platforms = np.empty(N_USERS, dtype=object)
    platform_probs_by_channel: Dict[str, list[float]] = {
        "organic_search": [0.64, 0.16, 0.12, 0.08],
        "paid_search": [0.58, 0.20, 0.12, 0.10],
        "social_ads": [0.20, 0.46, 0.16, 0.18],
        "referral": [0.56, 0.18, 0.16, 0.10],
        "partner_launch": [0.70, 0.12, 0.11, 0.07],
    }
    for ch, probs in platform_probs_by_channel.items():
        m = channels == ch
        platforms[m] = rng.choice(PLATFORMS, size=m.sum(), p=probs)

    countries = rng.choice(COUNTRIES, size=N_USERS, p=[0.44, 0.28, 0.18, 0.10])

    # Company size correlates with channel (referral & partner_launch have higher B2B share)
    company_sizes = np.empty(N_USERS, dtype=object)
    size_probs_by_channel = {
        "organic_search": [0.46, 0.38, 0.16],
        "paid_search": [0.40, 0.40, 0.20],
        "social_ads": [0.68, 0.25, 0.07],
        "referral": [0.34, 0.44, 0.22],
        "partner_launch": [0.28, 0.44, 0.28],
    }
    for ch, probs in size_probs_by_channel.items():
        m = channels == ch
        company_sizes[m] = rng.choice(COMPANY_SIZES, size=m.sum(), p=probs)

    # Realistic signup timestamps (seconds within day, slight business-hour peak)
    sec_of_day = np.clip(
        rng.normal(loc=14 * 3600, scale=4.5 * 3600, size=N_USERS), 0, 86399
    ).astype(int)
    signup_ts = (
        START_DATE
        + pd.to_timedelta(day_offsets, unit="D")
        + pd.to_timedelta(sec_of_day, unit="s")
    )
    cohort_week = signup_ts.to_period("W-SUN").start_time.strftime("%Y-%m-%d")

    return pd.DataFrame(
        {
            "user_id": user_ids,
            "signup_ts": signup_ts,
            "signup_date": signup_ts.strftime("%Y-%m-%d"),
            "cohort_week": cohort_week,
            "channel": channels,
            "platform": platforms,
            "country": countries,
            "company_size": company_sizes,
        }
    )


def simulate_funnel_and_events(
    users: pd.DataFrame, rng: np.random.Generator
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Simulate ordered funnel steps, early Aha! behaviors, multi-day retention, and billing."""
    n = len(users)
    ch = users["channel"].to_numpy()
    pl = users["platform"].to_numpy()
    sz = users["company_size"].to_numpy()
    signup_ns = users["signup_ts"].to_numpy().astype("datetime64[s]")

    # Latent user intent score (unobserved propensity that correlates weakly with segments)
    intent = rng.normal(0.0, 0.7, size=n)

    # --- STEP 1 -> 2: signup -> activation ---
    # Key product bottleneck: mobile_web (-1.35 logit) and android_app (-0.85 logit)
    # suffer high onboarding friction compared to web_desktop.
    act_logit = np.full(n, 0.65) + 0.35 * intent
    act_logit += np.where(pl == "web_desktop", 0.30, 0.0)
    act_logit += np.where(pl == "mobile_web", -1.35, 0.0)
    act_logit += np.where(pl == "android_app", -0.85, 0.0)
    act_logit += np.where(pl == "ios_app", -0.25, 0.0)
    act_logit += np.where(ch == "referral", 0.35, 0.0)
    act_logit += np.where(ch == "social_ads", -0.30, 0.0)
    act_logit += np.where(sz == "mid_market", 0.25, 0.0)

    p_activate = _sigmoid(act_logit)
    activated = rng.random(n) < p_activate

    # Time from signup to activation: median ~8 min on desktop, ~25 min on mobile
    act_delay_sec = np.where(
        pl == "web_desktop",
        rng.lognormal(mean=6.0, sigma=1.1, size=n),
        rng.lognormal(mean=7.1, sigma=1.2, size=n),
    ).astype(np.int64)
    act_delay_sec = np.clip(act_delay_sec, 45, 7 * 86400)
    act_ts = signup_ns + act_delay_sec.astype("timedelta64[s]")

    # --- STEP 2 -> 3: activation -> core_action ---
    core_logit = np.full(n, 0.85) + 0.40 * intent
    core_logit += np.where(pl == "web_desktop", 0.25, 0.0)
    core_logit += np.where(pl == "mobile_web", -0.55, 0.0)
    core_logit += np.where(sz == "mid_market", 0.30, 0.0)
    core_logit += np.where(sz == "solo", -0.20, 0.0)
    p_core = _sigmoid(core_logit)
    did_core = activated & (rng.random(n) < p_core)

    core_delay_sec = np.clip(rng.lognormal(mean=7.6, sigma=1.3, size=n), 60, 10 * 86400).astype(
        np.int64
    )
    core_ts = act_ts + core_delay_sec.astype("timedelta64[s]")

    # --- Early Behavioral Signals within 48h/72h (candidate Aha! triggers) ---
    # 1) invited_teammate (within 48h): strong collaborative Aha! signal
    invite_logit = -1.15 + 0.35 * intent + np.where(sz == "mid_market", 0.90, 0.0)
    invite_logit += np.where(sz == "smb", 0.45, 0.0)
    invite_logit += np.where(pl == "mobile_web", -0.60, 0.0)
    invited_48h = did_core & (rng.random(n) < _sigmoid(invite_logit))
    invite_ts = core_ts + np.clip(rng.lognormal(mean=8.2, sigma=1.1, size=n), 120, 48 * 3600).astype(
        "timedelta64[s]"
    )

    # 2) connected_integration (within 72h): workflow lock-in signal
    integ_logit = -1.05 + 0.35 * intent + np.where(pl == "web_desktop", 0.45, 0.0)
    integ_logit += np.where(ch == "partner_launch", 0.40, 0.0)
    connected_72h = did_core & (rng.random(n) < _sigmoid(integ_logit))
    integ_ts = core_ts + np.clip(rng.lognormal(mean=8.5, sigma=1.2, size=n), 180, 72 * 3600).astype(
        "timedelta64[s]"
    )

    # 3) used_template (within 48h): mild/moderate signal
    template_48h = did_core & (rng.random(n) < _sigmoid(-0.10 + 0.25 * intent))
    template_ts = act_ts + np.clip(rng.lognormal(mean=6.8, sigma=1.0, size=n), 60, 48 * 3600).astype(
        "timedelta64[s]"
    )

    # True "Aha!" milestone: invited_teammate OR connected_integration early
    # (Especially strong when both or either occurs within first 48-72h)
    aha_achieved = invited_48h | connected_72h

    # --- STEP 3 -> 4: core_action -> purchase_upgrade ---
    upg_logit = np.full(n, -2.15) + 0.45 * intent
    upg_logit += np.where(invited_48h, 1.15, 0.0)
    upg_logit += np.where(connected_72h, 0.95, 0.0)
    upg_logit += np.where(template_48h, 0.25, 0.0)
    upg_logit += np.where(sz == "mid_market", 0.85, 0.0)
    upg_logit += np.where(sz == "smb", 0.40, 0.0)
    upg_logit += np.where(ch == "referral", 0.30, 0.0)
    upg_logit += np.where(pl == "mobile_web", -0.35, 0.0)

    upgraded = did_core & (rng.random(n) < _sigmoid(upg_logit))
    upg_delay_sec = np.clip(
        rng.lognormal(mean=11.7, sigma=1.1, size=n), 3600, 28 * 86400
    ).astype(np.int64)
    upg_ts = core_ts + upg_delay_sec.astype("timedelta64[s]")

    # Plan assignment for upgraders
    plan_names = np.empty(n, dtype=object)
    plan_amounts = np.zeros(n, dtype=float)
    for size_val, probs in {
        "solo": [0.85, 0.13, 0.02],
        "smb": [0.35, 0.52, 0.13],
        "mid_market": [0.12, 0.48, 0.40],
    }.items():
        m = upgraded & (sz == size_val)
        chosen = rng.choice(list(PLANS.keys()), size=m.sum(), p=probs)
        plan_names[m] = chosen
        plan_amounts[m] = np.array([PLANS[p] for p in chosen])

    # --- Multi-day Retention Activity Simulation (Days 1..35) ---
    # Retention probabilities strongly driven by Aha! behavior + activation + platform
    # Base D1 / D7 / D30 retention probabilities
    obs_end_s = np.datetime64(OBS_END_DATE.to_datetime64(), "s")

    # Build event chunks as lists of DataFrames then concatenate once
    event_frames = []
    u_ids = users["user_id"].to_numpy()

    def _make_df(mask: np.ndarray, ts_arr: np.ndarray, event_name: str) -> pd.DataFrame:
        valid = mask & (ts_arr <= obs_end_s)
        return pd.DataFrame(
            {
                "user_id": u_ids[valid],
                "event_name": event_name,
                "event_ts": ts_arr[valid],
                "platform": pl[valid],
            }
        )

    event_frames.append(_make_df(np.ones(n, dtype=bool), signup_ns, "signup"))
    event_frames.append(_make_df(activated, act_ts, "activation"))
    event_frames.append(_make_df(did_core, core_ts, "core_action"))
    event_frames.append(_make_df(template_48h, template_ts, "used_template"))
    event_frames.append(_make_df(invited_48h, invite_ts, "invited_teammate"))
    event_frames.append(_make_df(connected_72h, integ_ts, "connected_integration"))
    event_frames.append(_make_df(upgraded, upg_ts, "purchase_upgrade"))

    # Simulate ongoing return sessions on exact milestone windows + intermediate days
    # so Day 1, Day 7, Day 30 retention curves are rich and realistic.
    # For each user, compute individual retention scale factor:
    ret_score = -0.75 + 0.30 * intent
    ret_score += np.where(activated, 0.70, -1.50)
    ret_score += np.where(did_core, 0.55, 0.0)
    ret_score += np.where(invited_48h, 1.15, 0.0)
    ret_score += np.where(connected_72h, 0.95, 0.0)
    ret_score += np.where(template_48h, 0.20, 0.0)
    ret_score += np.where(upgraded, 1.35, 0.0)
    ret_score += np.where(pl == "web_desktop", 0.20, 0.0)
    ret_score += np.where(pl == "mobile_web", -0.35, 0.0)

    # Decay curve across specific check-in days (covers D1, D2, D3, D5, D7, D10, D14, D21, D30, D35)
    check_days = [1, 2, 3, 5, 7, 10, 14, 21, 30, 35]
    for d in check_days:
        decay = -0.32 * np.log1p(d)
        p_day = _sigmoid(ret_score + decay)
        # Non-activated users rarely return after Day 2
        if d > 2:
            p_day = np.where(activated, p_day, p_day * 0.15)
        active_d = rng.random(n) < p_day
        # Timestamp on day d after signup
        day_sec = rng.integers(3600, 82800, size=n)
        d_ts = (
            pd.to_datetime(signup_ns).normalize().to_numpy().astype("datetime64[s]")
            + np.timedelta64(d, "D")
            + day_sec.astype("timedelta64[s]")
        )
        event_frames.append(_make_df(active_d, d_ts, "session_start"))

        # Subset of returning sessions also trigger repeat core_action
        repeat_core = active_d & did_core & (rng.random(n) < 0.55)
        rc_ts = d_ts + rng.integers(60, 1800, size=n).astype("timedelta64[s]")
        event_frames.append(_make_df(repeat_core, rc_ts, "core_action"))

    events = pd.concat(event_frames, ignore_index=True)
    events.sort_values(["user_id", "event_ts"], inplace=True, kind="mergesort")
    events.reset_index(drop=True, inplace=True)
    events["event_id"] = np.arange(1, len(events) + 1, dtype=np.int64)
    events["event_ts"] = pd.to_datetime(events["event_ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")

    # Build transactions table for upgraded users (including valid within-window upgrades)
    valid_upg = upgraded & (upg_ts <= obs_end_s)
    transactions = pd.DataFrame(
        {
            "transaction_id": [f"tx_{i:06d}" for i in range(1, valid_upg.sum() + 1)],
            "user_id": u_ids[valid_upg],
            "transaction_ts": pd.to_datetime(upg_ts[valid_upg]).strftime("%Y-%m-%d %H:%M:%S"),
            "plan_name": plan_names[valid_upg],
            "amount_usd": plan_amounts[valid_upg],
            "billing_cycle": "monthly",
        }
    )

    return events[["event_id", "user_id", "event_name", "event_ts", "platform"]], transactions


def build_sqlite_warehouse(
    db_path: Path, users: pd.DataFrame, events: pd.DataFrame, transactions: pd.DataFrame
) -> None:
    """Persist tables into SQLite and execute schema index DDL."""
    if db_path.exists():
        db_path.unlink()

    users_db = users.copy()
    users_db["signup_ts"] = pd.to_datetime(users_db["signup_ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")

    with sqlite3.connect(str(db_path)) as conn:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")
        conn.execute("PRAGMA temp_store = MEMORY;")

        users_db.to_sql("users", conn, if_exists="replace", index=False, chunksize=25000)
        events.to_sql("events", conn, if_exists="replace", index=False, chunksize=50000)
        transactions.to_sql("transactions", conn, if_exists="replace", index=False, chunksize=25000)

        # Create analytical indexes for fast window and cohort queries
        conn.executescript(
            """
            CREATE INDEX idx_users_cohort ON users(cohort_week, channel, platform);
            CREATE INDEX idx_users_signup ON users(user_id, signup_ts);
            CREATE INDEX idx_events_user_name_ts ON events(user_id, event_name, event_ts);
            CREATE INDEX idx_events_name_ts ON events(event_name, event_ts);
            CREATE INDEX idx_tx_user ON transactions(user_id, transaction_ts);
            ANALYZE;
            """
        )


def main() -> None:
    t0 = time.perf_counter()
    project_root = Path(__file__).resolve().parent.parent
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    rng = np.random.default_rng(SEED)
    print("Generating users...")
    users = generate_users(rng)

    print("Simulating clickstream events & transactions...")
    events, transactions = simulate_funnel_and_events(users, rng)

    users_out = users.copy()
    users_out["signup_ts"] = pd.to_datetime(users_out["signup_ts"]).dt.strftime("%Y-%m-%d %H:%M:%S")

    users_out.to_csv(data_dir / "users.csv", index=False)
    events.to_csv(data_dir / "events.csv", index=False)
    transactions.to_csv(data_dir / "transactions.csv", index=False)

    db_path = data_dir / "product_analytics.db"
    print(f"Loading SQLite analytical warehouse at {db_path}...")
    build_sqlite_warehouse(db_path, users_out, events, transactions)

    elapsed = time.perf_counter() - t0
    print(
        f"Done in {elapsed:.2f}s | Users: {len(users):,} | "
        f"Events: {len(events):,} | Transactions: {len(transactions):,}"
    )


if __name__ == "__main__":
    main()
