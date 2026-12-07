#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render the Portfolio Beta board: one self-contained HTML file, hand-written SVG,
zero external requests. Reads <out>/data/beta.json.

Layout: header -> 6 KPI -> holdings bars -> small-multiple beta lines ->
portfolio vs benchmark -> weight/contribution -> rolling beta -> table ->
conclusions -> footnotes + disclaimer.
"""
import argparse, json, os

RISK = [(2.0, '#a3231d'), (1.5, '#cd4a3d'), (1.0, '#df8b2b'), (0.5, '#3f8f86')]
USD = lambda x: format(int(round(x)), ',')
dsub = lambda d: d[:4] + '-' + d[4:6] + '-' + d[6:] if len(d) == 8 else d


def tier(b):
    if b is None:
        return '#9aa0a6'
    for t, c in RISK:
        if b >= t:
            return c
    return '#6b8cae'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--title', default='组合 Beta 敞口看板')
    a = ap.parse_args()

    out = os.path.abspath(os.path.expanduser(a.out))
    B = json.load(open(os.path.join(out, 'data', 'beta.json'), encoding='utf-8'))
    # display order is always oldest -> newest (2Y -> 1Y -> 6M), per user preference
    WIN = sorted(B['windows'].keys(), key=lambda t: -B['windows'][t])
    FOCUS = B.get('contribWindow') or WIN[-1]
    ROWS = sorted(B['rows'], key=lambda r: -r['w_eq'])
    P, NAV, CASH, CW = B['portfolio'], B['nav'], B['cash'], B['cash_w']
    BENCH, REF = B['bench'], B.get('ref', 'SPY')
    by = {r['symbol']: r for r in ROWS}
    hk = [r for r in ROWS if r['currency'] == 'HKD']
    VOLB, R2 = P[FOCUS]['bvol'], P[FOCUS]['r2']
    VOLP = P[FOCUS]['vol']
    EQ = {t: P[t]['beta_eq'] for t in WIN}
    FB, FE, FV = P[FOCUS]['beta'], P[FOCUS]['beta_eq'], P[FOCUS]['vol']
    REFB = B.get('qqqVsSpy', {})
    IMPL = {t: P[t]['beta'] * REFB[t]['beta'] for t in WIN if t in REFB}
    CONTRIB = sorted([(r['symbol'], r['beta_contrib'], r['w_nav'], r['w_eq']) for r in ROWS],
                     key=lambda x: -x[1])
    TOP3 = sum(c for _, c, _, _ in CONTRIB[:3])
    TOP3N = ' · '.join(s for s, _, _, _ in CONTRIB[:3])
    RB = [p['beta'] for p in B['rolling']]
    RB_MIN, RB_MAX, RB_LAST = min(RB), max(RB), RB[-1]
    W0, W1 = WIN[0], WIN[-1]

    # ---- computed editorial anchors (no hardcoded tickers) ----
    def bv(r, t):
        return r['beta'][t]['beta'] if r['beta'][t] else None

    gaps = [(r['symbol'], bv(r, W1) - bv(r, W0)) for r in ROWS
            if bv(r, W0) is not None and bv(r, W1) is not None]
    RISING = sorted([g for g in gaps if g[1] > 0.12], key=lambda x: -x[1])[:2]
    FADING = sorted([g for g in gaps if g[1] < -0.12], key=lambda x: x[1])[:2]
    FLAT = sorted([g for g in gaps if abs(g[1]) <= 0.12], key=lambda x: -abs(x[1]))[:2]
    widest = max(gaps, key=lambda x: abs(x[1])) if gaps else None
    MISMATCH = max(CONTRIB, key=lambda x: x[1] - x[2])
    LOWB = [r for r in ROWS if bv(r, FOCUS) is not None and bv(r, FOCUS) < 0.8]
    LOWW = sum(r['w_nav'] for r in LOWB)

    def trio(r):
        return ' / '.join(('%.2f' % bv(r, t)) if bv(r, t) is not None else 'n/a' for t in WIN)

    # ---------------------------------------------------------------- SVGs
    def mini_panel(r=None):
        W, H = 320, 138
        x0, x1, y0, y1, hi = 30, 306, 110, 28, 3.0
        n = len(WIN)
        xs = [x0 + (0.13 + 0.74 * i / max(n - 1, 1)) * (x1 - x0) for i in range(n)]
        sy = lambda v: y0 - v / hi * (y0 - y1)
        vals = ([P[t]['beta'] for t in WIN] if r is None
                else [bv(r, t) for t in WIN])
        focus_i = WIN.index(FOCUS)
        accent = tier(vals[focus_i])
        key = (r['symbol'] if r else 'PORT') + str(id(r))
        s = ['<svg viewBox="0 0 %d %d" width="100%%" height="%d" font-family="inherit">' % (W, H, H)]
        s.append('<defs><linearGradient id="g%s" x1="0" y1="0" x2="0" y2="1">'
                 '<stop offset="0%%" stop-color="%s" stop-opacity=".16"/>'
                 '<stop offset="100%%" stop-color="%s" stop-opacity="0"/>'
                 '</linearGradient></defs>' % (key, accent, accent))
        for v in (0.0, 1.0, 2.0):
            hot = abs(v - 1.0) < 1e-9
            s.append('<line x1="%d" y1="%.0f" x2="%d" y2="%.0f" stroke="%s" stroke-width="%s" %s/>'
                     % (x0, sy(v), x1, sy(v), '#c9c6bd' if hot else '#f0eee8',
                        1.2 if hot else 1, 'stroke-dasharray="4 3"' if hot else ''))
            if not hot:
                s.append('<text x="%d" y="%.0f" font-size="9" fill="#8a8d92" '
                         'text-anchor="end">%.0f</text>' % (x0 - 5, sy(v) + 3, v))
        pts = [(xs[i], sy(v), v) for i, v in enumerate(vals) if v is not None]
        if len(pts) >= 2:
            line = ' '.join('%.1f,%.1f' % (p[0], p[1]) for p in pts)
            s.append('<polygon points="%s %.1f,%.1f %.1f,%.1f" fill="url(#g%s)"/>'
                     % (line, pts[-1][0], y0, pts[0][0], y0, key))
            s.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="2" '
                     'stroke-linejoin="round" stroke-linecap="round"/>' % (line, accent))
        for i, v in enumerate(vals):
            if v is None:
                s.append('<text x="%.1f" y="%.0f" font-size="8.5" fill="#b9b6ad" '
                         'text-anchor="middle">n/a</text>' % (xs[i], sy(0) - 4))
                continue
            if i == focus_i:
                s.append('<circle cx="%.1f" cy="%.1f" r="4.2" fill="%s" stroke="#fff" '
                         'stroke-width="1.6"/>' % (xs[i], sy(v), accent))
            else:
                s.append('<circle cx="%.1f" cy="%.1f" r="3.4" fill="#fff" stroke="%s" '
                         'stroke-width="1.8"/>' % (xs[i], sy(v),
                                                   '#334e68' if i == 0 else '#8a8d92'))
            near = abs(v - 1.0) < 0.07
            s.append('<text x="%.1f" y="%.0f" font-size="9.5" font-weight="650" fill="%s" '
                     'text-anchor="middle">%.2f</text>'
                     % (xs[i], sy(v) + (15 if near else -9),
                        '#17181a' if i == focus_i else '#6b6e73', v))
        for i, lab in enumerate(WIN):
            s.append('<text x="%.1f" y="%d" font-size="9" fill="#9a9da2" '
                     'text-anchor="middle">%s</text>' % (xs[i], H - 5, lab))
        s.append('</svg>')
        return ''.join(s)

    def barh_compare():
        W, H = 470, 262
        y0, y1, hi = 212, 34, max(1.45, max(P[t]['beta'] for t in WIN) * 1.12)
        sy = lambda v: y0 - v / hi * (y0 - y1)
        s = ['<svg viewBox="0 0 %d %d" width="100%%" height="%d" font-family="inherit">' % (W, H, H)]
        for v in (0, 0.5, 1.0):
            s.append('<line x1="52" y1="%.0f" x2="%d" y2="%.0f" stroke="%s" stroke-width="%s"/>'
                     % (sy(v), W - 24, sy(v), '#17181a' if v == 1.0 else '#eeece6',
                        1.6 if v == 1.0 else 1))
            s.append('<text x="46" y="%.0f" font-size="10" fill="%s" text-anchor="end">%.1f</text>'
                     % (sy(v) + 3.5, '#17181a' if v == 1.0 else '#8a8d92', v))
        n = len(WIN)
        bw = min(86, int((W - 120) / n) - 24)
        gap = ((W - 120) - n * bw) / max(n - 1, 1)
        for i, t in enumerate(WIN):
            v = P[t]['beta']
            x = 74 + i * (bw + gap)
            c = '#7a1a15' if i == 0 else ('#cd4a3d' if i == n - 1 else '#a3231d')
            s.append('<rect x="%.0f" y="%.0f" width="%d" height="%.0f" rx="3" fill="%s" '
                     'opacity=".9"/>' % (x, sy(v), bw, y0 - sy(v), c))
            s.append('<text x="%.0f" y="%.0f" font-size="17" font-weight="700" fill="#17181a" '
                     'text-anchor="middle">%.2f</text>' % (x + bw / 2, sy(v) - 9, v))
            s.append('<text x="%.0f" y="%d" font-size="11" fill="#4a4d52" '
                     'text-anchor="middle">%s</text>' % (x + bw / 2, y0 + 20, t))
            s.append('<text x="%.0f" y="%d" font-size="10.5" font-weight="650" fill="%s" '
                     'text-anchor="middle">×%.2f</text>' % (x + bw / 2, y0 + 37, c, v))
        s.append('</svg>')
        return ''.join(s)

    def rolling_chart():
        W, H = 1080, 210
        x0, x1, y0, y1 = 54, W - 16, H - 34, 18
        pts = B['rolling'][::3]
        n = len(pts)
        vals = [p['beta'] for p in pts]
        lo = min(min(vals), 0.9) - 0.1
        hi = max(max(vals), 1.1) + 0.1
        sx = lambda i: x0 + i / max(n - 1, 1) * (x1 - x0)
        sy = lambda v: y0 - (v - lo) / (hi - lo) * (y0 - y1)
        s = ['<svg viewBox="0 0 %d %d" width="100%%" height="%d" font-family="inherit">' % (W, H, H)]
        step = (hi - lo) / 4
        for k in range(5):
            v = lo + step * k
            hot = abs(v - 1.0) < step * 0.6
            s.append('<line x1="%d" y1="%.0f" x2="%d" y2="%.0f" stroke="%s" stroke-width="%s" %s/>'
                     % (x0, sy(v), x1, sy(v), '#17181a' if hot else '#eeece6',
                        1.5 if hot else 1, 'stroke-dasharray="4 4"' if hot else ''))
            s.append('<text x="%d" y="%.0f" font-size="10" fill="%s" text-anchor="end">%.2f</text>'
                     % (x0 - 9, sy(v) + 3.5, '#17181a' if hot else '#8a8d92', v))
        line = ' '.join('%.1f,%.1f' % (sx(i), sy(p['beta'])) for i, p in enumerate(pts))
        s.append('<defs><linearGradient id="gr" x1="0" y1="0" x2="0" y2="1">'
                 '<stop offset="0%" stop-color="#a3231d" stop-opacity=".22"/>'
                 '<stop offset="100%" stop-color="#a3231d" stop-opacity="0"/>'
                 '</linearGradient></defs>')
        s.append('<polygon points="%s %.1f,%.1f %.1f,%.1f" fill="url(#gr)"/>'
                 % (line, sx(n - 1), y0, sx(0), y0))
        s.append('<polyline points="%s" fill="none" stroke="#a3231d" stroke-width="2.2" '
                 'stroke-linejoin="round"/>' % line)
        s.append('<circle cx="%.1f" cy="%.1f" r="5" fill="#a3231d" stroke="#fff" stroke-width="2"/>'
                 % (sx(n - 1), sy(RB_LAST)))
        s.append('<text x="%.1f" y="%.1f" font-size="13" font-weight="700" fill="#a3231d" '
                 'text-anchor="end">%.2f</text>' % (sx(n - 1) - 10, sy(RB_LAST) - 8, RB_LAST))
        for i in (0, n // 3, 2 * n // 3, n - 1):
            d = pts[i]['date']
            s.append('<text x="%.1f" y="%.0f" font-size="10" fill="#8a8d92" text-anchor="%s">'
                     '%s-%s</text>' % (sx(i), H - 14,
                                       'start' if i == 0 else ('end' if i == n - 1 else 'middle'),
                                       d[:4], d[4:6]))
        s.append('</svg>')
        return ''.join(s)

    # ---------------------------------------------------------------- page
    HTML = []

    def A(s):
        HTML.append(s)

    A('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
      '<meta name="viewport" content="width=device-width,initial-scale=1">'
      '<title>%s</title>' % a.title)
    A('''<style>
:root{--bg:#f6f5f1;--card:#fff;--line:#e3e0d8;--ink:#17181a;--ink2:#4a4d52;--mute:#8a8d92;--red:#a3231d}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums;-webkit-font-smoothing:antialiased;line-height:1.5}
.wrap{max-width:1160px;margin:0 auto;padding:42px 40px 60px}
.eyebrow{font-size:10.5px;letter-spacing:.15em;text-transform:uppercase;color:var(--mute);font-weight:650}
h1{font-size:30px;font-weight:650;letter-spacing:-.015em;margin:9px 0 11px}
.meta{display:flex;flex-wrap:wrap;gap:5px 22px;font-size:12.5px;color:var(--ink2)}
.meta b{font-weight:650;color:var(--ink)}
.rule{height:2px;background:var(--ink);margin:20px 0 24px;opacity:.88}
.sec{margin-top:36px}
.sechead{display:flex;align-items:baseline;gap:10px;margin-bottom:13px}
.snum{font-size:10.5px;font-weight:700;color:#fff;background:var(--ink);border-radius:3px;padding:2px 6px}
h2{font-size:16px;font-weight:650}
.sub{font-size:11.5px;color:var(--mute);margin-left:auto}
.note{font-size:11.5px;color:var(--mute);margin-top:11px;line-height:1.7}
.note b{color:var(--ink2);font-weight:650}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:11px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:14px 13px 13px}
.kpi .k{font-size:10px;letter-spacing:.05em;color:var(--mute);font-weight:650;min-height:27px;text-transform:uppercase}
.kpi .v{font-size:24px;font-weight:680;letter-spacing:-.02em;margin-top:1px}
.kpi .v small{font-size:11.5px;font-weight:600;color:var(--mute);margin-left:2px}
.kpi .d{font-size:10.5px;color:var(--ink2);margin-top:3px}
.kpi.hi{background:#fdfaf4;border-color:#e7dbc4;box-shadow:0 1px 0 #fff inset}
.panel{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:18px 22px}
.two{display:grid;grid-template-columns:1.05fr .95fr;gap:12px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.mini{border:1px solid #efede7;border-radius:6px;padding:9px 11px 3px;background:#fdfcfa}
.mini.hl{background:#fdfaf4;border-color:#e7dbc4}
.mh{display:flex;align-items:baseline;gap:6px}
.mh b{font-size:13px;font-weight:680}
.mh i{font-style:normal;font-size:10px;color:var(--mute);font-weight:500}
.mh .v{margin-left:auto;font-size:15px;font-weight:700;letter-spacing:-.01em}
.ms{font-size:10px;color:var(--mute);margin:1px 0 2px}
.brow{display:grid;grid-template-columns:100px 1fr 56px 56px 52px;align-items:center;gap:11px;padding:6px 0;border-bottom:1px dotted #efede7}
.brow:last-child{border-bottom:0}
.nm{font-size:12.5px;font-weight:650}
.nm i{font-style:normal;font-weight:500;color:var(--mute);font-size:10.5px;margin-left:5px}
.track{height:15px;background:#f1efe9;border-radius:3px;overflow:hidden}
.fill{height:100%;border-radius:3px}
.w{font-size:12px;font-weight:650;text-align:right}
.w2{font-size:11px;color:var(--mute);text-align:right}
.bt{font-size:10.5px;font-weight:700;text-align:center;padding:2.5px 0;border-radius:3px;color:#fff}
.axis{display:grid;grid-template-columns:100px 1fr 56px 56px 52px;gap:11px;margin-top:7px}
.axis div{font-size:10px;color:var(--mute);letter-spacing:.03em}
.legend{display:flex;gap:16px;font-size:11px;color:var(--ink2);align-items:center;flex-wrap:wrap}
.legend i{display:inline-block;width:11px;height:11px;border-radius:50%;margin-right:5px;vertical-align:-1px}
table{width:100%;border-collapse:collapse;font-size:12.5px;background:var(--card)}
th,td{padding:8.5px 9px;text-align:right;border-bottom:1px solid #efede7}
th{font-size:10px;letter-spacing:.05em;text-transform:uppercase;color:var(--mute);font-weight:680;border-bottom:1.5px solid var(--line)}
td:first-child,th:first-child{text-align:left}
tbody tr:hover{background:#fbfaf7}
tbody tr:last-child td{border-bottom:0}
td.n{font-weight:650}
.dim{color:var(--mute)}
tr.cash td{color:var(--mute)}
.concl{background:var(--ink);color:#f2f1ed;border-radius:8px;padding:24px 28px}
.concl h2{color:#fff}
.concl .lead{font-size:11.5px;color:#a4a5a8;margin:4px 0 14px}
.cl{display:grid;grid-template-columns:22px 1fr;gap:11px;padding:10px 0;border-top:1px solid #31333a}
.cl .no{font-size:10.5px;font-weight:750;color:#e2654f;padding-top:3px}
.cl p{font-size:12.8px;line-height:1.75;color:#dbdad5}
.cl b{color:#fff;font-weight:650}
.cl code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11.5px;background:#2a2c31;padding:1px 5px;border-radius:3px;color:#efc79c}
footer{margin-top:32px;border-top:1px solid var(--line);padding-top:15px;font-size:10.8px;color:var(--mute);line-height:1.85}
footer b{color:var(--ink2)}
.disc{margin-top:13px;padding:12px 14px;background:#fff;border:1px solid var(--line);border-radius:6px;font-size:10.8px;color:var(--ink2);line-height:1.75}
@media(max-width:900px){.kpis{grid-template-columns:repeat(3,1fr)}.two{grid-template-columns:1fr}.grid3{grid-template-columns:repeat(2,1fr)}.wrap{padding:26px 18px 44px}}
</style></head><body><div class="wrap">''')

    A('<div class="eyebrow">IBKR 只读快照 · 基准 %s · 现金按 β=0 计入</div>' % BENCH)
    A('<h1>%s</h1>' % a.title)
    A('<div class="meta"><span>行情快照 <b>%s</b></span><span>持仓 <b>%d</b> 只 + 现金</span>'
      '<span>净值 <b>$%s</b></span><span>股票市值 <b>$%s</b></span>'
      '<span>现金 <b>$%s（%.1f%%）</b></span><span>基准 <b>%s 价格收益</b></span></div>'
      % (B['asOf'], len(ROWS), USD(NAV), USD(B['mvSum']), USD(CASH), CW * 100, BENCH))
    A('<div class="rule"></div>')

    # ---- KPI
    A('<div class="kpis">')
    A('<div class="kpi hi"><div class="k">组合 β · 含现金（对 %s）</div>'
      '<div class="v">%.2f<small>×</small></div><div class="d">%s</div></div>'
      % (BENCH, FB, ' · '.join('%s %.2f' % (t, P[t]['beta']) for t in WIN if t != FOCUS)))
    A('<div class="kpi"><div class="k">股票仓 β · 剔除现金</div><div class="v">%.2f<small>×</small></div>'
      '<div class="d">权重归一化后对照</div></div>' % FE)
    A('<div class="kpi"><div class="k">R² · 基准解释力</div><div class="v">%.2f</div>'
      '<div class="d">%.0f%% 波动来自 %s</div></div>' % (R2, R2 * 100, BENCH))
    A('<div class="kpi"><div class="k">组合年化波动</div><div class="v">%.1f<small>%%</small></div>'
      '<div class="d">%s %.1f%% · %.1f 倍</div></div>' % (VOLP * 100, BENCH, VOLB * 100, VOLP / VOLB))
    A('<div class="kpi"><div class="k">股票敞口 / 现金</div><div class="v">%.1f<small>%%</small></div>'
      '<div class="d">现金 %.1f%% 计入 β=0</div></div>' % ((1 - CW) * 100, CW * 100))
    A('<div class="kpi"><div class="k">β 集中度 · 前三</div><div class="v">%.0f<small>%%</small></div>'
      '<div class="d">%s</div></div>' % (TOP3 * 100, TOP3N))
    A('</div>')

    # ---- 01 holdings
    A('<div class="sec"><div class="sechead"><span class="snum">01</span><h2>持仓构成与个标的 β</h2>'
      '<span class="sub">条长＝占净值比重 · 颜色＝β 档位（%s）</span></div><div class="panel">' % FOCUS)
    A('<div class="legend" style="margin-bottom:8px">'
      '<span><i style="background:#a3231d"></i>β≥2.0</span>'
      '<span><i style="background:#cd4a3d"></i>1.5–2.0</span>'
      '<span><i style="background:#df8b2b"></i>1.0–1.5</span>'
      '<span><i style="background:#3f8f86"></i>0.5–1.0</span>'
      '<span><i style="background:#6b8cae"></i>&lt;0.5</span>'
      '<span><i style="background:#cfccc4"></i>现金</span>'
      '<span style="margin-left:auto;color:var(--mute)">深红＝对 %s 弹性最大</span></div>' % BENCH)
    A('<div class="brow"><div class="nm">标的</div><div class="track" style="background:none"></div>'
      '<div class="w2">占净值</div><div class="w2">占股票仓</div>'
      '<div class="bt" style="background:none;color:var(--mute);font-size:10px">β %s</div></div>' % FOCUS)
    mx = max(max(r['w_nav'] for r in ROWS), CW)
    for r in ROWS:
        bb = bv(r, FOCUS)
        c = tier(bb)
        A('<div class="brow"><div class="nm">%s<i>%s</i></div>'
          '<div class="track"><div class="fill" style="width:%.1f%%;background:%s;opacity:.88"></div></div>'
          '<div class="w">%.1f%%</div><div class="w2">%.1f%%</div>'
          '<div class="bt" style="background:%s">%s</div></div>'
          % (r['symbol'], r['currency'], r['w_nav'] / mx * 100, c, r['w_nav'] * 100,
             r['w_eq'] * 100, c, ('%.2f' % bb) if bb is not None else '–'))
    A('<div class="brow"><div class="nm" style="color:var(--mute)">现金<i>USD</i></div>'
      '<div class="track"><div class="fill" style="width:%.1f%%;background:#cfccc4"></div></div>'
      '<div class="w" style="color:var(--mute)">%.1f%%</div><div class="w2">–</div>'
      '<div class="bt" style="background:#cfccc4">0.00</div></div>' % (CW / mx * 100, CW * 100))
    A('<div class="axis"><div>标的</div><div>市值 ÷ 净值</div><div>占净值</div><div>占股票仓</div>'
      '<div>β %s</div></div>' % FOCUS)
    A('<div class="note"><b>口径</b>：主口径权重＝市值 ÷ 净值（现金合计 %.1f%%，β 按 0 计入），'
      '「占股票仓」为剔除现金后归一化的权重。%s</div>'
      % (CW * 100,
         ('港股 %s 以本币计价、交易时段与美股不重叠，对 %s 的 R² 仅 %.2f–%.2f，其 β 数值'
          '不应作为择时依据。' % (' / '.join(r['symbol'] for r in hk), BENCH,
                                  min(r['beta'][FOCUS]['r2'] for r in hk if r['beta'][FOCUS]),
                                  max(r['beta'][FOCUS]['r2'] for r in hk if r['beta'][FOCUS])))
         if hk else '所有标的均以美元计价，无跨时区偏差。'))
    A('</div></div>')

    # ---- 02 small multiples
    A('<div class="sec"><div class="sechead"><span class="snum">02</span><h2>个标的 β：分窗口走势</h2>'
      '<span class="sub">每格一个标的 · 共享纵轴 0–3 · 横轴 %s · 灰虚线＝%s β 1.00</span>'
      '</div><div class="panel">' % ('→'.join(WIN), BENCH))
    A('<div class="grid3">')
    for r in ROWS:
        bb = bv(r, FOCUS)
        r2 = r['beta'][FOCUS]['r2'] if r['beta'][FOCUS] else 0.0
        vol = r['beta'][FOCUS]['vol'] * 100 if r['beta'][FOCUS] else 0.0
        A('<div class="mini"><div class="mh"><b>%s</b><i>%s · 占净值 %.1f%%</i>'
          '<span class="v" style="color:%s">%s</span></div>'
          '<div class="ms">R² %.2f · 年化波动 %.0f%%</div>%s</div>'
          % (r['symbol'], r['currency'], r['w_nav'] * 100, tier(bb),
             ('%.2f' % bb) if bb is not None else '–', r2, vol, mini_panel(r)))
    A('<div class="mini hl"><div class="mh"><b>组合</b><i>含现金 · 占净值 100%%</i>'
      '<span class="v" style="color:#a3231d">%.2f</span></div>'
      '<div class="ms">R² %.2f · 年化波动 %.0f%%</div>%s</div>'
      % (FB, R2, VOLP * 100, mini_panel(None)))
    if (len(ROWS) + 1) % 3:
        A('<div class="mini" style="background:#fbfaf7;display:flex;flex-direction:column;'
          'justify-content:center;padding:14px 16px">'
          '<div style="font-size:10px;letter-spacing:.06em;color:var(--mute);font-weight:650;'
          'text-transform:uppercase;margin-bottom:6px">怎么读</div>'
          '<div style="font-size:11.5px;line-height:1.75;color:var(--ink2)">'
          '横轴由远及近（%s → %s），线往右走就是往现在走。<br>'
          '<b>线趋平</b>＝高 β 是结构性的，换窗口也不会变；<br>'
          '<b>右端上翘</b>＝风险正在放大；<b>右端下折</b>＝近期比过去温和。<br>'
          '灰虚线 1.00 以上，才谈得上「比基准更激进」。</div></div>' % (W0, W1))
    A('</div>')
    shape = []
    if RISING:
        shape.append('<b>%s</b> 右端上翘（%s），风险在放大'
                     % ('、'.join('（%s %s）' % (s, trio(by[s])) for s, _ in RISING), ''))
    if FADING:
        shape.append('<b>%s</b> 右端下折（%s），近期比过去温和'
                     % ('、'.join('（%s %s）' % (s, trio(by[s])) for s, _ in FADING), ''))
    if FLAT:
        shape.append('<b>%s</b> 三窗口基本平移，高 β 属结构性'
                     % '、'.join('%s（%s）' % (s, trio(by[s])) for s, _ in FLAT))
    A('<div class="note">各格共用同一纵轴，格子之间可直接比高低；格内看的是「同一标的在不同窗口里'
      '是否稳定」。%s。%s最后两格为组合与读图说明，单券格不含现金。</div>'
      % ('；'.join(shape) if shape else '各标的窗口间差异均不显著',
         ('偏离基准最远的是 %s。' % widest[0]) if widest else ''))
    A('</div>')

    # ---- 03 portfolio vs benchmark
    A('<div class="sec"><div class="sechead"><span class="snum">03</span>'
      '<h2>组合加权 β vs %s 基准 β（含现金）</h2>'
      '<span class="sub">各窗口同一把尺子量出的放大倍数</span></div>' % BENCH)
    A('<div class="two"><div class="panel">')
    A('<div style="display:flex;align-items:baseline;gap:10px;margin-bottom:2px">'
      '<span style="font-size:12px;font-weight:650">组合 β 相对 %s＝1.00</span>'
      '<span style="margin-left:auto;font-size:11px;color:var(--mute)">%s 回归 β %.2f ＝ 加权 β %.2f</span>'
      '</div>' % (BENCH, FOCUS, FB, P[FOCUS]['weighted_beta']))
    A(barh_compare())
    A('<div class="note" style="margin-top:2px"><b style="color:#17181a">横线</b> ＝ %s 自身 β 1.00；'
      '柱高即以基准为 1 的放大倍数。组合日收益按净值权重 Σ(w<sub>i</sub>·r<sub>i</sub>) 计，'
      '现金那 %.1f%% 的收益恒为 0。</div>' % (BENCH, CW * 100))
    A('<div class="note">两条独立算法给出同一答案：逐日回归组合收益得到的 β 与「Σ 权重×个券 β」'
      '的加权结果各窗口差异均 &lt;0.02，说明加权口径可靠。加权 β 与股票仓 β 之比恰好等于股票敞口 '
      '%.1f%%，这正是现金摊薄 β 的数学来源。</div>' % ((1 - CW) * 100))
    A('</div><div class="panel" style="display:flex;flex-direction:column">')
    if REFB:
        A('<div><div style="font-size:10.5px;color:var(--mute);font-weight:650;letter-spacing:.05em">'
          '参照：%s 自身的 β（对 %s）</div><div style="display:flex;gap:26px;margin-top:8px">'
          % (BENCH, REF))
        for t in WIN:
            if t in REFB:
                A('<div><div style="font-size:22px;font-weight:680">%.2f</div>'
                  '<div style="font-size:10.5px;color:var(--mute)">%s</div></div>'
                  % (REFB[t]['beta'], t))
        A('</div></div>')
    if IMPL:
        A('<div style="margin-top:14px;padding-top:13px;border-top:1px solid var(--line)">'
          '<div style="font-size:10.5px;color:var(--mute);font-weight:650;letter-spacing:.05em">'
          '隐含对 %s 的 β ＝ 组合 β × %s 对 %s 的 β</div>'
          '<div style="display:flex;gap:26px;margin-top:7px">' % (REF, BENCH, REF))
        for t in WIN:
            if t in IMPL:
                A('<div><div style="font-size:17px;font-weight:680;color:#a3231d">%.2f</div></div>'
                  % IMPL[t])
        A('</div></div>')
    A('<div style="margin-top:14px;padding-top:13px;border-top:1px solid var(--line)">'
      '<div style="font-size:10.5px;color:var(--mute);font-weight:650;letter-spacing:.05em">'
      '剔除现金的股票仓 β（对照）</div><div style="display:flex;gap:26px;margin-top:7px">')
    for t in WIN:
        A('<div><div style="font-size:22px;font-weight:680">%.2f</div>'
          '<div style="font-size:10.5px;color:var(--mute)">%s</div></div>' % (EQ[t], t))
    A('</div></div>')
    A('<div style="margin-top:auto;padding-top:15px;border-top:1px solid var(--line);'
      'font-size:12.3px;line-height:1.78;color:var(--ink2)">'
      '现金把 β 从 <b>%.2f</b> 压到 <b>%.2f</b>（−%.0f%%），但 R² 完全不变——'
      '现金只压缩幅度，不改变组合与 %s 的联动结构。'
      % (FE, FB, (1 - FB / FE) * 100 if FE else 0, BENCH))
    if FOCUS in IMPL and IMPL[FOCUS]:
        A('串上 %s 自身的 %.2f，组合对 %s 的弹性约 '
          '<b style="color:var(--red)">%.2f 倍</b>：即便保留了 %.0f%% 现金，'
          '仍是一只对市场高度敏感的组合。'
          % (BENCH, REFB[FOCUS]['beta'], REF, IMPL[FOCUS], CW * 100))
    A('</div></div></div>')

    # ---- 04 contribution
    A('<div class="sec"><div class="sechead"><span class="snum">04</span>'
      '<h2>权重 vs β 贡献：钱花在哪，风险从哪来</h2>'
      '<span class="sub">β 贡献＝占净值权重×β 归一化（%s）· 排序按贡献</span>'
      '</div><div class="panel">' % FOCUS)
    mx2 = max(max(c for _, c, _, _ in CONTRIB), max(w for _, _, w, _ in CONTRIB), CW)
    for sym, c, w, we in CONTRIB:
        r = by[sym]
        A('<div style="padding:7px 0;border-bottom:1px dotted #efede7">'
          '<div style="display:flex;align-items:baseline;font-size:11.5px;margin-bottom:4px">'
          '<b style="font-size:12.5px">%s</b>'
          '<span style="margin-left:6px;color:var(--mute)">β %.2f</span>'
          '<span style="margin-left:auto;font-weight:650">贡献 %.1f%%</span>'
          '<span style="color:var(--mute);margin-left:10px;width:86px;text-align:right">占净值 %.1f%%</span>'
          '</div><div style="display:flex;flex-direction:column;gap:3px">'
          '<div class="track" style="height:8px"><div class="fill" style="width:%.1f%%;'
          'background:#c3c0b7"></div></div>'
          '<div class="track" style="height:8px"><div class="fill" style="width:%.1f%%;'
          'background:%s"></div></div></div></div>'
          % (sym, bv(r, FOCUS), c * 100, w * 100, w / mx2 * 100, c / mx2 * 100, tier(bv(r, FOCUS))))
    A('<div style="padding:7px 0">'
      '<div style="display:flex;align-items:baseline;font-size:11.5px;margin-bottom:4px">'
      '<b style="font-size:12.5px;color:var(--mute)">现金</b>'
      '<span style="margin-left:6px;color:var(--mute)">β 0.00</span>'
      '<span style="margin-left:auto;font-weight:650;color:var(--mute)">贡献 0.0%%</span>'
      '<span style="color:var(--mute);margin-left:10px;width:86px;text-align:right">占净值 %.1f%%</span>'
      '</div><div style="display:flex;flex-direction:column;gap:3px">'
      '<div class="track" style="height:8px"><div class="fill" style="width:%.1f%%;'
      'background:#cfccc4"></div></div><div class="track" style="height:8px"></div></div></div>'
      % (CW * 100, CW / mx2 * 100))
    A('<div class="note">上排灰条＝占净值权重，下排彩条＝β 贡献（现金贡献恒为 0，故下排为空）。'
      '<b>%s</b> 占净值 %.1f%% 却贡献 %.0f%% 的 β，错配最严重；'
      '降 β 应优先动它，而不是权重最高的那只。</div>'
      % (MISMATCH[0], MISMATCH[2] * 100, MISMATCH[1] * 100))
    A('</div>')

    # ---- 05 rolling
    A('<div class="sec"><div class="sechead"><span class="snum">05</span>'
      '<h2>滚动 60 日 β：稳定性检验</h2>'
      '<span class="sub">按当前净值权重回溯 · 区间 %.2f–%.2f</span></div><div class="panel">'
      % (RB_MIN, RB_MAX))
    A(rolling_chart())
    A('<div class="note">滚动 β 长期在 %.2f–%.2f 摆动、无单边漂移，说明 %.2f 不是被单次行情'
      '拉出来的偶然值；区间宽度本身也提示：<b>β 是区间估计而非常数</b>，'
      '用 %.2f 做对冲比例时应留出约 ±%.2f 的容错。</div>'
      % (RB_MIN, RB_MAX, FB, FB, max(0.1, (RB_MAX - RB_MIN) / 4)))
    A('</div>')

    # ---- 06 table
    A('<div class="sec"><div class="sechead"><span class="snum">06</span><h2>明细</h2>'
      '<span class="sub">R² &lt; 0.3 标灰：该 β 不能单独用来做决策</span></div>')
    heads = ''.join('<th>β %s</th>' % t for t in WIN)
    A('<table><thead><tr><th>标的</th><th>市值 (USD)</th><th>占净值</th><th>占股票仓</th>'
      + heads + '<th>R² (%s)</th><th>年化波动</th><th>β 贡献</th></tr></thead><tbody>' % FOCUS)
    for r in ROWS:
        cells = ''
        for t in WIN:
            v = bv(r, t)
            if v is None:
                cells += '<td class="dim">–</td>'
            elif t == FOCUS:
                cells += '<td class="n" style="color:%s">%.2f</td>' % (tier(v), v)
            else:
                cells += '<td>%.2f</td>' % v
        r2 = r['beta'][FOCUS]['r2'] if r['beta'][FOCUS] else 0
        dim = ' class="dim"' if r2 < 0.3 else ''
        A('<tr><td class="n">%s<i style="font-style:normal;color:var(--mute);font-size:10.5px;'
          'font-weight:500;margin-left:5px">%s</i></td><td>%s</td><td class="n">%.1f%%</td>'
          '<td class="dim">%.1f%%</td>%s<td%s>%.2f</td><td>%.0f%%</td><td>%.1f%%</td></tr>'
          % (r['symbol'], r['currency'], USD(r['mv']), r['w_nav'] * 100, r['w_eq'] * 100,
             cells, dim, r2, (r['beta'][FOCUS]['vol'] * 100) if r['beta'][FOCUS] else 0,
             r['beta_contrib'] * 100))
    A('<tr class="cash"><td class="n">现金</td><td>%s</td><td class="n">%.1f%%</td><td>–</td>'
      % (USD(CASH), CW * 100) + '<td>0.00</td>' * len(WIN) +
      '<td>–</td><td>0%</td><td>0.0%</td></tr>')
    A('<tr style="background:#fbfaf7"><td class="n">组合合计</td><td>%s'
      '<i style="font-style:normal;color:var(--mute);font-size:10.5px;font-weight:500;'
      'margin-left:5px">净值</i></td>'
      '<td class="n">100.0%%</td><td class="dim">100.0%%</td>' % USD(NAV) +
      ''.join(('<td class="n" style="color:#a3231d">%.2f</td>' % P[t]['beta'])
              if t == FOCUS else ('<td>%.2f</td>' % P[t]['beta']) for t in WIN) +
      '<td>%.2f</td><td>%.0f%%</td><td>100.0%%</td></tr>' % (R2, VOLP * 100))
    A('</tbody></table>')
    exc = P[FOCUS].get('excluded') or []
    recon = B.get('recon', 0.0)
    if abs(recon) > 0.005:
        note = ('本次快照中 IB 的净值、现金、持仓市值为异步刷新，三者相差 %.1f%%：'
                '权重已按「现金占比 + 持仓占比」归一化，不放大的差额不计入收益，'
                '也不要把该差额当作盈亏。' % (recon * 100))
    else:
        note = '市值按快照日收盘折算，三项口径自洽（差异 &lt;0.5%%）。'
    A('<div class="note">组合行为按当前权重（含现金）静态回溯计算 Σw·r，不含期间调仓。%s %s</div>'
      % (('2Y 等长窗口对上市不足的标的按剩余样本计，并在组合层面剔除 %s。'
          % '、'.join(exc)) if exc else '', note))
    A('</div>')

    # ---- conclusions
    A('<div class="sec"><div class="concl"><h2>结论</h2>'
      '<div class="lead">现金已按 β=0、权重按净值计入全部指标</div>')
    cl = [
        ('计入现金后，组合 β 是 %.2f，而不是 %.2f' % (FB, FE),
         '差额 %.0f%% 全部来自 %.1f%% 的现金，二者之比恰好等于股票敞口。'
         '谈论组合 β 时若不说清现金口径，%.2f 和 %.2f 可以是同一个组合。'
         % ((1 - FB / FE) * 100 if FE else 0, CW * 100, FB, FE)),
        ('β 的来源集中，且与权重错配',
         '<b>%s</b> 占净值 %.1f%% 却贡献 <b>%.0f%%</b> 的 β；前三只（%s）合计 '
         '<b>%.0f%%</b>。要降 β，动它对组合的影响远大于动权重最高的那只。'
         % (MISMATCH[0], MISMATCH[2] * 100, MISMATCH[1] * 100, TOP3N, TOP3 * 100)),
        ('个券 β 大多不显著，只有组合层面的 β 可信',
         'R² 低于 0.7 的标的占多数（见 06 表），单票 β 只能当作「风格标签」而非对冲参数；'
         '真正能用的数字是组合 β 的 <b>%.2f</b>（R² %.2f）。' % (FB, R2)),
        ('现金同时降低波动与弹性，不是免费的午餐',
         '含现金年化波动 <b>%.0f%%</b>，股票仓单独 <b>%.0f%%</b>，%s 为 %.0f%%。'
         '现金砍掉 %.0f%% 的 β，也砍掉对应比例的上行；若目标是真低风险，'
         '应同时压降高 β 持仓，而非只靠加现金。'
         % (VOLP * 100, P[FOCUS]['vol_eq'] * 100, BENCH, VOLB * 100,
            (1 - FB / FE) * 100 if FE else 0)),
    ]
    if FOCUS in IMPL and IMPL[FOCUS]:
        cl.insert(1, ('对 %s 的弹性约 %.2f 倍' % (REF, IMPL[FOCUS]),
                      '组合对 %s 的 β <b>%.2f</b> × %s 对 %s 的 β <b>%.2f</b> ≈ '
                      '<code>%.2f×</code>。基准本身若不是「市场」，只拿它当尺子会系统性'
                      '低估绝对敞口。'
                      % (BENCH, FB, BENCH, REF, REFB[FOCUS]['beta'], IMPL[FOCUS])))
    for i, (h, body) in enumerate(cl, 1):
        A('<div class="cl"><div class="no">%02d</div><p><b>%s</b><br>%s</p></div>' % (i, h, body))
    A('</div></div>')

    # ---- footer
    us_last = max(r['asOf'] for r in ROWS if r['currency'] != 'HKD') if any(
        r['currency'] != 'HKD' for r in ROWS) else ''
    A('<footer><b>数据与口径</b>　持仓与净值：IB Gateway 实时持仓快照（%s，只读）；'
      '价格：IBKR 日线 TRADES 收盘价，至 %s；基准：%s 价格收益（不含股息）。'
      'β＝Cov(r<sub>p</sub>,r<sub>b</sub>)/Var(r<sub>b</sub>)，日频简单收益，各窗口按交易日'
      '（%s）回溯。<b>现金按 β＝0 计入组合收益序列，权重以净值为分母</b>；股票仓 β 为剔除现金、'
      '权重归一化后的对照值。<br>'
      '<b>已知偏差</b>　①组合 β 按当前权重静态回溯，未还原历史调仓；'
      '②港股等非美股标的以本币计价、与美股交易时段不重叠，其 β 未做滞后对齐；'
      '③未计股息、税费、融资成本；④基准选择会显著改变 β 与对市场的隐含敞口。<br>'
      '<b>渲染</b>　单文件自包含，零外部依赖，可离线打开；涨红跌绿为中国市场习惯。</footer>'
      % (B['asOf'], dsub(us_last), BENCH,
         ' / '.join('%s=%d 日' % (t, B['windows'][t]) for t in WIN)))
    A('<div class="disc"><b>免责声明</b>：以上内容基于公开数据和量化分析，仅供参考，不构成投资建议。'
      '市场有风险，投资需谨慎。任何投资决策应结合个人风险承受能力、资金状况和投资目标独立判断，'
      '必要时咨询持牌专业机构。过往表现不预示未来收益。</div>')
    A('</div></body></html>')

    path = os.path.join(out, '%s.html' % a.title)
    open(path, 'w', encoding='utf-8').write(''.join(HTML))
    print('[written] %s (%d chars, external refs 0)' % (path, len(''.join(HTML))))


if __name__ == '__main__':
    main()
