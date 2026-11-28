"""
European IPO Tracker - data pipeline.

Reads data/deals.csv (hand-verified deal terms), computes pricing and
day-one metrics, optionally pulls aftermarket prices with yfinance, and
writes docs/data.js for the website.

Usage:
    python pipeline/build_dataset.py              # deal terms + day-one metrics only
    python pipeline/build_dataset.py --prices     # also fetch aftermarket returns (needs internet + yfinance)
"""

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DEALS_CSV = ROOT / "data" / "deals.csv"
OUT_JS = ROOT / "docs" / "data.js"

# Local benchmark per exchange (Yahoo tickers). Price indices; see methodology.
BENCHMARKS = {
    "Frankfurt": "^GDAXI",
    "SIX Swiss Exchange": "^SSMI",
    "Euronext Amsterdam": "^AEX",
    "BME (Spain)": "^IBEX",
    "London Stock Exchange": "^FTSE",
    "Nasdaq Stockholm": "^OMX",
}

# Horizons in trading days after the listing date.
HORIZONS = {"1M": 21, "3M": 63, "6M": 126, "12M": 252}


def pricing_bucket(row):
    if pd.isna(row.range_low) or pd.isna(row.range_high):
        return "Fixed price"
    pos = (row.offer_price - row.range_low) / (row.range_high - row.range_low)
    if pos >= 0.999:
        return "Top of range"
    if pos <= 0.001:
        return "Bottom of range"
    return "Within range"


def range_position(row):
    if pd.isna(row.range_low) or pd.isna(row.range_high):
        return None
    return (row.offer_price - row.range_low) / (row.range_high - row.range_low)


def pct(a, b):
    if a is None or b is None or pd.isna(a) or pd.isna(b) or b == 0:
        return None
    return a / b - 1


def history(ticker, start):
    """Daily prices with a plain date index. Returns (close, adj_close)."""
    import yfinance as yf  # imported here so the base build needs no network

    h = yf.Ticker(ticker).history(start=start.strftime("%Y-%m-%d"), auto_adjust=False)
    if h is None or h.empty:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    idx = h.index.tz_localize(None) if getattr(h.index, "tz", None) is not None else h.index
    h.index = pd.DatetimeIndex(idx).normalize()
    adj = h["Adj Close"] if "Adj Close" in h.columns else h["Close"]
    return h["Close"].dropna(), adj.dropna()


def aftermarket_returns(row):
    """Stock return from the offer price and benchmark return from the
    close before listing, at each horizon. Returns {} if data is missing.
    Also reports the raw first-day close from Yahoo as 'listing_close'."""
    listing = pd.Timestamp(row.listing_date)
    start = listing - pd.Timedelta(days=10)
    raw, stock = history(row.yahoo_ticker, start)
    bench_t = BENCHMARKS.get(row.exchange)
    _, bench = history(bench_t, start)
    if stock.empty or bench.empty:
        print(f"[warn] {row.company}: no price data for {row.yahoo_ticker} or {bench_t}")
        return {}

    raw = raw[raw.index >= listing]
    stock = stock[stock.index >= listing]
    bench_before = bench[bench.index < listing]
    bench_after = bench[bench.index >= listing]
    if stock.empty or bench_before.empty:
        return {}
    bench_base = float(bench_before.iloc[-1])

    # Total return from the offer price: the raw first-day close against the offer,
    # chained with adjusted-price growth after day one. Dividing adjusted prices by
    # the raw offer price directly would understate returns for dividend payers,
    # because Yahoo lowers all past adjusted prices by every later dividend.
    first_raw = float(raw.iloc[0]) if not raw.empty else float(stock.iloc[0])
    first_adj = float(stock.iloc[0])
    tr = lambda i: (first_raw / row.offer_price) * (float(stock.iloc[i]) / first_adj) - 1

    out = {}
    for label, n in HORIZONS.items():
        if len(stock) <= n or len(bench_after) <= n:
            out[label] = None
            continue
        s = tr(n)
        b = float(bench_after.iloc[n]) / bench_base - 1
        out[label] = {"stock": s, "benchmark": b, "excess": s - b}
    out["latest"] = {
        "date": stock.index[-1].strftime("%Y-%m-%d"),
        "stock": tr(-1),
        "benchmark": float(bench_after.iloc[-1]) / bench_base - 1 if not bench_after.empty else None,
    }
    if out["latest"]["benchmark"] is not None:
        out["latest"]["excess"] = out["latest"]["stock"] - out["latest"]["benchmark"]
    out["benchmark_ticker"] = bench_t
    if not raw.empty and raw.index[0] == listing:
        out["listing_close"] = float(raw.iloc[0])
    return out


def clean(v):
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prices", action="store_true", help="fetch aftermarket prices with yfinance")
    args = ap.parse_args()

    df = pd.read_csv(DEALS_CSV)
    df["listing_date"] = pd.to_datetime(df["listing_date"]).dt.strftime("%Y-%m-%d")
    df["pricing_bucket"] = df.apply(pricing_bucket, axis=1)
    df["range_position"] = df.apply(range_position, axis=1)
    df["day1_close_return"] = [pct(c, o) for c, o in zip(df.first_close, df.offer_price)]
    df["day1_open_return"] = [pct(c, o) for c, o in zip(df.first_open, df.offer_price)]

    deals = []
    for _, row in df.iterrows():
        d = {k: clean(v) for k, v in row.to_dict().items()}
        if args.prices:
            try:
                d["aftermarket"] = aftermarket_returns(row)
            except Exception as e:  # keep the build going if one ticker fails
                print(f"[warn] {row.company}: {e}")
                d["aftermarket"] = {}
            # Fill a missing first-day close from Yahoo, and say so in the source field.
            lc = d["aftermarket"].get("listing_close")
            if d.get("first_close") is None and lc is not None:
                d["first_close"] = round(lc, 4)
                d["day1_close_return"] = pct(lc, row.offer_price)
                d["source_day1"] = f"https://finance.yahoo.com/quote/{row.yahoo_ticker}/history/"
                print(f"[info] {row.company}: first-day close {lc:.2f} filled from Yahoo Finance")
        deals.append(d)

    payload = {
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "has_aftermarket": bool(args.prices),
        "benchmarks": BENCHMARKS,
        "deals": deals,
    }
    OUT_JS.write_text("window.ECM_DATA = " + json.dumps(payload, ensure_ascii=False, indent=1) + ";\n", encoding="utf-8")

    # Console summary
    s = pd.DataFrame(deals).dropna(subset=["day1_close_return"])
    print(f"{len(df)} deals, {len(s)} with a verified first-day close")
    print(s.groupby("pricing_bucket")["day1_close_return"].agg(["count", "mean", "median"]).round(4))
    print(f"wrote {OUT_JS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
