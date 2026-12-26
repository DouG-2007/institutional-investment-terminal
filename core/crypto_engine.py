"""
MODULE 1.5 (CRYPTO): VALUE INVESTING FRAMEWORK V4 ON-CHAIN & PROTOCOL ENGINE
100% Free Public API Stack (zero mandatory paid keys):
- Stationary On-Chain Cycle: MVRV 4Y Rolling Z-Score (1,460d) & Post-2017 Percentile,
  200W SMA (<= 1.10x accumulation), STH Cost Basis, STH-SOPR & aSOPR (7d MA),
  and Composite Cycle Heat Alert (NO Pi Cycle Top, NUPL, Hash Ribbon, MMC, HODL Waves, NVT GC, Fear & Greed).
- Capital Flows: Spot ETF Net Flows (SoSoValue Open API / Farside), CEX Netflow, 30d Stablecoin Supply Change.
- Tokenomics & Protocol Economics: Adjusted TVL (DeFiLlama excluding borrowed/doublecounted/liquidstaking),
  FDV/Fees, FDV/Holder Revenue, FDV/REV (requiring contractual fee switch), Protocol Real Earnings, Real Yield.
- Supply & Unlock Pressure: MCap/FDV (>= 0.40), Team+VC 30d Unlocks / ±2% Spot Depth (T-30d), Post-Unlock Price.
- Free Multi-Venue Derivatives (ex-CME): Binance (8h ×1095) + Bybit (4h/8h) + Hyperliquid (1h ×8760)
  OI-Weighted Funding APR & Perp OI (ex-CME) / MCap.
- DeFi Security & Lending: DeFiSafety (>= 75%), L2Beat Stage (>= 1), Timelock (>= 24–48h),
  Multisig (>= 4/7), Immunefi, Aave V3 Ethereum Core AIP 536 (WBTC/cbBTC LT=85%, LTV=81%, Util < 90% kink).
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass, field
import math
from typing import Any, Dict, List, Optional
import numpy as np
import pandas as pd
import yfinance as yf
from core.market_data import fetch_all_quotes_parallel, fetch_single_quote


def _is_num(val: Any) -> bool:
    return val is not None and not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val))


def _opt_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def normalize_crypto_symbol(symbol: str) -> str:
    """Canonicalizes legacy aliases (e.g. MKR / MKR-USD -> SKY-USD)."""
    s = (symbol or "").strip().upper()
    if not s:
        return ""
    if s in ("MKR", "MKR-USD"):
        return "SKY-USD"
    return s if "-" in s else f"{s}-USD"


@dataclass
class CryptoFullProfile:
    symbol: str
    name: str
    category: str
    spot_price_usd: Optional[float]
    market_cap_b: Optional[float]
    fdv_b: Optional[float]
    circulating_supply_m: Optional[float]
    max_supply_m: Optional[float]
    circulating_pct: Optional[float]
    # Stationary On-Chain Cycle
    onchain_metrics: Dict[str, Any]
    # Capital Flows (Spot ETF Flows, CEX Netflow, Stablecoin 30d)
    capital_flows: Dict[str, Any]
    # Tokenomics & Real Protocol Economics
    tokenomics_valuation: Dict[str, Any]
    # Supply Structure & Unlock / ±2% Spot Depth
    supply_structure: Dict[str, Any]
    # Free Multi-Venue Derivatives (ex-CME)
    derivatives_sentiment: Dict[str, Any]
    # DeFi Security, L2Beat & Aave V3 Core AIP 536 Risk Params
    security_defi: Dict[str, Any] = field(default_factory=dict)
    # Time series for diagnostics
    chart_series: Dict[str, pd.Series] = field(default_factory=dict)
    telemetry_sources: Dict[str, str] = field(default_factory=dict)
    unavailable_metrics: List[str] = field(default_factory=list)
    data_source: str = "STATIC_KB_REFERENCE"


CRYPTO_FUNDAMENTAL_KB: Dict[str, Dict[str, Any]] = {
    "BTC-USD": {
        "name": "Bitcoin Network (Layer-1 PoW)",
        "category": "Sovereign Monetary Store of Value",
        "default_px": 89500.0,
        "circ_m": 19.78,
        "max_m": 21.00,
        "circ_pct": 94.2,
        "mvrv_rolling_4y_z": 1.35,
        "mvrv_post2017_pct": 64.0,
        "asopr_7d_ma": 1.032,
        "sth_sopr_7d_ma": 1.018,
        "sth_cost_basis_usd": 78500.0,
        "sma_200w": 44200.0,
        "exchange_inflow_btc_24h": 18450.0,
        "stablecoin_netflow_24h_m": +485.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.68,
        "nvm_trend": "Organic monetary settlement adoption",
        "protocol_fees_annual_m": 1950.0,
        "token_issuance_annual_m": 14600.0,
        "protocol_real_earnings_m": -12650.0,  # PoW security budget
        "holder_revenue_annual_m": 0.0,
        "has_contractual_fee_switch": False,
        "apr_staking_pct": 0.0,
        "token_inflation_pct": 0.83,
        "real_yield_pct": -0.83,
        "tvl_b": 4.85,
        "adjusted_tvl_b": 4.85,
        "tx_vol_24h_b": 38.5,
        "monthly_unlock_m": 0.0135,
        "unlock_pct_of_circ": 0.07,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "100% Competitive PoW Miners (Zero VCs / Zero Team)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 39.5,
        "funding_rate_8h_pct": 0.010,
        "defisafety_score_pct": None,
        "l2beat_stage": "N/A (Sovereign L1 PoW)",
        "timelock_hours": None,
        "multisig_threshold": "Decentralized PoW / BIP Consensus",
        "immunefi_active": False,
    },
    "ETH-USD": {
        "name": "Ethereum Network (Layer-1 PoS)",
        "category": "Global Settlement Layer & Smart Contracts",
        "default_px": 2950.0,
        "circ_m": 120.42,
        "max_m": 120.42,
        "circ_pct": 100.0,
        "mvrv_rolling_4y_z": 0.72,
        "mvrv_post2017_pct": 48.0,
        "asopr_7d_ma": 1.014,
        "sth_sopr_7d_ma": 1.005,
        "sth_cost_basis_usd": 2740.0,
        "sma_200w": 2280.0,
        "exchange_inflow_btc_24h": 145000.0,
        "stablecoin_netflow_24h_m": +310.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.54,
        "nvm_trend": "Active L1 + L2 Blob expansion outpaces spot price",
        "protocol_fees_annual_m": 3080.0,
        "token_issuance_annual_m": 2410.0,
        "protocol_real_earnings_m": +670.0,
        "holder_revenue_annual_m": 1850.0,  # EIP-1559 burn
        "has_contractual_fee_switch": True,
        "apr_staking_pct": 3.45,
        "token_inflation_pct": 0.05,
        "real_yield_pct": +3.40,
        "tvl_b": 64.5,
        "adjusted_tvl_b": 54.0,
        "tx_vol_24h_b": 19.2,
        "monthly_unlock_m": 0.0,
        "unlock_pct_of_circ": 0.00,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "Zero VC Unlocks (EIP-1559 Structural Base Fee Burn)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 14.8,
        "funding_rate_8h_pct": 0.0095,
        "defisafety_score_pct": None,
        "l2beat_stage": "N/A (Settlement L1)",
        "timelock_hours": None,
        "multisig_threshold": "Decentralized PoS / EIP Consensus",
        "immunefi_active": True,
    },
    "SOL-USD": {
        "name": "Solana Network (High-Throughput L1)",
        "category": "Monolithic High-Throughput Execution & Retail DEX",
        "default_px": 188.0,
        "circ_m": 472.0,
        "max_m": 588.0,
        "circ_pct": 80.3,
        "mvrv_rolling_4y_z": 1.15,
        "mvrv_post2017_pct": 59.0,
        "asopr_7d_ma": 1.028,
        "sth_sopr_7d_ma": 1.012,
        "sth_cost_basis_usd": 162.0,
        "sma_200w": 74.5,
        "exchange_inflow_btc_24h": 920000.0,
        "stablecoin_netflow_24h_m": +145.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.49,
        "nvm_trend": "Strong DAU & DEX volume expansion",
        "protocol_fees_annual_m": 1920.0,
        "token_issuance_annual_m": 1680.0,
        "protocol_real_earnings_m": +240.0,
        "holder_revenue_annual_m": 480.0,
        "has_contractual_fee_switch": True,
        "apr_staking_pct": 7.15,
        "token_inflation_pct": 4.80,
        "real_yield_pct": +2.35,
        "tvl_b": 8.20,
        "adjusted_tvl_b": 7.10,
        "tx_vol_24h_b": 8.9,
        "monthly_unlock_m": 1.85,
        "unlock_pct_of_circ": 0.39,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "Stakers & Final Institutional Vesting (< 0.5%/mo)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 3.85,
        "funding_rate_8h_pct": 0.0120,
        "defisafety_score_pct": None,
        "l2beat_stage": "N/A (Monolithic L1)",
        "timelock_hours": None,
        "multisig_threshold": "SIMD Validator Governance",
        "immunefi_active": True,
    },
    "AAVE-USD": {
        "name": "Aave Protocol V3 (DeFi Lending)",
        "category": "Decentralized Banking Infrastructure & Liquidity",
        "default_px": 172.0,
        "circ_m": 14.95,
        "max_m": 16.00,
        "circ_pct": 93.4,
        "mvrv_rolling_4y_z": 0.52,
        "mvrv_post2017_pct": 42.0,
        "asopr_7d_ma": 1.010,
        "sth_sopr_7d_ma": None,
        "sth_cost_basis_usd": None,
        "sma_200w": 112.0,
        "exchange_inflow_btc_24h": 42000.0,
        "stablecoin_netflow_24h_m": +85.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.42,
        "nvm_trend": "TVL and GHO borrowing expanding",
        "protocol_fees_annual_m": 475.0,
        "token_issuance_annual_m": 28.0,
        "protocol_real_earnings_m": +78.5,
        "holder_revenue_annual_m": 106.5,
        "has_contractual_fee_switch": True,
        "apr_staking_pct": 6.40,
        "token_inflation_pct": 1.10,
        "real_yield_pct": +5.30,
        "tvl_b": 21.8,
        "adjusted_tvl_b": 14.2,
        "tx_vol_24h_b": 1.45,
        "monthly_unlock_m": 0.012,
        "unlock_pct_of_circ": 0.08,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "Aave DAO Ecosystem Reserve (~93.4% circulating)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.19,
        "funding_rate_8h_pct": 0.0085,
        "defisafety_score_pct": 95.0,
        "l2beat_stage": "N/A (Multi-Chain DeFi)",
        "timelock_hours": 24,
        "multisig_threshold": "On-chain Governance V3 (a.DI)",
        "immunefi_active": True,
    },
    "SKY-USD": {
        "name": "Sky Protocol (formerly MakerDAO)",
        "category": "DeFi Central Bank & RWA Treasury",
        "default_px": 1680.0,
        "circ_m": 0.92,
        "max_m": 1.00,
        "circ_pct": 95.4,
        "mvrv_rolling_4y_z": 0.45,
        "mvrv_post2017_pct": 38.0,
        "asopr_7d_ma": 1.012,
        "sth_sopr_7d_ma": None,
        "sth_cost_basis_usd": None,
        "sma_200w": 1150.0,
        "exchange_inflow_btc_24h": 12500.0,
        "stablecoin_netflow_24h_m": +125.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.52,
        "nvm_trend": "Active Smart Burn Engine deflation backed by RWA US Treasuries",
        "protocol_fees_annual_m": 245.0,
        "token_issuance_annual_m": 0.0,
        "protocol_real_earnings_m": +142.0,
        "holder_revenue_annual_m": 142.0,
        "has_contractual_fee_switch": True,
        "apr_staking_pct": 6.8,
        "token_inflation_pct": -2.4,
        "real_yield_pct": +6.8,
        "tvl_b": 6.85,
        "adjusted_tvl_b": 6.20,
        "tx_vol_24h_b": 0.85,
        "monthly_unlock_m": 0.0,
        "unlock_pct_of_circ": 0.0,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "Zero Unlocks (Smart Burn Engine Deflation)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.12,
        "funding_rate_8h_pct": 0.0065,
        "defisafety_score_pct": 91.0,
        "l2beat_stage": "N/A (L1 Protocol)",
        "timelock_hours": 48,
        "multisig_threshold": "On-chain Governance Executive Spell",
        "immunefi_active": True,
    },
    "PENDLE-USD": {
        "name": "Pendle Finance V2",
        "category": "DeFi Yield Tokenization & Fixed Income AMM",
        "default_px": 4.85,
        "circ_m": 162.0,
        "max_m": 258.0,
        "circ_pct": 66.2,
        "mvrv_rolling_4y_z": 0.78,
        "mvrv_post2017_pct": 46.0,
        "asopr_7d_ma": 1.025,
        "sth_sopr_7d_ma": None,
        "sth_cost_basis_usd": None,
        "sma_200w": 1.85,
        "exchange_inflow_btc_24h": 8500.0,
        "stablecoin_netflow_24h_m": +85.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.61,
        "nvm_trend": "Strong Institutional TVL Expansion (PT/YT fixed-yield)",
        "protocol_fees_annual_m": 48.5,
        "token_issuance_annual_m": 12.0,
        "protocol_real_earnings_m": +34.5,
        "holder_revenue_annual_m": 38.8,
        "has_contractual_fee_switch": True,
        "apr_staking_pct": 8.9,
        "token_inflation_pct": 1.8,
        "real_yield_pct": +8.9,
        "tvl_b": 4.25,
        "adjusted_tvl_b": 3.80,
        "tx_vol_24h_b": 0.38,
        "monthly_unlock_m": 0.72,
        "unlock_pct_of_circ": 0.45,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "Decreasing Ecosystem Emissions (Team/VC 100% vested)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.09,
        "funding_rate_8h_pct": 0.0095,
        "defisafety_score_pct": 85.0,
        "l2beat_stage": "N/A (Multi-Chain DeFi)",
        "timelock_hours": 24,
        "multisig_threshold": "5/9 Multisig + Timelock",
        "immunefi_active": True,
    },
    "LINK-USD": {
        "name": "Chainlink Network",
        "category": "Decentralized Oracle Monopoly & CCIP RWA",
        "default_px": 18.40,
        "circ_m": 608.0,
        "max_m": 1000.0,
        "circ_pct": 65.5,
        "mvrv_rolling_4y_z": 0.48,
        "mvrv_post2017_pct": 39.0,
        "asopr_7d_ma": 1.008,
        "sth_sopr_7d_ma": None,
        "sth_cost_basis_usd": None,
        "sma_200w": 11.20,
        "exchange_inflow_btc_24h": 19500.0,
        "stablecoin_netflow_24h_m": +145.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.45,
        "nvm_trend": "CCIP cross-chain adoption by SWIFT/DTCC",
        "protocol_fees_annual_m": 78.0,
        "token_issuance_annual_m": 35.0,
        "protocol_real_earnings_m": +42.0,
        "holder_revenue_annual_m": 25.0,
        "has_contractual_fee_switch": False,
        "apr_staking_pct": 4.3,
        "token_inflation_pct": 1.5,
        "real_yield_pct": +4.3,
        "tvl_b": 24.5,
        "adjusted_tvl_b": 24.5,
        "tx_vol_24h_b": 1.15,
        "monthly_unlock_m": 3.5,
        "unlock_pct_of_circ": 0.58,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "Predictable Node Operator Subsidy Releases",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.35,
        "funding_rate_8h_pct": 0.0075,
        "defisafety_score_pct": 88.0,
        "l2beat_stage": "N/A (Oracle Infrastructure)",
        "timelock_hours": 48,
        "multisig_threshold": "4/9 Multisig + Timelock",
        "immunefi_active": True,
    },
    "UNI-USD": {
        "name": "Uniswap Protocol (Unichain)",
        "category": "DEX Liquidity Monopoly & DeFi L2",
        "default_px": 9.60,
        "circ_m": 600.0,
        "max_m": 1000.0,
        "circ_pct": 75.3,
        "mvrv_rolling_4y_z": 0.64,
        "mvrv_post2017_pct": 44.0,
        "asopr_7d_ma": 1.015,
        "sth_sopr_7d_ma": None,
        "sth_cost_basis_usd": None,
        "sma_200w": 6.80,
        "exchange_inflow_btc_24h": 16200.0,
        "stablecoin_netflow_24h_m": +110.0,
        "stablecoin_30d_chg_pct": +2.8,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": 0.58,
        "nvm_trend": "DEX volume powered by Unichain L2 & V4 hooks",
        "protocol_fees_annual_m": 850.0,
        "token_issuance_annual_m": 0.0,
        "protocol_real_earnings_m": +95.0,
        "holder_revenue_annual_m": 0.0,  # Monitor contractual fee switch activation
        "has_contractual_fee_switch": False,
        "apr_staking_pct": 3.5,
        "token_inflation_pct": 0.0,
        "real_yield_pct": +3.5,
        "tvl_b": 5.80,
        "adjusted_tvl_b": 5.40,
        "tx_vol_24h_b": 2.45,
        "monthly_unlock_m": 1.5,
        "unlock_pct_of_circ": 0.25,
        "unlock_team_vc_usd": 0.0,
        "unlock_recipient": "DAO Treasury / Unichain Governance",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.18,
        "funding_rate_8h_pct": 0.0080,
        "defisafety_score_pct": 92.0,
        "l2beat_stage": "Stage 0 (Verify Unichain L2Beat)",
        "timelock_hours": 48,
        "multisig_threshold": "On-chain Governor Bravo",
        "immunefi_active": True,
    },
}

_BUILTIN_CRYPTO_KB_SYMBOLS = frozenset(CRYPTO_FUNDAMENTAL_KB.keys())


def ensure_crypto_in_kb(symbol: str) -> None:
    """Ensures any portfolio or candidate cryptoasset exists in CRYPTO_FUNDAMENTAL_KB (zero synthetic proxies)."""
    sym = normalize_crypto_symbol(symbol)
    if not sym:
        return
    if sym in CRYPTO_FUNDAMENTAL_KB:
        return
    try:
        from core.deep_dive_engine import EXTENDED_CRYPTO_KB

        if sym in EXTENDED_CRYPTO_KB:
            CRYPTO_FUNDAMENTAL_KB[sym] = EXTENDED_CRYPTO_KB[sym]
            return
    except Exception:
        pass

    px: Optional[float] = None
    name = sym.replace("-USD", "") + " Protocol"
    mcap_b: Optional[float] = None
    circ_m: Optional[float] = None
    max_m: Optional[float] = None
    circ_pct: Optional[float] = None
    data_warnings: List[str] = []

    try:
        _, l_px = fetch_single_quote(sym)
        if _is_num(l_px) and float(l_px) > 0:
            px = float(l_px)
    except Exception:
        pass

    try:
        tk_obj = yf.Ticker(sym)
        info = tk_obj.info or {}
        if px is None:
            cand_px = _opt_float(info.get("regularMarketPrice") or info.get("previousClose"))
            if cand_px is not None and cand_px > 0:
                px = cand_px
        name = str(info.get("name") or info.get("shortName") or name)
        mcap_raw = _opt_float(info.get("marketCap"))
        if mcap_raw is not None and mcap_raw > 0:
            mcap_b = round(mcap_raw / 1e9, 4)
        circ_raw = _opt_float(info.get("circulatingSupply"))
        if circ_raw is not None and circ_raw > 0:
            circ_m = round(circ_raw / 1e6, 3)
        elif mcap_b is not None and px is not None and px > 0:
            circ_m = round((mcap_b * 1000.0) / px, 3)
        max_raw = _opt_float(info.get("maxSupply") or info.get("totalSupply"))
        if max_raw is not None and max_raw > 0:
            max_m = round(max_raw / 1e6, 3)
        if circ_m is not None and max_m is not None and max_m > 0:
            circ_pct = round(min(100.0, (circ_m / max_m) * 100.0), 1)
    except Exception as exc:
        data_warnings.append(f"Yahoo Finance crypto metadata unavailable: {exc}")

    if px is None:
        data_warnings.append("Live crypto spot price unavailable")

    CRYPTO_FUNDAMENTAL_KB[sym] = {
        "name": name,
        "category": "Crypto Altcoin",
        "default_px": round(px, 4) if px is not None else None,
        "mcap_b": mcap_b,
        "circ_m": circ_m,
        "max_m": max_m,
        "circ_pct": circ_pct,
        "mvrv_rolling_4y_z": None,
        "mvrv_post2017_pct": None,
        "asopr_7d_ma": None,
        "sth_sopr_7d_ma": None,
        "sth_cost_basis_usd": None,
        "sma_200w": None,
        "exchange_inflow_btc_24h": None,
        "stablecoin_netflow_24h_m": None,
        "stablecoin_30d_chg_pct": None,
        "spot_etf_netflow_10d_avg_m": None,
        "nvm_ratio": None,
        "nvm_trend": "N/A (Active address series unavailable)",
        "protocol_fees_annual_m": None,
        "token_issuance_annual_m": None,
        "protocol_real_earnings_m": None,
        "holder_revenue_annual_m": None,
        "has_contractual_fee_switch": None,
        "apr_staking_pct": None,
        "token_inflation_pct": None,
        "real_yield_pct": None,
        "tvl_b": None,
        "adjusted_tvl_b": None,
        "tx_vol_24h_b": None,
        "monthly_unlock_m": None,
        "unlock_pct_of_circ": None,
        "unlock_team_vc_usd": None,
        "unlock_recipient": "N/A (Unlock schedule unavailable)",
        "ssr_ratio": None,
        "btc_dominance_pct": None,
        "oi_b": None,
        "funding_rate_8h_pct": None,
        "defisafety_score_pct": None,
        "l2beat_stage": None,
        "timelock_hours": None,
        "multisig_threshold": None,
        "immunefi_active": None,
        "kb_origin": "DYNAMIC_SYNTHESIS",
        "data_warnings": data_warnings,
    }


class CryptoEngine:
    def __init__(self) -> None:
        pass

    def _build_asset_series(self, symbol: str, kb: Dict[str, Any], live_closes: pd.Series) -> Dict[str, pd.Series]:
        if len(live_closes) > 0:
            px_s = live_closes.astype(float).dropna()
        elif _opt_float(kb.get("default_px")) is not None:
            dates = pd.date_range(end=datetime.date.today(), periods=120, freq="D")
            px_s = pd.Series([float(kb["default_px"])] * len(dates), index=dates, name="Price")
        else:
            px_s = pd.Series(dtype=float, name="Price")

        if px_s.empty:
            empty_s = pd.Series(dtype=float)
            return {"Price": empty_s, "aSOPR_7d": empty_s, "MVRV_4Y_Z": empty_s, "SMA_200W": empty_s, "NVM_Ratio": empty_s}

        n = len(px_s)

        def _const_series(key: str, series_name: str = "") -> pd.Series:
            val = _opt_float(kb.get(key))
            if val is None:
                return pd.Series(dtype=float, name=series_name or key)
            return pd.Series([val] * n, index=px_s.index, name=series_name or key)

        if n >= 700:
            sma200w = px_s.rolling(min(1400, n), min_periods=120).mean().ffill().bfill()
            if _opt_float(kb.get("sma_200w")) is not None:
                sma200w.iloc[-1] = float(kb["sma_200w"])
        else:
            sma200w = _const_series("sma_200w", "SMA_200W")

        return {
            "Price": px_s,
            "aSOPR_7d": _const_series("asopr_7d_ma", "aSOPR_7d"),
            "MVRV_4Y_Z": _const_series("mvrv_rolling_4y_z", "MVRV_4Y_Z"),
            "SMA_200W": sma200w,
            "NVM_Ratio": _const_series("nvm_ratio", "NVM_Ratio"),
        }

    def analyze_portfolio_cryptos(self, symbols: Optional[List[str]] = None) -> Dict[str, CryptoFullProfile]:
        if symbols is None:
            try:
                from core.portfolio_engine import get_portfolio_asset_tickers

                symbols = get_portfolio_asset_tickers("crypto")
            except Exception:
                symbols = []
            if not symbols:
                symbols = ["BTC-USD", "ETH-USD", "PENDLE-USD", "LINK-USD", "SKY-USD", "UNI-USD"]

        norm_symbols = list(dict.fromkeys(normalize_crypto_symbol(s) for s in symbols if s))
        for sym in norm_symbols:
            ensure_crypto_in_kb(sym)

        live_spot_prices: Dict[str, float] = {}
        try:
            live_spot_prices = fetch_all_quotes_parallel(norm_symbols)
        except Exception:
            pass

        live_crypto_map: Dict[str, Dict[str, Any]] = {}
        live_histories: Dict[str, pd.Series] = {}
        aave_params: Dict[str, Any] = {}
        spot_etf_flows: Dict[str, Any] = {}
        l2beat_map: Dict[str, str] = {}
        try:
            from core.live_quant_fetcher import (
                download_daily_close_series_with_binance_fallback,
                fetch_l2beat_stage,
                fetch_live_aave_v3_risk_params,
                fetch_live_crypto_metrics,
                fetch_live_spot_etf_flows,
            )

            live_crypto_map = fetch_live_crypto_metrics(norm_symbols)
            live_histories = download_daily_close_series_with_binance_fallback(norm_symbols, period="5y")
            aave_params = fetch_live_aave_v3_risk_params() or {}
            spot_etf_flows = fetch_live_spot_etf_flows() or {}
            l2beat_map = fetch_l2beat_stage() or {}
        except Exception:
            pass

        out: Dict[str, CryptoFullProfile] = {}
        for sym in norm_symbols:
            kb_raw = CRYPTO_FUNDAMENTAL_KB.get(sym)
            if not kb_raw:
                continue
            kb = dict(kb_raw)
            live_c = live_crypto_map.get(sym) or {}
            is_builtin = sym in _BUILTIN_CRYPTO_KB_SYMBOLS or kb_raw.get("kb_origin") != "DYNAMIC_SYNTHESIS"
            telemetry_sources: Dict[str, str] = {}

            overlay_fields = (
                "sma_200w", "tvl_b", "adjusted_tvl_b", "holder_revenue_annual_m",
                "btc_dominance_pct", "ssr_ratio", "mvrv_rolling_4y_z", "mvrv_post2017_pct",
                "circ_m", "max_m", "mcap_b", "fdv_b", "circ_pct",
                "stablecoin_netflow_24h_m", "stablecoin_30d_chg_pct",
                "exchange_inflow_btc_24h", "asopr_7d_ma", "sth_sopr_7d_ma", "sth_cost_basis_usd",
                "nvm_ratio", "token_issuance_annual_m", "spot_depth_2pct_usd",
                "perp_oi_ex_cme_b", "oi_weighted_funding_apr_pct", "funding_venues_breakdown",
            )
            for k in overlay_fields:
                if k in live_c and live_c[k] is not None:
                    kb[k] = live_c[k]
                    telemetry_sources[k] = "LIVE_API"
                elif kb.get(k) is not None:
                    telemetry_sources[k] = "STATIC_KB_REFERENCE" if is_builtin else "LIVE_YFINANCE_INFO"
                else:
                    telemetry_sources[k] = "UNAVAILABLE"

            if _is_num(live_c.get("spot_vol_24h_b")) and float(live_c["spot_vol_24h_b"]) > 0.01:
                kb["tx_vol_24h_b"] = round(float(live_c["spot_vol_24h_b"]), 3)
                telemetry_sources["tx_vol_24h_b"] = "LIVE_API"

            # Free multi-venue perpetual derivatives (Binance 8h + Bybit 4h/8h + Hyperliquid 1h)
            base_sym = sym.split("-")[0]
            perp_oi_ex_cme_b = _opt_float(kb.get("perp_oi_ex_cme_b")) or _opt_float(kb.get("oi_b"))
            oi_w_funding_apr = _opt_float(kb.get("oi_weighted_funding_apr_pct"))
            funding_venues = kb.get("funding_venues_breakdown") or {}
            spot_depth_2pct_usd = _opt_float(kb.get("spot_depth_2pct_usd"))
            if perp_oi_ex_cme_b is None or oi_w_funding_apr is None:
                try:
                    from core.live_quant_fetcher import fetch_free_perp_derivatives_ex_cme

                    perp = fetch_free_perp_derivatives_ex_cme(base_sym) or {}
                    if _opt_float(perp.get("perp_oi_ex_cme_b")) is not None:
                        perp_oi_ex_cme_b = _opt_float(perp.get("perp_oi_ex_cme_b"))
                        telemetry_sources["perp_oi_ex_cme_b"] = "FREE_MULTI_VENUE_API"
                    if _opt_float(perp.get("oi_weighted_funding_apr_pct")) is not None:
                        oi_w_funding_apr = _opt_float(perp.get("oi_weighted_funding_apr_pct"))
                        telemetry_sources["oi_weighted_funding_apr_pct"] = "FREE_MULTI_VENUE_API"
                    if perp.get("venues"):
                        funding_venues = perp["venues"]
                    if _opt_float(perp.get("spot_depth_2pct_usd")) is not None:
                        spot_depth_2pct_usd = _opt_float(perp.get("spot_depth_2pct_usd"))
                except Exception:
                    pass

            if oi_w_funding_apr is None and _opt_float(kb.get("funding_rate_8h_pct")) is not None:
                oi_w_funding_apr = round(float(kb["funding_rate_8h_pct"]) * 1095.0, 2)

            s_hist = live_histories.get(sym, pd.Series(dtype=float))
            live_px = _opt_float(live_spot_prices.get(sym))
            hist_px = _opt_float(s_hist.iloc[-1]) if not s_hist.empty else None
            kb_px = _opt_float(kb.get("default_px"))
            if live_px is not None and live_px > 0:
                px: Optional[float] = live_px
                telemetry_sources["spot_price_usd"] = "LIVE_QUOTE"
            elif hist_px is not None and hist_px > 0:
                px = hist_px
                telemetry_sources["spot_price_usd"] = "LIVE_HISTORY_LAST"
            elif kb_px is not None and kb_px > 0:
                px = kb_px
                telemetry_sources["spot_price_usd"] = "STATIC_KB_REFERENCE" if is_builtin else "LIVE_YFINANCE_INFO"
            else:
                px = None
                telemetry_sources["spot_price_usd"] = "UNAVAILABLE"

            circ_m = _opt_float(kb.get("circ_m"))
            max_m = _opt_float(kb.get("max_m"))
            mcap_b = (
                round((px * circ_m) / 1000.0, 2)
                if (px is not None and circ_m is not None)
                else (_opt_float(live_c.get("mcap_b")) or _opt_float(kb.get("mcap_b")))
            )
            fdv_b = (
                round((px * max_m) / 1000.0, 2)
                if (px is not None and max_m is not None)
                else (_opt_float(live_c.get("fdv_b")) or _opt_float(kb.get("fdv_b")))
            )
            circ_pct = _opt_float(kb.get("circ_pct"))
            if circ_pct is None and circ_m is not None and max_m is not None and max_m > 0:
                circ_pct = round(min(100.0, (circ_m / max_m) * 100.0), 1)
            mcap_to_fdv = round(mcap_b / fdv_b, 3) if (mcap_b is not None and fdv_b is not None and fdv_b > 0) else (round(circ_pct / 100.0, 3) if circ_pct is not None else None)
            fdv_to_mcap = round(fdv_b / mcap_b, 2) if (fdv_b is not None and mcap_b is not None and mcap_b > 0) else None

            oi_to_mcap_pct = (
                round((perp_oi_ex_cme_b / mcap_b) * 100.0, 2)
                if (perp_oi_ex_cme_b is not None and mcap_b is not None and mcap_b > 0)
                else None
            )

            if _is_num(live_c.get("protocol_fees_annual_m")) and float(live_c["protocol_fees_annual_m"]) > 0:
                kb["protocol_fees_annual_m"] = round(float(live_c["protocol_fees_annual_m"]), 2)
                telemetry_sources["protocol_fees_annual_m"] = "LIVE_DEFILLAMA"
            fees_val = _opt_float(kb.get("protocol_fees_annual_m"))
            iss_val = _opt_float(kb.get("token_issuance_annual_m"))
            holder_rev_m = _opt_float(kb.get("holder_revenue_annual_m"))
            if fees_val is not None and iss_val is not None:
                kb["protocol_real_earnings_m"] = round(fees_val - iss_val, 2)
            real_earn_val = _opt_float(kb.get("protocol_real_earnings_m"))

            fdv_to_fees_x = round((fdv_b * 1000.0) / fees_val, 1) if (fdv_b is not None and fees_val is not None and fees_val > 0) else None
            fdv_to_holder_rev_x = round((fdv_b * 1000.0) / holder_rev_m, 1) if (fdv_b is not None and holder_rev_m is not None and holder_rev_m > 0) else None
            pf_ratio = round((mcap_b * 1000.0) / fees_val, 1) if (mcap_b is not None and fees_val is not None and fees_val > 0) else None

            series_bundle = self._build_asset_series(sym, kb, s_hist)
            px_series = series_bundle["Price"]
            if px is not None and not px_series.empty:
                px_window = px_series.iloc[-min(90, len(px_series)):]
                local_peak_90d: Optional[float] = float(px_window.max()) if not px_window.empty else px
                trailing_dd_90d_pct: Optional[float] = (
                    round(max(0.0, (1.0 - (px / max(1e-8, local_peak_90d))) * 100.0), 1)
                    if local_peak_90d is not None and local_peak_90d > 0
                    else None
                )
            else:
                local_peak_90d = None
                trailing_dd_90d_pct = None

            mvrv_4y_z = _opt_float(kb.get("mvrv_rolling_4y_z"))
            mvrv_pct = _opt_float(kb.get("mvrv_post2017_pct"))
            if mvrv_4y_z is None:
                mvrv_status = "N/A (MVRV 4Y Rolling Z-Score unavailable)"
            elif mvrv_4y_z <= 0.0:
                mvrv_status = "GREEN — Deep Accumulation (MVRV 4Y Z <= 0.0)"
            elif mvrv_4y_z <= 1.5:
                mvrv_status = "GREEN/AMBER — Healthy Cycle Expansion (0.0 to 1.5)"
            elif mvrv_4y_z <= 2.5:
                mvrv_status = "AMBER — Late Expansion / Caution (1.5 to 2.5)"
            else:
                mvrv_status = "RED — Cycle Heat Alert (> 2.5)"

            asopr_7d = _opt_float(kb.get("asopr_7d_ma"))
            if asopr_7d is None:
                asopr_status = "N/A (aSOPR 7d MA offline)"
            elif asopr_7d >= 1.0:
                asopr_status = f"Above 1.0 ({asopr_7d:.3f} — Bull Support / Realized Profits)"
            else:
                asopr_status = f"Below 1.0 ({asopr_7d:.3f} — Loss Realization / Bear Resistance)"

            sma_200w = _opt_float(kb.get("sma_200w"))
            px_to_200w = round(px / sma_200w, 2) if (px is not None and sma_200w is not None and sma_200w > 0) else None
            # Composite stationary cycle heat alert (replaces Pi Cycle Top / NUPL)
            composite_heat = (
                ((mvrv_4y_z is not None and mvrv_4y_z > 2.5) and (oi_w_funding_apr is not None and oi_w_funding_apr >= 25.0))
                or (mvrv_4y_z is not None and mvrv_4y_z >= 3.2)
            )

            unlock_m = _opt_float(kb.get("monthly_unlock_m"))
            unlock_pct = _opt_float(kb.get("unlock_pct_of_circ"))
            unlock_team_vc_usd = _opt_float(kb.get("unlock_team_vc_usd"))
            unlock_to_depth_x: Optional[float] = (
                round(unlock_team_vc_usd / spot_depth_2pct_usd, 2)
                if (unlock_team_vc_usd is not None and spot_depth_2pct_usd is not None and spot_depth_2pct_usd > 0)
                else None
            )
            post_unlock_px: Optional[float] = (
                round((px * circ_m) / (circ_m + unlock_m), 2)
                if (px is not None and circ_m is not None and unlock_m is not None and (circ_m + unlock_m) > 0)
                else None
            )
            if unlock_pct is None:
                unlock_verdict = "N/A (Unlock schedule unavailable)"
            elif unlock_pct < 1.0:
                unlock_verdict = f"Low Impact ({unlock_pct:.2f}% < 1.0%/mo)"
            elif unlock_pct <= 2.5:
                unlock_verdict = f"Moderate ({unlock_pct:.2f}% <= 2.5%/mo)"
            else:
                unlock_verdict = f"HIGH DILUTION ({unlock_pct:.2f}% > 2.5%/mo)"

            if oi_w_funding_apr is None:
                fr_status = "N/A (Multi-venue perp funding offline)"
            elif oi_w_funding_apr >= 30.0:
                fr_status = f"RED — Overheated Perp Leverage ({oi_w_funding_apr:+.1f}% APR >= 30%)"
            elif oi_w_funding_apr >= 15.0:
                fr_status = f"AMBER — Elevated Long Bias ({oi_w_funding_apr:+.1f}% APR)"
            elif oi_w_funding_apr < 0.0:
                fr_status = f"Short Skew / Squeeze Risk ({oi_w_funding_apr:+.1f}% APR)"
            else:
                fr_status = f"GREEN — Neutral Funding ({oi_w_funding_apr:+.1f}% APR)"

            etf_flow_key = "btc_10d_avg_m" if sym == "BTC-USD" else ("eth_10d_avg_m" if sym == "ETH-USD" else "")
            etf_flow_10d = _opt_float(spot_etf_flows.get(etf_flow_key)) if etf_flow_key else _opt_float(kb.get("spot_etf_netflow_10d_avg_m"))

            tvl_b = _opt_float(kb.get("tvl_b"))
            adj_tvl_b = _opt_float(kb.get("adjusted_tvl_b")) or tvl_b
            tx_vol_24h_b = _opt_float(kb.get("tx_vol_24h_b"))
            nvt_nominal = round(mcap_b / tx_vol_24h_b, 1) if (mcap_b is not None and tx_vol_24h_b is not None and tx_vol_24h_b > 0) else None

            l2_live = l2beat_map.get(base_sym.lower()) or l2beat_map.get(kb.get("name", "").lower().split()[0])
            l2_stage = l2_live or kb.get("l2beat_stage")

            onchain_metrics = {
                "mvrv_rolling_4y_z": mvrv_4y_z,
                "mvrv_post2017_pct": mvrv_pct,
                "mvrv_z_score": mvrv_4y_z,  # Alias for stationary 4Y Z
                "mvrv_z_ref": "<= 0.0 (Accumulate) | 0.0–1.5 (Healthy) | > 2.5 (Cycle Heat)",
                "mvrv_z_status": mvrv_status,
                "asopr_7d_ma": asopr_7d,
                "asopr": asopr_7d,
                "sth_sopr_7d_ma": _opt_float(kb.get("sth_sopr_7d_ma")),
                "sth_cost_basis_usd": _opt_float(kb.get("sth_cost_basis_usd")),
                "asopr_ref": "1.0 Line (7d MA) = Bull Support / Bear Resistance",
                "asopr_status": asopr_status,
                "sma_200w_usd": sma_200w,
                "price_to_200w_sma_x": px_to_200w,
                "composite_cycle_heat_alert": composite_heat,
                "exchange_inflow_24h": _opt_float(kb.get("exchange_inflow_btc_24h")),
                "local_peak_90d_usd": round(local_peak_90d, 4 if (px is not None and px < 5) else 2) if local_peak_90d is not None else None,
                "trailing_drawdown_90d_pct": trailing_dd_90d_pct,
                "onchain_source": str(live_c.get("onchain_source") or ("STATIC_KB_REFERENCE" if is_builtin else "UNAVAILABLE")),
            }
            capital_flows = {
                "spot_etf_netflow_10d_avg_m": etf_flow_10d,
                "cex_netflow_24h": _opt_float(kb.get("exchange_inflow_btc_24h")),
                "stablecoins_netflow_24h_m": _opt_float(kb.get("stablecoin_netflow_24h_m")),
                "stablecoin_30d_chg_pct": _opt_float(kb.get("stablecoin_30d_chg_pct")),
            }
            tokenomics_valuation = {
                "nvt_nominal": nvt_nominal,
                "nvm_ratio": _opt_float(kb.get("nvm_ratio")),
                "nvm_verdict": kb.get("nvm_trend", "N/A"),
                "pf_ratio": pf_ratio,
                "fdv_to_fees_x": fdv_to_fees_x,
                "fdv_to_holder_rev_x": fdv_to_holder_rev_x,
                "fdv_to_rev_x": fdv_to_holder_rev_x,
                "has_contractual_fee_switch": kb.get("has_contractual_fee_switch"),
                "protocol_fees_annual_m": fees_val,
                "holder_revenue_annual_m": holder_rev_m,
                "token_issuance_annual_m": iss_val,
                "protocol_real_earnings_m": real_earn_val,
                "protocol_real_earnings_positive": (real_earn_val > 0) if real_earn_val is not None else None,
                "apr_staking_pct": _opt_float(kb.get("apr_staking_pct")),
                "token_inflation_pct": _opt_float(kb.get("token_inflation_pct")),
                "real_yield_pct": _opt_float(kb.get("real_yield_pct")),
                "tvl_b": tvl_b,
                "adjusted_tvl_b": adj_tvl_b,
                "fdv_adj_b": fdv_b,
                "tx_vol_24h_b": tx_vol_24h_b,
            }
            supply_structure = {
                "mcap_to_fdv_ratio": mcap_to_fdv,
                "fdv_to_mcap_x": fdv_to_mcap,
                "monthly_unlock_tokens_m": unlock_m,
                "unlock_pct_of_circ": unlock_pct,
                "unlock_team_vc_usd": unlock_team_vc_usd,
                "spot_depth_2pct_usd": spot_depth_2pct_usd,
                "unlock_to_2pct_depth_x": unlock_to_depth_x,
                "unlock_impact_ref": "MCap/FDV >= 0.40 | Team+VC Unlock / ±2% Depth <= 10x | <= 2.5%/mo",
                "unlock_verdict": unlock_verdict,
                "unlock_recipient": kb.get("unlock_recipient", "N/A"),
                "theoretical_post_unlock_price_usd": post_unlock_px,
                "ssr_stablecoin_supply_ratio": _opt_float(kb.get("ssr_ratio")),
                "btc_dominance_pct": _opt_float(kb.get("btc_dominance_pct")),
            }
            derivatives_sentiment = {
                "perp_oi_ex_cme_b": perp_oi_ex_cme_b,
                "perp_oi_ex_cme_to_mcap_pct": oi_to_mcap_pct,
                "oi_weighted_funding_apr_pct": oi_w_funding_apr,
                "funding_venues_breakdown": funding_venues,
                "funding_rate_ref": "Free ex-CME OI-Weighted APR (Binance 8h×1095 + Bybit 4h/8h + Hyperliquid 1h×8760) | >= 30% RED",
                "funding_rate_status": fr_status,
            }
            security_defi = {
                "defisafety_score_pct": _opt_float(kb.get("defisafety_score_pct")),
                "l2beat_stage": l2_stage,
                "timelock_hours": kb.get("timelock_hours"),
                "multisig_threshold": kb.get("multisig_threshold"),
                "immunefi_active": kb.get("immunefi_active"),
                # Aave V3 Ethereum Core AIP 536 official risk parameters
                "aave_v3_lt_pct": float(aave_params.get("wbtc_lt_pct") or 85.0),
                "aave_v3_ltv_pct": float(aave_params.get("wbtc_ltv_max_pct") or 81.0),
                "aave_v3_cbbtc_lt_pct": float(aave_params.get("cbbtc_lt_pct") or 85.0),
                "aave_v3_usdc_util_pct": _opt_float(aave_params.get("utilization_pct")),
                "aave_v3_borrow_apy_pct": _opt_float(aave_params.get("borrow_apy_pct")),
                "aave_v3_util_kink_alert": bool((_opt_float(aave_params.get("utilization_pct")) or 0.0) >= 90.0),
            }

            unavailable_metrics = sorted(
                k for bucket in (onchain_metrics, capital_flows, tokenomics_valuation, supply_structure, derivatives_sentiment, security_defi)
                for k, v in bucket.items()
                if v is None
            )
            if px is None and not live_c and not is_builtin:
                ds_tag = "UNAVAILABLE"
            elif live_c and is_builtin:
                ds_tag = "LIVE_PLUS_STATIC_KB"
            elif live_c or px is not None:
                ds_tag = "PARTIAL_LIVE" if unavailable_metrics else "LIVE_API"
            else:
                ds_tag = "STATIC_KB_REFERENCE" if is_builtin else "UNAVAILABLE"

            out[sym] = CryptoFullProfile(
                symbol=sym,
                name=str(kb.get("name") or sym),
                category=str(kb.get("category") or "Cryptoasset"),
                spot_price_usd=round(px, 2) if px is not None else None,
                market_cap_b=mcap_b,
                fdv_b=fdv_b,
                circulating_supply_m=circ_m,
                max_supply_m=max_m,
                circulating_pct=circ_pct,
                onchain_metrics=onchain_metrics,
                capital_flows=capital_flows,
                tokenomics_valuation=tokenomics_valuation,
                supply_structure=supply_structure,
                derivatives_sentiment=derivatives_sentiment,
                security_defi=security_defi,
                chart_series=series_bundle,
                telemetry_sources=telemetry_sources,
                unavailable_metrics=unavailable_metrics,
                data_source=ds_tag,
            )

        return out
