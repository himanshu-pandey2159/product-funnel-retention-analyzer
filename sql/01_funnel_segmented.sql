-- 01_funnel_segmented.sql
-- Strict chronological multi-step product funnel:
--   Step 1: signup -> Step 2: activation -> Step 3: core_action -> Step 4: purchase_upgrade
-- Enforces monotonic event timestamps per user using CTEs and window functions,
-- then aggregates counts, step-to-step conversion rates, timing, and MRR by segment.

WITH ordered_events AS (
    SELECT
        e.user_id,
        e.event_name,
        e.event_ts,
        ROW_NUMBER() OVER (
            PARTITION BY e.user_id, e.event_name
            ORDER BY e.event_ts ASC
        ) AS event_seq
    FROM events e
    WHERE e.event_name IN ('signup', 'activation', 'core_action', 'purchase_upgrade')
),
first_step_ts AS (
    SELECT
        u.user_id,
        u.cohort_week,
        u.channel,
        u.platform,
        u.company_size,
        u.country,
        MAX(CASE WHEN oe.event_name = 'signup' THEN oe.event_ts END) AS signup_ts,
        MAX(CASE WHEN oe.event_name = 'activation' THEN oe.event_ts END) AS raw_activation_ts,
        MAX(CASE WHEN oe.event_name = 'core_action' THEN oe.event_ts END) AS raw_core_ts,
        MAX(CASE WHEN oe.event_name = 'purchase_upgrade' THEN oe.event_ts END) AS raw_upgrade_ts
    FROM users u
    LEFT JOIN ordered_events oe
        ON u.user_id = oe.user_id
       AND oe.event_seq = 1
    GROUP BY u.user_id, u.cohort_week, u.channel, u.platform, u.company_size, u.country
),
strict_funnel AS (
    SELECT
        f.user_id,
        f.cohort_week,
        f.channel,
        f.platform,
        f.company_size,
        f.country,
        f.signup_ts,
        CASE
            WHEN f.raw_activation_ts IS NOT NULL AND f.raw_activation_ts > f.signup_ts
            THEN f.raw_activation_ts
        END AS activation_ts,
        CASE
            WHEN f.raw_activation_ts IS NOT NULL AND f.raw_activation_ts > f.signup_ts
             AND f.raw_core_ts IS NOT NULL AND f.raw_core_ts > f.raw_activation_ts
            THEN f.raw_core_ts
        END AS core_ts,
        CASE
            WHEN f.raw_activation_ts IS NOT NULL AND f.raw_activation_ts > f.signup_ts
             AND f.raw_core_ts IS NOT NULL AND f.raw_core_ts > f.raw_activation_ts
             AND f.raw_upgrade_ts IS NOT NULL AND f.raw_upgrade_ts > f.raw_core_ts
            THEN f.raw_upgrade_ts
        END AS upgrade_ts,
        COALESCE(t.amount_usd, 0.0) AS mrr_usd
    FROM first_step_ts f
    LEFT JOIN transactions t
        ON f.user_id = t.user_id
)
SELECT
    cohort_week,
    channel,
    platform,
    company_size,
    COUNT(*) AS users_signup,
    COUNT(activation_ts) AS users_activated,
    COUNT(core_ts) AS users_core_action,
    COUNT(upgrade_ts) AS users_upgraded,
    ROUND(SUM(CASE WHEN upgrade_ts IS NOT NULL THEN mrr_usd ELSE 0.0 END), 2) AS total_mrr_usd,
    ROUND(AVG(CASE WHEN activation_ts IS NOT NULL
        THEN (JULIANDAY(activation_ts) - JULIANDAY(signup_ts)) * 24.0 END), 3) AS avg_hrs_to_activate,
    ROUND(AVG(CASE WHEN core_ts IS NOT NULL
        THEN (JULIANDAY(core_ts) - JULIANDAY(activation_ts)) * 24.0 END), 3) AS avg_hrs_activate_to_core,
    ROUND(AVG(CASE WHEN upgrade_ts IS NOT NULL
        THEN (JULIANDAY(upgrade_ts) - JULIANDAY(core_ts)) * 24.0 END), 3) AS avg_hrs_core_to_upgrade
FROM strict_funnel
WHERE signup_ts IS NOT NULL
GROUP BY cohort_week, channel, platform, company_size
ORDER BY cohort_week, channel, platform, company_size;
