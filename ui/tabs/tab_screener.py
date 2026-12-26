"""Tab 3: Global Opportunity Screener (Broad Multi-Region Equities + Emerging Crypto & AI Gate)."""

from __future__ import annotations

import html
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from core.macro_engine import MacroDataBundle
from core.pdf_exporter import InstitutionalPDFExporter
from core.portfolio_engine import PortfolioOverviewBundle
from core.screener_engine import (
    CRYPTO_UNIVERSE_PRESETS,
    EQUITY_UNIVERSE_PRESETS,
    CryptoScreenerRow,
    ScreenerEngine,
    StockScreenerRow,
)
from ui.components import (
    first_finite,
    fmt_pct,
    fmt_usd,
    render_clean_table,
    render_kpi_card,
    render_section_header,
)


def render_tab_screener(
    *,
    macro: MacroDataBundle,
    portfolio: PortfolioOverviewBundle,
    default_stock_rows: List[StockScreenerRow],
    default_crypto_rows: List[CryptoScreenerRow],
    gemini_ready: bool,
) -> None:
    """Renders Tab 3: Standalone Global Discovery Screener (separated from Master Report & Deep Dive)."""
    render_section_header(
        "Global Opportunity Screener — New Idea Discovery (Stocks, DeFi & Emerging Altcoins)",
        "Scans broad global equity markets, CoinGecko Top 160+, and DeFiLlama live revenue protocols using sector-calibrated framework criteria + optional AI Thesis Hunter & Value-Trap Gate",
    )

    exclude_port = st.toggle(
        "🚫 Exclude Assets Already Held in My Portfolio (Focus Strictly on New Ideas)",
        value=True,
        key="scr_excl_port",
    )

    c_u1, c_u2 = st.columns(2)
    with c_u1:
        eq_preset = st.selectbox(
            "Global Equities Universe",
            options=list(EQUITY_UNIVERSE_PRESETS.keys()),
            index=0,
            key="scr_eq_preset",
        )
        eq_limit = st.slider(
            "Max Equities Batch Size",
            min_value=15,
            max_value=150,
            value=40,
            step=5,
            key="scr_eq_limit",
            help="Higher batch sizes scan deeper into S&P 500 / global lists (cached 12h after first fetch).",
        )
        eq_extra = st.text_input(
            "Extra Equity Tickers (comma-separated)",
            placeholder="e.g., RHM.DE, BESI.AS, RKLB, ASTS, VRT, CELH",
            key="scr_eq_extra",
        )
    with c_u2:
        cr_preset = st.selectbox(
            "Crypto & Emerging Altcoins Universe",
            options=CRYPTO_UNIVERSE_PRESETS,
            index=0,
            key="scr_cr_preset",
        )
        cr_limit = st.slider(
            "Max Crypto / Emerging Altcoins Batch Size",
            min_value=15,
            max_value=150,
            value=45,
            step=5,
            key="scr_cr_limit",
            help="Pulls live CoinGecko market cap/supply/FDV merged with live DeFiLlama TVL & annualized fees/revenue.",
        )
        cr_extra = st.text_input(
            "Extra Crypto / Altcoin Symbols (comma-separated)",
            placeholder="e.g., MORPHO, HYPE, TAO, ENA, COW, SYRUP, ONDO",
            key="scr_cr_extra",
        )

    with st.expander("🧠 AI Discovery & Qualitative Value-Trap Gate (Optional — Strict Python Grounding)", expanded=False):
        thesis_prompt = st.text_input(
            "AI Thesis Hunter Prompt (Natural Language Idea Sourcing)",
            placeholder="e.g., Undervalued European defense or AI power grid infrastructure | Emerging DeFi/RWA tokens < $1B MCap with real protocol revenue",
            key="scr_ai_thesis_prompt",
        )
        ai_c1, ai_c2 = st.columns(2)
        with ai_c1:
            use_ai_hunter = st.checkbox(
                "Enable AI Thesis Hunter (Google Search -> Python Verification)",
                value=False,
                disabled=not gemini_ready,
                key="scr_use_ai_hunter",
            )
        with ai_c2:
            use_ai_gate = st.checkbox(
                "Run AI Moat & Value-Trap Gate on Top 6 Equity + Top 6 Crypto Finalists",
                value=False,
                disabled=not gemini_ready,
                key="scr_use_ai_gate",
            )
        if not gemini_ready:
            st.caption("ℹ️ Configure `GEMINI_API_KEY` in `.env` to unlock AI Thesis Hunter & Finalist Qualitative Gate.")

    if st.button("🚀 Run Global Opportunity Screener Scan", width="stretch", type="primary", key="btn_run_global_screener"):
        rf_pct = first_finite(macro.yield_curve.get("us10y_pct"))
        scr_eng = ScreenerEngine(risk_free_rate_pct=rf_pct)
        port_tks = {p.ticker.strip().upper() for p in portfolio.positions} if exclude_port else set()

        extra_eq_list = [x.strip().upper() for x in eq_extra.split(",") if x.strip()]
        extra_cr_list = [x.strip().upper() for x in cr_extra.split(",") if x.strip()]
        thesis_info: Dict[str, Any] = {}

        with st.status("Running Broad Global Opportunity Screener...", expanded=True) as scr_status:
            if use_ai_hunter and gemini_ready and thesis_prompt.strip():
                scr_status.write("1/3 Querying Gemini Thesis Hunter (Google Search) for candidate tickers...")
                disc = scr_eng.discover_candidates_with_ai(thesis_prompt=thesis_prompt, asset_scope="both")
                if disc.get("ok"):
                    thesis_info = disc
                    for tk in disc.get("equities") or []:
                        if tk not in extra_eq_list:
                            extra_eq_list.append(tk)
                    for sym in disc.get("cryptos") or []:
                        if sym not in extra_cr_list:
                            extra_cr_list.append(sym)
                    scr_status.write(
                        f"Discovered {len(disc.get('equities') or [])} equity + {len(disc.get('cryptos') or [])} crypto thesis ideas; verifying financials in Python..."
                    )
                else:
                    st.warning(f"AI Thesis Hunter notice: {disc.get('error')}")

            scr_status.write("2/3 Scanning Equities & Broad Crypto/Emerging Altcoins via deterministic engines...")
            eq_rows = scr_eng.run_stock_screener(
                extra_tickers=extra_eq_list or None,
                universe_preset=eq_preset,
                exclude_tickers=port_tks,
                max_candidates=int(eq_limit),
            )
            cr_rows = scr_eng.run_crypto_screener(
                extra_symbols=extra_cr_list or None,
                universe_preset=cr_preset,
                exclude_symbols=port_tks,
                max_candidates=int(cr_limit),
            )

            ai_gate_msg = ""
            if use_ai_gate and gemini_ready:
                scr_status.write("3/3 Running AI Moat & Value-Trap Gate strictly on top quantitative finalists...")
                ok_g, ai_gate_msg = scr_eng.evaluate_finalists_with_ai(
                    stock_rows=eq_rows,
                    crypto_rows=cr_rows,
                    max_stocks=6,
                    max_cryptos=6,
                )
                if not ok_g:
                    st.warning(f"AI Qualitative Gate notice: {ai_gate_msg}")

            scr_status.update(
                label=f"✅ Screener Completed ({len(eq_rows)} Equities + {len(cr_rows)} Crypto/Altcoins evaluated)",
                state="complete",
                expanded=False,
            )

        st.session_state["global_screener_results"] = {
            "stock_rows": eq_rows,
            "crypto_rows": cr_rows,
            "eq_preset": eq_preset,
            "cr_preset": cr_preset,
            "thesis_prompt": thesis_prompt,
            "thesis_info": thesis_info,
            "ai_gate_msg": ai_gate_msg,
            "is_broad_scan": True,
        }
        st.session_state["screener_pdf_bytes"] = None

    active_res = st.session_state.get("global_screener_results")
    if active_res is None:
        stock_rows = default_stock_rows
        crypto_rows = default_crypto_rows
        eq_lbl = "Starter Benchmark (Click 'Run Global Opportunity Screener Scan' above for 100+ Global Equities)"
        cr_lbl = "Starter Benchmark (Click 'Run Global Opportunity Screener Scan' above for CoinGecko + DeFiLlama Emerging Altcoins)"
        thesis_used = ""
        ai_sum = ""
        is_broad = False
    else:
        stock_rows = active_res["stock_rows"]
        crypto_rows = active_res["crypto_rows"]
        eq_lbl = active_res["eq_preset"]
        cr_lbl = active_res["cr_preset"]
        thesis_used = active_res.get("thesis_prompt", "")
        ai_sum = (active_res.get("thesis_info") or {}).get("summary", "")
        is_broad = bool(active_res.get("is_broad_scan"))

    if not is_broad:
        st.info(
            "Showing compact starter benchmark rows. Click **🚀 Run Global Opportunity Screener Scan** above to scan up to 150+ global multi-region stocks and CoinGecko + DeFiLlama emerging altcoins."
        )

    eq_app_cnt = sum(1 for r in stock_rows if r.all_5_filters_passed)
    eq_qual_cnt = sum(1 for r in stock_rows if "QUALITY WATCHLIST" in str(r.tier_classification or ""))
    cr_app_cnt = sum(1 for c in crypto_rows if c.all_5_filters_passed)
    cr_em_cnt = sum(1 for c in crypto_rows if "Emerging" in str(c.market_tier or ""))

    sk1, sk2, sk3, sk4 = st.columns(4)
    with sk1:
        render_kpi_card("Global Equities Screened", f"{len(stock_rows)} Tickers", f"{eq_app_cnt} Approved 5/5", tone="blue")
    with sk2:
        render_kpi_card("Quality Watchlist (Price Wait)", f"{eq_qual_cnt} Elite Firms", "Passed Forensic / ROIC / Solvency", tone="emerald")
    with sk3:
        render_kpi_card("Crypto & Emerging Alts", f"{len(crypto_rows)} Protocols", f"{cr_app_cnt} Approved 5/5 | {cr_em_cnt} Emerging (<$1.5B)", tone="purple")
    with sk4:
        gate_txt = (active_res or {}).get("ai_gate_msg") or ("Python Sector-Calibrated Mode")
        render_kpi_card("Discovery & AI Gate", "Broad Live" if is_broad else "Benchmark Ready", gate_txt[:55], tone="amber")

    if thesis_used or ai_sum:
        st.markdown(
            (
                '<div class="insight-callout">'
                f"<strong>AI Thesis Hunter Scope:</strong> {html.escape(thesis_used or 'Custom Query')}<br>"
                f"{html.escape(ai_sum)}"
                "</div>"
            ),
            unsafe_allow_html=True,
        )

    with st.expander("📋 Exact 5-Filter Specifications by Asset Vertical (Python Quantitative Rules)", expanded=False):
        df_rules = pd.DataFrame([
            {
                "Asset Vertical": "Tech High-Growth / Cash Cow / Tollbooth / Retail",
                "F1 (Quality)": "Sloan <= +5.0% AND CFO/EBITDA >= 0.85x (Anti-SBC FCF)",
                "F2 (Moat Spread)": "ROIC >= 18% (14% Retail) AND ROIC > Autonomous WACC (No Beta)",
                "F3 (Solvency)": "CR >= 1.0x, IntCov >= 3.0x, D/EB <= 4.0x, Altman Z'' >= 1.10, Beneish M <= -1.78, Piotroski F >= 6/9",
                "F4 (Reverse DCF)": "g_impl <= g_fund (+0.5% tol., g_stable <= rf)",
                "F5 (Sector Value)": "FCF Yield > rf AND (EV/EBIT or EV/FCF PEGY <= 1.25x OR DCF/SOTP > Spot)",
            },
            {
                "Asset Vertical": "Banks (FINANCIAL_BANK)",
                "F1 (Quality)": "ROE >= 10.0% (Exempt from Sloan & CFO/EBITDA)",
                "F2 (Moat Spread)": "ROE > Autonomous Cost of Equity Ke (No Beta)",
                "F3 (Solvency)": "P/B >= 1.00x OR (P/B < 1.00x ONLY if ROE > Ke)",
                "F4 (Reverse DCF)": "g_impl <= g_fund (+1.0% tol.)",
                "F5 (Sector Value)": "Financial PEGY <= 1.05x OR Excess Return / DCF > 5% Upside",
            },
            {
                "Asset Vertical": "Cyclicals & Industrials (CYCLICAL)",
                "F1 (Quality)": "Sloan <= +5.0% AND CFO/EBITDA >= 0.85x",
                "F2 (Moat Spread)": "ROIC >= 12.0% AND ROIC > Autonomous WACC",
                "F3 (Solvency)": "CR >= 1.0x & IntCov >= 4.0x & Debt/EBITDA <= 4.0x",
                "F4 (Reverse DCF)": "g_impl <= g_fund (+0.5% tol.)",
                "F5 (Sector Value)": "Rel P/E vs Sector Median >= 0.80x & FCF Yield > rf & DCF >= 98% Px",
            },
            {
                "Asset Vertical": "Crypto & Emerging Altcoins (<$1.5B)",
                "F1 (Quality)": "Circ >= 65% (or >= 45% & FDV/MCap <= 2.25x if Emerging)",
                "F2 (Moat Spread)": "Scheduled Unlocks <= 2.50%/mo (< 1.0% Optimal)",
                "F3 (Solvency)": "Token Sniffer >= 85/100 & Verified Audits",
                "F4 (Reverse DCF)": "Active Devs >= 40 & Real Earnings > 0 (or Fees/TVL for L1)",
                "F5 (Sector Value)": "MVRV Z-Score <= 2.20 (Non-Euphoria Cycle Window)",
            },
        ])
        render_clean_table(df_rules)

    f1, f2 = st.columns(2)
    with f1:
        min_score = st.slider("Filter Minimum Total Score (0–100)", 0, 100, 0, 5, key="scr_filter_min_score")
    with f2:
        tier_filter = st.selectbox(
            "Filter Classification Tier",
            [
                "All Screened Candidates",
                "APPROVED 5/5 Only",
                "APPROVED + QUALITY WATCHLIST",
                "Emerging Small/Mid-Cap Crypto Only (< $1.5B)",
            ],
            index=0,
            key="scr_filter_tier",
        )

    def _keep_eq(r: StockScreenerRow) -> bool:
        if r.total_score_0_100 < min_score:
            return False
        if tier_filter == "APPROVED 5/5 Only":
            return r.all_5_filters_passed
        if tier_filter == "APPROVED + QUALITY WATCHLIST":
            return r.all_5_filters_passed or ("QUALITY WATCHLIST" in (r.tier_classification or ""))
        if tier_filter.startswith("Emerging Small/Mid-Cap"):
            return True
        return True

    def _keep_cr(c: CryptoScreenerRow) -> bool:
        if c.total_score_0_100 < min_score:
            return False
        if tier_filter == "APPROVED 5/5 Only":
            return c.all_5_filters_passed
        if tier_filter == "APPROVED + QUALITY WATCHLIST":
            return c.all_5_filters_passed or ("QUALITY WATCHLIST" in (c.tier_classification or ""))
        if tier_filter.startswith("Emerging Small/Mid-Cap"):
            return "Emerging" in (c.market_tier or "")
        return True

    filt_eq = [r for r in stock_rows if _keep_eq(r)]
    filt_cr = [c for c in crypto_rows if _keep_cr(c)]

    render_section_header(
        f"1. Global Equities Funnel ({len(filt_eq)} shown)",
        "Framework V2 Autonomous Rules (Zero Beta in Ke/WACC): FCF Yield > rf | Sector Medians | Banks (P/B < 1.0x iff ROE > Ke, Financial PEGY) | Non-Banks (Anti-SBC, ROIC > WACC, Reverse DCF, Sector PEGY)",
    )
    if filt_eq:
        unavail_eq = [r.ticker for r in filt_eq if first_finite(r.price_usd) is None]
        if unavail_eq:
            st.info(
                "ℹ️ **Equities Screener Telemetry:** Live data unavailable (`N/A`) for: "
                + ", ".join(unavail_eq[:12])
                + ("..." if len(unavail_eq) > 12 else "")
            )
        df_eq = pd.DataFrame([
            {
                "Ticker": r.ticker,
                "Company & Vertical": f"{r.company_name} ({r.sector_vertical})",
                "Spot / MCap": (
                    f"{fmt_usd(r.price_usd, 2)} ({fmt_usd(r.mcap_b, 1, suffix='B')})"
                    if first_finite(r.mcap_b) is not None and float(r.mcap_b) > 0
                    else fmt_usd(r.price_usd, 2)
                ),
                "FCF Yield / Ke (V2)": (
                    f"{fmt_pct(r.fcf_yield_pct, 1)} "
                    f"{'N/A' if r.fcf_yield_gt_rf is None else ('✓' if r.fcf_yield_gt_rf else '✗rf')} | "
                    f"Ke {fmt_pct(r.ke_autonomous_pct, 1)} ({r.synthetic_rating or 'N/A'})"
                ),
                "Score (Q+V)": f"{r.total_score_0_100}/100 ({r.quality_score_0_50}+{r.valuation_score_0_50})",
                "Filters (F1..F5)": r.filter_badges_compact or f"{r.filters_passed_count}/5",
                "Why Passed / Failed": r.failed_filters_summary or r.framework_verdict,
                "Tier": r.tier_classification or "N/A",
                "AI Gate (Moat / Trap)": (
                    f"{r.ai_moat_durability or 'N/A'} (Trap: {r.ai_value_trap_risk})"
                    if (r.ai_value_trap_risk or "N/A") != "N/A"
                    else (r.moat_and_catalysts or "N/A")[:55]
                ),
            }
            for r in filt_eq
        ])
        render_clean_table(df_eq, badge_cols=["Tier"])
    else:
        st.caption("No equities match current score/tier filters.")

    render_section_header(
        f"2. Crypto & Emerging Altcoins Funnel ({len(filt_cr)} shown)",
        "Live CoinGecko Supply/FDV + DeFiLlama TVL & Annualized Fees/Revenue + Audits/Devs + MVRV Z Asymmetry",
    )
    if filt_cr:
        unavail_cr = [c.symbol for c in filt_cr if first_finite(c.price_usd) is None]
        if unavail_cr:
            st.info(
                "ℹ️ **Crypto Screener Telemetry:** Spot/Market Cap unavailable (`N/A`) for: "
                + ", ".join(unavail_cr[:12])
                + ("..." if len(unavail_cr) > 12 else "")
            )
        df_cr = pd.DataFrame([
            {
                "Symbol": c.symbol,
                "Protocol & Tier": f"{c.name or c.symbol} ({c.market_tier or 'N/A'})",
                "Spot / MCap": f"{fmt_usd(c.price_usd, compact_g=True)} ({fmt_usd(c.market_cap_b, 2, suffix='B')})",
                "Score (Q+V)": f"{c.total_score_0_100}/100 ({c.quality_score_0_50}+{c.valuation_score_0_50})",
                "Filters (F1..F5)": c.filter_badges_compact or f"{c.filters_passed_count}/5",
                "Why Passed / Failed": c.failed_filters_summary or c.framework_verdict,
                "Tier": c.tier_classification or "N/A",
                "AI Gate (Moat / Trap)": (
                    f"{c.ai_moat_durability or 'N/A'} (Trap: {c.ai_value_trap_risk})"
                    if (c.ai_value_trap_risk or "N/A") != "N/A"
                    else (c.whitepaper_and_dao or "N/A")[:55]
                ),
            }
            for c in filt_cr
        ])
        render_clean_table(df_cr, badge_cols=["Tier"])
    else:
        st.caption("No cryptoassets match current score/tier filters.")

    # Individual Per-Asset 5-Filter Audit Inspector
    eq_by_sym = {r.ticker: r for r in filt_eq}
    cr_by_sym = {f"{c.symbol}-USD": c for c in filt_cr}
    inspect_options = [r.ticker for r in filt_eq] + [f"{c.symbol}-USD" for c in filt_cr]
    if inspect_options:
        render_section_header(
            "3. Individual Asset 5-Filter Diagnostic Inspector",
            "Select any asset above to inspect exact PASS/FAIL reasoning across each of the 5 sector-calibrated filters",
        )
        sel_inspect = st.selectbox(
            "Inspect Filter Breakdown For:",
            options=inspect_options,
            key="scr_inspect_asset_select",
        )
        chosen_obj: Any = eq_by_sym.get(sel_inspect) or cr_by_sym.get(sel_inspect)
        if chosen_obj is not None and getattr(chosen_obj, "filter_breakdown", None):
            df_ind = pd.DataFrame([
                {
                    "Filter": b["name"],
                    "Sector Rule / Threshold": b["rule"],
                    "Calculated Value": b["value"],
                    "Result": "PASSED" if b["passed"] else "FAILED",
                    "Exact Diagnostic Why": b["reason"],
                }
                for b in chosen_obj.filter_breakdown
            ])
            render_clean_table(df_ind, badge_cols=["Result"])
            if getattr(chosen_obj, "ai_committee_verdict", ""):
                st.markdown(
                    f'<div class="insight-callout"><strong>AI Qualitative Gate ({html.escape(sel_inspect)}):</strong> '
                    f'{html.escape(chosen_obj.ai_committee_verdict)} | <strong>Catalysts:</strong> {html.escape(chosen_obj.ai_catalysts)}</div>',
                    unsafe_allow_html=True,
                )

    # Bridge to Tab 4 Single-Asset Deep Dive + Standalone Screener PDF
    all_candidate_symbols = [r.ticker for r in filt_eq] + [f"{c.symbol}-USD" for c in filt_cr]
    b1, b2 = st.columns([1.4, 1])
    with b1:
        if all_candidate_symbols:
            pick_for_dd = st.selectbox(
                "Select Any Screened Candidate to Audit in Tab 4 (Single-Asset Deep Dive)",
                options=all_candidate_symbols,
                key="scr_send_dd_select",
            )
            if st.button(f"🔎 Load {pick_for_dd} into Tab 4 Deep Dive", width="stretch", key="btn_scr_send_dd"):
                st.session_state["_dd_pending_ticker"] = pick_for_dd
                st.session_state["_scr_sent_dd_ticker"] = pick_for_dd
                st.rerun()
            sent_tk = st.session_state.pop("_scr_sent_dd_ticker", None)
            if sent_tk:
                st.success(
                    f"Loaded `{sent_tk}` into **Tab 4: Single-Asset Deep Dive** — switch to Tab 4 to inspect full forensic series and compile its PDF dossier."
                )
    with b2:
        scr_pdf = st.session_state.get("screener_pdf_bytes")
        st.markdown("<div style='height:1.72rem;'></div>", unsafe_allow_html=True)
        if scr_pdf is not None:
            st.download_button(
                label="📥 DOWNLOAD OPPORTUNITY_SCREENER_RADAR.PDF",
                data=scr_pdf,
                file_name="Opportunity_Screener_Radar.pdf",
                mime="application/pdf",
                width="stretch",
                type="primary",
                key="btn_dl_screener_pdf",
            )
        else:
            if st.button("📄 Compile Standalone Screener Radar (.PDF)", width="stretch", type="primary", key="btn_compile_screener_pdf"):
                with st.spinner("Compiling standalone Opportunity Screener Radar PDF..."):
                    st.session_state["screener_pdf_bytes"] = InstitutionalPDFExporter().generate_screener_pdf_bytes(
                        stock_screener=filt_eq or stock_rows,
                        crypto_screener=filt_cr or crypto_rows,
                        equity_universe_label=eq_lbl,
                        crypto_universe_label=cr_lbl,
                        thesis_prompt=thesis_used,
                        ai_summary=ai_sum,
                    )
                st.rerun()
