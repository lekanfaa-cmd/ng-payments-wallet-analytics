-- Q8. How many customers complain, about what, and how fast do we resolve it?
-- Resolution target used here: 72 hours (an internal target for this simulated business).
WITH successful AS (
    SELECT channel, COUNT(*) AS successful_txns
    FROM clean_transactions WHERE status = 'success' GROUP BY channel
),
d AS (
    SELECT d.*, t.channel,
           DATE_DIFF('minute', d.opened_at, d.resolved_at) / 60.0 AS hours_to_resolve
    FROM disputes AS d JOIN clean_transactions AS t USING (txn_id)
)
SELECT d.channel,
       COUNT(*)                                                           AS disputes,
       ROUND(COUNT(*) * 10000.0 / s.successful_txns, 1)                   AS disputes_per_10k_txns,
       COUNT(*) FILTER (WHERE outcome = 'pending')                        AS pending,
       ROUND(AVG(CASE WHEN outcome = 'refunded' THEN 1.0
                      WHEN outcome = 'rejected' THEN 0.0 END), 4)         AS refund_rate,
       ROUND(MEDIAN(hours_to_resolve), 1)                                 AS median_hours_to_resolve,
       ROUND(AVG(CASE WHEN hours_to_resolve <= 72 THEN 1.0
                      WHEN hours_to_resolve IS NOT NULL THEN 0.0 END), 4) AS resolved_within_72h
FROM d JOIN successful AS s USING (channel)
GROUP BY d.channel, s.successful_txns
ORDER BY disputes DESC;
