"""Core analysis module for inflation adjustment, metrics, and ranking."""

from .inflation_adjustment import map_daily_to_monthly_cpi, convert_to_constant_dollars
from .metrics import compute_gap_metrics
from .ranking import rank_by_gap

__all__ = [
    'map_daily_to_monthly_cpi',
    'convert_to_constant_dollars',
    'compute_gap_metrics',
    'rank_by_gap',
]
