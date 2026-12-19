# Roadmap: Gold & Silver Companion to the Play Store

Saved December 2026 so work can resume later. The app on branch `claude/quirky-cray-bprgkf` is a working Streamlit prototype (115 passing tests). This file records what was learned and what to do next.

## What the evidence showed (why the app is built around costs)

- Timing purchases within a month does not work: the price-score "Smart" rule beat a daily SIP by +0.09% on gold over 10 years (within luck). Even perfect foresight caps timing at about +2.9%. A simple price forecast was less accurate than "the price stays the same".
- How you buy matters far more. Over 5 years at ₹10,000/month, costs take about 1.5% (gold mutual fund), 2.0% (ETF), 5.8% (digital gold), 7.6% (coins/bars) and 16.1% (jewellery).
- So the product is an honest companion: your own plan, true costs per route, all your gold (including jewellery) valued at what it would fetch, tax on selling, and the timing evidence. No buy/sell calls.

## Blockers to clear before building the store version

1. **Price data licence.** `yfinance` / Yahoo Finance is for personal use only. Options: a paid metals price API (COMEX-based prices), NSE's data licence for ETF prices (it covers delayed data too), and AMFI's daily mutual fund NAV file (would replace the ETF-based estimate; check its terms). Price this first; it is likely the largest running cost.
2. **SEBI.** Telling the public what to buy can count as investment advice needing SEBI registration. Since August 2024, SEBI-regulated firms cannot pay unregistered people who give recommendations, which affects referral income. Keep the app a calculator and tracker of the user's own plan (user picks any ETF or fund). Get a written opinion from a lawyer or SEBI-registered adviser before launch.
3. **Data protection (DPDP Act 2023).** Keep holdings on the user's phone (local-first) to avoid most obligations; offer encrypted cloud backup only as an opt-in.
4. **Name.** Drop "AI Investor"; it no longer describes the app.

## Technical plan

Streamlit cannot become a good Android app (needs an always-on server, free hosting sleeps, no phone notifications). Split it:

| Part | Built with | Holds |
|---|---|---|
| Server (reuses this repo's Python) | FastAPI on a small host | Daily prices from the licensed source; current duty/GST/tax rates served as remote config (a duty change like May 2026's then needs no app update); the timing evidence, recalculated weekly |
| Phone app | Flutter (Android first, iOS later) | Plan, reminders as local notifications, cost comparison, holdings in an on-device database, tax estimate |

The logic to port to Dart (channels, plan, tax) is about 300 lines; the existing pytest suite defines its behaviour.

Play Store: US$25 developer account; privacy policy and Data safety form; financial features declaration; new personal developer accounts must run a closed test with at least 12 testers for 14 days before public release.

## Making money

- **Main model: freemium "Pro"** at roughly ₹499–599 a year via Google Play Billing (Google keeps 15% of subscriptions). Free: plan, reminders, cost comparison, basic tracking. Pro: family members, backup and sync, a capital-gains statement ready for the income-tax return, jewellery bills and photos, price alerts.
- **Add-on:** the tax statement as a one-off purchase around tax-filing season.
- **Later:** tools for SEBI-registered advisers and mutual fund distributors (client gold reports).
- **Avoid:** ads (low pay in India, and finance ads undermine trust). Broker or digital-gold referral fees conflict with ranking routes by cost and run into the SEBI rule above; only with disclosure and never changing the ranking.
- Expect only a small share of free users (often 1–5% in subscription apps) to pay, so test demand cheaply first.

## Order of work

1. **Validate (2–4 weeks):** talk to about 20 regular gold buyers; one-page website with a waitlist; legal opinion; price the data licence; pick a new name.
2. **First release (6–10 weeks):** FastAPI server plus Flutter app with plan, reminders, cost comparison, holdings including jewellery, tax estimate; closed test; Play Store launch.
3. **Pro:** Play Billing, tax statement, family members, backup.
4. **Grow:** honest guides on gold costs for search traffic, a tax-season push, then adviser tools.

**Next concrete step when resuming:** turn `channels.py`, `plan.py`, `tax.py`, `portfolio_analysis.py` and the price fetching into a tested FastAPI service (prices, rates, plan, costs, tax endpoints).

## Still open from the original list

- CI: run `pytest` on GitHub Actions for every push; pin exact package versions.
- Merge this branch into `main` (needed for the reminder's schedule to run).
