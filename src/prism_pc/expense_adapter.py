"""Expense adapter: two-stage matrix step-down of GL expenses into IFRS 17 buckets.

Same B65/B66 method as Prism-17 (the life-insurance case study of the Prism series), implemented
independently here; no code is shared.

    e_IFRS17 = B (I - W)^{-1} M g          (README §2.3)

* ``g``  (m)    raw expense per GL account (trial balance).
* ``M``  (n×m)  account-to-cost-centre mapping (columns sum to 1).
* ``W``  (n×n)  strictly lower-triangular step-down of support pools into later pools.
* ``B``  (4×n)  classification of operational pools into B65(e) acquisition, B65 maintenance/claims,
  B66 non-attributable overhead and investment expenses (IFRS 17.B65–B66).

Stability (spectral radius ρ(W) < 1) and column-sum conservation are asserted by CTL-02 *before*
(I - W) is inverted.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from prism_pc import assumptions as A
from prism_pc import controls
from prism_pc.exceptions import TrialBalanceError


@dataclass(frozen=True)
class QuarterAttribution:
    """Result of the step-down for one quarter."""

    quarter: str
    accounts: tuple[str, ...]
    g: np.ndarray
    M: np.ndarray
    W: np.ndarray
    B: np.ndarray
    x: np.ndarray
    """Fully loaded cost per centre after step-down: x = (I - W)^{-1} M g."""
    e: np.ndarray
    """IFRS 17 bucket totals, ordered as ``assumptions.BUCKETS``."""
    by_lob: pd.DataFrame
    """Bucket × LoB allocation (index BUCKETS, columns LOB_CODES)."""
    commissions_by_lob: pd.Series
    raw_expense_total: float
    control_results: list[controls.ControlResult]


def mapping_matrix(gl_q: pd.DataFrame) -> tuple[tuple[str, ...], np.ndarray, np.ndarray]:
    """Build ``g`` and the account-to-cost-centre matrix ``M`` from one quarter's expense postings."""
    exp = gl_q[gl_q["account_class"] == "expense"]
    bad = exp[~exp["cost_center"].isin(A.COST_CENTERS)]
    if not bad.empty:
        raise TrialBalanceError(f"{len(bad)} expense postings without a valid cost centre", "CTL-01")
    accounts = tuple(sorted(exp["account"].unique()))
    pivot = exp.pivot_table(index="cost_center", columns="account", values="amount_chf", aggfunc="sum", fill_value=0.0)
    pivot = pivot.reindex(index=list(A.COST_CENTERS), columns=list(accounts), fill_value=0.0)
    g = pivot.sum(axis=0).to_numpy(dtype=float)
    M = pivot.to_numpy(dtype=float) / np.where(g == 0.0, 1.0, g)
    return accounts, g, M


def driver_matrices(drv_q: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Build W (step-down) and B (classification) from driver units, normalised per sending pool."""
    n, k = len(A.COST_CENTERS), len(A.BUCKETS)
    idx = {c: i for i, c in enumerate(A.COST_CENTERS)}
    bidx = {b: i for i, b in enumerate(A.BUCKETS)}
    W = np.zeros((n, n))
    B = np.zeros((k, n))
    stage = drv_q[drv_q["stage"].isin(["step_down", "classification"])]
    for sender, grp in stage.groupby("sender"):
        total = float(grp["units"].sum())
        j = idx[sender]
        for _, row in grp.iterrows():
            share = float(row["units"]) / total
            if row["stage"] == "step_down":
                W[idx[row["receiver"]], j] += share
            else:
                B[bidx[row["receiver"]], j] += share
    return W, B


def lob_shares(drv_q: pd.DataFrame, commissions_by_lob: pd.Series) -> pd.DataFrame:
    """Bucket → LoB allocation keys. Acquisition follows the commission ledger (B65(e))."""
    shares = pd.DataFrame(0.0, index=list(A.BUCKETS), columns=list(A.LOB_CODES))
    comm = commissions_by_lob.reindex(list(A.LOB_CODES), fill_value=0.0)
    shares.loc["B65_ACQ"] = (comm / comm.sum()).to_numpy()
    lob = drv_q[drv_q["stage"] == "lob_allocation"]
    for bucket, grp in lob.groupby("sender"):
        units = grp.set_index("receiver")["units"].reindex(list(A.LOB_CODES), fill_value=0.0)
        shares.loc[bucket] = (units / units.sum()).to_numpy()
    return shares


def attribute_quarter(gl_q: pd.DataFrame, drv_q: pd.DataFrame, quarter: str) -> QuarterAttribution:
    """Run CTL-01..CTL-03 and the step-down for one quarter."""
    accounts, g, M = mapping_matrix(gl_q)
    raw_total = float(gl_q.loc[gl_q["account_class"] == "expense", "amount_chf"].sum())
    results = [controls.ctl01_gl_ingestion(gl_q, M @ g, quarter)]
    W, B = driver_matrices(drv_q)
    results.append(controls.ctl02_step_down_matrix(W, B, quarter))
    x = np.linalg.solve(np.eye(len(A.COST_CENTERS)) - W, M @ g)
    e = B @ x
    comm = gl_q[gl_q["account"] == A.COMMISSION_ACCOUNT].groupby("lob")["amount_chf"].sum()
    by_lob = lob_shares(drv_q, comm).mul(e, axis=0)
    results.append(controls.ctl03_expense_attribution(g, e, by_lob, quarter))
    return QuarterAttribution(quarter, accounts, g, M, W, B, x, e, by_lob, comm.reindex(list(A.LOB_CODES)),
                              raw_total, results)


def attribute_expenses(gl: pd.DataFrame, drivers: pd.DataFrame) -> dict[str, QuarterAttribution]:
    """Step-down every ledger quarter."""
    return {q: attribute_quarter(gl[gl["quarter"] == q], drivers[drivers["quarter"] == q], q) for q in A.PERIODS}
