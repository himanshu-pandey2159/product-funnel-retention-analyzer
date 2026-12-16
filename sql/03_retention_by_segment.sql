-- 03_retention_by_segment.sql
-- Day 1, Day 7, and Day 30 retention segmented by channel and platform.
-- Uses a unified uncensored cohort (users with >= 30 days observation window)
-- so D1 -> D7 -> D30 comparisons are strictly apples-to-apples.

WITH obs_bounds AS (
    SELECT DATE(MAX(event_ts)) AS max_obs_date
    FROM events
),
mature_users AS (
    SELECT
        u.user_id,
        u.channel,
        u.platform,
        u.signup_date
    FROM users u
    CROSS JOIN obs_bounds b
    WHERE (JULIANDAY(b.max_obs_date) - JULIANDAY(u.signup_date)) >= 30
),
user_milestone_flags AS (
    SELECT
        mu.user_id,
        mu.channel,
        mu.platform,
        MAX(CASE WHEN CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(mu.signup_date)) AS INTEGER) = 1 THEN 1 ELSE 0 END) AS retained_d1,
        MAX(CASE WHEN CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(mu.signup_date)) AS INTEGER) = 7 THEN 1 ELSE 0 END) AS retained_d7,
        MAX(CASE WHEN CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(mu.signup_date)) AS INTEGER) = 30 THEN 1 ELSE 0 END) AS retained_d30
    FROM mature_users mu
    LEFT JOIN events e
        ON mu.user_id = e.user_id
       AND e.event_name IN ('activation', 'core_action', 'session_start', 'invited_teammate', 'connected_integration', 'purchase_upgrade')
       AND CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(mu.signup_date)) AS INTEGER) IN (1, 7, 30)
    GROUP BY mu.user_id, mu.channel, mu.platform
),
segment_agg AS (
    SELECT
        channel,
        platform,
        COUNT(*) AS mature_users,
        SUM(retained_d1) AS d1_retained,
        SUM(retained_d7) AS d7_retained,
        SUM(retained_d30) AS d30_retained,
        ROUND(1.0 * SUM(retained_d1) / COUNT(*), 4) AS d1_rate,
        ROUND(1.0 * SUM(retained_d7) / COUNT(*), 4) AS d7_rate,
        ROUND(1.0 * SUM(retained_d30) / COUNT(*), 4) AS d30_rate
    FROM user_milestone_flags
    GROUP BY channel, platform
)
SELECT
    channel,
    platform,
    mature_users,
    ROUND(1.0 * mature_users / SUM(mature_users) OVER (), 4) AS share_of_mature_users,
    d1_retained,
    d7_retained,
    d30_retained,
    d1_rate,
    d7_rate,
    d30_rate,
    RANK() OVER (ORDER BY d30_rate DESC) AS d30_retention_rank
FROM segment_agg
ORDER BY d30_rate DESC;
