"""Generate a simulated mobile-wallet dataset with known, planted problems.

Everything here is synthetic. The point is not realism for its own sake but a
dataset where the right answers are known in advance: every data-quality
issue, reconciliation break and fraud pattern below is planted deliberately
and written to data/ground_truth/, so the SQL can be tested against it.

Usage:
    python scripts/generate_data.py               # writes ./data
    python scripts/generate_data.py --out /tmp/x  # anywhere else
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 2026
START = pd.Timestamp("2026-01-01")
CUTOFF = pd.Timestamp("2026-06-30 23:59:59")
N_USERS = 15000

STATES = ["Lagos", "Ogun", "Oyo", "Rivers", "FCT", "Kano", "Kaduna", "Enugu", "Anambra", "Delta"]
STATE_P = [0.38, 0.09, 0.08, 0.08, 0.10, 0.07, 0.05, 0.05, 0.05, 0.05]
ACQ = ["organic", "referral", "agent", "paid_social"]
ACQ_P = [0.35, 0.25, 0.22, 0.18]
BANKS = [f"Bank {c}" for c in "ABCDEFGH"]
BANK_P = [0.20, 0.17, 0.15, 0.13, 0.11, 0.10, 0.08, 0.06]

# channel: (share, median amount in naira, lognormal sigma, base failure rate)
CHANNELS = {
    "p2p_transfer":   (0.30,  8_000, 0.9, 0.025),
    "bank_transfer":  (0.22, 25_000, 1.0, 0.045),
    "card_payment":   (0.12, 12_000, 0.9, 0.060),
    "bill_payment":   (0.12,  6_000, 0.7, 0.035),
    "airtime":        (0.18,  1_000, 0.8, 0.020),
    "pos_withdrawal": (0.06, 15_000, 0.7, 0.050),
}
FAIL_REASONS = ["insufficient_funds", "bank_timeout", "invalid_pin", "switch_down"]
FAIL_P = [0.50, 0.25, 0.17, 0.08]
SETTLED_CHANNELS = ["bank_transfer", "card_payment", "bill_payment", "pos_withdrawal"]

# Planted incident: Bank C's switch degrades for eight hours.
INCIDENT_BANK = "Bank C"
INCIDENT_START = pd.Timestamp("2026-03-14 09:00")
INCIDENT_END = pd.Timestamp("2026-03-14 17:00")


def fee(channel: np.ndarray, amount: np.ndarray) -> np.ndarray:
    """Simulated fee schedule (not any real provider's)."""
    f = np.zeros(len(amount))
    bt = channel == "bank_transfer"
    f[bt] = np.select([amount[bt] <= 5_000, amount[bt] <= 50_000], [10, 25], 50)
    pos = channel == "pos_withdrawal"
    f[pos] = np.minimum(np.round(amount[pos] * 0.005, 2), 100)
    return f


def make_users(rng: np.random.Generator) -> pd.DataFrame:
    # Signups grow through the half-year: later days are more likely.
    days = np.arange((CUTOFF.normalize() - START).days + 1)
    w = 1 + days / days.max() * 1.5
    signup = START + pd.to_timedelta(rng.choice(days, N_USERS, p=w / w.sum()), unit="D")
    return pd.DataFrame({
        "user_id": [f"U{i:05d}" for i in range(1, N_USERS + 1)],
        "signup_date": signup.date,
        "state": rng.choice(STATES, N_USERS, p=STATE_P),
        "kyc_tier": rng.choice([1, 2, 3], N_USERS, p=[0.45, 0.40, 0.15]),
        "acquisition_channel": rng.choice(ACQ, N_USERS, p=ACQ_P),
    })


def make_transactions(rng: np.random.Generator, users: pd.DataFrame) -> pd.DataFrame:
    rows = []
    ch_names = list(CHANNELS)
    ch_p = np.array([CHANNELS[c][0] for c in ch_names])
    day_w = np.ones(31)
    day_w[24:] = 1.8                      # salary week at month end
    hour_w = np.array([1, 1, 1, 1, 1, 2, 4, 7, 9, 10, 10, 10, 10, 10, 9, 9, 9, 9, 10, 10, 8, 6, 4, 2], float)
    hour_w /= hour_w.sum()

    for u in users.itertuples(index=False):
        signup = pd.Timestamp(u.signup_date)
        # Activity: monthly mean depends on KYC tier; churn is a monthly hazard.
        lam = {1: 3.0, 2: 6.0, 3: 10.0}[u.kyc_tier] * rng.gamma(2.0, 0.5)
        churn = {"organic": 0.20, "referral": 0.15, "agent": 0.18, "paid_social": 0.32}[u.acquisition_channel]
        month = signup.to_period("M")
        first = True
        while month <= CUTOFF.to_period("M"):
            n = rng.poisson(lam * (1.3 if first else 1.0))
            m_start = max(month.start_time, signup)
            m_end = min(month.end_time, CUTOFF)
            span_days = (m_end.normalize() - m_start.normalize()).days + 1
            if n and span_days > 0:
                offs = np.arange(span_days)
                dom = (m_start.normalize() + pd.to_timedelta(offs, unit="D")).day - 1
                p = day_w[dom] / day_w[dom].sum()
                d = rng.choice(offs, n, p=p)
                h = rng.choice(24, n, p=hour_w)
                s = rng.integers(0, 3600, n)
                ts = m_start.normalize() + pd.to_timedelta(d, unit="D") + pd.to_timedelta(h, unit="h") + pd.to_timedelta(s, unit="s")
                ts = ts[(ts >= signup) & (ts <= CUTOFF)]
                for t in ts:
                    rows.append((u.user_id, t, u.kyc_tier))
            if rng.random() < churn:
                break
            month += 1
            first = False

    tx = pd.DataFrame(rows, columns=["user_id", "created_at", "kyc_tier"])
    n = len(tx)
    tx["channel"] = rng.choice(ch_names, n, p=ch_p)
    med = tx["channel"].map({c: v[1] for c, v in CHANNELS.items()}).to_numpy()
    sig = tx["channel"].map({c: v[2] for c, v in CHANNELS.items()}).to_numpy()
    amt = np.round(med * np.exp(rng.normal(0, sig)), -1)
    amt = np.clip(amt, 50, 2_000_000)
    amt[tx["channel"].eq("airtime").to_numpy()] = np.clip(amt[tx["channel"].eq("airtime").to_numpy()], 50, 20_000)
    tx["amount_ngn"] = amt
    tx["counterparty_bank"] = np.where(tx["channel"].eq("bank_transfer"), rng.choice(BANKS, n, p=BANK_P), None)

    # Status
    base = tx["channel"].map({c: v[3] for c, v in CHANNELS.items()}).to_numpy()
    failed = rng.random(n) < base
    reason = np.where(failed, rng.choice(FAIL_REASONS, n, p=FAIL_P), None).astype(object)
    over_limit = (tx["kyc_tier"].eq(1) & tx["amount_ngn"].gt(50_000)).to_numpy() & (rng.random(n) < 0.7)
    failed |= over_limit
    reason[over_limit] = "limit_exceeded"
    inc = (tx["counterparty_bank"].eq(INCIDENT_BANK) & tx["created_at"].between(INCIDENT_START, INCIDENT_END)).to_numpy()
    hit = inc & (rng.random(n) < 0.7)
    failed |= hit
    reason[hit] = "bank_timeout"
    status = np.where(failed, "failed", "success").astype(object)
    rev = (~failed) & tx["channel"].eq("bank_transfer").to_numpy() & (rng.random(n) < 0.005)
    status[rev] = "reversed"
    tx["status"] = status
    tx["failure_reason"] = reason
    tx["fee_ngn"] = np.where(status == "success", fee(tx["channel"].to_numpy(), amt), 0.0)
    tx = tx.drop(columns="kyc_tier").sort_values("created_at").reset_index(drop=True)
    return tx


def assign_devices(rng: np.random.Generator, tx: pd.DataFrame, users: pd.DataFrame) -> pd.DataFrame:
    dev = {u: f"D{u[1:]}-1" for u in users.user_id}
    tx["device_id"] = tx["user_id"].map(dev)
    # 3% of users change phone once, with ordinary spending afterwards.
    changers = rng.choice(users.user_id, int(0.03 * len(users)), replace=False)
    for u in changers:
        idx = tx.index[tx.user_id == u]
        if len(idx) >= 4:
            cut = idx[len(idx) // 2]
            tx.loc[idx[idx >= cut], "device_id"] = f"D{u[1:]}-2"
    return tx


def plant_fraud(rng, tx, users):
    """Velocity bursts and new-device high-value transfers."""
    truth = {"velocity_users": [], "new_device_txns": []}
    stats = tx.groupby("user_id").created_at.agg(["size", "max"])
    # Users with some history whose last activity is well before the cut-off,
    # so every planted event falls naturally inside the period.
    pool = stats[(stats["size"] >= 6) & (stats["max"] < CUTOFF - pd.Timedelta(days=10))].index.tolist()
    picks = rng.choice(pool, 22, replace=False)
    extra = []
    for u in picks[:12]:
        base = tx[tx.user_id == u].created_at.sample(1, random_state=int(rng.integers(1e9))).iloc[0]
        base = min(base, CUTOFF - pd.Timedelta(minutes=30))
        dev = tx.loc[tx.user_id == u, "device_id"].iloc[-1]
        for k in range(6):
            extra.append(dict(user_id=u, created_at=base + pd.Timedelta(seconds=int(k * 80 + rng.integers(0, 40))),
                              channel="bank_transfer", amount_ngn=float(rng.integers(40, 90) * 1000),
                              counterparty_bank=str(rng.choice(BANKS)), status="success", failure_reason=None,
                              fee_ngn=50.0, device_id=dev, _tag="velocity"))
        truth["velocity_users"].append(u)
    for j, u in enumerate(picks[12:]):
        last = tx[tx.user_id == u].created_at.max()
        t = last + pd.Timedelta(hours=int(rng.integers(2, 72)), seconds=int(rng.integers(0, 3600)))
        extra.append(dict(user_id=u, created_at=t, channel="bank_transfer",
                          amount_ngn=float(rng.integers(500, 900) * 1000), counterparty_bank=str(rng.choice(BANKS)),
                          status="success", failure_reason=None, fee_ngn=50.0,
                          device_id=f"D{u[1:]}-X{j}", _tag="new_device"))
    ex = pd.DataFrame(extra)
    tx = pd.concat([tx.assign(_tag=None), ex], ignore_index=True).sort_values("created_at").reset_index(drop=True)
    tx["txn_id"] = [f"T{i:07d}" for i in range(1, len(tx) + 1)]
    truth["new_device_txns"] = tx.loc[tx._tag == "new_device", "txn_id"].tolist()
    truth["velocity_txns"] = tx.loc[tx._tag == "velocity", "txn_id"].tolist()
    return tx.drop(columns="_tag"), truth


def make_settlement(rng, tx):
    elig = tx[tx.channel.isin(SETTLED_CHANNELS) & tx.status.eq("success")].copy()
    ids = elig.txn_id.to_numpy()
    picks = rng.choice(ids, 40 + 30 + 15 + 60, replace=False)
    missing, mismatch, dup, late = picks[:40], picks[40:70], picks[70:85], picks[85:]
    s = elig[~elig.txn_id.isin(missing)][["txn_id", "created_at", "amount_ngn", "fee_ngn"]].copy()
    s["settlement_date"] = (s.created_at.dt.normalize() + pd.Timedelta(days=1)).dt.date
    lm = s.txn_id.isin(late)
    s.loc[lm, "settlement_date"] = (s.loc[lm, "created_at"].dt.normalize()
                                    + pd.to_timedelta(rng.integers(3, 8, lm.sum()), unit="D")).dt.date
    mm = s.txn_id.isin(mismatch)
    delta = rng.integers(5, 500, mm.sum()) * 10 * rng.choice([-1, 1], mm.sum())
    s.loc[mm, "amount_ngn"] = s.loc[mm, "amount_ngn"] + delta
    s.loc[mm, "amount_ngn"] = s.loc[mm, "amount_ngn"].clip(lower=10)
    s = pd.concat([s, s[s.txn_id.isin(dup)]], ignore_index=True)
    # Settled by the processor but failed in our ledger.
    failed_ids = rng.choice(tx[tx.channel.isin(SETTLED_CHANNELS) & tx.status.eq("failed")].txn_id, 10, replace=False)
    f = tx[tx.txn_id.isin(failed_ids)][["txn_id", "created_at", "amount_ngn"]].copy()
    f["fee_ngn"] = 0.0
    f["settlement_date"] = (f.created_at.dt.normalize() + pd.Timedelta(days=1)).dt.date
    # Settled by the processor with a reference we have never seen.
    unk = pd.DataFrame({
        "txn_id": [f"T9{i:06d}" for i in range(1, 26)],
        "created_at": START + pd.to_timedelta(rng.integers(0, 180 * 86400, 25), unit="s"),
        "amount_ngn": rng.integers(10, 900, 25) * 100.0,
        "fee_ngn": 25.0,
    })
    unk["settlement_date"] = (unk.created_at.dt.normalize() + pd.Timedelta(days=1)).dt.date
    s = pd.concat([s, f, unk], ignore_index=True).sample(frac=1, random_state=int(rng.integers(1e9)))
    s = s.rename(columns={"txn_id": "processor_ref"}).drop(columns="created_at").reset_index(drop=True)
    s.insert(0, "settlement_id", [f"S{i:07d}" for i in range(1, len(s) + 1)])
    truth = {
        "missing_in_processor": sorted(missing.tolist()),
        "amount_mismatch": sorted(mismatch.tolist()),
        "duplicate_settlement": sorted(dup.tolist()),
        "late_settlement": sorted(late.tolist()),
        "settled_but_failed_in_ledger": sorted(failed_ids.tolist()),
        "unknown_reference": sorted(unk.txn_id.tolist()),
    }
    return s[["settlement_id", "processor_ref", "settlement_date", "amount_ngn", "fee_ngn"]], truth


def make_disputes(rng, tx):
    elig = tx[tx.channel.isin(["card_payment", "bank_transfer", "pos_withdrawal"]) & tx.status.eq("success")]
    d = elig.sample(frac=0.004, random_state=int(rng.integers(1e9)))[["txn_id", "created_at", "channel"]].copy()
    n = len(d)
    d["opened_at"] = d.created_at + pd.to_timedelta(rng.integers(1, 10 * 24, n), unit="h")
    d["reason"] = rng.choice(["debited_not_credited", "unauthorised", "duplicate_charge", "goods_not_received"],
                             n, p=[0.45, 0.25, 0.15, 0.15])
    hours = np.round(np.exp(rng.normal(np.log(40), 0.8, n)), 1)
    d["resolved_at"] = d.opened_at + pd.to_timedelta(hours, unit="h")
    d["outcome"] = rng.choice(["refunded", "rejected"], n, p=[0.62, 0.38])
    pending = d.resolved_at > CUTOFF
    d.loc[pending, "resolved_at"] = pd.NaT
    d.loc[pending, "outcome"] = "pending"
    d = d[d.opened_at <= CUTOFF].sort_values("opened_at").reset_index(drop=True)
    d.insert(0, "dispute_id", [f"DP{i:05d}" for i in range(1, len(d) + 1)])
    return d[["dispute_id", "txn_id", "opened_at", "reason", "resolved_at", "outcome"]]


def plant_quality_issues(rng, tx, protected):
    pool = tx[~tx.txn_id.isin(protected)]
    dups = pool[pool.status.eq("success")].sample(8, random_state=int(rng.integers(1e9)))
    orphans = pool[pool.channel.eq("airtime") & ~pool.txn_id.isin(dups.txn_id)].sample(5, random_state=int(rng.integers(1e9)))
    tx.loc[tx.txn_id.isin(orphans.txn_id), "user_id"] = [f"U9{i:04d}" for i in range(1, 6)]
    nullr = pool[pool.status.eq("failed")].sample(6, random_state=int(rng.integers(1e9)))
    tx.loc[tx.txn_id.isin(nullr.txn_id), "failure_reason"] = None
    tx = pd.concat([tx, dups], ignore_index=True).sort_values(["created_at", "txn_id"]).reset_index(drop=True)
    return tx, {
        "duplicate_txn_ids": sorted(dups.txn_id.tolist()),
        "orphan_txn_ids": sorted(orphans.txn_id.tolist()),
        "failed_without_reason": sorted(nullr.txn_id.tolist()),
    }


def generate(out: Path, seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    users = make_users(rng)
    tx = make_transactions(rng, users)
    tx = assign_devices(rng, tx, users)
    tx, fraud = plant_fraud(rng, tx, users)
    settle, recon = make_settlement(rng, tx)
    disputes = make_disputes(rng, tx)
    protected = set(sum(recon.values(), [])) | set(fraud["velocity_txns"]) | set(fraud["new_device_txns"]) | set(disputes.txn_id)
    tx, dq = plant_quality_issues(rng, tx, protected)

    cols = ["txn_id", "user_id", "created_at", "channel", "amount_ngn", "fee_ngn", "status",
            "failure_reason", "counterparty_bank", "device_id"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "ground_truth").mkdir(exist_ok=True)
    users.to_csv(out / "users.csv", index=False)
    tx[cols].to_csv(out / "transactions.csv", index=False)
    settle.to_csv(out / "processor_settlement.csv", index=False)
    disputes.to_csv(out / "disputes.csv", index=False)
    truth = {"data_quality": dq, "reconciliation": recon, "fraud": fraud,
             "incident": {"bank": INCIDENT_BANK, "date": str(INCIDENT_START.date()),
                          "start_hour": INCIDENT_START.hour, "end_hour": INCIDENT_END.hour}}
    (out / "ground_truth" / "planted_issues.json").write_text(json.dumps(truth, indent=2))
    return {"users": len(users), "transactions": len(tx), "settlement_rows": len(settle), "disputes": len(disputes)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1] / "data"))
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args()
    print(generate(Path(a.out), a.seed))
