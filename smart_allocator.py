"""
Smart Investment Allocator - decides how much of the monthly budget to invest each day

The rule only uses what is known on the day:

    base amount  = budget left this month / trading days left this month
    today        = base amount x multiplier(price score)

The multiplier is high when the price score is low (cheap) and low when it is
high (expensive). Spending more today lowers the base amount for the rest of
the month, and spending less raises it, so the month's budget is used up
without knowing future prices. On the last trading day whatever is left is
invested (or, with the cash-reserve option, carried into next month).
"""
from datetime import date

import pandas as pd

import config


def remaining_trading_days(today=None):
    """
    Weekdays from ``today`` (inclusive) to the end of its month.

    Exchange holidays are not known here, so they count as trading days.
    Always at least 1.
    """
    today = pd.Timestamp(today or date.today()).normalize()
    month_end = today + pd.offsets.MonthEnd(0)
    return max(1, len(pd.bdate_range(today, month_end)))


class SmartAllocator:
    """Allocates investment amounts inversely to how expensive the price looks"""

    def __init__(self, monthly_budget, min_ratio=None, max_ratio=None, curve_power=None):
        """
        Args:
            monthly_budget: Total budget for the month (INR)
            min_ratio: Smallest multiplier of the day's base amount (default from config)
            max_ratio: Largest multiplier of the day's base amount (default from config)
            curve_power: Shape of the score-to-multiplier curve (default from config)
        """
        self.monthly_budget = monthly_budget
        self.daily_average = monthly_budget / config.TRADING_DAYS_PER_MONTH
        self.min_ratio = config.MIN_DAILY_INVESTMENT_RATIO if min_ratio is None else min_ratio
        self.max_ratio = config.MAX_DAILY_INVESTMENT_RATIO if max_ratio is None else max_ratio
        self.curve_power = config.ALLOCATION_CURVE_POWER if curve_power is None else curve_power

    def multiplier(self, price_score):
        """
        Multiplier of the day's base amount for a price score (0-100).

        Score 0 gives ``max_ratio``, score 100 gives ``min_ratio``, and the
        curve between them is steeper near low scores.
        """
        cheapness = (100 - min(max(float(price_score), 0.0), 100.0)) / 100
        return self.min_ratio + (self.max_ratio - self.min_ratio) * cheapness ** self.curve_power

    def calculate_daily_allocation(self, price_score):
        """Amount for a typical day: the plain daily average x multiplier."""
        return self.daily_average * self.multiplier(price_score)

    def todays_amount(self, price_score, remaining_budget, remaining_days, invest_rest_on_last_day=True):
        """
        Amount to invest today.

        Args:
            price_score: Today's price score (0-100)
            remaining_budget: Budget not yet invested this month
            remaining_days: Trading days left this month, including today
            invest_rest_on_last_day: If True, the last day invests everything
                left; if False, the last day follows the rule like any other
                day and the rest is carried over

        Returns:
            Amount to invest, between 0 and ``remaining_budget``
        """
        if remaining_budget <= 0:
            return 0.0
        if remaining_days <= 1 and invest_rest_on_last_day:
            return float(remaining_budget)
        base = remaining_budget / max(remaining_days, 1)
        return float(min(base * self.multiplier(price_score), remaining_budget))

    def plan_month(self, price_scores, budget=None, prices=None, dates=None, invest_rest_on_last_day=True,
                   buy=None):
        """
        Apply the daily rule over a sequence of days.

        Args:
            price_scores: Price score for each remaining trading day, in order
            budget: Budget to spread over these days (default: the monthly budget)
            prices: Optional price per day, to work out grams bought
            dates: Optional date per day
            invest_rest_on_last_day: See ``todays_amount``
            buy: Optional function (amount, price) -> (quantity, rupees spent),
                for purchases that cannot use the exact amount (whole ETF
                units). Unspent money stays in the budget for later days.

        Returns:
            DataFrame with date, price, price_score, multiplier,
            target_amount (what the rule asked for), daily_investment (what
            was spent), units_to_buy, cumulative_investment and
            remaining_budget per day
        """
        if budget is None:
            budget = self.monthly_budget
        scores = list(price_scores)
        n = len(scores)
        prices = list(prices) if prices is not None else [None] * n
        dates = list(dates) if dates is not None else [None] * n

        rows = []
        remaining = float(budget)
        for i, score in enumerate(scores):
            amount = self.todays_amount(score, remaining, n - i, invest_rest_on_last_day)
            price = prices[i]
            if buy is not None and price:
                quantity, spent = buy(amount, price)
            else:
                quantity, spent = (amount / price if price else 0.0), amount
            remaining -= spent
            rows.append({
                'date': dates[i],
                'price': price,
                'price_score': score,
                'multiplier': self.multiplier(score),
                'target_amount': amount,
                'daily_investment': spent,
                'units_to_buy': quantity,
                'remaining_budget': remaining,
            })

        df = pd.DataFrame(rows, columns=[
            'date', 'price', 'price_score', 'multiplier', 'target_amount',
            'daily_investment', 'units_to_buy', 'remaining_budget',
        ])
        df['cumulative_investment'] = df['daily_investment'].cumsum()
        df['cumulative_units'] = df['units_to_buy'].cumsum()
        return df

    def get_allocation_summary(self, price_score, remaining_budget=None, remaining_days=None):
        """
        Human-readable allocation for today.

        With ``remaining_budget`` and ``remaining_days`` the amount follows the
        daily rule; without them it is the plain daily average x multiplier.
        """
        multiplier = self.multiplier(price_score)
        if remaining_budget is None or remaining_days is None:
            base = self.daily_average
            daily_amount = base * multiplier
        else:
            base = remaining_budget / max(remaining_days, 1)
            daily_amount = self.todays_amount(price_score, remaining_budget, remaining_days)

        return {
            'daily_amount': daily_amount,
            'base_amount': base,
            'multiplier': multiplier,
            'percentage_of_average': multiplier * 100,
            'rationale': self._get_rationale(price_score),
        }

    def _get_rationale(self, price_score):
        """Rationale for the amount, using the same score bands as the recommendation"""
        if price_score < 30:
            return "Prices are LOW compared with recent history - investing well above the base amount."
        elif price_score < 45:
            return "Prices are below average - investing more than the base amount."
        elif price_score < 55:
            return "Prices are close to average - investing close to the base amount."
        elif price_score < 70:
            return "Prices are above average - investing less than the base amount."
        else:
            return "Prices are HIGH compared with recent history - investing close to the minimum."

if __name__ == "__main__":
    allocator = SmartAllocator(monthly_budget=config.DEFAULT_MONTHLY_BUDGET)

    print(f"Monthly Budget: ₹{allocator.monthly_budget:,.0f}")
    print(f"Daily Average: ₹{allocator.daily_average:,.2f}")
    print("\nMultiplier by price score:")
    for score in (0, 10, 30, 50, 70, 90, 100):
        print(f"  Score {score:>3}: {allocator.multiplier(score):.2f}x")
