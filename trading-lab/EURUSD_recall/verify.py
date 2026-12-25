"""Independent checks of the price replay, data cutoffs and the MT5 script inputs."""
import re
import study as s
import targets as t
from study import np,pd,OUT

def reference(bars,side,entry,risk,tp):
    # Price-level arithmetic, open before intrabar extremes.
    target=entry+side*risk*tp
    stop=entry-side*risk
    eps=risk*1e-10
    for i,row in enumerate(bars,1):
        offset=row.spread if side<0 else 0.
        o=row.open+offset
        a=row.low+offset if side>0 else row.high+offset
        f=row.high+offset if side>0 else row.low+offset
        if side*(o-stop)<=eps:
            return 'stop',i,min(-1.,side*(o-entry)/risk)
        if side*(o-target)>=-eps:
            return 'target',i,tp
        win=side*(f-target)>=-eps
        lose=side*(a-stop)<=eps
        if win and lose:
            return 'ambiguous',i,-1.
        if lose:
            return 'stop',i,-1.
        if win:
            return 'target',i,tp
    return 'timeout',20,side*(bars[-1].close+offset-entry)/risk

def main():
    d,m,h=s.inputs()
    path=t.replay_bars(d,m)
    bars=list(m.itertuples())
    for j,z in enumerate(d.itertuples()):
        for k,tp in enumerate(t.LEVELS):
            name,bar,lo=reference(bars[z.i:z.i+20],z.sign,z.entry_proxy,z.initial_risk,tp)
            assert name==path['outcome'][j,k] and bar==path['bar'][j,k]
            assert abs(path['low'][j,k]-lo)<1e-9
            assert abs(path['high'][j,k]-(tp if name=='ambiguous' else lo))<1e-9
    print('Verified 610 x 8 candle replays with independent price-level calculations.')
    X=s.context(d,m,h)
    Z=t.augmented(d,m,X)
    # Exclude entry and future bars entirely for a sample across all years.
    for n in [0,148,305,458,536,609]:
        one=d.iloc[[n]].reset_index(drop=True)
        trim_m=m.iloc[:int(one.i.iat[0])]
        trim_h=h.iloc[:int(one.j.iat[0])+1]
        causal=t.augmented(one,trim_m,s.context(one,trim_m,trim_h))
        np.testing.assert_allclose(Z.iloc[[n]],causal,rtol=0,atol=1e-13)
    # Replace evaluation labels and future path results. Frozen decisions must match.
    ev=d.year.eq(2026).to_numpy()
    fake=d.copy()
    fake.loc[ev,'outcome']='target'
    fake.loc[ev,'exit_bar']=20
    fake_path={k:v.copy() for k,v in path.items()}
    for col in ['mfe_low','mfe_high','low','high']:
        fake_path[col][ev]=123
    snap,params,_=s.fit_year(fake,X,2026)
    s.fit_rescue(fake,X,snap,2026)
    alt,pred,_,_=t.predict(2026,fake,X,Z,fake_path)
    saved=pd.read_csv(OUT/'all_2026.csv',float_precision='round_trip')
    for k in snap.select_dtypes(include=bool):
        assert np.array_equal(saved[k],snap[k])
    np.testing.assert_allclose(pred,saved.predicted_capped_mfe_R,atol=1e-12,rtol=0)
    for key in ['move_scaled','expected_payoff','prior_best_fixed']:
        np.testing.assert_array_equal(t.LEVELS[alt[key]],saved[key+'_tp_R'])
    print('Checked timestamp truncation and invariance to changed 2026 outcomes.')
    q=s.load('mt5_46.csv')
    w=pd.read_csv(OUT/'cases_46.csv')
    assert np.array_equal(w.original_quote_result,q.quote_outcome)
    assert np.array_equal(w.move_scaled_result,q.quote_outcome)
    assert w.agreement.sum()==11 and w.top_decile_exception.sum()==29
    assert w.move_scaled_R_low.sum()==-6.25
    assert w[w.agreement].move_scaled_R_low.sum()==3.5
    assert w[w.top_decile_exception].move_scaled_R_low.sum()==3.
    assert w.original_quote_result.eq('target').sum()==14
    src=(s.ROOT/'CheckEURUSDTargets46.mq5').read_text()
    def values(name):
        return np.fromstring(re.search(r'\b'+name+r'\[\d+\]=\{([^}]+)\}',src).group(1),sep=',')
    for name,col in [('EntryTime',q.entry_seconds),('Side',q.side),('MoveTP',w.move_scaled_tp_R),
                     ('PayoffTP',w.expected_payoff_tp_R),('StrictBoth',w.agreement),('Expanded',w.top_decile_exception)]:
        np.testing.assert_array_equal(values(name),col)
    orig=d.set_index('entry').loc[q.entry_seconds]
    np.testing.assert_allclose(values('Boundary'),orig.boundary,rtol=0,atol=1e-14)
    np.testing.assert_allclose(values('AtrAtSignal'),orig.atr14,rtol=0,atol=1e-14)
    rows=orig.i.to_numpy()[:,None]+np.arange(20)
    expected=np.rint(m[['open','high','low','close']].to_numpy()[rows]*1e5).ravel()
    np.testing.assert_array_equal(values('ExpectedOHLC'),expected)
    assert all(x not in src for x in ['OrderSend','WebRequest','CTrade','#import','FileDelete'])
    print('Checked 46 decisions and 920 bar identities in the quote reader. MetaEditor compilation is separate.')
if __name__=='__main__':
    main()
