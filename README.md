# NSE Live Dashboard

Dark-theme trading dashboard with 15-minute auto-refresh, Plotly charts, and full technical analysis.

## Features
- **Live NSE data** via yfinance (Nifty 50, Bank Nifty, top 20 large-cap stocks)
- **RSI, MACD, ADX** indicators with buy/sell signals
- **Volume Spike Detection** using Z-score
- **Support & Resistance** levels (pivot-based)
- **RRG (Relative Rotation Graph)** — all symbols vs Nifty 50
- **SQLite persistence** — data survives restarts
- **Auto-refresh** every 15 minutes (scheduler built-in)
- **Dark terminal-style UI** with Plotly candlestick charts

## Setup

```bash
# 1. Create a virtual environment (recommended)
python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate.bat     # Windows

# 2. Install dependencies
pip install -r requirements.txt

# 3. Run
python app.py
```

## Open Dashboard

Go to: http://localhost:5050

## Usage

- Click any symbol in the left sidebar → opens detailed chart view
- **Overview tab** → sortable table of all symbols
- **RRG tab** → interactive Relative Rotation Graph
- **Signals tab** → only symbols with volume spikes or RSI/MACD alerts
- **↻ Refresh Now** button → triggers immediate data fetch
- Data auto-fetches every 15 min in background

## Notes

- First startup fetches ~5 days of 15-min history (takes ~30-60 seconds)
- yfinance data has a ~15-20 min delay for free tier
- NSE market hours: 9:15 AM – 3:30 PM IST (Mon–Fri)
- Data stored in `nse_data.db` (SQLite, same folder as app.py)

## File Structure

```
nse_dashboard/
├── app.py            ← Flask server + scheduler
├── database.py       ← SQLite read/write
├── analysis.py       ← RSI, MACD, ADX, S&R, RRG, Volume
├── requirements.txt
├── nse_data.db       ← Created on first run
└── templates/
    └── dashboard.html ← Dark UI with Plotly
```
