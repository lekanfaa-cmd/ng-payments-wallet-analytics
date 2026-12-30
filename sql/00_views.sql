-- Shared views used by every analysis.
-- clean_transactions: one row per txn_id, only users we know about.
-- The data-quality checks in 01 report what this view removes.
CREATE OR REPLACE VIEW clean_transactions AS
SELECT t.*
FROM transactions AS t
JOIN users AS u USING (user_id)
QUALIFY ROW_NUMBER() OVER (PARTITION BY t.txn_id ORDER BY t.created_at) = 1;

-- Settlement reconciliation: our ledger against the processor's settlement file.
-- Channels that settle through the processor; successful transactions should appear exactly once, at T+1.
CREATE OR REPLACE VIEW recon_detail AS
WITH ledger AS (
    SELECT txn_id, channel, status, created_at, amount_ngn
    FROM clean_transactions
    WHERE channel IN ('bank_transfer', 'card_payment', 'bill_payment', 'pos_withdrawal')
),
proc AS (
    SELECT processor_ref,
           COUNT(*)              AS settlement_rows,
           MIN(settlement_date)  AS settlement_date,
           MAX(amount_ngn)       AS processor_amount
    FROM processor_settlement
    GROUP BY processor_ref
),
processor_side AS (
    SELECT p.processor_ref                         AS ref,
           l.channel, l.status, l.created_at,
           l.amount_ngn                            AS ledger_amount,
           p.processor_amount, p.settlement_rows, p.settlement_date,
           CASE
               WHEN l.txn_id IS NULL                                   THEN 'unknown_reference'
               WHEN l.status <> 'success'                              THEN 'settled_but_failed_in_ledger'
               WHEN p.settlement_rows > 1                              THEN 'duplicate_settlement'
               WHEN ABS(p.processor_amount - l.amount_ngn) > 0.01      THEN 'amount_mismatch'
               WHEN DATE_DIFF('day', CAST(l.created_at AS DATE), p.settlement_date) > 1 THEN 'late_settlement'
               ELSE 'matched'
           END AS category
    FROM proc AS p
    LEFT JOIN ledger AS l ON l.txn_id = p.processor_ref
),
ledger_only AS (
    SELECT l.txn_id AS ref, l.channel, l.status, l.created_at,
           l.amount_ngn AS ledger_amount,
           CAST(NULL AS DOUBLE) AS processor_amount, 0 AS settlement_rows,
           CAST(NULL AS DATE) AS settlement_date,
           'missing_in_processor' AS category
    FROM ledger AS l
    LEFT JOIN proc AS p ON p.processor_ref = l.txn_id
    WHERE l.status = 'success' AND p.processor_ref IS NULL
)
SELECT * FROM processor_side
UNION ALL
SELECT * FROM ledger_only;
