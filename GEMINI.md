# GEMINI.md — Institutional Multi-Asset Investment Terminal (Framework V4)

This file defines the architectural invariants, module responsibilities, persistence rules, **Value Investing Framework V4** methodology constraints, AI integration boundaries, and validation checklist for this repository. Every developer and AI agent working on this codebase must follow these rules without exception.

---

## 1. High-Level Architecture & Strict Deterministic/AI Separation

- **Front-End:** Streamlit (`app.py` + `.streamlit/config.toml` dark institutional theme + modular `ui/styles.py`, `ui/components.py`, and `ui/tabs/*`) — 6-tab institutional workspace:
  1. `📄 1. Master Consolidated Report (.PDF)` — **Additive 6-Domain Executive Traffic-Light** (`🟢 / 🟡 / 🔴 / ⛔` + P1 alert count), 4-KPI Executive Portfolio Cockpit (`Portfolio NAV`, `Silo Leverage & Bolsa 1`, `Macro Regime`, `Permanent-Loss / Net TWR`), segmented allocation bar, live allocation drift/signal snapshot, Full Portfolio OR Single-Asset Master 360° A4 vector PDF export (preserving **all 108 V4 items** in Appendix A), and **AI-Powered Master Report** toggle (ON by default when `GEMINI_API_KEY` is present).
  2. `⚙️ 2. Portfolio Manager (SQLite CRUD)` — Read-only custody sync (IBKR Flex Web Service / XML + Binance Spot API), asset upsert/delete with existing-holding pre-fill selector, target weight 100% normalization, and bulk `st.data_editor` target table.
  3. `🔭 3. Global Opportunity Screener` — Broad multi-region Global Equities (`Global Leaders`, live `S&P 500`, `Emerging Tech/AI/Defense`, `Global Financials`) + live `CoinGecko Top 160+` / `DeFiLlama` Emerging Altcoins & Revenue Protocols, V4 forensic gates (`Altman Z'' >= 1.10`, `Beneish M <= -1.78`, `Piotroski F >= 6/9`, `Sloan_Op <= +10%`, `Coverage >= 3.0x`) + composite `ROIC + GP/A + EBIT/EV`, optional **AI Thesis Hunter** & **AI Moat/Value-Trap Gate**, direct bridge to Tab 4 Deep Dive, and standalone `Opportunity_Screener_Radar.pdf` export.
  4. `🔎 4. Single-Asset Deep Dive` — **Additive 6-Domain Executive Traffic-Light**, bi-directionally synced candidate search & quick-pick (`load_single_asset_deep_dive` cached), HTML Valuation/Forensic/On-Chain/ETF diagnostic summary cards, **Behavioral Pre-Buy Gate (`B6-01..B6-03`)** expander, live 5-filter quantitative funnel breakdown table, individual PDF dossier (with Appendix A: all 108 V4 items), and ad-hoc Gemini Structured Filing Dossier Extractor (shares `data_cache/custom_filings_cache.json` with Tab 1).
  5. `🎛️ 5. Simulators (Inflow & LTV) & Notifier (ON/OFF)` — Shannon's Demon cash inflow simulator (with **Bolsa 1** replenishment precedence & **Anti-Falling Knife** lock), silo-separated IBKR & Aave V3 Core AIP 536 (`LT=85%`, `LTV=81%`) Health Factor stress-tester, and passive morning notifier (Telegram / Discord) with optional AI Macro + Portfolio news radar, live telemetry strip, and briefing preview.
  6. `🤖 6. AI Portfolio Analyst` — Conversational AI analyst powered by Google Antigravity SDK in **strictly read-only mode** with **8 deterministic custom tools** (including `get_framework_v4_audit`).

- **Ironclad Separation Rule (Deterministic Math vs. AI Layer):**
  - All financial, accounting, valuation, ETF, on-chain, macro, risk, and look-through calculations live strictly inside deterministic Python modules in `core/`.
  - **AI never computes, interpolates, extrapolates, or invents financial figures.** When any free API or official filing field is unavailable, deterministic engines emit `None` / `"N/A"` — zero synthetic proxies.
  - AI components either:
    - (**Front A — `core/gemini_client.py` + `core/ai_report_orchestrator.py`**, direct `google-genai` Interactions API): Hydrate SEC/Crypto filings (`custom_filings_cache.json`, 7-day TTL) and synthesize qualitative matrices, moats, Porter 5 Forces, Calls Q&A, M&A, DeFi narratives/cycle commentary, micro events, Behavioral Gate context, and executive thesis (`ai_master_insights_cache.json`, 24-hour TTL) strictly from pre-computed deterministic JSON payloads, plus morning notifier briefing interpretation.
    - (**Front B — `core/ai_analyst.py`**, `google-antigravity` SDK): Orchestrate **8 read-only Python Custom Tools** wired directly to the deterministic `core/` engines and reason strictly over tool outputs.

---

## 2. Core Module Map (`core/`)

| Module | Primary Responsibility |
| :--- | :--- |
| `core/framework_v4_catalog.py` | Authoritative **108-item Value Investing Framework V4 catalog** (`M`:23, `S`:43, `E`:11, `C`:12, `P`:10, `B`:4, `T`:5; `P1`:54, `P2`:43, `P3`:11; `Grade A`:39, `B`:66, `C`:3), `evaluate_v4_108_items(...)` (strict `N/A`), and additive 6-domain `build_executive_traffic_light(v4_items)`. |
| `core/market_data.py` | Parallel sub-second quote streaming (`Binance Spot` -> `CoinCap` for crypto; `Yahoo Finance v8 direct chart` -> `yfinance.fast_info` for equities/ETFs). |
| `core/live_quant_fetcher.py` | 100% free-by-default cached real-time quantitative overlays (`FRED API/CSV`, `SEC EDGAR XBRL`, `Damodaran Online`, `Shiller CSV`, `FFIEC CDR`, `yfinance`, `DeFiLlama API`, `L2Beat API`, `growthepie`, `SoSoValue`/`Farside` ETF flows, 3-venue perp derivatives **`Binance 8h×1095` + `Bybit 4h/8h` + `Hyperliquid 1h×8760`**, `CoinMetrics Community`, `CoinGecko Demo`, `Etherscan`, `GitHub API`, `Aave V3 Core AIP 536 RPC/Subgraph` `LT=85%`/`LTV=81%`, live FX, and ADTV). |
| `core/valuation_v2.py` | Autonomous **Value Investing Framework V4** math engine: Damodaran **Jan/2026** 15-tier synthetic ratings & spreads, unlevered **`kU`** anchored **MM63 / Harris-Pringle WACC**, R&D capitalization with **tax shield (`FCFF_aj == FCFF_orig`)**, ASC 842 / IFRS 16 leases + `EBITDAR`, **5 Terminal Value guardrails** + dual `WACC×g` & `ROIC×g` sensitivity matrices, EV→Equity bridge (**Basic MRQ + Unvested RSUs**, 80% NOL cap, `0.80x` trapped cash only, `P_distress` trigger), V4 forensic suite (**`Altman Z''`**, **`Beneish M`**, **`Piotroski F`**, **`Novy-Marx GP/A`**, **`Sloan_Op`/`RSST`**, **`Cash Tax 3Y`**, **`RPO/Contract Assets`**), **`Consistent PEGY`** (`Firm EBIT-PEG` / `Equity FCF-PEGY` preserving negative dilution / `Financial PEGY`), ETF helpers (**Weighted Harmonic P/E incl. losses**, `HHI/Effective N`, `TCO`, **Avellaneda-Zhang exact drag** w/ `r_fin` & log break-even hurdle). |
| `core/backtest_engine.py` | Permanent-loss & survival backtest engine (`SPY` calendar alignment, 12h Parquet cache): **Net TWR CAGR**, **Max Drawdown (survival audit only)**, **Realized Permanent Loss (%)**, **Mathematical Expectancy**, **Look-Through Owner Earnings**, deterministic **21d Block Bootstrap survival** (`seed=42`, 500 paths), stress scenarios (`-55%` stocks / `-80%` BTC + high borrow APY), and Shannon Inflow vs. Passive DCA. *Zero volatility-based risk metrics (`Sharpe`, `Sortino`, `Calmar`, `VaR/CVaR`, `252d Beta`, `Jensen's Alpha`).* |
| `core/valuation_backtest.py` | Composable 10-year sector-stratified point-in-time valuation & on-chain parity backtest simulator driven by SEC EDGAR XBRL & FRED (`tax_rate=0.0` default — personal taxes excluded in V4). |
| `core/macro_engine.py` | V4 FRED/Yahoo/Shiller/Damodaran macro engine: **Net Liquidity `(WALCL − WDTGAL)/1000 − RRPONTSYD` ($B)** + `WRESBAL` + `SOFR − IORB`, **Primary Deficit `−(FYFSGDA188S + FYOIGDA188S)`** + `FYGFGDQ188S`, separated **`DXY` vs `DTWEXEMEGS`/`DTWEXBGS`**, **Damodaran 2-Stage DCF Implied ERP**, **Shiller CAPE 20Y percentile + `ECY = 1/CAPE − DFII10`**, `PDFP`, weekly `SOS` (`IURSA`), `T10Y3M` + `ACMTP10`, `ISM New Orders − Inventories`, `MOVE`, `NFCI`, `DRTSCILM (SLOOS)`, and `T5YIFR`. *(Copper/Gold removed; VIX/MOVE strictly liquidity-panic thermometers.)* |
| `core/portfolio_engine.py` | ACID SQLite CRUD (`portfolio_store.db`: `portfolio_assets` & `leverage_liabilities` <-> `portfolio_config.json`), **`V4_US_ETF_REFERENCE`** (`SPLG 0.02%`, `VOO/IVV 0.03%`, `QQQM 0.15%`, `QQQ 0.18% Open-End Dec/2025`, cash T-Bills **`VBIL 0.06%`**, **`CLIP 0.07%`**, **`SGOV 0.09%`**), `compute_v4_portfolio_governance()` (fatal-risk caps, Core ETF anchor, **4-tier sizing**, **Bolsa 1 segregation**), silo-separated `compute_real_leverage_summary()` (`LT=85%` default), and live ETF Look-Through overlap decomposition. |
| `core/custody_sync_engine.py` | Strictly read-only broker/exchange custody sync (IBKR Flex Web Service / XML + Binance Spot `account` & `myTrades`). |
| `core/equity_engine.py` | Forensic accounting V4 & Forward (NTM) valuation engine powered by `core/valuation_v2.py` across 8 sector classes (Banking `ROTCE`/`TBV`/`CET1` AOCI/HTM adj, Insurers, Biotech `rNPV`/`LOE`, Utilities `EV/RAB`, SaaS `Rule of 40/X`, Cyclicals vs **own 10Y median**). |
| `core/crypto_engine.py` | V4 crypto engine: **`MVRV Rolling 4Y Z-Score`** (1,460d) & post-2017 percentile, `200W SMA ≤ 1.10x`, `STH Cost Basis`, `STH-SOPR`/`aSOPR` (7d MA), **Spot ETF net flows**, **`Adjusted TVL`**, **`FDV/Fees`**, **`FDV/Holder Revenue`**, **`FDV/REV`**, `Unlock (Team+VC)/±2% Spot Depth` (`T−30d`), **3-venue free `Perp OI (ex-CME)/MCap` & `OI-Weighted Funding APR`**, **`DeFiSafety ≥ 75%`**, **`L2Beat Stage ≥ 1`**, Timelock/Multisig, `SKY-USD` (`MKR-USD` alias). *(Purged: `Pi Cycle Top`, `NUPL`, `Hash Ribbon`, `MMC`, `HODL Waves`, `NVT GC`, `Fear & Greed`.)* |
| `core/filings_engine.py` | Documentary dossiers (`EquityDocumentaryDossier`, `CryptoDocumentaryDossier`) merging static KB, Gemini Structured Output (`custom_filings_cache.json`), 1-click auto-fetch, and deterministic public-telemetry fallbacks. |
| `core/filing_fetcher.py` | Zero-download multi-document fetcher capturing SEC EDGAR (`10-K`/`20-F`, `10-Q`/`6-K`, `8-K`, `Form 4`/`DEF 14A`) + `yfinance` consensus for equities, and Whitepaper + GitHub + Snapshot DAO + DeFiLlama Audits/Hacks for crypto. |
| `core/geopolitics_micro_engine.py` | Macro-geopolitical impact matrix and corporate/protocol micro events. |
| `core/intelligence_reports_engine.py` | Tech disruptions, hard-asset macro sensitivity, DeFiLlama macro TVL stats, M&A/Earnings Call Q&A, and core dev upgrades. |
| `core/screener_engine.py` | Global multi-region Equity + CoinGecko/DeFiLlama Screener with V4 forensic gates (`Z''`, `Beneish`, `F-Score ≥ 6/9`, `Sloan_Op ≤ +10%`, `Coverage ≥ 3.0x`), composite `ROIC + GP/A + EBIT/EV`, `DeFiSafety`/`L2Beat`, and optional AI Thesis Hunter / Gate. |
| `core/risk_timing_engine.py` | **Solvency & Cash-Flow Governance (`P5.1–P5.3`)**: silo-separated IBKR (`0%–15%`, tactical `20%`) & BTC Aave V3 (`0%–10%`, `LT=85%`, `HF ≥ 4.25`), **Bolsa 1 (`VBIL/SGOV ≥ 10%–15% PL`)** vs **Bolsa 2**, `(ERP/FCF Yield − r_borrow) > +2.5 p.p.` filter, **9-bucket execution matrix (`P5.3T-01`)**, **Shannon Inflow** w/ Bolsa 1 precedence + **Anti-Falling Knife** (max 2 consecutive drops). *Zero `Tax-Drag Hurdle Rate` / personal taxes.* |
| `core/deep_dive_engine.py` | On-demand single-asset analyzer (KB or dynamic live synthesis) including `etf_structural_audit`, 5-filter funnel scoring (`0–100`), and Regime 1–4 classification. |
| `core/pdf_exporter.py` | Headless Chromium / Edge (`--headless=new --print-to-pdf`) A4 Landscape vector PDF compiler for **Master 6-Chapter Report**, **Individual Deep Dive Dossier**, and **`Opportunity_Screener_Radar.pdf`**. Embeds **additive 6-domain Executive Traffic-Light** at top of Section 1 AND complete **Appendix A (all 108/108 V4 items)** in paginated 6-col tables. |
| `core/background_notifier.py` | Windows Task Scheduler (`Antigravity_Quant_Morning_Notifier`) ON/OFF passive alerting daemon (Telegram / Discord) using `mvrv_rolling_4y_z` (never `nupl`) and optional Gemini executive interpretation. |
| `core/integrity_guard.py` | **21-criterion V4 ecosystem integrity auditor** (`run_complete_ecosystem_integrity_audit`) verifying 108/108 catalog, 6-domain Traffic-Light, Macro V4, Forensic/Valuation V4, ETF V4, Crypto V4 & removals, and Silo Leverage/Bolsa 1/purged V2. |
| `core/gemini_client.py` | Direct `google-genai` Interactions API wrapper (`store=False`), `.env` loader, Structured Outputs (Pydantic), grounded `google_search` helper, and graceful fallback when `GEMINI_API_KEY` is absent. |
| `core/ai_report_orchestrator.py` | Parallel (`max_workers=3`) AI Master Report orchestrator across dual disk caches (`custom_filings_cache.json` 7d + `ai_master_insights_cache.json` 24h) plus deterministic grounding verification (`verify_and_sanitize_ai_bundle`). |
| `core/ai_analyst.py` | Read-only `google-antigravity` SDK agent with **8 custom tools** (including `get_framework_v4_audit`), explicit session persistence, and strict tool-grounding prompt constraints. |

---

## 3. SQLite & Config Persistence Rules (`portfolio_store.db`)

- **Database file:** `portfolio_store.db` in project root, synchronized with `portfolio_config.json` via `PortfolioEngine._sync_sqlite_to_json()`. Also stores user-defined debt/leverage facilities in `leverage_liabilities` (venue-agnostic tracking across separated TradFi/IBKR & DeFi/Aave silos).
- **Governance Rules:**
  - All mutations MUST go exclusively through `PortfolioEngine`.
  - Target portfolio weights must sum to **100.00%** (`is_weight_valid_100`).
  - **AI agents and direct LLM calls are strictly READ-ONLY against `portfolio_store.db`** (`portfolio_assets`) and must never alter holdings, weights, cost basis, or `portfolio_config.json`.

---

## 4. Framework V4 Financial Methodology Invariants (Must Not Regress)

1. **English-Only Institutional Output:** All UI copy, engine verdicts, PDF sections, 108-item catalog entries, and AI outputs must remain in clean institutional English.
2. **Additive Executive Traffic-Light (CRITICAL):** The 6-domain Traffic-Light (`Macro Regime`, `Forensic & Solvency`, `Valuation & Execution`, `US ETF Structure`, `Crypto Cycle & Security`, `Portfolio Leverage / Bolsa 1`) **NEVER** hides, collapses, or removes any of the **108 V4 items** (`P1`/`P2`/`P3`, `Grade A–C`). Master PDF, Deep Dive PDF, and `ai_analyst.py` (`get_framework_v4_audit`) MUST always expose all 108 items.
3. **Zero Hallucination (`N/A`):** Missing API feeds or official fields explicitly return `None` / `"N/A"` — never synthetic proxies or interpolations.
4. **Macro V4:** Net Liquidity `(WALCL − WDTGAL)/1000 − RRPONTSYD` ($B); Primary Deficit `−(FYFSGDA188S + FYOIGDA188S)`; `DXY` separated from `DTWEX*`; Damodaran 2-Stage DCF Implied ERP (`≥ 4.0%` Green / `3.2%–4.0%` Amber / `< 3.2%` Red); Shiller CAPE 20Y percentile + `ECY = 1/CAPE − DFII10`; weekly `SOS (IURSA)`; `T10Y3M` + `ACMTP10`; `MOVE`/`NFCI`/`SLOOS`/`T5YIFR`. Copper/Gold removed; VIX/MOVE strictly liquidity-panic thermometers.
5. **Forensic & Valuation V4:**
   - **Included:** **`Altman Z''-Score`** (non-financials/EM, hard veto `< 1.10`), **`Beneish M-Score`** (hard veto `> -1.78`), **`Piotroski F-Score`** (screener floor `≥ 6/9`), **`Novy-Marx GP/A`**, **`Sloan_Op` & `RSST_Op`**, **`RPO/cRPO/Contract Assets`**, **`Cash Tax 3Y`**.
   - **Anti-SBC (`ASU 2016-09`):** `FCF_Real = FCO_GAAP − CapEx − SBC`; EV→Equity uses **Basic MRQ + Unvested RSUs** (never Diluted + RSUs).
   - **R&D & Leases:** R&D tax shield `+t·(RD_t − Amort_RD)` guaranteeing `FCFF_aj == FCFF_orig` (no double-cap under IFRS IAS 38); ASC 842 Operating Leases + `EBITDAR`.
   - **Damodaran Jan/2026** 15-tier ratings & spreads; **MM63 / Harris-Pringle WACC** anchored in unlevered `kU` (forbidden: fixed `Ke` while varying `D/V`).
   - **5 Terminal Value Guardrails** (`ROIC_stable → WACC`, `g_stable ≤ min(rf_t, g_PIB_nominal)`, `ΔNCWC = 0` real, `WACC×g` & `ROIC×g` matrices).
   - **`Consistent PEGY`:** `Firm EBIT-PEG` (High-Growth) vs `Equity FCF-PEGY` (Cash Cows, **preserving negative net buyback yield dilution**) vs `Financial PEGY` (Banks/Insurers).
   - **8 Sector Classes:** Banks (`ROTCE`/`TBV_aj`/`CET1` AOCI/HTM adj `≥ 8.5%–9.0%`), Cyclicals (vs **own 10Y median**), Insurers, Biotech (`rNPV`/`LOE`), Utilities (`EV/RAB`, `FFO/Debt`), SaaS (`Rule of 40/X`, `Magic Number`, `GRR`).
6. **US ETFs V4:** `SPLG (0.02%)`, `VOO/IVV (0.03%)`, `QQQM (0.15%)`, `QQQ (0.18%, Open-End Dec/2025)`; Cash T-Bills **`VBIL (0.06%)`**, **`CLIP (0.07%)`**, **`SGOV (0.09%)`**. Weighted **Harmonic P/E incl. losses**, `HHI/Effective N`, `30d Median Bid-Ask Spread (SEC 6c-11)`, and exact **Avellaneda-Zhang (2010)** leveraged drag + log break-even hurdle.
7. **Crypto V4 (100% Free Stack):** Purged `Pi Cycle Top`, `NUPL`, `Hash Ribbon`, `MMC`, `HODL Waves`, `NVT GC`, `Fear & Greed`. Uses **`MVRV Rolling 4Y Z-Score`**, `200W SMA ≤ 1.10x`, `STH Cost Basis`, `STH-SOPR`/`aSOPR`, Spot ETF net flows (`SoSoValue`/`Farside`), `Adjusted TVL`, `FDV/Fees`, `FDV/Holder Revenue`, `FDV/REV`, `Unlock (Team+VC)/±2% Spot Depth`, 3-venue **`Binance+Bybit+Hyperliquid`** OI-Weighted Funding APR (`8h×1095`, `4h×2190`, `1h×8760`), **`DeFiSafety ≥ 75%`**, **`L2Beat Stage ≥ 1`**, `Aave V3 Core AIP 536` (`LT=85%`, `LTV=81%`), and **`SKY-USD`** (`MKR-USD` alias).
8. **Portfolio, Silo Leverage & Execution V4 (`P5.1–P5.3`):** Purged `Sharpe`, `Sortino`, `Calmar`, `PSR`, `DSR`, `Vol-Scaled Sizing`, `252d Beta`, `Jensen's Alpha`, `VaR/CVaR`, `Kelly/Merton σ²`, and **personal taxes / Tax-Drag Hurdle Rate**. Uses **Net TWR (5Y+)**, **Look-Through Owner Earnings**, **Realized Permanent Loss (%)**, **Mathematical Expectancy**, **MaxDD (survival only)**, **21d Block Bootstrap (`seed=42`, 500 paths)**, **4-tier sizing**, **separated IBKR (`0%–15%`, tactical `20%`) & Aave V3 (`0%–10%`, `HF ≥ 4.25`) silos**, rigid **Bolsa 1 (`VBIL/SGOV ≥ 10%–15% PL`)** vs **Bolsa 2**, Shannon Inflow Bolsa 1 precedence + **Anti-Falling Knife** (max 2 consecutive drops), and **9-bucket execution matrix (`P5.3T-01`)**.

---

## 5. PDF Export & Layout Rules (`core/pdf_exporter.py`)

- Compiles HTML → A4 Landscape PDF (`@page { size: A4 landscape; margin: 9mm 10mm 10mm 10mm; }`) via headless Chrome or Edge.
- 100% graph-free, table-driven, max 5–6 cols per table with `table-header-group` pagination and `word-break: normal`.
- Both Master PDF and Deep Dive PDF embed the **additive 6-domain Executive Traffic-Light** at top of Section 1 AND complete **Appendix A (all 108/108 V4 items)**.
- Degrades cleanly to deterministic/static baselines when `GEMINI_API_KEY` is missing or AI toggle is OFF.

---

## 6. AI Layer Rules & Security

- **API Keys & Secrets:** Store `GEMINI_API_KEY` (plus optional `GEMINI_MODEL`, `GEMINI_FAST_MODEL`, `ANTIGRAVITY_MODEL`, and optional free-tier V4 keys `SOSOVALUE_API_KEY`, `COINGECKO_API_KEY`, `ETHERSCAN_API_KEY`, `GITHUB_TOKEN`, `AAVE_RPC_URL`) in root `.env`. `.env` and `.env.*` (except `!.env.example`) MUST stay in `.gitignore`.
- **Models & SDKs (No Deprecated Surfaces):**
  - `google-genai >= 3.2.0` via `client.interactions.create(...)` (`store=False`), defaults `gemini-4-hydrogen` / `gemini-3.5-flash-lite`.
  - `google-antigravity >= 0.1.23` via `Agent` & `LocalAgentConfig` (`model=None` default).
- **Read-Only Agent Lockdown (`core/ai_analyst.py`):** `CapabilitiesConfig(enable_subagents=False, enabled_tools=types.BuiltinTools.none())`, `policies=[policy.deny_all(), *(policy.allow(fn.__name__) for fn in custom_tools)]` (**8 custom tools**), `BudgetConfig(max_model_calls=8, max_tool_calls=12)`.
- **Protobuf / Streamlit Runtime Note:** Keep `protobuf>=7` (do NOT downgrade `protobuf<7`).

---

## 7. Validation Checklist (Run Before Committing)

1. **Syntax Check (PowerShell 5.1):**
   ```powershell
   $files = @("app.py") + (Get-ChildItem core/*.py, ui/*.py, ui/tabs/*.py, tests/*.py | ForEach-Object { $_.FullName })
   python -m py_compile $files
   ```
2. **Automated Unit Test Suite:**
   ```powershell
   $env:GEMINI_API_KEY=""; python -m unittest discover -s tests -v
   ```
3. **Ecosystem Integrity Audit (21/21 = 100.0%):**
   Run `core.integrity_guard.run_complete_ecosystem_integrity_audit(...)` and assert `21/21 (100.0%)`.
4. **Graceful Degradation & Read-Only Lockdown:** Confirm `GEMINI_API_KEY=""` raises zero exceptions, `enable_subagents is False`, `enabled_tools == []`, and 8 custom tools include `get_framework_v4_audit`.
5. **Visual PDF QA:** Render Page 1 & Appendix A of both Master PDF and Deep Dive PDF to PNG and verify Traffic-Light + all 108 V4 items + zero clipping.
6. **Git Hygiene:** Confirm `portfolio_store.db`, `portfolio_config.json`, `.env`, `notifier_config.json`, and `data_cache/*` are never modified accidentally or staged.

---

## 8. Documentation & Git Sync Policy

- **Immediate `main` Sync Rule (MANDATORY):** Every Git commit update in this repository **must** be integrated into `main` and pushed to `origin main` immediately after validation (if work happened on a feature branch, merge it into `main` and push `origin main` right away — never leave finished updates stranded on a side branch).
- Keep [README.md](README.md), [GEMINI.md](GEMINI.md), and [.env.example](.env.example) synchronized with `app.py` and `core/`. Never modify anything under `C:\Users\ladou\Desktop\Finanças\`.
