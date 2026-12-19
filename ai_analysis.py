"""
AI Analysis Engine - Analyzes price trends and generates investment signals
"""
import logging

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

import config

logger = logging.getLogger(__name__)

INDICATOR_COLUMNS = ('MA_Short', 'MA_Long', 'RSI', 'BB_Lower', 'BB_Upper')
FORECAST_MIN_HISTORY = 60  # Closing prices needed before the forecast runs
FORECAST_BAND_Z = 1.96  # Width of the forecast band: about 95% if daily returns were normal


def _percentile_of_last(window):
    """Share of earlier prices in the window that are below the last one (0-100)."""
    if len(window) < 2:
        return np.nan
    return float((window[:-1] < window[-1]).mean() * 100)


def forecast_path(close, steps):
    """
    Forecast the next ``steps`` closing prices from a price history.

    Blends three simple projections: the straight-line trend of the last 14
    closes (40%), the recent slope of the 7-day average (30%) and a pull
    towards the 30-day average (30%). One step is one trading day.

    Args:
        close: Series or array of closing prices, oldest first
        steps: Number of trading days to forecast

    Returns:
        (predicted prices, one-standard-deviation uncertainty) as numpy
        arrays of length ``steps``, or None if there is too little history
    """
    close = pd.Series(np.asarray(close, dtype=float)).dropna()
    if len(close) < FORECAST_MIN_HISTORY or steps < 1:
        return None

    current = close.iloc[-1]
    returns = close.pct_change()
    ma_7 = close.rolling(7).mean()
    ma_30 = close.rolling(30).mean()
    volatility = returns.rolling(10).std().iloc[-1]
    if not np.isfinite(volatility):
        volatility = 0.0

    recent = close.tail(14).to_numpy()
    trend_slope = np.polyfit(np.arange(len(recent)), recent, 1)[0]
    ma_velocity = (ma_7.iloc[-1] - ma_7.iloc[-6]) / 5
    ma_30_target = ma_30.iloc[-1]
    reversion_factor = 0.1  # Close 10% of the gap to the 30-day average each day

    h = np.arange(1, steps + 1)
    trend_pred = current + trend_slope * h
    ma_pred = current + ma_velocity * h
    reversion_pred = current + (ma_30_target - current) * (1 - (1 - reversion_factor) ** h)
    predicted = 0.40 * trend_pred + 0.30 * ma_pred + 0.30 * reversion_pred
    sigma = volatility * current * np.sqrt(h)
    return predicted, sigma


class AIAnalysisEngine:
    """AI-powered analysis for commodity price trends and investment signals"""

    def calculate_technical_indicators(self, df):
        """
        Calculate technical indicators for price analysis

        Args:
            df: DataFrame with at least a Close column

        Returns:
            DataFrame with added technical indicators
        """
        df = df.copy()
        close = df['Close']

        df['MA_Short'] = close.rolling(window=config.MA_SHORT).mean()
        df['MA_Long'] = close.rolling(window=config.MA_LONG).mean()
        df['ROC'] = close.pct_change(periods=10) * 100
        df['Volatility'] = close.rolling(window=20).std()
        df['RSI'] = self.calculate_rsi(close)

        df['BB_Middle'] = close.rolling(window=20).mean()
        bb_std = close.rolling(window=20).std()
        df['BB_Upper'] = df['BB_Middle'] + (bb_std * 2)
        df['BB_Lower'] = df['BB_Middle'] - (bb_std * 2)

        df['Momentum'] = close - close.shift(10)
        return df

    def calculate_rsi(self, prices, period=14):
        """Calculate Relative Strength Index (simple-average version)"""
        delta = prices.diff()
        gain = delta.clip(lower=0).rolling(window=period).mean()
        loss = (-delta.clip(upper=0)).rolling(window=period).mean()

        rsi = 100 - (100 / (1 + gain / loss))
        # Only gains in the window: RSI is 100. No moves at all: undefined (NaN).
        rsi = rsi.where(loss != 0, np.where(gain > 0, 100.0, np.nan))
        return rsi

    def price_score_components(self, df, lookback_days=None):
        """
        Price score for every day, with the parts it is made of.

        Every value uses only prices up to and including that day, so the
        same numbers can be used for today's signal and for backtests.

        Args:
            df: DataFrame with a Close column (indicators are added if missing)
            lookback_days: Window for the percentile part (default from config)

        Returns:
            DataFrame with columns percentile, moving_average, rsi, bollinger
            (each 0-100) and score (0 = very low price, buy more; 100 = very
            high price, buy less). Days with fewer than
            ``config.MIN_SCORE_HISTORY`` prices score a neutral 50.
        """
        if lookback_days is None:
            lookback_days = config.PRICE_PERCENTILE_WINDOW
        lookback_days = max(int(lookback_days), 2)

        if df.empty:
            return pd.DataFrame(columns=['percentile', 'moving_average', 'rsi', 'bollinger', 'score'])

        if not all(col in df.columns for col in INDICATOR_COLUMNS):
            df = self.calculate_technical_indicators(df)

        close = df['Close'].astype(float)
        min_periods = min(config.MIN_SCORE_HISTORY, lookback_days)

        # 1. Where today's price sits among the last `lookback_days` prices
        percentile = close.rolling(lookback_days, min_periods=min_periods).apply(_percentile_of_last, raw=True)

        # 2. Below both moving averages = cheap, above both = expensive
        ma_short, ma_long = df['MA_Short'], df['MA_Long']
        ma_score = pd.Series(
            np.select(
                [(close < ma_short) & (close < ma_long), (close > ma_short) & (close > ma_long)],
                [20.0, 80.0],
                default=50.0,
            ),
            index=df.index,
        ).where(ma_short.notna() & ma_long.notna(), 50.0)

        # 3. RSI is already on a 0-100 scale (low = oversold = cheap)
        rsi_score = df['RSI'].clip(0, 100).fillna(50.0)

        # 4. Position inside the Bollinger Bands (lower band = 0, upper band = 100)
        band_width = df['BB_Upper'] - df['BB_Lower']
        bb_score = ((close - df['BB_Lower']) / band_width * 100).where(band_width > 0)
        bb_score = bb_score.clip(0, 100).fillna(50.0)

        w = config.SCORE_WEIGHTS
        score = (
            percentile * w['percentile']
            + ma_score * w['moving_average']
            + rsi_score * w['rsi']
            + bb_score * w['bollinger']
        ).clip(0, 100)
        score = score.where(percentile.notna(), 50.0)

        return pd.DataFrame({
            'percentile': percentile.fillna(50.0),
            'moving_average': ma_score,
            'rsi': rsi_score,
            'bollinger': bb_score,
            'score': score,
        }, index=df.index)

    def price_score_series(self, df, lookback_days=None):
        """Price score (0-100) for every day; see ``price_score_components``."""
        return self.price_score_components(df, lookback_days)['score']

    def calculate_price_score(self, df, lookback_days=None):
        """
        Price score for the latest day.
        Score: 0-100, where 0 = very low price (BUY MORE), 100 = very high price (BUY LESS)
        """
        scores = self.price_score_series(df, lookback_days)
        return float(scores.iloc[-1]) if len(scores) else 50.0

    def predict_trend(self, df, days_ahead=5):
        """
        Experimental: guess the price direction over the next ``days_ahead``
        trading days with a small random forest on recent returns and volatility.

        Returns:
            'up', 'down' or 'neutral'
        """
        if len(df) < 30:
            return 'neutral'

        try:
            close = df['Close'].astype(float)
            features = pd.DataFrame({'Returns': close.pct_change()}, index=df.index)
            features['Volatility'] = features['Returns'].rolling(window=10).std()
            features['Target'] = close.shift(-days_ahead) / close - 1
            features = features.dropna(subset=['Returns', 'Volatility'])

            # Train on days whose outcome is known, predict from the latest day.
            train = features.dropna(subset=['Target'])
            if len(train) < 20:
                return 'neutral'

            model = RandomForestRegressor(n_estimators=50, max_depth=5, random_state=42)
            model.fit(train[['Returns', 'Volatility']].to_numpy(), train['Target'].to_numpy())
            prediction = model.predict(features[['Returns', 'Volatility']].iloc[[-1]].to_numpy())[0]

            if prediction > 0.02:
                return 'up'
            if prediction < -0.02:
                return 'down'
            return 'neutral'
        except Exception as e:
            logger.warning("Trend prediction error: %s", e)
            return 'neutral'

    def predict_future_prices(self, df, days_ahead=22):
        """
        Forecast the next ``days_ahead`` trading days (weekdays after the last price).

        Returns:
            List of dictionaries with date, predicted_price, uncertainty (one
            standard deviation), price_lower and price_upper (a band of about
            95%), or None if there is too little history
        """
        result = forecast_path(df['Close'], days_ahead)
        if result is None:
            return None
        predicted, sigma = result

        last_date = pd.Timestamp(df.index[-1]).normalize()
        dates = pd.bdate_range(last_date + pd.Timedelta(days=1), periods=days_ahead)

        return [
            {
                'date': date.date(),
                'predicted_price': float(price),
                'uncertainty': float(s),
                'price_lower': float(price - FORECAST_BAND_Z * s),
                'price_upper': float(price + FORECAST_BAND_Z * s),
            }
            for date, price, s in zip(dates, predicted, sigma)
        ]

    def evaluate_forecast(self, df, horizon=22, step=5, max_origins=100):
        """
        Check the forecast against the simplest guess: "the price stays where it is".

        Replays the forecast from past days (every ``step`` trading days, most
        recent ``max_origins`` of them) and compares its error ``horizon``
        trading days later with the error of the no-change guess.

        Returns:
            Dictionary with n_tests, forecast_error_pct and naive_error_pct
            (mean absolute error as % of price), forecast_wins_pct (share of
            tests where the forecast was closer), direction_hit_pct (share of
            tests where it got the direction right) and beats_naive; or None
            if there is too little history
        """
        close = df['Close'].astype(float).dropna().to_numpy()
        first_origin = FORECAST_MIN_HISTORY - 1
        last_origin = len(close) - 1 - horizon
        if last_origin < first_origin:
            return None

        origins = list(range(last_origin, first_origin - 1, -step))[:max_origins]
        forecast_errors, naive_errors, wins, direction_hits = [], [], [], []
        for t in origins:
            window = close[max(0, t + 1 - 2 * FORECAST_MIN_HISTORY):t + 1]
            result = forecast_path(window, horizon)
            if result is None:
                continue
            predicted = result[0][-1]
            current, actual = close[t], close[t + horizon]
            forecast_err = abs(predicted - actual) / actual * 100
            naive_err = abs(current - actual) / actual * 100
            forecast_errors.append(forecast_err)
            naive_errors.append(naive_err)
            wins.append(forecast_err < naive_err)
            direction_hits.append(np.sign(predicted - current) == np.sign(actual - current))

        if not forecast_errors:
            return None

        forecast_error = float(np.mean(forecast_errors))
        naive_error = float(np.mean(naive_errors))
        return {
            'n_tests': len(forecast_errors),
            'horizon': horizon,
            'forecast_error_pct': forecast_error,
            'naive_error_pct': naive_error,
            'forecast_wins_pct': float(np.mean(wins) * 100),
            'direction_hit_pct': float(np.mean(direction_hits) * 100),
            'beats_naive': forecast_error < naive_error,
        }

    def generate_investment_signal(self, df, analysis_days=None):
        """
        Generate investment signal with detailed metrics

        Args:
            df: DataFrame with price history. Pass more history than
                ``analysis_days`` so the moving averages and RSI are warmed up.
            analysis_days: Window for the price percentile and price statistics

        Returns:
            Dictionary with investment signal and metrics
        """
        if analysis_days is None:
            analysis_days = config.PRICE_PERCENTILE_WINDOW

        df_analyzed = self.calculate_technical_indicators(df)
        components = self.price_score_components(df_analyzed, lookback_days=analysis_days)
        latest = components.iloc[-1]
        price_score = float(latest['score'])

        current_price = df['Close'].iloc[-1]
        recent_prices = df['Close'].tail(analysis_days)

        signal = {
            'current_price': current_price,
            'price_date': pd.Timestamp(df.index[-1]),
            'price_score': price_score,  # 0-100 (0=very low, 100=very high)
            'score_components': {
                'percentile': float(latest['percentile']),
                'moving_average': float(latest['moving_average']),
                'rsi': float(latest['rsi']),
                'bollinger': float(latest['bollinger']),
            },
            'trend': self.predict_trend(df),
            'rsi': df_analyzed['RSI'].iloc[-1],
            'volatility': df_analyzed['Volatility'].iloc[-1],
            'ma_short': df_analyzed['MA_Short'].iloc[-1],
            'ma_long': df_analyzed['MA_Long'].iloc[-1],
            'analysis_days': analysis_days,
            'min_price': recent_prices.min(),
            'max_price': recent_prices.max(),
            'mean_price': recent_prices.mean(),
        }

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
    from data_fetcher import CommodityDataFetcher

    fetcher = CommodityDataFetcher()
    engine = AIAnalysisEngine()

    for name in ('gold', 'silver'):
        df = fetcher.get_commodity_data(name, days=config.ANALYSIS_HISTORY_DAYS)
        if df.empty:
            print(f"No {name} data")
            continue
        sig = engine.generate_investment_signal(df, analysis_days=config.DEFAULT_ANALYSIS_DAYS)
        print(f"\n{name.title()} Analysis:")
        print(f"  Current Price: ₹{sig['current_price']:.2f}/g")
        print(f"  Price Score: {sig['price_score']:.1f}/100")
        print(f"  Trend (experimental): {sig['trend']}")
        print(f"  Recommendation: {sig['recommendation']}")
