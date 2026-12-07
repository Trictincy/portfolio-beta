#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One-command orchestration for the Portfolio Beta skill.

  python3 run.py --check-gateway --port 4001
  python3 run.py --out ./beta-out --port 4001 [--benchmark QQQ] [--windows 6M,1Y,2Y]

Steps: gateway preflight -> fetch_live.py -> beta_calc.py -> build_board.py -> checks.
Read-only: no order API is ever registered.
"""
import argparse, json, os, re, socket, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def preflight(host, port, timeout=2.0):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True, 'IB Gateway %s:%d 可达' % (host, port)
    except Exception as e:
        return False, ('无法连接 IB Gateway %s:%d（%s）。\n'
                       '请先启动 IB Gateway / TWS 并登录，再在 '
                       'Configure → Settings → API → Settings 勾选 '
                       '"Enable ActiveX and Socket Clients"，确认 API 端口为 %d；'
                       'TWS 实盘/模拟盘请改用 --port 7496 / 7497。'
                       % (host, port, type(e).__name__, port))


def step(script, args):
    cmd = [sys.executable, os.path.join(HERE, script)] + args
    print('\n=== %s ===' % script, flush=True)
    r = subprocess.run(cmd, cwd=HERE)
    if r.returncode != 0:
        raise SystemExit('ERROR: %s failed (exit %d). Fix the cause above and re-run.'
                         % (script, r.returncode))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(os.getcwd(), 'beta-board'),
                    help='workspace for data/ and the HTML output')
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--port', type=int, default=4001)
    ap.add_argument('--client-id', type=int, default=147)
    ap.add_argument('--benchmark', default='QQQ')
    ap.add_argument('--ref', default='SPY')
    ap.add_argument('--windows', default='6M,1Y,2Y')
    ap.add_argument('--years', default='3 Y')
    ap.add_argument('--title', default='组合 Beta 敞口看板')
    ap.add_argument('--fx-hkd', type=float, default=0.128)
    ap.add_argument('--check-gateway', action='store_true')
    a = ap.parse_args()

    ok, msg = preflight(a.host, a.port)
    print('[Gateway 预检] ' + msg, flush=True)
    if a.check_gateway:
        sys.exit(0 if ok else 1)
    if not ok:
        raise SystemExit('\n' + msg + '\n\n预检未通过，已中止（未拉取任何数据）。')

    ws = os.path.abspath(os.path.expanduser(a.out))
    os.makedirs(os.path.join(ws, 'data'), exist_ok=True)
    print('[workspace] %s' % ws)

    step('fetch_live.py', ['--out', ws, '--host', a.host, '--port', str(a.port),
                           '--client-id', str(a.client_id), '--benchmark', a.benchmark,
                           '--ref', a.ref, '--years', a.years])
    step('beta_calc.py', ['--out', ws, '--windows', a.windows, '--benchmark', a.benchmark,
                          '--fx-hkd', str(a.fx_hkd)])
    step('build_board.py', ['--out', ws, '--title', a.title])

    # ---------------- checks ----------------
    print('\n=== checks ===', flush=True)
    B = json.load(open(os.path.join(ws, 'data', 'beta.json'), encoding='utf-8'))
    problems = []
    for t, p in B['portfolio'].items():
        if abs(p['beta'] - p['weighted_beta']) > 0.02:
            problems.append('window %s: regression beta %.3f vs weighted %.3f'
                            % (t, p['beta'], p['weighted_beta']))
    if not (0.0 <= B['cash_w'] <= 0.95):
        problems.append('cash weight %.1f%% looks wrong' % (B['cash_w'] * 100))
    missing = [r['symbol'] for r in B['rows'] if not r.get('beta_contrib') and
               r['beta'].get(B['contribWindow'])]
    if missing:
        problems.append('zero beta contribution for %s' % ','.join(missing))
    html_path = os.path.join(ws, '%s.html' % a.title)
    html = open(html_path, encoding='utf-8').read()
    if re.search(r'https?://', html) or '<script' in html:
        problems.append('HTML is not self-contained (external reference found)')
    recon = B.get('recon', 0.0)
    if abs(recon) > 0.005:
        print('[NOTE] IB 净值/现金/持仓市值差异 %.1f%%（异步刷新），权重已按占比归一，'
              '交付时需说明该差异不计入收益。' % (recon * 100))
    print('[OK] 组合 β %.2f (股票仓 %.2f) · 现金 %.1f%% · R² %.2f'
          % (B['portfolio'][B['contribWindow']]['beta'],
             B['portfolio'][B['contribWindow']]['beta_eq'],
             B['cash_w'] * 100, B['portfolio'][B['contribWindow']]['r2']))
    if problems:
        for p in problems:
            print('[WARN] ' + p)
        print('校验存在异常，请按提示修正后再交付（不要带着错误数字交付）。')
        sys.exit(2)
    print('[OK] 全部检查通过')
    print('\n看板：%s' % html_path)
    print(html_path)


if __name__ == '__main__':
    main()
