# 🏛️ Institutional Multi-Asset Investment & Forensic Valuation Terminal (Framework V4)

[![Python Version](https://img.shields.io/badge/Python-3.11%20%E2%80%93%203.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit UI](https://img.shields.io/badge/Streamlit-1.36+-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Architecture](https://img.shields.io/badge/Architecture-Deterministic%20%2B%20Read--Only%20AI-10B981?style=for-the-badge)](#-internal-architecture)
[![Valuation Focus](https://img.shields.io/badge/Valuation-Forward%20(NTM)%20%2B%20Forensic-2563EB?style=for-the-badge)](#-practical-guide-how-to-read-and-interpret-each-metric)
[![Report Engine](https://img.shields.io/badge/Report%20Engine-Headless%20Chromium%20PDF-F59E0B?style=for-the-badge)](#-tab-1-master-consolidated-report-pdf)
[![Gemini & Antigravity](https://img.shields.io/badge/AI-Gemini%20%2B%20Antigravity%20SDK-8B5CF6?style=for-the-badge)](#-tab-6-ai-portfolio-analyst-read-only-google-antigravity-agent)
[![Live Showcase](https://img.shields.io/badge/Showcase-Live%20UI%20%26%20AI%20PDFs-EC4899?style=for-the-badge)](docs/SHOWCASE.md)

<div align="center">

**📖 Overview & Documentation (Active)** · [**🎨 Presentation, UI Screenshots & Live AI Samples (Showcase Tab)**](docs/SHOWCASE.md) · [**🏗️ Architecture**](#-internal-architecture) · [**🚀 Quick Start**](#-installation--execution-guide)

</div>

> **Institutional-grade analytical terminal powered by Value Investing Framework V4 (108 cataloged items, additive 6-domain Executive Traffic-Light, 100% free API stack): multi-asset wealth management, forensic accounting (`Altman Z''`, `Beneish M`, `Piotroski F`, `Novy-Marx GP/A`, `Sloan_Op`), Forward (NTM) MM63 DCF valuation, macro cycle auditing, silo-separated solvency leverage & Bolsa 1 governance, headless Chromium vector PDF reporting, and a strictly read-only AI Portfolio Analyst (8 deterministic tools).**

---

## 🎨 Project Presentation & Live AI Showcase

> **👉 Open the dedicated Presentation Tab ([`docs/SHOWCASE.md`](docs/SHOWCASE.md)) for screenshots of all 6 tabs, full generated PDF previews, verbatim Read-Only AI Analyst outputs, and copy-paste usage samples.**

| Executive Cockpit (`Tab 1` — Live UI) | AI-Synthesized Master 360° Report (`41`-Page A4 Vector PDF) |
| :---: | :---: |
| ![Tab 1 Executive Cockpit](docs/assets/ui_tab1_master.png) | ![Master 360 PDF Page 1](docs/assets/pdf_master_p1_exec_macro.png) |

* **100% Max Performance AI Verification (`2026-12-04`):** `AIReportOrchestrator` completed **`9/9` AI qualitative pipelines** in Full Deep Hydration mode, hydrated SEC EDGAR + Crypto dossiers across the active portfolio, passed the deterministic numeric/ticker grounding audit, ran the **AI Moat/Value-Trap Quality Gate** on the Top 10 Global Screener finalists (`gemini-3.1-flash-lite`), and executed live multi-tool portfolio audits via the read-only **Google Antigravity SDK** agent.

---

## 🧭 Table of Contents
1. [Project Presentation & Live AI Showcase](#-project-presentation--live-ai-showcase)
2. [Full Transparency, Data Sources & Deterministic/AI Separation](#-full-transparency-data-sources--deterministicai-separation)
3. [Internal Architecture](#-internal-architecture)
4. [Step-by-Step User Guide (6 Tabs)](#-step-by-step-user-guide)
5. [Practical Guide: How to Read and Interpret Each Metric](#-practical-guide-how-to-read-and-interpret-each-metric)
6. [Sample Portfolio (Integrated 20-Asset Portfolio)](#-sample-portfolio)
7. [Installation, Optional `.env` Setup & Execution Guide](#-installation--execution-guide)
8. [Technology Stack](#-technology-stack)
9. [Legal Disclaimer](#-legal-disclaimer)

---

## 🔍 Full Transparency, Data Sources & Deterministic/AI Separation

To guarantee professional auditability and analytical integrity, the terminal operates under **strict technical transparency** and an **ironclad separation between deterministic financial math and AI reasoning**:

* **100% Deterministic Quantitative Engines (`core/`):** All accounting ratios, Forward NTM DCF/Reverse DCF models, PEGY multiples, macro spreads, ETF Look-Through overlap math, Shannon Inflow allocations, and convex LTV stress-tests execute strictly in deterministic Python. **AI never computes, interpolates, or invents financial figures.**
* **Real-Time Live Market Quotes, Fundamentals & Telemetry (`core/market_data.py`, `core/live_quant_fetcher.py`, `core/backtest_engine.py`):**
  * Parallel sub-second quote streaming (`Binance Spot` -> `CoinCap` for cryptoassets; `Yahoo Finance v8` -> `yfinance` for equities and ETFs).
  * **Live Quantitative Overlays (`data_cache/live_quant_cache.json`, 6h/15m TTL — 100% Free-by-Default Stack):** `FRED API/CSV`, `SEC EDGAR XBRL`, `Damodaran Online` (Jan/2026 ratings/spreads & live Implied ERP), `Shiller CSV` (CAPE 20Y percentile & `ECY`), `FFIEC CDR`, `yfinance`, `DeFiLlama API`, `L2Beat API` (`Stage ≥ 1`), `growthepie`, `SoSoValue` / `Farside` Spot ETF flows, 3-venue perpetual derivatives (**`Binance 8h×1095` + `Bybit 4h/8h` + `Hyperliquid 1h×8760`**), `CoinMetrics Community`, `CoinGecko Demo`, `Etherscan`, `GitHub API`, and **`Aave V3 Core AIP 536` RPC/Subgraph** (`LT=85%`, `LTV=81%`).
  * **Permanent-Loss & Survival Backtest (`core/backtest_engine.py`):** Evaluates **Net TWR CAGR**, **Max Drawdown (survival audit only)**, **Realized Permanent Loss (%)**, **Mathematical Expectancy**, **Look-Through Owner Earnings**, deterministic **21d Block Bootstrap survival** (`seed=42`, 500 paths), joint solvency stress scenarios (`-55%` stocks / `-80%` BTC + high borrow APY), and Shannon Inflow vs. Passive DCA (`data_cache/backtest_prices_3y.parquet`, 12h TTL). Volatility-based risk metrics (`Sharpe`, `Sortino`, `Calmar`, `VaR/CVaR`, `252d Beta`, `Jensen's Alpha`) are purged under Framework V4.
* **Official Multi-Document Auto-Fetcher (`core/filing_fetcher.py`):** Zero-download public retrieval capturing the **complete documentary suite** modeled in `EquityDocumentaryDossier` and `CryptoDocumentaryDossier`:
  * **Equities:** **SEC EDGAR** Annual (`10-K` / `20-F` w/ Item 1A, Item 7 MD&A, SOX 404(b), Footnotes) + Latest Quarterly (`10-Q` / `6-K`) + Recent Material Current Reports (`8-K`, up to 3) + `Form 4` / `DEF 14A` submission telemetry + External Wall Street Analyst Consensus & 7d/30d EPS Revisions (`yfinance`).
  * **Cryptoassets:** **CoinGecko** protocol metadata + Official Whitepaper / Docs (PDF or HTML) + **GitHub API** live 28-day commits, unique monthly active committers & `README.md` + **Snapshot GraphQL** DAO governance proposals + **DeFiLlama** protocol audits, staking TVL & Hacks Database cross-check (+ *Google Search grounding* supplement).
* **U.S. Yield Curve & Sovereign Macro Series (`core/macro_engine.py`):** Framework V4 macro suite: **Net Liquidity `(WALCL − WDTGAL)/1000 − RRPONTSYD` ($B)** + `WRESBAL` + `SOFR − IORB`, **Primary Deficit `−(FYFSGDA188S + FYOIGDA188S)`** + `FYGFGDQ188S`, separated **`DXY` vs `DTWEXEMEGS`/`DTWEXBGS`**, **Damodaran 2-Stage DCF Implied ERP** (`≥ 4.0%` Green / `3.2%–4.0%` Amber / `< 3.2%` Red), **Shiller CAPE 20Y percentile + `ECY = 1/CAPE − DFII10`**, `PDFP`, weekly `SOS` (`IURSA`), `T10Y3M` + `ACMTP10`, `ISM New Orders − Inventories`, `MOVE`, `NFCI`, `DRTSCILM (SLOOS)`, and `T5YIFR`. *(Copper/Gold removed; VIX/MOVE strictly liquidity-panic thermometers.)*
* **Optional Dual-Front AI Layer (Zero-Key Graceful Degradation):**
  * **Front A (`core/gemini_client.py` + `core/ai_report_orchestrator.py` via `google-genai` Interactions API, `store=False`):** Supports both `Full Deep Hydration` and `Economic / Fast Batch` profiles for SEC/Crypto filing extraction (`10-K`, `10-Q`, `20-F`, whitepapers), qualitative Master PDF matrices/thesis synthesis, Behavioral Pre-Buy Gate context (`B6-01..B6-03`), and optional AI morning briefing interpretation.
  * **Front B (`core/ai_analyst.py` via `google-antigravity` SDK):** Powers a conversational analyst locked in **strict read-only mode** (`BuiltinTools.none()` + `policy.deny_all()`), equipped solely with **8 Python tools** wired to the deterministic `core/` engines (including **`get_framework_v4_audit`** returning the 6-domain Traffic-Light + all 108 V4 items) plus live `st.status` tool-execution telemetry.
  * **Graceful Fallback:** If `GEMINI_API_KEY` is omitted from `.env` (or on free-tier rate limits / HTTP 503/429 / timeouts), Tabs 1–5, vector PDF compilation, and the morning notifier continue operating 100% deterministically.
* **Local Persistence & Secret Hygiene:** Target portfolio allocations and watchlist assets (`portfolio_assets` in `portfolio_store.db` mirrored to `portfolio_config.json`) live locally on disk; `.env`, `notifier_config.json`, `data_cache/ai_sessions/`, `data_cache/custom_filings_cache.json`, `data_cache/ai_master_insights_cache.json`, `data_cache/live_quant_cache.json`, `data_cache/*.parquet`, and `data_cache/sec_tickers.json` are excluded in [`.gitignore`](.gitignore). Engineering invariants and validation checklists are documented in [`GEMINI.md`](GEMINI.md).

---

## 🏗️ Internal Architecture

The system is built upon a **modular service-oriented architecture** inside `core/`, separating data ingestion, deterministic valuation math, sandboxed AI reasoning, and presentation layers:

```mermaid
flowchart TB
    subgraph S1 ["1. Real-Time Ingestion & Local Persistence"]
        QUOTES["market_data.py & macro_engine.py<br/>• Binance / CoinCap / Yahoo Finance v8<br/>• FRED (FEDFUNDS/IPMAN/CPI) & US Treasury Curve"]
        LIVEQ["live_quant_fetcher.py & backtest_engine.py<br/>• SEC XBRL, YF Statements & Multi-Currency FX<br/>• Binance Futures, DeFiLlama, CoinMetrics, 3y Backtest"]
        FETCH["filing_fetcher.py<br/>• SEC 10-K / 10-Q / 8-K / Form 4 + Analysts<br/>• Whitepaper, GitHub, Snapshot & DeFiLlama"]
        SYNC["custody_sync_engine.py<br/>• IBKR Flex Web Service / XML<br/>• Binance Spot Read-Only API"]
        SQL[("SQLite3 + Caches<br/>• portfolio_store.db (portfolio_assets)<br/>• live_quant_cache.json & backtest_prices_3y.parquet")]
    end

    subgraph S2 ["2. Deterministic Core Engines (core/)"]
        PORT["portfolio_engine.py<br/>• ACID Target Allocation CRUD & Weight Normalization<br/>• Live ETF Look-Through Decomposition"]
        EQUITY["equity_engine.py, valuation_v2.py & filings_engine.py<br/>• Beta-Free Autonomous Ke/WACC, CRP, FRED OAS kD & APV<br/>• Anti-SBC, R&D/Lease Cap, 4 Gordon Guardrails & 8-Method Valuation"]
        CRYPTO["crypto_engine.py<br/>• NVT GC, MVRV Z-Score, aSOPR 1.0 & 200W SMA<br/>• Protocol Real Earnings & Token Unlocks"]
        RISK["risk_timing_engine.py & screener_engine.py<br/>• Backtest Sharpe/Sortino/Calmar & Live VIX/ADTV<br/>• Shannon's Demon, Convex LTV & 5-Filter Screener"]
    end

    subgraph S3 ["3. Grounded AI & Governance Layer"]
        GENAI["gemini_client.py & ai_report_orchestrator.py<br/>• Pydantic Structured Filing Extraction<br/>• Full Deep / Economic Batch PDF Synthesis"]
        AGENT["ai_analyst.py (google-antigravity)<br/>• Read-Only Agent (policy.deny_all)<br/>• 8 Custom Deterministic Core Tools"]
        GUARD["integrity_guard.py & tests/<br/>• 21-Criterion V4 Integrity Audit<br/>• 82-Test unittest Suite & CI Template"]
    end

    subgraph S4 ["4. Presentation & Delivery"]
        WEB["app.py + ui/ (6-Tab Streamlit Terminal)<br/>• Dark CSS System, HTML Cockpit & Modular Tabs<br/>• PDF Emission, Target CRUD, Screener, Simulators & AI Chat"]
        EXPORTS["pdf_exporter.py<br/>• Headless Chromium A4 Table-Driven PDFs<br/>• Zero Graphs — 100% Decision Telemetry in PDF"]
        NOTIF["background_notifier.py<br/>• Windows Task Scheduler ON/OFF<br/>• Telegram Bot & Discord Webhook"]
    end

    S1 --> S2
    S2 --> S3
    S2 --> S4
    S3 --> S4
```

### Core Module Breakdown:
* **`core/market_data.py`, `core/live_quant_fetcher.py` & `core/macro_engine.py`:** Parallel live price ingestion, real-time quantitative overlays (`^VIX`, `USDBRL=X`, FRED Corporate OAS credit spreads across `AAA`–`CCC` + High-Yield `BAMLH0A0HYM2`, rolling 2y country equity/bond ETF volatility ratios, SEC EDGAR XBRL + `yfinance` financial statements w/ strict LTM & FX conversion, live ETF `top_holdings`, Binance Futures funding/OI, DeFiLlama TVL/Fees/Stablecoins, CoinGecko dominance, CoinMetrics `btc`/`eth` MVRV/Supply + 5y Z-Score altcoin proxies, live ADTV), and macroeconomic cycle tracking (Sahm Rule + Payrolls/ICSA, 10Y–2Y curve steepening, Services vs. Mfg PMI + FRED `IPMAN`, and M2 vs. DXY).
* **`core/portfolio_engine.py`, `core/custody_sync_engine.py`, `core/backtest_engine.py` & `core/valuation_backtest.py`:** Manages the ACID relational database (`portfolio_store.db`: `portfolio_assets`) and JSON mirror (`portfolio_config.json`), auto-syncs open positions and cost basis from Interactive Brokers (Flex Web Service / Activity XML) and Binance Spot (`Enable Reading` API) while preserving zeroed-out watchlist/rebuy holdings, computes mark-to-market drift and generic live *Look-Through* overlap across all SQLite ETFs (`SPY`, `QQQ`, `SMH`, `ITA`, `QLD 2x`, plus any custom ETF via `yfinance` `top_holdings`), executes a 3-year historical daily backtest aligned to `SPY` trading days (`data_cache/backtest_prices_3y.parquet`) with **Risk-Only 252d rolling Beta**, **Jensen's Alpha (`α` via SML)**, **10–25 Low-Correlation Diversification Monitor**, VaR/CVaR (95%/99%), Top-12 correlation matrix, historical crash stress-tests, and Shannon Inflow vs. Passive DCA simulation, and provides a composable 10-year point-in-time SEC XBRL + FRED + on-chain parity backtest simulator (`core/valuation_backtest.py`).
* **`core/valuation_v2.py` & `core/equity_engine.py`:** Implements the 100% autonomous **Value Investing Framework V2** with zero external spreadsheets: Beta-free Hybrid Hurdle `Ke = max(9.5%–10%, rf_t + 5%)` (plus `rf_t + 5%` pure-spread mode at `rf < 2.5%` and inflation parity currency conversion), selective dynamic Country Risk Premium (`+ λ_EM * CRP_t`), scale-calibrated Synthetic Rating & FRED OAS `kD`, Book-to-MV Debt conversion, Market-Value `WACC` & `APV`, Economic Accounting V2 (Strict LTM, Anti-SBC FCF/EBITDA/Diluted EPS, M&A-as-CapEx, R&D 5y & Operating Lease capitalization preserving Goodwill, NCWC w/ perpetuity cap, `g*`, `ROIC > WACC`), 4 Gordon Terminal Value guardrails (`g_stable <= rf`, `Reinvestment = g/ROIC`, NOLs/tax convergence, `ROIC × g` matrix), complete `EV -> Equity` bridge (w/ Black-Scholes ESOPs & `P_distress`), High-Growth TAM sanity check, Bank Excess Return & Regulatory FCFE, **Sector Medians** (replacing averages), `P/EBITDA`/`P/Sales` blocking, `P/B < 1.0x` iff `ROE > Ke`, EVA gaming alerts, SOTP V2 (Overhead PV + Passive/Activist + optional 12% conglomerate discount), and Buyback/SEO/7 M&A Sins/Real Options/3P & Narrative Break governance flags.
* **`core/crypto_engine.py`:** On-chain cycle intelligence (`MVRV Z-Score`, `NUPL`, `aSOPR 1.0`, `Pi Cycle Top`, `200W SMA`), mining metrics (`Hash Ribbon`, `MMC`), derivatives (`Binance Futures` funding & OI), and protocol sustainability (`DeFiLlama` TVL & annualized fees feeding `Protocol Real Earnings` and `P/F`, `Real Yield`, 30/60/90d unlocks, theoretical post-unlock price, with dynamic non-KB asset synthesis).
* **`core/filing_fetcher.py` & `core/filings_engine.py`:** Merges static verified dossiers (`EQUITY_FILINGS_DB`, `CRYPTO_FILINGS_DB`) with zero-download multi-document suites (`10-K/20-F` + `10-Q/6-K` + `8-K` + `Form 4`/`DEF 14A` + `yfinance` Analyst Consensus for equities; Whitepaper + GitHub live 28d commits/devs + Snapshot DAO + DeFiLlama Audits/Hacks for crypto), Google Search grounding supplement, Gemini Pydantic Structured Outputs cached in `data_cache/custom_filings_cache.json`, and deterministic public-telemetry fallback dossiers for any non-KB portfolio holding even without AI hydration.
* **`core/risk_timing_engine.py`, `core/deep_dive_engine.py` & `core/screener_engine.py`:** Consultative-only timing with configurable Tax Jurisdiction Tax-Drag Hurdle Rate (`0.0%` at loss), real 3y backtest `Sharpe`/`Sortino`/`Calmar`/`MaxDD` + Daily 95%/99% VaR & CVaR + Crisis Stress-Tests, live `^VIX` & `ADTV` liquidity, *Shannon's Demon* inflow simulator, Convex LTV / Aave V3 Health Factor stress-testing, live-fed 5-filter quantitative screening, and on-demand single-asset Deep Dive backed by SEC XBRL + `yfinance`.
* **`core/gemini_client.py`, `core/ai_report_orchestrator.py` & `core/ai_analyst.py`:** Direct `google-genai` Interactions API wrapper (`store=False`, cooldown + multi-model fallback), parallel (`max_workers=3`) Master Report AI orchestrator (`Full Deep Hydration` or `Economic / Fast Batch`) with deterministic Python numeric/ticker verification (`verify_and_sanitize_ai_bundle`), and read-only `google-antigravity` agent locked to 7 deterministic custom tools with zero shell or file-write permissions.
* **`core/pdf_exporter.py`, `core/background_notifier.py` & `core/integrity_guard.py`:** Headless Chromium/Edge (`--headless=new --print-to-pdf`) A4 landscape table-driven PDF compiler (zero embedded graphs; full 3Y Backtest, VaR/CVaR, Shannon vs Passive DCA & Stress-Test tables embedded directly in Section 6, plus standalone `Opportunity_Screener_Radar.pdf` and Individual Deep Dive PDFs), configurable threshold alerts (`VIX`, drift, `NUPL`, DCF upside) on Windows Task Scheduler, and the 33-criterion ecosystem data preservation auditor (`100%` pass invariant).

---

## 🖥️ Step-by-Step User Guide

Upon launching `streamlit run app.py`, the interface presents **6 dedicated modules**:

| Tab | Module Name | Primary Capability |
| :--- | :--- | :--- |
| **Tab 1** | **Master Consolidated Report (.PDF)** | **Additive 6-Domain Executive Traffic-Light**, Full/Single-Asset Master 360° + **Appendix A (108/108 V4 items)** |
| **Tab 2** | **Portfolio Manager (SQLite CRUD)** | Read-only **IBKR + Binance Auto-Sync**, pre-fill CRUD, & 100% weight normalization |
| **Tab 3** | **Global Opportunity Screener** | Global Stocks + CoinGecko/DeFiLlama Alts w/ V4 forensic gates (`Z''`, `Beneish`, `F ≥ 6/9`, `GP/A`), AI Gate, & Screener PDF |
| **Tab 4** | **Single-Asset Deep Dive** | **Additive Traffic-Light**, Forensic/Valuation/On-Chain/ETF cards, **Behavioral Gate (`B6-01..03`)**, PDF w/ Appendix A, & AI Extractor |
| **Tab 5** | **Simulators (Inflow & LTV) & Notifier** | Shannon Inflow (**Bolsa 1 precedence + Anti-Falling Knife**), siloed IBKR / Aave V3 (`LT=85%`) stress-tester, & Telegram/Discord alerts |
| **Tab 6** | **AI Portfolio Analyst** | Read-only Antigravity agent w/ **8 deterministic `core/` tools** (incl. `get_framework_v4_audit`), **Deep Audit**, & **`st.status` tracker** |

---

### 📄 Tab 1: Master Consolidated Report (.PDF)

The executive command center for generating and downloading the complete graph-free A4 landscape vector PDF report containing 100% of analytical & decision-making telemetry.

1. **Sidebar Telemetry & Controls (`.streamlit/config.toml` Dark Institutional Theme):** Configure total capital, global **Tax Jurisdiction Preset + Editable Capital Gains Tax Rate (%)** for Tax-Drag Hurdle calculations, **Global Multi-Currency UI Display (`USD`, `EUR`, `GBP`, `BRL`, `CHF`, `CAD`, `AUD`, `JPY` via Live FX)**, and a single unified **`🔄 Refresh All Data & Live Quotes`** button (with optional AI/Filings cache reset checkbox).
2. **Executive Live Cockpit (4 KPIs + Drift Snapshot):** Displays **Portfolio NAV & Allocation** (`Crypto` vs. `Hard-Assets`), **Real Global LTV & Effective Gross Exposure**, **Macro & Volatility Regime** (`VIX`, `US10Y`, `Fed`, `HY Spread`, live `P&L`), and **3Y Backtest Risk-Adjusted Metrics** (`CAGR`, `Sharpe`, `MaxDD`, `Calmar`), plus an expandable **Executive Live Snapshot** sorting top positions by allocation drift and consultative action status.
3. **AI-Powered Master Report & Execution Profile:** Toggle `AI-Powered Master Report` and choose between **`Economic / Fast Batch`** (`skip_filing_hydration=True`, faster & lower quota usage) or **`Full Deep Hydration`** (`skip_filing_hydration=False`, full SEC/Crypto doc extraction + qualitative synthesis). Section 1 embeds the optional *Executive AI Thesis & Cross-Asset Risk Synthesis* when active, and degrades cleanly without an API key.
4. **On-Demand Compile and Download the 360° Portfolio Master Report:**
   * Click **`⚡ Generate & Compile 360° MASTER REPORT (.PDF — ALL 6 PORTFOLIO CHAPTERS)`** to hydrate AI/filings (if enabled) and compile all 6 portfolio chapters via headless Chromium/Edge on demand (Opportunity Screener lives cleanly in Tab 3 + its standalone PDF), then click **`📥 DOWNLOAD 360° MASTER REPORT (.PDF)`**:
     * *Section 1:* Global Macroeconomics, Leading/Lagging Indicators & Geopolitical Impact Matrix (+ optional Executive AI Thesis).
     * *Section 2:* Portfolio Look-Through Overlap, Forensic Health & 8-Method Forward Valuation Engine.
     * *Section 3:* Crypto On-Chain Intelligence, Tokenomics, Real Earnings & DeFi State of the Union.
     * *Section 4:* Deep Corporate Forensic Dossiers (SEC 10-K, SOX 404b, MD&A, Porter's 5 Forces & M&A).
     * *Section 5:* Crypto Protocol Technical Dossiers (Whitepapers, GitHub Activity & 30/60/90d Unlocks).
     * *Section 6:* Risk Monitoring, **3Y Historical Backtest / Daily VaR & CVaR / Shannon vs. Passive DCA / Crisis Stress-Tests**, Anti-Cyclical Convex LTV Leverage & Shannon Inflow Rebalancing.

---

### ⚙️ Tab 2: Portfolio Manager (Read-Only Custody Sync + SQLite Target Allocations)

Enables interactive target allocation management with immediate ACID persistence in `portfolio_store.db` (`portfolio_assets`) and `portfolio_config.json` mirroring, **without manual data entry**:

1. **Auto-Sync from IBKR & Binance (Read-Only Custody Import & Reconciliation):** Expand **`🔗 Auto-Sync from IBKR & Binance`** to connect your **Interactive Brokers** account (Flex Web Service `Token` + `Query ID`, or direct Activity Flex `.xml` upload) and/or **Binance Spot** read-only API key (`Enable Reading` only). When credentials are saved in `.env`, the terminal automatically syncs on startup and on **`🔄 Refresh All Data & Live Quotes`** (zero Gemini API usage) using `Merge & Preserve Target Weights`, keeping zeroed-out positions in SQLite for future re-accumulation, and displays a live **Custody vs. SQLite Reconciliation** panel (actual vs. target drift, free cash/stablecoins for Shannon Inflow, and LTV-eligible collateral).
2. **Add or Edit an Asset (Pre-Fill Selector + Manual Override):** Pick any existing SQLite holding in **`Pre-fill Editor from Existing SQLite Asset`** (or choose `➕ New Custom Asset`) to automatically populate `Ticker`, `Name`, `Asset Class`, `Sector Vertical`, `Target Weight (%)`, `Average Purchase Price (USD)`, `LTV Collateral`, and `Structural Portfolio Role`, then click **`💾 Save / Update Asset in SQLite`**.
3. **Delete an Asset:** Select any holding and click **`🗑️ Remove Selected Asset`**.
4. **100.00% Target Weight Normalization:** Monitor the current SQLite weight sum callout and click **`⚖️ Normalize Weights Automatically to 100.00%`** to proportionally rescale portfolio weights:

   $$w_{\text{new}, i} = \frac{w_{\text{old}, i}}{\sum_{j=1}^{N} w_{\text{old}, j}} \times 100\%$$

5. **Bulk Target & Cost-Basis Editor (`st.data_editor`):** Adjust target weights (`%`), average purchase prices (`USD`), and LTV collateral flags across your entire portfolio in one table alongside live Custody Actual (`%`) and `Hard Assets %` / `Crypto %` subtotals, then save or auto-normalize to 100.00% in one click.

---

### 🔭 Tab 3: Global Opportunity Screener (New Idea Discovery + Standalone PDF)

Cleanly separated from both the Portfolio Master Report and Tab 4's Single-Asset Deep Dive:

1. **Broad Multi-Region Equity & Emerging Altcoin Discovery:** Scan `Global Multi-Region Leaders (~100 tickers)`, live `S&P 500 Constituents`, `Emerging Tech/AI/Defense`, or `Global Financials`, alongside live **CoinGecko Top 160+ & DeFiLlama TVL/Revenue feeds** (specifically including emerging `$15M–$2B` mid/small-cap AI, DePIN, RWA, and DeFi projects) while excluding holdings already in your portfolio.
2. **Sector-Calibrated Quantitative Funnel (`Quality 0-50` + `Valuation 0-50`):** Applies the exact framework rules per vertical (`FINANCIAL_BANK` P/TBV/ROE/Financial PEGY without Sloan/EV-EBITDA; `TECH_HIGH_GROWTH` EV/EBIT; `TECH_CASH_COW`/`TOLLBOOTH` EV/FCF; Crypto L1 vs. DeFi Real Earnings & Supply/Unlocks).
3. **Targeted AI Layers:** Optionally run **AI Thesis Hunter** (`google_search` idea discovery routed back through deterministic Python validation) and **AI Moat & Value-Trap Gate** on the Top 6 finalists, then send any candidate directly to **Tab 4 Deep Dive** or download the standalone **`Opportunity_Screener_Radar.pdf`**.

---

### 🔎 Tab 4: Single-Asset Deep Dive (Stock & Crypto Audit)

Generates a standalone multi-page institutional PDF dossier on any portfolio holding or external watchlist candidate (`COST`, `TSM`, `ASML`, `NU`, `MKR-USD`, `PENDLE-USD`, etc.).

1. **Select or Search Any Asset:** Enter any equity, ETF, or crypto symbol (synced bi-directionally with **`Or quickly pick a Portfolio / Watchlist Asset`** and Tab 6 Deep Audit, backed by cached `load_single_asset_deep_dive`), inspect the summary KPI cards (`Asset Class`, `Forward Sovereign Multiple`, `5-Filter Funnel Score`, `Portfolio Status`), **HTML Valuation & Forensic/On-Chain Diagnostic Cards**, and the live **5-Filter Quantitative Funnel Breakdown** table right on screen, then download the complete **2–5 Page Individual PDF Dossier**.
2. **Dynamic Filing Dossier Extractor (Auto-Fetch All SEC / Crypto Docs or Upload PDF):**
   * **1-Click Zero-Download Auto-Fetch:** Select `Document Suite Type` (*Equity Full Suite* or *Crypto Full Suite*) and `Target Ticker / Symbol`, then click **`🌐 Auto-Fetch ALL Official Docs & Extract Complete Dossier (No Download Needed)`**.
   * **Equities:** Fetches SEC EDGAR `10-K`/`20-F` + latest `10-Q`/`6-K` + up to 3 recent `8-K`s + `Form 4`/`DEF 14A` telemetry + external Wall Street analyst consensus & EPS revisions (`yfinance`) + optional Google Search grounding supplement.
   * **Cryptoassets:** Fetches CoinGecko metadata + Whitepaper/Docs (PDF or HTML) + live GitHub 28-day commits & unique active devs + Snapshot GraphQL DAO governance proposals + DeFiLlama security audits, staking TVL & Hacks Database cross-check + Google Search grounding supplement.
   * Structures all extracted evidence into `EquityDocumentaryDossier` / `CryptoDocumentaryDossier` via Gemini Structured Outputs and persists it to `data_cache/custom_filings_cache.json`.
   * **Optional Manual Mode:** Upload a local `.pdf` / `.txt` file or paste filing/transcript excerpts and click **`✨ Extract from Uploaded / Pasted Document`**.
6. **Download Individual Deep Dive PDF (On-Demand Cached, Full Master-Report Parity):** Click **`⚡ Generate & Compile Individual Deep Dive Dossier (.PDF)`** (cached per ticker in session so tab switches remain instant) and then **`📥 DOWNLOAD INDIVIDUAL DEEP DIVE DOSSIER (.PDF)`** to compile a multi-page A4 institutional dossier containing **100% of the Master Report intelligence scoped to that asset** (5-filter funnel, 5y forensic series, 12-KPI CAGRs, solvency reserves, all 8 valuation methods + SOTP, full SEC 10-K/10-Q/footnotes & Analyst consensus, M&A/goodwill & Earnings Call Q&A, Porter's 5 Forces & Moat, Crypto Whitepaper/GitHub/DeepDAO/Audits/Unlocks, and geopolitical/micro events).

---

### 🎛️ Tab 5: Simulators (Inflow & LTV) & Notifier (ON/OFF)

1. **Category-Split Cash Inflow & Shannon's Demon Simulator:** Enter fresh capital (`USD`), toggle between *Underweight Drift (Shannon Pure)* or a custom **Hard Assets % vs. Crypto %** category split slider, and view exact USD allocations split across **Hard Assets / Broker (IBKR)** vs. **Crypto / Exchange (Binance)**.
2. **Real Leverage Tracker (Any Broker / DeFi Venue) & Convex LTV Stress-Tester:** Manually track active debt facilities across any broker or DeFi venue (with optional 1-click import of negative IBKR cash margin), auto-combine with leveraged ETFs (`QLD 2x`, etc.) for **Real Global LTV %**, **Blended Borrow Cost**, and **Effective Gross Exposure**, and simulate joint equity/BTC shocks against your weighted liquidation threshold and the **50.0% LTV Hard-Cap**.
3. **Background Morning Notifier (`ON / OFF`) + Optional AI Briefing:**
   * Master switch (`OFF` by default) integrated with Windows Task Scheduler (`Antigravity_Quant_Morning_Notifier` via `schtasks.exe`) with validated 24h **`HH:MM`** scheduling for **Telegram Bot** and **Discord Webhook** alerts.
   * Toggle **`✨ Enable AI News Search (Macro + Portfolio) & Executive Briefing`** to run 1 daily Gemini **`google_search`** sweep covering Global Macro, broad markets, and your portfolio holdings (12h cache + 7d deduplication in `data_cache/notifier_news_cache.json` + executive synthesis), customize conditional triggers (**`VIX >=`**, **`Drift >= pp`**, **`BTC NUPL <=`**, **`DCF Upside >= %`**), monitor live radar telemetry (schedule, last news scan timestamp, deduplicated headline count, and armed thresholds), click **`👁️ Preview Briefing`** to inspect signals & news, or click **`📤 Send Test Alert Now`** to verify delivery directly before enabling the background schedule.

---

### 🤖 Tab 6: AI Portfolio Analyst (Read-Only Google Antigravity Agent)

Conversational quantitative and forensic analyst built with `google-antigravity >= 0.1.23`, constrained by architecture and policy to act strictly as an institutional analyst over verified engine outputs:

* **Strict Security Lockdown:**
  * Built-in shell, file system, web browser, and subagent tools are **completely disabled** (`CapabilitiesConfig(enable_subagents=False, enabled_tools=types.BuiltinTools.none())`).
* **Policy enforcement** layers `policy.deny_all()` beneath explicit allow rules exclusively for the **8 read-only Python tools** below (`max_model_calls=8`, `max_tool_calls=12`).
  * Zero write access to `portfolio_store.db`, `portfolio_config.json`, or repository files.
* **7 Active Deterministic Tools:**
  1. `get_portfolio_snapshot` — Reads SQLite holdings, live P&L, and ETF Look-Through exposures.
  2. `audit_single_asset` — Runs the full deterministic Deep Dive + SEC/Crypto documentary dossier lookup for any ticker.
  3. `get_macro_and_geopolitics` — Retrieves FRED macro regime, High-Yield Credit Spread, Sahm Rule, 10Y–2Y spread, and geopolitical exposure matrix.
  4. `simulate_shannon_inflow` — Computes exact zero-tax-drag allocation across a given USD cash inflow.
  5. `simulate_ltv_stress_test` — Stress-tests portfolio debt LTV and Aave V3 Health Factor under equity/BTC shocks.
  6. `run_opportunity_screener` — Executes the live 5-filter Stock & Crypto screener (with optional custom extra tickers).
  7. `get_backtest_and_risk_metrics` — Evaluates V4 permanent-loss & survival metrics (`Net TWR CAGR`, `MaxDD` survival audit, `Realized Permanent Loss`, `Mathematical Expectancy`, 21d Block Bootstrap `seed=42`, joint solvency stress scenarios, and Shannon vs. Passive DCA).
  8. `get_framework_v4_audit` — Returns the **additive 6-domain Executive Traffic-Light** PLUS all **108/108 Value Investing Framework V4 catalog items** (`P1`/`P2`/`P3`, `Grade A–C`, raw values, status, and sources).
* **UI Controls:** Select `Auto (Smart Fallback)` or a specific Gemini model, use one of the **5 Quick Institutional Prompts** (including dynamic **`🔬 Deep-Audit <Active Tab 3 Ticker>`**), inspect real-time **`st.status` tool-execution telemetry**, or chat freely with persistent conversation state stored under `data_cache/ai_sessions/`.

---

## 📊 Practical Guide: How to Read and Interpret Each Metric

1. **Additive 6-Domain Executive Traffic-Light (`core/framework_v4_catalog.py`):** Displayed at the top of Tab 1, Tab 4, and Section 1 of both Master & Deep Dive PDFs (`Macro Regime`, `Forensic & Solvency`, `Valuation & Execution`, `US ETF Structure`, `Crypto Cycle & Security`, `Portfolio Leverage / Bolsa 1` — `🟢 / 🟡 / 🔴 / ⛔` + P1 alert count). **Critically, the Traffic-Light is strictly additive:** Appendix A of both PDFs and `get_framework_v4_audit()` ALWAYS expose all **108/108 V4 items** (`P1`:54, `P2`:43, `P3`:11; `Grade A`:39, `B`:66, `C`:3).
2. **US ETFs & Cash T-Bills Reference (`V4_US_ETF_REFERENCE`):** `SPLG (0.02%)`, `VOO/IVV (0.03%)`, `QQQM (0.15%)`, `QQQ (0.18%, Open-End Dec/2025)`; Cash T-Bills **`VBIL (0.06%)`**, **`CLIP (0.07%)`**, **`SGOV (0.09%)`**. Evaluates **Weighted Harmonic P/E incl. losses**, `HHI / Effective N`, `30d Median Bid-Ask Spread (SEC 6c-11)`, and exact **Avellaneda-Zhang (2010)** leveraged ETF drag + log break-even hurdle.
3. **Forensic & Valuation V4 (`core/valuation_v2.py`, `core/equity_engine.py`):** Includes **`Altman Z''-Score`** (hard veto `< 1.10`), **`Beneish M-Score`** (hard veto `> -1.78`), **`Piotroski F-Score`** (screener floor `≥ 6/9`), **`Novy-Marx GP/A`**, **`Sloan_Op` & `RSST_Op`**, **`RPO / Contract Assets`**, **`Cash Tax 3Y`**, **Damodaran Jan/2026** 15-tier ratings & spreads, unlevered `kU`-anchored **MM63 / Harris-Pringle WACC**, R&D tax shield (`FCFF_aj == FCFF_orig`), ASC 842 leases + `EBITDAR`, **5 Terminal Value guardrails** + dual `WACC×g` & `ROIC×g` matrices, EV→Equity (**Basic MRQ + Unvested RSUs**, 80% NOL cap), **`Consistent PEGY`** (`Firm EBIT-PEG` / `Equity FCF-PEGY` preserving negative dilution / `Financial PEGY`), and 8 sector classes (incl. Bank `ROTCE`/`TBV_aj`/`CET1` AOCI/HTM adj & Cyclicals vs **own 10Y median**).
4. **Crypto V4 (`core/crypto_engine.py`):** Purged `Pi Cycle Top`, `NUPL`, `Hash Ribbon`, `MMC`, `HODL Waves`, `NVT GC`, and `Fear & Greed`. Uses **`MVRV Rolling 4Y Z-Score`** (1,460d), `200W SMA ≤ 1.10x`, `STH Cost Basis`, `STH-SOPR`/`aSOPR`, Spot ETF flows, `Adjusted TVL`, `FDV/Fees`, `FDV/Holder Revenue`, `FDV/REV`, `Unlock (Team+VC)/±2% Spot Depth`, 3-venue **`Binance+Bybit+Hyperliquid`** OI-Weighted Funding APR, **`DeFiSafety ≥ 75%`**, **`L2Beat Stage ≥ 1`**, `Aave V3 Core AIP 536` (`LT=85%`, `LTV=81%`), and **`SKY-USD`** (`MKR-USD` alias).
5. **Portfolio, Silo Leverage & Execution V4 (`P5.1–P5.3`):** Zero volatility-based risk metrics (`Sharpe`/`Sortino`/`Calmar`/`VaR`/`CVaR`/`252d Beta`/`Jensen's Alpha`) and zero personal taxes (`Tax-Drag Hurdle Rate` removed). Enforces **4-tier sizing**, separated **IBKR (`0%–15%`, tactical `20%`)** & **BTC Aave V3 (`0%–10%`, `HF ≥ 4.25`)** silos, rigid **Bolsa 1 (`VBIL/SGOV ≥ 10%–15% PL`)** vs **Bolsa 2**, Shannon Inflow Bolsa 1 precedence + **Anti-Falling Knife** (max 2 consecutive drops), and the **9-bucket execution matrix (`P5.3T-01`)**.

### 1. Corporate Forensic Accounting Metrics (Equities)

> **Framework V4 Note:** **`Altman Z''-Score`** (`< 1.10` hard veto), **`Beneish M-Score`** (`> -1.78` hard veto), **`Piotroski F-Score`** (`≥ 6/9` screener floor), **`Novy-Marx GP/A`**, **`RPO / Contract Assets`**, and **`Cash Tax 3Y`** are **actively included** in Framework V4 (exempting financials where appropriate).

* **Sloan Accruals Ratio (Earnings Quality Audit):**

  $$\text{Sloan Ratio} = \frac{\text{Net Income} - \text{CFO} - \text{CFI}}{\text{Total Assets}}$$

  * **`< -10%`:** Exceptional Quality (operating cash generation exceeds accounting net income).
  * **`-10%` to `+5%`:** Healthy / Normal Accruals.
  * **`+5%` to `+10%`:** Caution.
  * **`> +10%`:** Red Alert / Failed.

* **CFO / EBITDA (Operational Cash Conversion):**
  * **`>= 0.90x` (ideally `> 1.0x`):** Approved. Operational EBITDA translates reliably into cash.
  * **`< 0.80x`:** Failed. Flags working capital deterioration or uncollected revenues.

* **DuPont Identity (3 Pillars):**

  $$\text{ROE} = \text{Net Margin} \times \text{Asset Turnover} \times \text{Financial Leverage}$$

* **ROIC (w/ Goodwill) vs. WACC & EVA:**

  $$\text{Spread} = \text{ROIC (including Goodwill)} - \text{WACC} \qquad \text{EVA} = \text{NOPAT} - (\text{Invested Capital} \times \text{WACC})$$

---

### 2. Multi-Method Forward (NTM) Valuation

* **Autonomous Valuation DCF V2 (3-Scenario, No Beta):** Projects 10-year cash flows discounted at **Beta-free Market-Value WACC** (`Ke = max(9.5%, rf_t + 5%) + λ_EM * CRP_t` + FRED OAS `kD`), enforcing all 4 Gordon guardrails (`g_stable <= rf`, `Reinvestment = g/ROIC_stable`, NOL/tax convergence, `ROIC × g` sensitivity matrix), full `EV -> Equity` bridge (w/ Black-Scholes ESOPs & `P_distress`), mandatory `FCF Yield > rf_t`, and dynamic Margin of Safety (`>= 10%–15%`).
* **Reverse DCF (`g_impl` vs. `g_fund`) + TAM Sanity:** Solves for implied annual FCF growth (`g_impl`) priced by the market vs. sustainable fundamental growth (`g_fund`) paired with 10Y TAM market share & Sales-to-Capital validation.
* **Sector-Strict Sovereign Multiples vs. Sector Medians (Zero Metric Contamination):**
  * **Banks (`FINANCIAL_BANK`):** Evaluated via **Excess Return Model**, **Regulatory FCFE (@Ke)**, **P/TBV vs. ROE**, Basel CET1/LCR, **`P/B < 1.0x` enabled ONLY if `ROE > Ke`** (else structural veto), and **Financial PEGY (`<= 1.00x` Gold Range)**; `EV/EBITDA` and isolated `P/E` are vetoed.

    $$\text{Financial PEGY} = \frac{P/E_{\text{NTM}}}{\text{EPS Growth}_{\text{NTM}} + \text{Dividend Yield}}$$

  * **Big Tech Cash Cows & Tollbooths (`TECH_CASH_COW`, `FINANCIAL_TOLLBOOTH`):**

    $$\text{Enterprise PEGY (FCF)} = \frac{EV/\text{FCF}_{\text{NTM}}}{\text{FCF Growth}_{\text{NTM}} + \text{Dividend Yield} + \text{Buyback Yield}} \quad (\text{Gold Range: } \le 1.20x)$$

  * **High-Growth Tech, Semis & AI/Fintech Leaders (`TECH_HIGH_GROWTH`, incl. `NU`, `GOOGL`):**

    $$\text{Enterprise PEGY (EBIT)} = \frac{EV/\text{EBIT}_{\text{NTM}}}{\text{EBIT Growth}_{\text{NTM}} + \text{Dividend Yield} + \text{Buyback Yield}} \quad (\text{Gold Range: } \le 1.20x \text{ | } 0\% \text{ Valuation Pruning})$$

  * **Asymmetric Pruning & Quality Gates:** `TECH_HIGH_GROWTH` compounders apply valuation strictly to direct inflows and cross-asset rotations (`0%` PEGY pruning). Mature `TECH_CASH_COW` holdings trim `50%` at `Enterprise PEGY (EV/FCF NTM) > 1.40x`, while `FINANCIAL_BANK`, `CYCLICAL`, and `RETAIL` pair `50%` trims with accounting Quality Gates (`Sloan <= +10%`, `CFO/EBITDA >= 0.70x`, Gross Margin stability).
  * **Retail & Defensives (`RETAIL`):** Calibrated with positive Same-Store Sales (SSS) requirements.

---

### 3. On-Chain Crypto Intelligence, Asymmetric Exits & Continuous LTV

* **Nominal NVT & NVT Golden Cross:** `Market Cap / 24h On-Chain Tx Volume` (`< 30x` Undervalued, `30x–75x` Fair, `> 75x` Overvalued).
* **MVRV Z-Score:** `< 0.50` Historic Trough (Accumulation), `0.50–2.00` Expansion, `> 2.50–3.00` Euphoria Peak.
* **aSOPR:** In bull markets, `1.000` acts as dynamic on-chain support.
* **Cycle Execution & Altcoin Differentiation:** `BTC` triggers `50%` trims exclusively on **`Pi Cycle Top`** (`111d >= 2x 350d SMA` — removing premature `NUPL Reverse Cross` mid-bull trims, so in non-parabolic cycles it acts automatically as `0%` Hold); **`L1 Majors` (`ETH`, `SOL`)** follow full-cycle `0%` pruning Hold; **`DeFi / Mid-Caps`** trigger `100%` exits on `BTC NUPL > 0.60` / `MVRV > 3.0` + trailing drawdown `>= 20%` and re-enter strictly at historical capitulation **`BTC <= 1.05x 200W SMA`** (optionally confirmed w/ `NUPL < 0.0`).
* **Continuous LTV Governance:** Fixed continuous `20%` baseline (expandable tactically up to `25%`, no `10%` defensive reduction; `28%–30%` anti-cyclical panic turbo; `45%–50%` Hard-Cap safety ceiling).
* **Protocol Real Earnings & Real Yield (DeFi Economics):**

  $$\text{Protocol Real Earnings} = \text{Annual Protocol Fees} - \text{Annual Token Emission}$$

  $$\text{Real Yield} = \text{Staking APR} - \text{Token Inflation Rate}$$

  Combined with 30-day unlock dilution (`<= 2.5%/mo` threshold) and **Theoretical Post-Unlock Price**.

---

### 4. Global Macroeconomic Cycles

* **Paired Sahm Rule (Triple Confirmation):** `MA_3m(U3) - min_12m(U3) >= +0.50%` paired with Nonfarm Payrolls and Initial Jobless Claims (ICSA).
* **Sovereign Yield Curve (10Y - 2Y Spread):** Audits uninversion and rapid *Bull Steepening* dynamics.
* **PMI Services vs. Manufacturing:** `50.0–55.0` Services PMI sweet spot.

---

## 💼 Sample Portfolio

The terminal initializes `portfolio_store.db` with a balanced **20-asset portfolio** (modifiable at any time via Tab 2):

| Ticker | Asset Name | Asset Category | Sector Vertical | Target Weight | Strategic Role in Portfolio |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **AAPL** | Apple Inc. | Global Equity | Tech Cash Cow | 5.00% | Ecosystem monopoly and aggressive share repurchase program |
| **MSFT** | Microsoft Corp. | Global Equity | Tech Cash Cow | 5.00% | Enterprise cloud infrastructure (Azure) and enterprise AI leadership |
| **GOOGL** | Alphabet Inc. | Global Equity | Tech High-Growth | 5.00% | Search monopoly (Google Search), YouTube, TPU AI infrastructure, and GCP Cloud |
| **AMZN** | Amazon.com Inc. | Global Equity | Tech Cash Cow | 5.00% | Cloud computing backbone (AWS) and global e-commerce logistics |
| **NVDA** | NVIDIA Corp. | Global Equity | Tech High-Growth | 5.00% | Dominant accelerated computing platform and AI semiconductor hardware |
| **META** | Meta Platforms Inc. | Global Equity | Tech Cash Cow | 5.00% | Social network graph (Instagram/WhatsApp) and AI ad monetization |
| **V** | Visa Inc. | Global Equity | Financial Tollbooth | 5.00% | Global payments duopoly with > 65% operating margin |
| **JPM** | JPMorgan Chase & Co. | Global Equity | Financial Bank | 5.00% | Premier U.S. money-center institution (CET1 > 15%) |
| **WMT** | Walmart Inc. | Global Equity | Retail / Defensive | 5.00% | Anti-cyclical grocery scale, private-label moat, and e-commerce growth |
| **DBSDY** | DBS Group Holdings | Global Equity | Financial Bank | 5.00% | Leading Southeast Asian commercial banking hub with strong dividend yields |
| **SPY** | SPDR S&P 500 ETF | Structural ETF | Hard-Asset Index | 10.00% | Broad-market U.S. core foundation (500 largest corporations) |
| **QQQ** | Invesco QQQ Trust | Structural ETF | Hard-Asset Index | 10.00% | Nasdaq-100 exposure focused on innovation and high-ROIC enterprises |
| **SMH** | VanEck Semiconductor | Structural ETF | Hard-Asset Index | 5.00% | Global semiconductor supply chain (TSMC, ASML, Nvidia, Broadcom) |
| **ITA** | iShares Aerospace & Defense | Structural ETF | Hard-Asset Index | 5.00% | NATO defense and aerospace contractors (Lockheed, RTX, Boeing) |
| **BTC-USD** | Bitcoin | Sovereign Crypto | Store of Value | 10.00% | Digital gold with programmatic, mathematically fixed supply (21M hard-cap) |
| **ETH-USD** | Ethereum | Altcoin / Crypto | L1 Smart Contracts | 3.00% | Decentralized global settlement layer and asset tokenization hub |
| **SOL-USD** | Solana | Altcoin / Crypto | L1 High-Throughput | 2.50% | High-frequency execution infrastructure with low transaction costs |
| **AAVE-USD** | Aave Protocol | Altcoin / Crypto | DeFi Yield Engine | 1.50% | Leading decentralized liquidity market with substantial Real Earnings |
| **MKR-USD** | Maker / Sky Protocol | Altcoin / Crypto | DeFi Stablecoin/RWA | 1.50% | Decentralized issuer of USDS/DAI backed by Treasury bill collateral |
| **PENDLE-USD**| Pendle Finance | Altcoin / Crypto | DeFi Yield Tokenization | 1.50% | Yield-stripping and fixed-income trading protocol for decentralized assets |

---

## 🚀 Installation & Execution Guide

### Prerequisites
* **Python 3.11 – 3.13** ([official download](https://www.python.org/downloads/)).
* **Google Chrome** or **Microsoft Edge** (required for headless Chromium vector PDF rendering).
* **Git** installed.

### 1. Clone the Repository
```bash
git clone https://github.com/DouG-2007/institutional-investment-terminal.git
cd institutional-investment-terminal
```

### 2. Create and Activate Virtual Environment
* **Windows (PowerShell):**
  ```powershell
  python -m venv .venv
  .venv\Scripts\Activate.ps1
  ```
* **Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### 3. Install Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```
> **Runtime Note:** `google-antigravity >= 0.1.23` requires `protobuf >= 7`. Even if `pip check` prints Streamlit's legacy upper-bound warning, keep `protobuf >= 7` installed — the Streamlit terminal (`app.py`) has been tested and runs cleanly on `protobuf 7.36.2`.

### 4. Configure Optional AI & Read-Only Custody Sync (`.env`)
Copy [`.env.example`](.env.example) to `.env` in the repository root (already gitignored):
* **Windows (PowerShell):** `Copy-Item .env.example .env`
* **Linux / macOS:** `cp .env.example .env`

Inside `.env`, configure whichever optional integrations you want:
```env
# Optional Gemini AI features (Tabs 1, 3, 4, 5, 6):
GEMINI_API_KEY=your_api_key_here
# GEMINI_MODEL=gemini-4-hydrogen
# GEMINI_FAST_MODEL=gemini-3.5-flash-lite
# ANTIGRAVITY_MODEL=

# Optional FREE-TIER API Keys for Framework V4 (all optional; 100% free stack works without them):
# SOSOVALUE_API_KEY=        # Spot BTC/ETH ETF Net Flows (falls back to free Farside)
# COINGECKO_API_KEY=        # CoinGecko Demo API higher rate limits
# ETHERSCAN_API_KEY=        # Verified contract & on-chain audit telemetry
# GITHUB_TOKEN=             # GitHub API higher rate limit (60 -> 5,000 req/hr)
# AAVE_RPC_URL=             # Ethereum RPC endpoint for live Aave V3 Core AIP 536 reserve params

# Optional Read-Only Broker / Exchange Auto-Sync (Tab 2 & Startup/Refresh — 0 Gemini quota):
# IMPORTANT: Grant strictly READ-ONLY permissions (never enable trading or withdrawals).
IBKR_FLEX_TOKEN=your_ibkr_flex_token
IBKR_FLEX_QUERY_ID=your_activity_flex_query_id
BINANCE_API_KEY=your_binance_readonly_key
BINANCE_API_SECRET=your_binance_readonly_secret
```
* **How to get read-only keys safely:**
  * **Interactive Brokers (IBKR):** Client Portal -> *Reporting -> Flex Queries -> Activity Flex Query* (include `Open Positions` and optionally `Cash Report`), plus *Settings -> Reporting -> Flex Web Service* to generate your Flex Token & Query ID (or skip tokens completely and upload the exported `.xml` file inside Tab 2).
  * **Binance:** *API Management -> Create API* -> check **only `Enable Reading`** (leave *Enable Spot & Margin Trading* and *Enable Withdrawals* unchecked; optionally restrict IP).
* **Zero-Key Fallback:** Skip this step if you prefer 100% manual/offline operation — Tabs 1–5 and vector PDF compilation run cleanly with zero API keys.

### 5. Run Automated Verification Tests (Optional)
* **Windows (PowerShell):**
  ```powershell
  $env:GEMINI_API_KEY=""; python -m unittest discover -s tests -v
  ```
* **Linux / macOS:**
  ```bash
  GEMINI_API_KEY="" python -m unittest discover -s tests -v
  ```
*(A ready-to-enable GitHub Actions CI template is included at [`docs/github_ci_workflow.yml`](docs/github_ci_workflow.yml); copy it to `.github/workflows/ci.yml` via GitHub UI or a `workflow`-scoped token to activate automatic checks on every push/PR to `main`.)*

### 6. Launch the Web Terminal
```bash
streamlit run app.py
```
*On Windows, you can also double-click `Iniciar_Terminal_Investimentos.bat` in the repository root.*

The application opens at `http://localhost:8501`.

---

## 🛠️ Technology Stack

* **Core Engine:** Python 3.11 – 3.13 (`typing`, `dataclasses`, `pydantic >= 2.0.0`, `pandas`, `numpy`).
* **Frontend UI:** [Streamlit](https://streamlit.io/) — clean, graph-free configuration & PDF-first institutional terminal (live multi-currency FX display, interactive simulators, notifier, and AI chat).
* **AI & Agent Frameworks:**
  * [`google-genai >= 3.2.0`](https://pypi.org/project/google-genai/) — Gemini Interactions API (`store=False`), Pydantic Structured Outputs, Economic/Deep Master PDF synthesis, and Google Search grounding fallback.
  * [`google-antigravity >= 0.1.23`](https://pypi.org/project/google-antigravity/) — Read-only tool-calling agent with `BuiltinTools.none()`, `policy.deny_all()`, and local SQLite session persistence.
  * [`python-dotenv`](https://pypi.org/project/python-dotenv/) — Local `.env` credential management.
* **Market, On-Chain & Regulatory Data:** Binance Spot & Futures (`premiumIndex`, `openInterest`, `24hr`), CoinCap, DeFiLlama (TVL, Fees, Stablecoins, Audits, Hacks), CoinMetrics Community (`CapMVRVCur`, `SplyCur`), CoinGecko (`/global`), [`yfinance`](https://github.com/ranaroussi/yfinance) (Quotes, Statements, Multi-Currency FX, 5y Crypto SMAs, ETF `top_holdings`), FRED CSV (`FEDFUNDS`, `IPMAN`, CPI, Payrolls, ICSA, M2), SEC EDGAR XBRL/REST API, Snapshot DAO, and GitHub API.
* **Storage & Exports:** SQLite3 ACID relational engine (`portfolio_store.db`: `portfolio_assets`), JSON mirror (`portfolio_config.json`), Parquet backtest cache (`backtest_prices_3y.parquet`), and Headless Chromium Table-Driven Vector PDF (`msedge.exe` / `chrome.exe --headless=new --print-to-pdf`).
* **Automated Testing & Scheduling:** Stdlib `unittest` (**82 tests** across `tests/test_framework_v4.py`, `tests/test_terminal_invariants.py`, `tests/test_no_synthetic_proxies.py`, `tests/test_valuation_v2.py`, `tests/test_valuation_backtest.py`, `tests/test_ui_session_state.py`, and `tests/test_gate2_persistence_ai_pdf.py`), **21-criterion V4 ecosystem integrity auditor** (`core/integrity_guard.py`, `100.0%` pass), GitHub Actions CI template (`docs/github_ci_workflow.yml`), and Windows Task Scheduler (`schtasks.exe`) integration for zero-daemon resource consumption.

---

## ⚖️ Legal Disclaimer

> **Analytical & Educational Purposes Only:** This terminal is developed as an open research and educational software tool for quantitative analysis, financial modeling, forensic accounting studies, and portfolio simulation. The generated reports, DCF valuations, AI syntheses, and algorithmic diagnoses **do not constitute financial, legal, or investment advice**, nor a solicitation or recommendation to buy or sell any security or financial instrument. Past performance is no guarantee of future returns. Users bear sole responsibility for their capital allocation and investment decisions.
