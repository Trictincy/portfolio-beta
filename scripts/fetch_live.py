#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only pull from IB Gateway: live positions, account values, and daily bars.

Only reqPositions / reqAccountSummary / reqHistoricalData are used. No order API
is ever registered, so the account cannot be modified by this script.

Output: <out>/data/live.json
"""
import argparse, json, os, threading, time

from ibapi.client import EClient
from ibapi.wrapper import EWrapper
from ibapi.contract import Contract

INFO_CODES = (2100, 2104, 2106, 2107, 2108, 2150, 2158)


class App(EWrapper, EClient):
    def __init__(self):
        EClient.__init__(self, self)
        self.positions, self.summary = [], {}
        self.done_pos = False
        self.bars, self.done, self.errs = {}, {}, {}

    def position(self, account, contract, pos, avgCost):
        self.positions.append({
            'account': account, 'conId': contract.conId, 'symbol': contract.symbol,
            'secType': contract.secType, 'currency': contract.currency,
            'exchange': contract.exchange, 'localSymbol': contract.localSymbol,
            'qty': float(pos), 'avgCost': float(avgCost)})

    def positionEnd(self):
        self.done_pos = True

    def accountSummary(self, reqId, account, tag, value, currency):
        self.summary[tag] = {'value': value, 'currency': currency}

    def historicalData(self, reqId, bar):
        self.bars.setdefault(reqId, []).append({
            'date': bar.date, 'open': bar.open, 'high': bar.high,
            'low': bar.low, 'close': bar.close, 'volume': bar.volume})

    def historicalDataEnd(self, reqId, start, end):
        self.done[reqId] = 'ok'

    def error(self, *args):
        try:
            reqId, code, msg = int(args[0]), int(args[1]), str(args[2])
        except Exception:
            return
        if code in INFO_CODES:
            return
        self.errs.setdefault(reqId, []).append((code, msg))
        if reqId > 0 and reqId not in self.done:
            self.done[reqId] = 'error'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True, help='workspace directory')
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=4001)
    ap.add_argument('--client-id', type=int, default=147)
    ap.add_argument('--benchmark', default='QQQ', help='main benchmark, e.g. QQQ / SPY / IWM')
    ap.add_argument('--ref', default='SPY', help='market reference for the benchmark itself')
    ap.add_argument('--years', default='3 Y', help="history length, e.g. '3 Y' or '18 M'")
    a = ap.parse_args()

    data_dir = os.path.join(os.path.abspath(os.path.expanduser(a.out)), 'data')
    os.makedirs(data_dir, exist_ok=True)

    app = App()
    app.connect(a.host, a.port, clientId=a.client_id)
    threading.Thread(target=app.run, daemon=True).start()
    time.sleep(2.5)
    if not app.isConnected():
        raise SystemExit('ERROR: cannot connect to IB Gateway %s:%d. Start it, log in, '
                         'and enable API socket access.' % (a.host, a.port))

    app.reqAccountSummary(9001, 'All', 'NetLiquidation,TotalCashValue,GrossPositionValue')
    app.reqPositions()
    t0 = time.time()
    while time.time() - t0 < 20 and not app.done_pos:
        time.sleep(0.2)
    app.cancelPositions()
    time.sleep(1.0)
    print('[positions] %d' % len(app.positions))
    for p in app.positions:
        print('   %-7s %-4s %-4s qty=%-12.4f %s'
              % (p['symbol'], p['secType'], p['currency'], p['qty'], p['exchange']))
    if not app.positions:
        raise SystemExit('ERROR: gateway returned 0 positions. Check the account is logged in '
                         'and has holdings, then retry.')

    reqs, seen = [], set()
    for p in app.positions:
        if p['secType'] != 'STK' or p['symbol'] in seen:
            continue
        seen.add(p['symbol'])
        is_hk = p['currency'] == 'HKD'
        reqs.append({'key': p['symbol'], 'symbol': p['symbol'], 'conId': p['conId'],
                     'exchange': p['exchange'] if is_hk else 'SMART',
                     'currency': p['currency']})
    for extra in (a.benchmark, a.ref):
        if extra and extra not in seen:
            seen.add(extra)
            reqs.append({'key': extra, 'symbol': extra, 'conId': None,
                         'exchange': 'SMART', 'currency': 'USD'})

    end_dt = time.strftime('%Y%m%d') + '-23:59:59'
    results, failures = {}, {}
    for i, r in enumerate(reqs, 1):
        c = Contract()
        c.symbol, c.secType, c.exchange, c.currency = r['symbol'], 'STK', r['exchange'], r['currency']
        if r['conId']:
            c.conId = r['conId']
        app.reqHistoricalData(i, c, end_dt, a.years, '1 day', 'TRADES', 1, 1, False, [])
        t0 = time.time()
        while time.time() - t0 < 30 and i not in app.done:
            time.sleep(0.15)
        d = app.bars.get(i, [])
        if d:
            results[r['key']] = {'meta': r, 'bars': d}
            print('  [%2d/%d] %-7s %4d bars %s~%s last=%.2f'
                  % (i, len(reqs), r['key'], len(d), d[0]['date'], d[-1]['date'], d[-1]['close']))
        else:
            failures[r['key']] = app.errs.get(i, [])
            print('  [%2d/%d] %-7s FAILED %s' % (i, len(reqs), r['key'], failures[r['key']][:2]))
        time.sleep(0.7)

    app.disconnect()
    if a.benchmark not in results:
        raise SystemExit('ERROR: no bars for benchmark %s. Cannot compute beta.' % a.benchmark)

    out = os.path.join(data_dir, 'live.json')
    json.dump({'fetchedAt': time.strftime('%Y-%m-%d %H:%M:%S'),
               'positions': app.positions, 'summary': app.summary,
               'bars': results, 'failures': failures,
               'benchmark': a.benchmark, 'ref': a.ref},
              open(out, 'w', encoding='utf-8'), ensure_ascii=False)
    print('[written] %s (%d bytes) | symbols ok=%d failed=%s'
          % (out, os.path.getsize(out), len(results), list(failures) or 'none'))


if __name__ == '__main__':
    main()
