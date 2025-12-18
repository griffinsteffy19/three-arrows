# 🏹 Three Arrows Trading Strategy

A real-time trading strategy dashboard that combines three technical indicators to generate buy/sell signals for ETFs and mutual funds. Built with Streamlit and powered by real market data.

## 📊 Strategy Overview

The Three Arrows strategy uses three key technical indicators to determine market sentiment:

1. **🟢⬆️ SMA (Simple Moving Average)** - 10-period trend indicator
2. **🟢⬆️ MACD** - (8, 17, 9) momentum oscillator  
3. **🟢⬆️ Slow Stochastic** - (14, 5, 0) overbought/oversold indicator

### Trading Signals
- **🟢🟢🟢 3 Green Arrows** = **BUY** (Strong signal)
- **🔴🔴🔴 3 Red Arrows** = **SELL** (Strong signal)
- **Mixed Arrows** = **HOLD** or **WEAK BUY/SELL** (Moderate signal)

### Historical Performance
- **Strategy CAGR**: 7.6% (1999-2021)
- **Buy & Hold CAGR**: 4.7% (same period)
- **Improvement**: +2.9% annually

## 🚀 Quick Start

### Prerequisites
- Python 3.8+
- Virtual environment recommended

### Installation

1. **Clone the repository**
```bash
git clone <repository-url>
cd three-arrows
```

2. **Set up virtual environment**
```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Run the application**
```bash
streamlit run app.py
```

5. **Initialize data** (first time only)
   - Click "🚀 Initialize Default Tickers" in the app
   - This downloads 10+ years of historical data for major ETFs
   - Takes 2-3 minutes for complete setup

## 🎮 How to Use

### 1. **Select Your ETF**
Choose from pre-loaded tickers:
- **SPY** - S&P 500 ETF
- **QQQ** - NASDAQ-100 ETF
- **VTI** - Total Stock Market ETF
- **IWM** - Russell 2000 ETF
- **DIA** - Dow Jones ETF
- And more sector ETFs (XLF, XLK, XLE, etc.)

### 2. **Set Time Range**
- View last 30, 90, 180, 252 days, or 1-2 years
- Perfect for different analysis timeframes

### 3. **Check the Signal**
- **Current Signal**: BUY/SELL/HOLD with strength indicator
- **Three Arrows Status**: Individual indicator states
- **Key Metrics**: Current price, SMA value, MACD, Stochastic

### 4. **Analyze Charts**
- **Price Chart**: Candlestick with SMA overlay
- **MACD**: Momentum indicator with signal line and histogram
- **Stochastic**: Overbought/oversold oscillator
- **Volume**: Trading volume bars

### 5. **Update Data**
- Click "🔄 Refresh Latest Data" to get newest market data
- Database automatically stores all historical information

## 🏗️ Technical Architecture

### Data Flow
```
Yahoo Finance → yfinance → SQLite Database → Indicators → Streamlit Dashboard
```

### Database Schema
- **`tickers`** - Supported ETF symbols and metadata
- **`price_data`** - Historical OHLCV data
- **`indicators`** - Calculated SMA, MACD, Stochastic values
- **`signals`** - Three arrows status and trading signals

### Key Components
- **`app.py`** - Main Streamlit application
- **`data_manager.py`** - Orchestrates data fetching and processing
- **`indicators.py`** - Technical indicator calculations
- **`database/`** - Database operations and data fetching
  - `db_manager.py` - SQLite database operations
  - `data_fetcher.py` - yfinance integration
  - `schema.sql` - Database schema definition

## 📈 Indicator Details

### SMA (Simple Moving Average)
- **Period**: 10 days
- **🟢⬆️ Green**: Price above SMA (bullish)
- **🔴⬇️ Red**: Price below SMA (bearish)
- **Purpose**: Overall trend direction

### MACD (Moving Average Convergence Divergence)
- **Settings**: Fast=8, Slow=17, Signal=9
- **🟢⬆️ Green**: MACD > 0 and rising momentum
- **🔴⬇️ Red**: MACD < 0 or falling momentum  
- **Purpose**: Momentum and trend changes

### Slow Stochastic
- **Settings**: %K=14, %D=5, Smooth=0
- **🟢⬆️ Green**: Oversold bounce or upward momentum
- **🔴⬇️ Red**: Overbought decline or downward momentum
- **Special Rules**: 
  - Overbought (>80): Green if volume >20k
  - Oversold (<20): Red if volume <80k
- **Purpose**: Overbought/oversold conditions

## 🛠️ Development

### Adding New Tickers
1. Update `database/schema.sql` with new tickers
2. Or use the data manager:
```python
from data_manager import DataManager
dm = DataManager()
dm.initialize_ticker('SYMBOL')
```

### Custom Indicators
Modify `indicators.py` to add new technical indicators or adjust parameters.

### Database Management
```python
from data_manager import DataManager
dm = DataManager()

# Initialize new ticker
dm.initialize_ticker('VTI')

# Update existing data
dm.update_ticker_data('SPY')

# Get data summary
summary = dm.get_database_summary()
```

## 📁 Project Structure

```
three-arrows/
├── app.py                 # Main Streamlit application
├── data_manager.py        # Data orchestration layer
├── indicators.py          # Technical analysis calculations
├── requirements.txt       # Python dependencies
├── README.md             # This file
├── database/
│   ├── __init__.py
│   ├── schema.sql        # Database schema
│   ├── db_manager.py     # Database operations
│   └── data_fetcher.py   # Market data fetching
└── three_arrows.db       # SQLite database (created automatically)
```

## 🎯 Best Practices

### For Trading
- **Use on ETFs/Mutual Funds** - Not individual stocks
- **Monthly timeframe** - Original strategy designed for monthly signals
- **Risk Management** - Always use stop losses and position sizing
- **Backtesting** - Verify signals match historical performance

### For Development
- **Virtual Environment** - Always use isolated Python environment
- **Data Backup** - Backup `three_arrows.db` before major updates
- **Error Handling** - Check logs for data fetching issues
- **Rate Limits** - yfinance has usage limits for rapid requests

## 📊 Data Sources

- **Market Data**: Yahoo Finance (via yfinance library)
- **Historical Range**: Up to 30+ years depending on ticker
- **Update Frequency**: Daily (markets closed weekends)
- **Data Quality**: Adjusted for splits and dividends

## ❓ Troubleshooting

### Common Issues

1. **"No data available"**
   - Click "Initialize Default Tickers"
   - Check internet connection
   - Verify ticker symbol exists

2. **"Unable to calculate indicators"**
   - Need minimum 20+ days of data for calculations
   - Try refreshing data or different time range

3. **Import errors**
   - Ensure virtual environment is activated
   - Run `pip install -r requirements.txt`

### Performance
- Initial data download: 2-3 minutes for all tickers
- Daily updates: 5-10 seconds per ticker
- Database size: ~5-10 MB for full dataset

## 📝 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests if applicable
5. Submit a pull request

## ⚠️ Disclaimer

This tool is for educational and analysis purposes only. Not financial advice. Always do your own research and consult with financial professionals before making investment decisions. Past performance does not guarantee future results.

## 📞 Support

For issues, feature requests, or questions:
- Create an issue in the GitHub repository
- Check existing issues for solutions
- Refer to the troubleshooting section above

---

**Happy Trading! 🏹📈**