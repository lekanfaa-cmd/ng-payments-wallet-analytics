"""Load the data into DuckDB, run every SQL file, save results and charts.

Usage:
    python scripts/generate_data.py      # once, creates ./data
    python scripts/run_analysis.py       # writes ./results and ./images
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql"


def connect(data_dir: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    d = str(data_dir).replace("'", "''")
    con.execute(f"""
        CREATE TABLE users AS SELECT * FROM read_csv('{d}/users.csv', header=true,
            columns={{'user_id':'VARCHAR','signup_date':'DATE','state':'VARCHAR','kyc_tier':'INTEGER','acquisition_channel':'VARCHAR'}});
        CREATE TABLE transactions AS SELECT * FROM read_csv('{d}/transactions.csv', header=true,
            columns={{'txn_id':'VARCHAR','user_id':'VARCHAR','created_at':'TIMESTAMP','channel':'VARCHAR',
                      'amount_ngn':'DOUBLE','fee_ngn':'DOUBLE','status':'VARCHAR','failure_reason':'VARCHAR',
                      'counterparty_bank':'VARCHAR','device_id':'VARCHAR'}});
        CREATE TABLE processor_settlement AS SELECT * FROM read_csv('{d}/processor_settlement.csv', header=true,
            columns={{'settlement_id':'VARCHAR','processor_ref':'VARCHAR','settlement_date':'DATE',
                      'amount_ngn':'DOUBLE','fee_ngn':'DOUBLE'}});
        CREATE TABLE disputes AS SELECT * FROM read_csv('{d}/disputes.csv', header=true,
            columns={{'dispute_id':'VARCHAR','txn_id':'VARCHAR','opened_at':'TIMESTAMP','reason':'VARCHAR',
                      'resolved_at':'TIMESTAMP','outcome':'VARCHAR'}});
    """)
    con.execute((SQL / "00_views.sql").read_text())
    return con


def query(con: duckdb.DuckDBPyConnection, name: str) -> pd.DataFrame:
    """Run sql/<name>.sql (a single SELECT) and return a DataFrame."""
    return con.execute((SQL / f"{name}.sql").read_text()).df()


QUERIES = ["01_data_quality", "02_monthly_kpis", "03_failures_by_channel", "04_bank_incidents",
           "05_settlement_reconciliation", "06_cohort_retention", "07_retention_by_acquisition",
           "08_fraud_rules", "09_disputes"]


def run_all(data_dir: Path, results: Path) -> dict[str, pd.DataFrame]:
    con = connect(data_dir)
    results.mkdir(parents=True, exist_ok=True)
    out = {}
    for q in QUERIES:
        df = query(con, q)
        df.to_csv(results / f"{q}.csv", index=False)
        out[q] = df
    exc = con.execute("SELECT * FROM recon_detail WHERE category <> 'matched' ORDER BY category, ref").df()
    exc.to_csv(results / "05_reconciliation_exceptions.csv", index=False)
    out["recon_exceptions"] = exc
    out["incident_day_hourly"] = con.execute("""
        SELECT counterparty_bank AS bank, HOUR(created_at) AS hour, COUNT(*) AS attempts,
               COUNT(*) FILTER (WHERE status = 'failed') AS failed
        FROM clean_transactions
        WHERE channel = 'bank_transfer' AND CAST(created_at AS DATE) = (
            SELECT day FROM read_csv_auto(?) ORDER BY z_score DESC LIMIT 1)
        GROUP BY 1, 2 ORDER BY 1, 2""", [str(results / "04_bank_incidents.csv")]).df() if len(out["04_bank_incidents"]) else None
    out["bank_daily"] = con.execute("""
        SELECT counterparty_bank AS bank, CAST(created_at AS DATE) AS day, COUNT(*) AS attempts,
               COUNT(*) FILTER (WHERE status = 'failed') AS failed
        FROM clean_transactions WHERE channel = 'bank_transfer' GROUP BY 1, 2 ORDER BY 1, 2""").df()
    return out


def key_findings(out: dict[str, pd.DataFrame]) -> dict:
    k = out["02_monthly_kpis"]
    r = out["05_settlement_reconciliation"].set_index("category")
    f = out["03_failures_by_channel"]
    inc = out["04_bank_incidents"]
    ret = out["07_retention_by_acquisition"].set_index("acquisition_channel")
    fr = out["08_fraud_rules"]
    dq = out["01_data_quality"]
    exceptions = r.drop(index="matched", errors="ignore")
    return {
        "transactions_analysed": int(k.attempts.sum()),
        "tpv_ngn_total": float(k.tpv_ngn.sum()),
        "tpv_first_month": float(k.tpv_ngn.iloc[0]), "tpv_last_month": float(k.tpv_ngn.iloc[-1]),
        "success_rate_overall": round(float(k.successful.sum() / k.attempts.sum()), 4),
        "fee_revenue_ngn_total": float(k.fee_revenue_ngn.sum()),
        "failed_total": int(f.failed.sum()),
        "system_failures": int((f.bank_timeout + f.switch_down).sum()),
        "system_failed_value_ngn": float(f.system_failed_value_ngn.sum()),
        "dq_checks_failed": int((dq.result == "FAIL").sum()),
        "dq_rows_affected": int(dq.failing_rows.sum()),
        "incident_flags": inc[["bank", "day", "attempts", "failed", "failure_rate", "normal_failure_rate", "z_score"]]
                          .astype(str).to_dict("records"),
        "recon_matched": int(r.loc["matched", "transactions"]),
        "recon_exceptions": int(exceptions.transactions.sum()),
        "recon_exception_value_ngn": float(exceptions.value_ngn.sum()),
        "recon_by_category": {c: int(v) for c, v in exceptions.transactions.items()},
        "retention_m3_by_channel": {c: float(v) for c, v in ret.active_month_3.items()},
        "fraud_flagged_txns": int(len(fr)),
        "fraud_flagged_users": int(fr.user_id.nunique()),
        "fraud_flagged_value_ngn": float(fr.amount_ngn.sum()),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--results", default=str(ROOT / "results"))
    ap.add_argument("--images", default=str(ROOT / "images"))
    a = ap.parse_args()
    out = run_all(Path(a.data), Path(a.results))
    kf = key_findings(out)
    (Path(a.results) / "key_findings.json").write_text(json.dumps(kf, indent=2, default=str))
    from charts import make_charts  # noqa: E402  (same folder)
    make_charts(out, Path(a.images))
    print(json.dumps(kf, indent=2, default=str))
