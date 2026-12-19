"""
Configuration file for AI Investment Tool - Indian Edition
"""

# ============================================================================
# PRICE SOURCES
# ============================================================================
# Yahoo Finance has no MCX prices, so the app uses two sources:
#
# 1. COMEX futures converted to INR per gram (each day at that day's USD/INR
#    rate). Import duty, GST and dealer premiums are added per buying channel
#    (see channels.py) to get what you pay for physical or digital metal.
# 2. The Nippon India ETFs on NSE, in INR per unit. Their prices already
#    reflect the Indian market, including import duty changes.
#
GOLD_SYMBOL = "GC=F"    # COMEX Gold Futures (USD/oz)
SILVER_SYMBOL = "SI=F"  # COMEX Silver Futures (USD/oz)
ETF_SYMBOLS = {
    'gold': "GOLDBEES.NS",    # Nippon India ETF Gold BeES (about 0.01 g of gold per unit)
    'silver': "SILVERBEES.NS",  # Nippon India Silver ETF (listed Feb 2022)
}

# ============================================================================
# BUYING COSTS (defaults; all can be changed in the app's sidebar)
# ============================================================================
# Import duty on gold and silver bullion: raised from 6% to about 15% on
# 13 May 2026 (it was cut from 15% to 6% in July 2024). It changes often,
# so check the current rate. Applied to COMEX-based prices for physical and
# digital metal; ETF prices already include it.
IMPORT_DUTY = {'gold': 0.15, 'silver': 0.15}
GST_RATE = 0.03  # GST on gold and silver (unchanged by the Sept 2025 GST reform)

DEFAULT_CHANNEL = 'physical'
CHANNEL_DEFAULTS = {
    # ETFs: whole units on the stock exchange, held in demat
    'etf': {
        'brokerage_per_order': 0.0,  # Many discount brokers charge nothing for delivery buys; others ₹20
        'stamp_duty': 0.00015,       # 0.015% on delivery buys; no STT on gold ETFs
        'expense_ratio': 0.008,      # Per year, taken from the fund's value (Gold BeES about 0.8%)
    },
    # Digital gold/silver bought in apps: not regulated by SEBI or RBI
    'digital': {
        'buy_premium': 0.015,    # Platform price above market (buy-sell spread is often 2-3% in all)
        'sell_discount': 0.015,  # Platform buy-back price below market
    },
    # Coins and bars from banks or jewellers
    'physical': {
        'buy_premium': 0.03,     # Premium or making charge above market; coins often cost more
        'sell_discount': 0.02,   # Deduction when selling back
    },
}

# Data settings
DEFAULT_HISTORY_DAYS = 365  # Days of historical data to fetch
LOOKBACK_PERIOD = 30  # Days to analyze for price trends

# Investment settings
DEFAULT_MONTHLY_BUDGET = 10000  # Default monthly budget in INR (₹10,000)
TRADING_DAYS_PER_MONTH = 22  # Average trading days in a month
MIN_DAILY_INVESTMENT_RATIO = 0.2  # Minimum investment as ratio of the day's base amount
MAX_DAILY_INVESTMENT_RATIO = 3.0  # Maximum investment as ratio of the day's base amount
ALLOCATION_CURVE_POWER = 1.0  # 1 = straight line; higher values back-load more of the budget onto the last day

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

# Storage
DATA_DIR = "data"
# Where portfolios are kept. Override with the DATABASE_URL environment
# variable (or Streamlit secret), e.g. a hosted Postgres database.
DATABASE_URL = "sqlite:///data/portfolio.db"
# Old CSV history from earlier versions; copied into the database once
INVESTMENT_HISTORY_FILE = "data/investment_history.csv"
