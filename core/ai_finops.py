"""
================================================================================
AI FINOPS TELEMETRY, SHA-256 HASH CACHE & DAILY BUDGET CIRCUIT BREAKER
================================================================================
Zero-external-dependency SQLite layer (`data_cache/ai_finops_telemetry.db`) that:
  1. Tracks per-call token usage, estimated USD cost, latency, model & cache hits.
  2. Persists ONLY SHA-256 hashes of prompts (never raw prompt or filing text).
  3. Caches exact deterministic responses (`temperature == 0.0`) by SHA-256 hash
     (including schema JSON & max_output_tokens) with configurable TTL.
  4. Enforces an optional daily spend circuit breaker (`AI_DAILY_BUDGET_USD`,
     default $5.00 UTC/day; `<= 0` disables the cap).

All operations fail gracefully with warning logs (never crashing workflows).
================================================================================
"""

from __future__ import annotations

import datetime
import hashlib
import json
import logging
import math
import os
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_FINOPS_DB_PATH = os.path.join(ROOT_DIR, "data_cache", "ai_finops_telemetry.db")
DEFAULT_DAILY_BUDGET_USD = 5.0

# Reference USD pricing per 1M tokens (input_usd_per_1m, output_usd_per_1m)
MODEL_PRICE_PER_1M_USD: Dict[str, Tuple[float, float]] = {
    "gemini-4-hydrogen": (1.25, 5.00),
    "gemini-3.8-flash": (0.30, 1.20),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.075, 0.30),
}
_DEFAULT_PRICE_PER_1M: Tuple[float, float] = (0.30, 1.20)

_FINOPS_LOCK = threading.Lock()


def _resolve_db_path(db_path: Optional[str] = None) -> str:
    if db_path and str(db_path).strip():
        return str(db_path).strip()
    env_p = os.environ.get("AI_FINOPS_DB_PATH", "").strip()
    return env_p if env_p else DEFAULT_FINOPS_DB_PATH


def _resolve_daily_budget(daily_limit_usd: Optional[float] = None) -> float:
    if daily_limit_usd is not None and not isinstance(daily_limit_usd, bool):
        try:
            v = float(daily_limit_usd)
            return v if math.isfinite(v) else DEFAULT_DAILY_BUDGET_USD
        except (TypeError, ValueError):
            return DEFAULT_DAILY_BUDGET_USD
    raw = os.environ.get("AI_DAILY_BUDGET_USD", "").strip()
    if not raw:
        return DEFAULT_DAILY_BUDGET_USD
    try:
        v = float(raw)
        return v if math.isfinite(v) else DEFAULT_DAILY_BUDGET_USD
    except ValueError:
        return DEFAULT_DAILY_BUDGET_USD


def _utc_day_str(ts: Optional[float] = None) -> str:
    dt = datetime.datetime.fromtimestamp(ts if ts is not None else time.time(), tz=datetime.timezone.utc)
    return dt.strftime("%Y-%m-%d")


def _connect(path: str) -> sqlite3.Connection:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS api_calls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            utc_day TEXT NOT NULL,
            task_name TEXT NOT NULL,
            model TEXT NOT NULL,
            prompt_sha256 TEXT NOT NULL,
            input_tokens INTEGER NOT NULL,
            output_tokens INTEGER NOT NULL,
            cost_usd REAL NOT NULL,
            latency_ms REAL NOT NULL,
            cache_hit INTEGER NOT NULL,
            success INTEGER NOT NULL,
            error_type TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS response_cache (
            cache_key TEXT PRIMARY KEY,
            response_text TEXT NOT NULL,
            model TEXT NOT NULL,
            created_ts REAL NOT NULL
        )
        """
    )
    return conn


def hash_prompt(payload: Any) -> str:
    """Computes a deterministic SHA-256 hex digest without retaining raw prompt text."""
    try:
        raw = payload if isinstance(payload, str) else json.dumps(payload, sort_keys=True, default=str)
    except Exception:
        raw = str(payload)
    return hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()


def make_cache_key(
    model: str,
    schema_name: str,
    system_instruction: str,
    input_text: str,
    schema_json: str = "",
    max_output_tokens: int = 0,
) -> str:
    """Builds a stable SHA-256 cache key for deterministic `temperature == 0.0` calls."""
    combined = (
        f"{model}\n---\n{schema_name}\n---\n{max_output_tokens}\n---\n"
        f"{schema_json}\n---\n{system_instruction}\n---\n{input_text}"
    )
    return hashlib.sha256(combined.encode("utf-8", errors="replace")).hexdigest()


def estimate_tokens(payload: Any) -> int:
    """Fast conservative token estimate (~3.8 chars/token) when API usage metadata is absent."""
    if payload is None:
        return 0
    try:
        txt = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    except Exception:
        txt = str(payload)
    if not txt:
        return 0
    return max(1, int(len(txt) / 3.8))


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    """Computes estimated USD cost using reference per-1M-token pricing."""
    def _safe_tok(v: Any) -> int:
        if isinstance(v, bool):
            return 0
        try:
            f = float(v)
            return max(0, int(f)) if math.isfinite(f) else 0
        except (TypeError, ValueError):
            return 0

    m_key = (model or "").strip().lower()
    in_p, out_p = _DEFAULT_PRICE_PER_1M
    for known_name, prices in MODEL_PRICE_PER_1M_USD.items():
        if known_name in m_key:
            in_p, out_p = prices
            break
    cost = (_safe_tok(input_tokens) * in_p + _safe_tok(output_tokens) * out_p) / 1_000_000.0
    return round(cost, 8)


def extract_usage_tokens(interaction: Any, fallback_input: Any = None, fallback_output: Any = None) -> Tuple[int, int]:
    """Reads token counts from SDK `usage` / `usage_metadata`, falling back to deterministic estimate."""
    usage = getattr(interaction, "usage", None) or getattr(interaction, "usage_metadata", None)
    in_tok: Optional[int] = None
    out_tok: Optional[int] = None
    if usage is not None:
        for attr in ("total_input_tokens", "input_tokens", "prompt_token_count", "prompt_tokens"):
            val = usage.get(attr) if isinstance(usage, dict) else getattr(usage, attr, None)
            if not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val)) and val >= 0:
                in_tok = int(val)
                break
        for attr in ("total_output_tokens", "output_tokens", "candidates_token_count", "completion_tokens"):
            val = usage.get(attr) if isinstance(usage, dict) else getattr(usage, attr, None)
            if not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val)) and val >= 0:
                out_tok = int(val)
                break
    if in_tok is None:
        in_tok = estimate_tokens(fallback_input)
    if out_tok is None:
        out_tok = estimate_tokens(fallback_output)
    return in_tok, out_tok


def check_daily_budget(
    db_path: Optional[str] = None,
    daily_limit_usd: Optional[float] = None,
) -> Tuple[bool, float, float]:
    """
    Returns `(allowed, spent_today_usd, limit_usd)`.
    When `limit_usd <= 0`, the cap is disabled and `allowed` is always `True`.
    """
    limit = _resolve_daily_budget(daily_limit_usd)
    if limit <= 0.0:
        return True, 0.0, 0.0
    path = _resolve_db_path(db_path)
    if not os.path.exists(path):
        return True, 0.0, limit
    try:
        today = _utc_day_str()
        with _FINOPS_LOCK:
            conn = _connect(path)
            try:
                row = conn.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0.0) FROM api_calls WHERE utc_day = ? AND cache_hit = 0",
                    (today,),
                ).fetchone()
                spent = float(row[0] if row and row[0] is not None else 0.0)
            finally:
                conn.close()
        return (spent < limit), round(spent, 6), limit
    except Exception as exc:
        logger.warning("FinOps check_daily_budget failed (%s); failing open.", type(exc).__name__)
        return True, 0.0, limit


def record_api_call(
    task_name: str,
    model: str,
    prompt_hash: str,
    input_tokens: int,
    output_tokens: int,
    latency_ms: float = 0.0,
    cache_hit: bool = False,
    success: bool = True,
    error_type: str = "",
    db_path: Optional[str] = None,
) -> float:
    """Persists an immutable FinOps audit record (SHA-256 prompt digest only, never raw text)."""
    cost = 0.0 if cache_hit else estimate_cost_usd(model, input_tokens, output_tokens)
    now = time.time()
    today = _utc_day_str(now)
    path = _resolve_db_path(db_path)
    try:
        with _FINOPS_LOCK:
            conn = _connect(path)
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO api_calls (
                            ts, utc_day, task_name, model, prompt_sha256,
                            input_tokens, output_tokens, cost_usd, latency_ms,
                            cache_hit, success, error_type
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            now,
                            today,
                            str(task_name or "unknown")[:64],
                            str(model or "unknown")[:64],
                            str(prompt_hash or "")[:64],
                            max(0, int(input_tokens)) if not isinstance(input_tokens, bool) else 0,
                            max(0, int(output_tokens)) if not isinstance(output_tokens, bool) else 0,
                            float(cost),
                            max(0.0, float(latency_ms)),
                            1 if cache_hit else 0,
                            1 if success else 0,
                            str(error_type or "")[:64],
                        ),
                    )
            finally:
                conn.close()
    except Exception as exc:
        logger.warning("FinOps record_api_call failed (%s).", type(exc).__name__)
        return 0.0
    return cost


def cache_get(
    cache_key: str,
    ttl_sec: int = 86400,
    db_path: Optional[str] = None,
) -> Optional[str]:
    """Reads a fresh cached response by SHA-256 key if within `ttl_sec`."""
    if not cache_key:
        return None
    path = _resolve_db_path(db_path)
    if not os.path.exists(path):
        return None
    try:
        with _FINOPS_LOCK:
            conn = _connect(path)
            try:
                row = conn.execute(
                    "SELECT response_text, created_ts FROM response_cache WHERE cache_key = ?",
                    (cache_key,),
                ).fetchone()
            finally:
                conn.close()
        if not row:
            return None
        resp_txt, created_ts = row[0], float(row[1])
        if (time.time() - created_ts) <= float(ttl_sec):
            return str(resp_txt)
        return None
    except Exception as exc:
        logger.warning("FinOps cache_get failed (%s).", type(exc).__name__)
        return None


def cache_set(
    cache_key: str,
    value: str,
    model: str,
    db_path: Optional[str] = None,
) -> None:
    """Stores a deterministic response keyed by SHA-256 hash."""
    if not cache_key or not value:
        return
    path = _resolve_db_path(db_path)
    try:
        with _FINOPS_LOCK:
            conn = _connect(path)
            try:
                with conn:
                    conn.execute(
                        "REPLACE INTO response_cache (cache_key, response_text, model, created_ts) VALUES (?, ?, ?, ?)",
                        (cache_key, str(value), str(model or "unknown")[:64], time.time()),
                    )
            finally:
                conn.close()
    except Exception as exc:
        logger.warning("FinOps cache_set failed (%s).", type(exc).__name__)


def get_finops_summary(
    hours: int = 24,
    db_path: Optional[str] = None,
    daily_limit_usd: Optional[float] = None,
) -> Dict[str, Any]:
    """Returns compact rolling FinOps telemetry safely even if no DB exists yet."""
    limit = _resolve_daily_budget(daily_limit_usd)
    empty: Dict[str, Any] = {
        "calls_total": 0,
        "cache_hits": 0,
        "cache_hit_rate_pct": 0.0,
        "total_input_tokens": 0,
        "total_output_tokens": 0,
        "total_cost_usd": 0.0,
        "spent_today_usd": 0.0,
        "daily_budget_usd": limit,
        "models_used": [],
    }
    path = _resolve_db_path(db_path)
    if not os.path.exists(path):
        return empty
    try:
        since_ts = time.time() - (max(1, int(hours)) * 3600.0)
        today = _utc_day_str()
        with _FINOPS_LOCK:
            conn = _connect(path)
            try:
                agg = conn.execute(
                    """
                    SELECT
                        COUNT(*),
                        COALESCE(SUM(cache_hit), 0),
                        COALESCE(SUM(input_tokens), 0),
                        COALESCE(SUM(output_tokens), 0),
                        COALESCE(SUM(cost_usd), 0.0)
                    FROM api_calls
                    WHERE ts >= ?
                    """,
                    (since_ts,),
                ).fetchone()
                today_row = conn.execute(
                    "SELECT COALESCE(SUM(cost_usd), 0.0) FROM api_calls WHERE utc_day = ? AND cache_hit = 0",
                    (today,),
                ).fetchone()
                model_rows = conn.execute(
                    "SELECT DISTINCT model FROM api_calls WHERE ts >= ? ORDER BY model",
                    (since_ts,),
                ).fetchall()
            finally:
                conn.close()
        total_calls = int(agg[0] or 0) if agg else 0
        hits = int(agg[1] or 0) if agg else 0
        in_tok = int(agg[2] or 0) if agg else 0
        out_tok = int(agg[3] or 0) if agg else 0
        tot_cost = float(agg[4] or 0.0) if agg else 0.0
        spent_today = float(today_row[0] or 0.0) if today_row else 0.0
        models: List[str] = [str(r[0]) for r in model_rows if r and r[0]]
        return {
            "calls_total": total_calls,
            "cache_hits": hits,
            "cache_hit_rate_pct": round((hits / total_calls) * 100.0, 1) if total_calls > 0 else 0.0,
            "total_input_tokens": in_tok,
            "total_output_tokens": out_tok,
            "total_cost_usd": round(tot_cost, 6),
            "spent_today_usd": round(spent_today, 6),
            "daily_budget_usd": limit,
            "models_used": models,
        }
    except Exception as exc:
        logger.warning("FinOps get_finops_summary failed (%s).", type(exc).__name__)
        return empty
