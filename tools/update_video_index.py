#!/usr/bin/env python3
"""Rebuild the homepage "老王在什么时候，说了什么" chart data.

Inputs (edit these, then run from repo root:  python tools/update_video_index.py):
  data/video_index/qqq_daily.json  [[date,open,high,low,close,volume],...]  QQQ daily bars, ascending
  data/video_index/videos.json     [{id, pub, t, s}]  long videos only
      id  = YouTube id (watch?v=...; Shorts are excluded)
      pub = publish date in UTC, YYYY-MM-DD (from the channel RSS <published>)
      t   = full title (tooltip / aria),  s = short label for the blue box (<= ~12 chars)
Each video is pinned to the last trading day strictly before its UTC publish date
(so a weekend / evening-PT upload lands on the prior session). Writes the inline JSON
between /*VK_DATA*/ markers in index.html and updates the "截至" date in the note.
"""
import json, re, sys, pathlib
R = pathlib.Path(__file__).resolve().parents[1]
bars = json.load(open(R/'data/video_index/qqq_daily.json'))
vids = json.load(open(R/'data/video_index/videos.json'))
bars.sort(key=lambda b: b[0])
for b in bars:
    assert b[2] >= max(b[1], b[4]) - 1e-6 and b[3] <= min(b[1], b[4]) + 1e-6, b
dates = [b[0] for b in bars]
out = []
seen = set()
for v in sorted(vids, key=lambda v: v['pub']):
    if v['id'] in seen: continue
    seen.add(v['id'])
    prior = [d for d in dates if d < v['pub']]
    if not prior or prior[0] == dates[0] and v['pub'] <= dates[0]:
        print('skip (before chart range):', v['id'], v['pub']); continue
    out.append(dict(id=v['id'], pub=v['pub'], d=prior[-1], t=v['t'], s=v['s']))
data = json.dumps(dict(bars=bars, videos=out), ensure_ascii=False, separators=(',', ':'))
p = R/'index.html'; s = p.read_text()
s2, n = re.subn(r'/\*VK_DATA\*/.*?/\*/VK_DATA\*/', lambda m: '/*VK_DATA*/' + data + '/*/VK_DATA*/', s, flags=re.S)
assert n == 1, 'VK_DATA marker not found'
s2 = re.sub(r'(数据：Yahoo Finance 日线，截至 )\d{4}-\d{2}-\d{2}( 收盘)', r'\g<1>' + dates[-1] + r'\g<2>', s2)
p.write_text(s2)
print(f'{len(bars)} bars ({dates[0]} → {dates[-1]}), {len(out)} videos:')
for v in out: print(' ', v['pub'], '→', v['d'], v['s'])
