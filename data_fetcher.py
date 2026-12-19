"""
Data fetcher module to get gold and silver prices (converted to INR per gram)
"""
import logging
from datetime import datetime, timedelta

import pandas as pd
import yfinance as yf

import config

logger = logging.getLogger(__name__)

FX_SYMBOL = "INR=X"  # USD/INR currency pair on Yahoo Finance
PRICE_COLUMNS = ['Open', 'High', 'Low', 'Close']
FX_SANITY_RANGE = (40, 200)  # Rates outside this range are treated as bad data


def to_daily_index(df):
    """
    Give a price frame a plain date index (no time of day, no time zone).

    COMEX futures and the USD/INR pair are stamped in different time zones,
    so they only line up once both are reduced to calendar dates.
    """
    if df.empty:
        return df.copy()
    out = df.copy()
    out.index = pd.DatetimeIndex(pd.to_datetime(out.index.date))
    out.index.name = 'Date'
    return out[~out.index.duplicated(keep='last')].sort_index()


def align_rates(price_index, fx_rates, fallback_rate):
    """
    Return one USD/INR rate per price date.

    Each day uses that day's rate, or the most recent earlier rate when the
    currency market had no quote that day. Days before the first quote use
    the first quote. If there are no quotes at all, every day uses
    ``fallback_rate``.
    """
    if fx_rates is None or fx_rates.empty:
        return pd.Series(float(fallback_rate), index=price_index)
    combined = fx_rates.reindex(fx_rates.index.union(price_index)).sort_index()
    return combined.ffill().bfill().reindex(price_index)


def convert_usd_oz_to_inr_gram(df, fx_rates, fallback_rate):
    """
    Convert USD per troy ounce prices to INR per gram, day by day.

    Args:
        df: Price frame with a date index and Open/High/Low/Close columns in USD/oz
        fx_rates: Series of USD/INR rates indexed by date (may be empty)
        fallback_rate: Rate used when ``fx_rates`` is empty

    Returns:
        New frame in INR/gram, with the rate used each day in a ``USDINR`` column
    """
    out = df.copy()
    rates = align_rates(out.index, fx_rates, fallback_rate)
    for col in PRICE_COLUMNS:
        if col in out.columns:
            out[col] = out[col] * rates / config.TROY_OUNCE_TO_GRAMS
    out['USDINR'] = rates
    return out


class CommodityDataFetcher:
    """Fetches and processes commodity price data with INR conversion"""

    def __init__(self):
        self.gold_symbol = config.GOLD_SYMBOL
        self.silver_symbol = config.SILVER_SYMBOL
        self.needs_conversion = config.NEEDS_INR_CONVERSION
        self.use_indian_exchange = config.USE_INDIAN_EXCHANGE
        self._usd_to_inr = None

    @property
    def usd_to_inr(self):
        """Latest USD/INR rate, fetched on first use."""
        if self._usd_to_inr is None:
            self._usd_to_inr = self.get_live_usd_to_inr()
        return self._usd_to_inr

    def get_live_usd_to_inr(self):
        """
        Fetch current USD to INR exchange rate from Yahoo Finance
        Falls back to config value if fetch fails
        """
        rates = self.fetch_fx_history(days=7)
        if not rates.empty:
            return float(rates.iloc[-1])
        logger.warning("Could not fetch live USD/INR rate, using fallback %s", config.APPROX_USD_TO_INR)
        return float(config.APPROX_USD_TO_INR)

    def fetch_fx_history(self, days=None, start=None, end=None):
        """
        Fetch daily USD/INR closing rates.

        Returns:
            Series indexed by date; empty if the fetch failed
        """
        if end is None:
            end = datetime.now()
        if start is None:
            start = end - timedelta(days=days or config.DEFAULT_HISTORY_DAYS)
        try:
            fx = yf.Ticker(FX_SYMBOL).history(start=start, end=end)
        except Exception as e:
            logger.warning("Error fetching USD/INR history: %s", e)
            return pd.Series(dtype=float)
        if fx.empty or 'Close' not in fx:
            return pd.Series(dtype=float)
        rates = to_daily_index(fx)['Close']
        low, high = FX_SANITY_RANGE
        return rates[(rates > low) & (rates < high)]

    def fetch_historical_data(self, symbol, days=None, convert_to_inr=None):
        """
        Fetch historical price data for a commodity

        Args:
            symbol: Ticker symbol (e.g., 'GOLDBEES.NS' for Indian ETF or 'GC=F' for COMEX)
            days: Number of calendar days of historical data
            convert_to_inr: If True, converts USD/oz prices to INR/gram (auto-detected if None)

        Returns:
            DataFrame with a date index and prices in INR (empty on failure)
        """
        if days is None:
            days = config.DEFAULT_HISTORY_DAYS
        if convert_to_inr is None:
            convert_to_inr = self.needs_conversion

        end_date = datetime.now()
        start_date = end_date - timedelta(days=days)

        try:
            df = yf.Ticker(symbol).history(start=start_date, end=end_date)

            if df.empty and ('.NS' in symbol or '.BO' in symbol):
                # Indian symbol failed, fall back to the international future
                alt_symbol = config.GOLD_SYMBOL_INTL if 'GOLD' in symbol.upper() else config.SILVER_SYMBOL_INTL
                logger.warning("No data for %s, trying %s", symbol, alt_symbol)
                df = yf.Ticker(alt_symbol).history(start=start_date, end=end_date)
                convert_to_inr = True

            if df.empty:
                # No silent fallback to GLD/SLV: their prices are per share,
                # not per ounce, so converting them would give wrong rupee prices.
                logger.warning("No data for %s", symbol)
                return pd.DataFrame()

            df = to_daily_index(df)

            if convert_to_inr:
                fx_rates = self.fetch_fx_history(start=start_date - timedelta(days=10), end=end_date)
                if fx_rates.empty:
                    logger.warning("USD/INR history unavailable; converting at %s for every day", config.APPROX_USD_TO_INR)
                else:
                    self._usd_to_inr = float(fx_rates.iloc[-1])
                df = convert_usd_oz_to_inr_gram(df, fx_rates, config.APPROX_USD_TO_INR)

            # GOLDBEES: 1 unit = 0.01 grams, so multiply by 100 for per-gram prices
            if config.USE_INDIAN_EXCHANGE and symbol == config.GOLD_INDIA_ETF:
                for col in PRICE_COLUMNS:
                    if col in df.columns:
                        df[col] = df[col] * 100

            return df
        except Exception as e:
            logger.error("Error fetching data for %s: %s", symbol, e)
            return pd.DataFrame()

    def get_gold_data(self, days=None):
        """Fetch gold price data (in INR)"""
        return self.fetch_historical_data(self.gold_symbol, days)

    def get_silver_data(self, days=None):
        """Fetch silver price data (in INR)"""
        return self.fetch_historical_data(self.silver_symbol, days)

    def get_commodity_data(self, commodity, days=None):
        """Fetch 'gold' or 'silver' price data (in INR)"""
        if commodity == 'gold':
            return self.get_gold_data(days)
        if commodity == 'silver':
            return self.get_silver_data(days)
        raise ValueError(f"Unknown commodity: {commodity}")

    def get_latest_price(self, symbol):
        """Get the most recent price for a commodity"""
        df = self.fetch_historical_data(symbol, days=7)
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
    logging.basicConfig(level=logging.INFO)
    fetcher = CommodityDataFetcher()

    print("Fetching Gold data...")
    gold_df = fetcher.get_gold_data(days=90)
    print(f"Gold records: {len(gold_df)}")
    if not gold_df.empty:
        print(f"Latest Gold price: ₹{gold_df['Close'].iloc[-1]:.2f}/g at USD/INR {gold_df['USDINR'].iloc[-1]:.2f}")

    print("\nFetching Silver data...")
    silver_df = fetcher.get_silver_data(days=90)
    print(f"Silver records: {len(silver_df)}")
    if not silver_df.empty:
        print(f"Latest Silver price: ₹{silver_df['Close'].iloc[-1]:.2f}/g")
