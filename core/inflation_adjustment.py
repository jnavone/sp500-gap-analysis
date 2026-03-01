"""
Inflation Adjustment Module

Converts nominal stock prices to constant dollars using CPI data.

Methodology:
- CPI is monthly; stock prices are daily
- For each trading day, we use that month's CPI value
- Convert nominal price P(t) to constant dollars (base = latest day T):
  
  P_const(t) = P_nom(t) × CPI(T) / CPI(t)

Where:
- P_nom(t) = nominal price on day t
- CPI(t) = CPI value for the month containing day t
- CPI(T) = CPI value for the base month (most recent)
- P_const(t) = price in constant dollars (today's dollars)

This means older prices are adjusted upward to reflect what they would
be worth in today's dollars, accounting for inflation.
"""

import logging
from datetime import datetime
from typing import Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def map_daily_to_monthly_cpi(
    daily_dates: pd.DatetimeIndex,
    cpi_series: pd.Series
) -> pd.Series:
    """
    Map daily dates to their corresponding monthly CPI values.
    
    For each trading day, returns the CPI value for that month.
    If CPI for a month is not yet available (data lag), uses the most
    recent available CPI.
    
    Args:
        daily_dates: DatetimeIndex of trading days
        cpi_series: Series with monthly CPI data (datetime index, float values)
        
    Returns:
        Series with same index as daily_dates, containing CPI values
        
    Raises:
        ValueError: If CPI data doesn't cover the required period
    """
    if cpi_series.empty:
        raise ValueError("CPI series is empty")
    
    # Create a year-month index for CPI lookup
    cpi_year_month = {
        date.strftime('%Y-%m'): value 
        for date, value in cpi_series.items()
    }
    
    cpi_values = []
    last_valid_cpi = None
    
    for date in daily_dates:
        year_month = date.strftime('%Y-%m')
        
        if year_month in cpi_year_month:
            cpi_value = cpi_year_month[year_month]
            last_valid_cpi = cpi_value
        else:
            # CPI not available for this month, try to use prior month
            if last_valid_cpi is not None:
                cpi_value = last_valid_cpi
                logger.debug(f"Using prior CPI value for {date}")
            else:
                # Look for the most recent CPI before this date
                prior_dates = [d for d in cpi_series.index if d <= date]
                if prior_dates:
                    cpi_value = cpi_series[max(prior_dates)]
                    last_valid_cpi = cpi_value
                else:
                    raise ValueError(f"No CPI data available for or before {date}")
        
        cpi_values.append(cpi_value)
    
    result = pd.Series(cpi_values, index=daily_dates, name='CPI')
    
    logger.debug(f"Mapped {len(result)} daily dates to CPI values")
    logger.debug(f"CPI range used: {result.min():.2f} to {result.max():.2f}")
    
    return result


def convert_to_constant_dollars(
    prices_df: pd.DataFrame,
    cpi_series: pd.Series,
    base_date: Optional[datetime] = None
) -> pd.DataFrame:
    """
    Convert nominal prices to constant dollars using CPI.
    
    Formula: P_const(t) = P_nom(t) × CPI(T) / CPI(t)
    
    Args:
        prices_df: DataFrame with date index and ticker columns (nominal prices)
        cpi_series: Series with monthly CPI data
        base_date: The base date T for constant dollar calculation.
                   Defaults to the last date in prices_df.
                   Prices will be expressed in terms of this date's dollars.
                   
    Returns:
        DataFrame with same structure as prices_df but with constant-dollar prices
        
    Example:
        If CPI in Jan 2023 was 300 and CPI in Jan 2026 is 330:
        - A stock priced at $100 in Jan 2023
        - Converts to: $100 × 330/300 = $110 in Jan 2026 dollars
        
        This means $100 in 2023 had the same purchasing power as $110 in 2026.
    """
    if prices_df.empty:
        return prices_df.copy()
    
    # Determine base date (most recent date)
    if base_date is None:
        base_date = prices_df.index.max()
    
    logger.info(f"Converting to constant dollars with base date: {base_date}")
    
    # Map daily dates to CPI values
    daily_cpi = map_daily_to_monthly_cpi(prices_df.index, cpi_series)
    
    # Get the base CPI (CPI for the base date's month)
    base_year_month = base_date.strftime('%Y-%m')
    base_cpi_matches = cpi_series[cpi_series.index.strftime('%Y-%m') == base_year_month]
    
    if base_cpi_matches.empty:
        # Use the most recent CPI available
        base_cpi = cpi_series.iloc[-1]
        logger.warning(f"No CPI for base month {base_year_month}, using latest: {base_cpi:.2f}")
    else:
        base_cpi = base_cpi_matches.iloc[0]
    
    logger.info(f"Base CPI value: {base_cpi:.2f}")
    
    # Calculate adjustment factor for each date
    # adjustment(t) = CPI(T) / CPI(t)
    adjustment_factor = base_cpi / daily_cpi
    
    # Apply adjustment to all prices
    # This broadcasts the adjustment factor across all ticker columns
    constant_prices_df = prices_df.multiply(adjustment_factor, axis=0)
    
    logger.info(
        f"Adjustment factor range: {adjustment_factor.min():.4f} to {adjustment_factor.max():.4f}"
    )
    
    return constant_prices_df


def get_inflation_rate(
    cpi_series: pd.Series,
    start_date: datetime,
    end_date: datetime
) -> float:
    """
    Calculate the cumulative inflation rate between two dates.
    
    Args:
        cpi_series: Series with monthly CPI data
        start_date: Start date
        end_date: End date
        
    Returns:
        Cumulative inflation rate as a decimal (e.g., 0.10 for 10% inflation)
    """
    start_cpi = cpi_series[cpi_series.index <= start_date].iloc[-1]
    end_cpi = cpi_series[cpi_series.index <= end_date].iloc[-1]
    
    inflation_rate = (end_cpi - start_cpi) / start_cpi
    
    return inflation_rate


def get_annualized_inflation_rate(
    cpi_series: pd.Series,
    start_date: datetime,
    end_date: datetime
) -> float:
    """
    Calculate the annualized inflation rate between two dates.
    
    Args:
        cpi_series: Series with monthly CPI data
        start_date: Start date
        end_date: End date
        
    Returns:
        Annualized inflation rate as a decimal
    """
    cumulative = get_inflation_rate(cpi_series, start_date, end_date)
    
    # Calculate number of years
    days = (end_date - start_date).days
    years = days / 365.25
    
    if years <= 0:
        return 0.0
    
    # Convert to annualized rate
    annualized = (1 + cumulative) ** (1 / years) - 1
    
    return annualized
