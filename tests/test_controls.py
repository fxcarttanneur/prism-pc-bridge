"""Unit tests for control gates CTL-01 through CTL-08 (README §5)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from prism_pc import assumptions as A
from prism_pc import controls
from prism_pc.bridge_reconciler import CloseResult, run_close
from prism_pc.exceptions import (
    AllocationConservationError,
    BridgeTieOutError,
    TrialBalanceError,
    ValuationTieOutError,
)
from prism_pc.expense_adapter import attribute_quarter
from prism_pc.pc_valuation import ValuationResult, fit_chain_ladder

ALL_CONTROLS = [f"CTL-0{i}" for i in range(1, 9)]


def _tampered(val: ValuationResult, lob: str, column: str, t: int, delta: float) -> ValuationResult:
    ledger = val.ledger.copy()
    mask = (ledger["lob"] == lob) & (ledger["t"] == t)
    ledger.loc[mask, column] += delta
    return dataclasses.replace(val, ledger=ledger)


# --------------------------------------------------------------------------------------
# Happy path: every gate passes on the synthetic close
# --------------------------------------------------------------------------------------


def test_all_eight_gates_ran_and_passed(close: CloseResult) -> None:
    summary = close.control_summary
    assert list(summary["control_id"]) == ALL_CONTROLS
    assert (summary["passed"] == summary["checks"]).all()
    assert (summary["max_abs_diff"] <= A.TOL_CHF).all()


@pytest.mark.parametrize("control_id", ALL_CONTROLS)
def test_each_gate_passes(close: CloseResult, control_id: str) -> None:
    results = [r for r in close.control_results if r.control_id == control_id]
    assert results, f"{control_id} did not run"
    assert all(r.passed for r in results)


def test_close_is_deterministic(data_dir, close: CloseResult) -> None:
    again = run_close(data_dir)
    pd.testing.assert_frame_equal(again.bridge, close.bridge)


# --------------------------------------------------------------------------------------
# CTL-01 GL ingestion
# --------------------------------------------------------------------------------------


def _quarter(close: CloseResult, period: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    gl, drv = close.inputs.gl, close.inputs.drivers
    return gl[gl["quarter"] == period].copy(), drv[drv["quarter"] == period].copy()


def test_ctl01_mapped_buckets_equal_trial_balance(close: CloseResult) -> None:
    for period, qa in close.attribution.items():
        assert abs((qa.M @ qa.g).sum() - qa.raw_expense_total) <= A.TOL_CHF
        np.testing.assert_allclose(qa.M.sum(axis=0), 1.0, atol=1e-12)


def test_ctl01_rejects_unmapped_posting(close: CloseResult) -> None:
    gl_q, drv_q = _quarter(close, A.REPORTING_PERIODS[0])
    idx = gl_q.index[gl_q["account_class"] == "expense"][0]
    gl_q.loc[idx, "cost_center"] = "UNKNOWN"
    with pytest.raises(TrialBalanceError):
        attribute_quarter(gl_q, drv_q, "tampered")


def test_ctl01_rejects_unbalanced_trial_balance(close: CloseResult) -> None:
    gl_q, drv_q = _quarter(close, A.REPORTING_PERIODS[0])
    idx = gl_q.index[gl_q["account_class"] == "expense"][0]
    gl_q.loc[idx, "amount_chf"] += 0.01
    with pytest.raises(TrialBalanceError):
        attribute_quarter(gl_q, drv_q, "tampered")


# --------------------------------------------------------------------------------------
# CTL-02 Step-down matrix
# --------------------------------------------------------------------------------------


def test_ctl02_matrix_is_lower_triangular_and_stable(close: CloseResult) -> None:
    for qa in close.attribution.values():
        assert np.allclose(np.triu(qa.W), 0.0)
        assert controls.spectral_radius(qa.W) < 1.0
        np.testing.assert_allclose(qa.W.sum(axis=0) + qa.B.sum(axis=0), 1.0, atol=1e-12)


def test_ctl02_rejects_circular_allocation(close: CloseResult) -> None:
    qa = close.attribution[A.REPORTING_PERIODS[0]]
    W = qa.W.copy()
    W[0, 1] = 1.0  # HR allocates back to Facilities: no longer a step-down
    with pytest.raises(AllocationConservationError):
        controls.ctl02_step_down_matrix(W, qa.B, "tampered")


def test_ctl02_rejects_spectral_radius_at_or_above_one() -> None:
    W = np.array([[0.0, 1.0], [1.0, 0.0]])
    with pytest.raises(AllocationConservationError):
        controls.ctl02_step_down_matrix(np.tril(W), np.zeros((4, 2)), "x")  # column weights fail
    with pytest.raises(AllocationConservationError, match="lower-triangular|spectral"):
        controls.ctl02_step_down_matrix(W, np.zeros((4, 2)), "x")


def test_ctl02_rejects_leaking_column(close: CloseResult) -> None:
    qa = close.attribution[A.REPORTING_PERIODS[0]]
    B = qa.B.copy()
    B[0, -1] -= 0.01
    with pytest.raises(AllocationConservationError):
        controls.ctl02_step_down_matrix(qa.W, B, "tampered")


# --------------------------------------------------------------------------------------
# CTL-03 Expense attribution
# --------------------------------------------------------------------------------------


def test_ctl03_buckets_conserve_gl_expense(close: CloseResult) -> None:
    for qa in close.attribution.values():
        assert abs(qa.e.sum() - qa.g.sum()) <= A.TOL_CHF
        assert list(qa.by_lob.index) == list(A.BUCKETS)
        np.testing.assert_allclose(qa.by_lob.sum(axis=1).to_numpy(), qa.e, atol=A.TOL_CHF)


def test_ctl03_rejects_leakage(close: CloseResult) -> None:
    qa = close.attribution[A.REPORTING_PERIODS[0]]
    e = qa.e.copy()
    e[A.BUCKETS.index("INVESTMENT")] -= 1.0
    with pytest.raises(AllocationConservationError):
        controls.ctl03_expense_attribution(qa.g, e, qa.by_lob, "tampered")


def test_q3_cost_shock_lands_on_commercial_liability(close: CloseResult) -> None:
    q2 = close.attribution[f"{A.YEAR}Q2"].by_lob.loc["B65_MAINT", "COMLIAB"]
    q3 = close.attribution[A.SHOCK_PERIOD].by_lob.loc["B65_MAINT", "COMLIAB"]
    assert q3 > 2.0 * q2


# --------------------------------------------------------------------------------------
# CTL-04 PAA eligibility
# --------------------------------------------------------------------------------------


def test_ctl04_all_annual_cohorts_eligible(close: CloseResult) -> None:
    results = [r for r in close.control_results if r.control_id == "CTL-04"]
    assert len(results) == len(A.LINES) * A.N_PERIODS
    assert all(r.passed and not r.flags for r in results)


def test_ctl04_flags_long_coverage_cohort_for_gmm_review(close: CloseResult) -> None:
    cohorts = close.valuation.cohorts.copy()
    cohorts.loc[cohorts["lob"] == "PROPERTY", "coverage_months"] = 18
    val = dataclasses.replace(close.valuation, cohorts=cohorts)
    results = controls.ctl04_paa_eligibility(val)  # flags, never raises
    flagged = [r for r in results if r.flags]
    assert flagged and all(r.scope.startswith("PROPERTY") for r in flagged)


# --------------------------------------------------------------------------------------
# CTL-05 LIC discounting
# --------------------------------------------------------------------------------------


def test_ctl05_discounted_lic_plus_ifie_equals_nominal_ultimate(close: CloseResult) -> None:
    for code in A.LOB_CODES:
        df = close.valuation.lob(code)
        assert abs(df["C_inc_disc"].sum() + df["ifie_exp"].sum() - df["paid"].sum()) <= A.TOL_CHF
        assert abs(df["L_lgaap"].sum() - df["paid"].sum()) <= A.TOL_CHF
        assert (df["lic_disc"] <= df["lic_undisc"] + A.TOL_CHF).all()


def test_ctl05_rejects_broken_lic(close: CloseResult) -> None:
    val = _tampered(close.valuation, "COMLIAB", "lic_disc", A.N_PERIODS, 1.0)
    with pytest.raises(ValuationTieOutError):
        controls.ctl05_lic_discounting(val)


def test_mack_reproduces_taylor_ashe_benchmark() -> None:
    """Mack (1993) on the Taylor & Ashe triangle: reserve 18,680,856; S.E. 2,447,095."""
    inc = [
        [357848, 766940, 610542, 482940, 527326, 574398, 146342, 139950, 227229, 67948],
        [352118, 884021, 933894, 1183289, 445745, 320996, 527804, 266172, 425046],
        [290507, 1001799, 926219, 1016654, 750816, 146923, 495992, 280405],
        [310608, 1108250, 776189, 1562400, 272482, 352053, 206286],
        [443160, 693190, 991983, 769488, 504851, 470639],
        [396132, 937085, 847498, 805037, 705960],
        [440832, 847631, 1131398, 1063269],
        [359480, 1061648, 1443370],
        [376686, 986608],
        [344014],
    ]
    tri = np.full((10, 10), np.nan)
    for i, row in enumerate(inc):
        tri[i, : len(row)] = np.cumsum(row)
    fit = fit_chain_ladder(tri)
    assert fit.reserve == pytest.approx(18_680_856, abs=1.0)
    assert fit.mack_se == pytest.approx(2_447_095, abs=1.0)


# --------------------------------------------------------------------------------------
# CTL-06 Loss Component
# --------------------------------------------------------------------------------------


def test_ctl06_commercial_liability_turns_onerous_after_shocks(close: CloseResult) -> None:
    cl = close.valuation.lob("COMLIAB")
    lc = cl.set_index("period")["lc"]
    for p in A.REPORTING_PERIODS[:2]:
        assert lc[p] == 0.0
    assert lc[A.SHOCK_PERIOD] > 0.0          # Q3 cost-centre shock
    assert lc[f"{A.YEAR}Q4"] > lc[A.SHOCK_PERIOD]  # Q4 yield-curve drop
    assert cl["lc"].iloc[-1] == 0.0          # fully reversed in run-off
    for code in ("MOTOR", "PROPERTY"):
        assert (close.valuation.lob(code)["lc"] == 0.0).all()


def test_ctl06_records_loss_component_flags(close: CloseResult) -> None:
    flags = [f for r in close.control_results if r.control_id == "CTL-06" for f in r.flags]
    assert any(f.startswith(f"COMLIAB {A.SHOCK_PERIOD}") for f in flags)
    assert any(f.startswith(f"COMLIAB {A.YEAR}Q4") for f in flags)


def test_ctl06_rejects_misstated_loss_component(close: CloseResult) -> None:
    val = _tampered(close.valuation, "COMLIAB", "lc", A.N_PERIODS, -1.0)
    with pytest.raises(ValuationTieOutError):
        controls.ctl06_loss_component(val)


# --------------------------------------------------------------------------------------
# CTL-07 Waterfall bridge
# --------------------------------------------------------------------------------------


def test_ctl07_bridge_walks_exactly(close: CloseResult) -> None:
    b = close.bridge
    walked = b["cr_lgaap"] + b[["d_exp", "d_dac", "d_disc", "d_ra_lc", "eps_denom"]].sum(axis=1)
    assert np.max(np.abs(walked - b["cr_ifrs17"])) <= A.TOL_RATIO
    assert set(b["period"]) == set(A.REPORTING_PERIODS) | {f"FY{A.YEAR}"}


def test_ctl07_rejects_broken_step(close: CloseResult) -> None:
    b = close.bridge.copy()
    b.loc[0, "d_disc"] += 1e-4
    with pytest.raises(BridgeTieOutError):
        controls.ctl07_waterfall_bridge(b)


# --------------------------------------------------------------------------------------
# CTL-08 Multi-period invariance
# --------------------------------------------------------------------------------------


def test_ctl08_rejects_non_invariant_profit(close: CloseResult) -> None:
    val = _tampered(close.valuation, "MOTOR", "isr", A.FIRST_REPORTING_T, 0.01)
    with pytest.raises(BridgeTieOutError):
        controls.ctl08_profit_conservation(val)
