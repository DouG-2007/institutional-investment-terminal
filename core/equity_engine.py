"""
MODULE 1 (EQUITIES): MULTI-METHOD EQUITY RESEARCH, FORENSIC HEALTH,
CAGRs OF ALL 12 KPIs (3y, 5y, 10y), SIDE-BY-SIDE VALUATION & SECTORIAL QUALITATIVE.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional
import numpy as np
import yfinance as yf
from core.market_data import fetch_all_quotes_parallel, fetch_single_quote
from core.live_quant_fetcher import fetch_fred_credit_oas_spreads
from core.valuation_v2 import (
    SECTOR_MEDIAN_MULTIPLES,
    build_qualitative_governance_flags,
    capitalize_operating_leases,
    capitalize_rd_asset,
    compute_altman_z_double_prime,
    compute_apv_valuation,
    compute_autonomous_ke,
    compute_bank_excess_return_and_fcfe,
    compute_beneish_m_score,
    compute_consistent_pegy,
    compute_dcf_v2_with_guardrails,
    compute_dynamic_margin_of_safety,
    compute_high_growth_tam_sanity_check,
    compute_market_value_wacc,
    compute_ncwc_metrics,
    compute_novy_marx_gpa,
    compute_piotroski_f_score,
    compute_roe_leverage_decomposition,
    compute_sloan_op_and_rsst,
    compute_sotp_v2,
    compute_sustainable_growth_g_star,
    compute_synthetic_rating_and_kd,
    compute_true_net_capex_and_reinvestment,
    convert_book_debt_to_market_value,
    enforce_anti_sbc_cash_flows,
    evaluate_cash_tax_ratio,
    evaluate_companion_variable_guards,
    evaluate_eva_and_gaming_alerts,
    evaluate_rpo_and_contract_assets,
    normalize_cyclical_mid_cycle_flows,
    validate_multiple_consistency,
)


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


_JURISDICTION_MARGINAL_TAX_RATE: Dict[str, float] = {
    "US": 0.21, "USA": 0.21,
    "NL": 0.258, "NLD": 0.258,
    "TW": 0.20, "TWN": 0.20,
    "SG": 0.17, "SGP": 0.17,
    "BR": 0.34, "BRA": 0.34,
    "DE": 0.30, "DEU": 0.30,
    "FR": 0.25, "FRA": 0.25,
    "GB": 0.25, "UK": 0.25, "GBR": 0.25,
    "CH": 0.15, "CHE": 0.15,
    "JP": 0.306, "JPN": 0.306,
    "CN": 0.25, "CHN": 0.25,
    "KR": 0.24, "KOR": 0.24,
    "IN": 0.252, "IND": 0.252,
    "MX": 0.30, "MEX": 0.30,
    "CA": 0.265, "CAN": 0.265,
    "AU": 0.30, "AUS": 0.30,
    "LATAM": 0.30,
}

_ALL_12_KPI_KEYS = (
    "Revenue", "Gross Profit", "EBIT", "EBITDA", "NOPAT", "Net Income",
    "CFO", "FCF", "EPS", "Dividends", "Book Value", "ROIC",
)


@dataclass
class EquityFullAnalysis:
    ticker: str
    company_name: str
    sector_vertical: str
    sector_label: str
    currency: str
    current_price: Optional[float]
    market_cap_b: Optional[float]
    enterprise_value_b: Optional[float]
    # 2.1 Financial Health & Forensic Accounting
    forensic_health: Dict[str, Any]
    cagr_matrix_12_kpis: Dict[str, Dict[str, Optional[float]]]  # 12 KPIs x {3y, 5y, 10y}
    # 2.2 Side-by-Side Multi-Method Valuation Engine
    valuation_methods: Dict[str, Any]
    # 2.3 Qualitative, Strategic, Porter 5-Forces & Sectorial Lens
    qualitative_strategy: Dict[str, Any]
    telemetry_source: str = "STATIC_KB_REFERENCE"
    data_warnings: List[str] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.company_name


# Institutional reference fundamental and 3y/5y/10y historical database across portfolio equities
# (Guarantees 10-year depth even when public APIs truncate historical balance sheet statements)
EQUITY_FUNDAMENTAL_KB: Dict[str, Dict[str, Any]] = {
    "AAPL": {
        "name": "Apple Inc.",
        "sector_vertical": "TECH_CASH_COW",
        "sector_label": "Big Tech / Cash Cow & Consumer Ecosystem",
        "default_px": 228.50,
        "mcap_b": 3480.0,
        "ev_b": 3535.0,
        "beta": 1.18,
        "sloan_pct": -11.4,  # (NI - FCO - FCI) / Total Assets
        "fco_b": 118.3,
        "fci_b": 2.9,
        "ebitda_b": 134.6,
        "ebit_b": 123.2,
        "net_income_b": 101.2,
        "nopat_b": 98.5,
        "total_assets_b": 365.0,
        "nwc_b": -18.4,
        "fco_5y_history_b": [104.0, 122.1, 110.5, 114.3, 118.3],
        "roic_goodwill_pct": 54.8,
        "goodwill_b": 0.0,
        "dupont_margin_pct": 25.9,
        "dupont_turnover_x": 1.07,
        "dupont_leverage_x": 5.82,
        "current_ratio": 0.94,
        "cash_after_annual_exp_positive": True,
        "cash_b": 65.2,
        "interest_coverage_x": 38.5,
        "debt_to_ebitda": 0.81,
        "debt_to_assets_pct": 29.8,
        "debt_to_equity_pct": 168.0,
        "sss_retail": "+3.2% (Apple Retail Stores Comp)",
        # 12 KPIs CAGRs (3y, 5y, 10y in %)
        "cagrs": {
            "Revenue": {"3y": 2.8, "5y": 8.5, "10y": 7.9},
            "Gross Profit": {"3y": 5.4, "5y": 12.1, "10y": 9.8},
            "EBIT": {"3y": 4.9, "5y": 13.8, "10y": 9.2},
            "EBITDA": {"3y": 4.6, "5y": 12.9, "10y": 9.1},
            "NOPAT": {"3y": 5.1, "5y": 13.5, "10y": 9.6},
            "Net Income": {"3y": 3.8, "5y": 12.6, "10y": 9.4},
            "CFO": {"3y": 3.2, "5y": 11.2, "10y": 7.8},
            "FCF": {"3y": 3.9, "5y": 12.8, "10y": 8.5},
            "EPS": {"3y": 6.9, "5y": 16.2, "10y": 13.4},
            "Dividends": {"3y": 4.8, "5y": 5.6, "10y": 7.9},
            "Book Value": {"3y": -2.1, "5y": -6.5, "10y": -5.8},
            "ROIC": {"3y": 8.2, "5y": 14.5, "10y": 11.2},
        },
        # Valuation parameters
        "fcf_b": 108.8,
        "maint_capex_b": 7.5,
        "da_b": 11.4,
        "delta_nwc_b": 2.1,
        "pe_curr": 33.8,
        "pe_ntm": 29.5,
        "pe_sector": 28.0,
        "pe_5y_avg": 28.9,
        "ev_ebitda_curr": 26.2,
        "ev_ebitda_sector": 21.5,
        "ev_ebit_ntm": 25.4,
        "ev_fcf_ntm": 28.8,
        "pb_curr": 52.0,
        "ptbv_curr": 52.0,
        "eps_growth_ntm_pct": 11.8,
        "consensus_g_fund_pct": 12.5,
        "retention_rate": 0.85,
        "div_yield_pct": 0.45,
        "buyback_yield_pct": 2.85,
        "sotp_segments": [
            {"segment": "iPhone, Mac, iPad & Wearables Hardware", "rev_share_pct": 74.0, "peer_benchmark": "Consumer Tech Hardware (20x EV/EBIT)", "segment_val_per_share": 138.0},
            {"segment": "Apple Services, App Store, iCloud & Pay", "rev_share_pct": 26.0, "peer_benchmark": "SaaS / Payment Rails (34x EV/EBIT)", "segment_val_per_share": 98.0},
        ],
        # Qualitative & Sector
        "roic_op_margin_pct": 31.5,
        "roic_cap_turnover_x": 1.74,
        "roic_pillar": "Operating Margin & Asset Turnover with Efficient Negative Working Capital",
        "rd_to_sales_pct": 7.8,
        "ltv_cac": 19.5,
        "gm_5y_series": [38.2, 41.8, 43.3, 44.1, 46.2],
        "gm_trend_status": "Strong Expansion (+8.0 pp in 5y — Services Mix Shift & In-House Apple Silicon)",
        "moat_type": "Wide Moat (4 Pillars: Closed iOS Ecosystem, High Switching Costs, Global Brand Equity, App Store Network Effects)",
        "porter": "Rivalry: Moderate | Suppliers: Low (TSMC Priority Capacity) | Customers: Very Low (92% Retention Rate) | Substitutes: Very Low | New Entrants: Nil",
        "ceo_skin": "Tim Cook (> USD 1.8B in equity) + Executive Compensation tied to S&P 500 85th percentile TSR",
        "capital_alloc": "Gold-Standard Allocator: > USD 95B/year in Share Buybacks (reducing float ~38% in decade) + R&D focused on proprietary silicon",
        "tag_along": "100% Tag Along / Delaware General Corporation Law Fiduciary Protection (SEC)",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity (Zero Liquidity Risk; Managed Asian Supply Chain Exposure)",
        "common_size_vs_peers": "Gross Margin 46.2% (vs Hardware Sector 34.0%) | EBIT Margin 31.5% (vs Peers 18.2%) | Monopolistic Global Smartphone Profit Share (>80%)",
    },
    "MSFT": {
        "name": "Microsoft Corporation",
        "sector_vertical": "TECH_CASH_COW",
        "sector_label": "Big Tech / Enterprise Cloud & AI Monopoly",
        "default_px": 425.00,
        "mcap_b": 3160.0,
        "ev_b": 3185.0,
        "beta": 0.95,
        "sloan_pct": -7.8,
        "fco_b": 118.5,
        "fci_b": -44.5,
        "ebitda_b": 136.5,
        "ebit_b": 109.4,
        "net_income_b": 88.1,
        "nopat_b": 88.6,
        "total_assets_b": 512.0,
        "nwc_b": 34.2,
        "fco_5y_history_b": [76.7, 89.0, 87.6, 118.5, 122.4],
        "roic_goodwill_pct": 29.8,
        "goodwill_b": 119.0,
        "dupont_margin_pct": 36.0,
        "dupont_turnover_x": 0.48,
        "dupont_leverage_x": 1.91,
        "current_ratio": 1.27,
        "cash_after_annual_exp_positive": True,
        "cash_b": 75.5,
        "interest_coverage_x": 42.0,
        "debt_to_ebitda": 0.52,
        "debt_to_assets_pct": 14.2,
        "debt_to_equity_pct": 27.1,
        "sss_retail": "N/A (Enterprise Cloud / B2B Software — Net Retention > 118%)",
        "cagrs": {
            "Revenue": {"3y": 13.4, "5y": 14.3, "10y": 10.9},
            "Gross Profit": {"3y": 14.1, "5y": 15.6, "10y": 11.8},
            "EBIT": {"3y": 16.2, "5y": 20.5, "10y": 14.7},
            "EBITDA": {"3y": 16.8, "5y": 19.8, "10y": 14.5},
            "NOPAT": {"3y": 15.9, "5y": 19.4, "10y": 14.6},
            "Net Income": {"3y": 12.9, "5y": 17.5, "10y": 14.9},
            "CFO": {"3y": 15.5, "5y": 17.8, "10y": 13.9},
            "FCF": {"3y": 9.8, "5y": 14.2, "10y": 11.4},
            "EPS": {"3y": 13.6, "5y": 18.4, "10y": 15.8},
            "Dividends": {"3y": 10.2, "5y": 10.1, "10y": 9.8},
            "Book Value": {"3y": 23.5, "5y": 21.2, "10y": 11.6},
            "ROIC": {"3y": 2.4, "5y": 5.8, "10y": 7.4},
        },
        "fcf_b": 74.1,
        "maint_capex_b": 18.0,
        "da_b": 22.3,
        "delta_nwc_b": 1.8,
        "pe_curr": 34.5,
        "pe_ntm": 30.2,
        "pe_sector": 31.0,
        "pe_5y_avg": 32.4,
        "ev_ebitda_curr": 23.3,
        "ev_ebitda_sector": 22.0,
        "ev_ebit_ntm": 24.8,
        "ev_fcf_ntm": 31.5,
        "pb_curr": 11.8,
        "ptbv_curr": 21.2,
        "eps_growth_ntm_pct": 14.8,
        "consensus_g_fund_pct": 16.0,
        "retention_rate": 0.75,
        "div_yield_pct": 0.78,
        "buyback_yield_pct": 0.65,
        "sotp_segments": [
            {"segment": "Intelligent Cloud (Azure, Windows Server, GitHub)", "rev_share_pct": 43.0, "peer_benchmark": "Hyperscale Cloud (33x EV/EBIT)", "segment_val_per_share": 215.0},
            {"segment": "Productivity & Business (Office 365, LinkedIn, Dynamics)", "rev_share_pct": 33.0, "peer_benchmark": "Enterprise SaaS Monopoly (28x EV/EBIT)", "segment_val_per_share": 158.0},
            {"segment": "More Personal Computing (Windows OEM, Activision/Xbox)", "rev_share_pct": 24.0, "peer_benchmark": "Gaming & OS Software (18x EV/EBIT)", "segment_val_per_share": 69.0},
        ],
        "roic_op_margin_pct": 44.6,
        "roic_cap_turnover_x": 0.67,
        "roic_pillar": "B2B Enterprise Monopoly Operating Margin (44.6%) + Annual Recurring Subscription Revenue",
        "rd_to_sales_pct": 12.0,
        "ltv_cac": 18.2,
        "gm_5y_series": [67.8, 68.9, 68.4, 68.9, 69.8],
        "gm_trend_status": "Elite Plateau Stability (~70% — Resilient Pricing Power across Copilot & E5 Suites)",
        "moat_type": "Wide Moat (4 Pillars: Insurmountable Enterprise Switching Costs, Network Effects, Azure Infrastructure Scale, Intangible Assets)",
        "porter": "Rivalry: Moderate in Hyperscale Cloud / Nil in Office | Suppliers: Low | Customers: Very Low (Deep Enterprise IT Lock-In) | Substitutes: Very Low | New Entrants: Nil",
        "ceo_skin": "Satya Nadella (> USD 900M in stock holdings) with bonuses tied to Azure Growth, ROIC and Relative TSR",
        "capital_alloc": "Operational Excellence: Hyperscale AI/Cloud CapEx backed by > USD 250B contract backlog + 20-year dividend growth track record + Disciplined accretive M&A",
        "tag_along": "100% Tag Along / SEC Fiduciary Governance Protection",
        "country_liquidity_risk": "United States — AAA Sovereign Corporate Rating (World's highest corporate credit rating, superior to US Sovereign Debt)",
        "common_size_vs_peers": "Operating Margin 44.6% (vs Software Sector 26.5%) | Net Margin 36.0% (vs Peers 19.0%) | Intact B2B Enterprise Monopoly",
    },
    "GOOGL": {
        "name": "Alphabet Inc.",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "High-Growth Tech & AI Infrastructure (Search, Cloud, TPUs & Waymo)",
        "default_px": 182.00,
        "mcap_b": 2240.0,
        "ev_b": 2165.0,
        "beta": 1.04,
        "sloan_pct": -8.9,
        "fco_b": 115.4,
        "fci_b": -38.2,
        "ebitda_b": 128.5,
        "ebit_b": 106.8,
        "net_income_b": 94.3,
        "nopat_b": 85.4,
        "total_assets_b": 430.0,
        "nwc_b": 78.5,
        "fco_5y_history_b": [65.1, 91.6, 91.5, 101.7, 115.4],
        "roic_goodwill_pct": 31.4,
        "goodwill_b": 29.2,
        "dupont_margin_pct": 27.7,
        "dupont_turnover_x": 0.79,
        "dupont_leverage_x": 1.42,
        "current_ratio": 1.95,
        "cash_after_annual_exp_positive": True,
        "cash_b": 93.2,
        "interest_coverage_x": 285.0,
        "debt_to_ebitda": 0.11,
        "debt_to_assets_pct": 3.4,
        "debt_to_equity_pct": 4.8,
        "sss_retail": "N/A (Global Digital Platform — Constant TAC efficiency)",
        "cagrs": {
            "Revenue": {"3y": 10.8, "5y": 16.2, "10y": 17.8},
            "Gross Profit": {"3y": 11.5, "5y": 17.0, "10y": 16.9},
            "EBIT": {"3y": 13.8, "5y": 24.5, "10y": 20.2},
            "EBITDA": {"3y": 13.2, "5y": 22.1, "10y": 19.4},
            "NOPAT": {"3y": 14.0, "5y": 23.8, "10y": 19.9},
            "Net Income": {"3y": 11.9, "5y": 22.4, "10y": 20.5},
            "CFO": {"3y": 9.4, "5y": 16.8, "10y": 17.9},
            "FCF": {"3y": 4.5, "5y": 17.5, "10y": 18.2},
            "EPS": {"3y": 14.8, "5y": 25.1, "10y": 21.8},
            "Dividends": {"3y": 100.0, "5y": 100.0, "10y": 100.0},
            "Book Value": {"3y": 8.4, "5y": 10.2, "10y": 11.5},
            "ROIC": {"3y": 6.2, "5y": 11.8, "10y": 8.4},
        },
        "fcf_b": 72.8,
        "maint_capex_b": 16.5,
        "da_b": 15.2,
        "delta_nwc_b": 1.2,
        "pe_curr": 23.8,
        "pe_ntm": 20.4,
        "pe_sector": 26.5,
        "pe_5y_avg": 25.8,
        "ev_ebitda_curr": 16.8,
        "ev_ebitda_sector": 19.5,
        "ev_ebit_ntm": 18.2,
        "ev_fcf_ntm": 21.4,
        "pb_curr": 7.4,
        "ptbv_curr": 8.2,
        "eps_growth_ntm_pct": 15.2,
        "consensus_g_fund_pct": 16.5,
        "retention_rate": 0.90,
        "div_yield_pct": 0.44,
        "buyback_yield_pct": 2.95,
        "sotp_segments": [
            {"segment": "Google Search, YouTube & Android Ads", "rev_share_pct": 76.0, "peer_benchmark": "Digital Ad Monopoly (21x EV/EBIT)", "segment_val_per_share": 146.0},
            {"segment": "Google Cloud Platform (GCP & Workspace AI)", "rev_share_pct": 13.0, "peer_benchmark": "Cloud Infrastructure (30x EV/EBIT)", "segment_val_per_share": 44.0},
            {"segment": "Waymo Autonomous Driving, Verily & Net Cash", "rev_share_pct": 11.0, "peer_benchmark": "Waymo Valuation + Net Cash USD 78B", "segment_val_per_share": 18.0},
        ],
        "roic_op_margin_pct": 31.4,
        "roic_cap_turnover_x": 1.00,
        "roic_pillar": "Elevated Operating Margin + Massive Scale Advantage from In-House TPU AI Infrastructure",
        "rd_to_sales_pct": 13.6,
        "ltv_cac": 16.8,
        "gm_5y_series": [53.6, 56.9, 55.4, 56.6, 58.1],
        "gm_trend_status": "Solid Expansion (+4.5 pp in 5y — Operating Leverage in Google Cloud and YouTube Subscriptions)",
        "moat_type": "Wide Moat (4 Pillars: Global Network Effects in Search/YouTube/Android, Proprietary Data Assets, TPU Cluster Scale, Cost Advantage)",
        "porter": "Rivalry: Moderate | Suppliers: Low (Custom Silicon TPUs) | Customers: Low (Massively Fragmented Advertiser Base) | Substitutes: Medium (Generative AI Search) | New Entrants: Very Low",
        "ceo_skin": "Founders (Larry Page & Sergey Brin) retain > 51% voting power and > USD 240B in common equity; Sundar Pichai equity-aligned",
        "capital_alloc": "Strong Discipline: USD 62B/year in share repurchases + newly inaugurated regular dividend + leadership investments in Frontier AI / Waymo",
        "tag_along": "Delaware Dual-Class Structure (Class A/B/C) under strict SEC oversight",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity (Net cash reserves exceeding USD 78 billion)",
        "common_size_vs_peers": "Gross Margin 58.1% | EBIT Margin 31.4% (vs Digital Media/Tech Sector 22.0%) | 89% Global Search Market Dominance",
    },
    "AMZN": {
        "name": "Amazon.com Inc.",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "High-Growth Tech / AWS Cloud, Logistics & Ads",
        "default_px": 210.00,
        "mcap_b": 2205.0,
        "ev_b": 2260.0,
        "beta": 1.15,
        "sloan_pct": -9.6,
        "fco_b": 112.7,
        "fci_b": -58.4,
        "ebitda_b": 118.2,
        "ebit_b": 64.8,
        "net_income_b": 52.4,
        "nopat_b": 51.8,
        "total_assets_b": 565.0,
        "nwc_b": -14.2,
        "fco_5y_history_b": [66.1, 46.3, 46.8, 84.9, 112.7],
        "roic_goodwill_pct": 21.8,
        "goodwill_b": 22.8,
        "dupont_margin_pct": 8.4,
        "dupont_turnover_x": 1.10,
        "dupont_leverage_x": 2.28,
        "current_ratio": 1.08,
        "cash_after_annual_exp_positive": True,
        "cash_b": 88.0,
        "interest_coverage_x": 24.5,
        "debt_to_ebitda": 0.58,
        "debt_to_assets_pct": 12.1,
        "debt_to_equity_pct": 27.6,
        "sss_retail": "+4.2% (Physical Stores / Whole Foods + 11% Online GMV Growth)",
        "cagrs": {
            "Revenue": {"3y": 10.6, "5y": 17.4, "10y": 21.5},
            "Gross Profit": {"3y": 15.2, "5y": 21.3, "10y": 26.8},
            "EBIT": {"3y": 37.5, "5y": 34.8, "10y": 48.2},
            "EBITDA": {"3y": 24.8, "5y": 26.1, "10y": 31.4},
            "NOPAT": {"3y": 36.2, "5y": 33.9, "10y": 46.5},
            "Net Income": {"3y": 18.5, "5y": 35.2, "10y": 44.0},
            "CFO": {"3y": 34.5, "5y": 24.0, "10y": 32.5},
            "FCF": {"3y": 65.0, "5y": 18.5, "10y": 36.2},
            "EPS": {"3y": 17.8, "5y": 34.0, "10y": 42.1},
            "Dividends": {"3y": 0.0, "5y": 0.0, "10y": 0.0},
            "Book Value": {"3y": 22.4, "5y": 31.8, "10y": 34.5},
            "ROIC": {"3y": 21.0, "5y": 14.2, "10y": 18.6},
        },
        "fcf_b": 54.3,
        "maint_capex_b": 24.0,
        "da_b": 50.2,
        "delta_nwc_b": 3.5,
        "pe_curr": 42.1,
        "pe_ntm": 34.0,
        "pe_sector": 32.0,
        "pe_5y_avg": 58.0,
        "ev_ebitda_curr": 19.1,
        "ev_ebitda_sector": 20.5,
        "ev_ebit_ntm": 25.8,
        "ev_fcf_ntm": 32.4,
        "pb_curr": 8.9,
        "ptbv_curr": 9.8,
        "eps_growth_ntm_pct": 23.5,
        "consensus_g_fund_pct": 22.0,
        "retention_rate": 1.00,
        "div_yield_pct": 0.0,
        "buyback_yield_pct": 0.45,
        "sotp_segments": [
            {"segment": "AWS (Amazon Web Services Cloud & AI)", "rev_share_pct": 17.0, "peer_benchmark": "Cloud Pure-Play (32x EV/EBIT)", "segment_val_per_share": 124.0},
            {"segment": "Amazon Digital Advertising Services", "rev_share_pct": 9.0, "peer_benchmark": "High-Margin Retail Media (26x EV/EBIT)", "segment_val_per_share": 52.0},
            {"segment": "North America & International Retail + Prime", "rev_share_pct": 74.0, "peer_benchmark": "Omnichannel E-Commerce (1.4x EV/Sales)", "segment_val_per_share": 64.0},
        ],
        "roic_op_margin_pct": 10.4,
        "roic_cap_turnover_x": 2.10,
        "roic_pillar": "High Retail Inventory Turnover + Accelerating Margin Expansion in AWS (36% EBIT Margin) and Retail Media Ads (>50%)",
        "rd_to_sales_pct": 13.8,
        "ltv_cac": 17.5,
        "gm_5y_series": [39.6, 42.0, 43.8, 47.0, 49.2],
        "gm_trend_status": "Structural Expansion (+9.6 pp in 5y — Fast-Growing Mix of AWS, 3P Marketplace Fees, and High-Margin Advertising)",
        "moat_type": "Wide Moat (4 Pillars: Scale Cost Advantage in Logistics, Bilateral Prime Marketplace Network Effects, High AWS Switching Costs, Brand Equity)",
        "porter": "Rivalry: Moderate | Suppliers: Very Low (Millions of independent 3P sellers) | Customers: Low (98% Prime Membership Retention) | Substitutes: Low | New Entrants: Very Low",
        "ceo_skin": "Jeff Bezos holds ~9% of equity (> USD 195B); Andy Jassy compensated almost entirely in multi-year restricted stock units",
        "capital_alloc": "Relentless Reinvestment Machine: 100% of CFO reinvested into automated fulfillment centers, custom silicon (Trainium/Inferentia), and AWS data centers",
        "tag_along": "100% Tag Along / Delaware Fiduciary Protection (SEC)",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity",
        "common_size_vs_peers": "Gross Margin 49.2% (vs Traditional Retail 24.5%) | CFO/EBITDA Conversion 0.95x | Global Cloud Market Share Leadership (31%)",
    },
    "NVDA": {
        "name": "NVIDIA Corporation",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "High-Growth Tech / AI Accelerated Computing & CUDA",
        "default_px": 142.00,
        "mcap_b": 3480.0,
        "ev_b": 3452.0,
        "beta": 1.65,
        "sloan_pct": -2.4,
        "fco_b": 64.5,
        "fci_b": -4.2,
        "ebitda_b": 78.5,
        "ebit_b": 75.8,
        "net_income_b": 63.2,
        "nopat_b": 64.4,
        "total_assets_b": 98.0,
        "nwc_b": 52.0,
        "fco_5y_history_b": [5.8, 9.1, 5.6, 28.1, 64.5],
        "roic_goodwill_pct": 88.5,
        "goodwill_b": 4.4,
        "dupont_margin_pct": 55.4,
        "dupont_turnover_x": 1.16,
        "dupont_leverage_x": 1.58,
        "current_ratio": 4.10,
        "cash_after_annual_exp_positive": True,
        "cash_b": 38.5,
        "interest_coverage_x": 295.0,
        "debt_to_ebitda": 0.12,
        "debt_to_assets_pct": 9.8,
        "debt_to_equity_pct": 15.5,
        "sss_retail": "N/A (Semiconductors / AI Data Center Infrastructure)",
        "cagrs": {
            "Revenue": {"3y": 64.5, "5y": 60.2, "10y": 37.8},
            "Gross Profit": {"3y": 72.4, "5y": 66.8, "10y": 41.2},
            "EBIT": {"3y": 96.0, "5y": 89.5, "10y": 52.4},
            "EBITDA": {"3y": 91.2, "5y": 84.0, "10y": 49.8},
            "NOPAT": {"3y": 94.5, "5y": 88.2, "10y": 51.6},
            "Net Income": {"3y": 86.4, "5y": 85.1, "10y": 50.8},
            "CFO": {"3y": 92.0, "5y": 68.5, "10y": 46.2},
            "FCF": {"3y": 95.5, "5y": 71.0, "10y": 47.9},
            "EPS": {"3y": 87.2, "5y": 85.8, "10y": 51.2},
            "Dividends": {"3y": 28.0, "5y": 18.5, "10y": 11.4},
            "Book Value": {"3y": 32.5, "5y": 38.4, "10y": 31.0},
            "ROIC": {"3y": 48.0, "5y": 42.5, "10y": 28.4},
        },
        "fcf_b": 60.8,
        "maint_capex_b": 2.5,
        "da_b": 2.7,
        "delta_nwc_b": -3.1,
        "pe_curr": 52.0,
        "pe_ntm": 32.8,
        "pe_sector": 34.0,
        "pe_5y_avg": 54.5,
        "ev_ebitda_curr": 44.0,
        "ev_ebitda_sector": 26.0,
        "ev_ebit_ntm": 29.2,
        "ev_fcf_ntm": 31.8,
        "pb_curr": 56.0,
        "ptbv_curr": 60.2,
        "eps_growth_ntm_pct": 34.0,
        "consensus_g_fund_pct": 32.0,
        "retention_rate": 0.98,
        "div_yield_pct": 0.03,
        "buyback_yield_pct": 1.15,
        "sotp_segments": [
            {"segment": "Data Center AI Systems (Blackwell, Hopper, NVLink, CUDA)", "rev_share_pct": 87.0, "peer_benchmark": "AI Compute Monopoly (34x EV/EBIT NTM)", "segment_val_per_share": 141.0},
            {"segment": "Gaming, AI PC & Professional Visualization (RTX)", "rev_share_pct": 11.0, "peer_benchmark": "High-End GPU Design (22x EV/EBIT)", "segment_val_per_share": 14.0},
            {"segment": "Automotive, Robotics (Omniverse / DRIVE) & Net Cash", "rev_share_pct": 2.0, "peer_benchmark": "Autonomous Software + Net Cash USD 29B", "segment_val_per_share": 6.0},
        ],
        "roic_op_margin_pct": 62.1,
        "roic_cap_turnover_x": 1.43,
        "roic_pillar": "Extraordinary Monopolistic Operating Margin (62.1%) + Asset-Light Fabless Business Model",
        "rd_to_sales_pct": 9.8,
        "ltv_cac": 24.0,
        "gm_5y_series": [62.3, 64.9, 56.9, 72.7, 75.2],
        "gm_trend_status": "Historic Expansion (+12.9 pp in 5y — Unrivaled Monopoly Pricing Power across Accelerated AI Compute Clusters)",
        "moat_type": "Wide Moat (4 Pillars: CUDA 5.5M Dev Ecosystem, Software/NVLink Network Switching Costs, Patents, R&D Scale)",
        "porter": "Rivalry: Low (90%+ share in AI Training) | Suppliers: High (TSMC CoWoS Dependency) | Customers: Moderate | Substitutes: Low (Partial ASICs) | New Entrants: Very Low",
        "ceo_skin": "Jensen Huang (Founder/CEO) holds ~3.5% of common equity (> USD 120B in direct skin in the game)",
        "capital_alloc": "Flawless Execution: 100% organic focus on annual architecture cadence (Hopper -> Blackwell -> Rubin) + USD 50B share buybacks",
        "tag_along": "100% Tag Along / Delaware Fiduciary Protection (SEC)",
        "country_liquidity_risk": "United States — Level 1 Liquidity (Geopolitical Monitoring: TSMC Taiwan packaging concentration & BIS/China export restrictions)",
        "common_size_vs_peers": "Gross Margin 75.2% (vs AMD 51.0% & Intel 41.0%) | EBIT Margin 62.1% (vs Semiconductor Sector 24.0%) | Absolute Datacenter Monopoly",
    },
    "META": {
        "name": "Meta Platforms Inc.",
        "sector_vertical": "TECH_CASH_COW",
        "sector_label": "Big Tech / Social Attention Monopoly & AI Ads",
        "default_px": 595.00,
        "mcap_b": 1505.0,
        "ev_b": 1482.0,
        "beta": 1.22,
        "sloan_pct": -10.8,
        "fco_b": 82.6,
        "fci_b": -34.0,
        "ebitda_b": 84.5,
        "ebit_b": 64.2,
        "net_income_b": 55.4,
        "nopat_b": 53.9,
        "total_assets_b": 245.0,
        "nwc_b": 42.5,
        "fco_5y_history_b": [38.8, 57.7, 50.5, 71.1, 82.6],
        "roic_goodwill_pct": 34.2,
        "goodwill_b": 20.8,
        "dupont_margin_pct": 35.6,
        "dupont_turnover_x": 0.64,
        "dupont_leverage_x": 1.50,
        "current_ratio": 2.68,
        "cash_after_annual_exp_positive": True,
        "cash_b": 60.8,
        "interest_coverage_x": 88.0,
        "debt_to_ebitda": 0.44,
        "debt_to_assets_pct": 15.2,
        "debt_to_equity_pct": 22.8,
        "sss_retail": "N/A (3.29B Daily Active People — ARPU expanding +14% YoY)",
        "cagrs": {
            "Revenue": {"3y": 11.2, "5y": 17.5, "10y": 28.4},
            "Gross Profit": {"3y": 11.6, "5y": 17.3, "10y": 28.1},
            "EBIT": {"3y": 12.8, "5y": 21.8, "10y": 29.0},
            "EBITDA": {"3y": 13.5, "5y": 21.2, "10y": 28.6},
            "NOPAT": {"3y": 13.1, "5y": 21.5, "10y": 29.2},
            "Net Income": {"3y": 12.1, "5y": 24.5, "10y": 33.8},
            "CFO": {"3y": 12.8, "5y": 17.9, "10y": 29.5},
            "FCF": {"3y": 10.4, "5y": 18.8, "10y": 27.6},
            "EPS": {"3y": 15.4, "5y": 27.2, "10y": 35.1},
            "Dividends": {"3y": 100.0, "5y": 100.0, "10y": 100.0},
            "Book Value": {"3y": 9.8, "5y": 11.4, "10y": 16.5},
            "ROIC": {"3y": 7.5, "5y": 11.2, "10y": 12.4},
        },
        "fcf_b": 51.2,
        "maint_capex_b": 14.0,
        "da_b": 13.8,
        "delta_nwc_b": 1.4,
        "pe_curr": 27.1,
        "pe_ntm": 23.4,
        "pe_sector": 26.5,
        "pe_5y_avg": 24.8,
        "ev_ebitda_curr": 17.5,
        "ev_ebitda_sector": 19.5,
        "ev_ebit_ntm": 19.8,
        "ev_fcf_ntm": 24.2,
        "pb_curr": 9.2,
        "ptbv_curr": 10.4,
        "eps_growth_ntm_pct": 16.8,
        "consensus_g_fund_pct": 18.0,
        "retention_rate": 0.91,
        "div_yield_pct": 0.34,
        "buyback_yield_pct": 2.75,
        "sotp_segments": [
            {"segment": "Family of Apps (Instagram, WhatsApp, Facebook, Threads)", "rev_share_pct": 98.5, "peer_benchmark": "Global Ad Network Core EBIT (~USD 82B at 21x)", "segment_val_per_share": 665.0},
            {"segment": "Reality Labs (Ray-Ban Meta AI Glasses / Quest) + Net Cash", "rev_share_pct": 1.5, "peer_benchmark": "R&D Capex Discount (-USD 40/share) + Net Cash", "segment_val_per_share": -20.0},
        ],
        "roic_op_margin_pct": 41.2,
        "roic_cap_turnover_x": 0.83,
        "roic_pillar": "Operating Margin of 41.2% in Core Family of Apps (masked by Reality Labs R&D)",
        "rd_to_sales_pct": 24.5,
        "ltv_cac": 18.0,
        "gm_5y_series": [80.6, 80.8, 79.6, 80.8, 81.5],
        "gm_trend_status": "Exceptional Stability (>81% — Highest Gross Margin among all Big Tech peers)",
        "moat_type": "Wide Moat (4 Pillars: 3.29B Daily Active People Network Effect, Social Graph, AI Ads Algorithm, Scale)",
        "porter": "Rivalry: Moderate (TikTok/YouTube) | Suppliers: Low | Customers: Low (10M+ SMB advertisers) | Substitutes: Low | New Entrants: Very Low",
        "ceo_skin": "Mark Zuckerberg (Founder/CEO) holds ~13.5% total equity (> USD 200B) and Class B super-voting control",
        "capital_alloc": "Strong Steward: Permanent operational efficiency discipline + Open-Source AI (Llama) leadership + Opportunistic trough share repurchases",
        "tag_along": "Dual-Class (A/B) structure under Delaware law / SEC",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity",
        "common_size_vs_peers": "Gross Margin 81.5% (vs Google 58.1% & Snap 54.0%) | EBIT Margin 41.2% | Industry-leading AI ad conversion rates",
    },
    "V": {
        "name": "Visa Inc.",
        "sector_vertical": "FINANCIAL_TOLLBOOTH",
        "sector_label": "Financial Tollbooth / Global Payment Network Rails",
        "default_px": 308.00,
        "mcap_b": 612.0,
        "ev_b": 618.0,
        "beta": 0.88,
        "sloan_pct": -12.6,
        "fco_b": 20.4,
        "fci_b": -1.2,
        "ebitda_b": 25.2,
        "ebit_b": 24.1,
        "net_income_b": 19.7,
        "nopat_b": 19.5,
        "total_assets_b": 92.5,
        "nwc_b": 8.4,
        "fco_5y_history_b": [10.4, 15.2, 18.8, 20.8, 20.4],
        "roic_goodwill_pct": 46.8,
        "goodwill_b": 18.2,
        "dupont_margin_pct": 54.8,
        "dupont_turnover_x": 0.39,
        "dupont_leverage_x": 2.32,
        "current_ratio": 1.45,
        "cash_after_annual_exp_positive": True,
        "cash_b": 15.8,
        "interest_coverage_x": 39.0,
        "debt_to_ebitda": 0.82,
        "debt_to_assets_pct": 22.4,
        "debt_to_equity_pct": 52.0,
        "sss_retail": "N/A (Global Processed Volume USD 15.5T, +8% YoY)",
        "cagrs": {
            "Revenue": {"3y": 14.2, "5y": 9.4, "10y": 11.0},
            "Gross Profit": {"3y": 14.5, "5y": 9.5, "10y": 11.2},
            "EBIT": {"3y": 14.8, "5y": 10.1, "10y": 11.9},
            "EBITDA": {"3y": 14.6, "5y": 10.0, "10y": 11.8},
            "NOPAT": {"3y": 15.1, "5y": 10.4, "10y": 12.5},
            "Net Income": {"3y": 17.0, "5y": 10.3, "10y": 13.8},
            "CFO": {"3y": 10.5, "5y": 9.8, "10y": 11.4},
            "FCF": {"3y": 10.2, "5y": 9.9, "10y": 11.6},
            "EPS": {"3y": 19.2, "5y": 12.6, "10y": 16.2},
            "Dividends": {"3y": 16.5, "5y": 15.8, "10y": 17.9},
            "Book Value": {"3y": 3.5, "5y": 4.2, "10y": 5.1},
            "ROIC": {"3y": 11.2, "5y": 8.4, "10y": 9.5},
        },
        "fcf_b": 19.1,
        "maint_capex_b": 1.1,
        "da_b": 1.1,
        "delta_nwc_b": 0.2,
        "pe_curr": 31.0,
        "pe_ntm": 26.8,
        "pe_sector": 25.0,
        "pe_5y_avg": 31.8,
        "ev_ebitda_curr": 24.5,
        "ev_ebitda_sector": 21.0,
        "ev_ebit_ntm": 22.8,
        "ev_fcf_ntm": 27.5,
        "pb_curr": 15.4,
        "ptbv_curr": 28.0,
        "eps_growth_ntm_pct": 13.2,
        "consensus_g_fund_pct": 14.0,
        "retention_rate": 0.78,
        "div_yield_pct": 0.76,
        "buyback_yield_pct": 2.65,
        "sotp_segments": [
            {"segment": "Core Payment Rails (VisaNet Credit/Debit & Cross-Border)", "rev_share_pct": 72.0, "peer_benchmark": "Global Payment Duopoly (26x EV/EBIT)", "segment_val_per_share": 232.0},
            {"segment": "Value-Added Services, Risk/Fraud AI & Visa Direct", "rev_share_pct": 28.0, "peer_benchmark": "High-Growth FinTech Software (32x EV/EBIT)", "segment_val_per_share": 102.0},
        ],
        "roic_op_margin_pct": 67.0,
        "roic_cap_turnover_x": 0.70,
        "roic_pillar": "Pure Financial Tollbooth: 67.0% Operating Margin with CapEx < 4% of Revenue (Zero Balance Sheet Credit Risk)",
        "rd_to_sales_pct": 4.2,
        "ltv_cac": 22.0,
        "gm_5y_series": [79.5, 79.8, 80.1, 79.9, 80.4],
        "gm_trend_status": "Unbeatable Structural Stability (>80% — Near-zero marginal cost per incremental processed transaction)",
        "moat_type": "Wide Moat (4 Pillars: Global Two-Sided Network Effect 4.5B cards / 150M merchants, Zero Marginal Cost, Brand, Switching Cost)",
        "porter": "Rivalry: Low (Rational duopoly with Mastercard) | Suppliers: Nil | Customers: Low | Substitutes: Low in Cross-Border/Credit | New Entrants: Nil",
        "ceo_skin": "Ryan McInerney and executive leadership with PSU performance packages tied to EPS Compounding and ROIC",
        "capital_alloc": "Total Shareholder Return: >95% of FCF returned via annual buybacks (~USD 16B) and 15% CAGR unbroken dividend hikes",
        "tag_along": "100% Tag Along / Delaware Fiduciary Protection (SEC)",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity (Revenue diversified across 200+ countries; Natural hedge against nominal inflation)",
        "common_size_vs_peers": "Operating Margin 67.0% (vs Mastercard 58.2% and PayPal 18.5%) | Zero exposure to bank loan default risk",
    },
    "JPM": {
        "name": "JPMorgan Chase & Co.",
        "sector_vertical": "FINANCIAL_BANK",
        "sector_label": "Financials / Global Systemically Important Bank (G-SIB)",
        "default_px": 238.00,
        "mcap_b": 672.0,
        "ev_b": 672.0,
        "beta": 1.08,
        "sloan_pct": -4.2,
        "fco_b": 62.5,
        "fci_b": -18.0,
        "ebitda_b": 68.0,
        "ebit_b": 68.0,
        "net_income_b": 54.2,
        "nopat_b": 54.2,
        "total_assets_b": 4120.0,
        "nwc_b": 0.0,
        "fco_5y_history_b": [42.0, 48.5, 41.2, 54.8, 62.5],
        "roic_goodwill_pct": 18.2,  # For banks, ROE / ROTCE serves as the equivalent metric to ROIC
        "goodwill_b": 52.5,
        "dupont_margin_pct": 31.2,
        "dupont_turnover_x": 0.042,
        "dupont_leverage_x": 12.10,
        "current_ratio": 1.18,  # LCR (Liquidity Coverage Ratio = 118%)
        "cash_after_annual_exp_positive": True,
        "cash_b": 520.0,
        "interest_coverage_x": 8.5,
        "debt_to_ebitda": 0.0,
        "debt_to_assets_pct": 10.2,
        "debt_to_equity_pct": 124.0,
        "sss_retail": "N/A (Global Bank — Core Deposits +5.2% and Wealth Management AUM +16% YoY)",
        "cagrs": {
            "Revenue": {"3y": 12.8, "5y": 8.6, "10y": 6.2},
            "Gross Profit": {"3y": 13.0, "5y": 8.8, "10y": 6.4},
            "EBIT": {"3y": 11.4, "5y": 10.2, "10y": 8.5},
            "EBITDA": {"3y": 11.4, "5y": 10.2, "10y": 8.5},
            "NOPAT": {"3y": 10.8, "5y": 9.8, "10y": 9.1},
            "Net Income": {"3y": 10.5, "5y": 9.6, "10y": 9.4},
            "CFO": {"3y": 11.2, "5y": 9.1, "10y": 8.8},
            "FCF": {"3y": 10.9, "5y": 9.4, "10y": 9.0},
            "EPS": {"3y": 12.8, "5y": 11.9, "10y": 11.6},
            "Dividends": {"3y": 7.8, "5y": 7.2, "10y": 11.2},
            "Book Value": {"3y": 8.9, "5y": 7.8, "10y": 6.9},
            "ROIC": {"3y": 4.2, "5y": 3.8, "10y": 5.4},
        },
        "fcf_b": 54.2,
        "maint_capex_b": 4.5,
        "da_b": 7.8,
        "delta_nwc_b": 0.0,
        "pe_curr": 12.8,
        "pe_ntm": 13.2,
        "pe_sector": 11.8,
        "pe_5y_avg": 12.1,
        "ev_ebitda_curr": 9.9,
        "ev_ebitda_sector": 9.5,
        "ev_ebit_ntm": 10.2,
        "ev_fcf_ntm": 12.4,
        "pb_curr": 2.02,
        "ptbv_curr": 2.48,
        "eps_growth_ntm_pct": 8.5,
        "consensus_g_fund_pct": 9.5,
        "retention_rate": 0.72,
        "div_yield_pct": 2.15,
        "buyback_yield_pct": 2.20,
        "sotp_segments": [
            {"segment": "Consumer & Community Banking (Chase Retail & Cards)", "rev_share_pct": 42.0, "peer_benchmark": "Top US Consumer Bank (2.3x P/TBV)", "segment_val_per_share": 102.0},
            {"segment": "Commercial & Investment Bank (CIB Global Markets)", "rev_share_pct": 37.0, "peer_benchmark": "Tier-1 Investment Bank (1.9x P/TBV)", "segment_val_per_share": 84.0},
            {"segment": "Asset & Wealth Management (USD 3.9T AUM)", "rev_share_pct": 21.0, "peer_benchmark": "Global Wealth Manager (3.2x P/TBV / 18x P/E)", "segment_val_per_share": 64.0},
        ],
        "roic_op_margin_pct": 31.2,
        "roic_cap_turnover_x": 0.58,
        "roic_pillar": "Ultra-Low Cost of Funding (Core Sticky Deposits) + Technology Scale (USD 17B/year in Tech) + ROTCE 21%",
        "rd_to_sales_pct": 9.8,
        "ltv_cac": 12.0,
        "gm_5y_series": [54.0, 55.2, 56.8, 58.5, 59.2],
        "gm_trend_status": "Expansion (+5.2 pp in 5y — Net Interest Margin expansion and opportunistic First Republic acquisition)",
        "moat_type": "Wide Moat (3 Pillars: Funding Cost Advantage, Systemic Fortress Balance Sheet Scale, Corporate Switching Costs)",
        "porter": "Rivalry: Moderate | Suppliers: Low (Largest US deposit franchise) | Customers: Medium | Substitutes: Moderate | New Entrants: Very Low (Basel Regulatory Barrier)",
        "ceo_skin": "Jamie Dimon holds > USD 2.0B in JPMorgan equity; legendary track record of counter-cyclical risk management",
        "capital_alloc": "Counter-Cyclical Fortress: CET1 at 15.3% (excess capital > USD 35B), crisis acquisitions (Bear Stearns, WaMu, First Republic)",
        "tag_along": "100% Tag Along / Delaware Fiduciary Protection (SEC)",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity (#1 Global G-SIB)",
        "common_size_vs_peers": "ROTCE 21.0% (vs BofA 13.5%, Citi 7.8%, Wells Fargo 14.2%) | Efficiency Ratio 52% (Best among Megabanks)",
    },
    "WMT": {
        "name": "Walmart Inc.",
        "sector_vertical": "RETAIL",
        "sector_label": "Defensive Retail / Omnichannel Scale & Grocery Monopoly",
        "default_px": 85.50,
        "mcap_b": 688.0,
        "ev_b": 735.0,
        "beta": 0.52,
        "sloan_pct": -6.8,
        "fco_b": 36.4,
        "fci_b": -21.2,
        "ebitda_b": 41.2,
        "ebit_b": 28.8,
        "net_income_b": 19.4,
        "nopat_b": 21.6,
        "total_assets_b": 256.0,
        "nwc_b": -12.8,
        "fco_5y_history_b": [36.1, 24.2, 28.8, 35.7, 36.4],
        "roic_goodwill_pct": 16.4,
        "goodwill_b": 28.2,
        "dupont_margin_pct": 2.9,
        "dupont_turnover_x": 2.62,
        "dupont_leverage_x": 2.95,
        "current_ratio": 0.84,
        "cash_after_annual_exp_positive": True,
        "cash_b": 9.8,
        "interest_coverage_x": 11.2,
        "debt_to_ebitda": 1.38,
        "debt_to_assets_pct": 22.2,
        "debt_to_equity_pct": 65.4,
        "sss_retail": "+4.8% US Same Store Sales (Positive SSS for 40 consecutive quarters + E-Commerce +24%)",
        "cagrs": {
            "Revenue": {"3y": 5.8, "5y": 5.1, "10y": 3.4},
            "Gross Profit": {"3y": 5.6, "5y": 4.9, "10y": 3.3},
            "EBIT": {"3y": 6.4, "5y": 5.8, "10y": 2.1},
            "EBITDA": {"3y": 6.8, "5y": 6.2, "10y": 3.2},
            "NOPAT": {"3y": 6.5, "5y": 6.0, "10y": 2.8},
            "Net Income": {"3y": 11.2, "5y": 5.4, "10y": 2.5},
            "CFO": {"3y": 14.5, "5y": 7.2, "10y": 3.9},
            "FCF": {"3y": 11.8, "5y": 6.5, "10y": 3.4},
            "EPS": {"3y": 12.6, "5y": 6.8, "10y": 4.5},
            "Dividends": {"3y": 3.8, "5y": 2.9, "10y": 2.6},
            "Book Value": {"3y": 2.4, "5y": 2.1, "10y": 1.5},
            "ROIC": {"3y": 5.2, "5y": 4.1, "10y": 1.8},
        },
        "fcf_b": 15.8,
        "maint_capex_b": 11.5,
        "da_b": 12.4,
        "delta_nwc_b": 1.5,
        "pe_curr": 34.8,
        "pe_ntm": 31.2,
        "pe_sector": 24.5,
        "pe_5y_avg": 25.2,
        "ev_ebitda_curr": 17.8,
        "ev_ebitda_sector": 14.2,
        "ev_ebit_ntm": 23.5,
        "ev_fcf_ntm": 38.0,
        "pb_curr": 7.9,
        "ptbv_curr": 11.8,
        "eps_growth_ntm_pct": 11.2,
        "consensus_g_fund_pct": 10.5,
        "retention_rate": 0.65,
        "div_yield_pct": 0.98,
        "buyback_yield_pct": 0.75,
        "sotp_segments": [
            {"segment": "Walmart US & Sam's Club Omnichannel Retail", "rev_share_pct": 80.0, "peer_benchmark": "Defensive Grocery Leader (14.5x EV/EBITDA)", "segment_val_per_share": 64.0},
            {"segment": "Walmart International (Walmex, India Flipkart, Canada)", "rev_share_pct": 17.0, "peer_benchmark": "EM Retail & E-Commerce (13x EV/EBITDA)", "segment_val_per_share": 12.5},
            {"segment": "Walmart Connect (Retail Media Ads) & Membership", "rev_share_pct": 3.0, "peer_benchmark": "High-Margin Digital Ads (25x EV/EBIT)", "segment_val_per_share": 9.5},
        ],
        "roic_op_margin_pct": 4.3,
        "roic_cap_turnover_x": 3.81,
        "roic_pillar": "High Capital Turnover (3.81x) + Negative Cash Conversion Cycle Financed by Suppliers",
        "rd_to_sales_pct": 0.0,
        "ltv_cac": 11.0,
        "gm_5y_series": [24.8, 25.1, 24.1, 24.4, 24.7],
        "gm_trend_status": "Stable (~24.7% — Passes scale economies to consumers via Everyday Low Prices while growing high-margin Ads)",
        "moat_type": "Wide Moat (3 Pillars: Scale Cost Advantage, Monopsonistic Supplier Purchasing Power, Omnichannel Logistics Hubs)",
        "porter": "Rivalry: High | Suppliers: Very Low (Walmart dictates pricing) | Customers: Low (Counter-cyclical staples) | Substitutes: Low | New Entrants: Very Low",
        "ceo_skin": "Walton Family holds ~45% of capital (> USD 300B); CEO Doug McMillon with 35+ years of operational tenure",
        "capital_alloc": "Dividend King (51 consecutive years of dividend increases) + Robotic distribution center automation",
        "tag_along": "100% Tag Along / Delaware Fiduciary Protection (SEC)",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity (Ultra-defensive low-beta 0.52 anchor asset)",
        "common_size_vs_peers": "Asset Turnover 2.62x (vs Target 1.92x) | SSS +4.8% (vs Target +0.3%) | Gaining share across upper-income households",
    },
    "DBSDY": {
        "name": "DBS Group Holdings Ltd.",
        "sector_vertical": "FINANCIAL_BANK",
        "sector_label": "Financials / Singapore Sovereign Banking & Asian Wealth Hub",
        "default_px": 118.00,
        "mcap_b": 84.5,
        "ev_b": 84.5,
        "beta": 0.68,
        "sloan_pct": -5.1,
        "fco_b": 9.8,
        "fci_b": -1.1,
        "ebitda_b": 10.6,
        "ebit_b": 10.6,
        "net_income_b": 8.4,
        "nopat_b": 8.4,
        "total_assets_b": 585.0,
        "nwc_b": 0.0,
        "fco_5y_history_b": [5.4, 6.2, 7.5, 8.9, 9.8],
        "roic_goodwill_pct": 18.4,  # ROE of 18.4% (Historic high across Asia-Pacific)
        "goodwill_b": 4.1,
        "dupont_margin_pct": 48.2,
        "dupont_turnover_x": 0.030,
        "dupont_leverage_x": 12.70,
        "current_ratio": 1.42,  # LCR 142% MAS Singapore
        "cash_after_annual_exp_positive": True,
        "cash_b": 82.0,
        "interest_coverage_x": 9.4,
        "debt_to_ebitda": 0.0,
        "debt_to_assets_pct": 8.5,
        "debt_to_equity_pct": 108.0,
        "sss_retail": "N/A (Asian Bank — Wealth Management Fees +32% YoY, AUM SGD 390B)",
        "cagrs": {
            "Revenue": {"3y": 14.5, "5y": 9.8, "10y": 8.4},
            "Gross Profit": {"3y": 14.5, "5y": 9.8, "10y": 8.4},
            "EBIT": {"3y": 18.2, "5y": 12.6, "10y": 10.2},
            "EBITDA": {"3y": 18.2, "5y": 12.6, "10y": 10.2},
            "NOPAT": {"3y": 17.8, "5y": 12.4, "10y": 10.5},
            "Net Income": {"3y": 17.8, "5y": 12.4, "10y": 10.5},
            "CFO": {"3y": 16.5, "5y": 11.8, "10y": 9.8},
            "FCF": {"3y": 16.2, "5y": 11.5, "10y": 9.6},
            "EPS": {"3y": 17.5, "5y": 12.2, "10y": 10.1},
            "Dividends": {"3y": 21.0, "5y": 13.5, "10y": 12.8},
            "Book Value": {"3y": 6.4, "5y": 5.8, "10y": 5.9},
            "ROIC": {"3y": 11.2, "5y": 7.5, "10y": 5.8},
        },
        "fcf_b": 8.4,
        "maint_capex_b": 0.6,
        "da_b": 0.8,
        "delta_nwc_b": 0.0,
        "pe_curr": 10.2,
        "pe_ntm": 10.0,
        "pe_sector": 10.5,
        "pe_5y_avg": 10.8,
        "ev_ebitda_curr": 8.0,
        "ev_ebitda_sector": 8.5,
        "ev_ebit_ntm": 8.2,
        "ev_fcf_ntm": 10.0,
        "pb_curr": 1.72,
        "ptbv_curr": 1.88,
        "eps_growth_ntm_pct": 6.5,
        "consensus_g_fund_pct": 7.5,
        "retention_rate": 0.45,
        "div_yield_pct": 5.85,
        "buyback_yield_pct": 1.25,
        "sotp_segments": [
            {"segment": "Institutional Banking & Global Treasury (Singapore/Asia)", "rev_share_pct": 46.0, "peer_benchmark": "AAA Sovereign Asian Bank (1.75x P/TBV)", "segment_val_per_share": 54.0},
            {"segment": "Consumer Banking & Asian Private Wealth Hub", "rev_share_pct": 45.0, "peer_benchmark": "High-ROE Wealth Franchise (2.25x P/TBV)", "segment_val_per_share": 61.0},
            {"segment": "Digital Assets & Excess Capital Return Program", "rev_share_pct": 9.0, "peer_benchmark": "SGD 3B Buyback & Capital Return", "segment_val_per_share": 11.0},
        ],
        "roic_op_margin_pct": 58.5,
        "roic_cap_turnover_x": 0.31,
        "roic_pillar": "Cost-to-Income Ratio of 39% (Full Digitalization) + Strong Currency Deposits (SGD) + ROE 18.4%",
        "rd_to_sales_pct": 6.5,
        "ltv_cac": 14.0,
        "gm_5y_series": [56.0, 57.5, 59.2, 60.8, 61.4],
        "gm_trend_status": "Expansion (+5.4 pp in 5y — Massive inflow of global family offices and wealth into Singapore)",
        "moat_type": "Wide Moat (3 Pillars: CASA Deposit Monopoly in Singapore, Wealth Management Scale, Digital Cost Advantage)",
        "porter": "Rivalry: Low (Rational tripartite oligopoly in Singapore: DBS, OCBC, UOB) | Suppliers: Nil | Customers: Low | Substitutes: Low | New Entrants: Nil (MAS)",
        "ceo_skin": "Temasek Holdings (Singapore AAA Sovereign Wealth Fund) anchor shareholder with 29% stake; Management fully aligned",
        "capital_alloc": "Exemplary: ~5.85% annual dividend yield paid quarterly + SGD 3 billion share buyback program to return excess capital",
        "tag_along": "100% Minority Shareholder Protection under SGX / Monetary Authority of Singapore (MAS) regulation",
        "country_liquidity_risk": "Singapore — AAA Sovereign Rating (Asia's only triple-A sovereign across all rating agencies; Ultra-strong Singapore Dollar)",
        "common_size_vs_peers": "ROE 18.4% (vs OCBC 14.2%, UOB 13.8%, HSBC 14.5%) | Cost-to-Income 39.0% (Best banking efficiency in Asia)",
    },
    "ASML": {
        "name": "ASML Holding N.V.",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "Semiconductor Equipment Monopoly (EUV Lithography)",
        "default_px": 745.00,
        "mcap_b": 295.0,
        "ev_b": 292.0,
        "beta": 1.18,
        "sloan_pct": -11.2,
        "fco_b": 11.2,
        "fci_b": -2.5,
        "ebitda_b": 10.6,
        "ebit_b": 9.8,
        "net_income_b": 8.4,
        "nopat_b": 8.2,
        "total_assets_b": 45.0,
        "nwc_b": 6.8,
        "fco_5y_history_b": [6.5, 8.9, 8.2, 9.4, 11.2],
        "roic_goodwill_pct": 44.5,
        "goodwill_b": 5.1,
        "dupont_margin_pct": 28.5,
        "dupont_turnover_x": 0.68,
        "dupont_leverage_x": 2.90,
        "current_ratio": 1.58,
        "cash_after_annual_exp_positive": True,
        "cash_b": 8.2,
        "interest_coverage_x": 34.0,
        "debt_to_ebitda": 0.50,
        "debt_to_assets_pct": 11.8,
        "debt_to_equity_pct": 34.2,
        "sss_retail": "N/A (Contracted backlog EUR 36B in EUV/High-NA systems)",
        "cagrs": {
            "Revenue": {"3y": 14.2, "5y": 18.5, "10y": 16.8},
            "Gross Profit": {"3y": 15.1, "5y": 20.2, "10y": 18.1},
            "EBIT": {"3y": 16.5, "5y": 23.4, "10y": 20.5},
            "EBITDA": {"3y": 16.0, "5y": 22.8, "10y": 19.9},
            "NOPAT": {"3y": 16.2, "5y": 23.0, "10y": 20.1},
            "Net Income": {"3y": 15.8, "5y": 23.6, "10y": 20.8},
            "CFO": {"3y": 14.5, "5y": 21.0, "10y": 19.2},
            "FCF": {"3y": 14.9, "5y": 22.1, "10y": 19.8},
            "EPS": {"3y": 17.2, "5y": 25.1, "10y": 22.3},
            "Dividends": {"3y": 12.0, "5y": 18.5, "10y": 21.0},
            "Book Value": {"3y": 8.5, "5y": 6.2, "10y": 7.4},
            "ROIC": {"3y": 9.8, "5y": 14.2, "10y": 12.5},
        },
        "fcf_b": 8.8,
        "maint_capex_b": 1.2,
        "da_b": 0.95,
        "delta_nwc_b": 0.8,
        "pe_curr": 35.1,
        "pe_ntm": 27.2,
        "pe_sector": 32.0,
        "pe_5y_avg": 38.0,
        "ev_ebitda_curr": 27.5,
        "ev_ebitda_sector": 25.0,
        "ev_ebit_ntm": 24.5,
        "ev_fcf_ntm": 27.8,
        "pb_curr": 18.2,
        "ptbv_curr": 23.8,
        "eps_growth_ntm_pct": 21.5,
        "consensus_g_fund_pct": 19.5,
        "retention_rate": 0.72,
        "div_yield_pct": 0.95,
        "buyback_yield_pct": 1.35,
        "sotp_segments": [
            {"segment": "EUV & High-NA EUV Systems (100% Monopoly)", "rev_share_pct": 54.0, "peer_benchmark": "Unique Global Monopoly (32x EV/EBIT)", "segment_val_per_share": 475.0},
            {"segment": "DUV Immersion Systems (ArFi)", "rev_share_pct": 24.0, "peer_benchmark": "Semi CapEx Leaders (22x EV/EBIT)", "segment_val_per_share": 190.0},
            {"segment": "Installed Base Management & Services", "rev_share_pct": 22.0, "peer_benchmark": "Industrial Mission-Critical SaaS (28x EV/EBIT)", "segment_val_per_share": 170.0},
        ],
        "roic_op_margin_pct": 33.2,
        "roic_cap_turnover_x": 1.34,
        "roic_pillar": "Absolute Technological Monopoly in EUV Lithography (100% Global Market Share)",
        "rd_to_sales_pct": 14.5,
        "ltv_cac": 25.0,
        "gm_5y_series": [48.6, 52.7, 50.5, 51.3, 51.8],
        "gm_trend_status": "Expansion (+3.2 pp in 5y — High-NA EUV Transition)",
        "moat_type": "Wide Moat (30 Years R&D Lead, Exclusive Zeiss Optics, Infinite Switching Cost)",
        "porter": "Rivalry: Nil | Suppliers: Symbiotic Zeiss | Customers: Concentrated (TSMC, Samsung, Intel) | Substitutes: Non-Existent | New Entrants: Impossible",
        "ceo_skin": "Christophe Fouquet (CEO) compensated on ROIC and Gross Margin expansion",
        "capital_alloc": "Excellent: EUR 4B/year in R&D + unbroken growing dividends and disciplined share repurchases",
        "tag_along": "100% Protection Euronext Amsterdam / ADR SEC Form 20-F",
        "country_liquidity_risk": "Netherlands / EU (AAA) — Monitoring Western export controls on DUV tools to China",
        "common_size_vs_peers": "Gross Margin 51.8% (vs Applied Materials 47.5%) | ROIC 44.5% global sector leader",
    },
    "TSM": {
        "name": "Taiwan Semiconductor (TSMC)",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "Semiconductor Foundry Monopoly (3nm/2nm & CoWoS Packaging)",
        "default_px": 192.00,
        "mcap_b": 995.0,
        "ev_b": 980.0,
        "beta": 1.25,
        "sloan_pct": -10.6,
        "fco_b": 42.5,
        "fci_b": -28.0,
        "ebitda_b": 51.2,
        "ebit_b": 38.6,
        "net_income_b": 33.5,
        "nopat_b": 32.0,
        "total_assets_b": 195.0,
        "nwc_b": 18.2,
        "fco_5y_history_b": [26.0, 31.5, 34.2, 38.0, 42.5],
        "roic_goodwill_pct": 31.8,
        "goodwill_b": 1.2,
        "dupont_margin_pct": 39.5,
        "dupont_turnover_x": 0.48,
        "dupont_leverage_x": 1.68,
        "current_ratio": 2.35,
        "cash_after_annual_exp_positive": True,
        "cash_b": 48.0,
        "interest_coverage_x": 42.0,
        "debt_to_ebitda": 0.48,
        "debt_to_assets_pct": 13.5,
        "debt_to_equity_pct": 22.8,
        "sss_retail": "N/A (Leading-Edge Sub-5nm Fab Utilization >100%)",
        "cagrs": {
            "Revenue": {"3y": 18.5, "5y": 21.4, "10y": 17.5},
            "Gross Profit": {"3y": 20.2, "5y": 23.8, "10y": 19.2},
            "EBIT": {"3y": 19.8, "5y": 24.5, "10y": 19.8},
            "EBITDA": {"3y": 19.5, "5y": 24.0, "10y": 19.5},
            "NOPAT": {"3y": 19.4, "5y": 24.2, "10y": 19.6},
            "Net Income": {"3y": 18.9, "5y": 23.9, "10y": 19.4},
            "CFO": {"3y": 16.5, "5y": 22.0, "10y": 18.2},
            "FCF": {"3y": 15.2, "5y": 19.8, "10y": 16.5},
            "EPS": {"3y": 20.5, "5y": 25.2, "10y": 20.8},
            "Dividends": {"3y": 10.5, "5y": 12.8, "10y": 14.5},
            "Book Value": {"3y": 16.2, "5y": 18.4, "10y": 16.8},
            "ROIC": {"3y": 12.5, "5y": 15.8, "10y": 14.2},
        },
        "fcf_b": 14.5,
        "maint_capex_b": 8.0,
        "da_b": 12.6,
        "delta_nwc_b": 2.4,
        "pe_curr": 29.7,
        "pe_ntm": 22.4,
        "pe_sector": 28.0,
        "pe_5y_avg": 24.5,
        "ev_ebitda_curr": 19.1,
        "ev_ebitda_sector": 21.0,
        "ev_ebit_ntm": 18.2,
        "ev_fcf_ntm": 24.5,
        "pb_curr": 7.2,
        "ptbv_curr": 7.3,
        "eps_growth_ntm_pct": 25.5,
        "consensus_g_fund_pct": 21.0,
        "retention_rate": 0.70,
        "div_yield_pct": 1.25,
        "buyback_yield_pct": 0.50,
        "sotp_segments": [
            {"segment": "Advanced Nodes (3nm, 5nm & 2nm GAA N2)", "rev_share_pct": 69.0, "peer_benchmark": "Advanced Foundry Monopoly (24x EV/EBIT)", "segment_val_per_share": 158.0},
            {"segment": "Advanced Packaging (CoWoS, SoIC, InFO)", "rev_share_pct": 14.0, "peer_benchmark": "AI Hardware Bottleneck (28x EV/EBIT)", "segment_val_per_share": 42.0},
            {"segment": "Specialty & Mature Nodes (Automotive/IoT)", "rev_share_pct": 17.0, "peer_benchmark": "Legacy Foundry (14x EV/EBIT)", "segment_val_per_share": 28.0},
        ],
        "roic_op_margin_pct": 43.5,
        "roic_cap_turnover_x": 0.73,
        "roic_pillar": "Monopolistic Advanced Node AI Foundry (90%+ of all global AI chips manufactured)",
        "rd_to_sales_pct": 8.5,
        "ltv_cac": 22.0,
        "gm_5y_series": [51.3, 53.1, 54.4, 53.0, 57.8],
        "gm_trend_status": "Expansion (+6.5 pp in 5y — 3nm and N2 nodes with extreme monopolistic pricing power)",
        "moat_type": "Wide Moat (Unmatched Decades-Long Learning Curve, Open Innovation Platform OIP Ecosystem, 99%+ CoWoS Advanced Packaging Yields)",
        "porter": "Rivalry: Nil in leading-edge sub-3nm nodes | Suppliers: Symbiotic relationship with ASML | Customers: Low (Apple, Nvidia, AMD, Qualcomm competing for allocation) | Substitutes: Non-Existent | New Entrants: Impossible ($20B+ fab capex barrier)",
        "ceo_skin": "C.C. Wei (CEO/Chairman) with compensation closely aligned to global geographic expansion milestones and sustained >20% ROE",
        "capital_alloc": "Disciplined Sovereign-Scale Capex: ~$30B/year fully self-funded from operating cash flows, maintaining pristine net cash balance sheet",
        "tag_along": "100% Taiwan Stock Exchange Fiduciary Protection + New York Stock Exchange ADR SEC Form 20-F Compliance",
        "country_liquidity_risk": "Taiwan (Geopolitical Taiwan Strait risk; actively hedged via geographic diversification into Japan Fab Kumamoto, US Fab Arizona, and Germany Dresden)",
        "common_size_vs_peers": "Operating Margin 43.5% (vs Samsung Foundry 2.0%, Intel Foundry Operating Losses) | Global Advanced Node Foundry Market Share >90%",
    },
    "MELI": {
        "name": "MercadoLibre, Inc.",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "E-Commerce, Fintech & Logistics Platform Monopoly in Latin America",
        "default_px": 1980.00,
        "mcap_b": 100.2,
        "ev_b": 102.5,
        "beta": 1.38,
        "sloan_pct": -12.4,
        "fco_b": 4.8,
        "fci_b": -1.1,
        "ebitda_b": 3.6,
        "ebit_b": 2.8,
        "net_income_b": 1.8,
        "nopat_b": 2.2,
        "total_assets_b": 19.5,
        "nwc_b": 1.5,
        "fco_5y_history_b": [1.2, 2.1, 2.9, 3.8, 4.8],
        "roic_goodwill_pct": 29.4,
        "goodwill_b": 0.8,
        "dupont_margin_pct": 10.5,
        "dupont_turnover_x": 0.88,
        "dupont_leverage_x": 3.18,
        "current_ratio": 1.36,
        "cash_after_annual_exp_positive": True,
        "cash_b": 4.2,
        "interest_coverage_x": 14.8,
        "debt_to_ebitda": 1.45,
        "debt_to_assets_pct": 26.5,
        "debt_to_equity_pct": 85.0,
        "sss_retail": "+28.5% (E-Commerce Gross Merchandise Volume YoY in Constant Currency)",
        "cagrs": {
            "Revenue": {"3y": 32.5, "5y": 42.0, "10y": 36.5},
            "Gross Profit": {"3y": 35.0, "5y": 44.5, "10y": 38.2},
            "EBIT": {"3y": 48.0, "5y": 65.0, "10y": 45.0},
            "EBITDA": {"3y": 46.5, "5y": 62.0, "10y": 43.5},
            "NOPAT": {"3y": 47.0, "5y": 63.5, "10y": 44.0},
            "Net Income": {"3y": 52.0, "5y": 72.0, "10y": 48.0},
            "CFO": {"3y": 38.0, "5y": 55.0, "10y": 40.0},
            "FCF": {"3y": 42.0, "5y": 58.0, "10y": 42.0},
            "EPS": {"3y": 50.5, "5y": 70.0, "10y": 46.5},
            "Dividends": {"3y": 0.0, "5y": 0.0, "10y": 0.0},
            "Book Value": {"3y": 34.0, "5y": 45.0, "10y": 32.0},
            "ROIC": {"3y": 18.5, "5y": 24.0, "10y": 19.5},
        },
        "fcf_b": 3.7,
        "maint_capex_b": 0.45,
        "da_b": 0.80,
        "delta_nwc_b": 0.35,
        "pe_curr": 55.6,
        "pe_ntm": 38.5,
        "pe_sector": 35.0,
        "pe_5y_avg": 65.0,
        "ev_ebitda_curr": 28.5,
        "ev_ebitda_sector": 22.0,
        "ev_ebit_ntm": 26.2,
        "ev_fcf_ntm": 27.5,
        "pb_curr": 20.5,
        "ptbv_curr": 24.8,
        "eps_growth_ntm_pct": 34.0,
        "consensus_g_fund_pct": 26.5,
        "retention_rate": 0.95,
        "div_yield_pct": 0.00,
        "buyback_yield_pct": 0.80,
        "sotp_segments": [
            {"segment": "Mercado Livre Marketplace & Ads", "rev_share_pct": 58.0, "peer_benchmark": "High-Growth E-Commerce & Ads (30x EV/EBIT)", "segment_val_per_share": 1380.0},
            {"segment": "Mercado Pago Fintech (Credit, Cards & Payments)", "rev_share_pct": 42.0, "peer_benchmark": "LatAm Fintech Leader (25x EV/EBIT)", "segment_val_per_share": 860.0},
        ],
        "roic_op_margin_pct": 16.5,
        "roic_cap_turnover_x": 1.78,
        "roic_pillar": "Triple-Lock Cross-Network Effects: #1 E-Commerce Marketplace + #1 Latin American Fintech (Mercado Pago) + Proprietary Managed Logistics (Mercado Envíos)",
        "rd_to_sales_pct": 9.2,
        "ltv_cac": 16.5,
        "gm_5y_series": [46.8, 50.1, 52.4, 53.5, 54.2],
        "gm_trend_status": "Continuous Expansion (+7.4 pp in 5y — Rapidly Scaling High-Margin Advertising and Financial Credit Products)",
        "moat_type": "Wide Moat (Unassailable Regional Logistics Network in Brazil/Mexico/Argentina, Billion-Dollar Two-Sided Network Effect, Deep Fintech Sticky Moat)",
        "porter": "Rivalry: Low (Clear market share leader distancing regional competitors) | Suppliers: Low | Customers: Low (High switching costs into Mercado Pago ecosystem) | Substitutes: Low | New Entrants: Nil",
        "ceo_skin": "Marcos Galperin (Founder) holds substantial personal net worth concentrated in MELI equity, actively guiding long-term vision",
        "capital_alloc": "Exemplary Reinvestment Engine: Prudent proprietary credit book expansion with disciplined NPL controls + dense fulfillment warehouse rollout",
        "tag_along": "100% Delaware Fiduciary Protection / Nasdaq Global Select Market Oversight",
        "country_liquidity_risk": "Latin America (FX volatility in BRL/MXN/ARS effectively hedged through local market pricing power and triple-digit inflation pass-through)",
        "common_size_vs_peers": "Net Revenue Growth 35% YoY (vs Amazon 11%) | Rapidly expanding EBIT margin from negative to >15%",
    },
    "AVGO": {
        "name": "Broadcom Inc.",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "Semiconductors, Custom AI Silicon & VMware Enterprise Software",
        "default_px": 176.00,
        "mcap_b": 825.0,
        "ev_b": 885.0,
        "beta": 1.22,
        "sloan_pct": -8.4,
        "fco_b": 22.5,
        "fci_b": -2.2,
        "ebitda_b": 28.5,
        "ebit_b": 21.6,
        "net_income_b": 16.8,
        "nopat_b": 19.5,
        "total_assets_b": 168.0,
        "nwc_b": 4.5,
        "fco_5y_history_b": [13.2, 16.5, 18.1, 19.8, 22.5],
        "roic_goodwill_pct": 24.8,
        "goodwill_b": 68.0,
        "dupont_margin_pct": 32.5,
        "dupont_turnover_x": 0.31,
        "dupont_leverage_x": 2.45,
        "current_ratio": 1.22,
        "cash_after_annual_exp_positive": True,
        "cash_b": 10.5,
        "interest_coverage_x": 7.8,
        "debt_to_ebitda": 2.45,
        "debt_to_assets_pct": 41.5,
        "debt_to_equity_pct": 102.0,
        "sss_retail": "N/A (AI Datacenter Semiconductor Revenue Growing >300% YoY for Hyperscale Custom Silicon)",
        "cagrs": {
            "Revenue": {"3y": 21.5, "5y": 24.0, "10y": 28.5},
            "Gross Profit": {"3y": 23.0, "5y": 26.5, "10y": 30.0},
            "EBIT": {"3y": 25.5, "5y": 29.0, "10y": 32.0},
            "EBITDA": {"3y": 24.8, "5y": 28.5, "10y": 31.5},
            "NOPAT": {"3y": 25.0, "5y": 28.8, "10y": 31.8},
            "Net Income": {"3y": 26.2, "5y": 30.5, "10y": 33.2},
            "CFO": {"3y": 20.5, "5y": 25.0, "10y": 29.0},
            "FCF": {"3y": 21.8, "5y": 26.2, "10y": 30.5},
            "EPS": {"3y": 24.0, "5y": 28.0, "10y": 31.0},
            "Dividends": {"3y": 14.5, "5y": 18.2, "10y": 34.0},
            "Book Value": {"3y": 22.0, "5y": 25.5, "10y": 28.0},
            "ROIC": {"3y": 12.0, "5y": 15.5, "10y": 14.8},
        },
        "fcf_b": 20.3,
        "maint_capex_b": 1.8,
        "da_b": 6.9,
        "delta_nwc_b": 0.4,
        "pe_curr": 49.1,
        "pe_ntm": 28.2,
        "pe_sector": 28.0,
        "pe_5y_avg": 26.5,
        "ev_ebitda_curr": 31.0,
        "ev_ebitda_sector": 21.0,
        "ev_ebit_ntm": 24.8,
        "ev_fcf_ntm": 26.5,
        "pb_curr": 11.5,
        "ptbv_curr": 32.0,
        "eps_growth_ntm_pct": 24.0,
        "consensus_g_fund_pct": 18.5,
        "retention_rate": 0.55,
        "div_yield_pct": 1.25,
        "buyback_yield_pct": 1.85,
        "sotp_segments": [
            {"segment": "Semiconductor Solutions (Custom AI ASICs & Tomahawk)", "rev_share_pct": 58.0, "peer_benchmark": "AI Silicon & Switch Monopoly (30x EV/EBIT)", "segment_val_per_share": 118.0},
            {"segment": "Infrastructure Software (VMware Cloud Foundation)", "rev_share_pct": 42.0, "peer_benchmark": "Enterprise Mission-Critical SaaS (25x EV/EBIT)", "segment_val_per_share": 78.0},
        ],
        "roic_op_margin_pct": 60.5,
        "roic_cap_turnover_x": 0.41,
        "roic_pillar": "Monopoly in AI Datacenter Networking Silicon (Tomahawk 5 / Jericho 3-AI) + Proprietary Custom ASIC Accelerators for Cloud Hyperscalers (Google TPU, Meta MTIA)",
        "rd_to_sales_pct": 10.5,
        "ltv_cac": 20.0,
        "gm_5y_series": [73.5, 74.8, 75.2, 74.1, 76.8],
        "gm_trend_status": "Structural Margin Expansion (+3.3 pp in 5y — Rapid Transition of VMware Enterprise Software into High-Margin VCF Subscriptions)",
        "moat_type": "Wide Moat (Insurmountable Enterprise Switching Costs in VMware Infrastructure Software & Mission-Critical Datacenter Switches)",
        "porter": "Rivalry: Low | Suppliers: TSMC priority allocation | Customers: Cloud Hyperscalers (Google, Meta, Apple, Microsoft) | Substitutes: Nil | New Entrants: Nil",
        "ceo_skin": "Hock Tan (CEO) universally recognized as the semiconductor and enterprise software industry's premier M&A capital allocator",
        "capital_alloc": "Legendary Capital Track Record: Rapid post-VMware debt paydown + 13 consecutive years of double-digit dividend growth + High FCF conversion (>45%)",
        "tag_along": "100% Delaware Protection / Nasdaq Global Select Oversight",
        "country_liquidity_risk": "United States — Level 1 Sovereign Liquidity (Technology leader generating >$20B in annual Free Cash Flow)",
        "common_size_vs_peers": "EBITDA Margin 60.5% (Substantially superior to traditional semiconductor and enterprise software medians)",
    },
    "MA": {
        "name": "Mastercard Incorporated",
        "sector_vertical": "FINANCIAL_TOLLBOOTH",
        "sector_label": "Global Payment Rails Duopoly & Cyber Intelligence Services",
        "default_px": 512.00,
        "mcap_b": 472.0,
        "ev_b": 478.0,
        "beta": 1.02,
        "sloan_pct": -11.8,
        "fco_b": 13.8,
        "fci_b": -0.9,
        "ebitda_b": 15.6,
        "ebit_b": 14.8,
        "net_income_b": 12.2,
        "nopat_b": 12.0,
        "total_assets_b": 44.0,
        "nwc_b": 2.1,
        "fco_5y_history_b": [8.5, 10.2, 11.1, 12.4, 13.8],
        "roic_goodwill_pct": 58.2,
        "goodwill_b": 6.8,
        "dupont_margin_pct": 46.5,
        "dupont_turnover_x": 0.65,
        "dupont_leverage_x": 6.80,
        "current_ratio": 1.18,
        "cash_after_annual_exp_positive": True,
        "cash_b": 9.2,
        "interest_coverage_x": 36.5,
        "debt_to_ebitda": 0.98,
        "debt_to_assets_pct": 34.5,
        "debt_to_equity_pct": 235.0,
        "sss_retail": "+11.0% (Gross Dollar Volume Growth YoY in Constant Currency)",
        "cagrs": {
            "Revenue": {"3y": 14.5, "5y": 16.0, "10y": 13.8},
            "Gross Profit": {"3y": 14.5, "5y": 16.0, "10y": 13.8},
            "EBIT": {"3y": 15.2, "5y": 16.8, "10y": 14.2},
            "EBITDA": {"3y": 15.0, "5y": 16.5, "10y": 14.0},
            "NOPAT": {"3y": 15.1, "5y": 16.6, "10y": 14.1},
            "Net Income": {"3y": 15.8, "5y": 17.2, "10y": 14.5},
            "CFO": {"3y": 14.8, "5y": 16.2, "10y": 14.0},
            "FCF": {"3y": 15.0, "5y": 16.5, "10y": 14.2},
            "EPS": {"3y": 17.5, "5y": 19.0, "10y": 16.8},
            "Dividends": {"3y": 16.2, "5y": 17.5, "10y": 19.5},
            "Book Value": {"3y": 12.0, "5y": 8.5, "10y": 9.2},
            "ROIC": {"3y": 14.0, "5y": 16.5, "10y": 15.0},
        },
        "fcf_b": 12.9,
        "maint_capex_b": 0.45,
        "da_b": 0.80,
        "delta_nwc_b": 0.45,
        "pe_curr": 38.6,
        "pe_ntm": 29.5,
        "pe_sector": 28.0,
        "pe_5y_avg": 34.0,
        "ev_ebitda_curr": 30.6,
        "ev_ebitda_sector": 21.0,
        "ev_ebit_ntm": 26.5,
        "ev_fcf_ntm": 28.2,
        "pb_curr": 68.0,
        "ptbv_curr": 85.0,
        "eps_growth_ntm_pct": 16.5,
        "consensus_g_fund_pct": 15.2,
        "retention_rate": 0.78,
        "div_yield_pct": 0.55,
        "buyback_yield_pct": 2.15,
        "sotp_segments": [
            {"segment": "Core Payment Network Rails (Switched Transactions)", "rev_share_pct": 65.0, "peer_benchmark": "Global Tollbooth Monopoly (32x EV/EBIT)", "segment_val_per_share": 365.0},
            {"segment": "Value-Added Services & Cyber Security Intelligence", "rev_share_pct": 35.0, "peer_benchmark": "CyberSecurity / Data Intelligence (34x EV/EBIT)", "segment_val_per_share": 195.0},
        ],
        "roic_op_margin_pct": 58.2,
        "roic_cap_turnover_x": 1.25,
        "roic_pillar": "Unshakable Global Financial Tollbooth: >3.4B active cards, 150M+ acceptance locations, Zero Credit Risk",
        "rd_to_sales_pct": 5.8,
        "ltv_cac": 28.0,
        "gm_5y_series": [78.2, 79.5, 80.1, 80.8, 81.2],
        "gm_trend_status": "Gold-Standard Margin Stability (~81% — Rational Global Duopoly with Visa with Zero Price Competition)",
        "moat_type": "Wide Moat (Bilateral Two-Sided Network Effects connecting global issuing banks, merchants, and sovereign cardholders)",
        "porter": "Rivalry: Low (Rational, disciplined duopoly with Visa) | Suppliers: Nil | Customers: Low | Substitutes: Very Low | New Entrants: Impossible",
        "ceo_skin": "Michael Miebach (CEO) and executive leadership compensated on long-term EPS CAGR and ROIC performance criteria",
        "capital_alloc": "Prudent Shareholder Payouts: Near 100% of Free Cash Flow returned to shareholders via regular share buybacks and unbroken dividend hikes",
        "tag_along": "100% Delaware Protection / NYSE Fiduciary Oversight",
        "country_liquidity_risk": "United States — Zero Sovereign Risk (Global payment clearing volume indexed to personal consumption across 200+ countries)",
        "common_size_vs_peers": "Operating Margin 58.2% (vs Visa 66.8%, PayPal 17.5%) | Peerless return on invested capital (>55%)",
    },
    "NU": {
        "name": "Nu Holdings Ltd. (Nubank)",
        "sector_vertical": "TECH_HIGH_GROWTH",
        "sector_label": "Fintech / High-Growth Digital Financial Platform",
        "default_px": 14.20,
        "mcap_b": 68.5,
        "ev_b": 68.5,
        "beta": 1.15,
        "sloan_pct": -13.1,
        "fco_b": 4.2,
        "fci_b": -0.4,
        "ebitda_b": 2.8,
        "ebit_b": 2.6,
        "net_income_b": 2.1,
        "nopat_b": 2.1,
        "total_assets_b": 42.0,
        "nwc_b": 0.0,
        "fco_5y_history_b": [0.2, 0.8, 1.8, 3.1, 4.2],
        "roic_goodwill_pct": 31.2,
        "goodwill_b": 0.3,
        "dupont_margin_pct": 26.5,
        "dupont_turnover_x": 0.19,
        "dupont_leverage_x": 6.20,
        "current_ratio": 1.48,
        "cash_after_annual_exp_positive": True,
        "cash_b": 9.5,
        "interest_coverage_x": 28.0,
        "debt_to_ebitda": 0.40,
        "debt_to_assets_pct": 10.2,
        "debt_to_equity_pct": 65.0,
        "sss_retail": "N/A (Average Revenue Per Active Customer ARPAC growing +25% YoY to $11.00/month)",
        "cagrs": {
            "Revenue": {"3y": 68.0, "5y": 85.0, "10y": 92.0},
            "Gross Profit": {"3y": 75.0, "5y": 92.0, "10y": 98.0},
            "EBIT": {"3y": 95.0, "5y": 120.0, "10y": 110.0},
            "EBITDA": {"3y": 92.0, "5y": 115.0, "10y": 105.0},
            "NOPAT": {"3y": 94.0, "5y": 118.0, "10y": 108.0},
            "Net Income": {"3y": 110.0, "5y": 135.0, "10y": 120.0},
            "CFO": {"3y": 80.0, "5y": 95.0, "10y": 90.0},
            "FCF": {"3y": 82.0, "5y": 98.0, "10y": 92.0},
            "EPS": {"3y": 105.0, "5y": 130.0, "10y": 118.0},
            "Dividends": {"3y": 0.0, "5y": 0.0, "10y": 0.0},
            "Book Value": {"3y": 42.0, "5y": 55.0, "10y": 48.0},
            "ROIC": {"3y": 25.0, "5y": 32.0, "10y": 28.0},
        },
        "fcf_b": 3.8,
        "maint_capex_b": 0.15,
        "da_b": 0.20,
        "delta_nwc_b": 0.25,
        "pe_curr": 32.5,
        "pe_ntm": 20.8,
        "pe_sector": 14.0,
        "pe_5y_avg": 38.0,
        "ev_ebitda_curr": 24.5,
        "ev_ebitda_sector": 12.0,
        "ev_ebit_ntm": 21.0,
        "ev_fcf_ntm": 18.0,
        "pb_curr": 8.5,
        "ptbv_curr": 9.1,
        "eps_growth_ntm_pct": 45.0,
        "consensus_g_fund_pct": 30.0,
        "retention_rate": 0.98,
        "div_yield_pct": 0.00,
        "buyback_yield_pct": 0.00,
        "sotp_segments": [
            {"segment": "Nubank Brazil (Mature Operation ROE > 28%)", "rev_share_pct": 82.0, "peer_benchmark": "High-ROE Digital Banking (18x P/E)", "segment_val_per_share": 12.50},
            {"segment": "Mexico & Colombia Expansion (Deposit Gathering)", "rev_share_pct": 18.0, "peer_benchmark": "Hypergrowth FinTech (25x P/E)", "segment_val_per_share": 4.50},
        ],
        "roic_op_margin_pct": 42.0,
        "roic_cap_turnover_x": 0.74,
        "roic_pillar": "Structural Disruptive Cost Advantage: Cost-to-Serve of USD 0.80/active customer/month vs Latin American Incumbent Banks at USD 12.00+",
        "rd_to_sales_pct": 8.0,
        "ltv_cac": 30.0,
        "gm_5y_series": [32.0, 38.5, 43.2, 45.8, 48.2],
        "gm_trend_status": "Accelerating Margin Expansion (+16.2 pp in 5y — Pure Operating Leverage as ARPAC expands and cost-to-serve remains flat)",
        "moat_type": "Wide Moat (Unbeatable Cost-to-Serve, >110M sticky retail clients, Cost of funding structurally below regional policy rates)",
        "porter": "Rivalry: Low against brick-and-mortar branch-heavy incumbents | Suppliers: Nil | Customers: Low churn | Substitutes: Low | New Entrants: Very Low",
        "ceo_skin": "David Vélez (Founder/CEO) controls >75% of voting rights, maintaining uncompromising long-term alignment with compounding intrinsic value",
        "capital_alloc": "Exemplary Retained Earnings: 100% of net earnings retained to self-fund balance sheet loan expansion with zero shareholder dilution",
        "tag_along": "100% NYSE Class A Governance / SEC Fiduciary Oversight",
        "country_liquidity_risk": "Latin America (Fortress capital adequacy with CET1 Ratio >17% and sticky, granular retail deposit funding)",
        "common_size_vs_peers": "Efficiency Ratio 31.4% (Best in Latin America, vs Incumbent Median 52.0%) | Consolidated ROE 28.5%",
    },
}


# Global bank peer data for mandatory scatter plot: P/TBV vs ROE for Banks
GLOBAL_BANKS_SCATTER_DATA: List[Dict[str, Any]] = [
    {"Ticker": "JPM", "Bank": "JPMorgan Chase & Co. (Portfolio — Money Center Leader)", "ROE_pct": 18.2, "PTBV": 2.48, "PEGY_Fin": 1.24, "PB": 2.02, "Group": "Portfolio"},
    {"Ticker": "NU", "Bank": "Nu Holdings / Nubank (Portfolio — High-ROTE Digital Bank)", "ROE_pct": 28.5, "PTBV": 6.80, "PEGY_Fin": 0.78, "PB": 6.45, "Group": "Portfolio"},
    {"Ticker": "BAC", "Bank": "Bank of America Corp. (Global Peer — US Money Center)", "ROE_pct": 11.4, "PTBV": 1.48, "PEGY_Fin": 1.18, "PB": 1.25, "Group": "Global Peer"},
    {"Ticker": "WFC", "Bank": "Wells Fargo & Company (Global Peer — US Commercial Bank)", "ROE_pct": 12.6, "PTBV": 1.56, "PEGY_Fin": 1.12, "PB": 1.32, "Group": "Global Peer"},
    {"Ticker": "GS", "Bank": "Goldman Sachs Group (Global Peer — Investment Banking)", "ROE_pct": 13.8, "PTBV": 1.75, "PEGY_Fin": 1.20, "PB": 1.62, "Group": "Global Peer"},
    {"Ticker": "ITUB", "Bank": "Itaú Unibanco Holding (Global Peer — LatAm ROE Leader)", "ROE_pct": 21.8, "PTBV": 1.95, "PEGY_Fin": 0.85, "PB": 1.82, "Group": "Global Peer"},
    {"Ticker": "DBSDY", "Bank": "DBS Group Holdings (Global Peer — APAC Banking Hub)", "ROE_pct": 18.0, "PTBV": 2.15, "PEGY_Fin": 0.96, "PB": 1.98, "Group": "Global Peer"},
    {"Ticker": "SECTOR-MEDIAN", "Bank": "Global Banking Peer Median (Sector Benchmark)", "ROE_pct": 15.9, "PTBV": 1.85, "PEGY_Fin": 1.15, "PB": 1.72, "Group": "Sector Benchmark"},
]


_EQUITY_V2_COUNTRY_META: Dict[str, Dict[str, Any]] = {
    "AAPL": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 11.6, "tam_b": 950.0, "overhead_b": 1.2},
    "MSFT": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 10.7, "tam_b": 1200.0, "overhead_b": 1.5},
    "GOOGL": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 22.8, "tam_b": 1400.0, "overhead_b": 2.4},
    "AMZN": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 22.0, "tam_b": 3200.0, "overhead_b": 2.0},
    "NVDA": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 4.4, "tam_b": 750.0, "overhead_b": 0.6},
    "META": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 16.5, "tam_b": 850.0, "overhead_b": 1.1},
    "V": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 0.85, "tam_b": 280.0, "overhead_b": 0.4},
    "JPM": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 3.4, "tam_b": 600.0, "overhead_b": 0.0},
    "WMT": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 0.7, "tam_b": 2400.0, "overhead_b": 0.8},
    "DBSDY": {"country_code": "SG", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 0.15, "tam_b": 120.0, "overhead_b": 0.0},
    "ASML": {"country_code": "NL", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 0.35, "tam_b": 180.0, "overhead_b": 0.3},
    "TSM": {"country_code": "TW", "em_lambda": 0.15, "local_currency": "USD", "sbc_b": 0.45, "tam_b": 550.0, "overhead_b": 0.5},
    "MELI": {"country_code": "LATAM", "em_lambda": 0.45, "local_currency": "USD", "sbc_b": 0.24, "tam_b": 320.0, "overhead_b": 0.2},
    "AVGO": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 5.8, "tam_b": 480.0, "overhead_b": 0.7},
    "MA": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 0.55, "tam_b": 260.0, "overhead_b": 0.3},
    "NU": {"country_code": "BR", "em_lambda": 0.65, "local_currency": "USD", "sbc_b": 0.32, "tam_b": 210.0, "overhead_b": 0.2},
    "COST": {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": 0.85, "tam_b": 1200.0, "overhead_b": 0.4},
}


_BUILTIN_KB_TICKERS = frozenset(EQUITY_FUNDAMENTAL_KB.keys())


def _infer_v2_country_meta(tk: str, kb: Dict[str, Any]) -> Dict[str, Any]:
    if tk in _EQUITY_V2_COUNTRY_META:
        return dict(_EQUITY_V2_COUNTRY_META[tk])
    risk_txt = str(kb.get("country_liquidity_risk") or "").lower()
    if tk.endswith(".SA") or "brazil" in risk_txt:
        return {"country_code": "BR", "em_lambda": 0.65, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if "latin" in risk_txt or "latam" in risk_txt or "mexico" in risk_txt:
        return {"country_code": "LATAM", "em_lambda": 0.45, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if "china" in risk_txt:
        return {"country_code": "CN", "em_lambda": 0.50, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if "taiwan" in risk_txt:
        return {"country_code": "TW", "em_lambda": 0.15, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if tk.endswith(".DE") or "germany" in risk_txt:
        return {"country_code": "DE", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if tk.endswith(".PA") or "france" in risk_txt:
        return {"country_code": "FR", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if tk.endswith(".L") or "united kingdom" in risk_txt:
        return {"country_code": "GB", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if tk.endswith(".T") or "japan" in risk_txt:
        return {"country_code": "JP", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if tk.endswith(".TO") or "canada" in risk_txt:
        return {"country_code": "CA", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    if any(x in risk_txt for x in ("netherlands", "europe")):
        return {"country_code": "NL", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}
    return {"country_code": "US", "em_lambda": 0.0, "local_currency": "USD", "sbc_b": None, "tam_b": None, "overhead_b": 0.0}


def ensure_equity_in_kb(ticker: str, is_etf: bool = False) -> None:
    """Ensures any portfolio or candidate equity/ETF exists in `EQUITY_FUNDAMENTAL_KB` via live synthesis (zero synthetic numeric proxies)."""
    tk = ticker.strip().upper()
    if not tk or tk in EQUITY_FUNDAMENTAL_KB:
        return
    try:
        from core.deep_dive_engine import EXTENDED_EQUITY_KB

        if tk in EXTENDED_EQUITY_KB:
            EQUITY_FUNDAMENTAL_KB[tk] = EXTENDED_EQUITY_KB[tk]
            return
    except Exception:
        pass

    px: Optional[float] = None
    name = tk
    mcap_b: Optional[float] = None
    beta: Optional[float] = None
    pe_curr: Optional[float] = None
    pb_curr: Optional[float] = None
    roe_pct: Optional[float] = None
    gm_curr: Optional[float] = None
    op_margin: Optional[float] = None
    rev_g: Optional[float] = None
    div_y: Optional[float] = None
    sector_str = "Exchange-Traded Fund" if is_etf else ""
    country_str = ""
    info: Dict[str, Any] = {}
    data_warnings: List[str] = []

    try:
        _, l_px = fetch_single_quote(tk)
        if _is_num(l_px) and float(l_px) > 0:
            px = float(l_px)
    except Exception:
        pass

    try:
        tk_obj = yf.Ticker(tk)
        info = tk_obj.info or {}
        if px is None:
            cand_px = _opt_float(info.get("currentPrice") or info.get("regularMarketPrice") or info.get("previousClose"))
            if cand_px is not None and cand_px > 0:
                px = cand_px
        name = str(info.get("longName") or info.get("shortName") or tk)
        mcap_raw = _opt_float(info.get("marketCap") or (info.get("totalAssets") if is_etf else None))
        if mcap_raw is not None and mcap_raw > 0:
            mcap_b = round(mcap_raw / 1e9, 2)
        b_raw = _opt_float(info.get("beta3Year") if is_etf else info.get("beta"))
        if b_raw is not None:
            beta = round(b_raw, 2)
        pe_raw = _opt_float(info.get("trailingPE") or info.get("forwardPE"))
        if pe_raw is not None and pe_raw > 0:
            pe_curr = round(pe_raw, 1)
        pb_raw = _opt_float(info.get("priceToBook"))
        if pb_raw is not None and pb_raw > 0:
            pb_curr = round(pb_raw, 2)
        roe_raw = _opt_float(info.get("returnOnEquity"))
        if roe_raw is not None:
            roe_pct = round(roe_raw * 100.0, 1)
        gm_raw = _opt_float(info.get("grossMargins"))
        if gm_raw is not None:
            gm_curr = round(gm_raw * 100.0, 1)
        om_raw = _opt_float(info.get("operatingMargins"))
        if om_raw is not None:
            op_margin = round(om_raw * 100.0, 1)
        rg_raw = _opt_float(info.get("revenueGrowth"))
        if rg_raw is not None:
            rev_g = round(rg_raw * 100.0, 1)
        dy_raw = _opt_float(info.get("dividendYield"))
        if dy_raw is not None and dy_raw >= 0.0:
            div_y = round(dy_raw * 100.0 if dy_raw < 0.25 else dy_raw, 2)
        sector_str = str(info.get("sector") or ("Exchange-Traded Fund" if is_etf else ""))
        country_str = str(info.get("country") or "")
    except Exception as exc:
        data_warnings.append(f"Yahoo Finance metadata unavailable: {exc}")

    if px is None:
        data_warnings.append("Live spot price unavailable")

    if is_etf:
        sec_vert = "TECH_CASH_COW" if tk in ("QQQ", "QQQM", "SMH", "QLD") else "RETAIL"
        sec_label = f"Institutional ETF ({name})"
        data_warnings.append("ETF instrument: corporate GAAP/DCF fields are not applicable")
    elif "Insurance" in sector_str or "Insurance" in str(info.get("industry") or ""):
        sec_vert = "INSURANCE"
        sec_label = "Insurance & Reinsurance (P/BV & Combined Ratio)"
    elif "Financial" in sector_str or "Bank" in sector_str:
        sec_vert = "FINANCIAL_BANK"
        sec_label = "Financials / Banking & Capital Markets"
    elif "Biotech" in str(info.get("industry") or "") or ("Healthcare" in sector_str and "Drug" in str(info.get("industry") or "")):
        sec_vert = "BIOTECH_PHARMA"
        sec_label = f"Biotech & Pharma ({info.get('industry') or sector_str})"
    elif "Utilities" in sector_str:
        sec_vert = "UTILITIES_INFRA"
        sec_label = f"Regulated Utilities & Infrastructure ({sector_str})"
    elif "Energy" in sector_str or "Basic Materials" in sector_str or "Industrial" in sector_str:
        sec_vert = "CYCLICAL"
        sec_label = f"Cyclicals & Industrials ({sector_str})"
    elif "Consumer Defensive" in sector_str or "Retail" in sector_str:
        sec_vert = "RETAIL"
        sec_label = f"Consumer & Retail ({sector_str})"
    elif (rev_g is not None and rev_g >= 16.0) or (pe_curr is not None and pe_curr >= 35.0):
        sec_vert = "TECH_HIGH_GROWTH"
        sec_label = f"High-Growth Technology ({sector_str or 'Global'})"
    elif sector_str:
        sec_vert = "TECH_CASH_COW"
        sec_label = f"Quality Compounder / Cash Cow ({sector_str})"
    else:
        sec_vert = "OTHER"
        sec_label = "Global Equity (Sector Unclassified)"

    live_ovr: Dict[str, Any] = {}
    if not is_etf:
        try:
            from core.live_quant_fetcher import fetch_live_equity_fundamentals

            live_ovr = (fetch_live_equity_fundamentals([tk], {tk: sec_vert}) or {}).get(tk) or {}
        except Exception as exc:
            live_ovr = {}
            data_warnings.append(f"Live GAAP/XBRL fetcher error: {exc}")
        if not live_ovr:
            data_warnings.append("Live GAAP/XBRL statements unavailable")

    ebit_b = _opt_float(live_ovr.get("ebit_b"))
    ebitda_b = _opt_float(live_ovr.get("ebitda_b"))
    fco_b = _opt_float(live_ovr.get("fco_b"))
    fcf_b = _opt_float(live_ovr.get("fcf_b"))
    net_inc_b = _opt_float(live_ovr.get("net_income_b"))
    mcap_b = _opt_float(live_ovr.get("mcap_b")) if live_ovr.get("mcap_b") is not None else mcap_b
    ev_b_val = _opt_float(live_ovr.get("ev_b")) if not is_etf else None
    total_assets_b = _opt_float(live_ovr.get("total_assets_b"))
    nwc_b_val = _opt_float(live_ovr.get("ncwc_b")) if live_ovr.get("ncwc_b") is not None else _opt_float(live_ovr.get("nwc_b"))
    cash_b_val = _opt_float(live_ovr.get("cash_b"))
    sloan_val = _opt_float(live_ovr.get("sloan_pct"))
    fci_val = _opt_float(live_ovr.get("fci_b"))
    curr_ratio_val = _opt_float(live_ovr.get("current_ratio"))
    int_cov_val = _opt_float(live_ovr.get("interest_coverage_x"))
    d_ebitda_val = _opt_float(live_ovr.get("debt_to_ebitda"))
    d_assets_val = _opt_float(live_ovr.get("debt_to_assets_pct"))
    d_equity_val = _opt_float(live_ovr.get("debt_to_equity_pct"))
    pe_curr = _opt_float(live_ovr.get("pe_curr")) if live_ovr.get("pe_curr") is not None else pe_curr
    pe_ntm_val = _opt_float(live_ovr.get("pe_ntm"))
    pb_curr = _opt_float(live_ovr.get("pb_curr")) if live_ovr.get("pb_curr") is not None else pb_curr
    op_margin = _opt_float(live_ovr.get("roic_op_margin_pct")) if live_ovr.get("roic_op_margin_pct") is not None else op_margin
    beta = _opt_float(live_ovr.get("beta")) if live_ovr.get("beta") is not None else beta
    if live_ovr.get("div_yield_pct") is not None:
        div_y = _opt_float(live_ovr.get("div_yield_pct"))
    fco_hist = (
        [float(v) for v in live_ovr["fco_5y_history_b"][-5:] if _is_num(v)]
        if isinstance(live_ovr.get("fco_5y_history_b"), list)
        else ([fco_b] if fco_b is not None else [])
    )
    roic_g = _opt_float(live_ovr.get("roic_est_pct"))
    if sec_vert == "FINANCIAL_BANK" and roic_g is None:
        roic_g = _opt_float(live_ovr.get("roe_pct")) if _opt_float(live_ovr.get("roe_pct")) is not None else roe_pct
    v2_meta_init = _infer_v2_country_meta(tk, {"country_liquidity_risk": country_str})
    marg_tr_init = _JURISDICTION_MARGINAL_TAX_RATE.get(str(v2_meta_init.get("country_code") or "US"), 0.21)
    eff_tr_pct = _opt_float(live_ovr.get("effective_tax_rate_pct"))
    nopat_b = round(ebit_b * (1.0 - (eff_tr_pct / 100.0)), 2) if (ebit_b is not None and eff_tr_pct is not None) else (
        round(ebit_b * (1.0 - marg_tr_init), 2) if ebit_b is not None else None
    )
    goodwill_b = _opt_float(live_ovr.get("goodwill_b"))
    da_b = _opt_float(live_ovr.get("da_b"))
    maint_capex_b = _opt_float(live_ovr.get("maint_capex_b")) if live_ovr.get("maint_capex_b") is not None else _opt_float(live_ovr.get("capex_b"))
    revenue_b = _opt_float(live_ovr.get("revenue_b"))
    rev_g_live = _opt_float(live_ovr.get("rev_growth_pct"))
    earn_g_live = _opt_float(live_ovr.get("earnings_growth_pct"))

    cagrs_dict: Dict[str, Dict[str, Optional[float]]] = {
        k: {"3y": None, "5y": None, "10y": None} for k in _ALL_12_KPI_KEYS
    }
    for mat_key in ("cagr_matrix_overrides", "cagr_3y_overrides"):
        ovr_mat = live_ovr.get(mat_key)
        if isinstance(ovr_mat, dict):
            for kpi_name, h_dict in ovr_mat.items():
                if kpi_name in cagrs_dict and isinstance(h_dict, dict):
                    for h_key in ("3y", "5y", "10y"):
                        hv = _opt_float(h_dict.get(h_key))
                        if hv is not None:
                            cagrs_dict[kpi_name][h_key] = hv

    gm_series_raw = (live_ovr.get("exact_5y_history") or {}).get("gross_margin_pct") if isinstance(live_ovr.get("exact_5y_history"), dict) else None
    gm_5y_series = [round(float(v), 1) for v in gm_series_raw if _is_num(v)] if isinstance(gm_series_raw, list) else ([gm_curr] if gm_curr is not None else [])
    if len(gm_5y_series) >= 2:
        gm_delta = round(gm_5y_series[-1] - gm_5y_series[0], 1)
        gm_trend_status = f"Realized {len(gm_5y_series)}-Year Gross Margin Delta ({gm_delta:+.1f} pp — Current {gm_5y_series[-1]:.1f}%)"
    elif gm_curr is not None:
        gm_trend_status = f"Single-Period Gross Margin Observation ({gm_curr:.1f}%; multi-year history unavailable)"
    else:
        gm_trend_status = "N/A (Gross Margin history unavailable)"

    yf_cons = live_ovr.get("yf_consensus") if isinstance(live_ovr.get("yf_consensus"), dict) else {}
    g_cons = _opt_float(yf_cons.get("eps_growth_next_yr_pct")) or _opt_float(yf_cons.get("rev_growth_next_yr_pct")) or earn_g_live or rev_g_live or rev_g

    sec_meds = SECTOR_MEDIAN_MULTIPLES.get(sec_vert, SECTOR_MEDIAN_MULTIPLES["OTHER"])
    ev_ebit_ntm = round(ev_b_val / (ebit_b * (1.0 + (g_cons or 0.0) / 100.0)), 1) if (ev_b_val is not None and ebit_b is not None and ebit_b > 0 and not is_etf) else None
    ev_fcf_ntm = round(ev_b_val / (fcf_b * (1.0 + (g_cons or 0.0) / 100.0)), 1) if (ev_b_val is not None and fcf_b is not None and fcf_b > 0 and not is_etf) else None
    ev_ebitda_curr = _opt_float(live_ovr.get("ev_ebitda_curr"))
    if ev_ebitda_curr is None and not is_etf and sec_vert != "FINANCIAL_BANK" and ev_b_val is not None and ebitda_b is not None and ebitda_b > 0:
        ev_ebitda_curr = round(ev_b_val / ebitda_b, 1)

    roic_cap_turnover_x = (
        round(revenue_b / _opt_float(live_ovr.get("invested_capital_b")), 2)
        if (revenue_b is not None and _opt_float(live_ovr.get("invested_capital_b")) and float(live_ovr["invested_capital_b"]) > 0)
        else None
    )

    EQUITY_FUNDAMENTAL_KB[tk] = {
        "name": name,
        "is_etf": bool(is_etf),
        "sector_vertical": sec_vert,
        "sector_label": sec_label,
        "default_px": round(px, 2) if px is not None else None,
        "mcap_b": mcap_b,
        "ev_b": ev_b_val,
        "beta": beta,
        "sloan_pct": sloan_val,
        "fco_b": fco_b,
        "fci_b": fci_val,
        "ebitda_b": ebitda_b,
        "ebit_b": ebit_b,
        "net_income_b": net_inc_b,
        "nopat_b": nopat_b,
        "total_assets_b": total_assets_b,
        "nwc_b": nwc_b_val,
        "fco_5y_history_b": fco_hist,
        "roic_goodwill_pct": roic_g,
        "goodwill_b": goodwill_b,
        "dupont_margin_pct": _opt_float(live_ovr.get("dupont_margin_pct")),
        "dupont_turnover_x": _opt_float(live_ovr.get("dupont_turnover_x")),
        "dupont_leverage_x": _opt_float(live_ovr.get("dupont_leverage_x")),
        "current_ratio": curr_ratio_val,
        "cash_after_annual_exp_positive": (fco_b is not None and fco_b > 0) if not is_etf else None,
        "cash_b": cash_b_val,
        "interest_coverage_x": int_cov_val,
        "debt_to_ebitda": d_ebitda_val,
        "debt_to_assets_pct": d_assets_val,
        "debt_to_equity_pct": d_equity_val,
        "sss_retail": "N/A (Requires Retail 10-K/10-Q Extraction)" if sec_vert == "RETAIL" else f"N/A ({sec_label})",
        "cagrs": cagrs_dict,
        "fcf_b": fcf_b,
        "maint_capex_b": maint_capex_b,
        "da_b": da_b,
        "delta_nwc_b": None,
        "pe_curr": pe_curr,
        "pe_ntm": pe_ntm_val,
        "pe_sector": sec_meds["pe_median"],
        "pe_5y_avg": None,
        "ev_ebitda_curr": None if (sec_vert == "FINANCIAL_BANK" or is_etf) else ev_ebitda_curr,
        "ev_ebitda_sector": sec_meds["ev_ebitda_median"],
        "ev_ebit_ntm": ev_ebit_ntm,
        "ev_fcf_ntm": ev_fcf_ntm,
        "pb_curr": pb_curr,
        "ptbv_curr": pb_curr,
        "eps_growth_ntm_pct": _opt_float(yf_cons.get("eps_growth_next_yr_pct")) or earn_g_live,
        "consensus_g_fund_pct": g_cons,
        "retention_rate": None,
        "div_yield_pct": div_y,
        "buyback_yield_pct": None,
        "sotp_segments": [],
        "roic_op_margin_pct": op_margin,
        "roic_cap_turnover_x": roic_cap_turnover_x,
        "roic_pillar": (
            f"Operating Margin {op_margin:.1f}% | ROIC {roic_g:.1f}%"
            if (op_margin is not None and roic_g is not None)
            else "N/A (Live operating margin / ROIC unavailable)"
        ),
        "rd_to_sales_pct": (
            round((_opt_float(live_ovr.get("rd_b")) / revenue_b) * 100.0, 2)
            if (_opt_float(live_ovr.get("rd_b")) is not None and revenue_b is not None and revenue_b > 0)
            else None
        ),
        "ltv_cac": None,
        "gm_5y_series": gm_5y_series,
        "gm_trend_status": gm_trend_status,
        "moat_type": "N/A (Run Filing Dossier Extraction for Moat Classification)",
        "porter": "N/A (Run Filing Dossier Extraction for Porter 5 Forces)",
        "ceo_skin": "N/A (Run DEF 14A / Form 4 Extraction)",
        "capital_alloc": "N/A (Run Filing Dossier Extraction)",
        "tag_along": "Standard Exchange Governance",
        "country_liquidity_risk": country_str or "Global Exchange Listing",
        "common_size_vs_peers": (
            f"Operating Margin {op_margin:.1f}%"
            if op_margin is not None
            else "N/A (Peer common-size telemetry unavailable)"
        ),
        "data_warnings": data_warnings,
        "kb_origin": "DYNAMIC_SYNTHESIS",
    }


class EquityEngine:
    def __init__(
        self,
        risk_free_rate_pct: Optional[float] = 4.42,
        hurdle_mode: str = "hybrid",
        hurdle_floor_pct: float = 9.5,
        apply_conglomerate_discount: bool = False,
        live_fetch_v2: bool = True,
        wacc_mode: str = "auto",
        implied_erp_pct: Optional[float] = None,
    ) -> None:
        self.rf_pct: Optional[float] = _opt_float(risk_free_rate_pct)
        self.rf: Optional[float] = (self.rf_pct / 100.0) if self.rf_pct is not None else None
        self.hurdle_mode = hurdle_mode
        self.hurdle_floor_pct = float(hurdle_floor_pct)
        self.apply_conglomerate_discount = bool(apply_conglomerate_discount)
        self.live_fetch_v2 = bool(live_fetch_v2)
        self.wacc_mode = str(wacc_mode or "auto").strip().lower()
        self.implied_erp_pct: Optional[float] = _opt_float(implied_erp_pct)

    def analyze_portfolio_equities(self, tickers: Optional[List[str]] = None) -> List[EquityFullAnalysis]:
        if tickers is None:
            try:
                from core.portfolio_engine import get_portfolio_asset_tickers

                tickers = get_portfolio_asset_tickers("equity")
            except Exception:
                tickers = []
            if not tickers:
                tickers = ["NVDA", "AAPL", "MSFT", "JPM", "ASML", "TSM", "MELI", "AVGO", "MA", "NU"]

        for tk in tickers:
            ensure_equity_in_kb(tk)

        live_px_map: Dict[str, float] = {}
        try:
            live_px_map = fetch_all_quotes_parallel(tickers)
        except Exception:
            pass

        live_fund_map: Dict[str, Dict[str, Any]] = {}
        try:
            from core.live_quant_fetcher import fetch_live_equity_fundamentals

            sec_v_map = {tk: EQUITY_FUNDAMENTAL_KB[tk]["sector_vertical"] for tk in tickers if tk in EQUITY_FUNDAMENTAL_KB}
            live_fund_map = fetch_live_equity_fundamentals(tickers, sector_vertical_map=sec_v_map)
        except Exception:
            pass

        live_oas_map: Optional[Dict[str, float]] = None
        if self.live_fetch_v2:
            try:
                live_oas_map = fetch_fred_credit_oas_spreads()
            except Exception:
                live_oas_map = None

        results: List[EquityFullAnalysis] = []
        for tk in tickers:
            kb_raw = EQUITY_FUNDAMENTAL_KB.get(tk)
            if not kb_raw:
                continue
            kb: Dict[str, Any] = dict(kb_raw)
            kb["cagrs"] = {k: dict(v) for k, v in (kb_raw.get("cagrs") or {}).items()}
            kb["sotp_segments"] = [dict(s) for s in (kb_raw.get("sotp_segments") or [])]
            warnings_list: List[str] = list(kb_raw.get("data_warnings") or [])

            live_d = live_fund_map.get(tk) or {}
            is_etf = bool(kb.get("is_etf", False))
            is_bank = (kb["sector_vertical"] == "FINANCIAL_BANK") and not is_etf
            is_insurance = (kb["sector_vertical"] == "INSURANCE") and not is_etf
            is_financial = is_bank or is_insurance

            overlay_keys = (
                ("div_yield_pct", "beta", "accounting_standard", "basic_shares_mrq_b", "preferred_stock_mv_b")
                if is_bank
                else (
                    ()
                    if is_etf
                    else (
                        "div_yield_pct", "beta", "fco_b", "fci_b", "fcf_b", "ebitda_b", "ebit_b",
                        "net_income_b", "total_assets_b", "cash_b", "nwc_b", "ncwc_b", "current_ratio",
                        "interest_coverage_x", "debt_to_ebitda", "debt_to_assets_pct", "debt_to_equity_pct",
                        "sloan_pct", "roic_op_margin_pct", "da_b", "maint_capex_b", "delta_nwc_b",
                        "sbc_b", "rd_b", "acquisitions_b", "short_term_debt_b",
                        "operating_lease_liability_b", "minority_interest_b", "interest_expense_b",
                        "effective_tax_rate_pct", "diluted_shares_b", "diluted_eps", "revenue_b",
                        "capex_b", "total_debt_b", "goodwill_b",
                        "nol_b", "cross_holdings_mv_b", "underfunded_pension_b",
                        "esop_options_b", "esop_strike_px", "granted_rsus_b",
                        # V4 forensic & 2-year XBRL fields
                        "accounting_standard", "gross_profit_b", "cogs_b", "sga_b",
                        "receivables_b", "inventory_b", "payables_b", "ppe_net_b",
                        "lt_debt_b", "retained_earnings_b", "total_liabilities_b",
                        "current_assets_b", "current_liabilities_b", "basic_shares_mrq_b",
                        "deferred_rev_b", "contract_assets_b", "preferred_stock_mv_b",
                        "cash_taxes_paid_3y_b", "tax_expense_3y_b",
                        "debt_already_includes_leases", "book_equity_b",
                    )
                )
            )
            for lk in overlay_keys:
                if lk in live_d and live_d[lk] is not None:
                    kb[lk] = live_d[lk]

            if isinstance(live_d.get("fco_5y_history_b"), list) and len(live_d["fco_5y_history_b"]) >= 2 and not is_bank and not is_etf:
                kb["fco_5y_history_b"] = list(live_d["fco_5y_history_b"])[-5:]

            live_bank_roe = _opt_float(live_d.get("roe_pct")) if is_bank else None
            if is_bank and live_bank_roe is not None:
                kb["roic_goodwill_pct"] = live_bank_roe
                kb["dupont_margin_pct"] = _opt_float(live_d.get("dupont_margin_pct"))

            cagr_mat_ovr = live_d.get("cagr_matrix_overrides") or {}
            if isinstance(cagr_mat_ovr, dict) and not is_bank and not is_etf:
                for kpi_name, h_dict in cagr_mat_ovr.items():
                    if kpi_name in kb["cagrs"] and isinstance(h_dict, dict):
                        for h_key, h_val in h_dict.items():
                            if h_key in ("3y", "5y", "10y") and _opt_float(h_val) is not None:
                                kb["cagrs"][kpi_name][h_key] = float(h_val)

            cagr_ovr = live_d.get("cagr_3y_overrides") or {}
            if isinstance(cagr_ovr, dict) and not is_bank and not is_etf:
                for kpi_name, metrics_dict in cagr_ovr.items():
                    if kpi_name in kb["cagrs"] and isinstance(metrics_dict, dict) and _opt_float(metrics_dict.get("3y")) is not None:
                        kb["cagrs"][kpi_name]["3y"] = float(metrics_dict["3y"])

            yf_cons = live_d.get("yf_consensus") or {}
            if isinstance(yf_cons, dict) and not is_etf:
                cons_g_live = yf_cons.get("eps_growth_next_yr_pct") or yf_cons.get("rev_growth_next_yr_pct")
                if _is_num(cons_g_live) and -10.0 <= float(cons_g_live) <= 60.0:
                    kb["eps_growth_ntm_pct"] = round(float(np.clip(float(cons_g_live), 1.0, 35.0)), 1)
                    kb["consensus_g_fund_pct"] = round(float(np.clip(float(cons_g_live), 2.0, 35.0)), 1)
            elif not is_bank and not is_etf:
                realized_cagr_list = [
                    float(v) for v in (
                        (kb["cagrs"].get("Revenue") or {}).get("3y"),
                        (kb["cagrs"].get("EBIT") or {}).get("3y"),
                        (kb["cagrs"].get("Revenue") or {}).get("5y"),
                    )
                    if _is_num(v) and float(v) > 0
                ]
                if realized_cagr_list:
                    kb["consensus_g_fund_pct"] = round(float(np.clip(sum(realized_cagr_list) / len(realized_cagr_list), 2.0, 35.0)), 1)

            live_px = _opt_float(live_px_map.get(tk))
            kb_px = _opt_float(kb.get("default_px"))
            px: Optional[float] = live_px if (live_px is not None and live_px > 0) else kb_px
            scale = (px / kb_px) if (px is not None and kb_px is not None and kb_px > 0) else 1.0

            live_mcap = _opt_float(live_d.get("mcap_b"))
            kb_mcap = _opt_float(kb.get("mcap_b"))
            mcap_b: Optional[float] = (
                round(live_mcap, 2)
                if (live_mcap is not None and live_mcap > 0)
                else (round(kb_mcap * scale, 2) if (kb_mcap is not None and kb_mcap > 0) else None)
            )

            live_ev = _opt_float(live_d.get("ev_b"))
            kb_ev = _opt_float(kb.get("ev_b"))
            if is_etf:
                ev_b: Optional[float] = None
            elif live_ev is not None and not is_bank:
                ev_b = round(live_ev, 2)
            elif kb_ev is not None:
                ev_b = round(kb_ev * scale, 2)
            else:
                ev_b = None

            is_builtin = tk in _BUILTIN_KB_TICKERS or kb.get("kb_origin") != "DYNAMIC_SYNTHESIS"
            has_live_d = bool(live_d)
            has_live_px = live_px is not None and live_px > 0
            if is_builtin and (has_live_d or has_live_px):
                telemetry_source = "LIVE_YFINANCE_AND_SEC_XBRL" if has_live_d else "STATIC_KB_WITH_LIVE_QUOTE"
            elif is_builtin:
                telemetry_source = "STATIC_KB_REFERENCE"
            elif has_live_d and has_live_px:
                telemetry_source = "LIVE_YFINANCE_AND_SEC_XBRL"
            elif has_live_d or has_live_px:
                telemetry_source = "PARTIAL_LIVE"
            else:
                telemetry_source = "UNAVAILABLE"

            v2_meta = _infer_v2_country_meta(tk, kb)
            country_code = str(v2_meta["country_code"])
            em_lambda = float(v2_meta["em_lambda"])
            local_ccy = str(v2_meta.get("local_currency", "USD"))

            marg_tax_rate = _JURISDICTION_MARGINAL_TAX_RATE.get(country_code, 0.21)
            eff_tax_raw = _opt_float(kb.get("effective_tax_rate_pct"))
            eff_tax_rate = float(np.clip(eff_tax_raw / 100.0, 0.08, 0.30)) if eff_tax_raw is not None else marg_tax_rate

            if self.rf_pct is None and not is_etf:
                warnings_list.append("Risk-free rate (US 10Y) unavailable — Ke, WACC, DCF & rf hurdles deferred")

            # ==================================================================
            # 2.1 AUTONOMOUS DISCOUNT RATES V2 (NO BETA IN Ke / WACC)
            # ==================================================================
            ke_info: Dict[str, Any] = {}
            ke_pct: Optional[float] = None
            ku_pct: Optional[float] = None
            ke: Optional[float] = None
            kd_info: Optional[Dict[str, Any]] = None
            kd_pre_dec: Optional[float] = None
            debt_mv_b: Optional[float] = None
            lease_liab_b = _opt_float(kb.get("operating_lease_liability_b")) or 0.0
            acct_std = str(live_d.get("accounting_standard") or kb.get("accounting_standard") or "US_GAAP").upper()
            wacc_info: Dict[str, Any] = {}
            wacc_pct: Optional[float] = None

            if self.rf_pct is not None and not is_etf:
                ke_info = compute_autonomous_ke(
                    rf_pct=self.rf_pct,
                    country_code=country_code,
                    em_lambda=em_lambda,
                    hurdle_mode=self.hurdle_mode,
                    hurdle_floor_pct=self.hurdle_floor_pct,
                    erp_spread_pct=self.implied_erp_pct if self.implied_erp_pct is not None else 5.0,
                    local_currency=local_ccy,
                    live_fetch=self.live_fetch_v2,
                )
                ku_pct = _opt_float(ke_info.get("ku_usd_pct")) or _opt_float(ke_info.get("ke_usd_pct"))
                ke_pct = ku_pct
                ke = (ke_pct / 100.0) if ke_pct is not None else None

                icov_val = _opt_float(kb.get("interest_coverage_x"))
                if icov_val is not None and mcap_b is not None and mcap_b > 0:
                    kd_info = compute_synthetic_rating_and_kd(
                        interest_coverage_x=icov_val,
                        market_cap_b=mcap_b,
                        rf_pct=self.rf_pct,
                        country_default_spread_pct=float(ke_info.get("sovereign_default_spread_pct") or 0.0),
                        em_lambda=em_lambda,
                        marginal_tax_rate=marg_tax_rate,
                        live_oas_map=live_oas_map,
                    )
                    kd_pre_dec = float(kd_info["kd_pre_tax_pct"]) / 100.0
                else:
                    warnings_list.append("Interest Coverage or Market Cap unavailable — Synthetic Rating & kD unavailable")

                tot_assets_v = _opt_float(kb.get("total_assets_b"))
                d_assets_v = _opt_float(kb.get("debt_to_assets_pct"))
                book_debt_b = _opt_float(kb.get("total_debt_b"))
                if book_debt_b is None and tot_assets_v is not None and d_assets_v is not None:
                    book_debt_b = tot_assets_v * (d_assets_v / 100.0)

                ebit_v = _opt_float(kb.get("ebit_b"))
                int_exp_b = _opt_float(kb.get("interest_expense_b"))
                if int_exp_b is None and ebit_v is not None and icov_val is not None:
                    int_exp_b = max(0.0, ebit_v / max(0.5, icov_val))

                if book_debt_b is not None and int_exp_b is not None and kd_pre_dec is not None:
                    debt_mv_b = convert_book_debt_to_market_value(book_debt_b, int_exp_b, kd_pre_dec)
                elif book_debt_b == 0.0:
                    debt_mv_b = 0.0

                if mcap_b is not None and mcap_b > 0 and ku_pct is not None:
                    if is_financial:
                        wacc_info = compute_market_value_wacc(
                            market_cap_b=mcap_b,
                            debt_mv_b=0.0,
                            ke_pct=ku_pct,
                            ku_pct=ku_pct,
                            kd_pre_tax_pct=float(kd_info["kd_pre_tax_pct"]) if kd_info else 0.0,
                            marginal_tax_rate=marg_tax_rate,
                            is_bank=True,
                            wacc_mode=self.wacc_mode,
                        )
                        wacc_pct = _opt_float(wacc_info.get("wacc_pct"))
                        ke_pct = _opt_float(wacc_info.get("ke_relevered_pct")) or ku_pct
                        ke = (ke_pct / 100.0) if ke_pct is not None else None
                    elif debt_mv_b is not None and kd_info is not None:
                        debt_already_inc_leases = bool(kb.get("debt_already_includes_leases", False))
                        eff_debt_for_wacc = debt_mv_b if debt_already_inc_leases else (debt_mv_b + lease_liab_b)
                        wacc_info = compute_market_value_wacc(
                            market_cap_b=mcap_b,
                            debt_mv_b=eff_debt_for_wacc,
                            ke_pct=ku_pct,
                            ku_pct=ku_pct,
                            kd_pre_tax_pct=float(kd_info["kd_pre_tax_pct"]),
                            marginal_tax_rate=marg_tax_rate,
                            is_bank=False,
                            wacc_mode=self.wacc_mode,
                            debt_prev_b=_opt_float(live_d.get("lt_debt_prev_b")),
                        )
                        wacc_pct = _opt_float(wacc_info.get("wacc_pct"))
                        # V4 MM63 / Harris-Pringle: always use relevered Ke
                        ke_rel_val = _opt_float(wacc_info.get("ke_relevered_pct"))
                        if ke_rel_val is None:
                            ke_rel_val = _opt_float(wacc_info.get("ke_pct"))
                        if ke_rel_val is not None:
                            ke_pct = ke_rel_val
                            ke = ke_pct / 100.0

            # ==================================================================
            # 2.2 FINANCIAL HEALTH & ECONOMIC ACCOUNTING V2
            # ==================================================================
            sloan_pct = _opt_float(kb.get("sloan_pct")) if not is_etf else None
            if sloan_pct is None:
                sloan_status = "N/A (Sloan Ratio Unavailable)" if not is_etf else "N/A (ETF Instrument)"
            elif sloan_pct < -10.0:
                sloan_status = "Optimal (< -10% — Cash Generation exceeds Accrual Net Income)"
            elif sloan_pct <= 10.0:
                sloan_status = "Ok (-10% to +10% — Normal Accruals)"
            else:
                sloan_status = "Warning (> +10% — Elevated Accruals / Aggressive Accounting Alert)"

            fco_v = _opt_float(kb.get("fco_b"))
            fci_v = _opt_float(kb.get("fci_b"))
            fcf_v = _opt_float(kb.get("fcf_b"))
            ebitda_v = _opt_float(kb.get("ebitda_b"))
            ebit_v = _opt_float(kb.get("ebit_b"))
            nopat_v = _opt_float(kb.get("nopat_b"))
            net_inc_v = _opt_float(kb.get("net_income_b"))
            cash_v = _opt_float(kb.get("cash_b"))
            da_v = _opt_float(kb.get("da_b"))
            maint_capex_v = _opt_float(kb.get("maint_capex_b"))
            sbc_b_opt = _opt_float(kb.get("sbc_b"))
            if sbc_b_opt is None:
                sbc_b_opt = 0.0 if is_bank else _opt_float(v2_meta.get("sbc_b"))
            sbc_b = sbc_b_opt if sbc_b_opt is not None else 0.0

            live_fcf_already_anti_sbc = bool(live_d.get("fcf_b") is not None)
            capex_tot_b = _opt_float(kb.get("capex_b"))
            if capex_tot_b is None and fco_v is not None and fcf_v is not None:
                capex_tot_b = max(0.0, fco_v - fcf_v - (sbc_b if live_fcf_already_anti_sbc else 0.0))

            diluted_shares_b = _opt_float(kb.get("diluted_shares_b"))
            if diluted_shares_b is None and mcap_b is not None and px is not None and px > 0:
                diluted_shares_b = mcap_b / px

            anti_sbc_info: Dict[str, Any] = {}
            fcf_anti_sbc_final_b: Optional[float] = None
            if not is_etf and fco_v is not None and capex_tot_b is not None and ebitda_v is not None and net_inc_v is not None and diluted_shares_b is not None and diluted_shares_b > 0:
                anti_sbc_info = enforce_anti_sbc_cash_flows(
                    cfo_gaap_b=fco_v,
                    capex_b=capex_tot_b,
                    ebitda_reported_b=max(0.05, ebitda_v),
                    sbc_b=sbc_b,
                    sbc_added_back_to_ebitda=False,
                    net_income_b=net_inc_v,
                    diluted_shares_b=diluted_shares_b,
                )
                if live_fcf_already_anti_sbc and fcf_v is not None:
                    fcf_anti_sbc_final_b = round(fcf_v, 2)
                else:
                    fcf_anti_sbc_final_b = round(float(anti_sbc_info["fcf_anti_sbc_b"]), 2)
            elif not is_etf and fcf_v is not None:
                fcf_anti_sbc_final_b = round(fcf_v, 2)

            if not is_etf and fco_v is not None and ebitda_v is not None and ebitda_v > 0:
                fco_ebitda: Optional[float] = round(fco_v / ebitda_v, 2)
                if fco_ebitda > 1.0:
                    fco_ebitda_status = f"Optimal ({fco_ebitda:.2f}x > 1.0x)"
                elif fco_ebitda >= 0.70:
                    fco_ebitda_status = f"Healthy ({fco_ebitda:.2f}x between 0.70x and 1.0x)"
                else:
                    fco_ebitda_status = f"Caution ({fco_ebitda:.2f}x < 0.70x)"
            else:
                fco_ebitda = None
                fco_ebitda_status = "N/A (CFO/EBITDA Unavailable)" if not is_etf else "N/A (ETF Instrument)"

            fco_hist = [float(v) for v in (kb.get("fco_5y_history_b") or []) if _is_num(v)]
            fco_std_b = round(float(np.std(fco_hist)), 2) if len(fco_hist) >= 2 else None
            fco_cv = (
                round(float(np.std(fco_hist) / np.mean(fco_hist)), 2)
                if (len(fco_hist) >= 2 and float(np.mean(fco_hist)) > 0)
                else None
            )
            nwc_b = _opt_float(kb.get("ncwc_b")) if kb.get("ncwc_b") is not None else _opt_float(kb.get("nwc_b"))
            cons_g_pct = _opt_float(kb.get("consensus_g_fund_pct"))
            ncwc_info: Dict[str, Any] = {}
            if not is_etf and cash_v is not None and nwc_b is not None and self.rf is not None:
                g_exp_dec = min(0.25, (cons_g_pct or 0.0) / 100.0)
                ncwc_info = compute_ncwc_metrics(
                    current_assets_b=max(0.0, cash_v + max(0.0, nwc_b) + 10.0),
                    cash_b=cash_v,
                    current_liabilities_b=max(0.0, 10.0 - min(0.0, nwc_b)),
                    short_term_debt_b=_opt_float(kb.get("short_term_debt_b")) or 0.0,
                    growth_rate_dec=g_exp_dec,
                    terminal_growth_dec=min(self.rf, 0.03),
                )

            if is_etf:
                nwc_context = "N/A (ETF Instrument)"
            elif kb["sector_vertical"] == "FINANCIAL_BANK":
                nwc_context = "N/A Banking (Regulated by Basel III LCR > 100%)"
            elif nwc_b is None:
                nwc_context = "N/A (Working Capital Telemetry Unavailable)"
            elif nwc_b > 0:
                sd_s = f"{fco_std_b:.1f}B" if fco_std_b is not None else "N/A"
                cv_s = f"{fco_cv:.2f}" if fco_cv is not None else "N/A"
                nwc_context = f"Positive NCWC (USD {nwc_b:+.1f}B > 0) + CFO Dispersion (SD: USD {sd_s} | CV: {cv_s})"
            else:
                d_ncwc_s = f"{ncwc_info['delta_ncwc_growth_b']:+.2f}B" if "delta_ncwc_growth_b" in ncwc_info else "N/A"
                nwc_context = f"Efficient Negative NCWC (USD {nwc_b:+.1f}B growth tailwind {d_ncwc_s}, locked at 0 in perpetuity)"

            base_roic_pct = _opt_float(kb.get("roic_goodwill_pct"))
            base_ic_b = (
                round(nopat_v / (base_roic_pct / 100.0), 2)
                if (nopat_v is not None and base_roic_pct is not None and base_roic_pct > 0)
                else None
            )
            op_m_v = _opt_float(kb.get("roic_op_margin_pct"))
            rev_est_b = _opt_float(kb.get("revenue_b"))
            if rev_est_b is None and ebit_v is not None and op_m_v is not None and op_m_v > 0:
                rev_est_b = ebit_v / max(0.03, op_m_v / 100.0)
            acq_cash_b = _opt_float(kb.get("acquisitions_b")) or 0.0

            net_capex_info: Dict[str, Any] = {}
            rd_cap_info: Dict[str, Any] = {}
            lease_cap_info: Dict[str, Any] = {}
            roic_pct: Optional[float] = None
            econ_nopat_b: Optional[float] = None
            econ_ic_b: Optional[float] = None

            if not is_etf and capex_tot_b is not None and da_v is not None and nopat_v is not None:
                net_capex_info = compute_true_net_capex_and_reinvestment(
                    capex_b=capex_tot_b,
                    da_b=da_v,
                    acquisitions_cash_b=acq_cash_b,
                    delta_ncwc_b=float(ncwc_info.get("delta_ncwc_growth_b") or 0.0),
                    nopat_b=nopat_v,
                )
            # V4 Sector-calibrated R&D amortization life (Software 3y, Semis/Ind 5y, Biotech/Pharma 8y)
            rd_amort_yrs = (
                8
                if kb["sector_vertical"] == "BIOTECH_PHARMA"
                else (3 if (kb["sector_vertical"] in ("TECH_CASH_COW", "TECH_HIGH_GROWTH") and tk in ("MSFT", "GOOGL", "META", "CRM", "NOW", "ORCL", "ADBE", "INTU", "PLTR", "APP", "MELI")) else 5)
            )
            if not is_etf and ebit_v is not None and base_ic_b is not None:
                rd_hist = live_d.get("rd_5y_history_b") or []
                rd_cap_info = capitalize_rd_asset(
                    rd_history_oldest_to_newest_b=rd_hist,
                    amort_years=rd_amort_yrs,
                    reported_ebit_b=ebit_v,
                    reported_net_capex_b=float(net_capex_info.get("true_net_capex_b") or 0.0),
                    invested_capital_with_goodwill_b=base_ic_b,
                    tax_rate=marg_tax_rate,
                    accounting_standard=acct_std,
                    revenue_b=rev_est_b,
                )
                if kd_pre_dec is not None and debt_mv_b is not None:
                    lease_cap_info = capitalize_operating_leases(
                        lease_commitments_b=[],
                        kd_pre_tax_dec=kd_pre_dec,
                        reported_ebit_b=float(rd_cap_info["ebit_adj_b"]),
                        reported_debt_b=debt_mv_b,
                        invested_capital_b=float(rd_cap_info["ic_adj_with_goodwill_b"]),
                        pv_leases_reported_b=lease_liab_b if not is_financial else 0.0,
                        tax_rate=marg_tax_rate,
                        accounting_standard=acct_std,
                        debt_already_includes_leases=bool(kb.get("debt_already_includes_leases", False)),
                        reported_ebitda_b=ebitda_v,
                    )

            if is_etf:
                roic_pct = None
                econ_nopat_b = None
                econ_ic_b = None
            elif is_bank:
                roic_pct = base_roic_pct
                econ_nopat_b = net_inc_v
                econ_ic_b = base_ic_b
            elif lease_cap_info and (rd_cap_info.get("rd_capitalized") or lease_cap_info.get("leases_capitalized")):
                econ_ic_b = float(lease_cap_info["ic_lease_adj_b"])
                econ_nopat_b = round(float(lease_cap_info["ebit_lease_adj_b"]) * (1.0 - eff_tax_rate), 3)
                roic_pct = round(float(np.clip(float(lease_cap_info["roic_lease_adj_pct"]), -40.0, 120.0)), 1)
            else:
                roic_pct = round(float(live_d["roic_est_pct"]), 1) if live_d.get("roic_est_pct") is not None else base_roic_pct
                econ_nopat_b = nopat_v
                econ_ic_b = base_ic_b

            roic_wacc_spread = round(roic_pct - wacc_pct, 2) if (roic_pct is not None and wacc_pct is not None) else None
            roic_gt_wacc = (roic_pct > wacc_pct) if (roic_pct is not None and wacc_pct is not None) else None

            dp_m = _opt_float(kb.get("dupont_margin_pct"))
            dp_t = _opt_float(kb.get("dupont_turnover_x"))
            dp_l = _opt_float(kb.get("dupont_leverage_x"))
            roe_dupont_pct: Optional[float] = (
                round((dp_m / 100.0) * dp_t * dp_l * 100.0, 1)
                if (dp_m is not None and dp_t is not None and dp_l is not None)
                else (round(live_bank_roe, 1) if (is_bank and live_bank_roe is not None) else None)
            )

            div_y_val = _opt_float(kb.get("div_yield_pct"))
            bb_y_val = _opt_float(kb.get("buyback_yield_pct")) or 0.0
            pe_kb_val = _opt_float(kb.get("pe_curr"))
            g_star_info: Dict[str, Any] = {}
            if roe_dupont_pct is not None and cons_g_pct is not None:
                ey_pct = max(1.0, (100.0 / max(1.0, pe_kb_val or 20.0)))
                total_payout_r = ((div_y_val or 0.0) + max(0.0, bb_y_val)) / ey_pct
                divs_b_est = (mcap_b * (div_y_val or 0.0) / 100.0) if (mcap_b is not None and div_y_val is not None) else None
                bbs_b_est = (mcap_b * max(0.0, bb_y_val) / 100.0) if (mcap_b is not None) else None
                iss_b_est = (mcap_b * max(0.0, -bb_y_val) / 100.0 + (sbc_b if sbc_b > 0 else 0.0)) if (mcap_b is not None) else None
                g_star_info = compute_sustainable_growth_g_star(
                    roe_pct=roe_dupont_pct,
                    payout_ratio=min(0.95, max(0.0, total_payout_r)),
                    actual_growth_pct=cons_g_pct,
                    dividends_b=divs_b_est,
                    buybacks_b=bbs_b_est,
                    issuances_sbc_b=iss_b_est,
                    net_income_b=net_inc_v,
                )

            # V4 Forensic Accounting Suite (Sloan_Op/RSST, Beneish M, Piotroski F, Altman Z'', Novy-Marx GP/A, Cash Tax, RPO)
            tot_assets_curr = _opt_float(kb.get("total_assets_b"))
            tot_assets_prev = _opt_float(live_d.get("total_assets_prev_b")) or tot_assets_curr
            avg_assets_b = (
                (tot_assets_curr + tot_assets_prev) / 2.0
                if (tot_assets_curr is not None and tot_assets_prev is not None and tot_assets_curr > 0)
                else tot_assets_curr
            )
            basic_shares_mrq_b = _opt_float(kb.get("basic_shares_mrq_b")) or _opt_float(live_d.get("basic_shares_mrq_b"))
            noa_curr_b = None
            noa_prev_b = None
            if tot_assets_curr is not None and cash_v is not None and not is_financial and not is_etf:
                tot_liab_c = _opt_float(kb.get("total_liabilities_b"))
                tot_d_c = _opt_float(kb.get("total_debt_b")) or 0.0
                if tot_liab_c is not None:
                    noa_curr_b = (tot_assets_curr - cash_v) - max(0.0, tot_liab_c - tot_d_c)
            sloan_op_info = (
                compute_sloan_op_and_rsst(
                    net_income_b=net_inc_v,
                    cfo_gaap_b=fco_v,
                    sbc_b=sbc_b,
                    avg_total_assets_b=avg_assets_b,
                    noa_curr_b=noa_curr_b,
                    noa_prev_b=noa_prev_b,
                )
                if (not is_etf and not is_financial)
                else {"sloan_op_pct": None, "rsst_op_pct": None, "sloan_op_status": "N/A (Bank/ETF Exempt)", "rsst_status": "N/A (Bank/ETF Exempt)"}
            )
            if sloan_op_info.get("sloan_op_pct") is not None and not is_financial and not is_etf:
                sloan_pct = float(sloan_op_info["sloan_op_pct"])
                sloan_status = str(sloan_op_info.get("sloan_op_status") or sloan_status)

            gm_series_pre = [float(v) for v in (kb.get("gm_5y_series") or []) if _is_num(v)]
            gp_curr_b = _opt_float(kb.get("gross_profit_b")) or _opt_float(live_d.get("gross_profit_b"))
            if gp_curr_b is None and rev_est_b is not None and gm_series_pre:
                gp_curr_b = rev_est_b * (gm_series_pre[-1] / 100.0)
            novy_marx_info = (
                compute_novy_marx_gpa(gross_profit_b=gp_curr_b, avg_total_assets_b=avg_assets_b)
                if (not is_etf and not is_financial)
                else {"gp_to_assets": None, "novy_marx_status": "N/A (Bank/ETF Exempt)"}
            )

            book_eq_b = _opt_float(kb.get("book_equity_b")) or _opt_float(live_d.get("book_equity_b"))
            if book_eq_b is None and mcap_b is not None and _opt_float(kb.get("pb_curr")) is not None and float(kb["pb_curr"]) > 0:
                book_eq_b = mcap_b / float(kb["pb_curr"])
            tot_liab_b = _opt_float(kb.get("total_liabilities_b")) or _opt_float(live_d.get("total_liabilities_b"))
            if tot_liab_b is None and tot_assets_curr is not None and book_eq_b is not None:
                tot_liab_b = max(0.0, tot_assets_curr - book_eq_b)
            altman_info = (
                compute_altman_z_double_prime(
                    working_capital_b=_opt_float(kb.get("nwc_b")),
                    retained_earnings_b=_opt_float(kb.get("retained_earnings_b")) or _opt_float(live_d.get("retained_earnings_b")),
                    ebit_b=ebit_v,
                    book_equity_b=book_eq_b,
                    total_liabilities_b=tot_liab_b,
                    total_assets_b=tot_assets_curr,
                    is_financial=is_financial,
                )
                if not is_etf
                else {"altman_z_double_prime": None, "zone": "N/A (ETF)", "veto": False}
            )
            beneish_info = (
                compute_beneish_m_score(
                    rev_t=rev_est_b,
                    rev_t1=_opt_float(live_d.get("revenue_prev_b")),
                    cogs_t=_opt_float(kb.get("cogs_b")) or _opt_float(live_d.get("cogs_b")),
                    cogs_t1=_opt_float(live_d.get("cogs_prev_b")),
                    ar_t=_opt_float(kb.get("receivables_b")) or _opt_float(live_d.get("receivables_b")),
                    ar_t1=_opt_float(live_d.get("receivables_prev_b")),
                    ca_t=_opt_float(kb.get("current_assets_b")) or _opt_float(live_d.get("current_assets_b")),
                    ca_t1=_opt_float(live_d.get("current_assets_prev_b")),
                    ppe_t=_opt_float(kb.get("ppe_net_b")) or _opt_float(live_d.get("ppe_net_b")),
                    ppe_t1=_opt_float(live_d.get("ppe_net_prev_b")),
                    da_t=da_v,
                    da_t1=_opt_float(live_d.get("da_prev_b")),
                    sga_t=_opt_float(kb.get("sga_b")) or _opt_float(live_d.get("sga_b")),
                    sga_t1=_opt_float(live_d.get("sga_prev_b")),
                    assets_t=tot_assets_curr,
                    assets_t1=_opt_float(live_d.get("total_assets_prev_b")),
                    cl_t=_opt_float(kb.get("current_liabilities_b")) if _opt_float(kb.get("current_liabilities_b")) is not None else (_opt_float(live_d.get("current_liabilities_b")) if _opt_float(live_d.get("current_liabilities_b")) is not None else _opt_float(live_d.get("current_liab_b"))),
                    cl_t1=_opt_float(live_d.get("current_liabilities_prev_b")) if _opt_float(live_d.get("current_liabilities_prev_b")) is not None else _opt_float(live_d.get("current_liab_prev_b")),
                    lt_debt_t=_opt_float(kb.get("lt_debt_b")) or _opt_float(live_d.get("lt_debt_b")),
                    lt_debt_t1=_opt_float(live_d.get("lt_debt_prev_b")),
                    ni_t=net_inc_v,
                    cfo_t=fco_v,
                    is_financial=is_financial,
                )
                if not is_etf
                else {"beneish_m_score": None, "status": "N/A (ETF)", "veto": False}
            )
            piotroski_info = (
                compute_piotroski_f_score(
                    ni_t=net_inc_v,
                    ni_t1=_opt_float(live_d.get("net_income_prev_b")),
                    cfo_t=fco_v,
                    assets_t=tot_assets_curr,
                    assets_t1=_opt_float(live_d.get("total_assets_prev_b")),
                    lt_debt_t=_opt_float(kb.get("lt_debt_b")) or _opt_float(live_d.get("lt_debt_b")),
                    lt_debt_t1=_opt_float(live_d.get("lt_debt_prev_b")),
                    ca_t=_opt_float(kb.get("current_assets_b")) or _opt_float(live_d.get("current_assets_b")),
                    cl_t=_opt_float(kb.get("current_liabilities_b")) if _opt_float(kb.get("current_liabilities_b")) is not None else (_opt_float(live_d.get("current_liabilities_b")) if _opt_float(live_d.get("current_liabilities_b")) is not None else _opt_float(live_d.get("current_liab_b"))),
                    ca_t1=_opt_float(live_d.get("current_assets_prev_b")),
                    cl_t1=_opt_float(live_d.get("current_liabilities_prev_b")) if _opt_float(live_d.get("current_liabilities_prev_b")) is not None else _opt_float(live_d.get("current_liab_prev_b")),
                    shares_t=basic_shares_mrq_b or diluted_shares_b,
                    shares_t1=_opt_float(live_d.get("basic_shares_prev_b")),
                    gp_t=gp_curr_b,
                    rev_t=rev_est_b,
                    gp_t1=_opt_float(live_d.get("gross_profit_prev_b")),
                    rev_t1=_opt_float(live_d.get("revenue_prev_b")),
                )
                if (not is_etf and not is_financial)
                else {"piotroski_f_score": None, "signals_available": 0, "passes_screener": None, "status": "N/A (Bank/ETF Exempt)"}
            )
            cash_tax_info = (
                evaluate_cash_tax_ratio(
                    cash_taxes_paid_3y_b=kb.get("cash_taxes_paid_3y_b") or live_d.get("cash_taxes_paid_3y_b"),
                    tax_expense_3y_b=kb.get("tax_expense_3y_b") or live_d.get("tax_expense_3y_b"),
                )
                if not is_etf
                else {"cash_tax_3y_ratio": None, "status": "N/A (ETF)"}
            )
            rpo_info = (
                evaluate_rpo_and_contract_assets(
                    rev_yoy_pct=_opt_float((kb.get("cagrs") or {}).get("Revenue", {}).get("3y")),
                    deferred_rev_curr_b=_opt_float(kb.get("deferred_rev_b")) or _opt_float(live_d.get("deferred_rev_b")),
                    deferred_rev_prev_b=_opt_float(live_d.get("deferred_rev_prev_b")),
                    contract_assets_curr_b=_opt_float(kb.get("contract_assets_b")) or _opt_float(live_d.get("contract_assets_b")),
                    contract_assets_prev_b=_opt_float(live_d.get("contract_assets_prev_b")),
                )
                if not is_etf
                else {"status": "N/A (ETF)", "deferred_rev_yoy_pct": None, "contract_assets_alert": False}
            )

            d_equity_v = _opt_float(kb.get("debt_to_equity_pct"))
            roe_lev_info: Dict[str, Any] = {}
            if roic_pct is not None and d_equity_v is not None and kd_info is not None:
                roe_lev_info = compute_roe_leverage_decomposition(
                    roic_pct=roic_pct,
                    debt_to_equity_pct=d_equity_v,
                    kd_after_tax_pct=float(kd_info["kd_after_tax_pct"]),
                )

            if is_etf:
                dupont_quality = "N/A (ETF Instrument)"
            elif roe_dupont_pct is None or dp_m is None or dp_t is None or dp_l is None:
                dupont_quality = "N/A (DuPont Components Unavailable)"
            elif kb["sector_vertical"] == "FINANCIAL_BANK":
                dupont_quality = f"Healthy Banking (ROE {roe_dupont_pct:.1f}% supported by Margin {dp_m:.1f}% and Basel Leverage {dp_l:.1f}x)"
            elif dp_l > 4.0 and dp_m > 20.0:
                dupont_quality = f"Operational Efficiency + Buybacks (Margin {dp_m:.1f}% and Turnover {dp_t:.2f}x; Leverage {dp_l:.2f}x due to Book Value reduction via Buybacks)"
            elif dp_l > 4.0:
                dupont_quality = f"WARNING: ROE inflated by excessive Financial Leverage ({dp_l:.2f}x)"
            else:
                dupont_quality = f"Pure Quality: ROE {roe_dupont_pct:.1f}% driven by Net Margin ({dp_m:.1f}%) and Asset Turnover ({dp_t:.2f}x) with conservative leverage ({dp_l:.2f}x)"

            ar_turn_v = _opt_float(kb.get("receivables_b")) if _opt_float(kb.get("receivables_b")) is not None else _opt_float(live_d.get("receivables_b"))
            inv_turn_v = _opt_float(kb.get("inventory_b")) if _opt_float(kb.get("inventory_b")) is not None else _opt_float(live_d.get("inventory_b"))
            ap_turn_v = _opt_float(kb.get("payables_b")) if _opt_float(kb.get("payables_b")) is not None else _opt_float(live_d.get("payables_b"))
            cogs_turn_v = _opt_float(kb.get("cogs_b")) if _opt_float(kb.get("cogs_b")) is not None else _opt_float(live_d.get("cogs_b"))
            dso_days = (
                round((ar_turn_v / rev_est_b) * 365.0, 1)
                if (not is_etf and not is_financial and ar_turn_v is not None and rev_est_b is not None and rev_est_b > 0)
                else None
            )
            dio_days = (
                round((inv_turn_v / cogs_turn_v) * 365.0, 1)
                if (not is_etf and not is_financial and inv_turn_v is not None and cogs_turn_v is not None and cogs_turn_v > 0)
                else None
            )
            dpo_days = (
                round((ap_turn_v / cogs_turn_v) * 365.0, 1)
                if (not is_etf and not is_financial and ap_turn_v is not None and cogs_turn_v is not None and cogs_turn_v > 0)
                else None
            )

            forensic_health = {
                "dso_days": dso_days,
                "dio_days": dio_days,
                "dpo_days": dpo_days,
                "sloan_ratio_pct": sloan_pct,
                "sloan_op_pct": sloan_op_info.get("sloan_op_pct"),
                "rsst_op_pct": sloan_op_info.get("rsst_op_pct"),
                "sloan_reference": "< -10% (Optimal) | -10% to +5% (Pass) | > +10% (Veto/Warning)",
                "sloan_verdict": sloan_status,
                "rsst_status": "ALERT (ΔNOA Expansion)" if sloan_op_info.get("rsst_op_alert") else ("OK" if sloan_op_info.get("rsst_op_pct") is not None else "N/A"),
                # V4 Forensic Scores (S2.1-18..23)
                "beneish_m_score": beneish_info.get("m_score"),
                "beneish_status": beneish_info.get("status", "N/A"),
                "beneish_veto": bool(beneish_info.get("hard_veto", False)),
                "piotroski_f_score": piotroski_info.get("f_score_0_9"),
                "piotroski_signals_available": len(piotroski_info.get("breakdown") or {}),
                "piotroski_passes_screener": (
                    int(piotroski_info["f_score_0_9"]) >= 6
                    if piotroski_info.get("f_score_0_9") is not None
                    else None
                ),
                "piotroski_status": piotroski_info.get("status", "N/A"),
                "altman_z_double_prime": altman_info.get("z_double_prime"),
                "altman_zone": altman_info.get("status", "N/A"),
                "altman_veto": bool(altman_info.get("hard_veto", False)),
                "novy_marx_gpa": novy_marx_info.get("gp_to_assets"),
                "novy_marx_status": novy_marx_info.get("status", "N/A"),
                "cash_tax_3y_ratio": cash_tax_info.get("cash_tax_ratio_3y"),
                "cash_tax_status": cash_tax_info.get("status", "N/A"),
                "deferred_rev_yoy_pct": rpo_info.get("deferred_rev_yoy_pct"),
                "contract_assets_alert": bool(rpo_info.get("asc606_alert", False)),
                "rpo_contract_assets_status": rpo_info.get("status", "N/A"),
                "accounting_standard": acct_std,
                "fco_current_b": fco_v,
                "fci_current_b": fci_v,
                "fco_5y_history_b": fco_hist,
                "fco_to_ebitda": fco_ebitda,
                "fco_to_ebitda_ref": "> 1.0x (Optimal) | < 0.70x (Caution)",
                "fco_to_ebitda_verdict": fco_ebitda_status,
                "nwc_b": round(nwc_b, 2) if nwc_b is not None else None,
                "ncwc_b": ncwc_info.get("ncwc_b"),
                "ncwc_growth_credit_b": ncwc_info.get("delta_ncwc_growth_b"),
                "fco_std_b": fco_std_b,
                "fco_cv": fco_cv,
                "nwc_contextual_verdict": nwc_context,
                "roic_goodwill_pct": roic_pct,
                "roic_reported_pct": base_roic_pct,
                "goodwill_b": _opt_float(kb.get("goodwill_b")),
                "wacc_pct": wacc_pct,
                "wacc_mode": wacc_info.get("wacc_mode", self.wacc_mode),
                "wacc_formula_mode": wacc_info.get("wacc_formula_mode", "N/A"),
                "wacc_short_tag": wacc_info.get("wacc_short_tag", "N/A"),
                "wacc_policy_requested": wacc_info.get("wacc_policy_requested", self.wacc_mode.upper()),
                "wacc_selection_rationale": wacc_info.get("wacc_selection_rationale", "N/A"),
                "ku_unlevered_pct": ku_pct,
                "ke_autonomous_pct": ke_pct,
                "ke_uses_beta": False,
                "crp_applied_pct": ke_info.get("crp_applied_pct"),
                "em_lambda": em_lambda,
                "marginal_tax_rate_pct": round(marg_tax_rate * 100.0, 1),
                "synthetic_rating": kd_info.get("synthetic_rating") if kd_info else "N/A",
                "kd_pre_tax_pct": kd_info.get("kd_pre_tax_pct") if kd_info else None,
                "kd_after_tax_pct": kd_info.get("kd_after_tax_pct") if kd_info else None,
                "debt_mv_b": debt_mv_b,
                "sbc_b": anti_sbc_info.get("sbc_b", sbc_b_opt),
                "fcf_anti_sbc_b": fcf_anti_sbc_final_b,
                "basic_shares_mrq_b": round(basic_shares_mrq_b, 3) if basic_shares_mrq_b is not None else None,
                "diluted_shares_b": round(diluted_shares_b, 3) if diluted_shares_b is not None else None,
                "diluted_eps": anti_sbc_info.get("diluted_eps", _opt_float(kb.get("diluted_eps"))),
                "rd_capitalized": rd_cap_info.get("rd_capitalized"),
                "rd_amort_years": rd_amort_yrs if not is_etf else None,
                "rd_fcff_invariance_verified": rd_cap_info.get("fcff_invariance_verified"),
                "research_asset_b": rd_cap_info.get("research_asset_b"),
                "leases_capitalized": lease_cap_info.get("leases_capitalized"),
                "pv_leases_b": lease_cap_info.get("pv_leases_b"),
                "ebitdar_b": lease_cap_info.get("ebitdar_b"),
                "net_debt_to_ebitdar_x": lease_cap_info.get("net_debt_to_ebitdar_x"),
                "acquisitions_cash_b": net_capex_info.get("acquisitions_cash_b"),
                "true_net_capex_b": net_capex_info.get("true_net_capex_b"),
                "reinvestment_rate_pct": net_capex_info.get("reinvestment_rate_pct"),
                "g_star_pct": g_star_info.get("g_star_pct"),
                "g_star_classification": g_star_info.get("g_star_classification", "N/A"),
                "roe_leverage_spread_pp": roe_lev_info.get("roe_leverage_spread_pp"),
                "leverage_creates_value": roe_lev_info.get("leverage_creates_value"),
                "roic_minus_wacc_spread_pp": roic_wacc_spread,
                "roic_gt_wacc": roic_gt_wacc,
                "roe_dupont_pct": roe_dupont_pct,
                "dupont_net_margin_pct": dp_m,
                "dupont_asset_turnover_x": dp_t,
                "dupont_financial_leverage_x": dp_l,
                "dupont_verdict": dupont_quality,
                "current_ratio": _opt_float(kb.get("current_ratio")),
                "current_ratio_ref": "> 1.0x + Positive Cash Post-Expenses",
                "cash_b": cash_v,
                "cash_after_annual_exp_positive": kb.get("cash_after_annual_exp_positive"),
                "interest_coverage_x": _opt_float(kb.get("interest_coverage_x")),
                "interest_coverage_ref": "> 3.0x (Healthy / Screener Floor)",
                "debt_to_ebitda": _opt_float(kb.get("debt_to_ebitda")),
                "debt_to_assets_pct": _opt_float(kb.get("debt_to_assets_pct")),
                "debt_to_equity_pct": d_equity_v,
                "sss_same_store_sales": kb.get("sss_retail", "N/A"),
                # Sector-specific V4 slots (strict None/N/A when official feed unavailable)
                "cet1_adj_aoci_pct": _opt_float(kb.get("cet1_adj_aoci_pct")),
                "nim_pct": _opt_float(kb.get("nim_pct")),
                "efficiency_ratio_pct": _opt_float(kb.get("efficiency_ratio_pct")),
                "ldr_pct": _opt_float(kb.get("ldr_pct")),
                "npl_pct": _opt_float(kb.get("npl_pct")),
                "rule_of_40_pct": _opt_float(kb.get("rule_of_40_pct")),
                "magic_number_x": _opt_float(kb.get("magic_number_x")),
                "grr_pct": _opt_float(kb.get("grr_pct")),
                "exact_5y_history": live_d.get("exact_5y_history") or {},
                "telemetry_source": telemetry_source,
            }

            # ==================================================================
            # 2.3 MULTI-METHOD VALUATION ENGINE V2 (ALL 8 METHODS + LOOSE ENDS)
            # ==================================================================
            wacc_dec = max(0.068, wacc_pct / 100.0) if wacc_pct is not None else None
            g_term_dec = min(self.rf, 0.035) if self.rf is not None else None
            g_base = min(0.24, cons_g_pct / 100.0) if cons_g_pct is not None else None

            sec_medians = SECTOR_MEDIAN_MULTIPLES.get(
                kb["sector_vertical"],
                SECTOR_MEDIAN_MULTIPLES["OTHER"],
            )
            pe_sector_median = float(sec_medians["pe_median"])
            ev_ebitda_sector_median = float(sec_medians["ev_ebitda_median"])
            pbv_sector_median = float(sec_medians["pbv_median"])

            d_ebitda_v = _opt_float(kb.get("debt_to_ebitda"))
            dyn_mos_pct: Optional[float] = (
                compute_dynamic_margin_of_safety(
                    sector_vertical=kb["sector_vertical"],
                    em_lambda=em_lambda,
                    debt_to_ebitda=d_ebitda_v if d_ebitda_v is not None else 1.0,
                    synthetic_rating=str(kd_info["synthetic_rating"]) if kd_info else "A",
                    fco_cv=fco_cv if fco_cv is not None else 0.15,
                )
                if not is_etf
                else None
            )
            min_int_book_b = _opt_float(kb.get("minority_interest_b")) or 0.0
            esop_opt_b = _opt_float(kb.get("esop_options_b")) or 0.0
            esop_strike_px = _opt_float(kb.get("esop_strike_px"))
            rsus_b = _opt_float(kb.get("granted_rsus_b")) or 0.0

            is_cyclical = kb["sector_vertical"] == "CYCLICAL"
            dcf_v2: Dict[str, Any] = {}
            apv_info: Dict[str, Any] = {}

            can_run_dcf = (
                not is_etf
                and px is not None and px > 0
                and self.rf is not None
                and wacc_dec is not None
                and g_term_dec is not None
                and g_base is not None
                and roic_pct is not None
                and cash_v is not None
                and debt_mv_b is not None
                and diluted_shares_b is not None and diluted_shares_b > 0
                and kd_info is not None
                and dyn_mos_pct is not None
                and ((is_bank and net_inc_v is not None) or (not is_bank and econ_nopat_b is not None and fcf_anti_sbc_final_b is not None))
            )

            if can_run_dcf:
                if is_cyclical:
                    mid_cyc = normalize_cyclical_mid_cycle_flows(
                        current_nopat_b=econ_nopat_b,
                        current_fcff_b=fcf_anti_sbc_final_b,
                        current_roic_pct=roic_pct,
                        cycle_nopat_5y_avg_b=live_d.get("mid_cycle_nopat_5y_b"),
                        cycle_roic_5y_avg_pct=live_d.get("mid_cycle_roic_5y_pct"),
                    )
                    dcf_nopat_in = float(mid_cyc["mid_cycle_nopat_b"])
                    dcf_fcff_in = float(mid_cyc["mid_cycle_fcff_b"])
                    dcf_roic_in = max(0.05, float(mid_cyc["mid_cycle_roic_pct"]) / 100.0)
                elif is_bank:
                    dcf_nopat_in = float(net_inc_v)
                    dcf_fcff_in = float(net_inc_v) * 0.72
                    dcf_roic_in = max(0.06, roic_pct / 100.0)
                else:
                    dcf_nopat_in = float(econ_nopat_b)
                    dcf_fcff_in = float(fcf_anti_sbc_final_b)
                    dcf_roic_in = max(0.06, roic_pct / 100.0)

                moat_str_u = str(kb.get("moat_type") or "").upper()
                moat_tier_val = "WIDE" if "WIDE" in moat_str_u else ("NARROW" if "NARROW" in moat_str_u else "NONE")
                dcf_v2 = compute_dcf_v2_with_guardrails(
                    spot_px=px,
                    nopat_b=dcf_nopat_in,
                    fcff_b=dcf_fcff_in,
                    wacc_dec=wacc_dec,
                    rf_dec=self.rf,
                    g_5y_dec=g_base,
                    g_stable_input_dec=g_term_dec,
                    roic_dec=dcf_roic_in,
                    effective_tax_rate=eff_tax_rate,
                    marginal_tax_rate=marg_tax_rate,
                    nol_b=_opt_float(kb.get("nol_b")) or 0.0,
                    cash_b=cash_v,
                    cross_holdings_mv_b=_opt_float(kb.get("cross_holdings_mv_b")) or 0.0,
                    debt_mv_b=debt_mv_b,
                    pv_leases_b=float(lease_cap_info.get("pv_leases_b") or 0.0),
                    underfunded_pension_b=_opt_float(kb.get("underfunded_pension_b")) or 0.0,
                    minority_interest_book_b=min_int_book_b,
                    sector_median_pbv=pbv_sector_median,
                    esop_options_b=esop_opt_b,
                    esop_strike_px=esop_strike_px if esop_strike_px is not None else px * 0.75,
                    diluted_shares_b=diluted_shares_b,
                    basic_shares_mrq_b=basic_shares_mrq_b,
                    preferred_stock_mv_b=_opt_float(kb.get("preferred_stock_mv_b")) or 0.0,
                    granted_rsus_b=rsus_b,
                    p_distress=float(kd_info["p_distress"]),
                    margin_of_safety_pct=dyn_mos_pct,
                    is_bank=is_financial,
                    moat_tier=moat_tier_val,
                    interest_coverage_x=_opt_float(kb.get("interest_coverage_x")),
                    synthetic_rating=str(kd_info.get("synthetic_rating") or ""),
                    altman_z_double_prime=_opt_float(altman_info.get("z_double_prime")),
                )

                base_fcf_for_apv = fcf_v if fcf_v is not None else dcf_fcff_in
                fcff_sched = [float(base_fcf_for_apv) * ((1.0 + g_base) ** yr) for yr in range(1, 6)]
                debt_sched = [debt_mv_b * (0.95 ** yr) for yr in range(1, 6)]
                apv_info = compute_apv_valuation(
                    fcff_schedule_b=fcff_sched,
                    terminal_fcff_b=fcff_sched[-1] if fcff_sched else float(base_fcf_for_apv),
                    ke_unlevered_dec=ke,
                    g_stable_dec=min(self.rf, g_term_dec),
                    debt_schedule_b=debt_sched,
                    kd_pre_tax_dec=kd_pre_dec,
                    marginal_tax_rate=marg_tax_rate,
                    p_distress=float(kd_info["p_distress"]),
                )

                dcf_conservador: Optional[float] = float(dcf_v2["dcf_conservador_usd"])
                dcf_base: Optional[float] = float(dcf_v2["dcf_base_usd"])
                dcf_otimista: Optional[float] = float(dcf_v2["dcf_otimista_usd"])
                dcf_range_mean: Optional[float] = float(dcf_v2["dcf_range_mean_usd"])
                dcf_fair_mos10: Optional[float] = float(dcf_v2["dcf_fair_mos10_usd"])
                dcf_fair_dyn_mos: Optional[float] = float(dcf_v2["dcf_fair_dynamic_mos_usd"])
                dcf_upside_pct: Optional[float] = round(((dcf_fair_mos10 / px) - 1.0) * 100.0, 1)
                dcf_note = (
                    "V2 HIGH-GROWTH RULE: Use Reverse DCF + TAM Sanity Check + Enterprise PEGY EV/EBIT (zero valuation pruning; exit on Narrative Break only)"
                    if kb["sector_vertical"] == "TECH_HIGH_GROWTH"
                    else (
                        "V2 BANKING RULE: Prioritizes Excess Return Model, Regulatory FCFE (@Ke), P/TBV vs ROE & Financial PEGY (EV/EBITDA vetoed)"
                        if kb["sector_vertical"] == "FINANCIAL_BANK"
                        else (
                            f"V2 CYCLICAL RULE: 5–10y Mid-Cycle Normalized DCF w/ 4 Gordon Guardrails (g_stable <= {dcf_v2['rf_cap_pct']:.2f}% rf, Dynamic MoS {dyn_mos_pct:.0f}%)"
                            if is_cyclical
                            else f"V2 Autonomous DCF w/ 4 Gordon Guardrails (g_stable <= {dcf_v2['rf_cap_pct']:.2f}% rf, ROIC > WACC, Dynamic MoS {dyn_mos_pct:.0f}%)"
                        )
                    )
                )
            else:
                dcf_conservador = None
                dcf_base = None
                dcf_otimista = None
                dcf_range_mean = None
                dcf_fair_mos10 = None
                dcf_fair_dyn_mos = None
                dcf_upside_pct = None
                dcf_note = "N/A (ETF Instrument)" if is_etf else "N/A (Insufficient audited fundamentals or risk-free rate for DCF)"

            # 2) Reverse DCF (Paired Implied Growth using Autonomous Ke/WACC, Zero Beta)
            shares_b = diluted_shares_b
            g_impl_pct: Optional[float] = None
            g_fund_pct: Optional[float] = cons_g_pct
            g_fund_sustainable: Optional[float] = None
            g_spread_pp: Optional[float] = None
            g_ratio: Optional[float] = None
            ret_rate = _opt_float(kb.get("retention_rate"))

            if (
                not is_etf
                and px is not None and px > 0
                and fcf_v is not None
                and shares_b is not None and shares_b > 0
                and wacc_dec is not None
                and g_term_dec is not None
            ):
                fcf_per_share = fcf_v / shares_b
                if fcf_per_share > 0:
                    raw_net_cash_ps = ((mcap_b - ev_b) / shares_b) if (not is_bank and mcap_b is not None and ev_b is not None) else 0.0
                    net_cash_per_share = max(-px * 0.25, min(px * 0.25, raw_net_cash_ps))

                    def _calc_rev_dcf_px(g_5y: float) -> float:
                        pv = 0.0
                        cf = fcf_per_share
                        for yr in range(1, 6):
                            cf *= (1.0 + g_5y)
                            pv += cf / ((1.0 + wacc_dec) ** yr)
                        for yr in range(6, 11):
                            g_fade = g_5y - ((g_5y - g_term_dec) * ((yr - 5) / 5.0))
                            cf *= (1.0 + g_fade)
                            pv += cf / ((1.0 + wacc_dec) ** yr)
                        tv = (cf * (1.0 + g_term_dec)) / max(0.025, (wacc_dec - g_term_dec))
                        pv_tv = tv / ((1.0 + wacc_dec) ** 10)
                        return max(1.0, pv + pv_tv + net_cash_per_share)

                    low_g, high_g = -0.05, 0.45
                    for _ in range(32):
                        mid_g = (low_g + high_g) / 2.0
                        if _calc_rev_dcf_px(mid_g) < px:
                            low_g = mid_g
                        else:
                            high_g = mid_g
                    g_impl_pct = round(((low_g + high_g) / 2.0) * 100.0, 2)

            if g_fund_pct is not None and roic_pct is not None and ret_rate is not None:
                g_fund_sustainable = round(min(g_fund_pct, (roic_pct * ret_rate) * 0.65 + g_fund_pct * 0.35), 2)
            if g_fund_pct is not None and g_impl_pct is not None:
                g_spread_pp = round(g_fund_pct - g_impl_pct, 2)
                g_ratio = round(g_impl_pct / g_fund_pct, 2) if g_fund_pct > 0 else None

            if not is_etf and rev_est_b is not None and g_impl_pct is not None:
                tam_sanity = compute_high_growth_tam_sanity_check(
                    revenue_b=rev_est_b,
                    g_impl_pct=g_impl_pct,
                    tam_b=v2_meta.get("tam_b"),
                    sales_to_capital_ratio=float(sec_medians["sales_to_capital_median"]),
                )
            else:
                tam_sanity = {
                    "implied_10y_market_share_pct": None,
                    "tam_sanity_status": "N/A (ETF)" if is_etf else "TAM N/A — Revenue or Implied Growth Unavailable",
                }

            # 3) Mandatory FCF Yield > rf_t & Owner Earnings Yield (Munger)
            if not is_etf and net_inc_v is not None and da_v is not None and maint_capex_v is not None:
                owner_earnings_b: Optional[float] = round(
                    net_inc_v + da_v - maint_capex_v + float(ncwc_info.get("delta_ncwc_growth_b") or 0.0), 2
                )
            else:
                owner_earnings_b = None

            owner_earnings_yield_pct: Optional[float] = (
                round((owner_earnings_b / mcap_b) * 100.0, 2)
                if (owner_earnings_b is not None and mcap_b is not None and mcap_b > 0)
                else None
            )
            fcf_yield_mcap_pct: Optional[float] = (
                round((fcf_v / mcap_b) * 100.0, 2)
                if (not is_etf and fcf_v is not None and mcap_b is not None and mcap_b > 0)
                else None
            )
            fcff_yield_ev_pct: Optional[float] = (
                fcf_yield_mcap_pct
                if is_bank
                else (
                    round((fcf_v / ev_b) * 100.0, 2)
                    if (not is_etf and fcf_v is not None and ev_b is not None and ev_b > 0)
                    else fcf_yield_mcap_pct
                )
            )

            if is_etf:
                fcf_yield_gt_rf: Optional[bool] = None
                oe_gt_rf: Optional[bool] = None
                oe_vs_rf_spread: Optional[float] = None
                oe_verdict = "N/A (ETF Instrument)"
                oe_vs_rf_verdict = "N/A (ETF Instrument)"
            else:
                fcf_yield_gt_rf = (
                    (max(fcf_yield_mcap_pct, fcff_yield_ev_pct) > self.rf_pct)
                    if (fcf_yield_mcap_pct is not None and fcff_yield_ev_pct is not None and self.rf_pct is not None)
                    else None
                )
                oe_gt_rf = (
                    (owner_earnings_yield_pct > self.rf_pct)
                    if (owner_earnings_yield_pct is not None and self.rf_pct is not None)
                    else None
                )
                oe_vs_rf_spread = (
                    round(owner_earnings_yield_pct - self.rf_pct, 2)
                    if (owner_earnings_yield_pct is not None and self.rf_pct is not None)
                    else None
                )
                if self.rf_pct is None:
                    oe_verdict = "N/A (US 10Y Risk-Free Rate Unavailable)"
                    oe_vs_rf_verdict = "N/A (US 10Y Risk-Free Rate Unavailable)"
                elif fcf_yield_mcap_pct is None and owner_earnings_yield_pct is None:
                    oe_verdict = "N/A (FCF & Owner Earnings Unavailable)"
                    oe_vs_rf_verdict = "N/A (Owner Earnings Unavailable)"
                else:
                    best_y = max(v for v in (fcf_yield_mcap_pct, owner_earnings_yield_pct) if v is not None)
                    if fcf_yield_gt_rf or oe_gt_rf:
                        oe_verdict = f"ABOVE RISK-FREE ({best_y:.2f}% > US10Y {self.rf_pct:.2f}%)"
                    else:
                        fcf_s = f"{fcf_yield_mcap_pct:.2f}%" if fcf_yield_mcap_pct is not None else "N/A"
                        oe_s = f"{owner_earnings_yield_pct:.2f}%" if owner_earnings_yield_pct is not None else "N/A"
                        oe_verdict = f"BELOW RISK-FREE (FCF {fcf_s} / OE {oe_s} < US10Y {self.rf_pct:.2f}%)"
                    if owner_earnings_yield_pct is None:
                        oe_vs_rf_verdict = "N/A (Owner Earnings Unavailable)"
                    elif oe_gt_rf:
                        oe_vs_rf_verdict = f"ABOVE RISK-FREE ({owner_earnings_yield_pct:.2f}% > US10Y {self.rf_pct:.2f}%)"
                    else:
                        oe_vs_rf_verdict = f"BELOW RISK-FREE ({owner_earnings_yield_pct:.2f}% < US10Y {self.rf_pct:.2f}% — Return anchored in Growth)"

            # 4) Relative Multiples vs. SECTOR MEDIAN
            live_pe = _opt_float(live_d.get("pe_curr"))
            kb_pe = _opt_float(kb.get("pe_curr"))
            pe_curr: Optional[float] = round(live_pe, 1) if live_pe is not None else (round(kb_pe * scale, 1) if kb_pe is not None else None)

            live_pe_ntm = _opt_float(live_d.get("pe_ntm"))
            kb_pe_ntm = _opt_float(kb.get("pe_ntm"))
            pe_ntm: Optional[float] = round(live_pe_ntm, 1) if live_pe_ntm is not None else (round(kb_pe_ntm * scale, 1) if kb_pe_ntm is not None else None)

            eps_curr: Optional[float] = None
            if px is not None and pe_curr is not None and pe_curr > 0:
                eps_curr = px / pe_curr
            elif anti_sbc_info.get("diluted_eps") is not None and float(anti_sbc_info["diluted_eps"]) > 0:
                eps_curr = float(anti_sbc_info["diluted_eps"])
            pe_implied_dcf: Optional[float] = round(dcf_fair_mos10 / eps_curr, 1) if (dcf_fair_mos10 is not None and eps_curr is not None and eps_curr > 0) else None

            if is_bank or is_etf:
                ev_ebitda_curr: Optional[float] = None
            else:
                live_ev_eb = _opt_float(live_d.get("ev_ebitda_curr"))
                kb_ev_eb = _opt_float(kb.get("ev_ebitda_curr"))
                ev_ebitda_curr = round(live_ev_eb, 1) if live_ev_eb is not None else (round(kb_ev_eb * scale, 1) if kb_ev_eb is not None else None)

            live_pb = _opt_float(live_d.get("pb_curr"))
            kb_pb = _opt_float(kb.get("pb_curr"))
            kb_ptbv = _opt_float(kb.get("ptbv_curr"))
            if live_pb is not None:
                pb_curr: Optional[float] = round(live_pb, 2)
                ptbv_ratio = (kb_ptbv / kb_pb) if (kb_pb is not None and kb_pb > 0 and kb_ptbv is not None) else 1.05
                ptbv_curr: Optional[float] = round(pb_curr * ptbv_ratio, 2)
            elif kb_pb is not None:
                pb_curr = round(kb_pb * scale, 2)
                ptbv_curr = round(kb_ptbv * scale, 2) if kb_ptbv is not None else pb_curr
            else:
                pb_curr = None
                ptbv_curr = None

            # Banking V2 Models (Excess Return & Regulatory FCFE)
            bank_models: Dict[str, Any] = {}
            eps_g_ntm = _opt_float(kb.get("eps_growth_ntm_pct"))
            if is_bank and mcap_b is not None and mcap_b > 0 and net_inc_v is not None and roic_pct is not None and ke_pct is not None and self.rf_pct is not None and shares_b is not None and shares_b > 0:
                eq_bk_b = round(mcap_b / pb_curr, 2) if (pb_curr is not None and pb_curr > 0) else max(1.0, round(net_inc_v / max(0.08, roic_pct / 100.0), 2))
                tbv_bk_b = round(mcap_b / ptbv_curr, 2) if (ptbv_curr is not None and ptbv_curr > 0) else round(eq_bk_b * 0.85, 2)
                bank_models = compute_bank_excess_return_and_fcfe(
                    tbv_b=tbv_bk_b,
                    equity_book_b=eq_bk_b,
                    net_income_b=net_inc_v,
                    roe_pct=roic_pct,
                    ke_pct=ke_pct,
                    rf_pct=self.rf_pct,
                    asset_growth_pct=(eps_g_ntm if eps_g_ntm is not None else 7.0) * 0.65,
                    shares_b=shares_b,
                )

            # 5) EVA + 3 Short-Term Gaming Alerts
            eva_info: Dict[str, Any] = {}
            if not is_etf and roic_pct is not None and wacc_pct is not None and (econ_ic_b is not None or (is_bank and mcap_b is not None and pb_curr is not None and pb_curr > 0)):
                eq_book_for_eva = round(mcap_b / pb_curr, 2) if (is_bank and mcap_b is not None and pb_curr is not None and pb_curr > 0) else float(econ_ic_b or 0.0)
                if (is_bank and net_inc_v is not None and eq_book_for_eva > 0) or (not is_bank and econ_nopat_b is not None and econ_ic_b is not None and capex_tot_b is not None and da_v is not None):
                    eva_info = evaluate_eva_and_gaming_alerts(
                        nopat_b=float(econ_nopat_b or 0.0),
                        invested_capital_b=float(econ_ic_b or eq_book_for_eva),
                        roic_pct=roic_pct,
                        wacc_pct=wacc_pct,
                        capex_b=float(capex_tot_b or 0.0),
                        da_b=float(da_v or 1.0),
                        rd_to_sales_pct=_opt_float(kb.get("rd_to_sales_pct")) or 0.0,
                        dupont_leverage_x=dp_l if dp_l is not None else 1.5,
                        goodwill_b=_opt_float(kb.get("goodwill_b")) or 0.0,
                        is_bank=is_bank,
                        net_income_b=float(net_inc_v or 0.0),
                        equity_book_b=eq_book_for_eva,
                    )
            invested_cap_b = _opt_float(eva_info.get("invested_capital_b"))
            eva_usd_b = _opt_float(eva_info.get("eva_usd_b"))
            eva_pct_ic = _opt_float(eva_info.get("eva_pct_of_ic"))

            # 6) PEG & PEGY Ratios + Companion Guards
            div_y = _opt_float(kb.get("div_yield_pct"))
            bb_y = _opt_float(kb.get("buyback_yield_pct"))
            total_growth_plus_yield = (
                max(2.0, eps_g_ntm + (div_y or 0.0) + (bb_y or 0.0))
                if eps_g_ntm is not None
                else None
            )

            pegy_financeiro: Optional[float] = (
                round(pe_ntm / max(2.0, eps_g_ntm + (div_y or 0.0)), 2)
                if (pe_ntm is not None and eps_g_ntm is not None)
                else None
            )
            mcap_scale = (mcap_b / kb_mcap) if (mcap_b is not None and kb_mcap is not None and kb_mcap > 0) else scale

            kb_ev_ebit_ntm = _opt_float(kb.get("ev_ebit_ntm"))
            ev_ebit_ntm_val: Optional[float] = round(kb_ev_ebit_ntm * mcap_scale, 1) if kb_ev_ebit_ntm is not None else None
            if live_d.get("ev_b") and live_d.get("ebit_b") and ev_b is not None and ebit_v is not None and not is_bank and not is_etf:
                live_ebit_ntm = ebit_v * (1.0 + (cons_g_pct or 0.0) / 100.0)
                if live_ebit_ntm > 0:
                    ratio_eb = ev_b / live_ebit_ntm
                    if 4.0 <= ratio_eb <= 130.0:
                        ev_ebit_ntm_val = round(ratio_eb, 1)

            kb_ev_fcf_ntm = _opt_float(kb.get("ev_fcf_ntm"))
            ev_fcf_ntm_val: Optional[float] = round(kb_ev_fcf_ntm * mcap_scale, 1) if kb_ev_fcf_ntm is not None else None
            if live_d.get("ev_b") and live_d.get("fcf_b") and ev_b is not None and fcf_v is not None and not is_bank and not is_etf:
                live_fcf_ntm = fcf_v * (1.0 + (cons_g_pct or 0.0) / 100.0)
                if live_fcf_ntm > 0:
                    ratio_fcf = ev_b / live_fcf_ntm
                    if 4.0 <= ratio_fcf <= 140.0:
                        ev_fcf_ntm_val = round(ratio_fcf, 1)

            ent_pegy_ebit: Optional[float] = (
                round(ev_ebit_ntm_val / total_growth_plus_yield, 2)
                if (ev_ebit_ntm_val is not None and total_growth_plus_yield is not None)
                else None
            )
            ent_pegy_fcf: Optional[float] = (
                round(ev_fcf_ntm_val / total_growth_plus_yield, 2)
                if (ev_fcf_ntm_val is not None and total_growth_plus_yield is not None)
                else None
            )

            # V4 Consistent PEGY (S2.3-02): eliminates mixed EV/FCF vs equity yield mismatch
            consistent_pegy_info: Dict[str, Any] = {}
            p_fcf_post_sbc_ntm_val: Optional[float] = None
            if not is_etf and mcap_b is not None and mcap_b > 0 and fcf_anti_sbc_final_b is not None and fcf_anti_sbc_final_b > 0:
                fcf_ntm_est = fcf_anti_sbc_final_b * (1.0 + max(-0.20, (cons_g_pct or 0.0) / 100.0))
                if fcf_ntm_est > 0:
                    p_fcf_post_sbc_ntm_val = round(mcap_b / fcf_ntm_est, 2)
            if not is_etf:
                consistent_pegy_info = compute_consistent_pegy(
                    sector_vertical=kb["sector_vertical"],
                    ev_ebit_ntm=ev_ebit_ntm_val,
                    g_ebit_pct=cons_g_pct,
                    p_fcf_post_sbc_ntm=p_fcf_post_sbc_ntm_val,
                    g_fcf_agg_pct=cons_g_pct,
                    pe_ntm=pe_ntm,
                    g_ni_pct=eps_g_ntm,
                    div_yield_pct=div_y or 0.0,
                    net_buyback_yield_pct=bb_y or 0.0,  # Negative dilution preserved!
                )
            consistent_pegy_val = _opt_float(consistent_pegy_info.get("value"))

            # Cyclicals V4: compare multiple against OWN 10Y/5Y historical median, never synchronized sector median
            pe_hist_own = _opt_float(kb.get("pe_10y_median")) or _opt_float(kb.get("pe_5y_avg"))
            cyclical_vs_own_hist_ratio_x: Optional[float] = (
                round(pe_curr / pe_hist_own, 2)
                if (is_cyclical and pe_curr is not None and pe_hist_own is not None and pe_hist_own > 0)
                else None
            )

            if is_etf:
                primary_pegy_val: Optional[float] = None
                primary_pegy_label = "N/A (ETF Index/Sector Vehicle)"
                primary_pegy_status = "N/A (Evaluated via V4 ETF Structural Audit & Macro Regime)"
            elif consistent_pegy_val is not None:
                primary_pegy_val = consistent_pegy_val
                ptype = str(consistent_pegy_info.get("variant") or "Consistent PEGY")
                primary_pegy_label = f"{ptype}: {consistent_pegy_val:.2f}x"
                primary_pegy_status = str(consistent_pegy_info.get("status") or "N/A")
            elif is_financial:
                primary_pegy_val = pegy_financeiro
                primary_pegy_label = f"Financial PEGY (NTM P/E ÷ [g_NI + DY]): {pegy_financeiro:.2f}x" if pegy_financeiro is not None else "Financial PEGY: N/A"
                primary_pegy_status = (
                    "N/A (Missing NTM P/E or Growth)"
                    if pegy_financeiro is None
                    else ("Optimal (0 to 1.0x — Financial)" if pegy_financeiro <= 1.0 else ("Ok (1.0 to 1.5x — Financial)" if pegy_financeiro <= 1.5 else "Expensive (> 1.5x — Financial)"))
                )
            elif kb["sector_vertical"] in ("TECH_HIGH_GROWTH", "RETAIL"):
                primary_pegy_val = ent_pegy_ebit
                primary_pegy_label = f"Firm EBIT-PEG (EV/EBIT_adj,NTM ÷ g_EBIT): {ent_pegy_ebit:.2f}x" if ent_pegy_ebit is not None else "Firm EBIT-PEG: N/A"
                primary_pegy_status = (
                    "N/A (Missing EV/EBIT or Growth)"
                    if ent_pegy_ebit is None
                    else ("Gold Band (0 to 1.2x — High-Growth)" if ent_pegy_ebit <= 1.2 else ("Neutral (1.2 to 1.6x)" if ent_pegy_ebit <= 1.6 else "Stretched (> 1.6x)"))
                )
            else:
                primary_pegy_val = ent_pegy_fcf
                primary_pegy_label = f"Equity FCF-PEGY (P/FCF_post-SBC,NTM ÷ [g_FCF + DY + Net_BBK]): {ent_pegy_fcf:.2f}x" if ent_pegy_fcf is not None else "Equity FCF-PEGY: N/A"
                primary_pegy_status = (
                    "N/A (Missing P/FCF or Growth)"
                    if ent_pegy_fcf is None
                    else ("Gold Band (0 to 1.2x — Cash Cow)" if ent_pegy_fcf <= 1.2 else ("Neutral (1.2 to 1.4x — Cash Cow)" if ent_pegy_fcf <= 1.4 else "Prune Band (> 1.4x — Cash Cow)"))
                )

            roe_for_companion = roic_pct if is_bank else roe_dupont_pct
            if not is_etf and pb_curr is not None and roe_for_companion is not None and ke_pct is not None and primary_pegy_val is not None:
                companion_guards = evaluate_companion_variable_guards(
                    pb_curr=pb_curr,
                    roe_pct=roe_for_companion,
                    ke_pct=ke_pct,
                    pegy_val=primary_pegy_val,
                    sector_vertical=kb["sector_vertical"],
                )
            else:
                companion_guards = {
                    "pb_under_1": None,
                    "pb_under_1_buy_enabled": False,
                    "pb_companion_status": "N/A (ETF)" if is_etf else "N/A (Missing P/B, ROE, Ke, or PEGY)",
                    "pegy_risk_alert": False,
                    "pegy_risk_message": "N/A (ETF)" if is_etf else "N/A (Companion variables incomplete)",
                }

            target_pegy_gold = 1.00 if is_bank else 1.20
            pegy_gold_fair_price: Optional[float] = None
            if not is_etf and px is not None and px > 0 and primary_pegy_val is not None:
                if is_bank or mcap_b is None or mcap_b <= 0 or ev_b is None or ev_b <= 0:
                    pegy_gold_fair_price = round(px * (target_pegy_gold / max(0.3, primary_pegy_val)), 2)
                else:
                    target_ev_b = ev_b * (target_pegy_gold / max(0.3, primary_pegy_val))
                    net_debt_b = ev_b - mcap_b
                    target_mcap_b = max(mcap_b * 0.20, target_ev_b - net_debt_b)
                    pegy_gold_fair_price = round(px * (target_mcap_b / mcap_b), 2)

            # 7) Greenblatt's Magic Formula (ROIC + Earnings Yield EBIT/EV)
            earnings_yield_ebit_ev_pct: Optional[float] = (
                round((ebit_v / ev_b) * 100.0, 2)
                if (not is_etf and ebit_v is not None and ev_b is not None and ev_b > 0)
                else None
            )
            magic_combined_score: Optional[float] = (
                round(roic_pct * 0.55 + earnings_yield_ebit_ev_pct * 2.5, 1)
                if (roic_pct is not None and earnings_yield_ebit_ev_pct is not None)
                else None
            )
            icov_v_sol = _opt_float(kb.get("interest_coverage_x"))
            if is_etf:
                solvency_caution_flag = "N/A (ETF Instrument)"
            elif icov_v_sol is None:
                solvency_caution_flag = "N/A (Interest Coverage Unavailable)"
            elif icov_v_sol >= 3.0:
                solvency_caution_flag = "Pristine Solvency (Interest Coverage & Liquidity)"
            else:
                solvency_caution_flag = "CAUTION: Check Structural Debt Risk"

            # 8) SOTP V2 (Corporate Overhead PV Deduction + Passive DCF vs Activist Multiples + Optional 12% Discount)
            if not is_bank and _is_num(kb_raw.get("ebit_b")) and float(kb_raw["ebit_b"]) > 0 and ebit_v is not None and ebit_v > 0:
                sotp_fund_scale = max(0.70, min(1.60, float(ebit_v) / float(kb_raw["ebit_b"])))
            elif is_bank and _is_num(kb_raw.get("net_income_b")) and float(kb_raw["net_income_b"]) > 0 and net_inc_v is not None and net_inc_v > 0:
                sotp_fund_scale = max(0.70, min(1.60, float(net_inc_v) / float(kb_raw["net_income_b"])))
            else:
                sotp_fund_scale = 1.0
            for seg in kb["sotp_segments"]:
                if _is_num(seg.get("segment_val_per_share")):
                    seg["segment_val_per_share"] = round(float(seg["segment_val_per_share"]) * sotp_fund_scale, 2)

            corp_overhead_b = float(v2_meta.get("overhead_b") or 0.0)
            if not is_etf and kb["sotp_segments"] and wacc_dec is not None and shares_b is not None and shares_b > 0:
                sotp_v2 = compute_sotp_v2(
                    segments=kb["sotp_segments"],
                    corporate_overhead_annual_b=corp_overhead_b,
                    wacc_dec=wacc_dec,
                    marginal_tax_rate=marg_tax_rate,
                    shares_b=shares_b,
                    apply_conglomerate_discount=self.apply_conglomerate_discount,
                    dcf_intrinsic_base_usd=dcf_base,
                )
                sotp_fair_price: Optional[float] = float(sotp_v2["sotp_fair_price_usd"])
                sotp_upside_pct: Optional[float] = round(((sotp_fair_price / px) - 1.0) * 100.0, 1) if (px is not None and px > 0) else None
            else:
                sotp_v2 = {}
                sotp_fair_price = None
                sotp_upside_pct = None

            gm_series = [float(v) for v in (kb.get("gm_5y_series") or []) if _is_num(v)]
            gm_5y_delta = round(gm_series[-1] - gm_series[0], 1) if len(gm_series) >= 2 else 0.0
            fv_candidates = [v for v in (dcf_fair_dyn_mos, sotp_fair_price, pegy_gold_fair_price) if v is not None]
            if not is_etf and px is not None and px > 0 and fv_candidates and roic_gt_wacc is not None and fco_v is not None:
                qual_flags = build_qualitative_governance_flags(
                    current_price=px,
                    intrinsic_fair_value=max(fv_candidates),
                    buyback_yield_pct=float(bb_y or 0.0),
                    net_share_dilution_pct=max(0.0, -float(bb_y or 0.0)),
                    acquisitions_cash_b=acq_cash_b,
                    fco_b=fco_v,
                    debt_to_ebitda=d_ebitda_v if d_ebitda_v is not None else 0.0,
                    moat_type=str(kb.get("moat_type") or ""),
                    gm_5y_delta_pp=gm_5y_delta,
                    roic_gt_wacc=roic_gt_wacc,
                    sector_vertical=kb["sector_vertical"],
                )
            else:
                qual_flags = {
                    "buyback_value_flag": "N/A (Unavailable)",
                    "seo_dilution_flag": "N/A (Unavailable)",
                    "ma_7_sins_checklist": [],
                    "real_options_exclusivity_flag": "N/A (Unavailable)",
                    "test_3p_status": "N/A (Unavailable)",
                    "narrative_status": "N/A (Unavailable)",
                    "compounder_exit_rule": (
                        "Exit ONLY on Narrative Break / Moat Loss (0% Valuation Pruning)"
                        if kb["sector_vertical"] == "TECH_HIGH_GROWTH"
                        else "N/A (ETF)" if is_etf else "50% Trim above Sector Median Trigger or Narrative Break"
                    ),
                }

            mult_scope_check = validate_multiple_consistency("EV/EBITDA")
            beta_val = _opt_float(kb.get("beta"))

            valuation_methods = {
                # 1. Autonomous DCF V2 (No Beta in Ke/WACC)
                "wacc_capm_pct": wacc_pct,
                "wacc_mode": wacc_info.get("wacc_mode", self.wacc_mode),
                "wacc_formula_mode": wacc_info.get("wacc_formula_mode", "N/A"),
                "wacc_short_tag": wacc_info.get("wacc_short_tag", "N/A"),
                "wacc_policy_requested": wacc_info.get("wacc_policy_requested", self.wacc_mode.upper()),
                "wacc_selection_rationale": wacc_info.get("wacc_selection_rationale", "N/A"),
                "apv_preferred_by_wacc_policy": bool(wacc_info.get("apv_preferred_by_wacc_policy", False)),
                "cost_of_equity_pct": round(ke * 100.0, 2) if ke is not None else None,
                "ke_base_pct": ke_info.get("ke_base_pct"),
                "ke_local_pct": ke_info.get("ke_local_pct"),
                "hurdle_mode_used": ke_info.get("hurdle_mode_used", "N/A"),
                "ke_uses_beta": False,
                "country_code": country_code,
                "em_lambda": em_lambda,
                "marginal_tax_rate_pct": round(marg_tax_rate * 100.0, 1),
                "crp_full_pct": ke_info.get("crp_full_pct"),
                "crp_applied_pct": ke_info.get("crp_applied_pct"),
                "crp_vol_ratio": ke_info.get("vol_ratio_eq_to_bond"),
                "synthetic_rating": kd_info.get("synthetic_rating") if kd_info else "N/A",
                "kd_pre_tax_pct": kd_info.get("kd_pre_tax_pct") if kd_info else None,
                "kd_after_tax_pct": kd_info.get("kd_after_tax_pct") if kd_info else None,
                "credit_spread_pct": kd_info.get("credit_spread_pct") if kd_info else None,
                "p_distress_pct": round(float(kd_info["p_distress"]) * 100.0, 1) if kd_info else None,
                "wacc_equity_weight_pct": wacc_info.get("equity_weight_pct"),
                "wacc_debt_weight_pct": wacc_info.get("debt_weight_pct"),
                "apv_firm_value_b": apv_info.get("apv_firm_value_b"),
                "apv_tax_shields_b": apv_info.get("pv_tax_shields_b"),
                "apv_recommended": bool(apv_info.get("apv_recommended") or wacc_info.get("apv_preferred_by_wacc_policy")),
                "beta": round(beta_val, 2) if beta_val is not None else None,  # Stored purely for Portfolio/Risk telemetry, NEVER used in Ke
                "dcf_conservador_usd": dcf_conservador,
                "dcf_base_usd": dcf_base,
                "dcf_otimista_usd": dcf_otimista,
                "dcf_range_mean_usd": dcf_range_mean,
                "dcf_fair_mos10_usd": dcf_fair_mos10,
                "dcf_fair_dynamic_mos_usd": dcf_fair_dyn_mos,
                "dynamic_mos_pct": dyn_mos_pct,
                "dcf_upside_pct": dcf_upside_pct,
                "dcf_g_stable_pct": dcf_v2.get("g_stable_pct"),
                "dcf_mid_cycle_normalized": is_cyclical,
                "yf_consensus": yf_cons if isinstance(yf_cons, dict) else {},
                "dcf_terminal_reinvest_pct": dcf_v2.get("terminal_reinvestment_rate_pct"),
                "dcf_cash_disc_pct": dcf_v2.get("cash_governance_discount_pct"),
                "dcf_esop_bs_b": dcf_v2.get("esop_bs_value_b"),
                "dcf_bridge_equity_base_b": dcf_v2.get("equity_value_base_b"),
                "dcf_sensitivity_g_cols": dcf_v2.get("sensitivity_g_cols", []),
                "dcf_sensitivity_matrix": dcf_v2.get("sensitivity_matrix", []),
                "dcf_sensitivity_wacc_rows": dcf_v2.get("sensitivity_wacc_rows", []),
                "dcf_sensitivity_wacc_x_g": dcf_v2.get("sensitivity_wacc_x_g", []),
                "dcf_roic_fades_to_wacc": dcf_v2.get("roic_fades_to_wacc"),
                "dcf_g_gdp_cap_pct": dcf_v2.get("g_gdp_cap_pct"),
                "dcf_nol_80pct_cap_applied": dcf_v2.get("nol_80pct_cap_applied"),
                "dcf_bridge_uses_basic_plus_rsu": dcf_v2.get("bridge_uses_basic_plus_rsu", True),
                "dcf_distress_triggered": dcf_v2.get("distress_triggered"),
                "dcf_methodological_note": dcf_note,
                # Bank V2 Intrinsic Models
                "bank_excess_return_fair_px": bank_models.get("excess_return_fair_px"),
                "bank_fcfe_ddm_fair_px": bank_models.get("fcfe_ddm_fair_px"),
                "bank_regulatory_fcfe_b": bank_models.get("regulatory_fcfe_b"),
                # 2. Paired Reverse DCF + TAM Sanity Check
                "reverse_dcf_g_impl_pct": g_impl_pct,
                "hist_fcf_cagr_3y_pct": (kb["cagrs"].get("FCF") or {}).get("3y"),
                "hist_fcf_cagr_5y_pct": (kb["cagrs"].get("FCF") or {}).get("5y"),
                "hist_eps_cagr_3y_pct": (kb["cagrs"].get("EPS") or {}).get("3y"),
                "hist_eps_cagr_5y_pct": (kb["cagrs"].get("EPS") or {}).get("5y"),
                "g_fund_projected_pct": g_fund_pct,
                "g_fund_sustainable_roic_rr_pct": g_fund_sustainable,
                "reverse_dcf_spread_pp": g_spread_pp,
                "reverse_dcf_ratio_impl_to_fund": g_ratio,
                "tam_10y_implied_share_pct": tam_sanity.get("implied_10y_market_share_pct"),
                "tam_sanity_status": tam_sanity["tam_sanity_status"],
                "reverse_dcf_verdict": (
                    "N/A (Missing Implied or Fundamental Growth)"
                    if (g_impl_pct is None or g_fund_pct is None)
                    else (
                        f"POSITIVE ASYMMETRY (g_impl {g_impl_pct:.1f}% <= g_fund {g_fund_pct:.1f}%)"
                        if g_impl_pct <= g_fund_pct
                        else f"ELEVATED HURDLE (g_impl {g_impl_pct:.1f}% > g_fund {g_fund_pct:.1f}%)"
                    )
                ),
                # 3. FCF Yield > rf & Owner Earnings Yield (Munger)
                "owner_earnings_b": owner_earnings_b,
                "owner_earnings_yield_pct": owner_earnings_yield_pct,
                "fcf_yield_pct": fcf_yield_mcap_pct,
                "fcff_to_ev_yield_pct": fcff_yield_ev_pct,
                "fcf_yield_gt_rf": fcf_yield_gt_rf,
                "risk_free_us10y_pct": round(self.rf_pct, 2) if self.rf_pct is not None else None,
                "oe_vs_rf_spread_pp": oe_vs_rf_spread,
                "oe_gt_rf": oe_gt_rf,
                "oe_verdict": oe_verdict,
                "oe_vs_rf_verdict": oe_vs_rf_verdict,
                # 4. Relative Multiples vs. SECTOR MEDIAN
                "pe_current": pe_curr,
                "pe_ntm": pe_ntm,
                "pe_sector_median": pe_sector_median,
                "pe_sector_avg": pe_sector_median,
                "pe_5y_hist_avg": _opt_float(kb.get("pe_5y_avg")),
                "pe_5y_avg": _opt_float(kb.get("pe_5y_avg")),
                "pe_10y_own_median": pe_hist_own,
                "cyclical_vs_own_hist_ratio_x": cyclical_vs_own_hist_ratio_x,
                "pe_implied_dcf": pe_implied_dcf,
                "cyclical_pe_warning": "CYCLICAL RULE: Compare cyclical multiples against the company's OWN 10-year / mid-cycle historical median (never synchronized sector median). Low multiples often signal peak earnings.",
                "ev_ebitda_current": ev_ebitda_curr,
                "ev_ebitda_sector_median": ev_ebitda_sector_median,
                "ev_ebitda_sector_avg": ev_ebitda_sector_median,
                "pb_current": pb_curr,
                "ptbv_current": ptbv_curr,
                "pb_under_1_buy_enabled": companion_guards["pb_under_1_buy_enabled"],
                "pb_companion_status": companion_guards["pb_companion_status"],
                "pb_structural_ref": "P/B < 1.0x enables buy ONLY if ROE > Ke; otherwise signals Value Trap / Banking Veto",
                "multiple_scope_valid": mult_scope_check["valid"],
                # 5. EVA & Short-Term Gaming Guards
                "invested_capital_b": invested_cap_b,
                "eva_usd_b": eva_usd_b,
                "eva_pct_of_ic": eva_pct_ic,
                "eva_gaming_alerts": eva_info.get("eva_gaming_alerts", []),
                "eva_gaming_status": eva_info.get("eva_gaming_status", "N/A"),
                # 6. PEG & PEGY Ratios + Companion Risk Alert
                "pegy_financeiro": pegy_financeiro,
                "pegy_financeiro_ref": "0 to 1.0 (Optimal) | 1.0 to 1.5 (Ok) | > 1.5 (Expensive)",
                "enterprise_pegy_ev_ebit": ent_pegy_ebit,
                "enterprise_pegy_ev_fcf": ent_pegy_fcf,
                "enterprise_pegy_ref": "0 to 1.2 (Gold) | 1.2 to 1.6 (Neutral) | > 1.6 (High Risk)",
                "consistent_pegy_type": consistent_pegy_info.get("variant"),
                "consistent_pegy_val": consistent_pegy_val,
                "consistent_pegy_formula": f"{consistent_pegy_info.get('variant') or 'PEGY'} (denom {consistent_pegy_info.get('denominator_pct')}%)",
                "consistent_pegy_status": consistent_pegy_info.get("status"),
                "consistent_pegy_dilution_penalty": consistent_pegy_info.get("dilution_penalty_applied"),
                "p_fcf_post_sbc_ntm": p_fcf_post_sbc_ntm_val,
                "primary_pegy_label": primary_pegy_label,
                "primary_pegy_status": primary_pegy_status,
                "pegy_risk_alert": companion_guards["pegy_risk_alert"],
                "pegy_risk_message": companion_guards["pegy_risk_message"],
                "pegy_gold_fair_price_usd": pegy_gold_fair_price,
                "eps_growth_ntm_pct": eps_g_ntm,
                "div_yield_pct": div_y,
                "buyback_yield_pct": bb_y,
                # 7. Greenblatt Magic Formula
                "earnings_yield_ebit_ev_pct": earnings_yield_ebit_ev_pct,
                "magic_combined_score": magic_combined_score,
                "magic_formula_combined_score": magic_combined_score,
                "magic_formula_rank": None,
                "magic_caution_flag": solvency_caution_flag,
                # 8. SOTP V2 (Overhead PV + Passive DCF vs Activist + Conglomerate Discount)
                "sotp_segments": kb["sotp_segments"],
                "sotp_corporate_overhead_pv_b": sotp_v2.get("corporate_overhead_pv_b"),
                "sotp_activist_multiples_usd": sotp_v2.get("sotp_activist_multiples_usd"),
                "sotp_passive_dcf_usd": sotp_v2.get("sotp_passive_dcf_usd"),
                "sotp_conglomerate_discount_pct": sotp_v2.get("conglomerate_discount_pct"),
                "sotp_fair_price_usd": sotp_fair_price,
                "sotp_upside_pct": sotp_upside_pct,
                "telemetry_source": telemetry_source,
            }

            # ==================================================================
            # 2.3 QUALITATIVE, STRATEGIC ANALYSIS & SECTORIAL LENSES
            # ==================================================================
            if is_etf:
                sector_lens = "US ETF LENS: Evaluated via Look-Through constituent decomposition, ER/TCO, TD/TE, 30d Median Spread (Rule 6c-11), HHI/Effective N, Structure (RIC vs UIT/ETN), and Harmonic P/E."
            elif kb["sector_vertical"] == "FINANCIAL_BANK":
                sector_lens = (
                    "BANKING LENS (Class 1/8): Excess Return Model TBV_adj + PV[(ROTCE − Ke) × TBV_adj], Regulatory FCFE (@Ke), "
                    "CET1 adjusted for AOCI/HTM (≥ 8.5–9.0%), NIM, Efficiency Ratio < 60%, LDR < 95%, and Financial PEGY. "
                    "VETO: EV/EBITDA, Sloan, Beneish, Altman Z'', and P/TBV_adj < 1.0x with ROTCE < Ke."
                )
            elif kb["sector_vertical"] == "INSURANCE":
                sector_lens = (
                    "INSURANCE LENS (Class 2/8): P/BV vs ROE, Float Economics, Combined Ratio (< 98% underwriting discipline), "
                    "Reserve Development, Investment Yield, and Financial PEGY. EV/EBITDA vetoed."
                )
            elif kb["sector_vertical"] == "BIOTECH_PHARMA":
                sector_lens = (
                    "BIOTECH & PHARMA LENS (Class 7/8): rNPV pipeline valuation, Patent Cliff / LOE schedule, "
                    "8–10y R&D capitalization (avoiding double-cap under IFRS IAS 38), and cash-runway discipline."
                )
            elif kb["sector_vertical"] == "UTILITIES_INFRA":
                sector_lens = (
                    "UTILITIES & INFRA LENS (Class 8/8): EV/RAB (Regulated Asset Base), FFO/Debt solvency floor, "
                    "allowed ROE vs Ke spread, Dividend Coverage, and inflation pass-through."
                )
            elif kb["sector_vertical"] == "FINANCIAL_TOLLBOOTH":
                sector_lens = (
                    "FINTECH & PAYMENT TOLLBOOTH LENS: Evaluated as Cash Cow Compounder (Zero credit-book risk). "
                    "Priority on Equity FCF-PEGY (P/FCF_post-SBC,NTM), Novy-Marx GP/A, ROIC > WACC, and Operating Margin."
                )
            elif kb["sector_vertical"] == "TECH_HIGH_GROWTH":
                sector_lens = (
                    "HIGH-GROWTH TECH & AI/SAAS LENS (Class 3/8): Firm EBIT-PEG (EV/EBIT_adj,NTM ÷ g_EBIT), "
                    "Paired Reverse DCF + TAM Sanity Check, Rule of 40/X, Magic Number ≥ 0.75x, GRR ≥ 85–90%, and SOTP. Exit on Narrative Break only (0% valuation pruning)."
                )
            elif kb["sector_vertical"] == "TECH_CASH_COW":
                sector_lens = (
                    "BIG TECH CASH COW LENS (Class 4/8): Equity FCF-PEGY (P/FCF_post-SBC,NTM ÷ [g_FCF + DY + Net_BBK] preserving dilution), "
                    "Owner Earnings Yield vs. US 10Y, Novy-Marx GP/A, Piotroski F-Score ≥ 6/9, and SOTP."
                )
            elif kb["sector_vertical"] == "RETAIL":
                sector_lens = (
                    "RETAIL & CONSUMER LENS (Class 5/8): Firm EBIT-PEG strictly paired with SSS (Same Store Sales), "
                    "organic foot-traffic growth, and lease-adjusted Net Debt / EBITDAR."
                )
            else:
                sector_lens = (
                    "INDUSTRIALS & CYCLICAL COMMODITIES LENS (Class 6/8): Inverse multiples vs OWN 10-year / mid-cycle historical median "
                    "(never synchronized sector median), Mid-Cycle DCF with 5 Gordon Guardrails, and balance-sheet survivability."
                )

            qualitative_strategy = {
                "roic_op_margin_pct": op_m_v,
                "roic_cap_turnover_x": _opt_float(kb.get("roic_cap_turnover_x")),
                "roic_central_pillar": kb.get("roic_pillar", "N/A"),
                "rd_to_sales_pct": _opt_float(kb.get("rd_to_sales_pct")),
                "ltv_to_cac_ratio": _opt_float(kb.get("ltv_cac")),
                "gross_margin_5y_series": gm_series,
                "gross_margin_current_pct": gm_series[-1] if gm_series else None,
                "gross_margin_5y_delta_pp": round(gm_series[-1] - gm_series[0], 1) if len(gm_series) >= 2 else None,
                "gross_margin_trend_verdict": kb.get("gm_trend_status", "N/A"),
                "gross_margin_5y_status": kb.get("gm_trend_status", "N/A"),
                "moat_classification": kb.get("moat_type", "N/A"),
                "porter_5_forces": kb.get("porter", "N/A"),
                "ceo_skin_in_the_game": kb.get("ceo_skin", "N/A"),
                "capital_allocation_history": kb.get("capital_alloc", "N/A"),
                "tag_along_governance": kb.get("tag_along", "N/A"),
                "country_geopolitical_liquidity_risk": kb.get("country_liquidity_risk", "N/A"),
                "common_size_peer_comparison": kb.get("common_size_vs_peers", "N/A"),
                "sector_particularity_lens": sector_lens,
                "buyback_value_flag": qual_flags["buyback_value_flag"],
                "seo_dilution_flag": qual_flags["seo_dilution_flag"],
                "ma_7_sins_checklist": qual_flags["ma_7_sins_checklist"],
                "real_options_exclusivity_flag": qual_flags["real_options_exclusivity_flag"],
                "test_3p_status": qual_flags["test_3p_status"],
                "narrative_status": qual_flags["narrative_status"],
                "compounder_exit_rule": qual_flags["compounder_exit_rule"],
            }

            raw_cagrs = kb.get("cagrs") or {}
            cagr_matrix: Dict[str, Dict[str, Optional[float]]] = {}
            for kpi_k in _ALL_12_KPI_KEYS:
                legacy_map = {
                    "Revenue": "Receita",
                    "Gross Profit": "Lucro Bruto",
                    "Net Income": "Lucro Líquido",
                    "CFO": "FCO",
                    "Dividends": "Dividendos",
                }
                src_d = raw_cagrs.get(kpi_k)
                if src_d is None and kpi_k in legacy_map:
                    src_d = raw_cagrs.get(legacy_map[kpi_k])
                if isinstance(src_d, dict):
                    cagr_matrix[kpi_k] = {
                        "3y": _opt_float(src_d.get("3y")),
                        "5y": _opt_float(src_d.get("5y")),
                        "10y": _opt_float(src_d.get("10y")),
                    }
                else:
                    cagr_matrix[kpi_k] = {"3y": None, "5y": None, "10y": None}

            results.append(EquityFullAnalysis(
                ticker=tk,
                company_name=str(kb.get("name") or tk),
                sector_vertical=kb["sector_vertical"],
                sector_label=kb["sector_label"],
                currency="USD",
                current_price=round(px, 2) if px is not None else None,
                market_cap_b=mcap_b,
                enterprise_value_b=ev_b,
                forensic_health=forensic_health,
                cagr_matrix_12_kpis=cagr_matrix,
                valuation_methods=valuation_methods,
                qualitative_strategy=qualitative_strategy,
                telemetry_source=telemetry_source,
                data_warnings=warnings_list,
            ))

        # Calculates official Greenblatt Magic Formula ranking (ROIC Rank + Earnings Yield Rank) safely
        rankable = [
            r for r in results
            if _is_num(r.forensic_health.get("roic_goodwill_pct"))
            and _is_num(r.valuation_methods.get("earnings_yield_ebit_ev_pct"))
        ]
        if rankable:
            roic_sorted = sorted(rankable, key=lambda x: float(x.forensic_health["roic_goodwill_pct"]), reverse=True)
            ey_sorted = sorted(rankable, key=lambda x: float(x.valuation_methods["earnings_yield_ebit_ev_pct"]), reverse=True)
            rank_sums = {
                r.ticker: (roic_sorted.index(r) + 1) + (ey_sorted.index(r) + 1)
                for r in rankable
            }
            final_magic_order = sorted(
                rankable,
                key=lambda x: (rank_sums[x.ticker], -float(x.forensic_health["roic_goodwill_pct"])),
            )
            for idx, item in enumerate(final_magic_order, 1):
                item.valuation_methods["magic_formula_rank"] = idx

        # Keep GLOBAL_BANKS_SCATTER_DATA portfolio & global peer rows synchronized with live multiples
        res_by_tk = {r.ticker: r for r in results}
        peer_tks = [
            str(row.get("Ticker") or "").upper()
            for row in GLOBAL_BANKS_SCATTER_DATA
            if row.get("Group") == "Global Peer" and str(row.get("Ticker") or "").upper() not in res_by_tk
        ]
        live_peer_map: Dict[str, Dict[str, Any]] = {}
        if peer_tks:
            try:
                from core.live_quant_fetcher import fetch_live_equity_fundamentals

                live_peer_map = fetch_live_equity_fundamentals(
                    peer_tks,
                    sector_vertical_map={ptk: "FINANCIAL_BANK" for ptk in peer_tks},
                )
            except Exception:
                live_peer_map = {}

        for row in GLOBAL_BANKS_SCATTER_DATA:
            btk = str(row.get("Ticker") or "").upper()
            if btk in res_by_tk:
                eq_b = res_by_tk[btk]
                r_roe = _opt_float(eq_b.forensic_health.get("roic_goodwill_pct"))
                r_ptbv = _opt_float(eq_b.valuation_methods.get("ptbv_current"))
                r_pb = _opt_float(eq_b.valuation_methods.get("pb_current"))
                r_pegy = _opt_float(eq_b.valuation_methods.get("pegy_financeiro"))
                if r_roe is not None:
                    row["ROE_pct"] = round(r_roe, 1)
                if r_ptbv is not None:
                    row["PTBV"] = round(r_ptbv, 2)
                if r_pb is not None:
                    row["PB"] = round(r_pb, 2)
                if r_pegy is not None:
                    row["PEGY_Fin"] = round(r_pegy, 2)
            elif btk in live_peer_map:
                lp = live_peer_map[btk] or {}
                roe_v = _opt_float(lp.get("roe_pct"))
                pb_v = _opt_float(lp.get("pb_curr"))
                if roe_v is not None and 4.0 <= roe_v <= 60.0:
                    row["ROE_pct"] = round(roe_v, 1)
                if pb_v is not None and 0.4 <= pb_v <= 15.0:
                    row["PB"] = round(pb_v, 2)
                    row["PTBV"] = round(pb_v * 1.10, 2)

        # Recompute Global Banking benchmark row using true Sector MEDIAN (None-safe)
        peer_rows_only = [r for r in GLOBAL_BANKS_SCATTER_DATA if r.get("Group") != "Sector Benchmark"]
        med_row = next((r for r in GLOBAL_BANKS_SCATTER_DATA if r.get("Group") == "Sector Benchmark"), None)
        if med_row is not None and peer_rows_only:
            for col_k, decs in (("ROE_pct", 1), ("PTBV", 2), ("PB", 2), ("PEGY_Fin", 2)):
                vals = [float(v) for v in (_opt_float(r.get(col_k)) for r in peer_rows_only) if v is not None]
                med_row[col_k] = round(float(np.median(vals)), decs) if vals else None

        return results
