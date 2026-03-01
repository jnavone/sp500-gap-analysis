#!/usr/bin/env python3
"""
S&P 500 Inflation-Adjusted Gap Analysis - Streamlit Web UI

A web interface for exploring S&P 500 stocks ranked by their gap from
inflation-adjusted all-time high.

Features:
- Sortable, searchable results table
- Individual stock charts (nominal vs constant-dollar prices)
- Summary statistics and insights

Run with:
    streamlit run web_app.py
"""

import logging
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from data_sources import get_sp500_constituents, download_all_prices, get_cpi_data, get_ticker_info
from core import convert_to_constant_dollars, compute_gap_metrics, rank_by_gap
from core.metrics import get_summary_statistics
from core.ranking import format_output

# Configure logging
logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)

# Page configuration
st.set_page_config(
    page_title="S&P 500 Inflation Gap Analysis",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown("""
<style>
    .metric-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        padding: 1.5rem;
        border-radius: 1rem;
        color: white;
        text-align: center;
        margin: 0.5rem 0;
    }
    .metric-value {
        font-size: 2.5rem;
        font-weight: bold;
    }
    .metric-label {
        font-size: 0.9rem;
        opacity: 0.9;
    }
    .stDataFrame {
        font-size: 0.9rem;
    }
    div[data-testid="stSidebarContent"] {
        padding-top: 2rem;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=3600, show_spinner=False)
def load_data(years: int):
    """Load and process all data with caching."""
    # Get S&P 500 constituents
    tickers, ticker_mapping = get_sp500_constituents()
    
    # Download prices
    prices_df, failed_tickers = download_all_prices(
        tickers=tickers,
        years=years,
        use_cache=True,
        show_progress=False,
    )
    
    # Get CPI data
    cpi_data = get_cpi_data(years=years, use_cache=True)
    
    # Convert to constant dollars
    const_prices_df = convert_to_constant_dollars(prices_df, cpi_data)
    
    # Get ticker info (company names, sectors)
    ticker_info = get_ticker_info(tickers)
    
    # Compute metrics
    metrics_df = compute_gap_metrics(const_prices_df, nominal_prices_df=prices_df)
    ranked_df = rank_by_gap(metrics_df, ascending=False)
    
    # Add company names to ranked_df
    ranked_df['company'] = ranked_df['ticker'].map(
        lambda t: ticker_info.get(t, {}).get('name', 'Unknown')
    )
    
    return {
        'tickers': tickers,
        'prices_df': prices_df,
        'const_prices_df': const_prices_df,
        'cpi_data': cpi_data,
        'ranked_df': ranked_df,
        'failed_tickers': failed_tickers,
        'ticker_info': ticker_info,
    }


def create_price_chart(
    ticker: str,
    prices_df: pd.DataFrame,
    const_prices_df: pd.DataFrame,
) -> go.Figure:
    """Create an interactive chart comparing nominal and constant-dollar prices."""
    
    nominal_prices = prices_df[ticker].dropna()
    const_prices = const_prices_df[ticker].dropna()
    
    fig = go.Figure()
    
    # Nominal price trace
    fig.add_trace(
        go.Scatter(
            x=nominal_prices.index,
            y=nominal_prices.values,
            mode='lines',
            name='Nominal Price',
            line=dict(color='#3b82f6', width=2),
            hovertemplate='%{x|%d/%m/%y}<br>Nominal: %{y:.2f} USD<extra></extra>',
        )
    )
    
    # Add nominal high marker
    nom_max_idx = nominal_prices.idxmax()
    nom_max_val = nominal_prices.max()
    fig.add_trace(
        go.Scatter(
            x=[nom_max_idx],
            y=[nom_max_val],
            mode='markers',
            name='Nominal High',
            marker=dict(color='#3b82f6', size=12, symbol='star'),
            hovertemplate=f'Nominal High<br>%{{x|%d/%m/%y}}<br>{{y:.2f}} USD<extra></extra>',
        )
    )
    
    # Constant-dollar price trace
    fig.add_trace(
        go.Scatter(
            x=const_prices.index,
            y=const_prices.values,
            mode='lines',
            name='Inflation-Adjusted',
            line=dict(color='#10b981', width=2),
            hovertemplate='%{x|%d/%m/%y}<br>Adjusted: %{y:.2f} USD<extra></extra>',
        )
    )
    
    # Add constant-dollar high marker
    const_max_idx = const_prices.idxmax()
    const_max_val = const_prices.max()
    fig.add_trace(
        go.Scatter(
            x=[const_max_idx],
            y=[const_max_val],
            mode='markers',
            name='Adjusted High',
            marker=dict(color='#10b981', size=12, symbol='star'),
            hovertemplate=f'Adjusted High<br>%{{x|%d/%m/%y}}<br>{{y:.2f}} USD<extra></extra>',
        )
    )
    
    # Add current price marker
    fig.add_trace(
        go.Scatter(
            x=[const_prices.index[-1]],
            y=[const_prices.iloc[-1]],
            mode='markers',
            name='Current',
            marker=dict(color='#f59e0b', size=10, symbol='circle'),
            hovertemplate=f'Current<br>%{{x|%d/%m/%y}}<br>{{y:.2f}} USD<extra></extra>',
        )
    )
    
    fig.update_layout(
        height=600,
        showlegend=True,
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5,
        ),
        hovermode='x unified',
        template='plotly_white',
    )
    
    fig.update_yaxes(title_text="Price (USD)", ticksuffix=" USD")
    fig.update_xaxes(title_text="Date")
    
    return fig


def show_only_chart(ticker: str, data: dict, years: int):
    """Display only the chart for a specific ticker."""
    prices_df = data['prices_df']
    const_prices_df = data['const_prices_df']
    ranked_df = data['ranked_df']
    
    if ticker not in ranked_df['ticker'].values:
        st.error(f"Ticker {ticker} not found.")
        if st.button("⬅️ Back to Analysis"):
            st.query_params.clear()
            st.rerun()
        return

    ticker_data = ranked_df[ranked_df['ticker'] == ticker].iloc[0]
    
    st.title(f"📈 {ticker} - {ticker_data['company']}")
    st.markdown(f"**{years}-Year Inflation-Adjusted Price Analysis**")
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Current Price", f"{ticker_data['current_const_price']:.2f} USD")
    with col2:
        st.metric("Max Price (Adj)", f"{ticker_data['max_const_price']:.2f} USD")
    with col3:
        st.metric("Max Price (Nom)", f"{ticker_data['max_nominal_price']:.2f} USD")
    with col4:
        st.metric("Gap from High", f"{ticker_data['gap_pct']:.1f}%")
        
    fig = create_price_chart(ticker, prices_df, const_prices_df)
    st.plotly_chart(fig, use_container_width=True)
    
    if st.button("⬅️ Back to Full Analysis"):
        st.query_params.clear()
        st.rerun()


def main():
    """Main Streamlit application."""
    
    # Header
    st.title("📊 S&P 500 Inflation-Adjusted Gap Analysis")
    st.markdown("""
    Analyze all S&P 500 stocks to find those trading furthest below their 
    **inflation-adjusted all-time high**. Prices are converted to today's dollars 
    using CPI data.
    """)
    
    # Sidebar
    with st.sidebar:
        st.header("⚙️ Settings")
        
        years = st.slider(
            "Analysis Period (Years)",
            min_value=1,
            max_value=10,
            value=3,
            help="Number of years of historical data to analyze",
        )
        
        st.divider()
        
        st.markdown("### 📖 Methodology")
        st.markdown("""
        **Inflation Adjustment:**
        - Uses CPI-U (CPIAUCSL) from FRED
        - Converts all prices to today's dollars
        - Formula: `P_adj = P_nom × CPI_today / CPI_date`
        
        **Gap Calculation:**
        - Finds max inflation-adjusted price
        - Computes gap: `(max - current) / max × 100%`
        """)
    
    # Load data
    with st.spinner("Loading data... This may take a few minutes on first run."):
        try:
            data = load_data(years)
        except Exception as e:
            st.error(f"Error loading data: {e}")
            st.stop()
            
    # Check for standalone chart view
    if st.query_params.get("view") == "chart":
        ticker = st.query_params.get("ticker")
        if ticker:
            show_only_chart(ticker, data, years)
            return
    
    ranked_df = data['ranked_df']
    prices_df = data['prices_df']
    const_prices_df = data['const_prices_df']
    
    # Summary metrics
    st.header("📈 Summary Statistics")
    
    col1, col2, col3, col4 = st.columns(4)
    
    stats = get_summary_statistics(ranked_df)
    
    with col1:
        st.metric(
            "Total Stocks",
            f"{stats.get('total_tickers', 0):,}",
        )
    
    with col2:
        st.metric(
            "Avg Gap from High",
            f"{stats.get('mean_gap_pct', 0):.1f}%",
        )
    
    with col3:
        st.metric(
            "Median Gap",
            f"{stats.get('median_gap_pct', 0):.1f}%",
        )
    
    with col4:
        st.metric(
            "Near High (≤5%)",
            f"{stats.get('count_near_high', 0)}",
        )
    
    st.divider()
    
    # Main table
    st.header("🏆 Ranked Results")
    
    # Reset logic
    if 'search_val' not in st.session_state:
        st.session_state.search_val = ""
    if 'min_gap_val' not in st.session_state:
        st.session_state.min_gap_val = 0
    if 'max_gap_val' not in st.session_state:
        st.session_state.max_gap_val = 100

    def reset_filters():
        st.session_state.search_val = ""
        st.session_state.min_gap_val = 0
        st.session_state.max_gap_val = 100

    # Search and filter
    col1, col2, col3, col4 = st.columns([2, 1, 1, 0.5])
    
    with col1:
        search_term = st.text_input(
            "🔍 Search ticker",
            placeholder="Enter ticker symbol...",
            key="search_val",
        )
    
    with col2:
        min_gap = st.number_input(
            "Min Gap %",
            min_value=0,
            max_value=100,
            step=1,
            key="min_gap_val",
        )
    
    with col3:
        max_gap = st.number_input(
            "Max Gap %",
            min_value=0,
            max_value=100,
            step=1,
            key="max_gap_val",
        )
    
    with col4:
        st.write("") # Padding
        st.write("") # Padding
        st.button("🔄", help="Reset Filters", on_click=reset_filters)
    
    # Filter data
    filtered_df = ranked_df.copy()
    
    if search_term:
        search_filter = (
            filtered_df['ticker'].str.contains(search_term.upper(), na=False) |
            filtered_df['company'].str.contains(search_term, case=False, na=False)
        )
        filtered_df = filtered_df[search_filter]
    
    filtered_df = filtered_df[
        (filtered_df['gap_pct'] >= min_gap) &
        (filtered_df['gap_pct'] <= max_gap)
    ]
    
    # Format for display
    display_df = filtered_df.copy()
    display_df['View'] = display_df['ticker'].apply(lambda x: f"/?ticker={x}&view=chart")
    
    display_df = display_df[[
        'View', 'ticker', 'company', 'max_nominal_price', 'max_date', 'max_const_price',
        'current_const_price', 'gap_abs', 'gap_pct'
    ]]
    
    display_df.columns = [
        'View', 'Ticker', 'Company', 'Max Nom (USD)', 'Max Date', 'Max Adj (USD)',
        'Current (USD)', 'Gap (USD)', 'Gap %'
    ]
    
    # Display table
    st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
        column_config={
            'View': st.column_config.LinkColumn(label="Graphic", display_text="📈 View"),
            'Ticker': st.column_config.TextColumn(),
            'Company': st.column_config.TextColumn(),
            'Max Nom (USD)': st.column_config.NumberColumn(format="%.2f USD"),
            'Max Date': st.column_config.DateColumn(format="DD/MM/YY"),
            'Max Adj (USD)': st.column_config.NumberColumn(format="%.2f USD"),
            'Current (USD)': st.column_config.NumberColumn(format="%.2f USD"),
            'Gap (USD)': st.column_config.NumberColumn(format="%.2f USD"),
            'Gap %': st.column_config.NumberColumn(format="%.1f%%"),
        },
        height=500,
    )
    
    st.caption(f"Showing {len(filtered_df)} of {len(ranked_df)} stocks")
    
    # Download button
    csv = filtered_df.to_csv(index=False)
    st.download_button(
        label="📥 Download CSV",
        data=csv,
        file_name=f"sp500_gap_analysis_{datetime.now().strftime('%Y%m%d')}.csv",
        mime="text/csv",
    )
    
    st.divider()
    
    # Individual stock chart
    st.header("📉 Stock Detail")
    
    ticker_options = sorted(filtered_df['ticker'].tolist())
    ticker_display = {
        row['ticker']: f"{row['ticker']} - {row['company']}" 
        for _, row in filtered_df.iterrows()
    }
    
    if ticker_options:
        selected_ticker = st.selectbox(
            "Select a ticker to view detailed chart:",
            options=ticker_options,
            format_func=lambda x: ticker_display.get(x, x),
            index=0,
        )
        
        if selected_ticker:
            # Show ticker info
            ticker_data = filtered_df[filtered_df['ticker'] == selected_ticker].iloc[0]
            
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("Current Price", f"{ticker_data['current_const_price']:.2f} USD")
            with col2:
                st.metric("Max Price (Adjusted)", f"{ticker_data['max_const_price']:.2f} USD")
            with col3:
                st.metric("Max Price (Nominal)", f"{ticker_data['max_nominal_price']:.2f} USD")
            with col4:
                st.metric("Gap", f"{ticker_data['gap_pct']:.1f}%")
            
            # Draw chart
            fig = create_price_chart(selected_ticker, prices_df, const_prices_df)
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No stocks match the current filters.")
    
    # Footer
    st.divider()
    st.caption(
        f"Data as of {prices_df.index.max().strftime('%d/%m/%y')} | "
        f"CPI data from FRED (CPIAUCSL) | "
        f"Prices from Yahoo Finance"
    )


if __name__ == "__main__":
    main()
