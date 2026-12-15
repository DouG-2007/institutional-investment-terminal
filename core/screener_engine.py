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
from typing import Any, Dict, List, Optional, Set, Tuple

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
    compute_autonomous_ke,
    compute_market_value_wacc,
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
    price_usd: float
    # Forensic & Solvency Filters
    sloan_ratio_pct: float
    sloan_status: str
    fco_to_ebitda: float
    fco_ebitda_status: str
    roic_nopat_pct: float
    wacc_pct: float
    current_ratio: float
    interest_coverage_x: float
    # Valuation & Sector Filters
    reverse_dcf_g_impl_pct: float
    g_fund_pct: float
    enterprise_or_fin_pegy: float
    pegy_type: str
    dcf_fair_mos10_usd: float
    sotp_fair_usd: float
    # Filings & Moat
    auditor_sox404b: str
    moat_and_catalysts: str
    # 5 Filter Outcomes
    filters_passed_count: int
    all_5_filters_passed: bool
    framework_verdict: str
    # Extended Sector-Calibrated & AI Gate Fields
    sector_vertical: str = "TECH_HIGH_GROWTH"
    mcap_b: float = 0.0
    roe_pct: float = 0.0
    pb_current: float = 0.0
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
    fcf_yield_pct: float = 0.0
    fcf_yield_gt_rf: bool = True
    ke_autonomous_pct: float = 9.5
    ke_uses_beta: bool = False
    synthetic_rating: str = "A"
    pe_sector_median: float = 25.0
    ev_ebitda_sector_median: float = 18.5
    pb_companion_status: str = ""
    pegy_risk_alert: bool = False
    pegy_risk_message: str = ""


@dataclass
class CryptoScreenerRow:
    symbol: str
    name: str
    category: str
    price_usd: float
    market_cap_b: float
    fdv_b: float
    # 5 Strict Filters
    circulating_supply_pct: float
    monthly_unlock_pct: float
    unlock_status: str
    post_unlock_theoretical_px: float
    token_sniffer_score: int
    security_audits: str
    active_devs_github: int
    github_commits_4w: int
    protocol_real_earnings_m: float
    real_yield_pct: float
    pf_ratio: float
    mvrv_z_score: float
    nupl: float
    # Governance & Micro
    whitepaper_and_dao: str
    filters_passed_count: int
    all_5_filters_passed: bool
    framework_verdict: str
    # Extended Broad-Universe & AI Gate Fields
    market_tier: str = "Mid Cap"
    tvl_b: float = 0.0
    annual_fees_m: float = 0.0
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
    fcf_yield_pct: float = 0.0
    fcf_yield_gt_rf: bool = True
    ke_autonomous_pct: float = 9.5
    ke_uses_beta: bool = False
    synthetic_rating: str = "A"
    pe_sector_median: float = 25.0
    ev_ebitda_sector_median: float = 18.5
    pb_companion_status: str = ""
    pegy_risk_alert: bool = False
    pegy_risk_message: str = ""


# ==============================================================================
# CURATED SEED BENCHMARKS + BROAD GLOBAL UNIVERSE POOLS
# ==============================================================================

STOCK_CANDIDATES_RAW: List[Dict[str, Any]] = [
    {
        "ticker": "ASML",
        "name": "ASML Holding N.V.",
        "sector": "High-Growth Tech / EUV Lithography",
        "country": "Netherlands (EU)",
        "px": 745.00,
        "sloan": -11.2,
        "fco_eb": 1.24,
        "roic": 44.5,
        "wacc": 8.9,
        "cr": 1.58,
        "icov": 34.0,
        "g_impl": 15.8,
        "g_fund": 19.5,
        "pegy": 1.12,
        "pegy_t": "Enterprise PEGY (EV/EBIT)",
        "dcf": 835.0,
        "sotp": 860.0,
        "audit": "KPMG — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (100% Global Monopoly in EUV & High-NA EUV Lithography; EUR 36B Backlog)",
    },
    {
        "ticker": "TSM",
        "name": "Taiwan Semiconductor (TSMC)",
        "sector": "High-Growth Tech / Pure-Play Foundry",
        "country": "Taiwan / US ADR",
        "px": 192.00,
        "sloan": -10.6,
        "fco_eb": 1.18,
        "roic": 31.8,
        "wacc": 8.8,
        "cr": 2.35,
        "icov": 42.0,
        "g_impl": 14.5,
        "g_fund": 21.0,
        "pegy": 0.88,
        "pegy_t": "Enterprise PEGY (EV/EBIT)",
        "dcf": 228.0,
        "sotp": 240.0,
        "audit": "Deloitte — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Global Foundry Monopoly in 3nm/2nm Wafers and CoWoS Advanced Packaging for AI)",
    },
    {
        "ticker": "MELI",
        "name": "MercadoLibre, Inc.",
        "sector": "High-Growth Tech / E-Commerce & Fintech",
        "country": "US / Latin America",
        "px": 1980.00,
        "sloan": -12.4,
        "fco_eb": 1.32,
        "roic": 29.4,
        "wacc": 10.4,
        "cr": 1.36,
        "icov": 14.8,
        "g_impl": 19.2,
        "g_fund": 26.5,
        "pegy": 0.96,
        "pegy_t": "Enterprise PEGY (EV/EBIT)",
        "dcf": 2240.0,
        "sotp": 2380.0,
        "audit": "PwC — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Two-Sided Network Effects: Marketplace + Mercado Pago + Proprietary Fulfillment Logistics)",
    },
    {
        "ticker": "NU",
        "name": "Nu Holdings Ltd. (Nubank)",
        "sector": "Fintech / Digital High-Growth",
        "country": "Brazil / Mexico / Colombia",
        "px": 14.20,
        "sloan": -13.1,
        "fco_eb": 1.28,
        "roic": 31.2,
        "wacc": 11.2,
        "cr": 1.48,
        "icov": 28.0,
        "g_impl": 21.5,
        "g_fund": 30.0,
        "pegy": 0.78,
        "pegy_t": "Enterprise PEGY (EV/EBIT)",
        "dcf": 17.5,
        "sotp": 18.2,
        "audit": "KPMG — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Cost-to-Serve < $0.90/month, 110M+ Customers & Accelerating Deposit Growth in Mexico)",
    },
    {
        "ticker": "AVGO",
        "name": "Broadcom Inc.",
        "sector": "High-Growth Tech / Custom AI Silicon & VMware",
        "country": "United States",
        "px": 176.00,
        "sloan": -8.4,
        "fco_eb": 1.04,
        "roic": 24.8,
        "wacc": 8.9,
        "cr": 1.22,
        "icov": 7.8,
        "g_impl": 16.0,
        "g_fund": 18.5,
        "pegy": 1.15,
        "pegy_t": "Enterprise PEGY (EV/FCF)",
        "dcf": 192.0,
        "sotp": 204.0,
        "audit": "PwC — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Dominant Custom AI ASIC Provider for Hyperscalers + VMware Infrastructure Software Monopoly)",
    },
    {
        "ticker": "MA",
        "name": "Mastercard Incorporated",
        "sector": "Cash Cow / Payment Rails Duopoly",
        "country": "United States",
        "px": 512.00,
        "sloan": -11.8,
        "fco_eb": 1.09,
        "roic": 58.2,
        "wacc": 8.2,
        "cr": 1.18,
        "icov": 36.5,
        "g_impl": 13.4,
        "g_fund": 15.2,
        "pegy": 1.18,
        "pegy_t": "Enterprise PEGY (EV/FCF)",
        "dcf": 545.0,
        "sotp": 560.0,
        "audit": "PwC — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Global Payment Rails Duopoly with > 58% Operating Margin and Cyber Value-Added Services)",
    },
    {
        "ticker": "COST",
        "name": "Costco Wholesale Corp.",
        "sector": "Subscription Retail / Defensive",
        "country": "United States",
        "px": 915.00,
        "sloan": -6.2,
        "fco_eb": 1.11,
        "roic": 24.5,
        "wacc": 7.6,
        "cr": 1.04,
        "icov": 48.0,
        "g_impl": 14.8,
        "g_fund": 11.2,
        "pegy": 1.88,
        "pegy_t": "Enterprise PEGY (EV/EBIT)",
        "dcf": 740.0,
        "sotp": 790.0,
        "audit": "KPMG — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Flawless Membership Business Model with SSS +7.2%, Awaiting Retracement)",
    },
    {
        "ticker": "LLY",
        "name": "Eli Lilly and Company",
        "sector": "Healthcare / GLP-1 Duopoly",
        "country": "United States",
        "px": 860.00,
        "sloan": -3.8,
        "fco_eb": 0.92,
        "roic": 27.5,
        "wacc": 7.9,
        "cr": 1.15,
        "icov": 16.2,
        "g_impl": 24.5,
        "g_fund": 22.0,
        "pegy": 1.54,
        "pegy_t": "Enterprise PEGY (EV/EBIT)",
        "dcf": 795.0,
        "sotp": 840.0,
        "audit": "EY — Unqualified / SOX 404b Clean",
        "moat_cat": "Wide Moat (Mounjaro/Zepbound Incretin Patents; Await Retracement for g_impl <= g_fund)",
    },
]


CRYPTO_CANDIDATES_RAW: List[Dict[str, Any]] = [
    {
        "symbol": "MKR",
        "name": "Maker / Sky Protocol",
        "category": "DeFi Central Bank & RWA Treasury",
        "px": 1580.0,
        "mcap_b": 1.45,
        "fdv_b": 1.52,
        "circ_pct": 95.4,
        "unlock_pct": 0.0,
        "sniffer": 100,
        "audits": "Trail of Bits, OpenZeppelin, Runtime Verification, ChainSecurity",
        "devs": 115,
        "commits": 320,
        "real_earnings_m": +142.0,
        "real_yield_pct": 6.8,
        "pf": 6.2,
        "mvrv_z": 0.55,
        "nupl": 0.21,
        "wp_dao": "DAI/USDS Whitepaper + Smart Burn Engine (Continuous MKR Buyback Funded by RWA T-Bill Net Interest Income)",
    },
    {
        "symbol": "PENDLE",
        "name": "Pendle Finance V2",
        "category": "DeFi Yield Tokenization & Fixed Income AMM",
        "px": 4.65,
        "mcap_b": 0.76,
        "fdv_b": 1.20,
        "circ_pct": 66.2,
        "unlock_pct": 0.45,
        "sniffer": 98,
        "audits": "Ackee Blockchain, Dedaub, WatchPug, Spearbit",
        "devs": 68,
        "commits": 235,
        "real_earnings_m": +34.5,
        "real_yield_pct": 8.9,
        "pf": 16.4,
        "mvrv_z": 0.78,
        "nupl": 0.31,
        "wp_dao": "EIP-5115 Principal/Yield Token (PT/YT) Standard + 42% of Circulating Supply Locked in vePENDLE",
    },
    {
        "symbol": "LINK",
        "name": "Chainlink Network",
        "category": "Decentralized Oracle Monopoly & CCIP RWA",
        "px": 13.80,
        "mcap_b": 8.65,
        "fdv_b": 13.80,
        "circ_pct": 65.5,
        "unlock_pct": 0.58,
        "sniffer": 100,
        "audits": "SigmaPrime, Trail of Bits, Certora, OpenZeppelin",
        "devs": 315,
        "commits": 590,
        "real_earnings_m": +42.0,
        "real_yield_pct": 4.3,
        "pf": 48.0,
        "mvrv_z": 0.48,
        "nupl": 0.18,
        "wp_dao": "Global Oracle Monopoly ($75B+ TVS) and CCIP Interoperability Protocol Adopted by SWIFT, DTCC & Euroclear",
    },
    {
        "symbol": "UNI",
        "name": "Uniswap Protocol (Unichain)",
        "category": "DEX Liquidity Monopoly & DeFi L2",
        "px": 8.90,
        "mcap_b": 5.35,
        "fdv_b": 8.90,
        "circ_pct": 75.3,
        "unlock_pct": 0.25,
        "sniffer": 100,
        "audits": "Trail of Bits, ABDK, OpenZeppelin, Spearbit",
        "devs": 185,
        "commits": 410,
        "real_earnings_m": +95.0,
        "real_yield_pct": 3.5,
        "pf": 11.2,
        "mvrv_z": 0.64,
        "nupl": 0.24,
        "wp_dao": "Uniswap V4 Programmable Hooks + Unichain L2 Capturing MEV & Priority Sequencing Fees for Stakers",
    },
    {
        "symbol": "SUI",
        "name": "Sui Network",
        "category": "Layer-1 Move Blockchain",
        "px": 2.15,
        "mcap_b": 6.10,
        "fdv_b": 21.50,
        "circ_pct": 28.4,
        "unlock_pct": 4.20,
        "sniffer": 95,
        "audits": "Zellic, OtterSec",
        "devs": 145,
        "commits": 330,
        "real_earnings_m": -185.0,
        "real_yield_pct": -4.2,
        "pf": 390.0,
        "mvrv_z": 1.55,
        "nupl": 0.52,
        "wp_dao": "High-Throughput Parallel Move VM, with Early-Cycle Supply/FDV Overhang",
    },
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
    def __init__(self, risk_free_rate_pct: float = 4.42) -> None:
        self.rf_pct = float(risk_free_rate_pct or 4.42)

    @staticmethod
    def _infer_sector_vertical(sector_desc: str, ticker: str = "") -> str:
        tk = (ticker or "").strip().upper()
        s = (sector_desc or "").lower()
        if tk in {"JPM", "BAC", "WFC", "C", "GS", "MS", "ITUB", "DBSDY", "HSBC", "SAN", "UBS"}:
            return "FINANCIAL_BANK"
        if tk in {"V", "MA", "SPGI", "MCO", "ICE", "CME", "BLK"}:
            return "FINANCIAL_TOLLBOOTH"
        if tk in {"GOOGL", "NVDA", "NU", "MELI", "ASML", "TSM", "ARM", "AVGO", "ANET", "PLTR", "CRWD"}:
            return "TECH_HIGH_GROWTH"
        if tk in {"AAPL", "MSFT", "META"}:
            return "TECH_CASH_COW"
        if any(k in s for k in ("bank", "credit services", "insurance", "financial")) and not any(
            t in s for t in ("fintech", "software", "payment", "exchange", "asset")
        ):
            return "FINANCIAL_BANK"
        if any(k in s for k in ("payment", "tollbooth", "exchange", "ratings")):
            return "FINANCIAL_TOLLBOOTH"
        if any(k in s for k in ("retail", "consumer defensive", "staples", "grocery", "apparel")):
            return "RETAIL"
        if any(k in s for k in ("energy", "oil", "gas", "materials", "mining", "industrial", "aerospace", "defense", "utilities", "nuclear")):
            return "CYCLICAL"
        if any(k in s for k in ("semi", "foundry", "litho", "high-growth", "ai", "cloud", "cyber", "biotech", "fintech")):
            return "TECH_HIGH_GROWTH"
        return "TECH_CASH_COW"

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
        Zero Altman Z-Score.
        """
        tk = str(c["ticker"]).upper()
        is_bank = sector_vertical == "FINANCIAL_BANK"
        is_cyclical = sector_vertical == "CYCLICAL"

        sloan = float(c.get("sloan", -4.0))
        fco_eb = float(c.get("fco_eb", 1.0))
        roic = float(c.get("roic", 15.0))
        wacc = float(c.get("wacc", 9.0))
        cr = float(c.get("cr", 1.2))
        icov = float(c.get("icov", 8.0))
        debt_eb = float(c.get("debt_to_ebitda", 1.5))
        roe = float(c.get("roe_pct", roic))
        pb_curr = float(c.get("pb_curr", 3.0))
        g_impl = float(c.get("g_impl", 12.0))
        g_fund = float(c.get("g_fund", 12.0))
        pegy = float(c.get("pegy", 1.5))
        px = float(c.get("px", 100.0))
        dcf = float(c.get("dcf", px))
        sotp = float(c.get("sotp", px))
        ke_auto = float(c.get("ke_pct", wacc))
        syn_rating = str(c.get("synthetic_rating") or "A")
        sec_meds = SECTOR_MEDIAN_MULTIPLES.get(sector_vertical, SECTOR_MEDIAN_MULTIPLES["OTHER"])
        pe_sec_med = float(c.get("pe_sector_median") or sec_meds["pe_median"])
        ev_eb_sec_med = float(c.get("ev_ebitda_sector_median") or sec_meds["ev_ebitda_median"])

        # Mandatory Valuation Filter: FCF Yield > rf_t (exact FCF / Market Cap; zero artificial heuristic proxy)
        if c.get("fcf_yield_pct") is not None:
            fcf_y_pct: Optional[float] = float(c["fcf_yield_pct"])
        elif c.get("fcf_b") is not None and c.get("mcap_b") and float(c["mcap_b"]) > 0:
            fcf_y_pct = round((float(c["fcf_b"]) / float(c["mcap_b"])) * 100.0, 2)
        else:
            fcf_y_pct = None
        fcf_yield_gt_rf = True if (is_bank or fcf_y_pct is None) else (fcf_y_pct > self.rf_pct)
        fcf_y_disp = f"{fcf_y_pct:.1f}%" if fcf_y_pct is not None else "N/A"

        companion = evaluate_companion_variable_guards(
            pb_curr=pb_curr,
            roe_pct=roe,
            ke_pct=ke_auto,
            pegy_val=pegy,
            sector_vertical=sector_vertical,
        )

        if is_bank:
            # Banks: exempt from Sloan / CFO-EBITDA / EV-EBITDA / Current Ratio
            ke = max(8.0, ke_auto)
            f1_quality = roe >= 10.0
            f2_capital = roe > ke
            # Companion rule: P/B < 1.0x only allowed if ROE > Ke (else Value Trap veto)
            f3_solvency = (pb_curr >= 1.00) or (pb_curr < 1.00 and roe > ke)
            f4_rev_dcf = g_impl <= (g_fund + 1.0)
            f5_val = (pegy <= 1.05) or (dcf > px * 1.05)
            sloan_st = "N/A (Bank Exempt)"
            fco_st = f"ROE {roe:.1f}% vs Autonomous Ke {ke:.1f}%"
            roic_eff = roe
            wacc_eff = ke
            pegy_t = "Financial PEGY (NTM P/E)"

            eq_breakdown = [
                {
                    "code": "F1",
                    "name": "F1. Bank Earnings Power (ROE)",
                    "rule": "ROE >= 10.0% (Sloan & CFO/EBITDA exempt)",
                    "value": f"ROE {roe:.1f}%",
                    "passed": f1_quality,
                    "reason": f"ROE {roe:.1f}% {'meets' if f1_quality else 'below'} >= 10.0% profitability floor",
                },
                {
                    "code": "F2",
                    "name": "F2. Autonomous Ke Spread (ROE > Ke, No Beta)",
                    "rule": f"ROE > Autonomous Ke ({ke:.1f}%)",
                    "value": f"Spread {roe - ke:+.1f}pp",
                    "passed": f2_capital,
                    "reason": f"ROE {roe:.1f}% vs Ke {ke:.1f}% (EVA spread {roe - ke:+.1f}pp)",
                },
                {
                    "code": "F3",
                    "name": "F3. Bank P/B Companion Gate",
                    "rule": "P/B >= 1.00x OR (P/B < 1.00x WITH ROE > Ke)",
                    "value": f"P/B {pb_curr:.2f}x",
                    "passed": f3_solvency,
                    "reason": companion["pb_companion_status"],
                },
                {
                    "code": "F4",
                    "name": "F4. Reverse DCF Asymmetry",
                    "rule": "g_impl <= g_fund (+1.0% tol.)",
                    "value": f"g_impl {g_impl:.1f}% vs g_fund {g_fund:.1f}%",
                    "passed": f4_rev_dcf,
                    "reason": f"Implied growth {g_impl:.1f}% {'<= ' if f4_rev_dcf else '> '}fundamental {g_fund:.1f}%",
                },
                {
                    "code": "F5",
                    "name": "F5. Financial PEGY / Excess Return Value",
                    "rule": "Financial PEGY <= 1.05x OR DCF upside > 5%",
                    "value": f"PEGY {pegy:.2f}x | DCF ${dcf:,.1f}",
                    "passed": f5_val,
                    "reason": f"Fin. PEGY {pegy:.2f}x ({'in Gold/Value band' if pegy <= 1.05 else 'above 1.05x threshold'}); {companion['pegy_risk_message']}",
                },
            ]
        else:
            f1_quality = (sloan <= 5.0) and (fco_eb >= 0.85)
            roic_floor = 12.0 if is_cyclical else (14.0 if sector_vertical == "RETAIL" else 18.0)
            f2_capital = (roic >= roic_floor) and (roic > wacc)
            f3_solvency = (cr >= 1.0) and (icov >= 4.0) and (debt_eb <= 4.0)
            f4_rev_dcf = g_impl <= (g_fund + 0.5)
            pe_rel = float(c.get("pe_rel", 1.0))
            if is_cyclical:
                f5_val = (pe_rel >= 0.80) and ((dcf >= px * 0.98) or (pegy <= 1.30)) and fcf_yield_gt_rf
                pegy_t = "Cyclical DCF / Enterprise PEGY (Sector Median)"
                f5_rule = f"Rel vs Median >= 0.80x & FCF Yield > {self.rf_pct:.2f}% & (DCF >= 98% Px or PEGY <= 1.30x)"
                f5_val_str = f"PEGY {pegy:.2f}x | FCFy {fcf_y_disp} | RelMed {pe_rel:.2f}x"
            elif sector_vertical in ("TECH_CASH_COW", "FINANCIAL_TOLLBOOTH"):
                f5_val = ((pegy <= 1.25) or (dcf >= px * 1.02)) and fcf_yield_gt_rf
                pegy_t = str(c.get("pegy_t") or "Enterprise PEGY (EV/FCF)")
                f5_rule = f"EV/FCF PEGY <= 1.25x (or DCF > Spot) AND FCF Yield > {self.rf_pct:.2f}% rf"
                f5_val_str = f"PEGY {pegy:.2f}x | FCFy {fcf_y_disp} | DCF ${dcf:,.1f}"
            else:
                f5_val = ((pegy <= 1.25) or (sotp >= px * 1.02) or (dcf >= px * 1.02)) and fcf_yield_gt_rf
                pegy_t = str(c.get("pegy_t") or "Enterprise PEGY (EV/EBIT)")
                f5_rule = f"EV/EBIT PEGY <= 1.25x (or DCF/SOTP > Spot) AND FCF Yield > {self.rf_pct:.2f}% rf"
                f5_val_str = f"PEGY {pegy:.2f}x | FCFy {fcf_y_disp} | SOTP ${sotp:,.1f}"

            sloan_st = "Optimal (< -10%)" if sloan < -10.0 else ("Approved (<= +5%)" if sloan <= 5.0 else "Alert (> +5%)")
            fco_st = "Optimal (> 1.0x)" if fco_eb > 1.0 else ("Approved (>= 0.85x)" if fco_eb >= 0.85 else "Weak (< 0.85x)")
            roic_eff = roic
            wacc_eff = wacc

            f1_fails = []
            if sloan > 5.0:
                f1_fails.append(f"Sloan {sloan:+.1f}% > +5.0%")
            if fco_eb < 0.85:
                f1_fails.append(f"CFO/EBITDA {fco_eb:.2f}x < 0.85x")
            f2_fails = []
            if roic < roic_floor:
                f2_fails.append(f"ROIC {roic:.1f}% < {roic_floor:.0f}%")
            if roic <= wacc:
                f2_fails.append(f"ROIC {roic:.1f}% <= WACC {wacc:.1f}%")
            f3_fails = []
            if cr < 1.0:
                f3_fails.append(f"CR {cr:.2f}x < 1.0x")
            if icov < 4.0:
                f3_fails.append(f"IntCov {icov:.1f}x < 4.0x")
            if debt_eb > 4.0:
                f3_fails.append(f"Debt/EBITDA {debt_eb:.2f}x > 4.0x")

            eq_breakdown = [
                {
                    "code": "F1",
                    "name": "F1. Forensic Cash Quality (Sloan & CFO/EBITDA)",
                    "rule": "Sloan <= +5.0% AND CFO/EBITDA >= 0.85x",
                    "value": f"Sloan {sloan:+.1f}% | CFO/EB {fco_eb:.2f}x",
                    "passed": f1_quality,
                    "reason": "Clean accrual & cash conversion" if f1_quality else "; ".join(f1_fails),
                },
                {
                    "code": "F2",
                    "name": "F2. Capital Moat (ROIC vs WACC)",
                    "rule": f"ROIC >= {roic_floor:.0f}% AND ROIC > WACC",
                    "value": f"ROIC {roic:.1f}% vs WACC {wacc:.1f}%",
                    "passed": f2_capital,
                    "reason": f"Spread {roic - wacc:+.1f}pp above hurdle" if f2_capital else "; ".join(f2_fails),
                },
                {
                    "code": "F3",
                    "name": "F3. Solvency & Coverage (No Altman Z)",
                    "rule": "CR >= 1.0x & IntCov >= 4.0x & Debt/EBITDA <= 4.0x",
                    "value": f"CR {cr:.2f}x | IC {icov:.1f}x | D/EB {debt_eb:.1f}x",
                    "passed": f3_solvency,
                    "reason": "Balance sheet & interest coverage shielded" if f3_solvency else "; ".join(f3_fails),
                },
                {
                    "code": "F4",
                    "name": "F4. Reverse DCF Asymmetry",
                    "rule": "g_impl <= g_fund (+0.5% tol.)",
                    "value": f"g_impl {g_impl:.1f}% vs g_fund {g_fund:.1f}%",
                    "passed": f4_rev_dcf,
                    "reason": (
                        f"Market prices in {g_impl:.1f}% <= {g_fund:.1f}% fundamental"
                        if f4_rev_dcf
                        else f"Stretched: market implies {g_impl:.1f}% > {g_fund:.1f}% fund."
                    ),
                },
                {
                    "code": "F5",
                    "name": f"F5. Valuation ({pegy_t})",
                    "rule": f5_rule,
                    "value": f5_val_str,
                    "passed": f5_val,
                    "reason": (
                        f"{pegy_t} {pegy:.2f}x / DCF margin of safety satisfied"
                        if f5_val
                        else (
                            f"FCF Yield {fcf_y_pct:.1f}% <= US 10Y {self.rf_pct:.2f}% (rf floor failed)"
                            if (fcf_y_pct is not None and not fcf_yield_gt_rf)
                            else f"Expensive: PEGY {pegy:.2f}x & DCF ${dcf:,.1f} below spot ${px:,.1f}"
                        )
                    ),
                },
            ]

        badges_compact = " ".join(f"{b['code']}{'✓' if b['passed'] else '✗'}" for b in eq_breakdown)
        failed_list = [f"{b['code']}: {b['reason']}" for b in eq_breakdown if not b["passed"]]
        failed_summary = "All 5/5 Filters Passed" if not failed_list else " | ".join(failed_list)

        q_pts = 0
        q_pts += 18 if f1_quality else (8 if (is_bank and roe > 6.0) or (not is_bank and fco_eb >= 0.70) else 2)
        q_pts += 17 if f2_capital else (9 if roic_eff > wacc_eff else 2)
        q_pts += 15 if f3_solvency else (7 if (not is_bank and icov >= 3.0) else 1)

        v_pts = 0
        v_pts += 25 if f4_rev_dcf else (14 if g_impl <= g_fund + 3.0 else 5)
        v_pts += 25 if f5_val else (14 if pegy <= 1.65 else 5)

        tot_score = min(100, q_pts + v_pts)
        passed_cnt = sum([f1_quality, f2_capital, f3_solvency, f4_rev_dcf, f5_val])
        all_passed = passed_cnt == 5

        if all_passed:
            tier = "APPROVED 5/5 (Actionable Value + Quality)"
            verdict = f"APPROVED 5/5 ({sector_vertical} — {pegy_t} {pegy:.2f}x | g_impl {g_impl:.1f}% vs g_fund {g_fund:.1f}%)"
        elif f1_quality and f2_capital and f3_solvency:
            tier = "QUALITY WATCHLIST (Elite Quality — Awaiting Price Entry)"
            verdict = f"QUALITY WATCHLIST ({passed_cnt}/5 — Passed Quality/Solvency; Awaiting Valuation Pullback)"
        elif passed_cnt >= 3:
            tier = "MIXED / MONITOR (3/5)"
            verdict = f"MONITOR ({passed_cnt}/5 Filters — Partial Quality/Valuation Fit)"
        else:
            tier = "REJECTED (Forensic / Solvency / Veto)"
            verdict = f"REJECTED ({passed_cnt}/5 Filters — Failed {sector_vertical} Quality or Solvency Floor)"

        return StockScreenerRow(
            ticker=tk,
            company_name=str(c.get("name") or tk),
            sector=str(c.get("sector") or sector_vertical),
            country=str(c.get("country") or "Global"),
            price_usd=round(px, 2),
            sloan_ratio_pct=round(sloan, 1),
            sloan_status=sloan_st,
            fco_to_ebitda=round(fco_eb, 2),
            fco_ebitda_status=fco_st,
            roic_nopat_pct=round(roic_eff, 1),
            wacc_pct=round(wacc_eff, 1),
            current_ratio=round(cr, 2),
            interest_coverage_x=round(icov, 1),
            reverse_dcf_g_impl_pct=round(g_impl, 1),
            g_fund_pct=round(g_fund, 1),
            enterprise_or_fin_pegy=round(pegy, 2),
            pegy_type=pegy_t,
            dcf_fair_mos10_usd=round(dcf, 2),
            sotp_fair_usd=round(sotp, 2),
            auditor_sox404b=str(c.get("audit") or "SEC Filing / Live Financials"),
            moat_and_catalysts=str(c.get("moat_cat") or f"Live Screened ({sector_vertical})"),
            filters_passed_count=passed_cnt,
            all_5_filters_passed=all_passed,
            framework_verdict=verdict,
            sector_vertical=sector_vertical,
            mcap_b=round(float(c.get("mcap_b", 0.0)), 2),
            roe_pct=round(roe, 1),
            pb_current=round(pb_curr, 2),
            quality_score_0_50=q_pts,
            valuation_score_0_50=v_pts,
            total_score_0_100=tot_score,
            tier_classification=tier,
            in_portfolio=(tk in portfolio_tickers),
            filter_badges_compact=badges_compact,
            failed_filters_summary=failed_summary,
            filter_breakdown=eq_breakdown,
            fcf_yield_pct=round(fcf_y_pct, 2) if fcf_y_pct is not None else 0.0,
            fcf_yield_gt_rf=fcf_yield_gt_rf,
            ke_autonomous_pct=round(ke_auto, 2),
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
        """Batch-fetches live quotes + GAAP/XBRL statements in parallel for any global stock tickers."""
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

        # Pre-compute true Sector Medians across the live batch for peer comparison
        pe_by_sec: Dict[str, List[float]] = {}
        eveb_by_sec: Dict[str, List[float]] = {}
        for tk_m in clean_tks:
            lf_m = live_funds.get(tk_m) or {}
            sv_m = self._infer_sector_vertical(str(lf_m.get("yf_sector") or (meta_map.get(tk_m) or {}).get("sector") or ""), tk_m)
            if lf_m.get("pe_curr") and 2.0 <= float(lf_m["pe_curr"]) <= 120.0:
                pe_by_sec.setdefault(sv_m, []).append(float(lf_m["pe_curr"]))
            if lf_m.get("ev_ebitda_curr") and 2.0 <= float(lf_m["ev_ebitda_curr"]) <= 80.0 and sv_m != "FINANCIAL_BANK":
                eveb_by_sec.setdefault(sv_m, []).append(float(lf_m["ev_ebitda_curr"]))

        def _get_sector_median(sv_key: str) -> Tuple[float, float]:
            fb = SECTOR_MEDIAN_MULTIPLES.get(sv_key, SECTOR_MEDIAN_MULTIPLES["OTHER"])
            pe_arr = pe_by_sec.get(sv_key) or []
            ev_arr = eveb_by_sec.get(sv_key) or []
            pe_med = float(np.median(pe_arr)) if len(pe_arr) >= 3 else float(fb["pe_median"])
            ev_med = float(np.median(ev_arr)) if len(ev_arr) >= 3 else float(fb["ev_ebitda_median"])
            return round(pe_med, 1), round(ev_med, 1)

        rows: List[StockScreenerRow] = []
        raw_by_tk = {r["ticker"].upper(): r for r in STOCK_CANDIDATES_RAW}

        for tk in clean_tks:
            lf = live_funds.get(tk) or {}
            px = float(live_quotes.get(tk) or 0.0)
            if tk in raw_by_tk and not lf:
                c = dict(raw_by_tk[tk])
                if px > 0:
                    orig_px = float(c["px"]) or 1.0
                    c["px"] = round(px, 2)
                    px_scale = c["px"] / orig_px
                    if 0.2 <= px_scale <= 5.0 and px_scale != 1.0:
                        c["pegy"] = round(max(0.15, min(6.0, float(c["pegy"]) * px_scale)), 2)
                sv = self._infer_sector_vertical(c["sector"], tk)
                pe_med, ev_med = _get_sector_median(sv)
                c["pe_sector_median"] = pe_med
                c["ev_ebitda_sector_median"] = ev_med
                rows.append(self._score_equity_sector_calibrated(c=c, sector_vertical=sv, portfolio_tickers=port_set))
                continue

            if tk in raw_by_tk:
                c = dict(raw_by_tk[tk])
                orig_px = float(c["px"]) or 1.0
                if px > 0:
                    c["px"] = round(px, 2)
                if lf.get("sloan_pct") is not None:
                    c["sloan"] = round(float(lf["sloan_pct"]), 1)
                if lf.get("fco_b") is not None and lf.get("ebitda_b") and float(lf["ebitda_b"]) > 0:
                    c["fco_eb"] = round(float(lf["fco_b"]) / float(lf["ebitda_b"]), 2)
                if lf.get("current_ratio") is not None and float(lf["current_ratio"]) > 0:
                    c["cr"] = round(float(lf["current_ratio"]), 2)
                if lf.get("interest_coverage_x") is not None and float(lf["interest_coverage_x"]) > 0:
                    c["icov"] = round(float(lf["interest_coverage_x"]), 1)
                if lf.get("mcap_b") is not None:
                    c["mcap_b"] = float(lf["mcap_b"])
                if lf.get("roe_pct") is not None:
                    c["roe_pct"] = float(lf["roe_pct"])
                if lf.get("pb_curr") is not None:
                    c["pb_curr"] = float(lf["pb_curr"])
                if lf.get("fcf_b") and float(c.get("mcap_b") or 0) > 0:
                    c["fcf_yield_pct"] = round((float(lf["fcf_b"]) / float(c["mcap_b"])) * 100.0, 2)
                px_scale = c["px"] / orig_px
                if 0.2 <= px_scale <= 5.0 and px_scale != 1.0:
                    c["pegy"] = round(max(0.15, min(6.0, float(c["pegy"]) * px_scale)), 2)
                sv = self._infer_sector_vertical(c["sector"], tk)
                pe_med, ev_med = _get_sector_median(sv)
                c["pe_sector_median"] = pe_med
                c["ev_ebitda_sector_median"] = ev_med
                rows.append(self._score_equity_sector_calibrated(c=c, sector_vertical=sv, portfolio_tickers=port_set))
                continue

            # Pure dynamic candidate from live Yahoo/SEC feeds (V2 Autonomous Discount Rates — ZERO Beta)
            if px <= 0 and not lf:
                continue
            if px <= 0:
                px = 100.0

            m_info = meta_map.get(tk) or {}
            sec_txt = str(lf.get("yf_sector") or m_info.get("sector") or "Global Equities")
            sv = self._infer_sector_vertical(sec_txt, tk)
            is_bank = sv == "FINANCIAL_BANK"
            mcap_b = float(lf.get("mcap_b") or 15.0)
            icov_v = float(lf.get("interest_coverage_x") or 8.5)

            country_str = str(m_info.get("country") or "US").upper()
            cc_v = "BR" if (".SA" in tk or "BRAZIL" in country_str) else ("CN" if "CHINA" in country_str else ("TW" if "TAIWAN" in country_str else ("LATAM" if "LATAM" in country_str or "MEX" in country_str else "US")))
            em_lam = 0.65 if cc_v == "BR" else (0.45 if cc_v in ("LATAM", "CN") else (0.15 if cc_v == "TW" else 0.0))

            ke_res = compute_autonomous_ke(
                rf_pct=self.rf_pct,
                country_code=cc_v,
                em_lambda=em_lam,
                hurdle_mode="hybrid",
                live_fetch=False,
            )
            ke_v = float(ke_res["ke_usd_pct"])
            kd_res = compute_synthetic_rating_and_kd(
                interest_coverage_x=icov_v,
                market_cap_b=mcap_b,
                rf_pct=self.rf_pct,
                country_default_spread_pct=float(ke_res["sovereign_default_spread_pct"]),
                em_lambda=em_lam,
                live_oas_map=live_oas_map,
            )
            debt_actual_b = float(lf.get("total_debt_b") or 0.0)
            wacc_res = compute_market_value_wacc(
                market_cap_b=mcap_b,
                debt_mv_b=debt_actual_b,
                ke_pct=ke_v,
                kd_pre_tax_pct=float(kd_res["kd_pre_tax_pct"]),
                is_bank=is_bank,
            )
            wacc_v = float(wacc_res["wacc_pct"])

            fco_b = lf.get("fco_b")
            ebitda_b = lf.get("ebitda_b")
            fco_eb = round(float(fco_b) / float(ebitda_b), 2) if (fco_b is not None and ebitda_b and float(ebitda_b) > 0) else 0.0
            roe_v = float(lf.get("roe_pct") or 0.0)
            if lf.get("roic_est_pct") is not None:
                roic_v = float(lf["roic_est_pct"])
            elif lf.get("ebit_b") is not None and lf.get("invested_capital_b") and float(lf["invested_capital_b"]) > 0:
                eff_tr = float(lf.get("effective_tax_rate_pct") or 21.0) / 100.0
                roic_v = round(((float(lf["ebit_b"]) * (1.0 - eff_tr)) / float(lf["invested_capital_b"])) * 100.0, 1)
            else:
                roic_v = roe_v if is_bank else 0.0

            rev_g = lf.get("rev_growth_pct")
            eg = lf.get("earnings_growth_pct")
            cagr_3y = lf.get("cagr_3y_overrides") or {}
            c3_rev = (cagr_3y.get("Revenue") or {}).get("3y")
            c3_ebit = (cagr_3y.get("EBIT") or {}).get("3y")
            g_candidates = [v for v in (rev_g, eg, c3_rev, c3_ebit) if v is not None]
            g_fund = round(max(-15.0, min(35.0, sum(g_candidates) / len(g_candidates))), 1) if g_candidates else 0.0

            pe_ntm = float(lf.get("pe_ntm") or lf.get("pe_curr") or 0.0)
            div_y = float(lf.get("div_yield_pct") or 0.0)
            pegy = round(max(0.25, min(10.0, pe_ntm / max(1.0, g_fund + div_y))), 2) if pe_ntm > 0 else 9.99

            # Exact Anti-SBC FCF Yield & Bisection Reverse DCF using autonomous WACC & g_stable <= rf
            fcf_b = lf.get("fcf_b")
            fcf_y: Optional[float] = round(((float(fcf_b) / mcap_b) * 100.0), 2) if (fcf_b is not None and mcap_b > 0) else None
            cf_y_dec = (fcf_y / 100.0) if (fcf_y is not None and fcf_y > 0) else ((1.0 / pe_ntm) if (is_bank and pe_ntm > 0) else 0.0)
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

            if cf_y_dec > 0:
                target_mult = 1.0 / cf_y_dec
                lo_g, hi_g = -0.10, 0.45
                for _ in range(18):
                    mid_g = 0.5 * (lo_g + hi_g)
                    if _dcf_pv_mult(mid_g) < target_mult:
                        lo_g = mid_g
                    else:
                        hi_g = mid_g
                g_impl = round(0.5 * (lo_g + hi_g) * 100.0, 1)
                dcf_fair = round(px * cf_y_dec * _dcf_pv_mult(g_fund / 100.0), 2)
            else:
                g_impl = 99.0
                dcf_fair = round(px * 0.5, 2)

            pe_med, ev_med = _get_sector_median(sv)
            pe_curr_v = float(lf.get("pe_curr") or pe_ntm)
            pe_rel = round(pe_curr_v / max(1.0, pe_med), 2) if pe_curr_v > 0 else 1.0

            cand = {
                "ticker": tk,
                "name": str(lf.get("company_name") or m_info.get("name") or tk),
                "sector": sec_txt,
                "country": str(m_info.get("country") or "Global"),
                "px": px,
                "mcap_b": mcap_b,
                "sloan": float(lf.get("sloan_pct") if lf.get("sloan_pct") is not None else 0.0),
                "fco_eb": fco_eb,
                "roic": roic_v,
                "wacc": wacc_v,
                "ke_pct": ke_v,
                "synthetic_rating": kd_res["synthetic_rating"],
                "roe_pct": roe_v,
                "pb_curr": float(lf.get("pb_curr") or 1.0),
                "cr": float(lf.get("current_ratio") or 0.0),
                "icov": icov_v,
                "debt_to_ebitda": float(lf.get("debt_to_ebitda") or 0.0),
                "g_impl": g_impl,
                "g_fund": g_fund,
                "pegy": pegy,
                "pe_rel": pe_rel,
                "pe_sector_median": pe_med,
                "ev_ebitda_sector_median": ev_med,
                "fcf_yield_pct": fcf_y,
                "dcf": dcf_fair,
                "sotp": dcf_fair,
                "audit": f"Live Financials ({lf.get('data_source', 'YF')})",
                "moat_cat": f"V2 Live Screen ({kd_res['synthetic_rating']} | No Beta Ke {ke_v:.1f}%) | MCap ${mcap_b:.1f}B",
            }
            rows.append(self._score_equity_sector_calibrated(c=cand, sector_vertical=sv, portfolio_tickers=port_set))

        rows.sort(key=lambda r: (r.total_score_0_100, r.filters_passed_count, -r.enterprise_or_fin_pegy), reverse=True)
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
        """Evaluates L1, DeFi Real Cash-Flow, and Emerging Altcoin criteria cleanly."""
        sym = str(c["symbol"]).upper()
        cat = str(c.get("category") or "Cryptoasset")
        cat_l = cat.lower()
        mcap_b = float(c.get("mcap_b", 0.5))
        fdv_b = max(mcap_b, float(c.get("fdv_b", mcap_b)))
        circ_pct = float(c.get("circ_pct", 65.0))
        unlock_pct = float(c.get("unlock_pct", 1.2))
        sniffer = int(c.get("sniffer", 88))
        devs = int(c.get("devs", 45))
        commits = int(c.get("commits", 120))
        real_earn = float(c.get("real_earnings_m", 0.0))
        fees_ann = float(c.get("fees_annual_m", max(0.0, real_earn)))
        tvl_b = float(c.get("tvl_b", 0.0))
        mvrv_z = float(c.get("mvrv_z", 1.0))
        nupl = float(c.get("nupl", 0.3))
        pf_val = float(c.get("pf", 25.0))
        px = float(c.get("px", 1.0))

        is_emerging = mcap_b < 1.5
        is_l1_sov = sym in {"BTC", "ETH", "SOL", "BNB", "ADA", "AVAX", "SUI", "APT", "NEAR", "TON", "KAS"} or "layer-1" in cat_l or "l1" in cat_l
        mkt_tier = (
            "Large Cap (>= $5B)"
            if mcap_b >= 5.0
            else ("Mid Cap ($1.5B-$5B)" if mcap_b >= 1.5 else "Emerging Small/Mid Cap (< $1.5B)")
        )

        # Calibrated 5 criteria:
        fdv_ratio = round(fdv_b / max(mcap_b, 0.01), 2)
        f1_supply = (circ_pct >= 65.0) or (is_emerging and circ_pct >= 45.0 and fdv_ratio <= 2.25)
        f2_unlock = unlock_pct <= 2.5
        f3_sec = sniffer >= 85
        if is_l1_sov:
            f4_dev_earn = (devs >= 40) and ((fees_ann > 5.0) or (tvl_b >= 0.25) or (real_earn > 0) or sym == "BTC")
            f4_rule = "Active Devs >= 40 AND (Fees > $5M or TVL >= $0.25B or Sovereign BTC)"
        else:
            f4_dev_earn = (devs >= 40) and ((real_earn > 0) or (fees_ann >= 5.0 and pf_val <= 45.0))
            f4_rule = "Active Devs >= 40 AND (Real Earnings > 0 OR Fees >= $5M & P/F <= 45x)"
        f5_mvrv = mvrv_z <= 2.2

        f1_rule = (
            "Circ. Supply >= 45% & FDV/MCap <= 2.25x (Emerging Tier)"
            if is_emerging
            else "Circulating Supply >= 65.0% (Low Dilution)"
        )
        cr_breakdown = [
            {
                "code": "F1",
                "name": "F1. Circulating Supply & FDV Overhang",
                "rule": f1_rule,
                "value": f"Circ {circ_pct:.1f}% | FDV/MCap {fdv_ratio:.2f}x",
                "passed": f1_supply,
                "reason": (
                    f"Healthy float ({circ_pct:.1f}%, FDV/MCap {fdv_ratio:.2f}x)"
                    if f1_supply
                    else f"High FDV overhang: Circ {circ_pct:.1f}% & FDV/MCap {fdv_ratio:.2f}x"
                ),
            },
            {
                "code": "F2",
                "name": "F2. Monthly Token Unlocks",
                "rule": "Scheduled Unlocks <= 2.50%/mo (< 1.0% Optimal)",
                "value": f"{unlock_pct:.2f}% / month",
                "passed": f2_unlock,
                "reason": (
                    f"Contained dilution ({unlock_pct:.2f}%/mo)"
                    if f2_unlock
                    else f"Excessive VC/emission unlock ({unlock_pct:.2f}%/mo > 2.5%)"
                ),
            },
            {
                "code": "F3",
                "name": "F3. Smart Contract Security & Audits",
                "rule": "Token Sniffer >= 85/100 & Audits Verified",
                "value": f"Score {sniffer}/100 ({str(c['audits'])[:36]})",
                "passed": f3_sec,
                "reason": (
                    f"Verified security posture ({sniffer}/100)"
                    if f3_sec
                    else f"Security score {sniffer}/100 < 85 (unverified/audit gap)"
                ),
            },
            {
                "code": "F4",
                "name": "F4. Dev Traction & Real Protocol Economics",
                "rule": f4_rule,
                "value": f"{devs} Devs | Fees ${fees_ann:.1f}M | RealEarn ${real_earn:+.1f}M",
                "passed": f4_dev_earn,
                "reason": (
                    f"Strong builder & fee traction ({devs} devs, ${fees_ann:.1f}M fees)"
                    if f4_dev_earn
                    else f"Weak traction/economics ({devs} devs < 40 or RealEarn ${real_earn:+.1f}M <= 0)"
                ),
            },
            {
                "code": "F5",
                "name": "F5. On-Chain Cycle Asymmetry (MVRV Z)",
                "rule": "MVRV Z-Score <= 2.20 (Non-Euphoria Window)",
                "value": f"MVRV Z {mvrv_z:.2f} | NUPL {nupl:.2f}",
                "passed": f5_mvrv,
                "reason": (
                    f"Favorable cycle entry (MVRV Z {mvrv_z:.2f} <= 2.20)"
                    if f5_mvrv
                    else f"Stretched euphoria zone (MVRV Z {mvrv_z:.2f} > 2.20)"
                ),
            },
        ]
        cr_badges = " ".join(f"{b['code']}{'✓' if b['passed'] else '✗'}" for b in cr_breakdown)
        cr_failed_list = [f"{b['code']}: {b['reason']}" for b in cr_breakdown if not b["passed"]]
        cr_failed_summary = "All 5/5 Filters Passed" if not cr_failed_list else " | ".join(cr_failed_list)

        passed_cnt = sum([f1_supply, f2_unlock, f3_sec, f4_dev_earn, f5_mvrv])
        all_passed = passed_cnt == 5

        q_pts = 0
        q_pts += 15 if circ_pct >= 65.0 else (11 if f1_supply else 4)
        q_pts += 15 if unlock_pct <= 1.0 else (11 if f2_unlock else 3)
        q_pts += 20 if f3_sec else 5

        v_pts = 0
        v_pts += 25 if (real_earn > 0 and devs >= 40) else (18 if f4_dev_earn else 6)
        v_pts += 25 if mvrv_z <= 1.5 else (20 if f5_mvrv else 7)
        tot_score = min(100, q_pts + v_pts)

        unlock_st = (
            f"Low Impact ({unlock_pct:.2f}% < 1.0%/mo)"
            if unlock_pct < 1.0
            else (
                f"Moderate ({unlock_pct:.2f}% <= 2.5%/mo)"
                if f2_unlock
                else f"HIGH DILUTION ({unlock_pct:.2f}% > 2.5%/mo)"
            )
        )
        post_unlock_px = round(px / (1.0 + (unlock_pct / 100.0)), 4 if px < 5 else 2)

        if all_passed:
            tier_cls = "APPROVED 5/5 (Asymmetric Quality + Cycle Window)"
            verdict = f"APPROVED 5/5 ({mkt_tier} | Fees ${fees_ann:.1f}M/yr | Supply {circ_pct:.1f}% | MVRV Z {mvrv_z:.2f})"
        elif f3_sec and f4_dev_earn and not f5_mvrv:
            tier_cls = "QUALITY WATCHLIST (Strong Fundamentals — Stretched Cycle)"
            verdict = f"QUALITY WATCHLIST ({passed_cnt}/5 — Fundamentals Approved; MVRV Z {mvrv_z:.2f} Extended)"
        elif passed_cnt >= 3:
            tier_cls = "MIXED / EMERGING RADAR"
            verdict = f"RADAR ({passed_cnt}/5 Filters — {mkt_tier} | Supply {circ_pct:.1f}%)"
        else:
            tier_cls = "REJECTED (Dilution / Negative Economics)"
            verdict = f"REJECTED ({passed_cnt}/5 Filters — High Dilution or Weak Real Economics)"

        port_syms = portfolio_symbols or set()
        return CryptoScreenerRow(
            symbol=sym,
            name=str(c["name"]),
            category=cat,
            price_usd=round(px, 4 if px < 2.0 else 2),
            market_cap_b=round(mcap_b, 3),
            fdv_b=round(fdv_b, 3),
            circulating_supply_pct=round(circ_pct, 1),
            monthly_unlock_pct=round(unlock_pct, 2),
            unlock_status=unlock_st,
            post_unlock_theoretical_px=post_unlock_px,
            token_sniffer_score=sniffer,
            security_audits=str(c["audits"]),
            active_devs_github=devs,
            github_commits_4w=commits,
            protocol_real_earnings_m=round(real_earn, 2),
            real_yield_pct=round(float(c.get("real_yield_pct", 0.0)), 2),
            pf_ratio=round(pf_val, 1),
            mvrv_z_score=round(mvrv_z, 2),
            nupl=round(nupl, 2),
            whitepaper_and_dao=str(c["wp_dao"]),
            filters_passed_count=passed_cnt,
            all_5_filters_passed=all_passed,
            framework_verdict=verdict,
            market_tier=mkt_tier,
            tvl_b=round(tvl_b, 3),
            annual_fees_m=round(fees_ann, 2),
            quality_score_0_50=q_pts,
            valuation_score_0_50=v_pts,
            total_score_0_100=tot_score,
            tier_classification=tier_cls,
            in_portfolio=(sym in port_syms or f"{sym}-USD" in port_syms),
            filter_badges_compact=cr_badges,
            failed_filters_summary=cr_failed_summary,
            filter_breakdown=cr_breakdown,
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
        live CoinGecko Top 200 + DeFiLlama Revenue/TVL discovery universe (including
        emerging small/mid-cap altcoins!).
        """
        port_syms: Set[str] = set()
        for es in (exclude_symbols or set()):
            u = es.strip().upper()
            port_syms.add(u)
            port_syms.add(u.split("-")[0])

        if universe_preset and universe_preset != "Custom Symbol List / AI Thesis Only":
            broad_items = fetch_broad_crypto_discovery_universe(max_coins=180)
            candidates: List[Dict[str, Any]] = []
            seed_by_sym = {r["symbol"].upper(): r for r in CRYPTO_CANDIDATES_RAW}

            for item in broad_items:
                sym = str(item["symbol"]).upper()
                if sym in port_syms:
                    continue
                mcap_b = float(item.get("mcap_b") or 0.1)
                fees_m = item.get("fees_annual_m")
                rev_m = item.get("revenue_annual_m")
                tvl_b = float(item.get("tvl_b") or 0.0)
                enrich = CRYPTO_EMERGING_ENRICHMENT.get(sym, {})
                seed = seed_by_sym.get(sym, {})

                if universe_preset.startswith("Emerging Mid/Small-Caps") and not (0.015 <= mcap_b <= 2.0):
                    continue
                if universe_preset.startswith("DeFi Real Cash-Flow") and not (fees_m and float(fees_m) > 0.5):
                    continue

                if seed:
                    c = dict(seed)
                    if item.get("px") and float(item["px"]) > 0:
                        c["px"] = float(item["px"])
                    c["mcap_b"] = mcap_b
                    c["fdv_b"] = float(item.get("fdv_b") or mcap_b)
                    c["circ_pct"] = float(item.get("circ_pct") or c["circ_pct"])
                    c["tvl_b"] = tvl_b or float(c.get("tvl_b", 0.0))
                    if fees_m and float(fees_m) > 0:
                        c["fees_annual_m"] = float(fees_m)
                else:
                    circ_pct = float(item.get("circ_pct") or 62.0)
                    est_fees = float(fees_m or 0.0)
                    # Conservative token emission estimate from remaining locked supply if not explicitly audited
                    est_issuance = max(0.0, (mcap_b * 1000.0) * max(0.01, (100.0 - circ_pct) / 400.0)) if sym != "BTC" else 14600.0
                    real_earn = float(rev_m) if rev_m is not None else round(est_fees - est_issuance, 2)
                    pf = round((mcap_b * 1000.0) / est_fees, 1) if est_fees > 0.2 else 220.0
                    audits_cnt = int(item.get("audits_count") or 0)
                    sniffer = int(enrich.get("sniffer") or (92 if audits_cnt >= 2 else (86 if audits_cnt == 1 else 78)))
                    audits_str = str(enrich.get("audits") or (f"DeFiLlama Verified ({audits_cnt} audits)" if audits_cnt > 0 else "Audit Verification Pending"))
                    devs = int(enrich.get("devs") or (65 if tvl_b >= 0.25 or est_fees >= 5.0 else 32))
                    unlock_pct = float(enrich.get("unlock_pct") if "unlock_pct" in enrich else round(max(0.2, (100.0 - circ_pct) * 0.055), 2))
                    c = {
                        "symbol": sym,
                        "name": str(item.get("name") or sym),
                        "category": str(enrich.get("category") or item.get("category") or "Emerging Altcoin"),
                        "px": float(item.get("px") or 1.0),
                        "mcap_b": mcap_b,
                        "fdv_b": float(item.get("fdv_b") or mcap_b),
                        "circ_pct": circ_pct,
                        "unlock_pct": unlock_pct,
                        "sniffer": sniffer,
                        "audits": audits_str,
                        "devs": devs,
                        "commits": int(enrich.get("commits") or devs * 3),
                        "real_earnings_m": real_earn,
                        "real_yield_pct": round((real_earn / max(mcap_b * 1000.0, 10.0)) * 100.0, 2),
                        "pf": pf,
                        "mvrv_z": 1.05,
                        "nupl": 0.34,
                        "tvl_b": tvl_b,
                        "fees_annual_m": est_fees,
                        "wp_dao": f"Live CoinGecko/DeFiLlama | TVL ${tvl_b:.2f}B | Ann. Fees ${est_fees:.1f}M",
                    }
                candidates.append(c)

            if not candidates:
                candidates = [dict(x) for x in CRYPTO_CANDIDATES_RAW if x["symbol"].upper() not in port_syms]
            candidates = candidates[:max_candidates]
            # Overlay fast on-chain Z-score & spot for top subset (max 30 for speed)
            yf_syms = [f"{c['symbol']}-USD" for c in candidates[:30]]
            live_cr: Dict[str, Dict[str, Any]] = {}
            try:
                live_cr = fetch_live_crypto_metrics(yf_syms)
            except Exception:
                live_cr = {}

            out: List[CryptoScreenerRow] = []
            for c in candidates:
                lc = live_cr.get(f"{c['symbol']}-USD") or {}
                if lc.get("mvrv_z") is not None:
                    c["mvrv_z"] = round(float(lc["mvrv_z"]), 2)
                if lc.get("nupl") is not None:
                    c["nupl"] = round(float(lc["nupl"]), 2)
                if lc.get("spot_price_usd") and float(lc["spot_price_usd"]) > 0:
                    c["px"] = float(lc["spot_price_usd"])
                out.append(self._build_crypto_screener_row(c, port_syms))
        else:
            out = []
            base_cands = [dict(r) for r in CRYPTO_CANDIDATES_RAW if r["symbol"].upper() not in port_syms] if universe_preset is None else []
            yf_syms = [f"{c['symbol']}-USD" for c in base_cands]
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

            kb_issuance: Dict[str, float] = {}
            try:
                from core.crypto_engine import CRYPTO_FUNDAMENTAL_KB

                kb_issuance = {k: float(v.get("token_issuance_annual_m", 0.0)) for k, v in CRYPTO_FUNDAMENTAL_KB.items()}
            except Exception:
                kb_issuance = {}

            for raw in base_cands:
                c = dict(raw)
                yf_sym = f"{c['symbol']}-USD"
                orig_px = float(c["px"]) or 1.0
                if live_quotes.get(yf_sym) and live_quotes[yf_sym] > 0:
                    c["px"] = round(float(live_quotes[yf_sym]), 2)
                    px_scale = c["px"] / orig_px
                    if 0.05 <= px_scale <= 20.0:
                        c["mcap_b"] = round(float(c["mcap_b"]) * px_scale, 2)
                        c["fdv_b"] = round(float(c["fdv_b"]) * px_scale, 2)

                lc = live_cr.get(yf_sym) or {}
                if lc.get("mvrv_z") is not None:
                    c["mvrv_z"] = round(float(lc["mvrv_z"]), 2)
                if lc.get("nupl") is not None:
                    c["nupl"] = round(float(lc["nupl"]), 2)
                if lc.get("protocol_fees_annual_m") and float(lc["protocol_fees_annual_m"]) > 0:
                    fees_m = float(lc["protocol_fees_annual_m"])
                    iss_m = kb_issuance.get(yf_sym)
                    if iss_m is None:
                        est_static_fees = (float(raw["mcap_b"]) * 1000.0) / max(float(raw["pf"]), 1.0)
                        iss_m = max(0.0, est_static_fees - float(raw["real_earnings_m"]))
                    c["real_earnings_m"] = round(fees_m - iss_m, 2)
                    c["fees_annual_m"] = round(fees_m, 2)
                    c["pf"] = round((float(c["mcap_b"]) * 1000.0) / fees_m, 1)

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
                                    "unlock_pct": sup.get("unlock_pct_of_circ", 1.5),
                                    "sniffer": int(enrich.get("sniffer") or getattr(dos, "token_sniffer_score", 78)),
                                    "audits": str(enrich.get("audits") or getattr(dos, "audit_firms", "Public Telemetry Pending")),
                                    "devs": int(enrich.get("devs") or getattr(dos, "github_active_devs_monthly", 0)),
                                    "commits": int(enrich.get("commits") or getattr(dos, "github_commits_4w", 0)),
                                    "real_earnings_m": tv.get("protocol_real_earnings_m", 0.0),
                                    "real_yield_pct": tv.get("real_yield_pct", 0.0),
                                    "pf": tv.get("pf_ratio", 0.0),
                                    "mvrv_z": on.get("mvrv_z_score", 0.0),
                                    "nupl": on.get("nupl", 0.0),
                                    "tvl_b": tv.get("tvl_b", 0.0),
                                    "fees_annual_m": tv.get("protocol_fees_annual_m", 0.0),
                                    "wp_dao": getattr(dos, "whitepaper_summary", "Protocol Telemetry Profile"),
                                },
                                port_syms,
                            )
                        )
                except Exception:
                    pass

        out.sort(key=lambda r: (r.total_score_0_100, r.filters_passed_count, r.protocol_real_earnings_m), reverse=True)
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
