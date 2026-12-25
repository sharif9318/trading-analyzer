"""Standalone, aggregate-only view of the development loss diagnostic."""
from html import escape


NAMES = {
    'est_fraction': 'Estimated spread / risk',
    'atr_pips': 'M15 ATR in pips',
    'relative_atr': 'ATR / usual ATR at this time',
    'breakout': 'Breakout distance / ATR',
    'h1_distance': 'H1 EMA distance / ATR',
    'trend': 'H1 trend vs trade',
    'session': 'Signal open, broker time',
    'direction': 'Trade direction',
}
PERIODS = {'pooled': '2024–25', '2024': '2024', '2025': '2025'}
CSS = """
*{box-sizing:border-box}
body{background:#f1f5f4;color:#163633;font:15px/1.5 -apple-system,BlinkMacSystemFont,Arial,sans-serif;
     margin:0 auto;padding:30px 18px;max-width:1140px;font-variant-numeric:tabular-nums}
h1,h2,p{margin:.3em 0} h1{font-size:clamp(26px,4vw,39px);line-height:1.15} h2{font-size:19px;margin-top:24px}
small{color:#30665e;letter-spacing:.09em;font-weight:700} p{max-width:85ch;color:#435e5b}
input{position:absolute;opacity:0;width:1px;height:1px} label{display:inline-block;cursor:pointer;
      padding:7px 19px;border-radius:6px;background:#dfeae8;margin:20px 5px 10px 0;font-weight:600}
input:checked+label{background:#135c54;color:white}input:focus-visible+label{outline:3px solid #e99728}
section{display:none}
#p-pooled:checked~#v-pooled,#p-2024:checked~#v-2024,#p-2025:checked~#v-2025{display:block}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px;margin:6px 0 15px}
.stats div,.sheet{background:white;border:1px solid #dbe6e4;border-radius:9px}
.stats div{padding:13px 16px;color:#476660;font-size:13px}.stats b{display:block;font-size:23px;color:#173e39}
.sheet{overflow-x:auto;margin:12px 0 20px}table{border-collapse:collapse;width:100%;white-space:nowrap}
th,td{padding:9px 14px;text-align:right;border-bottom:1px solid #e5eceb}
th:first-child,td:first-child{text-align:left}thead{background:#184b46;color:white;font-size:13px}
tbody th{font-weight:500}.group th{color:#28574f;background:#dfebe8;font-weight:700;font-size:14px}
.rate{min-width:155px}.bar{height:5px;border-radius:3px;background:#e7eceb;margin-top:4px}
.bar i,.bar em{display:block;height:100%;border-radius:3px}.bar i{background:#d49b30}.bar em{background:#138376}
.loss{color:#953e2c}.gain{color:#006354}tr:not(.group):hover td{background:#f6faf9}
@media print{body{background:white;font-size:11px} input,label{display:none}tr{break-inside:avoid}td,th{padding:4px 9px}}
"""


def number(n):
    return '—' if n is None else f'{n:+.2f}'.replace('-', '−')


def row(label, card):
    low, high = card['hit_rate']
    if low is None:
        rate = '—'
    else:
        caption = f'{low:.1%}' if low == high else f'{low*100:.1f}–{high:.1%}'
        share = low/high if high else 0.
        rate = (caption+f'<div class="bar"><i style="width:{100*high:.3f}%">'
                f'<em style="width:{100*share:.3f}%"></em></i></div>')
    cash = card['checked_returns']
    net = cash['net_R'] if card['checked'] else None
    color = 'loss' if net is not None and net < 0 else 'gain'
    return (f'<tr><th scope="row">{escape(label)}</th><td>{card["checked"]} / {card["n"]}</td>'
            f'<td>{card["targets"]}</td><td class="rate">{rate}</td>'
            f'<td class="{color}">{number(net)}</td><td>{number(cash["per_checked_R"])}</td>'
            f'<td>{card["positive_quarters"]} / {card["represented_quarters"]}</td></tr>')


def group_title(factor, cuts):
    if factor not in cuts:
        return NAMES[factor]
    a, b = cuts[factor]
    fmt = '.2%' if factor == 'est_fraction' else '.3f'
    return f'{NAMES[factor]} · low ≤ {a:{fmt}} · high > {b:{fmt}}'


def section(report, key):
    card = report['overall'][key]
    cash = card['checked_returns']
    stats = [('Checked / eligible', f'{card["checked"]} / {card["n"]}'),
             ('Targets', card['targets']), ('Stops', cash['stops']), ('Timeouts', cash['timeouts']),
             ('First-quote stops', cash['first_stops']), ('Net R on checked', number(cash['net_R']))]
    tiles = ''.join(f'<div>{name}<b>{value}</b></div>' for name, value in stats)
    rows = [row('All opportunities', card),
            row('Expanding Agreement', report['agreement']['expanding'][key]),
            row('12-month Agreement', report['agreement']['rolling_12'][key])]
    for factor in NAMES:
        title = group_title(factor, report['cutoffs'])
        rows.append(f'<tr class="group"><th colspan="7">{escape(title)}</th></tr>')
        for level, period in report['groups'][factor].items():
            name = level.replace('_', ' ').capitalize()
            if factor == 'session':
                name = {'early': '08:00–10:45', 'middle': '11:00–13:45', 'late': '14:00–16:45'}[level]
            rows.append(row(name, period[key]))
    return f"""<section id="v-{key}"><h2>{PERIODS[key]} · Quote replay</h2>
<div class="stats">{tiles}</div>
<p>Green bars show confirmed hits as a percentage of eligible entries. Amber extends to
the highest possible rate if every unresolved case hits. Returns use checked quotes only.</p>
<div class="sheet"><table><thead><tr><th>Group</th><th>Checked / eligible</th><th>Hits</th>
<th>Hit rate</th><th>Net R</th><th>R / checked</th><th>Positive quarters</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>"""


def render(report):
    selectors = ''.join(f'<input type="radio" name="period" id="p-{key}"'
                        f'{" checked" if key == "pooled" else ""}><label for="p-{key}">{label}</label>'
                        for key, label in PERIODS.items())
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>EURUSD · Loss diagnostic</title><style>{CSS}</style><body>
<small>TRADING ANALYZER · EURUSD M15 · DEVELOPMENT</small>
<h1>Where breakout trades lost money</h1>
<p>Each characteristic splits the same opportunity pool. Compare rows within a section.
The cutoffs come from 2021–23 signals and are rounded for display.</p>
{selectors}{''.join(section(report, key) for key in PERIODS)}
<p>One R is the initial stop distance. The replay uses a 1.5R target, historical spread,
stop overshoot, timeout marks and an assumed 0.05R extra per entry. Positive quarter counts
include only quarters with checked entries. First-quote stops are included in the stop count.
Quotes cannot verify actual fills or fees.</p></body></html>"""
