# 💰 AI Commodity Investment Tool (India)

Smart daily investment allocation for Gold & Silver with AI-powered price predictions.

## 🌟 Features

- **Real-time pricing**: Live COMEX gold/silver prices with dynamic USD/INR conversion
- **AI predictions**: Machine learning forecasts for next 22 trading days
- **Smart allocation**: Invest more when prices are low, less when high
- **Portfolio tracking**: Track all investments with ROI calculations
- **Strategy comparison**: Compare smart allocation vs traditional DCA
- **Mobile ready**: Works on phones, tablets, desktops - add to home screen!

## 🚀 Quick Start

### Run Locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

### Deploy to Cloud
See [DEPLOY.md](DEPLOY.md) for full deployment instructions to Streamlit Cloud.

## 📱 Mobile Access

This tool is optimized for mobile devices:
- Responsive design adapts to any screen size
- Touch-friendly 48px buttons
- Works offline after first load
- Add to home screen for app-like experience

## 💡 How It Works

1. **Select Budget**: Set your monthly investment amount (₹)
2. **Choose Commodity**: Gold or Silver
3. **View Analysis**: Current prices, AI predictions, smart recommendations
4. **Track Portfolio**: Record investments and monitor ROI

## 📊 Data Sources

- **Gold/Silver Prices**: COMEX (GC=F, SI=F) via Yahoo Finance
- **Currency Rate**: Live USD/INR from Yahoo Finance (INR=X)
- **Conversions**: Accurate troy ounce to gram calculations (31.1035)

## ⚙️ Configuration

Edit `config.py` to customize:
- `DEFAULT_MONTHLY_BUDGET`: Default monthly budget (₹250,000)
- `ANALYSIS_PERIOD`: Historical analysis days (default: 60)
- Currency and symbol settings

## 🎯 Investment Strategy

**Smart Allocation Algorithm:**
- When prices are LOW → Invest MORE (up to 2x daily average)
- When prices are HIGH → Invest LESS (down to 0.5x daily average)
- Result: Better cost averaging than traditional fixed SIP

## 📝 Project Structure

```
AI_Investment/
├── app.py                    # Main Streamlit app
├── config.py                 # Configuration settings
├── data_fetcher.py           # Live price data with USD/INR conversion
├── ai_analysis.py            # ML predictions (ensemble forecasting)
├── smart_allocator.py        # Investment allocation logic
├── investment_tracker.py     # Portfolio tracking
├── .streamlit/
│   └── config.toml          # Streamlit theme & server config
├── requirements.txt          # Python dependencies
├── README.md                 # This file
└── DEPLOY.md                # Deployment instructions

```

## ⚠️ Disclaimer

This tool is for **educational purposes only**. Not financial advice. Commodity prices are volatile - invest responsibly and do your own research.

---

Built for Indian commodity investors 🇮🇳
