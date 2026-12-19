"""
Investment Tracker - records and analyses one owner's investments
"""
from datetime import datetime

import pandas as pd

from storage import DEFAULT_CHANNEL, LOCAL_OWNER, PortfolioStore


class InvestmentTracker:
    """Tracks one owner's investment history and calculates performance"""

    def __init__(self, store=None, owner=LOCAL_OWNER):
        """
        Args:
            store: PortfolioStore to use (default: the configured database)
            owner: Whose records to read and write
        """
        self.store = store or PortfolioStore()
        self.owner = owner
        self.history = self.store.load(owner)

    def _reload(self):
        self.history = self.store.load(self.owner)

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
        self.store.add(self.owner, {
            'date': pd.Timestamp(date) if date is not None else datetime.now(),
            'commodity': commodity,
            'channel': channel,
            'price': price,
            'amount_invested': amount_invested,
            'units_bought': units,
            'price_score': price_score,
            'strategy': strategy,
        })
        self._reload()

    def delete_investment(self, index):
        """Delete the investment at row ``index`` of ``history``."""
        if not 0 <= index < len(self.history):
            return False
        deleted = self.store.delete(self.owner, self.history['id'].iloc[index])
        self._reload()
        return deleted

    def clear_all_investments(self):
        """Delete all of this owner's investments"""
        self.store.clear(self.owner)
        self._reload()

    clear_history = clear_all_investments

    def import_csv(self, file):
        """Add records from a CSV file (path or file object); returns how many were added."""
        added = self.store.import_frame(self.owner, pd.read_csv(file))
        self._reload()
        return added

    def export_csv(self):
        """This owner's records as CSV text."""
        return self.history.drop(columns=['id']).to_csv(index=False)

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

        rows = []
        for (commodity, channel), group in self.history.groupby(['commodity', 'channel'], sort=True):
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
        mask = self.history['date'].dt.to_period('M') == month
        if commodity:
            mask &= self.history['commodity'] == commodity
        return float(self.history.loc[mask, 'amount_invested'].sum())

    def get_investment_timeline(self, commodity=None):
        """Investment history, optionally for one commodity"""
        if commodity:
            return self.history[self.history['commodity'] == commodity].copy()
        return self.history.copy()
