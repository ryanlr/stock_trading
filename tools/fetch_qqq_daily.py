#!/usr/bin/env python3
"""Refresh data/video_index/qqq_daily.json with QQQ daily bars (Yahoo via yfinance, unadjusted).
Keeps the chart's start date (first existing bar) and pulls everything through the latest close."""
import json, pathlib, datetime as dt
import yfinance as yf
R = pathlib.Path(__file__).resolve().parents[1]
p = R/'data/video_index/qqq_daily.json'
old = json.load(open(p)) if p.exists() else []
start = old[0][0] if old else '2026-09-21'
df = yf.Ticker('QQQ').history(start=start, end=(dt.date.today()+dt.timedelta(days=1)).isoformat(), interval='1d', auto_adjust=False)
new = {i.strftime('%Y-%m-%d'): [i.strftime('%Y-%m-%d'), round(r.Open,2), round(r.High,2), round(r.Low,2), round(r.Close,2), int(r.Volume)] for i, r in df.iterrows()}
m = {b[0]: b for b in old}; m.update(new)
bars = [m[k] for k in sorted(m)]
json.dump(bars, open(p, 'w'), separators=(',', ':'))
print(len(bars), 'bars, last', bars[-1])
