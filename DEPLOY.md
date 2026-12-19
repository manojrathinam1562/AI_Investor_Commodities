# 🚀 Deployment Guide - Streamlit Cloud

## Prerequisites
- GitHub account
- All project files committed to GitHub repository

## Step 1: Create GitHub Repository

```bash
# Initialize git (if not already done)
git init

# Add all files
git add .

# Commit
git commit -m "Initial commit - AI Investment Tool"

# Create repository on GitHub, then:
git remote add origin https://github.com/YOUR_USERNAME/ai-investment-india.git
git branch -M main
git push -u origin main
```

## Step 2: Deploy to Streamlit Cloud

1. Go to https://share.streamlit.io/
2. Click "New app"
3. Connect your GitHub repository
4. Select:
   - **Repository**: your-username/ai-investment-india
   - **Branch**: main
   - **Main file path**: app.py
5. Click "Deploy"

## Step 2b: Keep Portfolios Safe (before sharing the link)

Streamlit Cloud wipes the app's disk whenever it restarts, so the default SQLite file loses your records. Before relying on the Portfolio page:

1. **Create a free Postgres database** with any hosted provider (for example Supabase or Neon) and copy its connection string, which looks like `postgresql://user:password@host:5432/dbname`.
2. In Streamlit Cloud, open the app's **Settings → Secrets** and add:
   ```toml
   DATABASE_URL = "postgresql://user:password@host:5432/dbname"
   ```
3. **Add sign-in** so each person sees only their own records (otherwise everyone with the link shares one portfolio). In Google Cloud Console create an OAuth client ("Web application") with the redirect URI `https://your-app-name.streamlit.app/oauth2callback`, then add to the same Secrets box:
   ```toml
   [auth]
   redirect_uri = "https://your-app-name.streamlit.app/oauth2callback"
   cookie_secret = "a long random string"
   client_id = "your-client-id.apps.googleusercontent.com"
   client_secret = "your-client-secret"
   server_metadata_url = "https://accounts.google.com/.well-known/openid-configuration"
   ```

Already have records in `data/investment_history.csv` from an older version? Run the app locally once (it copies them into the database), or use **Portfolio Tracker → Import / export** to upload the file.

## Step 3: Mobile Access

Once deployed, your app will have a URL like:
`https://your-app-name.streamlit.app`

### Add to Phone Home Screen:

**iOS (Safari):**
1. Open the URL in Safari
2. Tap Share button (square with arrow)
3. Scroll down, tap "Add to Home Screen"
4. Name it "AI Investment"
5. Tap "Add"

**Android (Chrome):**
1. Open the URL in Chrome
2. Tap the menu (3 dots)
3. Tap "Add to Home screen"
4. Name it "AI Investment"
5. Tap "Add"

## ✅ What's Already Configured

- ✅ Mobile-responsive CSS (works on all screen sizes)
- ✅ Touch-friendly buttons (48px minimum)
- ✅ Dependencies listed (requirements.txt)
- ✅ Professional theme (blue accents, clean layout)

## 📱 Mobile Features

- **Responsive Design**: Automatically adapts to screen size
- **Touch Optimized**: Large buttons, easy navigation
- **Fast Loading**: Optimized for mobile networks
- **Offline Ready**: Browser caching for quick re-opens

## 🔧 Troubleshooting

**App won't start?**
- Check requirements.txt has all dependencies
- Verify Python version compatibility

**Data not loading?**
- Yahoo Finance might be temporarily unavailable
- Check your internet connection

**Slow on mobile?**
- Use WiFi for initial load
- Data caches after first access

## 🔄 Updates

To update the deployed app:
```bash
git add .
git commit -m "Update: description of changes"
git push
```

Streamlit Cloud auto-deploys on push!

## 💡 Tips

- **Share URL**: Set up sign-in (Step 2b) first, or everyone with the link sees the same portfolio
- **Free Tier**: Handles ~1000 views/month easily
- **Always Available**: Cloud hosting means 24/7 access
- **No Server Needed**: Everything runs on Streamlit's infrastructure

---

Need help? Check [Streamlit Community](https://discuss.streamlit.io/)
