import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
from indicators import get_three_arrows_from_database_data
from data_manager import DataManager
import logging
from datetime import datetime, timedelta

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(
    page_title="Three Arrows Trading Strategy",
    page_icon="🏹",
    layout="wide"
)

# Initialize data manager
@st.cache_resource
def init_data_manager():
    return DataManager()

data_manager = init_data_manager()

st.title("🏹 Three Arrows Trading Strategy")
st.markdown("**Market Context → Monthly Timeline** • Real Market Data for ETFs")

col1, col2 = st.columns([3, 1])

with col2:
    st.subheader("📊 Data Control")
    
    # Get available tickers from database
    available_tickers = data_manager.db.get_all_tickers()
    ticker_options = [f"{t['symbol']} - {t['name']}" for t in available_tickers]
    
    if not ticker_options:
        st.warning("No tickers available. Please initialize the database first.")
        if st.button("🚀 Initialize Default Tickers", help="This will download historical data for SPY, QQQ, VTI, IWM, DIA"):
            with st.spinner("Initializing default tickers... This may take a few minutes."):
                data_manager.initialize_default_tickers()
            st.success("Default tickers initialized!")
            st.rerun()
        st.stop()
    
    selected_option = st.selectbox(
        "Choose Ticker:",
        ticker_options,
        index=0
    )
    
    ticker = selected_option.split(' - ')[0]
    
    # Date range selection
    st.subheader("📅 Date Range")
    
    col_date1, col_date2 = st.columns(2)
    with col_date1:
        days_back = st.selectbox(
            "Show Last:",
            [30, 90, 180, 365, 730],
            index=3,
            format_func=lambda x: f"{x} days" if x < 365 else f"{x//365} year{'s' if x > 365 else ''}"
        )
    
    with col_date2:
        if st.button("🔄 Refresh Latest Data", help=f"Update {ticker} with latest market data"):
            with st.spinner(f"Updating {ticker} data..."):
                success = data_manager.update_ticker_data(ticker)
                if success:
                    st.success(f"✅ {ticker} updated successfully!")
                else:
                    st.error(f"❌ Failed to update {ticker}")
            st.rerun()

    if st.button("🔍 Fix Data Gaps", help=f"Scan {ticker} history for missing date ranges and backfill them"):
        with st.spinner(f"Scanning and filling gaps for {ticker}..."):
            filled = data_manager.fill_data_gaps(ticker)
        if filled:
            for gap_start, gap_end in filled:
                st.success(f"✅ Filled {gap_start} → {gap_end}")
        else:
            st.info("No gaps found — data is complete.")
        st.rerun()
    
    # Calculate date range
    end_date = datetime.now().strftime('%Y-%m-%d')
    start_date = (datetime.now() - timedelta(days=days_back)).strftime('%Y-%m-%d')

# Get data from database
data_dict = data_manager.get_ticker_data(ticker, start_date, end_date)

if not data_dict or data_dict.get('price_data') is None or data_dict['price_data'].empty:
    st.error(f"No data available for {ticker}. Please refresh the data or try a different ticker.")
    st.stop()

df = data_dict['price_data']
results = get_three_arrows_from_database_data(data_dict)

if results is None:
    st.error(f"Unable to calculate indicators for {ticker}. Data may be insufficient.")
    st.stop()

with col2:
    # Database status
    st.subheader("💾 Database Status")
    summary = data_manager.get_database_summary()
    
    if summary:
        st.metric("Total Records", f"{summary.get('price_records', 0):,}")
        st.metric("Active Tickers", summary.get('ticker_count', 0))
        
        if summary.get('date_range') and summary['date_range'][1]:
            st.text(f"Data: {summary['date_range'][0]} to {summary['date_range'][1]}")
    
    latest_signal = data_dict.get('latest_signal', {})
    if latest_signal:
        st.text(f"Last Update: {latest_signal.get('date', 'Unknown')}")
    
    st.subheader("🎯 Current Signal")
    
    signal_color = {
        'BUY': 'green',
        'SELL': 'red',
        'WEAK BUY': 'orange',
        'WEAK SELL': 'orange',
        'HOLD': 'gray'
    }
    
    st.markdown(f"""
    <div style="text-align: center; padding: 20px; border-radius: 10px; 
                background-color: {signal_color[results['signal']]}20; 
                border: 2px solid {signal_color[results['signal']]};">
        <h2 style="color: {signal_color[results['signal']]}; margin: 0;">
            {results['signal']}
        </h2>
        <p style="margin: 5px 0 0 0;">Strength: {results['signal_strength']}</p>
    </div>
    """, unsafe_allow_html=True)
    
    st.subheader("🏹 Three Arrows Status")
    
    arrow_colors = {'green': '🟢⬆️', 'red': '🔴⬇️'}
    
    indicators = [
        ("SMA (10)", results['sma_arrow']),
        ("MACD (8,17,9)", results['macd_arrow']),
        ("Slow Stoch (14,5)", results['stoch_arrow'])
    ]
    
    for name, color in indicators:
        st.markdown(f"{arrow_colors[color]} **{name}**: {color.upper()}")
    
    st.subheader("📊 Key Metrics")
    current_price = df['Close'].iloc[-1]
    
    # Get latest indicators from the merged data
    indicators_df = data_dict['indicators']
    latest_indicators = indicators_df.dropna(subset=['sma_10']).iloc[-1] if not indicators_df.empty else None
    
    st.metric("Current Price", f"${current_price:.2f}")
    
    if latest_indicators is not None:
        sma_value = latest_indicators['sma_10']
        macd_current = latest_indicators['macd_line']
        stoch_current = latest_indicators['stoch_k']
        
        if pd.notna(sma_value):
            st.metric("SMA (10)", f"${sma_value:.2f}", 
                      f"{((current_price/sma_value - 1) * 100):+.1f}%")
        
        if pd.notna(macd_current):
            st.metric("MACD", f"{macd_current:.3f}")
        
        if pd.notna(stoch_current):
            st.metric("Stochastic %K", f"{stoch_current:.1f}")
    else:
        st.warning("Indicator data not available")

with col1:
    # Create charts with database data
    indicators_df = data_dict['indicators']
    
    fig = make_subplots(
        rows=4, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        subplot_titles=(
            f'{ticker} Price with SMA(10) - Real Market Data',
            'MACD (8,17,9)',
            'Slow Stochastic (14,5)',
            'Volume'
        ),
        row_width=[0.4, 0.2, 0.2, 0.2]
    )
    
    fig.add_trace(
        go.Candlestick(
            x=df['Date'],
            open=df['Open'],
            high=df['High'],
            low=df['Low'],
            close=df['Close'],
            name=ticker,
            increasing_line_color='green',
            decreasing_line_color='red'
        ),
        row=1, col=1
    )
    
    # Add SMA line if available
    sma_data = indicators_df.dropna(subset=['sma_10'])
    if not sma_data.empty:
        fig.add_trace(
            go.Scatter(
                x=sma_data['Date'],
                y=sma_data['sma_10'],
                name='SMA(10)',
                line=dict(color='blue', width=2)
            ),
            row=1, col=1
        )
    
    # Add MACD indicators if available
    macd_data = indicators_df.dropna(subset=['macd_line'])
    if not macd_data.empty:
        fig.add_trace(
            go.Scatter(
                x=macd_data['Date'],
                y=macd_data['macd_line'],
                name='MACD',
                line=dict(color='blue')
            ),
            row=2, col=1
        )
        
        fig.add_trace(
            go.Scatter(
                x=macd_data['Date'],
                y=macd_data['macd_signal'],
                name='Signal',
                line=dict(color='red')
            ),
            row=2, col=1
        )
        
        fig.add_trace(
            go.Bar(
                x=macd_data['Date'],
                y=macd_data['macd_histogram'],
                name='Histogram',
                marker_color=['green' if x >= 0 else 'red' for x in macd_data['macd_histogram']]
            ),
            row=2, col=1
        )
    
    fig.add_hline(y=0, line_dash="dash", line_color="gray", row=2, col=1)
    
    # Add Stochastic indicators if available
    stoch_data = indicators_df.dropna(subset=['stoch_k'])
    if not stoch_data.empty:
        fig.add_trace(
            go.Scatter(
                x=stoch_data['Date'],
                y=stoch_data['stoch_k'],
                name='%K',
                line=dict(color='blue')
            ),
            row=3, col=1
        )
        
        fig.add_trace(
            go.Scatter(
                x=stoch_data['Date'],
                y=stoch_data['stoch_d'],
                name='%D',
                line=dict(color='red')
            ),
            row=3, col=1
        )
    
    fig.add_hline(y=80, line_dash="dash", line_color="red", row=3, col=1)
    fig.add_hline(y=20, line_dash="dash", line_color="green", row=3, col=1)
    
    # Add volume data
    fig.add_trace(
        go.Bar(
            x=df['Date'],
            y=df['Volume'],
            name='Volume',
            marker_color='lightblue',
            opacity=0.7
        ),
        row=4, col=1
    )
    
    fig.update_layout(
        height=800,
        showlegend=True,
        title_text=f"{ticker} - Three Arrows Analysis ({start_date} to {end_date})",
        xaxis_rangeslider_visible=False
    )
    
    for i in range(1, 5):
        fig.update_xaxes(showgrid=True, row=i, col=1)
        fig.update_yaxes(showgrid=True, row=i, col=1)
    
    st.plotly_chart(fig, width='stretch')

st.subheader("📋 Strategy Rules")
col1, col2, col3 = st.columns(3)

with col1:
    st.markdown("""
    **🟢 SMA (10-period)**
    - Green: Price > SMA
    - Red: Price < SMA
    - Shows investor psychology
    """)

with col2:
    st.markdown("""
    **🟢 MACD (8,17,9)**
    - Green: Momentum above 0 & rising
    - Red: Momentum below 0 or falling
    - Measures trend strength
    """)

with col3:
    st.markdown("""
    **🟢 Slow Stochastic (14,5)**
    - Overbought: >80 (+ volume >20k = Green)
    - Oversold: <20 (- volume <80k = Red)
    - Between 20-80: Trend dependent
    """)

st.markdown("---")
st.markdown("""
**🎯 Trading Signals:**
- **3 Green Arrows** = BUY Signal
- **3 Red Arrows** = SELL Signal  
- **Mixed Arrows** = HOLD/Wait for confirmation

*Historical Performance (1999-2021): Three Arrows CAGR 7.6% vs Buy & Hold 4.7%*
""")

with st.expander("📚 Learn More About Three Arrows"):
    st.markdown("""
    The Three Arrows strategy combines three key technical indicators to generate buy/sell signals:
    
    1. **Simple Moving Average (SMA)** - Tracks the overall trend direction
    2. **MACD** - Measures momentum and trend changes  
    3. **Slow Stochastic** - Identifies overbought/oversold conditions
    
    **Key Benefits:**
    - Designed for ETFs and mutual funds (not individual stocks)
    - Helps avoid major market downturns
    - Systematic approach removes emotion from trading
    - Historical backtesting shows superior performance
    
    **Usage Notes:**
    - Best used on monthly timeframes
    - Requires all three indicators to align for strongest signals
    - Consider volume and market context for phantom arrows
    """)