"""
AI Investment Tool - Streamlit Dashboard (Indian Investor Edition)
Smart commodity investment with AI-powered daily allocation - Prices in INR
"""
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import pandas as pd
import numpy as np

from data_fetcher import CommodityDataFetcher
from ai_analysis import AIAnalysisEngine
from smart_allocator import SmartAllocator
from investment_tracker import InvestmentTracker
import config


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
    .metric-card {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        margin: 0.5rem 0;
    }
    .buy-signal {
        color: #28a745;
        font-weight: bold;
    }
    .sell-signal {
        color: #dc3545;
        font-weight: bold;
    }
    .neutral-signal {
        color: #ffc107;
        font-weight: bold;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=300)  # Cache for 5 minutes only (fresh data for investment decisions)
def load_full_commodity_data(commodity):
    """Load full year of commodity data - cached for 5 minutes to ensure fresh prices"""
    fetcher = CommodityDataFetcher()
    if commodity == 'gold':
        return fetcher.get_gold_data(365)
    else:
        return fetcher.get_silver_data(365)


def load_commodity_data(commodity, days):
    """Load commodity data and return requested period"""
    df_full = load_full_commodity_data(commodity)
    
    # Return only the requested period for analysis
    if not df_full.empty and len(df_full) > days:
        return df_full.tail(days)
    return df_full


def format_inr(amount):
    """Format amount in Indian Rupee with proper notation"""
    if amount >= 10000000:  # 1 Crore+
        return f"₹{amount/10000000:.2f} Cr"
    elif amount >= 100000:  # 1 Lakh+
        return f"₹{amount/100000:.2f} L"
    else:
        return f"₹{amount:,.2f}"


def main():
    """Main application"""
    
    # Initialize session state for active tab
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
    
    # Header
    st.markdown('<p class="main-header">💰 AI Commodity Investment Tool (India)</p>', unsafe_allow_html=True)
    st.markdown("### Smart Daily Investment Allocation for Gold & Silver - Prices in INR")
    st.markdown("---")
    
    # Sidebar
    with st.sidebar:
        # Navigation Menu
        selected_tab = st.radio(
            "",
            [0, 1, 2, 3],
            format_func=lambda x: ["📊 Current Analysis", "📅 Monthly Plan", "📈 Portfolio Tracker", "🔬 Strategy Comparison"][x],
            key='tab_nav',
            index=st.session_state.active_tab,
            label_visibility="collapsed"
        )
        st.session_state.active_tab = selected_tab
        
        st.markdown("---")
        
        # Show live exchange rate
        try:
            temp_fetcher = CommodityDataFetcher()
            st.info(f"💱 Live USD/INR: ₹{temp_fetcher.usd_to_inr:.2f}")
        except:
            pass
        
        st.markdown("---")
        
        # Monthly budget
        monthly_budget = st.number_input(
            "Monthly Investment Budget (₹)",
            min_value=100,
            max_value=10000000,
            value=config.DEFAULT_MONTHLY_BUDGET,
            step=100,
            help="Total amount you want to invest per month (in INR)"
        )
        
        # Commodity selection
        commodity = st.selectbox(
            "Select Commodity",
            ["gold", "silver"],
            help="Choose which commodity to analyze"
        )
        
        # Analysis period
        analysis_days = st.slider(
            "Analysis Period (days)",
            min_value=30,
            max_value=365,
            value=60,
            help="Historical data period for AI analysis"
        )
        
        st.markdown("---")
        
        # Strategy info
        with st.expander("📊 How It Works"):
            st.markdown("""
            **Smart DCA Strategy:**
            
            1. 🤖 **AI analyzes** price trends & volatility
            2. 📉 **Low prices** → Invest MORE (up to 2x)
            3. 📈 **High prices** → Invest LESS (down to 0.5x)
            4. 💰 **Total monthly budget** stays the same
            5. ✅ **Better averaging** = Higher returns
            
            The system uses:
            - Price percentile analysis
            - Moving averages (MA10, MA30)
            - RSI indicator
            - Bollinger Bands
            - ML trend prediction
            """)
        
        st.markdown("---")
        refresh_button = st.button("🔄 Refresh Data", use_container_width=True)
    
    # Initialize components
    fetcher = CommodityDataFetcher()
    engine = AIAnalysisEngine()
    allocator = SmartAllocator(monthly_budget)
    tracker = InvestmentTracker()
    
    # Load data
    with st.spinner(f"Loading {commodity.upper()} data..."):
        df = load_commodity_data(commodity, analysis_days)
        
        if df.empty:
            st.error(f"❌ Could not load {commodity} data. Please check your internet connection.")
            return
    
    # Generate analysis
    signal = engine.generate_investment_signal(df, analysis_days=analysis_days)
    
    # Calculate allocation summary once (needed by multiple tabs)
    allocation_summary = allocator.get_allocation_summary(signal['price_score'])
    
    # Get selected tab from sidebar
    selected_tab = st.session_state.active_tab
    
    # Show current page title prominently
    page_titles = [
        "📊 Current Market Analysis",
        "📅 AI-Predicted Monthly Investment Plan", 
        "📈 Investment Portfolio & History",
        "🔬 Smart vs Traditional Strategy Comparison"
    ]
    st.subheader(page_titles[selected_tab])
    st.markdown("---")
    
    # Display content based on selected tab
    if selected_tab == 0:
        # TAB 1: Current Analysis
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric(
                "Current Price",
                f"₹{signal['current_price']:.2f}",
                delta=f"{((signal['current_price'] - signal['mean_price']) / signal['mean_price'] * 100):.1f}% vs {signal['analysis_days']}d avg"
            )
        
        with col2:
            price_score_color = "🟢" if signal['price_score'] < 40 else "🟡" if signal['price_score'] < 60 else "🔴"
            st.metric(
                "Price Score",
                f"{price_score_color} {signal['price_score']:.1f}/100",
                help="0=Very Low (BUY MORE), 100=Very High (BUY LESS)"
            )
        
        with col3:
            st.metric(
                "Today's Allocation",
                f"₹{allocation_summary['daily_amount']:.2f}",
                delta=f"{(allocation_summary['multiplier'] - 1) * 100:.0f}% vs average"
            )
        
        with col4:
            trend_emoji = "📈" if signal['trend'] == 'up' else "📉" if signal['trend'] == 'down' else "➡️"
            st.metric(
                "AI Trend Prediction",
                f"{trend_emoji} {signal['trend'].upper()}",
                help="AI-predicted price direction for next 5 days"
            )
        
        st.markdown("---")
        
        # Recommendation box
        rec_text = signal['recommendation']
        if 'STRONG BUY' in rec_text or 'GREAT' in rec_text:
            st.success(f"### ✅ {rec_text}")
        elif 'GOOD' in rec_text or 'BUY' in rec_text:
            st.success(f"### 💚 {rec_text}")
        elif 'NEUTRAL' in rec_text or 'HOLD' in rec_text:
            st.warning(f"### ⚠️ {rec_text}")
        else:
            st.error(f"### ⛔ {rec_text}")
        
        st.markdown(f"**Rationale:** {allocation_summary['rationale']}")
        
        st.markdown("---")
        
        # Technical indicators
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("📉 Price Chart (90 days)")
            
            # Create price chart
            recent_df = df.tail(90).copy()
            
            fig = go.Figure()
            
            # Price line
            fig.add_trace(go.Scatter(
                x=recent_df.index,
                y=recent_df['Close'],
                name='Price',
                line=dict(color='#1f77b4', width=2)
            ))
            
            # Add moving averages if available
            df_with_indicators = engine.calculate_technical_indicators(df)
            recent_indicators = df_with_indicators.tail(90)
            
            if 'MA_Short' in recent_indicators.columns:
                fig.add_trace(go.Scatter(
                    x=recent_indicators.index,
                    y=recent_indicators['MA_Short'],
                    name=f'MA{config.MA_SHORT}',
                    line=dict(color='orange', width=1, dash='dash')
                ))
            
            if 'MA_Long' in recent_indicators.columns:
                fig.add_trace(go.Scatter(
                    x=recent_indicators.index,
                    y=recent_indicators['MA_Long'],
                    name=f'MA{config.MA_LONG}',
                    line=dict(color='red', width=1, dash='dash')
                ))
            
            fig.update_layout(
                height=400,
                xaxis_title="Date",
                yaxis_title=f"{commodity.upper()} Price (₹)",
                hovermode='x unified',
                showlegend=True
            )
            
            st.plotly_chart(fig, use_container_width=True)
        
        with col2:
            st.subheader("📊 Technical Indicators")
            
            # RSI gauge
            if signal['rsi']:
                fig_rsi = go.Figure(go.Indicator(
                    mode="gauge+number",
                    value=signal['rsi'],
                    title={'text': "RSI (Relative Strength Index)"},
                    gauge={
                        'axis': {'range': [0, 100]},
                        'bar': {'color': "darkblue"},
                        'steps': [
                            {'range': [0, 30], 'color': "lightgreen"},
                            {'range': [30, 70], 'color': "lightyellow"},
                            {'range': [70, 100], 'color': "lightcoral"}
                        ],
                        'threshold': {
                            'line': {'color': "red", 'width': 4},
                            'thickness': 0.75,
                            'value': signal['rsi']
                        }
                    }
                ))
                fig_rsi.update_layout(height=250)
                st.plotly_chart(fig_rsi, use_container_width=True)
                
                if signal['rsi'] < 30:
                    st.success("🟢 RSI < 30: Oversold - Good buying opportunity!")
                elif signal['rsi'] > 70:
                    st.error("🔴 RSI > 70: Overbought - Prices may be too high")
                else:
                    st.info("🟡 RSI neutral range")
            
            # Price statistics
            st.markdown(f"**{signal['analysis_days']}-Day Price Range:**")
            st.write(f"📉 Min: ₹{signal['min_price']:.2f}")
            st.write(f"📊 Mean: ₹{signal['mean_price']:.2f}")
            st.write(f"📈 Max: ₹{signal['max_price']:.2f}")
            st.write(f"💰 Current: ₹{signal['current_price']:.2f}")
            
            # Price position
            price_range = signal['max_price'] - signal['min_price']
            if price_range > 0:
                price_position = ((signal['current_price'] - signal['min_price']) / price_range) * 100
                st.progress(price_position / 100)
                st.write(f"Current price is at {price_position:.1f}% of the {signal['analysis_days']}-day range")
    
    elif selected_tab == 1:
        # TAB 2: Monthly Plan
        st.subheader(f"📅 Monthly Investment Plan - {commodity.upper()}")
        st.write(f"**Budget:** ₹{monthly_budget:,.2f} | **Daily Average:** ₹{allocator.daily_average:.2f}")
        
        # Generate AI-predicted investment plan
        st.info("🤖 Generating AI-predicted investment plan for next 22 trading days...")
        
        # Get AI price predictions
        price_predictions = engine.predict_future_prices(df, days_ahead=config.TRADING_DAYS_PER_MONTH)
        
        if price_predictions is None:
            st.warning("⚠️ Not enough historical data for accurate predictions. Need at least 60 days of data.")
            return
        
        # Calculate price scores for predicted prices
        daily_signals = []
        
        # Get historical price range
        historical_prices = df['Close'].tail(analysis_days)
        hist_min = historical_prices.min()
        hist_max = historical_prices.max()
        hist_mean = historical_prices.mean()
        hist_std = historical_prices.std()
        
        # Extract predicted prices for relative comparison
        predicted_prices_list = [p['predicted_price'] for p in price_predictions]
        pred_min = min(predicted_prices_list)
        pred_max = max(predicted_prices_list)
        
        for i, pred in enumerate(price_predictions):
            predicted_price = pred['predicted_price']
            
            # Method 1: Compare to historical range (30% weight)
            if hist_max > hist_min:
                hist_score = ((predicted_price - hist_min) / (hist_max - hist_min)) * 100
            else:
                hist_score = 50
            
            # Method 2: Compare to historical mean (40% weight)
            # Below mean = low score, above mean = high score
            deviation_from_mean = ((predicted_price - hist_mean) / hist_std) if hist_std > 0 else 0
            mean_score = 50 + (deviation_from_mean * 15)  # ±2 std dev = ±30 points
            mean_score = np.clip(mean_score, 0, 100)
            
            # Method 3: Relative position in predicted range (30% weight)
            # Shows if it's low/high compared to other predicted days
            if pred_max > pred_min:
                relative_score = ((predicted_price - pred_min) / (pred_max - pred_min)) * 100
            else:
                relative_score = 50
            
            # Ensemble score
            price_percentile = (
                0.30 * hist_score +
                0.40 * mean_score +
                0.30 * relative_score
            )
            price_percentile = np.clip(price_percentile, 0, 100)
            
            daily_signals.append({
                'date': pred['date'],
                'price': predicted_price,
                'price_score': price_percentile,
                'confidence': pred['confidence']
            })
        
        # Generate plan
        monthly_plan = allocator.generate_monthly_plan(daily_signals)
        
        # Display plan
        col1, col2 = st.columns([2, 1])
        
        with col1:
            st.markdown("**📋 AI-Predicted Daily Investment Schedule**")
            st.caption("💡 Prices are AI predictions based on historical patterns (confidence decreases over time)")
            
            # Format dataframe for display
            display_df = monthly_plan.copy()
            display_df['date'] = pd.to_datetime(display_df['date']).dt.strftime('%Y-%m-%d')
            display_df['price'] = display_df['price'].apply(lambda x: f"₹{x:.2f}")
            display_df['price_score'] = display_df['price_score'].apply(lambda x: f"{x:.1f}")
            display_df['daily_investment'] = display_df['daily_investment'].apply(lambda x: f"₹{x:.2f}")
            
            # Rename and format units column to be clear
            display_df['grams'] = display_df['units_to_buy'].apply(lambda x: f"{x:.4f}")
            
            st.dataframe(
                display_df[['date', 'price', 'price_score', 'daily_investment', 'grams']],
                use_container_width=True,
                hide_index=True
            )
        
        with col2:
            st.markdown("**📊 Plan Summary:**")
            st.metric("Total Investment", f"₹{monthly_plan['daily_investment'].sum():.2f}")
            st.metric("Total Units", f"{monthly_plan['units_to_buy'].sum():.4f}")
            st.metric("Average Price", f"₹{(monthly_plan['daily_investment'].sum() / monthly_plan['units_to_buy'].sum()):.2f}")
            st.metric("Trading Days", len(monthly_plan))
            
            st.markdown("---")
            st.markdown("**💡 Investment Range:**")
            st.write(f"Min Daily: ₹{monthly_plan['daily_investment'].min():.2f}")
            st.write(f"Max Daily: ₹{monthly_plan['daily_investment'].max():.2f}")
            st.write(f"Avg Daily: ₹{monthly_plan['daily_investment'].mean():.2f}")
        
        # Visualization
        st.markdown("---")
        st.subheader("📊 Daily Investment Distribution")
        
        fig = go.Figure()
        
        fig.add_trace(go.Bar(
            x=monthly_plan['date'],
            y=monthly_plan['daily_investment'],
            name='Daily Investment',
            marker_color='lightblue'
        ))
        
        fig.add_hline(
            y=allocator.daily_average,
            line_dash="dash",
            line_color="red",
            annotation_text="Daily Average",
            annotation_position="right"
        )
        
        fig.update_layout(
            height=400,
            xaxis_title="Date",
            yaxis_title="Investment Amount (₹)",
            showlegend=True
        )
        
        st.plotly_chart(fig, use_container_width=True)
    
    elif selected_tab == 2:
        # TAB 3: Portfolio Tracker
        st.subheader("📈 Investment Portfolio Tracker")
        
        # Add clear all button at top
        col_header1, col_header2 = st.columns([3, 1])
        with col_header2:
            if st.button("🗑️ Clear All History", type="secondary"):
                if 'confirm_clear' not in st.session_state:
                    st.session_state.confirm_clear = True
                    st.rerun()
        
        if st.session_state.get('confirm_clear', False):
            st.warning("⚠️ Are you sure you want to delete ALL investments?")
            col_conf1, col_conf2, col_conf3 = st.columns([1, 1, 2])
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
        
        # Get current prices
        gold_price = fetcher.get_gold_price()
        silver_price = fetcher.get_silver_price()
        
        if gold_price and silver_price:
            # Get overall stats
            overall_stats = tracker.get_overall_stats(gold_price, silver_price)
            
            # Display overall metrics
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric("Total Invested", f"₹{overall_stats['total_invested']:.2f}")
            
            with col2:
                st.metric("Current Value", f"₹{overall_stats['total_value']:.2f}")
            
            with col3:
                profit_color = "normal" if overall_stats['total_profit_loss'] >= 0 else "inverse"
                st.metric(
                    "Profit/Loss",
                    f"₹{overall_stats['total_profit_loss']:.2f}",
                    delta=f"{overall_stats['overall_roi']:.2f}%"
                )
            
            with col4:
                roi_emoji = "📈" if overall_stats['overall_roi'] > 0 else "📉"
                st.metric("ROI", f"{roi_emoji} {overall_stats['overall_roi']:.2f}%")
            
            st.markdown("---")
            
            # Individual commodity stats
            col1, col2 = st.columns(2)
            
            with col1:
                st.subheader("🥇 Gold")
                gold = overall_stats['gold']
                st.write(f"**Invested:** ₹{gold['total_invested']:.2f}")
                st.write(f"**Units:** {gold['total_units']:.4f}")
                st.write(f"**Avg Price:** ₹{gold['average_price']:.2f}")
                st.write(f"**Current Value:** ₹{gold['current_value']:.2f}")
                st.write(f"**P/L:** ₹{gold['profit_loss']:.2f} ({gold['roi_percent']:.2f}%)")
                st.write(f"**Investments:** {gold['investment_count']}")
            
            with col2:
                st.subheader("🥈 Silver")
                silver = overall_stats['silver']
                st.write(f"**Invested:** ₹{silver['total_invested']:.2f}")
                st.write(f"**Units:** {silver['total_units']:.4f}")
                st.write(f"**Avg Price:** ₹{silver['average_price']:.2f}")
                st.write(f"**Current Value:** ₹{silver['current_value']:.2f}")
                st.write(f"**P/L:** ₹{silver['profit_loss']:.2f} ({silver['roi_percent']:.2f}%)")
                st.write(f"**Investments:** {silver['investment_count']}")
            
            # Investment timeline
            st.markdown("---")
            st.subheader("📅 Investment History")
            
            if not tracker.history.empty:
                st.caption("💡 Click ❌ to delete individual investments")
                
                # Create a container for the table
                history_df = tracker.history.copy()
                
                # Show each investment with delete button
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
                        
                        # Display as formatted text
                        st.markdown(
                            f"**{date_str}** | "
                            f"{row['commodity'].upper()} | "
                            f"Price: ₹{row['price']:.2f} | "
                            f"Invested: ₹{row['amount_invested']:.2f} | "
                            f"Grams: {row['units_bought']:.4f}g | "
                            f"Score: {row['price_score']:.0f} | "
                            f"Strategy: {row['strategy']}"
                        )
            else:
                st.info("No investments recorded yet. Start investing using the 'Record Investment' section below!")
            
            # Add investment form
            st.markdown("---")
            st.subheader("➕ Record New Investment")
            
            with st.form("new_investment", clear_on_submit=True):
                col1, col2, col3 = st.columns(3)
                
                with col1:
                    inv_commodity = st.selectbox("Commodity", ["gold", "silver"], key="inv_commodity")
                
                with col2:
                    inv_amount = st.number_input(
                        "Amount Invested (₹)", 
                        min_value=1.0, 
                        value=1000.0,
                        step=100.0,
                        key="inv_amount"
                    )
                
                with col3:
                    inv_price = st.number_input(
                        "Price per Unit (₹)",
                        min_value=0.01,
                        value=1000.0,
                        step=0.01,
                        help="Enter the actual price you paid",
                        key="inv_price"
                    )
                
                st.info(f"💡 Current market prices: Gold ₹{gold_price:.2f}/g | Silver ₹{silver_price:.2f}/g")
                
                submitted = st.form_submit_button("💾 Record Investment", use_container_width=True)
                
                if submitted:
                    tracker.add_investment(
                        commodity=inv_commodity,
                        price=inv_price,
                        amount_invested=inv_amount,
                        price_score=signal['price_score'] if commodity == inv_commodity else 50,
                        strategy='smart'
                    )
                    st.success(f"✅ Investment recorded: ₹{inv_amount:.2f} in {inv_commodity.upper()} at ₹{inv_price:.2f}")
                    st.rerun()
        else:
            st.error("Unable to fetch current prices for portfolio valuation.")
    
    elif selected_tab == 3:
        # TAB 4: Strategy Comparison
        st.subheader("🔬 Strategy Comparison: Smart vs Traditional DCA")
        
        st.info(f"📊 Simulating different investment strategies over the past {analysis_days} days to compare performance...")
        
        # Run simulations using the same analysis period
        with st.spinner("Running simulations..."):
            smart_results = allocator.simulate_investment_strategy(df, strategy='smart', lookback_days=analysis_days)
            fixed_results = allocator.simulate_investment_strategy(df, strategy='fixed', lookback_days=analysis_days)
        
        # Display comparison
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("### 🤖 Smart Allocation (Our Strategy)")
            st.metric("Total Invested", f"₹{smart_results['total_invested']:.2f}")
            
            # Units display with commodity-specific label
            unit_label = "Grams" if commodity == "gold" else "ETF Units"
            st.metric(f"{unit_label} Acquired", f"{smart_results['total_units']:.4f}")
            
            st.metric("Average Price", f"₹{smart_results['average_price']:.2f}")
            st.metric("Current Value", f"₹{smart_results['current_value']:.2f}")
            st.metric("ROI", f"{smart_results['roi_percent']:.2f}%")
        
        with col2:
            st.markdown("### 📊 Fixed DCA (Traditional)")
            st.metric("Total Invested", f"₹{fixed_results['total_invested']:.2f}")
            
            # Units display with commodity-specific label
            unit_label = "Grams" if commodity == "gold" else "ETF Units"
            st.metric(f"{unit_label} Acquired", f"{fixed_results['total_units']:.4f}")
            
            st.metric("Average Price", f"₹{fixed_results['average_price']:.2f}")
            st.metric("Current Value", f"₹{fixed_results['current_value']:.2f}")
            st.metric("ROI", f"{fixed_results['roi_percent']:.2f}%")
        
        # Calculate improvement
        st.markdown("---")
        st.subheader("📈 Performance Advantage")
        
        price_improvement = ((fixed_results['average_price'] - smart_results['average_price']) / fixed_results['average_price'] * 100)
        units_improvement = ((smart_results['total_units'] - fixed_results['total_units']) / fixed_results['total_units'] * 100)
        roi_improvement = smart_results['roi_percent'] - fixed_results['roi_percent']
        
        col1, col2, col3 = st.columns(3)
        
        with col1:
            st.metric(
                "Better Average Price",
                f"{abs(price_improvement):.2f}%",
                delta=f"₹{fixed_results['average_price'] - smart_results['average_price']:.2f} cheaper",
                delta_color="normal" if price_improvement > 0 else "inverse"
            )
        
        with col2:
            unit_label = "grams" if commodity == "gold" else "units"
            st.metric(
                f"More {unit_label.title()} Acquired",
                f"+{units_improvement:.2f}%",
                delta=f"{smart_results['total_units'] - fixed_results['total_units']:.4f} more {unit_label}"
            )
        
        with col3:
            st.metric(
                "ROI Advantage",
                f"+{roi_improvement:.2f}%",
                delta="Better returns" if roi_improvement > 0 else "Similar returns"
            )
        
        if price_improvement > 0:
            st.success(f"✅ **Smart Allocation achieves {abs(price_improvement):.2f}% better average price!**")
        
        # Daily investment comparison chart
        st.markdown("---")
        st.subheader("📊 Daily Investment Comparison")
        
        fig = go.Figure()
        
        # Use date column instead of index for x-axis
        fig.add_trace(go.Scatter(
            x=list(range(1, len(smart_results['plan']) + 1)),
            y=smart_results['plan']['daily_investment'],
            name='Smart Allocation',
            line=dict(color='blue', width=2),
            mode='lines+markers'
        ))
        
        fig.add_trace(go.Scatter(
            x=list(range(1, len(fixed_results['plan']) + 1)),
            y=fixed_results['plan']['daily_investment'],
            name='Fixed DCA',
            line=dict(color='gray', width=2, dash='dash'),
            mode='lines+markers'
        ))
        
        fig.update_layout(
            height=400,
            xaxis_title="Trading Day",
            yaxis_title="Daily Investment (₹)",
            showlegend=True,
            hovermode='x unified',
            yaxis=dict(tickformat=',.0f')
        )
        
        st.plotly_chart(fig, use_container_width=True)
        
        st.markdown("""
        **Key Insights:**
        - 🤖 Smart allocation invests MORE when prices are LOW
        - 📉 This results in more units acquired at better average price
        - 💰 Better cost averaging leads to improved returns
        - 📊 Same monthly budget, smarter distribution
        """)
    
    # Footer
    st.markdown("---")
    st.markdown("""
    <div style='text-align: center; color: gray; padding: 1rem;'>
        <p>💡 <b>Disclaimer:</b> This tool is for educational purposes. Commodity investments carry risks. 
        Always do your own research and consult with financial advisors.</p>
        <p>Data provided by Yahoo Finance API | Prices update every 5 minutes</p>
    </div>
    """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
