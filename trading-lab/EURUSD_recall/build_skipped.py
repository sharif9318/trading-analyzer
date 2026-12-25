"""Regenerate CheckEURUSDSkipped107.mq5 from the archived 2026 study. Standard library only."""
from pathlib import Path
from datetime import datetime, timezone
import csv
import hashlib
import re

ROOT = Path(__file__).resolve().parent
TEMPLATE = 'CheckEURUSDTargets46.mq5'
DEST = ROOT/'CheckEURUSDSkipped107.mq5'
HASHES = {
    TEMPLATE: 'c4bb03024565fe530b0b02a1ca66f340120a7b75030c75f41e7400d1a3a4da0e',
    'results/all_2026.csv': 'd5f0a376940805b8c31b6f842cb8cb9722c99f3de5484fcb70c97cb70ee15ce7',
    'inputs/signal_audit.csv': '8216eec01326d77ef3f475130fff3e52680bac63a3f0b339c3068c6dcc1c279e',
    'inputs/EURUSD_M15_bars.csv': 'af082eff5186a6fec81c04c892f338a6a354f07377afb0b3f541ed5fd978b463',
    'inputs/mt5_46.csv': 'b114f1ac75591cec562d27c5820b57a7569913dc241a566fd1f6780971312bec'
}


def require(flag, msg):
    if not flag:
        raise ValueError(msg)


def read(name):
    with (ROOT/name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def label(seconds):
    # Seconds represent the same wall-clock labels as MT5, with no conversion.
    return datetime.fromtimestamp(seconds, timezone.utc).strftime('%Y-%m-%d %H:%M')


def arrays(rows, idx, bars):
    data = {name: [] for name in ('EntryTime', 'Side', 'Boundary', 'AtrAtSignal',
                                  'MoveTP', 'PayoffTP', 'StrictBoth', 'Expanded', 'ExpectedOHLC')}
    for row in rows:
        t = int(row['entry'])
        sig = idx[t]
        require(row['broker_time'] == label(t) == sig['broker_time'] and t % 900 == 0, 'Time mismatch')
        require(sig['direction'] == row['direction'] and sig['direction'] in ('long','short'), 'Direction')
        data['EntryTime'].append(str(t))
        data['Side'].append('1' if sig['direction'] == 'long' else '-1')
        data['Boundary'].append(format(float(sig['boundary']), '.5f'))
        data['AtrAtSignal'].append(format(float(sig['atr14']), '.17f'))
        for key, col in [('MoveTP','move_scaled_tp_R'),('PayoffTP','expected_payoff_tp_R')]:
            tp = float(row[col])
            require(tp*4 in range(3,11), 'Off-grid take-profit')
            data[key].append(str(tp))
        data['StrictBoth'].append(str(int(row['agreement'] == 'True')))
        data['Expanded'].append(str(int(row['top_decile_exception'] == 'True')))
        for j in range(20):
            bar = bars[label(t + j * 900)]
            require(bar['server'] == 'XMGlobal-MT5 5' and bar['digits'] == '5', 'Unexpected market')
            price = [round(float(bar[f])*100000) for f in ('open','high','low','close')]
            require(0 < price[2] <= min(price[0],price[3]) <= max(price[0],price[3]) <= price[1],
                    'Invalid OHLC')
            data['ExpectedOHLC'].extend(map(str, price))
    return data


def verify(script, data, n):
    for key, values in data.items():
        size = n * (80 if key == 'ExpectedOHLC' else 1)
        match = re.search(r'const (?:long|int|double) '+key+r'\[(\d+)\]=\{([^}]*)\};', script)
        require(match and int(match.group(1)) == size == len(values), 'Wrong array size for ' + key)
        got = list(map(float, match.group(2).split(',')))
        require(got == list(map(float, values)), 'Array mismatch for ' + key)


def build():
    for name, expected in HASHES.items():
        require(hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == expected, 'Changed input ' + name)
    script = (ROOT/TEMPLATE).read_text()
    rows = read('results/all_2026.csv')
    included = [r for r in rows if r['RF2'] == 'True']
    skipped = [r for r in rows if r['RF2'] == 'False']
    entries = [int(r['entry']) for r in rows]
    require(len(included) == 46 and len(skipped) == 107 and len(rows) == 153 and
            entries == sorted(set(entries)), 'Unexpected case set')
    require([r['entry'] for r in included] == [r['entry_seconds'] for r in read('inputs/mt5_46.csv')],
            'Mismatch with original cases')
    require(all(r['agreement'] == r['top_decile_exception'] == 'False' for r in skipped), 'Unexpected filter')
    audit = {int(r['entry']):r for r in read('inputs/signal_audit.csv')}
    bars = {r['time']:r for r in read('inputs/EURUSD_M15_bars.csv')}
    # First reconstruct all nine arrays for the original 46 as a control.
    verify(script, arrays(included, audit, bars), 46)
    data = arrays(skipped, audit, bars)
    prefix = script[:script.index('const long EntryTime')].replace('LastCase=46;', 'LastCase=107;')
    prefix = prefix.replace('version "1.01"', 'version "1.02"')
    prefix += '// The original RF2 skipped these 107 cases. Case IDs are local to this file.\n'
    suffix = script[script.index('bool ContextOK()'):]
    suffix = suffix.replace('EURUSDTargets46', 'EURUSDSkipped107')
    suffix = re.sub(r'\b46\b', '107', suffix).replace('!=3680', '!=8560')
    suffix = suffix.replace('ArraySize(EntryTime)!=107 ||',
                            'ArraySize(EntryTime)!=107 || ArraySize(Side)!=107 ||\n'
                            '      ArraySize(Boundary)!=107 || ArraySize(AtrAtSignal)!=107 ||')
    lines = []
    for key, values in data.items():
        tp = 'long' if key == 'EntryTime' else 'double' if key in (
            'Boundary','AtrAtSignal','MoveTP','PayoffTP') else 'int'
        lines.append(f'const {tp} {key}[{len(values)}]={{\n')
        lines.append(',\n'.join('  '+','.join(values[i:i+8]) for i in range(0, len(values), 8)))
        lines.append('\n};\n')
    output = prefix + ''.join(lines) + suffix
    verify(output, data, 107)
    for s in ('FirstCase<1 || LastCase>107 || LastCase<FirstCase', 'input int LastCase=107;',
              'ArraySize(ExpectedOHLC)!=8560', 'for(int b=0;b<20;b++)', 'if(valid==107)',
              'ACCOUNT_TRADE_MODE_DEMO', 'EURUSDSkipped107_', 'n<=0 || err!=0 || n>200000',
              'ms<=last_ms', 'bid_bar_mismatch', 'if(FileIsExist(file))'):
        require(s in output, 'Missing guard ' + s)
    require(not re.search(r'OrderSend|CTrade|#import|#include|WebRequest|SocketCreate|ChartSet', output),
            'Unexpected side effects')
    require(output[output.index('bool ContextOK()'):output.index('void OnStart()')] ==
            script[script.index('bool ContextOK()'):script.index('void OnStart()')], 'Replay engine changed')
    DEST.write_text(output, encoding='ascii')
    print('Verified 46 original and 107 skipped cases, 2,140 new bars, 8,560 OHLC fields.')
    print(DEST.name)


if __name__ == '__main__':
    build()
