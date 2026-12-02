"""Reusable institutional HTML/CSS presentation components for the Streamlit workspace."""

from __future__ import annotations

import html
from typing import Any, List, Optional, Tuple

import pandas as pd
import streamlit as st


def _classify_badge(val_str: str) -> str:
    s = val_str.lower()
    if any(
        k in s
        for k in [
            "ótimo", "ouro", "aprovado", "positivo", "boa", "segura", "sim",
            "sweet spot", "baixo", "100%", "blindada", "great", "optimal",
            "gold", "approved", "positive", "safe", "yes", "low", "shielded",
            "eligible", "buy reference", "passed",
        ]
    ):
        return "green"
    if any(
        k in s
        for k in [
            "ruim", "reprovado", "alerta", "crise", "recessão", "negativo",
            "cuidado", "veto", "alto risco", "bad", "rejected", "failed",
            "warning", "crisis", "recession", "negative", "caution",
            "high risk", "blocked", "prune", "no", "não",
        ]
    ):
        return "red"
    if any(
        k in s
        for k in [
            "neutro", "ok", "misto", "moderado", "aguardar",
            "neutral", "mixed", "moderate", "hold", "monitor", "quality watchlist", "radar",
        ]
    ):
        return "amber"
    return "blue"


def render_clean_table(df: pd.DataFrame, badge_cols: Optional[List[str]] = None) -> None:
    """Renders clean HTML table with legible typography and status badges."""
    badge_cols = badge_cols or []
    headers_html = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    rows_html = []
    for _, row in df.iterrows():
        cells = []
        for idx, col in enumerate(df.columns):
            raw_val = "" if pd.isna(row[col]) else str(row[col])
            esc_val = html.escape(raw_val)
            if col in badge_cols and len(raw_val) <= 64:
                b_cls = _classify_badge(raw_val)
                cells.append(f'<td><span class="st-badge {b_cls}">{esc_val}</span></td>')
            elif idx == 0 and len(raw_val) <= 18:
                cells.append(f'<td><span class="st-badge blue">{esc_val}</span></td>')
            else:
                cells.append(f"<td>{esc_val}</td>")
        rows_html.append(f"<tr>{''.join(cells)}</tr>")
    st.markdown(
        f'<div class="inst-table-wrap"><table class="inst-html-table">'
        f"<thead><tr>{headers_html}</tr></thead>"
        f"<tbody>{''.join(rows_html)}</tbody></table></div>",
        unsafe_allow_html=True,
    )


def render_kpi_card(title: str, value: str, subtitle: str, tone: str = "blue") -> None:
    """Renders an institutional top-accented KPI metric card."""
    st.markdown(
        (
            f'<div class="kpi-card {html.escape(tone)}">'
            f'<div class="kpi-title">{html.escape(title)}</div>'
            f'<div class="kpi-value">{html.escape(value)}</div>'
            f'<div class="kpi-sub">{html.escape(subtitle)}</div>'
            f"</div>"
        ),
        unsafe_allow_html=True,
    )


def render_section_header(title: str, subtitle: str = "") -> None:
    """Renders an accented section divider header."""
    sub_html = f"<span>{html.escape(subtitle)}</span>" if subtitle else ""
    st.markdown(
        f'<div class="section-header"><h3>{html.escape(title)}</h3>{sub_html}</div>',
        unsafe_allow_html=True,
    )


def render_allocation_split_bar(
    hard_pct: float,
    crypto_pct: float,
    target_sum_pct: float = 100.0,
    is_valid_100: bool = True,
    gross_exposure_pct: Optional[float] = None,
    validation_msg: str = "",
) -> None:
    """Renders a sleek segmented allocation bar showing Hard Assets vs. Crypto & target sum status."""
    tot = max(0.01, float(hard_pct) + float(crypto_pct))
    hard_w = min(100.0, max(0.0, (float(hard_pct) / tot) * 100.0))
    crypto_w = max(0.0, 100.0 - hard_w)
    status_col = "#10B981" if is_valid_100 else "#F59E0B"
    gross_chip = (
        f'<span>Effective Gross Exposure: <strong style="color:#E2E8F0;">{gross_exposure_pct:.1f}%</strong></span>'
        if gross_exposure_pct is not None
        else ""
    )
    val_note = f" — {html.escape(validation_msg)}" if validation_msg else ""

    st.markdown(
        (
            '<div class="alloc-bar-card">'
            '<div class="alloc-bar-header">'
            "<span>"
            f'<strong style="color:#60A5FA;">Hard Assets {hard_pct:.1f}%</strong>'
            "&nbsp;|&nbsp;"
            f'<strong style="color:#C084FC;">Crypto {crypto_pct:.1f}%</strong>'
            "</span>"
            f"{gross_chip}"
            f'<span style="color:{status_col}; font-family:\'JetBrains Mono\', monospace;">'
            f"Target Sum: <strong>{target_sum_pct:.2f}%</strong>{val_note}"
            "</span>"
            "</div>"
            '<div class="alloc-bar-track">'
            f'<div class="alloc-seg-hard" style="width:{hard_w:.2f}%;"></div>'
            f'<div class="alloc-seg-crypto" style="width:{crypto_w:.2f}%;"></div>'
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def _render_kv_panel(title: str, rows: List[Tuple[str, str]]) -> str:
    items = "".join(
        f'<div class="dd-kv-row"><span class="dd-kv-label">{html.escape(k)}</span>'
        f'<span class="dd-kv-val">{html.escape(v)}</span></div>'
        for k, v in rows
    )
    return f'<div class="dd-panel"><div class="dd-panel-title">{html.escape(title)}</div>{items}</div>'


def render_deep_dive_summary_cards(dd_res: Any) -> None:
    """Renders 2-column HTML diagnostic cards summarizing Tab 3 Deep Dive figures (no charts)."""
    eq = getattr(dd_res, "equity_analysis", None)
    cr = getattr(dd_res, "crypto_profile", None)

    if getattr(dd_res, "asset_class", "") in ("EQUITY", "ETF") and eq is not None:
        vm = eq.valuation_methods or {}
        fh = eq.forensic_health or {}
        pegy_lbl = str(vm.get("primary_pegy_label", "Primary PEGY"))
        pegy_lbl_low = pegy_lbl.lower()
        if "financial" in pegy_lbl_low:
            pegy_val = float(vm.get("pegy_financeiro", 0.0))
        elif "fcf" in pegy_lbl_low:
            pegy_val = float(vm.get("enterprise_pegy_ev_fcf", 0.0))
        else:
            pegy_val = float(vm.get("enterprise_pegy_ev_ebit", 0.0))
        val_rows = [
            ("Spot / Base DCF (MoS 10%)", f"${float(eq.current_price):,.2f} / ${float(vm.get('dcf_fair_mos10_usd', 0.0)):,.2f}"),
            ("DCF Implied Upside", f"{float(vm.get('dcf_upside_pct', 0.0)):+.1f}%"),
            ("Reverse DCF (g_impl vs g_fund)", f"{float(vm.get('reverse_dcf_g_impl_pct', 0.0)):.1f}% vs {float(vm.get('g_fund_projected_pct', 0.0)):.1f}%"),
            (pegy_lbl, f"{pegy_val:.2f}x ({vm.get('primary_pegy_status', 'N/A')})"),
            ("Owner Earnings Yield", f"{float(vm.get('owner_earnings_yield_pct', 0.0)):.2f}% (vs 10Y {float(vm.get('oe_vs_rf_spread_pp', 0.0)):+.2f}pp)"),
            ("SOTP Fair Value", f"${float(vm.get('sotp_fair_price_usd', 0.0)):,.2f} ({float(vm.get('sotp_upside_pct', 0.0)):+.1f}%)"),
        ]
        for_rows = [
            ("Sloan Ratio (Accruals)", f"{float(fh.get('sloan_ratio_pct', 0.0)):+.2f}%"),
            ("CFO / EBITDA Conversion", f"{float(fh.get('fco_to_ebitda', 0.0)):.2f}x"),
            ("ROIC (w/ Goodwill) vs WACC", f"{float(fh.get('roic_goodwill_pct', 0.0)):.1f}% vs {float(fh.get('wacc_pct', 0.0)):.1f}%"),
            ("DuPont ROE", f"{float(fh.get('roe_dupont_pct', 0.0)):.1f}%"),
            ("Current Ratio / Int. Cov.", f"{float(fh.get('current_ratio', 0.0)):.2f}x / {float(fh.get('interest_coverage_x', 0.0)):.1f}x"),
            ("Debt / EBITDA", f"{float(fh.get('debt_to_ebitda', 0.0)):.2f}x"),
        ]
        st.markdown(
            f'<div class="dd-grid">{_render_kv_panel("Forward Valuation Cockpit (8-Method Engine)", val_rows)}'
            f'{_render_kv_panel("Forensic Accounting & Solvency (No Altman Z)", for_rows)}</div>',
            unsafe_allow_html=True,
        )
    elif cr is not None:
        om = cr.onchain_metrics or {}
        tv = cr.tokenomics_valuation or {}
        ss = cr.supply_structure or {}
        oc_rows = [
            ("Spot / 200W SMA Multiple", f"${float(cr.spot_price_usd):,.4g} ({float(om.get('price_to_200w_sma_x', 0.0)):.2f}x)"),
            ("MVRV Z-Score", f"{float(om.get('mvrv_z_score', 0.0)):.2f} ({om.get('mvrv_z_status', 'N/A')})"),
            ("NUPL / aSOPR", f"{float(om.get('nupl', 0.0)):.2f} / {float(om.get('asopr', 1.0)):.3f}"),
            ("Pi Cycle Top Triggered", "YES" if om.get("pi_cycle_top_triggered") else "NO"),
            ("BTC Dominance / SSR", f"{float(ss.get('btc_dominance_pct', 0.0)):.1f}% / {float(ss.get('ssr_stablecoin_supply_ratio', 0.0)):.1f}"),
        ]
        tk_rows = [
            ("Protocol Real Earnings (Ann.)", f"${float(tv.get('protocol_real_earnings_m', 0.0)):+,.1f}M"),
            ("Real Yield (APR - Inflation)", f"{float(tv.get('real_yield_pct', 0.0)):+.2f}%"),
            ("P/F Ratio vs Peers", f"{float(tv.get('pf_ratio', 0.0)):.1f}x vs {float(tv.get('peer_pf_avg', 0.0)):.1f}x"),
            ("NVM Ratio / NVT Golden Cross", f"{float(tv.get('nvm_ratio', 0.0)):.2f} / {float(tv.get('nvt_golden_cross', 0.0)):+.2f}"),
            ("30d Unlocks / Post-Unlock Px", f"{float(ss.get('unlock_pct_of_circ', 0.0)):.2f}% / ${float(ss.get('theoretical_post_unlock_price_usd', 0.0)):,.4g}"),
        ]
        st.markdown(
            f'<div class="dd-grid">{_render_kv_panel("On-Chain Cycle & Market Structure", oc_rows)}'
            f'{_render_kv_panel("Tokenomics, Real Earnings & Supply Dilution", tk_rows)}</div>',
            unsafe_allow_html=True,
        )
