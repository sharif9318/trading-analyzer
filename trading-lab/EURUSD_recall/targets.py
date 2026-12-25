"""Fixed entries with variable take-profit levels. All times are broker labels."""
from study import np,pd,threshold,score_models
from sklearn.ensemble import RandomForestRegressor
from scipy.stats import spearmanr
LEVELS=np.arange(.75,2.51,.25)
BASE=int(np.flatnonzero(LEVELS==1.5)[0])
EPS=1e-10

def replay_bars(d,m,actual=None):
    s=d.sign.to_numpy()
    ix=d.i.to_numpy()[:,None]+np.arange(20)
    o,h,l,c,spr=[m[k].to_numpy()[ix] for k in ('open','high','low','close','spread')]
    entry=o[:,0]+(s>0)*spr[:,0]
    if actual is not None:
        assert np.array_equal(d.entry,actual.entry_seconds)
        assert np.array_equal(s,actual.side)
        np.testing.assert_allclose(o[:,0],actual.bid,rtol=0,atol=1e-12)
        entry=np.where(s>0,actual.ask,actual.bid)
    risk=np.maximum(.75*d.atr14.to_numpy(),s*(entry-d.boundary.to_numpy()))
    ex=spr*(s<0)[:,None]
    def normalize(price):
        return s[:,None]*(price+ex-entry[:,None])/risk[:,None]
    first=normalize(o)
    best=normalize(np.where((s>0)[:,None],h,l))
    worst=normalize(np.where((s>0)[:,None],l,h))
    if actual is not None:
        first[:,0]=(actual.bid-actual.ask).to_numpy()/risk
        best[:,0]=np.maximum(best[:,0],first[:,0])
        worst[:,0]=np.minimum(worst[:,0],first[:,0])
    timeout_mark=normalize(c)[:,-1]
    assert np.all(best+EPS>=first) and np.all(first+EPS>=worst)
    return paths(first,best,worst,timeout_mark,risk)

def paths(first,best,worst,timeout_mark,risk):
    n,bars=first.shape
    bar=np.arange(bars)[None,:]
    stop=(worst<=-1+EPS)
    k=np.where(stop.any(axis=1),stop.argmax(axis=1),bars)[:,None]
    peak_low=np.where(bar<k,best,np.where(bar==k,first,0))
    peak_high=np.where((bar<k)|((bar==k)&(first>-1+EPS)),best,0)
    lower=np.maximum(peak_low.max(axis=1),0)
    upper=np.maximum(peak_high.max(axis=1),0)
    assert np.all(upper+EPS>=lower)
    ans=dict(mfe_low=lower,mfe_high=upper,risk=risk)
    touch=(best[:,:,None]>=LEVELS[None,None,:]-EPS)
    hit=touch|stop[:,:,None]
    expired=~hit.any(axis=1)
    slot=np.where(expired,bars-1,hit.argmax(axis=1))
    rows=np.arange(n)[:,None]
    op=first[rows,slot]
    both=stop[rows,slot]&touch[rows,slot,np.arange(len(LEVELS))]
    amb=both&(op>-1+EPS)&(op<LEVELS-EPS)
    target=touch[rows,slot,np.arange(len(LEVELS))]&(~stop[rows,slot]|(op>=LEVELS-EPS))
    lo=np.where(expired,timeout_mark[:,None],np.where(target,LEVELS,np.minimum(-1,op)))
    hi=np.where(amb,LEVELS,lo)
    np.testing.assert_array_equal(target,lower[:,None]>=LEVELS-EPS)
    np.testing.assert_array_equal(target|amb,upper[:,None]>=LEVELS-EPS)
    result=np.select([expired,amb,target],['timeout','ambiguous','target'],default='stop')
    ans.update(outcome=result,low=lo,high=hi,bar=slot+1)
    return ans

def augmented(d,m,X):
    p=d.i.to_numpy()-1
    direction=d.sign.to_numpy()
    atr=d.atr14.to_numpy()
    estimated_open=m.close.to_numpy()[p]+(direction>0)*m.spread.to_numpy()[p]
    forecast_stop=np.maximum(.75*atr,direction*(estimated_open-d.boundary.to_numpy()))
    return X.assign(atr_to_risk=atr/forecast_stop)

def predict(year,d,X,Z,path):
    cal_start=int(pd.Timestamp(str(year-1)+'-01-01',tz='UTC').timestamp())
    ev_start=int(pd.Timestamp(str(year)+'-01-01',tz='UTC').timestamp())
    ready=d.entry+20*900
    tr=np.flatnonzero((d.year<year-1)&(ready<cal_start))
    ca=np.flatnonzero((d.year==year-1)&(ready<ev_start))
    ev=np.flatnonzero(d.year==year)
    assert ready.iloc[tr].max()<d.entry.iloc[ca].min() and ready.iloc[ca].max()<d.entry.iloc[ev].min()
    def forest():
        return RandomForestRegressor(n_estimators=300,max_depth=3,min_samples_leaf=12,
                                     max_features='sqrt',random_state=42,n_jobs=1)
    # Lower/upper labels for ambiguity never enter the predictor matrix.
    mfe=np.minimum(path['mfe_low'][tr],4)
    reg=forest().fit(Z.iloc[tr],mfe)
    predicted=reg.predict(Z.iloc[ev])
    reference=float(np.median(reg.predict(Z.iloc[ca])))
    assert reference>0
    scaled=1.5*predicted/reference
    dynamic=np.abs(scaled[:,None]-LEVELS).argmin(axis=1)
    u=forest().fit(Z.iloc[tr],path['low'][tr,:])
    payoff=u.predict(Z.iloc[ev])
    utility=payoff.argmax(axis=1)
    # Same model and previous-year cutoffs as used to produce the original RF picks.
    base_train=tr[d.outcome.iloc[tr].ne('ambiguous').to_numpy()]
    scores=score_models(X,base_train,d.iloc[base_train],ca)['RF2']
    rfcut=threshold(scores,ca,1/3)
    ref=ca[scores[ca]>=rfcut]
    fixed=int(path['low'][ref,:].sum(axis=0).argmax())
    choices={f'fixed_{v:.2f}R':np.full(len(ev),j) for j,v in enumerate(LEVELS)}
    choices['prior_best_fixed']=np.full(len(ev),fixed)
    choices['move_scaled']=dynamic
    choices['expected_payoff']=utility
    info=dict(n_train=len(tr),n_reference=len(ca),n_reference_forest=len(ref),n_test=len(ev),
              median_prediction_R=reference,prior_best_fixed_R=float(LEVELS[fixed]),rfcut=rfcut,
              training_mean_clipped_MFE=float(mfe.mean()))
    return choices,predicted,payoff,info

def metrics(path,ids,choice):
    rows=(ids,choice)
    low,high=path['low'][rows],path['high'][rows]
    res=path['outcome'][rows]
    report=dict(n=len(res),targets=int((res=='target').sum()),stops=int((res=='stop').sum()),
                timeouts=int((res=='timeout').sum()),ambiguous=int((res=='ambiguous').sum()),
                hit_low=np.mean(res=='target'),hit_high=np.mean(np.isin(res,['target','ambiguous'])),
                mean_target_R=LEVELS[choice].mean(),R_low=low.sum(),R_high=high.sum(),
                extra_005R_low=low.sum()-.05*len(ids),extra_005R_high=high.sum()-.05*len(ids))
    return report

def skill(path,ids,pred,training_mean):
    low=path['mfe_low'][ids].clip(max=4.)
    high=path['mfe_high'][ids].clip(max=4.)
    return dict(n=len(ids),predicted_mean=pred.mean(),observed_lower_mean=low.mean(),
                observed_upper_mean=high.mean(),rank_corr_low=spearmanr(pred,low).statistic,
                rank_corr_high=spearmanr(pred,high).statistic,
                model_RMSE_low=np.mean((pred-low)**2)**.5,
                training_average_RMSE_low=np.mean((training_mean-low)**2)**.5)
