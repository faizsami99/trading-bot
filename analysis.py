import pandas as pd
import numpy as np

# ── RSI ──────────────────────────────────────────────────────────────────────
def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(com=period - 1, min_periods=period).mean()
    avg_loss = loss.ewm(com=period - 1, min_periods=period).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

# ── MACD ─────────────────────────────────────────────────────────────────────
def calc_macd(series, fast=12, slow=26, signal=9):
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd = ema_fast - ema_slow
    signal_line = macd.ewm(span=signal, adjust=False).mean()
    hist = macd - signal_line
    return macd, signal_line, hist

# ── ADX ──────────────────────────────────────────────────────────────────────
def calc_adx(df, period=14):
    high = df['high']
    low = df['low']
    close = df['close']

    plus_dm = high.diff()
    minus_dm = low.diff().abs()

    plus_dm[plus_dm < 0] = 0
    minus_dm[minus_dm < 0] = 0

    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    atr = tr.ewm(span=period, adjust=False).mean()
    plus_di = 100 * plus_dm.ewm(span=period, adjust=False).mean() / atr
    minus_di = 100 * minus_dm.ewm(span=period, adjust=False).mean() / atr
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di).replace(0, np.nan)) * 100
    adx = dx.ewm(span=period, adjust=False).mean()
    return adx, plus_di, minus_di

# ── Support & Resistance ──────────────────────────────────────────────────────
def calc_support_resistance(df, window=10):
    levels = []
    highs = df['high'].values
    lows = df['low'].values
    for i in range(window, len(df) - window):
        if highs[i] == max(highs[i - window:i + window]):
            levels.append(('resistance', float(highs[i])))
        if lows[i] == min(lows[i - window:i + window]):
            levels.append(('support', float(lows[i])))
    # Deduplicate nearby levels
    levels = sorted(levels, key=lambda x: x[1])
    deduped = []
    for kind, price in levels:
        if not deduped or abs(deduped[-1][1] - price) / price > 0.005:
            deduped.append((kind, price))
    return deduped[-10:]  # Return last 10

# ── Volume Spike ──────────────────────────────────────────────────────────────
def detect_volume_spike(df, z_thresh=2.0):
    vol = df['volume']
    mean = vol.rolling(20, min_periods=5).mean()
    std = vol.rolling(20, min_periods=5).std()
    z = (vol - mean) / std.replace(0, np.nan)
    z = z.fillna(0)          # replace NaN with 0 (no spike)
    spike = z > z_thresh
    return spike, z

# ── RRG (Relative Rotation Graph) ────────────────────────────────────────────
def calc_rrg(symbols_data, benchmark_symbol, period=10):
    """
    Returns dict: {symbol: {rs_ratio, rs_momentum, quadrant}}
    """
    if benchmark_symbol not in symbols_data:
        return {}

    bench = symbols_data[benchmark_symbol]['close']
    results = {}

    for sym, df in symbols_data.items():
        if sym == benchmark_symbol or df.empty or len(df) < period + 5:
            continue
        try:
            close = df['close'].values
            bench_vals = bench.values

            min_len = min(len(close), len(bench_vals))
            close = close[-min_len:]
            bench_vals = bench_vals[-min_len:]

            # Relative strength
            rs = close / bench_vals
            rs_series = pd.Series(rs)

            # JdK RS-Ratio (normalized RS vs its own SMA)
            rs_sma = rs_series.rolling(period).mean()
            rs_ratio_raw = (rs_series / rs_sma) * 100

            # JdK RS-Momentum (rate of change of RS-Ratio)
            rs_momentum_raw = rs_ratio_raw.diff(period)

            # Normalize to 100 center
            rs_ratio = float(rs_ratio_raw.iloc[-1]) if not rs_ratio_raw.empty else 100
            rs_momentum = float(rs_momentum_raw.iloc[-1]) if not rs_momentum_raw.empty else 100

            # Scale momentum to be comparable with ratio (offset 100)
            rs_momentum_scaled = 100 + (rs_momentum * 2)

            # Quadrant
            if rs_ratio >= 100 and rs_momentum_scaled >= 100:
                quadrant = "Leading"
            elif rs_ratio >= 100 and rs_momentum_scaled < 100:
                quadrant = "Weakening"
            elif rs_ratio < 100 and rs_momentum_scaled < 100:
                quadrant = "Lagging"
            else:
                quadrant = "Improving"

            results[sym] = {
                "rs_ratio": round(rs_ratio, 2),
                "rs_momentum": round(rs_momentum_scaled, 2),
                "quadrant": quadrant
            }
        except Exception as e:
            continue

    return results

# ── Full Analysis for one symbol ──────────────────────────────────────────────
def analyze_symbol(df):
    if df is None or len(df) < 30:
        return None

    close = df['close']
    result = {}

    # RSI
    rsi = calc_rsi(close)
    result['rsi'] = round(float(rsi.iloc[-1]), 2) if not rsi.empty else None
    result['rsi_signal'] = (
        "Overbought" if result['rsi'] and result['rsi'] > 70
        else "Oversold" if result['rsi'] and result['rsi'] < 30
        else "Neutral"
    )

    # MACD
    macd, signal, hist = calc_macd(close)
    result['macd'] = round(float(macd.iloc[-1]), 4) if not macd.empty else None
    result['macd_signal'] = round(float(signal.iloc[-1]), 4) if not signal.empty else None
    result['macd_hist'] = round(float(hist.iloc[-1]), 4) if not hist.empty else None
    result['macd_crossover'] = (
        "Bullish" if result['macd_hist'] and result['macd_hist'] > 0
        else "Bearish"
    )

    # ADX
    adx, plus_di, minus_di = calc_adx(df)
    result['adx'] = round(float(adx.iloc[-1]), 2) if not adx.empty else None
    result['plus_di'] = round(float(plus_di.iloc[-1]), 2) if not plus_di.empty else None
    result['minus_di'] = round(float(minus_di.iloc[-1]), 2) if not minus_di.empty else None
    result['trend_strength'] = (
        "Strong" if result['adx'] and result['adx'] > 25
        else "Weak" if result['adx'] and result['adx'] < 20
        else "Moderate"
    )

    # Volume Spike
    spike, z_score = detect_volume_spike(df)
    result['volume_spike'] = bool(spike.iloc[-1]) if not spike.empty else False
    z_val = float(z_score.iloc[-1]) if not z_score.empty else 0.0
    result['volume_z'] = round(z_val, 2) if z_val == z_val else 0.0  # guard NaN
    result['current_volume'] = int(df['volume'].iloc[-1]) if not df.empty else 0

    # S&R
    levels = calc_support_resistance(df)
    result['support_resistance'] = levels

    # Price info
    result['close'] = round(float(close.iloc[-1]), 2)
    result['open'] = round(float(df['open'].iloc[-1]), 2)
    result['high'] = round(float(df['high'].iloc[-1]), 2)
    result['low'] = round(float(df['low'].iloc[-1]), 2)
    result['change_pct'] = round(((close.iloc[-1] - close.iloc[-2]) / close.iloc[-2]) * 100, 2) if len(close) > 1 else 0

    # Chart data (last 100 bars)
    chart_df = df.tail(100)
    result['chart'] = {
        'timestamps': [str(t) for t in chart_df['timestamp'].tolist()],
        'open': chart_df['open'].tolist(),
        'high': chart_df['high'].tolist(),
        'low': chart_df['low'].tolist(),
        'close': chart_df['close'].tolist(),
        'volume': chart_df['volume'].tolist(),
        'rsi': calc_rsi(chart_df['close']).round(2).tolist(),
        'macd_line': calc_macd(chart_df['close'])[0].round(4).tolist(),
        'macd_signal': calc_macd(chart_df['close'])[1].round(4).tolist(),
        'macd_hist': calc_macd(chart_df['close'])[2].round(4).tolist(),
        'adx': calc_adx(chart_df)[0].round(2).tolist(),
    }

    return result
