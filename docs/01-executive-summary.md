# 1. Executive summary

## 1.1 The problem: two ledgers, one business

A Swiss P&C insurer that reports under both the Swiss statutory framework and IFRS 17 steers its business on the Local
GAAP Combined Ratio, while its group or investors read the IFRS 17 insurance service result. The two numbers measure the
same contracts, the same claims and the same cost base, yet they differ every quarter, for reasons that are individually
well understood:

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

In a typical close each of these effects is computed in a different spreadsheet by a different team, and the walk from
one Combined Ratio to the other is reconstructed forensically after both ledgers have closed. That reconstruction is the
bottleneck the README describes: several days of reconciliation after the figures are otherwise final.

## 1.2 The approach: reconciliation as a by-product

`prism-pc-bridge` computes both ledgers from the same inputs in a single deterministic pass, so the walk is not
reconstructed after the fact: it is an identity that holds by construction and is asserted by a control gate.

```text
GL postings ─┐
Drivers ─────┼─► Step-down  e = B (I − W)⁻¹ M g ──┐
             │   (CTL-01, CTL-02, CTL-03)          │
Triangles ───┼─► Chain-Ladder / Mack ──────────────┼─► Dual-ledger projection ─► CR walk ─► Audit pack
Yield curves ┘   (pattern, CoV)                    │   t = 1 … HORIZON          (CTL-07)
                                                   │   (CTL-04, CTL-05, CTL-06)
                                                   └─► Multi-period invariance (CTL-08)
```

Three properties make the output auditable:

* **Exact additive bridge.** The spread between the two Combined Ratios decomposes into four drivers plus a denominator
  term with no residual (chapter 2). CTL-07 checks the identity for every line, quarter and the full year within
  a ratio tolerance of `1e-6`, and checks the CHF numerator walk to `1e-6` CHF.
* **Conservation.** The step-down allocates every franc of GL expense to exactly one IFRS 17 bucket (CTL-01, CTL-03), and
  over the full run-off of the book, cumulative profit is identical under both ledgers (CTL-08). Differences are timing
  and presentation, never creation or loss of profit.
* **Determinism.** The synthetic data are generated from a single seed, the inputs are hashed into the audit pack, and the
  same inputs always produce byte-identical outputs. Any reviewer can re-perform the close with three commands.

## 1.3 What the synthetic FY2026 close shows

The repository models a Swiss P&C insurer with three lines of business: a medium-tail Motor Liability book, a short-tail
Property book that elects to expense IACF, and a long-tail Commercial Liability book that is hit by a cost-centre
inflation shock in Q3 and a yield-curve drop in Q4 (chapter 7). The full-year walk by line of business is:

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

Reading across the portfolio column:

* **Δ Exp** is the largest and most stable driver: the B66 non-attributable overhead that Local GAAP charges to the
  Combined Ratio and IFRS 17 does not. It is the same order of magnitude in every line because overhead is allocated on
  premium.
* **Δ Disc** is driven by the length of the tail: largest for Commercial Liability, smallest for Property.
* **Δ RA/LC** is where the shocks show. Commercial Liability becomes onerous after the Q3 cost shock, and the Q4 rate drop
  increases the present value of its remaining-coverage cash flows further; the Loss Component is recognised in
  insurance service expenses and reversed in run-off.
* **ε denom** is material quarter by quarter for Property, whose risk is seasonal, but almost nets out over the full year
  because every annual cohort releases one full year of risk.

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

The two CTL-06 flags are not failures: they are the Commercial Liability Loss Component, which the control records
explicitly so that it is visible in the audit pack (Appendix B).

## 1.4 Scope and limits

* **P&C only.** The repository implements the PAA (IFRS 17.53–59) with a discounted LIC. General Measurement Model
  mechanics (CSM, coverage units, unlocking) are out of scope; CTL-04 flags any cohort that would need them.
* **Gross of reinsurance.** Reinsurance contracts held are not modelled.
* **One group per line and annual cohort.** Groups are the line of business by quarter of writing; the onerous test is
  performed at line level, which is the level at which the PAA presumption of IFRS 17.18 is challenged in the case study.
* **Synthetic data.** All figures come from a generated insurer. They illustrate the mechanics and the controls; they are
  not market benchmarks. The README's close-calendar compression (from a manual multi-day reconciliation to an automated
  workflow) is a design objective, discussed in chapter 5; it is not measured in this repository.
