"""Summarize a complete CheckEURUSDTargets46 export using only Python's standard library."""
from pathlib import Path
import csv, math, sys
ROOT=Path(__file__).resolve().parent

def read(path):
    with open(path,encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))

def check(test,msg):
    if not test:
        raise ValueError(msg)

def compare(rows):
    original=read(ROOT/'inputs'/'mt5_46.csv')
    predicted=read(ROOT/'results'/'cases_46.csv')
    check(len(rows)==len(original)==len(predicted)==46,'Need one complete export of 46 cases.')
    scores=[]
    for i,(r,q,p) in enumerate(zip(rows,original,predicted),1):
        label=f'Case {i} needs review. '
        check(r['status']=='checked' and int(r['history_error'])==0 and int(r['bars_attempted'])==20,
              label+'Incomplete request or failed chart check.')
        for field in ['case_id','entry_seconds','side','entry_ms','ticks_seen']:
            check(int(r[field])==int(q[field]),label+field+' changed from original file.')
        for field in ['bid','ask']:
            check(abs(float(r[field])-float(q[field]))<1e-10,label+field+' changed.')
        check(r['baseline_result']==q['quote_outcome'] and r['baseline_trigger_ms']==q['quote_trigger_ms'],
              label+'Original 1.5R comparison differs.')
        check(abs(float(r['risk_pips'])-float(p['stop_pips_at_quote']))<1e-7,label+'Stop size differs.')
        check(r['agreement']==str(int(p['agreement']=='True')) and
              r['expanded']==str(int(p['top_decile_exception']=='True')),label+'Selection mismatch.')
        move=float(r['move_target_R'])
        payoff=float(r['payoff_target_R'])
        check(move==float(p['move_scaled_tp_R']) and payoff==float(p['expected_payoff_tp_R']),
              label+'Target assignments differ.')
        peak=float(r['before_stop_mfe_R'])
        end_move=float(r['stop_or_final_R'])
        stop=int(r['stop_ms'])
        check(math.isfinite(peak) and peak>=0 and math.isfinite(end_move),label+'Invalid excursion.')
        check(stop==0 or int(q['entry_ms'])<=stop<(int(q['entry_seconds'])+18000)*1000,label+'Stop time invalid.')
        check((end_move<=-1+1e-10)==bool(stop) and end_move<=peak+1e-9,label+'Invalid stop or mark.')
        def exit_at(tp):
            if peak>=tp-1e-10:
                return 'target',tp
            if stop:
                return 'stop',-1.
            return 'timeout',end_move
        for name,tp in [('baseline_result',1.5),('move_result',move),('payoff_result',payoff),('fixed225_result',2.25)]:
            check(exit_at(tp)[0]==r[name],label+'Barrier mismatch for '+name)
        check(abs(exit_at(move)[1]-float(r['move_nominal_R']))<1e-8,label+'Return mismatch.')
        options={f'{v/4:.2f}R':exit_at(v/4) for v in range(3,11)}
        options.update(move_scaled=exit_at(move),expected_payoff=exit_at(payoff))
        scores.append(options)
    print('46 cases matched. The new export agrees with the original entry and 1.5R trigger fields.')
    for group in ['all','agreement','expanded']:
        ix=[i for i,r in enumerate(rows) if group=='all' or r[group]=='1']
        print(f'\n{group} ({len(ix)} cases)')
        for name in scores[0]:
            chosen=[scores[i][name] for i in ix]
            hits=sum(k=='target' for k,r in chosen)
            stops=sum(k=='stop' for k,r in chosen)
            print(f'{name:16s}  targets {hits:2d}  stops {stops:2d}  timeouts {len(ix)-hits-stops:2d}  hit rate {hits/len(ix):6.1%}  {sum(r for k,r in chosen):+7.2f}R')
    print('Hypothetical nominal barriers and final quote marks only. Execution costs are unmeasured.')

def main():
    if len(sys.argv)==2:
        path=Path(sys.argv[1]).expanduser()
    elif len(sys.argv)==1:
        root=Path.home()/'Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5/MQL5/Files'
        files=list(root.glob('EURUSDTargets46_*.csv'))
        check(len(files)==1,'Supply the exact CSV path as an argument. Found '+str(len(files))+' exports.')
        path=files[0]
    else:
        raise ValueError('Supply just one export path.')
    compare(read(path))
if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError) as e:
        sys.exit('Quote comparison stopped. '+str(e))
