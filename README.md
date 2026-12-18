# Prism-PC-Bridge: dual-ledger close and Combined Ratio walk for P&C insurers (Local GAAP to IFRS 17)

[![Docs on GitBook](https://img.shields.io/badge/docs-GitBook-blue?logo=gitbook)](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge)
[![Run in your browser](https://jupyterlite.rtfd.io/en/latest/_static/badge.svg)](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb)
[![CI Close Pipeline](https://github.com/fxcarttanneur/prism-pc-bridge/actions/workflows/monthly_close.yml/badge.svg)](https://github.com/fxcarttanneur/prism-pc-bridge/actions/workflows/monthly_close.yml)
[![Licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Prism-PC-Bridge is an open-source Python pipeline that closes a Property & Casualty insurer's books on two bases in a
single deterministic pass: the **Local GAAP Combined Ratio** of the Swiss statutory accounts and the **IFRS 17
insurance service result** under the Premium Allocation Approach. It explains the difference between the two with an
exact, audited walk, so reconciliation becomes a by-product of the calculation instead of a manual exercise after the
close.

P&C insurers that report on both bases steer the business on the Local GAAP Combined Ratio, while their group and
investors read IFRS 17. Finance and Actuarial teams typically compute each effect in a separate spreadsheet and rebuild
the "Combined Ratio walk" at quarter end: expense boundaries (IFRS 17 B65-B66), acquisition cost timing, claims
discounting, and Risk Adjustment and Loss Component movements. That reconstruction is a three-to-five-day bottleneck
after the figures are otherwise final; the pipeline is built to fold it into the close itself.

> **Scope:** [Prism-CSM](https://github.com/fxcarttanneur/prism-csm-ifrs17-reconciler) models long-duration Life
> portfolios under the IFRS 17 General Measurement Model. Prism-PC-Bridge is built for **P&C portfolios** under the
> **Premium Allocation Approach (PAA, IFRS 17.53-59)** with a discounted **Liability for Incurred Claims (LIC)**. Its
> general-ledger expense attribution follows [Prism-17](https://github.com/fxcarttanneur/prism-17-ifrs17-expenses)
> (IFRS 17 B65-B66).

> **Status:** working prototype on synthetic data: deterministic dual-ledger close, exact Combined Ratio walk, eight
> control gates, Audit Pack, AI-drafted commentary behind a human review gate, documentation generated from the code
> and a browser notebook.

## Design principle

Deterministic, auditable maths (expense allocation, valuation, the walk and every control) is kept strictly apart from
the AI agent, which only *drafts* commentary and *proposes* reclassifications. The model never types a figure, and
nothing it writes reaches the books without a human approving a pull request.

## Quick start

```bash
pip install -e ".[dev]"
python -m prism_pc.data_generator          # writes data/synthetic/ (deterministic, seed 42)
python -m prism_pc.bridge_reconciler       # dual-ledger close, CR walk, CTL-01..CTL-08, Audit Pack in outputs/
pytest
```

The full close runs in about a second and writes its results and the Audit Pack to `outputs/`.

## Run in your browser

[**Open the notebook**](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb):
Python runs in the page (JupyterLite and Pyodide), so there is nothing to install and no data leaves the browser.

| Notebook | What it shows |
|---|---|
| `01_pc_combined_ratio_walk` | the FY2026 close and its eight control gates, the Combined Ratio walk by quarter and by line, the Commercial Liability Loss Component, multi-period profit conservation and the control evidence |

The same notebook is in [`notebooks/`](notebooks/) for a local Jupyter (`pip install -e ".[notebooks]"`), and CI runs it
on every push. The site is rebuilt and published to GitHub Pages by `.github/workflows/jupyterlite.yml` on every push to
`main` (`lite/build.sh` builds it locally).

## The synthetic insurer

A Swiss P&C insurer writing **CHF 500M gross written premium** a year across three lines, closed quarter by quarter
over 2026 on top of a 2025 back-book, then projected in run-off until every claim is paid.

| Line | 2026 GWP | Profile | What it isolates |
|---|---|---|---|
| Motor Liability | CHF 220M | medium tail | expense boundary and discounting, sensitive to the CHF yield curve |
| Property | CHF 180M | short tail, seasonal | acquisition cash flows expensed when incurred (IFRS 17.59(a)) against Local GAAP DAC |
| Commercial Liability | CHF 100M | long tail | onerous contracts: Loss Component recognition and reversal |

**Built-in scenario for the case study**

- Q3 2026: an IT and Claims cost-centre inflation shock, whose maintenance cost lands mainly on Commercial Liability.
- Q4 2026: a drop in the CHF yield curve.
- Together they make Commercial Liability onerous, so a Loss Component is recognised and later fully reversed.

## Input files (`data/synthetic/`)

| File | Contents |
|---|---|
| `gl_postings_q1_q4.csv` | general-ledger postings: account, debit/credit, amount, cost centre, line, accident quarter |
| `cost_center_drivers.csv` | step-down drivers (matrix W), classification into IFRS 17 buckets (matrix B) and line allocation keys |
| `claims_triangles.csv` | paid and incurred triangles per line (Motor, Property, Commercial Liability) |
| `snb_yield_curves.csv` | CHF risk-free spot curves plus illiquidity adjustment at each valuation date |

The columns are specified in [Appendix A](docs/appendix-a-data-schema.md).

## How the bridge works

**Two Combined Ratios.** For period $t$, Local GAAP works on an undiscounted, nominal basis; IFRS 17 (PAA) divides
insurance service expenses by insurance revenue:

$$CR_{\text{LGAAP}, t} = \frac{L_{\text{LGAAP}, t} + E_{\text{LGAAP}, t}}{P_{\text{earned}, t}} \qquad CR_{\text{IFRS 17}, t} = \frac{C_{\text{inc}, t}^{\text{disc}} + E_{\text{B65}, t}^{\text{maint}} + E_{\text{B65}, t}^{\text{acq}} + \Delta RA_t + \Delta LC_t}{P_{\text{earned}, t} + \Delta_{\text{rev}, t}}$$

**The walk.** The spread $\Delta CR_t = CR_{\text{IFRS 17}, t} - CR_{\text{LGAAP}, t}$ splits exactly into four drivers
plus a denominator term:

| Step | Driver | IFRS 17 |
|---|---|---|
| $\Delta_{\text{Exp}}$ | attributable maintenance expense against all Local GAAP expense | B65-B66 boundary |
| $\Delta_{\text{DAC}}$ | IFRS 17 acquisition cash flows against statutory DAC amortisation | 28A, 59(a) |
| $\Delta_{\text{Disc}}$ | discounted incurred claims against nominal claims | 36, B72 |
| $\Delta_{\text{RA/LC}}$ | Risk Adjustment and Loss Component movements | 37, 57-58 |
| $\varepsilon_{\text{denom}}$ | re-basing from earned premium to insurance revenue | B126 |

**Expense attribution (`src/prism_pc/expense_adapter.py`).** Ledger postings $\mathbf{g}$ go through a two-stage
step-down into IFRS 17 buckets, $\mathbf{e} = \mathbf{B}(\mathbf{I} - \mathbf{W})^{-1}\mathbf{M}\mathbf{g}$: $\mathbf{M}$
maps accounts to cost centres, $\mathbf{W}$ reallocates support pools (IT, HR, Facilities, Actuarial, Legal) with
spectral radius below 1, and $\mathbf{B}$ separates B65(e) acquisition, B65 maintenance and claims handling, B66
non-attributable overhead and investment expenses.

**Valuation (`src/prism_pc/pc_valuation.py`).** PAA liability for remaining coverage, Chain-Ladder and Mack LIC on
current CHF rates, insurance finance income or expense, Risk Adjustment and the onerous-contract test.

**Profit conservation.** Over the full run-off, cumulative undiscounted underwriting profit is the same on both bases;
the bridge only moves profit between periods and between lines of the income statement:

$$\sum_{t=1}^{T} \left( P_{\text{earned}, t} - L_{\text{LGAAP}, t} - E_{\text{LGAAP}, t} \right) \equiv \sum_{t=1}^{T} \left( ISR_t + IFIE_t - E_{\text{B66}, t} \right)$$

The full derivation is in [Combined Ratio bridge mathematics](docs/02-combined-ratio-bridge-math.md).

## Control gates (`src/prism_pc/controls.py`)

Every close enforces eight assertions before it releases a figure:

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

Each control is specified so that it can be re-performed in
[Appendix B](docs/appendix-b-control-assertions.md).

## AI governance agent (`src/prism_pc/governance_agent.py`)

The agent drafts the CFO Combined Ratio Walk commentary from the audited close and can propose cost-centre
reclassifications. The model never types a figure: it cites fact keys that code fills in, a deterministic gate rejects
anything else, and every proposed reclassification is re-run through the control gates before a human sees it. The
draft lands in `governance/` through a pull request, never directly on `main`.

It runs on your own machine by default, through the [Claude Code](https://code.claude.com) command-line tool and your
Claude sign-in, so it needs no API key or API credits:

```bash
python -m prism_pc.governance_agent            # Claude Code if installed and signed in, else the template draft
python -m prism_pc.governance_agent --verify   # re-check the draft against a fresh close
```

Sign the command-line tool in once (run `claude`, then `/login`), then commit `governance/` on a branch and open a pull
request. `--engine offline` writes the template draft without a model; `--engine api` uses the paid Claude API
(`pip install -e ".[ai]"` and `ANTHROPIC_API_KEY`).

## Workflows (`.github/workflows/`)

| Workflow | Trigger | What it does |
|---|---|---|
| `monthly_close.yml` | every push and pull request | generates the data, runs the dual-ledger close on Python 3.11 and 3.12, runs the tests and uploads the Audit Pack |
| `ai_governance_agent.yml` | by hand, or after a green close on `main` when the paid API is opted in (`PRISM_GOVERNANCE_ENGINE=api`) | drafts the commentary (template or API), gates it and opens a pull request for review |
| `jupyterlite.yml` | push to `main`, pull requests | builds the browser notebook site and publishes it to GitHub Pages |

## Documentation

The documentation is published as a site on GitBook:
**[https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge](https://fx-cart-tanneur.gitbook.io/fx-cart-tanneur-docs/prism-pc-bridge)**.
New here? Start with [Getting started](docs/getting-started.md), which takes you from nothing to an audited close, in the
browser or locally. The same pages are in [`docs/`](docs/). No figure in them is typed by hand: every table is rendered
from a close run by `src/prism_pc/docs_figures.py`, and CI fails if one is stale.

- [Executive summary](docs/01-executive-summary.md): the problem and the approach
- [Combined Ratio bridge mathematics](docs/02-combined-ratio-bridge-math.md): the walk and the profit conservation proof
- [Expense attribution](docs/03-expense-attribution-prism17.md): the step-down and the B65-B66 rules
- [P&C valuation](docs/04-pc-valuation-paa-lic.md): PAA, discounted LIC, IFIE, Risk Adjustment and Loss Component
- [Close acceleration DAG](docs/05-close-acceleration-dag.md): the order of the close and where each control sits
- [Q1-Q4 case study](docs/07-q1-q4-case-study.md): the results of the synthetic FY2026 close
- Appendices: [data schema](docs/appendix-a-data-schema.md), [control assertions](docs/appendix-b-control-assertions.md),
  [references](docs/appendix-c-references.md)

## Roadmap

1. ✅ Repository, synthetic Swiss P&C insurer, input contracts
2. ✅ Step-down expense attribution, PAA and discounted LIC valuation, exact Combined Ratio walk, eight control gates
3. ✅ Audit Pack and CI close pipeline
4. ✅ AI governance agent behind a pull-request review gate
5. ✅ Methodology and control documentation generated from the code, Q1-Q4 case study
6. ✅ Notebook that runs in the browser (JupyterLite), published on GitHub Pages
7. ⬜ Documentation site on GitBook and archived releases with a DOI on Zenodo

## How to cite

Citation details are in [`CITATION.cff`](CITATION.cff); GitHub's "Cite this repository" button gives them in APA and
BibTeX. Each GitHub release will be archived on Zenodo with a DOI.

## Author

Francois-Xavier Cart-Tanneur, Independent Consultant ([@fxcarttanneur](https://github.com/fxcarttanneur)).
Questions and corrections are welcome through the [issue tracker](https://github.com/fxcarttanneur/prism-pc-bridge/issues).

## Licence

MIT
