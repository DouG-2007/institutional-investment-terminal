"""
MODULE 1.4 & MODULE 6: PORTFOLIO OVERVIEW, DYNAMIC PORTFOLIO MANAGER (SQLite CRUD + JSON)
& ETF LOOK-THROUGH DECOMPOSITION
- Persiste a estrutura da carteira em banco de dados local SQLite (portfolio_store.db) sincronizado
  com portfolio_config.json.
- Allows Adding, Editing, Removing assets, Normalizing Weights to 100%, and Resetting to Defaults.
- Calculates asset P&L (via Average Purchase Price), Turbo LTV eligibility, actual vs target weights, alvo
  and comprehensive Look-Through decomposition of ETFs (SPY, QQQ, SMH, ITA, and 2x QLD).
"""

from __future__ import annotations

from contextlib import closing, contextmanager
import json
import math
import os
import sqlite3
import tempfile
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional
from core.market_data import fetch_all_quotes_parallel

_PORTFOLIO_JSON_LOCK = threading.Lock()


@dataclass
class PortfolioPosition:
    ticker: str
    name: str
    category: str
    sector_vertical: str
    target_weight_pct: float
    current_weight_pct: float
    weight_drift_pp: float
    allocated_usd: float
    current_price_usd: float
    avg_buy_price_usd: float
    pnl_pct: float
    pnl_usd: float
    ltv_turbo_eligible: bool
    quantity_units: float
    role_description: str
    yield_mechanism: str
    price_source: str = "LIVE_QUOTE"  # "LIVE_QUOTE" | "AVG_COST_FALLBACK" | "UNAVAILABLE"


@dataclass
class LookThroughHolding:
    ticker: str
    company_name: str
    sector: str
    direct_weight_pct: float
    spy_indirect_pct: float
    qqq_indirect_pct: float
    smh_indirect_pct: float
    ita_indirect_pct: float
    qld_2x_indirect_pct: float
    total_indirect_pct: float
    total_effective_lookthrough_pct: float
    effective_exposure_usd: float
    overlap_sources: str


@dataclass
class PortfolioOverviewBundle:
    capital_usd: float
    total_crypto_pct: float
    total_hard_assets_pct: float
    target_weight_sum_pct: float
    is_weight_valid_100: bool
    weight_validation_message: str
    ltv_eligible_stocks_weight_pct: float
    ltv_eligible_btc_weight_pct: float
    total_portfolio_pnl_usd: float
    total_portfolio_pnl_pct: float
    effective_gross_exposure_pct: float  # Considerando o 2x do QLD
    positions: List[PortfolioPosition]
    lookthrough_holdings: List[LookThroughHolding]
    sector_exposure_summary: List[Dict[str, Any]]
    weight_sum_is_valid_100: bool = True

    def __post_init__(self) -> None:
        self.weight_sum_is_valid_100 = bool(self.is_weight_valid_100)


V4_US_ETF_REFERENCE: Dict[str, Dict[str, Any]] = {
    "SPLG": {"er_pct": 0.02, "structure": "Open-End RIC", "bucket": "Core S&P 500", "alt": "VOO / IVV (0.03%)"},
    "VOO": {"er_pct": 0.03, "structure": "Open-End RIC", "bucket": "Core S&P 500", "alt": "SPLG (0.02%)"},
    "IVV": {"er_pct": 0.03, "structure": "Open-End RIC", "bucket": "Core S&P 500", "alt": "SPLG (0.02%)"},
    "SPY": {"er_pct": 0.0945, "structure": "UIT (Legacy)", "bucket": "Core S&P 500", "alt": "SPLG (0.02%) / VOO (0.03%)"},
    "QQQM": {"er_pct": 0.15, "structure": "Open-End RIC", "bucket": "Core Nasdaq-100", "alt": "QQQ (0.18%, Open-End Dec/2025)"},
    "QQQ": {"er_pct": 0.18, "structure": "Open-End RIC (Converted Dec/2025)", "bucket": "Core Nasdaq-100", "alt": "QQQM (0.15%)"},
    "VBIL": {"er_pct": 0.06, "structure": "Open-End RIC (0–3M T-Bills)", "bucket": "Bolsa 1 Liquidity", "alt": "CLIP (0.07%) / SGOV (0.09%)"},
    "CLIP": {"er_pct": 0.07, "structure": "Open-End RIC (0–3M T-Bills)", "bucket": "Bolsa 1 Liquidity", "alt": "VBIL (0.06%) / SGOV (0.09%)"},
    "SGOV": {"er_pct": 0.09, "structure": "Open-End RIC (0–3M T-Bills)", "bucket": "Bolsa 1 Liquidity", "alt": "VBIL (0.06%) / CLIP (0.07%)"},
    "SMH": {"er_pct": 0.35, "structure": "Open-End RIC", "bucket": "Sector Semi", "alt": "SOXX (0.35%)"},
    "ITA": {"er_pct": 0.40, "structure": "Open-End RIC", "bucket": "Sector Defense", "alt": "PPA / XAR"},
    "QLD": {"er_pct": 0.95, "structure": "Leveraged 2x Daily Swap", "bucket": "Leveraged Satellite", "alt": "QQQM (1x)"},
}
BOLSA_1_TICKERS = frozenset({"VBIL", "CLIP", "SGOV"})


def compute_v4_portfolio_governance(positions: List[Any]) -> Dict[str, Any]:
    """Evaluates V4 Bolsa 1/2 segregation, Fatal Risk Clusters (<= 25–30%), Core ETF Anchor & 4-Tier Sizing."""
    bolsa_1_pct = 0.0
    core_etf_pct = 0.0
    alts_pct = 0.0
    stock_count = 0
    issuer_breaches: List[str] = []
    clusters: Dict[str, float] = {
        "Big Tech / AI / Semis": 0.0,
        "Crypto / Digital Assets": 0.0,
        "Financials / Rates": 0.0,
        "Defense / Macro / Other": 0.0,
        "Bolsa 1 T-Bills": 0.0,
    }
    for p in positions:
        tk = str(getattr(p, "ticker", None) if not isinstance(p, dict) else p.get("ticker", "")).strip().upper()
        cat = str(getattr(p, "category", None) if not isinstance(p, dict) else p.get("category", "")).upper()
        sec = str(getattr(p, "sector_vertical", None) if not isinstance(p, dict) else p.get("sector_vertical", "")).upper()
        w = float(getattr(p, "target_weight_pct", None) if not isinstance(p, dict) else p.get("target_weight_pct", 0.0) or 0.0)
        if tk in BOLSA_1_TICKERS:
            bolsa_1_pct += w
            clusters["Bolsa 1 T-Bills"] += w
            continue
        if tk in ("SPY", "SPLG", "VOO", "IVV", "QQQ", "QQQM"):
            core_etf_pct += w
        if "CRYPTO" in cat or tk.endswith("-USD"):
            clusters["Crypto / Digital Assets"] += w
            if tk != "BTC-USD":
                alts_pct += w
        elif "ETF" in cat:
            if tk in ("QQQ", "QQQM", "SMH", "QLD"):
                clusters["Big Tech / AI / Semis"] += w
            else:
                clusters["Defense / Macro / Other"] += w
        else:
            stock_count += 1
            if w > 20.0:
                issuer_breaches.append(f"{tk} ({w:.1f}% > 20% cap)")
            if sec in ("TECH_HIGH_GROWTH", "TECH_CASH_COW"):
                clusters["Big Tech / AI / Semis"] += w
            elif sec in ("FINANCIAL_BANK", "FINANCIAL_TOLLBOOTH", "INSURANCE"):
                clusters["Financials / Rates"] += w
            else:
                clusters["Defense / Macro / Other"] += w

    fatal_cluster_breaches = [f"{k}: {v:.1f}% > 30%" for k, v in clusters.items() if k != "Bolsa 1 T-Bills" and v > 30.0]
    core_anchor_ok = True if stock_count >= 20 else (core_etf_pct >= 40.0)
    return {
        "bolsa_1_pct": round(bolsa_1_pct, 2),
        "bolsa_1_floor_pct": 10.0,
        "bolsa_1_compliant": bolsa_1_pct >= 10.0,
        "core_etf_pct": round(core_etf_pct, 2),
        "individual_stock_count": stock_count,
        "core_etf_anchor_ok": core_anchor_ok,
        "alts_total_pct": round(alts_pct, 2),
        "alts_within_cap": alts_pct <= 10.0,
        "fatal_risk_clusters_pct": {k: round(v, 2) for k, v in clusters.items()},
        "fatal_cluster_breaches": fatal_cluster_breaches,
        "single_issuer_breaches": issuer_breaches,
    }


def _legacy_noop_anchor() -> None:
    pass
DEFAULT_AVG_BUY_PRICES: Dict[str, float] = {
    "BTC-USD": 54200.0,
    "ETH-USD": 2380.0,
    "SOL-USD": 118.0,
    "AAVE-USD": 112.0,
    "SPY": 495.0,
    "QQQ": 418.0,
    "SMH": 205.0,
    "ITA": 132.0,
    "QLD": 78.0,
    "AAPL": 182.0,
    "MSFT": 355.0,
    "GOOGL": 144.0,
    "AMZN": 168.0,
    "NVDA": 88.0,
    "META": 435.0,
    "V": 265.0,
    "JPM": 188.0,
    "WMT": 66.5,
    "DBSDY": 96.0,
    "ASML": 680.0,
    "TSM": 145.0,
    "MELI": 1650.0,
    "AVGO": 142.0,
    "MA": 445.0,
    "NU": 11.20,
    "MKR-USD": 1450.0,
    "SKY-USD": 1450.0,
    "VBIL": 75.0,
    "CLIP": 100.0,
    "SGOV": 100.5,
    "SPLG": 68.0,
    "QQQM": 205.0,
    "PENDLE-USD": 3.80,
    "LINK-USD": 14.20,
    "UNI-USD": 7.80,
}

# Official weights of primary holdings within each portfolio ETF (% of ETF AUM)
ETF_CONSTITUENTS_MAP: Dict[str, Dict[str, Dict[str, Any]]] = {
    "SPY": {
        "AAPL": {"name": "Apple Inc.", "sector": "Big Tech / Consumer", "weight_pct": 7.10},
        "NVDA": {"name": "NVIDIA Corporation", "sector": "Semiconductors / AI", "weight_pct": 6.80},
        "MSFT": {"name": "Microsoft Corporation", "sector": "Big Tech / Cloud", "weight_pct": 6.50},
        "AMZN": {"name": "Amazon.com Inc.", "sector": "Cloud & E-Commerce", "weight_pct": 3.80},
        "META": {"name": "Meta Platforms Inc.", "sector": "Digital Ads & AI", "weight_pct": 2.50},
        "GOOGL": {"name": "Alphabet Inc.", "sector": "Search & Cloud", "weight_pct": 3.90},
        "BRK-B": {"name": "Berkshire Hathaway Inc.", "sector": "Financials / Insurance", "weight_pct": 1.70},
        "AVGO": {"name": "Broadcom Inc.", "sector": "Semiconductors", "weight_pct": 1.65},
        "LLY": {"name": "Eli Lilly and Company", "sector": "Healthcare / Pharma", "weight_pct": 1.40},
        "JPM": {"name": "JPMorgan Chase & Co.", "sector": "Financials / Banks", "weight_pct": 1.35},
        "MA": {"name": "Mastercard Incorporated", "sector": "Financials / Payments", "weight_pct": 0.92},
        "V": {"name": "Visa Inc.", "sector": "Financials / Payments", "weight_pct": 1.05},
        "WMT": {"name": "Walmart Inc.", "sector": "Consumer / Retail", "weight_pct": 0.85},
        "XOM": {"name": "Exxon Mobil Corp.", "sector": "Energy / Commodities", "weight_pct": 1.10},
        "COST": {"name": "Costco Wholesale Corp.", "sector": "Consumer / Retail", "weight_pct": 0.80},
    },
    "QQQ": {
        "AAPL": {"name": "Apple Inc.", "sector": "Big Tech / Consumer", "weight_pct": 8.90},
        "NVDA": {"name": "NVIDIA Corporation", "sector": "Semiconductors / AI", "weight_pct": 8.40},
        "MSFT": {"name": "Microsoft Corporation", "sector": "Big Tech / Cloud", "weight_pct": 8.10},
        "AMZN": {"name": "Amazon.com Inc.", "sector": "Cloud & E-Commerce", "weight_pct": 5.20},
        "META": {"name": "Meta Platforms Inc.", "sector": "Digital Ads & AI", "weight_pct": 4.80},
        "GOOGL": {"name": "Alphabet Inc.", "sector": "Search & Cloud", "weight_pct": 5.10},
        "AVGO": {"name": "Broadcom Inc.", "sector": "Semiconductors", "weight_pct": 4.30},
        "COST": {"name": "Costco Wholesale Corp.", "sector": "Consumer / Retail", "weight_pct": 2.60},
        "NFLX": {"name": "Netflix Inc.", "sector": "Communication / Media", "weight_pct": 1.90},
        "AMD": {"name": "Advanced Micro Devices", "sector": "Semiconductors", "weight_pct": 1.60},
        "ASML": {"name": "ASML Holding N.V.", "sector": "Semiconductors / Litho", "weight_pct": 0.95},
        "MELI": {"name": "MercadoLibre Inc.", "sector": "E-Commerce & Fintech", "weight_pct": 0.72},
    },
    "SMH": {
        "NVDA": {"name": "NVIDIA Corporation", "sector": "Semiconductors / AI", "weight_pct": 20.50},
        "TSM": {"name": "Taiwan Semiconductor (TSMC)", "sector": "Semiconductors Foundry", "weight_pct": 12.80},
        "AVGO": {"name": "Broadcom Inc.", "sector": "Semiconductors", "weight_pct": 7.90},
        "AMD": {"name": "Advanced Micro Devices", "sector": "Semiconductors", "weight_pct": 4.80},
        "ASML": {"name": "ASML Holding N.V.", "sector": "Semiconductors / Litho", "weight_pct": 4.70},
        "AMAT": {"name": "Applied Materials Inc.", "sector": "Semiconductors Equip", "weight_pct": 4.40},
        "TXN": {"name": "Texas Instruments Inc.", "sector": "Semiconductors Analog", "weight_pct": 4.30},
        "QCOM": {"name": "Qualcomm Inc.", "sector": "Semiconductors Mobile", "weight_pct": 4.20},
        "MU": {"name": "Micron Technology Inc.", "sector": "Semiconductors Memory", "weight_pct": 4.10},
        "LRCX": {"name": "Lam Research Corp.", "sector": "Semiconductors Equip", "weight_pct": 4.00},
    },
    "ITA": {
        "GE": {"name": "GE Aerospace", "sector": "Aerospace & Defense", "weight_pct": 18.50},
        "RTX": {"name": "RTX Corporation (Raytheon)", "sector": "Aerospace & Defense", "weight_pct": 15.20},
        "LMT": {"name": "Lockheed Martin Corp.", "sector": "Aerospace & Defense", "weight_pct": 14.10},
        "BA": {"name": "The Boeing Company", "sector": "Aerospace & Defense", "weight_pct": 8.40},
        "NOC": {"name": "Northrop Grumman Corp.", "sector": "Aerospace & Defense", "weight_pct": 5.80},
        "GD": {"name": "General Dynamics Corp.", "sector": "Aerospace & Defense", "weight_pct": 5.50},
        "TDG": {"name": "TransDigm Group Inc.", "sector": "Aerospace & Defense", "weight_pct": 4.90},
        "LHX": {"name": "L3Harris Technologies", "sector": "Aerospace & Defense", "weight_pct": 4.50},
        "HWM": {"name": "Howmet Aerospace Inc.", "sector": "Aerospace & Defense", "weight_pct": 4.10},
    },
}


class PortfolioEngine:
    def __init__(self, config_path: str = "portfolio_config.json") -> None:
        self.config_path = config_path
        self.db_path = os.path.join(os.path.dirname(os.path.abspath(config_path)), "portfolio_store.db")
        self._init_sqlite_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_sqlite_db(self) -> None:
        """Inicializa o banco SQLite local e popula a partir do JSON se estiver vazio."""
        migrated = False
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS portfolio_assets (
                    ticker TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    sector_vertical TEXT NOT NULL,
                    target_weight_pct REAL NOT NULL,
                    avg_buy_price REAL NOT NULL,
                    ltv_turbo_eligible INTEGER NOT NULL,
                    fair_price REAL NOT NULL,
                    role_description TEXT,
                    accumulate_rule TEXT,
                    sell_rule TEXT,
                    yield_mechanism TEXT,
                    display_order INTEGER DEFAULT 999
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS leverage_liabilities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    venue_type TEXT NOT NULL,
                    collateral_bucket TEXT NOT NULL,
                    debt_usd REAL NOT NULL,
                    annual_borrow_rate_pct REAL NOT NULL,
                    liquidation_ltv_pct REAL NOT NULL DEFAULT 85.0,
                    notes TEXT DEFAULT ''
                )
                """
            )
            legacy_tables = {
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('transactions_ledger', 'portfolio_snapshots')"
                ).fetchall()
            }
            if "transactions_ledger" in legacy_tables:
                conn.execute("DROP TABLE IF EXISTS transactions_ledger")
            if "portfolio_snapshots" in legacy_tables:
                conn.execute("DROP TABLE IF EXISTS portfolio_snapshots")
            cur = conn.execute("SELECT COUNT(*) FROM portfolio_assets")
            count = cur.fetchone()[0]
            if count == 0 and os.path.exists(self.config_path):
                self._seed_sqlite_from_json_file(conn)
                migrated = False
            elif count > 0:
                migrated = False
        if migrated:
            self._sync_sqlite_to_json()

    def _migrate_legacy_framework_rules(self, conn: sqlite3.Connection) -> bool:
        """Idempotently upgrades stale pre-parity framework strings without altering weights/prices."""
        changed = False
        rows = conn.execute(
            "SELECT ticker, category, sector_vertical, accumulate_rule, sell_rule FROM portfolio_assets"
        ).fetchall()
        for tk, cat, sec, acc, sell in rows:
            new_sec = "TECH_HIGH_GROWTH" if (tk in ("NU", "GOOGL", "GOOG") and sec in ("FINANCIAL_BANK", "TECH_CASH_COW")) else sec
            new_acc, new_sell = acc or "", sell or ""
            if new_sec == "TECH_HIGH_GROWTH" and (
                "Prune Reference (50%)" in new_sell or new_sec != sec
            ):
                new_acc = "Consultative Benchmark (High-Growth): Enterprise PEGY (EV/EBIT NTM) in Gold Range (0 to 1.2x)."
                new_sell = "Consultative Structural Hold (High-Growth): 0% Valuation Pruning (exit only on thesis/moat break)."
            elif new_sec in ("TECH_CASH_COW", "FINANCIAL_TOLLBOOTH") and "> 1.6x" in new_sell:
                new_sell = new_sell.replace("> 1.6x", "> 1.4x")
            elif cat == "Crypto BTC":
                if "NUPL Reverse Cross" in new_sell or "after > 0.65" in new_sell:
                    new_sell = "Consultative Prune Reference (50%): Pi Cycle Top triggered (111d >= 2x 350d SMA)."
            elif cat == "Crypto Altcoin" and tk in ("ETH-USD", "SOL-USD"):
                if (
                    "NUPL < 0.30" in new_acc
                    or "NUPL < 0.0" in new_acc
                    or "Trailing Drawdown >= 20%" in new_sell
                    or "MVRV Z > 3.0" in new_sell
                ):
                    new_acc = "Consultative Benchmark (L1 Major): Accumulate at BTC <= 1.05x 200W SMA."
                    new_sell = "Consultative Full-Cycle Hold (L1 Major): 0% cyclical pruning or trailing stop."
            elif cat == "Crypto Altcoin":
                if "NUPL < 0.30" in new_acc or "NUPL < 0.0" in new_acc or "P/F < 10.0x" in new_acc:
                    new_acc = "Consultative Benchmark (DeFi): BTC <= 1.05x 200W SMA + Healthy P/F <= 35x & Real Earnings > 0."
                if new_sell in (
                    "Consultative Cyclical Exit Reference: BTC NUPL > 0.60 or MVRV Z > 3.0.",
                    "Consultative Cyclical Exit Reference: BTC NUPL > 0.60 or MVRV Z > 3.0 with Trailing DD >= 20%.",
                ):
                    new_sell = "Consultative 100% Cyclical Exit Reference: BTC NUPL > 0.60 or MVRV Z > 3.0 with Trailing DD >= 20%."
            if (new_sec, new_acc, new_sell) != (sec, acc, sell):
                conn.execute(
                    "UPDATE portfolio_assets SET sector_vertical = ?, accumulate_rule = ?, sell_rule = ? WHERE ticker = ?",
                    (new_sec, new_acc, new_sell, tk),
                )
                changed = True
        if changed:
            conn.commit()
        return changed

    def _seed_sqlite_from_json_file(self, conn: sqlite3.Connection) -> None:
        try:
            with open(self.config_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            assets = data.get("assets", [])
            for idx, a in enumerate(assets):
                tk = a["ticker"]
                cat = a.get("category", "Hard-Asset Stock")
                raw_fp = float(a.get("fair_price")) if a.get("fair_price") is not None else 0.0
                raw_avg_seed = a.get("avg_buy_price")
                avg_px = (
                    float(raw_avg_seed)
                    if raw_avg_seed is not None
                    else float(DEFAULT_AVG_BUY_PRICES.get(tk, raw_fp * 0.80 if raw_fp > 0 else 0.0) or 0.0)
                )
                # By default: Stocks, ETFs, and BTC are eligible for Turbo LTV; Altcoins are not
                ltv_ok = bool(a.get("ltv_turbo_eligible", cat in ("Hard-Asset Stock", "Hard-Asset ETF", "Crypto BTC")))
                conn.execute(
                    """
                    INSERT OR REPLACE INTO portfolio_assets (
                        ticker, name, category, sector_vertical, target_weight_pct,
                        avg_buy_price, ltv_turbo_eligible, fair_price,
                        role_description, accumulate_rule, sell_rule, yield_mechanism, display_order
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        tk,
                        a.get("name", tk),
                        cat,
                        a.get("sector_vertical", "OTHER"),
                        float(a.get("target_weight_pct", 2.5)),
                        avg_px,
                        1 if ltv_ok else 0,
                        raw_fp,
                        a.get("role_description", "Portfolio holding monitored under the Value Investing Framework."),
                        a.get("accumulate_rule", "Advisory Reference: Accumulate within Framework discount bands."),
                        a.get("sell_rule", "Advisory Reference: Evaluate pruning under extreme overvaluation."),
                        a.get("yield_mechanism", "Compounded value growth and cash distribution."),
                        idx,
                    ),
                )
            conn.commit()
        except Exception:
            pass

    def _sync_sqlite_to_json(self) -> None:
        """Sincroniza o estado atual do SQLite para portfolio_config.json."""
        assets = self.get_all_assets_from_db()
        crypto_w = sum(a["target_weight_pct"] for a in assets if "Crypto" in a["category"])
        hard_w = sum(a["target_weight_pct"] for a in assets if "Crypto" not in a["category"])
        payload = {
            "total_crypto_pct": round(crypto_w, 3),
            "total_hard_assets_pct": round(hard_w, 3),
            "assets": assets,
        }
        try:
            cfg_abs = os.path.abspath(self.config_path)
            cfg_dir = os.path.dirname(cfg_abs)
            with _PORTFOLIO_JSON_LOCK:
                os.makedirs(cfg_dir, exist_ok=True)
                fd, tmp_path = tempfile.mkstemp(prefix=".port_cfg_", suffix=".tmp", dir=cfg_dir)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        json.dump(payload, f, indent=2, ensure_ascii=False)
                        f.flush()
                    max_attempts = 6
                    for attempt in range(max_attempts):
                        try:
                            os.replace(tmp_path, cfg_abs)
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
        except Exception:
            pass

    def get_all_assets_from_db(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT * FROM portfolio_assets ORDER BY display_order ASC, ticker ASC"
            ).fetchall()
            out: List[Dict[str, Any]] = []
            for r in rows:
                out.append(
                    {
                        "ticker": r["ticker"],
                        "name": r["name"],
                        "category": r["category"],
                        "sector_vertical": r["sector_vertical"],
                        "target_weight_pct": float(r["target_weight_pct"]),
                        "avg_buy_price": float(r["avg_buy_price"]),
                        "ltv_turbo_eligible": bool(r["ltv_turbo_eligible"]),
                        "fair_price": float(r["fair_price"]),
                        "role_description": r["role_description"] or "",
                        "accumulate_rule": r["accumulate_rule"] or "",
                        "sell_rule": r["sell_rule"] or "",
                        "yield_mechanism": r["yield_mechanism"] or "",
                    }
                )
            return out

    def upsert_asset(
        self,
        ticker: str,
        name: str = "",
        category: str = "Tech Stock",
        sector_vertical: str = "TECH_HIGH_GROWTH",
        target_weight_pct: float = 2.5,
        avg_buy_price: float = 0.0,
        ltv_turbo_eligible: bool = True,
        fair_price: Optional[float] = None,
        role_description: Optional[str] = None,
        asset_class_ui: Optional[str] = None,
        sector_ui: Optional[str] = None,
        avg_buy_price_usd: Optional[float] = None,
        yield_mechanism: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        tk = ticker.strip().upper()

        # Handle UI class / sector translation
        if asset_class_ui:
            if asset_class_ui in ("Stock", "Ação"):
                s_low = (sector_ui or "").lower()
                if any(k in s_low for k in ["banco", "bank", "financ"]):
                    category = "Financial"
                    sector_vertical = "FINANCIAL_BANK"
                elif "cash cow" in s_low:
                    category = "Tech Stock"
                    sector_vertical = "TECH_CASH_COW"
                elif any(k in s_low for k in ["ciclic", "cíclic", "defense", "defesa", "industrial"]):
                    category = "Cyclical"
                    sector_vertical = "CYCLICAL"
                elif any(k in s_low for k in ["defensiv", "consum", "retail", "sss"]):
                    category = "Retail"
                    sector_vertical = "RETAIL"
                else:
                    category = "Tech Stock"
                    sector_vertical = "TECH_HIGH_GROWTH"
            elif asset_class_ui in ("Crypto", "Cripto"):
                s_low = (sector_ui or "").lower()
                if "btc" in tk or any(k in s_low for k in ["store of value", "soberan", "sovereign"]):
                    category = "Crypto BTC"
                    sector_vertical = "CRYPTO_SOV"
                else:
                    category = "Crypto Altcoin"
                    sector_vertical = "CRYPTO_L1_SMART"
            elif asset_class_ui == "Altcoin":
                category = "Crypto Altcoin"
                s_low = (sector_ui or "").lower()
                if any(k in s_low for k in ["defi", "rendimento", "yield"]):
                    sector_vertical = "CRYPTO_DEFI_YIELD"
                elif any(k in s_low for k in ["orac", "orác", "oracle", "interop"]):
                    sector_vertical = "CRYPTO_ORACLE"
                elif any(k in s_low for k in ["layer 2", "rollup", "l2"]):
                    sector_vertical = "CRYPTO_L2_ROLLUP"
                elif any(k in s_low for k in ["ai", "depin", "compute"]):
                    sector_vertical = "CRYPTO_AI_DEPIN"
                else:
                    sector_vertical = "CRYPTO_ALT"
            elif asset_class_ui == "ETF":
                s_low = (sector_ui or "").lower()
                if "2x" in s_low or "alavancad" in s_low:
                    category = "ETF Leveraged"
                    sector_vertical = "ETF_LEVERAGED"
                else:
                    category = "ETF Broad"
                    sector_vertical = "ETF_INDEX"

        if category in ("Crypto BTC", "Crypto Altcoin") and not tk.endswith("-USD") and "-" not in tk:
            tk = f"{tk}-USD"

        if avg_buy_price_usd is not None and avg_buy_price == 0.0:
            avg_buy_price = avg_buy_price_usd

        default_rules = {
            "TECH_HIGH_GROWTH": (
                "Advisory Reference (High-Growth): Enterprise PEGY (EV/EBIT NTM) in Gold Range (0 to 1.2x).",
                "Advisory Structural Hold (High-Growth): 0% Valuation Pruning (exit only on thesis/moat break).",
            ),
            "TECH_CASH_COW": (
                "Advisory Reference (Cash Cow): Enterprise PEGY (EV/FCF NTM) 0–1.2x + Quality Gates (Sloan/CFO).",
                "Advisory 50% Trim Reference: Enterprise PEGY (EV/FCF NTM) > 1.4x or Gross Margin deterioration.",
            ),
            "FINANCIAL_BANK": (
                "Advisory Reference (Banks): Financial PEGY 0 to 1.0x WITH P/B filter >= 1.0x.",
                "Advisory 50% Trim Reference: Financial PEGY > 1.5x.",
            ),
            "FINANCIAL_TOLLBOOTH": (
                "Advisory Reference (Cash Cow): Enterprise PEGY (EV/FCF NTM) 0–1.2x + Quality Gates.",
                "Advisory 50% Trim Reference: Enterprise PEGY (EV/FCF NTM) > 1.4x.",
            ),
            "RETAIL": (
                "Advisory Reference (Defensives): P/E & EV/EBITDA <= 0.85x Sector + Price <= 0.85x DCF (SSS & Quality Gates).",
                "Advisory 50% Trim Reference: P/E & EV/EBITDA >= 1.20x Sector OR Price >= 1.20x DCF.",
            ),
            "CYCLICAL": (
                "Advisory Reference (Cyclicals): Elevated EV/EBITDA multiple (cycle trough), Price <= 0.85x DCF + Quality Gates.",
                "Advisory 50% Trim Reference: Compressed EV/EBITDA multiple (< 0.80x) at cycle peak or Price > 1.25x DCF.",
            ),
        }
        acc_rule, sell_rule = default_rules.get(
            sector_vertical,
            (
                "Advisory Reference: Accumulate when at fundamental / on-chain discount.",
                "Advisory Reference: Partial trim during cycle euphoria / stretched valuation multiples.",
            ),
        )
        if category == "Crypto BTC":
            acc_rule = "Advisory Reference: NUPL < 0.0 OR MVRV Z <= 0.50 OR Price <= 1.05x 200W SMA."
            sell_rule = "Advisory 50% Trim Reference: Pi Cycle Top active (111d >= 2x 350d SMA)."
        elif category == "Crypto Altcoin":
            if tk in ("ETH-USD", "SOL-USD"):
                acc_rule = "Advisory Reference (L1 Major): Accumulate at BTC <= 1.05x 200W SMA."
                sell_rule = "Advisory Full-Cycle Hold (L1 Major): 0% cyclical pruning or trailing stop."
            else:
                acc_rule = "Advisory Reference (DeFi/Alt): Re-enter ONLY at BTC <= 1.05x 200W SMA + Healthy P/F <= 35x & Real Earnings > 0."
                sell_rule = "Advisory 100% Cyclical Exit Reference: BTC NUPL > 0.60 OR MVRV Z > 3.0 combined with Trailing Drawdown >= 20%."

        fp = (
            float(fair_price)
            if (fair_price is not None and float(fair_price) > 0)
            else (round(float(avg_buy_price) * 1.15, 2) if avg_buy_price and float(avg_buy_price) > 0 else 0.0)
        )
        role_desc = role_description or f"Strategic position ({category} • {sector_vertical}) monitored by Value Investing Framework."

        with self._connect() as conn:
            existing = conn.execute("SELECT display_order, yield_mechanism FROM portfolio_assets WHERE ticker = ?", (tk,)).fetchone()
            disp_order = existing[0] if existing else 500
            fallback_yield = "Eligible collateral for Convex LTV." if ltv_turbo_eligible else "Compounded value generation / Staking yield."
            final_yield = yield_mechanism if (yield_mechanism and yield_mechanism.strip()) else (existing[1] if (existing and existing[1]) else fallback_yield)
            conn.execute(
                """
                INSERT OR REPLACE INTO portfolio_assets (
                    ticker, name, category, sector_vertical, target_weight_pct,
                    avg_buy_price, ltv_turbo_eligible, fair_price,
                    role_description, accumulate_rule, sell_rule, yield_mechanism, display_order
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tk,
                    name.strip() or tk,
                    category,
                    sector_vertical,
                    round(float(target_weight_pct), 3),
                    round(float(avg_buy_price), 4),
                    1 if ltv_turbo_eligible else 0,
                    round(float(fp), 2),
                    role_desc,
                    acc_rule,
                    sell_rule,
                    final_yield,
                    disp_order,
                ),
            )
            conn.commit()
        self._sync_sqlite_to_json()

    def get_all_assets(self):
        return self.get_all_assets_from_db()

    def delete_asset(self, ticker: Optional[str]) -> None:
        self.remove_asset(ticker)

    def remove_asset(self, ticker: Optional[str]) -> None:
        if ticker is None or not str(ticker).strip():
            return
        tk = str(ticker).strip().upper()
        with self._connect() as conn:
            conn.execute("DELETE FROM portfolio_assets WHERE ticker = ?", (tk,))
            conn.commit()
        self._sync_sqlite_to_json()

    def normalize_weights_to_100(self) -> None:
        assets = self.get_all_assets_from_db()
        total = sum(a["target_weight_pct"] for a in assets)
        if total <= 0:
            return
        with self._connect() as conn:
            running_sum = 0.0
            for idx, a in enumerate(assets):
                if idx < len(assets) - 1:
                    new_w = round((a["target_weight_pct"] / total) * 100.0, 3)
                    running_sum += new_w
                else:
                    new_w = round(max(0.0, 100.0 - running_sum), 3)
                conn.execute(
                    "UPDATE portfolio_assets SET target_weight_pct = ? WHERE ticker = ?",
                    (new_w, a["ticker"]),
                )
            conn.commit()
        self._sync_sqlite_to_json()

    def bulk_update_targets(
        self,
        updates: List[Dict[str, Any]],
        normalize_to_100: bool = False,
    ) -> int:
        """
        Batch-updates target_weight_pct, avg_buy_price, and ltv_turbo_eligible across
        portfolio_assets in a single SQLite transaction.
        """
        if not updates:
            return 0
        updated = 0
        with self._connect() as conn:
            for item in updates:
                tk = str(item.get("ticker", "")).strip().upper()
                if not tk:
                    continue
                tw = round(max(0.0, float(item.get("target_weight_pct", 0.0) or 0.0)), 3)
                avg_px = round(max(0.0, float(item.get("avg_buy_price", 0.0) or 0.0)), 4)
                ltv_int = 1 if bool(item.get("ltv_turbo_eligible", True)) else 0
                cur = conn.execute(
                    """
                    UPDATE portfolio_assets
                    SET target_weight_pct = ?, avg_buy_price = ?, ltv_turbo_eligible = ?
                    WHERE ticker = ?
                    """,
                    (tw, avg_px, ltv_int, tk),
                )
                if cur.rowcount > 0:
                    updated += 1
            conn.commit()
        if normalize_to_100:
            self.normalize_weights_to_100()
        else:
            self._sync_sqlite_to_json()
        return updated

    def get_leverage_liabilities(self) -> List[Dict[str, Any]]:
        """Returns all active manual or synced debt/leverage facilities stored in SQLite."""
        with self._connect() as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT id, name, venue_type, collateral_bucket, debt_usd,
                       annual_borrow_rate_pct, liquidation_ltv_pct, notes
                FROM leverage_liabilities
                ORDER BY debt_usd DESC, name ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_leverage_liability(
        self,
        name: str,
        venue_type: str = "Broker / TradFi",
        collateral_bucket: str = "Portfolio-Wide",
        debt_usd: float = 0.0,
        annual_borrow_rate_pct: float = 5.0,
        liquidation_ltv_pct: float = 85.0,
        notes: str = "",
    ) -> None:
        """Inserts or updates a generic debt/leverage facility without hardcoding any venue."""
        clean_name = (name or "").strip()
        if not clean_name:
            return
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO leverage_liabilities (
                    name, venue_type, collateral_bucket, debt_usd,
                    annual_borrow_rate_pct, liquidation_ltv_pct, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    venue_type = excluded.venue_type,
                    collateral_bucket = excluded.collateral_bucket,
                    debt_usd = excluded.debt_usd,
                    annual_borrow_rate_pct = excluded.annual_borrow_rate_pct,
                    liquidation_ltv_pct = excluded.liquidation_ltv_pct,
                    notes = excluded.notes
                """,
                (
                    clean_name,
                    (venue_type or "Broker / TradFi").strip(),
                    (collateral_bucket or "Portfolio-Wide").strip(),
                    round(max(0.0, float(debt_usd or 0.0)), 2),
                    round(max(0.0, float(annual_borrow_rate_pct or 0.0)), 3),
                    round(min(99.0, max(5.0, float(liquidation_ltv_pct or 85.0))), 2),
                    (notes or "").strip(),
                ),
            )
            conn.commit()

    def delete_leverage_liability(self, name: str) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            return
        with self._connect() as conn:
            conn.execute("DELETE FROM leverage_liabilities WHERE name = ?", (clean_name,))
            conn.commit()

    def compute_real_leverage_summary(
        self,
        capital_usd: float,
        positions: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        """
        Aggregates tracked debt facilities into V4 SEPARATED LEGAL SILOS (IBKR Stocks/ETFs
        vs Aave V3 Core BTC AIP 536 LT=85%) — NEVER relies on a blended global LTV for safety.
        """
        facilities = self.get_leverage_liabilities()
        total_debt_usd = sum(max(0.0, float(f.get("debt_usd", 0.0) or 0.0)) for f in facilities)
        annual_interest_usd = sum(
            max(0.0, float(f.get("debt_usd", 0.0) or 0.0))
            * (max(0.0, float(f.get("annual_borrow_rate_pct", 0.0) or 0.0)) / 100.0)
            for f in facilities
        )
        weighted_liq_num = sum(
            max(0.0, float(f.get("debt_usd", 0.0) or 0.0))
            * float(f.get("liquidation_ltv_pct", 85.0) or 85.0)
            for f in facilities
        )

        by_bucket: Dict[str, float] = {}
        ibkr_silo_debt_usd = 0.0
        aave_btc_silo_debt_usd = 0.0
        for f in facilities:
            d_u = max(0.0, float(f.get("debt_usd", 0.0) or 0.0))
            b = str(f.get("collateral_bucket") or "Portfolio-Wide")
            vt = str(f.get("venue_type") or "").upper()
            by_bucket[b] = round(by_bucket.get(b, 0.0) + d_u, 2)
            if "BTC" in b.upper() or "AAVE" in vt or "DEFI" in vt:
                aave_btc_silo_debt_usd += d_u
            else:
                ibkr_silo_debt_usd += d_u

        blended_rate = round((annual_interest_usd / total_debt_usd) * 100.0, 2) if total_debt_usd > 0 else 0.0
        weighted_liq_ltv = round(weighted_liq_num / total_debt_usd, 2) if total_debt_usd > 0 else 85.0

        mult_2x = {"QLD", "SSO", "USD", "UGL", "ROM"}
        mult_3x = {"TQQQ", "UPRO", "SOXL", "SPXL"}
        src_pos = positions if positions is not None else self.get_all_assets_from_db()
        leveraged_etf_extra_pct = 0.0
        for p in src_pos:
            tk = str(getattr(p, "ticker", None) if not isinstance(p, dict) else p.get("ticker", "")).strip().upper()
            nm = str(getattr(p, "name", None) if not isinstance(p, dict) else p.get("name", "")).lower()
            tw = float(getattr(p, "target_weight_pct", None) if not isinstance(p, dict) else p.get("target_weight_pct", 0.0) or 0.0)
            if tk in mult_3x or "3x" in nm or "3x" in tk.lower():
                leveraged_etf_extra_pct += 2.0 * tw
            elif tk in mult_2x or "2x" in nm or "2x" in tk.lower():
                leveraged_etf_extra_pct += 1.0 * tw

        cap = max(1.0, float(capital_usd or 0.0))
        net_equity_usd = round(max(0.0, float(capital_usd or 0.0) - total_debt_usd), 2)
        debt_to_nav_pct = round((total_debt_usd / cap) * 100.0, 2)
        effective_gross_exposure_pct = round(100.0 + debt_to_nav_pct + leveraged_etf_extra_pct, 2)

        return {
            "facilities": facilities,
            "facilities_count": len(facilities),
            "silo_separation_enforced": True,
            "ibkr_silo_debt_usd": round(ibkr_silo_debt_usd, 2),
            "aave_btc_silo_debt_usd": round(aave_btc_silo_debt_usd, 2),
            "total_debt_usd": round(total_debt_usd, 2),
            "annual_interest_usd": round(annual_interest_usd, 2),
            "blended_borrow_rate_pct": blended_rate,
            "weighted_liq_ltv_pct": weighted_liq_ltv,
            "aave_v3_default_lt_pct": 85.0,
            "by_collateral_bucket_usd": by_bucket,
            "leveraged_etf_extra_pct": round(leveraged_etf_extra_pct, 2),
            "debt_to_nav_pct": debt_to_nav_pct,
            "real_global_ltv_pct": debt_to_nav_pct,  # Backward-compatible informational alias (use silos for risk!)
            "net_equity_usd": net_equity_usd,
            "effective_gross_exposure_pct": effective_gross_exposure_pct,
        }

    def load_config(self) -> Dict[str, Any]:
        assets = self.get_all_assets_from_db()
        crypto_w = sum(a["target_weight_pct"] for a in assets if "Crypto" in a["category"])
        hard_w = sum(a["target_weight_pct"] for a in assets if "Crypto" not in a["category"])
        return {
            "total_crypto_pct": round(crypto_w, 3),
            "total_hard_assets_pct": round(hard_w, 3),
            "assets": assets,
        }

    def build_overview_and_lookthrough(self, capital_usd: float = 10000000.0) -> PortfolioOverviewBundle:
        cfg = self.load_config()
        assets_cfg = cfg.get("assets", [])

        tickers = [a["ticker"] for a in assets_cfg]
        live_prices: Dict[str, float] = {}
        if tickers:
            try:
                live_prices = fetch_all_quotes_parallel(tickers)
            except Exception:
                pass

        positions: List[PortfolioPosition] = []
        etf_weights: Dict[str, float] = {}
        direct_stock_weights: Dict[str, Dict[str, Any]] = {}

        target_weight_sum = round(sum(float(a.get("target_weight_pct", 0.0)) for a in assets_cfg), 3)
        diff_100 = round(target_weight_sum - 100.0, 3)
        is_valid_100 = abs(diff_100) <= 0.05
        if is_valid_100:
            weight_msg = f"✅ BALANCED PORTFOLIO: Target Weight Sum at {target_weight_sum:.2f}% (100.00% Fully Allocated)"
        elif diff_100 > 0:
            weight_msg = f"⚠️ OVER-ALLOCATION WARNING: Target Weight Sum at {target_weight_sum:.2f}% (+{diff_100:.2f}% over 100%)"
        else:
            weight_msg = f"⚠️ UNDER-ALLOCATION WARNING: Target Weight Sum at {target_weight_sum:.2f}% ({abs(diff_100):.2f}% short of 100%)"

        # Compute organic mark-to-market dollar value and drift from target weights & cost basis
        precomputed: List[Dict[str, Any]] = []
        total_raw_mv = 0.0
        for a in assets_cfg:
            tk = a["ticker"]
            t_w = float(a.get("target_weight_pct", 0.0) or 0.0)
            live_px = live_prices.get(tk)
            raw_avg = a.get("avg_buy_price")
            try:
                avg_buy = float(raw_avg) if (raw_avg is not None and math.isfinite(float(raw_avg)) and float(raw_avg) > 0.0) else 0.0
            except (TypeError, ValueError):
                avg_buy = 0.0
            if avg_buy <= 0.0 and tk in DEFAULT_AVG_BUY_PRICES and (raw_avg is None):
                avg_buy = float(DEFAULT_AVG_BUY_PRICES[tk])

            has_live = False
            if live_px is not None:
                try:
                    live_f = float(live_px)
                    has_live = math.isfinite(live_f) and live_f > 0.0
                except (TypeError, ValueError):
                    has_live = False
                    live_f = 0.0
            else:
                live_f = 0.0

            if has_live:
                px = live_f
                price_source = "LIVE_QUOTE"
                if avg_buy <= 0.0:
                    avg_buy = px
                raw_mv = max(0.0, (t_w / 100.0) * capital_usd * (px / avg_buy))
            elif avg_buy > 0.0:
                px = avg_buy
                price_source = "AVG_COST_FALLBACK"
                raw_mv = max(0.0, (t_w / 100.0) * capital_usd)
            else:
                px = 0.0
                price_source = "UNAVAILABLE"
                raw_mv = max(0.0, (t_w / 100.0) * capital_usd)

            total_raw_mv += raw_mv
            precomputed.append({
                "asset": a,
                "tk": tk,
                "t_w": t_w,
                "px": px,
                "avg_buy": avg_buy,
                "raw_mv": raw_mv,
                "price_source": price_source,
            })

        ltv_eligible_stocks_w = 0.0
        ltv_eligible_btc_w = 0.0
        total_pnl_usd = 0.0
        total_cost_basis_usd = 0.0
        norm_target = target_weight_sum if target_weight_sum > 0 else 100.0

        for item in precomputed:
            a = item["asset"]
            tk = item["tk"]
            t_w = item["t_w"]
            px = item["px"]
            avg_buy = item["avg_buy"]
            raw_mv = item["raw_mv"]
            price_source = item["price_source"]

            c_w = round((raw_mv / total_raw_mv) * norm_target, 3) if total_raw_mv > 0 else round(t_w, 3)

            alloc_usd = (c_w / 100.0) * capital_usd
            if price_source == "UNAVAILABLE" or px <= 0.0:
                qty = 0.0
                cost_basis_usd = 0.0
                pnl_usd = 0.0
                pnl_pct = 0.0
            else:
                qty = alloc_usd / px
                cost_basis_usd = qty * avg_buy
                pnl_usd = alloc_usd - cost_basis_usd
                pnl_pct = ((px / avg_buy) - 1.0) * 100.0 if avg_buy > 0 else 0.0

            total_pnl_usd += pnl_usd
            total_cost_basis_usd += cost_basis_usd

            cat = str(a.get("category", "Hard-Asset Stock"))
            sec_v = str(a.get("sector_vertical", "OTHER"))
            tk_up = str(tk).strip().upper()
            is_crypto_asset = ("crypto" in cat.lower()) or ("altcoin" in cat.lower()) or tk_up.endswith("-USD")
            ltv_ok = bool(a.get("ltv_turbo_eligible", True))
            if is_crypto_asset and tk_up not in ("BTC-USD", "BTC"):
                ltv_ok = False

            if ltv_ok:
                if tk_up in ("BTC-USD", "BTC"):
                    ltv_eligible_btc_w += t_w
                elif not is_crypto_asset:
                    ltv_eligible_stocks_w += t_w

            positions.append(
                PortfolioPosition(
                    ticker=tk,
                    name=a.get("name", tk),
                    category=cat,
                    sector_vertical=sec_v,
                    target_weight_pct=round(t_w, 3),
                    current_weight_pct=round(c_w, 3),
                    weight_drift_pp=round(c_w - t_w, 3),
                    allocated_usd=round(alloc_usd, 2),
                    current_price_usd=round(px, 2),
                    avg_buy_price_usd=round(avg_buy, 2),
                    pnl_pct=round(pnl_pct, 2),
                    pnl_usd=round(pnl_usd, 2),
                    ltv_turbo_eligible=ltv_ok,
                    quantity_units=round(qty, 4),
                    role_description=a.get("role_description", ""),
                    yield_mechanism=a.get("yield_mechanism", ""),
                    price_source=price_source,
                )
            )

            if "ETF" in cat.upper():
                etf_weights[tk] = t_w
            elif "Crypto" not in cat:
                direct_stock_weights[tk] = {
                    "name": a.get("name", tk),
                    "sector": sec_v,
                    "weight": t_w,
                }

        total_pnl_pct = round((total_pnl_usd / total_cost_basis_usd) * 100.0, 2) if total_cost_basis_usd > 0 else 0.0

        # ======================================================================
        # ETF LOOK-THROUGH DECOMPOSITION (SPY, QQQ, SMH, ITA, 2x QLD + Any ETF)
        # ======================================================================
        # Overlay live ETF top holdings (%) onto a shallow copy of ETF_CONSTITUENTS_MAP
        etf_map: Dict[str, Dict[str, Dict[str, Any]]] = {
            etf_k: {c_k: dict(c_v) for c_k, c_v in c_dict.items()}
            for etf_k, c_dict in ETF_CONSTITUENTS_MAP.items()
        }
        portfolio_etfs = [ek for ek in etf_weights.keys() if ek != "QLD" and etf_weights.get(ek, 0.0) > 0]
        fetch_etfs = tuple(dict.fromkeys(["SPY", "QQQ", "SMH", "ITA", *portfolio_etfs]))
        try:
            from core.live_quant_fetcher import fetch_live_etf_constituents

            live_etf_w = fetch_live_etf_constituents(fetch_etfs)
            for etf_k, w_dict in live_etf_w.items():
                if not w_dict:
                    continue
                if etf_k not in etf_map:
                    etf_map[etf_k] = {}
                for c_tk, c_w in w_dict.items():
                    if c_tk in etf_map[etf_k]:
                        etf_map[etf_k][c_tk]["weight_pct"] = c_w
                    else:
                        etf_map[etf_k][c_tk] = {"name": c_tk, "sector": "Equity", "weight_pct": c_w}
        except Exception:
            pass

        w_spy = etf_weights.get("SPY", 0.0)
        w_qqq = etf_weights.get("QQQ", 0.0)
        w_smh = etf_weights.get("SMH", 0.0)
        w_ita = etf_weights.get("ITA", 0.0)
        w_qld = etf_weights.get("QLD", 0.0)  # QLD provides 2x daily leverage on the Nasdaq-100 (QQQ)
        extra_etfs = [ek for ek in portfolio_etfs if ek not in ("SPY", "QQQ", "SMH", "ITA")]

        # Strictly filters equities that the investor ACTUALLY owns in the portfolio
        # to highlight the overlap of ETF holdings across direct equities,
        # consolidating the residual index basket into a single summary row.
        all_lookthrough_tickers = list(direct_stock_weights.keys())

        sector_labels_map = {
            "TECH_CASH_COW": "Big Tech / Cash Cow",
            "TECH_HIGH_GROWTH": "High-Growth Tech & AI",
            "FINANCIAL_TOLLBOOTH": "Financials / Payments",
            "FINANCIAL_BANK": "Financials / Global Banks",
            "RETAIL": "Consumer / Retail",
            "CYCLICAL": "Cyclicals / Commodities",
        }

        lookthrough_list: List[LookThroughHolding] = []
        owned_spy_sum = 0.0
        owned_qqq_sum = 0.0
        owned_smh_sum = 0.0
        owned_ita_sum = 0.0
        owned_qld_sum = 0.0
        owned_extra_sums: Dict[str, float] = {ek: 0.0 for ek in extra_etfs}

        for tk in all_lookthrough_tickers:
            d_info = direct_stock_weights.get(tk)
            direct_w = d_info["weight"] if d_info else 0.0

            spy_h = etf_map["SPY"].get(tk, {}).get("weight_pct", 0.0)
            qqq_h = etf_map["QQQ"].get(tk, {}).get("weight_pct", 0.0)
            smh_h = etf_map["SMH"].get(tk, {}).get("weight_pct", 0.0)
            ita_h = etf_map["ITA"].get(tk, {}).get("weight_pct", 0.0)

            spy_ind = round(w_spy * (spy_h / 100.0), 3)
            qqq_ind = round(w_qqq * (qqq_h / 100.0), 3)
            smh_ind = round(w_smh * (smh_h / 100.0), 3)
            ita_ind = round(w_ita * (ita_h / 100.0), 3)
            qld_2x_ind = round((w_qld * 2.0) * (qqq_h / 100.0), 3)

            owned_spy_sum += spy_ind
            owned_qqq_sum += qqq_ind
            owned_smh_sum += smh_ind
            owned_ita_sum += ita_ind
            owned_qld_sum += qld_2x_ind

            extra_ind_by_etf: Dict[str, float] = {}
            for ek in extra_etfs:
                ek_h = etf_map.get(ek, {}).get(tk, {}).get("weight_pct", 0.0)
                ek_ind = round(etf_weights.get(ek, 0.0) * (ek_h / 100.0), 3)
                if ek_ind > 0:
                    owned_extra_sums[ek] += ek_ind
                    extra_ind_by_etf[ek] = ek_ind

            tot_ind = round(spy_ind + qqq_ind + smh_ind + ita_ind + qld_2x_ind + sum(extra_ind_by_etf.values()), 3)
            tot_eff = round(direct_w + tot_ind, 3)
            if tot_eff <= 0:
                continue

            name = d_info["name"] if d_info else tk
            sector = sector_labels_map.get(d_info["sector"], d_info["sector"]) if d_info else "Equity"

            sources = []
            if direct_w > 0:
                sources.append(f"Direct ({direct_w:.2f}%)")
            if spy_ind > 0:
                sources.append(f"SPY ({spy_ind:.2f}%)")
            if qqq_ind > 0:
                sources.append(f"QQQ ({qqq_ind:.2f}%)")
            if smh_ind > 0:
                sources.append(f"SMH ({smh_ind:.2f}%)")
            if ita_ind > 0:
                sources.append(f"ITA ({ita_ind:.2f}%)")
            if qld_2x_ind > 0:
                sources.append(f"QLD 2x ({qld_2x_ind:.2f}%)")
            for ek, ek_ind in extra_ind_by_etf.items():
                sources.append(f"{ek} ({ek_ind:.2f}%)")

            lookthrough_list.append(
                LookThroughHolding(
                    ticker=tk,
                    company_name=name,
                    sector=sector,
                    direct_weight_pct=round(direct_w, 3),
                    spy_indirect_pct=spy_ind,
                    qqq_indirect_pct=qqq_ind,
                    smh_indirect_pct=smh_ind,
                    ita_indirect_pct=ita_ind,
                    qld_2x_indirect_pct=qld_2x_ind,
                    total_indirect_pct=tot_ind,
                    total_effective_lookthrough_pct=tot_eff,
                    effective_exposure_usd=round((tot_eff / 100.0) * capital_usd, 2),
                    overlap_sources=" + ".join(sources),
                )
            )

        lookthrough_list.sort(key=lambda x: x.total_effective_lookthrough_pct, reverse=True)

        # Consolidated row for residual diversified ETF holdings
        rem_spy = round(max(0.0, w_spy - owned_spy_sum), 3)
        rem_qqq = round(max(0.0, w_qqq - owned_qqq_sum), 3)
        rem_smh = round(max(0.0, w_smh - owned_smh_sum), 3)
        rem_ita = round(max(0.0, w_ita - owned_ita_sum), 3)
        rem_qld = round(max(0.0, (w_qld * 2.0) - owned_qld_sum), 3)
        rem_extras = {
            ek: round(max(0.0, etf_weights.get(ek, 0.0) - owned_extra_sums.get(ek, 0.0)), 3)
            for ek in extra_etfs
        }
        rem_tot = round(rem_spy + rem_qqq + rem_smh + rem_ita + rem_qld + sum(rem_extras.values()), 3)
        if rem_tot > 0:
            rem_sources = []
            if rem_spy > 0:
                rem_sources.append(f"SPY Residual ({rem_spy:.2f}%)")
            if rem_qqq > 0:
                rem_sources.append(f"QQQ Residual ({rem_qqq:.2f}%)")
            if rem_smh > 0:
                rem_sources.append(f"SMH Residual ({rem_smh:.2f}%)")
            if rem_ita > 0:
                rem_sources.append(f"ITA Defense ({rem_ita:.2f}%)")
            if rem_qld > 0:
                rem_sources.append(f"QLD 2x Residual ({rem_qld:.2f}%)")
            for ek, rem_ek in rem_extras.items():
                if rem_ek > 0:
                    rem_sources.append(f"{ek} Residual ({rem_ek:.2f}%)")
            active_etf_labels = [
                ek for ek in ("SPY", "QQQ", "QLD", "SMH", "ITA", *extra_etfs) if etf_weights.get(ek, 0.0) > 0
            ]
            lookthrough_list.append(
                LookThroughHolding(
                    ticker="ETF-BASKET",
                    company_name="Diversified ETF Residual Basket (Index Constituents Outside Direct Holdings)",
                    sector=f"Index Diversification ({'/'.join(active_etf_labels) or 'SPY/QQQ/QLD/ITA'})",
                    direct_weight_pct=0.0,
                    spy_indirect_pct=rem_spy,
                    qqq_indirect_pct=rem_qqq,
                    smh_indirect_pct=rem_smh,
                    ita_indirect_pct=rem_ita,
                    qld_2x_indirect_pct=rem_qld,
                    total_indirect_pct=rem_tot,
                    total_effective_lookthrough_pct=rem_tot,
                    effective_exposure_usd=round((rem_tot / 100.0) * capital_usd, 2),
                    overlap_sources=" + ".join(rem_sources),
                )
            )

        btc_w = round(sum(p.target_weight_pct for p in positions if p.category == "Crypto BTC"), 2)
        alt_w = round(sum(p.target_weight_pct for p in positions if p.category == "Crypto Altcoin"), 2)
        total_crypto_pct = round(btc_w + alt_w, 2)
        total_hard_pct = round(target_weight_sum - total_crypto_pct, 2)
        eff_gross_pct = round(target_weight_sum + w_qld, 2)

        # Dynamic Look-Through Sector Consolidation
        sector_summary = [
            {
                "Sector / Look-Through Block": "Bitcoin (Sovereign Monetary Reserve PoW)",
                "Nominal Weight (%)": btc_w,
                "Effective Look-Through Exposure (%)": btc_w,
                "Financial Exposure ($)": round(capital_usd * (btc_w / 100.0), 2),
                "Primary Contributing Assets": ", ".join(f"{p.ticker} ({p.target_weight_pct:.2f}%)" for p in positions if p.category == "Crypto BTC") or "None",
            },
            {
                "Sector / Look-Through Block": "Web3 Infrastructure, Smart Contracts & DeFi",
                "Nominal Weight (%)": alt_w,
                "Effective Look-Through Exposure (%)": alt_w,
                "Financial Exposure ($)": round(capital_usd * (alt_w / 100.0), 2),
                "Primary Contributing Assets": ", ".join(f"{p.ticker} ({p.target_weight_pct:.2f}%)" for p in positions if p.category == "Crypto Altcoin") or "None",
            },
            {
                "Sector / Look-Through Block": "Big Tech, Cloud, Semiconductors & AI",
                "Nominal Weight (%)": round(sum(p.target_weight_pct for p in positions if p.sector_vertical in ("TECH_CASH_COW", "TECH_HIGH_GROWTH")) + w_qqq + w_smh + w_qld, 2),
                "Effective Look-Through Exposure (%)": round(sum(h.total_effective_lookthrough_pct for h in lookthrough_list if any(k in h.sector for k in ("Tech", "Semi", "Cloud", "Search", "Ads"))), 2),
                "Financial Exposure ($)": round(sum(h.effective_exposure_usd for h in lookthrough_list if any(k in h.sector for k in ("Tech", "Semi", "Cloud", "Search", "Ads"))), 2),
                "Primary Contributing Assets": ", ".join(f"{h.ticker} ({h.total_effective_lookthrough_pct:.2f}%)" for h in lookthrough_list[:6]),
            },
            {
                "Sector / Look-Through Block": "Financial Sector, Global Banks & Payments",
                "Nominal Weight (%)": round(sum(p.target_weight_pct for p in positions if p.sector_vertical in ("FINANCIAL_BANK", "FINANCIAL_TOLLBOOTH")), 2),
                "Effective Look-Through Exposure (%)": round(sum(h.total_effective_lookthrough_pct for h in lookthrough_list if "Financial" in h.sector), 2),
                "Financial Exposure ($)": round(sum(h.effective_exposure_usd for h in lookthrough_list if "Financial" in h.sector), 2),
                "Primary Contributing Assets": ", ".join(f"{h.ticker} ({h.total_effective_lookthrough_pct:.2f}%)" for h in lookthrough_list if "Financial" in h.sector),
            },
            {
                "Sector / Look-Through Block": "Aerospace, NATO Defense, Retail & Broad S&P",
                "Nominal Weight (%)": round(w_ita + w_spy + sum(p.target_weight_pct for p in positions if p.sector_vertical in ("RETAIL", "CYCLICAL", "OTHER") and p.category == "Hard-Asset Stock"), 2),
                "Effective Look-Through Exposure (%)": round(sum(h.total_effective_lookthrough_pct for h in lookthrough_list if not any(k in h.sector for k in ("Tech", "Semi", "Cloud", "Search", "Ads", "Financial"))), 2),
                "Financial Exposure ($)": round(sum(h.effective_exposure_usd for h in lookthrough_list if not any(k in h.sector for k in ("Tech", "Semi", "Cloud", "Search", "Ads", "Financial"))), 2),
                "Primary Contributing Assets": "ITA (Defense), WMT, SPY Core & Diversified",
            },
        ]

        return PortfolioOverviewBundle(
            capital_usd=capital_usd,
            total_crypto_pct=total_crypto_pct,
            total_hard_assets_pct=total_hard_pct,
            target_weight_sum_pct=target_weight_sum,
            is_weight_valid_100=is_valid_100,
            weight_validation_message=weight_msg,
            ltv_eligible_stocks_weight_pct=round(ltv_eligible_stocks_w, 2),
            ltv_eligible_btc_weight_pct=round(ltv_eligible_btc_w, 2),
            total_portfolio_pnl_usd=round(total_pnl_usd, 2),
            total_portfolio_pnl_pct=total_pnl_pct,
            effective_gross_exposure_pct=eff_gross_pct,
            positions=positions,
            lookthrough_holdings=lookthrough_list,
            sector_exposure_summary=sector_summary,
        )


PORTFOLIO_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "portfolio_store.db",
)


def get_portfolio_asset_tickers(
    asset_filter: str = "all",
    db_path: Optional[str] = None,
) -> List[str]:
    """
    Canonical reader of ordered tickers from `portfolio_store.db` (`portfolio_assets`),
    ensuring an absolute project-root DB path and deterministic connection cleanup.
    asset_filter: 'all' | 'equity' | 'crypto'
    """
    path = db_path or PORTFOLIO_DB_PATH
    if not os.path.exists(path):
        return []
    with closing(sqlite3.connect(path)) as conn:
        rows = conn.execute(
            "SELECT ticker, category FROM portfolio_assets ORDER BY display_order ASC"
        ).fetchall()

    out: List[str] = []
    for tk_raw, cat_raw in rows:
        tk = str(tk_raw or "").strip().upper()
        cat = str(cat_raw or "")
        if not tk:
            continue
        is_crypto = ("Crypto" in cat) or ("Altcoin" in cat) or tk.endswith("-USD")
        is_etf = "ETF" in cat
        if asset_filter == "equity":
            if not is_crypto and not is_etf:
                out.append(tk)
        elif asset_filter == "crypto":
            if is_crypto:
                out.append(tk)
        else:
            out.append(tk)
    return out
