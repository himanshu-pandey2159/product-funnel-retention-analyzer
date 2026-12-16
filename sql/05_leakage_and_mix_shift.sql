-- 05_leakage_and_mix_shift.sql
-- Quantifies user drop-off and MRR/ARR leakage at the biggest funnel bottleneck
-- (signup -> activation) by benchmarking each (channel, platform) cell against
-- the same-channel web_desktop activation rate using window functions.

WITH first_events AS (
    SELECT
        e.user_id,
        MIN(CASE WHEN e.event_name = 'signup' THEN e.event_ts END) AS signup_ts,
        MIN(CASE WHEN e.event_name = 'activation' THEN e.event_ts END) AS activation_ts,
        MIN(CASE WHEN e.event_name = 'core_action' THEN e.event_ts END) AS core_ts,
        MIN(CASE WHEN e.event_name = 'purchase_upgrade' THEN e.event_ts END) AS upgrade_ts
    FROM events e
    WHERE e.event_name IN ('signup', 'activation', 'core_action', 'purchase_upgrade')
    GROUP BY e.user_id
),
user_funnel AS (
    SELECT
        u.user_id,
        u.channel,
        u.platform,
        CASE WHEN f.activation_ts > f.signup_ts THEN 1 ELSE 0 END AS activated,
        CASE WHEN f.core_ts > f.activation_ts AND f.activation_ts > f.signup_ts THEN 1 ELSE 0 END AS did_core,
        CASE WHEN f.upgrade_ts > f.core_ts AND f.core_ts > f.activation_ts AND f.activation_ts > f.signup_ts THEN 1 ELSE 0 END AS upgraded,
        COALESCE(t.amount_usd, 0.0) AS mrr_usd
    FROM users u
    INNER JOIN first_events f ON u.user_id = f.user_id
    LEFT JOIN transactions t ON u.user_id = t.user_id
    WHERE f.signup_ts IS NOT NULL
),
segment_stats AS (
    SELECT
        channel,
        platform,
        COUNT(*) AS signups,
        SUM(activated) AS activated_users,
        SUM(did_core) AS core_users,
        SUM(upgraded) AS upgraded_users,
        SUM(mrr_usd) AS actual_mrr_usd,
        1.0 * SUM(activated) / COUNT(*) AS activation_rate,
        1.0 * SUM(upgraded) / NULLIF(SUM(activated), 0) AS post_act_upgrade_rate,
        1.0 * SUM(mrr_usd) / NULLIF(SUM(upgraded), 0) AS arpu_mrr_usd
    FROM user_funnel
    GROUP BY channel, platform
),
with_benchmarks AS (
    SELECT
        *,
        MAX(CASE WHEN platform = 'web_desktop' THEN activation_rate END)
            OVER (PARTITION BY channel) AS desktop_channel_act_rate
    FROM segment_stats
)
SELECT
    channel,
    platform,
    signups,
    activated_users,
    signups - activated_users AS dropped_at_activation,
    core_users,
    upgraded_users,
    ROUND(actual_mrr_usd, 2) AS actual_mrr_usd,
    ROUND(activation_rate, 4) AS activation_rate,
    ROUND(desktop_channel_act_rate, 4) AS desktop_benchmark_act_rate,
    ROUND(MAX(0.0, (desktop_channel_act_rate - activation_rate) * signups), 1) AS recoverable_activations_at_parity,
    ROUND(MAX(0.0, (desktop_channel_act_rate - activation_rate) * signups * COALESCE(post_act_upgrade_rate, 0.0)), 1) AS recoverable_upgrades_at_parity,
    ROUND(MAX(0.0, (desktop_channel_act_rate - activation_rate) * signups * COALESCE(post_act_upgrade_rate, 0.0) * COALESCE(arpu_mrr_usd, 0.0)), 2) AS leaked_mrr_usd,
    ROUND(MAX(0.0, (desktop_channel_act_rate - activation_rate) * signups * COALESCE(post_act_upgrade_rate, 0.0) * COALESCE(arpu_mrr_usd, 0.0) * 12.0), 2) AS leaked_arr_usd
FROM with_benchmarks
ORDER BY leaked_arr_usd DESC;
