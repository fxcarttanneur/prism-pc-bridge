"""Shared, frozen assumptions for the CHF 500M synthetic Swiss P&C insurer.

Everything numeric that both the generator and the valuation need lives here so that
the synthetic data and the close engine can never drift apart. All monetary values are CHF.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SEED: int = 42
"""Single RNG seed, so every synthetic dataset is reproducible."""

YEAR: int = 2026
"""Reporting year (the Q1–Q4 close)."""
BACK_BOOK: bool = True
"""Model the 2025 underwriting year too, so that 2026 opens with in-force premium, DAC/IACF and
reserves (a going concern). 2025 is ledger history only: it is closed and controlled but not reported."""
LEDGER_YEARS: tuple[int, ...] = (YEAR - 1, YEAR) if BACK_BOOK else (YEAR,)
PERIODS: tuple[str, ...] = tuple(f"{y}Q{q}" for y in LEDGER_YEARS for q in range(1, 5))
"""Every ledger quarter in the GL, t = 1..N_PERIODS."""
_QEND = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}
PERIOD_END: dict[str, str] = {p: f"{p[:4]}-{_QEND[int(p[-1])]}" for p in PERIODS}
N_PERIODS: int = len(PERIODS)
REPORTING_PERIODS: tuple[str, ...] = PERIODS[-4:]
FIRST_REPORTING_T: int = N_PERIODS - 3
SHOCK_PERIOD: str = f"{YEAR}Q3"
"""Quarter of the IT / Claims cost-centre inflation shock."""
COVERAGE_QUARTERS: int = 4
"""Annual policies: coverage period of 12 months (IFRS 17.53(b) eligibility)."""
DEV_QUARTERS: int = 40
"""Claims fully settled within 10 development years."""
LAST_ACCIDENT_QUARTER: int = N_PERIODS + COVERAGE_QUARTERS - 1
HORIZON: int = LAST_ACCIDENT_QUARTER + DEV_QUARTERS
"""Quarter index of full run-off (t = 1..HORIZON)."""

TOL_CHF: float = 1e-6
TOL_RATIO: float = 1e-6
RA_CONFIDENCE: float = 0.75
"""Risk Adjustment confidence level disclosed under IFRS 17.119."""
RUNOFF_TRAILING_QUARTERS: int = 4
"""Trailing window for run-off expense run-rates and LRC expense assumptions."""
PAA_LRC_VARIABILITY_THRESHOLD: float = 0.05
"""CTL-04 fallback test (IFRS 17.53(a)): max relative PAA vs GMM-proxy LRC difference."""

# --------------------------------------------------------------------------------------
# Lines of business
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LineOfBusiness:
    """Static description of one line of business.

    Attributes:
        code: Short code used in every dataset.
        name: Display name.
        gwp_annual: Gross written premium for 2026.
        written_split: Share of annual GWP written at the start of Q1..Q4.
        elr: A priori expected loss ratio on insurance revenue (Bornhuetter-Ferguson prior).
        commission_rate: Broker commission as a share of GWP.
        true_cum_paid: "True" cumulative paid pattern at the end of development years 1..10
            (used by the generator only; the valuation re-estimates it by Chain-Ladder).
        risk_season: Expected risk release by calendar quarter Q1..Q4 (IFRS 17.B126(b)).
        iacf_expensed: True when the PAA option of IFRS 17.59(a) to expense insurance
            acquisition cash flows immediately is elected.
        hist_noise: Log-normal sigma on historical paid increments.
    """

    code: str
    name: str
    gwp_annual: float
    written_split: tuple[float, float, float, float]
    elr: float
    commission_rate: float
    true_cum_paid: tuple[float, ...]
    risk_season: tuple[float, float, float, float]
    iacf_expensed: bool
    hist_noise: float


LINES: tuple[LineOfBusiness, ...] = (
    LineOfBusiness(
        code="MOTOR",
        name="Motor Liability",
        gwp_annual=220_000_000.0,
        written_split=(0.40, 0.20, 0.20, 0.20),
        elr=0.660,
        commission_rate=0.10,
        true_cum_paid=(0.40, 0.65, 0.78, 0.86, 0.91, 0.94, 0.965, 0.98, 0.99, 1.00),
        risk_season=(0.25, 0.25, 0.25, 0.25),
        iacf_expensed=False,
        hist_noise=0.04,
    ),
    LineOfBusiness(
        code="PROPERTY",
        name="Property",
        gwp_annual=180_000_000.0,
        written_split=(0.30, 0.25, 0.25, 0.20),
        elr=0.580,
        commission_rate=0.15,
        true_cum_paid=(0.75, 0.93, 0.98, 0.995, 1.00, 1.00, 1.00, 1.00, 1.00, 1.00),
        risk_season=(0.23, 0.29, 0.26, 0.22),
        iacf_expensed=True,
        hist_noise=0.06,
    ),
    LineOfBusiness(
        code="COMLIAB",
        name="Commercial Liability",
        gwp_annual=100_000_000.0,
        written_split=(0.45, 0.20, 0.15, 0.20),
        elr=0.720,
        commission_rate=0.14,
        true_cum_paid=(0.10, 0.25, 0.42, 0.57, 0.70, 0.80, 0.88, 0.94, 0.98, 1.00),
        risk_season=(0.25, 0.25, 0.25, 0.25),
        iacf_expensed=False,
        hist_noise=0.08,
    ),
)
LOB_CODES: tuple[str, ...] = tuple(lob.code for lob in LINES)
LOB_BY_CODE: dict[str, LineOfBusiness] = {lob.code: lob for lob in LINES}

HIST_ACCIDENT_YEARS: tuple[int, ...] = tuple(range(LEDGER_YEARS[0] - 10, LEDGER_YEARS[0]))
"""Ten accident years of history, valued at the start of the ledger window."""
HIST_PREMIUM_GROWTH: float = 0.02
HIST_ULT_NOISE: float = 0.04
CASE_RESERVE_ADEQUACY: float = 0.90

# --------------------------------------------------------------------------------------
# Expenses: cost centres, step-down and IFRS 17 buckets
# --------------------------------------------------------------------------------------

SUPPORT_CENTERS: tuple[str, ...] = ("FACILITIES", "HR", "IT", "LEGAL", "ACTUARIAL")
"""Support pools in step-down order (each allocates only to pools after it)."""
OPERATIONAL_CENTERS: tuple[str, ...] = ("CLAIMS", "DISTRIBUTION", "OPERATIONS", "INVESTMENTS", "CORPORATE")
COST_CENTERS: tuple[str, ...] = SUPPORT_CENTERS + OPERATIONAL_CENTERS

BUCKETS: tuple[str, ...] = ("B65_ACQ", "B65_MAINT", "B66_OVERHEAD", "INVESTMENT")
"""IFRS 17 functional buckets: B65(e) acquisition, B65 maintenance/claims handling,
B66(d) non-attributable overhead, and investment management expenses."""

EXPENSE_ACCOUNTS: dict[str, str] = {
    "6000": "Salaries and social charges",
    "6100": "IT licences and cloud services",
    "6200": "Rent and facilities",
    "6300": "Professional and legal fees",
    "6400": "Broker commissions",
    "6500": "Other administrative expenses",
}
COMMISSION_ACCOUNT: str = "6400"
PREMIUM_ACCOUNT: str = "3000"
CLAIMS_ACCOUNT: str = "4000"
CASH_ACCOUNT: str = "1020"

BASE_DIRECT_COST: dict[str, float] = {
    "FACILITIES": 1_800_000.0,
    "HR": 1_200_000.0,
    "IT": 3_600_000.0,
    "LEGAL": 800_000.0,
    "ACTUARIAL": 1_600_000.0,
    "CLAIMS": 5_000_000.0,
    "DISTRIBUTION": 2_200_000.0,
    "OPERATIONS": 2_400_000.0,
    "INVESTMENTS": 1_200_000.0,
    "CORPORATE": 1_400_000.0,
}
"""Quarterly direct (non-commission) cost per centre at full 2026 scale, before shocks."""

Q3_COST_SHOCK: dict[str, float] = {"IT": 1.45, "CLAIMS": 1.60}
"""Q3 IT / Claims cost-centre inflation shock."""
Q3_COMLIAB_DRIVER_SHOCK: float = 3.0
"""Multiplier on Commercial Liability maintenance/claims drivers in Q3 (the shock lands on CL)."""

STEP_DOWN_UNITS: dict[str, dict[str, float]] = {
    "FACILITIES": {"HR": 6, "IT": 14, "LEGAL": 4, "ACTUARIAL": 8, "CLAIMS": 22, "DISTRIBUTION": 14,
                   "OPERATIONS": 18, "INVESTMENTS": 4, "CORPORATE": 10},
    "HR": {"IT": 12, "LEGAL": 5, "ACTUARIAL": 10, "CLAIMS": 28, "DISTRIBUTION": 18, "OPERATIONS": 17,
           "INVESTMENTS": 4, "CORPORATE": 6},
    "IT": {"LEGAL": 3, "ACTUARIAL": 15, "CLAIMS": 32, "DISTRIBUTION": 15, "OPERATIONS": 28,
           "INVESTMENTS": 4, "CORPORATE": 3},
    "LEGAL": {"ACTUARIAL": 5, "CLAIMS": 40, "DISTRIBUTION": 20, "OPERATIONS": 15, "INVESTMENTS": 5,
              "CORPORATE": 15},
    "ACTUARIAL": {"CLAIMS": 35, "DISTRIBUTION": 20, "OPERATIONS": 30, "CORPORATE": 15},
}
STEP_DOWN_DRIVER: dict[str, str] = {
    "FACILITIES": "square_metres",
    "HR": "headcount",
    "IT": "service_tickets",
    "LEGAL": "matter_hours",
    "ACTUARIAL": "analyst_hours",
}

CLASSIFICATION_UNITS: dict[str, dict[str, float]] = {
    "CLAIMS": {"B65_MAINT": 100},
    "DISTRIBUTION": {"B65_ACQ": 100},
    "OPERATIONS": {"B65_MAINT": 70, "B65_ACQ": 30},
    "INVESTMENTS": {"INVESTMENT": 100},
    "CORPORATE": {"B66_OVERHEAD": 100},
}

LOB_DRIVER_UNITS: dict[str, dict[str, float]] = {
    "B65_MAINT": {"MOTOR": 52, "PROPERTY": 33, "COMLIAB": 15},
    "B66_OVERHEAD": {"MOTOR": 44, "PROPERTY": 36, "COMLIAB": 20},
    "INVESTMENT": {"MOTOR": 40, "PROPERTY": 15, "COMLIAB": 45},
}
LOB_DRIVER_NAME: dict[str, str] = {
    "B65_MAINT": "policies_and_open_claims",
    "B66_OVERHEAD": "gross_written_premium",
    "INVESTMENT": "invested_reserves",
}

# --------------------------------------------------------------------------------------
# Yield curves
# --------------------------------------------------------------------------------------

CURVE_TENORS: tuple[float, ...] = (0.25, 0.5, 1, 2, 3, 4, 5, 7, 10, 15, 20, 30)
BASE_RF_SPOT: tuple[float, ...] = (0.0040, 0.0045, 0.0052, 0.0063, 0.0072, 0.0080, 0.0087,
                                   0.0098, 0.0110, 0.0121, 0.0127, 0.0130)
_SHIFTS_2025 = (0.0010, 0.0005, 0.0, -0.0005)
_SHIFTS_2026 = (0.0, 0.0005, 0.0010, -0.0045)
CURVE_SHIFT: dict[str, float] = {
    p: (_SHIFTS_2026 if p.startswith(str(YEAR)) else _SHIFTS_2025)[int(p[-1]) - 1] for p in PERIODS
}
"""Parallel shifts on the base curve; 2026Q4 is the yield-curve drop."""
ILLIQUIDITY_ADJ: float = 0.0010


# --------------------------------------------------------------------------------------
# Shared helpers
# --------------------------------------------------------------------------------------


def revenue_weights(lob: LineOfBusiness, cohort: int) -> dict[int, float]:
    """Expected risk release of a cohort written at the start of quarter ``cohort``.

    Returns quarter index -> share of premium. Each cohort covers four consecutive quarters,
    i.e. one of each calendar season, so the weights sum to exactly 1 (IFRS 17.B126).
    """
    quarters = range(cohort, cohort + COVERAGE_QUARTERS)
    raw = {q: lob.risk_season[(q - 1) % 4] for q in quarters}
    total = sum(raw.values())
    return {q: w / total for q, w in raw.items()}


def lgaap_earning_weights(cohort: int) -> dict[int, float]:
    """Local GAAP pro-rata temporis earning (Swiss statutory accounts, unearned premium reserve)."""
    return {q: 1.0 / COVERAGE_QUARTERS for q in range(cohort, cohort + COVERAGE_QUARTERS)}


def quarterly_pattern_from_annual(cum_annual: np.ndarray, n_quarters: int = DEV_QUARTERS) -> np.ndarray:
    """Convert an accident-year cumulative paid pattern into an accident-quarter pattern.

    Development year ``k`` of an accident year corresponds on average to ``k - 0.5`` years since
    occurrence; development quarter ``d`` (0 = quarter of occurrence) corresponds to ``(d+0.5)/4``.
    The cumulative pattern is interpolated linearly with F(0) = 0 and the incremental pattern is
    returned (it sums to 1).
    """
    cum = np.clip(np.asarray(cum_annual, dtype=float), 0.0, 1.0)
    cum = np.maximum.accumulate(cum)
    cum[-1] = 1.0
    ages = np.concatenate([[0.0], np.arange(1, len(cum) + 1) - 0.5])
    values = np.concatenate([[0.0], cum])
    q_ages = (np.arange(n_quarters) + 0.5) / 4.0
    g = np.interp(q_ages, ages, values)
    g[-1] = 1.0
    g = np.maximum.accumulate(g)
    return np.diff(np.concatenate([[0.0], g]))


def curve_for_period(period: str) -> np.ndarray:
    """Risk-free spot curve (annual compounding) for one valuation date."""
    return np.asarray(BASE_RF_SPOT) + CURVE_SHIFT[period]


def period_gwp(lob: LineOfBusiness, year: int) -> float:
    """Annual GWP of an underwriting year (2025 back-book grows into the 2026 plan)."""
    return lob.gwp_annual / (1.0 + HIST_PREMIUM_GROWTH) ** (YEAR - year)
