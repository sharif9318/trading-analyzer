'use strict';

// Exercise the actual MQL BackfillSymbol control flow under mocked MT5 APIs.
// This C++ translation checks behavior, not native MQL compilation.
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const sourceFile = process.argv[2] || path.join(__dirname, '..', 'mt5', 'HistoricalSpreadBackfill.mq5');
const source = fs.readFileSync(sourceFile, 'utf8');
const structStart = source.indexOf('struct SpreadSample');
const structEnd = source.indexOf('\nvoid OnStart()', structStart);
const functionStart = source.indexOf('bool BackfillSymbol(');
const functionEnd = source.indexOf('\nstring BuildPayload(', functionStart);
if ([structStart, structEnd, functionStart, functionEnd].some((x) => x < 0)) {
  throw new Error('Could not locate the importer structures and function');
}
const structure = source.slice(structStart, structEnd);
let implementation = source.slice(functionStart, functionEnd);
const replacements = [
  ['MqlTick ticks[];', 'std::vector<MqlTick> ticks;'],
  ['SpreadSample samples[];', 'std::vector<SpreadSample> samples;'],
];
for (const [before, after] of replacements) {
  if (implementation.split(before).length !== 2) throw new Error(`Unexpected source: ${before}`);
  implementation = implementation.replace(before, after);
}

const prefix = `
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
using string = std::string;
using ulong = unsigned long;
struct MqlTick { long time; long time_msc; double bid; double ask; };
${structure}
struct Reply { int count; int error; double bid; };
std::vector<Reply> replies;
std::vector<string> logs;
std::vector<std::vector<double>> sent;
std::vector<double> pending;
int currentReply = 0, lastError = 0, sleepCount = 0, buildCount = 0;
int DaysBack = 1, ChunkHours = 24, BatchSize = 200, RequestDelayMs = 0;
const int COPY_TICKS_INFO = 1;
long TimeTradeServer() { return 2000000; }
void ResetLastError() { lastError = 0; }
int GetLastError() { return lastError; }
void Sleep(int) { ++sleepCount; lastError = 9999; }
int MathMin(int a, int b) { return std::min(a,b); }
template <class T> int ArrayResize(std::vector<T>& v, int size) { v.resize(size); return size; }
template <typename... Args> void PrintFormat(const char* format, Args... args) {
  std::ostringstream s; s << format; ((s << " " << args), ...); logs.push_back(s.str());
}
int CopyTicksRange(const string, std::vector<MqlTick>& ticks, int, unsigned long from, unsigned long) {
  if (currentReply >= static_cast<int>(replies.size())) std::abort();
  Reply r = replies[currentReply++];
  lastError = r.error;
  ticks.clear();
  for (int i = 0; i < r.count; i++) {
    long t = static_cast<long>(from / 1000) + i;
    ticks.push_back({t, t * 1000 + 1, r.bid, r.bid + 0.2});
  }
  return r.count;
}
string BuildPayload(const string, const std::vector<SpreadSample>& samples, const int start, const int count) {
  ++buildCount; pending.clear();
  for (int i = start; i < start + count; i++) pending.push_back(samples[i].bid);
  return "stub";
}
bool SendPayload(const string, const string, const int, const int) { sent.push_back(pending); return true; }
`;
const suffix = `
void reset(const std::vector<Reply>& r) {
  replies=r; logs.clear(); sent.clear(); pending.clear();
  currentReply=0; lastError=0; sleepCount=0; buildCount=0;
}
void check(bool condition, const string& name) {
  if (!condition) { std::cerr << "FAIL " << name << "\\n"; std::exit(1); }
  std::cout << "PASS " << name << "\\n";
}
bool logContains(const string& wanted) {
  for (const auto& line: logs) if (line.find(wanted) != string::npos) return true;
  return false;
}
int main() {
  reset(std::vector<Reply>(5, {26, 4403, 100}));
  check(!BackfillSymbol("GOLD#") && currentReply==5 && sent.empty() && buildCount==0 && sleepCount==4 && logContains("4403"),
        "positive tick count plus timeout never reaches the backend");
  reset(std::vector<Reply>(5, {26, 4407, 100}));
  check(!BackfillSymbol("GOLD#") && currentReply==5 && sent.empty(), "positive tick count plus buffer error is rejected");
  reset(std::vector<Reply>(5, {0, 4403, 100}));
  check(!BackfillSymbol("GOLD#") && currentReply==5 && sent.empty(), "zero ticks plus timeout is rejected");
  reset(std::vector<Reply>(5, {-1, 0, 100}));
  check(!BackfillSymbol("GOLD#") && currentReply==5 && sent.empty(), "negative return without error code is rejected");
  reset({{26,4403,100},{1,0,200},{0,0,200}});
  check(BackfillSymbol("GOLD#") && currentReply==3 && sleepCount==1 && sent.size()==1 && sent[0].size()==1 && sent[0][0]==200,
        "a successful retry sends only the successful result");
  reset({{1,0,200},{0,0,200}});
  check(BackfillSymbol("GOLD#") && sent.size()==1 && sent[0][0]==200, "a zero-error response sends samples normally");
  reset({{0,0,200},{0,0,200}});
  check(BackfillSymbol("GOLD#") && sent.empty() && currentReply==2, "an empty successful request is allowed");
  reset({{1,0,200},{26,4403,100},{26,4403,100},{26,4403,100},{26,4403,100},{26,4403,100}});
  check(!BackfillSymbol("GOLD#") && currentReply==6 && sent.size()==1 && sent[0][0]==200,
        "a later failure leaves earlier successful chunks intact");
}
`;

const root = fs.mkdtempSync(path.join(os.tmpdir(), 'mql-spread-import-'));
try {
  const cpp = path.join(root, 'test.cpp');
  const binary = path.join(root, 'test');
  fs.writeFileSync(cpp, prefix + implementation + suffix);
  execFileSync('c++', ['-std=c++17', '-Wall', '-Wextra', '-O0', cpp, '-o', binary], { stdio: 'pipe' });
  process.stdout.write(execFileSync(binary, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }));
} catch (error) {
  if (error.stderr) process.stderr.write(error.stderr.toString());
  throw error;
} finally {
  fs.rmSync(root, { recursive: true, force: true });
}
