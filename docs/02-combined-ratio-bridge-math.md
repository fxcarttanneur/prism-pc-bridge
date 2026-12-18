# 2. Combined Ratio bridge mathematics

This chapter defines the two Combined Ratios as they are computed in `src/prism_pc/bridge_reconciler.py`, derives the
exact additive walk between them (README §2.2) and proves the multi-period profit conservation identity (README §2.4).
The proofs are what CTL-07 and CTL-08 re-perform numerically at every close.

## 2.1 Notation

All quantities are per line of business (or the portfolio total, which is their sum) and per quarter `t`. Code names
refer to columns of the valuation ledger (`ValuationResult.ledger`, written to `outputs/dual_ledger_projection.csv`).

| Symbol | Code | Meaning |
| :-- | :-- | :-- |
| $P_t$ | `p_earned` | Local GAAP earned premium, pro rata temporis |
| $R_t$ | `isr_rev` | IFRS 17 insurance revenue (PAA, IFRS 17.B126) |
| $\Delta^{\text{rev}}_t$ | `delta_rev` | $R_t - P_t$ |
| $Q_t$ | `paid` | Claims paid |
| $V^{\text{nom}}_t$ | `lic_undisc` | Nominal (undiscounted) claims reserve, Local GAAP |
| $V^{\text{disc}}_t$ | `lic_disc` | Discounted LIC, IFRS 17 (best estimate, excluding RA) |
| $L_t$ | `L_lgaap` | Local GAAP claims incurred, $Q_t + V^{\text{nom}}_t - V^{\text{nom}}_{t-1}$ |
| $I_t$ | `ifie_exp` | Insurance finance expense on the LIC (unwind plus rate change); `ifie` $= -I_t$ |
| $C_t$ | `C_inc_disc` | IFRS 17 incurred claims in ISE, $Q_t + V^{\text{disc}}_t - V^{\text{disc}}_{t-1} - I_t$ |
| $A_t$ | `acq_incurred` | Acquisition expenses incurred (B65(e) bucket, commissions included) |
| $K_t$ | `commissions` | Broker commissions (subset of $A_t$) |
| $D_t$ | `E_lgaap_dac` | Local GAAP acquisition expense: DAC amortisation of commissions plus non-commission acquisition cost |
| $E^{\text{acq}}_t$ | `E_b65_acq` | IFRS 17 acquisition expense: IACF amortisation, or $A_t$ when IFRS 17.59(a) is elected |
| $E^{\text{maint}}_t$ | `E_b65_maint` | Directly attributable maintenance and claims handling (IFRS 17.B65) |
| $E^{66}_t$ | `E_b66` | Non-attributable overhead (IFRS 17.B66(d)) |
| $M_t$ | `E_lgaap_maint` | Local GAAP non-acquisition expense, $E^{\text{maint}}_t + E^{66}_t$ |
| $RA_t$, $LC_t$ | `ra`, `lc` | Risk Adjustment and Loss Component balances; $\Delta RA_t$, $\Delta LC_t$ their changes |
| $ISE_t$ | `ise` | Insurance service expenses, $C_t + E^{\text{maint}}_t + E^{\text{acq}}_t + \Delta RA_t + \Delta LC_t$ |
| $ISR_t$ | `isr` | Insurance service result, $R_t - ISE_t$ |

Investment management expenses (`E_invest`) are reported in the investment result under both ledgers and therefore sit
outside both Combined Ratios and both sides of the conservation identity.

## 2.2 The two Combined Ratios

$$CR^{\text{LGAAP}}_t = \frac{L_t + M_t + D_t}{P_t}, \qquad CR^{\text{IFRS 17}}_t = \frac{ISE_t}{R_t} = \frac{C_t + E^{\text{maint}}_t + E^{\text{acq}}_t + \Delta RA_t + \Delta LC_t}{P_t + \Delta^{\text{rev}}_t}.$$

For the full year the numerators and denominators are summed over the four reported quarters before dividing, so the
full-year ratio is premium-weighted, not an average of quarterly ratios (`compute_bridge`).

## 2.3 Exact additive bridge

**Proposition 1.** For every scope and period,

$$CR^{\text{IFRS 17}}_t - CR^{\text{LGAAP}}_t = \Delta_{\text{Exp}} + \Delta_{\text{DAC}} + \Delta_{\text{Disc}} + \Delta_{\text{RA/LC}} + \varepsilon_{\text{denom}}$$

with

$$\Delta_{\text{Exp}} = \frac{E^{\text{maint}}_t - M_t}{P_t}, \quad \Delta_{\text{DAC}} = \frac{E^{\text{acq}}_t - D_t}{P_t}, \quad \Delta_{\text{Disc}} = \frac{C_t - L_t}{P_t}, \quad \Delta_{\text{RA/LC}} = \frac{\Delta RA_t + \Delta LC_t}{P_t}, \quad \varepsilon_{\text{denom}} = \frac{ISE_t}{R_t} - \frac{ISE_t}{P_t}.$$

*Proof.* Add and subtract $ISE_t / P_t$:

$$CR^{\text{IFRS 17}}_t - CR^{\text{LGAAP}}_t = \frac{ISE_t - (L_t + M_t + D_t)}{P_t} + \left(\frac{ISE_t}{R_t} - \frac{ISE_t}{P_t}\right).$$

Expanding $ISE_t$ and regrouping its numerator term by term against the Local GAAP numerator,

$$ISE_t - (L_t + M_t + D_t) = (E^{\text{maint}}_t - M_t) + (E^{\text{acq}}_t - D_t) + (C_t - L_t) + (\Delta RA_t + \Delta LC_t),$$

which, divided by $P_t$, gives the four drivers. The second bracket is $\varepsilon_{\text{denom}}$ by definition. $\square$

The identity has no residual and does not depend on the order in which the drivers are applied: each driver is a CHF
difference over the same denominator, and all of the denominator effect is collected in one term. That is why the walk
is *additive* and not a sequential attribution whose steps would change with their order.

**What each driver contains.**

* $\Delta_{\text{Exp}}$: since $M_t = E^{\text{maint}}_t + E^{66}_t$, the numerator is exactly $-E^{66}_t$. The driver is
  always non-positive and equals the B66 overhead ratio with the sign reversed.
* $\Delta_{\text{DAC}}$: $E^{\text{acq}}_t - D_t$. For a line that defers IACF, IFRS 17 amortises *all* acquisition cash
  flows on the revenue pattern, whereas Local GAAP defers only commissions, pro rata, and expenses the rest; for Property
  (IFRS 17.59(a) elected) IFRS 17 expenses everything when incurred and Local GAAP still defers commissions. The driver
  is a pure timing difference: it sums to zero over the life of each cohort (section 2.5).
* $\Delta_{\text{Disc}}$: $C_t - L_t = (V^{\text{disc}}_t - V^{\text{disc}}_{t-1}) - (V^{\text{nom}}_t - V^{\text{nom}}_{t-1}) - I_t$.
  New claims enter IFRS 17 at their present value; the unwind and the effect of rate changes leave the insurance service
  result as IFIE. Unlike the other drivers this is mainly a *presentation* difference rather than a timing one: over the
  life of the book $\sum_t (C_t - L_t) = -\sum_t I_t$, because the discount that IFRS 17 takes off incurred claims comes
  back through IFIE, outside the Combined Ratio. In the synthetic close the driver is negative in every quarter and fades
  as the reserves run off.
* $\Delta_{\text{RA/LC}}$: the change in the Risk Adjustment (presented wholly in the insurance service result,
  IFRS 17.81) and in the Loss Component.
* $\varepsilon_{\text{denom}}$: zero when the revenue pattern equals the pro rata pattern (Motor and Commercial
  Liability, whose risk is flat across seasons), non-zero for seasonal Property.

## 2.4 The CHF numerator walk

CTL-07 also checks the identity in CHF, independently of the ratios, because a ratio check alone could be passed by
offsetting errors in numerator and denominator:

$$ISE_t - (L_t + M_t + D_t) = \underbrace{(E^{\text{maint}}_t - M_t)}_{\texttt{chf\_exp}} + \underbrace{(E^{\text{acq}}_t - D_t)}_{\texttt{chf\_dac}} + \underbrace{(C_t - L_t)}_{\texttt{chf\_disc}} + \underbrace{(\Delta RA_t + \Delta LC_t)}_{\texttt{chf\_ra\_lc}}.$$

The FY2026 CHF walk of the synthetic close:

<!-- BEGIN GENERATED: fy-chf-walk -->
| FY2026, CHF m | Motor Liability | Property | Commercial Liability | Portfolio |
| :-- | --: | --: | --: | --: |
| Local GAAP claims + expenses (L + E) | 202.47 | 158.35 | 102.73 | 463.56 |
| Δ Exp: E_B65^maint − E_LGAAP^maint | -4.14 | -3.33 | -1.88 | -9.34 |
| Δ DAC: E_B65^acq − E_LGAAP^DAC | -0.53 | 0.18 | -0.29 | -0.63 |
| Δ Disc: C_inc^disc − L_LGAAP | -1.77 | -0.32 | -2.03 | -4.12 |
| Δ RA/LC: ΔRA + ΔLC | 0.69 | 0.58 | 2.31 | 3.59 |
| IFRS 17 insurance service expenses (ISE) | 196.73 | 155.47 | 100.85 | 453.06 |
| Local GAAP earned premium (P) | 218.71 | 178.81 | 99.46 | 496.98 |
| IFRS 17 insurance revenue (P + Δ_rev) | 218.71 | 178.79 | 99.46 | 496.95 |
<!-- END GENERATED: fy-chf-walk -->

## 2.5 Multi-period profit conservation

Define the Local GAAP underwriting result and the comparable IFRS 17 result

$$U^{\text{LGAAP}}_t = P_t - L_t - M_t - D_t \quad (\texttt{uw\_result\_lgaap}), \qquad U^{\text{IFRS}}_t = ISR_t - I_t - E^{66}_t \quad (\texttt{ifrs\_result\_ex\_b66}).$$

$U^{\text{IFRS}}_t$ is the insurance service result plus insurance finance income less the overhead that IFRS 17 presents
outside the insurance service result, so that both results carry the same cost base.

**Proposition 2.** Let $T$ be the run-off horizon (`HORIZON`), at which every claim is paid and every balance
($V^{\text{nom}}$, $V^{\text{disc}}$, $RA$, $LC$, LRC, IACF asset, DAC) is nil, with all opening balances nil at $t = 0$.
Then

$$\sum_{t=1}^{T} U^{\text{LGAAP}}_t = \sum_{t=1}^{T} U^{\text{IFRS}}_t.$$

*Proof.* Write the difference period by period using the definitions of section 2.1:

$$U^{\text{IFRS}}_t - U^{\text{LGAAP}}_t = \Delta^{\text{rev}}_t - (C_t + I_t - L_t) - (E^{\text{acq}}_t - D_t) - \Delta RA_t - \Delta LC_t,$$

because $E^{\text{maint}}_t + E^{66}_t = M_t$ cancels the expense boundary exactly. Sum over $t = 1 \dots T$ and take each
term in turn.

1. *Revenue.* Each cohort's revenue weights and pro rata weights both sum to one over its coverage period
   (`revenue_weights`, `lgaap_earning_weights`), so $\sum_t R_t = \sum_t P_t = \sum_t \text{GWP}_t$ and
   $\sum_t \Delta^{\text{rev}}_t = 0$.
2. *Claims.* $C_t + I_t = Q_t + V^{\text{disc}}_t - V^{\text{disc}}_{t-1}$ and $L_t = Q_t + V^{\text{nom}}_t - V^{\text{nom}}_{t-1}$.
   Both telescope: $\sum_t (C_t + I_t - L_t) = (V^{\text{disc}}_T - V^{\text{disc}}_0) - (V^{\text{nom}}_T - V^{\text{nom}}_0) = 0$.
3. *Acquisition.* Under IFRS 17 each cohort's acquisition cash flows are amortised with weights that sum to one (or
   expensed at once); under Local GAAP commissions are amortised with weights that sum to one and the rest is expensed.
   Both therefore sum to $\sum_t A_t$, and $\sum_t (E^{\text{acq}}_t - D_t) = 0$.
4. *Margins.* $\sum_t \Delta RA_t = RA_T - RA_0 = 0$ and $\sum_t \Delta LC_t = LC_T - LC_0 = 0$.

Every term vanishes, which proves the proposition. $\square$

Two remarks matter for review:

* The proof does not depend on the discount curve, the Mack coefficient of variation, the expense run-rates or the
  revenue pattern: any valuation choice moves profit *between* periods, never in or out of the total. A breach of CTL-08
  therefore always signals a broken accounting identity (a balance that does not run off, a double-counted flow), never a
  modelling choice. `tests/test_bridge_conservation.py` re-values the book under parallel curve shocks to check this.
* The identity holds over the full run-off, not within a year. Within FY2026 the two results differ materially;
  that difference is exactly the stock of timing differences still on the balance sheet at year end.

<!-- BEGIN GENERATED: conservation -->
| CHF m | FY2026 Local GAAP | FY2026 IFRS 17 (ISR + IFIE − B66) | Full run-off (51 quarters) Local GAAP | Full run-off IFRS 17 |
| :-- | --: | --: | --: | --: |
| Motor Liability | 16.23 | 16.09 | 15.77 | 15.77 |
| Property | 20.46 | 19.61 | 36.53 | 36.53 |
| Commercial Liability | -3.27 | -5.11 | -15.35 | -15.35 |
| Portfolio | 33.42 | 30.59 | 36.96 | 36.96 |
<!-- END GENERATED: conservation -->

## 2.6 Tolerances

Ratios are compared with `TOL_RATIO = 1e-6` (one hundredth of a basis point) and CHF amounts with `TOL_CHF = 1e-6`,
both defined in `src/prism_pc/assumptions.py`. Inputs are posted in cents, and every identity above is exact in real
arithmetic, so the only residual is floating-point rounding, several orders of magnitude below the tolerance.
