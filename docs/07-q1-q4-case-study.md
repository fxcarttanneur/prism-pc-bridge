# 7. Q1–Q4 case study: the synthetic Swiss P&C insurer

This chapter describes the synthetic insurer that the repository closes and the results of its FY2026 close. Every
figure comes from the code (`python -m prism_pc.docs_figures`). After `python -m prism_pc.bridge_reconciler`, the same
results and the input file hashes are in `outputs/audit_pack.md`. The interactive version is
`notebooks/01_pc_combined_ratio_walk.ipynb`.

## 7.1 The insurer

<!-- BEGIN GENERATED: case-study-spec -->
| Line of business | Code | GWP 2026, CHF m | Commission | A priori ELR | Written Q1 / Q2 / Q3 / Q4 | IACF |
| :-- | :-- | --: | --: | --: | :-- | :-- |
| Motor Liability | `MOTOR` | 220.00 | 10.0 % | 66.0 % | 40% / 20% / 20% / 20% | deferred (17.28A) |
| Property | `PROPERTY` | 180.00 | 15.0 % | 58.0 % | 30% / 25% / 25% / 20% | expensed (17.59(a)) |
| Commercial Liability | `COMLIAB` | 100.00 | 14.0 % | 72.0 % | 45% / 20% / 15% / 20% | deferred (17.28A) |
| **Total** |  | **500.00** |  |  |  |  |
<!-- END GENERATED: case-study-spec -->

Each line is there to show one driver of the walk:

* **Motor Liability:** medium-tail liability with a flat risk profile. The expense boundary and discounting dominate its
  walk, so it reacts to the CHF yield curve.
* **Property:** short tail, seasonal risk, and the only line that expenses IACF when incurred (IFRS 17.59(a)). It shows
  the acquisition timing driver against Local GAAP DAC, and the denominator term from the revenue pattern.
* **Commercial Liability:** long-tail casualty, hit by two scenario events. In Q3, costs in the IT and Claims cost
  centres jump, and most of the extra maintenance cost lands on this line. In Q4, the yield curve falls. Together they
  make the line onerous, so the Loss Component is recognised and then reversed.

## 7.2 Assumptions

<!-- BEGIN GENERATED: key-assumptions -->
| Assumption | Value |
| :-- | :-- |
| Random seed (`SEED`) | 42 |
| Ledger quarters (incl. back-book) | 2025Q1 to 2026Q4 (8 quarters) |
| Reported quarters | 2026Q1 to 2026Q4 |
| Coverage period of every cohort | 12 months |
| Claims development horizon | 40 quarters |
| Full run-off horizon `HORIZON` | 51 quarters |
| Risk Adjustment confidence level (IFRS 17.119) | 75% (z = 0.6745) |
| Back-book premium growth (2025 to 2026) | 2.0 % |
| Case reserve adequacy | 90 % |
| 2026Q3 cost shock, IT / Claims direct cost | x1.45 / x1.60 |
| 2026Q3 Commercial Liability maintenance driver | x3.00 |
| 2026Q4 parallel yield-curve shift | -45 bp |
| Illiquidity adjustment on the risk-free curve | +10 bp |
| CTL-04 LRC variability threshold (IFRS 17.53(a)) | 5 % |
| Run-off expense run-rate window | 4 quarters |
| Control tolerance, CHF / ratio | 1e-06 / 1e-06 |
<!-- END GENERATED: key-assumptions -->

All assumptions live in `src/prism_pc/assumptions.py`, and the generator and the valuation both read them, so the data
and the engine cannot drift apart. The generator draws every random number from `np.random.default_rng(SEED)` in a fixed
order. `tests/test_bridge_conservation.py` checks that a rerun of the generator is byte-identical and that the committed
CSVs match it.

**How the data are generated.** Premiums are written at the start of each quarter in three broker bordereaux, with
commission posted on each. Claims paid by accident quarter follow the line's "true" payment pattern applied to the a
priori ultimate, with log-normal noise. The valuation never sees the true pattern. It re-estimates it by Chain-Ladder on
a ten-year historical triangle, generated with its own noise. Operating expenses are posted by cost centre and natural
account, with some noise in the account mix. A balancing cash entry each quarter keeps the trial balance at zero. The
entity starts writing on 1 January 2025, so in 2025 the cost base grows with the in-force book.

## 7.3 Control results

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

## 7.4 Portfolio walk

<!-- BEGIN GENERATED: walk-total -->
```text
Combined Ratio walk – TOTAL (basis points of LGAAP earned premium)
                                       2026Q1     2026Q2     2026Q3     2026Q4     FY2026
CR Local GAAP                          91.10%     95.65%     96.22%     90.13%     93.28%
  Δ Exp (B65/B66 boundary)             -188.9     -187.1     -194.0     -181.7     -187.9
  Δ DAC (acquisition timing)            +36.8      +11.6      +13.2     -111.6      -12.7
  Δ Disc (LIC discounting)              -89.3      -97.0     -101.1      -44.5      -82.9
  Δ RA/LC (margin & onerousness)        +62.8      +69.4      +62.6      +94.2      +72.3
  ε denom (revenue alignment)          +264.5     -509.5     -133.5     +395.9       +0.4
CR IFRS 17                             91.96%     88.53%     92.69%     91.65%     91.17%
```
<!-- END GENERATED: walk-total -->

All steps are in basis points of Local GAAP earned premium. What stands out:

1. **The expense boundary is the largest and steadiest driver** in every quarter. It is the overhead ratio, and overhead
   follows premium.
2. **Acquisition timing moves a lot between quarters but little over the year.** Q1 is the heaviest writing quarter.
   Under IFRS 17, Property expenses its IACF at once, while Local GAAP defers its commissions. Motor and Commercial
   Liability defer *all* acquisition cost under IFRS 17 but only commissions under Local GAAP. The two effects have
   opposite signs and partly cancel at portfolio level.
3. **Discounting falls in Q4.** The lower Q4 curve reduces the discount taken off new claims, so the quarter's IFRS 17
   incurred claims move closer to their nominal value.
4. **The denominator term is large in each quarter but nets out over the year.** It comes from Property's seasonal
   revenue pattern, which moves revenue between quarters within each cohort's year of cover.

## 7.5 Walk by line of business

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

<!-- BEGIN GENERATED: walk-lobs -->
```text
Combined Ratio walk – MOTOR (basis points of LGAAP earned premium)
                                       2026Q1     2026Q2     2026Q3     2026Q4     FY2026
CR Local GAAP                          93.73%     91.60%     91.70%     93.28%     92.58%
  Δ Exp (B65/B66 boundary)             -191.4     -189.0     -197.4     -178.9     -189.2
  Δ DAC (acquisition timing)            -90.8      +11.1      -16.0       -0.7      -24.0
  Δ Disc (LIC discounting)              -88.1      -94.1      -99.2      -42.9      -81.0
  Δ RA/LC (margin & onerousness)        +37.9      +32.4      +28.5      +28.3      +31.8
  ε denom (revenue alignment)            +0.0       +0.0       +0.0       +0.0       +0.0
CR IFRS 17                             90.41%     89.20%     88.86%     91.34%     89.95%
```

```text
Combined Ratio walk – PROPERTY (basis points of LGAAP earned premium)
                                       2026Q1     2026Q2     2026Q3     2026Q4     FY2026
CR Local GAAP                          82.54%     98.83%     91.93%     80.97%     88.56%
  Δ Exp (B65/B66 boundary)             -187.6     -184.1     -189.5     -183.1     -186.1
  Δ DAC (acquisition timing)           +325.0      +13.4       +5.9     -300.0      +10.0
  Δ Disc (LIC discounting)              -18.0      -24.2      -23.4       -5.5      -17.7
  Δ RA/LC (margin & onerousness)        +44.3      +73.7      +23.3      -10.1      +32.7
  ε denom (revenue alignment)          +732.0    -1346.4     -346.5    +1036.1       +1.0
CR IFRS 17                             91.50%     84.15%     86.62%     86.34%     86.96%
```

```text
Combined Ratio walk – COMLIAB (basis points of LGAAP earned premium)
                                       2026Q1     2026Q2     2026Q3     2026Q4     FY2026
CR Local GAAP                         100.69%     98.85%    113.91%     99.69%    103.29%
  Δ Exp (B65/B66 boundary)             -185.6     -188.2     -194.8     -185.7     -188.6
  Δ DAC (acquisition timing)           -200.2       +9.6      +90.5      -16.3      -28.8
  Δ Disc (LIC discounting)             -219.7     -233.9     -245.3     -118.5     -204.2
  Δ RA/LC (margin & onerousness)       +150.8     +143.1     +208.4     +427.1     +232.7
  ε denom (revenue alignment)            +0.0       +0.0       +0.0       +0.0       +0.0
CR IFRS 17                             96.14%     96.16%    112.50%    100.76%    101.40%
```
<!-- END GENERATED: walk-lobs -->

## 7.6 Commercial Liability: the onerous group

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

The scenario plays out as designed:

* In Q1 and Q2 the LRC is above the fulfilment cash flows of the remaining coverage, so the group is not onerous.
* The **Q3 cost shock** raises the line's claims handling and policy administration run-rates. The expected cost of the
  remaining coverage rises above the LRC. A Loss Component goes to insurance service expenses, and CTL-06 raises a flag.
* The **Q4 fall in the yield curve** raises the present value of the remaining claims. The LRC is not discounted, so it
  does not move. The Loss Component grows.
* As the cohorts' coverage runs off the following year, the Loss Component reverses through insurance service expenses.
  It is nil once the last cohort's coverage ends. Over the life of the group, recognition and reversal net to zero, as
  Proposition 2 in chapter 2 requires.

In the walk, this shows up in the Δ RA/LC step of Commercial Liability, on top of the steady growth of the Risk
Adjustment as the long-tail reserve builds.

## 7.7 Profit conservation

<!-- BEGIN GENERATED: conservation -->
| CHF m | FY2026 Local GAAP | FY2026 IFRS 17 (ISR + IFIE − B66) | Full run-off (51 quarters) Local GAAP | Full run-off IFRS 17 |
| :-- | --: | --: | --: | --: |
| Motor Liability | 16.23 | 16.09 | 15.77 | 15.77 |
| Property | 20.46 | 19.61 | 36.53 | 36.53 |
| Commercial Liability | -3.27 | -5.11 | -15.35 | -15.35 |
| Portfolio | 33.42 | 30.59 | 36.96 | 36.96 |
<!-- END GENERATED: conservation -->

Within FY2026 the two ledgers report different results. Over the full run-off they agree to within the CHF tolerance
for every line and for the portfolio (CTL-08). The difference within the year is the timing differences left at year
end: the IACF asset in excess of DAC, the discount on the LIC still to unwind through IFIE, and the Risk Adjustment and
Loss Component still on the balance sheet.

## 7.8 Reproducing the case study

```bash
pip install -e ".[dev]"
python -m prism_pc.data_generator
python -m prism_pc.bridge_reconciler
python -m prism_pc.docs_figures --check
```

The audit pack records the seed, the tolerance, the SHA-256 hash of every input file, every control result and the full
bridge. A reviewer can use it to confirm that the figures above came from the committed inputs.
