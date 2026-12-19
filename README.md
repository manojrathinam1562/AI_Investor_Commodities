# 💰 Gold & Silver Companion (India)

An honest helper for buying gold and silver regularly in India. It works out your own plan's purchases, shows what each way of buying really costs, keeps everything you own in one place at what it would actually fetch, and shows the evidence on whether timing purchases helps.

**It does not give investment advice or predict prices.**

## Why it is built this way

The app started as "AI tells you the best day to buy". Tested on 10–15 years of real prices, that idea does not hold up:

| Gold, Jan 2017 – Nov 2026, ₹10,000/month | Average cost vs a daily SIP |
|---|---|
| Price-score "Smart" rule (buy more when low) | +0.09% (within what luck gives) |
| Perfect foresight: all money on each month's cheapest day (impossible) | +2.92% |
| A trend-and-average price forecast | Less accurate than "the price stays the same" |

What does make a large, certain difference is **how you buy**. Over 5 years at ₹10,000 a month, costs eat about 1.5–2% through a gold mutual fund or ETF, 6% through digital gold, 8% through coins or bars, and 16% through jewellery. So the app is built around that.

## 🌟 What it does

- **🏠 Today** — your plan (budget, metal, way of buying, monthly / weekly / daily) and the next purchase in units or grams, using the budget left this month. Shows what your way of buying costs compared with the cheapest, and the price score as context only.
- **💸 Where to Buy** — ETF, gold mutual fund, digital gold, coins/bars and jewellery compared over your holding period, including GST, premiums, making charges, stamp duty, brokerage, expense ratios and resale discounts.
- **📦 My Gold** — everything you own, including jewellery by karat, valued at what it would fetch if sold today, with estimated tax on selling, what you would take home, and your annual return (XIRR).
- **🔬 Does Timing Help?** — the evidence above, replayed on COMEX or NSE ETF prices for any period.
- **🔔 Purchase reminder** — a Telegram or email message on your purchase days, from GitHub Actions.

## 🚀 Quick Start

```bash
pip install -r requirements.txt
streamlit run app.py
```

On Windows, if `pip` is not recognised, use `py -m pip install -r requirements.txt` and `py -m streamlit run app.py`.

Run the tests (they use generated prices, no internet needed):
```bash
pip install -r requirements-dev.txt
pytest
```

## 💸 Costs used (defaults, editable in the app)

| Route | Main costs |
|---|---|
| ETF on NSE (GOLDBEES / SILVERBEES) | 0.015% stamp duty, brokerage per order (₹0 at many discount brokers), about 0.8% a year expense ratio. Whole units only |
| Gold/silver mutual fund (fund of funds) | About 0.6% a year in total (the fund's own expense plus the ETF it holds). No GST, brokerage or demat account |
| Digital gold/silver | 3% GST, about 1.5% platform premium, about 1.5% below market on sale. Not regulated by SEBI or RBI |
| Coins or bars | 3% GST, about 3% premium, about 2% deduction on sale |
| Jewellery | 3% GST on the metal, about 12% making charges with 5% GST on them, about 3% deduction on sale |

Import duty on gold and silver is about **15% since 13 May 2026** (6% before). It is part of the market price for every route.

## 🧾 Tax on selling (estimates)

Long-term gains are taxed at 12.5% plus 4% cess; short-term gains at your income-tax slab rate. ETFs count as long-term after **12 months**; physical, digital, jewellery and gold mutual funds after **24 months**. Losses are netted against gains. Surcharge and Sovereign Gold Bonds are not modelled. Check with a tax adviser before acting.

## 🗄️ Saving Your Records

- **On your computer**: a SQLite file, `data/portfolio.db`, created automatically. Records from the old `data/investment_history.csv` are copied in on first run (the file is then renamed to `investment_history.csv.imported`).
- **Deployed** (Streamlit Cloud wipes its disk on restart): set `DATABASE_URL` to a hosted Postgres database, as an environment variable or a Streamlit secret. See [DEPLOY.md](DEPLOY.md).
- **My Gold → Import / export** downloads and uploads your records as CSV.

## 🔒 Sign-in

Without sign-in the app has one shared portfolio, which is fine on your own computer. To give each person their own, add an `[auth]` section to `.streamlit/secrets.toml` (or the cloud app's Secrets); visitors then sign in with Google and only see their own records. Steps are in [DEPLOY.md](DEPLOY.md).

## 🔔 Purchase Reminder

`daily_alert.py` sends your plan's purchase by Telegram and/or email on purchase days (nothing on other days); `.github/workflows/daily-alert.yml` runs it at 08:47 IST every weekday. In the GitHub repository open **Settings → Secrets and variables → Actions** and add:

| Name | Kind | What to put |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Secret | Token from [@BotFather](https://t.me/BotFather) (`/newbot`) |
| `TELEGRAM_CHAT_ID` | Secret | Send your bot a message, open `https://api.telegram.org/bot<token>/getUpdates` and copy `chat.id` |
| `SMTP_USER`, `SMTP_PASSWORD` | Secret | For email instead of (or as well as) Telegram; with Gmail use an [app password](https://support.google.com/accounts/answer/185833) |
| `SMTP_HOST`, `ALERT_EMAIL_TO` | Variable | e.g. `smtp.gmail.com` and your address (`SMTP_PORT` defaults to 587) |
| `DATABASE_URL` | Secret | Optional: the app's Postgres database, so the reminder knows what you already bought |
| `ALERT_OWNER` | Variable | With sign-in, your sign-in email (default `local`) |
| `ALERT_MONTHLY_BUDGET`, `ALERT_COMMODITY`, `ALERT_CHANNEL` | Variable | e.g. `10000`, `gold`, `etf` (or `mutual_fund`, `digital`, `physical`) |
| `ALERT_FREQUENCY`, `ALERT_BUY_DAY` | Variable | `monthly` with a day of the month, `weekly` with 0–4 for Monday–Friday, or `daily` |

Test from the **Actions** tab with **Run workflow**, or locally:

```bash
python daily_alert.py --dry-run --force
```

GitHub runs scheduled workflows only from the default branch, and pauses them in public repositories after 60 days without commits.

## 📊 Data Sources

- **Gold/silver**: COMEX futures (GC=F, SI=F) via Yahoo Finance, converted to ₹ per gram at each day's USD/INR rate (INR=X), plus import duty
- **ETFs**: GOLDBEES.NS (since 2009) and SILVERBEES.NS (since February 2022); also used to estimate mutual fund values, whose NAVs are not on Yahoo
- One-off bad quotes (such as two GOLDBEES days in December 2019 priced at 1/100) are dropped

## ⚠️ Before publishing this app

- **Regulation**: telling the public what to buy can count as investment advice on SEBI-regulated securities (ETFs, mutual funds), which can require SEBI registration. The app is designed as a calculator for the user's own plan, but check with a SEBI-registered adviser or lawyer before publishing.
- **Play Store**: this is a Streamlit web app. Publishing it as an Android app needs a wrapper such as a Trusted Web Activity, or a rewrite.
- **Rates change**: duty, GST, tax rules and fund expenses change; the defaults were checked in December 2026.

## 📝 Project Structure

```
AI_Investor_Commodities/
├── app.py                    # Streamlit app (4 pages)
├── config.py                 # Defaults: costs, duty, tax, plan, data
├── channels.py               # Ways of buying: prices, costs, whole units, cost comparison
├── plan.py                   # Purchase days and amounts for a regular plan
├── advisor.py                # Your plan's next purchase (shared by app and reminder)
├── tax.py                    # Tax on selling (estimate)
├── investment_tracker.py     # Your purchases and holdings
├── storage.py                # Database (SQLite or Postgres), one portfolio per owner
├── portfolio_analysis.py     # Valuation, XIRR, buying-day check
├── data_fetcher.py           # Prices with daily USD/INR conversion
├── ai_analysis.py            # Price score (context only) and forecast check
├── smart_allocator.py        # The timing rule that was tested
├── backtest.py               # The timing test
├── daily_alert.py            # Telegram / email purchase reminder
├── .github/workflows/        # Reminder schedule
├── tests/                    # pytest suite (generated prices, no network)
├── requirements.txt          # Python dependencies
└── DEPLOY.md                 # Deployment instructions
```

## ⚠️ Disclaimer

For education and personal record-keeping only. Not financial, tax or legal advice. Commodity prices are volatile.

---

Built for Indian gold and silver savers 🇮🇳
