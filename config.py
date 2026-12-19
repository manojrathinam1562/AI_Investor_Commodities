"""
Configuration for the Gold & Silver Companion (India)

Rates and charges below are defaults that were checked in December 2026.
They change (import duty changed twice in two years), so the app lets you
edit them, and you should check them before relying on any number.
"""

# ============================================================================
# PRICE SOURCES
# ============================================================================
# Yahoo Finance has no MCX prices, so the app uses two sources:
#
# 1. COMEX futures converted to INR per gram (each day at that day's USD/INR
#    rate), plus import duty: the Indian market price of pure metal. Used for
#    digital metal, coins and bars, and jewellery.
# 2. The Nippon India ETFs on NSE, in INR per unit. Used for ETFs, and as a
#    stand-in for the value of gold and silver mutual funds (which hold ETFs).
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
# 13 May 2026 (it was cut from 15% to 6% in July 2024). Applied to
# COMEX-based prices; ETF prices already include it.
IMPORT_DUTY = {'gold': 0.15, 'silver': 0.15}
GST_RATE = 0.03  # GST on gold and silver value (unchanged by the Sept 2025 GST reform)

DEFAULT_CHANNEL = 'etf'
CHANNEL_DEFAULTS = {
    # ETFs: whole units on the stock exchange, held in demat
    'etf': {
        'brokerage_per_order': 0.0,  # Many discount brokers charge nothing for delivery buys; others ₹20
        'stamp_duty': 0.00015,       # 0.015% on delivery buys; no STT on gold ETFs
        'expense_ratio': 0.008,      # Per year (Gold BeES about 0.8%; some gold ETFs are cheaper)
    },
    # Gold/silver mutual funds (funds of funds holding ETFs): no demat needed
    'mutual_fund': {
        'expense_ratio': 0.006,  # Per year: the fund's own expense (often 0.05-0.6%) plus the ETF it holds
    },
    # Digital gold/silver bought in apps: not regulated by SEBI or RBI
    'digital': {
        'buy_premium': 0.015,    # Platform price above market (buy-sell spread is often 2-3% in all)
        'sell_discount': 0.015,  # Platform buy-back price below market
    },
    # Coins and bars from banks or jewellers
    'physical': {
        'buy_premium': 0.03,     # Premium above market; coins often cost more
        'sell_discount': 0.02,   # Deduction when selling back
    },
    # Jewellery: making charges are not returned when selling
    'jewellery': {
        'making_charge': 0.12,   # Share of the metal value; often 8-25% depending on design
        'making_gst': 0.05,      # GST on making charges (3% applies to the metal value)
        'sell_discount': 0.03,   # Jewellers' deduction when buying back old jewellery
    },
}

# Purity of jewellery by karat (24K counts as pure)
KARAT_PURITY = {24: 1.0, 22: 22 / 24, 18: 18 / 24, 14: 14 / 24}

# ============================================================================
# TAX ON SELLING (estimates; check with a tax adviser)
# ============================================================================
# Long-term gains are taxed at 12.5% without indexation; short-term gains at
# your income-tax slab rate. Listed ETFs become long-term after 12 months;
# physical, digital, jewellery and gold mutual funds (funds of funds) after
# 24 months. A 4% health and education cess applies on top.
LONG_TERM_TAX_RATE = 0.125
TAX_CESS = 0.04
LONG_TERM_AFTER_MONTHS = {'etf': 12, 'mutual_fund': 24, 'digital': 24, 'physical': 24, 'jewellery': 24}
DEFAULT_SLAB_RATE = 0.30

# ============================================================================
# YOUR PLAN
# ============================================================================
DEFAULT_MONTHLY_BUDGET = 10000  # Rupees per month
DEFAULT_FREQUENCY = 'monthly'   # 'monthly', 'weekly' or 'daily'
DEFAULT_BUY_DAY_OF_MONTH = 1    # For monthly plans: first trading day on or after this date
DEFAULT_BUY_WEEKDAY = 0         # For weekly plans: 0 = Monday ... 4 = Friday
TRADING_DAYS_PER_MONTH = 22     # Average trading days in a month

# ============================================================================
# PRICE SCORE (information only) AND THE TIMING EXPERIMENT
# ============================================================================
# The "Smart" rule tested on the Does Timing Help? page: invest the month's
# budget day by day, more when the price score is low and less when high.
MIN_DAILY_INVESTMENT_RATIO = 0.2
MAX_DAILY_INVESTMENT_RATIO = 3.0
ALLOCATION_CURVE_POWER = 1.0

BACKTEST_DEFAULT_YEARS = 10
BACKTEST_MAX_YEARS = 15

PRICE_PERCENTILE_WINDOW = 90  # Default window for the price percentile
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
DEFAULT_ANALYSIS_DAYS = 60

# ============================================================================
# DATA
# ============================================================================
DEFAULT_HISTORY_DAYS = 365
ANALYSIS_HISTORY_DAYS = 730  # Covers the longest analysis window plus indicator warm-up
APPROX_USD_TO_INR = 90  # Used only if the live USD/INR rate cannot be fetched
TROY_OUNCE_TO_GRAMS = 31.1035

# Storage
DATA_DIR = "data"
# Where portfolios are kept. Override with the DATABASE_URL environment
# variable (or Streamlit secret), e.g. a hosted Postgres database.
DATABASE_URL = "sqlite:///data/portfolio.db"
# Old CSV history from earlier versions; copied into the database once
INVESTMENT_HISTORY_FILE = "data/investment_history.csv"
