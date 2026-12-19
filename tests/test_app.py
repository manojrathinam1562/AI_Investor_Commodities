"""Runs every page of the Streamlit app headlessly, with generated prices instead of Yahoo Finance."""
import os

import pytest
from streamlit.testing.v1 import AppTest

from conftest import make_prices

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'app.py')


@pytest.fixture
def app(monkeypatch, tmp_path):
    import config
    import data_fetcher

    def fake_data(self, commodity, days=None):
        base = 7000.0 if commodity == 'gold' else 90.0
        return make_prices('2012-01-01', '2026-12-18', seed=1 if commodity == 'gold' else 2, base=base)

    def fake_etf(self, commodity, days=None):
        start = '2012-01-01' if commodity == 'gold' else '2022-02-04'
        df = make_prices(start, '2026-12-18', seed=3 if commodity == 'gold' else 4, base=60.0)
        return df.drop(columns=['USDINR'])

    monkeypatch.setattr(data_fetcher.CommodityDataFetcher, 'get_commodity_data', fake_data)
    monkeypatch.setattr(data_fetcher.CommodityDataFetcher, 'get_etf_data', fake_etf)
    monkeypatch.setattr(config, 'INVESTMENT_HISTORY_FILE', str(tmp_path / 'history.csv'))
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    return at


@pytest.mark.parametrize('channel', ['physical', 'digital', 'etf'])
@pytest.mark.parametrize('page', [0, 1, 2, 3, 4])
def test_every_page_renders(app, page, channel):
    app.sidebar.selectbox[1].set_value(channel)
    app.sidebar.radio(key='tab_nav').set_value(page).run()
    assert not app.exception, app.exception


@pytest.mark.parametrize('commodity', ['gold', 'silver'])
def test_etf_backtest_for_both_metals(app, commodity):
    app.sidebar.selectbox[0].set_value(commodity)
    app.sidebar.selectbox[1].set_value('etf')
    app.sidebar.radio(key='tab_nav').set_value(3).run()
    assert not app.exception, app.exception


def test_recording_an_investment_updates_todays_budget(app):
    app.sidebar.selectbox[1].set_value('etf')
    app.sidebar.radio(key='tab_nav').set_value(2).run()
    form_button = [b for b in app.button if 'Record Investment' in str(b.label)][0]
    app.number_input(key='inv_amount').set_value(2500.0)
    app.number_input(key='inv_quantity').set_value(40.0)
    form_button.click().run()
    assert not app.exception, app.exception
    app.sidebar.radio(key='tab_nav').set_value(0).run()
    assert any('₹2,500.00 recorded' in c.value for c in app.caption)


def test_analysis_page_shows_todays_amount(app):
    labels = [m.label for m in app.metric]
    assert 'Invest Today' in labels
    app.sidebar.slider[0].set_value(200).run()
    assert not app.exception, app.exception
