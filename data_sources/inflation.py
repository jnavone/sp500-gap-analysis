"""
US CPI (Consumer Price Index) Data Fetcher

Fetches CPI-U (Consumer Price Index for All Urban Consumers) data from:
1. Primary: FRED API (Federal Reserve Economic Data) using CPIAUCSL series
2. Fallback: Bureau of Labor Statistics (BLS) public data

CPI Data Source Documentation:
- FRED CPIAUCSL: https://fred.stlouisfed.org/series/CPIAUCSL
  - Consumer Price Index for All Urban Consumers: All Items in U.S. City Average
  - Monthly, Seasonally Adjusted
  - Base Period: 1982-1984 = 100

Methodology:
- CPI is monthly data; stock prices are daily
- For each trading day, we use that month's CPI value
- Constant dollar conversion: P_const(t) = P_nom(t) * CPI(T) / CPI(t)
  where T is the base date (most recent date)
"""

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import pandas as pd
import requests
from joblib import Memory

logger = logging.getLogger(__name__)

# Cache configuration
CACHE_DIR = Path(__file__).parent.parent / "cache" / "inflation"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

memory = Memory(CACHE_DIR, verbose=0)

# FRED API configuration
FRED_API_BASE = "https://api.stlouisfed.org/fred/series/observations"
FRED_CPI_SERIES = "CPIAUCSL"  # CPI for All Urban Consumers: All Items


def _get_fred_api_key() -> Optional[str]:
    """Get FRED API key from environment variable."""
    return os.environ.get('FRED_API_KEY')


@memory.cache
def _fetch_cpi_from_fred_cached(
    start_date: str,
    end_date: str,
    cache_key: str
) -> Optional[pd.Series]:
    """Cached version of FRED CPI fetch."""
    return _fetch_cpi_from_fred_impl(start_date, end_date)


def _fetch_cpi_from_fred_impl(
    start_date: str,
    end_date: str
) -> Optional[pd.Series]:
    """
    Fetch CPI data from FRED API.
    
    Args:
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        
    Returns:
        Series with monthly datetime index and CPI values, or None if failed
    """
    api_key = _get_fred_api_key()
    
    if not api_key:
        logger.warning("FRED_API_KEY not set, will try fallback method")
        return None
    
    try:
        params = {
            'series_id': FRED_CPI_SERIES,
            'api_key': api_key,
            'file_type': 'json',
            'observation_start': start_date,
            'observation_end': end_date,
        }
        
        response = requests.get(FRED_API_BASE, params=params, timeout=30)
        response.raise_for_status()
        
        data = response.json()
        observations = data.get('observations', [])
        
        if not observations:
            logger.warning("No CPI observations returned from FRED")
            return None
        
        # Parse observations into Series
        dates = []
        values = []
        
        for obs in observations:
            date_str = obs['date']
            value_str = obs['value']
            
            if value_str != '.':  # FRED uses '.' for missing values
                dates.append(pd.to_datetime(date_str))
                values.append(float(value_str))
        
        cpi_series = pd.Series(values, index=pd.DatetimeIndex(dates), name='CPI')
        cpi_series.index.name = 'Date'
        
        logger.info(f"Fetched {len(cpi_series)} CPI observations from FRED")
        return cpi_series
        
    except Exception as e:
        logger.error(f"Failed to fetch CPI from FRED: {e}")
        return None


def _fetch_cpi_from_fredapi(
    start_date: str,
    end_date: str
) -> Optional[pd.Series]:
    """
    Fetch CPI data using the fredapi library.
    
    Args:
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        
    Returns:
        Series with monthly datetime index and CPI values, or None if failed
    """
    api_key = _get_fred_api_key()
    
    if not api_key:
        logger.warning("FRED_API_KEY not set for fredapi")
        return None
    
    try:
        from fredapi import Fred
        
        fred = Fred(api_key=api_key)
        cpi_series = fred.get_series(
            FRED_CPI_SERIES,
            observation_start=start_date,
            observation_end=end_date
        )
        
        cpi_series.name = 'CPI'
        cpi_series.index.name = 'Date'
        
        logger.info(f"Fetched {len(cpi_series)} CPI observations using fredapi")
        return cpi_series
        
    except ImportError:
        logger.warning("fredapi not installed, using direct API")
        return None
    except Exception as e:
        logger.error(f"Failed to fetch CPI using fredapi: {e}")
        return None


@memory.cache
def _fetch_cpi_fallback_cached(
    start_date: str,
    end_date: str,
    cache_key: str
) -> Optional[pd.Series]:
    """Cached version of fallback CPI fetch."""
    return _fetch_cpi_fallback_impl(start_date, end_date)


def _fetch_cpi_fallback_impl(
    start_date: str,
    end_date: str
) -> Optional[pd.Series]:
    """
    Fallback method to fetch CPI data without API key.
    
    Uses FRED's public data download endpoint which doesn't require authentication.
    
    Args:
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        
    Returns:
        Series with monthly datetime index and CPI values, or None if failed
    """
    try:
        # FRED provides CSV download without API key
        csv_url = (
            f"https://fred.stlouisfed.org/graph/fredgraph.csv"
            f"?id={FRED_CPI_SERIES}"
            f"&cosd={start_date}"
            f"&coed={end_date}"
        )
        
        logger.info(f"Fetching CPI from public FRED endpoint")
        
        df = pd.read_csv(csv_url, parse_dates=['observation_date'], index_col='observation_date')
        
        if df.empty:
            logger.warning("No CPI data returned from fallback endpoint")
            return None
        
        cpi_series = df[FRED_CPI_SERIES]
        cpi_series.name = 'CPI'
        cpi_series.index.name = 'Date'
        
        # Remove any NaN values
        cpi_series = cpi_series.dropna()
        
        logger.info(f"Fetched {len(cpi_series)} CPI observations from fallback endpoint")
        return cpi_series
        
    except Exception as e:
        logger.error(f"Failed to fetch CPI from fallback: {e}")
        return None


def get_cpi_data(
    years: int = 3,
    end_date: Optional[datetime] = None,
    use_cache: bool = True
) -> pd.Series:
    """
    Get CPI data for the specified period.
    
    Tries multiple sources in order:
    1. FRED API (if FRED_API_KEY is set)
    2. fredapi library (if installed and FRED_API_KEY is set)
    3. Public FRED CSV download (no API key required)
    
    Args:
        years: Number of years of data to fetch
        end_date: End date for the data (defaults to today)
        use_cache: Whether to use disk cache
        
    Returns:
        Series with monthly datetime index and CPI values
        
    Raises:
        RuntimeError: If all CPI data sources fail
    """
    if end_date is None:
        end_date = datetime.now()
    
    # Add extra month buffer for CPI lag
    start_date = end_date - timedelta(days=years * 365 + 60)
    
    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')
    
    # Cache key includes the month to refresh cache monthly
    cache_key = end_date.strftime('%Y-%m')
    
    cpi_series = None
    
    # Try FRED API with direct request
    if _get_fred_api_key():
        logger.info("Attempting to fetch CPI from FRED API...")
        if use_cache:
            cpi_series = _fetch_cpi_from_fred_cached(start_str, end_str, cache_key)
        else:
            cpi_series = _fetch_cpi_from_fred_impl(start_str, end_str)
    
    # Try fredapi library
    if cpi_series is None and _get_fred_api_key():
        logger.info("Attempting to fetch CPI using fredapi library...")
        cpi_series = _fetch_cpi_from_fredapi(start_str, end_str)
    
    # Try fallback public endpoint
    if cpi_series is None:
        logger.info("Attempting to fetch CPI from public FRED endpoint...")
        if use_cache:
            cpi_series = _fetch_cpi_fallback_cached(start_str, end_str, cache_key)
        else:
            cpi_series = _fetch_cpi_fallback_impl(start_str, end_str)
    
    if cpi_series is None or cpi_series.empty:
        raise RuntimeError(
            "Failed to fetch CPI data from all sources. "
            "Please check your internet connection or set FRED_API_KEY environment variable."
        )
    
    logger.info(f"CPI data range: {cpi_series.index.min()} to {cpi_series.index.max()}")
    logger.info(f"Latest CPI value: {cpi_series.iloc[-1]:.2f}")
    
    return cpi_series


def get_cpi_for_month(cpi_series: pd.Series, date: datetime) -> float:
    """
    Get the CPI value for the month of the given date.
    
    Args:
        cpi_series: Series with monthly CPI data
        date: The date to get CPI for
        
    Returns:
        CPI value for that month
        
    Raises:
        ValueError: If CPI data is not available for the month
    """
    # Get the first day of the month
    month_start = date.replace(day=1)
    
    # Try to find exact match
    if month_start in cpi_series.index:
        return cpi_series[month_start]
    
    # Try to find by year-month
    year_month = date.strftime('%Y-%m')
    matches = cpi_series[cpi_series.index.strftime('%Y-%m') == year_month]
    
    if not matches.empty:
        return matches.iloc[0]
    
    # If no exact match, use the most recent available CPI before this date
    prior_cpi = cpi_series[cpi_series.index <= date]
    
    if prior_cpi.empty:
        raise ValueError(f"No CPI data available for or before {date}")
    
    logger.debug(f"Using prior CPI value for {date}: {prior_cpi.index[-1]}")
    return prior_cpi.iloc[-1]
