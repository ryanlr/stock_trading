#!/usr/bin/env python3
"""Fetch split-adjusted Close for the period-1/2 samples on the four endpoint dates (runs in GitHub Actions)."""
import os, sys
import pandas as pd
import yfinance as yf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lists import LIST_2020, LIST_2024, RENAMED, P1, P2

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "refresh", "period_closes.csv")
syms = sorted({RENAMED.get(t, t) for t in LIST_2020 + LIST_2024} | {"QQQ"})
ysym = {s: s.replace(".", "-") for s in syms}
rows = []
for a, b in (P1, P2):
    for d in (a, b):
        lo = (pd.Timestamp(d) - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
        hi = (pd.Timestamp(d) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        h = yf.download(list(ysym.values()), start=lo, end=hi, auto_adjust=False, actions=False, progress=False,
                        group_by="column", threads=True)["Close"]
        h.index = pd.to_datetime(h.index).tz_localize(None).normalize()
        h = h[h.index <= d]
        last = h.index[-1].strftime("%Y-%m-%d")
        for s in syms:
            v = h[ysym[s]].iloc[-1] if ysym[s] in h.columns else float("nan")
            rows.append({"date": d, "trade_date": last, "ticker": s, "close": None if pd.isna(v) else round(float(v), 4)})
        print(d, last, int(h.iloc[-1].notna().sum()), "of", len(syms))
pd.DataFrame(rows).to_csv(OUT, index=False)
