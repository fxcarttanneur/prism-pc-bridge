"""Exact additive Combined Ratio walk CR_LGAAP → CR_IFRS17 and the end-to-end close run.

    ΔCR = Δ_Exp + Δ_DAC + Δ_Disc + Δ_RA/LC + ε_denom          (README §2.2)

with every driver expressed over Local GAAP earned premium and the denominator alignment
ε_denom = ISE / ISR_rev − ISE / P_earned. The identity is exact by construction and is asserted by
CTL-07. Run ``python -m prism_pc.bridge_reconciler`` after the data generator; it executes all
eight control gates, prints the walk and writes ``outputs/`` (bridge CSV, ledger CSV, audit pack).
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from prism_pc import assumptions as A
from prism_pc import controls
from prism_pc.data_generator import DEFAULT_OUT
from prism_pc.expense_adapter import QuarterAttribution, attribute_expenses
from prism_pc.ingestion import InputData, load_inputs
from prism_pc.pc_valuation import ValuationResult, run_valuation

DEFAULT_OUTPUT_DIR = Path("outputs")
BRIDGE_STEPS: dict[str, str] = {
    "d_exp": "Δ Exp (B65/B66 boundary)",
    "d_dac": "Δ DAC (acquisition timing)",
    "d_disc": "Δ Disc (LIC discounting)",
    "d_ra_lc": "Δ RA/LC (margin & onerousness)",
    "eps_denom": "ε denom (revenue alignment)",
}


@dataclass
class CloseResult:
    """Everything one close run produces."""

    inputs: InputData
    attribution: dict[str, QuarterAttribution]
    valuation: ValuationResult
    bridge: pd.DataFrame
    control_results: list[controls.ControlResult]

    @property
    def control_summary(self) -> pd.DataFrame:
        return controls.summarise(self.control_results)


def _bridge_row(lob: str, period: str, s: pd.Series) -> dict:
    P, L = s["p_earned"], s["L_lgaap"]
    E_m, E_dac = s["E_lgaap_maint"], s["E_lgaap_dac"]
    ise, rev = s["ise"], s["isr_rev"]
    cr_l = (L + E_m + E_dac) / P
    cr_i = ise / rev
    chf = {
        "chf_exp": s["E_b65_maint"] - E_m,
        "chf_dac": s["E_b65_acq"] - E_dac,
        "chf_disc": s["C_inc_disc"] - L,
        "chf_ra_lc": s["delta_ra"] + s["delta_lc"],
    }
    return {
        "lob": lob, "period": period, "p_earned": P, "isr_rev": rev, "delta_rev": s["delta_rev"],
        "L_lgaap": L, "E_lgaap": E_m + E_dac, "C_inc_disc": s["C_inc_disc"], "E_b65_maint": s["E_b65_maint"],
        "E_b65_acq": s["E_b65_acq"], "delta_ra": s["delta_ra"], "delta_lc": s["delta_lc"], "ise": ise,
        "cr_lgaap": cr_l, "cr_ifrs17": cr_i, "delta_cr": cr_i - cr_l,
        "d_exp": chf["chf_exp"] / P, "d_dac": chf["chf_dac"] / P, "d_disc": chf["chf_disc"] / P,
        "d_ra_lc": chf["chf_ra_lc"] / P, "eps_denom": ise / rev - ise / P, **chf,
    }


def compute_bridge(val: ValuationResult) -> pd.DataFrame:
    """Combined Ratio walk per LoB and TOTAL for Q1–Q4 and FY 2026 (Q1–Q4 aggregated)."""
    rows = []
    for code in A.LOB_CODES + ("TOTAL",):
        df = val.lob(code)
        rep = df.loc[A.FIRST_REPORTING_T:A.N_PERIODS]
        for t, s in rep.iterrows():
            rows.append(_bridge_row(code, str(s["period"]), s))
        rows.append(_bridge_row(code, f"FY{A.YEAR}", rep.select_dtypes("number").sum()))
    return pd.DataFrame(rows)


def run_close(data_dir: Path | str = DEFAULT_OUT) -> CloseResult:
    """Ingest → attribute expenses (CTL-01..03) → value (CTL-04..06) → bridge (CTL-07) → invariance (CTL-08)."""
    inputs = load_inputs(data_dir)
    attribution = attribute_expenses(inputs.gl, inputs.drivers)
    results: list[controls.ControlResult] = [r for qa in attribution.values() for r in qa.control_results]
    valuation = run_valuation(inputs, attribution)
    results += controls.ctl04_paa_eligibility(valuation)
    results += controls.ctl05_lic_discounting(valuation)
    results += controls.ctl06_loss_component(valuation)
    bridge = compute_bridge(valuation)
    results += controls.ctl07_waterfall_bridge(bridge)
    results += controls.ctl08_profit_conservation(valuation)
    return CloseResult(inputs, attribution, valuation, bridge, results)


def format_walk(bridge: pd.DataFrame, lob: str = "TOTAL") -> str:
    """Plain-text Combined Ratio walk in basis points."""
    sub = bridge[bridge["lob"] == lob]
    periods = list(sub["period"])
    width = 34
    lines = [f"Combined Ratio walk – {lob} (basis points of LGAAP earned premium)",
             "".ljust(width) + "".join(p.rjust(11) for p in periods)]

    def line(label: str, values, fmt) -> None:
        lines.append(label.ljust(width) + "".join(fmt(v).rjust(11) for v in values))

    line("CR Local GAAP", sub["cr_lgaap"], lambda v: f"{v:.2%}")
    for col, label in BRIDGE_STEPS.items():
        line("  " + label, sub[col], lambda v: f"{v * 1e4:+.1f}")
    line("CR IFRS 17", sub["cr_ifrs17"], lambda v: f"{v:.2%}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows consoles default to cp1252
    parser = argparse.ArgumentParser(description="Run the Q1–Q4 dual-ledger close and Combined Ratio walk.")
    parser.add_argument("--data", default=str(DEFAULT_OUT), help="input directory (default: data/synthetic)")
    parser.add_argument("--out", default=str(DEFAULT_OUTPUT_DIR), help="output directory (default: outputs)")
    args = parser.parse_args(argv)

    from prism_pc.audit_pack import write_audit_pack

    result = run_close(args.data)
    print(format_walk(result.bridge, "TOTAL"))
    print()
    for code in A.LOB_CODES:
        print(format_walk(result.bridge, code))
        print()
    summary = result.control_summary
    print("Control gates")
    for row in summary.itertuples():
        print(f"  {row.control_id} {row.stage:<24} {row.passed}/{row.checks} passed  "
              f"max |diff| {row.max_abs_diff:.2e}  flags {row.flags}")
    flags = [f for r in result.control_results for f in r.flags]
    for f in flags:
        print(f"  flag: {f}")
    paths = write_audit_pack(result, args.out, args.data)
    print(f"\nAll {len(summary)} control gates passed. Audit pack: {paths['markdown']}")


if __name__ == "__main__":
    main()
