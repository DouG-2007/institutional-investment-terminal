# GEMINI.md — Institutional Multi-Asset Investment Terminal (360° Engine)

This file defines the architectural invariants, module responsibilities, persistence rules, financial methodology constraints, AI integration boundaries, and validation checklist for this repository. Every developer and AI agent working on this codebase must follow these rules without exception.

---

## 1. High-Level Architecture & Strict Deterministic/AI Separation

- **Front-End:** Streamlit (`app.py` + `.streamlit/config.toml` dark institutional theme + modular `ui/styles.py`, `ui/components.py`, and `ui/tabs/*`) — 6-tab institutional workspace:
  1. `📄 1. Master Consolidated Report (.PDF)` — 4-KPI Executive Portfolio Cockpit, segmented allocation bar, live allocation drift/signal snapshot, Full Portfolio OR Single-Asset Master 360° (Portfolio Decision Mode) 6-chapter A4 vector PDF export (focused 100% on the active portfolio; Opportunity Screener detached into Tab 3), and **AI-Powered Master Report** toggle (ON by default when `GEMINI_API_KEY` is present).
  2. `⚙️ 2. Portfolio Manager (SQLite CRUD)` — Read-only custody sync (IBKR Flex Web Service / XML + Binance Spot API), asset upsert/delete with existing-holding pre-fill selector, target weight 100% normalization, and bulk `st.data_editor` target table.
  3. `🔭 3. Global Opportunity Screener` — Broad multi-region Global Equities (`Global Leaders`, live `S&P 500`, `Emerging Tech/AI/Defense`, `Global Financials`) + live `CoinGecko Top 160+` / `DeFiLlama` Emerging Altcoins & Revenue Protocols, sector-calibrated Quality (0–50) + Valuation (0–50) scoring, optional **AI Thesis Hunter** & **AI Moat/Value-Trap Gate**, direct bridge to Tab 4 Deep Dive, and standalone `Opportunity_Screener_Radar.pdf` export.
  4. `🔎 4. Single-Asset Deep Dive` — Bi-directionally synced candidate search & quick-pick (`load_single_asset_deep_dive` cached), HTML Valuation/Forensic/On-Chain diagnostic summary cards, live 5-filter quantitative funnel breakdown table, individual PDF dossier, and ad-hoc Gemini Structured Filing Dossier Extractor (shares `data_cache/custom_filings_cache.json` with Tab 1).
  5. `🎛️ 5. Simulators (Inflow & LTV) & Notifier (ON/OFF)` — Shannon's Demon cash inflow simulator, Convex LTV / Aave V3 Health Factor stress-tester, and passive morning notifier (Telegram / Discord) with optional AI Macro + Portfolio news radar, live telemetry strip, and briefing preview.
  6. `🤖 6. AI Portfolio Analyst` — Conversational AI analyst powered by Google Antigravity SDK in **strictly read-only mode**.

- **Ironclad Separation Rule (Deterministic Math vs. AI Layer):**
  - All financial, accounting, valuation, on-chain, macro, risk, and look-through calculations live strictly inside deterministic Python modules in `core/`.
  - **AI never computes, interpolates, extrapolates, or invents financial figures.** AI components either:
    - (**Front A — `core/gemini_client.py` + `core/ai_report_orchestrator.py`**, direct `google-genai` Interactions API): Automatically hydrate SEC/Crypto filings (`custom_filings_cache.json`, 7-day TTL) across the entire portfolio and synthesize ALL qualitative matrices, moats, Porter 5 Forces, Calls Q&A, M&A, DeFi narratives/cycle commentary, micro events, and executive thesis (`ai_master_insights_cache.json`, 24-hour TTL) strictly from pre-computed deterministic JSON payloads, plus morning notifier briefing interpretation.
    - (**Front B — `core/ai_analyst.py`**, `google-antigravity` SDK): Orchestrate **read-only Python Custom Tools** wired directly to the deterministic `core/` engines and reason strictly over tool outputs.

---

## 2. Core Module Map (`core/`)

| Module | Primary Responsibility |
| :--- | :--- |
| `core/market_data.py` | Parallel sub-second quote streaming (`Binance Spot` -> `CoinCap` for crypto; `Yahoo Finance v8 direct chart` -> `yfinance.fast_info` for equities/ETFs). |
| `core/live_quant_fetcher.py` | Cached real-time quantitative overlays (`^VIX`, `USDBRL=X`, global multi-currency FX via `fetch_live_currency_rate`, FRED daily Corporate OAS spreads `fetch_fred_credit_oas_spreads`, rolling 2y country equity/bond ETF volatility ratios `fetch_country_equity_bond_vol_ratio`, `yfinance` statements w/ strict LTM & FX conversion + SEC EDGAR XBRL facts including SBC/R&D/M&A/leases, live ETF `top_holdings`, Binance Futures funding/OI/24h Vol, DeFiLlama TVL/Fees/Stablecoins, CoinGecko dominance, CoinMetrics MVRV/Supply, and live ADTV). |
| `core/valuation_v2.py` | 100% autonomous Value Investing Framework V2 math engine (zero external spreadsheets): Beta-free Hybrid Hurdle `Ke` + selective dynamic `CRP`, FRED OAS Synthetic Rating & `kD`, Book-to-MV Debt, Market-Value `WACC` & `APV`, Strict LTM w/ post-release guard, Anti-SBC FCF/EBITDA/Diluted EPS, M&A-as-CapEx, R&D 5y capitalization (preserving Goodwill), Operating Lease capitalization, NCWC w/ perpetuity cap, `g*`, 4 Gordon guardrails (`g_stable <= rf`, `Reinvestment = g/ROIC`, NOLs/marginal tax convergence, `ROIC x g` sensitivity matrix), full `EV -> Equity` bridge (w/ Black-Scholes ESOPs & `P_distress`), High-Growth TAM sanity check, Bank Excess Return & Regulatory FCFE, Sector Medians, Cross-Entity Multiple blocking (`P/EBITDA`, `P/Sales`), `P/B < 1` iff `ROE > Ke`, EVA gaming alerts, SOTP V2 (Overhead PV + Passive/Activist + optional 12% conglomerate discount), and Buyback/SEO/7 M&A Sins/Real Options/3P & Narrative flags. |
| `core/backtest_engine.py` | Real 3-year daily-return historical portfolio backtest (`SPY` equity trading-day calendar alignment, 12h Parquet cache) producing cumulative equity curves vs. `SPY`/`BTC-USD`, drawdowns, CAGR, Volatility, Sharpe, Sortino, MaxDD, Calmar, historical VaR/CVaR (95%/99%), Top-12 correlation matrix, crisis stress-tests, Shannon Inflow vs. Passive DCA simulation, plus **Risk-Only 252d rolling Beta**, **Jensen's Alpha (`α` via SML)**, and **10–25 Low-Correlation Diversification Monitor**. |
| `core/valuation_backtest.py` | Composable 10-year sector-stratified point-in-time valuation & on-chain parity backtest simulator driven by SEC EDGAR XBRL (`US-GAAP` + `IFRS`), FRED macro series, split-adjusted market/valuation prices, asymmetrical equity pruning (`TECH_HIGH_GROWTH` hold + quality-gated `Cash Cow`/Traditional trims), `L1 Major` hold vs. `DeFi` trailing exit + `BTC <= 1.05x 200W SMA` re-entry, continuous LTV, and 15% tax/loss-carryforward ledger. |
| `core/macro_engine.py` | FRED CSV + Yahoo Finance macro aggregation: lagging indicators (GDP, CPI, Fed Funds, Debt/GDP, U3), Sahm's Rule paired with Payroll & ICSA, SOS Indicator, Services vs. Mfg PMI (+ FRED `IPMAN`), 10Y-2Y Yield Curve dynamics, M2 vs. DXY, live `^VIX`, and `USDBRL=X`. |
| `core/portfolio_engine.py` | ACID SQLite CRUD (`portfolio_store.db`: `portfolio_assets` & `leverage_liabilities` <-> `portfolio_config.json`), batch target updates (`bulk_update_targets`), target weight 100% validation/normalization, venue-agnostic manual leverage ledger + leveraged-ETF gross exposure (`compute_real_leverage_summary`), live P&L / mark-to-market drift, and generic dynamic ETF Look-Through overlap decomposition across all SQLite ETFs (`SPY`, `QQQ`, `SMH`, `ITA`, `QLD 2x`, plus any custom ETF via `fetch_live_etf_constituents`). |
| `core/custody_sync_engine.py` | Strictly read-only broker/exchange custody sync (Interactive Brokers Flex Web Service / Activity XML + Binance Spot `account` & `myTrades` cost-basis API), auto-syncing on startup/refresh when `.env` keys are present (preserving zeroed-out positions), detecting IBKR negative cash margin debt (`margin_debt_usd`), producing side-by-side custody vs. SQLite target reconciliation (`build_custody_reconciliation`), and writing exclusively via `PortfolioEngine`. |
| `core/equity_engine.py` | Forensic accounting V2 & 8-method Forward (NTM) valuation engine powered by `core/valuation_v2.py` over shallow copies of `EQUITY_FUNDAMENTAL_KB` + live XBRL/`yfinance` statement overlays + `GLOBAL_BANKS_SCATTER_DATA` (Sector Median benchmark). |
| `core/crypto_engine.py` | On-chain cycle metrics (`MVRV Z-Score`, `NUPL`, `aSOPR 1.0`, `Pi Cycle Top`, `200W SMA`), mining (`Hash Ribbon`, `MMC`), flows, tokenomics (`NVM`, `NVT GC`, `P/F`, `Protocol Real Earnings`, `Real Yield`, unlocks, theoretical post-dilution price), and live Binance/DeFiLlama/CoinMetrics derivatives & TVL overlays. |
| `core/filings_engine.py` | Documentary dossiers (`EquityDocumentaryDossier`, `CryptoDocumentaryDossier`) merging static `EQUITY_FILINGS_DB` / `CRYPTO_FILINGS_DB`, dynamic Gemini Structured Output extraction (`data_cache/custom_filings_cache.json`), 1-click auto-fetch, and deterministic public-telemetry fallback dossiers for any non-KB equity/crypto. |
| `core/filing_fetcher.py` | Zero-download multi-document fetcher capturing SEC EDGAR (`10-K`/`20-F`, `10-Q`/`6-K`, `8-K`, `Form 4`/`DEF 14A`) + `yfinance` Analyst Consensus for equities, and Whitepaper + GitHub live 28d commits/devs + Snapshot DAO + DeFiLlama Audits/Hacks for crypto. |
| `core/geopolitics_micro_engine.py` | Macro-geopolitical impact matrix (10-K revenue/supply-chain exposure) and corporate/protocol micro events (`8-K`, `Form 4`, DAO governance). |
| `core/intelligence_reports_engine.py` | Synthesizes industry tech disruptions, hard-asset macro sensitivity matrix, DeFiLlama macro TVL stats, DeFi cycle indicators, M&A/Earnings Call Q&A dossiers, and core dev upgrades. |
| `core/screener_engine.py` | Broad global multi-region Equity + CoinGecko/DeFiLlama Emerging Altcoin Screener with sector-calibrated Quality/Valuation scoring, optional AI Thesis Hunter (`discover_candidates_with_ai`), and AI Moat/Value-Trap Gate (`evaluate_finalists_with_ai`). |
| `core/risk_timing_engine.py` | Performance risk metrics (`Sharpe`, `Sortino`, `Calmar` backed by real 3y backtest), live `^VIX`, live ADTV liquidity (`< 1%`), Convex LTV panel + Aave V3 stress-test table, consultative-only timing rules, Shannon Inflow eligibility, and Tax-Drag Hurdle Rate (`0.0%` at loss). |
| `core/deep_dive_engine.py` | On-demand single-asset analyzer for any Stock, ETF, or Crypto (KB lookup or dynamic `yfinance` + SEC XBRL `live_quant_fetcher` synthesis) + 5-filter funnel scoring (`0–100`) and Regime 1–4 classification. |
| `core/pdf_exporter.py` | Headless Chromium / Microsoft Edge `--print-to-pdf` vector PDF compiler (`A4 landscape`) for the 6-chapter Portfolio Master Report (all decision tables including 3Y Backtest, VaR/CVaR, Shannon vs Passive DCA, and Crisis Stress-Tests), standalone `Opportunity_Screener_Radar.pdf`, and Individual Deep Dive dossier. |
| `core/background_notifier.py` | Windows Task Scheduler (`Antigravity_Quant_Morning_Notifier`) ON/OFF passive alerting daemon (Telegram / Discord) with optional Gemini executive interpretation. |
| `core/integrity_guard.py` | 33-criterion ecosystem data preservation auditor (`run_complete_ecosystem_integrity_audit`). |
| `core/gemini_client.py` | Direct `google-genai` Interactions API wrapper (`store=False`), `.env` loader, Structured Outputs (Pydantic), grounded `google_search` helper (`generate_grounded_search_interaction`), PDF executive synthesis, and graceful fallback when `GEMINI_API_KEY` is absent. |
| `core/ai_report_orchestrator.py` | Parallel (`max_workers=3`) AI Master Report orchestrator supporting `Full Deep Hydration` and `Economic / Fast Batch` profiles across dual disk caches (`custom_filings_cache.json` 7d + `ai_master_insights_cache.json` 24h) plus deterministic post-synthesis numeric & ticker grounding verification (`verify_and_sanitize_ai_bundle`). |
| `core/ai_analyst.py` | Read-only `google-antigravity` SDK agent with 7 custom tools linked to deterministic `core/` engines, explicit session persistence, and strict tool-grounding prompt constraints. |

---

## 3. SQLite & Config Persistence Rules (`portfolio_store.db`)

- **Database file:** `portfolio_store.db` in project root, synchronized with `portfolio_config.json` via `PortfolioEngine._sync_sqlite_to_json()`. Also stores user-defined debt/leverage facilities in `leverage_liabilities` (venue-agnostic manual tracking across any TradFi broker or DeFi protocol).
- **Table `portfolio_assets` Schema:**
  ```sql
  CREATE TABLE IF NOT EXISTS portfolio_assets (
      ticker TEXT PRIMARY KEY,
      name TEXT NOT NULL,
      category TEXT NOT NULL,
      sector_vertical TEXT NOT NULL,
      target_weight_pct REAL NOT NULL,
      avg_buy_price REAL NOT NULL,
      ltv_turbo_eligible INTEGER NOT NULL,
      fair_price REAL NOT NULL,
      role_description TEXT,
      accumulate_rule TEXT,
      sell_rule TEXT,
      yield_mechanism TEXT,
      display_order INTEGER DEFAULT 999
  )
  ```
- **Governance Rules:**
  - All mutations (writes, updates, deletes, weight normalizations) MUST go exclusively through `PortfolioEngine` (`upsert_asset`, `delete_asset`, `normalize_weights_to_100`).
  - Target portfolio weights must sum to **100.00%** (`is_weight_valid_100`). Leverage is reflected separately in `effective_gross_exposure_pct` (accounting for 2x `QLD`).
  - **AI agents and direct LLM calls are strictly READ-ONLY against `portfolio_store.db`** (`portfolio_assets`) and must never alter holdings, weights, cost basis, or `portfolio_config.json`.

---

## 4. Financial Methodology Invariants (Must Not Regress)

1. **English-Only Institutional Output:** All UI copy, chart titles, engine verdicts, PDF sections, CAGR keys (`Revenue`, `Gross Profit`, `EBIT`, `EBITDA`, `NOPAT`, `Net Income`, `CFO`, `FCF`, `EPS`, `Dividends`, `Book Value`, `ROIC`), and AI outputs must stay in clean institutional English (legacy PT key fallbacks may remain internally for backward compatibility).
2. **NO Altman Z-Score:** Altman Z-Score is intentionally excluded from equity forensic auditing and PDF reporting. Solvency evaluation relies strictly on **Current Ratio (`> 1.0x`)**, **Positive Cash After Annual Expenses**, **Interest Coverage (`> 3.0x` healthy / `> 4.0x` screener)**, and **Debt/EBITDA**.
3. **Economic Accounting V2 + 12-KPI CAGR Matrix:** Strict LTM (`10-K + 10-Q YTD diff` w/ post-filing guard), **Anti-SBC** (SBC stays deducted as real OpEx, never added back to EBITDA/FCF; Diluted EPS), M&A cash acquisitions inside Net CapEx, 5y R&D capitalization (preserving Goodwill -> True ROIC) & Lease capitalization (`PV` at `kD`), NCWC negative-working-capital growth credit w/ perpetuity lock, `g* = (1 - Payout) * ROE` (`Cash Cow` vs `Finance Junkie`), **Sloan Ratio** (`<= +5%` pass, `< -10%` optimal), **CFO/EBITDA** (`>= 0.90x` pass, `> 1.0x` optimal), **`ROIC > WACC`**, **DuPont 3 Pillars**, and 3y/5y/10y CAGRs across all 12 KPIs.
4. **Autonomous Discount Rates (Zero Beta in Valuation) & Sector Calibration:** Beta is **strictly removed** from `Ke`, `WACC`, DCF discounting, and Quality ranking. `Ke` uses Hybrid Hurdle `max(9.5%–10%, rf_t + 5%)` (with pure `rf_t + 5%` mode at `rf < 2.5%`), inflation parity currency conversion, selective dynamic Country Risk Premium (`+ lambda_EM * CRP_t`), scale-differentiated Synthetic Rating (`>$5B` vs `<=$5B`) + FRED Corporate OAS `kD`, Book-to-MV Debt conversion, Market-Value WACC, and APV. **Banking (`FINANCIAL_BANK`)** disables `CFO/EBITDA`, `Sloan Ratio`, and `EV/EBITDA`, uses 100% `Ke`, **Excess Return Model**, **Regulatory FCFE**, **P/TBV vs. ROE**, **Financial PEGY**, and enforces **`P/B < 1.0x` enables buy ONLY if `ROE > Ke`** (else structural veto). `TECH_HIGH_GROWTH` applies valuation strictly to buys/rotations (`0%` valuation pruning — exits ONLY on **Narrative Break** / moat loss), `RETAIL` uses `Enterprise PEGY (EV/EBIT NTM)`, `CYCLICAL` uses inverse relative multiples vs **Sector Median** (`> 1.15x` buy vs `< 0.80x` prune), and `TECH_CASH_COW` / `FINANCIAL_BANK` / `DEFENSIVE` trim `50%` paired with Quality Gates (`Sloan <= +10%`, `CFO/EBITDA >= 0.70x`, Gross Margin stability).
5. **8 Forward Valuation Methods V2, Guardrails & Risk-Only 252d Beta:** (1) NTM 3-scenario DCF enforcing 4 Gordon guardrails (`g_stable <= rf`, `Reinvestment = g/ROIC_stable` blocking `CapEx = D&A`, NOLs & marginal tax convergence, `ROIC x g` sensitivity matrix) + full `EV -> Equity` bridge (`Cash` governance discount when `ROIC < WACC`, Cross-Holdings, Total Debt MV+Leases+Pension, Minority Interest × Sector Median P/BV, Black-Scholes ESOPs, RSUs, `P_distress`) + dynamic MoS `>= 10%–15%`, (2) Paired Reverse DCF + TAM sanity check, (3) Mandatory `FCF Yield > rf_t` & Owner Earnings Yield, (4) Consistent Multiples vs **Sector Median** (blocking `P/EBITDA` & `P/Sales`), (5) EVA + 3 gaming alerts, (6) Sector-Strict PEGY + Companion risk alerts, (7) Greenblatt Magic Formula, (8) SOTP V2 (Overhead PV + Passive DCF vs Activist Multiples + optional 12% conglomerate discount), plus Qualitative Checklist Flags (Buybacks, SEO, 7 M&A Sins, Real Options exclusivity, 3P & Narrative status). Ex-ante 252d rolling Beta is restricted strictly to **Portfolio Risk, Position Sizing, Jensen's Alpha (SML), Diversification Monitor (10–25 assets), and LTV Calibration**.
6. **Crypto On-Chain, Asymmetric Exit & Protocol Real Economics:** Evaluates `MVRV Z-Score`, `NUPL`, `aSOPR` (`1.0` bull support / bear resistance), `Pi Cycle Top`, `200W SMA`, `MMC`, `NVM Ratio`, `NVT Golden Cross`, **Protocol Real Earnings** (`Annualized Fees - Token Issuance`), **Real Yield** (`APR - Inflation`), 30d unlocks (`<= 2.5%/mo`), **Theoretical Post-Unlock Price**, and GitHub/Token Sniffer thresholds. Parity-validated crypto timing: `BTC` performs `50%` trims exclusively on **`Pi Cycle Top`** (`111d >= 2x 350d SMA`, removing premature `NUPL Reverse Cross 0.65 -> 0.60` trims, acting automatically as `0%` Hold in non-parabolic cycles); `L1 Majors` (`ETH`, `SOL`) follow full-cycle `0%` pruning Hold; `DeFi / Mid-Caps` trigger `100%` exits on `BTC NUPL > 0.60` or `MVRV > 3.0` + trailing drawdown `>= 20%`, re-entering strictly at historical floor **`BTC <= 1.05x 200W SMA`** (without a `NUPL < 0.0` gate) paired with **`Protocol Real Earnings > 0` and `P/F <= 35x`**.
7. **Consultative-Only Governance, Shannon's Demon & Continuous LTV Policy:**
   - The terminal NEVER executes automated trades or calendar rebalancing. All timing signals are strictly **Consultative / Non-Binding** paired with **Tax-Drag Hurdle Rate**.
   - Rebalancing uses **Shannon's Demon Inflow** (directing fresh capital exclusively to discounted underweight holdings — zero tax-drag).
   - **Continuous LTV Framework:** Structural continuous baseline **`20%`** (expandable tactically up to **`25%`** for wealth maximization; zero `10%` defensive reduction in high-rate regimes), Anti-cyclical Turbo Trigger `28%–30%` (CAPE `< 28x` / BTC `MVRV Z < 0.5`), Hard-Cap safety ceiling `45%–50%` (IBKR Box Spreads & Aave V3 stress-tests). Altcoins are strictly prohibited as debt collateral.

---

## 5. PDF Export & Layout Rules (`core/pdf_exporter.py`)

- Compiles HTML -> A4 Landscape PDF (`@page { size: A4 landscape; margin: 9mm 10mm 10mm 10mm; }`) via headless Chrome or Edge (`--headless=new --print-to-pdf`).
- Reports are 100% graph-free and table-driven: ALL decision-making telemetry (macro cycles, look-through overlap, forensic accounting, 8-method valuation, crypto on-chain & tokenomics, SEC/whitepaper dossiers, 5-filter screener, 3-Year Historical Backtest, Daily VaR/CVaR, Shannon vs. Passive DCA, Crisis Stress-Tests, and Convex LTV governance) resides inside the Master PDF and Individual Deep Dive PDF, while `app.py` serves strictly as the emission/configuration/simulator/chat control plane.
- Dense tables MUST stay split into Part A / Part B (max 5–6 columns per table) with `word-break: normal` to prevent clipping or squeezed typography.
- When `GEMINI_API_KEY` is configured and Tab 1's **AI-Powered Master Report** toggle is ON (default), ALL qualitative insights, matrices, events, and portfolio SEC/Crypto dossiers across Sections 1, 3, 4, and 5 are automatically generated by Gemini (dual disk cache: `data_cache/custom_filings_cache.json` 7d TTL + `data_cache/ai_master_insights_cache.json` 24h TTL) and cleanly embedded into the A4 landscape PDF while leaving mechanical numbers (e.g., DeFi cycle `current_reading`, `roic_op_margin_pct`, `roic_cap_turnover_x`, spot prices, unlocks, Real Earnings) 100% deterministic. When `GEMINI_API_KEY` is missing or the toggle is OFF, the exporter degrades gracefully to deterministic/static baselines.
- The optional **Executive AI Thesis & Cross-Asset Risk Synthesis** block (`ai_executive_summary`) and provenance banner render cleanly in Section 1 right below `.kpi-row` using `break-inside: avoid` and HTML-escaped strings (`_esc`), and are 100% omitted when `None` or disabled.

---

## 6. AI Layer Rules & Security

- **API Keys & Secrets:** Store `GEMINI_API_KEY` (plus optional `GEMINI_MODEL`, `GEMINI_FAST_MODEL`, `ANTIGRAVITY_MODEL`) in root `.env`. `.env` and `.env.*` (except `!.env.example`) MUST stay in `.gitignore`. Never log, print, commit, or embed API keys in Streamlit HTML/PDF outputs or artifacts.
- **Models & SDKs (No Deprecated Surfaces):**
  - Use **`google-genai >= 3.2.0`** via **`client.interactions.create(...)`** (`store=False`) and default model **`gemini-4-hydrogen`** (`gemini-3.5-flash-lite` for fast tasks like morning briefing interpretation). **NEVER** import deprecated `google.generativeai` or use retired `gemini-2.5-*`, `gemini-2.0-*`, or `gemini-1.5-*` models.
  - Use **`google-antigravity >= 0.1.23`** via `Agent` and `LocalAgentConfig` with `model=None` by default (uses SDK default `gemini-3.8-flash` unless `ANTIGRAVITY_MODEL` is explicitly set).
- **Read-Only Agent Lockdown (`core/ai_analyst.py`):**
  - Built-in tools disabled: `CapabilitiesConfig(enable_subagents=False, enabled_tools=types.BuiltinTools.none())`.
  - Policy belt-and-suspenders: `policies=[policy.deny_all(), *(policy.allow(fn.__name__) for fn in custom_tools)]`.
  - No shell (`run_command`), no file writes (`create_file`, `edit_file`), no web browsing or subagents.
  - Strictly bounded via `BudgetConfig(max_model_calls=8, max_tool_calls=12)`.
- **Graceful Degradation & Resilient Model Fallback:** Missing `GEMINI_API_KEY`, rate limits (HTTP 429), high-demand spikes (HTTP 503), or timeouts automatically trigger a 5-minute in-process cooldown and automatic fallback across current Gemini models (`gemini-3.5-flash-lite` -> `gemini-3.1-flash-lite`), and degrade cleanly to deterministic behavior across all 5 core tabs, PDF generation, and background notifier.
- **Protobuf / Streamlit Runtime Note:** `google-antigravity 0.1.23` requires `protobuf>=7` (tested on `protobuf 7.36.2` alongside `streamlit 1.51.0`). Do NOT downgrade `protobuf<7` even though `pip check` reports Streamlit's upper bound warning; always verify Streamlit UI boot after dependency updates.

---

## 7. Validation Checklist (Run Before Committing)

1. **Syntax Check:**
   ```bash
   python -m py_compile app.py core/*.py tests/*.py
   ```
2. **Automated Unit Test Suite & CI Workflow Template (`docs/github_ci_workflow.yml`):**
   ```bash
   python -m unittest discover -s tests -v
   ```
   Verifies financial invariants (no Altman Z, bank calibration, Tax-Drag loss=0/gain formula), isolated SQLite CRUD + Multi-Currency FX resolver, Deep Dive scoring, backtest VaR/CVaR + stress-tests + correlation matrix, Antigravity read-only lockdown, zero-key graceful degradation, and the **33/33 (100%) Ecosystem Integrity Audit**.
3. **Ecosystem Integrity Audit (Standalone One-Liner, 33 Criteria, Must Pass 33/33 = 100%, Without Altman Z):**
   ```bash
   python -c "from core.macro_engine import MacroEngine; from core.portfolio_engine import PortfolioEngine; from core.equity_engine import EquityEngine; from core.crypto_engine import CryptoEngine; from core.filings_engine import FilingsEngine; from core.geopolitics_micro_engine import GeopoliticsMicroEngine; from core.screener_engine import ScreenerEngine; from core.risk_timing_engine import RiskTimingEngine; from core.integrity_guard import run_complete_ecosystem_integrity_audit; m=MacroEngine().run_macro_aggregation(); p=PortfolioEngine().build_overview_and_lookthrough(100000.0); e=EquityEngine(m.yield_curve.get('us10y_pct',4.42)).analyze_portfolio_equities(); c=CryptoEngine().analyze_portfolio_cryptos(); f=FilingsEngine(); g=GeopoliticsMicroEngine(); s=ScreenerEngine(); rt=RiskTimingEngine().build_risk_and_consultative_timing(p,e,c); a=run_complete_ecosystem_integrity_audit(m,p,e,c,f.get_equity_dossiers(),f.get_crypto_dossiers(),g.get_geopolitical_matrix(),g.get_micro_events(),s.run_stock_screener(),s.run_crypto_screener(),rt); print(a.total_criteria_passed, '/', a.total_criteria_checked, f'({a.preservation_rate_pct}%)')"
   ```
4. **Graceful Degradation Check (Zero Key):** Verify `GEMINI_API_KEY=""` leaves PDF generation, `FilingsEngine` fallback, `BackgroundNotifierEngine`, and `InstitutionalAIAnalyst.is_available()` clean without exceptions.
5. **Antigravity Read-Only Lockdown Check:** Verify `LocalAgentConfig` has `capabilities.enable_subagents is False` and `capabilities.enabled_tools == []`.
6. **Streamlit Boot / UI Smoke Test:** Verify `AppTest.from_file("app.py")` / `streamlit run app.py --server.headless true` runs cleanly under `protobuf>=7` across all 6 tabs.
7. **Git Hygiene:** Run `git status` and `git check-ignore` to confirm `.env`, `notifier_config.json`, `data_cache/ai_sessions/`, `data_cache/custom_filings_cache.json`, `data_cache/ai_master_insights_cache.json`, `data_cache/live_quant_cache.json`, `data_cache/macro_fred_cache.json`, `data_cache/notifier_news_cache.json`, and `data_cache/*.parquet` are untracked/ignored.

---

## 8. Documentation & Git Sync Policy

- **Default Git & Documentation Synchronization Rule:** Whenever any feature, module, tab, dependency, or financial invariant is added or modified in `app.py` or `core/`, ALWAYS keep [README.md](README.md), [GEMINI.md](GEMINI.md), and [.env.example](.env.example) synchronized and commit + push the verified changes cleanly to `origin` after passing Section 7 checks.
- **Secret Protection:** Double-check `git status --short` and `git check-ignore` before every commit so `.env`, `notifier_config.json`, `data_cache/sec_tickers.json`, `data_cache/custom_filings_cache.json`, `data_cache/ai_master_insights_cache.json`, `data_cache/live_quant_cache.json`, `data_cache/*.parquet`, and `data_cache/ai_sessions/` never enter Git history.
