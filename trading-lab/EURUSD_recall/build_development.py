"""Build the private 2024–25 EURUSD reader from verified local files. No model inputs."""
from dataclasses import dataclass
import hashlib
import re

from build_skipped import HASHES, ROOT, TEMPLATE, label, read, require, verify


NAME = 'EURUSDDevelopment310'
DEST = ROOT / ('Check'+NAME+'.mq5')
SERVER = 'XMGlobal-MT5 5'
HEADER = ('case_id,entry_seconds,side,status,bars_attempted,history_error,ticks_seen,'
          'bid,ask,entry_ms,risk_pips,before_stop_mfe_R,stop_ms,stop_or_final_R,'
          'baseline_result,baseline_trigger_ms,target_R,symbol,server,study')


@dataclass(frozen=True)
class Case:
    entry: int
    side: int
    boundary: float
    atr: float
    ohlc: tuple
    spread_points: int
    initial_risk: float
    candle: str


def pinned(file):
    require(hashlib.sha256((ROOT/file).read_bytes()).hexdigest() == HASHES[file],
            'Frozen research input changed')


def universe():
    signals, candles = 'inputs/signal_audit.csv', 'inputs/EURUSD_M15_bars.csv'
    pinned(signals)
    pinned(candles)
    eligible = [s for s in read(signals) if s['broker_time'][:4] in ('2024', '2025')]
    require(len(eligible) == 310 and sum(s['broker_time'][:4] == '2024' for s in eligible) == 157,
            'Development population changed')
    bars = {b['time']: b for b in read(candles) if b['time'][:4] in ('2024', '2025')}
    cases = []
    for s in eligible:
        t = int(s['entry'])
        require(label(t) == s['broker_time'] and label(t-900) == s['last_input_m15']
                and t % 900 == 0 and (not cases or cases[-1].entry < t)
                and s['direction'] in ('long', 'short'), 'Invalid decision identity')
        ohlc = []
        for b in range(20):
            bar = bars.get(label(t+b*900))
            require(bar and bar['server'] == SERVER and bar['digits'] == '5'
                    and float(bar['point']) == .00001, 'Missing or inconsistent broker bar')
            prices = tuple(round(float(bar[k])*1e5) for k in ('open', 'high', 'low', 'close'))
            o, high, low, close = prices
            require(0 < low <= min(o, close) <= max(o, close) <= high, 'Invalid market bar')
            ohlc.append(prices)
        cases.append(Case(t, 1 if s['direction'] == 'long' else -1, float(s['boundary']),
                          float(s['atr14']), tuple(ohlc), int(bars[label(t)]['spread_points']),
                          float(s['initial_risk']), s['outcome']))
    return cases


PREFIX = '''#property strict
#property script_show_inputs
#property version "1.00"
#property description "Development research only. Replay EURUSD at 1.5R on XMGlobal-MT5 5 demo. Writes a local CSV."
// No trading calls, remote endpoints, account identifiers, chart or EA changes.
input int FirstCase=1;
input int LastCase=310;
'''

START = r'''void OnStart()
{
   if(!ContextOK())
   {
      Print("Use a separate EURUSD M15 bid chart on the connected XMGlobal-MT5 5 demo.");
      return;
   }
   if(FirstCase<1 || LastCase>310 || LastCase<FirstCase ||
      ArraySize(EntryTime)!=310 || ArraySize(Side)!=310 || ArraySize(Boundary)!=310 ||
      ArraySize(AtrAtSignal)!=310 || ArraySize(ExpectedOHLC)!=24800)
   {
      Print("Expected cases 1 through 310 and a complete script.");
      return;
   }
   string file="EURUSDDevelopment310_"+IntegerToString((long)TimeLocal())+"_"+
               IntegerToString((long)GetTickCount64())+".csv";
   if(FileIsExist(file)) { Print("File exists. Retry in a moment."); return; }
   int fh=FileOpen(file,FILE_WRITE|FILE_CSV|FILE_ANSI,',');
   if(fh==INVALID_HANDLE) { Print("File open error ",GetLastError()); return; }
   if(FileWrite(fh,@HEADER@)==0)
   { FileClose(fh); Print("Cannot write header."); return; }
   int done=0,valid=0;
   Print("EURUSDDevelopment310 started. Local CSV in MQL5/Files/",file);
   for(int row=FirstCase;row<=LastCase;row++)
   {
      if(IsStopped() || !ContextOK()) break;
      int j=row-1;
      PrintFormat("EURUSDDevelopment310 reading %d of 310",row);
      ExitTrace a;
      double bid=0,ask=0;
      int total=0,chunk=0,err=0;
      string status=CheckCase(j,a,bid,ask,total,chunk,err);
      bool ok=(status=="checked");
      uint written=FileWrite(fh,row,EntryTime[j],Side[j],status,chunk,err,total,
         ok ? DoubleToString(bid,5) : "",ok ? DoubleToString(ask,5) : "",
         ok ? IntegerToString(a.entry_ms) : "",ok ? DoubleToString(a.risk*10000,10) : "",
         ok ? DoubleToString(a.peak,14) : "",ok ? IntegerToString(a.stop_ms) : "",
         ok ? DoubleToString(a.last_r,14) : "",ok ? ExitName(a,1.5) : "",
         ok ? IntegerToString(a.baseline_ms) : "","1.50","EURUSD","XMGlobal-MT5 5","EURUSDDevelopment310");
      if(written==0) { Print("Write failed. Treat this file as partial."); break; }
      FileFlush(fh);
      done++;
      if(ok) valid++;
      else PrintFormat("EURUSDDevelopment310 case %d unavailable | %s | bar %d | error %d",row,status,chunk,err);
   }
   FileClose(fh);
   PrintFormat("EURUSDDevelopment310 end | requested=%d written=%d checked=%d | MQL5/Files/%s",
               LastCase-FirstCase+1,done,valid,file);
   Print("Unknown cases stay unresolved. Quotes cannot establish fills or commissions.");
}
'''


def build():
    pinned(TEMPLATE)
    original = (ROOT/TEMPLATE).read_text()
    engine = original[original.index('bool ContextOK()'):original.index('void OnStart()')]
    cases = universe()
    data = {
        'EntryTime': [str(s.entry) for s in cases],
        'Side': [str(s.side) for s in cases],
        'Boundary': [format(s.boundary, '.5f') for s in cases],
        'AtrAtSignal': [format(s.atr, '.17f') for s in cases],
        'ExpectedOHLC': [str(n) for s in cases for bar in s.ohlc for n in bar],
    }
    parts = [PREFIX]
    for key, values in data.items():
        kind = {'Boundary': 'double', 'AtrAtSignal': 'double', 'EntryTime': 'long'}.get(key, 'int')
        parts.append(f'const {kind} {key}[{len(values)}]={{\n')
        parts.append(',\n'.join('  '+','.join(values[i:i+8]) for i in range(0, len(values), 8)))
        parts.append('\n};\n')
    header = ','.join('"'+field+'"' for field in HEADER.split(','))
    source = ''.join(parts) + engine + START.replace('@HEADER@', header)
    verify(source, data, 310)
    require(not re.search(r'OrderSend|CTrade|#import|#include|WebRequest|SocketCreate|ChartSet|FileDelete',
                          source), 'Unexpected side effects')
    return source.encode('ascii')


def write(path=DEST):
    source = build()
    require(not path.is_symlink(), 'Refusing a linked output')
    if path.exists():
        require(path.read_bytes() == source, 'Existing reader differs. Preserve it and review.')
    else:
        with path.open('xb') as stream:
            stream.write(source)


if __name__ == '__main__':
    write()
    print('Verified CheckEURUSDDevelopment310.mq5, 310 entries, 6,200 bars, 24,800 OHLC values.')
