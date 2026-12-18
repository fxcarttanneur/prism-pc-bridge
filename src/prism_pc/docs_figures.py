"""Generated figures for the GitBook documentation in ``docs/`` (single source of truth, CLAUDE.md §1).

The Markdown chapters in ``docs/`` contain no typed-in financial figures. Every number they show sits
between a pair of markers::

    <!-- BEGIN GENERATED: case-study-spec -->
    ... rendered by this module ...
    <!-- END GENERATED: case-study-spec -->

and is rendered here from a close run. Run ``python -m prism_pc.docs_figures`` after any change to the
assumptions, the generator or the valuation to refresh the blocks, and ``python -m prism_pc.docs_figures
--check`` to verify they are current (``tests/test_docs.py`` does the same in CI).

Only figures that are stable across platforms are rendered: ratios to 0.01 % or 0.1 bp, CHF to the
thousand or the million, and control counts. Floating-point residuals of the control gates (of the order of
``1e-8``) are not rendered, since they are platform-dependent; the tolerance is.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from prism_pc import assumptions as A
from prism_pc.bridge_reconciler import BRIDGE_STEPS, CloseResult, format_walk, run_close
from prism_pc.controls import CONTROL_STAGES
from prism_pc.data_generator import DEFAULT_OUT, FILES

DOCS_DIR = Path("docs")
BLOCK_RE = re.compile(
    r"(<!-- BEGIN GENERATED: (?P<key>[a-z0-9-]+) -->\n)(?P<body>.*?)(<!-- END GENERATED: (?P=key) -->)", re.S)
FY = f"FY{A.YEAR}"
LOB_NAME = {lob.code: lob.name for lob in A.LINES}


# --------------------------------------------------------------------------------------
# Formatting helpers
# --------------------------------------------------------------------------------------


def _table(header: list[str], rows: list[list[str]], align: str | None = None) -> str:
    align = align or ":--" + "".join(" --:" for _ in header[1:])
    seps = align.split()
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(seps) + " |"]
    out += ["| " + " | ".join(r) + " |" for r in rows]
    return "\n".join(out)


def _m(x: float) -> str:
    """CHF millions, two decimals."""
    v = round(float(x) / 1e6, 2)
    return f"{0.0 if v == 0 else v:,.2f}"


def _k(x: float) -> str:
    """CHF thousands, one decimal."""
    v = round(float(x) / 1e3, 1)
    return f"{0.0 if v == 0 else v:,.1f}"


def _pct(x: float, nd: int = 2) -> str:
    return f"{x * 100:.{nd}f} %"


def _bp(x: float) -> str:
    v = round(x * 1e4, 1)
    return f"{0.0 if v == 0 else v:+.1f}"


def _code(text: str) -> str:
    return "```text\n" + text + "\n```"


# --------------------------------------------------------------------------------------
# Blocks
# --------------------------------------------------------------------------------------


def _fy(close: CloseResult, lob: str) -> pd.Series:
    b = close.bridge
    return b[(b["lob"] == lob) & (b["period"] == FY)].iloc[0]


def block_case_study_spec(close: CloseResult) -> str:
    rows = []
    for lob in A.LINES:
        rows.append([lob.name, f"`{lob.code}`", _m(lob.gwp_annual), _pct(lob.commission_rate, 1), _pct(lob.elr, 1),
                     " / ".join(f"{s:.0%}" for s in lob.written_split),
                     "expensed (17.59(a))" if lob.iacf_expensed else "deferred (17.28A)"])
    total = sum(lob.gwp_annual for lob in A.LINES)
    rows.append(["**Total**", "", f"**{_m(total)}**", "", "", "", ""])
    return _table(["Line of business", "Code", f"GWP {A.YEAR}, CHF m", "Commission", "A priori ELR",
                   "Written Q1 / Q2 / Q3 / Q4", "IACF"], rows, ":-- :-- --: --: --: :-- :--")


def block_key_assumptions(close: CloseResult) -> str:
    z = float(norm.ppf(A.RA_CONFIDENCE))
    q4 = f"{A.YEAR}Q4"
    rows = [
        ["Random seed (`SEED`)", f"{A.SEED}"],
        ["Ledger quarters (incl. back-book)", f"{A.PERIODS[0]} to {A.PERIODS[-1]} ({A.N_PERIODS} quarters)"],
        ["Reported quarters", f"{A.REPORTING_PERIODS[0]} to {A.REPORTING_PERIODS[-1]}"],
        ["Coverage period of every cohort", f"{A.COVERAGE_QUARTERS * 3} months"],
        ["Claims development horizon", f"{A.DEV_QUARTERS} quarters"],
        ["Full run-off horizon `HORIZON`", f"{A.HORIZON} quarters"],
        ["Risk Adjustment confidence level (IFRS 17.119)", f"{A.RA_CONFIDENCE:.0%} (z = {z:.4f})"],
        ["Back-book premium growth (2025 to 2026)", _pct(A.HIST_PREMIUM_GROWTH, 1)],
        ["Case reserve adequacy", _pct(A.CASE_RESERVE_ADEQUACY, 0)],
        [f"{A.SHOCK_PERIOD} cost shock, IT / Claims direct cost",
         " / ".join(f"x{A.Q3_COST_SHOCK[c]:.2f}" for c in ("IT", "CLAIMS"))],
        [f"{A.SHOCK_PERIOD} Commercial Liability maintenance driver", f"x{A.Q3_COMLIAB_DRIVER_SHOCK:.2f}"],
        [f"{q4} parallel yield-curve shift", f"{A.CURVE_SHIFT[q4] * 1e4:+.0f} bp"],
        ["Illiquidity adjustment on the risk-free curve", f"{A.ILLIQUIDITY_ADJ * 1e4:+.0f} bp"],
        ["CTL-04 LRC variability threshold (IFRS 17.53(a))", _pct(A.PAA_LRC_VARIABILITY_THRESHOLD, 0)],
        ["Run-off expense run-rate window", f"{A.RUNOFF_TRAILING_QUARTERS} quarters"],
        ["Control tolerance, CHF / ratio", f"{A.TOL_CHF:.0e} / {A.TOL_RATIO:.0e}"],
    ]
    return _table(["Assumption", "Value"], rows, ":-- :--")


def block_control_summary(close: CloseResult) -> str:
    s = close.control_summary
    rows = [[r.control_id, r.stage, f"{r.passed}/{r.checks}", str(r.flags)] for r in s.itertuples()]
    total_checks = int(s["checks"].sum())
    rows.append(["**All**", "", f"**{int(s['passed'].sum())}/{total_checks}**", f"**{int(s['flags'].sum())}**"])
    return _table(["Control", "Stage", "Checks passed", "Flags"], rows, ":-- :-- --: --:")


def block_control_flags(close: CloseResult) -> str:
    flags = []
    for r in close.control_results:
        if r.control_id != "CTL-06" or not r.flags:
            continue
        df = close.valuation.lob(r.scope).set_index("period")
        for p in df.index[(df["lc"] > A.TOL_CHF)]:
            row = df.loc[p]
            if p in A.REPORTING_PERIODS:
                flags.append([r.control_id, f"{r.scope} {p}", _k(row["fcf_lrc"]), _k(row["lrc"]), _k(row["lc"])])
    if not flags:
        return "_No flags were raised by this close run._"
    return _table(["Control", "Scope", "FCF of remaining coverage, CHF k", "LRC, CHF k", "Loss Component, CHF k"],
                  flags, ":-- :-- --: --: --:")


def block_walk_total(close: CloseResult) -> str:
    return _code(format_walk(close.bridge, "TOTAL"))


def block_walk_lobs(close: CloseResult) -> str:
    return "\n\n".join(_code(format_walk(close.bridge, code)) for code in A.LOB_CODES)


def block_fy_walk_by_lob(close: CloseResult) -> str:
    codes = A.LOB_CODES + ("TOTAL",)
    rows = [["CR Local GAAP"] + [_pct(_fy(close, c)["cr_lgaap"]) for c in codes]]
    for col, label in BRIDGE_STEPS.items():
        rows.append([label + ", bp"] + [_bp(_fy(close, c)[col]) for c in codes])
    rows.append(["CR IFRS 17"] + [_pct(_fy(close, c)["cr_ifrs17"]) for c in codes])
    rows.append(["Spread ΔCR, bp"] + [_bp(_fy(close, c)["delta_cr"]) for c in codes])
    return _table([FY] + [LOB_NAME.get(c, "Portfolio") for c in codes], rows)


def block_fy_chf_walk(close: CloseResult) -> str:
    """Numerator walk in CHF (CTL-07, second identity)."""
    codes = A.LOB_CODES + ("TOTAL",)
    rows = [
        ["Local GAAP claims + expenses (L + E)"] + [_m(_fy(close, c)["L_lgaap"] + _fy(close, c)["E_lgaap"]) for c in codes],
        ["Δ Exp: E_B65^maint − E_LGAAP^maint"] + [_m(_fy(close, c)["chf_exp"]) for c in codes],
        ["Δ DAC: E_B65^acq − E_LGAAP^DAC"] + [_m(_fy(close, c)["chf_dac"]) for c in codes],
        ["Δ Disc: C_inc^disc − L_LGAAP"] + [_m(_fy(close, c)["chf_disc"]) for c in codes],
        ["Δ RA/LC: ΔRA + ΔLC"] + [_m(_fy(close, c)["chf_ra_lc"]) for c in codes],
        ["IFRS 17 insurance service expenses (ISE)"] + [_m(_fy(close, c)["ise"]) for c in codes],
        ["Local GAAP earned premium (P)"] + [_m(_fy(close, c)["p_earned"]) for c in codes],
        ["IFRS 17 insurance revenue (P + Δ_rev)"] + [_m(_fy(close, c)["isr_rev"]) for c in codes],
    ]
    return _table([f"{FY}, CHF m"] + [LOB_NAME.get(c, "Portfolio") for c in codes], rows)


def block_expense_buckets(close: CloseResult) -> str:
    qs = list(A.REPORTING_PERIODS)
    tot = sum(close.attribution[q].by_lob for q in qs)
    raw = sum(close.attribution[q].raw_expense_total for q in qs)
    rows = [[b] + [_m(tot.loc[b, c]) for c in A.LOB_CODES] + [_m(tot.loc[b].sum())] for b in A.BUCKETS]
    rows.append(["**Total = GL expense**"] + [_m(tot[c].sum()) for c in A.LOB_CODES] + [f"**{_m(raw)}**"])
    return _table([f"{FY}, CHF m"] + list(A.LOB_CODES) + ["Total"], rows)


def block_step_down_shares(close: CloseResult) -> str:
    """Fully loaded share of each support pool's cost that ends in each bucket ({YEAR}Q1 drivers)."""
    qa = close.attribution[A.REPORTING_PERIODS[0]]
    n = len(A.COST_CENTERS)
    loading = qa.B @ np.linalg.inv(np.eye(n) - qa.W)  # bucket × centre: where one CHF of direct cost ends up
    rows = [[cc] + [_pct(loading[i, j], 1) for i in range(len(A.BUCKETS))] for j, cc in enumerate(A.COST_CENTERS)]
    return _table([f"{A.REPORTING_PERIODS[0]} pool"] + list(A.BUCKETS), rows)


def block_chain_ladder(close: CloseResult) -> str:
    rows = []
    for code, fit in close.valuation.fits.items():
        rows.append([LOB_NAME[code], f"{fit.cov:.2%}".replace("%", " %"),
                     ", ".join(f"{x:.4f}" for x in fit.ldf)])
    return _table(["Line of business", "Mack CoV", "Age-to-age factors (development years 1→2 … 9→10)"], rows,
                  ":-- --: :--")


def block_lc_path(close: CloseResult) -> str:
    c = close.valuation.lob("COMLIAB")
    on = c[c["lc"] > A.TOL_CHF]
    if on.empty:
        return "_Commercial Liability is not onerous in this run._"
    start, stop = A.FIRST_REPORTING_T, int(on.index.max()) + 1
    rows = []
    for t in range(start, stop + 1):
        r = c.loc[t]
        rows.append([str(r["period"]), _k(r["lrc"]), _k(r["fcf_lrc"]), _k(r["lrc"] - r["fcf_lrc"]), _k(r["lc"]),
                     _k(r["delta_lc"])])
    return _table(["Period", "LRC", "FCF of remaining coverage", "Headroom (LRC − FCF)", "Loss Component",
                   "ΔLC in ISE"], rows) + "\n\nCHF thousands."


def block_conservation(close: CloseResult) -> str:
    rows = []
    for code in A.LOB_CODES + ("TOTAL",):
        df = close.valuation.lob(code)
        rep = df.loc[A.FIRST_REPORTING_T:A.N_PERIODS]
        rows.append([LOB_NAME.get(code, "Portfolio"), _m(rep["uw_result_lgaap"].sum()),
                     _m(rep["ifrs_result_ex_b66"].sum()), _m(df["uw_result_lgaap"].sum()),
                     _m(df["ifrs_result_ex_b66"].sum())])
    return _table(["CHF m", f"{FY} Local GAAP", f"{FY} IFRS 17 (ISR + IFIE − B66)",
                   f"Full run-off ({A.HORIZON} quarters) Local GAAP", "Full run-off IFRS 17"], rows)


def block_data_files(close: CloseResult) -> str:
    frames = {"gl": close.inputs.gl, "drivers": close.inputs.drivers, "triangles": close.inputs.triangles,
              "curves": close.inputs.curves}
    rows = [[f"`data/synthetic/{FILES[k]}`", f"{len(frames[k]):,}", f"{len(frames[k].columns)}"] for k in FILES]
    return _table(["File", "Rows", "Columns"], rows, ":-- --: --:")


def block_control_matrix(close: CloseResult) -> str:
    s = close.control_summary.set_index("control_id")
    exc = {"CTL-01": "`TrialBalanceError`", "CTL-02": "`AllocationConservationError`",
           "CTL-03": "`AllocationConservationError`", "CTL-04": "flag (GMM review)",
           "CTL-05": "`ValuationTieOutError`", "CTL-06": "`ValuationTieOutError` / flag (LC recorded)",
           "CTL-07": "`BridgeTieOutError`", "CTL-08": "`BridgeTieOutError`"}
    scope = {"CTL-01": "ledger quarter", "CTL-02": "ledger quarter", "CTL-03": "ledger quarter",
             "CTL-04": "LoB × cohort", "CTL-05": "LoB + portfolio", "CTL-06": "LoB",
             "CTL-07": "LoB/portfolio × period", "CTL-08": "LoB + portfolio"}
    rows = [[cid, stage, scope[cid], str(int(s.loc[cid, "checks"])), exc[cid]] for cid, stage in CONTROL_STAGES.items()]
    return _table(["Control", "Stage", "Scope of one check", "Checks per close", "On failure"], rows,
                  ":-- :-- :-- --: :--")


BLOCKS: dict[str, Callable[[CloseResult], str]] = {
    "case-study-spec": block_case_study_spec,
    "key-assumptions": block_key_assumptions,
    "control-summary": block_control_summary,
    "control-flags": block_control_flags,
    "control-matrix": block_control_matrix,
    "walk-total": block_walk_total,
    "walk-lobs": block_walk_lobs,
    "fy-walk-by-lob": block_fy_walk_by_lob,
    "fy-chf-walk": block_fy_chf_walk,
    "expense-buckets": block_expense_buckets,
    "step-down-shares": block_step_down_shares,
    "chain-ladder": block_chain_ladder,
    "lc-path": block_lc_path,
    "conservation": block_conservation,
    "data-files": block_data_files,
}


# --------------------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------------------


def render_blocks(close: CloseResult) -> dict[str, str]:
    """Render every generated block from one close run."""
    return {key: fn(close).rstrip("\n") + "\n" for key, fn in BLOCKS.items()}


def fill(text: str, blocks: dict[str, str]) -> str:
    """Replace the body of every generated region in ``text``; unknown keys raise ``KeyError``."""

    def sub(m: re.Match[str]) -> str:
        key = m.group("key")
        if key not in blocks:
            raise KeyError(f"unknown generated block {key!r}")
        return m.group(1) + blocks[key] + m.group(4)

    return BLOCK_RE.sub(sub, text)


def stale_files(blocks: dict[str, str], docs_dir: Path = DOCS_DIR) -> list[Path]:
    """Docs whose generated regions differ from ``blocks``."""
    return [p for p in sorted(docs_dir.glob("*.md")) if fill(p.read_text(encoding="utf-8"), blocks) !=
            p.read_text(encoding="utf-8")]


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Refresh (or --check) the generated figures in docs/.")
    parser.add_argument("--data", default=str(DEFAULT_OUT), help="input directory (default: data/synthetic)")
    parser.add_argument("--docs", default=str(DOCS_DIR), help="docs directory (default: docs)")
    parser.add_argument("--check", action="store_true", help="exit 1 if any generated block is stale")
    args = parser.parse_args(argv)
    blocks = render_blocks(run_close(args.data))
    docs = Path(args.docs)
    stale = stale_files(blocks, docs)
    if args.check:
        for p in stale:
            print(f"stale: {p}")
        print("docs figures are current" if not stale else "run `python -m prism_pc.docs_figures` to refresh")
        return 1 if stale else 0
    for p in stale:
        p.write_text(fill(p.read_text(encoding="utf-8"), blocks), encoding="utf-8", newline="\n")
        print(f"updated {p}")
    if not stale:
        print("docs figures already current")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
