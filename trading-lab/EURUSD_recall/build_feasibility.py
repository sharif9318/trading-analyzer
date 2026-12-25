"""Build the separate first/next quote replay from the verified development reader."""
import hashlib

import build_development as base
from build_development import require


NAME = 'EURUSDFeasibility310'
DEST = base.ROOT / ('Check'+NAME+'.mq5')
ORIGINAL = '9f32b5c4aad5fb0d5976eff0adcf43afb9637353b051926b9843c2236b9af901'
FIRST = base.HEADER.split(',')[7:16]
NEXT = ['next_'+key for key in FIRST]
HEADER = base.HEADER + ',signal_seconds,' + ','.join(NEXT)


def build():
    # The entire original is pinned, including the provider checks, arrays,
    # CSV formatting and trace functions. Only add a second, independent trace.
    raw = base.build()
    require(hashlib.sha256(raw).hexdigest() == ORIGINAL, 'Review changed development reader')
    source = raw.decode('ascii').replace(base.NAME, NAME)

    def change(old, new):
        nonlocal source
        require(source.count(old) == 1, 'Expected exactly one reader insertion point')
        source = source.replace(old, new)

    change('Development research only.', 'First and next quote research only.')
    change('double &init_ask,', '''double &init_ask,
                 ExitTrace &later,double &next_bid,double &next_ask,''')
    change('ClearTrace(trace);', '''ClearTrace(trace);
   ClearTrace(later);
   next_bid=0; next_ask=0;''')
    change('         FeedTrace(trace,ms,bid,ask);', '''         else if(total==1)
         {
            if(ms>=start_ms+30000) return "next_quote_late";
            next_bid=bid; next_ask=ask;
            BeginTrace(later,j,ms,bid,ask);
         }
         FeedTrace(trace,ms,bid,ask);
         if(total>=1) FeedTrace(later,ms,bid,ask);''')
    change('ExitTrace a;', 'ExitTrace a,later;')
    change('double bid=0,ask=0;', 'double bid=0,ask=0,next_bid=0,next_ask=0;')
    change('CheckCase(j,a,bid,ask,total,chunk,err)',
           'CheckCase(j,a,bid,ask,later,next_bid,next_ask,total,chunk,err)')
    change('"study")', '"study","signal_seconds",'+','.join('"'+k+'"' for k in NEXT)+')')
    change('"'+NAME+'");', '"'+NAME+'''",EntryTime[j]-900,
         ok ? DoubleToString(next_bid,5) : "",ok ? DoubleToString(next_ask,5) : "",
         ok ? IntegerToString(later.entry_ms) : "",ok ? DoubleToString(later.risk*10000,10) : "",
         ok ? DoubleToString(later.peak,14) : "",ok ? IntegerToString(later.stop_ms) : "",
         ok ? DoubleToString(later.last_r,14) : "",ok ? ExitName(later,1.5) : "",
         ok ? IntegerToString(later.baseline_ms) : "");''')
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
    print('Verified CheckEURUSDFeasibility310.mq5, two traces on each of 310 original windows.')
