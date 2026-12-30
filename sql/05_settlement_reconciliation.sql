-- Q4. Does the processor's settlement file agree with our ledger?
-- Every exception category, how many transactions it covers and the naira at stake.
SELECT category,
       COUNT(*)                                                         AS transactions,
       ROUND(SUM(COALESCE(ledger_amount, processor_amount)), 0)         AS value_ngn,
       ROUND(SUM(CASE WHEN category = 'amount_mismatch'
                      THEN processor_amount - ledger_amount
                      WHEN category = 'duplicate_settlement'
                      THEN processor_amount * (settlement_rows - 1)
                      WHEN category IN ('unknown_reference', 'settled_but_failed_in_ledger')
                      THEN processor_amount
                      WHEN category = 'missing_in_processor'
                      THEN -ledger_amount
                      ELSE 0 END), 0)                                   AS cash_difference_ngn
FROM recon_detail
GROUP BY category
ORDER BY (category = 'matched') DESC, transactions DESC;
