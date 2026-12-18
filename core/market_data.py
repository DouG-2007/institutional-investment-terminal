"""
Real-Time Quote Engine (Sub-Second Crypto & Direct Tick for Equities/ETFs)
100% Free Public Feeds (Binance Spot, CoinCap, Yahoo Finance v8 chart, yfinance fast_info).
Zero synthetic or fabricated default prices: unavailable tickers return 0.0 / are omitted.
"""

import json
import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Optional, Sequence, Tuple
import yfinance as yf

_KNOWN_CRYPTO_BASES = {
    "BTC", "ETH", "SOL", "PENDLE", "LINK", "UNI", "AAVE", "MKR",
    "NEAR", "AVAX", "TAO", "RENDER", "SUI", "DOGE", "XRP", "ADA",
    "DOT", "ARB", "OP", "HYPE", "MORPHO",
}


def _valid_pos_price(val: object) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        px = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(px) or px <= 0.0:
        return None
    return px


def _close_yf_caches() -> None:
    try:
        from core.live_quant_fetcher import close_yfinance_thread_caches

        close_yfinance_thread_caches()
    except Exception:
        pass


def fetch_single_quote(ticker: str) -> Tuple[str, float]:
    """
    Fetches live quote for a single asset:
    1. Crypto: Binance Public Spot API (0-delay), then CoinCap exact symbol match.
    2. Equities & ETFs: Yahoo Finance v8 direct chart metadata (regularMarketPrice / postMarketPrice).
    3. Fallback: yf.Ticker.fast_info['lastPrice'].
    Returns (ticker, 0.0) when all live feeds are unavailable (never fabricates a price).
    """
    tk = str(ticker or "").strip().upper()
    if not tk:
        return str(ticker or ""), 0.0

    # -------------------------------------------------------------------------
    # 1. CRYPTOASSETS: BINANCE PUBLIC SPOT API -> COINCAP EXACT MATCH
    # -------------------------------------------------------------------------
    is_crypto = tk.endswith(("-USD", "-USDT", "-FDUSD", "-USDC")) or (
        "-" not in tk and tk in _KNOWN_CRYPTO_BASES
    )
    if is_crypto:
        clean_crypto = tk.split("-", 1)[0]
        for pair in (f"{clean_crypto}USDT", f"{clean_crypto}FDUSD", f"{clean_crypto}USDC"):
            try:
                url = f"https://api.binance.com/api/v3/ticker/price?symbol={pair}"
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
                )
                with urllib.request.urlopen(req, timeout=2.5) as res:
                    payload = json.loads(res.read().decode("utf-8"))
                    px = _valid_pos_price(payload.get("price") if isinstance(payload, dict) else None)
                    if px is not None:
                        return ticker, px
            except Exception:
                pass

        # CoinCap exact symbol match (avoid fuzzy substring mismatches)
        try:
            url_cc = f"https://api.coincap.io/v2/assets?search={clean_crypto}"
            req_cc = urllib.request.Request(url_cc, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req_cc, timeout=2.5) as res:
                d = json.loads(res.read().decode("utf-8"))
                data = d.get("data", []) if isinstance(d, dict) else []
                for item in data:
                    if isinstance(item, dict) and str(item.get("symbol") or "").strip().upper() == clean_crypto:
                        px_usd = _valid_pos_price(item.get("priceUsd"))
                        if px_usd is not None:
                            return ticker, px_usd
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # 2. EQUITIES & ETFS: YAHOO FINANCE V8 CHART DIRECT TICK
    # -------------------------------------------------------------------------
    yf_tk = "UNI7083-USD" if tk == "UNI-USD" else tk
    try:
        url_yf = f"https://query1.finance.yahoo.com/v8/finance/chart/{yf_tk}?interval=1m&range=1d"
        req_yf = urllib.request.Request(
            url_yf,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            },
        )
        with urllib.request.urlopen(req_yf, timeout=3.0) as res:
            data = json.loads(res.read().decode("utf-8"))
            chart_res = (data.get("chart") or {}).get("result") or []
            if chart_res:
                meta = chart_res[0].get("meta") or {}
                for field in ("regularMarketPrice", "postMarketPrice", "chartPreviousClose"):
                    px = _valid_pos_price(meta.get(field))
                    if px is not None:
                        return ticker, px
    except Exception:
        pass

    # -------------------------------------------------------------------------
    # 3. FALLBACK: YFINANCE FAST_INFO
    # -------------------------------------------------------------------------
    try:
        t_obj = yf.Ticker(yf_tk)
        fi = t_obj.fast_info
        for field in ("lastPrice", "regularMarketPrice"):
            px = _valid_pos_price(fi.get(field) if fi is not None else None)
            if px is not None:
                return ticker, px
    except Exception:
        pass
    finally:
        _close_yf_caches()

    return ticker, 0.0


def fetch_all_quotes_parallel(tickers: Sequence[str], max_workers: int = 12) -> Dict[str, float]:
    """
    Fetches live quotes in parallel across all portfolio tickers.
    Unavailable tickers are omitted from the returned dict (never synthesized).
    """
    clean_tickers = [str(t).strip().upper() for t in (tickers or []) if t and str(t).strip()]
    if not clean_tickers:
        return {}

    unique_tickers = list(dict.fromkeys(clean_tickers))
    results: Dict[str, float] = {}

    workers = min(max_workers, len(unique_tickers) or 1)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for orig_ticker, price in executor.map(fetch_single_quote, unique_tickers):
            px_ok = _valid_pos_price(price)
            if px_ok is not None:
                results[orig_ticker] = px_ok
                if orig_ticker.endswith("-USD"):
                    results[orig_ticker.replace("-USD", "")] = px_ok
                else:
                    results[f"{orig_ticker}-USD"] = px_ok

    return results
