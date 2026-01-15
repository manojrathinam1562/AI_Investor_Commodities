"""
AI Analysis Engine - Analyzes price trends and generates investment signals
"""
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestRegressor
import config


class AIAnalysisEngine:
    """AI-powered analysis for commodity price trends and investment signals"""
    
    def __init__(self):
        self.scaler = StandardScaler()
        
    def calculate_technical_indicators(self, df):
        """
        Calculate technical indicators for price analysis
        
        Args:
            df: DataFrame with OHLCV data
            
        Returns:
            DataFrame with added technical indicators
        """
        df = df.copy()
        
        # Moving Averages
        df['MA_Short'] = df['Close'].rolling(window=config.MA_SHORT).mean()
        df['MA_Long'] = df['Close'].rolling(window=config.MA_LONG).mean()
        
        # Rate of Change
        df['ROC'] = df['Close'].pct_change(periods=10) * 100
        
        # Volatility (Standard Deviation)
        df['Volatility'] = df['Close'].rolling(window=20).std()
        
        # Relative Strength Index (RSI)
        df['RSI'] = self.calculate_rsi(df['Close'])
        
        # Bollinger Bands
        df['BB_Middle'] = df['Close'].rolling(window=20).mean()
        bb_std = df['Close'].rolling(window=20).std()
        df['BB_Upper'] = df['BB_Middle'] + (bb_std * 2)
        df['BB_Lower'] = df['BB_Middle'] - (bb_std * 2)
        
        # Price momentum
        df['Momentum'] = df['Close'] - df['Close'].shift(10)
        
        return df
    
    def calculate_rsi(self, prices, period=14):
        """Calculate Relative Strength Index"""
        delta = prices.diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
        
        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))
        return rsi
    
    def calculate_price_score(self, df, lookback_days=None):
        """
        Calculate a price score indicating if current price is high or low
        Score: 0-100, where 0 = very low price (BUY MORE), 100 = very high price (BUY LESS)
        
        Args:
            df: DataFrame with price data and indicators
            lookback_days: Days to consider for price analysis
            
        Returns:
            Price score (0-100)
        """
        if lookback_days is None:
            lookback_days = config.PRICE_PERCENTILE_WINDOW
            
        if df.empty or len(df) < lookback_days:
            return 50  # Neutral score if insufficient data
        
        recent_df = df.tail(lookback_days).copy()
        current_price = df['Close'].iloc[-1]
        
        # 1. Percentile Score (40% weight)
        price_percentile = (recent_df['Close'] < current_price).sum() / len(recent_df) * 100
        
        # 2. Moving Average Score (30% weight)
        ma_short = df['MA_Short'].iloc[-1] if 'MA_Short' in df else current_price
        ma_long = df['MA_Long'].iloc[-1] if 'MA_Long' in df else current_price
        
        # If price is below both MAs, it's a buy signal (low score)
        if pd.notna(ma_short) and pd.notna(ma_long):
            if current_price < ma_short and current_price < ma_long:
                ma_score = 20  # Strong buy signal
            elif current_price > ma_short and current_price > ma_long:
                ma_score = 80  # Strong sell signal
            else:
                ma_score = 50  # Neutral
        else:
            ma_score = 50
        
        # 3. RSI Score (20% weight)
        rsi = df['RSI'].iloc[-1] if 'RSI' in df and pd.notna(df['RSI'].iloc[-1]) else 50
        # RSI < 30 = oversold (buy), RSI > 70 = overbought (don't buy)
        if rsi < 30:
            rsi_score = 20
        elif rsi > 70:
            rsi_score = 80
        else:
            rsi_score = rsi * 0.7  # Scale to 0-70
        
        # 4. Bollinger Bands Score (10% weight)
        bb_score = 50
        if 'BB_Lower' in df and 'BB_Upper' in df:
            bb_lower = df['BB_Lower'].iloc[-1]
            bb_upper = df['BB_Upper'].iloc[-1]
            if pd.notna(bb_lower) and pd.notna(bb_upper):
                bb_range = bb_upper - bb_lower
                if bb_range > 0:
                    bb_position = (current_price - bb_lower) / bb_range * 100
                    bb_score = bb_position
        
        # Weighted combination
        final_score = (
            price_percentile * 0.40 +
            ma_score * 0.30 +
            rsi_score * 0.20 +
            bb_score * 0.10
        )
        
        return np.clip(final_score, 0, 100)
    
    def predict_trend(self, df, days_ahead=5):
        """
        Predict price trend using simple ML model
        
        Args:
            df: DataFrame with price data
            days_ahead: Days to predict ahead
            
        Returns:
            Predicted trend direction ('up', 'down', 'neutral')
        """
        if len(df) < 30:
            return 'neutral'
        
        try:
            # Prepare features
            df_features = df[['Close', 'Volume']].copy()
            df_features['Returns'] = df_features['Close'].pct_change()
            df_features['Volatility'] = df_features['Returns'].rolling(window=10).std()
            df_features = df_features.dropna()
            
            if len(df_features) < 20:
                return 'neutral'
            
            # Create target (future returns)
            df_features['Target'] = df_features['Close'].shift(-days_ahead) / df_features['Close'] - 1
            df_features = df_features.dropna()
            
            if len(df_features) < 20:
                return 'neutral'
            
            # Train simple model
            X = df_features[['Returns', 'Volatility']].values
            y = df_features['Target'].values
            
            model = RandomForestRegressor(n_estimators=50, max_depth=5, random_state=42)
            model.fit(X[:-1], y[:-1])
            
            # Predict
            prediction = model.predict(X[-1:])
            
            if prediction[0] > 0.02:
                return 'up'
            elif prediction[0] < -0.02:
                return 'down'
            else:
                return 'neutral'
                
        except Exception as e:
            print(f"Trend prediction error: {e}")
            return 'neutral'
    
    def predict_future_prices(self, df, days_ahead=22):
        """
        Predict future prices using ensemble of methods
        
        Args:
            df: Historical price DataFrame
            days_ahead: Number of days to forecast
            
        Returns:
            List of dictionaries with date, predicted_price, confidence
        """
        if len(df) < 60:
            return None
        
        try:
            # Calculate technical features
            df_features = df[['Close', 'Volume']].copy()
            df_features['Returns'] = df_features['Close'].pct_change()
            df_features['MA_7'] = df_features['Close'].rolling(window=7).mean()
            df_features['MA_14'] = df_features['Close'].rolling(window=14).mean()
            df_features['MA_30'] = df_features['Close'].rolling(window=30).mean()
            df_features['Volatility'] = df_features['Returns'].rolling(window=10).std()
            df_features['Momentum'] = df_features['Close'] - df_features['Close'].shift(5)
            df_features = df_features.dropna()
            
            if len(df_features) < 30:
                return None
            
            # Get current values
            current_price = df_features['Close'].iloc[-1]
            recent_volatility = df_features['Volatility'].iloc[-1]
            ma_trend = (df_features['MA_7'].iloc[-1] - df_features['MA_30'].iloc[-1]) / df_features['MA_30'].iloc[-1]
            
            # Method 1: Linear trend extrapolation
            recent_prices = df_features['Close'].tail(14).values
            x = np.arange(len(recent_prices))
            z = np.polyfit(x, recent_prices, 1)
            trend_slope = z[0]
            
            # Method 2: Moving average momentum
            ma_velocity = (df_features['MA_7'].iloc[-1] - df_features['MA_7'].iloc[-5]) / 5
            
            # Method 3: Mean reversion (assume prices revert to 30-day MA)
            ma_30_target = df_features['MA_30'].iloc[-1]
            reversion_factor = 0.1  # 10% reversion per day
            
            predictions = []
            from datetime import date, timedelta
            
            for day in range(1, days_ahead + 1):
                # Skip weekends
                target_date = date.today() + timedelta(days=day)
                if target_date.weekday() >= 5:  # Saturday or Sunday
                    continue
                
                # Ensemble prediction
                # Weight: 40% trend, 30% MA momentum, 30% mean reversion
                trend_pred = current_price + (trend_slope * day)
                ma_pred = current_price + (ma_velocity * day)
                reversion_pred = current_price + (ma_30_target - current_price) * (1 - (1 - reversion_factor) ** day)
                
                predicted_price = (
                    0.40 * trend_pred +
                    0.30 * ma_pred +
                    0.30 * reversion_pred
                )
                
                # Add slight volatility-based uncertainty (prices don't move in straight lines)
                # Uncertainty increases with forecast horizon
                uncertainty = recent_volatility * current_price * np.sqrt(day) * 0.5
                
                # Calculate confidence (decreases with time)
                confidence = max(50, 95 - (day * 2))  # Start at 95%, decrease 2% per day
                
                predictions.append({
                    'date': target_date,
                    'predicted_price': predicted_price,
                    'uncertainty': uncertainty,
                    'confidence': confidence,
                    'price_lower': predicted_price - uncertainty,
                    'price_upper': predicted_price + uncertainty
                })
                
                if len(predictions) >= days_ahead:
                    break
            
            return predictions
            
        except Exception as e:
            print(f"Price prediction error: {e}")
            return None
        except Exception as e:
            print(f"Prediction error: {e}")
            return 'neutral'
    
    def generate_investment_signal(self, df, analysis_days=None):
        """
        Generate investment signal with detailed metrics
        
        Args:
            df: DataFrame with price data
            analysis_days: Number of days for price statistics (default from config)
            
        Returns:
            Dictionary with investment signal and metrics
        """
        if analysis_days is None:
            analysis_days = config.PRICE_PERCENTILE_WINDOW
            
        # Add technical indicators
        df_analyzed = self.calculate_technical_indicators(df)
        
        # Calculate price score
        price_score = self.calculate_price_score(df_analyzed)
        
        # Predict trend
        trend = self.predict_trend(df)
        
        # Get current price and statistics
        current_price = df['Close'].iloc[-1]
        recent_prices = df['Close'].tail(analysis_days)
        
        signal = {
            'current_price': current_price,
            'price_score': price_score,  # 0-100 (0=very low, 100=very high)
            'trend': trend,
            'rsi': df_analyzed['RSI'].iloc[-1] if 'RSI' in df_analyzed else None,
            'volatility': df_analyzed['Volatility'].iloc[-1] if 'Volatility' in df_analyzed else None,
            'ma_short': df_analyzed['MA_Short'].iloc[-1] if 'MA_Short' in df_analyzed else None,
            'ma_long': df_analyzed['MA_Long'].iloc[-1] if 'MA_Long' in df_analyzed else None,
            'analysis_days': analysis_days,
            'min_price': recent_prices.min(),
            'max_price': recent_prices.max(),
            'mean_price': recent_prices.mean(),
        }
        
        # Investment recommendation
        if price_score < 30:
            signal['recommendation'] = 'STRONG BUY - Price is LOW'
        elif price_score < 45:
            signal['recommendation'] = 'BUY - Price is below average'
        elif price_score < 55:
            signal['recommendation'] = 'HOLD - Price is neutral'
        elif price_score < 70:
            signal['recommendation'] = 'REDUCE - Price is above average'
        else:
            signal['recommendation'] = 'MINIMAL - Price is HIGH'
        
        return signal


if __name__ == "__main__":
    # Test the analysis engine
    from data_fetcher import CommodityDataFetcher
    
    fetcher = CommodityDataFetcher()
    engine = AIAnalysisEngine()
    
    print("Analyzing Gold...")
    gold_df = fetcher.get_gold_data(days=180)
    gold_signal = engine.generate_investment_signal(gold_df)
    
    print(f"\nGold Analysis:")
    print(f"  Current Price: ${gold_signal['current_price']:.2f}")
    print(f"  Price Score: {gold_signal['price_score']:.1f}/100")
    print(f"  Trend: {gold_signal['trend']}")
    print(f"  RSI: {gold_signal['rsi']:.1f}" if gold_signal['rsi'] else "  RSI: N/A")
    print(f"  Recommendation: {gold_signal['recommendation']}")
    
    print("\n" + "="*50)
    
    print("\nAnalyzing Silver...")
    silver_df = fetcher.get_silver_data(days=180)
    silver_signal = engine.generate_investment_signal(silver_df)
    
    print(f"\nSilver Analysis:")
    print(f"  Current Price: ${silver_signal['current_price']:.2f}")
    print(f"  Price Score: {silver_signal['price_score']:.1f}/100")
    print(f"  Trend: {silver_signal['trend']}")
    print(f"  RSI: {silver_signal['rsi']:.1f}" if silver_signal['rsi'] else "  RSI: N/A")
    print(f"  Recommendation: {silver_signal['recommendation']}")
