import sqlite3
import pandas as pd
from datetime import datetime
import os

DB_PATH = "nse_data.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS ohlcv (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            open REAL, high REAL, low REAL, close REAL, volume REAL,
            UNIQUE(symbol, timestamp)
        )
    """)
    c.execute("CREATE INDEX IF NOT EXISTS idx_sym_ts ON ohlcv(symbol, timestamp)")
    conn.commit()
    conn.close()
    print("[DB] Initialized.")

def upsert_ohlcv(symbol, df):
    if df is None or df.empty:
        return
    conn = get_conn()
    c = conn.cursor()
    for ts, row in df.iterrows():
        ts_str = str(ts)
        try:
            c.execute("""
                INSERT OR REPLACE INTO ohlcv (symbol, timestamp, open, high, low, close, volume)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (symbol, ts_str, float(row.get('Open', 0)), float(row.get('High', 0)),
                  float(row.get('Low', 0)), float(row.get('Close', 0)), float(row.get('Volume', 0))))
        except Exception as e:
            pass
    conn.commit()
    conn.close()

def fetch_ohlcv(symbol, limit=200):
    conn = get_conn()
    df = pd.read_sql_query(
        "SELECT * FROM ohlcv WHERE symbol=? ORDER BY timestamp DESC LIMIT ?",
        conn, params=(symbol, limit)
    )
    conn.close()
    if df.empty:
        return df
    df = df.sort_values("timestamp").reset_index(drop=True)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    return df

def fetch_latest_close(symbol):
    conn = get_conn()
    c = conn.cursor()
    row = c.execute("SELECT close, timestamp FROM ohlcv WHERE symbol=? ORDER BY timestamp DESC LIMIT 1", (symbol,)).fetchone()
    conn.close()
    if row:
        return float(row['close']), row['timestamp']
    return None, None

def get_all_symbols():
    conn = get_conn()
    c = conn.cursor()
    rows = c.execute("SELECT DISTINCT symbol FROM ohlcv").fetchall()
    conn.close()
    return [r['symbol'] for r in rows]
