"""Run the generated two-trace MQL engine against synthetic ticks, offline."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import build_feasibility
from test_development_engine import COMPILER, STUB


# Share the synthetic market constants and MQL type shims with Development310.
PROVIDER = STUB[:STUB.index('enum Mode {')] + r"""
const long start = EntryTime[0]*1000, deadline = start+20*900000;
std::vector<MqlTick> bars[20];
enum Mode { normal, partial, retry_ok, empty, wrong_count, interrupted, mismatch };
Mode mode;
int calls, waits, error;
bool IsStopped() { return false; }
bool ContextOK() { return !(mode == interrupted && calls == 1); }
void ResetLastError() { error = 0; }
int GetLastError() { return error; }
void Sleep(int ms) { assert(ms == 400); ++waits; }
int CopyTicksRange(string symbol, std::vector<MqlTick>& q, int flags, ulong from, ulong to) {
    assert(symbol == "EURUSD" && flags == COPY_TICKS_INFO);
    int b = int((long(from)-start)/900000);
    assert(b >= 0 && b < 20 && from == start+b*900000 && to == from+899999);
    ++calls;
    q = bars[b];
    if (b == 19) {
        if (mode == partial || (mode == retry_ok && !waits)) error = 4401;
        if (mode == empty) q.clear();
        if (mode == wrong_count) return int(q.size())+1;
    }
    return int(q.size());
}
"""

CASES = r"""
ExitTrace first, later;
int chunk, total, err;
bool near(double a, double b) { return std::abs(a-b) < 1e-9; }
void setup(int side = 1) {
    Side[0] = side;
    Boundary[0] = side > 0 ? 1.91 : 2.10;
    bars[0] = {{start+250, 2.00, 2.01}, {start+29999, 2.00, 2.01}};
    for (int b=1; b<20; ++b) bars[b] = {{start+(b+1)*900000-1, 2.00, 2.01}};
}
void run(string expected, Mode scenario = normal) {
    calls = waits = 0;
    mode = scenario;
    int count = 0;
    for (int b=0; b<20; ++b) {
        int* ohlc = &ExpectedOHLC[b*4];
        std::fill_n(ohlc, 4, int(std::round(bars[b].front().bid*1e5)));
        for (auto tick : bars[b]) {
            ++count;
            ohlc[3] = int(std::round(tick.bid*1e5));
            ohlc[1] = std::max(ohlc[1], ohlc[3]);
            ohlc[2] = std::min(ohlc[2], ohlc[3]);
        }
    }
    if (mode == mismatch) ++ExpectedOHLC[79];
    double bid, ask, next_bid, next_ask;
    string status = CheckCase(0, first, bid, ask, later, next_bid, next_ask, total, chunk, err);
    assert(status == expected);
    if (status != "checked") return;
    assert(chunk == 20 && total == count && err == 0 && calls == 20+waits);
    assert(first.entry_ms == bars[0][0].time_msc && later.entry_ms == bars[0][1].time_msc);
    assert(bid == bars[0][0].bid && ask == bars[0][0].ask);
    assert(next_bid == bars[0][1].bid && next_ask == bars[0][1].ask);
    assert(first.entry == (Side[0] > 0 ? ask : bid) && near(first.risk, .10));
    assert(later.entry == (Side[0] > 0 ? next_ask : next_bid));
}
int main() {
    for (int side : {1, -1}) {
        setup(side);
        bars[0][1] = side > 0 ? MqlTick{start+29999, 2.02, 2.03}
                              : MqlTick{start+29999, 1.98, 1.99};
        run("checked");
        assert(near(later.risk, .12) && near(later.last_r, -.25));
        assert(ExitName(later, 1.5) == "timeout" && later.baseline_ms == 0);
        assert(near(first.last_r, -.10) && near(first.peak, .10) && near(later.peak, 0));
        bars[19][0] = side > 0 ? MqlTick{deadline-1, 2.21, 2.22}
                               : MqlTick{deadline-1, 1.79, 1.80};
        run("checked");
        assert(near(later.peak, 1.5) && ExitName(later, 1.5) == "target");
        assert(later.baseline_ms == deadline-1 && first.baseline_ms == deadline-1);
    }
    // A target on the second tick belongs only to the original position.
    setup();
    bars[0][1] = {start+1500, 2.16, 2.17};
    run("checked");
    assert(first.baseline_ms == later.entry_ms && ExitName(first, 1.5) == "target");
    assert(near(later.risk, .26) && near(later.last_r, -17./26));
    assert(ExitName(later, 1.5) == "timeout" && near(later.peak, 0));

    // A first-quote stop must not prevent the delayed comparator from winning.
    setup(-1);
    bars[0][0].ask = 2.10;
    bars[0].push_back({start+40000, 1.84, 1.85});
    run("checked");
    assert(first.stop_ms == first.entry_ms && near(first.last_r, -1));
    assert(later.stop_ms == 0 && later.baseline_ms == start+40000);
    assert(ExitName(later, 1.5) == "target" && near(later.peak, 1.5));
    // Even after both exits the reader must check the entire original window.
    run("bid_bar_mismatch", mismatch);
    assert(chunk == 20);
    for (Mode m : {partial, empty, wrong_count}) {
        run("history_unavailable", m);
        assert(chunk == 20 && calls == 21 && waits == 1);
        if (m == partial) assert(err == 4401);
    }
    run("checked", retry_ok);
    assert(waits == 1);
    run("interrupted", interrupted);
    bars[19].push_back(bars[19].front());
    run("unordered_or_tied_quote");
    bars[19][1].time_msc = deadline;
    run("unordered_or_tied_quote");

    // The new risk hits the ATR floor. Feed the second tick to its own trace.
    setup(-1);
    bars[0][1] = {start+251, 2.05, 2.12};
    run("checked");
    assert(first.stop_ms == later.entry_ms && near(first.last_r, -1.2));
    assert(later.stop_ms == later.entry_ms && later.baseline_ms == later.entry_ms);
    assert(near(later.risk, .06) && near(later.last_r, -7./6));
    setup();
    for (long offset : {249, 250}) {
        bars[0][1].time_msc = start+offset;
        run("unordered_or_tied_quote");
    }
    bars[0][1].time_msc = start+30000;
    run("next_quote_late");
    bars[0].pop_back();
    run("next_quote_late");
    bars[0][0].time_msc = start+30000;
    run("first_quote_late");
    setup();
    bars[0][1].ask = 1.99;
    run("invalid_quote");
}
"""


class FeasibilityEngineTests(unittest.TestCase):
    @unittest.skipUnless(COMPILER, 'Needs clang++ or c++ for the synthetic reader test')
    def test_paired_reader_with_synthetic_quotes(self):
        source = build_feasibility.build().decode('ascii')
        start = source.index('// BEGIN PURE FUNCTIONS')
        engine = source[start:source.index('void OnStart()', start)]
        self.assertEqual(engine.count('MqlTick quotes[];'), 1)
        engine = engine.replace('MqlTick quotes[];', 'std::vector<MqlTick> quotes;')
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'paired-reader'
            build = subprocess.run([COMPILER, '-std=c++17', '-x', 'c++', '-', '-o', str(exe)],
                                   input=PROVIDER + engine + CASES, cwd=folder,
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == '__main__':
    unittest.main()
