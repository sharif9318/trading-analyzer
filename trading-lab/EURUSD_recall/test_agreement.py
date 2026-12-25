"""Offline evidence checks and native tests of the generated indicator core."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import agreement_evidence as evidence
import build_agreement as model
from study import np, pd


class EvidenceTests(unittest.TestCase):
    def test_missing_skips_costs_and_concentration(self):
        frame = pd.DataFrame(dict(take=[True, True, False, True], month=['a','a','b','c'],
                                  original=['target','stop',None,'timeout'],
                                  risk_pips=[5., 10., None, 2.], fixedR=[1.5,-1.1,None,.3],
                                  scaledR=[2.,-1.1,None,.3]))
        result = evidence.card(frame, ['a','b','c'])
        self.assertEqual(result['recall'], [.5, 1.])
        self.assertAlmostEqual(result['precision'], 1/3)
        self.assertAlmostEqual(result['fixedR']['half_pip']['net_R'], .3)
        scaled = result['scaledR']['half_pip']
        self.assertAlmostEqual(scaled['net_R'], .8)
        self.assertAlmostEqual(scaled['max_dd_R'], 1.15)
        self.assertAlmostEqual(scaled['without_best_month_R'], .05)
        self.assertAlmostEqual(scaled['without_best_trade_R'], -1.1)
        self.assertEqual(scaled['active_months'], 2)
        frame.loc[2, 'take'] = True
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            evidence.card(frame, ['a','b','c'])


COMPILER = shutil.which('clang++') or shutil.which('c++')
SHIM = r'''
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
#include <iomanip>
#include <string>
#include <vector>
using namespace std;
struct MqlRates { long time; double open,high,low,close; long tick_volume; int spread; };
struct MqlTick { long time_msc; double bid,ask; };
bool MathIsValidNumber(double x) { return isfinite(x); }
double MathMin(double a, double b) { return min(a,b); }
double MathMax(double a, double b) { return max(a,b); }
double MathAbs(double x) { return abs(x); }
double MathLog(double x) { return log(x); }
double MathExp(double x) { return exp(x); }
template<size_t N> void ArraySort(double (&a)[N]) { sort(a,a+N); }
'''

SCAN = r'''
vector<MqlRates> load() {
    int n; cin >> n;
    vector<MqlRates> bars(n);
    for(auto &b:bars)
        cin >> b.time >> b.open >> b.high >> b.low >> b.close >> b.tick_volume >> b.spread;
    assert(cin.good());
    return bars;
}
int main() {
    long first, end; cin >> first >> end;
    auto m=load(),h=load();
    int j=0, veto=0, eligible=0, no_range=0;
    cout << setprecision(17);
    for (int i=3000; i<int(m.size()); ++i) {
        long t=m[i].time;
        if(t<first || t>=end || t%86400<33*900 || t%86400>68*900) continue;
        while(j<int(h.size()) && h[j].time+3600<=t) ++j;
        assert(j>=500);
        Setup s{};
        // Neither series includes any part of the forming bar.
        auto run=[&]() {return Scan(&m[i-3000],3000,&h[j-500],500,t,s);};
        int code=run();
        // One partial session has scan hours but no reference range.
        if(code<0) {
            long day=t-t%86400;
            for(int k=i-1;k>=0 && m[k].time>=day;k--)
                assert(m[k].time<day+3600 || m[k].time>=day+8*3600);
            ++no_range;
            continue;
        }
        if(code==2) ++veto;
        if(code!=3) continue;
        ++eligible;
        cout << t << ' ' << s.side << ' ' << s.boundary << ' ' << s.atr << ' '
             << s.rf << ' ' << s.lr << ' ' << s.selected << ' ' << s.move << ' ' << s.tp << '\n';
        m[i-2].time-=900;
        assert(run()==-1);
        m[i-2].time+=900;
        h[j-1].time+=3600;
        assert(run()==-1);
        h[j-1].time-=3600;
    }
    assert(no_range==36 && veto==79 && eligible==153);
}
'''

# Exercise the event handlers with a strict provider stub. The closed-bar
# model used by Evaluate is checked on the entire archived year above.
PROVIDER = r'''
// Avoid a collision with the host SDK's C signal() function.
#define signal observedSetup
using datetime = long;
using ulong = unsigned long;
const int INVALID_HANDLE=-1,PERIOD_M15=15,COPY_TICKS_INFO=1,TERMINAL_CONNECTED=1;
const string _Symbol="EURUSD";
long day=86400*20000L, start=day+9*3600, mark=start*1000;
MqlTick quote, first, later;
int error=0, queries=0;
bool connected=true,context=true,take=true;
enum Fault {none, partial, tied, wrong_count, bid_error, missed, late_stop};
Fault fault;
bool ContextOK(){ return context; }
bool IsStopped(){ return false; }
bool TerminalInfoInteger(int){ return connected; }
bool SymbolInfoTick(string name,MqlTick &tick){ tick=quote; return name==_Symbol; }
void ResetLastError(){error=0;}
int GetLastError(){return error;}
template<class T,size_t N> int ArraySize(T (&a)[N]) {return int(N);}
template<class T> void ZeroMemory(T& a){ a=T{}; }
void Show(string,string,string){}
string TimeToString(long,int){ return ""; }
const int TIME_DATE=1,TIME_MINUTES=2;
template<class... Args> string StringFormat(string,Args...){ return ""; }
vector<string> events;
int CopyRates(string name,int period,long from,long to,MqlRates *bars){
    assert(name==_Symbol && period==15 && from==start && to==start+17999);
    for(int i=0;i<20;i++){
        bars[i]={start+i*900,2.,2.,2.,2.,300,5};
    }
    if(fault==bid_error) bars[19].high=3;
    return 20;
}
int CopyTicksRange(string name,MqlTick *ticks,int flags,unsigned long from,unsigned long to){
    assert(name==_Symbol && flags==1 && to==from+899999);
    int i=int((from-mark)/900000);
    assert(from==mark+i*900000 && i>=0 && i<20);
    ++queries;
    long t=long(from);
    ticks[0]={t+10,2.,2.01}; ticks[1]={t+15,2.,2.01}; ticks[2]={t+25,2.,2.01};
    if(i==0 && fault==missed) ticks[2].ask+=.001;
    // Short entry 2.00, stop 2.10. Test stop overshoot via ask alone.
    if(i==0 && fault==late_stop) ticks[2].ask=2.12;
    if(i==19) {
        if(fault==partial) error=4401;
        if(fault==tied) ticks[2]=ticks[1];
        if(fault==wrong_count) return 2;
    }
    return 3;
}
'''

CALLBACKS = r'''
bool Log(string kind,string note=""){
    events.push_back(kind);
    // Simulate another price reaching the terminal as the decision is flushed.
    if(kind=="DECISION"){assert(stage==1);quote.time_msc=mark+15;}
    if(kind=="ENTRY") assert(stage==2 && committed==mark+15);
    return true;
}
int Evaluate(long t){
    assert(t==start);
    signal={-1,2.10,.08,.4,.5,1.,2.25,take};
    return 3;
}
'''

EXERCISE = r'''
void setup(Fault issue=none) {
    fault=issue;
    queries=0; committed=0; lastBar=0; stage=0;
    picks=hits=completed=poolHits=unresolved=0;
    fixedNet=scaledNet=0;
    disabled=false; connected=context=take=true;
    events.clear();
    quote={mark-900000,2.,2.01}; Update();
    assert(events==vector<string>{"START"});
}
void entered() {
    quote={mark+10,2.,2.01}; Update();
    assert(events.back()=="DECISION" && stage==1);
    Update(); assert(stage==1 && events.size()==2);
    quote={mark+25,2.,fault==late_stop ? 2.12 : 2.01}; Update();
    assert(events.back()=="ENTRY" && stage==2);
    quote.time_msc=mark+17999999; Update(); assert(queries==0);
    quote.time_msc=mark+18000000; Update();
}
int main() {
    assert(Later(start,mark,mark+100,mark+29999));
    for (long t : {mark+90,mark+100,mark+30000}) assert(!Later(start,mark,mark+100,t));
    setup(); entered();
    assert(events.back()=="CHECKED" && completed==1 && picks==1 && queries==20);
    assert(abs(fixedNet+.10+.00005/.10)<1e-10 && fixedNet==scaledNet);
    setup(); take=false; entered();
    assert(completed==1 && picks==0 && fixedNet==0 && scaledNet==0);
    setup(late_stop); entered(); assert(abs(fixedNet+1.20+.00005/.10)<1e-10);
    for (Fault f : {partial,tied,wrong_count,bid_error,missed}) {
        setup(f); entered(); assert(events.back()=="UNKNOWN" && unresolved==1 && completed==0);
    }
    setup(); quote.time_msc=mark+10; Update(); quote.time_msc=mark+30000; Update();
    assert(events.back()=="UNKNOWN" && queries==0);
    setup(); quote.time_msc=mark+10; Update(); connected=false; Update();
    assert(events.back()=="UNKNOWN" && stage==0);
    setup(); quote.time_msc=mark+10; Update(); context=false; Update();
    assert(events.back()=="UNKNOWN" && disabled);
    setup(); lastBar=0; quote.time_msc=mark+10; Update();
    assert(events.back()=="START" && stage==0);
    // The first position is an observed long. The later price must never
    // receive credit for a target reached before its own timestamp.
    Setup s={1,1.91,.08,.3,.5,1.,2.25,true};
    MqlTick ticks[]={{mark+10,2.,2.01},{mark+15,2.40,2.41},{mark+25,2.,2.01},
                     {mark+100,2.16,2.17},{mark+180,1.89,1.90}};
    Window w{};
    MqlRates b={start,2.,2.40,1.89,1.89,5,5};
    assert(Include(s,ticks[0],ticks[2],b,mark,ticks,5,w));
    assert(Pay(w,1.5)==1.5 && abs(Pay(w,s.tp)+1.2)<1e-9);
    assert(w.stop==mark+180 && w.observed && w.entered);
    for (long t : {mark+100,mark+99,mark+900000}){
        w={}; ticks[4].time_msc=t;
        assert(!Include(s,ticks[0],ticks[2],b,mark,ticks,5,w));
    }
}
'''


def execute(code, data=''):
    with tempfile.TemporaryDirectory() as folder:
        exe = Path(folder)/'replay'
        build = subprocess.run([COMPILER, '-std=c++17', '-O1', '-x', 'c++', '-', '-o', str(exe)],
                               input=SHIM+code, text=True, cwd=folder, capture_output=True, timeout=60)
        if build.returncode:
            raise AssertionError('C++ core failed to compile. '+build.stderr[:300])
        result = subprocess.run([str(exe)], input=data, text=True, cwd=folder,
                                capture_output=True, timeout=60)
        if result.returncode:
            raise AssertionError('Core test failed. '+result.stderr[:180])
        return result.stdout


def bars(frame):
    columns = ['time','open','high','low','close','tick_volume','spread_points']
    table = frame[columns].copy()
    table['time'] = table.time.dt.as_unit('s').astype('int64')
    return str(len(frame))+'\n'+table.to_csv(header=False, index=False, sep=' ')


@unittest.skipUnless(COMPILER, 'Requires clang++ or c++')
class IndicatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = model.build().decode('ascii')
        cls.core = cls.source.split('// BEGIN CORE')[1].split('// END CORE')[0]
        cls.core = cls.core.replace('const MqlRates &m[]','const MqlRates *m').replace(
            'const MqlRates &h[]','const MqlRates *h').replace(
            'const MqlRates &bars[]','const MqlRates *bars').replace(
            'const MqlRates &b[]','const MqlRates *b').replace(
            'const MqlTick &ticks[]','const MqlTick *ticks').replace('const double &x[]','const double *x')

    def test_frozen_2026_from_closed_bars(self):
        signals, m, h = model.s.inputs()
        start = int(pd.Timestamp('2026-01-01').value//10**9)
        end = int(pd.Timestamp('2026-12-01').value//10**9)
        output = execute(self.core+SCAN, f'{start} {end}\n'+bars(m)+bars(h))
        got = np.fromstring(output, sep=' ').reshape((-1, 9))
        ref = model.archive(2026)
        d = signals.loc[signals.year == 2026]
        self.assertEqual(got.shape, (153,9))
        # Never include private quotes, identifiers or fitted weights in failures.
        expected = [ref.entry, d.sign, d.boundary, d.atr14, ref.RF2_score,
                    ref.logistic_score, ref.agreement, ref.predicted_capped_mfe_R,
                    ref.move_scaled_tp_R]
        for j, v in enumerate(expected):
            tolerance = 1e-11 if j in (3,4,5,7) else 0
            self.assertTrue(np.allclose(got[:, j], v, rtol=0, atol=tolerance),
                            f'Mismatch at column {j}')

    def test_decision_before_price_and_checked_window(self):
        text = self.source
        state = text[text.index('int journal='):text.index('bool ContextOK()')]
        verify = text[text.index('void Unknown('):text.index('int Evaluate(')]
        verify = verify.replace('MqlRates m[];', 'MqlRates m[20];').replace(
            'MqlTick ticks[];', 'MqlTick ticks[3];')
        pump = text[text.index('void Decide('):text.index('int OnInit()')]
        execute(self.core+PROVIDER+state+CALLBACKS+verify+pump+EXERCISE)

    def test_demo_only_and_nontrading(self):
        for token in ('ACCOUNT_TRADE_MODE_DEMO','CHART_EXPERT_NAME','PERIOD_M15',
                      'XMGlobal-MT5 5','SYMBOL_CHART_MODE_BID','FileFlush(journal)',
                      'FILE_READ|FILE_WRITE','FileIsExist(file)'):
            self.assertIn(token, self.source)
        self.assertNotRegex(self.source, r'OrderSend|CTrade|WebRequest|#include|#import|ACCOUNT_LOGIN')


if __name__ == '__main__':
    unittest.main()
