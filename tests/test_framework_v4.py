"""
Regression test suite for Value Investing Framework V4 migration invariants.
Validates:
- Macro V4 (Net Liquidity /1000 scale fix, Primary Deficit, ECY)
- Damodaran Jan/2026 synthetic ratings & spreads
- Modigliani-Miller 1963 WACC relevering
- R&D capitalization tax shield exact FCFF invariance
- V4 forensic scores (Altman Z'', Beneish M, Piotroski F, Novy-Marx GP/A, Sloan_Op)
- Consistent PEGY preserving negative net buyback yield dilution
- US ETF Weighted Harmonic P/E (incl. losses) & Avellaneda-Zhang leveraged drag
- Free 3-venue OI-Weighted Funding APR (8h×1095, 4h×2190, 1h×8760)
- Aave V3 Core AIP 536 LT=85%, LTV=81%, Bolsa 1 (VBIL/CLIP/SGOV) segregation
- Deterministic 21d Block Bootstrap survival (seed=42) & purged V2 metrics
- Exact 108/108 V4 catalog + additive 6-domain Executive Traffic-Light
- Read-only AI lockdown & zero-key graceful degradation
"""

from __future__ import annotations

import dataclasses
import os
import unittest

import numpy as np
import pandas as pd

from core.ai_analyst import build_readonly_agent_config, build_readonly_custom_tools
from core.backtest_engine import _compute_block_bootstrap_survival, _unavailable_backtest_result
from core.crypto_engine import CRYPTO_FUNDAMENTAL_KB, normalize_crypto_symbol
from core.framework_v4_catalog import (
    FRAMEWORK_V4_CATALOG,
    build_executive_traffic_light,
    evaluate_v4_108_items,
)
from core.live_quant_fetcher import compute_oi_weighted_funding_apr
from core.macro_engine import (
    _compute_net_liquidity_series_b,
    compute_excess_cape_yield_pct,
    compute_primary_deficit_pct_gdp,
)
from core.portfolio_engine import V4_US_ETF_REFERENCE, compute_v4_portfolio_governance
from core.risk_timing_engine import AAVE_V3_WBTC_LIQ_THRESHOLD, ConsultativeTimingRow
from core.valuation_v2 import (
    RATING_DISTRESS_PROB,
    capitalize_rd_asset,
    compute_altman_z_double_prime,
    compute_beneish_m_score,
    compute_consistent_pegy,
    compute_etf_harmonic_pe,
    compute_etf_hhi_and_effective_n,
    compute_leveraged_etf_drag,
    compute_market_value_wacc,
    compute_novy_marx_gpa,
    compute_piotroski_f_score,
    compute_sloan_op_and_rsst,
    select_optimal_wacc_mode,
)


class TestFrameworkV4(unittest.TestCase):
    def test_macro_net_liquidity_scale_and_fiscal_formulas(self) -> None:
        walcl = pd.Series([7_000_000.0])  # USD Millions
        tga = pd.Series([700_000.0])      # USD Millions
        rrp = pd.Series([300.0])          # USD Billions
        nl = _compute_net_liquidity_series_b(walcl, tga, rrp)
        self.assertAlmostEqual(float(nl.iloc[0]), 6000.0, places=2)

        # Primary deficit = -(overall balance + net interest)
        self.assertAlmostEqual(compute_primary_deficit_pct_gdp(-6.2, 2.9), 3.3, places=2)
        # ECY = 1/CAPE - DFII10
        self.assertAlmostEqual(compute_excess_cape_yield_pct(25.0, 2.0), 2.0, places=2)

    def test_damodaran_jan2026_spreads_and_mm63_wacc(self) -> None:
        self.assertIn("CCC", RATING_DISTRESS_PROB)
        self.assertIn("D", RATING_DISTRESS_PROB)
        low_d = compute_market_value_wacc(100.0, 10.0, ke_pct=10.0, kd_pre_tax_pct=5.5, marginal_tax_rate=0.21, ku_pct=10.0, wacc_mode="mm63")
        hi_d = compute_market_value_wacc(100.0, 80.0, ke_pct=10.0, kd_pre_tax_pct=5.5, marginal_tax_rate=0.21, ku_pct=10.0, wacc_mode="mm63")
        # Under MM63 relevered Ke strictly rises with D/E
        self.assertGreater(hi_d["ke_pct"], low_d["ke_pct"])
        self.assertEqual(low_d["wacc_formula_mode"], "MM_1963")

    def test_auto_per_company_wacc_selection_rules(self) -> None:
        # 1. Low leverage (D/V < 15%) -> Harris-Pringle, no APV flag
        r_low = select_optimal_wacc_mode(debt_to_value_pct=8.0, debt_curr_b=10.0, debt_prev_b=10.0)
        self.assertEqual(r_low["resolved_mode"], "harris_pringle")
        self.assertFalse(r_low["apv_preferred"])

        # 2. Moderate leverage with fixed dollar debt (|ΔD| <= 5%) -> MM63, no APV flag
        r_fix = select_optimal_wacc_mode(debt_to_value_pct=25.0, debt_curr_b=10.0, debt_prev_b=10.2)
        self.assertEqual(r_fix["resolved_mode"], "mm63")
        self.assertEqual(r_fix["short_tag"], "Auto→MM63")
        self.assertFalse(r_fix["apv_preferred"])

        # 3. Moderate leverage with large rebalancing debt shift -> Harris-Pringle + APV flag
        r_reb = select_optimal_wacc_mode(debt_to_value_pct=25.0, debt_curr_b=12.0, debt_prev_b=10.0)
        self.assertEqual(r_reb["resolved_mode"], "harris_pringle")
        self.assertTrue(r_reb["apv_preferred"])

        # 4. High leverage with amortizing debt (D/V > 40%, ΔD <= +5%) -> MM63 + APV flag
        r_hi = select_optimal_wacc_mode(debt_to_value_pct=50.0, debt_curr_b=45.0, debt_prev_b=50.0)
        self.assertEqual(r_hi["resolved_mode"], "mm63")
        self.assertTrue(r_hi["apv_preferred"])
        self.assertIn("APV", r_hi["short_tag"])

        # 5. Banks -> 100% Equity Ke
        r_bk = select_optimal_wacc_mode(debt_to_value_pct=70.0, is_bank=True)
        self.assertEqual(r_bk["resolved_mode"], "bank_pure_ke")
        self.assertFalse(r_bk["apv_preferred"])

        # 6. compute_market_value_wacc(..., wacc_mode="auto") returns rich metadata + manual override works
        w_auto = compute_market_value_wacc(
            75.0, 25.0, ke_pct=10.0, ku_pct=10.0, kd_pre_tax_pct=5.5,
            marginal_tax_rate=0.21, wacc_mode="auto", debt_prev_b=25.0,
        )
        self.assertEqual(w_auto["wacc_formula_mode"], "MM_1963")
        self.assertEqual(w_auto["wacc_policy_requested"], "AUTO")
        self.assertEqual(w_auto["ke_relevered_pct"], w_auto["ke_pct"])
        self.assertTrue(bool(w_auto["wacc_selection_rationale"]))

        w_hp = compute_market_value_wacc(
            75.0, 25.0, ke_pct=10.0, ku_pct=10.0, kd_pre_tax_pct=5.5,
            marginal_tax_rate=0.21, wacc_mode="harris_pringle", debt_prev_b=25.0,
        )
        self.assertEqual(w_hp["wacc_formula_mode"], "HARRIS_PRINGLE")
        self.assertEqual(w_hp["wacc_policy_requested"], "MANUAL_HARRIS_PRINGLE")
        self.assertEqual(w_hp["wacc_short_tag"], "HP")

    def test_rd_capitalization_fcff_invariance(self) -> None:
        res = capitalize_rd_asset(
            rd_history_oldest_to_newest_b=[10.0, 12.0, 14.0, 16.0, 18.0, 20.0],
            amort_years=5,
            reported_ebit_b=50.0,
            reported_net_capex_b=5.0,
            invested_capital_with_goodwill_b=200.0,
            tax_rate=0.21,
            accounting_standard="US_GAAP",
        )
        self.assertTrue(res["fcff_invariance_verified"])

    def test_v4_forensic_suite_scores_and_vetoes(self) -> None:
        # Safe Altman Z''
        z_safe = compute_altman_z_double_prime(
            working_capital_b=25.0, retained_earnings_b=40.0, ebit_b=20.0,
            book_equity_b=60.0, total_liabilities_b=40.0, total_assets_b=100.0,
        )
        self.assertGreater(z_safe["z_double_prime"], 2.60)
        self.assertFalse(z_safe["hard_veto"])
        # Distressed Altman Z'' veto (< 1.10)
        z_bad = compute_altman_z_double_prime(
            working_capital_b=-10.0, retained_earnings_b=-20.0, ebit_b=-5.0,
            book_equity_b=5.0, total_liabilities_b=95.0, total_assets_b=100.0,
        )
        self.assertTrue(z_bad["hard_veto"])

        # Beneish clean
        ben = compute_beneish_m_score(
            rev_t=100, rev_t1=90, cogs_t=50, cogs_t1=45, ar_t=10, ar_t1=9,
            ca_t=30, ca_t1=28, ppe_t=40, ppe_t1=38, da_t=5, da_t1=5,
            sga_t=15, sga_t1=14, assets_t=100, assets_t1=95, cl_t=20, cl_t1=19,
            lt_debt_t=20, lt_debt_t1=20, ni_t=15, cfo_t=18,
        )
        self.assertFalse(ben["hard_veto"])

        # Piotroski 9/9
        pio = compute_piotroski_f_score(
            ni_t=15, ni_t1=12, cfo_t=18, assets_t=100, assets_t1=95,
            lt_debt_t=20, lt_debt_t1=22, ca_t=30, cl_t=15, ca_t1=28, cl_t1=16,
            shares_t=10, shares_t1=10, gp_t=50, rev_t=100, gp_t1=44, rev_t1=90,
        )
        self.assertEqual(pio["f_score_0_9"], 9)

        # Novy-Marx GP/A & Sloan_Op
        self.assertAlmostEqual(compute_novy_marx_gpa(50.0, 100.0)["gp_to_assets"], 0.5, places=3)
        sloan = compute_sloan_op_and_rsst(10.0, 12.0, 1.0, 100.0)
        self.assertAlmostEqual(sloan["sloan_op_pct"], -1.0, places=2)

    def test_consistent_pegy_preserves_negative_dilution(self) -> None:
        clean = compute_consistent_pegy(
            sector_vertical="TECH_CASH_COW", p_fcf_post_sbc_ntm=24.0,
            g_fcf_agg_pct=10.0, div_yield_pct=2.0, net_buyback_yield_pct=0.0,
        )
        diluted = compute_consistent_pegy(
            sector_vertical="TECH_CASH_COW", p_fcf_post_sbc_ntm=24.0,
            g_fcf_agg_pct=10.0, div_yield_pct=2.0, net_buyback_yield_pct=-4.0,
        )
        self.assertAlmostEqual(clean["value"], 2.0, places=2)
        self.assertAlmostEqual(diluted["value"], 3.0, places=2)
        self.assertTrue(diluted["dilution_penalty_applied"])

    def test_etf_harmonic_pe_hhi_and_leveraged_drag(self) -> None:
        # 50% at E/P=0.10 (P/E=10) + 50% loss-making at E/P=-0.02 -> harmonic E/P=0.04 -> P/E=25.0
        self.assertAlmostEqual(compute_etf_harmonic_pe([50.0, 50.0], [0.10, -0.02]), 25.0, places=2)
        hhi = compute_etf_hhi_and_effective_n([50.0, 50.0])
        self.assertAlmostEqual(hhi["effective_n"], 2.0, places=2)
        d2 = compute_leveraged_etf_drag(2.0, 0.15, 0.05, er_k_dec=0.0095, er_1_dec=0.0015, t_years=1.0)
        self.assertLess(d2["total_drag_exact_pct"], 0.0)
        self.assertIn("VBIL", V4_US_ETF_REFERENCE)
        self.assertIn("SGOV", V4_US_ETF_REFERENCE)
        self.assertEqual(V4_US_ETF_REFERENCE["QQQ"]["er_pct"], 0.18)

    def test_multi_venue_oi_weighted_funding_apr(self) -> None:
        venues = [
            {"venue": "binance", "oi_b": 1.0, "funding_period_dec": 0.0001, "interval_hours": 8},   # 10.95% APR
            {"venue": "bybit", "oi_b": 1.0, "funding_period_dec": 0.0002, "interval_hours": 4},     # 43.80% APR
            {"venue": "hyperliquid", "oi_b": 1.0, "funding_period_dec": 0.0001, "interval_hours": 1}, # 87.60% APR
        ]
        tot_oi_b, apr_pct = compute_oi_weighted_funding_apr(venues)
        expected = round((0.0001 * 1095 + 0.0002 * 2190 + 0.0001 * 8760) / 3.0 * 100.0, 2)
        self.assertAlmostEqual(tot_oi_b, 3.0, places=3)
        self.assertAlmostEqual(apr_pct, expected, places=2)

    def test_crypto_removals_aave_85_bolsa1_and_bootstrap(self) -> None:
        self.assertEqual(normalize_crypto_symbol("MKR-USD"), "SKY-USD")
        self.assertIn("SKY-USD", CRYPTO_FUNDAMENTAL_KB)
        for removed in ("nupl", "pi_cycle_crossed", "hash_ribbon_buy_signal", "mmc_usd", "hodl_hot_waves_pct", "nvt_golden_cross", "fear_greed"):
            self.assertNotIn(removed, CRYPTO_FUNDAMENTAL_KB["BTC-USD"])

        self.assertEqual(AAVE_V3_WBTC_LIQ_THRESHOLD, 0.85)
        self.assertNotIn("tax_drag_hurdle_rate_pct", {f.name for f in dataclasses.fields(ConsultativeTimingRow)})
        gov = compute_v4_portfolio_governance([
            {"ticker": "VBIL", "category": "ETF", "sector_vertical": "OTHER", "target_weight_pct": 12.0},
            {"ticker": "AAPL", "category": "Hard-Asset Stock", "sector_vertical": "TECH_CASH_COW", "target_weight_pct": 15.0},
        ])
        self.assertTrue(gov["bolsa_1_compliant"])

        bt_u = _unavailable_backtest_result([], "offline")
        for removed in ("sharpe_ratio", "sortino_ratio", "calmar_ratio", "var_95_daily_pct", "cvar_95_daily_pct", "portfolio_beta_252d", "jensens_alpha_pct"):
            self.assertNotIn(removed, bt_u)
        self.assertIn("net_twr_cagr_pct", bt_u)
        r_s = pd.Series(np.random.default_rng(7).normal(0.0005, 0.015, 250))
        bs1 = _compute_block_bootstrap_survival(r_s, seed=42)
        bs2 = _compute_block_bootstrap_survival(r_s, seed=42)
        self.assertEqual(bs1, bs2)
        self.assertEqual(bs1["n_paths"], 500)

    def test_v4_108_catalog_and_additive_traffic_light(self) -> None:
        self.assertEqual(len(FRAMEWORK_V4_CATALOG), 108)
        self.assertEqual(sum(1 for x in FRAMEWORK_V4_CATALOG if x["priority"] == "P1"), 54)
        self.assertEqual(sum(1 for x in FRAMEWORK_V4_CATALOG if x["priority"] == "P2"), 43)
        self.assertEqual(sum(1 for x in FRAMEWORK_V4_CATALOG if x["priority"] == "P3"), 11)
        items = evaluate_v4_108_items()
        self.assertEqual(len(items), 108)
        tl = build_executive_traffic_light(items, scope="portfolio")
        self.assertEqual(len(tl["domains"]), 6)
        self.assertEqual(tl["total_items"], 108)
        self.assertEqual(tl["scope"], "portfolio")

    def test_mixed_portfolio_vs_single_asset_traffic_light_and_zero_jargon(self) -> None:
        from types import SimpleNamespace
        from core.pdf_exporter import InstitutionalPDFExporter

        eq_ok = SimpleNamespace(ticker="MSFT", is_etf=False, forensic_health={"sloan_op_pct": 1.0}, valuation_methods={})
        eq_bad = SimpleNamespace(ticker="NVDA", is_etf=False, forensic_health={"sloan_op_pct": 25.0}, valuation_methods={})
        port_mock = SimpleNamespace(positions=[
            SimpleNamespace(ticker="MSFT", target_weight_pct=90.0),
            SimpleNamespace(ticker="NVDA", target_weight_pct=10.0),
        ])
        # Portfolio scope: 1 isolated stock (10% weight) -> AMBER naming NVDA, NOT HARD_VETO
        p_items = evaluate_v4_108_items(portfolio=port_mock, equities=[eq_ok, eq_bad])
        s2_p = next(x for x in p_items if x["id"] == "S2.1-02")
        self.assertEqual(s2_p["status"], "AMBER")
        self.assertIn("NVDA", s2_p["current_value"])

        # Single-asset scope: NVDA evaluated alone -> real HARD_VETO
        dd_mock = SimpleNamespace(equity_analysis=eq_bad, crypto_profile=None, etf_structural_audit=None)
        s_items = evaluate_v4_108_items(portfolio=port_mock, deep_dive=dd_mock)
        s2_s = next(x for x in s_items if x["id"] == "S2.1-02")
        self.assertEqual(s2_s["status"], "HARD_VETO")

        # Editorial Appendix contains zero internal IDs or Framework V4 branding
        exp = InstitutionalPDFExporter()
        app_html = exp._build_v4_108_appendix_html(p_items, "MASTER PORTFOLIO REPORT")
        for forbidden in ("Framework V4", "M1.1-01", "S2.1-02", "P5.3-01", "B6-01", "AIP 536"):
            self.assertNotIn(forbidden, app_html)
        self.assertIn("APPENDIX: FULL DIAGNOSTIC CHECKLIST", app_html)

    def test_ai_readonly_lockdown_and_8th_v4_tool(self) -> None:
        tools = build_readonly_custom_tools(default_capital_usd=100_000.0)
        tool_names = [fn.__name__ for fn in tools]
        self.assertEqual(len(tool_names), 8)
        self.assertIn("get_framework_v4_audit", tool_names)

        prev = os.environ.get("GEMINI_API_KEY")
        try:
            os.environ["GEMINI_API_KEY"] = ""
            cfg = build_readonly_agent_config(api_key="", default_capital_usd=100_000.0)
            self.assertFalse(cfg.capabilities.enable_subagents)
            self.assertEqual(list(cfg.capabilities.enabled_tools), [])
        finally:
            if prev is not None:
                os.environ["GEMINI_API_KEY"] = prev
            else:
                os.environ.pop("GEMINI_API_KEY", None)

    def test_all_108_catalog_items_explicitly_mapped_and_no_none_overlap(self) -> None:
        from types import SimpleNamespace
        from core.pdf_exporter import InstitutionalPDFExporter, _fmt_etf_overlap

        # (d) Direct-only holdings must never leak literal "None"
        self.assertEqual(_fmt_etf_overlap(SimpleNamespace(overlap_sources=None)), "—")
        self.assertEqual(_fmt_etf_overlap(SimpleNamespace(overlap_sources="None")), "—")
        self.assertEqual(_fmt_etf_overlap(SimpleNamespace(overlap_sources="Direct")), "—")
        self.assertEqual(_fmt_etf_overlap(SimpleNamespace(overlap_sources="Direct + None")), "—")
        self.assertIn("VOO", _fmt_etf_overlap(SimpleNamespace(overlap_sources="Direct + VOO")))

        # (a) & (b) Explicit handlers for 24 catalog items + zero crp/lambda falsy trap
        macro_mock = SimpleNamespace(
            monetary_policy={
                "hy_credit_spread_bps": 325.0,
                "ig_credit_spread_bps": 95.0,
                "vix_current": 18.4,
                "shiller_cape": 31.2,
                "excess_cape_yield_pct": 1.85,
            },
            v4_macro_indicators={
                "M1.2-08": {"hy_oas_bps": 325.0, "ig_oas_bps": 95.0},
                "M1.2-09": {"vix": 18.4, "vix_term_ratio": 0.92},
                "M1.2-10": {"shiller_cape": 31.2, "ecy_pct": 1.85},
            },
        )
        eq_mock = SimpleNamespace(
            ticker="NVDA",
            company_name="NVIDIA Corporation",
            sector_label="Semiconductors",
            sector_vertical="TECH_GROWTH",
            is_etf=False,
            current_price=125.0,
            market_cap_b=3000.0,
            enterprise_value_b=2990.0,
            cagr_matrix_12_kpis={},
            forensic_health={
                "accounting_standard": "US GAAP",
                "dso_days": 42.0,
                "dio_days": 68.0,
                "dpo_days": 39.0,
                "goodwill_b": 4.4,
                "roic_goodwill_pct": 48.0,
                "wacc_pct": 9.5,
                "ncwc_b": 12.1,
                "nwc_contextual_verdict": "Healthy Working Capital",
                "roic_minus_wacc_spread_pp": 38.5,
                "roic_gt_wacc": True,
                "novy_marx_gpa": 0.62,
                "piotroski_passes_screener": True,
            },
            valuation_methods={
                "crp_applied_pct": 0.0,
                "em_lambda": 0.0,
                "country_code": "US",
                "apv_firm_value_b": 3010.0,
                "apv_tax_shields_b": 2.4,
                "apv_recommended": False,
                "hist_eps_cagr_5y_pct": 44.0,
                "hist_fcf_cagr_5y_pct": 41.0,
                "g_fund_sustainable_roic_rr_pct": 22.0,
                "multiple_scope_valid": True,
                "earnings_yield_ebit_ev_pct": 3.4,
            },
            qualitative_scorecard={
                "roic_cap_turnover_x": 1.85,
                "moat_classification": "Wide Moat (CUDA Ecosystem)",
                "real_options_exclusivity_flag": "AI Stack Optionality",
                "ceo_skin_in_the_game": "Founder-Led (>3% stake)",
                "ma_7_sins_checklist": {"discipline": "Pass"},
                "gross_margin_current_pct": 74.5,
                "gross_margin_5y_delta_pp": 12.0,
                "test_3p_status": "PROBABLE",
            },
            qualitative_strategy={
                "roic_op_margin_pct": 55.0,
                "roic_cap_turnover_x": 1.85,
                "moat_classification": "Wide Moat (CUDA Ecosystem)",
            },
            cagr_metrics={"eps_cagr_5y_pct": 44.0, "fcf_cagr_5y_pct": 41.0},
        )
        port_mock = SimpleNamespace(
            positions=[
                SimpleNamespace(ticker="NVDA", target_weight_pct=50.0, category="Hard-Asset Stock"),
                SimpleNamespace(ticker="VOO", target_weight_pct=50.0, category="ETF"),
            ],
            target_weight_sum_pct=100.0,
            lookthrough_holdings=[],
        )
        rt_mock = SimpleNamespace(
            adtv_liquidity_table=[{"Ticker": "NVDA", "% of ADTV": 0.02}],
        )
        dd_mock = SimpleNamespace(
            normalized_ticker="NVDA",
            asset_class="STOCK",
            framework_category_label="Hard-Asset Stock",
            in_current_portfolio=True,
            portfolio_position_info={"target_weight_pct": 50.0, "pnl_pct": 12.5},
            screener_score_0_100=88,
            regime_classification="Regime 1: Quality Compounder",
            sovereign_multiple_value="28.0x NTM P/E",
            sovereign_multiple_status="GREEN",
            automated_consultative_verdict="Accumulate on pullbacks",
            screener_filters_breakdown=[],
            related_geopolitics=[],
            related_micro_events=[],
            risk_and_timing_context={},
            equity_analysis=eq_mock,
            equity_dossier=None,
            crypto_profile=None,
            crypto_dossier=None,
            forensic_5y_history={},
            mda_quant_breakdown={},
            top_3_item1a_risks=[],
            insider_form4_summary={},
            share_count_5y_b=[],
            corporate_signal_ma=None,
            etf_structural_audit={
                "tracking_diff_bps": -3.1,
                "tracking_error_pct": 0.05,
                "aum_b": 510.0,
                "expense_ratio_pct": 0.03,
                "median_30d_spread_bps": 1.1,
            },
        )

        items = evaluate_v4_108_items(
            macro=macro_mock,
            portfolio=port_mock,
            equities=[eq_mock],
            risk_timing=rt_mock,
            deep_dive=dd_mock,
        )
        by_id = {x["id"]: x for x in items}
        target_ids = [
            "S2.2-01", "S2.2-02", "S2.2-03",
            "M1.2-08", "M1.2-09", "M1.2-10",
            "P5.2-01",
            "S2.1-01", "S2.1-04", "S2.1-06", "S2.1-07", "S2.1-15", "S2.1-16",
            "S2.3-01", "S2.3-04",
            "S2.4-01", "S2.4-02", "S2.4-03", "S2.4-04", "S2.4-05", "S2.4-06",
            "E3.1-02", "E3.1-03", "E3.1-04",
        ]
        for cid in target_ids:
            self.assertIn(cid, by_id)
            self.assertNotEqual(by_id[cid]["status"], "N/A", f"{cid} unexpectedly returned N/A")
            self.assertNotEqual(by_id[cid]["current_value"], "N/A", f"{cid} value unexpectedly N/A")

        # Explicit 0.0 CRP & lambda test
        self.assertIn("0.00%", by_id["S2.2-01"]["current_value"])
        self.assertIn("λ=0.00", by_id["S2.2-01"]["current_value"])

        # (c) Deep Dive HTML with macro & portfolio populates Macro Regime (not 0/23 or 0/24)
        html_out = InstitutionalPDFExporter().build_deep_dive_html_report(
            dd_mock, macro=macro_mock, portfolio=port_mock
        )
        self.assertIn("MACRO REGIME", html_out.upper())
        self.assertNotIn("0/23 live", html_out)
        self.assertNotIn("0/24 live", html_out)


if __name__ == "__main__":
    unittest.main()
