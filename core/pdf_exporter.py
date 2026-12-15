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
    return html.escape(str(val if val is not None else ""))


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


def _auto_badge(text: str) -> str:
    low = str(text).lower()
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
    def _build_backtest_tables_html(
        self,
        backtest: Optional[Dict[str, Any]],
        capital_usd: float,
    ) -> str:
        if not isinstance(backtest, dict) or not backtest:
            return ""

        cagr = float(backtest.get("portfolio_cagr_pct", 0.0))
        vol = float(backtest.get("annualized_vol_pct", 0.0))
        period_days = int(backtest.get("period_days", 0))
        sharpe = float(backtest.get("sharpe_ratio", 0.0))
        sortino = float(backtest.get("sortino_ratio", 0.0))
        calmar = float(backtest.get("calmar_ratio", 0.0))
        max_dd = float(backtest.get("max_drawdown_pct", 0.0))
        spy_cagr = float(backtest.get("spy_cagr_pct", 0.0))
        btc_cagr = float(backtest.get("btc_cagr_pct", 0.0))
        var95 = float(backtest.get("var_95_daily_pct", 0.0))
        cvar95 = float(backtest.get("cvar_95_daily_pct", 0.0))
        var99 = float(backtest.get("var_99_daily_pct", 0.0))
        cvar99 = float(backtest.get("cvar_99_daily_pct", 0.0))
        port_beta_252d = float(backtest.get("portfolio_beta_252d", 1.05))
        j_alpha = float(backtest.get("jensens_alpha_pct", 0.0))
        exp_sml = float(backtest.get("expected_sml_cagr_pct", 12.0))
        div_status = str(backtest.get("diversification_status") or "10–25 low-correlation target band")

        sh = backtest.get("shannon_vs_bh") or {}
        sh_final = float(sh.get("shannon_final_usd", capital_usd))
        bh_final = float(sh.get("passive_final_usd", capital_usd))
        alpha_pct = float(sh.get("shannon_alpha_pct", 0.0))
        alpha_usd = float(sh.get("shannon_alpha_usd", 0.0))
        months_sim = int(sh.get("months_simulated", 0))

        stress_rows = backtest.get("stress_tests") or []
        stress_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(s.get('Scenario', ''))}</strong></td>"
            f"<td>{_esc(s.get('Shock Assumptions', ''))}</td>"
            f"<td class='mono' style='color:#991B1B;'><strong>{float(s.get('Estimated Portfolio Impact (%)', 0.0)):+.2f}%</strong></td>"
            f"<td class='mono'>USD {float(s.get('Estimated Capital Impact (USD)', 0.0)):+,.0f}</td>"
            f"</tr>"
            for s in stress_rows
        )
        if not stress_html:
            stress_html = "<tr><td colspan='4'>Insufficient live price history to compute crisis stress-tests.</td></tr>"

        return f"""
        <div class="grid-2" style="break-inside:avoid; margin-top:6px;">
            <div>
                <div class="sub-banner">6.3A. 3-Year Historical Backtest, Tail-Risk (Daily VaR &amp; CVaR) &amp; Shannon DCA Alpha</div>
                <table class="inst-table">
                    <thead><tr><th style="width:36%;">Quantitative Risk / Return Dimension</th><th style="width:64%;">Calculated 3Y Realized Telemetry</th></tr></thead>
                    <tbody>
                        <tr><td><strong>3Y Portfolio CAGR &amp; Ann. Volatility</strong></td><td class="mono"><strong>{cagr:+.2f}% p.a.</strong> | Volatility: {vol:.1f}% p.a. ({period_days} trading days)</td></tr>
                        <tr><td><strong>Risk-Adjusted Ratios &amp; Max Drawdown</strong></td><td class="mono">Sharpe: <strong>{sharpe:.2f}</strong> | Sortino: <strong>{sortino:.2f}</strong> | Calmar: <strong>{calmar:.2f}x</strong> | Max DD: <strong>-{max_dd:.2f}%</strong></td></tr>
                        <tr><td><strong>252d Ex-Ante Beta (Risk Only) &amp; Jensen's Alpha</strong></td><td class="mono">Beta (252d vs SPY): <strong>{port_beta_252d:.2f}x</strong> | Expected SML: {exp_sml:.2f}% | <strong>Jensen α: {j_alpha:+.2f}%</strong></td></tr>
                        <tr><td><strong>Diversification &amp; Correlation Monitor (10–25 Band)</strong></td><td class="mono">{_esc(div_status)}</td></tr>
                        <tr><td><strong>Benchmark 3Y CAGRs (SPY &amp; BTC-USD)</strong></td><td class="mono">S&amp;P 500 (SPY): <strong>{spy_cagr:+.2f}% p.a.</strong> | Bitcoin (BTC-USD): <strong>{btc_cagr:+.2f}% p.a.</strong></td></tr>
                        <tr><td><strong>Daily Tail-Risk (Historical VaR &amp; CVaR)</strong></td><td class="mono">95% VaR: -{var95:.2f}% (CVaR: -{cvar95:.2f}%) | 99% VaR: -{var99:.2f}% (CVaR: -{cvar99:.2f}%)</td></tr>
                        <tr><td><strong>Shannon Inflow DCA vs. Passive Buy &amp; Hold ({months_sim}m)</strong></td><td class="mono">Shannon Final: <strong>USD {sh_final:,.0f}</strong> vs Passive: USD {bh_final:,.0f} (<strong>Alpha: {alpha_pct:+.2f}% / USD {alpha_usd:+,.0f}</strong>)</td></tr>
                    </tbody>
                </table>
            </div>
            <div>
                <div class="sub-banner">6.3B. Historical Crisis Regime &amp; Realized Tail Stress-Tests</div>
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
        cycle_rows = (ai_b.get("defi_cycle_rows") if ai_b else None) or intel.build_defi_cycle_indicators(cryptos)
        narratives = (ai_b.get("defi_narratives") if ai_b else None) or intel.get_defi_narratives()

        focus_tk = (focus_ticker or "").strip().upper()
        positions_view = portfolio.positions
        lt_holdings_view = portfolio.lookthrough_holdings
        timing_rows_view = risk_timing.consultative_asset_timing_table
        if focus_tk:
            positions_view = [p for p in portfolio.positions if p.ticker.upper() == focus_tk] or portfolio.positions
            equities = [e for e in equities if e.ticker.upper() == focus_tk]
            cryptos = {k: v for k, v in cryptos.items() if k.upper() == focus_tk}
            eq_filings = [f for f in eq_filings if f.ticker.upper() == focus_tk]
            cr_filings = [f for f in cr_filings if f.symbol.upper() == focus_tk]
            sens_rows = [s for s in sens_rows if s.ticker.upper() == focus_tk]
            micro_events = [m for m in micro_events if m.asset_ticker.upper() == focus_tk]
            timing_rows_view = [r for r in risk_timing.consultative_asset_timing_table if r.asset_ticker.upper() == focus_tk] or risk_timing.consultative_asset_timing_table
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

        sp = macro.sahm_paired
        sos = macro.sos_indicator
        pmi = macro.pmi_analysis
        yc = macro.yield_curve
        mon = macro.monetary_aggregates
        pr = risk_timing.performance_risk_metrics
        vx = risk_timing.vix_indicator
        ltv = risk_timing.convex_ltv_panel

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
        verts_html = " | ".join(f"<strong>{k}:</strong> {v:.2f}%" for k, v in yc["vertices"].items())

        geo_rows_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(g.global_event)}</strong><br><span style='font-size:6.8pt;color:#475569;'>{_esc(g.region_vector)}</span></td>"
            f"<td>{_auto_badge(g.severity)}</td>"
            f"<td class='mono'><strong>{_esc(g.affected_portfolio_assets)}</strong></td>"
            f"<td>{_esc(g.revenue_or_production_exposed_pct)}</td>"
            f"<td>{_esc(g.fundamental_impact_mechanism)}</td>"
            f"<td>{_esc(g.country_liquidity_risk_assessment)}</td>"
            f"</tr>"
            for g in geo_matrix
        )

        disr_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(d.mega_trend)}</strong><br><span style='font-size:6.8pt;color:#475569;'>{_esc(d.time_horizon)}</span></td>"
            f"<td>{_esc(d.disruption_mechanism)}</td>"
            f"<td class='mono'><strong>{_esc(d.winners_in_portfolio)}</strong></td>"
            f"<td>{_esc(d.vulnerable_or_hedged_assets)}</td>"
            f"<td>{_esc(d.quantitative_kpi_to_watch)}</td>"
            f"</tr>"
            for d in disruptions
        )

        sens_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(s.ticker)}</strong><br><span style='font-size:6.8pt;'>{_esc(s.company_name)}</span></td>"
            f"<td>{_esc(s.interest_rate_sensitivity)}</td>"
            f"<td>{_esc(s.usd_dxy_and_fx_sensitivity)}</td>"
            f"<td>{_esc(s.tariff_and_supply_chain_exposure)}</td>"
            f"<td>{_esc(s.energy_and_ai_capex_linkage)}</td>"
            f"<td>{_auto_badge(s.net_macro_positioning_verdict)}</td>"
            f"</tr>"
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
            f"Portfolio Position Decision Mode &bull; Target {focus_pos.target_weight_pct:.2f}% vs Current {focus_pos.current_weight_pct:.2f}% ({focus_pos.weight_drift_pp:+.2f}pp) &bull; P&amp;L {focus_pos.pnl_pct:+.1f}% | Same 360° Master Engine Scoped to {_esc(focus_tk)}"
            if focus_pos is not None
            else "Consolidated Portfolio Master Document (All 6 Portfolio Chapters) &bull; Forward (NTM) Analytics, Forensic Accounting, SEC 10-K/M&amp;A/Porter Dossiers, Whitepapers/Unlocks, DeFi &amp; Risk/LTV Timing"
        )
        kpi1_lbl = f"Position Focus ({_esc(focus_tk)})" if focus_pos is not None else f"Portfolio Allocation ({len(portfolio.positions)} Holdings)"
        kpi1_val = (
            f"Target {focus_pos.target_weight_pct:.2f}% | P&amp;L {focus_pos.pnl_pct:+.1f}%"
            if focus_pos is not None
            else f"{portfolio.total_crypto_pct:.0f}% Crypto / {portfolio.total_hard_assets_pct:.0f}% Hard-Assets"
        )
        kpi1_sub = (
            f"Allocated: ${focus_pos.allocated_usd:,.0f} | LTV Collateral: {'YES' if focus_pos.ltv_turbo_eligible else 'NO'}"
            if focus_pos is not None
            else f"Effective Gross Exposure (w/ QLD 2x): {portfolio.effective_gross_exposure_pct:.1f}%"
        )

        sec1_html = f"""
        <div class="page-section">
            <div class="report-header" style="break-inside:avoid; page-break-inside:avoid;">
                <div>
                    <div class="report-title">{hdr_title}</div>
                    <div class="report-subtitle">{hdr_sub}</div>
                </div>
                <div style="text-align:right;">
                    <div style="font-size:9.5pt;font-weight:800; color:#FDE047;">BASE CAPITAL: USD {portfolio.capital_usd:,.0f}</div>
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
                    <div class="val">{sp['sahm_current_pct']:+.2f}% (SOS: {sos['sos_current']:.3f})</div>
                    <div class="sub">Payroll: {sp['payroll_mom_thousands']:+.0f}k | ICSA: {sp['icsa_current']:,}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">10Y-2Y Spread &amp; Curve Dynamics</div>
                    <div class="val">{yc['spread_10y_2y_bps']:+.1f} bps ({_esc(yc['ends_dynamics_quality'])})</div>
                    <div class="sub">10Y: {yc['us10y_pct']:.2f}% | 2Y: {yc['us2y_pct']:.2f}% | Δ2Y: {yc['delta_60d_2y_bps']:+.0f}bps</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Global Liquidity (M2 vs. DXY &amp; DeFi TVL)</div>
                    <div class="val">M2 ${mon['m2_trillions']:.2f}T | DXY {mon['dxy_current']:.2f}</div>
                    <div class="sub">Fed BS: ${mon['fed_balance_sheet_trillions']:.2f}T | DeFi TVL: ${llama_stats['total_defi_tvl_b']:.1f}B</div>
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
                            <tr><td><strong>Sahm's Rule (U3 3m-MA - 12m Min)</strong></td><td class="mono">{sp['sahm_current_pct']:+.2f}% (3m-MA: {sp['unrate_3m_ma_pct']:.2f}%)</td><td>&gt;= +0.50% (Recession)</td><td>{_auto_badge(sp['paired_verdict'])}</td></tr>
                            <tr><td><strong>Mandatory Pair 1: Payroll (PAYEMS)</strong></td><td class="mono">{sp['payroll_mom_thousands']:+.1f}k MoM (3m-Avg: {sp['payroll_3m_avg_thousands']:+.1f}k)</td><td>&lt;= 0 confirms recession</td><td>{_auto_badge(sp['payroll_status'])}</td></tr>
                            <tr><td><strong>Mandatory Pair 2: Initial Claims (ICSA)</strong></td><td class="mono">{sp['icsa_current']:,} (4w-MA: {sp['icsa_4w_ma']:,})</td><td>Rising confirms layoffs</td><td>{_auto_badge(sp['icsa_trend_status'])}</td></tr>
                            <tr><td><strong>SOS Indicator (Weekly Recession)</strong></td><td class="mono">{sos['sos_current']:.3f} (13w-MA: {sos['insured_unemp_13w_ma']:.3f}%)</td><td>&gt; 0.20 = Recession</td><td>{_auto_badge(sos['status'])}</td></tr>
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
                        <td class="mono">PMI Services: {pmi['pmi_services_current']:.1f} (3m ago: {pmi['pmi_Services_3m_ago']:.1f})<br>PMI Manufacturing: {pmi['pmi_manufacturing_current']:.1f} (Spread: {pmi['services_vs_mfg_spread']:+.1f})</td>
                        <td>&gt; 50 Expansion | &gt; 60 Inflation Risk | &lt; 50 Contraction<br><strong>Sweet Spot:</strong> Moderating recently but &gt; 50</td>
                        <td>{_auto_badge(pmi['automated_insight'])}<br>Structural relationship: <strong>Services &gt; Manufacturing ({'Confirmed' if pmi['services_gt_manufacturing'] else 'Inverted'})</strong></td>
                    </tr>
                    <tr>
                        <td><strong>Yield Curve &amp; Curve Dynamics</strong></td>
                        <td class="mono">Spread 10Y-2Y: {yc['spread_10y_2y_pct']:+.2f}% ({yc['spread_10y_2y_bps']:+.1f} bps) | Δ60d 2Y: {yc['delta_60d_2y_bps']:+.0f}bps | Δ60d 10Y: {yc['delta_60d_10y_bps']:+.0f}bps<br>{verts_html}</td>
                        <td>2Y dropping faster than 10Y &rarr; <strong>BULL STEEPENING</strong><br>Crossing &gt; 0 post-inversion = <strong>Uninversion Alert</strong></td>
                        <td>{_auto_badge(yc['ends_dynamics_insight'])}<br>{_esc(yc['uninversion_note'])}</td>
                    </tr>
                    <tr>
                        <td><strong>Fed Balance Sheet &amp; M2 vs. DXY</strong></td>
                        <td class="mono">WALCL: ${mon['fed_balance_sheet_trillions']:.3f}T ({mon['fed_bs_yoy_chg_pct']:+.2f}% YoY) | M2: ${mon['m2_trillions']:.2f}T ({mon['m2_yoy_chg_pct']:+.2f}% YoY)<br>DXY: {mon['dxy_current']:.2f} ({mon['dxy_3m_chg_pct']:+.2f}% 3m) | Gold: ${mon['gold_usd']:,.0f} | S&amp;P 500: {mon['sp500_current']:,.0f}</td>
                        <td><strong>Positive Regime:</strong> Expanding M2 Money Supply AND Weakening Dollar (DXY)</td>
                        <td><strong>{_esc(mon['qe_qt_status'])}</strong> | {_auto_badge(mon['scenario_verdict'])}</td>
                    </tr>
                    <tr>
                        <td><strong>Credit Spreads (HY &amp; IG OAS)</strong></td>
                        <td class="mono">HY OAS: <strong>{mon.get('hy_credit_spread_pct', 3.45):.2f}%</strong> ({_esc(mon.get('hy_credit_source', 'FRED'))})<br>IG OAS: <strong>{mon.get('ig_credit_spread_pct', 1.05):.2f}%</strong> ({_esc(mon.get('ig_credit_source', 'FRED'))})</td>
                        <td><strong>HY &lt; 3.5%</strong> Risk-On / <strong>&gt; 5.0%</strong> Stress | <strong>IG &lt; 1.2%</strong> Benign / <strong>&gt; 2.0%</strong> Stress</td>
                        <td>{_auto_badge(mon.get('hy_credit_regime', 'Normal'))} | {_esc(mon.get('ig_credit_regime', 'Tight / Risk-On'))}</td>
                    </tr>
                </tbody>
            </table>
        </div>

        <div class="page-section">
            <div class="sub-banner">1.3. Global Geopolitical Impact Matrix (% of Exposed Revenue/Production from SEC 10-Ks &amp; Fundamental Transmission)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:20%;">Geopolitical / Regulatory Vector</th>
                        <th style="width:10%;">Severity</th>
                        <th style="width:13%;">Portfolio Holdings</th>
                        <th style="width:19%;">% Exposed Revenue/Production (10-K)</th>
                        <th style="width:24%;">Transmission Mechanism into Fundamentals</th>
                        <th style="width:14%;">Jurisdictional Risk</th>
                    </tr>
                </thead>
                <tbody>{geo_rows_html}</tbody>
            </table>

            <div class="sub-banner">1.4. Mega-Trends, Disruptive Technologies &amp; Sectorial Reconfiguration Radar</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:20%;">Mega-Trend / Technological Disruption</th>
                        <th style="width:28%;">Industry Disruption Mechanism</th>
                        <th style="width:16%;">Portfolio Beneficiaries</th>
                        <th style="width:18%;">Vulnerable Sectors / Hedge</th>
                        <th style="width:18%;">Quantitative KPI to Monitor</th>
                    </tr>
                </thead>
                <tbody>{disr_html}</tbody>
            </table>

            <div class="sub-banner">1.5. Individual Macro Sensitivity Matrix per Hard-Asset Holding (US 10Y Rates, DXY Dollar, Tariffs &amp; Energy/AI)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:11%;">Portfolio Holding</th>
                        <th style="width:22%;">Interest Rate Sensitivity (US 10Y / Fed)</th>
                        <th style="width:18%;">Dollar Sensitivity (DXY / FX)</th>
                        <th style="width:19%;">Tariff &amp; Supply Chain Exposure</th>
                        <th style="width:17%;">Energy &amp; AI CapEx Linkage</th>
                        <th style="width:13%;">Macro Positioning</th>
                    </tr>
                </thead>
                <tbody>{sens_html}</tbody>
            </table>
        </div>
        """

        # ======================================================================
        # SECTION 2: PORTFOLIO HOLDINGS, LOOK-THROUGH OVERLAP DECOMPOSITION,
        #          CONTABILIDADE FORENSE (SEM ALTMAN Z) & VALUATION FORWARD (NTM)
        # ======================================================================
        pos_rows_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(p.ticker)}</strong><br><span style='font-size:6.8pt;color:#475569;'>{_esc(p.name)}</span></td>"
            f"<td>{_badge(p.category, 'purple' if 'Crypto' in p.category else ('green' if 'ETF' in p.category else 'blue'))}</td>"
            f"<td class='mono'>Target: <strong>{p.target_weight_pct:.2f}%</strong><br>Current: {p.current_weight_pct:.2f}% ({p.weight_drift_pp:+.2f}pp)</td>"
            f"<td class='mono'><strong>${p.allocated_usd:,.0f}</strong><br>Avg ${p.avg_buy_price_usd:,.2f} &rarr; Spot <strong>${p.current_price_usd:,.2f}</strong></td>"
            f"<td class='mono' style='color:{'#166534' if p.pnl_pct >= 0 else '#991B1B'};'><strong>{p.pnl_pct:+.1f}%</strong><br>(${p.pnl_usd:+,.0f})</td>"
            f"<td>{_badge('Yes (LTV Collateral)', 'green') if p.ltv_turbo_eligible else _badge('No (Volatile)', 'slate')}</td>"
            f"<td><strong>Role:</strong> {_esc(p.role_description)}<br><strong>Yield:</strong> {_esc(p.yield_mechanism)}</td>"
            f"</tr>"
            for p in positions_view
        )

        lt_rows_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(h.ticker)}</strong></td>"
            f"<td>{_esc(h.company_name)}<br><span style='font-size:6.7pt;color:#475569;'>{_esc(h.sector)}</span></td>"
            f"<td class='mono'><strong>{h.direct_weight_pct:.2f}%</strong></td>"
            f"<td class='mono'>SPY: {h.spy_indirect_pct:.2f}% | QQQ: {h.qqq_indirect_pct:.2f}%<br>QLD 2x: {h.qld_2x_indirect_pct:.2f}% | ITA: {h.ita_indirect_pct:.2f}%</td>"
            f"<td class='mono'>{h.total_indirect_pct:.2f}%</td>"
            f"<td class='mono' style='background:#EFF6FF; font-weight:800;'>{h.total_effective_lookthrough_pct:.2f}% (${h.effective_exposure_usd:,.0f})</td>"
            f"<td>{_esc(h.overlap_sources)}</td>"
            f"</tr>"
            for h in lt_holdings_view
        )

        sec_lt_rows_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(s.get('Sector / Look-Through Block', s.get('Bloco / Setor Look-Through', '')))}</strong></td>"
            f"<td class='mono'>{s.get('Nominal Weight (%)', s.get('Peso Nominal (%)', 0.0)):.2f}%</td>"
            f"<td class='mono'><strong>{s.get('Effective Look-Through Exposure (%)', s.get('Exposição Efetiva Look-Through (%)', 0.0)):.2f}%</strong></td>"
            f"<td class='mono'>${s.get('Financial Exposure ($)', s.get('Exposição Financeira (USD)', 0.0)):,.0f}</td>"
            f"<td>{_esc(s.get('Primary Contributing Assets', s.get('Principais Ativos Contribuintes', '')))}</td>"
            f"</tr>"
            for s in portfolio.sector_exposure_summary
        )

        # Forensic Tables Split into Part A (5 columns) and Part B (5 columns) — STRICTLY SECTORIAL!
        for_part_a_html = ""
        for_part_b_html = ""
        for e in equities:
            fh = e.forensic_health
            qs = e.qualitative_strategy
            vm = e.valuation_methods
            is_bank = (e.sector_vertical == "FINANCIAL_BANK")
            if is_bank:
                sloan_cell = f"<span class='mono'><strong>N/A for Banks</strong></span><br>{_badge('Financial Balance Sheet — Governed by Basel III & Provisions', 'blue')}"
                fco_cell = f"<span class='mono'>Net Income: <strong>USD {fh['fco_current_b']:.1f}B</strong></span><br><span style='font-size:6.8pt;color:#475569;'>CFO/EBITDA N/A for Banks (Deposits are operating liabilities)</span>"
                nwc_cell = f"<strong>Basel III LCR &gt; 100%:</strong> {_esc(fh['nwc_contextual_verdict'])}"
                roic_cell = f"<span class='mono'><strong>ROE: {fh['roe_dupont_pct']:.1f}%</strong> vs <strong>Ke (CAPM): {vm['cost_of_equity_pct']:.2f}%</strong></span><br>Bank Spread (ROE - Ke): <strong>{fh['roe_dupont_pct'] - vm['cost_of_equity_pct']:+.1f} pp</strong> (ROIC/WACC N/A for Banks)"
                liq_cell = f"<span class='mono'>Basel Ratio / CET1: <strong>&gt; 15.0%</strong></span><br>Liquidity Reserves: <strong>USD {fh['cash_b']:.1f}B</strong> (Healthy LCR)"
                debt_cell = f"<span class='mono'>Basel Leverage: <strong>{fh['dupont_financial_leverage_x']:.1f}x Assets/Equity</strong></span><br><span style='font-size:6.8pt;color:#475569;'>Debt/EBITDA N/A for Banks (Deposit-funded)</span>"
            else:
                sloan_cell = f"<span class='mono'><strong>{fh['sloan_ratio_pct']:+.1f}%</strong></span><br>{_auto_badge(fh['sloan_verdict'])}<br><span style='font-size:6.5pt;color:#475569;'>Anti-SBC FCF: ${fh.get('fcf_anti_sbc_b', 0.0):.1f}B (SBC ${fh.get('sbc_b', 0.0):.1f}B)</span>"
                fco_cell = f"<span class='mono'>CFO: <strong>USD {fh['fco_current_b']:.1f}B</strong> | CFO/EBITDA: <strong>{fh['fco_to_ebitda']:.2f}x</strong></span><br>{_auto_badge(fh['fco_to_ebitda_verdict'])}<br><span style='font-size:6.5pt;color:#475569;'>{_esc(fh.get('g_star_classification', ''))}</span>"
                nwc_cell = f"{_esc(fh['nwc_contextual_verdict'])}"
                roic_cell = f"<span class='mono'>True ROIC (w/ Goodwill): <strong>{fh['roic_goodwill_pct']:.1f}%</strong> vs WACC: <strong>{fh['wacc_pct']:.2f}%</strong></span><br>Spread: <strong>{fh['roic_minus_wacc_spread_pp']:+.1f} pp</strong> | R&amp;D Asset: ${fh.get('research_asset_b', 0.0):.1f}B"
                liq_cell = f"<span class='mono'>Current Ratio: <strong>{fh['current_ratio']:.2f}x</strong></span><br>Cash: <strong>USD {fh['cash_b']:.1f}B</strong> (Post-OpEx Positive)"
                debt_cell = f"<span class='mono'>Interest Coverage: <strong>{fh['interest_coverage_x']:.1f}x</strong></span><br>Debt/EBITDA: {fh['debt_to_ebitda']:.2f}x | D/Assets: {fh['debt_to_assets_pct']:.1f}% | D/Eq: {fh['debt_to_equity_pct']:.0f}%"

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
                f"<td class='mono'><strong>ROE: {fh['roe_dupont_pct']:.1f}%</strong> = Margin {fh['dupont_net_margin_pct']:.1f}% × Turnover {fh['dupont_asset_turnover_x']:.2f}x × Lev. {fh['dupont_financial_leverage_x']:.2f}x<br><span style='font-size:6.8pt;color:#334155;'>{_esc(fh['dupont_verdict'])}</span></td>"
                f"<td>{liq_cell}</td>"
                f"<td>{debt_cell}</td>"
                f"<td><strong>Gross Margin / NIM:</strong> {qs['gross_margin_current_pct']:.1f}% ({qs['gross_margin_5y_delta_pp']:+.1f}pp in 5y)<br><strong>R&amp;D/Revenue:</strong> {qs['rd_to_sales_pct']:.1f}% | <strong>LTV/CAC:</strong> {qs['ltv_to_cac_ratio']:.1f}x<br><strong>Operational Sector KPI:</strong> {_esc(fh['sss_same_store_sales'])}</td>"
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
            cells_a = "".join(
                f"<td class='mono'>{(e.cagr_matrix_12_kpis.get(k) or e.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['3y']:+.1f}% | <strong>{(e.cagr_matrix_12_kpis.get(k) or e.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['5y']:+.1f}%</strong> | {(e.cagr_matrix_12_kpis.get(k) or e.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['10y']:+.1f}%</td>"
                for k in kpis_part_a
            )
            cells_b = "".join(
                f"<td class='mono'>{(e.cagr_matrix_12_kpis.get(k) or e.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['3y']:+.1f}% | <strong>{(e.cagr_matrix_12_kpis.get(k) or e.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['5y']:+.1f}%</strong> | {(e.cagr_matrix_12_kpis.get(k) or e.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['10y']:+.1f}%</td>"
                for k in kpis_part_b
            )
            cagr_a_rows += f"<tr><td class='mono'><strong>{_esc(e.ticker)}</strong></td>{cells_a}</tr>"
            cagr_b_rows += f"<tr><td class='mono'><strong>{_esc(e.ticker)}</strong></td>{cells_b}</tr>"

        # Multi-Method Forward Valuation (8 Methods split into Part A & Part B — STRICTLY SECTORIAL!)
        val_a_rows = ""
        val_b_rows = ""
        for e in equities:
            vm = e.valuation_methods
            fh = e.forensic_health
            is_bank = (e.sector_vertical == "FINANCIAL_BANK")

            if is_bank:
                cost_cap_cell = f"<span class='mono'><strong>Autonomous Ke: {vm['cost_of_equity_pct']:.2f}%</strong> (No Beta)<br>Rating {vm.get('synthetic_rating', 'A')} | CRP +{vm.get('crp_applied_pct', 0.0):.2f}%</span>"
                mult_sec_cell = (
                    f"<span class='mono'><strong>P/TBV: {vm['ptbv_current']:.2f}x</strong> vs <strong>ROE: {fh['roe_dupont_pct']:.1f}%</strong><br>"
                    f"<strong>P/B: {vm['pb_current']:.2f}x</strong> ({_esc(vm.get('pb_companion_status', 'Approved'))})<br>"
                    f"<span style='font-size:6.6pt;color:#475569;'>ExcessRet: ${vm.get('bank_excess_return_fair_px', 0.0):,.0f} | FCFE: ${vm.get('bank_fcfe_ddm_fair_px', 0.0):,.0f}</span></span>"
                )
                eva_cell = (
                    f"<span class='mono'><strong>Banking Economic Profit: USD {vm['eva_usd_b']:+.1f}B/yr</strong><br>"
                    f"(Spread ROE {fh['roe_dupont_pct']:.1f}% - Ke {vm['cost_of_equity_pct']:.2f}% = {fh['roe_dupont_pct'] - vm['cost_of_equity_pct']:+.1f}pp)</span>"
                )
                pegy_cell = (
                    f"<span class='mono'><strong>Financial PEGY (NTM P/E ÷ [g_EPS + DY]): {vm['pegy_financeiro']:.2f}x</strong><br>"
                    f"NTM EPS Growth: {vm['eps_growth_ntm_pct']:.1f}% + DY {vm['div_yield_pct']:.2f}% | Gold Fair Price (1.0x): <strong>${vm['pegy_gold_fair_price_usd']:,.2f}</strong><br>"
                    f"{_auto_badge(vm['primary_pegy_status'])} <span style='font-size:6.5pt;color:#475569;'>(EV/EBITDA Vetoed for Banks)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Formula: <strong>N/A for Banks</strong> (Governed by P/TBV vs ROE)<br>"
                    f"SOTP Value: <strong>${vm['sotp_fair_price_usd']:,.2f} ({vm['sotp_upside_pct']:+.1f}%)</strong></span>"
                )
            elif e.sector_vertical == "TECH_HIGH_GROWTH":
                cost_cap_cell = f"<span class='mono'>WACC: <strong>{vm['wacc_capm_pct']:.2f}%</strong> (No Beta)<br>Ke: {vm['cost_of_equity_pct']:.2f}% | {vm.get('synthetic_rating', 'A')} (kD {vm.get('kd_pre_tax_pct', 5.5):.2f}%)</span>"
                mult_sec_cell = (
                    f"<span class='mono'>EV/EBITDA: <strong>{vm['ev_ebitda_current']:.1f}x</strong> (Sector Median {vm.get('ev_ebitda_sector_median', vm['ev_ebitda_sector_avg']):.1f}x)<br>"
                    f"P/B: {vm['pb_current']:.2f}x | <span style='font-size:6.6pt;color:#475569;'>{_esc(vm.get('tam_sanity_status', '')[:32])}</span></span>"
                )
                eva_cell = f"<span class='mono'><strong>EVA: USD {vm['eva_usd_b']:+.1f}B / yr</strong> ({_esc(vm.get('eva_gaming_status', 'Clean'))})<br>({vm['eva_pct_of_ic']:+.1f}% on IC ${vm['invested_capital_b']:.1f}B)</span>"
                pegy_cell = (
                    f"<span class='mono'><strong>Enterprise PEGY (EV/EBIT Forward NTM): {vm['enterprise_pegy_ev_ebit']:.2f}x</strong><br>"
                    f"NTM Growth: {vm['eps_growth_ntm_pct']:.1f}% + DY {vm['div_yield_pct']:.2f}% + BB {vm['buyback_yield_pct']:.2f}% | Gold Px (1.2x): <strong>${vm['pegy_gold_fair_price_usd']:,.2f}</strong><br>"
                    f"{_auto_badge(vm['primary_pegy_status'])} <span style='font-size:6.5pt;color:#475569;'>(Exit on Narrative Break Only)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Rank: <strong>#{vm['magic_formula_rank']}</strong> (EY {vm['earnings_yield_ebit_ev_pct']:.2f}%)<br>"
                    f"SOTP (Act/Pass): <strong>${vm.get('sotp_activist_multiples_usd', vm['sotp_fair_price_usd']):,.0f}/${vm.get('sotp_passive_dcf_usd', vm['sotp_fair_price_usd']):,.0f}</strong></span>"
                )
            elif e.sector_vertical == "RETAIL":
                cost_cap_cell = f"<span class='mono'>WACC: <strong>{vm['wacc_capm_pct']:.2f}%</strong> (No Beta)<br>Ke: {vm['cost_of_equity_pct']:.2f}% | {vm.get('synthetic_rating', 'A')} (kD {vm.get('kd_pre_tax_pct', 5.5):.2f}%)</span>"
                mult_sec_cell = f"<span class='mono'>EV/EBITDA: <strong>{vm['ev_ebitda_current']:.1f}x</strong> (Sector Median {vm.get('ev_ebitda_sector_median', vm['ev_ebitda_sector_avg']):.1f}x)<br>P/B: {vm['pb_current']:.2f}x | Positive SSS Required</span>"
                eva_cell = f"<span class='mono'><strong>EVA: USD {vm['eva_usd_b']:+.1f}B / yr</strong> ({_esc(vm.get('eva_gaming_status', 'Clean'))})<br>({vm['eva_pct_of_ic']:+.1f}% on IC ${vm['invested_capital_b']:.1f}B)</span>"
                pegy_cell = (
                    f"<span class='mono'><strong>Enterprise PEGY (EV/EBIT NTM w/ SSS): {vm['enterprise_pegy_ev_ebit']:.2f}x</strong><br>"
                    f"NTM Growth: {vm['eps_growth_ntm_pct']:.1f}% + DY {vm['div_yield_pct']:.2f}% + BB {vm['buyback_yield_pct']:.2f}% | Gold Px: <strong>${vm['pegy_gold_fair_price_usd']:,.2f}</strong><br>"
                    f"{_auto_badge(vm['primary_pegy_status'])} <span style='font-size:6.5pt;color:#475569;'>(Sector: Retail — Lease Adj.)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Rank: <strong>#{vm['magic_formula_rank']}</strong> (EY {vm['earnings_yield_ebit_ev_pct']:.2f}%)<br>"
                    f"SOTP (Act/Pass): <strong>${vm.get('sotp_activist_multiples_usd', vm['sotp_fair_price_usd']):,.0f}/${vm.get('sotp_passive_dcf_usd', vm['sotp_fair_price_usd']):,.0f}</strong></span>"
                )
            else:
                # TECH_CASH_COW & FINANCIAL_TOLLBOOTH (AAPL, MSFT, MA)
                cost_cap_cell = f"<span class='mono'>WACC: <strong>{vm['wacc_capm_pct']:.2f}%</strong> (No Beta)<br>Ke: {vm['cost_of_equity_pct']:.2f}% | {vm.get('synthetic_rating', 'A')} (kD {vm.get('kd_pre_tax_pct', 5.5):.2f}%)</span>"
                mult_sec_cell = (
                    f"<span class='mono'>EV/EBITDA: <strong>{vm['ev_ebitda_current']:.1f}x</strong> (Sector Median {vm.get('ev_ebitda_sector_median', vm['ev_ebitda_sector_avg']):.1f}x)<br>"
                    f"P/B: {vm['pb_current']:.2f}x <span style='font-size:6.6pt;color:#475569;'>(Buybacks compress Book Value)</span></span>"
                )
                eva_cell = f"<span class='mono'><strong>EVA: USD {vm['eva_usd_b']:+.1f}B / yr</strong> ({_esc(vm.get('eva_gaming_status', 'Clean'))})<br>({vm['eva_pct_of_ic']:+.1f}% on IC ${vm['invested_capital_b']:.1f}B)</span>"
                pegy_cell = (
                    f"<span class='mono'><strong>Enterprise PEGY (EV/FCF Forward NTM): {vm['enterprise_pegy_ev_fcf']:.2f}x</strong><br>"
                    f"NTM Growth: {vm['eps_growth_ntm_pct']:.1f}% + DY {vm['div_yield_pct']:.2f}% + BB {vm['buyback_yield_pct']:.2f}% | Gold Px (1.2x): <strong>${vm['pegy_gold_fair_price_usd']:,.2f}</strong><br>"
                    f"{_auto_badge(vm['primary_pegy_status'])} <span style='font-size:6.5pt;color:#475569;'>(Sector: Cash Cow / Tollbooth)</span></span>"
                )
                magic_sotp_cell = (
                    f"<span class='mono'>Magic Rank: <strong>#{vm['magic_formula_rank']}</strong> (EY {vm['earnings_yield_ebit_ev_pct']:.2f}%)<br>"
                    f"SOTP (Act/Pass): <strong>${vm.get('sotp_activist_multiples_usd', vm['sotp_fair_price_usd']):,.0f}/${vm.get('sotp_passive_dcf_usd', vm['sotp_fair_price_usd']):,.0f}</strong></span>"
                )

            val_a_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br>${e.current_price:,.2f}<br><span style='font-size:6.5pt;color:#475569;'>{_esc(e.sector_vertical)}</span></td>"
                f"<td>{cost_cap_cell}</td>"
                f"<td class='mono'>Conservative: ${vm['dcf_conservador_usd']:,.2f}<br>Base Forward: ${vm['dcf_base_usd']:,.2f}<br>Optimistic: ${vm['dcf_otimista_usd']:,.2f}</td>"
                f"<td class='mono'><strong>${vm['dcf_fair_mos10_usd']:,.2f}</strong><br>Upside: <strong>{vm['dcf_upside_pct']:+.1f}%</strong></td>"
                f"<td class='mono'><strong>g_impl: {vm['reverse_dcf_g_impl_pct']:.1f}%</strong> vs <strong>g_fund (NTM/5y): {vm['g_fund_projected_pct']:.1f}%</strong><br>Spread: {vm['reverse_dcf_spread_pp']:+.1f} pp | {_auto_badge(vm['reverse_dcf_verdict'])}</td>"
                f"<td class='mono'>Owner Earnings Yield: <strong>{vm['owner_earnings_yield_pct']:.2f}%</strong> (FCF Yield {vm['fcf_yield_pct']:.2f}%)<br>vs US 10Y ({vm['risk_free_us10y_pct']:.2f}%): {_esc(vm['oe_verdict'])}</td>"
                f"</tr>"
            )
            val_b_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#64748b;'>{_esc(getattr(e, 'company_name', getattr(e, 'name', e.ticker)))}</span></td>"
                f"<td class='mono'>P/E Spot: {vm['pe_current']:.1f}x | <strong>NTM P/E: {vm['pe_ntm']:.1f}x</strong><br>Sector Median: {vm.get('pe_sector_median', vm['pe_sector_avg']):.1f}x | 5y Avg: {vm['pe_5y_avg']:.1f}x | DCF Impl: {vm['pe_implied_dcf']:.1f}x</td>"
                f"<td>{mult_sec_cell}</td>"
                f"<td>{eva_cell}</td>"
                f"<td>{pegy_cell}</td>"
                f"<td>{magic_sotp_cell}</td>"
                f"</tr>"
            )

        v2_guard_rows_html = ""
        for e in equities:
            vm = e.valuation_methods
            qs = e.qualitative_strategy
            sens_m = vm.get("dcf_sensitivity_matrix") or []
            sens_vals = [float(v) for row_s in sens_m for v in (row_s.get("values") or {}).values()]
            sens_range = (
                f"${min(sens_vals):,.2f} – ${max(sens_vals):,.2f}"
                if sens_vals
                else f"${vm['dcf_conservador_usd']:,.2f} – ${vm['dcf_otimista_usd']:,.2f}"
            )
            cyc_lbl = " | Mid-Cycle 5–10y" if vm.get("dcf_mid_cycle_normalized") else ""
            v2_guard_rows_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.5pt;color:#475569;'>{_esc(vm.get('hurdle_mode_used', 'HYBRID_FLOOR_USD'))}</span></td>"
                f"<td class='mono'>g_stable: <strong>{vm.get('dcf_g_stable_pct', 3.0):.2f}%</strong> &le; rf {vm['risk_free_us10y_pct']:.2f}%<br>Term Reinv: <strong>{vm.get('dcf_terminal_reinvest_pct', 18.0):.1f}%</strong>{_esc(cyc_lbl)}</td>"
                f"<td class='mono'>APV Firm: <strong>${vm.get('apv_firm_value_b', 0.0):,.1f}B</strong><br>Cash Disc: {vm.get('dcf_cash_disc_pct', 0.0):.0f}% | ESOP BS: ${vm.get('dcf_esop_bs_b', 0.0):.2f}B</td>"
                f"<td class='mono'><strong>{sens_range}</strong><br>Dyn MoS ({vm.get('dynamic_mos_pct', 10.0):.0f}%): ${vm.get('dcf_fair_dynamic_mos_usd', vm['dcf_fair_mos10_usd']):,.2f}</td>"
                f"<td style='font-size:6.8pt;'><strong>Buybacks:</strong> {_esc(str(qs.get('buyback_value_flag', 'N/A'))[:46])}<br><strong>3P / Narrative:</strong> {_esc(str(qs.get('narrative_status', 'N/A'))[:48])}</td>"
                f"</tr>"
            )

        sotp_rows_html = ""
        for e in equities:
            for seg in e.valuation_methods["sotp_segments"]:
                sotp_rows_html += (
                    f"<tr>"
                    f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#64748b;'>{_esc(getattr(e, 'company_name', getattr(e, 'name', e.ticker)))}</span></td>"
                    f"<td>{_esc(seg['segment'])}</td>"
                    f"<td class='mono'>{seg['rev_share_pct']:.1f}%</td>"
                    f"<td>{_esc(seg['peer_benchmark'])}</td>"
                    f"<td class='mono'>${seg['segment_val_per_share']:,.2f}</td>"
                    f"<td class='mono'><strong>${e.valuation_methods['sotp_fair_price_usd']:,.2f}</strong> (vs Spot ${e.current_price:,.2f})</td>"
                    f"</tr>"
                )

        banks_rows_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(b.get('Ticker', ''))}</strong></td>"
            f"<td>{_esc(b.get('Bank', b.get('Banco', '')))}</td>"
            f"<td>{_auto_badge(b.get('Group', b.get('Grupo', '')))}</td>"
            f"<td class='mono'><strong>{b.get('ROE_pct', 0.0):.1f}%</strong></td>"
            f"<td class='mono'><strong>{b.get('PTBV', 0.0):.2f}x</strong></td>"
            f"<td class='mono'>{b.get('PB', 0.0):.2f}x {'(VETO < 1.0x)' if b.get('PB', 0.0) < 1.0 else '(Approved >= 1.0x)'}</td>"
            f"<td class='mono'><strong>{b.get('PEGY_Fin', 0.0):.2f}x</strong></td>"
            f"</tr>"
            for b in GLOBAL_BANKS_SCATTER_DATA
        )

        sec2_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 2: PORTFOLIO ANALYTICS, LOOK-THROUGH DECOMPOSITION, FORENSIC HEALTH &amp; FORWARD VALUATION</div>
            <div class="insight-box">
                <strong>Dynamic Weight Validation:</strong> {_esc(portfolio.weight_validation_message)} |
                <strong>Consolidated P&amp;L:</strong> <span class="mono">{portfolio.total_portfolio_pnl_pct:+.2f}% (USD {portfolio.total_portfolio_pnl_usd:+,.0f})</span> |
                <strong>LTV Turbo Eligible Collateral:</strong> Equities/ETFs {portfolio.ltv_eligible_stocks_weight_pct:.2f}% + BTC {portfolio.ltv_eligible_btc_weight_pct:.2f}%.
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
                                <th>Ticker</th><th>Portfolio Company</th><th>Direct Weight</th><th>ETF Overlap (SPY/QQQ/QLD/ITA)</th>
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

            <div class="sub-banner">2.5C. V2 Intrinsic Guardrails, APV vs. WACC, ROIC × g Sensitivity &amp; Capital Governance</div>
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
            om = c.onchain_metrics
            mm = c.mining_metrics
            cf = c.capital_flows
            tv = c.tokenomics_valuation
            ss = c.supply_structure
            ds = c.derivatives_sentiment
            cr_part_a_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(sym)}</strong><br>${c.spot_price_usd:,.2f}<br><span style='font-size:6.8pt;'>MCap ${c.market_cap_b:.1f}B | FDV ${c.fdv_b:.1f}B</span></td>"
                f"<td class='mono'><strong>MVRV Z: {om['mvrv_z_score']:.2f}</strong> ({_esc(om['mvrv_z_status'])})<br><strong>NUPL: {om['nupl']:.2f}</strong> ({_esc(om['nupl_status'])})</td>"
                f"<td class='mono'><strong>aSOPR: {om['asopr']:.3f}</strong><br>{_esc(om['asopr_status'])}</td>"
                f"<td class='mono'>200W SMA: ${om['sma_200w_usd']:,.0f} ({om['price_to_200w_sma_x']:.2f}x)<br>Pi 111d: ${om['pi_cycle_111d_sma_usd']:,.0f} | 2x350d: ${om['pi_cycle_350d_x2_sma_usd']:,.0f}<br>{_auto_badge(om['pi_cycle_status'])}</td>"
                f"<td><strong>Hash Ribbon:</strong> {_esc(mm['hash_ribbon_status'])}<br><strong>MMC:</strong> {_esc(mm['mmc_status'])}</td>"
                f"<td><strong>Inflow/CDD:</strong> {_esc(om['inflow_cdd_status'])}<br><strong>Stablecoins:</strong> {_esc(cf['stablecoins_netflow_status'])}<br><strong>HODL Waves:</strong> {_esc(cf['hodl_waves_verdict'])}</td>"
                f"</tr>"
            )
            cr_part_b_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(sym)}</strong></td>"
                f"<td class='mono'>NVT Nominal: <strong>{tv.get('nvt_nominal', 0.0):.1f}x</strong> {_auto_badge(tv.get('nvt_nominal_status', ''))}<br><span style='font-size:6.7pt;color:#475569;'><strong>NVT Ref:</strong> &lt; 30x (Undervalued / Buy) | 30x to 75x (Fair) | &gt; 75x (Overvalued / Bubble)</span><br>NVT Golden Cross: <strong>{tv['nvt_golden_cross']:+.2f}</strong> (Ref: &lt; -1.6 / &gt; +2.0) | NVM: <strong>{tv['nvm_ratio']:.2f}</strong><br>P/F: <strong>{tv['pf_ratio']:.1f}x</strong> | TVL: ${tv['tvl_b']:.2f}B | Vol 24h: ${tv['tx_vol_24h_b']:.2f}B</td>"
                f"<td class='mono'><strong>Real Earnings: USD {tv['protocol_real_earnings_m']:+.1f}M / year</strong><br>(Fees ${tv['protocol_fees_annual_m']:.1f}M - Issuance ${tv['token_issuance_annual_m']:.1f}M)<br><strong>Real Yield: {tv['real_yield_pct']:+.2f}%</strong> (APR {tv['apr_staking_pct']:.1f}% - Infl {tv['token_inflation_pct']:.1f}%)</td>"
                f"<td class='mono'>Circulating: <strong>{c.circulating_pct:.1f}%</strong><br>Unlock 30d: <strong>{ss['unlock_pct_of_circ']:.2f}% Circ</strong> ({ss['monthly_unlock_tokens_m']:.2f}M tokens)<br><strong>Theoretical Post-Unlock Px: ${ss['theoretical_post_unlock_price_usd']:,.2f}</strong></td>"
                f"<td class='mono'>SSR: {ss['ssr_stablecoin_supply_ratio']:.1f} | BTC.D: {ss['btc_dominance_pct']:.1f}%<br>OI/MCap: <strong>{ds['oi_to_mcap_pct']:.2f}%</strong> (OI ${ds['open_interest_b']:.2f}B)<br>Funding 8h: <strong>{ds['funding_rate_8h_pct']:+.4f}%</strong> | F&amp;G: {ds['fear_and_greed_index']}/100</td>"
                f"<td>{_esc(ds['liquidation_heatmap_summary'])}</td>"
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
            f"<tr>"
            f"<td><strong>{_esc(n.narrative_name)}</strong></td>"
            f"<td>{_auto_badge(n.cycle_momentum)}</td>"
            f"<td>{_esc(n.dune_defillama_evidence)}</td>"
            f"<td>{_esc(n.core_technology_shift)}</td>"
            f"<td class='mono'><strong>{_esc(n.portfolio_crypto_impact)}</strong></td>"
            f"<td>{_esc(n.risk_and_invalidator)}</td>"
            f"</tr>"
            for n in narratives
        )

        sec3_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 3: CRYPTO ANALYTICAL INTELLIGENCE (ON-CHAIN, MINING &amp; TOKENOMICS) &amp; DEFI STATE OF THE UNION</div>

            

            <div class="sub-banner">3.1A. Crypto Analytical Matrix — Part A: On-Chain Cycles (MVRV Z, NUPL, aSOPR, Pi Cycle/200W SMA), Mining &amp; Flows</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:12%;">Asset &amp; Price</th>
                        <th style="width:18%;">MVRV Z-Score &amp; NUPL</th>
                        <th style="width:16%;">aSOPR (1.0 Baseline)</th>
                        <th style="width:18%;">Pi Cycle Top &amp; 200W SMA</th>
                        <th style="width:16%;">Mining (Hash Ribbon &amp; MMC)</th>
                        <th style="width:20%;">Exchange Inflow, CDD, Stablecoins &amp; HODL</th>
                    </tr>
                </thead>
                <tbody>{cr_part_a_rows}</tbody>
            </table>

            <div class="sub-banner">3.1B. Crypto Analytical Matrix — Part B: Tokenomics (NVM, NVT GC, P/F, TVL), Protocol Real Earnings, Unlocks &amp; Derivatives</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:9%;">Asset</th>
                        <th style="width:28%;">Nominal NVT (w/ Benchmarks), NVT Golden Cross, NVM, P/F &amp; TVL</th>
                        <th style="width:23%;">Protocol Real Earnings &amp; Real Yield</th>
                        <th style="width:18%;">Supply, Unlocks &amp; Post-Dilution Price</th>
                        <th style="width:16%;">SSR, BTC.D, OI/MCap &amp; Funding</th>
                        <th style="width:14%;">Liquidation Heatmap</th>
                    </tr>
                </thead>
                <tbody>{cr_part_b_rows}</tbody>
            </table>
        </div>

        <div class="page-section">
            <div class="sub-banner">3.2. Where Are We in the Crypto Cycle? (Rotation Compass BTC &rarr; ETH &rarr; DeFi / Altcoins &amp; On-Chain Liquidity)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:20%;">Cycle / Liquidity Indicator</th>
                        <th style="width:16%;">Current Reading</th>
                        <th style="width:22%;">Historical Reference Bands</th>
                        <th style="width:18%;">Cycle Phase Signal</th>
                        <th style="width:24%;">Tactical Implication for Portfolio</th>
                    </tr>
                </thead>
                <tbody>{cycle_html}</tbody>
            </table>

            <div class="sub-banner">3.3. Narrative Shift Radar &amp; New DeFi Technologies (Fundamental On-Chain Research Synthesis)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:18%;">DeFi Narrative / Technology</th>
                        <th style="width:12%;">Momentum</th>
                        <th style="width:22%;">Empirical Evidence &amp; On-Chain Telemetry</th>
                        <th style="width:20%;">Architectural &amp; Tech Shift</th>
                        <th style="width:15%;">Portfolio Impact</th>
                        <th style="width:13%;">Risk / Invalidator</th>
                    </tr>
                </thead>
                <tbody>{narr_html}</tbody>
            </table>
        </div>
        """

        # ======================================================================
        # SECTION 4: CORPORATE FORENSIC DOSSIER (SEC 10-K/10-Q, PORTER 5-FORCES, EARNINGS CALLS & M&A)
        # ======================================================================
        doc_eq_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(d.ticker)}</strong><br><span style='font-size:6.6pt;'>{_esc(d.filing_form_annual)}</span></td>"
            f"<td><strong>{_esc(d.auditor_firm)}</strong><br>{_auto_badge(d.auditor_opinion)}<br>{_esc(d.sox_404b_controls)}</td>"
            f"<td><strong>Growth:</strong> {_esc(d.mda_growth_decomposition)}<br><strong>Margins:</strong> {_esc(d.mda_segment_profitability)}<br><strong>Backlog:</strong> {_esc(d.mda_backlog_rpo)}<br><strong>CAPEX:</strong> {_esc(d.mda_capex_plan)}</td>"
            f"<td>{_esc(d.item_1a_specific_risks)}</td>"
            f"<td><strong>Litigation:</strong> {_esc(d.footnote_contingencies_litigation)}<br><strong>SBC:</strong> {_esc(d.footnote_sbc_impact)}<br><strong>ASC 606:</strong> {_esc(d.footnote_revenue_recognition)}<br><strong>Debt:</strong> {_esc(d.footnote_debt_maturity_schedule)}"
            + (f"<br><strong>M&amp;A:</strong> {_esc(d.ma_and_strategic_deals)}" if getattr(d, "ma_and_strategic_deals", "") else "")
            + "</td>"
            f"<td class='mono'><strong>Target: ${d.analyst_target_mean_usd:,.2f}</strong><br>{_esc(d.analyst_recommendations_dist)}<br>{_esc(d.analyst_eps_revisions_30d_90d)}</td>"
            f"</tr>"
            for d in eq_filings
        )

        eq_qual_ov = (ai_b.get("equity_qualitative_overrides") or {}) if ai_b else {}
        qual_rows_html = ""
        for e in equities:
            ov = eq_qual_ov.get(e.ticker.upper(), {}) if isinstance(eq_qual_ov, dict) else {}
            qs = e.qualitative_strategy
            qual_rows_html += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(e.ticker)}</strong><br><span style='font-size:6.8pt;color:#64748b;'>{_esc(getattr(e, 'company_name', getattr(e, 'name', e.ticker)))}</span></td>"
                f"<td>{_esc(ov.get('sector_particularity_lens') or qs['sector_particularity_lens'])}<br><strong>ROIC Pillar:</strong> {_esc(ov.get('roic_central_pillar') or qs['roic_central_pillar'])} ({qs['roic_op_margin_pct']:.1f}% × {qs['roic_cap_turnover_x']:.2f}x)</td>"
                f"<td>{_esc(ov.get('moat_classification') or qs['moat_classification'])}</td>"
                f"<td>{_esc(ov.get('porter_5_forces') or qs['porter_5_forces'])}</td>"
                f"<td>{_esc(ov.get('common_size_peer_comparison') or qs['common_size_peer_comparison'])}</td>"
                f"<td><strong>Skin in the Game:</strong> {_esc(ov.get('ceo_skin_in_the_game') or qs['ceo_skin_in_the_game'])}<br><strong>Allocation:</strong> {_esc(ov.get('capital_allocation_history') or qs['capital_allocation_history'])}<br><strong>Governance:</strong> {_esc(ov.get('tag_along_governance') or qs['tag_along_governance'])}</td>"
                f"</tr>"
            )

        sig_ma_ov = (ai_b.get("corporate_signal_ma") or {}) if ai_b else {}
        signal_ma_rows = ""
        for e in equities:
            sm = (sig_ma_ov.get(e.ticker.upper()) if isinstance(sig_ma_ov, dict) else None) or intel.get_corporate_signal_and_ma_dossier(e.ticker, e.company_name)
            signal_ma_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(sm.ticker)}</strong><br><span style='font-size:6.6pt;'>{_esc(sm.company_name)}</span></td>"
                f"<td><strong>Guidance Delta:</strong> {_esc(sm.guidance_delta_summary)}<br><strong>Operational Moat Shifts:</strong> {_esc(sm.operational_moat_shifts)}</td>"
                f"<td>{_esc(sm.ceo_cfo_internal_commentary)}</td>"
                f"<td>{_esc(sm.qa_analyst_clashes)}</td>"
                f"<td><strong>M&amp;A / Strategic Deals:</strong> {_esc(sm.ma_and_strategic_deals)}<br><strong>Payment Structure &amp; Dilution:</strong> {_esc(sm.payment_structure_and_dilution)}</td>"
                f"<td><strong>Goodwill:</strong> {_esc(sm.goodwill_and_impairment_risk)}<br><strong>Antitrust:</strong> {_esc(sm.antitrust_and_regulatory_status)}</td>"
                f"</tr>"
            )

        eq_micro = [m for m in micro_events if not m.asset_ticker.endswith("-USD")]
        eq_micro_html = "".join(
            f"<tr>"
            f"<td class='mono'>{_esc(m.date)}</td>"
            f"<td class='mono'><strong>{_esc(m.asset_ticker)}</strong></td>"
            f"<td>{_esc(m.source_type)} ({_esc(m.event_category)})</td>"
            f"<td><strong>{_esc(m.headline)}</strong></td>"
            f"<td>{_esc(m.fundamental_impact_analysis)}</td>"
            f"<td>{_auto_badge(m.classification)}</td>"
            f"</tr>"
            for m in eq_micro
        )

        sec4_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 4: IN-DEPTH CORPORATE FORENSIC DOSSIER (SEC 10-K/10-Q/20-F, PORTER'S 5 FORCES, CALLS Q&amp;A &amp; M&amp;A)</div>
            <div class="sub-banner">4.1. SEC EDGAR Document Extraction (SOX 404b Audit, MD&amp;A Item 7 Dissection, Item 1A Risks, Forensic Footnotes &amp; Analyst Consensus)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:7%;">Ticker</th>
                        <th style="width:14%;">Audit &amp; SOX 404(b)</th>
                        <th style="width:24%;">MD&amp;A Dissection (Growth, Segments, Backlog &amp; CAPEX)</th>
                        <th style="width:18%;">Specific Risk Factors (Item 1A)</th>
                        <th style="width:24%;">Forensic Footnotes (Litigation, SBC, ASC 606 &amp; Debt)</th>
                        <th style="width:13%;">Analyst Consensus</th>
                    </tr>
                </thead>
                <tbody>{doc_eq_html}</tbody>
            </table>
        </div>

        <div class="page-section">
            <div class="sub-banner">4.2. Competitive Moat: Sector Lens, ROIC Tree, Moat Durability, Porter's 5 Forces, Common Size vs. Peers &amp; Governance</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:7%;">Ticker</th>
                        <th style="width:18%;">Sector Lens &amp; ROIC Tree</th>
                        <th style="width:18%;">Moats (4 Advantage Pillars)</th>
                        <th style="width:20%;">Porter's 5 Forces &amp; Bargaining Power</th>
                        <th style="width:17%;">Common Size Statements vs. Peers</th>
                        <th style="width:20%;">Skin in the Game, Capital Allocation &amp; Governance</th>
                    </tr>
                </thead>
                <tbody>{qual_rows_html}</tbody>
            </table>

            <div class="sub-banner">4.3. Signal vs. Noise Forensic Filter (Earnings Calls, CEO/CFO Internal Remarks, Analyst Q&amp;A Clashes) &amp; M&amp;A / Goodwill Dossier</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:7%;">Asset</th>
                        <th style="width:19%;">Guidance Delta &amp; Moat Shifts</th>
                        <th style="width:20%;">Critical Internal Statements (CEO / CFO)</th>
                        <th style="width:19%;">Analyst Q&amp;A Clashes</th>
                        <th style="width:19%;">M&amp;As, Alliances &amp; Dilution Structure</th>
                        <th style="width:16%;">Goodwill &amp; Antitrust Status</th>
                    </tr>
                </thead>
                <tbody>{signal_ma_rows}</tbody>
            </table>

            <div class="sub-banner">4.4. Corporate Filings &amp; Material Events Monitoring (SEC Form 8-K, Form 4 Insider Trading &amp; Press Releases)</div>
            <table class="inst-table">
                <thead>
                    <tr><th>Date</th><th>Ticker</th><th>Source &amp; Category</th><th>Material Event Reported</th><th>Direct Fundamental Impact</th><th>Classification</th></tr>
                </thead>
                <tbody>{eq_micro_html}</tbody>
            </table>
        </div>
        """

        # ======================================================================
        # SECTION 5: CRYPTO PROTOCOL TECHNICAL DOSSIER (WHITEPAPERS, GITHUB REPOS,
        #          SINAIS DE CORE DEVS, UPGRADES & CRONOGRAMA FORENSE DE UNLOCKS)
        # ======================================================================
        doc_cr_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(c.symbol)}</strong><br><span style='font-size:6.6pt;'>{_esc(c.name)}</span></td>"
            f"<td><strong>{_esc(c.wp_title_author)}</strong><br>{_esc(c.wp_value_proposition)}</td>"
            f"<td><strong>Consensus:</strong> {_esc(c.wp_consensus_architecture)}<br><strong>Value Capture:</strong> {_esc(c.wp_value_accrual_mechanism)}</td>"
            f"<td class='mono'>Repos: {_esc(c.github_core_repos)}<br><strong>{c.github_commits_4w} commits (4w) | {c.github_active_devs_monthly} Monthly Devs</strong></td>"
            f"<td>{_esc(c.deepdao_status)}<br><strong>Proposals:</strong> {_esc(c.recent_governance_proposals)}<br><strong>Skin in the Game ({c.skin_in_the_game_locked_pct:.1f}%):</strong> {_esc(c.skin_in_the_game_details)}</td>"
            f"<td>{_auto_badge(f'Token Sniffer: {c.token_sniffer_score}/100')}<br><strong>Audits:</strong> {_esc(c.audit_firms)}<br><strong>Exploits:</strong> {_esc(c.exploit_history)}</td>"
            f"</tr>"
            for c in cr_filings
        )

        cr_dev_ov = (ai_b.get("crypto_dev_dossiers") or {}) if ai_b else {}
        dev_internal_rows = ""
        for sym, cp in cryptos.items():
            su = sym.upper()
            norm_su = su if "-" in su else f"{su}-USD"
            dv = (
                (cr_dev_ov.get(su) or cr_dev_ov.get(norm_su))
                if isinstance(cr_dev_ov, dict)
                else None
            ) or intel.get_crypto_internal_dev_dossier(sym, cp.name)
            ss = cp.supply_structure
            tv = cp.tokenomics_valuation
            dev_internal_rows += (
                f"<tr>"
                f"<td class='mono'><strong>{_esc(sym)}</strong><br>${cp.spot_price_usd:,.2f}<br>Circ: {cp.circulating_pct:.1f}%</td>"
                f"<td>{_esc(dv.founder_core_dev_signals)}</td>"
                f"<td><strong>Upgrades:</strong> {_esc(dv.upcoming_protocol_upgrades)}<br><strong>Fee Switch / Mechanics:</strong> {_esc(dv.architecture_and_fee_switch_changes)}</td>"
                f"<td><strong>30/60/90d Schedule:</strong> {_esc(dv.unlock_schedule_30_60_90d)}<br><strong>Monthly Unlock:</strong> {ss['unlock_pct_of_circ']:.2f}% Circ &rarr; <strong>Post-Dilution Px: ${ss['theoretical_post_unlock_price_usd']:,.2f}</strong></td>"
                f"<td><strong>Concentration:</strong> {_esc(dv.whale_and_vc_concentration)}<br><strong>DAO Impact:</strong> {_esc(dv.active_dao_proposals_impact)}<br><strong>Real Earnings:</strong> USD {tv['protocol_real_earnings_m']:+.1f}M/yr</td>"
                f"</tr>"
            )

        cr_micro = [m for m in micro_events if m.asset_ticker.endswith("-USD")]
        cr_micro_html = "".join(
            f"<tr>"
            f"<td class='mono'>{_esc(m.date)}</td>"
            f"<td class='mono'><strong>{_esc(m.asset_ticker)}</strong></td>"
            f"<td>{_esc(m.source_type)} ({_esc(m.event_category)})</td>"
            f"<td><strong>{_esc(m.headline)}</strong></td>"
            f"<td>{_esc(m.fundamental_impact_analysis)}</td>"
            f"<td>{_auto_badge(m.classification)}</td>"
            f"</tr>"
            for m in cr_micro
        )

        sec5_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 5: CRYPTO PROTOCOL TECHNICAL DOSSIER (WHITEPAPERS, GITHUB, CORE DEV SIGNALS &amp; 30/60/90D UNLOCKS)</div>
            <div class="sub-banner">5.1. Cryptoasset Technical Document Extraction (White Papers, Consensus Architecture, Value Accrual, GitHub API, DeepDAO &amp; Audits)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:9%;">Protocol</th>
                        <th style="width:19%;">White Paper Technical Summary</th>
                        <th style="width:20%;">Consensus &amp; Value Capture</th>
                        <th style="width:14%;">GitHub Activity (4w)</th>
                        <th style="width:20%;">DeepDAO Governance &amp; Skin in the Game</th>
                        <th style="width:18%;">Token Sniffer &amp; Audits</th>
                    </tr>
                </thead>
                <tbody>{doc_cr_html}</tbody>
            </table>

            <div class="sub-banner">5.2. Core Devs/Founders Internal Signals, Network Upgrades (EIPs/PIPs) &amp; Forensic Unlock Schedule (30/60/90d)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:9%;">Asset</th>
                        <th style="width:21%;">Core Devs &amp; Founders Signals</th>
                        <th style="width:24%;">Network Upgrades &amp; Fee Switch Shifts</th>
                        <th style="width:23%;">Unlock Schedule (30/60/90d) &amp; Post-Dilution Price</th>
                        <th style="width:23%;">Institutional Concentration &amp; DAO Proposals</th>
                    </tr>
                </thead>
                <tbody>{dev_internal_rows}</tbody>
            </table>

            <div class="sub-banner">5.3. Recent Protocol Milestones &amp; On-Chain Governance Events</div>
            <table class="inst-table">
                <thead>
                    <tr><th>Date</th><th>Protocol</th><th>Source</th><th>Milestone / Proposal Passed</th><th>Economic &amp; Technical Impact</th><th>Classification</th></tr>
                </thead>
                <tbody>{cr_micro_html}</tbody>
            </table>
        </div>
        """

        # ======================================================================
        # SECTION 6: RISK GOVERNANCE, CONVEX LTV LEVERAGE & ADVISORY TIMING
        # ======================================================================
        aave_stress_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(s.get('Aave V3 Stress Scenario', s.get('Cenário Stress-Test Aave V3', '')))}</strong></td>"
            f"<td class='mono'>{_esc(s.get('Borrow Rate USDC (% p.a.)', s.get('Borrow Rate USDC (% a.a.)', '')))}</td>"
            f"<td class='mono'>{_esc(s.get('Simulated BTC Collateral Shock', s.get('Choque Simulado no Colateral BTC', '')))}</td>"
            f"<td class='mono'>${s.get('Annual Interest Cost ($)', s.get('Custo Anual de Juros (USD)', 0.0)):,.0f}</td>"
            f"<td class='mono'><strong>{_esc(s.get('Resulting 1Y BTC LTV (Without Amortization)', s.get('LTV BTC Resultante (Após 1 Ano s/ Amortizar)', '')))}</strong></td>"
            f"<td class='mono'>{_esc(s.get('Health Factor Aave V3 (Liq = 1.00)', ''))}</td>"
            f"<td>{_auto_badge(s.get('Risk Assessment', s.get('Diagnóstico de Risco', '')))}</td>"
            f"</tr>"
            for s in risk_timing.aave_v3_stress_test_table
        )

        rules_doc_html = "".join(
            f"<tr>"
            f"<td><strong>{_esc(r.get('Asset Class / Vertical', r.get('Classe / Vertical', '')))}</strong></td>"
            f"<td>{_esc(r.get('Primary Metric', r.get('Métrica Primária', '')))}</td>"
            f"<td>{_esc(r.get('Advisory Buy Reference', r.get('Advisory Accumulation Reference', r.get('Referência de Compra (Consultiva)', ''))))}</td>"
            f"<td>{_esc(r.get('Advisory 50% Trim Reference', r.get('Advisory Trimming Reference', r.get('Referência de Poda 50% (Consultiva)', r.get('Referência de Poda 50%/100% (Consultiva)', '')))))}</td>"
            f"<td>{_esc(r.get('Strategic Note', r.get('Nota Estratégica', '')))}</td>"
            f"</tr>"
            for r in risk_timing.framework_rules_documentation
        )

        timing_assets_html = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(r.asset_ticker)}</strong><br><span style='font-size:6.6pt;'>{_esc(r.asset_name)}</span></td>"
            f"<td>{_esc(r.framework_category)}<br><span class='mono' style='font-size:6.8pt;'>Target {r.target_weight_pct:.2f}% vs Current {r.current_weight_pct:.2f}% ({r.weight_drift_pp:+.2f}pp)</span></td>"
            f"<td class='mono'>{_esc(r.primary_indicator_current)}</td>"
            f"<td><strong>Buy:</strong> {_esc(r.framework_buy_reference)}<br><strong>Prune:</strong> {_esc(r.framework_prune_reference)}</td>"
            f"<td>{_auto_badge(r.consultative_status_vs_reference)}</td>"
            f"<td class='mono'><strong>-{r.tax_drag_hurdle_rate_pct:.2f}%</strong> (Gain +{r.estimated_unrealized_gain_pct:.0f}% | Tax {r.capital_gains_tax_rate_pct:.0f}%)<br>{_badge('Shannon Inflow Qualified', 'green') if r.shannon_inflow_eligible else _badge('Hold', 'amber')}</td>"
            f"</tr>"
            for r in timing_rows_view
        )

        sec6_risk_html = f"""
        <div class="page-section">
            <div class="section-banner">SECTION 6: RISK MONITOR, CONVEX LTV LEVERAGE, ADTV LIQUIDITY &amp; PORTFOLIO CONSULTATIVE TIMING</div>

            <div class="kpi-row">
                <div class="kpi-box">
                    <div class="lbl">Sharpe, Sortino &amp; Jensen α (252d Risk β)</div>
                    <div class="val">Sharpe {pr['sharpe_ratio']:.2f} | α {pr.get('jensens_alpha_pct', 0.0):+.1f}%</div>
                    <div class="sub">Sortino {pr['sortino_ratio']:.2f} | 252d Beta {pr.get('portfolio_beta_252d', 1.0):.2f}x (Risk/LTV Only)</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Calmar &amp; Diversification (10–25 Band)</div>
                    <div class="val">{pr['calmar_ratio']:.2f} ({_esc(pr['calmar_classification'])})</div>
                    <div class="sub">{_esc(pr.get('diversification_status', '10–25 Target Band'))}</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">VIX &amp; ADTV Execution Liquidity</div>
                    <div class="val">VIX {vx['vix_current']:.2f} ({_esc(vx['vix_classification'].split('(')[0])})</div>
                    <div class="sub">100% of {len(portfolio.positions)} positions &lt; 1.0% of Daily ADTV</div>
                </div>
                <div class="kpi-box">
                    <div class="lbl">Global LTV — Convex Leverage</div>
                    <div class="val">{ltv['ltv_global_current_pct']:.1f}% (Debt USD {ltv['total_debt_usd']:,.0f})</div>
                    <div class="sub">IBKR Box: {ltv['ibkr_box_spread_rate_pct']:.2f}% | Aave V3: {ltv['aave_v3_wbtc_usdc_borrow_rate_pct']:.2f}%</div>
                </div>
            </div>

            <div class="grid-2">
                <div>
                    <div class="sub-banner">6.1A. Anti-Cyclical Convex Leverage Panel Parameters (Global LTV)</div>
                    <table class="inst-table">
                        <thead><tr><th>LTV Parameter</th><th>Current Value / Status</th><th>Framework Strategic Directive</th></tr></thead>
                        <tbody>
                            <tr><td><strong>Structural Base LTV</strong></td><td class="mono">{ltv['ltv_global_current_pct']:.2f}%</td><td>{_esc(ltv['ltv_structural_base_ref'])}</td></tr>
                            <tr><td><strong>Turbo Trigger (28% to 30% LTV)</strong></td><td>{_auto_badge(ltv['turbo_trigger_status'])}</td><td>{_esc(ltv['turbo_trigger_ref'])}</td></tr>
                            <tr><td><strong>Continuous LTV Policy (No 10% Drop)</strong></td><td>{_auto_badge(ltv['defensive_reduction_status'])}</td><td>{_esc(ltv['defensive_reduction_ref'])}</td></tr>
                        </tbody>
                    </table>
                </div>
                <div>
                    <div class="sub-banner">6.1B. DeFi Carrying Cost Stress-Test (Aave V3 WBTC/USDC Borrow Spikes)</div>
                    <table class="inst-table">
                        <thead><tr><th>Scenario</th><th>Borrow Rate</th><th>BTC Shock</th><th>Annual Interest</th><th>1y LTV</th><th>Health Factor</th><th>Diagnosis</th></tr></thead>
                        <tbody>{aave_stress_html}</tbody>
                    </table>
                </div>
            </div>

            <div class="sub-banner">6.2A. Asset Class Timing Rules Documentation — Strategic Reference (Consultative / Non-Binding)</div>
            <table class="inst-table">
                <thead><tr><th>Class / Vertical</th><th>Primary Metric</th><th>Consultative Buy Reference</th><th>Consultative Prune Reference</th><th>Strategic Rationale</th></tr></thead>
                <tbody>{rules_doc_html}</tbody>
            </table>

            <div class="sub-banner">6.2B. Consultative Positioning of {len(positions_view)} Holding(s), Shannon Inflow Simulator &amp; Fiscal Impact (Tax-Drag Hurdle Rate)</div>
            <table class="inst-table">
                <thead>
                    <tr>
                        <th style="width:12%;">Ticker &amp; Asset</th>
                        <th style="width:16%;">Vertical &amp; Weights</th>
                        <th style="width:20%;">Calculated Current Metrics</th>
                        <th style="width:24%;">Consultative Benchmarks (Buy &amp; Prune)</th>
                        <th style="width:14%;">Consultative Status</th>
                        <th style="width:14%;">Tax-Drag Hurdle &amp; Inflow</th>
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
    def build_deep_dive_html_report(self, dd: DeepDiveResultBundle) -> str:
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
            f"In Current Portfolio (Target {dd.portfolio_position_info['target_weight_pct']:.2f}% | P&L {dd.portfolio_position_info['pnl_pct']:+.1f}%)"
            if dd.in_current_portfolio and dd.portfolio_position_info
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
        <div class="sub-banner">Consultative Timing Rules, Convex LTV Collateral &amp; Tax-Drag Governance</div>
        <table class="inst-table">
            <thead>
                <tr><th>Convex LTV Collateral Eligibility</th><th>Tax-Drag Hurdle Rate</th><th>Accumulation Reference (Consultative)</th><th>Prune / Trim Trigger (Consultative)</th></tr>
            </thead>
            <tbody>
                <tr>
                    <td>{_esc(rt_ctx.get('ltv_collat_eligible', 'N/A'))}</td>
                    <td class="mono">{rt_ctx.get('tax_drag_hurdle_pct', 0):.2f}%</td>
                    <td>{_esc(rt_ctx.get('buy_reference', 'N/A'))}</td>
                    <td>{_esc(rt_ctx.get('prune_reference', 'N/A'))}</td>
                </tr>
            </tbody>
        </table>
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

        if dd.asset_class == "CRYPTO" and dd.crypto_profile and dd.crypto_dossier:
            cp = dd.crypto_profile
            cd = dd.crypto_dossier
            om = cp.onchain_metrics
            mm = cp.mining_metrics
            cf = cp.capital_flows
            tv = cp.tokenomics_valuation
            ss = cp.supply_structure
            ms = cp.derivatives_sentiment
            re_brk = dd.real_earnings_period_breakdown or {}
            gh_peers = dd.github_peers_comparison or []
            c_dev = dd.crypto_internal_dev

            gh_rows = "".join(
                f"<tr><td><strong>{_esc(p.get('Protocolo', p.get('Protocol', '')))}</strong></td>"
                f"<td class='mono'>{p.get('Commits (4w)', 0)}</td>"
                f"<td class='mono'>{p.get('Active Devs (Mensal)', p.get('Active Devs (Monthly)', 0))}</td></tr>"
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

            body_html = f"""
            <div class="page-section">
                <div class="report-header">
                    <div>
                        <div class="report-title">EXECUTIVE DEEP DIVE DOSSIER — {_esc(dd.normalized_ticker)} ({_esc(cp.name)})</div>
                        <div class="report-subtitle">Value Investing Framework (TRUE) • Class: {_esc(dd.asset_class)} • Status: {_esc(port_badge)}</div>
                    </div>
                    <div style="text-align:right;">
                        <div style="font-size:11pt;font-weight:800;color:#FDE047;">SCREENER SCORE: {dd.screener_score_0_100}/100</div>
                        <div style="font-size:7.5pt;color:#E2E8F0;">{_esc(dd.regime_classification)}</div>
                    </div>
                </div>

                <div class="kpi-row">
                    <div class="kpi-box"><div class="lbl">Spot Price &amp; Market Cap / FDV</div><div class="val">${cp.spot_price_usd:,.2f}</div><div class="sub">MCap: ${cp.market_cap_b:.2f}B | FDV: ${cp.fdv_b:.2f}B ({ss['fdv_to_mcap_x']:.2f}x)</div></div>
                    <div class="kpi-box"><div class="lbl">Sovereign Multiple &amp; Cycle</div><div class="val">{_esc(dd.sovereign_multiple_value)}</div><div class="sub">{_esc(dd.sovereign_multiple_status)}</div></div>
                    <div class="kpi-box"><div class="lbl">Real Economy &amp; Real Yield</div><div class="val">USD {tv['protocol_real_earnings_m']:+,.1f}M / yr</div><div class="sub">Real Yield: {tv['real_yield_pct']:+.2f}%</div></div>
                    <div class="kpi-box"><div class="lbl">Security &amp; GitHub Engineering</div><div class="val">Sniffer {cd.token_sniffer_score}/100 | {cd.github_active_devs_monthly} Devs</div><div class="sub">{cd.github_commits_4w} Commits (4w) | Circ: {cp.circulating_pct:.1f}%</div></div>
                </div>

                <div class="insight-box"><strong>Automated Verdict &amp; Consultative Regime:</strong> {_esc(dd.automated_consultative_verdict)}<br><strong>Protocol Value Proposition:</strong> {_esc(cd.wp_value_proposition)}</div>

                <div class="section-banner">1. 5-FILTER QUANTITATIVE &amp; ON-CHAIN FUNNEL MATRIX (SCORE {dd.screener_score_0_100}/100)</div>
                <table class="inst-table">
                    <thead><tr><th>Step</th><th>Framework Filter</th><th>Calculated Metric</th><th>Strict Criterion</th><th>Status</th><th>Score</th><th>Diagnosis</th></tr></thead>
                    <tbody>{funnel_rows_html}</tbody>
                </table>

                <div class="section-banner">2. ON-CHAIN TIMING &amp; TOKENOMICS / UNLOCKS</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>MVRV Z &amp; NUPL</th><th>aSOPR (1.0 Line)</th><th>Pi Cycle &amp; 200W SMA</th><th>Hash Ribbon &amp; MMC</th><th>Flows, CDD &amp; HODL Waves</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono"><strong>MVRV Z: {om['mvrv_z_score']:.2f}</strong> ({_esc(om['mvrv_z_status'])})<br><strong>NUPL: {om['nupl']:.2f}</strong> ({_esc(om['nupl_status'])})</td>
                            <td class="mono"><strong>{om['asopr']:.3f}</strong><br>{_esc(om['asopr_status'])}</td>
                            <td class="mono">111d: ${om['pi_cycle_111d_sma_usd']:,.0f} vs 2x350d: ${om['pi_cycle_350d_x2_sma_usd']:,.0f}<br>200W SMA: ${om['sma_200w_usd']:,.0f} ({om['price_to_200w_sma_x']:.2f}x)</td>
                            <td class="mono">{_esc(mm['hash_ribbon_status'])}<br>MMC: ${mm['mmc_minimum_mining_cost_usd']:,.0f}<br>{_esc(mm.get('mmc_status', ''))}</td>
                            <td class="mono">Hot: {cf['hodl_hot_waves_pct']:.1f}% | Cold: {cf['hodl_cold_waves_pct']:.1f}%<br>Stablecoin Netflow: USD {cf['stablecoins_netflow_24h_m']:+,.0f}M/24h<br>Exch Inflow: {om['exchange_inflow_24h']:+,.0f} | {_esc(om.get('inflow_cdd_status', ''))}</td>
                        </tr>
                    </tbody>
                </table>

                <table class="inst-table">
                    <thead>
                        <tr><th>Real Earnings (Day / Wk / Yr)</th><th>Nominal NVT (w/ Ref), NVT GC &amp; NVM</th><th>TVL &amp; 24h Vol</th><th>Unlocks (30d) &amp; Post-Dilution Price</th><th>Derivatives &amp; Liq Heatmap</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono">Day: <strong>${re_brk.get('daily_real_earnings_usd', 0):+,.0f}</strong> | Wk: <strong>${re_brk.get('weekly_real_earnings_usd', 0):+,.0f}</strong><br>Yr: <strong>USD {re_brk.get('annual_real_earnings_m', 0):+,.1f}M</strong></td>
                            <td class="mono">Nom NVT: {tv.get('nvt_nominal', 0):.1f}x ({_esc(tv.get('nvt_nominal_status', ''))})<br>NVM: <strong>{tv['nvm_ratio']:.2f}</strong> | NVT GC: {tv['nvt_golden_cross']:+.2f}<br>P/S: {tv['ps_ratio']:.1f}x | P/F: <strong>{tv['pf_ratio']:.1f}x</strong></td>
                            <td class="mono">TVL: ${tv['tvl_b']:.2f}B | 24h Vol: ${tv['tx_vol_24h_b']:.2f}B</td>
                            <td class="mono">Unlock 30d: <strong>{ss['unlock_pct_of_circ']:.2f}% Circ</strong><br>Post-Dilution Px: <strong>${ss['theoretical_post_unlock_price_usd']:,.2f}</strong></td>
                            <td class="mono">SSR: {ss['ssr_stablecoin_supply_ratio']:.1f}x | BTC.D: {ss['btc_dominance_pct']:.1f}%<br>OI/MCap: {ms['oi_to_mcap_pct']:.1f}% | Funding: {ms['funding_rate_8h_pct']:+.4f}%<br>Above: ${ms['liq_heatmap_above_price_usd']:,.0f} | Below: ${ms['liq_heatmap_below_price_usd']:,.0f}</td>
                        </tr>
                    </tbody>
                </table>
            </div>

            <div class="page-section">
                <div class="section-banner">3. PROTOCOL TECHNICAL DOSSIER (WHITEPAPER, GITHUB ENGINEERING, DEEDAO &amp; SECURITY AUDITS)</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>White Paper Summary</th><th>Consensus &amp; Value Accrual</th><th>GitHub Engineering</th><th>DeepDAO Governance &amp; Lockups</th><th>Security Audits &amp; Exploits</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td><strong>{_esc(cd.wp_title_author)}</strong><br>{_esc(cd.wp_value_proposition)}</td>
                            <td><strong>Consensus:</strong> {_esc(cd.wp_consensus_architecture)}<br><strong>Value Accrual:</strong> {_esc(cd.wp_value_accrual_mechanism)}</td>
                            <td class="mono">Repos: {_esc(cd.github_core_repos)}<br><strong>{cd.github_commits_4w} commits (4w)</strong><br><strong>{cd.github_active_devs_monthly} Monthly Devs</strong></td>
                            <td>{_esc(cd.deepdao_status)}<br><strong>Proposals:</strong> {_esc(cd.recent_governance_proposals)}<br><strong>Skin in Game ({cd.skin_in_the_game_locked_pct:.1f}%):</strong> {_esc(cd.skin_in_the_game_details)}</td>
                            <td>{_auto_badge(f'Token Sniffer: {cd.token_sniffer_score}/100')}<br><strong>Audits:</strong> {_esc(cd.audit_firms)}<br><strong>Exploits:</strong> {_esc(cd.exploit_history)}</td>
                        </tr>
                    </tbody>
                </table>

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
            fh = eq.forensic_health
            vm = eq.valuation_methods
            qs = eq.qualitative_strategy
            fh5 = dd.forensic_5y_history or {}
            mda_q = dd.mda_quant_breakdown or {}
            top_risks = dd.top_3_item1a_risks or []
            ins = dd.insider_form4_summary or {}
            shares_5y = dd.share_count_5y_b or []
            corp_ma = dd.corporate_signal_ma

            years_5 = fh5.get("years", ["LTM (Exact)"])
            def _fh_val(lst_key: str, idx: int, default: float = 0.0) -> float:
                lst = fh5.get(lst_key) or []
                return float(lst[idx]) if idx < len(lst) and lst[idx] is not None else default
            hist_5y_rows = ""
            for idx, yr in enumerate(years_5):
                hist_5y_rows += (
                    f"<tr>"
                    f"<td class='mono'><strong>{_esc(yr)}</strong></td>"
                    f"<td class='mono'>{_fh_val('sloan_pct', idx):+.1f}%</td>"
                    f"<td class='mono'>{_fh_val('fco_to_ebitda', idx):.2f}x (CFO ${_fh_val('fco_b', idx):,.1f}B)</td>"
                    f"<td class='mono'>${_fh_val('nwc_b', idx):,.1f}B</td>"
                    f"<td class='mono'><strong>{_fh_val('roic_pct', idx):.1f}%</strong> vs {_fh_val('wacc_pct', idx):.2f}%</td>"
                    f"<td class='mono'>{_fh_val('dupont_margin_pct', idx):.1f}% × {_fh_val('dupont_turnover_x', idx):.2f}x × {_fh_val('dupont_leverage_x', idx):.2f}x = <strong>{_fh_val('roe_pct', idx):.1f}%</strong></td>"
                    f"<td class='mono'>GM: {_fh_val('gross_margin_pct', idx):.1f}% | Shares: {shares_5y[idx] if idx < len(shares_5y) else 0:.3f}B</td>"
                    f"</tr>"
                )

            kpis_a = ["Revenue", "Gross Profit", "EBIT", "EBITDA", "NOPAT", "Net Income"]
            kpis_b = ["CFO", "FCF", "EPS", "Dividends", "Book Value", "ROIC"]
            _pt_to_en_cagr = {"Receita": "Revenue", "Lucro Bruto": "Gross Profit", "Lucro Líquido": "Net Income", "FCO": "CFO", "Dividendos": "Dividends"}
            _en_to_pt_cagr = {v: k for k, v in _pt_to_en_cagr.items()}
            cagr_cells_a = "".join(
                f"<td class='mono'>{(eq.cagr_matrix_12_kpis.get(k) or eq.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['3y']:+.1f}% | <strong>{(eq.cagr_matrix_12_kpis.get(k) or eq.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['5y']:+.1f}%</strong> | {(eq.cagr_matrix_12_kpis.get(k) or eq.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['10y']:+.1f}%</td>"
                for k in kpis_a
            )
            cagr_cells_b = "".join(
                f"<td class='mono'>{(eq.cagr_matrix_12_kpis.get(k) or eq.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['3y']:+.1f}% | <strong>{(eq.cagr_matrix_12_kpis.get(k) or eq.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['5y']:+.1f}%</strong> | {(eq.cagr_matrix_12_kpis.get(k) or eq.cagr_matrix_12_kpis.get(_en_to_pt_cagr.get(k, k), {'3y':0.0,'5y':0.0,'10y':0.0}))['10y']:+.1f}%</td>"
                for k in kpis_b
            )

            sotp_rows = "".join(
                f"<tr><td><strong>{_esc(s['segment'])}</strong></td><td class='mono'>{s['rev_share_pct']:.1f}%</td>"
                f"<td>{_esc(s['peer_benchmark'])}</td><td class='mono'><strong>${s['segment_val_per_share']:,.2f}</strong></td></tr>"
                for s in vm["sotp_segments"]
            )
            risks_html = "".join(f"<li>{_esc(r)}</li>" for r in top_risks)

            ma_deals_text = getattr(ed, "ma_and_strategic_deals", "") or (corp_ma.ma_and_strategic_deals if corp_ma else "")
            ma_pay_goodwill_text = getattr(ed, "ma_payment_and_goodwill", "") or (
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
                            <td>{_esc(corp_ma.antitrust_and_regulatory_status if corp_ma else ed.footnote_contingencies_litigation)}</td>
                        </tr>
                    </tbody>
                </table>
                """

            body_html = f"""
            <div class="page-section">
                <div class="report-header">
                    <div>
                        <div class="report-title">EXECUTIVE DEEP DIVE DOSSIER — {_esc(dd.normalized_ticker)} ({_esc(eq.company_name)})</div>
                        <div class="report-subtitle">Value Investing Framework (TRUE) • Category: {_esc(dd.framework_category_label)} • Status: {_esc(port_badge)}</div>
                    </div>
                    <div style="text-align:right;">
                        <div style="font-size:11pt;font-weight:800;color:#FDE047;">SCREENER SCORE: {dd.screener_score_0_100}/100</div>
                        <div style="font-size:7.5pt;color:#E2E8F0;">{_esc(dd.regime_classification)}</div>
                    </div>
                </div>

                <div class="kpi-row">
                    <div class="kpi-box"><div class="lbl">Current Spot Price &amp; Market Cap</div><div class="val">${eq.current_price:,.2f}</div><div class="sub">MCap: USD {eq.market_cap_b:,.1f}B | EV: USD {eq.enterprise_value_b:,.1f}B | Sector: {_esc(eq.sector_label)}</div></div>
                    <div class="kpi-box"><div class="lbl">Forward Sovereign Multiple (NTM)</div><div class="val">{_esc(dd.sovereign_multiple_value)}</div><div class="sub">{_esc(dd.sovereign_multiple_status)}</div></div>
                    <div class="kpi-box"><div class="lbl">Fair Value Grid (DCF / SOTP / Gold PEGY)</div><div class="val">DCF: ${vm['dcf_fair_mos10_usd']:,.2f} | SOTP: ${vm['sotp_fair_price_usd']:,.2f}</div><div class="sub">Gold PEGY Fair Price: ${vm['pegy_gold_fair_price_usd']:,.2f}</div></div>
                    <div class="kpi-box"><div class="lbl">Forensic Health &amp; Solvency</div><div class="val">ROIC {fh['roic_goodwill_pct']:.1f}% vs WACC {fh['wacc_pct']:.2f}%</div><div class="sub">Sloan: {fh['sloan_ratio_pct']:+.1f}% | CFO/EBITDA: {fh['fco_to_ebitda']:.2f}x | IntCov: {fh['interest_coverage_x']:.1f}x</div></div>
                </div>

                <div class="insight-box"><strong>Automated Verdict &amp; Consultative Regime:</strong> {_esc(dd.automated_consultative_verdict)}</div>

                <div class="section-banner">1. 5-FILTER QUANTITATIVE &amp; FORENSIC FUNNEL MATRIX (SCORE {dd.screener_score_0_100}/100)</div>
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
                            <td class="mono">Current Ratio: <strong>{fh['current_ratio']:.2f}x</strong> | Int. Coverage: <strong>{fh['interest_coverage_x']:.1f}x</strong></td>
                            <td class="mono">Cash: USD {fh['cash_b']:,.1f}B | Goodwill: USD {fh['goodwill_b']:,.1f}B | Post-Exp Cash: {'POSITIVE' if fh['cash_after_annual_exp_positive'] else 'STRESS'}</td>
                            <td class="mono">Debt/EBITDA: {fh['debt_to_ebitda']:.2f}x | Debt/Assets: {fh['debt_to_assets_pct']:.1f}% | Debt/Eq: {fh['debt_to_equity_pct']:.1f}%</td>
                            <td class="mono">FCF Yield: {vm['fcf_yield_pct']:.2f}% | CFO CV: {fh['fco_cv']:.2f}x | Op Margin: {qs['roic_op_margin_pct']:.1f}%</td>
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
                            <td class="mono"><strong>${eq.current_price:,.2f}</strong> | WACC: {vm['wacc_capm_pct']:.2f}% (Ke {vm['cost_of_equity_pct']:.2f}%)<br>Rating: {vm.get('synthetic_rating', 'A')} (kD {vm.get('kd_pre_tax_pct', 5.5):.2f}%) | CRP +{vm.get('crp_applied_pct', 0.0):.2f}%</td>
                            <td class="mono">Cons: ${vm['dcf_conservador_usd']:,.2f} | Base: ${vm['dcf_base_usd']:,.2f} | Bull: ${vm['dcf_otimista_usd']:,.2f}<br>g_stable: {vm.get('dcf_g_stable_pct', 3.0):.2f}% &lt;= rf</td>
                            <td class="mono"><strong>${vm['dcf_fair_mos10_usd']:,.2f}</strong> (${vm.get('dcf_fair_dynamic_mos_usd', vm['dcf_fair_mos10_usd']):,.2f})<br>Upside: {vm['dcf_upside_pct']:+.1f}%</td>
                            <td class="mono"><strong>g_impl: {vm['reverse_dcf_g_impl_pct']:.1f}%</strong> vs g_fund: {vm['g_fund_projected_pct']:.1f}%<br>{_esc(vm.get('tam_sanity_status', '')[:45])}</td>
                            <td class="mono">FCF Yield: <strong>{vm['fcf_yield_pct']:.2f}%</strong> | OE: {vm['owner_earnings_yield_pct']:.2f}%<br>vs US 10Y {vm['risk_free_us10y_pct']:.2f}% ({'PASS' if vm.get('fcf_yield_gt_rf', True) else 'BELOW rf'})</td>
                        </tr>
                    </tbody>
                </table>

                <table class="inst-table">
                    <thead>
                        <tr><th>P/E (Spot / NTM / Sector Median / 5y)</th><th>EV/EBITDA, P/B Companion &amp; P/TBV</th><th>EVA &amp; Gaming Audit</th><th>Sovereign Multiple (Sector PEGY)</th><th>Magic Formula &amp; SOTP (Act / Pass)</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td class="mono">Spot: {vm['pe_current']:.1f}x | <strong>NTM: {vm['pe_ntm']:.1f}x</strong> | Sector Median: {vm.get('pe_sector_median', vm['pe_sector_avg']):.1f}x | 5y: {vm['pe_5y_avg']:.1f}x</td>
                            <td class="mono">EV/EBITDA: {vm['ev_ebitda_current']:.1f}x (Med {vm.get('ev_ebitda_sector_median', vm['ev_ebitda_sector_avg']):.1f}x) | P/B: {vm['pb_current']:.2f}x | P/TBV: {vm['ptbv_current']:.2f}x<br>{_esc(vm.get('pb_companion_status', ''))}</td>
                            <td class="mono"><strong>USD {vm['eva_usd_b']:+.1f}B</strong> ({vm['eva_pct_of_ic']:+.1f}% IC)<br>{_esc(vm.get('eva_gaming_status', 'Clean EVA'))}</td>
                            <td class="mono"><strong>{_esc(vm['primary_pegy_label'])}</strong><br>{_auto_badge(vm['primary_pegy_status'])}</td>
                            <td class="mono">Rank #{vm['magic_formula_rank']} | SOTP: <strong>${vm['sotp_fair_price_usd']:,.2f}</strong> (Pass: ${vm.get('sotp_passive_dcf_usd', vm['sotp_fair_price_usd']):,.2f})<br>Overhead PV: -${vm.get('sotp_corporate_overhead_pv_b', 0.0):.2f}B</td>
                        </tr>
                    </tbody>
                </table>

                <div class="insight-box">
                    <strong>V2 Governance &amp; Checklist Flags:</strong> Buybacks: {_esc(qs.get('buyback_value_flag', 'N/A'))} |
                    SEO: {_esc(qs.get('seo_dilution_flag', 'N/A'))} |
                    Real Options: {_esc(qs.get('real_options_exclusivity_flag', 'N/A'))} |
                    <strong>3P &amp; Narrative:</strong> {_esc(qs.get('test_3p_status', 'PROBABLE'))} &bull; {_esc(qs.get('narrative_status', 'NARRATIVE INTACT'))}
                </div>

                <div class="sub-banner">Full SEC EDGAR Extraction (10-K / 10-Q / Footnotes / Wall Street Consensus)</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>Filings, Audit &amp; SOX 404(b)</th><th>MD&amp;A Item 7 Dissection</th><th>Forensic Footnotes (Litigation, SBC, ASC 606, Debt)</th><th>Wall Street Analysts &amp; Form 4 Insiders</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td><strong>Annual:</strong> {_esc(ed.filing_form_annual)}<br><strong>Quarterly:</strong> {_esc(ed.filing_form_quarterly)}<br><strong>Firm:</strong> {_esc(ed.auditor_firm)}<br>{_auto_badge(ed.auditor_opinion)}<br>{_esc(ed.sox_404b_controls)}</td>
                            <td><strong>Growth:</strong> {_esc(ed.mda_growth_decomposition)}<br><strong>Quant:</strong> Vol {mda_q.get('Organic Volume (%)', mda_q.get('Volume Orgânico (%)', 0)):+.1f}% | Px {mda_q.get('Pricing Power / Mix (%)', 0):+.1f}% | FX {mda_q.get('FX Currency Impact (%)', mda_q.get('Impacto Cambial FX (%)', 0)):+.1f}%<br><strong>Segments:</strong> {_esc(ed.mda_segment_profitability)}<br><strong>Backlog/RPO:</strong> {_esc(ed.mda_backlog_rpo)}<br><strong>CapEx:</strong> {_esc(ed.mda_capex_plan)}</td>
                            <td><strong>Litigation:</strong> {_esc(ed.footnote_contingencies_litigation)}<br><strong>SBC Dilution:</strong> {_esc(ed.footnote_sbc_impact)}<br><strong>ASC 606:</strong> {_esc(ed.footnote_revenue_recognition)}<br><strong>Debt Ladder:</strong> {_esc(ed.footnote_debt_maturity_schedule)}</td>
                            <td class="mono"><strong>Target Mean: ${ed.analyst_target_mean_usd:,.2f}</strong><br>{_esc(ed.analyst_recommendations_dist)}<br>{_esc(ed.analyst_eps_revisions_30d_90d)}<br><strong>Insiders:</strong> {_esc(ins.get('ceo_skin_in_the_game', ''))} (5y Sh Chg: {ins.get('net_share_count_change_5y_pct', 0):+.2f}%)</td>
                        </tr>
                    </tbody>
                </table>

                <div class="grid-2">
                    <div>
                        <div class="sub-banner">Sum of the Parts (SOTP) Decomposition by Business Unit</div>
                        <table class="inst-table">
                            <thead><tr><th>Segment</th><th>% Revenue</th><th>Peer Benchmark</th><th>Value / Share</th></tr></thead>
                            <tbody>{sotp_rows}</tbody>
                        </table>
                    </div>
                    <div>
                        <div class="sub-banner">Item 1A Top Risks &amp; SEC Regulatory Disclosures</div>
                        <table class="inst-table">
                            <thead><tr><th>SEC Item 1A Risk Vector</th><th>Extracted Risk Disclosures</th></tr></thead>
                            <tbody>
                                <tr><td><strong>Top 3 Prioritized</strong></td><td><ol style="margin:0;padding-left:14px;">{risks_html}</ol></td></tr>
                                <tr><td><strong>Full 10-K / 10-Q Synthesis</strong></td><td>{_esc(ed.item_1a_specific_risks)}</td></tr>
                            </tbody>
                        </table>
                    </div>
                </div>
            </div>

            <div class="page-section">
                <div class="section-banner">4. COMPETITIVE MOAT, PORTER'S 5 FORCES, M&amp;A / GOODWILL, GEOPOLITICS &amp; GOVERNANCE</div>
                <table class="inst-table">
                    <thead>
                        <tr><th>Sector Lens &amp; ROIC Pillar</th><th>4-Pillar Moat Classification</th><th>Porter's 5 Forces Analysis</th><th>Common Size vs. Peers</th><th>Capital Allocation &amp; Tag-Along Governance</th></tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td>{_esc(qs['sector_particularity_lens'])}<br><strong>ROIC Pillar:</strong> {_esc(qs['roic_central_pillar'])} ({qs['roic_op_margin_pct']:.1f}% × {qs['roic_cap_turnover_x']:.2f}x)</td>
                            <td>{_esc(qs['moat_classification'])}</td>
                            <td>{_esc(qs['porter_5_forces'])}</td>
                            <td>{_esc(qs['common_size_peer_comparison'])}</td>
                            <td><strong>Skin in Game:</strong> {_esc(qs['ceo_skin_in_the_game'])}<br><strong>Alloc:</strong> {_esc(qs['capital_allocation_history'])}<br><strong>Gov:</strong> {_esc(qs['tag_along_governance'])}</td>
                        </tr>
                    </tbody>
                </table>

                {signal_ma_html}
                {geo_micro_block_html}
                {rt_governance_html}
            </div>
            """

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
    ) -> bytes:
        html_str = self.build_deep_dive_html_report(dd)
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
            f"<td class='mono'><strong>{_esc(s.ticker)}</strong><br>${s.price_usd:,.2f}<br>MCap ${s.mcap_b:.1f}B</td>"
            f"<td><strong>{_esc(s.company_name)}</strong><br><span style='font-size:6.3pt;'>{_esc(s.sector_vertical)} &bull; {_esc(s.country)}</span></td>"
            f"<td class='mono'><strong>{s.total_score_0_100}/100</strong><br>Q: {s.quality_score_0_50}/50 | V: {s.valuation_score_0_50}/50<br>{s.filters_passed_count}/5 Filters</td>"
            f"<td class='mono'>Sloan: {s.sloan_ratio_pct:+.1f}%<br>CFO/EB: {s.fco_to_ebitda:.2f}x<br>ROIC/ROE: {s.roic_nopat_pct:.1f}% vs {s.wacc_pct:.1f}%</td>"
            f"<td class='mono'>g_impl: {s.reverse_dcf_g_impl_pct:.1f}% vs g_fund: {s.g_fund_pct:.1f}%<br>{_esc(s.pegy_type)}: {s.enterprise_or_fin_pegy:.2f}x<br>DCF MoS10: ${s.dcf_fair_mos10_usd:,.1f}</td>"
            f"<td><strong>Moat:</strong> {_esc(s.ai_moat_durability)}<br><strong>Trap Risk:</strong> {_esc(s.ai_value_trap_risk)}<br>{_esc(s.ai_committee_verdict or s.moat_and_catalysts)}</td>"
            f"<td>{_auto_badge(s.tier_classification)}<br><span class='mono' style='font-size:6.2pt;'><strong>{_esc(s.filter_badges_compact)}</strong><br>{_esc(s.failed_filters_summary)}</span></td>"
            f"</tr>"
            for s in stock_screener
        ) or "<tr><td colspan='7'>No equity candidates screened in this run.</td></tr>"

        cr_rows = "".join(
            f"<tr>"
            f"<td class='mono'><strong>{_esc(c.symbol)}</strong><br>${c.price_usd:,.4g}<br>MCap ${c.market_cap_b:.2f}B</td>"
            f"<td><strong>{_esc(c.name)}</strong><br><span style='font-size:6.3pt;'>{_esc(c.category)} &bull; {_esc(c.market_tier)}</span></td>"
            f"<td class='mono'><strong>{c.total_score_0_100}/100</strong><br>Q: {c.quality_score_0_50}/50 | V: {c.valuation_score_0_50}/50<br>{c.filters_passed_count}/5 Filters</td>"
            f"<td class='mono'>Circ: {c.circulating_supply_pct:.1f}%<br>Unlock: {c.monthly_unlock_pct:.2f}%/mo<br>Sniffer: {c.token_sniffer_score}/100</td>"
            f"<td class='mono'>Devs: {c.active_devs_github}<br>Fees: ${c.annual_fees_m:.1f}M/yr | TVL ${c.tvl_b:.2f}B<br>Real Earn: ${c.protocol_real_earnings_m:+.1f}M | MVRV Z: {c.mvrv_z_score:.2f}</td>"
            f"<td><strong>Moat:</strong> {_esc(c.ai_moat_durability)}<br><strong>Trap Risk:</strong> {_esc(c.ai_value_trap_risk)}<br>{_esc(c.ai_committee_verdict or c.whitepaper_and_dao)}</td>"
            f"<td>{_auto_badge(c.tier_classification)}<br><span class='mono' style='font-size:6.2pt;'><strong>{_esc(c.filter_badges_compact)}</strong><br>{_esc(c.failed_filters_summary)}</span></td>"
            f"</tr>"
            for c in crypto_screener
        ) or "<tr><td colspan='7'>No crypto candidates screened in this run.</td></tr>"

        ts_now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        return f"""<!DOCTYPE html>
        <html lang="en">
        <head><meta charset="utf-8"><title>Global Opportunity Screener Radar</title><style>{css}</style></head>
        <body>
            <div class="report-header">
                <div>
                    <div class="report-title">GLOBAL OPPORTUNITY SCREENER &amp; IDEA DISCOVERY RADAR</div>
                    <div class="report-sub">Standalone Discovery Report (Separated from Portfolio Master) &bull; Sector-Calibrated Quantitative Funnel + AI Quality Gate</div>
                </div>
                <div style="text-align:right; font-size:7.3pt;">
                    Generated: {_esc(ts_now)}<br>Equities: {_esc(equity_universe_label)}<br>Crypto: {_esc(crypto_universe_label)}
                </div>
            </div>
            <div class="kpi-row">
                <div class="kpi-box"><div class="lbl">Equities Scanned</div><div class="val">{len(stock_screener)} ({eq_app} Approved 5/5)</div></div>
                <div class="kpi-box"><div class="lbl">Quality Watchlist (Price Wait)</div><div class="val">{eq_qual} Elite Companies</div></div>
                <div class="kpi-box"><div class="lbl">Crypto &amp; Emerging Scanned</div><div class="val">{len(crypto_screener)} ({cr_app} Approved 5/5)</div></div>
                <div class="kpi-box"><div class="lbl">Emerging Small/Mid-Cap Alts</div><div class="val">{cr_em} Projects (&lt; $1.5B)</div></div>
            </div>
            {thesis_block}
            <div class="section-banner">1. GLOBAL EQUITY DISCOVERY FUNNEL (SECTOR-CALIBRATED QUALITY + VALUATION)</div>
            <table class="inst-table">
                <thead><tr>
                    <th style="width:9%;">Ticker &amp; MCap</th>
                    <th style="width:15%;">Company &amp; Vertical</th>
                    <th style="width:11%;">Score (0-100)</th>
                    <th style="width:16%;">Forensic &amp; Capital</th>
                    <th style="width:18%;">Reverse DCF &amp; PEGY</th>
                    <th style="width:19%;">AI Moat / Value-Trap Gate</th>
                    <th style="width:12%;">Classification</th>
                </tr></thead>
                <tbody>{stk_rows}</tbody>
            </table>
            <div class="section-banner">2. CRYPTO &amp; EMERGING ALTCOINS FUNNEL (COINGECKO + DEFILLAMA REAL ECONOMICS)</div>
            <table class="inst-table">
                <thead><tr>
                    <th style="width:9%;">Symbol &amp; MCap</th>
                    <th style="width:15%;">Protocol &amp; Tier</th>
                    <th style="width:11%;">Score (0-100)</th>
                    <th style="width:15%;">Supply, Unlocks &amp; Audits</th>
                    <th style="width:19%;">Devs, Fees, TVL &amp; MVRV Z</th>
                    <th style="width:19%;">AI Catalyst / Trap Gate</th>
                    <th style="width:12%;">Classification</th>
                </tr></thead>
                <tbody>{cr_rows}</tbody>
            </table>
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
