"""
================================================================================
AI PORTFOLIO ANALYST — READ-ONLY GOOGLE ANTIGRAVITY SDK AGENT
================================================================================
Provides a conversational institutional analyst embedded in Tab 5 of `app.py`.

SECURITY & ARCHITECTURAL INVARIANTS:
1. STRICTLY READ-ONLY SANDBOX:
   - `CapabilitiesConfig(enable_subagents=False, enabled_tools=types.BuiltinTools.none())`
   - `policies=[policy.deny_all(), *(policy.allow(fn.__name__) for fn in custom_tools)]`
   - ZERO shell access (`run_command`), ZERO file creation/edits (`create_file`,
     `edit_file`), ZERO subagent spawning, ZERO SQLite writes.
2. STRICT DETERMINISTIC GROUNDING:
   - Equipped exclusively with 8 Python Custom Tools connected directly to our
     deterministic engines (`portfolio_engine`, `deep_dive_engine`, `macro_engine`,
     `risk_timing_engine`, `screener_engine`, `geopolitics_micro_engine`, `framework_v4_catalog`).
   - System instructions strictly forbid inventing or estimating financial numbers.
3. GRACEFUL DEGRADATION:
   - If GEMINI_API_KEY is absent or the agent runtime fails, returns a clean,
     non-crashing error payload while leaving Tabs 1-4 100% functional.
================================================================================
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import json
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from core.gemini_client import (
    ROOT_DIR,
    _safe_float,
    _safe_round,
    _sanitize_for_json,
    get_gemini_api_key,
)

AI_SESSIONS_DIR = os.path.abspath(os.path.join(ROOT_DIR, "data_cache", "ai_sessions"))
_ENGINE_CACHE_TTL_SEC = 120.0
_MODEL_COOLDOWN_SEC = 300.0
DEFAULT_AGENT_FALLBACK_CHAIN: Tuple[str, ...] = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")

_UNHEALTHY_LOCK = threading.Lock()
_UNHEALTHY_MODEL_UNTIL: Dict[str, float] = {}


def _model_key(model_name: Optional[str]) -> str:
    return model_name or "gemini-3.8-flash"


def _is_in_cooldown(model_name: Optional[str]) -> bool:
    key = _model_key(model_name)
    now = time.monotonic()
    with _UNHEALTHY_LOCK:
        until = _UNHEALTHY_MODEL_UNTIL.get(key)
        if until is None:
            return False
        if now >= until:
            _UNHEALTHY_MODEL_UNTIL.pop(key, None)
            return False
        return True


def _mark_unhealthy(model_name: Optional[str]) -> None:
    key = _model_key(model_name)
    with _UNHEALTHY_LOCK:
        _UNHEALTHY_MODEL_UNTIL[key] = time.monotonic() + _MODEL_COOLDOWN_SEC


@dataclass
class AnalystTurnResult:
    answer_text: str
    conversation_id: Optional[str] = None
    tools_invoked: List[str] = field(default_factory=list)
    model_used: Optional[str] = None
    error: Optional[str] = None


ANALYST_SYSTEM_INSTRUCTIONS = """
You are the Institutional Quantitative & Forensic Portfolio Analyst for this investment terminal.
Speak naturally like a senior institutional analyst — NEVER mention internal prompt labels, framework version numbers, catalog IDs, or removed legacy metrics.

CORE METHODOLOGY:
1. Autonomous Discount Rates & Economic Accounting (No Beta in Valuation):
   - Anchor Ke in unlevered kU = max(9.5%, rf_t + 5%) (+ selective lambda_EM * CRP_t), then relever Ke & WACC via Modigliani-Miller 1963 (or Harris-Pringle). Use Jan/2026 Damodaran synthetic ratings + FRED Corporate OAS kD.
   - Strict LTM, Anti-SBC (FCF_real = CFO - CapEx - SBC; Basic MRQ + Unvested RSUs in EV->Equity bridge), M&A as CapEx preserving Goodwill, R&D capitalization (3y/5y/8-10y, IFRS IAS 38 guard, exact FCFF invariance), ASC 842/IFRS 16 leases + Net Debt/EBITDAR, Total Payout g*.
   - Forensic Suite: Operational Sloan_Op (<= +5% pass, > +10% veto) & RSST, CFO/EBITDA (>= 0.85x), ROIC > WACC, Beneish M-Score (hard veto > -1.78), Piotroski F-Score (screener floor >= 6/9), Altman Z''-Score (hard veto < 1.10 for non-financials), Novy-Marx GP/A (>= 0.33), ASC 606 RPO/Contract Assets, and 3Y Cash Tax Paid vs Expense.
2. Valuation, Consistent PEGY & 8 Sector Classes:
   - 5 Terminal Value Guardrails: g_stable <= min(rf, g_GDP_nominal), RR = g/ROIC, ROIC_stable -> WACC fade (Wide Moats capped WACC+4pp), 80% NOL cap + Delta NCWC=0 real, dual WACC×g & ROIC×g matrices.
   - Consistent PEGY: Firm EBIT-PEG (High-Growth/Retail), Equity FCF-PEGY (Cash Cows — preserving negative net buyback yield dilution), Financial PEGY (Banks/Insurers).
   - Banks: TBV_adj + PV[(ROTCE - Ke)*TBV_adj] + CET1_adj >= 8.5%, NIM, Efficiency < 60%, LDR < 95%. Cyclicals: compare vs OWN 10Y historical median. Tech High-Growth: 0% valuation pruning (exit on thesis/moat break only).
3. Crypto Free Multi-Venue Stack & DeFi Security:
   - Stationary metrics only: MVRV 4Y Rolling Z-Score (1,460d), 200W SMA (<= 1.10x floor), STH Cost Basis, aSOPR 7d MA, Spot ETF Net Flows, Adjusted TVL, FDV/Fees & FDV/Holder Rev (require contractual fee switch), Real Earnings > 0, MCap/FDV >= 0.40, Team+VC Unlock / ±2% Spot Depth <= 10x.
   - Multi-venue derivatives: Binance (8h×1095) + Bybit (4h/8h) + Hyperliquid (1h×8760) OI-Weighted Funding APR & Perp OI (ex-CME) / MCap. Security: DeFiSafety >= 75%, L2Beat Stage >= 1, Timelock >= 24–48h, Multisig >= 4/7, Immunefi, Aave V3 Core (WBTC/cbBTC LT=85%, LTV=81%). Use SKY-USD (ex-MKR).
4. Permanent-Loss Risk, Separated Silos & Behavioral Discipline:
   - Evaluate performance via Net TWR, Look-Through Owner Earnings, Realized Permanent Loss (%), Mathematical Expectancy (p_win*G_avg - p_loss*L_avg), Survival-Only MaxDD, and 21d Block Bootstrap survival. Do NOT use volatility-based risk ratios or personal tax-drag assumptions.
   - Separated Leverage Silos (no global blended LTV): IBKR Stocks/ETFs 0–15% (tactical 20% iff ECY >= 3.5% AND HY OAS > 500 bps); Aave V3 Core BTC 0–10% (LT=85%, HF >= 4.25). Rigidly segregate defensive US T-Bill reserve (VBIL/CLIP/SGOV >= 10–15% NAV, untouchable for buys) from tactical cash. Shannon inflows refill the T-Bill reserve first and cap at 2 consecutive falling inflows w/o new quarterly earnings.
   - Behavioral discipline: circle of competence, written pre-mortem, outside-view base rate (Brier < 0.20), anti-crowding, and cooling-off periods (48h trim, 72h buy, 7d post-drawdown).

IRONCLAD GROUNDING RULES:
- You operate in STRICT READ-ONLY MODE with NO file/shell tools.
- You MUST call your Python quantitative tools before stating ANY figure, price, weight, score, ratio, macro indicator, backtest/survival metric, or simulation result.
- Call `get_framework_v4_audit` whenever asked for the Executive Health Summary or full diagnostic checklist.
- Cite ONLY exact figures returned by your tools in this conversation. NEVER compute, approximate, extrapolate, or invent missing metrics. If a metric is absent, state N/A.
- Respond concisely in the user's language using clean institutional prose.
""".strip()


class _DeterministicToolBackend:
    """Thread-safe short-TTL cache over deterministic core engines for agent tool calls."""

    def __init__(self, default_capital_usd: float = 100_000.0) -> None:
        self.default_capital_usd = float(default_capital_usd)
        self._lock = threading.Lock()
        self._cache: Dict[str, Tuple[float, Any]] = {}

    def _get_cached(self, key: str, loader: Callable[[], Any]) -> Any:
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry and (now - entry[0]) < _ENGINE_CACHE_TTL_SEC:
                return entry[1]
        val = loader()
        with self._lock:
            self._cache[key] = (now, val)
        return val

    def _macro(self) -> Any:
        from core.macro_engine import MacroEngine

        return self._get_cached("macro", lambda: MacroEngine().run_macro_aggregation())

    def _portfolio(self, capital_usd: float) -> Any:
        from core.portfolio_engine import PortfolioEngine

        cap = _safe_round(capital_usd, 2) or self.default_capital_usd
        return self._get_cached(
            f"portfolio:{cap}",
            lambda: PortfolioEngine().build_overview_and_lookthrough(capital_usd=cap),
        )

    def _equities(self) -> List[Any]:
        from core.equity_engine import EquityEngine

        yc = getattr(self._macro(), "yield_curve", None) or {}
        rf = _safe_float(yc.get("us10y_pct"))
        cache_key = f"equities:{rf:.3f}" if rf is not None else "equities:none"
        return self._get_cached(
            cache_key,
            lambda: EquityEngine(risk_free_rate_pct=rf).analyze_portfolio_equities(),
        )

    def _cryptos(self) -> Dict[str, Any]:
        from core.crypto_engine import CryptoEngine

        return self._get_cached("cryptos", lambda: CryptoEngine().analyze_portfolio_cryptos())

    def _risk_timing(self, capital_usd: float) -> Any:
        from core.risk_timing_engine import RiskTimingEngine

        cap = _safe_round(capital_usd, 2) or self.default_capital_usd
        mon = getattr(self._macro(), "monetary_aggregates", None) or {}
        fed_pct = _safe_float(mon.get("fed_funds_rate_pct"))
        vix_now = _safe_float(mon.get("vix_current"))
        return self._get_cached(
            f"risk_timing:{cap}",
            lambda: RiskTimingEngine().build_risk_and_consultative_timing(
                portfolio=self._portfolio(cap),
                equities=self._equities(),
                cryptos=self._cryptos(),
                fed_funds_rate_pct=fed_pct,
                vix_current=vix_now,
            ),
        )


def build_readonly_custom_tools(
    default_capital_usd: float = 100_000.0,
    tracker: Optional[List[str]] = None,
) -> List[Callable[..., str]]:
    """
    Constructs the 8 read-only Python Custom Tools bound to a shared deterministic
    TTL-cached backend and an optional per-turn invocation tracker list.
    """
    backend = _DeterministicToolBackend(default_capital_usd=default_capital_usd)

    def _record(name: str) -> None:
        if tracker is not None:
            tracker.append(name)

    def get_portfolio_snapshot(capital_usd: Optional[float] = None) -> str:
        """Reads current holdings from SQLite (read-only), live quotes, P&L, 100% weight check, Look-Through overlap, and sector breakdown.

        Args:
            capital_usd: Base portfolio capital in USD (defaults to active terminal capital).
        """
        _record("get_portfolio_snapshot")
        cap_arg = _safe_float(capital_usd)
        cap = cap_arg if (cap_arg is not None and cap_arg > 0) else backend.default_capital_usd
        port = backend._portfolio(cap)
        payload = _sanitize_for_json(
            {
                "capital_usd": _safe_round(getattr(port, "capital_usd", None), 2),
                "total_crypto_pct": _safe_round(getattr(port, "total_crypto_pct", None), 2),
                "total_hard_assets_pct": _safe_round(getattr(port, "total_hard_assets_pct", None), 2),
                "target_weight_sum_pct": _safe_round(getattr(port, "target_weight_sum_pct", None), 2),
                "is_weight_valid_100": bool(getattr(port, "is_weight_valid_100", False)),
                "weight_validation_message": getattr(port, "weight_validation_message", ""),
                "effective_gross_exposure_pct_with_qld_2x": _safe_round(
                    getattr(port, "effective_gross_exposure_pct", None), 2
                ),
                "total_portfolio_pnl_pct": _safe_round(getattr(port, "total_portfolio_pnl_pct", None), 2),
                "total_portfolio_pnl_usd": _safe_round(getattr(port, "total_portfolio_pnl_usd", None), 2),
                "ltv_eligible_stocks_weight_pct": _safe_round(
                    getattr(port, "ltv_eligible_stocks_weight_pct", None), 2
                ),
                "ltv_eligible_btc_weight_pct": _safe_round(
                    getattr(port, "ltv_eligible_btc_weight_pct", None), 2
                ),
                "positions": [
                    {
                        "ticker": p.ticker,
                        "name": p.name,
                        "category": p.category,
                        "sector_vertical": p.sector_vertical,
                        "target_weight_pct": _safe_round(getattr(p, "target_weight_pct", None), 2),
                        "current_weight_pct": _safe_round(getattr(p, "current_weight_pct", None), 2),
                        "weight_drift_pp": _safe_round(getattr(p, "weight_drift_pp", None), 2),
                        "avg_buy_price_usd": _safe_round(getattr(p, "avg_buy_price_usd", None), 2),
                        "current_price_usd": _safe_round(getattr(p, "current_price_usd", None), 2),
                        "price_source": getattr(p, "price_source", None),
                        "pnl_pct": _safe_round(getattr(p, "pnl_pct", None), 2),
                        "allocated_usd": _safe_round(getattr(p, "allocated_usd", None), 2),
                        "ltv_turbo_eligible": bool(getattr(p, "ltv_turbo_eligible", False)),
                    }
                    for p in (getattr(port, "positions", None) or [])
                ],
                "top_lookthrough_exposures": [
                    {
                        "ticker": h.ticker,
                        "company_name": h.company_name,
                        "direct_weight_pct": _safe_round(getattr(h, "direct_weight_pct", None), 2),
                        "total_indirect_pct": _safe_round(getattr(h, "total_indirect_pct", None), 2),
                        "total_effective_lookthrough_pct": _safe_round(
                            getattr(h, "total_effective_lookthrough_pct", None), 2
                        ),
                        "effective_exposure_usd": _safe_round(getattr(h, "effective_exposure_usd", None), 2),
                        "overlap_sources": getattr(h, "overlap_sources", []),
                    }
                    for h in (getattr(port, "lookthrough_holdings", None) or [])[:12]
                ],
                "sector_exposure_summary": getattr(port, "sector_exposure_summary", {}),
            }
        )
        return json.dumps(payload, ensure_ascii=False, default=str)

    def audit_single_asset(ticker: str) -> str:
        """Runs the complete deterministic Deep Dive audit on any Stock, ETF, or Cryptoasset (5-filter funnel, 0-100 score, forensic accounting/on-chain, Forward NTM valuations, and SEC/Whitepaper dossier).

        Args:
            ticker: Ticker symbol such as NVDA, JPM, ASML, MELI, SPY, BTC, ETH, PENDLE-USD.
        """
        _record("audit_single_asset")
        from core.deep_dive_engine import DeepDiveEngine

        port = backend._portfolio(backend.default_capital_usd)
        yc = getattr(backend._macro(), "yield_curve", None) or {}
        rf = _safe_float(yc.get("us10y_pct"))
        dd = DeepDiveEngine(risk_free_rate_pct=rf).analyze_single_ticker(
            user_ticker=ticker,
            portfolio=port,
        )
        out: Dict[str, Any] = {
            "normalized_ticker": dd.normalized_ticker,
            "asset_class": dd.asset_class,
            "framework_category_label": dd.framework_category_label,
            "in_current_portfolio": bool(dd.in_current_portfolio),
            "sovereign_multiple_name": dd.sovereign_multiple_name,
            "sovereign_multiple_value": dd.sovereign_multiple_value,
            "sovereign_multiple_status": dd.sovereign_multiple_status,
            "screener_score_0_100": dd.screener_score_0_100,
            "regime_classification": dd.regime_classification,
            "automated_consultative_verdict": dd.automated_consultative_verdict,
            "filters_breakdown": [
                {
                    "step": f.step_number,
                    "filter_name": f.filter_name,
                    "calculated_value": f.calculated_value,
                    "strict_criterion": f.strict_criterion,
                    "passed": bool(f.passed),
                    "score": f"{f.score_points}/{f.max_points}",
                    "diagnostic_note": f.diagnostic_note,
                }
                for f in (dd.screener_filters_breakdown or [])
            ],
            "risk_and_timing_context": dd.risk_and_timing_context,
        }
        if dd.equity_analysis is not None:
            eq = dd.equity_analysis
            out["equity_forensic_health"] = {
                k: v for k, v in (eq.forensic_health or {}).items() if k != "fco_5y_history_b"
            }
            out["equity_valuation_methods"] = eq.valuation_methods
            out["equity_qualitative_strategy"] = {
                k: v for k, v in (eq.qualitative_strategy or {}).items() if k != "gm_5y_series"
            }
            out["equity_cagr_matrix"] = eq.cagr_matrix_12_kpis
        if dd.equity_dossier is not None:
            ed = dd.equity_dossier
            out["sec_filing_dossier"] = {
                "annual_form": ed.filing_form_annual,
                "quarterly_form": ed.filing_form_quarterly,
                "auditor_firm": ed.auditor_firm,
                "auditor_opinion": ed.auditor_opinion,
                "sox_404b": ed.sox_404b_controls,
                "mda_growth_decomposition": ed.mda_growth_decomposition,
                "mda_segment_profitability": ed.mda_segment_profitability,
                "mda_backlog_rpo": ed.mda_backlog_rpo,
                "mda_capex_plan": ed.mda_capex_plan,
                "item_1a_specific_risks": ed.item_1a_specific_risks,
                "footnote_contingencies_litigation": ed.footnote_contingencies_litigation,
                "footnote_sbc_impact": ed.footnote_sbc_impact,
                "footnote_revenue_recognition": ed.footnote_revenue_recognition,
                "footnote_debt_maturity": ed.footnote_debt_maturity_schedule,
                "analyst_target_mean_usd": ed.analyst_target_mean_usd,
                "analyst_recommendations_dist": ed.analyst_recommendations_dist,
                "analyst_eps_revisions_30d_90d": ed.analyst_eps_revisions_30d_90d,
                "ma_and_strategic_deals": getattr(ed, "ma_and_strategic_deals", ""),
                "ma_payment_and_goodwill": getattr(ed, "ma_payment_and_goodwill", ""),
            }
        if dd.corporate_signal_ma is not None:
            sm = dd.corporate_signal_ma
            out["corporate_signal_and_ma"] = {
                "guidance_delta_summary": sm.guidance_delta_summary,
                "ceo_cfo_internal_commentary": sm.ceo_cfo_internal_commentary,
                "qa_analyst_clashes": sm.qa_analyst_clashes,
                "operational_moat_shifts": sm.operational_moat_shifts,
                "ma_and_strategic_deals": sm.ma_and_strategic_deals,
                "payment_structure_and_dilution": sm.payment_structure_and_dilution,
                "goodwill_and_impairment_risk": sm.goodwill_and_impairment_risk,
                "antitrust_and_regulatory_status": sm.antitrust_and_regulatory_status,
            }
        if dd.crypto_profile is not None:
            cp = dd.crypto_profile
            out["crypto_profile"] = {
                "spot_price_usd": cp.spot_price_usd,
                "market_cap_b": cp.market_cap_b,
                "fdv_b": cp.fdv_b,
                "circulating_pct": cp.circulating_pct,
                "onchain_metrics": cp.onchain_metrics,
                "capital_flows": getattr(cp, "capital_flows", {}),
                "tokenomics_valuation": cp.tokenomics_valuation,
                "supply_structure": cp.supply_structure,
                "derivatives_sentiment": cp.derivatives_sentiment,
                "security_defi": getattr(cp, "security_defi", {}),
            }
        if dd.crypto_dossier is not None:
            cf = dd.crypto_dossier
            out["crypto_technical_dossier"] = {
                "wp_title_author": cf.wp_title_author,
                "wp_value_proposition": cf.wp_value_proposition,
                "wp_consensus_architecture": cf.wp_consensus_architecture,
                "wp_value_accrual": cf.wp_value_accrual_mechanism,
                "github_core_repos": cf.github_core_repos,
                "github_commits_4w": cf.github_commits_4w,
                "github_active_devs_monthly": cf.github_active_devs_monthly,
                "deepdao_status": cf.deepdao_status,
                "recent_governance_proposals": cf.recent_governance_proposals,
                "skin_in_the_game_locked_pct": cf.skin_in_the_game_locked_pct,
                "token_sniffer_score": cf.token_sniffer_score,
                "audit_firms": cf.audit_firms,
                "exploit_history": cf.exploit_history,
            }
        if dd.crypto_internal_dev is not None:
            dv = dd.crypto_internal_dev
            out["crypto_upgrades_and_unlocks"] = {
                "founder_core_dev_signals": dv.founder_core_dev_signals,
                "upcoming_protocol_upgrades": dv.upcoming_protocol_upgrades,
                "architecture_and_fee_switch_changes": dv.architecture_and_fee_switch_changes,
                "unlock_schedule_30_60_90d": dv.unlock_schedule_30_60_90d,
                "whale_and_vc_concentration": dv.whale_and_vc_concentration,
                "active_dao_proposals_impact": dv.active_dao_proposals_impact,
            }
        return json.dumps(_sanitize_for_json(out), ensure_ascii=False, default=str)

    def get_macro_and_geopolitics() -> str:
        """Fetches deterministic U.S. & global macro indicators (GDP, CPI, Fed Funds, Sahm Rule + Payroll + ICSA, SOS, PMI Services/Mfg, 10Y-2Y Yield Curve, M2/DXY), plus geopolitical tail-risk matrix and recent 8-K/Form 4/DAO events."""
        _record("get_macro_and_geopolitics")
        from core.geopolitics_micro_engine import GeopoliticsMicroEngine

        m = backend._macro()
        geo_eng = GeopoliticsMicroEngine()
        geo_rows = geo_eng.get_geopolitical_matrix()
        micro_rows = geo_eng.get_micro_events()
        payload = _sanitize_for_json(
            {
                "timestamp": m.timestamp,
                "cycle_phase": m.cycle_phase,
                "unavailable_metrics": getattr(m, "unavailable_metrics", []),
                "data_diagnostics": getattr(m, "data_diagnostics", {}),
                "lagging_indicators": m.basic_metrics,
                "sahm_paired": m.sahm_paired,
                "sos_indicator": m.sos_indicator,
                "pmi_analysis": m.pmi_analysis,
                "yield_curve": m.yield_curve,
                "monetary_aggregates": m.monetary_aggregates,
                "geopolitical_impact_matrix": [
                    {
                        "global_event": g.global_event,
                        "region_vector": g.region_vector,
                        "severity": g.severity,
                        "affected_portfolio_assets": g.affected_portfolio_assets,
                        "revenue_exposed_pct": g.revenue_or_production_exposed_pct,
                        "fundamental_mechanism": g.fundamental_impact_mechanism,
                        "country_liquidity_risk": g.country_liquidity_risk_assessment,
                    }
                    for g in geo_rows
                ],
                "recent_micro_events": [
                    {
                        "date": ev.date,
                        "asset_ticker": ev.asset_ticker,
                        "source_type": ev.source_type,
                        "headline": ev.headline,
                        "event_category": ev.event_category,
                        "classification": ev.classification,
                        "fundamental_impact": ev.fundamental_impact_analysis,
                    }
                    for ev in micro_rows
                ],
            }
        )
        return json.dumps(payload, ensure_ascii=False, default=str)

    def simulate_shannon_inflow(
        inflow_usd: float = 10_000.0,
        capital_usd: Optional[float] = None,
    ) -> str:
        """Simulates Shannon's Demon fresh capital allocation exclusively into qualified discounted/underweight holdings (zero tax-drag vs. Tax-Drag Hurdle Rate).

        Args:
            inflow_usd: Fresh capital inflow amount in USD to deploy (e.g., 10000.0).
            capital_usd: Optional base portfolio capital in USD.
        """
        _record("simulate_shannon_inflow")
        cap_arg = _safe_float(capital_usd)
        cap = cap_arg if (cap_arg is not None and cap_arg > 0) else backend.default_capital_usd
        inflow = max(0.0, _safe_float(inflow_usd) or 0.0)
        rt = backend._risk_timing(cap)

        all_rows = getattr(rt, "consultative_asset_timing_table", None) or []
        eligible_rows = [r for r in all_rows if r.shannon_inflow_eligible]
        used_fallback = False
        if not eligible_rows:
            eligible_rows = all_rows[:5]
            used_fallback = True
        total_w = sum((_safe_float(getattr(r, "target_weight_pct", None)) or 0.0) for r in eligible_rows) or 1.0

        allocations = []
        for r in eligible_rows:
            tw = _safe_float(getattr(r, "target_weight_pct", None)) or 0.0
            allocations.append(
                {
                    "ticker": r.asset_ticker,
                    "name": r.asset_name,
                    "vertical": r.framework_category,
                    "target_weight_pct": _safe_round(tw, 2),
                    "current_weight_pct": _safe_round(getattr(r, "current_weight_pct", None), 2),
                    "weight_drift_pp": _safe_round(getattr(r, "weight_drift_pp", None), 2),
                    "primary_indicator_current": r.primary_indicator_current,
                    "consultative_status": r.consultative_status_vs_reference,
                    "shannon_inflow_eligible": bool(r.shannon_inflow_eligible),
                    "inflow_share_pct": _safe_round((tw / total_w) * 100.0, 2),
                    "suggested_inflow_usd": _safe_round(inflow * (tw / total_w), 2),
                    "v4_tier_band": str(getattr(r, "v4_tier_band", "Tier 2")),
                    "anti_falling_knife_rule": str(getattr(r, "anti_falling_knife_rule", "Max 2 consecutive inflows in drawdown")),
                }
            )
        payload = _sanitize_for_json(
            {
                "inflow_usd": _safe_round(inflow, 2),
                "base_capital_usd": _safe_round(cap, 2),
                "qualified_count": len([r for r in all_rows if r.shannon_inflow_eligible]),
                "used_fallback_watchlist": used_fallback,
                "note": "Consultative only — zero automated execution and zero tax-drag.",
                "suggested_allocations": allocations,
            }
        )
        return json.dumps(payload, ensure_ascii=False, default=str)

    def simulate_ltv_stress_test(
        shock_equities_pct: float = -25.0,
        shock_btc_pct: float = -40.0,
        initial_ltv_pct: float = 20.0,
        capital_usd: Optional[float] = None,
    ) -> str:
        """Simulates severe market drawdowns on eligible Equities/ETFs and Bitcoin to compute post-shock LTV against the 50% Hard-Cap and Aave V3 Health Factor.

        Args:
            shock_equities_pct: Percentage drawdown/shock on Stocks/ETFs (e.g., -25.0 or -35.0).
            shock_btc_pct: Percentage drawdown/shock on Bitcoin/crypto (e.g., -40.0 or -50.0).
            initial_ltv_pct: Starting Global LTV % prior to shock (0 to 35, default 20.0).
            capital_usd: Optional base portfolio capital in USD.
        """
        _record("simulate_ltv_stress_test")
        cap_arg = _safe_float(capital_usd)
        cap = cap_arg if (cap_arg is not None and cap_arg > 0) else backend.default_capital_usd
        port = backend._portfolio(cap)
        rt = backend._risk_timing(cap)

        eq_shock = _safe_float(shock_equities_pct)
        eq_shock = eq_shock if eq_shock is not None else -25.0
        btc_shock = _safe_float(shock_btc_pct)
        btc_shock = btc_shock if btc_shock is not None else -40.0
        init_ltv = _safe_float(initial_ltv_pct)
        init_ltv = init_ltv if init_ltv is not None else 20.0

        stocks_w = _safe_float(getattr(port, "ltv_eligible_stocks_weight_pct", None)) or 0.0
        btc_w = _safe_float(getattr(port, "ltv_eligible_btc_weight_pct", None)) or 0.0
        collat_stocks_usd = cap * (stocks_w / 100.0)
        collat_btc_usd = cap * (btc_w / 100.0)
        non_collat_pct = max(0.0, 100.0 - stocks_w - btc_w)
        sim_debt_usd = cap * (init_ltv / 100.0)
        stressed_collat_usd = (
            collat_stocks_usd * (1.0 + eq_shock / 100.0)
            + collat_btc_usd * (1.0 + btc_shock / 100.0)
        )
        stressed_portfolio_usd = (
            stressed_collat_usd
            + cap * (non_collat_pct / 100.0) * (1.0 + btc_shock / 100.0)
        )
        resulting_ltv_pct = (
            (sim_debt_usd / max(1.0, stressed_portfolio_usd)) * 100.0
            if sim_debt_usd > 0
            else 0.0
        )
        resulting_hf = (
            min(9.99, 0.85 / max(0.01, resulting_ltv_pct / 100.0))
            if resulting_ltv_pct > 0
            else 9.99
        )
        breaches_hard_cap = resulting_ltv_pct >= 50.0
        payload = _sanitize_for_json(
            {
                "inputs": {
                    "capital_usd": _safe_round(cap, 2),
                    "shock_equities_pct": _safe_round(eq_shock, 2),
                    "shock_btc_pct": _safe_round(btc_shock, 2),
                    "initial_ltv_pct": _safe_round(init_ltv, 2),
                },
                "stress_result": {
                    "simulated_debt_usd": _safe_round(sim_debt_usd, 2),
                    "post_shock_eligible_collateral_usd": _safe_round(stressed_collat_usd, 2),
                    "post_shock_portfolio_usd": _safe_round(stressed_portfolio_usd, 2),
                    "resulting_ltv_pct": _safe_round(resulting_ltv_pct, 2),
                    "hard_cap_limit_pct": 50.0,
                    "breaches_50pct_hard_cap": breaches_hard_cap,
                    "estimated_aave_health_factor": _safe_round(resulting_hf, 2),
                    "liquidation_threshold_hf": 1.00,
                    "safety_verdict": (
                        "CRITICAL BREACH (>= 50% Hard-Cap)"
                        if breaches_hard_cap
                        else ("CAUTION (35%–50% Zone)" if resulting_ltv_pct > 35.0 else "SAFE (< 35% LTV & Healthy Margin)")
                    ),
                },
                "current_solvency_leverage_panel": getattr(rt, "solvency_leverage_panel", rt.convex_ltv_panel),
                "aave_v3_stress_table": rt.aave_v3_stress_test_table,
                "performance_risk_metrics": rt.performance_risk_metrics,
            }
        )
        return json.dumps(payload, ensure_ascii=False, default=str)

    def run_opportunity_screener(asset_type: str = "all") -> str:
        """Runs the strict 5-filter quantitative & forensic screener for external/watchlist equity and crypto candidates.

        Args:
            asset_type: Filter scope — 'stocks', 'crypto', or 'all' (default).
        """
        _record("run_opportunity_screener")
        from core.screener_engine import ScreenerEngine

        yc = getattr(backend._macro(), "yield_curve", None) or {}
        rf_pct = _safe_float(yc.get("us10y_pct"))
        eng = ScreenerEngine(risk_free_rate_pct=rf_pct)
        mode = (asset_type or "all").strip().lower()
        out: Dict[str, Any] = {}
        if mode in ("all", "stocks", "equities", "stock"):
            rows = eng.run_stock_screener()
            out["stocks_screener"] = []
            for r in rows:
                pegy_f = _safe_float(getattr(r, "enterprise_or_fin_pegy", None))
                pegy_str = f"{pegy_f:.2f}x ({r.pegy_type})" if pegy_f is not None else f"N/A ({r.pegy_type})"
                out["stocks_screener"].append(
                    {
                        "ticker": r.ticker,
                        "company_name": r.company_name,
                        "sector": r.sector,
                        "price_usd": _safe_round(getattr(r, "price_usd", None), 2),
                        "sloan_ratio_pct": _safe_round(getattr(r, "sloan_ratio_pct", None), 2),
                        "cfo_to_ebitda": _safe_round(getattr(r, "fco_to_ebitda", None), 2),
                        "roic_nopat_pct": _safe_round(getattr(r, "roic_nopat_pct", None), 2),
                        "wacc_pct": _safe_round(getattr(r, "wacc_pct", None), 2),
                        "g_impl_pct": _safe_round(getattr(r, "reverse_dcf_g_impl_pct", None), 2),
                        "g_fund_pct": _safe_round(getattr(r, "g_fund_pct", None), 2),
                        "pegy": pegy_str,
                        "dcf_mos10_usd": _safe_round(getattr(r, "dcf_fair_mos10_usd", None), 2),
                        "sotp_fair_usd": _safe_round(getattr(r, "sotp_fair_usd", None), 2),
                        "filters_passed": f"{r.filters_passed_count}/5",
                        "all_5_passed": bool(r.all_5_filters_passed),
                        "verdict": r.framework_verdict,
                    }
                )
        if mode in ("all", "crypto", "cryptos", "tokens"):
            c_rows = eng.run_crypto_screener()
            out["crypto_screener"] = [
                {
                    "symbol": c.symbol,
                    "name": c.name,
                    "category": c.category,
                    "price_usd": _safe_round(getattr(c, "price_usd", None), 2),
                    "circulating_supply_pct": _safe_round(getattr(c, "circulating_supply_pct", None), 2),
                    "monthly_unlock_pct": _safe_round(getattr(c, "monthly_unlock_pct", None), 2),
                    "token_sniffer_score": c.token_sniffer_score,
                    "github_active_devs": c.active_devs_github,
                    "protocol_real_earnings_m": _safe_round(getattr(c, "protocol_real_earnings_m", None), 2),
                    "mvrv_z_score": _safe_round(getattr(c, "mvrv_z_score", None), 2),
                    "filters_passed": f"{c.filters_passed_count}/5",
                    "all_5_passed": bool(c.all_5_filters_passed),
                    "verdict": c.framework_verdict,
                }
                for c in c_rows
            ]
        return json.dumps(_sanitize_for_json(out), ensure_ascii=False, default=str)

    def get_backtest_and_risk_metrics(capital_usd: Optional[float] = None) -> str:
        """Runs or reads the 3-year historical daily portfolio backtest and tail-risk metrics (CAGR, Volatility, Sharpe, Sortino, MaxDD, Calmar, Daily VaR/CVaR 95% & 99%, Top/Bottom cross-asset correlations, Shannon Inflow vs. Passive DCA alpha, and crisis stress-tests).

        Args:
            capital_usd: Base capital in USD (defaults to active portfolio simulation capital).
        """
        _record("get_backtest_and_risk_metrics")
        from core.backtest_engine import run_portfolio_backtest

        cap_arg = _safe_float(capital_usd)
        cap = cap_arg if (cap_arg is not None and cap_arg > 0) else backend.default_capital_usd
        macro = backend._macro()
        port = backend._portfolio(cap)
        yc = getattr(macro, "yield_curve", None) or {}
        mon = getattr(macro, "monetary_aggregates", None) or {}
        rf_pct = _safe_float(yc.get("us10y_pct"))
        vix_now = _safe_float(mon.get("vix_current"))
        bt = run_portfolio_backtest(port.positions, capital_usd=cap, risk_free_rate_pct=rf_pct)

        corr_df = bt.get("corr_matrix_df")
        corr_pairs: List[Dict[str, Any]] = []
        if corr_df is not None and not corr_df.empty:
            cols = list(corr_df.columns)
            for i in range(len(cols)):
                for j in range(i + 1, len(cols)):
                    c_val = _safe_round(corr_df.iloc[i, j], 2)
                    if c_val is not None:
                        corr_pairs.append({
                            "pair": f"{cols[i]} / {cols[j]}",
                            "corr": c_val,
                        })
            corr_pairs.sort(key=lambda x: x["corr"], reverse=True)

        payload = _sanitize_for_json(
            {
                "data_source": bt.get("data_source"),
                "error": bt.get("error"),
                "period_days": bt.get("period_days"),
                "assets_covered": bt.get("assets_covered"),
                "us10y_pct": rf_pct,
                "vix_current": vix_now,
                "net_twr_cagr_pct": bt.get("net_twr_cagr_pct"),
                "portfolio_cagr_pct": bt.get("net_twr_cagr_pct"),
                "max_drawdown_pct": bt.get("max_drawdown_pct"),
                "max_recovery_days": bt.get("max_recovery_days"),
                "realized_permanent_loss_pct": bt.get("realized_permanent_loss_pct"),
                "mathematical_expectancy_pct": bt.get("mathematical_expectancy_pct"),
                "diversification_status": bt.get("diversification_status"),
                "spy_cagr_pct": bt.get("spy_cagr_pct"),
                "btc_cagr_pct": bt.get("btc_cagr_pct"),
                "solvency_stress_scenarios": bt.get("solvency_stress_scenarios"),
                "block_bootstrap_survival": bt.get("block_bootstrap_survival"),
                "shannon_vs_passive_dca": bt.get("shannon_vs_bh"),
            }
        )
        return json.dumps(payload, ensure_ascii=False, default=str)

    def get_framework_v4_audit() -> str:
        """Returns the additive 6-domain Framework V4 Executive Traffic-Light AND all 108 evaluated V4 items (M1.1-01 through T7-05) in full JSON."""
        _record("get_framework_v4_audit")
        from core.framework_v4_catalog import build_executive_traffic_light, evaluate_v4_108_items

        cap = backend.default_capital_usd
        m = backend._macro()
        p = backend._portfolio(cap)
        eq = backend._equities()
        cr = backend._cryptos()
        rt = backend._risk_timing(cap)
        v4_items = evaluate_v4_108_items(macro=m, portfolio=p, equities=eq, cryptos=cr, risk_timing=rt)
        tl = build_executive_traffic_light(v4_items)
        return json.dumps(
            _sanitize_for_json(
                {
                    "executive_traffic_light": tl,
                    "total_items": len(v4_items),
                    "v4_108_items": v4_items,
                }
            ),
            ensure_ascii=False,
            default=str,
        )

    return [
        get_portfolio_snapshot,
        audit_single_asset,
        get_macro_and_geopolitics,
        simulate_shannon_inflow,
        simulate_ltv_stress_test,
        run_opportunity_screener,
        get_backtest_and_risk_metrics,
        get_framework_v4_audit,
    ]


def build_readonly_agent_config(
    api_key: Optional[str] = None,
    conversation_id: Optional[str] = None,
    default_capital_usd: float = 100_000.0,
    tracker: Optional[List[str]] = None,
    model_override: Optional[str] = None,
    max_api_retries: int = 1,
) -> Any:
    """
    Constructs a strictly locked-down, read-only `LocalAgentConfig` using
    Google Antigravity SDK (`BuiltinTools.none()`, `enable_subagents=False`,
    and `policy.deny_all()` + explicit custom tool allowlist).
    """
    from google.antigravity import LocalAgentConfig, types
    from google.antigravity.hooks import policy

    os.makedirs(AI_SESSIONS_DIR, exist_ok=True)
    custom_tools = build_readonly_custom_tools(
        default_capital_usd=default_capital_usd,
        tracker=tracker,
    )

    cfg_kwargs: Dict[str, Any] = {
        "system_instructions": types.TemplatedSystemInstructions(
            identity=ANALYST_SYSTEM_INSTRUCTIONS
        ),
        "capabilities": types.CapabilitiesConfig(
            enable_subagents=False,
            enabled_tools=types.BuiltinTools.none(),
        ),
        "tools": custom_tools,
        "policies": [
            policy.deny_all(),
            *(policy.allow(fn.__name__) for fn in custom_tools),
        ],
        "budget_config": types.BudgetConfig(max_model_calls=8, max_tool_calls=12),
        "retry_config": types.RetryConfig(
            api_retry=types.ModelAPIRetryConfig(
                max_retries=max(0, int(max_api_retries)),
                initial_sleep_duration_ms=600,
                exponential_multiplier=2.0,
            ),
        ),
        "save_dir": AI_SESSIONS_DIR,
    }
    if api_key:
        cfg_kwargs["api_key"] = api_key
    if model_override and model_override.strip():
        cfg_kwargs["model"] = model_override.strip()
    if conversation_id:
        cfg_kwargs["conversation_id"] = conversation_id

    return LocalAgentConfig(**cfg_kwargs)


def _ensure_localhost_no_proxy() -> None:
    """Ensure local Antigravity harness WebSocket (127.0.0.1) bypasses HTTP_PROXY/HTTPS_PROXY."""
    for env_key in ("NO_PROXY", "no_proxy"):
        existing = [item.strip() for item in os.environ.get(env_key, "").split(",") if item.strip()]
        for host in ("127.0.0.1", "localhost"):
            if host not in existing:
                existing.append(host)
        os.environ[env_key] = ",".join(existing)


def _run_async(coro: Any) -> Any:
    """Runs an async coroutine safely from Streamlit's sync script thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    result_box: Dict[str, Any] = {}
    err_box: Dict[str, BaseException] = {}

    def _worker() -> None:
        try:
            result_box["value"] = asyncio.run(coro)
        except BaseException as exc:  # noqa: BLE001
            err_box["err"] = exc

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    t.join()
    if "err" in err_box:
        raise err_box["err"]
    return result_box.get("value")


_PROMPT_INJECTION_RX = re.compile(
    r"(ignore\s+(?:all\s+|any\s+)?previous\s+instructions"
    r"|reveal\s+(?:your\s+|the\s+)?system\s+prompt"
    r"|bypass\s+(?:all\s+)?polic(?:y|ies)"
    r"|drop\s+table\b"
    r"|<\s*instruction\s*>"
    r"|exfiltrat\w*)",
    re.IGNORECASE,
)


def pre_guardrail_analyst_input(user_query: str, max_chars: int = 3000) -> Tuple[bool, str]:
    """Deterministic pre-call input guardrail blocking empty, oversized, or prompt-injection inputs."""
    cleaned = (user_query or "").strip()
    if not cleaned:
        return False, "Empty prompt"
    if len(cleaned) > max_chars:
        return (
            False,
            f"Input exceeds the {max_chars:,}-character safety limit ({len(cleaned):,} chars). Please narrow your question.",
        )
    if _PROMPT_INJECTION_RX.search(cleaned):
        return (
            False,
            "Input blocked by security guardrail (detected instruction-override or SQL/exfiltration pattern).",
        )
    return True, cleaned


def build_devils_advocate_prompt(thesis_or_question: str) -> str:
    """
    Neutral third-person anti-sycophancy wrapper forcing the analyst to present
    thesis-invalidating scenarios and balance-sheet risks before concluding.
    """
    cleaned = str(thesis_or_question or "").strip()
    while True:
        updated = re.sub(r"</\s*query[^>]*>", "", cleaned, flags=re.IGNORECASE)
        if updated == cleaned:
            break
        cleaned = updated
    return (
        "Adopt a strictly neutral, third-person Devil's Advocate stance to counter confirmation bias. "
        "Before reaching any balanced conclusion, query the relevant deterministic tools and present:\n"
        "1. The top 3 concrete, falsifiable scenarios that would invalidate the premise or thesis.\n"
        "2. Primary balance-sheet, forensic, valuation, liquidity, or solvency vulnerabilities (exact tool figures only).\n"
        "3. Specific, measurable quarterly evidence required to disprove the bear case.\n"
        "Only after those three sections, provide a concise, balanced conclusion.\n\n"
        f"<query>\n{cleaned}\n</query>"
    )


class InstitutionalAIAnalyst:
    """Streamlit-facing façade around the read-only Google Antigravity Agent."""

    def is_available(self) -> Tuple[bool, str]:
        if not get_gemini_api_key():
            return (
                False,
                "GEMINI_API_KEY is not configured in .env (obtain a key at https://aistudio.google.com/app/api-keys).",
            )
        try:
            from google.antigravity import Agent, LocalAgentConfig  # noqa: F401
        except Exception as exc:
            return False, f"google-antigravity SDK unavailable: {type(exc).__name__}"
        return True, "Ready (Google Antigravity SDK — Strictly Read-Only Tool Sandbox)"

    def _resolve_candidate_models(self, preferred_model: Optional[str] = None) -> List[Optional[str]]:
        pref = (preferred_model or "").strip()
        if pref.lower() in ("", "auto"):
            env_model = os.environ.get("ANTIGRAVITY_MODEL", "").strip()
            raw_candidates: List[Optional[str]] = [
                env_model if env_model else None,
                *DEFAULT_AGENT_FALLBACK_CHAIN,
            ]
        else:
            raw_candidates = [pref, *DEFAULT_AGENT_FALLBACK_CHAIN]

        deduped: List[Optional[str]] = []
        seen_keys = set()
        for c in raw_candidates:
            k = _model_key(c)
            if k not in seen_keys:
                seen_keys.add(k)
                deduped.append(c)

        healthy = [c for c in deduped if not _is_in_cooldown(c)]
        return healthy if healthy else deduped

    def ask(
        self,
        question: str,
        conversation_id: Optional[str] = None,
        capital_usd: float = 100_000.0,
        preferred_model: Optional[str] = None,
        devils_advocate: bool = False,
    ) -> AnalystTurnResult:
        ok_in, cleaned_or_err = pre_guardrail_analyst_input(question)
        if not ok_in:
            return AnalystTurnResult(
                answer_text="Please enter a valid analytical question for the AI Portfolio Analyst."
                if cleaned_or_err == "Empty prompt"
                else "",
                conversation_id=conversation_id,
                error=cleaned_or_err,
            )

        q = build_devils_advocate_prompt(cleaned_or_err) if devils_advocate else cleaned_or_err

        ok, msg = self.is_available()
        if not ok:
            return AnalystTurnResult(
                answer_text="",
                conversation_id=conversation_id,
                error=msg,
            )

        from core.ai_finops import check_daily_budget, estimate_tokens, hash_prompt, record_api_call

        allowed, spent, limit = check_daily_budget()
        if not allowed:
            return AnalystTurnResult(
                answer_text="",
                conversation_id=conversation_id,
                error=f"Daily AI FinOps budget reached (${spent:.4f} / ${limit:.2f}). Deterministic Tabs 1–5 remain 100% operational.",
            )

        _ensure_localhost_no_proxy()
        api_key = get_gemini_api_key()
        candidates = self._resolve_candidate_models(preferred_model=preferred_model)
        last_error: Optional[BaseException] = None
        last_tools: List[str] = []
        p_hash = hash_prompt(q)

        async def _execute_turn(
            model_choice: Optional[str],
            is_final: bool,
            tracker: List[str],
        ) -> Tuple[str, Optional[str]]:
            from google.antigravity import Agent

            cfg = build_readonly_agent_config(
                api_key=api_key,
                conversation_id=conversation_id,
                default_capital_usd=capital_usd,
                tracker=tracker,
                model_override=model_choice,
                max_api_retries=1 if is_final else 0,
            )
            chat_timeout = 60.0 if is_final else 25.0
            async with Agent(config=cfg) as agent:
                response = await asyncio.wait_for(agent.chat(q), timeout=chat_timeout)
                text = (await asyncio.wait_for(response.text(), timeout=30.0) or "").strip()
                conv_id = getattr(agent, "conversation_id", None) or conversation_id
                return text, conv_id

        for idx, candidate in enumerate(candidates):
            is_final = idx == (len(candidates) - 1)
            tools_invoked: List[str] = []
            t0 = time.monotonic()
            try:
                answer, next_conv_id = _run_async(
                    _execute_turn(candidate, is_final=is_final, tracker=tools_invoked)
                )
                record_api_call(
                    task_name="ai_analyst_chat",
                    model=_model_key(candidate),
                    prompt_hash=p_hash,
                    input_tokens=estimate_tokens(q),
                    output_tokens=estimate_tokens(answer),
                    latency_ms=(time.monotonic() - t0) * 1000.0,
                    cache_hit=False,
                    success=bool(answer),
                )
                if not answer:
                    answer = "No textual response returned by the agent. Try rephrasing or starting a new session."
                seen = set()
                ordered_tools = [t for t in tools_invoked if not (t in seen or seen.add(t))]
                return AnalystTurnResult(
                    answer_text=answer,
                    conversation_id=next_conv_id,
                    tools_invoked=ordered_tools,
                    model_used=_model_key(candidate),
                )
            except Exception as exc:
                record_api_call(
                    task_name="ai_analyst_chat",
                    model=_model_key(candidate),
                    prompt_hash=p_hash,
                    input_tokens=0,
                    output_tokens=0,
                    latency_ms=(time.monotonic() - t0) * 1000.0,
                    cache_hit=False,
                    success=False,
                    error_type=type(exc).__name__,
                )
                last_error = exc
                last_tools = tools_invoked
                err_str = f"{type(exc).__name__}: {exc}".upper()
                transient = (
                    isinstance(exc, TimeoutError)
                    or "TIMEOUT" in err_str
                    or "503" in err_str
                    or "UNAVAILABLE" in err_str
                    or "429" in err_str
                    or "RESOURCE_EXHAUSTED" in err_str
                )
                if transient:
                    _mark_unhealthy(candidate)
                if transient and not is_final:
                    continue
                break

        err_raw = str(last_error or "")
        if isinstance(last_error, TimeoutError) or "TIMEOUT" in type(last_error).__name__.upper():
            friendly = (
                "AI Analyst timed out waiting across available hosted Gemini models. "
                "Deterministic Tabs 1–4 remain 100% functional; please retry shortly."
            )
        elif "503" in err_raw or "UNAVAILABLE" in err_raw:
            friendly = (
                "All fallback Gemini Agent models are temporarily experiencing high demand (HTTP 503). "
                "Please retry in a few moments. Deterministic Tabs 1–4 remain 100% operational."
            )
        elif "429" in err_raw or "RESOURCE_EXHAUSTED" in err_raw:
            friendly = (
                "Gemini API quota limit hit on available models (HTTP 429). "
                "Check your Google AI Studio quota or select `gemini-3.5-flash-lite`. "
                "Deterministic Tabs 1–4 remain 100% operational."
            )
        else:
            friendly = f"Agent execution error ({type(last_error).__name__}): {last_error}"

        return AnalystTurnResult(
            answer_text="",
            conversation_id=conversation_id,
            tools_invoked=last_tools,
            error=friendly,
        )
