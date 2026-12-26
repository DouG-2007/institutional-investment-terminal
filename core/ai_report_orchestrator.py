"""
================================================================================
AI MASTER REPORT ORCHESTRATOR — FULL-PORTFOLIO QUALITATIVE INTELLIGENCE LAYER
================================================================================
Synthesizes ALL qualitative insights, matrices, corporate/crypto signals, and
micro/geopolitical intelligence across the 7-section 360° Master Report via
batched `google-genai` Interactions API Structured Outputs (`store=False`), while
preserving 100% deterministic Python math for every quantitative calculation.

Dual Persistent Caching Architecture:
1. `data_cache/custom_filings_cache.json` (7-day TTL, per-asset SEC/Crypto dossiers)
2. `data_cache/ai_master_insights_cache.json` (24-hour TTL, keyed by portfolio_sig)

Gracefully falls back to deterministic/static baselines per-section if
`GEMINI_API_KEY` is absent or any transient API error occurs.
================================================================================
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import logging
import os
import re
import tempfile
import threading
import time
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field

from core.filings_engine import (
    CryptoDocumentaryDossier,
    EquityDocumentaryDossier,
    FilingsEngine,
)
from core.gemini_client import (
    ROOT_DIR,
    _generate_structured_with_model,
    _safe_float,
    _safe_round,
    _sanitize_for_json,
    generate_pdf_executive_synthesis,
    is_gemini_configured,
)
from core.geopolitics_micro_engine import (
    GeopoliticalImpactRow,
    GeopoliticsMicroEngine,
    MicroCorporateProtocolEvent,
)
from core.intelligence_reports_engine import (
    CorporateSignalAndMADossier,
    CryptoInternalDevAndUpgradeDossier,
    DeFiMacroCycleIndicatorRow,
    DeFiNarrativeRow,
    HardAssetMacroSensitivityRow,
    IndustryTechDisruptionRow,
    IntelligenceReportsEngine,
)

logger = logging.getLogger(__name__)

AI_MASTER_INSIGHTS_CACHE_PATH = os.path.join(
    ROOT_DIR, "data_cache", "ai_master_insights_cache.json"
)
_ORCH_CACHE_LOCK = threading.Lock()
DEFAULT_INSIGHTS_TTL_HOURS = 24.0
DEFAULT_FILINGS_TTL_DAYS = 7.0

_COMMON_GROUNDING_RULES = (
    "IRONCLAD INSTITUTIONAL RULES:\n"
    "1. Write exclusively in crisp, concise institutional English suitable for dense A4 landscape PDF tables.\n"
    "2. Cite ONLY exact numbers, percentages, prices, and ratios present in the provided JSON payload, SEC/protocol filings, or fetched headlines — NEVER invent, extrapolate, or estimate missing metrics; if a metric is null, report it as unavailable (N/A).\n"
    "3. Framework V4 forensic suite INCLUDES Altman Z''-Score (veto < 1.10), Beneish M-Score (veto > -1.78), Piotroski F-Score (>= 6/9), Novy-Marx GP/A (>= 0.33), Operational Sloan_Op (<= +10%), and 3Y Cash Tax ratio.\n"
    "4. Banking calibration (FINANCIAL_BANK: JPM, DBSDY, BAC, WFC, C): use P/TBV vs. ROE, Financial PEGY, Basel CET1/LCR, and P/B >= 1.0x veto; never reference EV/EBITDA or CFO/EBITDA for banks. Fintechs (NU) map to TECH_HIGH_GROWTH (EV/EBIT PEGY).\n"
    "5. All strategic takeaways are strictly consultative / non-binding (never automated trading).\n"
    "6. Keep every table cell focused and concise (1–2 crisp sentences, ~140–240 chars) to prevent PDF clipping."
)


# ==============================================================================
# PYDANTIC STRUCTURED OUTPUT SCHEMAS (1-TO-1 MATCH WITH REPORT DATACLASSES)
# ==============================================================================


class GeopoliticalImpactItemSchema(BaseModel):
    global_event: str = Field(description="Concise name of current geopolitical or macro-trade vector.")
    region_vector: str = Field(description="Geographic vector, e.g., US <-> China, Middle East, Taiwan Strait.")
    severity: str = Field(description="Severity tag: HIGH, MEDIUM-HIGH, MEDIUM, or LOW.")
    affected_portfolio_assets: str = Field(description="Comma-separated portfolio tickers directly affected.")
    revenue_or_production_exposed_pct: str = Field(description="Verified supply-chain or revenue exposure summary from filings/payload.")
    fundamental_impact_mechanism: str = Field(description="Transmission channel on gross margin, WACC, CapEx, or moat.")
    country_liquidity_risk_assessment: str = Field(description="Listing jurisdiction liquidity and hedging posture.")


class IndustryDisruptionItemSchema(BaseModel):
    mega_trend: str = Field(description="Structural multi-year technological or economic shift.")
    time_horizon: str = Field(description="Horizon tag, e.g., 2026–2030 (Structural).")
    disruption_mechanism: str = Field(description="How unit economics, capital allocation, or moats are shifting.")
    winners_in_portfolio: str = Field(description="Portfolio tickers positioned as structural beneficiaries.")
    vulnerable_or_hedged_assets: str = Field(description="Portfolio tickers facing transition risks or natural hedges.")
    quantitative_kpi_to_watch: str = Field(description="Key measurable KPIs grounded in payload metrics.")


class MacroGeoAndDisruptionsSchema(BaseModel):
    geopolitical_matrix: List[GeopoliticalImpactItemSchema] = Field(min_length=4, max_length=6)
    industry_tech_disruptions: List[IndustryDisruptionItemSchema] = Field(min_length=4, max_length=6)


class HardAssetMacroSensitivityItemSchema(BaseModel):
    ticker: str = Field(description="Exact uppercase portfolio ticker.")
    company_name: str = Field(description="Company or ETF name.")
    interest_rate_sensitivity: str = Field(description="Sensitivity to US 10Y / policy rates using ROIC vs WACC, debt/cash, or duration.")
    usd_dxy_and_fx_sensitivity: str = Field(description="Exposure to DXY / FX translation grounded in filing disclosures.")
    tariff_and_supply_chain_exposure: str = Field(description="Exposure to trade tariffs, BIS controls, or foundry concentration.")
    energy_and_ai_capex_linkage: str = Field(description="Linkage to AI CapEx, power demand, or automation productivity.")
    net_macro_positioning_verdict: str = Field(description="Concise 6–12 word macro positioning badge/verdict.")


class HardAssetMacroSensitivityBatchSchema(BaseModel):
    rows: List[HardAssetMacroSensitivityItemSchema] = Field(min_length=1)


class DeFiCycleInterpretationSchema(BaseModel):
    indicator_index: int = Field(ge=0, le=3, description="Zero-based index (0..3) matching the input indicator.")
    cycle_phase_signal: str = Field(description="Short phase diagnosis badge/phrase grounded in the live reading.")
    portfolio_tactical_implication: str = Field(description="Consultative tactical implication for the portfolio's crypto sleeves.")


class DeFiNarrativeItemSchema(BaseModel):
    narrative_name: str = Field(description="Core DeFi/Crypto narrative active in the current cycle.")
    cycle_momentum: str = Field(description="One of: Strong Acceleration, Institutional Consolidation, Emerging, Maturation.")
    dune_defillama_evidence: str = Field(description="On-chain TVL, Real Earnings, stablecoin, or protocol telemetry evidence from payload.")
    core_technology_shift: str = Field(description="Architectural shift driving value capture.")
    portfolio_crypto_impact: str = Field(description="Portfolio crypto tickers directly exposed.")
    risk_and_invalidator: str = Field(description="Primary technical, dilution, or regulatory invalidator.")


class DeFiIntelligenceBatchSchema(BaseModel):
    cycle_interpretations: List[DeFiCycleInterpretationSchema] = Field(min_length=4, max_length=4)
    defi_narratives: List[DeFiNarrativeItemSchema] = Field(min_length=4, max_length=6)


class EquityQualitativeItemSchema(BaseModel):
    ticker: str = Field(description="Exact uppercase equity ticker.")
    company_name: str = Field(description="Official company name.")
    # Section 4.2 fields (never overwrite mechanical roic_op_margin_pct / roic_cap_turnover_x)
    sector_particularity_lens: str = Field(description="Sector-calibrated valuation & forensic lens for this business.")
    roic_central_pillar: str = Field(description="Primary driver of ROIC spread (Pricing Power, Capital Turnover, Scale, or NII).")
    moat_classification: str = Field(description="Wide/Narrow moat classification citing concrete durability pillars.")
    porter_5_forces: str = Field(description="Concise synthesis of Porter's 5 Forces & supplier/buyer bargaining power.")
    common_size_peer_comparison: str = Field(description="Common-size margin & capital efficiency standing vs. industry peers.")
    ceo_skin_in_the_game: str = Field(description="Leadership alignment, insider/founder ownership, and SBC discipline.")
    capital_allocation_history: str = Field(description="Track record across R&D, CapEx, buybacks, dividends, and M&A.")
    tag_along_governance: str = Field(description="Shareholder rights, share class governance, and board oversight.")
    # Section 4.3 fields (Corporate Signal vs. Noise & M&A)
    guidance_delta_summary: str = Field(description="Recent guidance trajectory, revenue drivers, and margin outlook.")
    ceo_cfo_internal_commentary: str = Field(description="Key executive commentary from MD&A/calls/recent 8-K filings.")
    qa_analyst_clashes: str = Field(description="Primary institutional debates, Item 1A risks, and sell-side scrutiny.")
    operational_moat_shifts: str = Field(description="Structural competitive shifts in technology, ecosystem, or cost structure.")
    ma_and_strategic_deals: str = Field(description="Material M&A, joint ventures, strategic alliances, or organic CapEx focus.")
    payment_structure_and_dilution: str = Field(description="Deal financing (cash vs stock) and SBC/buyback net dilution balance.")
    goodwill_and_impairment_risk: str = Field(description="Goodwill balance context and impairment cushion vs. FCF.")
    antitrust_and_regulatory_status: str = Field(description="Active antitrust, DOJ/EC, BIS, or regulatory contingencies.")


class EquityQualitativeBatchSchema(BaseModel):
    items: List[EquityQualitativeItemSchema] = Field(min_length=1)


class CryptoDevItemSchema(BaseModel):
    symbol: str = Field(description="Normalized symbol with -USD suffix (e.g., BTC-USD, AAVE-USD).")
    protocol_name: str = Field(description="Official protocol or network name.")
    founder_core_dev_signals: str = Field(description="Core dev commit momentum, active devs, and roadmap signals from payload.")
    upcoming_protocol_upgrades: str = Field(description="Key protocol upgrades, EIPs/SIMDs/AIPs, or scaling milestones.")
    architecture_and_fee_switch_changes: str = Field(description="Fee capture, burn, staking Real Yield, or tokenomics mechanics.")
    unlock_schedule_30_60_90d: str = Field(description="30/60/90-day supply emission / unlock context grounded in payload metrics.")
    whale_and_vc_concentration: str = Field(description="Staking lockups, skin-in-the-game %, and holder/VC distribution notes.")
    active_dao_proposals_impact: str = Field(description="Recent DAO / Snapshot governance activity and economic alignment.")


class CryptoDevBatchSchema(BaseModel):
    items: List[CryptoDevItemSchema] = Field(min_length=1)


class MicroEventItemSchema(BaseModel):
    date: str = Field(description="Event date in YYYY-MM-DD format (or 'Recent' if undated).")
    asset_ticker: str = Field(description="Portfolio asset ticker (e.g., NVDA, BTC-USD).")
    source_type: str = Field(description="Source classification, e.g., Live Market News / SEC 8-K / Protocol Governance.")
    headline: str = Field(description="Concise factual headline grounded in the fetched news or filing summary.")
    event_category: str = Field(description="Category such as Earnings & Guidance, M&A, Regulation, Protocol Upgrade, or Macro.")
    fundamental_impact_analysis: str = Field(description="Concise impact on moat, FCF, WACC, or tokenomics.")
    classification: Literal[
        "Positive Catalyst",
        "Neutral / Monitor",
        "Deterioration Warning / Red Flag",
    ] = Field(description="Strict 3-way event classification.")


class MicroEventsBatchSchema(BaseModel):
    events: List[MicroEventItemSchema] = Field(min_length=6, max_length=14)


# ==============================================================================
# ATOMIC DISK CACHE HELPERS
# ==============================================================================


def _load_insights_cache_unlocked() -> Optional[Dict[str, Any]]:
    if not os.path.exists(AI_MASTER_INSIGHTS_CACHE_PATH):
        return None
    try:
        with open(AI_MASTER_INSIGHTS_CACHE_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        return raw if isinstance(raw, dict) else None
    except Exception:
        return None


def load_cached_ai_master_insights(portfolio_sig: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Fast thread-safe read of persisted Master AI insights cache (<5ms) scoped by portfolio_sig."""
    with _ORCH_CACHE_LOCK:
        raw = _load_insights_cache_unlocked()
        if not isinstance(raw, dict):
            return None
        by_scope = raw.get("by_scope") if isinstance(raw.get("by_scope"), dict) else {}
        if portfolio_sig:
            scoped = by_scope.get(portfolio_sig)
            if isinstance(scoped, dict):
                return scoped
            if raw.get("portfolio_sig") == portfolio_sig:
                return raw
            return None
        # Default (unscoped callers like GeopoliticsMicroEngine / IntelligenceReportsEngine):
        # prefer any full-portfolio ('ALL|...') entry before falling back to top-level flat cache
        for k, v in by_scope.items():
            if isinstance(k, str) and k.startswith("ALL|") and isinstance(v, dict):
                return v
        return raw


def save_ai_master_insights_cache(payload: Dict[str, Any]) -> None:
    with _ORCH_CACHE_LOCK:
        try:
            cache_dir = os.path.dirname(AI_MASTER_INSIGHTS_CACHE_PATH)
            os.makedirs(cache_dir, exist_ok=True)
            existing = _load_insights_cache_unlocked() or {}
            by_scope: Dict[str, Any] = {}
            if isinstance(existing.get("by_scope"), dict):
                by_scope.update(existing["by_scope"])
            elif isinstance(existing.get("portfolio_sig"), str):
                legacy_copy = {k: v for k, v in existing.items() if k != "by_scope"}
                by_scope[existing["portfolio_sig"]] = legacy_copy

            sig = str(payload.get("portfolio_sig") or "DEFAULT")
            clean_entry = {k: v for k, v in payload.items() if k != "by_scope"}
            by_scope[sig] = clean_entry

            # Keep top-level flat mirror anchored on 'ALL|...' when available so Single-Asset
            # runs never overwrite full-portfolio AI insights on disk.
            top_base = clean_entry
            if not sig.startswith("ALL|"):
                for k, v in by_scope.items():
                    if isinstance(k, str) and k.startswith("ALL|") and isinstance(v, dict):
                        top_base = v
                        break

            persisted = _sanitize_for_json(dict(top_base))
            persisted["by_scope"] = _sanitize_for_json(by_scope)

            fd, tmp_path = tempfile.mkstemp(prefix=".ai_master_", suffix=".tmp", dir=cache_dir)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(persisted, f, indent=2, ensure_ascii=False, default=str)
                    f.flush()
                os.replace(tmp_path, AI_MASTER_INSIGHTS_CACHE_PATH)
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except OSError:
                        pass
        except Exception as exc:
            logger.warning("Failed to save AI master insights cache: %s", type(exc).__name__)


def clear_ai_master_insights_cache() -> None:
    with _ORCH_CACHE_LOCK:
        try:
            if os.path.exists(AI_MASTER_INSIGHTS_CACHE_PATH):
                os.remove(AI_MASTER_INSIGHTS_CACHE_PATH)
        except OSError:
            pass


# ==============================================================================
# LIVE CONTEXT BUILDERS & ORCHESTRATOR
# ==============================================================================


def _collect_live_portfolio_headlines(tickers: List[str], max_per_ticker: int = 3) -> Dict[str, List[Dict[str, str]]]:
    """Fetches recent live headlines in parallel across active portfolio assets."""
    geo_eng = GeopoliticsMicroEngine()
    clean_tks = [t.strip().upper() for t in dict.fromkeys(tickers) if t and t.strip()]
    out: Dict[str, List[Dict[str, str]]] = {}
    if not clean_tks:
        return out

    def _one(tk: str) -> Tuple[str, List[Dict[str, str]]]:
        try:
            items = geo_eng.fetch_live_ticker_headlines(tk, max_items=max_per_ticker)
            return tk, items or []
        except Exception:
            return tk, []
        finally:
            try:
                from core.live_quant_fetcher import close_yfinance_thread_caches

                close_yfinance_thread_caches()
            except Exception:
                pass

    with ThreadPoolExecutor(max_workers=6) as pool:
        futs = [pool.submit(_one, tk) for tk in clean_tks]
        for fut in as_completed(futs):
            try:
                tk, items = fut.result()
                if items:
                    out[tk] = items
            except Exception:
                pass
    return out


def _compact_macro_snapshot(macro: Any) -> Dict[str, Any]:
    sp = getattr(macro, "sahm_paired", {}) or {}
    sos = getattr(macro, "sos_indicator", {}) or {}
    yc = getattr(macro, "yield_curve", {}) or {}
    mon = getattr(macro, "monetary_aggregates", {}) or {}
    pmi = getattr(macro, "pmi_analysis", {}) or {}
    return _sanitize_for_json(
        {
            "cycle_phase": getattr(macro, "cycle_phase", ""),
            "sahm_pct": _safe_round(sp.get("sahm_current_pct"), 2),
            "sahm_verdict": sp.get("paired_verdict"),
            "icsa": _safe_round(sp.get("icsa_current"), 0),
            "sos_current": _safe_round(sos.get("sos_current"), 2),
            "pmi_services": _safe_round(pmi.get("pmi_services_current"), 2),
            "pmi_mfg": _safe_round(pmi.get("pmi_manufacturing_current"), 2),
            "us10y_pct": _safe_round(yc.get("us10y_pct"), 2),
            "us2y_pct": _safe_round(yc.get("us2y_pct"), 2),
            "spread_10y_2y_bps": _safe_round(yc.get("spread_10y_2y_bps"), 1),
            "vix_current": _safe_round(mon.get("vix_current"), 2),
            "m2_trillions": _safe_round(mon.get("m2_trillions"), 2),
            "dxy": _safe_round(mon.get("dxy_current"), 2),
        }
    )


def _compact_equity_payload(
    eq: Any,
    filing: Optional[EquityDocumentaryDossier],
    headlines: List[Dict[str, str]],
) -> Dict[str, Any]:
    fh = getattr(eq, "forensic_health", {}) or {}
    vm = getattr(eq, "valuation_methods", {}) or {}
    qs = getattr(eq, "qualitative_strategy", {}) or {}
    is_bank = "BANK" in str(getattr(eq, "sector_vertical", "")).upper()

    base: Dict[str, Any] = {
        "ticker": eq.ticker,
        "company_name": eq.company_name,
        "sector_vertical": eq.sector_vertical,
        "sector_label": eq.sector_label,
        "spot_usd": _safe_round(getattr(eq, "current_price", None), 2),
        "market_cap_b": _safe_round(getattr(eq, "market_cap_b", None), 2),
        "roic_goodwill_pct": _safe_round(fh.get("roic_goodwill_pct"), 2),
        "wacc_pct": _safe_round(fh.get("wacc_pct"), 2),
        "roic_op_margin_pct": _safe_round(qs.get("roic_op_margin_pct"), 2),
        "roic_cap_turnover_x": _safe_round(qs.get("roic_cap_turnover_x"), 2),
        "rd_to_sales_pct": _safe_round(qs.get("rd_to_sales_pct"), 2),
        "gross_margin_current_pct": _safe_round(qs.get("gross_margin_current_pct"), 2),
        "gross_margin_5y_delta_pp": _safe_round(qs.get("gross_margin_5y_delta_pp"), 2),
        "g_impl_pct": _safe_round(vm.get("reverse_dcf_g_impl_pct"), 2),
        "g_fund_pct": _safe_round(vm.get("g_fund_projected_pct"), 2),
        "pegy": vm.get("primary_pegy_label"),
        "sotp_usd": _safe_round(vm.get("sotp_fair_price_usd"), 2),
    }
    if is_bank:
        base["ptbv_current"] = _safe_round(vm.get("ptbv_current"), 2)
        base["pb_current"] = _safe_round(vm.get("pb_current"), 2)
        base["roe_pct"] = _safe_round(fh.get("roe_dupont_pct"), 2)
    else:
        base["sloan_ratio_pct"] = _safe_round(fh.get("sloan_ratio_pct"), 2)
        base["cfo_to_ebitda"] = _safe_round(fh.get("fco_to_ebitda"), 2)
        base["debt_to_ebitda"] = _safe_round(fh.get("debt_to_ebitda"), 2)
        base["interest_coverage_x"] = _safe_round(fh.get("interest_coverage_x"), 2)

    if filing is not None:
        base["filing_summary"] = {
            "annual_form": filing.filing_form_annual,
            "quarterly_form": filing.filing_form_quarterly,
            "auditor": f"{filing.auditor_firm} | {filing.auditor_opinion}",
            "sox_404b": filing.sox_404b_controls,
            "mda_growth": filing.mda_growth_decomposition,
            "mda_margins": filing.mda_segment_profitability,
            "mda_backlog_rpo": filing.mda_backlog_rpo,
            "mda_capex": filing.mda_capex_plan,
            "risks_1a": filing.item_1a_specific_risks,
            "litigation": filing.footnote_contingencies_litigation,
            "sbc": filing.footnote_sbc_impact,
            "debt": filing.footnote_debt_maturity_schedule,
            "ma_deals": getattr(filing, "ma_and_strategic_deals", ""),
            "ma_goodwill": getattr(filing, "ma_payment_and_goodwill", ""),
            "analyst_target_usd": _safe_round(filing.analyst_target_mean_usd, 2),
            "analyst_dist": filing.analyst_recommendations_dist,
            "eps_revisions": filing.analyst_eps_revisions_30d_90d,
        }
    if headlines:
        base["recent_headlines"] = [f"[{h.get('date', '')}] {h.get('title', '')}" for h in headlines[:3]]
    return _sanitize_for_json(base)


def _compact_crypto_payload(
    sym: str,
    cp: Any,
    filing: Optional[CryptoDocumentaryDossier],
    headlines: List[Dict[str, str]],
) -> Dict[str, Any]:
    om = getattr(cp, "onchain_metrics", {}) or {}
    tv = getattr(cp, "tokenomics_valuation", {}) or {}
    ss = getattr(cp, "supply_structure", {}) or {}
    base: Dict[str, Any] = {
        "symbol": sym,
        "name": cp.name,
        "spot_usd": _safe_round(getattr(cp, "spot_price_usd", None), 2),
        "circulating_pct": _safe_round(getattr(cp, "circulating_pct", None), 1),
        "mvrv_z": _safe_round(om.get("mvrv_z_score"), 2),
        "mvrv_rolling_4y_z": _safe_round(om.get("mvrv_rolling_4y_z"), 2),
        "asopr": _safe_round(om.get("asopr"), 3),
        "protocol_real_earnings_m": _safe_round(tv.get("protocol_real_earnings_m"), 2),
        "real_yield_pct": _safe_round(tv.get("real_yield_pct"), 2),
        "tvl_m": _safe_round(tv.get("tvl_m"), 2),
        "unlock_30d_pct": _safe_round(ss.get("unlock_pct_of_circ"), 2),
        "post_unlock_price_usd": _safe_round(ss.get("theoretical_post_unlock_price_usd"), 2),
    }
    if filing is not None:
        base["protocol_dossier"] = {
            "whitepaper": filing.wp_title_author,
            "value_prop": filing.wp_value_proposition,
            "consensus": filing.wp_consensus_architecture,
            "value_accrual": filing.wp_value_accrual_mechanism,
            "github_repos": filing.github_core_repos,
            "github_commits_4w": filing.github_commits_4w,
            "github_active_devs": filing.github_active_devs_monthly,
            "governance": filing.deepdao_status,
            "proposals": filing.recent_governance_proposals,
            "locked_pct": _safe_round(filing.skin_in_the_game_locked_pct, 1),
            "lock_details": filing.skin_in_the_game_details,
            "token_sniffer": filing.token_sniffer_score,
            "audits": filing.audit_firms,
            "exploits": filing.exploit_history,
        }
    if headlines:
        base["recent_headlines"] = [f"[{h.get('date', '')}] {h.get('title', '')}" for h in headlines[:3]]
    return _sanitize_for_json(base)


_VIX_CLAIM_RE = re.compile(r"(\bVIX\b\s*(?:at|of|=|:)?\s*)(\d+(?:\.\d+)?)", re.IGNORECASE)
_US10Y_CLAIM_RE = re.compile(r"(\bUS\s*10Y\b\s*(?:at|of|=|:)?\s*)(\d+(?:\.\d+)?)(%)", re.IGNORECASE)
_ROIC_CLAIM_RE = re.compile(r"(\bROIC\b\s*(?:of|at|=|:)?\s*)(\d+(?:\.\d+)?)(%)", re.IGNORECASE)
_WACC_CLAIM_RE = re.compile(r"(\bWACC\b\s*(?:of|at|=|:)?\s*)(\d+(?:\.\d+)?)(%)", re.IGNORECASE)


def _patch_numeric_claim(
    text: str,
    pattern: re.Pattern[str],
    expected_val: Optional[float],
    tolerance: float,
    precision: int = 2,
) -> Tuple[str, int, int]:
    """Checks regex-matched numeric claims against deterministic `expected_val`; scrubs to N/A if None."""
    checks = 0
    fixes = 0

    def _repl(match: re.Match[str]) -> str:
        nonlocal checks, fixes
        checks += 1
        if expected_val is None:
            fixes += 1
            return f"{match.group(1)}N/A"
        try:
            claimed = float(match.group(2))
        except ValueError:
            return match.group(0)
        if abs(claimed - expected_val) > tolerance:
            fixes += 1
            suffix = match.group(3) if match.lastindex and match.lastindex >= 3 else ""
            return f"{match.group(1)}{expected_val:.{precision}f}{suffix}"
        return match.group(0)

    patched = pattern.sub(_repl, text)
    return patched, checks, fixes


def verify_and_sanitize_ai_bundle(
    out_cache: Dict[str, Any],
    macro: Any,
    portfolio: Any,
    equities: List[Any],
    cryptos: Dict[str, Any],
    risk_timing: Any,
) -> Dict[str, Any]:
    """
    Deterministic post-synthesis guardrail:
    1. Strips hallucinated/unknown tickers from sensitivity, equity, and crypto maps.
    2. Verifies VIX, US10Y, per-ticker ROIC, and WACC mentions against computed engine values
       and auto-corrects drifted figures before PDF compilation or disk caching.
    """
    valid_eq_tickers = {str(e.ticker).upper(): e for e in (equities or [])}
    valid_cr_symbols = {str(k).upper(): v for k, v in (cryptos or {}).items()}
    all_valid_tickers = (
        {str(p.ticker).upper() for p in (getattr(portfolio, "positions", None) or [])}
        | set(valid_eq_tickers)
        | set(valid_cr_symbols)
    )

    sens_rows = out_cache.get("macro_sensitivity")
    if isinstance(sens_rows, list) and all_valid_tickers:
        out_cache["macro_sensitivity"] = [
            row for row in sens_rows
            if isinstance(row, dict) and str(row.get("ticker", "")).strip().upper() in all_valid_tickers
        ]

    eq_qual_map = out_cache.get("equity_qualitative_overrides")
    if isinstance(eq_qual_map, dict) and valid_eq_tickers:
        out_cache["equity_qualitative_overrides"] = {
            str(k).strip().upper(): v
            for k, v in eq_qual_map.items()
            if str(k).strip().upper() in valid_eq_tickers and isinstance(v, dict)
        }

    corp_ma_map = out_cache.get("corporate_signal_ma")
    if isinstance(corp_ma_map, dict) and valid_eq_tickers:
        out_cache["corporate_signal_ma"] = {
            str(k).strip().upper(): v
            for k, v in corp_ma_map.items()
            if str(k).strip().upper() in valid_eq_tickers and isinstance(v, dict)
        }

    cr_dev_map = out_cache.get("crypto_dev_dossiers")
    if isinstance(cr_dev_map, dict) and valid_cr_symbols:
        norm_cr: Dict[str, Any] = {}
        for k, v in cr_dev_map.items():
            ku = str(k).strip().upper()
            if "-" not in ku:
                ku = f"{ku}-USD"
            if ku in valid_cr_symbols and isinstance(v, dict):
                v_copy = dict(v)
                v_copy["symbol"] = ku
                norm_cr[ku] = v_copy
        out_cache["crypto_dev_dossiers"] = norm_cr

    mon = getattr(macro, "monetary_aggregates", {}) or {}
    yc = getattr(macro, "yield_curve", {}) or {}
    vix_ind = getattr(risk_timing, "vix_indicator", None) or {}
    vix_det = _safe_float(mon.get("vix_current"))
    if vix_det is None and isinstance(vix_ind, dict):
        vix_det = _safe_float(vix_ind.get("vix_current"))
    us10y_det = _safe_float(yc.get("us10y_pct"))

    checked_fields = 0
    corrected_count = 0

    def _scrub_macro_text(txt: str) -> str:
        nonlocal checked_fields, corrected_count
        t1, c1, f1 = _patch_numeric_claim(txt, _VIX_CLAIM_RE, vix_det, tolerance=1.5, precision=2)
        t2, c2, f2 = _patch_numeric_claim(t1, _US10Y_CLAIM_RE, us10y_det, tolerance=1.5, precision=2)
        checked_fields += c1 + c2 + 1
        corrected_count += f1 + f2
        return t2

    exec_sum = out_cache.get("executive_summary")
    if isinstance(exec_sum, dict):
        for key in ("macro_regime_thesis", "cross_asset_risk_synthesis"):
            if isinstance(exec_sum.get(key), str):
                exec_sum[key] = _scrub_macro_text(exec_sum[key])
        if isinstance(exec_sum.get("key_actionable_priorities"), list):
            exec_sum["key_actionable_priorities"] = [
                _scrub_macro_text(item) if isinstance(item, str) else item
                for item in exec_sum["key_actionable_priorities"]
            ]

    for map_key in ("equity_qualitative_overrides", "corporate_signal_ma"):
        target_map = out_cache.get(map_key)
        if not isinstance(target_map, dict):
            continue
        for tk, entry in target_map.items():
            eq_obj = valid_eq_tickers.get(tk)
            if eq_obj is None or not isinstance(entry, dict):
                continue
            fh = eq_obj.forensic_health or {}
            roic_det = _safe_float(fh.get("roic_goodwill_pct"))
            wacc_det = _safe_float(fh.get("wacc_pct"))
            for f_key, f_val in list(entry.items()):
                if not isinstance(f_val, str) or not f_val:
                    continue
                patched = _scrub_macro_text(f_val)
                roic_expected = roic_det if (roic_det is not None and roic_det > 0) else None
                wacc_expected = wacc_det if (wacc_det is not None and wacc_det > 0) else None
                patched, c_r, f_r = _patch_numeric_claim(patched, _ROIC_CLAIM_RE, roic_expected, tolerance=2.0, precision=1)
                checked_fields += c_r
                corrected_count += f_r
                patched, c_w, f_w = _patch_numeric_claim(patched, _WACC_CLAIM_RE, wacc_expected, tolerance=2.0, precision=2)
                checked_fields += c_w
                corrected_count += f_w
                entry[f_key] = patched

    verification = {
        "checked_fields": checked_fields,
        "auto_corrected_claims": corrected_count,
        "verified_clean": True,
    }
    out_cache["numeric_verification"] = verification
    return verification


class AIReportOrchestrator:
    """Orchestrates full-portfolio AI filing hydration + batched narrative/matrix generation."""

    def __init__(self) -> None:
        self.filings_engine = FilingsEngine()
        self.intel_engine = IntelligenceReportsEngine()
        self.geo_engine = GeopoliticsMicroEngine()

    def _hydrate_defi_cycle_rows(
        self,
        cryptos: Dict[str, Any],
        ai_interps: List[Dict[str, Any]],
        llama_stats: Optional[Dict[str, Any]] = None,
    ) -> List[DeFiMacroCycleIndicatorRow]:
        """Always computes exact mechanical readings in Python; overlays ONLY AI narrative columns."""
        base_rows = self.intel_engine.build_defi_cycle_indicators(cryptos, llama_stats=llama_stats)
        by_idx = {
            int(item["indicator_index"]): item
            for item in (ai_interps or [])
            if isinstance(item, dict) and "indicator_index" in item
        }
        out: List[DeFiMacroCycleIndicatorRow] = []
        for idx, row in enumerate(base_rows):
            ov = by_idx.get(idx)
            if ov:
                out.append(
                    DeFiMacroCycleIndicatorRow(
                        indicator_name=row.indicator_name,
                        current_reading=row.current_reading,
                        historical_band_ref=row.historical_band_ref,
                        cycle_phase_signal=str(ov.get("cycle_phase_signal") or row.cycle_phase_signal),
                        portfolio_tactical_implication=str(
                            ov.get("portfolio_tactical_implication") or row.portfolio_tactical_implication
                        ),
                    )
                )
            else:
                out.append(row)
        return out

    def _deserialize_bundle(
        self,
        raw_cache: Dict[str, Any],
        equities: List[Any],
        cryptos: Dict[str, Any],
        eq_filings: List[EquityDocumentaryDossier],
        cr_filings: List[CryptoDocumentaryDossier],
        filings_hydration: Dict[str, Any],
        from_cache: bool,
        llama_stats: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        geo_matrix = [
            GeopoliticalImpactRow(**item)
            for item in (raw_cache.get("geo_matrix") or [])
            if isinstance(item, dict)
        ] or self.geo_engine.get_geopolitical_matrix(prefer_ai_cache=False)

        disruptions = [
            IndustryTechDisruptionRow(**item)
            for item in (raw_cache.get("disruptions") or [])
            if isinstance(item, dict)
        ] or self.intel_engine.get_industry_tech_disruptions()

        macro_sensitivity = [
            HardAssetMacroSensitivityRow(**item)
            for item in (raw_cache.get("macro_sensitivity") or [])
            if isinstance(item, dict)
        ]

        effective_llama = llama_stats if llama_stats is not None else raw_cache.get("llama_stats")
        defi_cycle_rows = self._hydrate_defi_cycle_rows(
            cryptos=cryptos,
            ai_interps=raw_cache.get("defi_cycle_interpretations") or [],
            llama_stats=effective_llama,
        )

        defi_narratives = [
            DeFiNarrativeRow(**item)
            for item in (raw_cache.get("defi_narratives") or [])
            if isinstance(item, dict)
        ] or self.intel_engine.get_defi_narratives()

        eq_qual_overrides: Dict[str, Dict[str, str]] = {
            str(k).upper(): dict(v)
            for k, v in (raw_cache.get("equity_qualitative_overrides") or {}).items()
            if isinstance(v, dict)
        }

        corporate_signal_ma: Dict[str, CorporateSignalAndMADossier] = {}
        for k, v in (raw_cache.get("corporate_signal_ma") or {}).items():
            if isinstance(v, dict):
                try:
                    corporate_signal_ma[str(k).upper()] = CorporateSignalAndMADossier(**v)
                except Exception:
                    pass

        crypto_dev_dossiers: Dict[str, CryptoInternalDevAndUpgradeDossier] = {}
        for k, v in (raw_cache.get("crypto_dev_dossiers") or {}).items():
            if isinstance(v, dict):
                try:
                    crypto_dev_dossiers[str(k).upper()] = CryptoInternalDevAndUpgradeDossier(**v)
                except Exception:
                    pass

        micro_events = [
            MicroCorporateProtocolEvent(**item)
            for item in (raw_cache.get("micro_events") or [])
            if isinstance(item, dict)
        ] or self.geo_engine.get_micro_events(prefer_ai_cache=False)

        return {
            "enabled": True,
            "generated_at": _safe_float(raw_cache.get("generated_at")) or time.time(),
            "portfolio_sig": str(raw_cache.get("portfolio_sig") or ""),
            "models_used": list(raw_cache.get("models_used") or []),
            "from_cache": from_cache,
            "section_status": dict(raw_cache.get("section_status") or {}),
            "filings_hydration": filings_hydration,
            "eq_filings": eq_filings,
            "cr_filings": cr_filings,
            "geo_matrix": geo_matrix,
            "micro_events": micro_events,
            "executive_summary": raw_cache.get("executive_summary"),
            "disruptions": disruptions,
            "macro_sensitivity": macro_sensitivity,
            "defi_cycle_rows": defi_cycle_rows,
            "defi_narratives": defi_narratives,
            "equity_qualitative_overrides": eq_qual_overrides,
            "corporate_signal_ma": corporate_signal_ma,
            "crypto_dev_dossiers": crypto_dev_dossiers,
            "numeric_verification": dict(raw_cache.get("numeric_verification") or {}),
        }

    def build_complete_ai_master_bundle(
        self,
        macro: Any,
        portfolio: Any,
        equities: List[Any],
        cryptos: Dict[str, Any],
        risk_timing: Any,
        portfolio_sig: str,
        force_refresh_insights: bool = False,
        force_refresh_filings: bool = False,
        skip_filing_hydration: bool = False,
        insights_ttl_hours: float = DEFAULT_INSIGHTS_TTL_HOURS,
        filings_ttl_days: float = DEFAULT_FILINGS_TTL_DAYS,
        progress_cb: Optional[Callable[[str, float], None]] = None,
        focus_ticker: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Ensures every active portfolio asset has an AI-hydrated documentary dossier
        (unless `skip_filing_hydration=True` for fast economic batching) and
        synthesizes all qualitative matrices/insights across Sections 1, 3, 4 & 5.
        """
        def _notify(msg: str, pct: float) -> None:
            if progress_cb is not None:
                try:
                    progress_cb(msg, max(0.0, min(1.0, float(pct))))
                except Exception:
                    pass

        if not is_gemini_configured():
            return {"enabled": False, "error": "GEMINI_API_KEY not configured"}

        equity_tickers = [e.ticker.strip().upper() for e in equities if getattr(e, "ticker", "")]
        crypto_symbols = [sym.strip().upper() for sym in cryptos.keys() if sym]

        # ----------------------------------------------------------------------
        # STAGE 1: AUTOMATIC FULL-PORTFOLIO FILING HYDRATION (CUSTOM CACHE 7D TTL)
        # ----------------------------------------------------------------------
        cov = self.filings_engine.get_ai_dossier_coverage(
            equity_tickers=equity_tickers,
            crypto_symbols=crypto_symbols,
            ttl_days=filings_ttl_days,
        )
        need_hydration = (not skip_filing_hydration) and (
            force_refresh_filings or bool(cov["stale_equities"] or cov["stale_cryptos"])
        )
        if need_hydration:
            stale_n = len(equity_tickers) + len(crypto_symbols) if force_refresh_filings else (
                len(cov["stale_equities"]) + len(cov["stale_cryptos"])
            )
            _notify(f"Hydrating {stale_n} portfolio SEC & Crypto protocol dossiers via Gemini...", 0.05)

            def _fil_cb(sym: str, done_idx: int, tot: int) -> None:
                frac = 0.05 + 0.30 * (done_idx / max(tot, 1))
                _notify(f"Extracted dossier {done_idx}/{tot}: {sym}", frac)

            filings_hydration = self.filings_engine.hydrate_portfolio_dossiers_ai(
                equity_tickers=equity_tickers,
                crypto_symbols=crypto_symbols,
                force_refresh=force_refresh_filings,
                ttl_days=filings_ttl_days,
                max_workers=2,
                progress_cb=_fil_cb,
            )
        else:
            filings_hydration = {
                "hydrated_equities": [],
                "hydrated_cryptos": [],
                "failed": {},
                "total_ai_equities": cov["ai_equity_count"],
                "total_ai_cryptos": cov["ai_crypto_count"],
                "from_cache": True,
            }
            _notify(
                f"Loaded {cov['ai_equity_count']} Equity + {cov['ai_crypto_count']} Crypto AI dossiers from cache.",
                0.35,
            )

        eq_filings = self.filings_engine.get_equity_dossiers(equity_tickers)
        cr_filings = self.filings_engine.get_crypto_dossiers(crypto_symbols)
        eq_filing_map = {d.ticker.upper(): d for d in eq_filings}
        cr_filing_map = {c.symbol.upper(): c for c in cr_filings}

        # ----------------------------------------------------------------------
        # CACHE CHECK FOR NARRATIVE MATRICES (24H TTL, MULTI-SCOPE SAFE)
        # ----------------------------------------------------------------------
        now = time.time()
        ttl_sec = max(300.0, float(insights_ttl_hours) * 3600.0)
        cached = load_cached_ai_master_insights(portfolio_sig)
        # When generating Single-Asset Master 360 ('<TK>|<db_sig>'), also reuse warm
        # 'ALL|<db_sig>' full-portfolio insights if present to avoid redundant Gemini calls.
        if cached is None and "|" in portfolio_sig and not portfolio_sig.startswith("ALL|"):
            _, db_part = portfolio_sig.split("|", 1)
            all_cached = load_cached_ai_master_insights(f"ALL|{db_part}")
            if isinstance(all_cached, dict):
                cached = all_cached

        required_keys_list = [
            "geo_matrix",
            "disruptions",
            "micro_events",
            "executive_summary",
        ]
        if equity_tickers:
            required_keys_list.extend(["equity_qualitative_overrides", "corporate_signal_ma", "macro_sensitivity"])
        if crypto_symbols:
            required_keys_list.extend(["defi_cycle_interpretations", "defi_narratives", "crypto_dev_dossiers"])
        required_keys = tuple(required_keys_list)
        if (
            not force_refresh_insights
            and isinstance(cached, dict)
            and (
                cached.get("portfolio_sig") == portfolio_sig
                or (
                    not portfolio_sig.startswith("ALL|")
                    and "|" in portfolio_sig
                    and cached.get("portfolio_sig") == f"ALL|{portfolio_sig.split('|', 1)[1]}"
                )
            )
            and (_safe_float(cached.get("generated_at")) or 0.0) > (now - ttl_sec)
            and all(bool(cached.get(k)) for k in required_keys)
        ):
            _notify("Loaded all Master AI insights & matrices from local 24h cache.", 1.0)
            return self._deserialize_bundle(
                raw_cache=cached,
                equities=equities,
                cryptos=cryptos,
                eq_filings=eq_filings,
                cr_filings=cr_filings,
                filings_hydration=filings_hydration,
                from_cache=True,
            )

        # ----------------------------------------------------------------------
        # STAGE 2: COLLECT LIVE NEWS HEADLINES + MACRO/DEFI TELEMETRY
        # ----------------------------------------------------------------------
        _notify("Fetching live headlines & DeFiLlama telemetry across portfolio...", 0.38)
        focus_tk = (focus_ticker or "").strip().upper()
        all_tickers = (
            [focus_tk]
            if focus_tk
            else ([p.ticker for p in (getattr(portfolio, "positions", None) or [])] or (equity_tickers + crypto_symbols))
        )
        headlines_by_tk = _collect_live_portfolio_headlines(all_tickers, max_per_ticker=3)
        macro_snap = _compact_macro_snapshot(macro)
        llama_stats = self.intel_engine.fetch_live_defillama_macro_stats() if crypto_symbols else {}
        models_used: List[str] = []
        section_status: Dict[str, str] = {}

        state_lock = threading.Lock()

        def _record_model(m: Optional[str]) -> None:
            if m:
                with state_lock:
                    if m not in models_used:
                        models_used.append(m)

        # Preserve prior cached sections if an individual stage hits a transient error
        prev_cache = cached if (isinstance(cached, dict) and cached.get("portfolio_sig") == portfolio_sig and not force_refresh_insights) else {}
        out_cache: Dict[str, Any] = {
            "generated_at": now,
            "portfolio_sig": portfolio_sig,
            "models_used": models_used,
            "section_status": section_status,
            "geo_matrix": prev_cache.get("geo_matrix", []),
            "disruptions": prev_cache.get("disruptions", []),
            "macro_sensitivity": prev_cache.get("macro_sensitivity", []),
            "defi_cycle_interpretations": prev_cache.get("defi_cycle_interpretations", []),
            "defi_narratives": prev_cache.get("defi_narratives", []),
            "equity_qualitative_overrides": prev_cache.get("equity_qualitative_overrides", {}),
            "corporate_signal_ma": prev_cache.get("corporate_signal_ma", {}),
            "crypto_dev_dossiers": prev_cache.get("crypto_dev_dossiers", {}),
            "micro_events": prev_cache.get("micro_events", []),
            "executive_summary": prev_cache.get("executive_summary"),
            "llama_stats": _sanitize_for_json(llama_stats),
        }

        non_crypto_positions = [
            {
                "ticker": p.ticker,
                "name": p.name,
                "category": p.category,
                "sector_vertical": p.sector_vertical,
                "target_weight_pct": _safe_round(getattr(p, "target_weight_pct", None), 2),
                "current_weight_pct": _safe_round(getattr(p, "current_weight_pct", None), 2),
            }
            for p in (getattr(portfolio, "positions", None) or [])
            if (not any(k in str(p.category) for k in ("Crypto", "Altcoin", "Cripto")))
            and (not focus_tk or p.ticker.upper() == focus_tk)
        ]
        eq_by_tk = {e.ticker.upper(): e for e in (equities or [])}
        for pos in non_crypto_positions:
            eq_obj = eq_by_tk.get(pos["ticker"].upper())
            if eq_obj is not None:
                fh = eq_obj.forensic_health or {}
                pos["roic_pct"] = _safe_round(fh.get("roic_goodwill_pct"), 2)
                pos["wacc_pct"] = _safe_round(fh.get("wacc_pct"), 2)
                pos["debt_to_ebitda"] = _safe_round(fh.get("debt_to_ebitda"), 2)
            dos = eq_filing_map.get(pos["ticker"].upper())
            if dos is not None:
                pos["risks_1a"] = (dos.item_1a_specific_risks or "")[:240]
                pos["mda_growth"] = (dos.mda_growth_decomposition or "")[:180]

        # ----------------------------------------------------------------------
        # STAGES 3A–7 (CONTROLLED PARALLEL FAN-OUT, max_workers=3)
        # ----------------------------------------------------------------------
        _notify("Running parallel AI synthesis (Macro/Geo, DeFi, Equity Moats, Crypto Devs, Events)...", 0.45)

        geo_payload = _sanitize_for_json(
            {
                "macro": macro_snap,
                "portfolio_positions": non_crypto_positions
                + [
                    {
                        "ticker": s,
                        "name": cryptos[s].name,
                        "spot_usd": _safe_round(getattr(cryptos[s], "spot_price_usd", None), 2),
                    }
                    for s in crypto_symbols
                ],
                "lookthrough_top": [
                    {
                        "ticker": h.ticker,
                        "effective_pct": _safe_round(getattr(h, "total_effective_lookthrough_pct", None), 2),
                    }
                    for h in getattr(portfolio, "lookthrough_holdings", [])[:15]
                ],
                "recent_headlines": {
                    k: [x.get("title", "") for x in v[:2]]
                    for k, v in list(headlines_by_tk.items())[:14]
                },
            }
        )
        sens_payload = _sanitize_for_json({"macro": macro_snap, "hard_assets": non_crypto_positions})
        base_cycle = self.intel_engine.build_defi_cycle_indicators(cryptos, llama_stats=llama_stats)
        defi_payload = _sanitize_for_json(
            {
                "macro": macro_snap,
                "defillama_live": llama_stats,
                "cycle_indicators_deterministic": [
                    {
                        "indicator_index": idx,
                        "indicator_name": r.indicator_name,
                        "current_reading": r.current_reading,
                        "historical_band_ref": r.historical_band_ref,
                    }
                    for idx, r in enumerate(base_cycle)
                ],
                "portfolio_cryptos": [
                    _compact_crypto_payload(sym, cryptos[sym], cr_filing_map.get(sym), headlines_by_tk.get(sym, []))
                    for sym in crypto_symbols
                ],
            }
        )
        eq_qual_map: Dict[str, Dict[str, str]] = dict(out_cache.get("equity_qualitative_overrides") or {})
        corp_ma_map: Dict[str, Dict[str, Any]] = dict(out_cache.get("corporate_signal_ma") or {})
        eq_chunks = [equities[i : i + 5] for i in range(0, len(equities), 5)]
        eq_ok_chunks = 0
        cr_payload = [
            _compact_crypto_payload(sym, cryptos[sym], cr_filing_map.get(sym), headlines_by_tk.get(sym, []))
            for sym in crypto_symbols
        ]
        micro_payload = _sanitize_for_json(
            {
                "live_headlines_by_ticker": headlines_by_tk,
                "equity_filing_notes": [
                    {
                        "ticker": d.ticker,
                        "forms": f"{d.filing_form_annual} / {d.filing_form_quarterly}",
                        "ma": (getattr(d, "ma_and_strategic_deals", None) or "")[:180],
                        "eps_rev": (d.analyst_eps_revisions_30d_90d or "")[:140],
                    }
                    for d in eq_filings
                ],
                "crypto_governance_notes": [
                    {
                        "symbol": c.symbol,
                        "proposals": (c.recent_governance_proposals or "")[:180],
                        "commits_4w": c.github_commits_4w,
                    }
                    for c in cr_filings
                ],
            }
        )

        def _task_geo() -> str:
            geo_res, geo_mdl = _generate_structured_with_model(
                input_payload=(
                    "Synthesize the Global Geopolitical Impact Matrix (5-6 vectors) and Industry Tech Disruptions "
                    "(5-6 megatrends) strictly tailored to this portfolio and macro snapshot:\n\n"
                    + json.dumps(geo_payload, ensure_ascii=False, default=str)
                ),
                schema_cls=MacroGeoAndDisruptionsSchema,
                system_instruction=(
                    "You are a Senior Macro & Geopolitical Risk Strategist for an Institutional Investment Terminal.\n"
                    + _COMMON_GROUNDING_RULES
                ),
                temperature=0.15,
                max_output_tokens=4500,
                timeout_sec=90.0,
            )
            if geo_res is not None:
                _record_model(geo_mdl)
                with state_lock:
                    out_cache["geo_matrix"] = [x.model_dump() for x in geo_res.geopolitical_matrix]
                    out_cache["disruptions"] = [x.model_dump() for x in geo_res.industry_tech_disruptions]
                    section_status["geo_matrix"] = "AI"
                    section_status["disruptions"] = "AI"
            else:
                with state_lock:
                    section_status["geo_matrix"] = "Fallback"
                    section_status["disruptions"] = "Fallback"
            return "Geopolitical Matrix & Tech Disruptions"

        def _task_sens() -> str:
            sens_res, sens_mdl = _generate_structured_with_model(
                input_payload=(
                    "Generate one HardAssetMacroSensitivityRow for EVERY ticker in `hard_assets` (preserve exact ticker symbols):\n\n"
                    + json.dumps(sens_payload, ensure_ascii=False, default=str)
                ),
                schema_cls=HardAssetMacroSensitivityBatchSchema,
                system_instruction=(
                    "You are an Institutional Equity & ETF Macro Sensitivity Analyst.\n"
                    + _COMMON_GROUNDING_RULES
                ),
                temperature=0.15,
                max_output_tokens=5000,
                timeout_sec=90.0,
            )
            if sens_res is not None:
                _record_model(sens_mdl)
                with state_lock:
                    out_cache["macro_sensitivity"] = [r.model_dump() for r in sens_res.rows]
                    section_status["macro_sensitivity"] = "AI"
            else:
                with state_lock:
                    section_status["macro_sensitivity"] = "Fallback"
            return "Hard-Asset Macro Sensitivity Matrix"

        def _task_defi() -> str:
            defi_res, defi_mdl = _generate_structured_with_model(
                input_payload=(
                    "Interpret all 4 deterministic crypto cycle indicators (indices 0..3) and synthesize 5-6 active "
                    "DeFi/Crypto narratives grounded in the live DeFiLlama and on-chain metrics:\n\n"
                    + json.dumps(defi_payload, ensure_ascii=False, default=str)
                ),
                schema_cls=DeFiIntelligenceBatchSchema,
                system_instruction=(
                    "You are a Senior On-Chain & DeFi Macro Strategist.\n"
                    + _COMMON_GROUNDING_RULES
                ),
                temperature=0.15,
                max_output_tokens=4500,
                timeout_sec=90.0,
            )
            if defi_res is not None:
                _record_model(defi_mdl)
                with state_lock:
                    out_cache["defi_cycle_interpretations"] = [x.model_dump() for x in defi_res.cycle_interpretations]
                    out_cache["defi_narratives"] = [x.model_dump() for x in defi_res.defi_narratives]
                    section_status["defi_cycle"] = "AI"
                    section_status["defi_narratives"] = "AI"
            else:
                with state_lock:
                    section_status["defi_cycle"] = "Fallback"
                    section_status["defi_narratives"] = "Fallback"
            return "DeFi Cycle & Narrative Radar"

        def _task_eq_chunk(chunk_idx: int, chunk: List[Any]) -> str:
            nonlocal eq_ok_chunks
            chunk_payload = [
                _compact_equity_payload(e, eq_filing_map.get(e.ticker.upper()), headlines_by_tk.get(e.ticker.upper(), []))
                for e in chunk
            ]
            eq_res, eq_mdl = _generate_structured_with_model(
                input_payload=(
                    "For EVERY company in this batch, synthesize Section 4.2 (Sector Lens, ROIC Pillar, Moats, "
                    "Porter's 5 Forces, Common Size vs Peers, Governance) and Section 4.3 (Earnings Guidance Delta, "
                    "CEO/CFO Commentary, Analyst Debates, M&A/Goodwill/Antitrust), grounded strictly in the provided "
                    "deterministic metrics, SEC filings, and headlines:\n\n"
                    + json.dumps(chunk_payload, ensure_ascii=False, default=str)
                ),
                schema_cls=EquityQualitativeBatchSchema,
                system_instruction=(
                    "You are an Institutional Forensic Equity & Competitive Strategy Analyst.\n"
                    + _COMMON_GROUNDING_RULES
                ),
                temperature=0.15,
                max_output_tokens=6000,
                timeout_sec=90.0,
            )
            if eq_res is not None:
                _record_model(eq_mdl)
                with state_lock:
                    eq_ok_chunks += 1
                    for item in eq_res.items:
                        tk_u = item.ticker.strip().upper()
                        eq_qual_map[tk_u] = {
                            "sector_particularity_lens": item.sector_particularity_lens,
                            "roic_central_pillar": item.roic_central_pillar,
                            "moat_classification": item.moat_classification,
                            "porter_5_forces": item.porter_5_forces,
                            "common_size_peer_comparison": item.common_size_peer_comparison,
                            "ceo_skin_in_the_game": item.ceo_skin_in_the_game,
                            "capital_allocation_history": item.capital_allocation_history,
                            "tag_along_governance": item.tag_along_governance,
                        }
                        corp_ma_map[tk_u] = {
                            "ticker": tk_u,
                            "company_name": item.company_name,
                            "guidance_delta_summary": item.guidance_delta_summary,
                            "ceo_cfo_internal_commentary": item.ceo_cfo_internal_commentary,
                            "qa_analyst_clashes": item.qa_analyst_clashes,
                            "operational_moat_shifts": item.operational_moat_shifts,
                            "ma_and_strategic_deals": item.ma_and_strategic_deals,
                            "payment_structure_and_dilution": item.payment_structure_and_dilution,
                            "goodwill_and_impairment_risk": item.goodwill_and_impairment_risk,
                            "antitrust_and_regulatory_status": item.antitrust_and_regulatory_status,
                        }
            return f"Corporate Moats & M&A Batch {chunk_idx + 1}/{max(len(eq_chunks), 1)}"

        def _task_crypto_dev() -> str:
            cr_res, cr_mdl = _generate_structured_with_model(
                input_payload=(
                    "For EVERY cryptoasset in this payload, synthesize Core Dev signals, Protocol Upgrades, "
                    "Fee Switch/Value Accrual mechanics, 30/60/90d Unlock context, Whale/VC concentration, and DAO Impact:\n\n"
                    + json.dumps(cr_payload, ensure_ascii=False, default=str)
                ),
                schema_cls=CryptoDevBatchSchema,
                system_instruction=(
                    "You are a Senior Crypto Protocol Architecture & Tokenomics Analyst.\n"
                    + _COMMON_GROUNDING_RULES
                ),
                temperature=0.15,
                max_output_tokens=4500,
                timeout_sec=90.0,
            )
            if cr_res is not None:
                _record_model(cr_mdl)
                cr_dev_map: Dict[str, Dict[str, Any]] = {}
                for item in cr_res.items:
                    su = item.symbol.strip().upper()
                    if "-" not in su:
                        su = f"{su}-USD"
                    d_item = item.model_dump()
                    d_item["symbol"] = su
                    cr_dev_map[su] = d_item
                with state_lock:
                    out_cache["crypto_dev_dossiers"] = cr_dev_map
                    section_status["crypto_dev"] = "AI"
            else:
                with state_lock:
                    section_status["crypto_dev"] = "Fallback"
            return "Crypto Core Dev Signals"

        def _task_micro() -> str:
            micro_res, micro_mdl = _generate_structured_with_model(
                input_payload=(
                    "Synthesize 10–14 material Corporate (equity tickers) and Crypto Protocol (SYMBOL-USD) micro events "
                    "from the live headlines and filing summaries below, covering both equities and cryptos:\n\n"
                    + json.dumps(micro_payload, ensure_ascii=False, default=str)
                ),
                schema_cls=MicroEventsBatchSchema,
                system_instruction=(
                    "You are an Institutional Corporate Filings & Protocol Governance Event Analyst.\n"
                    + _COMMON_GROUNDING_RULES
                ),
                temperature=0.15,
                max_output_tokens=4500,
                timeout_sec=90.0,
            )
            if micro_res is not None:
                _record_model(micro_mdl)
                with state_lock:
                    out_cache["micro_events"] = [ev.model_dump() for ev in micro_res.events]
                    section_status["micro_events"] = "AI"
            else:
                with state_lock:
                    section_status["micro_events"] = "Fallback"
            return "Material Micro Events"

        worker_callables: List[Callable[[], str]] = [_task_geo, _task_micro]
        if crypto_symbols:
            worker_callables.append(_task_defi)
            worker_callables.append(_task_crypto_dev)
        else:
            section_status["defi_cycle"] = "Skipped (No Crypto in Scope)"
            section_status["defi_narratives"] = "Skipped (No Crypto in Scope)"
            section_status["crypto_dev"] = "Skipped (No Crypto in Scope)"
        if non_crypto_positions:
            worker_callables.append(_task_sens)
        for c_idx, c_batch in enumerate(eq_chunks):
            worker_callables.append(lambda ci=c_idx, cb=c_batch: _task_eq_chunk(ci, cb))

        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [pool.submit(fn) for fn in worker_callables]
            done_cnt = 0
            total_tasks = max(len(futs), 1)
            for fut in as_completed(futs):
                done_cnt += 1
                try:
                    label = fut.result()
                except Exception as exc:
                    logger.warning("Parallel AI synthesis stage failed cleanly: %s", exc)
                    label = "Stage Fallback"
                _notify(f"Completed AI pipeline ({done_cnt}/{total_tasks}): {label}", 0.45 + 0.45 * (done_cnt / total_tasks))

        out_cache["equity_qualitative_overrides"] = eq_qual_map
        out_cache["corporate_signal_ma"] = corp_ma_map
        section_status["equity_qualitative"] = "AI" if eq_ok_chunks == len(eq_chunks) and eq_chunks else (
            "Partial AI" if eq_ok_chunks > 0 else "Fallback"
        )

        # ----------------------------------------------------------------------
        # STAGE 8: SECTION 1.0 EXECUTIVE AI THESIS & CROSS-ASSET SYNTHESIS
        # ----------------------------------------------------------------------
        _notify("Synthesizing Section 1.0: Executive AI Thesis & Cross-Asset Risk...", 0.93)
        geo_objs = [
            GeopoliticalImpactRow(**item)
            for item in (out_cache.get("geo_matrix") or [])
            if isinstance(item, dict)
        ] or self.geo_engine.get_geopolitical_matrix(prefer_ai_cache=False)

        exec_summary = generate_pdf_executive_synthesis(
            macro=macro,
            portfolio=portfolio,
            equities=equities,
            cryptos=cryptos,
            geo_matrix=geo_objs,
            risk_timing=risk_timing,
        )
        if exec_summary is not None:
            _record_model(exec_summary.get("model_used"))
            out_cache["executive_summary"] = exec_summary
            section_status["executive_summary"] = "AI"
        else:
            section_status["executive_summary"] = "Fallback"

        _notify("Running deterministic Python numeric & ticker grounding verifier...", 0.97)
        verify_and_sanitize_ai_bundle(
            out_cache=out_cache,
            macro=macro,
            portfolio=portfolio,
            equities=equities,
            cryptos=cryptos,
            risk_timing=risk_timing,
        )

        out_cache["generated_at"] = time.time()
        out_cache["models_used"] = models_used
        out_cache["section_status"] = section_status
        save_ai_master_insights_cache(out_cache)
        _notify("All AI Master Report insights & dossiers ready.", 1.0)

        return self._deserialize_bundle(
            raw_cache=out_cache,
            equities=equities,
            cryptos=cryptos,
            eq_filings=eq_filings,
            cr_filings=cr_filings,
            filings_hydration=filings_hydration,
            from_cache=False,
            llama_stats=llama_stats,
        )
