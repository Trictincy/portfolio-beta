#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Per-holding and portfolio beta against a benchmark, over several windows.

Primary basis: cash is included with beta = 0 and weights are taken on net
liquidation value, so the portfolio series is sum(w_nav * r_i). The equity-only
basis (cash stripped, weights renormalised) is also reported for contrast.

Offline math on <out>/data/live.json -> <out>/data/beta.json
"""
import argparse, json, math, os

MIN_OBS = 30


def parse_windows(spec):
    out = {}
    for tok in spec.split(','):
        tok = tok.strip().upper().replace(' ', '')
        if not tok:
            continue
        unit, num = tok[-1], tok[:-1]
        try:
            n = int(num)
        except ValueError:
            raise SystemExit('ERROR: bad window token %r (use e.g. 6M,1Y,2Y)' % tok)
        days = n * 21 if unit == 'M' else n * 252 if unit == 'Y' else n
        out[tok] = days
    if not out:
        raise SystemExit('ERROR: --windows is empty')
    return out


def series(b):
    return {x['date']: x['close'] for x in b if x['close'] > 0}


def returns(px):
    ds = sorted(px)
    return {b: px[b] / px[a] - 1.0 for a, b in zip(ds, ds[1:])}


def align(*dicts):
    keys = set(dicts[0])
    for d in dicts[1:]:
        keys &= set(d)
    return sorted(keys)


def stats(ra, rb):
    n = len(ra)
    ma, mb = sum(ra) / n, sum(rb) / n
    va = sum((x - ma) ** 2 for x in ra) / (n - 1)
    vb = sum((x - mb) ** 2 for x in rb) / (n - 1)
    cov = sum((a - ma) * (b - mb) for a, b in zip(ra, rb)) / (n - 1)
    corr = cov / math.sqrt(va * vb) if va > 0 and vb > 0 else 0.0
    return {'beta': cov / vb if vb else 0.0, 'corr': corr, 'r2': corr * corr, 'n': n,
            'vol': math.sqrt(va * 252), 'bvol': math.sqrt(vb * 252)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--windows', default='6M,1Y,2Y')
    ap.add_argument('--benchmark', default=None, help='defaults to the one in live.json')
    ap.add_argument('--fx-hkd', type=float, default=0.128,
                    help='HKD->USD rate for HK listings (peg band 0.1277-0.1290)')
    a = ap.parse_args()

    out = os.path.abspath(os.path.expanduser(a.out))
    LIVE = json.load(open(os.path.join(out, 'data', 'live.json'), encoding='utf-8'))
    WIN = parse_windows(a.windows)
    BENCH = a.benchmark or LIVE.get('benchmark') or 'QQQ'
    REF = LIVE.get('ref') or 'SPY'
    if BENCH not in LIVE['bars']:
        raise SystemExit('ERROR: benchmark %s has no bars in live.json' % BENCH)

    pos = [p for p in LIVE['positions'] if p['qty'] != 0]
    summ = {k: float(v['value']) for k, v in LIVE['summary'].items()}
    NAV = summ['NetLiquidation']
    GROSS = summ.get('GrossPositionValue', float('nan'))
    CASH = summ['TotalCashValue']

    px = {k: series(v['bars']) for k, v in LIVE['bars'].items()}
    bench_r = returns(px[BENCH])

    rows = []
    for p in pos:
        s = p['symbol']
        if s not in px:
            print('[skip] %s: no bars' % s)
            continue
        last = px[s][max(px[s])]
        fx = a.fx_hkd if p['currency'] == 'HKD' else 1.0
        rows.append({'symbol': s, 'qty': p['qty'], 'currency': p['currency'],
                     'last': last, 'asOf': max(px[s]), 'fx': fx,
                     'mv': abs(p['qty']) * last * fx, 'ret': returns(px[s])})
    if not rows:
        raise SystemExit('ERROR: no usable positions (price data missing for all).')

    MV_SUM = sum(r['mv'] for r in rows)
    # IB reports NetLiquidation, cash and gross position value as separate async
    # messages; they can drift by >1% intraday. Anchor the weights on the reported
    # cash share and renormalise the equity sleeve so weights + cash = 100%.
    CASH_W = CASH / NAV if NAV else 0.0
    RECON = (CASH + MV_SUM - NAV) / NAV if NAV else 0.0
    if abs(RECON) > 0.005:
        print('[WARN] 净值 %.0f ≠ 现金 %.0f + 持仓市值 %.0f（差 %.1f%%）。'
              '已在权重上按现金占比归一化，请勿把该差额当作收益。'
              % (NAV, CASH, MV_SUM, RECON * 100))
    for r in rows:
        r['w_nav'] = r['mv'] / MV_SUM * (1.0 - CASH_W)
        r['w_eq'] = r['mv'] / MV_SUM

    for r in rows:
        r['beta'] = {}
        for tag, nd in WIN.items():
            d = align(r['ret'], bench_r)[-nd:]
            if len(d) < MIN_OBS:
                r['beta'][tag] = None
                continue
            st = stats([r['ret'][x] for x in d], [bench_r[x] for x in d])
            st['span'] = [d[0], d[-1]]
            st['coverage'] = len(d) / nd
            r['beta'][tag] = st

    portfolio = {}
    for tag, nd in WIN.items():
        inc = [r for r in rows if r['beta'][tag] and r['beta'][tag]['coverage'] >= 0.9]
        if not inc:
            continue
        exc = [r['symbol'] for r in rows if r not in inc]
        w_nav = sum(r['w_nav'] for r in inc)
        w_eq = sum(r['w_eq'] for r in inc)
        d = align(bench_r, *[r['ret'] for r in inc])[-nd:]
        br = [bench_r[x] for x in d]

        pr = [sum(r['w_nav'] / (w_nav + CASH_W) * r['ret'][x] for r in inc) for x in d]
        st = stats(pr, br)
        pr_eq = [sum(r['w_eq'] / w_eq * r['ret'][x] for r in inc) for x in d]
        st_eq = stats(pr_eq, br)

        cum = bcum = 1.0
        for x in pr:
            cum *= 1 + x
        for x in br:
            bcum *= 1 + x
        st.update({
            'beta_eq': st_eq['beta'], 'vol_eq': st_eq['vol'],
            'weighted_beta': sum(r['w_nav'] / (w_nav + CASH_W) * r['beta'][tag]['beta'] for r in inc),
            'weighted_beta_eq': sum(r['w_eq'] / w_eq * r['beta'][tag]['beta'] for r in inc),
            'span': [d[0], d[-1]], 'included': [r['symbol'] for r in inc], 'excluded': exc,
            'cash_w': CASH_W, 'ret': cum - 1, 'bret': bcum - 1,
        })
        portfolio[tag] = st
    if not portfolio:
        raise SystemExit('ERROR: no window had enough overlapping history.')

    ref_r = returns(px[REF]) if REF in px else None
    bench_vs_ref = {}
    if ref_r:
        for tag, nd in WIN.items():
            d = align(bench_r, ref_r)[-nd:]
            bench_vs_ref[tag] = stats([bench_r[x] for x in d], [ref_r[x] for x in d])

    # focus window: 1Y is the industry-standard read; fall back to the median window
    order = [t for t in WIN if t in portfolio]
    ref_tag = '1Y' if '1Y' in order else order[len(order) // 2]
    inc = [r for r in rows if r['beta'][ref_tag]]
    d_all = align(bench_r, *[r['ret'] for r in inc])
    w_nav = sum(r['w_nav'] for r in inc)
    pr_full = [sum(r['w_nav'] / (w_nav + CASH_W) * r['ret'][x] for r in inc) for x in d_all]
    rolling = []
    for i in range(60, len(d_all) + 1):
        s = stats(pr_full[i - 60:i], [bench_r[x] for x in d_all[i - 60:i]])
        rolling.append({'date': d_all[i - 1], 'beta': s['beta'], 'r2': s['r2']})

    tot = sum(r['w_nav'] * r['beta'][ref_tag]['beta'] for r in inc) / (w_nav + CASH_W)
    for r in rows:
        r['beta_contrib'] = (r['w_nav'] * r['beta'][ref_tag]['beta'] / (w_nav + CASH_W) / tot
                             if r['beta'][ref_tag] else 0.0)

    out_data = {'asOf': LIVE['fetchedAt'], 'priceAsOf': max(max(px[k]) for k in px),
                'nav': NAV, 'gross': GROSS, 'cash': CASH, 'cash_w': CASH_W, 'mvSum': MV_SUM, 'recon': RECON,
                'fx': a.fx_hkd, 'bench': BENCH, 'ref': REF, 'basis': 'nav_incl_cash',
                'windows': WIN, 'contribWindow': ref_tag,
                'rows': [{k: v for k, v in r.items() if k != 'ret'} for r in rows],
                'portfolio': portfolio, 'qqqVsSpy': bench_vs_ref, 'rolling': rolling}
    json.dump(out_data, open(os.path.join(out, 'data', 'beta.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)

    print('[cash] weight %.1f%% (beta=0) | stocks %.1f%% of NAV'
          % (CASH_W * 100, (1 - CASH_W) * 100))
    print('%-7s %7s %7s %8s %s' % ('sym', 'w_nav', 'w_eq', 'mv',
                                   ' '.join('%6s' % t for t in WIN)))
    for r in sorted(rows, key=lambda x: -x['w_eq']):
        cells = ' '.join('%6s' % (('%.2f' % r['beta'][t]['beta']) if r['beta'][t] else '  -')
                         for t in WIN)
        print('%-7s %6.1f%% %6.1f%% %8.0f %s' % (r['symbol'], r['w_nav'] * 100,
                                                 r['w_eq'] * 100, r['mv'], cells))
    for t in WIN:
        if t in portfolio:
            p = portfolio[t]
            print('[%s] portfolio beta=%.3f (weighted %.3f, r2 %.3f, vol %.3f) | '
                  'equity-only %.3f | n=%d%s'
                  % (t, p['beta'], p['weighted_beta'], p['r2'], p['vol'], p['beta_eq'], p['n'],
                     (' excluded=' + ','.join(p['excluded'])) if p['excluded'] else ''))
    print('[bench] %s vs %s: %s' % (BENCH, REF,
                                    {t: round(v['beta'], 3) for t, v in bench_vs_ref.items()}))
    print('[written] %s' % os.path.join(out, 'data', 'beta.json'))


if __name__ == '__main__':
    main()
