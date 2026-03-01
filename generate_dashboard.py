#!/usr/bin/env python3
"""
S&P 500 Inflation-Adjusted Gap Analysis — Dashboard Generator

Runs the full analysis pipeline, enriches data with sector information,
and produces an interactive standalone HTML dashboard with Plotly charts.

Usage:
    python generate_dashboard.py
    python generate_dashboard.py --years 5 --output my_dashboard.html
"""

import argparse
import json
import logging
from datetime import datetime
from pathlib import Path

import pandas as pd

from data_sources import get_sp500_constituents, download_all_prices, get_cpi_data
from data_sources.constituents import get_ticker_info
from core import convert_to_constant_dollars, compute_gap_metrics, rank_by_gap
from core.metrics import get_summary_statistics

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)


def run_analysis(years: int = 3) -> dict:
    """Run the full analysis pipeline and return enriched data."""
    print(f"\n{'='*60}")
    print("  Generating Dashboard — S&P 500 Gap Analysis")
    print(f"{'='*60}\n")

    # Step 1: Constituents
    print("[1/6] Fetching S&P 500 constituents...")
    tickers, ticker_mapping = get_sp500_constituents()
    print(f"      Found {len(tickers)} tickers")

    # Step 2: Sector info
    print("[2/6] Fetching sector information...")
    ticker_info = get_ticker_info(tickers)
    print(f"      Got info for {len(ticker_info)} tickers")

    # Step 3: Prices
    print(f"[3/6] Downloading {years} years of price data...")
    prices_df, failed = download_all_prices(
        tickers=tickers, years=years, use_cache=True, show_progress=True
    )
    print(f"      Downloaded: {len(prices_df.columns)} tickers")

    # Step 4: CPI
    print("[4/6] Fetching CPI inflation data...")
    cpi_data = get_cpi_data(years=years, use_cache=True)
    print(f"      CPI range: {cpi_data.index.min().strftime('%d/%m/%y')} to {cpi_data.index.max().strftime('%d/%m/%y')}")

    # Step 5: Convert & analyze
    print("[5/6] Computing inflation-adjusted metrics...")
    const_prices_df = convert_to_constant_dollars(prices_df, cpi_data)
    metrics_df = compute_gap_metrics(const_prices_df, nominal_prices_df=prices_df)
    ranked_df = rank_by_gap(metrics_df, ascending=False)

    # Step 6: Enrich with sector
    print("[6/6] Enriching with sector data...")
    ranked_df['sector'] = ranked_df['ticker'].map(
        lambda t: ticker_info.get(t, {}).get('sector', 'Unknown')
    )
    ranked_df['company'] = ranked_df['ticker'].map(
        lambda t: ticker_info.get(t, {}).get('name', t)
    )

    stats = get_summary_statistics(ranked_df)

    return {
        'ranked_df': ranked_df,
        'stats': stats,
        'cpi_data': cpi_data,
        'years': years,
        'analysis_date': prices_df.index.max().strftime('%d/%m/%y'),
        'total_tickers': len(ranked_df),
    }


def generate_html(data: dict) -> str:
    """Generate the full standalone HTML dashboard."""

    df = data['ranked_df']
    stats = data['stats']
    analysis_date = data['analysis_date']
    years = data['years']

    # Prepare chart data
    # 1. Histogram bins
    hist_values = df['gap_pct'].tolist()

    # 2. Top 15 drawdowns
    top15 = df.head(15).copy()
    top15_tickers = top15['ticker'].tolist()
    top15_gaps = top15['gap_pct'].tolist()
    top15_companies = top15['company'].tolist()
    top15_current = top15['current_const_price'].tolist()
    top15_max_adj = top15['max_const_price'].tolist()
    top15_max_nom = top15['max_nominal_price'].tolist()

    # 3. Bottom 15 (closest to high)
    bottom15 = df.tail(15).iloc[::-1].copy()
    bot15_tickers = bottom15['ticker'].tolist()
    bot15_gaps = bottom15['gap_pct'].tolist()
    bot15_companies = bottom15['company'].tolist()

    # 4. Scatter data (all stocks)
    scatter_data = []
    for _, row in df.iterrows():
        scatter_data.append({
            'ticker': row['ticker'],
            'company': row['company'],
            'gap_pct': round(row['gap_pct'], 2),
            'current_price': round(row['current_const_price'], 2),
            'max_adj': round(row['max_const_price'], 2),
            'max_nom': round(row['max_nominal_price'], 2),
            'sector': row['sector'],
        })

    # 5. Sector aggregation for treemap
    sector_stats = df.groupby('sector').agg(
        avg_gap=('gap_pct', 'mean'),
        count=('ticker', 'count'),
        median_gap=('gap_pct', 'median'),
    ).reset_index()
    sector_stats = sector_stats.sort_values('avg_gap', ascending=False)

    treemap_labels = sector_stats['sector'].tolist()
    treemap_values = sector_stats['count'].tolist()
    treemap_colors = sector_stats['avg_gap'].tolist()
    treemap_text = [
        f"Avg gap: {row['avg_gap']:.1f}%<br>Median: {row['median_gap']:.1f}%<br>Stocks: {row['count']}"
        for _, row in sector_stats.iterrows()
    ]

    # 6. Unique sectors & colors for scatter
    sectors = sorted(df['sector'].unique().tolist())

    # KPI values
    at_ath = int((df['gap_pct'] == 0).sum())
    near_high = int((df['gap_pct'] <= 5).sum())
    big_drawdown = int((df['gap_pct'] >= 50).sum())
    avg_gap = stats.get('mean_gap_pct', 0)
    median_gap = stats.get('median_gap_pct', 0)
    total = data['total_tickers']

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>S&P 500 Inflation-Adjusted Gap Analysis</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet">
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  *, *::before, *::after {{ box-sizing: border-box; margin: 0; padding: 0; }}
  
  body {{
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    background: linear-gradient(160deg, #0a0a1a 0%, #0f0f23 30%, #1a1a2e 100%);
    color: #e0e0f0;
    min-height: 100vh;
    line-height: 1.6;
  }}

  .dashboard {{
    max-width: 1440px;
    margin: 0 auto;
    padding: 2rem 2.5rem;
  }}

  /* Header */
  .header {{
    text-align: center;
    margin-bottom: 2.5rem;
    padding: 2.5rem 0 1.5rem;
  }}
  .header h1 {{
    font-size: 2.4rem;
    font-weight: 800;
    background: linear-gradient(135deg, #00d4ff, #7b61ff, #ff006e);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
    letter-spacing: -0.5px;
    margin-bottom: 0.5rem;
  }}
  .header .subtitle {{
    font-size: 1rem;
    color: #8888aa;
    font-weight: 400;
  }}
  .header .date-badge {{
    display: inline-block;
    margin-top: 0.8rem;
    padding: 0.35rem 1rem;
    background: rgba(0, 212, 255, 0.1);
    border: 1px solid rgba(0, 212, 255, 0.25);
    border-radius: 2rem;
    font-size: 0.8rem;
    color: #00d4ff;
    font-weight: 500;
  }}

  /* KPI Cards */
  .kpi-row {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 1rem;
    margin-bottom: 2rem;
  }}
  .kpi-card {{
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.07);
    border-radius: 1rem;
    padding: 1.3rem 1.2rem;
    text-align: center;
    transition: transform 0.2s, border-color 0.2s;
    backdrop-filter: blur(12px);
  }}
  .kpi-card:hover {{
    transform: translateY(-3px);
    border-color: rgba(0, 212, 255, 0.3);
  }}
  .kpi-value {{
    font-size: 2rem;
    font-weight: 800;
    margin-bottom: 0.2rem;
  }}
  .kpi-label {{
    font-size: 0.78rem;
    color: #8888aa;
    font-weight: 500;
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }}
  .kpi-card:nth-child(1) .kpi-value {{ color: #00d4ff; }}
  .kpi-card:nth-child(2) .kpi-value {{ color: #7b61ff; }}
  .kpi-card:nth-child(3) .kpi-value {{ color: #a78bfa; }}
  .kpi-card:nth-child(4) .kpi-value {{ color: #10b981; }}
  .kpi-card:nth-child(5) .kpi-value {{ color: #ffbe0b; }}
  .kpi-card:nth-child(6) .kpi-value {{ color: #ff006e; }}

  /* Chart Grid */
  .chart-grid {{
    display: grid;
    gap: 1.5rem;
    margin-bottom: 1.5rem;
  }}
  .chart-grid.two-col {{ grid-template-columns: 1fr 1fr; }}
  .chart-grid.full {{ grid-template-columns: 1fr; }}

  .chart-card {{
    background: rgba(255,255,255,0.03);
    border: 1px solid rgba(255,255,255,0.06);
    border-radius: 1rem;
    padding: 1.5rem;
    overflow: hidden;
  }}
  .chart-card h3 {{
    font-size: 1rem;
    font-weight: 600;
    margin-bottom: 1rem;
    color: #c0c0d8;
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }}
  .chart-card h3 .icon {{ font-size: 1.2rem; }}

  /* Footer */
  .footer {{
    text-align: center;
    padding: 2rem 0 1rem;
    color: #555570;
    font-size: 0.78rem;
  }}
  .footer a {{ color: #7b61ff; text-decoration: none; }}

  /* Responsive */
  @media (max-width: 900px) {{
    .chart-grid.two-col {{ grid-template-columns: 1fr; }}
    .dashboard {{ padding: 1rem; }}
    .header h1 {{ font-size: 1.6rem; }}
    .kpi-row {{ grid-template-columns: repeat(3, 1fr); }}
  }}
  @media (max-width: 500px) {{
    .kpi-row {{ grid-template-columns: repeat(2, 1fr); }}
  }}
</style>
</head>
<body>
<div class="dashboard">

  <!-- Header -->
  <div class="header">
    <h1>S&P 500 Inflation-Adjusted Gap Analysis</h1>
    <p class="subtitle">Ranking stocks by distance from their inflation-adjusted all-time high ({years}-year window)</p>
    <span class="date-badge">Analysis date: {analysis_date}</span>
  </div>

  <!-- KPI Cards -->
  <div class="kpi-row">
    <div class="kpi-card">
      <div class="kpi-value">{total}</div>
      <div class="kpi-label">Stocks Analyzed</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-value">{avg_gap:.1f}%</div>
      <div class="kpi-label">Average Gap</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-value">{median_gap:.1f}%</div>
      <div class="kpi-label">Median Gap</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-value">{at_ath}</div>
      <div class="kpi-label">At All-Time High</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-value">{near_high}</div>
      <div class="kpi-label">Near High (&le;5%)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-value">{big_drawdown}</div>
      <div class="kpi-label">Big Drawdown (&ge;50%)</div>
    </div>
  </div>

  <!-- Row 1: Histogram (full width) -->
  <div class="chart-grid full">
    <div class="chart-card">
      <h3><span class="icon">📊</span> Gap Distribution — All S&P 500 Stocks</h3>
      <div id="chart-histogram"></div>
    </div>
  </div>

  <!-- Row 2: Top / Bottom drawdowns -->
  <div class="chart-grid two-col">
    <div class="chart-card">
      <h3><span class="icon">📉</span> Top 15 Largest Drawdowns</h3>
      <div id="chart-top15"></div>
    </div>
    <div class="chart-card">
      <h3><span class="icon">📈</span> Top 15 Closest to All-Time High</h3>
      <div id="chart-bottom15"></div>
    </div>
  </div>

  <!-- Row 3: Scatter + Treemap -->
  <div class="chart-grid two-col">
    <div class="chart-card">
      <h3><span class="icon">🔬</span> Gap vs. Price — By Sector</h3>
      <div id="chart-scatter"></div>
    </div>
    <div class="chart-card">
      <h3><span class="icon">🗺️</span> Average Gap by Sector</h3>
      <div id="chart-treemap"></div>
    </div>
  </div>

  <div class="footer">
    Data: Yahoo Finance &amp; FRED (CPIAUCSL) &bull; Built with Plotly.js &bull;
    Generated {datetime.now().strftime('%d/%m/%y %H:%M')}
  </div>

</div>

<script>
// Plotly global dark config
const darkLayout = {{
  paper_bgcolor: 'rgba(0,0,0,0)',
  plot_bgcolor: 'rgba(0,0,0,0)',
  font: {{ family: 'Inter, sans-serif', color: '#b0b0cc', size: 12 }},
  margin: {{ l: 50, r: 20, t: 10, b: 40 }},
  hoverlabel: {{ bgcolor: '#1e1e3a', bordercolor: '#444', font: {{ family: 'Inter', size: 13, color: '#e0e0f0' }} }},
  xaxis: {{ gridcolor: 'rgba(255,255,255,0.06)', zerolinecolor: 'rgba(255,255,255,0.08)' }},
  yaxis: {{ gridcolor: 'rgba(255,255,255,0.06)', zerolinecolor: 'rgba(255,255,255,0.08)' }},
}};
const config = {{ displayModeBar: false, responsive: true }};

// ============ 1) HISTOGRAM ============
Plotly.newPlot('chart-histogram', [{{
  x: {json.dumps(hist_values)},
  type: 'histogram',
  xbins: {{ start: 0, end: 90, size: 5 }},
  marker: {{
    color: {json.dumps(hist_values)},
    colorscale: [
      [0, '#10b981'],
      [0.3, '#00d4ff'],
      [0.6, '#7b61ff'],
      [1, '#ff006e']
    ],
    line: {{ color: 'rgba(255,255,255,0.15)', width: 1 }},
  }},
  hovertemplate: 'Gap: %{{x:.0f}}%<br>Stocks: %{{y}}<extra></extra>',
}}], {{
  ...darkLayout,
  height: 300,
  xaxis: {{ ...darkLayout.xaxis, title: {{ text: 'Gap from Inflation-Adjusted High (%)', font: {{ size: 12 }} }}, dtick: 10 }},
  yaxis: {{ ...darkLayout.yaxis, title: {{ text: 'Number of Stocks', font: {{ size: 12 }} }} }},
  bargap: 0.08,
}}, config);

// ============ 2) TOP 15 DRAWDOWNS ============
Plotly.newPlot('chart-top15', [{{
  y: {json.dumps(top15_tickers)}.reverse(),
  x: {json.dumps(top15_gaps)}.reverse(),
  type: 'bar',
  orientation: 'h',
  text: {json.dumps(top15_gaps)}.reverse().map(v => v.toFixed(1) + '%'),
  textposition: 'outside',
  textfont: {{ size: 11, color: '#ff006e' }},
  customdata: {json.dumps(top15_companies)}.reverse(),
  hovertemplate: '<b>%{{customdata}}</b> (%{{y}})<br>Gap: %{{x:.1f}}%<extra></extra>',
  marker: {{
    color: {json.dumps(top15_gaps)}.reverse(),
    colorscale: [[0, '#7b61ff'], [1, '#ff006e']],
    line: {{ width: 0 }},
    cornerradius: 4,
  }},
}}], {{
  ...darkLayout,
  height: 480,
  margin: {{ l: 60, r: 60, t: 10, b: 30 }},
  xaxis: {{ ...darkLayout.xaxis, title: {{ text: 'Gap %', font: {{ size: 11 }} }}, range: [0, 95] }},
  yaxis: {{ ...darkLayout.yaxis, tickfont: {{ size: 11, family: 'Inter', weight: 600 }} }},
}}, config);

// ============ 3) BOTTOM 15 (Closest) ============
Plotly.newPlot('chart-bottom15', [{{
  y: {json.dumps(bot15_tickers)},
  x: {json.dumps(bot15_gaps)},
  type: 'bar',
  orientation: 'h',
  text: {json.dumps(bot15_gaps)}.map(v => v.toFixed(1) + '%'),
  textposition: 'outside',
  textfont: {{ size: 11, color: '#10b981' }},
  customdata: {json.dumps(bot15_companies)},
  hovertemplate: '<b>%{{customdata}}</b> (%{{y}})<br>Gap: %{{x:.1f}}%<extra></extra>',
  marker: {{
    color: {json.dumps(bot15_gaps)},
    colorscale: [[0, '#10b981'], [1, '#00d4ff']],
    line: {{ width: 0 }},
    cornerradius: 4,
  }},
}}], {{
  ...darkLayout,
  height: 480,
  margin: {{ l: 60, r: 55, t: 10, b: 30 }},
  xaxis: {{ ...darkLayout.xaxis, title: {{ text: 'Gap %', font: {{ size: 11 }} }} }},
  yaxis: {{ ...darkLayout.yaxis, tickfont: {{ size: 11, family: 'Inter', weight: 600 }} }},
}}, config);

// ============ 4) SCATTER ============
const scatterData = {json.dumps(scatter_data)};
const sectors = {json.dumps(sectors)};
const sectorColors = [
  '#00d4ff', '#ff006e', '#ffbe0b', '#10b981', '#7b61ff',
  '#f472b6', '#fb923c', '#a78bfa', '#34d399', '#60a5fa',
  '#e879f9', '#fbbf24', '#22d3ee', '#f87171', '#c084fc'
];

const scatterTraces = sectors.map((sector, i) => {{
  const pts = scatterData.filter(d => d.sector === sector);
  return {{
    x: pts.map(d => d.gap_pct),
    y: pts.map(d => d.current_price),
    text: pts.map(d => d.ticker),
    customdata: pts.map(d => [d.company, d.sector]),
    mode: 'markers',
    type: 'scatter',
    name: sector.length > 22 ? sector.substring(0, 20) + '...' : sector,
    marker: {{
      color: sectorColors[i % sectorColors.length],
      size: 7,
      opacity: 0.8,
      line: {{ width: 0.5, color: 'rgba(255,255,255,0.2)' }},
    }},
    hovertemplate: '<b>%{{text}}</b><br>%{{customdata[0]}}<br>Sector: %{{customdata[1]}}<br>Gap: %{{x:.1f}}%<br>Price: %{{y:.2f}} USD<extra></extra>',
  }};
}});

Plotly.newPlot('chart-scatter', scatterTraces, {{
  ...darkLayout,
  height: 480,
  margin: {{ l: 55, r: 20, t: 10, b: 45 }},
  xaxis: {{ ...darkLayout.xaxis, title: {{ text: 'Gap from High (%)', font: {{ size: 11 }} }} }},
  yaxis: {{ ...darkLayout.yaxis, title: {{ text: 'Current Price (Constant USD)', font: {{ size: 11 }} }}, type: 'log' }},
  legend: {{ font: {{ size: 9 }}, bgcolor: 'rgba(0,0,0,0.3)', bordercolor: 'rgba(255,255,255,0.1)', borderwidth: 1, x: 1, xanchor: 'right', y: 1 }},
  showlegend: true,
}}, config);

// ============ 5) TREEMAP ============
Plotly.newPlot('chart-treemap', [{{
  type: 'treemap',
  labels: {json.dumps(treemap_labels)},
  parents: {json.dumps([''] * len(treemap_labels))},
  values: {json.dumps(treemap_values)},
  text: {json.dumps(treemap_text)},
  textinfo: 'label+text',
  textfont: {{ family: 'Inter', size: 12 }},
  marker: {{
    colors: {json.dumps(treemap_colors)},
    colorscale: [[0, '#10b981'], [0.3, '#00d4ff'], [0.6, '#7b61ff'], [1, '#ff006e']],
    line: {{ width: 2, color: '#1a1a2e' }},
    showscale: true,
    colorbar: {{
      title: {{ text: 'Avg Gap %', font: {{ size: 11, color: '#8888aa' }} }},
      thickness: 15,
      len: 0.6,
      tickfont: {{ color: '#8888aa', size: 10 }},
    }},
  }},
  hovertemplate: '<b>%{{label}}</b><br>%{{text}}<extra></extra>',
}}], {{
  ...darkLayout,
  height: 480,
  margin: {{ l: 5, r: 5, t: 5, b: 5 }},
}}, config);

</script>
</body>
</html>"""

    return html


def main():
    parser = argparse.ArgumentParser(description="Generate S&P 500 Gap Analysis Dashboard")
    parser.add_argument("--years", type=int, default=3, help="Years of data (default: 3)")
    parser.add_argument("--output", "-o", type=str, default="dashboard.html", help="Output HTML file")
    args = parser.parse_args()

    data = run_analysis(years=args.years)
    html = generate_html(data)

    output_path = Path(args.output)
    output_path.write_text(html, encoding='utf-8')

    print(f"\n[OK] Dashboard saved to: {output_path.absolute()}")
    print(f"     Open in your browser to view the interactive charts.\n")


if __name__ == "__main__":
    main()
