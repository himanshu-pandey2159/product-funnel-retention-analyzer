-- 02_cohort_retention_curve.sql
-- Cohort Retention Curves (Day 1 through Day 30) by weekly signup cohort.
-- Properly handles right-censoring: a cohort user is only counted in the
-- denominator for Day N if (max_obs_date - signup_date) >= N.

WITH obs_bounds AS (
    SELECT DATE(MAX(event_ts)) AS max_obs_date
    FROM events
),
milestones(day_n) AS (
    VALUES (0), (1), (2), (3), (5), (7), (10), (14), (21), (30)
),
user_active_days AS (
    SELECT DISTINCT
        u.user_id,
        u.cohort_week,
        CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(u.signup_date)) AS INTEGER) AS day_n
    FROM users u
    INNER JOIN events e
        ON u.user_id = e.user_id
    WHERE e.event_name IN ('signup', 'activation', 'core_action', 'session_start', 'invited_teammate', 'connected_integration', 'purchase_upgrade')
      AND CAST(ROUND(JULIANDAY(SUBSTR(e.event_ts, 1, 10)) - JULIANDAY(u.signup_date)) AS INTEGER) IN (0, 1, 2, 3, 5, 7, 10, 14, 21, 30)
),
cohort_eligible AS (
    SELECT
        u.cohort_week,
        m.day_n,
        COUNT(*) AS eligible_users
    FROM users u
    CROSS JOIN milestones m
    CROSS JOIN obs_bounds b
    WHERE (JULIANDAY(b.max_obs_date) - JULIANDAY(u.signup_date)) >= m.day_n
    GROUP BY u.cohort_week, m.day_n
),
cohort_retained AS (
    SELECT
        uad.cohort_week,
        uad.day_n,
        COUNT(DISTINCT uad.user_id) AS retained_users
    FROM user_active_days uad
    INNER JOIN users u ON uad.user_id = u.user_id
    CROSS JOIN obs_bounds b
    WHERE (JULIANDAY(b.max_obs_date) - JULIANDAY(u.signup_date)) >= uad.day_n
    GROUP BY uad.cohort_week, uad.day_n
),
combined AS (
    SELECT
        ce.cohort_week,
        ce.day_n,
        ce.eligible_users,
        COALESCE(cr.retained_users, 0) AS retained_users,
        ROUND(1.0 * COALESCE(cr.retained_users, 0) / ce.eligible_users, 4) AS retention_rate
    FROM cohort_eligible ce
    LEFT JOIN cohort_retained cr
        ON ce.cohort_week = cr.cohort_week
       AND ce.day_n = cr.day_n
)
SELECT
    cohort_week,
    day_n,
    eligible_users,
    retained_users,
    retention_rate,
    ROUND(retention_rate - LAG(retention_rate) OVER (
        PARTITION BY cohort_week
        ORDER BY day_n ASC
    ), 4) AS delta_from_prev_milestone
FROM combined
ORDER BY cohort_week, day_n;
