"""
Metrics Module

Computes gap metrics between maximum and current inflation-adjusted prices.

Metrics computed:
- max_const_price: Maximum inflation-adjusted price during the analysis window
- current_const_price: Most recent inflation-adjusted price
- gap_pct: Percentage gap from high = (max - current) / max * 100
- gap_abs: Absolute gap in dollars = max - current
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class GapMetrics:
    """Metrics for a single ticker's gap from inflation-adjusted high."""
    ticker: str
    max_const_price: float
    max_date: datetime
    current_const_price: float
    current_date: datetime
    gap_pct: float
    gap_abs: float
    
    # Optional additional metrics
    current_nominal_price: Optional[float] = None
    max_nominal_price: Optional[float] = None
    days_since_high: Optional[int] = None


def compute_ticker_gap_metrics(
    ticker: str,
    const_prices: pd.Series,
    nominal_prices: Optional[pd.Series] = None
) -> Optional[GapMetrics]:
    """
    Compute gap metrics for a single ticker.
    
    Args:
        ticker: Stock ticker symbol
        const_prices: Series with date index and constant-dollar prices
        nominal_prices: Optional series with nominal prices for reference
        
    Returns:
        GapMetrics object or None if calculation fails
    """
    # Remove NaN values
    const_prices = const_prices.dropna()
    
    if const_prices.empty:
        logger.warning(f"No valid prices for {ticker}")
        return None
    
    if len(const_prices) < 2:
        logger.warning(f"Insufficient price data for {ticker}")
        return None
    
    # Find maximum constant-dollar price
    max_const_price = const_prices.max()
    max_date = const_prices.idxmax()
    
    # Get current (latest) constant-dollar price
    current_const_price = const_prices.iloc[-1]
    current_date = const_prices.index[-1]
    
    # Calculate gaps
    gap_abs = max_const_price - current_const_price
    gap_pct = (gap_abs / max_const_price) * 100 if max_const_price > 0 else 0.0
    
    # Calculate days since high
    days_since_high = (current_date - max_date).days
    
    # Get nominal prices if provided
    current_nominal = None
    max_nominal = None
    
    if nominal_prices is not None:
        nominal_prices = nominal_prices.dropna()
        if not nominal_prices.empty:
            current_nominal = nominal_prices.iloc[-1]
            if max_date in nominal_prices.index:
                max_nominal = nominal_prices[max_date]
    
    return GapMetrics(
        ticker=ticker,
        max_const_price=max_const_price,
        max_date=max_date,
        current_const_price=current_const_price,
        current_date=current_date,
        gap_pct=gap_pct,
        gap_abs=gap_abs,
        current_nominal_price=current_nominal,
        max_nominal_price=max_nominal,
        days_since_high=days_since_high,
    )


def compute_gap_metrics(
    const_prices_df: pd.DataFrame,
    nominal_prices_df: Optional[pd.DataFrame] = None
) -> pd.DataFrame:
    """
    Compute gap metrics for all tickers in the DataFrame.
    
    Args:
        const_prices_df: DataFrame with date index and ticker columns (constant-dollar prices)
        nominal_prices_df: Optional DataFrame with nominal prices for reference
        
    Returns:
        DataFrame with one row per ticker and columns:
        - ticker
        - max_const_price
        - max_date
        - current_const_price
        - current_date
        - gap_pct
        - gap_abs
        - current_nominal_price (if nominal_prices_df provided)
        - max_nominal_price (if nominal_prices_df provided)
        - days_since_high
    """
    logger.info(f"Computing gap metrics for {len(const_prices_df.columns)} tickers")
    
    metrics_list = []
    
    for ticker in const_prices_df.columns:
        const_prices = const_prices_df[ticker]
        
        nominal_prices = None
        if nominal_prices_df is not None and ticker in nominal_prices_df.columns:
            nominal_prices = nominal_prices_df[ticker]
        
        metrics = compute_ticker_gap_metrics(ticker, const_prices, nominal_prices)
        
        if metrics is not None:
            metrics_list.append(metrics)
    
    if not metrics_list:
        logger.error("No valid metrics computed")
        return pd.DataFrame()
    
    # Convert to DataFrame
    df = pd.DataFrame([
        {
            'ticker': m.ticker,
            'max_const_price': m.max_const_price,
            'max_date': m.max_date,
            'current_const_price': m.current_const_price,
            'current_date': m.current_date,
            'gap_pct': m.gap_pct,
            'gap_abs': m.gap_abs,
            'current_nominal_price': m.current_nominal_price,
            'max_nominal_price': m.max_nominal_price,
            'days_since_high': m.days_since_high,
        }
        for m in metrics_list
    ])
    
    logger.info(f"Computed metrics for {len(df)} tickers")
    
    return df


def get_summary_statistics(metrics_df: pd.DataFrame) -> Dict[str, float]:
    """
    Compute summary statistics across all tickers.
    
    Args:
        metrics_df: DataFrame with gap metrics
        
    Returns:
        Dict with summary statistics
    """
    if metrics_df.empty:
        return {}
    
    gap_pcts = metrics_df['gap_pct']
    
    return {
        'mean_gap_pct': gap_pcts.mean(),
        'median_gap_pct': gap_pcts.median(),
        'std_gap_pct': gap_pcts.std(),
        'min_gap_pct': gap_pcts.min(),
        'max_gap_pct': gap_pcts.max(),
        'count_near_high': (gap_pcts <= 5).sum(),  # Within 5% of high
        'count_far_from_high': (gap_pcts >= 50).sum(),  # 50%+ from high
        'total_tickers': len(metrics_df),
    }
