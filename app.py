"""
Gold & Silver Companion (India) - Streamlit app

Runs your own regular plan for gold or silver, shows what each way of buying
really costs, tracks everything you own at what it would fetch, and shows
the evidence on whether timing purchases helps. It does not give investment
advice.
"""
import logging

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from advisor import india_today, plan_status
from ai_analysis import AIAnalysisEngine
from backtest import FIXED, MONTH_START, SMART, run_backtest
from channels import (CHANNELS, PLAN_CHANNELS, BuyingCosts, buy_price, cost_comparison, default_costs,
                      market_prices, sell_price)
from data_fetcher import CommodityDataFetcher
from investment_tracker import InvestmentTracker
from plan import FREQUENCIES, WEEKDAYS, describe, purchase_days
from portfolio_analysis import lot_values, timing_vs_even_sip, xirr
from storage import LOCAL_OWNER, PortfolioStore, database_url, describe_url
from tax import tax_if_sold

logging.basicConfig(level=logging.INFO)

# Chart colours (validated categorical slots and diverging pair)
COLOR_1 = '#257de0'  # blue
COLOR_2 = '#f47230'  # orange
COLOR_3 = '#00b894'  # aqua
COLOR_CHEAPER = '#257de0'  # blue: cheaper than Daily SIP
COLOR_DEARER = '#ec4647'  # red: dearer than Daily SIP
STRATEGY_COLORS = {FIXED: COLOR_2, MONTH_START: COLOR_3, SMART: COLOR_1}

FORECAST_CHECK_HORIZON = 10  # Trading days ahead used to check the forecast
RATIO_HISTORY_YEARS = 10  # Years used to judge the gold/silver ratio
COMPARISON_YEARS = 5  # Holding period for the cost check on the Today page
ORDERS_PER_MONTH = {'monthly': 1, 'weekly': 4.3, 'daily': config.TRADING_DAYS_PER_MONTH}
SLAB_RATES = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30]

PAGES = ["🏠 Today", "💸 Where to Buy", "📦 My Gold", "🔬 Does Timing Help?"]

st.set_page_config(
    page_title="Gold & Silver Companion - India",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 0.5rem;
    }
    @media (max-width: 768px) {
        .main .block-container { padding: 1rem 0.5rem; }
        .stButton button { min-height: 48px; font-size: 16px; }
        .stNumberInput input { font-size: 16px; }
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Cached data loading - each price series is fetched once and shared by all pages
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)  # 5 minutes
def load_price_history(commodity):
    """Last two years of COMEX prices in INR per gram (before import duty)."""
    return CommodityDataFetcher().get_commodity_data(commodity, config.ANALYSIS_HISTORY_DAYS)


@st.cache_data(ttl=300, show_spinner=False)
def load_etf_history(commodity):
    """Last two years of NSE ETF prices in INR per unit."""
    return CommodityDataFetcher().get_etf_data(commodity, config.ANALYSIS_HISTORY_DAYS)


@st.cache_data(ttl=12 * 3600, show_spinner=False)  # Long history changes slowly
def load_long_history(commodity):
    return CommodityDataFetcher().get_commodity_data(commodity, _long_days())


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def load_long_etf_history(commodity):
    return CommodityDataFetcher().get_etf_data(commodity, _long_days())


def _long_days():
    return int(config.BACKTEST_MAX_YEARS * 365.25) + 400


def channel_prices(commodity, channel, import_duty, long=False):
    """Market prices for a route: ETF per unit, or COMEX + import duty per gram of pure metal."""
    if CHANNELS[channel].price_source == 'etf':
        return (load_long_etf_history if long else load_etf_history)(commodity)
    base = (load_long_history if long else load_price_history)(commodity)
    return market_prices(base, channel, BuyingCosts(import_duty=import_duty))


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def cached_backtest(commodity, source, years, monthly_budget, lookback_days):
    """Run the timing backtest on COMEX ('comex') or ETF ('etf') prices."""
    df = load_long_etf_history(commodity) if source == 'etf' else load_long_history(commodity)
    if df.empty:
        return None
    scores = AIAnalysisEngine().price_score_series(df, lookback_days)
    start = df.index[-1] - pd.DateOffset(years=years)
    return run_backtest(df['Close'], scores, monthly_budget, start=start)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_forecast_check(commodity):
    """How a simple price forecast has done against 'the price stays the same'."""
    df = load_price_history(commodity)
    if df.empty:
        return None
    return AIAnalysisEngine().evaluate_forecast(df, horizon=FORECAST_CHECK_HORIZON)


@st.cache_resource(show_spinner=False)
def get_store(url):
    """One database connection pool per URL, shared across reruns."""
    return PortfolioStore(url)


# ---------------------------------------------------------------------------
# Sign-in
# ---------------------------------------------------------------------------
def read_secret(name):
    """A Streamlit secret, or None when there is no secrets file or no such secret."""
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def login_configured():
    """True when .streamlit/secrets.toml (or the cloud's secrets) has an [auth] section."""
    try:
        return 'auth' in st.secrets
    except Exception:
        return False


def current_owner():
    """
    Whose portfolio to show: the signed-in user's email when sign-in is set
    up, otherwise the single local portfolio. Shows a sign-in page and stops
    when sign-in is set up but nobody is signed in.
    """
    if not login_configured():
        return LOCAL_OWNER
    if not st.user.is_logged_in:
        st.markdown('<p class="main-header">💰 Gold & Silver Companion</p>', unsafe_allow_html=True)
        st.info("🔒 Sign in to see your own plan and portfolio. Each account only sees its own records.")
        st.button("Sign in with Google", on_click=st.login, type="primary")
        st.stop()
    return st.user.email


# ---------------------------------------------------------------------------
# Formatting and inputs
# ---------------------------------------------------------------------------
def format_inr(amount):
    """Format amount in Indian Rupee with lakh/crore notation"""
    if amount is None or not np.isfinite(amount):
        return "n/a"
    sign = "-" if amount < 0 else ""
    amount = abs(amount)
    if amount >= 10000000:
        return f"{sign}₹{amount/10000000:.2f} Cr"
    if amount >= 100000:
        return f"{sign}₹{amount/100000:.2f} L"
    return f"{sign}₹{amount:,.2f}"


def format_quantity(quantity, channel):
    """'0.0567 g', '5 units' or '12.345 units'."""
    if CHANNELS[channel].unit == 'gram':
        return f"{quantity:.4f} g"
    if CHANNELS[channel].whole_units:
        n = int(round(quantity))
        return f"{n} unit{'s' if n != 1 else ''}"
    return f"{quantity:.3f} units"


def karat_of(purity):
    """Nearest karat for a purity, e.g. 0.9167 -> 22."""
    return min(config.KARAT_PURITY, key=lambda k: abs(config.KARAT_PURITY[k] - purity))


def cost_inputs(channel, commodity):
    """Sidebar inputs for the route's costs; returns BuyingCosts."""
    defaults = default_costs(channel, commodity)
    prefix = f"{channel}_{commodity}"
    if channel == 'etf':
        brokerage = st.number_input("Brokerage per order (₹)", min_value=0.0, value=defaults.brokerage_per_order,
                                    step=5.0, key=f"{prefix}_brokerage",
                                    help="Many discount brokers charge nothing for delivery buys; others charge ₹20.")
        stamp = st.number_input("Stamp duty (%)", min_value=0.0, value=defaults.stamp_duty * 100,
                                step=0.005, format="%.3f", key=f"{prefix}_stamp")
        expense = st.number_input("Expense ratio (% per year)", min_value=0.0,
                                  value=defaults.expense_ratio * 100, step=0.05, key=f"{prefix}_expense",
                                  help="Gold BeES is about 0.8%; some gold ETFs are cheaper.")
        return BuyingCosts(brokerage_per_order=brokerage, stamp_duty=stamp / 100, expense_ratio=expense / 100)
    if channel == 'mutual_fund':
        expense = st.number_input("Total expense ratio (% per year)", min_value=0.0,
                                  value=defaults.expense_ratio * 100, step=0.05, key=f"{prefix}_expense",
                                  help="The fund's own expense ratio plus that of the ETF it holds.")
        return BuyingCosts(expense_ratio=expense / 100)

    duty = st.number_input("Import duty (%)", min_value=0.0, value=defaults.import_duty * 100, step=0.5,
                           key=f"{prefix}_duty",
                           help="About 15% since 13 May 2026 (6% before). Check the current rate.")
    gst = st.number_input("GST (%)", min_value=0.0, value=defaults.gst * 100, step=0.5, key=f"{prefix}_gst")
    premium = st.number_input("Seller's premium over market (%)", min_value=0.0,
                              value=defaults.buy_premium * 100, step=0.5, key=f"{prefix}_premium",
                              help="Platform spread or dealer premium on top of the market price.")
    discount = st.number_input("Resale discount (%)", min_value=0.0, max_value=100.0,
                               value=defaults.sell_discount * 100, step=0.5, key=f"{prefix}_discount",
                               help="How far below the market price a buy-back pays.")
    return BuyingCosts(import_duty=duty / 100, gst=gst / 100, buy_premium=premium / 100,
                       sell_discount=discount / 100)


def main():
    if 'active_tab' not in st.session_state:
        st.session_state.active_tab = 0

    owner = current_owner()
    store = get_store(database_url(read_secret('DATABASE_URL')))
    if owner == LOCAL_OWNER and store.migrate_legacy_csv(config.INVESTMENT_HISTORY_FILE):
        st.toast("Imported your earlier investment history into the database.")

    st.markdown('<p class="main-header">💰 Gold & Silver Companion</p>', unsafe_allow_html=True)
    st.caption("Your regular gold or silver plan, the true cost of each way of buying, and everything you own "
               "in one place. Prices in rupees. This app does not give investment advice.")

    with st.sidebar:
        selected_tab = st.radio("Page", list(range(len(PAGES))), format_func=lambda x: PAGES[x],
                                key='tab_nav', index=st.session_state.active_tab, label_visibility="collapsed")
        st.session_state.active_tab = selected_tab

        if owner != LOCAL_OWNER:
            st.caption(f"Signed in as **{owner}**")
            st.button("Sign out", on_click=st.logout)

        st.markdown("---")
        st.markdown("**Your plan**")
        monthly_budget = st.number_input("Monthly budget (₹)", min_value=100, max_value=10000000,
                                         value=config.DEFAULT_MONTHLY_BUDGET, step=500)
        commodity = st.selectbox("Metal", ["gold", "silver"], format_func=str.title)
        channel = st.selectbox("How you buy", PLAN_CHANNELS, index=PLAN_CHANNELS.index(config.DEFAULT_CHANNEL),
                               format_func=lambda k: CHANNELS[k].label)
        frequency = st.selectbox("How often", list(FREQUENCIES), index=list(FREQUENCIES).index(config.DEFAULT_FREQUENCY),
                                 format_func=lambda k: FREQUENCIES[k])
        if frequency == 'monthly':
            buy_day = st.number_input("Day of the month", min_value=1, max_value=28,
                                      value=config.DEFAULT_BUY_DAY_OF_MONTH, step=1)
        elif frequency == 'weekly':
            buy_day = st.selectbox("Day of the week", list(range(5)), index=config.DEFAULT_BUY_WEEKDAY,
                                   format_func=lambda d: WEEKDAYS[d])
        else:
            buy_day = 0

        with st.expander(f"💸 Costs & duty ({CHANNELS[channel].short})"):
            costs = cost_inputs(channel, commodity)

        st.markdown("---")
        if st.button("🔄 Refresh prices", use_container_width=True):
            load_price_history.clear()
            load_etf_history.clear()
            cached_forecast_check.clear()

    data_note = st.sidebar.empty()

    engine = AIAnalysisEngine()
    tracker = InvestmentTracker(store, owner)

    with st.spinner(f"Loading {commodity} prices..."):
        df = channel_prices(commodity, channel, costs.import_duty)

    if df.empty:
        source = config.ETF_SYMBOLS[commodity] if CHANNELS[channel].price_source == 'etf' else f"{commodity} (COMEX)"
        st.error(f"❌ Could not load {source} prices. Please check your internet connection.")
        return

    status = plan_status(df, channel, costs, monthly_budget, frequency, buy_day,
                         spent_this_month=tracker.spent_in_month(india_today()), engine=engine)

    fx_line = f"💱 USD/INR: ₹{df['USDINR'].iloc[-1]:.2f}\n\n" if 'USDINR' in df.columns else ""
    data_note.info(f"{fx_line}🕒 Prices as of {status['signal']['price_date']:%d %b %Y}")

    st.markdown("---")
    plan = dict(commodity=commodity, channel=channel, costs=costs, monthly_budget=monthly_budget,
                frequency=frequency, buy_day=buy_day)
    if selected_tab == 0:
        render_today(df, status, engine, **plan)
    elif selected_tab == 1:
        render_where_to_buy(**plan)
    elif selected_tab == 2:
        render_my_gold(tracker, store, status, **plan)
    elif selected_tab == 3:
        render_timing(**plan)

    st.markdown("---")
    st.markdown("""
    <div style='text-align: center; color: gray; padding: 1rem;'>
        <p>💡 This tool calculates amounts and costs for the plan you choose. It is not investment advice and does
        not predict prices. Rates, duties and taxes change; check them before acting.</p>
        <p>Prices: Yahoo Finance (COMEX futures, NSE ETFs, USD/INR) · refreshed every 5 minutes</p>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Page 1: Today
# ---------------------------------------------------------------------------
def render_today(df, status, engine, commodity, channel, costs, monthly_budget, frequency, buy_day):
    st.subheader("🏠 Today")
    upcoming, bought, signal = status['next'], status['purchase'], status['signal']
    price = signal['current_price']
    route = CHANNELS[channel]

    # 1. What the plan does next
    when = "Today" if upcoming['is_today'] else f"Next purchase: {upcoming['date']:%a %d %b %Y}"
    st.markdown(f"#### 🛒 {when}")
    if channel == 'etf':
        symbol = config.ETF_SYMBOLS[commodity].replace('.NS', '')
        if bought['quantity'] < 1:
            st.info(f"{format_inr(upcoming['amount'])} is less than one {symbol} unit (₹{price:,.2f}). "
                    f"It stays in the budget for the next purchase.")
        else:
            st.success(f"**Buy {format_quantity(bought['quantity'], channel)} of {symbol} for about "
                       f"{format_inr(bought['spend'])}** at ₹{price:,.2f} per unit (latest close), including "
                       f"{format_inr(bought['charges'])} stamp duty and brokerage. "
                       f"{format_inr(bought['leftover'])} stays in the budget.")
    elif channel == 'mutual_fund':
        st.success(f"**Invest {format_inr(upcoming['amount'])} in your {commodity} fund.** Units are allotted at "
                   f"the day's NAV; there is no GST or brokerage.")
    else:
        st.success(f"**{format_inr(bought['spend'])} buys about {format_quantity(bought['quantity'], channel)}** at "
                   f"{format_inr(buy_price(price, channel, costs))}/g including {costs.gst:.0%} GST and a "
                   f"{costs.buy_premium:.1%} premium ({format_inr(bought['charges'])} of it). Selling back would "
                   f"fetch about {format_inr(sell_price(price, channel, costs))}/g.")

    month_days = purchase_days(upcoming['date'].year, upcoming['date'].month, frequency, buy_day)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Monthly budget", format_inr(monthly_budget))
    c2.metric("Invested this month", format_inr(status['spent_this_month']),
              help="From the purchases you record on My Gold")
    c3.metric("Next amount", format_inr(upcoming['amount']),
              help="Budget left this month ÷ purchases left this month")
    c4.metric("Purchases left", f"{upcoming['purchases_left']} of {len(month_days)}",
              help=describe(frequency, buy_day))
    st.caption(f"Plan: {describe(frequency, buy_day).lower()}, through {route.label}. Exchange holidays are not "
               f"known; on a holiday, buy on the next trading day. Record each purchase on **My Gold** so the next "
               f"amounts add up to your budget.")

    # 2. What this route costs
    st.markdown("---")
    st.markdown("#### 💸 What your way of buying costs")
    others = {key: (costs if key == channel else default_costs(key, commodity)) for key in PLAN_CHANNELS}
    table = cost_comparison(monthly_budget, COMPARISON_YEARS, others, orders_per_month=ORDERS_PER_MONTH[frequency])
    mine, best = table.loc[channel], table.iloc[0]
    if table.index[0] == channel:
        st.success(f"Over {COMPARISON_YEARS} years your route loses about **{mine['total_pct']:.1f}%** "
                   f"({format_inr(mine['total_rupees'])}) to costs, the least of the routes compared.")
    else:
        saving = mine['total_rupees'] - best['total_rupees']
        st.warning(f"Over {COMPARISON_YEARS} years your route loses about **{mine['total_pct']:.1f}%** "
                   f"({format_inr(mine['total_rupees'])}) to costs. **{CHANNELS[table.index[0]].label}** would lose "
                   f"about {best['total_pct']:.1f}%, keeping **{format_inr(saving)}** more. See **Where to Buy**.")
    if channel == 'etf' and costs.brokerage_per_order > 0 and frequency != 'monthly':
        st.warning(f"⚠️ {format_inr(costs.brokerage_per_order)} brokerage on every order adds "
                   f"{costs.brokerage_per_order * ORDERS_PER_MONTH[frequency] / monthly_budget:.1%} to each month's "
                   f"cost. Buying once a month would cut it.")

    # 3. Price context (information only)
    st.markdown("---")
    st.markdown("#### 📈 Price context")
    st.markdown(f"{commodity.title()} is **{signal['price_level']}** compared with the last "
                f"{signal['analysis_days']} trading days (price score {signal['price_score']:.0f}/100; "
                f"{((price - signal['mean_price']) / signal['mean_price'] * 100):+.1f}% vs the average).")
    st.caption("This describes the past, not the future. Tested on 10-15 years of prices, investing more when the "
               "score was low changed the average cost by less than 0.1% compared with a plain SIP. The evidence "
               "is on **Does Timing Help?**")

    chart = engine.calculate_technical_indicators(df).tail(250)
    unit = route.unit
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=chart.index, y=chart['Close'], name='Price', mode='lines',
                             line=dict(color=COLOR_1, width=2), hovertemplate='₹%{y:,.2f}<extra>Price</extra>'))
    fig.add_trace(go.Scatter(x=chart.index, y=chart['MA_Long'], name=f'{config.MA_LONG}-day average', mode='lines',
                             line=dict(color=COLOR_2, width=2, dash='dash'),
                             hovertemplate='₹%{y:,.2f}<extra>' + f'{config.MA_LONG}-day avg</extra>'))
    fig.update_layout(height=320, yaxis_title=f"₹ per {unit}" + (" (pure metal)" if unit == 'gram' else ""),
                      hovermode='x unified', legend=dict(orientation='h', y=1.1), margin=dict(t=30))
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("🔎 How the price score is made"):
        parts, weights = signal['score_components'], config.SCORE_WEIGHTS
        st.dataframe(pd.DataFrame([
            {'Part': f"Price vs last {signal['analysis_days']} days (percentile)",
             'Score': parts['percentile'], 'Weight': weights['percentile']},
            {'Part': f"Price vs {config.MA_SHORT}/{config.MA_LONG}-day averages",
             'Score': parts['moving_average'], 'Weight': weights['moving_average']},
            {'Part': "RSI (momentum)", 'Score': parts['rsi'], 'Weight': weights['rsi']},
            {'Part': "Position in Bollinger Bands", 'Score': parts['bollinger'], 'Weight': weights['bollinger']},
        ]).assign(Contribution=lambda t: t['Score'] * t['Weight']).round(1),
            use_container_width=True, hide_index=True)
        st.caption("Each part runs from 0 (low compared with recent prices) to 100 (high). The score is the "
                   "weighted sum.")

    render_gold_silver_ratio()


def render_gold_silver_ratio():
    """Gold/silver ratio and where it sits in the last 10 years (information only)."""
    gold, silver = load_long_history('gold'), load_long_history('silver')
    if gold.empty or silver.empty:
        return
    ratio = (gold['Close'] / silver['Close']).dropna()
    ratio = ratio[ratio.index >= ratio.index[-1] - pd.DateOffset(years=RATIO_HISTORY_YEARS)]
    if len(ratio) < 250:
        return
    now = ratio.iloc[-1]
    below = (ratio.iloc[:-1] < now).mean() * 100
    with st.expander(f"⚖️ Gold/silver ratio: {now:.0f}"):
        st.markdown(
            f"One gram of gold costs as much as **{now:.0f} g of silver**. Over the last {RATIO_HISTORY_YEARS} "
            f"years the ratio was lower than today {below:.0f}% of the time "
            f"(range {ratio.min():.0f} to {ratio.max():.0f})."
        )
        st.caption("Information only. On 2010-2026 prices, moving more of a monthly budget into silver when the "
                   "ratio was high beat a 50/50 split for some start years and lost for others.")


# ---------------------------------------------------------------------------
# Page 2: Where to buy
# ---------------------------------------------------------------------------
def render_where_to_buy(commodity, channel, costs, monthly_budget, frequency, buy_day):
    st.subheader("💸 Where to Buy: what each way really costs")
    st.markdown(
        f"Putting **{format_inr(monthly_budget)} a month** into {commodity}, "
        f"{FREQUENCIES[frequency].lower()}, holding it and then selling it. Import duty is in the market price for "
        f"every route, so it is not a difference between them."
    )
    years = st.slider("Years before selling", min_value=1, max_value=20, value=COMPARISON_YEARS)

    costs_by_channel = {key: (costs if key == channel else default_costs(key, commodity)) for key in CHANNELS}
    table = cost_comparison(monthly_budget, years, costs_by_channel, orders_per_month=ORDERS_PER_MONTH[frequency])
    contributed = monthly_budget * 12 * years

    best, worst = table.index[0], table.index[-1]
    st.success(f"💡 Cheapest: **{CHANNELS[best].label}**, losing about {table.loc[best, 'total_pct']:.1f}% "
               f"({format_inr(table.loc[best, 'total_rupees'])}) of {format_inr(contributed)}. "
               f"**{CHANNELS[worst].label}** loses about {table.loc[worst, 'total_pct']:.1f}% "
               f"({format_inr(table.loc[worst, 'total_rupees'])}).")
    if channel != best:
        saving = table.loc[channel, 'total_rupees'] - table.loc[best, 'total_rupees']
        st.info(f"Your route ({CHANNELS[channel].label}) would lose {format_inr(table.loc[channel, 'total_rupees'])}; "
                f"switching to {CHANNELS[best].label} would keep about **{format_inr(saving)}** more.")

    display = pd.DataFrame({
        'Route': [CHANNELS[k].label + (" ← yours" if k == channel else "") for k in table.index],
        'When buying': table['entry_pct'].map(lambda x: f"{x:.2f}%"),
        'Per year held': table['yearly_pct'].map(lambda x: f"{x:.2f}%"),
        'When selling': table['exit_pct'].map(lambda x: f"{x:.2f}%"),
        f'Total over {years} yr': table['total_pct'].map(lambda x: f"{x:.2f}%"),
        'Total in ₹': table['total_rupees'].map(format_inr),
    })
    st.dataframe(display, use_container_width=True, hide_index=True)

    fig = go.Figure(go.Bar(
        y=[CHANNELS[k].label for k in table.index][::-1], x=table['total_rupees'][::-1], orientation='h',
        marker=dict(color=[COLOR_2 if k == channel else COLOR_1 for k in table.index][::-1], cornerradius=4),
        hovertemplate='%{y}: ₹%{x:,.0f}<extra></extra>'
    ))
    fig.update_layout(height=260, xaxis_title=f"Lost to costs over {years} years (₹)", showlegend=False,
                      margin=dict(t=10))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Orange: the route in your plan.")

    st.markdown("**About each route**")
    for key in table.index:
        st.markdown(f"- **{CHANNELS[key].label}:** {CHANNELS[key].note}")

    with st.expander("ℹ️ Assumptions and tax"):
        jewellery = costs_by_channel['jewellery']
        st.markdown(f"""
        - Rates for your route come from **Costs & duty** in the sidebar; the others use typical defaults that
          vary by seller. Jewellery assumes a {jewellery.making_charge:.0%} making charge with
          {jewellery.making_gst:.0%} GST on it.
        - Money paid in each month is held for half the period on average, so yearly expense ratios apply for
          that long.
        - **Tax on selling is not included** because, after the holding periods, it is the same for every route:
          long-term gains are taxed at {config.LONG_TERM_TAX_RATE:.1%} plus cess. ETFs count as long-term after
          12 months; the other routes after 24 months. Earlier sales are taxed at your income-tax slab rate.
        - Sovereign Gold Bonds are not included: no new ones have been issued since 2024, and their tax rules
          changed from 2026-27.
        """)


# ---------------------------------------------------------------------------
# Page 3: My Gold
# ---------------------------------------------------------------------------
def render_my_gold(tracker, store, status, commodity, channel, costs, monthly_budget, frequency, buy_day):
    st.subheader("📦 My Gold: everything you own, at what it would fetch")
    if tracker.owner == LOCAL_OWNER:
        st.caption(f"🗄️ Single-user mode, saved in {describe_url(store.url)}. Anyone who can open this app sees "
                   f"this portfolio; set up sign-in (see README) before sharing it.")

    today = india_today()

    def costs_for(metal, ch):
        return costs if (metal, ch) == (commodity, channel) else default_costs(ch, metal)

    def value_lots(records, metal, ch):
        if ch not in CHANNELS:
            return None
        route_costs = costs_for(metal, ch)
        prices = channel_prices(metal, ch, route_costs.import_duty, long=True)
        return lot_values(records, ch, route_costs, prices['Close']) if not prices.empty else None

    lots = tracker.lots(value_lots)
    slab = st.selectbox("Your income-tax slab (for gains on holdings sold within the long-term period)", SLAB_RATES,
                        index=SLAB_RATES.index(config.DEFAULT_SLAB_RATE), format_func=lambda r: f"{r:.0%}")
    valued = lots.dropna(subset=['value'])
    tax = tax_if_sold(valued, today, slab)
    invested, value = float(lots['cost'].sum()), float(valued['value'].sum())
    flows = [(d, -c) for d, c in zip(valued['date'], valued['cost'])] + [(today, tax['take_home'])]
    annual = xirr(flows) if len(valued) else None

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Total paid", format_inr(invested))
    c2.metric("Value if sold today", format_inr(value),
              help="Market price minus the resale discount; making charges and GST are not returned")
    c3.metric("Tax if sold today", format_inr(tax['tax']), help="Estimate; see the note below the table")
    c4.metric("You would take home", format_inr(tax['take_home']),
              delta=f"{(tax['take_home'] - invested) / invested:+.1%}" if invested > 0 else None)
    c5.metric("XIRR after tax", f"{annual:+.1%}" if annual is not None else "n/a",
              help="Yearly return after the estimated tax, accounting for when each purchase was made. "
                   "Shown once purchases span a month.")

    holdings = tracker.get_holdings(value_lots)
    if not holdings.empty:
        timing = []
        for metal, ch in zip(holdings['commodity'], holdings['channel']):
            records = tracker.history[(tracker.history['commodity'] == metal) & (tracker.history['channel'] == ch)]
            prices = channel_prices(metal, ch, costs_for(metal, ch).import_duty, long=True) if ch in CHANNELS \
                else pd.DataFrame()
            result = timing_vs_even_sip(records, prices['Close'], today) if not prices.empty else None
            timing.append(result['edge_pct'] if result else np.nan)
        table = pd.DataFrame({
            'Metal': holdings['commodity'].str.title(),
            'How bought': holdings['channel'].map(lambda k: CHANNELS[k].short if k in CHANNELS else k),
            'Purchases': holdings['investments'],
            'Paid': holdings['invested'].map(format_inr),
            'Holding': [format_quantity(q, ch if ch in CHANNELS else 'physical')
                        for q, ch in zip(holdings['quantity'], holdings['channel'])],
            'Value if sold': holdings['value'].map(format_inr),
            'Gain': holdings['roi_percent'].map(lambda x: f"{x:+.2f}%" if pd.notna(x) else "n/a"),
            'Your days vs even': [f"{x:+.2f}%" if pd.notna(x) else "n/a" for x in timing],
        })
        st.dataframe(table, use_container_width=True, hide_index=True)
        st.caption(
            "Coins, bars, digital metal and jewellery start below zero: GST, premiums and making charges are paid "
            "upfront and not returned. Mutual fund values are estimated from the ETF's price change since each "
            "purchase. **Tax** is an estimate: long-term gains (after 12 months for ETFs, 24 months otherwise) at "
            f"{config.LONG_TERM_TAX_RATE:.1%}, earlier gains at your slab rate, plus {config.TAX_CESS:.0%} cess. "
            "**Your days vs even** compares the market price on your buying days with spreading the same money "
            "evenly over the same months."
        )

    st.markdown("---")
    st.subheader("📅 Purchases")
    if not tracker.history.empty:
        history_df = tracker.history.copy()
        for idx in range(len(history_df)):
            col_del, col_data = st.columns([0.5, 9.5])
            with col_del:
                if st.button("❌", key=f"del_{idx}", help="Delete this purchase"):
                    if tracker.delete_investment(idx):
                        st.rerun()
            with col_data:
                row = history_df.iloc[idx]
                ch = row['channel'] if row['channel'] in CHANNELS else 'physical'
                karat = f" {karat_of(row['purity'])}K" if ch == 'jewellery' else ""
                st.markdown(
                    f"**{pd.to_datetime(row['date']):%Y-%m-%d}** | {row['commodity'].title()}{karat} | "
                    f"{CHANNELS[ch].short} | Paid {format_inr(row['amount_invested'])} for "
                    f"{format_quantity(row['units_bought'], ch)} (₹{row['price']:,.2f} per {CHANNELS[ch].unit})"
                )
    else:
        st.info("Nothing recorded yet. Add your purchases below, including gold you already own, such as jewellery.")

    with st.expander("📁 Import / export"):
        st.download_button("⬇️ Download as CSV", tracker.export_csv(), file_name="my_gold.csv",
                           mime="text/csv", disabled=tracker.history.empty)
        uploaded = st.file_uploader("Add purchases from a CSV file", type="csv",
                                    help="A file downloaded here, or the old data/investment_history.csv")
        if uploaded is not None and st.button("Import purchases"):
            try:
                added = tracker.import_csv(uploaded)
                st.success(f"✅ Imported {added} purchase{'s' if added != 1 else ''}.")
                st.rerun()
            except Exception as e:
                st.error(f"❌ Could not import that file: {e}")

    st.markdown("---")
    st.subheader("➕ Record a purchase")
    st.caption("Enter what you actually paid, including GST, premium, making charges, stamp duty and brokerage, "
               "and what you received. The defaults are your plan's next purchase.")
    bought = status['purchase']
    channel_keys = list(CHANNELS)
    with st.form("new_investment", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            inv_commodity = st.selectbox("Metal", ["gold", "silver"], index=["gold", "silver"].index(commodity),
                                         format_func=str.title, key="inv_commodity")
            inv_channel = st.selectbox("How you bought", channel_keys, index=channel_keys.index(channel),
                                       format_func=lambda k: CHANNELS[k].label, key="inv_channel")
        with col2:
            inv_amount = st.number_input("Amount paid (₹)", min_value=1.0,
                                         value=float(round(bought['spend'], 2)) if bought['spend'] > 0 else 1000.0,
                                         step=100.0, key="inv_amount")
            inv_date = st.date_input("Date", value=today.date(), max_value=today.date(), key="inv_date")
        with col3:
            inv_quantity = st.number_input("Grams or units received", min_value=0.0001,
                                           value=float(bought['quantity']) if bought['quantity'] > 0 else 1.0,
                                           step=0.01, format="%.4f", key="inv_quantity")
            inv_karat = st.selectbox("Purity (jewellery)", list(config.KARAT_PURITY), index=1,
                                     format_func=lambda k: f"{k}K", key="inv_karat",
                                     help="Used only for jewellery; coins, bars and digital metal count as 24K.")

        if st.form_submit_button("💾 Record purchase", use_container_width=True):
            tracker.add_investment(
                commodity=inv_commodity,
                price=inv_amount / inv_quantity,
                amount_invested=inv_amount,
                price_score=status['signal']['price_score'] if inv_commodity == commodity else None,
                channel=inv_channel,
                units=inv_quantity,
                date=pd.Timestamp(inv_date),
                purity=config.KARAT_PURITY[inv_karat] if inv_channel == 'jewellery' else 1.0,
            )
            st.success(f"✅ Recorded {format_inr(inv_amount)} for {format_quantity(inv_quantity, inv_channel)} "
                       f"of {inv_commodity}")
            st.rerun()


# ---------------------------------------------------------------------------
# Page 4: Does timing help?
# ---------------------------------------------------------------------------
def render_timing(commodity, channel, costs, monthly_budget, frequency, buy_day):
    st.subheader("🔬 Does timing purchases help?")
    st.markdown(
        "Many apps claim to tell you the best day to buy. This page replays past months to check. Every "
        "strategy invests the same budget each month; only the **day** the money goes in differs:\n"
        "- **Daily SIP:** the same amount every trading day.\n"
        "- **Once a month:** everything on the first trading day.\n"
        "- **Smart:** more on days the price score was low, less when it was high."
    )
    c1, c2, c3 = st.columns(3)
    with c1:
        years = st.slider("Years of history", min_value=1, max_value=config.BACKTEST_MAX_YEARS,
                          value=config.BACKTEST_DEFAULT_YEARS)
    with c2:
        analysis_days = st.slider("Price score window (trading days)", min_value=30, max_value=250,
                                  value=config.DEFAULT_ANALYSIS_DAYS)
    with c3:
        source = st.radio("Prices", ['comex', 'etf'], horizontal=True,
                          format_func=lambda s: "COMEX in ₹ (before duty)" if s == 'comex' else "NSE ETF")

    with st.spinner("Replaying past months..."):
        result = cached_backtest(commodity, source, years, float(monthly_budget), analysis_days)
    if result is None:
        st.error("❌ Not enough price history.")
        return

    st.caption(f"{result['n_months']} complete months, {result['start']:%b %Y} to {result['end']:%b %Y} · "
               f"{format_inr(monthly_budget)} per month · {commodity}")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Smart vs Daily SIP", f"{result['smart_edge_pct']:+.2f}%",
              help="Positive = paid less per gram on average")
    c2.metric("Once a month vs Daily SIP", f"{result['month_start_edge_pct']:+.2f}%")
    c3.metric("Perfect foresight (impossible)", f"{result['perfect_foresight_pct']:+.2f}%",
              help="All money on each month's cheapest day: the most any timing could ever gain")
    c4.metric("Worst possible timing", f"{result['worst_timing_pct']:+.2f}%",
              help="All money on each month's dearest day")

    low, high = result['smart_monthly_edge_low_pct'], result['smart_monthly_edge_high_pct']
    if low > 0:
        verdict = (f"Smart paid {result['smart_edge_pct']:.2f}% less than a daily SIP, and the 95% range for an "
                   f"average month ({low:+.2f}% to {high:+.2f}%) is above zero: a real but very small gain.")
    elif high < 0:
        verdict = (f"Smart paid {abs(result['smart_edge_pct']):.2f}% more than a daily SIP; the 95% range "
                   f"({low:+.2f}% to {high:+.2f}%) is below zero.")
    else:
        verdict = (f"Smart's difference from a daily SIP ({result['smart_edge_pct']:+.2f}%) is within what luck "
                   f"gives: the 95% range for an average month is {low:+.2f}% to {high:+.2f}%.")
    early = result['month_start_edge_pct']
    early_note = (f" Once a month did {'better' if early > 0 else 'worse'} ({early:+.2f}%) because prices mostly "
                  f"{'rose' if early > 0 else 'fell'} over these years, so money that went in earlier bought "
                  f"{'more' if early > 0 else 'less'}; in a {'falling' if early > 0 else 'rising'} period it would "
                  f"do the opposite." if abs(early) >= 0.1 else "")
    st.info(f"**What this shows:** even knowing the future, timing within a month could gain at most about "
            f"{result['perfect_foresight_pct']:.1f}%. {verdict}{early_note} The choice of how you buy (see "
            f"**Where to Buy**) matters several times more.")

    summary = result['summary']
    st.dataframe(pd.DataFrame({
        'Average cost': summary['avg_cost'].map(lambda x: f"₹{x:,.2f}"),
        'Quantity': summary['grams'].round(3),
        'Value now': summary['final_value'].map(format_inr),
        'Return': summary['return_pct'].map(lambda x: f"{x:+.1f}%"),
        'Cost vs Daily SIP': summary['avg_cost_edge_pct'].map(lambda x: f"{x:+.2f}%"),
    }, index=summary.index), use_container_width=True)

    months = result['months']
    edges = months[f'{SMART} edge %']
    fig = go.Figure(go.Bar(
        x=months.index, y=edges,
        marker=dict(color=[COLOR_CHEAPER if v >= 0 else COLOR_DEARER for v in edges], cornerradius=4),
        hovertemplate='%{x}: %{y:+.2f}%<extra></extra>'
    ))
    fig.add_hline(y=0, line_color='gray', line_width=1)
    fig.update_layout(height=300, yaxis_title="Smart: % cheaper than Daily SIP", yaxis_ticksuffix='%',
                      showlegend=False, bargap=0.2, margin=dict(t=10))
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Each bar is one month. Blue: Smart paid less than a daily SIP; red: it paid more.")

    check = cached_forecast_check(commodity)
    if check:
        st.markdown("---")
        st.markdown("**Can a price forecast help instead?**")
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Forecast error, {check['horizon']} days ahead", f"{check['forecast_error_pct']:.2f}%")
        c2.metric("Error if you assume no change", f"{check['naive_error_pct']:.2f}%")
        c3.metric("Direction right", f"{check['direction_hit_pct']:.0f}% of the time")
        st.caption(f"A trend-and-average forecast, replayed {check['n_tests']} times over the last two years. "
                   + ("It was closer than assuming no change." if check['beats_naive'] else
                      "It did worse than simply assuming the price stays the same, and called the direction "
                      "about as often as a coin toss."))

    with st.expander("ℹ️ How this test works"):
        st.markdown("""
        - Smart decides each day from the previous day's close; every purchase is at the day's close.
        - Only complete calendar months are used, so the current month is left out.
        - Market prices only: GST, premiums and charges are the same for every strategy, so they are left out.
          COMEX prices use each day's USD/INR rate.
        - "95% range" is the average monthly difference ± 1.96 standard errors across months.
        """)


if __name__ == "__main__":
    main()
