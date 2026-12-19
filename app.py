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
from ai_analysis import AIAnalysisEngine
from backtest import FIXED, RESERVE, SMART, run_backtest
from data_fetcher import CommodityDataFetcher
from investment_tracker import InvestmentTracker
from smart_allocator import SmartAllocator, remaining_trading_days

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

# Page configuration
st.set_page_config(
    page_title="AI Commodity Investment Tool - India",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 1rem;
    }
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Cached data loading - each price series is fetched once and shared by all tabs
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)  # 5 minutes: fresh prices for today's decision
def load_price_history(commodity):
    """Last two years of prices (INR/gram), enough for every analysis window."""
    return CommodityDataFetcher().get_commodity_data(commodity, config.ANALYSIS_HISTORY_DAYS)


@st.cache_data(ttl=12 * 3600, show_spinner=False)  # Long history changes slowly
def load_long_history(commodity):
    """Up to BACKTEST_MAX_YEARS of prices plus warm-up, for the backtest."""
    days = int(config.BACKTEST_MAX_YEARS * 365.25) + 400
    return CommodityDataFetcher().get_commodity_data(commodity, days)


@st.cache_data(ttl=12 * 3600, show_spinner=False)
def cached_backtest(commodity, years, monthly_budget, lookback_days):
    """Run the backtest for the last ``years`` years of history."""
    df = load_long_history(commodity)
    if df.empty:
        return None
    scores = AIAnalysisEngine().price_score_series(df, lookback_days)
    start = df.index[-1] - pd.DateOffset(years=years)
    return run_backtest(df['Close'], scores, monthly_budget, start=start)


@st.cache_data(ttl=3600, show_spinner=False)
def cached_forecast_check(commodity):
    """How the price forecast has done against 'the price stays the same'."""
    df = load_price_history(commodity)
    if df.empty:
        return None
    return AIAnalysisEngine().evaluate_forecast(df, horizon=FORECAST_CHECK_HORIZON)


def format_inr(amount):
    """Format amount in Indian Rupee with proper notation"""
    if amount >= 10000000:  # 1 Crore+
        return f"₹{amount/10000000:.2f} Cr"
    elif amount >= 100000:  # 1 Lakh+
        return f"₹{amount/100000:.2f} L"
    else:
        return f"₹{amount:,.2f}"


def latest_price(commodity):
    """Latest cached price for a commodity, or None."""
    df = load_price_history(commodity)
    return float(df['Close'].iloc[-1]) if not df.empty else None


def main():
    """Main application"""

    if 'active_tab' not in st.session_state:
        st.session_state.active_tab = 0

    # Mobile-responsive CSS
    st.markdown("""
    <style>
        @media (max-width: 768px) {
            .main .block-container {
                padding: 1rem 0.5rem;
            }
            .stButton button {
                min-height: 48px;
                font-size: 16px;
            }
            .stNumberInput input {
                font-size: 16px;
            }
        }
    </style>
    """, unsafe_allow_html=True)

    st.markdown('<p class="main-header">💰 AI Commodity Investment Tool (India)</p>', unsafe_allow_html=True)
    st.markdown("### Smart Daily Investment Allocation for Gold & Silver - Prices in INR")
    st.markdown("---")

    tab_names = ["📊 Current Analysis", "📅 Rest-of-Month Plan", "📈 Portfolio Tracker", "🔬 Backtest"]

    with st.sidebar:
        selected_tab = st.radio(
            "Page",
            [0, 1, 2, 3],
            format_func=lambda x: tab_names[x],
            key='tab_nav',
            index=st.session_state.active_tab,
            label_visibility="collapsed"
        )
        st.session_state.active_tab = selected_tab

        st.markdown("---")

        monthly_budget = st.number_input(
            "Monthly Investment Budget (₹)",
            min_value=100,
            max_value=10000000,
            value=config.DEFAULT_MONTHLY_BUDGET,
            step=100,
            help="Total amount you want to invest per month (in INR)"
        )

        commodity = st.selectbox(
            "Select Commodity",
            ["gold", "silver"],
            help="Choose which commodity to analyze"
        )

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
            5. The **Backtest** page shows how this would have compared with
               investing the same amount every day.
            """)

        st.markdown("---")
        if st.button("🔄 Refresh Data", use_container_width=True):
            load_price_history.clear()
            cached_forecast_check.clear()

    fetcher_note = st.sidebar.empty()

    engine = AIAnalysisEngine()
    allocator = SmartAllocator(monthly_budget)
    tracker = InvestmentTracker()

    with st.spinner(f"Loading {commodity.upper()} data..."):
        df = load_price_history(commodity)

    if df.empty:
        st.error(f"❌ Could not load {commodity} data. Please check your internet connection.")
        return

    signal = engine.generate_investment_signal(df, analysis_days=analysis_days)

    # Today's amount follows the daily rule, using what has been recorded this month
    spent_this_month = tracker.spent_in_month()
    remaining_budget = max(monthly_budget - spent_this_month, 0.0)
    days_left = remaining_trading_days()
    allocation_summary = allocator.get_allocation_summary(signal['price_score'], remaining_budget, days_left)

    price_date = signal['price_date'].strftime('%d %b %Y')
    if 'USDINR' in df.columns:
        fetcher_note.info(f"💱 USD/INR: ₹{df['USDINR'].iloc[-1]:.2f}\n\n🕒 Prices as of {price_date}")
    else:
        fetcher_note.info(f"🕒 Prices as of {price_date}")

    page_titles = [
        "📊 Current Market Analysis",
        "📅 Rest-of-Month Investment Plan",
        "📈 Investment Portfolio & History",
        "🔬 Backtest: Smart vs Fixed Daily Investing"
    ]
    st.subheader(page_titles[selected_tab])
    st.markdown("---")

    if selected_tab == 0:
        render_current_analysis(df, signal, allocation_summary, engine, commodity,
                                monthly_budget, spent_this_month, remaining_budget, days_left)
    elif selected_tab == 1:
        render_month_plan(df, signal, engine, allocator, commodity, analysis_days,
                          monthly_budget, remaining_budget)
    elif selected_tab == 2:
        render_portfolio(tracker, signal, commodity)
    elif selected_tab == 3:
        render_backtest(commodity, monthly_budget, analysis_days)

    st.markdown("---")
    st.markdown("""
    <div style='text-align: center; color: gray; padding: 1rem;'>
        <p>💡 <b>Disclaimer:</b> This tool is for educational purposes. Commodity investments carry risks.
        Always do your own research and consult with financial advisors.</p>
        <p>Data provided by Yahoo Finance API | Prices update every 5 minutes</p>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Tab 1: Current analysis
# ---------------------------------------------------------------------------
def render_current_analysis(df, signal, allocation_summary, engine, commodity,
                            monthly_budget, spent_this_month, remaining_budget, days_left):
    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric(
            "Current Price (per gram)",
            f"₹{signal['current_price']:,.2f}",
            delta=f"{((signal['current_price'] - signal['mean_price']) / signal['mean_price'] * 100):.1f}% vs {signal['analysis_days']}d avg"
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
            help=f"{allocation_summary['multiplier']:.2f}× the base amount (budget left ÷ trading days left)",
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

    st.markdown("---")

    col1, col2 = st.columns(2)

    with col1:
        chart_days = max(signal['analysis_days'], 90)
        st.subheader(f"📉 Price Chart ({chart_days} trading days)")

        indicators = engine.calculate_technical_indicators(df).tail(chart_days)

        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=indicators.index, y=indicators['Close'], name='Price',
            line=dict(color=COLOR_SMART, width=2),
            hovertemplate='₹%{y:,.2f}<extra>Price</extra>'
        ))
        fig.add_trace(go.Scatter(
            x=indicators.index, y=indicators['MA_Short'], name=f'{config.MA_SHORT}-day average',
            line=dict(color=COLOR_FIXED, width=2, dash='dash'),
            hovertemplate='₹%{y:,.2f}<extra>' + f'{config.MA_SHORT}-day avg</extra>'
        ))
        fig.add_trace(go.Scatter(
            x=indicators.index, y=indicators['MA_Long'], name=f'{config.MA_LONG}-day average',
            line=dict(color=COLOR_RESERVE, width=2, dash='dot'),
            hovertemplate='₹%{y:,.2f}<extra>' + f'{config.MA_LONG}-day avg</extra>'
        ))
        fig.update_layout(
            height=400,
            yaxis_title=f"{commodity.title()} price (₹ per gram)",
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


# ---------------------------------------------------------------------------
# Tab 2: Rest-of-month plan
# ---------------------------------------------------------------------------
def render_month_plan(df, signal, engine, allocator, commodity, analysis_days, monthly_budget, remaining_budget):
    today = pd.Timestamp.today().normalize()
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
    check = cached_forecast_check(commodity)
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
            rows.append({'date': d, 'price': signal['current_price'], 'low': np.nan, 'high': np.nan,
                         'score': signal['price_score'], 'source': 'Actual (latest)'})
        else:
            f = forecast.loc[d]
            rows.append({'date': d, 'price': f['predicted_price'], 'low': f['price_lower'],
                         'high': f['price_upper'], 'score': projected_scores.loc[d], 'source': 'Forecast'})
    days = pd.DataFrame(rows)

    plan = allocator.plan_month(days['score'], budget=plan_budget, prices=days['price'], dates=days['date'])
    plan['source'] = days['source'].to_numpy()

    col1, col2 = st.columns([2, 1])
    with col1:
        st.markdown("**📋 Projected daily amounts**")
        st.caption("Days marked Forecast will change: each day's real amount is worked out from that day's actual price.")
        display = pd.DataFrame({
            'Date': pd.to_datetime(plan['date']).dt.strftime('%a %d %b'),
            'Price (₹/g)': plan['price'].map(lambda x: f"₹{x:,.2f}"),
            'Price from': plan['source'],
            'Price score': plan['price_score'].round(1),
            'Invest': plan['daily_investment'].map(lambda x: f"₹{x:,.0f}"),
            'Grams': plan['units_to_buy'].round(4),
        })
        st.dataframe(display, use_container_width=True, hide_index=True)

    with col2:
        total = plan['daily_investment'].sum()
        grams = plan['units_to_buy'].sum()
        st.markdown("**📊 Plan Summary:**")
        st.metric("Total Investment", format_inr(total))
        st.metric("Grams (projected)", f"{grams:.4f}")
        if grams > 0:
            st.metric("Average Price (projected)", f"₹{total / grams:,.2f}")
        st.metric("Trading Days", len(plan))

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
        fig.update_layout(height=350, yaxis_title=f"{commodity.title()} price (₹ per gram)",
                          hovermode='x unified', legend=dict(orientation='h', y=1.1))
        st.plotly_chart(fig, use_container_width=True)


# ---------------------------------------------------------------------------
# Tab 3: Portfolio tracker
# ---------------------------------------------------------------------------
def render_portfolio(tracker, signal, commodity):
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

    gold_price = latest_price('gold')
    silver_price = latest_price('silver')

    if not (gold_price and silver_price):
        st.error("Unable to fetch current prices for portfolio valuation.")
        return

    overall_stats = tracker.get_overall_stats(gold_price, silver_price)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Invested", f"₹{overall_stats['total_invested']:,.2f}")
    with col2:
        st.metric("Current Value", f"₹{overall_stats['total_value']:,.2f}")
    with col3:
        st.metric(
            "Profit/Loss",
            f"₹{overall_stats['total_profit_loss']:,.2f}",
            delta=f"{overall_stats['overall_roi']:.2f}%"
        )
    with col4:
        roi_emoji = "📈" if overall_stats['overall_roi'] > 0 else "📉"
        st.metric("ROI", f"{roi_emoji} {overall_stats['overall_roi']:.2f}%")

    st.markdown("---")

    col1, col2 = st.columns(2)
    for col, name, emoji in ((col1, 'gold', '🥇'), (col2, 'silver', '🥈')):
        with col:
            st.subheader(f"{emoji} {name.title()}")
            stats = overall_stats[name]
            st.write(f"**Invested:** ₹{stats['total_invested']:,.2f}")
            st.write(f"**Grams:** {stats['total_units']:.4f}")
            st.write(f"**Avg Price:** ₹{stats['average_price']:,.2f}")
            st.write(f"**Current Value:** ₹{stats['current_value']:,.2f}")
            st.write(f"**P/L:** ₹{stats['profit_loss']:,.2f} ({stats['roi_percent']:.2f}%)")
            st.write(f"**Investments:** {stats['investment_count']}")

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
                date_str = pd.to_datetime(row['date']).strftime('%Y-%m-%d %H:%M:%S')
                st.markdown(
                    f"**{date_str}** | "
                    f"{row['commodity'].upper()} | "
                    f"Price: ₹{row['price']:,.2f} | "
                    f"Invested: ₹{row['amount_invested']:,.2f} | "
                    f"Grams: {row['units_bought']:.4f}g | "
                    f"Score: {row['price_score']:.0f} | "
                    f"Strategy: {row['strategy']}"
                )
    else:
        st.info("No investments recorded yet. Start investing using the 'Record Investment' section below!")

    st.markdown("---")
    st.subheader("➕ Record New Investment")

    with st.form("new_investment", clear_on_submit=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            inv_commodity = st.selectbox("Commodity", ["gold", "silver"], key="inv_commodity")
        with col2:
            inv_amount = st.number_input("Amount Invested (₹)", min_value=1.0, value=1000.0,
                                         step=100.0, key="inv_amount")
        with col3:
            inv_price = st.number_input("Price per Gram (₹)", min_value=0.01, value=1000.0, step=0.01,
                                        help="Enter the actual price you paid", key="inv_price")

        st.info(f"💡 Current market prices: Gold ₹{gold_price:,.2f}/g | Silver ₹{silver_price:,.2f}/g")

        submitted = st.form_submit_button("💾 Record Investment", use_container_width=True)
        if submitted:
            tracker.add_investment(
                commodity=inv_commodity,
                price=inv_price,
                amount_invested=inv_amount,
                price_score=signal['price_score'] if commodity == inv_commodity else 50,
                strategy='smart'
            )
            st.success(f"✅ Investment recorded: ₹{inv_amount:,.2f} in {inv_commodity.upper()} at ₹{inv_price:,.2f}")
            st.rerun()


# ---------------------------------------------------------------------------
# Tab 4: Backtest
# ---------------------------------------------------------------------------
def render_backtest(commodity, monthly_budget, analysis_days):
    st.markdown(
        "Replays past months day by day. **Smart** uses this app's rule with only the prices known "
        "at the time; **Fixed SIP** invests the same amount every trading day. Both invest the same "
        "budget each month, so any difference comes from *when* in the month the money went in."
    )

    years = st.slider("Years of history to test", min_value=1, max_value=config.BACKTEST_MAX_YEARS,
                      value=config.BACKTEST_DEFAULT_YEARS)

    with st.spinner("Running backtest..."):
        result = cached_backtest(commodity, years, float(monthly_budget), analysis_days)

    if result is None:
        st.error("❌ Not enough price history to run the backtest.")
        return

    summary = result['summary']
    st.caption(
        f"{result['n_months']} complete months, {result['start']:%b %Y} to {result['end']:%b %Y} · "
        f"{format_inr(monthly_budget)} per month · price score compared against the last {analysis_days} trading days"
    )

    # Headline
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
        st.success(f"✅ Smart paid **{edge:.2f}% less per gram** than Fixed SIP, and the 95% range for an average "
                   f"month ({low:+.2f}% to {high:+.2f}%) stays above zero, so this is unlikely to be luck. The gain is real but small: about "
                   f"{format_inr(abs(yearly_rupees))} a year on {format_inr(monthly_budget)} a month.")
    elif high < 0:
        st.error(f"⛔ Smart paid **{abs(edge):.2f}% more per gram** than Fixed SIP over this period, and the 95% "
                 f"range for an average month ({low:+.2f}% to {high:+.2f}%) stays below zero. "
                 f"Investing the same amount every day would have done better.")
    else:
        st.warning(f"⚖️ **No clear difference.** Smart paid {edge:+.2f}% per gram compared with Fixed SIP, but the "
                   f"monthly range ({low:+.2f}% to {high:+.2f}%) includes zero, so the difference could be luck.")

    # Summary table
    st.markdown("---")
    st.subheader("📋 Results by Strategy")
    table = pd.DataFrame({
        'Invested': summary['invested'].map(format_inr),
        'Grams': summary['grams'].round(3),
        'Average cost (₹/g)': summary['avg_cost'].map(lambda x: f"₹{x:,.2f}"),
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
        f"(Fixed SIP: about {100 / config.TRADING_DAYS_PER_MONTH:.0f}%)."
    )

    # Monthly edge chart (diverging: blue = cheaper, red = dearer)
    st.markdown("---")
    st.subheader("📊 Month by Month: How Much Less Smart Paid per Gram")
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
    st.caption("Above zero (blue): Smart paid less per gram that month. Below zero (red): it paid more.")

    # One month in detail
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
    fig.update_layout(height=220, yaxis_title="Price (₹/g)", showlegend=False, margin=dict(t=10),
                      xaxis_type='category')
    st.plotly_chart(fig, use_container_width=True)

    with st.expander("ℹ️ How the backtest works"):
        st.markdown("""
        - Each day's decision uses the price score from the **previous day's close**; the purchase is at that
          day's close. No future price is used.
        - The number of trading days in each month is taken as known in advance (holiday calendars are published).
        - Only complete calendar months are used, so the current month is left out.
        - No taxes, import duty, GST, spreads or brokerage; fractional grams can be bought.
        - Rupee prices use each day's own USD/INR rate.
        - "95% range" is the average monthly difference ± 1.96 standard errors across months.
        """)


if __name__ == "__main__":
    main()
