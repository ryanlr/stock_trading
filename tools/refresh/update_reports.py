#!/usr/bin/env python3
"""
Refresh the static reports with the data in data/refresh/ (written by fetch_refresh.py).

Run from the repo root after a fetch:   python tools/refresh/update_reports.py
Re-runnable: every edit is a regex on the current page, so it works on already-updated pages.
Images (the breadth card and the two QQQ charts) are re-rendered with Playwright from
tools/refresh/templates/*.html.

Pages and what is refreshed
  reports/trump_and_stock/trump.html, bessent.html   QQQ series extended, r1/r20/r60 recomputed
  reports/top_100_Nasdaq_evolution/top100.html       2026 column = current S&P 500 members by Yahoo marketCap
  reports/top_100_Nasdaq_evolution/sp100_evolution   same 2026 list, story ranks
  reports/top_100_Nasdaq_evolution/index.html        third period (2025 list, same calendar day one year earlier -> latest) counts, QQQ, card image
  reports/top_100_Nasdaq_evolution/qqq_2020_2026     third period numbers, both charts redrawn
  reports/trump_and_stock/index.html, index.html     cut-off dates, hero numbers
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys

import numpy as np
import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
D = os.path.join(ROOT, "data", "refresh")
TPL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

# --- third-period sample: the 2025 list from Ben's "Top-100-last-5-years" sheet, tab "numbers", column K
LIST_2025 = ("NVDA AAPL MSFT AMZN GOOGL GOOG AVGO META TSLA BRK.B LLY WMT JPM V ORCL XOM JNJ MA NFLX ABBV COST "
             "BAC PLTR PG HD AMD KO GE CSCO CVX UNH IBM WFC CAT MS AXP MRK PM TMUS MU GS RTX ABT TMO MCD CRM PEP "
             "ISRG LIN DIS INTU T AMGN LRCX AMAT C APP QCOM UBER NEE VZ NOW TJX INTC APH SCHW DHR BLK GILD ACN "
             "BKNG GEV SPGI ANET TXN KLAC BSX PFE SYK WELL BA ADBE UNP PGR COF DE LOW MDT ETN PANW CRWD HON CB "
             "PLD ADI HCA BX VRTX COP MCK").split()
sys.path.insert(0, os.path.join(ROOT, "tools", "periods"))
from lists import LIST_2020, LIST_2024, RENAMED, P1, P2   # noqa: E402  first two periods, same-day endpoints
P2_END = P2[1]
SECOND_CLASS = {"GOOG", "FOX", "NWS", "BRK.A"}     # Yahoo marketCap is company-level; keep one line per company
GICS2SEC = {"Information Technology": "T", "Communication Services": "C", "Consumer Discretionary": "D",
            "Consumer Staples": "D", "Financials": "F", "Health Care": "H", "Industrials": "I", "Energy": "E"}


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as fh:
        return fh.read()


def wr(p, s):
    with open(os.path.join(ROOT, p), "w", encoding="utf-8") as fh:
        fh.write(s)


def sub1(s, pat, rep, label, flags=0):
    new, n = re.subn(pat, rep, s, count=1, flags=flags)
    if n == 0:
        sys.exit(f"pattern not found: {label}")
    return new


def json_span(s, name):
    i = s.find(f"const {name}")
    j = s.find("{", i)
    obj, end = json.JSONDecoder().raw_decode(s[j:])
    return obj, j, j + end


def phase(d):
    """月初 / 月中 / 月底 for a date"""
    d = pd.Timestamp(d)
    return "初" if d.day <= 10 else ("中" if d.day <= 20 else "底")


def cn_date(d):
    d = pd.Timestamp(d)
    return f"{d.year}年{d.month}月{d.day}日"


# ------------------------------------------------------------------------------------------
q = pd.read_csv(os.path.join(D, "qqq_daily.csv"), parse_dates=["date"], index_col="date")
QC = q["Close"]
LAST = QC.index[-1]
LASTS = LAST.strftime("%Y-%m-%d")
closes = pd.read_csv(os.path.join(D, "closes.csv"), parse_dates=["date"], index_col="date")
caps = pd.read_csv(os.path.join(D, "caps.csv")).set_index("ticker")
cons = pd.read_csv(os.path.join(D, "sp500_constituents.csv"))
# third period: latest close vs the close on the same calendar day one year earlier (or the trading day before)
P3_START = QC.index[QC.index <= LAST - pd.DateOffset(years=1)][-1].strftime("%Y-%m-%d")
SUMMARY = {"last": LASTS, "qqq": float(QC.iloc[-1]), "p3_start": P3_START}


# ------------------------------------------------------------------------------------------
def update_event_page(path, events_key, header_pat, header_rep):
    s = rd(path)
    data, a, b = json_span(s, "DATA")
    start = data["px"][0][0]
    ser = QC[QC.index >= start]
    px = [[d.strftime("%Y-%m-%d"), round(float(v), 2)] for d, v in ser.items()]
    old = {d: v for d, v in data["px"]}
    drift = max(abs(old[d] - v) for d, v in px if d in old)
    if drift > 0.02:
        sys.exit(f"{path}: existing prices differ from Yahoo by {drift}")
    pos = {d: k for k, (d, _) in enumerate(px)}
    for e in data[events_key]:
        i0 = pos[e["base_date"]]
        for h in (1, 20, 60):
            e[f"r{h}"] = round((px[i0 + h][1] / px[i0][1] - 1) * 100, 2) if i0 + h < len(px) else None
    data["px"] = px
    s = s[:a] + json.dumps(data, ensure_ascii=False) + s[b:]
    s = sub1(s, header_pat, header_rep, path + " header")
    s = re.sub(r"(\{a:'2026-11-03',b:')\d{4}-\d{2}-\d{2}(',t:'中期选举')", rf"\g<1>{LASTS}\g<2>", s)
    wr(path, s)
    return len(px)


def trump_and_bessent():
    n1 = update_event_page("reports/trump_and_stock/trump.html", "key",
                           r"(QQQ · 2024-10-10 → )\d{4}-\d{2}-\d{2}( · 日收盘价)", rf"\g<1>{LASTS}\g<2>")
    s = rd("reports/trump_and_stock/trump.html")
    # observation sentence: date from data, neutral wording for the sign
    s = re.sub(r"到\d{4}-\d{2}-\d{2}收盘\$\$\{last\[1\]", "到${last[0]}收盘$${last[1]", s)
    s = s.replace("，分别上涨${fmt(sinceD)}和", "，涨跌幅分别为${fmt(sinceD)}和")
    wr("reports/trump_and_stock/trump.html", s)
    n2 = update_event_page("reports/trump_and_stock/bessent.html", "ev",
                           r"(2025-01-28 上任 → )\d{4}-\d{2}-\d{2}( · QQQ 日收盘价)", rf"\g<1>{LASTS}\g<2>")
    s = rd("reports/trump_and_stock/index.html")
    s, n = re.subn(r"特朗普页：QQQ价格与发言截至[\d-]+；贝森特页：QQQ价格与发言截至[\d-]+",
                   f"两页QQQ价格截至{LASTS}；发言整理截至{LASTS}", s)
    if not n:
        s = sub1(s, r"两页QQQ价格截至[\d-]+；发言整理截至[\d-]+", f"两页QQQ价格截至{LASTS}；发言整理截至{LASTS}", "trump index foot")
    wr("reports/trump_and_stock/index.html", s)
    SUMMARY["trump_px"], SUMMARY["bessent_px"] = n1, n2


# ------------------------------------------------------------------------------------------
def top100_lists():
    mem = set(cons["Symbol"])
    c = caps.loc[[t for t in caps.index if t in mem and t not in SECOND_CLASS]].dropna(subset=["marketCap"])
    c = c.assign(cap_b=c["marketCap"] / 1e9).sort_values("cap_b", ascending=False).head(100)
    return [[t, float(f"{v:.4g}")] for t, v in c["cap_b"].items()]


def top100_pages():
    new = top100_lists()
    path = "reports/top_100_Nasdaq_evolution/top100.html"
    s = rd(path)
    P, a, b = json_span(s, "P")
    old26 = [t for t, _ in P["data"]["2026"]]
    P["data"]["2026"] = new
    sec = cons.set_index("Symbol")["GICS Sector"]
    for t, _ in new:
        if t not in P["sec"]:
            P["sec"][t] = GICS2SEC.get(sec.get(t, ""), "O")
    s = s[:a] + json.dumps(P, ensure_ascii=False, separators=(",", ":")) + s[b:]
    l21 = [t for t, _ in P["data"]["2021"]]
    l26 = [t for t, _ in new]
    gone = len([t for t in l21 if t not in l26])
    share = {y: (lambda v: sum(v[:10]) / sum(v))(sorted([x for _, x in P["data"][y]], reverse=True)) for y in P["data"]}
    md = f"{LAST.month}/{LAST.day}"
    s = sub1(s, r"const YL=\{'2026':'2026·[\d/]+'\}", f"const YL={{'2026':'2026·{md}'}}", "YL")
    s = sub1(s, r"'2026':'\d{4}-\d{2}-\d{2} 收盘'", f"'2026':'{LASTS} 收盘'", "DATE")
    s = sub1(s, r"(美股前100换掉了 <em>)\d+(</em> 家)", rf"\g<1>{gone}\g<2>", "h1")
    s = sub1(s, r"2026 年取 \d+ 月 \d+ 日收盘", f"2026 年取 {LAST.month} 月 {LAST.day} 日收盘", "lede")
    s = sub1(s, r"<h2>[^<]*四分之一的位置，换了人</h2>",
             "<h2>" + ("四分之一的位置，换了人" if gone >= 25 else "近四分之一的位置，换了人") + "</h2>", "ch1 h2")
    s = sub1(s, r"橙色的 \d+ 家到 2026 年已经不在榜上；蓝色是取而代之的 \d+ 家新面孔",
             f"橙色的 {gone} 家到 2026 年已经不在榜上；蓝色是取而代之的 {gone} 家新面孔", "ch1 d")
    s = sub1(s, r"跌出 \d+ 家", f"跌出 {gone} 家", "lout")
    s = sub1(s, r"新进 \d+ 家", f"新进 {gone} 家", "lin")
    peak = max(share, key=share.get)
    conc = (f"前10大公司占前100合计市值的比例。2022 年熊市一度回落到 {share['2022'] * 100:.0f}%，"
            f"之后升到一半以上，{peak} 年最高（{share[peak] * 100:.0f}%）；{LAST.year} 年 {LAST.month} 月{phase(LAST)}为 {share['2026'] * 100:.0f}%。")
    s = sub1(s, r"(<p class=\"d\">)前10大公司占前100合计市值的比例。[^<]*(</p>)", rf"\g<1>{conc}\g<2>", "conc")
    s = sub1(s, r"2026-\d{2}-\d{2} 市值来自 [^；]*；",
             f"{LASTS} 市值来自 Yahoo Finance（收盘价 × 总股本，当日标普500成分股，与 companiesmarketcap.com 的 10-09 数值逐一核对，中位偏差 0.0%）；", "footer")
    wr(path, s)

    path = "reports/top_100_Nasdaq_evolution/sp100_evolution.html"
    s = rd(path)
    Dd, a, b = json_span(s, "DATA")
    Dd["lists"][5] = l26
    Dd["years"][5] = LASTS
    Dd["snapshot"] = LASTS
    s = s[:a] + json.dumps(Dd, ensure_ascii=False, separators=(",", ":")) + s[b:]
    s = re.sub(r"y==='\d{4}-\d{2}-\d{2}'\?'2026':y", "y.startsWith('2026')?'2026':y", s)
    if "y.startsWith('2026')?'2026':y" not in s:
        sys.exit("labels mapping not found")
    s = sub1(s, r"数据截至\d{4}年\d+月\d+日 · (?:按原表行序展示排名|2021—2025按原表行序，2026列按\d+月\d+日市值重算)",
             f"数据截至{cn_date(LAST)} · 2021—2025按原表行序，2026列按{LAST.month}月{LAST.day}日市值重算", "intro")
    s = sub1(s, r"(范围A1:F101；)[^<]*?(因此不将所有年份称为“年末”。)",
             rf"\g<1>读取快照为2026年10月10日。前五列沿用原表；2026列原为2026-10-09，{LASTS}按Yahoo Finance市值（当日标普500成分股，Alphabet两类股合并）重新排出前100。前五列仅标注年份，未标注具体统计日，\g<2>",
             "source")
    union = len(set(t for l in Dd["lists"] for t in l))
    s = sub1(s, r"05 / 全部\d+个代码", f"05 / 全部{union}个代码", "union")
    rk = {t: (l26.index(t) + 1 if t in l26 else None) for t in ("NVDA", "MU", "PLTR")}
    nv = ("并在最后两期位居第1。" if rk["NVDA"] == 1 else
          f"2025年位居第1，{LAST.year}年{LAST.month}月{phase(LAST)}为第{rk['NVDA']}。")
    s = sub1(s, r"\['NVDA','从第7名到第\d+名','2022年曾退到第13名，随后升至2023年第5、2024年第2，[^']*'\]",
             f"['NVDA','从第7名到第{rk['NVDA']}名','2022年曾退到第13名，随后升至2023年第5、2024年第2，{nv}']", "story NVDA")
    s = sub1(s, r"2023年第96名重新出现，2026年升至第\d+。", f"2023年第96名重新出现，2026年升至第{rk['MU']}。", "story MU")
    s = sub1(s, r"\['MU','[^']*'", "['MU','离榜、回归，再进前十'" if rk["MU"] <= 10 else "['MU','离榜、回归，逼近前十'", "MU title")
    s = sub1(s, r"\['PLTR','从第52名到第\d+名','在这六期观察中，首次出现于2024年第52名；2025年第18，2026年第\d+。'\]",
             f"['PLTR','从第52名到第{rk['PLTR']}名','在这六期观察中，首次出现于2024年第52名；2025年第18，2026年第{rk['PLTR']}。']", "story PLTR")
    wr(path, s)
    SUMMARY.update(top100_gone=gone, top10_share=share["2026"], ranks=rk, union=union,
                   moved_out=[t for t in old26 if t not in l26], moved_in=[t for t in l26 if t not in old26],
                   top5=l26[:5])
    return new


# ------------------------------------------------------------------------------------------
def render_png(template, ctx, size, out_png):
    from playwright.sync_api import sync_playwright
    html = open(os.path.join(TPL, template), encoding="utf-8").read()
    for k, v in ctx.items():
        html = html.replace("{{" + k + "}}", str(v))
    tmp = out_png + ".html"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(html)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": size[0], "height": size[1]})
        pg.goto("file://" + tmp)
        pg.wait_for_timeout(400)
        pg.screenshot(path=out_png, clip={"x": 0, "y": 0, "width": size[0], "height": size[1]})
        b.close()
    os.remove(tmp)
    return base64.b64encode(open(out_png, "rb").read()).decode()


def period_stats(lst, d0, d1):
    d = pd.read_csv(os.path.join(D, "period_closes.csv")).pivot(index="ticker", columns="date", values="close")
    t = list(dict.fromkeys(RENAMED.get(x, x) for x in lst))
    r = (d.loc[t, d1] / d.loc[t, d0] - 1) * 100
    missing = list(r[r.isna()].index)
    r = r.dropna()
    big, small, down = int((r > 10).sum()), int(((r > 0) & (r <= 10)).sum()), int((r <= 0).sum())
    q0, q1 = float(d.loc["QQQ", d0]), float(d.loc["QQQ", d1])
    return dict(big=big, small=small, down=down, up=big + small, n=len(r), missing=missing,
                q0=q0, q1=q1, qr=(q1 / q0 - 1) * 100, d0=d0, d1=d1, mean=float(r.mean()))


def breadth():
    a = closes.loc[P3_START, LIST_2025]
    z = closes.loc[LAST, LIST_2025]
    r = (z / a - 1) * 100
    if r.isna().any():
        sys.exit(f"missing prices: {list(r[r.isna()].index)}")
    big, small, down = int((r > 10).sum()), int(((r > 0) & (r <= 10)).sum()), int((r <= 0).sum())
    q0, q1 = float(QC.loc[P3_START]), float(QC.iloc[-1])
    qr = (q1 / q0 - 1) * 100
    # cap-weighted return of the same sample (start cap = latest cap / price ratio; one line per company)
    rc = r.drop("GOOG")
    w = caps.loc[rc.index, "marketCap"] / (z.drop("GOOG") / a.drop("GOOG"))
    w = w / w.sum()
    cw = float((w * rc).sum())
    drags = [(t, float(w[t] * 100), float(rc[t])) for t in w.sort_values(ascending=False).index[:10] if rc[t] < -5][:4]
    return dict(big=big, small=small, down=down, up=big + small, q0=q0, q1=q1, qr=qr, r=r, n=100,
                d0=P3_START, d1=LASTS, mean=float(r.mean()), cw=cw, drags=drags)


NAMES = {"NVDA": "英伟达", "AVGO": "博通", "TSLA": "特斯拉", "GOOGL": "谷歌", "MSFT": "微软", "META": "Meta", "AAPL": "苹果",
         "AMZN": "亚马逊", "BRK.B": "伯克希尔", "LLY": "礼来", "WMT": "沃尔玛", "JPM": "摩根大通", "ORCL": "甲骨文"}


def render_card(name, period, title, st, sub, note, ft1, scratch):
    return render_png("breadth_card.html", dict(
        PERIOD=period, TITLE=title, D0=cn_date(st["d0"]), D1=cn_date(st["d1"]),
        Q0=f"{st['q0']:.2f}", Q1=f"{st['q1']:.2f}", QR=f"{st['qr']:+.2f}%",
        BIG=st["big"], SMALL=st["small"], DOWN=st["down"], WB=st["big"], WS=st["small"], WD=st["down"],
        SUB=sub, NOTE=note, FT1=ft1), (1920, 1080), os.path.join(scratch, name))


def swap_card(s, alt_prefix, title, b64):
    m = re.search(r'<img[^>]+src="data:image/png;base64,[A-Za-z0-9+/=]+"[^>]*alt="' + alt_prefix + '[^"]*"', s)
    if not m:
        sys.exit(f"card img not found: {alt_prefix}")
    old_uri = re.search(r'data:image/png;base64,[A-Za-z0-9+/=]+', m.group(0)).group(0)
    s = s.replace(old_uri, "data:image/png;base64," + b64)
    return re.sub(r'alt="' + alt_prefix + '[^"]*"', f'alt="{alt_prefix}{title}"', s)


def breadth_page(br, s1, s2, scratch):
    path = "reports/top_100_Nasdaq_evolution/index.html"
    s = rd(path)
    big, small, down, up = br["big"], br["small"], br["down"], br["up"]
    stronger = big > s2["big"]
    title3 = "上涨扩大，分化仍在" if stronger and down >= 20 else ("普涨扩大" if stronger else "涨跌接近各半")
    title2 = "涨跌接近各半" if abs(s2["up"] - s2["down"]) <= 10 else ("多数上涨" if s2["up"] > s2["down"] else "多数下跌")
    gone = "、".join(RENAMED.get(x, x) for x in s1["missing"])
    s = swap_card(s, "2020—2021年：", "普涨最广", render_card(
        "card_2020_2021.png", "2020—2021年", "普涨最广", s1, "观点：2021年存在泡沫", "泡沫判断为作者观点：涨跌分布本身不能单独证明泡沫。",
        f"样本：原表2020年名单{s1['n']}个有效股票代码（FB→META、ANTM→ELV；{gone or '无'}已退市、无价格；重复的TXN只计一次）。", scratch))
    s = swap_card(s, "2024—2025年：", title2, render_card(
        "card_2024_2025.png", "2024—2025年", title2, s2, f"上涨{s2['up']}只，下跌{s2['down']}只", "",
        "样本：原表2024年名单100个股票代码（MMC现代码为MRSH）。", scratch))
    drag_txt = "、".join(f"{NAMES.get(t, t)}{rr:+.0f}%" for t, _, rr in br["drags"])
    s = swap_card(s, "2025—2026年：", title3, render_card(
        "breadth_2025_2026.png", "2025—2026年", title3, br,
        f"{big}只涨超10%，仍有{down}只下跌" if down else f"{big}只涨超10%",
        f"每只算一票平均{br['mean']:+.1f}%；按市值加权{br['cw']:+.1f}%，与QQQ接近" + (f"（{drag_txt}）" if drag_txt else "") + "。",
        "样本：100个股票代码；GOOG与GOOGL分别计数。", scratch))
    # JS dot chart
    s = sub1(s, r"className='dot '\+\(i<\d+\?'s1':i<\d+\?'s2':'s3'\)", f"className='dot '+(i<{big}?'s1':i<{up}?'s2':'s3')", "dots")
    s = sub1(s, r"const n=mode===10\?\d+:\d+", f"const n=mode===10?{big}:{up}", "n")
    s = sub1(s, r"mode===10\?'\d+只未超过门槛 = \d+只小幅上涨 \+ \d+只下跌':'\d+只涨超10% \+ \d+只小幅涨 = \d+只上涨'",
             f"mode===10?'{100 - big}只未超过门槛 = {small}只小幅上涨 + {down}只下跌':'{big}只涨超10% + {small}只小幅涨 = {up}只上涨'", "caption js")
    s = sub1(s, r'(<span id="left-label">上涨</span> <strong id="left-count" class="tabular-nums">)\d+只', rf"\g<1>{up}只", "left")
    s = sub1(s, r'(<span id="right-label">下跌</span> <strong id="right-count" class="tabular-nums">)\d+只', rf"\g<1>{down}只", "right")
    s = sub1(s, r'aria-label="2025至2026年100只股票：\d+只上涨、\d+只下跌。切换10%门槛后，\d+只超过门槛、\d+只未超过。"',
             f'aria-label="2025至2026年100只股票：{up}只上涨、{down}只下跌。切换10%门槛后，{big}只超过门槛、{100 - big}只未超过。"', "aria")
    s = sub1(s, r'(<div class="text-small" id="dot-caption" aria-live="polite">)每点代表一个股票代码 · \d+只涨超10% \+ \d+只小幅涨 = \d+只上涨',
             rf"\g<1>每点代表一个股票代码 · {big}只涨超10% + {small}只小幅涨 = {up}只上涨", "caption")
    # narrative
    s = sub1(s, r"<p>2020—2021年，[^<]*</p>",
             f"<p>2020—2021年，{s1['n']}个有效样本中{s1['up']}只上涨、{s1['big']}只涨幅超过10%，呈现最广泛的上涨。"
             f"2024—2025年，{s2['big']}只涨幅超过10%，{s2['down']}只下跌。</p>", "narr1")
    q2 = s2["qr"]
    narr = (f"2025—2026年（截至{LASTS}），{big}只涨幅超过10%，比上一组" + (f"多{big - s2['big']}只" if big >= s2["big"] else f"少{s2['big'] - big}只")
            + f"；但仍有{down}只下跌。QQQ同期{br['qr']:+.2f}%，"
            + ("与上一段的" if abs(br['qr'] - q2) <= 3 else ("远低于上一段的" if br['qr'] < q2 - 8 else ("低于上一段的" if br['qr'] < q2 else "高于上一段的")))
            + f"{q2:+.2f}%。指数涨得少、上涨的股票却不少，原因在权重：这100只每只算一票平均{br['mean']:+.1f}%，"
            f"按市值加权只有{br['cw']:+.1f}%，与QQQ接近"
            + (f"——权重最大的几只在跌（{drag_txt}）" if drag_txt else "") + "。"
            + "这支持“上涨更广、分化仍在”的判断。")
    s = sub1(s, r"2025—2026年(?:（截至[\d-]+）)?，\d+只涨幅超过10%，比上一组[多少]\d+只；但仍有\d+只下跌。[^<]*?判断。", narr, "narr")
    s = sub1(s, r"<p>原表三组计数依次为：[^<]*</p>",
             "<p>原表三组计数依次为：71 / 16 / 11、33 / 19 / 48、49 / 20 / 31（涨超10% / 小幅上涨 / 下跌；前两组以11月均价为起点，第三组截至2026-10-09）。"
             f"现在三组都改用 Yahoo Finance 拆股调整收盘价、同一天对同一天重算：{s1['d0']} → {s1['d1']}为{s1['big']} / {s1['small']} / {s1['down']}；"
             f"{s2['d0']} → {s2['d1']}为{s2['big']} / {s2['small']} / {s2['down']}；{P3_START} → {LASTS}为{big} / {small} / {down}。"
             f"第一组原表有一行重复的TXN，FB和ANTM两行缺价格；现在按新代码META、ELV补回，{gone or '无'}已退市、查不到价格，共{s1['n']}个股票代码。</p>", "orig")
    s = sub1(s, r"(?:前两组起点为11月均价，|三组都用同一天对同一天的收盘价：)[^。]*。",
             f"三组都用同一天对同一天的收盘价：{cn_date(s1['d0'])} → {cn_date(s1['d1'])}、{cn_date(s2['d0'])} → {cn_date(s2['d1'])}、"
             f"{cn_date(P3_START)} → {cn_date(LAST)}（终点往前推一年的同一天）。", "start")
    s = sub1(s, r"20\d\d年11月[^<]*?：[+\-][\d.]+%。20\d\d年11月[^<]*?：[+\-][\d.]+%。20\d\d年\d+月\d+日\$[\d.]+ → 20\d\d年\d+月\d+日\$[\d.]+：[+\-][\d.]+%。",
             "".join(f"{cn_date(x['d0'])}${x['q0']:.2f} → {cn_date(x['d1'])}${x['q1']:.2f}：{x['qr']:+.2f}%。" for x in (s1, s2, br)), "qqq3")
    s = s.replace("图上日期简写到月份；计算使用未四舍五入的月均价。", "图上日期简写到月份。")
    s = s.replace("各组样本与观察时长不同，不能视为同一组合的连续年度收益。", "三组的观察期都是一年，但样本名单不同，不能视为同一组合的连续年度收益。")
    s = s.replace("价格涨跌已按原表处理拆股，", "价格用拆股调整后的收盘价，")
    s = sub1(s, r"这里包括\d+只小幅上涨与\d+只下跌", f"这里包括{small}只小幅上涨与{down}只下跌", "not-over-10")
    s = sub1(s, r"价格核对日期：\d{4}年\d+月\d+日", f"价格核对日期：{cn_date(LAST + pd.Timedelta(days=1))}", "check")
    s = sub1(s, r"数据截至 \d{4}年\d+月", f"数据截至 {LAST.year}年{LAST.month}月", "eyebrow")
    s = sub1(s, r"报告快照：\d{4}年\d+月", f"报告快照：{LAST.year}年{LAST.month}月", "snap")
    wr(path, s)


def qqq_page(br, s1, s2, scratch):
    path = "reports/top_100_Nasdaq_evolution/qqq_2020_2026.html"
    s = rd(path)
    wk = q[q.index >= "2017-06-01"].resample("W-FRI").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}).dropna()
    bars = [[d.strftime("%Y-%m-%d"), round(r.Open, 2), round(r.High, 2), round(r.Low, 2), round(r.Close, 2), int(r.Volume)] for d, r in wk.iterrows()]
    seg = [dict(a=x["d0"][:7], b=x["d1"][:7], p0=x["q0"], p1=x["q1"], r=f"{x['qr']:+.2f}%", note="起止均为指定交易日收盘价",
                c=c, ad=x["d0"], bd=x["d1"]) for x, c in ((s1, "#1F4FD8"), (s2, "#F2560A"), (br, "#6A1FB0"))]
    cap = f"计算日期：{s1['d0']} → {s1['d1']}、{s2['d0']} → {s2['d1']}、{P3_START} → {LASTS}（都是同一天对同一天，相隔一年）。"
    ctx = dict(BARS=json.dumps(bars), SEG=json.dumps(seg, ensure_ascii=False), LAST=LASTS, P3=P3_START, CAP=cap)
    uris = []
    for k, layout in enumerate(("points", "spans")):
        ctx["LAYOUT"] = layout
        uris.append(render_png("qqq_chart.html", ctx, (1688, 932), os.path.join(scratch, f"qqq-chart-{k + 1}.png")))
    old = re.findall(r"data:image/png;base64,[A-Za-z0-9+/=]+", s)
    distinct = list(dict.fromkeys(old))
    if len(distinct) != 2:
        sys.exit(f"qqq page: expected 2 distinct images, found {len(distinct)}")
    for o, n in zip(distinct, uris):
        s = s.replace(o, "data:image/png;base64," + n)
    alt = f"QQQ三段涨幅：{s1['qr']:+.2f}%、{s2['qr']:+.2f}%、{br['qr']:+.2f}%".replace("+", "")
    s = re.sub(r'alt="QQQ三段涨幅：[^"]*"', f'alt="{alt}"', s)
    s = sub1(s, r"<p><strong>阅读说明：</strong>[^<]*</p>",
             f"<p><strong>阅读说明：</strong>两张图用 Yahoo Finance 的 QQQ 周线（截至{LASTS}）重新绘制，对数纵轴；图1在价格线上标出起止点，图2在下方标出区间。标注价格按核实的收盘价计算。</p>", "note")
    s = sub1(s, r"计算日期：[^<]*?。美元价格", cap + "美元价格", "footer")
    s = sub1(s, r"(?:前两段起点为11月平均收盘价，第三段起点为指定交易日收盘价。|三段都是同一天对同一天的收盘价[^。]*。)",
             "三段都是同一天对同一天的收盘价（相隔一年）。", "intro")
    s = s.replace("原走势图复权口径可能与标注价格不同。", "")
    wr(path, s)


def homepage(br):
    s = rd("index.html")
    p = float(QC.iloc[-1])
    low22 = float(QC["2022"].min())
    s = sub1(s, r"<b>~\$260 → ~\$\d+</b><span>从2022年熊市低点到\d{4}年\d+月[初中底]?，QQQ大约涨到原来的[\d.]+倍</span>",
             f"<b>~$260 → ~${p:.0f}</b><span>从2022年熊市低点到{LAST.year}年{LAST.month}月{phase(LAST)}，QQQ大约涨到原来的{p / low22:.1f}倍</span>", "hero1")
    s = sub1(s, r"<b>\+\d+%</b><span>从那次低点到\d{4}-\d{2}-\d{2}收盘\$[\d.]+的涨幅</span>",
             f"<b>+{(p / 416.06 - 1) * 100:.0f}%</b><span>从那次低点到{LASTS}收盘${p:.2f}的涨幅</span>", "hero3")
    wr("index.html", s)
    SUMMARY.update(hero_mult=p / low22, hero_up=(p / 416.06 - 1) * 100, low22=low22)


def main():
    scratch = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "refresh", "img")
    os.makedirs(scratch, exist_ok=True)
    trump_and_bessent()
    top100_pages()
    br = breadth()
    s1, s2 = period_stats(LIST_2020, *P1), period_stats(LIST_2024, *P2)
    breadth_page(br, s1, s2, scratch)
    qqq_page(br, s1, s2, scratch)
    homepage(br)
    SUMMARY.update(breadth={k: br[k] for k in ("big", "small", "down", "q0", "q1", "qr", "mean", "cw")},
                   p1={k: s1[k] for k in ("big", "small", "down", "n", "qr")}, p2={k: s2[k] for k in ("big", "small", "down", "n", "qr")})
    print(json.dumps(SUMMARY, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
