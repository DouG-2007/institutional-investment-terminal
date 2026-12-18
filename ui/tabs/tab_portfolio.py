"""Tab 2: Dynamic Portfolio Manager (Custody Sync + Persistent SQLite CRUD)."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

import pandas as pd
import streamlit as st

from core.portfolio_engine import PortfolioEngine, PortfolioOverviewBundle
from ui.components import (
    first_finite,
    fmt_num,
    fmt_pct,
    fmt_usd,
    render_allocation_split_bar,
    render_clean_table,
    render_section_header,
)


def _safe_editor_float(val: Any, default: float = 0.0) -> float:
    """Safely converts data_editor cell values (including None / NaN) into finite floats."""
    if val is None or pd.isna(val):
        return default
    parsed = first_finite(val)
    return parsed if parsed is not None else default

TAB2_CLASS_OPTIONS: List[str] = ["Stock", "ETF", "Crypto", "Altcoin"]
TAB2_SECTOR_OPTIONS: List[str] = [
    "High-Growth Tech & AI Infra",
    "Big Tech Cash Cow / Monopoly",
    "Global Bank / Financial Institution",
    "Defensive Retail (SSS)",
    "Cyclical / Defense / Industrial",
    "Index ETF (S&P 500 / Nasdaq / Sector)",
    "2x Leveraged ETF (QLD)",
    "Bitcoin Sovereign PoW Reserve",
    "Smart Contract Layer-1 (ETH/SOL)",
    "DeFi Blue-Chip / Real Yield (PENDLE/MKR/UNI)",
    "Oracle / Interoperability (LINK)",
]


def _map_db_asset_to_ui_defaults(asset_row: Dict[str, Any]) -> Tuple[str, str]:
    """Maps persisted SQLite category & sector_vertical back to Tab 2 editor dropdowns."""
    tk = str(asset_row.get("ticker", "")).upper()
    cat = str(asset_row.get("category", "")).lower()
    vert = str(asset_row.get("sector_vertical", "")).upper()

    if "etf" in cat or vert.startswith("ETF"):
        sec = (
            "2x Leveraged ETF (QLD)"
            if ("leverag" in cat or "LEVERAGED" in vert or tk == "QLD")
            else "Index ETF (S&P 500 / Nasdaq / Sector)"
        )
        return "ETF", sec
    if "btc" in cat or vert == "CRYPTO_SOV" or tk == "BTC-USD":
        return "Crypto", "Bitcoin Sovereign PoW Reserve"
    if "crypto" in cat or vert.startswith("CRYPTO"):
        if "DEFI" in vert or any(k in tk for k in ("AAVE", "PENDLE", "MKR", "UNI")):
            return "Altcoin", "DeFi Blue-Chip / Real Yield (PENDLE/MKR/UNI)"
        if "ORACLE" in vert or "LINK" in tk:
            return "Altcoin", "Oracle / Interoperability (LINK)"
        return "Crypto", "Smart Contract Layer-1 (ETH/SOL)"
    if vert == "FINANCIAL_BANK" or "financial" in cat:
        return "Stock", "Global Bank / Financial Institution"
    if vert in ("TECH_CASH_COW", "FINANCIAL_TOLLBOOTH"):
        return "Stock", "Big Tech Cash Cow / Monopoly"
    if vert == "RETAIL" or "retail" in cat:
        return "Stock", "Defensive Retail (SSS)"
    if vert == "CYCLICAL" or "cyclical" in cat:
        return "Stock", "Cyclical / Defense / Industrial"
    return "Stock", "High-Growth Tech & AI Infra"


def render_tab_portfolio(
    *,
    port_eng_live: PortfolioEngine,
    portfolio: PortfolioOverviewBundle,
    db_assets_live: List[Dict[str, Any]],
) -> None:
    """Renders Tab 2: Custody Auto-Sync, Reconciliation, Single-Asset Pre-Fill CRUD, and Bulk Editor."""
    render_section_header(
        "Dynamic Portfolio Manager (Persistent SQLite CRUD)",
        "Add, edit, or remove portfolio assets; every change automatically recalculates the 360° Master Report (.PDF)",
    )

    is_100 = getattr(portfolio, "is_weight_valid_100", getattr(portfolio, "weight_sum_is_valid_100", True))
    render_allocation_split_bar(
        hard_pct=portfolio.total_hard_assets_pct,
        crypto_pct=portfolio.total_crypto_pct,
        target_sum_pct=portfolio.target_weight_sum_pct,
        is_valid_100=is_100,
        validation_msg=portfolio.weight_validation_message,
    )
    fallback_pos = [
        f"{p.ticker} ({getattr(p, 'price_source', 'UNAVAILABLE')})"
        for p in portfolio.positions
        if getattr(p, "price_source", "LIVE_QUOTE") in ("AVG_COST_FALLBACK", "UNAVAILABLE")
    ]
    if fallback_pos:
        st.info(
            "ℹ️ **Spot Quote Diagnostics:** Live quote unavailable for "
            + ", ".join(fallback_pos)
            + " — valued at cost basis (`AVG_COST_FALLBACK`) or marked `UNAVAILABLE` without synthetic spot prices."
        )

    with st.expander("🔗 Auto-Sync from IBKR & Binance (Read-Only Custody Import — Eliminates Manual Entry)", expanded=False):
        st.caption(
            "Connect read-only Interactive Brokers (Flex Web Service or Activity XML) and/or Binance Spot "
            "API keys to automatically import tickers, asset classes, sector verticals, average cost basis, "
            "and portfolio weights into SQLite. When keys are saved in `.env`, the terminal auto-syncs on "
            "startup and on `Refresh All Data` (zero Gemini API usage) while preserving zeroed-out positions "
            "in SQLite for future re-accumulation."
        )
        sync_c1, sync_c2 = st.columns(2)
        with sync_c1:
            st.markdown("**🏦 Interactive Brokers (IBKR Flex Read-Only)**")
            ibkr_tok = st.text_input(
                "IBKR Flex Token",
                value=os.getenv("IBKR_FLEX_TOKEN", ""),
                type="password",
                key="ibkr_flex_token_input",
            )
            ibkr_qid = st.text_input(
                "IBKR Flex Query ID",
                value=os.getenv("IBKR_FLEX_QUERY_ID", ""),
                key="ibkr_flex_qid_input",
            )
            ibkr_xml_file = st.file_uploader(
                "Or Upload IBKR Activity Flex XML (.xml)",
                type=["xml"],
                key="ibkr_xml_uploader",
            )
        with sync_c2:
            st.markdown("**🪙 Binance Spot (Read-Only API Key)**")
            bn_key = st.text_input(
                "Binance API Key (Enable Reading only)",
                value=os.getenv("BINANCE_API_KEY", ""),
                type="password",
                key="binance_api_key_input",
            )
            bn_sec = st.text_input(
                "Binance API Secret",
                value=os.getenv("BINANCE_API_SECRET", ""),
                type="password",
                key="binance_api_secret_input",
            )
            bn_cost_basis = st.checkbox(
                "Estimate Avg Buy Price from Trade History (myTrades)",
                value=True,
                key="binance_cost_basis_chk",
            )
            min_dust_usd = st.number_input(
                "Ignore Dust Positions Below (USD)",
                min_value=1.0,
                max_value=500.0,
                value=10.0,
                step=5.0,
                key="custody_min_dust_input",
            )

        if st.button("🔄 Fetch Live Positions from IBKR / Binance (Preview)", width="stretch", key="btn_fetch_custody"):
            from core.custody_sync_engine import (
                combine_custody_results,
                fetch_binance_spot_positions,
                fetch_ibkr_flex_positions,
                parse_ibkr_flex_xml,
            )

            sync_results = []
            with st.spinner("Fetching read-only positions from configured brokers..."):
                if ibkr_xml_file is not None:
                    xml_str = ibkr_xml_file.getvalue().decode("utf-8", errors="ignore")
                    sync_results.append(parse_ibkr_flex_xml(xml_str, min_dust_usd=float(min_dust_usd)))
                elif ibkr_tok.strip() and ibkr_qid.strip():
                    sync_results.append(
                        fetch_ibkr_flex_positions(ibkr_tok.strip(), ibkr_qid.strip(), min_dust_usd=float(min_dust_usd))
                    )
                if bn_key.strip() and bn_sec.strip():
                    sync_results.append(
                        fetch_binance_spot_positions(
                            bn_key.strip(),
                            bn_sec.strip(),
                            min_dust_usd=float(min_dust_usd),
                            include_trade_cost_basis=bool(bn_cost_basis),
                        )
                    )

            if not sync_results:
                st.warning("Provide IBKR Flex credentials/XML or Binance Read-Only API keys above first.")
            else:
                combined_sync = combine_custody_results(sync_results)
                st.session_state["custody_sync_preview"] = combined_sync
                for res in sync_results:
                    if not res.ok and res.error_message:
                        st.error(res.error_message)

        preview_sync = st.session_state.get("custody_sync_preview")
        if preview_sync is not None and getattr(preview_sync, "ok", False) and preview_sync.positions:
            st.success(
                f"Synced {len(preview_sync.positions)} positions ({preview_sync.source_summary}) — "
                f"Total Invested NAV: USD {preview_sync.total_nav_usd:,.2f} | "
                f"Stablecoins/Cash: USD {preview_sync.stablecoin_cash_usd:,.2f}"
            )
            for w_msg in preview_sync.warnings:
                st.caption(f"⚠️ {w_msg}")

            df_sync_prev = pd.DataFrame([
                {
                    "Ticker": p.ticker,
                    "Source": p.source,
                    "Qty": fmt_num(p.quantity, 4) if first_finite(p.quantity) is not None else "N/A",
                    "Market Value (USD)": fmt_usd(p.market_value_usd, 2),
                    "Avg Buy (USD)": fmt_usd(p.avg_buy_price_usd, compact_g=True),
                    "Actual Weight": fmt_pct(p.actual_weight_pct, 2),
                    "Auto-Class": p.asset_class_ui,
                    "Sector Vertical": p.sector_ui,
                    "LTV Collateral": "YES" if p.ltv_turbo_eligible else "NO",
                }
                for p in preview_sync.positions
            ])
            render_clean_table(df_sync_prev, badge_cols=["LTV Collateral"])

            sync_mode_ui = st.radio(
                "SQLite Sync Mode",
                [
                    "Merge & Preserve Existing Target Weights (Update Avg Cost + Add New Holdings)",
                    "Replace Portfolio with Synced Custody Holdings (Use Actual Weights = 100%)",
                ],
                index=0,
                key="custody_sync_mode_radio",
            )
            if st.button("✅ Apply Synced Holdings to SQLite", type="primary", width="stretch", key="btn_apply_custody"):
                from core.custody_sync_engine import apply_synced_positions_to_sqlite

                mode_key = (
                    "merge_preserve_targets"
                    if sync_mode_ui.startswith("Merge")
                    else "replace_with_actual_weights"
                )
                up_cnt, rm_cnt = apply_synced_positions_to_sqlite(
                    port_eng_live,
                    preview_sync.positions,
                    sync_mode=mode_key,
                    normalize_to_100=True,
                )
                st.cache_data.clear()
                st.session_state["refresh_token"] += 1
                st.success(f"Synced {up_cnt} positions into SQLite ({rm_cnt} removed) and normalized weights to 100.00%!")
                st.rerun()

    active_custody = st.session_state.get("custody_sync_preview") or st.session_state.get("custody_auto_sync_result")
    if active_custody is not None and getattr(active_custody, "ok", False) and getattr(active_custody, "positions", None):
        from core.custody_sync_engine import build_custody_reconciliation

        rec = build_custody_reconciliation(active_custody, port_eng_live.get_all_assets_from_db())
        with st.expander(
            f"📊 Custody vs. SQLite Reconciliation ({active_custody.source_summary}) — "
            f"{rec['zeroed_count']} Zeroed/Rebuy | Free Cash: USD {rec['free_cash_usd']:,.0f}",
            expanded=False,
        ):
            rc1, rc2, rc3, rc4 = st.columns(4)
            rc1.metric("Synced Invested NAV", f"USD {rec['synced_nav_usd']:,.0f}")
            rc2.metric("Free Cash / Stablecoins", f"USD {rec['free_cash_usd']:,.0f}")
            rc3.metric("LTV-Eligible Collateral", f"USD {rec['ltv_collateral_usd']:,.0f}")
            rc4.metric("Zeroed / New Assets", f"{rec['zeroed_count']} / {rec['new_in_custody_count']}")
            df_rec = pd.DataFrame([
                {
                    "Ticker": r["Ticker"],
                    "Source": r["Custody Source"],
                    "Custody Value (USD)": fmt_usd(r.get("Custody Value (USD)"), 2),
                    "Custody Weight": fmt_pct(r.get("Custody Weight (%)"), 2),
                    "SQLite Target": fmt_pct(r.get("SQLite Target (%)"), 2),
                    "Drift (pp)": f"{fmt_num(r.get('Drift (pp)'), 2, signed=True)}pp" if first_finite(r.get("Drift (pp)")) is not None else "N/A",
                    "LTV": r["LTV Collateral"],
                    "Status": r["Reconciliation Status"],
                }
                for r in rec["rows"]
            ])
            render_clean_table(df_rec, badge_cols=["Status", "LTV"])

    col_crud1, col_crud2 = st.columns([2, 1])
    with col_crud1:
        db_asset_map = {str(r["ticker"]).upper(): r for r in db_assets_live}
        load_options = ["➕ New Custom Asset"] + [f"{r['ticker']} — {r['name']}" for r in db_assets_live]
        load_choice = st.selectbox(
            "Pre-fill Editor from Existing SQLite Asset (or Create New)",
            options=load_options,
            index=0,
            key="crud_load_selector",
        )
        if st.session_state.get("_last_crud_load_selector") != load_choice:
            st.session_state["_last_crud_load_selector"] = load_choice
            if load_choice != "➕ New Custom Asset":
                sel_tk = load_choice.split(" — ", 1)[0].strip().upper()
                row_sel = db_asset_map.get(sel_tk)
                if row_sel:
                    ui_cls, ui_sec = _map_db_asset_to_ui_defaults(row_sel)
                    st.session_state["crud_ticker"] = row_sel["ticker"]
                    st.session_state["crud_name"] = row_sel["name"]
                    st.session_state["crud_class"] = ui_cls
                    st.session_state["crud_sector"] = ui_sec
                    w_val = _safe_editor_float(row_sel.get("target_weight_pct"), 2.5)
                    avg_val = _safe_editor_float(row_sel.get("avg_buy_price"), 0.0)
                    st.session_state["crud_weight"] = float(max(0.10, min(50.0, w_val if w_val > 0 else 2.5)))
                    st.session_state["crud_avg_px"] = float(min(10_000_000.0, max(0.0, avg_val)))
                    st.session_state["crud_ltv"] = bool(row_sel["ltv_turbo_eligible"])
                    st.session_state["crud_role"] = row_sel.get("role_description") or ""
            else:
                st.session_state["crud_ticker"] = ""
                st.session_state["crud_name"] = ""
                st.session_state["crud_class"] = "Stock"
                st.session_state["crud_sector"] = TAB2_SECTOR_OPTIONS[0]
                st.session_state["crud_weight"] = 2.50
                st.session_state["crud_avg_px"] = 0.0
                st.session_state["crud_ltv"] = True
                st.session_state["crud_role"] = ""

        if "crud_class" not in st.session_state or st.session_state["crud_class"] not in TAB2_CLASS_OPTIONS:
            st.session_state["crud_class"] = TAB2_CLASS_OPTIONS[0]
        if "crud_sector" not in st.session_state or st.session_state["crud_sector"] not in TAB2_SECTOR_OPTIONS:
            st.session_state["crud_sector"] = TAB2_SECTOR_OPTIONS[0]

        with st.form("form_upsert_asset", clear_on_submit=False):
            st.markdown("##### ➕ Add New Asset or Edit Existing Asset")
            f1, f2, f3 = st.columns(3)
            with f1:
                in_ticker = st.text_input("Official Ticker (e.g., NVDA, COST, BTC-USD)", key="crud_ticker", placeholder="e.g., ASML or BTC-USD")
                in_name = st.text_input("Company / Protocol / ETF Name", key="crud_name", placeholder="e.g., ASML Holding N.V.")
            with f2:
                in_class = st.selectbox("Asset Class", TAB2_CLASS_OPTIONS, key="crud_class")
                in_sector = st.selectbox("Framework Sector Vertical", TAB2_SECTOR_OPTIONS, key="crud_sector")
            with f3:
                in_weight = st.number_input("Target Portfolio Weight (%)", min_value=0.10, max_value=50.0, step=0.25, key="crud_weight")
                in_avg_px = st.number_input("Average Purchase Price (USD)", min_value=0.0, max_value=10_000_000.0, step=1.0, key="crud_avg_px")
                in_ltv = st.checkbox("Eligible as LTV Turbo Collateral?", key="crud_ltv")

            in_role = st.text_input(
                "Structural Portfolio Role",
                key="crud_role",
                placeholder="Concise structural moat & portfolio role description...",
            )
            if st.form_submit_button("💾 Save / Update Asset in SQLite", width="stretch", type="primary"):
                if not in_ticker.strip():
                    st.error("Please enter a valid ticker symbol before saving.")
                else:
                    port_eng_live.upsert_asset(
                        ticker=in_ticker,
                        name=in_name.strip() or in_ticker.strip().upper(),
                        asset_class_ui=in_class,
                        sector_ui=in_sector,
                        target_weight_pct=in_weight,
                        avg_buy_price=in_avg_px,
                        ltv_turbo_eligible=in_ltv,
                        role_description=in_role,
                    )
                    st.cache_data.clear()
                    st.session_state["refresh_token"] += 1
                    st.success(f"Asset {in_ticker.upper()} successfully saved in SQLite!")
                    st.rerun()

    with col_crud2:
        st.markdown("##### 🗑️ Remove Asset or Normalize to 100%")
        all_tks = [p.ticker for p in portfolio.positions]
        del_tk = st.selectbox(
            "Select Asset to Remove",
            options=all_tks,
            key="pm_del_asset_tk",
            disabled=not bool(all_tks),
        )
        if st.button("🗑️ Remove Selected Asset", width="stretch", key="btn_pm_del_asset", disabled=not bool(all_tks)):
            if del_tk:
                port_eng_live.delete_asset(del_tk)
                st.cache_data.clear()
                st.session_state["refresh_token"] += 1
                st.warning(f"Asset {del_tk} removed from portfolio.")
                st.rerun()

        st.markdown("<hr style='border-color:#334155;'>", unsafe_allow_html=True)
        st.caption("If the sum of target weights differs from 100.00%, click below to rescale proportionally:")
        if st.button("⚖️ Normalize Weights Automatically to 100.00%", width="stretch", key="btn_pm_normalize_weights"):
            port_eng_live.normalize_weights_to_100()
            st.cache_data.clear()
            st.session_state["refresh_token"] += 1
            st.success("Weights normalized exactly to 100.00%!")
            st.rerun()

    render_section_header(
        f"Bulk Target & Cost-Basis Editor ({len(portfolio.positions)} Holdings in SQLite)",
        "Adjust all target weights (%), average purchase prices (USD), and LTV eligibility in one place; full Look-Through, Drift, Valuation & Risk telemetry reside in Tab 1 (.PDF)",
    )
    custody_actual_map: Dict[str, float] = {}
    active_custody_tab2 = st.session_state.get("custody_sync_preview") or st.session_state.get("custody_auto_sync_result")
    if active_custody_tab2 is not None and getattr(active_custody_tab2, "ok", False):
        custody_actual_map = {
            cp.ticker.upper(): float(cp.actual_weight_pct)
            for cp in (getattr(active_custody_tab2, "positions", None) or [])
        }

    df_cfg_edit = pd.DataFrame([
        {
            "Ticker": p.ticker,
            "Asset": p.name,
            "Category": p.category,
            "Actual (%)": round(custody_actual_map.get(p.ticker.upper(), p.current_weight_pct), 2),
            "Target Weight (%)": round(float(p.target_weight_pct), 2),
            "Avg Buy Price (USD)": round(float(p.avg_buy_price_usd), 4),
            "LTV Collateral": bool(p.ltv_turbo_eligible),
        }
        for p in portfolio.positions
    ])
    edited_df = st.data_editor(
        df_cfg_edit,
        key="tab2_bulk_target_editor",
        hide_index=True,
        width="stretch",
        disabled=["Ticker", "Asset", "Category", "Actual (%)"],
        column_config={
            "Actual (%)": st.column_config.NumberColumn("Actual (%)", format="%.2f%%"),
            "Target Weight (%)": st.column_config.NumberColumn("Target Weight (%)", min_value=0.0, max_value=100.0, step=0.25, format="%.2f%%"),
            "Avg Buy Price (USD)": st.column_config.NumberColumn("Avg Buy Price (USD)", min_value=0.0, step=0.5, format="$%.2f"),
            "LTV Collateral": st.column_config.CheckboxColumn("LTV Collateral"),
        },
    )
    if not edited_df.empty:
        is_cr_mask = edited_df["Category"].astype(str).str.contains("Crypto", case=False, na=False)
        ed_crypto_sum = round(float(edited_df.loc[is_cr_mask, "Target Weight (%)"].sum()), 2)
        ed_hard_sum = round(float(edited_df.loc[~is_cr_mask, "Target Weight (%)"].sum()), 2)
        ed_total_sum = round(ed_crypto_sum + ed_hard_sum, 2)
        m_b1, m_b2, m_b3 = st.columns(3)
        m_b1.metric("Edited Hard Assets Target", f"{ed_hard_sum:.2f}%")
        m_b2.metric("Edited Crypto Target", f"{ed_crypto_sum:.2f}%")
        m_b3.metric("Total Edited Target Sum", f"{ed_total_sum:.2f}%", delta=f"{ed_total_sum - 100.0:+.2f}% vs 100%")

        b_save1, b_save2 = st.columns(2)
        with b_save1:
            if st.button("💾 Save All Edited Targets", width="stretch", type="primary", key="btn_bulk_save_targets"):
                updates_payload = [
                    {
                        "ticker": row["Ticker"],
                        "target_weight_pct": _safe_editor_float(row["Target Weight (%)"], 0.0),
                        "avg_buy_price": _safe_editor_float(row["Avg Buy Price (USD)"], 0.0),
                        "ltv_turbo_eligible": False if pd.isna(row["LTV Collateral"]) else bool(row["LTV Collateral"]),
                    }
                    for _, row in edited_df.iterrows()
                ]
                cnt_up = port_eng_live.bulk_update_targets(updates_payload, normalize_to_100=False)
                st.cache_data.clear()
                st.session_state["refresh_token"] += 1
                st.success(f"Saved {cnt_up} portfolio targets to SQLite!")
                st.rerun()
        with b_save2:
            if st.button("⚖️ Save & Auto-Normalize to 100.00%", width="stretch", key="btn_bulk_save_norm"):
                updates_payload = [
                    {
                        "ticker": row["Ticker"],
                        "target_weight_pct": _safe_editor_float(row["Target Weight (%)"], 0.0),
                        "avg_buy_price": _safe_editor_float(row["Avg Buy Price (USD)"], 0.0),
                        "ltv_turbo_eligible": False if pd.isna(row["LTV Collateral"]) else bool(row["LTV Collateral"]),
                    }
                    for _, row in edited_df.iterrows()
                ]
                cnt_up = port_eng_live.bulk_update_targets(updates_payload, normalize_to_100=True)
                st.cache_data.clear()
                st.session_state["refresh_token"] += 1
                st.success(f"Saved {cnt_up} holdings and normalized target weights to 100.00%!")
                st.rerun()
