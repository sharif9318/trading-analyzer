"""Rebuild tables and research predictions with no MT5 connection."""
import study as s
import targets as t
import json
from pathlib import Path
from study import np,pd,OUT
from targets import LEVELS,BASE

def compare_selection(p,z,year):
    y=z.outcome.to_numpy()
    f=p.RF2.to_numpy()
    metrics=[]
    for name in p.select_dtypes(include=['bool']):
        a=p[name].to_numpy()
        pool='EMA' if name.startswith('ema_') else 'RF2'
        mask=f if pool=='RF2' else np.ones(len(p),bool)
        assert not (a&~mask).any()
        m=s.counts(y[mask],a[mask])
        full=s.counts(y,a)
        metrics.append(dict(year=year,selection=name,recall_pool=pool,**m,
                            all_EMA_recall_low=full['recall_low'],all_EMA_recall_high=full['recall_high'],
                            R_low=z.r_low[a].sum(),R_high=z.r_high[a].sum()))
    return metrics

def resample(p,z,path,ix,choices,year,group):
    rng=np.random.default_rng(762)
    month,inv=np.unique(p.month.to_numpy(),return_inverse=True)
    draws=rng.integers(0,len(month),(10000,len(month)))
    def summed(v):
        return np.bincount(inv,weights=v,minlength=len(month))[draws].sum(axis=1)
    def interval(values):
        a=values[np.isfinite(values)]
        if not len(a):
            return (None,None,0)
        low,high=np.percentile(a,[2.5,97.5])
        return low,high,len(a)
    def div(n,d):
        return np.divide(n,d,out=np.full(n.shape,np.nan),where=d>0)
    def add(rule,metric,raw):
        lo,hi,n=interval(raw)
        rows.append(dict(year=year,group=group,rule=rule,metric=metric,
                         p025=lo,p975=hi,replicates=n))
    rows=[]
    sel=p[group].to_numpy()
    hit=(z.outcome=='target').to_numpy()
    if group=='RF2':
        def stats(key):
            a=p[key].to_numpy()
            wins=summed(a&hit)
            return (div(wins,summed(a)),div(wins,summed(sel&hit)))
        prec,recall=stats('agreement')
        for key in p.select_dtypes(include='bool'):
            if key.startswith('ema_') or key=='agreement':
                continue
            new_prec,new_rec=stats(key)
            add(key,'precision_pp_minus_agreement',100*(new_prec-prec))
            add(key,'recall_pp_minus_agreement',100*(new_rec-recall))
    for rule,choice in choices.items():
        if rule=='fixed_1.50R':
            continue
        rdiff=path['low'][ix,choice]-path['low'][ix,BASE]
        add(rule,'R_sum_minus_fixed_1.50',summed(np.where(sel,rdiff,0)))
    return rows

def permute(year,group,ids,path,choice):
    # Exact mean over uniform random reassignments. Quantiles use seeded permutations.
    rng=np.random.default_rng(917)
    n=len(ids)
    reordered=rng.permuted(np.broadcast_to(choice,(20000,n)),axis=1)
    out=[]
    for mode in ['low','high']:
        payoff=path[mode][ids]
        actual=payoff[np.arange(n),choice].sum()
        expected=payoff[:,choice].sum()/n
        values=payoff[np.arange(n),reordered].sum(axis=1)
        lo,hi=np.quantile(values,[.025,.975])
        out.append(dict(year=year,group=group,scenario=mode,actual_R=actual,random_mean_R=expected,
                        difference_R=actual-expected,random_p025=lo,random_p975=hi,
                        random_at_least_as_high=np.mean(values>=actual-1e-9),draws=len(values)))
    return out

def verify_quotes(d,m,p):
    q=s.load('mt5_46.csv')
    z=d[p.RF2].reset_index(drop=True)
    assert q.case_id.tolist()==list(range(1,47))
    assert (q.status.eq('checked')&q.history_error.eq(0)&q.bars_attempted.eq(20)).all()
    assert q.entry_seconds.tolist()==z.entry.tolist() and q.entry_seconds.is_unique
    assert np.array_equal(q.side,z.sign) and q.ask.gt(q.bid).all()
    assert np.array_equal(q.quote_outcome,z.outcome)
    assert q.entry_ms.between(q.entry_seconds*1000,q.entry_seconds*1000+29999).all()
    assert (q.quote_trigger_ms>=q.entry_ms).all() and (q.quote_trigger_ms<(q.entry_seconds+18000)*1000).all()
    assert np.array_equal((q.quote_trigger_ms-q.entry_seconds*1000)//900000+1,z.exit_bar)
    hybrid=t.replay_bars(z,m,q)
    np.testing.assert_allclose(q.spread_R,(q.ask-q.bid)/hybrid['risk'],rtol=0,atol=5.1e-10)
    return q,hybrid

def main():
    OUT.mkdir(exist_ok=True)
    d,m,h=s.inputs()
    X=s.context(d,m,h)
    Z=t.augmented(d,m,X)
    path=t.replay_bars(d,m)
    np.testing.assert_array_equal(path['outcome'][:,BASE],d.outcome)
    np.testing.assert_array_equal(path['bar'][:,BASE],d.exit_bar)
    for mode in ['low','high']:
        np.testing.assert_allclose(path[mode][:,BASE],d['r_'+mode],atol=1e-11)
    old=s.load('previous_decisions.csv')
    reports={name:[] for name in ['filters','calibration','exits','move_forecast','shuffled_targets','month_bootstrap','hindsight_curve']}
    info={}
    for year in [2025,2026]:
        test=np.flatnonzero(d.year.eq(year))
        z=d.iloc[test].reset_index(drop=True)
        p,opt,grid=s.fit_year(d,X,year)
        old_y=old[old.year.eq(year)]
        assert np.array_equal(p.entry,old_y.entry)
        for model in ['RF2','logistic']:
            np.testing.assert_allclose(p[model+'_score'],old_y[model+'_score'],rtol=0,atol=1e-11)
        assert np.array_equal(p.RF2,old_y.RF2_fixed)
        assert np.array_equal(p.agreement,old_y.RF2_fixed & old_y.logistic_fixed)
        opt['specialist']=s.fit_rescue(d,X,p,year)
        choices,forecast,payoff,opt['targets']=t.predict(year,d,X,Z,path)
        assert opt['rf2_cut']==opt['targets']['rfcut']
        info[year]=opt
        f=p.RF2.to_numpy()
        if year==2026:
            q,hybrid=verify_quotes(z,m,p)
            z.loc[f,'outcome']=q.quote_outcome.to_numpy()
            assert np.array_equal(z.r_low[f],np.where(q.quote_outcome.eq('target'),1.5,-1))
        reports['calibration']+=grid
        reports['filters']+=compare_selection(p,z,year)
        for group in ['RF2','agreement','top_decile_exception','forest_policy','rescue_fixed','all_EMA']:
            select=p[group].to_numpy() if group!='all_EMA' else np.ones(len(p),bool)
            ids=test[select]
            reports['move_forecast'].append(dict(year=year,group=group,**t.skill(path,ids,forecast[select],opt['targets']['training_mean_clipped_MFE'])))
            reports['shuffled_targets']+=permute(year,group,ids,path,choices['move_scaled'][select])
            if group!='all_EMA':
                reports['month_bootstrap']+=resample(p,z,path,test,choices,year,group)
            for name,ch in choices.items():
                reports['exits'].append(dict(year=year,group=group,basis='bar_proxy',rule=name,**t.metrics(path,ids,ch[select])))
                if year==2026 and group!='all_EMA':
                    reports['exits'].append(dict(year=year,group=group,basis='entry_quote_then_bar_proxy',rule=name,
                                                  **t.metrics(hybrid,np.flatnonzero(select[f]),ch[select])))
        for model in ['RF2']+s.MODELS:
            scores=p[model+'_score'].to_numpy()[f]
            for cutoff in np.unique(scores)[::-1]:
                reports['hindsight_curve'].append(dict(year=year,model=model,retrospective_cutoff=cutoff,
                    **s.counts(z.outcome.to_numpy()[f],scores>=cutoff)))
        p['original_result']=z.outcome
        p['mfe_lower_R']=path['mfe_low'][test]
        p['mfe_upper_R']=path['mfe_high'][test]
        p['predicted_capped_mfe_R']=forecast
        p['stop_pips_proxy']=path['risk'][test]*1e4
        for rule in ['move_scaled','expected_payoff','prior_best_fixed']:
            ch=choices[rule]
            p[rule+'_tp_R']=LEVELS[ch]
            p[rule+'_result']=path['outcome'][test,ch]
            p[rule+'_R_low']=path['low'][test,ch]
            p[rule+'_R_high']=path['high'][test,ch]
        for j,level in enumerate(LEVELS):
            p[f'target_{level:.2f}_result']=path['outcome'][test,j]
            p[f'predicted_payoff_{level:.2f}']=payoff[:,j]
        p.to_csv(OUT/f'all_{year}.csv',index=False)
        if year==2026:
            w=p.loc[f].reset_index(drop=True)
            w.insert(0,'case_id',q.case_id)
            w['stop_pips_at_quote']=hybrid['risk']*1e4
            w['move_scaled_tp_pips_at_quote']=w.stop_pips_at_quote*w.move_scaled_tp_R
            w['original_quote_result']=q.quote_outcome
            cols=['case_id','broker_time','direction','agreement','forest_policy','top_decile_exception','prior_third_context',
                  'original_quote_result','predicted_capped_mfe_R','stop_pips_at_quote','move_scaled_tp_R',
                  'move_scaled_tp_pips_at_quote','move_scaled_result','move_scaled_R_low','move_scaled_R_high',
                  'expected_payoff_tp_R','expected_payoff_result','mfe_lower_R','mfe_upper_R'] + [f'target_{x:.2f}_result' for x in LEVELS]
            w[cols].round(9).to_csv(OUT/'cases_46.csv',index=False)
    for key,records in reports.items():
        result=pd.DataFrame(records)
        if key=='calibration':
            for col in ['chosen_for_model','chosen_policy']:
                result[col]=result[col].eq(True)
        result.to_csv(OUT/(key+'.csv'),index=False)
    (OUT/'policies.json').write_text(json.dumps(info,indent=2,allow_nan=False)+'\n')
    print('Completed both evaluation years. All 46 original labels equal the uploaded tick-summary labels.')
    print('The new target levels use simulated prices. See results/exits.csv.')
if __name__=='__main__':
    main()
