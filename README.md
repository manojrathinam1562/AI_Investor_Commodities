# 💰 AI Commodity Investment Tool (India)

Smart daily investment allocation for Gold & Silver: invest more of your monthly budget on days the price looks cheap, less on days it looks expensive, and check on years of past prices whether that actually beats a plain SIP.

## 🌟 Features

- **Indian prices for how you buy**: NSE ETF units (GOLDBEES / SILVERBEES) at market prices, or grams of digital or physical metal at the COMEX price plus import duty, GST and the seller's premium
- **Today's purchase**: How much to invest today, as whole ETF units or grams, based on the price score and the budget left this month
- **Rest-of-month plan**: Projected amounts for the remaining trading days, with a forecast that is checked against "the price stays the same"
- **Backtest**: Replays up to 15 years, month by month, comparing Smart investing with a Fixed SIP (same amount every day)
- **Where to Buy**: Compares what ETFs, digital metal and coins/bars cost over your holding period
- **Portfolio tracking**: Holdings by metal and way of buying, valued at what they would fetch if sold today, with annual return (XIRR) and a check of whether your buying days beat spreading the money evenly
- **Saved and private**: Records in a database (SQLite locally, Postgres when deployed), with optional Google sign-in so each person sees only their own
- **Daily alert**: Today's suggestion by Telegram or email every weekday morning, from GitHub Actions
- **Mobile ready**: Works on phones, tablets, desktops - add to home screen!

## 🚀 Quick Start

### Run Locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

### Run the tests
```bash
pip install -r requirements-dev.txt
pytest
```
The tests use generated prices, so they need no internet connection.

### Deploy to Cloud
See [DEPLOY.md](DEPLOY.md) for full deployment instructions to Streamlit Cloud.

## 📱 Mobile Access

This tool is optimized for mobile devices:
- Responsive design adapts to any screen size
- Touch-friendly 48px buttons
- Add to home screen for app-like experience

## 💡 How It Works

1. **Price score (0-100)**: 0 means the price is cheap compared with recent history, 100 means expensive. It combines:
   - where today's price sits among the last *N* trading days (40%), where *N* is the Analysis Period
   - price vs the 10- and 30-day moving averages (30%)
   - RSI momentum (20%)
   - position in the Bollinger Bands (10%)
2. **Base amount** = budget left this month ÷ trading days left this month.
3. **Today's amount** = base amount × a multiplier from **3.0×** (score 0) down to **0.2×** (score 100).
4. Spending more today lowers the base for the rest of the month and spending less raises it, so the **monthly budget is always used up** without knowing future prices. Whatever is left goes in on the last trading day.
5. **How You Buy** sets the prices and costs: ETFs are bought in whole units (change stays in the budget); digital and physical metal cost the market price plus 3% GST and the seller's premium.

"Budget left this month" comes from the investments you record in the Portfolio Tracker.

## 🔬 Backtest

The Backtest page compares three ways of investing the same monthly budget over past prices:

| Strategy | What it does |
|---|---|
| Fixed SIP | Same amount every trading day |
| Smart | The daily rule above |
| Smart + cash reserve | Same rule, but money left at month end carries into next month (up to one month of budget) |

Each day's decision uses only the previous day's closing price score, so no future information leaks in. The page reports the difference in average cost per gram, how often Smart won month by month, and a 95% range for the average monthly difference: if that range includes zero, the difference could be luck.

Since both strategies invest the same amount each month, the only difference is *when* in the month the money goes in. Expect small differences (fractions of a percent), not large ones.

**What it found (data to December 2026, ₹10,000/month, 60-day window):** Smart beat Fixed SIP by +0.03% to +0.09% per gram on gold over 10–15 years and by +0.08% to +0.19% on silver, winning 55–62% of months. Every 95% range included zero, so this could be luck. The costs of how you buy (next section) are tens of times larger.

## 💸 Where to Buy

| Route | Main costs (defaults, editable in the app) |
|---|---|
| ETF on NSE | 0.015% stamp duty per buy, brokerage per order (₹0 at many discount brokers), about 0.8% a year expense ratio |
| Digital gold/silver | 3% GST, about 1.5% platform premium, about 1.5% below market on sale. Not regulated by SEBI or RBI |
| Coins or bars | 3% GST, about 3% premium or making charge, about 2% deduction on sale |

Buying every day through a broker that charges ₹20 per order costs 4.4% of a ₹10,000 monthly budget; the app warns about this.

## 🗄️ Saving Your Portfolio

Records are kept in a database, not a CSV file:

- **On your computer**: a SQLite file, `data/portfolio.db`, created automatically. Records from the old `data/investment_history.csv` are copied in on first run, and the file is renamed to `investment_history.csv.imported`.
- **Deployed** (Streamlit Cloud wipes its disk on restart): set `DATABASE_URL` to a hosted Postgres database, as an environment variable or a Streamlit secret. See [DEPLOY.md](DEPLOY.md).

**Portfolio Tracker → Import / export** downloads your records as CSV and uploads them again, for example to move between databases.

## 🔒 Sign-in

Without sign-in the app has one shared portfolio, which is fine on your own computer. To give each person their own portfolio, add an `[auth]` section to `.streamlit/secrets.toml` (or the cloud app's Secrets). The app then asks visitors to sign in with Google, and every record is stored under the signed-in email address. Setup steps are in [DEPLOY.md](DEPLOY.md).

## 🔔 Daily Alert

`daily_alert.py` sends today's suggestion by Telegram and/or email, and `.github/workflows/daily-alert.yml` runs it at 08:47 IST every weekday. To turn it on, in the GitHub repository open **Settings → Secrets and variables → Actions**:

| Name | Kind | What to put |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | Secret | Token from [@BotFather](https://t.me/BotFather) (`/newbot`) |
| `TELEGRAM_CHAT_ID` | Secret | Your chat ID: send your bot a message, then open `https://api.telegram.org/bot<token>/getUpdates` and copy `chat.id` |
| `SMTP_USER`, `SMTP_PASSWORD` | Secret | For email instead of (or as well as) Telegram; with Gmail use an [app password](https://support.google.com/accounts/answer/185833) |
| `SMTP_HOST`, `ALERT_EMAIL_TO` | Variable | e.g. `smtp.gmail.com` and your address (`SMTP_PORT` defaults to 587) |
| `DATABASE_URL` | Secret | Optional: the app's Postgres database, so the alert knows what you already bought this month |
| `ALERT_OWNER` | Variable | With sign-in, your sign-in email (default `local`) |
| `ALERT_MONTHLY_BUDGET`, `ALERT_COMMODITY`, `ALERT_CHANNEL` | Variable | Your plan, e.g. `10000`, `gold`, `etf` |

Without `DATABASE_URL`, the alert assumes you followed every suggestion so far this month. Test it from the **Actions** tab with **Run workflow**, or locally:

```bash
python daily_alert.py --dry-run --force
```

GitHub runs scheduled workflows only from the default branch, and pauses them in public repositories after 60 days without commits.

## 📊 Data Sources

- **Gold/Silver Prices**: COMEX (GC=F, SI=F) via Yahoo Finance
- **Currency Rate**: Daily USD/INR history from Yahoo Finance (INR=X); falls back to `APPROX_USD_TO_INR` if unavailable
- **ETF prices**: GOLDBEES.NS (since 2009) and SILVERBEES.NS (since February 2022) from Yahoo Finance; one-off bad quotes, such as two days in December 2019 priced before a unit split, are dropped
- **Conversions**: Troy ounce to gram (31.1035)
- **Import duty**: about 15% on gold and silver since 13 May 2026 (6% before). It changes often, so check the current rate; for COMEX-based prices, today's rate is applied to all past days

## ⚙️ Configuration

Edit `config.py` to customize:
- `DEFAULT_MONTHLY_BUDGET`: Default monthly budget (₹10,000)
- `DEFAULT_ANALYSIS_DAYS`: Default analysis period (60 trading days)
- `MIN_DAILY_INVESTMENT_RATIO` / `MAX_DAILY_INVESTMENT_RATIO`: Multiplier range (0.2× to 3.0×)
- `SCORE_WEIGHTS`: Weights of the parts of the price score
- `CARRY_OVER_MAX_MONTHS`: Cash reserve cap for the backtest's reserve strategy
- `DEFAULT_CHANNEL`: How you buy when the app starts (`physical`, `digital` or `etf`)
- `IMPORT_DUTY`, `GST_RATE`, `CHANNEL_DEFAULTS`: Default duty, GST and costs per way of buying

## 📝 Project Structure

```
AI_Investor_Commodities/
├── app.py                    # Streamlit app (5 pages)
├── config.py                 # Configuration settings
├── data_fetcher.py           # Price data with daily USD/INR conversion
├── ai_analysis.py            # Price score, forecast and forecast check
├── smart_allocator.py        # Daily investment rule
├── channels.py               # Ways of buying: prices, costs, whole units
├── backtest.py               # Month-by-month replay of the strategies
├── investment_tracker.py     # Portfolio tracking
├── storage.py                # Database (SQLite or Postgres), one portfolio per owner
├── advisor.py                # Today's suggestion, shared by app and alert
├── portfolio_analysis.py     # XIRR and buying-day check
├── daily_alert.py            # Telegram / email alert
├── .github/workflows/        # Daily alert schedule
├── tests/                    # pytest suite (generated prices, no network)
├── requirements.txt          # Python dependencies
├── requirements-dev.txt      # + test dependencies
├── README.md                 # This file
└── DEPLOY.md                 # Deployment instructions
```

## ⚠️ Disclaimer

This tool is for **educational purposes only**. Not financial advice. Commodity prices are volatile - invest responsibly and do your own research.

---

Built for Indian commodity investors 🇮🇳
