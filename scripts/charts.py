"""Static PNG charts for the README. Called from run_analysis.py."""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
NOTE = "Simulated data"

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold",
    "axes.titlesize": 11, "axes.titlecolor": TEXT, "axes.axisbelow": True, "figure.dpi": 150,
})


def _note(fig):
    fig.text(0.99, 0.01, NOTE, ha="right", va="bottom", fontsize=8, color=MUTED)


def monthly(k: pd.DataFrame, out: Path):
    k = k.copy()
    k["label"] = pd.to_datetime(k.month).dt.strftime("%b")
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.6))
    a1.bar(k.label, k.tpv_ngn / 1e9, color=SERIES[0], width=0.6)
    for x, v in zip(k.label, k.tpv_ngn / 1e9):
        a1.text(x, v, f"₦{v * 1000:,.0f}m", ha="center", va="bottom", fontsize=8, color=TEXT)
    a1.set_title("Successful payment value (TPV) by month")
    a1.set_ylabel("₦ billion")
    a1.grid(axis="x", visible=False)
    a2.plot(k.label, k.success_rate * 100, color=SERIES[0], lw=2, marker="o", ms=6)
    for x, v in zip(k.label, k.success_rate * 100):
        a2.text(x, v + 0.15, f"{v:.1f}%", ha="center", va="bottom", fontsize=8, color=TEXT)
    a2.set_title("Transaction success rate by month")
    a2.set_ylabel("% of attempts")
    lo = (k.success_rate.min() * 100) - 1.5
    a2.set_ylim(lo, 100)
    fig.tight_layout()
    _note(fig)
    fig.savefig(out / "monthly_kpis.png", bbox_inches="tight")
    plt.close(fig)


def failures(f: pd.DataFrame, out: Path):
    reasons = [("insufficient_funds", "Insufficient funds"), ("invalid_pin", "Invalid PIN"),
               ("limit_exceeded", "KYC limit exceeded"), ("bank_timeout", "Bank timeout"),
               ("switch_down", "Switch down")]
    f = f.sort_values("failed")
    fig, ax = plt.subplots(figsize=(9, 3.8))
    left = pd.Series(0.0, index=f.index)
    for i, (col, lab) in enumerate(reasons):
        ax.barh(f.channel.str.replace("_", " "), f[col], left=left, color=SERIES[i], label=lab,
                height=0.6, edgecolor="white", linewidth=2)
        left += f[col]
    for y, (tot, share) in enumerate(zip(f.failed, f.system_share_of_failures)):
        ax.text(tot, y, f"  {int(tot):,} failed · {share:.0%} system-side", va="center", fontsize=8, color=TEXT)
    ax.set_title("Failed transactions by channel and reason")
    ax.set_xlabel("Failed transactions")
    ax.grid(axis="y", visible=False)
    ax.set_xlim(0, left.max() * 1.45)
    ax.legend(ncol=5, fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.18))
    fig.tight_layout()
    _note(fig)
    fig.savefig(out / "failures_by_channel.png", bbox_inches="tight")
    plt.close(fig)


def bank_incident(daily: pd.DataFrame, flags: pd.DataFrame, out: Path, threshold: float = 4.0):
    """Daily z-score of failed transfers per bank: how far above that bank's normal, given the volume."""
    if flags.empty:
        return
    d = daily.copy()
    d["day"] = pd.to_datetime(d.day)
    base = d.groupby("bank")[["failed", "attempts"]].sum()
    d["p"] = d.bank.map(base.failed / base.attempts)
    d["z"] = (d.failed - d.attempts * d.p) / (d.attempts * d.p * (1 - d.p)) ** 0.5
    top = flags.iloc[0]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    for b, g in d.groupby("bank"):
        if b != top.bank:
            ax.plot(g.day, g.z, color="#c8c8c8", lw=0.8)
    g = d[d.bank == top.bank]
    ax.plot(g.day, g.z, color=SERIES[1], lw=1.6)
    ax.axhline(threshold, color=MUTED, lw=1, ls="--")
    ax.text(d.day.min(), threshold + 0.2, f"flag threshold (z = {threshold:g})", color=MUTED, fontsize=8, va="bottom")
    day = pd.Timestamp(top.day)
    ax.annotate(f"{top.bank}, {day:%d %b}: {int(top.failed)} of {int(top.attempts)} transfers failed\n"
                f"({float(top.failure_rate):.0%} vs a normal {float(top.normal_failure_rate):.0%}), z = {float(top.z_score):.1f}",
                xy=(day, float(top.z_score)), xytext=(day + pd.Timedelta(days=10), float(top.z_score) - 0.6),
                fontsize=9, color=TEXT, arrowprops=dict(arrowstyle="-", color=MUTED))
    for r in flags.iloc[1:].itertuples():
        ax.annotate(f"{r.bank}, {pd.Timestamp(r.day):%d %b} (z = {float(r.z_score):.1f}, {int(r.attempts)} attempts)",
                    xy=(pd.Timestamp(r.day), float(r.z_score)), xytext=(pd.Timestamp(r.day) - pd.Timedelta(days=55), float(r.z_score) + 1.2),
                    fontsize=8, color=MUTED, arrowprops=dict(arrowstyle="-", color=MUTED))
    ax.text(d.day.max(), g.z.iloc[-1], f" {top.bank}", color=TEXT, fontsize=9, va="center")
    ax.set_title("How unusual was each day's failure count? Outgoing transfers, by receiving bank")
    ax.set_ylabel("z-score vs bank's normal")
    ax.text(0.01, 0.02, "Grey: the other seven banks", transform=ax.transAxes, color=MUTED, fontsize=8)
    fig.tight_layout()
    _note(fig)
    fig.savefig(out / "bank_incident.png", bbox_inches="tight")
    plt.close(fig)


def recon(r: pd.DataFrame, out: Path):
    labels = {"late_settlement": "Settled late (after T+1)", "missing_in_processor": "In ledger, not settled",
              "amount_mismatch": "Amount differs", "unknown_reference": "Settled, unknown reference",
              "duplicate_settlement": "Settled twice", "settled_but_failed_in_ledger": "Settled, but failed in ledger"}
    e = r[r.category != "matched"].sort_values("transactions")
    fig, ax = plt.subplots(figsize=(9, 3.4))
    ax.barh(e.category.map(labels), e.transactions, color=SERIES[0], height=0.6)
    for y, (n, v) in enumerate(zip(e.transactions, e.value_ngn)):
        ax.text(n, y, f"  {n}  ·  ₦{v/1e6:.1f}m", va="center", fontsize=8, color=TEXT)
    matched = int(r.loc[r.category == "matched", "transactions"].iloc[0])
    ax.set_title(f"Settlement exceptions ({matched:,} transactions matched cleanly)")
    ax.set_xlabel("Transactions")
    ax.set_xlim(0, e.transactions.max() * 1.4)
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    _note(fig)
    fig.savefig(out / "reconciliation_exceptions.png", bbox_inches="tight")
    plt.close(fig)


def cohorts(c: pd.DataFrame, out: Path):
    p = c.pivot(index="cohort", columns="months_since_signup", values="active_rate")
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.imshow(p.values, cmap="Blues", vmin=0, vmax=1, aspect="auto")
    for i in range(p.shape[0]):
        for j in range(p.shape[1]):
            v = p.values[i, j]
            if pd.notna(v):
                ax.text(j, i, f"{v:.0%}", ha="center", va="center", fontsize=8,
                        color="white" if v > 0.55 else TEXT)
    ax.set_xticks(range(p.shape[1]))
    ax.set_xticklabels([f"M{m}" for m in p.columns])
    ax.set_yticks(range(p.shape[0]))
    ax.set_yticklabels([pd.Timestamp(x).strftime("%b %Y") for x in p.index])
    ax.set_xlabel("Months since signup")
    ax.set_title("Share of each signup cohort making a successful transaction")
    ax.grid(False)
    fig.tight_layout()
    _note(fig)
    fig.savefig(out / "cohort_retention.png", bbox_inches="tight")
    plt.close(fig)


def acquisition(r: pd.DataFrame, out: Path):
    fig, ax = plt.subplots(figsize=(7, 3.6))
    order = ["organic", "referral", "agent", "paid_social"]
    ends = []
    for i, ch in enumerate(order):
        row = r[r.acquisition_channel == ch].iloc[0]
        ys = [row.active_month_1 * 100, row.active_month_2 * 100, row.active_month_3 * 100]
        ax.plot([1, 2, 3], ys, color=SERIES[i], lw=2, marker="o", ms=6)
        ends.append([ys[-1], ys[-1], f"{ch.replace('_', ' ')} {ys[-1]:.0f}%"])
    ends.sort()                       # nudge end labels apart so none overlap
    for a, b in zip(ends, ends[1:]):
        if b[1] - a[1] < 3:
            b[1] = a[1] + 3
    for y, ylab, text in ends:
        ax.text(3.06, ylab, text, va="center", fontsize=9, color=TEXT)
    ax.set_xticks([1, 2, 3])
    ax.set_xticklabels(["Month 1", "Month 2", "Month 3"])
    ax.set_xlim(0.8, 3.7)
    ax.set_ylabel("% of users still active")
    ax.set_title("Retention by acquisition channel (Jan–Mar signups)")
    fig.tight_layout()
    _note(fig)
    fig.savefig(out / "retention_by_acquisition.png", bbox_inches="tight")
    plt.close(fig)


def make_charts(o: dict, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    monthly(o["02_monthly_kpis"], out)
    failures(o["03_failures_by_channel"], out)
    bank_incident(o["bank_daily"], o["04_bank_incidents"], out)
    recon(o["05_settlement_reconciliation"], out)
    cohorts(o["06_cohort_retention"], out)
    acquisition(o["07_retention_by_acquisition"], out)
