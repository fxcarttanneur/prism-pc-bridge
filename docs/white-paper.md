# Prism-PC-Bridge: An Exact, Audited Combined Ratio Walk from Swiss Local GAAP to IFRS 17 for P&C Insurers

Dec 18, 2026 · Francois-Xavier Cart-Tanneur, Independent Consultant · White paper

## Abstract

A Swiss Property & Casualty insurer that reports on both the statutory basis (Local GAAP) and IFRS 17 publishes two
Combined Ratios for the same contracts, claims and costs. Management steers on the first; the group and investors read
the second. The difference between them is well understood driver by driver, but in practice it is rebuilt after both
ledgers have closed, from separate spreadsheets, and usually with a residual that nobody can fully explain.

This paper presents Prism-PC-Bridge, an open-source Python pipeline that computes both ledgers from the same inputs in a
single deterministic run. The difference between the two Combined Ratios splits exactly into four drivers (the
IFRS 17.B65/B66 expense boundary, acquisition timing, claims discounting, and the Risk Adjustment and Loss Component) and
one denominator term for revenue alignment. The split has no residual and does not depend on the order of the drivers.
A second result proves that, over the full run-off, cumulative profit is identical on both bases, so every difference
between the two ledgers is one of timing or presentation. Eight control gates check these identities and the inputs at
every close.

On a synthetic Swiss P&C insurer with three lines of business and a FY2026 close that includes a Q3 cost shock and a
Q4 fall in rates, every control gate passed, the walk closed exactly for every line and quarter, and the two ledgers
agreed over the full run-off. The method shares its expense attribution with the life-insurance companion study
Prism-17. No comparison with a manual close is reported; the shorter close calendar is a design goal, not a measured
result.

**Keywords:** IFRS 17, Premium Allocation Approach, Combined Ratio, P&C insurance, Local GAAP, expense attribution,
claims discounting, Loss Component, financial close automation

**JEL:** G22, M41, M42, C63

## 1. Introduction

The Combined Ratio is the headline measure of underwriting performance in non-life insurance. Under Swiss statutory
accounting it is claims incurred plus all underwriting, claims and administrative expenses, over earned premium. Under
IFRS 17 the natural analogue is insurance service expenses over insurance revenue. Both ratios exist side by side in
every insurer that reports on two bases, and both are read closely: a change of a few basis points is commented on in
board packs and investor calls.

The two ratios differ for five reasons, each set out in the standard (chapter
[1](01-executive-summary.md)): the expense boundary of IFRS 17.B65 and B66,
the timing of acquisition cash flows, the discounting of the Liability for Incurred Claims, the explicit Risk Adjustment
and Loss Component, and the revenue pattern of the PAA. In a typical close these effects are computed by different
teams, and the walk from one ratio to the other is rebuilt by hand once both ledgers are final. Three problems follow:

1. **The walk arrives late.** It can only start when everything else is finished, which adds days to the close.
2. **The walk does not add up.** Sequential attributions depend on the order of the steps, and the two ledgers come from
   different systems. The gap is usually closed with an "other" line.
3. **The walk is hard to evidence.** An auditor cannot easily tell a timing difference from an error, because nothing
   shows that the two ledgers agree in total over the life of the business.

The contribution of this paper is a reference design, released as open-source code, that addresses all three. Both
ledgers are computed in one run from one set of inputs. The walk is an algebraic identity, proved once and checked at
every close. A conservation theorem gives auditors a test that separates timing from error. Section 2 sets out the
accounting problem, section 3 the mathematics, section 4 the controls, section 5 the close and its governance, section 6
the empirical case study, and section 7 the limits.

### 1.1 Related literature

Claims reserving rests on the Chain-Ladder method and its distribution-free standard error (Mack, 1993, 1999), the
Bornhuetter-Ferguson method (Bornhuetter and Ferguson, 1972) and the stochastic reserving literature surveyed by England
and Verrall (2002) and Wüthrich and Merz (2008). Support-department cost allocation by the direct, step-down and
reciprocal methods is standard management accounting (Horngren, Datar and Rajan; Kaplan and Atkinson, 1998). The
accounting requirements are those of IFRS 17 as amended in June 2020 and, for the statutory side, the Swiss Code of
Obligations and the FINMA guidance on technical provisions. The full list is in
[Appendix C](appendix-c-references.md).

What the literature does not offer is an exact, auditable reconciliation between a statutory and an IFRS 17 Combined
Ratio for a P&C book. This paper fills that gap with a proof and an implementation.

## 2. Accounting setting

The repository models the Swiss statutory basis as nominal claims reserves, pro rata temporis unearned premium and
broker commissions deferred as statutory DAC. All other acquisition costs and every overhead are charged to the
Combined Ratio when incurred.

On the IFRS 17 side, all groups are measured under the Premium Allocation Approach (IFRS 17.53–59):

* **Revenue** follows the expected pattern of release of risk when that differs significantly from the passage of time
  (IFRS 17.B126). Property, whose risk is seasonal, uses this pattern; the other lines earn pro rata.
* **Acquisition cash flows** are deferred and amortised with revenue (IFRS 17.28A, B125), except for Property, which
  expenses them when incurred (IFRS 17.59(a)).
* **The Liability for Incurred Claims** is discounted on current rates (IFRS 17.36). The unwind and the effect of rate
  changes go to insurance finance income or expense (IFRS 17.87), outside the insurance service result.
* **The Risk Adjustment** is explicit (IFRS 17.37) and its change is presented wholly in the insurance service result
  (IFRS 17.81).
* **A Loss Component** is recognised when a group becomes onerous (IFRS 17.57–58) and reversed as its coverage runs off.
* **Only directly attributable costs** enter the fulfilment cash flows (IFRS 17.B65). Non-attributable overhead is
  presented outside the insurance service result (IFRS 17.B66(d)).

Chapter [4](04-pc-valuation-paa-lic.md) sets out each measurement in detail, and the
[conventions](README.md) page fixes the notation.

## 3. Mathematical formulation

### 3.1 Expense attribution

General-ledger expense is mapped to IFRS 17 buckets with one linear map,

$$\mathbf{e} = \mathbf{B}\,(\mathbf{I} - \mathbf{W})^{-1}\,\mathbf{M}\,\mathbf{g},$$

where $$\mathbf{g}$$ is expense by natural account, $$\mathbf{M}$$ books accounts on cost centres, $$\mathbf{W}$$ is the
strictly lower-triangular step-down of support pools onto operational pools, and $$\mathbf{B}$$ classifies each
operational pool into the B65 acquisition, B65 maintenance, B66 overhead and investment buckets. Because $$\mathbf{W}$$ is
nilpotent, the inverse exists and is a finite Neumann series; because every column of $$\mathbf{M}$$, $$\mathbf{W}$$ and
$$\mathbf{B}$$ sums to one on the relevant pools, the map conserves cost exactly. Chapter
[3](03-expense-attribution-prism17.md) gives the proofs. The same method is applied to a life insurer in Prism-17.

### 3.2 The exact walk

With $$P_t$$ earned premium, $$R_t$$ insurance revenue and $$ISE_t$$ insurance service expenses (notation in chapter
[2](02-combined-ratio-bridge-math.md)), the two ratios are

$$CR^{\text{LGAAP}}_t = \frac{L_t + M_t + D_t}{P_t}, \qquad CR^{\text{IFRS 17}}_t = \frac{ISE_t}{R_t}.$$

**Proposition 1 (exact walk).** For every line, period and the portfolio,

$$CR^{\text{IFRS 17}}_t - CR^{\text{LGAAP}}_t = \Delta_{\text{Exp}} + \Delta_{\text{DAC}} + \Delta_{\text{Disc}} + \Delta_{\text{RA/LC}} + \varepsilon_{\text{denom}},$$

where each driver is a currency difference over the same denominator $$P_t$$, and
$$\varepsilon_{\text{denom}} = ISE_t/R_t - ISE_t/P_t$$ collects the whole revenue effect. The proof adds and subtracts
$$ISE_t/P_t$$ and regroups the numerator term by term. The identity has no residual, and the order of the drivers does not
matter. The expense driver equals minus the B66 overhead ratio, so it is never positive.

### 3.3 Conservation of profit

**Proposition 2 (multi-period invariance).** Let $$U^{\text{LGAAP}}_t$$ be the statutory underwriting result and
$$U^{\text{IFRS}}_t$$ the insurance service result plus insurance finance income less B66 overhead. If every balance is nil
at the start and at the run-off horizon $$T$$, then

$$\sum_{t=1}^{T} U^{\text{LGAAP}}_t = \sum_{t=1}^{T} U^{\text{IFRS}}_t.$$

Each component of the difference telescopes: revenue weights and pro rata weights both sum to one, the discounted and
nominal reserves both run off to nil, acquisition costs are fully expensed on both bases, and the Risk Adjustment and
Loss Component are released in full. The result does not depend on the discount curve, the reserving parameters or the
revenue pattern. A valuation choice can move profit between periods; it cannot change the total. A failure therefore
points to a broken accounting identity rather than to a modelling choice. Chapter
[2](02-combined-ratio-bridge-math.md) gives the full proof.

## 4. Controls

Eight control gates run at every close, in the order of the pipeline. They cover the integrity of the general ledger,
the step-down matrix and the conservation of expense (CTL-01 to CTL-03), the PAA eligibility of each cohort (CTL-04), the
tie-out of the discounted LIC to nominal ultimate claims (CTL-05), the onerous test (CTL-06), the exact walk in ratios
and in currency (CTL-07, Proposition 1) and conservation of profit over the full run-off (CTL-08, Proposition 2).

A failed gate stops the close with a named exception; a flag records a judgement for the audit pack without stopping it.
CTL-07 checks the walk in currency as well as in ratios, because a check on ratios alone could pass with offsetting
errors in numerator and denominator. Appendix [B](appendix-b-control-assertions.md) specifies each gate in enough
detail for an auditor to re-perform it.

Three further properties support reliance. The synthetic data come from one seed. The audit pack records a SHA-256 hash
of every input, every control result and the full walk. A rerun from the same inputs produces byte-identical outputs.

## 5. The close and its governance

The close is a directed acyclic graph: input loading, then expense attribution, claims development and discount curves
in parallel, then the dual-ledger valuation, then the walk and the conservation check (chapter
[5](05-close-acceleration-dag.md)). Because the walk is computed inside the close rather than after it, it is ready when
the ledgers are. The pipeline runs in seconds on the synthetic book; the remaining days of a real close go to judgement
and review.

Judgement stays with people. The actuarial and finance functions own the reserving assumptions, the Risk Adjustment
confidence level, the classification of the operational pools, the allocation drivers and the PAA eligibility of any new
product. A change to any of them is a reviewed pull request on an input file, and continuous integration re-runs every
gate on the proposal.

An optional AI agent drafts the CFO's commentary on the walk from the audited close and may suggest cost-centre
reclassifications. It never types a figure: it refers to figures by name, code fills in the audited values, and a check
rejects any draft that does otherwise. Suggested reclassifications run through the control gates before anyone sees
them, and the draft reaches the repository only through a pull request that a person reviews.

## 6. Empirical case study

### 6.1 Design

The synthetic insurer writes three lines of business. Motor Liability has a medium tail and defers acquisition cash
flows. Property has a short tail, seasonal risk, and expenses its acquisition cash flows. Commercial Liability has a long
tail and receives two shocks: a cost-centre shock in Q3 that raises its claims handling and administration run-rates,
and a fall in the yield curve in Q4. The book includes a 2025 back-book, the reported 2026 year and its projected
run-off. All figures below are generated from the code and the committed inputs; the case study is described in full in
chapter [7](07-q1-q4-case-study.md).

### 6.2 The full-year walk

<!-- BEGIN GENERATED: fy-walk-by-lob -->
| FY2026 | Motor Liability | Property | Commercial Liability | Portfolio |
| :-- | --: | --: | --: | --: |
| CR Local GAAP | 92.58 % | 88.56 % | 103.29 % | 93.28 % |
| Δ Exp (B65/B66 boundary), bp | -189.2 | -186.1 | -188.6 | -187.9 |
| Δ DAC (acquisition timing), bp | -24.0 | +10.0 | -28.8 | -12.7 |
| Δ Disc (LIC discounting), bp | -81.0 | -17.7 | -204.2 | -82.9 |
| Δ RA/LC (margin & onerousness), bp | +31.8 | +32.7 | +232.7 | +72.3 |
| ε denom (revenue alignment), bp | +0.0 | +1.0 | +0.0 | +0.4 |
| CR IFRS 17 | 89.95 % | 86.96 % | 101.40 % | 91.17 % |
| Spread ΔCR, bp | -262.4 | -160.1 | -188.8 | -210.9 |
<!-- END GENERATED: fy-walk-by-lob -->

The expense boundary is the largest and steadiest driver, about the same in every line because overhead is allocated on
premium. Discounting grows with the length of the tail. The Risk Adjustment and Loss Component driver is where the
shocks show: Commercial Liability becomes onerous. The denominator term matters only for Property and nearly nets out
over the year.

### 6.3 The onerous group

<!-- BEGIN GENERATED: lc-path -->
| Period | LRC | FCF of remaining coverage | Headroom (LRC − FCF) | Loss Component | ΔLC in ISE |
| :-- | --: | --: | --: | --: | --: |
| 2026Q1 | 38,731.0 | 36,856.6 | 1,874.4 | 0.0 | 0.0 |
| 2026Q2 | 34,602.5 | 33,046.3 | 1,556.1 | 0.0 | 0.0 |
| 2026Q3 | 26,312.1 | 26,491.6 | -179.4 | 179.4 | 179.4 |
| 2026Q4 | 21,971.3 | 22,847.6 | -876.3 | 876.3 | 696.8 |
| RO09 | 10,967.2 | 11,429.6 | -462.4 | 462.4 | -413.9 |
| RO10 | 3,990.9 | 4,158.6 | -167.6 | 167.6 | -294.8 |
| RO11 | 0.0 | 0.0 | 0.0 | 0.0 | -167.6 |

CHF thousands.
<!-- END GENERATED: lc-path -->

The Q3 cost shock pushes the fulfilment cash flows of the remaining coverage above the LRC and a Loss Component is
recognised. The Q4 fall in rates raises the present value of those cash flows while the undiscounted LRC stays put, so
the Loss Component grows. It reverses as coverage runs off and is nil once the last cohort's coverage ends. This is the
case in which the PAA presumption of IFRS 17.18, that groups are not onerous, is challenged.

### 6.4 Controls and conservation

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

<!-- BEGIN GENERATED: conservation -->
| CHF m | FY2026 Local GAAP | FY2026 IFRS 17 (ISR + IFIE − B66) | Full run-off (51 quarters) Local GAAP | Full run-off IFRS 17 |
| :-- | --: | --: | --: | --: |
| Motor Liability | 16.23 | 16.09 | 15.77 | 15.77 |
| Property | 20.46 | 19.61 | 36.53 | 36.53 |
| Commercial Liability | -3.27 | -5.11 | -15.35 | -15.35 |
| Portfolio | 33.42 | 30.59 | 36.96 | 36.96 |
<!-- END GENERATED: conservation -->

Every gate passed. The two CTL-06 flags are not failures; they record the Commercial Liability Loss Component for the
audit pack. Within FY2026 the two ledgers report different results, and the difference is exactly the timing
differences still on the balance sheet at year end. Over the full run-off they agree for every line and for the
portfolio, as Proposition 2 requires.

## 7. Limitations

* **Synthetic data.** All figures come from a generated insurer. They show how the method and the controls behave and
  are not market benchmarks.
* **No measured close time.** The pipeline runs in seconds, but this paper does not measure a manual close or compare
  against one. The target calendar in chapter [5](05-close-acceleration-dag.md) is a design goal. A fair comparison
  would time the same close, on the same book, by the same team, before and after adoption.
* **PAA only.** The General Measurement Model (CSM, coverage units, unlocking) is out of scope. CTL-04 flags any cohort
  that would need it.
* **Gross of reinsurance.** Reinsurance contracts held are not modelled.
* **Simple aggregation.** Groups are the line of business by annual cohort, and the onerous test runs at line level.
* **Statutory basis as modelled.** The Local GAAP side follows the Swiss rules as summarised in
  [Appendix C](appendix-c-references.md). An insurer's own statutory policies may differ and would change the inputs, not
  the identities.

## 8. Conclusion

Reconciling a statutory and an IFRS 17 Combined Ratio does not have to be an after-the-fact exercise with an
unexplained residual. If both ledgers are computed from the same inputs in one run, the walk between them is an
identity: four drivers and one denominator term, with nothing left over. A conservation theorem then gives auditors a
sharp test, since any difference that does not run off to nil over the life of the book is an error, not a timing
effect. Prism-PC-Bridge implements both results with eight control gates, a reproducible audit pack and documentation
generated from the code. Together with Prism-17 for life business, it forms the Prism series of companion case studies
that apply the same expense attribution method.

## Code and data availability

The code, the synthetic data generator and these pages are at
[github.com/fxcarttanneur/prism-pc-bridge](https://github.com/fxcarttanneur/prism-pc-bridge) under the MIT licence.
Releases are archived on Zenodo under [DOI 10.5281/zenodo.25380818](https://doi.org/10.5281/zenodo.25380818). The
notebook runs in the browser on
[JupyterLite](https://fxcarttanneur.github.io/prism-pc-bridge/lab/index.html?path=01_pc_combined_ratio_walk.ipynb).
Every figure in this paper can be reproduced with the commands in
[Getting started](getting-started.md).

## References

* Bornhuetter, R. L. and Ferguson, R. E. (1972), "The Actuary and IBNR", *Proceedings of the Casualty Actuarial
  Society*, 59, 181–195.
* England, P. D. and Verrall, R. J. (2002), "Stochastic Claims Reserving in General Insurance", *British Actuarial
  Journal*, 8(3), 443–518.
* Horngren, C. T., Datar, S. M. and Rajan, M. V., *Cost Accounting: A Managerial Emphasis*, Pearson.
* IASB (2017), *IFRS 17 Insurance Contracts*, as amended in June 2020.
* Kaplan, R. S. and Atkinson, A. A. (1998), *Advanced Management Accounting*, 3rd ed., Prentice Hall.
* Mack, T. (1993), "Distribution-free Calculation of the Standard Error of Chain Ladder Reserve Estimates", *ASTIN
  Bulletin*, 23(2), 213–225.
* Mack, T. (1999), "The Standard Error of Chain Ladder Reserve Estimates: Recursive Calculation and Inclusion of a Tail
  Factor", *ASTIN Bulletin*, 29(2), 361–366.
* Wüthrich, M. V. and Merz, M. (2008), *Stochastic Claims Reserving Methods in Insurance*, Wiley.
* Swiss Code of Obligations (CO, SR 220), art. 957 ff.; FINMA, *Technical provisions*, supervisory guidance for
  insurers.
