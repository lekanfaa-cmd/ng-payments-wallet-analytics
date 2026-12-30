-- Q1. How are volume, value, success rate and revenue trending month to month?
WITH m AS (
    SELECT DATE_TRUNC('month', created_at)                          AS month,
           COUNT(*)                                                 AS attempts,
           COUNT(*) FILTER (WHERE status = 'success')               AS successful,
           SUM(amount_ngn) FILTER (WHERE status = 'success')        AS tpv_ngn,
           SUM(fee_ngn) FILTER (WHERE status = 'success')           AS fee_revenue_ngn,
           COUNT(DISTINCT user_id) FILTER (WHERE status = 'success') AS active_users
    FROM clean_transactions
    GROUP BY 1
)
SELECT CAST(month AS DATE)                                   AS month,
       attempts,
       successful,
       ROUND(successful / attempts, 4)                       AS success_rate,
       ROUND(tpv_ngn, 0)                                     AS tpv_ngn,
       ROUND(fee_revenue_ngn, 0)                             AS fee_revenue_ngn,
       ROUND(fee_revenue_ngn / tpv_ngn * 10000, 1)           AS take_rate_bps,
       active_users,
       ROUND(tpv_ngn / active_users, 0)                      AS tpv_per_active_user_ngn,
       ROUND(tpv_ngn / LAG(tpv_ngn) OVER (ORDER BY month) - 1, 4) AS tpv_mom_growth
FROM m
ORDER BY month;
