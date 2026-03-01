#!/usr/bin/env python3
"""
S&P 500 Inflation-Adjusted Gap Analysis - CLI Entry Point

Analyzes all S&P 500 stocks, adjusts prices for inflation using CPI data,
and ranks stocks by their gap from inflation-adjusted all-time high.

Usage:
    python app.py --years 3 --out results.csv
    python app.py --years 3 --out results.csv --parquet
    
For more options:
    python app.py --help

For the web interface:
    streamlit run web_app.py
"""

import sys
from ui.cli import parse_args, run_cli

if __name__ == "__main__":
    sys.exit(run_cli(parse_args()))
