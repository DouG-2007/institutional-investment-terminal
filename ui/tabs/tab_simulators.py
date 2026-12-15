"""Tab 4: Interactive Simulators (Shannon Inflow & Convex LTV) + Background Morning Notifier."""

from __future__ import annotations

import datetime
import html
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from core.background_notifier import BackgroundNotifierEngine, normalize_and_validate_hhmm
from core.crypto_engine import CryptoFullProfile
from core.equity_engine import EquityFullAnalysis
from core.macro_engine import MacroDataBundle
from core.portfolio_engine import PortfolioEngine, PortfolioOverviewBundle
from core.risk_timing_engine import RiskLeverageTimingBundle
from ui.components import render_clean_table, render_kpi_card, render_section_header


def render_tab_simulators(
    *,
    bundle: Dict[str, Any],
    macro: MacroDataBundle,
    portfolio: PortfolioOverviewBundle,
    equities: List[EquityFullAnalysis],
    cryptos: Dict[str, CryptoFullProfile],
    risk_timing: RiskLeverageTimingBundle,
    lev_summary: Dict[str, Any],
    port_eng_live: PortfolioEngine,
    capital_usd: float,
    gemini_ready: bool,
) -> None:
    """Renders Tab 4: Shannon Cash Inflow, Real Leverage & LTV Stress-Tester, and Morning Notifier."""
    render_section_header(
        "1. Interactive Cash Inflow Simulator (Category Split + Shannon's Demon Rebalancing)",
        "Set % allocation across Hard Assets vs. Crypto (or let underweight drift decide) without selling winners",
    )
    col_inf1, col_inf2 = st.columns([1, 2])
    with col_inf1:
        inflow_usd = st.number_input(
            "Fresh Cash Inflow Amount (USD)",
            min_value=500.0,
            max_value=5_000_000.0,
            step=1_000.0,
            key="tab4_inflow_usd",
        )
        synced_cash_res = st.session_state.get("custody_auto_sync_result") or st.session_state.get("custody_sync_preview")
        synced_cash_val = (
            float(getattr(synced_cash_res, "stablecoin_cash_usd", 0.0) or 0.0)
            if (synced_cash_res and getattr(synced_cash_res, "ok", False))
            else 0.0
        )
        if synced_cash_val >= 500.0 and abs(synced_cash_val - inflow_usd) > 1.0:
            if st.button(f"💵 Use Synced Cash (USD {synced_cash_val:,.0f})", width="stretch", key="btn_tab4_use_synced_cash"):
                st.session_state["tab4_inflow_usd"] = round(synced_cash_val, 2)
                st.rerun()

        inflow_mode = st.radio(
            "Category Allocation Mode",
            ["Auto — Underweight Drift (Shannon Pure)", "Custom Category Split (Hard Assets % vs. Crypto %)"],
            index=0,
            key="tab4_inflow_mode",
        )
        hard_split_pct = int(round(min(100.0, max(0.0, portfolio.total_hard_assets_pct))))
        if inflow_mode.startswith("Custom"):
            hard_split_pct = st.slider(
                "Hard Assets / Stocks & ETFs Share (%)",
                min_value=0,
                max_value=100,
                value=hard_split_pct,
                step=5,
                key="tab4_hard_split_pct",
            )
            st.caption(f"Category Split: **{hard_split_pct}% Hard Assets** | **{100 - hard_split_pct}% Crypto**")

    def _is_crypto_row(row_obj: Any) -> bool:
        cat_u = str(getattr(row_obj, "framework_category", "")).upper()
        tk_u = str(getattr(row_obj, "asset_ticker", "")).upper()
        return ("CRYPTO" in cat_u) or tk_u.endswith("-USD")

    def _bucket_weights(rows_list: List[Any]) -> Tuple[List[float], str]:
        if not rows_list:
            return [], "none"
        gaps_b = [max(0.0, float(r.target_weight_pct) - float(r.current_weight_pct)) for r in rows_list]
        tot_g = sum(gaps_b)
        if tot_g > 0.0:
            return [g / tot_g for g in gaps_b], "underweight gap"
        tot_w = sum(max(0.0, float(r.target_weight_pct)) for r in rows_list) or float(len(rows_list))
        return [
            (
                max(0.0, float(r.target_weight_pct)) / tot_w
                if sum(float(r.target_weight_pct) for r in rows_list) > 0
                else 1.0 / len(rows_list)
            )
            for r in rows_list
        ], "target weight"

    all_timing_rows = risk_timing.consultative_asset_timing_table
    eligible_rows = [r for r in all_timing_rows if r.shannon_inflow_eligible]
    force_deploy_override = False
    if not eligible_rows:
        st.warning(
            f"Framework V2 §4.3 Cash Rule Active: Zero portfolio assets are currently inside their buy/eligible window. "
            f"Recommended action: park **100% (USD {inflow_usd:,.0f})** in **T-Bills / CDI Cash** awaiting pullbacks."
        )
        force_deploy_override = st.checkbox(
            "Override: Force Deploy Across Top Underweight Holdings Anyway",
            value=False,
            key="tab4_force_deploy_override",
        )

    deploy_pool = eligible_rows if eligible_rows else (all_timing_rows[:5] if force_deploy_override else [])

    allocated_items: List[Tuple[Any, float, float, str]] = []
    if deploy_pool:
        if inflow_mode.startswith("Custom"):
            hard_budget = inflow_usd * (hard_split_pct / 100.0)
            crypto_budget = inflow_usd - hard_budget
            hard_pool = [r for r in deploy_pool if not _is_crypto_row(r)]
            if not hard_pool and hard_budget > 0:
                hard_pool = [r for r in all_timing_rows if not _is_crypto_row(r)] if force_deploy_override else []
            crypto_pool = [r for r in deploy_pool if _is_crypto_row(r)]
            if not crypto_pool and crypto_budget > 0:
                crypto_pool = [r for r in all_timing_rows if _is_crypto_row(r)] if force_deploy_override else []

            if hard_budget > 0 and hard_pool:
                h_shares, _ = _bucket_weights(hard_pool)
                for r, s in zip(hard_pool, h_shares):
                    amt = hard_budget * s
                    allocated_items.append((r, amt, amt / max(1.0, inflow_usd), "Hard Assets"))
            if crypto_budget > 0 and crypto_pool:
                c_shares, _ = _bucket_weights(crypto_pool)
                for r, s in zip(crypto_pool, c_shares):
                    amt = crypto_budget * s
                    allocated_items.append((r, amt, amt / max(1.0, inflow_usd), "Crypto"))
            alloc_desc = f"custom category budgets ({hard_split_pct}% Hard Assets / {100 - hard_split_pct}% Crypto) weighted by intra-bucket underweight drift"
        else:
            raw_shares, gap_lbl = _bucket_weights(deploy_pool)
            for r, s in zip(deploy_pool, raw_shares):
                amt = inflow_usd * s
                allocated_items.append((r, amt, s, "Crypto" if _is_crypto_row(r) else "Hard Assets"))
            alloc_desc = f"{gap_lbl} (target − current) across eligible assets"
    else:
        alloc_desc = "100% T-Bills / CDI Cash Parking (zero assets in buy range per Framework V2)"

    ranked_inflow = sorted(allocated_items, key=lambda item: item[1], reverse=True)
    hard_total_usd = sum(amt for _, amt, _, b in ranked_inflow if b == "Hard Assets")
    crypto_total_usd = sum(amt for _, amt, _, b in ranked_inflow if b == "Crypto")
    cash_park_usd = max(0.0, inflow_usd - hard_total_usd - crypto_total_usd)

    with col_inf2:
        if ranked_inflow:
            st.markdown(
                f'<div class="insight-callout"><strong>{len(ranked_inflow)} Target Assets to Receive Fresh Inflow of USD {inflow_usd:,.0f}:</strong> '
                f'Allocation weighted by {alloc_desc}.</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                f'<div class="insight-callout"><strong>Cash Reserve Parking (USD {inflow_usd:,.0f} &rarr; T-Bills / CDI):</strong> '
                f'Zero portfolio assets passed buy-range gates ({alloc_desc}).</div>',
                unsafe_allow_html=True,
            )
        sp_c1, sp_c2 = st.columns(2)
        with sp_c1:
            render_kpi_card(
                "Hard Assets / Broker Split" if ranked_inflow else "Cash Parking (T-Bills / CDI)",
                f"USD {hard_total_usd:,.0f}" if ranked_inflow else f"USD {cash_park_usd:,.0f}",
                f"{(hard_total_usd / max(1.0, inflow_usd)) * 100:.1f}% of Inflow" if ranked_inflow else "100.0% Dry Powder Reserve",
                tone="blue" if ranked_inflow else "amber",
            )
        with sp_c2:
            render_kpi_card(
                "Crypto / Exchange Split",
                f"USD {crypto_total_usd:,.0f}",
                f"{(crypto_total_usd / max(1.0, inflow_usd)) * 100:.1f}% of Inflow",
                tone="purple",
            )

    if ranked_inflow:
        inflow_rows = [
            {
                "Ticker": r.asset_ticker,
                "Asset": r.asset_name,
                "Bucket": b_lbl,
                "Drift (pp)": f"{r.weight_drift_pp:+.2f}pp",
                "Current Metric": r.primary_indicator_current,
                "Advisory Status": "INFLOW ELIGIBLE" if r.shannon_inflow_eligible else "OVERRIDE DEPLOY",
                "Suggested Inflow (USD)": f"USD {amt:,.2f} ({share * 100:.1f}% of Inflow)",
            }
            for r, amt, share, b_lbl in ranked_inflow
            if amt > 0.01
        ]
        if cash_park_usd > 1.0:
            inflow_rows.append({
                "Ticker": "CASH-TBILL",
                "Asset": "US T-Bills / CDI Liquid Reserve",
                "Bucket": "Cash Reserve",
                "Drift (pp)": "0.00pp",
                "Current Metric": "Unallocated Bucket in Neutral/Prune Band",
                "Advisory Status": "CASH PARKING",
                "Suggested Inflow (USD)": f"USD {cash_park_usd:,.2f} ({(cash_park_usd / max(1.0, inflow_usd)) * 100:.1f}% of Inflow)",
            })
    else:
        inflow_rows = [{
            "Ticker": "CASH-TBILL",
            "Asset": "US T-Bills / CDI Liquid Reserve",
            "Bucket": "Cash Reserve",
            "Drift (pp)": "0.00pp",
            "Current Metric": "No portfolio holding in buy-range window",
            "Advisory Status": "CASH PARKING",
            "Suggested Inflow (USD)": f"USD {inflow_usd:,.2f} (100.0% of Inflow)",
        }]
    df_inflow = pd.DataFrame(inflow_rows)
    render_clean_table(df_inflow, badge_cols=["Advisory Status"])

    render_section_header(
        "2. Real Leverage Tracker (Any Broker / DeFi Venue) & Convex LTV Stress-Test",
        "Track all debt/margin facilities manually across any TradFi broker or DeFi protocol, combine with leveraged ETFs, and stress-test your LTV Hard-Cap",
    )
    lv1, lv2, lv3, lv4 = st.columns(4)
    with lv1:
        render_kpi_card(
            "Total Tracked Debt",
            f"USD {lev_summary['total_debt_usd']:,.0f}",
            f"{lev_summary['facilities_count']} active facility(ies) | Net Equity USD {lev_summary['net_equity_usd']:,.0f}",
            tone="blue",
        )
    with lv2:
        tone_real_ltv = "emerald" if lev_summary["real_global_ltv_pct"] <= 25.0 else "amber"
        render_kpi_card(
            "Real Global LTV",
            f"{lev_summary['real_global_ltv_pct']:.2f}%",
            f"Weighted Liq Threshold: {lev_summary['weighted_liq_ltv_pct']:.1f}%",
            tone=tone_real_ltv,
        )
    with lv3:
        render_kpi_card(
            "Blended Borrow Cost",
            f"{lev_summary['blended_borrow_rate_pct']:.2f}% p.a.",
            f"Est. Interest: USD {lev_summary['annual_interest_usd']:,.0f}/yr",
            tone="amber",
        )
    with lv4:
        render_kpi_card(
            "Effective Gross Exposure",
            f"{lev_summary['effective_gross_exposure_pct']:.1f}%",
            f"Incl. +{lev_summary['leveraged_etf_extra_pct']:.1f}% from Leveraged ETFs",
            tone="purple",
        )

    with st.expander("⚙️ Manage Active Debt / Leverage Facilities (Manual — Any Broker or DeFi Protocol)", expanded=False):
        active_custody_lev = st.session_state.get("custody_sync_preview") or st.session_state.get("custody_auto_sync_result")
        det_margin_usd = (
            float(getattr(active_custody_lev, "margin_debt_usd", 0.0) or 0.0)
            if (active_custody_lev and getattr(active_custody_lev, "ok", False))
            else 0.0
        )
        if det_margin_usd > 0.0:
            if st.button(f"🔗 Import Detected IBKR Margin Debt (USD {det_margin_usd:,.2f})", width="stretch", key="btn_import_ibkr_margin"):
                port_eng_live.upsert_leverage_liability(
                    name="IBKR Margin Cash Debit",
                    venue_type="Broker / TradFi",
                    collateral_bucket="Stocks / ETFs",
                    debt_usd=det_margin_usd,
                    annual_borrow_rate_pct=round(float(bundle.get("fed_funds_rate_pct", 4.25)) + 0.50, 2),
                    liquidation_ltv_pct=75.0,
                    notes="Auto-imported from IBKR negative endingCash",
                )
                st.rerun()

        if lev_summary["facilities"]:
            df_fac = pd.DataFrame([
                {
                    "Facility": f["name"],
                    "Venue Type": f["venue_type"],
                    "Collateral": f["collateral_bucket"],
                    "Debt (USD)": f"${float(f['debt_usd']):,.2f}",
                    "Borrow Rate": f"{float(f['annual_borrow_rate_pct']):.2f}%",
                    "Liq LTV": f"{float(f['liquidation_ltv_pct']):.1f}%",
                    "Notes": f.get("notes", ""),
                }
                for f in lev_summary["facilities"]
            ])
            render_clean_table(df_fac)

        lf_c1, lf_c2 = st.columns([2, 1])
        with lf_c1:
            with st.form("form_upsert_leverage", clear_on_submit=False):
                fc1, fc2, fc3 = st.columns(3)
                with fc1:
                    in_fac_name = st.text_input("Facility Name", value="Broker Margin / Crypto Loan")
                    in_fac_venue = st.selectbox("Venue Type", ["Broker / TradFi", "DeFi Protocol", "Private / Institutional Credit", "Other"])
                with fc2:
                    in_fac_collat = st.selectbox("Collateral Bucket", ["Portfolio-Wide", "Stocks / ETFs", "BTC Reserve", "Other Crypto"])
                    in_fac_debt = st.number_input("Debt Balance (USD)", min_value=0.0, max_value=50_000_000.0, value=0.0, step=1_000.0)
                with fc3:
                    in_fac_rate = st.number_input("Annual Borrow Rate (%)", min_value=0.0, max_value=100.0, value=5.0, step=0.25)
                    in_fac_liq = st.number_input("Liquidation LTV (%)", min_value=10.0, max_value=99.0, value=78.0, step=1.0)
                in_fac_notes = st.text_input("Notes (Optional)", value="")
                if st.form_submit_button("💾 Save / Update Debt Facility", width="stretch", type="primary"):
                    port_eng_live.upsert_leverage_liability(
                        name=in_fac_name,
                        venue_type=in_fac_venue,
                        collateral_bucket=in_fac_collat,
                        debt_usd=in_fac_debt,
                        annual_borrow_rate_pct=in_fac_rate,
                        liquidation_ltv_pct=in_fac_liq,
                        notes=in_fac_notes,
                    )
                    st.success(f"Saved debt facility '{in_fac_name}' to SQLite!")
                    st.rerun()
        with lf_c2:
            fac_names = [f["name"] for f in lev_summary["facilities"]]
            if fac_names:
                del_fac_name = st.selectbox("Select Facility to Remove", options=fac_names, key="sel_del_facility")
                if st.button("🗑️ Remove Selected Facility", width="stretch", key="btn_del_facility"):
                    port_eng_live.delete_leverage_liability(del_fac_name)
                    st.warning(f"Removed facility '{del_fac_name}'.")
                    st.rerun()
            else:
                st.caption("No active debt facilities tracked in SQLite yet. Add any broker margin, box spread, or DeFi loan on the left.")

    prm = risk_timing.performance_risk_metrics or {}
    ltv_panel = risk_timing.convex_ltv_panel or {}
    st.markdown(
        f'<div class="insight-callout">'
        f'<strong>Ex-Ante 252d Beta Risk &amp; Diversification Monitor (Portfolio/Risk Only — Never in Ke/WACC):</strong> '
        f'Portfolio 252d Beta vs SPY: <code>{float(prm.get("portfolio_beta_252d", 1.0)):.2f}x</code> | '
        f'Jensen\'s Alpha (α via SML): <code>{float(prm.get("jensens_alpha_pct", 0.0)):+.2f}%</code> | '
        f'Beta-Calibrated Tactical LTV Ceiling: <code>{float(ltv_panel.get("beta_adjusted_ltv_guidance_pct", 22.5)):.1f}%</code> (20%–25% Base) | '
        f'Diversification: {html.escape(str(prm.get("diversification_status", "10–25 Low-Corr Assets")))}'
        f'</div>',
        unsafe_allow_html=True,
    )
    s_col1, s_col2, s_col3 = st.columns(3)
    with s_col1:
        shock_eq_pct = st.slider("Simulated Shock on Stocks/ETFs (%)", min_value=-60, max_value=20, value=-25, step=5)
    with s_col2:
        shock_btc_pct = st.slider("Simulated Shock on Bitcoin (%)", min_value=-75, max_value=30, value=-40, step=5)
    with s_col3:
        sim_debt_pct = st.slider("Initial LTV Prior to Shock (%)", min_value=0, max_value=35, step=2, key="tab4_sim_ltv_pct")
        real_ltv_now = float(lev_summary["real_global_ltv_pct"])
        if real_ltv_now > 0.0 and abs(real_ltv_now - float(sim_debt_pct)) >= 0.5:
            if st.button(f"🔄 Use Real Tracked LTV ({real_ltv_now:.1f}%)", width="stretch", key="btn_use_real_ltv"):
                st.session_state["tab4_sim_ltv_pct"] = int(min(35, max(0, round(real_ltv_now))))
                st.rerun()

    collat_stocks_usd = capital_usd * (portfolio.ltv_eligible_stocks_weight_pct / 100.0)
    collat_btc_usd = capital_usd * (portfolio.ltv_eligible_btc_weight_pct / 100.0)
    sim_debt_usd = capital_usd * (sim_debt_pct / 100.0)
    stressed_collat_usd = (
        collat_stocks_usd * (1.0 + shock_eq_pct / 100.0)
        + collat_btc_usd * (1.0 + shock_btc_pct / 100.0)
    )
    stressed_portfolio_usd = (
        stressed_collat_usd
        + capital_usd * ((100.0 - portfolio.ltv_eligible_stocks_weight_pct - portfolio.ltv_eligible_btc_weight_pct) / 100.0) * (1.0 + shock_btc_pct / 100.0)
    )
    resulting_ltv_pct = (sim_debt_usd / max(1.0, stressed_portfolio_usd)) * 100.0 if sim_debt_usd > 0 else 0.0
    liq_threshold = float(lev_summary["weighted_liq_ltv_pct"]) / 100.0
    resulting_hf = (liq_threshold / max(0.01, (resulting_ltv_pct / 100.0))) if resulting_ltv_pct > 0 else 9.99

    l1, l2, l3, l4 = st.columns(4)
    with l1:
        render_kpi_card("Simulated Debt", f"USD {sim_debt_usd:,.0f}", f"Initial LTV: {sim_debt_pct}%", tone="blue")
    with l2:
        render_kpi_card("Post-Shock Portfolio", f"USD {stressed_portfolio_usd:,.0f}", f"Eq {shock_eq_pct}% | BTC {shock_btc_pct}%", tone="amber")
    with l3:
        tone_ltv = "emerald" if resulting_ltv_pct <= 35.0 else "amber"
        render_kpi_card("Post-Shock Resulting LTV", f"{resulting_ltv_pct:.1f}%", "Safety Hard-Cap: 50.0%", tone=tone_ltv)
    with l4:
        render_kpi_card("Estimated Health Factor", f"{min(9.99, resulting_hf):.2f}", "Liquidation only at HF = 1.00", tone="purple")

    render_section_header(
        "3. Background Morning Notifier (Master Switch — ON / OFF)",
        "Keep OFF while not actively investing; toggle ON when you want daily automated morning alerts",
    )
    notifier_eng = BackgroundNotifierEngine()
    notif_cfg = notifier_eng.load_config()

    n_col1, n_col2 = st.columns([1, 2])
    with n_col1:
        enabled_now = st.toggle(
            "🔔 Enable Morning Background Notifier (ON / OFF)",
            value=bool(notif_cfg.enabled),
            help="When turned OFF, no external alerts are dispatched.",
        )
        channel_choice = st.radio(
            "Delivery Channel",
            ["Telegram", "Discord"],
            index=0 if notif_cfg.channel_type != "Discord" else 1,
            horizontal=True,
            key="notif_channel_radio",
        )
        sched_time = st.text_input("Daily Scan Time (HH:MM — 24h)", value=notif_cfg.schedule_time_hhmm)
        tg_token = st.text_input("Telegram Bot Token (Optional — fill when ready)", value=notif_cfg.telegram_bot_token, type="password")
        tg_chat = st.text_input("Telegram Chat ID (Optional)", value=notif_cfg.telegram_chat_id)
        dc_hook = st.text_input("Discord Webhook URL (Optional)", value=notif_cfg.discord_webhook_url, type="password")
        enable_ai_briefing_now = st.toggle(
            "✨ Enable AI News Search (Macro + Portfolio) & Executive Briefing",
            value=bool(notif_cfg.enable_ai_briefing),
            disabled=not gemini_ready,
            help=(
                "Researches last-24h Global Macro, Market & Portfolio breaking news via Gemini Google Search (deduplicated & cached 12h) and summarizes alerts before dispatching."
                if gemini_ready
                else "Configure GEMINI_API_KEY in .env to enable AI live news research & briefing interpretation."
            ),
        )
        with st.expander("🎯 Conditional Trigger Thresholds", expanded=False):
            tr_vix = st.number_input("VIX Fear Trigger (>=)", min_value=15.0, max_value=80.0, value=float(getattr(notif_cfg, "vix_alert_threshold", 30.0)), step=1.0)
            tr_drift = st.number_input("Portfolio Weight Drift Trigger (pp >=)", min_value=0.5, max_value=20.0, value=float(getattr(notif_cfg, "drift_alert_threshold_pp", 3.0)), step=0.5)
            tr_nupl = st.number_input("BTC NUPL Accumulation Trigger (<=)", min_value=-0.5, max_value=0.6, value=float(getattr(notif_cfg, "btc_nupl_buy_threshold", 0.0)), step=0.05)
            tr_dcf = st.number_input("Equity DCF Upside Trigger (% >=)", min_value=5.0, max_value=100.0, value=float(getattr(notif_cfg, "dcf_upside_alert_pct", 12.0)), step=1.0)

        if st.button("💾 Save Notifier Settings (ON/OFF)", width="stretch", type="primary"):
            ok_hhmm, norm_hhmm = normalize_and_validate_hhmm(sched_time)
            if not ok_hhmm:
                st.error(norm_hhmm)
            else:
                notif_cfg.enabled = enabled_now
                notif_cfg.channel_type = channel_choice
                notif_cfg.schedule_time_hhmm = norm_hhmm
                notif_cfg.telegram_bot_token = tg_token
                notif_cfg.telegram_chat_id = tg_chat
                notif_cfg.discord_webhook_url = dc_hook
                notif_cfg.enable_ai_briefing = bool(enable_ai_briefing_now)
                notif_cfg.vix_alert_threshold = float(tr_vix)
                notif_cfg.drift_alert_threshold_pp = float(tr_drift)
                notif_cfg.btc_nupl_buy_threshold = float(tr_nupl)
                notif_cfg.dcf_upside_alert_pct = float(tr_dcf)
                notifier_eng.save_config(notif_cfg)
                st.success(f"Notifier state saved ({channel_choice} @ {norm_hhmm}): {'ENABLED (ON)' if enabled_now else 'DISABLED (OFF — Silent Mode)'}!")
                st.rerun()

        nb1, nb2 = st.columns(2)
        with nb1:
            preview_clicked = st.button("👁️ Preview Briefing", width="stretch", key="btn_preview_briefing")
        with nb2:
            test_send_clicked = st.button("📤 Send Test Alert Now", width="stretch", key="btn_send_test_alert")

        if preview_clicked or test_send_clicked:
            notif_preview_cfg = notifier_eng.load_settings()
            notif_preview_cfg.channel_type = channel_choice
            notif_preview_cfg.telegram_bot_token = tg_token
            notif_preview_cfg.telegram_chat_id = tg_chat
            notif_preview_cfg.discord_webhook_url = dc_hook
            notif_preview_cfg.vix_alert_threshold = float(tr_vix)
            notif_preview_cfg.drift_alert_threshold_pp = float(tr_drift)
            notif_preview_cfg.btc_nupl_buy_threshold = float(tr_nupl)
            notif_preview_cfg.dcf_upside_alert_pct = float(tr_dcf)
            with st.spinner("Building morning briefing payload..."):
                preview_res = notifier_eng.build_morning_briefing_payload(
                    macro=macro,
                    portfolio=portfolio,
                    equities=equities,
                    cryptos=cryptos,
                    micro_events=bundle["micro_events"],
                    risk_timing=risk_timing,
                    use_ai=bool(enable_ai_briefing_now and gemini_ready),
                    settings_override=notif_preview_cfg,
                )
            st.session_state["notifier_preview"] = preview_res
            if test_send_clicked:
                ok_send, send_msg = notifier_eng.dispatch_notification(
                    preview_res.get("formatted_message", ""),
                    notif_preview_cfg,
                    sent_news_hashes=preview_res.get("news_hashes"),
                )
                if ok_send:
                    st.success(send_msg)
                else:
                    st.warning(send_msg)

    with n_col2:
        status_badge = "ENABLED (ON — Active Monitoring)" if notif_cfg.enabled else "DISABLED (OFF — Silent Mode / Pre-Investment)"
        news_cache_meta = notifier_eng._load_news_cache()
        seen_cnt = len(news_cache_meta.get("seen_hashes") or {})
        daily_ts = (news_cache_meta.get("daily_search") or {}).get("timestamp")
        last_scan_str = (
            datetime.datetime.fromtimestamp(float(daily_ts)).strftime("%Y-%m-%d %H:%M")
            if daily_ts
            else "Not scanned yet"
        )
        st.markdown(
            (
                '<div class="insight-callout">'
                f"<strong>Current Master Switch Status:</strong> <code>{status_badge}</code><br>"
                f"<strong>Schedule &amp; Radar Telemetry:</strong> Daily at <code>{html.escape(notif_cfg.schedule_time_hhmm)}</code> via <code>{html.escape(notif_cfg.channel_type)}</code> | "
                f"AI News Radar: <code>{'ON (Macro + Portfolio 12h cache)' if notif_cfg.enable_ai_briefing else 'OFF'}</code> | "
                f"Last Scan: <code>{last_scan_str}</code> | 7d Deduplicated Headlines: <code>{seen_cnt}</code><br>"
                f"<strong>Armed Thresholds:</strong> VIX &ge; <code>{notif_cfg.vix_alert_threshold:.0f}</code> | Drift &ge; <code>{notif_cfg.drift_alert_threshold_pp:.1f}pp</code> | "
                f"BTC NUPL &le; <code>{notif_cfg.btc_nupl_buy_threshold:.2f}</code> | DCF Upside &ge; <code>{notif_cfg.dcf_upside_alert_pct:.0f}%</code><br>"
                "• Credentials remain private in local config; as long as this switch is <strong>OFF</strong>, zero external alerts are sent and all reporting runs on-demand via Tab 1 (<code>.PDF</code>)."
                "</div>"
            ),
            unsafe_allow_html=True,
        )
        if "notifier_preview" in st.session_state and st.session_state["notifier_preview"]:
            prev = st.session_state["notifier_preview"]
            with st.expander(
                f"📨 Briefing Preview ({prev.get('alerts_count', 0)} signals | AI Enhanced: {'YES' if prev.get('ai_enhanced') else 'NO'})",
                expanded=True,
            ):
                st.markdown(prev.get("formatted_message", ""))
