"""Tab 1: 360° Executive Cockpit & Master Consolidated PDF Emission."""

from __future__ import annotations

import datetime
from typing import Any, Callable, Dict, List, Optional

import pandas as pd
import streamlit as st

from core.ai_report_orchestrator import AIReportOrchestrator
from core.backtest_engine import run_portfolio_backtest
from core.crypto_engine import CryptoFullProfile
from core.equity_engine import EquityFullAnalysis
from core.macro_engine import MacroDataBundle
from core.pdf_exporter import InstitutionalPDFExporter
from core.portfolio_engine import PortfolioOverviewBundle
from core.risk_timing_engine import RiskLeverageTimingBundle
from ui.components import (
    first_finite,
    fmt_num,
    fmt_pct,
    fmt_usd,
    render_allocation_split_bar,
    render_clean_table,
    render_executive_traffic_light,
    render_kpi_card,
    render_section_header,
)


def render_tab_master(
    *,
    bundle: Dict[str, Any],
    macro: MacroDataBundle,
    portfolio: PortfolioOverviewBundle,
    equities: List[EquityFullAnalysis],
    cryptos: Dict[str, CryptoFullProfile],
    risk_timing: RiskLeverageTimingBundle,
    backtest_res: Dict[str, Any],
    lev_summary: Dict[str, Any],
    capital_usd: float,
    tax_rate_pct: float,
    ccy_code: str,
    ccy_mult: Optional[float],
    db_sig: str,
    gemini_ready: bool,
    sidebar_dl_placeholder: Any,
    clear_bundle_cache_fn: Callable[[], None],
) -> None:
    """Renders Tab 1: Executive Health Summary, Portfolio Cockpit, and Master 360° PDF Compiler."""
    render_executive_traffic_light(bundle.get("traffic_light"))
    perf_m = risk_timing.performance_risk_metrics or {}
    solv_m = getattr(risk_timing, "solvency_leverage_panel", None) or {}
    vix_now = first_finite(bundle.get("vix_current"))
    us10y_now = first_finite(macro.yield_curve.get("us10y_pct"))
    fed_now = first_finite(bundle.get("fed_funds_rate_pct"))
    hy_now = first_finite(macro.monetary_aggregates.get("hy_credit_spread_pct"))
    twr_now = first_finite(backtest_res.get("net_twr_cagr_pct"), backtest_res.get("portfolio_cagr_pct"), perf_m.get("net_twr_cagr_pct"))
    maxdd_now = first_finite(backtest_res.get("max_drawdown_pct"), perf_m.get("max_drawdown_pct"))
    perm_loss_now = first_finite(backtest_res.get("realized_permanent_loss_pct"), perf_m.get("realized_permanent_loss_pct"))
    exp_now = first_finite(backtest_res.get("mathematical_expectancy_pct"), perf_m.get("mathematical_expectancy_pct"))
    oe_y_now = first_finite(perf_m.get("lookthrough_owner_earnings_yield_pct"))
    b1_pct = first_finite(solv_m.get("bolsa_1_tbill_weight_pct"))
    ibkr_debt = first_finite(lev_summary.get("ibkr_silo_debt_usd"))
    aave_debt = first_finite(lev_summary.get("aave_btc_silo_debt_usd"))

    ck1, ck2, ck3, ck4 = st.columns(4)
    with ck1:
        nav_disp = (
            f"{ccy_code} {fmt_num(capital_usd * ccy_mult, 0)}"
            if ccy_mult is not None
            else f"USD {fmt_num(capital_usd, 0)} ({ccy_code} FX N/A)"
        )
        render_kpi_card(
            "Portfolio NAV & Allocation",
            nav_disp,
            f"{fmt_pct(portfolio.total_crypto_pct, 0)} Crypto | {fmt_pct(portfolio.total_hard_assets_pct, 0)} Hard-Assets ({len(portfolio.positions)} Holdings)",
            tone="blue",
        )
    with ck2:
        b1_ok = bool(solv_m.get("bolsa_1_compliant", False))
        ltv_tone = "emerald" if b1_ok else "amber"
        render_kpi_card(
            "Silo Leverage & Cash Reserve",
            f"T-Bills: {fmt_pct(b1_pct, 1)} NAV",
            f"IBKR {fmt_usd(ibkr_debt, 0, prefix='$')} | Aave BTC {fmt_usd(aave_debt, 0, prefix='$')} (LT 85% / HF≥4.25)",
            tone=ltv_tone,
        )
    with ck3:
        macro_tone = "amber" if (vix_now is not None and vix_now >= 30.0) else "emerald"
        render_kpi_card(
            "Macro & Panic Thermometer",
            f"VIX {fmt_num(vix_now, 2)} | 10Y {fmt_pct(us10y_now, 2)}",
            f"Fed {fmt_pct(fed_now, 2)} | HY OAS {fmt_pct(hy_now, 2)} | P&L {fmt_pct(portfolio.total_portfolio_pnl_pct, 1, signed=True)}",
            tone=macro_tone,
        )
    with ck4:
        render_kpi_card(
            "Permanent-Loss & Intrinsic Perf.",
            f"TWR {fmt_pct(twr_now, 1)} | OE {fmt_pct(oe_y_now, 2)}",
            f"Expectancy {fmt_pct(exp_now, 1, signed=True)} | PermLoss {fmt_pct(perm_loss_now, 1)} | SurvDD {fmt_pct(maxdd_now, 1)}",
            tone="purple",
        )

    diag_notes: List[str] = []
    unavail_macro = getattr(macro, "unavailable_metrics", None) or []
    if unavail_macro:
        diag_notes.append(f"Macro feeds unavailable (`N/A`): {', '.join(str(x) for x in unavail_macro[:8])}")
    if backtest_res.get("data_source") == "UNAVAILABLE" or backtest_res.get("error"):
        diag_notes.append(f"3Y Backtest unavailable (`N/A`): {backtest_res.get('error') or 'Historical prices unavailable'}")
    if any(x is None for x in (vix_now, us10y_now, fed_now, hy_now)):
        missing_lbls = [
            lbl
            for lbl, val in (("VIX", vix_now), ("US 10Y", us10y_now), ("Fed Funds", fed_now), ("HY Spread", hy_now))
            if val is None
        ]
        diag_notes.append(f"Live macro scalar(s) unavailable (`N/A`): {', '.join(missing_lbls)}")
    if diag_notes:
        st.info("ℹ️ **Telemetry Diagnostics:** " + " | ".join(diag_notes))

    is_100 = getattr(portfolio, "is_weight_valid_100", getattr(portfolio, "weight_sum_is_valid_100", True))
    render_allocation_split_bar(
        hard_pct=portfolio.total_hard_assets_pct,
        crypto_pct=portfolio.total_crypto_pct,
        target_sum_pct=portfolio.target_weight_sum_pct,
        is_valid_100=is_100,
        gross_exposure_pct=portfolio.effective_gross_exposure_pct,
    )

    include_ai_master = st.toggle(
        "✨ AI-Powered Master Report (All Insights, Matrices, Events & Portfolio Dossiers)",
        value=gemini_ready,
        disabled=not gemini_ready,
        key="toggle_include_ai_pdf",
        help=(
            "Automatically hydrates SEC EDGAR & Crypto protocol dossiers for your entire active portfolio "
            "(7d cache) and synthesizes ALL qualitative insights, geopolitical/macro matrices, moats, "
            "calls Q&A, M&A, and live micro events via Gemini (24h cache), while keeping 100% of "
            "financial calculations deterministic in Python."
            if gemini_ready
            else "Configure GEMINI_API_KEY in .env to enable automatic full-portfolio AI insights and dossiers."
        ),
    )
    if not gemini_ready:
        st.caption("ℹ️ `GEMINI_API_KEY` not detected in `.env` — Master PDF runs in 100% deterministic mode.")

    force_refresh_all_ai = bool(st.session_state.get("force_refresh_all_ai", False))
    force_refresh_insights = force_refresh_all_ai
    force_refresh_filings = force_refresh_all_ai
    is_economic_mode = False
    if include_ai_master and gemini_ready:
        ai_profile = st.radio(
            "AI Execution Profile",
            [
                "Economic / Fast Batch (Use Cached/Static Filings + AI Matrices — Saves Free-Tier Quota)",
                "Full Deep Hydration (Auto-Fetch Fresh Filings Across Portfolio + AI Matrices)",
            ],
            index=0,
            horizontal=True,
            key="ai_exec_profile_radio",
        )
        is_economic_mode = ai_profile.startswith("Economic")

    master_scope = st.radio(
        "Report Scope (Portfolio Decision Mode)",
        [
            "🏛️ Full Portfolio Master 360° (All Holdings)",
            "🎯 Single Portfolio Asset Master 360° (Position Decision Mode)",
        ],
        index=0,
        horizontal=True,
        key="master_report_scope_radio",
        help="Full Portfolio compiles all holdings; Single Portfolio Asset scopes the exact same 6-chapter Portfolio Master 360° report to one existing holding (for new candidates & market discovery, use Tab 3 Global Opportunity Screener).",
    )
    focus_ticker: Optional[str] = None
    if master_scope.startswith("🎯") and portfolio.positions:
        focus_ticker = st.selectbox(
            "Select Portfolio Holding for Single-Asset Master 360°",
            options=[p.ticker for p in portfolio.positions],
            index=0,
            key="master_focus_ticker_select",
        )

    active_master_pdf_bytes: Optional[bytes] = None
    ai_bundle: Optional[Dict[str, Any]] = None
    ai_exec_summary: Optional[Dict[str, Any]] = None
    scope_tag = focus_ticker or "ALL"
    ai_cache_key = f"{scope_tag}|{db_sig}|{st.session_state['refresh_token']}|{capital_usd:.0f}|{tax_rate_pct:.1f}|{int(is_economic_mode)}"
    det_cache_key = f"{scope_tag}|{db_sig}|{st.session_state['refresh_token']}|{capital_usd:.0f}|{tax_rate_pct:.1f}"
    pdf_file_name = f"Master_360_{focus_ticker}.pdf" if focus_ticker else "Master_Institutional_Report_360.pdf"
    scope_btn_label = f"360° SINGLE-ASSET MASTER ({focus_ticker})" if focus_ticker else "360° MASTER REPORT (.PDF — ALL 6 PORTFOLIO CHAPTERS)"

    if include_ai_master and gemini_ready and not force_refresh_all_ai:
        cached_entry = st.session_state["ai_pdf_cache"].get(ai_cache_key)
        if isinstance(cached_entry, dict) and cached_entry.get("pdf_bytes"):
            ai_bundle = cached_entry.get("ai_bundle")
            ai_exec_summary = cached_entry.get("summary")
            active_master_pdf_bytes = cached_entry.get("pdf_bytes")
    elif not (include_ai_master and gemini_ready):
        cached_det = st.session_state["det_pdf_cache"].get(det_cache_key)
        if cached_det:
            active_master_pdf_bytes = cached_det

    compile_clicked = False
    if active_master_pdf_bytes is not None:
        st.download_button(
            label=f"📥 DOWNLOAD {scope_btn_label}",
            data=active_master_pdf_bytes,
            file_name=pdf_file_name,
            mime="application/pdf",
            width="stretch",
            type="primary",
            key="btn_main_master_pdf",
        )
    else:
        compile_clicked = st.button(
            f"⚡ Generate & Compile {scope_btn_label}",
            width="stretch",
            type="primary",
            key="btn_main_compile_pdf",
            help="On-demand compilation keeps dashboard startup instant and avoids unnecessary AI API calls.",
        )

    with sidebar_dl_placeholder.container():
        if active_master_pdf_bytes is not None:
            st.download_button(
                label=f"📥 DOWNLOAD {focus_ticker + ' ' if focus_ticker else ''}MASTER (.PDF)",
                data=active_master_pdf_bytes,
                file_name=pdf_file_name,
                mime="application/pdf",
                width="stretch",
                type="primary",
                key="btn_sidebar_master_pdf",
            )
        else:
            if st.button("⚡ Compile Master Report (.PDF)", width="stretch", type="primary", key="btn_sidebar_compile_pdf"):
                st.session_state["trigger_compile_master"] = True
                st.rerun()

    should_compile_now = bool(
        compile_clicked
        or st.session_state.pop("trigger_compile_master", False)
        or force_refresh_insights
        or force_refresh_filings
    )

    if should_compile_now:
        st.session_state.pop("force_refresh_all_ai", None)
        compiled_bytes: Optional[bytes] = None
        report_backtest = backtest_res
        if focus_ticker:
            focus_pos = next((p for p in portfolio.positions if p.ticker == focus_ticker), None)
            if focus_pos is not None:
                report_backtest = run_portfolio_backtest(
                    [focus_pos],
                    capital_usd,
                    first_finite(macro.yield_curve.get("us10y_pct")),
                )

        if include_ai_master and gemini_ready:
            with st.status("Running Full-Portfolio AI Intelligence & Compiling 360° Master PDF...", expanded=True) as status_box:
                prog_bar = st.progress(0.0)
                prog_label = st.empty()

                def _on_ai_progress(msg: str, frac: float) -> None:
                    prog_bar.progress(max(0.0, min(1.0, float(frac))))
                    prog_label.caption(msg)

                ai_equities = (
                    [e for e in equities if e.ticker.upper() == focus_ticker]
                    if focus_ticker
                    else equities
                )
                ai_cryptos = (
                    {k: v for k, v in cryptos.items() if k.upper() == focus_ticker}
                    if focus_ticker
                    else cryptos
                )
                ai_bundle = AIReportOrchestrator().build_complete_ai_master_bundle(
                    macro=macro,
                    portfolio=portfolio,
                    equities=ai_equities,
                    cryptos=ai_cryptos,
                    risk_timing=risk_timing,
                    portfolio_sig=f"{scope_tag}|{db_sig}",
                    force_refresh_insights=force_refresh_insights,
                    force_refresh_filings=force_refresh_filings,
                    skip_filing_hydration=(is_economic_mode and not force_refresh_filings),
                    progress_cb=_on_ai_progress,
                    focus_ticker=focus_ticker,
                )
                if ai_bundle and ai_bundle.get("enabled"):
                    prog_label.caption("Compiling 7-Section Vector PDF with AI Insights & Portfolio Dossiers...")
                    ai_exec_summary = ai_bundle.get("executive_summary")
                    compiled_bytes = InstitutionalPDFExporter().generate_pdf_bytes(
                        macro=macro,
                        portfolio=portfolio,
                        equities=equities,
                        cryptos=cryptos,
                        eq_filings=ai_bundle.get("eq_filings") or bundle["eq_filings"],
                        cr_filings=ai_bundle.get("cr_filings") or bundle["cr_filings"],
                        geo_matrix=ai_bundle.get("geo_matrix") or bundle["geo_matrix"],
                        micro_events=ai_bundle.get("micro_events") or bundle["micro_events"],
                        stock_screener=bundle["stock_screener"],
                        crypto_screener=bundle["crypto_screener"],
                        risk_timing=risk_timing,
                        ai_executive_summary=ai_exec_summary,
                        ai_report_bundle=ai_bundle,
                        backtest=report_backtest,
                        focus_ticker=focus_ticker,
                    )
                    st.session_state["ai_pdf_cache"][ai_cache_key] = {
                        "ai_bundle": ai_bundle,
                        "summary": ai_exec_summary,
                        "pdf_bytes": compiled_bytes,
                    }
                    fh_info = ai_bundle.get("filings_hydration") or {}
                    if fh_info.get("hydrated_equities") or fh_info.get("hydrated_cryptos"):
                        clear_bundle_cache_fn()
                    status_box.update(
                        label="✅ AI-Powered 360° Master Report Ready (All Qualitative Sections & Portfolio Dossiers Hydrated)",
                        state="complete",
                        expanded=False,
                    )
                else:
                    status_box.update(
                        label="⚠️ Gemini API unreachable — compiling deterministic Master PDF fallback.",
                        state="error",
                        expanded=False,
                    )

        if compiled_bytes is None:
            with st.spinner("Compiling 360° Deterministic Master Report (.PDF)..."):
                compiled_bytes = InstitutionalPDFExporter().generate_pdf_bytes(
                    macro=macro,
                    portfolio=portfolio,
                    equities=equities,
                    cryptos=cryptos,
                    eq_filings=bundle["eq_filings"],
                    cr_filings=bundle["cr_filings"],
                    geo_matrix=bundle["geo_matrix"],
                    micro_events=bundle["micro_events"],
                    stock_screener=bundle["stock_screener"],
                    crypto_screener=bundle["crypto_screener"],
                    risk_timing=risk_timing,
                    backtest=report_backtest,
                    focus_ticker=focus_ticker,
                )
                st.session_state["det_pdf_cache"][det_cache_key] = compiled_bytes
        st.rerun()

    if ai_bundle and ai_bundle.get("enabled"):
        with st.expander("🧠 AI Insights Coverage & Executive Thesis Preview", expanded=False):
            sec_status = ai_bundle.get("section_status") or {}
            fh_info = ai_bundle.get("filings_hydration") or {}
            gen_ts = ai_bundle.get("generated_at")
            gen_str = (
                datetime.datetime.fromtimestamp(float(gen_ts)).strftime("%Y-%m-%d %H:%M:%S")
                if gen_ts
                else "N/A"
            )
            cov_rows = [{"Pipeline / Section": k, "Mode": v} for k, v in sec_status.items()]
            cov_rows.append({
                "Pipeline / Section": "portfolio_sec_filings_hydrated",
                "Mode": f"{fh_info.get('total_ai_equities', len(ai_bundle.get('eq_filings') or []))}/{len(equities)} AI Dossiers",
            })
            cov_rows.append({
                "Pipeline / Section": "portfolio_crypto_dossiers_hydrated",
                "Mode": f"{fh_info.get('total_ai_cryptos', len(ai_bundle.get('cr_filings') or []))}/{len(cryptos)} AI Dossiers",
            })
            render_clean_table(pd.DataFrame(cov_rows), badge_cols=["Mode"])
            st.caption(
                f"Models used: `{', '.join(ai_bundle.get('models_used') or []) or 'gemini-4-hydrogen'}` | "
                f"Generated: `{gen_str}` | Cache Hit: `{bool(ai_bundle.get('from_cache'))}`"
            )
            try:
                from core.ai_finops import get_finops_summary

                fin = get_finops_summary(hours=24)
                cap_s = f"${fin['daily_budget_usd']:.2f} daily cap" if fin["daily_budget_usd"] > 0 else "no cap"
                st.caption(
                    f"FinOps (24h): Calls: `{fin['calls_total']}` | "
                    f"Cache Hit: `{fin['cache_hit_rate_pct']:.1f}%` | "
                    f"Tokens: `{fin['total_input_tokens']:,}/{fin['total_output_tokens']:,}` | "
                    f"Est. Cost: `${fin['total_cost_usd']:.4f}` (today `${fin['spent_today_usd']:.4f}` / {cap_s})"
                )
            except Exception:
                pass
            if ai_exec_summary:
                st.markdown(f"**Macro Regime Thesis:** {ai_exec_summary.get('macro_regime_thesis', '')}")
                st.markdown(f"**Cross-Asset Risk & LTV Synthesis:** {ai_exec_summary.get('cross_asset_risk_synthesis', '')}")
                for item in ai_exec_summary.get("key_actionable_priorities", []):
                    st.markdown(f"- {item}")

    with st.expander("📊 Executive Live Snapshot: Top Allocation Drift & Consultative Signals", expanded=False):
        timing_sorted = sorted(
            risk_timing.consultative_asset_timing_table,
            key=lambda r: abs(first_finite(r.weight_drift_pp) or 0.0),
            reverse=True,
        )[:10]
        if timing_sorted:
            df_cockpit = pd.DataFrame([
                {
                    "Ticker": r.asset_ticker,
                    "Category": r.framework_category,
                    "Current / Target": f"{fmt_pct(r.current_weight_pct, 1)} / {fmt_pct(r.target_weight_pct, 1)}",
                    "Drift (pp)": f"{fmt_num(r.weight_drift_pp, 2, signed=True)}pp" if first_finite(r.weight_drift_pp) is not None else "N/A",
                    "Primary Metric": r.primary_indicator_current,
                    "Sizing Tier": getattr(r, "v4_tier_band", "Tier 2"),
                    "Signal": r.consultative_status_vs_reference,
                }
                for r in timing_sorted
            ])
            render_clean_table(df_cockpit, badge_cols=["Signal"])
            inflow_elig_cnt = sum(1 for r in risk_timing.consultative_asset_timing_table if r.shannon_inflow_eligible)
            st.caption(
                f"Showing top {len(timing_sorted)} positions sorted by absolute allocation drift | "
                f"**{inflow_elig_cnt}/{len(risk_timing.consultative_asset_timing_table)}** holdings currently eligible for Shannon cash inflows."
            )

    render_section_header(
        "Structure of the Consolidated Portfolio Report (.PDF)",
        "Six editorial research chapters covering macroeconomics, look-through exposure, forensic accounting, valuation, on-chain intelligence, solvency governance, and full diagnostic appendix (Opportunity Screener is separate in Tab 3)",
    )

    df_sections = pd.DataFrame([
        {
            "PDF Section": "Section 1",
            "Chapter Title in Master Report": "Global Macroeconomics, Liquidity, Credit & Geopolitics",
            "Analytical Content & Decision Matrices": "Real GDP & PDFP, CPI & Core PCE, Primary Deficit & Public Debt, Sahm's Rule paired with Payrolls & ICSA, SOS (IURSA), Yield Curve (10Y-3M / 10Y-2Y / ACM Term Premium), Net Liquidity, DXY vs DTWEX, Damodaran Implied ERP, Shiller CAPE & ECY, MOVE/NFCI/SLOOS, Geopolitical Exposure & Tech Disruptions.",
        },
        {
            "PDF Section": "Section 2",
            "Chapter Title in Master Report": "Portfolio Look-Through, Forensic Accounting & Valuation",
            "Analytical Content & Decision Matrices": "Portfolio Weights & ETF Look-Through Overlap, Altman Z'', Beneish M, Piotroski F, Novy-Marx GP/A, Sloan_Op & RSST, Anti-SBC FCF, R&D/Lease adjustments, MM63 WACC, 5 Terminal Value Guardrails, Dual Sensitivity Matrices, Consistent PEGY, and 8-Class Sector Lenses.",
        },
        {
            "PDF Section": "Section 3",
            "Chapter Title in Master Report": "Crypto On-Chain Intelligence & DeFi Economics",
            "Analytical Content & Decision Matrices": "MVRV 4Y Rolling Z-Score, 200W SMA Multiple, STH Cost Basis & aSOPR, Spot ETF Net Flows, Adjusted TVL, FDV/Fees & Holder Revenue, Unlocks vs ±2% Spot Depth, Multi-Venue OI-Weighted Funding APR (Binance + Bybit + Hyperliquid), DeFiSafety & L2Beat Stage.",
        },
        {
            "PDF Section": "Section 4",
            "Chapter Title in Master Report": "Corporate Forensic & Regulatory Dossiers (SEC 10-K/10-Q/20-F)",
            "Analytical Content & Decision Matrices": "Editorial research memos per holding: Audit & SOX 404(b), MD&A Growth Breakdown, Item 1A Risks, Footnotes (SBC, ASC 606, Debt), Competitive Moat & Porter's 5 Forces, M&A/Goodwill, Earnings Call Q&A, Insider Form 4 & Consensus.",
        },
        {
            "PDF Section": "Section 5",
            "Chapter Title in Master Report": "Crypto Protocol Technical Dossiers",
            "Analytical Content & Decision Matrices": "Editorial memos per protocol: Whitepaper & Consensus, GitHub Engineering Activity, DAO Governance, Audits & Security Architecture, Core Upgrades & Unlock Dilution Schedule.",
        },
        {
            "PDF Section": "Section 6",
            "Chapter Title in Master Report": "Permanent-Loss Performance, Solvency Leverage & Execution",
            "Analytical Content & Decision Matrices": "Net TWR, Look-Through Owner Earnings, Realized Permanent Loss, Mathematical Expectancy, Survival MaxDD, 21d Block Bootstrap (500 paths), Separated Silos (IBKR 0–15%/20% & Aave V3 BTC LT 85% HF ≥ 4.25), Cash Reserve Segregation, 9-Bucket Execution Policy & Diagnostic Appendix.",
        },
    ])
    render_clean_table(df_sections)
