"""Offline EURUSD EMA breakout comparison. Run with Python 3.12. See design.md."""
from pathlib import Path
import os, hashlib, json
for k in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"):
    os.environ[k]="1"
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

ROOT=Path(__file__).resolve().parent
INP=ROOT/"inputs"
OUT=ROOT/"results"
FEATURES=['est_fraction','breakout','h1_distance','close_pos','eff4','slot_log_atr']
MODELS=['logistic','blend','context_logistic','context_forest','two_stage']

def load(name):
    return pd.read_csv(INP/name,float_precision='round_trip')

def inputs():
    for line in (ROOT/'hashes.txt').read_text().splitlines():
        expected,name=line.split()
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Source data changed in '+name)
    d=load('signal_audit.csv')
    assert d.entry.is_unique and d.entry.is_monotonic_increasing and d.known_by.gt(d.entry).all()
    m,h=[load('EURUSD_'+key+'_bars.csv') for key in ['M15','H1']]
    for b in (m,h):
        assert b.server.eq('XMGlobal-MT5 5').all() and b.point.eq(.00001).all()
        b['time']=pd.to_datetime(b.time)
        assert b.time.is_monotonic_increasing and b.time.is_unique
        b['spread']=b.point*b.spread_points
    et=pd.to_datetime(d.entry,unit='s')
    d['i']=pd.Index(m.time).get_indexer(et)
    d['j']=pd.Index(h.time).get_indexer(et.dt.floor('h')-pd.Timedelta(hours=1))
    d['year']=et.dt.year
    d['sign']=np.where(d.direction.eq('long'),1,-1)
    for idx,b,field in [('i',m,'last_input_m15'),('j',h,'last_input_h1')]:
        k=d[idx].to_numpy()-int(idx=='i')
        assert (k>=499).all()
        assert np.array_equal(b.time.to_numpy()[k],pd.to_datetime(d[field]).to_numpy())
    assert d.outcome.isin(['target','stop','timeout','ambiguous']).all()
    assert np.all(np.diff(m.time.to_numpy()[d.i.to_numpy()[:,None]+np.arange(-32,20)],axis=1)==np.timedelta64(15,'m'))
    return d,m,h

def precompute(m):
    # ATR differences from the archived 500-bar initialization are negligible after warmup.
    prev=m.close.shift(1).fillna(m.open)
    tr=np.maximum(m.high,prev)-np.minimum(m.low,prev)
    a=np.empty(len(m))
    a[0]=tr.iloc[0]
    for j,v in enumerate(tr.to_numpy()[1:],1):
        a[j]=a[j-1]+(v-a[j-1])/14
    slot=m.time.dt.hour*4+m.time.dt.minute//15
    ref=pd.Series(a).groupby(slot).transform(lambda x:x.shift().rolling(20,min_periods=20).median())
    return a,ref.to_numpy()

def predictors(d,m,atr_slots):
    # No outcome, entry spread or future high/low is used in this function.
    a,ref=atr_slots
    p=d.i.to_numpy()-1
    c=m.close.to_numpy()
    h=m.high.to_numpy()
    l=m.low.to_numpy()
    spr=m.spread.to_numpy()
    sign=d.sign.to_numpy()
    bound=d.boundary.to_numpy()
    atr=d.atr14.to_numpy()
    np.testing.assert_allclose(a[p],atr,rtol=1e-9,atol=1e-14)
    np.testing.assert_allclose(sign*(c[p]-bound)/atr,d.breakout,rtol=1e-9,atol=1e-11)
    prefill=c[p]+(sign>0)*spr[p]
    est_risk=np.maximum(sign*(prefill-bound),.75*atr)
    width=h[p]-l[p]
    pos=np.divide(np.where(sign>0,c[p]-l[p],h[p]-c[p]),width,
                  out=np.full(len(p),.5),where=width>0)
    track=c[p[:,None]+np.arange(-4,1)]
    eff=sign*(c[p]-c[p-4])/np.maximum(1.e-10,np.abs(np.diff(track,axis=1)).sum(axis=1))
    out=pd.DataFrame({'est_fraction':spr[p]/est_risk,'breakout':d.breakout.to_numpy(),
        'h1_distance':d.h1_distance.to_numpy(),'close_pos':pos,'eff4':eff,
        'slot_log_atr':np.log(atr/ref[p])})
    assert np.isfinite(out.to_numpy()).all()
    return out


def context(d,m,h):
    # Inputs end at p for M15 and j for H1. No entry quote or future outcome is used.
    a,ref=precompute(m)
    X=predictors(d,m,(a,ref))
    p=d.i.to_numpy()-1
    j=d.j.to_numpy()
    side=d.sign.to_numpy()
    o,hi,lo,c,v=[m[k].to_numpy() for k in ['open','high','low','close','tick_volume']]
    slot=m.time.dt.hour*4+m.time.dt.minute//15
    normal_vol=m.tick_volume.groupby(slot).transform(lambda s:s.shift(1).rolling(20).median()).to_numpy()
    X['same_slot_ticks']=np.log((v[p]+1)/(normal_vol[p]+1))
    X['side']=side
    X['hour_from_8']=(d.entry.to_numpy()%86400)/3600 - 8
    X['signed_body']=side*(c[p]-o[p])/a[p]
    X['range_6']=(hi[p[:,None]+np.arange(-5,1)].max(1)-lo[p[:,None]+np.arange(-5,1)].min(1))/a[p]
    X['atr_relative']=np.log(a[p]/a[p-12])
    window=h.close.to_numpy()[j[:,None]+np.arange(-499,1)]
    ema=window[:,:50].mean(axis=1)
    for i in range(50,500):
        if i==492:
            previous=ema.copy()
        ema+=(window[:,i]-ema)*(2/51)
    X['ema_slope_8h']=side*(ema-previous)/a[p]
    assert np.isfinite(X.to_numpy()).all()
    return X

def score_models(X,train,labels,cal):
    # 'labels' contains only known, unambiguous training outcomes.
    y=labels.outcome.eq('target').to_numpy().astype(int)
    early=labels.outcome.eq('stop').to_numpy() & labels.exit_bar.eq(1).to_numpy()
    def lr():
        return make_pipeline(StandardScaler(), LogisticRegression(C=.1,max_iter=1000))
    def score(model,features,targets,eligible=None):
        z=features.to_numpy()
        ids=train if eligible is None else train[eligible]
        t=targets if eligible is None else targets[eligible]
        return model.fit(z[ids],t).predict_proba(z)[:,1]
    forest=RandomForestClassifier(n_estimators=300,random_state=42,max_depth=2,
                                 min_samples_leaf=8,max_features=1,n_jobs=1)
    extra=RandomForestClassifier(n_estimators=300,random_state=42,max_depth=3,
                                min_samples_leaf=12,max_features='sqrt',n_jobs=1)
    scores={}
    scores['RF2']=score(forest,X[['breakout','h1_distance']],y)
    scores['logistic']=score(lr(),X[FEATURES],y)
    def percentile(a):
        ref=np.sort(a[cal])
        return (np.searchsorted(ref,a,'left')+np.searchsorted(ref,a,'right'))/(2*len(ref))
    scores['blend']=.5*(percentile(scores['RF2'])+percentile(scores['logistic']))
    scores['context_logistic']=score(lr(),X,y)
    scores['context_forest']=score(extra,X,y)
    scores['two_stage']=score(lr(),X,(~early).astype(int))*score(lr(),X,y,~early)
    return scores

def threshold(score,ids,share):
    if share==1:
        return -1.0  # All possible probabilities and ranks
    return float(np.sort(score[ids])[-int(np.ceil(share*len(ids)-1e-10))])

def counts(labels,sel):
    """Precision/recall bounds allow each ambiguous signal to be a hit or a miss."""
    n=int(sel.sum())
    t=labels=='target'
    a=labels=='ambiguous'
    w=int((t&sel).sum())
    amb=int((a&sel).sum())
    other_amb=int((a&~sel).sum())
    def ratio(x,y):
        return float(x/y) if y else None
    return dict(selected=n,targets=w,stops=int(((labels=='stop')&sel).sum()),
                ambiguous=amb,timeouts=int(((labels=='timeout')&sel).sum()),
                precision_low=ratio(w,n),precision_high=ratio(w+amb,n),
                recall_low=ratio(w,t.sum()+other_amb),recall_high=ratio(w+amb,t.sum()+amb))

def design(scores,cal,cal_outcome,year):
    # Neither the evaluation labels nor its distribution of scores set any cutoff.
    rfcut=threshold(scores['RF2'],cal,1/3)
    lcut=threshold(scores['logistic'],cal,1/3)
    rf=scores['RF2']>=rfcut
    lr=scores['logistic']>=lcut
    med=threshold(scores['logistic'],cal,.5)
    top=threshold(scores['RF2'],cal,.1)
    picks={'RF2':rf,'agreement':rf&lr,'median_logistic':rf&(scores['logistic']>=med),
           'top_decile_exception':rf&(lr|(scores['RF2']>=top))}
    third=threshold(scores['context_forest'],cal[rf[cal]],1/3)
    picks['prior_third_context']=rf & (scores['context_forest']>=third)
    rows=[]
    params=dict(context_forest_upper_third=third,rf2_cut=rfcut,logistic_cut=lcut,logistic_median=med,rf2_top_decile=top)
    for key in ['forest','ema']:
        pool=rf[cal] if key=='forest' else np.ones(len(cal),dtype=bool)
        base=cal[pool]
        target_floor=.60 if key=='forest' else .25
        best=[]
        shares=[.3,.4,.5,.6,.7,.8,.9,1.] if key=='forest' else [.1,.15,.2,.25,.3,.4,.5,.6,.7,.8,.9,1.]
        def priority(r):
            return (r['precision_low'],r['recall_low'])
        for name in (MODELS if key=='forest' else MODELS[1:]):
            v=scores[name]
            options=[]
            for share in shares:
                cut=threshold(v,base,share)
                s=counts(cal_outcome[pool],v[base]>=cut)
                r=dict(evaluation_year=year,universe=key,model=name,share=share,threshold=cut,
                       **s,meets_floor=s['recall_low']>=target_floor)
                rows.append(r)
                if r['meets_floor']:
                    options.append(r)
            winner=max(options,key=priority)
            best.append(winner)
            winner['chosen_for_model']=True
            picks[key+'_'+name]=(v>=winner['threshold'])&(rf if key=='forest' else True)
        chosen=max(best,key=priority)
        chosen['chosen_policy']=True
        params[key]=chosen
        picks[key+'_policy']=picks[key+'_'+chosen['model']]
    return picks,params,rows

def fit_year(d,X,year):
    cstart=int(pd.Timestamp(str(year-1)+'-01-01',tz='UTC').timestamp())
    estart=int(pd.Timestamp(str(year)+'-01-01',tz='UTC').timestamp())
    train=np.flatnonzero((d.year<year-1)&(d.known_by<cstart)&d.outcome.isin(['target','stop','timeout']))
    cal=np.flatnonzero((d.year==year-1)&(d.known_by<estart))
    ev=np.flatnonzero(d.year==year)
    assert d.known_by.iloc[train].max()<d.entry.iloc[cal].min()
    assert d.known_by.iloc[cal].max()<d.entry.iloc[ev].min()
    scores=score_models(X,train,d.iloc[train][['outcome','exit_bar']],cal)
    picks,opt,search=design(scores,cal,d.outcome.to_numpy()[cal],year)
    opt.update(n_train=len(train),n_cal=len(cal),n_test=len(ev))
    snapshot=d.iloc[ev][['entry','broker_time','month','direction','last_input_m15','last_input_h1']].reset_index(drop=True)
    for k,v in scores.items():
        snapshot[k+'_score']=v[ev]
    for k,v in picks.items():
        snapshot[k]=v[ev]
    return snapshot,opt,search

def fit_rescue(d,X,evaluation,year):
    hist=[]
    for cy in range(2024,year):
        boundary=int(pd.Timestamp(str(cy)+'-01-01',tz='UTC').timestamp())
        train=np.flatnonzero((d.year<cy)&(d.known_by<boundary)&d.outcome.ne('ambiguous'))
        cal=np.flatnonzero(d.year==cy)
        sc=score_models(X,train,d.iloc[train],cal)
        rf=sc['RF2'][cal]>=threshold(sc['RF2'],cal,1/3)
        lr=sc['logistic'][cal]>=threshold(sc['logistic'],cal,1/3)
        hist.extend(cal[rf&~lr])
    hist=np.asarray(hist)
    assert np.all(np.diff(hist)>0)
    assert d.known_by.iloc[hist].max()<evaluation.entry.min()
    train=hist[d.outcome.iloc[hist].to_numpy()!='ambiguous']
    cols=['ema_slope_8h','same_slot_ticks','signed_body','range_6']
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=1000))
    model.fit(X.iloc[train][cols],d.outcome.iloc[train].eq('target').astype(int))
    past=model.predict_proba(X.iloc[train][cols])[:,1].tolist()
    fixed=threshold(np.asarray(past),np.arange(len(past)),1/3)
    v=model.predict_proba(X.loc[d.year==year,cols])[:,1]
    cutoff=[]
    cand=(evaluation.RF2 & ~evaluation.agreement).to_numpy()
    for s,add in zip(v,cand):
        rolling=np.array(past[-25:])
        cutoff.append(threshold(rolling,np.arange(len(rolling)),1/3))
        if add:
            past.append(s)
    evaluation['specialist_score']=np.where(cand,v,np.nan)
    evaluation['rolling_cutoff']=np.where(cand,cutoff,np.nan)
    evaluation['rescue_fixed']=evaluation.agreement|(cand & (v>=fixed))
    evaluation['rescue_rolling']=evaluation.agreement|(cand & (v>=cutoff))
    return dict(training=len(train),hits=int(d.outcome.iloc[train].eq('target').sum()),threshold=fixed,
                features=cols,slopes_per_training_sd=model[-1].coef_[0].tolist())
