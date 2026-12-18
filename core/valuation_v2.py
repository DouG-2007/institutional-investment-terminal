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


def _to_finite(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


# ==============================================================================
# 1. AUTONOMOUS DISCOUNT RATES (NO BETA IN Ke/WACC/RANKING), CRP, RATING, kD, APV
# ==============================================================================

def compute_dynamic_crp(
    country_code: str,
    rf_usd_pct: Optional[float],
    sovereign_usd_yield_pct: Optional[float] = None,
    live_fetch: bool = True,
) -> Dict[str, Any]:
    """
    Computes Country Risk Premium dynamically with zero external spreadsheets:
      CRP_t = Default_Spread_Sovereign * (sigma_Equity_Country / sigma_Bond_EM)
    Uses live rolling 1-2y ETF volatility ratio when live_fetch=True; emits
    vol_ratio=None (vol_source='UNAVAILABLE') when live feeds fail.
    When live_fetch=False (deterministic unit-test mode), uses 1.50x baseline.
    """
    cc = (country_code or "US").strip().upper()
    rf_usd_v = _to_finite(rf_usd_pct)
    sov_usd_v = _to_finite(sovereign_usd_yield_pct)

    default_spread: Optional[float]
    if sov_usd_v is not None:
        if rf_usd_v is None:
            default_spread = None
            spread_source = "UNAVAILABLE_RF_USD"
        else:
            default_spread = max(0.0, sov_usd_v - rf_usd_v)
            spread_source = "LIVE_SOVEREIGN_USD_SPREAD"
    else:
        default_spread = float(STATIC_SOVEREIGN_DEFAULT_SPREAD_PCT.get(cc, 0.0))
        spread_source = "STATIC_SOVEREIGN_TABLE"

    if default_spread is None:
        return {
            "country_code": cc,
            "default_spread_pct": None,
            "vol_ratio": None,
            "vol_source": "UNAVAILABLE",
            "crp_full_pct": None,
            "source": f"{spread_source} + UNAVAILABLE",
        }

    if default_spread <= 0.0:
        return {
            "country_code": cc,
            "default_spread_pct": 0.0,
            "vol_ratio": 1.0,
            "vol_source": "ZERO_SOVEREIGN_RISK",
            "crp_full_pct": 0.0,
            "source": "ZERO_SOVEREIGN_RISK",
        }

    if not live_fetch:
        vol_ratio: Optional[float] = 1.50
        vol_source = "STATIC_DETERMINISTIC_1.5X"
    else:
        vol_info = fetch_country_equity_bond_vol_ratio(cc)
        vr_raw = _to_finite(vol_info.get("vol_ratio")) if isinstance(vol_info, dict) else None
        if vr_raw is not None and vr_raw > 0:
            vol_ratio = vr_raw
            vol_source = str(vol_info.get("source") or "LIVE_YAHOO_2Y_VOL_RATIO")
        else:
            vol_ratio = None
            vol_source = str((vol_info or {}).get("source") or "UNAVAILABLE")

    crp_full = round(default_spread * vol_ratio, 2) if vol_ratio is not None else None
    return {
        "country_code": cc,
        "default_spread_pct": round(default_spread, 2),
        "vol_ratio": round(vol_ratio, 3) if vol_ratio is not None else None,
        "vol_source": vol_source,
        "crp_full_pct": crp_full,
        "source": f"{spread_source} + {vol_source}",
    }


def convert_rate_inflation_parity(
    rate_usd_pct: Optional[float],
    rf_usd_pct: Optional[float],
    local_currency: str = "USD",
    rf_local_10y_pct: Optional[float] = None,
    sovereign_default_spread_pct: Optional[float] = 0.0,
    live_fetch: bool = False,
) -> Optional[float]:
    """
    Converts a USD nominal discount rate into a local-currency nominal rate
    via International Fisher / Inflation Parity after stripping sovereign default
    spread from the local 10Y sovereign yield:
      rf_local_clean = Yield_10Y_Local - Sovereign_Default_Spread
      r_local = (1 + r_USD) * ((1 + rf_local_clean) / (1 + rf_USD_10Y)) - 1
    """
    r_usd_v = _to_finite(rate_usd_pct)
    if r_usd_v is None:
        return None
    ccy = (local_currency or "USD").strip().upper()[:3]
    if ccy == "USD":
        return round(r_usd_v, 2)
    rf_usd_v = _to_finite(rf_usd_pct)
    if rf_usd_v is None:
        return None
    r_usd = r_usd_v / 100.0
    rf_usd = max(0.002, rf_usd_v / 100.0)
    rf_loc_in = _to_finite(rf_local_10y_pct)
    if rf_loc_in is not None:
        rf_loc_pct = rf_loc_in
    else:
        live_yields = fetch_live_sovereign_10y_yields() if live_fetch else {}
        if ccy in live_yields:
            rf_loc_pct = float(live_yields[ccy])
        else:
            rf_loc_pct = float(STATIC_LOCAL_10Y_YIELD_PCT.get(ccy, rf_usd_v))
    sov_def = max(0.0, _to_finite(sovereign_default_spread_pct) or 0.0)
    rf_loc_clean_pct = max(0.5, rf_loc_pct - sov_def)
    rf_loc = max(0.001, rf_loc_clean_pct / 100.0)
    r_local = ((1.0 + r_usd) * ((1.0 + rf_loc) / (1.0 + rf_usd))) - 1.0
    return round(max(0.02, r_local) * 100.0, 2)


def compute_autonomous_ke(
    rf_pct: Optional[float],
    country_code: str = "US",
    em_lambda: Optional[float] = 0.0,
    hurdle_mode: str = "hybrid",
    hurdle_floor_pct: Optional[float] = 9.5,
    erp_spread_pct: Optional[float] = 5.0,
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
    Accepts `rf_pct=None` / `erp_spread_pct=None` cleanly, returning `ke_usd_pct=None` + diagnostic.
    """
    floor_v = _to_finite(hurdle_floor_pct)
    floor_clamped = float(max(9.0, min(10.5, floor_v if floor_v is not None else 9.5)))
    lam = float(max(0.0, min(1.0, _to_finite(em_lambda) or 0.0)))
    rf_val = _to_finite(rf_pct)
    erp_val = _to_finite(erp_spread_pct)
    if rf_val is None or erp_val is None:
        missing = []
        if rf_val is None:
            missing.append("rf_pct")
        if erp_val is None:
            missing.append("erp_spread_pct")
        return {
            "ke_usd_pct": None,
            "ke_local_pct": None,
            "ke_base_pct": None,
            "rf_pct": round(rf_val, 2) if rf_val is not None else None,
            "erp_spread_pct": round(erp_val, 2) if erp_val is not None else None,
            "hurdle_floor_pct": round(floor_clamped, 2),
            "hurdle_mode_used": "UNAVAILABLE",
            "ke_uses_beta": False,
            "country_code": (country_code or "US").strip().upper(),
            "em_lambda": round(lam, 2),
            "crp_full_pct": None,
            "crp_applied_pct": None,
            "sovereign_default_spread_pct": None,
            "vol_ratio_eq_to_bond": None,
            "vol_source": "UNAVAILABLE",
            "crp_source": "UNAVAILABLE",
            "diagnostic": f"Unavailable required Ke input(s): {', '.join(missing)}",
        }

    pure_spread = rf_val + erp_val
    if hurdle_mode == "pure_spread" and rf_val < 2.5:
        ke_base_pct = pure_spread
        mode_used = "PURE_SPREAD_LOW_RF"
    else:
        ke_base_pct = max(floor_clamped, pure_spread)
        mode_used = "HYBRID_FLOOR_USD"

    crp_info = compute_dynamic_crp(
        country_code=country_code,
        rf_usd_pct=rf_val,
        sovereign_usd_yield_pct=sovereign_usd_yield_pct,
        live_fetch=live_fetch,
    )
    crp_full = _to_finite(crp_info.get("crp_full_pct"))
    diagnostic: Optional[str] = None
    if lam == 0.0:
        crp_applied_pct: Optional[float] = 0.0
        ke_usd_pct: Optional[float] = round(ke_base_pct, 2)
    elif crp_full is not None:
        crp_applied_pct = round(lam * crp_full, 2)
        ke_usd_pct = round(ke_base_pct + crp_applied_pct, 2)
    else:
        crp_applied_pct = None
        ke_usd_pct = None
        diagnostic = f"Country equity/bond vol ratio unavailable for {crp_info['country_code']}"

    ke_local_pct = convert_rate_inflation_parity(
        rate_usd_pct=ke_usd_pct,
        rf_usd_pct=rf_val,
        local_currency=local_currency,
        rf_local_10y_pct=rf_local_10y_pct,
        sovereign_default_spread_pct=crp_info.get("default_spread_pct"),
        live_fetch=live_fetch,
    )

    out_ke: Dict[str, Any] = {
        "ke_usd_pct": ke_usd_pct,
        "ke_local_pct": ke_local_pct,
        "ke_base_pct": round(ke_base_pct, 2),
        "rf_pct": round(rf_val, 2),
        "erp_spread_pct": round(erp_val, 2),
        "hurdle_floor_pct": round(floor_clamped, 2),
        "hurdle_mode_used": mode_used,
        "ke_uses_beta": False,
        "country_code": crp_info["country_code"],
        "em_lambda": round(lam, 2),
        "crp_full_pct": crp_info["crp_full_pct"],
        "crp_applied_pct": crp_applied_pct,
        "sovereign_default_spread_pct": crp_info["default_spread_pct"],
        "vol_ratio_eq_to_bond": crp_info["vol_ratio"],
        "vol_source": crp_info.get("vol_source", "UNAVAILABLE"),
        "crp_source": crp_info["source"],
    }
    if diagnostic:
        out_ke["diagnostic"] = diagnostic
    return out_ke


def compute_synthetic_rating_and_kd(
    interest_coverage_x: Optional[float],
    market_cap_b: Optional[float],
    rf_pct: Optional[float],
    country_default_spread_pct: Optional[float] = 0.0,
    em_lambda: Optional[float] = 0.0,
    marginal_tax_rate: Optional[float] = 0.21,
    live_oas_map: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """
    Assigns a scale-calibrated Synthetic Credit Rating from Interest Coverage
    (Large Cap >$5B vs Small/Emerging <=$5B) and computes Cost of Debt:
      kD_pre_tax = rf_t + Credit_Spread(OAS) + lambda_EM * Default_Spread_Sov
    Never relies on historical balance-sheet interest rates.
    """
    icov = _to_finite(interest_coverage_x)
    mcap = _to_finite(market_cap_b)
    rf_v = _to_finite(rf_pct)
    t_marg_in = _to_finite(marginal_tax_rate)
    t_marg = float(max(0.0, min(0.50, t_marg_in if t_marg_in is not None else 0.21)))
    if icov is None or mcap is None or mcap <= 0.0 or rf_v is None:
        return {
            "synthetic_rating": "UNAVAILABLE",
            "scale_tier": "UNAVAILABLE",
            "credit_spread_pct": None,
            "sovereign_spread_applied_pct": None,
            "kd_pre_tax_pct": None,
            "kd_after_tax_pct": None,
            "marginal_tax_rate": round(t_marg, 3),
            "p_distress": None,
            "diagnostic": "Missing Interest Coverage, Market Cap, or Rf for Synthetic Rating / kD",
        }

    ladder = _LARGE_CAP_ICOV_LADDER if mcap > 5.0 else _SMALL_CAP_ICOV_LADDER
    rating = "D"
    for threshold, tier in ladder:
        if icov >= threshold:
            rating = tier
            break

    oas_map = live_oas_map if live_oas_map is not None else STATIC_CREDIT_OAS_FALLBACK_PCT
    credit_spread = float(oas_map.get(rating, STATIC_CREDIT_OAS_FALLBACK_PCT.get(rating, 1.55)))
    lam = float(max(0.0, min(1.0, _to_finite(em_lambda) or 0.0)))
    sov_spread = _to_finite(country_default_spread_pct) or 0.0
    sov_add = round(lam * sov_spread, 2)
    kd_pre_tax_pct = round(rf_v + credit_spread + sov_add, 2)
    kd_after_tax_pct = round(kd_pre_tax_pct * (1.0 - t_marg), 2)
    p_distress = float(RATING_DISTRESS_PROB.get(rating, 0.02))

    return {
        "synthetic_rating": rating,
        "scale_tier": "Large Cap (>$5B)" if mcap > 5.0 else "Small/Emerging (<=$5B)",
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
    market_cap_b: Optional[float],
    debt_mv_b: Optional[float],
    ke_pct: Optional[float],
    kd_pre_tax_pct: Optional[float],
    marginal_tax_rate: Optional[float] = 0.21,
    is_bank: bool = False,
) -> Dict[str, Any]:
    """
    Computes WACC strictly with Market Value weights E/(D_mv+E) & D_mv/(D_mv+E).
    In Banking (`is_bank=True`), deposits are operating liabilities, so hurdle = 100% Ke
    even when `debt_mv_b` or `kd_pre_tax_pct` is `None`.
    """
    ke_v = _to_finite(ke_pct)
    kd_v = _to_finite(kd_pre_tax_pct)
    mcap_v = _to_finite(market_cap_b)
    dmv_v = _to_finite(debt_mv_b)
    t_marg_in = _to_finite(marginal_tax_rate)
    t_marg = float(max(0.0, min(0.50, t_marg_in if t_marg_in is not None else 0.21)))

    if is_bank:
        if ke_v is None:
            return {
                "wacc_pct": None,
                "ke_pct": None,
                "kd_pre_tax_pct": round(kd_v, 2) if kd_v is not None else None,
                "kd_after_tax_pct": round(kd_v * (1.0 - t_marg), 2) if kd_v is not None else None,
                "equity_weight_pct": 100.0,
                "debt_weight_pct": 0.0,
                "debt_to_value_pct": 0.0,
                "weights_basis": "UNAVAILABLE",
                "diagnostic": "Missing Ke for Bank WACC",
            }
        ke_val = round(ke_v, 2)
        return {
            "wacc_pct": ke_val,
            "ke_pct": ke_val,
            "kd_pre_tax_pct": round(kd_v, 2) if kd_v is not None else None,
            "kd_after_tax_pct": round(kd_v * (1.0 - t_marg), 2) if kd_v is not None else None,
            "equity_weight_pct": 100.0,
            "debt_weight_pct": 0.0,
            "debt_to_value_pct": 0.0,
            "weights_basis": "BANK_PURE_KE_100PCT_EQUITY",
        }

    if mcap_v is None or mcap_v <= 0.0 or dmv_v is None or ke_v is None or kd_v is None:
        return {
            "wacc_pct": None,
            "ke_pct": round(ke_v, 2) if ke_v is not None else None,
            "kd_pre_tax_pct": round(kd_v, 2) if kd_v is not None else None,
            "kd_after_tax_pct": round(kd_v * (1.0 - t_marg), 2) if kd_v is not None else None,
            "equity_weight_pct": None,
            "debt_weight_pct": None,
            "debt_to_value_pct": None,
            "weights_basis": "UNAVAILABLE",
            "diagnostic": "Missing Market Cap, Debt MV, Ke, or kD for Market-Value WACC",
        }

    e_mv = mcap_v
    d_mv = max(0.0, dmv_v)
    tot_v = e_mv + d_mv
    w_e = e_mv / tot_v
    w_d = d_mv / tot_v
    ke_dec = ke_v / 100.0
    kd_at_dec = (kd_v / 100.0) * (1.0 - t_marg)
    wacc_pct = round((w_e * ke_dec + w_d * kd_at_dec) * 100.0, 2)
    return {
        "wacc_pct": wacc_pct,
        "ke_pct": round(ke_v, 2),
        "kd_pre_tax_pct": round(kd_v, 2),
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
    spot_px: Optional[float],
    nopat_b: Optional[float],
    fcff_b: Optional[float],
    wacc_dec: Optional[float],
    rf_dec: Optional[float],
    g_5y_dec: Optional[float],
    g_stable_input_dec: Optional[float],
    roic_dec: Optional[float],
    roic_stable_dec: Optional[float] = None,
    effective_tax_rate: Optional[float] = 0.18,
    marginal_tax_rate: Optional[float] = 0.21,
    nol_b: Optional[float] = 0.0,
    cash_b: Optional[float] = 0.0,
    cross_holdings_mv_b: Optional[float] = 0.0,
    debt_mv_b: Optional[float] = 0.0,
    pv_leases_b: Optional[float] = 0.0,
    underfunded_pension_b: Optional[float] = 0.0,
    minority_interest_book_b: Optional[float] = 0.0,
    sector_median_pbv: Optional[float] = 2.0,
    esop_options_b: Optional[float] = 0.0,
    esop_strike_px: Optional[float] = None,
    esop_maturity_yrs: Optional[float] = 4.5,
    esop_vol_dec: Optional[float] = None,
    diluted_shares_b: Optional[float] = 1.0,
    granted_rsus_b: Optional[float] = 0.0,
    p_distress: Optional[float] = 0.0,
    margin_of_safety_pct: Optional[float] = 10.0,
    is_bank: bool = False,
) -> Dict[str, Any]:
    """
    Intrinsic DCF V2 enforcing:
      Guardrail 1: g_stable <= rf
      Guardrail 2: Blocks CapEx == D&A when g > 0 via Reinvestment Rate = g / ROIC_stable
      Guardrail 3: NOL shield offset early on + tax rate convergence to marginal rate in perpetuity
      Guardrail 4: 3x3 sensitivity matrix ROIC_stable x g_stable
    Supports negative base & explicit-period FCFFs (years 1-5) and negative explicit 5Y growth,
    clamping only normalized terminal FCFF > 0, and uses a $0.00 bankruptcy floor.
    """
    spot_v = _to_finite(spot_px)
    nopat_v = _to_finite(nopat_b)
    fcff_v = _to_finite(fcff_b)
    wacc_v = _to_finite(wacc_dec)
    rf_v = _to_finite(rf_dec)
    g5_v = _to_finite(g_5y_dec)
    g_stab_v = _to_finite(g_stable_input_dec)
    roic_v = _to_finite(roic_dec)
    shares_v = _to_finite(diluted_shares_b)

    if (
        spot_v is None or spot_v <= 0.0
        or nopat_v is None
        or fcff_v is None
        or wacc_v is None
        or rf_v is None
        or g5_v is None
        or g_stab_v is None
        or roic_v is None
        or shares_v is None or shares_v <= 0.0
    ):
        return {
            "status": "UNAVAILABLE",
            "g_stable_pct": None,
            "rf_cap_pct": round(rf_v * 100.0, 2) if rf_v is not None else None,
            "g_stable_capped_by_rf": None,
            "roic_stable_pct": None,
            "terminal_reinvestment_rate_pct": None,
            "capex_eq_da_blocked": None,
            "nol_b": _to_finite(nol_b),
            "pv_fcff_b": None,
            "pv_tv_b": None,
            "operating_value_base_b": None,
            "adjusted_cash_b": None,
            "cash_governance_discount_pct": None,
            "cross_holdings_mv_b": None,
            "total_debt_bridge_b": None,
            "minority_interest_mv_b": None,
            "esop_bs_value_b": None,
            "esop_vol_assumed_pct": None,
            "esop_vol_source": "UNAVAILABLE",
            "esop_strike_source": "UNAVAILABLE",
            "fully_diluted_shares_b": None,
            "equity_value_base_b": None,
            "equity_value_cons_b": None,
            "equity_value_bull_b": None,
            "dcf_conservador_usd": None,
            "dcf_base_usd": None,
            "dcf_otimista_usd": None,
            "dcf_range_mean_usd": None,
            "dcf_fair_mos10_usd": None,
            "dcf_fair_dynamic_mos_usd": None,
            "dynamic_mos_pct": _to_finite(margin_of_safety_pct),
            "sensitivity_g_cols": [],
            "sensitivity_matrix": [],
            "diagnostic": "Missing or invalid required DCF scalar inputs (spot, NOPAT, FCFF, WACC, Rf, growth, ROIC, or shares)",
        }

    eff_tax = _to_finite(effective_tax_rate)
    eff_tax_val = float(max(0.0, min(0.50, eff_tax if eff_tax is not None else 0.18)))
    marg_tax = _to_finite(marginal_tax_rate)
    marg_tax_val = float(max(0.0, min(0.50, marg_tax if marg_tax is not None else 0.21)))
    nol_val = max(0.0, _to_finite(nol_b) or 0.0)
    cash_val = max(0.0, _to_finite(cash_b) or 0.0)
    cross_val = max(0.0, _to_finite(cross_holdings_mv_b) or 0.0)
    debt_mv_val = max(0.0, _to_finite(debt_mv_b) or 0.0)
    pv_leases_val = max(0.0, _to_finite(pv_leases_b) or 0.0)
    pension_val = max(0.0, _to_finite(underfunded_pension_b) or 0.0)
    min_int_val = max(0.0, _to_finite(minority_interest_book_b) or 0.0)
    sec_pbv_val = max(1.0, _to_finite(sector_median_pbv) or 2.0)
    esop_opt_clean = max(0.0, _to_finite(esop_options_b) or 0.0)
    esop_mat_val = max(0.1, _to_finite(esop_maturity_yrs) or 4.5)
    rsus_val = max(0.0, _to_finite(granted_rsus_b) or 0.0)
    p_d_in = max(0.0, min(0.95, _to_finite(p_distress) or 0.0))
    mos_pct_val = max(0.0, min(50.0, _to_finite(margin_of_safety_pct) if _to_finite(margin_of_safety_pct) is not None else 10.0))

    w = max(0.065, wacc_v)
    rf = max(0.0, rf_v)
    # Guardrail 1: g_stable <= rf (and safely below WACC), >= 0.0
    g_stable = min(g_stab_v, rf, w - 0.025)
    g_stable = max(0.0, g_stable)

    roic_curr = max(w * 0.6, roic_v)
    roic_stab_in = _to_finite(roic_stable_dec)
    roic_term = max(w, roic_stab_in if roic_stab_in is not None else min(roic_curr, max(w + 0.02, 0.14)))

    base_nopat = nopat_v
    base_fcff = fcff_v
    if base_nopat > 0.0:
        implied_rr_curr = float(np.clip(1.0 - (base_fcff / base_nopat), 0.05, 2.50))
    else:
        implied_rr_curr = 1.35
    # Guardrail 2: Terminal reinvestment = g_stable / ROIC_stable whenever g_stable > 0
    rr_terminal = float(np.clip(g_stable / max(0.05, roic_term), 0.05, 0.65)) if g_stable > 0 else 0.0

    def _run_case(g5: float, w_case: float, g_term_case: float, roic_term_case: float) -> Tuple[float, float, float]:
        g_t_c = max(0.0, min(g_term_case, rf, w_case - 0.025))
        rr_t_c = float(np.clip(g_t_c / max(0.05, roic_term_case), 0.05, 0.65)) if g_t_c > 0 else 0.0
        pv_cf = 0.0
        rem_nol = nol_val

        if base_nopat > 0.0:
            ebit_pretax = base_nopat / max(0.50, 1.0 - eff_tax_val)
            for yr in range(1, 11):
                g_yr = g5 if yr <= 5 else (g5 - ((g5 - g_t_c) * ((yr - 5) / 5.0)))
                ebit_pretax *= (1.0 + g_yr)

                # Guardrail 3: NOL shield & linear convergence to marginal tax rate
                tax_yr = eff_tax_val + (marg_tax_val - eff_tax_val) * (yr / 10.0)
                taxable_ebit = ebit_pretax
                if rem_nol > 0.0 and taxable_ebit > 0.0:
                    shield_used = min(rem_nol, taxable_ebit)
                    taxable_ebit -= shield_used
                    rem_nol -= shield_used
                nopat_yr = ebit_pretax - (taxable_ebit * tax_yr)

                rr_yr = implied_rr_curr + (rr_t_c - implied_rr_curr) * (yr / 10.0)
                # Explicit-period FCFF may be negative (heavy reinvestment / high growth)
                fcff_yr = nopat_yr * (1.0 - rr_yr)
                pv_cf += fcff_yr / ((1.0 + w_case) ** yr)

            # Year-11 normalized terminal NOPAT & FCFF using strict g / ROIC_stable reinvestment
            nopat_11 = (ebit_pretax * (1.0 + g_t_c)) * (1.0 - marg_tax_val)
            fcff_11 = max(0.01, nopat_11 * (1.0 - rr_t_c))
        else:
            # Negative base NOPAT: transition explicit FCFF from negative base toward positive Year-10 steady state
            target_nopat_10 = max(0.05, abs(base_nopat) * 0.5) * ((1.0 + g5) ** 5)
            start_fcff = min(base_fcff, base_nopat)
            for yr in range(1, 11):
                fcff_yr = start_fcff + (target_nopat_10 * (1.0 - rr_t_c) - start_fcff) * (yr / 10.0)
                pv_cf += fcff_yr / ((1.0 + w_case) ** yr)
            nopat_11 = target_nopat_10 * (1.0 + g_t_c)
            fcff_11 = max(0.01, nopat_11 * (1.0 - rr_t_c))

        tv = fcff_11 / max(0.02, w_case - g_t_c)
        pv_tv = tv / ((1.0 + w_case) ** 10)
        return (pv_cf, pv_tv, pv_cf + pv_tv)

    g5_base = float(np.clip(g5_v, -0.25, 0.28))
    if g5_base >= 0.0:
        g5_cons = max(-0.30, min(g5_base, g5_base * 0.78))
        g5_bull = min(0.32, g5_base * 1.18)
    else:
        g5_cons = max(-0.30, g5_base * 1.18)
        g5_bull = min(0.32, g5_base * 0.78)

    pv_cf_b, pv_tv_b, op_val_base = _run_case(g5_base, w, g_stable, roic_term)
    _, _, op_val_cons = _run_case(g5_cons, w + 0.005, max(0.0, g_stable - 0.005), max(w, roic_term * 0.90))
    _, _, op_val_bull = _run_case(g5_bull, max(0.06, w - 0.005), min(rf, g_stable + 0.003), roic_term * 1.10)

    # Full EV -> Equity Bridge
    roic_lt_wacc = roic_curr < w
    cash_disc_pct = 25.0 if (roic_lt_wacc and not is_bank) else 0.0
    adj_cash_b = cash_val * (1.0 - cash_disc_pct / 100.0)
    total_debt_bridge_b = debt_mv_val + pv_leases_val + pension_val
    min_int_mv_b = min_int_val * sec_pbv_val

    esop_vol_in = _to_finite(esop_vol_dec)
    esop_vol_used = float(esop_vol_in) if (esop_vol_in is not None and esop_vol_in > 0.0) else 0.28
    esop_vol_source = (
        "SUPPLIED" if (esop_vol_in is not None and esop_vol_in > 0.0)
        else ("DEFAULT_28PCT_VOL" if esop_opt_clean > 0 else "NOT_APPLICABLE")
    )
    esop_strike_in = _to_finite(esop_strike_px)
    esop_strike_source = (
        "SUPPLIED" if (esop_strike_in is not None and esop_strike_in > 0.0)
        else ("PROXY_75PCT_SPOT" if esop_opt_clean > 0 else "NOT_APPLICABLE")
    )
    esop_val_b = black_scholes_esop_value(
        spot_px=spot_v,
        strike_px=float(esop_strike_in) if (esop_strike_in is not None and esop_strike_in > 0.0) else spot_v * 0.75,
        time_to_maturity_yrs=esop_mat_val,
        rf_dec=rf,
        sigma_dec=esop_vol_used,
        num_options_b=esop_opt_clean,
    )
    shares_fd = shares_v + rsus_val

    def _bridge_to_px(op_val_b: float) -> Tuple[float, float]:
        if is_bank:
            eq_b = max(0.0, op_val_b)
        else:
            eq_b = max(
                0.0,
                op_val_b + adj_cash_b + cross_val - total_debt_bridge_b - min_int_mv_b - esop_val_b,
            )
        gc_px = eq_b / shares_fd
        distress_rec = max(0.0, gc_px * 0.15)
        weighted_px = ((1.0 - p_d_in) * gc_px) + (p_d_in * distress_rec)
        return (round(eq_b, 2), round(max(0.0, weighted_px), 2))

    eq_cons_b, px_cons = _bridge_to_px(op_val_cons)
    eq_base_b, px_base = _bridge_to_px(op_val_base)
    eq_bull_b, px_bull = _bridge_to_px(op_val_bull)

    # Guarantee monotonic ordering Cons <= Base <= Bull
    px_cons = min(px_cons, px_base)
    px_bull = max(px_bull, px_base)
    mean_px = round((px_cons + px_base + px_bull) / 3.0, 2)
    fair_mos10_px = round(mean_px * 0.90, 2)
    fair_dyn_mos_px = round(mean_px * (1.0 - mos_pct_val / 100.0), 2)

    # Guardrail 4: Sensitivity Matrix ROIC_stable x g_stable (all 0.0 <= g <= rf)
    roic_grid = [round(max(w, roic_term * m), 4) for m in (0.80, 1.00, 1.25)]
    g_grid = sorted(list({round(min(rf, w - 0.025, max(0.0, g_stable + dg)), 4) for dg in (-0.010, -0.005, 0.0)}))
    for _ in range(3):
        if len(g_grid) >= 3:
            break
        cand_dn = round(max(0.0, g_grid[0] - 0.005), 4)
        cand_up = round(min(rf, w - 0.025, g_grid[-1] + 0.005), 4)
        if cand_dn not in g_grid:
            g_grid.insert(0, cand_dn)
        elif cand_up not in g_grid:
            g_grid.append(cand_up)
        else:
            break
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
        "nol_b": round(nol_val, 2),
        "pv_fcff_b": round(pv_cf_b, 2),
        "pv_tv_b": round(pv_tv_b, 2),
        "operating_value_base_b": round(op_val_base, 2),
        "adjusted_cash_b": round(adj_cash_b, 2),
        "cash_governance_discount_pct": cash_disc_pct,
        "cross_holdings_mv_b": round(cross_val, 2),
        "total_debt_bridge_b": round(total_debt_bridge_b, 2),
        "minority_interest_mv_b": round(min_int_mv_b, 2),
        "esop_bs_value_b": round(esop_val_b, 3),
        "esop_vol_assumed_pct": round(esop_vol_used * 100.0, 1),
        "esop_vol_source": esop_vol_source,
        "esop_strike_source": esop_strike_source,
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
        "dynamic_mos_pct": round(mos_pct_val, 1),
        "sensitivity_g_cols": [f"{g_g * 100.0:.2f}%" for g_g in g_grid],
        "sensitivity_matrix": sens_rows,
    }


def compute_high_growth_tam_sanity_check(
    revenue_b: Optional[float],
    g_impl_pct: Optional[float],
    tam_b: Optional[float],
    sales_to_capital_ratio: Optional[float] = 1.45,
) -> Dict[str, Any]:
    """Sanity-checks Reverse DCF implied growth against explicit TAM, 10Y Market Share, and Sales-to-Capital."""
    rev_v = _to_finite(revenue_b)
    g_v = _to_finite(g_impl_pct)
    tam_v = _to_finite(tam_b)
    s2c_v = _to_finite(sales_to_capital_ratio)

    if rev_v is None or rev_v <= 0.0 or g_v is None:
        return {
            "status": "UNAVAILABLE",
            "tam_b": round(tam_v, 1) if (tam_v is not None and tam_v > 0.0) else None,
            "implied_10y_revenue_b": None,
            "implied_10y_market_share_pct": None,
            "sales_to_capital_ratio": round(max(0.4, s2c_v), 2) if (s2c_v is not None and s2c_v > 0.0) else None,
            "required_10y_capital_b": None,
            "tam_sanity_status": "UNAVAILABLE — Missing Revenue or Implied Growth",
        }

    rev = rev_v
    g_i = float(max(-0.20, min(0.60, g_v / 100.0)))
    rev_10y = rev * ((1.0 + g_i) ** 10)
    s2c = max(0.4, s2c_v) if (s2c_v is not None and s2c_v > 0.0) else None
    req_capital_10y: Optional[float] = max(0.0, (rev_10y - rev) / s2c) if s2c is not None else None
    if tam_v is None or tam_v <= 0.0:
        return {
            "tam_b": None,
            "implied_10y_revenue_b": round(rev_10y, 1),
            "implied_10y_market_share_pct": None,
            "sales_to_capital_ratio": round(s2c, 2) if s2c is not None else None,
            "required_10y_capital_b": round(req_capital_10y, 1) if req_capital_10y is not None else None,
            "tam_sanity_status": "TAM N/A — Not Supplied",
        }
    tam = tam_v
    implied_share = (rev_10y / tam) * 100.0
    if implied_share > 45.0:
        status = f"STRETCHED TAM ({implied_share:.1f}% 10Y Share of ${tam:,.0f}B TAM — Unrealistic)"
    elif implied_share > 25.0:
        s2c_txt = f"{s2c:.2f}x" if s2c is not None else "N/A"
        status = f"DOMINANT LEADER ({implied_share:.1f}% 10Y Share | Sales/Cap {s2c_txt})"
    else:
        cap_txt = f"${req_capital_10y:,.1f}B" if req_capital_10y is not None else "N/A"
        status = f"PLAUSIBLE TAM ({implied_share:.1f}% 10Y Share | Needs {cap_txt} Reinvestment)"
    return {
        "tam_b": round(tam, 1),
        "implied_10y_revenue_b": round(rev_10y, 1),
        "implied_10y_market_share_pct": round(implied_share, 1),
        "sales_to_capital_ratio": round(s2c, 2) if s2c is not None else None,
        "required_10y_capital_b": round(req_capital_10y, 1) if req_capital_10y is not None else None,
        "tam_sanity_status": status,
    }


def compute_bank_excess_return_and_fcfe(
    tbv_b: Optional[float],
    equity_book_b: Optional[float],
    net_income_b: Optional[float],
    roe_pct: Optional[float],
    ke_pct: Optional[float],
    rf_pct: Optional[float],
    asset_growth_pct: Optional[float] = 7.0,
    shares_b: Optional[float] = 1.0,
) -> Dict[str, Any]:
    """
    Banking & Insurance Valuation Model:
      1. Excess Return Model: Value = TBV + PV(ROE - Ke) * Equity_Book + PV(Terminal Excess Return)
      2. Regulatory FCFE Model: FCFE = Net Income - Delta_Regulatory_Equity, discounted strictly at Ke.
    """
    tbv_v = _to_finite(tbv_b)
    eq_v = _to_finite(equity_book_b)
    ni_v = _to_finite(net_income_b)
    roe_v = _to_finite(roe_pct)
    ke_v = _to_finite(ke_pct)
    rf_v = _to_finite(rf_pct)
    ag_v = _to_finite(asset_growth_pct)
    sh_v = _to_finite(shares_b)

    if tbv_v is None or eq_v is None or ni_v is None or roe_v is None or ke_v is None or rf_v is None:
        return {
            "excess_return_equity_b": None,
            "excess_return_fair_px": None,
            "regulatory_fcfe_b": None,
            "fcfe_ddm_fair_px": None,
            "bank_ev_ebitda_vetoed": True,
            "bank_isolated_pe_vetoed": True,
            "diagnostic": "Missing TBV, Equity Book, Net Income, ROE, Ke, or Rf for Bank Excess Return / FCFE model",
        }

    valid_shares = sh_v is not None and sh_v > 0.0
    if eq_v <= 0.0:
        return {
            "excess_return_equity_b": 0.0,
            "excess_return_fair_px": 0.0 if valid_shares else None,
            "regulatory_fcfe_b": round(ni_v, 2),
            "fcfe_ddm_fair_px": 0.0 if valid_shares else None,
            "bank_ev_ebitda_vetoed": True,
            "bank_isolated_pe_vetoed": True,
            "diagnostic": "Insolvent / non-positive bank book equity (distressed floor $0.00)",
        }

    ke = max(0.06, ke_v / 100.0)
    rf = max(0.015, rf_v / 100.0)
    roe = roe_v / 100.0
    eq_b = eq_v
    tbv = tbv_v
    g = float(np.clip((ag_v if ag_v is not None else 7.0) / 100.0, 0.01, 0.14))
    g_term = min(rf, ke - 0.03)

    pv_excess = 0.0
    curr_eq = eq_b
    for yr in range(1, 6):
        curr_eq *= (1.0 + g)
        er_yr = (roe - ke) * curr_eq
        pv_excess += er_yr / ((1.0 + ke) ** yr)
    # Fade excess return spread partially in terminal horizon (without clamping ROE < Ke up to Ke)
    term_roe = roe * 0.85 + ke * 0.15
    term_er = ((term_roe - ke) * curr_eq * (1.0 + g_term)) / max(0.025, ke - g_term)
    pv_term_er = term_er / ((1.0 + ke) ** 5)
    excess_equity_val_b = max(0.0, tbv + pv_excess + pv_term_er)

    # Regulatory FCFE = Net Income - Delta Equity Required for Growth
    delta_reg_eq_b = eq_b * g
    fcfe_b = ni_v - delta_reg_eq_b
    if fcfe_b > 0:
        pv_fcfe = sum(fcfe_b * ((1.0 + g) ** yr) / ((1.0 + ke) ** yr) for yr in range(1, 6))
        tv_fcfe = (fcfe_b * ((1.0 + g) ** 5) * (1.0 + g_term)) / max(0.025, ke - g_term)
        fcfe_equity_val_b = max(0.0, pv_fcfe + (tv_fcfe / ((1.0 + ke) ** 5)))
    else:
        fcfe_equity_val_b = excess_equity_val_b

    return {
        "excess_return_equity_b": round(excess_equity_val_b, 2),
        "excess_return_fair_px": round(max(0.0, excess_equity_val_b / sh_v), 2) if valid_shares else None,
        "regulatory_fcfe_b": round(fcfe_b, 2),
        "fcfe_ddm_fair_px": round(max(0.0, fcfe_equity_val_b / sh_v), 2) if valid_shares else None,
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
    pb_curr: Optional[float],
    roe_pct: Optional[float],
    ke_pct: Optional[float],
    pegy_val: Optional[float],
    sector_vertical: str,
) -> Dict[str, Any]:
    """
    Companion variable checks (None-safe):
      - P/BV < 1.0x ONLY enables buy if ROE > Ke (else Value Trap / Structural Veto).
      - PEG / PEGY displays high-risk alert when Ke is elevated (>11.5%) or ROE is weak (<12%).
    """
    pb = _to_finite(pb_curr)
    roe = _to_finite(roe_pct)
    ke = _to_finite(ke_pct)
    pegy = _to_finite(pegy_val)

    pb_under_1 = (pb < 1.0) if pb is not None else False
    pb_under_1_buy_enabled = bool(pb_under_1 and roe is not None and ke is not None and roe > ke)

    if pb is None or roe is None or ke is None:
        missing_parts = [lbl for lbl, v in (("P/B", pb), ("ROE", roe), ("Ke", ke)) if v is None]
        pb_status = f"N/A (Missing {', '.join(missing_parts)})"
    elif pb_under_1 and pb_under_1_buy_enabled:
        pb_status = f"APPROVED P/B < 1.0x ({pb:.2f}x) WITH ROE {roe:.1f}% > Ke {ke:.1f}% (Deep Value)"
    elif pb_under_1:
        pb_status = f"VETO: P/B < 1.0x ({pb:.2f}x) WITH ROE {roe:.1f}% <= Ke {ke:.1f}% (Value Trap)"
    else:
        pb_status = f"P/B {pb:.2f}x >= 1.0x (ROE {roe:.1f}% vs Ke {ke:.1f}%)"

    risk_reasons: List[str] = []
    if ke is not None and ke > 11.5:
        risk_reasons.append(f"Elevated Ke ({ke:.1f}% > 11.5%) compresses warranted PEGY")
    if roe is not None and roe < 12.0:
        risk_reasons.append(f"Low ROE ({roe:.1f}% < 12.0%) weakens intrinsic reinvestment quality")
    if (
        (sector_vertical or "").upper() == "FINANCIAL_BANK"
        and pegy is not None
        and pegy <= 1.0
        and pb_under_1
        and not pb_under_1_buy_enabled
    ):
        risk_reasons.append("Bank P/B < 1.0 without ROE > Ke overrides cheap Financial PEGY")

    if ke is None or roe is None:
        pegy_msg = "; ".join(risk_reasons) if risk_reasons else "N/A (Ke or ROE Unavailable)"
    else:
        pegy_msg = "; ".join(risk_reasons) if risk_reasons else "OK (Ke & ROE Companion Fit)"

    return {
        "pb_under_1": pb_under_1,
        "pb_under_1_buy_enabled": pb_under_1_buy_enabled,
        "pb_companion_status": pb_status,
        "pegy_risk_alert": bool(risk_reasons),
        "pegy_risk_message": pegy_msg,
    }


def evaluate_eva_and_gaming_alerts(
    *,
    nopat_b: float,
    invested_capital_b: float,
    roic_pct: float,
    wacc_pct: float,
    capex_b: float,
    da_b: Optional[float],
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
    da_v = _to_finite(da_b)
    if da_v is not None and da_v > 0.0:
        capex_da_ratio: Optional[float] = abs(float(capex_b)) / da_v
        capex_da_source = "REPORTED"
    else:
        capex_da_ratio = None
        capex_da_source = "UNAVAILABLE_DA"

    if not is_bank and capex_da_ratio is not None and capex_da_ratio < 0.85 and float(rd_to_sales_pct) < 2.0:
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
        "capex_da_ratio": round(capex_da_ratio, 2) if capex_da_ratio is not None else None,
        "capex_da_ratio_source": capex_da_source,
        "eva_gaming_alerts": alerts,
        "eva_gaming_status": "Clean EVA (Zero Gaming Flags)" if not alerts else f"{len(alerts)} Short-Term EVA Warning(s)",
    }


def compute_sotp_v2(
    segments: Optional[List[Dict[str, Any]]],
    corporate_overhead_annual_b: Optional[float],
    wacc_dec: Optional[float],
    marginal_tax_rate: Optional[float],
    shares_b: Optional[float],
    apply_conglomerate_discount: bool = False,
    conglomerate_discount_pct: Optional[float] = 12.0,
    dcf_intrinsic_base_usd: Optional[float] = None,
) -> Dict[str, Any]:
    """
    SOTP V2:
      - Subtracts PV of unallocated central corporate overhead from segment sum
      - Computes Activist Mode (exit multiples) vs. Passive Mode (intrinsic DCF)
      - Supports optional ~12% conglomerate discount when multi-segment (>=3 units)
      - Floors distressed values at $0.00 (zero artificial $0.50 floor)
    """
    corp_ov_v = _to_finite(corporate_overhead_annual_b)
    wacc_v = _to_finite(wacc_dec)
    t_marg_v = _to_finite(marginal_tax_rate)
    sh_v = _to_finite(shares_b)
    if (
        segments is None
        or corp_ov_v is None
        or wacc_v is None or wacc_v <= 0.0
        or t_marg_v is None
        or sh_v is None or sh_v <= 0.0
    ):
        return {
            "status": "UNAVAILABLE",
            "sotp_gross_per_share": None,
            "corporate_overhead_pv_b": None,
            "corporate_overhead_per_share": None,
            "sotp_activist_multiples_usd": None,
            "sotp_passive_dcf_usd": None,
            "conglomerate_discount_applied": False,
            "conglomerate_discount_pct": 0.0,
            "sotp_fair_price_usd": None,
            "diagnostic": "Missing segments, corporate overhead, WACC, marginal tax rate, or valid shares for SOTP V2",
        }

    gross_per_share = sum((_to_finite(s.get("segment_val_per_share")) or 0.0) for s in segments)
    sh = sh_v
    t_marg = max(0.0, min(0.50, t_marg_v))
    pv_overhead_b = (max(0.0, corp_ov_v) * (1.0 - t_marg)) / max(0.05, wacc_v)
    overhead_ps = pv_overhead_b / sh

    activist_net_ps = max(0.0, gross_per_share - overhead_ps)
    dcf_base_v = _to_finite(dcf_intrinsic_base_usd)
    if dcf_base_v is not None and dcf_base_v >= 0.0:
        passive_net_ps = max(0.0, dcf_base_v)
    else:
        passive_net_ps = activist_net_ps
    cong_disc_applied = bool(apply_conglomerate_discount and len(segments) >= 3)
    cong_disc_v = _to_finite(conglomerate_discount_pct)
    cong_disc_clean = max(0.0, min(50.0, cong_disc_v if cong_disc_v is not None else 12.0))
    disc_mult = (1.0 - cong_disc_clean / 100.0) if cong_disc_applied else 1.0

    return {
        "sotp_gross_per_share": round(gross_per_share, 2),
        "corporate_overhead_pv_b": round(pv_overhead_b, 2),
        "corporate_overhead_per_share": round(overhead_ps, 2),
        "sotp_activist_multiples_usd": round(activist_net_ps * disc_mult, 2),
        "sotp_passive_dcf_usd": round(passive_net_ps * disc_mult, 2),
        "conglomerate_discount_applied": cong_disc_applied,
        "conglomerate_discount_pct": round(cong_disc_clean, 1) if cong_disc_applied else 0.0,
        "sotp_fair_price_usd": round(activist_net_ps * disc_mult, 2),
    }


def build_qualitative_governance_flags(
    *,
    current_price: Optional[float],
    intrinsic_fair_value: Optional[float],
    buyback_yield_pct: Optional[float],
    net_share_dilution_pct: Optional[float],
    acquisitions_cash_b: Optional[float],
    fco_b: Optional[float],
    debt_to_ebitda: Optional[float],
    moat_type: Optional[str],
    gm_5y_delta_pp: Optional[float],
    roic_gt_wacc: Optional[bool],
    sector_vertical: Optional[str],
) -> Dict[str, Any]:
    """
    Produces UI & PDF institutional governance checklists (100% None-safe):
      - Buyback Value Creation Flag (only accretive below intrinsic fair value)
      - SEO Dilution Warning
      - 7 Sins of M&A Checklist
      - Real Options Exclusivity Rule
      - 3P Test (Possible / Plausible / Probable) & Narrative Status (Intact / Change / Shift / Break)
    """
    px = _to_finite(current_price)
    fv = _to_finite(intrinsic_fair_value)
    bb_y = _to_finite(buyback_yield_pct)
    dil = _to_finite(net_share_dilution_pct)
    acq_b = _to_finite(acquisitions_cash_b)
    fco_v = _to_finite(fco_b)
    d_eb = _to_finite(debt_to_ebitda)
    gm_d = _to_finite(gm_5y_delta_pp)

    if bb_y is None:
        buyback_flag = "N/A (Buyback Yield Unavailable)"
    elif bb_y <= 0.15:
        buyback_flag = "Neutral / Minimal Share Repurchases"
    elif px is None or fv is None or fv <= 0.0:
        buyback_flag = f"Buyback Active ({bb_y:.2f}% yield — Intrinsic Fair Value Unavailable)"
    elif px <= fv:
        buyback_flag = f"VALUE-ACCRETIVE BUYBACK (Price ${px:,.2f} <= Fair Value ${fv:,.2f})"
    else:
        buyback_flag = f"VALUE-DILUTIVE BUYBACK ALERT (Repurchasing above Fair Value ${fv:,.2f})"

    if dil is None and bb_y is None:
        seo_flag = "N/A (Share Dilution Telemetry Unavailable)"
    else:
        dil_eff = dil if dil is not None else 0.0
        bb_eff = bb_y if bb_y is not None else 0.0
        if dil_eff > 1.5 or bb_eff < -1.0:
            seo_flag = f"SEO / DILUTION WARNING (+{max(dil_eff, -bb_eff):.1f}% Share Count Expansion)"
        else:
            seo_flag = "Clean (No Dilutive SEO / Share Float Contained)"

    acq_ratio: Optional[float] = (
        (abs(acq_b) / max(0.1, fco_v)) * 100.0
        if (acq_b is not None and fco_v is not None and fco_v > 0.0)
        else (0.0 if acq_b == 0.0 else None)
    )
    moat_l = (moat_type or "").lower()
    ma_7_sins = [
        {
            "sin": "1. Risk Transfer (Using Acquirer WACC on Riskier Target)",
            "status": (
                "N/A (ROIC vs WACC Unavailable)"
                if roic_gt_wacc is None
                else ("Pass (Disciplined Target Risk Match)" if roic_gt_wacc else "Audit Target Risk WACC")
            ),
        },
        {
            "sin": "2. Debt Subsidy (Paying Seller for Acquirer Debt Capacity)",
            "status": (
                "N/A (Debt/EBITDA Unavailable)"
                if d_eb is None
                else ("Pass" if d_eb <= 3.0 else f"Alert (D/EBITDA {d_eb:.1f}x)")
            ),
        },
        {
            "sin": "3. Automatic Control Premium (20% Paid on Well-Run Target)",
            "status": (
                "N/A (M&A/CFO Ratio Unavailable)"
                if acq_ratio is None
                else ("Pass" if acq_ratio < 35.0 else "Audit Control Value")
            ),
        },
        {
            "sin": "4. Unquantified Synergy Handover (100% Given to Seller)",
            "status": (
                "N/A (M&A/ROIC Telemetry Unavailable)"
                if (acq_ratio is None or roic_gt_wacc is None)
                else ("Pass (Synergies Retained)" if (acq_ratio < 35.0 and roic_gt_wacc) else "Audit Synergies")
            ),
        },
        {
            "sin": "5. Bubble Transaction Multiples (Overheated Peer Comps)",
            "status": (
                "N/A (M&A Cash Flow Unavailable)"
                if acq_ratio is None
                else ("Flagged in Net CapEx" if acq_ratio >= 20.0 else "Organic Discipline")
            ),
        },
        {
            "sin": "6. Hubris / Me-Tooism (Verdict Before Judgment)",
            "status": "Pass (Core Moat Focused)" if "wide moat" in moat_l else "Monitor Scope",
        },
        {
            "sin": "7. Absence of Post-Deal Accountability (Unverified Realized Synergies)",
            "status": (
                "N/A (5Y Gross Margin Delta Unavailable)"
                if gm_d is None
                else ("Monitored via Post-M&A Margin" if gm_d >= -1.5 else "Margin Erosion Risk")
            ),
        },
    ]

    has_exclusive_moat = "wide moat" in moat_l or any(
        k in moat_l for k in ("monopoly", "patent", "network", "duopoly")
    )
    real_options_flag = (
        "Exclusivity Rule Satisfied (Proprietary Patent / Network Moat enables Real Options value)"
        if has_exclusive_moat
        else "Exclusivity Rule Failed — Exclude Real Options premium (Non-exclusive / Competitive market)"
    )

    if roic_gt_wacc is None or gm_d is None:
        test_3p = "INCOMPLETE (ROIC/WACC or 5Y Gross Margin Telemetry Unavailable)"
        narrative_status = "DATA INCOMPLETE (Verify ROIC & Margin Trajectory)"
    elif roic_gt_wacc and gm_d >= -1.5 and has_exclusive_moat:
        test_3p = "PROBABLE (Passes Possible + Plausible + Probable 3P Gate)"
        narrative_status = "NARRATIVE INTACT (Hold Compounding Thesis)"
    elif roic_gt_wacc and gm_d >= -4.0:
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
