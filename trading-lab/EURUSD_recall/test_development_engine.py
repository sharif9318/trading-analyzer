"""Synthetic checks for the shared MT5 reader. No terminal or broker data needed."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import build_skipped


COMPILER = shutil.which('clang++') or shutil.which('c++')

# A single synthetic signal. The stub supplies two ticks for each of 20 bars.
STUB = r"""
#include <algorithm>
#include <cassert>
#include <cmath>
#include <string>
#include <vector>
using std::string;
using ulong = unsigned long;
struct MqlTick { long time_msc; double bid, ask; };
const long EntryTime[] = {1800};
int Side[1], ExpectedOHLC[80];
double Boundary[1], AtrAtSignal[] = {0.08};
const int COPY_TICKS_INFO = 1;
double MathMax(double a, double b) { return std::max(a, b); }
double MathRound(double a) { return std::round(a); }
bool MathIsValidNumber(double a) { return std::isfinite(a); }
int ArraySize(const std::vector<MqlTick>& q) { return int(q.size()); }
enum Mode { flat, target, short_stop, provider_error, retry_ok, empty, wrong_count,
            tied, reversed, outside, late, crossed, mismatch_after_hit, interrupted };
Mode mode;
int calls, waits, error;
bool IsStopped() { return false; }
bool ContextOK() { return !(mode == interrupted && calls == 1); }
void ResetLastError() { error = 0; }
int GetLastError() { return error; }
void Sleep(int ms) { assert(ms == 400); ++waits; }

int CopyTicksRange(string symbol, std::vector<MqlTick>& q, int flags, ulong start, ulong end) {
    assert(symbol == "EURUSD" && flags == COPY_TICKS_INFO);
    long t = long(start);
    int bar = int((t - EntryTime[0]*1000) / 900000);
    assert(bar >= 0 && bar < 20 && t == EntryTime[0]*1000 + bar*900000);
    assert(end == start + 899999);
    ++calls;
    q = {{t, 2.00, 2.01}, {t+40000, 2.00, 2.01}};
    if (bar != 0) return 2;
    switch (mode) {
    case target: case mismatch_after_hit:
        q[1] = Side[0] > 0 ? MqlTick{t+40000, 2.16, 2.17} : MqlTick{t+40000, 1.84, 1.85};
        break;
    case short_stop: q[1] = {t+40000, 2.09, 2.12}; break;
    case provider_error: error = 4401; break;
    case retry_ok: if (calls == 1) error = 4401; break;
    case empty: q.clear(); return 0;
    case wrong_count: return 3;
    case tied: q[1].time_msc = t; break;
    case reversed: q[0].time_msc = t+1; q[1].time_msc = t; break;
    case outside: q[1].time_msc = long(end)+1; break;
    case late: q[0].time_msc = t+30000; break;
    case crossed: q[1].ask = 1.99; break;
    default: break;
    }
    return 2;
}
"""

CASES = r"""
ExitTrace trace;
int chunk, total, err;
bool near(double a, double b) { return std::abs(a-b) < 1e-9; }
void run(Mode scenario, int side, string expected) {
    mode = scenario;
    calls = waits = 0;
    Side[0] = side;
    Boundary[0] = side > 0 ? 1.91 : 2.10;
    std::fill_n(ExpectedOHLC, 80, 200000);
    if (mode == target || mode == mismatch_after_hit) {
        if (side > 0) ExpectedOHLC[1] = ExpectedOHLC[3] = 216000;
        else ExpectedOHLC[2] = ExpectedOHLC[3] = 184000;
    }
    if (mode == short_stop) ExpectedOHLC[1] = ExpectedOHLC[3] = 209000;
    if (mode == mismatch_after_hit) ++ExpectedOHLC[79];
    double bid, ask;
    assert(CheckCase(0, trace, bid, ask, total, chunk, err) == expected);
    if (expected == "checked") {
        assert(chunk == 20 && total == 40 && err == 0 && calls == 20+waits);
        assert(bid == 2.00 && ask == 2.01 && near(trace.risk, .10));
        assert(trace.entry == (side > 0 ? ask : bid));
    }
}
int main() {
    for (int side : {1, -1}) {
        run(target, side, "checked");
        assert(ExitName(trace, 1.5) == "target" && near(trace.peak, 1.5));
        assert(trace.baseline_ms == trace.entry_ms+40000 && trace.stop_ms == 0);
        run(flat, side, "checked");
        assert(ExitName(trace, 1.5) == "timeout" && near(NominalR(trace, 1.5), -.10));
        assert(trace.baseline_ms == 0 && trace.stop_ms == 0);
    }
    run(short_stop, -1, "checked");
    assert(ExitName(trace, 1.5) == "stop" && near(trace.last_r, -1.2));
    assert(NominalR(trace, 1.5) == -1.0 && trace.stop_ms == trace.baseline_ms);
    run(mismatch_after_hit, 1, "bid_bar_mismatch");
    assert(chunk == 20 && total == 40 && trace.baseline_ms == trace.entry_ms+40000);
    for (Mode m : {provider_error, empty, wrong_count}) {
        run(m, 1, "history_unavailable");
        assert(total == 0 && chunk == 1 && calls == 2 && waits == 1);
        if (m == provider_error) assert(err == 4401);
    }
    run(retry_ok, 1, "checked");
    assert(waits == 1);
    for (Mode m : {tied, reversed, outside}) run(m, 1, "unordered_or_tied_quote");
    run(late, 1, "first_quote_late");
    run(crossed, 1, "invalid_quote");
    run(interrupted, 1, "interrupted");
}
"""


class DevelopmentEngineTests(unittest.TestCase):
    @unittest.skipUnless(COMPILER, 'Needs clang++ or c++ for the synthetic reader test')
    def test_pinned_reader_with_synthetic_quotes(self):
        name = build_skipped.TEMPLATE
        raw = (build_skipped.ROOT / name).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), build_skipped.HASHES[name])
        source = raw.decode('utf-8-sig')
        start = source.index('// BEGIN PURE FUNCTIONS')
        engine = source[start:source.index('void OnStart()', start)]
        self.assertEqual(engine.count('MqlTick quotes[];'), 1)
        engine = engine.replace('MqlTick quotes[];', 'std::vector<MqlTick> quotes;')
        with tempfile.TemporaryDirectory() as folder:
            exe = Path(folder) / 'synthetic-reader'
            build = subprocess.run([COMPILER, '-std=c++17', '-x', 'c++', '-', '-o', str(exe)],
                                   input=STUB + engine + CASES, cwd=folder,
                                   capture_output=True, text=True, timeout=60)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], cwd=folder, capture_output=True, text=True, timeout=10)
            self.assertEqual(run.returncode, 0, run.stderr)


if __name__ == '__main__':
    unittest.main()
