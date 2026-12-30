-- Q5. Do users keep transacting after they sign up?
-- Monthly signup cohorts; a user counts as active in a month with at least one successful transaction.
WITH cohorts AS (
    SELECT user_id, DATE_TRUNC('month', signup_date) AS cohort FROM users
),
activity AS (
    SELECT DISTINCT user_id, DATE_TRUNC('month', created_at) AS month
    FROM clean_transactions WHERE status = 'success'
),
sizes AS (
    SELECT cohort, COUNT(*) AS cohort_size FROM cohorts GROUP BY cohort
)
SELECT CAST(c.cohort AS DATE)                    AS cohort,
       s.cohort_size,
       DATE_DIFF('month', c.cohort, a.month)     AS months_since_signup,
       COUNT(DISTINCT a.user_id)                 AS active_users,
       ROUND(COUNT(DISTINCT a.user_id) / s.cohort_size, 4) AS active_rate
FROM cohorts AS c
JOIN activity AS a USING (user_id)
JOIN sizes AS s USING (cohort)
GROUP BY 1, 2, 3
ORDER BY 1, 3;
