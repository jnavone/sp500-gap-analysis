"""
S&P 500 Constituents Fetcher

Fetches the current list of S&P 500 companies from Wikipedia and normalizes
ticker symbols for Yahoo Finance compatibility.

Source: https://en.wikipedia.org/wiki/List_of_S%26P_500_companies
"""

import logging
import requests
from bs4 import BeautifulSoup
from typing import List, Dict, Tuple

logger = logging.getLogger(__name__)

# Wikipedia URL for S&P 500 companies list
SP500_WIKIPEDIA_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

# Ticker symbol normalization mapping for Yahoo Finance
# Yahoo Finance uses '-' instead of '.' for class shares
TICKER_NORMALIZATION_MAP: Dict[str, str] = {
    'BRK.B': 'BRK-B',
    'BF.B': 'BF-B',
}


def normalize_ticker(ticker: str) -> str:
    """
    Normalize a ticker symbol for Yahoo Finance compatibility.
    
    Yahoo Finance uses '-' instead of '.' for class shares (e.g., BRK.B -> BRK-B).
    
    Args:
        ticker: The original ticker symbol
        
    Returns:
        Normalized ticker symbol for Yahoo Finance
    """
    # Check explicit mapping first
    if ticker in TICKER_NORMALIZATION_MAP:
        return TICKER_NORMALIZATION_MAP[ticker]
    
    # General rule: replace '.' with '-' for any ticker with period
    if '.' in ticker:
        normalized = ticker.replace('.', '-')
        logger.debug(f"Normalized ticker {ticker} -> {normalized}")
        return normalized
    
    return ticker


def get_sp500_constituents(use_cache: bool = True) -> Tuple[List[str], Dict[str, str]]:
    """
    Fetch the current S&P 500 constituents from Wikipedia.
    
    Args:
        use_cache: Whether to use cached data if available (not implemented here,
                  caching is handled at the application level)
                  
    Returns:
        Tuple of:
        - List of normalized ticker symbols for Yahoo Finance
        - Dict mapping original ticker to normalized ticker
    """
    logger.info(f"Fetching S&P 500 constituents from Wikipedia: {SP500_WIKIPEDIA_URL}")
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(SP500_WIKIPEDIA_URL, headers=headers, timeout=30)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'lxml')
        
        # Find the first table with id 'constituents'
        table = soup.find('table', {'id': 'constituents'})
        
        if table is None:
            # Fallback: find first wikitable
            table = soup.find('table', {'class': 'wikitable'})
        
        if table is None:
            raise ValueError("Could not find S&P 500 constituents table on Wikipedia")
        
        # Extract tickers from the table
        original_tickers = []
        rows = table.find_all('tr')[1:]  # Skip header row
        
        for row in rows:
            cells = row.find_all('td')
            if cells:
                # Ticker is in the first column
                ticker_cell = cells[0]
                ticker = ticker_cell.get_text(strip=True)
                if ticker:
                    original_tickers.append(ticker)
        
        logger.info(f"Found {len(original_tickers)} S&P 500 constituents")
        
        # Normalize tickers for Yahoo Finance
        ticker_mapping = {}
        normalized_tickers = []
        
        for ticker in original_tickers:
            normalized = normalize_ticker(ticker)
            ticker_mapping[ticker] = normalized
            normalized_tickers.append(normalized)
        
        # Log any normalizations that were applied
        normalized_count = sum(1 for k, v in ticker_mapping.items() if k != v)
        if normalized_count > 0:
            logger.info(f"Normalized {normalized_count} tickers for Yahoo Finance compatibility")
        
        return normalized_tickers, ticker_mapping
        
    except requests.RequestException as e:
        logger.error(f"Failed to fetch S&P 500 constituents: {e}")
        raise
    except Exception as e:
        logger.error(f"Error parsing S&P 500 constituents: {e}")
        raise


def get_ticker_info(tickers: List[str]) -> Dict[str, Dict]:
    """
    Get additional info about tickers (company name, sector, etc.) from Wikipedia.
    
    Args:
        tickers: List of ticker symbols
        
    Returns:
        Dict mapping ticker to info dict with 'name', 'sector', etc.
    """
    logger.info("Fetching ticker info from Wikipedia...")
    
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(SP500_WIKIPEDIA_URL, headers=headers, timeout=30)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.content, 'lxml')
        table = soup.find('table', {'id': 'constituents'})
        
        if table is None:
            table = soup.find('table', {'class': 'wikitable'})
        
        if table is None:
            return {}
        
        ticker_info = {}
        rows = table.find_all('tr')[1:]
        
        for row in rows:
            cells = row.find_all('td')
            if len(cells) >= 4:
                ticker = cells[0].get_text(strip=True)
                normalized_ticker = normalize_ticker(ticker)
                
                ticker_info[normalized_ticker] = {
                    'original_ticker': ticker,
                    'name': cells[1].get_text(strip=True) if len(cells) > 1 else '',
                    'sector': cells[2].get_text(strip=True) if len(cells) > 2 else '',
                    'sub_industry': cells[3].get_text(strip=True) if len(cells) > 3 else '',
                }
        
        return ticker_info
        
    except Exception as e:
        logger.warning(f"Failed to fetch ticker info: {e}")
        return {}
