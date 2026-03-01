"""
Unit tests for inflation adjustment module.

Tests:
- Daily to monthly CPI mapping
- Constant-dollar conversion formula
- Edge cases (missing CPI data, timezone handling)
"""

import pytest
import pandas as pd
import numpy as np
from datetime import datetime

from core.inflation_adjustment import (
    map_daily_to_monthly_cpi,
    convert_to_constant_dollars,
    get_inflation_rate,
)


class TestMapDailyToMonthlyCpi:
    """Tests for the map_daily_to_monthly_cpi function."""
    
    def test_basic_mapping(self):
        """Test that daily dates are correctly mapped to monthly CPI."""
        # Create monthly CPI data
        cpi_series = pd.Series(
            [300.0, 301.0, 302.0],
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01']),
            name='CPI'
        )
        
        # Create daily dates within those months
        daily_dates = pd.DatetimeIndex([
            '2024-01-15',
            '2024-01-28',
            '2024-02-10',
            '2024-03-05',
            '2024-03-20',
        ])
        
        result = map_daily_to_monthly_cpi(daily_dates, cpi_series)
        
        # All January dates should map to January CPI (300.0)
        assert result['2024-01-15'] == 300.0
        assert result['2024-01-28'] == 300.0
        
        # February date should map to February CPI (301.0)
        assert result['2024-02-10'] == 301.0
        
        # March dates should map to March CPI (302.0)
        assert result['2024-03-05'] == 302.0
        assert result['2024-03-20'] == 302.0
    
    def test_missing_month_uses_prior(self):
        """Test that missing months fall back to prior CPI."""
        # CPI data with gap in February
        cpi_series = pd.Series(
            [300.0, 302.0],
            index=pd.to_datetime(['2024-01-01', '2024-03-01']),
            name='CPI'
        )
        
        daily_dates = pd.DatetimeIndex(['2024-02-15'])
        
        result = map_daily_to_monthly_cpi(daily_dates, cpi_series)
        
        # February should use January CPI since Feb is missing
        assert result['2024-02-15'] == 300.0
    
    def test_empty_cpi_raises_error(self):
        """Test that empty CPI series raises ValueError."""
        cpi_series = pd.Series([], dtype=float, name='CPI')
        daily_dates = pd.DatetimeIndex(['2024-01-15'])
        
        with pytest.raises(ValueError, match="CPI series is empty"):
            map_daily_to_monthly_cpi(daily_dates, cpi_series)
    
    def test_date_before_cpi_raises_error(self):
        """Test that dates before CPI data raise ValueError."""
        cpi_series = pd.Series(
            [300.0],
            index=pd.to_datetime(['2024-06-01']),
            name='CPI'
        )
        
        daily_dates = pd.DatetimeIndex(['2024-01-15'])
        
        with pytest.raises(ValueError, match="No CPI data available"):
            map_daily_to_monthly_cpi(daily_dates, cpi_series)


class TestConvertToConstantDollars:
    """Tests for the convert_to_constant_dollars function."""
    
    def test_basic_conversion(self):
        """Test basic constant-dollar conversion formula."""
        # Price data
        prices_df = pd.DataFrame(
            {'AAPL': [100.0, 102.0, 105.0]},
            index=pd.to_datetime(['2024-01-15', '2024-02-15', '2024-03-15'])
        )
        
        # CPI data (increasing = inflation)
        cpi_series = pd.Series(
            [300.0, 303.0, 306.0],
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01']),
            name='CPI'
        )
        
        result = convert_to_constant_dollars(prices_df, cpi_series)
        
        # Base is March (CPI = 306)
        # Jan: $100 * (306/300) = $102.00
        # Feb: $102 * (306/303) = $103.01
        # Mar: $105 * (306/306) = $105.00
        
        assert abs(result.loc['2024-01-15', 'AAPL'] - 102.00) < 0.01
        assert abs(result.loc['2024-02-15', 'AAPL'] - 103.01) < 0.01
        assert abs(result.loc['2024-03-15', 'AAPL'] - 105.00) < 0.01
    
    def test_no_inflation_same_prices(self):
        """Test that with no inflation, prices remain unchanged."""
        prices_df = pd.DataFrame(
            {'AAPL': [100.0, 102.0, 105.0]},
            index=pd.to_datetime(['2024-01-15', '2024-02-15', '2024-03-15'])
        )
        
        # Constant CPI (no inflation)
        cpi_series = pd.Series(
            [300.0, 300.0, 300.0],
            index=pd.to_datetime(['2024-01-01', '2024-02-01', '2024-03-01']),
            name='CPI'
        )
        
        result = convert_to_constant_dollars(prices_df, cpi_series)
        
        # All prices should remain the same
        pd.testing.assert_frame_equal(result, prices_df)
    
    def test_deflation_decreases_old_prices(self):
        """Test that deflation (CPI decrease) decreases old prices."""
        prices_df = pd.DataFrame(
            {'AAPL': [100.0, 100.0]},
            index=pd.to_datetime(['2024-01-15', '2024-03-15'])
        )
        
        # Decreasing CPI (deflation)
        cpi_series = pd.Series(
            [300.0, 290.0],
            index=pd.to_datetime(['2024-01-01', '2024-03-01']),
            name='CPI'
        )
        
        result = convert_to_constant_dollars(prices_df, cpi_series)
        
        # Jan: $100 * (290/300) = $96.67
        # Mar: $100 * (290/290) = $100.00
        assert result.loc['2024-01-15', 'AAPL'] < 100.0
        assert result.loc['2024-03-15', 'AAPL'] == 100.0
    
    def test_empty_dataframe(self):
        """Test handling of empty price DataFrame."""
        prices_df = pd.DataFrame()
        cpi_series = pd.Series([300.0], index=pd.to_datetime(['2024-01-01']))
        
        result = convert_to_constant_dollars(prices_df, cpi_series)
        
        assert result.empty
    
    def test_multiple_tickers(self):
        """Test conversion works for multiple tickers."""
        prices_df = pd.DataFrame(
            {
                'AAPL': [100.0, 110.0],
                'MSFT': [200.0, 220.0],
                'GOOG': [150.0, 165.0],
            },
            index=pd.to_datetime(['2024-01-15', '2024-03-15'])
        )
        
        cpi_series = pd.Series(
            [300.0, 306.0],
            index=pd.to_datetime(['2024-01-01', '2024-03-01']),
            name='CPI'
        )
        
        result = convert_to_constant_dollars(prices_df, cpi_series)
        
        # All tickers should have the same adjustment factor applied
        adj_factor = 306.0 / 300.0  # 1.02
        
        assert abs(result.loc['2024-01-15', 'AAPL'] - 100.0 * adj_factor) < 0.01
        assert abs(result.loc['2024-01-15', 'MSFT'] - 200.0 * adj_factor) < 0.01
        assert abs(result.loc['2024-01-15', 'GOOG'] - 150.0 * adj_factor) < 0.01


class TestGetInflationRate:
    """Tests for the get_inflation_rate function."""
    
    def test_positive_inflation(self):
        """Test calculation of positive inflation rate."""
        cpi_series = pd.Series(
            [300.0, 330.0],
            index=pd.to_datetime(['2024-01-01', '2025-01-01']),
            name='CPI'
        )
        
        rate = get_inflation_rate(
            cpi_series,
            datetime(2024, 1, 15),
            datetime(2025, 1, 15)
        )
        
        # (330 - 300) / 300 = 0.10 = 10%
        assert abs(rate - 0.10) < 0.001
    
    def test_zero_inflation(self):
        """Test calculation with no inflation."""
        cpi_series = pd.Series(
            [300.0, 300.0],
            index=pd.to_datetime(['2024-01-01', '2025-01-01']),
            name='CPI'
        )
        
        rate = get_inflation_rate(
            cpi_series,
            datetime(2024, 1, 15),
            datetime(2025, 1, 15)
        )
        
        assert rate == 0.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
