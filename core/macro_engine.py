"""
MODULE 0: GLOBAL MACROECONOMIC AGGREGATOR & MARKET CYCLES
Real-time ingestion via APIs (FRED St. Louis Fed + Yahoo Finance):
- 1.1 Lagging Indicators: GDP, CPI, Fed Funds Rate, Primary Debt, Unemployment Rate,
  Sahm's Rule paired with Payroll Growth & ICSA (Initial Claims), and SOS Indicator.
- 1.2 Leading Indicators: Diffusion PMI Proxies (FRED Regional Mfg & Services PCE vs Sweet Spot),
  Full Yield Curve & 10Y-2Y Spread (Upward/Flat/Inverted, Uninversion, 2Y vs 10Y Ends Dynamics),
  Monetary Policies (Fed Balance Sheet, QE vs QT, Forward Guidance, M2, DXY, Gold/Commodities, S&P 500).
Zero synthetic series or scalar offline fallbacks: unavailable feeds emit None + diagnostics.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from io import StringIO
from typing import Any, Dict, List, Optional
import pandas as pd
import yfinance as yf

_MACRO_CACHE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "data_cache",
    "macro_fred_cache.json",
)
_MACRO_CACHE_TTL_SEC = 7200  # 2 hours for FRED & Yahoo macro series

try:
    from curl_cffi import requests as creq
except ImportError:
    import requests as creq  # type: ignore


@dataclass
class MacroDataBundle:
    timestamp: str
    cycle_phase: str
    # 1.1 Lagging Indicators
    basic_metrics: List[Dict[str, Any]]
    sahm_paired: Dict[str, Any]
    sos_indicator: Dict[str, Any]
    # 1.2 Leading Indicators
    pmi_analysis: Dict[str, Any]
    yield_curve: Dict[str, Any]
    monetary_aggregates: Dict[str, Any]
    # Time series for interactive charts & reports
    series_history: Dict[str, pd.Series] = field(default_factory=dict)
    data_source: str = "UNAVAILABLE"
    unavailable_metrics: List[str] = field(default_factory=list)
    data_diagnostics: Dict[str, str] = field(default_factory=dict)


class MacroEngine:
    def __init__(self) -> None:
        self.fred_base_url = "https://fred.stlouisfed.org/graph/fredgraph.csv"

    def _fetch_fred_series(self, series_id: str, limit_years: int = 5, timeout: int = 8) -> pd.Series:
        start_date = (datetime.date.today() - datetime.timedelta(days=limit_years * 365 + 30)).strftime("%Y-%m-%d")
        url = f"{self.fred_base_url}?id={series_id}&cosd={start_date}"
        try:
            if hasattr(creq, "get"):
                try:
                    resp = creq.get(url, timeout=timeout, impersonate="chrome")
                except TypeError:
                    resp = creq.get(url, timeout=timeout)
                if resp.status_code == 200 and len(resp.content) > 50:
                    df = pd.read_csv(StringIO(resp.text))
                    if len(df.columns) >= 2:
                        df.columns = ["date", "val"]
                        df["val"] = pd.to_numeric(df["val"], errors="coerce")
                        df["date"] = pd.to_datetime(df["date"], errors="coerce")
                        df = df.dropna().sort_values("date")
                        if not df.empty:
                            return pd.Series(df["val"].values, index=df["date"], name=series_id)
        except Exception:
            pass
        return pd.Series(dtype=float, name=series_id)

    def _load_fred_batch_parallel(self) -> Dict[str, pd.Series]:
        """Fetches all 23 FRED macro series in parallel with a 2-hour atomic JSON disk cache."""
        specs = [
            ("GDP", 5, 6),
            ("CPIAUCSL", 5, 6),
            ("FEDFUNDS", 5, 6),
            ("GFDEBTN", 5, 6),
            ("UNRATE", 5, 6),
            ("PAYEMS", 5, 6),
            ("ICSA", 3, 6),
            ("IURSA", 3, 6),
            ("WALCL", 4, 6),
            ("WM2NS", 4, 6),
            ("DTB3", 3, 6),
            ("DGS1", 3, 6),
            ("DGS2", 4, 6),
            ("DGS5", 3, 6),
            ("DGS10", 4, 6),
            ("DGS30", 3, 6),
            ("IPMAN", 3, 6),
            ("BAMLH0A0HYM2", 3, 4),
            ("BAMLC0A0CM", 3, 4),
            ("GACDFSA066MSFRBPHI", 3, 6),
            ("GACDISA066MSFRBNY", 3, 6),
            ("PCES", 4, 6),
            ("CFNAI", 3, 6),
        ]
        if os.path.exists(_MACRO_CACHE_PATH):
            try:
                if (time.time() - os.path.getmtime(_MACRO_CACHE_PATH)) < _MACRO_CACHE_TTL_SEC:
                    with open(_MACRO_CACHE_PATH, "r", encoding="utf-8") as fh:
                        raw_map = json.load(fh)
                    if isinstance(raw_map, dict) and raw_map:
                        out_cached: Dict[str, pd.Series] = {}
                        for sid, _, _ in specs:
                            pairs = raw_map.get(sid) or []
                            if pairs:
                                idx = pd.to_datetime([p[0] for p in pairs])
                                vals = [float(p[1]) for p in pairs]
                                out_cached[sid] = pd.Series(vals, index=idx, name=sid)
                        if len(out_cached) >= 18 and "PCES" in out_cached and "BAMLC0A0CM" in out_cached:
                            return out_cached
            except Exception:
                pass

        out: Dict[str, pd.Series] = {}

        def _fetch_one(spec_tuple):
            sid, yrs, tm = spec_tuple
            return sid, self._fetch_fred_series(sid, yrs, timeout=tm)

        with ThreadPoolExecutor(max_workers=8) as pool:
            for sid, ser in pool.map(_fetch_one, specs):
                out[sid] = ser

        non_empty = {
            sid: [[dt.strftime("%Y-%m-%d"), float(val)] for dt, val in ser.items()]
            for sid, ser in out.items()
            if not ser.empty
        }
        if len(non_empty) >= 5:
            tmp_path: Optional[str] = None
            try:
                cache_dir = os.path.dirname(_MACRO_CACHE_PATH)
                os.makedirs(cache_dir, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(prefix="macro_fred_", suffix=".tmp", dir=cache_dir)
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    json.dump(non_empty, fh)
                os.replace(tmp_path, _MACRO_CACHE_PATH)
                tmp_path = None
            except Exception:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass
        return out

    def run_macro_aggregation(self) -> MacroDataBundle:
        unavailable_metrics: List[str] = []
        data_diagnostics: Dict[str, str] = {}

        def _mark_unavail(metric_key: str, reason: str) -> None:
            if metric_key not in data_diagnostics:
                unavailable_metrics.append(metric_key)
                data_diagnostics[metric_key] = reason

        # 1. Parallel Real-Time FRED Ingestion (w/ 2h Atomic Disk Cache)
        fred_map = self._load_fred_batch_parallel()
        gdp = fred_map.get("GDP", pd.Series(dtype=float, name="GDP"))
        cpi = fred_map.get("CPIAUCSL", pd.Series(dtype=float, name="CPIAUCSL"))
        fedfunds = fred_map.get("FEDFUNDS", pd.Series(dtype=float, name="FEDFUNDS"))
        debt = fred_map.get("GFDEBTN", pd.Series(dtype=float, name="GFDEBTN"))
        unrate = fred_map.get("UNRATE", pd.Series(dtype=float, name="UNRATE"))
        payems = fred_map.get("PAYEMS", pd.Series(dtype=float, name="PAYEMS"))
        icsa = fred_map.get("ICSA", pd.Series(dtype=float, name="ICSA"))
        iursa = fred_map.get("IURSA", pd.Series(dtype=float, name="IURSA"))
        walcl = fred_map.get("WALCL", pd.Series(dtype=float, name="WALCL"))
        wm2 = fred_map.get("WM2NS", pd.Series(dtype=float, name="WM2NS"))
        dgs3m = fred_map.get("DTB3", pd.Series(dtype=float, name="DTB3"))
        dgs1 = fred_map.get("DGS1", pd.Series(dtype=float, name="DGS1"))
        dgs2 = fred_map.get("DGS2", pd.Series(dtype=float, name="DGS2"))
        dgs5 = fred_map.get("DGS5", pd.Series(dtype=float, name="DGS5"))
        dgs10 = fred_map.get("DGS10", pd.Series(dtype=float, name="DGS10"))
        dgs30 = fred_map.get("DGS30", pd.Series(dtype=float, name="DGS30"))
        ipman = fred_map.get("IPMAN", pd.Series(dtype=float, name="IPMAN"))
        hy_oas = fred_map.get("BAMLH0A0HYM2", pd.Series(dtype=float, name="BAMLH0A0HYM2"))
        ig_oas = fred_map.get("BAMLC0A0CM", pd.Series(dtype=float, name="BAMLC0A0CM"))
        philly_mfg = fred_map.get("GACDFSA066MSFRBPHI", pd.Series(dtype=float, name="GACDFSA066MSFRBPHI"))
        ny_mfg = fred_map.get("GACDISA066MSFRBNY", pd.Series(dtype=float, name="GACDISA066MSFRBNY"))
        pce_serv = fred_map.get("PCES", pd.Series(dtype=float, name="PCES"))
        cfnai = fred_map.get("CFNAI", pd.Series(dtype=float, name="CFNAI"))

        # 2. Yahoo Finance Macro Markets (DXY, Gold, Commodities, S&P 500)
        yf_map = {"DXY": "DX-Y.NYB", "GOLD": "GC=F", "DBC": "DBC", "SP500": "^GSPC"}
        yf_series: Dict[str, pd.Series] = {}
        try:
            from core.live_quant_fetcher import close_yfinance_thread_caches

            yf_df = yf.download(list(yf_map.values()), period="2y", interval="1wk", progress=False, threads=False)
            if not yf_df.empty and "Close" in yf_df.columns:
                closes = yf_df["Close"]
                for k, tk in yf_map.items():
                    if tk in closes.columns:
                        s = closes[tk].dropna()
                        if not s.empty:
                            yf_series[k] = s
            close_yfinance_thread_caches()
        except Exception:
            pass

        # ======================================================================
        # 1.1 LAGGING INDICATORS (CONFIRM TREND)
        # ======================================================================
        curr_gdp_t: Optional[float] = round(float(gdp.iloc[-1]) / 1000.0, 2) if not gdp.empty else None
        gdp_yoy: Optional[float] = (
            round(float((gdp.iloc[-1] / gdp.iloc[-5] - 1.0) * 100.0), 2)
            if len(gdp) >= 5 and float(gdp.iloc[-5]) != 0.0
            else None
        )
        if curr_gdp_t is None:
            _mark_unavail("gdp", "FRED GDP series unavailable")

        curr_cpi: Optional[float] = round(float(cpi.iloc[-1]), 1) if not cpi.empty else None
        cpi_yoy: Optional[float] = (
            round(float((cpi.iloc[-1] / cpi.iloc[-13] - 1.0) * 100.0), 2)
            if len(cpi) >= 13 and float(cpi.iloc[-13]) != 0.0
            else None
        )
        if curr_cpi is None:
            _mark_unavail("cpi", "FRED CPIAUCSL series unavailable")

        curr_ff: Optional[float] = round(float(fedfunds.iloc[-1]), 2) if not fedfunds.empty else None
        ff_1y_chg: Optional[float] = (
            round(float(fedfunds.iloc[-1] - fedfunds.iloc[-13]), 2) if len(fedfunds) >= 13 else None
        )
        if curr_ff is None:
            _mark_unavail("fed_funds_rate_pct", "FRED FEDFUNDS series unavailable")

        curr_debt_t: Optional[float] = round(float(debt.iloc[-1]) / 1000000.0, 2) if not debt.empty else None
        debt_yoy: Optional[float] = (
            round(float((debt.iloc[-1] / debt.iloc[-5] - 1.0) * 100.0), 2)
            if len(debt) >= 5 and float(debt.iloc[-5]) != 0.0
            else None
        )
        debt_to_gdp: Optional[float] = (
            round((curr_debt_t / curr_gdp_t) * 100.0, 1)
            if (curr_debt_t is not None and curr_gdp_t is not None and curr_gdp_t > 0)
            else None
        )
        if curr_debt_t is None:
            _mark_unavail("public_debt", "FRED GFDEBTN series unavailable")

        curr_unrate: Optional[float] = round(float(unrate.iloc[-1]), 2) if not unrate.empty else None
        unrate_1y_chg: Optional[float] = (
            round(float(unrate.iloc[-1] - unrate.iloc[-13]), 2) if len(unrate) >= 13 else None
        )
        if curr_unrate is None:
            _mark_unavail("unemployment_rate", "FRED UNRATE series unavailable")

        # Keep all 5 canonical rows in basic_metrics (honest "N/A" when offline)
        if curr_gdp_t is not None and gdp_yoy is not None:
            gdp_val_str = f"USD {curr_gdp_t:.2f}T"
            gdp_chg_str = f"{gdp_yoy:+.2f}% YoY"
            gdp_read = "Resilient Expansion" if gdp_yoy >= 1.5 else ("Deceleration" if gdp_yoy >= 0 else "Contraction / Recession")
        elif curr_gdp_t is not None:
            gdp_val_str = f"USD {curr_gdp_t:.2f}T"
            gdp_chg_str = "N/A"
            gdp_read = "Partial GDP data (insufficient history for YoY)"
        else:
            gdp_val_str, gdp_chg_str, gdp_read = "N/A", "N/A", "Unavailable (FRED GDP offline)"

        if curr_cpi is not None and cpi_yoy is not None:
            cpi_val_str = f"{curr_cpi:.1f} pts ({cpi_yoy:.2f}% YoY)"
            cpi_chg_str = f"{cpi_yoy:+.2f}% YoY"
            cpi_read = "Gradual Disinflation" if cpi_yoy <= 3.2 else "Persistent Inflationary Pressure"
        elif curr_cpi is not None:
            cpi_val_str, cpi_chg_str, cpi_read = f"{curr_cpi:.1f} pts", "N/A", "Partial CPI data (insufficient history for YoY)"
        else:
            cpi_val_str, cpi_chg_str, cpi_read = "N/A", "N/A", "Unavailable (FRED CPIAUCSL offline)"

        if curr_ff is not None:
            ff_val_str = f"{curr_ff:.2f}% p.a."
            ff_chg_str = f"{ff_1y_chg:+.2f} pp (12m)" if ff_1y_chg is not None else "N/A"
            if ff_1y_chg is not None:
                ff_read = (
                    "Restrictive in Cutting Cycle"
                    if curr_ff > 3.5 and ff_1y_chg <= 0
                    else ("Monetary Tightening" if ff_1y_chg > 0 else "Accommodative")
                )
            else:
                ff_read = "Restrictive (> 3.50%)" if curr_ff > 3.5 else "Neutral / Accommodative"
        else:
            ff_val_str, ff_chg_str, ff_read = "N/A", "N/A", "Unavailable (FRED FEDFUNDS offline)"

        if curr_debt_t is not None:
            debt_val_str = f"USD {curr_debt_t:.2f}T ({debt_to_gdp:.1f}% GDP)" if debt_to_gdp is not None else f"USD {curr_debt_t:.2f}T"
            debt_chg_str = f"{debt_yoy:+.2f}% YoY" if debt_yoy is not None else "N/A"
            debt_read = (
                "Structural Fiscal Dominance (Bullish for Hard Assets & BTC)"
                if (debt_to_gdp is not None and debt_to_gdp >= 100.0)
                else ("Moderate Sovereign Leverage" if debt_to_gdp is not None else "Partial Debt data (GDP unavailable)")
            )
        else:
            debt_val_str, debt_chg_str, debt_read = "N/A", "N/A", "Unavailable (FRED GFDEBTN offline)"

        if curr_unrate is not None:
            ur_val_str = f"{curr_unrate:.2f}%"
            ur_chg_str = f"{unrate_1y_chg:+.2f} pp (12m)" if unrate_1y_chg is not None else "N/A"
            ur_read = "Solid Labor Market with Moderate Cooling" if curr_unrate < 4.6 else "Labor Deterioration"
        else:
            ur_val_str, ur_chg_str, ur_read = "N/A", "N/A", "Unavailable (FRED UNRATE offline)"

        basic_metrics = [
            {
                "Indicator": "GDP (U.S. Nominal GDP)",
                "Current Value": gdp_val_str,
                "Rate / Change": gdp_chg_str,
                "Benchmark Reference": "> +2.0% YoY (Healthy Growth)",
                "Institutional Reading": gdp_read,
            },
            {
                "Indicator": "CPI (Consumer Price Inflation)",
                "Current Value": cpi_val_str,
                "Rate / Change": cpi_chg_str,
                "Benchmark Reference": "FED Target 2.0% | Warning > 3.5%",
                "Institutional Reading": cpi_read,
            },
            {
                "Indicator": "Interest Rate (Fed Funds Rate)",
                "Current Value": ff_val_str,
                "Rate / Change": ff_chg_str,
                "Benchmark Reference": "Neutral ~3.00% | Restrictive > 4.50%",
                "Institutional Reading": ff_read,
            },
            {
                "Indicator": "Primary Debt (U.S. Federal Public Debt)",
                "Current Value": debt_val_str,
                "Rate / Change": debt_chg_str,
                "Benchmark Reference": "< 100% GDP Healthy | > 120% Fiscal Risk",
                "Institutional Reading": debt_read,
            },
            {
                "Indicator": "Unemployment Rate (U3 Headline Unemployment)",
                "Current Value": ur_val_str,
                "Rate / Change": ur_chg_str,
                "Benchmark Reference": "Full Employment < 4.5% | Recession > 5.0%",
                "Institutional Reading": ur_read,
            },
        ]

        # Sahm Rule + Mandatory Pairing (Payroll Growth & ICSA)
        unrate_ma3: Optional[float] = round(float(unrate.rolling(3).mean().iloc[-1]), 2) if len(unrate) >= 3 else None
        unrate_12m_min: Optional[float] = round(float(unrate.iloc[-12:].min()), 2) if len(unrate) >= 12 else None
        sahm_val: Optional[float] = (
            round(unrate_ma3 - unrate_12m_min, 2)
            if (unrate_ma3 is not None and unrate_12m_min is not None)
            else None
        )
        sahm_triggered: Optional[bool] = (sahm_val >= 0.50) if sahm_val is not None else None
        if sahm_val is None:
            _mark_unavail("sahm_current_pct", "FRED UNRATE insufficient (< 12 months) for Sahm Rule")

        payroll_mom_k: Optional[float] = (
            round(float(payems.iloc[-1] - payems.iloc[-2]), 1) if len(payems) >= 2 else None
        )
        payroll_3m_avg_k: Optional[float] = (
            round(float(payems.diff().iloc[-3:].mean()), 1) if len(payems) >= 4 else None
        )
        payroll_neg_or_zero: Optional[bool] = (payroll_mom_k <= 0.0) if payroll_mom_k is not None else None
        if payroll_mom_k is None:
            _mark_unavail("payroll_mom_thousands", "FRED PAYEMS unavailable")

        icsa_curr: Optional[int] = int(round(float(icsa.iloc[-1]))) if not icsa.empty else None
        icsa_ma4: Optional[int] = int(round(float(icsa.rolling(4).mean().iloc[-1]))) if len(icsa) >= 4 else None
        icsa_ma12: Optional[int] = int(round(float(icsa.rolling(12).mean().iloc[-1]))) if len(icsa) >= 12 else None
        icsa_growing: Optional[bool] = (
            (icsa_ma4 > (icsa_ma12 * 1.03)) if (icsa_ma4 is not None and icsa_ma12 is not None) else None
        )
        if icsa_curr is None:
            _mark_unavail("icsa_current", "FRED ICSA unavailable")

        sahm_confirmed = bool(sahm_triggered and payroll_neg_or_zero and icsa_growing)
        if sahm_val is None or payroll_mom_k is None or icsa_growing is None:
            sahm_verdict = "N/A (Incomplete FRED UNRATE / PAYEMS / ICSA Data)"
        elif sahm_confirmed:
            sahm_verdict = "CONFIRMED RECESSION (Sahm >= 0.50% + Payroll <= 0 + ICSA Rising)"
        elif sahm_triggered:
            sahm_verdict = "FALSE POSITIVE / LABOR EXPANSION (Sahm >= 0.50%, but Positive Payroll & Contained ICSA)"
        else:
            sahm_verdict = f"NO RECESSION SIGNAL (Sahm {sahm_val:+.2f}% < +0.50% | Payroll {payroll_mom_k:+.0f}k)"

        sahm_paired = {
            "sahm_current_pct": sahm_val,
            "unrate_3m_ma_pct": unrate_ma3,
            "unrate_12m_min_pct": unrate_12m_min,
            "sahm_reference": ">= +0.50% (Recession Trigger)",
            "sahm_triggered": sahm_triggered,
            "payroll_mom_thousands": payroll_mom_k,
            "payroll_3m_avg_thousands": payroll_3m_avg_k,
            "payroll_status": (
                "N/A (FRED PAYEMS Unavailable)"
                if payroll_mom_k is None
                else (
                    "NEGATIVE/ZERO (Confirms Recession)"
                    if payroll_neg_or_zero
                    else f"POSITIVE (+{payroll_mom_k:.0f}k jobs — Denies Recession)"
                )
            ),
            "payroll_negative_or_zero": payroll_neg_or_zero,
            "icsa_current": icsa_curr,
            "icsa_4w_ma": icsa_ma4,
            "icsa_12w_ma": icsa_ma12,
            "icsa_growing": icsa_growing,
            "icsa_trend_status": (
                "N/A (FRED ICSA Unavailable)"
                if icsa_growing is None
                else (
                    "RISING (Accelerating Layoffs)"
                    if icsa_growing
                    else (
                        f"STABLE / CONTAINED ({icsa_curr:,} — No Mass Layoffs)"
                        if icsa_curr is not None
                        else "STABLE / CONTAINED"
                    )
                )
            ),
            "paired_verdict": sahm_verdict,
        }

        # SOS Indicator (Scavette-O'Trakoun-Sahm)
        ins_ma13: Optional[float] = round(float(iursa.rolling(13).mean().iloc[-1]), 3) if len(iursa) >= 13 else None
        ins_52w_min: Optional[float] = round(float(iursa.iloc[-52:].min()), 3) if len(iursa) >= 52 else None
        sos_val: Optional[float] = (
            round(max(0.0, ins_ma13 - ins_52w_min), 3)
            if (ins_ma13 is not None and ins_52w_min is not None)
            else None
        )
        sos_recession: Optional[bool] = (sos_val > 0.20) if sos_val is not None else None
        if sos_val is None:
            _mark_unavail("sos_current", "FRED IURSA insufficient (< 52 weeks) for SOS Indicator")

        sos_indicator = {
            "sos_current": sos_val,
            "insured_unemp_13w_ma": ins_ma13,
            "insured_unemp_52w_min": ins_52w_min,
            "reference_limit": "> 0.20 = Recession",
            "is_recession": sos_recession,
            "status": (
                "N/A (FRED IURSA Unavailable)"
                if sos_val is None
                else ("RECESSION SIGNALED (> 0.20)" if sos_recession else f"SAFE ZONE ({sos_val:.3f} <= 0.20)")
            ),
        }

        # ======================================================================
        # 1.2 LEADING INDICATORS (ANTICIPATE TREND)
        # ======================================================================
        # Diffusion PMI Proxies (100% Live FRED Diffusion & Services Activity — zero flat 50.0 series)
        ipman_yoy: Optional[float] = (
            round(float((ipman.iloc[-1] / ipman.iloc[-13] - 1.0) * 100.0), 2)
            if len(ipman) >= 13 and float(ipman.iloc[-13]) != 0.0
            else None
        )

        if not philly_mfg.empty and not ny_mfg.empty:
            mfg_common = philly_mfg.index.intersection(ny_mfg.index)
            if len(mfg_common) >= 6:
                avg_diff = 0.5 * (philly_mfg.loc[mfg_common] + ny_mfg.loc[mfg_common])
                pmi_mfg_series = (50.0 + 0.25 * avg_diff).clip(25.0, 75.0).iloc[-24:]
            else:
                pmi_mfg_series = (50.0 + 0.25 * philly_mfg).clip(25.0, 75.0).iloc[-24:]
            pmi_mfg_series.name = "PMI_Manufacturing"
        elif not philly_mfg.empty:
            pmi_mfg_series = (50.0 + 0.25 * philly_mfg).clip(25.0, 75.0).iloc[-24:]
            pmi_mfg_series.name = "PMI_Manufacturing"
        elif not ny_mfg.empty:
            pmi_mfg_series = (50.0 + 0.25 * ny_mfg).clip(25.0, 75.0).iloc[-24:]
            pmi_mfg_series.name = "PMI_Manufacturing"
        elif len(ipman) >= 13:
            ip_yoy_s = (ipman.pct_change(12).dropna() * 100.0).iloc[-24:]
            pmi_mfg_series = (50.0 + ip_yoy_s).clip(30.0, 70.0)
            pmi_mfg_series.name = "PMI_Manufacturing"
        else:
            pmi_mfg_series = pd.Series(dtype=float, name="PMI_Manufacturing")

        if len(pce_serv) >= 16:
            pces_yoy = (pce_serv.pct_change(12).dropna() * 100.0).iloc[-24:]
            if not cfnai.empty:
                cf_aligned = cfnai.reindex(pces_yoy.index, method="nearest").fillna(0.0)
                pmi_serv_series = (48.0 + pces_yoy * 0.75 + cf_aligned * 2.5).clip(35.0, 70.0)
            else:
                pmi_serv_series = (48.0 + pces_yoy * 0.75).clip(35.0, 70.0)
            pmi_serv_series.name = "PMI_Services"
        else:
            pmi_serv_series = pd.Series(dtype=float, name="PMI_Services")

        curr_pmi_serv: Optional[float] = round(float(pmi_serv_series.iloc[-1]), 1) if not pmi_serv_series.empty else None
        prev_3m_pmi_serv: Optional[float] = (
            round(float(pmi_serv_series.iloc[-4]), 1) if len(pmi_serv_series) >= 4 else None
        )
        curr_pmi_mfg: Optional[float] = round(float(pmi_mfg_series.iloc[-1]), 1) if not pmi_mfg_series.empty else None

        if curr_pmi_serv is None:
            _mark_unavail("pmi_services_current", "FRED PCES series unavailable for Services Diffusion Proxy")
        if curr_pmi_mfg is None:
            _mark_unavail("pmi_manufacturing_current", "FRED Philly/NY Mfg & IPMAN unavailable for Mfg Diffusion Proxy")

        services_gt_mfg: Optional[bool] = (
            (curr_pmi_serv > curr_pmi_mfg) if (curr_pmi_serv is not None and curr_pmi_mfg is not None) else None
        )
        spread_serv_mfg: Optional[float] = (
            round(curr_pmi_serv - curr_pmi_mfg, 2) if (curr_pmi_serv is not None and curr_pmi_mfg is not None) else None
        )
        pmi_falling_recently: Optional[bool] = (
            (curr_pmi_serv < prev_3m_pmi_serv) if (curr_pmi_serv is not None and prev_3m_pmi_serv is not None) else None
        )
        is_sweet_spot: Optional[bool] = (
            ((curr_pmi_serv > 50.0) and (curr_pmi_serv < 60.0) and bool(pmi_falling_recently))
            if (curr_pmi_serv is not None and pmi_falling_recently is not None)
            else None
        )

        if curr_pmi_serv is None:
            pmi_insight = "N/A (FRED Diffusion / PCE Services Proxy Unavailable)"
        elif is_sweet_spot:
            pmi_insight = "ACTIVE SWEET SPOT: Services proxy moderating recently but > 50 (Expansion without overheating)"
        elif curr_pmi_serv > 60.0:
            pmi_insight = "INFLATION RISK (> 60): Overheating services proxy, risk of Fed hawkish response"
        elif curr_pmi_serv > 50.0:
            pmi_insight = "EXPANSION (> 50): Positive for equities; services proxy leading macroeconomic growth"
        else:
            pmi_insight = "CONTRACTION (< 50): Cyclical slowdown / recession alert"

        has_live_mfg_proxy = not pmi_mfg_series.empty
        has_live_serv_proxy = not pmi_serv_series.empty
        if has_live_mfg_proxy or has_live_serv_proxy:
            pmi_src_label = "FRED Regional Mfg / PCE Services Diffusion Proxy"
            if ipman_yoy is not None:
                pmi_src_label = f"{pmi_src_label} (Philly+Empire Mfg & Services PCE YoY | IPMAN {ipman_yoy:+.2f}% YoY)"
        else:
            pmi_src_label = "UNAVAILABLE (FRED Diffusion & PCE Services Offline)"

        pmi_analysis = {
            "pmi_services_current": curr_pmi_serv,
            "pmi_Services_3m_ago": prev_3m_pmi_serv,
            "pmi_manufacturing_current": curr_pmi_mfg,
            "services_gt_manufacturing": services_gt_mfg,
            "services_vs_mfg_spread": spread_serv_mfg,
            "sweet_spot_active": is_sweet_spot,
            "expansion_line": 50.0,
            "inflation_risk_line": 60.0,
            "fred_ipman_yoy_pct": ipman_yoy,
            "pmi_data_source": pmi_src_label,
            "automated_insight": pmi_insight,
        }

        # Yield Curve & 10Y-2Y Spread & Ends Dynamics
        y3m_val: Optional[float] = round(float(dgs3m.iloc[-1]), 2) if not dgs3m.empty else None
        y1_val: Optional[float] = round(float(dgs1.iloc[-1]), 2) if not dgs1.empty else None
        y2_val: Optional[float] = round(float(dgs2.iloc[-1]), 2) if not dgs2.empty else None
        y5_val: Optional[float] = round(float(dgs5.iloc[-1]), 2) if not dgs5.empty else None
        y10_val: Optional[float] = round(float(dgs10.iloc[-1]), 2) if not dgs10.empty else None
        y30_val: Optional[float] = round(float(dgs30.iloc[-1]), 2) if not dgs30.empty else None

        if y2_val is None:
            _mark_unavail("us2y_pct", "FRED DGS2 unavailable")
        if y10_val is None:
            _mark_unavail("us10y_pct", "FRED DGS10 unavailable")

        common_idx = dgs10.index.intersection(dgs2.index)
        if len(common_idx) > 0:
            spread_series = (dgs10.loc[common_idx] - dgs2.loc[common_idx]).dropna()
            spread_series.name = "SPREAD_10Y_2Y"
        else:
            spread_series = pd.Series(dtype=float, name="SPREAD_10Y_2Y")

        curr_spread: Optional[float] = (
            round(float(dgs10.iloc[-1]) - float(dgs2.iloc[-1]), 3)
            if (not dgs10.empty and not dgs2.empty)
            else None
        )
        spread_bps: Optional[float] = round(curr_spread * 100.0, 1) if curr_spread is not None else None
        if spread_bps is None:
            _mark_unavail("spread_10y_2y_bps", "FRED DGS10 or DGS2 unavailable")

        if curr_spread is None:
            curve_class = "N/A (FRED DGS10 / DGS2 Unavailable)"
        elif curr_spread > 0.15:
            curve_class = "Upward Sloping (Normal: Long-term yield > Short-term yield)"
        elif curr_spread < -0.05:
            curve_class = "Inverted / Downward (Imminent cyclical crisis signal)"
        else:
            curve_class = "Flat (Macro uncertainty)"

        min_spread_2y: Optional[float] = float(spread_series.min()) if not spread_series.empty else None
        uninversion_occurred: Optional[bool] = (
            ((min_spread_2y < -0.15) and (curr_spread >= 0.0))
            if (min_spread_2y is not None and curr_spread is not None)
            else None
        )

        # Ends Dynamics (60-business-day change in bps)
        delta_2y_bps: Optional[float] = (
            round(float(dgs2.iloc[-1] - dgs2.iloc[-min(60, len(dgs2) - 1)]) * 100.0, 1)
            if len(dgs2) > 6
            else None
        )
        delta_10y_bps: Optional[float] = (
            round(float(dgs10.iloc[-1] - dgs10.iloc[-min(60, len(dgs10) - 1)]) * 100.0, 1)
            if len(dgs10) > 6
            else None
        )

        if delta_2y_bps is None or delta_10y_bps is None:
            ends_insight = "N/A (FRED DGS2 / DGS10 history insufficient for 60d ends dynamics)"
            ends_quality = "N/A (Unavailable)"
        elif delta_2y_bps < 0 and delta_2y_bps < (delta_10y_bps - 5.0):
            ends_insight = "HEALTHY DYNAMICS: 2Y yield falling faster than 10Y (Healthy monetary easing / Bull Steepening)"
            ends_quality = "Bull Steepening (Positive)"
        elif delta_10y_bps > 15.0 and abs(delta_2y_bps) <= 10.0:
            ends_insight = "ADVERSE DYNAMICS: 10Y yield surging while 2Y remains static (Fiscal/inflation stress / Bear Steepening)"
            ends_quality = "Bear Steepening (Caution)"
        elif delta_2y_bps < delta_10y_bps:
            ends_insight = "POSITIVE DYNAMICS (Moderate): Short end easing more than long end"
            ends_quality = "Moderate Easing (Positive)"
        else:
            ends_insight = "MIXED / NEUTRAL DYNAMICS: Parallel shift or curve flattening"
            ends_quality = "Neutral / Monitor"

        yield_curve = {
            "vertices": {
                "3M": y3m_val,
                "1Y": y1_val,
                "2Y": y2_val,
                "5Y": y5_val,
                "10Y": y10_val,
                "30Y": y30_val,
            },
            "us2y_pct": y2_val,
            "us10y_pct": y10_val,
            "spread_10y_2y_pct": curr_spread,
            "spread_10y_2y_bps": spread_bps,
            "curve_classification": curve_class,
            "uninversion_alert": uninversion_occurred,
            "uninversion_note": (
                "N/A (FRED DGS10 / DGS2 Unavailable)"
                if uninversion_occurred is None
                else (
                    "ACTIVE UNINVERSION ALERT: Curve crossed above zero after deep inversion (Historically precedes volatility/recessions)"
                    if uninversion_occurred
                    else "No recent curve uninversion trigger"
                )
            ),
            "delta_60d_2y_bps": delta_2y_bps,
            "delta_60d_10y_bps": delta_10y_bps,
            "delta_2y_bps_20d": delta_2y_bps,
            "delta_10y_bps_20d": delta_10y_bps,
            "ends_dynamics_quality": ends_quality,
            "ends_dynamics_insight": ends_insight,
        }

        # Monetary Policies & Aggregates (Fed Balance Sheet, M2, DXY, Gold, Commodities, S&P 500)
        fed_bs_t: Optional[float] = round(float(walcl.iloc[-1]) / 1000000.0, 3) if not walcl.empty else None
        fed_bs_3m_chg: Optional[float] = (
            round(float((walcl.iloc[-1] / walcl.iloc[-13] - 1.0) * 100.0), 2)
            if len(walcl) >= 13 and float(walcl.iloc[-13]) != 0.0
            else None
        )
        fed_bs_yoy_chg: Optional[float] = (
            round(float((walcl.iloc[-1] / walcl.iloc[-52] - 1.0) * 100.0), 2)
            if len(walcl) >= 52 and float(walcl.iloc[-52]) != 0.0
            else None
        )
        if fed_bs_t is None:
            _mark_unavail("fed_balance_sheet_trillions", "FRED WALCL unavailable")

        if fed_bs_3m_chg is None:
            qe_qt_status = "N/A (FRED WALCL Unavailable)"
        elif fed_bs_3m_chg < -0.25:
            qe_qt_status = "QT (Quantitative Tightening — Gradual liquidity drain)"
        elif fed_bs_3m_chg > 0.25:
            qe_qt_status = "QE (Quantitative Easing — Systematic liquidity expansion)"
        else:
            qe_qt_status = "QT Transition / Pause (Stabilization of bank reserves)"

        m2_t: Optional[float] = round(float(wm2.iloc[-1]) / 1000.0, 2) if not wm2.empty else None
        m2_3m_chg: Optional[float] = (
            round(float((wm2.iloc[-1] / wm2.iloc[-13] - 1.0) * 100.0), 2)
            if len(wm2) >= 13 and float(wm2.iloc[-13]) != 0.0
            else None
        )
        m2_yoy_chg: Optional[float] = (
            round(float((wm2.iloc[-1] / wm2.iloc[-52] - 1.0) * 100.0), 2)
            if len(wm2) >= 52 and float(wm2.iloc[-52]) != 0.0
            else None
        )
        m2_rising: Optional[bool] = (m2_3m_chg > 0.0) if m2_3m_chg is not None else None
        if m2_t is None:
            _mark_unavail("m2_trillions", "FRED WM2NS unavailable")

        dxy_s = yf_series.get("DXY", pd.Series(dtype=float, name="DXY"))
        dxy_curr: Optional[float] = round(float(dxy_s.iloc[-1]), 2) if not dxy_s.empty else None
        dxy_3m_chg: Optional[float] = (
            round(float((dxy_s.iloc[-1] / dxy_s.iloc[-13] - 1.0) * 100.0), 2)
            if len(dxy_s) >= 13 and float(dxy_s.iloc[-13]) != 0.0
            else None
        )
        dxy_falling: Optional[bool] = (dxy_3m_chg < 0.0) if dxy_3m_chg is not None else None
        if dxy_curr is None:
            _mark_unavail("dxy_current", "Yahoo Finance DX-Y.NYB unavailable")

        gold_s = yf_series.get("GOLD", pd.Series(dtype=float, name="GOLD"))
        gold_curr: Optional[float] = round(float(gold_s.iloc[-1]), 2) if not gold_s.empty else None
        gold_3m_chg: Optional[float] = (
            round(float((gold_s.iloc[-1] / gold_s.iloc[-13] - 1.0) * 100.0), 2)
            if len(gold_s) >= 13 and float(gold_s.iloc[-13]) != 0.0
            else None
        )
        if gold_curr is None:
            _mark_unavail("gold_usd", "Yahoo Finance GC=F unavailable")

        dbc_s = yf_series.get("DBC", pd.Series(dtype=float, name="DBC"))
        dbc_curr: Optional[float] = round(float(dbc_s.iloc[-1]), 2) if not dbc_s.empty else None
        dbc_3m_chg: Optional[float] = (
            round(float((dbc_s.iloc[-1] / dbc_s.iloc[-13] - 1.0) * 100.0), 2)
            if len(dbc_s) >= 13 and float(dbc_s.iloc[-13]) != 0.0
            else None
        )
        if dbc_curr is None:
            _mark_unavail("commodities_dbc_usd", "Yahoo Finance DBC unavailable")

        sp_s = yf_series.get("SP500", pd.Series(dtype=float, name="SP500"))
        sp_curr: Optional[float] = round(float(sp_s.iloc[-1]), 2) if not sp_s.empty else None
        sp_3m_chg: Optional[float] = (
            round(float((sp_s.iloc[-1] / sp_s.iloc[-13] - 1.0) * 100.0), 2)
            if len(sp_s) >= 13 and float(sp_s.iloc[-13]) != 0.0
            else None
        )
        if sp_curr is None:
            _mark_unavail("sp500_current", "Yahoo Finance ^GSPC unavailable")

        positive_scenario_m2_dxy: Optional[bool]
        if m2_rising is None or dxy_falling is None:
            positive_scenario_m2_dxy = None
            scenario_label = "N/A (M2 or DXY Liquidity Feed Unavailable)"
        elif m2_rising and dxy_falling:
            positive_scenario_m2_dxy = True
            scenario_label = "ACTIVE POSITIVE SCENARIO: Money Supply M2 Rising + Dollar (DXY) Falling (Global tailwind for Equities & Crypto)"
        elif m2_rising and not dxy_falling:
            positive_scenario_m2_dxy = False
            scenario_label = "MIXED SCENARIO (M2 liquidity expanding, but DXY remains resilient/rising)"
        elif not m2_rising and dxy_falling:
            positive_scenario_m2_dxy = False
            scenario_label = "MIXED SCENARIO (Dollar weakening, but M2 growth flatlined)"
        else:
            positive_scenario_m2_dxy = False
            scenario_label = "DEFENSIVE SCENARIO: M2 contracting and DXY rising (Global liquidity tightening)"

        live_vix_fx: Dict[str, float] = {}
        try:
            from core.live_quant_fetcher import fetch_live_vix_and_fx

            live_vix_fx = fetch_live_vix_and_fx() or {}
        except Exception:
            live_vix_fx = {}

        vix_current: Optional[float] = live_vix_fx.get("vix_current")
        usd_brl_fx: Optional[float] = live_vix_fx.get("usd_brl")
        if vix_current is None:
            _mark_unavail("vix_current", "Yahoo Finance ^VIX unavailable")
        if usd_brl_fx is None:
            _mark_unavail("usd_brl_fx", "Yahoo Finance USDBRL=X unavailable")

        hy_oas_val: Optional[float] = round(float(hy_oas.iloc[-1]), 2) if not hy_oas.empty else None
        hy_oas_source = "LIVE_FRED_BAMLH0A0HYM2" if hy_oas_val is not None else "UNAVAILABLE"
        if hy_oas_val is None:
            _mark_unavail("hy_credit_spread_pct", "FRED BAMLH0A0HYM2 unavailable")
            hy_regime = "N/A (FRED HY OAS Unavailable)"
        elif hy_oas_val > 5.0:
            hy_regime = f"CREDIT STRESS ({hy_oas_val:.2f}% > 5.0% — Widening High-Yield Spreads)"
        elif hy_oas_val >= 3.5:
            hy_regime = f"Normal / Neutral ({hy_oas_val:.2f}% between 3.5% and 5.0%)"
        else:
            hy_regime = f"Tight / Risk-On ({hy_oas_val:.2f}% < 3.5% — Benign Credit Conditions)"

        ig_oas_val: Optional[float] = round(float(ig_oas.iloc[-1]), 2) if not ig_oas.empty else None
        ig_oas_source = "LIVE_FRED_BAMLC0A0CM" if ig_oas_val is not None else "UNAVAILABLE"
        if ig_oas_val is None:
            _mark_unavail("ig_credit_spread_pct", "FRED BAMLC0A0CM unavailable")
            ig_regime = "N/A (FRED IG OAS Unavailable)"
        elif ig_oas_val > 2.0:
            ig_regime = f"CREDIT STRESS ({ig_oas_val:.2f}% > 2.0% — Widening IG Spreads)"
        elif ig_oas_val >= 1.2:
            ig_regime = f"Normal / Neutral ({ig_oas_val:.2f}% between 1.2% and 2.0%)"
        else:
            ig_regime = f"Tight / Risk-On ({ig_oas_val:.2f}% < 1.2% — Benign IG Credit)"

        if curr_ff is None:
            fwd_guidance = "N/A (FRED FEDFUNDS Unavailable)"
        elif ff_1y_chg is not None and ff_1y_chg < -0.10:
            fwd_guidance = f"Data-Dependent Easing Cycle (Fed Funds {curr_ff:.2f}%, {ff_1y_chg:+.2f} pp 12m)"
        elif ff_1y_chg is not None and ff_1y_chg > 0.10:
            fwd_guidance = f"Restrictive Tightening Bias (Fed Funds {curr_ff:.2f}%, {ff_1y_chg:+.2f} pp 12m)"
        else:
            fwd_guidance = f"Data-Dependent Hold / Calibration (Fed Funds {curr_ff:.2f}%)"

        monetary_aggregates = {
            "fed_funds_rate_pct": curr_ff,
            "vix_current": vix_current,
            "usd_brl_fx": usd_brl_fx,
            "hy_credit_spread_pct": hy_oas_val,
            "hy_credit_regime": hy_regime,
            "hy_credit_source": hy_oas_source,
            "ig_credit_spread_pct": ig_oas_val,
            "ig_credit_regime": ig_regime,
            "ig_credit_source": ig_oas_source,
            "fed_balance_sheet_trillions": fed_bs_t,
            "fed_bs_3m_chg_pct": fed_bs_3m_chg,
            "fed_bs_yoy_chg_pct": fed_bs_yoy_chg,
            "qe_qt_status": qe_qt_status,
            "forward_guidance": fwd_guidance,
            "m2_trillions": m2_t,
            "m2_3m_chg_pct": m2_3m_chg,
            "m2_yoy_chg_pct": m2_yoy_chg,
            "m2_rising": m2_rising,
            "dxy_current": dxy_curr,
            "dxy_3m_chg_pct": dxy_3m_chg,
            "dxy_falling": dxy_falling,
            "gold_usd": gold_curr,
            "gold_3m_chg_pct": gold_3m_chg,
            "commodities_dbc_usd": dbc_curr,
            "commodities_3m_chg_pct": dbc_3m_chg,
            "sp500_current": sp_curr,
            "sp500_level": sp_curr,
            "sp500_3m_chg_pct": sp_3m_chg,
            "positive_scenario_active": positive_scenario_m2_dxy,
            "scenario_verdict": scenario_label,
        }

        # Dynamic cycle phase derived strictly from live Sahm / SOS / Yield Curve / M2-DXY state
        if sahm_val is None and curr_spread is None and m2_3m_chg is None:
            cycle_phase = "Macro Data Incomplete"
        else:
            if sahm_confirmed or sos_recession:
                macro_part = "Recessionary Contraction (Sahm/SOS Triggered)"
            elif sahm_triggered:
                macro_part = "Late-Cycle Labor Cooling (Sahm >= 0.50% Unconfirmed)"
            elif curr_pmi_serv is not None and curr_pmi_serv < 50.0 and (curr_pmi_mfg is None or curr_pmi_mfg < 50.0):
                macro_part = "Cyclical Slowdown (Activity Proxies < 50)"
            elif curr_spread is not None and curr_spread < -0.05:
                macro_part = "Late-Cycle Expansion (Inverted Yield Curve)"
            elif uninversion_occurred:
                macro_part = "Post-Uninversion Transition"
            elif curr_spread is not None:
                macro_part = "Expansion (Positive Yield Curve)"
            else:
                macro_part = "Macro Data Incomplete"

            if m2_rising is not None and dxy_falling is not None:
                if positive_scenario_m2_dxy:
                    liq_part = "Global M2 Liquidity Expanding & DXY Softening"
                elif m2_rising:
                    liq_part = "Global M2 Expanding (DXY Firm)"
                elif dxy_falling:
                    liq_part = "DXY Softening (M2 Flat/Contracting)"
                else:
                    liq_part = "Global Liquidity Tightening (M2 Contracting / DXY Rising)"
                cycle_phase = f"{macro_part} • {liq_part}"
            else:
                cycle_phase = macro_part

            if unavailable_metrics and cycle_phase != "Macro Data Incomplete":
                cycle_phase = f"{cycle_phase} (Partial Live Telemetry)"

        non_empty_fred_count = sum(
            1 for s in (gdp, cpi, fedfunds, debt, unrate, payems, icsa, iursa, walcl, wm2, dgs2, dgs10)
            if not s.empty
        )
        if not unavailable_metrics and non_empty_fred_count == 12:
            data_source = "LIVE_FRED_AND_YAHOO"
        elif non_empty_fred_count > 0 or len(yf_series) > 0 or vix_current is not None:
            data_source = "PARTIAL_LIVE"
        else:
            data_source = "UNAVAILABLE"

        return MacroDataBundle(
            timestamp=datetime.datetime.now().strftime("%d/%m/%Y %H:%M"),
            cycle_phase=cycle_phase,
            basic_metrics=basic_metrics,
            sahm_paired=sahm_paired,
            sos_indicator=sos_indicator,
            pmi_analysis=pmi_analysis,
            yield_curve=yield_curve,
            monetary_aggregates=monetary_aggregates,
            series_history={
                "GDP": gdp,
                "CPI": cpi,
                "FEDFUNDS": fedfunds,
                "DEBT": debt,
                "UNRATE": unrate,
                "PAYEMS": payems,
                "ICSA": icsa,
                "WALCL": walcl,
                "M2": wm2,
                "DGS2": dgs2,
                "DGS10": dgs10,
                "SPREAD_10Y_2Y": spread_series,
                "PMI_SERVICES": pmi_serv_series,
                "PMI_MFG": pmi_mfg_series,
                "DXY": dxy_s,
                "GOLD": gold_s,
                "DBC": dbc_s,
                "SP500": sp_s,
                "HY_OAS": hy_oas,
                "IG_OAS": ig_oas,
            },
            data_source=data_source,
            unavailable_metrics=unavailable_metrics,
            data_diagnostics=data_diagnostics,
        )
