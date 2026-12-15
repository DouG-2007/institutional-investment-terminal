"""
INSTITUTIONAL TERMINAL — 360° MASTER REPORT HUB & ACTIVE INTERVENTION MODULES
Lean, Modular Python + CSS/HTML Architecture:
- Portfolio decision telemetry (macroeconomics, look-through, forensic accounting,
  8-method Forward NTM valuation, SEC 10-K/M&A/Calls/Porter dossiers, Crypto Whitepapers/Devs/Unlocks,
  DeFi State of the Union, 3Y Historical Backtest/VaR/Stress-Tests & Risk Governance) lives inside
  the 6-chapter Portfolio Master Report (.PDF) — zero charts/graphs.
- Global Opportunity Screener (Tab 3 + standalone Opportunity_Screener_Radar.pdf) is cleanly
  separated from the Portfolio Master Report and Tab 4 Single-Asset Deep Dive.
- Modular UI layer under ui/ (ui/styles.py, ui/components.py, ui/tabs/) keeps app.py clean while
  preserving deterministic Python business logic inside core/.
"""

from __future__ import annotations

from typing import Any, Dict, List

import streamlit as st

from core.ai_report_orchestrator import clear_ai_master_insights_cache
from core.backtest_engine import run_portfolio_backtest
from core.crypto_engine import CryptoEngine, CryptoFullProfile
from core.custody_sync_engine import auto_sync_configured_brokers, has_env_custody_credentials
from core.deep_dive_engine import DeepDiveEngine, DeepDiveResultBundle
from core.equity_engine import EquityEngine, EquityFullAnalysis
from core.filings_engine import FilingsEngine
from core.gemini_client import is_gemini_configured
from core.geopolitics_micro_engine import GeopoliticsMicroEngine
from core.live_quant_fetcher import (
    GLOBAL_CURRENCY_OPTIONS,
    fetch_live_adtv_map,
    fetch_live_currency_rate,
    fetch_live_sp500_pe,
    fetch_live_vix_and_fx,
)
from core.macro_engine import MacroDataBundle, MacroEngine
from core.portfolio_engine import PortfolioEngine, PortfolioOverviewBundle
from core.risk_timing_engine import RiskLeverageTimingBundle, RiskTimingEngine
from core.screener_engine import ScreenerEngine
from ui.styles import inject_clean_css
from ui.tabs.tab_analyst import render_tab_analyst
from ui.tabs.tab_deep_dive import render_tab_deep_dive
from ui.tabs.tab_master import render_tab_master
from ui.tabs.tab_portfolio import render_tab_portfolio
from ui.tabs.tab_screener import render_tab_screener
from ui.tabs.tab_simulators import render_tab_simulators

st.set_page_config(
    page_title="360° Master Report Hub & Active Intervention — Value Investing Framework",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_data(ttl=900, show_spinner=False)
def load_full_intelligence_bundle(
    capital_usd: float,
    db_sig: str,
    refresh_token: int,
    tax_rate_pct: float = 15.0,
    hurdle_mode: str = "hybrid",
    apply_conglomerate_discount: bool = False,
) -> Dict[str, Any]:
    _ = (db_sig, refresh_token)
    macro_bundle = MacroEngine().run_macro_aggregation()
    port_bundle = PortfolioEngine().build_overview_and_lookthrough(capital_usd=capital_usd)

    rf_rate = macro_bundle.yield_curve.get("us10y_pct", 4.42)
    eq_list = EquityEngine(
        risk_free_rate_pct=rf_rate,
        hurdle_mode=hurdle_mode,
        apply_conglomerate_discount=apply_conglomerate_discount,
    ).analyze_portfolio_equities()
    cr_dict = CryptoEngine().analyze_portfolio_cryptos()

    fil_eng = FilingsEngine()
    eq_filings = fil_eng.get_equity_dossiers()
    cr_filings = fil_eng.get_crypto_dossiers()

    geo_eng = GeopoliticsMicroEngine()
    geo_matrix = geo_eng.get_geopolitical_matrix(prefer_ai_cache=False)
    micro_events = geo_eng.get_micro_events(prefer_ai_cache=False)

    scr_eng = ScreenerEngine()
    stk_screener = scr_eng.run_stock_screener()
    cr_screener = scr_eng.run_crypto_screener()

    vix_fx = fetch_live_vix_and_fx()
    fed_funds_pct = float(macro_bundle.monetary_aggregates.get("fed_funds_rate_pct", 4.25))
    vix_curr = float(macro_bundle.monetary_aggregates.get("vix_current", vix_fx.get("vix_current", 18.4)))
    fx_usd_brl = float(macro_bundle.monetary_aggregates.get("usd_brl_fx", vix_fx.get("usd_brl", 5.85)))

    backtest_res = run_portfolio_backtest(
        positions=port_bundle.positions,
        capital_usd=capital_usd,
        risk_free_rate_pct=fed_funds_pct,
    )
    live_adtv = fetch_live_adtv_map(
        [p.ticker for p in port_bundle.positions],
        {p.ticker: p.current_price_usd for p in port_bundle.positions},
    )
    sp500_live_pe, _ = fetch_live_sp500_pe()

    rt_bundle = RiskTimingEngine().build_risk_and_consultative_timing(
        portfolio=port_bundle,
        equities=eq_list,
        cryptos=cr_dict,
        fed_funds_rate_pct=fed_funds_pct,
        shiller_cape=sp500_live_pe,
        vix_current=vix_curr,
        capital_gains_tax_rate_pct=tax_rate_pct,
        backtest_metrics=backtest_res,
        live_adtv_map_m=live_adtv,
    )

    return {
        "macro": macro_bundle,
        "portfolio": port_bundle,
        "equities": eq_list,
        "cryptos": cr_dict,
        "eq_filings": eq_filings,
        "cr_filings": cr_filings,
        "geo_matrix": geo_matrix,
        "micro_events": micro_events,
        "stock_screener": stk_screener,
        "crypto_screener": cr_screener,
        "risk_timing": rt_bundle,
        "backtest": backtest_res,
        "fx_usd_brl": fx_usd_brl,
        "vix_current": vix_curr,
        "fed_funds_rate_pct": fed_funds_pct,
        "sp500_live_pe": sp500_live_pe,
    }


@st.cache_data(ttl=900, show_spinner=False)
def load_single_asset_deep_dive(
    ticker: str,
    us10y_pct: float,
    capital_usd: float,
    db_sig: str,
    refresh_token: int,
) -> DeepDiveResultBundle:
    """Caches on-demand single-asset deep dive analysis across reruns and tab switches."""
    _ = (db_sig, refresh_token)
    port_bundle = PortfolioEngine().build_overview_and_lookthrough(capital_usd=capital_usd)
    return DeepDiveEngine(risk_free_rate_pct=float(us10y_pct)).analyze_single_ticker(
        user_ticker=ticker,
        portfolio=port_bundle,
    )


def _init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "refresh_token": 0,
        "deep_dive_ticker": "NVDA",
        "ai_chat_history": [],
        "ai_conversation_id": None,
        "ai_pending_prompt": None,
        "ai_pdf_cache": {},
        "det_pdf_cache": {},
        "dd_pdf_cache": {},
        "sidebar_tax_rate_input": 15.0,
        "sidebar_capital_usd": 100_000.0,
        "sidebar_hurdle_mode": "hybrid",
        "sidebar_cong_discount": False,
        "tab4_inflow_usd": 10_000.0,
        "tab4_sim_ltv_pct": 20,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def main() -> None:
    inject_clean_css()
    _init_session_state()

    port_eng_live = PortfolioEngine()
    if has_env_custody_credentials() and not st.session_state.get("custody_auto_synced_boot", False):
        force_cust = bool(st.session_state.pop("custody_force_refresh", False))
        with st.spinner("Auto-syncing read-only custody positions (IBKR / Binance)..."):
            auto_sync_res = auto_sync_configured_brokers(port_eng_live, force_refresh=force_cust)
        st.session_state["custody_auto_synced_boot"] = True
        st.session_state["custody_auto_sync_result"] = auto_sync_res
        if auto_sync_res and auto_sync_res.ok:
            st.cache_data.clear()

    db_assets_live = port_eng_live.get_all_assets()
    db_sig = "|".join(
        f"{a['ticker']}:{a['target_weight_pct']:.2f}:{a['avg_buy_price']:.2f}:{int(a['ltv_turbo_eligible'])}"
        for a in db_assets_live
    )
    gemini_ready = is_gemini_configured()

    with st.sidebar:
        st.markdown("### 🏛️ Master Report Controls")
        capital_usd = st.number_input(
            "Base Calculation Capital (USD)",
            min_value=10_000.0,
            max_value=100_000_000.0,
            step=10_000.0,
            format="%.0f",
            key="sidebar_capital_usd",
        )
        jurisdiction_preset = st.selectbox(
            "Tax Jurisdiction Preset",
            [
                "Global / Custom Rate (%)",
                "Tax-Free Jurisdiction (0% — UAE / SG / CH)",
                "US Long-Term Cap Gains (15%)",
                "US Short-Term Cap Gains (30%)",
                "EU / UK Standard (~25%)",
                "Brazil DARF / Offshore (15%)",
            ],
            index=0,
            key="sidebar_fiscal_preset",
            help="Quick-fills Capital Gains Tax Rate (%) for Tax-Drag Hurdle calculations; you can edit the rate freely for any country.",
        )
        preset_rates = {
            "Tax-Free Jurisdiction (0% — UAE / SG / CH)": 0.0,
            "US Long-Term Cap Gains (15%)": 15.0,
            "US Short-Term Cap Gains (30%)": 30.0,
            "EU / UK Standard (~25%)": 25.0,
            "Brazil DARF / Offshore (15%)": 15.0,
        }
        if st.session_state.get("_last_fiscal_preset") != jurisdiction_preset:
            st.session_state["_last_fiscal_preset"] = jurisdiction_preset
            if jurisdiction_preset in preset_rates:
                st.session_state["sidebar_tax_rate_input"] = preset_rates[jurisdiction_preset]

        tax_rate_pct = st.number_input(
            "Capital Gains Tax Rate (%) — Tax-Drag",
            min_value=0.0,
            max_value=45.0,
            step=0.5,
            format="%.1f",
            disabled=False,
            key="sidebar_tax_rate_input",
            help="Used deterministically to compute Tax-Drag Hurdle Rate (0.0% when at unrealized loss).",
        )
        display_ccy = st.selectbox(
            "UI Display Currency",
            list(GLOBAL_CURRENCY_OPTIONS.keys()),
            index=0,
            key="sidebar_display_ccy",
            help="Live FX rate fetched dynamically via Yahoo Finance (USD<CCY>=X).",
        )
        with st.expander("⚙️ V2 Valuation Policy (Hurdle & SOTP)", expanded=False):
            hurdle_mode = st.selectbox(
                "Autonomous Hurdle Mode (No Beta)",
                ["hybrid", "pure_spread"],
                format_func=lambda m: (
                    "Hybrid Floor max(9.5%, rf+5%)"
                    if m == "hybrid"
                    else "Pure Spread (rf+5% if rf < 2.5%)"
                ),
                key="sidebar_hurdle_mode",
            )
            apply_cong_discount = st.checkbox(
                "Apply SOTP 12% Conglomerate Discount (>=3 segments)",
                key="sidebar_cong_discount",
            )
        also_refresh_ai = (
            st.checkbox(
                "Also Regenerate AI Insights & Filings Cache",
                value=False,
                key="sidebar_refresh_ai_chk",
                help="Clears cached Gemini qualitative synthesis & SEC/Crypto filing extracts in addition to live quotes.",
            )
            if gemini_ready
            else False
        )
        if st.button("🔄 Refresh All Data & Live Quotes", width="stretch", type="primary", key="btn_unified_refresh"):
            st.cache_data.clear()
            st.session_state["ai_pdf_cache"] = {}
            st.session_state["det_pdf_cache"] = {}
            st.session_state["dd_pdf_cache"] = {}
            st.session_state["custody_auto_synced_boot"] = False
            st.session_state["custody_force_refresh"] = True
            st.session_state["refresh_token"] += 1
            if also_refresh_ai:
                clear_ai_master_insights_cache()
                st.session_state["force_refresh_all_ai"] = True
            st.rerun()

    with st.spinner("Loading 360° Quantitative & Forensic Engine Bundle..."):
        bundle = load_full_intelligence_bundle(
            capital_usd=capital_usd,
            db_sig=db_sig,
            refresh_token=st.session_state["refresh_token"],
            tax_rate_pct=tax_rate_pct,
            hurdle_mode=hurdle_mode,
            apply_conglomerate_discount=apply_cong_discount,
        )

    macro: MacroDataBundle = bundle["macro"]
    portfolio: PortfolioOverviewBundle = bundle["portfolio"]
    equities: List[EquityFullAnalysis] = bundle["equities"]
    cryptos: Dict[str, CryptoFullProfile] = bundle["cryptos"]
    risk_timing: RiskLeverageTimingBundle = bundle["risk_timing"]
    backtest_res: Dict[str, Any] = bundle.get("backtest") or {}
    fx_usd_brl: float = float(bundle.get("fx_usd_brl") or 5.85)
    ccy_code = display_ccy.split()[0].upper()
    ccy_mult = (
        1.0
        if ccy_code == "USD"
        else (fx_usd_brl if ccy_code == "BRL" else fetch_live_currency_rate(ccy_code))
    )
    lev_summary = port_eng_live.compute_real_leverage_summary(
        capital_usd=capital_usd,
        positions=portfolio.positions,
    )

    with st.sidebar:
        sidebar_dl_placeholder = st.empty()
        fx_strip = f"USD/{ccy_code} `{ccy_mult:.2f}`" if ccy_code != "USD" else f"USD/BRL `{fx_usd_brl:.2f}`"
        st.markdown(
            f"**Live Macro Telemetry:** VIX `{bundle.get('vix_current', 18.4):.2f}` | "
            f"US10Y `{macro.yield_curve.get('us10y_pct', 4.42):.2f}%` | "
            f"HY Spread `{macro.monetary_aggregates.get('hy_credit_spread_pct', 3.45):.2f}%` | "
            f"Fed `{bundle.get('fed_funds_rate_pct', 4.25):.2f}%` | "
            f"{fx_strip}"
        )
        st.caption(
            f"Last synchronization: **{macro.timestamp}** | "
            f"**{len(portfolio.positions)} Holdings** in SQLite Portfolio."
        )
        auto_res_sb = st.session_state.get("custody_auto_sync_result") or st.session_state.get("custody_sync_preview")
        if auto_res_sb is not None:
            if getattr(auto_res_sb, "ok", False):
                synced_tot = float(getattr(auto_res_sb, "total_nav_usd", 0.0) or 0.0) + float(getattr(auto_res_sb, "stablecoin_cash_usd", 0.0) or 0.0)
                st.caption(
                    f"🔗 Auto-Synced Custody ({auto_res_sb.source_summary}): "
                    f"NAV USD {auto_res_sb.total_nav_usd:,.0f} | Cash USD {auto_res_sb.stablecoin_cash_usd:,.0f} "
                    f"(zeroed assets kept)."
                )
                if synced_tot >= 10_000.0 and abs(synced_tot - capital_usd) > 1.0:
                    if st.button(f"💰 Apply Synced NAV (USD {synced_tot:,.0f}) to Capital", width="stretch", key="btn_apply_synced_nav_sb"):
                        st.session_state["sidebar_capital_usd"] = round(synced_tot, 2)
                        st.rerun()
            elif getattr(auto_res_sb, "error_message", ""):
                st.caption(f"⚠️ Custody Auto-Sync Notice: {auto_res_sb.error_message}")

    vix_banner = float(bundle.get("vix_current", 18.4))
    st.markdown(
        (
            '<div class="inst-banner">'
            "<h1>🏛️ 360° MASTER REPORT HUB &amp; ACTIVE INTERVENTION MODULES</h1>"
            '<div class="inst-banner-meta">'
            f"{len(portfolio.positions)} ASSETS &nbsp;·&nbsp; VIX {vix_banner:.2f} &nbsp;·&nbsp; LTV {lev_summary['real_global_ltv_pct']:.1f}%"
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )

    tabs = st.tabs([
        "📄 1. Master Consolidated Report (.PDF)",
        "⚙️ 2. Portfolio Manager (SQLite CRUD)",
        "🔭 3. Global Opportunity Screener",
        "🔎 4. Single-Asset Deep Dive",
        "🎛️ 5. Simulators (Inflow & LTV) & Notifier (ON/OFF)",
        "🤖 6. AI Portfolio Analyst",
    ])

    with tabs[0]:
        render_tab_master(
            bundle=bundle,
            macro=macro,
            portfolio=portfolio,
            equities=equities,
            cryptos=cryptos,
            risk_timing=risk_timing,
            backtest_res=backtest_res,
            lev_summary=lev_summary,
            capital_usd=capital_usd,
            tax_rate_pct=tax_rate_pct,
            ccy_code=ccy_code,
            ccy_mult=ccy_mult,
            db_sig=db_sig,
            gemini_ready=gemini_ready,
            sidebar_dl_placeholder=sidebar_dl_placeholder,
            clear_bundle_cache_fn=load_full_intelligence_bundle.clear,
        )

    with tabs[1]:
        render_tab_portfolio(
            port_eng_live=port_eng_live,
            portfolio=portfolio,
            db_assets_live=db_assets_live,
        )

    with tabs[2]:
        render_tab_screener(
            macro=macro,
            portfolio=portfolio,
            default_stock_rows=bundle["stock_screener"],
            default_crypto_rows=bundle["crypto_screener"],
            gemini_ready=gemini_ready,
        )

    with tabs[3]:
        render_tab_deep_dive(
            macro=macro,
            portfolio=portfolio,
            capital_usd=capital_usd,
            db_sig=db_sig,
            gemini_ready=gemini_ready,
            load_deep_dive_fn=load_single_asset_deep_dive,
        )

    with tabs[4]:
        render_tab_simulators(
            bundle=bundle,
            macro=macro,
            portfolio=portfolio,
            equities=equities,
            cryptos=cryptos,
            risk_timing=risk_timing,
            lev_summary=lev_summary,
            port_eng_live=port_eng_live,
            capital_usd=capital_usd,
            gemini_ready=gemini_ready,
        )

    with tabs[5]:
        render_tab_analyst(capital_usd=capital_usd)


if __name__ == "__main__":
    main()
