"""
================================================================================
PORTFOLIO REAL HISTORICAL BACKTEST & EQUITY CURVE ENGINE
================================================================================
Computes genuine historical performance, drawdown, Sharpe, Sortino, and Calmar
metrics over the active SQLite portfolio holdings vs. SPY and BTC-USD using
`yfinance` daily history with a 12-hour Parquet cache.
Zero synthetic fallbacks: unavailable history or risk-free rate emits None + diagnostics.
================================================================================
"""

from __future__ import annotations

import math
import os
import tempfile
import time
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKTEST_PARQUET_PATH = os.path.join(ROOT_DIR, "data_cache", "backtest_prices_3y.parquet")
_BACKTEST_CACHE_TTL_SEC = 12 * 3600

LEVERAGED_ETF_MULTIPLIERS: Dict[str, float] = {
    "QLD": 2.0,
    "SSO": 2.0,
    "USD": 2.0,
    "UGL": 2.0,
    "ROM": 2.0,
    "TQQQ": 3.0,
    "UPRO": 3.0,
    "SOXL": 3.0,
    "SPXL": 3.0,
}


def _get_leveraged_etf_multiplier(ticker: str, name: str = "") -> float:
    tk_u = (ticker or "").strip().upper()
    nm_l = (name or "").strip().lower()
    if tk_u in LEVERAGED_ETF_MULTIPLIERS:
        return LEVERAGED_ETF_MULTIPLIERS[tk_u]
    if "3x" in nm_l or "3x" in tk_u.lower():
        return 3.0
    if "2x" in nm_l or "2x" in tk_u.lower():
        return 2.0
    return 1.0


def _map_yf_ticker(tk: str) -> str:
    tk_u = tk.strip().upper()
    return "UNI7083-USD" if tk_u == "UNI-USD" else tk_u


def _load_or_fetch_price_matrix(
    tickers: List[str],
    lookback_period: str = "3y",
) -> pd.DataFrame:
    """Loads cached 3y Close price matrix or downloads fresh daily closes via `yfinance` + Binance fallback."""
    orig_req = list(dict.fromkeys([t.strip().upper() for t in tickers if t and t.strip()] + ["SPY", "QQQ", "BTC-USD"]))
    req_yf = list(dict.fromkeys(_map_yf_ticker(t) for t in orig_req))

    if os.path.exists(BACKTEST_PARQUET_PATH) and lookback_period == "3y":
        try:
            age = time.time() - os.path.getmtime(BACKTEST_PARQUET_PATH)
            if age < _BACKTEST_CACHE_TTL_SEC:
                df_cached = pd.read_parquet(BACKTEST_PARQUET_PATH)
                if all(col in df_cached.columns for col in req_yf) and len(df_cached) > 60:
                    return df_cached[req_yf]
        except Exception:
            pass

    try:
        from core.live_quant_fetcher import download_daily_close_series_with_binance_fallback

        series_map = download_daily_close_series_with_binance_fallback(orig_req, period=lookback_period)
        if not series_map:
            return pd.DataFrame()
        closes = pd.DataFrame({_map_yf_ticker(orig_tk): ser for orig_tk, ser in series_map.items()})
        if closes.empty:
            return pd.DataFrame()
        closes = closes.sort_index()
        # Filter to actual equity trading calendar before forward-filling crypto prices
        if "SPY" in closes.columns:
            trading_idx = closes["SPY"].dropna().index
            if len(trading_idx) > 0:
                closes = closes.loc[trading_idx]
        closes = closes.ffill()

        if lookback_period == "3y" and not closes.empty:
            tmp_path: Optional[str] = None
            try:
                cache_dir = os.path.dirname(BACKTEST_PARQUET_PATH)
                os.makedirs(cache_dir, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(prefix="bt_px_", suffix=".parquet.tmp", dir=cache_dir)
                os.close(fd)
                closes.to_parquet(tmp_path)
                os.replace(tmp_path, BACKTEST_PARQUET_PATH)
                tmp_path = None
            except Exception:
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except Exception:
                        pass
        return closes
    except Exception:
        return pd.DataFrame()


def _unavailable_backtest_result(positions: List[Any], reason: str) -> Dict[str, Any]:
    active_cnt = len(positions) if positions else 0
    if active_cnt < 10:
        div_status = f"Concentrated ({active_cnt} < 10 assets — Target 10–25 low-correlation holdings)"
    elif active_cnt > 25:
        div_status = f"Over-Diversified ({active_cnt} > 25 assets — Target 10–25 low-correlation holdings)"
    else:
        div_status = f"Recommended 10–25 low-correlation assets band ({active_cnt} holdings; correlation unavailable)"
    return {
        "portfolio_cagr_pct": None,
        "annualized_vol_pct": None,
        "sharpe_ratio": None,
        "sortino_ratio": None,
        "max_drawdown_pct": None,
        "calmar_ratio": None,
        "spy_cagr_pct": None,
        "btc_cagr_pct": None,
        "var_95_daily_pct": None,
        "cvar_95_daily_pct": None,
        "var_99_daily_pct": None,
        "cvar_99_daily_pct": None,
        "portfolio_beta_252d": None,
        "per_asset_beta_252d": {},
        "expected_sml_cagr_pct": None,
        "jensens_alpha_pct": None,
        "avg_pairwise_corr": None,
        "high_corr_pairs": [],
        "active_holdings_count": active_cnt,
        "diversification_status": div_status,
        "corr_matrix_df": pd.DataFrame(),
        "stress_tests": [],
        "shannon_vs_bh": {
            "shannon_final_usd": None,
            "passive_final_usd": None,
            "shannon_alpha_usd": None,
            "shannon_alpha_pct": None,
            "months_simulated": 0,
            "monthly_inflow_usd": 2000.0,
        },
        "period_days": 0,
        "assets_covered": 0,
        "equity_curve_df": pd.DataFrame(),
        "drawdown_series": pd.Series(dtype=float),
        "risk_free_rate_pct": None,
        "data_source": "UNAVAILABLE",
        "error": reason,
    }


def run_portfolio_backtest(
    positions: List[Any],
    capital_usd: float = 100_000.0,
    risk_free_rate_pct: Optional[float] = None,
    lookback_period: str = "3y",
) -> Dict[str, Any]:
    """
    Runs a real historical daily-return portfolio backtest over `positions` vs.
    SPY & BTC-USD benchmarks. Returns performance KPIs plus DataFrames for plotting.
    Accepts `risk_free_rate_pct=None` cleanly (Sharpe, Sortino, Jensen's Alpha -> None).
    """
    if not positions:
        return _unavailable_backtest_result(positions, "No active portfolio positions")

    raw_weights: Dict[str, float] = {}
    for p in positions:
        tk = str(getattr(p, "ticker", "")).strip().upper()
        w = float(getattr(p, "target_weight_pct", 0.0) or 0.0)
        if tk and w > 0:
            yf_tk = _map_yf_ticker(tk)
            raw_weights[yf_tk] = raw_weights.get(yf_tk, 0.0) + w

    if not raw_weights:
        return _unavailable_backtest_result(positions, "No positive target weights configured")

    px_df = _load_or_fetch_price_matrix(list(raw_weights.keys()), lookback_period=lookback_period)
    if px_df.empty:
        return _unavailable_backtest_result(positions, "Historical daily price download failed or offline")

    # Align to equity market calendar (SPY trading days) so crypto weekends don't distort volatility
    if "SPY" in px_df.columns:
        trading_idx = px_df["SPY"].dropna().index
        px_df = px_df.reindex(trading_idx).ffill()

    avail_cols = [c for c in raw_weights if c in px_df.columns and px_df[c].notna().sum() >= 60]
    if not avail_cols:
        return _unavailable_backtest_result(positions, "Insufficient historical price coverage (< 60 trading days)")

    # Build aligned non-NaN window across holdings that have sufficient history (drop recent IPOs only if < 50% coverage)
    min_rows = max(60, int(len(px_df) * 0.45))
    valid_cols = [c for c in avail_cols if px_df[c].notna().sum() >= min_rows] or avail_cols
    sub_df = px_df[list(dict.fromkeys(valid_cols + [b for b in ("SPY", "BTC-USD") if b in px_df.columns]))].dropna()
    if len(sub_df) < 30:
        return _unavailable_backtest_result(positions, "Insufficient aligned historical rows (< 30 trading days)")

    ret_df = sub_df.pct_change().dropna()
    if len(ret_df) < 25:
        return _unavailable_backtest_result(positions, "Insufficient return observations (< 25 trading days)")

    w_sum = sum(raw_weights[c] for c in valid_cols)
    if w_sum <= 0:
        return _unavailable_backtest_result(positions, "Valid column weight sum is non-positive")
    norm_w = np.array([raw_weights[c] / w_sum for c in valid_cols], dtype=float)

    port_ret = pd.Series(ret_df[valid_cols].values @ norm_w, index=ret_df.index, name="Portfolio")
    cum_port = (1.0 + port_ret).cumprod() * float(capital_usd)

    n_days = len(port_ret)
    elapsed_days = max(30, (ret_df.index[-1] - ret_df.index[0]).days)
    years = max(0.25, elapsed_days / 365.25)
    total_mult = float(cum_port.iloc[-1] / capital_usd)
    port_cagr = (max(0.01, total_mult) ** (1.0 / years) - 1.0) * 100.0

    ann_vol = float(port_ret.std(ddof=1) * np.sqrt(252.0) * 100.0)
    ann_ret_dec = port_cagr / 100.0
    ann_vol_dec = max(0.005, ann_vol / 100.0)

    rf_valid: Optional[float] = None
    if risk_free_rate_pct is not None and not isinstance(risk_free_rate_pct, bool):
        try:
            rf_cand = float(risk_free_rate_pct)
            if math.isfinite(rf_cand):
                rf_valid = rf_cand
        except (TypeError, ValueError):
            rf_valid = None

    sharpe: Optional[float] = None
    sortino: Optional[float] = None
    rf_diagnostic: Optional[str] = None
    if rf_valid is not None:
        rf_dec = rf_valid / 100.0
        sharpe = round(float((ann_ret_dec - rf_dec) / ann_vol_dec), 2)
        mar_daily = rf_dec / 252.0
        downside_diff = np.minimum(0.0, port_ret - mar_daily)
        downside_dev = float(np.sqrt((downside_diff ** 2).mean()) * np.sqrt(252.0))
        sortino = round(float((ann_ret_dec - rf_dec) / max(0.005, downside_dev)), 2)
    else:
        rf_diagnostic = "Risk-free rate (US 10Y) unavailable — Sharpe, Sortino, and Jensen's Alpha omitted"

    running_max = cum_port.cummax()
    drawdown_pct_series = ((cum_port / running_max) - 1.0) * 100.0
    max_dd_pct = abs(float(drawdown_pct_series.min()))
    calmar = port_cagr / max(0.5, max_dd_pct)

    eq_curves: Dict[str, pd.Series] = {"Portfolio": cum_port}
    spy_cagr: Optional[float] = None
    btc_cagr: Optional[float] = None
    if "SPY" in ret_df.columns:
        cum_spy = (1.0 + ret_df["SPY"]).cumprod() * float(capital_usd)
        eq_curves["SPY"] = cum_spy
        spy_cagr = round((max(0.01, float(cum_spy.iloc[-1] / capital_usd)) ** (1.0 / years) - 1.0) * 100.0, 2)
    if "BTC-USD" in ret_df.columns:
        cum_btc = (1.0 + ret_df["BTC-USD"]).cumprod() * float(capital_usd)
        eq_curves["BTC-USD"] = cum_btc
        btc_cagr = round((max(0.01, float(cum_btc.iloc[-1] / capital_usd)) ** (1.0 / years) - 1.0) * 100.0, 2)

    # Historical daily VaR & CVaR (Expected Shortfall at 95% and 99%)
    ret_arr = port_ret.values.astype(float)
    q05 = float(np.percentile(ret_arr, 5))
    var_95_daily = round(max(0.0, -q05 * 100.0), 2)
    tail_95 = ret_arr[ret_arr <= q05]
    cvar_95_daily = round(max(var_95_daily, -float(tail_95.mean()) * 100.0 if len(tail_95) > 0 else var_95_daily), 2)

    q01 = float(np.percentile(ret_arr, 1))
    var_99_daily = round(max(0.0, -q01 * 100.0), 2)
    tail_99 = ret_arr[ret_arr <= q01]
    cvar_99_daily = round(max(var_99_daily, -float(tail_99.mean()) * 100.0 if len(tail_99) > 0 else var_99_daily), 2)

    # Ex-Ante Rolling 252-Day Beta vs. SPY (STRICTLY FOR PORTFOLIO RISK / SIZING / LTV — NEVER FOR Ke/WACC)
    per_asset_beta_252d: Dict[str, float] = {}
    portfolio_beta_252d: Optional[float] = None
    if "SPY" in ret_df.columns:
        win_252 = ret_df.iloc[-min(252, len(ret_df)):]
        spy_r = win_252["SPY"].values.astype(float)
        spy_var = float(np.var(spy_r, ddof=1)) if len(spy_r) > 5 else 0.0
        if spy_var > 1e-10:
            port_r_252 = port_ret.iloc[-len(win_252):].values.astype(float)
            portfolio_beta_252d = round(float(np.cov(port_r_252, spy_r, ddof=1)[0, 1] / spy_var), 2)
            for col in valid_cols:
                col_r = win_252[col].values.astype(float)
                disp_col = "UNI-USD" if col == "UNI7083-USD" else col
                b_i = float(np.cov(col_r, spy_r, ddof=1)[0, 1] / spy_var)
                per_asset_beta_252d[disp_col] = round(b_i, 2)

    # Jensen's Alpha (via Security Market Line: Rp - [Rf + Beta * (Rm - Rf)])
    expected_sml_cagr_pct: Optional[float] = None
    jensens_alpha_pct: Optional[float] = None
    if rf_valid is not None and portfolio_beta_252d is not None and spy_cagr is not None:
        expected_sml_cagr_pct = round(rf_valid + portfolio_beta_252d * (spy_cagr - rf_valid), 2)
        jensens_alpha_pct = round(port_cagr - expected_sml_cagr_pct, 2)

    # Cross-Asset Correlation Matrix (Top 12 holdings) & Diversification Monitor (10-25 low-corr assets)
    top_cols = sorted(valid_cols, key=lambda c: raw_weights[c], reverse=True)[:12]
    corr_matrix_df = ret_df[top_cols].corr().round(2) if len(top_cols) >= 2 else pd.DataFrame()
    corr_matrix_df.columns = ["UNI-USD" if c == "UNI7083-USD" else c for c in corr_matrix_df.columns]
    corr_matrix_df.index = ["UNI-USD" if c == "UNI7083-USD" else c for c in corr_matrix_df.index]

    avg_pairwise_corr: Optional[float] = None
    high_corr_pairs: List[Dict[str, Any]] = []
    if len(valid_cols) >= 2:
        full_corr = ret_df[valid_cols].corr()
        corr_vals: List[float] = []
        n_c = len(valid_cols)
        for i in range(n_c):
            for j in range(i + 1, n_c):
                val_ij = float(full_corr.iloc[i, j])
                if np.isfinite(val_ij):
                    corr_vals.append(val_ij)
                    if val_ij >= 0.75:
                        c1 = "UNI-USD" if valid_cols[i] == "UNI7083-USD" else valid_cols[i]
                        c2 = "UNI-USD" if valid_cols[j] == "UNI7083-USD" else valid_cols[j]
                        high_corr_pairs.append({"pair": f"{c1} / {c2}", "corr": round(val_ij, 2)})
        if corr_vals:
            avg_pairwise_corr = round(float(np.mean(corr_vals)), 2)
        high_corr_pairs.sort(key=lambda x: x["corr"], reverse=True)
        high_corr_pairs = high_corr_pairs[:8]

    active_holdings_count = len(raw_weights)
    if active_holdings_count < 10:
        div_status = f"Concentrated ({active_holdings_count} < 10 assets — Target 10–25 low-correlation holdings)"
    elif active_holdings_count > 25:
        div_status = f"Over-Diversified ({active_holdings_count} > 25 assets — Trim overlapping positions to 10–25)"
    elif avg_pairwise_corr is not None and avg_pairwise_corr > 0.65:
        div_status = f"High Correlation Warning ({active_holdings_count} assets | Avg Corr {avg_pairwise_corr:.2f} > 0.65)"
    elif avg_pairwise_corr is not None:
        div_status = f"Optimal 10–25 Band ({active_holdings_count} assets | Low Avg Corr {avg_pairwise_corr:.2f})"
    else:
        div_status = f"Optimal 10–25 Band ({active_holdings_count} assets)"

    # Stress Tests: Parametric historical regimes + observed worst 5d/21d windows
    tot_w_pos = sum(max(0.0, float(getattr(p, "target_weight_pct", 0.0) or 0.0)) for p in positions) or 100.0
    crypto_frac = 0.0
    eff_eq_frac = 0.0
    for p in positions:
        tk_p = str(getattr(p, "ticker", "")).strip().upper()
        nm_p = str(getattr(p, "name", "") or "")
        cat_p = str(getattr(p, "category", "")).upper()
        w_p = max(0.0, float(getattr(p, "target_weight_pct", 0.0) or 0.0)) / tot_w_pos
        if "CRYPTO" in cat_p or tk_p.endswith("-USD"):
            crypto_frac += w_p
        else:
            eff_eq_frac += w_p * _get_leveraged_etf_multiplier(tk_p, nm_p)

    stress_tests: List[Dict[str, Any]] = []
    for s_name, eq_shock, cr_shock, desc in (
        ("COVID-19 Liquidity Crash (Feb–Mar 2020)", -0.34, -0.50, "-34% Equities (w/ Leveraged ETFs) / -50% Crypto"),
        ("2022 Rate-Hike Tech & Crypto Bear", -0.25, -0.65, "-25% Equities (w/ Leveraged ETFs) / -65% Crypto"),
        ("VIX > 35 Volatility Shock", -0.15, -0.25, "-15% Equities (w/ Leveraged ETFs) / -25% Crypto"),
    ):
        imp_pct = max(-95.0, min(0.0, (eff_eq_frac * eq_shock + crypto_frac * cr_shock) * 100.0))
        stress_tests.append({
            "Scenario": s_name,
            "Shock Assumptions": desc,
            "Estimated Portfolio Impact (%)": round(imp_pct, 2),
            "Estimated Capital Impact (USD)": round(float(capital_usd) * (imp_pct / 100.0), 2),
        })

    if len(port_ret) >= 21:
        worst_5d = float(((1.0 + port_ret).rolling(5).apply(np.prod, raw=True) - 1.0).min() * 100.0)
        worst_21d = float(((1.0 + port_ret).rolling(21).apply(np.prod, raw=True) - 1.0).min() * 100.0)
        stress_tests.append({
            "Scenario": "Observed Worst 5-Day Window (Historical 3Y)",
            "Shock Assumptions": "Realized tail week in 3Y portfolio returns",
            "Estimated Portfolio Impact (%)": round(worst_5d, 2),
            "Estimated Capital Impact (USD)": round(float(capital_usd) * (worst_5d / 100.0), 2),
        })
        stress_tests.append({
            "Scenario": "Observed Worst 21-Day Window (Historical 3Y)",
            "Shock Assumptions": "Realized worst trading month in 3Y history",
            "Estimated Portfolio Impact (%)": round(worst_21d, 2),
            "Estimated Capital Impact (USD)": round(float(capital_usd) * (worst_21d / 100.0), 2),
        })

    # Shannon Inflow vs Passive Proportional DCA simulation ($2,000/month over backtest dates)
    monthly_inflow = 2000.0
    px_mat = sub_df[valid_cols].values.astype(float)
    p0 = np.maximum(px_mat[0], 1e-8)
    sh_shares = (float(capital_usd) * norm_w) / p0
    pa_shares = (float(capital_usd) * norm_w) / p0
    months_sim = 0
    for idx in range(21, len(px_mat), 21):
        cur_p = np.maximum(px_mat[idx], 1e-8)
        pa_shares += (monthly_inflow * norm_w) / cur_p

        vals = sh_shares * cur_p
        tot_v = float(vals.sum())
        w_cur = vals / max(tot_v, 1e-8)
        gaps = norm_w - w_cur
        pos_idx = [i for i in np.argsort(-gaps) if gaps[i] > 0][:3]
        if pos_idx:
            sub_gaps = np.array([gaps[i] for i in pos_idx], dtype=float)
            alloc_weights = np.zeros_like(norm_w)
            alloc_weights[pos_idx] = sub_gaps / float(sub_gaps.sum())
        else:
            ratios = w_cur / np.maximum(norm_w, 1e-8)
            min_i = int(np.argmin(ratios))
            alloc_weights = np.zeros_like(norm_w)
            alloc_weights[min_i] = 1.0
        sh_shares += (monthly_inflow * alloc_weights) / cur_p
        months_sim += 1

    p_last = np.maximum(px_mat[-1], 1e-8)
    shannon_final = float((sh_shares * p_last).sum())
    passive_final = float((pa_shares * p_last).sum())
    shannon_alpha_usd = shannon_final - passive_final
    shannon_alpha_pct = ((shannon_final / passive_final) - 1.0) * 100.0 if passive_final > 0 else 0.0

    out_res: Dict[str, Any] = {
        "portfolio_cagr_pct": round(float(port_cagr), 2),
        "annualized_vol_pct": round(float(ann_vol), 2),
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown_pct": round(float(max_dd_pct), 2),
        "calmar_ratio": round(float(calmar), 2),
        "spy_cagr_pct": spy_cagr,
        "btc_cagr_pct": btc_cagr,
        "var_95_daily_pct": var_95_daily,
        "cvar_95_daily_pct": cvar_95_daily,
        "var_99_daily_pct": var_99_daily,
        "cvar_99_daily_pct": cvar_99_daily,
        "portfolio_beta_252d": portfolio_beta_252d,
        "per_asset_beta_252d": per_asset_beta_252d,
        "expected_sml_cagr_pct": expected_sml_cagr_pct,
        "jensens_alpha_pct": jensens_alpha_pct,
        "avg_pairwise_corr": avg_pairwise_corr,
        "high_corr_pairs": high_corr_pairs,
        "active_holdings_count": active_holdings_count,
        "diversification_status": div_status,
        "corr_matrix_df": corr_matrix_df,
        "stress_tests": stress_tests,
        "shannon_vs_bh": {
            "shannon_final_usd": round(shannon_final, 2),
            "passive_final_usd": round(passive_final, 2),
            "shannon_alpha_usd": round(shannon_alpha_usd, 2),
            "shannon_alpha_pct": round(shannon_alpha_pct, 2),
            "months_simulated": months_sim,
            "monthly_inflow_usd": monthly_inflow,
        },
        "period_days": int(n_days),
        "assets_covered": len(valid_cols),
        "equity_curve_df": pd.DataFrame(eq_curves),
        "drawdown_series": drawdown_pct_series,
        "risk_free_rate_pct": round(rf_valid, 2) if rf_valid is not None else None,
        "data_source": "LIVE_YFINANCE_HISTORY",
    }
    if rf_diagnostic:
        out_res["rf_diagnostic"] = rf_diagnostic
    return out_res
