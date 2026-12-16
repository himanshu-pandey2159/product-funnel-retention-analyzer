-- 06_cohort_mix_shift.sql
-- Tracks weekly acquisition channel mix-shift alongside cohort activation & retention
-- using window aggregations (SUM OVER PARTITION BY cohort_week) to diagnose
-- whether cohort retention shifts reflect product regression or channel mix drift.

WITH obs_bounds AS (
    SELECT DATE(MAX(event_ts)) AS max_obs_date
    FROM events
),
user_outcomes AS (
    SELECT
        u.user_id,
        u.cohort_week,
        u.channel,
        u.platform,
        MAX(CASE WHEN e.event_name = 'activation' THEN 1 ELSE 0 END) AS activated,
        MAX(CASE WHEN CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(u.signup_date)) AS INTEGER) = 7
                  AND e.event_name <> 'signup' THEN 1 ELSE 0 END) AS retained_d7,
        MAX(CASE WHEN (JULIANDAY(b.max_obs_date) - JULIANDAY(u.signup_date)) >= 7 THEN 1 ELSE 0 END) AS eligible_d7
    FROM users u
    CROSS JOIN obs_bounds b
    LEFT JOIN events e
        ON u.user_id = e.user_id
    GROUP BY u.user_id, u.cohort_week, u.channel, u.platform
),
weekly_channel AS (
    SELECT
        cohort_week,
        channel,
        COUNT(*) AS signups,
        SUM(activated) AS activated_users,
        SUM(CASE WHEN platform IN ('mobile_web', 'android_app') THEN 1 ELSE 0 END) AS mobile_friction_users,
        SUM(CASE WHEN eligible_d7 = 1 THEN 1 ELSE 0 END) AS d7_eligible,
        SUM(CASE WHEN eligible_d7 = 1 AND retained_d7 = 1 THEN 1 ELSE 0 END) AS d7_retained
    FROM user_outcomes
    GROUP BY cohort_week, channel
)
SELECT
    cohort_week,
    channel,
    signups,
    ROUND(1.0 * signups / SUM(signups) OVER (PARTITION BY cohort_week), 4) AS channel_share,
    ROUND(1.0 * activated_users / signups, 4) AS activation_rate,
    ROUND(1.0 * mobile_friction_users / signups, 4) AS mobile_friction_share,
    d7_eligible,
    d7_retained,
    ROUND(1.0 * d7_retained / NULLIF(d7_eligible, 0), 4) AS d7_retention_rate
FROM weekly_channel
ORDER BY cohort_week, channel;
