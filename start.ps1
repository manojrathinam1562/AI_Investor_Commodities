# AI Commodity Investment Tool - Launch Script

Write-Host "🚀 Starting AI Commodity Investment Tool..." -ForegroundColor Cyan
Write-Host ""

# Check if virtual environment exists
if (Test-Path ".venv\Scripts\python.exe") {
    Write-Host "✅ Virtual environment found" -ForegroundColor Green
} else {
    Write-Host "⚠️  Virtual environment not found. Creating..." -ForegroundColor Yellow
    python -m venv .venv
    Write-Host "✅ Virtual environment created" -ForegroundColor Green
}

# Activate virtual environment and install dependencies
Write-Host "📦 Checking dependencies..." -ForegroundColor Cyan
& .venv\Scripts\python.exe -m pip install -q --upgrade pip
& .venv\Scripts\python.exe -m pip install -q -r requirements.txt

Write-Host "✅ Dependencies installed" -ForegroundColor Green
Write-Host ""
Write-Host "🌐 Launching Streamlit Dashboard..." -ForegroundColor Cyan
Write-Host "📊 Dashboard will open in your browser automatically" -ForegroundColor Yellow
Write-Host "💡 Press Ctrl+C to stop the server" -ForegroundColor Yellow
Write-Host ""
Write-Host "===================================================" -ForegroundColor DarkGray
Write-Host ""

# Launch Streamlit
& .venv\Scripts\python.exe -m streamlit run app.py
