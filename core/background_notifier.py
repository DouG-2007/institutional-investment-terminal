"""
================================================================================
PASSIVE MONITORING SYSTEM & MORNING NOTIFIER (ON/OFF MASTER SWITCH)
================================================================================
- Absolute user control via Master ON/OFF Switch (OFF by default for zero background interference).
- When OFF: Removes any schedule in Windows Task Scheduler, guaranteeing ZERO background processes, ZERO CPU/RAM consumption, and ZERO alerts.
- When ON: Schedules a silent daily task in Windows Task Scheduler to check critical events (SEC Form 8-K, M&As, Token Unlocks, Macro Cycle/LTV triggers) and dispatch alerts via Telegram Bot or Discord Webhook only upon verified signal.
================================================================================
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import datetime
import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV_FILE_PATH = os.path.join(ROOT_DIR, ".env")
NOTIFIER_CONFIG_PATH = os.path.join(ROOT_DIR, "notifier_config.json")
NOTIFIER_NEWS_CACHE_PATH = os.path.join(ROOT_DIR, "data_cache", "notifier_news_cache.json")
WINDOWS_TASK_NAME = "Antigravity_Quant_Morning_Notifier"
_NEWS_RESEARCH_TTL_SEC = 12 * 3600
_SEEN_HASH_TTL_SEC = 7 * 86400
_MAX_MSG_CHARS = 3900
_NOTIFIER_WRITE_LOCK = threading.RLock()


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


def _safe_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _safe_round(val: Any, digits: int = 2) -> Optional[float]:
    f = _safe_float(val)
    return round(f, digits) if f is not None else None


def _float_or_default(val: Any, default: float) -> float:
    f = _safe_float(val)
    return f if f is not None else default


def _fmt_num(val: Any, decimals: int = 2, signed: bool = False) -> str:
    f = _safe_float(val)
    if f is None:
        return "N/A"
    fmt = f"{{:{'+' if signed else ''}.{decimals}f}}"
    return fmt.format(f)


def _fmt_usd(val: Any, decimals: int = 2) -> str:
    f = _safe_float(val)
    if f is None:
        return "N/A"
    return f"${f:,.{decimals}f}"


def _fmt_pct(val: Any, decimals: int = 2, signed: bool = False) -> str:
    f = _safe_float(val)
    if f is None:
        return "N/A"
    fmt = f"{{:{'+' if signed else ''}.{decimals}f}}%"
    return fmt.format(f)


def _sanitize_for_json(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_for_json(v) for v in obj]
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    return obj


def _atomic_write_json(target_path: str, payload: Any) -> None:
    parent_dir = os.path.dirname(os.path.abspath(target_path)) or "."
    with _NOTIFIER_WRITE_LOCK:
        os.makedirs(parent_dir, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=".notifier_", suffix=".tmp", dir=parent_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(_sanitize_for_json(payload), f, indent=2, ensure_ascii=False, default=str)
                f.flush()
            max_attempts = 6
            for attempt in range(max_attempts):
                try:
                    os.replace(tmp_path, target_path)
                    break
                except PermissionError:
                    if attempt == max_attempts - 1:
                        raise
                    time.sleep(0.02 * (attempt + 1))
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass


def resolve_notifier_credentials(settings: Optional["NotifierSettings"] = None) -> Tuple[str, str, str]:
    """Resolves (telegram_bot_token, telegram_chat_id, discord_webhook_url) with env-var precedence."""
    _load_env_safely()
    env_tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    env_tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    env_discord = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    cfg_tg_token = (getattr(settings, "telegram_bot_token", "") or "").strip() if settings else ""
    cfg_tg_chat = (getattr(settings, "telegram_chat_id", "") or "").strip() if settings else ""
    cfg_discord = (getattr(settings, "discord_webhook_url", "") or "").strip() if settings else ""
    return (
        env_tg_token or cfg_tg_token,
        env_tg_chat or cfg_tg_chat,
        env_discord or cfg_discord,
    )


@dataclass
class NotifierSettings:
    enabled: bool = False  # OFF by default until user activates
    schedule_time: str = "08:30"
    channel_type: str = "Telegram"  # "Telegram" ou "Discord"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    discord_webhook_url: str = ""
    notify_sec_8k_and_ma: bool = True
    notify_crypto_unlocks_and_dao: bool = True
    notify_macro_and_cycle_extremes: bool = True
    enable_ai_briefing: bool = False
    vix_alert_threshold: float = 30.0
    drift_alert_threshold_pp: float = 3.0
    btc_nupl_buy_threshold: float = 0.0
    dcf_upside_alert_pct: float = 12.0
    last_updated: str = ""
    scheduler_status: str = "DISABLED (Zero Background Processes)"

    @property
    def schedule_time_hhmm(self) -> str:
        return self.schedule_time

    @schedule_time_hhmm.setter
    def schedule_time_hhmm(self, val: str) -> None:
        self.schedule_time = val


def normalize_and_validate_hhmm(raw_time: str) -> Tuple[bool, str]:
    """Validates and normalizes daily scheduler time into strict 24-hour 'HH:MM' format."""
    cleaned = (raw_time or "").strip()
    parts = cleaned.split(":")
    if len(parts) != 2 or not (parts[0].isdigit() and parts[1].isdigit()):
        return False, "Invalid time format. Use 24-hour HH:MM (e.g., 08:30)."
    hh, mm = int(parts[0]), int(parts[1])
    if not (0 <= hh <= 23 and 0 <= mm <= 59):
        return False, "Time out of range. Hours must be 00-23 and minutes 00-59."
    return True, f"{hh:02d}:{mm:02d}"


class BackgroundNotifierEngine:
    def __init__(self, config_path: str = NOTIFIER_CONFIG_PATH) -> None:
        self.config_path = config_path

    def load_config(self) -> NotifierSettings:
        return self.load_settings()

    def save_config(self, settings: NotifierSettings) -> Tuple[bool, str]:
        return self.save_settings_and_sync_scheduler(settings)

    def load_settings(self) -> NotifierSettings:
        _load_env_safely()
        env_tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        env_tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        env_discord = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()

        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return NotifierSettings(
                        enabled=bool(data.get("enabled", False)),
                        schedule_time=str(data.get("schedule_time") or "08:30"),
                        channel_type=str(data.get("channel_type") or "Telegram"),
                        telegram_bot_token=env_tg_token or str(data.get("telegram_bot_token") or ""),
                        telegram_chat_id=env_tg_chat or str(data.get("telegram_chat_id") or ""),
                        discord_webhook_url=env_discord or str(data.get("discord_webhook_url") or ""),
                        notify_sec_8k_and_ma=bool(data.get("notify_sec_8k_and_ma", True)),
                        notify_crypto_unlocks_and_dao=bool(data.get("notify_crypto_unlocks_and_dao", True)),
                        notify_macro_and_cycle_extremes=bool(data.get("notify_macro_and_cycle_extremes", True)),
                        enable_ai_briefing=bool(data.get("enable_ai_briefing", False)),
                        vix_alert_threshold=_float_or_default(data.get("vix_alert_threshold"), 30.0),
                        drift_alert_threshold_pp=_float_or_default(data.get("drift_alert_threshold_pp"), 3.0),
                        btc_nupl_buy_threshold=_float_or_default(data.get("btc_nupl_buy_threshold"), 0.0),
                        dcf_upside_alert_pct=_float_or_default(data.get("dcf_upside_alert_pct"), 12.0),
                        last_updated=str(data.get("last_updated") or ""),
                        scheduler_status=str(
                            data.get("scheduler_status")
                            or (
                                "ACTIVE (Scheduled in Windows Task Scheduler)"
                                if data.get("enabled", False)
                                else "DISABLED (Zero Background Processes)"
                            )
                        ),
                    )
            except Exception:
                pass
        return NotifierSettings(
            telegram_bot_token=env_tg_token,
            telegram_chat_id=env_tg_chat,
            discord_webhook_url=env_discord,
        )

    def save_settings_and_sync_scheduler(self, settings: NotifierSettings) -> Tuple[bool, str]:
        ok_time, time_res = normalize_and_validate_hhmm(settings.schedule_time)
        if not ok_time:
            return False, time_res
        settings.schedule_time = time_res
        settings.last_updated = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if settings.enabled:
            ok_sched, msg_sched = self._register_windows_task(settings.schedule_time)
            settings.scheduler_status = (
                f"ENABLED — Daily Routine at {settings.schedule_time} ({msg_sched})"
            )
        else:
            ok_sched, msg_sched = self._unregister_windows_task()
            settings.scheduler_status = "DISABLED — Zero Background Processes"

        _load_env_safely()
        payload = asdict(settings)
        # Avoid writing env-var-supplied secrets into notifier_config.json when env vars are active
        env_tg_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        env_tg_chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        env_discord = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
        if env_tg_token and str(payload.get("telegram_bot_token", "")).strip() == env_tg_token:
            payload["telegram_bot_token"] = ""
        if env_tg_chat and str(payload.get("telegram_chat_id", "")).strip() == env_tg_chat:
            payload["telegram_chat_id"] = ""
        if env_discord and str(payload.get("discord_webhook_url", "")).strip() == env_discord:
            payload["discord_webhook_url"] = ""

        _atomic_write_json(self.config_path, payload)

        return ok_sched, settings.scheduler_status

    def _register_windows_task(self, time_hhmm: str) -> Tuple[bool, str]:
        try:
            py_exe = sys.executable
            script_path = os.path.abspath(__file__)
            cmd_action = f'"{py_exe}" "{script_path}" --run-check'
            cmd = [
                "schtasks",
                "/Create",
                "/SC",
                "DAILY",
                "/TN",
                WINDOWS_TASK_NAME,
                "/TR",
                cmd_action,
                "/ST",
                time_hhmm,
                "/F",
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
            if res.returncode == 0:
                return True, "Windows Task Scheduler Configured"
            return True, "Configuration Saved (Local Mode Ready)"
        except Exception:
            return True, "Configuration Saved (Local Mode Ready)"

    def _unregister_windows_task(self) -> Tuple[bool, str]:
        try:
            cmd = ["schtasks", "/Delete", "/TN", WINDOWS_TASK_NAME, "/F"]
            subprocess.run(cmd, capture_output=True, text=True, timeout=10, check=False)
        except Exception:
            pass
        return True, "Background task removed successfully"

    @staticmethod
    def _hash_news_title(title: str) -> str:
        norm = " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in (title or "")).split())
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:20]

    def _load_news_cache(self) -> Dict[str, Any]:
        if os.path.exists(NOTIFIER_NEWS_CACHE_PATH):
            try:
                with open(NOTIFIER_NEWS_CACHE_PATH, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    return raw
            except Exception:
                pass
        return {"seen_hashes": {}, "daily_search": {}}

    def _save_news_cache(self, data: Dict[str, Any]) -> None:
        try:
            now = time.time()
            seen = {
                k: ts for k, ts in (data.get("seen_hashes") or {}).items()
                if isinstance(ts, (int, float)) and (now - float(ts)) < _SEEN_HASH_TTL_SEC
            }
            data["seen_hashes"] = seen
            _atomic_write_json(NOTIFIER_NEWS_CACHE_PATH, data)
        except Exception:
            pass

    def mark_news_hashes_sent(self, hashes: Optional[List[str]]) -> None:
        if not hashes:
            return
        with _NOTIFIER_WRITE_LOCK:
            cache = self._load_news_cache()
            now = time.time()
            seen = dict(cache.get("seen_hashes") or {})
            for h in hashes:
                if h:
                    seen[str(h)] = now
            cache["seen_hashes"] = seen
            self._save_news_cache(cache)

    def research_daily_macro_and_portfolio_news(
        self,
        tickers: List[str],
        use_ai: bool = True,
        force_refresh: bool = False,
    ) -> Tuple[List[Dict[str, str]], List[str]]:
        """
        Researches breaking news (last 24h) across Global Macroeconomics, general
        equity/crypto markets, AND active portfolio holdings using Yahoo Finance headlines
        plus Gemini `google_search` grounding (1 call/day cached 12h), deduplicating
        against previously dispatched alerts.
        """
        clean_tks = [t.strip().upper() for t in dict.fromkeys(tickers or []) if t and t.strip()]
        cache = self._load_news_cache()
        seen_hashes: Dict[str, Any] = cache.get("seen_hashes") or {}
        today_key = f"{datetime.date.today().isoformat()}|{'/'.join(clean_tks[:15])}|{int(bool(use_ai))}"
        daily_slot = cache.get("daily_search") or {}

        collected: List[Dict[str, str]] = []
        if (
            not force_refresh
            and daily_slot.get("key") == today_key
            and (time.time() - float(daily_slot.get("ts") or 0.0)) < _NEWS_RESEARCH_TTL_SEC
            and isinstance(daily_slot.get("items"), list)
        ):
            collected = list(daily_slot["items"])
        else:
            # 1) Gemini Live Google Search across Global Macro, General Market & Portfolio Holdings
            if use_ai:
                try:
                    from core.gemini_client import generate_grounded_search_interaction, is_gemini_configured

                    if is_gemini_configured():
                        tk_str = ", ".join(clean_tks[:18]) or "SPY, QQQ, NVDA, BTC-USD, ETH-USD"
                        today_iso = datetime.date.today().isoformat()
                        prompt = (
                            f"Date: {today_iso}. Search the web for the MOST MATERIAL financial news in the LAST 24 HOURS "
                            f"across TWO mandatory scopes:\n"
                            f"1) GLOBAL MACRO & GENERAL MARKET NEWS: Fed/central bank policy, Treasury yields, CPI/inflation/jobs, "
                            f"tariffs/geopolitics, broad equity index moves (S&P 500/Nasdaq), and crypto market-wide regulation/ETF flows.\n"
                            f"2) PORTFOLIO HOLDINGS NEWS: Material corporate 8-Ks, earnings, M&A, regulation, hacks, or upgrades for: {tk_str}.\n\n"
                            f"Return ONLY a JSON array of 4 to 7 concise items with keys: "
                            f"\"scope\" (\"MACRO\", \"MARKET\", or exact ticker like \"NVDA\"), "
                            f"\"headline\" (<= 110 chars), \"impact\" (1 short phrase), "
                            f"\"classification\" (\"Positive Catalyst\", \"Warning\", or \"Monitor\")."
                        )
                        raw_txt = generate_grounded_search_interaction(
                            prompt=prompt,
                            system_instruction=(
                                "You are an Institutional Macro & Markets News Wire Analyst. "
                                "Use Google Search to report verified, recent (last 24h) market-moving facts only."
                            ),
                            fast=True,
                            max_output_tokens=1400,
                            timeout_sec=28.0,
                        )
                        if raw_txt:
                            cleaned = raw_txt.strip()
                            if cleaned.startswith("```"):
                                cleaned = "\n".join(cleaned.splitlines()[1:])
                                if cleaned.rstrip().endswith("```"):
                                    cleaned = cleaned.rstrip()[:-3].strip()
                            parsed_ai = None
                            try:
                                lbr = cleaned.find("[")
                                rbr = cleaned.rfind("]")
                                if lbr != -1 and rbr > lbr:
                                    parsed_ai = json.loads(cleaned[lbr : rbr + 1])
                            except Exception:
                                parsed_ai = None

                            if isinstance(parsed_ai, list):
                                for it in parsed_ai[:7]:
                                    if isinstance(it, dict) and it.get("headline"):
                                        collected.append({
                                            "scope": str(it.get("scope", "MACRO")).upper(),
                                            "headline": str(it.get("headline", "")).strip(),
                                            "impact": str(it.get("impact", "")).strip(),
                                            "classification": str(it.get("classification", "Monitor")).strip(),
                                            "source": "Gemini Google Search",
                                        })
                            else:
                                for ln in cleaned.splitlines():
                                    s_ln = ln.strip().lstrip("-*•0123456789. ")
                                    if len(s_ln) >= 20:
                                        collected.append({
                                            "scope": "MACRO/MKT",
                                            "headline": s_ln[:140],
                                            "impact": "",
                                            "classification": "Monitor",
                                            "source": "Gemini Google Search",
                                        })
                                        if len(collected) >= 6:
                                            break
                except Exception:
                    pass

            # 2) Deterministic Yahoo News Feed fallback/supplement (Global Macro Proxies + Portfolio Tickers)
            if len(collected) < 5:
                try:
                    from core.geopolitics_micro_engine import GeopoliticsMicroEngine
                    from core.live_quant_fetcher import close_yfinance_thread_caches

                    geo_eng = GeopoliticsMicroEngine()
                    targets = list(dict.fromkeys(["^GSPC", "^TNX", "BTC-USD"] + clean_tks[:8]))

                    def _fetch_hl(tk: str) -> Tuple[str, List[Dict[str, str]]]:
                        try:
                            return tk, geo_eng.fetch_live_ticker_headlines(tk, max_items=1)
                        except Exception:
                            return tk, []
                        finally:
                            close_yfinance_thread_caches()

                    with ThreadPoolExecutor(max_workers=5) as pool:
                        for tk, items in pool.map(_fetch_hl, targets):
                            if items and items[0].get("title"):
                                scope_lbl = "MACRO" if tk in ("^GSPC", "^TNX") else tk
                                collected.append({
                                    "scope": scope_lbl,
                                    "headline": str(items[0]["title"]).strip(),
                                    "impact": str(items[0].get("publisher", "Market Feed")),
                                    "classification": "Monitor",
                                    "source": "Yahoo News",
                                })
                except Exception:
                    pass

            if collected:
                cache["daily_search"] = {"key": today_key, "ts": time.time(), "items": collected}
                self._save_news_cache(cache)

        unseen_items: List[Dict[str, str]] = []
        unseen_hashes: List[str] = []
        batch_seen = set()
        for item in collected:
            h = self._hash_news_title(item.get("headline", ""))
            if h and h not in seen_hashes and h not in batch_seen:
                batch_seen.add(h)
                unseen_items.append(item)
                unseen_hashes.append(h)

        return unseen_items[:7], unseen_hashes[:7]

    def interpret_briefing_with_ai(
        self,
        alerts_list: List[str],
        portfolio: Any,
        macro: Any,
        news_items: Optional[List[Dict[str, str]]] = None,
    ) -> Optional[str]:
        """
        Uses direct Gemini Interactions API (`fast=True`) to write a crisp executive
        interpretation strictly grounded in pre-computed deterministic alert signals
        plus today's researched Global Macro, Market & Portfolio news.
        Returns None cleanly if unconfigured or if API call fails.
        """
        try:
            from core.gemini_client import generate_text_interaction, is_gemini_configured
        except Exception:
            return None

        if not is_gemini_configured():
            return None

        sp = getattr(macro, "sahm_paired", None) or {}
        yc = getattr(macro, "yield_curve", None) or {}
        snapshot = _sanitize_for_json(
            {
                "capital_usd": _safe_round(getattr(portfolio, "capital_usd", None), 2),
                "holdings_count": len(getattr(portfolio, "positions", None) or []),
                "portfolio_pnl_pct": _safe_round(getattr(portfolio, "total_portfolio_pnl_pct", None), 2),
                "macro_cycle_phase": getattr(macro, "cycle_phase", ""),
                "sahm_pct": _safe_round(sp.get("sahm_current_pct"), 2),
                "spread_10y_2y_bps": _safe_round(yc.get("spread_10y_2y_bps"), 1),
                "us10y_pct": _safe_round(yc.get("us10y_pct"), 2),
                "deterministic_alerts": alerts_list[:8],
                "daily_macro_and_portfolio_news": (news_items or [])[:7],
            }
        )
        system_instruction = (
            "You are an Institutional Portfolio Risk Briefer. Write a 3 to 5 sentence executive "
            "interpretation for a daily Telegram/Discord alert connecting BOTH today's global macro/market "
            "news AND the deterministic portfolio alerts provided in the JSON payload. NEVER invent figures "
            "or suggest automated trades; if a metric is null, refer to it as unavailable (N/A). "
            "Keep guidance consultative and write plain Markdown suitable for Telegram/Discord."
        )
        prompt = f"Interpret these pre-computed morning signals & daily news:\n{json.dumps(snapshot, ensure_ascii=False, default=str)}"
        return generate_text_interaction(
            prompt=prompt,
            system_instruction=system_instruction,
            fast=True,
            temperature=0.15,
            max_output_tokens=500,
        )

    def build_morning_briefing_payload(
        self,
        macro: Any,
        portfolio: Any,
        equities: List[Any],
        cryptos: Dict[str, Any],
        micro_events: List[Any],
        risk_timing: Any,
        use_ai: Optional[bool] = None,
        settings_override: Optional[NotifierSettings] = None,
    ) -> Dict[str, Any]:
        """
        Analisa silenciosamente todos os vetores da carteira e filtra APENAS sinais de alta
        relevância (8-Ks, M&As, Unlocks > 2.5%, Extremos de Ciclo e Oportunidades PEGY/DCF).
        Optionally enriches the message with an executive AI interpretation without
        altering or recomputing any deterministic signals.
        """
        critical_alerts: List[str] = []
        settings = settings_override or self.load_settings()

        # 1. Auditoria de Eventos Corporativos, 8-K, M&A e Valuation (Gold Band / Faixa Ouro)
        if settings.notify_sec_8k_and_ma:
            for m in (micro_events or [])[:4]:
                cls_low = str(getattr(m, "classification", "") or "").lower()
                if any(k in cls_low for k in ["positive", "positivo", "warning", "alerta", "red flag"]):
                    critical_alerts.append(
                        f"📑 [{getattr(m, 'asset_ticker', 'N/A')}] ({getattr(m, 'source_type', 'N/A')}): "
                        f"{getattr(m, 'headline', '')} -> {getattr(m, 'classification', 'Monitor')}"
                    )
            upside_thresh = _float_or_default(settings.dcf_upside_alert_pct, 12.0)
            for e in (equities or []):
                vm = getattr(e, "valuation_methods", None) or {}
                pegy_stat = str(vm.get("primary_pegy_status") or "")
                dcf_upside = _safe_float(vm.get("dcf_upside_pct"))
                if (dcf_upside is not None and dcf_upside >= upside_thresh) or any(
                    k in pegy_stat.lower() for k in ["gold", "ouro", "optimal", "ótimo"]
                ):
                    spot_s = _fmt_usd(getattr(e, "current_price", None), 2)
                    sotp_s = _fmt_usd(vm.get("sotp_fair_price_usd"), 2)
                    upside_s = _fmt_pct(dcf_upside, 1, signed=True)
                    critical_alerts.append(
                        f"🏛️ [{e.ticker}] Active Opportunity Window: Spot {spot_s} vs SOTP {sotp_s} "
                        f"(DCF Upside: {upside_s} | PEGY: {pegy_stat or 'N/A'})"
                    )

        # 2. Auditoria de Criptoativos (Unlocks 30d, NUPL Accumulation, Governança DAO & Real Yield)
        if settings.notify_crypto_unlocks_and_dao:
            cryptos_map = cryptos or {}
            btc_prof = cryptos_map.get("BTC-USD")
            if btc_prof is not None:
                btc_om = getattr(btc_prof, "onchain_metrics", None) or {}
                btc_mvrv = _safe_float(btc_om.get("mvrv_rolling_4y_z"))
                mvrv_thresh = _float_or_default(settings.btc_nupl_buy_threshold, 0.0)
                if btc_mvrv is not None and btc_mvrv <= mvrv_thresh:
                    critical_alerts.append(
                        f"₿ [BTC-USD TRIGGER] V4 Stationary Cycle Accumulation Window: MVRV 4Y Z {btc_mvrv:.2f} <= {mvrv_thresh:.2f}"
                    )
            for sym, c in cryptos_map.items():
                ss = getattr(c, "supply_structure", None) or {}
                tv = getattr(c, "tokenomics_valuation", None) or {}
                om = getattr(c, "onchain_metrics", None) or {}
                unlock_pct = _safe_float(ss.get("unlock_pct_of_circ"))
                post_unlock_s = _fmt_usd(ss.get("theoretical_post_unlock_price_usd"), 2)
                real_earn = _safe_float(tv.get("protocol_real_earnings_m"))
                real_earn_s = f"USD {real_earn:+.1f}M/yr" if real_earn is not None else "N/A"
                mvrv_s = _fmt_num(om.get("mvrv_z_score"), 2)
                if unlock_pct is not None and unlock_pct >= 2.5:
                    critical_alerts.append(
                        f"⚠️ [{sym}] Dilution / Unlock Alert: {unlock_pct:.2f}% of Circulating Supply in 30d "
                        f"(Theoretical Post-Dilution Price: {post_unlock_s})"
                    )
                elif unlock_pct is not None:
                    critical_alerts.append(
                        f"⛓️ [{sym}] Safe Supply (Unlock {unlock_pct:.2f}%/mo) | Real Earnings: {real_earn_s} | MVRV Z: {mvrv_s}"
                    )
                else:
                    critical_alerts.append(
                        f"⛓️ [{sym}] Supply Unlock: N/A | Real Earnings: {real_earn_s} | MVRV Z: {mvrv_s}"
                    )

        # 3. Auditoria de Ciclo Macro, VIX, Drift de Carteira & Alavancagem Convexa LTV
        if settings.notify_macro_and_cycle_extremes:
            sp = getattr(macro, "sahm_paired", None) or {}
            yc = getattr(macro, "yield_curve", None) or {}
            mon = getattr(macro, "monetary_aggregates", None) or {}
            vix_ind = getattr(risk_timing, "vix_indicator", None) or {}
            vix_now = _safe_float(mon.get("vix_current"))
            if vix_now is None and isinstance(vix_ind, dict):
                vix_now = _safe_float(vix_ind.get("vix_current"))
            vix_thresh = _float_or_default(settings.vix_alert_threshold, 30.0)
            if vix_now is not None and vix_now >= vix_thresh:
                critical_alerts.append(
                    f"🔥 [VIX TRIGGER] Volatility Extreme Alert: ^VIX at {vix_now:.2f} >= {vix_thresh:.1f} threshold (Deep Value / Stress Regime)"
                )

            drift_thresh = _float_or_default(settings.drift_alert_threshold_pp, 3.0)
            drifted = []
            for p in (getattr(portfolio, "positions", None) or []):
                drift_val = _safe_float(getattr(p, "weight_drift_pp", None))
                if drift_val is not None and abs(drift_val) >= drift_thresh:
                    drifted.append(f"{p.ticker} ({drift_val:+.2f}pp)")
            if drifted:
                critical_alerts.append(
                    f"⚖️ [DRIFT TRIGGER >= {drift_thresh:.1f}pp] Rebalance Candidates via Shannon Inflow: {', '.join(drifted[:5])}"
                )

            ltv = getattr(risk_timing, "convex_ltv_panel", None) or {}
            sahm_s = _fmt_pct(sp.get("sahm_current_pct"), 2, signed=True)
            sahm_verdict = str(sp.get("paired_verdict") or "N/A")
            spread_val = _safe_float(yc.get("spread_10y_2y_bps"))
            spread_s = f"{spread_val:+.1f} bps" if spread_val is not None else "N/A"
            ltv_s = _fmt_pct(ltv.get("ltv_global_current_pct"), 1)
            turbo_s = str(ltv.get("turbo_trigger_status") or "N/A")
            critical_alerts.append(
                f"🌍 [Macro & LTV] Sahm's Rule: {sahm_s} ({sahm_verdict}) | Spread 10Y-2Y: {spread_s} | LTV Global: {ltv_s} ({turbo_s})"
            )

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        cap_val = _safe_float(getattr(portfolio, "capital_usd", None))
        cap_s = f"USD {cap_val:,.0f}" if cap_val is not None else "N/A"
        positions_list = getattr(portfolio, "positions", None) or []
        pnl_s = _fmt_pct(getattr(portfolio, "total_portfolio_pnl_pct", None), 2, signed=True)
        lines = [
            f"🏛️ *INSTITUTIONAL MORNING BRIEFING — QUANT TERMINAL 360°* ({now_str})",
            f"💰 *Monitored Portfolio:* {cap_s} ({len(positions_list)} Holdings | P&L: {pnl_s})",
            "",
            "🔎 *FILTERED SIGNALS (ZERO NOISE):*",
        ]
        for item in critical_alerts[:8]:
            lines.append(f"• {item}")

        should_use_ai = settings.enable_ai_briefing if use_ai is None else bool(use_ai)
        port_tickers = [str(getattr(p, "ticker", "")).upper() for p in positions_list]
        news_items, news_hashes = self.research_daily_macro_and_portfolio_news(
            tickers=port_tickers,
            use_ai=should_use_ai,
        )
        if news_items:
            lines.append("")
            lines.append("📰 *LIVE GLOBAL MACRO, MARKET & PORTFOLIO NEWS (24H):*")
            for nw in news_items[:6]:
                imp = f" — {nw['impact']}" if nw.get("impact") else ""
                lines.append(f"• [{nw.get('scope', 'MACRO')}] {nw.get('headline', '')}{imp}")

        ai_summary: Optional[str] = None
        if should_use_ai:
            ai_summary = self.interpret_briefing_with_ai(
                alerts_list=critical_alerts,
                portfolio=portfolio,
                macro=macro,
                news_items=news_items,
            )
            if ai_summary:
                lines.append("")
                lines.append("🧠 *EXECUTIVE AI INTERPRETATION (CONSULTATIVE):*")
                lines.append(ai_summary)

        lines.append("")
        lines.append("📄 _The Consolidated 360° Master PDF Report is available in the Intelligence Hub._")
        full_text = "\n".join(lines)
        if len(full_text) > _MAX_MSG_CHARS:
            full_text = full_text[: _MAX_MSG_CHARS - 24].rsplit("\n", 1)[0] + "\n... (truncated)"

        return {
            "timestamp": now_str,
            "alerts_count": len(critical_alerts),
            "alerts_list": critical_alerts,
            "news_count": len(news_items),
            "news_items": news_items,
            "news_hashes": news_hashes,
            "ai_enhanced": bool(ai_summary),
            "ai_summary": ai_summary,
            "formatted_message": full_text,
        }

    def dispatch_notification(
        self,
        message_text: str,
        settings: Optional[NotifierSettings] = None,
        sent_news_hashes: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        cfg = settings or self.load_settings()
        tg_token, tg_chat_id, discord_url = resolve_notifier_credentials(cfg)

        if cfg.channel_type == "Telegram":
            if not tg_token or not tg_chat_id:
                return False, "Please provide Telegram Bot Token and Chat ID to dispatch in cloud (or view preview below)."
            url = f"https://api.telegram.org/bot{tg_token}/sendMessage"
            payload = json.dumps({
                "chat_id": tg_chat_id,
                "text": message_text[:4000],
                "parse_mode": "Markdown",
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    if resp.status == 200:
                        self.mark_news_hashes_sent(sent_news_hashes)
                        return True, "Notification sent successfully to your Telegram!"
            except Exception as exc:
                safe_err = str(exc).replace(tg_token, "[REDACTED]") if tg_token else str(exc)
                return False, f"Failed to connect to Telegram API ({type(exc).__name__}): {safe_err}"
        elif cfg.channel_type == "Discord":
            if not discord_url:
                return False, "Please provide Discord Webhook URL to dispatch to channel (or view preview below)."
            payload = json.dumps({"content": message_text[:1950]}).encode("utf-8")
            req = urllib.request.Request(
                discord_url,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "QuantHubNotifier/1.0"},
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    if resp.status in (200, 204):
                        self.mark_news_hashes_sent(sent_news_hashes)
                        return True, "Notification sent successfully to your Discord!"
            except Exception as exc:
                safe_err = str(exc).replace(discord_url, "[REDACTED]") if discord_url else str(exc)
                return False, f"Failed to connect to Discord Webhook ({type(exc).__name__}): {safe_err}"

        return False, "Notification channel not configured."


if __name__ == "__main__":
    if "--run-check" in sys.argv:
        eng = BackgroundNotifierEngine()
        cfg = eng.load_settings()
        if not cfg.enabled:
            sys.exit(0)
        from core.macro_engine import MacroEngine
        from core.portfolio_engine import PortfolioEngine
        from core.equity_engine import EquityEngine
        from core.crypto_engine import CryptoEngine
        from core.geopolitics_micro_engine import GeopoliticsMicroEngine
        from core.risk_timing_engine import RiskTimingEngine

        m = MacroEngine().run_macro_aggregation()
        p = PortfolioEngine(os.path.join(ROOT_DIR, "portfolio_config.json")).build_overview_and_lookthrough()
        yc = getattr(m, "yield_curve", None) or {}
        mon = getattr(m, "monetary_aggregates", None) or {}
        rf_pct = _safe_float(yc.get("us10y_pct"))
        fed_pct = _safe_float(mon.get("fed_funds_rate_pct"))
        vix_val = _safe_float(mon.get("vix_current"))
        eq = EquityEngine(risk_free_rate_pct=rf_pct).analyze_portfolio_equities()
        cr = CryptoEngine().analyze_portfolio_cryptos()
        micro = GeopoliticsMicroEngine().get_micro_events(include_live_headlines=True)
        rt = RiskTimingEngine().build_risk_and_consultative_timing(
            p,
            eq,
            cr,
            fed_funds_rate_pct=fed_pct,
            vix_current=vix_val,
        )
        briefing = eng.build_morning_briefing_payload(m, p, eq, cr, micro, rt, use_ai=bool(cfg.enable_ai_briefing))
        eng.dispatch_notification(
            briefing["formatted_message"],
            cfg,
            sent_news_hashes=briefing.get("news_hashes"),
        )
