import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DataFetcher:
    def __init__(self):
        self.session = None
    
    def fetch_historical_data(self, symbol, period="max", start_date=None, end_date=None):
        """
        Fetch historical data for a given symbol
        
        Args:
            symbol (str): Stock ticker symbol
            period (str): Valid periods: 1d,5d,1mo,3mo,6mo,1y,2y,5y,10y,ytd,max
            start_date (str): Start date in YYYY-MM-DD format
            end_date (str): End date in YYYY-MM-DD format
        
        Returns:
            pd.DataFrame: Historical price data
        """
        try:
            ticker = yf.Ticker(symbol)
            
            if start_date and end_date:
                data = ticker.history(start=start_date, end=end_date)
            else:
                data = ticker.history(period=period)
            
            if data.empty:
                logger.warning(f"No data found for {symbol}")
                return None
            
            # Reset index to make Date a column
            data = data.reset_index()
            
            # Standardize column names
            column_mapping = {
                'Date': 'date',
                'Open': 'open',
                'High': 'high',
                'Low': 'low',
                'Close': 'close',
                'Volume': 'volume',
                'Adj Close': 'adj_close'
            }
            
            data = data.rename(columns=column_mapping)
            
            # Ensure we have the required columns
            required_columns = ['date', 'open', 'high', 'low', 'close', 'volume']
            missing_columns = [col for col in required_columns if col not in data.columns]
            
            if missing_columns:
                logger.error(f"Missing required columns for {symbol}: {missing_columns}")
                return None
            
            # Add adj_close if not present
            if 'adj_close' not in data.columns:
                data['adj_close'] = data['close']
            
            # Convert date to string format for database storage
            data['date'] = data['date'].dt.strftime('%Y-%m-%d')
            
            # Remove any rows with NaN values in critical columns
            data = data.dropna(subset=['open', 'high', 'low', 'close', 'volume'])
            
            logger.info(f"Fetched {len(data)} records for {symbol}")
            return data
            
        except Exception as e:
            logger.error(f"Error fetching data for {symbol}: {str(e)}")
            return None
    
    def fetch_latest_data(self, symbol, days=5):
        """
        Fetch the latest data for a symbol (last N days)
        
        Args:
            symbol (str): Stock ticker symbol
            days (int): Number of recent days to fetch
        
        Returns:
            pd.DataFrame: Recent price data
        """
        try:
            end_date = datetime.now()
            start_date = end_date - timedelta(days=days)
            
            return self.fetch_historical_data(
                symbol,
                start_date=start_date.strftime('%Y-%m-%d'),
                end_date=end_date.strftime('%Y-%m-%d')
            )
        except Exception as e:
            logger.error(f"Error fetching latest data for {symbol}: {str(e)}")
            return None
    
    def get_ticker_info(self, symbol):
        """
        Get basic information about a ticker
        
        Args:
            symbol (str): Stock ticker symbol
        
        Returns:
            dict: Ticker information
        """
        try:
            ticker = yf.Ticker(symbol)
            info = ticker.info
            
            return {
                'symbol': symbol.upper(),
                'name': info.get('longName', info.get('shortName', symbol)),
                'sector': info.get('sector', 'Unknown')
            }
        except Exception as e:
            logger.error(f"Error getting info for {symbol}: {str(e)}")
            return {
                'symbol': symbol.upper(),
                'name': symbol.upper(),
                'sector': 'Unknown'
            }
    
    def validate_symbol(self, symbol):
        """
        Validate if a symbol exists and has data
        
        Args:
            symbol (str): Stock ticker symbol
        
        Returns:
            bool: True if valid, False otherwise
        """
        try:
            ticker = yf.Ticker(symbol)
            # Try to fetch 1 day of data to validate
            data = ticker.history(period="1d")
            return not data.empty
        except Exception:
            return False
    
    def fetch_multiple_symbols(self, symbols, period="max"):
        """
        Fetch data for multiple symbols
        
        Args:
            symbols (list): List of ticker symbols
            period (str): Time period to fetch
        
        Returns:
            dict: Dictionary with symbol as key and DataFrame as value
        """
        results = {}
        
        for symbol in symbols:
            logger.info(f"Fetching data for {symbol}")
            data = self.fetch_historical_data(symbol, period)
            if data is not None:
                results[symbol] = data
            else:
                logger.warning(f"Failed to fetch data for {symbol}")
        
        return results