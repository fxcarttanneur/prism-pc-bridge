# Appendix B. Control assertions CTL-01 to CTL-08

This appendix is the formal specification of the eight automated control gates in `src/prism_pc/controls.py`. It is
written so that a reviewer can (i) understand what each gate asserts and why, (ii) find the code and the tests that
implement it, and (iii) re-perform it independently from the published outputs.

## B.1 Control framework

**Design principle.** Every gate is a *hard* assertion of an accounting identity, evaluated on every close run before any
figure is released. A gate either returns a `ControlResult` (pass) or raises a custom exception that names the control,
the scope and the size of the break. Nothing is logged and skipped (CLAUDE.md §3, "no silent failures"). Two gates also
carry *flags*, which are not failures but items that need human review: CTL-04 flags a cohort for GMM review, and CTL-06
records each Loss Component explicitly.

**Exceptions** (`src/prism_pc/exceptions.py`). All derive from `ControlError`, whose message is prefixed with the control
ID, for example `[CTL-07] COMLIAB 2026Q3: CR walk off by …`.

| Exception | Raised by |
| :-- | :-- |
| `TrialBalanceError` | CTL-01 |
| `AllocationConservationError` | CTL-02, CTL-03 |
| `ValuationTieOutError` | CTL-05, CTL-06 |
| `BridgeTieOutError` | CTL-07, CTL-08 |

**Tolerances** (`src/prism_pc/assumptions.py`). `TOL_CHF = 1e-6` for amounts in CHF and `TOL_RATIO = 1e-6` for ratios and
matrix weights. Inputs carry cents; every identity below is exact in real arithmetic, so a pass means the residual is
floating-point rounding only.

**Execution order.** CTL-01 to CTL-03 run inside `expense_adapter.attribute_quarter` for each ledger quarter, CTL-02
*before* $(\mathbf{I}-\mathbf{W})$ is inverted. CTL-04 to CTL-08 run in `bridge_reconciler.run_close` after the
valuation and the bridge. The first failing gate stops the close.

**Evidence.** Every `ControlResult` (control ID, scope, pass, worst absolute difference, a human-readable detail line and
flags) is written to `outputs/audit_pack.json` and summarised in `outputs/audit_pack.md`, together with the SHA-256 hash
of each input file, the seed and the tolerance. The CI workflow keeps `outputs/` as a build artefact of every run.

## B.2 Control matrix

<!-- BEGIN GENERATED: control-matrix -->
| Control | Stage | Scope of one check | Checks per close | On failure |
| :-- | :-- | :-- | --: | :-- |
| CTL-01 | GL Ingestion | ledger quarter | 8 | `TrialBalanceError` |
| CTL-02 | Step-Down Matrix | ledger quarter | 8 | `AllocationConservationError` |
| CTL-03 | Expense Attribution | ledger quarter | 8 | `AllocationConservationError` |
| CTL-04 | PAA Eligibility | LoB × cohort | 24 | flag (GMM review) |
| CTL-05 | LIC Discounting | LoB + portfolio | 4 | `ValuationTieOutError` |
| CTL-06 | Loss Component | LoB | 3 | `ValuationTieOutError` / flag (LC recorded) |
| CTL-07 | Waterfall Bridge | LoB/portfolio × period | 20 | `BridgeTieOutError` |
| CTL-08 | Multi-Period Invariance | LoB + portfolio | 4 | `BridgeTieOutError` |
<!-- END GENERATED: control-matrix -->

Results of the current close on the committed synthetic data:

<!-- BEGIN GENERATED: control-summary -->
| Control | Stage | Checks passed | Flags |
| :-- | :-- | --: | --: |
| CTL-01 | GL Ingestion | 8/8 | 0 |
| CTL-02 | Step-Down Matrix | 8/8 | 0 |
| CTL-03 | Expense Attribution | 8/8 | 0 |
| CTL-04 | PAA Eligibility | 24/24 | 0 |
| CTL-05 | LIC Discounting | 4/4 | 0 |
| CTL-06 | Loss Component | 3/3 | 2 |
| CTL-07 | Waterfall Bridge | 20/20 | 0 |
| CTL-08 | Multi-Period Invariance | 4/4 | 0 |
| **All** |  | **79/79** | **2** |
<!-- END GENERATED: control-summary -->

<!-- BEGIN GENERATED: control-flags -->
| Control | Scope | FCF of remaining coverage, CHF k | LRC, CHF k | Loss Component, CHF k |
| :-- | :-- | --: | --: | --: |
| CTL-06 | COMLIAB 2026Q3 | 26,491.6 | 26,312.1 | 179.4 |
| CTL-06 | COMLIAB 2026Q4 | 22,847.6 | 21,971.3 | 876.3 |
<!-- END GENERATED: control-flags -->

---

## CTL-01 GL ingestion

| | |
| :-- | :-- |
| **Objective** | No expense is lost or created when GL postings are mapped to cost centres, and the ledger is in balance. |
| **Function** | `controls.ctl01_gl_ingestion(gl_q, mapped_by_center, quarter)`, called from `expense_adapter.attribute_quarter`; the cost-centre validity check sits in `expense_adapter.mapping_matrix` |
| **Scope / frequency** | Each ledger quarter, every close |
| **Failure** | `TrialBalanceError` |

**Assertions.** For ledger quarter $q$, with $\mathcal{E}_q$ the expense postings and $\mathcal{P}_q$ all postings:

1. Every $j \in \mathcal{E}_q$ has a cost centre in `COST_CENTERS` (else raised before any matrix is built).
2. $\left|\mathbf{1}^\top \mathbf{M}\mathbf{g} - \sum_{j \in \mathcal{E}_q} \text{amount}_j\right| \le \text{TOL\_CHF}$:
   the mapped cost-centre totals equal the raw trial balance of the expense accounts.
3. $\left|\sum_{j \in \mathcal{P}_q, D} \text{amount}_j - \sum_{j \in \mathcal{P}_q, C} \text{amount}_j\right| \le \text{TOL\_CHF}$:
   debits equal credits.

**Rationale.** Assertion 2 protects the pivot and normalisation that build $\mathbf{M}$: a posting dropped by an
unmatched key, a duplicated row or a mis-normalised column changes the mapped total. Assertion 3 detects a posting that
was altered or loaded without its counter-entry.

**Re-performance.** From `gl_postings_q1_q4.csv`, per quarter: sum `amount_chf` of `account_class == "expense"`; group the
same rows by `cost_center` and sum; compare. Sum debits and credits of all rows and compare.

**Tests.** `test_ctl01_mapped_buckets_equal_trial_balance`; negative tests `test_ctl01_rejects_unmapped_posting`
(cost centre set to an unknown value) and `test_ctl01_rejects_unbalanced_trial_balance` (one posting moved by one cent).

**Limitations.** The gate checks internal consistency of the extract. Completeness against the source ledger (an
independent control total from the GL system) is outside the repository and should be added when real extracts are used.

---

## CTL-02 Step-down matrix

| | |
| :-- | :-- |
| **Objective** | The step-down is a well-defined, stable, conserving allocation before it is solved. |
| **Function** | `controls.ctl02_step_down_matrix(W, B, quarter)` |
| **Scope / frequency** | Each ledger quarter, every close, before $(\mathbf{I}-\mathbf{W})^{-1}$ is applied |
| **Failure** | `AllocationConservationError` |

**Assertions.**

1. Non-negativity: $W_{ij} \ge -\text{TOL}$ and $B_{kj} \ge -\text{TOL}$.
2. Step-down structure: $|W_{ij}| \le \text{TOL}$ for all $i \le j$ ($\mathbf{W}$ strictly lower-triangular, no reciprocal or
   self allocation).
3. Stability: $\rho(\mathbf{W}) = \max_i |\lambda_i(\mathbf{W})| < 1$, computed from the eigenvalues.
4. Column-sum conservation: $\max_j \left|\sum_i W_{ij} + \sum_k B_{kj} - 1\right| \le \text{TOL\_RATIO}$; every pool sends out
   exactly all of its fully loaded cost.

**Rationale.** Assertion 3 guarantees that $(\mathbf{I}-\mathbf{W})$ is invertible and the Neumann series converges
(CLAUDE.md §2). With assertion 2 it is implied ($\rho = 0$ for a strictly triangular matrix), but it is checked
independently so that the gate stays meaningful if a reciprocal method is ever introduced. Assertion 4 is the
precondition of the conservation proof in chapter 3, §3.2.

**Re-performance.** From `cost_center_drivers.csv`, per quarter: for each sender, divide the `step_down` and
`classification` units by the sender's total units; arrange them into $\mathbf{W}$ (rows and columns in `COST_CENTERS`
order) and $\mathbf{B}$ (rows in `BUCKETS` order); check the four assertions.

**Tests.** `test_ctl02_matrix_is_lower_triangular_and_stable`; negative tests `test_ctl02_rejects_circular_allocation`
(HR allocating back to Facilities), `test_ctl02_rejects_spectral_radius_at_or_above_one` and
`test_ctl02_rejects_leaking_column` (one classification weight reduced by one percentage point).

---

## CTL-03 Expense attribution

| | |
| :-- | :-- |
| **Objective** | The IFRS 17 buckets, and their allocation to lines of business, conserve the GL expense exactly. |
| **Function** | `controls.ctl03_expense_attribution(g, e, by_lob, quarter)` |
| **Scope / frequency** | Each ledger quarter, every close |
| **Failure** | `AllocationConservationError` |

**Assertions.**

1. $\left|\mathbf{1}^\top\mathbf{e} - \mathbf{1}^\top\mathbf{g}\right| \le \text{TOL\_CHF}$: the sum over `B65_ACQ`,
   `B65_MAINT`, `B66_OVERHEAD` and `INVESTMENT` equals the GL expense total.
2. $\max_k \left|\sum_{\ell} e_{k\ell} - e_k\right| \le \text{TOL\_CHF}$: for each bucket $k$, the line-of-business
   allocation adds back to the bucket.

**Rationale.** CTL-02 proves conservation in theory; CTL-03 checks it on the numbers actually produced, after the linear
solve and the line-of-business keys. A failure here with CTL-02 passing points at the solve or the allocation keys.

**Re-performance.** Sum the bucket-by-line table of the quarter (`QuarterAttribution.by_lob`) and compare with the expense
total of the quarter from the GL.

**Tests.** `test_ctl03_buckets_conserve_gl_expense`; negative test `test_ctl03_rejects_leakage` (one franc removed from
the investment bucket).

---

## CTL-04 PAA eligibility

| | |
| :-- | :-- |
| **Objective** | Every group measured under the PAA is eligible for it (IFRS 17.53). |
| **Function** | `controls.ctl04_paa_eligibility(val, threshold)` |
| **Scope / frequency** | Each line of business and cohort, every close |
| **Failure** | Never raises: an ineligible cohort is flagged "GMM review" and its result is marked not passed |

**Assertion.** A cohort is eligible if its coverage period is at most twelve months (IFRS 17.53(b)). Otherwise, the
entity must reasonably expect the PAA measurement not to differ materially from the GMM (IFRS 17.53(a), 54): the gate
computes, over every quarter in which the line has a positive LRC,

$$v = \max_t \frac{\left|FCF^{\text{LRC}}_t - \text{LRC}_t\right|}{\text{LRC}_t}$$

using the fulfilment cash flows of remaining coverage as a GMM proxy, and flags the cohort if $v$ exceeds
`PAA_LRC_VARIABILITY_THRESHOLD`.

**Rationale.** Eligibility under IFRS 17.53(a) is a judgement about expected variability, not an identity, so the gate
surfaces the evidence and routes the decision to the actuarial function instead of stopping the close.

**Re-performance.** From the cohort table (`ValuationResult.cohorts`), check `coverage_months`; for any cohort above
twelve months, recompute $v$ from `fcf_lrc` and `lrc` in the projection.

**Tests.** `test_ctl04_all_annual_cohorts_eligible`; `test_ctl04_flags_long_coverage_cohort_for_gmm_review` (Property
coverage set to eighteen months: Property cohorts are flagged, the gate does not raise).

**Limitations.** In the synthetic book every cohort is annual, so the variability branch is exercised only by the test.
The proxy is computed on the line's projection, not cohort by cohort, and it is a proxy: a cohort that is flagged
requires a GMM measurement outside this repository (the `Prism-CSM` scope).

---

## CTL-05 LIC discounting

| | |
| :-- | :-- |
| **Objective** | The discounted LIC, the IFRS 17 incurred claims and the IFIE together reconcile to nominal ultimate claims, period by period and over the run-off. |
| **Function** | `controls.ctl05_lic_discounting(val)` |
| **Scope / frequency** | Each line of business and the portfolio over `t = 1 … HORIZON`; discount curves of each ledger quarter; every close |
| **Failure** | `ValuationTieOutError` |

**Assertions.** With the notation of chapter 2:

1. Discount factors: for each ledger curve and $n = 0 \dots 120$ quarters, $0 < DF_t(n) \le 1$ and $DF_t(n+1) \le DF_t(n)$.
2. Roll-forward, every $t$: $\left|V^{\text{disc}}_{t-1} + C_t + I_t - Q_t - V^{\text{disc}}_t\right| \le \text{TOL\_CHF}$.
3. Path to nominal ultimate, every $t$:
   $\left|\sum_{s \le t} C_s + \sum_{s \le t} I_s + (V^{\text{nom}}_t - V^{\text{disc}}_t) - \big(\sum_{s \le t} Q_s + V^{\text{nom}}_t\big)\right| \le \text{TOL\_CHF}$.
4. Run-off: $|V^{\text{disc}}_T| + |V^{\text{nom}}_T| \le \text{TOL\_CHF}$, so that $\sum_t C_t + \sum_t I_t = \sum_t Q_t$.
5. Prudence ordering: $V^{\text{disc}}_t \le V^{\text{nom}}_t + \text{TOL\_CHF}$ for every $t$ (non-negative rates).

**Rationale.** Assertion 2 proves that the discounted reserve, incurred claims and IFIE are mutually consistent
(IFRS 17.36, 87); assertion 3 ties the IFRS 17 view to the Local GAAP nominal view at every date, which is the
reconciliation an auditor would otherwise build by hand; assertion 4 proves the discount is fully unwound.

**Re-performance.** From `dual_ledger_projection.csv`, per `lob`: columns `lic_disc`, `C_inc_disc`, `ifie_exp`, `paid`,
`lic_undisc`; compute the three identities with cumulative sums.

**Tests.** `test_ctl05_discounted_lic_plus_ifie_equals_nominal_ultimate`; negative test `test_ctl05_rejects_broken_lic`
(Commercial Liability discounted LIC moved by one franc at the last ledger quarter);
`test_mack_reproduces_taylor_ashe_benchmark` validates the reserving engine that feeds the gate.

---

## CTL-06 Loss Component

| | |
| :-- | :-- |
| **Objective** | Onerous groups are identified and measured correctly, the LRC rolls forward, and every Loss Component is reversed by the end of coverage (IFRS 17.55, 57–58). |
| **Function** | `controls.ctl06_loss_component(val)` |
| **Scope / frequency** | Each line of business over `t = 1 … HORIZON`, every close |
| **Failure** | `ValuationTieOutError` if any identity breaks; a flag for each reported quarter with a Loss Component |

**Assertions.** For each line:

1. Measurement: $\max_t \left|LC_t - \max(0, FCF^{\text{LRC}}_t - \text{LRC}_t)\right| \le \text{TOL\_CHF}$.
2. LRC roll-forward (IFRS 17.55):
   $\left|\text{LRC}_{t-1} + G_t - R_t - (\text{IACF}_t - \text{IACF}_{t-1}) - \text{LRC}_t\right| \le \text{TOL\_CHF}$,
   where $\text{IACF}_t - \text{IACF}_{t-1}$ is IACF paid less IACF amortised.
3. Revenue completeness: $\left|\sum_t R_t - \sum_t G_t\right| \le \text{TOL\_CHF}$ and
   $\left|\sum_t P_t - \sum_t G_t\right| \le \text{TOL\_CHF}$.
4. Reversal: $|LC_T| \le \text{TOL\_CHF}$.

Each reported quarter with $LC_t > \text{TOL\_CHF}$ produces a flag that states the Loss Component, the fulfilment cash
flows and the LRC.

**Rationale.** Recognising a Loss Component is an outcome, not an error, so the gate records it explicitly instead of
halting: it must be visible in the audit pack and explained in the variance commentary. The arithmetic around it is an
identity and is enforced.

**Re-performance.** From `dual_ledger_projection.csv`, per `lob`: columns `fcf_lrc`, `lrc`, `lc`, `gwp`, `isr_rev`,
`p_earned`, `iacf_asset`.

**Tests.** `test_ctl06_commercial_liability_turns_onerous_after_shocks` (no LC in Q1–Q2, LC after the Q3 shock,
larger after the Q4 curve drop, nil at the end, none for Motor and Property); `test_ctl06_records_loss_component_flags`;
negative test `test_ctl06_rejects_misstated_loss_component`.

**Limitations.** The onerous test is performed per line of business, aggregating its cohorts, rather than per group
(IFRS 17.16). Subsequent changes are re-measured each quarter rather than allocated systematically between the Loss
Component and the rest of the LRC (IFRS 17.49–52); see chapter 4, §4.7.

---

## CTL-07 Waterfall bridge

| | |
| :-- | :-- |
| **Objective** | The Combined Ratio walk ties exactly, as a ratio and in CHF. |
| **Function** | `controls.ctl07_waterfall_bridge(bridge)` |
| **Scope / frequency** | Each line of business and the portfolio, each reported quarter and the full year, every close |
| **Failure** | `BridgeTieOutError` |

**Assertions.** For every row of the bridge:

1. Ratio walk: $\left|CR^{\text{LGAAP}} + \Delta_{\text{Exp}} + \Delta_{\text{DAC}} + \Delta_{\text{Disc}} + \Delta_{\text{RA/LC}} + \varepsilon_{\text{denom}} - CR^{\text{IFRS 17}}\right| \le \text{TOL\_RATIO}$.
2. CHF walk: $\left|\texttt{chf\_exp} + \texttt{chf\_dac} + \texttt{chf\_disc} + \texttt{chf\_ra\_lc} - \big(ISE - (L + E^{\text{LGAAP}})\big)\right| \le \text{TOL\_CHF}$.

**Rationale.** Proposition 1 (chapter 2) proves the identity; the gate proves that the implementation computes it. The
CHF check is independent of the denominators, so offsetting numerator and denominator errors cannot pass.

**Re-performance.** From `cr_bridge_q1_q4.csv`: columns `cr_lgaap`, `d_exp`, `d_dac`, `d_disc`, `d_ra_lc`, `eps_denom`,
`cr_ifrs17`, and `chf_exp`, `chf_dac`, `chf_disc`, `chf_ra_lc`, `ise`, `L_lgaap`, `E_lgaap`. To re-perform from first
principles, recompute each driver from `dual_ledger_projection.csv` with the formulas of chapter 2, §2.3.

**Tests.** `test_ctl07_bridge_walks_exactly`; negative test `test_ctl07_rejects_broken_step` (one step moved by one
basis point).

---

## CTL-08 Multi-period invariance

| | |
| :-- | :-- |
| **Objective** | Over the full run-off, cumulative profit is identical under both ledgers: the bridge only moves profit between periods and presentation lines. |
| **Function** | `controls.ctl08_profit_conservation(val)`; also `tests/test_bridge_conservation.py` |
| **Scope / frequency** | Each line of business and the portfolio over `t = 1 … HORIZON`, every close and every CI run |
| **Failure** | `BridgeTieOutError` in the close; failing tests in CI |

**Assertions.**

1. $\left|\sum_{t=1}^{T} (P_t - L_t - E^{\text{LGAAP}}_t) - \sum_{t=1}^{T} (ISR_t + IFIE_t - E^{66}_t)\right| \le \text{TOL\_CHF}$.
2. Every balance is nil at the horizon: $|V^{\text{disc}}_T| + |V^{\text{nom}}_T| + |RA_T| + |LC_T| + |\text{LRC}_T| + |\text{DAC}_T| + |\text{IACF}_T| \le \text{TOL\_CHF}$.

**Rationale.** Proposition 2 (chapter 2) shows the identity holds for *any* discount curve, Risk Adjustment, revenue
pattern or expense run-rate, provided every balance runs off. A breach therefore always means a broken accounting
identity, never a modelling choice. Assertion 2 rules out a trivial pass in which a balance is left open and offsets.

**Re-performance.** From `dual_ledger_projection.csv`: sum `uw_result_lgaap` and `ifrs_result_ex_b66` per `lob` over all
rows; check the closing balances of the last row.

**Tests.** `test_cumulative_profit_is_basis_invariant`, `test_every_timing_difference_unwinds` (each driver sums to its
expected total), `test_reporting_year_differs_but_run_off_converges` (the identity is not trivial within a year),
`test_conservation_survives_curve_shocks` (re-valuation under parallel curve shifts), and negative test
`test_ctl08_rejects_non_invariant_profit`.

---

## B.3 Change control

Any change to `expense_adapter.py`, `pc_valuation.py`, `bridge_reconciler.py`, `controls.py` or `assumptions.py` goes
through a pull request on a feature branch. The CI workflow re-runs the generator, the close with all eight gates and the
full test suite (including the negative tests above) on Python 3.11 and 3.12, and `main` cannot be updated unless it
passes. Generated documentation figures are re-checked in the same run, so a change that moves a published figure must
also update the documentation in the same pull request.
