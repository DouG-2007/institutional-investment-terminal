"""
VALUE INVESTING FRAMEWORK V2 — AUTONOMOUS DETERMINISTIC ENGINE
================================================================================
100% autonomous market-data-driven implementation of Value Investing Framework V2
with ZERO external spreadsheets (no third-party workbook URLs or files), relying exclusively
on live market APIs (FRED CSV OAS spreads, Yahoo Finance ETF volatilities,
SEC EDGAR XBRL) backed by internal deterministic static fallback tables.

Key V2 Invariants:
  1. Beta removed from Ke, WACC, DCF discounting, and Quality ranking.
     (252d rolling Beta is used strictly inside the Risk/Portfolio layer.)
  2. Autonomous Hybrid Hurdle Rate: max(9.5%, rf_t + 5.0%), with pure-spread
     (rf_t + 5.0%) mode when rf_t < 2.5% and cash trigger is active.
  3. Dynamic & Selective Country Risk Premium (+ lambda_EM * CRP_t): applied only
     to emerging-market weak-currency/sovereign cash-flow exposure, never
     penalizing asset-light dollarized exporters solely for headquarters locale.
  4. Synthetic Rating & Cost of Debt (kD = rf + Credit_Spread + lambda * Sov_Spread)
     differentiated by scale (>$5B vs <=$5B) using FRED Corporate OAS.
  5. Market-value WACC & APV (when D/V shifts materially), plus book-to-market
     debt conversion and strict FCFF@WACC vs FCFE/DDM@Ke matching.
  6. Economic Accounting V2: Strict LTM (10K + Q_curr - Q_prev + post-filing
     guard), Anti-SBC (SBC never added back to EBITDA or FCF; Diluted EPS),
     M&A as CapEx, R&D 5y capitalization (Goodwill kept in Invested Capital),
     Operating Lease capitalization, NCWC (non-cash working capital with
     perpetuity cap), g* = (1 - Payout)*ROE, and strict ROIC > WACC.
  7. Intrinsic Valuation V2: 4 Gordon Terminal Value guardrails (g_stable <= rf,
     Reinvestment = g/ROIC blocking CapEx=D&A, NOLs & marginal tax convergence,
     ROIC x g sensitivity matrix), full EV -> Equity bridge (Cash discount when
     ROIC < WACC, Cross-Holdings, Total Debt + Leases + Pension, Minority
     Interest * Sector Median P/BV, Black-Scholes ESOPs, RSUs, P_distress),
     High-Growth TAM/Market-Share/Sales-to-Capital sanity checks, Bank Excess
     Return + Regulatory FCFE, and scalable Margin of Safety (>= 10%-15%).
  8. Sector Medians (replacing averages), Multiples Scope Consistency (blocking
     P/EBITDA & P/Sales), Companion Variable Gates (P/BV < 1 enabled ONLY if
     ROE > Ke; PEGY risk alerts), EVA + 3 gaming alerts, SOTP Overhead PV +
     Passive/Activist + 12% conglomerate discount, Buyback/SEO/7 M&A Sins/Real
     Options/3P & Narrative lifecycle flags.
================================================================================
"""

from __future__ import annotations

import datetime
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from core.live_quant_fetcher import (
    STATIC_CREDIT_OAS_FALLBACK_PCT,
    fetch_country_equity_bond_vol_ratio,
    fetch_fred_credit_oas_spreads,
    fetch_live_sovereign_10y_yields,
)

# ==============================================================================
# INTERNAL STATIC FALLBACK TABLES (ZERO EXTERNAL SPREADSHEETS)
# ==============================================================================

STATIC_SOVEREIGN_DEFAULT_SPREAD_PCT: Dict[str, float] = {
    "US": 0.00, "USA": 0.00, "DE": 0.00, "DEU": 0.00, "NL": 0.00, "NLD": 0.00,
    "SG": 0.00, "SGP": 0.00, "CH": 0.00, "CHE": 0.00, "AU": 0.00, "CA": 0.00,
    "GB": 0.35, "GBR": 0.35, "UK": 0.35, "FR": 0.35, "FRA": 0.35,
    "TW": 0.55, "TWN": 0.55, "KR": 0.55, "KOR": 0.55, "JP": 0.55, "JPN": 0.55,
    "CN": 0.85, "CHN": 0.85,
    "MX": 1.75, "MEX": 1.75, "IN": 1.75, "IND": 1.75,
    "BR": 2.45, "BRA": 2.45, "LATAM": 2.50,
    "CO": 2.65, "COL": 2.65,
    "AR": 7.50, "ARG": 7.50,
}

STATIC_LOCAL_10Y_YIELD_PCT: Dict[str, float] = {
    "USD": 4.42,
    "EUR": 2.60,
    "GBP": 4.30,
    "CHF": 0.60,
    "JPY": 1.15,
    "BRL": 12.80,
    "MXN": 9.80,
    "TWD": 1.65,
    "CNY": 2.15,
    "INR": 6.95,
    "SGD": 3.10,
    "CAD": 3.45,
    "AUD": 4.35,
}

RATING_DISTRESS_PROB: Dict[str, float] = {
    "AAA": 0.00, "AA": 0.00, "A+": 0.00, "A": 0.00, "A-": 0.005,
    "BBB": 0.01, "BB+": 0.02, "BB": 0.04, "B+": 0.08,
    "B": 0.12, "B-": 0.18, "CCC": 0.35, "D": 0.65,
}

SECTOR_MEDIAN_MULTIPLES: Dict[str, Dict[str, float]] = {
    "TECH_HIGH_GROWTH": {"pe_median": 29.5, "ev_ebitda_median": 21.0, "pbv_median": 6.5, "sales_to_capital_median": 1.45},
    "TECH_CASH_COW": {"pe_median": 27.0, "ev_ebitda_median": 19.5, "pbv_median": 8.0, "sales_to_capital_median": 1.65},
    "FINANCIAL_TOLLBOOTH": {"pe_median": 28.0, "ev_ebitda_median": 20.0, "pbv_median": 7.5, "sales_to_capital_median": 1.60},
    "FINANCIAL_BANK": {"pe_median": 11.8, "ev_ebitda_median": 0.0, "pbv_median": 1.42, "sales_to_capital_median": 0.50},
    "RETAIL": {"pe_median": 22.0, "ev_ebitda_median": 13.5, "pbv_median": 3.8, "sales_to_capital_median": 2.20},
    "DEFENSIVE": {"pe_median": 21.0, "ev_ebitda_median": 13.0, "pbv_median": 3.5, "sales_to_capital_median": 1.90},
    "CYCLICAL": {"pe_median": 13.5, "ev_ebitda_median": 7.8, "pbv_median": 1.9, "sales_to_capital_median": 1.15},
    "OTHER": {"pe_median": 22.5, "ev_ebitda_median": 14.5, "pbv_median": 3.2, "sales_to_capital_median": 1.50},
}

# Synthetic Rating Ladder based on Interest Coverage (EBIT / Interest Expense)
# Differentiated by market scale: Large Cap (>$5B) vs. Small/Emerging (<=$5B)
_LARGE_CAP_ICOV_LADDER: Tuple[Tuple[float, str], ...] = (
    (8.50, "AAA"),
    (6.50, "AA"),
    (5.50, "A+"),
    (4.25, "A"),
    (3.00, "A-"),
    (2.50, "BBB"),
    (2.00, "BB+"),
    (1.75, "BB"),
    (1.50, "B+"),
    (1.25, "B"),
    (0.80, "B-"),
    (0.40, "CCC"),
    (-999.0, "D"),
)

_SMALL_CAP_ICOV_LADDER: Tuple[Tuple[float, str], ...] = (
    (12.50, "AAA"),
    (9.50, "AA"),
    (7.50, "A+"),
    (6.00, "A"),
    (4.50, "A-"),
    (4.00, "BBB"),
    (3.50, "BB+"),
    (3.00, "BB"),
    (2.50, "B+"),
    (2.00, "B"),
    (1.50, "B-"),
    (0.80, "CCC"),
    (-999.0, "D"),
)


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


# ==============================================================================
# 1. AUTONOMOUS DISCOUNT RATES (NO BETA IN Ke/WACC/RANKING), CRP, RATING, kD, APV
# ==============================================================================

def compute_dynamic_crp(
    country_code: str,
    rf_usd_pct: float,
    sovereign_usd_yield_pct: Optional[float] = None,
    live_fetch: bool = True,
) -> Dict[str, Any]:
    """
    Computes Country Risk Premium dynamically with zero external spreadsheets:
      CRP_t = Default_Spread_Sovereign * (sigma_Equity_Country / sigma_Bond_EM)
    Uses live rolling 1-2y ETF volatility ratio when available, falling back to 1.50x.
    """
    cc = (country_code or "US").strip().upper()
    if sovereign_usd_yield_pct is not None:
        default_spread = max(0.0, float(sovereign_usd_yield_pct) - float(rf_usd_pct))
        spread_source = "LIVE_SOVEREIGN_USD_SPREAD"
    else:
        default_spread = float(STATIC_SOVEREIGN_DEFAULT_SPREAD_PCT.get(cc, 0.0))
        spread_source = "STATIC_SOVEREIGN_TABLE"

    if default_spread <= 0.0:
        return {
            "country_code": cc,
            "default_spread_pct": 0.0,
            "vol_ratio": 1.0,
            "crp_full_pct": 0.0,
            "source": "ZERO_SOVEREIGN_RISK",
        }

    vol_ratio = 1.50
    vol_source = "STATIC_FALLBACK_1.5X"
    if live_fetch:
        vol_info = fetch_country_equity_bond_vol_ratio(cc)
        vol_ratio = float(vol_info.get("vol_ratio") or 1.50)
        vol_source = str(vol_info.get("source") or "STATIC_FALLBACK_1.5X")

    crp_full = round(default_spread * vol_ratio, 2)
    return {
        "country_code": cc,
        "default_spread_pct": round(default_spread, 2),
        "vol_ratio": round(vol_ratio, 3),
        "crp_full_pct": crp_full,
        "source": f"{spread_source} + {vol_source}",
    }


def convert_rate_inflation_parity(
    rate_usd_pct: float,
    rf_usd_pct: float,
    local_currency: str = "USD",
    rf_local_10y_pct: Optional[float] = None,
    sovereign_default_spread_pct: float = 0.0,
    live_fetch: bool = False,
) -> float:
    """
    Converts a USD nominal discount rate into a local-currency nominal rate
    via International Fisher / Inflation Parity after stripping sovereign default
    spread from the local 10Y sovereign yield:
      rf_local_clean = Yield_10Y_Local - Sovereign_Default_Spread
      r_local = (1 + r_USD) * ((1 + rf_local_clean) / (1 + rf_USD_10Y)) - 1
    """
    ccy = (local_currency or "USD").strip().upper()[:3]
    if ccy == "USD":
        return round(float(rate_usd_pct), 2)
    r_usd = float(rate_usd_pct) / 100.0
    rf_usd = max(0.002, float(rf_usd_pct) / 100.0)
    if rf_local_10y_pct is not None:
        rf_loc_pct = float(rf_local_10y_pct)
    else:
        live_yields = fetch_live_sovereign_10y_yields() if live_fetch else {}
        if ccy in live_yields:
            rf_loc_pct = float(live_yields[ccy])
        else:
            rf_loc_pct = float(STATIC_LOCAL_10Y_YIELD_PCT.get(ccy, rf_usd_pct))
    rf_loc_clean_pct = max(0.5, rf_loc_pct - max(0.0, float(sovereign_default_spread_pct)))
    rf_loc = max(0.001, rf_loc_clean_pct / 100.0)
    r_local = ((1.0 + r_usd) * ((1.0 + rf_loc) / (1.0 + rf_usd))) - 1.0
    return round(max(0.02, r_local) * 100.0, 2)


def compute_autonomous_ke(
    rf_pct: float,
    country_code: str = "US",
    em_lambda: float = 0.0,
    hurdle_mode: str = "hybrid",
    hurdle_floor_pct: float = 9.5,
    erp_spread_pct: float = 5.0,
    local_currency: str = "USD",
    rf_local_10y_pct: Optional[float] = None,
    sovereign_usd_yield_pct: Optional[float] = None,
    live_fetch: bool = True,
) -> Dict[str, Any]:
    """
    Autonomous Cost of Equity (Ke) WITHOUT Beta (empirical 2010-2026 rule):
      - Default 'hybrid': Ke_base = max(hurdle_floor_pct [9.5..10%], rf_t + 5.0%)
      - Optional 'pure_spread': Ke_base = rf_t + 5.0% when rf_t < 2.5% and cash trigger is active
      - Selective Country Risk: + lambda_EM * CRP_t (only for EM/weak-FX exposure)
    """
    rf_val = float(rf_pct)
    floor_clamped = float(max(9.0, min(10.5, hurdle_floor_pct)))
    pure_spread = rf_val + float(erp_spread_pct)
    if hurdle_mode == "pure_spread" and rf_val < 2.5:
        ke_base_pct = pure_spread
        mode_used = "PURE_SPREAD_LOW_RF"
    else:
        ke_base_pct = max(floor_clamped, pure_spread)
        mode_used = "HYBRID_FLOOR_USD"

    lam = float(max(0.0, min(1.0, em_lambda)))
    crp_info = compute_dynamic_crp(
        country_code=country_code,
        rf_usd_pct=rf_val,
        sovereign_usd_yield_pct=sovereign_usd_yield_pct,
        live_fetch=live_fetch,
    )
    crp_applied_pct = round(lam * float(crp_info["crp_full_pct"]), 2)
    ke_usd_pct = round(ke_base_pct + crp_applied_pct, 2)
    ke_local_pct = convert_rate_inflation_parity(
        rate_usd_pct=ke_usd_pct,
        rf_usd_pct=rf_val,
        local_currency=local_currency,
        rf_local_10y_pct=rf_local_10y_pct,
        sovereign_default_spread_pct=float(crp_info["default_spread_pct"]),
        live_fetch=live_fetch,
    )

    return {
        "ke_usd_pct": ke_usd_pct,
        "ke_local_pct": ke_local_pct,
        "ke_base_pct": round(ke_base_pct, 2),
        "rf_pct": round(rf_val, 2),
        "erp_spread_pct": round(float(erp_spread_pct), 2),
        "hurdle_floor_pct": round(floor_clamped, 2),
        "hurdle_mode_used": mode_used,
        "ke_uses_beta": False,
        "country_code": crp_info["country_code"],
        "em_lambda": round(lam, 2),
        "crp_full_pct": crp_info["crp_full_pct"],
        "crp_applied_pct": crp_applied_pct,
        "sovereign_default_spread_pct": crp_info["default_spread_pct"],
        "vol_ratio_eq_to_bond": crp_info["vol_ratio"],
        "crp_source": crp_info["source"],
    }


def compute_synthetic_rating_and_kd(
    interest_coverage_x: float,
    market_cap_b: float,
    rf_pct: float,
    country_default_spread_pct: float = 0.0,
    em_lambda: float = 0.0,
    marginal_tax_rate: float = 0.21,
    live_oas_map: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Assigns a scale-calibrated Synthetic Credit Rating from Interest Coverage
    (Large Cap >$5B vs Small/Emerging <=$5B) and computes Cost of Debt:
      kD_pre_tax = rf_t + Credit_Spread(OAS) + lambda_EM * Default_Spread_Sov
    Never relies on historical balance-sheet interest rates.
    """
    icov = float(interest_coverage_x)
    ladder = _LARGE_CAP_ICOV_LADDER if float(market_cap_b) > 5.0 else _SMALL_CAP_ICOV_LADDER
    rating = "D"
    for threshold, tier in ladder:
        if icov >= threshold:
            rating = tier
            break

    oas_map = live_oas_map if live_oas_map is not None else STATIC_CREDIT_OAS_FALLBACK_PCT
    credit_spread = float(oas_map.get(rating, STATIC_CREDIT_OAS_FALLBACK_PCT.get(rating, 1.55)))
    lam = float(max(0.0, min(1.0, em_lambda)))
    sov_add = round(lam * float(country_default_spread_pct), 2)
    kd_pre_tax_pct = round(float(rf_pct) + credit_spread + sov_add, 2)
    t_marg = float(max(0.0, min(0.50, marginal_tax_rate)))
    kd_after_tax_pct = round(kd_pre_tax_pct * (1.0 - t_marg), 2)
    p_distress = float(RATING_DISTRESS_PROB.get(rating, 0.02))

    return {
        "synthetic_rating": rating,
        "scale_tier": "Large Cap (>$5B)" if float(market_cap_b) > 5.0 else "Small/Emerging (<=$5B)",
        "credit_spread_pct": round(credit_spread, 2),
        "sovereign_spread_applied_pct": sov_add,
        "kd_pre_tax_pct": kd_pre_tax_pct,
        "kd_after_tax_pct": kd_after_tax_pct,
        "marginal_tax_rate": round(t_marg, 3),
        "p_distress": p_distress,
    }


def convert_book_debt_to_market_value(
    book_debt_b: float,
    interest_expense_b: float,
    kd_pre_tax_dec: float,
    avg_maturity_yrs: float = 5.0,
) -> float:
    """
    Converts balance-sheet Book Debt into estimated Market Value of Debt using
    standard coupon-bond pricing discounted at current market pre-tax `kD`:
      MV(Debt) = C * [1 - (1 + kD)^(-N)] / kD + BV / (1 + kD)^N
    """
    bv = max(0.0, float(book_debt_b))
    if bv <= 0.0:
        return 0.0
    kd = max(0.01, float(kd_pre_tax_dec))
    n = max(1.0, float(avg_maturity_yrs))
    c = max(0.0, float(interest_expense_b))
    if c <= 0.0:
        c = bv * kd
    pv_coupons = c * ((1.0 - ((1.0 + kd) ** (-n))) / kd)
    pv_principal = bv / ((1.0 + kd) ** n)
    mv = pv_coupons + pv_principal
    # Guard against unmodeled lease/short-term structures distorting BV wildly
    return round(float(max(bv * 0.40, min(bv * 1.40, mv))), 3)


def compute_market_value_wacc(
    market_cap_b: float,
    debt_mv_b: float,
    ke_pct: float,
    kd_pre_tax_pct: float,
    marginal_tax_rate: float = 0.21,
    is_bank: bool = False,
) -> Dict[str, Any]:
    """
    Computes WACC strictly with Market Value weights E/(D_mv+E) & D_mv/(D_mv+E).
    In Banking (`is_bank=True`), deposits are operating liabilities, so hurdle = 100% Ke.
    """
    if is_bank:
        ke_val = round(float(ke_pct), 2)
        return {
            "wacc_pct": ke_val,
            "ke_pct": ke_val,
            "kd_pre_tax_pct": round(float(kd_pre_tax_pct), 2),
            "kd_after_tax_pct": round(float(kd_pre_tax_pct) * (1.0 - marginal_tax_rate), 2),
            "equity_weight_pct": 100.0,
            "debt_weight_pct": 0.0,
            "debt_to_value_pct": 0.0,
            "weights_basis": "BANK_PURE_KE_100PCT_EQUITY",
        }

    e_mv = max(0.01, float(market_cap_b))
    d_mv = max(0.0, float(debt_mv_b))
    tot_v = e_mv + d_mv
    w_e = e_mv / tot_v
    w_d = d_mv / tot_v
    ke_dec = float(ke_pct) / 100.0
    kd_at_dec = (float(kd_pre_tax_pct) / 100.0) * (1.0 - float(marginal_tax_rate))
    wacc_pct = round((w_e * ke_dec + w_d * kd_at_dec) * 100.0, 2)
    return {
        "wacc_pct": wacc_pct,
        "ke_pct": round(float(ke_pct), 2),
        "kd_pre_tax_pct": round(float(kd_pre_tax_pct), 2),
        "kd_after_tax_pct": round(kd_at_dec * 100.0, 2),
        "equity_weight_pct": round(w_e * 100.0, 2),
        "debt_weight_pct": round(w_d * 100.0, 2),
        "debt_to_value_pct": round(w_d * 100.0, 2),
        "weights_basis": "STRICT_MARKET_VALUE_WEIGHTS",
    }


def compute_apv_valuation(
    fcff_schedule_b: Sequence[float],
    terminal_fcff_b: float,
    ke_unlevered_dec: float,
    g_stable_dec: float,
    debt_schedule_b: Sequence[float],
    kd_pre_tax_dec: float,
    marginal_tax_rate: float = 0.21,
    p_distress: float = 0.0,
    distress_cost_pct: float = 0.25,
) -> Dict[str, Any]:
    """
    Adjusted Present Value (APV) when Debt/Value ratio fluctuates materially:
      V_APV = V_Unlevered + PV(Interest Tax Shields) - Expected_Distress_Cost
    """
    ke_u = max(0.05, float(ke_unlevered_dec))
    kd = max(0.015, float(kd_pre_tax_dec))
    g_t = min(float(g_stable_dec), ke_u - 0.02)
    n = len(fcff_schedule_b)

    pv_fcff = sum(float(cf) / ((1.0 + ke_u) ** (i + 1)) for i, cf in enumerate(fcff_schedule_b))
    tv_u = (float(terminal_fcff_b) * (1.0 + g_t)) / max(0.02, ke_u - g_t)
    pv_tv_u = tv_u / ((1.0 + ke_u) ** max(1, n))
    v_unlevered = max(0.01, pv_fcff + pv_tv_u)

    pv_shields = 0.0
    for i, d_bal in enumerate(debt_schedule_b):
        annual_shield = max(0.0, float(d_bal)) * kd * float(marginal_tax_rate)
        pv_shields += annual_shield / ((1.0 + kd) ** (i + 1))
    if debt_schedule_b:
        term_shield = (max(0.0, float(debt_schedule_b[-1])) * kd * float(marginal_tax_rate)) / max(0.02, kd)
        pv_shields += term_shield / ((1.0 + kd) ** max(1, len(debt_schedule_b)))

    exp_distress_cost = v_unlevered * max(0.0, float(p_distress)) * float(distress_cost_pct)
    apv_firm_val = max(0.01, v_unlevered + pv_shields - exp_distress_cost)

    dv_ratios = [max(0.0, float(d)) / max(0.01, v_unlevered) for d in debt_schedule_b] if debt_schedule_b else [0.0]
    dv_swing_pp = (max(dv_ratios) - min(dv_ratios)) * 100.0
    apv_recommended = (dv_swing_pp >= 10.0) or (max(dv_ratios) >= 0.30)

    return {
        "unlevered_firm_value_b": round(v_unlevered, 2),
        "pv_tax_shields_b": round(pv_shields, 2),
        "expected_distress_cost_b": round(exp_distress_cost, 2),
        "apv_firm_value_b": round(apv_firm_val, 2),
        "dv_swing_pp": round(dv_swing_pp, 1),
        "apv_recommended": apv_recommended,
    }


# ==============================================================================
# 2. ECONOMIC ACCOUNTING V2 (STRICT LTM, ANTI-SBC, R&D, LEASES, NCWC, g*)
# ==============================================================================

def compute_strict_ltm(
    annual_10k: float,
    ytd_curr_10q: float,
    ytd_prev_10q: float,
    filing_date: Optional[str] = None,
    as_of_date: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Strict LTM formula with look-ahead post-release guard:
      LTM = Last 10-K + Current 10-Q YTD - Prior-Year Same-Period 10-Q YTD
    If `filing_date > as_of_date`, blocks 10-Q look-ahead and uses `annual_10k`.
    """
    if filing_date and as_of_date and str(filing_date) > str(as_of_date):
        return {
            "ltm_value": round(float(annual_10k), 4),
            "used_10q": False,
            "reason": "POST_FILING_GUARD_ACTIVE",
        }
    ltm = float(annual_10k) + float(ytd_curr_10q) - float(ytd_prev_10q)
    return {
        "ltm_value": round(ltm, 4),
        "used_10q": True,
        "reason": "STRICT_LTM_10K_PLUS_10Q_DIFF",
    }


def enforce_anti_sbc_cash_flows(
    cfo_gaap_b: float,
    capex_b: float,
    ebitda_reported_b: float,
    sbc_b: float,
    sbc_added_back_to_ebitda: bool = False,
    net_income_b: float = 0.0,
    diluted_shares_b: float = 1.0,
) -> Dict[str, Any]:
    """
    Enforces strict Anti-SBC Economic Accounting:
      - SBC stays deducted as a real operating expense (NEVER added back to EBITDA or FCF)
      - FCF_Anti_SBC = CFO_GAAP - SBC - |CapEx|
      - Always uses Diluted Shares for EPS
    """
    sbc = max(0.0, float(sbc_b))
    capex_abs = abs(float(capex_b))
    fcf_raw = float(cfo_gaap_b) - capex_abs
    fcf_anti_sbc = fcf_raw - sbc
    ebitda_clean = float(ebitda_reported_b) - (sbc if sbc_added_back_to_ebitda else 0.0)
    sh_dil = max(1e-6, float(diluted_shares_b))
    diluted_eps = float(net_income_b) / sh_dil

    return {
        "sbc_b": round(sbc, 3),
        "fcf_pre_sbc_b": round(fcf_raw, 3),
        "fcf_anti_sbc_b": round(fcf_anti_sbc, 3),
        "ebitda_anti_sbc_b": round(ebitda_clean, 3),
        "diluted_eps": round(diluted_eps, 2),
        "anti_sbc_enforced": True,
    }


def compute_true_net_capex_and_reinvestment(
    capex_b: float,
    da_b: float,
    acquisitions_cash_b: float,
    delta_ncwc_b: float,
    nopat_b: float,
) -> Dict[str, Any]:
    """
    Includes cash M&A acquisitions inside Net CapEx for Serial Acquirers:
      Net CapEx = (|CapEx| - |D&A|) + |Cash M&A Acquisitions|
      Reinvestment Rate = (Net CapEx + Delta NCWC) / NOPAT
    """
    net_capex = (abs(float(capex_b)) - abs(float(da_b))) + abs(float(acquisitions_cash_b))
    reinvest_amt = net_capex + float(delta_ncwc_b)
    rr_pct = (reinvest_amt / float(nopat_b)) * 100.0 if float(nopat_b) > 0 else 0.0
    return {
        "acquisitions_cash_b": round(abs(float(acquisitions_cash_b)), 3),
        "true_net_capex_b": round(net_capex, 3),
        "reinvestment_usd_b": round(reinvest_amt, 3),
        "reinvestment_rate_pct": round(float(np.clip(rr_pct, -50.0, 150.0)), 1),
    }


def capitalize_rd_asset(
    rd_history_oldest_to_newest_b: Sequence[float],
    amort_years: int = 5,
    reported_ebit_b: float = 0.0,
    reported_net_capex_b: float = 0.0,
    invested_capital_with_goodwill_b: float = 0.0,
    tax_rate: float = 0.21,
) -> Dict[str, Any]:
    """
    Capitalizes R&D (Tech / Semis / Pharma) over `amort_years` (default 5y) to reveal
    True Economic EBIT, Net CapEx, Invested Capital (preserving Goodwill), and True ROIC.
    """
    hist = [max(0.0, float(x)) for x in rd_history_oldest_to_newest_b]
    n = max(1, int(amort_years))
    if not hist or sum(hist) <= 0.0:
        nopat = float(reported_ebit_b) * (1.0 - tax_rate)
        ic = max(0.01, float(invested_capital_with_goodwill_b))
        return {
            "rd_capitalized": False,
            "research_asset_b": 0.0,
            "rd_amortization_b": 0.0,
            "ebit_adj_b": round(float(reported_ebit_b), 3),
            "net_capex_adj_b": round(float(reported_net_capex_b), 3),
            "ic_adj_with_goodwill_b": round(ic, 3),
            "true_roic_pct": round((nopat / ic) * 100.0, 2),
        }

    # Amortize strictly across real reported historical years (zero synthetic back-padding)
    curr_rd = hist[-1]
    prior = hist[-(n + 1):-1]
    eff_n = max(1, min(n, len(hist)))

    research_asset = curr_rd
    rd_amort = 0.0
    for idx, amt in enumerate(reversed(prior), start=1):
        rem_frac = max(0.0, (eff_n - idx) / float(eff_n))
        research_asset += amt * rem_frac
        rd_amort += amt / float(eff_n)

    ebit_adj = float(reported_ebit_b) + curr_rd - rd_amort
    net_capex_adj = float(reported_net_capex_b) + curr_rd - rd_amort
    ic_adj = max(0.05, float(invested_capital_with_goodwill_b) + research_asset)
    nopat_adj = ebit_adj * (1.0 - float(tax_rate))
    true_roic = (nopat_adj / ic_adj) * 100.0

    return {
        "rd_capitalized": True,
        "current_rd_b": round(curr_rd, 3),
        "research_asset_b": round(research_asset, 3),
        "rd_amortization_b": round(rd_amort, 3),
        "ebit_adj_b": round(ebit_adj, 3),
        "nopat_adj_b": round(nopat_adj, 3),
        "net_capex_adj_b": round(net_capex_adj, 3),
        "ic_adj_with_goodwill_b": round(ic_adj, 3),
        "true_roic_pct": round(float(np.clip(true_roic, -50.0, 120.0)), 2),
    }


def capitalize_operating_leases(
    lease_commitments_b: Sequence[float],
    kd_pre_tax_dec: float,
    reported_ebit_b: float,
    reported_debt_b: float,
    invested_capital_b: float,
    pv_leases_reported_b: Optional[float] = None,
    tax_rate: float = 0.21,
) -> Dict[str, Any]:
    """
    Treats Operating Leases (Retail / Airlines) as debt discounted at current pre-tax kD
    and adjusts EBIT (+ implied interest kD * PV_Leases) and Invested Capital.
    """
    kd = max(0.01, float(kd_pre_tax_dec))
    if pv_leases_reported_b is not None and float(pv_leases_reported_b) > 0:
        pv_leases = float(pv_leases_reported_b)
    elif lease_commitments_b:
        pv_leases = sum(max(0.0, float(cf)) / ((1.0 + kd) ** (i + 1)) for i, cf in enumerate(lease_commitments_b))
    else:
        pv_leases = 0.0

    implied_interest = pv_leases * kd
    ebit_adj = float(reported_ebit_b) + implied_interest
    debt_adj = float(reported_debt_b) + pv_leases
    ic_adj = max(0.05, float(invested_capital_b) + pv_leases)
    roic_adj = ((ebit_adj * (1.0 - float(tax_rate))) / ic_adj) * 100.0
    return {
        "leases_capitalized": pv_leases > 0.0,
        "pv_leases_b": round(pv_leases, 3),
        "implied_lease_interest_b": round(implied_interest, 3),
        "ebit_lease_adj_b": round(ebit_adj, 3),
        "total_debt_incl_leases_b": round(debt_adj, 3),
        "ic_lease_adj_b": round(ic_adj, 3),
        "roic_lease_adj_pct": round(float(np.clip(roic_adj, -40.0, 120.0)), 2),
    }


def compute_ncwc_metrics(
    current_assets_b: float,
    cash_b: float,
    current_liabilities_b: float,
    short_term_debt_b: float,
    growth_rate_dec: float = 0.10,
    terminal_growth_dec: float = 0.03,
) -> Dict[str, Any]:
    """
    Non-Cash Working Capital (excluding Cash and Short-Term Debt):
      NCWC = (Current Assets - Cash) - (Current Liabilities - Short-Term Debt)
    Structural negative NCWC is a cash generator during explicit growth (Delta_NCWC < 0),
    capped cleanly at zero cash generation in perpetuity (perpetuity lock).
    """
    non_cash_ca = max(0.0, float(current_assets_b) - max(0.0, float(cash_b)))
    non_debt_cl = max(0.0, float(current_liabilities_b) - max(0.0, float(short_term_debt_b)))
    ncwc = non_cash_ca - non_debt_cl
    g_exp = float(max(0.0, growth_rate_dec))
    g_term = float(max(0.0, terminal_growth_dec))

    delta_ncwc_growth = ncwc * g_exp  # Negative when NCWC < 0 -> adds to FCFF
    delta_ncwc_terminal = max(0.0, ncwc * g_term)  # Lock negative working capital tailwind to 0 in perpetuity

    return {
        "ncwc_b": round(ncwc, 3),
        "is_structural_negative_ncwc": ncwc < 0.0,
        "delta_ncwc_growth_b": round(delta_ncwc_growth, 3),
        "delta_ncwc_terminal_b": round(delta_ncwc_terminal, 3),
        "perpetuity_cap_enforced": True,
    }


def compute_sustainable_growth_g_star(
    roe_pct: float,
    payout_ratio: float,
    actual_growth_pct: float,
) -> Dict[str, Any]:
    """
    Self-funded sustainable growth diagnostic:
      g* = (1 - Payout) * ROE
    Classifies Cash Cow (g << g*) vs. Balanced Compounder vs. Finance Junkie (g >> g*).
    """
    pr = float(max(0.0, min(1.0, payout_ratio)))
    g_star = max(0.0, (1.0 - pr) * float(roe_pct))
    g_act = float(actual_growth_pct)
    if g_star <= 0.1:
        cls = "Zero Retained Growth (Full Payout)" if g_act <= 2.0 else "Finance Junkie (Requires External Capital)"
    elif g_act > g_star * 1.15:
        cls = f"Finance Junkie (g {g_act:.1f}% >> g* {g_star:.1f}% — Needs Debt/Equity)"
    elif g_act < g_star * 0.75:
        cls = f"Cash Cow (g {g_act:.1f}% << g* {g_star:.1f}% — Excess Free Cash)"
    else:
        cls = f"Self-Funded Compounder (g {g_act:.1f}% ~ g* {g_star:.1f}%)"

    return {
        "g_star_pct": round(g_star, 2),
        "payout_ratio": round(pr, 3),
        "actual_growth_pct": round(g_act, 2),
        "g_star_classification": cls,
    }


def normalize_cyclical_mid_cycle_flows(
    current_nopat_b: float,
    current_fcff_b: float,
    current_roic_pct: float,
    sector_median_roic_pct: float = 12.5,
    cycle_nopat_5y_avg_b: Optional[float] = None,
    cycle_roic_5y_avg_pct: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Normalizes cyclical/commodity peak or trough cash flows toward a 5-10y
    mid-cycle baseline so DCF never extrapolates unsustainable peak margins.
    """
    curr_nopat = max(0.01, float(current_nopat_b))
    curr_fcff = max(0.01, float(current_fcff_b))
    curr_roic = float(current_roic_pct)
    med_roic = max(5.0, float(sector_median_roic_pct))

    if cycle_roic_5y_avg_pct is not None and float(cycle_roic_5y_avg_pct) > 0:
        mid_roic = 0.40 * curr_roic + 0.60 * float(cycle_roic_5y_avg_pct)
    elif curr_roic > med_roic * 1.35 or curr_roic < med_roic * 0.65:
        mid_roic = 0.50 * curr_roic + 0.50 * med_roic
    else:
        mid_roic = curr_roic

    if cycle_nopat_5y_avg_b is not None and float(cycle_nopat_5y_avg_b) > 0:
        mid_nopat = 0.40 * curr_nopat + 0.60 * float(cycle_nopat_5y_avg_b)
        scale_ratio = mid_nopat / curr_nopat
    else:
        scale_ratio = mid_roic / max(1.0, curr_roic)
        mid_nopat = curr_nopat * scale_ratio

    mid_fcff = curr_fcff * scale_ratio
    return {
        "mid_cycle_nopat_b": round(max(0.01, mid_nopat), 3),
        "mid_cycle_fcff_b": round(max(0.01, mid_fcff), 3),
        "mid_cycle_roic_pct": round(mid_roic, 2),
        "normalization_scale_x": round(scale_ratio, 3),
        "mid_cycle_applied": True,
    }


def compute_roe_leverage_decomposition(
    roic_pct: float,
    debt_to_equity_pct: float,
    kd_after_tax_pct: float,
) -> Dict[str, Any]:
    """
    Economic ROE leverage decomposition:
      ROE = ROIC + (D/E) * [ROIC - kD * (1 - t)]
    Leverage creates shareholder value strictly when ROIC > after-tax kD.
    """
    roic_v = float(roic_pct)
    kd_at = float(kd_after_tax_pct)
    de_ratio = max(0.0, float(debt_to_equity_pct) / 100.0)
    spread_pp = roic_v - kd_at
    lev_contrib_pp = de_ratio * spread_pp
    implied_roe = roic_v + lev_contrib_pp
    return {
        "roic_pct": round(roic_v, 2),
        "kd_after_tax_pct": round(kd_at, 2),
        "de_ratio_x": round(de_ratio, 2),
        "roe_leverage_spread_pp": round(spread_pp, 2),
        "leverage_contribution_pp": round(lev_contrib_pp, 2),
        "implied_roe_pct": round(implied_roe, 2),
        "leverage_creates_value": spread_pp > 0.0,
    }


# ==============================================================================
# 3. INTRINSIC VALUATION V2, 4 GORDON GUARDRAILS, FULL EV->EQUITY BRIDGE
# ==============================================================================

def black_scholes_esop_value(
    spot_px: float,
    strike_px: float,
    time_to_maturity_yrs: float,
    rf_dec: float,
    sigma_dec: float,
    num_options_b: float,
) -> float:
    """Black-Scholes call pricing for granted Employee Stock Options (ESOPs) in $B."""
    n_opt = max(0.0, float(num_options_b))
    s = float(spot_px)
    k = max(0.01, float(strike_px))
    t = max(0.01, float(time_to_maturity_yrs))
    sig = max(0.05, float(sigma_dec))
    r = max(0.001, float(rf_dec))
    if n_opt <= 0.0 or s <= 0.0:
        return 0.0
    d1 = (math.log(s / k) + (r + 0.5 * sig * sig) * t) / (sig * math.sqrt(t))
    d2 = d1 - sig * math.sqrt(t)
    call_px = s * _norm_cdf(d1) - k * math.exp(-r * t) * _norm_cdf(d2)
    return round(max(0.0, call_px) * n_opt, 4)


def compute_dynamic_margin_of_safety(
    sector_vertical: str,
    em_lambda: float = 0.0,
    debt_to_ebitda: float = 1.0,
    synthetic_rating: str = "A",
    fco_cv: float = 0.15,
) -> float:
    """
    Scalable Margin of Safety floor of 10%-15%+ calibrated by business/leverage uncertainty.
    """
    sv = (sector_vertical or "").upper()
    if sv in ("TECH_CASH_COW", "FINANCIAL_TOLLBOOTH"):
        mos = 10.0
    elif sv in ("TECH_HIGH_GROWTH", "RETAIL", "FINANCIAL_BANK", "DEFENSIVE"):
        mos = 15.0
    else:
        mos = 18.0

    if em_lambda >= 0.40:
        mos += 2.5
    if debt_to_ebitda >= 2.5:
        mos += 2.5
    if synthetic_rating.startswith(("B", "C", "D")) and synthetic_rating != "BBB":
        mos += 3.0
    if fco_cv >= 0.25:
        mos += 2.0
    return round(float(min(28.0, max(10.0, mos))), 1)


def compute_dcf_v2_with_guardrails(
    *,
    spot_px: float,
    nopat_b: float,
    fcff_b: float,
    wacc_dec: float,
    rf_dec: float,
    g_5y_dec: float,
    g_stable_input_dec: float,
    roic_dec: float,
    roic_stable_dec: Optional[float] = None,
    effective_tax_rate: float = 0.18,
    marginal_tax_rate: float = 0.21,
    nol_b: float = 0.0,
    cash_b: float = 0.0,
    cross_holdings_mv_b: float = 0.0,
    debt_mv_b: float = 0.0,
    pv_leases_b: float = 0.0,
    underfunded_pension_b: float = 0.0,
    minority_interest_book_b: float = 0.0,
    sector_median_pbv: float = 2.0,
    esop_options_b: float = 0.0,
    esop_strike_px: Optional[float] = None,
    esop_maturity_yrs: float = 4.5,
    diluted_shares_b: float = 1.0,
    granted_rsus_b: float = 0.0,
    p_distress: float = 0.0,
    margin_of_safety_pct: float = 10.0,
    is_bank: bool = False,
) -> Dict[str, Any]:
    """
    Intrinsic DCF V2 enforcing:
      Guardrail 1: g_stable <= rf
      Guardrail 2: Blocks CapEx == D&A when g > 0 via Reinvestment Rate = g / ROIC_stable
      Guardrail 3: NOL shield offset early on + tax rate convergence to marginal rate in perpetuity
      Guardrail 4: 3x3 sensitivity matrix ROIC_stable x g_stable
    And Full EV -> Equity Bridge:
      Equity = Operating Value + Adjusted Cash (discounted if ROIC < WACC)
               + Cross-Holdings(MV) - Total Debt(MV + Leases + Pension)
               - Minority Interest(Book * Sector Median P/BV) - ESOPs(BS)
      Divided by (Diluted Shares + Granted RSUs), weighted by P_distress.
    """
    w = max(0.065, float(wacc_dec))
    rf = max(0.015, float(rf_dec))
    # Guardrail 1: g_stable <= rf (and safely below WACC)
    g_stable = min(float(g_stable_input_dec), rf, w - 0.025)
    g_stable = max(0.005, g_stable)

    roic_curr = max(w * 0.6, float(roic_dec))
    roic_term = max(w, float(roic_stable_dec) if roic_stable_dec is not None else min(roic_curr, max(w + 0.02, 0.14)))

    # Initial Reinvestment Rate derived from current FCFF vs NOPAT (clamped conservatively)
    base_nopat = max(0.05, float(nopat_b))
    base_fcff = max(0.02, float(fcff_b))
    implied_rr_curr = float(np.clip(1.0 - (base_fcff / base_nopat), 0.05, 0.72))
    # Guardrail 2: Terminal reinvestment = g_stable / ROIC_stable whenever g_stable > 0
    rr_terminal = float(np.clip(g_stable / max(0.05, roic_term), 0.05, 0.65)) if g_stable > 0 else 0.0

    def _run_case(g5: float, w_case: float, g_term_case: float, roic_term_case: float) -> Tuple[float, float, float]:
        g_t_c = min(g_term_case, rf, w_case - 0.025)
        rr_t_c = float(np.clip(g_t_c / max(0.05, roic_term_case), 0.05, 0.65)) if g_t_c > 0 else 0.0
        pv_cf = 0.0
        ebit_pretax = base_nopat / max(0.50, 1.0 - float(effective_tax_rate))
        rem_nol = max(0.0, float(nol_b))
        nopat_yr = base_nopat

        for yr in range(1, 11):
            if yr <= 5:
                g_yr = g5
            else:
                g_yr = g5 - ((g5 - g_t_c) * ((yr - 5) / 5.0))
            ebit_pretax *= (1.0 + g_yr)

            # Guardrail 3: NOL shield & linear convergence to marginal tax rate
            tax_yr = float(effective_tax_rate) + (float(marginal_tax_rate) - float(effective_tax_rate)) * (yr / 10.0)
            taxable_ebit = ebit_pretax
            if rem_nol > 0.0 and taxable_ebit > 0.0:
                shield_used = min(rem_nol, taxable_ebit)
                taxable_ebit -= shield_used
                rem_nol -= shield_used
            nopat_yr = ebit_pretax - (taxable_ebit * tax_yr)

            rr_yr = implied_rr_curr + (rr_t_c - implied_rr_curr) * (yr / 10.0)
            fcff_yr = max(0.01, nopat_yr * (1.0 - rr_yr))
            pv_cf += fcff_yr / ((1.0 + w_case) ** yr)

        # Year-11 terminal NOPAT & FCFF using strict g / ROIC_stable reinvestment
        nopat_11 = (ebit_pretax * (1.0 + g_t_c)) * (1.0 - float(marginal_tax_rate))
        fcff_11 = max(0.01, nopat_11 * (1.0 - rr_t_c))
        tv = fcff_11 / max(0.02, w_case - g_t_c)
        pv_tv = tv / ((1.0 + w_case) ** 10)
        return (pv_cf, pv_tv, pv_cf + pv_tv)

    g5_base = float(np.clip(g_5y_dec, 0.01, 0.28))
    g5_cons = max(0.01, min(g5_base, g5_base * 0.78))
    g5_bull = min(0.32, g5_base * 1.18)

    pv_cf_b, pv_tv_b, op_val_base = _run_case(g5_base, w, g_stable, roic_term)
    _, _, op_val_cons = _run_case(g5_cons, w + 0.005, max(0.005, g_stable - 0.005), max(w, roic_term * 0.90))
    _, _, op_val_bull = _run_case(g5_bull, max(0.06, w - 0.005), min(rf, g_stable + 0.003), roic_term * 1.10)

    # Full EV -> Equity Bridge
    roic_lt_wacc = roic_curr < w
    cash_disc_pct = 25.0 if (roic_lt_wacc and not is_bank) else 0.0
    adj_cash_b = max(0.0, float(cash_b)) * (1.0 - cash_disc_pct / 100.0)
    total_debt_bridge_b = max(0.0, float(debt_mv_b)) + max(0.0, float(pv_leases_b)) + max(0.0, float(underfunded_pension_b))
    min_int_mv_b = max(0.0, float(minority_interest_book_b)) * max(1.0, float(sector_median_pbv))
    esop_val_b = black_scholes_esop_value(
        spot_px=spot_px,
        strike_px=float(esop_strike_px) if esop_strike_px else spot_px * 0.75,
        time_to_maturity_yrs=esop_maturity_yrs,
        rf_dec=rf,
        sigma_dec=0.28,
        num_options_b=esop_options_b,
    )
    shares_fd = max(1e-4, float(diluted_shares_b) + max(0.0, float(granted_rsus_b)))

    def _bridge_to_px(op_val_b: float) -> Tuple[float, float]:
        if is_bank:
            eq_b = max(0.05, op_val_b)
        else:
            eq_b = max(
                0.05,
                op_val_b + adj_cash_b + max(0.0, float(cross_holdings_mv_b)) - total_debt_bridge_b - min_int_mv_b - esop_val_b,
            )
        gc_px = eq_b / shares_fd
        distress_rec = max(0.0, gc_px * 0.15)
        weighted_px = ((1.0 - max(0.0, min(0.95, float(p_distress)))) * gc_px) + (max(0.0, min(0.95, float(p_distress))) * distress_rec)
        return (round(eq_b, 2), round(max(0.5, weighted_px), 2))

    eq_cons_b, px_cons = _bridge_to_px(op_val_cons)
    eq_base_b, px_base = _bridge_to_px(op_val_base)
    eq_bull_b, px_bull = _bridge_to_px(op_val_bull)

    # Guarantee monotonic ordering Cons <= Base <= Bull
    px_cons = min(px_cons, px_base)
    px_bull = max(px_bull, px_base)
    mean_px = round((px_cons + px_base + px_bull) / 3.0, 2)
    fair_mos10_px = round(mean_px * 0.90, 2)
    fair_dyn_mos_px = round(mean_px * (1.0 - float(margin_of_safety_pct) / 100.0), 2)

    # Guardrail 4: Sensitivity Matrix ROIC_stable x g_stable (all g <= rf)
    roic_grid = [round(max(w, roic_term * m), 4) for m in (0.80, 1.00, 1.25)]
    g_grid = sorted(list({round(min(rf, max(0.005, g_stable + dg)), 4) for dg in (-0.010, -0.005, 0.0)}))
    while len(g_grid) < 3:
        g_grid.insert(0, round(max(0.005, g_grid[0] - 0.005), 4))
    g_grid = g_grid[-3:]

    sens_rows: List[Dict[str, Any]] = []
    for r_g in roic_grid:
        row_dict: Dict[str, Any] = {"roic_stable_pct": round(r_g * 100.0, 1), "values": {}}
        for g_g in g_grid:
            _, _, op_m = _run_case(g5_base, w, g_g, r_g)
            _, px_m = _bridge_to_px(op_m)
            row_dict["values"][f"{g_g * 100.0:.2f}%"] = px_m
        sens_rows.append(row_dict)

    return {
        "g_stable_pct": round(g_stable * 100.0, 2),
        "rf_cap_pct": round(rf * 100.0, 2),
        "g_stable_capped_by_rf": g_stable <= rf + 1e-9,
        "roic_stable_pct": round(roic_term * 100.0, 1),
        "terminal_reinvestment_rate_pct": round(rr_terminal * 100.0, 1),
        "capex_eq_da_blocked": g_stable > 0.0,
        "nol_b": round(float(nol_b), 2),
        "pv_fcff_b": round(pv_cf_b, 2),
        "pv_tv_b": round(pv_tv_b, 2),
        "operating_value_base_b": round(op_val_base, 2),
        "adjusted_cash_b": round(adj_cash_b, 2),
        "cash_governance_discount_pct": cash_disc_pct,
        "cross_holdings_mv_b": round(max(0.0, float(cross_holdings_mv_b)), 2),
        "total_debt_bridge_b": round(total_debt_bridge_b, 2),
        "minority_interest_mv_b": round(min_int_mv_b, 2),
        "esop_bs_value_b": round(esop_val_b, 3),
        "fully_diluted_shares_b": round(shares_fd, 4),
        "equity_value_base_b": eq_base_b,
        "equity_value_cons_b": eq_cons_b,
        "equity_value_bull_b": eq_bull_b,
        "dcf_conservador_usd": px_cons,
        "dcf_base_usd": px_base,
        "dcf_otimista_usd": px_bull,
        "dcf_range_mean_usd": mean_px,
        "dcf_fair_mos10_usd": fair_mos10_px,
        "dcf_fair_dynamic_mos_usd": fair_dyn_mos_px,
        "dynamic_mos_pct": round(float(margin_of_safety_pct), 1),
        "sensitivity_g_cols": [f"{g_g * 100.0:.2f}%" for g_g in g_grid],
        "sensitivity_matrix": sens_rows,
    }


def compute_high_growth_tam_sanity_check(
    revenue_b: float,
    g_impl_pct: float,
    tam_b: Optional[float],
    sales_to_capital_ratio: float = 1.45,
) -> Dict[str, Any]:
    """Sanity-checks Reverse DCF implied growth against TAM, 10Y Market Share, and Sales-to-Capital."""
    rev = max(0.1, float(revenue_b))
    g_i = float(max(-0.20, min(0.60, g_impl_pct / 100.0)))
    rev_10y = rev * ((1.0 + g_i) ** 10)
    tam = max(rev_10y * 1.15, float(tam_b)) if tam_b and float(tam_b) > 0 else rev * 8.0
    implied_share = (rev_10y / tam) * 100.0
    s2c = max(0.4, float(sales_to_capital_ratio))
    req_capital_10y = max(0.0, (rev_10y - rev) / s2c)
    if implied_share > 45.0:
        status = f"STRETCHED TAM ({implied_share:.1f}% 10Y Share of ${tam:,.0f}B TAM — Unrealistic)"
    elif implied_share > 25.0:
        status = f"DOMINANT LEADER ({implied_share:.1f}% 10Y Share | Sales/Cap {s2c:.2f}x)"
    else:
        status = f"PLAUSIBLE TAM ({implied_share:.1f}% 10Y Share | Needs ${req_capital_10y:,.1f}B Reinvestment)"
    return {
        "tam_b": round(tam, 1),
        "implied_10y_revenue_b": round(rev_10y, 1),
        "implied_10y_market_share_pct": round(implied_share, 1),
        "sales_to_capital_ratio": round(s2c, 2),
        "required_10y_capital_b": round(req_capital_10y, 1),
        "tam_sanity_status": status,
    }


def compute_bank_excess_return_and_fcfe(
    tbv_b: float,
    equity_book_b: float,
    net_income_b: float,
    roe_pct: float,
    ke_pct: float,
    rf_pct: float,
    asset_growth_pct: float = 7.0,
    shares_b: float = 1.0,
) -> Dict[str, Any]:
    """
    Banking & Insurance Valuation Model:
      1. Excess Return Model: Value = TBV + PV(ROE - Ke) * Equity_Book + PV(Terminal Excess Return)
      2. Regulatory FCFE Model: FCFE = Net Income - Delta_Regulatory_Equity, discounted strictly at Ke.
    """
    ke = max(0.06, float(ke_pct) / 100.0)
    rf = max(0.015, float(rf_pct) / 100.0)
    roe = float(roe_pct) / 100.0
    eq_b = max(0.1, float(equity_book_b))
    tbv = max(0.1, float(tbv_b))
    g = float(np.clip(asset_growth_pct / 100.0, 0.01, 0.14))
    g_term = min(rf, ke - 0.03)

    pv_excess = 0.0
    curr_eq = eq_b
    for yr in range(1, 6):
        curr_eq *= (1.0 + g)
        er_yr = (roe - ke) * curr_eq
        pv_excess += er_yr / ((1.0 + ke) ** yr)
    # Fade excess return spread partially in terminal horizon
    term_roe = max(ke, roe * 0.85 + ke * 0.15)
    term_er = ((term_roe - ke) * curr_eq * (1.0 + g_term)) / max(0.025, ke - g_term)
    pv_term_er = term_er / ((1.0 + ke) ** 5)
    excess_equity_val_b = max(tbv * 0.5, tbv + pv_excess + pv_term_er)

    # Regulatory FCFE = Net Income - Delta Equity Required for Growth
    delta_reg_eq_b = eq_b * g
    fcfe_b = float(net_income_b) - delta_reg_eq_b
    if fcfe_b > 0:
        pv_fcfe = sum(fcfe_b * ((1.0 + g) ** yr) / ((1.0 + ke) ** yr) for yr in range(1, 6))
        tv_fcfe = (fcfe_b * ((1.0 + g) ** 5) * (1.0 + g_term)) / max(0.025, ke - g_term)
        fcfe_equity_val_b = pv_fcfe + (tv_fcfe / ((1.0 + ke) ** 5))
    else:
        fcfe_equity_val_b = excess_equity_val_b

    sh = max(1e-4, float(shares_b))
    return {
        "excess_return_equity_b": round(excess_equity_val_b, 2),
        "excess_return_fair_px": round(excess_equity_val_b / sh, 2),
        "regulatory_fcfe_b": round(fcfe_b, 2),
        "fcfe_ddm_fair_px": round(max(1.0, fcfe_equity_val_b / sh), 2),
        "bank_ev_ebitda_vetoed": True,
        "bank_isolated_pe_vetoed": True,
    }


# ==============================================================================
# 4. MULTIPLES CONSISTENCY, COMPANION GATES, EVA GAMING, SOTP & GOVERNANCE FLAGS
# ==============================================================================

_CROSS_ENTITY_MULTIPLES = {"P/EBITDA", "P/SALES", "P/EBIT", "PRICE/EBITDA", "PRICE/SALES", "PRICE/EBIT"}


def validate_multiple_consistency(multiple_name: str) -> Dict[str, Any]:
    """Blocks numerator/denominator scope mismatches such as P/EBITDA or P/Sales."""
    norm = (multiple_name or "").strip().upper().replace(" ", "")
    if norm in _CROSS_ENTITY_MULTIPLES or ("P/" in norm and any(x in norm for x in ("EBITDA", "EBIT", "SALES", "REVENUE"))):
        return {
            "valid": False,
            "multiple": multiple_name,
            "error": f"Blocked inconsistent cross-entity multiple '{multiple_name}' (use EV/EBITDA, EV/EBIT, EV/Sales, or Equity-to-Equity P/E & P/B).",
        }
    return {"valid": True, "multiple": multiple_name, "error": ""}


def evaluate_companion_variable_guards(
    pb_curr: float,
    roe_pct: float,
    ke_pct: float,
    pegy_val: float,
    sector_vertical: str,
) -> Dict[str, Any]:
    """
    Companion variable checks:
      - P/BV < 1.0x ONLY enables buy if ROE > Ke (else Value Trap / Structural Veto).
      - PEG / PEGY displays high-risk alert when Ke is elevated (>11.5%) or ROE is weak (<12%).
    """
    pb = float(pb_curr)
    roe = float(roe_pct)
    ke = float(ke_pct)
    pb_under_1 = pb < 1.0
    pb_under_1_buy_enabled = pb_under_1 and (roe > ke)

    if pb_under_1 and pb_under_1_buy_enabled:
        pb_status = f"APPROVED P/B < 1.0x ({pb:.2f}x) WITH ROE {roe:.1f}% > Ke {ke:.1f}% (Deep Value)"
    elif pb_under_1:
        pb_status = f"VETO: P/B < 1.0x ({pb:.2f}x) WITH ROE {roe:.1f}% <= Ke {ke:.1f}% (Value Trap)"
    else:
        pb_status = f"P/B {pb:.2f}x >= 1.0x (ROE {roe:.1f}% vs Ke {ke:.1f}%)"

    risk_reasons: List[str] = []
    if ke > 11.5:
        risk_reasons.append(f"Elevated Ke ({ke:.1f}% > 11.5%) compresses warranted PEGY")
    if roe < 12.0:
        risk_reasons.append(f"Low ROE ({roe:.1f}% < 12.0%) weakens intrinsic reinvestment quality")
    if (sector_vertical or "").upper() == "FINANCIAL_BANK" and pegy_val <= 1.0 and pb_under_1 and not pb_under_1_buy_enabled:
        risk_reasons.append("Bank P/B < 1.0 without ROE > Ke overrides cheap Financial PEGY")

    return {
        "pb_under_1": pb_under_1,
        "pb_under_1_buy_enabled": pb_under_1_buy_enabled,
        "pb_companion_status": pb_status,
        "pegy_risk_alert": bool(risk_reasons),
        "pegy_risk_message": "; ".join(risk_reasons) if risk_reasons else "OK (Ke & ROE Companion Fit)",
    }


def evaluate_eva_and_gaming_alerts(
    *,
    nopat_b: float,
    invested_capital_b: float,
    roic_pct: float,
    wacc_pct: float,
    capex_b: float,
    da_b: float,
    rd_to_sales_pct: float = 0.0,
    dupont_leverage_x: float = 1.5,
    goodwill_b: float = 0.0,
    is_bank: bool = False,
    net_income_b: float = 0.0,
    equity_book_b: float = 0.0,
) -> Dict[str, Any]:
    """
    Computes EVA = (ROIC - WACC) * Invested Capital (or (ROE - Ke) * Equity for Banks)
    and flags the 3 short-term EVA gaming traps:
      1. CapEx / R&D starvation to artificially depress IC and boost near-term EVA
      2. Big-Bath / Goodwill & IC write-downs inflating post-charge ROIC
      3. Balance-sheet leverage / buyback-compressed Book Equity distortion
    """
    if is_bank:
        ic = max(0.1, float(equity_book_b))
        cap_charge = ic * (float(wacc_pct) / 100.0)
        eva_b = float(net_income_b) - cap_charge
    else:
        ic = max(0.1, float(invested_capital_b))
        cap_charge = ic * (float(wacc_pct) / 100.0)
        eva_b = float(nopat_b) - cap_charge

    alerts: List[str] = []
    capex_da_ratio = (abs(float(capex_b)) / max(0.01, abs(float(da_b)))) if float(da_b) > 0 else 1.1
    if not is_bank and capex_da_ratio < 0.85 and float(rd_to_sales_pct) < 2.0:
        alerts.append(
            f"Game 1 — Growth Trade-off Game (CapEx/R&D Starvation): CapEx/D&A {capex_da_ratio:.2f}x < 0.85x starves asset base to pad short-term EVA"
        )
    if not is_bank and (float(dupont_leverage_x) > 4.5 or float(wacc_pct) > 11.5):
        alerts.append(
            f"Game 2 — Risk Game (High Leverage / Elevated Risk Raising WACC): Leverage {dupont_leverage_x:.1f}x / WACC {wacc_pct:.2f}% risks pursuing EVA at higher capital cost"
        )
    if not is_bank and float(goodwill_b) <= 0.01 and float(roic_pct) > 45.0:
        alerts.append(
            "Game 3 — Capital Invested Game (Off-Balance-Sheet / IC Compression): Verify ROIC is not inflated by off-balance-sheet assets or prior IC write-offs"
        )

    return {
        "invested_capital_b": round(ic, 2),
        "capital_charge_b": round(cap_charge, 2),
        "eva_usd_b": round(eva_b, 2),
        "eva_pct_of_ic": round((eva_b / ic) * 100.0, 2),
        "eva_gaming_alerts": alerts,
        "eva_gaming_status": "Clean EVA (Zero Gaming Flags)" if not alerts else f"{len(alerts)} Short-Term EVA Warning(s)",
    }


def compute_sotp_v2(
    segments: List[Dict[str, Any]],
    corporate_overhead_annual_b: float,
    wacc_dec: float,
    marginal_tax_rate: float,
    shares_b: float,
    apply_conglomerate_discount: bool = False,
    conglomerate_discount_pct: float = 12.0,
    dcf_intrinsic_base_usd: Optional[float] = None,
) -> Dict[str, Any]:
    """
    SOTP V2:
      - Subtracts PV of unallocated central corporate overhead from segment sum
      - Computes Activist Mode (exit multiples) vs. Passive Mode (intrinsic DCF)
      - Supports optional ~12% conglomerate discount when multi-segment (>=3 units)
    """
    gross_per_share = sum(float(s.get("segment_val_per_share") or 0.0) for s in segments)
    sh = max(1e-4, float(shares_b))
    pv_overhead_b = (max(0.0, float(corporate_overhead_annual_b)) * (1.0 - float(marginal_tax_rate))) / max(0.05, float(wacc_dec))
    overhead_ps = pv_overhead_b / sh

    activist_net_ps = max(0.5, gross_per_share - overhead_ps)
    if dcf_intrinsic_base_usd is not None and float(dcf_intrinsic_base_usd) > 0:
        passive_net_ps = max(0.5, float(dcf_intrinsic_base_usd))
    else:
        passive_net_ps = activist_net_ps
    cong_disc_applied = bool(apply_conglomerate_discount and len(segments) >= 3)
    disc_mult = (1.0 - float(conglomerate_discount_pct) / 100.0) if cong_disc_applied else 1.0

    return {
        "sotp_gross_per_share": round(gross_per_share, 2),
        "corporate_overhead_pv_b": round(pv_overhead_b, 2),
        "corporate_overhead_per_share": round(overhead_ps, 2),
        "sotp_activist_multiples_usd": round(activist_net_ps * disc_mult, 2),
        "sotp_passive_dcf_usd": round(passive_net_ps * disc_mult, 2),
        "conglomerate_discount_applied": cong_disc_applied,
        "conglomerate_discount_pct": round(float(conglomerate_discount_pct), 1) if cong_disc_applied else 0.0,
        "sotp_fair_price_usd": round(activist_net_ps * disc_mult, 2),
    }


def build_qualitative_governance_flags(
    *,
    current_price: float,
    intrinsic_fair_value: float,
    buyback_yield_pct: float,
    net_share_dilution_pct: float,
    acquisitions_cash_b: float,
    fco_b: float,
    debt_to_ebitda: float,
    moat_type: str,
    gm_5y_delta_pp: float,
    roic_gt_wacc: bool,
    sector_vertical: str,
) -> Dict[str, Any]:
    """
    Produces UI & PDF institutional governance checklists:
      - Buyback Value Creation Flag (only accretive below intrinsic fair value)
      - SEO Dilution Warning
      - 7 Sins of M&A Checklist
      - Real Options Exclusivity Rule
      - 3P Test (Possible / Plausible / Probable) & Narrative Status (Intact / Change / Shift / Break)
    """
    px = max(0.01, float(current_price))
    fv = max(0.01, float(intrinsic_fair_value))
    bb_y = float(buyback_yield_pct)
    if bb_y <= 0.15:
        buyback_flag = "Neutral / Minimal Share Repurchases"
    elif px <= fv:
        buyback_flag = f"VALUE-ACCRETIVE BUYBACK (Price ${px:,.2f} <= Fair Value ${fv:,.2f})"
    else:
        buyback_flag = f"VALUE-DILUTIVE BUYBACK ALERT (Repurchasing above Fair Value ${fv:,.2f})"

    dil = float(net_share_dilution_pct)
    if dil > 1.5 or bb_y < -1.0:
        seo_flag = f"SEO / DILUTION WARNING (+{max(dil, -bb_y):.1f}% Share Count Expansion)"
    else:
        seo_flag = "Clean (No Dilutive SEO / Share Float Contained)"

    acq_ratio = (abs(float(acquisitions_cash_b)) / max(0.1, float(fco_b))) * 100.0 if fco_b > 0 else 0.0
    ma_7_sins = [
        {"sin": "1. Risk Transfer (Using Acquirer WACC on Riskier Target)", "status": "Pass (Disciplined Target Risk Match)" if roic_gt_wacc else "Audit Target Risk WACC"},
        {"sin": "2. Debt Subsidy (Paying Seller for Acquirer Debt Capacity)", "status": "Pass" if debt_to_ebitda <= 3.0 else f"Alert (D/EBITDA {debt_to_ebitda:.1f}x)"},
        {"sin": "3. Automatic Control Premium (20% Paid on Well-Run Target)", "status": "Pass" if acq_ratio < 35.0 else "Audit Control Value"},
        {"sin": "4. Unquantified Synergy Handover (100% Given to Seller)", "status": "Pass (Synergies Retained)" if (acq_ratio < 35.0 and roic_gt_wacc) else "Audit Synergies"},
        {"sin": "5. Bubble Transaction Multiples (Overheated Peer Comps)", "status": "Flagged in Net CapEx" if acq_ratio >= 20.0 else "Organic Discipline"},
        {"sin": "6. Hubris / Me-Tooism (Verdict Before Judgment)", "status": "Pass (Core Moat Focused)" if "wide moat" in (moat_type or "").lower() else "Monitor Scope"},
        {"sin": "7. Absence of Post-Deal Accountability (Unverified Realized Synergies)", "status": "Monitored via Post-M&A Margin" if gm_5y_delta_pp >= -1.5 else "Margin Erosion Risk"},
    ]

    has_exclusive_moat = "wide moat" in (moat_type or "").lower() or any(
        k in (moat_type or "").lower() for k in ("monopoly", "patent", "network", "duopoly")
    )
    real_options_flag = (
        "Exclusivity Rule Satisfied (Proprietary Patent / Network Moat enables Real Options value)"
        if has_exclusive_moat
        else "Exclusivity Rule Failed — Exclude Real Options premium (Non-exclusive / Competitive market)"
    )

    if roic_gt_wacc and gm_5y_delta_pp >= -1.5 and has_exclusive_moat:
        test_3p = "PROBABLE (Passes Possible + Plausible + Probable 3P Gate)"
        narrative_status = "NARRATIVE INTACT (Hold Compounding Thesis)"
    elif roic_gt_wacc and gm_5y_delta_pp >= -4.0:
        test_3p = "PLAUSIBLE (Core Economics Intact — Monitor Margin Trajectory)"
        narrative_status = "NARRATIVE SHIFT (Watch Competitive Dynamics)"
    else:
        test_3p = "QUESTIONABLE / FAIL (3P Cash-Flow Probability Weakened)"
        narrative_status = "NARRATIVE BREAK ALERT (Review Thesis / Exit Criteria)"

    return {
        "buyback_value_flag": buyback_flag,
        "seo_dilution_flag": seo_flag,
        "ma_7_sins_checklist": ma_7_sins,
        "real_options_exclusivity_flag": real_options_flag,
        "test_3p_status": test_3p,
        "narrative_status": narrative_status,
        "compounder_exit_rule": (
            "Exit ONLY on Narrative Break / Moat Loss (0% Valuation Pruning)"
            if (sector_vertical or "").upper() == "TECH_HIGH_GROWTH"
            else "50% Trim above Sector Median Trigger or Narrative Break"
        ),
    }
