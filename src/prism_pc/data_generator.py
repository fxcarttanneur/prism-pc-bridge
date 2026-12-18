"""Deterministic generator for the CHF 500M GWP synthetic Swiss P&C insurer (Q1–Q4 2026).

Run ``python -m prism_pc.data_generator [--out data/synthetic]`` to (re)write:

* ``gl_postings_q1_q4.csv``   – balanced double-entry GL (premiums, claims, expenses, cash).
* ``cost_center_drivers.csv`` – step-down, classification and LoB allocation drivers.
* ``claims_triangles.csv``    – historical annual and 2026 accident-quarter paid/incurred triangles.
* ``snb_yield_curves.csv``    – CHF risk-free spot curves plus illiquidity adjustment.

Every random draw comes from ``np.random.default_rng(SEED)`` in a fixed order, so the output
is byte-for-byte reproducible (CLAUDE.md §2).
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from prism_pc import assumptions as A

DEFAULT_OUT = Path("data/synthetic")
FILES = {
    "gl": "gl_postings_q1_q4.csv",
    "drivers": "cost_center_drivers.csv",
    "triangles": "claims_triangles.csv",
    "curves": "snb_yield_curves.csv",
}

ACCOUNT_MIX: dict[str, tuple[float, ...]] = {
    # shares of accounts 6000, 6100, 6200, 6300, 6500
    "FACILITIES": (0.20, 0.03, 0.70, 0.02, 0.05),
    "HR": (0.75, 0.05, 0.05, 0.10, 0.05),
    "IT": (0.40, 0.50, 0.03, 0.04, 0.03),
    "LEGAL": (0.50, 0.03, 0.02, 0.42, 0.03),
    "ACTUARIAL": (0.80, 0.10, 0.02, 0.05, 0.03),
    "CLAIMS": (0.70, 0.10, 0.03, 0.12, 0.05),
    "DISTRIBUTION": (0.70, 0.05, 0.05, 0.05, 0.15),
    "OPERATIONS": (0.65, 0.20, 0.04, 0.03, 0.08),
    "INVESTMENTS": (0.55, 0.15, 0.02, 0.25, 0.03),
    "CORPORATE": (0.55, 0.05, 0.05, 0.25, 0.10),
}
NON_COMMISSION_ACCOUNTS = ("6000", "6100", "6200", "6300", "6500")


def _cents(x: float) -> float:
    return float(np.round(x, 2))


def _split_exact(total: float, shares: np.ndarray) -> list[float]:
    """Split ``total`` (cents) by ``shares`` so the rounded parts add back exactly."""
    parts = [_cents(total * s) for s in shares[:-1]]
    parts.append(_cents(total - sum(parts)))
    return parts


def accident_quarter_exposure(lob: A.LineOfBusiness, written: dict[int, float]) -> dict[int, float]:
    """Risk-weighted premium exposed in each accident quarter (drives a priori ultimates)."""
    exposure: dict[int, float] = {}
    for cohort, gwp in written.items():
        for q, w in A.revenue_weights(lob, cohort).items():
            exposure[q] = exposure.get(q, 0.0) + gwp * w
    return exposure


def written_premium(lob: A.LineOfBusiness) -> dict[int, float]:
    """GWP written at the start of each ledger quarter, rounded to cents; each year sums to its plan."""
    out: dict[int, float] = {}
    for yi, year in enumerate(A.LEDGER_YEARS):
        parts = _split_exact(_cents(A.period_gwp(lob, year)), np.asarray(lob.written_split))
        for q, p in enumerate(parts):
            out[4 * yi + q + 1] = p
    return out


def cost_scale() -> dict[int, float]:
    """Operating-cost scale per ledger quarter.

    With a back-book the entity starts writing on 1 January 2025 and scales its cost base with the
    in-force book (LGAAP earned premium relative to a full year's run-rate); from 2026 it runs at
    full scale. Without a back-book every quarter is at full scale.
    """
    scale = {t: 1.0 for t in range(1, A.N_PERIODS + 1)}
    if not A.BACK_BOOK:
        return scale
    first = A.LEDGER_YEARS[0]
    run_rate = sum(A.period_gwp(lob, first) for lob in A.LINES) / 4.0
    written = [written_premium(lob) for lob in A.LINES]
    for t in range(1, 5):
        earned = sum(w[c] * A.lgaap_earning_weights(c).get(t, 0.0) for w in written for c in range(1, 5))
        scale[t] = min(1.0, earned / run_rate) / (1.0 + A.HIST_PREMIUM_GROWTH)
    return scale


# --------------------------------------------------------------------------------------


def generate_yield_curves(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for q in A.PERIODS:
        base = A.curve_for_period(q)
        noise = rng.normal(0.0, 0.0002, size=len(base))
        rf = np.maximum(np.round(base + noise, 6), 0.0002)
        for tenor, r in zip(A.CURVE_TENORS, rf):
            rows.append({
                "quarter": q,
                "valuation_date": A.PERIOD_END[q],
                "tenor_years": float(tenor),
                "rf_spot": float(r),
                "illiquidity_adj": A.ILLIQUIDITY_ADJ,
                "discount_rate": float(np.round(r + A.ILLIQUIDITY_ADJ, 6)),
            })
    return pd.DataFrame(rows)


def generate_drivers(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for q in A.PERIODS:
        for sender, receivers in A.STEP_DOWN_UNITS.items():
            for receiver, units in receivers.items():
                rows.append({"quarter": q, "stage": "step_down", "sender": sender, "receiver": receiver,
                             "driver": A.STEP_DOWN_DRIVER[sender],
                             "units": float(np.round(units * (1 + rng.uniform(-0.05, 0.05)), 2))})
        for sender, receivers in A.CLASSIFICATION_UNITS.items():
            for receiver, units in receivers.items():
                rows.append({"quarter": q, "stage": "classification", "sender": sender, "receiver": receiver,
                             "driver": "functional_activity_share", "units": float(units)})
        for bucket, receivers in A.LOB_DRIVER_UNITS.items():
            for lob, units in receivers.items():
                u = units * (1 + rng.uniform(-0.03, 0.03))
                if q == A.SHOCK_PERIOD and lob == "COMLIAB" and bucket == "B65_MAINT":
                    u *= A.Q3_COMLIAB_DRIVER_SHOCK
                rows.append({"quarter": q, "stage": "lob_allocation", "sender": bucket, "receiver": lob,
                             "driver": A.LOB_DRIVER_NAME[bucket], "units": float(np.round(u, 2))})
    return pd.DataFrame(rows)


def generate_historical_triangles(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    n_dev = 10
    last_ay = A.HIST_ACCIDENT_YEARS[-1]
    for lob in A.LINES:
        cum_true = np.asarray(lob.true_cum_paid)
        inc_true = np.diff(np.concatenate([[0.0], cum_true]))
        for ay in A.HIST_ACCIDENT_YEARS:
            premium = A.period_gwp(lob, ay)
            ult = premium * lob.elr * float(np.exp(rng.normal(0.0, A.HIST_ULT_NOISE)))
            noise = np.exp(rng.normal(0.0, lob.hist_noise, size=n_dev))
            paid_cum = np.cumsum(ult * inc_true * noise)
            ult_est = paid_cum[-1]
            n_obs = last_ay - ay + 1
            for k in range(1, min(n_obs, n_dev) + 1):
                paid = paid_cum[k - 1]
                case = A.CASE_RESERVE_ADEQUACY * max(ult_est - paid, 0.0)
                rows.append({"lob": lob.code, "granularity": "annual", "accident_period": str(ay),
                             "development_period": k, "paid_cum": _cents(paid),
                             "incurred_cum": _cents(paid + case)})
    return pd.DataFrame(rows)


def generate(out_dir: Path | str = DEFAULT_OUT) -> dict[str, Path]:
    """Generate all four synthetic datasets into ``out_dir`` and return their paths."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(A.SEED)

    curves = generate_yield_curves(rng)
    drivers = generate_drivers(rng)
    hist = generate_historical_triangles(rng)

    gl_rows: list[dict] = []
    tri_rows: list[dict] = []

    def post(quarter: str, account: str, cls: str, dc: str, amount: float, *, cost_center: str = "",
             lob: str = "", accident_period: str = "", memo: str = "") -> None:
        gl_rows.append({
            "quarter": quarter, "period_end": A.PERIOD_END[quarter], "account": account,
            "account_name": {A.PREMIUM_ACCOUNT: "Gross written premiums", A.CLAIMS_ACCOUNT: "Claims paid",
                             A.CASH_ACCOUNT: "Bank"}.get(account, A.EXPENSE_ACCOUNTS.get(account, "")),
            "account_class": cls, "dc": dc, "amount_chf": _cents(amount), "cost_center": cost_center,
            "lob": lob, "accident_period": accident_period, "memo": memo,
        })

    for lob in A.LINES:
        written = written_premium(lob)
        exposure = accident_quarter_exposure(lob, written)
        p_true = A.quarterly_pattern_from_annual(np.asarray(lob.true_cum_paid))
        paid_cum_aq: dict[int, float] = {}
        for t, q in enumerate(A.PERIODS, start=1):
            # Premiums: three broker bordereaux per quarter, commission on each.
            shares = rng.dirichlet(np.full(3, 8.0))
            for i, amt in enumerate(_split_exact(written[t], shares)):
                post(q, A.PREMIUM_ACCOUNT, "premium", "C", amt, lob=lob.code, memo=f"bordereau {i + 1}")
                post(q, A.COMMISSION_ACCOUNT, "expense", "D", amt * lob.commission_rate,
                     cost_center="DISTRIBUTION", lob=lob.code, memo=f"commission bordereau {i + 1}")
            # Claims paid by accident quarter.
            for a in range(1, t + 1):
                expected = lob.elr * exposure[a] * p_true[t - a]
                paid = _cents(expected * float(np.exp(rng.normal(0.0, 0.03))))
                post(q, A.CLAIMS_ACCOUNT, "claims", "D", paid, lob=lob.code, accident_period=A.PERIODS[a - 1])
                paid_cum_aq[a] = paid_cum_aq.get(a, 0.0) + paid
                ult_view = lob.elr * exposure[a]
                case = A.CASE_RESERVE_ADEQUACY * max(ult_view * (1 - p_true[: t - a + 1].sum()), 0.0)
                tri_rows.append({"lob": lob.code, "granularity": "quarterly", "accident_period": A.PERIODS[a - 1],
                                 "development_period": t - a + 1, "paid_cum": _cents(paid_cum_aq[a]),
                                 "incurred_cum": _cents(paid_cum_aq[a] + case)})

    # Operating expenses by cost centre and natural account.
    scale = cost_scale()
    for t, q in enumerate(A.PERIODS, start=1):
        for cc in A.COST_CENTERS:
            shock = A.Q3_COST_SHOCK.get(cc, 1.0) if q == A.SHOCK_PERIOD else 1.0
            total = A.BASE_DIRECT_COST[cc] * scale[t] * shock * (1 + rng.normal(0.0, 0.02))
            mix = np.asarray(ACCOUNT_MIX[cc])
            mix = rng.dirichlet(mix * 200.0)
            for acct, amt in zip(NON_COMMISSION_ACCOUNTS, _split_exact(_cents(total), mix)):
                post(q, acct, "expense", "D", amt, cost_center=cc)

    gl = pd.DataFrame(gl_rows)
    # Balancing cash leg per quarter so the trial balance nets to zero.
    cash_rows = []
    for q in A.PERIODS:
        sub = gl[gl["quarter"] == q]
        net = round(float(sub.loc[sub["dc"] == "C", "amount_chf"].sum() - sub.loc[sub["dc"] == "D", "amount_chf"].sum()), 2)
        cash_rows.append({"quarter": q, "period_end": A.PERIOD_END[q], "account": A.CASH_ACCOUNT, "account_name": "Bank",
                          "account_class": "cash", "dc": "D" if net >= 0 else "C", "amount_chf": abs(net),
                          "cost_center": "", "lob": "", "accident_period": "", "memo": "net cash settlement"})
    gl = pd.concat([gl, pd.DataFrame(cash_rows)], ignore_index=True)
    gl = gl.sort_values(["quarter", "account", "cost_center", "lob", "accident_period", "memo"], kind="stable")
    gl.insert(0, "posting_id", [f"GL{i:06d}" for i in range(1, len(gl) + 1)])

    triangles = pd.concat([hist, pd.DataFrame(tri_rows)], ignore_index=True)

    paths = {key: out / name for key, name in FILES.items()}
    gl.to_csv(paths["gl"], index=False, float_format="%.2f", lineterminator="\n")
    drivers.to_csv(paths["drivers"], index=False, lineterminator="\n")
    triangles.to_csv(paths["triangles"], index=False, float_format="%.2f", lineterminator="\n")
    curves.to_csv(paths["curves"], index=False, lineterminator="\n")
    return paths


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="output directory (default: data/synthetic)")
    args = parser.parse_args(argv)
    paths = generate(args.out)
    for key, path in paths.items():
        print(f"wrote {path} ({sum(1 for _ in open(path, encoding='utf-8')) - 1} rows)")


if __name__ == "__main__":
    main()
