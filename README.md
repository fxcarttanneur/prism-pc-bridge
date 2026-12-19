# Prism-PC-Bridge: dual-ledger close and Combined Ratio walk for P&C insurers (Local GAAP to IFRS 17)

[![Docs on GitBook](https://img.shields.io/badge/docs-GitBook-blue?logo=gitbook)](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge)
[![Run in your browser](https://jupyterlite.rtfd.io/en/latest/_static/badge.svg)](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25380818.svg)](https://doi.org/10.5281/zenodo.25380818)
[![CI Close Pipeline](https://github.com/fxcarttanneur/prism-pc-bridge/actions/workflows/monthly_close.yml/badge.svg)](https://github.com/fxcarttanneur/prism-pc-bridge/actions/workflows/monthly_close.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Prism-PC-Bridge is an open-source Python pipeline for Property & Casualty insurers that report on two bases. In one
run it closes the books under the Swiss statutory accounts (the **Local GAAP Combined Ratio**) and under IFRS 17 with
the Premium Allocation Approach (the **insurance service result**). It also explains the gap between the two, step by
step, so the reconciliation comes out of the close instead of being rebuilt by hand afterwards.

Insurers in this position usually steer the business on the Local GAAP Combined Ratio, while the group and investors
read IFRS 17. At quarter end, Finance and Actuarial teams rebuild the "Combined Ratio walk" from separate spreadsheets:
the expense boundary (IFRS 17 B65-B66), the timing of acquisition costs, claims discounting, and movements in the Risk
Adjustment and Loss Component. That work typically takes three to five days after the figures are otherwise final.
This pipeline does it as part of the close.

> **Part of the Prism series.** Each project is a separate, self-contained case study on synthetic data, and none needs another to run.
>
> | Project | Business | IFRS 17 model | Question it answers |
> | :-- | :-- | :-- | :-- |
> | [Prism-17](https://github.com/fxcarttanneur/prism-17-ifrs17-expenses) | Life | expenses flow through the Contractual Service Margin (IFRS 17.B65-B66) | which costs are directly attributable (B65) or not (B66), and how they reach each group of contracts |
> | [Prism-CSM](https://github.com/fxcarttanneur/prism-csm-ifrs17-reconciler) | Life | Contractual Service Margin roll-forward under the GMM and the VFA | whether the CSM rolled forward from the actuarial projections ties out to the subledger, to the cent |
> | **Prism-PC-Bridge** (this repository) | Property & Casualty, gross | Premium Allocation Approach (IFRS 17.53-59), discounted Liability for Incurred Claims | why the gross IFRS 17 Combined Ratio differs from the Local GAAP one, driver by driver |
> | [Prism-RI](https://github.com/fxcarttanneur/prism-ri) | Property & Casualty, net of reinsurance | reinsurance contracts held under the PAA (IFRS 17.60-70A) | why the net Combined Ratios differ once quota share, surplus and excess of loss treaties are taken into account |
>
> Prism-PC-Bridge uses the same B65/B66 step-down method as Prism-17, implemented again for P&C in
> `src/prism_pc/expense_adapter.py`. Prism-RI starts its walk from the gross spread explained here. No code is shared
> between the repositories.
>
> [Prism Suite](https://github.com/fxcarttanneur/prism-suite) runs the four modules in one close from a single command line.

> **Status:** a working prototype on synthetic data. It has the dual-ledger close, the Combined Ratio walk, eight
> control gates, an Audit Pack, AI-drafted commentary that a person reviews, documentation generated from the code and
> a notebook that runs in the browser.

## Design principle

The calculations (expense allocation, valuation, the walk and every control) are plain, repeatable code. The AI agent
sits outside them: it can draft commentary and suggest reclassifications, nothing more. It never types a figure, and
nothing it writes is used until a person approves a pull request.

## Quick start

```bash
pip install -e ".[dev]"
python -m prism_pc.data_generator          # writes data/synthetic/ (deterministic, seed 42)
python -m prism_pc.bridge_reconciler       # dual-ledger close, CR walk, CTL-01..CTL-08, Audit Pack in outputs/
pytest
```

The close takes about a second. Results and the Audit Pack go to `outputs/`.

## Run in your browser

[**Open the notebook**](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb):
Python runs inside the web page (JupyterLite and Pyodide). You install nothing, and no data leaves your browser.

| Notebook | What it shows |
|---|---|
| `01_pc_combined_ratio_walk` | the FY2026 close and its eight control gates, the Combined Ratio walk by quarter and by line, the Commercial Liability Loss Component, multi-period profit conservation and the control evidence |

The same notebook is in [`notebooks/`](notebooks/) if you prefer a local Jupyter (`pip install -e ".[notebooks]"`). CI
runs it on every push. `.github/workflows/jupyterlite.yml` rebuilds the site and publishes it to GitHub Pages on every
push to `main`, and `lite/build.sh` builds it locally.

## The synthetic insurer

The data describes a Swiss P&C insurer that writes **CHF 500M gross written premium** a year in three lines. The
pipeline closes 2026 quarter by quarter on top of a 2025 back-book, then runs the portfolio off until every claim is
paid.

| Line | 2026 GWP | Profile | What it isolates |
|---|---|---|---|
| Motor Liability | CHF 220M | medium tail | expense boundary and discounting, sensitive to the CHF yield curve |
| Property | CHF 180M | short tail, seasonal | acquisition cash flows expensed when incurred (IFRS 17.59(a)) against Local GAAP DAC |
| Commercial Liability | CHF 100M | long tail | onerous contracts: Loss Component recognition and reversal |

**Built-in scenario for the case study**

- In Q3 2026, costs in the IT and Claims cost centres jump. Most of the extra maintenance cost lands on Commercial
  Liability.
- In Q4 2026, the CHF yield curve falls.
- Together these make Commercial Liability onerous. A Loss Component is recognised and later fully reversed.

## Input files (`data/synthetic/`)

| File | Contents |
|---|---|
| `gl_postings_q1_q4.csv` | general-ledger postings: account, debit/credit, amount, cost centre, line, accident quarter |
| `cost_center_drivers.csv` | step-down drivers (matrix W), classification into IFRS 17 buckets (matrix B) and line allocation keys |
| `claims_triangles.csv` | paid and incurred triangles per line (Motor, Property, Commercial Liability) |
| `snb_yield_curves.csv` | CHF risk-free spot curves plus illiquidity adjustment at each valuation date |

The columns are specified in [Appendix A](docs/appendix-a-data-schema.md).

## How the bridge works

**Two Combined Ratios.** For period $t$, Local GAAP uses undiscounted, nominal amounts. IFRS 17 (PAA) divides
insurance service expenses by insurance revenue:

$$CR_{\text{LGAAP}, t} = \frac{L_{\text{LGAAP}, t} + E_{\text{LGAAP}, t}}{P_{\text{earned}, t}} \qquad CR_{\text{IFRS 17}, t} = \frac{C_{\text{inc}, t}^{\text{disc}} + E_{\text{B65}, t}^{\text{maint}} + E_{\text{B65}, t}^{\text{acq}} + \Delta RA_t + \Delta LC_t}{P_{\text{earned}, t} + \Delta_{\text{rev}, t}}$$

**The walk.** The gap $\Delta CR_t = CR_{\text{IFRS 17}, t} - CR_{\text{LGAAP}, t}$ splits exactly into four drivers
and one term for the change of denominator:

| Step | Driver | IFRS 17 |
|---|---|---|
| $\Delta_{\text{Exp}}$ | attributable maintenance expense against all Local GAAP expense | B65-B66 boundary |
| $\Delta_{\text{DAC}}$ | IFRS 17 acquisition cash flows against statutory DAC amortisation | 28A, 59(a) |
| $\Delta_{\text{Disc}}$ | discounted incurred claims against nominal claims | 36, B72 |
| $\Delta_{\text{RA/LC}}$ | Risk Adjustment and Loss Component movements | 37, 57-58 |
| $\varepsilon_{\text{denom}}$ | re-basing from earned premium to insurance revenue | B126 |

**Expense attribution (`src/prism_pc/expense_adapter.py`).** Ledger postings $\mathbf{g}$ are allocated to IFRS 17
buckets in two steps, $\mathbf{e} = \mathbf{B}(\mathbf{I} - \mathbf{W})^{-1}\mathbf{M}\mathbf{g}$. $\mathbf{M}$ maps
accounts to cost centres. $\mathbf{W}$ passes the cost of the support pools (IT, HR, Facilities, Actuarial, Legal) on to
the other pools, and its spectral radius must be below 1. $\mathbf{B}$ splits the result into B65(e) acquisition, B65
maintenance and claims handling, B66 non-attributable overhead, and investment expenses.

**Valuation (`src/prism_pc/pc_valuation.py`).** This covers the PAA liability for remaining coverage, the LIC from
Chain-Ladder and Mack discounted at current CHF rates, insurance finance income or expense, the Risk Adjustment and the
onerous-contract test.

**Profit conservation.** Over the full run-off, total undiscounted underwriting profit is the same on both bases. The
bridge only moves profit between periods and between lines of the income statement:

$$\sum_{t=1}^{T} \left( P_{\text{earned}, t} - L_{\text{LGAAP}, t} - E_{\text{LGAAP}, t} \right) \equiv \sum_{t=1}^{T} \left( ISR_t + IFIE_t - E_{\text{B66}, t} \right)$$

The full derivation is in [Combined Ratio bridge mathematics](docs/02-combined-ratio-bridge-math.md).

## Control gates (`src/prism_pc/controls.py`)

Every close must pass eight checks before any figure is released:

| Control | Stage | Rule | On failure |
|---|---|---|---|
| CTL-01 | GL ingestion | mapped expense buckets equal the raw trial balance | `TrialBalanceError` |
| CTL-02 | Step-down matrix | spectral radius $\rho(\mathbf{W}) < 1$ and driver weights sum to 1 | `AllocationConservationError` |
| CTL-03 | Expense attribution | the IFRS 17 buckets add back to the ledger | `AllocationConservationError` |
| CTL-04 | PAA eligibility | coverage period of 12 months or less, or LRC variability within threshold | cohort flagged for GMM review |
| CTL-05 | LIC discounting | discounted LIC plus IFIE accretion reconciles to nominal ultimate claims | `ValuationTieOutError` |
| CTL-06 | Loss Component | onerous test when fulfilment cash flows exceed the LRC | Loss Component recorded and flagged |
| CTL-07 | Waterfall bridge | $CR_{\text{LGAAP}} + \sum \Delta = CR_{\text{IFRS 17}}$ for every line and period | `BridgeTieOutError` |
| CTL-08 | Multi-period invariance | cumulative profit over the full run-off is the same on both bases | CI test suite fails |

[Appendix B](docs/appendix-b-control-assertions.md) specifies each control in enough detail for an auditor to
re-perform it.

## AI governance agent (`src/prism_pc/governance_agent.py`)

The agent drafts the CFO's Combined Ratio walk commentary from the audited close and can suggest cost-centre
reclassifications. It never types a figure. It refers to figures by name, code fills in the audited values, and a check
rejects any draft that does otherwise. Each suggested reclassification is run through the control gates before anyone
sees it. The draft goes into `governance/` through a pull request, never straight onto `main`.

By default it runs on your own computer through the [Claude Code](https://code.claude.com) command-line tool and your
Claude sign-in, so you need no API key or API credits:

```bash
python -m prism_pc.governance_agent            # Claude Code if installed and signed in, else the template draft
python -m prism_pc.governance_agent --verify   # re-check the draft against a fresh close
```

Sign the command-line tool in once (run `claude`, then type `/login`). After a run, commit `governance/` on a branch
and open a pull request. `--engine offline` writes the template draft without a model. `--engine api` uses the paid
Claude API (`pip install -e ".[ai]"` and `ANTHROPIC_API_KEY`).

## Workflows (`.github/workflows/`)

| Workflow | Trigger | What it does |
|---|---|---|
| `monthly_close.yml` | every push and pull request | generates the data, runs the dual-ledger close on Python 3.11 and 3.12, runs the tests and uploads the Audit Pack |
| `ai_governance_agent.yml` | by hand, or after a green close on `main` when the paid API is opted in (`PRISM_GOVERNANCE_ENGINE=api`) | drafts the commentary (template or API), gates it and opens a pull request for review |
| `jupyterlite.yml` | push to `main`, pull requests | builds the browser notebook site and publishes it to GitHub Pages |

## Documentation

The documentation is on GitBook:
**[https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge)**.
If you are new, start with [Getting started](docs/getting-started.md). It takes you to a first audited close, in the
browser or on your computer. The same pages are in [`docs/`](docs/). Nobody types the figures in them:
`src/prism_pc/docs_figures.py` renders every table from a close run, and CI fails if one is out of date.

**Reference**

- [Executive summary](docs/01-executive-summary.md): the problem and the approach
- [Combined Ratio bridge mathematics](docs/02-combined-ratio-bridge-math.md): the walk and the profit conservation proof
- [Expense attribution](docs/03-expense-attribution-prism17.md): the step-down and the B65-B66 rules
- [P&C valuation](docs/04-pc-valuation-paa-lic.md): PAA, discounted LIC, IFIE, Risk Adjustment and Loss Component
- [Close acceleration DAG](docs/05-close-acceleration-dag.md): the order of the close and where each control sits
- [AI governance and control gates](docs/06-ai-governance-controls.md): what the agent may and may not do

**Results and paper**

- [Case study results](docs/07-q1-q4-case-study.md): the results of the synthetic FY2026 close
- [White paper](docs/white-paper.md): the method, the proofs and the results as one paper

**Appendices**

- [Data schema](docs/appendix-a-data-schema.md), [control assertions](docs/appendix-b-control-assertions.md),
  [references](docs/appendix-c-references.md)

## Roadmap

1. ✅ Repository, synthetic Swiss P&C insurer, input contracts
2. ✅ Step-down expense attribution, PAA and discounted LIC valuation, exact Combined Ratio walk, eight control gates
3. ✅ Audit Pack and CI close pipeline
4. ✅ AI governance agent behind a pull-request review gate
5. ✅ Methodology and control documentation generated from the code, Q1-Q4 case study
6. ✅ Notebook that runs in the browser (JupyterLite), published on GitHub Pages
7. ✅ Documentation site on GitBook and archived releases with a DOI on Zenodo

## How to cite

Each GitHub release is archived on Zenodo. Cite all versions with
[10.5281/zenodo.25380818](https://doi.org/10.5281/zenodo.25380818), or v0.1.0 alone with
[10.5281/zenodo.25380819](https://doi.org/10.5281/zenodo.25380819). Citation details are in [`CITATION.cff`](CITATION.cff); GitHub's "Cite this repository"
button gives them in APA and BibTeX.

## Author

Francois-Xavier Cart-Tanneur, Independent Consultant ([@fxcarttanneur](https://github.com/fxcarttanneur)).
Questions and corrections are welcome through the [issue tracker](https://github.com/fxcarttanneur/prism-pc-bridge/issues).

## Licence

MIT
