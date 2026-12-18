# Appendix A. Data schema

The close consumes four CSV files in `data/synthetic/`, written by `python -m prism_pc.data_generator` and loaded by
`prism_pc.ingestion.load_inputs`, which raises if a file or a required column is missing. All files are UTF-8, comma
separated, with `\n` line endings, and amounts in CHF with two decimals. Replacing the synthetic files with real extracts
that follow this contract is the only change needed to run the close on other data.

<!-- BEGIN GENERATED: data-files -->
| File | Rows | Columns |
| :-- | --: | --: |
| `data/synthetic/gl_postings_q1_q4.csv` | 660 | 12 |
| `data/synthetic/cost_center_drivers.csv` | 392 | 6 |
| `data/synthetic/claims_triangles.csv` | 273 | 6 |
| `data/synthetic/snb_yield_curves.csv` | 96 | 6 |
<!-- END GENERATED: data-files -->

Columns marked **required** are checked by `ingestion.REQUIRED_COLUMNS`; the others are carried for audit trail.

## A.1 `gl_postings_q1_q4.csv` – General Ledger postings

One row per posting, all ledger quarters (back-book and reported year).

| Column | Type | Required | Description |
| :-- | :-- | :-- | :-- |
| `posting_id` | string | yes | Unique, sequential identifier (`GL000001`, …) |
| `quarter` | string | yes | Ledger quarter, `YYYYQn` |
| `period_end` | date | | Quarter end date |
| `account` | string | yes | Natural account (see below); read as text to keep leading zeros |
| `account_name` | string | | Account description |
| `account_class` | enum | yes | `premium`, `claims`, `expense`, `cash` |
| `dc` | enum | | `D` (debit) or `C` (credit); used by CTL-01 for the trial balance check |
| `amount_chf` | decimal | yes | Positive amount; the sign is carried by `dc` |
| `cost_center` | string | yes | Cost centre; mandatory for `expense` postings, empty otherwise |
| `lob` | string | yes | `MOTOR`, `PROPERTY`, `COMLIAB`; set on premiums, claims and commissions |
| `accident_period` | string | yes | Accident quarter `YYYYQn` of a claim payment; empty otherwise |
| `memo` | string | | Free text (bordereau number, settlement) |

| Account | Class | Name | Use in the close |
| :-- | :-- | :-- | :-- |
| `1020` | cash | Bank | Balancing leg; trial balance only |
| `3000` | premium | Gross written premiums | Written premium per line and quarter |
| `4000` | claims | Claims paid | Paid claims per line, quarter and accident quarter |
| `6000` | expense | Salaries and social charges | Step-down input $\mathbf{g}$ |
| `6100` | expense | IT licences and cloud services | Step-down input $\mathbf{g}$ |
| `6200` | expense | Rent and facilities | Step-down input $\mathbf{g}$ |
| `6300` | expense | Professional and legal fees | Step-down input $\mathbf{g}$ |
| `6400` | expense | Broker commissions | Step-down input (cost centre `DISTRIBUTION`); also the B65(e) allocation key and the Local GAAP DAC base |
| `6500` | expense | Other administrative expenses | Step-down input $\mathbf{g}$ |

**Validation.** Every `expense` posting must name one of the ten cost centres in `assumptions.COST_CENTERS`, otherwise
`TrialBalanceError` is raised (CTL-01). For each quarter, debits must equal credits within the CHF tolerance.

## A.2 `cost_center_drivers.csv` – allocation drivers

One row per quarter, stage, sender and receiver.

| Column | Type | Required | Description |
| :-- | :-- | :-- | :-- |
| `quarter` | string | yes | Ledger quarter |
| `stage` | enum | yes | `step_down` (matrix $\mathbf{W}$), `classification` (matrix $\mathbf{B}$), `lob_allocation` (bucket to line keys) |
| `sender` | string | yes | Sending cost centre (`step_down`, `classification`) or IFRS 17 bucket (`lob_allocation`) |
| `receiver` | string | yes | Receiving cost centre, IFRS 17 bucket or line of business |
| `driver` | string | yes | Driver name: `square_metres`, `headcount`, `service_tickets`, `matter_hours`, `analyst_hours`, `functional_activity_share`, `policies_and_open_claims`, `gross_written_premium`, `invested_reserves` |
| `units` | decimal | yes | Driver units; normalised per sender, so only proportions matter |

**Rules enforced downstream.** A `step_down` sender may only send to centres after it in the step-down order
(CTL-02 rejects any weight on or above the diagonal of $\mathbf{W}$). Every sender's weights, across `step_down` and
`classification`, must sum to one (CTL-02). The `B65_ACQ` bucket has no `lob_allocation` rows: it is allocated on the
commissions in the GL.

## A.3 `claims_triangles.csv` – paid and incurred triangles

| Column | Type | Required | Description |
| :-- | :-- | :-- | :-- |
| `lob` | string | yes | Line of business |
| `granularity` | enum | yes | `annual` (historical accident years) or `quarterly` (ledger accident quarters) |
| `accident_period` | string | yes | Accident year `YYYY` or accident quarter `YYYYQn` |
| `development_period` | integer | yes | Development year or quarter, starting at 1 |
| `paid_cum` | decimal | yes | Cumulative paid claims |
| `incurred_cum` | decimal | yes | Cumulative paid plus case reserves |

The valuation fits Chain-Ladder and Mack on the `annual` paid triangle (ten accident years before the ledger window,
upper-left triangle only). The `quarterly` rows record the development of the ledger accident quarters for review;
the paid amounts in them reconcile to the claims postings of account `4000`.

## A.4 `snb_yield_curves.csv` – discount curves

A synthetic CHF curve in the style of a central-bank risk-free spot curve, not published SNB data.

| Column | Type | Required | Description |
| :-- | :-- | :-- | :-- |
| `quarter` | string | yes | Valuation quarter |
| `valuation_date` | date | | Quarter end date |
| `tenor_years` | decimal | yes | Tenor in years |
| `rf_spot` | decimal | yes | Risk-free spot rate, annual compounding |
| `illiquidity_adj` | decimal | yes | Illiquidity adjustment added to the risk-free rate (bottom-up approach, IFRS 17.B80) |
| `discount_rate` | decimal | yes | `rf_spot + illiquidity_adj`, the rate used for discounting |

Rates between tenors are interpolated linearly. Run-off quarters after the ledger window use the last curve. CTL-05
checks that the resulting discount factors are in $(0, 1]$ and decrease with tenor.

## A.5 Outputs

`python -m prism_pc.bridge_reconciler` writes to `outputs/` (not committed; uploaded as a CI artefact):

| File | Content |
| :-- | :-- |
| `cr_bridge_q1_q4.csv` | One row per line (and `TOTAL`) and period (four quarters and the full year): both Combined Ratios, the five walk steps as ratios and the four CHF numerator steps |
| `dual_ledger_projection.csv` | The full valuation ledger, `t = 1 … HORIZON`, every column listed in `pc_valuation.AMOUNT_COLUMNS` |
| `audit_pack.json` | Seed, tolerance, SHA-256 of each input file, every control result, Chain-Ladder factors and Mack CoV, the bridge |
| `audit_pack.md` | Human-readable version of the same |
