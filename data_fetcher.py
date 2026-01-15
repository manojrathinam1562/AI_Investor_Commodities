"""
Data fetcher module to get gold and silver prices (converted to INR)
"""
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta
import config


class CommodityDataFetcher:
    """Fetches and processes commodity price data with INR conversion"""
    
    def __init__(self):
        self.gold_symbol = config.GOLD_SYMBOL
        self.silver_symbol = config.SILVER_SYMBOL
        self.needs_conversion = config.NEEDS_INR_CONVERSION
        self.use_indian_exchange = config.USE_INDIAN_EXCHANGE
        # Fetch live USD to INR rate
        self.usd_to_inr = self.get_live_usd_to_inr()
        print(f"💱 Using live USD/INR rate: {self.usd_to_inr:.2f}")
    
    def get_live_usd_to_inr(self):
        """
        Fetch current USD to INR exchange rate from Yahoo Finance
        Falls back to config value if fetch fails
        """
        try:
            # Fetch INR=X (USD/INR currency pair)
            currency_ticker = yf.Ticker("INR=X")
            currency_data = currency_ticker.history(period="1d")
            
            if not currency_data.empty:
                live_rate = currency_data['Close'].iloc[-1]
                if live_rate > 50 and live_rate < 150:  # Sanity check
                    return live_rate
            
            # Fallback to config value
            print(f"⚠️ Could not fetch live rate, using fallback: {config.APPROX_USD_TO_INR}")
            return config.APPROX_USD_TO_INR
            
        except Exception as e:
            print(f"⚠️ Error fetching USD/INR rate: {e}. Using fallback: {config.APPROX_USD_TO_INR}")
            return config.APPROX_USD_TO_INR
        
    def fetch_historical_data(self, symbol, days=None, convert_to_inr=None):
        """
        Fetch historical price data for a commodity
        
        Args:
            symbol: Ticker symbol (e.g., 'GOLDBEES.NS' for Indian ETF or 'GC=F' for COMEX)
            days: Number of days of historical data
            convert_to_inr: If True, converts USD prices to INR (auto-detected if None)
            
        Returns:
            DataFrame with price data (in INR)
        """
        if days is None:
            days = config.DEFAULT_HISTORY_DAYS
        
        # Auto-detect if conversion needed
        if convert_to_inr is None:
            convert_to_inr = self.needs_conversion
            
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)
        
        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(start=start_date, end=end_date)
            
            if df.empty:
                print(f"No data for {symbol}, trying alternative...")
                # Try alternative symbols
                if '.NS' in symbol or '.BO' in symbol:
                    # Indian symbol failed, try international
                    alt_symbol = config.GOLD_SYMBOL_INTL if 'GOLD' in symbol.upper() else config.SILVER_SYMBOL_INTL
                    print(f"Trying international symbol: {alt_symbol}")
                    ticker = yf.Ticker(alt_symbol)
                    df = ticker.history(start=start_date, end=end_date)
                    convert_to_inr = True  # Need conversion for international
                else:
                    # International symbol failed, try ETF
                    alt_symbol = config.GOLD_ETF if 'GC' in symbol else config.SILVER_ETF
                    ticker = yf.Ticker(alt_symbol)
                    df = ticker.history(start=start_date, end=end_date)
            
            # Convert USD to INR if needed
            if convert_to_inr and not df.empty:
                price_columns = ['Open', 'High', 'Low', 'Close']
                for col in price_columns:
                    if col in df.columns:
                        # Convert USD/oz to INR/gram
                        # 1. USD to INR
                        # 2. Troy ounce to grams (divide by 31.1035)
                        df[col] = (df[col] * self.usd_to_inr) / config.TROY_OUNCE_TO_GRAMS
                print(f"✓ Converted COMEX prices to INR per gram (1 USD = ₹{self.usd_to_inr}, 1 oz = 31.1g)")
            elif not df.empty and not convert_to_inr:
                print(f"✓ Using Indian market prices (already in INR)")
            
            # Apply GOLDBEES scaling: 1 unit = 0.01 grams
            # Multiply prices by 100 to show per-gram prices
            if not df.empty and config.USE_INDIAN_EXCHANGE and symbol == config.GOLD_INDIA_ETF:
                print(f"✓ Applying GOLDBEES scaling: Converting to per-gram prices (1 unit = 0.01g)")
                price_columns = ['Open', 'High', 'Low', 'Close']
                for col in price_columns:
                    if col in df.columns:
                        df[col] = df[col] * 100
                
            return df
        except Exception as e:
            print(f"Error fetching data for {symbol}: {e}")
            return pd.DataFrame()
    
    def get_gold_data(self, days=None):
        """Fetch gold price data (in INR)"""
        return self.fetch_historical_data(self.gold_symbol, days)
    
    def get_silver_data(self, days=None):
        """Fetch silver price data (in INR)"""
        return self.fetch_historical_data(self.silver_symbol, days)
    
    def get_latest_price(self, symbol):
        """Get the most recent price for a commodity"""
        df = self.fetch_historical_data(symbol, days=5)
        if not df.empty:
            return df['Close'].iloc[-1]
        return None
    
    def get_gold_price(self):
        """Get current gold price"""
        return self.get_latest_price(self.gold_symbol)
    
    def get_silver_price(self):
        """Get current silver price"""
        return self.get_latest_price(self.silver_symbol)
    
    def get_price_statistics(self, df, window=None):
        """
        Calculate price statistics for a given period
        
        Args:
            df: DataFrame with price data
            window: Rolling window for calculations
            
        Returns:
            Dictionary with statistics
        """
        if window is None:
            window = config.PRICE_PERCENTILE_WINDOW
            
        if df.empty:
            return {}
        
        recent_prices = df['Close'].tail(window)
        
        stats = {
            'current_price': df['Close'].iloc[-1],
            'mean': recent_prices.mean(),
            'median': recent_prices.median(),
            'std': recent_prices.std(),
            'min': recent_prices.min(),
            'max': recent_prices.max(),
            'percentile_25': recent_prices.quantile(0.25),
            'percentile_50': recent_prices.quantile(0.50),
            'percentile_75': recent_prices.quantile(0.75),
        }
        
        # Calculate current price position (0-100 scale)
        price_range = stats['max'] - stats['min']
        if price_range > 0:
            stats['price_position'] = ((stats['current_price'] - stats['min']) / price_range) * 100
        else:
            stats['price_position'] = 50
            
        return stats


if __name__ == "__main__":
    # Test the fetcher
    fetcher = CommodityDataFetcher()
    
    print("Fetching Gold data...")
    gold_df = fetcher.get_gold_data(days=90)
    print(f"Gold records: {len(gold_df)}")
    print(f"Latest Gold price: ${fetcher.get_gold_price():.2f}")
    
    print("\nFetching Silver data...")
    silver_df = fetcher.get_silver_data(days=90)
    print(f"Silver records: {len(silver_df)}")
    print(f"Latest Silver price: ${fetcher.get_silver_price():.2f}")
    
    print("\nGold Statistics:")
    stats = fetcher.get_price_statistics(gold_df)
    for key, value in stats.items():
        if isinstance(value, float):
            print(f"  {key}: ${value:.2f}")
        else:
            print(f"  {key}: {value}")
