# Getting started

This page takes you from nothing to an audited dual-ledger close of the synthetic Swiss P&C insurer: both Combined
Ratios, the walk between them and the Audit Pack. Pick the browser route to look around without installing anything, or
the local route to run the full pipeline, the tests and the documentation checks.

## Option 1: run it in your browser

[**Open the notebook**](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb).
Python runs inside the page (JupyterLite and Pyodide), so nothing is installed and no data leaves your browser. Run the
cells in order with **Shift + Enter**; the first cell takes a few seconds while Python loads.

| Notebook | What it shows |
|---|---|
| `01_pc_combined_ratio_walk` | the FY2026 close and its eight control gates, the Combined Ratio walk by quarter and by line, the Commercial Liability Loss Component, multi-period profit conservation and the control evidence |

## Option 2: run it locally

You need Python 3.11 or later and git.

```bash
git clone https://github.com/fxcarttanneur/prism-pc-bridge.git
cd prism-pc-bridge
pip install -e ".[dev]"
```

### 1. Generate the synthetic insurer

```bash
python -m prism_pc.data_generator
```

This writes the general ledger, the step-down drivers, the claims triangles and the CHF discount curves to
`data/synthetic/`. The generator is deterministic (fixed seed), so it reproduces the committed files exactly. The
columns are described in [Appendix A](appendix-a-data-schema.md).

### 2. Close the year

```bash
python -m prism_pc.bridge_reconciler
```

The run ingests the ledger, allocates every expense with the step-down matrix, values both ledgers over the full run-off
and computes the walk from the Local GAAP to the IFRS 17 Combined Ratio. It takes about a second and prints the walk and
the result of every control gate. If an accounting identity breaks, the run stops with a named exception
(`TrialBalanceError`, `AllocationConservationError`, `ValuationTieOutError`, `BridgeTieOutError`) instead of producing
figures.

The results go to `outputs/`:

| File | Contents |
|---|---|
| `cr_bridge_q1_q4.csv` | the walk per line of business and quarter, plus the full year |
| `dual_ledger_projection.csv` | every quantity of both ledgers per line and period, over the full run-off |
| `audit_pack.md`, `audit_pack.json` | control results, input file hashes and the walk, for a reviewer or an auditor |

### 3. Run the tests

```bash
pytest
```

The suite re-performs the eight control gates, proves multi-period profit conservation, executes the notebook and checks
that every figure in these pages is current with the code.

### 4. Open the notebook locally

```bash
pip install -e ".[notebooks]"
jupyter lab notebooks/01_pc_combined_ratio_walk.ipynb
```

## Where to go next

* [Executive summary](01-executive-summary.md): the problem and the approach in one page
* [Combined Ratio bridge mathematics](02-combined-ratio-bridge-math.md): the identity behind the walk
* [Close acceleration DAG](05-close-acceleration-dag.md): the order of the close and where each control sits
* [Q1–Q4 case study](07-q1-q4-case-study.md): the results of the synthetic FY2026 close
* [Appendix B](appendix-b-control-assertions.md): how to re-perform each control
