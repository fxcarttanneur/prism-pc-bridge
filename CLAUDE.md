# CLAUDE.md — Project Guidelines for `prism-pc-bridge`

## 1. Domain & Architectural Scope
- **P&C Only (PAA + LIC):** This repository models Property & Casualty portfolios under the IFRS 17 **Premium Allocation Approach (PAA, IFRS 17.53–59)** and discounted **Liability for Incurred Claims (LIC)**. Do **not** import or implement long-duration Life GMM CSM unlocking mechanics (those belong strictly to `Prism-CSM`).
- **Dual-Ledger Baseline:** Local GAAP represents **Swiss Statutory Accounting (Swiss Code of Obligations / FINMA-RS 2008/44)** on an undiscounted nominal basis. IFRS 17 represents discounted fulfillment cash flows + Risk Adjustment + Loss Component (if onerous).
- **Single Source of Truth:** All numbers, tables, and charts in `notebooks/` and `paper/manuscript.qmd` must be generated programmatically by `src/prism_pc/`. Never hardcode financial figures in prose or notebooks.

## 2. Numerical & Actuarial Guardrails
- **Reproducibility:** Always seed random number generators explicitly (e.g., `np.random.default_rng(42)`) in `data_generator.py` so synthetic Q1–Q4 datasets are 100% deterministic.
- **Penny-Exact Reconciliation:** Every close run must pass all 8 control gates (`CTL-01` through `CTL-08`) in `src/prism_pc/controls.py` with a tolerance of `1e-6` CHF (penny-exact to `0.00`).
- **Linear Algebra Stability:** Validate spectral radius $\rho(\mathbf{W}) < 1$ and column-sum conservation before inverting $(\mathbf{I} - \mathbf{W})$ in `expense_adapter.py`.
- **Multi-Period Profit Conservation:** Any change to valuation or bridge logic must pass `tests/test_bridge_conservation.py`, proving cumulative undiscounted underwriting profit over full run-off is identical across LGAAP and IFRS 17.

## 3. Coding Conventions
- **Stack:** Python 3.11+, `numpy`, `pandas`, `scipy`, `matplotlib`, `pytest`. Keep dependencies compatible with **JupyterLite (Pyodide)** so notebooks run in-browser with zero installation.
- **Style & Typing:** Use full type annotations (`from __future__ import annotations`), `dataclasses` or `pydantic` for configuration/schemas, and docstrings referencing exact IFRS 17 paragraphs (e.g., `IFRS 17.B65(e)`, `IFRS 17.59(a)`).
- **No Silent Failures:** Raise explicit custom exceptions (`TrialBalanceError`, `AllocationConservationError`, `BridgeTieOutError`) rather than logging warnings when accounting identities break.

## 4. Governance & AI Agent Boundaries
- **Deterministic Core, Probabilistic Edge:** LLM/AI scripts in `.github/workflows/ai_governance_agent.yml` may **only** draft CFO variance commentary or propose cost-center reclassifications via Pull Request diffs. They must never mutate ledger outputs or bypass `controls.py`.
- **Git Hygiene:** Never commit directly to `main`; use feature branches and verify `pytest` passes before opening PRs.

## 5. Manuscript & Documentation (`paper/manuscript.qmd`)
- **Format:** Write `paper/manuscript.qmd` in Quarto Markdown with standard LaTeX math (`\leq`, `\geq`, `\mathbf{W}`) and BibTeX citations (`@key` referencing `paper/references.bib`) so it compiles cleanly to both **SSRN PDF** and **Microsoft Word (`.docx`)**.
- **Target Depth:** Maintain academic/practitioner rigor suitable for a 24+ page SSRN working paper, including complete derivations, control matrices, and technical Appendices A–D.

## 6. Verification Commands
Run these commands after any code modification to confirm the repository is healthy:
```bash
python -m prism_pc.data_generator
python -m prism_pc.bridge_reconciler
pytest -v
```
