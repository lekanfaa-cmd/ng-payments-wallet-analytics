# Mobile Wallet & Payments Analytics (Nigeria, simulated)

[![CI](https://github.com/lekanfaa-cmd/ng-payments-wallet-analytics/actions/workflows/ci.yml/badge.svg)](https://github.com/lekanfaa-cmd/ng-payments-wallet-analytics/actions)
![SQL](https://img.shields.io/badge/SQL-DuckDB-orange) ![Python](https://img.shields.io/badge/Python-pandas%20%7C%20matplotlib-blue) ![License](https://img.shields.io/badge/license-MIT-green)

The analysis a payments or fintech data team runs every month, in **SQL (DuckDB)** and **Python**, on six months of
transactions from a simulated Nigerian mobile wallet: 15,000 users, 207,000 transactions and ₦3.15 billion
of successful payment value.

It covers the questions operations, finance, risk and growth teams ask: Are payments succeeding? Why do they fail?
Did a partner bank have an outage? Does the processor's settlement file agree with our ledger? Which transactions look
like fraud? Which users stay?

> **About the data.** Everything is simulated by [`scripts/generate_data.py`](scripts/generate_data.py). Problems
> were planted on purpose (duplicates, a bank outage, settlement breaks, fraud patterns) so the SQL can be **tested
> against known answers**. See [`data/README.md`](data/README.md). Bank names are placeholders. Figures describe the
> simulation, not any real company.

## Key findings

| Area | Finding |
|---|---|
| Growth | Successful payment value grew from **₦163m in January to ₦913m in June** as active users rose from 1,447 to 9,141. Value per active user held steady at about ₦100k a month. |
| Reliability | **95.2%** of 207,284 attempts succeeded. Bank transfers were the weakest channel at **90.7%**. |
| Why payments fail | Half of all bank-transfer failures (**1,965 of 3,970**, ₦208m of attempted value) were Tier 1 users hitting their KYC limit. That is a product problem: prompting users to upgrade KYC before a large transfer would recover more than any engineering fix. |
| Fixable failures | **24%** of failures (2,389) were system-side (bank timeouts, switch down), with ₦45.8m of payments not completed. |
| Partner incident | **Bank C on 14 March:** 13 of 26 transfers failed (50% against a normal 9%), z-score 7.3. One other day was flagged (Bank D, 6 March, 5 failures out of only 11 attempts, z = 4.3), which looks like normal noise on low volume and is a low priority to investigate. |
| Settlement | **99,720** transactions matched the processor file cleanly. **180** exceptions worth ₦5.6m need follow-up, including ₦1.15m settled against references the ledger has never seen and ₦0.89m of successful transactions the processor never settled. |
| Fraud | Two rules flagged **22 users** and ₦11.6m: 12 velocity bursts (5+ transfers worth ₦200k+ within 10 minutes) and 10 high-value transfers from a brand-new device. Every planted case was caught, with no false-positive users. At transaction level, the velocity windows also picked up 4 ordinary transfers made just before a burst. An investigator would clear those in seconds. |
| Retention | About 92% of each signup cohort transacts in its first month, 70% in month 1 and about 46% by month 3. **Paid-social users retain at about half the rate of referrals** (28% vs 54% active in month 3), so referral spend buys more lasting users. |
| Disputes | 273 disputes, about 37 per 10,000 successful transactions. Median resolution is 34 to 40 hours, and 75% to 83% are resolved within the 72-hour target. |

## Charts

![Monthly KPIs](images/monthly_kpis.png)
![Failures by channel](images/failures_by_channel.png)
![Bank incident](images/bank_incident.png)
![Settlement exceptions](images/reconciliation_exceptions.png)
![Cohort retention](images/cohort_retention.png)
![Retention by acquisition channel](images/retention_by_acquisition.png)

## Business questions and queries

| # | Question | Query | Techniques |
|---|---|---|---|
| 0 | Can we trust the data? | [`01_data_quality.sql`](sql/01_data_quality.sql) | Seven checks (duplicates, orphans, missing reasons, fees on failed payments…), affected IDs listed for fixing at source |
| 1 | How are volume, value, success rate and revenue trending? | [`02_monthly_kpis.sql`](sql/02_monthly_kpis.sql) | `FILTER` aggregates, take rate in basis points, `LAG` for month-on-month growth |
| 2 | Where do payments fail, and how much can we fix? | [`03_failures_by_channel.sql`](sql/03_failures_by_channel.sql) | Failure reasons split into customer-side and system-side |
| 3 | Did a partner bank have a bad day? | [`04_bank_incidents.sql`](sql/04_bank_incidents.sql) | Daily failure counts against each bank's baseline, binomial z-score |
| 4 | Does the processor's settlement file agree with our ledger? | [`00_views.sql`](sql/00_views.sql) (`recon_detail`), [`05_settlement_reconciliation.sql`](sql/05_settlement_reconciliation.sql) | Two-sided match, six exception categories, cash impact |
| 5 | Do users keep transacting after they sign up? | [`06_cohort_retention.sql`](sql/06_cohort_retention.sql) | Monthly signup cohorts, `DATE_DIFF` by month |
| 6 | Which acquisition channels bring users who stay? | [`07_retention_by_acquisition.sql`](sql/07_retention_by_acquisition.sql) | Month 1/2/3 activity flags per user |
| 7 | Which transactions should the fraud team look at first? | [`08_fraud_rules.sql`](sql/08_fraud_rules.sql) | `RANGE` window over 10 minutes (velocity), first-seen device per user |
| 8 | How many customers complain, and how fast are they helped? | [`09_disputes.sql`](sql/09_disputes.sql) | Disputes per 10k transactions, refund rate, median resolution time, share within 72 h |

Outputs for every query are in [`results/`](results), including the full list of
[reconciliation exceptions](results/05_reconciliation_exceptions.csv) and [flagged transactions](results/08_fraud_rules.csv).

## Metric definitions

| Metric | Definition |
|---|---|
| TPV (total payment value) | Sum of `amount_ngn` for successful transactions |
| Success rate | Successful ÷ all attempts |
| Take rate | Fee revenue ÷ TPV, in basis points |
| Active user | A user with at least one successful transaction in the month |
| System-side failure | Failure reason `bank_timeout` or `switch_down` |
| Settlement match | One processor row per successful ledger transaction, same amount (±₦0.01), settled by T+1 |

## How it is tested

[`tests/test_analysis.py`](tests/test_analysis.py) regenerates the dataset, runs the SQL and checks it against the planted answers:

- The data-quality checks list exactly the planted duplicate, orphan and missing-reason rows.
- Every settlement exception category matches the planted set exactly (100% recall and precision), with nothing else flagged.
- The planted Bank C outage is the top incident.
- Both fraud rules catch every planted case, and the velocity rule flags no other users.
- KPIs agree with an independent pandas calculation, and failure reasons add up to total failures.
- A hand-built eight-row ledger checks each reconciliation rule, including the ₦0.01 rounding tolerance.

GitHub Actions runs the tests and the full analysis on every push.

## Run it

```bash
pip install -r requirements.txt
python scripts/generate_data.py    # ~20 s, writes data/
python scripts/run_analysis.py     # writes results/ and images/
python -m unittest discover -s tests -v
```

## Project layout

```
sql/        nine analyses plus shared views (DuckDB SQL)
scripts/    data generator, analysis runner, charts
tests/      tests against the planted answers
results/    query outputs (CSV) and key_findings.json
images/     charts used above
data/       sample and data notes (full data is generated)
```

## Author

Francis Ajayi · [LinkedIn](https://www.linkedin.com/in/francisajayi) · [GitHub](https://github.com/lekanfaa-cmd)
