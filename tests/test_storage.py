import io

import pandas as pd
import pytest

from investment_tracker import InvestmentTracker
from storage import PortfolioStore, database_url, describe_url


@pytest.fixture
def store(tmp_path):
    return PortfolioStore(f"sqlite:///{tmp_path / 'portfolio.db'}")


def _record(amount, date='2026-12-01', **extra):
    return {'date': date, 'commodity': 'gold', 'channel': 'etf', 'price': 100.0, 'amount_invested': amount,
            'units_bought': amount / 100, 'price_score': 40.0, 'strategy': 'smart', **extra}


def test_owners_never_see_each_others_records(store):
    store.add('asha@example.com', _record(500))
    store.add('ravi@example.com', _record(900))
    assert store.load('asha@example.com')['amount_invested'].tolist() == [500]
    assert store.load('ravi@example.com')['amount_invested'].tolist() == [900]
    ravi_id = store.load('ravi@example.com')['id'].iloc[0]
    assert not store.delete('asha@example.com', ravi_id)  # cannot delete someone else's record
    store.clear('asha@example.com')
    assert store.count('asha@example.com') == 0
    assert store.count('ravi@example.com') == 1


def test_records_survive_a_new_connection(tmp_path):
    url = f"sqlite:///{tmp_path / 'p.db'}"
    PortfolioStore(url).add('local', _record(250))
    loaded = PortfolioStore(url).load('local')
    assert loaded['amount_invested'].tolist() == [250]
    assert pd.api.types.is_datetime64_any_dtype(loaded['date'])


def test_export_then_import_round_trip(store):
    tracker = InvestmentTracker(store, 'local')
    tracker.add_investment('silver', 120.0, 1200.0, 35, channel='digital', units=9.7, date='2026-11-03')
    csv_text = tracker.export_csv()
    other = InvestmentTracker(store, 'someone@example.com')
    assert other.import_csv(io.StringIO(csv_text)) == 1
    row = other.history.iloc[0]
    assert (row['commodity'], row['channel'], row['units_bought']) == ('silver', 'digital', 9.7)
    assert row['date'] == pd.Timestamp('2026-11-03')


def test_legacy_csv_imported_once_then_renamed(store, tmp_path):
    legacy = tmp_path / 'investment_history.csv'
    pd.DataFrame([{'date': '2025-01-02 10:00:00', 'commodity': 'gold', 'price': 7000.0, 'amount_invested': 3500.0,
                   'units_bought': 0.5, 'price_score': 40, 'strategy': 'smart'}]).to_csv(legacy, index=False)
    assert store.migrate_legacy_csv(str(legacy)) == 1
    history = store.load('local')
    assert history['channel'].tolist() == ['physical']
    assert history['units_bought'].tolist() == [0.5]
    assert not legacy.exists() and (tmp_path / 'investment_history.csv.imported').exists()
    # Deleting everything does not bring the old file back
    store.clear('local')
    assert store.migrate_legacy_csv(str(legacy)) == 0


def test_import_rejects_files_without_needed_columns(store):
    with pytest.raises(ValueError):
        store.import_frame('local', pd.DataFrame({'date': ['2026-01-01'], 'amount': [5]}))


def test_database_url_choice(monkeypatch):
    monkeypatch.delenv('DATABASE_URL', raising=False)
    assert database_url().startswith('sqlite:///')
    monkeypatch.setenv('DATABASE_URL', 'postgres://u:secret@db.example.com:5432/app')
    assert database_url() == 'postgresql+psycopg://u:secret@db.example.com:5432/app'
    assert database_url('postgresql://h/db') == 'postgresql+psycopg://h/db'
    assert 'secret' not in describe_url(database_url())
    assert database_url('sqlite:///x.db') == 'sqlite:///x.db'


def test_old_database_gets_the_purity_column(tmp_path):
    from sqlalchemy import create_engine, text
    url = f"sqlite:///{tmp_path / 'old.db'}"
    with create_engine(url).begin() as conn:
        conn.execute(text("CREATE TABLE investments (id INTEGER PRIMARY KEY, owner VARCHAR, date DATETIME, "
                          "commodity VARCHAR, channel VARCHAR, price FLOAT, amount_invested FLOAT, "
                          "units_bought FLOAT, price_score FLOAT, strategy VARCHAR)"))
        conn.execute(text("INSERT INTO investments (owner, date, commodity, channel, price, amount_invested, "
                          "units_bought, price_score, strategy) VALUES ('local', '2026-01-05 00:00:00', 'gold', "
                          "'etf', 100, 500, 5, 40, 'smart')"))
    store = PortfolioStore(url)
    loaded = store.load('local')
    assert loaded['purity'].tolist() == [1.0]
    store.add('local', _record(250, purity=22 / 24))
    assert store.load('local')['purity'].tolist() == pytest.approx([1.0, 22 / 24])
