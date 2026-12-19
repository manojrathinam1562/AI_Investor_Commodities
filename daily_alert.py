"""
Purchase reminder - on your plan's purchase days, sends what to buy by
Telegram and/or email

Meant to run every weekday morning from GitHub Actions
(.github/workflows/daily-alert.yml); on other days it sends nothing. Works
anywhere:

    python daily_alert.py --dry-run     # print the message, send nothing
    python daily_alert.py --dry-run --force   # even if today is not a purchase day

Settings come from environment variables; empty ones use the defaults.

Plan:
    ALERT_MONTHLY_BUDGET   Rupees per month (default: config.DEFAULT_MONTHLY_BUDGET)
    ALERT_COMMODITY        gold or silver (default: gold)
    ALERT_CHANNEL          etf, mutual_fund, digital or physical (default: config.DEFAULT_CHANNEL)
    ALERT_FREQUENCY        monthly, weekly or daily (default: config.DEFAULT_FREQUENCY)
    ALERT_BUY_DAY          Day of the month (monthly) or 0-4 for Monday-Friday (weekly)
    ALERT_IMPORT_DUTY      Import duty in % for digital/physical (default: config.IMPORT_DUTY)
    ALERT_BROKERAGE        ETF brokerage per order in rupees (default: config.CHANNEL_DEFAULTS)

Where to send (set one or both):
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    SMTP_HOST, SMTP_PORT (default 587; 465 means SSL), SMTP_USER, SMTP_PASSWORD,
    ALERT_EMAIL_TO (comma-separated), ALERT_EMAIL_FROM (default: SMTP_USER)

What was already bought this month:
    DATABASE_URL           The app's database; without it the reminder assumes
                           every planned purchase so far this month was made
    ALERT_OWNER            Whose records to read (default: local; with sign-in,
                           your sign-in email)
"""
import argparse
import logging
import os
import smtplib
import sys
from dataclasses import replace
from email.message import EmailMessage

import requests

import config
from advisor import india_today, plan_status
from channels import CHANNELS, PLAN_CHANNELS, buy_price, default_costs, market_prices
from data_fetcher import CommodityDataFetcher
from plan import FREQUENCIES, describe

logger = logging.getLogger('daily_alert')

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def env(name, default=None):
    """Environment variable, treating empty strings as unset."""
    value = os.environ.get(name, '').strip()
    return value if value else default


def load_settings():
    commodity = env('ALERT_COMMODITY', 'gold').lower()
    channel = env('ALERT_CHANNEL', config.DEFAULT_CHANNEL).lower()
    frequency = env('ALERT_FREQUENCY', config.DEFAULT_FREQUENCY).lower()
    if commodity not in ('gold', 'silver'):
        raise SystemExit(f"ALERT_COMMODITY must be gold or silver, not {commodity!r}")
    if channel not in PLAN_CHANNELS:
        raise SystemExit(f"ALERT_CHANNEL must be one of {', '.join(PLAN_CHANNELS)}, not {channel!r}")
    if frequency not in FREQUENCIES:
        raise SystemExit(f"ALERT_FREQUENCY must be one of {', '.join(FREQUENCIES)}, not {frequency!r}")
    default_day = config.DEFAULT_BUY_DAY_OF_MONTH if frequency == 'monthly' else config.DEFAULT_BUY_WEEKDAY
    buy_day = int(env('ALERT_BUY_DAY', default_day))

    costs = default_costs(channel, commodity)
    if env('ALERT_IMPORT_DUTY') and CHANNELS[channel].price_source == 'comex':
        costs = replace(costs, import_duty=float(env('ALERT_IMPORT_DUTY')) / 100)
    if env('ALERT_BROKERAGE') and channel == 'etf':
        costs = replace(costs, brokerage_per_order=float(env('ALERT_BROKERAGE')))

    return {
        'commodity': commodity,
        'channel': channel,
        'frequency': frequency,
        'buy_day': buy_day,
        'costs': costs,
        'monthly_budget': float(env('ALERT_MONTHLY_BUDGET', config.DEFAULT_MONTHLY_BUDGET)),
        'owner': env('ALERT_OWNER', 'local'),
    }


def load_prices(commodity, channel, costs, fetcher=None):
    fetcher = fetcher or CommodityDataFetcher()
    if CHANNELS[channel].price_source == 'etf':
        return fetcher.get_etf_data(commodity, config.ANALYSIS_HISTORY_DAYS)
    return market_prices(fetcher.get_commodity_data(commodity, config.ANALYSIS_HISTORY_DAYS), channel, costs)


def recorded_spend(owner, today):
    """Rupees recorded this month in the app's database, or None without DATABASE_URL."""
    if not env('DATABASE_URL'):
        return None
    from investment_tracker import InvestmentTracker
    from storage import PortfolioStore
    return InvestmentTracker(PortfolioStore(), owner).spent_in_month(today)


def inr(amount):
    return f"₹{amount:,.2f}"


def build_message(status, settings):
    """Plain-text message (no Markdown, so Telegram shows it as is)."""
    commodity, channel, costs = settings['commodity'], settings['channel'], settings['costs']
    upcoming, bought, signal = status['next'], status['purchase'], status['signal']
    price = signal['current_price']
    when = "today" if upcoming['is_today'] else f"on {upcoming['date']:%a %d %b}"

    lines = [f"💰 {commodity.title()} plan · {status['today']:%a %d %b %Y}", ""]
    if channel == 'etf':
        symbol = config.ETF_SYMBOLS[commodity].replace('.NS', '')
        if bought['quantity'] < 1:
            lines.append(f"🛒 Purchase {when}: {inr(upcoming['amount'])} is less than one {symbol} unit "
                         f"(₹{price:,.2f}); it stays in the budget.")
        else:
            lines.append(f"🛒 Purchase {when}: {int(bought['quantity'])} units of {symbol} for about "
                         f"{inr(bought['spend'])} (₹{price:,.2f} per unit at the last close).")
    elif channel == 'mutual_fund':
        lines.append(f"🛒 Purchase {when}: invest {inr(upcoming['amount'])} in your {commodity} fund.")
    else:
        lines.append(f"🛒 Purchase {when}: {inr(bought['spend'])} buys about {bought['quantity']:.4f} g at "
                     f"{inr(buy_price(price, channel, costs))}/g including GST and premium.")

    source = ("assuming earlier planned purchases were made" if status['spent_is_assumed']
              else "from your recorded purchases")
    lines += [
        f"Budget left this month: {inr(upcoming['budget_left'])} of {inr(settings['monthly_budget'])}, "
        f"{upcoming['purchases_left']} purchase{'s' if upcoming['purchases_left'] != 1 else ''} left ({source}).",
        "",
        f"Price context: {commodity} is {signal['price_level']} compared with the last "
        f"{signal['analysis_days']} trading days. This describes the past, not the future.",
        f"Plan: {describe(settings['frequency'], settings['buy_day']).lower()}, {CHANNELS[channel].label}.",
        "Calculated from your own plan; not investment advice.",
    ]
    return "\n".join(lines)


def send_telegram(token, chat_id, text):
    try:
        response = requests.post(TELEGRAM_API.format(token=token),
                                 data={'chat_id': chat_id, 'text': text, 'disable_web_page_preview': 'true'},
                                 timeout=30)
    except requests.RequestException as e:
        # The error text can include the URL, which contains the bot token
        raise RuntimeError(f"Could not reach Telegram ({type(e).__name__})") from None
    if response.status_code != 200:
        raise RuntimeError(f"Telegram refused the message (HTTP {response.status_code}): {response.text[:200]}")


def send_email(subject, text):
    host = env('SMTP_HOST')
    port = int(env('SMTP_PORT', '587'))
    user, password = env('SMTP_USER'), env('SMTP_PASSWORD')
    recipients = [a.strip() for a in env('ALERT_EMAIL_TO', '').split(',') if a.strip()]

    message = EmailMessage()
    message['Subject'] = subject
    message['From'] = env('ALERT_EMAIL_FROM', user)
    message['To'] = ', '.join(recipients)
    message.set_content(text)

    smtp_class = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with smtp_class(host, port, timeout=30) as smtp:
        if port != 465:
            smtp.starttls()
        if user:
            smtp.login(user, password or '')
        smtp.send_message(message)


def destinations():
    """Which senders are configured."""
    found = []
    if env('TELEGRAM_BOT_TOKEN') and env('TELEGRAM_CHAT_ID'):
        found.append('telegram')
    if env('SMTP_HOST') and env('ALERT_EMAIL_TO'):
        found.append('email')
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--dry-run', action='store_true', help="Print the message instead of sending it")
    parser.add_argument('--force', action='store_true', help="Send even if today is not a purchase day")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')

    today = india_today()
    settings = load_settings()
    targets = destinations()
    if not targets and not args.dry_run:
        logger.error("Nothing to send to: set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, "
                     "or SMTP_HOST and ALERT_EMAIL_TO (see README).")
        return 1

    prices = load_prices(settings['commodity'], settings['channel'], settings['costs'])
    if prices.empty:
        logger.error("Could not load prices for %s (%s).", settings['commodity'], settings['channel'])
        return 1

    status = plan_status(prices, settings['channel'], settings['costs'], settings['monthly_budget'],
                         settings['frequency'], settings['buy_day'],
                         spent_this_month=recorded_spend(settings['owner'], today), today=today)
    if not status['next']['is_today'] and not args.force:
        logger.info("Not a purchase day; next purchase %s.", f"{status['next']['date']:%a %d %b %Y}")
        return 0

    text = build_message(status, settings)
    if args.dry_run:
        print(text)
        return 0

    subject = f"{settings['commodity'].title()} purchase today: {inr(status['purchase']['spend'])}"
    failures = 0
    for target in targets:
        try:
            if target == 'telegram':
                send_telegram(env('TELEGRAM_BOT_TOKEN'), env('TELEGRAM_CHAT_ID'), text)
            else:
                send_email(subject, text)
            logger.info("Sent by %s.", target)
        except Exception as e:
            failures += 1
            logger.error("Sending by %s failed: %s", target, e)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
