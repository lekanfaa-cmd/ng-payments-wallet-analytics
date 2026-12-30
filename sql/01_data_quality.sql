-- Q0. Can we trust the data before we report on it?
-- One row per check; failing_ids lists the affected transactions so they can be fixed at source.
WITH checks AS (
    SELECT 'duplicate_txn_id' AS check_name, txn_id
    FROM transactions GROUP BY txn_id HAVING COUNT(*) > 1
    UNION ALL
    SELECT 'orphan_user_id', t.txn_id
    FROM transactions AS t LEFT JOIN users AS u USING (user_id) WHERE u.user_id IS NULL
    UNION ALL
    SELECT 'failed_without_reason', txn_id
    FROM transactions WHERE status = 'failed' AND failure_reason IS NULL
    UNION ALL
    SELECT 'success_with_failure_reason', txn_id
    FROM transactions WHERE status = 'success' AND failure_reason IS NOT NULL
    UNION ALL
    SELECT 'non_positive_amount', txn_id
    FROM transactions WHERE amount_ngn <= 0
    UNION ALL
    SELECT 'fee_on_unsuccessful_txn', txn_id
    FROM transactions WHERE status <> 'success' AND fee_ngn > 0
    UNION ALL
    SELECT 'txn_before_signup', t.txn_id
    FROM transactions AS t JOIN users AS u USING (user_id) WHERE CAST(t.created_at AS DATE) < u.signup_date
),
all_checks AS (
    SELECT * FROM (VALUES ('duplicate_txn_id'), ('orphan_user_id'), ('failed_without_reason'),
                          ('success_with_failure_reason'), ('non_positive_amount'),
                          ('fee_on_unsuccessful_txn'), ('txn_before_signup')) AS v(check_name)
)
SELECT a.check_name,
       COUNT(DISTINCT c.txn_id)                                  AS failing_rows,
       CASE WHEN COUNT(c.txn_id) = 0 THEN 'PASS' ELSE 'FAIL' END AS result,
       STRING_AGG(DISTINCT c.txn_id, ' ' ORDER BY c.txn_id)      AS failing_ids
FROM all_checks AS a
LEFT JOIN checks AS c USING (check_name)
GROUP BY a.check_name
ORDER BY failing_rows DESC, a.check_name;
