-- Q3. Did any partner bank have a bad day?
-- For each bank and day, compare failed outgoing transfers with what that bank's normal
-- failure rate would predict (a binomial z-score). Days far above normal are flagged.
WITH daily AS (
    SELECT counterparty_bank                          AS bank,
           CAST(created_at AS DATE)                   AS day,
           COUNT(*)                                   AS attempts,
           COUNT(*) FILTER (WHERE status = 'failed')  AS failed
    FROM clean_transactions
    WHERE channel = 'bank_transfer'
    GROUP BY 1, 2
),
baseline AS (
    SELECT bank, SUM(failed) / SUM(attempts) AS normal_failure_rate
    FROM daily
    GROUP BY bank
),
scored AS (
    SELECT d.*, b.normal_failure_rate,
           (d.failed - d.attempts * b.normal_failure_rate)
             / SQRT(d.attempts * b.normal_failure_rate * (1 - b.normal_failure_rate)) AS z_score
    FROM daily AS d JOIN baseline AS b USING (bank)
)
SELECT bank, day, attempts, failed,
       ROUND(failed / attempts, 4)           AS failure_rate,
       ROUND(normal_failure_rate, 4)         AS normal_failure_rate,
       ROUND(z_score, 1)                     AS z_score
FROM scored
WHERE z_score >= 4 AND failed >= 5
ORDER BY z_score DESC;
