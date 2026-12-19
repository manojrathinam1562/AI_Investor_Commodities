"""
Portfolio storage - investment records in a database, kept separate per owner

By default the records live in a SQLite file (``data/portfolio.db``), which
is right for running the app on your own computer. For a deployed app (whose
disk is wiped on restart) or for the daily alert to read your records, point
``DATABASE_URL`` at a hosted Postgres database, for example
``postgresql://user:password@host:5432/dbname``.

Every record has an ``owner``: the signed-in user's email address, or
``local`` when the app runs without login. All reads and writes are limited
to one owner.
"""
import logging
import os

import pandas as pd
from sqlalchemy import (Column, DateTime, Float, Integer, MetaData, String, Table, create_engine, delete,
                        func, insert, inspect, select, text)

import config

logger = logging.getLogger(__name__)

LOCAL_OWNER = 'local'
DEFAULT_CHANNEL = 'physical'
RECORD_COLUMNS = ['date', 'commodity', 'channel', 'price', 'amount_invested', 'units_bought',
                  'purity', 'price_score', 'strategy']

metadata = MetaData()
investments = Table(
    'investments', metadata,
    Column('id', Integer, primary_key=True, autoincrement=True),
    Column('owner', String(320), nullable=False, index=True),
    Column('date', DateTime, nullable=False),
    Column('commodity', String(16), nullable=False),
    Column('channel', String(16), nullable=False, default=DEFAULT_CHANNEL),
    Column('price', Float, nullable=False),
    Column('amount_invested', Float, nullable=False),
    Column('units_bought', Float, nullable=False),
    Column('purity', Float),  # Share of pure metal: 1 for coins, bars, digital; 22/24 for 22K jewellery
    Column('price_score', Float),
    Column('strategy', String(32)),
)


def database_url(explicit=None):
    """The database to use: ``explicit``, else $DATABASE_URL, else the SQLite file from config."""
    url = explicit or os.environ.get('DATABASE_URL') or config.DATABASE_URL
    # Hosts hand out postgres:// or postgresql:// URLs; name the driver
    # explicitly (psycopg 3) so it does not depend on SQLAlchemy's default
    for prefix in ('postgres://', 'postgresql://'):
        if url.startswith(prefix):
            url = 'postgresql+psycopg://' + url[len(prefix):]
    return url


def describe_url(url):
    """The database URL without its password, for display."""
    try:
        from sqlalchemy.engine import make_url
        return make_url(url).render_as_string(hide_password=True)
    except Exception:
        return 'database'


class PortfolioStore:
    """Reads and writes investment records for one owner at a time."""

    def __init__(self, url=None):
        self.url = database_url(url)
        if self.url.startswith('sqlite:///'):
            path = self.url[len('sqlite:///'):]
            if path and path != ':memory:':
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.engine = create_engine(self.url, pool_pre_ping=True)
        metadata.create_all(self.engine)
        self._add_missing_columns()

    def _add_missing_columns(self):
        """Bring databases made by earlier versions up to date (adds the purity column)."""
        existing = {c['name'] for c in inspect(self.engine).get_columns('investments')}
        if 'purity' not in existing:
            with self.engine.begin() as conn:
                conn.execute(text("ALTER TABLE investments ADD COLUMN purity FLOAT"))
            logger.info("Added the purity column to the investments table")

    def load(self, owner):
        """All records of ``owner``, oldest first, with an ``id`` column."""
        query = (select(investments).where(investments.c.owner == owner)
                 .order_by(investments.c.date, investments.c.id))
        with self.engine.connect() as conn:
            rows = conn.execute(query).mappings().all()
        df = pd.DataFrame(rows, columns=['id', 'owner'] + RECORD_COLUMNS)
        df = df.drop(columns=['owner'])
        df['date'] = pd.to_datetime(df['date'])
        df['purity'] = pd.to_numeric(df['purity']).fillna(1.0)
        return df.reset_index(drop=True)

    def count(self, owner):
        with self.engine.connect() as conn:
            return conn.execute(select(func.count()).select_from(investments)
                                .where(investments.c.owner == owner)).scalar_one()

    def add(self, owner, record):
        """Add one record (a dictionary with the RECORD_COLUMNS keys)."""
        self.add_many(owner, [record])

    def add_many(self, owner, records):
        rows = [_clean_record(owner, r) for r in records]
        if not rows:
            return 0
        with self.engine.begin() as conn:
            conn.execute(insert(investments), rows)
        return len(rows)

    def delete(self, owner, record_id):
        """Delete one record; returns True if it existed and belonged to ``owner``."""
        with self.engine.begin() as conn:
            result = conn.execute(delete(investments).where(
                (investments.c.owner == owner) & (investments.c.id == int(record_id))))
        return result.rowcount > 0

    def clear(self, owner):
        with self.engine.begin() as conn:
            conn.execute(delete(investments).where(investments.c.owner == owner))

    def import_frame(self, owner, df):
        """
        Add records from a DataFrame laid out like the app's CSV export (or the
        old investment_history.csv). Rows without a channel count as physical.

        Returns:
            Number of records added
        """
        missing = {'date', 'commodity', 'price', 'amount_invested'} - set(df.columns)
        if missing:
            raise ValueError(f"Missing columns: {', '.join(sorted(missing))}")
        frame = df.copy()
        if 'units_bought' not in frame:
            frame['units_bought'] = frame['amount_invested'] / frame['price']
        if 'channel' not in frame:
            frame['channel'] = DEFAULT_CHANNEL
        if 'purity' not in frame:
            frame['purity'] = 1.0
        if 'price_score' not in frame:
            frame['price_score'] = None
        if 'strategy' not in frame:
            frame['strategy'] = 'smart'
        return self.add_many(owner, frame[RECORD_COLUMNS].to_dict('records'))

    def migrate_legacy_csv(self, path, owner=LOCAL_OWNER):
        """
        Copy the old CSV history into the database once: only if the file
        exists and ``owner`` has no records yet. The file is then renamed to
        ``<name>.imported``. Returns records added.
        """
        if not os.path.exists(path) or self.count(owner) > 0:
            return 0
        try:
            added = self.import_frame(owner, pd.read_csv(path))
        except Exception as e:
            logger.error("Could not import %s: %s", path, e)
            return 0
        logger.info("Imported %d records from %s", added, path)
        # Rename so the records are not imported again after being deleted
        try:
            os.replace(path, path + '.imported')
        except OSError as e:
            logger.warning("Could not rename %s: %s", path, e)
        return added


def _clean_record(owner, record):
    def number(value, default=None):
        try:
            if value is None or pd.isna(value):
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    channel = record.get('channel')
    channel = channel if isinstance(channel, str) and channel else DEFAULT_CHANNEL
    strategy = record.get('strategy')
    return {
        'owner': owner,
        'date': pd.Timestamp(record['date']).to_pydatetime(),
        'commodity': str(record['commodity']).lower(),
        'channel': channel,
        'price': number(record['price'], 0.0),
        'amount_invested': number(record['amount_invested'], 0.0),
        'units_bought': number(record.get('units_bought'), 0.0),
        'purity': number(record.get('purity'), 1.0),
        'price_score': number(record.get('price_score')),
        'strategy': strategy if isinstance(strategy, str) and strategy else 'smart',
    }
