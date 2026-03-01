# S&P 500 Inflation-Adjusted Gap Analysis

A production-ready Python application that analyzes all S&P 500 stocks, adjusts historical prices for inflation using CPI data, and ranks stocks by their gap from inflation-adjusted all-time high.

## Features

- **Full S&P 500 Coverage**: Automatically fetches current S&P 500 constituents from Wikipedia
- **Inflation Adjustment**: Converts all prices to constant dollars using CPI-U data from FRED
- **Gap Analysis**: Ranks stocks by distance from their inflation-adjusted all-time high
- **Dual Interface**: Both CLI and web UI (Streamlit)
- **Performance Optimized**: Concurrent downloads with caching
- **Robust**: Handles missing data, delisted tickers, and API failures gracefully

## Quick Start

### Installation

```bash
cd "c:\Prueba antigravity"
pip install -r requirements.txt
```

### Run CLI

```bash
# Basic usage - analyze last 3 years, output to CSV
python app.py --years 3 --out results.csv

# With Parquet export and verbose logging
python app.py --years 3 --out results.csv --parquet --verbose

# Include date columns in output
python app.py --years 3 --out results.csv --include-dates

# All options
python app.py --help
```

### Run Web UI

```bash
streamlit run web_app.py
```

Then open http://localhost:8501 in your browser.

## CLI Options

| Option | Description | Default |
|--------|-------------|---------|
| `--years` | Years of historical data | 3 |
| `--out`, `-o` | Output CSV path | results.csv |
| `--parquet` | Also export to Parquet | False |
| `--top` | Limit to top N results | All |
| `--include-dates` | Include date columns | False |
| `--include-nominal` | Include nominal prices | False |
| `--no-cache` | Disable disk caching | False |
| `--verbose`, `-v` | Verbose logging | False |
| `--debug` | Debug logging | False |

## Output Format

The output CSV/Parquet contains:

| Column | Description |
|--------|-------------|
| `rank` | Rank by gap (1 = largest drawdown) |
| `ticker` | Stock ticker symbol |
| `max_const_price` | Maximum inflation-adjusted price ($) |
| `current_const_price` | Current inflation-adjusted price ($) |
| `gap_pct` | Gap from high as percentage |
| `gap_abs` | Absolute gap in dollars |
| `max_date` | Date of inflation-adjusted high (optional) |
| `days_since_high` | Days since the high (optional) |

## Methodology

### Inflation Adjustment

All stock prices are converted to **constant dollars** (today's purchasing power) using the Consumer Price Index.

**Formula:**
```
P_const(t) = P_nom(t) × CPI(T) / CPI(t)
```

Where:
- `P_nom(t)` = Nominal stock price on day t
- `CPI(t)` = CPI value for the month containing day t
- `CPI(T)` = CPI value for the most recent month (base period)
- `P_const(t)` = Inflation-adjusted price in today's dollars

**Example:**
- Stock price was $100 in January 2023
- CPI in Jan 2023: 300
- CPI in Jan 2026: 330 (10% inflation)
- Constant-dollar price: 100 USD × 330/300 = **110 USD**

This means $100 in 2023 had the same purchasing power as $110 in 2026.

### Gap Calculation

```
gap_pct = (max_const_price - current_const_price) / max_const_price × 100
gap_abs = max_const_price - current_const_price
```

A stock trading at its inflation-adjusted high has `gap_pct = 0%`.
A stock 50% below its high has `gap_pct = 50%`.

### Data Sources

- **Stock Prices**: Yahoo Finance (adjusted close, accounts for splits/dividends)
- **S&P 500 Constituents**: [Wikipedia](https://en.wikipedia.org/wiki/List_of_S%26P_500_companies)
- **CPI Data**: [FRED CPIAUCSL](https://fred.stlouisfed.org/series/CPIAUCSL) - Consumer Price Index for All Urban Consumers: All Items in U.S. City Average

### CPI to Daily Mapping

CPI is published monthly. For each trading day, we use that month's CPI value:
- Jan 15, 2024 → uses January 2024 CPI
- Feb 28, 2024 → uses February 2024 CPI

If CPI for the current month isn't yet available (publication lag), we use the most recent available CPI.

## Sample Output

```
==================================================================
S&P 500 Inflation-Adjusted Gap Analysis
==================================================================

[1/5] Fetching S&P 500 constituents...
      Found 503 tickers

[2/5] Downloading 3 years of price data...
      Downloaded: 498 tickers
      Failed: 5 tickers

[3/5] Fetching CPI inflation data...
      CPI range: 2023-01 to 2026-01

[4/5] Converting to constant dollars...
      Base date: 31/01/26

[5/5] Computing gap metrics and ranking...

✓ Saved CSV to: results.csv

==================================================================
Summary
==================================================================
Total tickers analyzed: 498
Average gap from high: 23.4%
Median gap from high: 18.2%

Top 5 Largest Drawdowns from Inflation-Adjusted High:
------------------------------------------------------------
    1. ENPH   | Gap:  78.2% |  285.43 USD | Current:   79.32 USD | Adj Max:  364.75 USD | Nom Max:  355.20 USD
    2. SEDG   | Gap:  75.1% |  198.67 USD | Current:   66.12 USD | Adj Max:  264.79 USD | Nom Max:  258.10 USD
    3. PAYC   | Gap:  68.4% |  312.56 USD | Current:  144.21 USD | Adj Max:  456.77 USD | Nom Max:  445.30 USD
    ...

Top 5 Closest to Inflation-Adjusted High:
------------------------------------------------------------
  498. NVDA   | Gap:   2.1% | Current:  892.45 USD | Adj Max:  911.67 USD | Nom Max:  889.30 USD
  497. META   | Gap:   3.4% | Current:  578.23 USD | Adj Max:  598.56 USD | Nom Max:  583.90 USD
  496. COST   | Gap:   4.2% | Current:  723.89 USD | Adj Max:  755.67 USD | Nom Max:  737.10 USD
  ...

==================================================================
Analysis complete!
==================================================================
```

## Configuration

### FRED API Key (Optional)

For faster CPI data fetching, set a FRED API key:

```bash
# Windows
set FRED_API_KEY=your_api_key_here

# Powershell
$env:FRED_API_KEY = "your_api_key_here"

# Linux/macOS
export FRED_API_KEY=your_api_key_here
```

Get a free API key at: https://fred.stlouisfed.org/docs/api/api_key.html

Without an API key, the application uses FRED's public CSV download endpoint (slightly slower but fully functional).

## Project Structure

```
├── app.py                    # CLI entry point
├── web_app.py                # Streamlit web UI
├── requirements.txt          # Dependencies
├── README.md                 # This file
├── data_sources/
│   ├── __init__.py
│   ├── constituents.py       # S&P 500 ticker fetcher
│   ├── prices.py             # Yahoo Finance downloader
│   └── inflation.py          # CPI data fetcher
├── core/
│   ├── __init__.py
│   ├── inflation_adjustment.py  # Constant-dollar conversion
│   ├── metrics.py            # Gap calculation
│   └── ranking.py            # Sorting/ranking
├── ui/
│   ├── __init__.py
│   └── cli.py                # CLI logic
├── cache/                    # Disk cache (auto-created)
└── tests/
    ├── __init__.py
    ├── test_inflation.py
    ├── test_metrics.py
    └── test_ranking.py
```

## Running Tests

```bash
cd "c:\Prueba antigravity"
python -m pytest tests/ -v
```

## Performance

- **~500 tickers**: ~5-10 minutes on first run (with downloads)
- **Cached runs**: ~30 seconds
- **Caching**: Price data and CPI are cached to disk
- **Concurrency**: 10 concurrent downloads (configurable)

## Troubleshooting

### "No price data downloaded"
- Check your internet connection
- Some tickers may be delisted or have no data

### "Failed to fetch CPI data"
- FRED may be temporarily unavailable
- Try setting a FRED_API_KEY
- Check if https://fred.stlouisfed.org is accessible

### Ticker not found
- Some tickers require normalization (BRK.B → BRK-B)
- The app handles this automatically for known cases

## License

MIT License
