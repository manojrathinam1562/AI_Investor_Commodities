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
    monkeypatch.setenv('DATABASE_URL', f"sqlite:///{tmp_path / 'portfolio.db'}")
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    return at


def _metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


@pytest.mark.parametrize('channel', ['etf', 'mutual_fund', 'digital', 'physical'])
@pytest.mark.parametrize('page', [0, 1, 2, 3])
def test_every_page_renders(app, page, channel):
    app.sidebar.selectbox[1].set_value(channel)
    app.sidebar.radio(key='tab_nav').set_value(page).run()
    assert not app.exception, app.exception


@pytest.mark.parametrize('frequency', ['monthly', 'weekly', 'daily'])
def test_every_frequency_renders(app, frequency):
    app.sidebar.selectbox[2].set_value(frequency).run()
    assert not app.exception, app.exception
    assert _metric(app, 'Next amount').startswith('₹')


@pytest.mark.parametrize('commodity', ['gold', 'silver'])
def test_timing_page_on_etf_prices_for_both_metals(app, commodity):
    app.sidebar.selectbox[0].set_value(commodity)
    app.sidebar.radio(key='tab_nav').set_value(3).run()
    app.radio[0].set_value('etf').run()
    assert not app.exception, app.exception
    assert any('Perfect foresight' in m.label for m in app.metric)


def test_no_buy_or_sell_calls_anywhere(app):
    for page in range(4):
        app.sidebar.radio(key='tab_nav').set_value(page).run()
        text = ' '.join(str(e.value) for e in list(app.markdown) + list(app.success) + list(app.info)
                        + list(app.warning))
        assert 'STRONG BUY' not in text and 'REDUCE' not in text


def test_recording_a_purchase_updates_the_plan(app):
    app.sidebar.radio(key='tab_nav').set_value(2).run()
    form_button = [b for b in app.button if 'Record purchase' in str(b.label)][0]
    app.number_input(key='inv_amount').set_value(2500.0)
    app.number_input(key='inv_quantity').set_value(40.0)
    form_button.click().run()
    assert not app.exception, app.exception
    assert _metric(app, 'Total paid') == '₹2,500.00'
    app.sidebar.radio(key='tab_nav').set_value(0).run()
    assert _metric(app, 'Invested this month') == '₹2,500.00'


def test_jewellery_with_karat_is_valued(app):
    app.sidebar.radio(key='tab_nav').set_value(2).run()
    app.selectbox(key='inv_channel').set_value('jewellery')
    app.selectbox(key='inv_karat').set_value(22)
    app.number_input(key='inv_amount').set_value(100000.0)
    app.number_input(key='inv_quantity').set_value(10.0)
    [b for b in app.button if 'Record purchase' in str(b.label)][0].click().run()
    assert not app.exception, app.exception
    assert _metric(app, 'Value if sold today') not in ('₹0.00', 'n/a')
    assert any('22K' in str(m.value) for m in app.markdown)


AUTH_SECRETS = {'redirect_uri': 'http://localhost:8501/oauth2callback', 'cookie_secret': 'test-secret',
                'client_id': 'id', 'client_secret': 'secret',
                'server_metadata_url': 'https://accounts.google.com/.well-known/openid-configuration'}


def _fresh_app():
    return AppTest.from_file(APP, default_timeout=120)


def test_sign_in_page_when_login_is_set_up_and_nobody_signed_in(app):
    at = _fresh_app()
    at.secrets['auth'] = AUTH_SECRETS
    at.user = {'is_logged_in': False}
    at.run()
    assert not at.exception, at.exception
    assert any('Sign in with Google' in str(b.label) for b in at.button)
    assert not at.metric  # nothing else is shown


def test_signed_in_users_only_see_their_own_records(app):
    for email, amount in (('asha@example.com', 1500.0), ('ravi@example.com', 2700.0)):
        at = _fresh_app()
        at.secrets['auth'] = AUTH_SECRETS
        at.user = {'is_logged_in': True, 'email': email}
        at.run()
        at.sidebar.radio(key='tab_nav').set_value(2).run()
        at.number_input(key='inv_amount').set_value(amount)
        [b for b in at.button if 'Record purchase' in str(b.label)][0].click().run()
        assert not at.exception, at.exception
        assert any(email in c.value for c in at.sidebar.caption)

    at = _fresh_app()
    at.secrets['auth'] = AUTH_SECRETS
    at.user = {'is_logged_in': True, 'email': 'asha@example.com'}
    at.run()
    assert _metric(at, 'Invested this month') == '₹1,500.00'
