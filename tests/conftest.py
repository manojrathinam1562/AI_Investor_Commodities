"""Shared test helpers: generated price series, so tests never touch the network."""
import os
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def make_prices(start='2018-01-01', end='2024-12-31', kind='mean_reverting', seed=0, base=5000.0):
    """
    Generated daily closing prices on weekdays.

    kind:
        'random_walk'    - log price is a random walk with a small upward drift
        'mean_reverting' - log price wobbles around a rising trend
        'flat'           - the same price every day
    """
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(start, end)
    n = len(index)
    if kind == 'flat':
        prices = np.full(n, base)
    elif kind == 'random_walk':
        prices = base * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    elif kind == 'mean_reverting':
        wobble = np.zeros(n)
        for i in range(1, n):
            wobble[i] = 0.95 * wobble[i - 1] + rng.normal(0, 0.01)
        prices = base * np.exp(0.0003 * np.arange(n) + wobble)
    else:
        raise ValueError(kind)
    return pd.DataFrame({
        'Open': prices, 'High': prices * 1.005, 'Low': prices * 0.995,
        'Close': prices, 'Volume': 1000, 'USDINR': 85.0,
    }, index=index)


@pytest.fixture
def prices():
    return make_prices()
