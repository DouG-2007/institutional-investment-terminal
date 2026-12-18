"""
Milestone M6 — R1 Runtime, session_state, Callback & N/A UI Verification Tests.

Covers:
1. Full Streamlit app boot (`AppTest.from_file("app.py")`) across all 6 tabs with
   mocked/offline engines (normal bundle AND all-None unavailable telemetry bundle).
2. Zero `StreamlitAPIException` & clean state sync on all R1-1..R1-6 button clicks:
   - Tab 4 `btn_run_deep_dive` (with `deep_dive_typed_tk` & `deep_dive_quick_pick`)
   - Tab 3 `btn_scr_send_dd` (syncing `deep_dive_ticker`, `deep_dive_typed_tk`, `deep_dive_quick_pick`)
   - Sidebar `btn_apply_synced_nav_sb` (syncing `sidebar_capital_usd`)
   - Tab 5 `btn_tab4_use_synced_cash` (syncing `tab4_inflow_usd`)
   - Tab 5 `btn_use_real_ltv` (syncing `tab4_sim_ltv_pct`)
   - Extractor widgets (`ex_doc_ticker`, `ex_doc_kind`) & `tab4_hard_split_pct`
3. R1-7 Tab 2 edge cases: empty `pm_del_asset_tk` (`all_tks == []`) and `NaN`
   rows from `tab2_bulk_target_editor` (`st.data_editor`).
4. R1-8 & R1-9: centralized null-safe formatting (`"N/A"` on `None` / `NaN`),
   preserving valid `0.0` values, explicit `notif_*` keys, and zero crashes when
   engines return `None` metrics across all 6 tabs.
"""

from __future__ import annotations

import json
import math
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

from core.ai_analyst import AnalystTurnResult
from core.background_notifier import BackgroundNotifierEngine, NotifierSettings
from core.crypto_engine import CryptoFullProfile
from core.deep_dive_engine import DeepDiveResultBundle, ScreenerFilterStep
from core.equity_engine import EquityFullAnalysis
from core.filings_engine import CryptoDocumentaryDossier, EquityDocumentaryDossier
from core.live_quant_fetcher import GLOBAL_CURRENCY_OPTIONS
from core.macro_engine import MacroDataBundle
from core.portfolio_engine import (
    DEFAULT_AVG_BUY_PRICES,
    PortfolioEngine,
    PortfolioOverviewBundle,
    PortfolioPosition,
)
from core.risk_timing_engine import ConsultativeTimingRow, RiskLeverageTimingBundle
from core.screener_engine import CryptoScreenerRow, StockScreenerRow


def _make_sample_macro(*, sparse_none: bool = False) -> MacroDataBundle:
    if sparse_none:
        return MacroDataBundle(
            timestamp="2026-12-17 12:00",
            cycle_phase="Macro Data Incomplete",
            basic_metrics=[
                {"label": "GDP (Nominal)", "value": "N/A", "delta": "Unavailable", "status": "Unavailable"},
                {"label": "CPI (YoY)", "value": "N/A", "delta": "Unavailable", "status": "Unavailable"},
                {"label": "Fed Funds Rate", "value": "N/A", "delta": "Unavailable", "status": "Unavailable"},
                {"label": "Federal Debt / GDP", "value": "N/A", "delta": "Unavailable", "status": "Unavailable"},
                {"label": "Unemployment Rate (U3)", "value": "N/A", "delta": "Unavailable", "status": "Unavailable"},
            ],
            sahm_paired={"sahm_current_pct": None, "icsa_current": None, "status": "Unavailable"},
            sos_indicator={"sos_current": None, "status": "Unavailable"},
            pmi_analysis={"pmi_services_current": None, "pmi_manufacturing_current": None, "status": "Unavailable"},
            yield_curve={"us10y_pct": None, "spread_10y_2y_bps": None, "vertices": {}, "status": "Unavailable"},
            monetary_aggregates={
                "fed_funds_rate_pct": None,
                "vix_current": None,
                "usd_brl_fx": None,
                "hy_credit_spread_pct": None,
                "m2_trillions": None,
                "dxy_current": None,
            },
            series_history={},
        )
    return MacroDataBundle(
        timestamp="2026-12-17 12:00",
        cycle_phase="Mid-Cycle Expansion",
        basic_metrics=[
            {"label": "GDP (Nominal)", "value": "$29.3T", "delta": "+2.8% YoY", "status": "Healthy"},
            {"label": "CPI (YoY)", "value": "2.6%", "delta": "-0.1pp", "status": "Moderating"},
            {"label": "Fed Funds Rate", "value": "4.25%", "delta": "Hold", "status": "Restrictive"},
            {"label": "Federal Debt / GDP", "value": "122.0%", "delta": "Elevated", "status": "Monitor"},
            {"label": "Unemployment Rate (U3)", "value": "4.1%", "delta": "Stable", "status": "Healthy"},
        ],
        sahm_paired={"sahm_current_pct": 0.22, "icsa_current": 218000, "status": "Below 0.50% Trigger"},
        sos_indicator={"sos_current": 0.12, "status": "Below Recession Threshold"},
        pmi_analysis={"pmi_services_current": 53.4, "pmi_manufacturing_current": 49.8, "status": "Services Expansion"},
        yield_curve={"us10y_pct": 4.35, "us2y_pct": 4.05, "spread_10y_2y_bps": 30.0, "vertices": {"2Y": 4.05, "10Y": 4.35}},
        monetary_aggregates={
            "fed_funds_rate_pct": 4.25,
            "vix_current": 16.5,
            "usd_brl_fx": 5.75,
            "hy_credit_spread_pct": 3.15,
            "m2_trillions": 21.4,
            "dxy_current": 104.2,
        },
        series_history={},
    )


def _make_sample_equity(ticker: str = "NVDA", *, sparse_none: bool = False) -> EquityFullAnalysis:
    kpi_keys = [
        "Revenue", "Gross Profit", "EBIT", "EBITDA", "NOPAT", "Net Income",
        "CFO", "FCF", "EPS", "Dividends", "Book Value", "ROIC",
    ]
    cagrs = {
        k: {"3y": None if sparse_none else 12.0, "5y": None if sparse_none else 14.0, "10y": None if sparse_none else 11.0}
        for k in kpi_keys
    }
    return EquityFullAnalysis(
        ticker=ticker,
        company_name=f"{ticker} Corp.",
        sector_vertical="TECH_HIGH_GROWTH",
        sector_label="High-Growth Tech",
        currency="USD",
        current_price=None if sparse_none else 135.0,
        market_cap_b=None if sparse_none else 3200.0,
        enterprise_value_b=None if sparse_none else 3180.0,
        forensic_health={
            "sloan_ratio_pct": None if sparse_none else -6.5,
            "fco_to_ebitda": None if sparse_none else 0.98,
            "nwc_b": None if sparse_none else 15.2,
            "fco_cv": None if sparse_none else 0.14,
            "roic_goodwill_pct": None if sparse_none else 42.0,
            "wacc_pct": None if sparse_none else 9.8,
            "roe_dupont_pct": None if sparse_none else 48.0,
            "current_ratio": None if sparse_none else 3.2,
            "interest_coverage_x": None if sparse_none else 45.0,
            "debt_to_ebitda": None if sparse_none else 0.25,
        },
        cagr_matrix_12_kpis=cagrs,
        valuation_methods={
            "dcf_base_usd": None if sparse_none else 150.0,
            "dcf_conservador_usd": None if sparse_none else 125.0,
            "dcf_otimista_usd": None if sparse_none else 175.0,
            "dcf_upside_pct": None if sparse_none else 11.1,
            "cost_of_equity_pct": None if sparse_none else 10.2,
            "wacc_capm_pct": None if sparse_none else 9.8,
            "ke_uses_beta": False,
            "pe_ntm": None if sparse_none else 28.0,
            "ev_ebitda_curr": None if sparse_none else 24.0,
            "pb_curr": None if sparse_none else 20.0,
            "fcf_yield_pct": None if sparse_none else 2.8,
            "reverse_dcf_g_impl_pct": None if sparse_none else 18.0,
            "consensus_g_fund_pct": None if sparse_none else 22.0,
            "enterprise_pegy": None if sparse_none else 1.15,
            "sovereign_multiple_name": "Enterprise PEGY (EV/EBIT)",
            "sovereign_multiple_value": "N/A" if sparse_none else "1.15x",
            "sovereign_multiple_status": "Unavailable" if sparse_none else "Gold Range",
        },
        qualitative_strategy={
            "roic_op_margin_pct": None if sparse_none else 55.0,
            "roic_cap_turnover_x": None if sparse_none else 1.4,
            "moat_type": "Wide Moat",
            "gm_5y_series": [] if sparse_none else [62.0, 64.0, 65.0, 72.0, 75.0],
        },
    )


def _make_sample_crypto(symbol: str = "BTC-USD", *, sparse_none: bool = False) -> CryptoFullProfile:
    return CryptoFullProfile(
        symbol=symbol,
        name="Bitcoin" if symbol == "BTC-USD" else symbol,
        category="Crypto BTC" if symbol == "BTC-USD" else "Crypto Altcoin",
        spot_price_usd=None if sparse_none else 90000.0,
        market_cap_b=None if sparse_none else 1780.0,
        fdv_b=None if sparse_none else 1890.0,
        circulating_supply_m=None if sparse_none else 19.8,
        max_supply_m=None if sparse_none else 21.0,
        circulating_pct=None if sparse_none else 94.3,
        onchain_metrics={
            "mvrv_z_score": None if sparse_none else 1.85,
            "nupl": None if sparse_none else 0.52,
            "asopr": None if sparse_none else 1.03,
            "sma_200w": None if sparse_none else 44000.0,
            "pi_cycle_crossed": False,
        },
        mining_metrics={"hashrate_ehs": None if sparse_none else 750.0, "mmc_usd": None if sparse_none else 64000.0},
        capital_flows={"stablecoin_netflow_24h_m": None if sparse_none else 250.0},
        tokenomics_valuation={
            "pf_ratio": None if sparse_none else 420.0,
            "protocol_fees_annual_m": None if sparse_none else 1800.0,
            "token_issuance_annual_m": None if sparse_none else 14000.0,
            "protocol_real_earnings_m": None if sparse_none else -12200.0,
            "real_yield_pct": None if sparse_none else -0.8,
        },
        supply_structure={
            "btc_dominance_pct": None if sparse_none else 58.0,
            "ssr_stablecoin_supply_ratio": None if sparse_none else 9.8,
            "unlock_pct_of_circ": None if sparse_none else 0.07,
        },
        derivatives_sentiment={
            "oi_to_mcap_pct": None if sparse_none else 2.1,
            "funding_rate_8h_pct": None if sparse_none else 0.01,
            "fear_greed": None if sparse_none else 62,
        },
        chart_series={},
    )


def _make_sample_screener(*, sparse_none: bool = False):
    stk = [
        StockScreenerRow(
            ticker="ASML",
            company_name="ASML Holding N.V.",
            sector="Semiconductors",
            country="NL",
            price_usd=None if sparse_none else 720.0,
            sloan_ratio_pct=None if sparse_none else -10.5,
            sloan_status="N/A" if sparse_none else "Pass",
            fco_to_ebitda=None if sparse_none else 1.2,
            fco_ebitda_status="N/A" if sparse_none else "Pass",
            roic_nopat_pct=None if sparse_none else 42.0,
            wacc_pct=None if sparse_none else 9.5,
            current_ratio=None if sparse_none else 1.5,
            interest_coverage_x=None if sparse_none else 40.0,
            reverse_dcf_g_impl_pct=None if sparse_none else 14.0,
            g_fund_pct=None if sparse_none else 18.0,
            enterprise_or_fin_pegy=None if sparse_none else 1.1,
            pegy_type="Enterprise PEGY (EV/EBIT)",
            dcf_fair_mos10_usd=None if sparse_none else 810.0,
            sotp_fair_usd=None if sparse_none else 825.0,
            auditor_sox404b="KPMG Unqualified",
            moat_and_catalysts="EUV monopoly",
            filters_passed_count=0 if sparse_none else 5,
            all_5_filters_passed=not sparse_none,
            framework_verdict="N/A (Missing Data)" if sparse_none else "APPROVED 5/5",
            sector_vertical="TECH_HIGH_GROWTH",
            mcap_b=None if sparse_none else 285.0,
            roe_pct=None if sparse_none else 48.0,
            pb_current=None if sparse_none else 18.0,
            quality_score_0_50=0 if sparse_none else 48,
            valuation_score_0_50=0 if sparse_none else 44,
            total_score_0_100=0 if sparse_none else 92,
            tier_classification="INCOMPLETE DATA" if sparse_none else "STRONG BUY / CANDIDATE",
            filter_breakdown=[
                {
                    "code": "F1",
                    "name": "F1. Accruals & Cash",
                    "rule": "Sloan <= +5%",
                    "value": "N/A" if sparse_none else "-10.5%",
                    "passed": not sparse_none,
                    "reason": "Missing telemetry" if sparse_none else "Clean",
                }
            ],
            fcf_yield_pct=None if sparse_none else 3.2,
            fcf_yield_gt_rf=False if sparse_none else True,
        )
    ]
    cr = [
        CryptoScreenerRow(
            symbol="PENDLE",
            name="Pendle",
            category="DeFi Real Yield",
            price_usd=None if sparse_none else 4.85,
            market_cap_b=None if sparse_none else 0.8,
            fdv_b=None if sparse_none else 1.2,
            circulating_supply_pct=None if sparse_none else 66.0,
            monthly_unlock_pct=None if sparse_none else 0.9,
            unlock_status="N/A" if sparse_none else "Low",
            post_unlock_theoretical_px=None if sparse_none else 4.80,
            token_sniffer_score=None if sparse_none else 95,
            security_audits="6 Audits",
            active_devs_github=None if sparse_none else 48,
            github_commits_4w=None if sparse_none else 160,
            protocol_real_earnings_m=None if sparse_none else 34.0,
            real_yield_pct=None if sparse_none else 7.2,
            pf_ratio=None if sparse_none else 14.0,
            mvrv_z_score=None if sparse_none else 1.35,
            nupl=None if sparse_none else 0.4,
            whitepaper_and_dao="vePENDLE",
            filters_passed_count=0 if sparse_none else 5,
            all_5_filters_passed=not sparse_none,
            framework_verdict="N/A (Missing Data)" if sparse_none else "APPROVED 5/5",
            tvl_b=None if sparse_none else 4.8,
            annual_fees_m=None if sparse_none else 46.0,
            quality_score_0_50=0 if sparse_none else 46,
            valuation_score_0_50=0 if sparse_none else 44,
            total_score_0_100=0 if sparse_none else 90,
            tier_classification="INCOMPLETE DATA" if sparse_none else "STRONG BUY / CANDIDATE",
        )
    ]
    return stk, cr


def _make_sample_risk_timing(portfolio: PortfolioOverviewBundle, *, sparse_none: bool = False) -> RiskLeverageTimingBundle:
    rows = [
        ConsultativeTimingRow(
            asset_ticker=p.ticker,
            asset_name=p.name,
            framework_category=p.category,
            target_weight_pct=p.target_weight_pct,
            current_weight_pct=p.current_weight_pct,
            weight_drift_pp=p.weight_drift_pp,
            primary_indicator_current="N/A" if sparse_none else "1.15x",
            framework_buy_reference="PEGY <= 1.2x",
            framework_prune_reference="0% Valuation Pruning",
            consultative_status_vs_reference="N/A (Telemetry Unavailable)" if sparse_none else "Within Buy Zone",
            estimated_unrealized_gain_pct=p.pnl_pct,
            capital_gains_tax_rate_pct=15.0,
            tax_drag_hurdle_rate_pct=0.0,
            shannon_inflow_eligible=not sparse_none,
            beta_252d_risk=None if sparse_none else 1.15,
            sizing_risk_flag="N/A" if sparse_none else "Normal Risk Sizing",
        )
        for p in portfolio.positions
    ]
    return RiskLeverageTimingBundle(
        performance_risk_metrics={
            "portfolio_cagr_est_pct": None if sparse_none else 21.0,
            "sharpe_ratio": None if sparse_none else 1.35,
            "sortino_ratio": None if sparse_none else 1.95,
            "portfolio_max_drawdown_pct": None if sparse_none else 16.0,
            "calmar_ratio": None if sparse_none else 1.31,
            "portfolio_beta_252d": None if sparse_none else 1.05,
            "jensens_alpha_pct": None if sparse_none else 3.2,
            "diversification_status": "Recommended 10–25 low-correlation assets band",
        },
        vix_indicator={"vix_current": None if sparse_none else 16.5, "regime": "Unavailable" if sparse_none else "Normal"},
        adtv_liquidity_table=[
            {
                "ticker": p.ticker,
                "allocated_usd": p.allocated_usd,
                "adtv_daily_usd": None if sparse_none else 500_000_000.0,
                "pct_of_adtv": None if sparse_none else 0.002,
                "liquidity_status": "N/A (Unavailable)" if sparse_none else "PASS (< 1% ADTV)",
            }
            for p in portfolio.positions[:3]
        ],
        convex_ltv_panel={
            "structural_ltv_baseline_pct": 20.0,
            "tactical_ltv_ceiling_pct": 25.0,
            "turbo_trigger_ltv_pct": 30.0,
            "hard_cap_ltv_pct": 50.0,
            "beta_adjusted_ltv_guidance_pct": None if sparse_none else 22.5,
            "aave_v3_usdc_borrow_rate_pct": None if sparse_none else 4.8,
            "aave_liq_threshold_pct": 78.0,
        },
        aave_v3_stress_test_table=[
            {
                "btc_shock_pct": -50,
                "btc_price_usd": None if sparse_none else 45000.0,
                "resulting_ltv_pct": 40.0,
                "health_factor": 1.95,
                "status": "Safe",
            }
        ],
        framework_rules_documentation=[{"rule": "Continuous LTV", "summary": "20%-25% structural baseline"}],
        consultative_asset_timing_table=rows,
    )


def _make_sample_deep_dive(ticker: str = "NVDA", *, sparse_none: bool = False) -> DeepDiveResultBundle:
    is_cr = ticker.endswith("-USD")
    eq_a = None if is_cr else _make_sample_equity(ticker, sparse_none=sparse_none)
    cr_p = _make_sample_crypto(ticker, sparse_none=sparse_none) if is_cr else None
    eq_doc = (
        None
        if is_cr
        else EquityDocumentaryDossier(
            ticker=ticker,
            company_name=f"{ticker} Corp.",
            filing_form_annual="10-K",
            filing_form_quarterly="10-Q",
            auditor_firm="PwC",
            auditor_opinion="Clean",
            sox_404b_controls="Effective",
            mda_growth_decomposition="N/A" if sparse_none else "+15% YoY",
            mda_segment_profitability="High margin",
            mda_backlog_rpo="N/A",
            mda_capex_plan="Disciplined",
            item_1a_specific_risks="Supply chain",
            footnote_contingencies_litigation="None material",
            footnote_sbc_impact="Included in OpEx",
            footnote_revenue_recognition="ASC 606",
            footnote_debt_maturity_schedule="2028-2035",
            analyst_target_mean_usd=None if sparse_none else 160.0,
            analyst_recommendations_dist="Buy",
            analyst_eps_revisions_30d_90d="+2%",
        )
    )
    cr_doc = (
        CryptoDocumentaryDossier(
            symbol=ticker,
            name=ticker,
            wp_title_author="Whitepaper",
            wp_value_proposition="Protocol",
            wp_consensus_architecture="PoS",
            wp_value_accrual_mechanism="Fees",
            github_core_repos="org/repo",
            github_commits_4w=None if sparse_none else 120,
            github_active_devs_monthly=None if sparse_none else 45,
            deepdao_status="Active",
            recent_governance_proposals="Proposal 1",
            skin_in_the_game_locked_pct=None if sparse_none else 35.0,
            skin_in_the_game_details="Staked",
            token_sniffer_score=None if sparse_none else 95,
            audit_firms="Trail of Bits",
            exploit_history="None",
        )
        if is_cr
        else None
    )
    return DeepDiveResultBundle(
        raw_input_ticker=ticker,
        normalized_ticker=ticker,
        asset_class="CRYPTO" if is_cr else "EQUITY",
        in_current_portfolio=True,
        portfolio_position_info={"target_weight_pct": 5.0, "current_weight_pct": 5.0, "pnl_pct": 10.0},
        framework_category_label="Crypto" if is_cr else "High-Growth Tech",
        sovereign_multiple_name="P/F" if is_cr else "Enterprise PEGY",
        sovereign_multiple_value="N/A" if sparse_none else "1.15x",
        sovereign_multiple_status="N/A" if sparse_none else "Gold Range",
        screener_score_0_100=0 if sparse_none else 85,
        screener_filters_breakdown=[
            ScreenerFilterStep(
                step_number=1,
                filter_name="F1. Quality",
                calculated_value="N/A" if sparse_none else "Pass",
                strict_criterion="> 0",
                passed=not sparse_none,
                score_points=0 if sparse_none else 20,
                max_points=20,
                diagnostic_note="Missing live metric" if sparse_none else "OK",
            )
        ],
        regime_classification="REGIME 3 — Incomplete Data" if sparse_none else "REGIME 1 — Quality Compounder",
        automated_consultative_verdict="N/A" if sparse_none else "Accumulate on pullback",
        equity_analysis=eq_a,
        equity_dossier=eq_doc,
        forensic_5y_history={"years": ["2022", "2023", "2024", "2025", "LTM"], "sloan_pct": [None] * 5 if sparse_none else [-5.0] * 5},
        mda_quant_breakdown={"volume_pct": None, "pricing_pct": None, "fx_pct": None} if sparse_none else {"volume_pct": 10.0, "pricing_pct": 4.0, "fx_pct": -0.5},
        top_3_item1a_risks=["Risk 1", "Risk 2", "Risk 3"],
        insider_form4_summary={"net_shares_90d": None if sparse_none else -10000},
        share_count_5y_b=[None] * 5 if sparse_none else [2.5, 2.48, 2.46, 2.45, 2.44],
        crypto_profile=cr_p,
        crypto_dossier=cr_doc,
        real_earnings_period_breakdown={"daily_real_earnings_usd": None, "annual_real_earnings_m": None} if sparse_none else {"daily_real_earnings_usd": 50000.0, "annual_real_earnings_m": 18.25},
        github_peers_comparison=[{"Protocol": ticker, "Commits (4w)": None if sparse_none else 120, "Active Devs (Monthly)": None if sparse_none else 45}],
        related_geopolitics=[],
        related_micro_events=[],
        risk_and_timing_context={"tax_drag_hurdle_rate_pct": 0.0},
    )


class TestUISessionStateAndRuntime(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp_dir.cleanup)
        self.tmp_cfg_path = os.path.join(self._tmp_dir.name, "portfolio_config.json")
        self.tmp_notif_path = os.path.join(self._tmp_dir.name, "notifier_config.json")
        st.cache_data.clear()

    def _build_app_patches(self, *, sparse_none: bool = False):
        tmp_cfg_path = self.tmp_cfg_path
        tmp_notif_path = self.tmp_notif_path
        orig_pe_init = PortfolioEngine.__init__

        def _isolated_pe_init(self_pe, config_path: str = "portfolio_config.json") -> None:
            target = tmp_cfg_path if config_path == "portfolio_config.json" else config_path
            orig_pe_init(self_pe, config_path=target)

        macro_b = _make_sample_macro(sparse_none=sparse_none)
        eq_list = [_make_sample_equity("NVDA", sparse_none=sparse_none)]
        cr_dict = {"BTC-USD": _make_sample_crypto("BTC-USD", sparse_none=sparse_none)}
        stk_scr, cr_scr = _make_sample_screener(sparse_none=sparse_none)

        def _fake_analyze_single_ticker(self_dd, user_ticker: str = "NVDA", portfolio=None):
            tk_u = (user_ticker or "NVDA").strip().upper()
            return _make_sample_deep_dive(tk_u, sparse_none=sparse_none)

        def _fake_rt(self_rt, portfolio, equities, cryptos, **kwargs):
            return _make_sample_risk_timing(portfolio, sparse_none=sparse_none)

        bt_res = {
            "portfolio_cagr_pct": None if sparse_none else 21.0,
            "annualized_vol_pct": None if sparse_none else 17.5,
            "sharpe_ratio": None if sparse_none else 1.35,
            "sortino_ratio": None if sparse_none else 1.95,
            "max_drawdown_pct": None if sparse_none else 16.0,
            "calmar_ratio": None if sparse_none else 1.31,
            "portfolio_beta_252d": None if sparse_none else 1.05,
            "jensens_alpha_pct": None if sparse_none else 3.2,
            "diversification_status": "Recommended 10–25 low-correlation assets band",
            "data_source": "UNAVAILABLE" if sparse_none else "LIVE_YFINANCE_HISTORY",
            "period_days": 0 if sparse_none else 756,
        }

        quotes_map = {} if sparse_none else {tk: float(px) * 1.1 for tk, px in DEFAULT_AVG_BUY_PRICES.items()}
        vix_fx = {"vix_current": None, "usd_brl": None} if sparse_none else {"vix_current": 16.5, "usd_brl": 5.75}

        patches = [
            mock.patch("core.portfolio_engine.PortfolioEngine.__init__", _isolated_pe_init),
            mock.patch("core.market_data.fetch_all_quotes_parallel", return_value=quotes_map),
            mock.patch("core.macro_engine.MacroEngine.run_macro_aggregation", return_value=macro_b),
            mock.patch("core.equity_engine.EquityEngine.analyze_portfolio_equities", return_value=eq_list),
            mock.patch("core.crypto_engine.CryptoEngine.analyze_portfolio_cryptos", return_value=cr_dict),
            mock.patch("core.screener_engine.ScreenerEngine.run_stock_screener", return_value=stk_scr),
            mock.patch("core.screener_engine.ScreenerEngine.run_crypto_screener", return_value=cr_scr),
            mock.patch("core.deep_dive_engine.DeepDiveEngine.analyze_single_ticker", _fake_analyze_single_ticker),
            mock.patch("core.risk_timing_engine.RiskTimingEngine.build_risk_and_consultative_timing", _fake_rt),
            mock.patch("core.backtest_engine.run_portfolio_backtest", return_value=bt_res),
            mock.patch("core.live_quant_fetcher.fetch_live_vix_and_fx", return_value=vix_fx),
            mock.patch("core.live_quant_fetcher.fetch_live_adtv_map", return_value={}),
            mock.patch("core.live_quant_fetcher.fetch_live_sp500_pe", return_value=(None, "UNAVAILABLE") if sparse_none else (24.5, "MOCK")),
            mock.patch("core.live_quant_fetcher.fetch_live_currency_rate", return_value=1.0),
            mock.patch("core.custody_sync_engine.has_env_custody_credentials", return_value=False),
            mock.patch("core.gemini_client.is_gemini_configured", return_value=False),
            mock.patch(
                "core.background_notifier.BackgroundNotifierEngine.load_config",
                return_value=NotifierSettings(),
            ),
            mock.patch(
                "core.background_notifier.BackgroundNotifierEngine.load_settings",
                return_value=NotifierSettings(),
            ),
        ]
        return patches

    def _run_with_patches(self, patches, fn):
        from contextlib import ExitStack
        with ExitStack() as stack:
            for p in patches:
                stack.enter_context(p)
            return fn()

    def test_1_full_app_boot_and_all_r1_button_callbacks_no_exception(self) -> None:
        patches = self._build_app_patches(sparse_none=False)
        # Also seed a tracked leverage facility in the isolated DB so btn_use_real_ltv appears
        def _scenario():
            pe = PortfolioEngine()
            pe.upsert_leverage_liability(
                name="Test IBKR Margin",
                venue_type="IBKR Margin",
                collateral_bucket="Stocks/ETFs",
                debt_usd=12_000.0,
                annual_borrow_rate_pct=5.2,
                liquidation_ltv_pct=78.0,
            )

            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.session_state["custody_auto_sync_result"] = SimpleNamespace(
                ok=True,
                source_summary="MockIBKR",
                total_nav_usd=250_000.0,
                stablecoin_cash_usd=25_000.0,
                positions=[],
                error_message="",
            )
            at.run()
            self.assertFalse(at.exception, f"Initial AppTest boot raised exception: {at.exception}")

            # R1-1: Tab 4 btn_run_deep_dive after typing a ticker
            at.text_input(key="deep_dive_typed_tk").input("MSFT").run()
            self.assertFalse(at.exception, f"Typing deep_dive_typed_tk failed: {at.exception}")
            at.button(key="btn_run_deep_dive").click().run()
            self.assertFalse(at.exception, f"btn_run_deep_dive raised exception: {at.exception}")
            self.assertEqual(at.session_state["deep_dive_ticker"], "MSFT")
            self.assertEqual(at.session_state["deep_dive_typed_tk"], "MSFT")
            self.assertEqual(at.session_state["deep_dive_quick_pick"], "MSFT")

            # R1-6: Extractor ticker syncs automatically when deep_dive_ticker switches
            self.assertEqual(at.session_state["ex_doc_ticker"], "MSFT")

            # R1-5: Tab 3 btn_scr_send_dd cross-tab sync
            at.button(key="btn_scr_send_dd").click().run()
            self.assertFalse(at.exception, f"btn_scr_send_dd raised exception: {at.exception}")
            self.assertEqual(at.session_state["deep_dive_ticker"], "ASML")
            self.assertEqual(at.session_state["deep_dive_typed_tk"], "ASML")
            self.assertEqual(at.session_state["deep_dive_quick_pick"], "ASML")
            self.assertEqual(at.session_state["ex_doc_ticker"], "ASML")

            # R1-2: Sidebar btn_apply_synced_nav_sb
            at.button(key="btn_apply_synced_nav_sb").click().run()
            self.assertFalse(at.exception, f"btn_apply_synced_nav_sb raised exception: {at.exception}")
            self.assertAlmostEqual(float(at.session_state["sidebar_capital_usd"]), 275_000.0, places=2)

            # R1-3: Tab 5 btn_tab4_use_synced_cash
            at.button(key="btn_tab4_use_synced_cash").click().run()
            self.assertFalse(at.exception, f"btn_tab4_use_synced_cash raised exception: {at.exception}")
            self.assertAlmostEqual(float(at.session_state["tab4_inflow_usd"]), 25_000.0, places=2)

            # R1-6: Tab 5 Custom Category Split slider (tab4_hard_split_pct) renders cleanly
            at.radio(key="tab4_inflow_mode").set_value(
                "Custom Category Split (Hard Assets % vs. Crypto %)"
            ).run()
            self.assertFalse(at.exception, f"tab4_inflow_mode custom split raised exception: {at.exception}")
            self.assertTrue(any(s.key == "tab4_hard_split_pct" for s in at.slider))

            # R1-4: Tab 5 btn_use_real_ltv
            ltv_btns = [b for b in at.button if b.key == "btn_use_real_ltv"]
            self.assertTrue(ltv_btns, "Expected btn_use_real_ltv to render when tracked debt > 0")
            ltv_btns[0].click().run()
            self.assertFalse(at.exception, f"btn_use_real_ltv raised exception: {at.exception}")
            self.assertLess(int(at.session_state["tab4_sim_ltv_pct"]), 20)

        self._run_with_patches(patches, _scenario)

    def test_2_sparse_none_telemetry_renders_na_across_all_6_tabs_no_crash(self) -> None:
        patches = self._build_app_patches(sparse_none=True)

        def _scenario():
            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.run()
            self.assertFalse(at.exception, f"Sparse None telemetry boot raised exception: {at.exception}")
            rendered_text = "\n".join(m.value for m in at.markdown)
            self.assertIn("N/A", rendered_text)

        self._run_with_patches(patches, _scenario)

    def test_3_tab2_empty_delete_selectbox_and_nan_data_editor_rows(self) -> None:
        """Verifies R1-7: empty portfolio pm_del_asset_tk & NaN cells in data_editor."""
        from ui.tabs.tab_portfolio import render_tab_portfolio

        pe = PortfolioEngine(config_path=self.tmp_cfg_path)
        # Empty PortfolioOverviewBundle
        empty_port = PortfolioOverviewBundle(
            capital_usd=100_000.0,
            total_crypto_pct=0.0,
            total_hard_assets_pct=0.0,
            target_weight_sum_pct=0.0,
            is_weight_valid_100=False,
            weight_validation_message="Empty portfolio",
            ltv_eligible_stocks_weight_pct=0.0,
            ltv_eligible_btc_weight_pct=0.0,
            total_portfolio_pnl_usd=0.0,
            total_portfolio_pnl_pct=0.0,
            effective_gross_exposure_pct=0.0,
            positions=[],
            lookthrough_holdings=[],
            sector_exposure_summary=[],
        )

        # Render via AppTest.from_string importing render_tab_portfolio directly
        script = f"""
import streamlit as st
from core.portfolio_engine import PortfolioEngine, PortfolioOverviewBundle
from ui.tabs.tab_portfolio import render_tab_portfolio

pe = PortfolioEngine(config_path={self.tmp_cfg_path!r})
empty_port = PortfolioOverviewBundle(
    capital_usd=100000.0,
    total_crypto_pct=0.0,
    total_hard_assets_pct=0.0,
    target_weight_sum_pct=0.0,
    is_weight_valid_100=False,
    weight_validation_message="Empty portfolio",
    ltv_eligible_stocks_weight_pct=0.0,
    ltv_eligible_btc_weight_pct=0.0,
    total_portfolio_pnl_usd=0.0,
    total_portfolio_pnl_pct=0.0,
    effective_gross_exposure_pct=0.0,
    positions=[],
    lookthrough_holdings=[],
    sector_exposure_summary=[],
)
render_tab_portfolio(port_eng_live=pe, portfolio=empty_port, db_assets_live=[])
"""
        at = AppTest.from_string(script, default_timeout=30)
        at.session_state["refresh_token"] = 0
        at.run()
        self.assertFalse(at.exception, f"Empty Tab 2 portfolio raised exception: {at.exception}")
        del_sb = [s for s in at.selectbox if s.key == "pm_del_asset_tk"]
        self.assertTrue(del_sb, "Expected explicit key='pm_del_asset_tk' on delete selectbox")

        # Test NaN cells inside data_editor save path inside AppTest runtime
        nan_df = pd.DataFrame([
            {
                "Ticker": "NVDA",
                "Asset": "NVIDIA Corp",
                "Category": "High-Growth Tech",
                "Actual (%)": 5.0,
                "Target Weight (%)": np.nan,
                "Avg Buy Price (USD)": np.nan,
                "LTV Collateral": True,
            },
            {
                "Ticker": "BTC-USD",
                "Asset": "Bitcoin",
                "Category": "Crypto BTC",
                "Actual (%)": 25.0,
                "Target Weight (%)": 25.0,
                "Avg Buy Price (USD)": 54200.0,
                "LTV Collateral": True,
            },
        ])
        captured_updates = []
        orig_bulk = PortfolioEngine.bulk_update_targets

        def _capture_bulk(self_pe, updates, normalize_to_100=False):
            captured_updates.append((updates, normalize_to_100))
            return len(updates)

        script_nan = f"""
import streamlit as st
from core.portfolio_engine import PortfolioEngine
from ui.tabs.tab_portfolio import render_tab_portfolio

pe = PortfolioEngine(config_path={self.tmp_cfg_path!r})
port = pe.build_overview_and_lookthrough(100000.0)
render_tab_portfolio(port_eng_live=pe, portfolio=port, db_assets_live=pe.get_all_assets())
"""
        with mock.patch("core.market_data.fetch_all_quotes_parallel", return_value={"NVDA": 135.0, "BTC-USD": 90000.0}):
            with mock.patch("streamlit.data_editor", return_value=nan_df):
                with mock.patch.object(PortfolioEngine, "bulk_update_targets", _capture_bulk):
                    at_nan = AppTest.from_string(script_nan, default_timeout=30)
                    at_nan.session_state["refresh_token"] = 0
                    at_nan.run()
                    self.assertFalse(at_nan.exception, f"Tab 2 NaN data_editor render failed: {at_nan.exception}")
                    at_nan.button(key="btn_bulk_save_targets").click().run()
                    self.assertFalse(at_nan.exception, f"Tab 2 btn_bulk_save_targets with NaN failed: {at_nan.exception}")

        self.assertTrue(captured_updates, "Expected btn_bulk_save_targets to call bulk_update_targets")
        for row in captured_updates[0][0]:
            self.assertFalse(math.isnan(row["target_weight_pct"]), "NaN target_weight_pct leaked through Tab 2")
            self.assertFalse(math.isnan(row["avg_buy_price"]), "NaN avg_buy_price leaked through Tab 2")

    def test_4_ui_components_null_safe_formatters_and_zero_preservation(self) -> None:
        from ui import components

        for fn_name in ("fmt_usd", "fmt_pct", "fmt_mult", "fmt_num"):
            self.assertTrue(hasattr(components, fn_name), f"Missing {fn_name} in ui.components")

        self.assertEqual(components.fmt_usd(None), "N/A")
        self.assertEqual(components.fmt_usd(float("nan")), "N/A")
        self.assertEqual(components.fmt_pct(None), "N/A")
        self.assertEqual(components.fmt_mult(None), "N/A")
        self.assertEqual(components.fmt_num(None), "N/A")
        # Valid 0.0 must NEVER be swallowed as N/A
        self.assertNotEqual(components.fmt_usd(0.0), "N/A")
        self.assertNotEqual(components.fmt_pct(0.0), "N/A")
        self.assertNotEqual(components.fmt_mult(0.0), "N/A")

    def _seed_isolated_portfolio(self) -> None:
        pe = PortfolioEngine(config_path=self.tmp_cfg_path)
        for a in pe.get_all_assets():
            pe.delete_asset(a["ticker"])
        pe.upsert_asset("NVDA", "Nvidia", "Stock", "High-Growth Tech & AI Infra", 40.0, 120.0, True, role_description="AI")
        pe.upsert_asset("JPM", "JPMorgan Chase", "Stock", "Global Bank / Financial Institution", 30.0, 200.0, True, role_description="Bank")
        pe.upsert_asset("BTC-USD", "Bitcoin", "Crypto", "Bitcoin Sovereign PoW Reserve", 30.0, 60000.0, True, role_description="BTC")

    def test_5_tab4_quick_pick_and_extractor_switching_equity_crypto_bank(self) -> None:
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)

        def _bank_aware_dd(self_dd, user_ticker: str = "NVDA", portfolio=None):
            tk_u = (user_ticker or "NVDA").strip().upper()
            if tk_u == "BTC":
                tk_u = "BTC-USD"
            res = _make_sample_deep_dive(tk_u, sparse_none=False)
            if tk_u == "JPM" and res.equity_analysis is not None:
                res.equity_analysis.sector_vertical = "FINANCIAL_BANK"
                res.equity_analysis.sector_label = "Global Bank"
                res.framework_category_label = "Global Bank"
                res.equity_analysis.valuation_methods["primary_pegy_label"] = "Financial PEGY"
                res.equity_analysis.valuation_methods["pegy_financeiro"] = 0.95
                res.equity_analysis.valuation_methods["bank_excess_return_fair_px"] = 240.0
                res.equity_analysis.valuation_methods["bank_fcfe_ddm_fair_px"] = 235.0
                res.equity_analysis.valuation_methods["bank_regulatory_fcfe_b"] = 32.5
            return res

        def _scenario():
            with mock.patch("core.deep_dive_engine.DeepDiveEngine.analyze_single_ticker", _bank_aware_dd):
                at = AppTest.from_file("app.py", default_timeout=60)
                at.session_state["custody_auto_synced_boot"] = True
                at.run()
                self.assertFalse(at.exception, f"Boot failed: {at.exception}")
                self.assertEqual(at.session_state["ex_doc_ticker"], "NVDA")
                self.assertTrue(at.session_state["ex_doc_kind"].startswith("Equity"))

                # Switch quick_pick: NVDA -> BTC-USD
                at.selectbox(key="deep_dive_quick_pick").set_value("BTC-USD").run()
                self.assertFalse(at.exception, f"quick_pick BTC-USD failed: {at.exception}")
                self.assertEqual(at.session_state["deep_dive_ticker"], "BTC-USD")
                self.assertEqual(at.session_state["deep_dive_typed_tk"], "BTC-USD")
                self.assertEqual(at.session_state["ex_doc_ticker"], "BTC-USD")
                self.assertTrue(at.session_state["ex_doc_kind"].startswith("Crypto"))

                at.button(key="btn_run_deep_dive").click().run()
                self.assertFalse(at.exception, f"btn_run_deep_dive on BTC-USD failed: {at.exception}")

                # Switch quick_pick: BTC-USD -> JPM (bank)
                at.selectbox(key="deep_dive_quick_pick").set_value("JPM").run()
                self.assertFalse(at.exception, f"quick_pick JPM failed: {at.exception}")
                self.assertEqual(at.session_state["deep_dive_ticker"], "JPM")
                self.assertEqual(at.session_state["ex_doc_ticker"], "JPM")
                self.assertTrue(at.session_state["ex_doc_kind"].startswith("Equity"))

                # Manual edit to ex_doc_ticker persists across unrelated rerun
                at.text_input(key="ex_doc_ticker").input("CUSTOM_TK").run()
                self.assertFalse(at.exception, f"ex_doc_ticker manual input failed: {at.exception}")
                at.slider(key="scr_filter_min_score").set_value(10).run()
                self.assertFalse(at.exception, f"Unrelated rerun failed: {at.exception}")
                self.assertEqual(at.session_state["ex_doc_ticker"], "CUSTOM_TK")

        self._run_with_patches(patches, _scenario)

    def test_6_tab2_form_upsert_delete_normalize_and_empty_normalize(self) -> None:
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)

        def _scenario():
            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.run()
            self.assertFalse(at.exception, f"Boot failed: {at.exception}")

            # Upsert a new asset via Tab 2 form
            at.text_input(key="crud_ticker").input("TEST").run()
            at.text_input(key="crud_name").input("Test Corp").run()
            save_btn = [b for b in at.button if "Save / Update Asset in SQLite" in b.label][0]
            save_btn.click().run()
            self.assertFalse(at.exception, f"form_upsert_asset failed: {at.exception}")
            self.assertIn("TEST", at.selectbox(key="pm_del_asset_tk").options)

            # Normalize Weights button
            norm_btn = [b for b in at.button if "Normalize Weights Automatically" in b.label][0]
            norm_btn.click().run()
            self.assertFalse(at.exception, f"Normalize Weights button failed: {at.exception}")

            # Delete TEST via pm_del_asset_tk + btn_pm_del_asset
            at.selectbox(key="pm_del_asset_tk").set_value("TEST").run()
            at.button(key="btn_pm_del_asset").click().run()
            self.assertFalse(at.exception, f"btn_pm_del_asset failed: {at.exception}")

            # Empty portfolio normalize edge case
            pe = PortfolioEngine()
            for a in pe.get_all_assets():
                pe.delete_asset(a["ticker"])
            st.cache_data.clear()
            at_empty = AppTest.from_file("app.py", default_timeout=60)
            at_empty.session_state["custody_auto_synced_boot"] = True
            at_empty.run()
            self.assertFalse(at_empty.exception, f"Empty portfolio boot failed: {at_empty.exception}")
            norm_btn_empty = [b for b in at_empty.button if "Normalize Weights Automatically" in b.label][0]
            norm_btn_empty.click().run()
            self.assertFalse(at_empty.exception, f"Normalize on empty portfolio failed: {at_empty.exception}")

        self._run_with_patches(patches, _scenario)

    def test_7_tab3_send_dd_crypto_and_non_watchlist_and_empty_filter(self) -> None:
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)
        stk_scr, cr_scr = _make_sample_screener(sparse_none=False)
        stk_scr[0].ticker = "RKLB"
        stk_scr[0].company_name = "Rocket Lab"

        def _scenario():
            with mock.patch("core.screener_engine.ScreenerEngine.run_stock_screener", return_value=stk_scr), \
                 mock.patch("core.screener_engine.ScreenerEngine.run_crypto_screener", return_value=cr_scr):
                at = AppTest.from_file("app.py", default_timeout=60)
                at.session_state["custody_auto_synced_boot"] = True
                at.run()
                self.assertFalse(at.exception, f"Boot failed: {at.exception}")

                # Send non-watchlist equity RKLB to Tab 4
                at.selectbox(key="scr_send_dd_select").set_value("RKLB").run()
                at.button(key="btn_scr_send_dd").click().run()
                self.assertFalse(at.exception, f"btn_scr_send_dd RKLB failed: {at.exception}")
                self.assertEqual(at.session_state["deep_dive_ticker"], "RKLB")
                self.assertEqual(at.session_state["deep_dive_typed_tk"], "RKLB")
                self.assertEqual(at.session_state["ex_doc_ticker"], "RKLB")
                self.assertTrue(at.session_state["ex_doc_kind"].startswith("Equity"))

                # Send crypto candidate PENDLE-USD to Tab 4
                at.selectbox(key="scr_send_dd_select").set_value("PENDLE-USD").run()
                at.button(key="btn_scr_send_dd").click().run()
                self.assertFalse(at.exception, f"btn_scr_send_dd PENDLE-USD failed: {at.exception}")
                self.assertEqual(at.session_state["deep_dive_ticker"], "PENDLE-USD")
                self.assertEqual(at.session_state["ex_doc_ticker"], "PENDLE-USD")
                self.assertTrue(at.session_state["ex_doc_kind"].startswith("Crypto"))

                # Filter down to 0 candidates without error
                at.slider(key="scr_filter_min_score").set_value(100).run()
                self.assertFalse(at.exception, f"scr_filter_min_score=100 failed: {at.exception}")

        self._run_with_patches(patches, _scenario)

    def test_8_tab5_notifier_null_json_save_leverage_crud_and_hard_split(self) -> None:
        pe = PortfolioEngine(config_path=self.tmp_cfg_path)
        for a in pe.get_all_assets():
            pe.delete_asset(a["ticker"])
        # Non-multiple-of-5 hard asset weight (73.0%) to test tab4_hard_split_pct slider
        pe.upsert_asset("NVDA", "Nvidia", "Stock", "High-Growth Tech & AI Infra", 73.0, 120.0, True, role_description="AI")
        pe.upsert_asset("BTC-USD", "Bitcoin", "Crypto", "Bitcoin Sovereign PoW Reserve", 27.0, 60000.0, True, role_description="BTC")

        with open(self.tmp_notif_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "enabled": None,
                    "schedule_time": None,
                    "channel_type": None,
                    "telegram_bot_token": None,
                    "telegram_chat_id": None,
                    "discord_webhook_url": None,
                    "enable_ai_briefing": None,
                    "vix_alert_threshold": None,
                    "drift_alert_threshold_pp": None,
                    "btc_nupl_buy_threshold": None,
                    "dcf_upside_alert_pct": None,
                },
                f,
            )

        orig_bn_init = BackgroundNotifierEngine.__init__
        tmp_notif_path = self.tmp_notif_path

        def _isolated_bn_init(self_bn, config_path: str = "") -> None:
            orig_bn_init(self_bn, config_path=tmp_notif_path)

        # Build patches without mocking load_config/load_settings so real JSON null handling runs
        patches = [
            p
            for p in self._build_app_patches(sparse_none=False)
            if getattr(p, "attribute", "") not in ("load_config", "load_settings")
        ]
        patches.extend([
            mock.patch("core.background_notifier.BackgroundNotifierEngine.__init__", _isolated_bn_init),
            mock.patch("core.background_notifier.BackgroundNotifierEngine._register_windows_task", return_value=(True, "Mocked")),
            mock.patch("core.background_notifier.BackgroundNotifierEngine._unregister_windows_task", return_value=(True, "Mocked")),
        ])

        def _scenario():
            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.run()
            self.assertFalse(at.exception, f"Null notifier_config.json boot failed: {at.exception}")

            # Save notifier settings + preview briefing
            at.text_input(key="notif_sched_time_input").input("07:45").run()
            at.button(key="btn_save_notifier_settings").click().run()
            self.assertFalse(at.exception, f"btn_save_notifier_settings failed: {at.exception}")
            at.button(key="btn_preview_briefing").click().run()
            self.assertFalse(at.exception, f"btn_preview_briefing failed: {at.exception}")

            # Switch inflow mode to Custom (73% non-step-5), adjust slider, toggle back to Auto -> Custom
            at.radio(key="tab4_inflow_mode").set_value(
                "Custom Category Split (Hard Assets % vs. Crypto %)"
            ).run()
            self.assertFalse(at.exception, f"Custom mode with 73% failed: {at.exception}")
            at.slider(key="tab4_hard_split_pct").set_value(60).run()
            at.radio(key="tab4_inflow_mode").set_value("Auto — Underweight Drift (Shannon Pure)").run()
            at.radio(key="tab4_inflow_mode").set_value(
                "Custom Category Split (Hard Assets % vs. Crypto %)"
            ).run()
            self.assertFalse(at.exception, f"Mode toggle failed: {at.exception}")

            # Upsert high-debt facility ($60,000 => 60% LTV > 35% slider max), apply real LTV, then delete facility
            debt_ni = [n for n in at.number_input if "Debt Balance" in n.label][0]
            debt_ni.set_value(60_000.0).run()
            form_btn = [b for b in at.button if "Save / Update Debt Facility" in b.label][0]
            form_btn.click().run()
            self.assertFalse(at.exception, f"form_upsert_leverage failed: {at.exception}")
            at.button(key="btn_use_real_ltv").click().run()
            self.assertFalse(at.exception, f"btn_use_real_ltv clamped failed: {at.exception}")
            self.assertEqual(int(at.session_state["tab4_sim_ltv_pct"]), 35)
            at.button(key="btn_del_facility").click().run()
            self.assertFalse(at.exception, f"btn_del_facility failed: {at.exception}")

        self._run_with_patches(patches, _scenario)

    def test_9_tab6_quick_prompts_error_and_unavailable_rendering(self) -> None:
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)

        def _scenario():
            with mock.patch("core.ai_analyst.InstitutionalAIAnalyst.is_available", return_value=(False, "GEMINI_API_KEY missing")):
                at_off = AppTest.from_file("app.py", default_timeout=60)
                at_off.session_state["custody_auto_synced_boot"] = True
                at_off.run()
                self.assertFalse(at_off.exception, f"Tab 6 unavailable boot failed: {at_off.exception}")
                for k in ("qp_port", "qp_shannon", "qp_ltv", "qp_screen", "qp_dd_active"):
                    self.assertTrue(at_off.button(key=k).disabled)

            st.cache_data.clear()
            with mock.patch("core.ai_analyst.InstitutionalAIAnalyst.is_available", return_value=(True, "Ready")), \
                 mock.patch(
                     "core.ai_analyst.InstitutionalAIAnalyst.ask",
                     side_effect=[
                         AnalystTurnResult(answer_text="Audit OK.", conversation_id="c1", tools_invoked=["get_portfolio_snapshot"], model_used="gemini-3.8-flash"),
                         AnalystTurnResult(answer_text="Shannon OK.", conversation_id="c1", tools_invoked=["simulate_shannon_inflow"], model_used="gemini-3.8-flash"),
                         AnalystTurnResult(answer_text="LTV OK.", conversation_id="c1", tools_invoked=["simulate_ltv_stress_test"], model_used="gemini-3.8-flash"),
                         AnalystTurnResult(answer_text="Screener OK.", conversation_id="c1", tools_invoked=["run_opportunity_screener"], model_used="gemini-3.8-flash"),
                         AnalystTurnResult(answer_text="", error="HTTP 429 Quota Exceeded", tools_invoked=[], model_used="gemini-3.8-flash"),
                     ],
                 ):
                at_on = AppTest.from_file("app.py", default_timeout=60)
                at_on.session_state["custody_auto_synced_boot"] = True
                at_on.run()
                self.assertFalse(at_on.exception, f"Tab 6 available boot failed: {at_on.exception}")
                for k in ("qp_port", "qp_shannon", "qp_ltv", "qp_screen", "qp_dd_active"):
                    at_on.button(key=k).click().run()
                    self.assertFalse(at_on.exception, f"{k} click failed: {at_on.exception}")
                self.assertEqual(len(at_on.session_state["ai_chat_history"]), 10)
                at_on.button(key="btn_reset_ai_chat").click().run()
                self.assertFalse(at_on.exception, f"btn_reset_ai_chat failed: {at_on.exception}")
                self.assertEqual(at_on.session_state["ai_chat_history"], [])

        self._run_with_patches(patches, _scenario)

    def test_10_tab1_sidebar_preset_fx_none_and_pdf_compile_flows(self) -> None:
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)

        def _scenario():
            with mock.patch("core.pdf_exporter.InstitutionalPDFExporter.generate_pdf_bytes", return_value=b"%PDF-1.4 mock"), \
                 mock.patch("core.pdf_exporter.InstitutionalPDFExporter.generate_screener_pdf_bytes", return_value=b"%PDF-1.4 scr"), \
                 mock.patch("core.pdf_exporter.InstitutionalPDFExporter.generate_deep_dive_pdf_bytes", return_value=b"%PDF-1.4 dd"), \
                 mock.patch("core.live_quant_fetcher.fetch_live_currency_rate", return_value=None):
                at = AppTest.from_file("app.py", default_timeout=60)
                at.session_state["custody_auto_synced_boot"] = True
                at.run()
                self.assertFalse(at.exception, f"Boot failed: {at.exception}")

                # Fiscal preset changes sidebar_tax_rate_input pre-widget
                at.selectbox(key="sidebar_fiscal_preset").set_value("Tax-Free Jurisdiction (0% — UAE / SG / CH)").run()
                self.assertFalse(at.exception, f"sidebar_fiscal_preset failed: {at.exception}")
                self.assertEqual(float(at.session_state["sidebar_tax_rate_input"]), 0.0)

                # Currency switch to EUR when FX rate returns None
                eur_opt = [o for o in GLOBAL_CURRENCY_OPTIONS.keys() if o.startswith("EUR")][0]
                at.selectbox(key="sidebar_display_ccy").set_value(eur_opt).run()
                self.assertFalse(at.exception, f"sidebar_display_ccy None FX failed: {at.exception}")

                # Compile full portfolio PDF via sidebar button, then switch to Single Portfolio Asset scope
                at.button(key="btn_sidebar_compile_pdf").click().run()
                self.assertFalse(at.exception, f"btn_sidebar_compile_pdf failed: {at.exception}")
                at.radio(key="master_report_scope_radio").set_value(
                    "🎯 Single Portfolio Asset Master 360° (Position Decision Mode)"
                ).run()
                self.assertFalse(at.exception, f"master_report_scope_radio failed: {at.exception}")
                at.selectbox(key="master_focus_ticker_select").set_value("BTC-USD").run()
                at.button(key="btn_main_compile_pdf").click().run()
                self.assertFalse(at.exception, f"Single asset compile PDF failed: {at.exception}")

                # Compile Tab 3 Screener PDF & Tab 4 Deep Dive PDF
                at.button(key="btn_compile_screener_pdf").click().run()
                self.assertFalse(at.exception, f"btn_compile_screener_pdf failed: {at.exception}")
                at.button(key="btn_compile_dd_NVDA").click().run()
                self.assertFalse(at.exception, f"btn_compile_dd_NVDA failed: {at.exception}")

        self._run_with_patches(patches, _scenario)

    def test_11_bug_ui_1_tab2_crud_avg_px_over_500k(self) -> None:
        """Regression for BUG-UI-1: loading an asset with avg_buy_price > 500k (e.g. BRK-A) must not raise."""
        self._seed_isolated_portfolio()
        pe = PortfolioEngine(config_path=self.tmp_cfg_path)
        pe.upsert_asset(
            ticker="BRK-A",
            name="Berkshire Hathaway Class A",
            asset_class_ui="Stock",
            sector_ui="Big Tech Cash Cow / Monopoly",
            target_weight_pct=5.0,
            avg_buy_price=725_000.0,
            ltv_turbo_eligible=True,
            role_description="High-share-price conglomerate",
        )
        patches = self._build_app_patches(sparse_none=False)

        def _scenario():
            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.run()
            self.assertFalse(at.exception, f"Boot failed: {at.exception}")
            brk_opt = [o for o in at.selectbox(key="crud_load_selector").options if o.startswith("BRK-A")][0]
            at.selectbox(key="crud_load_selector").set_value(brk_opt).run()
            self.assertFalse(at.exception, f"BUG-UI-1 regressed: {at.exception}")
            self.assertAlmostEqual(float(at.session_state["crud_avg_px"]), 725_000.0, places=2)

        self._run_with_patches(patches, _scenario)

    def test_12_bug_ui_2_tab5_weighted_liq_ltv_none(self) -> None:
        """Regression for BUG-UI-2: weighted_liq_ltv_pct=None must render Health Factor as N/A without TypeError."""
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)
        orig_compute = PortfolioEngine.compute_real_leverage_summary

        def _none_liq(self_pe, capital_usd, positions=None):
            res = orig_compute(self_pe, capital_usd, positions=positions)
            res["weighted_liq_ltv_pct"] = None
            return res

        def _scenario():
            with mock.patch.object(PortfolioEngine, "compute_real_leverage_summary", _none_liq):
                at = AppTest.from_file("app.py", default_timeout=60)
                at.session_state["custody_auto_synced_boot"] = True
                at.run()
                self.assertFalse(at.exception, f"BUG-UI-2 regressed: {at.exception}")
                rendered = "\n".join(m.value for m in at.markdown)
                self.assertIn("Estimated Health Factor", rendered)

        self._run_with_patches(patches, _scenario)

    def test_13_bug_ui_3_tab3_none_moat_and_whitepaper(self) -> None:
        """Regression for BUG-UI-3: None moat_and_catalysts / whitepaper_and_dao must not crash Tab 3."""
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)
        stk_scr, cr_scr = _make_sample_screener(sparse_none=False)
        stk_scr[0].moat_and_catalysts = None  # type: ignore[assignment]
        cr_scr[0].whitepaper_and_dao = None  # type: ignore[assignment]

        def _scenario():
            with mock.patch("core.screener_engine.ScreenerEngine.run_stock_screener", return_value=stk_scr), \
                 mock.patch("core.screener_engine.ScreenerEngine.run_crypto_screener", return_value=cr_scr):
                at = AppTest.from_file("app.py", default_timeout=60)
                at.session_state["custody_auto_synced_boot"] = True
                at.run()
                self.assertFalse(at.exception, f"BUG-UI-3 regressed: {at.exception}")

        self._run_with_patches(patches, _scenario)

    def test_14_bug_ui_4_tab5_notifier_out_of_range_thresholds(self) -> None:
        """Regression for BUG-UI-4: out-of-range notifier_config.json thresholds must clamp cleanly."""
        self._seed_isolated_portfolio()
        with open(self.tmp_notif_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "vix_alert_threshold": 5.0,
                    "drift_alert_threshold_pp": 0.1,
                    "btc_nupl_buy_threshold": 1.5,
                    "dcf_upside_alert_pct": 1.0,
                },
                f,
            )

        orig_bn_init = BackgroundNotifierEngine.__init__
        tmp_notif_path = self.tmp_notif_path

        def _isolated_bn_init(self_bn, config_path: str = "") -> None:
            orig_bn_init(self_bn, config_path=tmp_notif_path)

        patches = [
            p
            for p in self._build_app_patches(sparse_none=False)
            if getattr(p, "attribute", "") not in ("load_config", "load_settings")
        ]
        patches.append(mock.patch("core.background_notifier.BackgroundNotifierEngine.__init__", _isolated_bn_init))

        def _scenario():
            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.run()
            self.assertFalse(at.exception, f"BUG-UI-4 regressed: {at.exception}")
            self.assertEqual(float(at.number_input(key="notif_tr_vix_input").value), 15.0)
            self.assertEqual(float(at.number_input(key="notif_tr_drift_input").value), 0.5)
            self.assertEqual(float(at.number_input(key="notif_tr_nupl_input").value), 0.6)
            self.assertEqual(float(at.number_input(key="notif_tr_dcf_input").value), 5.0)

        self._run_with_patches(patches, _scenario)

    def test_15_bug_ui_5_sidebar_custody_none_nav_and_cash(self) -> None:
        """Regression for BUG-UI-5: ok=True custody result with None total_nav_usd/stablecoin_cash_usd must not crash."""
        self._seed_isolated_portfolio()
        patches = self._build_app_patches(sparse_none=False)

        def _scenario():
            at = AppTest.from_file("app.py", default_timeout=60)
            at.session_state["custody_auto_synced_boot"] = True
            at.session_state["custody_auto_sync_result"] = SimpleNamespace(
                ok=True,
                source_summary="MockIBKR",
                total_nav_usd=None,
                stablecoin_cash_usd=None,
                positions=[],
                error_message="",
            )
            at.run()
            self.assertFalse(at.exception, f"BUG-UI-5 regressed: {at.exception}")

        self._run_with_patches(patches, _scenario)


if __name__ == "__main__":
    unittest.main()
