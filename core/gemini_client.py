"""
================================================================================
DIRECT GEMINI API CLIENT (GOOGLE-GENAI INTERACTIONS API + STRUCTURED OUTPUTS)
================================================================================
Provides centralized, fault-tolerant access to Google's `google-genai` SDK using
the Interactions API (`client.interactions.create`) for non-agentic tasks:
  1. Dynamic SEC 10-K/10-Q & Crypto Whitepaper Structured Output Extraction
  2. Optional Master PDF "Executive AI Thesis & Cross-Asset Risk Synthesis"
  3. Optional Morning Notifier Briefing Interpretation

All functions degrade gracefully (returning None / safe fallback) if
GEMINI_API_KEY is absent or if the API is unreachable. Never logs secrets.
================================================================================
"""

from __future__ import annotations

import json
import logging
import math
import os
import threading
import time
from typing import Any, Dict, List, Optional, Tuple, Type, TypeVar

from pydantic import BaseModel, Field

from core.ai_finops import (
    cache_get,
    cache_set,
    check_daily_budget,
    extract_usage_tokens,
    hash_prompt,
    make_cache_key,
    record_api_call,
)

logger = logging.getLogger(__name__)

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE_PATH = os.path.join(ROOT_DIR, ".env")

DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"
DEFAULT_GEMINI_FAST_MODEL = "gemini-3.5-flash-lite"
_GENAI_FALLBACK_MODELS: Tuple[str, ...] = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
_GENAI_COOLDOWN_SEC = 300.0
_GENAI_LOCK = threading.Lock()
_UNHEALTHY_GENAI_UNTIL: Dict[str, float] = {}

T = TypeVar("T", bound=BaseModel)


def _is_genai_in_cooldown(model_name: str) -> bool:
    now = time.monotonic()
    with _GENAI_LOCK:
        until = _UNHEALTHY_GENAI_UNTIL.get(model_name)
        if until is None:
            return False
        if now >= until:
            _UNHEALTHY_GENAI_UNTIL.pop(model_name, None)
            return False
        return True


def _mark_genai_unhealthy(model_name: str) -> None:
    with _GENAI_LOCK:
        _UNHEALTHY_GENAI_UNTIL[model_name] = time.monotonic() + _GENAI_COOLDOWN_SEC


def _resolve_candidate_models(model: Optional[str] = None, fast: bool = False) -> List[str]:
    primary = model or get_default_model(fast=fast)
    raw = [primary, *(_GENAI_FALLBACK_MODELS if not fast else ("gemini-3.1-flash-lite",))]
    deduped: List[str] = []
    for m in raw:
        if m and m not in deduped:
            deduped.append(m)
    healthy = [m for m in deduped if not _is_genai_in_cooldown(m)]
    return healthy if healthy else deduped


def _is_transient_genai_error(exc: BaseException) -> bool:
    err_str = f"{type(exc).__name__}: {exc}".upper()
    return any(
        tok in err_str
        for tok in ("503", "500", "INTERNAL", "UNAVAILABLE", "429", "RATELIMIT", "RESOURCE_EXHAUSTED", "TIMEOUT", "TIMED OUT")
    )


def _load_env_safely() -> None:
    """Loads root .env without overriding already-set environment variables."""
    try:
        from dotenv import load_dotenv

        if os.path.exists(ENV_FILE_PATH):
            load_dotenv(dotenv_path=ENV_FILE_PATH, override=False)
        else:
            load_dotenv(override=False)
    except Exception:
        pass


_load_env_safely()


def get_gemini_api_key() -> Optional[str]:
    """Returns GEMINI_API_KEY from environment/.env, or None if not configured."""
    _load_env_safely()
    val = os.environ.get("GEMINI_API_KEY", "").strip()
    if not val or val.lower() in ("your_api_key_here", "none", "null", "changeme"):
        return None
    return val


def is_gemini_configured() -> bool:
    """Checks whether GEMINI_API_KEY is present and google-genai SDK is available."""
    if not get_gemini_api_key():
        return False
    try:
        from google import genai  # noqa: F401

        return True
    except Exception:
        return False


def get_default_model(fast: bool = False) -> str:
    """Resolves current model ID from env overrides or compliant defaults."""
    _load_env_safely()
    if fast:
        return os.environ.get("GEMINI_FAST_MODEL", "").strip() or DEFAULT_GEMINI_FAST_MODEL
    return os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL


def _safe_float(val: Any) -> Optional[float]:
    """Converts scalar to finite float, returning None for None, bool, NaN, inf, or invalid inputs."""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _safe_round(val: Any, digits: int = 2) -> Optional[float]:
    """Null- and NaN-safe rounding helper returning None when numeric value is unavailable."""
    f = _safe_float(val)
    return round(f, digits) if f is not None else None


def _sanitize_for_json(obj: Any) -> Any:
    """Recursively converts non-finite floats (NaN/Inf) to None so JSON payloads remain valid."""
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    return obj


def _strip_json_fences(raw: str) -> str:
    """Removes optional leading/trailing markdown code fences around JSON output."""
    text = (raw or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def get_genai_client(timeout_sec: float = 45.0) -> Optional[Any]:
    """Instantiates `google.genai.Client` with configurable HTTP timeout so fallback triggers cleanly."""
    api_key = get_gemini_api_key()
    if not api_key:
        return None
    try:
        from google import genai
        from google.genai import types as genai_types

        timeout_ms = max(1_000, int(float(timeout_sec) * 1000))
        return genai.Client(
            api_key=api_key,
            http_options=genai_types.HttpOptions(
                timeout=timeout_ms,
                retry_options=genai_types.HttpRetryOptions(attempts=1),
            ),
        )
    except Exception as exc:
        logger.warning("Failed to initialize google-genai Client: %s", type(exc).__name__)
        return None


def generate_text_interaction(
    prompt: str,
    system_instruction: str,
    model: Optional[str] = None,
    fast: bool = False,
    temperature: float = 0.2,
    max_output_tokens: int = 1200,
    timeout_sec: float = 25.0,
) -> Optional[str]:
    """Executes a stateless Interactions API text generation call (`store=False`) with cooldown fallback."""
    client = get_genai_client(timeout_sec=timeout_sec)
    if client is None:
        return None
    allowed, spent, limit = check_daily_budget()
    if not allowed:
        logger.warning("Gemini daily FinOps budget exceeded ($%.4f / $%.2f) — skipping text call.", spent, limit)
        return None

    p_hash = hash_prompt(f"{system_instruction}\n{prompt}")
    for chosen_model in _resolve_candidate_models(model=model, fast=fast):
        t0 = time.monotonic()
        try:
            interaction = client.interactions.create(
                model=chosen_model,
                input=prompt,
                system_instruction=system_instruction,
                generation_config={
                    "temperature": temperature,
                    "max_output_tokens": max_output_tokens,
                },
                store=False,
                timeout=timeout_sec,
            )
            text = (getattr(interaction, "output_text", None) or "").strip()
            in_t, out_t = extract_usage_tokens(interaction, prompt + system_instruction, text)
            record_api_call("text", chosen_model, p_hash, in_t, out_t, (time.monotonic() - t0) * 1000.0, False, bool(text))
            if text:
                return text
        except Exception as exc:
            record_api_call("text", chosen_model, p_hash, 0, 0, (time.monotonic() - t0) * 1000.0, False, False, type(exc).__name__)
            logger.warning("Gemini text interaction failed (%s): %s", chosen_model, type(exc).__name__)
            if _is_transient_genai_error(exc):
                _mark_genai_unhealthy(chosen_model)
                continue
            if "ValidationError" in type(exc).__name__ or "JSONDecodeError" in type(exc).__name__:
                continue
            break
    return None


def generate_grounded_search_interaction(
    prompt: str,
    system_instruction: Optional[str] = None,
    fast: bool = True,
    temperature: float = 0.1,
    max_output_tokens: int = 1600,
    timeout_sec: float = 28.0,
) -> Optional[str]:
    """
    Executes a stateless Gemini Interactions API call grounded with live `google_search`
    (`store=False`), reusing the module cooldown & multi-model fallback chain.
    """
    client = get_genai_client(timeout_sec=timeout_sec)
    if client is None:
        return None
    allowed, spent, limit = check_daily_budget()
    if not allowed:
        logger.warning("Gemini daily FinOps budget exceeded ($%.4f / $%.2f) — skipping search call.", spent, limit)
        return None

    p_hash = hash_prompt(f"{system_instruction or ''}\n{prompt}")
    for chosen_model in _resolve_candidate_models(fast=fast):
        t0 = time.monotonic()
        try:
            kwargs: Dict[str, Any] = {
                "model": chosen_model,
                "input": prompt,
                "tools": [{"type": "google_search"}],
                "generation_config": {
                    "temperature": temperature,
                    "max_output_tokens": max_output_tokens,
                },
                "store": False,
                "timeout": timeout_sec,
            }
            if system_instruction:
                kwargs["system_instruction"] = system_instruction
            interaction = client.interactions.create(**kwargs)
            text = (getattr(interaction, "output_text", None) or "").strip()
            in_t, out_t = extract_usage_tokens(interaction, f"{system_instruction or ''}\n{prompt}", text)
            record_api_call("grounded_search", chosen_model, p_hash, in_t, out_t, (time.monotonic() - t0) * 1000.0, False, bool(text))
            if text:
                return text
        except Exception as exc:
            record_api_call("grounded_search", chosen_model, p_hash, 0, 0, (time.monotonic() - t0) * 1000.0, False, False, type(exc).__name__)
            logger.warning("Gemini grounded search failed (%s): %s", chosen_model, type(exc).__name__)
            if _is_transient_genai_error(exc):
                _mark_genai_unhealthy(chosen_model)
                continue
            if "ValidationError" in type(exc).__name__ or "JSONDecodeError" in type(exc).__name__:
                continue
            break
    return None


def _generate_structured_with_model(
    input_payload: Any,
    schema_cls: Type[T],
    system_instruction: str,
    model: Optional[str] = None,
    fast: bool = False,
    temperature: float = 0.0,
    max_output_tokens: int = 3000,
    timeout_sec: float = 90.0,
) -> Tuple[Optional[T], Optional[str]]:
    """Internal helper returning `(parsed_model, winning_model_name)` with automatic fallback & FinOps cache."""
    client = get_genai_client(timeout_sec=timeout_sec)
    if client is None:
        return None, None

    can_cache = (float(temperature) == 0.0) and isinstance(input_payload, str)
    schema_json_str = ""
    if can_cache:
        try:
            schema_json_str = json.dumps(schema_cls.model_json_schema(), sort_keys=True)
        except Exception:
            schema_json_str = ""
    p_hash = hash_prompt(f"{schema_cls.__name__}\n{system_instruction}\n{input_payload}")
    candidates = _resolve_candidate_models(model=model, fast=fast)

    if can_cache:
        for chosen_model in candidates:
            ck = make_cache_key(
                chosen_model,
                schema_cls.__name__,
                system_instruction,
                input_payload,
                schema_json=schema_json_str,
                max_output_tokens=max_output_tokens,
            )
            cached_json = cache_get(ck, ttl_sec=24 * 3600)
            if cached_json:
                try:
                    parsed_cached = schema_cls.model_validate_json(cached_json)
                    record_api_call(schema_cls.__name__, chosen_model, p_hash, 0, 0, 0.0, True, True)
                    return parsed_cached, chosen_model
                except Exception:
                    continue

    allowed, spent, limit = check_daily_budget()
    if not allowed:
        logger.warning("Gemini daily FinOps budget exceeded ($%.4f / $%.2f) — skipping %s.", spent, limit, schema_cls.__name__)
        return None, None

    for chosen_model in candidates:
        t0 = time.monotonic()
        try:
            interaction = client.interactions.create(
                model=chosen_model,
                input=input_payload,
                system_instruction=system_instruction,
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": schema_cls.model_json_schema(),
                },
                generation_config={
                    "temperature": temperature,
                    "max_output_tokens": max_output_tokens,
                },
                store=False,
                timeout=timeout_sec,
            )
            raw_json = _strip_json_fences(getattr(interaction, "output_text", None) or "")
            in_t, out_t = extract_usage_tokens(interaction, f"{system_instruction}\n{input_payload}", raw_json)
            if raw_json:
                parsed_obj = schema_cls.model_validate_json(raw_json)
                record_api_call(schema_cls.__name__, chosen_model, p_hash, in_t, out_t, (time.monotonic() - t0) * 1000.0, False, True)
                if can_cache:
                    ck = make_cache_key(
                        chosen_model,
                        schema_cls.__name__,
                        system_instruction,
                        input_payload,
                        schema_json=schema_json_str,
                        max_output_tokens=max_output_tokens,
                    )
                    cache_set(ck, raw_json, chosen_model)
                return parsed_obj, chosen_model
            record_api_call(schema_cls.__name__, chosen_model, p_hash, in_t, out_t, (time.monotonic() - t0) * 1000.0, False, False, "EmptyResponse")
        except Exception as exc:
            record_api_call(schema_cls.__name__, chosen_model, p_hash, 0, 0, (time.monotonic() - t0) * 1000.0, False, False, type(exc).__name__)
            logger.warning(
                "Gemini structured interaction failed (%s, schema=%s): %s",
                chosen_model,
                schema_cls.__name__,
                type(exc).__name__,
            )
            if _is_transient_genai_error(exc):
                _mark_genai_unhealthy(chosen_model)
                continue
            if "ValidationError" in type(exc).__name__ or "JSONDecodeError" in type(exc).__name__:
                continue
            break
    return None, None


def generate_structured_interaction(
    input_payload: Any,
    schema_cls: Type[T],
    system_instruction: str,
    model: Optional[str] = None,
    fast: bool = False,
    temperature: float = 0.0,
    max_output_tokens: int = 3000,
    timeout_sec: float = 90.0,
) -> Optional[T]:
    """
    Executes a stateless Interactions API call enforcing a Pydantic JSON schema
    via the current unified `response_format` contract.
    """
    parsed, _ = _generate_structured_with_model(
        input_payload=input_payload,
        schema_cls=schema_cls,
        system_instruction=system_instruction,
        model=model,
        fast=fast,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        timeout_sec=timeout_sec,
    )
    return parsed


def generate_grounded_structured_interaction(
    user_prompt: str,
    system_instruction: str,
    response_schema: Type[T],
    model: Optional[str] = None,
    fast: bool = True,
    temperature: float = 0.1,
    max_output_tokens: int = 3000,
    timeout_sec: float = 35.0,
) -> Dict[str, Any]:
    """
    Combines live `google_search` grounding with a Pydantic-enforced structured
    output interaction (`store=False`), returning `{ok, parsed, model, error}`.
    """
    if not is_gemini_configured():
        return {"ok": False, "parsed": None, "model": None, "error": "GEMINI_API_KEY not configured."}

    search_notes = generate_grounded_search_interaction(
        prompt=user_prompt,
        system_instruction=system_instruction,
        fast=fast,
        temperature=temperature,
        max_output_tokens=1600,
        timeout_sec=timeout_sec,
    )
    combined_input = (
        f"{user_prompt}\n\nLive Web Grounding Notes:\n{search_notes}"
        if search_notes
        else user_prompt
    )
    parsed, winning_model = _generate_structured_with_model(
        input_payload=combined_input,
        schema_cls=response_schema,
        system_instruction=system_instruction,
        model=model,
        fast=fast,
        temperature=temperature,
        max_output_tokens=max_output_tokens,
        timeout_sec=timeout_sec,
    )
    if parsed is None:
        return {
            "ok": False,
            "parsed": None,
            "model": winning_model,
            "error": "Gemini structured synthesis unavailable.",
        }
    return {
        "ok": True,
        "parsed": parsed.model_dump(),
        "model": winning_model,
        "error": None,
    }


class ExecutiveAISynthesisSchema(BaseModel):
    """Structured schema for optional Master PDF executive cross-asset synthesis."""

    macro_regime_thesis: str = Field(
        description=(
            "2 to 3 crisp sentences interpreting the current macro regime, Sahm Rule/SOS, "
            "10Y-2Y spread, and global liquidity M2/DXY using ONLY figures from the input payload."
        )
    )
    cross_asset_risk_synthesis: str = Field(
        description=(
            "2 to 3 crisp sentences linking hard-asset equity valuations/forensics, crypto "
            "on-chain/Real Earnings signals, geopolitical tail risks, and Convex LTV headroom."
        )
    )
    key_actionable_priorities: List[str] = Field(
        min_length=3,
        max_length=4,
        description=(
            "3 to 4 concise consultative (non-binding) priority takeaways grounded strictly "
            "in Shannon Inflow eligibility, Reverse DCF g_impl vs g_fund, or LTV/unlock thresholds."
        ),
    )


def generate_pdf_executive_synthesis(
    macro: Any,
    portfolio: Any,
    equities: List[Any],
    cryptos: Dict[str, Any],
    geo_matrix: List[Any],
    risk_timing: Any,
    model: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Synthesizes an optional executive AI summary for Section 1 of the Master PDF.
    Strictly fed with pre-computed deterministic numbers; returns None if unavailable.
    """
    if not is_gemini_configured():
        return None

    try:
        sp = getattr(macro, "sahm_paired", {}) or {}
        sos = getattr(macro, "sos_indicator", {}) or {}
        yc = getattr(macro, "yield_curve", {}) or {}
        mon = getattr(macro, "monetary_aggregates", {}) or {}
        pmi = getattr(macro, "pmi_analysis", {}) or {}
        ltv = getattr(risk_timing, "convex_ltv_panel", {}) or {}

        eq_highlights = []
        for e in (equities or [])[:10]:
            vm = getattr(e, "valuation_methods", None) or {}
            fh = getattr(e, "forensic_health", None) or {}
            eq_highlights.append(
                {
                    "ticker": e.ticker,
                    "spot_usd": _safe_round(getattr(e, "current_price", None), 2),
                    "sloan_pct": _safe_round(fh.get("sloan_ratio_pct"), 2),
                    "roic_pct": _safe_round(fh.get("roic_goodwill_pct"), 2),
                    "wacc_pct": _safe_round(fh.get("wacc_pct"), 2),
                    "g_impl_pct": _safe_round(vm.get("reverse_dcf_g_impl_pct"), 2),
                    "g_fund_pct": _safe_round(vm.get("g_fund_projected_pct"), 2),
                    "pegy": vm.get("primary_pegy_label"),
                    "pegy_status": vm.get("primary_pegy_status"),
                    "sotp_usd": _safe_round(vm.get("sotp_fair_price_usd"), 2),
                }
            )

        cr_highlights = []
        for sym, c in list((cryptos or {}).items())[:8]:
            om = getattr(c, "onchain_metrics", None) or {}
            tv = getattr(c, "tokenomics_valuation", None) or {}
            ss = getattr(c, "supply_structure", None) or {}
            cr_highlights.append(
                {
                    "symbol": sym,
                    "spot_usd": _safe_round(getattr(c, "spot_price_usd", None), 2),
                    "mvrv_z": _safe_round(om.get("mvrv_z_score"), 2),
                    "mvrv_rolling_4y_z": _safe_round(om.get("mvrv_rolling_4y_z"), 2),
                    "asopr": _safe_round(om.get("asopr"), 3),
                    "real_earnings_m": _safe_round(tv.get("protocol_real_earnings_m"), 2),
                    "real_yield_pct": _safe_round(tv.get("real_yield_pct"), 2),
                    "unlock_30d_pct": _safe_round(ss.get("unlock_pct_of_circ"), 2),
                }
            )

        inflow_eligible = [
            r.asset_ticker
            for r in getattr(risk_timing, "consultative_asset_timing_table", [])
            if getattr(r, "shannon_inflow_eligible", False)
        ]

        geo_top = [
            {
                "event": g.global_event,
                "severity": g.severity,
                "assets": g.affected_portfolio_assets,
            }
            for g in (geo_matrix or [])[:4]
        ]

        snapshot = _sanitize_for_json(
            {
                "capital_usd": _safe_round(getattr(portfolio, "capital_usd", None), 2),
                "crypto_pct": _safe_round(getattr(portfolio, "total_crypto_pct", None), 2),
                "hard_assets_pct": _safe_round(getattr(portfolio, "total_hard_assets_pct", None), 2),
                "effective_gross_exposure_pct": _safe_round(
                    getattr(portfolio, "effective_gross_exposure_pct", None), 2
                ),
                "portfolio_pnl_pct": _safe_round(getattr(portfolio, "total_portfolio_pnl_pct", None), 2),
                "macro": {
                    "cycle_phase": getattr(macro, "cycle_phase", ""),
                    "sahm_pct": _safe_round(sp.get("sahm_current_pct"), 2),
                    "sahm_verdict": sp.get("paired_verdict"),
                    "sos_current": _safe_round(sos.get("sos_current"), 2),
                    "pmi_services": _safe_round(pmi.get("pmi_services_current"), 2),
                    "pmi_mfg": _safe_round(pmi.get("pmi_manufacturing_current"), 2),
                    "spread_10y_2y_bps": _safe_round(yc.get("spread_10y_2y_bps"), 1),
                    "us10y_pct": _safe_round(yc.get("us10y_pct"), 2),
                    "vix_current": _safe_round(mon.get("vix_current"), 2),
                    "m2_trillions": _safe_round(mon.get("m2_trillions"), 2),
                    "dxy": _safe_round(mon.get("dxy_current"), 2),
                },
                "ltv_global_pct": _safe_round(ltv.get("ltv_global_current_pct"), 2),
                "ltv_silo_status": ltv.get("policy_model"),
                "shannon_inflow_eligible_tickers": inflow_eligible,
                "equities": eq_highlights,
                "cryptos": cr_highlights,
                "top_geopolitical_risks": geo_top,
            }
        )

        import json

        system_instruction = (
            "You are the Chief Investment Strategist for an Institutional Multi-Asset Value Investing "
            "Terminal. Synthesize ONLY the deterministic JSON metrics provided. "
            "IRONCLAD RULES: (1) Cite ONLY numbers explicitly present in the payload — NEVER invent, "
            "recompute, or estimate missing numbers; if a field is null, state it is unavailable (N/A). "
            "(2) Include forensic scores (Altman Z'', Beneish M, Piotroski F, Novy-Marx GP/A) and pre-buy behavioral discipline (circle of competence, pre-mortem, base rate, anti-crowding). "
            "(3) All recommendations must be strictly consultative/non-binding (no automated trading). "
            "(4) Write in crisp, concise institutional English suitable for an A4 landscape executive box."
        )
        prompt = (
            "Produce an executive cross-asset synthesis from this verified deterministic portfolio snapshot:\n\n"
            + json.dumps(snapshot, ensure_ascii=False, default=str)
        )
        res, winning_model = _generate_structured_with_model(
            input_payload=prompt,
            schema_cls=ExecutiveAISynthesisSchema,
            system_instruction=system_instruction,
            model=model,
            temperature=0.15,
            max_output_tokens=1100,
        )
        if res is None:
            return None
        return {
            "macro_regime_thesis": res.macro_regime_thesis,
            "cross_asset_risk_synthesis": res.cross_asset_risk_synthesis,
            "key_actionable_priorities": res.key_actionable_priorities,
            "model_used": winning_model or get_default_model(fast=False),
        }
    except Exception as exc:
        logger.warning("Executive AI PDF synthesis skipped: %s", type(exc).__name__)
        return None
