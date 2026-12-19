"""
Daily alert - sends today's investment suggestion by Telegram and/or email

Meant to run every weekday morning from GitHub Actions
(.github/workflows/daily-alert.yml), but works anywhere:

    python daily_alert.py --dry-run     # print the message, send nothing

Settings come from environment variables; empty ones use the defaults.

Plan:
    ALERT_MONTHLY_BUDGET   Rupees per month (default: config.DEFAULT_MONTHLY_BUDGET)
    ALERT_COMMODITY        gold or silver (default: gold)
    ALERT_CHANNEL          physical, digital or etf (default: config.DEFAULT_CHANNEL)
    ALERT_ANALYSIS_DAYS    Price score window in trading days (default: config.DEFAULT_ANALYSIS_DAYS)
    ALERT_IMPORT_DUTY      Import duty in % for physical/digital (default: config.IMPORT_DUTY)
    ALERT_BROKERAGE        ETF brokerage per order in rupees (default: config.CHANNEL_DEFAULTS)

Where to send (set one or both):
    TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
    SMTP_HOST, SMTP_PORT (default 587; 465 means SSL), SMTP_USER, SMTP_PASSWORD,
    ALERT_EMAIL_TO (comma-separated), ALERT_EMAIL_FROM (default: SMTP_USER)

What was already bought this month:
    DATABASE_URL           The app's database; without it the alert assumes
                           every suggestion this month was followed
    ALERT_OWNER            Whose records to read (default: local, the
                           single-user portfolio; use your sign-in email if
                           the app has login)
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
from advisor import india_today, todays_suggestion
from channels import CHANNELS, buy_price, default_costs, market_prices, sell_price
from data_fetcher import CommodityDataFetcher

logger = logging.getLogger('daily_alert')

TELEGRAM_API = "https://api.telegram.org/bot{token}/sendMessage"


def env(name, default=None):
    """Environment variable, treating empty strings as unset."""
    value = os.environ.get(name, '').strip()
    return value if value else default


def load_settings():
    commodity = env('ALERT_COMMODITY', 'gold').lower()
    channel = env('ALERT_CHANNEL', config.DEFAULT_CHANNEL).lower()
    if commodity not in ('gold', 'silver'):
        raise SystemExit(f"ALERT_COMMODITY must be gold or silver, not {commodity!r}")
    if channel not in CHANNELS:
        raise SystemExit(f"ALERT_CHANNEL must be one of {', '.join(CHANNELS)}, not {channel!r}")

    costs = default_costs(channel, commodity)
    if env('ALERT_IMPORT_DUTY') and channel != 'etf':
        costs = replace(costs, import_duty=float(env('ALERT_IMPORT_DUTY')) / 100)
    if env('ALERT_BROKERAGE') and channel == 'etf':
        costs = replace(costs, brokerage_per_order=float(env('ALERT_BROKERAGE')))

    return {
        'commodity': commodity,
        'channel': channel,
        'costs': costs,
        'monthly_budget': float(env('ALERT_MONTHLY_BUDGET', config.DEFAULT_MONTHLY_BUDGET)),
        'analysis_days': int(env('ALERT_ANALYSIS_DAYS', config.DEFAULT_ANALYSIS_DAYS)),
        'owner': env('ALERT_OWNER', 'local'),
    }


def load_prices(commodity, channel, costs, fetcher=None):
    fetcher = fetcher or CommodityDataFetcher()
    if channel == 'etf':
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


def build_message(suggestion, commodity, channel, costs, monthly_budget):
    """Plain-text message (no Markdown, so Telegram shows it as is)."""
    signal = suggestion['signal']
    allocation = suggestion['allocation']
    bought = suggestion['purchase']
    price = signal['current_price']
    today = suggestion['today']
    unit = CHANNELS[channel].unit

    lines = [
        f"💰 {commodity.title()} · {today:%a %d %b %Y}",
        f"Price score {signal['price_score']:.0f}/100: {signal['recommendation']}",
        "",
    ]

    if suggestion['remaining_budget'] <= 0:
        lines.append(f"✅ This month's budget of {inr(monthly_budget)} is already invested. Nothing to buy today.")
    elif channel == 'etf':
        symbol = config.ETF_SYMBOLS[commodity].replace('.NS', '')
        if bought['quantity'] < 1:
            lines.append(f"🛒 Today: skip. {inr(allocation['daily_amount'])} is less than one {symbol} unit "
                         f"(₹{price:,.2f}). The money stays in this month's budget.")
        else:
            lines.append(f"🛒 Today: buy {int(bought['quantity'])} units of {symbol} for {inr(bought['spend'])} "
                         f"(₹{price:,.2f} per unit at the last close).")
    else:
        lines.append(f"🛒 Today: {inr(bought['spend'])} buys {bought['quantity']:.4f} g "
                     f"at about {inr(buy_price(price, channel, costs))}/g including GST and premium "
                     f"(market {inr(price)}/g; sells back for about {inr(sell_price(price, channel, costs))}/g).")

    source = ("assuming you followed every suggestion this month" if suggestion['spent_is_assumed']
              else "from your recorded investments")
    lines += [
        f"That is {allocation['multiplier']:.2f}× the base amount of {inr(allocation['base_amount'])}.",
        "",
        f"Budget left this month: {inr(suggestion['remaining_budget'])} of {inr(monthly_budget)} over "
        f"{suggestion['days_left']} trading day{'s' if suggestion['days_left'] != 1 else ''} ({source}).",
        f"Prices as of {signal['price_date']:%d %b %Y}; per {unit}, {CHANNELS[channel].label}.",
        "Educational tool, not financial advice.",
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
        # Never log the URL: it contains the bot token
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
    parser.add_argument('--force', action='store_true', help="Run on a weekend too")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')

    today = india_today()
    if today.weekday() >= 5 and not args.force:
        logger.info("Weekend in India: no alert.")
        return 0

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

    suggestion = todays_suggestion(
        prices, settings['channel'], settings['costs'], settings['monthly_budget'], settings['analysis_days'],
        spent_this_month=recorded_spend(settings['owner'], today), today=today)
    text = build_message(suggestion, settings['commodity'], settings['channel'], settings['costs'],
                         settings['monthly_budget'])

    if args.dry_run:
        print(text)
        return 0

    subject = f"{settings['commodity'].title()} today: {inr(suggestion['purchase']['spend'])}"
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
