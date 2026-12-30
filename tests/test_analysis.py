"""Every query is checked against problems planted in the data with known answers.

Run: python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import generate_data  # noqa: E402
import run_analysis  # noqa: E402


class PlantedIssues(unittest.TestCase):
    """Generate a fresh dataset, run the SQL, compare with the ground truth."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        data = Path(cls.tmp.name) / "data"
        generate_data.generate(data)
        cls.truth = json.loads((data / "ground_truth" / "planted_issues.json").read_text())
        cls.con = run_analysis.connect(data)
        cls.q = {name: run_analysis.query(cls.con, name) for name in run_analysis.QUERIES}

    @classmethod
    def tearDownClass(cls):
        cls.con.close()
        cls.tmp.cleanup()

    # Data quality -------------------------------------------------------
    def test_data_quality_finds_exactly_the_planted_rows(self):
        dq = self.q["01_data_quality"].set_index("check_name")
        expected = {"duplicate_txn_id": "duplicate_txn_ids", "orphan_user_id": "orphan_txn_ids",
                    "failed_without_reason": "failed_without_reason"}
        for check, key in expected.items():
            with self.subTest(check=check):
                found = sorted(dq.loc[check, "failing_ids"].split())
                self.assertEqual(found, self.truth["data_quality"][key])
        others = dq.drop(index=list(expected))
        self.assertTrue((others.failing_rows == 0).all(), others)

    def test_clean_view_removes_duplicates_and_orphans(self):
        n_raw, n_ids = self.con.execute("SELECT COUNT(*), COUNT(DISTINCT txn_id) FROM transactions").fetchone()
        n_clean = self.con.execute("SELECT COUNT(*) FROM clean_transactions").fetchone()[0]
        orphans = len(self.truth["data_quality"]["orphan_txn_ids"])
        self.assertEqual(n_raw - n_ids, len(self.truth["data_quality"]["duplicate_txn_ids"]))
        self.assertEqual(n_clean, n_ids - orphans)

    # KPIs -----------------------------------------------------------------
    def test_monthly_kpis_agree_with_pandas(self):
        t = self.con.execute("SELECT * FROM clean_transactions").df()
        ok = t[t.status == "success"]
        k = self.q["02_monthly_kpis"]
        self.assertEqual(len(k), 6)
        self.assertEqual(int(k.attempts.sum()), len(t))
        self.assertAlmostEqual(float(k.tpv_ngn.sum()), round(ok.amount_ngn.sum()), delta=6)
        self.assertAlmostEqual(float(k.fee_revenue_ngn.sum()), round(ok.fee_ngn.sum()), delta=6)
        jun = ok[ok.created_at.dt.month == 6]
        self.assertEqual(int(k.active_users.iloc[-1]), jun.user_id.nunique())

    def test_failure_breakdown_adds_up(self):
        f = self.q["03_failures_by_channel"]
        parts = f[["insufficient_funds", "invalid_pin", "limit_exceeded", "bank_timeout",
                   "switch_down", "unknown_reason"]].sum(axis=1)
        self.assertTrue((parts == f.failed).all())

    # Incident detection -------------------------------------------------
    def test_planted_bank_outage_is_the_top_flag(self):
        inc = self.q["04_bank_incidents"]
        self.assertGreaterEqual(len(inc), 1)
        top = inc.iloc[0]
        self.assertEqual(top.bank, self.truth["incident"]["bank"])
        self.assertEqual(str(pd.Timestamp(top.day).date()), self.truth["incident"]["date"])

    # Reconciliation ---------------------------------------------------------
    def test_reconciliation_finds_every_planted_break_and_nothing_else(self):
        detail = self.con.execute("SELECT ref, category FROM recon_detail WHERE category <> 'matched'").df()
        for category, refs in self.truth["reconciliation"].items():
            with self.subTest(category=category):
                found = sorted(detail.loc[detail.category == category, "ref"])
                self.assertEqual(found, refs)          # 100% recall and 100% precision
        self.assertEqual(len(detail), sum(len(v) for v in self.truth["reconciliation"].values()))

    # Fraud --------------------------------------------------------------------
    def test_fraud_rules_catch_every_planted_case(self):
        fr = self.q["08_fraud_rules"]
        v = fr[fr.rule == "velocity"]
        nd = fr[fr.rule == "new_device_high_value"]
        self.assertEqual(sorted(v.user_id.unique()), sorted(self.truth["fraud"]["velocity_users"]))
        self.assertTrue(set(self.truth["fraud"]["velocity_txns"]) <= set(v.txn_id))
        self.assertEqual(sorted(nd.txn_id), sorted(self.truth["fraud"]["new_device_txns"]))

    # Retention and disputes ---------------------------------------------------
    def test_cohort_rates_are_valid_and_month_zero_is_highest(self):
        c = self.q["06_cohort_retention"]
        self.assertTrue(c.active_rate.between(0, 1).all())
        for _, g in c.groupby("cohort"):
            self.assertEqual(g.sort_values("months_since_signup").active_rate.idxmax(), g.index[0])

    def test_disputes_only_on_disputable_channels(self):
        d = self.q["09_disputes"]
        self.assertEqual(set(d.channel), {"bank_transfer", "card_payment", "pos_withdrawal"})
        self.assertEqual(int(d.disputes.sum()), int(self.con.execute("SELECT COUNT(*) FROM disputes").fetchone()[0]))


class ReconciliationEdgeCases(unittest.TestCase):
    """A hand-built ledger and settlement file, one row per rule."""

    def test_each_category_on_a_tiny_example(self):
        con = duckdb.connect()
        con.execute("""
            CREATE TABLE users AS SELECT 'U1' AS user_id, DATE '2026-01-01' AS signup_date;
            CREATE TABLE transactions AS SELECT * FROM (VALUES
              ('T1','U1',TIMESTAMP '2026-02-01 10:00','bank_transfer',1000.0,'success'),
              ('T2','U1',TIMESTAMP '2026-02-01 10:00','bank_transfer',1000.0,'success'),
              ('T3','U1',TIMESTAMP '2026-02-01 10:00','card_payment', 1000.0,'success'),
              ('T4','U1',TIMESTAMP '2026-02-01 10:00','bill_payment', 1000.0,'success'),
              ('T5','U1',TIMESTAMP '2026-02-01 10:00','bank_transfer',1000.0,'failed'),
              ('T6','U1',TIMESTAMP '2026-02-01 10:00','pos_withdrawal',1000.0,'success'),
              ('T7','U1',TIMESTAMP '2026-02-01 10:00','p2p_transfer', 1000.0,'success'),
              ('T8','U1',TIMESTAMP '2026-02-01 10:00','card_payment', 1000.004,'success')
            ) AS v(txn_id,user_id,created_at,channel,amount_ngn,status);
            CREATE TABLE processor_settlement AS SELECT * FROM (VALUES
              ('T1', DATE '2026-02-02', 1000.0),
              ('T2', DATE '2026-02-02', 1000.0), ('T2', DATE '2026-02-02', 1000.0),
              ('T3', DATE '2026-02-02', 1200.0),
              ('T4', DATE '2026-02-05', 1000.0),
              ('T5', DATE '2026-02-02', 1000.0),
              ('TX', DATE '2026-02-02', 1000.0),
              ('T8', DATE '2026-02-02', 1000.0)
            ) AS v(processor_ref, settlement_date, amount_ngn);
        """)
        con.execute((ROOT / "sql" / "00_views.sql").read_text())
        got = dict(con.execute("SELECT ref, category FROM recon_detail ORDER BY ref").fetchall())
        self.assertEqual(got, {
            "T1": "matched", "T2": "duplicate_settlement", "T3": "amount_mismatch",
            "T4": "late_settlement", "T5": "settled_but_failed_in_ledger",
            "T6": "missing_in_processor", "TX": "unknown_reference",
            "T8": "matched",  # within the 1-kobo tolerance; T7 (P2P) never settles externally
        })


if __name__ == "__main__":
    unittest.main()
