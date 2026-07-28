import sqlite3
import pandas as pd
from pathlib import Path
import logging
from datetime import datetime
from typing import Optional, List, Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, db_path: str = "three_arrows.db"):
        self.db_path = Path(db_path)
        self.init_database()
    
    def get_connection(self):
        """Get database connection"""
        return sqlite3.connect(self.db_path, timeout=30.0)
    
    def init_database(self):
        """Initialize database with schema"""
        try:
            schema_path = Path(__file__).parent / "schema.sql"
            
            if not schema_path.exists():
                raise FileNotFoundError(f"Schema file not found: {schema_path}")
            
            with open(schema_path, 'r') as f:
                schema_sql = f.read()
            
            with self.get_connection() as conn:
                conn.executescript(schema_sql)
                conn.commit()
            
            logger.info("Database initialized successfully")
        except Exception as e:
            logger.error(f"Error initializing database: {str(e)}")
            raise
    
    def get_ticker_id(self, symbol: str) -> Optional[int]:
        """Get ticker ID from symbol"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT id FROM tickers WHERE symbol = ?", (symbol.upper(),))
                result = cursor.fetchone()
                return result[0] if result else None
        except Exception as e:
            logger.error(f"Error getting ticker ID for {symbol}: {str(e)}")
            return None
    
    def add_ticker(self, symbol: str, name: str, sector: str = "Unknown") -> int:
        """Add a new ticker and return its ID"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT OR IGNORE INTO tickers (symbol, name, sector) VALUES (?, ?, ?)",
                    (symbol.upper(), name, sector)
                )
                conn.commit()
                
                # Get the ticker ID
                ticker_id = self.get_ticker_id(symbol)
                if ticker_id:
                    logger.info(f"Added ticker {symbol} with ID {ticker_id}")
                    return ticker_id
                else:
                    raise ValueError(f"Failed to add ticker {symbol}")
        except Exception as e:
            logger.error(f"Error adding ticker {symbol}: {str(e)}")
            raise
    
    def get_all_tickers(self) -> List[Dict[str, Any]]:
        """Get all active tickers"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT id, symbol, name, sector FROM tickers WHERE is_active = 1 ORDER BY symbol"
                )
                results = cursor.fetchall()
                
                return [
                    {
                        'id': row[0],
                        'symbol': row[1],
                        'name': row[2],
                        'sector': row[3]
                    }
                    for row in results
                ]
        except Exception as e:
            logger.error(f"Error getting tickers: {str(e)}")
            return []
    
    def insert_price_data(self, ticker_id: int, data: pd.DataFrame):
        """Insert price data into database"""
        try:
            with self.get_connection() as conn:
                data_to_insert = data.copy()
                data_to_insert['ticker_id'] = ticker_id
                columns = ['ticker_id', 'date', 'open', 'high', 'low', 'close', 'volume', 'adj_close']
                data_to_insert = data_to_insert[columns]

                placeholders = ', '.join(['?' for _ in columns])
                sql = f'INSERT OR IGNORE INTO price_data ({", ".join(columns)}) VALUES ({placeholders})'
                conn.executemany(sql, data_to_insert.values.tolist())
                conn.commit()

                logger.info(f"Inserted {len(data_to_insert)} price records for ticker {ticker_id}")
        except Exception as e:
            logger.error(f"Error inserting price data for ticker {ticker_id}: {str(e)}")
            raise
    
    def insert_indicators(self, ticker_id: int, data: pd.DataFrame):
        """Insert indicator data into database"""
        try:
            with self.get_connection() as conn:
                data_to_insert = data.copy()
                data_to_insert['ticker_id'] = ticker_id
                columns = ['ticker_id', 'date', 'sma_10', 'macd_line', 'macd_signal',
                          'macd_histogram', 'stoch_k', 'stoch_d']
                data_to_insert = data_to_insert[columns]
                data_to_insert = data_to_insert.dropna(subset=['sma_10', 'macd_line', 'stoch_k'], how='all')

                if len(data_to_insert) > 0:
                    placeholders = ', '.join(['?' for _ in columns])
                    sql = f'INSERT OR IGNORE INTO indicators ({", ".join(columns)}) VALUES ({placeholders})'
                    conn.executemany(sql, data_to_insert.values.tolist())
                    conn.commit()
                    logger.info(f"Inserted {len(data_to_insert)} indicator records for ticker {ticker_id}")
        except Exception as e:
            logger.error(f"Error inserting indicators for ticker {ticker_id}: {str(e)}")
            raise
    
    def insert_signals(self, ticker_id: int, data: pd.DataFrame):
        """Insert signal data into database"""
        try:
            with self.get_connection() as conn:
                data_to_insert = data.copy()
                data_to_insert['ticker_id'] = ticker_id
                columns = ['ticker_id', 'date', 'sma_arrow', 'macd_arrow', 'stoch_arrow',
                          'signal', 'signal_strength']
                data_to_insert = data_to_insert[columns]
                data_to_insert = data_to_insert.dropna(subset=['sma_arrow', 'macd_arrow', 'stoch_arrow'])

                if len(data_to_insert) > 0:
                    placeholders = ', '.join(['?' for _ in columns])
                    sql = f'INSERT OR IGNORE INTO signals ({", ".join(columns)}) VALUES ({placeholders})'
                    conn.executemany(sql, data_to_insert.values.tolist())
                    conn.commit()
                    logger.info(f"Inserted {len(data_to_insert)} signal records for ticker {ticker_id}")
        except Exception as e:
            logger.error(f"Error inserting signals for ticker {ticker_id}: {str(e)}")
            raise
    
    def get_price_data(self, symbol: str, start_date: str = None, end_date: str = None) -> pd.DataFrame:
        """Get price data for a symbol"""
        try:
            ticker_id = self.get_ticker_id(symbol)
            if not ticker_id:
                return pd.DataFrame()
            
            query = """
                SELECT date, open, high, low, close, volume, adj_close
                FROM price_data
                WHERE ticker_id = ?
            """
            params = [ticker_id]
            
            if start_date:
                query += " AND date >= ?"
                params.append(start_date)
            
            if end_date:
                query += " AND date <= ?"
                params.append(end_date)
            
            query += " ORDER BY date"
            
            with self.get_connection() as conn:
                df = pd.read_sql_query(query, conn, params=params)
                
                # Convert date column to datetime
                df['date'] = pd.to_datetime(df['date'])
                
                # Rename columns to match expected format
                df.columns = ['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'Adj_Close']
                
                return df
        except Exception as e:
            logger.error(f"Error getting price data for {symbol}: {str(e)}")
            return pd.DataFrame()
    
    def get_latest_date(self, symbol: str) -> Optional[str]:
        """Get the latest date for which we have data for a symbol"""
        try:
            ticker_id = self.get_ticker_id(symbol)
            if not ticker_id:
                return None
            
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT MAX(date) FROM price_data WHERE ticker_id = ?",
                    (ticker_id,)
                )
                result = cursor.fetchone()
                return result[0] if result and result[0] else None
        except Exception as e:
            logger.error(f"Error getting latest date for {symbol}: {str(e)}")
            return None
    
    def get_all_dates(self, symbol: str) -> List[str]:
        """Get all dates we have price data for, sorted ascending"""
        try:
            ticker_id = self.get_ticker_id(symbol)
            if not ticker_id:
                return []
            with self.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT date FROM price_data WHERE ticker_id = ? ORDER BY date",
                    (ticker_id,)
                )
                return [row[0] for row in cursor.fetchall()]
        except Exception as e:
            logger.error(f"Error getting dates for {symbol}: {str(e)}")
            return []

    def get_data_summary(self) -> Dict[str, Any]:
        """Get summary of data in database"""
        try:
            with self.get_connection() as conn:
                cursor = conn.cursor()
                
                # Get ticker count
                cursor.execute("SELECT COUNT(*) FROM tickers WHERE is_active = 1")
                ticker_count = cursor.fetchone()[0]
                
                # Get total price records
                cursor.execute("SELECT COUNT(*) FROM price_data")
                price_records = cursor.fetchone()[0]
                
                # Get date range
                cursor.execute("SELECT MIN(date), MAX(date) FROM price_data")
                date_range = cursor.fetchone()
                
                # Get latest updates per ticker
                cursor.execute("""
                    SELECT t.symbol, MAX(p.date) as latest_date
                    FROM tickers t
                    LEFT JOIN price_data p ON t.id = p.ticker_id
                    WHERE t.is_active = 1
                    GROUP BY t.symbol
                    ORDER BY t.symbol
                """)
                ticker_updates = cursor.fetchall()
                
                return {
                    'ticker_count': ticker_count,
                    'price_records': price_records,
                    'date_range': date_range,
                    'ticker_updates': [
                        {'symbol': row[0], 'latest_date': row[1]}
                        for row in ticker_updates
                    ]
                }
        except Exception as e:
            logger.error(f"Error getting data summary: {str(e)}")
            return {}
    
    def clear_data(self, symbol: str = None):
        """Clear data for a specific symbol or all data"""
        try:
            with self.get_connection() as conn:
                if symbol:
                    ticker_id = self.get_ticker_id(symbol)
                    if ticker_id:
                        conn.execute("DELETE FROM signals WHERE ticker_id = ?", (ticker_id,))
                        conn.execute("DELETE FROM indicators WHERE ticker_id = ?", (ticker_id,))
                        conn.execute("DELETE FROM price_data WHERE ticker_id = ?", (ticker_id,))
                        logger.info(f"Cleared data for {symbol}")
                else:
                    conn.execute("DELETE FROM signals")
                    conn.execute("DELETE FROM indicators")
                    conn.execute("DELETE FROM price_data")
                    logger.info("Cleared all data")
                
                conn.commit()
        except Exception as e:
            logger.error(f"Error clearing data: {str(e)}")
            raise