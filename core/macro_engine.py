"""
MODULE 1: GLOBAL MACROECONOMICS, GLOBAL LIQUIDITY & CREDIT (FRAMEWORK V4)
100% Free Official API Ingestion (FRED St. Louis Fed + Yahoo Finance + Shiller/Multpl + Damodaran):
- 1.1 Coincident & Lagging Indicators (M1.1-01..M1.1-10):
  Real GDP (GDPC1) & PDFP (LB0000031Q020SBEA), CPI & Core PCE (YoY + 3M SAAR),
  Fed Funds (DFF) & Real Rates (DFII10 + ex-post), Primary Deficit & Debt Held by Public,
  Unemployment (U-3 / CIVPART), Sahm's Rule (SAHMREALTIME) paired with PAYEMS (3M/6M SMA),
  ICSA (4W SMA) & CCSA, and weekly SOS Indicator (IURSA 26w SMA - 52w min >= 0.20 pp).
- 1.2 Leading Indicators, Liquidity & Macro Pricing (M1.2-01..M1.2-13):
  ISM Services/Mfg Diffusion Proxy + New Orders - Inventories, Yield Curve (T10Y3M, T10Y2Y,
  THREEFYTP10 / ACM Term Premium, 2Y vs 10Y velocity), Fed Net Liquidity ((WALCL - WDTGAL)/1000 - RRPONTSYD
  in USD Billions + WRESBAL + SOFR - IORB), M2 Nominal & Real, Dollar separation (DXY level/SMA200
  vs DTWEXBGS/DTWEXEMEGS YoY & SMA200 deviation), 2-Stage DCF Implied ERP (Damodaran),
  HY & IG Corporate OAS, VIX/VIX3M & MOVE (panic thermometers only), Shiller CAPE 20Y Percentile
  & Excess CAPE Yield (ECY = 1/CAPE - DFII10), Chicago Fed NFCI & SLOOS (DRTSCILM), and T5YIFR.
Zero synthetic series or offline scalar fallbacks: unavailable feeds emit None + diagnostics.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import math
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
_MACRO_CACHE_VERSION = "v4"
_MACRO_CACHE_TTL_SEC = 7200  # 2 hours for FRED & Yahoo macro series

try:
    from curl_cffi import requests as creq
except ImportError:
    import requests as creq  # type: ignore


@dataclass
class MacroDataBundle:
    timestamp: str
    cycle_phase: str
    # 1.1 Coincident & Lagging Indicators
    basic_metrics: List[Dict[str, Any]]
    sahm_paired: Dict[str, Any]
    sos_indicator: Dict[str, Any]
    # 1.2 Leading Indicators
    pmi_analysis: Dict[str, Any]
    yield_curve: Dict[str, Any]
    monetary_aggregates: Dict[str, Any]
    # Time series for reports/analysis
    series_history: Dict[str, pd.Series] = field(default_factory=dict)
    data_source: str = "UNAVAILABLE"
    unavailable_metrics: List[str] = field(default_factory=list)
    data_diagnostics: Dict[str, str] = field(default_factory=dict)
    # Framework V4 structured macro dictionary (M1.1-01 .. M1.2-13)
    v4_macro_indicators: Dict[str, Any] = field(default_factory=dict)


def _compute_pct_yoy(series: pd.Series, lag: int) -> Optional[float]:
    if series is None or len(series) <= lag:
        return None
    prev = float(series.iloc[-(lag + 1)])
    curr = float(series.iloc[-1])
    if not (math.isfinite(prev) and math.isfinite(curr)) or prev == 0.0:
        return None
    return round(((curr / prev) - 1.0) * 100.0, 2)


def _compute_3m_saar(series: pd.Series) -> Optional[float]:
    """Annualized 3-month inflation momentum: ((val_t / val_{t-3})^4 - 1) * 100."""
    if series is None or len(series) < 4:
        return None
    prev = float(series.iloc[-4])
    curr = float(series.iloc[-1])
    if not (math.isfinite(prev) and math.isfinite(curr)) or prev <= 0.0 or curr <= 0.0:
        return None
    return round((((curr / prev) ** 4) - 1.0) * 100.0, 2)


def _compute_net_liquidity_series_b(
    walcl_m: pd.Series,
    wdtgal_m: pd.Series,
    rrp_b: pd.Series,
) -> pd.Series:
    """
    Exact V4 Fed Net Liquidity (M1.2-04) in USD Billions with homogeneous H.4.1 weekly cut:
      Net Liquidity ($B) = (WALCL [$M] - WDTGAL [$M]) / 1000.0 - RRPONTSYD [$B]
    """
    if walcl_m.empty or wdtgal_m.empty or rrp_b.empty:
        return pd.Series(dtype=float, name="NET_LIQUIDITY_B")
    df = pd.DataFrame({"walcl": walcl_m, "tga": wdtgal_m}).dropna()
    if df.empty:
        return pd.Series(dtype=float, name="NET_LIQUIDITY_B")
    rrp_aligned = rrp_b.reindex(df.index, method="ffill").bfill()
    net_b = ((df["walcl"] - df["tga"]) / 1000.0) - rrp_aligned
    net_b = net_b.dropna()
    net_b.name = "NET_LIQUIDITY_B"
    return net_b


def compute_primary_deficit_pct_gdp(
    fyfsgda188s: Optional[float],
    fyoigda188s: Optional[float],
) -> Optional[float]:
    """
    Exact V4 Federal Primary Deficit (% of GDP, M1.1-05):
      FYFSGDA188S = Total Federal Surplus/Deficit (% GDP, negative in deficit)
      FYOIGDA188S = Net Interest Outlays (% GDP, positive magnitude in FRED)
      Primary Deficit (% GDP, positive = deficit) = -(FYFSGDA188S + abs(FYOIGDA188S))
    Example: total deficit -6.4% and net interest outlays +3.1% -> primary deficit +3.3%.
    """
    if fyfsgda188s is None or fyoigda188s is None:
        return None
    if not (math.isfinite(fyfsgda188s) and math.isfinite(fyoigda188s)):
        return None
    return round(-(float(fyfsgda188s) + abs(float(fyoigda188s))), 2)


def compute_excess_cape_yield_pct(
    shiller_cape: Optional[float],
    tips_10y_real_pct: Optional[float],
) -> Optional[float]:
    """Excess CAPE Yield (ECY = 1 / CAPE - DFII10), expressed in percentage points."""
    if shiller_cape is None or tips_10y_real_pct is None:
        return None
    if not (math.isfinite(shiller_cape) and math.isfinite(tips_10y_real_pct)) or shiller_cape <= 0.0:
        return None
    return round((100.0 / float(shiller_cape)) - float(tips_10y_real_pct), 2)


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
        """Fetches all V4 FRED macro series in parallel with a 2-hour atomic JSON disk cache."""
        specs = [
            ("GDPC1", 5, 6),
            ("LB0000031Q020SBEA", 5, 6),
            ("GDP", 5, 6),
            ("CPIAUCSL", 5, 6),
            ("PCEPILFE", 5, 6),
            ("DFF", 3, 6),
            ("FEDFUNDS", 5, 6),
            ("DFII10", 4, 6),
            ("FYFSGDA188S", 8, 6),
            ("FYOIGDA188S", 8, 6),
            ("FYGFGDQ188S", 8, 6),
            ("GFDEBTN", 5, 6),
            ("UNRATE", 5, 6),
            ("CIVPART", 5, 6),
            ("SAHMREALTIME", 4, 6),
            ("PAYEMS", 5, 6),
            ("ICSA", 3, 6),
            ("CCSA", 3, 6),
            ("IURSA", 3, 6),
            ("T10Y3M", 4, 6),
            ("T10Y2Y", 4, 6),
            ("THREEFYTP10", 4, 6),
            ("T5YIFR", 4, 6),
            ("DTB3", 3, 6),
            ("DGS3MO", 3, 6),
            ("DGS1", 3, 6),
            ("DGS2", 4, 6),
            ("DGS5", 3, 6),
            ("DGS10", 4, 6),
            ("DGS30", 3, 6),
            ("WALCL", 4, 6),
            ("WDTGAL", 4, 6),
            ("RRPONTSYD", 4, 6),
            ("WRESBAL", 4, 6),
            ("SOFR", 3, 6),
            ("IORB", 3, 6),
            ("M2SL", 5, 6),
            ("DTWEXBGS", 4, 6),
            ("DTWEXEMEGS", 4, 6),
            ("BAMLH0A0HYM2", 3, 4),
            ("BAMLC0A0CM", 3, 4),
            ("NFCI", 4, 6),
            ("DRTSCILM", 5, 6),
            ("VIXCLS", 3, 6),
            ("IPMAN", 3, 6),
            ("GACDFSA066MSFRBPHI", 3, 6),
            ("GACDISA066MSFRBNY", 3, 6),
            ("NOIDSA066MSFRBPHI", 3, 6),
            ("IVDFSA066MSFRBPHI", 3, 6),
            ("PCES", 4, 6),
            ("CFNAI", 3, 6),
        ]
        if os.path.exists(_MACRO_CACHE_PATH):
            try:
                if (time.time() - os.path.getmtime(_MACRO_CACHE_PATH)) < _MACRO_CACHE_TTL_SEC:
                    with open(_MACRO_CACHE_PATH, "r", encoding="utf-8") as fh:
                        raw_map = json.load(fh)
                    if isinstance(raw_map, dict) and raw_map.get("__cache_version__") == _MACRO_CACHE_VERSION:
                        out_cached: Dict[str, pd.Series] = {}
                        for sid, _, _ in specs:
                            pairs = raw_map.get(sid) or []
                            if pairs:
                                idx = pd.to_datetime([p[0] for p in pairs])
                                vals = [float(p[1]) for p in pairs]
                                out_cached[sid] = pd.Series(vals, index=idx, name=sid)
                        if len(out_cached) >= 24 and "WALCL" in out_cached and "WDTGAL" in out_cached:
                            return out_cached
            except Exception:
                pass

        out: Dict[str, pd.Series] = {}

        def _fetch_one(spec_tuple):
            sid, yrs, tm = spec_tuple
            return sid, self._fetch_fred_series(sid, yrs, timeout=tm)

        with ThreadPoolExecutor(max_workers=10) as pool:
            for sid, ser in pool.map(_fetch_one, specs):
                out[sid] = ser

        non_empty: Dict[str, Any] = {
            sid: [[dt.strftime("%Y-%m-%d"), float(val)] for dt, val in ser.items()]
            for sid, ser in out.items()
            if not ser.empty
        }
        if len(non_empty) >= 5:
            non_empty["__cache_version__"] = _MACRO_CACHE_VERSION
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

        fred_map = self._load_fred_batch_parallel()

        def _g(sid: str) -> pd.Series:
            return fred_map.get(sid, pd.Series(dtype=float, name=sid))

        gdpc1, pdfp, gdp_nom = _g("GDPC1"), _g("LB0000031Q020SBEA"), _g("GDP")
        cpi, pce_core = _g("CPIAUCSL"), _g("PCEPILFE")
        dff, fedfunds, dfii10 = _g("DFF"), _g("FEDFUNDS"), _g("DFII10")
        fy_bal, fy_int, fy_pub_debt, debt_nom = _g("FYFSGDA188S"), _g("FYOIGDA188S"), _g("FYGFGDQ188S"), _g("GFDEBTN")
        unrate, civpart, sahm_rt = _g("UNRATE"), _g("CIVPART"), _g("SAHMREALTIME")
        payems, icsa, ccsa, iursa = _g("PAYEMS"), _g("ICSA"), _g("CCSA"), _g("IURSA")
        t10y3m, t10y2y, acmtp10, t5yifr = _g("T10Y3M"), _g("T10Y2Y"), _g("THREEFYTP10"), _g("T5YIFR")
        dgs3m = _g("DGS3MO") if not _g("DGS3MO").empty else _g("DTB3")
        dgs1, dgs2, dgs5, dgs10, dgs30 = _g("DGS1"), _g("DGS2"), _g("DGS5"), _g("DGS10"), _g("DGS30")
        walcl, wdtgal, rrp, wresbal = _g("WALCL"), _g("WDTGAL"), _g("RRPONTSYD"), _g("WRESBAL")
        sofr, iorb = _g("SOFR"), _g("IORB")
        m2sl = _g("M2SL")
        dtwex_b, dtwex_em = _g("DTWEXBGS"), _g("DTWEXEMEGS")
        hy_oas, ig_oas = _g("BAMLH0A0HYM2"), _g("BAMLC0A0CM")
        nfci, sloos, vixcls = _g("NFCI"), _g("DRTSCILM"), _g("VIXCLS")
        ipman, philly_mfg, ny_mfg = _g("IPMAN"), _g("GACDFSA066MSFRBPHI"), _g("GACDISA066MSFRBNY")
        philly_no, philly_inv = _g("NOIDSA066MSFRBPHI"), _g("IVDFSA066MSFRBPHI")
        pce_serv, cfnai = _g("PCES"), _g("CFNAI")

        # Yahoo Finance Macro Markets (DXY, Gold, DBC, S&P 500 — NO Copper/Gold HG1!/GC1!)
        yf_map = {"DXY": "DX-Y.NYB", "GOLD": "GC=F", "DBC": "DBC", "SP500": "^GSPC"}
        yf_series: Dict[str, pd.Series] = {}
        try:
            from core.live_quant_fetcher import close_yfinance_thread_caches

            yf_df = yf.download(list(yf_map.values()), period="2y", interval="1d", progress=False, threads=False)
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
        # 1.1 COINCIDENT & LAGGING INDICATORS (M1.1-01 .. M1.1-10)
        # ======================================================================
        real_gdp_yoy = _compute_pct_yoy(gdpc1, 4)
        real_gdp_qoq_saar = (
            round((((float(gdpc1.iloc[-1]) / float(gdpc1.iloc[-2])) ** 4) - 1.0) * 100.0, 2)
            if len(gdpc1) >= 2 and float(gdpc1.iloc[-2]) > 0
            else None
        )
        curr_gdp_t: Optional[float] = round(float(gdp_nom.iloc[-1]) / 1000.0, 2) if not gdp_nom.empty else None
        if len(pdfp) >= 2 and float(pdfp.iloc[-2]) > 0.0 and abs(float(pdfp.iloc[-1])) > 100.0:
            pdfp_qoq_saar: Optional[float] = round((((float(pdfp.iloc[-1]) / float(pdfp.iloc[-2])) ** 4) - 1.0) * 100.0, 2)
        elif not pdfp.empty and abs(float(pdfp.iloc[-1])) <= 100.0:
            pdfp_qoq_saar = round(float(pdfp.iloc[-1]), 2)
        else:
            pdfp_qoq_saar = None
        if real_gdp_yoy is None and curr_gdp_t is None:
            _mark_unavail("gdp", "FRED GDPC1 / GDP unavailable")
        if pdfp_qoq_saar is None:
            _mark_unavail("pdfp", "FRED LB0000031Q020SBEA (PDFP) unavailable")

        curr_cpi: Optional[float] = round(float(cpi.iloc[-1]), 1) if not cpi.empty else None
        cpi_yoy = _compute_pct_yoy(cpi, 12)
        cpi_3m_saar = _compute_3m_saar(cpi)
        if curr_cpi is None:
            _mark_unavail("cpi", "FRED CPIAUCSL unavailable")

        core_pce_yoy = _compute_pct_yoy(pce_core, 12)
        core_pce_3m_saar = _compute_3m_saar(pce_core)
        if core_pce_yoy is None:
            _mark_unavail("core_pce", "FRED PCEPILFE unavailable")

        ff_ser = dff if not dff.empty else fedfunds
        curr_ff: Optional[float] = round(float(ff_ser.iloc[-1]), 2) if not ff_ser.empty else None
        ff_1y_chg: Optional[float] = (
            round(float(fedfunds.iloc[-1] - fedfunds.iloc[-13]), 2) if len(fedfunds) >= 13 else None
        )
        tips_10y_real: Optional[float] = round(float(dfii10.iloc[-1]), 2) if not dfii10.empty else None
        real_rate_ex_post: Optional[float] = (
            round(curr_ff - core_pce_yoy, 2)
            if (curr_ff is not None and core_pce_yoy is not None)
            else None
        )
        if curr_ff is None:
            _mark_unavail("fed_funds_rate_pct", "FRED DFF / FEDFUNDS unavailable")

        # M1.1-05 Primary Deficit & Debt Held by Public (% GDP)
        fy_bal_val = float(fy_bal.iloc[-1]) if not fy_bal.empty else None
        fy_int_val = float(fy_int.iloc[-1]) if not fy_int.empty else None
        primary_deficit_pct_gdp = compute_primary_deficit_pct_gdp(fy_bal_val, fy_int_val)
        debt_held_public_pct_gdp: Optional[float] = round(float(fy_pub_debt.iloc[-1]), 1) if not fy_pub_debt.empty else None
        curr_debt_t: Optional[float] = round(float(debt_nom.iloc[-1]) / 1000000.0, 2) if not debt_nom.empty else None
        debt_to_gdp = (
            debt_held_public_pct_gdp
            if debt_held_public_pct_gdp is not None
            else (round((curr_debt_t / curr_gdp_t) * 100.0, 1) if (curr_debt_t is not None and curr_gdp_t and curr_gdp_t > 0) else None)
        )
        if primary_deficit_pct_gdp is None:
            _mark_unavail("primary_deficit_pct_gdp", "FRED FYFSGDA188S / FYOIGDA188S unavailable")

        curr_unrate: Optional[float] = round(float(unrate.iloc[-1]), 2) if not unrate.empty else None
        unrate_1y_chg: Optional[float] = (
            round(float(unrate.iloc[-1] - unrate.iloc[-13]), 2) if len(unrate) >= 13 else None
        )
        curr_civpart: Optional[float] = round(float(civpart.iloc[-1]), 2) if not civpart.empty else None
        if curr_unrate is None:
            _mark_unavail("unemployment_rate", "FRED UNRATE unavailable")

        # Format basic_metrics table rows (strictly honest "N/A" when offline)
        if real_gdp_yoy is not None or curr_gdp_t is not None:
            g_lbl = f"Real YoY {real_gdp_yoy:+.2f}%" if real_gdp_yoy is not None else (f"USD {curr_gdp_t:.2f}T")
            p_lbl = f"PDFP {pdfp_qoq_saar:+.2f}% QoQ SAAR" if pdfp_qoq_saar is not None else "PDFP N/A"
            gdp_read = (
                "Resilient Private Demand"
                if (real_gdp_yoy is not None and real_gdp_yoy > 2.0 and (pdfp_qoq_saar is None or pdfp_qoq_saar > 1.5))
                else ("Slowdown / Inventory Noise Check" if (real_gdp_yoy is not None and real_gdp_yoy >= 0.0) else "Contraction Risk")
            )
            basic_gdp = {"Indicator": "M1.1-01 Real GDP (GDPC1) & PDFP", "Current Value": f"{g_lbl} | {p_lbl}", "Rate / Change": f"QoQ SAAR {real_gdp_qoq_saar:+.2f}%" if real_gdp_qoq_saar is not None else "N/A", "Benchmark Reference": "GDPC1 YoY > +2.0% & PDFP > +1.5%", "Institutional Reading": gdp_read}
        else:
            basic_gdp = {"Indicator": "M1.1-01 Real GDP (GDPC1) & PDFP", "Current Value": "N/A", "Rate / Change": "N/A", "Benchmark Reference": "GDPC1 YoY > +2.0% & PDFP > +1.5%", "Institutional Reading": "Unavailable (FRED offline)"}

        basic_metrics = [
            basic_gdp,
            {
                "Indicator": "M1.1-02 CPI Headline (CPIAUCSL)",
                "Current Value": f"{curr_cpi:.1f} pts ({cpi_yoy:.2f}% YoY)" if (curr_cpi is not None and cpi_yoy is not None) else "N/A",
                "Rate / Change": f"3M SAAR {cpi_3m_saar:+.2f}%" if cpi_3m_saar is not None else "N/A",
                "Benchmark Reference": "YoY 1.5%–2.5% | 3M SAAR <= 2.8%",
                "Institutional Reading": "N/A" if cpi_yoy is None else ("Anchored (Green)" if 1.5 <= cpi_yoy <= 2.5 and (cpi_3m_saar is None or cpi_3m_saar <= 2.8) else ("Disinflation / Elevated" if cpi_yoy <= 3.5 else "Inflation Shock / Red")),
            },
            {
                "Indicator": "M1.1-03 Core PCE (PCEPILFE)",
                "Current Value": f"{core_pce_yoy:.2f}% YoY" if core_pce_yoy is not None else "N/A",
                "Rate / Change": f"3M SAAR {core_pce_3m_saar:+.2f}%" if core_pce_3m_saar is not None else "N/A",
                "Benchmark Reference": "YoY 1.5%–2.5% | 3M SAAR <= 2.6%",
                "Institutional Reading": "N/A" if core_pce_yoy is None else ("On Target (Green)" if 1.5 <= core_pce_yoy <= 2.5 else ("Sticky (Amber)" if core_pce_yoy <= 3.0 else "Unanchored (Red)")),
            },
            {
                "Indicator": "M1.1-04 Fed Funds & Real Rates (DFF / DFII10)",
                "Current Value": f"DFF {curr_ff:.2f}% | TIPS10Y {tips_10y_real:.2f}%" if (curr_ff is not None and tips_10y_real is not None) else (f"DFF {curr_ff:.2f}%" if curr_ff is not None else "N/A"),
                "Rate / Change": f"Ex-Post Real {real_rate_ex_post:+.2f}%" if real_rate_ex_post is not None else (f"{ff_1y_chg:+.2f} pp (12m)" if ff_1y_chg is not None else "N/A"),
                "Benchmark Reference": "Ex-post +0.5% to +1.5% | Restrictive > +2.0%",
                "Institutional Reading": "N/A" if real_rate_ex_post is None else ("Balanced" if 0.5 <= real_rate_ex_post <= 1.5 else ("Prolonged Tightening" if real_rate_ex_post > 2.0 else "Accommodative / Watch")),
            },
            {
                "Indicator": "M1.1-05 Primary Deficit & Debt Held by Public",
                "Current Value": f"Deficit {primary_deficit_pct_gdp:.2f}% GDP" if primary_deficit_pct_gdp is not None else "N/A",
                "Rate / Change": f"Public Debt {debt_held_public_pct_gdp:.1f}% GDP" if debt_held_public_pct_gdp is not None else "N/A",
                "Benchmark Reference": "Primary Deficit < 3.0% | Red > 5.0% & Debt > 100%",
                "Institutional Reading": "N/A" if primary_deficit_pct_gdp is None else ("Contained Fiscal" if primary_deficit_pct_gdp < 3.0 else ("Elevated Deficit" if primary_deficit_pct_gdp <= 5.0 else "Structural Fiscal Dominance (Red)")),
            },
            {
                "Indicator": "M1.1-06 Unemployment Rate (U-3 / CIVPART)",
                "Current Value": f"{curr_unrate:.2f}%" if curr_unrate is not None else "N/A",
                "Rate / Change": f"{unrate_1y_chg:+.2f} pp (12m)" if unrate_1y_chg is not None else "N/A",
                "Benchmark Reference": "< 4.3% Green | 4.3%–5.0% Amber | > 5.0% Red",
                "Institutional Reading": "N/A" if curr_unrate is None else ("Tight / Healthy" if curr_unrate < 4.3 else ("Cooling / Watch" if curr_unrate <= 5.0 else "Labor Deterioration")),
            },
        ]

        # M1.1-07 Sahm's Rule + M1.1-08 PAYEMS (3M/6M SMA) + M1.1-09 ICSA (4W) / CCSA
        unrate_ma3: Optional[float] = round(float(unrate.rolling(3).mean().iloc[-1]), 2) if len(unrate) >= 3 else None
        unrate_12m_min: Optional[float] = round(float(unrate.iloc[-12:].min()), 2) if len(unrate) >= 12 else None
        sahm_val: Optional[float] = (
            round(float(sahm_rt.iloc[-1]), 2)
            if not sahm_rt.empty
            else (round(unrate_ma3 - unrate_12m_min, 2) if (unrate_ma3 is not None and unrate_12m_min is not None) else None)
        )
        sahm_triggered: Optional[bool] = (sahm_val >= 0.50) if sahm_val is not None else None
        if sahm_val is None:
            _mark_unavail("sahm_current_pct", "FRED SAHMREALTIME / UNRATE unavailable")

        payems_diff = payems.diff() if len(payems) >= 2 else pd.Series(dtype=float)
        payroll_mom_k: Optional[float] = round(float(payems_diff.iloc[-1]), 1) if not payems_diff.empty else None
        payroll_3m_avg_k: Optional[float] = round(float(payems_diff.iloc[-3:].mean()), 1) if len(payems_diff) >= 3 else None
        payroll_6m_avg_k: Optional[float] = round(float(payems_diff.iloc[-6:].mean()), 1) if len(payems_diff) >= 6 else None
        payroll_neg_or_zero: Optional[bool] = (
            (payroll_3m_avg_k <= 0.0) if payroll_3m_avg_k is not None else ((payroll_mom_k <= 0.0) if payroll_mom_k is not None else None)
        )
        if payroll_mom_k is None:
            _mark_unavail("payroll_mom_thousands", "FRED PAYEMS unavailable")

        icsa_curr: Optional[int] = int(round(float(icsa.iloc[-1]))) if not icsa.empty else None
        icsa_ma4: Optional[int] = int(round(float(icsa.rolling(4).mean().iloc[-1]))) if len(icsa) >= 4 else None
        icsa_ma12: Optional[int] = int(round(float(icsa.rolling(12).mean().iloc[-1]))) if len(icsa) >= 12 else None
        ccsa_curr: Optional[int] = int(round(float(ccsa.iloc[-1]))) if not ccsa.empty else None
        icsa_growing: Optional[bool] = (
            (icsa_ma4 > (icsa_ma12 * 1.03)) if (icsa_ma4 is not None and icsa_ma12 is not None) else None
        )
        if icsa_curr is None:
            _mark_unavail("icsa_current", "FRED ICSA unavailable")

        # M1.1-10 SOS Indicator (V4 EXACT: 26-week SMA of IURSA minus 52-week min >= 0.20 pp)
        ins_ma26: Optional[float] = round(float(iursa.rolling(26).mean().iloc[-1]), 3) if len(iursa) >= 26 else None
        ins_52w_min: Optional[float] = round(float(iursa.iloc[-52:].min()), 3) if len(iursa) >= 52 else None
        sos_val: Optional[float] = (
            round(max(0.0, ins_ma26 - ins_52w_min), 3)
            if (ins_ma26 is not None and ins_52w_min is not None)
            else None
        )
        sos_recession: Optional[bool] = (sos_val >= 0.20) if sos_val is not None else None
        if sos_val is None:
            _mark_unavail("sos_current", "FRED IURSA insufficient (< 52 weeks) for 26w SOS Indicator")

        sos_indicator = {
            "sos_current": sos_val,
            "insured_unemp_26w_ma": ins_ma26,
            "insured_unemp_52w_min": ins_52w_min,
            "reference_limit": ">= 0.20 pp = Recession (26w SMA - 52w min)",
            "is_recession": sos_recession,
            "status": (
                "N/A (FRED IURSA Unavailable)"
                if sos_val is None
                else ("RECESSION SIGNALED (>= 0.20 pp)" if sos_recession else ("WATCH (0.10–0.20 pp)" if sos_val >= 0.10 else f"SAFE ZONE ({sos_val:.3f} < 0.10 pp)"))
            ),
        }

        sahm_confirmed = bool(sahm_triggered and (payroll_neg_or_zero or sos_recession))
        if sahm_val is None or payroll_mom_k is None or icsa_growing is None:
            sahm_verdict = "N/A (Incomplete FRED SAHMREALTIME / PAYEMS / ICSA Data)"
        elif sahm_confirmed:
            sahm_verdict = "CONFIRMED RECESSION (Sahm >= 0.50 pp + Payroll <= 0 or SOS >= 0.20 pp)"
        elif sahm_triggered:
            sahm_verdict = "UNCONFIRMED TRIGGER (Sahm >= 0.50 pp, but Payroll Positive / SOS Safe)"
        else:
            sahm_verdict = f"NO RECESSION SIGNAL (Sahm {sahm_val:+.2f} pp < 0.50 | Payroll 3M {payroll_3m_avg_k or payroll_mom_k:+.0f}k)"

        sahm_paired = {
            "sahm_current_pct": sahm_val,
            "unrate_3m_ma_pct": unrate_ma3,
            "unrate_12m_min_pct": unrate_12m_min,
            "civpart_pct": curr_civpart,
            "sahm_reference": "< 0.30 Green | 0.30–0.49 Amber | >= 0.50 pp Trigger",
            "sahm_triggered": sahm_triggered,
            "payroll_mom_thousands": payroll_mom_k,
            "payroll_3m_avg_thousands": payroll_3m_avg_k,
            "payroll_6m_avg_thousands": payroll_6m_avg_k,
            "payroll_status": (
                "N/A (FRED PAYEMS Unavailable)"
                if payroll_mom_k is None
                else ("NEGATIVE/ZERO (Recessionary)" if payroll_neg_or_zero else f"POSITIVE (3M Avg {payroll_3m_avg_k or payroll_mom_k:+.0f}k)")
            ),
            "payroll_negative_or_zero": payroll_neg_or_zero,
            "icsa_current": icsa_curr,
            "icsa_4w_ma": icsa_ma4,
            "icsa_12w_ma": icsa_ma12,
            "ccsa_current": ccsa_curr,
            "icsa_growing": icsa_growing,
            "icsa_trend_status": (
                "N/A (FRED ICSA Unavailable)"
                if icsa_growing is None
                else ("RISING (Accelerating Layoffs)" if icsa_growing else f"CONTAINED ({icsa_ma4:,} 4W MA)")
            ),
            "paired_verdict": sahm_verdict,
        }

        # ======================================================================
        # 1.2 LEADING INDICATORS, LIQUIDITY & MACRO PRICING (M1.2-01 .. M1.2-13)
        # ======================================================================
        ipman_yoy = _compute_pct_yoy(ipman, 12)
        if not philly_mfg.empty and not ny_mfg.empty:
            mfg_common = philly_mfg.index.intersection(ny_mfg.index)
            avg_diff = 0.5 * (philly_mfg.loc[mfg_common] + ny_mfg.loc[mfg_common]) if len(mfg_common) >= 6 else philly_mfg
            pmi_mfg_series = (50.0 + 0.25 * avg_diff).clip(25.0, 75.0).iloc[-24:]
        elif not philly_mfg.empty:
            pmi_mfg_series = (50.0 + 0.25 * philly_mfg).clip(25.0, 75.0).iloc[-24:]
        elif not ny_mfg.empty:
            pmi_mfg_series = (50.0 + 0.25 * ny_mfg).clip(25.0, 75.0).iloc[-24:]
        elif len(ipman) >= 13:
            pmi_mfg_series = (50.0 + (ipman.pct_change(12).dropna() * 100.0).iloc[-24:]).clip(30.0, 70.0)
        else:
            pmi_mfg_series = pd.Series(dtype=float, name="PMI_Manufacturing")
        pmi_mfg_series.name = "PMI_Manufacturing"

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
        prev_3m_pmi_serv: Optional[float] = round(float(pmi_serv_series.iloc[-4]), 1) if len(pmi_serv_series) >= 4 else None
        curr_pmi_mfg: Optional[float] = round(float(pmi_mfg_series.iloc[-1]), 1) if not pmi_mfg_series.empty else None
        no_inv_spread: Optional[float] = (
            round(float(philly_no.iloc[-1]) - float(philly_inv.iloc[-1]), 1)
            if (not philly_no.empty and not philly_inv.empty)
            else None
        )
        if curr_pmi_serv is None:
            _mark_unavail("pmi_services_current", "FRED PCES unavailable")
        if curr_pmi_mfg is None:
            _mark_unavail("pmi_manufacturing_current", "FRED Regional Mfg / IPMAN unavailable")

        services_gt_mfg = (curr_pmi_serv > curr_pmi_mfg) if (curr_pmi_serv is not None and curr_pmi_mfg is not None) else None
        spread_serv_mfg = round(curr_pmi_serv - curr_pmi_mfg, 2) if (curr_pmi_serv is not None and curr_pmi_mfg is not None) else None
        pmi_falling = (curr_pmi_serv < prev_3m_pmi_serv) if (curr_pmi_serv is not None and prev_3m_pmi_serv is not None) else None
        is_sweet_spot = ((50.0 < curr_pmi_serv < 58.0) and bool(pmi_falling)) if (curr_pmi_serv is not None and pmi_falling is not None) else None

        pmi_analysis = {
            "pmi_services_current": curr_pmi_serv,
            "pmi_Services_3m_ago": prev_3m_pmi_serv,
            "pmi_manufacturing_current": curr_pmi_mfg,
            "new_orders_minus_inventories_spread": no_inv_spread,
            "services_gt_manufacturing": services_gt_mfg,
            "services_vs_mfg_spread": spread_serv_mfg,
            "sweet_spot_active": is_sweet_spot,
            "expansion_line": 50.0,
            "inflation_risk_line": 60.0,
            "fred_ipman_yoy_pct": ipman_yoy,
            "pmi_data_source": "FRED Regional Mfg (Philly+NY) / PCE Services Diffusion Proxy" if (not pmi_mfg_series.empty or not pmi_serv_series.empty) else "UNAVAILABLE",
            "automated_insight": (
                "N/A (FRED Diffusion Proxy Unavailable)"
                if curr_pmi_serv is None
                else ("ACTIVE SWEET SPOT (50–58 easing)" if is_sweet_spot else ("OVERHEATING (> 60)" if curr_pmi_serv > 60.0 else ("EXPANSION (> 50)" if curr_pmi_serv > 50.0 else "CONTRACTION (< 50)")))
            ),
        }

        # M1.2-02 & M1.2-03 Yield Curve (T10Y3M primary + T10Y2Y + THREEFYTP10 ACM Term Premium)
        y3m_val: Optional[float] = round(float(dgs3m.iloc[-1]), 2) if not dgs3m.empty else None
        y1_val: Optional[float] = round(float(dgs1.iloc[-1]), 2) if not dgs1.empty else None
        y2_val: Optional[float] = round(float(dgs2.iloc[-1]), 2) if not dgs2.empty else None
        y5_val: Optional[float] = round(float(dgs5.iloc[-1]), 2) if not dgs5.empty else None
        y10_val: Optional[float] = round(float(dgs10.iloc[-1]), 2) if not dgs10.empty else None
        y30_val: Optional[float] = round(float(dgs30.iloc[-1]), 2) if not dgs30.empty else None
        acm_tp10: Optional[float] = round(float(acmtp10.iloc[-1]), 2) if not acmtp10.empty else None
        t5yifr_val: Optional[float] = round(float(t5yifr.iloc[-1]), 2) if not t5yifr.empty else None

        if y2_val is None:
            _mark_unavail("us2y_pct", "FRED DGS2 unavailable")
        if y10_val is None:
            _mark_unavail("us10y_pct", "FRED DGS10 unavailable")

        if not t10y2y.empty:
            spread_series = t10y2y.copy()
            spread_series.name = "SPREAD_10Y_2Y"
            curr_spread: Optional[float] = round(float(t10y2y.iloc[-1]), 3)
        elif not dgs10.empty and not dgs2.empty:
            common_idx = dgs10.index.intersection(dgs2.index)
            spread_series = (dgs10.loc[common_idx] - dgs2.loc[common_idx]).dropna() if len(common_idx) > 0 else pd.Series(dtype=float)
            spread_series.name = "SPREAD_10Y_2Y"
            curr_spread = round(float(dgs10.iloc[-1]) - float(dgs2.iloc[-1]), 3)
        else:
            spread_series = pd.Series(dtype=float, name="SPREAD_10Y_2Y")
            curr_spread = None

        spread_10y_3m_pct: Optional[float] = (
            round(float(t10y3m.iloc[-1]), 3)
            if not t10y3m.empty
            else (round(y10_val - y3m_val, 3) if (y10_val is not None and y3m_val is not None) else None)
        )
        spread_10y_3m_bps: Optional[float] = round(spread_10y_3m_pct * 100.0, 1) if spread_10y_3m_pct is not None else None
        spread_bps: Optional[float] = round(curr_spread * 100.0, 1) if curr_spread is not None else None

        if spread_bps is None:
            _mark_unavail("spread_10y_2y_bps", "FRED T10Y2Y / DGS10-DGS2 unavailable")

        min_spread_2y = float(spread_series.min()) if not spread_series.empty else None
        uninversion_occurred = ((min_spread_2y < -0.25) and (curr_spread >= 0.0)) if (min_spread_2y is not None and curr_spread is not None) else None

        delta_2y_bps = round(float(dgs2.iloc[-1] - dgs2.iloc[-min(60, len(dgs2) - 1)]) * 100.0, 1) if len(dgs2) > 6 else None
        delta_10y_bps = round(float(dgs10.iloc[-1] - dgs10.iloc[-min(60, len(dgs10) - 1)]) * 100.0, 1) if len(dgs10) > 6 else None

        if delta_2y_bps is None or delta_10y_bps is None:
            ends_quality, ends_insight = "N/A (Unavailable)", "N/A (FRED DGS2/DGS10 history insufficient)"
        elif delta_10y_bps > 40.0 and abs(delta_2y_bps) <= 15.0:
            ends_quality, ends_insight = "Bear Steepening (Red)", "Fiscal/inflationary long-end surge (+40 bps) — update DCF rf_t immediately"
        elif delta_2y_bps < 0 and delta_2y_bps < (delta_10y_bps - 5.0):
            ends_quality, ends_insight = "Bull Steepening (Green)", "Short end easing faster than long end"
        elif delta_2y_bps > delta_10y_bps:
            ends_quality, ends_insight = "Bear Flattening (Amber)", "Monetary tightening pricing on front end"
        else:
            ends_quality, ends_insight = "Neutral / Parallel", "Monitor curve velocity & ACM term premium"

        yield_curve = {
            "vertices": {"3M": y3m_val, "1Y": y1_val, "2Y": y2_val, "5Y": y5_val, "10Y": y10_val, "30Y": y30_val},
            "us3m_pct": y3m_val,
            "us2y_pct": y2_val,
            "us10y_pct": y10_val,
            "spread_10y_3m_pct": spread_10y_3m_pct,
            "spread_10y_3m_bps": spread_10y_3m_bps,
            "spread_10y_2y_pct": curr_spread,
            "spread_10y_2y_bps": spread_bps,
            "acm_term_premium_10y_pct": acm_tp10,
            "breakeven_5y5y_t5yifr_pct": t5yifr_val,
            "curve_classification": (
                "N/A"
                if spread_10y_3m_bps is None and spread_bps is None
                else (
                    "Normal Positive (+50 to +200 bps)"
                    if (spread_10y_3m_bps or spread_bps or 0.0) >= 50.0
                    else ("Inverted (< -25 bps)" if (spread_10y_3m_bps or spread_bps or 0.0) < -25.0 else "Flat (-25 to +50 bps)")
                )
            ),
            "uninversion_alert": uninversion_occurred,
            "uninversion_note": (
                "N/A"
                if uninversion_occurred is None
                else ("ACTIVE BULL/POST-INVERSION UNINVERSION — Check Sahm/ICSA/HY OAS" if uninversion_occurred else "No recent uninversion trigger")
            ),
            "delta_60d_2y_bps": delta_2y_bps,
            "delta_60d_10y_bps": delta_10y_bps,
            "ends_dynamics_quality": ends_quality,
            "ends_dynamics_insight": ends_insight,
        }

        # M1.2-04 Net Liquidity (USD BILLIONS — fixes 1,000x unit mismatch!)
        net_liq_s = _compute_net_liquidity_series_b(walcl, wdtgal, rrp)
        net_liq_b: Optional[float] = round(float(net_liq_s.iloc[-1]), 1) if not net_liq_s.empty else None
        net_liq_3m_chg = _compute_pct_yoy(net_liq_s, 13)
        wresbal_b: Optional[float] = round(float(wresbal.iloc[-1]) / 1000.0, 1) if not wresbal.empty else None
        sofr_val: Optional[float] = round(float(sofr.iloc[-1]), 2) if not sofr.empty else None
        iorb_val: Optional[float] = round(float(iorb.iloc[-1]), 2) if not iorb.empty else None
        sofr_iorb_bps: Optional[float] = (
            round((sofr_val - iorb_val) * 100.0, 1) if (sofr_val is not None and iorb_val is not None) else None
        )
        if net_liq_b is None:
            _mark_unavail("net_liquidity_b", "FRED WALCL / WDTGAL / RRPONTSYD unavailable")

        fed_bs_t: Optional[float] = round(float(walcl.iloc[-1]) / 1_000_000.0, 3) if not walcl.empty else None
        fed_bs_3m_chg = _compute_pct_yoy(walcl, 13)
        fed_bs_yoy_chg = _compute_pct_yoy(walcl, 52)
        if fed_bs_t is None:
            _mark_unavail("fed_balance_sheet_trillions", "FRED WALCL unavailable")

        # M1.2-05 M2 Nominal & Real YoY
        m2_t: Optional[float] = round(float(m2sl.iloc[-1]) / 1000.0, 2) if not m2sl.empty else None
        m2_yoy_chg = _compute_pct_yoy(m2sl, 12)
        m2_3m_chg = _compute_pct_yoy(m2sl, 3)
        m2_real_yoy: Optional[float] = None
        if len(m2sl) >= 13 and len(cpi) >= 13:
            m2_df = pd.DataFrame({"m2": m2sl, "cpi": cpi}).dropna()
            if len(m2_df) >= 13:
                m2_real_s = m2_df["m2"] / m2_df["cpi"]
                m2_real_yoy = _compute_pct_yoy(m2_real_s, 12)
        if m2_t is None:
            _mark_unavail("m2_trillions", "FRED M2SL unavailable")

        # M1.2-06 Dollar Separation: DXY (level & SMA200) vs DTWEXBGS / DTWEXEMEGS (YoY & % vs SMA200 ONLY)
        dxy_s = yf_series.get("DXY", pd.Series(dtype=float, name="DXY"))
        dxy_curr: Optional[float] = round(float(dxy_s.iloc[-1]), 2) if not dxy_s.empty else None
        dxy_sma200: Optional[float] = round(float(dxy_s.rolling(200).mean().iloc[-1]), 2) if len(dxy_s) >= 200 else None
        dxy_below_sma200: Optional[bool] = (dxy_curr < dxy_sma200) if (dxy_curr is not None and dxy_sma200 is not None) else None
        dxy_3m_chg = _compute_pct_yoy(dxy_s, 63) if len(dxy_s) > 63 else None
        if dxy_curr is None:
            _mark_unavail("dxy_current", "Yahoo Finance DX-Y.NYB unavailable")

        dtwex_em_yoy = _compute_pct_yoy(dtwex_em, 252) if len(dtwex_em) > 252 else (_compute_pct_yoy(dtwex_em, 12) if len(dtwex_em) >= 13 else None)
        dtwex_em_sma200 = float(dtwex_em.rolling(200).mean().iloc[-1]) if len(dtwex_em) >= 200 else None
        dtwex_em_vs_sma200_pct = (
            round(((float(dtwex_em.iloc[-1]) / dtwex_em_sma200) - 1.0) * 100.0, 2)
            if (dtwex_em_sma200 is not None and dtwex_em_sma200 > 0)
            else None
        )
        dtwex_b_yoy = _compute_pct_yoy(dtwex_b, 252) if len(dtwex_b) > 252 else None

        gold_s = yf_series.get("GOLD", pd.Series(dtype=float, name="GOLD"))
        gold_curr: Optional[float] = round(float(gold_s.iloc[-1]), 2) if not gold_s.empty else None
        gold_3m_chg = _compute_pct_yoy(gold_s, 63) if len(gold_s) > 63 else None

        dbc_s = yf_series.get("DBC", pd.Series(dtype=float, name="DBC"))
        dbc_curr: Optional[float] = round(float(dbc_s.iloc[-1]), 2) if not dbc_s.empty else None
        dbc_3m_chg = _compute_pct_yoy(dbc_s, 63) if len(dbc_s) > 63 else None

        sp_s = yf_series.get("SP500", pd.Series(dtype=float, name="SP500"))
        sp_curr: Optional[float] = round(float(sp_s.iloc[-1]), 2) if not sp_s.empty else None
        sp_3m_chg = _compute_pct_yoy(sp_s, 63) if len(sp_s) > 63 else None

        # M1.2-09 VIX/VIX3M & M1.2-11 MOVE (panic thermometers ONLY — never fundamental risk!)
        live_vix_fx: Dict[str, float] = {}
        cape_info: Dict[str, Any] = {}
        erp_info: Dict[str, Any] = {}
        try:
            from core.live_quant_fetcher import (
                fetch_damodaran_implied_erp,
                fetch_live_vix_and_fx,
                fetch_shiller_cape_series,
            )

            live_vix_fx = fetch_live_vix_and_fx() or {}
            cape_info = fetch_shiller_cape_series() or {}
            erp_info = fetch_damodaran_implied_erp(sp500_level=sp_curr, dgs10_pct=y10_val) or {}
        except Exception:
            pass

        vix_current: Optional[float] = live_vix_fx.get("vix_current")
        if vix_current is None and not vixcls.empty:
            vix_current = round(float(vixcls.iloc[-1]), 2)
        vix3m_current: Optional[float] = live_vix_fx.get("vix3m_current")
        vix_term_ratio: Optional[float] = live_vix_fx.get("vix_term_ratio")
        move_current: Optional[float] = live_vix_fx.get("move_current")
        usd_brl_fx: Optional[float] = live_vix_fx.get("usd_brl")

        if vix_current is None:
            _mark_unavail("vix_current", "Yahoo Finance ^VIX / FRED VIXCLS unavailable")
        if move_current is None:
            _mark_unavail("move_index", "Yahoo Finance ^MOVE unavailable")

        # M1.2-07 Implied ERP (Damodaran 2-Stage DCF — NO Fed Model!)
        implied_erp_pct: Optional[float] = erp_info.get("implied_erp_pct")
        implied_erp_source: str = str(erp_info.get("source") or "UNAVAILABLE")
        if implied_erp_pct is None:
            _mark_unavail("implied_erp_pct", "Damodaran / 2-Stage DCF Implied ERP unavailable")

        # M1.2-10 Shiller CAPE 20Y Percentile & Excess CAPE Yield (ECY = 1/CAPE - DFII10)
        shiller_cape_val: Optional[float] = cape_info.get("cape_current")
        cape_20y_pct: Optional[float] = cape_info.get("cape_20y_percentile_pct")
        excess_cape_yield_pct = compute_excess_cape_yield_pct(shiller_cape_val, tips_10y_real)
        if shiller_cape_val is None:
            _mark_unavail("shiller_cape", "Shiller CAPE / Multpl feed unavailable")

        # M1.2-08 HY & IG Corporate OAS (in % and bps)
        hy_oas_val: Optional[float] = round(float(hy_oas.iloc[-1]), 2) if not hy_oas.empty else None
        hy_oas_bps: Optional[float] = round(hy_oas_val * 100.0, 0) if hy_oas_val is not None else None
        ig_oas_val: Optional[float] = round(float(ig_oas.iloc[-1]), 2) if not ig_oas.empty else None
        ig_oas_bps: Optional[float] = round(ig_oas_val * 100.0, 0) if ig_oas_val is not None else None
        if hy_oas_val is None:
            _mark_unavail("hy_credit_spread_pct", "FRED BAMLH0A0HYM2 unavailable")
        if ig_oas_val is None:
            _mark_unavail("ig_credit_spread_pct", "FRED BAMLC0A0CM unavailable")

        # M1.2-12 NFCI & SLOOS (DRTSCILM)
        nfci_val: Optional[float] = round(float(nfci.iloc[-1]), 2) if not nfci.empty else None
        sloos_val: Optional[float] = round(float(sloos.iloc[-1]), 1) if not sloos.empty else None

        hy_regime = (
            "N/A (FRED HY OAS Unavailable)"
            if hy_oas_bps is None
            else (
                f"CREDIT PANIC / OPPORTUNITY ({hy_oas_bps:.0f} bps > 600 bps)"
                if hy_oas_bps > 600.0
                else (
                    f"STRESS ({hy_oas_bps:.0f} bps 450–600 bps)"
                    if hy_oas_bps > 450.0
                    else (f"HEALTHY ({hy_oas_bps:.0f} bps 300–450 bps)" if hy_oas_bps >= 300.0 else f"COMPLACENCY ({hy_oas_bps:.0f} bps < 300 bps)")
                )
            )
        )
        ig_regime = (
            "N/A (FRED IG OAS Unavailable)"
            if ig_oas_bps is None
            else (
                f"CREDIT STRESS ({ig_oas_bps:.0f} bps > 200 bps)"
                if ig_oas_bps > 200.0
                else (f"STRESS ({ig_oas_bps:.0f} bps 140–200 bps)" if ig_oas_bps > 140.0 else (f"HEALTHY ({ig_oas_bps:.0f} bps 90–140 bps)" if ig_oas_bps >= 90.0 else f"TIGHT ({ig_oas_bps:.0f} bps < 90 bps)"))
            )
        )

        m2_rising = (m2_yoy_chg > 0.0) if m2_yoy_chg is not None else None
        dxy_falling = (dxy_below_sma200 is True) if dxy_below_sma200 is not None else ((dxy_3m_chg < 0.0) if dxy_3m_chg is not None else None)
        positive_scenario_m2_dxy = (m2_rising and dxy_falling) if (m2_rising is not None and dxy_falling is not None) else None

        monetary_aggregates = {
            "fed_funds_rate_pct": curr_ff,
            "tips_10y_real_pct": tips_10y_real,
            "real_policy_rate_ex_post_pct": real_rate_ex_post,
            "vix_current": vix_current,
            "vix3m_current": vix3m_current,
            "vix_term_ratio": vix_term_ratio,
            "move_index": move_current,
            "usd_brl_fx": usd_brl_fx,
            "hy_credit_spread_pct": hy_oas_val,
            "hy_credit_spread_bps": hy_oas_bps,
            "hy_credit_regime": hy_regime,
            "hy_credit_source": "LIVE_FRED_BAMLH0A0HYM2" if hy_oas_val is not None else "UNAVAILABLE",
            "ig_credit_spread_pct": ig_oas_val,
            "ig_credit_spread_bps": ig_oas_bps,
            "ig_credit_regime": ig_regime,
            "ig_credit_source": "LIVE_FRED_BAMLC0A0CM" if ig_oas_val is not None else "UNAVAILABLE",
            "fed_balance_sheet_trillions": fed_bs_t,
            "fed_bs_3m_chg_pct": fed_bs_3m_chg,
            "fed_bs_yoy_chg_pct": fed_bs_yoy_chg,
            "net_liquidity_b": net_liq_b,
            "net_liquidity_3m_chg_pct": net_liq_3m_chg,
            "wresbal_b": wresbal_b,
            "sofr_pct": sofr_val,
            "iorb_pct": iorb_val,
            "sofr_iorb_spread_bps": sofr_iorb_bps,
            "qe_qt_status": (
                "N/A"
                if net_liq_3m_chg is None
                else ("Expanding (> +3% 3M)" if net_liq_3m_chg > 3.0 else ("Contracting (< -5% 3M)" if net_liq_3m_chg < -5.0 else "Neutral (-3% to +3% 3M)"))
            ),
            "m2_trillions": m2_t,
            "m2_3m_chg_pct": m2_3m_chg,
            "m2_yoy_chg_pct": m2_yoy_chg,
            "m2_real_yoy_pct": m2_real_yoy,
            "m2_rising": m2_rising,
            "dxy_current": dxy_curr,
            "dxy_sma200": dxy_sma200,
            "dxy_below_sma200": dxy_below_sma200,
            "dxy_3m_chg_pct": dxy_3m_chg,
            "dxy_falling": dxy_falling,
            "dtwex_broad_yoy_pct": dtwex_b_yoy,
            "dtwex_em_yoy_pct": dtwex_em_yoy,
            "dtwex_em_vs_sma200_pct": dtwex_em_vs_sma200_pct,
            "implied_erp_pct": implied_erp_pct,
            "implied_erp_source": implied_erp_source,
            "shiller_cape": shiller_cape_val,
            "cape_20y_percentile_pct": cape_20y_pct,
            "excess_cape_yield_pct": excess_cape_yield_pct,
            "nfci": nfci_val,
            "sloos_drtscilm_pct": sloos_val,
            "t5yifr_pct": t5yifr_val,
            "primary_deficit_pct_gdp": primary_deficit_pct_gdp,
            "debt_held_by_public_pct_gdp": debt_held_public_pct_gdp,
            "gold_usd": gold_curr,
            "gold_3m_chg_pct": gold_3m_chg,
            "commodities_dbc_usd": dbc_curr,
            "commodities_3m_chg_pct": dbc_3m_chg,
            "sp500_current": sp_curr,
            "sp500_level": sp_curr,
            "sp500_3m_chg_pct": sp_3m_chg,
            "positive_scenario_active": positive_scenario_m2_dxy,
            "scenario_verdict": (
                "N/A (M2 or DXY unavailable)"
                if positive_scenario_m2_dxy is None
                else ("Tailwind: M2 expanding & DXY < SMA200" if positive_scenario_m2_dxy else "Mixed / Tightening Dollar-Liquidity Regime")
            ),
        }

        v4_macro_indicators: Dict[str, Any] = {
            "M1.1-01": {"real_gdp_yoy_pct": real_gdp_yoy, "real_gdp_qoq_saar_pct": real_gdp_qoq_saar, "pdfp_qoq_saar_pct": pdfp_qoq_saar},
            "M1.1-02": {"cpi_yoy_pct": cpi_yoy, "cpi_3m_saar_pct": cpi_3m_saar},
            "M1.1-03": {"core_pce_yoy_pct": core_pce_yoy, "core_pce_3m_saar_pct": core_pce_3m_saar},
            "M1.1-04": {"dff_pct": curr_ff, "tips_10y_real_pct": tips_10y_real, "real_policy_rate_ex_post_pct": real_rate_ex_post},
            "M1.1-05": {"primary_deficit_pct_gdp": primary_deficit_pct_gdp, "debt_held_by_public_pct_gdp": debt_held_public_pct_gdp},
            "M1.1-06": {"unrate_pct": curr_unrate, "unrate_1y_chg_pp": unrate_1y_chg, "civpart_pct": curr_civpart},
            "M1.1-07": {"sahm_pp": sahm_val, "triggered": sahm_triggered},
            "M1.1-08": {"payroll_3m_avg_k": payroll_3m_avg_k, "payroll_6m_avg_k": payroll_6m_avg_k},
            "M1.1-09": {"icsa_4w_ma": icsa_ma4, "ccsa_curr": ccsa_curr},
            "M1.1-10": {"sos_pp": sos_val, "iursa_26w_ma": ins_ma26, "iursa_52w_min": ins_52w_min, "is_recession": sos_recession},
            "M1.2-01": {"pmi_services": curr_pmi_serv, "pmi_mfg": curr_pmi_mfg, "new_orders_minus_inventories": no_inv_spread},
            "M1.2-02": {"t10y3m_bps": spread_10y_3m_bps, "t10y2y_bps": spread_bps, "acm_tp10_pct": acm_tp10, "uninversion": uninversion_occurred},
            "M1.2-03": {"delta_60d_2y_bps": delta_2y_bps, "delta_60d_10y_bps": delta_10y_bps, "regime": ends_quality},
            "M1.2-04": {"net_liquidity_b": net_liq_b, "net_liquidity_3m_chg_pct": net_liq_3m_chg, "wresbal_b": wresbal_b, "sofr_iorb_bps": sofr_iorb_bps},
            "M1.2-05": {"m2_yoy_pct": m2_yoy_chg, "m2_real_yoy_pct": m2_real_yoy},
            "M1.2-06": {"dxy": dxy_curr, "dxy_sma200": dxy_sma200, "dtwex_em_yoy_pct": dtwex_em_yoy, "dtwex_em_vs_sma200_pct": dtwex_em_vs_sma200_pct},
            "M1.2-07": {"implied_erp_pct": implied_erp_pct, "source": implied_erp_source},
            "M1.2-08": {"hy_oas_bps": hy_oas_bps, "ig_oas_bps": ig_oas_bps},
            "M1.2-09": {"vix": vix_current, "vix_term_ratio": vix_term_ratio},
            "M1.2-10": {"shiller_cape": shiller_cape_val, "cape_20y_percentile_pct": cape_20y_pct, "ecy_pct": excess_cape_yield_pct},
            "M1.2-11": {"move_index": move_current},
            "M1.2-12": {"nfci": nfci_val, "sloos_drtscilm_pct": sloos_val},
            "M1.2-13": {"t5yifr_pct": t5yifr_val},
        }

        if sahm_val is None and spread_bps is None and net_liq_b is None:
            cycle_phase = "Macro Data Incomplete"
        elif sahm_confirmed:
            cycle_phase = "Recessionary Contraction (Sahm/SOS/Payroll Confirmed)"
        elif sos_recession:
            cycle_phase = "Labor Deterioration Warning (SOS >= 0.20 pp)"
        elif spread_10y_3m_bps is not None and spread_10y_3m_bps < -25.0:
            cycle_phase = "Late-Cycle Tightening (T10Y3M Inverted)"
        elif hy_oas_bps is not None and hy_oas_bps > 600.0:
            cycle_phase = "Acute Credit Stress (HY OAS > 600 bps — Opportunity Window)"
        else:
            cycle_phase = "Expansion / Normalizing Cycle"
            if implied_erp_pct is not None and implied_erp_pct < 3.2:
                cycle_phase += " • Compressed Implied ERP"
            elif implied_erp_pct is not None and implied_erp_pct >= 4.0:
                cycle_phase += " • Attractive Implied ERP"

        non_empty_cnt = sum(1 for s in (gdpc1, cpi, pce_core, ff_ser, unrate, payems, icsa, iursa, walcl, wdtgal, m2sl, dgs10) if not s.empty)
        if not unavailable_metrics and non_empty_cnt >= 10:
            data_source = "LIVE_FRED_AND_YAHOO"
        elif non_empty_cnt > 0 or len(yf_series) > 0 or vix_current is not None:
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
                "GDPC1": gdpc1,
                "PDFP": pdfp,
                "CPI": cpi,
                "CORE_PCE": pce_core,
                "FEDFUNDS": ff_ser,
                "TIPS10Y": dfii10,
                "UNRATE": unrate,
                "PAYEMS": payems,
                "ICSA": icsa,
                "CCSA": ccsa,
                "IURSA": iursa,
                "WALCL": walcl,
                "WDTGAL": wdtgal,
                "RRPONTSYD": rrp,
                "NET_LIQUIDITY_B": net_liq_s,
                "WRESBAL": wresbal,
                "M2": m2sl,
                "DTWEXBGS": dtwex_b,
                "DTWEXEMEGS": dtwex_em,
                "T10Y3M": t10y3m,
                "T10Y2Y": t10y2y,
                "ACMTP10": acmtp10,
                "T5YIFR": t5yifr,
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
                "NFCI": nfci,
                "SLOOS": sloos,
            },
            data_source=data_source,
            unavailable_metrics=unavailable_metrics,
            data_diagnostics=data_diagnostics,
            v4_macro_indicators=v4_macro_indicators,
        )
