"""
MODULE 1.5 (CRYPTO): FULL INSTITUTIONAL CRYPTOASSET ON-CHAIN SUITE
Compiles all on-chain metrics (MVRV Z-Score, NUPL, aSOPR with 1.0 threshold, Pi Cycle Top 111d vs 2x350d,
200W SMA, Exchange Inflow + CDD), Mining (Hash Ribbon 30d/60d + MMC), Capital Flows (Stablecoins Netflow, HODL Waves),
Tokenomics (NVM Ratio, NVT Golden Cross, P/S, P/F, Protocol Real Earnings, Real Yield, TVL, Unlocks,
Theoretical Post-Unlock Price, SSR, BTC Dominance) and Derivatives (OI/MCap, Funding Rate, Liquidation Heatmap, Fear & Greed).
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
    # On-Chain Network Behavior
    onchain_metrics: Dict[str, Any]
    # Mining (Hash Ribbon & MMC)
    mining_metrics: Dict[str, Any]
    # Capital Flows (Stablecoins Netflow & HODL Waves)
    capital_flows: Dict[str, Any]
    # Tokenomics & Protocol Valuation
    tokenomics_valuation: Dict[str, Any]
    # Supply Structure & Unlocks
    supply_structure: Dict[str, Any]
    # Derivatives, Liquidation Heatmap & Sentiment
    derivatives_sentiment: Dict[str, Any]
    # Time series for mandatory interactive charts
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
        "mvrv_z": 1.85,
        "nupl": 0.52,
        "asopr": 1.042,
        "sma_200w": 44200.0,
        "sma_111d": 76400.0,
        "sma_350d_x2": 134800.0,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 18450.0,
        "cdd_90d_ma": 11200000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 765.0,
        "hash_sma30": 758.0,
        "hash_sma60": 732.0,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 64200.0,
        "stablecoin_netflow_24h_m": +485.0,
        "hodl_hot_waves_pct": 24.5,  # < 3m
        "hodl_hot_30d_chg_pp": +1.8,
        "hodl_cold_waves_pct": 65.8,  # > 1y
        "hodl_cold_30d_chg_pp": -1.2,
        "nvm_ratio": 0.68,
        "nvm_trend": "Consolidating/Declining while Price Advances (Confirms Organic Network Adoption)",
        "nvt_golden_cross": 0.42,
        "ps_ratio": 880.0,
        "pf_ratio": 880.0,
        "peer_pf_avg": 950.0,
        "protocol_fees_annual_m": 1950.0,
        "token_issuance_annual_m": 14600.0,
        "protocol_real_earnings_m": -12650.0,  # PoW Security Budget (absorbed by global monetary demand)
        "apr_staking_pct": 0.0,
        "token_inflation_pct": 0.83,
        "real_yield_pct": -0.83,
        "tvl_b": 4.85,  # Lightning + Babylon + BTC L2s
        "tx_vol_24h_b": 38.5,
        "monthly_unlock_m": 0.0135,  # Halving block reward (~450 BTC/day)
        "unlock_pct_of_circ": 0.07,
        "unlock_recipient": "100% Competitive PoW Miners (Zero VCs / Zero Foundation)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 39.5,
        "oi_to_mcap_pct": 2.23,
        "funding_rate_8h_pct": 0.0115,
        "liq_cluster_above_usd": 93500.0,
        "liq_cluster_above_size_m": 1420.0,
        "liq_cluster_below_usd": 84200.0,
        "liq_cluster_below_size_m": 1180.0,
        "fear_greed": 68,
    },
    "ETH-USD": {
        "name": "Ethereum Network (Layer-1 PoS)",
        "category": "Global Settlement Layer & Smart Contracts",
        "default_px": 2950.0,
        "circ_m": 120.42,
        "max_m": 120.42,
        "circ_pct": 100.0,
        "mvrv_z": 0.92,
        "nupl": 0.34,
        "asopr": 1.018,
        "sma_200w": 2280.0,
        "sma_111d": 2690.0,
        "sma_350d_x2": 5840.0,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 145000.0,
        "cdd_90d_ma": 4200000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 34.6,  # Staked ETH (M)
        "hash_sma60": 34.1,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 1950.0,  # Realized Price / Staking Breakeven Basis
        "stablecoin_netflow_24h_m": +310.0,
        "hodl_hot_waves_pct": 21.0,
        "hodl_hot_30d_chg_pp": +0.6,
        "hodl_cold_waves_pct": 71.2,
        "hodl_cold_30d_chg_pp": +0.9,
        "nvm_ratio": 0.54,
        "nvm_trend": "Structural Downward Trend (Active L1 + L2 Blob Address Expansion Outpaces Price)",
        "nvt_golden_cross": -0.65,
        "ps_ratio": 148.0,
        "pf_ratio": 115.0,
        "peer_pf_avg": 195.0,
        "protocol_fees_annual_m": 3080.0,
        "token_issuance_annual_m": 2410.0,
        "protocol_real_earnings_m": +670.0,  # Revenue (EIP-1559 Burn + Tips) > PoS Issuance
        "apr_staking_pct": 3.45,
        "token_inflation_pct": 0.05,
        "real_yield_pct": +3.40,
        "tvl_b": 64.5,
        "tx_vol_24h_b": 19.2,
        "monthly_unlock_m": 0.0,
        "unlock_pct_of_circ": 0.00,
        "unlock_recipient": "Zero VC Unlocks (EIP-1559 Structural Base Fee Burn)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 14.8,
        "oi_to_mcap_pct": 4.16,
        "funding_rate_8h_pct": 0.0095,
        "liq_cluster_above_usd": 3150.0,
        "liq_cluster_above_size_m": 640.0,
        "liq_cluster_below_usd": 2740.0,
        "liq_cluster_below_size_m": 520.0,
        "fear_greed": 64,
    },
    "SOL-USD": {
        "name": "Solana Network (High-Throughput L1)",
        "category": "Monolithic High-Throughput Execution & Retail DEX",
        "default_px": 188.0,
        "circ_m": 472.0,
        "max_m": 588.0,
        "circ_pct": 80.3,
        "mvrv_z": 1.65,
        "nupl": 0.48,
        "asopr": 1.035,
        "sma_200w": 74.5,
        "sma_111d": 158.0,
        "sma_350d_x2": 312.0,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 920000.0,
        "cdd_90d_ma": 1850000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 382.0,  # Staked SOL (M)
        "hash_sma60": 378.0,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 98.0,
        "stablecoin_netflow_24h_m": +145.0,
        "hodl_hot_waves_pct": 31.5,
        "hodl_hot_30d_chg_pp": +2.1,
        "hodl_cold_waves_pct": 58.0,
        "hodl_cold_30d_chg_pp": -0.8,
        "nvm_ratio": 0.49,
        "nvm_trend": "Declining Sharply while Price Advances (Explosive DAU & DEX Volume Expansion)",
        "nvt_golden_cross": -0.25,
        "ps_ratio": 92.0,
        "pf_ratio": 46.0,
        "peer_pf_avg": 195.0,
        "protocol_fees_annual_m": 1920.0,  # Jito MEV + Base + Priority Fees
        "token_issuance_annual_m": 1680.0,
        "protocol_real_earnings_m": +240.0,
        "apr_staking_pct": 7.15,
        "token_inflation_pct": 4.80,
        "real_yield_pct": +2.35,
        "tvl_b": 8.20,
        "tx_vol_24h_b": 8.9,
        "monthly_unlock_m": 1.85,
        "unlock_pct_of_circ": 0.39,
        "unlock_recipient": "Stakers & Final Institutional Vesting Tranche (< 0.5%/month)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 3.85,
        "oi_to_mcap_pct": 4.34,
        "funding_rate_8h_pct": 0.0140,
        "liq_cluster_above_usd": 202.0,
        "liq_cluster_above_size_m": 310.0,
        "liq_cluster_below_usd": 172.0,
        "liq_cluster_below_size_m": 285.0,
        "fear_greed": 70,
    },
    "AAVE-USD": {
        "name": "Aave Protocol V3 (DeFi Lending)",
        "category": "Decentralized Banking Infrastructure & Liquidity",
        "default_px": 172.0,
        "circ_m": 14.95,
        "max_m": 16.00,
        "circ_pct": 93.4,
        "mvrv_z": 0.68,
        "nupl": 0.27,
        "asopr": 1.012,
        "sma_200w": 112.0,
        "sma_111d": 148.0,
        "sma_350d_x2": 265.0,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 42000.0,
        "cdd_90d_ma": 340000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 3.85,  # Staked stkAAVE (M)
        "hash_sma60": 3.72,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 105.0,
        "stablecoin_netflow_24h_m": +85.0,
        "hodl_hot_waves_pct": 18.2,
        "hodl_hot_30d_chg_pp": -0.9,
        "hodl_cold_waves_pct": 74.5,
        "hodl_cold_30d_chg_pp": +1.6,
        "nvm_ratio": 0.42,
        "nvm_trend": "Consistently Declining (TVL and GHO Borrowing at All-Time Highs)",
        "nvt_golden_cross": -0.95,
        "ps_ratio": 24.5,
        "pf_ratio": 5.4,
        "peer_pf_avg": 18.5,
        "protocol_fees_annual_m": 475.0,
        "token_issuance_annual_m": 28.0,
        "protocol_real_earnings_m": +78.5,  # Net DAO revenue ($106.5M) - Issuance ($28M) > 0
        "apr_staking_pct": 6.40,
        "token_inflation_pct": 1.10,
        "real_yield_pct": +5.30,
        "tvl_b": 21.8,
        "tx_vol_24h_b": 1.45,
        "monthly_unlock_m": 0.012,
        "unlock_pct_of_circ": 0.08,
        "unlock_recipient": "Aave DAO Ecosystem Reserve (~93.4% of Total Supply Already Circulating)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.19,
        "oi_to_mcap_pct": 7.38,
        "funding_rate_8h_pct": 0.0085,
        "liq_cluster_above_usd": 186.0,
        "liq_cluster_above_size_m": 42.0,
        "liq_cluster_below_usd": 158.0,
        "liq_cluster_below_size_m": 38.0,
        "fear_greed": 62,
    },
    "MKR-USD": {
        "name": "Maker / Sky Protocol",
        "category": "DeFi Central Bank & RWA Treasury",
        "default_px": 1680.0,
        "circ_m": 0.92,
        "max_m": 1.00,
        "circ_pct": 95.4,
        "mvrv_z": 0.55,
        "nupl": 0.21,
        "asopr": 1.018,
        "sma_200w": 1150.0,
        "sma_111d": 1420.0,
        "sma_350d_x2": 2450.0,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 12500.0,
        "cdd_90d_ma": 180000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 0.0,
        "hash_sma60": 0.0,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 0.0,
        "stablecoin_netflow_24h_m": +125.0,
        "hodl_hot_waves_pct": 18.5,
        "hodl_hot_30d_chg_pp": +0.8,
        "hodl_cold_waves_pct": 72.4,
        "hodl_cold_30d_chg_pp": -0.4,
        "nvm_ratio": 0.52,
        "nvm_trend": "Healthy Consolidation Level with Active MKR Smart Burn Deflation",
        "nvt_golden_cross": 0.35,
        "ps_ratio": 6.8,
        "pf_ratio": 6.2,
        "peer_pf_avg": 22.0,
        "protocol_fees_annual_m": 245.0,
        "token_issuance_annual_m": 0.0,
        "protocol_real_earnings_m": +142.0,
        "apr_staking_pct": 6.8,
        "token_inflation_pct": -2.4,
        "real_yield_pct": +6.8,
        "tvl_b": 6.85,
        "tx_vol_24h_b": 0.85,
        "monthly_unlock_m": 0.0,
        "unlock_pct_of_circ": 0.0,
        "unlock_recipient": "Zero Unlocks (100% Circulating Supply with Systematic Smart Burn Deflation)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.12,
        "oi_to_mcap_pct": 8.2,
        "funding_rate_8h_pct": 0.0065,
        "liq_cluster_above_usd": 1850.0,
        "liq_cluster_above_size_m": 35.0,
        "liq_cluster_below_usd": 1420.0,
        "liq_cluster_below_size_m": 28.0,
        "fear_greed": 64,
    },
    "PENDLE-USD": {
        "name": "Pendle Finance V2",
        "category": "DeFi Yield Tokenization & Fixed Income AMM",
        "default_px": 4.85,
        "circ_m": 162.0,
        "max_m": 258.0,
        "circ_pct": 66.2,
        "mvrv_z": 0.78,
        "nupl": 0.31,
        "asopr": 1.025,
        "sma_200w": 1.85,
        "sma_111d": 3.90,
        "sma_350d_x2": 6.80,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 8500.0,
        "cdd_90d_ma": 145000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 0.0,
        "hash_sma60": 0.0,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 0.0,
        "stablecoin_netflow_24h_m": +85.0,
        "hodl_hot_waves_pct": 22.0,
        "hodl_hot_30d_chg_pp": +1.2,
        "hodl_cold_waves_pct": 68.5,
        "hodl_cold_30d_chg_pp": -0.8,
        "nvm_ratio": 0.61,
        "nvm_trend": "Strong Institutional TVL Expansion (Ethena, LRTs, and Borrows)",
        "nvt_golden_cross": 0.40,
        "ps_ratio": 18.2,
        "pf_ratio": 16.4,
        "peer_pf_avg": 28.0,
        "protocol_fees_annual_m": 48.5,
        "token_issuance_annual_m": 12.0,
        "protocol_real_earnings_m": +34.5,
        "apr_staking_pct": 8.9,
        "token_inflation_pct": 1.8,
        "real_yield_pct": +8.9,
        "tvl_b": 4.25,
        "tx_vol_24h_b": 0.38,
        "monthly_unlock_m": 0.72,
        "unlock_pct_of_circ": 0.45,
        "unlock_recipient": "Decreasing Liquidity Mining Emissions (42% of Supply Staked in vePENDLE)",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.09,
        "oi_to_mcap_pct": 11.8,
        "funding_rate_8h_pct": 0.0095,
        "liq_cluster_above_usd": 5.40,
        "liq_cluster_above_size_m": 18.0,
        "liq_cluster_below_usd": 4.10,
        "liq_cluster_below_size_m": 15.0,
        "fear_greed": 64,
    },
    "LINK-USD": {
        "name": "Chainlink Network",
        "category": "Decentralized Oracle Monopoly & CCIP RWA",
        "default_px": 18.40,
        "circ_m": 608.0,
        "max_m": 1000.0,
        "circ_pct": 65.5,
        "mvrv_z": 0.48,
        "nupl": 0.18,
        "asopr": 1.008,
        "sma_200w": 11.20,
        "sma_111d": 14.50,
        "sma_350d_x2": 24.0,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 19500.0,
        "cdd_90d_ma": 420000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 0.0,
        "hash_sma60": 0.0,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 0.0,
        "stablecoin_netflow_24h_m": +145.0,
        "hodl_hot_waves_pct": 16.5,
        "hodl_hot_30d_chg_pp": +0.5,
        "hodl_cold_waves_pct": 74.5,
        "hodl_cold_30d_chg_pp": -0.2,
        "nvm_ratio": 0.45,
        "nvm_trend": "Secular Accumulation Pattern with CCIP Cross-Chain Adoption by SWIFT/DTCC",
        "nvt_golden_cross": 0.38,
        "ps_ratio": 52.0,
        "pf_ratio": 48.0,
        "peer_pf_avg": 65.0,
        "protocol_fees_annual_m": 78.0,
        "token_issuance_annual_m": 35.0,
        "protocol_real_earnings_m": +42.0,
        "apr_staking_pct": 4.3,
        "token_inflation_pct": 1.5,
        "real_yield_pct": +4.3,
        "tvl_b": 24.5,
        "tx_vol_24h_b": 1.15,
        "monthly_unlock_m": 3.5,
        "unlock_pct_of_circ": 0.58,
        "unlock_recipient": "Predictable Subsidy Program Releases for Chainlink Node Operators",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.35,
        "oi_to_mcap_pct": 4.1,
        "funding_rate_8h_pct": 0.0075,
        "liq_cluster_above_usd": 20.5,
        "liq_cluster_above_size_m": 45.0,
        "liq_cluster_below_usd": 15.8,
        "liq_cluster_below_size_m": 38.0,
        "fear_greed": 64,
    },
    "UNI-USD": {
        "name": "Uniswap Protocol (Unichain)",
        "category": "DEX Liquidity Monopoly & DeFi L2",
        "default_px": 9.60,
        "circ_m": 600.0,
        "max_m": 1000.0,
        "circ_pct": 75.3,
        "mvrv_z": 0.64,
        "nupl": 0.24,
        "asopr": 1.015,
        "sma_200w": 6.80,
        "sma_111d": 8.20,
        "sma_350d_x2": 14.50,
        "pi_cycle_crossed": False,
        "exchange_inflow_btc_24h": 16200.0,
        "cdd_90d_ma": 310000.0,
        "cdd_whale_spike_alert": False,
        "hashrate_ehs": 0.0,
        "hash_sma30": 0.0,
        "hash_sma60": 0.0,
        "hash_ribbon_buy_signal": True,
        "mmc_usd": 0.0,
        "stablecoin_netflow_24h_m": +110.0,
        "hodl_hot_waves_pct": 19.0,
        "hodl_hot_30d_chg_pp": +0.8,
        "hodl_cold_waves_pct": 71.0,
        "hodl_cold_30d_chg_pp": -0.5,
        "nvm_ratio": 0.58,
        "nvm_trend": "DEX Volume Expansion Powered by Unichain L2 Launch & V4 Programmable Hooks",
        "nvt_golden_cross": 0.39,
        "ps_ratio": 12.5,
        "pf_ratio": 11.2,
        "peer_pf_avg": 25.0,
        "protocol_fees_annual_m": 850.0,
        "token_issuance_annual_m": 0.0,
        "protocol_real_earnings_m": +95.0,
        "apr_staking_pct": 3.5,
        "token_inflation_pct": 0.0,
        "real_yield_pct": +3.5,
        "tvl_b": 5.80,
        "tx_vol_24h_b": 2.45,
        "monthly_unlock_m": 1.5,
        "unlock_pct_of_circ": 0.25,
        "unlock_recipient": "DAO Treasury / Unichain Protocol Governance",
        "ssr_ratio": 9.8,
        "btc_dominance_pct": 58.4,
        "oi_b": 0.18,
        "oi_to_mcap_pct": 3.2,
        "funding_rate_8h_pct": 0.0080,
        "liq_cluster_above_usd": 11.2,
        "liq_cluster_above_size_m": 25.0,
        "liq_cluster_below_usd": 8.1,
        "liq_cluster_below_size_m": 20.0,
        "fear_greed": 64,
    },
}


_BUILTIN_CRYPTO_KB_SYMBOLS = frozenset(CRYPTO_FUNDAMENTAL_KB.keys())


def ensure_crypto_in_kb(symbol: str) -> None:
    """Ensures any portfolio or candidate cryptoasset exists in `CRYPTO_FUNDAMENTAL_KB` via live synthesis (zero synthetic numeric proxies)."""
    sym = symbol.strip().upper()
    if not sym:
        return
    if "-" not in sym:
        sym = f"{sym}-USD"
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
        "mvrv_z": None,
        "nupl": None,
        "asopr": None,
        "sma_200w": None,
        "sma_111d": None,
        "sma_350d_x2": None,
        "pi_cycle_crossed": None,
        "exchange_inflow_btc_24h": None,
        "cdd_90d_ma": None,
        "cdd_whale_spike_alert": None,
        "hashrate_ehs": None,
        "hash_sma30": None,
        "hash_sma60": None,
        "hash_ribbon_buy_signal": None,
        "mmc_usd": None,
        "stablecoin_netflow_24h_m": None,
        "hodl_hot_waves_pct": None,
        "hodl_hot_30d_chg_pp": None,
        "hodl_cold_waves_pct": None,
        "hodl_cold_30d_chg_pp": None,
        "nvm_ratio": None,
        "nvm_trend": "UNAVAILABLE (On-chain active address series unavailable)",
        "nvt_golden_cross": None,
        "ps_ratio": None,
        "pf_ratio": None,
        "peer_pf_avg": None,
        "protocol_fees_annual_m": None,
        "token_issuance_annual_m": None,
        "protocol_real_earnings_m": None,
        "apr_staking_pct": None,
        "token_inflation_pct": None,
        "real_yield_pct": None,
        "tvl_b": None,
        "tx_vol_24h_b": None,
        "monthly_unlock_m": None,
        "unlock_pct_of_circ": None,
        "unlock_recipient": "UNAVAILABLE (Token unlock schedule not curated)",
        "ssr_ratio": None,
        "btc_dominance_pct": None,
        "oi_b": None,
        "oi_to_mcap_pct": None,
        "funding_rate_8h_pct": None,
        "liq_cluster_above_usd": None,
        "liq_cluster_above_size_m": None,
        "liq_cluster_below_usd": None,
        "liq_cluster_below_size_m": None,
        "fear_greed": None,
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
            return {
                "Price": empty_s,
                "aSOPR": empty_s,
                "MVRV_Z": empty_s,
                "NUPL": empty_s,
                "SMA_111D": empty_s,
                "SMA_350D_X2": empty_s,
                "SMA_200W": empty_s,
                "MMC": empty_s,
                "HASH_SMA30": empty_s,
                "HASH_SMA60": empty_s,
                "NVM_Ratio": empty_s,
                "Exchange_Inflow": empty_s,
                "CDD": empty_s,
            }

        n = len(px_s)

        def _const_series(key: str, series_name: str = "") -> pd.Series:
            val = _opt_float(kb.get(key))
            if val is None:
                return pd.Series(dtype=float, name=series_name or key)
            return pd.Series([val] * n, index=px_s.index, name=series_name or key)

        asopr_s = _const_series("asopr", "aSOPR")
        mvrv_s = _const_series("mvrv_z", "MVRV_Z")
        nupl_s = _const_series("nupl", "NUPL")

        sma111 = px_s.rolling(111, min_periods=1).mean()
        sma350_x2 = px_s.rolling(350, min_periods=1).mean() * 2.0
        if _opt_float(kb.get("sma_350d_x2")) is not None:
            sma350_x2.iloc[-1] = float(kb["sma_350d_x2"])
        if _opt_float(kb.get("sma_111d")) is not None:
            sma111.iloc[-1] = float(kb["sma_111d"])

        if n >= 700:
            sma200w = px_s.rolling(min(1400, n), min_periods=120).mean().ffill().bfill()
            if _opt_float(kb.get("sma_200w")) is not None:
                sma200w.iloc[-1] = float(kb["sma_200w"])
        else:
            sma200w = _const_series("sma_200w", "SMA_200W")

        mmc_s = _const_series("mmc_usd", "MMC")
        hr_30 = _const_series("hash_sma30", "HASH_SMA30")
        hr_60 = _const_series("hash_sma60", "HASH_SMA60")
        nvm_s = _const_series("nvm_ratio", "NVM_Ratio")
        inflow_s = _const_series("exchange_inflow_btc_24h", "Exchange_Inflow")
        cdd_s = _const_series("cdd_90d_ma", "CDD")

        return {
            "Price": px_s,
            "aSOPR": asopr_s,
            "MVRV_Z": mvrv_s,
            "NUPL": nupl_s,
            "SMA_111D": sma111,
            "SMA_350D_X2": sma350_x2,
            "SMA_200W": sma200w,
            "MMC": mmc_s,
            "HASH_SMA30": hr_30,
            "HASH_SMA60": hr_60,
            "NVM_Ratio": nvm_s,
            "Exchange_Inflow": inflow_s,
            "CDD": cdd_s,
        }

    def analyze_portfolio_cryptos(self, symbols: Optional[List[str]] = None) -> Dict[str, CryptoFullProfile]:
        if symbols is None:
            try:
                from core.portfolio_engine import get_portfolio_asset_tickers

                symbols = get_portfolio_asset_tickers("crypto")
            except Exception:
                symbols = []
            if not symbols:
                symbols = ["BTC-USD", "ETH-USD", "PENDLE-USD", "LINK-USD", "MKR-USD", "UNI-USD"]

        for sym in symbols:
            ensure_crypto_in_kb(sym)

        live_spot_prices: Dict[str, float] = {}
        try:
            live_spot_prices = fetch_all_quotes_parallel(symbols)
        except Exception:
            pass

        live_crypto_map: Dict[str, Dict[str, Any]] = {}
        try:
            from core.live_quant_fetcher import (
                download_daily_close_series_with_binance_fallback,
                fetch_live_crypto_metrics,
            )

            live_crypto_map = fetch_live_crypto_metrics(symbols)
            live_histories = download_daily_close_series_with_binance_fallback(symbols, period="5y")
        except Exception:
            live_histories = {}

        out: Dict[str, CryptoFullProfile] = {}
        for sym in symbols:
            kb_raw = CRYPTO_FUNDAMENTAL_KB.get(sym)
            if not kb_raw:
                continue
            kb = dict(kb_raw)
            live_c = live_crypto_map.get(sym) or {}
            is_builtin = sym in _BUILTIN_CRYPTO_KB_SYMBOLS or kb_raw.get("kb_origin") != "DYNAMIC_SYNTHESIS"
            telemetry_sources: Dict[str, str] = {}

            overlay_fields = (
                "sma_200w", "sma_111d", "sma_350d_x2", "pi_cycle_crossed",
                "tvl_b", "funding_rate_8h_pct", "oi_b", "btc_dominance_pct",
                "ssr_ratio", "mvrv_z", "nupl", "circ_m", "max_m", "mcap_b", "fdv_b", "circ_pct",
                "fear_greed", "hashrate_ehs", "hash_sma30", "hash_sma60", "hash_ribbon_buy_signal",
                "stablecoin_netflow_24h_m", "exchange_inflow_btc_24h", "cdd_90d_ma",
                "asopr", "mmc_usd", "nvm_ratio", "token_issuance_annual_m",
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
            if px is not None and circ_m is not None:
                mcap_b: Optional[float] = round((px * circ_m) / 1000.0, 2)
            else:
                mcap_b = _opt_float(live_c.get("mcap_b")) or _opt_float(kb.get("mcap_b"))

            if px is not None and max_m is not None:
                fdv_b: Optional[float] = round((px * max_m) / 1000.0, 2)
            else:
                fdv_b = _opt_float(live_c.get("fdv_b")) or _opt_float(kb.get("fdv_b"))

            circ_pct = _opt_float(kb.get("circ_pct"))
            if circ_pct is None and circ_m is not None and max_m is not None and max_m > 0:
                circ_pct = round(min(100.0, (circ_m / max_m) * 100.0), 1)

            oi_b = _opt_float(kb.get("oi_b"))
            if _is_num(live_c.get("oi_b")) and mcap_b is not None and mcap_b > 0:
                kb["oi_to_mcap_pct"] = round((float(live_c["oi_b"]) / mcap_b) * 100.0, 2)
            elif oi_b is not None and mcap_b is not None and mcap_b > 0:
                kb["oi_to_mcap_pct"] = round((oi_b / mcap_b) * 100.0, 2)

            if _is_num(live_c.get("protocol_fees_annual_m")) and float(live_c["protocol_fees_annual_m"]) > 0:
                fees_m = float(live_c["protocol_fees_annual_m"])
                kb["protocol_fees_annual_m"] = round(fees_m, 2)
                telemetry_sources["protocol_fees_annual_m"] = "LIVE_DEFILLAMA"
                if mcap_b is not None and mcap_b > 0:
                    kb["pf_ratio"] = round((mcap_b * 1000.0) / fees_m, 1)

            fees_val = _opt_float(kb.get("protocol_fees_annual_m"))
            iss_val = _opt_float(kb.get("token_issuance_annual_m"))
            if fees_val is not None and iss_val is not None:
                kb["protocol_real_earnings_m"] = round(fees_val - iss_val, 2)
            real_earn_val = _opt_float(kb.get("protocol_real_earnings_m"))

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

            mvrv_z = _opt_float(kb.get("mvrv_z"))
            if mvrv_z is None:
                mvrv_status = "UNAVAILABLE (On-chain MVRV Z-Score offline)"
            elif mvrv_z < 0.0:
                mvrv_status = "Historical Cycle Bottom / Green (< 0.0 — Capitulation / Accumulate)"
            elif mvrv_z <= 0.5:
                mvrv_status = "Strong Accumulation Zone (<= 0.5)"
            elif mvrv_z <= 3.0:
                mvrv_status = "Healthy Cycle Expansion (0.5 to 3.0)"
            elif mvrv_z <= 7.0:
                mvrv_status = "Overheating / Heightened Caution (3.0 to 7.0)"
            else:
                mvrv_status = "Macro Blow-off Top / Red (> 7.0 — Extreme Euphoria)"

            nupl = _opt_float(kb.get("nupl"))
            if nupl is None:
                nupl_status = "UNAVAILABLE (On-chain NUPL offline)"
            elif nupl < 0.0:
                nupl_status = "Net Network Unrealized Loss / Buy Zone (< 0.0)"
            elif nupl < 0.30:
                nupl_status = "Hope / Accumulation (< 0.30)"
            elif nupl <= 0.60:
                nupl_status = "Healthy Optimism (0.30 to 0.60)"
            elif nupl <= 0.75:
                nupl_status = "Belief / Alert Zone (0.60 to 0.75)"
            else:
                nupl_status = "Excessive Greed / Distribution (> 0.75)"

            asopr = _opt_float(kb.get("asopr"))
            if asopr is None:
                asopr_status = "UNAVAILABLE (On-chain aSOPR offline)"
            elif asopr >= 1.0:
                asopr_status = f"Above 1.0 ({asopr:.3f} > 1.0 — Realized Profits; 1.0 Line Acting as Bull Market Support)"
            else:
                asopr_status = f"Below 1.0 ({asopr:.3f} < 1.0 — Loss Realization / Capitulation; 1.0 Line Resisting in Bear Market)"

            unlock_m = _opt_float(kb.get("monthly_unlock_m"))
            if px is not None and circ_m is not None and unlock_m is not None and (circ_m + unlock_m) > 0:
                post_unlock_px: Optional[float] = round((px * circ_m) / (circ_m + unlock_m), 2)
            else:
                post_unlock_px = None

            unlock_pct = _opt_float(kb.get("unlock_pct_of_circ"))
            if unlock_pct is None:
                unlock_verdict = "UNAVAILABLE (Unlock schedule not supplied)"
            elif unlock_pct < 1.0:
                unlock_verdict = f"Low Impact ({unlock_pct:.2f}% < 1.0%/mo)"
            elif unlock_pct <= 5.0:
                unlock_verdict = f"Moderate Impact ({unlock_pct:.2f}% between 1% and 5%/mo)"
            else:
                unlock_verdict = "High Impact (> 5.0%/mo — Severe Dilution)"

            fr = _opt_float(kb.get("funding_rate_8h_pct"))
            if fr is None:
                fr_status = "UNAVAILABLE (Perp Funding Rate offline)"
            elif fr > 0.05:
                fr_status = f"LONG SQUEEZE RISK ({fr:+.4f}% > 0.05% — Excessive Leveraged Long Exposure)"
            elif fr < 0.0:
                fr_status = f"SHORT SQUEEZE RISK ({fr:+.4f}% < 0% — Net Short Speculative Positioning)"
            else:
                fr_status = f"Healthy / Neutral ({fr:+.4f}% / 8h — Balanced Speculative Open Interest)"

            tx_vol_24h_b = _opt_float(kb.get("tx_vol_24h_b"))
            nvt_nominal: Optional[float] = (
                round(mcap_b / tx_vol_24h_b, 1)
                if (mcap_b is not None and tx_vol_24h_b is not None and tx_vol_24h_b > 0)
                else None
            )
            if nvt_nominal is None:
                nvt_status = "UNAVAILABLE (Volume or MCap unavailable)"
            elif nvt_nominal < 30.0:
                nvt_status = f"Undervalued / Fundamental Discount ({nvt_nominal:.1f}x < 30x)"
            elif nvt_nominal <= 75.0:
                nvt_status = f"Neutral / Fair Value ({nvt_nominal:.1f}x between 30x and 75x)"
            else:
                nvt_status = f"Overvalued / Bubble Risk ({nvt_nominal:.1f}x > 75x)"
            nvt_ref = "< 30x (Undervalued / Accumulate) | 30x to 75x (Fair Equilibrium) | > 75x (Overextended / Bubble Risk)"

            sma_200w = _opt_float(kb.get("sma_200w"))
            px_to_200w: Optional[float] = (
                round(px / sma_200w, 2)
                if (px is not None and sma_200w is not None and sma_200w > 0)
                else None
            )
            pi_crossed = kb.get("pi_cycle_crossed")
            if pi_crossed is None:
                pi_status = "UNAVAILABLE (Pi Cycle SMAs unavailable)"
            elif pi_crossed:
                pi_status = "TRIGGERED (111d > 2x350d — Top)"
            else:
                pi_status = "INACTIVE (111d below 2x 350d SMA)"

            cdd_alert = kb.get("cdd_whale_spike_alert")
            if cdd_alert is None:
                inflow_cdd_status = "UNAVAILABLE (Exchange inflow / CDD offline)"
            elif cdd_alert:
                inflow_cdd_status = "ALERT: Ancient whales depositing to centralized exchanges"
            else:
                inflow_cdd_status = "Normal Flow (No concurrent Inflow + CDD spike from ancient whales)"

            hash_ribbon_sig = kb.get("hash_ribbon_buy_signal")
            if hash_ribbon_sig is None:
                hr_status = "UNAVAILABLE (Hashrate telemetry not applicable or offline)"
            elif hash_ribbon_sig:
                hr_status = "ACTIVE POST-CAPITULATION BUY SIGNAL (30d SMA > 60d SMA + Positive Momentum)"
            else:
                hr_status = "Miner Capitulation Phase (30d < 60d)"

            mmc_usd = _opt_float(kb.get("mmc_usd"))
            if px is None or mmc_usd is None:
                price_lt_mmc: Optional[bool] = None
                mmc_status = "UNAVAILABLE (MMC cost model offline)"
            else:
                price_lt_mmc = px < mmc_usd
                mmc_status = (
                    f"EXTREME DISCOUNT (Spot ${px:,.0f} < MMC ${mmc_usd:,.0f})"
                    if price_lt_mmc
                    else f"Miners Profitable (Spot ${px:,.0f} > MMC ${mmc_usd:,.0f})"
                )

            sc_netflow = _opt_float(kb.get("stablecoin_netflow_24h_m"))
            if sc_netflow is None:
                sc_nf_status = "UNAVAILABLE (Stablecoin netflow offline)"
            elif sc_netflow > 0:
                sc_nf_status = f"Net Buying Pressure (+${sc_netflow:.0f}M > 0)"
            else:
                sc_nf_status = f"Net Selling Pressure (${sc_netflow:.0f}M < 0)"

            hodl_cold = _opt_float(kb.get("hodl_cold_waves_pct"))
            hodl_hot = _opt_float(kb.get("hodl_hot_waves_pct"))
            if hodl_cold is None or hodl_hot is None:
                hodl_verdict = "UNAVAILABLE (HODL Waves offline)"
            else:
                hodl_verdict = f"Cold Waves Dominance ({hodl_cold:.1f}% > 1 Year in Accumulation) vs Hot Waves ({hodl_hot:.1f}%)"

            nvt_gc = _opt_float(kb.get("nvt_golden_cross"))
            if nvt_gc is None:
                nvt_gc_status = "UNAVAILABLE"
            elif nvt_gc < -1.6:
                nvt_gc_status = "BUY (< -1.6)"
            elif nvt_gc > 2.0:
                nvt_gc_status = "SELL (> 2.0)"
            else:
                nvt_gc_status = f"Neutral Zone ({nvt_gc:+.2f})"

            tvl_b = _opt_float(kb.get("tvl_b"))
            mcap_to_tvl = round(mcap_b / tvl_b, 2) if (mcap_b is not None and tvl_b is not None and tvl_b > 0) else None
            fdv_to_mcap = round(fdv_b / mcap_b, 2) if (fdv_b is not None and mcap_b is not None and mcap_b > 0) else None

            liq_ab_px = _opt_float(kb.get("liq_cluster_above_usd"))
            liq_ab_sz = _opt_float(kb.get("liq_cluster_above_size_m"))
            liq_be_px = _opt_float(kb.get("liq_cluster_below_usd"))
            liq_be_sz = _opt_float(kb.get("liq_cluster_below_size_m"))
            if None not in (liq_ab_px, liq_ab_sz, liq_be_px, liq_be_sz):
                liq_summary = (
                    f"Short Liq Cluster: ${liq_ab_sz:,.0f}M at ${liq_ab_px:,.0f} | "
                    f"Long Liq Cluster: ${liq_be_sz:,.0f}M at ${liq_be_px:,.0f}"
                )
            else:
                liq_summary = "UNAVAILABLE (Liquidation heatmap feed offline)"

            fg_idx = _opt_float(kb.get("fear_greed"))
            if fg_idx is None:
                fg_label = "UNAVAILABLE"
            elif fg_idx >= 55:
                fg_label = "Moderate Greed"
            elif fg_idx <= 40:
                fg_label = "Fear / Opportunity"
            else:
                fg_label = "Neutral"

            onchain_metrics = {
                "mvrv_z_score": mvrv_z,
                "mvrv_z_ref": "< 0 (Bottom/Green) | > 7 (Top/Red)",
                "mvrv_z_status": mvrv_status,
                "nupl": nupl,
                "nupl_ref": "< 0 (Unrealized Loss/Buy) | 0.30 | 0.60/0.65 | > 0.75 (Excessive Profit/Sell)",
                "nupl_status": nupl_status,
                "asopr": asopr,
                "asopr_ref": "1.0 Line = Bull Market Support / Bear Market Resistance (< 1 Loss, > 1 Profit)",
                "asopr_status": asopr_status,
                "sma_200w_usd": sma_200w,
                "price_to_200w_sma_x": px_to_200w,
                "pi_cycle_111d_sma_usd": _opt_float(kb.get("sma_111d")),
                "pi_cycle_350d_x2_sma_usd": _opt_float(kb.get("sma_350d_x2")),
                "pi_cycle_top_triggered": pi_crossed,
                "pi_cycle_status": pi_status,
                "exchange_inflow_24h": _opt_float(kb.get("exchange_inflow_btc_24h")),
                "cdd_90d_ma": _opt_float(kb.get("cdd_90d_ma")),
                "cdd_whale_alert": cdd_alert,
                "inflow_cdd_status": inflow_cdd_status,
                "local_peak_90d_usd": round(local_peak_90d, 4 if (px is not None and px < 5) else 2) if local_peak_90d is not None else None,
                "trailing_drawdown_90d_pct": trailing_dd_90d_pct,
                "onchain_source": str(live_c.get("onchain_source") or ("STATIC_KB_REFERENCE" if is_builtin else "UNAVAILABLE")),
                "asopr_date": str(live_c.get("asopr_date") or ""),
            }
            mining_metrics = {
                "hashrate_ehs": _opt_float(kb.get("hashrate_ehs")),
                "hash_sma30": _opt_float(kb.get("hash_sma30")),
                "hash_sma60": _opt_float(kb.get("hash_sma60")),
                "hash_ribbon_crossed_up": hash_ribbon_sig,
                "hash_ribbon_status": hr_status,
                "mmc_minimum_mining_cost_usd": mmc_usd,
                "price_lt_mmc": price_lt_mmc,
                "mmc_status": mmc_status,
            }
            capital_flows = {
                "stablecoins_netflow_24h_m": sc_netflow,
                "stablecoins_netflow_status": sc_nf_status,
                "hodl_hot_waves_pct": hodl_hot,
                "hodl_hot_30d_chg_pp": _opt_float(kb.get("hodl_hot_30d_chg_pp")),
                "hodl_cold_waves_pct": hodl_cold,
                "hodl_cold_30d_chg_pp": _opt_float(kb.get("hodl_cold_30d_chg_pp")),
                "hodl_waves_verdict": hodl_verdict,
            }
            tokenomics_valuation = {
                "nvt_nominal": nvt_nominal,
                "nvt_nominal_ref": nvt_ref,
                "nvt_nominal_status": nvt_status,
                "nvm_ratio": _opt_float(kb.get("nvm_ratio")),
                "nvm_verdict": kb.get("nvm_trend", "UNAVAILABLE"),
                "nvt_golden_cross": nvt_gc,
                "nvt_gc_ref": "< -1.6 (Buy) | > 2.0 (Sell)",
                "nvt_gc_status": nvt_gc_status,
                "ps_ratio": _opt_float(kb.get("ps_ratio")),
                "pf_ratio": _opt_float(kb.get("pf_ratio")),
                "peer_pf_avg": _opt_float(kb.get("peer_pf_avg")),
                "protocol_fees_annual_m": fees_val,
                "token_issuance_annual_m": iss_val,
                "protocol_real_earnings_m": real_earn_val,
                "protocol_real_earnings_positive": (real_earn_val > 0) if real_earn_val is not None else None,
                "apr_staking_pct": _opt_float(kb.get("apr_staking_pct")),
                "token_inflation_pct": _opt_float(kb.get("token_inflation_pct")),
                "real_yield_pct": _opt_float(kb.get("real_yield_pct")),
                "tvl_b": tvl_b,
                "mcap_to_tvl_x": mcap_to_tvl,
                "tx_vol_24h_b": tx_vol_24h_b,
            }
            supply_structure = {
                "fdv_to_mcap_x": fdv_to_mcap,
                "monthly_unlock_tokens_m": unlock_m,
                "unlock_pct_of_circ": unlock_pct,
                "unlock_impact_ref": "< 1% (Low) | > 5% (High / VC Dilution)",
                "unlock_verdict": unlock_verdict,
                "unlock_recipient": kb.get("unlock_recipient", "UNAVAILABLE"),
                "theoretical_post_unlock_price_usd": post_unlock_px,
                "ssr_stablecoin_supply_ratio": _opt_float(kb.get("ssr_ratio")),
                "btc_dominance_pct": _opt_float(kb.get("btc_dominance_pct")),
            }
            derivatives_sentiment = {
                "open_interest_b": oi_b,
                "oi_to_mcap_pct": _opt_float(kb.get("oi_to_mcap_pct")),
                "funding_rate_8h_pct": fr,
                "funding_rate_ref": "> 0.05% (Long Squeeze Risk) | < 0% (Short Squeeze Risk)",
                "funding_rate_status": fr_status,
                "liq_heatmap_above_price_usd": liq_ab_px,
                "liq_heatmap_above_size_m": liq_ab_sz,
                "liq_heatmap_below_price_usd": liq_be_px,
                "liq_heatmap_below_size_m": liq_be_sz,
                "liquidation_heatmap_summary": liq_summary,
                "fear_and_greed_index": int(fg_idx) if fg_idx is not None else None,
                "fear_and_greed_label": fg_label,
            }

            unavailable_metrics = sorted(
                k for bucket in (onchain_metrics, mining_metrics, capital_flows, tokenomics_valuation, supply_structure, derivatives_sentiment)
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
                mining_metrics=mining_metrics,
                capital_flows=capital_flows,
                tokenomics_valuation=tokenomics_valuation,
                supply_structure=supply_structure,
                derivatives_sentiment=derivatives_sentiment,
                chart_series=series_bundle,
                telemetry_sources=telemetry_sources,
                unavailable_metrics=unavailable_metrics,
                data_source=ds_tag,
            )

        return out
