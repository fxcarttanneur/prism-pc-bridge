"""P&C valuation under both ledgers: PAA LRC, Chain-Ladder/Mack LIC, IFIE, Risk Adjustment, Loss Component.

Measurement summary (one group per line of business and 2026 annual cohort, IFRS 17.16/22):

* **Insurance revenue** – expected premium receipts allocated on the expected pattern of release of
  risk (IFRS 17.B126(b)); Local GAAP earns pro rata temporis. The difference is ``delta_rev``.
* **LRC (PAA)** – premiums received less revenue recognised less insurance acquisition cash flows
  (IACF) plus IACF amortisation (IFRS 17.55). Property elects to expense IACF when incurred
  (IFRS 17.59(a)); Motor and Commercial Liability defer and amortise them (IFRS 17.28A, B125).
* **LIC** – Bornhuetter-Ferguson reserves on a payment pattern estimated by volume-weighted
  Chain-Ladder on the historical paid triangle, discounted on the current CHF curve plus an
  illiquidity premium (IFRS 17.36, B72–B85). LIC is not left undiscounted (IFRS 17.59(b) not elected).
* **IFIE** – unwind of discount plus effect of changes in discount rates on the LIC, presented in
  profit or loss (IFRS 17.87, 88(a)).
* **Risk Adjustment** – Mack coefficient of variation × z(75 %) × discounted LIC (IFRS 17.37, B86–B92);
  its change is presented entirely in the insurance service result (IFRS 17.81).
* **Loss Component** – PAA onerous test (IFRS 17.57–58): LC = max(0, FCF of remaining coverage − LRC).
* **Local GAAP** (Swiss CO / FINMA-RS 2008/44) – undiscounted nominal claims reserves, commissions
  deferred as DAC and amortised pro rata, all other expenses incurred.
* **Run-off expenses** – after the last ledger quarter the book writes no new business but keeps
  incurring policy administration (on remaining coverage), claims handling (on claim payments),
  overhead and investment management, projected at trailing-twelve-month run-rates. Both ledgers
  recognise them when incurred.

Investment management expenses are reported in the investment result under both ledgers and are
therefore outside both combined ratios.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.stats import norm

from prism_pc import assumptions as A
from prism_pc.expense_adapter import QuarterAttribution
from prism_pc.ingestion import InputData

AMOUNT_COLUMNS: tuple[str, ...] = (
    "gwp", "p_earned", "isr_rev", "delta_rev", "paid", "lic_undisc", "L_lgaap", "lic_disc", "C_inc_disc",
    "ifie_exp", "ifie", "ra", "delta_ra", "lc", "delta_lc", "fcf_lrc", "upr", "iacf_asset", "lrc", "dac_asset",
    "commissions", "acq_incurred", "E_claims_handling", "E_b65_maint", "E_b66", "E_invest", "E_b65_acq", "E_lgaap_maint",
    "E_lgaap_dac", "ise", "isr", "uw_result_lgaap", "ifrs_result_ex_b66",
)


# --------------------------------------------------------------------------------------
# Chain-Ladder / Mack
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ChainLadderFit:
    """Volume-weighted Chain-Ladder with Mack (1993) standard error."""

    lob: str
    ldf: np.ndarray
    cum_pattern: np.ndarray
    reserve: float
    mack_se: float

    @property
    def cov(self) -> float:
        return self.mack_se / self.reserve if self.reserve > 0 else 0.0


def triangle_matrix(triangles: pd.DataFrame, lob: str) -> np.ndarray:
    """Cumulative annual paid triangle (accident years × development years, NaN below the diagonal)."""
    sub = triangles[(triangles["lob"] == lob) & (triangles["granularity"] == "annual")]
    mat = sub.pivot_table(index="accident_period", columns="development_period", values="paid_cum", aggfunc="sum")
    return mat.sort_index().sort_index(axis=1).to_numpy(dtype=float)


def fit_chain_ladder(tri: np.ndarray, lob: str = "") -> ChainLadderFit:
    """Fit Chain-Ladder LDFs and Mack's mean squared error of the total reserve."""
    n_ay, n_dev = tri.shape
    f = np.ones(n_dev - 1)
    sigma2 = np.zeros(n_dev - 1)
    s_k = np.zeros(n_dev - 1)
    for k in range(n_dev - 1):
        mask = ~np.isnan(tri[:, k]) & ~np.isnan(tri[:, k + 1])
        c0, c1 = tri[mask, k], tri[mask, k + 1]
        s_k[k] = c0.sum()
        f[k] = c1.sum() / c0.sum()
        if mask.sum() > 1:
            sigma2[k] = float(np.sum(c0 * (c1 / c0 - f[k]) ** 2) / (mask.sum() - 1))
        else:
            sigma2[k] = np.nan
    for k in range(n_dev - 1):  # Mack's extrapolation for the last factor(s)
        if np.isnan(sigma2[k]):
            a, b = sigma2[k - 2], sigma2[k - 1]
            sigma2[k] = min(b * b / a if a > 0 else 0.0, a, b)

    proj = tri.copy()
    last_obs = np.array([np.max(np.where(~np.isnan(row))[0]) for row in tri])
    for i in range(n_ay):
        for k in range(last_obs[i], n_dev - 1):
            proj[i, k + 1] = proj[i, k] * f[k]
    ult = proj[:, -1]
    latest = np.array([tri[i, last_obs[i]] for i in range(n_ay)])
    reserve = float(np.sum(ult - latest))

    mse = 0.0
    for i in range(n_ay):
        ks = range(last_obs[i], n_dev - 1)
        term = sum(sigma2[k] / f[k] ** 2 * (1.0 / proj[i, k] + 1.0 / s_k[k]) for k in ks)
        mse += ult[i] ** 2 * term
        younger = sum(ult[j] for j in range(n_ay) if last_obs[j] < last_obs[i])
        mse += 2.0 * ult[i] * younger * sum(sigma2[k] / f[k] ** 2 / s_k[k] for k in ks)
    cum = np.ones(n_dev)
    for k in range(n_dev - 2, -1, -1):
        cum[k] = cum[k + 1] / f[k]
    return ChainLadderFit(lob, f, cum, reserve, float(np.sqrt(mse)))


# --------------------------------------------------------------------------------------
# Discounting
# --------------------------------------------------------------------------------------


class DiscountCurves:
    """Quarterly discount factors from the SNB-style spot curves (annual compounding)."""

    def __init__(self, curves: pd.DataFrame) -> None:
        self._rates: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for q, grp in curves.groupby("quarter"):
            grp = grp.sort_values("tenor_years")
            self._rates[str(q)] = (grp["tenor_years"].to_numpy(float), grp["discount_rate"].to_numpy(float))

    @staticmethod
    def quarter_for(t: int) -> str:
        """Valuation curve at quarter index t (run-off quarters keep the last observed curve)."""
        return A.PERIODS[min(max(t, 1), A.N_PERIODS) - 1]

    def df(self, t: int, n_quarters: np.ndarray | int) -> np.ndarray:
        tenors, rates = self._rates[self.quarter_for(t)]
        n = np.asarray(n_quarters, dtype=float)
        r = np.interp(n / 4.0, tenors, rates)
        return (1.0 + r) ** (-n / 4.0)


# --------------------------------------------------------------------------------------
# Projection per line of business
# --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RunOffRatios:
    """Expense run-rates used to project run-off expenses and the LRC fulfilment cash flows."""

    admin_per_revenue: float
    claims_handling_per_claim: float
    """Claims handling cost per CHF of nominal claims incurred; spent as the claims are paid."""
    overhead_per_maint: float
    investment_per_lic: float


def claims_handling_share(qa: QuarterAttribution) -> float:
    """Share of the B65 maintenance bucket that comes from the Claims pool (claims handling, B65(d))."""
    m = A.BUCKETS.index("B65_MAINT")
    c = A.COST_CENTERS.index("CLAIMS")
    return float(qa.B[m, c] * qa.x[c] / qa.e[m]) if qa.e[m] else 0.0


@dataclass
class LobProjection:
    lob: str
    frame: pd.DataFrame
    cohorts: pd.DataFrame
    pattern: np.ndarray
    fit: ChainLadderFit


@dataclass
class ValuationResult:
    """Full-horizon dual-ledger projection (t = 1..HORIZON) for every LoB plus TOTAL."""

    ledger: pd.DataFrame
    cohorts: pd.DataFrame
    fits: dict[str, ChainLadderFit]
    patterns: dict[str, np.ndarray]
    curves: DiscountCurves = field(repr=False)

    def lob(self, code: str) -> pd.DataFrame:
        return self.ledger[self.ledger["lob"] == code].set_index("t")


def period_label(t: int) -> str:
    return A.PERIODS[t - 1] if t <= A.N_PERIODS else f"RO{t:02d}"


def _project_lob(lob: A.LineOfBusiness, data: InputData, attribution: dict[str, QuarterAttribution],
                 curves: DiscountCurves, z: float) -> LobProjection:
    H = A.HORIZON
    T = np.arange(H + 1)  # index 0 = opening balance
    gl = data.gl
    fit = fit_chain_ladder(triangle_matrix(data.triangles, lob.code), lob.code)
    p = A.quarterly_pattern_from_annual(fit.cum_pattern)
    G = np.cumsum(p)
    D = len(p)

    def cum_g(d: int) -> float:
        return 0.0 if d < 0 else (1.0 if d >= D else float(G[d]))

    def inc_p(d: int) -> float:
        return float(p[d]) if 0 <= d < D else 0.0

    prem = gl[(gl["account"] == A.PREMIUM_ACCOUNT) & (gl["lob"] == lob.code)]
    written = {t: float(prem.loc[prem["quarter"] == q, "amount_chf"].sum()) for t, q in enumerate(A.PERIODS, 1)}
    rw = {c: A.revenue_weights(lob, c) for c in written}
    ew = {c: A.lgaap_earning_weights(c) for c in written}

    def series(fn) -> np.ndarray:
        return np.array([fn(t) if t >= 1 else 0.0 for t in T])

    gwp = series(lambda t: written.get(t, 0.0))
    isr_rev = series(lambda t: sum(written[c] * rw[c].get(t, 0.0) for c in written))
    p_earned = series(lambda t: sum(written[c] * ew[c].get(t, 0.0) for c in written))

    def unearned(weights: dict[int, dict[int, float]], amounts: dict[int, float], t: int) -> float:
        return sum(amounts[c] * (1.0 - sum(w for q, w in weights[c].items() if q <= t)) for c in amounts if c <= t)

    # ---- claims ----------------------------------------------------------------------
    U = {a: lob.elr * isr_rev[a] for a in range(1, A.LAST_ACCIDENT_QUARTER + 1)}
    paid_gl = gl[(gl["account"] == A.CLAIMS_ACCOUNT) & (gl["lob"] == lob.code)]
    paid_act: dict[tuple[int, int], float] = {}
    for t, q in enumerate(A.PERIODS, 1):
        rows = paid_gl[paid_gl["quarter"] == q]
        for ap, amt in rows.groupby("accident_period")["amount_chf"].sum().items():
            paid_act[(A.PERIODS.index(str(ap)) + 1, t)] = float(amt)

    def paid_in(t: int) -> float:
        if t <= A.N_PERIODS:
            return sum(v for (a, s), v in paid_act.items() if s == t)
        return sum(U[a] * inc_p(t - a) for a in U if a <= t)

    def cf_expected(t: int) -> dict[int, float]:
        """Expected future payments at valuation date t (s > t)."""
        flows: dict[int, float] = {}
        for a in U:
            if a > t:
                continue
            for s in range(t + 1, a + D):
                flows[s] = flows.get(s, 0.0) + U[a] * inc_p(s - a)
        return flows

    paid = series(paid_in)
    lic_undisc = series(lambda t: sum((1.0 - cum_g(t - a)) * U[a] for a in U if a <= t))
    L_lgaap = paid + np.diff(np.concatenate([[0.0], lic_undisc]))

    lic_disc = np.zeros(H + 1)
    ifie_exp = np.zeros(H + 1)
    prev_flows: dict[int, float] = {}
    for t in range(1, H + 1):
        flows = cf_expected(t)
        if flows:
            s = np.array(sorted(flows))
            lic_disc[t] = float(np.sum(np.array([flows[k] for k in s]) * curves.df(t, s - t)))
        if prev_flows:
            s = np.array([k for k in sorted(prev_flows) if k >= t])
            if len(s):
                ifie_exp[t] = float(np.sum(np.array([prev_flows[k] for k in s]) * curves.df(t, s - t))) - lic_disc[t - 1]
            else:
                ifie_exp[t] = -lic_disc[t - 1]
        prev_flows = flows
    C_inc_disc = paid + np.diff(np.concatenate([[0.0], lic_disc])) - ifie_exp
    ra = z * fit.cov * lic_disc
    delta_ra = np.diff(np.concatenate([[0.0], ra]))

    # ---- expenses ---------------------------------------------------------------------
    def exp_series(bucket: str) -> np.ndarray:
        return series(lambda t: float(attribution[A.PERIODS[t - 1]].by_lob.loc[bucket, lob.code]) if t <= A.N_PERIODS else 0.0)

    acq = exp_series("B65_ACQ")
    maint = exp_series("B65_MAINT")
    b66 = exp_series("B66_OVERHEAD")
    invest = exp_series("INVESTMENT")
    ch_share = series(lambda t: claims_handling_share(attribution[A.PERIODS[t - 1]]) if t <= A.N_PERIODS else 0.0)
    claims_handling = maint * ch_share
    admin = maint - claims_handling

    def ratios(tt: int) -> RunOffRatios:
        """Trailing-twelve-month expense run-rates observed at ledger quarter ``tt``."""
        w = slice(max(1, tt - A.RUNOFF_TRAILING_QUARTERS + 1), tt + 1)
        lic_avg = lic_disc[max(0, w.start - 1):w.stop - 1].sum()

        def safe(num: float, den: float) -> float:
            return num / den if den else 0.0

        return RunOffRatios(
            admin_per_revenue=safe(admin[w].sum(), isr_rev[w].sum()),
            claims_handling_per_claim=safe(claims_handling[w].sum(), L_lgaap[w].sum()),
            overhead_per_maint=safe(b66[w].sum(), maint[w].sum()),
            investment_per_lic=safe(invest[w].sum(), lic_avg),
        )

    # Run-off expenses (no new business after the ledger window): policy administration follows the
    # remaining coverage, claims handling (ULAE, IFRS 17.B65(d)) is budgeted per CHF of claims
    # incurred and spent as those claims are paid, overhead
    # follows maintenance, investment management follows the invested LIC balance.
    r_end = ratios(A.N_PERIODS)
    for t in range(A.N_PERIODS + 1, H + 1):
        admin[t] = r_end.admin_per_revenue * isr_rev[t]
        claims_handling[t] = r_end.claims_handling_per_claim * paid[t]
        maint[t] = admin[t] + claims_handling[t]
        b66[t] = r_end.overhead_per_maint * maint[t]
        invest[t] = r_end.investment_per_lic * lic_disc[t - 1]
    comm = series(lambda t: float(attribution[A.PERIODS[t - 1]].commissions_by_lob[lob.code]) if t <= A.N_PERIODS else 0.0)
    comm_by_c = {c: comm[c] for c in written}
    acq_by_c = {c: acq[c] for c in written}

    dac_amort = series(lambda t: sum(comm_by_c[c] * ew[c].get(t, 0.0) for c in written))
    dac_asset = series(lambda t: unearned(ew, comm_by_c, t))
    E_lgaap_maint = maint + b66
    E_lgaap_dac = dac_amort + (acq - comm)

    if lob.iacf_expensed:
        E_b65_acq = acq.copy()
        iacf_asset = np.zeros(H + 1)
    else:
        E_b65_acq = series(lambda t: sum(acq_by_c[c] * rw[c].get(t, 0.0) for c in written))
        iacf_asset = series(lambda t: unearned(rw, acq_by_c, t))
    upr = series(lambda t: unearned(rw, written, t))
    lrc = upr - iacf_asset

    # ---- loss component (IFRS 17.57-58) ------------------------------------------------
    fcf_lrc = np.zeros(H + 1)
    lc = np.zeros(H + 1)
    dev = np.arange(D)
    for t in range(1, H + 1):
        tt = min(t, A.N_PERIODS)
        r = ratios(tt)
        pv_claims = pv_admin = 0.0
        for c in written:
            if c > t:
                continue
            for q, w in rw[c].items():
                if q <= t:
                    continue
                rev_q = written[c] * w
                pv_claims += lob.elr * rev_q * float(np.sum(p * curves.df(t, q - t + dev)))
                pv_admin += r.admin_per_revenue * rev_q * float(curves.df(t, q - t))
        # FCF of remaining coverage: claims + RA + claims handling on those claims + policy admin.
        fcf_lrc[t] = pv_claims * (1.0 + z * fit.cov + r.claims_handling_per_claim) + pv_admin
        lc[t] = max(0.0, fcf_lrc[t] - lrc[t])
    delta_lc = np.diff(np.concatenate([[0.0], lc]))

    ise = C_inc_disc + maint + E_b65_acq + delta_ra + delta_lc
    isr = isr_rev - ise
    ifie = -ifie_exp
    frame = pd.DataFrame({
        "lob": lob.code, "t": T, "period": ["OPEN"] + [period_label(t) for t in T[1:]],
        "gwp": gwp, "p_earned": p_earned, "isr_rev": isr_rev, "delta_rev": isr_rev - p_earned, "paid": paid,
        "lic_undisc": lic_undisc, "L_lgaap": L_lgaap, "lic_disc": lic_disc, "C_inc_disc": C_inc_disc,
        "ifie_exp": ifie_exp, "ifie": ifie, "ra": ra, "delta_ra": delta_ra, "lc": lc, "delta_lc": delta_lc,
        "fcf_lrc": fcf_lrc, "upr": upr, "iacf_asset": iacf_asset, "lrc": lrc, "dac_asset": dac_asset,
        "commissions": comm, "acq_incurred": acq, "E_claims_handling": claims_handling, "E_b65_maint": maint, "E_b66": b66, "E_invest": invest,
        "E_b65_acq": E_b65_acq, "E_lgaap_maint": E_lgaap_maint, "E_lgaap_dac": E_lgaap_dac, "ise": ise, "isr": isr,
        "uw_result_lgaap": p_earned - L_lgaap - E_lgaap_maint - E_lgaap_dac,
        "ifrs_result_ex_b66": isr + ifie - b66,
    })
    cohorts = pd.DataFrame([{
        "lob": lob.code, "cohort": A.PERIODS[c - 1], "written_quarter": c, "gwp": written[c],
        "coverage_months": 3 * len(rw[c]), "iacf_expensed": lob.iacf_expensed,
    } for c in written])
    return LobProjection(lob.code, frame[frame["t"] >= 1].reset_index(drop=True), cohorts, p, fit)


def run_valuation(data: InputData, attribution: dict[str, QuarterAttribution]) -> ValuationResult:
    """Project every LoB over the full run-off and append a TOTAL portfolio view."""
    curves = DiscountCurves(data.curves)
    z = float(norm.ppf(A.RA_CONFIDENCE))
    projections = [_project_lob(lob, data, attribution, curves, z) for lob in A.LINES]
    ledger = pd.concat([p.frame for p in projections], ignore_index=True)
    total = ledger.groupby(["t", "period"], as_index=False)[list(AMOUNT_COLUMNS)].sum()
    total.insert(0, "lob", "TOTAL")
    ledger = pd.concat([ledger, total[ledger.columns]], ignore_index=True)
    return ValuationResult(
        ledger=ledger,
        cohorts=pd.concat([p.cohorts for p in projections], ignore_index=True),
        fits={p.lob: p.fit for p in projections},
        patterns={p.lob: p.pattern for p in projections},
        curves=curves,
    )
