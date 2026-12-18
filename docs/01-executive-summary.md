# 1. Executive summary

## 1.1 The problem: two ledgers, one business

A Swiss P&C insurer that reports under both the Swiss statutory rules and IFRS 17 usually steers the business on the
Local GAAP Combined Ratio, while its group or investors read the IFRS 17 insurance service result. Both numbers cover the
same contracts, claims and costs, but they differ every quarter. Each reason is well understood on its own:

1. **Expense boundary.** Local GAAP charges every underwriting, claims and administrative expense to the Combined Ratio.
   IFRS 17 keeps only directly attributable cash flows inside the contract boundary (IFRS 17.B65) and presents
   non-attributable overhead outside the insurance service result (IFRS 17.B66(d)).
2. **Acquisition timing.** Local GAAP defers broker commissions as statutory DAC and expenses every other acquisition
   cost. Under the PAA, insurance acquisition cash flows (IACF) are either deferred and amortised with the pattern of
   insurance revenue (IFRS 17.28A, B125) or expensed when incurred (IFRS 17.59(a)).
3. **Discounting.** Local GAAP holds nominal claims reserves. IFRS 17 discounts the Liability for Incurred Claims (LIC)
   on current rates (IFRS 17.36) and presents the unwind and the effect of rate changes as insurance finance income or
   expense (IFIE, IFRS 17.87), outside the insurance service result.
4. **Margins.** IFRS 17 adds an explicit Risk Adjustment for non-financial risk (IFRS 17.37) and, when a group becomes
   onerous, a Loss Component (IFRS 17.57–58). Neither exists in Local GAAP.
5. **Revenue pattern.** Local GAAP earns premium pro rata temporis. IFRS 17 allocates PAA revenue on the expected pattern
   of release of risk when that differs significantly from the passage of time (IFRS 17.B126), which moves the
   denominator of the ratio.

In a typical close, different teams compute these effects in different spreadsheets. Once both ledgers have closed,
someone rebuilds the walk from one Combined Ratio to the other. That takes several days after the figures are otherwise
final.

## 1.2 The approach: reconcile during the close

`prism-pc-bridge` computes both ledgers from the same inputs in one run. The walk between them is an identity that holds
by construction, and a control gate checks it, so nobody has to rebuild it afterwards.

```text
GL postings ─┐
Drivers ─────┼─► Step-down  e = B (I − W)⁻¹ M g ──┐
             │   (CTL-01, CTL-02, CTL-03)          │
Triangles ───┼─► Chain-Ladder / Mack ──────────────┼─► Dual-ledger projection ─► CR walk ─► Audit pack
Yield curves ┘   (pattern, CoV)                    │   t = 1 … HORIZON          (CTL-07)
                                                   │   (CTL-04, CTL-05, CTL-06)
                                                   └─► Multi-period invariance (CTL-08)
```

An auditor can rely on the output for three reasons:

* **The walk adds up exactly.** The gap between the two Combined Ratios splits into four drivers and a denominator term,
  with nothing left over (chapter 2). CTL-07 checks this for every line, every quarter and the full year to a ratio
  tolerance of `1e-6`, and checks the CHF amounts to `1e-6` CHF.
* **Nothing is created or lost.** The step-down puts every franc of GL expense into exactly one IFRS 17 bucket (CTL-01,
  CTL-03). Over the full run-off, total profit is the same under both ledgers (CTL-08). The differences are about timing
  and presentation only.
* **The same inputs give the same outputs.** The synthetic data come from a single seed, the audit pack records a hash of
  every input, and a rerun produces byte-identical results. A reviewer can re-perform the close with three commands.

## 1.3 What the synthetic FY2026 close shows

The repository models a Swiss P&C insurer with three lines of business. Motor Liability has a medium tail. Property has
a short tail and expenses its acquisition cash flows when incurred. Commercial Liability has a long tail and is hit by a
cost-centre shock in Q3 and a fall in the yield curve in Q4 (chapter 7). The full-year walk by line is:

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

How to read the portfolio column:

* **Δ Exp** is the largest and steadiest driver. It is the B66 overhead that Local GAAP charges to the Combined Ratio and
  IFRS 17 leaves out. It is about the same size in every line because overhead is allocated on premium.
* **Δ Disc** grows with the length of the tail. It is largest for Commercial Liability and smallest for Property.
* **Δ RA/LC** is where the shocks show. Commercial Liability becomes onerous after the Q3 cost shock, and the Q4 fall in
  rates raises the present value of its remaining cash flows further. The Loss Component goes through insurance service
  expenses and is reversed during run-off.
* **ε denom** matters quarter by quarter for Property, whose risk is seasonal. Over the full year it almost nets out,
  because each annual cohort releases one full year of risk.

Every control gate passed:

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

The two CTL-06 flags are not failures. They mark the Commercial Liability Loss Component, which the control records so
that it shows in the audit pack (Appendix B).

## 1.4 Scope and limits

* **P&C only.** The repository implements the PAA (IFRS 17.53–59) with a discounted LIC. It does not cover the General
  Measurement Model (CSM, coverage units, unlocking). CTL-04 flags any cohort that would need it.
* **Gross of reinsurance.** Reinsurance contracts held are not modelled.
* **One group per line and annual cohort.** Groups are the line of business by quarter of writing. The onerous test
  runs at line level, which is where the case study challenges the PAA presumption of IFRS 17.18.
* **Synthetic data.** All figures come from a generated insurer. They show how the method and the controls work and are
  not market benchmarks. The shorter close calendar mentioned in the README is a design goal, discussed in chapter 5.
  This repository does not measure it.
