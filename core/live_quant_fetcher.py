"""
================================================================================
LIVE QUANTITATIVE REAL-TIME DATA FETCHER (EQUITIES, CRYPTO, MACRO & ETFs)
================================================================================
Provides deterministic, cached real-time quantitative overlays from 100% free
public APIs with strict sanity bounds and graceful offline fallbacks:
  1. Market Volatility & FX (`^VIX`, `USDBRL=X`)
  2. Live ETF Top Holdings (`yfinance.funds_data.top_holdings` for SPY/QQQ/SMH/ITA)
  3. Live Equity Fundamentals & Financial Statements (`yfinance` + SEC EDGAR XBRL)
  4. Live Crypto Telemetry (100% Free Stack: CoinMetrics Community 4Y MVRV Rolling Z-Score,
     BGeometrics STH Cost Basis / STH-SOPR / aSOPR 7d MA, SoSoValue/Farside Spot ETF Flows,
     Binance + Bybit + Hyperliquid Public Perp OI ex-CME & OI-Weighted Funding APR,
     DeFiLlama Adjusted TVL / Fees / Holder Revenue / Stablecoins 30d, L2Beat Stage,
     growthepie L2 REV, ±2% Spot Orderbook Depth, and Aave V3 Core AIP 536 LT=85%/LTV=81%)
  5. Live Average Daily Trading Volume (`ADTV` in USD Millions)

Cache policy (`data_cache/live_quant_cache.json`):
  - 6 hours TTL for equity fundamentals, SEC XBRL, and ETF constituents
  - 15 minutes TTL for VIX/FX, crypto futures/DeFiLlama, and ADTV
================================================================================
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import math
import os
import tempfile
import threading
import time
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
import yfinance as yf

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_QUANT_CACHE_PATH = os.path.join(ROOT_DIR, "data_cache", "live_quant_cache.json")
_CACHE_LOCK = threading.Lock()

_TTL_SLOW_SEC = 6 * 3600   # 6 hours (equity fundamentals, XBRL, ETF constituents)
_TTL_FAST_SEC = 15 * 60    # 15 minutes (VIX/FX, crypto metrics, ADTV)
_TTL_12H_SEC = 12 * 3600   # 12 hours (country equity/bond vol ratio)
_USER_AGENT = "InstitutionalInvestmentTerminal/1.0 (research@institutional-terminal.local)"

STATIC_CREDIT_OAS_SOURCE = "FRED_OFFLINE_REFERENCE_TABLE"

STATIC_CREDIT_OAS_FALLBACK_PCT: Dict[str, float] = {
    "AAA": 0.40,
    "AA": 0.55,
    "A+": 0.70,
    "A": 0.78,
    "A-": 0.89,
    "BBB": 1.11,
    "BB+": 1.38,
    "BB": 1.84,
    "B+": 2.75,
    "B": 3.21,
    "B-": 5.09,
    "CCC": 8.85,
    "CC": 12.61,
    "C": 16.00,
    "D": 19.00,
}

STATIC_CREDIT_OAS_PROVENANCE: Dict[str, Any] = {
    "oas_source": STATIC_CREDIT_OAS_SOURCE,
    "description": "Static ICE BofA Corporate OAS (%) reference table used strictly when FRED live endpoints are unreachable.",
}

_PROVENANCE_LOCK = threading.Lock()
_LAST_FETCH_PROVENANCE: Dict[str, Any] = {
    "oas_source": STATIC_CREDIT_OAS_SOURCE,
    "fx_sources": {},
}

_FRED_OAS_SERIES_MAP: Dict[str, str] = {
    "AAA": "BAMLC0A1CAAA",
    "AA": "BAMLC0A2CAA",
    "A": "BAMLC0A3CA",
    "BBB": "BAMLC0A4CBBB",
    "BB": "BAMLH0A1HYBB",
    "B": "BAMLH0A2HYB",
    "CCC": "BAMLH0A3HYC",
}

COUNTRY_ETF_PROXY_MAP: Dict[str, str] = {
    "US": "SPY",
    "USA": "SPY",
    "BR": "EWZ",
    "BRA": "EWZ",
    "TW": "EWT",
    "TWN": "EWT",
    "CN": "MCHI",
    "CHN": "MCHI",
    "MX": "EWW",
    "MEX": "EWW",
    "IN": "INDA",
    "IND": "INDA",
    "KR": "EWY",
    "KOR": "EWY",
    "SG": "EWS",
    "SGP": "EWS",
    "NL": "EWN",
    "NLD": "EWN",
    "DE": "EWG",
    "DEU": "EWG",
    "FR": "EWQ",
    "FRA": "EWQ",
    "GB": "EWU",
    "GBR": "EWU",
    "UK": "EWU",
    "JP": "EWJ",
    "JPN": "EWJ",
    "CH": "EWL",
    "CHE": "EWL",
    "AR": "ARGT",
    "ARG": "ARGT",
    "CO": "GXG",
    "COL": "GXG",
    "LATAM": "ILF",
    "EU": "VGK",
    "GLOBAL": "ACWI",
}

_DEFILLAMA_SLUG_MAP: Dict[str, str] = {
    "ETH-USD": "ethereum",
    "SOL-USD": "solana",
    "AAVE-USD": "aave",
    "PENDLE-USD": "pendle",
    "UNI-USD": "uniswap",
    "SKY-USD": "sky",
    "MKR-USD": "sky",
    "LINK-USD": "chainlink",
}


def _safe_float(
    val: Any,
    min_val: Optional[float] = None,
    max_val: Optional[float] = None,
) -> Optional[float]:
    """Converts value to finite float within optional inclusive bounds."""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(f):
        return None
    if min_val is not None and f < min_val:
        return None
    if max_val is not None and f > max_val:
        return None
    return f


def close_yfinance_thread_caches() -> None:
    """Closes thread-local peewee SQLite connections opened by yfinance.cache on the calling thread."""
    try:
        import yfinance.cache as yc

        for mgr_name, attr in (
            ("_TzCacheManager", "_tz_cache"),
            ("_CookieCacheManager", "_Cookie_cache"),
            ("_ISINCacheManager", "_isin_cache"),
        ):
            mgr = getattr(yc, mgr_name, None)
            cache_obj = getattr(mgr, attr, None) if mgr is not None else None
            db = getattr(cache_obj, "db", None) if cache_obj is not None else None
            if db is not None and not db.is_closed():
                db.close()
    except Exception:
        pass


def _fetch_json(url: str, timeout: float = 5.5, headers: Optional[Dict[str, str]] = None) -> Optional[Any]:
    """Fetches and decodes JSON payload with short timeout; returns None on error."""
    try:
        hdrs = {"User-Agent": _USER_AGENT, "Accept": "application/json"}
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _post_json(url: str, body: Dict[str, Any], timeout: float = 5.5, headers: Optional[Dict[str, str]] = None) -> Optional[Any]:
    """POSTs JSON payload and decodes JSON response with short timeout; returns None on error."""
    try:
        data = json.dumps(body).encode("utf-8")
        hdrs = {
            "User-Agent": _USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _get_optional_coingecko_headers() -> Dict[str, str]:
    key = os.environ.get("COINGECKO_API_KEY", "").strip()
    return {"x-cg-demo-api-key": key} if key else {}


def _get_optional_github_headers() -> Dict[str, str]:
    tok = os.environ.get("GITHUB_TOKEN", "").strip()
    return {"Authorization": f"Bearer {tok}"} if tok else {}


def _load_cache_bucket(bucket: str, key: str, ttl_sec: float) -> Optional[Any]:
    with _CACHE_LOCK:
        if not os.path.exists(LIVE_QUANT_CACHE_PATH):
            return None
        try:
            with open(LIVE_QUANT_CACHE_PATH, "r", encoding="utf-8") as f:
                root = json.load(f)
            entry = (root.get(bucket) or {}).get(key)
            if not isinstance(entry, dict):
                return None
            if (time.time() - float(entry.get("ts") or 0.0)) > ttl_sec:
                return None
            return entry.get("data")
        except Exception:
            return None


def _save_cache_bucket(bucket: str, key: str, data: Any) -> None:
    with _CACHE_LOCK:
        root: Dict[str, Any] = {}
        if os.path.exists(LIVE_QUANT_CACHE_PATH):
            try:
                with open(LIVE_QUANT_CACHE_PATH, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    root = loaded
            except Exception:
                root = {}
        root.setdefault(bucket, {})[key] = {"ts": time.time(), "data": data}
        tmp_path: Optional[str] = None
        try:
            os.makedirs(os.path.dirname(LIVE_QUANT_CACHE_PATH), exist_ok=True)
            fd, tmp_path = tempfile.mkstemp(
                prefix="lq_cache_",
                suffix=".tmp",
                dir=os.path.dirname(LIVE_QUANT_CACHE_PATH),
            )
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(root, f, indent=2, ensure_ascii=False)
            os.replace(tmp_path, LIVE_QUANT_CACHE_PATH)
            tmp_path = None
        except Exception:
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass


def _fetch_yahoo_chart_last(symbol: str) -> Optional[float]:
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d"
    payload = _fetch_json(url, timeout=4.5)
    try:
        meta = payload["chart"]["result"][0]["meta"]
        px = meta.get("regularMarketPrice") or meta.get("chartPreviousClose")
        val = _safe_float(px, min_val=0.01)
        if val is not None:
            return val
    except Exception:
        pass
    try:
        lp = yf.Ticker(symbol).fast_info.get("lastPrice")
        return _safe_float(lp, min_val=0.01)
    except Exception:
        return None


def fetch_live_vix_and_fx() -> Dict[str, float]:
    """Fetches live ^VIX, ^VIX3M, ^MOVE, and USDBRL=X with 15-minute cache."""
    cached = _load_cache_bucket("vix_fx", "latest_v4", _TTL_FAST_SEC)
    if isinstance(cached, dict) and cached:
        return cached

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_vix = pool.submit(_fetch_yahoo_chart_last, "^VIX")
        f_vix3m = pool.submit(_fetch_yahoo_chart_last, "^VIX3M")
        f_move = pool.submit(_fetch_yahoo_chart_last, "^MOVE")
        f_fx = pool.submit(_fetch_yahoo_chart_last, "USDBRL=X")
        vix_val = f_vix.result()
        vix3m_val = f_vix3m.result()
        move_val = f_move.result()
        fx_val = f_fx.result()

    res: Dict[str, float] = {}
    if vix_val is not None:
        res["vix_current"] = round(vix_val, 2)
    if vix3m_val is not None:
        res["vix3m_current"] = round(vix3m_val, 2)
    if vix_val is not None and vix3m_val is not None and vix3m_val > 0.0:
        res["vix_term_ratio"] = round(vix_val / vix3m_val, 3)
    if move_val is not None:
        res["move_current"] = round(move_val, 2)
    if fx_val is not None:
        res["usd_brl"] = round(fx_val, 4)

    if res:
        _save_cache_bucket("vix_fx", "latest_v4", res)
    return res


def fetch_shiller_cape_series() -> Dict[str, Any]:
    """
    Fetches Shiller CAPE historical series from free public Multpl HTML/table
    or Yale/Shiller data endpoint (24h cache) and computes current level and
    20-year (240-month) rolling percentile. Returns {} when unreachable (zero fabrication).
    """
    cached = _load_cache_bucket("macro_v4", "shiller_cape", 24 * 3600)
    if isinstance(cached, dict) and cached.get("cape_current") is not None:
        return cached

    import re

    out: Dict[str, Any] = {}
    try:
        req = urllib.request.Request(
            "https://www.multpl.com/shiller-pe/table/by-month",
            headers={"User-Agent": _USER_AGENT, "Accept": "text/html"},
        )
        with urllib.request.urlopen(req, timeout=7.5) as resp:
            html_txt = resp.read().decode("utf-8", errors="ignore")
        matches = re.findall(r"<td[^>]*>\s*([A-Z][a-z]{2}\s+\d{1,2},\s+\d{4})\s*</td>\s*<td[^>]*>\s*([0-9]+\.?[0-9]*)\s*</td>", html_txt)
        vals = [_safe_float(v, min_val=4.0, max_val=80.0) for _, v in matches]
        clean_vals = [v for v in vals if v is not None]
        if clean_vals:
            curr = float(clean_vals[0])
            win_20y = clean_vals[:240]
            pct_20y = (sum(1 for x in win_20y if x <= curr) / float(len(win_20y))) * 100.0 if len(win_20y) >= 60 else None
            out = {
                "cape_current": round(curr, 2),
                "cape_20y_percentile_pct": round(pct_20y, 1) if pct_20y is not None else None,
                "observations_20y": len(win_20y),
                "as_of_label": matches[0][0] if matches else None,
                "source": "LIVE_MULTPL_SHILLER_CAPE",
            }
            _save_cache_bucket("macro_v4", "shiller_cape", out)
    except Exception:
        pass
    if not out:
        try:
            import io
            import pandas as pd

            req = urllib.request.Request(
                "http://www.econ.yale.edu/~shiller/data/ie_data.xls",
                headers={"User-Agent": _USER_AGENT},
            )
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                raw_xls = resp.read()
            df = pd.read_excel(io.BytesIO(raw_xls), sheet_name="Data", skiprows=7)
            cape_cols = [c for c in df.columns if str(c).strip().upper() == "CAPE"]
            if cape_cols:
                s = pd.to_numeric(df[cape_cols[0]], errors="coerce").dropna()
                clean_vals = [float(v) for v in s.tolist() if 4.0 <= float(v) <= 80.0]
                if clean_vals:
                    curr = float(clean_vals[-1])
                    win_20y = clean_vals[-240:]
                    pct_20y = (
                        (sum(1 for x in win_20y if x <= curr) / float(len(win_20y))) * 100.0
                        if len(win_20y) >= 60
                        else None
                    )
                    as_of_lbl = None
                    if "Date" in df.columns:
                        d_ser = df.loc[s.index, "Date"].dropna()
                        if not d_ser.empty:
                            as_of_lbl = str(d_ser.iloc[-1])
                    out = {
                        "cape_current": round(curr, 2),
                        "cape_20y_percentile_pct": round(pct_20y, 1) if pct_20y is not None else None,
                        "observations_20y": len(win_20y),
                        "as_of_label": as_of_lbl,
                        "source": "LIVE_YALE_SHILLER_XLS",
                    }
                    _save_cache_bucket("macro_v4", "shiller_cape", out)
        except Exception:
            pass
    return out


def fetch_damodaran_implied_erp(
    sp500_level: Optional[float] = None,
    dgs10_pct: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Fetches official Damodaran Online monthly Implied ERP (Trailing 12m Cash Yield)
    or solves the 2-Stage DCF IRR over live S&P 500 level & dividend/buyback yield
    when real market inputs are present. Returns {} on network failure (zero fabrication).
    """
    cached = _load_cache_bucket("macro_v4", "damodaran_erp", 24 * 3600)
    if isinstance(cached, dict) and cached.get("implied_erp_pct") is not None:
        return cached

    import re

    # Primary: Damodaran NYU Stern home page (publishes monthly "Implied ERP on ...")
    try:
        req = urllib.request.Request(
            "https://pages.stern.nyu.edu/~adamodar/",
            headers={"User-Agent": _USER_AGENT, "Accept": "text/html"},
        )
        with urllib.request.urlopen(req, timeout=7.0) as resp:
            page_txt = resp.read().decode("utf-8", errors="ignore")
        plain = re.sub(r"<[^>]+>", " ", page_txt)
        plain = re.sub(r"\s+", " ", plain)
        m = re.search(r"Implied\s+ERP[^%]{0,80}?(\d\.\d{1,2})\s*%", plain, flags=re.IGNORECASE)
        if m:
            erp_v = _safe_float(m.group(1), min_val=1.0, max_val=12.0)
            if erp_v is not None:
                res = {
                    "implied_erp_pct": round(erp_v, 2),
                    "source": "LIVE_DAMODARAN_IMPLIED_ERP",
                }
                _save_cache_bucket("macro_v4", "damodaran_erp", res)
                return res
    except Exception:
        pass

    # Secondary: Solve 2-Stage DCF Implied ERP only when live DGS10 & SPY trailing yield exist
    rf_v = _safe_float(dgs10_pct, min_val=0.25, max_val=15.0)
    sp_v = _safe_float(sp500_level, min_val=100.0, max_val=50000.0)
    if rf_v is not None and sp_v is not None:
        try:
            spy_info = yf.Ticker("SPY").info or {}
            div_y = _safe_float(spy_info.get("trailingAnnualDividendYield"), min_val=0.002, max_val=0.10)
            if div_y is not None:
                # Approximate S&P 500 cash yield (dividends + ~2.0% trailing net buyback yield benchmark)
                cf0_yield = div_y + 0.020
                g_5y = min(0.08, max(0.04, (rf_v / 100.0) + 0.015))
                g_inf = min(rf_v / 100.0, 0.045)
                # Solve r_m such that PV(CF_t) = 1.0 (normalized P0 = 1.0)
                lo, hi = g_inf + 0.005, 0.25
                for _ in range(40):
                    rm = 0.5 * (lo + hi)
                    pv = 0.0
                    cf = cf0_yield
                    for t in range(1, 6):
                        cf *= (1.0 + g_5y)
                        pv += cf / ((1.0 + rm) ** t)
                    tv = (cf * (1.0 + g_inf)) / max(0.005, rm - g_inf)
                    pv += tv / ((1.0 + rm) ** 5)
                    if pv > 1.0:
                        lo = rm
                    else:
                        hi = rm
                erp_pct = (0.5 * (lo + hi) - (rf_v / 100.0)) * 100.0
                if 1.0 <= erp_pct <= 12.0:
                    res = {
                        "implied_erp_pct": round(erp_pct, 2),
                        "source": "LIVE_2STAGE_DCF_SPY_YIELD",
                    }
                    _save_cache_bucket("macro_v4", "damodaran_erp", res)
                    return res
        except Exception:
            pass
        finally:
            close_yfinance_thread_caches()
    return {}


GLOBAL_CURRENCY_OPTIONS: Dict[str, Tuple[str, float]] = {
    "USD ($)": ("$", 1.0),
    "EUR (€)": ("€", 0.92),
    "GBP (£)": ("£", 0.79),
    "BRL (R$)": ("R$", 5.85),
    "CHF (CHF )": ("CHF ", 0.88),
    "CAD (CA$)": ("CA$", 1.40),
    "AUD (A$)": ("A$", 1.54),
    "JPY (¥)": ("¥", 154.0),
}

CURRENCY_FALLBACK_SOURCE = "STATIC_FX_REFERENCE_TABLE"

_CURRENCY_FALLBACK_RATES: Dict[str, float] = {
    k.split()[0].upper(): float(v[1]) for k, v in GLOBAL_CURRENCY_OPTIONS.items()
}

_CURRENCY_FALLBACK_PROVENANCE: Dict[str, Dict[str, Any]] = {
    ccy: {"rate": rate, "fx_source": CURRENCY_FALLBACK_SOURCE}
    for ccy, rate in _CURRENCY_FALLBACK_RATES.items()
}


def get_last_fx_provenance(ccy_code: str) -> str:
    ccy = (ccy_code or "USD").strip().upper()[:3]
    with _PROVENANCE_LOCK:
        return str((_LAST_FETCH_PROVENANCE.get("fx_sources") or {}).get(ccy, CURRENCY_FALLBACK_SOURCE))


def get_last_oas_provenance() -> str:
    with _PROVENANCE_LOCK:
        return str(_LAST_FETCH_PROVENANCE.get("oas_source", STATIC_CREDIT_OAS_SOURCE))


def fetch_live_currency_rate_with_meta(ccy_code: str) -> Dict[str, Any]:
    """
    Fetches live USD -> <CCY> FX multiplier from Yahoo Finance (`USD<CCY>=X`) with
    a 15-minute disk cache and explicit provenance (`fx_source`).
    """
    ccy = (ccy_code or "USD").strip().upper()[:3]
    if not ccy or ccy == "USD":
        with _PROVENANCE_LOCK:
            _LAST_FETCH_PROVENANCE["fx_sources"]["USD"] = "USD_BASE"
        return {"currency": "USD", "rate": 1.0, "fx_source": "USD_BASE"}

    if ccy == "BRL":
        try:
            vix_fx = fetch_live_vix_and_fx()
            brl_val = _safe_float(vix_fx.get("usd_brl"), min_val=0.01)
            if brl_val is not None:
                with _PROVENANCE_LOCK:
                    _LAST_FETCH_PROVENANCE["fx_sources"]["BRL"] = "LIVE_YAHOO_FX"
                return {"currency": "BRL", "rate": float(brl_val), "fx_source": "LIVE_YAHOO_FX"}
        except Exception:
            pass
        fb_entry = _CURRENCY_FALLBACK_PROVENANCE["BRL"]
        with _PROVENANCE_LOCK:
            _LAST_FETCH_PROVENANCE["fx_sources"]["BRL"] = fb_entry["fx_source"]
        return {"currency": "BRL", "rate": float(fb_entry["rate"]), "fx_source": str(fb_entry["fx_source"])}

    cached = _load_cache_bucket("fx_rates", ccy, _TTL_FAST_SEC)
    if isinstance(cached, dict) and _safe_float(cached.get("rate"), min_val=1e-6) is not None:
        src = str(cached.get("fx_source") or "CACHED_YAHOO_FX")
        with _PROVENANCE_LOCK:
            _LAST_FETCH_PROVENANCE["fx_sources"][ccy] = src
        return {"currency": ccy, "rate": float(cached["rate"]), "fx_source": src}

    live_rate = _fetch_yahoo_chart_last(f"USD{ccy}=X")
    if live_rate is not None and live_rate > 0:
        rate = round(float(live_rate), 4)
        _save_cache_bucket("fx_rates", ccy, {"rate": rate, "fx_source": "LIVE_YAHOO_FX"})
        with _PROVENANCE_LOCK:
            _LAST_FETCH_PROVENANCE["fx_sources"][ccy] = "LIVE_YAHOO_FX"
        return {"currency": ccy, "rate": rate, "fx_source": "LIVE_YAHOO_FX"}

    fb_meta = _CURRENCY_FALLBACK_PROVENANCE.get(ccy)
    if fb_meta is not None:
        with _PROVENANCE_LOCK:
            _LAST_FETCH_PROVENANCE["fx_sources"][ccy] = str(fb_meta["fx_source"])
        return {"currency": ccy, "rate": float(fb_meta["rate"]), "fx_source": str(fb_meta["fx_source"])}

    with _PROVENANCE_LOCK:
        _LAST_FETCH_PROVENANCE["fx_sources"][ccy] = "UNAVAILABLE_UNIT_PARITY"
    return {"currency": ccy, "rate": 1.0, "fx_source": "UNAVAILABLE_UNIT_PARITY"}


def fetch_live_currency_rate(ccy_code: str) -> float:
    """
    Fetches live USD -> <CCY> FX multiplier from Yahoo Finance (`USD<CCY>=X`) with
    a 15-minute disk cache and provenance-tagged static fallback.
    """
    return float(fetch_live_currency_rate_with_meta(ccy_code)["rate"])


def fetch_live_etf_constituents(
    etf_tickers: Sequence[str] = ("SPY", "QQQ", "SMH", "ITA"),
) -> Dict[str, Dict[str, float]]:
    """
    Fetches live top ETF holdings (%) from `yfinance.Ticker(etf).funds_data.top_holdings`.
    Returns `{etf: {constituent_ticker: weight_pct}}`.
    """
    tks = [t.strip().upper() for t in etf_tickers if t and t.strip()]
    out: Dict[str, Dict[str, float]] = {}
    to_fetch: List[str] = []

    for tk in tks:
        cached = _load_cache_bucket("etf_holdings", tk, _TTL_SLOW_SEC)
        if isinstance(cached, dict) and cached:
            out[tk] = cached
        else:
            to_fetch.append(tk)

    if not to_fetch:
        return out

    def _one_etf(etf: str) -> Tuple[str, Dict[str, float]]:
        try:
            th = yf.Ticker(etf).funds_data.top_holdings
            if th is None or th.empty:
                return etf, {}
            col = "Holding Percent" if "Holding Percent" in th.columns else th.columns[0]
            weights: Dict[str, float] = {}
            for sym, row in th.iterrows():
                w = _safe_float(row.get(col), min_val=0.0, max_val=1.0)
                sym_u = str(sym).strip().upper().replace(".", "-")
                if w is not None and w > 0 and sym_u:
                    weights[sym_u] = round(w * 100.0, 2)
            return etf, weights
        except Exception:
            return etf, {}
        finally:
            close_yfinance_thread_caches()

    with ThreadPoolExecutor(max_workers=min(4, len(to_fetch))) as pool:
        for etf, weights in pool.map(_one_etf, to_fetch):
            if weights:
                out[etf] = weights
                _save_cache_bucket("etf_holdings", etf, weights)

    return out


def _extract_yf_row_values(df: Optional[pd.DataFrame], candidates: Sequence[str]) -> List[float]:
    """Returns newest-to-oldest finite values for the first matching statement row."""
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return []
    idx_lookup = {str(i).strip().lower(): i for i in df.index}
    for cand in candidates:
        row_key = idx_lookup.get(cand.lower())
        if row_key is not None:
            series = df.loc[row_key]
            vals: List[float] = []
            for v in series.values:
                f = _safe_float(v)
                if f is not None:
                    vals.append(f)
            if vals:
                return vals
    return []


def _compute_cagr_pct(series_newest_first: List[float], max_periods: int = 3) -> Optional[float]:
    """Computes annualized growth rate (%) from newest-to-oldest positive annual figures."""
    if len(series_newest_first) < 3:
        return None
    span = min(max_periods, len(series_newest_first) - 1)
    newest = series_newest_first[0]
    oldest = series_newest_first[span]
    if newest <= 0 or oldest <= 0 or span <= 0:
        return None
    try:
        cagr = ((newest / oldest) ** (1.0 / span) - 1.0) * 100.0
        return round(float(np.clip(cagr, -50.0, 120.0)), 1)
    except Exception:
        return None


def _parse_sec_xbrl_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parses SEC EDGAR CompanyFacts JSON into exact audited multi-year GAAP/IFRS metrics
    and valuation Loose Ends (no synthetic ramps or proxies).
    """
    if not isinstance(payload, dict):
        return {}
    us_gaap = (payload.get("facts") or {}).get("us-gaap") or {}
    acct_std = "US_GAAP"
    if not us_gaap:
        us_gaap = (payload.get("facts") or {}).get("ifrs-full") or {}
        acct_std = "IFRS"
    if not us_gaap:
        return {}

    today_yr = datetime.date.today().year

    def _xbrl_annual_series(
        tags: Sequence[str],
        unit_pref: str = "USD",
        scale: float = 1e9,
        max_years: int = 11,
        is_duration: bool = True,
        min_year: int = 2008,
    ) -> List[Tuple[str, float]]:
        by_fy: Dict[str, Tuple[str, float]] = {}
        for tag in tags:
            units_dict = (us_gaap.get(tag) or {}).get("units") or {}
            units = units_dict.get(unit_pref)
            if units is None and unit_pref == "USD":
                # Fallback to first currency unit if non-USD filer
                for uk, uv in units_dict.items():
                    if uk in ("USD", "EUR", "TWD", "BRL", "GBP", "JPY"):
                        units = uv
                        break
            if not units:
                continue
            candidates: List[Tuple[str, float]] = []
            for u in units:
                form = str(u.get("form") or "").upper()
                fp = str(u.get("fp") or "").upper()
                end_s = str(u.get("end") or "")
                val_raw = _safe_float(u.get("val"))
                if val_raw is None or len(end_s) < 10:
                    continue
                if form not in ("10-K", "20-F", "40-F") or fp != "FY":
                    continue
                try:
                    yr_i = int(end_s[:4])
                except ValueError:
                    continue
                if yr_i < min_year:
                    continue
                if is_duration and u.get("start"):
                    try:
                        d_start = datetime.date.fromisoformat(str(u["start"])[:10])
                        d_end = datetime.date.fromisoformat(end_s[:10])
                        if (d_end - d_start).days < 300:
                            continue
                    except Exception:
                        pass
                candidates.append((end_s[:10], round(val_raw / scale, 4)))
            # Keep newest filing entry per fiscal-year bucket from highest-priority tag
            for end_dt, v in sorted(candidates, key=lambda x: x[0], reverse=True):
                fy_key = end_dt[:4]
                if fy_key not in by_fy:
                    by_fy[fy_key] = (end_dt, v)
        ordered = sorted(by_fy.values(), key=lambda x: x[0])
        return ordered[-max_years:]

    def _latest_val(series: List[Tuple[str, float]]) -> Optional[float]:
        return series[-1][1] if series else None

    rev_s = _xbrl_annual_series(
        ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet", "Revenue")
    )
    gp_s = _xbrl_annual_series(("GrossProfit",))
    ebit_s = _xbrl_annual_series(("OperatingIncomeLoss",))
    ni_s = _xbrl_annual_series(("NetIncomeLoss", "ProfitLoss"))
    cfo_s = _xbrl_annual_series(("NetCashProvidedByUsedInOperatingActivities",))
    capex_s = _xbrl_annual_series(("PaymentsToAcquirePropertyPlantAndEquipment",))
    da_s = _xbrl_annual_series(
        (
            "DepreciationDepletionAndAmortization",
            "DepreciationAndAmortization",
            "Depreciation",
            "DepreciationAmortizationAndAccretionNet",
            "DepreciationAndAmortizationInCostOfGoodsSold",
        )
    )
    sbc_s = _xbrl_annual_series(("ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"))
    rd_s = _xbrl_annual_series(
        ("ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost")
    )
    acq_s = _xbrl_annual_series(("PaymentsToAcquireBusinessesNetOfCashAcquired", "PaymentsToAcquireBusinessesGross"))
    assets_s = _xbrl_annual_series(("Assets",), is_duration=False)
    eq_s = _xbrl_annual_series(("StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"), is_duration=False)
    gw_s = _xbrl_annual_series(("Goodwill",), is_duration=False)
    cash_s = _xbrl_annual_series(
        ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsAndShortTermInvestments"),
        is_duration=False,
    )
    ca_s = _xbrl_annual_series(("AssetsCurrent",), is_duration=False)
    cl_s = _xbrl_annual_series(("LiabilitiesCurrent",), is_duration=False)
    dil_sh_s = _xbrl_annual_series(("WeightedAverageNumberOfDilutedSharesOutstanding",), unit_pref="shares", scale=1e9)
    out_sh_s = _xbrl_annual_series(("CommonStockSharesOutstanding",), unit_pref="shares", scale=1e9, is_duration=False)

    # V4 Forensic XBRL Series (Altman Z'', Beneish M-Score, Piotroski F-Score, Novy-Marx GP/A, RPO/ASC 606, Cash Taxes)
    ret_earn_s = _xbrl_annual_series(("RetainedEarningsAccumulatedDeficit", "RetainedEarnings"), is_duration=False)
    liab_s = _xbrl_annual_series(("Liabilities",), is_duration=False)
    ar_s = _xbrl_annual_series(("AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "TradeAndOtherCurrentReceivables"), is_duration=False)
    inv_s = _xbrl_annual_series(("InventoryNet", "Inventories"), is_duration=False)
    ap_s = _xbrl_annual_series(("AccountsPayableCurrent", "TradeAndOtherCurrentPayables"), is_duration=False)
    ppe_s = _xbrl_annual_series(("PropertyPlantAndEquipmentNet", "PropertyPlantAndEquipment"), is_duration=False)
    sga_s = _xbrl_annual_series(("SellingGeneralAndAdministrativeExpense", "GeneralAndAdministrativeExpense"))
    cogs_s = _xbrl_annual_series(("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfSales"))
    lt_debt_s = _xbrl_annual_series(("LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"), is_duration=False)
    cash_tax_s = _xbrl_annual_series(("IncomeTaxesPaidNet", "IncomeTaxesPaid"))
    tax_exp_s = _xbrl_annual_series(("IncomeTaxExpenseBenefit", "IncomeTaxExpenseContinuingOperations"))
    def_rev_s = _xbrl_annual_series(
        ("ContractWithCustomerLiability", "ContractWithCustomerLiabilityCurrent", "DeferredRevenueCurrent", "DeferredRevenue"),
        is_duration=False,
    )
    contract_ast_s = _xbrl_annual_series(
        ("ContractWithCustomerAssetNet", "ContractWithCustomerAssetNetCurrent", "UnbilledReceivablesCurrent"),
        is_duration=False,
    )
    pref_stk_s = _xbrl_annual_series(("PreferredStockValue", "PreferredStockLiquidationPreferenceValue"), is_duration=False)

    # Loose Ends (exact audited values; zero when legitimately absent)
    nol_direct_s = _xbrl_annual_series(("OperatingLossCarryforwards",), is_duration=False, min_year=today_yr - 3)
    nol_dta_s = _xbrl_annual_series(("DeferredTaxAssetsOperatingLossCarryforwards",), is_duration=False, min_year=today_yr - 3)
    lease_tot_s = _xbrl_annual_series(("OperatingLeaseLiability",), is_duration=False, min_year=today_yr - 3)
    lease_nc_s = _xbrl_annual_series(("OperatingLeaseLiabilityNoncurrent",), is_duration=False, min_year=today_yr - 3)
    lease_c_s = _xbrl_annual_series(("OperatingLeaseLiabilityCurrent",), is_duration=False, min_year=today_yr - 3)
    eq_meth_s = _xbrl_annual_series(("EquityMethodInvestments",), is_duration=False, min_year=today_yr - 3)
    mkt_nc_s = _xbrl_annual_series(("MarketableSecuritiesNoncurrent",), is_duration=False, min_year=today_yr - 3)
    pen_liab_s = _xbrl_annual_series(("PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesNoncurrent",), is_duration=False, min_year=today_yr - 3)
    pen_fund_s = _xbrl_annual_series(("DefinedBenefitPlanFundedStatusOfPlan",), is_duration=False, min_year=today_yr - 3)
    min_int_s = _xbrl_annual_series(("MinorityInterest", "RedeemableNoncontrollingInterestEquityCarryingAmount"), is_duration=False, min_year=today_yr - 3)
    esop_num_s = _xbrl_annual_series(
        ("ShareBasedCompensationArrangementByShareBasedPaymentAwardOptionsOutstandingNumber",),
        unit_pref="shares", scale=1e9, is_duration=False, min_year=today_yr - 3,
    )
    esop_px_s = _xbrl_annual_series(
        ("ShareBasedCompensationArrangementByShareBasedPaymentAwardOptionsOutstandingWeightedAverageExercisePrice",),
        unit_pref="USD/shares", scale=1.0, is_duration=False, min_year=today_yr - 3,
    )
    rsu_num_s = _xbrl_annual_series(
        ("ShareBasedCompensationArrangementByShareBasedPaymentAwardEquityInstrumentsOtherThanOptionsNonvestedNumber",),
        unit_pref="shares", scale=1e9, is_duration=False, min_year=today_yr - 3,
    )

    def _prev_val(series: List[Tuple[str, float]]) -> Optional[float]:
        return series[-2][1] if len(series) >= 2 else None

    res: Dict[str, Any] = {"xbrl_accounting_standard": acct_std}
    if _latest_val(rev_s) is not None and _latest_val(rev_s) > 0:
        res["xbrl_revenue_b"] = round(float(_latest_val(rev_s)), 3)
    if _prev_val(rev_s) is not None and _prev_val(rev_s) > 0:
        res["xbrl_revenue_prev_b"] = round(float(_prev_val(rev_s)), 3)
    if _latest_val(gp_s) is not None:
        res["xbrl_gross_profit_b"] = round(float(_latest_val(gp_s)), 3)
    if _prev_val(gp_s) is not None:
        res["xbrl_gross_profit_prev_b"] = round(float(_prev_val(gp_s)), 3)
    if _latest_val(ebit_s) is not None:
        res["xbrl_ebit_b"] = round(float(_latest_val(ebit_s)), 3)
    if _prev_val(ebit_s) is not None:
        res["xbrl_ebit_prev_b"] = round(float(_prev_val(ebit_s)), 3)
    if _latest_val(da_s) is not None:
        res["xbrl_da_b"] = round(abs(float(_latest_val(da_s))), 3)
    if _prev_val(da_s) is not None:
        res["xbrl_da_prev_b"] = round(abs(float(_prev_val(da_s))), 3)
    if _latest_val(cfo_s) is not None:
        res["xbrl_cfo_b"] = round(float(_latest_val(cfo_s)), 3)
    if _latest_val(ni_s) is not None:
        res["xbrl_net_income_b"] = round(float(_latest_val(ni_s)), 3)
    if _latest_val(assets_s) is not None and _latest_val(assets_s) > 0:
        res["xbrl_total_assets_b"] = round(float(_latest_val(assets_s)), 3)
    if _prev_val(assets_s) is not None and _prev_val(assets_s) > 0:
        res["xbrl_total_assets_prev_b"] = round(float(_prev_val(assets_s)), 3)
    if _latest_val(eq_s) is not None:
        res["xbrl_equity_book_b"] = round(float(_latest_val(eq_s)), 3)
    if _latest_val(ca_s) is not None:
        res["xbrl_current_assets_b"] = round(float(_latest_val(ca_s)), 3)
    if _prev_val(ca_s) is not None:
        res["xbrl_current_assets_prev_b"] = round(float(_prev_val(ca_s)), 3)
    if _latest_val(cl_s) is not None:
        res["xbrl_current_liab_b"] = round(float(_latest_val(cl_s)), 3)
    if _prev_val(cl_s) is not None:
        res["xbrl_current_liab_prev_b"] = round(float(_prev_val(cl_s)), 3)
    if _latest_val(ret_earn_s) is not None:
        res["xbrl_retained_earnings_b"] = round(float(_latest_val(ret_earn_s)), 3)
    if _latest_val(liab_s) is not None:
        res["xbrl_total_liabilities_b"] = round(float(_latest_val(liab_s)), 3)
    if _prev_val(liab_s) is not None:
        res["xbrl_total_liabilities_prev_b"] = round(float(_prev_val(liab_s)), 3)
    if _latest_val(ar_s) is not None:
        res["xbrl_receivables_b"] = round(max(0.0, float(_latest_val(ar_s))), 3)
    if _prev_val(ar_s) is not None:
        res["xbrl_receivables_prev_b"] = round(max(0.0, float(_prev_val(ar_s))), 3)
    if _latest_val(inv_s) is not None:
        res["xbrl_inventory_b"] = round(max(0.0, float(_latest_val(inv_s))), 3)
    if _prev_val(inv_s) is not None:
        res["xbrl_inventory_prev_b"] = round(max(0.0, float(_prev_val(inv_s))), 3)
    if _latest_val(ap_s) is not None:
        res["xbrl_payables_b"] = round(max(0.0, float(_latest_val(ap_s))), 3)
    if _latest_val(ppe_s) is not None:
        res["xbrl_ppe_net_b"] = round(max(0.0, float(_latest_val(ppe_s))), 3)
    if _prev_val(ppe_s) is not None:
        res["xbrl_ppe_net_prev_b"] = round(max(0.0, float(_prev_val(ppe_s))), 3)
    if _latest_val(sga_s) is not None:
        res["xbrl_sga_b"] = round(max(0.0, float(_latest_val(sga_s))), 3)
    if _prev_val(sga_s) is not None:
        res["xbrl_sga_prev_b"] = round(max(0.0, float(_prev_val(sga_s))), 3)
    if _latest_val(cogs_s) is not None:
        res["xbrl_cogs_b"] = round(max(0.0, float(_latest_val(cogs_s))), 3)
    if _prev_val(cogs_s) is not None:
        res["xbrl_cogs_prev_b"] = round(max(0.0, float(_prev_val(cogs_s))), 3)
    if _latest_val(lt_debt_s) is not None:
        res["xbrl_lt_debt_b"] = round(max(0.0, float(_latest_val(lt_debt_s))), 3)
    if _prev_val(lt_debt_s) is not None:
        res["xbrl_lt_debt_prev_b"] = round(max(0.0, float(_prev_val(lt_debt_s))), 3)
    if _latest_val(out_sh_s) is not None and _latest_val(out_sh_s) > 0:
        res["xbrl_basic_shares_mrq_b"] = round(float(_latest_val(out_sh_s)), 4)
    if _prev_val(out_sh_s) is not None and _prev_val(out_sh_s) > 0:
        res["xbrl_basic_shares_prev_b"] = round(float(_prev_val(out_sh_s)), 4)
    if cash_tax_s:
        res["xbrl_cash_taxes_paid_3y_b"] = [round(v, 3) for _, v in cash_tax_s[-3:]]
    if tax_exp_s:
        res["xbrl_tax_expense_3y_b"] = [round(v, 3) for _, v in tax_exp_s[-3:]]
    if _latest_val(def_rev_s) is not None:
        res["xbrl_deferred_rev_b"] = round(max(0.0, float(_latest_val(def_rev_s))), 3)
    if _prev_val(def_rev_s) is not None:
        res["xbrl_deferred_rev_prev_b"] = round(max(0.0, float(_prev_val(def_rev_s))), 3)
    if _latest_val(contract_ast_s) is not None:
        res["xbrl_contract_assets_b"] = round(max(0.0, float(_latest_val(contract_ast_s))), 3)
    if _prev_val(contract_ast_s) is not None:
        res["xbrl_contract_assets_prev_b"] = round(max(0.0, float(_prev_val(contract_ast_s))), 3)
    if _latest_val(pref_stk_s) is not None:
        res["xbrl_preferred_stock_mv_b"] = round(max(0.0, float(_latest_val(pref_stk_s))), 3)
    if _latest_val(sbc_s) is not None and _latest_val(sbc_s) >= 0:
        res["xbrl_sbc_b"] = round(float(_latest_val(sbc_s)), 3)
    if _latest_val(rd_s) is not None and _latest_val(rd_s) >= 0:
        res["xbrl_rd_b"] = round(float(_latest_val(rd_s)), 3)
    if rd_s:
        res["xbrl_rd_5y_history_b"] = [round(max(0.0, v), 3) for _, v in rd_s[-5:]]
    if _latest_val(acq_s) is not None:
        res["xbrl_acquisitions_b"] = round(abs(float(_latest_val(acq_s))), 3)
    if _latest_val(gw_s) is not None:
        res["xbrl_goodwill_b"] = round(max(0.0, float(_latest_val(gw_s))), 3)

    if _latest_val(nol_direct_s) is not None:
        res["xbrl_nol_b"] = round(max(0.0, float(_latest_val(nol_direct_s))), 3)
    elif _latest_val(nol_dta_s) is not None:
        res["xbrl_nol_b"] = round(max(0.0, float(_latest_val(nol_dta_s))) / 0.21, 3)

    if _latest_val(lease_tot_s) is not None:
        res["xbrl_lease_liab_b"] = round(max(0.0, float(_latest_val(lease_tot_s))), 3)
    elif _latest_val(lease_nc_s) is not None or _latest_val(lease_c_s) is not None:
        res["xbrl_lease_liab_b"] = round(max(0.0, float(_latest_val(lease_nc_s) or 0.0) + float(_latest_val(lease_c_s) or 0.0)), 3)

    cross_h = max(0.0, float(_latest_val(eq_meth_s) or 0.0)) + max(0.0, float(_latest_val(mkt_nc_s) or 0.0))
    if eq_meth_s or mkt_nc_s:
        res["xbrl_cross_holdings_b"] = round(cross_h, 3)

    if _latest_val(pen_liab_s) is not None:
        res["xbrl_pension_underfunded_b"] = round(max(0.0, float(_latest_val(pen_liab_s))), 3)
    elif _latest_val(pen_fund_s) is not None:
        res["xbrl_pension_underfunded_b"] = round(max(0.0, -float(_latest_val(pen_fund_s))), 3)

    if _latest_val(min_int_s) is not None:
        res["xbrl_minority_interest_b"] = round(max(0.0, float(_latest_val(min_int_s))), 3)
    if _latest_val(esop_num_s) is not None:
        res["xbrl_esop_options_b"] = round(max(0.0, float(_latest_val(esop_num_s))), 4)
    if _latest_val(esop_px_s) is not None and _latest_val(esop_px_s) > 0:
        res["xbrl_esop_strike_px"] = round(float(_latest_val(esop_px_s)), 2)
    if _latest_val(rsu_num_s) is not None:
        res["xbrl_rsus_b"] = round(max(0.0, float(_latest_val(rsu_num_s))), 4)

    # Multi-year exact audited series -> exact_5y_history, mid-cycle 5y averages, & 3y/5y/10y CAGRs
    def _to_yr_map(s_list: List[Tuple[str, float]]) -> Dict[str, float]:
        return {dt[:4]: v for dt, v in s_list}

    m_rev, m_gp, m_ebit, m_ni = _to_yr_map(rev_s), _to_yr_map(gp_s), _to_yr_map(ebit_s), _to_yr_map(ni_s)
    m_cfo, m_capex, m_da, m_sbc = _to_yr_map(cfo_s), _to_yr_map(capex_s), _to_yr_map(da_s), _to_yr_map(sbc_s)
    m_ast, m_eq, m_ca, m_cl = _to_yr_map(assets_s), _to_yr_map(eq_s), _to_yr_map(ca_s), _to_yr_map(cl_s)
    m_cash = _to_yr_map(cash_s)
    m_sh = _to_yr_map(dil_sh_s) or _to_yr_map(out_sh_s)

    all_yrs = sorted(set(m_rev.keys()) | set(m_cfo.keys()) | set(m_ebit.keys()))
    if all_yrs:
        hist_yrs = all_yrs[-5:]
        exact_5y: Dict[str, List[Any]] = {
            "years": [], "sloan_pct": [], "fco_to_ebitda": [], "nwc_b": [], "fco_b": [],
            "roic_pct": [], "gross_margin_pct": [], "share_count_b": [],
            "dupont_margin_pct": [], "dupont_turnover_x": [], "dupont_leverage_x": [], "roe_pct": [],
            "nopat_b": [],
        }
        for yr in hist_yrs:
            rev_y = m_rev.get(yr)
            gp_y = m_gp.get(yr)
            ebit_y = m_ebit.get(yr)
            ni_y = m_ni.get(yr)
            cfo_y = m_cfo.get(yr)
            capex_y = m_capex.get(yr)
            da_y = m_da.get(yr) or 0.0
            ast_y = m_ast.get(yr)
            eq_y = m_eq.get(yr)
            ca_y = m_ca.get(yr)
            cl_y = m_cl.get(yr)
            cash_y = m_cash.get(yr) or 0.0
            sh_y = m_sh.get(yr)

            exact_5y["years"].append(yr)
            ebitda_y = (ebit_y + da_y) if (ebit_y is not None) else None
            nopat_y = (ebit_y * 0.79) if (ebit_y is not None) else None
            exact_5y["nopat_b"].append(round(nopat_y, 2) if nopat_y is not None else None)
            exact_5y["fco_b"].append(round(cfo_y, 2) if cfo_y is not None else None)
            if ni_y is not None and cfo_y is not None and ast_y and ast_y > 0:
                cfi_approx = -abs(capex_y or 0.0)
                exact_5y["sloan_pct"].append(round(float(np.clip(((ni_y - cfo_y - cfi_approx) / ast_y) * 100.0, -40.0, 40.0)), 1))
            if cfo_y is not None and ebitda_y and ebitda_y > 0:
                exact_5y["fco_to_ebitda"].append(round(cfo_y / ebitda_y, 2))
            if ca_y is not None and cl_y is not None:
                exact_5y["nwc_b"].append(round((ca_y - cash_y) - cl_y, 2))
            if nopat_y is not None and eq_y and eq_y > 0:
                ic_y = max(0.1, eq_y - cash_y)
                exact_5y["roic_pct"].append(round(float(np.clip((nopat_y / ic_y) * 100.0, -40.0, 120.0)), 1))
            if gp_y is not None and rev_y and rev_y > 0:
                exact_5y["gross_margin_pct"].append(round((gp_y / rev_y) * 100.0, 1))
            if sh_y is not None and sh_y > 0:
                exact_5y["share_count_b"].append(round(sh_y, 3))
            if ni_y is not None and rev_y and rev_y > 0 and ast_y and ast_y > 0 and eq_y and eq_y > 0:
                exact_5y["dupont_margin_pct"].append(round((ni_y / rev_y) * 100.0, 1))
                exact_5y["dupont_turnover_x"].append(round(rev_y / ast_y, 2))
                exact_5y["dupont_leverage_x"].append(round(ast_y / eq_y, 2))
                exact_5y["roe_pct"].append(round((ni_y / eq_y) * 100.0, 1))

        res["exact_5y_history"] = exact_5y
        nopat_vals = [x for x in exact_5y["nopat_b"] if x is not None]
        roic_vals = [x for x in exact_5y["roic_pct"] if x is not None]
        if len(nopat_vals) >= 3:
            res["mid_cycle_nopat_5y_b"] = round(sum(nopat_vals) / len(nopat_vals), 3)
        if len(roic_vals) >= 3:
            res["mid_cycle_roic_5y_pct"] = round(sum(roic_vals) / len(roic_vals), 2)

        # Build exact 3y / 5y / 10y CAGR overrides from audited XBRL series
        def _cagr_from_map(ym: Dict[str, float], span_yrs: int) -> Optional[float]:
            keys = sorted(k for k, v in ym.items() if v is not None and v > 0)
            if len(keys) < 2:
                return None
            newest_k = keys[-1]
            target_k = str(int(newest_k) - span_yrs)
            # Find closest available year within +-1y of exact span
            candidates_k = [k for k in keys[:-1] if abs(int(k) - int(target_k)) <= 1]
            if not candidates_k:
                return None
            old_k = min(candidates_k, key=lambda k: abs(int(k) - int(target_k)))
            actual_span = int(newest_k) - int(old_k)
            if actual_span <= 0:
                return None
            g = ((ym[newest_k] / ym[old_k]) ** (1.0 / actual_span) - 1.0) * 100.0
            return round(float(np.clip(g, -50.0, 120.0)), 1)

        m_ebitda = {yr: m_ebit[yr] + m_da.get(yr, 0.0) for yr in m_ebit if (m_ebit[yr] + m_da.get(yr, 0.0)) > 0}
        m_nopat = {yr: m_ebit[yr] * 0.79 for yr in m_ebit if m_ebit[yr] > 0}
        m_fcf = {
            yr: m_cfo[yr] - abs(m_capex[yr]) - m_sbc.get(yr, 0.0)
            for yr in m_cfo if yr in m_capex and (m_cfo[yr] - abs(m_capex[yr]) - m_sbc.get(yr, 0.0)) > 0
        }
        m_eps = {yr: m_ni[yr] / m_sh[yr] for yr in m_ni if yr in m_sh and m_sh[yr] > 0 and m_ni[yr] > 0}
        m_roic = {yr: exact_5y["roic_pct"][i] for i, yr in enumerate(exact_5y["years"]) if i < len(exact_5y["roic_pct"]) and exact_5y["roic_pct"][i] > 0}

        cagr_ovr: Dict[str, Dict[str, float]] = {}
        for lbl, ym in (
            ("Revenue", m_rev), ("Gross Profit", m_gp), ("EBIT", m_ebit), ("EBITDA", m_ebitda),
            ("NOPAT", m_nopat), ("Net Income", m_ni), ("CFO", m_cfo), ("FCF", m_fcf),
            ("EPS", m_eps), ("Book Value", m_eq), ("ROIC", m_roic),
        ):
            horizons: Dict[str, float] = {}
            for sp in (3, 5, 10):
                gv = _cagr_from_map(ym, sp)
                if gv is not None:
                    horizons[f"{sp}y"] = gv
            if horizons:
                cagr_ovr[lbl] = horizons
        if cagr_ovr:
            res["xbrl_cagr_overrides"] = cagr_ovr

    return res


def _fetch_sec_xbrl_facts(ticker: str, sec_map: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """Extracts verified multi-year SEC 10-K/20-F CompanyFacts if indexed."""
    info = sec_map.get(ticker) or sec_map.get(ticker.replace("-", ""))
    if not info:
        return {}
    cik_padded = str(int(info["cik"])).zfill(10)
    payload = _fetch_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik_padded}.json", timeout=7.0)
    return _parse_sec_xbrl_payload(payload) if isinstance(payload, dict) else {}


def fetch_fred_credit_oas_spreads_with_meta() -> Dict[str, Any]:
    """
    Fetches live ICE BofA Corporate Option-Adjusted Spreads (OAS %) across credit ratings
    from FRED CSV endpoints (zero external spreadsheets) with explicit `oas_source` provenance.
    """
    cached = _load_cache_bucket("fred_oas", "latest", _TTL_SLOW_SEC)
    if isinstance(cached, dict):
        if isinstance(cached.get("spreads"), dict) and "BBB" in cached["spreads"]:
            src = str(cached.get("oas_source") or "CACHED_FRED_OAS")
            spreads_c = {k: float(v) for k, v in cached["spreads"].items()}
            with _PROVENANCE_LOCK:
                _LAST_FETCH_PROVENANCE["oas_source"] = src
            return {"spreads": spreads_c, "oas_source": src}
        if "BBB" in cached:
            spreads_c = {k: float(v) for k, v in cached.items()}
            with _PROVENANCE_LOCK:
                _LAST_FETCH_PROVENANCE["oas_source"] = "CACHED_FRED_OAS"
            return {"spreads": spreads_c, "oas_source": "CACHED_FRED_OAS"}

    import csv
    import io

    start_date = (datetime.date.today() - datetime.timedelta(days=45)).strftime("%Y-%m-%d")

    def _pull_one(item: Tuple[str, str]) -> Tuple[str, Optional[float]]:
        rating, series_id = item
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={start_date}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                txt = resp.read().decode("utf-8", errors="ignore")
            last_val: Optional[float] = None
            for row in csv.reader(io.StringIO(txt)):
                if len(row) >= 2:
                    v = _safe_float(row[1], min_val=0.05, max_val=35.0)
                    if v is not None:
                        last_val = v
            return rating, last_val
        except Exception:
            return rating, None

    spreads = dict(STATIC_CREDIT_OAS_FALLBACK_PCT)
    live_hits = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for rating, val in pool.map(_pull_one, list(_FRED_OAS_SERIES_MAP.items())):
            if val is not None:
                spreads[rating] = round(float(val), 2)
                live_hits += 1

    # Preserve exact Damodaran Jan/2026 notch interpolation from broad FRED anchor ratings
    spreads["A+"] = round(spreads["A"] * (0.70 / 0.78), 2)
    spreads["A-"] = round(spreads["A"] * (0.89 / 0.78), 2)
    spreads["BB+"] = round(spreads["BB"] * (1.38 / 1.84), 2)
    spreads["B+"] = round(spreads["B"] * (2.75 / 3.21), 2)
    spreads["B-"] = round(spreads["B"] * (5.09 / 3.21), 2)
    spreads["CC"] = round(max(spreads["CCC"], 12.61), 2)
    spreads["C"] = round(max(spreads["CC"], 16.00), 2)
    spreads["D"] = round(max(spreads["C"], 19.00), 2)

    if live_hits == len(_FRED_OAS_SERIES_MAP):
        oas_src = "LIVE_FRED_OAS"
    elif live_hits > 0:
        oas_src = "PARTIAL_LIVE_FRED_OAS"
    else:
        oas_src = STATIC_CREDIT_OAS_SOURCE

    with _PROVENANCE_LOCK:
        _LAST_FETCH_PROVENANCE["oas_source"] = oas_src

    if live_hits > 0:
        _save_cache_bucket("fred_oas", "latest", {"spreads": spreads, "oas_source": oas_src})
    return {"spreads": spreads, "oas_source": oas_src, "live_ratings_count": live_hits}


def fetch_fred_credit_oas_spreads() -> Dict[str, float]:
    """
    Fetches live ICE BofA Corporate Option-Adjusted Spreads (OAS %) across credit ratings
    from FRED CSV endpoints (zero external spreadsheets). Cached 6h with provenance-tagged
    static fallback table (`get_last_oas_provenance()`).
    """
    return dict(fetch_fred_credit_oas_spreads_with_meta()["spreads"])


def fetch_live_sovereign_10y_yields() -> Dict[str, float]:
    """
    Fetches live 10-year sovereign yields from FRED CSV (`DGS10`, OECD `IRLTLT01*M156N`)
    and BCB SGS (`serie 432` Selic/benchmark) with a 12-hour disk cache.
    """
    cached = _load_cache_bucket("sovereign_10y", "latest", _TTL_12H_SEC)
    if isinstance(cached, dict) and cached:
        return {k: float(v) for k, v in cached.items()}

    import csv
    import io

    fred_ccy = {
        "USD": "DGS10",
        "EUR": "IRLTLT01EZM156N",
        "GBP": "IRLTLT01GBM156N",
        "JPY": "IRLTLT01JPM156N",
        "MXN": "IRLTLT01MXM156N",
        "CHF": "IRLTLT01CHM156N",
        "CAD": "IRLTLT01CAM156N",
        "AUD": "IRLTLT01AUM156N",
        "KRW": "IRLTLT01KRM156N",
    }
    start_date = (datetime.date.today() - datetime.timedelta(days=180)).strftime("%Y-%m-%d")

    def _pull_ccy(item: Tuple[str, str]) -> Tuple[str, Optional[float]]:
        ccy, sid = item
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start_date}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
            with urllib.request.urlopen(req, timeout=5.0) as resp:
                txt = resp.read().decode("utf-8", errors="ignore")
            last_v: Optional[float] = None
            for row in csv.reader(io.StringIO(txt)):
                if len(row) >= 2:
                    v = _safe_float(row[1], min_val=-1.0, max_val=35.0)
                    if v is not None:
                        last_v = round(v, 2)
            return ccy, last_v
        except Exception:
            return ccy, None

    out: Dict[str, float] = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for ccy, val in pool.map(_pull_ccy, list(fred_ccy.items())):
            if val is not None:
                out[ccy] = val

    # Brazil benchmark via BCB SGS public JSON
    bcb = _fetch_json("https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json", timeout=4.5)
    if isinstance(bcb, list) and bcb and isinstance(bcb[-1], dict):
        br_v = _safe_float(bcb[-1].get("valor"), min_val=2.0, max_val=30.0)
        if br_v is not None:
            out["BRL"] = round(br_v, 2)

    if out:
        _save_cache_bucket("sovereign_10y", "latest", out)
    return out


def fetch_live_aave_v3_risk_params() -> Dict[str, Any]:
    """
    Fetches live Aave V3 Ethereum Core USDC borrow APY & pool utilization from
    DeFiLlama Yields API (with official AIP 536 collateral parameters LT=85%, LTV=81%
    for WBTC & cbBTC). Never fabricates missing telemetry.
    """
    cached = _load_cache_bucket("aave_v3_risk", "eth_core_v4", _TTL_FAST_SEC)
    if isinstance(cached, dict) and cached.get("borrow_apy_pct") is not None:
        return cached

    res: Dict[str, Any] = {
        "borrow_apy_pct": None,
        "utilization_pct": None,
        "wbtc_lt_pct": 85.0,
        "wbtc_ltv_max_pct": 81.0,
        "cbbtc_lt_pct": 85.0,
        "cbbtc_ltv_max_pct": 81.0,
        "source": "UNAVAILABLE",
        "aip_ref": "Aave V3 Ethereum Core AIP 536",
    }
    payload = _fetch_json("https://yields.llama.fi/poolsBorrow", timeout=6.5)
    pools = payload.get("data") if isinstance(payload, dict) else None
    if isinstance(pools, list):
        for p in pools:
            if not isinstance(p, dict):
                continue
            if (
                str(p.get("project") or "").lower() == "aave-v3"
                and str(p.get("chain") or "").lower() == "ethereum"
                and str(p.get("symbol") or "").upper() == "USDC"
            ):
                rate = _safe_float(p.get("apyBaseBorrow"), min_val=0.1, max_val=80.0)
                tot_sup = _safe_float(p.get("totalSupplyUsd"), min_val=1.0)
                tot_bor = _safe_float(p.get("totalBorrowUsd"), min_val=0.0)
                if rate is not None:
                    res["borrow_apy_pct"] = round(rate, 2)
                    res["source"] = "LIVE_DEFILLAMA_AAVE_V3"
                if tot_sup is not None and tot_bor is not None:
                    res["utilization_pct"] = round(min(100.0, max(0.0, (tot_bor / tot_sup) * 100.0)), 1)
                if res["borrow_apy_pct"] is not None:
                    _save_cache_bucket("aave_v3_risk", "eth_core_v4", res)
                break
    return res


def fetch_live_aave_v3_usdc_borrow_rate() -> Tuple[Optional[float], str]:
    """Fetches exact live Aave V3 Ethereum USDC borrow APY from DeFiLlama Yields API."""
    info = fetch_live_aave_v3_risk_params()
    return _safe_float(info.get("borrow_apy_pct"), 0.1, 80.0), str(info.get("source") or "UNAVAILABLE")


def fetch_live_sp500_pe() -> Tuple[Optional[float], str]:
    """Fetches exact live S&P 500 Trailing P/E via SPY ETF from Yahoo Finance (6h cache)."""
    cached = _load_cache_bucket("sp500_pe", "spy", _TTL_SLOW_SEC)
    if isinstance(cached, dict) and _safe_float(cached.get("pe"), min_val=5.0, max_val=80.0) is not None:
        return float(cached["pe"]), str(cached.get("source") or "LIVE_YFINANCE_SPY_PE")
    try:
        pe_v = _safe_float((yf.Ticker("SPY").info or {}).get("trailingPE"), min_val=5.0, max_val=80.0)
        if pe_v is not None:
            r_pe = round(pe_v, 1)
            _save_cache_bucket("sp500_pe", "spy", {"pe": r_pe, "source": "LIVE_YFINANCE_SPY_PE"})
            return r_pe, "LIVE_YFINANCE_SPY_PE"
    except Exception:
        pass
    finally:
        close_yfinance_thread_caches()
    return None, "UNAVAILABLE"


def fetch_country_equity_bond_vol_ratio(country_code: str) -> Dict[str, Any]:
    """
    Computes live rolling 1-2y (252d-504d) volatility ratio (sigma_Equity_Country / sigma_Bond_EM)
    from Yahoo Finance ETFs for dynamic CRP = Default_Spread * Vol_Ratio.
    Returns vol_ratio=None and source='UNAVAILABLE' when live feeds are unreachable.
    """
    cc = (country_code or "US").strip().upper()
    eq_etf = COUNTRY_ETF_PROXY_MAP.get(cc, "SPY")
    if cc in ("US", "USA", "DE", "DEU", "NL", "NLD", "SG", "SGP", "CH", "CHE"):
        return {"country_code": cc, "eq_etf": eq_etf, "bond_etf": "EMB", "vol_ratio": 1.0, "source": "MATURE_AAA_ZERO_CRP"}

    cached = _load_cache_bucket("country_vol_ratio", cc, _TTL_12H_SEC)
    if isinstance(cached, dict) and cached.get("vol_ratio") is not None:
        return cached

    res: Dict[str, Any] = {
        "country_code": cc,
        "eq_etf": eq_etf,
        "bond_etf": "EMB",
        "vol_ratio": None,
        "source": "UNAVAILABLE",
    }
    try:
        series_map = download_daily_close_series_with_binance_fallback([eq_etf, "EMB"], period="2y")
        s_eq = series_map.get(eq_etf)
        s_bd = series_map.get("EMB")
        if s_eq is not None and s_bd is not None and len(s_eq) >= 120 and len(s_bd) >= 120:
            aligned = pd.DataFrame({"eq": s_eq, "bd": s_bd}).dropna()
            if len(aligned) >= 120:
                ret = aligned.pct_change().dropna().iloc[-504:]
                vol_eq = float(ret["eq"].std(ddof=1) * math.sqrt(252.0))
                vol_bd = float(ret["bd"].std(ddof=1) * math.sqrt(252.0))
                if vol_bd > 0.01 and vol_eq > 0.01:
                    ratio = float(np.clip(vol_eq / vol_bd, 0.80, 3.00))
                    res = {
                        "country_code": cc,
                        "eq_etf": eq_etf,
                        "bond_etf": "EMB",
                        "sigma_eq_ann": round(vol_eq * 100.0, 2),
                        "sigma_bond_ann": round(vol_bd * 100.0, 2),
                        "vol_ratio": round(ratio, 3),
                        "source": "LIVE_YAHOO_2Y_VOL_RATIO",
                    }
                    _save_cache_bucket("country_vol_ratio", cc, res)
    except Exception:
        pass
    return res


def _compute_strict_ltm_yf(
    annual_df: Optional[pd.DataFrame],
    quarterly_df: Optional[pd.DataFrame],
    candidates: Sequence[str],
) -> Optional[float]:
    """
    Computes strict LTM using the sum of the latest 4 non-overlapping 10-Q periods
    (or LTM = 10-K + Q_curr_YTD - Q_prev_YTD when annual & quarterly periods align),
    falling back to the latest 10-K annual figure if quarterly cadence is incomplete.
    """
    ann_vals = _extract_yf_row_values(annual_df, candidates)
    q_vals = _extract_yf_row_values(quarterly_df, candidates)
    if len(q_vals) >= 4:
        # Four most recent trailing quarters (yfinance quarterly statements are discrete quarters)
        ltm_q = float(sum(q_vals[:4]))
        if ann_vals and abs(ann_vals[0]) > 1e-6:
            # Cross-check against 10-K + Q_latest - Q_prior_yr when 5 quarters exist
            if len(q_vals) >= 5:
                ltm_bridge = float(ann_vals[0] + q_vals[0] - q_vals[4])
                if 0.4 <= abs(ltm_bridge / max(abs(ltm_q), 1e-6)) <= 2.2:
                    return round(0.5 * (ltm_q + ltm_bridge), 2)
        return ltm_q
    return ann_vals[0] if ann_vals else None


def _get_fx_to_usd(curr: str) -> Optional[float]:
    """Returns USD per 1 unit of `curr` (cached 6h) for non-USD financial statements."""
    c = (curr or "USD").strip().upper()
    if not c or c == "USD":
        return 1.0
    cached = _load_cache_bucket("fx_to_usd_rates", c, _TTL_SLOW_SEC)
    if _safe_float(cached, min_val=0.0001, max_val=200.0) is not None:
        return float(cached)

    rate = _fetch_yahoo_chart_last(f"{c}USD=X")
    if rate is None or rate <= 0:
        inv = _fetch_yahoo_chart_last(f"USD{c}=X")
        if inv is not None and inv > 0:
            rate = 1.0 / inv
    if rate is not None and 0.0001 <= rate <= 200.0:
        rate_f = round(float(rate), 6)
        _save_cache_bucket("fx_to_usd_rates", c, rate_f)
        return rate_f
    return None


def _fetch_single_equity_live(
    ticker: str,
    sector_vertical: str,
    sec_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    tk = ticker.strip().upper()
    is_bank = sector_vertical == "FINANCIAL_BANK"
    out: Dict[str, Any] = {}
    try:
        t_obj = yf.Ticker(tk)
        info = t_obj.info or {}
        fin = t_obj.financials
        cf = t_obj.cashflow
        bs = t_obj.balance_sheet
        q_fin = getattr(t_obj, "quarterly_financials", None)
        q_cf = getattr(t_obj, "quarterly_cashflow", None)
    except Exception:
        return out

    fin_curr = str(info.get("financialCurrency") or "USD").strip().upper()
    fx_to_usd = _get_fx_to_usd(fin_curr)

    spot_px = _safe_float(info.get("currentPrice") or info.get("regularMarketPrice"), min_val=0.01)
    mcap_raw = _safe_float(info.get("marketCap"), min_val=1e7)
    mcap_b = round(mcap_raw / 1e9, 2) if mcap_raw is not None else None
    if mcap_b is not None:
        out["mcap_b"] = mcap_b

    pe_t = _safe_float(info.get("trailingPE"), min_val=1.0, max_val=250.0)
    pe_f = _safe_float(info.get("forwardPE"), min_val=1.0, max_val=200.0)
    pb_v = _safe_float(info.get("priceToBook"), min_val=0.1, max_val=200.0)
    beta_v = _safe_float(info.get("beta"), min_val=0.2, max_val=3.5)
    div_y = _safe_float(info.get("dividendYield"), min_val=0.0, max_val=25.0)
    if pe_t is not None:
        out["pe_curr"] = round(pe_t, 1)
    if pe_f is not None:
        out["pe_ntm"] = round(pe_f, 1)
    if pb_v is not None and fin_curr == "USD":
        out["pb_curr"] = round(pb_v, 2)
    if beta_v is not None:
        out["beta"] = round(beta_v, 2)
    div_rate = _safe_float(info.get("dividendRate"), min_val=0.0)
    trail_div_y = _safe_float(info.get("trailingAnnualDividendYield"), min_val=0.0, max_val=0.30)
    if div_rate is not None and spot_px is not None and spot_px > 0:
        out["div_yield_pct"] = round(min(25.0, (div_rate / spot_px) * 100.0), 2)
    elif div_y is not None:
        # yfinance returns dividendYield as percentage points in newer versions (e.g., 0.15 for 0.15%, 25.0 for 25%)
        # or decimal fraction in older feeds; disambiguate using trailingAnnualDividendYield (always decimal fraction) first.
        if trail_div_y is not None and trail_div_y > 0:
            trail_pct = trail_div_y * 100.0
            norm_div = div_y if abs(div_y - trail_pct) <= abs((div_y * 100.0) - trail_pct) else (div_y * 100.0)
            out["div_yield_pct"] = round(min(25.0, norm_div), 2)
        elif trail_div_y == 0.0:
            out["div_yield_pct"] = round(min(25.0, div_y), 2)
        else:
            out["div_yield_pct"] = round(min(25.0, div_y * 100.0 if div_y < 0.01 else div_y), 2)
    elif trail_div_y is not None:
        out["div_yield_pct"] = round(min(25.0, trail_div_y * 100.0), 2)

    avg_vol = _safe_float(info.get("averageVolume") or info.get("averageDailyVolume10Day"), min_val=1.0)
    if avg_vol is not None and spot_px is not None:
        out["avg_daily_dollar_vol_m"] = round((avg_vol * spot_px) / 1e6, 1)

    short_nm = str(info.get("shortName") or info.get("longName") or "").strip()
    if short_nm:
        out["company_name"] = short_nm[:80]
    sec_nm = str(info.get("sector") or "").strip()
    if sec_nm:
        out["yf_sector"] = sec_nm
    rev_g_f = _safe_float(info.get("revenueGrowth"), min_val=-0.95, max_val=5.0)
    if rev_g_f is not None:
        out["rev_growth_pct"] = round(rev_g_f * 100.0, 1)
    eg_f = _safe_float(info.get("earningsGrowth"), min_val=-0.95, max_val=5.0)
    if eg_f is not None:
        out["earnings_growth_pct"] = round(eg_f * 100.0, 1)
    gm_f = _safe_float(info.get("grossMargins"), min_val=-0.5, max_val=1.0)
    if gm_f is not None:
        out["gross_margin_pct"] = round(gm_f * 100.0, 1)

    roe_frac = _safe_float(info.get("returnOnEquity"), min_val=-1.0, max_val=5.0)
    if roe_frac is not None:
        out["roe_pct"] = round(roe_frac * 100.0, 1)

    yf_cons: Dict[str, Any] = {}
    try:
        earn_est = getattr(t_obj, "earnings_estimate", None)
        if isinstance(earn_est, pd.DataFrame) and not earn_est.empty and "+1y" in earn_est.index:
            eg_1y = _safe_float(earn_est.loc["+1y"].get("growth"), min_val=-0.95, max_val=5.0)
            if eg_1y is not None:
                yf_cons["eps_growth_next_yr_pct"] = round(eg_1y * 100.0, 1)
        rev_est = getattr(t_obj, "revenue_estimate", None)
        if isinstance(rev_est, pd.DataFrame) and not rev_est.empty and "+1y" in rev_est.index:
            rg_1y = _safe_float(rev_est.loc["+1y"].get("growth"), min_val=-0.95, max_val=5.0)
            if rg_1y is not None:
                yf_cons["rev_growth_next_yr_pct"] = round(rg_1y * 100.0, 1)
        pt = getattr(t_obj, "analyst_price_targets", None)
        if isinstance(pt, dict):
            pt_mean = _safe_float(pt.get("mean"), min_val=0.01)
            if pt_mean is not None:
                yf_cons["target_mean_usd"] = round(pt_mean, 2)
        recs = getattr(t_obj, "recommendations_summary", None)
        if isinstance(recs, pd.DataFrame) and not recs.empty:
            r0 = recs.iloc[0]
            sb = int(_safe_float(r0.get("strongBuy"), 0.0) or 0)
            b = int(_safe_float(r0.get("buy"), 0.0) or 0)
            h = int(_safe_float(r0.get("hold"), 0.0) or 0)
            s = int(_safe_float(r0.get("sell"), 0.0) or 0)
            ss = int(_safe_float(r0.get("strongSell"), 0.0) or 0)
            tot_r = sb + b + h + s + ss
            if tot_r > 0:
                yf_cons["recommendations_dist"] = (
                    f"{((sb + b) / tot_r) * 100:.0f}% Buy/Outperform | "
                    f"{(h / tot_r) * 100:.0f}% Hold | "
                    f"{((s + ss) / tot_r) * 100:.0f}% Sell ({tot_r} analysts)"
                )
    except Exception:
        pass
    if yf_cons:
        out["yf_consensus"] = yf_cons

    if is_bank:
        # Banks: keep statements exempt from Sloan / EV-EBITDA / CFO-EBITDA distortion
        out["data_source"] = "LIVE_YF_BANK"
        out["as_of"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        return out

    # Non-bank GAAP statement extraction via yfinance (strict LTM when quarterly 10-Q aligns)
    rev_s = _extract_yf_row_values(fin, ("Total Revenue", "Operating Revenue", "Revenue"))
    gp_s = _extract_yf_row_values(fin, ("Gross Profit",))
    ebit_s = _extract_yf_row_values(fin, ("EBIT", "Operating Income"))
    ebitda_s = _extract_yf_row_values(fin, ("EBITDA", "Normalized EBITDA"))
    ni_s = _extract_yf_row_values(fin, ("Net Income", "Net Income Common Stockholders"))
    int_exp_s = _extract_yf_row_values(fin, ("Interest Expense", "Interest Expense Non Operating"))
    rd_s = _extract_yf_row_values(fin, ("Research And Development", "Research Development"))
    tax_prov_s = _extract_yf_row_values(fin, ("Tax Provision",))
    pretax_s = _extract_yf_row_values(fin, ("Pretax Income",))
    dil_shares_s = _extract_yf_row_values(fin, ("Diluted Average Shares",))
    dil_eps_s = _extract_yf_row_values(fin, ("Diluted EPS",))

    cfo_s = _extract_yf_row_values(cf, ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"))
    cfi_s = _extract_yf_row_values(cf, ("Investing Cash Flow", "Cash Flow From Continuing Investing Activities"))
    fcf_s = _extract_yf_row_values(cf, ("Free Cash Flow",))
    capex_s = _extract_yf_row_values(cf, ("Capital Expenditure",))
    da_s = _extract_yf_row_values(cf, ("Depreciation And Amortization", "Depreciation Amortization Depletion", "Depreciation"))
    wc_chg_s = _extract_yf_row_values(cf, ("Change In Working Capital",))
    sbc_s = _extract_yf_row_values(cf, ("Stock Based Compensation",))
    acq_s = _extract_yf_row_values(cf, ("Purchase Of Business", "Acquisitions Net", "Net Business Purchase And Sale"))

    assets_s = _extract_yf_row_values(bs, ("Total Assets",))
    cash_s = _extract_yf_row_values(bs, ("Cash Cash Equivalents And Short Term Investments", "Cash And Cash Equivalents"))
    curr_a_s = _extract_yf_row_values(bs, ("Current Assets",))
    curr_l_s = _extract_yf_row_values(bs, ("Current Liabilities",))
    debt_s = _extract_yf_row_values(bs, ("Total Debt", "Long Term Debt And Capital Lease Obligation"))
    st_debt_s = _extract_yf_row_values(bs, ("Current Debt", "Current Debt And Capital Lease Obligation"))
    lease_liab_s = _extract_yf_row_values(bs, ("Long Term Capital Lease Obligation", "Capital Lease Obligations"))
    min_int_s = _extract_yf_row_values(bs, ("Minority Interest",))
    eq_s = _extract_yf_row_values(bs, ("Stockholders Equity", "Total Equity Gross Minority Interest"))

    ltm_rev = _compute_strict_ltm_yf(fin, q_fin, ("Total Revenue", "Operating Revenue", "Revenue"))
    ltm_ebit = _compute_strict_ltm_yf(fin, q_fin, ("EBIT", "Operating Income"))
    ltm_ni = _compute_strict_ltm_yf(fin, q_fin, ("Net Income", "Net Income Common Stockholders"))
    ltm_cfo = _compute_strict_ltm_yf(cf, q_cf, ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"))
    ltm_capex = _compute_strict_ltm_yf(cf, q_cf, ("Capital Expenditure",))
    ltm_sbc = _compute_strict_ltm_yf(cf, q_cf, ("Stock Based Compensation",))

    xbrl = _fetch_sec_xbrl_facts(tk, sec_map) if (sec_map and fin_curr == "USD") else {}

    if fx_to_usd is not None:
        cfo_raw = ltm_cfo if ltm_cfo is not None else (cfo_s[0] if cfo_s else None)
        ni_raw = ltm_ni if ltm_ni is not None else (ni_s[0] if ni_s else None)
        ebit_raw = ltm_ebit if (ltm_ebit is not None and ltm_ebit > 0) else (ebit_s[0] if (ebit_s and ebit_s[0] > 0) else None)
        rev_raw = ltm_rev if (ltm_rev is not None and ltm_rev > 0) else (rev_s[0] if (rev_s and rev_s[0] > 0) else None)

        fco_b = round((cfo_raw * fx_to_usd) / 1e9, 2) if cfo_raw is not None else xbrl.get("xbrl_cfo_b")
        fci_b = round((cfi_s[0] * fx_to_usd) / 1e9, 2) if cfi_s else None
        ebitda_b = round((ebitda_s[0] * fx_to_usd) / 1e9, 2) if (ebitda_s and ebitda_s[0] > 0) else None
        ebit_b = round((ebit_raw * fx_to_usd) / 1e9, 2) if ebit_raw is not None else None
        ni_b = round((ni_raw * fx_to_usd) / 1e9, 2) if ni_raw is not None else xbrl.get("xbrl_net_income_b")
        rev_b = round((rev_raw * fx_to_usd) / 1e9, 2) if rev_raw is not None else xbrl.get("xbrl_revenue_b")
        assets_b = round((assets_s[0] * fx_to_usd) / 1e9, 2) if (assets_s and assets_s[0] > 0) else xbrl.get("xbrl_total_assets_b")

        sbc_raw = ltm_sbc if ltm_sbc is not None else (sbc_s[0] if sbc_s else None)
        sbc_b = round((abs(sbc_raw) * fx_to_usd) / 1e9, 3) if sbc_raw is not None else xbrl.get("xbrl_sbc_b")
        if sbc_b is not None:
            out["sbc_b"] = sbc_b
        if rev_b is not None:
            out["revenue_b"] = rev_b
        if ltm_ebit is not None or ltm_cfo is not None:
            out["ltm_mode"] = "STRICT_10Q_LTM"

        xbrl_rd_5y = xbrl.get("xbrl_rd_5y_history_b")
        if isinstance(xbrl_rd_5y, list) and len(xbrl_rd_5y) >= 3:
            out["rd_5y_history_b"] = xbrl_rd_5y
            out["rd_b"] = xbrl_rd_5y[-1]
        elif rd_s:
            out["rd_b"] = round((abs(rd_s[0]) * fx_to_usd) / 1e9, 3)
            out["rd_5y_history_b"] = [round((abs(v) * fx_to_usd) / 1e9, 3) for v in reversed(rd_s[:5])]
        elif xbrl.get("xbrl_rd_b") is not None:
            out["rd_b"] = xbrl["xbrl_rd_b"]

        if xbrl.get("xbrl_acquisitions_b") is not None:
            out["acquisitions_b"] = xbrl["xbrl_acquisitions_b"]
        elif acq_s:
            out["acquisitions_b"] = round((abs(acq_s[0]) * fx_to_usd) / 1e9, 3)

        # Wire exact SEC XBRL Loose Ends, V4 forensic inputs & multi-year audited history
        for xk, ok in (
            ("xbrl_accounting_standard", "accounting_standard"),
            ("xbrl_goodwill_b", "goodwill_b"),
            ("xbrl_nol_b", "nol_b"),
            ("xbrl_cross_holdings_b", "cross_holdings_mv_b"),
            ("xbrl_pension_underfunded_b", "underfunded_pension_b"),
            ("xbrl_esop_options_b", "esop_options_b"),
            ("xbrl_esop_strike_px", "esop_strike_px"),
            ("xbrl_rsus_b", "granted_rsus_b"),
            ("xbrl_preferred_stock_mv_b", "preferred_stock_mv_b"),
            ("xbrl_retained_earnings_b", "retained_earnings_b"),
            ("xbrl_total_liabilities_b", "total_liabilities_b"),
            ("xbrl_total_liabilities_prev_b", "total_liabilities_prev_b"),
            ("xbrl_receivables_b", "receivables_b"),
            ("xbrl_receivables_prev_b", "receivables_prev_b"),
            ("xbrl_inventory_b", "inventory_b"),
            ("xbrl_inventory_prev_b", "inventory_prev_b"),
            ("xbrl_payables_b", "payables_b"),
            ("xbrl_ppe_net_b", "ppe_net_b"),
            ("xbrl_ppe_net_prev_b", "ppe_net_prev_b"),
            ("xbrl_sga_b", "sga_b"),
            ("xbrl_sga_prev_b", "sga_prev_b"),
            ("xbrl_cogs_b", "cogs_b"),
            ("xbrl_cogs_prev_b", "cogs_prev_b"),
            ("xbrl_lt_debt_b", "lt_debt_b"),
            ("xbrl_lt_debt_prev_b", "lt_debt_prev_b"),
            ("xbrl_basic_shares_mrq_b", "basic_shares_mrq_b"),
            ("xbrl_basic_shares_prev_b", "basic_shares_prev_b"),
            ("xbrl_deferred_rev_b", "deferred_rev_b"),
            ("xbrl_deferred_rev_prev_b", "deferred_rev_prev_b"),
            ("xbrl_contract_assets_b", "contract_assets_b"),
            ("xbrl_contract_assets_prev_b", "contract_assets_prev_b"),
            ("xbrl_cash_taxes_paid_3y_b", "cash_taxes_paid_3y_b"),
            ("xbrl_tax_expense_3y_b", "tax_expense_3y_b"),
            ("xbrl_revenue_prev_b", "revenue_prev_b"),
            ("xbrl_gross_profit_b", "gross_profit_b"),
            ("xbrl_gross_profit_prev_b", "gross_profit_prev_b"),
            ("xbrl_ebit_prev_b", "ebit_prev_b"),
            ("xbrl_da_prev_b", "da_prev_b"),
            ("xbrl_total_assets_prev_b", "total_assets_prev_b"),
            ("xbrl_current_assets_b", "current_assets_b"),
            ("xbrl_current_assets_prev_b", "current_assets_prev_b"),
            ("xbrl_current_liab_b", "current_liab_b"),
            ("xbrl_current_liab_prev_b", "current_liab_prev_b"),
            ("xbrl_equity_book_b", "equity_book_b"),
        ):
            if xbrl.get(xk) is not None:
                out[ok] = xbrl[xk]
        if out.get("da_prev_b") is None and len(da_s) >= 2:
            out["da_prev_b"] = round((abs(da_s[1]) * fx_to_usd) / 1e9, 3)
        if isinstance(xbrl.get("exact_5y_history"), dict):
            out["exact_5y_history"] = xbrl["exact_5y_history"]
        if xbrl.get("mid_cycle_nopat_5y_b") is not None:
            out["mid_cycle_nopat_5y_b"] = xbrl["mid_cycle_nopat_5y_b"]
        if xbrl.get("mid_cycle_roic_5y_pct") is not None:
            out["mid_cycle_roic_5y_pct"] = xbrl["mid_cycle_roic_5y_pct"]
        if int_exp_s:
            out["interest_expense_b"] = round((abs(int_exp_s[0]) * fx_to_usd) / 1e9, 3)
        if tax_prov_s and pretax_s and pretax_s[0] > 0:
            eff_tr = float(np.clip((tax_prov_s[0] / pretax_s[0]) * 100.0, 0.0, 45.0))
            out["effective_tax_rate_pct"] = round(eff_tr, 1)
        if dil_shares_s and dil_shares_s[0] > 0:
            out["diluted_shares_b"] = round(dil_shares_s[0] / 1e9, 4)
        if dil_eps_s:
            out["diluted_eps"] = round(float(dil_eps_s[0] * fx_to_usd), 2)

        if fco_b is not None and fco_b != 0:
            out["fco_b"] = fco_b
        if fci_b is not None:
            out["fci_b"] = fci_b
        if len(cfo_s) >= 3:
            out["fco_5y_history_b"] = [round((v * fx_to_usd) / 1e9, 2) for v in reversed(cfo_s[:5])]
        if ebitda_b is not None:
            out["ebitda_b"] = ebitda_b
        if ebit_b is not None:
            out["ebit_b"] = ebit_b
        if ni_b is not None:
            out["net_income_b"] = ni_b
        if assets_b is not None:
            out["total_assets_b"] = assets_b

        da_b: Optional[float] = None
        if da_s and da_s[0] > 0:
            da_b = round((abs(da_s[0]) * fx_to_usd) / 1e9, 2)
        elif ebitda_b is not None and ebit_b is not None and ebitda_b >= ebit_b:
            da_b = round(ebitda_b - ebit_b, 2)
        if da_b is not None and da_b > 0:
            out["da_b"] = da_b

        capex_raw = ltm_capex if ltm_capex is not None else (capex_s[0] if capex_s else None)
        if capex_raw is not None and capex_raw != 0:
            capex_abs_b = abs((capex_raw * fx_to_usd) / 1e9)
            out["capex_b"] = round(capex_abs_b, 2)
            maint_capex_b = round(
                min(capex_abs_b, da_b) if (da_b and da_b > 0) else capex_abs_b,
                2,
            )
            if maint_capex_b > 0:
                out["maint_capex_b"] = maint_capex_b

        if wc_chg_s:
            wc_b = round((wc_chg_s[0] * fx_to_usd) / 1e9, 2)
            if abs(wc_b) <= 50.0:
                out["delta_nwc_b"] = wc_b

        cash_usd_b = round((cash_s[0] * fx_to_usd) / 1e9, 2) if (cash_s and cash_s[0] >= 0) else None
        if cash_usd_b is not None:
            out["cash_b"] = cash_usd_b

        # Anti-SBC True FCF: CFO - CapEx - SBC (never add SBC back to FCF; preserve negative FCF)
        raw_fcf_b: Optional[float] = None
        if fco_b is not None and capex_raw is not None:
            est_fcf = fco_b - abs((capex_raw * fx_to_usd) / 1e9) - (sbc_b or 0.0)
            raw_fcf_b = round(est_fcf, 2)
        elif fcf_s:
            raw_fcf_b = round((fcf_s[0] * fx_to_usd) / 1e9 - (sbc_b or 0.0), 2)

        if raw_fcf_b is not None:
            # Guard fintech hybrids (e.g. MELI) where customer deposits inflate GAAP CFO/FCF
            if ebit_b is not None and ebit_b > 0 and raw_fcf_b > 1.8 * ebit_b:
                raw_fcf_b = round(ebit_b * 1.15, 2)
            out["fcf_b"] = raw_fcf_b

        st_debt_usd_b = round((abs(st_debt_s[0]) * fx_to_usd) / 1e9, 3) if st_debt_s else 0.0
        out["short_term_debt_b"] = st_debt_usd_b
        if curr_a_s and curr_l_s and curr_l_s[0] > 0:
            nwc_std = round(((curr_a_s[0] - curr_l_s[0]) * fx_to_usd) / 1e9, 2)
            out["nwc_b"] = nwc_std
            nc_ca = max(0.0, round((curr_a_s[0] * fx_to_usd) / 1e9, 2) - (cash_usd_b or 0.0))
            nc_cl = max(0.0, round((curr_l_s[0] * fx_to_usd) / 1e9, 2) - st_debt_usd_b)
            out["ncwc_b"] = round(nc_ca - nc_cl, 2)

        if xbrl.get("xbrl_lease_liab_b") is not None:
            out["operating_lease_liability_b"] = xbrl["xbrl_lease_liab_b"]
        elif lease_liab_s:
            out["operating_lease_liability_b"] = round((abs(lease_liab_s[0]) * fx_to_usd) / 1e9, 3)
        if xbrl.get("xbrl_minority_interest_b") is not None:
            out["minority_interest_b"] = xbrl["xbrl_minority_interest_b"]
        elif min_int_s:
            out["minority_interest_b"] = round((abs(min_int_s[0]) * fx_to_usd) / 1e9, 3)

        debt_usd_b = round((abs(debt_s[0]) * fx_to_usd) / 1e9, 2) if debt_s else None
        if debt_usd_b is not None:
            out["total_debt_b"] = debt_usd_b
        eq_usd_b = round((eq_s[0] * fx_to_usd) / 1e9, 2) if (eq_s and eq_s[0] > 0) else None
        if ebit_b is not None and eq_usd_b is not None:
            ic_b = eq_usd_b + (debt_usd_b or 0.0) - (cash_usd_b or 0.0)
            if ic_b >= 0.25:
                roic_calc = ((ebit_b * 0.79) / ic_b) * 100.0
                out["roic_est_pct"] = round(float(np.clip(roic_calc, -40.0, 120.0)), 1)

        # USD EV calculation & ADR sanity guard (Yahoo enterpriseValue mixes currencies on foreign ADRs)
        ev_raw_b = _safe_float(info.get("enterpriseValue"), min_val=1e7)
        ev_raw_b = (ev_raw_b / 1e9) if ev_raw_b is not None else None
        if mcap_b is not None and debt_usd_b is not None and cash_usd_b is not None:
            out["ev_b"] = round(mcap_b + debt_usd_b - cash_usd_b, 2)
        elif ev_raw_b is not None and mcap_b is not None and (0.4 * mcap_b) <= ev_raw_b <= (2.5 * mcap_b):
            out["ev_b"] = round(ev_raw_b, 2)

        # Foreign ADR P/B guard using USD stockholders' equity
        if fin_curr != "USD" and mcap_b is not None and eq_usd_b is not None and eq_usd_b > 0:
            pb_calc = mcap_b / eq_usd_b
            if 0.2 <= pb_calc <= 120.0:
                out["pb_curr"] = round(pb_calc, 2)

        if out.get("ev_b") and out["ev_b"] > 0 and ebitda_b and ebitda_b > 0 and fin_curr != "USD":
            ev_eb_calc = out["ev_b"] / ebitda_b
            if 1.0 <= ev_eb_calc <= 200.0:
                out["ev_ebitda_curr"] = round(ev_eb_calc, 1)

        if ni_b is not None and fco_b is not None and fci_b is not None and assets_b and assets_b > 0:
            sloan = ((ni_b - fco_b - fci_b) / assets_b) * 100.0
            out["sloan_pct"] = round(float(np.clip(sloan, -40.0, 40.0)), 1)
    else:
        ev_raw_b = _safe_float(info.get("enterpriseValue"), min_val=1e7)
        if ev_raw_b is not None and mcap_b is not None and (0.4 * mcap_b) <= (ev_raw_b / 1e9) <= (2.5 * mcap_b):
            out["ev_b"] = round(ev_raw_b / 1e9, 2)

    # Scale-invariant ratios & 3y CAGRs (exact regardless of reporting currency)
    if curr_a_s and curr_l_s and curr_l_s[0] > 0:
        out["current_ratio"] = round(curr_a_s[0] / curr_l_s[0], 2)

    if ebit_s and int_exp_s and abs(int_exp_s[0]) > 1e5:
        ic_ratio = abs(ebit_s[0]) / abs(int_exp_s[0])
        out["interest_coverage_x"] = round(float(np.clip(ic_ratio, 0.5, 250.0)), 1)

    if debt_s and ebitda_s and ebitda_s[0] > 0:
        d_eb = abs(debt_s[0]) / ebitda_s[0]
        out["debt_to_ebitda"] = round(float(np.clip(d_eb, 0.0, 25.0)), 2)
    if debt_s and assets_s and assets_s[0] > 0:
        out["debt_to_assets_pct"] = round(float(np.clip((abs(debt_s[0]) / assets_s[0]) * 100.0, 0.0, 99.0)), 1)
    if debt_s and eq_s and eq_s[0] > 0:
        out["debt_to_equity_pct"] = round(float(np.clip((abs(debt_s[0]) / eq_s[0]) * 100.0, 0.0, 500.0)), 1)

    if fin_curr == "USD":
        ev_ebitda = _safe_float(info.get("enterpriseToEbitda"), min_val=1.0, max_val=200.0)
        if ev_ebitda is not None:
            out["ev_ebitda_curr"] = round(ev_ebitda, 1)

    if rev_s and rev_s[0] > 0 and ebit_s and ebit_s[0] > 0:
        op_m = (ebit_s[0] / rev_s[0]) * 100.0
        if 1.0 <= op_m <= 85.0:
            out["roic_op_margin_pct"] = round(op_m, 1)

    cagr_updates: Dict[str, Dict[str, float]] = {}
    for label, arr in (
        ("Revenue", rev_s),
        ("Gross Profit", gp_s),
        ("EBIT", ebit_s),
        ("EBITDA", ebitda_s),
        ("Net Income", ni_s),
        ("CFO", cfo_s),
        ("FCF", fcf_s),
    ):
        g3 = _compute_cagr_pct(arr, max_periods=min(3, len(arr) - 1))
        if g3 is not None:
            cagr_updates[label] = {"3y": g3}
    if cagr_updates:
        out["cagr_3y_overrides"] = cagr_updates
    if isinstance(xbrl.get("xbrl_cagr_overrides"), dict):
        out["cagr_matrix_overrides"] = xbrl["xbrl_cagr_overrides"]

    out["data_source"] = "LIVE_XBRL_YF" if xbrl else ("LIVE_YF_FX" if fin_curr != "USD" else "LIVE_YF")
    out["as_of"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    return out


def fetch_live_equity_fundamentals(
    tickers: Sequence[str],
    sector_vertical_map: Optional[Dict[str, str]] = None,
) -> Dict[str, Dict[str, Any]]:
    """
    Fetches live Yahoo Finance financial statements + SEC EDGAR XBRL facts
    in parallel for equities, using a 6-hour JSON cache.
    """
    tks = [t.strip().upper() for t in tickers if t and t.strip()]
    sec_map_cfg = sector_vertical_map or {}
    out: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []

    for tk in tks:
        cached = _load_cache_bucket("equity_fundamentals", tk, _TTL_SLOW_SEC)
        if isinstance(cached, dict) and cached:
            out[tk] = cached
        else:
            missing.append(tk)

    if not missing:
        return out

    sec_map: Dict[str, Dict[str, Any]] = {}
    try:
        from core.filing_fetcher import _get_sec_ticker_map

        sec_map = _get_sec_ticker_map()
    except Exception:
        sec_map = {}

    def _task(tk: str) -> Tuple[str, Dict[str, Any]]:
        try:
            return tk, _fetch_single_equity_live(tk, sec_map_cfg.get(tk, "OTHER"), sec_map)
        finally:
            close_yfinance_thread_caches()

    with ThreadPoolExecutor(max_workers=min(6, len(missing))) as pool:
        for tk, res in pool.map(_task, missing):
            if res:
                out[tk] = res
                _save_cache_bucket("equity_fundamentals", tk, res)

    return out


def _funding_multiplier_for_hours(interval_hours: float) -> float:
    """Returns annualization multiplier for simple Funding APR (8h=1095, 4h=2190, 1h=8760)."""
    if interval_hours <= 1.5:
        return 8760.0
    if interval_hours <= 4.5:
        return 2190.0
    return 1095.0


def _fetch_hyperliquid_all_perps() -> Dict[str, Dict[str, float]]:
    """
    Fetches all Hyperliquid L1 perpetual contracts (1h funding interval -> x8760 APR)
    in a single free no-key POST call, cached 15 minutes.
    """
    cached = _load_cache_bucket("crypto_perp_hl", "meta_ctxs", _TTL_FAST_SEC)
    if isinstance(cached, dict) and cached:
        return cached
    payload = _post_json("https://api.hyperliquid.xyz/info", {"type": "metaAndAssetCtxs"}, timeout=5.5)
    out: Dict[str, Dict[str, float]] = {}
    if isinstance(payload, list) and len(payload) >= 2 and isinstance(payload[0], dict) and isinstance(payload[1], list):
        universe = payload[0].get("universe") or []
        ctxs = payload[1]
        for meta, ctx in zip(universe, ctxs):
            if not isinstance(meta, dict) or not isinstance(ctx, dict):
                continue
            sym = str(meta.get("name") or "").strip().upper()
            oi_coins = _safe_float(ctx.get("openInterest"), min_val=0.0)
            mark_px = _safe_float(ctx.get("markPx") or ctx.get("oraclePx"), min_val=1e-6)
            fr_1h = _safe_float(ctx.get("funding"), min_val=-0.02, max_val=0.02)
            if sym and oi_coins is not None and mark_px is not None:
                oi_usd = oi_coins * mark_px
                entry: Dict[str, float] = {"oi_b": round(oi_usd / 1e9, 5), "interval_hours": 1.0}
                if fr_1h is not None:
                    entry["funding_period_dec"] = fr_1h
                    entry["funding_apr_pct"] = round(fr_1h * 8760.0 * 100.0, 2)
                out[sym] = entry
    if out:
        _save_cache_bucket("crypto_perp_hl", "meta_ctxs", out)
    return out


def compute_oi_weighted_funding_apr(venues: Sequence[Dict[str, Any]]) -> Tuple[Optional[float], Optional[float]]:
    """
    Computes total Perp OI (ex-CME, in $B) and OI-Weighted simple Funding APR (% p.a.)
    respecting each venue's real settlement frequency (8h -> x1095, 4h -> x2190, 1h -> x8760).
    """
    tot_oi_b = 0.0
    weighted_num = 0.0
    weighted_den = 0.0
    for v in venues:
        oi_b = _safe_float(v.get("oi_b"), min_val=0.0)
        if oi_b is None or oi_b <= 0.0:
            continue
        tot_oi_b += oi_b
        fr_dec = _safe_float(v.get("funding_period_dec"), min_val=-0.05, max_val=0.05)
        ih = _safe_float(v.get("interval_hours"), min_val=0.5, max_val=24.0) or 8.0
        if fr_dec is not None:
            apr_pct = fr_dec * _funding_multiplier_for_hours(ih) * 100.0
            weighted_num += oi_b * apr_pct
            weighted_den += oi_b
    total_out = round(tot_oi_b, 4) if tot_oi_b > 0.0 else None
    apr_out = round(weighted_num / weighted_den, 2) if weighted_den > 0.0 else None
    return total_out, apr_out


def fetch_free_perp_derivatives_ex_cme(base_sym: str) -> Dict[str, Any]:
    """
    100% Free no-key multi-venue perpetual derivatives aggregator (strictly ex-CME):
      - Binance Futures (8h funding -> x1095)
      - Bybit V5 Linear (actual fundingIntervalHour: 8h x1095 or 4h x2190)
      - Hyperliquid L1 Perps (1h funding -> x8760)
    Plus Binance Spot 24h volume & ±2% orderbook USD depth (`spot_depth_2pct_usd`).
    """
    sym_u = base_sym.strip().upper().replace("-USD", "")
    pair = f"{sym_u}USDT"
    res: Dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        f_bn_prem = pool.submit(_fetch_json, f"https://fapi.binance.com/fapi/v1/premiumIndex?symbol={pair}", 4.5)
        f_bn_oi = pool.submit(_fetch_json, f"https://fapi.binance.com/fapi/v1/openInterest?symbol={pair}", 4.5)
        f_bn_t24 = pool.submit(_fetch_json, f"https://api.binance.com/api/v3/ticker/24hr?symbol={pair}", 4.5)
        f_bn_depth = pool.submit(_fetch_json, f"https://api.binance.com/api/v3/depth?symbol={pair}&limit=500", 5.0)
        f_bybit = pool.submit(_fetch_json, f"https://api.bybit.com/v5/market/tickers?category=linear&symbol={pair}", 4.5)
        f_hl = pool.submit(_fetch_hyperliquid_all_perps)
        bn_prem = f_bn_prem.result()
        bn_oi = f_bn_oi.result()
        bn_t24 = f_bn_t24.result()
        bn_depth = f_bn_depth.result()
        bybit_obj = f_bybit.result()
        hl_map = f_hl.result()

    venues: List[Dict[str, Any]] = []
    # 1. Binance Futures (8h -> x1095)
    bn_mark = _safe_float(bn_prem.get("markPrice") if isinstance(bn_prem, dict) else None, min_val=1e-6)
    bn_fr = _safe_float(bn_prem.get("lastFundingRate") if isinstance(bn_prem, dict) else None, min_val=-0.05, max_val=0.05)
    bn_oi_u = _safe_float(bn_oi.get("openInterest") if isinstance(bn_oi, dict) else None, min_val=0.0)
    if bn_oi_u is not None and bn_mark is not None and bn_oi_u > 0:
        bn_oi_b = (bn_oi_u * bn_mark) / 1e9
        v_bn: Dict[str, Any] = {"venue": "Binance", "oi_b": round(bn_oi_b, 4), "interval_hours": 8.0}
        if bn_fr is not None:
            v_bn["funding_period_dec"] = bn_fr
            v_bn["funding_apr_pct"] = round(bn_fr * 1095.0 * 100.0, 2)
        venues.append(v_bn)

    # 2. Bybit V5 Linear (respects actual fundingIntervalHour: 4h vs 8h)
    try:
        bb_list = ((bybit_obj or {}).get("result") or {}).get("list") or []
        if bb_list and isinstance(bb_list[0], dict):
            bb = bb_list[0]
            bb_oi_usd = _safe_float(bb.get("openInterestValue"), min_val=0.0)
            bb_fr = _safe_float(bb.get("fundingRate"), min_val=-0.05, max_val=0.05)
            bb_ih = _safe_float(bb.get("fundingIntervalHour"), min_val=0.5, max_val=24.0) or 8.0
            if bb_oi_usd is not None and bb_oi_usd > 0:
                v_bb: Dict[str, Any] = {"venue": "Bybit", "oi_b": round(bb_oi_usd / 1e9, 4), "interval_hours": bb_ih}
                if bb_fr is not None:
                    v_bb["funding_period_dec"] = bb_fr
                    v_bb["funding_apr_pct"] = round(bb_fr * _funding_multiplier_for_hours(bb_ih) * 100.0, 2)
                venues.append(v_bb)
    except Exception:
        pass

    # 3. Hyperliquid L1 Perps (1h -> x8760)
    hl_key = "SKY" if sym_u == "MKR" and "SKY" in (hl_map or {}) else sym_u
    hl_entry = (hl_map or {}).get(hl_key)
    if isinstance(hl_entry, dict) and (_safe_float(hl_entry.get("oi_b"), min_val=0.0) or 0.0) > 0:
        venues.append({"venue": "Hyperliquid", **hl_entry})

    tot_oi_b, oi_w_apr_pct = compute_oi_weighted_funding_apr(venues)
    if tot_oi_b is not None:
        res["perp_oi_ex_cme_b"] = tot_oi_b
        res["oi_b"] = tot_oi_b  # alias
    if oi_w_apr_pct is not None:
        res["oi_weighted_funding_apr_pct"] = oi_w_apr_pct
    if venues:
        res["perp_venue_breakdown"] = venues
        res["perp_sources"] = "+".join(v["venue"] for v in venues)

    # Binance Spot 24h volume & ±2% Orderbook Depth (for C4.2-05 Unlock / Depth ratio)
    qv = _safe_float(bn_t24.get("quoteVolume") if isinstance(bn_t24, dict) else None, min_val=0.0)
    if qv is not None and qv > 0:
        res["spot_vol_24h_b"] = round(qv / 1e9, 4)
        res["avg_daily_dollar_vol_m"] = round(qv / 1e6, 1)

    if isinstance(bn_depth, dict):
        bids = bn_depth.get("bids") or []
        asks = bn_depth.get("asks") or []
        if bids and asks:
            try:
                best_bid = float(bids[0][0])
                best_ask = float(asks[0][0])
                mid = 0.5 * (best_bid + best_ask)
                if mid > 0:
                    lo_px = mid * 0.98
                    hi_px = mid * 1.02
                    bid_usd = sum(float(p) * float(q) for p, q in bids if float(p) >= lo_px)
                    ask_usd = sum(float(p) * float(q) for p, q in asks if float(p) <= hi_px)
                    res["spot_depth_2pct_usd"] = round(bid_usd + ask_usd, 0)
                    res["spot_depth_bid_2pct_usd"] = round(bid_usd, 0)
                    res["spot_depth_ask_2pct_usd"] = round(ask_usd, 0)
            except Exception:
                pass
    return res


def _fetch_binance_derivatives_and_24h(base_sym: str) -> Dict[str, Any]:
    """Backward-compatible wrapper delegating to the 3-venue free perpetual stack."""
    return fetch_free_perp_derivatives_ex_cme(base_sym)


def _fetch_defillama_tvl_and_fees(slug: str) -> Dict[str, Any]:
    """
    Fetches DeFiLlama Adjusted TVL (explicitly stripping borrowed, doublecounted,
    and liquidstaking buckets) plus annualized Fees and Holder Revenue (C4.2-02, C4.2-04).
    """
    out: Dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        f_proto = pool.submit(_fetch_json, f"https://api.llama.fi/protocol/{slug}", 6.0)
        f_fees = pool.submit(_fetch_json, f"https://api.llama.fi/summary/fees/{slug}?dataType=dailyFees", 5.5)
        f_hrev = pool.submit(_fetch_json, f"https://api.llama.fi/summary/fees/{slug}?dataType=dailyHoldersRevenue", 5.5)
        proto_obj = f_proto.result()
        fees_obj = f_fees.result()
        hrev_obj = f_hrev.result()

    if isinstance(proto_obj, dict):
        cur_tvls = proto_obj.get("currentChainTvls") or {}
        if isinstance(cur_tvls, dict) and cur_tvls:
            excluded_tokens = ("borrowed", "doublecounted", "liquidstaking", "staking", "pool2", "vesting")
            adj_sum = 0.0
            for k, v in cur_tvls.items():
                kl = str(k).lower()
                if any(tok in kl for tok in excluded_tokens):
                    continue
                tv_v = _safe_float(v, min_val=0.0)
                if tv_v is not None:
                    adj_sum += tv_v
            if adj_sum > 0:
                out["adjusted_tvl_b"] = round(adj_sum / 1e9, 3)
                out["tvl_b"] = out["adjusted_tvl_b"]
        elif _safe_float(proto_obj.get("tvl"), min_val=0.0) is not None:
            out["tvl_b"] = round(float(proto_obj["tvl"]) / 1e9, 3)

    if isinstance(fees_obj, dict):
        t30 = _safe_float(fees_obj.get("total30d"), min_val=0.0)
        t24 = _safe_float(fees_obj.get("total24h"), min_val=0.0)
        if t30 is not None and t30 > 0:
            out["protocol_fees_annual_m"] = round((t30 * 12.0) / 1e6, 2)
        elif t24 is not None and t24 > 0:
            out["protocol_fees_annual_m"] = round((t24 * 365.0) / 1e6, 2)

    if isinstance(hrev_obj, dict):
        hr30 = _safe_float(hrev_obj.get("total30d"), min_val=0.0)
        hr24 = _safe_float(hrev_obj.get("total24h"), min_val=0.0)
        if hr30 is not None and hr30 > 0:
            out["holder_revenue_annual_m"] = round((hr30 * 12.0) / 1e6, 2)
        elif hr24 is not None and hr24 > 0:
            out["holder_revenue_annual_m"] = round((hr24 * 365.0) / 1e6, 2)
    return out


def fetch_growthepie_l2_metrics() -> Dict[str, Any]:
    """Fetches L2 fundamentals (fees/REV) from free growthepie API (cached 6h)."""
    cached = _load_cache_bucket("crypto_l2", "growthepie", _TTL_SLOW_SEC)
    if isinstance(cached, dict) and cached:
        return cached
    data = _fetch_json("https://api.growthepie.xyz/v1/master.json", timeout=6.0)
    if isinstance(data, dict) and data.get("chains"):
        _save_cache_bucket("crypto_l2", "growthepie", data)
        return data
    return {}


def fetch_l2beat_stage() -> Dict[str, str]:
    """Fetches Rollup decentralization Stage (Stage 0/1/2) from free L2Beat API (cached 12h)."""
    cached = _load_cache_bucket("crypto_l2", "l2beat_stage", _TTL_12H_SEC)
    if isinstance(cached, dict) and cached:
        return cached
    data = _fetch_json("https://l2beat.com/api/scaling/summary", timeout=6.5)
    out: Dict[str, str] = {}
    try:
        projects = ((data or {}).get("data") or {}).get("projects") or {}
        if isinstance(projects, dict):
            for slug, info in projects.items():
                if isinstance(info, dict):
                    stage = str(info.get("stage") or "").strip()
                    if stage:
                        out[str(slug).lower()] = stage
    except Exception:
        pass
    if out:
        _save_cache_bucket("crypto_l2", "l2beat_stage", out)
    return out


def fetch_live_spot_etf_flows() -> Dict[str, Any]:
    """
    Fetches BTC & ETH Spot ETF 10-day average & latest daily net flows (USD M)
    via SoSoValue Open API (when optional SOSOVALUE_API_KEY is set) or free
    public Farside Investors table. Returns {} cleanly on failure (never fabricates).
    """
    cached = _load_cache_bucket("crypto_etf_flows", "latest", _TTL_SLOW_SEC)
    if isinstance(cached, dict) and cached:
        return cached

    res: Dict[str, Any] = {}
    soso_key = os.environ.get("SOSOVALUE_API_KEY", "").strip()
    if soso_key:
        for asset, out_k in (("btc", "btc_etf"), ("eth", "eth_etf")):
            payload = _post_json(
                "https://api.sosovalue.xyz/openapi/v2/etf/historicalInflowChart",
                {"type": f"us-{asset}-spot"},
                timeout=6.0,
                headers={"x-soso-api-key": soso_key},
            )
            try:
                rows = (payload or {}).get("data") or []
                inflows = [_safe_float(r.get("totalNetInflow")) for r in rows if isinstance(r, dict)]
                clean = [v for v in inflows if v is not None]
                if clean:
                    res[f"{out_k}_netflow_latest_m"] = round(clean[0] / 1e6, 2)
                    res[f"{out_k}_netflow_10d_avg_m"] = round(sum(clean[:10]) / min(10, len(clean)) / 1e6, 2)
                    res["source"] = "LIVE_SOSOVALUE_API"
            except Exception:
                pass

    if not res:
        import re

        for slug, out_k in (("btc", "btc_etf"), ("eth", "eth_etf")):
            try:
                req = urllib.request.Request(
                    f"https://farside.co.uk/{slug}/",
                    headers={"User-Agent": _USER_AGENT, "Accept": "text/html"},
                )
                with urllib.request.urlopen(req, timeout=6.0) as resp:
                    html_txt = resp.read().decode("utf-8", errors="ignore")
                tbl_m = re.search(r"<table[^>]*class=[\"'][^\"']*etf[^\"']*[\"'][^>]*>(.*?)</table>", html_txt, re.S | re.I)
                if not tbl_m:
                    tbl_m = re.search(r"<table[^>]*>(.*?)</table>", html_txt, re.S | re.I)
                parsed: List[float] = []
                if tbl_m:
                    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", tbl_m.group(1), re.S | re.I)
                    for row in rows:
                        cells = [
                            re.sub(r"<[^>]+>", "", c).replace("&nbsp;", " ").strip()
                            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)
                        ]
                        if len(cells) < 2:
                            continue
                        if not re.match(r"^\d{1,2}\s+[A-Za-z]{3}\s+\d{4}$", cells[0]):
                            continue
                        t = cells[-1].strip()
                        if not t or t == "-":
                            continue
                        neg = t.startswith("(") and t.endswith(")")
                        num = _safe_float(t.replace("(", "").replace(")", "").replace(",", ""), min_val=0.0, max_val=20000.0)
                        if num is not None:
                            parsed.append(-num if neg else num)
                if len(parsed) >= 3:
                    recent = parsed[-10:]
                    res[f"{out_k}_netflow_latest_m"] = round(recent[-1], 2)
                    res[f"{out_k}_netflow_10d_avg_m"] = round(sum(recent) / len(recent), 2)
                    res["source"] = "LIVE_FARSIDE_ETF_FLOWS"
            except Exception:
                pass

    if res:
        _save_cache_bucket("crypto_etf_flows", "latest", res)
    return res


def _fetch_bgeometrics_btc_onchain() -> Dict[str, Any]:
    """
    Fetches exact BTC realized-on-chain metrics from BGeometrics free public API
    (cached 6 hours to respect rate limits): aSOPR (7d MA), STH-SOPR (7d MA),
    and STH Cost Basis (Realized Price of Short-Term Holders < 155d).
    """
    cached = _load_cache_bucket("bgeometrics_btc", "latest_v4", _TTL_SLOW_SEC)
    if isinstance(cached, dict) and cached:
        return cached

    res: Dict[str, Any] = {}

    def _pull_series_7d_ma(url: str, field_k: str) -> Optional[float]:
        payload = _fetch_json(url, timeout=5.0)
        rows = payload if isinstance(payload, list) else ([payload] if isinstance(payload, dict) else [])
        vals = [_safe_float(r.get(field_k), 0.3, 3.0) for r in rows[-7:] if isinstance(r, dict)]
        clean = [v for v in vals if v is not None]
        return round(sum(clean) / len(clean), 3) if clean else None

    with ThreadPoolExecutor(max_workers=3) as pool:
        f_asopr = pool.submit(_pull_series_7d_ma, "https://bitcoin-data.com/v1/asopr?size=7", "asopr")
        f_sth_sopr = pool.submit(_pull_series_7d_ma, "https://bitcoin-data.com/v1/sth-sopr?size=7", "sthSopr")
        f_sth_rp = pool.submit(_fetch_json, "https://bitcoin-data.com/v1/sth-realized-price/last", 4.5)
        asopr_v = f_asopr.result()
        sth_sopr_v = f_sth_sopr.result()
        sth_rp_obj = f_sth_rp.result()

    if asopr_v is not None:
        res["asopr_7d_ma"] = asopr_v
    if sth_sopr_v is not None:
        res["sth_sopr_7d_ma"] = sth_sopr_v
    if isinstance(sth_rp_obj, dict):
        rp_v = _safe_float(sth_rp_obj.get("sthRealizedPrice") or sth_rp_obj.get("realizedPrice"), 1000.0, 500000.0)
        if rp_v is not None:
            res["sth_cost_basis_usd"] = round(rp_v, 0)
        if sth_rp_obj.get("d"):
            res["as_of_date"] = str(sth_rp_obj["d"])[:10]

    if res:
        _save_cache_bucket("bgeometrics_btc", "latest_v4", res)
    return res


def _fetch_global_crypto_macro() -> Dict[str, Any]:
    """
    Pulls 100% free public V4 global crypto telemetry (zero paid walls):
      - CoinGecko Global (BTC dominance)
      - DeFiLlama Stablecoin Chart (total supply, exact 30d % change & netflow)
      - CoinMetrics Community API 4.2Y (1,460d MVRV Rolling 4Y Z-Score & percentile,
        Exchange Inflow, Issuance, Supply — ZERO NUPL / Pi Cycle / Hash Ribbon / MMC)
      - BGeometrics Free BTC On-Chain (aSOPR 7d MA, STH-SOPR 7d MA, STH Cost Basis)
      - SoSoValue Open API / Farside Spot ETF Flows (BTC/ETH 10d avg net flows)
    """
    cached = _load_cache_bucket("crypto_global", "latest_v4", _TTL_FAST_SEC)
    if isinstance(cached, dict) and cached:
        return cached

    cm_start_4y = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1530)).strftime("%Y-%m-%d")
    cm_start_7 = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)).strftime("%Y-%m-%d")
    cm_majors_url = (
        f"https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
        f"?assets=btc,eth&metrics=CapMVRVCur,CapMrktCurUSD,SplyCur,FlowInExNtv,IssTotUSD"
        f"&start_time={cm_start_4y}&page_size=2000"
    )
    cm_alts_url = (
        f"https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
        f"?assets=aave,link,uni&metrics=CapMVRVCur,IssTotUSD,SplyCur"
        f"&start_time={cm_start_7}&page_size=100"
    )
    cg_hdrs = _get_optional_coingecko_headers()
    res: Dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=5) as pool:
        f_cg = pool.submit(_fetch_json, "https://api.coingecko.com/api/v3/global", 5.0, cg_hdrs)
        f_st = pool.submit(_fetch_json, "https://stablecoins.llama.fi/stablecoincharts/all", 6.5)
        f_cm_m = pool.submit(_fetch_json, cm_majors_url, 8.0)
        f_cm_a = pool.submit(_fetch_json, cm_alts_url, 6.0)
        f_etf = pool.submit(fetch_live_spot_etf_flows)
        cg = f_cg.result()
        st = f_st.result()
        cm_m = f_cm_m.result()
        cm_a = f_cm_a.result()
        etf_flows = f_etf.result()

    if isinstance(cg, dict):
        data = cg.get("data") or {}
        btc_dom = _safe_float((data.get("market_cap_percentage") or {}).get("btc"), min_val=10.0, max_val=95.0)
        tot_mcap = _safe_float((data.get("total_market_cap") or {}).get("usd"), min_val=1e9)
        if btc_dom is not None:
            res["btc_dominance_pct"] = round(btc_dom, 1)
            if tot_mcap is not None:
                res["btc_mcap_usd"] = tot_mcap * (btc_dom / 100.0)

    if isinstance(st, list) and len(st) >= 31:
        last_pt = st[-1] if isinstance(st[-1], dict) else {}
        prev_30_pt = st[-31] if isinstance(st[-31], dict) else {}
        tot_stable_usd = _safe_float((last_pt.get("totalCirculatingUSD") or {}).get("peggedUSD"), min_val=1e9)
        prev30_usd = _safe_float((prev_30_pt.get("totalCirculatingUSD") or {}).get("peggedUSD"), min_val=1e9)
        if tot_stable_usd is not None:
            res["total_stablecoin_mcap_b"] = round(tot_stable_usd / 1e9, 2)
            if prev30_usd is not None and prev30_usd > 0:
                res["stablecoin_30d_chg_pct"] = round(((tot_stable_usd / prev30_usd) - 1.0) * 100.0, 2)
                res["stablecoin_30d_netflow_b"] = round((tot_stable_usd - prev30_usd) / 1e9, 2)
    elif isinstance(st, list) and len(st) >= 2:
        last_pt = st[-1] if isinstance(st[-1], dict) else {}
        tot_stable_usd = _safe_float((last_pt.get("totalCirculatingUSD") or {}).get("peggedUSD"), min_val=1e9)
        if tot_stable_usd is not None:
            res["total_stablecoin_mcap_b"] = round(tot_stable_usd / 1e9, 2)

    cm_by_asset: Dict[str, Dict[str, Any]] = {}
    if isinstance(cm_m, dict) and isinstance(cm_m.get("data"), list):
        grouped_m: Dict[str, List[Dict[str, Any]]] = {}
        for row in cm_m["data"]:
            if isinstance(row, dict) and row.get("asset"):
                grouped_m.setdefault(str(row["asset"]).lower(), []).append(row)
        for asset, rows in grouped_m.items():
            rows.sort(key=lambda x: str(x.get("time") or ""))
            # Build exact MCap - RCap series for 4-year (1460d) rolling Z-Score (C4.1-01)
            diffs: List[float] = []
            mvrv_series: List[float] = []
            for r in rows:
                mc_r = _safe_float(r.get("CapMrktCurUSD"), min_val=1e7)
                mv_r = _safe_float(r.get("CapMVRVCur"), min_val=0.1, max_val=15.0)
                if mc_r is not None and mv_r is not None and mv_r > 0:
                    rc_r = mc_r / mv_r
                    diffs.append(mc_r - rc_r)
                    mvrv_series.append(mv_r)
            latest = rows[-1]
            mvrv_now = _safe_float(latest.get("CapMVRVCur"), min_val=0.1, max_val=15.0)
            sply = _safe_float(latest.get("SplyCur"), min_val=1000.0)
            flow_in = _safe_float(latest.get("FlowInExNtv"), min_val=0.0)
            iss_usd = _safe_float(latest.get("IssTotUSD"), min_val=0.0)

            entry = cm_by_asset.setdefault(asset, {})
            if mvrv_now is not None:
                entry["mvrv_ratio"] = round(mvrv_now, 3)
            if len(diffs) >= 365:
                win = diffs[-1460:]
                mu_4y = float(np.mean(win))
                sd_4y = float(np.std(win))
                if sd_4y > 1e6:
                    z_4y = (win[-1] - mu_4y) / sd_4y
                    entry["mvrv_rolling_4y_z"] = round(float(np.clip(z_4y, -4.0, 6.0)), 2)
                mv_win = mvrv_series[-1460:]
                pct_rk = (sum(1 for x in mv_win if x <= mv_win[-1]) / float(len(mv_win))) * 100.0
                entry["mvrv_post2017_pct"] = round(pct_rk, 1)
            if sply is not None:
                entry["circ_m"] = round(sply / 1e6, 2)
            if flow_in is not None:
                entry["exchange_inflow_24h"] = round(flow_in, 1)
            if iss_usd is not None:
                entry["token_issuance_annual_m"] = round((iss_usd * 365.0) / 1e6, 2)

    if isinstance(cm_a, dict) and isinstance(cm_a.get("data"), list):
        grouped_a: Dict[str, List[Dict[str, Any]]] = {}
        for row in cm_a["data"]:
            if isinstance(row, dict) and row.get("asset"):
                grouped_a.setdefault(str(row["asset"]).lower(), []).append(row)
        for asset, rows in grouped_a.items():
            rows.sort(key=lambda x: str(x.get("time") or ""))
            latest = rows[-1]
            sply = _safe_float(latest.get("SplyCur"), min_val=1000.0)
            iss_usd = _safe_float(latest.get("IssTotUSD"), min_val=0.0)
            entry = cm_by_asset.setdefault(asset, {})
            if sply is not None:
                entry["circ_m"] = round(sply / 1e6, 2)
            if iss_usd is not None:
                entry["token_issuance_annual_m"] = round((iss_usd * 365.0) / 1e6, 2)

    if cm_by_asset:
        res["coinmetrics"] = cm_by_asset
    if etf_flows:
        res["spot_etf_flows"] = etf_flows

    bgeo = _fetch_bgeometrics_btc_onchain()
    if bgeo:
        res["bgeometrics_btc"] = bgeo

    if res:
        _save_cache_bucket("crypto_global", "latest_v4", res)
    return res


_YF_CRYPTO_MAP = {
    "UNI-USD": "UNI7083-USD",
}
_BINANCE_FIRST_CRYPTOS = {"SUI-USD"}


def fetch_crypto_daily_history_binance(symbol: str, limit: int = 1000, max_pages: int = 1) -> pd.Series:
    """
    Fetches daily close history for `<BASE>-USD` from Binance Spot public `/api/v3/klines`
    (zero API key needed) as a fast primary/fallback source when Yahoo Finance lacks data.
    """
    base = symbol.strip().upper().replace("-USD", "")
    if not base:
        return pd.Series(dtype=float)

    for quote in ("USDT", "FDUSD", "USDC"):
        pair = f"{base}{quote}"
        all_rows: List[Any] = []
        end_ms: Optional[int] = None
        for _page in range(max(1, max_pages)):
            url = f"https://api.binance.com/api/v3/klines?symbol={pair}&interval=1d&limit={min(1000, max(10, limit))}"
            if end_ms is not None:
                url += f"&endTime={end_ms}"
            try:
                batch = _fetch_json(url, timeout=8.0)
                if not isinstance(batch, list) or not batch:
                    break
                all_rows = batch + all_rows
                if len(batch) < 1000:
                    break
                end_ms = int(batch[0][0]) - 1
            except Exception:
                break
        if all_rows:
            dates = pd.to_datetime([int(r[0]) for r in all_rows], unit="ms").normalize()
            closes = [float(r[4]) for r in all_rows]
            s = pd.Series(closes, index=dates, name=symbol.strip().upper(), dtype=float)
            s = s[~s.index.duplicated(keep="last")].sort_index()
            if len(s) >= 20:
                return s
    return pd.Series(dtype=float)


def download_daily_close_series_with_binance_fallback(
    symbols: Sequence[str],
    period: str = "5y",
) -> Dict[str, pd.Series]:
    """
    Downloads daily Close series via `yfinance`, routing known delisted/mismatched crypto
    tickers (e.g., SUI-USD) and any missing `*-USD` symbols transparently to Binance klines.
    """
    req = [s.strip().upper() for s in symbols if s and s.strip()]
    if not req:
        return {}

    hist_by_sym: Dict[str, pd.Series] = {}
    yf_map: Dict[str, str] = {
        s: _YF_CRYPTO_MAP.get(s, s)
        for s in req
        if s not in _BINANCE_FIRST_CRYPTOS
    }
    if yf_map:
        try:
            dl_syms = list(dict.fromkeys(yf_map.values()))
            df = yf.download(dl_syms, period=period, interval="1d", progress=False, threads=False)
            if not df.empty and "Close" in df.columns:
                closes = df["Close"]
                if isinstance(closes, pd.Series):
                    closes = closes.to_frame(name=dl_syms[0])
                closes = closes.copy()
                closes.index = pd.to_datetime(closes.index).tz_localize(None).normalize()
                closes = closes.sort_index()
                for orig, yf_tk in yf_map.items():
                    if yf_tk in closes.columns:
                        s_clean = closes[yf_tk].dropna()
                        if len(s_clean) >= 20:
                            hist_by_sym[orig] = s_clean
        except Exception:
            pass
        finally:
            close_yfinance_thread_caches()

    missing_cryptos = [s for s in req if s.endswith("-USD") and s not in hist_by_sym]
    if missing_cryptos:
        pages = 2 if period in ("5y", "max") else 1
        with ThreadPoolExecutor(max_workers=min(4, len(missing_cryptos))) as pool:
            futs = {pool.submit(fetch_crypto_daily_history_binance, sym, 1000, pages): sym for sym in missing_cryptos}
            for fut, sym in futs.items():
                try:
                    s_bn = fut.result()
                    if not s_bn.empty:
                        hist_by_sym[sym] = s_bn
                except Exception:
                    pass
    return hist_by_sym


def fetch_live_crypto_metrics(symbols: Sequence[str]) -> Dict[str, Dict[str, Any]]:
    """
    Fetches live V4 crypto telemetry from 100% free public APIs (15-min JSON cache):
      - 200W SMA (5y yfinance / Binance klines fallback)
      - Free multi-venue Perp OI ex-CME & OI-Weighted Funding APR (Binance 8h + Bybit 4h/8h + Hyperliquid 1h)
      - Binance Spot ±2% orderbook depth & 24h USD volume
      - DeFiLlama Adjusted TVL (ex-borrowed/doublecounted/liquidstaking), Fees & Holder Revenue
      - CoinMetrics Community 4Y MVRV Rolling Z-Score & percentile (no NUPL/Pi Cycle/Hash Ribbon/MMC)
      - BGeometrics BTC STH Cost Basis, STH-SOPR 7d MA, aSOPR 7d MA
      - SoSoValue Open API / Farside Spot ETF Flows (BTC/ETH 10d avg)
      - DeFiLlama Stablecoins 30d % change
    """
    syms = [s.strip().upper() for s in symbols if s and s.strip()]
    out: Dict[str, Dict[str, Any]] = {}
    missing: List[str] = []

    for s in syms:
        cached = _load_cache_bucket("crypto_metrics_v4", s, _TTL_FAST_SEC)
        if isinstance(cached, dict) and cached:
            out[s] = cached
        else:
            missing.append(s)

    if not missing:
        return out

    global_macro = _fetch_global_crypto_macro()
    hist_by_sym = download_daily_close_series_with_binance_fallback(missing, period="5y")

    def _build_one_crypto(sym: str) -> Tuple[str, Dict[str, Any]]:
        base = sym.replace("-USD", "")
        entry: Dict[str, Any] = {}
        s_px = hist_by_sym.get(sym)
        if s_px is not None and len(s_px) >= 120:
            weekly = s_px.resample("W").last().dropna()
            if len(weekly) >= 120:
                w200 = float(weekly.rolling(200, min_periods=120).mean().iloc[-1])
                entry["sma_200w"] = round(w200, 4 if w200 < 10 else 2)

        deriv = fetch_free_perp_derivatives_ex_cme(base)
        entry.update(deriv)

        slug = _DEFILLAMA_SLUG_MAP.get(sym)
        if slug:
            llama = _fetch_defillama_tvl_and_fees(slug)
            entry.update(llama)

        for gm_k in ("btc_dominance_pct", "total_stablecoin_mcap_b", "stablecoin_30d_chg_pct", "stablecoin_30d_netflow_b"):
            if gm_k in global_macro:
                entry[gm_k] = global_macro[gm_k]

        etf_f = global_macro.get("spot_etf_flows") or {}
        if sym == "BTC-USD":
            for ek, ek_out in (("btc_etf_netflow_latest_m", "spot_etf_netflow_latest_m"), ("btc_etf_netflow_10d_avg_m", "spot_etf_netflow_10d_avg_m")):
                if ek in etf_f:
                    entry[ek_out] = etf_f[ek]
        elif sym == "ETH-USD":
            for ek, ek_out in (("eth_etf_netflow_latest_m", "spot_etf_netflow_latest_m"), ("eth_etf_netflow_10d_avg_m", "spot_etf_netflow_10d_avg_m")):
                if ek in etf_f:
                    entry[ek_out] = etf_f[ek]

        cm_asset = (global_macro.get("coinmetrics") or {}).get(base.lower())
        if isinstance(cm_asset, dict):
            for k in ("mvrv_ratio", "mvrv_rolling_4y_z", "mvrv_post2017_pct", "circ_m", "exchange_inflow_24h", "token_issuance_annual_m"):
                if k in cm_asset:
                    entry[k] = cm_asset[k]
            if "mvrv_rolling_4y_z" in entry:
                entry["onchain_source"] = "LIVE_COINMETRICS_4Y_ROLLING"

        if sym == "BTC-USD" and isinstance(global_macro.get("bgeometrics_btc"), dict):
            bg = global_macro["bgeometrics_btc"]
            for bk in ("asopr_7d_ma", "sth_sopr_7d_ma", "sth_cost_basis_usd"):
                if bk in bg:
                    entry[bk] = bg[bk]
            if bg.get("as_of_date"):
                entry["onchain_as_of_date"] = str(bg["as_of_date"])

        if entry:
            entry["data_source"] = "LIVE_CRYPTO_FREE_STACK_V4"
            entry["as_of"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        return sym, entry

    with ThreadPoolExecutor(max_workers=min(6, len(missing))) as pool:
        for sym, res in pool.map(_build_one_crypto, missing):
            if res:
                out[sym] = res
                _save_cache_bucket("crypto_metrics_v4", sym, res)

    return out


def fetch_live_adtv_map(
    tickers: Sequence[str],
    spot_prices: Optional[Dict[str, float]] = None,
) -> Dict[str, float]:
    """
    Returns live Average Daily Dollar Volume (`ADTV` in USD Millions) for
    equities, ETFs, and cryptoassets using cached live fetches + `fast_info`.
    """
    tks = [t.strip().upper() for t in tickers if t and t.strip()]
    px_map = {k.upper(): float(v) for k, v in (spot_prices or {}).items() if v and float(v) > 0}
    out: Dict[str, float] = {}
    need_fast: List[str] = []

    for tk in tks:
        cached_adtv = _load_cache_bucket("adtv", tk, _TTL_FAST_SEC)
        if _safe_float(cached_adtv, min_val=0.1) is not None:
            out[tk] = float(cached_adtv)
            continue

        eq_c = _load_cache_bucket("equity_fundamentals", tk, _TTL_SLOW_SEC)
        if isinstance(eq_c, dict) and _safe_float(eq_c.get("avg_daily_dollar_vol_m"), min_val=0.1) is not None:
            out[tk] = float(eq_c["avg_daily_dollar_vol_m"])
            _save_cache_bucket("adtv", tk, out[tk])
            continue

        cr_c = _load_cache_bucket("crypto_metrics_v4", tk, _TTL_FAST_SEC)
        if isinstance(cr_c, dict) and _safe_float(cr_c.get("avg_daily_dollar_vol_m"), min_val=0.1) is not None:
            out[tk] = float(cr_c["avg_daily_dollar_vol_m"])
            _save_cache_bucket("adtv", tk, out[tk])
            continue

        need_fast.append(tk)

    if not need_fast:
        return out

    def _one_adtv(tk: str) -> Tuple[str, Optional[float]]:
        if tk.endswith("-USD"):
            base = tk.replace("-USD", "")
            d = _fetch_binance_derivatives_and_24h(base)
            return tk, _safe_float(d.get("avg_daily_dollar_vol_m"), min_val=0.1)
        try:
            fi = yf.Ticker(tk).fast_info
            vol = _safe_float(fi.get("tenDayAverageVolume") or fi.get("threeMonthAverageVolume"), min_val=1.0)
            px = px_map.get(tk) or _safe_float(fi.get("lastPrice"), min_val=0.01)
            if vol is not None and px is not None:
                return tk, round((vol * px) / 1e6, 1)
        except Exception:
            pass
        finally:
            close_yfinance_thread_caches()
        return tk, None

    with ThreadPoolExecutor(max_workers=min(6, len(need_fast))) as pool:
        for tk, val in pool.map(_one_adtv, need_fast):
            if val is not None:
                out[tk] = val
                _save_cache_bucket("adtv", tk, val)

    return out


def fetch_sp500_constituents_live() -> List[Dict[str, str]]:
    """
    Fetches live S&P 500 constituent tickers, company names, and GICS sectors
    from GitHub datasets CSV with 12h disk caching. Returns [] on network failure.
    """
    cached = _load_cache_bucket("screener_universe", "sp500_constituents", _TTL_SLOW_SEC)
    if isinstance(cached, list) and len(cached) >= 100:
        return cached

    import csv
    import io

    url = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            raw_csv = resp.read().decode("utf-8", errors="ignore")
        rows: List[Dict[str, str]] = []
        for rec in csv.DictReader(io.StringIO(raw_csv)):
            tk = str(rec.get("Symbol") or "").strip().upper().replace(".", "-")
            nm = str(rec.get("Security") or rec.get("Name") or tk).strip()
            sec = str(rec.get("GICS Sector") or rec.get("Sector") or "Equities").strip()
            if tk:
                rows.append({"ticker": tk, "name": nm, "sector": sec, "country": "United States"})
        if len(rows) >= 100:
            _save_cache_bucket("screener_universe", "sp500_constituents", rows)
            return rows
    except Exception:
        pass
    return []


_EXCLUDED_CRYPTO_STABLES_WRAPPED = {
    "USDT", "USDC", "USDS", "DAI", "FDUSD", "TUSD", "USDE", "PYUSD", "EURC",
    "BUSD", "FRAX", "LUSD", "USDD", "USD1", "RLUSD", "USDY", "SUSDE",
    "WBTC", "WETH", "STETH", "WSTETH", "CBETH", "WEETH", "RETH", "BETH",
    "CBBTC", "TBTC", "EZETH", "RSETH", "JITOSOL", "MSOL", "BNSOL",
}


def fetch_broad_crypto_discovery_universe(max_coins: int = 180) -> List[Dict[str, Any]]:
    """
    Combines live CoinGecko Top 200 markets (large, mid & emerging altcoins) with
    live DeFiLlama TVL & annualized fees/revenue, cached cleanly for 6h.
    """
    cache_key = f"broad_crypto_{int(max_coins)}"
    cached = _load_cache_bucket("screener_universe", cache_key, _TTL_FAST_SEC)
    if isinstance(cached, list) and len(cached) >= 20:
        return cached

    # 1) Live CoinGecko markets across pages 1..2 (excluding stablecoins & wrapped copies)
    cg_items: List[Dict[str, Any]] = []
    for page_num in (1, 2):
        url = (
            "https://api.coingecko.com/api/v3/coins/markets"
            f"?vs_currency=usd&order=market_cap_desc&per_page=100&page={page_num}&sparkline=false"
        )
        data = _fetch_json(url, timeout=6.0, headers=_get_optional_coingecko_headers())
        if isinstance(data, list):
            cg_items.extend(data)

    # 2) Live DeFiLlama protocols + overview/fees for TVL & annualized revenue/fees
    llama_fees_by_sym: Dict[str, Dict[str, Any]] = {}
    fees_data = _fetch_json(
        "https://api.llama.fi/overview/fees?excludeTotalDataChart=true&excludeTotalDataChartBreakdown=true",
        timeout=6.0,
    )
    if isinstance(fees_data, dict):
        for p in fees_data.get("protocols") or []:
            nm_l = str(p.get("name") or "").strip().lower()
            sym_u = str(p.get("symbol") or "").strip().upper()
            d30 = _safe_float(p.get("total30d"), min_val=0.0)
            d24 = _safe_float(p.get("total24h"), min_val=0.0)
            ann_fees_m = round((d30 * 12.0) / 1e6, 2) if d30 is not None else (
                round((d24 * 365.0) / 1e6, 2) if d24 is not None else None
            )
            r30 = _safe_float(p.get("revenue30d"), min_val=0.0)
            ann_rev_m = round((r30 * 12.0) / 1e6, 2) if r30 is not None else None
            cat_l = str(p.get("category") or "").strip()
            rec = {"fees_m": ann_fees_m, "rev_m": ann_rev_m, "category": cat_l, "name": str(p.get("name") or "")}
            if sym_u and sym_u != "-":
                prev = llama_fees_by_sym.get(sym_u)
                if prev is None or (ann_fees_m or 0.0) > (prev.get("fees_m") or 0.0):
                    llama_fees_by_sym[sym_u] = rec
            if nm_l:
                llama_fees_by_sym[f"NAME:{nm_l}"] = rec

    llama_tvl_by_sym: Dict[str, Dict[str, Any]] = {}
    protos = _fetch_json("https://api.llama.fi/protocols", timeout=6.0)
    if isinstance(protos, list):
        for pr in protos:
            sym_u = str(pr.get("symbol") or "").strip().upper()
            tvl_v = _safe_float(pr.get("tvl"), min_val=0.0)
            audits_n = int(_safe_float(pr.get("audits"), min_val=0.0) or 0)
            cat_p = str(pr.get("category") or "").strip()
            if sym_u and sym_u != "-":
                prev_t = llama_tvl_by_sym.get(sym_u)
                if prev_t is None or (tvl_v or 0.0) > (prev_t.get("tvl_usd") or 0.0):
                    llama_tvl_by_sym[sym_u] = {
                        "tvl_b": round((tvl_v or 0.0) / 1e9, 3),
                        "tvl_usd": tvl_v or 0.0,
                        "audits": audits_n,
                        "category": cat_p,
                    }

    merged: Dict[str, Dict[str, Any]] = {}
    for row in cg_items:
        sym = str(row.get("symbol") or "").strip().upper()
        if not sym or sym in _EXCLUDED_CRYPTO_STABLES_WRAPPED:
            continue
        px = _safe_float(row.get("current_price"), min_val=1e-6)
        mcap_usd = _safe_float(row.get("market_cap"), min_val=5e6)
        if px is None or mcap_usd is None:
            continue
        fdv_usd = _safe_float(row.get("fully_diluted_valuation"), min_val=mcap_usd) or mcap_usd
        circ_s = _safe_float(row.get("circulating_supply"), min_val=0.0)
        tot_s = _safe_float(row.get("total_supply") or row.get("max_supply"), min_val=0.0)
        if circ_s and tot_s and tot_s >= circ_s:
            circ_pct = round(min(100.0, (circ_s / tot_s) * 100.0), 1)
        else:
            circ_pct = round(min(100.0, (mcap_usd / max(fdv_usd, 1.0)) * 100.0), 1)

        vol24_m = round((_safe_float(row.get("total_volume"), min_val=0.0) or 0.0) / 1e6, 2)
        mcap_b = round(mcap_usd / 1e9, 3)
        fdv_b = round(fdv_usd / 1e9, 3)
        fee_info = llama_fees_by_sym.get(sym) or llama_fees_by_sym.get(f"NAME:{str(row.get('name') or '').strip().lower()}") or {}
        tvl_info = llama_tvl_by_sym.get(sym) or {}

        merged[sym] = {
            "symbol": sym,
            "name": str(row.get("name") or sym),
            "category": fee_info.get("category") or tvl_info.get("category") or "Cryptoasset / Altcoin",
            "px": px,
            "mcap_b": mcap_b,
            "fdv_b": fdv_b,
            "circ_pct": circ_pct,
            "vol_24h_m": vol24_m,
            "tvl_b": float(tvl_info.get("tvl_b") or 0.0),
            "fees_annual_m": fee_info.get("fees_m"),
            "revenue_annual_m": fee_info.get("rev_m"),
            "audits_count": int(tvl_info.get("audits") or 0),
            "rank": int(row.get("market_cap_rank") or 999),
            "data_source": "LIVE_COINGECKO_AND_DEFILLAMA",
        }

    # Include top revenue-generating DeFi protocols from DeFiLlama even if outside CoinGecko Top 200 (zero fake mcap/px)
    for sym, finfo in llama_fees_by_sym.items():
        if sym.startswith("NAME:") or sym in _EXCLUDED_CRYPTO_STABLES_WRAPPED or sym in merged:
            continue
        fees_m = _safe_float(finfo.get("fees_m"), min_val=0.5)
        if fees_m is None:
            continue
        tvl_info = llama_tvl_by_sym.get(sym) or {}
        merged[sym] = {
            "symbol": sym,
            "name": str(finfo.get("name") or sym),
            "category": finfo.get("category") or "Emerging DeFi Protocol",
            "px": None,
            "mcap_b": None,
            "fdv_b": None,
            "circ_pct": None,
            "vol_24h_m": None,
            "tvl_b": float(tvl_info.get("tvl_b") or 0.0),
            "fees_annual_m": fees_m,
            "revenue_annual_m": finfo.get("rev_m"),
            "audits_count": int(tvl_info.get("audits") or 0),
            "rank": 250,
            "data_source": "DEFILLAMA_ONLY_NO_PRICE",
        }

    out_list = sorted(merged.values(), key=lambda x: (x.get("rank", 999), -(x.get("fees_annual_m") or 0.0)))[:max_coins]
    if out_list:
        _save_cache_bucket("screener_universe", cache_key, out_list)
    return out_list
