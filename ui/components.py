"""Reusable institutional HTML/CSS presentation components for the Streamlit workspace."""

from __future__ import annotations

import html
import math
from typing import Any, List, Optional, Tuple

import pandas as pd
import streamlit as st


def render_executive_traffic_light(traffic_light: Optional[dict]) -> None:
    """Renders the 6-domain Executive Health Summary banner (scope-aware: portfolio vs single asset)."""
    if not traffic_light or not traffic_light.get("domains"):
        return
    color_map = {
        "GREEN": ("#10B981", "rgba(16,185,129,0.12)"),
        "AMBER": ("#F59E0B", "rgba(245,158,11,0.12)"),
        "RED": ("#EF4444", "rgba(239,68,68,0.14)"),
        "HARD_VETO": ("#991B1B", "rgba(153,27,27,0.22)"),
    }
    ov_st = str(traffic_light.get("overall_status") or "GREEN")
    ov_bg = color_map.get(ov_st, color_map["GREEN"])[1]
    ov_fg = color_map.get(ov_st, color_map["GREEN"])[0]
    scope = str(traffic_light.get("scope") or "portfolio")
    heading = "EXECUTIVE HEALTH SUMMARY" if scope == "portfolio" else "ASSET DIAGNOSTIC SUMMARY"
    sub_hint = (
        "Portfolio-wide aggregation · Full breakdown in report appendix"
        if scope == "portfolio"
        else "Single-asset audit · Full breakdown in dossier appendix"
    )
    cards_html = []
    for d in traffic_light["domains"]:
        st_k = str(d.get("status") or "GREEN")
        fg, bg = color_map.get(st_k, color_map["GREEN"])
        note = str(d.get("summary_note") or "").strip()
        meta_line = (
            html.escape(note)
            if note
            else f"{int(d.get('items_evaluated',0))}/{int(d.get('items_total',0))} live · {int(d.get('p1_alerts_count',0))} critical"
        )
        cards_html.append(
            f"<div style='flex:1;min-width:150px;background:{bg};border:1px solid {fg}55;border-radius:8px;padding:8px 10px;'>"
            f"<div style='font-size:10px;color:#94A3B8;text-transform:uppercase;letter-spacing:0.04em;'>{html.escape(str(d.get('domain','')))}</div>"
            f"<div style='font-size:13px;font-weight:700;color:{fg};margin-top:2px;'>{d.get('badge','🟢')} {html.escape(st_k.replace('_',' '))}</div>"
            f"<div style='font-size:10px;color:#CBD5E1;margin-top:2px;'>{meta_line}</div>"
            f"</div>"
        )
    st.markdown(
        f"<div style='margin:6px 0 12px 0;padding:10px 12px;background:#0F172A;border:1px solid #1E293B;border-radius:10px;'>"
        f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;'>"
        f"<div><span style='font-size:12px;font-weight:700;color:#E2E8F0;'>{heading}</span>"
        f"<span style='font-size:10px;color:#94A3B8;margin-left:8px;'>{sub_hint}</span></div>"
        f"<span style='font-size:11px;font-weight:700;color:{ov_fg};background:{ov_bg};padding:2px 8px;border-radius:999px;border:1px solid {ov_fg}66;'>"
        f"{traffic_light.get('overall_badge','🟢')} {ov_st.replace('_',' ')} · {int(traffic_light.get('total_p1_alerts',0))} Critical</span>"
        f"</div>"
        f"<div style='display:flex;gap:8px;flex-wrap:wrap;'>{''.join(cards_html)}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )


def _is_finite_number(val: Any) -> bool:
    """Returns True only for finite numeric scalars (rejecting None, bool, NaN, Inf)."""
    if val is None or isinstance(val, bool):
        return False
    try:
        f = float(val)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def first_finite(*vals: Any) -> Optional[float]:
    """Returns the first non-None finite numeric value as float, preserving 0.0."""
    for v in vals:
        if _is_finite_number(v):
            return float(v)
    return None


def fmt_usd(
    val: Any,
    decimals: int = 2,
    prefix: str = "$",
    signed: bool = False,
    suffix: str = "",
    compact_g: bool = False,
) -> str:
    """Null-safe USD/currency formatter returning 'N/A' for None or non-finite values."""
    if not _is_finite_number(val):
        return "N/A"
    f = float(val)
    if compact_g:
        body = f"{abs(f):,.4g}"
    else:
        body = f"{abs(f):,.{decimals}f}"
    if signed:
        sign_str = "+" if f >= 0.0 else "-"
        return f"{sign_str}{prefix}{body}{suffix}"
    if f < 0.0:
        return f"-{prefix}{body}{suffix}"
    return f"{prefix}{body}{suffix}"


def fmt_pct(
    val: Any,
    decimals: int = 2,
    signed: bool = False,
    suffix: str = "%",
) -> str:
    """Null-safe percentage formatter returning 'N/A' for None or non-finite values."""
    if not _is_finite_number(val):
        return "N/A"
    f = float(val)
    return f"{f:+.{decimals}f}{suffix}" if signed else f"{f:.{decimals}f}{suffix}"


def fmt_mult(
    val: Any,
    decimals: int = 2,
    suffix: str = "x",
    signed: bool = False,
) -> str:
    """Null-safe multiple formatter returning 'N/A' for None or non-finite values."""
    if not _is_finite_number(val):
        return "N/A"
    f = float(val)
    return f"{f:+.{decimals}f}{suffix}" if signed else f"{f:.{decimals}f}{suffix}"


def fmt_num(
    val: Any,
    decimals: int = 2,
    signed: bool = False,
    thousands: bool = True,
) -> str:
    """Null-safe numeric formatter returning 'N/A' for None or non-finite values."""
    if not _is_finite_number(val):
        return "N/A"
    f = float(val)
    if thousands:
        return f"{f:+,.{decimals}f}" if signed else f"{f:,.{decimals}f}"
    return f"{f:+.{decimals}f}" if signed else f"{f:.{decimals}f}"


def fmt_int(val: Any, signed: bool = False) -> str:
    """Null-safe integer formatter returning 'N/A' for None or non-finite values."""
    if not _is_finite_number(val):
        return "N/A"
    i = int(round(float(val)))
    return f"{i:+,d}" if signed else f"{i:,d}"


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
    hard_pct: Optional[float],
    crypto_pct: Optional[float],
    target_sum_pct: Optional[float] = 100.0,
    is_valid_100: bool = True,
    gross_exposure_pct: Optional[float] = None,
    validation_msg: str = "",
) -> None:
    """Renders a sleek segmented allocation bar showing Hard Assets vs. Crypto & target sum status."""
    hard_val = float(hard_pct) if _is_finite_number(hard_pct) else 0.0
    crypto_val = float(crypto_pct) if _is_finite_number(crypto_pct) else 0.0
    tot = max(0.01, hard_val + crypto_val)
    hard_w = min(100.0, max(0.0, (hard_val / tot) * 100.0))
    crypto_w = max(0.0, 100.0 - hard_w)
    status_col = "#10B981" if is_valid_100 else "#F59E0B"
    gross_chip = (
        f'<span>Effective Gross Exposure: <strong style="color:#E2E8F0;">{fmt_pct(gross_exposure_pct, 1)}</strong></span>'
        if _is_finite_number(gross_exposure_pct)
        else ""
    )
    val_note = f" — {html.escape(validation_msg)}" if validation_msg else ""

    st.markdown(
        (
            '<div class="alloc-bar-card">'
            '<div class="alloc-bar-header">'
            "<span>"
            f'<strong style="color:#60A5FA;">Hard Assets {fmt_pct(hard_pct, 1)}</strong>'
            "&nbsp;|&nbsp;"
            f'<strong style="color:#C084FC;">Crypto {fmt_pct(crypto_pct, 1)}</strong>'
            "</span>"
            f"{gross_chip}"
            f'<span style="color:{status_col}; font-family:\'JetBrains Mono\', monospace;">'
            f"Target Sum: <strong>{fmt_pct(target_sum_pct, 2)}</strong>{val_note}"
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
    """Renders 2-column HTML diagnostic cards summarizing Tab 4 Deep Dive figures (no charts)."""
    eq = getattr(dd_res, "equity_analysis", None)
    cr = getattr(dd_res, "crypto_profile", None)

    if getattr(dd_res, "asset_class", "") in ("EQUITY", "ETF") and eq is not None:
        vm = eq.valuation_methods or {}
        fh = eq.forensic_health or {}
        pegy_lbl = str(vm.get("primary_pegy_label") or "Primary PEGY")
        pegy_lbl_low = pegy_lbl.lower()
        if "financial" in pegy_lbl_low:
            pegy_val = vm.get("pegy_financeiro")
        elif "fcf" in pegy_lbl_low:
            pegy_val = vm.get("enterprise_pegy_ev_fcf")
        else:
            pegy_val = vm.get("enterprise_pegy_ev_ebit")
        dcf_mos10 = vm.get("dcf_fair_mos10_usd")
        dcf_dyn = first_finite(vm.get("dcf_fair_dynamic_mos_usd"), dcf_mos10)
        fcf_gt_rf = vm.get("fcf_yield_gt_rf")
        fcf_badge = "N/A" if fcf_gt_rf is None else ("PASS" if fcf_gt_rf else "BELOW rf")
        roic_gt_wacc = fh.get("roic_gt_wacc")
        roic_badge = "N/A" if roic_gt_wacc is None else ("ROIC > WACC" if roic_gt_wacc else "ROIC <= WACC")
        sotp_act = first_finite(vm.get("sotp_activist_multiples_usd"), vm.get("sotp_fair_price_usd"))
        sotp_pas = first_finite(vm.get("sotp_passive_dcf_usd"), vm.get("sotp_fair_price_usd"))
        val_rows = [
            (
                "Spot / Fair DCF (10% | Dyn MoS)",
                f"{fmt_usd(eq.current_price, 2)} / {fmt_usd(dcf_mos10, 2)} ({fmt_usd(dcf_dyn, 2)})",
            ),
            (
                "Autonomous Ke / WACC (No Beta)",
                f"Ke {fmt_pct(vm.get('cost_of_equity_pct'), 2)} | WACC {fmt_pct(vm.get('wacc_capm_pct'), 2)} | Rating {vm.get('synthetic_rating') or 'N/A'} (kD {fmt_pct(vm.get('kd_pre_tax_pct'), 2)})",
            ),
            (
                "CRP Selective & APV Value",
                f"CRP {fmt_pct(vm.get('crp_applied_pct'), 2, signed=True)} (λ={fmt_num(vm.get('em_lambda'), 2)}) | APV {fmt_usd(vm.get('apv_firm_value_b'), 1, suffix='B')}",
            ),
            (
                "FCF Yield vs US 10Y (Filter)",
                f"{fmt_pct(vm.get('fcf_yield_pct'), 2)} vs 10Y {fmt_pct(vm.get('risk_free_us10y_pct'), 2)} ({fcf_badge})",
            ),
            (
                "Reverse DCF & TAM Check",
                f"g_impl {fmt_pct(vm.get('reverse_dcf_g_impl_pct'), 1)} vs g_fund {fmt_pct(vm.get('g_fund_projected_pct'), 1)} | {str(vm.get('tam_sanity_status') or 'N/A')[:42]}",
            ),
            (
                pegy_lbl,
                f"{fmt_mult(pegy_val, 2)} ({vm.get('primary_pegy_status') or 'N/A'}) | {vm.get('pegy_risk_message') or 'N/A'}",
            ),
            (
                "SOTP (Activist / Passive DCF)",
                f"{fmt_usd(sotp_act, 2)} / {fmt_usd(sotp_pas, 2)} (Overhead PV {fmt_usd(vm.get('sotp_corporate_overhead_pv_b'), 1, suffix='B')})",
            ),
        ]
        qs = eq.qualitative_strategy or {}
        for_rows = [
            (
                "Sloan / CFO-to-EBITDA",
                f"{fmt_pct(fh.get('sloan_ratio_pct'), 2, signed=True)} / {fmt_mult(fh.get('fco_to_ebitda'), 2)}",
            ),
            (
                "True ROIC vs Autonomous WACC",
                f"{fmt_pct(fh.get('roic_goodwill_pct'), 1)} vs {fmt_pct(fh.get('wacc_pct'), 2)} ({roic_badge})",
            ),
            (
                "Anti-SBC FCF & Diluted EPS",
                f"FCF {fmt_usd(fh.get('fcf_anti_sbc_b'), 1, suffix='B')} (SBC {fmt_usd(fh.get('sbc_b'), 2, suffix='B')} deducted) | Dil. EPS {fmt_usd(fh.get('diluted_eps'), 2)}",
            ),
            (
                "R&D / Lease Cap. & g* Check",
                f"R&D Asset {fmt_usd(fh.get('research_asset_b'), 1, suffix='B')} | Lease PV {fmt_usd(fh.get('pv_leases_b'), 1, suffix='B')} | g* {fmt_pct(fh.get('g_star_pct'), 1)}",
            ),
            (
                "EVA & Gaming Audit",
                f"{fmt_usd(vm.get('eva_usd_b'), 1, signed=True, suffix='B')} ({vm.get('eva_gaming_status') or 'N/A'})",
            ),
            (
                "P/B Companion & Sector Median",
                f"{vm.get('pb_companion_status') or 'N/A'} | Med P/E {fmt_mult(vm.get('pe_sector_median'), 1)}",
            ),
            (
                "3P Test & Narrative Status",
                f"{str(qs.get('test_3p_status') or 'N/A')[:28]} | {qs.get('narrative_status') or 'N/A'}",
            ),
        ]
        st.markdown(
            f'<div class="dd-grid">{_render_kv_panel("Autonomous Valuation (Unlevered kU / MM63 WACC)", val_rows)}'
            f'{_render_kv_panel("Forensic Accounting, Solvency & Governance", for_rows)}</div>',
            unsafe_allow_html=True,
        )
    elif cr is not None:
        om = cr.onchain_metrics or {}
        tv = cr.tokenomics_valuation or {}
        ss = cr.supply_structure or {}
        ds = cr.derivatives_sentiment or {}
        sec = cr.security_defi or {}
        oc_rows = [
            ("Spot / 200W SMA Multiple", f"{fmt_usd(cr.spot_price_usd, compact_g=True)} ({fmt_mult(om.get('price_to_200w_sma_x'), 2)})"),
            ("MVRV 4Y Rolling Z-Score", f"{fmt_num(om.get('mvrv_rolling_4y_z'), 2)} ({om.get('mvrv_4y_status') or 'N/A'})"),
            ("aSOPR (7d MA) / STH Cost", f"{fmt_num(om.get('asopr'), 3)} / {fmt_usd(om.get('sth_cost_basis_usd'), 0)}"),
            ("Perp OI-Weighted Funding", fmt_pct(ds.get("oi_weighted_funding_apr_pct"), 2, signed=True)),
            ("BTC Dominance / DeFiSafety", f"{fmt_pct(ss.get('btc_dominance_pct'), 1)} / {fmt_pct(sec.get('defisafety_pct'), 0)}"),
        ]
        tk_rows = [
            ("Protocol Real Earnings (Ann.)", fmt_usd(tv.get("protocol_real_earnings_m"), 1, signed=True, suffix="M")),
            ("Real Yield (APR - Inflation)", fmt_pct(tv.get("real_yield_pct"), 2, signed=True)),
            ("P/F Ratio vs Peers", f"{fmt_mult(tv.get('pf_ratio'), 1)} vs {fmt_mult(tv.get('peer_pf_avg'), 1)}"),
            ("FDV/Fees & Holder Rev", f"{fmt_mult(tv.get('fdv_to_fees_x'), 1)} / {fmt_mult(tv.get('fdv_to_holder_rev_x'), 1)}"),
            ("30d Unlocks / Post-Unlock Px", f"{fmt_pct(ss.get('unlock_pct_of_circ'), 2)} / {fmt_usd(ss.get('theoretical_post_unlock_price_usd'), compact_g=True)}"),
        ]
        st.markdown(
            f'<div class="dd-grid">{_render_kv_panel("On-Chain Cycle & Market Structure", oc_rows)}'
            f'{_render_kv_panel("Tokenomics, Real Earnings & Supply Dilution", tk_rows)}</div>',
            unsafe_allow_html=True,
        )
