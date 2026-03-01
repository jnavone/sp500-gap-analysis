"""
Ranking Module

Sorts and ranks stocks by their gap from inflation-adjusted all-time high.

Ranking criteria:
- Primary: gap_pct descending (largest drawdown from high first)
- Tie-breaker: gap_abs descending (larger absolute gap wins ties)
"""

import logging
from typing import List, Optional

import pandas as pd

logger = logging.getLogger(__name__)


def rank_by_gap(
    metrics_df: pd.DataFrame,
    ascending: bool = False,
    top_n: Optional[int] = None
) -> pd.DataFrame:
    """
    Rank stocks by their gap from inflation-adjusted high.
    
    Args:
        metrics_df: DataFrame with gap metrics (must have 'gap_pct' and 'gap_abs' columns)
        ascending: If False (default), largest gaps first (most below high).
                   If True, smallest gaps first (closest to high).
        top_n: Optional limit on number of results
        
    Returns:
        DataFrame sorted by gap with added 'rank' column
    """
    if metrics_df.empty:
        return metrics_df.copy()
    
    if 'gap_pct' not in metrics_df.columns:
        raise ValueError("metrics_df must have 'gap_pct' column")
    
    logger.info(f"Ranking {len(metrics_df)} stocks by gap from high")
    
    # Create a copy to avoid modifying the original
    ranked_df = metrics_df.copy()
    
    # Sort by gap_pct (primary) and gap_abs (secondary/tie-breaker)
    # Both in the same direction (ascending or descending)
    sort_columns = ['gap_pct']
    if 'gap_abs' in ranked_df.columns:
        sort_columns.append('gap_abs')
    
    ranked_df = ranked_df.sort_values(
        by=sort_columns,
        ascending=ascending
    )
    
    # Add rank column
    ranked_df['rank'] = range(1, len(ranked_df) + 1)
    
    # Limit to top_n if specified
    if top_n is not None and top_n > 0:
        ranked_df = ranked_df.head(top_n)
    
    # Reset index for clean output
    ranked_df = ranked_df.reset_index(drop=True)
    
    logger.info(f"Top gap: {ranked_df['gap_pct'].iloc[0]:.1f}% ({ranked_df['ticker'].iloc[0]})")
    logger.info(f"Bottom gap: {ranked_df['gap_pct'].iloc[-1]:.1f}% ({ranked_df['ticker'].iloc[-1]})")
    
    return ranked_df


def get_top_drawdowns(
    metrics_df: pd.DataFrame,
    n: int = 10
) -> pd.DataFrame:
    """
    Get the top N stocks with largest drawdowns from high.
    
    Args:
        metrics_df: DataFrame with gap metrics
        n: Number of top drawdowns to return
        
    Returns:
        DataFrame with top N drawdowns
    """
    return rank_by_gap(metrics_df, ascending=False, top_n=n)


def get_closest_to_high(
    metrics_df: pd.DataFrame,
    n: int = 10
) -> pd.DataFrame:
    """
    Get the top N stocks closest to their highs.
    
    Args:
        metrics_df: DataFrame with gap metrics
        n: Number of results to return
        
    Returns:
        DataFrame with N stocks closest to highs
    """
    return rank_by_gap(metrics_df, ascending=True, top_n=n)


def filter_by_gap_range(
    metrics_df: pd.DataFrame,
    min_gap_pct: Optional[float] = None,
    max_gap_pct: Optional[float] = None
) -> pd.DataFrame:
    """
    Filter stocks by gap percentage range.
    
    Args:
        metrics_df: DataFrame with gap metrics
        min_gap_pct: Minimum gap percentage (inclusive)
        max_gap_pct: Maximum gap percentage (inclusive)
        
    Returns:
        Filtered DataFrame
    """
    result = metrics_df.copy()
    
    if min_gap_pct is not None:
        result = result[result['gap_pct'] >= min_gap_pct]
    
    if max_gap_pct is not None:
        result = result[result['gap_pct'] <= max_gap_pct]
    
    return result


def get_output_columns(include_dates: bool = False) -> List[str]:
    """
    Get the standard output columns for the results table.
    
    Args:
        include_dates: Whether to include date columns
        
    Returns:
        List of column names in order
    """
    columns = [
        'rank',
        'ticker',
        'max_const_price',
        'current_const_price',
        'gap_pct',
        'gap_abs',
    ]
    
    if include_dates:
        columns.extend([
            'max_date',
            'current_date',
            'days_since_high',
        ])
    
    return columns


def format_output(
    ranked_df: pd.DataFrame,
    include_nominal: bool = False,
    include_dates: bool = False,
    price_decimals: int = 2,
    pct_decimals: int = 2
) -> pd.DataFrame:
    """
    Format the output DataFrame for display or export.
    
    Args:
        ranked_df: Ranked DataFrame with gap metrics
        include_nominal: Whether to include nominal price columns
        include_dates: Whether to include date columns
        price_decimals: Number of decimal places for prices
        pct_decimals: Number of decimal places for percentages
        
    Returns:
        Formatted DataFrame
    """
    # Select columns to include
    columns = get_output_columns(include_dates)
    
    if include_nominal:
        columns.extend(['current_nominal_price', 'max_nominal_price'])
    
    # Filter to existing columns
    columns = [c for c in columns if c in ranked_df.columns]
    
    output_df = ranked_df[columns].copy()
    
    # Round numeric columns
    price_cols = ['max_const_price', 'current_const_price', 'gap_abs', 
                  'current_nominal_price', 'max_nominal_price']
    for col in price_cols:
        if col in output_df.columns:
            output_df[col] = output_df[col].round(price_decimals)
    
    if 'gap_pct' in output_df.columns:
        output_df['gap_pct'] = output_df['gap_pct'].round(pct_decimals)
    
    return output_df
