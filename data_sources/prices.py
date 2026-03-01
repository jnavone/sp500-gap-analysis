"""
Yahoo Finance Price Downloader

Downloads historical adjusted close prices from Yahoo Finance with:
- Disk caching via joblib
- Concurrent downloads with ThreadPoolExecutor
- Rate limiting and exponential backoff
- Robust error handling

Source: Yahoo Finance via yfinance library
"""

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd
import yfinance as yf
from joblib import Memory
from tqdm import tqdm

logger = logging.getLogger(__name__)

# Cache configuration
CACHE_DIR = Path(__file__).parent.parent / "cache" / "prices"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Create joblib memory cache
memory = Memory(CACHE_DIR, verbose=0)

# Download configuration
MAX_WORKERS = 10  # Number of concurrent downloads
RATE_LIMIT_DELAY = 0.1  # Seconds between requests
MAX_RETRIES = 3
BACKOFF_FACTOR = 2.0


@memory.cache
def _download_ticker_data_cached(
    ticker: str,
    start_date: str,
    end_date: str,
    cache_key: str  # Used for cache invalidation by date
) -> Optional[pd.DataFrame]:
    """
    Download price data for a single ticker (cached version).
    
    Args:
        ticker: Stock ticker symbol
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        cache_key: Cache key for invalidation
        
    Returns:
        DataFrame with date index and 'Adj Close' column, or None if failed
    """
    return _download_ticker_data_impl(ticker, start_date, end_date)


def _download_ticker_data_impl(
    ticker: str,
    start_date: str,
    end_date: str
) -> Optional[pd.DataFrame]:
    """
    Implementation of ticker data download with retries.
    """
    last_error = None
    
    for attempt in range(MAX_RETRIES):
        try:
            # Add delay for rate limiting
            if attempt > 0:
                delay = RATE_LIMIT_DELAY * (BACKOFF_FACTOR ** attempt)
                time.sleep(delay)
            
            # Download data using yfinance
            stock = yf.Ticker(ticker)
            df = stock.history(start=start_date, end=end_date, auto_adjust=True)
            
            if df.empty:
                logger.warning(f"No data returned for {ticker}")
                return None
            
            # Keep only the Close column (which is adjusted when auto_adjust=True)
            df = df[['Close']].copy()
            df.columns = ['Adj Close']
            
            # Ensure timezone-naive datetime index for consistency
            if df.index.tz is not None:
                df.index = df.index.tz_localize(None)
            
            # Convert index to date (remove time component)
            df.index = pd.to_datetime(df.index.date)
            df.index.name = 'Date'
            
            return df
            
        except Exception as e:
            last_error = e
            logger.debug(f"Attempt {attempt + 1}/{MAX_RETRIES} failed for {ticker}: {e}")
            continue
    
    logger.error(f"Failed to download {ticker} after {MAX_RETRIES} attempts: {last_error}")
    return None


def download_prices(
    ticker: str,
    years: int = 3,
    end_date: Optional[datetime] = None,
    use_cache: bool = True
) -> Optional[pd.DataFrame]:
    """
    Download adjusted close prices for a single ticker.
    
    Args:
        ticker: Stock ticker symbol (Yahoo Finance format)
        years: Number of years of history to download
        end_date: End date for the data (defaults to today)
        use_cache: Whether to use disk cache
        
    Returns:
        DataFrame with date index and 'Adj Close' column, or None if failed
    """
    if end_date is None:
        end_date = datetime.now()
    
    start_date = end_date - timedelta(days=years * 365 + 30)  # Extra buffer for trading days
    
    start_str = start_date.strftime('%Y-%m-%d')
    end_str = end_date.strftime('%Y-%m-%d')
    
    # Cache key includes the month to refresh cache monthly
    cache_key = end_date.strftime('%Y-%m')
    
    if use_cache:
        return _download_ticker_data_cached(ticker, start_str, end_str, cache_key)
    else:
        return _download_ticker_data_impl(ticker, start_str, end_str)


def download_all_prices(
    tickers: List[str],
    years: int = 3,
    end_date: Optional[datetime] = None,
    use_cache: bool = True,
    max_workers: int = MAX_WORKERS,
    show_progress: bool = True
) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """
    Download adjusted close prices for multiple tickers concurrently.
    
    Args:
        tickers: List of stock ticker symbols
        years: Number of years of history to download
        end_date: End date for the data (defaults to today)
        use_cache: Whether to use disk cache
        max_workers: Number of concurrent download threads
        show_progress: Whether to show progress bar
        
    Returns:
        Tuple of:
        - DataFrame with date index and ticker columns containing adjusted close prices
        - Dict of failed tickers with error reasons
    """
    if end_date is None:
        end_date = datetime.now()
    
    logger.info(f"Downloading prices for {len(tickers)} tickers ({years} years)")
    
    results: Dict[str, pd.DataFrame] = {}
    failed_tickers: Dict[str, str] = {}
    
    # Use ThreadPoolExecutor for concurrent downloads
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all download tasks
        future_to_ticker = {
            executor.submit(
                download_prices,
                ticker,
                years,
                end_date,
                use_cache
            ): ticker
            for ticker in tickers
        }
        
        # Process completed tasks with progress bar
        iterator = as_completed(future_to_ticker)
        if show_progress:
            iterator = tqdm(
                iterator,
                total=len(tickers),
                desc="Downloading prices",
                unit="ticker"
            )
        
        for future in iterator:
            ticker = future_to_ticker[future]
            
            try:
                df = future.result()
                
                if df is not None and not df.empty:
                    results[ticker] = df
                else:
                    failed_tickers[ticker] = "No data available"
                    
            except Exception as e:
                failed_tickers[ticker] = str(e)
                logger.warning(f"Failed to download {ticker}: {e}")
    
    # Combine all results into a single DataFrame
    if not results:
        logger.error("No price data downloaded successfully")
        return pd.DataFrame(), failed_tickers
    
    # Merge all DataFrames on date index
    all_prices = pd.DataFrame()
    
    for ticker, df in results.items():
        if all_prices.empty:
            all_prices = df.rename(columns={'Adj Close': ticker})
        else:
            all_prices = all_prices.join(
                df.rename(columns={'Adj Close': ticker}),
                how='outer'
            )
    
    # Sort index
    all_prices = all_prices.sort_index()
    
    # Log summary
    success_count = len(results)
    fail_count = len(failed_tickers)
    logger.info(
        f"Downloaded prices: {success_count} successful, {fail_count} failed"
    )
    
    if failed_tickers:
        logger.warning(f"Failed tickers: {list(failed_tickers.keys())[:10]}...")
    
    return all_prices, failed_tickers


def get_latest_prices(prices_df: pd.DataFrame) -> pd.Series:
    """
    Get the latest available price for each ticker.
    
    Args:
        prices_df: DataFrame with date index and ticker columns
        
    Returns:
        Series with ticker index and latest price values
    """
    # Get the last non-null value for each ticker
    latest = prices_df.apply(lambda col: col.dropna().iloc[-1] if not col.dropna().empty else None)
    return latest


def get_price_series(prices_df: pd.DataFrame, ticker: str) -> pd.Series:
    """
    Get the price series for a specific ticker.
    
    Args:
        prices_df: DataFrame with date index and ticker columns
        ticker: Ticker symbol
        
    Returns:
        Series with date index and price values
    """
    if ticker not in prices_df.columns:
        raise ValueError(f"Ticker {ticker} not found in price data")
    
    return prices_df[ticker].dropna()
