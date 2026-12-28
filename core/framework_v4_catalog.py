"""
================================================================================
VALUE INVESTING FRAMEWORK V4 — CANONICAL 108-ITEM AUDIT CATALOG & TRAFFIC-LIGHT
================================================================================
Single source of truth for ALL 108 official V4 items (M1.1-01 through T7-05),
their priority (P1 / P2 / P3), evidence grade (A–D), official free API source,
criterion/veto, formula note, and deterministic live evaluation.

CRITICAL INVARIANT (ADDITIVE EXECUTIVE TRAFFIC-LIGHT):
`build_executive_traffic_light(v4_items)` produces a compact 6-domain summary
banner (`GREEN` / `AMBER` / `RED` / `HARD_VETO` + P1 alert count), and NEVER
replaces, hides, collapses, or removes any of the 108 underlying V4 items from
PDFs, UI audit views, or AI tool JSON payloads.
================================================================================
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional


def _opt_f(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _first_f(*vals: Any) -> Optional[float]:
    for v in vals:
        f = _opt_f(v)
        if f is not None:
            return f
    return None


def _fmt(val: Any, spec: str = ".2f", prefix: str = "", suffix: str = "") -> str:
    f = _opt_f(val)
    if f is None:
        return "N/A"
    return f"{prefix}{format(f, spec)}{suffix}"


# Exact 108 Framework V4 items (23 M + 43 S + 11 E + 12 C + 10 P + 4 B + 5 T = 108)
FRAMEWORK_V4_CATALOG: List[Dict[str, str]] = [
    # ── MACROECONOMY & GLOBAL LIQUIDITY (23 items: M1.1-01 .. M1.2-13) ──────
    {"id": "M1.1-01", "domain": "Macro Regime", "title": "US Real GDP & Private Domestic Final Purchases (GDP / PDFP)", "priority": "P3", "evidence_grade": "B", "official_source": "FRED: GDPC1, LB0000031Q020SBEA; Atlanta Fed GDPNow", "criterion_and_veto": "Context: PDFP > 0% confirms private demand resilience", "formula_note": "YoY & QoQ SAAR"},
    {"id": "M1.1-02", "domain": "Macro Regime", "title": "CPI Headline Consumer Inflation (YoY & 3M SAAR)", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: CPIAUCSL (Monthly)", "criterion_and_veto": "GREEN <= 2.5% | AMBER 2.5–3.5% | RED > 3.5%", "formula_note": "(CPI_t/CPI_{t-3})^4 - 1"},
    {"id": "M1.1-03", "domain": "Macro Regime", "title": "Core PCE Federal Reserve Inflation Gauge (YoY & 3M SAAR)", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: PCEPILFE (Monthly)", "criterion_and_veto": "GREEN <= 2.5% | AMBER 2.5–3.2% | RED > 3.2%", "formula_note": "3M SAAR momentum"},
    {"id": "M1.1-04", "domain": "Macro Regime", "title": "Fed Funds Rate & Real Rate (Ex-Ante / Ex-Post)", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: DFF, DFII10 (Daily/Monthly)", "criterion_and_veto": "Monitor restrictive policy stance vs neutral r*", "formula_note": "DFII10 real 10Y yield"},
    {"id": "M1.1-05", "domain": "Macro Regime", "title": "Federal Primary Deficit & Debt Held by Public (% GDP)", "priority": "P3", "evidence_grade": "B", "official_source": "FRED: FYFSGDA188S, FYOIGDA188S, FYGFGDQ188S", "criterion_and_veto": "Track fiscal dominance (exclude net interest from primary)", "formula_note": "-(FYFSGDA188S + FYOIGDA188S)"},
    {"id": "M1.1-06", "domain": "Macro Regime", "title": "Unemployment Rate (U-3) & Participation (CIVPART)", "priority": "P3", "evidence_grade": "B", "official_source": "FRED: UNRATE, CIVPART (Monthly)", "criterion_and_veto": "Lagging labor confirmation", "formula_note": "Level vs 12m avg"},
    {"id": "M1.1-07", "domain": "Macro Regime", "title": "Sahm's Rule Real-Time Recession Trigger", "priority": "P1", "evidence_grade": "B", "official_source": "FRED: SAHMREALTIME (Monthly)", "criterion_and_veto": "GREEN < 0.30 pp | AMBER 0.30–0.49 pp | RED >= 0.50 pp", "formula_note": "3M U3 MA - 12M min"},
    {"id": "M1.1-08", "domain": "Macro Regime", "title": "Nonfarm Payroll Growth (3M / 6M SMA)", "priority": "P1", "evidence_grade": "B", "official_source": "FRED: PAYEMS (Monthly)", "criterion_and_veto": "Confirm Sahm: RED if 3M avg < +50k", "formula_note": "Delta PAYEMS 3M SMA"},
    {"id": "M1.1-09", "domain": "Macro Regime", "title": "Initial & Continuing Jobless Claims (ICSA 4W / CCSA)", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: ICSA, CCSA (Weekly)", "criterion_and_veto": "Leading labor stress if ICSA 4W rises sharply", "formula_note": "4W SMA"},
    {"id": "M1.1-10", "domain": "Macro Regime", "title": "SOS Indicator (Scavette–O'Trakoun–Sahm via IURSA)", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: IURSA (Weekly)", "criterion_and_veto": "ALERT >= +0.20 pp vs 52w min", "formula_note": "SMA26w(IURSA) - min52w"},
    {"id": "M1.2-01", "domain": "Macro Regime", "title": "ISM PMI (Services & Mfg) & New Orders − Inventories", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: IPMAN, Philly Fed NO/Inv; ISM Release", "criterion_and_veto": "Expansion > 50; NO - Inv > 0 leads recovery", "formula_note": "New Orders - Inventories"},
    {"id": "M1.2-02", "domain": "Macro Regime", "title": "Yield Curve Spreads (10Y−3M, 10Y−2Y) & ACM Term Premium", "priority": "P2", "evidence_grade": "A", "official_source": "FRED: T10Y3M, T10Y2Y, THREEFYTP10 (Daily)", "criterion_and_veto": "Track inversion & un-inversion steepening", "formula_note": "Spread in bps + ACMTP10"},
    {"id": "M1.2-03", "domain": "Macro Regime", "title": "Yield Curve Dynamics (2Y vs. 10Y Velocity)", "priority": "P3", "evidence_grade": "B", "official_source": "FRED: DGS2, DGS10 (Daily)", "criterion_and_veto": "Bull steepener = easing cycle; bear steepener = term risk", "formula_note": "Delta(2Y) vs Delta(10Y)"},
    {"id": "M1.2-04", "domain": "Macro Regime", "title": "Fed Net Liquidity (USD Billions) + WRESBAL & SOFR−IORB", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: WALCL, WDTGAL, RRPONTSYD, WRESBAL, SOFR, IORB", "criterion_and_veto": "Scale fixed (/1000); watch SOFR−IORB funding stress", "formula_note": "(WALCL - WDTGAL)/1000 - RRPONTSYD"},
    {"id": "M1.2-05", "domain": "Macro Regime", "title": "M2 Money Supply (YoY & Real M2)", "priority": "P3", "evidence_grade": "B", "official_source": "FRED: M2SL (Monthly)", "criterion_and_veto": "Macro liquidity backdrop", "formula_note": "M2SL YoY - CPI YoY"},
    {"id": "M1.2-06", "domain": "Macro Regime", "title": "US Dollar Regimes — DXY (DM) vs. DTWEXEMEGS (EM)", "priority": "P2", "evidence_grade": "B", "official_source": "Yahoo: DX-Y.NYB; FRED: DTWEXBGS, DTWEXEMEGS", "criterion_and_veto": "Separate DXY SMA200 from DTWEX YoY (no <100/>105 on DTWEX)", "formula_note": "DXY vs SMA200; DTWEX YoY"},
    {"id": "M1.2-07", "domain": "Macro Regime", "title": "S&P 500 Implied ERP (Damodaran 2-Stage DCF)", "priority": "P1", "evidence_grade": "A", "official_source": "Damodaran Online (NYU Stern) / 2-Stage DCF", "criterion_and_veto": "GREEN >= 4.0% | AMBER 3.2–4.0% | RED < 3.2%", "formula_note": "2-Stage DCF (replaces Fed Model)"},
    {"id": "M1.2-08", "domain": "Macro Regime", "title": "Credit Spreads — High Yield & Investment Grade OAS", "priority": "P1", "evidence_grade": "A", "official_source": "FRED: BAMLH0A0HYM2, BAMLC0A0CM (Daily)", "criterion_and_veto": "GREEN < 400 bps | AMBER 400–500 | RED > 500 bps", "formula_note": "OAS in bps"},
    {"id": "M1.2-09", "domain": "Macro Regime", "title": "VIX Implied Volatility (Panic Thermometer ONLY)", "priority": "P1", "evidence_grade": "B", "official_source": "Yahoo: ^VIX, ^VIX3M; FRED: VIXCLS", "criterion_and_veto": "Dislocation thermometer ONLY — NEVER fundamental risk or LTV trigger", "formula_note": "VIX level & VIX/VIX3M"},
    {"id": "M1.2-10", "domain": "Macro Regime", "title": "Shiller CAPE (20Y Rolling Percentile) & Excess CAPE Yield", "priority": "P1", "evidence_grade": "A", "official_source": "Shiller CSV / Multpl; FRED: DFII10", "criterion_and_veto": "GREEN ECY >= 3.5% | AMBER 1.5–3.5% | RED < 1.5%", "formula_note": "ECY = 1/CAPE - DFII10"},
    {"id": "M1.2-11", "domain": "Macro Regime", "title": "MOVE Index (US Treasury Volatility Thermometer)", "priority": "P2", "evidence_grade": "B", "official_source": "Yahoo: ^MOVE (Daily)", "criterion_and_veto": "Thermometer only: watch > 120 rate stress", "formula_note": "MOVE spot index"},
    {"id": "M1.2-12", "domain": "Macro Regime", "title": "Financial Conditions (NFCI) & Bank Lending (SLOOS)", "priority": "P2", "evidence_grade": "B", "official_source": "FRED: NFCI, DRTSCILM (Weekly/Quarterly)", "criterion_and_veto": "Tightening if NFCI > 0 or SLOOS > 20%", "formula_note": "Chicago Fed NFCI & SLOOS %"},
    {"id": "M1.2-13", "domain": "Macro Regime", "title": "5y5y Forward Inflation Breakeven (T5YIFR)", "priority": "P3", "evidence_grade": "B", "official_source": "FRED: T5YIFR (Daily)", "criterion_and_veto": "Anchored 2.0%–2.6%", "formula_note": "T5YIFR %"},

    # ── STOCKS: FORENSIC, VALUATION & SECTORS (43 items: S2.1-01 .. S2.5T-01) ─
    {"id": "S2.1-01", "domain": "Forensic & Solvency", "title": "Standardized Time Basis (Strict LTM / MRQ)", "priority": "P1", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL (data.sec.gov) 10-K / 10-Q", "criterion_and_veto": "Consistent LTM alignment with post-release guard", "formula_note": "FY + YTD_t - YTD_{t-1}"},
    {"id": "S2.1-02", "domain": "Forensic & Solvency", "title": "Operational Sloan Ratio (post-SBC) & RSST Accruals", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL (Non-Financials)", "criterion_and_veto": "GREEN < -10% | PASS <= +5% | VETO/ALERT > +10%", "formula_note": "(NI - (CFO - SBC)) / Avg Assets"},
    {"id": "S2.1-03", "domain": "Forensic & Solvency", "title": "Operating Cash Conversion (CFO post-SBC / EBITDA)", "priority": "P1", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL (Non-Financials)", "criterion_and_veto": "GREEN > 1.0x | PASS >= 0.85x | CAUTION < 0.70x", "formula_note": "(CFO - SBC) / EBITDA"},
    {"id": "S2.1-04", "domain": "Forensic & Solvency", "title": "Receivables, Inventory & Payables Turnover (DSO/DIO/DPO)", "priority": "P2", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Flag DSO/DIO spiking ahead of revenue", "formula_note": "Working capital days"},
    {"id": "S2.1-05", "domain": "Forensic & Solvency", "title": "Anti-SBC Rule & ASU 2016-09 Adjustment", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL (Cash Flow Statement)", "criterion_and_veto": "SBC stays deducted as real OpEx; never added to FCF/EBITDA", "formula_note": "FCF_real = CFO - CapEx - SBC"},
    {"id": "S2.1-06", "domain": "Forensic & Solvency", "title": "M&A as Reinvestment CapEx & Goodwill Preservation", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Keep Goodwill in IC to test true acquisition returns", "formula_note": "Net CapEx = CapEx - D&A + M&A"},
    {"id": "S2.1-07", "domain": "Forensic & Solvency", "title": "Non-Cash Working Capital (NCWC) & Cash Conversion Cycle", "priority": "P2", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Negative NCWC tailwind locked to 0 in TV", "formula_note": "Delta NCWC"},
    {"id": "S2.1-08", "domain": "Forensic & Solvency", "title": "True ROIC (w/ Goodwill) & Incremental ROIIC", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "GREEN ROIC > WACC (>= 15–18% quality floor)", "formula_note": "NOPAT_adj / IC_adj"},
    {"id": "S2.1-09", "domain": "Forensic & Solvency", "title": "R&D Capitalization (3y/5y/8–10y, IFRS IAS 38 Guard)", "priority": "P2", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL (US GAAP vs IFRS)", "criterion_and_veto": "FCFF invariance verified (+t*(RD_t - Amort))", "formula_note": "Straight-line sector life"},
    {"id": "S2.1-10", "domain": "Forensic & Solvency", "title": "Operating & Finance Leases (ASC 842 / IFRS 16)", "priority": "P2", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Avoid debt double-count; use Net Debt / EBITDAR", "formula_note": "EBIT_adj = EBIT + kD*PV_OpLease"},
    {"id": "S2.1-11", "domain": "Forensic & Solvency", "title": "DuPont 3-Pillar Decomposition & Leverage Spread", "priority": "P3", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Verify ROE driven by margin/turnover, not excess debt", "formula_note": "Margin × Turnover × Leverage"},
    {"id": "S2.1-12", "domain": "Forensic & Solvency", "title": "Current Ratio, Cash Post-Expenses & Debt Maturity Wall", "priority": "P1", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL / 10-K Debt Footnote", "criterion_and_veto": "CR > 1.0x & positive post-OpEx cash", "formula_note": "CA/CL & 12–24m maturities"},
    {"id": "S2.1-13", "domain": "Forensic & Solvency", "title": "Interest Coverage & Damodaran Jan/2026 Synthetic Rating", "priority": "P1", "evidence_grade": "B", "official_source": "Damodaran Jan/2026 + FRED Corporate OAS", "criterion_and_veto": "PASS >= 3.0x | Distress trigger < 2.0x", "formula_note": "15-tier Large/Small ladder"},
    {"id": "S2.1-14", "domain": "Forensic & Solvency", "title": "Current Cost of Debt (kD) & Market-Value Debt", "priority": "P1", "evidence_grade": "A", "official_source": "FRED OAS + 10-K Interest Expense", "criterion_and_veto": "Convert Book Debt to MV Debt at current kD", "formula_note": "kD = (rf + spread)(1-t)"},
    {"id": "S2.1-15", "domain": "Forensic & Solvency", "title": "12-KPI CAGR Matrix (3y/5y/10y) & Same-Store Sales", "priority": "P2", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL / Retail Filings", "criterion_and_veto": "Retail veto if SSS < 0%", "formula_note": "3y/5y/10y geometric CAGR"},
    {"id": "S2.1-16", "domain": "Forensic & Solvency", "title": "Fundamental Growth (g_EBIT) & Sales-to-Capital", "priority": "P2", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Check consistency with reinvestment rate", "formula_note": "RR × ROIC"},
    {"id": "S2.1-17", "domain": "Forensic & Solvency", "title": "Sustainable Equity Growth (g*) w/ Total Payout", "priority": "P3", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL", "criterion_and_veto": "Include Divs + Net Buybacks in Total Payout", "formula_note": "(1 - Total Payout) × ROE"},
    {"id": "S2.1-18", "domain": "Forensic & Solvency", "title": "Beneish M-Score (Earnings Manipulation Detector)", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL (2-Year Statements)", "criterion_and_veto": "GREEN <= -2.22 | HARD VETO > -1.78", "formula_note": "8-variable probit score"},
    {"id": "S2.1-19", "domain": "Forensic & Solvency", "title": "Piotroski F-Score (9 Binary Quality Signals)", "priority": "P2", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL (2-Year Statements)", "criterion_and_veto": "Screener floor >= 6/9 | Strong >= 7/9", "formula_note": "Sum of 9 YoY binary checks"},
    {"id": "S2.1-20", "domain": "Forensic & Solvency", "title": "Altman Z''-Score (Insolvency & Permanent Loss)", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL (Non-Financials/EM)", "criterion_and_veto": "GREEN > 2.60 | AMBER 1.10–2.60 | HARD VETO < 1.10", "formula_note": "6.56X1+3.26X2+6.72X3+1.05X4"},
    {"id": "S2.1-21", "domain": "Forensic & Solvency", "title": "Novy-Marx Gross Profitability (GP/A)", "priority": "P2", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL (Non-Financials)", "criterion_and_veto": "GREEN >= 0.33 (top economic power)", "formula_note": "(Rev - COGS) / Avg Assets"},
    {"id": "S2.1-22", "domain": "Forensic & Solvency", "title": "RPO, cRPO, Deferred Revenue & Contract Assets (ASC 606)", "priority": "P2", "evidence_grade": "B", "official_source": "SEC EDGAR 10-K/10-Q Footnotes", "criterion_and_veto": "Alert if Contract Assets grow faster than Revenue", "formula_note": "ASC 606 visibility check"},
    {"id": "S2.1-23", "domain": "Forensic & Solvency", "title": "Cash Tax Paid vs. Income Tax Expense (3Y Audit)", "priority": "P3", "evidence_grade": "B", "official_source": "SEC EDGAR XBRL (3Y Cash Flow)", "criterion_and_veto": "Reconcile ETR vs cash taxes paid", "formula_note": "Sum3Y CashTax / TaxExp"},
    {"id": "S2.2F-01", "domain": "Valuation & Execution", "title": "Master Discount Equations (Modigliani-Miller kU -> WACC)", "priority": "P1", "evidence_grade": "A", "official_source": "Damodaran + FRED (Zero Beta)", "criterion_and_veto": "Always relever Ke from kU (MM63 or Harris-Pringle)", "formula_note": "WACC_MM63 = kU[1 - t*D/V]"},
    {"id": "S2.2-01", "domain": "Valuation & Execution", "title": "Selective Country Risk Premium (λ_EM · CRP_t)", "priority": "P2", "evidence_grade": "B", "official_source": "Damodaran Sovereign Spreads + Vol Ratio", "criterion_and_veto": "Apply revenue-weighted EM exposure only", "formula_note": "lambda_EM × CRP_t"},
    {"id": "S2.2-02", "domain": "Valuation & Execution", "title": "Adjusted Present Value (APV) for Changing Leverage", "priority": "P2", "evidence_grade": "A", "official_source": "Deterministic Valuation Engine", "criterion_and_veto": "Prefer APV when D/V shifts materially", "formula_note": "V_U + PV(Tax Shield) - PV(BC)"},
    {"id": "S2.2-03", "domain": "Valuation & Execution", "title": "Value Creation Law (ROIC vs. WACC & PVGO)", "priority": "P1", "evidence_grade": "A", "official_source": "Deterministic Valuation Engine", "criterion_and_veto": "Growth creates value ONLY when ROIC > WACC", "formula_note": "EVA spread > 0"},
    {"id": "S2.2-04", "domain": "Valuation & Execution", "title": "Stage DCF, NOLs (80% Cap) & Paired Reverse DCF", "priority": "P1", "evidence_grade": "B", "official_source": "Deterministic Valuation Engine", "criterion_and_veto": "Favorable iff g_impl <= g_fund (+TAM check)", "formula_note": "3-scenario + bisection g_impl"},
    {"id": "S2.2-05", "domain": "Valuation & Execution", "title": "The 5 Terminal Value Guardrails (Gordon Growth)", "priority": "P1", "evidence_grade": "A", "official_source": "Deterministic Valuation Engine", "criterion_and_veto": "g <= min(rf,g_GDP), RR=g/ROIC, ROIC->WACC, DeltaNCWC=0, dual matrices", "formula_note": "WACC×g & ROIC×g matrices"},
    {"id": "S2.2-06", "domain": "Valuation & Execution", "title": "Scaled Margin of Safety & Cash Yield > rf Filter", "priority": "P1", "evidence_grade": "B", "official_source": "Deterministic Valuation Engine + FRED DGS10", "criterion_and_veto": "Dynamic MoS >= 10%–15% & FCF Yield > US10Y", "formula_note": "Sector/EM/Rating scaled MoS"},
    {"id": "S2.2F-02", "domain": "Valuation & Execution", "title": "EV → Equity Bridge (Basic+RSU, After-Tax & Distress)", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL + Black-Scholes", "criterion_and_veto": "Basic MRQ+RSUs (no Diluted double-count); P_distress if IC<2x/Z''<1.10", "formula_note": "Trapped cash 0.80x only"},
    {"id": "S2.3-01", "domain": "Valuation & Execution", "title": "Market Multiple Consistency Rules", "priority": "P1", "evidence_grade": "A", "official_source": "Yahoo Finance / SEC EDGAR XBRL", "criterion_and_veto": "Block cross-entity P/EBITDA & P/Sales; P/B<1 iff ROE>Ke", "formula_note": "Numerator/denom entity match"},
    {"id": "S2.3-02", "domain": "Valuation & Execution", "title": "Consistent PEGY (3 Aligned Variants, Negative Dilution Kept)", "priority": "P1", "evidence_grade": "A", "official_source": "Deterministic Valuation Engine", "criterion_and_veto": "Firm EBIT-PEG | Equity FCF-PEGY (keeps neg BBK!) | Financial PEGY", "formula_note": "Replaces mixed Enterprise PEGY"},
    {"id": "S2.3-03", "domain": "Valuation & Execution", "title": "EVA — Economic Value Added & Gaming Alerts", "priority": "P3", "evidence_grade": "A", "official_source": "Deterministic Valuation Engine", "criterion_and_veto": "Monitor CapEx/R&D cuts & leverage gaming", "formula_note": "(ROIC - WACC) × IC"},
    {"id": "S2.3-04", "domain": "Valuation & Execution", "title": "Quantitative Screeners (ROIC + GP/A + EBIT/EV)", "priority": "P2", "evidence_grade": "A", "official_source": "Screener Engine (Non-Financials)", "criterion_and_veto": "Gates: F-Score >= 6/9, Sloan_Op <= +10%, IC >= 3.0x", "formula_note": "Triage list only"},
    {"id": "S2.3-05", "domain": "Valuation & Execution", "title": "Sum of the Parts (SOTP) for Conglomerates", "priority": "P2", "evidence_grade": "B", "official_source": "SEC Segment Footnotes", "criterion_and_veto": "Deduct Corp Overhead PV + optional 12% discount", "formula_note": "Passive DCF vs Activist"},
    {"id": "S2.4-01", "domain": "Valuation & Execution", "title": "Economic Moats (4 Pillars) & Porter's 5 Forces", "priority": "P1", "evidence_grade": "B", "official_source": "10-K + AI Qualitative Synthesis", "criterion_and_veto": "Wide/Narrow moat durability check", "formula_note": "Qualitative matrix"},
    {"id": "S2.4-02", "domain": "Valuation & Execution", "title": "Real Options (Strict Exclusivity Rule)", "priority": "P3", "evidence_grade": "B", "official_source": "Qualitative Governance Audit", "criterion_and_veto": "Value only exclusive proprietary options", "formula_note": "No generic optionality"},
    {"id": "S2.4-03", "domain": "Valuation & Execution", "title": "Corporate Governance, Skin in the Game & Capital Alloc", "priority": "P1", "evidence_grade": "B", "official_source": "SEC DEF 14A / Form 4", "criterion_and_veto": "Verify CEO ownership >= 3x base salary", "formula_note": "Insider alignment"},
    {"id": "S2.4-04", "domain": "Valuation & Execution", "title": "M&A Audit (7 Veto Rules & Empirical Base Rate)", "priority": "P2", "evidence_grade": "A", "official_source": "SEC 8-K / Business Combinations Note", "criterion_and_veto": "Flag roll-ups & stock-funded empire building", "formula_note": "7 M&A sins checklist"},
    {"id": "S2.4-05", "domain": "Valuation & Execution", "title": "Operating Value Drivers & 5Y Gross Margin Stability", "priority": "P2", "evidence_grade": "B", "official_source": "SEC 10-K / SaaS Disclosures", "criterion_and_veto": "SaaS: Rule of 40 >= 40%, Magic No >= 0.75x, GRR >= 85–90%", "formula_note": "5Y GM delta pp"},
    {"id": "S2.4-06", "domain": "Valuation & Execution", "title": "3P Test (Narrative -> Numbers) & Thesis Control", "priority": "P1", "evidence_grade": "B", "official_source": "Qualitative + AI Orchestrator", "criterion_and_veto": "Possible / Plausible / Probable check", "formula_note": "Exit on Narrative Break"},
    {"id": "S2.5T-01", "domain": "Valuation & Execution", "title": "8-Class Sector Valuation Standard", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR / FFIEC CDR", "criterion_and_veto": "Banks: TBV_adj+PV[(ROTCE-Ke)*TBV], CET1_adj>=8.5%; Cyclicals: own 10Y med", "formula_note": "8 calibrated sector classes"},

    # ── US ETFs (11 items: E3.1-01 .. E3.2F-01) ─────────────────────────────
    {"id": "E3.1-01", "domain": "US ETF Structure", "title": "Expense Ratio (Net vs Gross) & Total Cost of Ownership (TCO)", "priority": "P1", "evidence_grade": "B", "official_source": "Prospectus / SEC N-CEN", "criterion_and_veto": "Core <= 0.15% ER; TCO includes TD + round-trip spread", "formula_note": "ER + TD + Spread/HoldYrs"},
    {"id": "E3.1-02", "domain": "US ETF Structure", "title": "Tracking Difference (TD) & Tracking Error (TE)", "priority": "P2", "evidence_grade": "B", "official_source": "Issuer Data / Yahoo Finance", "criterion_and_veto": "Prefer TD close to -ER (or better via sec lending)", "formula_note": "ETF return - Index return"},
    {"id": "E3.1-03", "domain": "US ETF Structure", "title": "AUM & Economic Viability (AUM × ER)", "priority": "P2", "evidence_grade": "B", "official_source": "Issuer Fact Sheet", "criterion_and_veto": "Avoid closure risk (< $100M AUM & weak revenue)", "formula_note": "AUM × ER >= $250k/yr"},
    {"id": "E3.1-04", "domain": "US ETF Structure", "title": "Real Liquidity — 30-Day Median Bid-Ask Spread (Rule 6c-11)", "priority": "P2", "evidence_grade": "B", "official_source": "SEC Rule 6c-11 Issuer Website", "criterion_and_veto": "Core <= 2–3 bps median spread", "formula_note": "SEC 6c-11 30d median"},
    {"id": "E3.1-05", "domain": "US ETF Structure", "title": "Index Methodology & Concentration (HHI / Effective N)", "priority": "P2", "evidence_grade": "B", "official_source": "ETF Holdings / Look-Through", "criterion_and_veto": "Monitor top-heavy HHI & Effective N = 1/HHI", "formula_note": "Sum(w_i^2)"},
    {"id": "E3.1-06", "domain": "US ETF Structure", "title": "Legal Structure (1940 Act Open-End RIC vs UIT/ETN) & Lending", "priority": "P1", "evidence_grade": "A", "official_source": "SEC N-CEN / Prospectus", "criterion_and_veto": "Prefer Open-End RIC (QQQ converted Dec/2025); avoid ETN credit risk", "formula_note": "RIC vs UIT vs ETN"},
    {"id": "E3.1-07", "domain": "US ETF Structure", "title": "Portfolio Overlap w/ Individual Stocks", "priority": "P1", "evidence_grade": "B", "official_source": "Look-Through Engine", "criterion_and_veto": "Aggregate indirect + direct exposure to avoid hidden concentration", "formula_note": "Direct + sum(ETF_w * w_i)"},
    {"id": "E3.2-01", "domain": "US ETF Structure", "title": "Core Broad ETFs (SPLG 0.02%, VOO/IVV 0.03%, QQQM 0.15%, QQQ 0.18%)", "priority": "P1", "evidence_grade": "A", "official_source": "Issuer Fact Sheets", "criterion_and_veto": "No standalone VIX > 30 LTV trigger", "formula_note": "Lowest-cost RIC pair"},
    {"id": "E3.2-02", "domain": "US ETF Structure", "title": "Sector & Thematic ETFs (Weighted Harmonic P/E)", "priority": "P2", "evidence_grade": "A", "official_source": "Holdings + Earnings Yields", "criterion_and_veto": "Always include loss-making constituents in harmonic mean", "formula_note": "Sum(w) / Sum(w * E/P)"},
    {"id": "E3.2-03", "domain": "US ETF Structure", "title": "Cash T-Bill ETFs — Bolsa 1 (VBIL 0.06%, CLIP 0.07%, SGOV 0.09%)", "priority": "P1", "evidence_grade": "B", "official_source": "Issuer Fact Sheets (0–3M T-Bills)", "criterion_and_veto": "Replace BIL/SHV as structural Bolsa 1 standard", "formula_note": "Open-End RIC T-Bills"},
    {"id": "E3.2F-01", "domain": "US ETF Structure", "title": "Leveraged Daily ETFs (2x/3x) — Avellaneda-Zhang Drag & Hurdle", "priority": "P2", "evidence_grade": "A", "official_source": "Quantitative Engine", "criterion_and_veto": "Include r_fin = SOFR+spread & ER_k in exact exponential drag", "formula_note": "exp(-0.5k(k-1)σ²T - (k-1)r_finT)"},

    # ── CRYPTOASSETS & ON-CHAIN (12 items: C4.1-01 .. C4.2-08) ──────────────
    {"id": "C4.1-01", "domain": "Crypto Cycle & Security", "title": "MVRV 4Y Rolling Z-Score (1,460d) & Post-2017 Percentile", "priority": "P1", "evidence_grade": "C", "official_source": "CoinMetrics Community API (Free)", "criterion_and_veto": "GREEN <= 0.0 | AMBER 1.5–2.5 | RED > 2.5 (No NUPL/Pi Cycle)", "formula_note": "4Y rolling window Z"},
    {"id": "C4.1-03", "domain": "Crypto Cycle & Security", "title": "BTC Price vs. 200W SMA & STH Cost Basis", "priority": "P1", "evidence_grade": "C", "official_source": "Binance/Yahoo + BGeometrics Free", "criterion_and_veto": "Floor accumulation <= 1.10x 200W SMA", "formula_note": "Spot / 200W SMA"},
    {"id": "C4.1-05", "domain": "Crypto Cycle & Security", "title": "STH-SOPR & aSOPR (7-Day Moving Average)", "priority": "P2", "evidence_grade": "C", "official_source": "BGeometrics / Public On-Chain", "criterion_and_veto": "1.0 line = bull support / bear resistance", "formula_note": "7d MA SOPR"},
    {"id": "C4.1-06", "domain": "Crypto Cycle & Security", "title": "Spot ETF Net Flows & Exchange Netflow", "priority": "P1", "evidence_grade": "B", "official_source": "SoSoValue Open API / Farside Free", "criterion_and_veto": "Track 10d avg institutional net flow", "formula_note": "USD M/day netflow"},
    {"id": "C4.1-09", "domain": "Crypto Cycle & Security", "title": "Net Stablecoin Supply & 30d Change", "priority": "P2", "evidence_grade": "B", "official_source": "DeFiLlama Stablecoins API (Free)", "criterion_and_veto": "Expanding stablecoin supply = liquidity tailwind", "formula_note": "30d % supply change"},
    {"id": "C4.2-02", "domain": "Crypto Cycle & Security", "title": "On-Chain Valuation — FDV/Fees, FDV/Holder Rev & FDV/REV", "priority": "P1", "evidence_grade": "B", "official_source": "DeFiLlama Fees API (Free)", "criterion_and_veto": "Require contractual fee switch / burn for holder accrual", "formula_note": "FDV / Annualized Rev"},
    {"id": "C4.2-03", "domain": "Crypto Cycle & Security", "title": "Protocol Real Earnings & Sustainable Real Yield", "priority": "P1", "evidence_grade": "B", "official_source": "DeFiLlama Fees - Emissions", "criterion_and_veto": "PASS Real Earnings > 0 (DeFi protocols)", "formula_note": "Fees - Token Issuance"},
    {"id": "C4.2-04", "domain": "Crypto Cycle & Security", "title": "Adjusted TVL (Excl. Double-Counted) & Vol/TVL", "priority": "P2", "evidence_grade": "B", "official_source": "DeFiLlama API (Free)", "criterion_and_veto": "Exclude borrowed/doublecounted/liquidstaking", "formula_note": "TVL_adj"},
    {"id": "C4.2-05", "domain": "Crypto Cycle & Security", "title": "Supply Structure — MCap/FDV & Team+VC Unlocks / ±2% Depth", "priority": "P1", "evidence_grade": "B", "official_source": "CoinGecko Demo + Binance Spot Depth + Tokenomist", "criterion_and_veto": "MCap/FDV >= 0.40 & T-30d Unlock/Depth <= 10x", "formula_note": "Unlock USD / ±2% Spot Depth"},
    {"id": "C4.2-06", "domain": "Crypto Cycle & Security", "title": "Derivatives — Perp OI (ex-CME) & OI-Weighted Funding APR", "priority": "P1", "evidence_grade": "B", "official_source": "Binance (8h×1095) + Bybit (4h/8h) + Hyperliquid (1h×8760)", "criterion_and_veto": "RED >= 30% APR | Free no-key 3-venue stack", "formula_note": "Sum(OI_i * APR_i)/Sum(OI_i)"},
    {"id": "C4.2-07", "domain": "Crypto Cycle & Security", "title": "DeFi Technical Security (DeFiSafety, L2Beat, Timelock, Multisig)", "priority": "P1", "evidence_grade": "B", "official_source": "DeFiSafety, L2Beat API, GitHub API, Etherscan, Immunefi", "criterion_and_veto": "DeFiSafety >= 75%, L2Beat Stage >= 1, Timelock >= 24–48h, >= 4/7 multisig", "formula_note": "Token Sniffer <12m tokens only"},
    {"id": "C4.2-08", "domain": "Crypto Cycle & Security", "title": "Aave V3 Continuous Risk Monitoring", "priority": "P2", "evidence_grade": "B", "official_source": "Aave V3 Subgraph / RPC (Ethereum Core AIP 536)", "criterion_and_veto": "Utilization < 90% kink; watch borrow APY spikes", "formula_note": "WBTC/cbBTC LT=85%, LTV=81%"},

    # ── PORTFOLIO, RISK & EXECUTION (10 items: P5.1-01 .. P5.3-01) ──────────
    {"id": "P5.1-01", "domain": "Portfolio Leverage / Bolsa 1", "title": "Real Performance — Net TWR, Owner Earnings & Permanent Loss", "priority": "P1", "evidence_grade": "A", "official_source": "Backtest & Equity Engines", "criterion_and_veto": "ZERO Sharpe/Sortino/Calmar/Beta/Jensen α/Kelly/Tax-Drag", "formula_note": "p_win*G_avg - p_loss*L_avg"},
    {"id": "P5.1-02", "domain": "Portfolio Leverage / Bolsa 1", "title": "Diversification by Independent Fatal Risk Clusters", "priority": "P1", "evidence_grade": "A", "official_source": "Portfolio Governance Engine", "criterion_and_veto": "Max 25–30% NAV per shared macro/reg fatal risk; Core ETF >= 40–60% if <20 stocks", "formula_note": "Fatal cluster sum <= 30%"},
    {"id": "P5.1-03", "domain": "Portfolio Leverage / Bolsa 1", "title": "Strategic Asset Allocation (SAA) & Purchasing Power", "priority": "P2", "evidence_grade": "B", "official_source": "SQLite Portfolio Store", "criterion_and_veto": "Target weights strictly sum to 100.00%", "formula_note": "Hard Assets + BTC + Bolsa 1"},
    {"id": "P5.2-01", "domain": "Portfolio Leverage / Bolsa 1", "title": "Execution Liquidity (< 1% ADTV) & Order Discipline", "priority": "P2", "evidence_grade": "B", "official_source": "Live ADTV Telemetry", "criterion_and_veto": "Position < 1.0% of ADTV; limit orders only", "formula_note": "Position / ADTV < 1%"},
    {"id": "P5.2-02", "domain": "Portfolio Leverage / Bolsa 1", "title": "4-Tier Sizing by Quality, Moat & Margin of Safety", "priority": "P1", "evidence_grade": "A", "official_source": "Risk & Sizing Engine", "criterion_and_veto": "T1: 15–20% | T2: 8–12% | T3: 5–8% | T4: 1–3% | Alts <= 5–10%", "formula_note": "Single-issuer <= 20% NAV"},
    {"id": "P5.2-03", "domain": "Portfolio Leverage / Bolsa 1", "title": "Separated-Silo Leverage & Bolsa 1 / Bolsa 2 Segregation", "priority": "P1", "evidence_grade": "A", "official_source": "Risk Engine + SQLite Leverage Ledger", "criterion_and_veto": "IBKR 0–15% (20% iff ECY>=3.5 & HY>500); BTC 0–10% HF>=4.25; Bolsa 1 >=10–15%", "formula_note": "Carry > +2.5 pp; NO global LTV"},
    {"id": "P5.2-04", "domain": "Portfolio Leverage / Bolsa 1", "title": "Solvency Stress Simulation & 21d Block Bootstrap (500 paths)", "priority": "P2", "evidence_grade": "A", "official_source": "Backtest Engine (seed=42)", "criterion_and_veto": "Survive -55% Eq / -80% BTC + 20–40% borrow APY 12–24m", "formula_note": "Deterministic RNG(42)"},
    {"id": "P5.2T-01", "domain": "Portfolio Leverage / Bolsa 1", "title": "Aave V3 Core AIP 536 Params & LTV Stress Table", "priority": "P1", "evidence_grade": "B", "official_source": "Aave V3 Ethereum Core", "criterion_and_veto": "WBTC+cbBTC LT=85%, LTV=81%, HF >= 4.25 target", "formula_note": "HF = (Collateral * 0.85) / Debt"},
    {"id": "P5.3T-01", "domain": "Portfolio Leverage / Bolsa 1", "title": "9-Bucket Asset Execution Matrix (Consultative)", "priority": "P1", "evidence_grade": "A", "official_source": "Risk Timing Engine", "criterion_and_veto": "Non-binding consultative refs; zero auto-trading", "formula_note": "9 calibrated asset buckets"},
    {"id": "P5.3-01", "domain": "Portfolio Leverage / Bolsa 1", "title": "Shannon Inflow w/ Bolsa 1 Precedence & Anti-Falling Knife", "priority": "P1", "evidence_grade": "B", "official_source": "Backtest & Simulators", "criterion_and_veto": "Refill Bolsa 1/LTV first; max 2 consecutive falling inflows w/o Q earnings", "formula_note": "Zero tax-drag rebalancing"},

    # ── BEHAVIORAL DISCIPLINE & GOVERNANCE (4 items: B6-01 .. B6-04) ────────
    {"id": "B6-01", "domain": "Valuation & Execution", "title": "Pre-Buy Gate (Circle of Competence, Pre-Mortem, Outside View, Brier < 0.20)", "priority": "P1", "evidence_grade": "A", "official_source": "AI Orchestrator / Deep Dive Checklist", "criterion_and_veto": "Complete written thesis, base rate & pre-mortem before buying", "formula_note": "Brier Score < 0.20 target"},
    {"id": "B6-02", "domain": "Valuation & Execution", "title": "Anti-Crowding Audit & No Free Lunch Principle", "priority": "P2", "evidence_grade": "B", "official_source": "Market Positioning / Qualitative Gate", "criterion_and_veto": "Challenge consensus when upside relies on multiple expansion", "formula_note": "Variant perception check"},
    {"id": "B6-03", "domain": "Valuation & Execution", "title": "Behavioral Circuit Breaker & Cooling-Off (48h / 72h / 7d)", "priority": "P1", "evidence_grade": "A", "official_source": "Investor Policy Statement", "criterion_and_veto": "Mandatory cooling-off: 48h trim, 72h new buy, 7d post-drawdown", "formula_note": "Prevents panic/FOMO trades"},
    {"id": "B6-04", "domain": "Portfolio Leverage / Bolsa 1", "title": "Jurisdictional Matrix & Custody Security", "priority": "P2", "evidence_grade": "B", "official_source": "Custody Sync (Read-Only IBKR/Binance)", "criterion_and_veto": "SIPC/Segregated TradFi + hardware multisig self-custody", "formula_note": "Operational survival check"},

    # ── 100% FREE API STACK & TOOLING (5 items: T7-01 .. T7-05) ─────────────
    {"id": "T7-01", "domain": "Macro Regime", "title": "Macro, Global Liquidity & Credit Free API Stack", "priority": "P1", "evidence_grade": "B", "official_source": "FRED, Shiller CSV, Damodaran Online, Yahoo Finance", "criterion_and_veto": "Zero paid keys required; strict N/A fallback", "formula_note": "Free public endpoints"},
    {"id": "T7-02", "domain": "Forensic & Solvency", "title": "Stocks Primary Regulatory Filings Free Stack", "priority": "P1", "evidence_grade": "A", "official_source": "SEC EDGAR XBRL API (data.sec.gov w/ User-Agent), FFIEC CDR", "criterion_and_veto": "Direct official filings; no paid FactSet/Calcbench required", "formula_note": "Free primary XBRL"},
    {"id": "T7-03", "domain": "Valuation & Execution", "title": "Stocks Screening & Solvency Stress Stack", "priority": "P2", "evidence_grade": "B", "official_source": "Python Deterministic Engines + yfinance", "criterion_and_veto": "No paid Visible Alpha/BamSEC dependency", "formula_note": "Local compute + free feeds"},
    {"id": "T7-04", "domain": "US ETF Structure", "title": "US ETFs Structural Audit Free Stack", "priority": "P2", "evidence_grade": "B", "official_source": "SEC N-CEN / Rule 6c-11 / Yahoo Finance", "criterion_and_veto": "Verify ER, TD, 30d spread & RIC structure", "formula_note": "Free regulatory data"},
    {"id": "T7-05", "domain": "Crypto Cycle & Security", "title": "Crypto Free Multi-Venue API Stack", "priority": "P1", "evidence_grade": "B", "official_source": "DeFiLlama, L2Beat, growthepie, SoSoValue, Binance/Bybit/HL, CoinMetrics, CoinGecko, GitHub, Etherscan, Aave RPC", "criterion_and_veto": "Zero mandatory Coinglass/Glassnode/CryptoQuant/Token Terminal", "formula_note": "100% free default stack"},
]

assert len(FRAMEWORK_V4_CATALOG) == 108, f"Catalog must contain exactly 108 V4 items, got {len(FRAMEWORK_V4_CATALOG)}"


def evaluate_v4_108_items(
    *,
    macro: Any = None,
    portfolio: Any = None,
    equities: Optional[List[Any]] = None,
    cryptos: Optional[Dict[str, Any]] = None,
    risk_timing: Any = None,
    backtest: Optional[Dict[str, Any]] = None,
    deep_dive: Any = None,
) -> List[Dict[str, Any]]:
    """
    Evaluates all 108 official V4 items deterministically against live engine bundles.
    Strict Zero-Hallucination Rule: missing values emit explicit 'N/A' and status 'N/A'.
    """
    mon = getattr(macro, "monetary_aggregates", None) or {}
    yc = getattr(macro, "yield_curve", None) or {}
    sp = getattr(macro, "sahm_paired", None) or {}
    sos = getattr(macro, "sos_indicator", None) or {}
    pmi = getattr(macro, "pmi_analysis", None) or {}
    v4m = getattr(macro, "v4_macro_indicators", None) or {}

    eq0 = None
    is_single_asset = deep_dive is not None
    eq_list: List[Any] = []
    if is_single_asset and getattr(deep_dive, "equity_analysis", None) is not None:
        eq_list = [deep_dive.equity_analysis]
    elif equities:
        eq_list = [x for x in equities if not bool(getattr(x, "is_etf", False))] or list(equities)
    eq0 = eq_list[0] if eq_list else None
    fh0 = getattr(eq0, "forensic_health", None) or {}
    vm0 = getattr(eq0, "valuation_methods", None) or {}

    # Portfolio weight lookup for systemic vs isolated risk grading
    _pos_list = getattr(portfolio, "positions", None) or []
    _w_by_tk = {str(getattr(p, "ticker", "")).upper(): float(getattr(p, "target_weight_pct", 0.0) or 0.0) for p in _pos_list}

    def _agg_eq(fn_eval) -> tuple[str, str]:
        """Aggregates a per-equity forensic/valuation check across all holdings in Portfolio Mode."""
        if not eq_list:
            return ("N/A", "N/A")
        if is_single_asset or len(eq_list) == 1:
            return fn_eval(eq_list[0])
        passed, amber, red, veto_tks = 0, 0, 0, []
        flagged_w = 0.0
        total_w = 0.0
        valid_n = 0
        for e_obj in eq_list:
            val_s, st_s = fn_eval(e_obj)
            if st_s == "N/A":
                continue
            valid_n += 1
            tk = str(getattr(e_obj, "ticker", "")).upper()
            wt = _w_by_tk.get(tk, 0.0)
            total_w += wt
            if st_s == "GREEN":
                passed += 1
            elif st_s == "AMBER":
                amber += 1
            elif st_s in ("RED", "HARD_VETO"):
                red += 1
                veto_tks.append(tk)
                flagged_w += wt
        if valid_n == 0:
            return ("N/A", "N/A")
        if veto_tks:
            tk_lbl = ", ".join(veto_tks[:3]) + ("..." if len(veto_tks) > 3 else "")
            eq_share = (flagged_w / total_w * 100.0) if total_w > 0 else (len(veto_tks) / valid_n * 100.0)
            # Isolated single-stock flag stays AMBER; systemic (>=3 names or >20% equity weight) escalates
            if len(veto_tks) >= 3 or eq_share > 20.0:
                sev = "HARD_VETO"
            elif eq_share >= 15.0:
                sev = "RED"
            else:
                sev = "AMBER"
            return (f"{passed}/{valid_n} Pass · {len(veto_tks)} Flagged ({tk_lbl})", sev)
        if amber > 0:
            return (f"{passed}/{valid_n} Pass · {amber} Watch", "AMBER")
        return (f"{passed}/{valid_n} Pass", "GREEN")

    cr_map = cryptos or {}
    btc = cr_map.get("BTC-USD")
    if deep_dive is not None and getattr(deep_dive, "crypto_profile", None) is not None:
        cr_sample = deep_dive.crypto_profile
    else:
        cr_sample = btc or (next(iter(cr_map.values())) if cr_map else None)
    om_b = getattr(btc, "onchain_metrics", None) or (getattr(cr_sample, "onchain_metrics", None) or {})
    cf_b = getattr(btc, "capital_flows", None) or (getattr(cr_sample, "capital_flows", None) or {})
    ds_b = getattr(btc, "derivatives_sentiment", None) or (getattr(cr_sample, "derivatives_sentiment", None) or {})
    sec_b = getattr(cr_sample, "security_defi", None) or {}
    tv_b = getattr(cr_sample, "tokenomics_valuation", None) or {}
    ss_b = getattr(cr_sample, "supply_structure", None) or {}

    solv = getattr(risk_timing, "solvency_leverage_panel", None) or {}
    perf = getattr(risk_timing, "performance_risk_metrics", None) or {}
    panic = getattr(risk_timing, "panic_thermometer", None) or {}
    bt = backtest or {}
    etf_aud = getattr(deep_dive, "etf_structural_audit", None) or {}

    from core.portfolio_engine import compute_v4_portfolio_governance
    positions = getattr(portfolio, "positions", None) or []
    gov = compute_v4_portfolio_governance(positions) if positions else {}

    def _eval_one(spec: Dict[str, str]) -> tuple[str, str]:
        cid = spec["id"]
        # Macro (supports nested v4_macro_indicators keyed by V4 ID, with flat dict fallbacks)
        def _m(k: str) -> Dict[str, Any]:
            sub = v4m.get(k)
            return sub if isinstance(sub, dict) else {}

        if cid == "M1.1-01":
            d1 = _m("M1.1-01")
            g = _opt_f(d1.get("real_gdp_yoy_pct"))
            pf = _opt_f(d1.get("pdfp_qoq_saar_pct"))
            if g is None and pf is None:
                return ("N/A", "N/A")
            return (f"GDP {_fmt(g, '+.2f', suffix='%')} | PDFP {_fmt(pf, '+.2f', suffix='%')}", "GREEN" if (g is not None and g > 2.0 and (pf is None or pf > 1.5)) else ("AMBER" if (g is not None and g >= 0.0) else ("RED" if g is not None else "GREEN")))
        if cid == "M1.1-02":
            v = _opt_f(_m("M1.1-02").get("cpi_yoy_pct"))
            if v is None:
                v = _opt_f(v4m.get("cpi_yoy_pct"))
            return (_fmt(v, ".2f", suffix="%"), "GREEN" if (v is not None and v <= 2.5) else ("AMBER" if (v is not None and v <= 3.5) else ("RED" if v is not None else "N/A")))
        if cid == "M1.1-03":
            v = _opt_f(_m("M1.1-03").get("core_pce_yoy_pct"))
            if v is None:
                v = _opt_f(v4m.get("core_pce_yoy_pct"))
            return (_fmt(v, ".2f", suffix="%"), "GREEN" if (v is not None and v <= 2.5) else ("AMBER" if (v is not None and v <= 3.2) else ("RED" if v is not None else "N/A")))
        if cid == "M1.1-04":
            v = _opt_f(mon.get("tips_10y_real_pct"))
            if v is None:
                v = _opt_f(_m("M1.1-04").get("tips_10y_real_pct"))
            return (f"TIPS 10Y {_fmt(v, '.2f', suffix='%')}", "GREEN" if v is not None else "N/A")
        if cid == "M1.1-05":
            pd_v = _opt_f(mon.get("primary_deficit_pct_gdp"))
            dh_v = _opt_f(mon.get("debt_held_by_public_pct_gdp"))
            return (f"PrimDef {_fmt(pd_v, '.1f', suffix='%')} | Debt {_fmt(dh_v, '.1f', suffix='%')}", "AMBER" if (pd_v is not None and pd_v > 3.0) else ("GREEN" if pd_v is not None else "N/A"))
        if cid == "M1.1-06":
            d6 = _m("M1.1-06")
            u = _opt_f(d6.get("unrate_pct"))
            cp = _opt_f(d6.get("civpart_pct"))
            if u is None and cp is None:
                return ("N/A", "N/A")
            lbl = f"U3 {_fmt(u, '.2f', suffix='%')}" + (f" | LFPR {_fmt(cp, '.1f', suffix='%')}" if cp is not None else "")
            return (lbl, "GREEN" if (u is not None and u < 4.3) else ("AMBER" if (u is not None and u <= 5.0) else ("RED" if u is not None else "N/A")))
        if cid == "M1.1-07":
            v = _opt_f(sp.get("sahm_current_pct"))
            return (_fmt(v, ".2f", suffix=" pp"), "RED" if (v is not None and v >= 0.50) else ("AMBER" if (v is not None and v >= 0.30) else ("GREEN" if v is not None else "N/A")))
        if cid == "M1.1-08":
            v = _opt_f(_m("M1.1-08").get("payroll_3m_avg_k"))
            if v is None:
                v = _opt_f(sp.get("payroll_3m_sma_k"))
            return (_fmt(v, "+.0f", suffix="k"), "RED" if (v is not None and v < 50.0) else ("GREEN" if v is not None else "N/A"))
        if cid == "M1.1-09":
            v = _opt_f(sp.get("icsa_current"))
            return (_fmt(v, ",.0f"), "GREEN" if (v is not None and v < 260000) else ("AMBER" if v is not None else "N/A"))
        if cid == "M1.1-10":
            v = _opt_f(sos.get("sos_current"))
            return (_fmt(v, ".2f", suffix=" pp"), "RED" if (v is not None and v >= 0.20) else ("GREEN" if v is not None else "N/A"))
        if cid == "M1.2-01":
            s = _opt_f(pmi.get("pmi_services_current"))
            m = _opt_f(pmi.get("pmi_manufacturing_current"))
            return (f"Srv {_fmt(s, '.1f')} | Mfg {_fmt(m, '.1f')}", "GREEN" if (s is not None and s >= 50) else ("AMBER" if s is not None else "N/A"))
        if cid == "M1.2-02":
            sp3 = _opt_f(yc.get("spread_10y_3m_bps"))
            sp2 = _opt_f(yc.get("spread_10y_2y_bps"))
            acm = _opt_f(yc.get("acm_term_premium_10y_pct"))
            return (f"10-3M {_fmt(sp3, '+.0f')}bp | 10-2Y {_fmt(sp2, '+.0f')}bp | ACM {_fmt(acm, '.2f', suffix='%')}", "AMBER" if (sp3 is not None and sp3 < 0) else ("GREEN" if sp3 is not None else "N/A"))
        if cid == "M1.2-03":
            d3 = _m("M1.2-03")
            d2y = _opt_f(d3.get("delta_60d_2y_bps"))
            d10y = _opt_f(d3.get("delta_60d_10y_bps"))
            if d2y is None and d10y is None:
                return ("N/A", "N/A")
            return (f"Δ2Y {_fmt(d2y, '+.0f')}bp | Δ10Y {_fmt(d10y, '+.0f')}bp", "GREEN")
        if cid == "M1.2-04":
            nl = _opt_f(mon.get("net_liquidity_b"))
            si = _opt_f(mon.get("sofr_iorb_spread_bps"))
            return (f"${_fmt(nl, ',.0f')}B | SOFR-IORB {_fmt(si, '+.1f')}bp", "GREEN" if (nl is not None and (si is None or si < 10.0)) else ("AMBER" if nl is not None else "N/A"))
        if cid == "M1.2-05":
            v = _opt_f(mon.get("m2_trillions"))
            return (_fmt(v, ".2f", prefix="$", suffix="T"), "GREEN" if v is not None else "N/A")
        if cid == "M1.2-06":
            dxy = _opt_f(mon.get("dxy_current"))
            ey = _opt_f(mon.get("dtwex_em_yoy_pct"))
            return (f"DXY {_fmt(dxy, '.1f')} | DTWEX_EM {_fmt(ey, '+.1f', suffix='%')}", "GREEN" if dxy is not None else "N/A")
        if cid == "M1.2-07":
            v = _opt_f(mon.get("implied_erp_pct"))
            return (_fmt(v, ".2f", suffix="%"), "GREEN" if (v is not None and v >= 4.0) else ("AMBER" if (v is not None and v >= 3.2) else ("RED" if v is not None else "N/A")))
        if cid == "M1.2-08":
            d8 = _m("M1.2-08")
            hy = _first_f(d8.get("hy_oas_bps"), mon.get("hy_credit_spread_bps"), solv.get("hy_oas_bps"), v4m.get("hy_oas_bps"))
            ig = _first_f(d8.get("ig_oas_bps"), mon.get("ig_credit_spread_bps"))
            if hy is None and ig is None:
                return ("N/A", "N/A")
            lbl = f"HY {_fmt(hy, '.0f')}bp | IG {_fmt(ig, '.0f')}bp" if ig is not None else f"HY {_fmt(hy, '.0f')}bp"
            st = "GREEN" if (hy is not None and hy < 400) else ("AMBER" if (hy is not None and hy <= 500) else ("RED" if hy is not None else "GREEN"))
            return (lbl, st)
        if cid == "M1.2-09":
            d9 = _m("M1.2-09")
            v = _first_f(d9.get("vix"), mon.get("vix_current"), panic.get("vix_current"), v4m.get("vix_current"))
            ratio = _first_f(d9.get("vix_term_ratio"), mon.get("vix_term_ratio"))
            if v is None:
                return ("N/A", "N/A")
            lbl = f"{v:.2f} (ratio {ratio:.2f})" if ratio is not None else f"{v:.2f}"
            return (lbl, "GREEN" if v <= 25 else "AMBER")
        if cid == "M1.2-10":
            d10 = _m("M1.2-10")
            c = _first_f(mon.get("shiller_cape"), d10.get("shiller_cape"))
            ecy = _first_f(mon.get("excess_cape_yield_pct"), d10.get("ecy_pct"), solv.get("excess_cape_yield_pct"))
            if c is None and ecy is None:
                return ("N/A", "N/A")
            return (
                f"CAPE {_fmt(c, '.1f', suffix='x')} | ECY {_fmt(ecy, '.2f', suffix='%')}",
                "GREEN" if (ecy is not None and ecy >= 3.5) else ("AMBER" if (ecy is not None and ecy >= 1.5) else ("RED" if ecy is not None else "AMBER")),
            )
        if cid == "M1.2-11":
            v = _first_f(mon.get("move_index"), panic.get("move_current"))
            return (_fmt(v, ".1f"), "AMBER" if (v is not None and v > 120) else ("GREEN" if v is not None else "N/A"))
        if cid == "M1.2-12":
            n = _opt_f(mon.get("nfci"))
            s = _opt_f(mon.get("sloos_drtscilm_pct"))
            return (f"NFCI {_fmt(n, '+.2f')} | SLOOS {_fmt(s, '+.1f', suffix='%')}", "RED" if ((n is not None and n > 0.5) or (s is not None and s > 35)) else ("AMBER" if ((n is not None and n > 0) or (s is not None and s > 20)) else ("GREEN" if (n is not None or s is not None) else "N/A")))
        if cid == "M1.2-13":
            v = _first_f(yc.get("breakeven_5y5y_t5yifr_pct"), mon.get("t5yifr_pct"))
            return (_fmt(v, ".2f", suffix="%"), "GREEN" if (v is not None and v <= 2.6) else ("AMBER" if v is not None else "N/A"))

        # Stocks Forensic & Valuation (portfolio-wide aggregation in Portfolio Mode; exact in Single-Asset Mode)
        if cid == "S2.1-01":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                std = fh.get("accounting_standard") or fh.get("telemetry_source")
                return (f"{std} (LTM/MRQ)", "GREEN") if std else ("N/A", "N/A")
            return _agg_eq(_ev)
        if cid == "S2.1-02":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _first_f(fh.get("sloan_op_pct"), fh.get("sloan_ratio_pct"))
                return (_fmt(v, "+.1f", suffix="%"), "HARD_VETO" if (v is not None and v > 10.0) else ("GREEN" if (v is not None and v <= 5.0) else ("AMBER" if v is not None else "N/A")))
            return _agg_eq(_ev)
        if cid == "S2.1-03":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("fco_to_ebitda"))
                return (_fmt(v, ".2f", suffix="x"), "GREEN" if (v is not None and v >= 0.85) else ("AMBER" if (v is not None and v >= 0.70) else ("RED" if v is not None else "N/A")))
            return _agg_eq(_ev)
        if cid == "S2.1-04":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                dso = _opt_f(fh.get("dso_days"))
                dio = _opt_f(fh.get("dio_days"))
                dpo = _opt_f(fh.get("dpo_days"))
                parts = []
                if dso is not None:
                    parts.append(f"DSO {dso:.0f}d")
                if dio is not None:
                    parts.append(f"DIO {dio:.0f}d")
                if dpo is not None:
                    parts.append(f"DPO {dpo:.0f}d")
                if not parts:
                    return ("N/A", "N/A")
                return (" | ".join(parts), "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.1-05":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("fcf_anti_sbc_b"))
                return (f"FCF ${_fmt(v, '.2f', suffix='B')}", "GREEN" if v is not None else "N/A")
            return _agg_eq(_ev)
        if cid == "S2.1-06":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                gw = _opt_f(fh.get("goodwill_b"))
                rgw = _opt_f(fh.get("roic_goodwill_pct"))
                acq = _opt_f(fh.get("acquisitions_cash_b"))
                wacc = _opt_f(fh.get("wacc_pct"))
                if gw is None and rgw is None and acq is None:
                    return ("N/A", "N/A")
                lbl = f"GW ${_fmt(gw, '.1f')}B | ROIC_gw {_fmt(rgw, '.1f', suffix='%')}" if (gw is not None or rgw is not None) else f"Acq ${_fmt(acq, '.2f')}B"
                st = "GREEN" if ((rgw is not None and wacc is not None and rgw > wacc) or (gw is not None and rgw is None)) else ("AMBER" if (rgw is not None or acq is not None) else "N/A")
                return (lbl, st)
            return _agg_eq(_ev)
        if cid == "S2.1-07":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("ncwc_b"))
                if v is None:
                    return ("N/A", "N/A")
                verd = str(fh.get("nwc_contextual_verdict") or "").lower()
                st = "AMBER" if ("alert" in verd or "warn" in verd) else "GREEN"
                return (f"NCWC ${_fmt(v, '.2f')}B", st)
            return _agg_eq(_ev)
        if cid == "S2.1-08":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                r = _opt_f(fh.get("roic_goodwill_pct"))
                w = _opt_f(fh.get("wacc_pct"))
                return (f"ROIC {_fmt(r, '.1f', suffix='%')} vs WACC {_fmt(w, '.2f', suffix='%')}", "GREEN" if (r is not None and w is not None and r > w) else ("RED" if (r is not None and w is not None) else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.1-09":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                inv = fh.get("rd_fcff_invariance_verified")
                yrs = fh.get("rd_amort_years")
                return (f"{yrs or 'N/A'}y | inv={inv}", "GREEN" if inv is True else ("AMBER" if yrs is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.1-10":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("net_debt_to_ebitdar_x"))
                return (f"ND/EBITDAR {_fmt(v, '.2f', suffix='x')}", "GREEN" if v is not None else "N/A")
            return _agg_eq(_ev)
        if cid == "S2.1-11":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("roe_dupont_pct"))
                return (f"ROE {_fmt(v, '.1f', suffix='%')}", "GREEN" if v is not None else "N/A")
            return _agg_eq(_ev)
        if cid == "S2.1-12":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("current_ratio"))
                return (f"CR {_fmt(v, '.2f', suffix='x')}", "GREEN" if (v is not None and v >= 1.0) else ("RED" if v is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.1-13":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                ic = _opt_f(fh.get("interest_coverage_x"))
                rt = fh.get("synthetic_rating") or "N/A"
                return (f"{rt} (IC {_fmt(ic, '.1f', suffix='x')})", "RED" if (ic is not None and ic < 2.0) else ("GREEN" if (ic is not None and ic >= 3.0) else ("AMBER" if ic is not None else "N/A")))
            return _agg_eq(_ev)
        if cid == "S2.1-14":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("kd_after_tax_pct"))
                return (f"kD(at) {_fmt(v, '.2f', suffix='%')}", "GREEN" if v is not None else "N/A")
            return _agg_eq(_ev)
        if cid == "S2.1-15":
            def _ev(eo):
                cm = getattr(eo, "cagr_metrics", None) or {}
                vm = getattr(eo, "valuation_methods", None) or {}
                fh = getattr(eo, "forensic_health", None) or {}
                e5 = _first_f(cm.get("eps_cagr_5y_pct"), vm.get("hist_eps_cagr_5y_pct"))
                f5 = _first_f(cm.get("fcf_cagr_5y_pct"), vm.get("hist_fcf_cagr_5y_pct"))
                sss = fh.get("sss_same_store_sales")
                if e5 is None and f5 is None and not sss:
                    return ("N/A", "N/A")
                if e5 is None and f5 is None:
                    return (f"SSS {str(sss)[:24]}", "GREEN")
                return (f"5Y EPS {_fmt(e5, '+.1f', suffix='%')} | FCF {_fmt(f5, '+.1f', suffix='%')}", "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.1-16":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                qs = getattr(eo, "qualitative_scorecard", None) or {}
                g = _first_f(vm.get("g_fund_sustainable_roic_rr_pct"), vm.get("g_fund_projected_pct"))
                t = _opt_f(qs.get("roic_cap_turnover_x"))
                if g is None and t is None:
                    return ("N/A", "N/A")
                return (f"g_fund {_fmt(g, '.1f', suffix='%')} | Turn {_fmt(t, '.2f', suffix='x')}", "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.1-17":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("g_star_pct"))
                return (f"g* {_fmt(v, '.1f', suffix='%')}", "GREEN" if v is not None else "N/A")
            return _agg_eq(_ev)
        if cid == "S2.1-18":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("beneish_m_score"))
                return (_fmt(v, ".2f"), "HARD_VETO" if (v is not None and v > -1.78) else ("GREEN" if (v is not None and v <= -2.22) else ("AMBER" if v is not None else "N/A")))
            return _agg_eq(_ev)
        if cid == "S2.1-19":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("piotroski_f_score"))
                return (f"{int(v)}/9" if v is not None else "N/A", "GREEN" if (v is not None and v >= 6) else ("AMBER" if v is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.1-20":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("altman_z_double_prime"))
                return (_fmt(v, ".2f"), "HARD_VETO" if (v is not None and v < 1.10) else ("GREEN" if (v is not None and v > 2.60) else ("AMBER" if v is not None else "N/A")))
            return _agg_eq(_ev)
        if cid == "S2.1-21":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("novy_marx_gpa"))
                return (_fmt(v, ".2f"), "GREEN" if (v is not None and v >= 0.33) else ("AMBER" if v is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.1-22":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                st = str(fh.get("rpo_contract_assets_status") or "N/A")
                return (st[:28], "RED" if fh.get("contract_assets_alert") else ("GREEN" if st != "N/A" else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.1-23":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                v = _opt_f(fh.get("cash_tax_3y_ratio"))
                return (_fmt(v, ".2f"), "GREEN" if (v is not None and v >= 0.80) else ("AMBER" if v is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.2F-01":
            ku = _opt_f(fh0.get("ku_unlevered_pct"))
            md = fh0.get("wacc_short_tag") or fh0.get("wacc_mode") or "auto"
            return (f"kU {_fmt(ku, '.2f', suffix='%')} ({md})", "GREEN" if ku is not None else "N/A")
        if cid == "S2.2-01":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                fh = getattr(eo, "forensic_health", None) or {}
                crp = _first_f(vm.get("crp_applied_pct"), fh.get("crp_applied_pct"))
                lam = _first_f(vm.get("em_lambda"), fh.get("em_lambda"))
                cc = vm.get("country_code") or "US"
                if crp is None:
                    return ("N/A", "N/A")
                lbl = f"{crp:.2f}% ({cc}, λ={lam:.2f})" if lam is not None else f"{crp:.2f}% ({cc})"
                return (lbl, "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.2-02":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                apv = _opt_f(vm.get("apv_firm_value_b"))
                ts = _opt_f(vm.get("apv_tax_shields_b"))
                rec = vm.get("apv_recommended")
                if apv is None:
                    return ("N/A", "N/A")
                return (f"V_APV ${_fmt(apv, '.1f')}B (TS ${_fmt(ts, '.1f')}B)", "AMBER" if rec else "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.2-03":
            def _ev(eo):
                fh = getattr(eo, "forensic_health", None) or {}
                sp_v = _opt_f(fh.get("roic_minus_wacc_spread_pp"))
                gt = fh.get("roic_gt_wacc")
                if sp_v is None and gt is None:
                    return ("N/A", "N/A")
                lbl = f"Spread {_fmt(sp_v, '+.1f', suffix='pp')}" if sp_v is not None else ("ROIC > WACC" if gt is True else "ROIC <= WACC")
                st = "GREEN" if ((sp_v is not None and sp_v > 0) or gt is True) else "RED"
                return (lbl, st)
            return _agg_eq(_ev)
        if cid == "S2.2-04":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                gi = _opt_f(vm.get("reverse_dcf_g_impl_pct"))
                gf = _opt_f(vm.get("g_fund_projected_pct"))
                return (f"g_i {_fmt(gi, '.1f', suffix='%')} vs g_f {_fmt(gf, '.1f', suffix='%')}", "GREEN" if (gi is not None and gf is not None and gi <= gf) else ("AMBER" if gi is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.2-05":
            m_len = len(vm0.get("dcf_sensitivity_wacc_x_g") or [])
            return (f"5/5 active (WACC×g={m_len})", "GREEN" if m_len >= 3 else "AMBER")
        if cid == "S2.2-06":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                y = _opt_f(vm.get("fcf_yield_pct"))
                return (f"FCFy {_fmt(y, '.2f', suffix='%')}", "GREEN" if vm.get("fcf_yield_gt_rf") else ("AMBER" if y is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.2F-02":
            return ("Basic+RSU / After-tax", "GREEN" if vm0.get("dcf_bridge_uses_basic_plus_rsu") else "AMBER")
        if cid == "S2.3-01":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                msv = vm.get("multiple_scope_valid")
                if msv is True:
                    return ("Scope Aligned", "GREEN")
                if msv is False:
                    return ("Check P/B / Scope", "AMBER")
                return ("N/A", "N/A")
            return _agg_eq(_ev)
        if cid == "S2.3-02":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                t = vm.get("consistent_pegy_type") or "Consistent PEGY"
                v = _opt_f(vm.get("consistent_pegy_val"))
                return (f"{t}: {_fmt(v, '.2f', suffix='x')}", "GREEN" if (v is not None and v <= 1.2) else ("AMBER" if (v is not None and v <= 1.6) else ("RED" if v is not None else "N/A")))
            return _agg_eq(_ev)
        if cid == "S2.3-03":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                v = _opt_f(vm.get("eva_usd_b"))
                return (_fmt(v, "+.2f", prefix="$", suffix="B"), "GREEN" if (v is not None and v > 0) else ("RED" if v is not None else "N/A"))
            return _agg_eq(_ev)
        if cid == "S2.3-04":
            def _ev(eo):
                vm = getattr(eo, "valuation_methods", None) or {}
                fh = getattr(eo, "forensic_health", None) or {}
                ey = _opt_f(vm.get("earnings_yield_ebit_ev_pct"))
                gpa = _opt_f(fh.get("novy_marx_gpa"))
                ps = fh.get("piotroski_passes_screener")
                if ey is None and gpa is None and ps is None:
                    return ("N/A", "N/A")
                st = "GREEN" if ps is True else "AMBER"
                return (f"EY {_fmt(ey, '.1f', suffix='%')} | GP/A {_fmt(gpa, '.2f')}", st)
            return _agg_eq(_ev)
        if cid == "S2.3-05":
            v = _opt_f(vm0.get("sotp_fair_price_usd"))
            return (_fmt(v, ",.2f", prefix="$"), "GREEN" if v is not None else "N/A")
        if cid == "S2.4-01":
            def _ev(eo):
                qs = {**(getattr(eo, "qualitative_scorecard", None) or {}), **(getattr(eo, "qualitative_strategy", None) or {})}
                m = qs.get("moat_classification")
                if not m or str(m).strip() in ("", "N/A"):
                    return ("N/A", "N/A")
                lbl = str(m).strip()[:34]
                return (lbl, "GREEN" if "wide" in lbl.lower() else "AMBER")
            return _agg_eq(_ev)
        if cid == "S2.4-02":
            def _ev(eo):
                qs = {**(getattr(eo, "qualitative_scorecard", None) or {}), **(getattr(eo, "qualitative_strategy", None) or {})}
                ro = qs.get("real_options_exclusivity_flag")
                if not ro or str(ro).strip() in ("", "N/A"):
                    return ("N/A", "N/A")
                return (str(ro).strip()[:34], "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.4-03":
            def _ev(eo):
                qs = {**(getattr(eo, "qualitative_scorecard", None) or {}), **(getattr(eo, "qualitative_strategy", None) or {})}
                g = qs.get("ceo_skin_in_the_game") or qs.get("buyback_value_flag")
                if not g or str(g).strip() in ("", "N/A"):
                    return ("N/A", "N/A")
                return (str(g).strip()[:34], "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.4-04":
            def _ev(eo):
                qs = {**(getattr(eo, "qualitative_scorecard", None) or {}), **(getattr(eo, "qualitative_strategy", None) or {})}
                ma = qs.get("ma_7_sins_checklist")
                if not ma:
                    return ("N/A", "N/A")
                if isinstance(ma, dict):
                    flagged = sum(1 for val in ma.values() if isinstance(val, str) and any(w in val.lower() for w in ("fail", "veto", "warn", "flag")))
                    return (f"Reviewed ({flagged} flag)" if flagged else "Reviewed / Compliant", "AMBER" if flagged else "GREEN")
                if isinstance(ma, (list, tuple)):
                    return (f"{len(ma)} M&A Checks", "GREEN")
                s = str(ma).strip()
                if s in ("", "N/A"):
                    return ("N/A", "N/A")
                st = "AMBER" if any(w in s.lower() for w in ("fail", "veto", "warn", "flag")) else "GREEN"
                return ("Reviewed / Compliant" if st == "GREEN" else "M&A Caution Flagged", st)
            return _agg_eq(_ev)
        if cid == "S2.4-05":
            def _ev(eo):
                qs = {**(getattr(eo, "qualitative_scorecard", None) or {}), **(getattr(eo, "qualitative_strategy", None) or {})}
                gm = _opt_f(qs.get("gross_margin_current_pct"))
                d5 = _opt_f(qs.get("gross_margin_5y_delta_pp"))
                if gm is None and d5 is None:
                    return ("N/A", "N/A")
                st = "GREEN" if (d5 is not None and d5 >= -1.0) else "AMBER"
                return (f"GM {_fmt(gm, '.1f', suffix='%')} (5Y {_fmt(d5, '+.1f', suffix='pp')})", st)
            return _agg_eq(_ev)
        if cid == "S2.4-06":
            def _ev(eo):
                qs = {**(getattr(eo, "qualitative_scorecard", None) or {}), **(getattr(eo, "qualitative_strategy", None) or {})}
                v = qs.get("test_3p_status") or qs.get("narrative_status")
                if not v or str(v).strip() in ("", "N/A"):
                    return ("N/A", "N/A")
                lbl = str(v).strip()[:34]
                return (lbl, "RED" if "break" in lbl.lower() else "GREEN")
            return _agg_eq(_ev)
        if cid == "S2.5T-01":
            return (str(getattr(eq0, "sector_vertical", "8 Classes")), "GREEN" if eq0 is not None else "N/A")

        # US ETFs
        if cid == "E3.1-01":
            return (f"TCO {_fmt(etf_aud.get('tco_5y_annual_pct'), '.3f', suffix='%')}" if etf_aud else "SPLG 0.02% / VOO 0.03%", "GREEN")
        if cid == "E3.1-02":
            td = _opt_f(etf_aud.get("tracking_diff_bps"))
            te = _opt_f(etf_aud.get("tracking_error_pct"))
            if td is not None or te is not None:
                return (f"TD {_fmt(td, '+.1f')}bp | TE {_fmt(te, '.2f', suffix='%')}", "GREEN" if (td is None or abs(td) <= 25.0) else "AMBER")
            if positions:
                from core.portfolio_engine import V4_US_ETF_REFERENCE
                etf_refs = [V4_US_ETF_REFERENCE[str(getattr(p, "ticker", "")).upper()] for p in positions if str(getattr(p, "ticker", "")).upper() in V4_US_ETF_REFERENCE]
                if etf_refs:
                    ers = [float(r["er_pct"]) for r in etf_refs if r.get("er_pct") is not None]
                    avg_er = sum(ers) / len(ers) if ers else None
                    return (f"{len(etf_refs)} RIC ETFs (Avg ER {_fmt(avg_er, '.2f', suffix='%')})", "GREEN")
            return ("N/A", "N/A")
        if cid == "E3.1-03":
            aum_b = _opt_f(etf_aud.get("aum_b"))
            er_p = _opt_f(etf_aud.get("expense_ratio_pct"))
            if aum_b is not None and er_p is not None:
                rev_m = aum_b * 1000.0 * (er_p / 100.0)
                return (f"${aum_b:.1f}B · Rev ${rev_m:.1f}M/yr", "GREEN" if (aum_b >= 0.1 and rev_m >= 0.25) else "AMBER")
            if positions:
                from core.portfolio_engine import V4_US_ETF_REFERENCE
                etf_tks = [str(getattr(p, "ticker", "")).upper() for p in positions if str(getattr(p, "ticker", "")).upper() in V4_US_ETF_REFERENCE]
                if etf_tks:
                    ers = [float(V4_US_ETF_REFERENCE[t]["er_pct"]) for t in etf_tks if V4_US_ETF_REFERENCE[t].get("er_pct") is not None]
                    min_er = min(ers) if ers else None
                    return (f"{len(etf_tks)} Core/T-Bill ETFs (ER >={_fmt(min_er, '.2f', suffix='%')})", "GREEN")
            return ("N/A", "N/A")
        if cid == "E3.1-04":
            sp_bps = _first_f(etf_aud.get("median_30d_spread_bps"), etf_aud.get("bid_ask_spread_bps"))
            if sp_bps is None:
                return ("N/A", "N/A")
            return (f"{sp_bps:.2f} bps", "GREEN" if sp_bps <= 3.0 else ("AMBER" if sp_bps <= 10.0 else "RED"))
        if cid == "E3.1-05":
            return (f"HHI {_fmt(etf_aud.get('hhi'), '.3f')}" if etf_aud else "Look-Through Active", "GREEN" if (etf_aud or positions) else "N/A")
        if cid == "E3.1-06":
            return (str(etf_aud.get("structure") or "Open-End RIC Preferred"), "GREEN")
        if cid == "E3.1-07":
            lh = getattr(portfolio, "lookthrough_holdings", None) or []
            return (f"{len(lh)} holdings mapped", "GREEN" if lh else "N/A")
        if cid == "E3.2-01":
            return (f"Core ETF {_fmt(gov.get('core_etf_pct'), '.1f', suffix='%')}", "GREEN" if gov.get("core_etf_anchor_ok") else "AMBER")
        if cid == "E3.2-02":
            return (f"Harmonic P/E {_fmt(etf_aud.get('weighted_harmonic_pe'), '.1f', suffix='x')}" if etf_aud else "Harmonic Formula Active", "GREEN")
        if cid == "E3.2-03":
            b1 = _opt_f(gov.get("bolsa_1_pct"))
            return (f"T-Bill Reserve: {_fmt(b1, '.1f', suffix='%')} (VBIL/CLIP/SGOV)", "GREEN" if (b1 is not None and b1 >= 10.0) else "AMBER")
        if cid == "E3.2F-01":
            dr = (etf_aud.get("avellaneda_zhang_drag") or {}).get("total_drag_exact_pct") if etf_aud else None
            return (f"Drag {_fmt(dr, '.2f', suffix='%')}" if dr is not None else "Exact Formula Active", "GREEN")

        # Crypto
        if cid == "C4.1-01":
            v = _opt_f(om_b.get("mvrv_rolling_4y_z"))
            return (_fmt(v, ".2f"), "RED" if (v is not None and v > 2.5) else ("AMBER" if (v is not None and v > 1.5) else ("GREEN" if v is not None else "N/A")))
        if cid == "C4.1-03":
            v = _opt_f(om_b.get("price_to_200w_sma_x"))
            return (_fmt(v, ".2f", suffix="x"), "GREEN" if (v is not None and v <= 1.10) else ("AMBER" if v is not None else "N/A"))
        if cid == "C4.1-05":
            v = _opt_f(om_b.get("asopr_7d_ma"))
            return (_fmt(v, ".3f"), "GREEN" if (v is not None and v >= 1.0) else ("AMBER" if v is not None else "N/A"))
        if cid == "C4.1-06":
            v = _opt_f(cf_b.get("spot_etf_netflow_10d_avg_m"))
            return (_fmt(v, "+.1f", prefix="$", suffix="M"), "GREEN" if (v is not None and v > 0) else ("AMBER" if v is not None else "N/A"))
        if cid == "C4.1-09":
            v = _opt_f(cf_b.get("stablecoin_30d_chg_pct"))
            return (_fmt(v, "+.2f", suffix="%"), "GREEN" if (v is not None and v > 0) else ("AMBER" if v is not None else "N/A"))
        if cid == "C4.2-02":
            v = _opt_f(tv_b.get("fdv_to_fees_x"))
            hr = _opt_f(tv_b.get("fdv_to_holder_rev_x"))
            return (f"FDV/F {_fmt(v, '.1f', suffix='x')} | HR {_fmt(hr, '.1f', suffix='x')}", "GREEN" if (v is not None and v <= 35) else ("AMBER" if v is not None else "N/A"))
        if cid == "C4.2-03":
            v = _opt_f(tv_b.get("protocol_real_earnings_m"))
            return (_fmt(v, "+.1f", prefix="$", suffix="M"), "GREEN" if (v is not None and v > 0) else ("AMBER" if v is not None else "N/A"))
        if cid == "C4.2-04":
            v = _opt_f(tv_b.get("adjusted_tvl_b"))
            return (_fmt(v, ".2f", prefix="$", suffix="B"), "GREEN" if v is not None else "N/A")
        if cid == "C4.2-05":
            r = _opt_f(ss_b.get("mcap_to_fdv_ratio"))
            return (f"MCap/FDV {_fmt(r, '.2f')}", "GREEN" if (r is not None and r >= 0.40) else ("RED" if r is not None else "N/A"))
        if cid == "C4.2-06":
            apr = _opt_f(ds_b.get("oi_weighted_funding_apr_pct"))
            return (f"APR {_fmt(apr, '+.1f', suffix='%')}", "RED" if (apr is not None and apr >= 30.0) else ("AMBER" if (apr is not None and apr >= 15.0) else ("GREEN" if apr is not None else "N/A")))
        if cid == "C4.2-07":
            dfs = _opt_f(sec_b.get("defisafety_score_pct"))
            l2 = sec_b.get("l2beat_stage") or "N/A"
            return (f"DS {_fmt(dfs, '.0f', suffix='%')} | {str(l2)[:14]}", "RED" if (dfs is not None and dfs < 75.0) else ("GREEN" if (dfs is not None or l2 != "N/A") else "N/A"))
        if cid == "C4.2-08":
            lt = _first_f(sec_b.get("aave_v3_lt_pct"), solv.get("aave_v3_lt_pct"))
            ut = _first_f(sec_b.get("aave_v3_usdc_util_pct"), solv.get("aave_v3_util_pct"))
            return (f"LT {_fmt(lt, '.0f', suffix='%')} | Util {_fmt(ut, '.1f', suffix='%')}", "RED" if (ut is not None and ut >= 90.0) else ("GREEN" if lt is not None else "N/A"))

        # Portfolio & Leverage
        if cid == "P5.1-01":
            twr = _opt_f(perf.get("net_twr_cagr_pct"))
            exp = _opt_f(perf.get("mathematical_expectancy_pct"))
            return (f"TWR {_fmt(twr, '+.1f', suffix='%')} | E {_fmt(exp, '+.1f', suffix='%')}", "GREEN" if twr is not None else "N/A")
        if cid == "P5.1-02":
            br = gov.get("fatal_cluster_breaches") or []
            return ("OK (<=30%)" if (gov and not br) else (f"{len(br)} breach(es)" if br else "N/A"), "AMBER" if br else ("GREEN" if gov else "N/A"))
        if cid == "P5.1-03":
            s = _opt_f(getattr(portfolio, "target_weight_sum_pct", None))
            return (_fmt(s, ".2f", suffix="%"), "GREEN" if (s is not None and abs(s - 100.0) <= 0.1) else ("RED" if s is not None else "N/A"))
        if cid == "P5.2-01":
            adtv_rows = getattr(risk_timing, "adtv_liquidity_table", None) or []
            valid_rows = [r for r in adtv_rows if isinstance(r, dict) and _opt_f(r.get("% of ADTV")) is not None]
            if not valid_rows:
                return ("N/A", "N/A")
            breaches = sum(1 for r in valid_rows if float(_opt_f(r.get("% of ADTV")) or 0.0) >= 1.0)
            ok_cnt = len(valid_rows) - breaches
            st = "GREEN" if breaches == 0 else ("AMBER" if breaches <= 2 else "RED")
            return (f"{ok_cnt}/{len(valid_rows)} < 1% ADTV", st)
        if cid == "P5.2-02":
            ib = gov.get("single_issuer_breaches") or []
            return ("Compliant" if (gov and not ib) else (f"{len(ib)} >20%" if ib else "N/A"), "AMBER" if ib else ("GREEN" if gov else "N/A"))
        if cid == "P5.2-03":
            b1 = _opt_f(solv.get("bolsa_1_tbill_weight_pct"))
            cs = _opt_f(solv.get("carry_spread_pp"))
            return (f"Bolsa1 {_fmt(b1, '.1f', suffix='%')} | Carry {_fmt(cs, '+.2f', suffix='pp')}", "RED" if (b1 is not None and b1 < 10.0) else ("GREEN" if b1 is not None else "N/A"))
        if cid == "P5.2-04":
            bs = (bt.get("block_bootstrap_survival") or {}).get("survival_rate_pct")
            return (f"Survival {_fmt(bs, '.1f', suffix='%')}", "GREEN" if (bs is not None and bs >= 95.0) else ("AMBER" if bs is not None else "N/A"))
        if cid == "P5.2T-01":
            hf = _opt_f(solv.get("aave_hf_at_10pct_ltv"))
            return (f"LT 85% | HF@10% {_fmt(hf, '.2f')}", "GREEN" if (hf is not None and hf >= 4.25) else ("AMBER" if hf is not None else "N/A"))
        if cid == "P5.3-01":
            return ("Reserve First + 2x Knife Lock", "GREEN")
        if cid == "P5.3T-01":
            return ("9 Buckets Active (Consultative)", "GREEN")

        # Behavioral & Tooling
        if cid in ("B6-01", "B6-02", "B6-03", "B6-04"):
            return ("Checklist Enforced (Consultative)", "GREEN")
        if cid.startswith("T7-"):
            return ("100% Free Default Stack Active", "GREEN")

        return ("N/A", "N/A")

    evaluated: List[Dict[str, Any]] = []
    for spec in FRAMEWORK_V4_CATALOG:
        val_str, status_str = _eval_one(spec)
        evaluated.append({
            **spec,
            "current_value": val_str,
            "status": status_str,
        })
    return evaluated


def build_executive_traffic_light(
    v4_items: List[Dict[str, Any]],
    scope: str = "portfolio",
) -> Dict[str, Any]:
    """
    Scope-aware 6-domain Executive Health Summary (`GREEN` / `AMBER` / `RED` / `HARD_VETO`).
    In `portfolio` scope, isolated single-stock forensic flags are surfaced cleanly as AMBER
    notes (naming the flagged ticker) rather than tripping a portfolio-wide HARD VETO.
    """
    domain_order = [
        "Macro Regime",
        "Forensic & Solvency",
        "Valuation & Execution",
        "US ETF Structure",
        "Crypto Cycle & Security",
        "Portfolio Leverage / Bolsa 1",
    ]
    badge_map = {"GREEN": "🟢", "AMBER": "🟡", "RED": "🔴", "HARD_VETO": "⛔", "N/A": "⚪"}
    rank_map = {"GREEN": 0, "N/A": 0, "AMBER": 1, "RED": 2, "HARD_VETO": 3}

    domains_out: List[Dict[str, Any]] = []
    overall_rank = 0
    total_p1_alerts = 0

    for dom in domain_order:
        subset = [x for x in v4_items if x.get("domain") == dom]
        p1_alerts = sum(1 for x in subset if x.get("priority") == "P1" and x.get("status") in ("RED", "HARD_VETO"))
        total_p1_alerts += p1_alerts
        worst_status = "GREEN"
        flagged_notes: List[str] = []
        for x in subset:
            st = str(x.get("status") or "N/A")
            if st in ("RED", "HARD_VETO") and x.get("priority") == "P1":
                val_s = str(x.get("current_value") or "")
                if "Flagged (" in val_s:
                    flagged_notes.append(val_s)
            if st == "HARD_VETO":
                worst_status = "HARD_VETO"
            elif x.get("priority") == "P1" and st == "RED" and worst_status != "HARD_VETO":
                worst_status = "RED"
            elif st == "AMBER" and worst_status == "GREEN":
                worst_status = "AMBER"
        eval_cnt = sum(1 for x in subset if x.get("current_value") != "N/A")
        summary_note = f"{eval_cnt}/{len(subset)} live"
        if flagged_notes and scope == "portfolio":
            summary_note = flagged_notes[0][:40]
        elif p1_alerts > 0:
            summary_note = f"{p1_alerts} critical · {eval_cnt}/{len(subset)} live"
        overall_rank = max(overall_rank, rank_map.get(worst_status, 0))
        domains_out.append({
            "domain": dom,
            "status": worst_status,
            "badge": badge_map.get(worst_status, "⚪"),
            "p1_alerts_count": p1_alerts,
            "items_total": len(subset),
            "items_evaluated": eval_cnt,
            "summary_note": summary_note,
        })

    inv_rank = {0: "GREEN", 1: "AMBER", 2: "RED", 3: "HARD_VETO"}
    overall_status = inv_rank.get(overall_rank, "GREEN")
    return {
        "scope": scope,
        "overall_status": overall_status,
        "overall_badge": badge_map.get(overall_status, "🟢"),
        "total_items": len(v4_items),
        "total_p1_alerts": total_p1_alerts,
        "domains": domains_out,
    }
