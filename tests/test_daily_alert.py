import pandas as pd
import pytest

import daily_alert
import data_fetcher
from conftest import make_prices

ALERT_ENV = ['ALERT_MONTHLY_BUDGET', 'ALERT_COMMODITY', 'ALERT_CHANNEL', 'ALERT_FREQUENCY', 'ALERT_BUY_DAY',
             'ALERT_IMPORT_DUTY',
             'ALERT_BROKERAGE', 'ALERT_OWNER', 'TELEGRAM_BOT_TOKEN', 'TELEGRAM_CHAT_ID', 'SMTP_HOST', 'SMTP_PORT',
             'SMTP_USER', 'SMTP_PASSWORD', 'ALERT_EMAIL_TO', 'ALERT_EMAIL_FROM', 'DATABASE_URL']


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for name in ALERT_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(data_fetcher.CommodityDataFetcher, 'get_commodity_data',
                        lambda self, c, days=None: make_prices('2023-01-01', '2024-12-13', base=7000.0))
    monkeypatch.setattr(data_fetcher.CommodityDataFetcher, 'get_etf_data',
                        lambda self, c, days=None: make_prices('2023-01-01', '2024-12-13', base=95.0))
    monkeypatch.setattr(daily_alert, 'india_today', lambda: pd.Timestamp('2024-12-16'))  # a Monday
    # A weekly plan on Mondays, so today is a purchase day
    monkeypatch.setenv('ALERT_FREQUENCY', 'weekly')
    monkeypatch.setenv('ALERT_BUY_DAY', '0')


def test_dry_run_prints_without_sending(monkeypatch, capsys):
    monkeypatch.setattr(daily_alert.requests, 'post', lambda *a, **k: pytest.fail("must not send"))
    assert daily_alert.main(['--dry-run']) == 0
    out = capsys.readouterr().out
    assert 'Gold plan · Mon 16 Dec 2024' in out
    assert 'Purchase today' in out
    assert 'assuming earlier planned purchases were made' in out
    assert 'BUY' not in out  # no buy/sell calls, only the plan


def test_physical_message_in_grams(monkeypatch, capsys):
    monkeypatch.setenv('ALERT_CHANNEL', 'physical')
    assert daily_alert.main(['--dry-run']) == 0
    assert 'g at ₹' in capsys.readouterr().out


def test_etf_message_names_whole_units(monkeypatch, capsys):
    monkeypatch.setenv('ALERT_CHANNEL', 'etf')
    assert daily_alert.main(['--dry-run']) == 0
    assert 'units of GOLDBEES' in capsys.readouterr().out


def test_no_destination_is_an_error():
    assert daily_alert.main([]) == 1


def test_nothing_sent_on_other_days(monkeypatch):
    monkeypatch.setattr(daily_alert, 'india_today', lambda: pd.Timestamp('2024-12-17'))  # Tuesday
    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', 't')
    monkeypatch.setenv('TELEGRAM_CHAT_ID', '1')
    monkeypatch.setattr(daily_alert.requests, 'post', lambda *a, **k: pytest.fail("must not send"))
    assert daily_alert.main([]) == 0


def test_monthly_plan_waits_for_its_day(monkeypatch, capsys):
    monkeypatch.setenv('ALERT_FREQUENCY', 'monthly')
    monkeypatch.setenv('ALERT_BUY_DAY', '1')
    assert daily_alert.main(['--dry-run']) == 0
    assert capsys.readouterr().out == ''  # 16 Dec is not the purchase day
    assert daily_alert.main(['--dry-run', '--force']) == 0
    assert 'Purchase on Wed 01 Jan' in capsys.readouterr().out


class FakeResponse:
    def __init__(self, status, text='ok'):
        self.status_code, self.text = status, text


def test_sends_by_telegram(monkeypatch):
    sent = {}

    def fake_post(url, data, timeout):
        sent.update(url=url, **data)
        return FakeResponse(200)

    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', 'TOKEN123')
    monkeypatch.setenv('TELEGRAM_CHAT_ID', '42')
    monkeypatch.setattr(daily_alert.requests, 'post', fake_post)
    assert daily_alert.main([]) == 0
    assert sent['chat_id'] == '42' and 'TOKEN123' in sent['url']
    assert 'Purchase today' in sent['text']


def test_telegram_errors_never_show_the_token(monkeypatch, caplog):
    def broken_post(url, data, timeout):
        raise daily_alert.requests.ConnectionError(f"Max retries exceeded with url: {url}")

    monkeypatch.setenv('TELEGRAM_BOT_TOKEN', 'TOKEN123')
    monkeypatch.setenv('TELEGRAM_CHAT_ID', '42')
    monkeypatch.setattr(daily_alert.requests, 'post', broken_post)
    assert daily_alert.main([]) == 1
    assert 'TOKEN123' not in caplog.text


def test_sends_by_email(monkeypatch):
    sent = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            self.host, self.port = host, port

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            sent.append('tls')

        def login(self, user, password):
            sent.append(('login', user))

        def send_message(self, message):
            sent.append(message)

    monkeypatch.setattr(daily_alert.smtplib, 'SMTP', FakeSMTP)
    monkeypatch.setenv('SMTP_HOST', 'smtp.example.com')
    monkeypatch.setenv('SMTP_USER', 'me@example.com')
    monkeypatch.setenv('SMTP_PASSWORD', 'app-password')
    monkeypatch.setenv('ALERT_EMAIL_TO', 'me@example.com, partner@example.com')
    assert daily_alert.main([]) == 0
    message = sent[-1]
    assert 'tls' in sent and ('login', 'me@example.com') in sent
    assert message['To'] == 'me@example.com, partner@example.com'
    assert message['Subject'].startswith('Gold purchase today: ₹')


def test_recorded_spend_from_database(monkeypatch, tmp_path, capsys):
    from investment_tracker import InvestmentTracker
    from storage import PortfolioStore
    url = f"sqlite:///{tmp_path / 'p.db'}"
    InvestmentTracker(PortfolioStore(url), 'me@example.com').add_investment(
        'gold', 7000.0, 4000.0, date='2024-12-10')
    monkeypatch.setenv('DATABASE_URL', url)
    monkeypatch.setenv('ALERT_OWNER', 'me@example.com')
    assert daily_alert.main(['--dry-run']) == 0
    out = capsys.readouterr().out
    assert '₹6,000.00 of ₹10,000.00, 3 purchases left' in out  # Mondays 16, 23 and 30 Dec
    assert 'from your recorded purchases' in out


def test_bad_settings_stop_with_a_message(monkeypatch):
    monkeypatch.setenv('ALERT_CHANNEL', 'crypto')
    with pytest.raises(SystemExit):
        daily_alert.main(['--dry-run'])
