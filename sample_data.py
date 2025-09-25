import pandas as pd
import numpy as np
from datetime import datetime, timedelta

def generate_sample_data(days=252, start_price=100, ticker="SPY"):
    """Generate sample stock data for testing"""
    np.random.seed(42)
    
    dates = pd.date_range(
        start=datetime.now() - timedelta(days=days),
        end=datetime.now(),
        freq='D'
    )
    
    prices = [start_price]
    
    for i in range(1, len(dates)):
        change = np.random.normal(0, 0.02)
        trend = 0.0005
        new_price = prices[-1] * (1 + change + trend)
        prices.append(max(new_price, 1))
    
    high_noise = np.random.normal(1.01, 0.01, len(prices))
    low_noise = np.random.normal(0.99, 0.01, len(prices))
    
    df = pd.DataFrame({
        'Date': dates,
        'Open': [price * np.random.normal(1, 0.005) for price in prices],
        'High': [price * max(1, noise) for price, noise in zip(prices, high_noise)],
        'Low': [price * min(1, noise) for price, noise in zip(prices, low_noise)],
        'Close': prices,
        'Volume': [int(np.random.normal(1000000, 200000)) for _ in prices]
    })
    
    df['Volume'] = df['Volume'].abs()
    
    df['High'] = np.maximum(df['High'], df[['Open', 'Close']].max(axis=1))
    df['Low'] = np.minimum(df['Low'], df[['Open', 'Close']].min(axis=1))
    
    return df

def get_spy_sample():
    """Get sample SPY data"""
    return generate_sample_data(days=252, start_price=420, ticker="SPY")

def get_qqq_sample():
    """Get sample QQQ data"""
    return generate_sample_data(days=252, start_price=350, ticker="QQQ")