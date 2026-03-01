"""
CLI Module

Provides command-line interface for the S&P 500 inflation analysis.

Usage:
    python app.py --years 3 --out results.csv
    python app.py --years 3 --out results.csv --parquet
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from data_sources import get_sp500_constituents, download_all_prices, get_cpi_data
from core import convert_to_constant_dollars, compute_gap_metrics, rank_by_gap
from core.ranking import format_output

logger = logging.getLogger(__name__)


def parse_args(args: Optional[list] = None) -> argparse.Namespace:
    """
    Parse command-line arguments.
    
    Args:
        args: Optional list of arguments (for testing)
        
    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description="S&P 500 Inflation-Adjusted Gap Analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python app.py --years 3 --out results.csv
    python app.py --years 5 --out analysis.csv --parquet
    python app.py --years 3 --out results.csv --include-dates
        """,
    )
    
    parser.add_argument(
        "--years",
        type=int,
        default=3,
        help="Number of years of historical data to analyze (default: 3)",
    )
    
    parser.add_argument(
        "--out", "-o",
        type=str,
        default="results.csv",
        help="Output CSV file path (default: results.csv)",
    )
    
    parser.add_argument(
        "--parquet",
        action="store_true",
        help="Also export results to Parquet format",
    )
    
    parser.add_argument(
        "--top",
        type=int,
        default=None,
        help="Limit to top N results (default: all)",
    )
    
    parser.add_argument(
        "--include-dates",
        action="store_true",
        help="Include date columns in output",
    )
    
    parser.add_argument(
        "--include-nominal",
        action="store_true",
        help="Include nominal (non-adjusted) price columns",
    )
    
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Disable disk caching (re-download all data)",
    )
    
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose logging",
    )
    
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging",
    )
    
    return parser.parse_args(args)


def setup_logging(verbose: bool = False, debug: bool = False):
    """Configure logging based on verbosity settings."""
    if debug:
        level = logging.DEBUG
    elif verbose:
        level = logging.INFO
    else:
        level = logging.WARNING
    
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%d/%m/%y %H:%M:%S",
    )


def run_cli(args: argparse.Namespace) -> int:
    """
    Run the CLI analysis.
    
    Args:
        args: Parsed command-line arguments
        
    Returns:
        Exit code (0 for success, non-zero for error)
    """
    setup_logging(args.verbose, args.debug)
    
    print(f"\n{'='*60}")
    print("S&P 500 Inflation-Adjusted Gap Analysis")
    print(f"{'='*60}\n")
    
    use_cache = not args.no_cache
    
    try:
        # Step 1: Get S&P 500 constituents
        print("[1/5] Fetching S&P 500 constituents...")
        tickers, ticker_mapping = get_sp500_constituents()
        print(f"      Found {len(tickers)} tickers")
        
        # Step 2: Download price data
        print(f"\n[2/5] Downloading {args.years} years of price data...")
        prices_df, failed_tickers = download_all_prices(
            tickers=tickers,
            years=args.years,
            use_cache=use_cache,
            show_progress=True,
        )
        print(f"      Downloaded: {len(prices_df.columns)} tickers")
        if failed_tickers:
            print(f"      Failed: {len(failed_tickers)} tickers")
        
        if prices_df.empty:
            print("\nERROR: No price data downloaded. Check your internet connection.")
            return 1
        
        # Step 3: Get CPI data
        print("\n[3/5] Fetching CPI inflation data...")
        cpi_data = get_cpi_data(years=args.years, use_cache=use_cache)
        print(f"      CPI range: {cpi_data.index.min().strftime('%d/%m/%y')} to {cpi_data.index.max().strftime('%d/%m/%y')}")
        
        # Step 4: Convert to constant dollars
        print("\n[4/5] Converting to constant dollars...")
        const_prices_df = convert_to_constant_dollars(prices_df, cpi_data)
        print(f"      Base date: {const_prices_df.index.max().strftime('%d/%m/%y')}")
        
        # Step 5: Compute metrics and ranking
        print("\n[5/5] Computing gap metrics and ranking...")
        
        metrics_df = compute_gap_metrics(
            const_prices_df,
            nominal_prices_df=prices_df,
        )
        
        ranked_df = rank_by_gap(metrics_df, ascending=False, top_n=args.top)
        
        output_df = format_output(
            ranked_df,
            include_nominal=True,
            include_dates=args.include_dates,
        )
        
        # Export results
        output_path = Path(args.out)
        output_df.to_csv(output_path, index=False)
        print(f"\n[OK] Saved CSV to: {output_path.absolute()}")
        
        if args.parquet:
            parquet_path = output_path.with_suffix('.parquet')
            output_df.to_parquet(parquet_path, index=False)
            print(f"[OK] Saved Parquet to: {parquet_path.absolute()}")
        
        # Print summary
        print(f"\n{'='*60}")
        print("Summary")
        print(f"{'='*60}")
        print(f"Total tickers analyzed: {len(output_df)}")
        print(f"Average gap from high: {output_df['gap_pct'].mean():.1f}%")
        print(f"Median gap from high: {output_df['gap_pct'].median():.1f}%")
        
        # Top 5 drawdowns
        print(f"\nTop 5 Largest Drawdowns from Inflation-Adjusted High:")
        print("-" * 85)
        top5 = output_df.head(5)[['rank', 'ticker', 'gap_pct', 'gap_abs', 'current_const_price', 'max_const_price', 'max_nominal_price']]
        for _, row in top5.iterrows():
            print(f"  {row['rank']:3}. {row['ticker']:6} | Nom Max: {row['max_nominal_price']:7.2f} USD | Adj Max: {row['max_const_price']:7.2f} USD | "
                  f"Current: {row['current_const_price']:7.2f} USD | Gap: {row['gap_abs']:7.2f} USD | {row['gap_pct']:5.1f}%")
        
        # Bottom 5 (closest to high)
        print(f"\nTop 5 Closest to Inflation-Adjusted High:")
        print("-" * 85)
        bottom5 = output_df.tail(5)[['rank', 'ticker', 'gap_pct', 'current_const_price', 'max_const_price', 'max_nominal_price']].iloc[::-1]
        for _, row in bottom5.iterrows():
            print(f"  {row['rank']:3}. {row['ticker']:6} | Nom Max: {row['max_nominal_price']:7.2f} USD | Adj Max: {row['max_const_price']:7.2f} USD | "
                  f"Current: {row['current_const_price']:7.2f} USD | Gap: {row['gap_pct']:5.1f}%")
        
        print(f"\n{'='*60}")
        print("Analysis complete!")
        print(f"{'='*60}\n")
        
        return 0
        
    except KeyboardInterrupt:
        print("\n\nAnalysis cancelled by user.")
        return 130
        
    except Exception as e:
        logger.exception("Analysis failed")
        print(f"\nERROR: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(run_cli(parse_args()))
