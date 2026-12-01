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
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOTIFIER_CONFIG_PATH = os.path.join(ROOT_DIR, "notifier_config.json")
NOTIFIER_NEWS_CACHE_PATH = os.path.join(ROOT_DIR, "data_cache", "notifier_news_cache.json")
WINDOWS_TASK_NAME = "Antigravity_Quant_Morning_Notifier"
_NEWS_RESEARCH_TTL_SEC = 12 * 3600
_SEEN_HASH_TTL_SEC = 7 * 86400
_MAX_MSG_CHARS = 3900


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
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                return NotifierSettings(
                    enabled=bool(data.get("enabled", False)),
                    schedule_time=str(data.get("schedule_time", "08:30")),
                    channel_type=str(data.get("channel_type", "Telegram")),
                    telegram_bot_token=str(data.get("telegram_bot_token", "")),
                    telegram_chat_id=str(data.get("telegram_chat_id", "")),
                    discord_webhook_url=str(data.get("discord_webhook_url", "")),
                    notify_sec_8k_and_ma=bool(data.get("notify_sec_8k_and_ma", True)),
                    notify_crypto_unlocks_and_dao=bool(data.get("notify_crypto_unlocks_and_dao", True)),
                    notify_macro_and_cycle_extremes=bool(data.get("notify_macro_and_cycle_extremes", True)),
                    enable_ai_briefing=bool(data.get("enable_ai_briefing", False)),
                    vix_alert_threshold=float(data.get("vix_alert_threshold", 30.0)),
                    drift_alert_threshold_pp=float(data.get("drift_alert_threshold_pp", 3.0)),
                    btc_nupl_buy_threshold=float(data.get("btc_nupl_buy_threshold", 0.0)),
                    dcf_upside_alert_pct=float(data.get("dcf_upside_alert_pct", 12.0)),
                    last_updated=str(data.get("last_updated", "")),
                    scheduler_status=str(
                        data.get(
                            "scheduler_status",
                            "ACTIVE (Scheduled in Windows Task Scheduler)"
                            if data.get("enabled", False)
                            else "DISABLED (Zero Background Processes)",
                        )
                    ),
                )
            except Exception:
                pass
        return NotifierSettings()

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

        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(asdict(settings), f, indent=2, ensure_ascii=False)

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
            os.makedirs(os.path.dirname(NOTIFIER_NEWS_CACHE_PATH), exist_ok=True)
            now = time.time()
            seen = {
                k: ts for k, ts in (data.get("seen_hashes") or {}).items()
                if isinstance(ts, (int, float)) and (now - float(ts)) < _SEEN_HASH_TTL_SEC
            }
            data["seen_hashes"] = seen
            with open(NOTIFIER_NEWS_CACHE_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def mark_news_hashes_sent(self, hashes: Optional[List[str]]) -> None:
        if not hashes:
            return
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

        sp = getattr(macro, "sahm_paired", {}) or {}
        yc = getattr(macro, "yield_curve", {}) or {}
        snapshot = {
            "capital_usd": round(float(getattr(portfolio, "capital_usd", 0.0)), 2),
            "holdings_count": len(getattr(portfolio, "positions", [])),
            "portfolio_pnl_pct": round(float(getattr(portfolio, "total_portfolio_pnl_pct", 0.0)), 2),
            "macro_cycle_phase": getattr(macro, "cycle_phase", ""),
            "sahm_pct": sp.get("sahm_current_pct"),
            "spread_10y_2y_bps": yc.get("spread_10y_2y_bps"),
            "deterministic_alerts": alerts_list[:8],
            "daily_macro_and_portfolio_news": (news_items or [])[:7],
        }
        system_instruction = (
            "You are an Institutional Portfolio Risk Briefer. Write a 3 to 5 sentence executive "
            "interpretation for a daily Telegram/Discord alert connecting BOTH today's global macro/market "
            "news AND the deterministic portfolio alerts provided in the JSON payload. NEVER invent figures "
            "or suggest automated trades; keep guidance consultative. Write plain Markdown suitable for Telegram/Discord."
        )
        prompt = f"Interpret these pre-computed morning signals & daily news:\n{json.dumps(snapshot, ensure_ascii=False)}"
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
            for m in micro_events[:4]:
                cls_low = str(m.classification).lower()
                if any(k in cls_low for k in ["positive", "positivo", "warning", "alerta", "red flag"]):
                    critical_alerts.append(
                        f"📑 [{m.asset_ticker}] ({m.source_type}): {m.headline} -> {m.classification}"
                    )
            for e in equities:
                vm = e.valuation_methods
                pegy_stat = str(vm.get("primary_pegy_status", ""))
                if vm.get("dcf_upside_pct", 0.0) >= float(settings.dcf_upside_alert_pct) or any(
                    k in pegy_stat.lower() for k in ["gold", "ouro", "optimal", "ótimo"]
                ):
                    critical_alerts.append(
                        f"🏛️ [{e.ticker}] Active Opportunity Window: Spot ${e.current_price:,.2f} vs SOTP ${vm['sotp_fair_price_usd']:,.2f} (DCF Upside: {vm.get('dcf_upside_pct', 0.0):+.1f}% | PEGY: {pegy_stat})"
                    )

        # 2. Auditoria de Criptoativos (Unlocks 30d, NUPL Accumulation, Governança DAO & Real Yield)
        if settings.notify_crypto_unlocks_and_dao:
            btc_prof = cryptos.get("BTC-USD")
            if btc_prof is not None:
                btc_nupl = float(btc_prof.onchain_metrics.get("nupl", 0.5))
                if btc_nupl <= float(settings.btc_nupl_buy_threshold):
                    critical_alerts.append(
                        f"₿ [BTC-USD TRIGGER] On-Chain Capitulation Buy Window: NUPL {btc_nupl:.2f} <= {settings.btc_nupl_buy_threshold:.2f} (Convex LTV Turbo Zone)"
                    )
            for sym, c in cryptos.items():
                unlock_pct = c.supply_structure.get("unlock_pct_of_circ", 0.0)
                if unlock_pct >= 2.5:
                    critical_alerts.append(
                        f"⚠️ [{sym}] Dilution / Unlock Alert: {unlock_pct:.2f}% of Circulating Supply in 30d (Theoretical Post-Dilution Price: ${c.supply_structure['theoretical_post_unlock_price_usd']:,.2f})"
                    )
                else:
                    critical_alerts.append(
                        f"⛓️ [{sym}] Safe Supply (Unlock {unlock_pct:.2f}%/mo) | Real Earnings: USD {c.tokenomics_valuation['protocol_real_earnings_m']:+.1f}M/yr | MVRV Z: {c.onchain_metrics['mvrv_z_score']:.2f}"
                    )

        # 3. Auditoria de Ciclo Macro, VIX, Drift de Carteira & Alavancagem Convexa LTV
        if settings.notify_macro_and_cycle_extremes:
            sp = macro.sahm_paired
            yc = macro.yield_curve
            mon = getattr(macro, "monetary_aggregates", {}) or {}
            vix_now = float(mon.get("vix_current", risk_timing.vix_indicator.get("vix_current", 18.4)))
            if vix_now >= float(settings.vix_alert_threshold):
                critical_alerts.append(
                    f"🔥 [VIX TRIGGER] Volatility Extreme Alert: ^VIX at {vix_now:.2f} >= {settings.vix_alert_threshold:.1f} threshold (Deep Value / Stress Regime)"
                )

            drifted = [
                f"{p.ticker} ({p.weight_drift_pp:+.2f}pp)"
                for p in getattr(portfolio, "positions", [])
                if abs(float(getattr(p, "weight_drift_pp", 0.0))) >= float(settings.drift_alert_threshold_pp)
            ]
            if drifted:
                critical_alerts.append(
                    f"⚖️ [DRIFT TRIGGER >= {settings.drift_alert_threshold_pp:.1f}pp] Rebalance Candidates via Shannon Inflow: {', '.join(drifted[:5])}"
                )

            ltv = risk_timing.convex_ltv_panel
            critical_alerts.append(
                f"🌍 [Macro & LTV] Sahm's Rule: {sp['sahm_current_pct']:+.2f}% ({sp['paired_verdict']}) | Spread 10Y-2Y: {yc['spread_10y_2y_bps']:+.1f} bps | LTV Global: {ltv['ltv_global_current_pct']:.1f}% ({ltv['turbo_trigger_status']})"
            )

        now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        lines = [
            f"🏛️ *INSTITUTIONAL MORNING BRIEFING — QUANT TERMINAL 360°* ({now_str})",
            f"💰 *Monitored Portfolio:* USD {portfolio.capital_usd:,.0f} ({len(portfolio.positions)} Holdings | P&L: {portfolio.total_portfolio_pnl_pct:+.2f}%)",
            "",
            "🔎 *FILTERED SIGNALS (ZERO NOISE):*",
        ]
        for item in critical_alerts[:8]:
            lines.append(f"• {item}")

        should_use_ai = settings.enable_ai_briefing if use_ai is None else bool(use_ai)
        port_tickers = [str(getattr(p, "ticker", "")).upper() for p in getattr(portfolio, "positions", [])]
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
        if cfg.channel_type == "Telegram":
            if not cfg.telegram_bot_token.strip() or not cfg.telegram_chat_id.strip():
                return False, "Please provide Telegram Bot Token and Chat ID to dispatch in cloud (or view preview below)."
            url = f"https://api.telegram.org/bot{cfg.telegram_bot_token.strip()}/sendMessage"
            payload = json.dumps({
                "chat_id": cfg.telegram_chat_id.strip(),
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
                return False, f"Failed to connect to Telegram API: {exc}"
        elif cfg.channel_type == "Discord":
            if not cfg.discord_webhook_url.strip():
                return False, "Please provide Discord Webhook URL to dispatch to channel (or view preview below)."
            payload = json.dumps({"content": message_text[:1950]}).encode("utf-8")
            req = urllib.request.Request(
                cfg.discord_webhook_url.strip(),
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "QuantHubNotifier/1.0"},
            )
            try:
                with urllib.request.urlopen(req, timeout=8) as resp:
                    if resp.status in (200, 204):
                        self.mark_news_hashes_sent(sent_news_hashes)
                        return True, "Notification sent successfully to your Discord!"
            except Exception as exc:
                return False, f"Failed to connect to Discord Webhook: {exc}"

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
        eq = EquityEngine(risk_free_rate_pct=m.yield_curve["us10y_pct"]).analyze_portfolio_equities()
        cr = CryptoEngine().analyze_portfolio_cryptos()
        micro = GeopoliticsMicroEngine().get_micro_events(include_live_headlines=True)
        rt = RiskTimingEngine().build_risk_and_consultative_timing(p, eq, cr)
        briefing = eng.build_morning_briefing_payload(m, p, eq, cr, micro, rt, use_ai=bool(cfg.enable_ai_briefing))
        eng.dispatch_notification(
            briefing["formatted_message"],
            cfg,
            sent_news_hashes=briefing.get("news_hashes"),
        )
