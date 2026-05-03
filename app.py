import os
import json
import time
import logging
from datetime import datetime, timedelta
from flask import Flask, jsonify, render_template, request
from apscheduler.schedulers.background import BackgroundScheduler
import yfinance as yf
import pandas as pd

from database import init_db, upsert_ohlcv, fetch_ohlcv, fetch_latest_close
from analysis import analyze_symbol, calc_rrg

logging.basicConfig(level=logging.INFO, format='[%(asctime)s] %(levelname)s: %(message)s')
log = logging.getLogger(__name__)

app = Flask(__name__)

# Sanitize NaN/Inf before JSON serialization
import math

def sanitize(obj):
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(v) for v in obj]
    return obj

# ── NSE Symbols ───────────────────────────────────────────────────────────────
INDICES = {
    "NIFTY50":   "^NSEI",
    "BANKNIFTY": "^NSEBANK",
}

LARGE_CAP_STOCKS = {
    "RELIANCE":   "RELIANCE.NS",
    "TCS":        "TCS.NS",
    "HDFCBANK":   "HDFCBANK.NS",
    "INFY":       "INFY.NS",
    "ICICIBANK":  "ICICIBANK.NS",
    "HINDUNILVR": "HINDUNILVR.NS",
    "SBIN":       "SBIN.NS",
    "BAJFINANCE": "BAJFINANCE.NS",
    "BHARTIARTL": "BHARTIARTL.NS",
    "KOTAKBANK":  "KOTAKBANK.NS",
    "LT":         "LT.NS",
    "AXISBANK":   "AXISBANK.NS",
    "ASIANPAINT": "ASIANPAINT.NS",
    "MARUTI":     "MARUTI.NS",
    "SUNPHARMA":  "SUNPHARMA.NS",
    "TITAN":      "TITAN.NS",
    "WIPRO":      "WIPRO.NS",
    "NESTLEIND":  "NESTLEIND.NS",
    "ULTRACEMCO": "ULTRACEMCO.NS",
    "POWERGRID":  "POWERGRID.NS",
}

ALL_SYMBOLS = {**INDICES, **LARGE_CAP_STOCKS}
BENCHMARK = "NIFTY50"

# In-memory cache
_analysis_cache = {}
_rrg_cache = {}
_last_fetch = None
_fetch_status = {"status": "idle", "last_run": None, "errors": []}

# ── Data Fetcher ──────────────────────────────────────────────────────────────
def fetch_symbol(name, ticker):
    try:
        log.info(f"Fetching {name} ({ticker})...")
        df = yf.download(ticker, period="5d", interval="15m", progress=False, auto_adjust=True)
        if df.empty:
            log.warning(f"No data for {name}")
            return False

        # Flatten MultiIndex columns if present
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        df = df.rename(columns={
            'Open': 'Open', 'High': 'High', 'Low': 'Low',
            'Close': 'Close', 'Volume': 'Volume'
        })
        upsert_ohlcv(name, df)
        log.info(f"  ✓ {name}: {len(df)} rows stored")
        return True
    except Exception as e:
        log.error(f"  ✗ {name}: {e}")
        return False

def fetch_all():
    global _last_fetch, _fetch_status
    log.info("=== Starting scheduled data fetch ===")
    _fetch_status['status'] = 'fetching'
    _fetch_status['errors'] = []

    errors = []
    for name, ticker in ALL_SYMBOLS.items():
        ok = fetch_symbol(name, ticker)
        if not ok:
            errors.append(name)
        time.sleep(0.5)  # polite delay

    _last_fetch = datetime.now()
    _fetch_status['last_run'] = _last_fetch.strftime("%Y-%m-%d %H:%M:%S")
    _fetch_status['status'] = 'ok' if not errors else 'partial'
    _fetch_status['errors'] = errors

    # Rebuild analysis cache
    rebuild_cache()
    log.info("=== Fetch complete ===")

def rebuild_cache():
    global _analysis_cache, _rrg_cache
    log.info("Rebuilding analysis cache...")

    symbols_data = {}
    for name in ALL_SYMBOLS:
        df = fetch_ohlcv(name, limit=300)
        if not df.empty:
            symbols_data[name] = df

    new_cache = {}
    for name, df in symbols_data.items():
        result = analyze_symbol(df)
        if result:
            new_cache[name] = result

    _analysis_cache = new_cache

    # RRG
    _rrg_cache = calc_rrg(symbols_data, BENCHMARK)
    log.info(f"Cache rebuilt: {len(_analysis_cache)} symbols analyzed")

# ── Flask Routes ──────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("dashboard.html",
                           symbols=list(ALL_SYMBOLS.keys()),
                           indices=list(INDICES.keys()),
                           stocks=list(LARGE_CAP_STOCKS.keys()),
                           benchmark=BENCHMARK)

@app.route("/api/status")
def api_status():
    return jsonify({
        "fetch_status": _fetch_status,
        "cached_symbols": list(_analysis_cache.keys()),
        "total_symbols": len(ALL_SYMBOLS),
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })

@app.route("/api/overview")
def api_overview():
    overview = []
    for name in ALL_SYMBOLS:
        if name in _analysis_cache:
            d = _analysis_cache[name]
            rrg = _rrg_cache.get(name, {})
            overview.append({
                "symbol": name,
                "close": d.get("close"),
                "change_pct": d.get("change_pct"),
                "rsi": d.get("rsi"),
                "rsi_signal": d.get("rsi_signal"),
                "macd_crossover": d.get("macd_crossover"),
                "adx": d.get("adx"),
                "trend_strength": d.get("trend_strength"),
                "volume_spike": d.get("volume_spike"),
                "volume_z": d.get("volume_z"),
                "quadrant": rrg.get("quadrant", "N/A"),
            })
    return jsonify(sanitize(overview))

@app.route("/api/symbol/<name>")
def api_symbol(name):
    name = name.upper()
    if name not in _analysis_cache:
        return jsonify({"error": f"{name} not in cache. Wait for next fetch."}), 404
    data = _analysis_cache[name].copy()
    rrg = _rrg_cache.get(name, {})
    data['rrg'] = rrg
    return jsonify(sanitize(data))

@app.route("/api/rrg")
def api_rrg():
    return jsonify(_rrg_cache)

@app.route("/api/refresh", methods=["POST"])
def api_refresh():
    import threading
    t = threading.Thread(target=fetch_all)
    t.daemon = True
    t.start()
    return jsonify({"message": "Refresh triggered in background"})

# ── Startup ───────────────────────────────────────────────────────────────────
def startup():
    init_db()
    log.info("Running initial data fetch on startup...")
    fetch_all()


PORT = int(os.environ.get("PORT", 5050))


if __name__ == "__main__":
    startup()

    scheduler = BackgroundScheduler()
    scheduler.add_job(fetch_all, 'interval', minutes=15, id='nse_fetch')
    scheduler.start()
    log.info("Scheduler started — fetching every 15 minutes")

    try:
        app.run(debug=False, port=PORT, use_reloader=False)
    except (KeyboardInterrupt, SystemExit):
        scheduler.shutdown()
        log.info("Shutting down.")
