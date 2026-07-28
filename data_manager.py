import pandas as pd
from datetime import datetime, timedelta
import logging
from database.db_manager import DatabaseManager
from database.data_fetcher import DataFetcher
from indicators import calculate_sma, calculate_macd, calculate_slow_stochastic
from indicators import determine_sma_arrow, determine_macd_arrow, determine_stochastic_arrow

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DataManager:
    def __init__(self):
        self.db = DatabaseManager()
        self.fetcher = DataFetcher()
    
    def initialize_ticker(self, symbol: str) -> bool:
        """Initialize a ticker by adding it to database and fetching historical data"""
        try:
            # Get ticker info
            ticker_info = self.fetcher.get_ticker_info(symbol)
            
            # Add ticker to database
            ticker_id = self.db.add_ticker(
                symbol=ticker_info['symbol'],
                name=ticker_info['name'],
                sector=ticker_info['sector']
            )
            
            # Fetch historical data using explicit start date for reliability
            # (period="max" is flaky in yfinance; explicit dates use a more stable endpoint)
            logger.info(f"Fetching historical data for {symbol}...")
            historical_data = self.fetcher.fetch_historical_data(
                symbol, start_date="1900-01-01", end_date=datetime.now().strftime('%Y-%m-%d')
            )
            
            if historical_data is None or historical_data.empty:
                logger.error(f"No historical data found for {symbol}")
                return False
            
            # Store price data
            self.db.insert_price_data(ticker_id, historical_data)
            
            # Calculate and store indicators
            self._calculate_and_store_indicators(ticker_id, symbol, historical_data)
            
            logger.info(f"Successfully initialized {symbol} with {len(historical_data)} records")
            return True
            
        except Exception as e:
            logger.error(f"Error initializing ticker {symbol}: {str(e)}")
            return False
    
    def update_ticker_data(self, symbol: str) -> bool:
        """Update ticker data with latest information"""
        try:
            ticker_id = self.db.get_ticker_id(symbol)
            if not ticker_id:
                logger.info(f"Ticker {symbol} not found, initializing...")
                return self.initialize_ticker(symbol)
            
            # Get latest date in database
            latest_date = self.db.get_latest_date(symbol)
            
            if latest_date:
                # Fetch data from the day after latest date
                start_date = (pd.to_datetime(latest_date) + timedelta(days=1)).strftime('%Y-%m-%d')
                end_date = datetime.now().strftime('%Y-%m-%d')
                
                logger.info(f"Updating {symbol} from {start_date} to {end_date}")
                new_data = self.fetcher.fetch_historical_data(symbol, start_date=start_date, end_date=end_date)
            else:
                # No existing data, fetch everything
                logger.info(f"No existing data for {symbol}, fetching all historical data")
                new_data = self.fetcher.fetch_historical_data(
                    symbol, start_date="1900-01-01", end_date=datetime.now().strftime('%Y-%m-%d')
                )
            
            if new_data is None or new_data.empty:
                logger.info(f"No new data found for {symbol}")
                return True
            
            # Store new price data
            self.db.insert_price_data(ticker_id, new_data)
            
            # Recalculate indicators for recent data (need enough history for calculations)
            # Get recent data from database to ensure we have enough for indicators
            recent_data = self.db.get_price_data(symbol, start_date=(pd.to_datetime(latest_date) - timedelta(days=50)).strftime('%Y-%m-%d') if latest_date else None)
            
            if not recent_data.empty:
                self._calculate_and_store_indicators(ticker_id, symbol, recent_data, update_mode=True)
            
            logger.info(f"Successfully updated {symbol} with {len(new_data)} new records")
            return True
            
        except Exception as e:
            logger.error(f"Error updating ticker {symbol}: {str(e)}")
            return False
    
    def _calculate_and_store_indicators(self, ticker_id: int, symbol: str, price_data: pd.DataFrame, update_mode: bool = False):
        """Calculate indicators and signals, then store in database"""
        try:
            # Rename columns to match indicator function expectations
            data = price_data.copy()
            if 'Date' not in data.columns and 'date' in data.columns:
                data = data.rename(columns={
                    'date': 'Date',
                    'open': 'Open',
                    'high': 'High',
                    'low': 'Low',
                    'close': 'Close',
                    'volume': 'Volume'
                })
            
            # Calculate indicators
            sma = calculate_sma(data['Close'], 10)
            macd_line, signal_line, histogram = calculate_macd(data['Close'], 8, 17, 9)
            k_percent, d_percent = calculate_slow_stochastic(data['High'], data['Low'], data['Close'], 14, 5, 0)
            
            # Create indicators dataframe
            indicators_df = pd.DataFrame({
                'date': data['Date'].dt.strftime('%Y-%m-%d') if pd.api.types.is_datetime64_any_dtype(data['Date']) else data['Date'],
                'sma_10': sma,
                'macd_line': macd_line,
                'macd_signal': signal_line,
                'macd_histogram': histogram,
                'stoch_k': k_percent,
                'stoch_d': d_percent
            })
            
            # Calculate arrows and signals for each row
            signals_data = []
            
            for i in range(len(data)):
                if pd.isna(sma.iloc[i]) or pd.isna(k_percent.iloc[i]) or pd.isna(macd_line.iloc[i]):
                    continue
                
                try:
                    # Determine individual arrows
                    sma_arrow = determine_sma_arrow(data['Close'].iloc[i], sma.iloc[i])
                    macd_arrow = determine_macd_arrow(
                        macd_line.iloc[max(0, i):i+1], 
                        signal_line.iloc[max(0, i):i+1], 
                        histogram.iloc[max(0, i):i+1]
                    )
                    stoch_arrow = determine_stochastic_arrow(
                        k_percent.iloc[max(0, i):i+1], 
                        d_percent.iloc[max(0, i):i+1],
                        data['Volume'].iloc[max(0, i):i+1] if 'Volume' in data.columns else None
                    )
                    
                    arrows = [sma_arrow, macd_arrow, stoch_arrow]
                    
                    # Determine overall signal
                    if all(arrow == 'green' for arrow in arrows):
                        signal = 'BUY'
                        signal_strength = 'Strong'
                    elif all(arrow == 'red' for arrow in arrows):
                        signal = 'SELL'
                        signal_strength = 'Strong'
                    elif arrows.count('green') == 2:
                        signal = 'WEAK BUY'
                        signal_strength = 'Moderate'
                    elif arrows.count('red') == 2:
                        signal = 'WEAK SELL'
                        signal_strength = 'Moderate'
                    else:
                        signal = 'HOLD'
                        signal_strength = 'Neutral'
                    
                    signals_data.append({
                        'date': indicators_df.iloc[i]['date'],
                        'sma_arrow': sma_arrow,
                        'macd_arrow': macd_arrow,
                        'stoch_arrow': stoch_arrow,
                        'signal': signal,
                        'signal_strength': signal_strength
                    })
                    
                except Exception as e:
                    logger.warning(f"Error calculating signals for {symbol} row {i}: {str(e)}")
                    continue
            
            signals_df = pd.DataFrame(signals_data)
            
            if update_mode:
                # In update mode, clear existing indicators and signals for recent dates
                # This is simpler than implementing upsert logic
                recent_dates = indicators_df['date'].tolist()
                if recent_dates:
                    with self.db.get_connection() as conn:
                        placeholders = ','.join('?' * len(recent_dates))
                        conn.execute(f"DELETE FROM indicators WHERE ticker_id = ? AND date IN ({placeholders})", 
                                   [ticker_id] + recent_dates)
                        conn.execute(f"DELETE FROM signals WHERE ticker_id = ? AND date IN ({placeholders})", 
                                   [ticker_id] + recent_dates)
                        conn.commit()
            
            # Store indicators and signals
            if not indicators_df.empty:
                self.db.insert_indicators(ticker_id, indicators_df)
            
            if not signals_df.empty:
                self.db.insert_signals(ticker_id, signals_df)
                
            logger.info(f"Calculated and stored indicators for {symbol}: {len(indicators_df)} indicator records, {len(signals_df)} signal records")
            
        except Exception as e:
            logger.error(f"Error calculating indicators for {symbol}: {str(e)}")
            raise
    
    def get_ticker_data(self, symbol: str, start_date: str = None, end_date: str = None) -> dict:
        """Get complete ticker data including price, indicators, and signals"""
        try:
            ticker_id = self.db.get_ticker_id(symbol)
            if not ticker_id:
                return {}
            
            # Get price data
            price_data = self.db.get_price_data(symbol, start_date, end_date)
            if price_data.empty:
                return {}
            
            # Get indicators and signals
            with self.db.get_connection() as conn:
                # Build query conditions
                conditions = ["i.ticker_id = ?", "s.ticker_id = ?"]
                params = [ticker_id, ticker_id]
                
                if start_date:
                    conditions.extend(["i.date >= ?", "s.date >= ?"])
                    params.extend([start_date, start_date])
                
                if end_date:
                    conditions.extend(["i.date <= ?", "s.date <= ?"])
                    params.extend([end_date, end_date])
                
                query = f"""
                    SELECT 
                        i.date,
                        i.sma_10, i.macd_line, i.macd_signal, i.macd_histogram,
                        i.stoch_k, i.stoch_d,
                        s.sma_arrow, s.macd_arrow, s.stoch_arrow,
                        s.signal, s.signal_strength
                    FROM indicators i
                    JOIN signals s ON i.ticker_id = s.ticker_id AND i.date = s.date
                    WHERE {' AND '.join(conditions)}
                    ORDER BY i.date
                """
                
                indicators_signals = pd.read_sql_query(query, conn, params=params)
            
            # Merge price data with indicators and signals
            price_data['date_str'] = price_data['Date'].dt.strftime('%Y-%m-%d')
            merged_data = price_data.merge(indicators_signals, left_on='date_str', right_on='date', how='left')
            
            # Get latest signal
            latest_signal = {}
            if not indicators_signals.empty:
                latest_row = indicators_signals.iloc[-1]
                latest_signal = {
                    'sma_arrow': latest_row['sma_arrow'],
                    'macd_arrow': latest_row['macd_arrow'],
                    'stoch_arrow': latest_row['stoch_arrow'],
                    'signal': latest_row['signal'],
                    'signal_strength': latest_row['signal_strength'],
                    'date': latest_row['date']
                }
            
            return {
                'price_data': price_data,
                'indicators': merged_data,
                'latest_signal': latest_signal
            }
            
        except Exception as e:
            logger.error(f"Error getting ticker data for {symbol}: {str(e)}")
            return {}
    
    def initialize_default_tickers(self):
        """Initialize default tickers with historical data"""
        default_tickers = ['SPY', 'QQQ', 'VTI', 'IWM', 'DIA']
        
        for ticker in default_tickers:
            logger.info(f"Initializing {ticker}...")
            success = self.initialize_ticker(ticker)
            if success:
                logger.info(f"✓ {ticker} initialized successfully")
            else:
                logger.error(f"✗ Failed to initialize {ticker}")
    
    def update_all_tickers(self):
        """Update all active tickers with latest data"""
        tickers = self.db.get_all_tickers()
        
        for ticker in tickers:
            symbol = ticker['symbol']
            logger.info(f"Updating {symbol}...")
            success = self.update_ticker_data(symbol)
            if success:
                logger.info(f"✓ {symbol} updated successfully")
            else:
                logger.error(f"✗ Failed to update {symbol}")
    
    def fill_data_gaps(self, symbol: str) -> list:
        """Find and fill any gaps in price data for a symbol. Returns list of filled gap ranges."""
        try:
            ticker_id = self.db.get_ticker_id(symbol)
            if not ticker_id:
                logger.error(f"Ticker {symbol} not found")
                return []

            dates = self.db.get_all_dates(symbol)
            today = datetime.now().strftime('%Y-%m-%d')
            gaps = []

            if not dates:
                # No data at all — treat entire history as a gap
                gaps.append(('1900-01-01', today))
            else:
                # Find internal gaps (> 5 days between consecutive dates)
                for i in range(1, len(dates)):
                    d1 = pd.to_datetime(dates[i - 1])
                    d2 = pd.to_datetime(dates[i])
                    if (d2 - d1).days > 5:
                        gaps.append((
                            (d1 + timedelta(days=1)).strftime('%Y-%m-%d'),
                            (d2 - timedelta(days=1)).strftime('%Y-%m-%d')
                        ))

                # Check trailing gap (latest DB date to today)
                latest = pd.to_datetime(dates[-1])
                if (pd.to_datetime(today) - latest).days > 1:
                    gaps.append((
                        (latest + timedelta(days=1)).strftime('%Y-%m-%d'),
                        today
                    ))

            if not gaps:
                logger.info(f"No gaps found for {symbol}")
                return []

            logger.info(f"Found {len(gaps)} gap(s) for {symbol}: {gaps}")
            filled = []

            for gap_start, gap_end in gaps:
                logger.info(f"Filling gap {gap_start} -> {gap_end} for {symbol}")
                new_data = self.fetcher.fetch_historical_data(symbol, start_date=gap_start, end_date=gap_end)

                if new_data is None or new_data.empty:
                    logger.info(f"No data returned for gap {gap_start} -> {gap_end} (may be pre-inception or holiday range)")
                    continue

                self.db.insert_price_data(ticker_id, new_data)

                # Recalculate indicators for a window around the gap
                window_start = (pd.to_datetime(gap_start) - timedelta(days=50)).strftime('%Y-%m-%d')
                recent_data = self.db.get_price_data(symbol, start_date=window_start)
                if not recent_data.empty:
                    self._calculate_and_store_indicators(ticker_id, symbol, recent_data, update_mode=True)

                filled.append((gap_start, gap_end))
                logger.info(f"Filled gap {gap_start} -> {gap_end} with {len(new_data)} records")

            return filled

        except Exception as e:
            logger.error(f"Error filling gaps for {symbol}: {str(e)}")
            return []

    def get_database_summary(self):
        """Get summary of database contents"""
        return self.db.get_data_summary()