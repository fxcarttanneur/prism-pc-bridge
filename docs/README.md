# Prism-PC-Bridge technical documentation

This is the methodology and control documentation of `prism-pc-bridge`, written for reviewers, actuaries and auditors
who need to understand, re-perform or challenge the dual-ledger close: Swiss statutory (Local GAAP) Combined Ratio on one
side, IFRS 17 Premium Allocation Approach (PAA) insurance service result on the other, and the exact walk between them.

## How to read it

| If you want to… | Read |
| :-- | :-- |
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
