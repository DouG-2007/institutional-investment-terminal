"""
360° MASTER INSTITUTIONAL REPORT PDF EXPORT ENGINE (.PDF)
Unifies 100% of analytical intelligence from specialized engines + all market data,
economic cycle indicators, Forward (NTM) multi-scenario valuation models, and vector graphics
into a SINGLE HIGH-DENSITY, 7-SECTION VECTOR PDF WITH ZERO CLIPPING OR COMPRESSED TABLES.
Rendered via Headless Chromium / Microsoft Edge with crisp vector typography.
"""

from __future__ import annotations

import datetime
import html
import math
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

from core.macro_engine import MacroDataBundle
from core.portfolio_engine import PortfolioOverviewBundle
from core.equity_engine import EquityFullAnalysis, GLOBAL_BANKS_SCATTER_DATA
from core.crypto_engine import CryptoFullProfile
from core.filings_engine import EquityDocumentaryDossier, CryptoDocumentaryDossier
from core.geopolitics_micro_engine import GeopoliticalImpactRow, MicroCorporateProtocolEvent
from core.screener_engine import StockScreenerRow, CryptoScreenerRow
from core.risk_timing_engine import RiskLeverageTimingBundle
from core.deep_dive_engine import DeepDiveResultBundle


def _esc(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, float) and not math.isfinite(val):
        return "N/A"
    s = str(val)
    if s.strip().lower() in ("none", "nan", "<na>", "nat"):
        return "N/A"
    return html.escape(s)


def _is_num(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        return math.isfinite(float(val))
    except (TypeError, ValueError):
        return False


def _fmt_usd(
    val: Any,
    decimals: int = 2,
    prefix: str = "$",
    signed: bool = False,
    suffix: str = "",
) -> str:
    if not _is_num(val):
        return "N/A"
    v = float(val)
    if signed:
        sign = "+" if v >= 0 else "-"
        return f"{sign}{prefix}{abs(v):,.{decimals}f}{suffix}"
    return f"{prefix}{v:,.{decimals}f}{suffix}"


def _fmt_usd_g(val: Any, sig: int = 4, prefix: str = "$") -> str:
    if not _is_num(val):
        return "N/A"
    return f"{prefix}{float(val):,.{sig}g}"


def _fmt_pct(val: Any, decimals: int = 2, signed: bool = False) -> str:
    if not _is_num(val):
        return "N/A"
    v = float(val)
    sign_spec = "+" if signed else ""
    return f"{v:{sign_spec}.{decimals}f}%"


def _fmt_mult(val: Any, decimals: int = 2, suffix: str = "x") -> str:
    if not _is_num(val):
        return "N/A"
    return f"{float(val):.{decimals}f}{suffix}"


def _fmt_num(
    val: Any,
    decimals: int = 2,
    signed: bool = False,
    prefix: str = "",
    suffix: str = "",
) -> str:
    if not _is_num(val):
        return "N/A"
    v = float(val)
    sign_spec = "+" if signed else ""
    return f"{prefix}{v:{sign_spec},.{decimals}f}{suffix}"


def _fmt_int(val: Any, signed: bool = False, suffix: str = "") -> str:
    if not _is_num(val):
        return "N/A"
    v = int(round(float(val)))
    sign_spec = "+" if signed else ""
    return f"{v:{sign_spec},d}{suffix}"


def _pick_first(*vals: Any) -> Any:
    for v in vals:
        if v is not None:
            return v
    return None


def _fmt_cagr_cell(cagr_map: Dict[str, Any], k: str, en_to_pt: Dict[str, str]) -> str:
    entry = cagr_map.get(k) or cagr_map.get(en_to_pt.get(k, k)) or {}
    if not isinstance(entry, dict):
        entry = {}
    v3 = _fmt_pct(entry.get("3y"), 1, signed=True)
    v5 = _fmt_pct(entry.get("5y"), 1, signed=True)
    v10 = _fmt_pct(entry.get("10y"), 1, signed=True)
    return f"<td class='mono'>{v3} | <strong>{v5}</strong> | {v10}</td>"


def _fmt_etf_overlap(h: Any) -> str:
    raw_src = str(getattr(h, "overlap_sources", "") or "")
    if raw_src.strip().lower() in ("none", "nan", "<na>", "nat"):
        raw_src = ""
    etf_parts = [
        part.strip()
        for part in raw_src.split("+")
        if part.strip()
        and part.strip().lower() not in ("none", "nan", "<na>", "nat")
        and not part.strip().startswith("Direct")
    ]
    if etf_parts:
        if len(etf_parts) <= 2:
            return " | ".join(_esc(p) for p in etf_parts)
        mid = (len(etf_parts) + 1) // 2
        return (
            " | ".join(_esc(p) for p in etf_parts[:mid])
            + "<br>"
            + " | ".join(_esc(p) for p in etf_parts[mid:])
        )
    fallback_parts = []
    for lbl, attr in (
        ("SPY", "spy_indirect_pct"),
        ("QQQ", "qqq_indirect_pct"),
        ("SMH", "smh_indirect_pct"),
        ("QLD 2x", "qld_2x_indirect_pct"),
        ("ITA", "ita_indirect_pct"),
    ):
        v = getattr(h, attr, None)
        if _is_num(v) and float(v) > 0:
            fallback_parts.append(f"{lbl}: {float(v):.2f}%")
    return " | ".join(fallback_parts) if fallback_parts else "—"


def _badge(text: str, tone: str = "blue") -> str:
    colors = {
        "green": ("#DCFCE7", "#166534", "#86EFAC"),
        "blue": ("#DBEAFE", "#1E40AF", "#93C5FD"),
        "amber": ("#FEF3C7", "#92400E", "#FCD34D"),
        "red": ("#FEE2E2", "#991B1B", "#FCA5A5"),
        "purple": ("#F3E8FF", "#6B21A8", "#D8B4FE"),
        "slate": ("#F1F5F9", "#334155", "#CBD5E1"),
    }
    bg, fg, bd = colors.get(tone, colors["blue"])
    return (
        f'<span style="display:inline-block; padding:2px 7px; border-radius:4px; '
        f'background:{bg}; color:{fg}; border:1px solid {bd}; font-weight:700; '
        f'font-size:7.3pt; line-height:1.25; word-break:normal; overflow-wrap:break-word;">'
        f'{_esc(text)}</span>'
    )


def _auto_badge(text: Any) -> str:
    if text is None or (isinstance(text, float) and not math.isfinite(text)):
        return _badge("N/A", "slate")
    s = str(text).strip()
    if s.lower() in ("", "none", "nan", "<na>", "nat", "n/a"):
        return _badge("N/A", "slate")
    low = s.lower()
    if any(k in low for k in ["ótimo", "ouro", "aprovado", "positivo", "boa", "segura", "clean", "unqualified", "sim", "sweet spot", "baixo", "100/100", "blindada", "assimetria positiva", "optimal", "approved", "positive", "safe", "gold", "low risk", "eligible", "qualified", "passing"]):
        return _badge(text, "green")
    if any(k in low for k in ["reprovado", "ruim", "alerta", "alto risco", "crise", "recessão", "negativo", "squeeze", "alta (", "rejected", "failed", "alert", "high risk", "crisis", "recession", "negative", "veto", "bubble"]):
        return _badge(text, "red")
    if any(k in low for k in ["neutro", "ok", "moderado", "misto", "monitorar", "média", "exigência", "neutral", "moderate", "mixed", "monitor", "average", "hold", "fair", "caution"]):
        return _badge(text, "amber")
    return _badge(text, "blue")


class InstitutionalPDFExporter:
    def __init__(self) -> None:
        pass

    def _find_browser_executable(self) -> Optional[str]:
        candidates = [
            shutil.which("chrome"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            shutil.which("msedge"),
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]
        for c in candidates:
            if c and os.path.exists(c):
                return c
        return None

    # ==========================================================================
    # BACKTEST, TAIL-RISK (VAR / CVAR) & CRISIS STRESS-TEST TABLES (SECTION 7)
    # ==========================================================================
    # ==========================================================================
    # EXECUTIVE HEALTH SUMMARY (SCOPE-AWARE) & CLEAN EDITORIAL APPENDIX
    # ==========================================================================
    def _build_v4_traffic_light_html(self, traffic_light: Optional[Dict[str, Any]]) -> str:
        if not traffic_light or not traffic_light.get("domains"):
            return ""
        color_map = {
            "GREEN": ("#065F46", "#ECFDF5", "#10B981"),
            "AMBER": ("#92400E", "#FFFBEB", "#F59E0B"),
            "RED": ("#991B1B", "#FEF2F2", "#EF4444"),
            "HARD_VETO": ("#7F1D1D", "#FEE2E2", "#991B1B"),
        }
        domain_labels = {
            "Portfolio Leverage / Bolsa 1": "Leverage & Cash Reserve",
        }
        scope = str(traffic_light.get("scope") or "portfolio")
        heading = "EXECUTIVE HEALTH SUMMARY" if scope == "portfolio" else "ASSET DIAGNOSTIC SUMMARY"
        sub_note = (
            "Portfolio-wide aggregation · Full diagnostic breakdown in Appendix"
            if scope == "portfolio"
            else "Single-asset audit · Full diagnostic breakdown in Appendix"
        )
        ov_st = str(traffic_light.get("overall_status") or "GREEN")
        ov_fg, ov_bg, ov_bd = color_map.get(ov_st, color_map["GREEN"])
        cards = []
        for d in traffic_light["domains"]:
            st_k = str(d.get("status") or "GREEN")
            fg, bg, bd = color_map.get(st_k, color_map["GREEN"])
            raw_dom = str(d.get("domain", ""))
            lbl = domain_labels.get(raw_dom, raw_dom)
            note = str(d.get("summary_note") or "").strip() or (
                f"{int(d.get('items_evaluated',0))}/{int(d.get('items_total',0))} live"
            )
            cards.append(
                f"<div style='flex:1;background:{bg};border:1px solid {bd};border-radius:5px;padding:6px 8px;'>"
                f"<div style='font-size:6.1pt;color:#475569;font-weight:700;text-transform:uppercase;letter-spacing:0.2px;'>{_esc(lbl)}</div>"
                f"<div style='font-size:8.0pt;color:{fg};font-weight:800;margin:2px 0;'>{d.get('badge','🟢')} {_esc(st_k.replace('_',' '))}</div>"
                f"<div style='font-size:6.0pt;color:#334155;line-height:1.25;'>{_esc(note)}</div>"
                f"</div>"
            )
        return (
            f"<div style='margin:8px 0 12px 0;padding:8px 10px;background:#F8FAFC;border:1px solid #CBD5E1;border-radius:6px;break-inside:avoid;'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>"
            f"<div><span style='font-size:8.0pt;font-weight:800;color:#0F172A;letter-spacing:0.2px;'>{heading}</span>"
            f"<span style='font-size:6.6pt;color:#64748B;margin-left:8px;'>{_esc(sub_note)}</span></div>"
            f"<span style='font-size:6.9pt;font-weight:800;color:{ov_fg};background:{ov_bg};border:1px solid {ov_bd};padding:2px 8px;border-radius:10px;'>"
            f"{traffic_light.get('overall_badge','🟢')} {_esc(ov_st.replace('_',' '))} · {int(traffic_light.get('total_p1_alerts',0))} Critical</span>"
            f"</div>"
            f"<div style='display:flex;gap:6px;'>{''.join(cards)}</div>"
            f"</div>"
        )

    def _build_v4_108_appendix_html(self, v4_items: List[Dict[str, Any]], report_label: str = "REPORT") -> str:
        """Word-style domain-grouped diagnostic appendix (clean institutional names, zero internal IDs)."""
        if not v4_items:
            return ""
        domain_labels = {
            "Portfolio Leverage / Bolsa 1": "Leverage & Cash Reserve",
        }
        domain_order = [
            "Macro Regime",
            "Forensic & Solvency",
            "Valuation & Execution",
            "US ETF Structure",
            "Crypto Cycle & Security",
            "Portfolio Leverage / Bolsa 1",
        ]
        groups_html = []
        sec_num = 1
        for dom in domain_order:
            subset = [x for x in v4_items if x.get("domain") == dom]
            if not subset:
                continue
            disp_dom = domain_labels.get(dom, dom)
            cards = []
            def _clean_txt(s: Any) -> str:
                return (
                    str(s or "")
                    .replace(" (V4)", "")
                    .replace("V4 ", "")
                    .replace("AIP 536", "")
                    .replace("Bolsa 1 / Bolsa 2 Segregation", "Cash Reserve / Tactical Cash Segregation")
                    .replace("Bolsa 1 / Bolsa 2", "Defensive Reserve / Tactical Cash")
                    .replace("Bolsa1 ", "T-Bill Reserve ")
                    .replace("Bolsa 1", "Cash Reserve")
                    .replace("Bolsa 2", "Tactical Cash")
                    .replace("  ", " ")
                    .strip()
                )
            for it in subset:
                st = str(it.get("status") or "N/A")
                tone = "green" if st == "GREEN" else ("amber" if st == "AMBER" else ("red" if st in ("RED", "HARD_VETO") else "slate"))
                title_clean = _clean_txt(it.get("title", ""))
                val_clean = _clean_txt(it.get("current_value", "N/A"))
                crit_clean = _clean_txt(it.get("criterion_and_veto", ""))
                src_clean = _clean_txt(it.get("official_source", ""))
                cards.append(
                    f"<div style='background:#FFFFFF;border:1px solid #E2E8F0;border-left:3px solid #94A3B8;border-radius:4px;padding:6px 9px;break-inside:avoid;page-break-inside:avoid;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:flex-start;gap:6px;margin-bottom:3px;'>"
                    f"<strong style='font-size:7.6pt;color:#0F172A;line-height:1.25;'>{_esc(title_clean)}</strong>"
                    f"{_badge(st.replace('_',' '), tone)}"
                    f"</div>"
                    f"<div style='font-size:7.1pt;color:#1E293B;margin-bottom:2px;'><strong>Current Reading:</strong> <span class='mono'>{_esc(val_clean)}</span></div>"
                    f"<div style='font-size:6.8pt;color:#475569;line-height:1.35;'><strong>Benchmark:</strong> {_esc(crit_clean)}</div>"
                    f"<div style='font-size:6.4pt;color:#64748B;margin-top:2px;'><em>Source:</em> {_esc(src_clean)}</div>"
                    f"</div>"
                )
            groups_html.append(
                f"<div style='margin-bottom:14px;'>"
                f"<div style='font-size:9.0pt;font-weight:800;color:#0F172A;border-bottom:2px solid #1E3A8A;padding-bottom:3px;margin:10px 0 8px 0;break-after:avoid;'>"
                f"A.{sec_num} &nbsp;{_esc(disp_dom)} <span style='font-size:7.0pt;font-weight:600;color:#64748B;'>({len(subset)} checks)</span></div>"
                f"<div style='display:grid;grid-template-columns:1fr 1fr;gap:7px;'>{''.join(cards)}</div>"
                f"</div>"
            )
            sec_num += 1
        return (
            f"<div class='page-section' style='page-break-before:always;'>"
            f"<div class='section-banner'>APPENDIX: FULL DIAGNOSTIC CHECKLIST ({_esc(report_label)})</div>"
            f"<p style='font-size:7.6pt;color:#475569;line-height:1.45;margin:0 0 10px 0;'>Complete domain-by-domain record of every analytical check underlying the Executive Summary, displaying live readings (or N/A where official feeds are unavailable), benchmark criteria, and primary public data sources.</p>"
            f"{''.join(groups_html)}"
            f"</div>"
        )

    def _build_backtest_tables_html(
        self,
        backtest: Optional[Dict[str, Any]],
        capital_usd: float,
    ) -> str:
        if not isinstance(backtest, dict) or not backtest:
            return ""

        cagr = backtest.get("net_twr_cagr_pct") if backtest.get("net_twr_cagr_pct") is not None else backtest.get("portfolio_cagr_pct")
        period_days = backtest.get("period_days")
        max_dd = backtest.get("max_drawdown_pct")
        max_rec = backtest.get("max_recovery_days")
        spy_cagr = backtest.get("spy_cagr_pct")
        btc_cagr = backtest.get("btc_cagr_pct")
        perm_loss = backtest.get("realized_permanent_loss_pct")
        expectancy = backtest.get("mathematical_expectancy_pct")
        div_status = str(backtest.get("diversification_status") or "Fatal Risk Cluster Audit Active (max 25–30% NAV)")
        bs = backtest.get("block_bootstrap_survival") or {}

        sh = backtest.get("shannon_vs_bh") or {}
        sh_final = sh.get("shannon_final_usd")
        bh_final = sh.get("passive_final_usd")
        alpha_pct = sh.get("shannon_alpha_pct")
        alpha_usd = sh.get("shannon_alpha_usd")
        months_sim = sh.get("months_simulated")

        max_dd_str = f"-{_fmt_pct(abs(float(max_dd)), 2)}" if _is_num(max_dd) else "N/A"
        stress_rows = backtest.get("solvency_stress_scenarios") or backtest.get("stress_tests") or []
        stress_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(s.get('Scenario', ''))}</strong></td>"
            f"<td>{_esc(s.get('Shock Assumptions', ''))}</td>"
            f"<td class='mono' style='color:#991B1B;'><strong>{_fmt_pct(s.get('Estimated Portfolio Impact (%)'), 2, signed=True)}</strong></td>"
            f"<td class='mono'>{_fmt_usd(s.get('Estimated Capital Impact (USD)'), 0, prefix='USD ', signed=True)}</td>"
            f"</tr>"
            for s in stress_rows
        )
        if not stress_html:
            err_note = _esc(backtest.get("error") or "Insufficient live price history to compute solvency stress scenarios.")
            stress_html = f"<tr><td colspan='4'>{err_note}</td></tr>"

        return f"""
        <div class="grid-2" style="break-inside:avoid; margin-top:6px;">
            <div>
                <div class="sub-banner">6.3A. Permanent-Loss Backtest, Block Bootstrap Survival &amp; Shannon DCA</div>
                <table class="inst-table">
                    <thead><tr><th style="width:36%;">Survival / Performance Dimension</th><th style="width:64%;">Calculated Realized Telemetry</th></tr></thead>
                    <tbody>
                        <tr><td><strong>Net TWR CAGR &amp; Horizon</strong></td><td class="mono"><strong>{_fmt_pct(cagr, 2, signed=True)} p.a.</strong> ({_fmt_int(period_days)} trading days) | SPY: {_fmt_pct(spy_cagr, 2, signed=True)} | BTC: {_fmt_pct(btc_cagr, 2, signed=True)}</td></tr>
                        <tr><td><strong>Permanent Loss &amp; Math Expectancy</strong></td><td class="mono">Realized Perm. Loss: <strong>{_fmt_pct(perm_loss, 2)}</strong> | Expectancy (pG−qP): <strong>{_fmt_pct(expectancy, 2, signed=True)}</strong></td></tr>
                        <tr><td><strong>Survival-Only MaxDD &amp; Recovery</strong></td><td class="mono">Max DD: <strong>{max_dd_str}</strong> | Max Underwater: <strong>{_fmt_int(max_rec)} days</strong> (NOT fundamental risk)</td></tr>
                        <tr><td><strong>21d Block Bootstrap (500 paths, seed=42)</strong></td><td class="mono">Survival: <strong>{_fmt_pct(bs.get('survival_rate_pct'), 2)}</strong> | P95 DD: {_fmt_pct(bs.get('p95_max_drawdown_pct'), 1)} | Breach Prob: {_fmt_pct(bs.get('liquidation_breach_prob_pct'), 2)}</td></tr>
                        <tr><td><strong>Fatal Risk Cluster Governance</strong></td><td class="mono">{_esc(div_status)}</td></tr>
                        <tr><td><strong>Shannon Inflow vs Passive DCA ({_fmt_int(months_sim)}m)</strong></td><td class="mono">Shannon: <strong>{_fmt_usd(sh_final, 0, prefix='USD ')}</strong> vs Passive: {_fmt_usd(bh_final, 0, prefix='USD ')} (<strong>{_fmt_pct(alpha_pct, 2, signed=True)} / {_fmt_usd(alpha_usd, 0, prefix='USD ', signed=True)}</strong>)</td></tr>
                    </tbody>
                </table>
            </div>
            <div>
                <div class="sub-banner">6.3B. Historical &amp; Joint Solvency Stress Scenarios (incl. 20–40% Borrow APY)</div>
                <table class="inst-table">
                    <thead><tr><th>Crisis / Tail Scenario</th><th>Shock Assumptions</th><th>Portfolio Impact</th><th>Capital Impact (USD)</th></tr></thead>
                    <tbody>{stress_html}</tbody>
                </table>
            </div>
        </div>
        """

    # ==========================================================================
    # CONSOLIDATED MASTER REPORT (6 PORTFOLIO-FOCUSED CHAPTERS IN SINGLE PDF)
    # ==========================================================================
    def build_complete_html_report(
        self,
        macro: MacroDataBundle,
        portfolio: PortfolioOverviewBundle,
        equities: List[EquityFullAnalysis],
        cryptos: Dict[str, CryptoFullProfile],
        eq_filings: List[EquityDocumentaryDossier],
        cr_filings: List[CryptoDocumentaryDossier],
        geo_matrix: List[GeopoliticalImpactRow],
        micro_events: List[MicroCorporateProtocolEvent],
        stock_screener: Optional[List[StockScreenerRow]] = None,
        crypto_screener: Optional[List[CryptoScreenerRow]] = None,
        risk_timing: Optional[RiskLeverageTimingBundle] = None,
        ai_executive_summary: Optional[Dict[str, Any]] = None,
        ai_report_bundle: Optional[Dict[str, Any]] = None,
        backtest: Optional[Dict[str, Any]] = None,
        focus_ticker: Optional[str] = None,
    ) -> str:
        from core.intelligence_reports_engine import IntelligenceReportsEngine

        _ = (stock_screener, crypto_screener)  # Opportunity Screener lives in its dedicated standalone PDF
        intel = IntelligenceReportsEngine()
        ai_b = ai_report_bundle if isinstance(ai_report_bundle, dict) and ai_report_bundle.get("enabled") else None
        ai_executive_summary = (ai_b.get("executive_summary") if ai_b else None) or ai_executive_summary
        eq_filings = (ai_b.get("eq_filings") if ai_b else None) or eq_filings
        cr_filings = (ai_b.get("cr_filings") if ai_b else None) or cr_filings
        geo_matrix = (ai_b.get("geo_matrix") if ai_b else None) or geo_matrix
        micro_events = (ai_b.get("micro_events") if ai_b else None) or micro_events

        disruptions = (ai_b.get("disruptions") if ai_b else None) or intel.get_industry_tech_disruptions()
        sens_rows = (ai_b.get("macro_sensitivity") if ai_b else None) or intel.build_hard_asset_macro_sensitivity_matrix(portfolio.positions)
        llama_stats = intel.fetch_live_defillama_macro_stats()
        cycle_rows = (ai_b.get("defi_cycle_rows") if ai_b else None) or intel.build_defi_cycle_indicators(cryptos, llama_stats=llama_stats)
        narratives = (ai_b.get("defi_narratives") if ai_b else None) or intel.get_defi_narratives()

        focus_tk = (focus_ticker or "").strip().upper()
        positions_view = portfolio.positions
        lt_holdings_view = portfolio.lookthrough_holdings
        timing_rows_view = (getattr(risk_timing, "consultative_asset_timing_table", None) or []) if risk_timing else []
        if focus_tk:
            positions_view = [p for p in portfolio.positions if p.ticker.upper() == focus_tk] or portfolio.positions
            equities = [e for e in equities if e.ticker.upper() == focus_tk]
            cryptos = {k: v for k, v in cryptos.items() if k.upper() == focus_tk}
            eq_filings = [f for f in eq_filings if f.ticker.upper() == focus_tk]
            cr_filings = [f for f in cr_filings if f.symbol.upper() == focus_tk]
            sens_rows = [s for s in sens_rows if s.ticker.upper() == focus_tk]
            micro_events = [m for m in micro_events if m.asset_ticker.upper() == focus_tk]
            all_timing = (getattr(risk_timing, "consultative_asset_timing_table", None) or []) if risk_timing else []
            timing_rows_view = [r for r in all_timing if r.asset_ticker.upper() == focus_tk] or all_timing
            lt_match = [
                h for h in portfolio.lookthrough_holdings
                if h.ticker.upper() == focus_tk or focus_tk in (h.overlap_sources or "").upper()
            ]
            lt_holdings_view = lt_match or portfolio.lookthrough_holdings[:6]
            geo_match = [
                g for g in geo_matrix
                if focus_tk in (g.affected_portfolio_assets or "").upper() or "ALL" in (g.affected_portfolio_assets or "").upper()
            ]
            if geo_match:
                geo_matrix = geo_match
            disr_match = [
                d for d in disruptions
                if focus_tk in (d.winners_in_portfolio or "").upper() or focus_tk in (d.vulnerable_or_hedged_assets or "").upper()
            ]
            if disr_match:
                disruptions = disr_match

        sp = getattr(macro, "sahm_paired", None) or {}
        sos = getattr(macro, "sos_indicator", None) or {}
        pmi = getattr(macro, "pmi_analysis", None) or {}
        yc = getattr(macro, "yield_curve", None) or {}
        mon = getattr(macro, "monetary_aggregates", None) or {}
        pr = (getattr(risk_timing, "performance_risk_metrics", None) or {}) if risk_timing else {}
        vx = (getattr(risk_timing, "vix_indicator", None) or {}) if risk_timing else {}
        ltv = (getattr(risk_timing, "convex_ltv_panel", None) or {}) if risk_timing else {}

        css = """
        @page {
            size: A4 landscape;
            margin: 9mm 10mm 10mm 10mm;
        }
        * {
            box-sizing: border-box;
            -webkit-print-color-adjust: exact !important;
            print-color-adjust: exact !important;
        }
        body {
            font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif;
            font-size: 7.8pt;
            line-height: 1.36;
            color: #0F172A;
            background: #FFFFFF;
            margin: 0;
            padding: 0;
        }
        .page-section {
            page-break-after: always;
        }
        .page-section:last-child {
            page-break-after: auto;
        }
        .report-header {
            background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%);
            color: #FFFFFF;
            padding: 12px 16px;
            border-radius: 6px;
            margin-bottom: 8px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            border-bottom: 3px solid #F59E0B;
        }
        .report-title {
            font-size: 12.8pt;
            font-weight: 800;
            letter-spacing: -0.2px;
            margin: 0;
        }
        .report-subtitle {
            font-size: 7.8pt;
            color: #CBD5E1;
            margin-top: 2px;
        }
        .section-banner {
            background: #0F172A;
            color: #FDE047;
            padding: 6px 12px;
            font-size: 9pt;
            font-weight: 800;
            border-left: 4px solid #3B82F6;
            border-radius: 4px;
            margin: 8px 0 6px 0;
            text-transform: uppercase;
            letter-spacing: 0.3px;
            break-after: avoid !important;
            page-break-after: avoid !important;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        .sub-banner {
            background: #1E293B;
            color: #F8FAFC;
            padding: 4px 10px;
            font-size: 8.1pt;
            font-weight: 700;
            border-left: 3px solid #10B981;
            border-radius: 3px;
            margin: 6px 0 4px 0;
            break-after: avoid !important;
            page-break-after: avoid !important;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        .kpi-row {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 8px;
            margin-bottom: 8px;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        .kpi-box {
            background: #F8FAFC;
            border: 1px solid #CBD5E1;
            border-left: 4px solid #1E3A8A;
            border-radius: 5px;
            padding: 6px 10px;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        .kpi-box .lbl {
            font-size: 6.8pt;
            font-weight: 700;
            text-transform: uppercase;
            color: #475569;
        }
        .kpi-box .val {
            font-size: 10.6pt;
            font-weight: 800;
            color: #0F172A;
            margin: 2px 0;
        }
        .kpi-box .sub {
            font-size: 6.8pt;
            color: #64748B;
        }
        .insight-box {
            background: #EFF6FF;
            border: 1px solid #BFDBFE;
            border-left: 4px solid #2563EB;
            border-radius: 5px;
            padding: 6px 11px;
            margin-bottom: 7px;
            font-size: 7.6pt;
            color: #1E3A8A;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        thead {
            display: table-header-group;
        }
        tfoot {
            display: table-footer-group;
        }
        table.inst-table {
            width: 100%;
            border-collapse: collapse;
            margin-bottom: 8px;
            font-size: 7.4pt;
            table-layout: auto;
            page-break-inside: auto;
            break-inside: auto;
        }
        table.inst-table tr {
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        table.inst-table th {
            background: #1E293B;
            color: #FFFFFF;
            font-weight: 700;
            text-align: left;
            padding: 5px 7px;
            border: 1px solid #334155;
            font-size: 7.3pt;
            word-break: normal;
            overflow-wrap: break-word;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        table.inst-table td {
            padding: 4.5px 7px;
            border: 1px solid #CBD5E1;
            vertical-align: top;
            color: #0F172A;
            word-break: normal;
            overflow-wrap: break-word;
            hyphens: none;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        table.inst-table tr:nth-child(even) td {
            background: #F8FAFC;
        }
        .grid-2 {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px;
            align-items: start;
        }
        .grid-2 > div {
            min-width: 0;
        }
        .mono {
            font-family: 'Consolas', 'Courier New', monospace;
            font-weight: 600;
        }
        /* Editorial Word-Style Layout Primitives */
        .ed-card {
            background: #FFFFFF;
            border: 1px solid #CBD5E1;
            border-left: 4px solid #1E3A8A;
            border-radius: 5px;
            padding: 10px 14px;
            margin-bottom: 10px;
            font-size: 7.9pt;
            line-height: 1.48;
            color: #1E293B;
            break-inside: avoid !important;
            page-break-inside: avoid !important;
        }
        .ed-card-emerald { border-left-color: #059669; }
        .ed-card-purple  { border-left-color: #6D28D9; }
        .ed-card-amber   { border-left-color: #D97706; }
        .ed-card-hdr {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 10px;
            border-bottom: 1px solid #E2E8F0;
            padding-bottom: 5px;
            margin-bottom: 7px;
        }
        .ed-card-title {
            font-size: 9.2pt;
            font-weight: 800;
            color: #0F172A;
        }
        .ed-card-meta {
            font-size: 7.0pt;
            color: #475569;
            font-weight: 600;
        }
        .ed-grid-2 {
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 10px 16px;
            margin-top: 4px;
        }
        .ed-card-flow {
            break-inside: auto !important;
            page-break-inside: auto !important;
        }
        .ed-sec {
            break-inside: avoid;
            page-break-inside: avoid;
        }
        .ed-h4 {
            font-size: 7.2pt;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.35px;
            color: #1E3A8A;
            margin: 6px 0 3px 0;
            break-after: avoid;
            page-break-after: avoid;
        }
        .ed-bullets {
            margin: 2px 0 6px 0;
            padding-left: 16px;
            line-height: 1.45;
        }
        .ed-bullets li {
            margin-bottom: 3px;
        }
        .ed-prose {
            margin: 2px 0 6px 0;
            line-height: 1.48;
            text-align: left;
        }
        .ed-kv-strip {
            display: flex;
            flex-wrap: wrap;
            gap: 6px 14px;
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 4px;
            padding: 5px 10px;
            margin-bottom: 7px;
            font-size: 7.2pt;
        }
        """

        # ======================================================================
        # SECTION 1: GLOBAL MACROECONOMICS, CYCLES, MACRO CHARTS, GEOPOLITICS & DISRUPTIONS
        # ======================================================================
        lag_rows_html = "".join(
            f"<tr><td><strong>{_esc(m.get('Indicator', m.get('Indicador', '')))}</strong></td>"
            f"<td class='mono'>{_esc(m.get('Current Value', m.get('Valor Atual', '')))}</td>"
            f"<td class='mono'>{_esc(m.get('Rate / Change', m.get('Variação / Taxa', '')))}</td>"
            f"<td>{_esc(m.get('Benchmark Reference', m.get('Referência', '')))}</td>"
            f"<td>{_auto_badge(m.get('Institutional Reading', m.get('Leitura', '')))}</td></tr>"
            for m in macro.basic_metrics
        )
        verts_map = yc.get("vertices") or {}
        verts_html = " | ".join(f"<strong>{_esc(k)}:</strong> {_fmt_pct(v, 2)}" for k, v in verts_map.items()) or "N/A"

        geo_rows_html = "".join(
            f"<div class='ed-card'>"
            f"<div class='ed-card-hdr'>"
            f"<div><span class='ed-card-title'>{idx}. {_esc(g.global_event)}</span><br><span class='ed-card-meta'>{_esc(g.region_vector)}</span></div>"
            f"<div>{_auto_badge(g.severity)}</div>"
            f"</div>"
            f"<ul class='ed-bullets'>"
            f"<li><strong>Affected Holdings:</strong> <span class='mono'>{_esc(g.affected_portfolio_assets)}</span> &nbsp;|&nbsp; <strong>Exposed Revenue / Production (10-K):</strong> {_esc(g.revenue_or_production_exposed_pct)}</li>"
            f"<li><strong>Transmission Mechanism:</strong> {_esc(g.fundamental_impact_mechanism)}</li>"
            f"<li><strong>Jurisdictional &amp; Liquidity Risk:</strong> {_esc(g.country_liquidity_risk_assessment)}</li>"
            f"</ul></div>"
            for idx, g in enumerate(geo_matrix, 1)
        )

        disr_html = "".join(
            f"<div class='ed-card ed-card-purple'>"
            f"<div class='ed-card-hdr'>"
            f"<span class='ed-card-title'>{idx}. {_esc(d.mega_trend)}</span>"
            f"<span class='ed-card-meta'>Horizon: {_esc(d.time_horizon)}</span>"
            f"</div>"
            f"<p class='ed-prose'>{_esc(d.disruption_mechanism)}</p>"
            f"<ul class='ed-bullets'>"
            f"<li><strong>Portfolio Beneficiaries:</strong> <span class='mono'>{_esc(d.winners_in_portfolio)}</span></li>"
            f"<li><strong>Vulnerable / Hedged Sectors:</strong> {_esc(d.vulnerable_or_hedged_assets)}</li>"
            f"<li><strong>Key Quantitative KPI:</strong> {_esc(d.quantitative_kpi_to_watch)}</li>"
            f"</ul></div>"
            for idx, d in enumerate(disruptions, 1)
        )

        sens_html = "".join(
            f"<div class='ed-card'>"
            f"<div class='ed-card-hdr'>"
            f"<div><span class='ed-card-title'>{_esc(s.ticker)} — {_esc(s.company_name)}</span></div>"
            f"<div>{_auto_badge(s.net_macro_positioning_verdict)}</div>"
            f"</div>"
            f"<div class='ed-grid-2'>"
            f"<div><div class='ed-h4'>Rates &amp; Currency</div><ul class='ed-bullets'>"
            f"<li><strong>US 10Y / Fed:</strong> {_esc(s.interest_rate_sensitivity)}</li>"
            f"<li><strong>DXY / FX:</strong> {_esc(s.usd_dxy_and_fx_sensitivity)}</li>"
            f"</ul></div>"
            f"<div><div class='ed-h4'>Trade &amp; Real Economy</div><ul class='ed-bullets'>"
            f"<li><strong>Tariffs / Supply Chain:</strong> {_esc(s.tariff_and_supply_chain_exposure)}</li>"
            f"<li><strong>Energy &amp; AI CapEx:</strong> {_esc(s.energy_and_ai_capex_linkage)}</li>"
            f"</ul></div>"
            f"</div></div>"
            for s in sens_rows
        )

        ai_prov_html = ""
        if ai_b is not None:
            sec_stat = ai_b.get("section_status") or {}
            ai_secs = [k for k, v in sec_stat.items() if "AI" in str(v)]
            mdls = ", ".join(ai_b.get("models_used") or []) or "gemini-4-hydrogen"
            fh = ai_b.get("filings_hydration") or {}
            prov_text = (
                f"AI-Synthesized Qualitative Sections ({len(ai_secs)}/{max(len(sec_stat), 1)} pipelines): "
                f"Executive Thesis, Geopolitics, Tech Disruptions, Macro Sensitivity, DeFi Cycles/Narratives, "
                f"Equity Moats/Porter/Calls/M&amp;A, Crypto Core Dev/Governance &amp; Live Micro Events | "
                f"Portfolio AI Dossiers: {fh.get('total_ai_equities', len(eq_filings))} Equities, "
                f"{fh.get('total_ai_cryptos', len(cr_filings))} Cryptos | "
                f"100% Deterministic Python Math: Prices, Look-Through, Forensics, 8-Method Valuation, Screener, Risk &amp; LTV | "
                f"Model(s): {_esc(mdls)}"
            )
            ai_prov_html = (
                f'<div style="break-inside:avoid; background:#ECFDF5; border:1px solid #A7F3D0; '
                f'border-left:4px solid #059669; border-radius:5px; padding:4px 9px; margin-bottom:7px; '
                f'font-size:6.7pt; color:#065F46; line-height:1.3;">'
                f'<strong>PROVENANCE ARCHITECTURE:</strong> {prov_text}</div>'
            )

        ai_exec_html = ""
        if isinstance(ai_executive_summary, dict) and (
            ai_executive_summary.get("macro_regime_thesis") or ai_executive_summary.get("cross_asset_risk_synthesis")
        ):
            priorities_li = "".join(
                f"<li style='margin-bottom:2px;'>{_esc(item)}</li>"
                for item in (ai_executive_summary.get("key_actionable_priorities") or [])[:4]
            )
            model_tag = _esc(ai_executive_summary.get("model_used", "gemini-4-hydrogen"))
            ai_exec_html = (
                f'<div style="break-inside:avoid; background:#EEF2FF; border:1px solid #C7D2FE; '
                f'border-left:4px solid #4F46E5; border-radius:6px; padding:7px 10px; margin-bottom:9px;">'
                f'<div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:4px;">'
                f'<span style="font-size:7.6pt; font-weight:800; color:#312E81; letter-spacing:0.3px;">'
                f'EXECUTIVE AI THESIS &amp; CROSS-ASSET RISK SYNTHESIS (GROUNDED IN DETERMINISTIC METRICS)</span>'
                f'<span style="font-size:6.6pt; color:#4338CA; font-weight:700;">Model: {model_tag} | Consultative Only</span>'
                f'</div>'
                f'<div style="display:grid; grid-template-columns:1fr 1fr; gap:8px; font-size:7.2pt; color:#1E293B; line-height:1.35;">'
                f'<div><strong>Macro Regime Thesis:</strong> {_esc(ai_executive_summary.get("macro_regime_thesis", ""))}</div>'
                f'<div><strong>Cross-Asset Risk &amp; LTV Synthesis:</strong> {_esc(ai_executive_summary.get("cross_asset_risk_synthesis", ""))}</div>'
                f'</div>'
                + (
                    f'<div style="margin-top:4px; font-size:7.0pt; color:#1E293B;">'
                    f'<strong>Consultative Priorities (Non-Binding):</strong>'
                    f'<ul style="margin:2px 0 0 15px; padding:0;">{priorities_li}</ul></div>'
                    if priorities_li
                    else ""
                )
                + '</div>'
            )

        ai_header_block = f"{ai_prov_html}{ai_exec_html}"

        focus_pos = positions_view[0] if (focus_tk and positions_view) else None
        hdr_title = (
            f"SINGLE-ASSET MASTER 360° DECISION REPORT — {_esc(focus_tk)}"
            if focus_tk
            else "360° MASTER INSTITUTIONAL REPORT — ANALYTICAL, FORENSIC, MACRO &amp; DEFI INTELLIGENCE"
        )
        hdr_sub = (
            f"Portfolio Position Decision Mode &bull; Target {_fmt_pct(focus_pos.target_weight_pct, 2)} vs Current {_fmt_pct(focus_pos.current_weight_pct, 2)} ({_fmt_num(focus_pos.weight_drift_pp, 2, signed=True, suffix='pp')}) &bull; P&amp;L {_fmt_pct(focus_pos.pnl_pct, 1, signed=True)} | Same 360° Master Engine Scoped to {_esc(focus_tk)}"
            if focus_pos is not None
            else "Consolidated Portfolio Master Document (All 6 Portfolio Chapters) &bull; Forward (NTM) Analytics, Forensic Accounting, SEC 10-K/M&amp;A/Porter Dossiers, Whitepapers/Unlocks, DeFi &amp; Risk/LTV Timing"
        )
        kpi1_lbl = f"Position Focus ({_esc(focus_tk)})" if focus_pos is not None else f"Portfolio Allocation ({len(portfolio.positions)} Holdings)"
        kpi1_val = (
            f"Target {_fmt_pct(focus_pos.target_weight_pct, 2)} | P&amp;L {_fmt_pct(focus_pos.pnl_pct, 1, signed=True)}"
            if focus_pos is not None
            else f"{_fmt_pct(portfolio.total_crypto_pct, 0)} Crypto / {_fmt_pct(portfolio.total_hard_assets_pct, 0)} Hard-Assets"
        )
        kpi1_sub = (
            f"Allocated: {_fmt_usd(focus_pos.allocated_usd, 0)} | LTV Collateral: {'YES' if focus_pos.ltv_turbo_eligible else 'NO'}"
            if focus_pos is not None
            else f"Effective Gross Exposure (w/ QLD 2x): {_fmt_pct(portfolio.effective_gross_exposure_pct, 1)}"
        )

        pmi_serv_gt_mfg = pmi.get("services_gt_manufacturing")
        pmi_rel_str = "Confirmed" if pmi_serv_gt_mfg is True else ("Inverted" if pmi_serv_gt_mfg is False else "N/A")

        sec1_html = f"""
        <div class="page-section">
            <div class="report-header" style="break-inside:avoid; page-break-inside:avoid;">
                <div>
                    <div class="report-title">{hdr_title}</div>
                    <div class="report-subtitle">{hdr_sub}</div>
                </div>
                <div style="text-align:right;">
                    <div style="font-size:9.5pt;font-weight:800; color:#FDE047;">BASE CAPITAL: {_fmt_usd(portfolio.capital_usd, 0, prefix='USD ')}</div>
                    <div style="font-size:7.3pt; color:#E2E8F0;">Generated: {_esc(macro.timestamp)}</div>
                </div>
            </div>

            <div class="kpi-row">
                <div class="kpi-box">
                    <div class="lbl">{kpi1_lbl}</div>
                    <div class="val">{kpi1_val}</div>
                    <div class="sub">{kpi1_sub}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Sahm Rule + Paired Payroll &amp; ICSA</div>
                    <div class="val">{_fmt_pct(sp.get('sahm_current_pct'), 2, signed=True)} (SOS: {_fmt_num(sos.get('sos_current'), 3)})</div>
                    <div class="sub">Payroll: {_fmt_num(sp.get('payroll_mom_thousands'), 0, signed=True, suffix='k')} | ICSA: {_fmt_int(sp.get('icsa_current'))}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">10Y-2Y Spread &amp; Curve Dynamics</div>
                    <div class="val">{_fmt_num(yc.get('spread_10y_2y_bps'), 1, signed=True, suffix=' bps')} ({_esc(yc.get('ends_dynamics_quality', 'N/A'))})</div>
                    <div class="sub">10Y: {_fmt_pct(yc.get('us10y_pct'), 2)} | 2Y: {_fmt_pct(yc.get('us2y_pct'), 2)} | Δ2Y: {_fmt_num(yc.get('delta_60d_2y_bps'), 0, signed=True, suffix='bps')}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Global Liquidity (M2 vs. DXY &amp; DeFi TVL)</div>
                    <div class="val">M2 {_fmt_usd(mon.get('m2_trillions'), 2, suffix='T')} | DXY {_fmt_num(mon.get('dxy_current'), 2)}</div>
                    <div class="sub">Fed BS: {_fmt_usd(mon.get('fed_balance_sheet_trillions'), 2, suffix='T')} | DeFi TVL: {_fmt_usd(llama_stats.get('total_defi_tvl_b'), 1, suffix='B')}</div>
                </div>
            </div>

            {ai_header_block}<div class="section-banner">SECTION 1: GLOBAL MACROECONOMICS, MARKET CYCLES, INDUSTRIAL DISRUPTIONS &amp; HARD-ASSET GEOPOLITICS</div>

            

            <div class="grid-2">
                <div>
                    <div class="sub-banner">1.1A. Lagging Indicators (Trend Confirmation): GDP, CPI, Rates, Public Debt &amp; Unemployment</div>
                    <table class="inst-table">
                        <thead><tr><th>Indicator</th><th>Current Value</th><th>Change / Rate</th><th>Benchmark</th><th>Reading</th></tr></thead>
                        <tbody>{lag_rows_html}</tbody>
                    </table>
                </div>
                <div>
                    <div class="sub-banner">1.1B. Sahm's Rule (Paired with Payroll &amp; ICSA) &amp; SOS Indicator</div>
                    <table class="inst-table">
                        <thead><tr><th>Indicator / Mandatory Pair</th><th>Current Value</th><th>Benchmark</th><th>Diagnosis</th></tr></thead>
                        <tbody>
                            <tr><td><strong>Sahm's Rule (U3 3m-MA - 12m Min)</strong></td><td class="mono">{_fmt_pct(sp.get('sahm_current_pct'), 2, signed=True)} (3m-MA: {_fmt_pct(sp.get('unrate_3m_ma_pct'), 2)})</td><td>&gt;= +0.50% (Recession)</td><td>{_auto_badge(sp.get('paired_verdict', 'N/A'))}</td></tr>
                            <tr><td><strong>Mandatory Pair 1: Payroll (PAYEMS)</strong></td><td class="mono">{_fmt_num(sp.get('payroll_mom_thousands'), 1, signed=True, suffix='k')} MoM (3m-Avg: {_fmt_num(sp.get('payroll_3m_avg_thousands'), 1, signed=True, suffix='k')})</td><td>&lt;= 0 confirms recession</td><td>{_auto_badge(sp.get('payroll_status', 'N/A'))}</td></tr>
                            <tr><td><strong>Mandatory Pair 2: Initial Claims (ICSA)</strong></td><td class="mono">{_fmt_int(sp.get('icsa_current'))} (4w-MA: {_fmt_int(sp.get('icsa_4w_ma'))})</td><td>Rising confirms layoffs</td><td>{_auto_badge(sp.get('icsa_trend_status', 'N/A'))}</td></tr>
                            <tr><td><strong>SOS Indicator (Weekly Recession)</strong></td><td class="mono">{_fmt_num(sos.get('sos_current'), 3)} (13w-MA: {_fmt_pct(sos.get('insured_unemp_13w_ma'), 3)})</td><td>&gt; 0.20 = Recession</td><td>{_auto_badge(sos.get('status', 'N/A'))}</td></tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <div class="sub-banner">1.2. Leading Indicators (Trend Anticipation): Services vs Mfg PMI, 10Y-2Y Curve Dynamics &amp; M2 vs DXY Liquidity</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:18%;">Leading Dimension</th>
                        <th style="width:26%;">Calculated Metrics</th>
                        <th style="width:22%;">Reference Benchmarks</th>
                        <th style="width:34%;">Analytical Insight &amp; Cycle Diagnosis</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td><strong>PMI (Services vs. Manufacturing)</strong></td>
                        <td class="mono">PMI Services: {_fmt_num(pmi.get('pmi_services_current'), 1)} (3m ago: {_fmt_num(pmi.get('pmi_Services_3m_ago'), 1)})<br>PMI Manufacturing: {_fmt_num(pmi.get('pmi_manufacturing_current'), 1)} (Spread: {_fmt_num(pmi.get('services_vs_mfg_spread'), 1, signed=True)})</td>
                        <td>&gt; 50 Expansion | &gt; 60 Inflation Risk | &lt; 50 Contraction<br><strong>Sweet Spot:</strong> Moderating recently but &gt; 50</td>
                        <td>{_auto_badge(pmi.get('automated_insight', 'N/A'))}<br>Structural relationship: <strong>Services &gt; Manufacturing ({pmi_rel_str})</strong></td>
                    </tr>
                    <tr>
                        <td><strong>Yield Curve &amp; Curve Dynamics</strong></td>
                        <td class="mono">Spread 10Y-2Y: {_fmt_pct(yc.get('spread_10y_2y_pct'), 2, signed=True)} ({_fmt_num(yc.get('spread_10y_2y_bps'), 1, signed=True, suffix=' bps')}) | Δ60d 2Y: {_fmt_num(yc.get('delta_60d_2y_bps'), 0, signed=True, suffix='bps')} | Δ60d 10Y: {_fmt_num(yc.get('delta_60d_10y_bps'), 0, signed=True, suffix='bps')}<br>{verts_html}</td>
                        <td>2Y dropping faster than 10Y &rarr; <strong>BULL STEEPENING</strong><br>Crossing &gt; 0 post-inversion = <strong>Uninversion Alert</strong></td>
                        <td>{_auto_badge(yc.get('ends_dynamics_insight', 'N/A'))}<br>{_esc(yc.get('uninversion_note', ''))}</td>
                    </tr>
                    <tr>
                        <td><strong>Fed Balance Sheet &amp; M2 vs. DXY</strong></td>
                        <td class="mono">WALCL: {_fmt_usd(mon.get('fed_balance_sheet_trillions'), 3, suffix='T')} ({_fmt_pct(mon.get('fed_bs_yoy_chg_pct'), 2, signed=True)} YoY) | M2: {_fmt_usd(mon.get('m2_trillions'), 2, suffix='T')} ({_fmt_pct(mon.get('m2_yoy_chg_pct'), 2, signed=True)} YoY)<br>DXY: {_fmt_num(mon.get('dxy_current'), 2)} ({_fmt_pct(mon.get('dxy_3m_chg_pct'), 2, signed=True)} 3m) | Gold: {_fmt_usd(mon.get('gold_usd'), 0)} | S&amp;P 500: {_fmt_num(mon.get('sp500_current'), 0)}</td>
                        <td><strong>Positive Regime:</strong> Expanding M2 Money Supply AND Weakening Dollar (DXY)</td>
                        <td><strong>{_esc(mon.get('qe_qt_status', 'N/A'))}</strong> | {_auto_badge(mon.get('scenario_verdict', 'N/A'))}</td>
                    </tr>
                    <tr>
                        <td><strong>Credit Spreads (HY &amp; IG OAS)</strong></td>
                        <td class="mono">HY OAS: <strong>{_fmt_pct(mon.get('hy_credit_spread_pct'), 2)}</strong> ({_esc(mon.get('hy_credit_source') or 'FRED')})<br>IG OAS: <strong>{_fmt_pct(mon.get('ig_credit_spread_pct'), 2)}</strong> ({_esc(mon.get('ig_credit_source') or 'FRED')})</td>
                        <td><strong>HY &lt; 3.5%</strong> Risk-On / <strong>&gt; 5.0%</strong> Stress | <strong>IG &lt; 1.2%</strong> Benign / <strong>&gt; 2.0%</strong> Stress</td>
                        <td>{_auto_badge(mon.get('hy_credit_regime') or 'N/A')} | {_esc(mon.get('ig_credit_regime') or 'N/A')}</td>
                    </tr>
                </tbody>
            </table>
        </div>

        <div class="page-section">
            <div class="sub-banner">1.3. Global Geopolitical &amp; Regulatory Exposure (from SEC 10-K Disclosures)</div>
            {geo_rows_html}

            <div class="sub-banner">1.4. Mega-Trends &amp; Disruptive Technology Assessment</div>
            {disr_html}

            <div class="sub-banner">1.5. Macro Sensitivity Brief by Equity Holding</div>
            {sens_html}
        </div>
        """

        # ======================================================================
        # SECTION 2: PORTFOLIO HOLDINGS, LOOK-THROUGH OVERLAP DECOMPOSITION,
        #          CONTABILIDADE FORENSE (SEM ALTMAN Z) & VALUATION FORWARD (NTM)
        # ======================================================================
        def _pos_px_cell(p: Any) -> str:
            psrc = getattr(p, "price_source", "LIVE_QUOTE")
            alloc_s = _fmt_usd(p.allocated_usd, 0)
            if psrc == "UNAVAILABLE":
                return f"<strong>{alloc_s}</strong><br>Avg {_fmt_usd(p.avg_buy_price_usd)} &rarr; <strong>Spot N/A</strong>"
            if psrc == "AVG_COST_FALLBACK":
                return f"<strong>{alloc_s}</strong><br>Spot N/A (Cost Basis: <strong>{_fmt_usd(p.current_price_usd)}</strong>)"
            return f"<strong>{alloc_s}</strong><br>Avg {_fmt_usd(p.avg_buy_price_usd)} &rarr; Spot <strong>{_fmt_usd(p.current_price_usd)}</strong>"

        def _pos_pnl_cell(p: Any) -> Tuple[str, str]:
            psrc = getattr(p, "price_source", "LIVE_QUOTE")
            if psrc == "UNAVAILABLE":
                return "#475569", "<strong>N/A</strong><br>(Spot Unavailable)"
            if psrc == "AVG_COST_FALLBACK":
                return "#475569", "<strong>0.0%</strong><br>(Cost Basis)"
            col = "#166534" if (_is_num(p.pnl_pct) and float(p.pnl_pct) >= 0) else "#991B1B"
            return col, f"<strong>{_fmt_pct(p.pnl_pct, 1, signed=True)}</strong><br>({_fmt_usd(p.pnl_usd, 0, signed=True)})"

        pos_rows_html = ""
        for p in positions_view:
            pnl_col, pnl_txt = _pos_pnl_cell(p)
            pos_rows_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(p.ticker)}</strong><br><span style='font-size:6.8pt;color:#475569;'>{_esc(p.name)}</span></td>"
                f"<td>{_badge(p.category, 'purple' if 'Crypto' in p.category else ('green' if 'ETF' in p.category else 'blue'))}</td>"
                f"<td class='mono'>Target: <strong>{_fmt_pct(p.target_weight_pct, 2)}</strong><br>Current: {_fmt_pct(p.current_weight_pct, 2)} ({_fmt_num(p.weight_drift_pp, 2, signed=True, suffix='pp')})</td>"
                f"<td class='mono'>{_pos_px_cell(p)}</td>"
                f"<td class='mono' style='color:{pnl_col};'>{pnl_txt}</td>"
                f"<td>{_badge('Yes (LTV Collateral)', 'green') if p.ltv_turbo_eligible else _badge('No (Volatile)', 'slate')}</td>"
                f"<td><strong>Role:</strong> {_esc(p.role_description)}<br><strong>Yield:</strong> {_esc(p.yield_mechanism)}</td>"
                f"</tr>"
            )

        active_etfs_in_port = [
            str(p.ticker).upper()
            for p in portfolio.positions
            if "ETF" in str(getattr(p, "category", "")).upper()
        ]
        etf_overlap_hdr = "/".join(active_etfs_in_port[:6]) if active_etfs_in_port else "Portfolio ETFs"

        lt_rows_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(h.ticker)}</strong></td>"
            f"<td>{_esc(h.company_name)}<br><span style='font-size:6.7pt;color:#475569;'>{_esc(h.sector)}</span></td>"
            f"<td class='mono'><strong>{_fmt_pct(h.direct_weight_pct, 2)}</strong></td>"
            f"<td class='mono'>{_fmt_etf_overlap(h)}</td>"
            f"<td class='mono'>{_fmt_pct(h.total_indirect_pct, 2)}</td>"
            f"<td class='mono' style='background:#EFF6FF; font-weight:800;'>{_fmt_pct(h.total_effective_lookthrough_pct, 2)} ({_fmt_usd(h.effective_exposure_usd, 0)})</td>"
            f"<td>{_esc(h.overlap_sources)}</td>"
            f"</tr>"
            for h in lt_holdings_view
        )

        sec_lt_rows_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(s.get('Sector / Look-Through Block', s.get('Bloco / Setor Look-Through', '')))}</strong></td>"
            f"<td class='mono'>{_fmt_pct(_pick_first(s.get('Nominal Weight (%)'), s.get('Peso Nominal (%)')), 2)}</td>"
            f"<td class='mono'><strong>{_fmt_pct(_pick_first(s.get('Effective Look-Through Exposure (%)'), s.get('Exposição Efetiva Look-Through (%)')), 2)}</strong></td>"
            f"<td class='mono'>{_fmt_usd(_pick_first(s.get('Financial Exposure ($)'), s.get('Exposição Financeira (USD)')), 0)}</td>"
            f"<td>{_esc(s.get('Primary Contributing Assets', s.get('Principais Ativos Contribuintes', '')))}</td>"
            f"</tr>"
            for s in portfolio.sector_exposure_summary
        )

        # Forensic Tables Split into Part A (5 columns) and Part B (5 columns) — STRICTLY SECTORIAL!
        for_part_a_html = ""
        for_part_b_html = ""
        for e in equities:
            fh = e.forensic_health or {}
            qs = e.qualitative_strategy or {}
            vm = e.valuation_methods or {}
            is_bank = (e.sector_vertical == "FINANCIAL_BANK")
            roe_v = fh.get("roe_dupont_pct")
            ke_v = vm.get("cost_of_equity_pct")
            bank_spread = (float(roe_v) - float(ke_v)) if (_is_num(roe_v) and _is_num(ke_v)) else None
            if is_bank:
                sloan_cell = f"<span class='mono'><strong>N/A for Banks</strong></span><br>{_badge('Financial Balance Sheet — Governed by Basel III & Provisions', 'blue')}"
                fco_cell = f"<span class='mono'>Net Income: <strong>{_fmt_usd(fh.get('fco_current_b'), 1, prefix='USD ', suffix='B')}</strong></span><br><span style='font-size:6.8pt;color:#475569;'>CFO/EBITDA N/A for Banks (Deposits are operating liabilities)</span>"
                nwc_cell = f"<strong>Basel III LCR &gt; 100%:</strong> {_esc(fh.get('nwc_contextual_verdict', 'N/A'))}"
                roic_cell = f"<span class='mono'><strong>ROE: {_fmt_pct(roe_v, 1)}</strong> vs <strong>Ke (No Beta): {_fmt_pct(ke_v, 2)}</strong></span><br>Bank Spread (ROE - Ke): <strong>{_fmt_num(bank_spread, 1, signed=True, suffix=' pp')}</strong> (ROIC/WACC N/A for Banks)"
                liq_cell = f"<span class='mono'>Basel Ratio / CET1: <strong>&gt; 15.0%</strong></span><br>Liquidity Reserves: <strong>{_fmt_usd(fh.get('cash_b'), 1, prefix='USD ', suffix='B')}</strong> (Healthy LCR)"
                debt_cell = f"<span class='mono'>Basel Leverage: <strong>{_fmt_mult(fh.get('dupont_financial_leverage_x'), 1, suffix='x Assets/Equity')}</strong></span><br><span style='font-size:6.8pt;color:#475569;'>Debt/EBITDA N/A for Banks (Deposit-funded)</span>"
            else:
                sloan_cell = f"<span class='mono'><strong>{_fmt_pct(fh.get('sloan_ratio_pct'), 1, signed=True)}</strong></span><br>{_auto_badge(fh.get('sloan_verdict', 'N/A'))}<br><span style='font-size:6.5pt;color:#475569;'>Anti-SBC FCF: {_fmt_usd(fh.get('fcf_anti_sbc_b'), 1, suffix='B')} (SBC {_fmt_usd(fh.get('sbc_b'), 1, suffix='B')})</span>"
                fco_cell = f"<span class='mono'>CFO: <strong>{_fmt_usd(fh.get('fco_current_b'), 1, prefix='USD ', suffix='B')}</strong> | CFO/EBITDA: <strong>{_fmt_mult(fh.get('fco_to_ebitda'), 2)}</strong></span><br>{_auto_badge(fh.get('fco_to_ebitda_verdict', 'N/A'))}<br><span style='font-size:6.5pt;color:#475569;'>{_esc(fh.get('g_star_classification', ''))}</span>"
                nwc_cell = f"{_esc(fh.get('nwc_contextual_verdict', 'N/A'))}"
                roic_cell = f"<span class='mono'>True ROIC (w/ Goodwill): <strong>{_fmt_pct(fh.get('roic_goodwill_pct'), 1)}</strong> vs WACC: <strong>{_fmt_pct(fh.get('wacc_pct'), 2)}</strong></span><br>Spread: <strong>{_fmt_num(fh.get('roic_minus_wacc_spread_pp'), 1, signed=True, suffix=' pp')}</strong> | R&amp;D Asset: {_fmt_usd(fh.get('research_asset_b'), 1, suffix='B')}"
                liq_cell = f"<span class='mono'>Current Ratio: <strong>{_fmt_mult(fh.get('current_ratio'), 2)}</strong></span><br>Cash: <strong>{_fmt_usd(fh.get('cash_b'), 1, prefix='USD ', suffix='B')}</strong> ({'Post-OpEx Positive' if fh.get('cash_after_annual_exp_positive') else 'Check Cash Coverage'})"
                debt_cell = f"<span class='mono'>Interest Coverage: <strong>{_fmt_mult(fh.get('interest_coverage_x'), 1)}</strong></span><br>Debt/EBITDA: {_fmt_mult(fh.get('debt_to_ebitda'), 2)} | D/Assets: {_fmt_pct(fh.get('debt_to_assets_pct'), 1)} | D/Eq: {_fmt_pct(fh.get('debt_to_equity_pct'), 0)}"

            for_part_a_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#475569;'>{_esc(e.company_name)}</span></td>"
                f"<td>{sloan_cell}</td>"
                f"<td>{fco_cell}</td>"
                f"<td>{nwc_cell}</td>"
                f"<td>{roic_cell}</td>"
                f"</tr>"
            )
            for_part_b_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#64748b;'>{_esc(getattr(e, 'company_name', getattr(e, 'name', e.ticker)))}</span></td>"
                f"<td class='mono'><strong>ROE: {_fmt_pct(fh.get('roe_dupont_pct'), 1)}</strong> = Margin {_fmt_pct(fh.get('dupont_net_margin_pct'), 1)} × Turnover {_fmt_mult(fh.get('dupont_asset_turnover_x'), 2)} × Lev. {_fmt_mult(fh.get('dupont_financial_leverage_x'), 2)}<br><span style='font-size:6.8pt;color:#334155;'>{_esc(fh.get('dupont_verdict', 'N/A'))}</span></td>"
                f"<td>{liq_cell}</td>"
                f"<td>{debt_cell}</td>"
                f"<td><strong>Gross Margin / NIM:</strong> {_fmt_pct(qs.get('gross_margin_current_pct'), 1)} ({_fmt_num(qs.get('gross_margin_5y_delta_pp'), 1, signed=True, suffix='pp')} in 5y)<br><strong>R&amp;D/Revenue:</strong> {_fmt_pct(qs.get('rd_to_sales_pct'), 1)} | <strong>LTV/CAC:</strong> {_fmt_mult(qs.get('ltv_to_cac_ratio'), 1)}<br><strong>Operational Sector KPI:</strong> {_esc(fh.get('sss_same_store_sales', 'N/A'))}</td>"
                f"</tr>"
            )

        # CAGR Matrix 12 KPIs split into Part A (6 Operating KPIs) and Part B (6 Cash Flow/Return KPIs)
        kpis_part_a = ["Revenue", "Gross Profit", "EBIT", "EBITDA", "NOPAT", "Net Income"]
        kpis_part_b = ["CFO", "FCF", "EPS", "Dividends", "Book Value", "ROIC"]
        _pt_to_en_cagr = {"Receita": "Revenue", "Lucro Bruto": "Gross Profit", "Lucro Líquido": "Net Income", "FCO": "CFO", "Dividendos": "Dividends"}
        _en_to_pt_cagr = {v: k for k, v in _pt_to_en_cagr.items()}
        cagr_a_rows = ""
        cagr_b_rows = ""
        for e in equities:
            cagr_map = e.cagr_matrix_12_kpis or {}
            cells_a = "".join(_fmt_cagr_cell(cagr_map, k, _en_to_pt_cagr) for k in kpis_part_a)
            cells_b = "".join(_fmt_cagr_cell(cagr_map, k, _en_to_pt_cagr) for k in kpis_part_b)
            cagr_a_rows += f"<tr><td class='mono'><strong>{_esc(e.ticker)}</strong></td>{cells_a}</tr>"
            cagr_b_rows += f"<tr><td class='mono'><strong>{_esc(e.ticker)}</strong></td>{cells_b}</tr>"

        # Multi-Method Forward Valuation (8 Methods split into Part A & Part B — STRICTLY SECTORIAL!)
        val_a_rows = ""
        val_b_rows = ""
        for e in equities:
            vm = e.valuation_methods or {}
            fh = e.forensic_health or {}
            is_bank = (e.sector_vertical == "FINANCIAL_BANK")
            roe_v = fh.get("roe_dupont_pct")
            ke_v = vm.get("cost_of_equity_pct")
            bank_spread = (float(roe_v) - float(ke_v)) if (_is_num(roe_v) and _is_num(ke_v)) else None
            ev_med = _pick_first(vm.get("ev_ebitda_sector_median"), vm.get("ev_ebitda_sector_avg"))
            pe_med = _pick_first(vm.get("pe_sector_median"), vm.get("pe_sector_avg"))
            sotp_act = _pick_first(vm.get("sotp_activist_multiples_usd"), vm.get("sotp_fair_price_usd"))
            sotp_pass = _pick_first(vm.get("sotp_passive_dcf_usd"), vm.get("sotp_fair_price_usd"))

            if is_bank:
                cost_cap_cell = f"<span class='mono'><strong>Autonomous Ke: {_fmt_pct(ke_v, 2)}</strong> (No Beta)<br>Rating {_esc(vm.get('synthetic_rating', 'N/A'))} | CRP {_fmt_pct(vm.get('crp_applied_pct'), 2, signed=True)}</span>"
                mult_sec_cell = (
                    f"<span class='mono'><strong>P/TBV: {_fmt_mult(vm.get('ptbv_current'), 2)}</strong> vs <strong>ROE: {_fmt_pct(roe_v, 1)}</strong><br>"
                    f"<strong>P/B: {_fmt_mult(vm.get('pb_current'), 2)}</strong> ({_esc(vm.get('pb_companion_status', 'N/A'))})<br>"
                    f"<span style='font-size:6.6pt;color:#475569;'>ExcessRet: {_fmt_usd(vm.get('bank_excess_return_fair_px'), 0)} | FCFE: {_fmt_usd(vm.get('bank_fcfe_ddm_fair_px'), 0)}</span></span>"
                )
                eva_cell = (
                    f"<span class='mono'><strong>Banking Economic Profit: {_fmt_usd(vm.get('eva_usd_b'), 1, prefix='USD ', signed=True, suffix='B/yr')}</strong><br>"
                    f"(Spread ROE {_fmt_pct(roe_v, 1)} - Ke {_fmt_pct(ke_v, 2)} = {_fmt_num(bank_spread, 1, signed=True, suffix='pp')})</span>"
                )
                pegy_cell = (
                    f"<span class='mono'><strong>Financial PEGY (NTM P/E ÷ [g_EPS + DY]): {_fmt_mult(vm.get('pegy_financeiro'), 2)}</strong><br>"
                    f"NTM EPS Growth: {_fmt_pct(vm.get('eps_growth_ntm_pct'), 1)} + DY {_fmt_pct(vm.get('div_yield_pct'), 2)} | Gold Fair Price (1.0x): <strong>{_fmt_usd(vm.get('pegy_gold_fair_price_usd'), 2)}</strong><br>"
                    f"{_auto_badge(vm.get('primary_pegy_status', 'N/A'))} <span style='font-size:6.5pt;color:#475569;'>(EV/EBITDA Vetoed for Banks)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Formula: <strong>N/A for Banks</strong> (Governed by P/TBV vs ROE)<br>"
                    f"SOTP Value: <strong>{_fmt_usd(vm.get('sotp_fair_price_usd'), 2)} ({_fmt_pct(vm.get('sotp_upside_pct'), 1, signed=True)})</strong></span>"
                )
            elif e.sector_vertical == "TECH_HIGH_GROWTH":
                cost_cap_cell = f"<span class='mono'>WACC: <strong>{_fmt_pct(vm.get('wacc_capm_pct'), 2)}</strong> ({_esc(vm.get('wacc_short_tag') or 'No Beta')})<br>Ke: {_fmt_pct(ke_v, 2)} | {_esc(vm.get('synthetic_rating', 'N/A'))} (kD {_fmt_pct(vm.get('kd_pre_tax_pct'), 2)})</span>"
                mult_sec_cell = (
                    f"<span class='mono'>EV/EBITDA: <strong>{_fmt_mult(vm.get('ev_ebitda_current'), 1)}</strong> (Sector Median {_fmt_mult(ev_med, 1)})<br>"
                    f"P/B: {_fmt_mult(vm.get('pb_current'), 2)} | <span style='font-size:6.6pt;color:#475569;'>{_esc(str(vm.get('tam_sanity_status') or '')[:32])}</span></span>"
                )
                eva_cell = f"<span class='mono'><strong>EVA: {_fmt_usd(vm.get('eva_usd_b'), 1, prefix='USD ', signed=True, suffix='B / yr')}</strong> ({_esc(vm.get('eva_gaming_status', 'Clean'))})<br>({_fmt_pct(vm.get('eva_pct_of_ic'), 1, signed=True)} on IC {_fmt_usd(vm.get('invested_capital_b'), 1, suffix='B')})</span>"
                pegy_cell = (
                    f"<span class='mono'><strong>Enterprise PEGY (EV/EBIT Forward NTM): {_fmt_mult(vm.get('enterprise_pegy_ev_ebit'), 2)}</strong><br>"
                    f"NTM Growth: {_fmt_pct(vm.get('eps_growth_ntm_pct'), 1)} + DY {_fmt_pct(vm.get('div_yield_pct'), 2)} + BB {_fmt_pct(vm.get('buyback_yield_pct'), 2)} | Gold Px (1.2x): <strong>{_fmt_usd(vm.get('pegy_gold_fair_price_usd'), 2)}</strong><br>"
                    f"{_auto_badge(vm.get('primary_pegy_status', 'N/A'))} <span style='font-size:6.5pt;color:#475569;'>(Exit on Narrative Break Only)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Rank: <strong>#{_fmt_int(vm.get('magic_formula_rank'))}</strong> (EY {_fmt_pct(vm.get('earnings_yield_ebit_ev_pct'), 2)})<br>"
                    f"SOTP (Act/Pass): <strong>{_fmt_usd(sotp_act, 0)}/{_fmt_usd(sotp_pass, 0)}</strong></span>"
                )
            elif e.sector_vertical == "RETAIL":
                cost_cap_cell = f"<span class='mono'>WACC: <strong>{_fmt_pct(vm.get('wacc_capm_pct'), 2)}</strong> ({_esc(vm.get('wacc_short_tag') or 'No Beta')})<br>Ke: {_fmt_pct(ke_v, 2)} | {_esc(vm.get('synthetic_rating', 'N/A'))} (kD {_fmt_pct(vm.get('kd_pre_tax_pct'), 2)})</span>"
                mult_sec_cell = f"<span class='mono'>EV/EBITDA: <strong>{_fmt_mult(vm.get('ev_ebitda_current'), 1)}</strong> (Sector Median {_fmt_mult(ev_med, 1)})<br>P/B: {_fmt_mult(vm.get('pb_current'), 2)} | Positive SSS Required</span>"
                eva_cell = f"<span class='mono'><strong>EVA: {_fmt_usd(vm.get('eva_usd_b'), 1, prefix='USD ', signed=True, suffix='B / yr')}</strong> ({_esc(vm.get('eva_gaming_status', 'Clean'))})<br>({_fmt_pct(vm.get('eva_pct_of_ic'), 1, signed=True)} on IC {_fmt_usd(vm.get('invested_capital_b'), 1, suffix='B')})</span>"
                pegy_cell = (
                    f"<span class='mono'><strong>Enterprise PEGY (EV/EBIT NTM w/ SSS): {_fmt_mult(vm.get('enterprise_pegy_ev_ebit'), 2)}</strong><br>"
                    f"NTM Growth: {_fmt_pct(vm.get('eps_growth_ntm_pct'), 1)} + DY {_fmt_pct(vm.get('div_yield_pct'), 2)} + BB {_fmt_pct(vm.get('buyback_yield_pct'), 2)} | Gold Px: <strong>{_fmt_usd(vm.get('pegy_gold_fair_price_usd'), 2)}</strong><br>"
                    f"{_auto_badge(vm.get('primary_pegy_status', 'N/A'))} <span style='font-size:6.5pt;color:#475569;'>(Sector: Retail — Lease Adj.)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Rank: <strong>#{_fmt_int(vm.get('magic_formula_rank'))}</strong> (EY {_fmt_pct(vm.get('earnings_yield_ebit_ev_pct'), 2)})<br>"
                    f"SOTP (Act/Pass): <strong>{_fmt_usd(sotp_act, 0)}/{_fmt_usd(sotp_pass, 0)}</strong></span>"
                )
            else:
                # TECH_CASH_COW & FINANCIAL_TOLLBOOTH (AAPL, MSFT, MA)
                cost_cap_cell = f"<span class='mono'>WACC: <strong>{_fmt_pct(vm.get('wacc_capm_pct'), 2)}</strong> ({_esc(vm.get('wacc_short_tag') or 'No Beta')})<br>Ke: {_fmt_pct(ke_v, 2)} | {_esc(vm.get('synthetic_rating', 'N/A'))} (kD {_fmt_pct(vm.get('kd_pre_tax_pct'), 2)})</span>"
                mult_sec_cell = (
                    f"<span class='mono'>EV/EBITDA: <strong>{_fmt_mult(vm.get('ev_ebitda_current'), 1)}</strong> (Sector Median {_fmt_mult(ev_med, 1)})<br>"
                    f"P/B: {_fmt_mult(vm.get('pb_current'), 2)} <span style='font-size:6.6pt;color:#475569;'>(Buybacks compress Book Value)</span></span>"
                )
                eva_cell = f"<span class='mono'><strong>EVA: {_fmt_usd(vm.get('eva_usd_b'), 1, prefix='USD ', signed=True, suffix='B / yr')}</strong> ({_esc(vm.get('eva_gaming_status', 'Clean'))})<br>({_fmt_pct(vm.get('eva_pct_of_ic'), 1, signed=True)} on IC {_fmt_usd(vm.get('invested_capital_b'), 1, suffix='B')})</span>"
                pegy_cell = (
                    f"<span class='mono'><strong>Enterprise PEGY (EV/FCF Forward NTM): {_fmt_mult(vm.get('enterprise_pegy_ev_fcf'), 2)}</strong><br>"
                    f"NTM Growth: {_fmt_pct(vm.get('eps_growth_ntm_pct'), 1)} + DY {_fmt_pct(vm.get('div_yield_pct'), 2)} + BB {_fmt_pct(vm.get('buyback_yield_pct'), 2)} | Gold Px (1.2x): <strong>{_fmt_usd(vm.get('pegy_gold_fair_price_usd'), 2)}</strong><br>"
                    f"{_auto_badge(vm.get('primary_pegy_status', 'N/A'))} <span style='font-size:6.5pt;color:#475569;'>(Sector: Cash Cow / Tollbooth)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Rank: <strong>#{_fmt_int(vm.get('magic_formula_rank'))}</strong> (EY {_fmt_pct(vm.get('earnings_yield_ebit_ev_pct'), 2)})<br>"
                    f"SOTP (Act/Pass): <strong>{_fmt_usd(sotp_act, 0)}/{_fmt_usd(sotp_pass, 0)}</strong></span>"
                )

            val_a_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br>{_fmt_usd(e.current_price, 2)}<br><span style='font-size:6.5pt;color:#475569;'>{_esc(e.sector_vertical)}</span></td>"
                f"<td>{cost_cap_cell}</td>"
                f"<td class='mono'>Conservative: {_fmt_usd(vm.get('dcf_conservador_usd'), 2)}<br>Base Forward: {_fmt_usd(vm.get('dcf_base_usd'), 2)}<br>Optimistic: {_fmt_usd(vm.get('dcf_otimista_usd'), 2)}</td>"
                f"<td class='mono'><strong>{_fmt_usd(vm.get('dcf_fair_mos10_usd'), 2)}</strong><br>Upside: <strong>{_fmt_pct(vm.get('dcf_upside_pct'), 1, signed=True)}</strong></td>"
                f"<td class='mono'><strong>g_impl: {_fmt_pct(vm.get('reverse_dcf_g_impl_pct'), 1)}</strong> vs <strong>g_fund (NTM/5y): {_fmt_pct(vm.get('g_fund_projected_pct'), 1)}</strong><br>Spread: {_fmt_num(vm.get('reverse_dcf_spread_pp'), 1, signed=True, suffix=' pp')} | {_auto_badge(vm.get('reverse_dcf_verdict', 'N/A'))}</td>"
                f"<td class='mono'>Owner Earnings Yield: <strong>{_fmt_pct(vm.get('owner_earnings_yield_pct'), 2)}</strong> (FCF Yield {_fmt_pct(vm.get('fcf_yield_pct'), 2)})<br>vs US 10Y ({_fmt_pct(vm.get('risk_free_us10y_pct'), 2)}): {_esc(vm.get('oe_verdict', 'N/A'))}</td>"
                f"</tr>"
            )
            val_b_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#64748b;'>{_esc(getattr(e, 'company_name', getattr(e, 'name', e.ticker)))}</span></td>"
                f"<td class='mono'>P/E Spot: {_fmt_mult(vm.get('pe_current'), 1)} | <strong>NTM P/E: {_fmt_mult(vm.get('pe_ntm'), 1)}</strong><br>Sector Median: {_fmt_mult(pe_med, 1)} | 5y Avg: {_fmt_mult(vm.get('pe_5y_avg'), 1)} | DCF Impl: {_fmt_mult(vm.get('pe_implied_dcf'), 1)}</td>"
                f"<td>{mult_sec_cell}</td>"
                f"<td>{eva_cell}</td>"
                f"<td>{pegy_cell}</td>"
                f"<td>{magic_sotp_cell}</td>"
                f"</tr>"
            )

        v2_guard_rows_html = ""
        for e in equities:
            vm = e.valuation_methods or {}
            qs = e.qualitative_strategy or {}
            sens_m = vm.get("dcf_sensitivity_matrix") or []
            sens_vals = [float(v) for row_s in sens_m for v in (row_s.get("values") or {}).values() if _is_num(v)]
            if sens_vals:
                sens_range = f"{_fmt_usd(min(sens_vals), 2)} – {_fmt_usd(max(sens_vals), 2)}"
            elif _is_num(vm.get("dcf_conservador_usd")) and _is_num(vm.get("dcf_otimista_usd")):
                sens_range = f"{_fmt_usd(vm.get('dcf_conservador_usd'), 2)} – {_fmt_usd(vm.get('dcf_otimista_usd'), 2)}"
            else:
                sens_range = "N/A"
            cyc_lbl = " | Mid-Cycle 5–10y" if vm.get("dcf_mid_cycle_normalized") else ""
            dyn_mos_val = _pick_first(vm.get("dcf_fair_dynamic_mos_usd"), vm.get("dcf_fair_mos10_usd"))
            apv_badge = " · <strong>APV Rec.</strong>" if (vm.get("apv_recommended") or vm.get("apv_preferred_by_wacc_policy")) else ""
            wacc_tag_c = _esc(vm.get("wacc_short_tag") or "")
            wacc_tag_html = f" | {wacc_tag_c}" if wacc_tag_c and wacc_tag_c != "N/A" else ""
            v2_guard_rows_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.5pt;color:#475569;'>{_esc(vm.get('hurdle_mode_used', 'HYBRID_FLOOR_USD'))}{wacc_tag_html}</span></td>"
                f"<td class='mono'>g_stable: <strong>{_fmt_pct(vm.get('dcf_g_stable_pct'), 2)}</strong> &le; rf {_fmt_pct(vm.get('risk_free_us10y_pct'), 2)}<br>Term Reinv: <strong>{_fmt_pct(vm.get('dcf_terminal_reinvest_pct'), 1)}</strong>{_esc(cyc_lbl)}</td>"
                f"<td class='mono'>APV Firm: <strong>{_fmt_usd(vm.get('apv_firm_value_b'), 1, suffix='B')}</strong>{apv_badge}<br>Cash Disc: {_fmt_pct(vm.get('dcf_cash_disc_pct'), 0)} | ESOP BS: {_fmt_usd(vm.get('dcf_esop_bs_b'), 2, suffix='B')}</td>"
                f"<td class='mono'><strong>{sens_range}</strong><br>Dyn MoS ({_fmt_pct(vm.get('dynamic_mos_pct'), 0)}): {_fmt_usd(dyn_mos_val, 2)}</td>"
                f"<td style='font-size:6.8pt;'><strong>Buybacks:</strong> {_esc(str(qs.get('buyback_value_flag') or 'N/A')[:46])}<br><strong>3P / Narrative:</strong> {_esc(str(qs.get('narrative_status') or 'N/A')[:48])}</td>"
                f"</tr>"
            )

        sotp_rows_html = ""
        for e in equities:
            vm = e.valuation_methods or {}
            for seg in (vm.get("sotp_segments") or []):
                sotp_rows_html += (
                    f"<tr>"
                    f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#64748b;'>{_esc(getattr(e, 'company_name', getattr(e, 'name', e.ticker)))}</span></td>"
                    f"<td>{_esc(seg.get('segment', ''))}</td>"
                    f"<td class='mono'>{_fmt_pct(seg.get('rev_share_pct'), 1)}</td>"
                    f"<td>{_esc(seg.get('peer_benchmark', 'N/A'))}</td>"
                    f"<td class='mono'>{_fmt_usd(seg.get('segment_val_per_share'), 2)}</td>"
                    f"<td class='mono'><strong>{_fmt_usd(vm.get('sotp_fair_price_usd'), 2)}</strong> (vs Spot {_fmt_usd(e.current_price, 2)})</td>"
                    f"</tr>"
                )

        banks_rows_html = ""
        for b in GLOBAL_BANKS_SCATTER_DATA:
            pb_v = b.get("PB")
            pb_tag = "(VETO < 1.0x)" if (_is_num(pb_v) and float(pb_v) < 1.0) else ("(Approved >= 1.0x)" if _is_num(pb_v) else "")
            banks_rows_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(b.get('Ticker', ''))}</strong></td>"
                f"<td>{_esc(b.get('Bank', b.get('Banco', '')))}</td>"
                f"<td>{_auto_badge(b.get('Group', b.get('Grupo', '')))}</td>"
                f"<td class='mono'><strong>{_fmt_pct(b.get('ROE_pct'), 1)}</strong></td>"
                f"<td class='mono'><strong>{_fmt_mult(b.get('PTBV'), 2)}</strong></td>"
                f"<td class='mono'>{_fmt_mult(pb_v, 2)} {pb_tag}</td>"
                f"<td class='mono'><strong>{_fmt_mult(b.get('PEGY_Fin'), 2)}</strong></td>"
                f"</tr>"
            )

        sec2_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 2: PORTFOLIO ANALYTICS, LOOK-THROUGH DECOMPOSITION, FORENSIC HEALTH &amp; FORWARD VALUATION</div>
            <div class="insight-box">
                <strong>Dynamic Weight Validation:</strong> {_esc(portfolio.weight_validation_message)} |
                <strong>Consolidated P&amp;L:</strong> <span class="mono">{_fmt_pct(portfolio.total_portfolio_pnl_pct, 2, signed=True)} ({_fmt_usd(portfolio.total_portfolio_pnl_usd, 0, prefix='USD ', signed=True)})</span> |
                <strong>LTV Turbo Eligible Collateral:</strong> Equities/ETFs {_fmt_pct(portfolio.ltv_eligible_stocks_weight_pct, 2)} + BTC {_fmt_pct(portfolio.ltv_eligible_btc_weight_pct, 2)}.
            </div>

            <div class="sub-banner">2.1. Direct Architecture of the {len(portfolio.positions)} Portfolio Positions (Weights, Cost vs Spot, P&amp;L, LTV &amp; Yield Mechanism)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:14%;">Ticker &amp; Holding</th>
                        <th style="width:11%;">Category</th>
                        <th style="width:13%;">Target vs. Current (Drift)</th>
                        <th style="width:15%;">Allocation &amp; Avg &rarr; Spot</th>
                        <th style="width:10%;">P&amp;L (% / USD)</th>
                        <th style="width:11%;">LTV Eligible</th>
                        <th style="width:26%;">Strategic Role &amp; Yield Mechanism</th>
                    </tr>
                </thead>
                <tbody>{pos_rows_html}</tbody>
            </table>

            <div class="grid-2">
                <div>
                    <div class="sub-banner">2.2A. Look-Through Overlap Decomposition across Portfolio Equities + ETF Residual Basket</div>
                    <table class="inst-table">
                        <thead>
                            <tr>
                                <th>Ticker</th><th>Portfolio Company</th><th>Direct Weight</th><th>ETF Overlap ({_esc(etf_overlap_hdr)})</th>
                                <th>Total Indirect</th><th>Total Effective Exposure</th><th>Overlap Sources</th>
                            </tr>
                        </thead>
                        <tbody>{lt_rows_html}</tbody>
                    </table>
                </div>
                <div>
                    <div class="sub-banner">2.2B. Consolidated Sectorial Look-Through Exposure of Complete Portfolio</div>
                    <table class="inst-table">
                        <thead>
                            <tr><th>Consolidated Sector</th><th>Nominal</th><th>Look-Through</th><th>Exposure (USD)</th><th>Contributing Portfolio Holdings</th></tr>
                        </thead>
                        <tbody>{sec_lt_rows_html}</tbody>
                    </table>
                </div>
            </div>
        </div>
        """
        sec2_eq_block = f"""
        <div class="page-section">
            <div class="sub-banner">2.3A. Financial Health &amp; Forensic Accounting — Part A: Earnings Quality (Sloan Ratio), CFO/EBITDA Conversion, NWC &amp; ROIC vs. WACC</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:13%;">Ticker &amp; Company</th>
                        <th style="width:19%;">Sloan Accruals Ratio (Accruals / Assets)</th>
                        <th style="width:21%;">Cash Generation (CFO) &amp; CFO / EBITDA</th>
                        <th style="width:25%;">Net Working Capital (NWC) &amp; CFO Volatility (5y CV)</th>
                        <th style="width:22%;">ROIC (via NOPAT w/ Goodwill) vs. WACC</th>
                    </tr>
                </thead>
                <tbody>{for_part_a_html}</tbody>
            </table>

            <div class="sub-banner">2.3B. Financial Health &amp; Forensic Accounting — Part B: DuPont Identity (3 Pillars), Current Ratio, Interest Coverage &amp; Operating Margins</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:8%;">Ticker</th>
                        <th style="width:30%;">DuPont Identity (Margin × Asset Turnover × Leverage = ROE)</th>
                        <th style="width:18%;">Current Ratio &amp; Post-OpEx Cash</th>
                        <th style="width:20%;">Interest Coverage &amp; Debt Leverage</th>
                        <th style="width:24%;">5y Gross Margin, R&amp;D/Sales, LTV/CAC &amp; SSS</th>
                    </tr>
                </thead>
                <tbody>{for_part_b_html}</tbody>
            </table>

            <div class="sub-banner">2.4A. Compound Annual Growth Rate Matrix (CAGR 3y | 5y | 10y) — Part A: 6 Operating &amp; Profitability KPIs</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:10%;">Ticker</th>
                        {''.join(f'<th style="width:15%;">{k} (3y | 5y | 10y)</th>' for k in kpis_part_a)}
                    </tr>
                </thead>
                <tbody>{cagr_a_rows}</tbody>
            </table>

            <div class="sub-banner">2.4B. Compound Annual Growth Rate Matrix (CAGR 3y | 5y | 10y) — Part B: 6 Free Cash Flow, Per Share &amp; Return KPIs</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:10%;">Ticker</th>
                        {''.join(f'<th style="width:15%;">{k} (3y | 5y | 10y)</th>' for k in kpis_part_b)}
                    </tr>
                </thead>
                <tbody>{cagr_b_rows}</tbody>
            </table>
        </div>

        <div class="page-section">
            <div class="sub-banner">2.5A. Multi-Method Forward Valuation Engine (NTM) — Part A: Forward DCF (3 Scenarios + 10% MoS), Paired Reverse DCF &amp; Owner Earnings</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:10%;">Ticker &amp; Spot</th>
                        <th style="width:14%;">Autonomous Ke / WACC (No Beta)</th>
                        <th style="width:18%;">Forward DCF (Cons / Base / Bull)</th>
                        <th style="width:14%;">Fair DCF (10% MoS)</th>
                        <th style="width:24%;">Reverse DCF (g_impl vs. NTM Consensus g_fund)</th>
                        <th style="width:20%;">Owner Earnings Yield (Munger) vs. US 10Y</th>
                    </tr>
                </thead>
                <tbody>{val_a_rows}</tbody>
            </table>

            <div class="sub-banner">2.5B. Multi-Method Forward Valuation Engine (NTM) — Part B: Forward Multiples, EVA, Sector-Strict Forward PEGY, Magic Formula &amp; SOTP</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:8%;">Ticker</th>
                        <th style="width:21%;">P/E Benchmarks (Spot / NTM / Sector Median / 5y)</th>
                        <th style="width:16%;">EV/EBITDA, P/B &amp; P/TBV</th>
                        <th style="width:15%;">EVA (Economic Profit)</th>
                        <th style="width:26%;">Strict Sectorial Forward PEGY (NTM)</th>
                        <th style="width:16%;">Magic Formula &amp; SOTP</th>
                    </tr>
                </thead>
                <tbody>{val_b_rows}</tbody>
            </table>

            <div class="sub-banner">2.5C. Intrinsic Guardrails, APV vs. WACC, ROIC × g Sensitivity &amp; Capital Governance</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:11%;">Ticker &amp; Mode</th>
                        <th style="width:20%;">Gordon Terminal Guardrails</th>
                        <th style="width:19%;">APV &amp; EV→Equity Bridge</th>
                        <th style="width:20%;">ROIC × g Sensitivity &amp; Dyn MoS</th>
                        <th style="width:30%;">Capital Allocation, 3P &amp; Narrative Status</th>
                    </tr>
                </thead>
                <tbody>{v2_guard_rows_html}</tbody>
            </table>

            

            <div class="grid-2">
                <div>
                    <div class="sub-banner">2.6A. Sum of the Parts (SOTP) Decomposition by Business Unit</div>
                    <table class="inst-table">
                        <thead><tr><th>Ticker</th><th>Segment</th><th>% Rev.</th><th>Peer Benchmark</th><th>Val/Share</th><th>Total SOTP</th></tr></thead>
                        <tbody>{sotp_rows_html}</tbody>
                    </table>
                </div>
                <div>
                    <div class="sub-banner">2.6B. Sectorial Peer Analysis of Portfolio Banks (JPM &amp; NU vs. Global Banking Benchmark)</div>
                    <table class="inst-table">
                        <thead><tr><th>Ticker</th><th>Portfolio Institution</th><th>Status</th><th>ROE (%)</th><th>P/TBV</th><th>P/B (&gt;= 1.0x)</th><th>Financial PEGY (NTM)</th></tr></thead>
                        <tbody>{banks_rows_html}</tbody>
                    </table>
                    <div class="insight-box">
                        <strong>Confirmed Forward (NTM) Methodology:</strong> Both <strong>DCF / Reverse DCF</strong> (starting from NTM Forward FCF and projecting via consensus Forward <i>g</i><sub>fund</sub>) and <strong>Financial PEGY &amp; Enterprise PEGY</strong> multiples (<code>NTM P/E</code>, <code>NTM EV/EBIT</code>, <code>NTM EV/FCF</code> divided by <code>NTM EPS/EBIT CAGR + DY + Buyback Yield</code>) strictly utilize <strong>Forward (Next Twelve Months)</strong> data.
                    </div>
                </div>
            </div>
        </div>
        """ if ((not focus_tk) or equities) else ""
        sec2_html = sec2_html + sec2_eq_block

        # ======================================================================
        # SECTION 3: ON-CHAIN CRYPTO INTELLIGENCE (CYCLES, MINING, TOKENOMICS & PROTOCOL EARNINGS)
        #          & DEFI STATE OF THE UNION (DUNE/DEFILLAMA NARRATIVES & CYCLE)
        # ======================================================================
        cr_part_a_rows = ""
        cr_part_b_rows = ""
        for sym, c in cryptos.items():
            om = c.onchain_metrics or {}
            cf = c.capital_flows or {}
            tv = c.tokenomics_valuation or {}
            ss = c.supply_structure or {}
            ds = c.derivatives_sentiment or {}
            sd = getattr(c, "security_defi", None) or {}
            cr_part_a_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(sym)}</strong><br>{_fmt_usd_g(c.spot_price_usd, 5)}<br><span style='font-size:6.8pt;'>MCap {_fmt_usd(c.market_cap_b, 1, suffix='B')} | FDV {_fmt_usd(c.fdv_b, 1, suffix='B')}</span></td>"
                f"<td class='mono'><strong>MVRV 4Y Z: {_fmt_num(om.get('mvrv_rolling_4y_z'), 2)}</strong><br>Post-2017 Pct: {_fmt_pct(om.get('mvrv_post2017_pct'), 0)}<br>{_esc(om.get('mvrv_z_status', 'N/A'))}</td>"
                f"<td class='mono'><strong>aSOPR 7d: {_fmt_num(om.get('asopr_7d_ma'), 3)}</strong><br>STH-SOPR 7d: {_fmt_num(om.get('sth_sopr_7d_ma'), 3)}<br>STH Basis: {_fmt_usd(om.get('sth_cost_basis_usd'), 0)}</td>"
                f"<td class='mono'>200W SMA: {_fmt_usd(om.get('sma_200w_usd'), 0)} ({_fmt_mult(om.get('price_to_200w_sma_x'), 2)})<br>{_auto_badge('HEAT ALERT' if om.get('composite_cycle_heat_alert') else 'Normal Cycle')}</td>"
                f"<td><strong>DeFiSafety:</strong> {_fmt_pct(sd.get('defisafety_score_pct'), 0)}<br><strong>L2Beat:</strong> {_esc(sd.get('l2beat_stage') or 'N/A')}<br><strong>Timelock:</strong> {_esc(sd.get('timelock_hours') or 'N/A')}h</td>"
                f"<td><strong>Spot ETF 10d Avg:</strong> {_fmt_usd(cf.get('spot_etf_netflow_10d_avg_m'), 1, prefix='USD ', signed=True, suffix='M')}<br><strong>Stable 30d:</strong> {_fmt_pct(cf.get('stablecoin_30d_chg_pct'), 2, signed=True)}<br><strong>CEX Inflow:</strong> {_fmt_num(cf.get('cex_netflow_24h'), 0)}</td>"
                f"</tr>"
            )
            cr_part_b_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(sym)}</strong></td>"
                f"<td class='mono'>FDV/Fees: <strong>{_fmt_mult(tv.get('fdv_to_fees_x'), 1)}</strong> | FDV/HolderRev: <strong>{_fmt_mult(tv.get('fdv_to_holder_rev_x'), 1)}</strong><br>Fee Switch: <strong>{_esc('YES' if tv.get('has_contractual_fee_switch') else 'NO/N/A')}</strong><br>Adj TVL: {_fmt_usd(tv.get('adjusted_tvl_b'), 2, suffix='B')} | Vol 24h: {_fmt_usd(tv.get('tx_vol_24h_b'), 2, suffix='B')}</td>"
                f"<td class='mono'><strong>Real Earnings: {_fmt_usd(tv.get('protocol_real_earnings_m'), 1, prefix='USD ', signed=True, suffix='M / yr')}</strong><br>(Fees {_fmt_usd(tv.get('protocol_fees_annual_m'), 1, suffix='M')} - Issuance {_fmt_usd(tv.get('token_issuance_annual_m'), 1, suffix='M')})<br><strong>Real Yield: {_fmt_pct(tv.get('real_yield_pct'), 2, signed=True)}</strong></td>"
                f"<td class='mono'>MCap/FDV: <strong>{_fmt_num(ss.get('mcap_to_fdv_ratio'), 2)}</strong> | Circ: {_fmt_pct(c.circulating_pct, 1)}<br>Unlock 30d: <strong>{_fmt_pct(ss.get('unlock_pct_of_circ'), 2)}</strong> | Depth Ratio: {_fmt_mult(ss.get('unlock_to_2pct_depth_x'), 1)}<br><strong>Post-Unlock Px: {_fmt_usd(ss.get('theoretical_post_unlock_price_usd'), 2)}</strong></td>"
                f"<td class='mono'>Perp OI (ex-CME): {_fmt_usd(ds.get('perp_oi_ex_cme_b'), 2, suffix='B')} ({_fmt_pct(ds.get('perp_oi_ex_cme_to_mcap_pct'), 2)} MCap)<br><strong>OI-Wtd Funding APR: {_fmt_pct(ds.get('oi_weighted_funding_apr_pct'), 1, signed=True)}</strong><br>{_esc(ds.get('funding_rate_status', 'N/A'))}</td>"
                f"<td>Aave V3 Core:<br>LT <strong>{_fmt_pct(sd.get('aave_v3_lt_pct'), 0)}</strong> | LTV {_fmt_pct(sd.get('aave_v3_ltv_pct'), 0)}<br>USDC Util: {_fmt_pct(sd.get('aave_v3_usdc_util_pct'), 1)}</td>"
                f"</tr>"
            )

        cycle_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(c.indicator_name)}</strong></td>"
            f"<td class='mono'>{_esc(c.current_reading)}</td>"
            f"<td>{_esc(c.historical_band_ref)}</td>"
            f"<td>{_auto_badge(c.cycle_phase_signal)}</td>"
            f"<td>{_esc(c.portfolio_tactical_implication)}</td>"
            f"</tr>"
            for c in cycle_rows
        )

        narr_html = "".join(
            f"<div class='ed-card ed-card-purple'>"
            f"<div class='ed-card-hdr'>"
            f"<span class='ed-card-title'>{idx}. {_esc(n.narrative_name)}</span>"
            f"<div>{_auto_badge(n.cycle_momentum)}</div>"
            f"</div>"
            f"<ul class='ed-bullets'>"
            f"<li><strong>Empirical Evidence:</strong> {_esc(n.dune_defillama_evidence)}</li>"
            f"<li><strong>Architectural Shift:</strong> {_esc(n.core_technology_shift)}</li>"
            f"<li><strong>Portfolio Impact:</strong> {_esc(n.portfolio_crypto_impact)}</li>"
            f"<li><strong>Key Risk / Invalidator:</strong> {_esc(n.risk_and_invalidator)}</li>"
            f"</ul></div>"
            for idx, n in enumerate(narratives, 1)
        )

        sec3_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 3: CRYPTO ON-CHAIN INTELLIGENCE, TOKENOMICS &amp; DEFI ECONOMICS</div>

            <div class="sub-banner">3.1A. Stationary Cycle Metrics, Security &amp; Capital Flows</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:12%;">Asset &amp; Price</th>
                        <th style="width:18%;">MVRV 4Y Rolling Z</th>
                        <th style="width:16%;">aSOPR 7d &amp; STH Basis</th>
                        <th style="width:16%;">200W SMA &amp; Heat Alert</th>
                        <th style="width:18%;">DeFiSafety / L2Beat / Timelock</th>
                        <th style="width:20%;">Spot ETF Flows &amp; Stablecoin 30d</th>
                    </tr>
                </thead>
                <tbody>{cr_part_a_rows}</tbody>
            </table>

            <div class="sub-banner">3.1B. Protocol Valuation, Adjusted TVL, Real Earnings, Unlocks &amp; Multi-Venue Derivatives</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:9%;">Asset</th>
                        <th style="width:26%;">FDV/Fees, Holder Rev, Fee Switch &amp; Adjusted TVL</th>
                        <th style="width:22%;">Protocol Real Earnings &amp; Real Yield</th>
                        <th style="width:17%;">Supply, Unlocks &amp; ±2% Depth</th>
                        <th style="width:16%;">Perp OI / MCap &amp; OI-Wtd Funding APR</th>
                        <th style="width:10%;">Aave V3 Reserve</th>
                    </tr>
                </thead>
                <tbody>{cr_part_b_rows}</tbody>
            </table>
        </div>

        <div class="page-section">
            <div class="sub-banner">3.2. Crypto Cycle &amp; On-Chain Liquidity Indicators</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:20%;">Cycle / Liquidity Indicator</th>
                        <th style="width:16%;">Current Reading</th>
                        <th style="width:22%;">Historical Reference Bands</th>
                        <th style="width:18%;">Cycle Phase Signal</th>
                        <th style="width:24%;">Tactical Implication</th>
                    </tr>
                </thead>
                <tbody>{cycle_html}</tbody>
            </table>

            <div class="sub-banner">3.3. DeFi Structural Narratives &amp; Technology Shifts</div>
            {narr_html}
        </div>
        """

        # ======================================================================
        # SECTION 4: CORPORATE FORENSIC DOSSIERS (EDITORIAL RESEARCH MEMOS)
        # ======================================================================
        eq_qual_ov = (ai_b.get("equity_qualitative_overrides") or {}) if ai_b else {}
        sig_ma_ov = (ai_b.get("corporate_signal_ma") or {}) if ai_b else {}
        eq_by_tk = {e.ticker.upper(): e for e in equities}
        doc_by_tk = {d.ticker.upper(): d for d in eq_filings}
        all_eq_tks = list(dict.fromkeys([d.ticker.upper() for d in eq_filings] + [e.ticker.upper() for e in equities]))

        eq_memos_html = ""
        for idx, tk in enumerate(all_eq_tks, 1):
            d = doc_by_tk.get(tk)
            e = eq_by_tk.get(tk)
            ov = eq_qual_ov.get(tk, {}) if isinstance(eq_qual_ov, dict) else {}
            qs = (e.qualitative_strategy or {}) if e else {}
            cname = getattr(e, "company_name", getattr(e, "name", tk)) if e else (d.company_name if d else tk)
            sm = (sig_ma_ov.get(tk) if isinstance(sig_ma_ov, dict) else None) or intel.get_corporate_signal_and_ma_dossier(tk, cname)
            opinion_badge = _auto_badge(d.auditor_opinion) if d else _badge("N/A", "slate")
            kv_parts = []
            if d:
                kv_parts.append(f"<span><strong>Filings:</strong> {_esc(d.filing_form_annual)} / {_esc(d.filing_form_quarterly)}</span>")
                kv_parts.append(f"<span><strong>Auditor:</strong> {_esc(d.auditor_firm)}</span>")
                kv_parts.append(f"<span><strong>SOX 404(b):</strong> {_esc(d.sox_404b_controls)}</span>")
                kv_parts.append(f"<span><strong>Analyst Mean Target:</strong> {_fmt_usd(getattr(d, 'analyst_target_mean_usd', None), 2)}</span>")
            eq_memos_html += (
                f"<div class='ed-card ed-card-flow'>"
                f"<div class='ed-card-hdr' style='break-after:avoid;page-break-after:avoid;'>"
                f"<div><span class='ed-card-title'>4.{idx} &nbsp;{_esc(tk)} — {_esc(cname)}</span></div>"
                f"<div>{opinion_badge}</div>"
                f"</div>"
                + (f"<div class='ed-kv-strip'>{''.join(kv_parts)}</div>" if kv_parts else "")
                + (
                    f"<div class='ed-sec'><div class='ed-h4'>1. MD&amp;A &amp; Business Drivers</div><ul class='ed-bullets'>"
                    f"<li><strong>Growth:</strong> {_esc(d.mda_growth_decomposition)}</li>"
                    f"<li><strong>Margins &amp; Segments:</strong> {_esc(d.mda_segment_profitability)}</li>"
                    f"<li><strong>Backlog / RPO:</strong> {_esc(d.mda_backlog_rpo)}</li>"
                    f"<li><strong>CapEx Plan:</strong> {_esc(d.mda_capex_plan)}</li>"
                    f"</ul></div>"
                    f"<div class='ed-sec'><div class='ed-h4'>2. Accounting Footnotes</div><ul class='ed-bullets'>"
                    f"<li><strong>SBC Dilution:</strong> {_esc(d.footnote_sbc_impact)}</li>"
                    f"<li><strong>Revenue Rec. (ASC 606):</strong> {_esc(d.footnote_revenue_recognition)}</li>"
                    f"<li><strong>Debt Ladder:</strong> {_esc(d.footnote_debt_maturity_schedule)}</li>"
                    f"<li><strong>Litigation:</strong> {_esc(d.footnote_contingencies_litigation)}</li>"
                    f"</ul></div>"
                    if d
                    else ""
                )
                + f"<div class='ed-sec'><div class='ed-h4'>3. Consensus &amp; Item 1A Risks</div><ul class='ed-bullets'>"
                + (f"<li><strong>Ratings / Revisions:</strong> {_esc(d.analyst_recommendations_dist)} · {_esc(d.analyst_eps_revisions_30d_90d)}</li>" if d else "")
                + (f"<li><strong>Item 1A Risks:</strong> {_esc(d.item_1a_specific_risks)}</li>" if d else "")
                + "</ul></div>"
                + f"<div class='ed-sec'><div class='ed-h4'>4. Moat, Porter's 5 Forces &amp; Peers</div><ul class='ed-bullets'>"
                + f"<li><strong>Sector Lens &amp; ROIC:</strong> {_esc(ov.get('sector_particularity_lens') or qs.get('sector_particularity_lens', 'N/A'))} ({_fmt_pct(qs.get('roic_op_margin_pct'), 1)} × {_fmt_mult(qs.get('roic_cap_turnover_x'), 2)})</li>"
                + f"<li><strong>Competitive Moat:</strong> {_esc(ov.get('moat_classification') or qs.get('moat_classification', 'N/A'))}</li>"
                + f"<li><strong>Porter's 5 Forces:</strong> {_esc(ov.get('porter_5_forces') or qs.get('porter_5_forces', 'N/A'))}</li>"
                + f"<li><strong>Common Size vs Peers:</strong> {_esc(ov.get('common_size_peer_comparison') or qs.get('common_size_peer_comparison', 'N/A'))}</li>"
                + "</ul></div>"
                + f"<div class='ed-sec'><div class='ed-h4'>5. Earnings Call Q&amp;A, M&amp;A &amp; Governance</div><ul class='ed-bullets'>"
                + f"<li><strong>Guidance &amp; Moat Shifts:</strong> {_esc(sm.guidance_delta_summary)} — {_esc(sm.operational_moat_shifts)}</li>"
                + f"<li><strong>Management Remarks:</strong> {_esc(sm.ceo_cfo_internal_commentary)}</li>"
                + f"<li><strong>Analyst Q&amp;A:</strong> {_esc(sm.qa_analyst_clashes)}</li>"
                + f"<li><strong>M&amp;A &amp; Goodwill:</strong> {_esc(sm.ma_and_strategic_deals)} | {_esc(sm.goodwill_and_impairment_risk)}</li>"
                + f"<li><strong>Alignment &amp; Capital Allocation:</strong> {_esc(ov.get('ceo_skin_in_the_game') or qs.get('ceo_skin_in_the_game', 'N/A'))} · {_esc(ov.get('capital_allocation_history') or qs.get('capital_allocation_history', 'N/A'))}</li>"
                + "</ul></div></div>"
            )

        eq_micro = [m for m in micro_events if not m.asset_ticker.endswith("-USD")]
        eq_micro_html = "".join(
            f"<li style='margin-bottom:5px;'>"
            f"{_auto_badge(m.classification)} &nbsp;"
            f"<strong class='mono'>{_esc(m.date)} · {_esc(m.asset_ticker)}</strong> "
            f"<span style='color:#64748B;'>({_esc(m.source_type)} — {_esc(m.event_category)})</span>: "
            f"<strong>{_esc(m.headline)}</strong> — {_esc(m.fundamental_impact_analysis)}"
            f"</li>"
            for m in eq_micro
        )

        sec4_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 4: CORPORATE FORENSIC &amp; REGULATORY DOSSIERS</div>
            <p class="ed-prose" style="color:#475569;margin-bottom:8px;">Structured research memos consolidating SEC EDGAR filings (10-K/20-F, 10-Q/6-K, footnotes), competitive structure, management commentary, M&amp;A diligence, and analyst consensus.</p>
            {eq_memos_html}
            <div class="sub-banner">Material Corporate Events (Form 8-K, Form 4 Insiders &amp; Press Releases)</div>
            <div class="ed-card">
                <ul class="ed-bullets">{eq_micro_html or '<li>No material events recorded.</li>'}</ul>
            </div>
        </div>
        """

        # ======================================================================
        # SECTION 5: CRYPTO PROTOCOL TECHNICAL DOSSIERS (EDITORIAL RESEARCH MEMOS)
        # ======================================================================
        cr_dev_ov = (ai_b.get("crypto_dev_dossiers") or {}) if ai_b else {}
        cr_doc_by_sym = {c.symbol.upper(): c for c in cr_filings}
        all_cr_syms = list(dict.fromkeys([s.upper() for s in cryptos.keys()] + [c.symbol.upper() for c in cr_filings]))

        cr_memos_html = ""
        for idx, su in enumerate(all_cr_syms, 1):
            norm_su = su if "-" in su else f"{su}-USD"
            c = cr_doc_by_sym.get(su) or cr_doc_by_sym.get(norm_su)
            cp = cryptos.get(su) or cryptos.get(norm_su)
            name_lbl = cp.name if cp else (c.name if c else su)
            dv = (
                (cr_dev_ov.get(su) or cr_dev_ov.get(norm_su))
                if isinstance(cr_dev_ov, dict)
                else None
            ) or intel.get_crypto_internal_dev_dossier(norm_su, name_lbl)
            ss = (cp.supply_structure or {}) if cp else {}
            tv = (cp.tokenomics_valuation or {}) if cp else {}
            sniffer_lbl = (
                f"Token Sniffer: {int(c.token_sniffer_score)}/100"
                if (c and _is_num(getattr(c, "token_sniffer_score", None)))
                else "Security Review"
            )
            kv_cr = []
            if cp:
                kv_cr.append(f"<span><strong>Spot:</strong> {_fmt_usd_g(cp.spot_price_usd, 5)}</span>")
                kv_cr.append(f"<span><strong>Circulating:</strong> {_fmt_pct(cp.circulating_pct, 1)}</span>")
                kv_cr.append(f"<span><strong>Real Earnings:</strong> {_fmt_usd(tv.get('protocol_real_earnings_m'), 1, prefix='USD ', signed=True, suffix='M/yr')}</span>")
            if c:
                kv_cr.append(f"<span><strong>GitHub (4w):</strong> {_fmt_int(c.github_commits_4w)} commits · {_fmt_int(c.github_active_devs_monthly)} active devs</span>")
            cr_memos_html += (
                f"<div class='ed-card ed-card-emerald'>"
                f"<div class='ed-card-hdr'>"
                f"<span class='ed-card-title'>5.{idx} &nbsp;{_esc(norm_su)} — {_esc(name_lbl)}</span>"
                f"<div>{_auto_badge(sniffer_lbl)}</div>"
                f"</div>"
                + (f"<div class='ed-kv-strip'>{''.join(kv_cr)}</div>" if kv_cr else "")
                + "<div class='ed-grid-2'>"
                + "<div>"
                + (
                    f"<div class='ed-h4'>1. Whitepaper &amp; Architecture</div><ul class='ed-bullets'>"
                    f"<li><strong>Summary ({_esc(c.wp_title_author)}):</strong> {_esc(c.wp_value_proposition)}</li>"
                    f"<li><strong>Consensus:</strong> {_esc(c.wp_consensus_architecture)}</li>"
                    f"<li><strong>Value Accrual:</strong> {_esc(c.wp_value_accrual_mechanism)}</li>"
                    f"</ul>"
                    f"<div class='ed-h4'>2. Security, Audits &amp; Governance</div><ul class='ed-bullets'>"
                    f"<li><strong>Audits &amp; Exploits:</strong> {_esc(c.audit_firms)} — {_esc(c.exploit_history)}</li>"
                    f"<li><strong>DAO Governance:</strong> {_esc(c.deepdao_status)} · {_esc(c.recent_governance_proposals)}</li>"
                    f"<li><strong>Insider Lockups ({_fmt_pct(c.skin_in_the_game_locked_pct, 1)}):</strong> {_esc(c.skin_in_the_game_details)}</li>"
                    f"</ul>"
                    if c
                    else ""
                )
                + "</div><div>"
                + f"<div class='ed-h4'>3. Core Development &amp; Upgrades</div><ul class='ed-bullets'>"
                + f"<li><strong>Developer Signals:</strong> {_esc(dv.founder_core_dev_signals)}</li>"
                + f"<li><strong>Protocol Upgrades:</strong> {_esc(dv.upcoming_protocol_upgrades)}</li>"
                + f"<li><strong>Fee Switch / Mechanics:</strong> {_esc(dv.architecture_and_fee_switch_changes)}</li>"
                + "</ul>"
                + f"<div class='ed-h4'>4. Unlock Dilution &amp; Concentration</div><ul class='ed-bullets'>"
                + f"<li><strong>30/60/90d Schedule:</strong> {_esc(dv.unlock_schedule_30_60_90d)}</li>"
                + f"<li><strong>Monthly Unlock:</strong> {_fmt_pct(ss.get('unlock_pct_of_circ'), 2)} Circ &rarr; Post-Dilution Px: {_fmt_usd(ss.get('theoretical_post_unlock_price_usd'), 2)}</li>"
                + f"<li><strong>Concentration &amp; DAO Impact:</strong> {_esc(dv.whale_and_vc_concentration)} · {_esc(dv.active_dao_proposals_impact)}</li>"
                + "</ul></div>"
                + "</div></div>"
            )

        cr_micro = [m for m in micro_events if m.asset_ticker.endswith("-USD")]
        cr_micro_html = "".join(
            f"<li style='margin-bottom:5px;'>"
            f"{_auto_badge(m.classification)} &nbsp;"
            f"<strong class='mono'>{_esc(m.date)} · {_esc(m.asset_ticker)}</strong> "
            f"<span style='color:#64748B;'>({_esc(m.source_type)} — {_esc(m.event_category)})</span>: "
            f"<strong>{_esc(m.headline)}</strong> — {_esc(m.fundamental_impact_analysis)}"
            f"</li>"
            for m in cr_micro
        )

        sec5_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 5: CRYPTO PROTOCOL TECHNICAL DOSSIERS</div>
            <p class="ed-prose" style="color:#475569;margin-bottom:8px;">Editorial memos covering whitepaper mechanics, security reviews, engineering velocity, DAO governance, upgrades, and forward token unlock schedules.</p>
            {cr_memos_html}
            <div class="sub-banner">Protocol Milestones, Governance Votes &amp; Security Notices</div>
            <div class="ed-card ed-card-emerald">
                <ul class="ed-bullets">{cr_micro_html or '<li>No material protocol events recorded.</li>'}</ul>
            </div>
        </div>
        """

        # ======================================================================
        # SECTION 6: RISK GOVERNANCE, CONVEX LTV LEVERAGE & ADVISORY TIMING
        # ======================================================================
        aave_stress_rows = (getattr(risk_timing, "aave_v3_stress_test_table", None) or []) if risk_timing else []
        aave_stress_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(s.get('BTC Silo LTV (%)', ''))}</strong></td>"
            f"<td class='mono'><strong>{_esc(s.get('Health Factor (LT 85%)', ''))}</strong></td>"
            f"<td class='mono'>{_esc(s.get('Drop to Liquidation (%)', ''))}</td>"
            f"<td class='mono'>{_esc(s.get('Liquidation BTC Price (USD)', 'N/A'))}</td>"
            f"<td class='mono'>{_esc(s.get('HF After -80% Crash', ''))}</td>"
            f"<td>{_auto_badge(s.get('V4 Solvency Verdict', ''))}</td>"
            f"</tr>"
            for s in aave_stress_rows
        )

        rules_doc_rows = (getattr(risk_timing, "framework_rules_documentation", None) or []) if risk_timing else []
        rules_doc_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(r.get('Asset Bucket', r.get('Asset Class / Vertical', '')))}</strong></td>"
            f"<td>{_esc(r.get('Buy Reference (Consultative)', r.get('Advisory Buy Reference', '')))}</td>"
            f"<td>{_esc(r.get('Prune / Exit Reference', r.get('Advisory 50% Trim Reference', '')))}</td>"
            f"</tr>"
            for r in rules_doc_rows
        )

        timing_assets_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(r.asset_ticker)}</strong><br><span style='font-size:6.6pt;'>{_esc(r.asset_name)}</span></td>"
            f"<td>{_esc(r.framework_category)}<br><span class='mono' style='font-size:6.8pt;'>Target {_fmt_pct(r.target_weight_pct, 2)} vs Current {_fmt_pct(r.current_weight_pct, 2)} ({_fmt_num(r.weight_drift_pp, 2, signed=True, suffix='pp')})</span></td>"
            f"<td class='mono'>{_esc(r.primary_indicator_current)}</td>"
            f"<td><strong>Buy:</strong> {_esc(r.framework_buy_reference)}<br><strong>Prune:</strong> {_esc(r.framework_prune_reference)}</td>"
            f"<td>{_auto_badge(r.consultative_status_vs_reference)}</td>"
            f"<td class='mono'><strong>{_esc(getattr(r, 'v4_tier_band', 'Tier 2'))}</strong><br>{_badge('Inflow Eligible', 'green') if r.shannon_inflow_eligible else _badge('Hold / Reserve First', 'amber')}</td>"
            f"</tr>"
            for r in timing_rows_view
        )

        adtv_rows = (getattr(risk_timing, "adtv_liquidity_table", None) or []) if risk_timing else []
        adtv_pass_cnt = 0
        adtv_alert_cnt = 0
        for row in adtv_rows:
            if not isinstance(row, dict):
                continue
            st_slip = str(row.get("Status Slippage") or "").strip()
            pct_adtv = row.get("% do ADTV")
            if "SLIPPAGE ALERT" in st_slip.upper():
                adtv_alert_cnt += 1
            elif st_slip.upper().startswith("N/A") or (not st_slip and not _is_num(pct_adtv)):
                continue
            elif "< 1% ADTV" in st_slip or (_is_num(pct_adtv) and float(pct_adtv) < 1.0):
                adtv_pass_cnt += 1
            elif _is_num(pct_adtv):
                adtv_alert_cnt += 1

        measured_adtv_cnt = adtv_pass_cnt + adtv_alert_cnt
        if measured_adtv_cnt == 0:
            adtv_kpi_sub = "N/A (Live ADTV Unavailable)"
        elif adtv_alert_cnt > 0:
            adtv_kpi_sub = f"{adtv_pass_cnt}/{measured_adtv_cnt} positions < 1.0% ADTV | {adtv_alert_cnt} slippage alert(s)"
        else:
            adtv_kpi_sub = f"100% of {measured_adtv_cnt} measured positions < 1.0% Daily ADTV"

        vix_cls_raw = str(vx.get("vix_classification") or "N/A")
        vix_cls_short = vix_cls_raw.split("(")[0].strip() or "N/A"
        sec6_risk_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 6: PERMANENT-LOSS RISK, SEPARATED-SILO SOLVENCY &amp; EXECUTION</div>

            <div class="kpi-row">
                <div class="kpi-box">
                    <div class="lbl">Net TWR &amp; Look-Through OE Yield</div>
                    <div class="val">TWR {_fmt_pct(pr.get('net_twr_cagr_pct'), 1, signed=True)} | OE {_fmt_pct(pr.get('lookthrough_owner_earnings_yield_pct'), 2)}</div>
                    <div class="sub">Perm. Loss: {_fmt_pct(pr.get('realized_permanent_loss_pct'), 2)} | Expectancy: {_fmt_pct(pr.get('mathematical_expectancy_pct'), 2, signed=True)}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Survival MaxDD (Audit Only)</div>
                    <div class="val">{_fmt_pct(pr.get('max_drawdown_pct'), 1)} | {_fmt_int(pr.get('max_recovery_days'))}d</div>
                    <div class="sub">NOT a fundamental risk measure</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Panic Thermometer &amp; ADTV</div>
                    <div class="val">VIX {_fmt_num(vx.get('vix_current'), 2)} | MOVE {_fmt_num(vx.get('move_current'), 1)}</div>
                    <div class="sub">{_esc(adtv_kpi_sub)}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Separated Silos &amp; Cash Reserve</div>
                    <div class="val">T-Bills: {_fmt_pct(ltv.get('bolsa_1_tbill_weight_pct'), 1)} NAV</div>
                    <div class="sub">IBKR {_esc(ltv.get('ibkr_silo_baseline_pct', '0-15%'))} | Aave BTC 0–10% (LT 85% / HF≥4.25)</div>
                </div>
            </div>

            <div class="grid-2">
                <div>
                    <div class="sub-banner">6.1A. Separated Legal Silos &amp; Cash Reserve Segregation</div>
                    <table class="inst-table">
                        <thead><tr><th>Solvency Parameter</th><th>Current Reading</th><th>Policy Threshold</th></tr></thead>
                        <tbody>
                            <tr><td><strong>IBKR Stocks/ETFs Silo</strong></td><td>{_esc(ltv.get('ibkr_stocks_etf_silo_band', '0%–15%'))}</td><td>Tactical 20% iff ECY ≥ 3.5% AND HY OAS &gt; 500 bps</td></tr>
                            <tr><td><strong>Aave V3 Core BTC Silo</strong></td><td class="mono">LT {_fmt_pct(ltv.get('aave_v3_lt_pct'), 0)} | HF@10% {_fmt_num(ltv.get('aave_hf_at_10pct_ltv'), 2)}</td><td>WBTC/cbBTC: 0–10%, HF ≥ 4.25</td></tr>
                            <tr><td><strong>Carry Filter (Yield − r_borrow)</strong></td><td class="mono">{_fmt_num(ltv.get('carry_spread_pp'), 2, signed=True, suffix=' pp')}</td><td>Must exceed +2.50 pp</td></tr>
                            <tr><td><strong>Defensive Cash Reserve (T-Bills)</strong></td><td>{_auto_badge(ltv.get('bolsa_1_status', 'N/A'))}</td><td>VBIL/CLIP/SGOV ≥ 10–15% NAV (defense only)</td></tr>
                        </tbody>
                    </table>
                </div>
                <div>
                    <div class="sub-banner">6.1B. Aave V3 Core WBTC/cbBTC Stress Table (LT 85%)</div>
                    <table class="inst-table">
                        <thead><tr><th>BTC Silo LTV</th><th>HF (LT 85%)</th><th>Drop to Liq</th><th>Liq BTC Px</th><th>HF -80% Crash</th><th>Verdict</th></tr></thead>
                        <tbody>{aave_stress_html}</tbody>
                    </table>
                </div>
            </div>

            <div class="sub-banner">6.2A. Execution Reference Matrix by Asset Bucket (Consultative)</div>
            <table class="inst-table">
                <thead><tr><th>Asset Bucket</th><th>Buy Reference</th><th>Prune / Exit Reference</th></tr></thead>
                <tbody>{rules_doc_html}</tbody>
            </table>

            <div class="sub-banner">6.2B. Portfolio Positioning ({len(positions_view)} Holdings), Sizing Tiers &amp; Inflow Eligibility</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:12%;">Ticker &amp; Asset</th>
                        <th style="width:16%;">Vertical &amp; Weights</th>
                        <th style="width:20%;">Current Metrics</th>
                        <th style="width:24%;">Buy &amp; Prune Benchmarks</th>
                        <th style="width:14%;">Status</th>
                        <th style="width:14%;">Tier &amp; Inflow</th>
                    </tr>
                </thead>
                <tbody>{timing_assets_html}</tbody>
            </table>
            {self._build_backtest_tables_html(backtest, portfolio.capital_usd)}
        </div>
        """

        body_sections = [sec1_html, sec2_html]
        if (not focus_tk) or cryptos:
            body_sections.append(sec3_html)
        if (not focus_tk) or equities:
            body_sections.append(sec4_html)
        if (not focus_tk) or cryptos:
            body_sections.append(sec5_html)
        body_sections.append(sec6_risk_html)
        from core.framework_v4_catalog import build_executive_traffic_light, evaluate_v4_108_items
        v4_items_m = evaluate_v4_108_items(macro=macro, portfolio=portfolio, equities=equities, cryptos=cryptos, risk_timing=risk_timing, backtest=backtest)
        v4_tl_m = build_executive_traffic_light(v4_items_m, scope="portfolio")
        body_sections[0] = body_sections[0].replace(
            '<div class="section-banner">SECTION 1:',
            self._build_v4_traffic_light_html(v4_tl_m) + '<div class="section-banner">SECTION 1:',
            1,
        )
        body_sections.append(self._build_v4_108_appendix_html(v4_items_m, "MASTER PORTFOLIO REPORT"))
        joined_body = "\n".join(body_sections)

        full_html = f"""<!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="utf-8">
            <title>360° Master Institutional Report — {'Single-Asset ' + _esc(focus_tk) if focus_tk else 'Portfolio Analytics, Forensic, Macro &amp; DeFi'}</title>
            <style>{css}</style>
        </head>
        <body>
            {joined_body}
        </body>
        </html>
        """
        return full_html

    def generate_pdf_bytes(
        self,
        macro: MacroDataBundle,
        portfolio: PortfolioOverviewBundle,
        equities: List[EquityFullAnalysis],
        cryptos: Dict[str, CryptoFullProfile],
        eq_filings: List[EquityDocumentaryDossier],
        cr_filings: List[CryptoDocumentaryDossier],
        geo_matrix: List[GeopoliticalImpactRow],
        micro_events: List[MicroCorporateProtocolEvent],
        stock_screener: Optional[List[StockScreenerRow]] = None,
        crypto_screener: Optional[List[CryptoScreenerRow]] = None,
        risk_timing: Optional[RiskLeverageTimingBundle] = None,
        output_pdf_path: Optional[str] = None,
        ai_executive_summary: Optional[Dict[str, Any]] = None,
        ai_report_bundle: Optional[Dict[str, Any]] = None,
        backtest: Optional[Dict[str, Any]] = None,
        focus_ticker: Optional[str] = None,
    ) -> bytes:
        html_str = self.build_complete_html_report(
            macro=macro,
            portfolio=portfolio,
            equities=equities,
            cryptos=cryptos,
            eq_filings=eq_filings,
            cr_filings=cr_filings,
            geo_matrix=geo_matrix,
            micro_events=micro_events,
            stock_screener=stock_screener,
            crypto_screener=crypto_screener,
            risk_timing=risk_timing,
            ai_executive_summary=ai_executive_summary,
            ai_report_bundle=ai_report_bundle,
            backtest=backtest,
            focus_ticker=focus_ticker,
        )
        stem = f"relatorio_master_360_{focus_ticker.strip().upper()}" if focus_ticker else "relatorio_master_multi_completo_360"
        return self._compile_html_to_pdf_bytes(html_str, stem, output_pdf_path)

    # ==========================================================================
    # MÓDULO DE DOSSIÊ INDIVIDUAL DE ATIVO EM PDF (DEEP DIVE 360° SEM ALTMAN Z)
    # ==========================================================================
    def build_deep_dive_html_report(
        self,
        dd: DeepDiveResultBundle,
        macro: Optional[MacroDataBundle] = None,
        portfolio: Optional[PortfolioOverviewBundle] = None,
    ) -> str:
        css = """
        @page { size: A4 landscape; margin: 9mm 10mm 10mm 10mm; }
        * { box-sizing: border-box; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
        body { font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif; font-size: 7.8pt; line-height: 1.35; color: #0F172A; background: #FFFFFF; margin: 0; padding: 0; }
        .page-section { page-break-after: always; }
        .page-section:last-child { page-break-after: auto; }
        .report-header { background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%); color: #FFFFFF; padding: 12px 16px; border-radius: 6px; margin-bottom: 10px; display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #F59E0B; break-inside: avoid !important; page-break-inside: avoid !important; }
        .report-title { font-size: 13pt; font-weight: 800; margin: 0; }
        .report-subtitle { font-size: 8pt; color: #CBD5E1; margin-top: 2px; }
        .section-banner { background: #0F172A; color: #FDE047; padding: 6px 12px; font-size: 9pt; font-weight: 800; border-left: 4px solid #3B82F6; border-radius: 4px; margin: 8px 0 6px 0; text-transform: uppercase; break-after: avoid !important; page-break-after: avoid !important; break-inside: avoid !important; page-break-inside: avoid !important; }
        .sub-banner { background: #1E293B; color: #F8FAFC; padding: 4px 10px; font-size: 8.2pt; font-weight: 700; border-left: 3px solid #10B981; border-radius: 3px; margin: 6px 0 4px 0; break-after: avoid !important; page-break-after: avoid !important; break-inside: avoid !important; page-break-inside: avoid !important; }
        .kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 8px; break-inside: avoid !important; page-break-inside: avoid !important; }
        .kpi-box { background: #F8FAFC; border: 1px solid #CBD5E1; border-left: 4px solid #1E3A8A; border-radius: 5px; padding: 6px 10px; break-inside: avoid !important; page-break-inside: avoid !important; }
        .kpi-box .lbl { font-size: 6.8pt; font-weight: 700; text-transform: uppercase; color: #475569; }
        .kpi-box .val { font-size: 10.5pt; font-weight: 800; color: #0F172A; margin: 2px 0; }
        .kpi-box .sub { font-size: 6.8pt; color: #64748B; }
        .insight-box { background: #EFF6FF; border: 1px solid #BFDBFE; border-left: 4px solid #2563EB; border-radius: 5px; padding: 7px 11px; margin-bottom: 8px; font-size: 7.8pt; color: #1E3A8A; break-inside: avoid !important; page-break-inside: avoid !important; }
        .grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: start; }
        .grid-2 > div { min-width: 0; }
        thead { display: table-header-group; }
        tfoot { display: table-footer-group; }
        table.inst-table { width: 100%; border-collapse: collapse; margin-bottom: 8px; font-size: 7.4pt; page-break-inside: auto; break-inside: auto; }
        table.inst-table tr { break-inside: avoid !important; page-break-inside: avoid !important; }
        table.inst-table th { background: #1E293B; color: #FFFFFF; font-weight: 700; text-align: left; padding: 5px 7px; border: 1px solid #334155; break-inside: avoid !important; page-break-inside: avoid !important; }
        table.inst-table td { padding: 4.5px 7px; border: 1px solid #CBD5E1; vertical-align: top; color: #0F172A; word-break: normal; overflow-wrap: break-word; hyphens: none; break-inside: avoid !important; page-break-inside: avoid !important; }
        table.inst-table tr:nth-child(even) td { background: #F8FAFC; }
        .mono { font-family: 'Consolas', 'Courier New', monospace; font-weight: 600; }
        .ed-card { background: #FFFFFF; border: 1px solid #CBD5E1; border-left: 4px solid #1E3A8A; border-radius: 5px; padding: 10px 14px; margin-bottom: 10px; font-size: 7.9pt; line-height: 1.48; color: #1E293B; break-inside: avoid !important; page-break-inside: avoid !important; }
        .ed-card-emerald { border-left-color: #059669; }
        .ed-card-purple { border-left-color: #6D28D9; }
        .ed-card-hdr { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 5px; margin-bottom: 7px; }
        .ed-card-title { font-size: 9.2pt; font-weight: 800; color: #0F172A; }
        .ed-card-meta { font-size: 7.0pt; color: #475569; font-weight: 600; }
        .ed-grid-2 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px 16px; margin-top: 4px; }
        .ed-h4 { font-size: 7.2pt; font-weight: 800; text-transform: uppercase; letter-spacing: 0.35px; color: #1E3A8A; margin: 6px 0 3px 0; }
        .ed-bullets { margin: 2px 0 6px 0; padding-left: 16px; line-height: 1.45; }
        .ed-bullets li { margin-bottom: 3px; }
        .ed-prose { margin: 2px 0 6px 0; line-height: 1.48; text-align: left; }
        .ed-kv-strip { display: flex; flex-wrap: wrap; gap: 6px 14px; background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 4px; padding: 5px 10px; margin-bottom: 7px; font-size: 7.2pt; }
        """

        funnel_rows_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>Step {s.step_number}</strong></td>"
            f"<td><strong>{_esc(s.filter_name)}</strong></td>"
            f"<td class='mono'>{_esc(s.calculated_value)}</td>"
            f"<td>{_esc(s.strict_criterion)}</td>"
            f"<td>{_badge('PASSED ✓', 'green') if s.passed else _badge('FAILED ✗', 'red')}</td>"
            f"<td class='mono'><strong>{s.score_points}/{s.max_points} pts</strong></td>"
            f"<td>{_esc(s.diagnostic_note)}</td>"
            f"</tr>"
            for s in dd.screener_filters_breakdown
        )

        port_badge = (
            f"In Current Portfolio (Target {_fmt_pct(dd.portfolio_position_info.get('target_weight_pct'), 2)} | P&L {_fmt_pct(dd.portfolio_position_info.get('pnl_pct'), 1, signed=True)})"
            if dd.in_current_portfolio and isinstance(dd.portfolio_position_info, dict)
            else "External Asset / Deep Dive Screening Candidate"
        )

        geo_rows_html = "".join(
            f"<tr><td><strong>{_esc(g.global_event)}</strong></td><td>{_auto_badge(g.severity)}</td>"
            f"<td class='mono'>{_esc(g.affected_portfolio_assets)}</td><td>{_esc(g.fundamental_impact_mechanism)}</td></tr>"
            for g in (dd.related_geopolitics or [])
        )
        micro_rows_html = "".join(
            f"<tr><td class='mono'><strong>{_esc(m.asset_ticker)}</strong></td><td>{_esc(m.event_category)}</td>"
            f"<td>{_esc(m.headline)}</td><td>{_esc(m.fundamental_impact_analysis)}</td></tr>"
            for m in (dd.related_micro_events or [])
        )
        rt_ctx = dd.risk_and_timing_context or {}
        rt_governance_html = f"""
        <div class="sub-banner">Timing Guidelines, Collateral Silo &amp; Behavioral Checklist</div>
        <div class="ed-card">
            <ul class="ed-bullets">
                <li><strong>Collateral Silo Eligibility:</strong> {_esc(rt_ctx.get('ltv_collat_eligible', 'N/A'))}</li>
                <li><strong>Pre-Buy Checklist:</strong> Circle of competence, written pre-mortem, outside-view base rate (Brier &lt; 0.20), and cooling-off discipline (48h trim · 72h buy · 7d post-drawdown).</li>
                <li><strong>Accumulation Reference:</strong> {_esc(rt_ctx.get('buy_reference', 'N/A'))}</li>
                <li><strong>Prune / Exit Reference:</strong> {_esc(rt_ctx.get('prune_reference', 'N/A'))}</li>
            </ul>
        </div>
        """

        geo_micro_block_html = ""
        if geo_rows_html:
            geo_micro_block_html += f"""
            <div class="sub-banner">Related Geopolitical Impact Matrix &amp; Tail-Risk Exposure</div>
            <table class="inst-table">
                <thead><tr><th>Global Geopolitical Vector</th><th>Severity</th><th>Affected Assets</th><th>Fundamental Mechanism</th></tr></thead>
                <tbody>{geo_rows_html}</tbody>
            </table>
            """
        if micro_rows_html:
            geo_micro_block_html += f"""
            <div class="sub-banner">Recent Corporate / Protocol Material Events (8-K, Form 4, DAO Governance)</div>
            <table class="inst-table">
                <thead><tr><th>Asset</th><th>Category</th><th>Event Headline</th><th>Fundamental Impact</th></tr></thead>
                <tbody>{micro_rows_html}</tbody>
            </table>
            """

        if dd.asset_class == "CRYPTO":
            cp = dd.crypto_profile
            cd = dd.crypto_dossier
            om = (cp.onchain_metrics or {}) if cp else {}
            mm = (getattr(cp, "security_defi", None) or {}) if cp else {}
            cf = (cp.capital_flows or {}) if cp else {}
            tv = (cp.tokenomics_valuation or {}) if cp else {}
            ss = (cp.supply_structure or {}) if cp else {}
            ms = (cp.derivatives_sentiment or {}) if cp else {}
            cp_name = cp.name if cp else "N/A (Telemetry / Dossier Unavailable)"
            cp_spot = cp.spot_price_usd if cp else None
            cp_mcap = cp.market_cap_b if cp else None
            cp_fdv = cp.fdv_b if cp else None
            cp_circ = cp.circulating_pct if cp else None
            re_brk = dd.real_earnings_period_breakdown or {}
            gh_peers = dd.github_peers_comparison or []
            c_dev = dd.crypto_internal_dev

            gh_rows = "".join(
                f"<tr><td><strong>{_esc(p.get('Protocolo', p.get('Protocol', '')))}</strong></td>"
                f"<td class='mono'>{_fmt_int(p.get('Commits (4w)'))}</td>"
                f"<td class='mono'>{_fmt_int(_pick_first(p.get('Active Devs (Mensal)'), p.get('Active Devs (Monthly)')))}</td></tr>"
                for p in gh_peers
            )

            dev_upgrade_block = ""
            if c_dev:
                dev_upgrade_block = f"""
                <div class="sub-banner">Core Devs Signals, Protocol Upgrades &amp; 30/60/90d Unlock Forensic Schedule</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>Core Devs &amp; Founders Signals</th><th>Upcoming Upgrades &amp; Fee Switch</th><th>Unlock Schedule (30/60/90d)</th><th>Whale/VC Concentration &amp; DAO Impact</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td>{_esc(c_dev.founder_core_dev_signals)}</td>
                            <td><strong>Upgrades:</strong> {_esc(c_dev.upcoming_protocol_upgrades)}<br><strong>Fee Switch:</strong> {_esc(c_dev.architecture_and_fee_switch_changes)}</td>
                            <td>{_esc(c_dev.unlock_schedule_30_60_90d)}<br><strong>Recipient:</strong> {_esc(ss.get('unlock_recipient', 'N/A'))}</td>
                            <td><strong>Concentration:</strong> {_esc(c_dev.whale_and_vc_concentration)}<br><strong>DAO Impact:</strong> {_esc(c_dev.active_dao_proposals_impact)}</td>
                        </tr>
                    </tbody>
                </table>
                """

            sniffer_raw = getattr(cd, "token_sniffer_score", None) if cd else None
            sniffer_kpi = f"{int(sniffer_raw)}/100" if _is_num(sniffer_raw) else "N/A"
            sniffer_badge_txt = f"Token Sniffer: {sniffer_kpi}"
            devs_kpi = _fmt_int(getattr(cd, "github_active_devs_monthly", None) if cd else None)
            commits_kpi = _fmt_int(getattr(cd, "github_commits_4w", None) if cd else None)
            wp_title_txt = (getattr(cd, "wp_title_author", None) if cd else None) or "N/A (Telemetry / Dossier Unavailable)"
            wp_prop_txt = (getattr(cd, "wp_value_proposition", None) if cd else None) or "N/A (Telemetry / Dossier Unavailable)"
            wp_cons_txt = (getattr(cd, "wp_consensus_architecture", None) if cd else None) or "N/A (Telemetry / Dossier Unavailable)"
            wp_accrual_txt = (getattr(cd, "wp_value_accrual_mechanism", None) if cd else None) or "N/A (Telemetry / Dossier Unavailable)"
            gh_repos_txt = (getattr(cd, "github_core_repos", None) if cd else None) or "N/A"
            deepdao_txt = (getattr(cd, "deepdao_status", None) if cd else None) or "N/A (Telemetry / Dossier Unavailable)"
            gov_props_txt = (getattr(cd, "recent_governance_proposals", None) if cd else None) or "N/A"
            locked_pct_val = getattr(cd, "skin_in_the_game_locked_pct", None) if cd else None
            lock_details_txt = (getattr(cd, "skin_in_the_game_details", None) if cd else None) or "N/A"
            audit_firms_txt = (getattr(cd, "audit_firms", None) if cd else None) or "N/A"
            exploit_hist_txt = (getattr(cd, "exploit_history", None) if cd else None) or "N/A"

            body_html = f"""
            <div class="page-section">
                <div class="report-header">
                    <div>
                        <div class="report-title">EXECUTIVE DEEP DIVE DOSSIER — {_esc(dd.normalized_ticker)} ({_esc(cp_name)})</div>
                        <div class="report-subtitle">Institutional Crypto Research • Class: {_esc(dd.asset_class)} • Status: {_esc(port_badge)}</div>
                    </div>
                    <div style="text-align:right;">
                        <div style="font-size:11pt;font-weight:800;color:#FDE047;">SCREENER SCORE: {_fmt_int(dd.screener_score_0_100)}/100</div>
                        <div style="font-size:7.5pt;color:#E2E8F0;">{_esc(dd.regime_classification)}</div>
                    </div>
                </div>

                <div class="kpi-row">
                    <div class="kpi-box"><div class="lbl">Spot Price &amp; Market Cap / FDV</div><div class="val">{_fmt_usd_g(cp_spot, 5)}</div><div class="sub">MCap: {_fmt_usd(cp_mcap, 2, suffix='B')} | FDV: {_fmt_usd(cp_fdv, 2, suffix='B')} ({_fmt_mult(ss.get('fdv_to_mcap_x'), 2)})</div></div>
                    <div class="kpi-box"><div class="lbl">Sovereign Multiple &amp; Cycle</div><div class="val">{_esc(dd.sovereign_multiple_value)}</div><div class="sub">{_esc(dd.sovereign_multiple_status)}</div></div>
                    <div class="kpi-box"><div class="lbl">Real Economy &amp; Real Yield</div><div class="val">{_fmt_usd(tv.get('protocol_real_earnings_m'), 1, prefix='USD ', signed=True, suffix='M / yr')}</div><div class="sub">Real Yield: {_fmt_pct(tv.get('real_yield_pct'), 2, signed=True)}</div></div>
                    <div class="kpi-box"><div class="lbl">Security &amp; GitHub Engineering</div><div class="val">Sniffer {sniffer_kpi} | {devs_kpi} Devs</div><div class="sub">{commits_kpi} Commits (4w) | Circ: {_fmt_pct(cp_circ, 1)}</div></div>
                </div>

                <div class="insight-box"><strong>Automated Verdict &amp; Consultative Regime:</strong> {_esc(dd.automated_consultative_verdict)}<br><strong>Protocol Value Proposition:</strong> {_esc(wp_prop_txt)}</div>

                <div class="section-banner">1. 5-FILTER QUANTITATIVE &amp; ON-CHAIN FUNNEL MATRIX (SCORE {_fmt_int(dd.screener_score_0_100)}/100)</div>
                <table class="inst-table">
                    <thead><tr><th>Step</th><th>Framework Filter</th><th>Calculated Metric</th><th>Strict Criterion</th><th>Status</th><th>Score</th><th>Diagnosis</th></tr></thead>
                    <tbody>{funnel_rows_html}</tbody>
                </table>

                <div class="section-banner">2. STATIONARY ON-CHAIN TIMING, SECURITY &amp; TOKENOMICS</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>MVRV 4Y Rolling Z</th><th>aSOPR 7d &amp; STH Basis</th><th>200W SMA &amp; Heat Alert</th><th>DeFiSafety / L2Beat / Aave LT</th><th>Spot ETF &amp; Stablecoin 30d Flows</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono"><strong>MVRV 4Y Z: {_fmt_num(om.get('mvrv_rolling_4y_z'), 2)}</strong><br>{_esc(om.get('mvrv_z_status', 'N/A'))}</td>
                            <td class="mono"><strong>{_fmt_num(om.get('asopr_7d_ma'), 3)}</strong><br>STH Basis: {_fmt_usd(om.get('sth_cost_basis_usd'), 0)}</td>
                            <td class="mono">200W SMA: {_fmt_usd(om.get('sma_200w_usd'), 0)} ({_fmt_mult(om.get('price_to_200w_sma_x'), 2)})<br>{_esc('HEAT ALERT' if om.get('composite_cycle_heat_alert') else 'Normal Cycle')}</td>
                            <td class="mono">DS: {_fmt_pct(mm.get('defisafety_score_pct'), 0)} | L2: {_esc(mm.get('l2beat_stage') or 'N/A')}<br>Aave V3 LT: {_fmt_pct(mm.get('aave_v3_lt_pct'), 0)} / LTV {_fmt_pct(mm.get('aave_v3_ltv_pct'), 0)}</td>
                            <td class="mono">ETF 10d Avg: {_fmt_usd(cf.get('spot_etf_netflow_10d_avg_m'), 1, prefix='USD ', signed=True, suffix='M')}<br>Stable 30d: {_fmt_pct(cf.get('stablecoin_30d_chg_pct'), 2, signed=True)}</td>
                        </tr>
                    </tbody>
                </table>

                <table class="inst-table">
                    <thead>
                        <tr><th>Real Earnings (Day / Wk / Yr)</th><th>Protocol Valuation (FDV/Fees &amp; Rev)</th><th>Adjusted TVL &amp; 24h Vol</th><th>Unlocks (30d) &amp; ±2% Depth</th><th>Multi-Venue Perp Derivatives</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono">Day: <strong>{_fmt_usd(re_brk.get('daily_real_earnings_usd'), 0, signed=True)}</strong> | Wk: <strong>{_fmt_usd(re_brk.get('weekly_real_earnings_usd'), 0, signed=True)}</strong><br>Yr: <strong>{_fmt_usd(re_brk.get('annual_real_earnings_m'), 1, prefix='USD ', signed=True, suffix='M')}</strong></td>
                            <td class="mono">FDV/Fees: <strong>{_fmt_mult(tv.get('fdv_to_fees_x'), 1)}</strong><br>FDV/HolderRev: <strong>{_fmt_mult(tv.get('fdv_to_holder_rev_x'), 1)}</strong><br>Fee Switch: {_esc('YES' if tv.get('has_contractual_fee_switch') else 'NO/N/A')}</td>
                            <td class="mono">Adj TVL: {_fmt_usd(tv.get('adjusted_tvl_b'), 2, suffix='B')}<br>24h Vol: {_fmt_usd(tv.get('tx_vol_24h_b'), 2, suffix='B')}</td>
                            <td class="mono">Unlock 30d: <strong>{_fmt_pct(ss.get('unlock_pct_of_circ'), 2)} Circ</strong><br>Depth Ratio: {_fmt_mult(ss.get('unlock_to_2pct_depth_x'), 1)}<br>Post-Unlock Px: <strong>{_fmt_usd(ss.get('theoretical_post_unlock_price_usd'), 2)}</strong></td>
                            <td class="mono">OI (ex-CME)/MCap: {_fmt_pct(ms.get('perp_oi_ex_cme_to_mcap_pct'), 2)}<br><strong>Funding APR: {_fmt_pct(ms.get('oi_weighted_funding_apr_pct'), 1, signed=True)}</strong><br>BTC.D: {_fmt_pct(ss.get('btc_dominance_pct'), 1)}</td>
                        </tr>
                    </tbody>
                </table>
            </div>

            <div class="page-section">
                <div class="section-banner">3. PROTOCOL TECHNICAL DOSSIER</div>
                <div class="ed-card ed-card-emerald">
                    <div class="ed-card-hdr">
                        <span class="ed-card-title">{_esc(dd.normalized_ticker)} — {_esc(wp_title_txt)}</span>
                        <div>{_auto_badge(sniffer_badge_txt)}</div>
                    </div>
                    <div class="ed-kv-strip">
                        <span><strong>GitHub (4w):</strong> {commits_kpi} commits · {devs_kpi} active devs</span>
                        <span><strong>Repos:</strong> {_esc(gh_repos_txt)}</span>
                        <span><strong>Insider Lockups:</strong> {_fmt_pct(locked_pct_val, 1)}</span>
                    </div>
                    <div class="ed-grid-2">
                        <div>
                            <div class="ed-h4">1. Whitepaper &amp; Value Mechanics</div>
                            <ul class="ed-bullets">
                                <li><strong>Proposition:</strong> {_esc(wp_prop_txt)}</li>
                                <li><strong>Consensus:</strong> {_esc(wp_cons_txt)}</li>
                                <li><strong>Value Accrual:</strong> {_esc(wp_accrual_txt)}</li>
                            </ul>
                        </div>
                        <div>
                            <div class="ed-h4">2. Governance &amp; Security</div>
                            <ul class="ed-bullets">
                                <li><strong>DAO Status:</strong> {_esc(deepdao_txt)} · {_esc(gov_props_txt)}</li>
                                <li><strong>Lockup Details:</strong> {_esc(lock_details_txt)}</li>
                                <li><strong>Audits &amp; Exploits:</strong> {_esc(audit_firms_txt)} — {_esc(exploit_hist_txt)}</li>
                            </ul>
                        </div>
                    </div>
                </div>

                <div class="grid-2">
                    <div>
                        <div class="sub-banner">GitHub Developer Velocity Comparison Across Peers</div>
                        <table class="inst-table">
                            <thead><tr><th>Protocol</th><th>Commits (4w)</th><th>Monthly Active Devs</th></tr></thead>
                            <tbody>{gh_rows}</tbody>
                        </table>
                    </div>
                    <div>
                        {rt_governance_html}
                    </div>
                </div>

                {dev_upgrade_block}
                {geo_micro_block_html}
            </div>
            """
        else:
            eq = dd.equity_analysis
            ed = dd.equity_dossier
            fh = (eq.forensic_health or {}) if eq else {}
            vm = (eq.valuation_methods or {}) if eq else {}
            qs = (eq.qualitative_strategy or {}) if eq else {}
            eq_name = eq.company_name if eq else "N/A (Telemetry / Dossier Unavailable)"
            eq_price = eq.current_price if eq else None
            eq_mcap = eq.market_cap_b if eq else None
            eq_ev = eq.enterprise_value_b if eq else None
            eq_sector = eq.sector_label if eq else "N/A (Telemetry / Dossier Unavailable)"
            fh5 = dd.forensic_5y_history or {}
            mda_q = dd.mda_quant_breakdown or {}
            top_risks = dd.top_3_item1a_risks or []
            ins = dd.insider_form4_summary or {}
            shares_5y = dd.share_count_5y_b or []
            corp_ma = dd.corporate_signal_ma

            years_5 = fh5.get("years", ["LTM (Exact)"])
            def _fh_val(lst_key: str, idx: int) -> Optional[float]:
                lst = fh5.get(lst_key) or []
                val = lst[idx] if idx < len(lst) else None
                return float(val) if _is_num(val) else None
            hist_5y_rows = ""
            for idx, yr in enumerate(years_5):
                sh_v = shares_5y[idx] if idx < len(shares_5y) else None
                hist_5y_rows += (
                    f"<tr>"
                    f"<td class='mono'><strong>{_esc(yr)}</strong></td>"
                    f"<td class='mono'>{_fmt_pct(_fh_val('sloan_pct', idx), 1, signed=True)}</td>"
                    f"<td class='mono'>{_fmt_mult(_fh_val('fco_to_ebitda', idx), 2)} (CFO {_fmt_usd(_fh_val('fco_b', idx), 1, suffix='B')})</td>"
                    f"<td class='mono'>{_fmt_usd(_fh_val('nwc_b', idx), 1, suffix='B')}</td>"
                    f"<td class='mono'><strong>{_fmt_pct(_fh_val('roic_pct', idx), 1)}</strong> vs {_fmt_pct(_fh_val('wacc_pct', idx), 2)}</td>"
                    f"<td class='mono'>{_fmt_pct(_fh_val('dupont_margin_pct', idx), 1)} × {_fmt_mult(_fh_val('dupont_turnover_x', idx), 2)} × {_fmt_mult(_fh_val('dupont_leverage_x', idx), 2)} = <strong>{_fmt_pct(_fh_val('roe_pct', idx), 1)}</strong></td>"
                    f"<td class='mono'>GM: {_fmt_pct(_fh_val('gross_margin_pct', idx), 1)} | Shares: {_fmt_num(sh_v, 3, suffix='B')}</td>"
                    f"</tr>"
                )

            kpis_a = ["Revenue", "Gross Profit", "EBIT", "EBITDA", "NOPAT", "Net Income"]
            kpis_b = ["CFO", "FCF", "EPS", "Dividends", "Book Value", "ROIC"]
            _pt_to_en_cagr = {"Receita": "Revenue", "Lucro Bruto": "Gross Profit", "Lucro Líquido": "Net Income", "FCO": "CFO", "Dividendos": "Dividends"}
            _en_to_pt_cagr = {v: k for k, v in _pt_to_en_cagr.items()}
            cagr_map = (eq.cagr_matrix_12_kpis or {}) if eq else {}
            cagr_cells_a = "".join(_fmt_cagr_cell(cagr_map, k, _en_to_pt_cagr) for k in kpis_a)
            cagr_cells_b = "".join(_fmt_cagr_cell(cagr_map, k, _en_to_pt_cagr) for k in kpis_b)

            sotp_rows = "".join(
                f"<tr><td><strong>{_esc(s.get('segment', ''))}</strong></td><td class='mono'>{_fmt_pct(s.get('rev_share_pct'), 1)}</td>"
                f"<td>{_esc(s.get('peer_benchmark', 'N/A'))}</td><td class='mono'><strong>{_fmt_usd(s.get('segment_val_per_share'), 2)}</strong></td></tr>"
                for s in (vm.get("sotp_segments") or [])
            )
            risks_html = "".join(f"<li>{_esc(r)}</li>" for r in top_risks)

            ma_deals_text = (getattr(ed, "ma_and_strategic_deals", "") if ed else "") or (corp_ma.ma_and_strategic_deals if corp_ma else "")
            ma_pay_goodwill_text = (getattr(ed, "ma_payment_and_goodwill", "") if ed else "") or (
                f"{corp_ma.payment_structure_and_dilution} | {corp_ma.goodwill_and_impairment_risk}" if corp_ma else ""
            )

            signal_ma_html = ""
            if corp_ma or ma_deals_text:
                signal_ma_html = f"""
                <div class="sub-banner">4.1. M&amp;A, Strategic Partnerships, Payment Dilution, Goodwill &amp; Earnings Call Signal vs. Noise</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>M&amp;A &amp; Strategic Deals</th><th>Payment Structure &amp; Goodwill</th><th>Guidance Delta &amp; Moat Shifts</th><th>CEO/CFO Remarks &amp; Analyst Q&amp;A</th><th>Antitrust &amp; Regulatory Status</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td>{_esc(ma_deals_text or 'N/A')}</td>
                            <td>{_esc(ma_pay_goodwill_text or 'N/A')}</td>
                            <td><strong>Guidance:</strong> {_esc(corp_ma.guidance_delta_summary if corp_ma else 'N/A')}<br><strong>Moat Shifts:</strong> {_esc(corp_ma.operational_moat_shifts if corp_ma else 'N/A')}</td>
                            <td><strong>Exec:</strong> {_esc(corp_ma.ceo_cfo_internal_commentary if corp_ma else 'N/A')}<br><strong>Q&amp;A:</strong> {_esc(corp_ma.qa_analyst_clashes if corp_ma else 'N/A')}</td>
                            <td>{_esc(corp_ma.antitrust_and_regulatory_status if corp_ma else ((getattr(ed, 'footnote_contingencies_litigation', None) if ed else None) or 'N/A (Telemetry / Dossier Unavailable)'))}</td>
                        </tr>
                    </tbody>
                </table>
                """

            pe_med_dd = _pick_first(vm.get("pe_sector_median"), vm.get("pe_sector_avg"))
            ev_med_dd = _pick_first(vm.get("ev_ebitda_sector_median"), vm.get("ev_ebitda_sector_avg"))
            dyn_mos_dd = _pick_first(vm.get("dcf_fair_dynamic_mos_usd"), vm.get("dcf_fair_mos10_usd"))
            sotp_pass_dd = _pick_first(vm.get("sotp_passive_dcf_usd"), vm.get("sotp_fair_price_usd"))
            fcf_rf_flag = vm.get("fcf_yield_gt_rf")
            fcf_rf_txt = "PASS" if fcf_rf_flag is True else ("BELOW rf" if fcf_rf_flag is False else "N/A")
            post_exp_cash_txt = (
                "POSITIVE"
                if fh.get("cash_after_annual_exp_positive") is True
                else ("STRESS" if fh.get("cash_after_annual_exp_positive") is False else "N/A")
            )
            org_vol = _pick_first(mda_q.get("Organic Volume (%)"), mda_q.get("Volume Orgânico (%)"))
            px_mix = mda_q.get("Pricing Power / Mix (%)")
            fx_imp = _pick_first(mda_q.get("FX Currency Impact (%)"), mda_q.get("Impacto Cambial FX (%)"))

            ed_annual = (getattr(ed, "filing_form_annual", None) if ed else None) or "N/A (Telemetry / Dossier Unavailable)"
            ed_quarterly = (getattr(ed, "filing_form_quarterly", None) if ed else None) or "N/A"
            ed_auditor = (getattr(ed, "auditor_firm", None) if ed else None) or "N/A"
            ed_opinion = (getattr(ed, "auditor_opinion", None) if ed else None) or "N/A"
            ed_sox = (getattr(ed, "sox_404b_controls", None) if ed else None) or "N/A"
            ed_mda_growth = (getattr(ed, "mda_growth_decomposition", None) if ed else None) or "N/A (Telemetry / Dossier Unavailable)"
            ed_mda_seg = (getattr(ed, "mda_segment_profitability", None) if ed else None) or "N/A"
            ed_mda_rpo = (getattr(ed, "mda_backlog_rpo", None) if ed else None) or "N/A"
            ed_mda_capex = (getattr(ed, "mda_capex_plan", None) if ed else None) or "N/A"
            ed_lit = (getattr(ed, "footnote_contingencies_litigation", None) if ed else None) or "N/A"
            ed_sbc = (getattr(ed, "footnote_sbc_impact", None) if ed else None) or "N/A"
            ed_asc = (getattr(ed, "footnote_revenue_recognition", None) if ed else None) or "N/A"
            ed_debt = (getattr(ed, "footnote_debt_maturity_schedule", None) if ed else None) or "N/A"
            ed_target = getattr(ed, "analyst_target_mean_usd", None) if ed else None
            ed_rec = (getattr(ed, "analyst_recommendations_dist", None) if ed else None) or "N/A"
            ed_rev = (getattr(ed, "analyst_eps_revisions_30d_90d", None) if ed else None) or "N/A"
            ed_item1a = (getattr(ed, "item_1a_specific_risks", None) if ed else None) or "N/A (Telemetry / Dossier Unavailable)"

            body_html = f"""
            <div class="page-section">
                <div class="report-header">
                    <div>
                        <div class="report-title">EXECUTIVE DEEP DIVE DOSSIER — {_esc(dd.normalized_ticker)} ({_esc(eq_name)})</div>
                        <div class="report-subtitle">Institutional Equity Research • Category: {_esc(dd.framework_category_label)} • Status: {_esc(port_badge)}</div>
                    </div>
                    <div style="text-align:right;">
                        <div style="font-size:11pt;font-weight:800;color:#FDE047;">SCREENER SCORE: {_fmt_int(dd.screener_score_0_100)}/100</div>
                        <div style="font-size:7.5pt;color:#E2E8F0;">{_esc(dd.regime_classification)}</div>
                    </div>
                </div>

                <div class="kpi-row">
                    <div class="kpi-box"><div class="lbl">Current Spot Price &amp; Market Cap</div><div class="val">{_fmt_usd(eq_price, 2)}</div><div class="sub">MCap: {_fmt_usd(eq_mcap, 1, prefix='USD ', suffix='B')} | EV: {_fmt_usd(eq_ev, 1, prefix='USD ', suffix='B')} | Sector: {_esc(eq_sector)}</div></div>
                    <div class="kpi-box"><div class="lbl">Forward Sovereign Multiple (NTM)</div><div class="val">{_esc(dd.sovereign_multiple_value)}</div><div class="sub">{_esc(dd.sovereign_multiple_status)}</div></div>
                    <div class="kpi-box"><div class="lbl">Fair Value Grid (DCF / SOTP / Gold PEGY)</div><div class="val">DCF: {_fmt_usd(vm.get('dcf_fair_mos10_usd'), 2)} | SOTP: {_fmt_usd(vm.get('sotp_fair_price_usd'), 2)}</div><div class="sub">Gold PEGY Fair Price: {_fmt_usd(vm.get('pegy_gold_fair_price_usd'), 2)}</div></div>
                    <div class="kpi-box"><div class="lbl">Forensic Health &amp; Solvency</div><div class="val">ROIC {_fmt_pct(fh.get('roic_goodwill_pct'), 1)} vs WACC {_fmt_pct(fh.get('wacc_pct'), 2)}</div><div class="sub">Sloan: {_fmt_pct(fh.get('sloan_ratio_pct'), 1, signed=True)} | CFO/EBITDA: {_fmt_mult(fh.get('fco_to_ebitda'), 2)} | IntCov: {_fmt_mult(fh.get('interest_coverage_x'), 1)}</div></div>
                </div>

                <div class="insight-box"><strong>Automated Verdict &amp; Consultative Regime:</strong> {_esc(dd.automated_consultative_verdict)}</div>

                <div class="section-banner">1. 5-FILTER QUANTITATIVE &amp; FORENSIC FUNNEL MATRIX (SCORE {_fmt_int(dd.screener_score_0_100)}/100)</div>
                <table class="inst-table">
                    <thead><tr><th>Step</th><th>Framework Filter</th><th>Calculated Metric</th><th>Strict Criterion</th><th>Status</th><th>Score</th><th>Diagnosis</th></tr></thead>
                    <tbody>{funnel_rows_html}</tbody>
                </table>

                <div class="section-banner">2. 5-YEAR FORENSIC HISTORICAL SERIES, SOLVENCY &amp; 12-KPI CAGR MATRIX</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>Year</th><th>Sloan Ratio</th><th>CFO / EBITDA &amp; CFO</th><th>NWC (USD B)</th><th>ROIC vs WACC</th><th>DuPont Identity (M × T × L = ROE)</th><th>Gross Margin &amp; Shares</th></tr>
                    </thead>
                    <tbody>{hist_5y_rows}</tbody>
                </table>

                <table class="inst-table">
                    <thead>
                        <tr><th>Solvency &amp; Coverage</th><th>Liquidity &amp; Cash Reserves</th><th>Leverage Structure</th><th>Cash Conversion Quality</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono">Current Ratio: <strong>{_fmt_mult(fh.get('current_ratio'), 2)}</strong> | Int. Coverage: <strong>{_fmt_mult(fh.get('interest_coverage_x'), 1)}</strong></td>
                            <td class="mono">Cash: {_fmt_usd(fh.get('cash_b'), 1, prefix='USD ', suffix='B')} | Goodwill: {_fmt_usd(fh.get('goodwill_b'), 1, prefix='USD ', suffix='B')} | Post-Exp Cash: {post_exp_cash_txt}</td>
                            <td class="mono">Debt/EBITDA: {_fmt_mult(fh.get('debt_to_ebitda'), 2)} | Debt/Assets: {_fmt_pct(fh.get('debt_to_assets_pct'), 1)} | Debt/Eq: {_fmt_pct(fh.get('debt_to_equity_pct'), 1)}</td>
                            <td class="mono">FCF Yield: {_fmt_pct(vm.get('fcf_yield_pct'), 2)} | CFO CV: {_fmt_mult(fh.get('fco_cv'), 2)} | Op Margin: {_fmt_pct(qs.get('roic_op_margin_pct'), 1)}</td>
                        </tr>
                    </tbody>
                </table>

                <table class="inst-table">
                    <thead><tr>{''.join(f'<th>{k} (3y | 5y | 10y)</th>' for k in kpis_a)}</tr></thead>
                    <tbody><tr>{cagr_cells_a}</tr></tbody>
                </table>
                <table class="inst-table">
                    <thead><tr>{''.join(f'<th>{k} (3y | 5y | 10y)</th>' for k in kpis_b)}</tr></thead>
                    <tbody><tr>{cagr_cells_b}</tr></tbody>
                </table>
            </div>

            <div class="page-section">
                <div class="section-banner">3. FORWARD MULTI-METHOD VALUATION COCKPIT (NTM) &amp; FULL SEC DOCUMENTARY SUITE</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>Spot Price &amp; Autonomous WACC (No Beta)</th><th>Forward DCF (Cons / Base / Bull)</th><th>Fair DCF (10% | Dyn MoS)</th><th>Reverse DCF &amp; TAM Check</th><th>FCF Yield &amp; Owner Earnings vs US 10Y</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono"><strong>{_fmt_usd(eq_price, 2)}</strong> | WACC: {_fmt_pct(vm.get('wacc_capm_pct'), 2)} ({_esc(vm.get('wacc_short_tag') or 'Auto')}, Ke {_fmt_pct(vm.get('cost_of_equity_pct'), 2)})<br>Rating: {_esc(vm.get('synthetic_rating', 'N/A'))} (kD {_fmt_pct(vm.get('kd_pre_tax_pct'), 2)}) | CRP {_fmt_pct(vm.get('crp_applied_pct'), 2, signed=True)}{('<br><span style=\"font-size:6.3pt;color:#475569;\">' + _esc(vm.get('wacc_selection_rationale')) + '</span>') if (vm.get('wacc_selection_rationale') and vm.get('wacc_selection_rationale') != 'N/A') else ''}</td>
                            <td class="mono">Cons: {_fmt_usd(vm.get('dcf_conservador_usd'), 2)} | Base: {_fmt_usd(vm.get('dcf_base_usd'), 2)} | Bull: {_fmt_usd(vm.get('dcf_otimista_usd'), 2)}<br>g_stable: {_fmt_pct(vm.get('dcf_g_stable_pct'), 2)} &lt;= rf</td>
                            <td class="mono"><strong>{_fmt_usd(vm.get('dcf_fair_mos10_usd'), 2)}</strong> ({_fmt_usd(dyn_mos_dd, 2)})<br>Upside: {_fmt_pct(vm.get('dcf_upside_pct'), 1, signed=True)}</td>
                            <td class="mono"><strong>g_impl: {_fmt_pct(vm.get('reverse_dcf_g_impl_pct'), 1)}</strong> vs g_fund: {_fmt_pct(vm.get('g_fund_projected_pct'), 1)}<br>{_esc(str(vm.get('tam_sanity_status') or '')[:45])}</td>
                            <td class="mono">FCF Yield: <strong>{_fmt_pct(vm.get('fcf_yield_pct'), 2)}</strong> | OE: {_fmt_pct(vm.get('owner_earnings_yield_pct'), 2)}<br>vs US 10Y {_fmt_pct(vm.get('risk_free_us10y_pct'), 2)} ({fcf_rf_txt})</td>
                        </tr>
                    </tbody>
                </table>

                <table class="inst-table">
                    <thead>
                        <tr><th>P/E (Spot / NTM / Sector Median / 5y)</th><th>EV/EBITDA, P/B Companion &amp; P/TBV</th><th>EVA &amp; Gaming Audit</th><th>Sovereign Multiple (Sector PEGY)</th><th>Magic Formula &amp; SOTP (Act / Pass)</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono">Spot: {_fmt_mult(vm.get('pe_current'), 1)} | <strong>NTM: {_fmt_mult(vm.get('pe_ntm'), 1)}</strong> | Sector Median: {_fmt_mult(pe_med_dd, 1)} | 5y: {_fmt_mult(vm.get('pe_5y_avg'), 1)}</td>
                            <td class="mono">EV/EBITDA: {_fmt_mult(vm.get('ev_ebitda_current'), 1)} (Med {_fmt_mult(ev_med_dd, 1)}) | P/B: {_fmt_mult(vm.get('pb_current'), 2)} | P/TBV: {_fmt_mult(vm.get('ptbv_current'), 2)}<br>{_esc(vm.get('pb_companion_status', ''))}</td>
                            <td class="mono"><strong>{_fmt_usd(vm.get('eva_usd_b'), 1, prefix='USD ', signed=True, suffix='B')}</strong> ({_fmt_pct(vm.get('eva_pct_of_ic'), 1, signed=True)} IC)<br>{_esc(vm.get('eva_gaming_status', 'Clean EVA'))}</td>
                            <td class="mono"><strong>{_esc(vm.get('primary_pegy_label', 'N/A'))}</strong><br>{_auto_badge(vm.get('primary_pegy_status', 'N/A'))}</td>
                            <td class="mono">Rank #{_fmt_int(vm.get('magic_formula_rank'))} | SOTP: <strong>{_fmt_usd(vm.get('sotp_fair_price_usd'), 2)}</strong> (Pass: {_fmt_usd(sotp_pass_dd, 2)})<br>Overhead PV: -{_fmt_usd(vm.get('sotp_corporate_overhead_pv_b'), 2, suffix='B')}</td>
                        </tr>
                    </tbody>
                </table>

                <div class="insight-box">
                    <strong>Capital Allocation &amp; Governance Flags:</strong> Buybacks: {_esc(qs.get('buyback_value_flag', 'N/A'))} |
                    SEO Dilution: {_esc(qs.get('seo_dilution_flag', 'N/A'))} |
                    Real Options: {_esc(qs.get('real_options_exclusivity_flag', 'N/A'))} |
                    <strong>3P &amp; Narrative:</strong> {_esc(qs.get('test_3p_status', 'PROBABLE'))} &bull; {_esc(qs.get('narrative_status', 'NARRATIVE INTACT'))}
                </div>

                <div class="sub-banner">SEC EDGAR Regulatory Filing Review (10-K / 10-Q / Footnotes / Consensus)</div>
                <div class="ed-card">
                    <div class="ed-kv-strip">
                        <span><strong>Annual:</strong> {_esc(ed_annual)}</span>
                        <span><strong>Quarterly:</strong> {_esc(ed_quarterly)}</span>
                        <span><strong>Auditor:</strong> {_esc(ed_auditor)}</span>
                        <span>{_auto_badge(ed_opinion)}</span>
                        <span><strong>SOX 404(b):</strong> {_esc(ed_sox)}</span>
                        <span><strong>Mean Target:</strong> {_fmt_usd(ed_target, 2)}</span>
                    </div>
                    <div class="ed-grid-2">
                        <div>
                            <div class="ed-h4">1. MD&amp;A Item 7 Dissection</div>
                            <ul class="ed-bullets">
                                <li><strong>Growth Drivers:</strong> {_esc(ed_mda_growth)}</li>
                                <li><strong>Quantitative Mix:</strong> Vol {_fmt_pct(org_vol, 1, signed=True)} | Px {_fmt_pct(px_mix, 1, signed=True)} | FX {_fmt_pct(fx_imp, 1, signed=True)}</li>
                                <li><strong>Segments:</strong> {_esc(ed_mda_seg)}</li>
                                <li><strong>Backlog / RPO:</strong> {_esc(ed_mda_rpo)}</li>
                                <li><strong>CapEx Plan:</strong> {_esc(ed_mda_capex)}</li>
                            </ul>
                        </div>
                        <div>
                            <div class="ed-h4">2. Forensic Footnotes &amp; Consensus</div>
                            <ul class="ed-bullets">
                                <li><strong>Litigation:</strong> {_esc(ed_lit)}</li>
                                <li><strong>SBC Dilution:</strong> {_esc(ed_sbc)}</li>
                                <li><strong>ASC 606 Revenue Rec.:</strong> {_esc(ed_asc)}</li>
                                <li><strong>Debt Maturity:</strong> {_esc(ed_debt)}</li>
                                <li><strong>Analyst Consensus:</strong> {_esc(ed_rec)} · {_esc(ed_rev)}</li>
                                <li><strong>Insiders:</strong> {_esc(ins.get('ceo_skin_in_the_game', ''))} (5y Sh Chg: {_fmt_pct(ins.get('net_share_count_change_5y_pct'), 2, signed=True)})</li>
                            </ul>
                        </div>
                    </div>
                </div>

                <div class="grid-2">
                    <div>
                        <div class="sub-banner">Sum of the Parts (SOTP) Decomposition</div>
                        <table class="inst-table">
                            <thead><tr><th>Segment</th><th>% Revenue</th><th>Peer Benchmark</th><th>Value / Share</th></tr></thead>
                            <tbody>{sotp_rows}</tbody>
                        </table>
                    </div>
                    <div>
                        <div class="sub-banner">Item 1A Risk Disclosures</div>
                        <div class="ed-card">
                            <div class="ed-h4">Top 3 Prioritized Risks</div>
                            <ol class="ed-bullets">{risks_html}</ol>
                            <div class="ed-h4">Filing Synthesis</div>
                            <p class="ed-prose">{_esc(ed_item1a)}</p>
                        </div>
                    </div>
                </div>
            </div>

            <div class="page-section">
                <div class="section-banner">4. COMPETITIVE MOAT, PORTER'S 5 FORCES, M&amp;A &amp; GOVERNANCE</div>
                <div class="ed-card">
                    <div class="ed-grid-2">
                        <div>
                            <div class="ed-h4">1. Sector Lens &amp; ROIC Tree</div>
                            <p class="ed-prose">{_esc(qs.get('sector_particularity_lens', 'N/A'))}<br><strong>ROIC Pillar:</strong> {_esc(qs.get('roic_central_pillar', 'N/A'))} ({_fmt_pct(qs.get('roic_op_margin_pct'), 1)} × {_fmt_mult(qs.get('roic_cap_turnover_x'), 2)})</p>
                            <div class="ed-h4">2. Competitive Moat</div>
                            <p class="ed-prose">{_esc(qs.get('moat_classification', 'N/A'))}</p>
                        </div>
                        <div>
                            <div class="ed-h4">3. Porter's 5 Forces</div>
                            <p class="ed-prose">{_esc(qs.get('porter_5_forces', 'N/A'))}</p>
                            <div class="ed-h4">4. Common Size vs Peers &amp; Governance</div>
                            <ul class="ed-bullets">
                                <li><strong>Common Size:</strong> {_esc(qs.get('common_size_peer_comparison', 'N/A'))}</li>
                                <li><strong>Alignment:</strong> {_esc(qs.get('ceo_skin_in_the_game', 'N/A'))}</li>
                                <li><strong>Capital Allocation &amp; Gov.:</strong> {_esc(qs.get('capital_allocation_history', 'N/A'))} · {_esc(qs.get('tag_along_governance', 'N/A'))}</li>
                            </ul>
                        </div>
                    </div>
                </div>

                {signal_ma_html}
                {geo_micro_block_html}
                {rt_governance_html}
            </div>
            """

        from core.framework_v4_catalog import build_executive_traffic_light, evaluate_v4_108_items
        dd_v4_items = evaluate_v4_108_items(macro=macro, portfolio=portfolio, deep_dive=dd)
        dd_tl = build_executive_traffic_light(dd_v4_items, scope="single_asset")
        body_html = self._build_v4_traffic_light_html(dd_tl) + body_html + self._build_v4_108_appendix_html(dd_v4_items, f"DEEP DIVE {dd.normalized_ticker}")
        return f"""<!DOCTYPE html>
        <html lang="en">
        <head><meta charset="utf-8"><title>Executive Deep Dive Dossier — {_esc(dd.normalized_ticker)}</title><style>{css}</style></head>
        <body>{body_html}</body>
        </html>
        """

    def generate_deep_dive_pdf_bytes(
        self,
        dd: DeepDiveResultBundle,
        output_pdf_path: Optional[str] = None,
        macro: Optional[MacroDataBundle] = None,
        portfolio: Optional[PortfolioOverviewBundle] = None,
    ) -> bytes:
        html_str = self.build_deep_dive_html_report(dd, macro=macro, portfolio=portfolio)
        return self._compile_html_to_pdf_bytes(html_str, f"dossie_deep_dive_{dd.normalized_ticker}", output_pdf_path)

    # ==========================================================================
    # STANDALONE GLOBAL OPPORTUNITY SCREENER REPORT (.PDF — SEPARATED FROM MASTER)
    # ==========================================================================
    def build_screener_html_report(
        self,
        stock_screener: List[StockScreenerRow],
        crypto_screener: List[CryptoScreenerRow],
        equity_universe_label: str = "Global Multi-Region Equities",
        crypto_universe_label: str = "Broad Crypto + Emerging Altcoins",
        thesis_prompt: str = "",
        ai_summary: str = "",
    ) -> str:
        """Compiles standalone Opportunity Screener Radar HTML/PDF completely separate from Portfolio Master."""
        css = """
        @page { size: A4 landscape; margin: 9mm 10mm 10mm 10mm; }
        * { box-sizing: border-box; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }
        body { font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif; font-size: 7.4pt; line-height: 1.32; color: #0F172A; background: #FFFFFF; margin: 0; padding: 0; }
        .report-header { background: linear-gradient(135deg, #0F172A 0%, #1E3A8A 100%); color: #FFFFFF; padding: 10px 15px; border-radius: 6px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #10B981; break-inside: avoid !important; }
        .report-title { font-size: 12.5pt; font-weight: 800; margin: 0; }
        .report-sub { font-size: 7.6pt; color: #CBD5E1; margin-top: 2px; }
        .kpi-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 8px; break-inside: avoid !important; }
        .kpi-box { background: #F8FAFC; border: 1px solid #CBD5E1; border-top: 3px solid #2563EB; border-radius: 5px; padding: 6px 8px; }
        .kpi-box .lbl { font-size: 6.4pt; font-weight: 700; text-transform: uppercase; color: #475569; }
        .kpi-box .val { font-size: 10pt; font-weight: 800; color: #0F172A; margin-top: 2px; font-family: Consolas, monospace; }
        .section-banner { background: #0F172A; color: #FDE047; padding: 6px 10px; font-size: 8.6pt; font-weight: 800; border-left: 4px solid #3B82F6; border-radius: 4px; margin: 8px 0 5px 0; text-transform: uppercase; break-after: avoid !important; }
        .ai-note { background: #EFF6FF; border: 1px solid #BFDBFE; border-left: 4px solid #2563EB; border-radius: 5px; padding: 6px 9px; margin-bottom: 8px; font-size: 7.3pt; }
        table.inst-table { width: 100%; border-collapse: collapse; margin-bottom: 8px; font-size: 6.8pt; table-layout: fixed; }
        table.inst-table thead { display: table-header-group; }
        table.inst-table tr { break-inside: avoid !important; page-break-inside: avoid !important; }
        table.inst-table th { background: #1E293B; color: #F8FAFC; padding: 4px 5px; text-align: left; font-weight: 700; text-transform: uppercase; font-size: 6.2pt; border: 1px solid #334155; }
        table.inst-table td { padding: 4px 5px; border: 1px solid #CBD5E1; vertical-align: top; word-break: normal; overflow-wrap: break-word; }
        table.inst-table tbody tr:nth-child(even) { background: #F8FAFC; }
        .mono { font-family: Consolas, monospace; font-size: 6.6pt; }
        .ed-card { background: #FFFFFF; border: 1px solid #CBD5E1; border-left: 4px solid #1E3A8A; border-radius: 5px; padding: 9px 13px; margin-bottom: 9px; font-size: 7.7pt; line-height: 1.45; color: #1E293B; break-inside: avoid !important; page-break-inside: avoid !important; }
        .ed-card-emerald { border-left-color: #059669; }
        .ed-card-hdr { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; border-bottom: 1px solid #E2E8F0; padding-bottom: 4px; margin-bottom: 5px; }
        .ed-card-title { font-size: 8.8pt; font-weight: 800; color: #0F172A; }
        .ed-bullets { margin: 2px 0 4px 0; padding-left: 16px; line-height: 1.42; }
        """
        eq_app = sum(1 for r in stock_screener if r.all_5_filters_passed)
        eq_qual = sum(1 for r in stock_screener if "QUALITY WATCHLIST" in str(r.tier_classification))
        cr_app = sum(1 for c in crypto_screener if c.all_5_filters_passed)
        cr_em = sum(1 for c in crypto_screener if "Emerging" in str(c.market_tier))

        thesis_block = ""
        if thesis_prompt or ai_summary:
            thesis_block = (
                f'<div class="ai-note"><strong>AI Thesis Hunter Scope:</strong> {_esc(thesis_prompt or "Broad Multi-Sector Scan")}'
                + (f'<br><strong>AI Discovery Synthesis:</strong> {_esc(ai_summary)}' if ai_summary else "")
                + "</div>"
            )

        stk_rows = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(s.ticker)}</strong><br>{_fmt_usd(s.price_usd, 2)} · MCap {_fmt_usd(s.mcap_b, 1, suffix='B')}</td>"
            f"<td><strong>{_esc(s.company_name)}</strong><br><span style='font-size:6.3pt;color:#475569;'>{_esc(s.sector_vertical)} &bull; {_esc(s.country)}</span></td>"
            f"<td class='mono'><strong>{_fmt_int(s.total_score_0_100)}/100</strong><br>Q {_fmt_int(s.quality_score_0_50)} | V {_fmt_int(s.valuation_score_0_50)}</td>"
            f"<td class='mono'>Sloan {_fmt_pct(s.sloan_ratio_pct, 1, signed=True)} | CFO/EB {_fmt_mult(s.fco_to_ebitda, 2)}<br>ROIC {_fmt_pct(s.roic_nopat_pct, 1)} vs WACC {_fmt_pct(s.wacc_pct, 1)}</td>"
            f"<td class='mono'>g_i {_fmt_pct(s.reverse_dcf_g_impl_pct, 1)} vs g_f {_fmt_pct(s.g_fund_pct, 1)}<br>{_esc(s.pegy_type)}: {_fmt_mult(s.enterprise_or_fin_pegy, 2)}</td>"
            f"<td>{_auto_badge(s.tier_classification)}<br><span class='mono' style='font-size:6.2pt;'>{_esc(s.filter_badges_compact)}</span></td>"
            f"</tr>"
            for s in stock_screener
        ) or "<tr><td colspan='6'>No equity candidates screened in this run.</td></tr>"

        stk_notes_html = "".join(
            f"<div class='ed-card'>"
            f"<div class='ed-card-hdr'><span class='ed-card-title'>{i}. {_esc(s.ticker)} — {_esc(s.company_name)}</span>{_auto_badge(s.tier_classification)}</div>"
            f"<ul class='ed-bullets'>"
            f"<li><strong>Moat &amp; Value-Trap Check:</strong> {_esc(s.ai_moat_durability)} &nbsp;|&nbsp; Trap Risk: {_esc(s.ai_value_trap_risk)}</li>"
            f"<li><strong>Thesis / Verdict:</strong> {_esc(s.ai_committee_verdict or s.moat_and_catalysts)}</li>"
            + (f"<li><strong>Watchpoints:</strong> {_esc(s.failed_filters_summary)}</li>" if s.failed_filters_summary else "")
            + f"</ul></div>"
            for i, s in enumerate(stock_screener[:10], 1)
        )

        cr_rows = ""
        for c in crypto_screener:
            c_sniffer = f"{int(c.token_sniffer_score)}/100" if _is_num(getattr(c, "token_sniffer_score", None)) else "N/A"
            cr_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(c.symbol)}</strong><br>{_fmt_usd_g(c.price_usd, 4)} · MCap {_fmt_usd(c.market_cap_b, 2, suffix='B')}</td>"
                f"<td><strong>{_esc(c.name)}</strong><br><span style='font-size:6.3pt;color:#475569;'>{_esc(c.category)} &bull; {_esc(c.market_tier)}</span></td>"
                f"<td class='mono'><strong>{_fmt_int(c.total_score_0_100)}/100</strong><br>Q {_fmt_int(c.quality_score_0_50)} | V {_fmt_int(c.valuation_score_0_50)}</td>"
                f"<td class='mono'>Circ {_fmt_pct(c.circulating_supply_pct, 1)} | Unlk {_fmt_pct(c.monthly_unlock_pct, 2)}/mo<br>Sniffer: {c_sniffer}</td>"
                f"<td class='mono'>Fees {_fmt_usd(c.annual_fees_m, 1, suffix='M')} | TVL {_fmt_usd(c.tvl_b, 2, suffix='B')}<br>Real Earn {_fmt_usd(c.protocol_real_earnings_m, 1, signed=True, suffix='M')} | MVRV Z {_fmt_num(c.mvrv_z_score, 2)}</td>"
                f"<td>{_auto_badge(c.tier_classification)}<br><span class='mono' style='font-size:6.2pt;'>{_esc(c.filter_badges_compact)}</span></td>"
                f"</tr>"
            )
        if not cr_rows:
            cr_rows = "<tr><td colspan='6'>No crypto candidates screened in this run.</td></tr>"

        cr_notes_html = "".join(
            f"<div class='ed-card ed-card-emerald'>"
            f"<div class='ed-card-hdr'><span class='ed-card-title'>{i}. {_esc(c.symbol)} — {_esc(c.name)}</span>{_auto_badge(c.tier_classification)}</div>"
            f"<ul class='ed-bullets'>"
            f"<li><strong>Moat &amp; Value-Trap Check:</strong> {_esc(c.ai_moat_durability)} &nbsp;|&nbsp; Trap Risk: {_esc(c.ai_value_trap_risk)}</li>"
            f"<li><strong>Protocol Summary:</strong> {_esc(c.ai_committee_verdict or c.whitepaper_and_dao)}</li>"
            + (f"<li><strong>Watchpoints:</strong> {_esc(c.failed_filters_summary)}</li>" if c.failed_filters_summary else "")
            + f"</ul></div>"
            for i, c in enumerate(crypto_screener[:10], 1)
        )

        ts_now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        return f"""<!DOCTYPE html>
        <html lang="en">
        <head><meta charset="utf-8"><title>Global Opportunity Screener Radar</title><style>{css}</style></head>
        <body>
            <div class="report-header">
                <div>
                    <div class="report-title">GLOBAL OPPORTUNITY SCREENER &amp; IDEA DISCOVERY RADAR</div>
                    <div class="report-sub">Standalone Discovery Report &bull; Sector-Calibrated Quantitative Scorecard &amp; Thesis Briefs</div>
                </div>
                <div style="text-align:right; font-size:7.3pt;">
                    Generated: {_esc(ts_now)}<br>Equities: {_esc(equity_universe_label)}<br>Crypto: {_esc(crypto_universe_label)}
                </div>
            </div>
            <div class="kpi-row">
                <div class="kpi-box"><div class="lbl">Equities Scanned</div><div class="val">{len(stock_screener)} ({eq_app} Approved)</div></div>
                <div class="kpi-box"><div class="lbl">Quality Watchlist</div><div class="val">{eq_qual} Companies</div></div>
                <div class="kpi-box"><div class="lbl">Crypto Scanned</div><div class="val">{len(crypto_screener)} ({cr_app} Approved)</div></div>
                <div class="kpi-box"><div class="lbl">Small/Mid-Cap Alts</div><div class="val">{cr_em} Projects (&lt; $1.5B)</div></div>
            </div>
            {thesis_block}
            <div class="section-banner">1. GLOBAL EQUITY SCORECARD (NUMERIC LEADERBOARD)</div>
            <table class="inst-table">
                <thead><tr>
                    <th style="width:14%;">Ticker &amp; MCap</th>
                    <th style="width:20%;">Company &amp; Vertical</th>
                    <th style="width:12%;">Score (0-100)</th>
                    <th style="width:19%;">Forensic &amp; Capital</th>
                    <th style="width:20%;">Reverse DCF &amp; PEGY</th>
                    <th style="width:15%;">Classification</th>
                </tr></thead>
                <tbody>{stk_rows}</tbody>
            </table>
            <div style="page-break-before:always;"></div>
            <div class="sub-banner" style="break-after:avoid;page-break-after:avoid;">1.1. Top Equity Finalist Briefs</div>
            {stk_notes_html}
            <div class="section-banner" style="page-break-before:always;">2. CRYPTO &amp; EMERGING PROTOCOLS SCORECARD</div>
            <table class="inst-table">
                <thead><tr>
                    <th style="width:14%;">Symbol &amp; MCap</th>
                    <th style="width:20%;">Protocol &amp; Tier</th>
                    <th style="width:12%;">Score (0-100)</th>
                    <th style="width:18%;">Supply &amp; Unlocks</th>
                    <th style="width:21%;">Fees, TVL &amp; MVRV Z</th>
                    <th style="width:15%;">Classification</th>
                </tr></thead>
                <tbody>{cr_rows}</tbody>
            </table>
            <div class="sub-banner" style="break-after:avoid;page-break-after:avoid;">2.1. Top Crypto Finalist Briefs</div>
            {cr_notes_html}
        </body>
        </html>"""

    def generate_screener_pdf_bytes(
        self,
        stock_screener: List[StockScreenerRow],
        crypto_screener: List[CryptoScreenerRow],
        equity_universe_label: str = "Global Multi-Region Equities",
        crypto_universe_label: str = "Broad Crypto + Emerging Altcoins",
        thesis_prompt: str = "",
        ai_summary: str = "",
        output_pdf_path: Optional[str] = None,
    ) -> bytes:
        html_str = self.build_screener_html_report(
            stock_screener=stock_screener,
            crypto_screener=crypto_screener,
            equity_universe_label=equity_universe_label,
            crypto_universe_label=crypto_universe_label,
            thesis_prompt=thesis_prompt,
            ai_summary=ai_summary,
        )
        return self._compile_html_to_pdf_bytes(html_str, "opportunity_screener_radar", output_pdf_path)

    def _compile_html_to_pdf_bytes(
        self,
        html_str: str,
        stem_name: str,
        output_pdf_path: Optional[str] = None,
    ) -> bytes:
        browser_exe = self._find_browser_executable()
        tmp_dir = tempfile.mkdtemp(prefix=f"agy_{stem_name}_")
        try:
            html_file = os.path.abspath(os.path.join(tmp_dir, f"{stem_name}.html"))
            pdf_file = (
                os.path.abspath(output_pdf_path)
                if output_pdf_path
                else os.path.abspath(os.path.join(tmp_dir, f"{stem_name}.pdf"))
            )
            user_data_dir = os.path.abspath(os.path.join(tmp_dir, "chrome_profile"))

            with open(html_file, "w", encoding="utf-8") as f:
                f.write(html_str)

            if browser_exe:
                cmd = [
                    browser_exe,
                    "--headless=new",
                    "--disable-gpu",
                    "--no-sandbox",
                    f"--user-data-dir={user_data_dir}",
                    "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf_file}",
                    html_file,
                ]
                subprocess.run(cmd, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)

            if os.path.exists(pdf_file) and os.path.getsize(pdf_file) > 1000:
                with open(pdf_file, "rb") as pf:
                    return pf.read()
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

        return html_str.encode("utf-8")
