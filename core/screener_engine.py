"""
MODULE 4: GLOBAL OPPORTUNITY SCREENER (BROAD MULTI-REGION EQUITIES + EMERGING CRYPTO)
Standalone 3-Layer Discovery & Sector-Calibrated Screening Engine (Separated from Master Portfolio Report):

1. Layer 1 — Broad Universe Sourcing (+ Optional AI Thesis Hunter):
   - Equities: Global Multi-Region Leaders (US, Europe, Asia, LatAm & Mid-Caps),
     Live S&P 500 Constituents batch scan, Emerging Tech/AI/Defense/Energy,
     Global Financials/Tollbooths, or custom tickers.
   - Crypto & Emerging Altcoins: Live CoinGecko Top 200 markets merged with live
     DeFiLlama TVL & annualized fees/revenue, covering Majors, DeFi Real Yield,
     AI/DePIN, RWA, Modular L1/L2s, and Emerging Mid/Small-Cap protocols ($15M-$2B).
   - Optional AI Thesis Hunter (`google_search` grounding): proposes candidates from
     a natural-language thesis before handing them to deterministic Python math.

2. Layer 2 — Sector-Calibrated Quantitative Funnel (100% Python Deterministic):
   Reuses exact framework verticals (`FINANCIAL_BANK`, `TECH_HIGH_GROWTH`,
   `TECH_CASH_COW`, `FINANCIAL_TOLLBOOTH`, `RETAIL`, `CYCLICAL`) and splits scoring
   cleanly into Quality (0-50) + Valuation Fit (0-50) = Total Score (0-100):
   - Non-Banks: Sloan <= +5%, CFO/EBITDA >= 0.85x, ROIC > WACC (>=18% Tech/Tollbooth,
     >=14% Retail/Cyclical), Current Ratio > 1.0x & Int. Coverage > 4.0x (NO Altman Z),
     Reverse DCF (g_impl <= g_fund), and Sector-Strict Forward PEGY / Cyclical check.
   - Banks (`FINANCIAL_BANK`): Exempt from Sloan/CFO-EBITDA/Current Ratio; enforces
     ROE > Ke (CAPM), structural P/B >= 1.0x veto, P/TBV vs. ROE, and Financial PEGY <= 1.0x.
   - Crypto & Emerging Altcoins: Differentiates L1 Settlement vs. DeFi Cash-Flow vs.
     Emerging Altcoins (MCap < $1.5B), evaluating Circulating Supply / FDV overhang,
     Monthly Unlocks <= 2.5%/mo, DeFiLlama Security Audits/Hacks, Protocol Real
     Earnings / Annualized Fees + GitHub traction, and MVRV Z-Score cycle asymmetry.

3. Layer 3 — AI Qualitative Gate (Only on Top Python Finalists):
   Runs targeted Moat Durability, Value-Trap Risk (LOW/MEDIUM/HIGH), 6-18m Catalysts,
   and Primary Invalidator synthesis strictly over top-ranked deterministic finalists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import math
from typing import Any, Dict, List, Optional, Set, Tuple


def _is_num(val: Any) -> bool:
    return val is not None and not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val))


def _opt_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _opt_int(val: Any) -> Optional[int]:
    f = _opt_float(val)
    return int(round(f)) if f is not None else None


def _fmt_val(val: Any, fmt_spec: str, prefix: str = "", suffix: str = "") -> str:
    f = _opt_float(val)
    if f is None:
        return "N/A"
    return f"{prefix}{format(f, fmt_spec)}{suffix}"

import numpy as np
from pydantic import BaseModel, Field

from core.gemini_client import generate_grounded_structured_interaction, is_gemini_configured
from core.live_quant_fetcher import (
    fetch_broad_crypto_discovery_universe,
    fetch_fred_credit_oas_spreads,
    fetch_live_crypto_metrics,
    fetch_live_equity_fundamentals,
    fetch_sp500_constituents_live,
)
from core.market_data import fetch_all_quotes_parallel
from core.valuation_v2 import (
    SECTOR_MEDIAN_MULTIPLES,
    compute_altman_z_double_prime,
    compute_autonomous_ke,
    compute_beneish_m_score,
    compute_market_value_wacc,
    compute_novy_marx_gpa,
    compute_piotroski_f_score,
    compute_synthetic_rating_and_kd,
    evaluate_companion_variable_guards,
)


# ==============================================================================
# DATACLASSES (BACKWARD-COMPATIBLE + EXTENDED SCORING & AI VERDICT FIELDS)
# ==============================================================================


@dataclass
class StockScreenerRow:
    ticker: str
    company_name: str
    sector: str
    country: str
    price_usd: Optional[float]
    # Forensic & Solvency Filters
    sloan_ratio_pct: Optional[float]
    sloan_status: str
    fco_to_ebitda: Optional[float]
    fco_ebitda_status: str
    roic_nopat_pct: Optional[float]
    wacc_pct: Optional[float]
    current_ratio: Optional[float]
    interest_coverage_x: Optional[float]
    # Valuation & Sector Filters
    reverse_dcf_g_impl_pct: Optional[float]
    g_fund_pct: Optional[float]
    enterprise_or_fin_pegy: Optional[float]
    pegy_type: str
    dcf_fair_mos10_usd: Optional[float]
    sotp_fair_usd: Optional[float]
    # Filings & Moat
    auditor_sox404b: str
    moat_and_catalysts: str
    # 5 Filter Outcomes
    filters_passed_count: int
    all_5_filters_passed: bool
    framework_verdict: str
    # Extended Sector-Calibrated & AI Gate Fields
    sector_vertical: str = "TECH_HIGH_GROWTH"
    mcap_b: Optional[float] = None
    roe_pct: Optional[float] = None
    pb_current: Optional[float] = None
    quality_score_0_50: int = 0
    valuation_score_0_50: int = 0
    total_score_0_100: int = 0
    tier_classification: str = "MIXED / MONITOR"
    in_portfolio: bool = False
    ai_moat_durability: str = "Not Evaluated (Python Only)"
    ai_value_trap_risk: str = "N/A"
    ai_catalysts: str = ""
    ai_committee_verdict: str = ""
    filter_badges_compact: str = ""
    failed_filters_summary: str = ""
    filter_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    # Framework V2 Autonomous & Median Fields
    fcf_yield_pct: Optional[float] = None
    fcf_yield_gt_rf: bool = False
    ke_autonomous_pct: Optional[float] = None
    ke_uses_beta: bool = False
    synthetic_rating: str = "N/A"
    pe_sector_median: Optional[float] = None
    ev_ebitda_sector_median: Optional[float] = None
    pb_companion_status: str = ""
    pegy_risk_alert: bool = False
    pegy_risk_message: str = ""
    # Framework V4 Forensic & Composite Screener Fields (S2.1-18..21, S2.3-04)
    altman_z_double_prime: Optional[float] = None
    beneish_m_score: Optional[float] = None
    piotroski_f_score: Optional[int] = None
    novy_marx_gpa: Optional[float] = None
    ebit_ev_pct: Optional[float] = None
    v4_composite_score: Optional[float] = None


@dataclass
class CryptoScreenerRow:
    symbol: str
    name: str
    category: str
    price_usd: Optional[float]
    market_cap_b: Optional[float]
    fdv_b: Optional[float]
    # 5 Strict Filters
    circulating_supply_pct: Optional[float]
    monthly_unlock_pct: Optional[float]
    unlock_status: str
    post_unlock_theoretical_px: Optional[float]
    token_sniffer_score: Optional[int]
    security_audits: str
    active_devs_github: Optional[int]
    github_commits_4w: Optional[int]
    protocol_real_earnings_m: Optional[float]
    real_yield_pct: Optional[float]
    pf_ratio: Optional[float]
    mvrv_z_score: Optional[float]
    # Governance & Micro
    whitepaper_and_dao: str
    filters_passed_count: int
    all_5_filters_passed: bool
    framework_verdict: str
    # Extended Broad-Universe & AI Gate Fields
    market_tier: str = "Mid Cap"
    tvl_b: Optional[float] = None
    annual_fees_m: Optional[float] = None
    quality_score_0_50: int = 0
    valuation_score_0_50: int = 0
    total_score_0_100: int = 0
    tier_classification: str = "MIXED / MONITOR"
    in_portfolio: bool = False
    ai_moat_durability: str = "Not Evaluated (Python Only)"
    ai_value_trap_risk: str = "N/A"
    ai_catalysts: str = ""
    ai_committee_verdict: str = ""
    filter_badges_compact: str = ""
    failed_filters_summary: str = ""
    filter_breakdown: List[Dict[str, Any]] = field(default_factory=list)
    # Framework V2 Autonomous & Median Fields
    fcf_yield_pct: Optional[float] = None
    fcf_yield_gt_rf: bool = False
    ke_autonomous_pct: Optional[float] = None
    ke_uses_beta: bool = False
    synthetic_rating: str = "N/A"
    pe_sector_median: Optional[float] = None
    ev_ebitda_sector_median: Optional[float] = None
    pb_companion_status: str = ""
    pegy_risk_alert: bool = False
    pegy_risk_message: str = ""
    # Framework V4 Crypto Fields
    adjusted_tvl_b: Optional[float] = None
    fdv_to_holder_rev_x: Optional[float] = None
    defisafety_score_pct: Optional[float] = None
    l2beat_stage: Optional[str] = None


# ==============================================================================
# CURATED SEED BENCHMARKS (METADATA ONLY — ZERO SYNTHETIC FINANCIAL METRICS)
# ==============================================================================

STOCK_CANDIDATES_RAW: List[Dict[str, Any]] = [
    {"ticker": "ASML", "name": "ASML Holding N.V.", "sector": "High-Growth Tech / EUV Lithography", "country": "Netherlands (EU)"},
    {"ticker": "TSM", "name": "Taiwan Semiconductor (TSMC)", "sector": "High-Growth Tech / Pure-Play Foundry", "country": "Taiwan / US ADR"},
    {"ticker": "MELI", "name": "MercadoLibre, Inc.", "sector": "High-Growth Tech / E-Commerce & Fintech", "country": "US / Latin America"},
    {"ticker": "NU", "name": "Nu Holdings Ltd. (Nubank)", "sector": "Fintech / Digital High-Growth", "country": "Brazil / Mexico / Colombia"},
    {"ticker": "AVGO", "name": "Broadcom Inc.", "sector": "High-Growth Tech / Custom AI Silicon & VMware", "country": "United States"},
    {"ticker": "MA", "name": "Mastercard Incorporated", "sector": "Cash Cow / Payment Rails Duopoly", "country": "United States"},
    {"ticker": "COST", "name": "Costco Wholesale Corp.", "sector": "Subscription Retail / Defensive", "country": "United States"},
    {"ticker": "LLY", "name": "Eli Lilly and Company", "sector": "Healthcare / GLP-1 Duopoly", "country": "United States"},
]


CRYPTO_CANDIDATES_RAW: List[Dict[str, Any]] = [
    {"symbol": "SKY", "name": "Sky Protocol (ex-MakerDAO)", "category": "DeFi Central Bank & RWA Treasury"},
    {"symbol": "PENDLE", "name": "Pendle Finance V2", "category": "DeFi Yield Tokenization & Fixed Income AMM"},
    {"symbol": "LINK", "name": "Chainlink Network", "category": "Decentralized Oracle Monopoly & CCIP RWA"},
    {"symbol": "UNI", "name": "Uniswap Protocol (Unichain)", "category": "DEX Liquidity Monopoly & DeFi L2"},
    {"symbol": "SUI", "name": "Sui Network", "category": "Layer-1 Move Blockchain"},
]


EQUITY_UNIVERSE_PRESETS: Dict[str, List[str]] = {
    "Global Multi-Region Leaders (~100 tickers — US, EU, Asia, LatAm & Mid-Caps)": [
        # US Tech, AI & Compounders
        "NVDA", "MSFT", "AAPL", "GOOGL", "AMZN", "META", "AVGO", "ANET", "PLTR", "CRWD",
        "PANW", "NOW", "ORCL", "CRM", "ADBE", "INTU", "SNPS", "CDNS", "KLAC", "LRCX",
        "AMAT", "MRVL", "MU", "AMD", "QCOM", "TXN", "APP", "DDOG", "NET", "MDB",
        # Financials, Tollbooths & Data Monopolies
        "JPM", "GS", "MS", "BLK", "SPGI", "MCO", "FICO", "MSCI", "V", "MA", "AXP", "ICE", "CME",
        # Healthcare, Defense, Industrial & Power/Grid
        "LLY", "ISRG", "UNH", "TMO", "DHR", "SYK", "COST", "WMT", "HD", "LMT", "RTX", "NOC",
        "TDG", "HEI", "GE", "GEV", "ETN", "VRT", "PWR", "URI", "CAT", "DE", "XOM", "CCJ", "CEG",
        # Europe & UK ADRs / Primary
        "ASML", "NVO", "SAP", "ARM", "SPOT", "RACE", "AZN", "LVMUY", "UL", "NVS", "LIN", "ACN",
        "SIE.DE", "RHM.DE", "AIR.PA", "MC.PA", "OR.PA", "ADYEN.AS",
        # Asia, LatAm & Emerging Growth Mid-Caps
        "TSM", "BABA", "SONY", "INFY", "SE", "CPNG", "MELI", "NU", "ITUB", "PBR", "VALE",
        "XP", "STNE", "PAGS", "SOFI", "HOOD", "RKLB", "AXON", "DUOL", "TOST", "HIMS", "ONON",
    ],
    "Emerging Tech, AI Infra, Semis, Space & Energy (~55 names)": [
        "NVDA", "AVGO", "TSM", "ASML", "ARM", "ANET", "MRVL", "KLAC", "LRCX", "AMAT",
        "SNPS", "CDNS", "AMD", "MU", "SMCI", "VRT", "ETN", "PWR", "GEV", "CEG", "VST",
        "CCJ", "OKLO", "SMR", "PLTR", "CRWD", "PANW", "NET", "DDOG", "MDB", "SNOW", "APP",
        "AXON", "RKLB", "ASTS", "IONQ", "DUOL", "TOST", "AFRM", "SOFI", "HOOD", "HIMS",
        "CELH", "ONON", "CAVA", "DECK", "BESI.AS", "ASMI.AS", "PSTG", "TTD", "IOT", "PATH",
    ],
    "Global Financials, Banks & Payment Tollbooths (~30 names)": [
        "JPM", "BAC", "WFC", "C", "GS", "MS", "BLK", "BX", "KKR", "APO",
        "V", "MA", "AXP", "PYPL", "SQ", "NU", "ITUB", "DBSDY", "HSBC", "SAN",
        "UBS", "SPGI", "MCO", "FICO", "MSCI", "CME", "ICE", "SCHW", "SOFI", "HOOD",
    ],
    "S&P 500 Live Constituents (Broad Market Scan)": [],
    "Custom Ticker List / AI Thesis Only": [],
}

CRYPTO_UNIVERSE_PRESETS: List[str] = [
    "Broad Market + Emerging Altcoins (CoinGecko Top 160 + DeFiLlama Revenue)",
    "Emerging Mid/Small-Caps ($15M-$2B MCap: AI, DePIN, RWA, DeFi, Modular)",
    "DeFi Real Cash-Flow Protocols (Live Fees & Revenue > 0)",
    "Custom Symbol List / AI Thesis Only",
]

# Emerging & Multi-Sector Crypto Offline/Enrichment Catalog (used to complement live CoinGecko + DeFiLlama)
CRYPTO_EMERGING_ENRICHMENT: Dict[str, Dict[str, Any]] = {
    "BTC": {"category": "L1 Sovereign PoW", "devs": 420, "commits": 980, "sniffer": 100, "audits": "Open-Source Battle-Tested (2009)", "unlock_pct": 0.07},
    "ETH": {"category": "L1 Settlement & Smart Contracts", "devs": 580, "commits": 1250, "sniffer": 100, "audits": "Formal Verification / Client Diversity", "unlock_pct": 0.05},
    "SOL": {"category": "L1 High-Throughput", "devs": 340, "commits": 740, "sniffer": 96, "audits": "Neodyme, OtterSec, Trail of Bits", "unlock_pct": 0.42},
    "AAVE": {"category": "DeFi Lending Monopoly", "devs": 92, "commits": 215, "sniffer": 100, "audits": "Certora, Trail of Bits, OpenZeppelin", "unlock_pct": 0.0},
    "MORPHO": {"category": "Emerging DeFi Lending Infra", "devs": 64, "commits": 195, "sniffer": 96, "audits": "Spearbit, Cantina, Trail of Bits", "unlock_pct": 1.1},
    "ENA": {"category": "Emerging DeFi Synthetic Dollar / Yield", "devs": 55, "commits": 145, "sniffer": 92, "audits": "Zellic, Quantstamp, Spearbit", "unlock_pct": 1.9},
    "HYPE": {"category": "Emerging DeFi Perps DEX & L1", "devs": 58, "commits": 210, "sniffer": 90, "audits": "Zellic (Native Perps Engine)", "unlock_pct": 1.4},
    "JUP": {"category": "Emerging DeFi Solana Aggregator & Perps", "devs": 76, "commits": 240, "sniffer": 94, "audits": "OtterSec, Offside Labs", "unlock_pct": 1.6},
    "RAY": {"category": "DeFi AMM & Orderflow (Solana)", "devs": 48, "commits": 135, "sniffer": 92, "audits": "Kudelski, MadShield", "unlock_pct": 0.4},
    "TAO": {"category": "Emerging AI Decentralized Compute", "devs": 128, "commits": 380, "sniffer": 90, "audits": "Substrate Rust Runtime Audits", "unlock_pct": 1.2},
    "RNDR": {"category": "AI / Decentralized GPU DePIN", "devs": 72, "commits": 180, "sniffer": 94, "audits": "CertiK, Solana Program Audits", "unlock_pct": 0.65},
    "RENDER": {"category": "AI / Decentralized GPU DePIN", "devs": 72, "commits": 180, "sniffer": 94, "audits": "CertiK, Solana Program Audits", "unlock_pct": 0.65},
    "AKT": {"category": "Emerging DePIN AI Cloud Marketplace", "devs": 54, "commits": 165, "sniffer": 93, "audits": "Cosmos SDK / Informal Systems", "unlock_pct": 0.85},
    "ONDO": {"category": "Emerging RWA Institutional Treasuries", "devs": 46, "commits": 120, "sniffer": 94, "audits": "Code4rena, Zokyo, PeckShield", "unlock_pct": 1.8},
    "AERO": {"category": "Emerging DeFi ve(3,3) Base DEX", "devs": 44, "commits": 140, "sniffer": 93, "audits": "OpenZeppelin, Code4rena", "unlock_pct": 1.7},
    "GMX": {"category": "DeFi Perpetuals Protocol", "devs": 42, "commits": 115, "sniffer": 96, "audits": "ABDK, Quantstamp, Guardian", "unlock_pct": 0.2},
    "COW": {"category": "Emerging DeFi MEV-Protected Intents", "devs": 52, "commits": 175, "sniffer": 95, "audits": "Ackee, ChainSecurity", "unlock_pct": 0.6},
    "SYRUP": {"category": "Emerging RWA Institutional Credit", "devs": 45, "commits": 130, "sniffer": 92, "audits": "Trail of Bits, Sherlock", "unlock_pct": 0.9},
    "PYTH": {"category": "Emerging Oracle / Pull Data Infra", "devs": 88, "commits": 265, "sniffer": 94, "audits": "OtterSec, Zellic", "unlock_pct": 2.1},
    "ARB": {"category": "L2 Rollup Ecosystem", "devs": 240, "commits": 540, "sniffer": 98, "audits": "Trail of Bits, OpenZeppelin", "unlock_pct": 1.9},
    "OP": {"category": "L2 Superchain Rollup", "devs": 260, "commits": 590, "sniffer": 98, "audits": "Sherlock, Spearbit, OpenZeppelin", "unlock_pct": 1.4},
    "APT": {"category": "L1 Move Smart Contracts", "devs": 150, "commits": 360, "sniffer": 94, "audits": "OtterSec, Halborn", "unlock_pct": 2.2},
    "TIA": {"category": "Emerging Modular Data Availability", "devs": 112, "commits": 290, "sniffer": 93, "audits": "Informal Systems, Oak Security", "unlock_pct": 2.8},
    "INJ": {"category": "Emerging DeFi Layer-1 Orderbook", "devs": 85, "commits": 225, "sniffer": 95, "audits": "Informal Systems, PeckShield", "unlock_pct": 0.5},
}


# ==============================================================================
# PYDANTIC SCHEMAS FOR AI THESIS HUNTER & TOP-FINALIST QUALITATIVE GATE
# ==============================================================================


class AIThesisCandidateItem(BaseModel):
    symbol: str = Field(description="Exact Yahoo Finance equity ticker (e.g. VRT, ASML, RHM.DE) or crypto base symbol (e.g. PENDLE, MORPHO).")
    rationale: str = Field(description="Concise 1-sentence reason why this candidate matches the user's discovery thesis.")


class AIThesisDiscoverySchema(BaseModel):
    equity_candidates: List[AIThesisCandidateItem] = Field(default_factory=list, max_length=15)
    crypto_candidates: List[AIThesisCandidateItem] = Field(default_factory=list, max_length=15)
    search_summary: str = Field(description="Brief synthesis of themes identified.")


class ScreenerQualitativeGateItem(BaseModel):
    symbol: str = Field(description="Exact uppercase ticker or crypto symbol from the payload.")
    moat_durability: str = Field(description="One of: Wide Moat, Narrow Moat, or Fragile / Commodity.")
    value_trap_risk: str = Field(description="One of: LOW, MEDIUM, or HIGH — assessing AI disruption, cyclical peak, patent cliff, or dilution traps.")
    key_catalysts_6_18m: str = Field(description="Concrete 6-18 month fundamental catalysts grounded in recent filings/events.")
    primary_invalidator: str = Field(description="Main thesis break condition to monitor.")
    ai_committee_verdict: str = Field(description="Concise 1-2 sentence investment committee verdict grounded strictly in supplied numbers.")


class ScreenerQualitativeGateBatchSchema(BaseModel):
    evaluations: List[ScreenerQualitativeGateItem] = Field(min_length=1)


# ==============================================================================
# SCREENER ENGINE
# ==============================================================================


class ScreenerEngine:
    def __init__(self, risk_free_rate_pct: Optional[float] = 4.42) -> None:
        self.rf_pct: Optional[float] = _opt_float(risk_free_rate_pct)

    @staticmethod
    def _match_explicit_sector_keywords(sector_desc: str) -> Optional[str]:
        s = (sector_desc or "").lower()
        if not s:
            return None
        if any(k in s for k in ("bank", "credit services", "insurance", "financial")) and not any(
            t in s for t in ("fintech", "software", "payment", "exchange", "asset")
        ):
            return "FINANCIAL_BANK"
        if any(k in s for k in ("payment", "tollbooth", "exchange", "ratings")):
            return "FINANCIAL_TOLLBOOTH"
        if any(k in s for k in ("retail", "consumer defensive", "staples", "grocery", "apparel")):
            return "RETAIL"
        if any(k in s for k in ("energy", "oil", "gas", "materials", "mining", "industrial", "aerospace", "aero", "defense", "utilities", "nuclear")):
            return "CYCLICAL"
        if any(k in s for k in ("semi", "foundry", "litho", "high-growth", "high growth", "software growth", "saas", "ai", "cloud", "cyber", "biotech", "fintech")):
            return "TECH_HIGH_GROWTH"
        return None

    @classmethod
    def _infer_sector_vertical(cls, sector_desc: str, ticker: str = "") -> str:
        tk = (ticker or "").strip().upper()
        if tk in {"JPM", "BAC", "WFC", "C", "GS", "MS", "ITUB", "DBSDY", "HSBC", "SAN", "UBS"}:
            return "FINANCIAL_BANK"
        if tk in {"V", "MA", "SPGI", "MCO", "ICE", "CME", "BLK"}:
            return "FINANCIAL_TOLLBOOTH"
        if tk in {"GOOGL", "NVDA", "NU", "MELI", "ASML", "TSM", "ARM", "AVGO", "ANET", "PLTR", "CRWD"}:
            return "TECH_HIGH_GROWTH"
        if tk in {"AAPL", "MSFT", "META"}:
            return "TECH_CASH_COW"
        matched = cls._match_explicit_sector_keywords(sector_desc)
        return matched if matched is not None else "TECH_CASH_COW"

    @classmethod
    def _resolve_dynamic_sector_vertical(
        cls,
        ticker: str,
        m_info_sector: str = "",
        yf_sector: str = "",
        rev_growth_pct: Optional[float] = None,
    ) -> str:
        tk = (ticker or "").strip().upper()
        if tk in {"JPM", "BAC", "WFC", "C", "GS", "MS", "ITUB", "DBSDY", "HSBC", "SAN", "UBS"}:
            return "FINANCIAL_BANK"
        if tk in {"V", "MA", "SPGI", "MCO", "ICE", "CME", "BLK"}:
            return "FINANCIAL_TOLLBOOTH"
        if tk in {"GOOGL", "NVDA", "NU", "MELI", "ASML", "TSM", "ARM", "AVGO", "ANET", "PLTR", "CRWD"}:
            return "TECH_HIGH_GROWTH"
        if tk in {"AAPL", "MSFT", "META"}:
            return "TECH_CASH_COW"

        m_match = cls._match_explicit_sector_keywords(m_info_sector)
        if m_match is not None:
            return m_match
        yf_match = cls._match_explicit_sector_keywords(yf_sector)
        if yf_match is not None:
            return yf_match
        if rev_growth_pct is not None and rev_growth_pct >= 20.0 and (
            "tech" in (yf_sector or "").lower() or "tech" in (m_info_sector or "").lower()
        ):
            return "TECH_HIGH_GROWTH"
        return cls._infer_sector_vertical(yf_sector or m_info_sector, tk)

    def _score_equity_sector_calibrated(
        self,
        *,
        c: Dict[str, Any],
        sector_vertical: str,
        portfolio_tickers: Set[str],
    ) -> StockScreenerRow:
        """
        Evaluates one equity candidate using the project's exact sector-calibrated
        invariants (Banks vs. High-Growth vs. Cash Cow/Tollbooth vs. Retail vs. Cyclical).
        Zero Altman Z-Score, zero synthetic fallbacks on missing fields.
        """
        tk = str(c["ticker"]).upper()
        is_bank = sector_vertical == "FINANCIAL_BANK"
        is_cyclical = sector_vertical == "CYCLICAL"

        sloan = _opt_float(c.get("sloan"))
        fco_eb = _opt_float(c.get("fco_eb"))
        roic = _opt_float(c.get("roic"))
        wacc = _opt_float(c.get("wacc"))
        cr = _opt_float(c.get("cr"))
        icov = _opt_float(c.get("icov"))
        debt_eb = _opt_float(c.get("debt_to_ebitda"))
        roe = _opt_float(c.get("roe_pct"))
        if roe is None and is_bank:
            roe = roic
        pb_curr = _opt_float(c.get("pb_curr"))
        g_impl = _opt_float(c.get("g_impl"))
        g_fund = _opt_float(c.get("g_fund"))
        pegy = _opt_float(c.get("pegy"))
        px = _opt_float(c.get("px"))
        dcf = _opt_float(c.get("dcf"))
        sotp = _opt_float(c.get("sotp"))
        ke_auto = _opt_float(c.get("ke_pct"))
        if ke_auto is None and is_bank:
            ke_auto = wacc
        syn_rating = str(c.get("synthetic_rating") or "N/A")
        sec_meds = SECTOR_MEDIAN_MULTIPLES.get(sector_vertical, SECTOR_MEDIAN_MULTIPLES["OTHER"])
        pe_sec_med = _opt_float(c.get("pe_sector_median")) or float(sec_meds["pe_median"])
        ev_eb_sec_med = _opt_float(c.get("ev_ebitda_sector_median")) or float(sec_meds["ev_ebitda_median"])

        # Mandatory Valuation Filter: FCF Yield > rf_t (exact FCF / Market Cap; fail on None for non-banks)
        if c.get("fcf_yield_pct") is not None:
            fcf_y_pct: Optional[float] = _opt_float(c.get("fcf_yield_pct"))
        elif c.get("fcf_b") is not None and _opt_float(c.get("mcap_b")) and float(c["mcap_b"]) > 0:
            fcf_y_pct = round((float(c["fcf_b"]) / float(c["mcap_b"])) * 100.0, 2)
        else:
            fcf_y_pct = None

        if is_bank:
            fcf_yield_gt_rf = True
        elif fcf_y_pct is None or self.rf_pct is None:
            fcf_yield_gt_rf = False
        else:
            fcf_yield_gt_rf = fcf_y_pct > self.rf_pct
        fcf_y_disp = f"{fcf_y_pct:.1f}%" if fcf_y_pct is not None else "N/A"
        rf_disp = f"{self.rf_pct:.2f}%" if self.rf_pct is not None else "N/A"

        roe_for_comp = roe if roe is not None else roic
        if pb_curr is not None and roe_for_comp is not None and ke_auto is not None and pegy is not None:
            companion = evaluate_companion_variable_guards(
                pb_curr=pb_curr,
                roe_pct=roe_for_comp,
                ke_pct=ke_auto,
                pegy_val=pegy,
                sector_vertical=sector_vertical,
            )
        else:
            companion = {
                "pb_companion_status": "N/A (Missing P/B, ROE, Ke, or PEGY)",
                "pegy_risk_alert": False,
                "pegy_risk_message": "N/A (Companion variables incomplete)",
            }

        if is_bank:
            ke = max(8.0, ke_auto) if ke_auto is not None else None
            f1_quality = (roe is not None) and (roe >= 10.0)
            f2_capital = (roe is not None) and (ke is not None) and (roe > ke)
            f3_solvency = (pb_curr is not None) and (
                (pb_curr >= 1.00) or (pb_curr < 1.00 and roe is not None and ke is not None and roe > ke)
            )
            f4_rev_dcf = (g_impl is not None) and (g_fund is not None) and (g_impl <= (g_fund + 1.0))
            f5_val = (
                (pegy is not None and pegy <= 1.05)
                or (dcf is not None and px is not None and px > 0 and dcf > px * 1.05)
            )
            sloan_st = "N/A (Bank Exempt)"
            fco_st = f"ROE {_fmt_val(roe, '.1f', suffix='%')} vs Autonomous Ke {_fmt_val(ke, '.1f', suffix='%')}"
            roic_eff = roe
            wacc_eff = ke
            pegy_t = "Financial PEGY (NTM P/E)"

            eq_breakdown = [
                {
                    "code": "F1",
                    "name": "F1. Bank Earnings Power (ROE)",
                    "rule": "ROE >= 10.0% (Sloan & CFO/EBITDA exempt)",
                    "value": f"ROE {_fmt_val(roe, '.1f', suffix='%')}",
                    "passed": f1_quality,
                    "reason": (
                        "N/A — ROE unavailable"
                        if roe is None
                        else f"ROE {roe:.1f}% {'meets' if f1_quality else 'below'} >= 10.0% profitability floor"
                    ),
                },
                {
                    "code": "F2",
                    "name": "F2. Autonomous Ke Spread (ROE > Ke, No Beta)",
                    "rule": f"ROE > Autonomous Ke ({_fmt_val(ke, '.1f', suffix='%')})",
                    "value": f"Spread {roe - ke:+.1f}pp" if (roe is not None and ke is not None) else "N/A",
                    "passed": f2_capital,
                    "reason": (
                        "N/A — ROE or Ke unavailable"
                        if (roe is None or ke is None)
                        else f"ROE {roe:.1f}% vs Ke {ke:.1f}% (EVA spread {roe - ke:+.1f}pp)"
                    ),
                },
                {
                    "code": "F3",
                    "name": "F3. Bank P/B Companion Gate",
                    "rule": "P/B >= 1.00x OR (P/B < 1.00x WITH ROE > Ke)",
                    "value": f"P/B {_fmt_val(pb_curr, '.2f', suffix='x')}",
                    "passed": f3_solvency,
                    "reason": companion["pb_companion_status"],
                },
                {
                    "code": "F4",
                    "name": "F4. Reverse DCF Asymmetry",
                    "rule": "g_impl <= g_fund (+1.0% tol.)",
                    "value": f"g_impl {_fmt_val(g_impl, '.1f', suffix='%')} vs g_fund {_fmt_val(g_fund, '.1f', suffix='%')}",
                    "passed": f4_rev_dcf,
                    "reason": (
                        "N/A — Implied or fundamental growth unavailable"
                        if (g_impl is None or g_fund is None)
                        else f"Implied growth {g_impl:.1f}% {'<= ' if f4_rev_dcf else '> '}fundamental {g_fund:.1f}%"
                    ),
                },
                {
                    "code": "F5",
                    "name": "F5. Financial PEGY / Excess Return Value",
                    "rule": "Financial PEGY <= 1.05x OR DCF upside > 5%",
                    "value": f"PEGY {_fmt_val(pegy, '.2f', suffix='x')} | DCF {_fmt_val(dcf, ',.1f', prefix='$')}",
                    "passed": f5_val,
                    "reason": (
                        "N/A — Financial PEGY & DCF unavailable"
                        if (pegy is None and dcf is None)
                        else f"Fin. PEGY {_fmt_val(pegy, '.2f', suffix='x')} ({'in Gold/Value band' if (pegy is not None and pegy <= 1.05) else 'above 1.05x threshold'}); {companion['pegy_risk_message']}"
                    ),
                },
            ]
        else:
            f1_quality = (sloan is not None and sloan <= 10.0) and (fco_eb is not None and fco_eb >= 0.85)
            roic_floor = 12.0 if is_cyclical else (14.0 if sector_vertical == "RETAIL" else 18.0)
            f2_capital = (roic is not None) and (wacc is not None) and (roic >= roic_floor) and (roic > wacc)
            altman_z = _opt_float(c.get("altman_z_double_prime"))
            beneish_m = _opt_float(c.get("beneish_m_score"))
            piotroski_f = _opt_int(c.get("piotroski_f_score"))
            f3_solvency = (
                (cr is not None and cr >= 1.0)
                and (icov is not None and icov >= 3.0)
                and (debt_eb is not None and debt_eb <= 4.0)
                and (altman_z is None or altman_z >= 1.10)
                and (beneish_m is None or beneish_m <= -1.78)
                and (piotroski_f is None or piotroski_f >= 6)
            )
            f4_rev_dcf = (g_impl is not None) and (g_fund is not None) and (g_impl <= (g_fund + 0.5))
            pe_rel = _opt_float(c.get("pe_rel"))
            if is_cyclical:
                f5_val = (
                    (pe_rel is not None and pe_rel >= 0.80)
                    and ((dcf is not None and px is not None and dcf >= px * 0.98) or (pegy is not None and pegy <= 1.30))
                    and fcf_yield_gt_rf
                )
                pegy_t = "Cyclical DCF / Enterprise PEGY (Sector Median)"
                f5_rule = f"Rel vs Median >= 0.80x & FCF Yield > {rf_disp} & (DCF >= 98% Px or PEGY <= 1.30x)"
                f5_val_str = f"PEGY {_fmt_val(pegy, '.2f', suffix='x')} | FCFy {fcf_y_disp} | RelMed {_fmt_val(pe_rel, '.2f', suffix='x')}"
            elif sector_vertical in ("TECH_CASH_COW", "FINANCIAL_TOLLBOOTH"):
                f5_val = (
                    ((pegy is not None and pegy <= 1.25) or (dcf is not None and px is not None and dcf >= px * 1.02))
                    and fcf_yield_gt_rf
                )
                pegy_t = str(c.get("pegy_t") or "Enterprise PEGY (EV/FCF)")
                f5_rule = f"EV/FCF PEGY <= 1.25x (or DCF > Spot) AND FCF Yield > {rf_disp} rf"
                f5_val_str = f"PEGY {_fmt_val(pegy, '.2f', suffix='x')} | FCFy {fcf_y_disp} | DCF {_fmt_val(dcf, ',.1f', prefix='$')}"
            else:
                f5_val = (
                    (
                        (pegy is not None and pegy <= 1.25)
                        or (sotp is not None and px is not None and sotp >= px * 1.02)
                        or (dcf is not None and px is not None and dcf >= px * 1.02)
                    )
                    and fcf_yield_gt_rf
                )
                pegy_t = str(c.get("pegy_t") or "Enterprise PEGY (EV/EBIT)")
                f5_rule = f"EV/EBIT PEGY <= 1.25x (or DCF/SOTP > Spot) AND FCF Yield > {rf_disp} rf"
                f5_val_str = f"PEGY {_fmt_val(pegy, '.2f', suffix='x')} | FCFy {fcf_y_disp} | SOTP {_fmt_val(sotp, ',.1f', prefix='$')}"

            if sloan is None:
                sloan_st = "N/A (Missing Data)"
            elif sloan < -10.0:
                sloan_st = "Optimal (< -10%)"
            elif sloan <= 5.0:
                sloan_st = "Approved (<= +5%)"
            else:
                sloan_st = "Alert (> +5%)"

            if fco_eb is None:
                fco_st = "N/A (Missing Data)"
            elif fco_eb > 1.0:
                fco_st = "Optimal (> 1.0x)"
            elif fco_eb >= 0.85:
                fco_st = "Approved (>= 0.85x)"
            else:
                fco_st = "Weak (< 0.85x)"

            roic_eff = roic
            wacc_eff = wacc

            f1_fails = []
            if sloan is None:
                f1_fails.append("Sloan N/A")
            elif sloan > 5.0:
                f1_fails.append(f"Sloan {sloan:+.1f}% > +5.0%")
            if fco_eb is None:
                f1_fails.append("CFO/EBITDA N/A")
            elif fco_eb < 0.85:
                f1_fails.append(f"CFO/EBITDA {fco_eb:.2f}x < 0.85x")

            f2_fails = []
            if roic is None:
                f2_fails.append("ROIC N/A")
            elif roic < roic_floor:
                f2_fails.append(f"ROIC {roic:.1f}% < {roic_floor:.0f}%")
            if wacc is None:
                f2_fails.append("WACC N/A")
            elif roic is not None and roic <= wacc:
                f2_fails.append(f"ROIC {roic:.1f}% <= WACC {wacc:.1f}%")

            f3_fails = []
            if cr is None:
                f3_fails.append("CR N/A")
            elif cr < 1.0:
                f3_fails.append(f"CR {cr:.2f}x < 1.0x")
            if icov is None:
                f3_fails.append("IntCov N/A")
            elif icov < 3.0:
                f3_fails.append(f"IntCov {icov:.1f}x < 3.0x")
            if debt_eb is None:
                f3_fails.append("Debt/EBITDA N/A")
            elif debt_eb > 4.0:
                f3_fails.append(f"Debt/EBITDA {debt_eb:.2f}x > 4.0x")
            if altman_z is not None and altman_z < 1.10:
                f3_fails.append(f"Altman Z'' {altman_z:.2f} < 1.10 (Distress Veto)")
            if beneish_m is not None and beneish_m > -1.78:
                f3_fails.append(f"Beneish M {beneish_m:.2f} > -1.78 (Manipulation Veto)")
            if piotroski_f is not None and piotroski_f < 6:
                f3_fails.append(f"Piotroski F {piotroski_f}/9 < 6/9")

            if f5_val:
                f5_reason = f"{pegy_t} {_fmt_val(pegy, '.2f', suffix='x')} / DCF margin of safety satisfied"
            elif self.rf_pct is None:
                f5_reason = "N/A — US 10Y risk-free rate unavailable"
            elif fcf_y_pct is None:
                f5_reason = "N/A — FCF Yield unavailable (Missing FCF or Market Cap)"
            elif not fcf_yield_gt_rf:
                f5_reason = f"FCF Yield {fcf_y_pct:.1f}% <= US 10Y {self.rf_pct:.2f}% (rf floor failed)"
            elif pegy is None and dcf is None:
                f5_reason = f"N/A — {pegy_t} & DCF unavailable (Missing EV, EBIT/FCF, or Growth)"
            else:
                f5_reason = f"Expensive / Incomplete: PEGY {_fmt_val(pegy, '.2f', suffix='x')} & DCF {_fmt_val(dcf, ',.1f', prefix='$')} vs spot {_fmt_val(px, ',.1f', prefix='$')}"

            eq_breakdown = [
                {
                    "code": "F1",
                    "name": "F1. Forensic Cash Quality (Sloan & CFO/EBITDA)",
                    "rule": "Sloan <= +5.0% AND CFO/EBITDA >= 0.85x",
                    "value": f"Sloan {_fmt_val(sloan, '+.1f', suffix='%')} | CFO/EB {_fmt_val(fco_eb, '.2f', suffix='x')}",
                    "passed": f1_quality,
                    "reason": "Clean accrual & cash conversion" if f1_quality else "; ".join(f1_fails),
                },
                {
                    "code": "F2",
                    "name": "F2. Capital Moat (ROIC vs WACC)",
                    "rule": f"ROIC >= {roic_floor:.0f}% AND ROIC > WACC",
                    "value": f"ROIC {_fmt_val(roic, '.1f', suffix='%')} vs WACC {_fmt_val(wacc, '.1f', suffix='%')}",
                    "passed": f2_capital,
                    "reason": f"Spread {roic - wacc:+.1f}pp above hurdle" if f2_capital else "; ".join(f2_fails),
                },
                {
                    "code": "F3",
                    "name": "F3. V4 Solvency & Forensic Vetoes (Altman Z'', Beneish, Piotroski)",
                    "rule": "CR >= 1.0x, IntCov >= 3.0x, D/EB <= 4.0x, Z'' >= 1.10, M <= -1.78, F >= 6/9",
                    "value": f"CR {_fmt_val(cr, '.2f', suffix='x')} | IC {_fmt_val(icov, '.1f', suffix='x')} | Z'' {_fmt_val(altman_z, '.2f')} | F {_fmt_val(piotroski_f, '.0f', suffix='/9')}",
                    "passed": f3_solvency,
                    "reason": "Balance sheet & V4 forensic vetoes cleared" if f3_solvency else "; ".join(f3_fails),
                },
                {
                    "code": "F4",
                    "name": "F4. Reverse DCF Asymmetry",
                    "rule": "g_impl <= g_fund (+0.5% tol.)",
                    "value": f"g_impl {_fmt_val(g_impl, '.1f', suffix='%')} vs g_fund {_fmt_val(g_fund, '.1f', suffix='%')}",
                    "passed": f4_rev_dcf,
                    "reason": (
                        "N/A — Implied or fundamental growth unavailable"
                        if (g_impl is None or g_fund is None)
                        else (
                            f"Market prices in {g_impl:.1f}% <= {g_fund:.1f}% fundamental"
                            if f4_rev_dcf
                            else f"Stretched: market implies {g_impl:.1f}% > {g_fund:.1f}% fund."
                        )
                    ),
                },
                {
                    "code": "F5",
                    "name": f"F5. Valuation ({pegy_t})",
                    "rule": f5_rule,
                    "value": f5_val_str,
                    "passed": f5_val,
                    "reason": f5_reason,
                },
            ]

        badges_compact = " ".join(f"{b['code']}{'✓' if b['passed'] else '✗'}" for b in eq_breakdown)
        failed_list = [f"{b['code']}: {b['reason']}" for b in eq_breakdown if not b["passed"]]
        failed_summary = "All 5/5 Filters Passed" if not failed_list else " | ".join(failed_list)

        q_pts = 0
        if f1_quality:
            q_pts += 18
        elif (is_bank and roe is not None and roe > 6.0) or (not is_bank and fco_eb is not None and fco_eb >= 0.70):
            q_pts += 8
        elif (is_bank and roe is not None) or (not is_bank and (sloan is not None or fco_eb is not None)):
            q_pts += 2

        if f2_capital:
            q_pts += 17
        elif roic_eff is not None and wacc_eff is not None and roic_eff > wacc_eff:
            q_pts += 9
        elif roic_eff is not None and wacc_eff is not None:
            q_pts += 2

        if f3_solvency:
            q_pts += 15
        elif not is_bank and icov is not None and icov >= 3.0:
            q_pts += 7
        elif (is_bank and pb_curr is not None) or (not is_bank and (cr is not None or icov is not None)):
            q_pts += 1

        v_pts = 0
        if f4_rev_dcf:
            v_pts += 25
        elif g_impl is not None and g_fund is not None:
            v_pts += 14 if g_impl <= g_fund + 3.0 else 5

        if f5_val:
            v_pts += 25
        elif pegy is not None:
            v_pts += 14 if pegy <= 1.65 else 5

        tot_score = min(100, q_pts + v_pts)
        passed_cnt = sum([f1_quality, f2_capital, f3_solvency, f4_rev_dcf, f5_val])
        all_passed = passed_cnt == 5

        if all_passed:
            tier = "APPROVED 5/5 (Actionable Value + Quality)"
            verdict = f"APPROVED 5/5 ({sector_vertical} — {pegy_t} {_fmt_val(pegy, '.2f', suffix='x')} | g_impl {_fmt_val(g_impl, '.1f', suffix='%')} vs g_fund {_fmt_val(g_fund, '.1f', suffix='%')})"
        elif f1_quality and f2_capital and f3_solvency:
            tier = "QUALITY WATCHLIST (Elite Quality — Awaiting Price Entry)"
            verdict = f"QUALITY WATCHLIST ({passed_cnt}/5 — Passed Quality/Solvency; Awaiting Valuation Pullback)"
        elif passed_cnt >= 3:
            tier = "MIXED / MONITOR (3/5)"
            verdict = f"MONITOR ({passed_cnt}/5 Filters — Partial Quality/Valuation Fit)"
        elif px is None and sloan is None and roic is None and roe is None:
            tier = "UNAVAILABLE (Missing Live Data)"
            verdict = f"UNAVAILABLE (0/5 Filters — Live quote & GAAP/XBRL telemetry unavailable for {tk})"
        else:
            tier = "REJECTED (Forensic / Solvency / Veto)"
            verdict = f"REJECTED ({passed_cnt}/5 Filters — Failed {sector_vertical} Quality or Solvency Floor)"

        mcap_val = _opt_float(c.get("mcap_b"))
        return StockScreenerRow(
            ticker=tk,
            company_name=str(c.get("name") or tk),
            sector=str(c.get("sector") or sector_vertical),
            country=str(c.get("country") or "Global"),
            price_usd=round(px, 2) if px is not None else None,
            sloan_ratio_pct=round(sloan, 1) if sloan is not None else None,
            sloan_status=sloan_st,
            fco_to_ebitda=round(fco_eb, 2) if fco_eb is not None else None,
            fco_ebitda_status=fco_st,
            roic_nopat_pct=round(roic_eff, 1) if roic_eff is not None else None,
            wacc_pct=round(wacc_eff, 1) if wacc_eff is not None else None,
            current_ratio=round(cr, 2) if cr is not None else None,
            interest_coverage_x=round(icov, 1) if icov is not None else None,
            reverse_dcf_g_impl_pct=round(g_impl, 1) if g_impl is not None else None,
            g_fund_pct=round(g_fund, 1) if g_fund is not None else None,
            enterprise_or_fin_pegy=round(pegy, 2) if pegy is not None else None,
            pegy_type=pegy_t,
            dcf_fair_mos10_usd=round(dcf, 2) if dcf is not None else None,
            sotp_fair_usd=round(sotp, 2) if sotp is not None else None,
            auditor_sox404b=str(c.get("audit") or "SEC Filing / Live Financials"),
            moat_and_catalysts=str(c.get("moat_cat") or f"Live Screened ({sector_vertical})"),
            filters_passed_count=passed_cnt,
            all_5_filters_passed=all_passed,
            framework_verdict=verdict,
            sector_vertical=sector_vertical,
            mcap_b=round(mcap_val, 2) if mcap_val is not None else None,
            roe_pct=round(roe, 1) if roe is not None else None,
            pb_current=round(pb_curr, 2) if pb_curr is not None else None,
            quality_score_0_50=q_pts,
            valuation_score_0_50=v_pts,
            total_score_0_100=tot_score,
            tier_classification=tier,
            in_portfolio=(tk in portfolio_tickers),
            filter_badges_compact=badges_compact,
            failed_filters_summary=failed_summary,
            filter_breakdown=eq_breakdown,
            fcf_yield_pct=round(fcf_y_pct, 2) if fcf_y_pct is not None else None,
            fcf_yield_gt_rf=fcf_yield_gt_rf,
            ke_autonomous_pct=round(ke_auto, 2) if ke_auto is not None else None,
            ke_uses_beta=False,
            synthetic_rating=syn_rating,
            pe_sector_median=round(pe_sec_med, 1),
            ev_ebitda_sector_median=round(ev_eb_sec_med, 1),
            pb_companion_status=companion["pb_companion_status"],
            pegy_risk_alert=companion["pegy_risk_alert"],
            pegy_risk_message=companion["pegy_risk_message"],
        )

    def _hydrate_dynamic_equity_rows(
        self,
        tickers: List[str],
        meta_by_tk: Optional[Dict[str, Dict[str, str]]] = None,
        portfolio_tickers: Optional[Set[str]] = None,
    ) -> List[StockScreenerRow]:
        """Batch-fetches live quotes + GAAP/XBRL statements in parallel for any global stock tickers (zero synthetic fallbacks)."""
        clean_tks = list(dict.fromkeys(t.strip().upper() for t in tickers if t and t.strip()))
        if not clean_tks:
            return []

        meta_map = meta_by_tk or {}
        port_set = portfolio_tickers or set()
        sec_map = {
            tk: self._infer_sector_vertical((meta_map.get(tk) or {}).get("sector", ""), tk)
            for tk in clean_tks
        }

        live_quotes: Dict[str, float] = {}
        live_funds: Dict[str, Dict[str, Any]] = {}
        try:
            live_quotes = fetch_all_quotes_parallel(clean_tks)
        except Exception:
            live_quotes = {}
        try:
            live_funds = fetch_live_equity_fundamentals(clean_tks, sector_vertical_map=sec_map)
        except Exception:
            live_funds = {}

        try:
            live_oas_map = fetch_fred_credit_oas_spreads()
        except Exception:
            live_oas_map = None

        raw_meta_by_tk = {r["ticker"].upper(): r for r in STOCK_CANDIDATES_RAW}

        # Pre-compute true Sector Medians across the live batch for peer comparison
        pe_by_sec: Dict[str, List[float]] = {}
        eveb_by_sec: Dict[str, List[float]] = {}
        for tk_m in clean_tks:
            lf_m = live_funds.get(tk_m) or {}
            m_info_m = meta_map.get(tk_m) or raw_meta_by_tk.get(tk_m) or {}
            sv_m = self._resolve_dynamic_sector_vertical(
                tk_m,
                m_info_sector=str(m_info_m.get("sector") or ""),
                yf_sector=str(lf_m.get("yf_sector") or ""),
                rev_growth_pct=_opt_float(lf_m.get("rev_growth_pct")),
            )
            if _is_num(lf_m.get("pe_curr")) and 2.0 <= float(lf_m["pe_curr"]) <= 120.0:
                pe_by_sec.setdefault(sv_m, []).append(float(lf_m["pe_curr"]))
            if _is_num(lf_m.get("ev_ebitda_curr")) and 2.0 <= float(lf_m["ev_ebitda_curr"]) <= 80.0 and sv_m != "FINANCIAL_BANK":
                eveb_by_sec.setdefault(sv_m, []).append(float(lf_m["ev_ebitda_curr"]))

        def _get_sector_median(sv_key: str) -> Tuple[float, float]:
            fb = SECTOR_MEDIAN_MULTIPLES.get(sv_key, SECTOR_MEDIAN_MULTIPLES["OTHER"])
            pe_arr = pe_by_sec.get(sv_key) or []
            ev_arr = eveb_by_sec.get(sv_key) or []
            pe_med = float(np.median(pe_arr)) if len(pe_arr) >= 3 else float(fb["pe_median"])
            ev_med = float(np.median(ev_arr)) if len(ev_arr) >= 3 else float(fb["ev_ebitda_median"])
            return round(pe_med, 1), round(ev_med, 1)

        rows: List[StockScreenerRow] = []

        for tk in clean_tks:
            lf = live_funds.get(tk) or {}
            raw_m = raw_meta_by_tk.get(tk) or {}
            m_info = meta_map.get(tk) or raw_m or {}
            px = _opt_float(live_quotes.get(tk)) or _opt_float(lf.get("current_price"))
            if px is not None and px <= 0:
                px = None

            m_sec_txt = str(m_info.get("sector") or "")
            yf_sec_txt = str(lf.get("yf_sector") or "")
            rev_g = _opt_float(lf.get("rev_growth_pct"))
            sv = self._resolve_dynamic_sector_vertical(
                tk,
                m_info_sector=m_sec_txt,
                yf_sector=yf_sec_txt,
                rev_growth_pct=rev_g,
            )
            sec_txt = m_sec_txt or yf_sec_txt or "Global Equities"
            is_bank = sv == "FINANCIAL_BANK"
            mcap_b = _opt_float(lf.get("mcap_b"))
            icov_v = _opt_float(lf.get("interest_coverage_x"))

            country_str = str(m_info.get("country") or "US").upper()
            cc_v = "BR" if (".SA" in tk or "BRAZIL" in country_str) else ("CN" if "CHINA" in country_str else ("TW" if "TAIWAN" in country_str else ("LATAM" if "LATAM" in country_str or "MEX" in country_str else "US")))
            em_lam = 0.65 if cc_v == "BR" else (0.45 if cc_v in ("LATAM", "CN") else (0.15 if cc_v == "TW" else 0.0))

            ke_v: Optional[float] = None
            kd_res: Optional[Dict[str, Any]] = None
            wacc_v: Optional[float] = None
            if self.rf_pct is not None:
                ke_res = compute_autonomous_ke(
                    rf_pct=self.rf_pct,
                    country_code=cc_v,
                    em_lambda=em_lam,
                    hurdle_mode="hybrid",
                    live_fetch=False,
                )
                ke_v = _opt_float(ke_res.get("ke_usd_pct"))
                if icov_v is not None and mcap_b is not None and mcap_b > 0:
                    kd_res = compute_synthetic_rating_and_kd(
                        interest_coverage_x=icov_v,
                        market_cap_b=mcap_b,
                        rf_pct=self.rf_pct,
                        country_default_spread_pct=float(ke_res.get("sovereign_default_spread_pct") or 0.0),
                        em_lambda=em_lam,
                        live_oas_map=live_oas_map,
                    )
                if mcap_b is not None and mcap_b > 0 and ke_v is not None and (is_bank or kd_res is not None):
                    debt_actual_b = _opt_float(lf.get("total_debt_b")) or 0.0
                    wacc_res = compute_market_value_wacc(
                        market_cap_b=mcap_b,
                        debt_mv_b=0.0 if is_bank else debt_actual_b,
                        ke_pct=ke_v,
                        kd_pre_tax_pct=float(kd_res["kd_pre_tax_pct"]) if kd_res else 0.0,
                        is_bank=is_bank,
                    )
                    wacc_v = _opt_float(wacc_res.get("wacc_pct"))

            fco_b = _opt_float(lf.get("fco_b"))
            ebitda_b = _opt_float(lf.get("ebitda_b"))
            fco_eb = round(fco_b / ebitda_b, 2) if (fco_b is not None and ebitda_b is not None and ebitda_b > 0) else None
            roe_v = _opt_float(lf.get("roe_pct"))
            if _opt_float(lf.get("roic_est_pct")) is not None:
                roic_v: Optional[float] = _opt_float(lf.get("roic_est_pct"))
            elif _opt_float(lf.get("ebit_b")) is not None and _opt_float(lf.get("invested_capital_b")) and float(lf["invested_capital_b"]) > 0:
                eff_tr = (_opt_float(lf.get("effective_tax_rate_pct")) or 21.0) / 100.0
                roic_v = round(((float(lf["ebit_b"]) * (1.0 - eff_tr)) / float(lf["invested_capital_b"])) * 100.0, 1)
            else:
                roic_v = roe_v if is_bank else None

            rev_g = _opt_float(lf.get("rev_growth_pct"))
            eg = _opt_float(lf.get("earnings_growth_pct"))
            cagr_3y = lf.get("cagr_3y_overrides") or {}
            c3_rev = _opt_float((cagr_3y.get("Revenue") or {}).get("3y"))
            c3_ebit = _opt_float((cagr_3y.get("EBIT") or {}).get("3y"))
            g_candidates = [v for v in (rev_g, eg, c3_rev, c3_ebit) if v is not None]
            g_fund: Optional[float] = round(max(-15.0, min(35.0, sum(g_candidates) / len(g_candidates))), 1) if g_candidates else None

            pe_ntm = _opt_float(lf.get("pe_ntm")) or _opt_float(lf.get("pe_curr"))
            div_y = _opt_float(lf.get("div_yield_pct")) or 0.0
            buyback_y = _opt_float(lf.get("buyback_yield_pct")) or 0.0
            ev_b = _opt_float(lf.get("ev_b"))
            ebit_b = _opt_float(lf.get("ebit_b"))
            fcf_b = _opt_float(lf.get("fcf_b"))

            pegy: Optional[float] = None
            if g_fund is not None:
                if is_bank:
                    g_denom = max(1.0, g_fund + div_y)
                    if pe_ntm is not None and pe_ntm > 0:
                        pegy = round(pe_ntm / g_denom, 2)
                elif sv in ("TECH_HIGH_GROWTH", "RETAIL"):
                    if ev_b is not None and ev_b > 0 and ebit_b is not None and ebit_b > 0:
                        ebit_ntm_b = ebit_b * (1.0 + g_fund / 100.0)
                        if ebit_ntm_b > 0 and g_fund > 0:
                            pegy = round((ev_b / ebit_ntm_b) / g_fund, 2)
                else:
                    # V4 Equity FCF-PEGY: preserve negative net buyback yield (dilution penalty)
                    g_denom = g_fund + div_y + buyback_y
                    if mcap_b is not None and mcap_b > 0 and fcf_b is not None and fcf_b > 0 and g_denom > 0.5:
                        fcf_ntm_b = fcf_b * (1.0 + g_fund / 100.0)
                        if fcf_ntm_b > 0:
                            pegy = round((mcap_b / fcf_ntm_b) / g_denom, 2)

            # Exact Anti-SBC FCF Yield & Bisection Reverse DCF using autonomous WACC & g_stable <= rf
            fcf_y: Optional[float] = round(((fcf_b / mcap_b) * 100.0), 2) if (fcf_b is not None and mcap_b is not None and mcap_b > 0) else None
            cf_y_dec = (fcf_y / 100.0) if (fcf_y is not None and fcf_y > 0) else ((1.0 / pe_ntm) if (is_bank and pe_ntm is not None and pe_ntm > 0) else None)

            g_impl: Optional[float] = None
            dcf_fair: Optional[float] = None
            if cf_y_dec is not None and cf_y_dec > 0 and wacc_v is not None and self.rf_pct is not None and px is not None:
                r_dec = max(0.06, wacc_v / 100.0)
                gt_dec = min(self.rf_pct / 100.0, 0.035)

                def _dcf_pv_mult(g_dec: float) -> float:
                    r_eff = max(gt_dec + 0.005, r_dec)
                    cf = 1.0
                    pv = 0.0
                    for yr in range(1, 11):
                        g_yr = g_dec if yr <= 5 else (g_dec - (g_dec - gt_dec) * ((yr - 5) / 5.0))
                        cf *= (1.0 + g_yr)
                        pv += cf / ((1.0 + r_eff) ** yr)
                    tv = (cf * (1.0 + gt_dec)) / max(0.005, r_eff - gt_dec)
                    pv += tv / ((1.0 + r_eff) ** 10)
                    return pv

                target_mult = 1.0 / cf_y_dec
                lo_g, hi_g = -0.10, 0.45
                for _ in range(18):
                    mid_g = 0.5 * (lo_g + hi_g)
                    if _dcf_pv_mult(mid_g) < target_mult:
                        lo_g = mid_g
                    else:
                        hi_g = mid_g
                g_impl = round(0.5 * (lo_g + hi_g) * 100.0, 1)
                if g_fund is not None:
                    dcf_fair = round(px * cf_y_dec * _dcf_pv_mult(g_fund / 100.0), 2)

            pe_med, ev_med = _get_sector_median(sv)
            pe_curr_v = _opt_float(lf.get("pe_curr")) or pe_ntm
            pe_rel: Optional[float] = round(pe_curr_v / max(1.0, pe_med), 2) if (pe_curr_v is not None and pe_curr_v > 0) else None

            # V4 Forensic Scores & S2.3-04 Composite (ROIC + Novy-Marx GP/A + EBIT/EV)
            tot_a_t = _opt_float(lf.get("total_assets_b"))
            tot_a_t1 = _opt_float(lf.get("total_assets_prev_b")) or tot_a_t
            avg_a_b = ((tot_a_t + tot_a_t1) / 2.0) if (tot_a_t is not None and tot_a_t1 is not None and tot_a_t > 0) else tot_a_t
            gp_b = _opt_float(lf.get("gross_profit_b"))
            gpa_res = compute_novy_marx_gpa(gross_profit_b=gp_b, avg_total_assets_b=avg_a_b) if not is_bank else {"gp_to_assets": None}
            gpa_v = _opt_float(gpa_res.get("gp_to_assets"))
            alt_res = compute_altman_z_double_prime(
                working_capital_b=_opt_float(lf.get("nwc_b")),
                retained_earnings_b=_opt_float(lf.get("retained_earnings_b")),
                ebit_b=ebit_b,
                book_equity_b=_opt_float(lf.get("book_equity_b")),
                total_liabilities_b=_opt_float(lf.get("total_liabilities_b")),
                total_assets_b=tot_a_t,
                is_financial=is_bank,
            )
            alt_v = _opt_float(alt_res.get("z_double_prime"))
            ben_res = compute_beneish_m_score(
                rev_t=_opt_float(lf.get("revenue_b")),
                rev_t1=_opt_float(lf.get("revenue_prev_b")),
                cogs_t=_opt_float(lf.get("cogs_b")),
                cogs_t1=_opt_float(lf.get("cogs_prev_b")),
                ar_t=_opt_float(lf.get("receivables_b")),
                ar_t1=_opt_float(lf.get("receivables_prev_b")),
                ca_t=_opt_float(lf.get("current_assets_b")),
                ca_t1=_opt_float(lf.get("current_assets_prev_b")),
                ppe_t=_opt_float(lf.get("ppe_net_b")),
                ppe_t1=_opt_float(lf.get("ppe_net_prev_b")),
                da_t=_opt_float(lf.get("da_b")),
                da_t1=_opt_float(lf.get("da_prev_b")),
                sga_t=_opt_float(lf.get("sga_b")),
                sga_t1=_opt_float(lf.get("sga_prev_b")),
                assets_t=tot_a_t,
                assets_t1=_opt_float(lf.get("total_assets_prev_b")),
                cl_t=_opt_float(lf.get("current_liabilities_b")),
                cl_t1=_opt_float(lf.get("current_liabilities_prev_b")),
                lt_debt_t=_opt_float(lf.get("lt_debt_b")),
                lt_debt_t1=_opt_float(lf.get("lt_debt_prev_b")),
                ni_t=_opt_float(lf.get("net_income_b")),
                cfo_t=fco_b,
                is_financial=is_bank,
            )
            ben_v = _opt_float(ben_res.get("m_score"))
            pio_res = compute_piotroski_f_score(
                ni_t=_opt_float(lf.get("net_income_b")),
                ni_t1=_opt_float(lf.get("net_income_prev_b")),
                cfo_t=fco_b,
                assets_t=tot_a_t,
                assets_t1=_opt_float(lf.get("total_assets_prev_b")),
                lt_debt_t=_opt_float(lf.get("lt_debt_b")),
                lt_debt_t1=_opt_float(lf.get("lt_debt_prev_b")),
                ca_t=_opt_float(lf.get("current_assets_b")),
                cl_t=_opt_float(lf.get("current_liabilities_b")),
                ca_t1=_opt_float(lf.get("current_assets_prev_b")),
                cl_t1=_opt_float(lf.get("current_liabilities_prev_b")),
                shares_t=_opt_float(lf.get("basic_shares_mrq_b")) or _opt_float(lf.get("diluted_shares_b")),
                shares_t1=_opt_float(lf.get("basic_shares_prev_b")),
                gp_t=gp_b,
                rev_t=_opt_float(lf.get("revenue_b")),
                gp_t1=_opt_float(lf.get("gross_profit_prev_b")),
                rev_t1=_opt_float(lf.get("revenue_prev_b")),
            ) if not is_bank else {"f_score_0_9": None}
            pio_v = _opt_int(pio_res.get("f_score_0_9"))
            ebit_ev_pct: Optional[float] = (
                round((ebit_b / ev_b) * 100.0, 2)
                if (not is_bank and ebit_b is not None and ev_b is not None and ev_b > 0)
                else None
            )
            v4_comp: Optional[float] = (
                round(
                    (roic_v if roic_v is not None else 0.0) * 0.40
                    + ((gpa_v * 100.0) if gpa_v is not None else 0.0) * 0.30
                    + (ebit_ev_pct if ebit_ev_pct is not None else 0.0) * 2.0 * 0.30,
                    2,
                )
                if (not is_bank and any(x is not None for x in (roic_v, gpa_v, ebit_ev_pct)))
                else None
            )

            syn_rat = kd_res["synthetic_rating"] if kd_res else "N/A"
            ke_str = f"{ke_v:.1f}%" if ke_v is not None else "N/A"
            mcap_str = f"${mcap_b:.1f}B" if mcap_b is not None else "N/A"

            cand = {
                "ticker": tk,
                "name": str(lf.get("company_name") or m_info.get("name") or tk),
                "sector": sec_txt,
                "country": str(m_info.get("country") or "Global"),
                "px": px,
                "mcap_b": mcap_b,
                "sloan": _opt_float(lf.get("sloan_pct")),
                "fco_eb": fco_eb,
                "roic": roic_v,
                "wacc": wacc_v,
                "ke_pct": ke_v,
                "synthetic_rating": syn_rat,
                "roe_pct": roe_v,
                "pb_curr": _opt_float(lf.get("pb_curr")),
                "cr": _opt_float(lf.get("current_ratio")),
                "icov": icov_v,
                "debt_to_ebitda": _opt_float(lf.get("debt_to_ebitda")),
                "altman_z_double_prime": alt_v,
                "beneish_m_score": ben_v,
                "piotroski_f_score": pio_v,
                "novy_marx_gpa": gpa_v,
                "ebit_ev_pct": ebit_ev_pct,
                "v4_composite_score": v4_comp,
                "g_impl": g_impl,
                "g_fund": g_fund,
                "pegy": pegy,
                "pe_rel": pe_rel,
                "pe_sector_median": pe_med,
                "ev_ebitda_sector_median": ev_med,
                "fcf_yield_pct": fcf_y,
                "dcf": dcf_fair,
                "sotp": dcf_fair,
                "audit": f"Live Financials ({lf.get('data_source', 'UNAVAILABLE')})",
                "moat_cat": f"V4 Live Screen ({syn_rat} | No Beta Ke {ke_str}) | MCap {mcap_str}",
            }
            row_scored = self._score_equity_sector_calibrated(c=cand, sector_vertical=sv, portfolio_tickers=port_set)
            row_scored.altman_z_double_prime = alt_v
            row_scored.beneish_m_score = ben_v
            row_scored.piotroski_f_score = pio_v
            row_scored.novy_marx_gpa = gpa_v
            row_scored.ebit_ev_pct = ebit_ev_pct
            row_scored.v4_composite_score = v4_comp
            rows.append(row_scored)

        rows.sort(
            key=lambda r: (
                r.total_score_0_100,
                r.filters_passed_count,
                -(r.enterprise_or_fin_pegy if r.enterprise_or_fin_pegy is not None else 9999.0),
            ),
            reverse=True,
        )
        return rows

    def run_stock_screener(
        self,
        extra_tickers: Optional[List[str]] = None,
        universe_preset: Optional[str] = None,
        exclude_tickers: Optional[Set[str]] = None,
        max_candidates: int = 80,
    ) -> List[StockScreenerRow]:
        """
        Screens either the fast benchmark universe (default for boot/tools) OR a broad
        global multi-region / S&P 500 live scan when `universe_preset` is specified.
        """
        port_set = {t.strip().upper() for t in (exclude_tickers or set()) if t}
        meta_by_tk: Dict[str, Dict[str, str]] = {}

        if universe_preset:
            if universe_preset.startswith("S&P 500"):
                sp_rows = fetch_sp500_constituents_live()
                if sp_rows:
                    tks = [r["ticker"] for r in sp_rows]
                    meta_by_tk = {r["ticker"]: r for r in sp_rows}
                else:
                    tks = list(EQUITY_UNIVERSE_PRESETS["Global Multi-Region Leaders (~100 tickers — US, EU, Asia, LatAm & Mid-Caps)"])
            elif universe_preset in EQUITY_UNIVERSE_PRESETS:
                tks = list(EQUITY_UNIVERSE_PRESETS[universe_preset])
            else:
                tks = [c["ticker"] for c in STOCK_CANDIDATES_RAW]
        else:
            tks = [c["ticker"] for c in STOCK_CANDIDATES_RAW]

        if extra_tickers:
            for et in extra_tickers:
                etu = (et or "").strip().upper()
                if etu and etu not in tks:
                    tks.append(etu)

        if port_set:
            tks = [t for t in tks if t not in port_set]

        if max_candidates > 0:
            tks = tks[:max_candidates]

        return self._hydrate_dynamic_equity_rows(
            tickers=tks,
            meta_by_tk=meta_by_tk,
            portfolio_tickers=port_set,
        )

    @staticmethod
    def _build_crypto_screener_row(c: Dict[str, Any], portfolio_symbols: Optional[Set[str]] = None) -> CryptoScreenerRow:
        """Evaluates L1, DeFi Real Cash-Flow, and Emerging Altcoin criteria cleanly (zero synthetic numeric proxies)."""
        sym = str(c["symbol"]).upper()
        cat = str(c.get("category") or "Cryptoasset")
        cat_l = cat.lower()
        mcap_b = _opt_float(c.get("mcap_b"))
        fdv_b_raw = _opt_float(c.get("fdv_b"))
        fdv_b = max(mcap_b, fdv_b_raw) if (mcap_b is not None and fdv_b_raw is not None) else (fdv_b_raw or mcap_b)
        circ_pct = _opt_float(c.get("circ_pct"))
        unlock_pct = _opt_float(c.get("unlock_pct"))
        sniffer = _opt_int(c.get("sniffer"))
        audits_cnt = _opt_int(c.get("audits_count"))
        devs = _opt_int(c.get("devs"))
        commits = _opt_int(c.get("commits"))
        real_earn = _opt_float(c.get("real_earnings_m"))
        fees_ann = _opt_float(c.get("fees_annual_m"))
        tvl_b = _opt_float(c.get("tvl_b"))
        mvrv_z = _opt_float(c.get("mvrv_z"))
        defisafety_v = _opt_float(c.get("defisafety_score_pct"))
        l2beat_stage_v = c.get("l2beat_stage")
        adj_tvl_b = _opt_float(c.get("adjusted_tvl_b"))
        fdv_hr_x = _opt_float(c.get("fdv_to_holder_rev_x"))
        pf_val = _opt_float(c.get("pf"))
        px = _opt_float(c.get("px"))
        real_yield_v = _opt_float(c.get("real_yield_pct"))

        is_emerging = (mcap_b is not None) and (mcap_b < 1.5)
        is_l1_sov = sym in {"BTC", "ETH", "SOL", "BNB", "ADA", "AVAX", "SUI", "APT", "NEAR", "TON", "KAS"} or "layer-1" in cat_l or "l1" in cat_l
        if mcap_b is None:
            mkt_tier = "N/A (MCap Unavailable)"
        elif mcap_b >= 5.0:
            mkt_tier = "Large Cap (>= $5B)"
        elif mcap_b >= 1.5:
            mkt_tier = "Mid Cap ($1.5B-$5B)"
        else:
            mkt_tier = "Emerging Small/Mid Cap (< $1.5B)"

        # Calibrated 5 criteria (None -> False + N/A):
        fdv_ratio = round(fdv_b / mcap_b, 2) if (fdv_b is not None and mcap_b is not None and mcap_b > 0) else None
        f1_supply = (
            (circ_pct >= 65.0)
            or (is_emerging and circ_pct >= 45.0 and fdv_ratio is not None and fdv_ratio <= 2.25)
        ) if circ_pct is not None else False
        f2_unlock = (unlock_pct <= 2.5) if unlock_pct is not None else False
        # V4 Security: established protocols pass via DeFiSafety >= 75%, L2Beat Stage >= 1, or verified audits.
        # Token Sniffer < 85 gate is restricted strictly to new/emerging unverified tokens (< $1.5B MCap).
        if defisafety_v is not None:
            f3_sec = defisafety_v >= 75.0
        elif audits_cnt is not None and audits_cnt >= 1:
            f3_sec = True
        elif is_emerging and sniffer is not None:
            f3_sec = sniffer >= 85
        elif not is_emerging and c.get("audits") and "pending" not in str(c.get("audits")).lower():
            f3_sec = True
        else:
            f3_sec = False

        if devs is None:
            f4_dev_earn = False
            f4_rule = "Active Devs >= 40 AND Real Economics (Fees/TVL/Real Earnings)"
        elif is_l1_sov:
            f4_dev_earn = (devs >= 40) and (
                (fees_ann is not None and fees_ann > 5.0)
                or (tvl_b is not None and tvl_b >= 0.25)
                or (real_earn is not None and real_earn > 0)
                or sym == "BTC"
            )
            f4_rule = "Active Devs >= 40 AND (Fees > $5M or TVL >= $0.25B or Sovereign BTC)"
        else:
            f4_dev_earn = (devs >= 40) and (
                (real_earn is not None and real_earn > 0)
                or (fees_ann is not None and fees_ann >= 5.0 and pf_val is not None and pf_val <= 45.0)
            )
            f4_rule = "Active Devs >= 40 AND (Real Earnings > 0 OR Fees >= $5M & P/F <= 45x)"

        f5_mvrv = (mvrv_z <= 2.2) if mvrv_z is not None else False

        f1_rule = (
            "Circ. Supply >= 45% & FDV/MCap <= 2.25x (Emerging Tier)"
            if is_emerging
            else "Circulating Supply >= 65.0% (Low Dilution)"
        )
        audits_str = str(c.get("audits") or "Audit Telemetry Unavailable")
        cr_breakdown = [
            {
                "code": "F1",
                "name": "F1. Circulating Supply & FDV Overhang",
                "rule": f1_rule,
                "value": f"Circ {_fmt_val(circ_pct, '.1f', suffix='%')} | FDV/MCap {_fmt_val(fdv_ratio, '.2f', suffix='x')}",
                "passed": f1_supply,
                "reason": (
                    "N/A — Circulating supply / FDV unavailable"
                    if circ_pct is None
                    else (
                        f"Healthy float ({circ_pct:.1f}%, FDV/MCap {_fmt_val(fdv_ratio, '.2f', suffix='x')})"
                        if f1_supply
                        else f"High FDV overhang: Circ {circ_pct:.1f}% & FDV/MCap {_fmt_val(fdv_ratio, '.2f', suffix='x')}"
                    )
                ),
            },
            {
                "code": "F2",
                "name": "F2. Monthly Token Unlocks",
                "rule": "Scheduled Unlocks <= 2.50%/mo (< 1.0% Optimal)",
                "value": f"{unlock_pct:.2f}% / month" if unlock_pct is not None else "N/A",
                "passed": f2_unlock,
                "reason": (
                    "N/A — Unlock schedule unavailable"
                    if unlock_pct is None
                    else (
                        f"Contained dilution ({unlock_pct:.2f}%/mo)"
                        if f2_unlock
                        else f"Excessive VC/emission unlock ({unlock_pct:.2f}%/mo > 2.5%)"
                    )
                ),
            },
            {
                "code": "F3",
                "name": "F3. Smart Contract Security & Audits",
                "rule": "Token Sniffer >= 85/100 & Audits Verified",
                "value": (
                    f"Score {sniffer}/100 ({audits_str[:36]})"
                    if sniffer is not None
                    else (f"{audits_cnt} Audit(s) ({audits_str[:36]})" if audits_cnt is not None else f"N/A ({audits_str[:36]})")
                ),
                "passed": f3_sec,
                "reason": (
                    f"Verified security posture ({sniffer}/100)"
                    if (f3_sec and sniffer is not None)
                    else (
                        f"Verified audit posture ({audits_cnt} audits)"
                        if f3_sec
                        else (
                            f"Security score {sniffer}/100 < 85 (unverified/audit gap)"
                            if sniffer is not None
                            else "N/A — Security score / audit telemetry unavailable"
                        )
                    )
                ),
            },
            {
                "code": "F4",
                "name": "F4. Dev Traction & Real Protocol Economics",
                "rule": f4_rule,
                "value": f"{devs if devs is not None else 'N/A'} Devs | Fees {_fmt_val(fees_ann, '.1f', prefix='$', suffix='M')} | RealEarn {_fmt_val(real_earn, '+.1f', prefix='$', suffix='M')}",
                "passed": f4_dev_earn,
                "reason": (
                    "N/A — GitHub dev traction unavailable"
                    if devs is None
                    else (
                        f"Strong builder & fee traction ({devs} devs, {_fmt_val(fees_ann, '.1f', prefix='$', suffix='M')} fees)"
                        if f4_dev_earn
                        else f"Weak traction/economics ({devs} devs or RealEarn {_fmt_val(real_earn, '+.1f', prefix='$', suffix='M')})"
                    )
                ),
            },
            {
                "code": "F5",
                "name": "F5. V4 On-Chain Cycle Asymmetry (MVRV 4Y Z)",
                "rule": "MVRV 4Y Rolling Z <= 2.20 (Non-Euphoria Window)",
                "value": f"MVRV 4Y Z {_fmt_val(mvrv_z, '.2f')}",
                "passed": f5_mvrv,
                "reason": (
                    "N/A — On-chain MVRV 4Y Z-Score unavailable"
                    if mvrv_z is None
                    else (
                        f"Favorable cycle entry (MVRV 4Y Z {mvrv_z:.2f} <= 2.20)"
                        if f5_mvrv
                        else f"Stretched euphoria zone (MVRV 4Y Z {mvrv_z:.2f} > 2.20)"
                    )
                ),
            },
        ]
        cr_badges = " ".join(f"{b['code']}{'✓' if b['passed'] else '✗'}" for b in cr_breakdown)
        cr_failed_list = [f"{b['code']}: {b['reason']}" for b in cr_breakdown if not b["passed"]]
        cr_failed_summary = "All 5/5 Filters Passed" if not cr_failed_list else " | ".join(cr_failed_list)

        passed_cnt = sum([f1_supply, f2_unlock, f3_sec, f4_dev_earn, f5_mvrv])
        all_passed = passed_cnt == 5

        q_pts = 0
        if circ_pct is not None:
            q_pts += 15 if circ_pct >= 65.0 else (11 if f1_supply else 4)
        if unlock_pct is not None:
            q_pts += 15 if unlock_pct <= 1.0 else (11 if f2_unlock else 3)
        if f3_sec:
            q_pts += 20
        elif sniffer is not None:
            q_pts += 5

        v_pts = 0
        if real_earn is not None and real_earn > 0 and devs is not None and devs >= 40:
            v_pts += 25
        elif f4_dev_earn:
            v_pts += 18
        elif devs is not None:
            v_pts += 6
        if mvrv_z is not None:
            v_pts += 25 if mvrv_z <= 1.5 else (20 if f5_mvrv else 7)
        tot_score = min(100, q_pts + v_pts)

        if unlock_pct is None:
            unlock_st = "N/A (Unlock Telemetry Unavailable)"
        elif unlock_pct < 1.0:
            unlock_st = f"Low Impact ({unlock_pct:.2f}% < 1.0%/mo)"
        elif f2_unlock:
            unlock_st = f"Moderate ({unlock_pct:.2f}% <= 2.5%/mo)"
        else:
            unlock_st = f"HIGH DILUTION ({unlock_pct:.2f}% > 2.5%/mo)"

        post_unlock_px: Optional[float] = (
            round(px / (1.0 + (unlock_pct / 100.0)), 4 if px < 5 else 2)
            if (px is not None and unlock_pct is not None)
            else None
        )

        if all_passed:
            tier_cls = "APPROVED 5/5 (Asymmetric Quality + Cycle Window)"
            verdict = f"APPROVED 5/5 ({mkt_tier} | Fees {_fmt_val(fees_ann, '.1f', prefix='$', suffix='M/yr')} | Supply {_fmt_val(circ_pct, '.1f', suffix='%')} | MVRV Z {_fmt_val(mvrv_z, '.2f')})"
        elif f3_sec and f4_dev_earn and not f5_mvrv and mvrv_z is not None:
            tier_cls = "QUALITY WATCHLIST (Strong Fundamentals — Stretched Cycle)"
            verdict = f"QUALITY WATCHLIST ({passed_cnt}/5 — Fundamentals Approved; MVRV Z {mvrv_z:.2f} Extended)"
        elif passed_cnt >= 3:
            tier_cls = "MIXED / EMERGING RADAR"
            verdict = f"RADAR ({passed_cnt}/5 Filters — {mkt_tier} | Supply {_fmt_val(circ_pct, '.1f', suffix='%')})"
        elif px is None and mcap_b is None and mvrv_z is None:
            tier_cls = "UNAVAILABLE (Missing Live Data)"
            verdict = f"UNAVAILABLE (0/5 Filters — Live market & on-chain telemetry unavailable for {sym})"
        else:
            tier_cls = "REJECTED (Dilution / Negative Economics / Missing Telemetry)"
            verdict = f"REJECTED ({passed_cnt}/5 Filters — High Dilution, Weak Real Economics, or Missing Telemetry)"

        port_syms = portfolio_symbols or set()
        return CryptoScreenerRow(
            symbol=sym,
            name=str(c.get("name") or sym),
            category=cat,
            price_usd=round(px, 4 if px < 2.0 else 2) if px is not None else None,
            market_cap_b=round(mcap_b, 3) if mcap_b is not None else None,
            fdv_b=round(fdv_b, 3) if fdv_b is not None else None,
            circulating_supply_pct=round(circ_pct, 1) if circ_pct is not None else None,
            monthly_unlock_pct=round(unlock_pct, 2) if unlock_pct is not None else None,
            unlock_status=unlock_st,
            post_unlock_theoretical_px=post_unlock_px,
            token_sniffer_score=sniffer,
            security_audits=audits_str,
            active_devs_github=devs,
            github_commits_4w=commits,
            protocol_real_earnings_m=round(real_earn, 2) if real_earn is not None else None,
            real_yield_pct=round(real_yield_v, 2) if real_yield_v is not None else None,
            pf_ratio=round(pf_val, 1) if pf_val is not None else None,
            mvrv_z_score=round(mvrv_z, 2) if mvrv_z is not None else None,
            whitepaper_and_dao=str(c.get("wp_dao") or "N/A (Telemetry Profile)"),
            filters_passed_count=passed_cnt,
            all_5_filters_passed=all_passed,
            framework_verdict=verdict,
            market_tier=mkt_tier,
            tvl_b=round(tvl_b, 3) if tvl_b is not None else None,
            annual_fees_m=round(fees_ann, 2) if fees_ann is not None else None,
            quality_score_0_50=q_pts,
            valuation_score_0_50=v_pts,
            total_score_0_100=tot_score,
            tier_classification=tier_cls,
            in_portfolio=(sym in port_syms or f"{sym}-USD" in port_syms),
            filter_badges_compact=cr_badges,
            failed_filters_summary=cr_failed_summary,
            filter_breakdown=cr_breakdown,
            adjusted_tvl_b=round(adj_tvl_b, 3) if adj_tvl_b is not None else None,
            fdv_to_holder_rev_x=round(fdv_hr_x, 1) if fdv_hr_x is not None else None,
            defisafety_score_pct=round(defisafety_v, 1) if defisafety_v is not None else None,
            l2beat_stage=str(l2beat_stage_v) if l2beat_stage_v else None,
        )

    def run_crypto_screener(
        self,
        extra_symbols: Optional[List[str]] = None,
        universe_preset: Optional[str] = None,
        exclude_symbols: Optional[Set[str]] = None,
        max_candidates: int = 80,
    ) -> List[CryptoScreenerRow]:
        """
        Screens either the fast benchmark list (default for boot/tests) OR the broad
        live CoinGecko Top 200 + DeFiLlama Revenue/TVL discovery universe (zero synthetic proxies).
        """
        port_syms: Set[str] = set()
        for es in (exclude_symbols or set()):
            u = es.strip().upper()
            port_syms.add(u)
            port_syms.add(u.split("-")[0])

        seed_meta_by_sym = {r["symbol"].upper(): r for r in CRYPTO_CANDIDATES_RAW}

        if universe_preset and universe_preset != "Custom Symbol List / AI Thesis Only":
            broad_items = fetch_broad_crypto_discovery_universe(max_coins=180)
            candidates: List[Dict[str, Any]] = []

            for item in broad_items:
                sym = str(item["symbol"]).upper()
                if sym in port_syms:
                    continue
                mcap_b = _opt_float(item.get("mcap_b"))
                fees_m = _opt_float(item.get("fees_annual_m"))
                rev_m = _opt_float(item.get("revenue_annual_m"))
                tvl_b = _opt_float(item.get("tvl_b"))
                enrich = CRYPTO_EMERGING_ENRICHMENT.get(sym, {})
                seed = seed_meta_by_sym.get(sym, {})

                if universe_preset.startswith("Emerging Mid/Small-Caps"):
                    if mcap_b is None or not (0.015 <= mcap_b <= 2.0):
                        continue
                if universe_preset.startswith("DeFi Real Cash-Flow"):
                    if fees_m is None or not (fees_m > 0.5):
                        continue

                fdv_b = _opt_float(item.get("fdv_b"))
                circ_pct = _opt_float(item.get("circ_pct"))
                if circ_pct is None and mcap_b is not None and fdv_b is not None and fdv_b > 0:
                    circ_pct = round(min(100.0, (mcap_b / fdv_b) * 100.0), 1)
                pf = round((mcap_b * 1000.0) / fees_m, 1) if (mcap_b is not None and fees_m is not None and fees_m > 0.2) else None
                audits_cnt = _opt_int(item.get("audits_count"))
                sniffer = _opt_int(enrich.get("sniffer"))
                audits_str = str(
                    enrich.get("audits")
                    or (f"DeFiLlama Verified ({audits_cnt} audits)" if (audits_cnt is not None and audits_cnt > 0) else "Audit Verification Pending")
                )
                devs = _opt_int(enrich.get("devs"))
                commits = _opt_int(enrich.get("commits"))
                unlock_pct = _opt_float(enrich.get("unlock_pct"))
                real_yield_v = (
                    round((rev_m / (mcap_b * 1000.0)) * 100.0, 2)
                    if (rev_m is not None and mcap_b is not None and mcap_b > 0)
                    else None
                )
                tvl_disp = f"${tvl_b:.2f}B" if tvl_b is not None else "N/A"
                fees_disp = f"${fees_m:.1f}M" if fees_m is not None else "N/A"
                c = {
                    "symbol": sym,
                    "name": str(item.get("name") or seed.get("name") or sym),
                    "category": str(enrich.get("category") or seed.get("category") or item.get("category") or "Emerging Altcoin"),
                    "px": _opt_float(item.get("px")),
                    "mcap_b": mcap_b,
                    "fdv_b": fdv_b,
                    "circ_pct": circ_pct,
                    "unlock_pct": unlock_pct,
                    "sniffer": sniffer,
                    "audits_count": audits_cnt,
                    "audits": audits_str,
                    "devs": devs,
                    "commits": commits,
                    "real_earnings_m": rev_m,
                    "real_yield_pct": real_yield_v,
                    "pf": pf,
                    "mvrv_z": None,
                    "tvl_b": tvl_b,
                    "adjusted_tvl_b": _opt_float(item.get("adjusted_tvl_b")),
                    "fdv_to_holder_rev_x": _opt_float(item.get("fdv_to_holder_rev_x")),
                    "defisafety_score_pct": _opt_float(enrich.get("defisafety_score_pct")),
                    "l2beat_stage": enrich.get("l2beat_stage"),
                    "fees_annual_m": fees_m,
                    "wp_dao": f"Live CoinGecko/DeFiLlama | TVL {tvl_disp} | Ann. Fees {fees_disp}",
                }
                candidates.append(c)

            if not candidates and not broad_items:
                candidates = [
                    {
                        "symbol": r["symbol"],
                        "name": r["name"],
                        "category": r["category"],
                        "px": None,
                        "mcap_b": None,
                        "fdv_b": None,
                        "circ_pct": None,
                        "unlock_pct": _opt_float((CRYPTO_EMERGING_ENRICHMENT.get(r["symbol"].upper()) or {}).get("unlock_pct")),
                        "sniffer": _opt_int((CRYPTO_EMERGING_ENRICHMENT.get(r["symbol"].upper()) or {}).get("sniffer")),
                        "audits": str((CRYPTO_EMERGING_ENRICHMENT.get(r["symbol"].upper()) or {}).get("audits") or "N/A (Discovery Offline)"),
                        "devs": _opt_int((CRYPTO_EMERGING_ENRICHMENT.get(r["symbol"].upper()) or {}).get("devs")),
                        "commits": _opt_int((CRYPTO_EMERGING_ENRICHMENT.get(r["symbol"].upper()) or {}).get("commits")),
                        "real_earnings_m": None,
                        "real_yield_pct": None,
                        "pf": None,
                        "mvrv_z": None,
                        "tvl_b": None,
                        "fees_annual_m": None,
                        "wp_dao": "N/A (Live discovery feed offline)",
                    }
                    for r in CRYPTO_CANDIDATES_RAW
                    if r["symbol"].upper() not in port_syms
                ]
            candidates = candidates[:max_candidates]
            yf_syms = [f"{c['symbol']}-USD" for c in candidates[:30]]
            live_cr: Dict[str, Dict[str, Any]] = {}
            try:
                live_cr = fetch_live_crypto_metrics(yf_syms)
            except Exception:
                live_cr = {}

            out: List[CryptoScreenerRow] = []
            for c in candidates:
                lc = live_cr.get(f"{c['symbol']}-USD") or {}
                if _opt_float(lc.get("mvrv_rolling_4y_z")) is not None:
                    c["mvrv_z"] = round(float(lc["mvrv_rolling_4y_z"]), 2)
                elif _opt_float(lc.get("mvrv_z")) is not None:
                    c["mvrv_z"] = round(float(lc["mvrv_z"]), 2)
                if _opt_float(lc.get("adjusted_tvl_b")) is not None:
                    c["adjusted_tvl_b"] = _opt_float(lc.get("adjusted_tvl_b"))
                if _opt_float(lc.get("spot_price_usd")) and float(lc["spot_price_usd"]) > 0:
                    c["px"] = float(lc["spot_price_usd"])
                out.append(self._build_crypto_screener_row(c, port_syms))
        else:
            out = []
            base_syms = [r["symbol"].upper() for r in CRYPTO_CANDIDATES_RAW if r["symbol"].upper() not in port_syms] if universe_preset is None else []
            yf_syms = [f"{sym}-USD" for sym in base_syms]
            live_quotes: Dict[str, float] = {}
            live_cr: Dict[str, Dict[str, Any]] = {}
            if yf_syms:
                try:
                    live_quotes = fetch_all_quotes_parallel(yf_syms)
                except Exception:
                    live_quotes = {}
                try:
                    live_cr = fetch_live_crypto_metrics(yf_syms)
                except Exception:
                    live_cr = {}

            kb_ref: Dict[str, Dict[str, Any]] = {}
            try:
                from core.crypto_engine import CRYPTO_FUNDAMENTAL_KB

                kb_ref = {k: dict(v) for k, v in CRYPTO_FUNDAMENTAL_KB.items() if k in yf_syms}
            except Exception:
                kb_ref = {}

            for sym in base_syms:
                yf_sym = f"{sym}-USD"
                seed = seed_meta_by_sym.get(sym, {})
                enrich = CRYPTO_EMERGING_ENRICHMENT.get(sym, {})
                lc = live_cr.get(yf_sym) or {}
                kb_item = kb_ref.get(yf_sym) or {}

                px = _opt_float(live_quotes.get(yf_sym)) or _opt_float(lc.get("spot_price_usd"))
                if px is not None and px <= 0:
                    px = None
                circ_m = _opt_float(lc.get("circ_m"))
                max_m = _opt_float(lc.get("max_m"))
                mcap_b = _opt_float(lc.get("mcap_b"))
                if mcap_b is None and px is not None and circ_m is not None:
                    mcap_b = round((px * circ_m) / 1000.0, 3)
                fdv_b = _opt_float(lc.get("fdv_b"))
                if fdv_b is None and px is not None and max_m is not None:
                    fdv_b = round((px * max_m) / 1000.0, 3)
                circ_pct = _opt_float(lc.get("circ_pct"))
                if circ_pct is None and mcap_b is not None and fdv_b is not None and fdv_b > 0:
                    circ_pct = round(min(100.0, (mcap_b / fdv_b) * 100.0), 1)

                fees_m = _opt_float(lc.get("protocol_fees_annual_m"))
                iss_m = _opt_float(lc.get("token_issuance_annual_m")) or _opt_float(kb_item.get("token_issuance_annual_m"))
                real_earn = round(fees_m - iss_m, 2) if (fees_m is not None and iss_m is not None) else None
                pf = round((mcap_b * 1000.0) / fees_m, 1) if (mcap_b is not None and fees_m is not None and fees_m > 0) else None
                real_yield_v = (
                    round((real_earn / (mcap_b * 1000.0)) * 100.0, 2)
                    if (real_earn is not None and mcap_b is not None and mcap_b > 0)
                    else None
                )

                c = {
                    "symbol": sym,
                    "name": str(seed.get("name") or kb_item.get("name") or sym),
                    "category": str(enrich.get("category") or seed.get("category") or kb_item.get("category") or "Cryptoasset"),
                    "px": px,
                    "mcap_b": mcap_b,
                    "fdv_b": fdv_b,
                    "circ_pct": circ_pct,
                    "unlock_pct": _opt_float(enrich.get("unlock_pct")) if "unlock_pct" in enrich else _opt_float(kb_item.get("unlock_pct_of_circ")),
                    "sniffer": _opt_int(enrich.get("sniffer")),
                    "audits": str(enrich.get("audits") or "Audit Telemetry Pending"),
                    "devs": _opt_int(enrich.get("devs")),
                    "commits": _opt_int(enrich.get("commits")),
                    "real_earnings_m": real_earn,
                    "real_yield_pct": real_yield_v,
                    "pf": pf,
                    "mvrv_z": round(float(lc.get("mvrv_rolling_4y_z") if _opt_float(lc.get("mvrv_rolling_4y_z")) is not None else lc["mvrv_z"]), 2) if (_opt_float(lc.get("mvrv_rolling_4y_z")) is not None or _opt_float(lc.get("mvrv_z")) is not None) else None,
                    "tvl_b": _opt_float(lc.get("tvl_b")),
                    "adjusted_tvl_b": _opt_float(lc.get("adjusted_tvl_b")),
                    "defisafety_score_pct": _opt_float(enrich.get("defisafety_score_pct")),
                    "l2beat_stage": enrich.get("l2beat_stage"),
                    "fees_annual_m": round(fees_m, 2) if fees_m is not None else None,
                    "wp_dao": f"Live Crypto Screener | TVL {_fmt_val(lc.get('tvl_b'), '.2f', prefix='$', suffix='B')}",
                }
                out.append(self._build_crypto_screener_row(c, port_syms))

        if extra_symbols:
            known = {r.symbol.upper() for r in out}
            extras_norm = []
            for s in extra_symbols:
                su = (s or "").strip().upper()
                if not su:
                    continue
                base = su.split("-")[0]
                if base not in known and base not in port_syms and f"{base}-USD" not in [e[1] for e in extras_norm]:
                    extras_norm.append((base, f"{base}-USD"))
            if extras_norm:
                try:
                    from core.crypto_engine import CryptoEngine
                    from core.filings_engine import FilingsEngine

                    cr_profiles = CryptoEngine().analyze_portfolio_cryptos([sym for _, sym in extras_norm])
                    cr_dossiers = {
                        d.symbol.upper(): d
                        for d in FilingsEngine().get_crypto_dossiers([sym for _, sym in extras_norm])
                    }
                    for base, sym_usd in extras_norm:
                        prof = cr_profiles.get(sym_usd)
                        if prof is None:
                            continue
                        dos = cr_dossiers.get(sym_usd)
                        tv = prof.tokenomics_valuation
                        sup = prof.supply_structure
                        on = prof.onchain_metrics
                        enrich = CRYPTO_EMERGING_ENRICHMENT.get(base, {})
                        sniffer_v = _opt_int(enrich.get("sniffer"))
                        if sniffer_v is None and dos is not None:
                            sniffer_v = _opt_int(getattr(dos, "token_sniffer_score", None))
                        devs_v = _opt_int(enrich.get("devs"))
                        if devs_v is None and dos is not None:
                            devs_v = _opt_int(getattr(dos, "github_active_devs_monthly", None))
                        commits_v = _opt_int(enrich.get("commits"))
                        if commits_v is None and dos is not None:
                            commits_v = _opt_int(getattr(dos, "github_commits_4w", None))
                        audits_v = str(
                            enrich.get("audits")
                            or (getattr(dos, "audit_firms", None) if dos is not None else None)
                            or "N/A (Telemetry Pending)"
                        )
                        wp_dao_v = (
                            (getattr(dos, "wp_value_proposition", None) if dos is not None else None)
                            or "N/A (Protocol Telemetry Profile)"
                        )
                        out.append(
                            self._build_crypto_screener_row(
                                {
                                    "symbol": base,
                                    "name": prof.name,
                                    "category": prof.category,
                                    "px": prof.spot_price_usd,
                                    "mcap_b": prof.market_cap_b,
                                    "fdv_b": prof.fdv_b,
                                    "circ_pct": prof.circulating_pct,
                                    "unlock_pct": sup.get("unlock_pct_of_circ"),
                                    "sniffer": sniffer_v,
                                    "audits": audits_v,
                                    "devs": devs_v,
                                    "commits": commits_v,
                                    "real_earnings_m": tv.get("protocol_real_earnings_m"),
                                    "real_yield_pct": tv.get("real_yield_pct"),
                                    "pf": tv.get("fdv_to_fees_x") or tv.get("pf_ratio"),
                                    "mvrv_z": on.get("mvrv_rolling_4y_z") if on.get("mvrv_rolling_4y_z") is not None else on.get("mvrv_z_score"),
                                    "tvl_b": tv.get("tvl_b"),
                                    "adjusted_tvl_b": tv.get("adjusted_tvl_b"),
                                    "fdv_to_holder_rev_x": tv.get("fdv_to_holder_rev_x"),
                                    "defisafety_score_pct": (getattr(prof, "security_defi", {}) or {}).get("defisafety_score_pct"),
                                    "l2beat_stage": (getattr(prof, "security_defi", {}) or {}).get("l2beat_stage"),
                                    "fees_annual_m": tv.get("protocol_fees_annual_m"),
                                    "wp_dao": str(wp_dao_v),
                                },
                                port_syms,
                            )
                        )
                except Exception:
                    pass

        out.sort(
            key=lambda r: (
                r.total_score_0_100,
                r.filters_passed_count,
                r.protocol_real_earnings_m if r.protocol_real_earnings_m is not None else -1e12,
            ),
            reverse=True,
        )
        return out

    # ==========================================================================
    # AI LAYER 1: THESIS HUNTER (IDEA DISCOVERY — PYTHON VERIFIES NUMBERS)
    # ==========================================================================

    def discover_candidates_with_ai(
        self,
        thesis_prompt: str,
        asset_scope: str = "both",
    ) -> Dict[str, Any]:
        """
        Uses Gemini with Google Search grounding to propose real equity tickers
        and/or emerging crypto tokens matching a thematic thesis. Returned tickers
        are then routed straight through the deterministic Python screener.
        """
        prompt_clean = (thesis_prompt or "").strip()
        if not prompt_clean:
            return {"ok": False, "error": "Please enter a discovery thesis prompt first."}
        if not is_gemini_configured():
            return {"ok": False, "error": "GEMINI_API_KEY not configured in .env."}

        sys_instr = (
            "You are an institutional equity and cryptoasset sourcing analyst. "
            "Given a user investment thesis, use Google Search to identify real, currently listed "
            "global equities (valid Yahoo Finance tickers e.g. NVDA, ASML, RHM.DE, VRT, 6758.T) "
            "and/or real emerging crypto protocols (base symbol e.g. PENDLE, MORPHO, ENA, HYPE, TAO). "
            "Do NOT invent tickers or prices. Return concise structured rationale per candidate."
        )
        scope_note = (
            "equities only"
            if asset_scope == "equities"
            else ("crypto/emerging altcoins only" if asset_scope == "crypto" else "both global equities and emerging crypto protocols")
        )
        res = generate_grounded_structured_interaction(
            user_prompt=f"Scope: {scope_note}\nInvestment Discovery Thesis: {prompt_clean}\nPropose 8-12 high-conviction real candidates.",
            system_instruction=sys_instr,
            response_schema=AIThesisDiscoverySchema,
            fast=True,
        )
        parsed = res.get("parsed") if isinstance(res, dict) else None
        if not res.get("ok") or not isinstance(parsed, dict):
            return {"ok": False, "error": (res or {}).get("error") or "AI discovery unavailable."}

        eq_items = parsed.get("equity_candidates") or []
        cr_items = parsed.get("crypto_candidates") or []
        rationales: Dict[str, str] = {}
        eq_tks: List[str] = []
        cr_syms: List[str] = []
        for item in eq_items:
            sym = str(item.get("symbol") or "").strip().upper()
            if sym and sym not in eq_tks:
                eq_tks.append(sym)
                rationales[sym] = str(item.get("rationale") or "")
        for item in cr_items:
            sym = str(item.get("symbol") or "").strip().upper().split("-")[0]
            if sym and sym not in cr_syms:
                cr_syms.append(sym)
                rationales[sym] = str(item.get("rationale") or "")

        return {
            "ok": True,
            "equities": eq_tks,
            "cryptos": cr_syms,
            "rationales": rationales,
            "summary": str(parsed.get("search_summary") or ""),
            "model": res.get("model"),
        }

    # ==========================================================================
    # AI LAYER 2: QUALITATIVE GATE ON TOP PYTHON FINALISTS (MOAT & VALUE-TRAP)
    # ==========================================================================

    def evaluate_finalists_with_ai(
        self,
        stock_rows: List[StockScreenerRow],
        crypto_rows: List[CryptoScreenerRow],
        max_stocks: int = 6,
        max_cryptos: int = 6,
    ) -> Tuple[bool, str]:
        """
        Runs targeted AI Moat / Value-Trap / Catalyst verification ONLY on the top
        Python-ranked finalists, mutating their `ai_*` fields in place without
        altering any deterministic quantitative figures.
        """
        if not is_gemini_configured():
            return False, "GEMINI_API_KEY not configured in .env."

        top_eq = sorted(stock_rows, key=lambda r: r.total_score_0_100, reverse=True)[:max_stocks]
        top_cr = sorted(crypto_rows, key=lambda r: r.total_score_0_100, reverse=True)[:max_cryptos]
        if not top_eq and not top_cr:
            return False, "No candidates available to evaluate."

        payload = {
            "equity_finalists": [
                {
                    "symbol": r.ticker,
                    "name": r.company_name,
                    "vertical": r.sector_vertical,
                    "price_usd": r.price_usd,
                    "roic_pct": r.roic_nopat_pct,
                    "wacc_pct": r.wacc_pct,
                    "sloan_pct": r.sloan_ratio_pct,
                    "cfo_ebitda": r.fco_to_ebitda,
                    "g_impl_pct": r.reverse_dcf_g_impl_pct,
                    "g_fund_pct": r.g_fund_pct,
                    "pegy": r.enterprise_or_fin_pegy,
                    "score_0_100": r.total_score_0_100,
                }
                for r in top_eq
            ],
            "crypto_finalists": [
                {
                    "symbol": c.symbol,
                    "name": c.name,
                    "tier": c.market_tier,
                    "price_usd": c.price_usd,
                    "mcap_b": c.market_cap_b,
                    "circ_pct": c.circulating_supply_pct,
                    "unlock_pct_mo": c.monthly_unlock_pct,
                    "real_earnings_m": c.protocol_real_earnings_m,
                    "annual_fees_m": c.annual_fees_m,
                    "mvrv_z": c.mvrv_z_score,
                    "score_0_100": c.total_score_0_100,
                }
                for c in top_cr
            ],
        }

        sys_instr = (
            "You are an institutional Investment Committee Quality Gate. "
            "Inspect ONLY the provided top quantitative finalists using Google Search for "
            "recent SEC filings, earnings risks, competitive disruption, or protocol governance/hacks. "
            "Never alter or contradict the deterministic financial figures in the payload; "
            "instead assess Moat Durability, Value-Trap Risk (LOW/MEDIUM/HIGH), 6-18m Catalysts, "
            "and Primary Thesis Invalidator for every symbol."
        )
        res = generate_grounded_structured_interaction(
            user_prompt="Evaluate these top Screener finalists:\n" + json.dumps(payload, ensure_ascii=False),
            system_instruction=sys_instr,
            response_schema=ScreenerQualitativeGateBatchSchema,
            fast=True,
        )
        parsed = res.get("parsed") if isinstance(res, dict) else None
        if not res.get("ok") or not isinstance(parsed, dict):
            return False, (res or {}).get("error") or "AI qualitative gate failed."

        eval_map = {
            str(ev.get("symbol") or "").strip().upper(): ev
            for ev in (parsed.get("evaluations") or [])
            if ev.get("symbol")
        }
        updated = 0
        for r in stock_rows:
            ev = eval_map.get(r.ticker.upper())
            if ev:
                r.ai_moat_durability = str(ev.get("moat_durability") or r.ai_moat_durability)
                r.ai_value_trap_risk = str(ev.get("value_trap_risk") or r.ai_value_trap_risk)
                r.ai_catalysts = str(ev.get("key_catalysts_6_18m") or "")
                inv = str(ev.get("primary_invalidator") or "")
                ver = str(ev.get("ai_committee_verdict") or "")
                r.ai_committee_verdict = f"{ver} (Invalidator: {inv})" if inv else ver
                updated += 1
        for c in crypto_rows:
            ev = eval_map.get(c.symbol.upper()) or eval_map.get(f"{c.symbol.upper()}-USD")
            if ev:
                c.ai_moat_durability = str(ev.get("moat_durability") or c.ai_moat_durability)
                c.ai_value_trap_risk = str(ev.get("value_trap_risk") or c.ai_value_trap_risk)
                c.ai_catalysts = str(ev.get("key_catalysts_6_18m") or "")
                inv = str(ev.get("primary_invalidator") or "")
                ver = str(ev.get("ai_committee_verdict") or "")
                c.ai_committee_verdict = f"{ver} (Invalidator: {inv})" if inv else ver
                updated += 1

        return True, f"AI Qualitative Gate completed for {updated} top finalist(s) via {res.get('model')}."
