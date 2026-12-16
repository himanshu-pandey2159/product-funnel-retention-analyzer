-- 04_aha_moment_user_level.sql
-- Feature engineering with CTEs and window functions for "Aha!" moment discovery.
-- Restricts to mature users (>= 30 days observation window) to prevent censoring bias,
-- capturing early behavioral triggers within 72h of signup and subsequent D1/D7/D30 retention & upgrades.

WITH obs_bounds AS (
    SELECT DATE(MAX(event_ts)) AS max_obs_date
    FROM events
),
mature_users AS (
    SELECT
        u.user_id,
        u.cohort_week,
        u.channel,
        u.platform,
        u.company_size,
        u.signup_ts,
        u.signup_date
    FROM users u
    CROSS JOIN obs_bounds b
    WHERE (JULIANDAY(b.max_obs_date) - JULIANDAY(u.signup_date)) >= 30
),
user_events_enriched AS (
    SELECT
        mu.user_id,
        e.event_name,
        e.event_ts,
        (JULIANDAY(e.event_ts) - JULIANDAY(mu.signup_ts)) * 24.0 AS hours_since_signup,
        CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(mu.signup_date)) AS INTEGER) AS day_n,
        ROW_NUMBER() OVER (
            PARTITION BY mu.user_id, e.event_name
            ORDER BY e.event_ts ASC
        ) AS event_name_seq
    FROM mature_users mu
    INNER JOIN events e
        ON mu.user_id = e.user_id
),
user_features AS (
    SELECT
        mu.user_id,
        mu.cohort_week,
        mu.channel,
        mu.platform,
        mu.company_size,
        MAX(CASE WHEN ue.event_name = 'activation' THEN 1 ELSE 0 END) AS activated,
        MAX(CASE WHEN ue.event_name = 'core_action' AND ue.event_name_seq = 1 THEN 1 ELSE 0 END) AS did_core_action,
        MAX(CASE WHEN ue.event_name = 'core_action' AND ue.event_name_seq = 2 AND ue.hours_since_signup <= 72.0 THEN 1 ELSE 0 END) AS repeat_core_72h,
        MAX(CASE WHEN ue.event_name = 'used_template' AND ue.hours_since_signup <= 72.0 THEN 1 ELSE 0 END) AS used_template_early,
        MAX(CASE WHEN ue.event_name = 'invited_teammate' AND ue.hours_since_signup <= 120.0 THEN 1 ELSE 0 END) AS invited_teammate_early,
        MAX(CASE WHEN ue.event_name = 'connected_integration' AND ue.hours_since_signup <= 120.0 THEN 1 ELSE 0 END) AS connected_integration_early,
        MAX(CASE WHEN ue.event_name = 'purchase_upgrade' THEN 1 ELSE 0 END) AS upgraded,
        MAX(CASE WHEN ue.day_n = 1 AND ue.event_name <> 'signup' THEN 1 ELSE 0 END) AS retained_d1,
        MAX(CASE WHEN ue.day_n = 7 AND ue.event_name <> 'signup' THEN 1 ELSE 0 END) AS retained_d7,
        MAX(CASE WHEN ue.day_n = 30 AND ue.event_name <> 'signup' THEN 1 ELSE 0 END) AS retained_d30
    FROM mature_users mu
    LEFT JOIN user_events_enriched ue
        ON mu.user_id = ue.user_id
    GROUP BY mu.user_id, mu.cohort_week, mu.channel, mu.platform, mu.company_size
)
SELECT
    uf.*,
    CASE WHEN uf.invited_teammate_early = 1 OR uf.connected_integration_early = 1 THEN 1 ELSE 0 END AS aha_collab_or_integ,
    CASE WHEN uf.invited_teammate_early = 1 AND uf.connected_integration_early = 1 THEN 1 ELSE 0 END AS aha_collab_and_integ,
    COALESCE(t.amount_usd, 0.0) AS mrr_usd
FROM user_features uf
LEFT JOIN transactions t
    ON uf.user_id = t.user_id;
