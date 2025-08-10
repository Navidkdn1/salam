# app.py - Streamlit RSI Dashboard (Binance)
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone

import requests
import pandas as pd
import streamlit as st
import matplotlib.pyplot as plt

DEFAULT_SYMBOLS = [
    "BTCUSDT","ETHUSDT","BNBUSDT","XRPUSDT","SOLUSDT","ADAUSDT","DOGEUSDT","TRXUSDT","TONUSDT","DOTUSDT",
    "AVAXUSDT","LINKUSDT","LTCUSDT","MATICUSDT","BCHUSDT","XLMUSDT","ATOMUSDT","ETCUSDT","FILUSDT","APTUSDT",
    "INJUSDT","SUIUSDT","NEARUSDT","ARBUSDT","OPUSDT","UNIUSDT","AAVEUSDT","ALGOUSDT","ICPUSDT","TIAUSDT"
]
BINANCE_KLINES_URL = "https://api.binance.com/api/v3/klines"

def compute_rsi_wilder(closes: List[float], period: int = 14) -> Optional[float]:
    if closes is None or len(closes) < period + 1:
        return None
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        change = closes[i] - closes[i-1]
        if change > 0: gains += change
        else: losses -= change
    avg_gain = gains / period
    avg_loss = losses / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    rsi = 100 - 100 / (1 + rs)
    for i in range(period + 1, len(closes)):
        change = closes[i] - closes[i-1]
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        rs = math.inf if avg_loss == 0 else (avg_gain / avg_loss)
        rsi = 100 - 100 / (1 + rs)
    return float(rsi)

def rsi_series(closes: List[float], period: int = 14, take: int = 60) -> List[float]:
    if closes is None or len(closes) < period + 1:
        return []
    series = []
    gains = 0.0
    losses = 0.0
    for i in range(1, period + 1):
        change = closes[i] - closes[i-1]
        if change > 0: gains += change
        else: losses -= change
    avg_gain = gains / period
    avg_loss = losses / period
    rs = math.inf if avg_loss == 0 else (avg_gain / avg_loss)
    rsi = 100 - 100 / (1 + rs)
    series.append(rsi)
    for i in range(period + 1, len(closes)):
        change = closes[i] - closes[i-1]
        gain = change if change > 0 else 0.0
        loss = -change if change < 0 else 0.0
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        rs = math.inf if avg_loss == 0 else (avg_gain / avg_loss)
        rsi = 100 - 100 / (1 + rs)
        series.append(rsi)
    return [round(x, 2) for x in series[-take:]]

def fetch_klines(symbol: str, interval: str = "1m", limit: int = 500) -> Dict[str, Any]:
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    resp = requests.get(BINANCE_KLINES_URL, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    closes = [float(k[4]) for k in data]
    times = [int(k[0]) for k in data]
    return {"symbol": symbol, "closes": closes, "times": times}

st.set_page_config(page_title="RSI Dashboard", page_icon="📈", layout="wide")
st.title("📈 داشبورد لحظه‌ای RSI برای ۳۰ کوین برتر (Binance)")
st.caption("RSI(14) بر اساس کندل‌های REST بایننس. برای استفاده حرفه‌ای، WebSocket و مدیریت ریت‌لیمیت را اضافه کنید.")

with st.sidebar:
    st.subheader("تنظیمات")
    interval = st.selectbox("تایم‌فریم", ["1m", "5m", "15m"], index=0)
    period = st.number_input("دوره RSI", min_value=2, max_value=100, value=14, step=1)
    limit = st.number_input("تعداد کندل‌ها (≤1000)", min_value=100, max_value=1000, value=500, step=50)
    auto_every = st.number_input("رفرش خودکار (ثانیه)", min_value=0, max_value=600, value=30, step=5)
    search = st.text_input("جستجوی نماد", "")
    custom = st.text_input("افزودن نماد (USDT)", placeholder="مثل ADAUSDT")
    if st.button("افزودن") and custom:
        c = custom.strip().upper()
        if c.endswith("USDT"):
            st.session_state.setdefault("user_symbols", [])
            if c not in st.session_state["user_symbols"]:
                st.session_state["user_symbols"].append(c)
        else:
            st.warning("نماد باید به USDT ختم شود.")

user_symbols = st.session_state.get("user_symbols", [])
symbols = DEFAULT_SYMBOLS + [s for s in user_symbols if s not in DEFAULT_SYMBOLS]
if search:
    symbols = [s for s in symbols if search.lower() in s.lower()]

if auto_every and auto_every > 0:
    try:
        st.autorefresh(interval=auto_every * 1000, key="rsi_autorefresh")
    except Exception:
        pass

@st.cache_data(ttl=30, show_spinner=False)
def load_batch(symbols: List[str], interval: str, limit: int):
    results = {}
    with ThreadPoolExecutor(max_workers=min(len(symbols), 16)) as ex:
        futs = {ex.submit(fetch_klines, sym, interval, limit): sym for sym in symbols}
        for fut in as_completed(futs):
            sym = futs[fut]
            try:
                results[sym] = fut.result()
            except Exception as e:
                results[sym] = {"symbol": sym, "closes": None, "times": None, "error": str(e)}
    return results

with st.spinner("در حال دریافت داده‌ها از بایننس..."):
    raw_map = load_batch(symbols, interval, limit)

rows = []
now_iso = datetime.now(timezone.utc).isoformat()
for sym in symbols:
    payload = raw_map.get(sym, {})
    closes = payload.get("closes")
    if closes:
        rsi_now = compute_rsi_wilder(closes, period)
        rsi_prev = compute_rsi_wilder(closes[:-1], period) if len(closes) > period + 1 else None
        delta = round(rsi_now - rsi_prev, 2) if (rsi_now is not None and rsi_prev is not None) else None
        series = rsi_series(closes, period, take=60)
        status = "اشباع خرید" if (rsi_now is not None and rsi_now >= 70) else ("اشباع فروش" if (rsi_now is not None and rsi_now <= 30) else "میانی")
        rows.append({"Symbol": sym, "RSI": round(rsi_now, 2) if rsi_now is not None else None,
                     "Δ(Prev)": delta, "Status": status, "Updated(UTC)": now_iso, "Series": series})
    else:
        rows.append({"Symbol": sym, "RSI": None, "Δ(Prev)": None, "Status": "—", "Updated(UTC)": now_iso, "Series": [], "Error": payload.get("error", "")})

import pandas as pd
df = pd.DataFrame(rows)
st.dataframe(df.drop(columns=["Series"]), use_container_width=True, hide_index=True)

pick_symbol = st.selectbox("نمایش نمودار برای نماد", df["Symbol"])
series = df[df["Symbol"] == pick_symbol]["Series"].iloc[0]

st.subheader(f"روند RSI برای {pick_symbol}")
if series:
    fig, ax = plt.subplots()
    ax.plot(range(len(series)), series)           # no explicit colors
    ax.axhline(70, linestyle="--")               # overbought
    ax.axhline(30, linestyle="--")               # oversold
    ax.set_ylim(0, 100)
    ax.set_ylabel("RSI(14)")
    ax.set_xlabel("آخرین نقاط")
    st.pyplot(fig)
else:
    st.info("داده‌ای برای نمایش موجود نیست.")
