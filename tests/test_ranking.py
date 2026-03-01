"""
Unit tests for ranking module.

Tests:
- Sorting by gap (ascending and descending)
- Tie-breaker handling
- Top N filtering
- Gap range filtering
"""

import pytest
import pandas as pd
import numpy as np

from core.ranking import (
    rank_by_gap,
    get_top_drawdowns,
    get_closest_to_high,
    filter_by_gap_range,
    format_output,
)


class TestRankByGap:
    """Tests for the rank_by_gap function."""
    
    def test_descending_sort(self):
        """Test that default sort is descending (largest gap first)."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C'],
            'gap_pct': [10.0, 50.0, 30.0],
            'gap_abs': [10.0, 50.0, 30.0],
        })
        
        result = rank_by_gap(metrics_df, ascending=False)
        
        assert list(result['ticker']) == ['B', 'C', 'A']
        assert list(result['rank']) == [1, 2, 3]
    
    def test_ascending_sort(self):
        """Test ascending sort (smallest gap first)."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C'],
            'gap_pct': [10.0, 50.0, 30.0],
            'gap_abs': [10.0, 50.0, 30.0],
        })
        
        result = rank_by_gap(metrics_df, ascending=True)
        
        assert list(result['ticker']) == ['A', 'C', 'B']
        assert list(result['rank']) == [1, 2, 3]
    
    def test_tie_breaker(self):
        """Test that gap_abs is used as tie-breaker."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C'],
            'gap_pct': [30.0, 30.0, 30.0],  # All same gap_pct
            'gap_abs': [20.0, 30.0, 10.0],  # Different gap_abs
        })
        
        result = rank_by_gap(metrics_df, ascending=False)
        
        # Should be sorted by gap_abs when gap_pct is tied
        assert list(result['ticker']) == ['B', 'A', 'C']
    
    def test_top_n_limit(self):
        """Test limiting to top N results."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D', 'E'],
            'gap_pct': [10.0, 50.0, 30.0, 40.0, 20.0],
            'gap_abs': [10.0, 50.0, 30.0, 40.0, 20.0],
        })
        
        result = rank_by_gap(metrics_df, ascending=False, top_n=3)
        
        assert len(result) == 3
        assert list(result['ticker']) == ['B', 'D', 'C']
    
    def test_empty_dataframe(self):
        """Test handling of empty DataFrame."""
        metrics_df = pd.DataFrame()
        
        result = rank_by_gap(metrics_df)
        
        assert result.empty
    
    def test_rank_column_added(self):
        """Test that rank column is added correctly."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B'],
            'gap_pct': [20.0, 10.0],
        })
        
        result = rank_by_gap(metrics_df)
        
        assert 'rank' in result.columns
        assert list(result['rank']) == [1, 2]
    
    def test_missing_gap_abs(self):
        """Test handling when gap_abs column is missing."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C'],
            'gap_pct': [10.0, 50.0, 30.0],
        })
        
        # Should not raise error, just sort by gap_pct only
        result = rank_by_gap(metrics_df)
        
        assert list(result['ticker']) == ['B', 'C', 'A']


class TestGetTopDrawdowns:
    """Tests for the get_top_drawdowns function."""
    
    def test_returns_top_n(self):
        """Test that correct number of top drawdowns are returned."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D', 'E'],
            'gap_pct': [10.0, 50.0, 30.0, 40.0, 20.0],
            'gap_abs': [10.0, 50.0, 30.0, 40.0, 20.0],
        })
        
        result = get_top_drawdowns(metrics_df, n=3)
        
        assert len(result) == 3
        assert result.iloc[0]['ticker'] == 'B'  # Largest drawdown
        assert result.iloc[0]['gap_pct'] == 50.0


class TestGetClosestToHigh:
    """Tests for the get_closest_to_high function."""
    
    def test_returns_closest_n(self):
        """Test that stocks closest to high are returned."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D', 'E'],
            'gap_pct': [10.0, 50.0, 5.0, 40.0, 2.0],
            'gap_abs': [10.0, 50.0, 5.0, 40.0, 2.0],
        })
        
        result = get_closest_to_high(metrics_df, n=3)
        
        assert len(result) == 3
        assert result.iloc[0]['ticker'] == 'E'  # Smallest gap (2%)
        assert result.iloc[1]['ticker'] == 'C'  # Second smallest (5%)


class TestFilterByGapRange:
    """Tests for the filter_by_gap_range function."""
    
    def test_min_gap_filter(self):
        """Test filtering by minimum gap."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C'],
            'gap_pct': [10.0, 50.0, 30.0],
        })
        
        result = filter_by_gap_range(metrics_df, min_gap_pct=25.0)
        
        assert len(result) == 2
        assert set(result['ticker']) == {'B', 'C'}
    
    def test_max_gap_filter(self):
        """Test filtering by maximum gap."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C'],
            'gap_pct': [10.0, 50.0, 30.0],
        })
        
        result = filter_by_gap_range(metrics_df, max_gap_pct=35.0)
        
        assert len(result) == 2
        assert set(result['ticker']) == {'A', 'C'}
    
    def test_both_filters(self):
        """Test filtering with both min and max."""
        metrics_df = pd.DataFrame({
            'ticker': ['A', 'B', 'C', 'D'],
            'gap_pct': [10.0, 50.0, 30.0, 25.0],
        })
        
        result = filter_by_gap_range(metrics_df, min_gap_pct=20.0, max_gap_pct=40.0)
        
        assert len(result) == 2
        assert set(result['ticker']) == {'C', 'D'}


class TestFormatOutput:
    """Tests for the format_output function."""
    
    def test_default_columns(self):
        """Test that default columns are included."""
        ranked_df = pd.DataFrame({
            'rank': [1, 2],
            'ticker': ['A', 'B'],
            'max_const_price': [100.123456, 200.987654],
            'current_const_price': [80.123456, 150.987654],
            'gap_pct': [19.876543, 24.876543],
            'gap_abs': [20.000000, 50.000000],
            'extra_col': ['foo', 'bar'],
        })
        
        result = format_output(ranked_df)
        
        # Should include standard columns
        assert 'rank' in result.columns
        assert 'ticker' in result.columns
        assert 'gap_pct' in result.columns
        
        # Should not include extra columns
        assert 'extra_col' not in result.columns
    
    def test_rounding(self):
        """Test that prices and percentages are rounded."""
        ranked_df = pd.DataFrame({
            'rank': [1],
            'ticker': ['A'],
            'max_const_price': [100.126789],
            'current_const_price': [80.124567],
            'gap_pct': [19.87654],
            'gap_abs': [20.002234],
        })
        
        result = format_output(ranked_df, price_decimals=2, pct_decimals=2)
        
        assert result.iloc[0]['max_const_price'] == 100.13
        assert result.iloc[0]['gap_pct'] == 19.88
    
    def test_include_dates(self):
        """Test including date columns in output."""
        ranked_df = pd.DataFrame({
            'rank': [1],
            'ticker': ['A'],
            'max_const_price': [100.0],
            'current_const_price': [80.0],
            'gap_pct': [20.0],
            'gap_abs': [20.0],
            'max_date': [pd.Timestamp('2024-01-15')],
            'current_date': [pd.Timestamp('2024-03-15')],
            'days_since_high': [60],
        })
        
        result = format_output(ranked_df, include_dates=True)
        
        assert 'max_date' in result.columns
        assert 'current_date' in result.columns
        assert 'days_since_high' in result.columns


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
