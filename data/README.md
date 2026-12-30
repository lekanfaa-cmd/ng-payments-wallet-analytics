# Data

All data in this project is **simulated** by [`scripts/generate_data.py`](../scripts/generate_data.py)
(fixed seed, so every run produces the same dataset). No real customer, bank or company data is used.
Bank names are placeholders (Bank A to Bank H).

The full files are not committed (about 22 MB). Rebuild them in about 20 seconds:

```bash
python scripts/generate_data.py
```

| File | Rows | What it is |
|---|---|---|
| `users.csv` | 15,000 | Wallet users: signup date, state, KYC tier (1–3), acquisition channel |
| `transactions.csv` | 207,297 | Every attempt Jan–Jun 2026: channel, amount, fee, status, failure reason, receiving bank, device |
| `processor_settlement.csv` | 99,875 | The payment processor's settlement file, to reconcile against the ledger |
| `disputes.csv` | 273 | Customer complaints with outcome and resolution time |
| `ground_truth/planted_issues.json` | – | Every problem planted on purpose (see below) |
| `sample_transactions.csv` | 1,000 | The first 1,000 transactions, committed so you can look without running anything |

## Problems planted on purpose

| Area | What was planted |
|---|---|
| Data quality | 8 duplicated transaction rows, 5 transactions for user IDs that don't exist, 6 failed transactions with no failure reason |
| Partner incident | Bank C's switch fails 70% of incoming transfers between 09:00 and 17:00 on 14 March |
| Settlement | 40 successful transactions missing from the processor file, 30 with a different amount, 15 settled twice, 60 settled late, 10 settled although they failed in the ledger, 25 references the ledger has never seen |
| Fraud | 12 users with bursts of six large transfers inside about eight minutes; 10 transfers of ₦500k+ from a brand-new device |

The tests regenerate the data and check that the SQL finds exactly these, and nothing else where that is the claim.
