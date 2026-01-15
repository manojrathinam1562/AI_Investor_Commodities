"""
Smart Investment Allocator - Distributes monthly budget across daily investments
"""
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
import config


class SmartAllocator:
    """Allocates investment amounts inversely proportional to prices"""
    
    def __init__(self, monthly_budget):
        """
        Initialize allocator with monthly budget
        
        Args:
            monthly_budget: Total budget for the month (in USD)
        """
        self.monthly_budget = monthly_budget
        self.daily_average = monthly_budget / config.TRADING_DAYS_PER_MONTH
        
    def calculate_daily_allocation(self, price_score):
        """
        Calculate daily investment amount based on price score
        
        Inverse relationship:
        - Low price score (0-30) = High investment (150-200% of average)
        - Medium price score (40-60) = Average investment (80-120% of average)
        - High price score (70-100) = Low investment (50-80% of average)
        
        Args:
            price_score: Price score from AI analysis (0-100)
            
        Returns:
            Investment amount for the day
        """
        # Invert the score (low prices = high allocation)
        inverted_score = 100 - price_score
        
        # Map inverted score to allocation multiplier
        # Using exponential curve for more aggressive allocation at low prices
        normalized_score = inverted_score / 100  # 0 to 1
        
        # Exponential multiplier: emphasizes buying more at low prices
        multiplier = config.MIN_DAILY_INVESTMENT_RATIO + (
            (config.MAX_DAILY_INVESTMENT_RATIO - config.MIN_DAILY_INVESTMENT_RATIO) * 
            (normalized_score ** 1.5)  # Exponential curve
        )
        
        daily_amount = self.daily_average * multiplier
        
        return daily_amount
    
    def generate_monthly_plan(self, daily_signals, month_days=None):
        """
        Generate complete monthly investment plan
        
        Args:
            daily_signals: List of dictionaries with date and price_score
            month_days: Number of trading days in month
            
        Returns:
            DataFrame with daily investment plan
        """
        if month_days is None:
            month_days = config.TRADING_DAYS_PER_MONTH
        
        # Calculate raw allocations
        allocations = []
        for signal in daily_signals[:month_days]:
            amount = self.calculate_daily_allocation(signal['price_score'])
            allocations.append({
                'date': signal.get('date', datetime.now()),
                'price': signal.get('price', 0),
                'price_score': signal['price_score'],
                'raw_allocation': amount
            })
        
        # Normalize to match exact monthly budget
        total_raw = sum(a['raw_allocation'] for a in allocations)
        adjustment_factor = self.monthly_budget / total_raw if total_raw > 0 else 1
        
        for allocation in allocations:
            allocation['daily_investment'] = allocation['raw_allocation'] * adjustment_factor
            allocation['units_to_buy'] = (
                allocation['daily_investment'] / allocation['price'] 
                if allocation['price'] > 0 else 0
            )
        
        df = pd.DataFrame(allocations)
        
        # Add cumulative columns
        df['cumulative_investment'] = df['daily_investment'].cumsum()
        df['cumulative_units'] = df['units_to_buy'].cumsum()
        
        return df
    
    def simulate_investment_strategy(self, df_prices, strategy='smart'):
        """
        Simulate different investment strategies for comparison
        
        Args:
            df_prices: DataFrame with historical prices
            strategy: 'smart', 'fixed', or 'random'
            
        Returns:
            Dictionary with simulation results
        """
        from ai_analysis import AIAnalysisEngine
        
        engine = AIAnalysisEngine()
        
        # Analyze each day
        daily_data = []
        for i in range(len(df_prices)):
            if i < 30:  # Need minimum data for analysis
                continue
                
            historical_slice = df_prices.iloc[:i+1]
            signal = engine.generate_investment_signal(historical_slice)
            
            daily_data.append({
                'date': df_prices.index[i],
                'price': signal['current_price'],
                'price_score': signal['price_score']
            })
        
        # Calculate allocations based on strategy
        if strategy == 'smart':
            # Our smart allocation (inverse to price)
            plan = self.generate_monthly_plan(daily_data)
            
        elif strategy == 'fixed':
            # Traditional DCA (fixed amount daily)
            fixed_amount = self.daily_average
            plan = pd.DataFrame([
                {
                    'date': d['date'],
                    'price': d['price'],
                    'price_score': d['price_score'],
                    'daily_investment': fixed_amount,
                    'units_to_buy': fixed_amount / d['price'] if d['price'] > 0 else 0
                }
                for d in daily_data[:config.TRADING_DAYS_PER_MONTH]
            ])
            plan['cumulative_investment'] = plan['daily_investment'].cumsum()
            plan['cumulative_units'] = plan['units_to_buy'].cumsum()
            
        else:  # random
            # Random allocation (for comparison)
            plan = pd.DataFrame([
                {
                    'date': d['date'],
                    'price': d['price'],
                    'price_score': d['price_score'],
                    'daily_investment': self.daily_average * np.random.uniform(0.7, 1.3),
                    'units_to_buy': (self.daily_average * np.random.uniform(0.7, 1.3)) / d['price'] if d['price'] > 0 else 0
                }
                for d in daily_data[:config.TRADING_DAYS_PER_MONTH]
            ])
            plan['cumulative_investment'] = plan['daily_investment'].cumsum()
            plan['cumulative_units'] = plan['units_to_buy'].cumsum()
        
        # Calculate results
        total_invested = plan['daily_investment'].sum()
        total_units = plan['units_to_buy'].sum()
        average_price = total_invested / total_units if total_units > 0 else 0
        
        # Calculate current value (using last price)
        current_price = daily_data[-1]['price'] if daily_data else 0
        current_value = total_units * current_price
        profit_loss = current_value - total_invested
        roi = (profit_loss / total_invested * 100) if total_invested > 0 else 0
        
        return {
            'strategy': strategy,
            'plan': plan,
            'total_invested': total_invested,
            'total_units': total_units,
            'average_price': average_price,
            'current_price': current_price,
            'current_value': current_value,
            'profit_loss': profit_loss,
            'roi_percent': roi
        }
    
    def get_allocation_summary(self, price_score):
        """
        Get human-readable allocation summary
        
        Args:
            price_score: Price score (0-100)
            
        Returns:
            Dictionary with allocation details
        """
        daily_amount = self.calculate_daily_allocation(price_score)
        multiplier = daily_amount / self.daily_average
        
        return {
            'daily_amount': daily_amount,
            'multiplier': multiplier,
            'percentage_of_average': multiplier * 100,
            'rationale': self._get_rationale(price_score)
        }
    
    def _get_rationale(self, price_score):
        """Get rationale for allocation based on price score"""
        if price_score < 20:
            return "EXCELLENT buying opportunity - prices are extremely low. Investing maximum amount."
        elif price_score < 35:
            return "GREAT buying opportunity - prices are significantly below average. Investing more."
        elif price_score < 50:
            return "GOOD time to buy - prices are below average. Investing above average amount."
        elif price_score < 65:
            return "NEUTRAL prices - investing average amount."
        elif price_score < 80:
            return "CAUTIOUS approach - prices above average. Investing less than usual."
        else:
            return "EXPENSIVE prices - reducing investment to minimum. Wait for better prices."


if __name__ == "__main__":
    # Test allocator
    allocator = SmartAllocator(monthly_budget=3000)
    
    print(f"Monthly Budget: ${allocator.monthly_budget}")
    print(f"Daily Average: ${allocator.daily_average:.2f}")
    print("\n" + "="*60)
    
    # Test different price scenarios
    test_scenarios = [
        ("Very Low Price (Score: 10)", 10),
        ("Low Price (Score: 30)", 30),
        ("Average Price (Score: 50)", 50),
        ("High Price (Score: 70)", 70),
        ("Very High Price (Score: 90)", 90),
    ]
    
    print("\nDaily Allocation Examples:")
    print("="*60)
    for scenario_name, score in test_scenarios:
        summary = allocator.get_allocation_summary(score)
        print(f"\n{scenario_name}")
        print(f"  Daily Amount: ${summary['daily_amount']:.2f}")
        print(f"  Multiplier: {summary['multiplier']:.2f}x")
        print(f"  % of Average: {summary['percentage_of_average']:.0f}%")
        print(f"  Rationale: {summary['rationale']}")
