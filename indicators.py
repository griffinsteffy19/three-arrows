import pandas as pd
import numpy as np

def calculate_sma(data, period=10):
    """Calculate Simple Moving Average"""
    return data.rolling(window=period).mean()

def calculate_macd(data, fast=8, slow=17, signal=9):
    """Calculate MACD indicator with specified parameters"""
    ema_fast = data.ewm(span=fast).mean()
    ema_slow = data.ewm(span=slow).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal).mean()
    histogram = macd_line - signal_line
    
    return macd_line, signal_line, histogram

def calculate_slow_stochastic(high, low, close, k_period=14, d_period=5, smooth=0):
    """Calculate Slow Stochastic indicator"""
    lowest_low = low.rolling(window=k_period).min()
    highest_high = high.rolling(window=k_period).max()
    
    k_percent = 100 * ((close - lowest_low) / (highest_high - lowest_low))
    
    if smooth > 0:
        k_percent = k_percent.rolling(window=smooth).mean()
    
    d_percent = k_percent.rolling(window=d_period).mean()
    
    return k_percent, d_percent

def determine_sma_arrow(price, sma):
    """Determine SMA arrow color based on price vs SMA"""
    if price > sma:
        return 'green'
    else:
        return 'red'

def determine_macd_arrow(macd_line, signal_line, histogram):
    """Determine MACD arrow color based on momentum crossing through 0"""
    current_macd = macd_line.iloc[-1] if not pd.isna(macd_line.iloc[-1]) else 0
    current_histogram = histogram.iloc[-1] if not pd.isna(histogram.iloc[-1]) else 0
    
    if current_macd > 0 and current_histogram > 0:
        return 'green'
    else:
        return 'red'

def determine_stochastic_arrow(k_percent, d_percent, volume=None):
    """Determine Stochastic arrow color with phantom arrow logic"""
    current_k = k_percent.iloc[-1] if not pd.isna(k_percent.iloc[-1]) else 50
    
    if current_k > 80:
        if volume is not None and volume.iloc[-1] > 20000:
            return 'green'
        else:
            return 'red'
    elif current_k < 20:
        if volume is not None and volume.iloc[-1] < 80000:
            return 'red'
        else:
            return 'green'
    else:
        if current_k > d_percent.iloc[-1]:
            return 'green'
        else:
            return 'red'

def get_three_arrows_signal(df, volume_col=None):
    """Calculate all indicators and determine the three arrows signal"""
    close = df['Close']
    high = df['High']
    low = df['Low']
    volume = df[volume_col] if volume_col and volume_col in df.columns else None
    
    sma = calculate_sma(close, 10)
    macd_line, signal_line, histogram = calculate_macd(close, 8, 17, 9)
    k_percent, d_percent = calculate_slow_stochastic(high, low, close, 14, 5, 0)
    
    sma_arrow = determine_sma_arrow(close.iloc[-1], sma.iloc[-1])
    macd_arrow = determine_macd_arrow(macd_line, signal_line, histogram)
    stoch_arrow = determine_stochastic_arrow(k_percent, d_percent, volume)
    
    arrows = [sma_arrow, macd_arrow, stoch_arrow]
    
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
    
    return {
        'sma': sma,
        'macd_line': macd_line,
        'signal_line': signal_line,
        'histogram': histogram,
        'k_percent': k_percent,
        'd_percent': d_percent,
        'sma_arrow': sma_arrow,
        'macd_arrow': macd_arrow,
        'stoch_arrow': stoch_arrow,
        'arrows': arrows,
        'signal': signal,
        'signal_strength': signal_strength
    }

def get_three_arrows_from_database_data(data_dict):
    """Get three arrows signal from database data structure"""
    if not data_dict or 'latest_signal' not in data_dict:
        return None
    
    latest_signal = data_dict['latest_signal']
    if not latest_signal:
        return None
    
    # Get the indicators dataframe
    indicators_df = data_dict.get('indicators')
    if indicators_df is None or indicators_df.empty:
        return None
    
    # Get the latest row with data
    latest_row = indicators_df.dropna(subset=['sma_10', 'macd_line', 'stoch_k']).iloc[-1]
    
    return {
        'sma': indicators_df['sma_10'].dropna(),
        'macd_line': indicators_df['macd_line'].dropna(),
        'signal_line': indicators_df['macd_signal'].dropna(),
        'histogram': indicators_df['macd_histogram'].dropna(),
        'k_percent': indicators_df['stoch_k'].dropna(),
        'd_percent': indicators_df['stoch_d'].dropna(),
        'sma_arrow': latest_signal['sma_arrow'],
        'macd_arrow': latest_signal['macd_arrow'],
        'stoch_arrow': latest_signal['stoch_arrow'],
        'arrows': [latest_signal['sma_arrow'], latest_signal['macd_arrow'], latest_signal['stoch_arrow']],
        'signal': latest_signal['signal'],
        'signal_strength': latest_signal['signal_strength']
    }