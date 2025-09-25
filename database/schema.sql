-- Three Arrows Trading Database Schema

-- Supported tickers metadata
CREATE TABLE IF NOT EXISTS tickers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    sector TEXT,
    is_active BOOLEAN DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Price data (OHLCV)
CREATE TABLE IF NOT EXISTS price_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker_id INTEGER NOT NULL,
    date DATE NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume INTEGER NOT NULL,
    adj_close REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticker_id) REFERENCES tickers (id),
    UNIQUE(ticker_id, date)
);

-- Technical indicators
CREATE TABLE IF NOT EXISTS indicators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker_id INTEGER NOT NULL,
    date DATE NOT NULL,
    sma_10 REAL,
    macd_line REAL,
    macd_signal REAL,
    macd_histogram REAL,
    stoch_k REAL,
    stoch_d REAL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticker_id) REFERENCES tickers (id),
    UNIQUE(ticker_id, date)
);

-- Three arrows signals
CREATE TABLE IF NOT EXISTS signals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker_id INTEGER NOT NULL,
    date DATE NOT NULL,
    sma_arrow TEXT CHECK(sma_arrow IN ('green', 'red')) NOT NULL,
    macd_arrow TEXT CHECK(macd_arrow IN ('green', 'red')) NOT NULL,
    stoch_arrow TEXT CHECK(stoch_arrow IN ('green', 'red')) NOT NULL,
    signal TEXT CHECK(signal IN ('BUY', 'SELL', 'WEAK BUY', 'WEAK SELL', 'HOLD')) NOT NULL,
    signal_strength TEXT CHECK(signal_strength IN ('Strong', 'Moderate', 'Neutral')) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ticker_id) REFERENCES tickers (id),
    UNIQUE(ticker_id, date)
);

-- Indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_price_data_ticker_date ON price_data (ticker_id, date);
CREATE INDEX IF NOT EXISTS idx_indicators_ticker_date ON indicators (ticker_id, date);
CREATE INDEX IF NOT EXISTS idx_signals_ticker_date ON signals (ticker_id, date);
CREATE INDEX IF NOT EXISTS idx_tickers_symbol ON tickers (symbol);

-- Insert default tickers
INSERT OR IGNORE INTO tickers (symbol, name, sector) VALUES
('SPY', 'SPDR S&P 500 ETF Trust', 'ETF'),
('QQQ', 'Invesco QQQ Trust', 'ETF'),
('VTI', 'Vanguard Total Stock Market ETF', 'ETF'),
('IWM', 'iShares Russell 2000 ETF', 'ETF'),
('DIA', 'SPDR Dow Jones Industrial Average ETF', 'ETF'),
('XLF', 'Financial Select Sector SPDR Fund', 'ETF'),
('XLK', 'Technology Select Sector SPDR Fund', 'ETF'),
('XLE', 'Energy Select Sector SPDR Fund', 'ETF'),
('XLV', 'Health Care Select Sector SPDR Fund', 'ETF'),
('GLD', 'SPDR Gold Shares', 'ETF');