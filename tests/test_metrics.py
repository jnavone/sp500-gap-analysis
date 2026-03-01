"""
Unit tests for metrics module.

Tests:
- Gap calculation (percentage and absolute)
- Max price detection
- Edge cases (missing data, single data point)
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime

from core.metrics import (
    compute_ticker_gap_metrics,
    compute_gap_metrics,
    get_summary_statistics,
)


class TestComputeTickerGapMetrics:
    """Tests for the compute_ticker_gap_metrics function."""
    
    def test_basic_gap_calculation(self):
        """Test basic gap calculation between max and current price."""
        const_prices = pd.Series(
            [100.0, 120.0, 110.0, 90.0],
            index=pd.to_datetime([
                '2024-01-01', '2024-02-01', '2024-03-01', '2024-04-01'
            ]),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        assert result is not None
        assert result.ticker == 'AAPL'
        assert result.max_const_price == 120.0
        assert result.current_const_price == 90.0
        
        # Gap = (120 - 90) / 120 * 100 = 25%
        assert abs(result.gap_pct - 25.0) < 0.01
        
        # Absolute gap = 120 - 90 = 30
        assert result.gap_abs == 30.0
        
        # Max date should be Feb 1
        assert result.max_date == pd.Timestamp('2024-02-01')
    
    def test_at_all_time_high(self):
        """Test when current price is at all-time high (gap = 0)."""
        const_prices = pd.Series(
            [100.0, 110.0, 120.0],
            index=pd.to_datetime([
                '2024-01-01', '2024-02-01', '2024-03-01'
            ]),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        assert result.gap_pct == 0.0
        assert result.gap_abs == 0.0
        assert result.max_const_price == result.current_const_price
    
    def test_50_percent_drawdown(self):
        """Test 50% drawdown calculation."""
        const_prices = pd.Series(
            [100.0, 200.0, 100.0],
            index=pd.to_datetime([
                '2024-01-01', '2024-02-01', '2024-03-01'
            ]),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        # Gap = (200 - 100) / 200 * 100 = 50%
        assert abs(result.gap_pct - 50.0) < 0.01
    
    def test_nan_values_are_ignored(self):
        """Test that NaN values are properly ignored."""
        const_prices = pd.Series(
            [100.0, np.nan, 120.0, np.nan, 90.0],
            index=pd.to_datetime([
                '2024-01-01', '2024-02-01', '2024-03-01', 
                '2024-04-01', '2024-05-01'
            ]),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        assert result is not None
        assert result.max_const_price == 120.0
        assert result.current_const_price == 90.0
    
    def test_empty_series_returns_none(self):
        """Test that empty series returns None."""
        const_prices = pd.Series([], dtype=float)
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        assert result is None
    
    def test_all_nan_returns_none(self):
        """Test that all-NaN series returns None."""
        const_prices = pd.Series(
            [np.nan, np.nan, np.nan],
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01']),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        assert result is None
    
    def test_single_value_returns_none(self):
        """Test that single-value series returns None (insufficient data)."""
        const_prices = pd.Series(
            [100.0],
            index=pd.to_datetime(['2024-01-01']),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        assert result is None
    
    def test_days_since_high(self):
        """Test calculation of days since high."""
        const_prices = pd.Series(
            [100.0, 120.0, 110.0, 100.0],
            index=pd.to_datetime([
                '2024-01-01', '2024-01-15', '2024-02-01', '2024-02-15'
            ]),
        )
        
        result = compute_ticker_gap_metrics('AAPL', const_prices)
        
        # Days from Jan 15 to Feb 15 = 31 days
        assert result.days_since_high == 31


class TestComputeGapMetrics:
    """Tests for the compute_gap_metrics function."""
    
    def test_multiple_tickers(self):
        """Test gap metrics for multiple tickers."""
        const_prices_df = pd.DataFrame(
            {
                'AAPL': [100.0, 120.0, 100.0],  # 16.67% gap
                'MSFT': [100.0, 110.0, 100.0],  # 9.09% gap
                'GOOG': [100.0, 100.0, 100.0],  # 0% gap
            },
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01'])
        )
        
        result = compute_gap_metrics(const_prices_df)
        
        assert len(result) == 3
        assert 'ticker' in result.columns
        assert 'gap_pct' in result.columns
        
        # Check specific values
        aapl = result[result['ticker'] == 'AAPL'].iloc[0]
        assert abs(aapl['gap_pct'] - 16.67) < 0.1
        
        goog = result[result['ticker'] == 'GOOG'].iloc[0]
        assert goog['gap_pct'] == 0.0
    
    def test_with_nominal_prices(self):
        """Test that nominal prices are included when provided."""
        const_prices_df = pd.DataFrame(
            {'AAPL': [100.0, 120.0, 100.0]},
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01'])
        )
        
        nominal_prices_df = pd.DataFrame(
            {'AAPL': [98.0, 117.0, 97.0]},
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01'])
        )
        
        result = compute_gap_metrics(const_prices_df, nominal_prices_df)
        
        assert 'current_nominal_price' in result.columns
        assert result.iloc[0]['current_nominal_price'] == 97.0
    
    def test_skips_invalid_tickers(self):
        """Test that tickers with invalid data are skipped."""
        const_prices_df = pd.DataFrame(
            {
                'AAPL': [100.0, 120.0, 100.0],
                'INVALID': [np.nan, np.nan, np.nan],
            },
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01'])
        )
        
        result = compute_gap_metrics(const_prices_df)
        
        # Only AAPL should be in results
        assert len(result) == 1
        assert result.iloc[0]['ticker'] == 'AAPL'


class TestGetSummaryStatistics:
    """Tests for the get_summary_statistics function."""
    
    def test_basic_statistics(self):
        """Test basic summary statistics calculation."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D', 'E'],
            'gap_pct': [0.0, 10.0, 20.0, 50.0, 60.0],
        })
        
        result = get_summary_statistics(metrics_df)
        
        assert result['total_tickers'] == 5
        assert result['mean_gap_pct'] == 28.0
        assert result['median_gap_pct'] == 20.0
        assert result['min_gap_pct'] == 0.0
        assert result['max_gap_pct'] == 60.0
    
    def test_near_high_count(self):
        """Test count of stocks near high (≤5%)."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D'],
            'gap_pct': [0.0, 3.0, 5.0, 10.0],
        })
        
        result = get_summary_statistics(metrics_df)
        
        # 3 stocks have gap ≤ 5%
        assert result['count_near_high'] == 3
    
    def test_far_from_high_count(self):
        """Test count of stocks far from high (≥50%)."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D'],
            'gap_pct': [10.0, 40.0, 50.0, 70.0],
        })
        
        result = get_summary_statistics(metrics_df)
        
        # 2 stocks have gap ≥ 50%
        assert result['count_far_from_high'] == 2
    
    def test_empty_dataframe(self):
        """Test handling of empty DataFrame."""
        metrics_df = pd.DataFrame()
        
        result = get_summary_statistics(metrics_df)
        
        assert result == {}


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
