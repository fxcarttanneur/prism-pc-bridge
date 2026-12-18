"""Multi-period profit conservation (README §2.4, CLAUDE.md §2).

Over the full run-off, cumulative undiscounted underwriting profit is identical under Local GAAP
and IFRS 17:  Σ (P − L − E_LGAAP) ≡ Σ (ISR + IFIE − E_B66).
"""

from __future__ import annotations

import filecmp
from pathlib import Path

import numpy as np
import pytest

from prism_pc import assumptions as A
from prism_pc.bridge_reconciler import CloseResult, run_close
from prism_pc.data_generator import FILES, generate
from prism_pc.expense_adapter import attribute_expenses
from prism_pc.ingestion import load_inputs
from prism_pc.pc_valuation import run_valuation

CODES = A.LOB_CODES + ("TOTAL",)
REPO_DATA = Path(__file__).resolve().parents[1] / "data" / "synthetic"


@pytest.mark.parametrize("code", CODES)
def test_cumulative_profit_is_basis_invariant(close: CloseResult, code: str) -> None:
    df = close.valuation.lob(code)
    lgaap = (df["p_earned"] - df["L_lgaap"] - df["E_lgaap_maint"] - df["E_lgaap_dac"]).sum()
    ifrs = (df["isr"] + df["ifie"] - df["E_b66"]).sum()
    assert abs(lgaap - ifrs) <= A.TOL_CHF


@pytest.mark.parametrize("code", CODES)
def test_every_timing_difference_unwinds(close: CloseResult, code: str) -> None:
    df = close.valuation.lob(code)
    s = df.sum(numeric_only=True)
    assert abs(s["isr_rev"] - s["p_earned"]) <= A.TOL_CHF            # revenue pattern (B126)
    assert abs(s["C_inc_disc"] + s["ifie_exp"] - s["L_lgaap"]) <= A.TOL_CHF  # discounting
    assert abs(s["delta_ra"]) <= A.TOL_CHF                           # RA fully released
    assert abs(s["delta_lc"]) <= A.TOL_CHF                           # LC recognised and reversed
    assert abs(s["E_b65_acq"] - s["E_lgaap_dac"]) <= A.TOL_CHF       # DAC vs IACF timing
    assert abs(s["E_lgaap_maint"] - s["E_b65_maint"] - s["E_b66"]) <= A.TOL_CHF  # B65/B66 boundary
    closing = df.iloc[-1]
    for col in ("lic_disc", "lic_undisc", "ra", "lc", "lrc", "dac_asset", "iacf_asset"):
        assert abs(closing[col]) <= A.TOL_CHF, col


def test_reporting_year_differs_but_run_off_converges(close: CloseResult) -> None:
    """The bases genuinely diverge within 2026 yet converge over run-off (not a trivial identity)."""
    df = close.valuation.lob("TOTAL").loc[A.FIRST_REPORTING_T:A.N_PERIODS]
    lgaap = df["uw_result_lgaap"].sum()
    ifrs = df["ifrs_result_ex_b66"].sum()
    assert abs(lgaap - ifrs) > 1_000_000.0


@pytest.mark.parametrize("shift", [-0.004, 0.01, 0.03])
def test_conservation_survives_curve_shocks(data_dir: Path, shift: float) -> None:
    """Invariance must not depend on the discount curve: shift every rate and re-value."""
    inputs = load_inputs(data_dir)
    curves = inputs.curves.copy()
    curves["discount_rate"] = curves["discount_rate"] + shift
    inputs = type(inputs)(inputs.gl, inputs.drivers, inputs.triangles, curves)
    val = run_valuation(inputs, attribute_expenses(inputs.gl, inputs.drivers))
    for code in CODES:
        df = val.lob(code)
        assert abs(df["uw_result_lgaap"].sum() - df["ifrs_result_ex_b66"].sum()) <= A.TOL_CHF


def test_generator_is_reproducible(tmp_path: Path, data_dir: Path) -> None:
    generate(tmp_path)
    for name in FILES.values():
        assert filecmp.cmp(tmp_path / name, data_dir / name, shallow=False), name


@pytest.mark.skipif(not (REPO_DATA / FILES["gl"]).exists(), reason="data/synthetic not generated yet")
def test_committed_data_matches_generator(data_dir: Path) -> None:
    for name in FILES.values():
        assert filecmp.cmp(REPO_DATA / name, data_dir / name, shallow=False), f"{name} is stale: rerun the generator"


def test_synthetic_insurer_matches_case_study_spec(close: CloseResult) -> None:
    gl = close.inputs.gl
    prem = gl[(gl["account"] == A.PREMIUM_ACCOUNT) & gl["quarter"].isin(A.REPORTING_PERIODS)]
    by_lob = prem.groupby("lob")["amount_chf"].sum()
    assert by_lob["MOTOR"] == pytest.approx(220e6, abs=0.01)
    assert by_lob["PROPERTY"] == pytest.approx(180e6, abs=0.01)
    assert by_lob["COMLIAB"] == pytest.approx(100e6, abs=0.01)
    assert by_lob.sum() == pytest.approx(500e6, abs=0.01)
    assert np.isfinite(close.bridge.select_dtypes("number").to_numpy()).all()


def test_end_to_end_reconciler_cli(data_dir: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from prism_pc.bridge_reconciler import main

    main(["--data", str(data_dir), "--out", str(tmp_path)])
    out = capsys.readouterr().out
    assert "All 8 control gates passed" in out
    assert (tmp_path / "audit_pack.md").exists() and (tmp_path / "audit_pack.json").exists()
    assert run_close(data_dir).bridge.shape[0] == len(CODES) * 5


def test_run_off_carries_expenses(close: CloseResult) -> None:
    """After the ledger window the book still incurs admin, claims handling, overhead and investment costs."""
    for code in A.LOB_CODES:
        ro = close.valuation.lob(code).loc[A.N_PERIODS + 1:]
        assert ro["E_b65_maint"].sum() > 0.0
        assert ro["E_claims_handling"].sum() > 0.0
        assert ro["E_b66"].sum() > 0.0
        assert ro["E_invest"].sum() > 0.0
        assert (ro["acq_incurred"] == 0.0).all()  # no new business in run-off
        # claims handling follows payments: none once all claims are settled
        settled = ro[ro["paid"] == 0.0]
        assert (settled["E_claims_handling"].abs() <= A.TOL_CHF).all()
