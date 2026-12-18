# 3. Expense attribution: the Prism-17 matrix step-down

IFRS 17 includes in the fulfilment cash flows only the costs that are directly attributable to fulfilling the contracts
of a portfolio, including an allocation of fixed and variable overheads that are themselves directly attributable
(IFRS 17.B65(l)), and excludes costs that cannot be directly attributed (IFRS 17.B66(d)). Local GAAP draws no such line.
The adapter in `src/prism_pc/expense_adapter.py` turns raw GL postings into IFRS 17 functional buckets with a single
linear map, so that the boundary is explicit, reproducible and conserving.

## 3.1 The map

For one ledger quarter,

$$\mathbf{e} = \mathbf{B}\,(\mathbf{I} - \mathbf{W})^{-1}\,\mathbf{M}\,\mathbf{g}.$$

| Object | Dimension | Built by | Content |
| :-- | :-- | :-- | :-- |
| $\mathbf{g}$ | $m$ | `mapping_matrix` | Expense per GL natural account (accounts `6000`–`6500`, commissions `6400` included) |
| $\mathbf{M}$ | $n \times m$ | `mapping_matrix` | Share of each account booked on each cost centre; column $j$ is account $j$'s split |
| $\mathbf{W}$ | $n \times n$ | `driver_matrices` | Step-down: $W_{ij}$ is the share of pool $j$'s fully loaded cost sent to pool $i$ |
| $\mathbf{B}$ | $4 \times n$ | `driver_matrices` | Classification of each operational pool into the four IFRS 17 buckets |
| $\mathbf{x} = (\mathbf{I}-\mathbf{W})^{-1}\mathbf{M}\mathbf{g}$ | $n$ | `attribute_quarter` | Fully loaded cost per centre after step-down |
| $\mathbf{e}$ | $4$ | `attribute_quarter` | Bucket totals, ordered `B65_ACQ`, `B65_MAINT`, `B66_OVERHEAD`, `INVESTMENT` |

The $n$ cost centres are five support pools, in step-down order `FACILITIES`, `HR`, `IT`, `LEGAL`, `ACTUARIAL`, followed
by five operational pools `CLAIMS`, `DISTRIBUTION`, `OPERATIONS`, `INVESTMENTS`, `CORPORATE`
(`assumptions.COST_CENTERS`).

**Stage 1 – mapping ($\mathbf{M}$).** Every expense posting must carry a valid cost centre; a posting without one raises
`TrialBalanceError` before any matrix is built. $\mathbf{M}$ is the cost-centre-by-account pivot of the postings divided
by the account totals, so each column sums to one and $\mathbf{M}\mathbf{g}$ is simply direct cost per centre. The
mapping enforces the accounting guardrail that no expense can be dropped or created at ingestion: CTL-01 checks
$\mathbf{1}^\top\mathbf{M}\mathbf{g}$ against the raw trial balance.

**Stage 2 – step-down ($\mathbf{W}$).** Support pools are reallocated to the pools after them in the ordering, on the
physical drivers in `cost_center_drivers.csv`:

| Sending pool | Driver |
| :-- | :-- |
| `FACILITIES` | square metres |
| `HR` | headcount |
| `IT` | service tickets |
| `LEGAL` | matter hours |
| `ACTUARIAL` | analyst hours |

Driver units are normalised per sending pool. Because a pool only ever sends to pools later in the ordering,
$\mathbf{W}$ is strictly lower-triangular. The step-down is therefore sequential (no reciprocal allocation), and the
fully loaded cost of each pool includes what it received from earlier support pools.

**Classification ($\mathbf{B}$).** Each operational pool is classified into the IFRS 17 buckets on functional activity
shares:

| Operational pool | Bucket(s) | IFRS 17 reference |
| :-- | :-- | :-- |
| `CLAIMS` | `B65_MAINT` (claims handling) | B65(d) |
| `DISTRIBUTION` | `B65_ACQ` | B65(e) |
| `OPERATIONS` | `B65_MAINT` (policy administration) and `B65_ACQ` (new-business processing) | B65(e), B65(i) |
| `INVESTMENTS` | `INVESTMENT` | outside the insurance service result |
| `CORPORATE` | `B66_OVERHEAD` | B66(d) |

The split of `OPERATIONS` is a functional activity share in the driver file, so a cost-centre reclassification proposal
is a change to an input file that goes through review, never a change to code.

## 3.2 Why the inverse exists and conserves cost

**Stability.** A strictly lower-triangular matrix is nilpotent: all its eigenvalues are zero, so $\rho(\mathbf{W}) = 0 < 1$
and the Neumann series terminates,

$$(\mathbf{I}-\mathbf{W})^{-1} = \sum_{k=0}^{n-1}\mathbf{W}^k .$$

With five support pools in a chain, no power above the fifth is non-zero. The spectral radius test of CTL-02 is
nevertheless computed from the eigenvalues, so that a future reciprocal allocation (a non-triangular $\mathbf{W}$) would
still be guarded: $\rho(\mathbf{W}) < 1$ is exactly the condition under which the Neumann series converges and
$\mathbf{I}-\mathbf{W}$ is invertible with a non-negative inverse. CTL-02 also rejects any non-zero weight on or above the
diagonal, so the current design cannot drift into a reciprocal one unnoticed. The code calls `numpy.linalg.solve` on
$(\mathbf{I}-\mathbf{W})\,\mathbf{x} = \mathbf{M}\mathbf{g}$ rather than forming the inverse, and only after CTL-02 has passed.

**Conservation.** Let $\mathbf{1}$ be a vector of ones. CTL-02 asserts that every pool's outgoing weights sum to one,
$\mathbf{1}^\top(\mathbf{W} + \mathbf{B}) = \mathbf{1}^\top$ (support pools allocate everything through $\mathbf{W}$,
operational pools classify everything through $\mathbf{B}$). Then $\mathbf{1}^\top\mathbf{B} = \mathbf{1}^\top(\mathbf{I}-\mathbf{W})$, so

$$\mathbf{1}^\top\mathbf{e} = \mathbf{1}^\top\mathbf{B}(\mathbf{I}-\mathbf{W})^{-1}\mathbf{M}\mathbf{g} = \mathbf{1}^\top\mathbf{M}\mathbf{g} = \mathbf{1}^\top\mathbf{g},$$

the last step because every column of $\mathbf{M}$ sums to one. The total of the four buckets equals the GL expense
total, which is what CTL-03 checks numerically.

The table below shows, for the first reported quarter, where one franc of direct cost booked on each pool ends up after
the step-down, i.e. the columns of $\mathbf{B}(\mathbf{I}-\mathbf{W})^{-1}$. Every row sums to one.

<!-- BEGIN GENERATED: step-down-shares -->
| 2026Q1 pool | B65_ACQ | B65_MAINT | B66_OVERHEAD | INVESTMENT |
| :-- | --: | --: | --: | --: |
| FACILITIES | 28.3 % | 53.1 % | 13.5 % | 5.1 % |
| HR | 30.7 % | 55.7 % | 8.8 % | 4.8 % |
| IT | 29.1 % | 60.8 % | 5.7 % | 4.4 % |
| LEGAL | 26.1 % | 53.5 % | 15.4 % | 5.0 % |
| ACTUARIAL | 28.2 % | 56.8 % | 15.0 % | 0.0 % |
| CLAIMS | 0.0 % | 100.0 % | 0.0 % | 0.0 % |
| DISTRIBUTION | 100.0 % | 0.0 % | 0.0 % | 0.0 % |
| OPERATIONS | 30.0 % | 70.0 % | 0.0 % | 0.0 % |
| INVESTMENTS | 0.0 % | 0.0 % | 0.0 % | 100.0 % |
| CORPORATE | 0.0 % | 0.0 % | 100.0 % | 0.0 % |
<!-- END GENERATED: step-down-shares -->

## 3.3 Allocation to lines of business

Buckets are allocated to lines of business with keys that follow the economics of each bucket (`lob_shares`):

| Bucket | Allocation key |
| :-- | :-- |
| `B65_ACQ` | Commissions booked per line in the GL (account `6400`), so acquisition cost follows the business that generated it |
| `B65_MAINT` | Policies and open claims |
| `B66_OVERHEAD` | Gross written premium |
| `INVESTMENT` | Invested reserves |

Each key is normalised to one, and CTL-03 checks that the line-of-business allocation of every bucket adds back to the
bucket.

The maintenance bucket is further split, for each line, into **claims handling** (the part that comes from the `CLAIMS`
pool, `claims_handling_share`) and **policy administration** (the rest). The split matters for the valuation: claims
handling is a cost of settling claims and follows claim payments in run-off (an unallocated loss adjustment expense,
IFRS 17.B65(d)), whereas policy administration follows the remaining coverage (chapter 4).

FY2026 bucket totals by line (the bottom-right figure equals the GL expense total):

<!-- BEGIN GENERATED: expense-buckets -->
| FY2026, CHF m | MOTOR | PROPERTY | COMLIAB | Total |
| :-- | --: | --: | --: | --: |
| B65_ACQ | 29.75 | 37.02 | 18.78 | 85.55 |
| B65_MAINT | 24.97 | 15.52 | 10.72 | 51.21 |
| B66_OVERHEAD | 4.14 | 3.33 | 1.88 | 9.34 |
| INVESTMENT | 2.51 | 0.94 | 2.78 | 6.23 |
| **Total = GL expense** | 61.37 | 56.80 | 34.16 | **152.33** |
<!-- END GENERATED: expense-buckets -->

## 3.4 How the buckets enter each ledger

| Bucket | Local GAAP | IFRS 17 (PAA) |
| :-- | :-- | :-- |
| `B65_ACQ` | Commissions deferred as DAC and amortised pro rata; other acquisition costs expensed when incurred | IACF asset amortised on the revenue pattern (IFRS 17.28A, B125), or expensed when incurred if IFRS 17.59(a) is elected (Property) |
| `B65_MAINT` | Expensed, inside the Combined Ratio | Expensed, inside insurance service expenses (IFRS 17.84, 103(b)) |
| `B66_OVERHEAD` | Expensed, inside the Combined Ratio | Expensed outside the insurance service result |
| `INVESTMENT` | Investment result | Investment result |

This is the only place where the two ledgers draw the expense boundary differently. The Δ Exp step of the walk is
therefore exactly the B66 overhead over earned premium (chapter 2).

## 3.5 The Q3 shock

In the case study the Q3 direct cost of the `IT` and `CLAIMS` pools is inflated and the Commercial Liability
maintenance driver is multiplied (chapter 7). Because `IT` is a support pool, its shock is spread by $\mathbf{W}$ over
every pool after it, including `CLAIMS`; the combined effect lands in `B65_MAINT` and, through the line-of-business
driver, mostly on Commercial Liability. `tests/test_controls.py::test_q3_cost_shock_lands_on_commercial_liability`
checks that the allocated maintenance cost of that line more than doubles from Q2 to Q3.
