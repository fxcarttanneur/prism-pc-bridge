# Welcome to Prism-PC-Bridge

Prism-PC-Bridge is an open-source Python pipeline that closes a P&C insurer's books on two bases in one run: the Swiss
statutory accounts (Local GAAP) and IFRS 17 under the Premium Allocation Approach (PAA). It explains the gap between the
two Combined Ratios step by step, so nobody has to reconstruct it by hand after the close.

These pages describe the method and the controls. They are written for reviewers, actuaries and auditors who need to
understand the close, re-perform it or challenge it.

## Where to start

| If you want to | Read |
| :-- | :-- |
| Run the close in ten minutes, in the browser or locally | [Getting started](getting-started.md) |
| Understand what the pipeline does and why | [1. Executive summary](01-executive-summary.md) |
| Check the algebra of the Combined Ratio walk and the profit conservation proof | [2. Bridge mathematics](02-combined-ratio-bridge-math.md) |
| Follow a GL expense into an IFRS 17.B65 / B66 bucket | [3. Expense attribution](03-expense-attribution-prism17.md) |
| Review the PAA, LIC, IFIE, Risk Adjustment and Loss Component measurement | [4. P&C valuation](04-pc-valuation-paa-lic.md) |
| See the order of the close and where each control gate sits | [5. Close acceleration DAG](05-close-acceleration-dag.md) |
| Understand what the AI agent may and may not do | [6. AI governance and control gates](06-ai-governance-controls.md) |
| See the results of the synthetic FY2026 close | [Case study results](07-q1-q4-case-study.md) |
| Read the method, proofs and results as one paper | [White paper](white-paper.md) |
| Re-perform a control | [Appendix B. Control assertions](appendix-b-control-assertions.md) |

## Single source of truth

Nobody types the financial figures in these pages. Every table and code block between
`<!-- BEGIN GENERATED: … -->` and `<!-- END GENERATED: … -->` markers comes from
[`src/prism_pc/docs_figures.py`](../src/prism_pc/docs_figures.py), which renders it from a close run on the committed
synthetic data. `tests/test_docs.py` fails CI if a block is out of date or if a figure appears in the text outside the
markers. To refresh the figures after you change the code or the assumptions:

```bash
python -m prism_pc.data_generator
python -m prism_pc.bridge_reconciler
python -m prism_pc.docs_figures          # rewrite the generated blocks
python -m prism_pc.docs_figures --check  # what CI runs (through pytest)
```

## Conventions

* Paragraph references such as `IFRS 17.59(a)` or `IFRS 17.B65(e)` refer to IFRS 17 *Insurance Contracts* as amended in
  June 2020.
* "Local GAAP" or "LGAAP" means the Swiss statutory basis modelled in the repository: undiscounted nominal claims
  reserves, pro rata temporis unearned premium, and broker commissions deferred and amortised (statutory DAC). See
  [Appendix C](appendix-c-references.md) for the regulatory sources.
* `t` is a quarter index. Quarters `1 … N_PERIODS` are the ledger quarters (a 2025 back-book plus the reported 2026
  year); later quarters are projected run-off, labelled `RO09`, `RO10`, … in the outputs.
* Symbols follow the README. The matching code name is given next to each symbol in `monospace`, so you can find every
  quantity in `outputs/dual_ledger_projection.csv`.

## Links

* **This site:** [https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge)
* **Source code:** [github.com/fxcarttanneur/prism-pc-bridge](https://github.com/fxcarttanneur/prism-pc-bridge)
* **Run the notebook in your browser:** [JupyterLite on GitHub Pages](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb)
* **Prism series:** [Prism-17](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-17) is the companion case study for life insurers. It uses the same B65/B66 expense method; the two projects share no code and each runs on its own
* **Archived releases with a DOI:** [Zenodo, DOI 10.5281/zenodo.25380818](https://doi.org/10.5281/zenodo.25380818)
* **Questions and corrections:** [GitHub issues](https://github.com/fxcarttanneur/prism-pc-bridge/issues)
* **Author:** Francois-Xavier Cart-Tanneur, Independent Consultant ([@fxcarttanneur](https://github.com/fxcarttanneur))

Prism-PC-Bridge is released under the [MIT licence](https://github.com/fxcarttanneur/prism-pc-bridge/blob/main/LICENSE). All data in this
documentation is synthetic.
