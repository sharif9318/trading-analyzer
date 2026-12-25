"""Create a self-contained research view from checked quote exports and model output."""
from pathlib import Path
from datetime import datetime, timezone
import json, csv, math, sys
ROOT = Path(__file__).resolve().parent
STUDY = ROOT/'EURUSD_recall'
if not STUDY.is_dir():
    STUDY = ROOT.parent/'work'/'EURUSD_recall'
sys.path.insert(0, str(STUDY))
import check_quotes

def rows(name):
    return check_quotes.read(STUDY / name)

def unique(table, key):
    by = {int(r[key]):r for r in table}
    if len(by) != len(table):
        raise ValueError('Duplicate key '+key)
    return by

def check(condition, message):
    if not condition:
        raise ValueError(message)

def label(t):
    return datetime.fromtimestamp(t, tz=timezone.utc).strftime('%Y-%m-%d %H:%M')

def bounded(v):
    x=float(v)
    check(math.isfinite(x) and 0<=x<=1,'Invalid model score or cutoff')
    return x

def payload():
    saved=rows('inputs/targets46.csv')
    check_quotes.compare(saved)
    models=unique(rows('results/all_2026.csv'),'entry')
    scores=unique(rows('results/followthrough.csv'),'entry_seconds')
    signals=unique(rows('inputs/signal_audit.csv'),'entry')
    candles=rows('inputs/EURUSD_M15_bars.csv')
    by_time={r['time']:i for i,r in enumerate(candles)}
    check(len(models)==153 and models.keys()==scores.keys() and models.keys()<=signals.keys(),'Incorrect evaluation universe')
    plan=json.loads((STUDY/'results/policies.json').read_text())['2026']
    cut={k:bounded(plan[k]) for k in ('rf2_cut','logistic_cut','rf2_top_decile')}
    thresholds={bounded(r['threshold']) for r in scores.values()}
    check(len(thresholds)==1,'Expected one frozen cutoff')
    cut['half']=thresholds.pop()
    verified = unique(saved,'entry_seconds')
    check(list(verified)==sorted(k for k,v in models.items() if v['RF2']=='True'),'RF2 and quote order differ')
    cases=[]
    for t,row in verified.items():
        m,f,s=models[t],scores[t],signals[t]
        long=row['side']=='1'
        check(m['broker_time']==label(t) and m['direction']==s['direction']==('long' if long else 'short'),'Signal identity mismatch')
        rf=bounded(m['RF2_score'])
        lr=bounded(m['logistic_score'])
        score=bounded(f['score'])
        agree,expanded = [row[k]=='1' for k in ('agreement','expanded')]
        check(f['rf2']=='1' and rf>=cut['rf2_cut'] and agree==(lr>=cut['logistic_cut'])
              and expanded==(agree or rf>=cut['rf2_top_decile']) and (f['take']=='1')==(score>=cut['half']), 'Selection differs')
        i=by_time[label(t)]
        before=candles[i-32:i]
        check(len(before)==32 and all(r['time']==label(t-(32-j)*900) and r['server']=='XMGlobal-MT5 5' for j,r in enumerate(before)),'Input window mismatch')
        bars=[[int(round(float(b[k])*100000)) for k in ['open','high','low','close']] for b in before]
        check(all(l<=min(o,c)<=max(o,c)<=h for o,h,l,c in bars),'Bad input candle')
        cases.append(dict(id=int(row['case_id']),time=t,when=label(t),side='BUY' if long else 'SELL',
          rf2=True,agreement=agree,expanded=expanded,take=f['take']=='1',
          rf=rf,lr=lr,score=score,peak=float(row['before_stop_mfe_R']),stopTime=int(row['stop_ms']),
          endR=float(row['stop_or_final_R']),original=row['baseline_result'],trigger=int(row['baseline_trigger_ms']),
          bid=float(row['bid']),ask=float(row['ask']),risk=float(row['risk_pips']),
          move=float(row['move_target_R']),payoff=float(row['payoff_target_R']),
          bars=bars,boundary=float(s['boundary']),ticks=int(row['ticks_seen'])))
    missed = [dict(time=t, sign=1 if models[t]['direction']=='long' else -1,
        atr=float(signals[t]['atr14']), boundary=float(signals[t]['boundary']),
        open=float(candles[by_time[label(t)]]['open']), move=float(models[t]['move_scaled_tp_R']),
        payoff=float(models[t]['expected_payoff_tp_R'])) for t in sorted(models) if t not in verified]
    check(len(missed)==107,'Missing candidate identities')
    return dict(cases=cases,cut=cut,universe=len(models),missed=missed,
        otherClear=sum(r['original_result']=='target' for k,r in models.items() if k not in verified),
        otherAmbiguous=sum(r['original_result']=='ambiguous' for k,r in models.items() if k not in verified))

def build():
    data=payload()
    out=(ROOT/'shell.html').read_text(encoding='utf-8')
    for key,body in [('STYLE',(ROOT/'style.css').read_text()), ('PAYLOAD',json.dumps(data,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')),
                     ('JS','\n'.join((ROOT/f).read_text() for f in ['engine.js','demo.js','coverage.js','app.js']))]:
        check(out.count('@@'+key+'@@')==1,'Template error')
        if key=='JS':
            check('</script' not in body.lower(),'Embedded close tag')
        out=out.replace('@@'+key+'@@',body)
    (ROOT/'TradingAnalyzer.html').write_text(out,encoding='utf-8')
    print('Created TradingAnalyzer.html')

if __name__=='__main__':
    build()
