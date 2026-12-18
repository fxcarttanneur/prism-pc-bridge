# Prism-PC-Bridge: Deterministic Dual-Ledger Close & Combined Ratio Reconciliation (Local GAAP ↔ IFRS 17)

[![CI Close Pipeline](https://github.com)](https://github.com)
[![Python 3.11+](https://shields.io)](https://python.org)
[![JupyterLite](https://shields.io)](https://readthedocs.io)
[![GitBook Docs](https://shields.io)](https://gitbook.com)
[![License: MIT](https://shields.io)](LICENSE)

An open-source, deterministic Python pipeline—paired with a human-in-the-loop AI governance agent—that accelerates the Property & Casualty (P&C) financial close by reconciling **Local GAAP (Swiss statutory accounts) Combined Ratios** with **IFRS 17 Insurance Service Results** in a single computational pass.

> **Architectural Scope Note:** While [`Prism-CSM`](https://github.com) models long-duration Life portfolios under the IFRS 17 General Measurement Model (GMM), **`prism-pc-bridge`** is purpose-built for **P&C portfolios** under the **Premium Allocation Approach (PAA, IFRS 17.53–59)** and discounted **Liability for Incurred Claims (LIC)**. It integrates directly with [`Prism-17`](https://github.com) for General Ledger (GL) expense attribution (IFRS 17 B65–B66).

---

## 1. The Problem: Dual-Reporting Close Latency

P&C insurers operating under dual reporting regimes (such as Swiss Statutory CO / FINMA alongside IFRS 17) typically face a 3–5 day post-close bottleneck:
1. Management, underwriting, and boards steer the business on the traditional **Local GAAP Combined Ratio ($CR_{\text{LGAAP}}$)**.
2. Finance and Actuarial teams run disconnected spreadsheets sequentially, forcing a manual forensic "Combined Ratio Walk" at quarter-end to explain variances caused by expense boundaries, acquisition cost timing, claims discounting, and Risk Adjustment / Loss Component movements.

**`prism-pc-bridge` turns reconciliation from a post-close manual exercise into an automated by-product of calculation—compressing a 12-day manual close cycle into a 3-day automated workflow.**

---

## 2. Mathematical Specification

### 2.1 Dual-Ledger Combined Ratio Definitions
For cohort $i$ in reporting period $t$, the **Local GAAP Combined Ratio** is defined on an undiscounted nominal basis:

$$CR_{\text{LGAAP}, t} = \frac{L_{\text{LGAAP}, t} + E_{\text{LGAAP}, t}}{P_{\text{earned}, t}}$$

where $L_{\text{LGAAP}, t}$ represents undiscounted incurred claims (paid claims plus change in nominal case and IBNR reserves), $E_{\text{LGAAP}, t}$ represents incurred underwriting, claims, and administrative expenses (net of statutory DAC), and $P_{\text{earned}, t}$ is earned premium.

Under **IFRS 17 (PAA)**, the **IFRS 17 Combined Ratio** (Insurance Service Expenses over Insurance Revenue) is:

$$CR_{\text{IFRS 17}, t} = \frac{ISE_t}{ISR_{\text{rev}, t}} = \frac{C_{\text{inc}, t}^{\text{disc}} + E_{\text{B65}, t}^{\text{maint}} + E_{\text{B65}, t}^{\text{acq}} + \Delta RA_t + \Delta LC_t}{P_{\text{earned}, t} + \Delta_{\text{rev}, t}}$$

### 2.2 Exact Additive Bridge Identity
The pipeline decomposes the spread $\Delta CR_t = CR_{\text{IFRS 17}, t} - CR_{\text{LGAAP}, t}$ into four orthogonal basis-point drivers plus denominator alignment:

$$\Delta CR_t = \underbrace{\frac{E_{\text{B65}, t}^{\text{maint}} - E_{\text{LGAAP}, t}^{\text{maint}}}{P_{\text{earned}, t}}}_{\Delta_{\text{Exp}} \text{ (B65/B66 Boundary)}} + \underbrace{\frac{E_{\text{B65}, t}^{\text{acq}} - E_{\text{LGAAP}, t}^{\text{DAC}}}{P_{\text{earned}, t}}}_{\Delta_{\text{DAC}} \text{ (Acquisition Timing)}} + \underbrace{\frac{C_{\text{inc}, t}^{\text{disc}} - L_{\text{LGAAP}, t}}{P_{\text{earned}, t}}}_{\Delta_{\text{Disc}} \text{ (LIC Discounting)}} + \underbrace{\frac{\Delta RA_t + \Delta LC_t}{P_{\text{earned}, t}}}_{\Delta_{\text{RA/LC}} \text{ (Margin \& Onerousness)}} + \varepsilon_{\text{denom}}$$

### 2.3 Two-Stage Step-Down Expense Matrix (`Prism-17` Adapter)
Raw General Ledger postings $\mathbf{g} \in \mathbb{R}^m$ are mapped deterministically into IFRS 17 functional expense buckets $\mathbf{e}_{\text{IFRS 17}} \in \mathbb{R}^4$:

$$\mathbf{e}_{\text{IFRS 17}} = \mathbf{B} \cdot \left( \mathbf{I} - \mathbf{W} \right)^{-1} \mathbf{M} \mathbf{g}$$

* $\mathbf{M}$: Account-to-cost-center mapping matrix enforcing hard accounting guardrails.
* $\mathbf{W}$: Lower-triangular step-down driver matrix reallocating support pools (IT, HR, Facilities, Actuarial, Legal) across operational pools with spectral radius $\rho(\mathbf{W}) < 1$.
* $\mathbf{B}$: Classification matrix separating $\text{B65(e)}$ Acquisition, $\text{B65}$ Maintenance/Claims, $\text{B66}$ Non-Attributable Overhead, and Investment Expenses.

### 2.4 Multi-Period Profit Conservation Invariance
Over a complete run-off horizon $T$, cumulative undiscounted underwriting profit is strictly invariant across accounting regimes:

$$\sum_{t=1}^{T} \left( P_{\text{earned}, t} - L_{\text{LGAAP}, t} - E_{\text{LGAAP}, t} \right) \equiv \sum_{t=1}^{T} \left( ISR_t + IFIE_t - E_{\text{B66}, t} \right)$$

---

## 3. Repository Structure

```text
prism-pc-bridge/
├── .github/workflows/
│   ├── monthly_close.yml                # CI/CD pipeline running Q1–Q4 dual-ledger close + pytest gates
│   └── ai_governance_agent.yml          # PR-gated LLM agent drafting CFO Combined Ratio Walk commentary
├── data/synthetic/
│   ├── gl_postings_q1_q4.csv            # CHF 500M GWP Swiss P&C General Ledger entries (Q1–Q4)
│   ├── cost_center_drivers.csv          # Two-stage step-down drivers (IT, Actuarial, Claims, HR, Facilities)
│   ├── claims_triangles.csv             # Paid & incurred triangles (Motor, Property, Commercial Liability)
│   └── snb_yield_curves.csv             # CHF risk-free spot curves + illiquidity adjustment (Q1–Q4)
├── docs/                                # GitBook-synced technical white paper (24+ pages equivalent)
│   ├── SUMMARY.md                       # GitBook navigation table of contents
│   ├── 01-executive-summary.md          # Dual-ledger close bottleneck & executive overview
│   ├── 02-combined-ratio-bridge-math.md # Exact algebraic bridge & profit conservation proof
│   ├── 03-expense-attribution-prism17.md# Matrix step-down & IFRS 17 B65–B66 rules
│   ├── 04-pc-valuation-paa-lic.md       # PAA LRC, discounted LIC, IFIE & Loss Component triggers
│   ├── 05-close-acceleration-dag.md     # Compressing a 12-day manual close into 3 days
│   ├── 06-ai-governance-controls.md     # PR-gated LLM commentary & FINMA Circular 2023/1 alignment
│   ├── 07-q1-q4-case-study.md           # CHF 500M Swiss P&C empirical simulation & benchmarks
│   ├── appendix-a-data-schema.md        # Unified GL & triangle data contract
│   ├── appendix-b-control-assertions.md # Formal specification of CTL-01 through CTL-08
│   └── appendix-c-references.md         # Complete academic & regulatory bibliography
├── src/prism_pc/
│   ├── __init__.py
│   ├── data_generator.py                # Deterministic generator for the CHF 500M synthetic P&C insurer
│   ├── expense_adapter.py               # Prism-17 integration: matrix step-down e = B(I - W)^(-1)Mg
│   ├── pc_valuation.py                  # PAA LRC, Chain-Ladder/Mack LIC discounting, IFIE, RA & Loss Component
│   ├── bridge_reconciler.py             # Computes exact waterfall walk: CR_LGAAP -> CR_IFRS17
│   ├── controls.py                      # Automated penny-exact tie-outs & spectral stability assertions
│   ├── audit_pack.py                    # Generates reproducible Markdown/JSON close Audit Pack
│   ├── docs_figures.py                  # Renders every figure in docs/ from a close run (--check in CI)
│   └── governance_agent.py              # Fact-pack-grounded CFO commentary draft + gated reclassification what-ifs
├── notebooks/
│   └── 01_pc_combined_ratio_walk.ipynb  # Zero-install JupyterLite interactive walkthrough
├── tests/
│   ├── test_controls.py                 # Unit tests for CTL-01 through CTL-08
│   ├── test_bridge_conservation.py      # Verifies exact multi-period profit conservation
│   ├── test_governance_agent.py         # AI governance gate: no typed figures, proposals re-run through CTL-01..03
│   └── test_docs.py                     # docs/ figures current with the code; no typed figures in prose
├── pyproject.toml
└── README.md
```

---

## 4. Synthetic Case Study Specification (Q1–Q4 Swiss P&C)

The pipeline simulates a **CHF 500M Gross Written Premium (GWP)** Swiss/European P&C insurer across three lines of business over four quarters (Q1–Q4):
* **Motor Liability (CHF 220M GWP):** Medium-tail liability exposure sensitive to CHF yield-curve movements.
* **Property (CHF 180M GWP):** Short-tail high-frequency exposure contrasting PAA immediate acquisition expensing (`IFRS 17.59(a)`) against LGAAP DAC.
* **Commercial Liability (CHF 100M GWP):** Long-tail casualty line subjected to a **Q3 IT/Claims cost-center inflation shock** and a **Q4 yield-curve drop** to demonstrate onerous contract **Loss Component** recognition and reversal.

---

## 5. Automated Control Gates (`src/prism_pc/controls.py`)

Every close execution enforces eight hard programmatic assertions before releasing figures:

| Control ID | Pipeline Stage | Verification Rule | Failure Behavior |
| :--- | :--- | :--- | :--- |
| **CTL-01** | GL Ingestion | Sum of mapped expense buckets equals raw trial balance (`tol = 1e-6`) | Raises `TrialBalanceError` |
| **CTL-02** | Step-Down Matrix | Spectral radius $\rho(\mathbf{W}) < 1$ and column weights sum to $1.0$ | Raises `AllocationConservationError` |
| **CTL-03** | Expense Attribution | $\sum \mathbf{e}_{\text{IFRS 17}} \equiv \sum \mathbf{g}$ across B65, B66, and Investment buckets | Raises `AllocationConservationError` |
| **CTL-04** | PAA Eligibility | Coverage period $\leq 12$ months or LRC variability within threshold | Flags cohort for GMM review |
| **CTL-05** | LIC Discounting | Discounted LIC + IFIE accretion reconciles to nominal ultimate claims | Raises `ValuationTieOutError` |
| CTL-06 | Loss Component | Onerous test triggers when fulfillment cash flows exceed LRC | Records explicit Loss Component |
| CTL-07 | Waterfall Bridge | $CR_{\text{LGAAP}} + \sum \Delta \text{Bridge Steps} \equiv CR_{\text{IFRS 17}}$ (tol = 1e-6) | Raises BridgeTieOutError |
| CTL-08 | Multi-Period Invariance | Cumulative undiscounted profit over full run-off is basis-invariant | Fails CI test suite |

---

## 6. AI Governance Agent (local, no API credits)

The agent drafts CFO Combined Ratio Walk commentary from the audited close. The model never types a figure: it cites fact keys that code fills in, and a deterministic gate rejects anything else. By default it runs on your own machine through the [Claude Code](https://code.claude.com) CLI with your Claude sign-in, so no API key or API credits are needed.

```bash
pip install -e ".[dev]"
python -m prism_pc.data_generator
python -m prism_pc.governance_agent            # Claude Code if installed and signed in, else the template draft
python -m prism_pc.governance_agent --verify   # re-check the draft against a fresh close
```

Then commit `governance/` on a branch and open a pull request. On Windows, run the same commands in PowerShell from the repository folder. `--engine claude-code` insists on Claude Code, `--engine offline` writes the template draft without a model, and `--engine api` uses the paid Claude API (`pip install -e ".[ai]"` and `ANTHROPIC_API_KEY`). The GitHub workflow `ai_governance_agent.yml` only calls the paid API when you opt in.
