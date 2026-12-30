-- Q2. Where do transactions fail, and how much of it can we fix?
-- Customer-side failures (no money, wrong PIN, over the KYC limit) need product nudges;
-- system-side failures (bank timeouts, switch down) are engineering and partner problems.
SELECT channel,
       COUNT(*)                                                                   AS attempts,
       ROUND(AVG(CASE WHEN status = 'success' THEN 1 ELSE 0 END), 4)              AS success_rate,
       COUNT(*) FILTER (WHERE status = 'failed')                                  AS failed,
       COUNT(*) FILTER (WHERE failure_reason = 'insufficient_funds')              AS insufficient_funds,
       COUNT(*) FILTER (WHERE failure_reason = 'invalid_pin')                     AS invalid_pin,
       COUNT(*) FILTER (WHERE failure_reason = 'limit_exceeded')                  AS limit_exceeded,
       COUNT(*) FILTER (WHERE failure_reason = 'bank_timeout')                    AS bank_timeout,
       COUNT(*) FILTER (WHERE failure_reason = 'switch_down')                     AS switch_down,
       COUNT(*) FILTER (WHERE status = 'failed' AND failure_reason IS NULL)       AS unknown_reason,
       ROUND(COUNT(*) FILTER (WHERE failure_reason IN ('bank_timeout', 'switch_down'))
             / NULLIF(COUNT(*) FILTER (WHERE status = 'failed'), 0), 4)           AS system_share_of_failures,
       ROUND(SUM(amount_ngn) FILTER (WHERE failure_reason IN ('bank_timeout', 'switch_down')), 0)
                                                                                  AS system_failed_value_ngn
FROM clean_transactions
GROUP BY channel
ORDER BY attempts DESC;
