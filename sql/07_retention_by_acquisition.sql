-- Q6. Which acquisition channels bring users who stay?
-- January to March signups (three full months observable): share still active in months 1, 2 and 3.
WITH base AS (
    SELECT user_id, acquisition_channel, DATE_TRUNC('month', signup_date) AS cohort
    FROM users
    WHERE signup_date < DATE '2026-04-01'
),
activity AS (
    SELECT DISTINCT user_id, DATE_TRUNC('month', created_at) AS month
    FROM clean_transactions WHERE status = 'success'
),
flags AS (
    SELECT b.user_id, b.acquisition_channel,
           MAX(CASE WHEN DATE_DIFF('month', b.cohort, a.month) = 1 THEN 1 ELSE 0 END) AS m1,
           MAX(CASE WHEN DATE_DIFF('month', b.cohort, a.month) = 2 THEN 1 ELSE 0 END) AS m2,
           MAX(CASE WHEN DATE_DIFF('month', b.cohort, a.month) = 3 THEN 1 ELSE 0 END) AS m3
    FROM base AS b LEFT JOIN activity AS a USING (user_id)
    GROUP BY 1, 2
)
SELECT acquisition_channel,
       COUNT(*)              AS users,
       ROUND(AVG(m1), 4)     AS active_month_1,
       ROUND(AVG(m2), 4)     AS active_month_2,
       ROUND(AVG(m3), 4)     AS active_month_3
FROM flags
GROUP BY acquisition_channel
ORDER BY active_month_3 DESC;
