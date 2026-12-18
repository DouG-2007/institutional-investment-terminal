"""
MODULE 5: RISK MONITOR, CONVEX LEVERAGE & CONSULTATIVE TIMING DOCUMENTATION
STRICT ARCHITECTURAL RULE: The system is NOT an automated trading bot and does NOT perform mechanical
calendar rebalancing. Timing guidelines, capital additions (Shannon Inflow), and pruning references are presented
strictly as Consultative / Non-Binding Strategic References alongside estimated tax drag
(Tax-Drag Hurdle Rate), enabling disciplined, discretionary decision-making by the institutional investor.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Any, Dict, List, Optional

from core.portfolio_engine import PortfolioOverviewBundle
from core.equity_engine import EquityFullAnalysis
from core.crypto_engine import CryptoFullProfile
from core.live_quant_fetcher import fetch_live_aave_v3_usdc_borrow_rate, fetch_live_sp500_pe

# Aave V3 Ethereum WBTC collateral liquidation threshold (78.0%)
AAVE_V3_WBTC_LIQ_THRESHOLD = 0.78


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
    capital_gains_tax_rate_pct: float
    tax_drag_hurdle_rate_pct: float  # Minimum post-sale drawdown required to offset capital gains tax
    shannon_inflow_eligible: bool
    beta_252d_risk: Optional[float] = None
    sizing_risk_flag: str = "N/A (252d Beta Unavailable)"


@dataclass
class RiskLeverageTimingBundle:
    # 5.1 Performance, Risk & Liquidity
    performance_risk_metrics: Dict[str, Any]
    vix_indicator: Dict[str, Any]
    adtv_liquidity_table: List[Dict[str, Any]]
    # Convex Anti-Cyclical Leverage Panel (LTV Global)
    convex_ltv_panel: Dict[str, Any]
    aave_v3_stress_test_table: List[Dict[str, Any]]
    # 5.2 Consultative Strategic Reference Section
    framework_rules_documentation: List[Dict[str, str]]
    consultative_asset_timing_table: List[ConsultativeTimingRow]


class RiskTimingEngine:
    def __init__(self) -> None:
        pass

    def build_risk_and_consultative_timing(
        self,
        portfolio: PortfolioOverviewBundle,
        equities: List[EquityFullAnalysis],
        cryptos: Dict[str, CryptoFullProfile],
        fed_funds_rate_pct: Optional[float] = None,
        shiller_cape: Optional[float] = None,
        vix_current: Optional[float] = None,
        capital_gains_tax_rate_pct: float = 15.0,
        backtest_metrics: Optional[Dict[str, Any]] = None,
        live_adtv_map_m: Optional[Dict[str, float]] = None,
        aave_v3_borrow_rate_pct: Optional[float] = None,
        aave_liq_threshold_pct: Optional[float] = None,
    ) -> RiskLeverageTimingBundle:
        cap = portfolio.capital_usd
        ff_rate = _opt_float(fed_funds_rate_pct)
        vix_val = _opt_float(vix_current)

        # ======================================================================
        # 5.1 RISK METRICS, LIQUIDITY & CONVEX LEVERAGE
        # ======================================================================
        bt = backtest_metrics or {}
        if bt and bt.get("data_source") == "LIVE_YFINANCE_HISTORY":
            sharpe = _opt_float(bt.get("sharpe_ratio"))
            sortino = _opt_float(bt.get("sortino_ratio"))
            cagr_port_pct = _opt_float(bt.get("portfolio_cagr_pct"))
            max_dd_pct = _opt_float(bt.get("max_drawdown_pct"))
            calmar = _opt_float(bt.get("calmar_ratio"))
            if calmar is None and cagr_port_pct is not None and max_dd_pct is not None:
                calmar = round(cagr_port_pct / max(0.5, max_dd_pct), 2)
            risk_src = f"Real 3y Portfolio History ({bt.get('period_days', 0)} trading days)"
        else:
            sharpe = None
            sortino = None
            cagr_port_pct = None
            max_dd_pct = None
            calmar = None
            risk_src = str(bt.get("data_source") or "UNAVAILABLE (3Y Backtest Unavailable)")

        if calmar is None:
            calmar_cls = "N/A (Backtest Unavailable)"
        elif calmar > 3.0:
            calmar_cls = f"Legendary ({calmar:.2f} > 3.0)"
        elif calmar >= 1.0:
            calmar_cls = f"Optimal ({calmar:.2f} between 1.0 and 2.0+)"
        elif calmar >= 0.5:
            calmar_cls = f"Acceptable ({calmar:.2f} between 0.5 and 1.0)"
        else:
            calmar_cls = f"Poor ({calmar:.2f} < 0.5)"

        port_beta_252d = _opt_float(bt.get("portfolio_beta_252d"))
        per_asset_beta = bt.get("per_asset_beta_252d") or {}
        jensens_alpha = _opt_float(bt.get("jensens_alpha_pct"))
        expected_sml = _opt_float(bt.get("expected_sml_cagr_pct"))
        if expected_sml is None and cagr_port_pct is not None and jensens_alpha is not None:
            expected_sml = round(cagr_port_pct - jensens_alpha, 2)
        avg_corr = _opt_float(bt.get("avg_pairwise_corr"))
        div_status = str(
            bt.get("diversification_status")
            or f"N/A (Correlation Unavailable — {len(portfolio.positions)} assets)"
        )
        high_corr_pairs = bt.get("high_corr_pairs") or []

        sortino_ref = (
            f"> Sharpe ({sortino:.2f} > {sharpe:.2f} — Upside Skew / Downside Protected)"
            if (sortino is not None and sharpe is not None)
            else "N/A (Backtest Unavailable)"
        )

        performance_risk_metrics = {
            "sharpe_ratio": sharpe,
            "sharpe_reference": "> 1.0 (Optimal Return-to-Volatility Profile)",
            "sortino_ratio": sortino,
            "sortino_reference": sortino_ref,
            "portfolio_cagr_est_pct": cagr_port_pct,
            "portfolio_max_drawdown_pct": max_dd_pct,
            "calmar_ratio": calmar,
            "calmar_reference": "< 0.5 Poor | 0.5-1.0 Acceptable | 1.0-2.0 Optimal | > 3.0 Legendary",
            "calmar_classification": calmar_cls,
            "portfolio_beta_252d": port_beta_252d,
            "per_asset_beta_252d": per_asset_beta,
            "jensens_alpha_pct": jensens_alpha,
            "expected_sml_cagr_pct": expected_sml,
            "avg_pairwise_corr": avg_corr,
            "diversification_status": div_status,
            "high_corr_pairs": high_corr_pairs,
            "beta_scope_rule": "Ex-Ante 252d Beta is restricted STRICTLY to Portfolio Risk, Position Sizing & LTV Buffer (NEVER in Ke/WACC).",
            "data_source": risk_src,
        }

        if vix_val is None:
            vix_cls = "N/A (Live VIX Unavailable)"
        elif vix_val > 30.0:
            vix_cls = "Extreme Fear (> 30 — Deep Value / Institutional Panic)"
        elif vix_val >= 15.0:
            vix_cls = "Normal (15 to 25 — Standard Market Volatility)"
        else:
            vix_cls = "Complacency (< 15 — Low Implied Protection)"

        vix_indicator = {
            "vix_current": round(vix_val, 2) if vix_val is not None else None,
            "vix_reference": "> 30 Extreme Fear / Deep Value | 15-25 Normal | < 15 Complacency",
            "vix_classification": vix_cls,
        }

        # Live ADTV Audit (< 1% of Average Daily Trading Volume to avoid slippage)
        live_adtv = live_adtv_map_m or {}
        adtv_table: List[Dict[str, Any]] = []
        for pos in portfolio.positions:
            adtv_m = _opt_float(live_adtv.get(pos.ticker))
            if adtv_m is not None and adtv_m > 0.0:
                adtv_usd = adtv_m * 1e6
                pos_pct_adtv = (pos.allocated_usd / adtv_usd) * 100.0
                adtv_table.append({
                    "Ticker": pos.ticker,
                    "Ativo": pos.name,
                    "Portfolio Position (USD)": round(pos.allocated_usd, 2),
                    "Average Daily ADTV ($M)": round(adtv_m, 1),
                    "% do ADTV": round(pos_pct_adtv, 4),
                    "Reference Threshold": "< 1.0000% of ADTV",
                    "Status Slippage": (
                        "Full Institutional Liquidity (< 1% ADTV — Zero Slippage)"
                        if pos_pct_adtv < 1.0
                        else "SLIPPAGE ALERT (>= 1% ADTV)"
                    ),
                })
            else:
                adtv_table.append({
                    "Ticker": pos.ticker,
                    "Ativo": pos.name,
                    "Portfolio Position (USD)": round(pos.allocated_usd, 2),
                    "Average Daily ADTV ($M)": None,
                    "% do ADTV": None,
                    "Reference Threshold": "< 1.0000% of ADTV",
                    "Status Slippage": "N/A (Live ADTV Unavailable)",
                })

        # ======================================================================
        # CONVEX COUNTER-CYCLICAL LEVERAGE PANEL (GLOBAL LTV)
        # ======================================================================
        # LTV_Global = (Peso_Stocks * LTV_Stocks) + (Peso_BTC * LTV_BTC)
        btc_prof = cryptos.get("BTC-USD")
        btc_ot = getattr(btc_prof, "onchain_timing", None) if btc_prof else None
        btc_om = getattr(btc_prof, "onchain_metrics", None) if btc_prof else None
        btc_mm = getattr(btc_prof, "mining_metrics", None) if btc_prof else None

        btc_mvrv_z = _opt_float(
            (btc_ot or {}).get("mvrv_z_score") if btc_ot is not None else (btc_om or {}).get("mvrv_z_score")
        )
        btc_asopr = _opt_float((btc_om or {}).get("asopr"))
        hash_ribbon_raw = (btc_mm or {}).get("hash_ribbon_crossed_up")
        hash_ribbon_ok: Optional[bool] = bool(hash_ribbon_raw) if hash_ribbon_raw is not None else None

        btc_nupl = _opt_float(
            (btc_ot or {}).get("nupl") if btc_ot is not None else (btc_om or {}).get("nupl")
        )
        btc_px_to_200w = _opt_float((btc_om or {}).get("price_to_200w_sma_x"))

        weight_stocks = getattr(portfolio, "ltv_eligible_stocks_weight_pct", 50.0) / 100.0
        weight_btc_collat = getattr(portfolio, "ltv_eligible_btc_weight_pct", 50.0) / 100.0
        ltv_stocks_pct = 20.0
        ltv_btc_pct = 20.0
        ltv_global_pct = round(weight_stocks * ltv_stocks_pct + weight_btc_collat * ltv_btc_pct, 2)

        ibkr_box_spread_rate = round(ff_rate + 0.35, 2) if ff_rate is not None else None
        if aave_v3_borrow_rate_pct is not None:
            aave_v3_usdc_borrow_rate: Optional[float] = round(float(aave_v3_borrow_rate_pct), 2)
            aave_borrow_src = "CALLER_OVERRIDE"
        else:
            raw_aave_rate, aave_borrow_src = fetch_live_aave_v3_usdc_borrow_rate()
            aave_v3_usdc_borrow_rate = round(float(raw_aave_rate), 2) if _is_num(raw_aave_rate) else None

        if shiller_cape is not None:
            eq_market_pe: Optional[float] = round(float(shiller_cape), 1)
            eq_pe_src = "CALLER_LIVE_PE"
        else:
            raw_eq_pe, eq_pe_src = fetch_live_sp500_pe()
            eq_market_pe = round(float(raw_eq_pe), 1) if _is_num(raw_eq_pe) else None

        tot_collat_w = weight_stocks + weight_btc_collat
        if tot_collat_w <= 0.0:
            blended_borrow_cost: Optional[float] = None
        else:
            need_stocks_rate = weight_stocks > 0.0 and ibkr_box_spread_rate is None
            need_btc_rate = weight_btc_collat > 0.0 and aave_v3_usdc_borrow_rate is None
            if need_stocks_rate or need_btc_rate:
                blended_borrow_cost = None
            else:
                s_rate = ibkr_box_spread_rate or 0.0
                b_rate = aave_v3_usdc_borrow_rate or 0.0
                blended_borrow_cost = round(
                    (weight_stocks / tot_collat_w) * s_rate
                    + (weight_btc_collat / tot_collat_w) * b_rate,
                    2,
                )

        turbo_condition_met = (
            (eq_market_pe is not None and eq_market_pe < 28.0)
            or (btc_mvrv_z is not None and btc_mvrv_z < 0.50)
        )
        reversal_confirmed = (hash_ribbon_ok is True) and (btc_asopr is not None and btc_asopr > 1.0)
        beta_adj_ltv: Optional[float] = (
            None
            if port_beta_252d is None
            else (25.0 if port_beta_252d <= 1.0 else (22.5 if port_beta_252d <= 1.25 else 20.0))
        )

        hash_lbl = "OK" if hash_ribbon_ok is True else ("N/A" if hash_ribbon_ok is None else "Wait")
        if eq_market_pe is None and btc_mvrv_z is None:
            turbo_status_str = "UNAVAILABLE (S&P 500 P/E and BTC MVRV Z Telemetry Unavailable)"
        elif turbo_condition_met and reversal_confirmed:
            turbo_status_str = "TURBO TRIGGER ACTIVE (Bottom Conditions + Confirmed Reversal)"
        else:
            turbo_status_str = (
                f"INACTIVE (S&P P/E {_fmt_val(eq_market_pe, '.1f', 'x')} | "
                f"BTC MVRV Z {_fmt_val(btc_mvrv_z, '.2f')} | "
                f"Confirmations: Hash Ribbon={hash_lbl}, aSOPR={_fmt_val(btc_asopr, '.3f')})"
            )

        liq_threshold = (
            float(aave_liq_threshold_pct) / 100.0
            if _is_num(aave_liq_threshold_pct) and float(aave_liq_threshold_pct) > 0.0
            else AAVE_V3_WBTC_LIQ_THRESHOLD
        )

        convex_ltv_panel = {
            "formula_used": "LTV_Global = (Peso_Stocks × LTV_Stocks) + (Peso_BTC × LTV_BTC)",
            "weight_stocks_pct": weight_stocks * 100.0,
            "ltv_stocks_pct": ltv_stocks_pct,
            "weight_btc_pct": weight_btc_collat * 100.0,
            "ltv_btc_pct": ltv_btc_pct,
            "ltv_global_current_pct": ltv_global_pct,
            "total_debt_usd": round(cap * (ltv_global_pct / 100.0), 2),
            "ibkr_box_spread_rate_pct": ibkr_box_spread_rate,
            "ibkr_formula": (
                f"Fed Funds ({ff_rate:.2f}%) + 0.35% p.a. = {ibkr_box_spread_rate:.2f}% p.a."
                if (ff_rate is not None and ibkr_box_spread_rate is not None)
                else "N/A (Fed Funds Rate Unavailable)"
            ),
            "aave_v3_wbtc_usdc_borrow_rate_pct": aave_v3_usdc_borrow_rate,
            "aave_borrow_rate_source": aave_borrow_src,
            "aave_v3_wbtc_liq_threshold_pct": round(liq_threshold * 100.0, 1),
            "equity_market_pe": eq_market_pe,
            "equity_pe_source": eq_pe_src,
            "blended_carry_cost_pct": blended_borrow_cost,
            "ltv_structural_base_ref": "20.0% continuous fixed baseline (expandable up to 25.0% tactical wealth-max ceiling; zero 10% defensive deleveraging)",
            "turbo_trigger_ref": "28.0% to 30.0% LTV in acute panic (S&P 500 P/E < 28x or BTC MVRV Z < 0.5) paired with confirmed technical reversal (Hash Ribbon Buy + aSOPR > 1.0)",
            "turbo_trigger_status": turbo_status_str,
            "defensive_reduction_ref": "Eliminated per parity backtest (Maintain continuous 20%–25% structural LTV; no 10% drop in high rates)",
            "defensive_reduction_status": (
                f"CONTINUOUS FLOOR ACTIVE (Base 20.0%–25.0% | Fed Funds {_fmt_val(ff_rate, '.2f', '%')} | "
                f"Hard-Cap Buffer at 45.0%–50.0% LTV Intact)"
            ),
            "margin_call_safety_ceiling_pct": 45.0,
            "max_collateral_drop_before_45_ltv_pct": round((1.0 - (ltv_global_pct / 45.0)) * 100.0, 1),
            "portfolio_beta_252d": port_beta_252d,
            "beta_adjusted_ltv_guidance_pct": beta_adj_ltv,
            "beta_252d_risk_note": (
                f"252d Ex-Ante Portfolio Beta ({port_beta_252d:.2f} vs SPY) calibrates tactical LTV band ceiling at {beta_adj_ltv:.1f}% inside 20%–25% base."
                if (port_beta_252d is not None and beta_adj_ltv is not None)
                else "252d Ex-Ante Portfolio Beta unavailable (requires 252d live return history)."
            ),
        }

        # DeFi Carry Cost Stress-Test (Aave V3 WBTC/USDC Borrow Rate Spikes)
        base_btc_collat_usd = cap * weight_btc_collat
        base_aave_debt_usd = base_btc_collat_usd * (ltv_btc_pct / 100.0)
        aave_stress_scenarios = [
            (f"Normal Base Scenario ({aave_borrow_src})", aave_v3_usdc_borrow_rate, 0.0),
            ("Moderate Stress (Pool Utilization > 85%)", 11.50, -15.0),
            ("Euphoria Peak / Kink Rate (Utilization > 92%)", 19.80, -25.0),
            ("Extreme DeFi Liquidity Shock (Max Kink + BTC Dump)", 32.00, -40.0),
        ]
        aave_v3_stress_test_table: List[Dict[str, Any]] = []
        for sc_name, rate_aa, btc_shock_pct in aave_stress_scenarios:
            if rate_aa is None:
                aave_v3_stress_test_table.append({
                    "Aave V3 Stress Scenario": sc_name,
                    "Borrow Rate USDC (% p.a.)": "N/A",
                    "Simulated BTC Collateral Shock": f"{btc_shock_pct:+.0f}%",
                    "Annual Interest Cost ($)": None,
                    "Resulting 1Y BTC LTV (Without Amortization)": "N/A (Borrow Rate Unavailable)",
                    "Health Factor Aave V3 (Liq = 1.00)": "N/A (Borrow Rate Unavailable)",
                    "Risk Assessment": (
                        "No BTC collateral allocated in SQLite (Zero Aave Liquidation Exposure)"
                        if base_btc_collat_usd <= 0
                        else "N/A (Live Aave V3 Borrow Rate Unavailable)"
                    ),
                })
                continue
            stressed_collat = base_btc_collat_usd * (1.0 + btc_shock_pct / 100.0)
            stressed_debt_1y = base_aave_debt_usd * (1.0 + rate_aa / 100.0)
            resulting_ltv_1y = (stressed_debt_1y / stressed_collat) * 100.0 if stressed_collat > 0 else 0.0
            health_factor = (stressed_collat * liq_threshold) / stressed_debt_1y if stressed_debt_1y > 0 else 9.9
            aave_v3_stress_test_table.append({
                "Aave V3 Stress Scenario": sc_name,
                "Borrow Rate USDC (% p.a.)": f"{rate_aa:.2f}%",
                "Simulated BTC Collateral Shock": f"{btc_shock_pct:+.0f}%",
                "Annual Interest Cost ($)": round(base_aave_debt_usd * (rate_aa / 100.0), 2),
                "Resulting 1Y BTC LTV (Without Amortization)": f"{resulting_ltv_1y:.2f}%" if base_btc_collat_usd > 0 else "0.00% (No BTC Collat)",
                "Health Factor Aave V3 (Liq = 1.00)": f"{health_factor:.2f}" if base_btc_collat_usd > 0 else "N/A (No BTC Collat)",
                "Risk Assessment": (
                    "No BTC collateral allocated in SQLite (Zero Aave Liquidation Exposure)"
                    if base_btc_collat_usd <= 0
                    else (
                        "Safe (LTV < 35% & Health Factor > 2.2)"
                        if resulting_ltv_1y < 35.0
                        else "Caution: Refinance to IBKR Fixed Box Spread or amortize via dividends"
                    )
                ),
            })

        # ======================================================================
        # 5.2 CONSULTATIVE TIMING, INFLOW & PRUNING DOCUMENTATION
        # ======================================================================
        framework_rules_documentation = [
            {
                "Asset Class / Vertical": "1. High-Growth Techs & Fintechs (e.g., NVDA, AMZN, GOOGL, ASML, NU)",
                "Primary Metric": "Reverse DCF + TAM Sanity + Enterprise PEGY (EV/EBIT NTM)",
                "Advisory Buy Reference": "Gold Range: Enterprise PEGY (EV/EBIT NTM) 0–1.20x + FCF Yield > rf (guides inflows & rotation)",
                "Advisory 50% Trim Reference": "0% Valuation Pruning (Compounder Structural Hold — exit ONLY on Narrative Break / moat loss)",
                "Strategic Note": "2010–2026 backtests confirm removing Beta from Ke/ranking and holding compounders until Narrative Break maximizes wealth.",
            },
            {
                "Asset Class / Vertical": "2. Cash Cows & Tollbooths (e.g., AAPL, MSFT, META, V, MA)",
                "Primary Metric": "Enterprise PEGY (EV/FCF NTM) + Quality Gates",
                "Advisory Buy Reference": "Gold Range: Enterprise PEGY (EV/FCF NTM) 0–1.20x + Sloan <= +10% & CFO/EBITDA >= 0.70x",
                "Advisory 50% Trim Reference": "Enterprise PEGY (EV/FCF NTM) > 1.40x or structural Gross Margin deterioration",
                "Strategic Note": "Quality-gated 50% pruning rotates mature FCF capital into discounted Gold Range compounders or BTC capitulation.",
            },
            {
                "Asset Class / Vertical": "3. Cyclicals & Hard Commodities (e.g., XOM, CAT, FCX, VALE)",
                "Primary Metric": "Inverse Relative Multiples vs Sector Median + Mid-Cycle DCF + Quality Gates",
                "Advisory Buy Reference": "Trough: P/E & EV/EBITDA > 1.15x Sector Median + Price <= 0.85x Fair Value DCF (+ Sloan/CFO quality)",
                "Advisory 50% Trim Reference": "Peak: P/E & EV/EBITDA < 0.80x Sector Median OR Price > 1.25x Fair Value DCF",
                "Strategic Note": "Sector Median shields against skew; in cyclicals, low P/E flags unsustainable peak earnings and high P/E signals trough.",
            },
            {
                "Asset Class / Vertical": "4. Financial Sector & Banks (e.g., JPM, BAC, DBSDY)",
                "Primary Metric": "Excess Return Model / Reg. FCFE + Financial PEGY + P/B Companion Gate",
                "Advisory Buy Reference": "Financial PEGY 0 to 1.00x WITH P/B >= 1.0x (or P/B < 1.0x ONLY if ROE > Ke)",
                "Advisory 50% Trim Reference": "Financial PEGY > 1.50x",
                "Strategic Note": "P/B < 1.0x enables buy ONLY if ROE > Ke (else Value Trap veto). Fintechs (NU) map to High-Growth Tech.",
            },
            {
                "Asset Class / Vertical": "5. Defensives & Dividend Aristocrats (e.g., WMT, PG, KO, JNJ)",
                "Primary Metric": "P/E & EV/EBITDA vs Sector Median + DCF + SSS & Quality Gates",
                "Advisory Buy Reference": "P/E & EV/EBITDA <= 0.85x Sector Median + Price <= 0.85x DCF (positive SSS & Gross Margin stability)",
                "Advisory 50% Trim Reference": "P/E & EV/EBITDA >= 1.20x Sector Median OR Price >= 1.20x DCF",
                "Strategic Note": "In physical retail, positive Same Store Sales (SSS) and accounting quality prevent relevance loss.",
            },
            {
                "Asset Class / Vertical": "6. Bitcoin (BTC — Sovereign Reserve Asset)",
                "Primary Metric": "NUPL, MVRV Z-Score, 200W SMA and Pi Cycle Top",
                "Advisory Buy Reference": "NUPL < 0.0 OR MVRV Z <= 0.50 OR Price <= 1.05x 200W SMA",
                "Advisory 50% Trim Reference": "Pi Cycle Top triggered (111d >= 2x 350d SMA — exclusive parabolic-top trigger)",
                "Strategic Note": "Exclusive Pi Cycle trigger avoids mid-bull whipsaws (no NUPL Reverse Cross trim); 50% core stays in cold storage.",
            },
            {
                "Asset Class / Vertical": "7A. Crypto L1 Majors (ETH, SOL — Core Infrastructure)",
                "Primary Metric": "BTC 200W SMA Cycle Floor + Network Fee Adoption",
                "Advisory Buy Reference": "Accumulate at historical BTC floor: BTC <= 1.05x 200W SMA (NUPL gate excluded)",
                "Advisory 50% Trim Reference": "0% Cyclical Pruning (Full-Cycle Hold — avoid -20% mid-altseason whipsaws)",
                "Strategic Note": "Major L1s accelerate after BTC Pi Cycle; parity backtests prove full-cycle hold beats partial/trailing exits.",
            },
            {
                "Asset Class / Vertical": "7B. Altcoins DeFi & Mid-Caps (AAVE, MKR, LINK, UNI, PENDLE)",
                "Primary Metric": "BTC 200W SMA Re-Entry + BTC Euphoria + Token Trailing DD + P/F & Real Earnings",
                "Advisory Buy Reference": "Strict Re-Entry Floor: BTC <= 1.05x 200W SMA + Healthy P/F (<= 35x) & Real Earnings > 0 (NUPL gate excluded)",
                "Advisory 50%/100% Trim Reference": "100% Exit: (BTC NUPL > 0.60 or MVRV Z > 3.0) + (Trailing DD >= 20% or P/F > 35x)",
                "Strategic Note": "Waiting for BTC <= 1.05x 200W SMA paired with Real Earnings > 0 and P/F <= 35x avoids early or inflationary entries.",
            },
        ]

        eq_map = {e.ticker: e for e in equities}
        btc_mvrv = btc_mvrv_z

        tax_rate_pct = max(0.0, float(capital_gains_tax_rate_pct))
        consultative_rows: List[ConsultativeTimingRow] = []
        for pos in portfolio.positions:
            tk = pos.ticker
            # Unrealized gain derived directly from portfolio cost basis vs live spot price
            # Tax-Drag Hurdle Rate = (Unrealized_Gain_% / (100 + Unrealized_Gain_%)) * Tax_Rate_%
            # Returns 0.0% when unrealized P&L <= 0 (zero tax drag when harvesting a loss)
            est_gain_pct = round(max(0.0, float(pos.pnl_pct)), 2)
            tax_paid_pct_of_position = (
                (est_gain_pct / (100.0 + est_gain_pct)) * tax_rate_pct
                if est_gain_pct > 0.0
                else 0.0
            )
            tax_drag_hurdle_pct = round(tax_paid_pct_of_position, 2)

            if tk == "BTC-USD" and "BTC-USD" in cryptos:
                c = cryptos["BTC-USD"]
                om = c.onchain_metrics or {}
                nupl_c = _opt_float(om.get("nupl"))
                mvrv_c = _opt_float(om.get("mvrv_z_score"))
                px_200w_c = _opt_float(om.get("price_to_200w_sma_x"))
                pi_cycle_raw = om.get("pi_cycle_top_triggered")
                ind_str = (
                    f"NUPL: {_fmt_val(nupl_c, '.2f')} | "
                    f"MVRV Z: {_fmt_val(mvrv_c, '.2f')} | "
                    f"Px/200W: {_fmt_val(px_200w_c, '.2f', 'x')}"
                )
                buy_ref = "NUPL < 0.0 or MVRV Z <= 0.5 or Px <= 1.05x 200W SMA"
                prune_ref = "Pi Cycle Top Active (111d >= 2x 350d SMA)"
                in_buy = (
                    (nupl_c is not None and nupl_c < 0.0)
                    or (mvrv_c is not None and mvrv_c <= 0.5)
                    or (px_200w_c is not None and px_200w_c <= 1.05)
                )
                in_prune = bool(pi_cycle_raw) if pi_cycle_raw is not None else False
                if nupl_c is None and mvrv_c is None and px_200w_c is None and pi_cycle_raw is None:
                    status = "Telemetry Unavailable (BTC On-Chain Metrics Missing)"
                    shannon_ok = False
                else:
                    status = (
                        "Within Aggressive Buy Reference"
                        if in_buy
                        else (
                            "Cycle Top Signal / Prune Reference"
                            if in_prune
                            else "Neutral Cycle Band (Hold / Discretionary DCA)"
                        )
                    )
                    shannon_ok = not in_prune
            elif tk in cryptos:
                c = cryptos[tk]
                tv = getattr(c, "tokenomics_valuation", None) or {}
                pf_val = _opt_float(tv.get("pf_ratio"))
                real_earn_m = _opt_float(tv.get("protocol_real_earnings_m"))
                real_earn_raw_ok = tv.get("protocol_real_earnings_positive")
                real_earn_ok = (
                    bool(real_earn_raw_ok)
                    if real_earn_raw_ok is not None
                    else (real_earn_m is not None and real_earn_m > 0.0)
                )
                pf_healthy = (pf_val is not None) and (pf_val > 0.0) and (pf_val <= 35.0)
                is_l1_major = tk in ("ETH-USD", "SOL-USD")
                btc_floor_buy = (btc_px_to_200w is not None) and (btc_px_to_200w <= 1.05)
                if is_l1_major:
                    ind_str = f"BTC Px/200W: {_fmt_val(btc_px_to_200w, '.2f', 'x')} | P/F: {_fmt_val(pf_val, '.1f', 'x')}"
                    in_buy = btc_floor_buy
                    buy_ref = "BTC <= 1.05x 200W SMA (Pure 200W Floor)"
                    prune_ref = "0% Cyclical Pruning (Full-Cycle L1 Hold)"
                    in_prune = False
                    if in_buy:
                        status = "Buy Reference (Historical BTC 200W Floor)"
                    elif btc_px_to_200w is None:
                        status = "Telemetry Unavailable (BTC 200W SMA Missing — Hold L1 Core)"
                    else:
                        status = "Structural Full-Cycle Hold (L1 Major — Avoid -20% Whipsaws)"
                    shannon_ok = in_buy or (btc_nupl is not None and btc_nupl <= 0.55)
                else:
                    c_onchain = getattr(c, "onchain_metrics", None) or {}
                    trailing_dd_90d = _opt_float(c_onchain.get("trailing_drawdown_90d_pct"))
                    dd_str = f"-{trailing_dd_90d:.1f}%" if trailing_dd_90d is not None else "N/A"
                    re_str = f"${real_earn_m:+.1f}M" if real_earn_m is not None else "N/A"
                    ind_str = (
                        f"BTC Px/200W: {_fmt_val(btc_px_to_200w, '.2f', 'x')} | DD90d: {dd_str} | "
                        f"Real Earn: {re_str} | P/F: {_fmt_val(pf_val, '.1f', 'x')}"
                    )
                    in_buy = btc_floor_buy and real_earn_ok and pf_healthy
                    buy_ref = "BTC <= 1.05x 200W SMA + Healthy P/F (<= 35x) & Real Earnings > 0"
                    prune_ref = "(BTC NUPL > 0.60 or MVRV Z > 3.0) + (Trailing DD >= 20% or P/F > 35x)"
                    btc_euphoria = (
                        (btc_nupl is not None and btc_nupl > 0.60)
                        or (btc_mvrv is not None and btc_mvrv > 3.0)
                    )
                    defi_weakness = (
                        (trailing_dd_90d is not None and trailing_dd_90d >= 20.0)
                        or (pf_val is not None and pf_val > 35.0)
                    )
                    in_prune = btc_euphoria and defi_weakness
                    if in_prune:
                        status = "Cyclical Exit Reference"
                    elif in_buy:
                        status = "Buy Reference (BTC 200W SMA Floor + Real Earnings & P/F Discount)"
                    elif btc_floor_buy and not (real_earn_ok and pf_healthy):
                        status = "Blocked at Floor (Requires Real Earnings > 0 & P/F <= 35x)"
                    elif btc_px_to_200w is None and pf_val is None and real_earn_m is None:
                        status = "Telemetry Unavailable (Crypto On-Chain & Fee Data Missing)"
                    else:
                        status = "Mid-Cycle DeFi/Alt (Monitor BTC 200W, P/F & Real Earnings)"
                    shannon_ok = in_buy
            elif tk in eq_map:
                e = eq_map[tk]
                vm = e.valuation_methods or {}
                fh = e.forensic_health or {}
                qs = getattr(e, "qualitative_strategy", None) or {}
                sec = e.sector_vertical

                sloan_v = _opt_float(fh.get("sloan_ratio_pct"))
                cfo_eb = _opt_float(fh.get("fco_to_ebitda"))
                roic_v = _opt_float(fh.get("roic_goodwill_pct"))
                gm_delta = _opt_float(qs.get("gross_margin_5y_delta_pp"))
                g_impl = _opt_float(vm.get("reverse_dcf_g_impl_pct"))
                g_fund = _opt_float(vm.get("g_fund_projected_pct"))

                quality_ok = (sloan_v is not None and sloan_v <= 10.0) and (
                    sec == "FINANCIAL_BANK" or (cfo_eb is not None and cfo_eb >= 0.70)
                )

                if sec == "TECH_HIGH_GROWTH":
                    val = _opt_float(vm.get("enterprise_pegy_ev_ebit"))
                    ind_str = (
                        f"Ent. PEGY (EV/EBIT): {_fmt_val(val, '.2f', 'x')} | "
                        f"g_impl: {_fmt_val(g_impl, '.1f', '%')} vs g_fund: {_fmt_val(g_fund, '.1f', '%')}"
                    )
                    buy_ref = "Enterprise PEGY (EV/EBIT NTM) between 0 and 1.20x"
                    prune_ref = "0% Valuation Pruning (Hold — Exit ONLY on Narrative Break / Moat Loss)"
                    in_buy = (val is not None) and (val <= 1.20)
                    in_prune = False
                elif sec in ["TECH_CASH_COW", "FINANCIAL_TOLLBOOTH"]:
                    val = _opt_float(vm.get("enterprise_pegy_ev_fcf"))
                    sloan_str = f"{sloan_v:+.1f}%" if sloan_v is not None else "N/A"
                    ind_str = (
                        f"Ent. PEGY (EV/FCF): {_fmt_val(val, '.2f', 'x')} | "
                        f"Sloan: {sloan_str} | CFO/EB: {_fmt_val(cfo_eb, '.2f', 'x')}"
                    )
                    buy_ref = "Enterprise PEGY (EV/FCF NTM) 0–1.20x + Quality Gates"
                    prune_ref = "Enterprise PEGY (EV/FCF NTM) > 1.40x OR Sloan > +10% OR Structural GM Erosion"
                    in_buy = (val is not None) and (val <= 1.20) and quality_ok
                    in_prune = (
                        (val is not None and val > 1.40)
                        or (sloan_v is not None and sloan_v > 10.0)
                        or (gm_delta is not None and gm_delta <= -3.0)
                    )
                elif sec == "FINANCIAL_BANK":
                    val = _opt_float(vm.get("pegy_financeiro"))
                    pb = _opt_float(vm.get("pb_current"))
                    ptbv = _opt_float(vm.get("ptbv_current"))
                    roe_b = roic_v
                    ke_b = _opt_float(vm.get("cost_of_equity_pct"))
                    ind_str = (
                        f"PEGY Fin: {_fmt_val(val, '.2f', 'x')} | "
                        f"P/B: {_fmt_val(pb, '.2f', 'x')} | "
                        f"P/TBV: {_fmt_val(ptbv, '.2f', 'x')} | "
                        f"ROE: {_fmt_val(roe_b, '.1f', '%')}"
                    )
                    buy_ref = "Financial PEGY 0 to 1.00x WITH P/B >= 1.0x (or P/B < 1.0x iff ROE > Ke)"
                    prune_ref = "Financial PEGY > 1.50x OR structural ROE < Ke"
                    pb_ok_b = (pb is not None and pb >= 1.0) or (
                        pb is not None and pb < 1.0 and roe_b is not None and ke_b is not None and roe_b > ke_b
                    )
                    in_buy = (val is not None) and (val <= 1.00) and pb_ok_b
                    in_prune = (
                        (val is not None and val > 1.50)
                        or (roe_b is not None and ke_b is not None and roe_b < ke_b)
                    )
                elif sec == "RETAIL":
                    val = _opt_float(vm.get("enterprise_pegy_ev_ebit"))
                    sss_raw = str(fh.get("sss_same_store_sales") or "")
                    sss_match = re.search(r"([+-]?\d+(?:\.\d+)?)\s*%", sss_raw)
                    sss_val = float(sss_match.group(1)) if sss_match else None
                    sss_negative = bool(sss_val is not None and sss_val < 0.0)
                    sloan_str = f"{sloan_v:+.1f}%" if sloan_v is not None else "N/A"
                    ind_str = (
                        f"Ent. PEGY (EV/EBIT NTM w/ SSS): {_fmt_val(val, '.2f', 'x')} | "
                        f"Sloan: {sloan_str} | CFO/EB: {_fmt_val(cfo_eb, '.2f', 'x')}"
                    )
                    if sss_negative:
                        ind_str += f" | SSS VETO ({sss_val:+.1f}%)"
                    buy_ref = "Enterprise PEGY (EV/EBIT NTM) 0–1.20x + SSS >= 0% & Quality Gates"
                    prune_ref = "Enterprise PEGY (EV/EBIT NTM) > 1.40x OR SSS < 0% (Value Trap) OR Gross Margin Erosion"
                    in_buy = (val is not None) and (val <= 1.20) and quality_ok and (not sss_negative)
                    in_prune = (
                        (val is not None and val > 1.40)
                        or sss_negative
                        or (gm_delta is not None and gm_delta <= -2.5)
                    )
                elif sec == "CYCLICAL":
                    pe_sec_m = _opt_float(vm.get("pe_sector_median")) or _opt_float(vm.get("pe_sector_avg"))
                    ev_sec_m = _opt_float(vm.get("ev_ebitda_sector_median")) or _opt_float(vm.get("ev_ebitda_sector_avg"))
                    pe_curr = _opt_float(vm.get("pe_current"))
                    ev_curr = _opt_float(vm.get("ev_ebitda_current"))
                    dcf_10 = _opt_float(vm.get("dcf_fair_mos10_usd"))
                    px_curr = _opt_float(e.current_price)

                    pe_rel = (pe_curr / pe_sec_m) if (pe_curr is not None and pe_sec_m is not None and pe_sec_m > 0.0) else None
                    ev_eb_rel = (ev_curr / ev_sec_m) if (ev_curr is not None and ev_sec_m is not None and ev_sec_m > 0.0) else None
                    px_dcf = (px_curr / dcf_10) if (px_curr is not None and dcf_10 is not None and dcf_10 > 0.0) else None

                    ind_str = (
                        f"Inverse P/E vs Median: {_fmt_val(pe_rel, '.2f', 'x')} | "
                        f"EV/EB vs Med: {_fmt_val(ev_eb_rel, '.2f', 'x')} | "
                        f"Px/DCF: {_fmt_val(px_dcf, '.2f', 'x')}"
                    )
                    buy_ref = "Trough (Inverse): P/E & EV/EBITDA > 1.15x Sector Median + Px <= 0.85x DCF (+ Quality)"
                    prune_ref = "Peak (Inverse): P/E or EV/EBITDA < 0.80x Sector Median OR Px > 1.25x DCF"
                    in_buy = (
                        (pe_rel is not None and pe_rel > 1.15)
                        and (ev_eb_rel is not None and ev_eb_rel > 1.15)
                        and (px_dcf is not None and px_dcf <= 0.85)
                        and quality_ok
                    )
                    in_prune = (
                        (pe_rel is not None and pe_rel < 0.80)
                        or (ev_eb_rel is not None and ev_eb_rel < 0.80)
                        or (px_dcf is not None and px_dcf > 1.25)
                    )
                else:  # DEFENSIVE / OTHER
                    pe_sec_m = _opt_float(vm.get("pe_sector_median")) or _opt_float(vm.get("pe_sector_avg"))
                    pe_curr = _opt_float(vm.get("pe_current"))
                    dcf_10 = _opt_float(vm.get("dcf_fair_mos10_usd"))
                    px_curr = _opt_float(e.current_price)

                    pe_rel = (pe_curr / pe_sec_m) if (pe_curr is not None and pe_sec_m is not None and pe_sec_m > 0.0) else None
                    px_dcf = (px_curr / dcf_10) if (px_curr is not None and dcf_10 is not None and dcf_10 > 0.0) else None

                    ind_str = (
                        f"P/E vs Sector Median: {_fmt_val(pe_rel, '.2f', 'x')} | "
                        f"Px/DCF: {_fmt_val(px_dcf, '.2f', 'x')} | "
                        f"CFO/EB: {_fmt_val(cfo_eb, '.2f', 'x')}"
                    )
                    buy_ref = "P/E & EV/EBITDA <= 0.85x Sector Median + Price <= 0.85x DCF (+ Quality)"
                    prune_ref = "P/E & EV/EBITDA >= 1.20x Sector Median OR Price >= 1.20x DCF"
                    in_buy = (
                        (pe_rel is not None and pe_rel <= 0.85)
                        and (px_dcf is not None and px_dcf <= 0.85)
                        and quality_ok
                    )
                    in_prune = (
                        (pe_rel is not None and pe_rel >= 1.20)
                        or (px_dcf is not None and px_dcf >= 1.20)
                    )

                if in_buy:
                    status = "Within Framework Gold Buy Range"
                elif in_prune:
                    status = (
                        f"Above Theoretical Prune Ref (Weigh against Tax-Drag of "
                        f"-{tax_drag_hurdle_pct:.2f}% & ROIC {_fmt_val(roic_v, '.1f', '%')})"
                    )
                elif sec == "TECH_HIGH_GROWTH":
                    status = "Compounder Hold (Valuation guides inflows only — 0% PEGY pruning)"
                else:
                    status = "Neutral Band (Between Buy and Prune — Maintain Position)"
                shannon_ok = in_buy or (
                    not in_prune and g_impl is not None and g_fund is not None and g_impl <= g_fund
                )
            else:
                # ETFs (SPY, QQQ, SMH, ITA, QLD)
                ind_str = f"S&P 500 P/E: {_fmt_val(eq_market_pe, '.1f', 'x')} | VIX: {_fmt_val(vix_val, '.1f')}"
                buy_ref = "Structural DCA in Normal Regimes / VIX Spikes > 25"
                prune_ref = "Extreme allocation drift or Shiller CAPE > 40x (on 2x Leveraged QLD)"
                in_buy = True
                in_prune = False
                status = "Eligible for Structural Index Accumulation"
                shannon_ok = True

            b_252 = _opt_float(per_asset_beta.get(tk))
            if b_252 is None:
                size_flag = "N/A (252d Ex-Ante Beta Unavailable)"
                b_252_out: Optional[float] = None
            else:
                b_252_out = round(b_252, 2)
                size_flag = (
                    f"High-Beta Cap ({b_252:.2f}x Beta / {pos.target_weight_pct:.1f}% Wt)"
                    if (b_252 > 1.50 and pos.target_weight_pct > 10.0)
                    else f"Balanced Risk ({b_252:.2f}x 252d Beta)"
                )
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
                capital_gains_tax_rate_pct=tax_rate_pct,
                tax_drag_hurdle_rate_pct=tax_drag_hurdle_pct,
                shannon_inflow_eligible=shannon_ok,
                beta_252d_risk=b_252_out,
                sizing_risk_flag=size_flag,
            ))

        return RiskLeverageTimingBundle(
            performance_risk_metrics=performance_risk_metrics,
            vix_indicator=vix_indicator,
            adtv_liquidity_table=adtv_table,
            convex_ltv_panel=convex_ltv_panel,
            aave_v3_stress_test_table=aave_v3_stress_test_table,
            framework_rules_documentation=framework_rules_documentation,
            consultative_asset_timing_table=consultative_rows,
        )
