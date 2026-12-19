"""
AI Investment Tool - Streamlit Dashboard (Indian Investor Edition)
Smart commodity investment with daily allocation - Prices in INR
"""
import logging

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
from advisor import india_today, todays_suggestion
from ai_analysis import AIAnalysisEngine
from backtest import FIXED, RESERVE, SMART, run_backtest
from channels import (CHANNELS, BuyingCosts, buy_price, cost_comparison, default_costs,
                      market_prices, purchase, sell_price)
from data_fetcher import CommodityDataFetcher
from investment_tracker import InvestmentTracker
from portfolio_analysis import timing_vs_even_sip, xirr
from smart_allocator import SmartAllocator
from storage import LOCAL_OWNER, PortfolioStore, database_url, describe_url

logging.basicConfig(level=logging.INFO)

# Chart colours (validated categorical slots and diverging pair)
COLOR_SMART = '#257de0'  # blue
COLOR_FIXED = '#f47230'  # orange
COLOR_RESERVE = '#00b894'  # aqua
COLOR_CHEAPER = '#257de0'  # blue: Smart bought cheaper than Fixed SIP
COLOR_DEARER = '#ec4647'  # red: Smart bought dearer than Fixed SIP
COLOR_BAND = 'rgba(37, 125, 224, 0.15)'
STRATEGY_COLORS = {FIXED: COLOR_FIXED, SMART: COLOR_SMART, RESERVE: COLOR_RESERVE}

FORECAST_CHECK_HORIZON = 10  # Trading days ahead used to check the forecast
RATIO_HISTORY_YEARS = 10  # Years used to judge the gold/silver ratio

PAGES = ["📊 Current Analysis", "📅 Rest-of-Month Plan", "📈 Portfolio Tracker", "🔬 Backtest", "💸 Where to Buy"]
PAGE_TITLES = [
    "📊 Current Market Analysis",
    "📅 Rest-of-Month Investment Plan",
    "📈 Investment Portfolio & History",
    "🔬 Backtest: Smart vs Fixed Daily Investing",
    "💸 Where to Buy: What Each Route Costs",
]

# Page configuration
st.set_page_config(
    page_title="AI Commodity Investment Tool - India",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 1rem;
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
@st.cache_data(ttl=300, show_spinner=False)  # 5 minutes: fresh prices for today's decision
def load_price_history(commodity):
    """Last two years of COMEX prices in INR per gram (before import duty)."""
    return CommodityDataFetcher().get_commodity_data(commodity, config.ANALYSIS_HISTORY_DAYS)


@st.cache_data(ttl=300, show_spinner=False)
def load_etf_history(commodity):
    """Last two years of NSE ETF prices in INR per unit."""
    return CommodityDataFetcher().get_etf_data(commodity, config.ANALYSIS_HISTORY_DAYS)


@st.cache_data(ttl=12 * 3600, show_spinner=False)  # Long history changes slowly
def load_long_history(commodity):
    """Up to BACKTEST_MAX_YEARS of COMEX prices plus warm-up."""
    return CommodityDataFetcher().get_commodity_data(commodity, _long_days())


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def load_long_etf_history(commodity):
    """Up to BACKTEST_MAX_YEARS of NSE ETF prices plus warm-up."""
    return CommodityDataFetcher().get_etf_data(commodity, _long_days())


def _long_days():
    return int(config.BACKTEST_MAX_YEARS * 365.25) + 400


def channel_prices(commodity, channel, import_duty, long=False):
    """Market prices for how the user buys: ETF per unit, or COMEX + import duty per gram."""
    if channel == 'etf':
        return (load_long_etf_history if long else load_etf_history)(commodity)
    base = (load_long_history if long else load_price_history)(commodity)
    return market_prices(base, channel, BuyingCosts(import_duty=import_duty))


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def cached_backtest(commodity, channel, import_duty, years, monthly_budget, lookback_days):
    """Run the backtest for the last ``years`` years of history."""
    df = channel_prices(commodity, channel, import_duty, long=True)
    if df.empty:
        return None
    scores = AIAnalysisEngine().price_score_series(df, lookback_days)
    start = df.index[-1] - pd.DateOffset(years=years)
    return run_backtest(df['Close'], scores, monthly_budget, start=start)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_forecast_check(commodity, channel):
    """How the price forecast has done against 'the price stays the same'."""
    df = load_etf_history(commodity) if channel == 'etf' else load_price_history(commodity)
    if df.empty:
        return None
    return AIAnalysisEngine().evaluate_forecast(df, horizon=FORECAST_CHECK_HORIZON)


@st.cache_resource(show_spinner=False)
def get_store(url):
    """One database connection pool per URL, shared across reruns."""
    return PortfolioStore(url)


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
    Whose portfolio to show: the signed-in user's email when login is set up,
    otherwise the single local portfolio. Shows a sign-in page and stops when
    login is set up but nobody is signed in.
    """
    if not login_configured():
        return LOCAL_OWNER
    if not st.user.is_logged_in:
        st.markdown('<p class="main-header">💰 AI Commodity Investment Tool (India)</p>', unsafe_allow_html=True)
        st.info("🔒 Sign in to see your own plan and portfolio. Each account only sees its own records.")
        st.button("Sign in with Google", on_click=st.login, type="primary")
        st.stop()
    return st.user.email


def format_inr(amount):
    """Format amount in Indian Rupee with proper notation"""
    if amount >= 10000000:  # 1 Crore+
        return f"₹{amount/10000000:.2f} Cr"
    elif amount >= 100000:  # 1 Lakh+
        return f"₹{amount/100000:.2f} L"
    else:
        return f"₹{amount:,.2f}"


def format_quantity(quantity, channel):
    """'0.0567 g' or '5 units'."""
    if CHANNELS[channel].whole_units:
        n = int(round(quantity))
        return f"{n} unit{'s' if n != 1 else ''}"
    return f"{quantity:.4f} g"


def cost_inputs(channel, commodity):
    """Sidebar inputs for the selected channel's costs; returns BuyingCosts."""
    defaults = default_costs(channel, commodity)
    prefix = f"{channel}_{commodity}"
    if channel == 'etf':
        brokerage = st.number_input("Brokerage per order (₹)", min_value=0.0, value=defaults.brokerage_per_order,
                                    step=5.0, key=f"{prefix}_brokerage",
                                    help="Many discount brokers charge nothing for delivery buys; others charge ₹20.")
        stamp = st.number_input("Stamp duty (%)", min_value=0.0, value=defaults.stamp_duty * 100,
                                step=0.005, format="%.3f", key=f"{prefix}_stamp")
        expense = st.number_input("Fund expense ratio (% per year)", min_value=0.0,
                                  value=defaults.expense_ratio * 100, step=0.05, key=f"{prefix}_expense")
        return BuyingCosts(brokerage_per_order=brokerage, stamp_duty=stamp / 100, expense_ratio=expense / 100)

    duty = st.number_input("Import duty (%)", min_value=0.0, value=defaults.import_duty * 100, step=0.5,
                           key=f"{prefix}_duty",
                           help="About 15% since 13 May 2026 (6% before). Check the current rate.")
    gst = st.number_input("GST (%)", min_value=0.0, value=defaults.gst * 100, step=0.5, key=f"{prefix}_gst")
    premium = st.number_input("Seller's premium over market (%)", min_value=0.0,
                              value=defaults.buy_premium * 100, step=0.5, key=f"{prefix}_premium",
                              help="Making charge or platform spread on top of the market price.")
    discount = st.number_input("Resale discount (%)", min_value=0.0, max_value=100.0,
                               value=defaults.sell_discount * 100, step=0.5, key=f"{prefix}_discount",
                               help="How far below the market price a buy-back pays.")
    return BuyingCosts(import_duty=duty / 100, gst=gst / 100, buy_premium=premium / 100,
                       sell_discount=discount / 100)


def main():
    """Main application"""

    if 'active_tab' not in st.session_state:
        st.session_state.active_tab = 0

    owner = current_owner()
    store = get_store(database_url(read_secret('DATABASE_URL')))
    if owner == LOCAL_OWNER and store.migrate_legacy_csv(config.INVESTMENT_HISTORY_FILE):
        st.toast("Imported your earlier investment history into the database.")

    st.markdown('<p class="main-header">💰 AI Commodity Investment Tool (India)</p>', unsafe_allow_html=True)
    st.markdown("### Smart Daily Investment Allocation for Gold & Silver - Prices in INR")
    st.markdown("---")

    with st.sidebar:
        selected_tab = st.radio(
            "Page",
            list(range(len(PAGES))),
            format_func=lambda x: PAGES[x],
            key='tab_nav',
            index=st.session_state.active_tab,
            label_visibility="collapsed"
        )
        st.session_state.active_tab = selected_tab

        if owner != LOCAL_OWNER:
            st.caption(f"Signed in as **{owner}**")
            st.button("Sign out", on_click=st.logout)

        st.markdown("---")

        monthly_budget = st.number_input(
            "Monthly Investment Budget (₹)",
            min_value=100,
            max_value=10000000,
            value=config.DEFAULT_MONTHLY_BUDGET,
            step=100,
            help="Total amount you want to invest per month (in INR)"
        )

        commodity = st.selectbox("Select Commodity", ["gold", "silver"], help="Choose which commodity to analyze")

        channel_keys = list(CHANNELS)
        channel = st.selectbox(
            "How You Buy",
            channel_keys,
            index=channel_keys.index(config.DEFAULT_CHANNEL),
            format_func=lambda k: CHANNELS[k].label,
            help="Sets the prices and costs used everywhere in the app"
        )

        with st.expander(f"💸 Costs & duty ({CHANNELS[channel].short})"):
            costs = cost_inputs(channel, commodity)

        analysis_days = st.slider(
            "Analysis Period (days)",
            min_value=30,
            max_value=365,
            value=config.DEFAULT_ANALYSIS_DAYS,
            help="How many past trading days today's price is compared against"
        )

        st.markdown("---")

        with st.expander("📊 How It Works"):
            st.markdown(f"""
            **Smart daily investing:**

            1. Each day gets a **price score** from 0 (cheap) to 100 (expensive),
               built from where the price sits among recent prices, the
               moving averages ({config.MA_SHORT}- and {config.MA_LONG}-day), RSI and Bollinger Bands.
            2. **Base amount** = budget left this month ÷ trading days left.
            3. **Today's amount** = base amount × a multiplier from
               {config.MAX_DAILY_INVESTMENT_RATIO:g}× (score 0) down to {config.MIN_DAILY_INVESTMENT_RATIO:g}× (score 100).
            4. Spending more today lowers the base for the rest of the month,
               so the **monthly budget is always used up**; whatever is left
               goes in on the last trading day.
            5. Prices and costs follow **How You Buy**: ETF units at NSE prices,
               or grams at the Indian market price (COMEX + import duty) plus GST
               and the seller's premium.
            """)

        st.markdown("---")
        if st.button("🔄 Refresh Data", use_container_width=True):
            load_price_history.clear()
            load_etf_history.clear()
            cached_forecast_check.clear()

    data_note = st.sidebar.empty()

    engine = AIAnalysisEngine()
    allocator = SmartAllocator(monthly_budget)
    tracker = InvestmentTracker(store, owner)

    with st.spinner(f"Loading {commodity.upper()} data..."):
        df = channel_prices(commodity, channel, costs.import_duty)

    if df.empty:
        source = config.ETF_SYMBOLS[commodity] if channel == 'etf' else f"{commodity} (COMEX)"
        st.error(f"❌ Could not load {source} prices. Please check your internet connection.")
        return

    # Today's amount follows the daily rule, using what has been recorded this month
    suggestion = todays_suggestion(df, channel, costs, monthly_budget, analysis_days,
                                   spent_this_month=tracker.spent_in_month(india_today()), engine=engine)
    signal = suggestion['signal']
    allocation_summary = suggestion['allocation']
    todays_buy = suggestion['purchase']
    spent_this_month = suggestion['spent_this_month']
    remaining_budget = suggestion['remaining_budget']
    days_left = suggestion['days_left']

    price_date = signal['price_date'].strftime('%d %b %Y')
    fx_line = f"💱 USD/INR: ₹{df['USDINR'].iloc[-1]:.2f}\n\n" if 'USDINR' in df.columns else ""
    data_note.info(f"{fx_line}🕒 Prices as of {price_date}")

    st.subheader(PAGE_TITLES[selected_tab])
    st.markdown("---")

    context = dict(commodity=commodity, channel=channel, costs=costs, monthly_budget=monthly_budget,
                   analysis_days=analysis_days)
    if selected_tab == 0:
        render_current_analysis(df, signal, allocation_summary, todays_buy, engine, spent_this_month,
                                remaining_budget, days_left, **context)
    elif selected_tab == 1:
        render_month_plan(df, signal, engine, allocator, remaining_budget, **context)
    elif selected_tab == 2:
        render_portfolio(tracker, signal, todays_buy, store=store, **context)
    elif selected_tab == 3:
        render_backtest(**context)
    elif selected_tab == 4:
        render_where_to_buy(**context)

    st.markdown("---")
    st.markdown("""
    <div style='text-align: center; color: gray; padding: 1rem;'>
        <p>💡 <b>Disclaimer:</b> This tool is for educational purposes. Commodity investments carry risks.
        Always do your own research and consult with financial advisors.</p>
        <p>Data provided by Yahoo Finance API | Prices update every 5 minutes</p>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Page 1: Current analysis
# ---------------------------------------------------------------------------
def render_current_analysis(df, signal, allocation_summary, todays_buy, engine, spent_this_month,
                            remaining_budget, days_left, commodity, channel, costs, monthly_budget,
                            analysis_days):
    unit = CHANNELS[channel].unit
    price = signal['current_price']
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            f"Market Price (per {unit})",
            f"₹{price:,.2f}",
            delta=f"{((price - signal['mean_price']) / signal['mean_price'] * 100):.1f}% vs {signal['analysis_days']}d avg",
            help=("NSE price of one ETF unit" if channel == 'etf'
                  else f"COMEX price in rupees plus {costs.import_duty:.1%} import duty, before GST")
        )

    with col2:
        price_score_color = "🟢" if signal['price_score'] < 40 else "🟡" if signal['price_score'] < 60 else "🔴"
        st.metric(
            "Price Score",
            f"{price_score_color} {signal['price_score']:.1f}/100",
            help="0 = very low price (buy more), 100 = very high price (buy less)"
        )

    with col3:
        st.metric(
            "Invest Today",
            format_inr(allocation_summary['daily_amount']),
            delta=f"{(allocation_summary['multiplier'] - 1) * 100:+.0f}% vs base amount",
            delta_color="off",
            help=f"{allocation_summary['multiplier']:.2f}× the base amount (budget left ÷ trading days left)"
        )

    with col4:
        trend_emoji = "📈" if signal['trend'] == 'up' else "📉" if signal['trend'] == 'down' else "➡️"
        st.metric(
            "5-Day Trend (experimental)",
            f"{trend_emoji} {signal['trend'].upper()}",
            help="A small machine-learning guess of the direction over the next 5 trading days. "
                 "It is not used for the investment amount."
        )

    if remaining_budget <= 0:
        st.info(f"✅ This month's budget of {format_inr(monthly_budget)} is fully invested "
                f"({format_inr(spent_this_month)} recorded in the Portfolio Tracker).")
    else:
        render_todays_purchase(todays_buy, allocation_summary, price, channel, costs, commodity)
        st.caption(
            f"Budget left this month: **{format_inr(remaining_budget)}** of {format_inr(monthly_budget)} "
            f"({format_inr(spent_this_month)} recorded in the Portfolio Tracker), over the **{days_left}** "
            f"trading day{'s' if days_left != 1 else ''} left this month. "
            f"Base amount: {format_inr(allocation_summary['base_amount'])} per day. "
            f"Exchange holidays are not counted."
        )

    st.markdown("---")

    rec_text = signal['recommendation']
    if 'STRONG BUY' in rec_text:
        st.success(f"### ✅ {rec_text}")
    elif 'BUY' in rec_text:
        st.success(f"### 💚 {rec_text}")
    elif 'HOLD' in rec_text:
        st.warning(f"### ⚠️ {rec_text}")
    else:
        st.error(f"### ⛔ {rec_text}")

    st.markdown(f"**Rationale:** {allocation_summary['rationale']}")

    with st.expander("🔎 Why this score?"):
        parts = signal['score_components']
        weights = config.SCORE_WEIGHTS
        st.dataframe(pd.DataFrame([
            {'Part': f"Price vs last {signal['analysis_days']} days (percentile)",
             'Score': parts['percentile'], 'Weight': weights['percentile']},
            {'Part': f"Price vs {config.MA_SHORT}/{config.MA_LONG}-day averages",
             'Score': parts['moving_average'], 'Weight': weights['moving_average']},
            {'Part': "RSI (momentum)", 'Score': parts['rsi'], 'Weight': weights['rsi']},
            {'Part': "Position in Bollinger Bands", 'Score': parts['bollinger'], 'Weight': weights['bollinger']},
        ]).assign(Contribution=lambda t: t['Score'] * t['Weight']).round(1),
            use_container_width=True, hide_index=True)
        st.caption("Each part runs from 0 (cheap) to 100 (expensive). The price score is the weighted sum.")

    render_gold_silver_ratio()

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        chart_days = max(signal['analysis_days'], 90)
        st.subheader(f"📉 Price Chart ({chart_days} trading days)")

        indicators = engine.calculate_technical_indicators(df).tail(chart_days)

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=indicators.index, y=indicators['Close'], name='Price', mode='lines',
            line=dict(color=COLOR_SMART, width=2),
            hovertemplate='₹%{y:,.2f}<extra>Price</extra>'
        ))
        fig.add_trace(go.Scatter(
            x=indicators.index, y=indicators['MA_Short'], name=f'{config.MA_SHORT}-day average', mode='lines',
            line=dict(color=COLOR_FIXED, width=2, dash='dash'),
            hovertemplate='₹%{y:,.2f}<extra>' + f'{config.MA_SHORT}-day avg</extra>'
        ))
        fig.add_trace(go.Scatter(
            x=indicators.index, y=indicators['MA_Long'], name=f'{config.MA_LONG}-day average', mode='lines',
            line=dict(color=COLOR_RESERVE, width=2, dash='dot'),
            hovertemplate='₹%{y:,.2f}<extra>' + f'{config.MA_LONG}-day avg</extra>'
        ))
        fig.update_layout(
            height=400,
            yaxis_title=f"{commodity.title()} price (₹ per {unit})",
            hovermode='x unified',
            legend=dict(orientation='h', y=1.08),
        )
        st.plotly_chart(fig, use_container_width=True)

    with col2:
        st.subheader("📊 Technical Indicators")

        rsi = signal['rsi']
        if rsi is not None and np.isfinite(rsi):
            fig_rsi = go.Figure(go.Indicator(
                mode="gauge+number",
                value=rsi,
                title={'text': "RSI (Relative Strength Index)"},
                gauge={
                    'axis': {'range': [0, 100]},
                    'bar': {'color': "darkblue"},
                    'steps': [
                        {'range': [0, 30], 'color': "lightgreen"},
                        {'range': [30, 70], 'color': "lightyellow"},
                        {'range': [70, 100], 'color': "lightcoral"}
                    ],
                }
            ))
            fig_rsi.update_layout(height=250)
            st.plotly_chart(fig_rsi, use_container_width=True)

            if rsi < 30:
                st.success("🟢 RSI < 30: Oversold - Good buying opportunity!")
            elif rsi > 70:
                st.error("🔴 RSI > 70: Overbought - Prices may be too high")
            else:
                st.info("🟡 RSI neutral range")

        st.markdown(f"**{signal['analysis_days']}-Day Price Range:**")
        st.write(f"📉 Min: ₹{signal['min_price']:,.2f}")
        st.write(f"📊 Mean: ₹{signal['mean_price']:,.2f}")
        st.write(f"📈 Max: ₹{signal['max_price']:,.2f}")
        st.write(f"💰 Current: ₹{signal['current_price']:,.2f}")

        price_range = signal['max_price'] - signal['min_price']
        if price_range > 0:
            price_position = ((signal['current_price'] - signal['min_price']) / price_range) * 100
            st.progress(min(max(price_position / 100, 0.0), 1.0))
            st.write(f"Current price is at {price_position:.1f}% of the {signal['analysis_days']}-day range")


def render_todays_purchase(todays_buy, allocation_summary, price, channel, costs, commodity):
    """One line saying exactly what to buy today and what it costs."""
    amount = allocation_summary['daily_amount']
    if channel == 'etf':
        symbol = config.ETF_SYMBOLS[commodity].replace('.NS', '')
        per_unit = buy_price(price, channel, costs) + costs.brokerage_per_order
        if todays_buy['quantity'] < 1:
            st.info(f"🛒 **Today: skip.** {format_inr(amount)} is less than one {symbol} unit "
                    f"(about {format_inr(per_unit)} with charges). The money stays in this month's budget.")
            return
        st.success(
            f"🛒 **Today: buy {format_quantity(todays_buy['quantity'], channel)} of {symbol} for "
            f"{format_inr(todays_buy['spend'])}** ({format_inr(todays_buy['charges'])} in stamp duty and brokerage). "
            f"{format_inr(todays_buy['leftover'])} not spent stays in this month's budget."
        )
        if costs.brokerage_per_order > 0 and costs.brokerage_per_order / max(todays_buy['spend'], 1) > 0.01:
            st.warning(
                f"⚠️ Brokerage of {format_inr(costs.brokerage_per_order)} is "
                f"{costs.brokerage_per_order / todays_buy['spend']:.1%} of today's purchase. Buying daily with "
                f"this broker is expensive; see **Where to Buy**."
            )
        return

    paid_per_gram = buy_price(price, channel, costs)
    st.success(
        f"🛒 **Today: {format_inr(todays_buy['spend'])} buys {format_quantity(todays_buy['quantity'], channel)}** "
        f"at {format_inr(paid_per_gram)}/g including {costs.gst:.0%} GST and a {costs.buy_premium:.1%} premium "
        f"({format_inr(todays_buy['charges'])} of it is GST and premium). Selling back would fetch about "
        f"{format_inr(sell_price(price, channel, costs))}/g."
    )


def render_gold_silver_ratio():
    """Gold/silver ratio and where it sits in the last 10 years (information only)."""
    gold = load_long_history('gold')
    silver = load_long_history('silver')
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
            f"(range {ratio.min():.0f} to {ratio.max():.0f}). A high ratio means silver is cheap compared with gold."
        )
        st.caption(
            "Information only. Tested on 2010–2026 prices, moving more of the monthly budget into silver when "
            "the ratio was high beat a 50/50 split for some start years and lost for others, so the app does "
            "not use it to split your budget."
        )


# ---------------------------------------------------------------------------
# Page 2: Rest-of-month plan
# ---------------------------------------------------------------------------
def render_month_plan(df, signal, engine, allocator, remaining_budget, commodity, channel, costs,
                      monthly_budget, analysis_days):
    unit = CHANNELS[channel].unit
    today = india_today()
    plan_dates = pd.bdate_range(today, today + pd.offsets.MonthEnd(0))
    plan_budget = remaining_budget
    if len(plan_dates) == 0:
        # No trading days left this month: plan next month instead
        next_start = today + pd.offsets.MonthBegin(1)
        plan_dates = pd.bdate_range(next_start, next_start + pd.offsets.MonthEnd(0))
        plan_budget = float(monthly_budget)
        st.info("No trading days are left this month, so this is the plan for next month.")

    st.write(f"**Budget to invest:** {format_inr(plan_budget)} over **{len(plan_dates)}** trading days "
             f"({plan_dates[0]:%d %b} to {plan_dates[-1]:%d %b %Y})")

    # 1. Can the forecast be trusted?
    check = cached_forecast_check(commodity, channel)
    if check:
        c1, c2, c3 = st.columns(3)
        c1.metric(f"Forecast error, {check['horizon']} days ahead", f"{check['forecast_error_pct']:.2f}%")
        c2.metric("Error if you assume no change", f"{check['naive_error_pct']:.2f}%")
        c3.metric("Direction right", f"{check['direction_hit_pct']:.0f}% of the time")
        if check['beats_naive']:
            st.success(f"Over the last {check['n_tests']} tests, the forecast was closer than assuming "
                       f"the price stays the same. It is still only a rough guide.")
        else:
            st.warning(f"⚠️ Over the last {check['n_tests']} tests, the forecast did **worse** than simply "
                       f"assuming the price stays the same. Treat the projected prices below as illustration only; "
                       f"each day's real amount is worked out from that day's actual price.")

    # 2. Project prices and scores for the days left
    last_date = pd.Timestamp(df.index[-1]).normalize()
    steps = len(pd.bdate_range(last_date + pd.Timedelta(days=1), plan_dates[-1]))
    predictions = engine.predict_future_prices(df, days_ahead=steps) if steps > 0 else []

    if predictions is None:
        st.warning("⚠️ Not enough price history for a forecast (need at least 60 trading days).")
        return

    forecast = pd.DataFrame(predictions)
    if not forecast.empty:
        forecast.index = pd.DatetimeIndex(pd.to_datetime(forecast['date']))
        extended = pd.concat([df[['Close']], forecast[['predicted_price']].rename(columns={'predicted_price': 'Close'})])
        projected_scores = engine.price_score_series(extended, analysis_days)
    else:
        projected_scores = pd.Series(dtype=float)

    rows = []
    for d in plan_dates:
        if d <= max(last_date, today) or forecast.empty or d not in forecast.index:
            rows.append({'date': d, 'price': signal['current_price'], 'score': signal['price_score'],
                         'source': 'Actual (latest)'})
        else:
            f = forecast.loc[d]
            rows.append({'date': d, 'price': f['predicted_price'], 'score': projected_scores.loc[d],
                         'source': 'Forecast'})
    days = pd.DataFrame(rows)

    def buy(amount, price):
        result = purchase(amount, price, channel, costs)
        return result['quantity'], result['spend']

    plan = allocator.plan_month(days['score'], budget=plan_budget, prices=days['price'], dates=days['date'], buy=buy)
    plan['source'] = days['source'].to_numpy()
    left_over = plan['remaining_budget'].iloc[-1] if len(plan) else 0.0

    col1, col2 = st.columns([2, 1])
    with col1:
        st.markdown("**📋 Projected daily purchases**")
        st.caption("Days marked Forecast will change: each day's real amount is worked out from that day's actual price.")
        display = pd.DataFrame({
            'Date': pd.to_datetime(plan['date']).dt.strftime('%a %d %b'),
            f'Market price (₹/{unit})': plan['price'].map(lambda x: f"₹{x:,.2f}"),
            'Price from': plan['source'],
            'Price score': plan['price_score'].round(1),
            'Pay': plan['daily_investment'].map(lambda x: f"₹{x:,.0f}"),
            'Get': plan['units_to_buy'].map(lambda q: format_quantity(q, channel)),
        })
        st.dataframe(display, use_container_width=True, hide_index=True)

    with col2:
        total = plan['daily_investment'].sum()
        quantity = plan['units_to_buy'].sum()
        st.markdown("**📊 Plan Summary:**")
        st.metric("Total Paid", format_inr(total))
        st.metric(f"{'Units' if unit == 'unit' else 'Grams'} (projected)", format_quantity(quantity, channel))
        if quantity > 0:
            st.metric(f"Average Cost per {unit} (projected)", f"₹{total / quantity:,.2f}",
                      help="Includes GST, premium, stamp duty and brokerage")
        st.metric("Trading Days", len(plan))
        if left_over > 1:
            st.caption(f"{format_inr(left_over)} is less than one unit and stays uninvested this month.")

    st.markdown("---")
    st.subheader("📊 Projected Daily Amounts")
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=pd.to_datetime(plan['date']).dt.strftime('%a %d %b'), y=plan['daily_investment'], name='Daily amount',
        marker=dict(color=COLOR_SMART, cornerradius=4),
        hovertemplate='%{x}: ₹%{y:,.0f}<extra></extra>'
    ))
    fig.add_hline(y=plan_budget / len(plan), line_dash="dash", line_color="gray",
                  annotation_text="Even split", annotation_position="top left")
    fig.update_layout(height=350, yaxis_title="Amount (₹)", bargap=0.3, showlegend=False,
                      xaxis_type='category')
    st.plotly_chart(fig, use_container_width=True)

    if not forecast.empty:
        st.subheader("🔮 Price Forecast")
        history = df['Close'].tail(60)
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=list(forecast.index) + list(forecast.index[::-1]),
            y=list(forecast['price_upper']) + list(forecast['price_lower'][::-1]),
            fill='toself', fillcolor=COLOR_BAND, line=dict(width=0), mode='lines',
            name='Likely range (about 95%)', hoverinfo='skip'
        ))
        fig.add_trace(go.Scatter(
            x=history.index, y=history, name='Actual price', mode='lines', line=dict(color=COLOR_FIXED, width=2),
            hovertemplate='₹%{y:,.2f}<extra>Actual</extra>'
        ))
        fig.add_trace(go.Scatter(
            x=forecast.index, y=forecast['predicted_price'], name='Forecast', mode='lines',
            line=dict(color=COLOR_SMART, width=2, dash='dash'),
            hovertemplate='₹%{y:,.2f}<extra>Forecast</extra>'
        ))
        fig.update_layout(height=350, yaxis_title=f"{commodity.title()} price (₹ per {unit})",
                          hovermode='x unified', legend=dict(orientation='h', y=1.1))
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Page 3: Portfolio tracker
# ---------------------------------------------------------------------------
def render_portfolio(tracker, signal, todays_buy, store, commodity, channel, costs, monthly_budget, analysis_days):
    if tracker.owner == LOCAL_OWNER:
        st.caption(f"🗄️ Single-user mode, saved in {describe_url(store.url)}. Anyone who can open this app sees "
                   f"this portfolio; set up sign-in (see README) before sharing it.")

    col_header1, col_header2 = st.columns([3, 1])
    with col_header2:
        if st.button("🗑️ Clear All History", type="secondary"):
            st.session_state.confirm_clear = True
            st.rerun()

    if st.session_state.get('confirm_clear', False):
        st.warning("⚠️ Are you sure you want to delete ALL investments?")
        col_conf1, col_conf2, _ = st.columns([1, 1, 2])
        with col_conf1:
            if st.button("✅ Yes, Delete All"):
                tracker.clear_all_investments()
                st.session_state.confirm_clear = False
                st.success("✅ All investment history cleared!")
                st.rerun()
        with col_conf2:
            if st.button("❌ Cancel"):
                st.session_state.confirm_clear = False
                st.rerun()

    def costs_for(metal, ch):
        return costs if (metal, ch) == (commodity, channel) else default_costs(ch, metal)

    def value_per_unit(metal, ch):
        if ch not in CHANNELS:
            return None
        prices = channel_prices(metal, ch, costs_for(metal, ch).import_duty)
        if prices.empty:
            return None
        return sell_price(float(prices['Close'].iloc[-1]), ch, costs_for(metal, ch))

    holdings = tracker.get_holdings(value_per_unit)

    invested = holdings['invested'].sum() if not holdings.empty else 0.0
    value = holdings['value'].sum() if not holdings.empty else 0.0
    profit = value - invested
    roi = profit / invested * 100 if invested > 0 else 0.0

    today = india_today()
    history = tracker.history

    def annual_return(records, current_value):
        if records.empty or not np.isfinite(current_value):
            return None
        flows = [(d, -a) for d, a in zip(records['date'], records['amount_invested'])]
        return xirr(flows + [(today, current_value)])

    def timing_edge(records, metal, ch):
        if ch not in CHANNELS or records.empty:
            return None
        prices = channel_prices(metal, ch, costs_for(metal, ch).import_duty, long=True)
        return timing_vs_even_sip(records, prices['Close'], today) if not prices.empty else None

    overall_xirr = annual_return(history, value)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Invested", format_inr(invested))
    col2.metric("Value if Sold Today", format_inr(value),
                help="Market price, minus the resale discount for coins, bars and digital metal")
    col3.metric("Profit/Loss", f"₹{profit:,.2f}", delta=f"{roi:.2f}%")
    col4.metric("Annual Return (XIRR)", f"{overall_xirr:+.1%}" if overall_xirr is not None else "n/a",
                help="Yearly return that accounts for when each purchase was made. "
                     "Shown once purchases span at least a month.")

    if not holdings.empty:
        groups = {key: group for key, group in history.groupby(['commodity', 'channel'])}
        holdings['xirr'] = [annual_return(groups[(m, c)], v)
                            for m, c, v in zip(holdings['commodity'], holdings['channel'], holdings['value'])]
        timing = [timing_edge(groups[(m, c)], m, c) for m, c in zip(holdings['commodity'], holdings['channel'])]
        holdings['timing_edge'] = [t['edge_pct'] if t else np.nan for t in timing]

        st.markdown("---")
        st.subheader("📦 Holdings")
        table = pd.DataFrame({
            'Metal': holdings['commodity'].str.title(),
            'How bought': holdings['channel'].map(lambda k: CHANNELS[k].short if k in CHANNELS else k),
            'Purchases': holdings['investments'],
            'Invested': holdings['invested'].map(format_inr),
            'Holding': [format_quantity(q, ch if ch in CHANNELS else 'physical')
                        for q, ch in zip(holdings['quantity'], holdings['channel'])],
            'Avg paid': holdings['average_price'].map(lambda x: f"₹{x:,.2f}"),
            'Value if sold': holdings['value'].map(lambda x: format_inr(x) if pd.notna(x) else "n/a"),
            'Return': holdings['roi_percent'].map(lambda x: f"{x:+.2f}%" if pd.notna(x) else "n/a"),
            'Per year (XIRR)': holdings['xirr'].map(lambda x: f"{x:+.1%}" if x is not None and pd.notna(x) else "n/a"),
            'Your days vs even': holdings['timing_edge'].map(lambda x: f"{x:+.2f}%" if pd.notna(x) else "n/a"),
        })
        st.dataframe(table, use_container_width=True, hide_index=True)
        st.caption("Coins, bars and digital metal start below zero: GST and the seller's premium are paid "
                   "upfront and are not returned when selling. **Your days vs even** compares the market price "
                   "on the days you bought with spreading the same money evenly over the same months "
                   "(positive = your days were cheaper).")

    st.markdown("---")
    st.subheader("📅 Investment History")

    if not tracker.history.empty:
        st.caption("💡 Click ❌ to delete individual investments")
        history_df = tracker.history.copy()
        for idx in range(len(history_df)):
            col_del, col_data = st.columns([0.5, 9.5])
            with col_del:
                if st.button("❌", key=f"del_{idx}", help=f"Delete investment #{idx}"):
                    if tracker.delete_investment(idx):
                        st.success("✅ Deleted!")
                        st.rerun()
                    else:
                        st.error("❌ Failed to delete")
            with col_data:
                row = history_df.iloc[idx]
                ch = row.get('channel', 'physical')
                ch = ch if ch in CHANNELS else 'physical'
                date_str = pd.to_datetime(row['date']).strftime('%Y-%m-%d')
                st.markdown(
                    f"**{date_str}** | "
                    f"{row['commodity'].upper()} | {CHANNELS[ch].short} | "
                    f"Paid: ₹{row['amount_invested']:,.2f} | "
                    f"Got: {format_quantity(row['units_bought'], ch)} | "
                    f"₹{row['price']:,.2f} per {CHANNELS[ch].unit} | "
                    f"Score: {row['price_score']:.0f}"
                )
    else:
        st.info("No investments recorded yet. Start investing using the 'Record Investment' section below!")

    with st.expander("📁 Import / export"):
        st.download_button("⬇️ Download as CSV", tracker.export_csv(), file_name="portfolio.csv",
                           mime="text/csv", disabled=tracker.history.empty)
        uploaded = st.file_uploader("Add records from a CSV file", type="csv",
                                    help="A file downloaded here, or the old data/investment_history.csv")
        if uploaded is not None and st.button("Import records"):
            try:
                added = tracker.import_csv(uploaded)
                st.success(f"✅ Imported {added} record{'s' if added != 1 else ''}.")
                st.rerun()
            except Exception as e:
                st.error(f"❌ Could not import that file: {e}")

    st.markdown("---")
    st.subheader("➕ Record New Investment")
    st.caption("Enter what you actually paid, including GST, premium, stamp duty and brokerage, and what you "
               "received. The defaults are today's suggestion for the selected metal and way of buying.")

    channel_keys = list(CHANNELS)
    with st.form("new_investment", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            inv_commodity = st.selectbox("Commodity", ["gold", "silver"],
                                         index=["gold", "silver"].index(commodity), key="inv_commodity")
            inv_channel = st.selectbox("How you bought", channel_keys, index=channel_keys.index(channel),
                                       format_func=lambda k: CHANNELS[k].label, key="inv_channel")
        with col2:
            inv_amount = st.number_input("Amount paid (₹)", min_value=1.0,
                                         value=float(round(todays_buy['spend'], 2)) if todays_buy['spend'] > 0 else 1000.0,
                                         step=100.0, key="inv_amount")
            inv_date = st.date_input("Date", value=india_today().date(), max_value=india_today().date(),
                                     key="inv_date")
        with col3:
            inv_quantity = st.number_input("Grams or units received", min_value=0.0001,
                                           value=float(todays_buy['quantity']) if todays_buy['quantity'] > 0 else 1.0,
                                           step=0.01, format="%.4f", key="inv_quantity")

        submitted = st.form_submit_button("💾 Record Investment", use_container_width=True)
        if submitted:
            tracker.add_investment(
                commodity=inv_commodity,
                price=inv_amount / inv_quantity,
                amount_invested=inv_amount,
                price_score=signal['price_score'] if inv_commodity == commodity else 50,
                strategy='smart',
                channel=inv_channel,
                units=inv_quantity,
                date=pd.Timestamp(inv_date),
            )
            st.success(f"✅ Recorded: {format_inr(inv_amount)} for {format_quantity(inv_quantity, inv_channel)} "
                       f"of {inv_commodity}")
            st.rerun()


# ---------------------------------------------------------------------------
# Page 4: Backtest
# ---------------------------------------------------------------------------
def render_backtest(commodity, channel, costs, monthly_budget, analysis_days):
    unit = CHANNELS[channel].unit
    st.markdown(
        "Replays past months day by day. **Smart** uses this app's rule with only the prices known "
        "at the time; **Fixed SIP** invests the same amount every trading day. Both invest the same "
        "budget each month, so any difference comes from *when* in the month the money went in."
    )

    years = st.slider("Years of history to test", min_value=1, max_value=config.BACKTEST_MAX_YEARS,
                      value=config.BACKTEST_DEFAULT_YEARS)

    with st.spinner("Running backtest..."):
        result = cached_backtest(commodity, channel, costs.import_duty, years, float(monthly_budget), analysis_days)

    if result is None:
        st.error("❌ Not enough price history to run the backtest.")
        return

    summary = result['summary']
    source = (f"{config.ETF_SYMBOLS[commodity].replace('.NS', '')} prices" if channel == 'etf'
              else f"COMEX prices + {costs.import_duty:.1%} import duty")
    st.caption(
        f"{result['n_months']} complete months, {result['start']:%b %Y} to {result['end']:%b %Y} · "
        f"{format_inr(monthly_budget)} per month · {source} · price score compared against the last "
        f"{analysis_days} trading days"
    )

    edge = result['smart_edge_pct']
    low, high = result['smart_monthly_edge_low_pct'], result['smart_monthly_edge_high_pct']
    yearly_rupees = edge / 100 * monthly_budget * 12

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Smart vs Fixed SIP: average cost", f"{edge:+.2f}%",
              help="Positive = Smart paid less per gram over the whole period")
    c2.metric("Months Smart paid less", f"{result['smart_win_rate_pct']:.0f}%")
    c3.metric("Average month", f"{result['smart_monthly_edge_mean_pct']:+.2f}%",
              help=f"95% range: {low:+.2f}% to {high:+.2f}%. If the range includes 0, the difference could be luck.")
    c4.metric("Worth per year at this budget", f"≈ {format_inr(abs(yearly_rupees))}",
              delta="gained" if yearly_rupees >= 0 else "lost", delta_color="normal" if yearly_rupees >= 0 else "inverse")

    if low > 0:
        st.success(f"✅ Smart paid **{edge:.2f}% less per {unit}** than Fixed SIP, and the 95% range for an average "
                   f"month ({low:+.2f}% to {high:+.2f}%) stays above zero, so this is unlikely to be luck. "
                   f"The gain is real but small: about {format_inr(abs(yearly_rupees))} a year on "
                   f"{format_inr(monthly_budget)} a month.")
    elif high < 0:
        st.error(f"⛔ Smart paid **{abs(edge):.2f}% more per {unit}** than Fixed SIP over this period, and the 95% "
                 f"range for an average month ({low:+.2f}% to {high:+.2f}%) stays below zero. "
                 f"Investing the same amount every day would have done better.")
    else:
        st.warning(f"⚖️ **No clear difference.** Smart's average cost per {unit} was {abs(edge):.2f}% "
                   f"{'lower' if edge >= 0 else 'higher'} than Fixed SIP's, but the 95% range for an average month "
                   f"({low:+.2f}% to {high:+.2f}%) includes zero, so the difference could be luck.")

    st.markdown("---")
    st.subheader("📋 Results by Strategy")
    table = pd.DataFrame({
        'Invested': summary['invested'].map(format_inr),
        f"{'Units' if unit == 'unit' else 'Grams'}": summary['grams'].round(3),
        f'Average cost (₹/{unit})': summary['avg_cost'].map(lambda x: f"₹{x:,.2f}"),
        'Cash not yet invested': summary['cash_left'].map(format_inr),
        'Value now': summary['final_value'].map(format_inr),
        'Return': summary['return_pct'].map(lambda x: f"{x:+.1f}%"),
        'Cost vs Fixed SIP': summary['avg_cost_edge_pct'].map(lambda x: f"{x:+.2f}%"),
    }, index=summary.index)
    st.dataframe(table, use_container_width=True)
    st.caption(
        f"**Smart + cash reserve** carries money left at month end into the next month "
        f"(up to {config.CARRY_OVER_MAX_MONTHS:g} month of budget) instead of investing it on the last day. "
        f"It was {result['reserve_value_edge_pct']:+.2f}% ahead of Fixed SIP in value, and held up to "
        f"{format_inr(result['max_reserve_cash'])} in cash at a month end. "
        f"On average, Smart put {result['avg_last_day_share_pct']:.0f}% of the month's budget in on the last day "
        f"(Fixed SIP: about {100 / config.TRADING_DAYS_PER_MONTH:.0f}%). "
        f"Values are at market prices, before GST, premiums and charges, which both strategies pay alike."
    )

    st.markdown("---")
    st.subheader(f"📊 Month by Month: How Much Less Smart Paid per {unit.title()}")
    months = result['months']
    edges = months['Smart edge %']
    fig = go.Figure(go.Bar(
        x=months.index, y=edges,
        marker=dict(color=[COLOR_CHEAPER if v >= 0 else COLOR_DEARER for v in edges], cornerradius=4),
        hovertemplate='%{x}: %{y:+.2f}%<extra></extra>',
        name='Smart vs Fixed SIP'
    ))
    fig.add_hline(y=0, line_color='gray', line_width=1)
    fig.update_layout(height=350, yaxis_title="% cheaper than Fixed SIP", yaxis_ticksuffix='%',
                      showlegend=False, bargap=0.2)
    st.plotly_chart(fig, use_container_width=True)
    st.caption(f"Above zero (blue): Smart paid less per {unit} that month. Below zero (red): it paid more.")

    st.markdown("---")
    st.subheader("🔍 One Month in Detail")
    month_choice = st.selectbox("Month", list(months.index[::-1]), index=0)
    ledger = result['ledger']
    month_days = ledger[ledger.index.to_period('M').astype(str) == month_choice]
    day_labels = month_days.index.strftime('%a %d')

    fig = go.Figure()
    for name in (FIXED, SMART):
        fig.add_trace(go.Bar(
            x=day_labels, y=month_days[name], name=name,
            marker=dict(color=STRATEGY_COLORS[name], cornerradius=4),
            customdata=np.stack([month_days['price'], month_days['score']], axis=-1),
            hovertemplate='%{x}: ₹%{y:,.0f}<br>Price ₹%{customdata[0]:,.2f} · score %{customdata[1]:.0f}'
                          f'<extra>{name}</extra>'
        ))
    fig.update_layout(height=320, barmode='group', yaxis_title="Amount invested (₹)", xaxis_type='category',
                      legend=dict(orientation='h', y=1.12), bargap=0.25, bargroupgap=0.1)
    st.plotly_chart(fig, use_container_width=True)

    fig = go.Figure(go.Scatter(
        x=day_labels, y=month_days['price'], mode='lines+markers', name='Price',
        line=dict(color='gray', width=2), marker=dict(size=8),
        hovertemplate='%{x}: ₹%{y:,.2f}<extra>Price</extra>'
    ))
    fig.update_layout(height=220, yaxis_title=f"Price (₹/{unit})", showlegend=False, margin=dict(t=10),
                      xaxis_type='category')
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("ℹ️ How the backtest works"):
        st.markdown(f"""
        - Each day's decision uses the price score from the **previous day's close**; the purchase is at that
          day's close. No future price is used.
        - The number of trading days in each month is taken as known in advance (holiday calendars are published).
        - Only complete calendar months are used, so the current month is left out.
        - Prices are market prices: GST, premiums, stamp duty and brokerage are left out because both strategies
          pay them alike. Fractional grams and units can be bought.
        - {"ETF prices come straight from NSE (Gold BeES since 2009, Silver ETF since Feb 2022), so they include "
           "past import duty changes." if channel == 'etf' else
           "COMEX prices use each day's own USD/INR rate. Today's import duty is applied to every past day, which "
           "shifts old price levels but not the comparison between strategies."}
        - "95% range" is the average monthly difference ± 1.96 standard errors across months.
        """)


# ---------------------------------------------------------------------------
# Page 5: Where to buy
# ---------------------------------------------------------------------------
def render_where_to_buy(commodity, channel, costs, monthly_budget, analysis_days):
    st.markdown(
        f"What it costs to put **{format_inr(monthly_budget)} a month** into {commodity} through each route, "
        f"hold it, and sell it. Import duty is in the market price for every route, so it is not a "
        f"difference between them."
    )

    c1, c2 = st.columns(2)
    with c1:
        years = st.slider("Years before selling", min_value=1, max_value=20, value=5)
    with c2:
        frequency = st.radio("How often you buy", ["Every trading day", "Every week", "Once a month"],
                             horizontal=True)
    orders = {"Every trading day": config.TRADING_DAYS_PER_MONTH, "Every week": 4, "Once a month": 1}[frequency]

    costs_by_channel = {key: (costs if key == channel else default_costs(key, commodity)) for key in CHANNELS}
    table = cost_comparison(monthly_budget, years, costs_by_channel, orders_per_month=orders)

    best = table.index[0]
    st.success(f"💡 Cheapest here: **{CHANNELS[best].label}**, losing about {table.loc[best, 'total_pct']:.1f}% "
               f"({format_inr(table.loc[best, 'total_rupees'])}) of {format_inr(monthly_budget * 12 * years)} "
               f"to costs over {years} year{'s' if years != 1 else ''}.")

    display = pd.DataFrame({
        'Route': [CHANNELS[k].label for k in table.index],
        'When buying': table['entry_pct'].map(lambda x: f"{x:.2f}%"),
        'Per year held': table['yearly_pct'].map(lambda x: f"{x:.2f}%"),
        'When selling': table['exit_pct'].map(lambda x: f"{x:.2f}%"),
        f'Total over {years} yr': table['total_pct'].map(lambda x: f"{x:.2f}%"),
        'Total in ₹': table['total_rupees'].map(format_inr),
    })
    st.dataframe(display, use_container_width=True, hide_index=True)

    fig = go.Figure(go.Bar(
        y=[CHANNELS[k].label for k in table.index][::-1], x=table['total_rupees'][::-1], orientation='h',
        marker=dict(color=COLOR_SMART, cornerradius=4),
        hovertemplate='%{y}: ₹%{x:,.0f}<extra></extra>'
    ))
    fig.update_layout(height=220, xaxis_title=f"Lost to costs over {years} years (₹)", showlegend=False,
                      margin=dict(t=10))
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("**About each route**")
    for key in table.index:
        st.markdown(f"- **{CHANNELS[key].label}:** {CHANNELS[key].note}")

    st.caption(
        "Rates for the route selected in the sidebar come from **Costs & duty**; the others use typical "
        "defaults that vary by seller. Money paid in each month is held for half the period on average, so the "
        "yearly ETF expense ratio applies for that long. Income tax on gains is not included."
    )


if __name__ == "__main__":
    main()
