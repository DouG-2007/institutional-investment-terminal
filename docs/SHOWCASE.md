# 🎨 Project Presentation, Live AI Outputs & Visual Showcase

<div align="center">

[**📖 Overview & Documentation**](../README.md) · **🎨 Presentation & Live Samples (Active)** · [**🏗️ Architecture**](../README.md#-internal-architecture) · [**🚀 Quick Start**](../README.md#-installation--execution-guide)

</div>

---

> **Live End-to-End Verification Run (`2026-12-04`, Full Deep Hydration + AI Quality Gate + Read-Only Antigravity SDK Agent):**  
> All screenshots, PDF previews, quantitative metrics, and AI outputs below were generated directly from the live terminal running against real market, SEC EDGAR, FRED, DeFiLlama, CoinMetrics, and CoinGecko data (`USD 100,000` reference portfolio).

---

## 🎯 Executive Presentation: Why This Terminal Exists

Institutional-grade portfolio management usually breaks down across disconnected spreadsheets, fragmented brokerage portals, superficial retail multiples, and ungrounded LLM prompts that hallucinate numbers.

This terminal solves that with an **ironclad architectural boundary**:

| Layer | Responsibility | Guarantee |
| :--- | :--- | :--- |
| **Deterministic Core (`core/*.py`)** | All accounting, DCF/Reverse DCF, PEGY, bank P/TBV vs. ROE, ETF look-through, on-chain tokenomics, VaR/CVaR, stress-tests, and cash-flow rebalancing math | **100% deterministic Python/Pandas/NumPy** — works even with zero API keys |
| **Custody & Data Ingestion** | Read-only IBKR Flex API/XML, Binance Spot (`HMAC-SHA256`), SEC EDGAR XBRL/Submissions, FRED, `yfinance`, DeFiLlama, CoinMetrics, CoinGecko, GitHub, Snapshot | Zero manual position entry; target weights normalized to `100.00%` |
| **Sandboxed AI Synthesis (`google-genai` + `google-antigravity`)** | Structured extraction of `10-K`/`20-F`/`10-Q`/`8-K` & whitepapers (Pydantic v2), Master PDF qualitative matrices, Screener Value-Trap Gate, and Read-Only Analyst | **Zero shell, zero file-write, zero SQLite write** (`policy.deny_all()` + 7 Python tools) |
| **Vector PDF & Alert Delivery** | Headless Chromium A4 landscape compiler (`6`-chapter Master Report, Screener Radar, Deep Dive dossiers) + Windows Task Scheduler Telegram/Discord briefings | Zero chart clutter — dense, table-driven institutional telemetry |

---

## 🖥️ Interactive 6-Tab Terminal Walkthrough (Live Screenshots)

### Tab 1 — Executive Portfolio Cockpit & 360° Master Report (.PDF)
Displays the live 4-KPI executive cockpit (`USD 100,000` NAV, `30% Crypto / 70% Hard-Assets`, `105.0%` Effective Gross Exposure via `QLD 2x`, live `VIX 21.62`, `US10Y 5.07%`, `Fed 3.88%`, `HY Spread 3.48%`, `3Y Backtest CAGR 24.1% | Sharpe 0.72 | MaxDD -28.1% | Calmar 0.86`), 8-currency live FX selector, AI Execution Profile (`Economic / Fast Batch` vs. `Full Deep Hydration`), and on-demand compilation for either the **Full Portfolio** or **Single-Asset Master 360°** report.

![Tab 1 — Master Consolidated Report Cockpit](assets/ui_tab1_master.png)

---

### Tab 2 — Read-Only Custody Sync & Persistent SQLite CRUD
Eliminates manual ticker/cost-basis tracking with **Interactive Brokers** (Flex Web Service or `.xml` upload, including margin debt detection) and **Binance Spot** (`Enable Reading` HMAC-SHA256 API), persisting target allocations in ACID **SQLite3** (`portfolio_store.db`) + JSON mirror while keeping zeroed-out watchlists and providing a bulk `st.data_editor` table with 1-click `100.00%` weight normalization.

![Tab 2 — Portfolio Manager & Bulk Target Editor](assets/ui_tab2_portfolio.png)

---

### Tab 3 — Global Opportunity Screener & Explicit 5-Filter Diagnostics
Completely detached from the active portfolio Master Report. Scans `Global Multi-Region Leaders`, live `S&P 500`, `Emerging Tech/AI/Defense`, `Global Financials`, and live `CoinGecko` + `DeFiLlama` feeds using sector-calibrated Quality (`0–50`) + Valuation (`0–50`) scoring, per-filter `F1–F5` **PASS/FAIL** diagnostics, and optional **AI Thesis Hunter** & **AI Moat/Value-Trap Gate**.

* **Live Run (`2026-12-04`):** `40` global equities scanned (`10` Approved `5/5`: e.g., `GS`, `INTU`, `APP`, `ADBE`) + `45` crypto/altcoins scanned (`1` Approved `5/5`, `10` Emerging `< $1.5B`), with **AI Qualitative Gate** completed across `10` top finalists via `gemini-3.1-flash-lite`.

![Tab 3 — Global Opportunity Screener & F1-F5 Diagnostic Inspector](assets/ui_tab3_screener.png)

---

### Tab 4 — Single-Asset Deep Dive & 1-Click Filing Auto-Fetcher
Provides instant forensic, valuation, and protocol audits on any Stock, ETF, or Crypto (with bi-directional sync from Tab 3). Includes HTML diagnostic cockpits, the 5-filter quantitative funnel breakdown (`NVDA` live sample: `Score 88/100`, `Enterprise PEGY 0.49x`, `ROIC 88.5% vs WACC 15.4%`, `SOTP $257.60`), a 1-click zero-download SEC/Whitepaper/GitHub/Snapshot/DeFiLlama auto-fetcher, and a standalone multi-page Deep Dive PDF.

![Tab 4 — Single-Asset Deep Dive (NVDA)](assets/ui_tab4_deep_dive.png)

---

### Tab 5 — Cash Inflow, Cross-Venue LTV Stress-Testing & Scheduled Morning Notifier
Combines three operational tools:
1. **Tax-Aware Cash-Flow Rebalancing Simulator:** Routes fresh capital strictly into discounted/underweight holdings across Hard Assets vs. Crypto without triggering capital gains taxes.
2. **Real Leverage Tracker & Collateralized LTV Stress-Tester:** Tracks debt facilities across any brokerage/DeFi venue alongside leveraged ETFs, simulating joint equity/BTC shocks (e.g., `-25%` Equities / `-40%` BTC from `20%` initial LTV $\rightarrow$ `28.4%` post-shock LTV, `Health Factor 2.75`, safely under the `50.0%` hard-cap).
3. **Background Morning Notifier (`ON/OFF`):** Windows Task Scheduler (`schtasks.exe`) daemon sending threshold alerts (`VIX`, drift, `NUPL`, DCF upside) and optional AI macro/portfolio news digests to **Telegram** or **Discord**.

![Tab 5 — Simulators & Morning Notifier](assets/ui_tab5_simulators.png)

---

### Tab 6 — Read-Only AI Portfolio Analyst (`google-antigravity` SDK)
Conversational institutional analyst locked inside a **strict read-only sandbox** (`BuiltinTools.none()` + `policy.deny_all()`), authorized exclusively to invoke **7 deterministic Python tools** (`get_portfolio_snapshot`, `audit_single_asset`, `get_macro_and_geopolitics`, `simulate_shannon_inflow`, `simulate_ltv_stress_test`, `run_opportunity_screener`, `get_backtest_and_risk_metrics`).

![Tab 6 — Read-Only AI Portfolio Analyst Live Execution](assets/ui_tab6_ai_analyst.png)

<details>
<summary><strong>📄 Click to inspect full verbatim AI Analyst output from live run (3 deterministic tool calls via Antigravity SDK)</strong></summary>

**Prompt:**
> *"Run a concise institutional portfolio audit: (1) summarize our 3Y historical backtest metrics (CAGR, Sharpe, Sortino, MaxDD, 95% daily VaR/CVaR), (2) highlight our top 3 allocation drifts and recommended cash-inflow priorities for a $10,000 deployment, and (3) summarize NVDA's forward NTM valuation and forensic health."*

**Execution Telemetry:**
* **Model Used:** `gemini-3.5-flash-lite` (automatic fallback from `gemini-3.8-flash` on transient HTTP 503)
* **Deterministic Tools Consulted:** `get_backtest_and_risk_metrics`, `get_portfolio_snapshot`, `audit_single_asset`

**Observed Output:**
* **Three-Year Historical Backtest (752 Trading Days):** CAGR `24.13%` (vs. SPY `18.28%`, BTC `3.26%`), Volatility `28.05%`, Sharpe `0.68`, Sortino `0.99`, Max Drawdown `-28.11%`, Calmar `0.86`, 95% Daily VaR `2.61%` (CVaR `3.93%`), 99% Daily VaR `4.59%` (CVaR `5.78%`), Rebalancing Cash-Flow Alpha `+$2,389.08` (`+0.97%`) vs. Passive DCA across 35 monthly deployments.
* **Top 3 Positive Allocation Drifts:** `TSM` (`+4.60 pp` — `9.60%` vs `5.0%` target), `AVGO` (`+2.94 pp` — `6.94%` vs `4.0%`), `ASML` (`+2.55 pp` — `7.55%` vs `5.0%`); largest negative drift: `BTC-USD` (`-4.60 pp`).
* **NVIDIA (`NVDA`) Audit:** Score `88/100` (Regime 2, `4/5` filters), `Enterprise PEGY (EV/EBIT NTM)` `0.49x` (Gold Band `0–1.2x`), `Sloan Ratio` `+33.6%` (elevated accruals warning), `CFO/EBITDA` `0.71x`, `ROIC` `88.5%` vs `WACC` `15.45%` (EVA `+$53.2B`), `Reverse DCF` `32.4%` implied vs `32.0%` fundamental, `SOTP Fair Price` `$257.60` (`+85.6%` vs `$138.81` spot).

</details>

---

## 📑 Generated Vector PDF Reports (100% Max Performance AI Run)

Running `AIReportOrchestrator` in **Full Deep Hydration** mode (`skip_filing_hydration=False`) completed **`9/9` AI qualitative pipelines**, hydrated **16 portfolio SEC/Crypto dossiers** (`8` equities + `5` cryptos via Gemini Structured Outputs with clean static fallback on rate-limited endpoints), passed the deterministic numeric/ticker grounding verifier, and compiled three A4 landscape vector PDFs via headless Chromium:

| Output Artifact | Pages | Scope & Highlights |
| :--- | :---: | :--- |
| **`Master_Institutional_Report_360.pdf`** | **41** | All 6 Portfolio Chapters: Executive AI Thesis, FRED/Sahm/10Y-2Y Macro, 10-K Geopolitics, Look-Through Overlap, 12-KPI Forensics, 8-Method Valuation, Crypto On-Chain/Real Earnings, SEC/Whitepaper Dossiers, 3Y Backtest, VaR/CVaR & LTV Stress-Tests |
| **`Opportunity_Screener_Radar.pdf`** | **15** | Standalone Global Equities (`40` scanned, `10` Approved `5/5`) + CoinGecko/DeFiLlama Crypto (`45` scanned, `1` Approved `5/5`), per-asset `F1–F5` badges & AI Moat/Value-Trap Gate |
| **`Deep_Dive_NVDA.pdf`** | **5** | Individual dossier for `NVDA`: 5-Filter Funnel (`88/100`), 5-Year Forensic Series, 12-KPI CAGRs, 8-Method Valuation, SEC `10-K`/`10-Q`/`8-K` & Earnings Calls Q&A |

### Master 360° Report — Page 1 (Executive AI Thesis + Lagging/Sahm/SOS Macro)
![Master PDF Page 1 — Executive AI Thesis & Macro](assets/pdf_master_p1_exec_macro.png)

### Master 360° Report — Page 3 (AI Geopolitical Impact Matrix & Tech Disruptions)
![Master PDF Page 3 — Geopolitical Matrix & Tech Disruptions](assets/pdf_master_p3_geopolitics_trends.png)

### Master 360° Report — Final Page (3Y Backtest, 95%/99% VaR/CVaR & Historical Crash Stress-Tests)
![Master PDF Last Page — 3Y Backtest & Crisis Stress-Tests](assets/pdf_master_last_backtest_ltv.png)

### Opportunity Screener Radar PDF — Page 1 (`GS`, `INTU`, `APP`, `ADBE` w/ AI Quality Gate)
![Screener PDF Page 1](assets/pdf_screener_p1.png)

### Single-Asset Deep Dive PDF — `NVDA` Page 1 (5-Filter Funnel & 5Y Forensics)
![Deep Dive NVDA PDF Page 1](assets/pdf_deep_dive_nvda_p1.png)

---

## 💻 Usage Samples (CLI & Python API)

### 1. Launch the 6-Tab Web Terminal
```powershell
streamlit run app.py
```

### 2. Run the Standalone 33-Criterion Ecosystem Integrity Audit
```powershell
python -c "from core.macro_engine import MacroEngine; from core.portfolio_engine import PortfolioEngine; from core.equity_engine import EquityEngine; from core.crypto_engine import CryptoEngine; from core.filings_engine import FilingsEngine; from core.geopolitics_micro_engine import GeopoliticsMicroEngine; from core.screener_engine import ScreenerEngine; from core.risk_timing_engine import RiskTimingEngine; from core.integrity_guard import run_complete_ecosystem_integrity_audit; m=MacroEngine().run_macro_aggregation(); p=PortfolioEngine().build_overview_and_lookthrough(100000.0); e=EquityEngine(m.yield_curve.get('us10y_pct',4.42)).analyze_portfolio_equities(); c=CryptoEngine().analyze_portfolio_cryptos(); f=FilingsEngine(); g=GeopoliticsMicroEngine(); s=ScreenerEngine(); rt=RiskTimingEngine().build_risk_and_consultative_timing(p,e,c); a=run_complete_ecosystem_integrity_audit(m,p,e,c,f.get_equity_dossiers(),f.get_crypto_dossiers(),g.get_geopolitical_matrix(),g.get_micro_events(),s.run_stock_screener(),s.run_crypto_screener(),rt); print(a.total_criteria_passed, '/', a.total_criteria_checked, f'({a.preservation_rate_pct}%)')"
```

### 3. Run the 20-Test Verification Suite (Zero-Key Safe)
```powershell
$env:GEMINI_API_KEY=""; python -m unittest discover -s tests -v
```

### 4. Programmatic Single-Asset Audit, Backtest & Read-Only AI Analyst
```python
from core.portfolio_engine import PortfolioEngine
from core.deep_dive_engine import DeepDiveEngine
from core.backtest_engine import run_portfolio_backtest
from core.ai_analyst import InstitutionalAIAnalyst

portfolio = PortfolioEngine().build_overview_and_lookthrough(capital_usd=100_000.0)
backtest = run_portfolio_backtest(portfolio.positions, capital_usd=100_000.0, risk_free_rate_pct=4.25)
nvda_audit = DeepDiveEngine(risk_free_rate_pct=4.42).analyze_single_ticker("NVDA", portfolio=portfolio)

print(f"3Y CAGR: {backtest['portfolio_cagr_pct']}% | Sharpe: {backtest['sharpe_ratio']}")
print(f"NVDA Score: {nvda_audit.screener_score_0_100}/100 | PEGY: {nvda_audit.sovereign_multiple_value}")

# Read-only Google Antigravity Analyst (locked to 7 deterministic Python tools)
turn = InstitutionalAIAnalyst().ask("Audit NVDA valuation vs. our 3Y portfolio risk metrics.")
print(turn.tools_invoked, turn.answer_text)
```

---

<div align="center">

[**⬅️ Back to Main Documentation (README.md)**](../README.md)

</div>
