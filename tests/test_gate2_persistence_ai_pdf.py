"""
Gate 2 regression tests for PDF export null/XSS safety, AI read-only lockdown & grounding,
background notifier env-precedence & null safety, and isolated SQLite persistence.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import logging
import os
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from core.ai_analyst import build_readonly_agent_config, build_readonly_custom_tools
from core.ai_report_orchestrator import (
    AIReportOrchestrator,
    load_cached_ai_master_insights,
    save_ai_master_insights_cache,
    verify_and_sanitize_ai_bundle,
)
from core.background_notifier import BackgroundNotifierEngine, NotifierSettings
from core.crypto_engine import CryptoFullProfile
from core.custody_sync_engine import CustodySyncResult, SyncedPosition, build_custody_reconciliation
from core.deep_dive_engine import DeepDiveResultBundle, ScreenerFilterStep
from core.equity_engine import EquityFullAnalysis
from core.filings_engine import CryptoDocumentaryDossier, EquityDocumentaryDossier
from core.gemini_client import generate_text_interaction
from core.macro_engine import MacroDataBundle
from core.pdf_exporter import InstitutionalPDFExporter
from core.portfolio_engine import PortfolioEngine, PortfolioOverviewBundle, PortfolioPosition
from core.risk_timing_engine import RiskLeverageTimingBundle
from core.screener_engine import CryptoScreenerRow, StockScreenerRow


class TestGate2PersistenceAIPDF(unittest.TestCase):
    def test_01_pdf_builders_nan_inf_none_and_html_injection_safety(self) -> None:
        exporter = InstitutionalPDFExporter()
        nan = float("nan")
        inf = float("inf")
        ninf = float("-inf")

        macro = MacroDataBundle(
            timestamp="2026-12-18 00:00",
            cycle_phase="Incomplete <script>alert(1)</script>",
            basic_metrics=[
                {
                    "Indicator": "CPI <script>x</script>",
                    "Current Value": "N/A",
                    "Rate / Change": "N/A",
                    "Benchmark Reference": "< 2.5%",
                    "Institutional Reading": "Alert <script>",
                }
            ],
            sahm_paired={
                "sahm_current_pct": nan,
                "unrate_3m_ma_pct": inf,
                "paired_verdict": None,
                "payroll_mom_thousands": None,
                "payroll_3m_avg_thousands": ninf,
                "icsa_current": nan,
            },
            sos_indicator={"sos_current": nan, "insured_unemp_13w_ma": None, "status": None},
            pmi_analysis={
                "pmi_services_current": nan,
                "pmi_manufacturing_current": inf,
                "services_vs_mfg_spread": nan,
                "services_gt_manufacturing": None,
                "automated_insight": "<script>pmi</script>",
            },
            yield_curve={
                "spread_10y_2y_pct": nan,
                "spread_10y_2y_bps": inf,
                "us10y_pct": None,
                "us2y_pct": nan,
                "vertices": {"10Y": nan, "2Y": None},
                "uninversion_note": "<script>yc</script>",
            },
            monetary_aggregates={
                "m2_trillions": nan,
                "m2_yoy_chg_pct": inf,
                "dxy_current": None,
                "gold_usd": inf,
                "sp500_current": nan,
                "vix_current": nan,
                "scenario_verdict": "<script>mon</script>",
            },
        )
        pos = PortfolioPosition(
            ticker="NVDA",
            name="NVIDIA <script>",
            category="Tech Stock",
            sector_vertical="TECH_HIGH_GROWTH",
            target_weight_pct=100.0,
            current_weight_pct=nan,
            weight_drift_pp=inf,
            allocated_usd=nan,
            current_price_usd=nan,
            avg_buy_price_usd=100.0,
            pnl_pct=nan,
            pnl_usd=inf,
            ltv_turbo_eligible=True,
            quantity_units=nan,
            role_description="<script>role</script>",
            yield_mechanism="<script>yield</script>",
            price_source="UNAVAILABLE",
        )
        port_empty = PortfolioOverviewBundle(
            capital_usd=nan,
            total_crypto_pct=nan,
            total_hard_assets_pct=inf,
            target_weight_sum_pct=0.0,
            is_weight_valid_100=False,
            weight_validation_message="<script>alert('xss')</script>",
            ltv_eligible_stocks_weight_pct=nan,
            ltv_eligible_btc_weight_pct=0.0,
            total_portfolio_pnl_usd=nan,
            total_portfolio_pnl_pct=inf,
            effective_gross_exposure_pct=nan,
            positions=[],
            lookthrough_holdings=[],
            sector_exposure_summary=[],
        )
        port_full = PortfolioOverviewBundle(
            capital_usd=100_000.0,
            total_crypto_pct=0.0,
            total_hard_assets_pct=100.0,
            target_weight_sum_pct=100.0,
            is_weight_valid_100=True,
            weight_validation_message="OK",
            ltv_eligible_stocks_weight_pct=100.0,
            ltv_eligible_btc_weight_pct=0.0,
            total_portfolio_pnl_usd=nan,
            total_portfolio_pnl_pct=inf,
            effective_gross_exposure_pct=100.0,
            positions=[pos],
            lookthrough_holdings=[],
            sector_exposure_summary=[],
        )
        eq = EquityFullAnalysis(
            ticker="NVDA",
            company_name="NVIDIA <script>",
            sector_vertical="TECH_HIGH_GROWTH",
            sector_label="Tech",
            currency="USD",
            current_price=nan,
            market_cap_b=inf,
            enterprise_value_b=None,
            forensic_health={"sloan_ratio_pct": nan, "fco_to_ebitda": None, "roic_goodwill_pct": nan, "wacc_pct": inf},
            cagr_matrix_12_kpis={"Revenue": {"3y": nan, "5y": inf, "10y": None}},
            valuation_methods={"dcf_base_usd": inf, "dcf_fair_mos10_usd": nan, "magic_formula_rank": nan},
            qualitative_strategy={"roic_op_margin_pct": nan, "roic_cap_turnover_x": inf, "buyback_value_flag": "<script>bb</script>"},
        )
        cr = CryptoFullProfile(
            symbol="BTC-USD",
            name="Bitcoin <script>",
            category="Crypto BTC",
            spot_price_usd=nan,
            market_cap_b=inf,
            fdv_b=None,
            circulating_supply_m=nan,
            max_supply_m=None,
            circulating_pct=nan,
            onchain_metrics={"mvrv_rolling_4y_z": nan, "asopr": None},
            security_defi={"defisafety_pct": nan},
            capital_flows={"stablecoins_netflow_24h_m": None},
            tokenomics_valuation={"nvt_nominal": nan, "protocol_real_earnings_m": nan, "real_yield_pct": inf},
            supply_structure={"unlock_pct_of_circ": nan, "theoretical_post_unlock_price_usd": None},
            derivatives_sentiment={"oi_to_mcap_pct": nan, "fear_and_greed_index": nan},
        )
        rt = RiskLeverageTimingBundle(
            performance_risk_metrics={"net_twr_cagr_pct": nan, "max_drawdown_survival_pct": inf, "realized_permanent_loss_pct": None},
            panic_thermometer={"vix_current": nan, "vix_classification": "N/A"},
            adtv_liquidity_table=[{"Ticker": "NVDA", "Status Slippage": "N/A (Live ADTV Unavailable)"}],
            solvency_leverage_panel={"ibkr_ltv_pct": nan, "btc_aave_ltv_pct": inf, "bolsa_1_status": "<script>ltv</script>"},
            aave_v3_stress_test_table=[{"Aave V3 Stress Scenario": "<script>s</script>", "Annual Interest Cost ($)": nan}],
            framework_rules_documentation=[],
            consultative_asset_timing_table=[],
        )
        ai_exec = {
            "macro_regime_thesis": "Test <script>alert(1)</script>",
            "cross_asset_risk_synthesis": "Risk <img src=x onerror=alert(1)>",
            "key_actionable_priorities": ["Priority <script>p</script>"],
            "model_used": "gemini-4-hydrogen<script>",
        }

        with mock.patch(
            "core.intelligence_reports_engine.IntelligenceReportsEngine.fetch_live_defillama_macro_stats",
            return_value={"total_defi_tvl_b": None},
        ):
            html_empty = exporter.build_complete_html_report(
                macro=macro,
                portfolio=port_empty,
                equities=[],
                cryptos={},
                eq_filings=[],
                cr_filings=[],
                geo_matrix=[],
                micro_events=[],
                risk_timing=rt,
                ai_executive_summary=ai_exec,
                backtest={"portfolio_cagr_pct": nan, "annualized_vol_pct": inf, "shannon_vs_bh": {"shannon_final_usd": nan}},
            )
            html_full = exporter.build_complete_html_report(
                macro=macro,
                portfolio=port_full,
                equities=[eq],
                cryptos={"BTC-USD": cr},
                eq_filings=[],
                cr_filings=[],
                geo_matrix=[],
                micro_events=[],
                risk_timing=None,
                ai_executive_summary=ai_exec,
                backtest=None,
            )

        for rendered in (html_empty, html_full):
            self.assertNotIn("<script>", rendered.lower())
            self.assertNotIn("<svg", rendered.lower())
            if "screener radar" not in rendered.lower():
                self.assertIn("altman", rendered.lower())
            self.assertIn("N/A", rendered)

        # Deep Dive Equity & Crypto + Screener HTML builders
        dd_eq = DeepDiveResultBundle(
            raw_input_ticker="NVDA",
            normalized_ticker="NVDA",
            asset_class="EQUITY",
            in_current_portfolio=True,
            portfolio_position_info={"target_weight_pct": nan, "pnl_pct": inf},
            framework_category_label="Tech <script>",
            sovereign_multiple_name="PEGY",
            sovereign_multiple_value="N/A",
            sovereign_multiple_status="N/A",
            screener_score_0_100=0,
            screener_filters_breakdown=[ScreenerFilterStep(1, "F1 <script>", "N/A", ">0", False, 0, 20, "<script>d</script>")],
            regime_classification="<script>r</script>",
            automated_consultative_verdict="<script>v</script>",
            equity_analysis=eq,
            equity_dossier=EquityDocumentaryDossier(
                ticker="NVDA", company_name="NVIDIA", filing_form_annual="10-K", filing_form_quarterly="10-Q",
                auditor_firm="PwC", auditor_opinion="Clean", sox_404b_controls="Effective",
                mda_growth_decomposition="<script>g</script>", mda_segment_profitability="N/A",
                mda_backlog_rpo="N/A", mda_capex_plan="N/A", item_1a_specific_risks="<script>r</script>",
                footnote_contingencies_litigation="None", footnote_sbc_impact="N/A",
                footnote_revenue_recognition="ASC 606", footnote_debt_maturity_schedule="N/A",
                analyst_target_mean_usd=nan, analyst_recommendations_dist="N/A", analyst_eps_revisions_30d_90d="N/A",
            ),
            forensic_5y_history={"years": ["2025"], "sloan_pct": [nan]},
            mda_quant_breakdown={"Organic Volume (%)": nan},
            insider_form4_summary={"ceo_skin_in_the_game": "<script>", "net_share_count_change_5y_pct": nan},
            share_count_5y_b=[nan],
        )
        dd_cr = DeepDiveResultBundle(
            raw_input_ticker="BTC-USD",
            normalized_ticker="BTC-USD",
            asset_class="CRYPTO",
            in_current_portfolio=False,
            portfolio_position_info=None,
            framework_category_label="Crypto BTC",
            sovereign_multiple_name="MVRV Z",
            sovereign_multiple_value="N/A",
            sovereign_multiple_status="N/A",
            screener_score_0_100=0,
            screener_filters_breakdown=[],
            regime_classification="<script>",
            automated_consultative_verdict="<script>",
            crypto_profile=cr,
            crypto_dossier=CryptoDocumentaryDossier(
                symbol="BTC-USD", name="Bitcoin", wp_title_author="Satoshi", wp_value_proposition="<script>wp</script>",
                wp_consensus_architecture="PoW", wp_value_accrual_mechanism="Scarcity",
                github_core_repos="bitcoin/bitcoin", github_commits_4w=None, github_active_devs_monthly=nan,
                deepdao_status="N/A", recent_governance_proposals="N/A", skin_in_the_game_locked_pct=nan,
                skin_in_the_game_details="N/A", token_sniffer_score=nan, audit_firms="N/A", exploit_history="None",
            ),
            real_earnings_period_breakdown={"daily_real_earnings_usd": nan, "weekly_real_earnings_usd": inf},
            github_peers_comparison=[{"Protocol": "<script>p</script>", "Commits (4w)": nan, "Active Devs (Monthly)": inf}],
        )
        stk_row = StockScreenerRow(
            ticker="TEST", company_name="Test <script>", sector="Semis", country="NL",
            price_usd=nan, sloan_ratio_pct=nan, sloan_status="N/A", fco_to_ebitda=inf, fco_ebitda_status="N/A",
            roic_nopat_pct=nan, wacc_pct=None, current_ratio=nan, interest_coverage_x=inf,
            reverse_dcf_g_impl_pct=inf, g_fund_pct=nan, enterprise_or_fin_pegy=nan, pegy_type="EV/EBIT",
            dcf_fair_mos10_usd=nan, sotp_fair_usd=None, auditor_sox404b="N/A", moat_and_catalysts="<script>",
            filters_passed_count=0, all_5_filters_passed=False, framework_verdict="<script>",
            mcap_b=inf, sector_vertical="TECH_HIGH_GROWTH", failed_filters_summary="<script>",
            quality_score_0_50=None, valuation_score_0_50=None, total_score_0_100=None,
            tier_classification="REJECTED", filter_badges_compact="F1",
            ai_moat_durability="<script>", ai_value_trap_risk="<script>", ai_committee_verdict="<script>",
        )
        cr_row = CryptoScreenerRow(
            symbol="TST-USD", name="Test <script>", category="DeFi", price_usd=nan, market_cap_b=inf, fdv_b=None,
            circulating_supply_pct=nan, monthly_unlock_pct=inf, unlock_status="N/A", post_unlock_theoretical_px=None,
            token_sniffer_score=nan, security_audits="N/A", active_devs_github=None, github_commits_4w=None,
            protocol_real_earnings_m=nan, real_yield_pct=inf, pf_ratio=inf, mvrv_z_score=nan,
            whitepaper_and_dao="<script>", filters_passed_count=0, all_5_filters_passed=False,
            framework_verdict="<script>", tvl_b=None, annual_fees_m=inf,
            market_tier="Emerging", quality_score_0_50=None, valuation_score_0_50=None,
            total_score_0_100=None, tier_classification="REJECTED", filter_badges_compact="C1",
            failed_filters_summary="<script>", ai_moat_durability="<script>", ai_value_trap_risk="<script>",
            ai_committee_verdict="<script>",
        )

        for rendered in (
            exporter.build_deep_dive_html_report(dd_eq),
            exporter.build_deep_dive_html_report(dd_cr),
            exporter.build_screener_html_report([stk_row], [cr_row], thesis_prompt="<script>", ai_summary="<script>"),
        ):
            self.assertNotIn("<script>", rendered.lower())
            self.assertNotIn("<svg", rendered.lower())
            if "screener radar" not in rendered.lower():
                self.assertIn("altman", rendered.lower())
            self.assertIn("N/A", rendered)

    def test_02_ai_readonly_lockdown_grounding_and_zero_deprecated_models(self) -> None:
        from google.antigravity import types

        with tempfile.TemporaryDirectory() as tmpdir:
            with mock.patch("core.ai_analyst.AI_SESSIONS_DIR", tmpdir):
                cfg = build_readonly_agent_config(api_key="DUMMY_TEST_KEY")

        self.assertFalse(cfg.capabilities.enable_subagents)
        self.assertEqual(cfg.capabilities.enabled_tools, types.BuiltinTools.none())
        self.assertEqual(cfg.budget_config.max_model_calls, 8)
        self.assertEqual(cfg.budget_config.max_tool_calls, 12)

        tool_names = [fn.__name__ for fn in cfg.tools]
        self.assertEqual(len(tool_names), 8)
        self.assertIn("get_framework_v4_audit", tool_names)
        for forbidden in ("run_command", "create_file", "edit_file", "delete_file"):
            self.assertNotIn(forbidden, tool_names)

        # Policy belt-and-suspenders: first rule is deny_all ('*'), remaining allow only the 8 custom tools
        deny_policies = [p for p in cfg.policies if p.tool == "*" and str(p.decision).endswith("DENY")]
        allow_tools = {p.tool for p in cfg.policies if str(p.decision).endswith("APPROVE")}
        self.assertGreaterEqual(len(deny_policies), 1)
        self.assertEqual(allow_tools, set(tool_names))

        # Verify verify_and_sanitize_ai_bundle strips hallucinated tickers & scrubs VIX/US10Y when None
        macro_none = SimpleNamespace(monetary_aggregates={"vix_current": None}, yield_curve={"us10y_pct": None})
        port_mock = SimpleNamespace(positions=[SimpleNamespace(ticker="NVDA"), SimpleNamespace(ticker="BTC-USD")])
        eq_mock = [SimpleNamespace(ticker="NVDA", forensic_health={"roic_goodwill_pct": 45.2, "wacc_pct": 9.8})]
        cr_mock = {"BTC-USD": SimpleNamespace(symbol="BTC-USD")}
        rt_none = SimpleNamespace(vix_indicator={"vix_current": None})

        bundle = {
            "macro_sensitivity": [{"ticker": "NVDA"}, {"ticker": "FAKE_TICKER"}],
            "equity_qualitative_overrides": {
                "NVDA": {"moat_classification": "ROIC of 99.0% and WACC of 2.00% and VIX at 22.5 and US 10Y at 4.50%"},
                "FAKE_EQ": {"moat_classification": "bad"},
            },
            "corporate_signal_ma": {"NVDA": {"guidance_delta_summary": "ok"}, "FAKE_MA": {"guidance_delta_summary": "bad"}},
            "crypto_dev_dossiers": {"BTC-USD": {"founder_core_dev_signals": "ok"}, "FAKECOIN": {"founder_core_dev_signals": "bad"}},
            "executive_summary": {
                "macro_regime_thesis": "VIX at 18.40 and US 10Y at 4.42%.",
                "cross_asset_risk_synthesis": "VIX: 25.1",
                "key_actionable_priorities": ["Monitor US 10Y=5.0%"],
            },
        }
        verify_and_sanitize_ai_bundle(bundle, macro_none, port_mock, eq_mock, cr_mock, rt_none)
        self.assertEqual([r["ticker"] for r in bundle["macro_sensitivity"]], ["NVDA"])
        self.assertEqual(list(bundle["equity_qualitative_overrides"].keys()), ["NVDA"])
        self.assertEqual(list(bundle["corporate_signal_ma"].keys()), ["NVDA"])
        self.assertEqual(list(bundle["crypto_dev_dossiers"].keys()), ["BTC-USD"])
        self.assertIn("VIX at N/A", bundle["executive_summary"]["macro_regime_thesis"])
        self.assertIn("US 10Y at N/A", bundle["executive_summary"]["macro_regime_thesis"])
        self.assertIn("ROIC of 45.2%", bundle["equity_qualitative_overrides"]["NVDA"]["moat_classification"])
        self.assertIn("WACC of 9.80%", bundle["equity_qualitative_overrides"]["NVDA"]["moat_classification"])

        # Zero deprecated google.generativeai or gemini-1.5/2.0/2.5 across production code
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self_file = os.path.abspath(__file__)
        dep_hits = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__", ".venv", "venv", "data_cache", "tests")]
            for fn in filenames:
                if not fn.endswith(".py"):
                    continue
                fp = os.path.abspath(os.path.join(dirpath, fn))
                if fp == self_file:
                    continue
                with open(fp, "r", encoding="utf-8", errors="replace") as f:
                    for lineno, line in enumerate(f, 1):
                        if ("google." + "generativeai") in line or re.search(r"gemini-(?:1\.5|2\.0|2\.5)", line):
                            dep_hits.append((fp, lineno))
        self.assertEqual(dep_hits, [])

    def test_03_secret_redaction_and_notifier_env_precedence(self) -> None:
        dummy_secret = "AIzaSyTEST_NO_LEAK_987654"
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": dummy_secret}, clear=False):
            with mock.patch("google.genai.Client", side_effect=RuntimeError(f"Bad key {dummy_secret}")):
                records = []

                class _ListHandler(logging.Handler):
                    def emit(self, record: logging.LogRecord) -> None:
                        records.append(self.format(record))

                handler = _ListHandler()
                logger = logging.getLogger("core.gemini_client")
                logger.addHandler(handler)
                try:
                    res = generate_text_interaction("hi", "sys")
                finally:
                    logger.removeHandler(handler)
                self.assertIsNone(res)
                self.assertFalse(any(dummy_secret in msg for msg in records))

        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "notifier_config.json")
            news_path = os.path.join(tmpdir, "notifier_news_cache.json")
            eng = BackgroundNotifierEngine(config_path=cfg_path)
            with mock.patch.dict(
                os.environ,
                {
                    "TELEGRAM_BOT_TOKEN": "ENV_TG_SECRET",
                    "TELEGRAM_CHAT_ID": "ENV_CHAT_SECRET",
                    "DISCORD_WEBHOOK_URL": "https://discord.com/api/webhooks/ENV_DISC_SECRET",
                },
                clear=False,
            ):
                with mock.patch.object(eng, "_unregister_windows_task", return_value=(True, "ok")):
                    eng.save_settings_and_sync_scheduler(
                        NotifierSettings(
                            enabled=False,
                            telegram_bot_token="ENV_TG_SECRET",
                            telegram_chat_id="ENV_CHAT_SECRET",
                            discord_webhook_url="https://discord.com/api/webhooks/ENV_DISC_SECRET",
                        )
                    )
                with open(cfg_path, "r", encoding="utf-8") as f:
                    raw_disk = f.read()
                self.assertNotIn("ENV_TG_SECRET", raw_disk)
                self.assertNotIn("ENV_CHAT_SECRET", raw_disk)
                self.assertNotIn("ENV_DISC_SECRET", raw_disk)

                with open(cfg_path, "w", encoding="utf-8") as f:
                    json.dump(
                        {
                            "telegram_bot_token": "FILE_TOK",
                            "telegram_chat_id": "FILE_CHAT",
                            "discord_webhook_url": "FILE_DISC",
                        },
                        f,
                    )
                loaded = eng.load_settings()
                self.assertEqual(loaded.telegram_bot_token, "ENV_TG_SECRET")
                self.assertEqual(loaded.telegram_chat_id, "ENV_CHAT_SECRET")
                self.assertIn("ENV_DISC_SECRET", loaded.discord_webhook_url)

                # Redact secret on HTTP error
                with mock.patch("urllib.request.urlopen", side_effect=RuntimeError("Error https://api.telegram.org/botENV_TG_SECRET/sendMessage")):
                    ok, msg = eng.dispatch_notification("test", settings=loaded)
                self.assertFalse(ok)
                self.assertNotIn("ENV_TG_SECRET", msg)
                self.assertIn("[REDACTED]", msg)

            # None-safe morning briefing payload with empty positions list & None macro/LTV fields
            macro_none = SimpleNamespace(
                sahm_paired={"sahm_current_pct": None, "paired_verdict": None},
                yield_curve={"us10y_pct": None, "spread_10y_2y_bps": None},
                monetary_aggregates={"vix_current": None},
                cycle_phase=None,
            )
            port_empty = SimpleNamespace(capital_usd=None, total_portfolio_pnl_pct=None, positions=[])
            rt_none = SimpleNamespace(vix_indicator={"vix_current": None}, convex_ltv_panel={"ltv_global_current_pct": None, "turbo_trigger_status": None})
            with mock.patch("core.background_notifier.NOTIFIER_NEWS_CACHE_PATH", news_path):
                with mock.patch.object(eng, "research_daily_macro_and_portfolio_news", return_value=([], [])):
                    payload = eng.build_morning_briefing_payload(macro_none, port_empty, [], {}, [], rt_none, use_ai=False)
            self.assertIn("N/A", payload["formatted_message"])

    def test_04_sqlite_isolated_crud_btc_only_ltv_and_concurrent_ai_cache(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "portfolio_config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "assets": [
                            {
                                "ticker": "BTC-USD",
                                "name": "Bitcoin",
                                "category": "Crypto BTC",
                                "sector_vertical": "CRYPTO_SOV",
                                "target_weight_pct": 40.0,
                                "avg_buy_price": 50_000.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 100_000.0,
                            },
                            {
                                "ticker": "SOL-USD",
                                "name": "Solana",
                                "category": "Crypto Altcoin",
                                "sector_vertical": "CRYPTO_L1_SMART",
                                "target_weight_pct": 30.0,
                                "avg_buy_price": 100.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 250.0,
                            },
                            {
                                "ticker": "NVDA",
                                "name": "NVIDIA",
                                "category": "Tech Stock",
                                "sector_vertical": "TECH_HIGH_GROWTH",
                                "target_weight_pct": 30.0,
                                "avg_buy_price": 100.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 150.0,
                            },
                        ]
                    },
                    f,
                )
            pe = PortfolioEngine(config_path=cfg_path)
            pe.delete_asset(None)
            pe.delete_asset("")
            pe.delete_asset("   ")
            pe.remove_asset(None)
            self.assertEqual(len(pe.get_all_assets_from_db()), 3)

            with mock.patch(
                "core.portfolio_engine.fetch_all_quotes_parallel",
                return_value={"BTC-USD": 90_000.0, "SOL-USD": 200.0, "NVDA": 140.0},
            ):
                ov = pe.build_overview_and_lookthrough(capital_usd=100_000.0)
            self.assertEqual(ov.ltv_eligible_btc_weight_pct, 40.0)
            self.assertEqual(ov.ltv_eligible_stocks_weight_pct, 30.0)

            # NaN in bulk_update_targets must not store NaN
            updated = pe.bulk_update_targets(
                [{"ticker": "NVDA", "target_weight_pct": float("nan"), "avg_buy_price": float("nan"), "ltv_turbo_eligible": True}]
            )
            self.assertEqual(updated, 1)
            nvda_row = [r for r in pe.get_all_assets_from_db() if r["ticker"] == "NVDA"][0]
            self.assertEqual(nvda_row["target_weight_pct"], 0.0)
            self.assertEqual(nvda_row["avg_buy_price"], 0.0)

            # Concurrent AI master cache writes remain valid JSON & readable
            ai_cache_tmp = os.path.join(tmpdir, "ai_master_insights_cache.json")
            with mock.patch("core.ai_report_orchestrator.AI_MASTER_INSIGHTS_CACHE_PATH", ai_cache_tmp):
                def _worker(idx: int) -> None:
                    save_ai_master_insights_cache({"portfolio_sig": f"ALL|sig{idx % 3}", "generated_at": 1000.0 + idx})
                    loaded = load_cached_ai_master_insights()
                    self.assertIsInstance(loaded, dict)

                with ThreadPoolExecutor(max_workers=8) as pool:
                    list(pool.map(_worker, range(32)))

                with open(ai_cache_tmp, "r", encoding="utf-8") as f:
                    parsed = json.load(f)
                self.assertIn("by_scope", parsed)

    def test_05_bug1_bug6_pdf_adtv_kpi_and_none_deep_dive_resilience(self) -> None:
        exporter = InstitutionalPDFExporter()
        macro = MacroDataBundle(
            timestamp="2026-12-18 00:00",
            cycle_phase="N/A",
            basic_metrics=[],
            sahm_paired={},
            sos_indicator={},
            pmi_analysis={},
            yield_curve={},
            monetary_aggregates={},
        )
        port = PortfolioOverviewBundle(
            capital_usd=100_000.0,
            total_crypto_pct=0.0,
            total_hard_assets_pct=100.0,
            target_weight_sum_pct=100.0,
            is_weight_valid_100=True,
            weight_validation_message="OK",
            ltv_eligible_stocks_weight_pct=100.0,
            ltv_eligible_btc_weight_pct=0.0,
            total_portfolio_pnl_usd=0.0,
            total_portfolio_pnl_pct=0.0,
            effective_gross_exposure_pct=100.0,
            positions=[],
            lookthrough_holdings=[],
            sector_exposure_summary=[],
        )

        # BUG-1: Unavailable ADTV & slippage alerts must NOT emit fake "100% of N positions < 1.0% of Daily ADTV"
        rt_unavail = RiskLeverageTimingBundle(
            performance_risk_metrics={},
            panic_thermometer={"vix_current": None},
            adtv_liquidity_table=[{"Ticker": "NVDA", "Status Slippage": "N/A (Live ADTV Unavailable)"}],
            solvency_leverage_panel={},
            aave_v3_stress_test_table=[],
            framework_rules_documentation=[],
            consultative_asset_timing_table=[],
        )
        rt_slippage = RiskLeverageTimingBundle(
            performance_risk_metrics={},
            panic_thermometer={"vix_current": 18.0},
            adtv_liquidity_table=[
                {"Ticker": "NVDA", "Status Slippage": "Full Institutional Liquidity (< 1% ADTV — Zero Slippage)", "% do ADTV": 0.12},
                {"Ticker": "SMH", "Status Slippage": "SLIPPAGE ALERT (>= 1% ADTV)", "% do ADTV": 1.85},
            ],
            solvency_leverage_panel={},
            aave_v3_stress_test_table=[],
            framework_rules_documentation=[],
            consultative_asset_timing_table=[],
        )
        rt_clean = RiskLeverageTimingBundle(
            performance_risk_metrics={},
            panic_thermometer={"vix_current": 18.0},
            adtv_liquidity_table=[
                {"Ticker": "NVDA", "Status Slippage": "Full Institutional Liquidity (< 1% ADTV — Zero Slippage)", "% do ADTV": 0.12},
                {"Ticker": "MSFT", "Status Slippage": "Full Institutional Liquidity (< 1% ADTV — Zero Slippage)", "% do ADTV": 0.08},
            ],
            solvency_leverage_panel={},
            aave_v3_stress_test_table=[],
            framework_rules_documentation=[],
            consultative_asset_timing_table=[],
        )

        with mock.patch(
            "core.intelligence_reports_engine.IntelligenceReportsEngine.fetch_live_defillama_macro_stats",
            return_value={"total_defi_tvl_b": None},
        ):
            html_unavail = exporter.build_complete_html_report(
                macro=macro, portfolio=port, equities=[], cryptos={}, eq_filings=[], cr_filings=[],
                geo_matrix=[], micro_events=[], risk_timing=rt_unavail,
            )
            html_slip = exporter.build_complete_html_report(
                macro=macro, portfolio=port, equities=[], cryptos={}, eq_filings=[], cr_filings=[],
                geo_matrix=[], micro_events=[], risk_timing=rt_slippage,
            )
            html_clean = exporter.build_complete_html_report(
                macro=macro, portfolio=port, equities=[], cryptos={}, eq_filings=[], cr_filings=[],
                geo_matrix=[], micro_events=[], risk_timing=rt_clean,
            )

        self.assertIn("N/A (Live ADTV Unavailable)", html_unavail)
        self.assertNotIn("100% of 0 positions", html_unavail)
        self.assertIn("1/2 positions &lt; 1.0% ADTV | 1 slippage alert(s)", html_slip)
        self.assertIn("100% of 2 measured positions &lt; 1.0% Daily ADTV", html_clean)

        # BUG-6: build_deep_dive_html_report must survive None sub-bundles for both EQUITY/ETF and CRYPTO
        dd_eq_none = DeepDiveResultBundle(
            raw_input_ticker="SPY",
            normalized_ticker="SPY",
            asset_class="ETF",
            in_current_portfolio=False,
            portfolio_position_info=None,
            framework_category_label="ETF",
            sovereign_multiple_name="P/E",
            sovereign_multiple_value="N/A",
            sovereign_multiple_status="N/A",
            screener_score_0_100=0,
            screener_filters_breakdown=[],
            regime_classification="N/A",
            automated_consultative_verdict="N/A",
            equity_analysis=None,
            equity_dossier=None,
        )
        dd_cr_none = DeepDiveResultBundle(
            raw_input_ticker="BTC-USD",
            normalized_ticker="BTC-USD",
            asset_class="CRYPTO",
            in_current_portfolio=False,
            portfolio_position_info=None,
            framework_category_label="Crypto BTC",
            sovereign_multiple_name="MVRV Z",
            sovereign_multiple_value="N/A",
            sovereign_multiple_status="N/A",
            screener_score_0_100=0,
            screener_filters_breakdown=[],
            regime_classification="N/A",
            automated_consultative_verdict="N/A",
            crypto_profile=None,
            crypto_dossier=None,
        )
        for dd_obj in (dd_eq_none, dd_cr_none):
            rendered_dd = exporter.build_deep_dive_html_report(dd_obj)
            self.assertIn("N/A", rendered_dd)
            self.assertNotIn("<svg", rendered_dd.lower())
            self.assertIn("altman", rendered_dd.lower())

    def test_06_bug2_notifier_positions_none_does_not_crash(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "notifier_config.json")
            news_path = os.path.join(tmpdir, "notifier_news_cache.json")
            eng = BackgroundNotifierEngine(config_path=cfg_path)
            macro_none = SimpleNamespace(
                sahm_paired={"sahm_current_pct": None, "paired_verdict": None},
                yield_curve={"us10y_pct": None, "spread_10y_2y_bps": None},
                monetary_aggregates={"vix_current": None},
                cycle_phase=None,
            )
            port_none = SimpleNamespace(capital_usd=None, total_portfolio_pnl_pct=None, positions=None)
            rt_none = SimpleNamespace(
                vix_indicator={"vix_current": None},
                convex_ltv_panel={"ltv_global_current_pct": None, "turbo_trigger_status": None},
            )
            with mock.patch("core.background_notifier.NOTIFIER_NEWS_CACHE_PATH", news_path):
                with mock.patch.object(eng, "research_daily_macro_and_portfolio_news", return_value=([], [])):
                    payload = eng.build_morning_briefing_payload(
                        macro_none, port_none, None, None, None, rt_none, use_ai=False
                    )
            self.assertIn("0 Holdings", payload["formatted_message"])
            self.assertIn("N/A", payload["formatted_message"])

    def test_07_bug3_altcoin_ltv_excluded_in_portfolio_positions_and_custody_reconciliation(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "portfolio_config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "assets": [
                            {
                                "ticker": "BTC-USD",
                                "name": "Bitcoin",
                                "category": "Crypto BTC",
                                "sector_vertical": "CRYPTO_SOV",
                                "target_weight_pct": 40.0,
                                "avg_buy_price": 50_000.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 100_000.0,
                            },
                            {
                                "ticker": "SOL-USD",
                                "name": "Solana",
                                "category": "Crypto Altcoin",
                                "sector_vertical": "CRYPTO_L1_SMART",
                                "target_weight_pct": 30.0,
                                "avg_buy_price": 100.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 250.0,
                            },
                            {
                                "ticker": "NVDA",
                                "name": "NVIDIA",
                                "category": "Tech Stock",
                                "sector_vertical": "TECH_HIGH_GROWTH",
                                "target_weight_pct": 30.0,
                                "avg_buy_price": 100.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 150.0,
                            },
                        ]
                    },
                    f,
                )
            pe = PortfolioEngine(config_path=cfg_path)
            with mock.patch(
                "core.portfolio_engine.fetch_all_quotes_parallel",
                return_value={"BTC-USD": 90_000.0, "SOL-USD": 200.0, "NVDA": 140.0},
            ):
                ov = pe.build_overview_and_lookthrough(capital_usd=100_000.0)
            pos_by_tk = {p.ticker: p for p in ov.positions}
            self.assertTrue(pos_by_tk["BTC-USD"].ltv_turbo_eligible)
            self.assertTrue(pos_by_tk["NVDA"].ltv_turbo_eligible)
            self.assertFalse(pos_by_tk["SOL-USD"].ltv_turbo_eligible)

            synced = CustodySyncResult(
                ok=True,
                source_summary="Test",
                positions=[
                    SyncedPosition("BTC-USD", "Bitcoin", "Binance", 0.4, 100_000.0, 40_000.0, 50_000.0, 40.0, "Crypto", "Bitcoin", True, ""),
                    SyncedPosition("SOL-USD", "Solana", "Binance", 150.0, 200.0, 30_000.0, 100.0, 30.0, "Altcoin", "L1", True, ""),
                    SyncedPosition("NVDA", "NVIDIA", "IBKR", 200.0, 150.0, 30_000.0, 100.0, 30.0, "Stock", "Tech", True, ""),
                ],
                total_nav_usd=100_000.0,
            )
            recon = build_custody_reconciliation(synced, pe.get_all_assets_from_db())
            self.assertEqual(recon["ltv_collateral_usd"], 70_000.0)
            row_by_tk = {r["Ticker"]: r for r in recon["rows"]}
            self.assertEqual(row_by_tk["BTC-USD"]["LTV Collateral"], "YES")
            self.assertEqual(row_by_tk["NVDA"]["LTV Collateral"], "YES")
            self.assertEqual(row_by_tk["SOL-USD"]["LTV Collateral"], "NO")

    def test_08_bug4_concurrent_8thread_sqlite_to_json_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            cfg_path = os.path.join(tmpdir, "portfolio_config.json")
            with open(cfg_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "assets": [
                            {
                                "ticker": "BTC-USD",
                                "name": "Bitcoin",
                                "category": "Crypto BTC",
                                "sector_vertical": "CRYPTO_SOV",
                                "target_weight_pct": 100.0,
                                "avg_buy_price": 50_000.0,
                                "ltv_turbo_eligible": True,
                                "fair_price": 100_000.0,
                            }
                        ]
                    },
                    f,
                )
            pe = PortfolioEngine(config_path=cfg_path)
            errors = []

            def _sync_worker(idx: int) -> None:
                try:
                    pe._sync_sqlite_to_json()
                    for attempt in range(6):
                        try:
                            with open(cfg_path, "r", encoding="utf-8") as f:
                                data = json.load(f)
                            self.assertEqual(len(data["assets"]), 1)
                            break
                        except PermissionError:
                            if attempt == 5:
                                raise
                except Exception as exc:
                    errors.append(f"worker_{idx}: {type(exc).__name__}: {exc}")

            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(_sync_worker, range(40)))
            self.assertEqual(errors, [])

    def test_09_bug5_ai_sanitizer_handles_positions_none_and_scrubs_none_roic_wacc(self) -> None:
        macro_none = SimpleNamespace(monetary_aggregates={"vix_current": None}, yield_curve={"us10y_pct": None})
        port_none = SimpleNamespace(positions=None)
        eq_none = [SimpleNamespace(ticker="NVDA", forensic_health={"roic_goodwill_pct": None, "wacc_pct": None})]
        bundle = {
            "equity_qualitative_overrides": {
                "NVDA": {"moat_classification": "ROIC of 99.9% and WACC of 1.50%"},
                "FAKE_TICKER": {"moat_classification": "strip"},
            },
            "corporate_signal_ma": {
                "NVDA": {"guidance_delta_summary": "ROIC: 88.0% | WACC: 3.00%"},
            },
        }
        verify_and_sanitize_ai_bundle(bundle, macro_none, port_none, eq_none, {}, None)
        self.assertEqual(list(bundle["equity_qualitative_overrides"].keys()), ["NVDA"])
        self.assertEqual(
            bundle["equity_qualitative_overrides"]["NVDA"]["moat_classification"],
            "ROIC of N/A and WACC of N/A",
        )
        self.assertEqual(
            bundle["corporate_signal_ma"]["NVDA"]["guidance_delta_summary"],
            "ROIC: N/A | WACC: N/A",
        )


if __name__ == "__main__":
    unittest.main()
