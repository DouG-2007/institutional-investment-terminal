"""
Milestone M6 — R2 Zero-Synthetic-Proxy & R3 PDF Null-Safety Acceptance Tests.

Verifies offline / missing-telemetry behavior across all core engines:
1. MacroEngine: None + unavailable_metrics (zero _synth_series or scalar fakes).
2. run_portfolio_backtest: None metrics + data_source="UNAVAILABLE" (zero 18.0/0.85/1.05).
3. EquityEngine.ensure_equity_in_kb & CryptoEngine.ensure_crypto_in_kb: None + data_warnings.
4. DeepDiveEngine non-KB crypto offline: None/N/A (zero 145/52/95/OpenZeppelin; fixed DeFi buy rule).
5. ScreenerEngine missing metrics fail/defer filter with N/A (fcf_yield_gt_rf=False on None).
6. RiskTimingEngine unavailable ADTV/backtest/BTC/VIX/FedFunds/Aave -> None + "N/A".
7. IntelligenceReportsEngine.fetch_live_defillama_macro_stats offline -> None (zero 118.5/21.4/178.2).
8. Zero "altman_z" keys in EQUITY_FUNDAMENTAL_KB and EXTENDED_EQUITY_KB.
9. compute_dcf_v2_with_guardrails: negative base/explicit FCFFs & $0.00 distress equity floor.
10. PDF Exporter R3 null-safety: sparse None telemetry compiles cleanly with "N/A",
    zero "altman", zero <svg>, and zero exceptions across Master, Deep Dive, and Screener PDFs.
"""

from __future__ import annotations

import os
import tempfile
import unittest
import urllib.error
from unittest import mock

import pandas as pd

from core.backtest_engine import run_portfolio_backtest
from core.crypto_engine import CRYPTO_FUNDAMENTAL_KB, CryptoEngine, CryptoFullProfile, ensure_crypto_in_kb
from core.deep_dive_engine import (
    EXTENDED_EQUITY_KB,
    DeepDiveEngine,
    DeepDiveResultBundle,
    ScreenerFilterStep,
)
from core.equity_engine import EQUITY_FUNDAMENTAL_KB, EquityEngine, EquityFullAnalysis, ensure_equity_in_kb
from core.filings_engine import CryptoDocumentaryDossier, EquityDocumentaryDossier
from core.intelligence_reports_engine import IntelligenceReportsEngine
from core.macro_engine import MacroDataBundle, MacroEngine
from core.pdf_exporter import InstitutionalPDFExporter
from core.portfolio_engine import PortfolioEngine, PortfolioOverviewBundle, PortfolioPosition
from core.risk_timing_engine import ConsultativeTimingRow, RiskLeverageTimingBundle, RiskTimingEngine
from core.screener_engine import CryptoScreenerRow, ScreenerEngine, StockScreenerRow
from core import valuation_backtest as vb
from core.valuation_v2 import (
    compute_autonomous_ke,
    compute_bank_excess_return_and_fcfe,
    compute_dcf_v2_with_guardrails,
    compute_high_growth_tam_sanity_check,
    compute_market_value_wacc,
    compute_sotp_v2,
    compute_synthetic_rating_and_kd,
    evaluate_companion_variable_guards,
)


class TestNoSyntheticProxiesAndNullSafety(unittest.TestCase):
    def test_01_macro_engine_offline_returns_none_and_no_synth_series(self) -> None:
        self.assertFalse(
            hasattr(MacroEngine, "_synth_series"),
            "MacroEngine._synth_series must be removed (zero synthetic macro curves).",
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            missing_cache = os.path.join(tmpdir, "macro_fred_cache.json")
            with mock.patch("core.macro_engine._MACRO_CACHE_PATH", missing_cache):
                with mock.patch.object(MacroEngine, "_fetch_fred_series", return_value=pd.Series(dtype=float)):
                    with mock.patch("core.macro_engine.yf.download", side_effect=RuntimeError("offline")):
                        with mock.patch("core.macro_engine.yf.Ticker", side_effect=RuntimeError("offline")):
                            with mock.patch(
                                "core.live_quant_fetcher.fetch_live_vix_and_fx",
                                return_value={"vix_current": None, "usd_brl": None},
                            ):
                                bundle = MacroEngine().run_macro_aggregation()

        # Canonical keys must stay preserved for integrity_guard.py, with unavailable scalars as None
        self.assertIn("sahm_current_pct", bundle.sahm_paired)
        self.assertIn("icsa_current", bundle.sahm_paired)
        self.assertIn("sos_current", bundle.sos_indicator)
        self.assertIn("pmi_services_current", bundle.pmi_analysis)
        self.assertIn("us10y_pct", bundle.yield_curve)
        self.assertIn("spread_10y_2y_bps", bundle.yield_curve)
        self.assertIn("vertices", bundle.yield_curve)
        self.assertIn("m2_trillions", bundle.monetary_aggregates)
        self.assertIn("dxy_current", bundle.monetary_aggregates)

        self.assertIsNone(bundle.yield_curve["us10y_pct"])
        self.assertIsNone(bundle.monetary_aggregates.get("fed_funds_rate_pct"))
        self.assertIsNone(bundle.monetary_aggregates.get("vix_current"))
        self.assertIsNone(bundle.monetary_aggregates.get("hy_credit_spread_pct"))
        self.assertIsNone(bundle.sahm_paired["sahm_current_pct"])
        self.assertIsNone(bundle.sos_indicator["sos_current"])
        self.assertIsNone(bundle.pmi_analysis["pmi_services_current"])

        # Diagnostic metadata must record unavailable metrics
        unavail = getattr(bundle, "unavailable_metrics", None) or list((getattr(bundle, "data_diagnostics", None) or {}).keys())
        self.assertTrue(unavail, "MacroEngine must expose populated unavailable_metrics / data_diagnostics when offline.")
        self.assertNotEqual(bundle.cycle_phase, "Moderate Post-Uninversion Expansion • Global M2 Liquidity Recovering")

    def test_02_backtest_engine_offline_returns_none_and_unavailable_source(self) -> None:
        pos = [
            PortfolioPosition(
                ticker="NVDA",
                name="NVIDIA",
                category="Stock",
                sector_vertical="TECH_HIGH_GROWTH",
                target_weight_pct=100.0,
                current_weight_pct=100.0,
                weight_drift_pp=0.0,
                allocated_usd=100_000.0,
                current_price_usd=130.0,
                avg_buy_price_usd=100.0,
                pnl_pct=30.0,
                pnl_usd=30_000.0,
                ltv_turbo_eligible=True,
                quantity_units=769.23,
                role_description="AI",
                yield_mechanism="Growth",
            )
        ]
        with mock.patch("core.backtest_engine._load_or_fetch_price_matrix", return_value=pd.DataFrame()):
            res = run_portfolio_backtest(pos, capital_usd=100_000.0, risk_free_rate_pct=None)

        self.assertEqual(res["data_source"], "UNAVAILABLE")
        self.assertIsNone(res["portfolio_cagr_pct"])
        self.assertIsNone(res["annualized_vol_pct"])
        self.assertIsNone(res["sharpe_ratio"])
        self.assertIsNone(res["sortino_ratio"])
        self.assertIsNone(res["max_drawdown_pct"])
        self.assertIsNone(res["calmar_ratio"])
        self.assertIsNone(res["portfolio_beta_252d"])
        self.assertIsNone(res["jensens_alpha_pct"])
        self.assertIn("diversification_status", res)

    def test_03_ensure_equity_and_crypto_in_kb_offline_no_fabricated_numbers(self) -> None:
        eq_tk = "ZZZZ_NO_SYNTH_EQ"
        cr_sym = "ZZZZ_NO_SYNTH-USD"
        try:
            with mock.patch("core.equity_engine.fetch_single_quote", return_value=(eq_tk, 0.0)):
                with mock.patch("core.equity_engine.yf.Ticker", side_effect=RuntimeError("offline")):
                    with mock.patch("core.live_quant_fetcher.fetch_live_equity_fundamentals", return_value={}):
                        ensure_equity_in_kb(eq_tk, is_etf=False)

            kb_eq = EQUITY_FUNDAMENTAL_KB[eq_tk]
            self.assertIsNone(kb_eq.get("default_px"))
            self.assertIsNone(kb_eq.get("mcap_b"))
            self.assertIsNone(kb_eq.get("sloan_pct"))
            self.assertIsNone(kb_eq.get("pe_curr"))
            self.assertTrue(kb_eq.get("data_warnings"), "Expected non-empty data_warnings for offline non-KB equity.")
            self.assertEqual(len(kb_eq.get("cagrs", {})), 12)

            # EquityEngine analysis with risk_free_rate_pct=None must not crash
            with mock.patch("core.equity_engine.fetch_all_quotes_parallel", return_value={}):
                with mock.patch("core.live_quant_fetcher.fetch_live_equity_fundamentals", return_value={}):
                    eq_res = EquityEngine(risk_free_rate_pct=None, live_fetch_v2=False).analyze_portfolio_equities(tickers=[eq_tk])
            self.assertEqual(len(eq_res), 1)
            self.assertIsNone(eq_res[0].current_price)
            self.assertIsNone(eq_res[0].valuation_methods.get("dcf_base_usd"))

            with mock.patch("core.crypto_engine.fetch_single_quote", return_value=(cr_sym, 0.0)):
                with mock.patch("core.crypto_engine.yf.Ticker", side_effect=RuntimeError("offline")):
                    with mock.patch("core.live_quant_fetcher.fetch_live_crypto_metrics", return_value={}):
                        ensure_crypto_in_kb(cr_sym)

            kb_cr = CRYPTO_FUNDAMENTAL_KB[cr_sym]
            self.assertIsNone(kb_cr.get("default_px"))
            self.assertIsNone(kb_cr.get("mvrv_z"))
            self.assertIsNone(kb_cr.get("nupl"))
            self.assertIsNone(kb_cr.get("protocol_fees_annual_m"))
            self.assertIsNone(kb_cr.get("unlock_pct_of_circ"))

            with mock.patch("core.crypto_engine.fetch_all_quotes_parallel", return_value={}):
                with mock.patch("core.live_quant_fetcher.fetch_live_crypto_metrics", return_value={}):
                    with mock.patch("core.live_quant_fetcher.download_daily_close_series_with_binance_fallback", return_value={}):
                        cr_res = CryptoEngine().analyze_portfolio_cryptos(symbols=[cr_sym])
            self.assertIn(cr_sym, cr_res)
            self.assertIsNone(cr_res[cr_sym].spot_price_usd)
            self.assertIsNone(cr_res[cr_sym].onchain_metrics["mvrv_z_score"])
        finally:
            EQUITY_FUNDAMENTAL_KB.pop(eq_tk, None)
            CRYPTO_FUNDAMENTAL_KB.pop(cr_sym, None)

    def test_04_deep_dive_non_kb_crypto_offline_no_fake_github_sniffer_or_nupl_gate(self) -> None:
        cr_sym = "ZZZZDD-USD"
        try:
            with mock.patch("core.crypto_engine.fetch_single_quote", return_value=(cr_sym, 0.0)):
                with mock.patch("core.crypto_engine.fetch_all_quotes_parallel", return_value={}):
                    with mock.patch("core.crypto_engine.yf.Ticker", side_effect=RuntimeError("offline")):
                        with mock.patch("core.live_quant_fetcher.fetch_live_crypto_metrics", return_value={}):
                            with mock.patch("core.live_quant_fetcher.download_daily_close_series_with_binance_fallback", return_value={}):
                                dd = DeepDiveEngine(risk_free_rate_pct=None).analyze_single_ticker(cr_sym)

            self.assertEqual(dd.asset_class, "CRYPTO")
            self.assertIsNotNone(dd.crypto_dossier)
            self.assertIsNone(dd.crypto_dossier.github_commits_4w)
            self.assertIsNone(dd.crypto_dossier.github_active_devs_monthly)
            self.assertIsNone(dd.crypto_dossier.token_sniffer_score)
            self.assertIsNone(dd.crypto_dossier.skin_in_the_game_locked_pct)
            self.assertNotIn("OpenZeppelin", dd.crypto_dossier.audit_firms)

            # Verify DeFi buy rule matches GEMINI.md §4.6 (zero deprecated NUPL < 0.0 gate)
            buy_ref = str((dd.risk_and_timing_context or {}).get("buy_reference", ""))
            if buy_ref:
                self.assertIn("BTC <= 1.05x 200W SMA", buy_ref)
                self.assertNotIn("NUPL < 0.0", buy_ref)
        finally:
            CRYPTO_FUNDAMENTAL_KB.pop(cr_sym, None)

    def test_05_screener_missing_metrics_fail_with_na_and_no_auto_pass_fcf(self) -> None:
        scr = ScreenerEngine(risk_free_rate_pct=4.42)
        incomplete_candidate = {
            "ticker": "MISS",
            "name": "Missing Telemetry Corp",
            "sector": "Technology",
            "sector_vertical": "TECH_HIGH_GROWTH",
            "country": "US",
            "px": None,
            "mcap_b": None,
            "sloan": None,
            "fco_eb": None,
            "roic": None,
            "wacc": None,
            "cr": None,
            "icov": None,
            "g_impl": None,
            "g_fund": None,
            "pegy": None,
            "dcf": None,
            "sotp": None,
            "fcf_b": None,
            "fcf_yield_pct": None,
        }
        row = scr._score_equity_sector_calibrated(
            c=incomplete_candidate,
            sector_vertical="TECH_HIGH_GROWTH",
            portfolio_tickers=set(),
        )
        self.assertFalse(row.fcf_yield_gt_rf, "Non-bank with fcf_yield_pct=None must NOT auto-pass fcf_yield_gt_rf.")
        self.assertFalse(row.all_5_filters_passed)
        self.assertEqual(row.filters_passed_count, 0)
        self.assertIsNone(row.sloan_ratio_pct)
        self.assertIsNone(row.mcap_b)
        self.assertIsNone(row.dcf_fair_mos10_usd)
        for step in row.filter_breakdown:
            self.assertFalse(step["passed"])
            self.assertIn("N/A", f"{step['value']} {step['reason']}")

        # Also test risk_free_rate_pct=None
        scr_no_rf = ScreenerEngine(risk_free_rate_pct=None)
        row_no_rf = scr_no_rf._score_equity_sector_calibrated(
            c={**incomplete_candidate, "fcf_yield_pct": 6.0},
            sector_vertical="TECH_HIGH_GROWTH",
            portfolio_tickers=set(),
        )
        self.assertFalse(row_no_rf.fcf_yield_gt_rf, "When rf_pct is None, fcf_yield_gt_rf must evaluate to False.")

    def test_06_risk_timing_engine_unavailable_telemetry_returns_none_and_na(self) -> None:
        port = PortfolioOverviewBundle(
            capital_usd=100_000.0,
            total_crypto_pct=25.0,
            total_hard_assets_pct=75.0,
            target_weight_sum_pct=100.0,
            is_weight_valid_100=True,
            weight_validation_message="OK",
            ltv_eligible_stocks_weight_pct=75.0,
            ltv_eligible_btc_weight_pct=25.0,
            total_portfolio_pnl_usd=0.0,
            total_portfolio_pnl_pct=0.0,
            effective_gross_exposure_pct=100.0,
            positions=[
                PortfolioPosition(
                    ticker="NVDA",
                    name="NVIDIA",
                    category="Stock",
                    sector_vertical="TECH_HIGH_GROWTH",
                    target_weight_pct=75.0,
                    current_weight_pct=75.0,
                    weight_drift_pp=0.0,
                    allocated_usd=75_000.0,
                    current_price_usd=130.0,
                    avg_buy_price_usd=100.0,
                    pnl_pct=30.0,
                    pnl_usd=17_300.0,
                    ltv_turbo_eligible=True,
                    quantity_units=576.9,
                    role_description="AI",
                    yield_mechanism="Growth",
                ),
                PortfolioPosition(
                    ticker="BTC-USD",
                    name="Bitcoin",
                    category="Crypto BTC",
                    sector_vertical="CRYPTO_SOV",
                    target_weight_pct=25.0,
                    current_weight_pct=25.0,
                    weight_drift_pp=0.0,
                    allocated_usd=25_000.0,
                    current_price_usd=90_000.0,
                    avg_buy_price_usd=60_000.0,
                    pnl_pct=50.0,
                    pnl_usd=8_333.0,
                    ltv_turbo_eligible=True,
                    quantity_units=0.277,
                    role_description="Sov",
                    yield_mechanism="None",
                ),
            ],
            lookthrough_holdings=[],
            sector_exposure_summary=[],
        )
        unavail_bt = {
            "data_source": "UNAVAILABLE",
            "sharpe_ratio": None,
            "sortino_ratio": None,
            "portfolio_cagr_pct": None,
            "max_drawdown_pct": None,
            "calmar_ratio": None,
            "portfolio_beta_252d": None,
            "jensens_alpha_pct": None,
            "per_asset_beta_252d": {},
            "period_days": 0,
        }
        with mock.patch("core.risk_timing_engine.fetch_live_aave_v3_usdc_borrow_rate", return_value=(None, "UNAVAILABLE")):
            with mock.patch("core.risk_timing_engine.fetch_live_sp500_pe", return_value=(None, "UNAVAILABLE")):
                rt = RiskTimingEngine().build_risk_and_consultative_timing(
                    portfolio=port,
                    equities=[],
                    cryptos={},
                    fed_funds_rate_pct=None,
                    shiller_cape=None,
                    vix_current=None,
                    backtest_metrics=unavail_bt,
                    live_adtv_map_m={},
                    aave_v3_borrow_rate_pct=None,
                )

        prm = rt.performance_risk_metrics
        self.assertIsNone(prm["sharpe_ratio"])
        self.assertIsNone(prm["sortino_ratio"])
        self.assertIsNone(prm["portfolio_cagr_est_pct"])
        self.assertIsNone(prm["portfolio_beta_252d"])
        self.assertIsNone(rt.vix_indicator["vix_current"])
        for row in rt.adtv_liquidity_table:
            self.assertIsNone(row["Average Daily ADTV ($M)"])
            self.assertIsNone(row["% do ADTV"])
            self.assertIn("N/A", row["Status Slippage"])

    def test_07_defillama_macro_stats_offline_returns_none(self) -> None:
        eng = IntelligenceReportsEngine()
        with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
            stats = eng.fetch_live_defillama_macro_stats()

        self.assertIsNone(stats["total_defi_tvl_b"])
        self.assertIsNone(stats["eth_tvl_share_pct"])
        self.assertIsNone(stats["sol_tvl_share_pct"])
        self.assertIsNone(stats["aave_tvl_b"])
        self.assertIsNone(stats["stablecoin_mcap_b"])
        self.assertIsNone(stats["dex_24h_vol_b"])
        self.assertIsNone(stats["dex_to_cex_spot_pct"])

        cycle_rows = eng.build_defi_cycle_indicators({})
        self.assertTrue(cycle_rows)
        self.assertTrue(any("N/A" in r.current_reading for r in cycle_rows))

    def test_08_zero_altman_z_keys_in_all_equity_kbs(self) -> None:
        for tk, kb in EQUITY_FUNDAMENTAL_KB.items():
            self.assertNotIn("altman_z", kb, f"Found forbidden 'altman_z' in EQUITY_FUNDAMENTAL_KB[{tk}]")
        for tk, kb in EXTENDED_EQUITY_KB.items():
            self.assertNotIn("altman_z", kb, f"Found forbidden 'altman_z' in EXTENDED_EQUITY_KB[{tk}]")

    def test_09_dcf_v2_allows_negative_explicit_fcff_and_zero_dollar_distress_floor(self) -> None:
        # Case A: Negative early-year FCFF with NOL shield and high debt -> distressed equity value can hit $0.00
        res_distressed = compute_dcf_v2_with_guardrails(
            spot_px=5.0,
            nopat_b=-1.0,
            fcff_b=-2.5,
            wacc_dec=0.11,
            rf_dec=0.044,
            g_5y_dec=0.12,
            g_stable_input_dec=0.03,
            roic_dec=0.12,
            roic_stable_dec=0.14,
            nol_b=3.0,
            cash_b=0.5,
            debt_mv_b=25.0,
            diluted_shares_b=1.0,
            p_distress=0.5,
        )
        self.assertEqual(res_distressed["dcf_base_usd"], 0.0, "Distressed equity must floor at $0.00, not $0.50.")
        self.assertEqual(res_distressed["dcf_conservador_usd"], 0.0)
        self.assertLessEqual(res_distressed["dcf_conservador_usd"], res_distressed["dcf_base_usd"])
        self.assertLessEqual(res_distressed["dcf_base_usd"], res_distressed["dcf_otimista_usd"])

        # Case B: Negative base FCFF turning positive in perpetuity should yield lower DCF than clamping base FCFF > 0
        res_neg_base = compute_dcf_v2_with_guardrails(
            spot_px=20.0,
            nopat_b=-0.8,
            fcff_b=-1.5,
            wacc_dec=0.10,
            rf_dec=0.04,
            g_5y_dec=0.15,
            g_stable_input_dec=0.03,
            roic_dec=0.18,
            roic_stable_dec=0.18,
            cash_b=1.0,
            debt_mv_b=0.5,
            diluted_shares_b=0.5,
        )
        res_pos_base = compute_dcf_v2_with_guardrails(
            spot_px=20.0,
            nopat_b=1.5,
            fcff_b=1.2,
            wacc_dec=0.10,
            rf_dec=0.04,
            g_5y_dec=0.15,
            g_stable_input_dec=0.03,
            roic_dec=0.18,
            roic_stable_dec=0.18,
            cash_b=1.0,
            debt_mv_b=0.5,
            diluted_shares_b=0.5,
        )
        self.assertLess(res_neg_base["dcf_base_usd"], res_pos_base["dcf_base_usd"])

    def test_10_pdf_exporter_null_safety_sparse_none_telemetry(self) -> None:
        pdf_exp = InstitutionalPDFExporter()
        macro = MacroDataBundle(
            timestamp="2026-12-17 12:00",
            cycle_phase="Macro Data Incomplete",
            basic_metrics=[{"label": "GDP", "value": "N/A", "delta": "N/A", "status": "Unavailable"}],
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
        )
        pos = PortfolioPosition(
            ticker="NVDA",
            name="NVIDIA",
            category="Stock",
            sector_vertical="TECH_HIGH_GROWTH",
            target_weight_pct=75.0,
            current_weight_pct=75.0,
            weight_drift_pp=0.0,
            allocated_usd=75_000.0,
            current_price_usd=135.0,
            avg_buy_price_usd=100.0,
            pnl_pct=35.0,
            pnl_usd=19_444.0,
            ltv_turbo_eligible=True,
            quantity_units=555.5,
            role_description="AI",
            yield_mechanism="Growth",
        )
        port = PortfolioOverviewBundle(
            capital_usd=100_000.0,
            total_crypto_pct=25.0,
            total_hard_assets_pct=75.0,
            target_weight_sum_pct=100.0,
            is_weight_valid_100=True,
            weight_validation_message="OK",
            ltv_eligible_stocks_weight_pct=75.0,
            ltv_eligible_btc_weight_pct=25.0,
            total_portfolio_pnl_usd=19_444.0,
            total_portfolio_pnl_pct=24.0,
            effective_gross_exposure_pct=100.0,
            positions=[pos],
            lookthrough_holdings=[],
            sector_exposure_summary=[],
        )
        kpi_keys = [
            "Revenue", "Gross Profit", "EBIT", "EBITDA", "NOPAT", "Net Income",
            "CFO", "FCF", "EPS", "Dividends", "Book Value", "ROIC",
        ]
        eq = EquityFullAnalysis(
            ticker="NVDA",
            company_name="NVIDIA",
            sector_vertical="TECH_HIGH_GROWTH",
            sector_label="High-Growth Tech",
            currency="USD",
            current_price=None,
            market_cap_b=None,
            enterprise_value_b=None,
            forensic_health={k: None for k in (
                "sloan_ratio_pct", "fco_to_ebitda", "nwc_b", "fco_cv",
                "roic_goodwill_pct", "wacc_pct", "roe_dupont_pct",
                "current_ratio", "interest_coverage_x", "debt_to_ebitda",
            )},
            cagr_matrix_12_kpis={k: {"3y": None, "5y": None, "10y": None} for k in kpi_keys},
            valuation_methods={
                "dcf_base_usd": None,
                "dcf_conservador_usd": None,
                "dcf_otimista_usd": None,
                "dcf_upside_pct": None,
                "cost_of_equity_pct": None,
                "wacc_capm_pct": None,
                "pe_ntm": None,
                "ev_ebitda_curr": None,
                "pb_curr": None,
                "fcf_yield_pct": None,
                "reverse_dcf_g_impl_pct": None,
                "consensus_g_fund_pct": None,
                "enterprise_pegy": None,
            },
            qualitative_strategy={"roic_op_margin_pct": None, "roic_cap_turnover_x": None},
        )
        cr = CryptoFullProfile(
            symbol="BTC-USD",
            name="Bitcoin",
            category="Crypto BTC",
            spot_price_usd=None,
            market_cap_b=None,
            fdv_b=None,
            circulating_supply_m=None,
            max_supply_m=None,
            circulating_pct=None,
            onchain_metrics={"mvrv_z_score": None, "nupl": None, "asopr": None, "sma_200w": None, "pi_cycle_crossed": False},
            mining_metrics={"hashrate_ehs": None, "mmc_usd": None},
            capital_flows={"stablecoin_netflow_24h_m": None},
            tokenomics_valuation={"pf_ratio": None, "protocol_fees_annual_m": None, "token_issuance_annual_m": None, "protocol_real_earnings_m": None, "real_yield_pct": None},
            supply_structure={"btc_dominance_pct": None, "ssr_stablecoin_supply_ratio": None, "unlock_pct_of_circ": None},
            derivatives_sentiment={"oi_to_mcap_pct": None, "funding_rate_8h_pct": None, "fear_greed": None},
        )
        eq_doc = EquityDocumentaryDossier(
            ticker="NVDA",
            company_name="NVIDIA",
            filing_form_annual="10-K",
            filing_form_quarterly="10-Q",
            auditor_firm="PwC",
            auditor_opinion="Clean",
            sox_404b_controls="Effective",
            mda_growth_decomposition="N/A",
            mda_segment_profitability="N/A",
            mda_backlog_rpo="N/A",
            mda_capex_plan="N/A",
            item_1a_specific_risks="N/A",
            footnote_contingencies_litigation="N/A",
            footnote_sbc_impact="N/A",
            footnote_revenue_recognition="N/A",
            footnote_debt_maturity_schedule="N/A",
            analyst_target_mean_usd=None,
            analyst_recommendations_dist="N/A",
            analyst_eps_revisions_30d_90d="N/A",
        )
        cr_doc = CryptoDocumentaryDossier(
            symbol="BTC-USD",
            name="Bitcoin",
            wp_title_author="Bitcoin Whitepaper",
            wp_value_proposition="Monetary network",
            wp_consensus_architecture="PoW",
            wp_value_accrual_mechanism="Scarcity",
            github_core_repos="bitcoin/bitcoin",
            github_commits_4w=None,
            github_active_devs_monthly=None,
            deepdao_status="N/A",
            recent_governance_proposals="N/A",
            skin_in_the_game_locked_pct=None,
            skin_in_the_game_details="N/A",
            token_sniffer_score=None,
            audit_firms="Open-source peer review",
            exploit_history="None",
        )
        stk_row = StockScreenerRow(
            ticker="ASML",
            company_name="ASML",
            sector="Semis",
            country="NL",
            price_usd=None,
            sloan_ratio_pct=None,
            sloan_status="N/A",
            fco_to_ebitda=None,
            fco_ebitda_status="N/A",
            roic_nopat_pct=None,
            wacc_pct=None,
            current_ratio=None,
            interest_coverage_x=None,
            reverse_dcf_g_impl_pct=None,
            g_fund_pct=None,
            enterprise_or_fin_pegy=None,
            pegy_type="Enterprise PEGY",
            dcf_fair_mos10_usd=None,
            sotp_fair_usd=None,
            auditor_sox404b="N/A",
            moat_and_catalysts="N/A",
            filters_passed_count=0,
            all_5_filters_passed=False,
            framework_verdict="N/A",
            mcap_b=None,
            roe_pct=None,
            pb_current=None,
            fcf_yield_pct=None,
            fcf_yield_gt_rf=False,
        )
        cr_row = CryptoScreenerRow(
            symbol="PENDLE",
            name="Pendle",
            category="DeFi",
            price_usd=None,
            market_cap_b=None,
            fdv_b=None,
            circulating_supply_pct=None,
            monthly_unlock_pct=None,
            unlock_status="N/A",
            post_unlock_theoretical_px=None,
            token_sniffer_score=None,
            security_audits="N/A",
            active_devs_github=None,
            github_commits_4w=None,
            protocol_real_earnings_m=None,
            real_yield_pct=None,
            pf_ratio=None,
            mvrv_z_score=None,
            nupl=None,
            whitepaper_and_dao="N/A",
            filters_passed_count=0,
            all_5_filters_passed=False,
            framework_verdict="N/A",
            tvl_b=None,
            annual_fees_m=None,
        )
        rt = RiskLeverageTimingBundle(
            performance_risk_metrics={
                "portfolio_cagr_est_pct": None,
                "sharpe_ratio": None,
                "sortino_ratio": None,
                "portfolio_max_drawdown_pct": None,
                "calmar_ratio": None,
                "portfolio_beta_252d": None,
                "jensens_alpha_pct": None,
                "diversification_status": "Recommended 10–25 low-correlation assets band",
            },
            vix_indicator={"vix_current": None, "regime": "Unavailable"},
            adtv_liquidity_table=[{"ticker": "NVDA", "allocated_usd": 75_000.0, "adtv_daily_usd": None, "pct_of_adtv": None, "liquidity_status": "N/A"}],
            convex_ltv_panel={"structural_ltv_baseline_pct": 20.0, "tactical_ltv_ceiling_pct": 25.0, "beta_adjusted_ltv_guidance_pct": None, "aave_v3_usdc_borrow_rate_pct": None},
            aave_v3_stress_test_table=[{"btc_shock_pct": -50, "btc_price_usd": None, "resulting_ltv_pct": 40.0, "health_factor": 1.95, "status": "Safe"}],
            framework_rules_documentation=[{"rule": "Continuous LTV", "summary": "20%-25%"}],
            consultative_asset_timing_table=[
                ConsultativeTimingRow(
                    asset_ticker="NVDA",
                    asset_name="NVIDIA",
                    framework_category="High-Growth Tech",
                    target_weight_pct=75.0,
                    current_weight_pct=75.0,
                    weight_drift_pp=0.0,
                    primary_indicator_current="N/A",
                    framework_buy_reference="PEGY <= 1.2x",
                    framework_prune_reference="0% Valuation Pruning",
                    consultative_status_vs_reference="N/A",
                    estimated_unrealized_gain_pct=35.0,
                    capital_gains_tax_rate_pct=15.0,
                    tax_drag_hurdle_rate_pct=3.89,
                    shannon_inflow_eligible=False,
                    beta_252d_risk=None,
                    sizing_risk_flag="N/A",
                )
            ],
        )
        sparse_bt = {
            "data_source": "UNAVAILABLE",
            "portfolio_cagr_pct": None,
            "annualized_vol_pct": None,
            "sharpe_ratio": None,
            "sortino_ratio": None,
            "max_drawdown_pct": None,
            "calmar_ratio": None,
            "var_95_daily_pct": None,
            "cvar_95_daily_pct": None,
            "var_99_daily_pct": None,
            "cvar_99_daily_pct": None,
            "portfolio_beta_252d": None,
            "jensens_alpha_pct": None,
            "stress_tests": [],
            "shannon_vs_bh": {"shannon_final_usd": None, "passive_final_usd": None, "shannon_alpha_usd": None, "shannon_alpha_pct": None, "months_simulated": 0, "monthly_inflow_usd": 2000.0},
            "period_days": 0,
        }

        master_html = pdf_exp.build_complete_html_report(
            macro=macro,
            portfolio=port,
            equities=[eq],
            cryptos={"BTC-USD": cr},
            eq_filings=[eq_doc],
            cr_filings=[cr_doc],
            geo_matrix=[],
            micro_events=[],
            stock_screener=[stk_row],
            crypto_screener=[cr_row],
            risk_timing=rt,
            backtest=sparse_bt,
        )
        self.assertIn("N/A", master_html)
        self.assertNotIn("altman", master_html.lower())
        self.assertNotIn("<svg", master_html)

        dd_bundle = DeepDiveResultBundle(
            raw_input_ticker="NVDA",
            normalized_ticker="NVDA",
            asset_class="EQUITY",
            in_current_portfolio=True,
            portfolio_position_info={"target_weight_pct": 75.0, "current_weight_pct": 75.0, "pnl_pct": 35.0},
            framework_category_label="High-Growth Tech",
            sovereign_multiple_name="Enterprise PEGY",
            sovereign_multiple_value="N/A",
            sovereign_multiple_status="N/A",
            screener_score_0_100=0,
            screener_filters_breakdown=[ScreenerFilterStep(1, "F1", "N/A", ">0", False, 0, 20, "Missing")],
            regime_classification="REGIME 3",
            automated_consultative_verdict="N/A",
            equity_analysis=eq,
            equity_dossier=eq_doc,
            forensic_5y_history={"years": ["LTM"], "sloan_pct": [None]},
            mda_quant_breakdown={"volume_pct": None, "pricing_pct": None, "fx_pct": None},
            top_3_item1a_risks=["N/A"],
            insider_form4_summary={"net_shares_90d": None},
            share_count_5y_b=[None],
        )
        dd_html = pdf_exp.build_deep_dive_html_report(dd_bundle)
        self.assertIn("N/A", dd_html)
        self.assertNotIn("altman", dd_html.lower())
        self.assertNotIn("<svg", dd_html)

        scr_html = pdf_exp.build_screener_html_report(
            stock_screener=[stk_row],
            crypto_screener=[cr_row],
        )
        self.assertIn("N/A", scr_html)
        self.assertNotIn("altman", scr_html.lower())
        self.assertNotIn("<svg", scr_html)

    def test_11_valuation_v2_boundary_ke_tam_companion_and_gordon_guardrails(self) -> None:
        ke_none = compute_autonomous_ke(None, live_fetch=False)
        self.assertIsNone(ke_none["ke_usd_pct"])
        self.assertEqual(ke_none["hurdle_mode_used"], "UNAVAILABLE")

        ke_low_hybrid = compute_autonomous_ke(1.5, hurdle_mode="hybrid", live_fetch=False)
        ke_low_pure = compute_autonomous_ke(1.5, hurdle_mode="pure_spread", live_fetch=False)
        ke_high_pure = compute_autonomous_ke(4.5, hurdle_mode="pure_spread", live_fetch=False)
        self.assertEqual(ke_low_hybrid["ke_usd_pct"], 9.5)
        self.assertEqual(ke_low_pure["ke_usd_pct"], 6.5)
        self.assertEqual(ke_high_pure["ke_usd_pct"], 9.5)

        tam_missing = compute_high_growth_tam_sanity_check(10.0, 15.0, None)
        self.assertIsNone(tam_missing["tam_b"])
        self.assertIsNone(tam_missing["implied_10y_market_share_pct"])
        self.assertIn("TAM N/A", tam_missing["tam_sanity_status"])

        comp_none = evaluate_companion_variable_guards(None, None, None, None, "FINANCIAL_BANK")
        self.assertFalse(comp_none["pb_under_1_buy_enabled"])
        self.assertIn("N/A", comp_none["pb_companion_status"])

        comp_ok = evaluate_companion_variable_guards(0.8, 12.0, 10.0, 0.8, "FINANCIAL_BANK")
        self.assertTrue(comp_ok["pb_under_1_buy_enabled"])

        comp_veto = evaluate_companion_variable_guards(0.8, 8.0, 10.0, 0.8, "FINANCIAL_BANK")
        self.assertFalse(comp_veto["pb_under_1_buy_enabled"])
        self.assertTrue(comp_veto["pegy_risk_alert"])

        dcf_low_rf = compute_dcf_v2_with_guardrails(
            spot_px=50.0,
            nopat_b=5.0,
            fcff_b=4.0,
            wacc_dec=0.08,
            rf_dec=0.015,
            g_5y_dec=0.10,
            g_stable_input_dec=0.03,
            roic_dec=0.15,
            roic_stable_dec=0.15,
        )
        self.assertEqual(dcf_low_rf["g_stable_pct"], 1.5)
        self.assertTrue(dcf_low_rf["g_stable_capped_by_rf"])
        self.assertEqual(dcf_low_rf["terminal_reinvestment_rate_pct"], 10.0)
        self.assertTrue(dcf_low_rf["capex_eq_da_blocked"])

        bank_none = compute_bank_excess_return_and_fcfe(None, None, None, None, None, None)
        self.assertIsNone(bank_none["excess_return_fair_px"])
        self.assertTrue(bank_none["bank_ev_ebitda_vetoed"])

    def test_12_portfolio_non_btc_ltv_exclusion_and_backtest_leveraged_etf_rf_none(self) -> None:
        import numpy as np

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_p = os.path.join(tmpdir, "portfolio_config.json")
            pe = PortfolioEngine(config_path=cfg_p)
            for a in pe.get_all_assets_from_db():
                pe.delete_asset(a["ticker"])
            pe.upsert_asset(
                ticker="NVDA",
                name="NVIDIA",
                category="Hard-Asset Stock",
                sector_vertical="TECH_HIGH_GROWTH",
                target_weight_pct=50.0,
                avg_buy_price=100.0,
                ltv_turbo_eligible=True,
                fair_price=150.0,
            )
            pe.upsert_asset(
                ticker="ETH-USD",
                name="Ethereum",
                category="Crypto L1",
                sector_vertical="CRYPTO_L1",
                target_weight_pct=50.0,
                avg_buy_price=2000.0,
                ltv_turbo_eligible=True,
                fair_price=4000.0,
            )
            with mock.patch("core.portfolio_engine.fetch_all_quotes_parallel", return_value={"NVDA": 130.0, "ETH-USD": 3000.0}):
                ov = pe.build_overview_and_lookthrough(capital_usd=100_000.0)
            self.assertEqual(ov.ltv_eligible_stocks_weight_pct, 50.0)
            self.assertEqual(ov.ltv_eligible_btc_weight_pct, 0.0)

        idx = pd.bdate_range("2022-01-03", periods=760)
        rng = np.random.default_rng(42)
        df_px = pd.DataFrame({
            "SPY": 400.0 * np.cumprod(1.0 + rng.normal(0.0004, 0.01, len(idx))),
            "BTC-USD": 30000.0 * np.cumprod(1.0 + rng.normal(0.0008, 0.03, len(idx))),
            "TQQQ": 30.0 * np.cumprod(1.0 + rng.normal(0.0008, 0.03, len(idx))),
            "NVDA": 20.0 * np.cumprod(1.0 + rng.normal(0.001, 0.025, len(idx))),
        }, index=idx)
        pos_bt = [
            PortfolioPosition("TQQQ", "ProShares 3x", "ETF Thematic", "TECH_HIGH_GROWTH", 50.0, 50.0, 0.0, 50000.0, 50.0, 30.0, 66.7, 20000.0, True, 1000.0, "Lev", "None"),
            PortfolioPosition("NVDA", "NVIDIA", "Stock", "TECH_HIGH_GROWTH", 50.0, 50.0, 0.0, 50000.0, 100.0, 50.0, 100.0, 25000.0, True, 500.0, "AI", "Growth"),
        ]
        with mock.patch("core.backtest_engine._load_or_fetch_price_matrix", return_value=df_px):
            bt_no_rf = run_portfolio_backtest(pos_bt, capital_usd=100_000.0, risk_free_rate_pct=None)

        self.assertEqual(bt_no_rf["data_source"], "LIVE_YFINANCE_HISTORY")
        self.assertIsNone(bt_no_rf["sharpe_ratio"])
        self.assertIsNone(bt_no_rf["sortino_ratio"])
        self.assertIsNone(bt_no_rf["jensens_alpha_pct"])
        self.assertIsNotNone(bt_no_rf["portfolio_beta_252d"])
        covid_shock = next(s for s in bt_no_rf["stress_tests"] if "COVID-19" in s["Scenario"])
        self.assertEqual(covid_shock["Estimated Portfolio Impact (%)"], -68.0)

    def test_13_macro_partial_series_and_bank_ev_ebitda_none(self) -> None:
        idx2 = pd.date_range("2025-01-01", periods=2, freq="ME")
        idx6 = pd.date_range("2025-01-01", periods=6, freq="ME")
        partial_fred = {
            "GDP": pd.Series([28000.0, 28500.0], index=idx2),
            "UNRATE": pd.Series([4.0, 4.1, 4.2, 4.3, 4.4, 4.5], index=idx6),
            "PCES": pd.Series([10000.0] * 6, index=idx6),
            "DGS10": pd.Series([4.3, 4.4], index=idx2),
            "DGS2": pd.Series(dtype=float),
        }
        with mock.patch.object(MacroEngine, "_load_fred_batch_parallel", return_value=partial_fred):
            with mock.patch("core.macro_engine.yf.download", return_value=pd.DataFrame()):
                with mock.patch("core.live_quant_fetcher.fetch_live_vix_and_fx", return_value={"vix_current": None, "usd_brl": None}):
                    bundle = MacroEngine().run_macro_aggregation()

        self.assertEqual(bundle.data_source, "PARTIAL_LIVE")
        self.assertEqual(bundle.yield_curve["us10y_pct"], 4.4)
        self.assertIsNone(bundle.yield_curve["spread_10y_2y_bps"])
        self.assertIsNone(bundle.sahm_paired["sahm_current_pct"])

        with mock.patch("core.equity_engine.fetch_all_quotes_parallel", return_value={}):
            with mock.patch("core.live_quant_fetcher.fetch_live_equity_fundamentals", return_value={}):
                jpm = EquityEngine(risk_free_rate_pct=4.42, live_fetch_v2=False).analyze_portfolio_equities(tickers=["JPM"])[0]
        self.assertEqual(jpm.sector_vertical, "FINANCIAL_BANK")
        self.assertIsNone(jpm.valuation_methods.get("ev_ebitda_current"))

    def test_14_screener_enterprise_pegy_ev_ebit_fcf_and_growth_tech_classification(self) -> None:
        mock_funds = {
            "NVDA_T": {
                "current_price": 135.0, "mcap_b": 3300.0, "ev_b": 3280.0,
                "ebit_b": 82.0, "ebitda_b": 85.0, "fcf_b": 60.0, "fco_b": 65.0,
                "pe_ntm": 40.0, "pb_curr": 45.0, "yf_sector": "Technology",
                "rev_growth_pct": 30.0, "earnings_growth_pct": 30.0,
                "sloan_pct": -5.0, "current_ratio": 3.5, "interest_coverage_x": 100.0, "debt_to_ebitda": 0.1,
                "div_yield_pct": 0.03, "buyback_yield_pct": 1.0, "roic_est_pct": 75.0, "total_debt_b": 10.0,
            },
            "AMD_T": {
                "current_price": 140.0, "mcap_b": 220.0, "ev_b": 218.0,
                "ebit_b": 6.0, "ebitda_b": 7.0, "fcf_b": 4.0, "fco_b": 5.0,
                "pe_ntm": 35.0, "pb_curr": 4.0, "yf_sector": "Technology",
                "rev_growth_pct": 25.0, "earnings_growth_pct": 25.0,
                "sloan_pct": -2.0, "current_ratio": 2.5, "interest_coverage_x": 40.0, "debt_to_ebitda": 0.3,
                "div_yield_pct": 0.0, "buyback_yield_pct": 0.5, "roic_est_pct": 20.0, "total_debt_b": 2.0,
            },
            "MSFT_T": {
                "current_price": 420.0, "mcap_b": 3100.0, "ev_b": 3080.0,
                "ebit_b": 115.0, "ebitda_b": 135.0, "fcf_b": 70.0, "fco_b": 115.0,
                "pe_ntm": 30.0, "pb_curr": 11.0, "yf_sector": "Technology",
                "rev_growth_pct": 14.0, "earnings_growth_pct": 14.0,
                "sloan_pct": -4.0, "current_ratio": 1.3, "interest_coverage_x": 45.0, "debt_to_ebitda": 0.4,
                "div_yield_pct": 0.75, "buyback_yield_pct": 1.0, "roic_est_pct": 28.0, "total_debt_b": 50.0,
            },
            "WMT_T": {
                "current_price": 90.0, "mcap_b": 720.0, "ev_b": 760.0,
                "ebit_b": 30.0, "ebitda_b": 42.0, "fcf_b": 18.0, "fco_b": 35.0,
                "pe_ntm": 32.0, "pb_curr": 8.0, "yf_sector": "Consumer Defensive",
                "rev_growth_pct": 5.0, "earnings_growth_pct": 8.0,
                "sloan_pct": -3.0, "current_ratio": 0.85, "interest_coverage_x": 12.0, "debt_to_ebitda": 1.2,
                "div_yield_pct": 1.0, "roic_est_pct": 15.0, "total_debt_b": 50.0,
            },
            "JPM_T": {
                "current_price": 240.0, "mcap_b": 680.0, "pe_ntm": 12.0, "pb_curr": 2.0,
                "roe_pct": 17.5, "yf_sector": "Financial Services",
                "rev_growth_pct": 6.0, "earnings_growth_pct": 8.0, "div_yield_pct": 2.2,
            },
        }
        scr = ScreenerEngine(risk_free_rate_pct=4.42)
        with mock.patch("core.screener_engine.fetch_all_quotes_parallel", return_value={k: v["current_price"] for k, v in mock_funds.items()}):
            with mock.patch("core.screener_engine.fetch_live_equity_fundamentals", return_value=mock_funds):
                with mock.patch("core.screener_engine.fetch_fred_credit_oas_spreads", return_value=None):
                    rows = scr._hydrate_dynamic_equity_rows(
                        ["NVDA_T", "AMD_T", "MSFT_T", "WMT_T", "JPM_T"],
                        meta_by_tk={"NVDA_T": {"sector": "Semi AI"}, "AMD_T": {"sector": ""}, "MSFT_T": {"sector": "Software"}, "WMT_T": {"sector": "Retail"}, "JPM_T": {"sector": "Bank"}},
                    )
        by_tk = {r.ticker: r for r in rows}
        self.assertEqual(by_tk["NVDA_T"].sector_vertical, "TECH_HIGH_GROWTH")
        self.assertEqual(by_tk["NVDA_T"].pegy_type, "Enterprise PEGY (EV/EBIT)")
        self.assertEqual(by_tk["NVDA_T"].enterprise_or_fin_pegy, 0.99)
        self.assertEqual(by_tk["AMD_T"].sector_vertical, "TECH_HIGH_GROWTH")
        self.assertEqual(by_tk["AMD_T"].enterprise_or_fin_pegy, 1.14)
        self.assertEqual(by_tk["MSFT_T"].sector_vertical, "TECH_CASH_COW")
        self.assertEqual(by_tk["MSFT_T"].pegy_type, "Enterprise PEGY (EV/FCF)")
        self.assertEqual(by_tk["MSFT_T"].enterprise_or_fin_pegy, 2.45)
        self.assertEqual(by_tk["WMT_T"].sector_vertical, "RETAIL")
        self.assertEqual(by_tk["WMT_T"].pegy_type, "Enterprise PEGY (EV/EBIT)")
        self.assertEqual(by_tk["WMT_T"].enterprise_or_fin_pegy, 3.17)
        self.assertEqual(by_tk["JPM_T"].sector_vertical, "FINANCIAL_BANK")
        self.assertEqual(by_tk["JPM_T"].pegy_type, "Financial PEGY (NTM P/E)")
        self.assertEqual(by_tk["JPM_T"].enterprise_or_fin_pegy, 1.3)

    def test_15_deep_dive_bank_f1_sloan_exempt_and_equity_low_roe_value_trap(self) -> None:
        try:
            with mock.patch("core.equity_engine.fetch_single_quote", return_value=("BACMOCK_T", 44.0)):
                with mock.patch("core.equity_engine.fetch_all_quotes_parallel", return_value={"BACMOCK_T": 44.0}):
                    with mock.patch("core.equity_engine.yf.Ticker") as m_yf:
                        m_yf.return_value.info = {
                            "longName": "BAC Mock", "sector": "Financial Services",
                            "currentPrice": 44.0, "marketCap": 340e9, "priceToBook": 1.25,
                            "returnOnEquity": 0.114, "forwardPE": 11.2, "dividendYield": 0.023,
                        }
                        with mock.patch(
                            "core.live_quant_fetcher.fetch_live_equity_fundamentals",
                            return_value={
                                "BACMOCK_T": {
                                    "current_price": 44.0, "mcap_b": 340.0, "pe_ntm": 11.2, "pb_curr": 1.25,
                                    "roe_pct": 11.4, "div_yield_pct": 2.3, "yf_sector": "Financial Services",
                                    "yf_consensus": {"eps_growth_next_yr_pct": 9.5}, "data_source": "LIVE_YF_BANK",
                                }
                            },
                        ):
                            dd_b = DeepDiveEngine(risk_free_rate_pct=4.42).analyze_single_ticker("BACMOCK_T")
            step1 = dd_b.screener_filters_breakdown[0]
            self.assertTrue(step1.passed, f"Bank F1 should pass on ROE >= 10% without Sloan: {step1}")
            self.assertIn("Bank Exempt", step1.calculated_value)
            self.assertIsNone(dd_b.equity_analysis.valuation_methods["bank_excess_return_fair_px"])
        finally:
            EQUITY_FUNDAMENTAL_KB.pop("BACMOCK_T", None)

        try:
            with mock.patch("core.equity_engine.fetch_single_quote", return_value=("LOWROE_T", 20.0)):
                with mock.patch("core.equity_engine.fetch_all_quotes_parallel", return_value={"LOWROE_T": 20.0}):
                    with mock.patch("core.equity_engine.yf.Ticker") as m_yf:
                        m_yf.return_value.info = {
                            "longName": "LowROE Bank", "sector": "Financial Services",
                            "currentPrice": 20.0, "marketCap": 50e9, "priceToBook": 0.75,
                            "returnOnEquity": 0.03, "forwardPE": 12.0,
                        }
                        with mock.patch(
                            "core.live_quant_fetcher.fetch_live_equity_fundamentals",
                            return_value={
                                "LOWROE_T": {
                                    "current_price": 20.0, "mcap_b": 50.0, "pe_ntm": 12.0, "pb_curr": 0.75,
                                    "roe_pct": 3.0, "yf_sector": "Financial Services",
                                    "yf_consensus": {"eps_growth_next_yr_pct": 5.0}, "data_source": "LIVE_YF_BANK",
                                }
                            },
                        ):
                            eq_low = EquityEngine(risk_free_rate_pct=4.42, live_fetch_v2=False).analyze_portfolio_equities(tickers=["LOWROE_T"])[0]
            self.assertEqual(eq_low.forensic_health["roic_goodwill_pct"], 3.0)
            self.assertFalse(eq_low.valuation_methods["pb_under_1_buy_enabled"])
            self.assertIn("VETO", eq_low.valuation_methods["pb_companion_status"])
        finally:
            EQUITY_FUNDAMENTAL_KB.pop("LOWROE_T", None)

    def test_16_risk_timing_no_static_kb_beta_fallback_when_backtest_unavailable(self) -> None:
        port = PortfolioOverviewBundle(
            capital_usd=100_000.0, total_crypto_pct=0.0, total_hard_assets_pct=100.0,
            target_weight_sum_pct=100.0, is_weight_valid_100=True, weight_validation_message="OK",
            ltv_eligible_stocks_weight_pct=100.0, ltv_eligible_btc_weight_pct=0.0,
            total_portfolio_pnl_usd=0.0, total_portfolio_pnl_pct=0.0, effective_gross_exposure_pct=100.0,
            positions=[
                PortfolioPosition(
                    "NVDA", "NVIDIA", "Stock", "TECH_HIGH_GROWTH",
                    100.0, 100.0, 0.0, 100_000.0, 130.0, 100.0, 30.0, 23_000.0,
                    True, 769.2, "AI", "Growth",
                )
            ],
            lookthrough_holdings=[], sector_exposure_summary=[],
        )
        with mock.patch("core.equity_engine.fetch_all_quotes_parallel", return_value={}):
            with mock.patch("core.live_quant_fetcher.fetch_live_equity_fundamentals", return_value={}):
                eq_nvda = EquityEngine(risk_free_rate_pct=4.42, live_fetch_v2=False).analyze_portfolio_equities(tickers=["NVDA"])
        with mock.patch("core.risk_timing_engine.fetch_live_aave_v3_usdc_borrow_rate", return_value=(None, "UNAVAILABLE")):
            with mock.patch("core.risk_timing_engine.fetch_live_sp500_pe", return_value=(None, "UNAVAILABLE")):
                rt = RiskTimingEngine().build_risk_and_consultative_timing(
                    port, eq_nvda, {}, backtest_metrics={"data_source": "UNAVAILABLE", "per_asset_beta_252d": {}}
                )
        row = rt.consultative_asset_timing_table[0]
        self.assertIsNone(row.beta_252d_risk)
        self.assertIn("N/A", row.sizing_risk_flag)

    def test_17_valuation_v2_none_safety_neg_5y_growth_and_bank_roe_lt_ke(self) -> None:
        self.assertEqual(compute_synthetic_rating_and_kd(None, 10.0, 4.4)["synthetic_rating"], "UNAVAILABLE")
        self.assertEqual(compute_autonomous_ke(4.5, erp_spread_pct=None, live_fetch=False)["hurdle_mode_used"], "UNAVAILABLE")
        self.assertIsNone(compute_market_value_wacc(None, 1.0, 10.0, 6.0)["wacc_pct"])
        self.assertEqual(compute_market_value_wacc(10.0, 0.0, 10.0, None, is_bank=True)["wacc_pct"], 10.0)
        self.assertEqual(
            compute_dcf_v2_with_guardrails(
                spot_px=10.0, nopat_b=None, fcff_b=1.0, wacc_dec=0.10, rf_dec=0.045,
                g_5y_dec=0.10, g_stable_input_dec=0.03, roic_dec=0.15,
            )["status"],
            "UNAVAILABLE",
        )
        self.assertEqual(compute_sotp_v2([{"segment_val_per_share": 10.0}], None, 0.10, 0.21, 1.0)["status"], "UNAVAILABLE")
        self.assertEqual(compute_high_growth_tam_sanity_check(10.0, None, 100.0)["status"], "UNAVAILABLE")

        dcf_neg_g = compute_dcf_v2_with_guardrails(
            spot_px=20.0, nopat_b=2.0, fcff_b=1.5, wacc_dec=0.10, rf_dec=0.04,
            g_5y_dec=-0.10, g_stable_input_dec=0.02, roic_dec=0.14,
        )
        dcf_pos_g = compute_dcf_v2_with_guardrails(
            spot_px=20.0, nopat_b=2.0, fcff_b=1.5, wacc_dec=0.10, rf_dec=0.04,
            g_5y_dec=0.10, g_stable_input_dec=0.02, roic_dec=0.14,
        )
        self.assertLess(dcf_neg_g["dcf_base_usd"], dcf_pos_g["dcf_base_usd"])

        bank_destroy = compute_bank_excess_return_and_fcfe(10.0, 10.0, 0.6, 6.0, 10.0, 4.5, shares_b=1.0)
        self.assertLess(bank_destroy["excess_return_fair_px"], 5.0)
        bank_insolv = compute_bank_excess_return_and_fcfe(0.0, 0.0, -1.0, -5.0, 10.0, 4.5, shares_b=0.0)
        self.assertEqual(bank_insolv["excess_return_equity_b"], 0.0)
        self.assertIsNone(bank_insolv["excess_return_fair_px"])

    def test_18_valuation_backtest_none_on_invalid_fundamentals_warmup_and_offline_macro(self) -> None:
        import numpy as np

        wh = mock.MagicMock()
        wh.get_splits.return_value = []
        wh.fetch_sec_company_facts.return_value = {
            "ebit": [{"filed": "2023-01-01", "val": -5.0}],
            "depreciation": [{"filed": "2023-01-01", "val": 1.0}],
            "cfo": [{"filed": "2023-01-01", "val": -2.0}],
            "net_income": [{"filed": "2023-01-01", "val": -10.0}],
            "equity": [{"filed": "2023-01-01", "val": -50.0}],
            "shares": [{"filed": "2023-01-01", "val": 100.0}],
            "assets": [{"filed": "2023-01-01", "val": 100.0}],
        }
        ptv = vb.PointInTimeValuationEngine(wh)
        snap = ptv.get_fundamental_snapshot("BADCO", pd.Timestamp("2024-01-01"))
        fin = ptv.calc_financial_pegy_and_pb("BADCO", 10.0, pd.Timestamp("2024-01-01"))
        self.assertIsNone(snap["cfo_ebitda"])
        self.assertIsNone(fin["pb"])
        self.assertIsNone(fin["pe"])

        idx_b = pd.date_range("2020-01-01", periods=100, freq="D")
        oct_e = vb.OnChainTelemetryEngine(pd.DataFrame({"BTC-USD": np.linspace(10000, 12000, 100)}, index=idx_b))
        self.assertIsNone(oct_e.get_btc_signals(idx_b[10])["mvrv_z"])

        with tempfile.TemporaryDirectory() as td:
            with mock.patch.multiple(
                vb,
                EXTENDED_MARKET_DATA_PATH=os.path.join(td, "e.parquet"),
                LEGACY_MARKET_DATA_PATH=os.path.join(td, "l.parquet"),
                VAL_PRICE_DATA_PATH=os.path.join(td, "v.parquet"),
                MACRO_CACHE_PATH=os.path.join(td, "m.parquet"),
                SEC_FACTS_CACHE_PATH=os.path.join(td, "s.json"),
                SPLITS_CACHE_PATH=os.path.join(td, "sp.json"),
                SEC_TICKERS_PATH=os.path.join(td, "t.json"),
            ):
                with mock.patch("core.valuation_backtest.yf.download", side_effect=RuntimeError("offline")):
                    with mock.patch("pandas.read_csv", side_effect=RuntimeError("offline")):
                        wh_off = vb.HistoricalDataWarehouse()
        self.assertEqual(len(wh_off.unavailable_macro_series), 6)
        self.assertTrue(all(v == "UNAVAILABLE" for v in wh_off.macro_diagnostics.values()))


if __name__ == "__main__":
    unittest.main()
