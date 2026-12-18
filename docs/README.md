# Welcome to Prism-PC-Bridge

Prism-PC-Bridge is an open-source Python pipeline that closes a P&C insurer's books on two bases at once, the Swiss
statutory accounts (Local GAAP) and IFRS 17 under the Premium Allocation Approach (PAA), and explains the difference
between the two Combined Ratios with an exact, audited walk. Reconciliation stops being a forensic exercise after the
close and becomes a by-product of the calculation.

These pages are the methodology and control documentation, written for reviewers, actuaries and auditors who need to
understand, re-perform or challenge the dual-ledger close: the Local GAAP Combined Ratio on one side, the IFRS 17 PAA
insurance service result on the other, and the exact walk between them.

## Where to start

| If you want to | Read |
| :-- | :-- |
| Run the close in ten minutes, in the browser or locally | [Getting started](getting-started.md) |
| Understand what the pipeline does and why | [1. Executive summary](01-executive-summary.md) |
| Check the algebra of the Combined Ratio walk and the profit conservation proof | [2. Bridge mathematics](02-combined-ratio-bridge-math.md) |
| Follow a GL expense into an IFRS 17.B65 / B66 bucket | [3. Expense attribution](03-expense-attribution-prism17.md) |
| Review the PAA, LIC, IFIE, Risk Adjustment and Loss Component measurement | [4. P&C valuation](04-pc-valuation-paa-lic.md) |
| See the order of the close and where each control gate sits | [5. Close acceleration DAG](05-close-acceleration-dag.md) |
| See the results of the synthetic FY2026 close | [7. Case study](07-q1-q4-case-study.md) |
| Re-perform a control | [Appendix B. Control assertions](appendix-b-control-assertions.md) |

Chapter 6 (AI governance controls) is maintained together with the governance workflow and is not part of this set.

## Single source of truth

No financial figure in these pages is typed by hand. Every table and code block between
`<!-- BEGIN GENERATED: … -->` and `<!-- END GENERATED: … -->` markers is rendered by
[`src/prism_pc/docs_figures.py`](../src/prism_pc/docs_figures.py) from a close run on the committed synthetic data, and
`tests/test_docs.py` fails CI if any of them is stale or if a figure appears in the prose outside those markers. To
refresh the figures after a change to the code or the assumptions:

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
* Symbols follow the README; code identifiers are given in `monospace` next to them so that every quantity can be found
  in `outputs/dual_ledger_projection.csv`.

## Links

* **This site:** [https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge)
* **Source code:** [github.com/fxcarttanneur/prism-pc-bridge](https://github.com/fxcarttanneur/prism-pc-bridge)
* **Run the notebook in your browser:** [JupyterLite on GitHub Pages](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb)
* **Companion project:** [Prism-17](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-17), IFRS 17 expense attribution for life insurers
* **Questions and corrections:** [GitHub issues](https://github.com/fxcarttanneur/prism-pc-bridge/issues)
* **Author:** Francois-Xavier Cart-Tanneur, Independent Consultant ([@fxcarttanneur](https://github.com/fxcarttanneur))

Prism-PC-Bridge is released under the [MIT licence](https://github.com/fxcarttanneur/prism-pc-bridge/blob/main/LICENSE). All data in this
documentation is synthetic.
