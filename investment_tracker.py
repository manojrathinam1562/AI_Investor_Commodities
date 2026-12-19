"""
Investment Tracker - Records and manages investment history
"""
import pandas as pd
import os
from datetime import datetime
import config

DEFAULT_CHANNEL = 'physical'


class InvestmentTracker:
    """Tracks investment history and calculates performance"""
    
    def __init__(self, history_file=None):
        """
        Initialize tracker
        
        Args:
            history_file: Path to CSV file for storing history
        """
        if history_file is None:
            history_file = config.INVESTMENT_HISTORY_FILE
        
        self.history_file = history_file
        self.history = self._load_history()
        
    def _load_history(self):
        """Load investment history from file"""
        if os.path.exists(self.history_file):
            try:
                df = pd.read_csv(self.history_file, parse_dates=['date'])
                # Records from before channels existed were physical/COMEX-priced grams
                if 'channel' not in df.columns:
                    df['channel'] = DEFAULT_CHANNEL
                df['channel'] = df['channel'].fillna(DEFAULT_CHANNEL)
                return df
            except Exception as e:
                print(f"Error loading history: {e}")
                return self._create_empty_history()
        else:
            return self._create_empty_history()
    
    def _create_empty_history(self):
        """Create empty history DataFrame"""
        return pd.DataFrame(columns=[
            'date', 'commodity', 'price', 'amount_invested',
            'units_bought', 'price_score', 'strategy', 'channel'
        ])
    
    def _save_history(self):
        """Save history to file"""
        try:
            # Create directory if it doesn't exist
            os.makedirs(os.path.dirname(self.history_file), exist_ok=True)
            self.history.to_csv(self.history_file, index=False)
        except Exception as e:
            print(f"Error saving history: {e}")
    
    def delete_investment(self, index):
        """
        Delete an investment by index
        
        Args:
            index: Row index to delete
        """
        try:
            if 0 <= index < len(self.history):
                self.history = self.history.drop(index).reset_index(drop=True)
                self._save_history()
                return True
            return False
        except Exception as e:
            print(f"Error deleting investment: {e}")
            return False
    
    def clear_all_investments(self):
        """Clear all investment history"""
        self.history = self._create_empty_history()
        self._save_history()
    
    def add_investment(self, commodity, price, amount_invested, price_score, strategy='smart',
                       channel=DEFAULT_CHANNEL, units=None, date=None):
        """
        Record a new investment

        Args:
            commodity: 'gold' or 'silver'
            price: Price paid per gram or ETF unit
            amount_invested: Rupees paid in total, including charges
            price_score: Price score at time of investment
            strategy: Investment strategy used
            channel: How it was bought: 'physical', 'digital' or 'etf'
            units: Grams or units bought (default: amount_invested / price)
            date: When it was bought (default: now)
        """
        if units is None:
            units = amount_invested / price if price > 0 else 0

        new_entry = pd.DataFrame([{
            'date': pd.Timestamp(date) if date is not None else datetime.now(),
            'commodity': commodity,
            'price': price,
            'amount_invested': amount_invested,
            'units_bought': units,
            'price_score': price_score,
            'strategy': strategy,
            'channel': channel,
        }])
        
        self.history = pd.concat([self.history, new_entry], ignore_index=True)
        self._save_history()
    
    def get_commodity_stats(self, commodity, current_price):
        """
        Get statistics for a specific commodity
        
        Args:
            commodity: 'gold' or 'silver'
            current_price: Current market price
            
        Returns:
            Dictionary with statistics
        """
        commodity_history = self.history[self.history['commodity'] == commodity]
        
        if commodity_history.empty:
            return {
                'total_invested': 0,
                'total_units': 0,
                'average_price': 0,
                'current_value': 0,
                'profit_loss': 0,
                'roi_percent': 0,
                'investment_count': 0
            }
        
        total_invested = commodity_history['amount_invested'].sum()
        total_units = commodity_history['units_bought'].sum()
        average_price = total_invested / total_units if total_units > 0 else 0
        current_value = total_units * current_price
        profit_loss = current_value - total_invested
        roi_percent = (profit_loss / total_invested * 100) if total_invested > 0 else 0
        
        return {
            'total_invested': total_invested,
            'total_units': total_units,
            'average_price': average_price,
            'current_value': current_value,
            'profit_loss': profit_loss,
            'roi_percent': roi_percent,
            'investment_count': len(commodity_history)
        }
    
    def get_overall_stats(self, gold_price, silver_price):
        """
        Get overall portfolio statistics
        
        Args:
            gold_price: Current gold price
            silver_price: Current silver price
            
        Returns:
            Dictionary with overall stats
        """
        gold_stats = self.get_commodity_stats('gold', gold_price)
        silver_stats = self.get_commodity_stats('silver', silver_price)
        
        total_invested = gold_stats['total_invested'] + silver_stats['total_invested']
        total_value = gold_stats['current_value'] + silver_stats['current_value']
        total_profit_loss = gold_stats['profit_loss'] + silver_stats['profit_loss']
        overall_roi = (total_profit_loss / total_invested * 100) if total_invested > 0 else 0
        
        return {
            'total_invested': total_invested,
            'total_value': total_value,
            'total_profit_loss': total_profit_loss,
            'overall_roi': overall_roi,
            'gold': gold_stats,
            'silver': silver_stats
        }
    
    def get_holdings(self, value_per_unit):
        """
        Holdings grouped by metal and channel, valued at what they would fetch today.

        Args:
            value_per_unit: Function (commodity, channel) -> rupees one gram or
                unit would fetch if sold today, or None if unknown

        Returns:
            DataFrame with commodity, channel, investments, invested, quantity,
            average_price, value, profit_loss and roi_percent (value and the
            numbers derived from it are NaN when the price is unknown)
        """
        columns = ['commodity', 'channel', 'investments', 'invested', 'quantity',
                   'average_price', 'value', 'profit_loss', 'roi_percent']
        if self.history.empty:
            return pd.DataFrame(columns=columns)

        df = self.history.copy()
        df['channel'] = df['channel'].fillna(DEFAULT_CHANNEL)
        df['amount_invested'] = pd.to_numeric(df['amount_invested'], errors='coerce')
        df['units_bought'] = pd.to_numeric(df['units_bought'], errors='coerce')

        rows = []
        for (commodity, channel), group in df.groupby(['commodity', 'channel'], sort=True):
            invested = group['amount_invested'].sum()
            quantity = group['units_bought'].sum()
            unit_value = value_per_unit(commodity, channel)
            value = quantity * unit_value if unit_value is not None else float('nan')
            rows.append({
                'commodity': commodity,
                'channel': channel,
                'investments': len(group),
                'invested': invested,
                'quantity': quantity,
                'average_price': invested / quantity if quantity > 0 else float('nan'),
                'value': value,
                'profit_loss': value - invested,
                'roi_percent': (value - invested) / invested * 100 if invested > 0 else float('nan'),
            })
        return pd.DataFrame(rows, columns=columns)

    def spent_in_month(self, when=None, commodity=None):
        """
        Total amount recorded in the calendar month containing ``when``.

        Args:
            when: Any date in the month (default: today)
            commodity: Only count this commodity (default: all)
        """
        if self.history.empty:
            return 0.0
        month = pd.Timestamp(when or datetime.now()).to_period('M')
        df = self.history
        dates = pd.to_datetime(df['date'], errors='coerce')
        mask = dates.dt.to_period('M') == month
        if commodity:
            mask &= df['commodity'] == commodity
        return float(pd.to_numeric(df.loc[mask, 'amount_invested'], errors='coerce').sum())

    def get_investment_timeline(self, commodity=None):
        """
        Get investment timeline
        
        Args:
            commodity: Filter by commodity (None for all)
            
        Returns:
            DataFrame with investment timeline
        """
        if commodity:
            return self.history[self.history['commodity'] == commodity].copy()
        return self.history.copy()
    
    def get_monthly_summary(self):
        """Get summary grouped by month"""
        if self.history.empty:
            return pd.DataFrame()
        
        df = self.history.copy()
        df['month'] = pd.to_datetime(df['date']).dt.to_period('M')
        
        summary = df.groupby(['month', 'commodity']).agg({
            'amount_invested': 'sum',
            'units_bought': 'sum',
            'price': 'mean'
        }).reset_index()
        
        summary['average_price'] = summary['amount_invested'] / summary['units_bought']
        
        return summary
    
    def clear_history(self):
        """Clear all investment history"""
        self.history = self._create_empty_history()
        self._save_history()


if __name__ == "__main__":
    # Test tracker
    tracker = InvestmentTracker()
    
    # Simulate some investments
    print("Adding test investments...")
    tracker.add_investment('gold', 2050, 150, 35, 'smart')
    tracker.add_investment('gold', 2080, 100, 65, 'smart')
    tracker.add_investment('silver', 25.5, 200, 40, 'smart')
    
    print("\nGold Statistics:")
    gold_stats = tracker.get_commodity_stats('gold', current_price=2100)
    for key, value in gold_stats.items():
        if 'percent' in key or 'roi' in key:
            print(f"  {key}: {value:.2f}%")
        elif isinstance(value, float):
            print(f"  {key}: ${value:.2f}")
        else:
            print(f"  {key}: {value}")
    
    print("\nSilver Statistics:")
    silver_stats = tracker.get_commodity_stats('silver', current_price=26.0)
    for key, value in silver_stats.items():
        if 'percent' in key or 'roi' in key:
            print(f"  {key}: {value:.2f}%")
        elif isinstance(value, float):
            print(f"  {key}: ${value:.2f}")
        else:
            print(f"  {key}: {value}")
    
    print("\nInvestment Timeline:")
    print(tracker.get_investment_timeline())
