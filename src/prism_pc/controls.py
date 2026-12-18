"""Automated close control gates CTL-01 … CTL-08 (README §5).

Each gate returns a :class:`ControlResult` when it passes. Hard gates raise the custom exception
named in the README when the accounting identity breaks; CTL-04 flags cohorts for GMM review and
CTL-06 records the Loss Component instead of halting.

| ID     | Stage                   | Failure behaviour                     |
|--------|-------------------------|---------------------------------------|
| CTL-01 | GL ingestion            | ``TrialBalanceError``                 |
| CTL-02 | Step-down matrix        | ``AllocationConservationError``       |
| CTL-03 | Expense attribution     | ``AllocationConservationError``       |
| CTL-04 | PAA eligibility         | flags cohort for GMM review           |
| CTL-05 | LIC discounting         | ``ValuationTieOutError``              |
| CTL-06 | Loss Component          | records explicit Loss Component       |
| CTL-07 | Waterfall bridge        | ``BridgeTieOutError``                 |
| CTL-08 | Multi-period invariance | ``BridgeTieOutError`` (fails CI)      |
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from prism_pc import assumptions as A
from prism_pc.exceptions import (
    AllocationConservationError,
    BridgeTieOutError,
    TrialBalanceError,
    ValuationTieOutError,
)

if TYPE_CHECKING:  # pragma: no cover
    from prism_pc.pc_valuation import ValuationResult

CONTROL_STAGES: dict[str, str] = {
    "CTL-01": "GL Ingestion",
    "CTL-02": "Step-Down Matrix",
    "CTL-03": "Expense Attribution",
    "CTL-04": "PAA Eligibility",
    "CTL-05": "LIC Discounting",
    "CTL-06": "Loss Component",
    "CTL-07": "Waterfall Bridge",
    "CTL-08": "Multi-Period Invariance",
}


@dataclass
class ControlResult:
    """Outcome of one control gate for one scope (quarter, LoB or portfolio)."""

    control_id: str
    scope: str
    passed: bool
    max_abs_diff: float
    detail: str
    flags: list[str] = field(default_factory=list)

    @property
    def stage(self) -> str:
        return CONTROL_STAGES[self.control_id]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["stage"] = self.stage
        return d


# --------------------------------------------------------------------------------------
# CTL-01 GL ingestion
# --------------------------------------------------------------------------------------


def ctl01_gl_ingestion(gl_q: pd.DataFrame, mapped_by_center: np.ndarray, quarter: str,
                       tol: float = A.TOL_CHF) -> ControlResult:
    """Sum of mapped expense buckets equals the raw trial balance; TB debits equal credits."""
    exp = gl_q[gl_q["account_class"] == "expense"]
    raw_tb = float(exp.groupby("account")["amount_chf"].sum().sum())
    mapped = float(np.sum(mapped_by_center))
    diff_map = abs(mapped - raw_tb)
    debits = float(gl_q.loc[gl_q["dc"] == "D", "amount_chf"].sum())
    credits = float(gl_q.loc[gl_q["dc"] == "C", "amount_chf"].sum())
    diff_tb = abs(debits - credits)
    diff = max(diff_map, diff_tb)
    if diff_map > tol:
        raise TrialBalanceError(f"{quarter}: mapped expenses {mapped:,.2f} != trial balance {raw_tb:,.2f}", "CTL-01")
    if diff_tb > tol:
        raise TrialBalanceError(f"{quarter}: trial balance out of balance (D {debits:,.2f} / C {credits:,.2f})", "CTL-01")
    return ControlResult("CTL-01", quarter, True, diff,
                         f"mapped expense buckets = raw TB = CHF {raw_tb:,.2f}; TB balanced")


# --------------------------------------------------------------------------------------
# CTL-02 Step-down matrix
# --------------------------------------------------------------------------------------


def spectral_radius(W: np.ndarray) -> float:
    return float(np.max(np.abs(np.linalg.eigvals(W)))) if W.size else 0.0


def ctl02_step_down_matrix(W: np.ndarray, B: np.ndarray, quarter: str, tol: float = A.TOL_RATIO) -> ControlResult:
    """ρ(W) < 1, W strictly lower-triangular and non-negative, and every pool's weights sum to 1.0."""
    if np.any(W < -tol) or np.any(B < -tol):
        raise AllocationConservationError(f"{quarter}: negative allocation weight", "CTL-02")
    if np.any(np.abs(np.triu(W)) > tol):
        raise AllocationConservationError(f"{quarter}: W is not strictly lower-triangular", "CTL-02")
    rho = spectral_radius(W)
    if not rho < 1.0:
        raise AllocationConservationError(f"{quarter}: spectral radius rho(W) = {rho:.6f} >= 1", "CTL-02")
    col = W.sum(axis=0) + B.sum(axis=0)
    diff = float(np.max(np.abs(col - 1.0)))
    if diff > tol:
        raise AllocationConservationError(f"{quarter}: column weights do not sum to 1.0 (max dev {diff:.2e})", "CTL-02")
    return ControlResult("CTL-02", quarter, True, diff, f"rho(W) = {rho:.3e} < 1; all column weights sum to 1.0")


# --------------------------------------------------------------------------------------
# CTL-03 Expense attribution
# --------------------------------------------------------------------------------------


def ctl03_expense_attribution(g: np.ndarray, e: np.ndarray, by_lob: pd.DataFrame, quarter: str,
                              tol: float = A.TOL_CHF) -> ControlResult:
    """Σ e_IFRS17 ≡ Σ g across B65, B66 and investment buckets, and LoB allocation conserves each bucket."""
    diff_total = abs(float(np.sum(e)) - float(np.sum(g)))
    diff_lob = float(np.max(np.abs(by_lob.sum(axis=1).to_numpy() - e)))
    diff = max(diff_total, diff_lob)
    if diff_total > tol:
        raise AllocationConservationError(f"{quarter}: sum(e) {np.sum(e):,.6f} != sum(g) {np.sum(g):,.6f}", "CTL-03")
    if diff_lob > tol:
        raise AllocationConservationError(f"{quarter}: LoB allocation leaks {diff_lob:.2e}", "CTL-03")
    split = ", ".join(f"{b} {v:,.0f}" for b, v in zip(A.BUCKETS, e))
    return ControlResult("CTL-03", quarter, True, diff, f"sum(e) = sum(g) = CHF {np.sum(g):,.2f} [{split}]")


# --------------------------------------------------------------------------------------
# CTL-04 PAA eligibility
# --------------------------------------------------------------------------------------


def ctl04_paa_eligibility(val: ValuationResult,
                          threshold: float = A.PAA_LRC_VARIABILITY_THRESHOLD) -> list[ControlResult]:
    """IFRS 17.53: coverage ≤ 12 months, else PAA LRC must stay within ``threshold`` of a GMM proxy.

    The GMM proxy is the fulfilment cash flows of remaining coverage; it is only consulted when the
    coverage period exceeds one year. Ineligible cohorts are flagged for GMM review (no exception).
    """
    results = []
    for _, row in val.cohorts.iterrows():
        flags: list[str] = []
        detail = f"coverage {row['coverage_months']} months <= 12: eligible (IFRS 17.53(b))"
        variability = 0.0
        if row["coverage_months"] > 12:
            lob = val.lob(row["lob"])
            live = lob[lob["lrc"] > 0]
            variability = float(np.max(np.abs(live["fcf_lrc"] - live["lrc"]) / live["lrc"])) if len(live) else 0.0
            if variability > threshold:
                flags.append(f"{row['lob']} {row['cohort']}: GMM review (LRC variability {variability:.2%})")
                detail = f"coverage {row['coverage_months']} months; LRC variability {variability:.2%} > {threshold:.0%}"
            else:
                detail = f"coverage {row['coverage_months']} months; LRC variability {variability:.2%} within threshold"
        results.append(ControlResult("CTL-04", f"{row['lob']} {row['cohort']}", not flags, variability, detail, flags))
    return results


# --------------------------------------------------------------------------------------
# CTL-05 LIC discounting
# --------------------------------------------------------------------------------------


def ctl05_lic_discounting(val: ValuationResult, tol: float = A.TOL_CHF) -> list[ControlResult]:
    """Discounted LIC + IFIE accretion reconciles to nominal ultimate claims.

    At every valuation date t:  Σ C_inc^disc + Σ IFIE accretion + (LIC_nominal − LIC_disc)
    = Σ paid + LIC_nominal (nominal ultimate view), and at full run-off LIC_disc = 0 so that
    Σ C_inc^disc + Σ IFIE = Σ paid. Discount factors must lie in (0, 1] and decrease with tenor.
    """
    results = []
    for tenor_q in A.PERIODS:
        t = A.PERIODS.index(tenor_q) + 1
        dfs = val.curves.df(t, np.arange(0, 121))
        if np.any(dfs <= 0) or np.any(dfs > 1 + 1e-12) or np.any(np.diff(dfs) > 1e-12):
            raise ValuationTieOutError(f"{tenor_q}: discount factors not in (0,1] or not decreasing", "CTL-05")
    for code in A.LOB_CODES + ("TOTAL",):
        df = val.lob(code)
        cum_ise = df["C_inc_disc"].cumsum()
        cum_ifie = df["ifie_exp"].cumsum()
        nominal = df["paid"].cumsum() + df["lic_undisc"]
        recon = cum_ise + cum_ifie + (df["lic_undisc"] - df["lic_disc"])
        diff_path = float(np.max(np.abs(recon - nominal)))
        roll = df["lic_disc"].shift(fill_value=0.0) + df["C_inc_disc"] + df["ifie_exp"] - df["paid"] - df["lic_disc"]
        diff_roll = float(np.max(np.abs(roll)))
        last = df.iloc[-1]
        diff_end = abs(last["lic_disc"]) + abs(last["lic_undisc"])
        diff = max(diff_path, diff_roll, diff_end)
        if diff > tol:
            raise ValuationTieOutError(
                f"{code}: discounted LIC + IFIE does not reconcile to nominal ultimate (max diff {diff:.3e})", "CTL-05")
        if np.any(df["lic_disc"] > df["lic_undisc"] + tol):
            raise ValuationTieOutError(f"{code}: discounted LIC exceeds nominal LIC", "CTL-05")
        ult = float(df["paid"].sum())
        results.append(ControlResult(
            "CTL-05", code, True, diff,
            f"sum C_inc_disc {df['C_inc_disc'].sum():,.2f} + IFIE accretion {df['ifie_exp'].sum():,.2f} "
            f"= nominal ultimate {ult:,.2f}"))
    return results


# --------------------------------------------------------------------------------------
# CTL-06 Loss Component
# --------------------------------------------------------------------------------------


def ctl06_loss_component(val: ValuationResult, tol: float = A.TOL_CHF) -> list[ControlResult]:
    """Onerous test (IFRS 17.57–58): LC = max(0, FCF − LRC) recorded wherever FCF exceed the LRC.

    Also verifies the PAA LRC roll-forward (IFRS 17.55): LRC_t = LRC_{t-1} + premiums − revenue −
    IACF paid + IACF amortisation, and that every LC is fully reversed by the end of coverage.
    """
    results = []
    for code in A.LOB_CODES:
        df = val.lob(code)
        expected_lc = np.maximum(df["fcf_lrc"] - df["lrc"], 0.0)
        diff_lc = float(np.max(np.abs(expected_lc - df["lc"])))
        deferred = df["iacf_asset"].diff().fillna(df["iacf_asset"])  # = IACF paid − amortisation
        roll = df["lrc"].shift(fill_value=0.0) + df["gwp"] - df["isr_rev"] - deferred - df["lrc"]
        diff_roll = float(np.max(np.abs(roll)))
        diff_rev = abs(float(df["isr_rev"].sum() - df["gwp"].sum()))
        diff_rev_lgaap = abs(float(df["p_earned"].sum() - df["gwp"].sum()))
        diff_end = abs(float(df["lc"].iloc[-1]))
        diff = max(diff_lc, diff_roll, diff_rev, diff_rev_lgaap, diff_end)
        if diff > tol:
            raise ValuationTieOutError(f"{code}: Loss Component / LRC roll-forward break (max diff {diff:.3e})", "CTL-06")
        onerous = df[df["lc"] > tol]
        reporting = onerous[(onerous.index >= A.FIRST_REPORTING_T) & (onerous.index <= A.N_PERIODS)]
        flags = [f"{code} {row.period}: LC CHF {row.lc:,.2f} (FCF {row.fcf_lrc:,.2f} > LRC {row.lrc:,.2f})"
                 for row in reporting.itertuples()]
        if len(onerous):
            reversal = df.loc[onerous.index.max() + 1, "period"]
            detail = (f"onerous in {', '.join(onerous['period'])}; peak LC CHF {onerous['lc'].max():,.2f}; "
                      f"fully reversed in {reversal}")
        else:
            detail = "FCF <= LRC in every period: no Loss Component"
        results.append(ControlResult("CTL-06", code, True, diff, detail, flags))
    return results


# --------------------------------------------------------------------------------------
# CTL-07 Waterfall bridge
# --------------------------------------------------------------------------------------


def ctl07_waterfall_bridge(bridge: pd.DataFrame, tol: float = A.TOL_RATIO) -> list[ControlResult]:
    """CR_LGAAP + Σ ΔBridge steps ≡ CR_IFRS17, and the CHF numerator walk ties to ISE − (L + E)."""
    results = []
    steps = ["d_exp", "d_dac", "d_disc", "d_ra_lc", "eps_denom"]
    for row in bridge.itertuples():
        walked = row.cr_lgaap + sum(getattr(row, s) for s in steps)
        diff_ratio = abs(walked - row.cr_ifrs17)
        chf = row.chf_exp + row.chf_dac + row.chf_disc + row.chf_ra_lc
        diff_chf = abs(chf - (row.ise - row.L_lgaap - row.E_lgaap))
        if diff_ratio > tol:
            raise BridgeTieOutError(f"{row.lob} {row.period}: CR walk off by {diff_ratio:.3e}", "CTL-07")
        if diff_chf > A.TOL_CHF:
            raise BridgeTieOutError(f"{row.lob} {row.period}: CHF walk off by {diff_chf:.3e}", "CTL-07")
        results.append(ControlResult(
            "CTL-07", f"{row.lob} {row.period}", True, max(diff_ratio, diff_chf),
            f"CR_LGAAP {row.cr_lgaap:.4%} + steps {walked - row.cr_lgaap:+.4%} = CR_IFRS17 {row.cr_ifrs17:.4%}"))
    return results


# --------------------------------------------------------------------------------------
# CTL-08 Multi-period invariance
# --------------------------------------------------------------------------------------


def ctl08_profit_conservation(val: ValuationResult, tol: float = A.TOL_CHF) -> list[ControlResult]:
    """Σ_t (P − L − E_LGAAP) ≡ Σ_t (ISR + IFIE − E_B66) over the full run-off horizon (README §2.4)."""
    results = []
    for code in A.LOB_CODES + ("TOTAL",):
        df = val.lob(code)
        lgaap = float(df["uw_result_lgaap"].sum())
        ifrs = float((df["isr"] + df["ifie"] - df["E_b66"]).sum())
        diff = abs(lgaap - ifrs)
        open_balances = abs(df[["lic_disc", "lic_undisc", "ra", "lc", "lrc", "dac_asset", "iacf_asset"]].iloc[-1]).sum()
        if diff > tol or open_balances > tol:
            raise BridgeTieOutError(
                f"{code}: cumulative profit not basis-invariant (LGAAP {lgaap:,.6f} vs IFRS {ifrs:,.6f}; "
                f"open balances {open_balances:.3e})", "CTL-08")
        results.append(ControlResult("CTL-08", code, True, diff,
                                     f"cumulative profit over {len(df)} quarters: LGAAP {lgaap:,.2f} = IFRS 17 {ifrs:,.2f}"))
    return results


def summarise(results: list[ControlResult]) -> pd.DataFrame:
    """One row per control with counts, worst difference and flags."""
    frame = pd.DataFrame([r.to_dict() for r in results])
    return (frame.groupby(["control_id", "stage"], as_index=False)
            .agg(checks=("passed", "size"), passed=("passed", "sum"), max_abs_diff=("max_abs_diff", "max"),
                 flags=("flags", lambda s: sum(len(x) for x in s))))
