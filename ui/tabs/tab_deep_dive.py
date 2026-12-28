"""Tab 4: Single-Asset Deep Dive Screener & Dynamic Filing Extractor."""

from __future__ import annotations

import html
from typing import Callable, List, Optional

import pandas as pd
import streamlit as st

from core.deep_dive_engine import DeepDiveResultBundle
from core.filings_engine import FilingsEngine
from core.framework_v4_catalog import build_executive_traffic_light, evaluate_v4_108_items
from core.macro_engine import MacroDataBundle
from core.pdf_exporter import InstitutionalPDFExporter
from core.portfolio_engine import PortfolioOverviewBundle
from ui.components import (
    first_finite,
    fmt_pct,
    fmt_usd,
    render_clean_table,
    render_deep_dive_summary_cards,
    render_executive_traffic_light,
    render_kpi_card,
    render_section_header,
)


def _on_run_deep_dive(picks: List[str]) -> None:
    """Pre-widget callback syncing Deep Dive ticker inputs without post-widget mutation."""
    typed_val = str(st.session_state.get("deep_dive_typed_tk", "")).strip().upper()
    quick_val = str(st.session_state.get("deep_dive_quick_pick", "")).strip().upper()
    resolved_tk = typed_val or quick_val
    if resolved_tk:
        st.session_state["deep_dive_ticker"] = resolved_tk
        st.session_state["deep_dive_typed_tk"] = resolved_tk
        if resolved_tk in picks:
            st.session_state["deep_dive_quick_pick"] = resolved_tk


def render_tab_deep_dive(
    *,
    macro: MacroDataBundle,
    portfolio: PortfolioOverviewBundle,
    capital_usd: float,
    db_sig: str,
    gemini_ready: bool,
    load_deep_dive_fn: Callable[[str, Optional[float], float, str, int], DeepDiveResultBundle],
) -> None:
    """Renders Tab 4: Single-Asset Deep Dive Forensic, Valuation & Protocol Audit."""
    render_section_header(
        "Single-Asset Deep Dive (Forensic, Valuation & Protocol Audit)",
        "Deep-audit any individual Stock, ETF, or Crypto candidate sent from Tab 3 Screener or searched directly — with 5-year forensics, 8-method valuation, and standalone multi-page PDF dossier",
    )

    watchlist_defaults = [
        "NVDA", "AAPL", "MSFT", "ASML", "TSM", "JPM", "MELI", "AVGO", "MA", "NU",
        "BTC-USD", "ETH-USD", "PENDLE-USD", "LINK-USD", "SKY-USD", "UNI-USD",
        "SPLG", "VOO", "QQQM", "QQQ", "VBIL", "SGOV", "QLD", "ITA", "COST", "LLY", "SOL-USD", "AAVE-USD",
    ]
    dynamic_picks = list(dict.fromkeys([p.ticker for p in portfolio.positions] + watchlist_defaults))
    pending_dd = st.session_state.pop("_dd_pending_ticker", None)
    if pending_dd:
        p_tk = str(pending_dd).strip().upper()
        if p_tk:
            st.session_state["deep_dive_ticker"] = p_tk
            st.session_state["deep_dive_typed_tk"] = p_tk
            if p_tk in dynamic_picks:
                st.session_state["deep_dive_quick_pick"] = p_tk

    if "deep_dive_typed_tk" not in st.session_state:
        st.session_state["deep_dive_typed_tk"] = st.session_state["deep_dive_ticker"]
    if "deep_dive_quick_pick" not in st.session_state or st.session_state["deep_dive_quick_pick"] not in dynamic_picks:
        curr_dd = st.session_state["deep_dive_ticker"]
        st.session_state["deep_dive_quick_pick"] = curr_dd if curr_dd in dynamic_picks else dynamic_picks[0]

    def _on_dd_quick_pick_change() -> None:
        picked = str(st.session_state.get("deep_dive_quick_pick", "")).strip().upper()
        if picked:
            st.session_state["deep_dive_ticker"] = picked
            st.session_state["deep_dive_typed_tk"] = picked

    def _on_dd_typed_change() -> None:
        typed_val = str(st.session_state.get("deep_dive_typed_tk", "")).strip().upper()
        if typed_val:
            st.session_state["deep_dive_ticker"] = typed_val
            if typed_val in dynamic_picks:
                st.session_state["deep_dive_quick_pick"] = typed_val

    col_s1, col_s2, col_s3 = st.columns([2, 2, 1])
    with col_s1:
        typed_tk = st.text_input(
            "Enter any Ticker (e.g., NVDA, ASML, TSM, MELI, COST, LLY, JPM, NU, BTC, ETH, PENDLE, LINK, SOL)",
            key="deep_dive_typed_tk",
            on_change=_on_dd_typed_change,
        )
    with col_s2:
        quick_pick = st.selectbox(
            "Or quickly pick a Portfolio / Watchlist Asset:",
            options=dynamic_picks,
            key="deep_dive_quick_pick",
            on_change=_on_dd_quick_pick_change,
        )
    with col_s3:
        st.markdown("<div style='height:1.72rem;'></div>", unsafe_allow_html=True)
        st.button(
            "🔎 Run Deep Dive",
            width="stretch",
            type="primary",
            key="btn_run_deep_dive",
            on_click=_on_run_deep_dive,
            args=(dynamic_picks,),
        )

    active_dd_tk = str(st.session_state.get("deep_dive_ticker") or quick_pick).strip().upper()
    with st.spinner(f"Running 360° Deep Dive analysis on {active_dd_tk}..."):
        dd_res: DeepDiveResultBundle = load_deep_dive_fn(
            active_dd_tk,
            first_finite(macro.yield_curve.get("us10y_pct")),
            capital_usd,
            db_sig,
            st.session_state["refresh_token"],
        )
    dd_v4_items = evaluate_v4_108_items(macro=macro, portfolio=portfolio, deep_dive=dd_res)
    dd_tl = build_executive_traffic_light(dd_v4_items, scope="single_asset")
    render_executive_traffic_light(dd_tl)
    with st.expander("🧠 Behavioral Pre-Buy Checklist", expanded=False):
        st.caption(
            "**Pre-Buy Verification:** Circle of competence, written pre-mortem, outside-view base rate & Brier score `< 0.20`.  \n"
            "**Anti-Crowding:** Confirm variant perception before acting on consensus trades.  \n"
            "**Cooling-Off Discipline:** `48h` trim · `72h` new buy · `7d` post-drawdown review."
        )
    dd_wacc_mode = str(st.session_state.get("sidebar_wacc_mode") or "auto")
    dd_cache_key = f"{dd_res.normalized_ticker}|{capital_usd:.0f}|{st.session_state['refresh_token']}|{db_sig}|{dd_wacc_mode}"
    dd_pdf_bytes = st.session_state["dd_pdf_cache"].get(dd_cache_key)

    d1, d2, d3, d4 = st.columns(4)
    with d1:
        render_kpi_card(
            f"Analyzed Asset ({dd_res.asset_class})",
            dd_res.normalized_ticker,
            dd_res.framework_category_label,
            tone="blue",
        )
    with d2:
        render_kpi_card(
            "Forward Sovereign Multiple",
            dd_res.sovereign_multiple_value,
            dd_res.sovereign_multiple_status,
            tone="emerald",
        )
    with d3:
        render_kpi_card(
            "5-Filter Funnel Score",
            f"{dd_res.screener_score_0_100} / 100 pts",
            dd_res.regime_classification.split("—")[0].strip(),
            tone="purple",
        )
    with d4:
        port_status_str = "IN CURRENT PORTFOLIO" if dd_res.in_current_portfolio else "WATCHLIST (EXTERNAL)"
        render_kpi_card(
            "Portfolio Status",
            port_status_str,
            "Individual PDF Dossier Ready",
            tone="amber",
        )

    st.markdown(
        f'<div class="insight-callout"><strong>Automated Advisory Verdict ({html.escape(dd_res.normalized_ticker)}):</strong> '
        f'{html.escape(dd_res.automated_consultative_verdict)}</div>',
        unsafe_allow_html=True,
    )

    diag_msgs: List[str] = []
    for warn in (getattr(dd_res, "data_warnings", None) or []):
        diag_msgs.append(str(warn))
    if dd_res.equity_analysis is not None:
        for warn in (getattr(dd_res.equity_analysis, "data_warnings", None) or []):
            diag_msgs.append(str(warn))
    if dd_res.crypto_profile is not None:
        for um in (getattr(dd_res.crypto_profile, "unavailable_metrics", None) or []):
            diag_msgs.append(f"Unavailable: {um}")
    if diag_msgs:
        st.info("ℹ️ **Telemetry Diagnostics:** " + " | ".join(dict.fromkeys(diag_msgs))[:450])

    render_deep_dive_summary_cards(dd_res)

    if dd_res.asset_class in ("EQUITY", "ETF") and dd_res.equity_analysis is not None:
        eq_v2 = dd_res.equity_analysis
        vm_v2 = eq_v2.valuation_methods or {}
        qs_v2 = eq_v2.qualitative_strategy or {}
        with st.expander("📊 Valuation Sensitivity Matrix, EV → Equity Bridge & Capital Allocation Flags", expanded=False):
            sens_cols = vm_v2.get("dcf_sensitivity_g_cols") or []
            sens_rows = vm_v2.get("dcf_sensitivity_matrix") or []
            if sens_cols and sens_rows:
                term_reinv = first_finite(
                    vm_v2.get("terminal_reinvestment_rate_pct"),
                    vm_v2.get("dcf_terminal_reinvest_pct"),
                )
                st.caption(
                    f"Gordon Guardrails Active: g_stable capped at {fmt_pct(vm_v2.get('dcf_g_stable_pct'), 2)} <= US10Y rf ({fmt_pct(vm_v2.get('risk_free_us10y_pct'), 2)}) | "
                    f"Terminal Reinvestment = g / ROIC_stable ({fmt_pct(term_reinv, 1)}, CapEx = D&A blocked)."
                )
                wacc_tag_ui = vm_v2.get("wacc_short_tag")
                wacc_rat_ui = vm_v2.get("wacc_selection_rationale")
                if wacc_tag_ui and wacc_rat_ui and wacc_rat_ui != "N/A":
                    st.caption(f"WACC Policy: {wacc_tag_ui} — {wacc_rat_ui}")
                df_sens = pd.DataFrame([
                    {
                        "ROIC Stable": fmt_pct(r.get("roic_stable_pct"), 1),
                        **{c: fmt_usd((r.get("values") or {}).get(c), 2) for c in sens_cols},
                    }
                    for r in sens_rows
                ])
                render_clean_table(df_sens)

            st.markdown(
                f'<div class="insight-callout">'
                f'<strong>Capital Allocation &amp; Qualitative Flags:</strong> Buybacks: {html.escape(str(qs_v2.get("buyback_value_flag") or "N/A"))} | '
                f'SEO Check: {html.escape(str(qs_v2.get("seo_dilution_flag") or "N/A"))} | '
                f'Real Options: {html.escape(str(qs_v2.get("real_options_exclusivity_flag") or "N/A"))}<br>'
                f'<strong>Exit Rule:</strong> {html.escape(str(qs_v2.get("compounder_exit_rule") or "N/A"))}'
                f'</div>',
                unsafe_allow_html=True,
            )
            if eq_v2.sector_vertical == "FINANCIAL_BANK":
                st.caption(
                    f"Banking Valuation Models: Excess Return Fair Value = {fmt_usd(vm_v2.get('bank_excess_return_fair_px'), 2)} | "
                    f"Regulatory FCFE (@Ke) Fair Value = {fmt_usd(vm_v2.get('bank_fcfe_ddm_fair_px'), 2)} "
                    f"(Reg. FCFE: {fmt_usd(vm_v2.get('bank_regulatory_fcfe_b'), 2, suffix='B')})"
                )

    if dd_res.screener_filters_breakdown:
        df_dd_funnel = pd.DataFrame([
            {
                "Step": f"F{step.step_number}",
                "Filter": step.filter_name,
                "Value": step.calculated_value,
                "Strict Criterion": step.strict_criterion,
                "Score": f"{step.score_points}/{step.max_points}",
                "Status": "APPROVED" if step.passed else "FAILED",
            }
            for step in dd_res.screener_filters_breakdown
        ])
        render_clean_table(df_dd_funnel, badge_cols=["Status"])

    if dd_pdf_bytes is not None:
        st.download_button(
            label=f"📥 DOWNLOAD INDIVIDUAL DEEP DIVE DOSSIER FOR {dd_res.normalized_ticker} (.PDF)",
            data=dd_pdf_bytes,
            file_name=f"Deep_Dive_Dossier_{dd_res.normalized_ticker}.pdf",
            mime="application/pdf",
            width="stretch",
            type="primary",
            key=f"dl_dd_{dd_res.normalized_ticker}",
        )
    else:
        if st.button(
            f"⚡ Generate & Compile Individual Deep Dive Dossier for {dd_res.normalized_ticker} (.PDF)",
            width="stretch",
            type="primary",
            key=f"btn_compile_dd_{dd_res.normalized_ticker}",
            help="On-demand PDF compilation keeps tab switching and dashboard reruns instant.",
        ):
            with st.spinner(f"Compiling individual PDF dossier for {dd_res.normalized_ticker}..."):
                st.session_state["dd_pdf_cache"][dd_cache_key] = InstitutionalPDFExporter().generate_deep_dive_pdf_bytes(
                    dd_res,
                    macro=macro,
                    portfolio=portfolio,
                )
            st.rerun()
    st.caption(
        f"All decision-making tables for `{dd_res.normalized_ticker}` (5-filter funnel, 5-year forensics, 12-KPI CAGRs, "
        "8-method valuation, SEC 10-K/M&A/Calls or Whitepaper/GitHub/Unlocks dossiers, geopolitics & timing governance) "
        "are compiled cleanly inside the downloadable PDF dossier above."
    )

    with st.expander("📄 Dynamic Filing Dossier Extractor (Ad-Hoc Assets / Custom PDFs)", expanded=False):
        st.caption(
            "💡 Note: All active holdings in your SQLite portfolio are already auto-hydrated in **Tab 1** "
            "and share `data_cache/custom_filings_cache.json`. Use this tool below to enrich non-portfolio candidates "
            "or upload custom local PDFs/earnings transcripts for PDF compilation."
        )
        if not gemini_ready:
            st.info(
                "ℹ️ `GEMINI_API_KEY` is not set in `.env`. Static verified filings remain active; "
                "add your API key to `.env` to auto-fetch and structure full equity/crypto document suites."
            )
        doc_kind_options = [
            "Equity Full Suite (10-K/20-F + 10-Q + 8-K + Form 4/DEF 14A + Analysts)",
            "Crypto Full Suite (Whitepaper + GitHub + Snapshot DAO + DeFiLlama Audits/Hacks)",
        ]
        default_kind_idx = 1 if dd_res.asset_class == "CRYPTO" else 0
        if (
            st.session_state.get("_dd_extractor_synced_for") != dd_res.normalized_ticker
            or "ex_doc_kind" not in st.session_state
            or st.session_state["ex_doc_kind"] not in doc_kind_options
            or "ex_doc_ticker" not in st.session_state
        ):
            st.session_state["_dd_extractor_synced_for"] = dd_res.normalized_ticker
            st.session_state["ex_doc_kind"] = doc_kind_options[default_kind_idx]
            st.session_state["ex_doc_ticker"] = dd_res.normalized_ticker

        ex_c1, ex_c2 = st.columns([1.4, 1])
        with ex_c1:
            ex_kind = st.selectbox(
                "Document Suite Type",
                doc_kind_options,
                key="ex_doc_kind",
            )
        with ex_c2:
            ex_ticker = st.text_input("Target Ticker / Symbol", key="ex_doc_ticker")

        if st.button(
            "🌐 Auto-Fetch ALL Official Docs & Extract Complete Dossier (No Download Needed)",
            key="btn_auto_fetch_dossier",
            type="primary",
            width="stretch",
            disabled=not gemini_ready,
        ):
            fil_eng = FilingsEngine()
            with st.spinner(f"Fetching complete multi-document suite for {ex_ticker.strip().upper()} and structuring via Gemini..."):
                if ex_kind.startswith("Equity"):
                    auto_dossier, auto_msg, auto_meta = fil_eng.auto_fetch_and_extract_equity_dossier(
                        ticker=ex_ticker,
                        persist=True,
                    )
                else:
                    auto_dossier, auto_msg, auto_meta = fil_eng.auto_fetch_and_extract_crypto_dossier(
                        symbol=ex_ticker,
                        persist=True,
                    )
            if auto_dossier is not None:
                st.success(f"{auto_msg} — Saved to cache and ready inside your PDF reports.")
                if auto_meta.get("sources_fetched"):
                    st.caption("Sources Aggregated: " + " | ".join(auto_meta["sources_fetched"]))
                if auto_meta.get("source_url"):
                    st.caption(f"Primary URL: {auto_meta['source_url']}")
                st.cache_data.clear()
            else:
                st.warning(auto_msg)

        st.markdown("---")
        st.caption("Optional manual mode: upload a local PDF/TXT or paste custom filing/transcript text below.")
        ex_name = st.text_input("Company / Protocol Name (Optional for manual mode)", value="", key="ex_doc_name")
        uploaded_doc = st.file_uploader(
            "Upload PDF or TXT filing/whitepaper (optional)",
            type=["pdf", "txt"],
            key="ex_doc_uploader",
        )
        pasted_text = st.text_area(
            "Or paste filing / MD&A / Risk Factors / Whitepaper excerpt text",
            height=120,
            placeholder="Paste Item 1A, Item 7 MD&A, SOX 404(b), earnings release, or protocol tokenomics whitepaper text...",
            key="ex_doc_textarea",
        )
        if st.button("✨ Extract from Uploaded / Pasted Document", key="btn_extract_dossier"):
            pdf_payload = None
            txt_payload = pasted_text.strip() or None
            if uploaded_doc is not None:
                raw_bytes = uploaded_doc.read()
                if uploaded_doc.name.lower().endswith(".pdf"):
                    pdf_payload = raw_bytes
                else:
                    txt_payload = raw_bytes.decode("utf-8", errors="replace")

            fil_eng = FilingsEngine()
            with st.spinner(f"Extracting structured dossier for {ex_ticker.strip().upper()}..."):
                if ex_kind.startswith("Equity"):
                    dossier_out, status_msg = fil_eng.extract_equity_dossier_from_document(
                        ticker=ex_ticker,
                        company_name=ex_name,
                        raw_text=txt_payload,
                        pdf_bytes=pdf_payload,
                        persist=True,
                    )
                else:
                    dossier_out, status_msg = fil_eng.extract_crypto_dossier_from_document(
                        symbol=ex_ticker,
                        name=ex_name,
                        raw_text=txt_payload,
                        pdf_bytes=pdf_payload,
                        persist=True,
                    )

            if dossier_out is not None:
                st.success(f"{status_msg} — Saved to cache and ready inside your PDF reports.")
                st.cache_data.clear()
            else:
                st.warning(status_msg)
