"""
MODULE 5: PERMANENT-LOSS RISK, SEPARATED-SILO SOLVENCY LEVERAGE & V4 EXECUTION MATRIX
Framework V4 Rules (ZERO volatility-based Sharpe/Sortino/Calmar/Beta/Kelly/Jensen α,
ZERO personal Tax-Drag Hurdle Rate / LTCG / Wash Sale / Estate Tax):
- Performance & Risk: Net TWR (5y+), Look-Through Owner Earnings, Realized Permanent Loss (%),
  Mathematical Expectancy (p_win * G_avg - p_loss * L_avg), Survival-Only Max Drawdown.
- Separated Legal Silos (NO global blended LTV):
  * IBKR Stocks/ETFs Silo: 0–15% baseline (tactical 20% ONLY if ECY >= 3.5% AND HY OAS > 500 bps)
  * Aave V3 Core BTC Silo: 0–10% target (AIP 536: WBTC/cbBTC LT=85%, LTV=81%, HF >= 4.25)
  * Carry Filter: (Implied ERP or FCF Yield - r_borrow) > +2.5 pp
  * Rigid Segregation: Bolsa 1 (VBIL/CLIP/SGOV >= 10–15% NAV, untouchable for buys) vs Bolsa 2 (tactical cash)
- V4 4-Tier Sizing (P5.2-02): Tier 1 (15–20%), Tier 2 (8–12%), Tier 3 (5–8%), Tier 4 (1–3%), Alts <= 5–10%.
- Shannon Inflow (P5.3-01): Precedence to refill Bolsa 1 / LTV + Anti-Falling Knife (max 2 consecutive falling inflows).
- 9-Bucket Execution Matrix (P5.3T-01): BTC composite stationary alert (NO Pi Cycle / NUPL / Hash Ribbon).
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Dict, List, Optional

from core.portfolio_engine import PortfolioOverviewBundle
from core.equity_engine import EquityFullAnalysis
from core.crypto_engine import CryptoFullProfile
from core.live_quant_fetcher import fetch_live_aave_v3_risk_params, fetch_live_aave_v3_usdc_borrow_rate, fetch_live_sp500_pe

# Aave V3 Ethereum Core AIP 536 official risk parameter (WBTC / cbBTC)
AAVE_V3_WBTC_LIQ_THRESHOLD = 0.85
AAVE_V3_WBTC_MAX_LTV = 0.81
BOLSA_1_TICKERS = frozenset({"VBIL", "CLIP", "SGOV"})


def _is_num(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        return math.isfinite(float(val))
    except (TypeError, ValueError):
        return False


def _opt_float(val: Any) -> Optional[float]:
    return float(val) if _is_num(val) else None


def _fmt_val(val: Optional[float], spec: str = ".2f", suffix: str = "", default: str = "N/A") -> str:
    if val is None or not _is_num(val):
        return default
    return f"{float(val):{spec}}{suffix}"


@dataclass
class ConsultativeTimingRow:
    asset_ticker: str
    asset_name: str
    framework_category: str
    target_weight_pct: float
    current_weight_pct: float
    weight_drift_pp: float
    primary_indicator_current: str
    framework_buy_reference: str
    framework_prune_reference: str
    consultative_status_vs_reference: str
    estimated_unrealized_gain_pct: float
    shannon_inflow_eligible: bool
    v4_tier_band: str = "Tier 2 (8–12%)"
    anti_falling_knife_rule: str = "Max 2 consecutive inflows in drawdown w/o new Q earnings"


@dataclass
class RiskLeverageTimingBundle:
    performance_risk_metrics: Dict[str, Any]
    panic_thermometer: Dict[str, Any]
    adtv_liquidity_table: List[Dict[str, Any]]
    solvency_leverage_panel: Dict[str, Any]
    aave_v3_stress_test_table: List[Dict[str, Any]]
    framework_rules_documentation: List[Dict[str, str]]
    consultative_asset_timing_table: List[ConsultativeTimingRow]
    # Backward-compatible attribute aliases for gradual Phase 3 UI switch
    vix_indicator: Dict[str, Any] = None  # type: ignore[assignment]
    convex_ltv_panel: Dict[str, Any] = None  # type: ignore[assignment]


class RiskTimingEngine:
    def __init__(self) -> None:
        pass

    @staticmethod
    def _classify_v4_tier(pos_category: str, ticker: str, weight_pct: float) -> str:
        tk = (ticker or "").upper()
        cat = (pos_category or "").upper()
        if tk in BOLSA_1_TICKERS:
            return "Bolsa 1 (10–15% NAV Floor)"
        if "ALTCOIN" in cat or (tk.endswith("-USD") and tk != "BTC-USD"):
            return "Tier 4 / Alts (1–3% ea; <= 5–10% total)"
        if weight_pct >= 14.0:
            return "Tier 1 (15–20% Core High-Conviction)"
        if weight_pct >= 7.5:
            return "Tier 2 (8–12% Quality Compounder)"
        if weight_pct >= 4.0:
            return "Tier 3 (5–8% Satellite)"
        return "Tier 4 (1–3% Optionality)"

    def build_risk_and_consultative_timing(
        self,
        portfolio: PortfolioOverviewBundle,
        equities: List[EquityFullAnalysis],
        cryptos: Dict[str, CryptoFullProfile],
        fed_funds_rate_pct: Optional[float] = None,
        shiller_cape: Optional[float] = None,
        excess_cape_yield_pct: Optional[float] = None,
        hy_oas_bps: Optional[float] = None,
        implied_erp_pct: Optional[float] = None,
        vix_current: Optional[float] = None,
        move_current: Optional[float] = None,
        aave_v3_borrow_rate_pct: Optional[float] = None,
        aave_liq_threshold_pct: Optional[float] = None,
        backtest_metrics: Optional[Dict[str, Any]] = None,
        live_adtv_map_m: Optional[Dict[str, float]] = None,
        **_: Any,  # Gracefully absorb removed V2 kwargs (e.g. capital_gains_tax_rate_pct) until Phase 3 UI updates
    ) -> RiskLeverageTimingBundle:
        bt = backtest_metrics or {}
        ff_rate = _opt_float(fed_funds_rate_pct)
        vix_val = _opt_float(vix_current)
        move_val = _opt_float(move_current)
        ecy_val = _opt_float(excess_cape_yield_pct)
        hy_oas_val = _opt_float(hy_oas_bps)
        erp_val = _opt_float(implied_erp_pct)

        twr_cagr_pct = _opt_float(bt.get("net_twr_cagr_pct")) or _opt_float(bt.get("portfolio_cagr_pct"))
        max_dd_pct = _opt_float(bt.get("max_drawdown_pct"))
        max_rec_days = bt.get("max_recovery_days")
        perm_loss_pct = _opt_float(bt.get("realized_permanent_loss_pct"))
        expectancy_pct = _opt_float(bt.get("mathematical_expectancy_pct"))

        # Look-through Owner Earnings Yield (weighted across active equities)
        oe_num = 0.0
        oe_den = 0.0
        eq_map = {e.ticker: e for e in equities}
        for pos in portfolio.positions:
            eq_obj = eq_map.get(pos.ticker)
            if eq_obj:
                oe_y = _opt_float(eq_obj.valuation_methods.get("owner_earnings_yield_pct"))
                if oe_y is not None:
                    oe_num += pos.target_weight_pct * oe_y
                    oe_den += pos.target_weight_pct
        lookthrough_oe_yield_pct = round(oe_num / oe_den, 2) if oe_den > 0 else None

        performance_risk_metrics = {
            "net_twr_cagr_pct": twr_cagr_pct,
            "portfolio_cagr_pct": twr_cagr_pct,
            "max_drawdown_pct": max_dd_pct,
            "max_recovery_days": max_rec_days,
            "max_dd_role": "Survival Audit Only (NOT a fundamental risk measure)",
            "realized_permanent_loss_pct": perm_loss_pct,
            "mathematical_expectancy_pct": expectancy_pct,
            "mathematical_expectancy_formula": "p_win × Avg_Gain − p_loss × Avg_Loss",
            "lookthrough_owner_earnings_yield_pct": lookthrough_oe_yield_pct,
            "win_rate_pct": _opt_float(bt.get("win_rate_pct")),
            "avg_gain_pct": _opt_float(bt.get("avg_gain_pct")),
            "avg_loss_pct": _opt_float(bt.get("avg_loss_pct")),
            "spy_cagr_pct": _opt_float(bt.get("spy_cagr_pct")),
            "btc_cagr_pct": _opt_float(bt.get("btc_cagr_pct")),
            "solvency_stress_scenarios": bt.get("solvency_stress_scenarios", []),
            "block_bootstrap_survival": bt.get("block_bootstrap_survival", {}),
            "shannon_vs_bh": bt.get("shannon_vs_bh", {}),
            "period_days": bt.get("period_days", 0),
            "backtest_data_source": bt.get("data_source", "UNAVAILABLE"),
        }

        # V4 Panic / Liquidity Dislocation Thermometer ONLY (never fundamental risk or LTV trigger!)
        if vix_val is None:
            vix_cls = "N/A (VIX feed unavailable)"
        elif vix_val > 30.0:
            vix_cls = "Panic / Liquidity Dislocation (> 30 — Thermometer ONLY, never standalone LTV trigger)"
        elif vix_val >= 15.0:
            vix_cls = "Normal Market Dispersion (15–30)"
        else:
            vix_cls = "Low Implied Dispersion (< 15 — Check positioning / Anti-Crowding)"

        panic_thermometer = {
            "vix_current": round(vix_val, 2) if vix_val is not None else None,
            "move_current": round(move_val, 2) if move_val is not None else None,
            "role": "Panic / Liquidity Dislocation Thermometer ONLY — NEVER fundamental risk or standalone LTV trigger",
            "vix_classification": vix_cls,
        }

        # Live ADTV Audit (< 1% of Average Daily Trading Volume)
        live_adtv = live_adtv_map_m or {}
        adtv_table: List[Dict[str, Any]] = []
        for pos in portfolio.positions:
            adtv_m = _opt_float(live_adtv.get(pos.ticker))
            if adtv_m is not None and adtv_m > 0.0:
                pos_pct_adtv = (pos.allocated_usd / (adtv_m * 1e6)) * 100.0
                adtv_table.append({
                    "Ticker": pos.ticker,
                    "Asset": pos.name,
                    "Portfolio Position (USD)": round(pos.allocated_usd, 2),
                    "Average Daily ADTV ($M)": round(adtv_m, 1),
                    "% of ADTV": round(pos_pct_adtv, 4),
                    "Reference Threshold": "< 1.0000% of ADTV",
                    "Slippage Status": "Full Liquidity (< 1% ADTV)" if pos_pct_adtv < 1.0 else "SLIPPAGE ALERT (>= 1% ADTV)",
                })
            else:
                adtv_table.append({
                    "Ticker": pos.ticker,
                    "Asset": pos.name,
                    "Portfolio Position (USD)": round(pos.allocated_usd, 2),
                    "Average Daily ADTV ($M)": None,
                    "% of ADTV": None,
                    "Reference Threshold": "< 1.0000% of ADTV",
                    "Slippage Status": "N/A (Live ADTV Unavailable)",
                })

        # ======================================================================
        # V4 SEPARATED-SILO SOLVENCY LEVERAGE PANEL (NO GLOBAL BLENDED LTV)
        # ======================================================================
        btc_prof = cryptos.get("BTC-USD")
        btc_om = getattr(btc_prof, "onchain_metrics", None) if btc_prof else None
        btc_sec = getattr(btc_prof, "security_defi", None) if btc_prof else None
        btc_mvrv_4y_z = _opt_float((btc_om or {}).get("mvrv_rolling_4y_z"))
        btc_px_to_200w = _opt_float((btc_om or {}).get("price_to_200w_sma_x"))
        btc_heat_alert = bool((btc_om or {}).get("composite_cycle_heat_alert", False))

        ibkr_box_rate = round(ff_rate + 0.35, 2) if ff_rate is not None else None
        if aave_v3_borrow_rate_pct is not None:
            aave_borrow_rate: Optional[float] = round(float(aave_v3_borrow_rate_pct), 2)
            aave_borrow_src = "CALLER_OVERRIDE"
        else:
            raw_aave_r, aave_borrow_src = fetch_live_aave_v3_usdc_borrow_rate()
            aave_borrow_rate = round(float(raw_aave_r), 2) if _is_num(raw_aave_r) else None

        aave_params = {}
        try:
            aave_params = fetch_live_aave_v3_risk_params() or {}
        except Exception:
            aave_params = {}
        liq_threshold = (
            float(aave_liq_threshold_pct) / 100.0
            if _is_num(aave_liq_threshold_pct) and float(aave_liq_threshold_pct) > 0.0
            else float(aave_params.get("wbtc_lt_pct") or (AAVE_V3_WBTC_LIQ_THRESHOLD * 100.0)) / 100.0
        )

        # Carry Filter: (Implied ERP or FCF Yield - r_borrow) > +2.5 pp
        carry_ref_yield = erp_val if erp_val is not None else lookthrough_oe_yield_pct
        carry_spread_pp = (
            round(carry_ref_yield - ibkr_box_rate, 2)
            if (carry_ref_yield is not None and ibkr_box_rate is not None)
            else None
        )
        carry_filter_ok = (carry_spread_pp > 2.5) if carry_spread_pp is not None else None

        # Tactical 20% IBKR Silo ONLY if ECY >= 3.5% AND HY OAS > 500 bps
        ibkr_tactical_20_ok = (
            (ecy_val is not None and ecy_val >= 3.5)
            and (hy_oas_val is not None and hy_oas_val > 500.0)
        )
        ibkr_silo_band = "Tactical up to 20% (ECY >= 3.5% & HY OAS > 500 bps)" if ibkr_tactical_20_ok else "Structural Baseline 0%–15% (20% Tactical LOCKED)"

        bolsa_1_pct = round(sum(p.target_weight_pct for p in portfolio.positions if p.ticker.upper() in BOLSA_1_TICKERS), 2)
        bolsa_1_ok = bolsa_1_pct >= 10.0

        # Aave V3 Core BTC Silo target: 0%–10% (HF >= 4.25 in neutral regime)
        aave_target_ltv_pct = 10.0
        aave_hf_at_10 = round((100.0 * liq_threshold) / aave_target_ltv_pct, 2)
        aave_hf_at_20 = round((100.0 * liq_threshold) / 20.0, 2)

        solvency_leverage_panel = {
            "policy_model": "SEPARATED_LEGAL_SILOS_NO_GLOBAL_BLENDED_LTV",
            "ibkr_stocks_etf_silo_band": ibkr_silo_band,
            "ibkr_silo_baseline_pct": "0%–15%",
            "ibkr_silo_tactical_cap_pct": "20% (iff ECY >= 3.5% AND HY OAS > 500 bps)",
            "ibkr_tactical_20_unlocked": ibkr_tactical_20_ok,
            "ibkr_box_spread_rate_pct": ibkr_box_rate,
            "aave_btc_silo_band": "0%–10% (WBTC + cbBTC Ethereum Core AIP 536)",
            "aave_v3_lt_pct": round(liq_threshold * 100.0, 1),
            "aave_v3_max_ltv_pct": round(AAVE_V3_WBTC_MAX_LTV * 100.0, 1),
            "aave_v3_usdc_borrow_rate_pct": aave_borrow_rate,
            "aave_v3_borrow_rate_source": aave_borrow_src,
            "aave_v3_util_pct": _opt_float((btc_sec or {}).get("aave_v3_usdc_util_pct") or aave_params.get("utilization_pct")),
            "aave_target_hf_floor": 4.25,
            "aave_hf_at_10pct_ltv": aave_hf_at_10,
            "aave_hf_at_20pct_ltv": aave_hf_at_20,
            "carry_ref_yield_pct": carry_ref_yield,
            "carry_spread_pp": carry_spread_pp,
            "carry_filter_threshold_pp": 2.5,
            "carry_filter_passed": carry_filter_ok,
            "excess_cape_yield_pct": ecy_val,
            "hy_oas_bps": hy_oas_val,
            "bolsa_1_tbill_weight_pct": bolsa_1_pct,
            "bolsa_1_floor_pct": 10.0,
            "bolsa_1_compliant": bolsa_1_ok,
            "bolsa_1_status": "COMPLIANT (>= 10% NAV in VBIL/CLIP/SGOV)" if bolsa_1_ok else f"REFILL REQUIRED ({bolsa_1_pct:.1f}% < 10.0% floor — Shannon Inflow priority)",
            "bolsa_segregation_rule": "Bolsa 1 (VBIL/CLIP/SGOV >= 10–15% NAV) is strictly reserved for LTV defense & emergencies — UNTOUCHABLE for opportunistic buys. Bolsa 2 holds tactical dry powder.",
            "btc_mvrv_4y_z": btc_mvrv_4y_z,
            "btc_price_to_200w_sma_x": btc_px_to_200w,
            "btc_composite_heat_alert": btc_heat_alert,
            "altcoin_collateral_policy": "PROHIBITED — Zero altcoin debt collateral",
        }

        # V4 Aave V3 Core WBTC/cbBTC Stress Table (10% / 15% / 20% / 25% LTV, LT = 85% AIP 536)
        btc_px = _opt_float(btc_prof.spot_price_usd) if btc_prof else None
        aave_stress_rows: List[Dict[str, Any]] = []
        for ltv_pct in (10.0, 15.0, 20.0, 25.0):
            hf = round((100.0 * liq_threshold) / ltv_pct, 2)
            liq_drop_pct = round((1.0 - (ltv_pct / (liq_threshold * 100.0))) * 100.0, 1)
            liq_px = round(btc_px * (1.0 - liq_drop_pct / 100.0), 0) if btc_px is not None else None
            hf_after_80 = round(((100.0 * 0.20) * liq_threshold) / ltv_pct, 2)
            if ltv_pct <= 10.0 and hf >= 4.25:
                note = "GREEN — V4 Core BTC Target Band (HF >= 4.25)"
            elif hf_after_80 >= 1.0:
                note = "AMBER — Survives -80% BTC crash w/o Bolsa 1 injection"
            else:
                note = f"RED — Below HF 1.0 on -80% BTC crash (Needs Bolsa 1 buffer)"
            aave_stress_rows.append({
                "BTC Silo LTV (%)": f"{ltv_pct:.0f}%",
                "Health Factor (LT 85%)": hf,
                "Drop to Liquidation (%)": f"-{liq_drop_pct:.1f}%",
                "Liquidation BTC Price (USD)": f"${liq_px:,.0f}" if liq_px is not None else "N/A",
                "HF After -80% Crash": hf_after_80,
                "V4 Solvency Verdict": note,
            })

        # V4 9-Bucket Execution Matrix (P5.3T-01)
        framework_rules_documentation = [
            {"Asset Bucket": "1. Sovereign BTC", "Buy Reference (Consultative)": "MVRV 4Y Z <= 0.0 OR Price <= 1.10x 200W SMA", "Prune / Exit Reference": "Composite Stationary Cycle Heat Alert (MVRV 4Y Z > 2.5 + OI-Weighted Funding APR spike)"},
            {"Asset Bucket": "2. Crypto L1 Majors (ETH/SOL)", "Buy Reference (Consultative)": "BTC <= 1.10x 200W SMA + Healthy L1 activity", "Prune / Exit Reference": "Partial 30%–50% Trim on Composite Cycle Heat Alert"},
            {"Asset Bucket": "3. DeFi & Mid-Cap Alts", "Buy Reference (Consultative)": "BTC <= 1.10x 200W SMA + Real Earnings > 0 + Contractual Fee Switch", "Prune / Exit Reference": "100% Exit on Composite BTC Alert OR Fundamental Thesis Break"},
            {"Asset Bucket": "4. High-Growth Tech / AI / SaaS", "Buy Reference (Consultative)": "Firm EBIT-PEG (EV/EBIT_adj,NTM ÷ g_EBIT) <= 1.2x + Reverse DCF", "Prune / Exit Reference": "0% Valuation Pruning (Exit ONLY on Narrative Break / Moat Loss)"},
            {"Asset Bucket": "5. Cash Cows & Tollbooths", "Buy Reference (Consultative)": "Equity FCF-PEGY (P/FCF_post-SBC,NTM ÷ [g+DY+NetBBK]) <= 1.2x", "Prune / Exit Reference": "Partial trim if > 1.4x OR Sloan_Op > +10% OR GM erosion"},
            {"Asset Bucket": "6. Global Banks & Insurers", "Buy Reference (Consultative)": "Financial PEGY <= 1.0x + P/TBV_adj & ROTCE > Ke + CET1_adj >= 8.5%", "Prune / Exit Reference": "PEGY > 1.5x OR Structural ROTCE < Ke"},
            {"Asset Bucket": "7. Retail & Consumer", "Buy Reference (Consultative)": "Firm EBIT-PEG <= 1.2x WITH SSS > 0%", "Prune / Exit Reference": "> 1.4x OR SSS < 0% (Value Trap veto)"},
            {"Asset Bucket": "8. Cyclicals & Commodities", "Buy Reference (Consultative)": "Mid-Cycle DCF + Multiple vs OWN 10Y historical median", "Prune / Exit Reference": "Cycle peak (depressed multiple on peak margins vs own 10Y median)"},
            {"Asset Bucket": "9. Core US ETFs & Bolsa 1 T-Bills", "Buy Reference (Consultative)": "Core: SPLG/VOO/QQQM; Bolsa 1: VBIL/CLIP/SGOV (>= 10–15% NAV)", "Prune / Exit Reference": "Bolsa 1 UNTOUCHABLE for buys; Shannon Inflow refills Bolsa 1 first"},
        ]

        # Consultative Timing Table (Zero Tax-Drag / Zero 252d Beta)
        consultative_rows: List[ConsultativeTimingRow] = []
        for pos in portfolio.positions:
            tk = pos.ticker.upper()
            avg_px = pos.avg_buy_price_usd if pos.avg_buy_price_usd > 0 else pos.current_price_usd
            est_gain_pct = round(((pos.current_price_usd / max(1e-8, avg_px)) - 1.0) * 100.0, 2) if avg_px > 0 else 0.0
            tier_lbl = self._classify_v4_tier(pos.category, tk, pos.target_weight_pct)

            if tk in BOLSA_1_TICKERS:
                ind_str = f"Bolsa 1 T-Bill Reserve ({pos.target_weight_pct:.1f}% NAV vs 10–15% floor)"
                buy_ref = "PRIORITY #1 for Shannon Inflow whenever Bolsa 1 < 10–15% NAV"
                prune_ref = "UNTOUCHABLE for opportunistic buys (Solvency & LTV defense only)"
                status = "Refill Priority" if not bolsa_1_ok else "Bolsa 1 Compliant"
                shannon_ok = not bolsa_1_ok
            elif tk in cryptos or tk.endswith("-USD"):
                c_p = cryptos.get(tk) or cryptos.get("SKY-USD" if tk == "MKR-USD" else tk)
                if c_p:
                    om = c_p.onchain_metrics
                    tv = c_p.tokenomics_valuation
                    mz = _opt_float(om.get("mvrv_rolling_4y_z"))
                    s200x = _opt_float(om.get("price_to_200w_sma_x"))
                    re_m = _opt_float(tv.get("protocol_real_earnings_m"))
                    ind_str = f"MVRV 4Y Z: {_fmt_val(mz, '.2f')} | P/200W: {_fmt_val(s200x, '.2f', 'x')} | RealEarn: {_fmt_val(re_m, '+.1f', 'M')}"
                    if tk == "BTC-USD":
                        buy_ref = "MVRV 4Y Z <= 0.0 OR Price <= 1.10x 200W SMA"
                        prune_ref = "Composite Stationary Cycle Heat Alert"
                        in_buy = (mz is not None and mz <= 0.0) or (s200x is not None and s200x <= 1.10)
                        in_prune = bool(om.get("composite_cycle_heat_alert", False))
                    elif tk in ("ETH-USD", "SOL-USD"):
                        buy_ref = "BTC <= 1.10x 200W SMA"
                        prune_ref = "30%–50% Partial Trim on Composite Cycle Heat Alert"
                        in_buy = (btc_px_to_200w is not None and btc_px_to_200w <= 1.10)
                        in_prune = btc_heat_alert
                    else:
                        buy_ref = "BTC <= 1.10x 200W SMA + Real Earnings > 0 + Contractual Fee Switch"
                        prune_ref = "100% Exit on Composite BTC Alert or Fundamental Thesis Break"
                        in_buy = (btc_px_to_200w is not None and btc_px_to_200w <= 1.10) and (re_m is not None and re_m > 0)
                        in_prune = btc_heat_alert or (re_m is not None and re_m < -50.0)
                    status = "Accumulate Window" if in_buy else ("Composite Heat Alert (Review Trim)" if in_prune else "Hold / Neutral Band")
                    shannon_ok = in_buy and bolsa_1_ok
                else:
                    ind_str = "N/A (Crypto profile unavailable)"
                    buy_ref = "N/A"
                    prune_ref = "N/A"
                    status = "Unavailable"
                    shannon_ok = False
            elif tk in eq_map:
                e = eq_map[tk]
                vm = e.valuation_methods
                fh = e.forensic_health
                sec = e.sector_vertical
                pegy_v = _opt_float(vm.get("consistent_pegy_val"))
                pegy_t = str(vm.get("consistent_pegy_type") or "Consistent PEGY")
                z2 = _opt_float(fh.get("altman_z_double_prime"))
                alt_veto = bool(fh.get("altman_veto", False))
                ben_veto = bool(fh.get("beneish_veto", False))
                ind_str = f"{pegy_t}: {_fmt_val(pegy_v, '.2f', 'x')} | Z'': {_fmt_val(z2, '.2f')} | ROIC: {_fmt_val(_opt_float(fh.get('roic_goodwill_pct')), '.1f', '%')}"
                if alt_veto or ben_veto:
                    buy_ref = "BLOCKED — V4 Hard Forensic Veto"
                    prune_ref = "Review Exit (Altman Z'' < 1.10 or Beneish M > -1.78)"
                    status = "⛔ HARD VETO (Forensic)"
                    shannon_ok = False
                elif sec == "TECH_HIGH_GROWTH":
                    buy_ref = "Firm EBIT-PEG <= 1.20x + Reverse DCF"
                    prune_ref = "0% Valuation Pruning (Exit on Narrative Break ONLY)"
                    in_buy = pegy_v is not None and pegy_v <= 1.20
                    status = "Gold Buy Band" if in_buy else "Compounder Hold (0% Valuation Pruning)"
                    shannon_ok = in_buy and bolsa_1_ok
                elif sec in ("FINANCIAL_BANK", "INSURANCE"):
                    buy_ref = "Financial PEGY <= 1.00x + P/TBV_adj & ROTCE > Ke"
                    prune_ref = "Financial PEGY > 1.50x OR ROTCE < Ke"
                    in_buy = pegy_v is not None and pegy_v <= 1.00
                    in_prune = pegy_v is not None and pegy_v > 1.50
                    status = "Gold Buy Band" if in_buy else ("Review Partial Trim" if in_prune else "Neutral Hold")
                    shannon_ok = in_buy and bolsa_1_ok
                elif sec == "CYCLICAL":
                    own_rel = _opt_float(vm.get("cyclical_vs_own_hist_ratio_x"))
                    ind_str = f"vs Own 10Y Med: {_fmt_val(own_rel, '.2f', 'x')} | {pegy_t}: {_fmt_val(pegy_v, '.2f', 'x')}"
                    buy_ref = "Trough vs OWN 10Y historical median + Mid-Cycle DCF"
                    prune_ref = "Peak vs OWN 10Y historical median"
                    in_buy = (own_rel is not None and own_rel >= 1.15)
                    status = "Mid-Cycle Trough Candidate" if in_buy else "Hold / Monitor Cycle"
                    shannon_ok = in_buy and bolsa_1_ok
                else:
                    buy_ref = f"{pegy_t} <= 1.20x + Forensic Pass"
                    prune_ref = f"{pegy_t} > 1.40x OR Quality Deterioration"
                    in_buy = pegy_v is not None and pegy_v <= 1.20
                    in_prune = pegy_v is not None and pegy_v > 1.40
                    status = "Gold Buy Band" if in_buy else ("Review Partial Trim" if in_prune else "Neutral Hold")
                    shannon_ok = in_buy and bolsa_1_ok
            else:
                ind_str = f"Core/Sector ETF | ECY: {_fmt_val(ecy_val, '.2f', '%')} | HY OAS: {_fmt_val(hy_oas_val, '.0f', ' bps')}"
                buy_ref = "Prefer low-cost RIC (SPLG 0.02%, VOO 0.03%, QQQM 0.15%)"
                prune_ref = "Rebalance via Shannon Inflow (only if drift exceeds tolerance)"
                status = "Core Structural Holding"
                shannon_ok = bolsa_1_ok

            consultative_rows.append(ConsultativeTimingRow(
                asset_ticker=tk,
                asset_name=pos.name,
                framework_category=pos.category if pos.sector_vertical == "OTHER" else pos.sector_vertical,
                target_weight_pct=pos.target_weight_pct,
                current_weight_pct=pos.current_weight_pct,
                weight_drift_pp=pos.weight_drift_pp,
                primary_indicator_current=ind_str,
                framework_buy_reference=buy_ref,
                framework_prune_reference=prune_ref,
                consultative_status_vs_reference=status,
                estimated_unrealized_gain_pct=est_gain_pct,
                shannon_inflow_eligible=shannon_ok,
                v4_tier_band=tier_lbl,
            ))

        return RiskLeverageTimingBundle(
            performance_risk_metrics=performance_risk_metrics,
            panic_thermometer=panic_thermometer,
            adtv_liquidity_table=adtv_table,
            solvency_leverage_panel=solvency_leverage_panel,
            aave_v3_stress_test_table=aave_stress_rows,
            framework_rules_documentation=framework_rules_documentation,
            consultative_asset_timing_table=consultative_rows,
            vix_indicator=panic_thermometer,
            convex_ltv_panel=solvency_leverage_panel,
        )
