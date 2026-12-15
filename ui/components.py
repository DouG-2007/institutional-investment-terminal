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
            ("Spot / Fair DCF (10% | Dyn MoS)", f"${float(eq.current_price):,.2f} / ${float(vm.get('dcf_fair_mos10_usd', 0.0)):,.2f} (${float(vm.get('dcf_fair_dynamic_mos_usd', vm.get('dcf_fair_mos10_usd', 0.0))):,.2f})"),
            ("Autonomous Ke / WACC (No Beta)", f"Ke {float(vm.get('cost_of_equity_pct', 9.5)):.2f}% | WACC {float(vm.get('wacc_capm_pct', 9.0)):.2f}% | Rating {vm.get('synthetic_rating', 'A')} (kD {float(vm.get('kd_pre_tax_pct', 5.5)):.2f}%)"),
            ("CRP Selective & APV Value", f"CRP +{float(vm.get('crp_applied_pct', 0.0)):.2f}% (λ={float(vm.get('em_lambda', 0.0)):.2f}) | APV ${float(vm.get('apv_firm_value_b', 0.0)):,.1f}B"),
            ("FCF Yield vs US 10Y (Filter)", f"{float(vm.get('fcf_yield_pct', 0.0)):.2f}% vs 10Y {float(vm.get('risk_free_us10y_pct', 4.42)):.2f}% ({'PASS' if vm.get('fcf_yield_gt_rf', True) else 'BELOW rf'})"),
            ("Reverse DCF & TAM Check", f"g_impl {float(vm.get('reverse_dcf_g_impl_pct', 0.0)):.1f}% vs g_fund {float(vm.get('g_fund_projected_pct', 0.0)):.1f}% | {str(vm.get('tam_sanity_status', ''))[:42]}"),
            (pegy_lbl, f"{pegy_val:.2f}x ({vm.get('primary_pegy_status', 'N/A')}) | {vm.get('pegy_risk_message', 'OK')}"),
            ("SOTP (Activist / Passive DCF)", f"${float(vm.get('sotp_activist_multiples_usd', vm.get('sotp_fair_price_usd', 0.0))):,.2f} / ${float(vm.get('sotp_passive_dcf_usd', vm.get('sotp_fair_price_usd', 0.0))):,.2f} (Overhead PV ${float(vm.get('sotp_corporate_overhead_pv_b', 0.0)):.1f}B)"),
        ]
        qs = eq.qualitative_strategy or {}
        for_rows = [
            ("Sloan / CFO-to-EBITDA", f"{float(fh.get('sloan_ratio_pct', 0.0)):+.2f}% / {float(fh.get('fco_to_ebitda', 0.0)):.2f}x"),
            ("True ROIC vs Autonomous WACC", f"{float(fh.get('roic_goodwill_pct', 0.0)):.1f}% vs {float(fh.get('wacc_pct', 0.0)):.2f}% ({'ROIC > WACC' if fh.get('roic_gt_wacc', True) else 'ROIC <= WACC'})"),
            ("Anti-SBC FCF & Diluted EPS", f"FCF ${float(fh.get('fcf_anti_sbc_b', 0.0)):.1f}B (SBC ${float(fh.get('sbc_b', 0.0)):.2f}B deducted) | Dil. EPS ${float(fh.get('diluted_eps', 0.0)):.2f}"),
            ("R&D / Lease Cap. & g* Check", f"R&D Asset ${float(fh.get('research_asset_b', 0.0)):.1f}B | Lease PV ${float(fh.get('pv_leases_b', 0.0)):.1f}B | g* {float(fh.get('g_star_pct', 0.0)):.1f}%"),
            ("EVA & Gaming Audit", f"${float(vm.get('eva_usd_b', 0.0)):+.1f}B ({vm.get('eva_gaming_status', 'Clean EVA')})"),
            ("P/B Companion & Sector Median", f"{vm.get('pb_companion_status', 'N/A')} | Med P/E {float(vm.get('pe_sector_median', 25.0)):.1f}x"),
            ("3P Test & Narrative Status", f"{qs.get('test_3p_status', 'PROBABLE')[:28]} | {qs.get('narrative_status', 'NARRATIVE INTACT')}"),
        ]
        st.markdown(
            f'<div class="dd-grid">{_render_kv_panel("Framework V2 Autonomous Valuation (Zero Beta in Ke)", val_rows)}'
            f'{_render_kv_panel("Economic Accounting V2, Solvency & Governance Flags", for_rows)}</div>',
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
