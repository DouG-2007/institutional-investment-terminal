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
from ui.components import render_clean_table, render_kpi_card, render_section_header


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
        rf_pct = float(macro.yield_curve.get("us10y_pct", 4.42))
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
    eq_qual_cnt = sum(1 for r in stock_rows if "QUALITY WATCHLIST" in str(r.tier_classification))
    cr_app_cnt = sum(1 for c in crypto_rows if c.all_5_filters_passed)
    cr_em_cnt = sum(1 for c in crypto_rows if "Emerging" in str(c.market_tier))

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
            return r.all_5_filters_passed or ("QUALITY WATCHLIST" in r.tier_classification)
        if tier_filter.startswith("Emerging Small/Mid-Cap"):
            return True
        return True

    def _keep_cr(c: CryptoScreenerRow) -> bool:
        if c.total_score_0_100 < min_score:
            return False
        if tier_filter == "APPROVED 5/5 Only":
            return c.all_5_filters_passed
        if tier_filter == "APPROVED + QUALITY WATCHLIST":
            return c.all_5_filters_passed or ("QUALITY WATCHLIST" in c.tier_classification)
        if tier_filter.startswith("Emerging Small/Mid-Cap"):
            return "Emerging" in c.market_tier
        return True

    filt_eq = [r for r in stock_rows if _keep_eq(r)]
    filt_cr = [c for c in crypto_rows if _keep_cr(c)]

    render_section_header(
        f"1. Global Equities Funnel ({len(filt_eq)} shown)",
        "Sector-Calibrated Rules: Banks (ROE > Ke, P/B >= 1.0x, Financial PEGY) | Tech/Cash Cow/Retail/Cyclical (Sloan, CFO/EBITDA, ROIC vs WACC, Reverse DCF, Sector PEGY)",
    )
    if filt_eq:
        df_eq = pd.DataFrame([
            {
                "Ticker": r.ticker,
                "Company & Vertical": f"{r.company_name} ({r.sector_vertical})",
                "Spot / MCap": f"${r.price_usd:,.2f} (${r.mcap_b:.1f}B)" if r.mcap_b > 0 else f"${r.price_usd:,.2f}",
                "Score (Q+V)": f"{r.total_score_0_100}/100 ({r.quality_score_0_50}+{r.valuation_score_0_50})",
                "Forensic / Capital": (
                    f"ROE {r.roe_pct:.1f}% | P/B {r.pb_current:.2f}x"
                    if r.sector_vertical == "FINANCIAL_BANK"
                    else f"Sloan {r.sloan_ratio_pct:+.1f}% | CFO/EB {r.fco_to_ebitda:.2f}x | ROIC {r.roic_nopat_pct:.1f}% vs {r.wacc_pct:.1f}%"
                ),
                "Reverse DCF & PEGY": f"g_impl {r.reverse_dcf_g_impl_pct:.1f}% vs {r.g_fund_pct:.1f}% | PEGY {r.enterprise_or_fin_pegy:.2f}x",
                "Tier": r.tier_classification,
                "AI Gate (Moat / Trap)": (
                    f"{r.ai_moat_durability} (Trap: {r.ai_value_trap_risk})"
                    if r.ai_value_trap_risk != "N/A"
                    else r.moat_and_catalysts[:65]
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
        df_cr = pd.DataFrame([
            {
                "Symbol": c.symbol,
                "Protocol & Tier": f"{c.name} ({c.market_tier})",
                "Spot / MCap": f"${c.price_usd:,.4g} (${c.market_cap_b:.2f}B)",
                "Score (Q+V)": f"{c.total_score_0_100}/100 ({c.quality_score_0_50}+{c.valuation_score_0_50})",
                "Supply & Audits": f"Circ {c.circulating_supply_pct:.1f}% | Unlock {c.monthly_unlock_pct:.2f}%/m | Sniffer {c.token_sniffer_score}",
                "Fees / Real Earn / Cycle": f"Fees ${c.annual_fees_m:.1f}M | RealEarn ${c.protocol_real_earnings_m:+.1f}M | MVRV Z {c.mvrv_z_score:.2f}",
                "Tier": c.tier_classification,
                "AI Gate (Moat / Trap)": (
                    f"{c.ai_moat_durability} (Trap: {c.ai_value_trap_risk})"
                    if c.ai_value_trap_risk != "N/A"
                    else c.whitepaper_and_dao[:65]
                ),
            }
            for c in filt_cr
        ])
        render_clean_table(df_cr, badge_cols=["Tier"])
    else:
        st.caption("No cryptoassets match current score/tier filters.")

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
                st.session_state["deep_dive_ticker"] = pick_for_dd
                st.session_state["deep_dive_typed_tk"] = pick_for_dd
                st.success(f"Loaded `{pick_for_dd}` into **Tab 4: Single-Asset Deep Dive** — switch to Tab 4 to inspect full forensic series and compile its PDF dossier.")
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
