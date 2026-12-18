# 4. P&C valuation: PAA LRC, discounted LIC, IFIE, Risk Adjustment and Loss Component

`src/prism_pc/pc_valuation.py` projects both ledgers for every line of business from the first ledger quarter to the full
run-off of the book (`t = 1 … HORIZON`), and appends the portfolio total. This chapter states each measurement as it is
implemented, with the IFRS 17 paragraph it applies and the simplifications it makes.

## 4.1 Groups and cohorts

Each line of business writes annual policies at the start of every quarter. A group is a line of business and its quarter
of writing (IFRS 17.16, 17.22: no group contains contracts issued more than one year apart). Premiums are received when
the policy is written. The book written in 2025 (the back-book) is closed and controlled like the reported year so that
FY2026 opens with in-force premium, DAC, IACF assets and claims reserves; it is not reported.

## 4.2 Insurance revenue and earned premium

For a cohort written at the start of quarter $c$ with written premium $G_c$, coverage runs over the four quarters
$c, \dots, c+3$.

* **IFRS 17** allocates the premium on the expected pattern of release of risk (IFRS 17.B126(b)):
  $w_c(q) = s(q) / \sum_{k=c}^{c+3} s(k)$, where $s$ is the seasonal risk profile of the line (`risk_season`). Because
  each cohort covers each calendar season once, $\sum_q w_c(q) = 1$.
* **Local GAAP** earns pro rata temporis, $\frac{1}{4}$ per quarter (`lgaap_earning_weights`).

$$R_t = \sum_c G_c\,w_c(t), \qquad P_t = \sum_c \tfrac{1}{4}G_c\,\mathbb{1}[c \le t \le c+3].$$

Motor and Commercial Liability have a flat risk profile, so $R_t = P_t$; Property's seasonal profile moves revenue between
quarters, which is the origin of $\varepsilon_{\text{denom}}$ in the walk.

## 4.3 Liability for Remaining Coverage (PAA)

Under the PAA the carrying amount of the LRC is premiums received, less IACF paid, plus amortisation of IACF, less
revenue recognised (IFRS 17.55(a)–(b)):

$$\text{LRC}_t = \underbrace{\sum_{c \le t} G_c\Big(1 - \sum_{q \le t} w_c(q)\Big)}_{\text{unearned premium on the revenue pattern}} - \underbrace{\sum_{c \le t} A_c\Big(1 - \sum_{q \le t} w_c(q)\Big)}_{\text{IACF asset}}.$$

* **IACF.** Motor and Commercial Liability defer insurance acquisition cash flows $A_c$ (the full `B65_ACQ` bucket of the
  cohort's quarter) and amortise them on the same pattern as revenue (IFRS 17.28A, B125). Property elects
  IFRS 17.59(a), so its IACF asset is nil and $E^{\text{acq}}_t = A_t$.
* **No time-value adjustment.** Coverage is one year and premiums are received at the start of coverage, so the LRC is not
  adjusted for the time value of money (IFRS 17.56).
* **Local GAAP** holds unearned premium pro rata and a DAC asset for commissions only:
  $\text{DAC}_t = \sum_{c \le t} K_c\,(1 - \sum_{q\le t} \tfrac{1}{4})$. Non-commission acquisition costs are expensed when
  incurred.

CTL-06 re-performs the LRC roll-forward $\text{LRC}_t = \text{LRC}_{t-1} + G_t - R_t - (\text{IACF paid}_t - \text{IACF amortised}_t)$
in every quarter.

## 4.4 Claims: Chain-Ladder pattern and Bornhuetter-Ferguson reserves

**Pattern.** For each line, a volume-weighted Chain-Ladder is fitted to the ten-year annual cumulative paid triangle in
`claims_triangles.csv` (`fit_chain_ladder`). The age-to-age factors $f_k$ give the cumulative annual pattern
$F_k = \prod_{j \ge k} f_j^{-1}$, which is converted to an accident-quarter pattern by linear interpolation at mid-period
ages (`quarterly_pattern_from_annual`): development year $k$ is centred on $k - \tfrac{1}{2}$ years after occurrence,
development quarter $d$ on $(d + \tfrac{1}{2})/4$ years. The result is an incremental quarterly pattern $p_d$,
$d = 0 \dots 39$, summing to one, with cumulative pattern $\Gamma_d$.

**Ultimates.** The a priori ultimate of accident quarter $a$ is $U_a = \text{ELR} \cdot R_a$ (Bornhuetter-Ferguson prior on
risk-weighted exposure). The nominal reserve at $t$ is the Bornhuetter-Ferguson reserve

$$V^{\text{nom}}_t = \sum_{a \le t} \big(1 - \Gamma_{t-a}\big)\,U_a ,$$

which both ledgers share. Actual payments in the ledger quarters come from the GL and differ from expected; that experience
variance flows through incurred claims in both ledgers. In run-off quarters payments are projected as
$Q_t = \sum_a U_a\,p_{t-a}$.

**Local GAAP incurred claims** are $L_t = Q_t + V^{\text{nom}}_t - V^{\text{nom}}_{t-1}$, undiscounted.

The fitted factors and the Mack coefficient of variation of each line in the synthetic close:

<!-- BEGIN GENERATED: chain-ladder -->
| Line of business | Mack CoV | Age-to-age factors (development years 1→2 … 9→10) |
| :-- | --: | :-- |
| Motor Liability | 1.64 % | 1.6058, 1.1983, 1.1024, 1.0571, 1.0328, 1.0266, 1.0162, 1.0106, 1.0095 |
| Property | 5.63 % | 1.2357, 1.0530, 1.0154, 1.0049, 1.0000, 1.0000, 1.0000, 1.0000, 1.0000 |
| Commercial Liability | 3.78 % | 2.4832, 1.6683, 1.3470, 1.2374, 1.1376, 1.1018, 1.0651, 1.0453, 1.0187 |
<!-- END GENERATED: chain-ladder -->

**Mack standard error.** The coefficient of variation $\text{CoV} = \text{s.e.}/\hat{R}$ uses Mack's (1993) estimator of
the mean squared error of the total Chain-Ladder reserve (process and parameter error, with the covariance between
accident years), and Mack's extrapolation for the last variance parameter. The implementation is checked against the
published Taylor and Ashe benchmark in `tests/test_controls.py::test_mack_reproduces_taylor_ashe_benchmark`.

## 4.5 Discounted LIC and IFIE

**Curves.** `snb_yield_curves.csv` holds, for every ledger quarter end, a CHF risk-free spot curve plus a constant
illiquidity adjustment, i.e. a bottom-up discount rate (IFRS 17.B80). Discount factors use annual compounding with linear
interpolation of the rate in tenor:

$$DF_t(n) = \big(1 + r_t(n/4)\big)^{-n/4}, \qquad n \text{ in quarters}.$$

Run-off quarters keep the last observed curve. CTL-05 checks that every factor is in $(0, 1]$ and decreasing in tenor.

**LIC.** At valuation date $t$ the expected future payments are $CF_t(s) = \sum_{a \le t} U_a\,p_{s-a}$ for $s > t$, and

$$V^{\text{disc}}_t = \sum_{s > t} CF_t(s)\,DF_t(s - t)$$

on the current curve (IFRS 17.36). The option of IFRS 17.59(b) not to discount is not taken, so the LIC is discounted for
every line, including short-tail Property.

**IFIE.** The insurance finance expense of quarter $t$ is the unwind of discount plus the effect of the change in rates, on
the cash flows that were in the LIC at $t-1$:

$$I_t = \sum_{s \ge t} CF_{t-1}(s)\,DF_t(s-t) - V^{\text{disc}}_{t-1},$$

presented in profit or loss (IFRS 17.87, 88(a)). New claims (accident quarter $t$) enter the LIC at current rates through
incurred claims, not through IFIE.

**IFRS 17 incurred claims** follow from the roll-forward:
$C_t = Q_t + V^{\text{disc}}_t - V^{\text{disc}}_{t-1} - I_t$. They therefore contain the present value of new claims,
the experience variance on payments, and nothing else.

CTL-05 checks the roll-forward in every quarter, the path identity that cumulative discounted incurred claims plus
cumulative IFIE plus the remaining discount equal nominal ultimate claims, and that both reserves are nil at the horizon.

## 4.6 Risk Adjustment

$$RA_t = z_{\alpha} \cdot \text{CoV} \cdot V^{\text{disc}}_t, \qquad z_{\alpha} = \Phi^{-1}(\alpha),$$

with $\alpha$ the confidence level disclosed under IFRS 17.119 (`RA_CONFIDENCE`). This is a quantile (normal
approximation) method calibrated on Mack's reserve uncertainty (IFRS 17.37, B86–B92). The change in RA is presented
entirely in the insurance service result; the entity does not disaggregate it between service and finance
(IFRS 17.81). Under the PAA no RA is held on the LRC unless the group is onerous, where it enters the fulfilment cash
flows of the onerous test (section 4.7).

## 4.7 Loss Component (onerous test)

Under the PAA a group is presumed not to be onerous unless facts and circumstances indicate otherwise (IFRS 17.18). The
pipeline does not rely on the presumption: it tests every line in every quarter (IFRS 17.57–58),

$$LC_t = \max\big(0,\; FCF^{\text{LRC}}_t - \text{LRC}_t\big),$$

where the fulfilment cash flows of the remaining coverage are

$$FCF^{\text{LRC}}_t = PV^{\text{claims}}_t\,\big(1 + z_\alpha\,\text{CoV} + h_t\big) + PV^{\text{admin}}_t ,$$

* $PV^{\text{claims}}_t = \sum_{c \le t}\sum_{q > t} \text{ELR}\cdot G_c\,w_c(q) \sum_d p_d\,DF_t(q - t + d)$: expected claims on the
  unexpired risk, discounted on the current curve (consistent with a discounted LIC, IFRS 17.58);
* $z_\alpha\,\text{CoV}$: the Risk Adjustment on those claims;
* $h_t$: claims handling cost per franc of claims, from the trailing four-quarter run-rate (`RunOffRatios`);
* $PV^{\text{admin}}_t$: policy administration on the remaining coverage, at the trailing run-rate per franc of revenue.

The run-rates are observed at $\min(t, N)$, where $N$ is the last ledger quarter, so expense shocks in the ledger feed
directly into the test. In the case study, the Q3 claims and IT cost shock raises $h_t$ and the policy administration
run-rate of Commercial Liability, and the Q4 rate drop raises the present value of its remaining claims; together they
push the fulfilment cash flows above the carrying amount of the LRC.

$\Delta LC_t$ is presented in insurance service expenses, both when the Loss Component is recognised and when it reverses
as the coverage runs off. The model does not allocate subsequent fulfilment cash flows systematically between the Loss
Component and the LRC excluding it (IFRS 17.49–52); the Loss Component is re-measured each quarter instead. This keeps the
test simple and leaves the cumulative effect unchanged, since the Loss Component is nil at the end of coverage in both
approaches. CTL-06 recomputes $LC_t$, checks the LRC roll-forward and checks that the Loss Component is fully reversed.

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

## 4.8 Expenses in the projection

Ledger quarters use the step-down output of chapter 3. After the last ledger quarter the book writes no new business but
keeps incurring cost, projected at the trailing four-quarter run-rates observed at the last ledger quarter:

| Cost | Run-off driver |
| :-- | :-- |
| Policy administration | Insurance revenue still to be recognised |
| Claims handling | Claim payments |
| B66 overhead | Maintenance cost |
| Investment management | Opening discounted LIC (invested reserves) |
| Acquisition | None (no new business) |

Both ledgers recognise these costs when incurred. The LIC does not carry a provision for future claims handling costs:
this is a simplification of IFRS 17.B65(d), shared by both ledgers, which affects the timing of claims handling cost
between periods but neither the walk identity nor the conservation identity.

## 4.9 Local GAAP summary

| Item | Local GAAP treatment in the model |
| :-- | :-- |
| Premium | Earned pro rata temporis; unearned premium reserve on the same basis |
| Claims | Nominal Bornhuetter-Ferguson reserve, no discounting, no explicit risk margin |
| Commissions | Deferred as DAC and amortised pro rata with earned premium |
| Other acquisition costs | Expensed when incurred |
| Maintenance, claims handling, overhead | Expensed when incurred, inside the Combined Ratio |
| Investment management | Investment result |

## 4.10 PAA eligibility

Every cohort has a coverage period of twelve months and is therefore eligible for the PAA under IFRS 17.53(b). CTL-04 still
runs per cohort: if a coverage period above twelve months is ever introduced, it compares the PAA LRC with the fulfilment
cash flows of remaining coverage, used as a proxy for the GMM measurement, and flags the cohort for GMM review when the
largest relative difference exceeds the threshold in `assumptions.py` (the "not materially different" test of
IFRS 17.53(a) and 54). It flags rather than halts, because eligibility is a judgement for the actuarial function, not an
arithmetic identity.
