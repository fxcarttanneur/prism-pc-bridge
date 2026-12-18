"""Reproducible Markdown/JSON close Audit Pack generated from a :class:`CloseResult`."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING

from prism_pc import assumptions as A
from prism_pc.data_generator import FILES

if TYPE_CHECKING:  # pragma: no cover
    from prism_pc.bridge_reconciler import CloseResult


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_audit_pack(result: CloseResult, out_dir: Path | str, data_dir: Path | str | None = None) -> dict[str, Path]:
    """Write bridge/ledger CSVs plus ``audit_pack.json`` and ``audit_pack.md``; return their paths."""
    from prism_pc.bridge_reconciler import BRIDGE_STEPS, format_walk

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = {
        "bridge": out / "cr_bridge_q1_q4.csv",
        "ledger": out / "dual_ledger_projection.csv",
        "json": out / "audit_pack.json",
        "markdown": out / "audit_pack.md",
    }
    result.bridge.to_csv(paths["bridge"], index=False, float_format="%.10f")
    result.valuation.ledger.to_csv(paths["ledger"], index=False, float_format="%.6f")

    inputs = {}
    if data_dir is not None:
        inputs = {name: _sha256(Path(data_dir) / name) for name in FILES.values()}
    fits = {code: {"ldf": [round(float(x), 6) for x in f.ldf], "mack_cov": round(f.cov, 6)}
            for code, f in result.valuation.fits.items()}
    payload = {
        "seed": A.SEED,
        "tolerance_chf": A.TOL_CHF,
        "input_sha256": inputs,
        "controls": [r.to_dict() for r in result.control_results],
        "chain_ladder": fits,
        "bridge": result.bridge.round(10).to_dict(orient="records"),
    }
    paths["json"].write_text(json.dumps(payload, indent=2, default=float), encoding="utf-8")

    summary = result.control_summary
    md = [f"# Close Audit Pack – FY{A.YEAR} Q1–Q4", "",
          "Generated programmatically by `prism_pc.bridge_reconciler`; do not edit by hand.", "",
          "## Control gates", "", "| Control | Stage | Passed | Max abs diff | Flags |", "| :-- | :-- | --: | --: | --: |"]
    for row in summary.itertuples():
        md.append(f"| {row.control_id} | {row.stage} | {row.passed}/{row.checks} | {row.max_abs_diff:.2e} | {row.flags} |")
    flags = [f for r in result.control_results for f in r.flags]
    if flags:
        md += ["", "### Flags", ""] + [f"- {f}" for f in flags]
    md += ["", "## Combined Ratio walk", ""]
    for code in ("TOTAL",) + A.LOB_CODES:
        md += ["```text", format_walk(result.bridge, code), "```", ""]
    md += ["## Chain-Ladder / Mack", "", "| LoB | Mack CoV | Age-to-age factors |", "| :-- | --: | :-- |"]
    for code, f in fits.items():
        md.append(f"| {code} | {f['mack_cov']:.2%} | {', '.join(f'{x:.4f}' for x in f['ldf'])} |")
    md += ["", "Bridge steps: " + "; ".join(BRIDGE_STEPS.values()) + "."]
    paths["markdown"].write_text("\n".join(md) + "\n", encoding="utf-8")
    return paths
