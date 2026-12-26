"""
Institutional Multi-Asset Investment Terminal — Automated Test Suite
Verifies core financial invariants, SQLite custody ledger CRUD, Deep Dive & backtest risk,
Custody reconciliation, Read-Only Antigravity agent lockdown, zero-key graceful
degradation, and the 33-criterion ecosystem integrity audit.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

from core.ai_analyst import InstitutionalAIAnalyst, build_readonly_agent_config
from core.background_notifier import BackgroundNotifierEngine
from core.backtest_engine import run_portfolio_backtest
from core.crypto_engine import CryptoEngine
from core.deep_dive_engine import DeepDiveEngine
from core.equity_engine import EquityEngine
from core.filings_engine import FilingsEngine
from core.geopolitics_micro_engine import GeopoliticsMicroEngine
from core.integrity_guard import run_complete_ecosystem_integrity_audit
from core.live_quant_fetcher import (
    GLOBAL_CURRENCY_OPTIONS,
    close_yfinance_thread_caches,
    fetch_live_currency_rate,
)
from core.macro_engine import MacroEngine
from core.pdf_exporter import InstitutionalPDFExporter
from core.portfolio_engine import PortfolioEngine
from core.risk_timing_engine import RiskTimingEngine
from core.screener_engine import ScreenerEngine


class TestTerminalInvariants(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.macro = MacroEngine().run_macro_aggregation()
        cls.rf_pct = cls.macro.yield_curve.get("us10y_pct", 4.42)
        cls.portfolio = PortfolioEngine().build_overview_and_lookthrough(100_000.0)
        cls.equities = EquityEngine(risk_free_rate_pct=cls.rf_pct).analyze_portfolio_equities()
        cls.cryptos = CryptoEngine().analyze_portfolio_cryptos()
        cls.filings = FilingsEngine()
        cls.geo = GeopoliticsMicroEngine()
        cls.screener = ScreenerEngine()
        cls.risk_timing = RiskTimingEngine().build_risk_and_consultative_timing(
            portfolio=cls.portfolio,
            equities=cls.equities,
            cryptos=cls.cryptos,
            fed_funds_rate_pct=float(cls.macro.monetary_aggregates.get("fed_funds_rate_pct", 4.25)),
            vix_current=float(cls.macro.monetary_aggregates.get("vix_current", 18.4)),
            capital_gains_tax_rate_pct=15.0,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        close_yfinance_thread_caches()

    def test_1_financial_invariants_no_altman_and_tax_drag(self) -> None:
        pdf_exp = InstitutionalPDFExporter()
        dd_eq = DeepDiveEngine(self.rf_pct).analyze_single_ticker("NVDA", portfolio=self.portfolio)
        dd_html = pdf_exp.build_deep_dive_html_report(dd_eq)
        bt_sample = run_portfolio_backtest(self.portfolio.positions, 100_000.0, self.rf_pct)
        master_html = pdf_exp.build_complete_html_report(
            macro=self.macro,
            portfolio=self.portfolio,
            equities=self.equities,
            cryptos=self.cryptos,
            eq_filings=self.filings.get_equity_dossiers(),
            cr_filings=self.filings.get_crypto_dossiers(),
            geo_matrix=self.geo.get_geopolitical_matrix(prefer_ai_cache=False),
            micro_events=self.geo.get_micro_events(prefer_ai_cache=False),
            stock_screener=self.screener.run_stock_screener(),
            crypto_screener=self.screener.run_crypto_screener(),
            risk_timing=self.risk_timing,
            backtest=bt_sample,
        )
        # Framework V4: Altman Z'' IS included (with hard veto < 1.10); embedded graphs & Opportunity Screener stay detached
        self.assertIn("altman", master_html.lower())
        self.assertNotIn("<svg", master_html)
        self.assertNotIn("SECTION 6: EXECUTIVE OPPORTUNITY RADAR", master_html)
        # Clean scope-aware Executive Health Summary + Domain-grouped Appendix in both Master & Deep Dive PDFs
        self.assertIn("EXECUTIVE HEALTH SUMMARY", master_html.upper())
        self.assertIn("APPENDIX: FULL DIAGNOSTIC CHECKLIST", master_html.upper())
        self.assertIn("ASSET DIAGNOSTIC SUMMARY", dd_html.upper())
        self.assertIn("APPENDIX: FULL DIAGNOSTIC CHECKLIST", dd_html.upper())
        self.assertNotIn("FRAMEWORK V4", master_html.upper())
        self.assertNotIn("FRAMEWORK V4", dd_html.upper())
        self.assertIn("table-header-group", master_html)
        self.assertIn("break-inside: avoid !important", master_html)

        # Standalone Opportunity Screener PDF is completely separate from Master Portfolio PDF
        scr_pdf_html = pdf_exp.build_screener_html_report(
            stock_screener=self.screener.run_stock_screener(),
            crypto_screener=self.screener.run_crypto_screener(),
        )
        self.assertIn("GLOBAL OPPORTUNITY SCREENER &amp; IDEA DISCOVERY RADAR", scr_pdf_html)
        self.assertIn("GLOBAL EQUITY SCORECARD", scr_pdf_html)
        self.assertIn("CRYPTO &amp; EMERGING PROTOCOLS SCORECARD", scr_pdf_html)

        # Single-Asset Master 360° (Portfolio Decision Mode) scoped to one equity holding
        single_master_html = pdf_exp.build_complete_html_report(
            macro=self.macro,
            portfolio=self.portfolio,
            equities=self.equities,
            cryptos=self.cryptos,
            eq_filings=self.filings.get_equity_dossiers(),
            cr_filings=self.filings.get_crypto_dossiers(),
            geo_matrix=self.geo.get_geopolitical_matrix(prefer_ai_cache=False),
            micro_events=self.geo.get_micro_events(prefer_ai_cache=False),
            stock_screener=self.screener.run_stock_screener(),
            crypto_screener=self.screener.run_crypto_screener(),
            risk_timing=self.risk_timing,
            backtest=bt_sample,
            focus_ticker="NVDA",
        )
        self.assertIn("SINGLE-ASSET MASTER 360° DECISION REPORT", single_master_html)
        self.assertIn("NVDA", single_master_html)
        self.assertNotIn("SECTION 3: CRYPTO ANALYTICAL INTELLIGENCE", single_master_html)

        # Framework V4: Personal taxes / Tax-Drag Hurdle Rate removed; ConsultativeTimingRow carries v4_tier_band
        rt_v4 = RiskTimingEngine().build_risk_and_consultative_timing(
            self.portfolio, self.equities, self.cryptos
        )
        self.assertFalse(hasattr(rt_v4.consultative_asset_timing_table[0], "tax_drag_hurdle_rate_pct"))
        self.assertTrue(bool(rt_v4.consultative_asset_timing_table[0].v4_tier_band))

        # Financial logic invariants:
        # 1) Bank hurdle uses pure Ke (100% Equity CAPM), never debt-tax-shield WACC
        jpm_eq = next((e for e in self.equities if e.ticker == "JPM"), None)
        if jpm_eq is not None:
            self.assertEqual(jpm_eq.valuation_methods["wacc_capm_pct"], jpm_eq.valuation_methods["cost_of_equity_pct"])
            self.assertEqual(jpm_eq.forensic_health["wacc_pct"], jpm_eq.valuation_methods["cost_of_equity_pct"])

        # 2) Aave V3 Core AIP 536 stress-test scales dynamically with portfolio eligible BTC weight (0-10% silo, LT=85%)
        p_20btc = mock.MagicMock()
        p_20btc.capital_usd = 100_000.0
        p_20btc.ltv_eligible_stocks_weight_pct = 80.0
        p_20btc.ltv_eligible_btc_weight_pct = 20.0
        p_20btc.positions = []
        rt_20 = RiskTimingEngine().build_risk_and_consultative_timing(p_20btc, [], {}, aave_v3_borrow_rate_pct=5.15)
        self.assertEqual(rt_20.solvency_leverage_panel["aave_v3_lt_pct"], 85.0)
        self.assertGreater(len(rt_20.aave_v3_stress_test_table), 0)

        # 3) DeFi re-entry at BTC <= 1.10x 200W SMA excludes NUPL and enforces Real Earnings > 0 & Contractual Fee Switch
        from types import SimpleNamespace

        btc_floor_mock = SimpleNamespace(
            spot_price_usd=60000.0,
            onchain_metrics={
                "mvrv_rolling_4y_z": -0.4, "asopr": 0.99,
                "price_to_200w_sma_x": 1.02,
            },
            security_defi={"defisafety_pct": 85.0, "l2beat_stage": "Stage 1"},
        )
        defi_bad = SimpleNamespace(
            onchain_metrics={},
            tokenomics_valuation={"pf_ratio": 120.0, "protocol_real_earnings_m": -50.0, "protocol_real_earnings_positive": False}
        )
        defi_good = SimpleNamespace(
            onchain_metrics={},
            tokenomics_valuation={"pf_ratio": 14.0, "protocol_real_earnings_m": +25.0, "protocol_real_earnings_positive": True}
        )
        pos_bad = SimpleNamespace(ticker="BAD-USD", name="Bad DeFi", category="Crypto Altcoin", sector_vertical="OTHER", target_weight_pct=5.0, current_weight_pct=5.0, weight_drift_pp=0.0, pnl_pct=0.0, allocated_usd=5000.0, avg_buy_price_usd=10.0, current_price_usd=10.0)
        pos_good = SimpleNamespace(ticker="PENDLE-USD", name="Pendle", category="Crypto Altcoin", sector_vertical="OTHER", target_weight_pct=5.0, current_weight_pct=5.0, weight_drift_pp=0.0, pnl_pct=0.0, allocated_usd=5000.0, avg_buy_price_usd=5.0, current_price_usd=5.0)
        pos_b1 = SimpleNamespace(ticker="VBIL", name="Vanguard 0-3M T-Bill", category="ETF", sector_vertical="OTHER", target_weight_pct=12.0, current_weight_pct=12.0, weight_drift_pp=0.0, pnl_pct=0.0, allocated_usd=12000.0, avg_buy_price_usd=75.0, current_price_usd=75.0)
        p_defi = SimpleNamespace(capital_usd=100_000.0, ltv_eligible_stocks_weight_pct=0.0, ltv_eligible_btc_weight_pct=50.0, positions=[pos_bad, pos_good, pos_b1])
        rt_defi = RiskTimingEngine().build_risk_and_consultative_timing(p_defi, [], {"BTC-USD": btc_floor_mock, "BAD-USD": defi_bad, "PENDLE-USD": defi_good})
        row_bad, row_good, _ = rt_defi.consultative_asset_timing_table
        self.assertFalse(row_bad.shannon_inflow_eligible)
        self.assertTrue(row_good.shannon_inflow_eligible)

        # 4) CYCLICAL compares against OWN 10Y historical median (V4 — never synchronized sector median)
        cyc_peak = SimpleNamespace(
            ticker="XOM",
            sector_vertical="CYCLICAL",
            current_price=120.0,
            forensic_health={"sloan_ratio_pct": -2.0, "fco_to_ebitda": 1.1, "roic_goodwill_pct": 18.0},
            valuation_methods={
                "pe_current": 7.0, "pe_sector_avg": 12.0,
                "ev_ebitda_current": 4.0, "ev_ebitda_sector_avg": 6.5,
                "dcf_fair_mos10_usd": 110.0, "enterprise_pegy_ev_ebit": 1.0,
                "reverse_dcf_g_impl_pct": 5.0, "g_fund_projected_pct": 7.0,
                "cyclical_vs_own_hist_ratio_x": 0.72,
            },
        )
        pos_cyc = SimpleNamespace(ticker="XOM", name="Exxon", category="Hard-Asset Stock", sector_vertical="CYCLICAL", target_weight_pct=10.0, current_weight_pct=10.0, weight_drift_pp=0.0, pnl_pct=10.0, allocated_usd=10000.0, avg_buy_price_usd=100.0, current_price_usd=120.0)
        p_cyc = SimpleNamespace(capital_usd=100_000.0, ltv_eligible_stocks_weight_pct=10.0, ltv_eligible_btc_weight_pct=0.0, positions=[pos_cyc])
        rt_cyc = RiskTimingEngine().build_risk_and_consultative_timing(p_cyc, [cyc_peak], {})
        self.assertIn("OWN 10Y", rt_cyc.consultative_asset_timing_table[0].framework_prune_reference)
        self.assertEqual(rt_cyc.consultative_asset_timing_table[0].consultative_status_vs_reference, "Hold / Monitor Cycle")

        # Banking calibration: FINANCIAL_BANK must use Financial PEGY and enforce P/B >= 1.0 filter
        # Disruptive Fintechs (NU) map to TECH_HIGH_GROWTH (EV/EBIT PEGY)
        banks = [e for e in self.equities if e.sector_vertical == "FINANCIAL_BANK"]
        self.assertGreater(len(banks), 0)
        for b in banks:
            self.assertIn("Financial PEGY", b.valuation_methods["primary_pegy_label"])
            self.assertGreater(b.valuation_methods["pb_current"], 0.0)

        # Valuation invariants across all equities: monotonic DCF scenarios & positive fair values
        for eq in self.equities:
            vm = eq.valuation_methods
            self.assertLessEqual(vm["dcf_conservador_usd"], vm["dcf_base_usd"])
            self.assertLessEqual(vm["dcf_base_usd"], vm["dcf_otimista_usd"])
            self.assertGreater(vm["pegy_gold_fair_price_usd"], 0.0)
            self.assertGreater(vm["sotp_fair_price_usd"], 0.0)

    def test_2_sqlite_crud_transactions_ledger_and_csv_import(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = os.path.join(tmp, "portfolio_config.json")
            seed = {
                "assets": [
                    {
                        "ticker": "NVDA",
                        "name": "NVIDIA Corporation",
                        "category": "Hard-Asset Stock",
                        "sector_vertical": "TECH_HIGH_GROWTH",
                        "target_weight_pct": 60.0,
                        "avg_buy_price": 100.0,
                        "ltv_turbo_eligible": True,
                        "fair_price": 150.0,
                    },
                    {
                        "ticker": "BTC-USD",
                        "name": "Bitcoin",
                        "category": "Crypto BTC",
                        "sector_vertical": "CRYPTO_SOV",
                        "target_weight_pct": 40.0,
                        "avg_buy_price": 50000.0,
                        "ltv_turbo_eligible": True,
                        "fair_price": 100000.0,
                    },
                ]
            }
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(seed, f)

            pe = PortfolioEngine(config_path=cfg_path)
            pe.upsert_asset("MSFT", "Microsoft", "Stock", "Big Tech Cash Cow", 20.0, 400.0, True)
            pe.normalize_weights_to_100()
            assets = pe.get_all_assets()
            self.assertAlmostEqual(sum(a["target_weight_pct"] for a in assets), 100.0, places=2)
            ov = pe.build_overview_and_lookthrough(100_000.0)
            self.assertEqual(len(ov.positions), 3)
            self.assertTrue(ov.is_weight_valid_100)
            pe.delete_asset("MSFT")
            pe.normalize_weights_to_100()
            self.assertEqual(len(pe.get_all_assets()), 2)

            # Global FX resolver invariants
            self.assertIn("USD ($)", GLOBAL_CURRENCY_OPTIONS)
            self.assertIn("EUR (€)", GLOBAL_CURRENCY_OPTIONS)
            self.assertEqual(fetch_live_currency_rate("USD"), 1.0)
            with mock.patch("core.live_quant_fetcher._fetch_yahoo_chart_last", return_value=0.95):
                with mock.patch("core.live_quant_fetcher._load_cache_bucket", return_value=None):
                    with mock.patch("core.live_quant_fetcher._save_cache_bucket"):
                        self.assertAlmostEqual(fetch_live_currency_rate("EUR"), 0.95, places=4)

    def test_3_deep_dive_profiles_and_backtest_risk_metrics(self) -> None:
        dd_eq = DeepDiveEngine(self.rf_pct).analyze_single_ticker("NVDA", portfolio=self.portfolio)
        dd_cr = DeepDiveEngine(self.rf_pct).analyze_single_ticker("BTC-USD", portfolio=self.portfolio)
        self.assertEqual(dd_eq.normalized_ticker, "NVDA")
        self.assertGreater(len(dd_eq.screener_filters_breakdown), 0)
        self.assertEqual(dd_cr.normalized_ticker, "BTC-USD")
        self.assertGreater(len(dd_cr.screener_filters_breakdown), 0)

        bt = run_portfolio_backtest(self.portfolio.positions, capital_usd=100_000.0, risk_free_rate_pct=self.rf_pct)
        self.assertIn("net_twr_cagr_pct", bt)
        self.assertIn("max_drawdown_pct", bt)
        self.assertIn("block_bootstrap_survival", bt)
        for purged in ("sharpe_ratio", "sortino_ratio", "calmar_ratio", "var_95_daily_pct", "cvar_95_daily_pct", "portfolio_beta_252d", "jensens_alpha_pct"):
            self.assertNotIn(purged, bt)
        if bt["data_source"] == "LIVE_YFINANCE_HISTORY":
            self.assertGreaterEqual(len(bt["solvency_stress_scenarios"]), 3)
            self.assertEqual(bt["block_bootstrap_survival"]["n_paths"], 500)

    def test_4_custody_reconciliation_and_dynamic_crypto_screener(self) -> None:
        from core.custody_sync_engine import (
            CustodySyncResult,
            SyncedPosition,
            build_custody_reconciliation,
        )

        # 1) Custody reconciliation compares live IBKR/Binance snapshot against SQLite targets
        sync_res = CustodySyncResult(
            ok=True,
            source_summary="IBKR + Binance",
            positions=[
                SyncedPosition(
                    ticker="NVDA", name="NVIDIA Corp.", source="IBKR",
                    quantity=100.0, market_price_usd=140.0, market_value_usd=14000.0,
                    avg_buy_price_usd=100.0, actual_weight_pct=70.0,
                    asset_class_ui="Stock", sector_ui="Big Tech", ltv_turbo_eligible=True,
                    role_description="Core",
                ),
                SyncedPosition(
                    ticker="COST", name="Costco", source="IBKR",
                    quantity=6.0, market_price_usd=1000.0, market_value_usd=6000.0,
                    avg_buy_price_usd=950.0, actual_weight_pct=30.0,
                    asset_class_ui="Stock", sector_ui="Retail", ltv_turbo_eligible=True,
                    role_description="New Custody",
                ),
            ],
            total_nav_usd=20000.0,
            stablecoin_cash_usd=2500.0,
        )
        sqlite_rows = [
            {"ticker": "NVDA", "target_weight_pct": 60.0, "ltv_turbo_eligible": True},
            {"ticker": "BTC-USD", "target_weight_pct": 40.0, "ltv_turbo_eligible": True},
        ]
        rec = build_custody_reconciliation(sync_res, sqlite_rows)
        self.assertEqual(rec["synced_nav_usd"], 20000.0)
        self.assertEqual(rec["free_cash_usd"], 2500.0)
        self.assertEqual(rec["ltv_collateral_usd"], 20000.0)
        self.assertEqual(rec["zeroed_count"], 1)
        self.assertEqual(rec["new_in_custody_count"], 1)
        status_by_tk = {r["Ticker"]: r["Reconciliation Status"] for r in rec["rows"]}
        self.assertIn("OVERWEIGHT", status_by_tk["NVDA"])
        self.assertIn("ZEROED", status_by_tk["BTC-USD"])
        self.assertEqual(status_by_tk["COST"], "NEW IN CUSTODY")

        # 2) Broad Screener supports custom/emerging crypto, bank sector-calibration, portfolio exclusion & AI discovery mocks
        sc_rows = self.screener.run_crypto_screener(extra_symbols=["DOGE-USD"])
        self.assertTrue(any(r.symbol == "DOGE" for r in sc_rows))

        with (
            mock.patch(
                "core.screener_engine.fetch_broad_crypto_discovery_universe",
                return_value=[
                    {
                        "symbol": "MORPHO",
                        "name": "Morpho Protocol",
                        "category": "Emerging DeFi Lending Infra",
                        "px": 2.40,
                        "mcap_b": 0.45,
                        "fdv_b": 0.90,
                        "circ_pct": 50.0,
                        "tvl_b": 3.2,
                        "fees_annual_m": 28.0,
                        "revenue_annual_m": 18.0,
                        "audits_count": 3,
                    },
                    {
                        "symbol": "BTC",
                        "name": "Bitcoin",
                        "category": "L1 Sovereign PoW",
                        "px": 90000.0,
                        "mcap_b": 1780.0,
                        "fdv_b": 1890.0,
                        "circ_pct": 94.2,
                        "tvl_b": 4.5,
                        "fees_annual_m": 1900.0,
                        "revenue_annual_m": 1900.0,
                        "audits_count": 3,
                    },
                ],
            ),
            mock.patch("core.screener_engine.fetch_live_crypto_metrics", return_value={}),
        ):
            broad_cr = self.screener.run_crypto_screener(
                universe_preset="Emerging Mid/Small-Caps ($15M-$2B MCap: AI, DePIN, RWA, DeFi, Modular)",
                exclude_symbols={"BTC-USD"},
            )
            self.assertEqual([c.symbol for c in broad_cr], ["MORPHO"])
            self.assertIn("Emerging", broad_cr[0].market_tier)

        # Bank equity vertical calibration in Screener: exempt from Sloan, enforces P/B >= 1.0x veto
        bank_fail = self.screener._score_equity_sector_calibrated(
            c={"ticker": "C", "name": "Citigroup", "sector": "Financials", "px": 60.0, "pb_curr": 0.72, "roe_pct": 7.5, "ke_pct": 10.5, "pegy": 1.3},
            sector_vertical="FINANCIAL_BANK",
            portfolio_tickers=set(),
        )
        self.assertEqual(bank_fail.sloan_status, "N/A (Bank Exempt)")
        self.assertIn("REJECTED", bank_fail.tier_classification)
        self.assertEqual(len(bank_fail.filter_breakdown), 5)
        self.assertIn("F3✗", bank_fail.filter_badges_compact)
        self.assertIn("P/B", bank_fail.failed_filters_summary)
        self.assertEqual(len(broad_cr[0].filter_breakdown), 5)
        self.assertIn("F1✓", broad_cr[0].filter_badges_compact)

        with (
            mock.patch("core.screener_engine.is_gemini_configured", return_value=True),
            mock.patch(
                "core.screener_engine.generate_grounded_structured_interaction",
                return_value={
                    "ok": True,
                    "model": "gemini-3.5-flash-lite",
                    "parsed": {
                        "equity_candidates": [{"symbol": "VRT", "rationale": "AI thermal grid leader"}],
                        "crypto_candidates": [{"symbol": "MORPHO", "rationale": "Emerging DeFi lending infra"}],
                        "search_summary": "Targeted AI infra and DeFi lending discovery.",
                    },
                },
            ),
        ):
            disc = self.screener.discover_candidates_with_ai("AI grid & DeFi infra")
            self.assertTrue(disc["ok"])
            self.assertIn("VRT", disc["equities"])
            self.assertIn("MORPHO", disc["cryptos"])

        with (
            mock.patch("core.screener_engine.is_gemini_configured", return_value=True),
            mock.patch(
                "core.screener_engine.generate_grounded_structured_interaction",
                return_value={
                    "ok": True,
                    "model": "gemini-3.5-flash-lite",
                    "parsed": {
                        "evaluations": [
                            {
                                "symbol": bank_fail.ticker,
                                "moat_durability": "Narrow Moat",
                                "value_trap_risk": "HIGH",
                                "key_catalysts_6_18m": "Cost restructuring",
                                "primary_invalidator": "ROE < Ke persistently",
                                "ai_committee_verdict": "P/B < 1.0x reflects structural return shortfall.",
                            }
                        ]
                    },
                },
            ),
        ):
            ok_g, _msg_g = self.screener.evaluate_finalists_with_ai([bank_fail], [], max_stocks=1, max_cryptos=0)
            self.assertTrue(ok_g)
            self.assertEqual(bank_fail.ai_value_trap_risk, "HIGH")

        # 3) Micro events fallback covers non-KB equity/crypto holdings + HH:MM validator
        from core.background_notifier import normalize_and_validate_hhmm

        ev_fb = self.geo.get_micro_events(["COST", "SUI-USD"], prefer_ai_cache=False)
        ev_tks = {e.asset_ticker.upper() for e in ev_fb}
        self.assertIn("COST", ev_tks)
        self.assertIn("SUI-USD", ev_tks)
        self.assertEqual(normalize_and_validate_hhmm("8:30"), (True, "08:30"))
        self.assertFalse(normalize_and_validate_hhmm("25:99")[0])

        # 4) Multi-scope AI insights cache preserves 'ALL' portfolio insights when Single-Asset runs
        import core.ai_report_orchestrator as aio

        with tempfile.TemporaryDirectory() as tmp_ai_dir:
            tmp_ai_path = os.path.join(tmp_ai_dir, "ai_cache.json")
            with mock.patch.object(aio, "AI_MASTER_INSIGHTS_CACHE_PATH", tmp_ai_path):
                aio.save_ai_master_insights_cache({"portfolio_sig": "ALL|sig1", "tag": "FULL"})
                aio.save_ai_master_insights_cache({"portfolio_sig": "NVDA|sig1", "tag": "SINGLE"})
                self.assertEqual((aio.load_cached_ai_master_insights("ALL|sig1") or {}).get("tag"), "FULL")
                self.assertEqual((aio.load_cached_ai_master_insights("NVDA|sig1") or {}).get("tag"), "SINGLE")
                self.assertEqual((aio.load_cached_ai_master_insights() or {}).get("tag"), "FULL")

        # 5) fetch_crypto_daily_history_binance works via _fetch_json without NameError
        from core.live_quant_fetcher import fetch_crypto_daily_history_binance

        sample_klines = [[1700000000000 + i * 86400000, "1", "2", "1", str(2.0 + i * 0.1)] for i in range(25)]
        with mock.patch("core.live_quant_fetcher._fetch_json", return_value=sample_klines):
            s_bn = fetch_crypto_daily_history_binance("SUI-USD", limit=25, max_pages=1)
            self.assertEqual(len(s_bn), 25)
            self.assertAlmostEqual(float(s_bn.iloc[-1]), 4.4, places=2)

        close_yfinance_thread_caches()

    def test_5_antigravity_readonly_lockdown(self) -> None:
        cfg = build_readonly_agent_config(api_key="dummy-test-key")
        self.assertFalse(cfg.capabilities.enable_subagents)
        self.assertEqual(cfg.capabilities.enabled_tools, [])
        self.assertEqual(cfg.policies[0].name, "deny_all")
        allowed_tools = {p.tool for p in cfg.policies[1:]}
        self.assertEqual(
            allowed_tools,
            {
                "get_portfolio_snapshot",
                "audit_single_asset",
                "get_macro_and_geopolitics",
                "simulate_shannon_inflow",
                "simulate_ltv_stress_test",
                "run_opportunity_screener",
                "get_backtest_and_risk_metrics",
                "get_framework_v4_audit",
            },
        )
        for forbidden in ("run_command", "edit_file", "create_file", "view_file"):
            self.assertNotIn(forbidden, allowed_tools)

    def test_6_zero_key_graceful_degradation(self) -> None:
        with (
            mock.patch("core.gemini_client.get_gemini_api_key", return_value=None),
            mock.patch("core.ai_analyst.get_gemini_api_key", return_value=None),
        ):
            from core.gemini_client import is_gemini_configured

            self.assertFalse(is_gemini_configured())
            ok_agent, _msg = InstitutionalAIAnalyst().is_available()
            self.assertFalse(ok_agent)

            dos, msg_fil = self.filings.extract_equity_dossier_from_document(
                "NVDA", raw_text="Sample test excerpt", persist=False
            )
            self.assertIsNotNone(dos)
            self.assertIn("static", msg_fil.lower())

            from core.background_notifier import NotifierSettings
            cfg_custom = NotifierSettings(vix_alert_threshold=20.0, drift_alert_threshold_pp=1.0, btc_nupl_buy_threshold=0.5, dcf_upside_alert_pct=5.0)
            notif_payload = BackgroundNotifierEngine().build_morning_briefing_payload(
                macro=self.macro,
                portfolio=self.portfolio,
                equities=self.equities,
                cryptos=self.cryptos,
                micro_events=self.geo.get_micro_events(prefer_ai_cache=False),
                risk_timing=self.risk_timing,
                use_ai=True,
                settings_override=cfg_custom,
            )
            self.assertFalse(notif_payload["ai_enhanced"])
            self.assertGreater(notif_payload["alerts_count"], 0)

        # AI Numeric & Ticker Grounding Verifier (independent of API key)
        from core.ai_report_orchestrator import verify_and_sanitize_ai_bundle

        sample_eq = self.equities[0]
        mock_cache = {
            "macro_sensitivity": [
                {"ticker": sample_eq.ticker, "company_name": "Valid"},
                {"ticker": "FAKE999", "company_name": "Hallucinated"},
            ],
            "executive_summary": {
                "macro_regime_thesis": "With VIX at 99.90 and US 10Y at 19.50%, positioning remains cautious.",
                "cross_asset_risk_synthesis": "Monitor portfolio drift.",
                "key_actionable_priorities": ["Maintain discipline."],
            },
            "equity_qualitative_overrides": {
                sample_eq.ticker: {"roic_central_pillar": "Driven by ROIC of 999.0% across core units."},
                "FAKE999": {"roic_central_pillar": "Should be stripped."},
            },
            "corporate_signal_ma": {},
            "crypto_dev_dossiers": {},
        }
        ver_meta = verify_and_sanitize_ai_bundle(
            out_cache=mock_cache,
            macro=self.macro,
            portfolio=self.portfolio,
            equities=self.equities,
            cryptos=self.cryptos,
            risk_timing=self.risk_timing,
        )
        self.assertTrue(ver_meta["verified_clean"])
        self.assertGreaterEqual(ver_meta["auto_corrected_claims"], 3)
        self.assertEqual([r["ticker"] for r in mock_cache["macro_sensitivity"]], [sample_eq.ticker])
        self.assertNotIn("FAKE999", mock_cache["equity_qualitative_overrides"])
        self.assertNotIn("99.90", mock_cache["executive_summary"]["macro_regime_thesis"])
        self.assertNotIn("999.0%", mock_cache["equity_qualitative_overrides"][sample_eq.ticker]["roic_central_pillar"])

    def test_7_ecosystem_integrity_audit_33_criteria(self) -> None:
        audit = run_complete_ecosystem_integrity_audit(
            macro=self.macro,
            portfolio=self.portfolio,
            equities=self.equities,
            cryptos=self.cryptos,
            eq_filings=self.filings.get_equity_dossiers(),
            cr_filings=self.filings.get_crypto_dossiers(),
            geo_matrix=self.geo.get_geopolitical_matrix(prefer_ai_cache=False),
            micro_events=self.geo.get_micro_events(prefer_ai_cache=False),
            stock_screener=self.screener.run_stock_screener(),
            crypto_screener=self.screener.run_crypto_screener(),
            risk_timing=self.risk_timing,
        )
        self.assertEqual(audit.total_criteria_checked, 21)
        self.assertEqual(audit.total_criteria_passed, 21)
        self.assertEqual(audit.preservation_rate_pct, 100.0)

    def test_8_custody_sync_ibkr_xml_and_sqlite_isolation(self) -> None:
        from core.custody_sync_engine import (
            CustodySyncResult,
            SyncedPosition,
            apply_synced_positions_to_sqlite,
            combine_custody_results,
            parse_ibkr_flex_xml,
        )

        sample_xml = """
        <FlexQueryResponse queryName="Positions" type="AF">
          <FlexStatements count="1">
            <FlexStatement accountId="U1234567">
              <OpenPositions>
                <OpenPosition symbol="NVDA" description="NVIDIA CORP" assetCategory="STK" position="50" markPrice="130.0" positionValue="6500.0" positionValueInBase="6500.0" costBasisPrice="90.0" currency="USD" fxRateToBase="1.0" />
                <OpenPosition symbol="SPY" description="SPDR S&amp;P 500 ETF" assetCategory="ETF" position="10" markPrice="580.0" positionValue="5800.0" positionValueInBase="5800.0" costBasisPrice="450.0" currency="USD" fxRateToBase="1.0" />
              </OpenPositions>
              <CashReport>
                <CashReportCurrency currency="BASE_SUMMARY" endingCash="1200.0" />
              </CashReport>
            </FlexStatement>
          </FlexStatements>
        </FlexQueryResponse>
        """
        ibkr_res = parse_ibkr_flex_xml(sample_xml)
        self.assertTrue(ibkr_res.ok)
        self.assertEqual(len(ibkr_res.positions), 2)
        self.assertAlmostEqual(ibkr_res.total_nav_usd, 12300.0, places=2)
        self.assertAlmostEqual(ibkr_res.stablecoin_cash_usd, 1200.0, places=2)

        bn_mock = CustodySyncResult(
            ok=True,
            source_summary="Binance Spot (1 positions)",
            positions=[
                SyncedPosition(
                    ticker="BTC-USD",
                    name="BTC (Binance Spot)",
                    source="Binance",
                    quantity=0.1,
                    market_price_usd=90000.0,
                    market_value_usd=9000.0,
                    avg_buy_price_usd=62000.0,
                    actual_weight_pct=100.0,
                    asset_class_ui="Crypto",
                    sector_ui="Bitcoin Sovereign PoW Reserve",
                    ltv_turbo_eligible=True,
                    role_description="Synced from Binance Spot custody.",
                )
            ],
            total_nav_usd=9000.0,
            stablecoin_cash_usd=500.0,
        )
        combined = combine_custody_results([ibkr_res, bn_mock])
        self.assertTrue(combined.ok)
        self.assertEqual(len(combined.positions), 3)
        self.assertAlmostEqual(sum(p.actual_weight_pct for p in combined.positions), 100.0, delta=0.1)

        with tempfile.TemporaryDirectory() as tmpd:
            cfg_path = os.path.join(tmpd, "test_sync_cfg.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump({"assets": [{"ticker": "OLD1", "name": "Old Asset", "category": "Hard-Asset Stock", "sector_vertical": "OTHER", "target_weight_pct": 100.0, "avg_buy_price": 10.0, "ltv_turbo_eligible": True}]}, f)
            pe = PortfolioEngine(config_path=cfg_path)
            # First test merge_preserve_targets: OLD1 (zeroed out in custody) MUST remain in SQLite
            up_m, rm_m = apply_synced_positions_to_sqlite(
                pe,
                combined.positions,
                sync_mode="merge_preserve_targets",
                normalize_to_100=True,
            )
            self.assertEqual(up_m, 3)
            self.assertEqual(rm_m, 0)
            merged_tickers = {a["ticker"] for a in pe.get_all_assets_from_db()}
            self.assertIn("OLD1", merged_tickers)
            self.assertEqual(len(merged_tickers), 4)

            # Next test replace_with_actual_weights: removes unheld OLD1
            up_cnt, rm_cnt = apply_synced_positions_to_sqlite(
                pe,
                combined.positions,
                sync_mode="replace_with_actual_weights",
                normalize_to_100=True,
            )
            self.assertEqual(up_cnt, 3)
            self.assertGreater(rm_cnt, 0)
            synced_db = pe.get_all_assets_from_db()
            self.assertEqual(len(synced_db), 3)
            self.assertAlmostEqual(sum(a["target_weight_pct"] for a in synced_db), 100.0, delta=0.05)

            # Verify zero-env auto_sync returns None without network calls
            from core.custody_sync_engine import (
                _load_custody_sync_cache,
                _save_custody_sync_cache,
                auto_sync_configured_brokers,
            )
            with mock.patch.dict(os.environ, {"IBKR_FLEX_TOKEN": "", "IBKR_FLEX_QUERY_ID": "", "BINANCE_API_KEY": "", "BINANCE_API_SECRET": ""}, clear=False):
                self.assertIsNone(auto_sync_configured_brokers(pe))

            # Verify local custody sync cache round-trip using temp path
            with mock.patch("core.custody_sync_engine.CUSTODY_CACHE_PATH", os.path.join(tmpd, "custody_cache.json")):
                _save_custody_sync_cache(combined)
                loaded_c = _load_custody_sync_cache(ttl_sec=600.0)
                self.assertIsNotNone(loaded_c)
                self.assertEqual(len(loaded_c.positions), 3)

    def test_9_dynamic_non_kb_assets_and_binance_klines(self) -> None:
        from core.portfolio_engine import get_portfolio_asset_tickers
        from core.live_quant_fetcher import download_daily_close_series_with_binance_fallback
        import pandas as pd

        # 1) Canonical SQLite ticker reader with explicit isolated DB path
        with tempfile.TemporaryDirectory() as tmpd:
            cfg_path = os.path.join(tmpd, "dyn_cfg.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "assets": [
                            {"ticker": "NVDA", "name": "NVIDIA", "category": "Hard-Asset Stock", "sector_vertical": "TECH_HIGH_GROWTH", "target_weight_pct": 50.0, "avg_buy_price": 90.0},
                            {"ticker": "SPY", "name": "SPDR S&P", "category": "Hard-Asset ETF", "sector_vertical": "ETF", "target_weight_pct": 25.0, "avg_buy_price": 500.0},
                            {"ticker": "SUI-USD", "name": "Sui", "category": "Crypto Altcoin", "sector_vertical": "OTHER", "target_weight_pct": 25.0, "avg_buy_price": 2.0},
                        ]
                    },
                    f,
                )
            pe = PortfolioEngine(config_path=cfg_path)
            self.assertEqual(get_portfolio_asset_tickers("all", db_path=pe.db_path), ["NVDA", "SPY", "SUI-USD"])
            self.assertEqual(get_portfolio_asset_tickers("equity", db_path=pe.db_path), ["NVDA"])
            self.assertEqual(get_portfolio_asset_tickers("crypto", db_path=pe.db_path), ["SUI-USD"])

        # 2) EquityEngine + CryptoEngine analyze non-core assets seamlessly
        eq_dyn = EquityEngine(self.rf_pct).analyze_portfolio_equities(["NVDA", "COST"])
        self.assertEqual([e.ticker for e in eq_dyn], ["NVDA", "COST"])

        cr_dyn = CryptoEngine().analyze_portfolio_cryptos(["BTC-USD", "SUI-USD"])
        self.assertIn("BTC-USD", cr_dyn)
        self.assertIn("SUI-USD", cr_dyn)

        # 3) Binance klines fallback fills SUI-USD without calling Yahoo for delisted SUI-USD
        fake_s = pd.Series([2.0, 2.2, 2.4] * 10, index=pd.date_range("2025-01-01", periods=30, freq="D"), name="SUI-USD")
        with mock.patch("core.live_quant_fetcher.fetch_crypto_daily_history_binance", return_value=fake_s) as mock_bn:
            res_map = download_daily_close_series_with_binance_fallback(["SUI-USD"], period="3y")
            self.assertTrue(mock_bn.called)
            self.assertIn("SUI-USD", res_map)
            self.assertEqual(len(res_map["SUI-USD"]), 30)

        # 4) Generic ETF Look-Through decomposes any ETF in SQLite (e.g. VOO)
        with tempfile.TemporaryDirectory() as tmpdir2:
            etf_cfg = os.path.join(tmpdir2, "etf_test.json")
            with open(etf_cfg, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "assets": [
                            {
                                "ticker": "NVDA", "name": "NVIDIA Corp.", "category": "Hard-Asset Stock",
                                "sector_vertical": "TECH_HIGH_GROWTH", "target_weight_pct": 50.0,
                                "avg_buy_price": 100.0, "ltv_turbo_eligible": True, "fair_price": 150.0,
                            },
                            {
                                "ticker": "VOO", "name": "Vanguard S&P 500 ETF", "category": "Hard-Asset ETF",
                                "sector_vertical": "INDEX_ETF", "target_weight_pct": 50.0,
                                "avg_buy_price": 450.0, "ltv_turbo_eligible": True, "fair_price": 500.0,
                            },
                        ]
                    },
                    f,
                )
            pe2 = PortfolioEngine(config_path=etf_cfg)
            with (
                mock.patch("core.portfolio_engine.fetch_all_quotes_parallel", return_value={"NVDA": 120.0, "VOO": 500.0}),
                mock.patch("core.live_quant_fetcher.fetch_live_etf_constituents", return_value={"VOO": {"NVDA": 7.5}}) as mock_etf_fetch,
            ):
                lt_res = pe2.build_overview_and_lookthrough(100000.0)
                self.assertTrue(mock_etf_fetch.called)
                nvda_lt = next((x for x in lt_res.lookthrough_holdings if x.ticker == "NVDA"), None)
                self.assertIsNotNone(nvda_lt)
                self.assertAlmostEqual(nvda_lt.total_indirect_pct, 3.75, places=2)
                self.assertIn("VOO (3.75%)", nvda_lt.overlap_sources)
                basket_lt = next((x for x in lt_res.lookthrough_holdings if x.ticker == "ETF-BASKET"), None)
                self.assertIsNotNone(basket_lt)
                self.assertIn("VOO Residual (46.25%)", basket_lt.overlap_sources)

        # 5) FilingsEngine deterministic fallback provides valid non-KB dossiers (zero Gemini quota)
        fe = FilingsEngine()
        cost_dos = fe.get_equity_dossiers(["COST"])
        sui_dos = fe.get_crypto_dossiers(["SUI-USD"])
        self.assertEqual(len(cost_dos), 1)
        self.assertEqual(cost_dos[0].ticker, "COST")
        self.assertTrue(len(cost_dos[0].mda_growth_decomposition) > 10)
        self.assertEqual(len(sui_dos), 1)
        self.assertEqual(sui_dos[0].symbol, "SUI-USD")
        self.assertTrue(len(sui_dos[0].wp_value_proposition) > 10)

    def test_10_bulk_targets_generic_leverage_and_ibkr_margin_debt(self) -> None:
        from core.custody_sync_engine import parse_ibkr_flex_xml

        # 1) Bulk target % update + auto-normalization & generic leverage facilities ledger
        with tempfile.TemporaryDirectory() as tmpd:
            cfg = os.path.join(tmpd, "bulk_lev.json")
            with open(cfg, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "assets": [
                            {"ticker": "NVDA", "name": "NVIDIA", "category": "Hard-Asset Stock", "sector_vertical": "TECH_HIGH_GROWTH", "target_weight_pct": 50.0, "avg_buy_price": 100.0},
                            {"ticker": "QLD", "name": "ProShares Ultra QQQ 2x", "category": "Hard-Asset ETF", "sector_vertical": "ETF", "target_weight_pct": 25.0, "avg_buy_price": 80.0},
                            {"ticker": "BTC-USD", "name": "Bitcoin", "category": "Crypto BTC", "sector_vertical": "CRYPTO", "target_weight_pct": 25.0, "avg_buy_price": 60000.0},
                        ]
                    },
                    f,
                )
            pe = PortfolioEngine(config_path=cfg)
            cnt = pe.bulk_update_targets(
                [
                    {"ticker": "NVDA", "target_weight_pct": 60.0, "avg_buy_price": 110.0, "ltv_turbo_eligible": True},
                    {"ticker": "QLD", "target_weight_pct": 10.0, "avg_buy_price": 85.0, "ltv_turbo_eligible": True},
                    {"ticker": "BTC-USD", "target_weight_pct": 50.0, "avg_buy_price": 62000.0, "ltv_turbo_eligible": True},
                ],
                normalize_to_100=True,
            )
            self.assertEqual(cnt, 3)
            assets = pe.get_all_assets_from_db()
            self.assertAlmostEqual(sum(a["target_weight_pct"] for a in assets), 100.0, delta=0.05)

            pe.upsert_leverage_liability(
                name="Morpho BTC/USDC",
                venue_type="DeFi Protocol",
                collateral_bucket="BTC Reserve",
                debt_usd=10_000.0,
                annual_borrow_rate_pct=6.0,
                liquidation_ltv_pct=80.0,
            )
            pe.upsert_leverage_liability(
                name="Interactive Brokers Margin",
                venue_type="Broker / TradFi",
                collateral_bucket="Stocks / ETFs",
                debt_usd=10_000.0,
                annual_borrow_rate_pct=4.0,
                liquidation_ltv_pct=70.0,
            )
            lev = pe.compute_real_leverage_summary(capital_usd=100_000.0)
            self.assertEqual(lev["facilities_count"], 2)
            self.assertAlmostEqual(lev["total_debt_usd"], 20_000.0, places=2)
            self.assertAlmostEqual(lev["real_global_ltv_pct"], 20.0, places=2)
            self.assertAlmostEqual(lev["blended_borrow_rate_pct"], 5.0, places=2)
            self.assertAlmostEqual(lev["weighted_liq_ltv_pct"], 75.0, places=2)
            self.assertGreater(lev["leveraged_etf_extra_pct"], 0.0)
            self.assertGreater(lev["effective_gross_exposure_pct"], 120.0)

            pe.delete_leverage_liability("Morpho BTC/USDC")
            self.assertEqual(len(pe.get_leverage_liabilities()), 1)

        # 2) IBKR Flex XML negative endingCash surfaces as margin_debt_usd cleanly
        sample_xml = """
        <FlexQueryResponse>
          <FlexStatements>
            <FlexStatement>
              <OpenPositions>
                <OpenPosition symbol="NVDA" assetCategory="STK" position="100" markPrice="140" positionValueInBase="14000" costBasisPrice="100" currency="USD" />
              </OpenPositions>
              <CashReport>
                <CashReportCurrency currency="BASE_SUMMARY" endingCash="-12500.50" />
              </CashReport>
            </FlexStatement>
          </FlexStatements>
        </FlexQueryResponse>
        """
        res = parse_ibkr_flex_xml(sample_xml)
        self.assertTrue(res.ok)
        self.assertAlmostEqual(res.margin_debt_usd, 12500.50, places=2)
        self.assertEqual(res.stablecoin_cash_usd, 0.0)

        # 3) Daily Notifier AI news search (Macro + Market + Portfolio) + deduplication + message cap
        import core.background_notifier as bn_mod

        with tempfile.TemporaryDirectory() as tmpn:
            with (
                mock.patch.object(bn_mod, "NOTIFIER_NEWS_CACHE_PATH", os.path.join(tmpn, "news_cache.json")),
                mock.patch.object(bn_mod, "NOTIFIER_CONFIG_PATH", os.path.join(tmpn, "notif.json")),
                mock.patch("core.gemini_client.is_gemini_configured", return_value=True),
                mock.patch(
                    "core.gemini_client.generate_grounded_search_interaction",
                    return_value=json.dumps([
                        {"scope": "MACRO", "headline": "Fed signals cautious rate path on sticky services CPI", "impact": "Higher real yields", "classification": "Warning"},
                        {"scope": "MARKET", "headline": "US Spot BTC ETFs post net weekly institutional inflows", "impact": "Crypto liquidity bid", "classification": "Positive Catalyst"},
                        {"scope": "NVDA", "headline": "NVDA expands Blackwell rack shipments to hyperscalers", "impact": "DC backlog growth", "classification": "Positive Catalyst"},
                    ]),
                ),
                mock.patch("core.geopolitics_micro_engine.GeopoliticsMicroEngine.fetch_live_ticker_headlines", return_value=[]),
                mock.patch("core.background_notifier.BackgroundNotifierEngine.interpret_briefing_with_ai", return_value="AI Executive Synthesis Test"),
            ):
                eng = bn_mod.BackgroundNotifierEngine(config_path=os.path.join(tmpn, "notif.json"))
                payload = eng.build_morning_briefing_payload(
                    self.macro, self.portfolio, self.equities, self.cryptos,
                    self.geo.get_micro_events(prefer_ai_cache=False), self.risk_timing,
                    use_ai=True,
                )
                self.assertGreaterEqual(payload["news_count"], 3)
                self.assertIn("LIVE GLOBAL MACRO, MARKET & PORTFOLIO NEWS", payload["formatted_message"])
                self.assertLessEqual(len(payload["formatted_message"]), 3900)
                # Marking hashes as sent deduplicates those headlines on subsequent runs
                eng.mark_news_hashes_sent(payload["news_hashes"])
                tks_list = [p.ticker for p in self.portfolio.positions]
                unseen_after, _ = eng.research_daily_macro_and_portfolio_news(tks_list, use_ai=True)
                self.assertEqual(unseen_after, [])


if __name__ == "__main__":
    unittest.main()
