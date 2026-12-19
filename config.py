"""
Configuration file for AI Investment Tool - Indian Edition
"""

# ============================================================================
# INDIAN COMMODITY EXCHANGE OPTIONS
# ============================================================================
# 
# OPTION 1: Indian ETFs (NSE/BSE) - RECOMMENDED ✅
# These trade in INR directly on Indian stock exchanges
# Better for Indian investors - reflects actual Indian market prices
#
GOLD_INDIA_ETF = "GOLDBEES.NS"    # Nippon India Gold ETF (NSE)
SILVER_INDIA_ETF = "SILVERBEES.NS" # Nippon India Silver ETF (NSE) - if available
GOLD_INDIA_ETF_ALT = "GOLDSHARE.NS" # HDFC Gold ETF alternative

#
# OPTION 2: International (Current Setup) - WITH LIMITATIONS ⚠️
# Uses COMEX prices converted to INR
# May have 5-10% deviation from actual Indian prices due to:
# - Import duties (10% gold, 15% silver)
# - GST (3% on physical gold)
# - Local demand-supply premium
# - Currency conversion timing lag
#
GOLD_SYMBOL_INTL = "GC=F"   # COMEX Gold Futures (USD/oz)
SILVER_SYMBOL_INTL = "SI=F"  # COMEX Silver Futures (USD/oz)
GOLD_ETF_INTL = "GLD"        # SPDR Gold Shares
SILVER_ETF_INTL = "SLV"      # iShares Silver Trust

# ============================================================================
# ACTIVE CONFIGURATION - Choose your data source
# ============================================================================
#
# For PHYSICAL GOLD investment (bars/coins): Use international COMEX prices
# For Gold ETF investment: Use Indian GOLDBEES
#
USE_INDIAN_EXCHANGE = False  # ✅ Use COMEX for physical gold prices

# ============================================================================
# ETF UNIT SCALING FACTORS (Only used if USE_INDIAN_EXCHANGE = True)
# ============================================================================
# GOLDBEES: 1 unit = 0.01 grams (1 centigram) of gold
# To show per-gram prices, we multiply by 100
# To show actual grams owned, we divide units by 100
#
GOLDBEES_GRAMS_PER_UNIT = 0.01  # 1 unit = 0.01 grams
SILVERBEES_GRAMS_PER_UNIT = 1.0  # 1 unit = 1 gram (approximate)

if USE_INDIAN_EXCHANGE:
    # Use Indian ETF prices (already in INR) - FOR ETF INVESTMENT ONLY
    GOLD_SYMBOL = GOLD_INDIA_ETF       # GOLDBEES.NS
    SILVER_SYMBOL = SILVER_INDIA_ETF   # Try SILVERBEES, fallback to international
    GOLD_ETF = GOLD_INDIA_ETF_ALT      # Alternative Indian ETF
    SILVER_ETF = SILVER_SYMBOL_INTL    # Fallback to international if Indian not available
    NEEDS_INR_CONVERSION = False       # Already in INR
else:
    # Use international prices (need INR conversion) - FOR PHYSICAL GOLD INVESTMENT
    GOLD_SYMBOL = GOLD_SYMBOL_INTL
    SILVER_SYMBOL = SILVER_SYMBOL_INTL
    GOLD_ETF = GOLD_ETF_INTL
    SILVER_ETF = SILVER_ETF_INTL
    NEEDS_INR_CONVERSION = True

# Note about MCX/NCDEX:
# Yahoo Finance doesn't support MCX/NCDEX symbols directly
# Using Indian ETFs is the best alternative for Indian market prices
# ETF prices track actual Indian gold/silver prices closely

# Data settings
DEFAULT_HISTORY_DAYS = 365  # Days of historical data to fetch
LOOKBACK_PERIOD = 30  # Days to analyze for price trends

# Investment settings
DEFAULT_MONTHLY_BUDGET = 10000  # Default monthly budget in INR (₹10,000)
TRADING_DAYS_PER_MONTH = 22  # Average trading days in a month
MIN_DAILY_INVESTMENT_RATIO = 0.2  # Minimum investment as ratio of the day's base amount
MAX_DAILY_INVESTMENT_RATIO = 3.0  # Maximum investment as ratio of the day's base amount
ALLOCATION_CURVE_POWER = 2.0  # Higher = more of the range reserved for very low scores

# Cash reserve option (tested in the backtest): unspent budget rolls into next
# month instead of being invested on the month's last trading day. Anything
# above this many months of budget is invested at month end.
CARRY_OVER_MAX_MONTHS = 1.0

# Backtest settings
BACKTEST_DEFAULT_YEARS = 5
BACKTEST_MAX_YEARS = 15
BACKTEST_RANDOM_RUNS = 200  # Random-timing runs used to judge whether the edge beats luck

# Currency settings
CURRENCY_SYMBOL = '₹'  # Indian Rupee
CURRENCY_NAME = 'INR'
APPROX_USD_TO_INR = 83  # Approximate conversion rate (update as needed)

# Gold/Silver unit conversions
TROY_OUNCE_TO_GRAMS = 31.1035  # 1 troy ounce = 31.1035 grams (for COMEX conversion)

# AI/ML settings
PRICE_PERCENTILE_WINDOW = 90  # Days to calculate price percentiles
MA_SHORT = 10  # Short-term moving average
MA_LONG = 30  # Long-term moving average
MIN_SCORE_HISTORY = 20  # Fewest closing prices needed before the price score means anything

# Weights of the parts of the price score (must add up to 1)
SCORE_WEIGHTS = {
    'percentile': 0.40,  # Where today's price sits among recent prices
    'moving_average': 0.30,  # Above or below the short and long moving averages
    'rsi': 0.20,  # Momentum (RSI)
    'bollinger': 0.10,  # Position inside the Bollinger Bands
}

# Analysis window used when the app starts
DEFAULT_ANALYSIS_DAYS = 60

# Price history kept for analysis (needs to cover the longest analysis window
# plus indicator warm-up)
ANALYSIS_HISTORY_DAYS = 730

# File paths
DATA_DIR = "data"
INVESTMENT_HISTORY_FILE = "data/investment_history.csv"
