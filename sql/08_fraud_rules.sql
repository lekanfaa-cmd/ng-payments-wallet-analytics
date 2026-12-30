-- Q7. Which transactions should the fraud team look at first?
-- Rule 1 (velocity): 5+ successful outgoing transfers by one user within 10 minutes, totalling N200,000+.
-- Rule 2 (new device, high value): the first transaction on a device the user has never used before,
--         after earlier activity on another device, for N300,000 or more.
WITH outgoing AS (
    SELECT * FROM clean_transactions
    WHERE status = 'success' AND channel IN ('bank_transfer', 'p2p_transfer')
),
windows AS (
    SELECT txn_id, user_id, created_at,
           COUNT(*)        OVER w AS txns_in_10_min,
           SUM(amount_ngn) OVER w AS value_in_10_min
    FROM outgoing
    WINDOW w AS (PARTITION BY user_id ORDER BY created_at
                 RANGE BETWEEN CURRENT ROW AND INTERVAL 10 MINUTE FOLLOWING)
),
velocity AS (
    SELECT DISTINCT o.txn_id, 'velocity' AS rule
    FROM windows AS w
    JOIN outgoing AS o
      ON o.user_id = w.user_id
     AND o.created_at BETWEEN w.created_at AND w.created_at + INTERVAL 10 MINUTE
    WHERE w.txns_in_10_min >= 5 AND w.value_in_10_min >= 200000
),
devices AS (
    SELECT *,
           MIN(created_at) OVER (PARTITION BY user_id, device_id) AS first_on_device,
           MIN(created_at) OVER (PARTITION BY user_id)            AS first_for_user
    FROM clean_transactions
),
new_device AS (
    SELECT txn_id, 'new_device_high_value' AS rule
    FROM devices
    WHERE created_at = first_on_device
      AND first_on_device > first_for_user
      AND status = 'success'
      AND channel IN ('bank_transfer', 'p2p_transfer')
      AND amount_ngn >= 300000
)
SELECT f.rule, t.txn_id, t.user_id, t.created_at, t.channel, t.amount_ngn, t.device_id
FROM (SELECT * FROM velocity UNION ALL SELECT * FROM new_device) AS f
JOIN clean_transactions AS t USING (txn_id)
ORDER BY f.rule, t.user_id, t.created_at;
