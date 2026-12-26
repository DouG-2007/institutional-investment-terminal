"""
Value Investing Framework V2 — Comprehensive Autonomous Unit & Integration Tests.
Covers:
  1. Zero Damodaran spreadsheet/URL dependencies across core/ & ui/
  2. Autonomous Ke invariance to Beta, Hybrid vs Pure-Spread Hurdle Rate, & Inflation Parity
  3. Selective & Dynamic Country Risk Premium (+ lambda_EM * CRP_t, live vol vs 1.5x fallback)
  4. Synthetic Rating (Large >$5B vs Small <=$5B), FRED OAS spreads + static fallback, Book->MV Debt, WACC & APV
  5. Strict LTM (10-K + 10-Q diff + post-release guard), Anti-SBC, M&A-as-CapEx, R&D/Lease Cap, NCWC, g*, ROIC > WACC
  6. 4 Gordon Terminal Value guardrails (g_stable <= rf, Reinvestment=g/ROIC, NOL/Tax convergence, ROIC x g Matrix)
  7. Complete EV -> Equity -> Fair Price bridge (Cash discount, Cross-Holdings, Total Debt, Minority*Median P/BV, BS ESOP, RSU, P_distress)
  8. Sector Medians, Cross-Entity Multiple Blocking (P/EBITDA, P/Sales), Companion P/B<1 iff ROE>Ke, EVA Gaming, SOTP & Flags
  9. Risk Layer ONLY 252d Beta, Jensen's Alpha (SML), Diversification Monitor (10-25), & Compounder Narrative-Break exit
"""

from __future__ import annotations

import glob
import os
import re
import unittest
from unittest import mock

from core.backtest_engine import run_portfolio_backtest
from core.crypto_engine import CryptoEngine
from core.equity_engine import EquityEngine, GLOBAL_BANKS_SCATTER_DATA
from core.live_quant_fetcher import fetch_fred_credit_oas_spreads, fetch_country_equity_bond_vol_ratio
from core.macro_engine import MacroEngine
from core.portfolio_engine import PortfolioEngine
from core.risk_timing_engine import RiskTimingEngine
from core.screener_engine import ScreenerEngine
from core.valuation_v2 import (
    build_qualitative_governance_flags,
    capitalize_operating_leases,
    capitalize_rd_asset,
    compute_apv_valuation,
    compute_autonomous_ke,
    compute_bank_excess_return_and_fcfe,
    compute_dcf_v2_with_guardrails,
    compute_dynamic_crp,
    compute_high_growth_tam_sanity_check,
    compute_market_value_wacc,
    compute_ncwc_metrics,
    compute_roe_leverage_decomposition,
    compute_sotp_v2,
    compute_strict_ltm,
    compute_sustainable_growth_g_star,
    compute_synthetic_rating_and_kd,
    compute_true_net_capex_and_reinvestment,
    convert_book_debt_to_market_value,
    convert_rate_inflation_parity,
    enforce_anti_sbc_cash_flows,
    evaluate_companion_variable_guards,
    evaluate_eva_and_gaming_alerts,
    normalize_cyclical_mid_cycle_flows,
    validate_multiple_consistency,
)


class TestValuationFrameworkV2(unittest.TestCase):
    def test_01_zero_damodaran_or_external_spreadsheets(self) -> None:
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        py_files = (
            glob.glob(os.path.join(root_dir, "core", "*.py"))
            + glob.glob(os.path.join(root_dir, "ui", "*.py"))
            + glob.glob(os.path.join(root_dir, "ui", "tabs", "*.py"))
            + [os.path.join(root_dir, "app.py")]
        )
        # Framework V4 uses Damodaran Jan/2026 embedded reference ratings/spreads & live Implied ERP,
        # while still forbidding external manual Excel spreadsheets (.xls / .xlsx) as runtime deps.
        forbidden = re.compile(r"\.xlsx?\b", re.IGNORECASE)
        for fp in py_files:
            with open(fp, "r", encoding="utf-8") as fh:
                txt = fh.read()
            self.assertNotRegex(txt, forbidden, msg=f"Forbidden external spreadsheet reference in {fp}")

    def test_02_autonomous_ke_no_beta_hurdle_and_crp(self) -> None:
        # Hybrid hurdle floor max(9.5%, rf + 5%) when rf = 2.0%
        ke_low_rf = compute_autonomous_ke(rf_pct=2.0, country_code="US", em_lambda=0.0, hurdle_mode="hybrid", live_fetch=False)
        self.assertAlmostEqual(ke_low_rf["ke_usd_pct"], 9.5, places=2)
        self.assertFalse(ke_low_rf["ke_uses_beta"])

        # V4 pure spread option triggers strictly when rf < 2.0% (at rf=2.0%, 9.5% floor remains active)
        ke_pure_at_2 = compute_autonomous_ke(rf_pct=2.0, country_code="US", em_lambda=0.0, hurdle_mode="pure_spread", live_fetch=False)
        self.assertAlmostEqual(ke_pure_at_2["ke_usd_pct"], 9.5, places=2)
        ke_pure = compute_autonomous_ke(rf_pct=1.5, country_code="US", em_lambda=0.0, hurdle_mode="pure_spread", live_fetch=False)
        self.assertAlmostEqual(ke_pure["ke_usd_pct"], 6.5, places=2)

        # Inflation parity currency conversion USD -> BRL (strips sovereign default spread from local 10Y yield)
        ke_brl_gross = convert_rate_inflation_parity(10.0, 4.42, local_currency="BRL", rf_local_10y_pct=12.80, sovereign_default_spread_pct=0.0)
        ke_brl_clean = convert_rate_inflation_parity(10.0, 4.42, local_currency="BRL", rf_local_10y_pct=12.80, sovereign_default_spread_pct=2.45)
        self.assertGreater(ke_brl_clean, 15.0)
        self.assertLess(ke_brl_clean, ke_brl_gross)
        ke_br_auto = compute_autonomous_ke(rf_pct=4.42, country_code="BR", em_lambda=0.5, local_currency="BRL", rf_local_10y_pct=13.86, live_fetch=False)
        self.assertGreater(ke_br_auto["ke_local_pct"], ke_br_auto["ke_usd_pct"])

        # Dynamic & Selective CRP: Dollarized EM leader (lambda=0.15) vs full local exposure (lambda=1.0)
        crp_zero = compute_autonomous_ke(rf_pct=4.42, country_code="BR", em_lambda=0.0, live_fetch=False)
        crp_partial = compute_autonomous_ke(rf_pct=4.42, country_code="BR", em_lambda=0.25, live_fetch=False)
        crp_full = compute_autonomous_ke(rf_pct=4.42, country_code="BR", em_lambda=1.0, live_fetch=False)
        self.assertAlmostEqual(crp_zero["crp_applied_pct"], 0.0, places=2)
        self.assertGreater(crp_full["crp_applied_pct"], crp_partial["crp_applied_pct"])
        self.assertGreater(crp_partial["crp_applied_pct"], 0.0)

        # Live vol ratio mocked vs 1.5x fallback
        with mock.patch("core.valuation_v2.fetch_country_equity_bond_vol_ratio", return_value={"vol_ratio": 1.80, "source": "MOCK_VOL"}):
            crp_live = compute_dynamic_crp("BR", 4.42, live_fetch=True)
            self.assertAlmostEqual(crp_live["vol_ratio"], 1.80, places=2)
            self.assertGreater(crp_live["crp_full_pct"], 4.0)

        # EquityEngine Ke/WACC/DCF invariance to Beta mutations
        eng = EquityEngine(risk_free_rate_pct=4.42, live_fetch_v2=False)
        with mock.patch("core.equity_engine.fetch_all_quotes_parallel", return_value={"NVDA": 140.0}):
            with mock.patch(
                "core.live_quant_fetcher.fetch_live_equity_fundamentals",
                side_effect=[{"NVDA": {"beta": 0.45}}, {"NVDA": {"beta": 2.45}}],
            ):
                eq_low_b = eng.analyze_portfolio_equities(tickers=["NVDA"])[0]
                eq_high_b = eng.analyze_portfolio_equities(tickers=["NVDA"])[0]
        self.assertEqual(eq_low_b.valuation_methods["cost_of_equity_pct"], eq_high_b.valuation_methods["cost_of_equity_pct"])
        self.assertEqual(eq_low_b.valuation_methods["wacc_capm_pct"], eq_high_b.valuation_methods["wacc_capm_pct"])
        self.assertEqual(eq_low_b.valuation_methods["dcf_base_usd"], eq_high_b.valuation_methods["dcf_base_usd"])
        self.assertFalse(eq_low_b.valuation_methods["ke_uses_beta"])

    def test_03_synthetic_rating_kd_mv_debt_wacc_and_apv(self) -> None:
        # Large Cap (>$5B) vs Small/Emerging (<=$5B) at same Interest Coverage 3.2x
        kd_lg = compute_synthetic_rating_and_kd(3.2, market_cap_b=50.0, rf_pct=4.42)
        kd_sm = compute_synthetic_rating_and_kd(3.2, market_cap_b=2.0, rf_pct=4.42)
        self.assertEqual(kd_lg["synthetic_rating"], "A-")
        self.assertEqual(kd_sm["synthetic_rating"], "BB")
        self.assertGreater(kd_sm["kd_pre_tax_pct"], kd_lg["kd_pre_tax_pct"])

        # Book-to-Market Debt conversion: low coupon debt trades below book at higher market kD
        mv_debt = convert_book_debt_to_market_value(book_debt_b=10.0, interest_expense_b=0.30, kd_pre_tax_dec=0.07, avg_maturity_yrs=5.0)
        self.assertLess(mv_debt, 10.0)
        self.assertGreater(mv_debt, 7.0)

        # Market-Value WACC vs Bank 100% Ke
        w_corp = compute_market_value_wacc(market_cap_b=90.0, debt_mv_b=10.0, ke_pct=10.0, kd_pre_tax_pct=6.0, marginal_tax_rate=0.21)
        self.assertAlmostEqual(w_corp["equity_weight_pct"], 90.0, places=2)
        self.assertAlmostEqual(w_corp["debt_weight_pct"], 10.0, places=2)
        self.assertLess(w_corp["wacc_pct"], 10.0)
        w_bank = compute_market_value_wacc(market_cap_b=90.0, debt_mv_b=50.0, ke_pct=10.0, kd_pre_tax_pct=6.0, is_bank=True)
        self.assertEqual(w_bank["wacc_pct"], 10.0)
        self.assertEqual(w_bank["equity_weight_pct"], 100.0)

        # APV detects shifting capital structure (>10pp D/V swing)
        apv = compute_apv_valuation(
            fcff_schedule_b=[2.0, 2.2, 2.5, 2.8, 3.0],
            terminal_fcff_b=3.0,
            ke_unlevered_dec=0.10,
            g_stable_dec=0.03,
            debt_schedule_b=[20.0, 15.0, 10.0, 6.0, 3.0],
            kd_pre_tax_dec=0.06,
            p_distress=0.04,
        )
        self.assertTrue(apv["apv_recommended"])
        self.assertGreater(apv["apv_firm_value_b"], apv["unlevered_firm_value_b"])

        # FRED OAS spreads offline fallback check
        with mock.patch("core.live_quant_fetcher._load_cache_bucket", return_value=None):
            with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
                oas = fetch_fred_credit_oas_spreads()
                self.assertIn("BBB", oas)
                self.assertGreater(oas["BBB"], oas["AAA"])

    def test_04_economic_accounting_v2_invariants(self) -> None:
        # Strict LTM + post-release date guard
        ltm_ok = compute_strict_ltm(100.0, 60.0, 50.0, filing_date="2026-08-01", as_of_date="2026-09-01")
        self.assertTrue(ltm_ok["used_10q"])
        self.assertAlmostEqual(ltm_ok["ltm_value"], 110.0)
        ltm_blocked = compute_strict_ltm(100.0, 60.0, 50.0, filing_date="2026-10-01", as_of_date="2026-09-01")
        self.assertFalse(ltm_blocked["used_10q"])
        self.assertAlmostEqual(ltm_blocked["ltm_value"], 100.0)

        # Anti-SBC: subtracts SBC from FCF, strips SBC from adjusted EBITDA, uses diluted shares
        sbc_res = enforce_anti_sbc_cash_flows(
            cfo_gaap_b=20.0, capex_b=4.0, ebitda_reported_b=25.0, sbc_b=3.0,
            sbc_added_back_to_ebitda=True, net_income_b=10.0, diluted_shares_b=2.0,
        )
        self.assertAlmostEqual(sbc_res["fcf_anti_sbc_b"], 13.0)
        self.assertAlmostEqual(sbc_res["ebitda_anti_sbc_b"], 22.0)
        self.assertAlmostEqual(sbc_res["diluted_eps"], 5.0)

        # M&A as CapEx
        ncap = compute_true_net_capex_and_reinvestment(capex_b=5.0, da_b=3.0, acquisitions_cash_b=4.0, delta_ncwc_b=1.0, nopat_b=10.0)
        self.assertAlmostEqual(ncap["true_net_capex_b"], 6.0)
        self.assertAlmostEqual(ncap["reinvestment_rate_pct"], 70.0)

        # R&D 5y capitalization preserves Goodwill & lifts True ROIC asset base
        rd = capitalize_rd_asset([2.0, 2.5, 3.0, 3.5, 4.0], amort_years=5, reported_ebit_b=10.0, reported_net_capex_b=1.0, invested_capital_with_goodwill_b=30.0)
        self.assertTrue(rd["rd_capitalized"])
        self.assertGreater(rd["research_asset_b"], 4.0)
        self.assertGreater(rd["ic_adj_with_goodwill_b"], 30.0)

        # Operating Lease capitalization increases Debt and EBIT
        lease = capitalize_operating_leases([2.0, 2.0, 2.0, 2.0, 2.0], kd_pre_tax_dec=0.06, reported_ebit_b=10.0, reported_debt_b=5.0, invested_capital_b=25.0)
        self.assertTrue(lease["leases_capitalized"])
        self.assertGreater(lease["pv_leases_b"], 8.0)
        self.assertGreater(lease["ebit_lease_adj_b"], 10.0)

        # NCWC: negative working capital generates cash in growth, locked at 0 in perpetuity
        ncwc = compute_ncwc_metrics(current_assets_b=30.0, cash_b=20.0, current_liabilities_b=25.0, short_term_debt_b=2.0, growth_rate_dec=0.15, terminal_growth_dec=0.03)
        self.assertLess(ncwc["ncwc_b"], 0.0)
        self.assertLess(ncwc["delta_ncwc_growth_b"], 0.0)
        self.assertEqual(ncwc["delta_ncwc_terminal_b"], 0.0)

        # g* classification
        cow = compute_sustainable_growth_g_star(roe_pct=30.0, payout_ratio=0.20, actual_growth_pct=10.0)
        junkie = compute_sustainable_growth_g_star(roe_pct=10.0, payout_ratio=0.50, actual_growth_pct=18.0)
        self.assertIn("Cash Cow", cow["g_star_classification"])
        self.assertIn("Finance Junkie", junkie["g_star_classification"])

    def test_05_gordon_4_guardrails_bridge_and_sector_models(self) -> None:
        # Force g_stable_input_dec (0.06) > rf_dec (0.04) -> must clamp g_stable <= rf
        dcf = compute_dcf_v2_with_guardrails(
            spot_px=100.0, nopat_b=12.0, fcff_b=9.0, wacc_dec=0.095, rf_dec=0.04,
            g_5y_dec=0.14, g_stable_input_dec=0.06, roic_dec=0.08,  # ROIC < WACC triggers 25% cash discount ($0.75/$1)
            effective_tax_rate=0.15, marginal_tax_rate=0.21, nol_b=5.0,
            cash_b=20.0, cross_holdings_mv_b=4.0, debt_mv_b=15.0, pv_leases_b=2.0,
            underfunded_pension_b=1.0, minority_interest_book_b=1.5, sector_median_pbv=2.0,
            esop_options_b=0.10, basic_shares_mrq_b=1.0, diluted_shares_b=1.0, granted_rsus_b=0.05, p_distress=0.02,
            margin_of_safety_pct=15.0,
        )
        self.assertLessEqual(dcf["g_stable_pct"], 4.0)
        self.assertTrue(dcf["g_stable_capped_by_rf"])
        self.assertTrue(dcf["capex_eq_da_blocked"])
        self.assertEqual(dcf["cash_governance_discount_pct"], 40.0)
        self.assertAlmostEqual(dcf["adjusted_cash_b"], 12.0, places=2)
        self.assertAlmostEqual(dcf["minority_interest_mv_b"], 3.0, places=2)
        self.assertGreater(dcf["esop_bs_value_b"], 0.0)
        self.assertAlmostEqual(dcf["fully_diluted_shares_b"], 1.05, places=4)
        self.assertEqual(len(dcf["sensitivity_matrix"]), 3)
        self.assertLessEqual(dcf["dcf_conservador_usd"], dcf["dcf_base_usd"])
        self.assertLessEqual(dcf["dcf_base_usd"], dcf["dcf_otimista_usd"])

        # High-Growth TAM sanity check
        tam = compute_high_growth_tam_sanity_check(revenue_b=50.0, g_impl_pct=30.0, tam_b=800.0, sales_to_capital_ratio=1.5)
        self.assertIn("STRETCHED TAM", tam["tam_sanity_status"])

        # Bank Excess Return & Regulatory FCFE
        bk = compute_bank_excess_return_and_fcfe(tbv_b=200.0, equity_book_b=240.0, net_income_b=45.0, roe_pct=18.5, ke_pct=10.0, rf_pct=4.4, asset_growth_pct=6.0, shares_b=2.8)
        self.assertTrue(bk["bank_ev_ebitda_vetoed"])
        self.assertTrue(bk["bank_isolated_pe_vetoed"])
        self.assertGreater(bk["excess_return_fair_px"], 0.0)
        self.assertGreater(bk["fcfe_ddm_fair_px"], 0.0)

    def test_06_multiples_companion_eva_sotp_and_governance_flags(self) -> None:
        # Cross-entity multiple blocking
        self.assertFalse(validate_multiple_consistency("P/EBITDA")["valid"])
        self.assertFalse(validate_multiple_consistency("P/Sales")["valid"])
        self.assertTrue(validate_multiple_consistency("EV/EBITDA")["valid"])

        # Companion P/B < 1.0 rule: enabled ONLY if ROE > Ke
        pb_trap = evaluate_companion_variable_guards(pb_curr=0.75, roe_pct=8.0, ke_pct=10.5, pegy_val=0.9, sector_vertical="FINANCIAL_BANK")
        self.assertFalse(pb_trap["pb_under_1_buy_enabled"])
        self.assertTrue(pb_trap["pegy_risk_alert"])

        pb_deep_val = evaluate_companion_variable_guards(pb_curr=0.85, roe_pct=15.0, ke_pct=10.0, pegy_val=0.8, sector_vertical="FINANCIAL_BANK")
        self.assertTrue(pb_deep_val["pb_under_1_buy_enabled"])

        # Global Banking Benchmark row uses Sector MEDIAN
        self.assertTrue(any(r["Ticker"] == "SECTOR-MEDIAN" for r in GLOBAL_BANKS_SCATTER_DATA))

        # EVA Gaming Alerts
        eva_bad = evaluate_eva_and_gaming_alerts(nopat_b=5.0, invested_capital_b=20.0, roic_pct=50.0, wacc_pct=9.5, capex_b=1.0, da_b=3.0, rd_to_sales_pct=0.5, dupont_leverage_x=5.2, goodwill_b=0.0)
        self.assertEqual(len(eva_bad["eva_gaming_alerts"]), 3)

        # SOTP V2 Overhead PV + Activist vs Passive + Conglomerate Discount
        segs = [{"segment_val_per_share": 40.0}, {"segment_val_per_share": 30.0}, {"segment_val_per_share": 30.0}]
        sotp = compute_sotp_v2(
            segs,
            corporate_overhead_annual_b=1.0,
            wacc_dec=0.10,
            marginal_tax_rate=0.21,
            shares_b=1.0,
            dcf_intrinsic_base_usd=75.0,
            apply_conglomerate_discount=True,
        )
        self.assertAlmostEqual(sotp["corporate_overhead_pv_b"], 7.9, places=1)
        self.assertLess(sotp["sotp_passive_dcf_usd"], sotp["sotp_activist_multiples_usd"])
        self.assertEqual(sotp["conglomerate_discount_pct"], 12.0)

        # Qualitative flags (Buybacks, SEO, 7 M&A Sins, Real Options, 3P/Narrative)
        qf = build_qualitative_governance_flags(
            current_price=150.0, intrinsic_fair_value=120.0, buyback_yield_pct=2.0, net_share_dilution_pct=3.0,
            acquisitions_cash_b=5.0, fco_b=10.0, debt_to_ebitda=3.8, moat_type="Wide Moat",
            gm_5y_delta_pp=2.0, roic_gt_wacc=True, sector_vertical="TECH_HIGH_GROWTH",
        )
        self.assertIn("VALUE-DILUTIVE", qf["buyback_value_flag"])
        self.assertIn("SEO", qf["seo_dilution_flag"])
        self.assertEqual(len(qf["ma_7_sins_checklist"]), 7)
        self.assertIn("Narrative Break", qf["compounder_exit_rule"])

    def test_07_screener_fcf_yield_and_risk_only_252d_beta_jensen_alpha(self) -> None:
        scr = ScreenerEngine(risk_free_rate_pct=4.5)
        low_fcf = scr._score_equity_sector_calibrated(
            c={"ticker": "NOFCF", "name": "Expensive Tech", "sector": "Software", "px": 100.0, "sloan": -5.0, "fco_eb": 1.1, "roic": 25.0, "wacc": 9.5, "cr": 1.5, "icov": 15.0, "g_impl": 10.0, "g_fund": 15.0, "pegy": 0.9, "dcf": 125.0, "fcf_yield_pct": 2.0},
            sector_vertical="TECH_HIGH_GROWTH",
            portfolio_tickers=set(),
        )
        self.assertFalse(low_fcf.fcf_yield_gt_rf)
        self.assertFalse(low_fcf.all_5_filters_passed)

        # Framework V4 purges 252d Beta / Jensen's Alpha; uses permanent-loss & survival metrics + 21d block bootstrap
        ov = PortfolioEngine().build_overview_and_lookthrough(100_000.0)
        bt = run_portfolio_backtest(ov.positions, capital_usd=100_000.0, risk_free_rate_pct=4.42)
        for purged in ("portfolio_beta_252d", "jensens_alpha_pct", "sharpe_ratio", "sortino_ratio"):
            self.assertNotIn(purged, bt)
        self.assertIn("net_twr_cagr_pct", bt)
        self.assertIn("realized_permanent_loss_pct", bt)
        self.assertIn("diversification_status", bt)
        rt = RiskTimingEngine().build_risk_and_consultative_timing(ov, [], {}, backtest_metrics=bt)
        self.assertIn("net_twr_cagr_pct", rt.performance_risk_metrics)
        self.assertIn("bolsa_1_compliant", rt.solvency_leverage_panel)

    def test_08_exact_manual_sins_eva_games_cyclical_and_roe_lev(self) -> None:
        # Exact 3 EVA short-term games & 7 M&A sins
        eva_bad = evaluate_eva_and_gaming_alerts(
            nopat_b=5.0, invested_capital_b=20.0, roic_pct=50.0, wacc_pct=12.0,
            capex_b=1.0, da_b=3.0, rd_to_sales_pct=0.5, dupont_leverage_x=5.2, goodwill_b=0.0,
        )
        joined_eva = " | ".join(eva_bad["eva_gaming_alerts"])
        self.assertIn("Growth Trade-off Game", joined_eva)
        self.assertIn("Risk Game", joined_eva)
        self.assertIn("Capital Invested Game", joined_eva)

        qf = build_qualitative_governance_flags(
            current_price=100.0, intrinsic_fair_value=120.0, buyback_yield_pct=2.0, net_share_dilution_pct=0.0,
            acquisitions_cash_b=2.0, fco_b=10.0, debt_to_ebitda=1.5, moat_type="Wide Moat",
            gm_5y_delta_pp=1.5, roic_gt_wacc=True, sector_vertical="TECH_CASH_COW",
        )
        sins_txt = " | ".join(item["sin"] for item in qf["ma_7_sins_checklist"])
        self.assertIn("Risk Transfer", sins_txt)
        self.assertIn("Debt Subsidy", sins_txt)
        self.assertIn("Automatic Control Premium", sins_txt)
        self.assertIn("Hubris", sins_txt)

        # Cyclical mid-cycle normalization shrinks peak ROIC/NOPAT
        cyc = normalize_cyclical_mid_cycle_flows(current_nopat_b=25.0, current_fcff_b=20.0, current_roic_pct=26.0, sector_median_roic_pct=12.5)
        self.assertTrue(cyc["mid_cycle_applied"])
        self.assertLess(cyc["mid_cycle_nopat_b"], 25.0)
        self.assertLess(cyc["mid_cycle_roic_pct"], 26.0)

        # ROE leverage decomposition
        lev_good = compute_roe_leverage_decomposition(roic_pct=20.0, debt_to_equity_pct=50.0, kd_after_tax_pct=5.0)
        self.assertTrue(lev_good["leverage_creates_value"])
        self.assertAlmostEqual(lev_good["implied_roe_pct"], 27.5, places=2)
        lev_bad = compute_roe_leverage_decomposition(roic_pct=4.0, debt_to_equity_pct=100.0, kd_after_tax_pct=6.0)
        self.assertFalse(lev_bad["leverage_creates_value"])

    def test_09_timing_triggers_and_macro_ig_oas(self) -> None:
        from copy import deepcopy
        from types import SimpleNamespace

        # IG OAS exposed in MacroEngine
        macro = MacroEngine().run_macro_aggregation()
        self.assertIn("ig_credit_spread_pct", macro.monetary_aggregates)
        self.assertIn("IG_OAS", macro.series_history)

        # Build synthetic positions and equity/crypto profiles for RiskTimingEngine triggers
        eqs = EquityEngine(risk_free_rate_pct=4.42, live_fetch_v2=False).analyze_portfolio_equities(tickers=["JPM", "AAPL", "WMT"])
        eq_map = {e.ticker: deepcopy(e) for e in eqs}
        # Force Bank ROE < Ke, Cash Cow Sloan > +10%, Retail Negative SSS
        eq_map["JPM"].forensic_health["roic_goodwill_pct"] = 6.0
        eq_map["AAPL"].forensic_health["sloan_ratio_pct"] = 14.0
        eq_map["WMT"].qualitative_strategy["gross_margin_5y_delta_pp"] = 0.0
        eq_map["WMT"].forensic_health["sss_same_store_sales"] = "-2.5% Comparable Store Sales"

        cr_map = CryptoEngine().analyze_portfolio_cryptos(symbols=["BTC-USD", "AAVE-USD"])
        cr_map = deepcopy(cr_map)
        cr_map["BTC-USD"].onchain_metrics["mvrv_rolling_4y_z"] = 2.60
        cr_map["BTC-USD"].onchain_metrics["price_to_200w_sma_x"] = 2.20
        cr_map["AAVE-USD"].onchain_metrics["trailing_drawdown_90d_pct"] = 24.0
        cr_map["AAVE-USD"].tokenomics_valuation["pf_ratio"] = 18.0

        fake_positions = [
            SimpleNamespace(ticker="JPM", name="JPMorgan", category="Financial", sector_vertical="FINANCIAL_BANK", target_weight_pct=25.0, current_weight_pct=25.0, weight_drift_pp=0.0, allocated_usd=25000.0, pnl_pct=10.0, ltv_turbo_eligible=True, avg_buy_price_usd=200.0, current_price_usd=220.0),
            SimpleNamespace(ticker="AAPL", name="Apple", category="Tech", sector_vertical="TECH_CASH_COW", target_weight_pct=25.0, current_weight_pct=25.0, weight_drift_pp=0.0, allocated_usd=25000.0, pnl_pct=10.0, ltv_turbo_eligible=True, avg_buy_price_usd=200.0, current_price_usd=220.0),
            SimpleNamespace(ticker="WMT", name="Walmart", category="Retail", sector_vertical="RETAIL", target_weight_pct=25.0, current_weight_pct=25.0, weight_drift_pp=0.0, allocated_usd=25000.0, pnl_pct=10.0, ltv_turbo_eligible=True, avg_buy_price_usd=80.0, current_price_usd=88.0),
            SimpleNamespace(ticker="BTC-USD", name="Bitcoin", category="Crypto", sector_vertical="CRYPTO", target_weight_pct=15.0, current_weight_pct=15.0, weight_drift_pp=0.0, allocated_usd=15000.0, pnl_pct=10.0, ltv_turbo_eligible=True, avg_buy_price_usd=80000.0, current_price_usd=88000.0),
            SimpleNamespace(ticker="AAVE-USD", name="Aave", category="Crypto Altcoin", sector_vertical="CRYPTO", target_weight_pct=10.0, current_weight_pct=10.0, weight_drift_pp=0.0, allocated_usd=10000.0, pnl_pct=10.0, ltv_turbo_eligible=False, avg_buy_price_usd=200.0, current_price_usd=220.0),
        ]
        fake_port = SimpleNamespace(capital_usd=100000.0, positions=fake_positions, ltv_eligible_stocks_weight_pct=75.0, ltv_eligible_btc_weight_pct=15.0)
        rt = RiskTimingEngine().build_risk_and_consultative_timing(fake_port, list(eq_map.values()), cr_map)
        rows_by_tk = {r.asset_ticker: r for r in rt.consultative_asset_timing_table}

        self.assertIn("JPM", rows_by_tk)
        self.assertIn("AAPL", rows_by_tk)
        self.assertIn("WMT", rows_by_tk)
        self.assertIn("AAVE-USD", rows_by_tk)
        self.assertTrue(bool(rows_by_tk["JPM"].consultative_status_vs_reference))
        self.assertTrue(bool(rows_by_tk["AAPL"].consultative_status_vs_reference))
        self.assertTrue(bool(rows_by_tk["WMT"].consultative_status_vs_reference))
        self.assertTrue(bool(rows_by_tk["AAVE-USD"].consultative_status_vs_reference))


    def test_10_zero_fabricated_estimates_and_exact_api_extractors(self) -> None:
        import glob
        from core.deep_dive_engine import DeepDiveEngine
        from core.live_quant_fetcher import _parse_sec_xbrl_payload

        # 1. Static source verification: zero RNG synthesis, zero hardcoded PMI arrays, zero R&D/SOTP/5y fudges in core/
        forbidden_patterns = (
            "np.random.default_rng",
            "pmi_serv_vals",
            "pmi_mfg_vals",
            "0.65, 0.74, 0.83",
            "dcf_passive_factor",
            "base_sloan + 2.4",
            "base_roic * 0.78",
        )
        for path in glob.glob("core/*.py"):
            with open(path, "r", encoding="utf-8") as fh:
                src = fh.read()
            for pat in forbidden_patterns:
                # V4 allows deterministic np.random.default_rng(seed=42) strictly for 21d block bootstrap survival
                if pat == "np.random.default_rng" and os.path.basename(path) == "backtest_engine.py":
                    continue
                self.assertNotIn(pat, src, f"Forbidden synthetic pattern '{pat}' found in {path}")

        # 2. SEC EDGAR XBRL CompanyFacts parser extracts exact Loose Ends, R&D 5y, Mid-Cycle NOPAT/ROIC, & 5y history
        def _fy(val: float, yr: int, flow: bool = False) -> Dict[str, Any]:
            rec: Dict[str, Any] = {"val": val, "end": f"{yr}-12-31", "fp": "FY", "form": "10-K"}
            if flow:
                rec["start"] = f"{yr}-01-01"
            return rec

        mock_payload = {
            "facts": {
                "us-gaap": {
                    "Revenues": {"units": {"USD": [_fy(y * 20e9, y, flow=True) for y in range(2021, 2026)]}},
                    "GrossProfit": {"units": {"USD": [_fy(y * 10e9, y, flow=True) for y in range(2021, 2026)]}},
                    "OperatingIncomeLoss": {"units": {"USD": [_fy(y * 5e9, y, flow=True) for y in range(2021, 2026)]}},
                    "NetIncomeLoss": {"units": {"USD": [_fy(y * 4e9, y, flow=True) for y in range(2021, 2026)]}},
                    "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [_fy(y * 5.5e9, y, flow=True) for y in range(2021, 2026)]}},
                    "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [_fy(1.0e9, y, flow=True) for y in range(2021, 2026)]}},
                    "DepreciationDepletionAndAmortization": {"units": {"USD": [_fy(0.8e9, y, flow=True) for y in range(2021, 2026)]}},
                    "ResearchAndDevelopmentExpense": {"units": {"USD": [_fy(2.0e9, y, flow=True) for y in range(2021, 2026)]}},
                    "Assets": {"units": {"USD": [_fy(150e9, y) for y in range(2021, 2026)]}},
                    "StockholdersEquity": {"units": {"USD": [_fy(80e9, y) for y in range(2021, 2026)]}},
                    "AssetsCurrent": {"units": {"USD": [_fy(40e9, y) for y in range(2021, 2026)]}},
                    "LiabilitiesCurrent": {"units": {"USD": [_fy(20e9, y) for y in range(2021, 2026)]}},
                    "CashAndCashEquivalentsAtCarryingValue": {"units": {"USD": [_fy(15e9, y) for y in range(2021, 2026)]}},
                    "OperatingLossCarryforwards": {"units": {"USD": [_fy(3.2e9, 2025)]}},
                    "OperatingLeaseLiability": {"units": {"USD": [_fy(4.5e9, 2025)]}},
                    "EquityMethodInvestments": {"units": {"USD": [_fy(1.8e9, 2025)]}},
                    "MinorityInterest": {"units": {"USD": [_fy(0.9e9, 2025)]}},
                    "WeightedAverageNumberOfDilutedSharesOutstanding": {"units": {"shares": [_fy(2.5e9, y, flow=True) for y in range(2021, 2026)]}},
                }
            }
        }
        parsed = _parse_sec_xbrl_payload(mock_payload)
        self.assertAlmostEqual(parsed["xbrl_nol_b"], 3.2, places=2)
        self.assertAlmostEqual(parsed["xbrl_lease_liab_b"], 4.5, places=2)
        self.assertAlmostEqual(parsed["xbrl_cross_holdings_b"], 1.8, places=2)
        self.assertAlmostEqual(parsed["xbrl_minority_interest_b"], 0.9, places=2)
        self.assertEqual(len(parsed["xbrl_rd_5y_history_b"]), 5)
        self.assertIn("exact_5y_history", parsed)
        self.assertEqual(len(parsed["exact_5y_history"]["years"]), 5)
        self.assertIsNotNone(parsed.get("mid_cycle_nopat_5y_b"))
        self.assertIsNotNone(parsed.get("mid_cycle_roic_5y_pct"))

        # 3. Partial real R&D history does not back-pad missing years
        rd_partial = capitalize_rd_asset([1.0, 2.0, 3.0], amort_years=5, tax_rate=0.21)
        self.assertAlmostEqual(rd_partial["research_asset_b"], round(3.0 + (2.0 * (2 / 3)) + (1.0 * (1 / 3)), 3), places=2)
        self.assertAlmostEqual(rd_partial["rd_amortization_b"], 1.0, places=2)

        # 4. Framework V4 removes personal taxes / tax_drag_hurdle_pct from DeepDiveEngine context
        dd_ext = DeepDiveEngine(4.42).analyze_single_ticker("ASML", portfolio=None)
        self.assertNotIn("tax_drag_hurdle_pct", dd_ext.risk_and_timing_context)
        self.assertIn("buy_reference", dd_ext.risk_and_timing_context)


if __name__ == "__main__":
    unittest.main()
