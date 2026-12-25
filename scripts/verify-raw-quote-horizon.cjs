'use strict';

// Executes MQL control flow with mocked MT5/file APIs via C++.
// This is not a native MetaEditor compile or a broker-history test.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { inspectQuoteHorizon } = require('../src/analysis/inspect-research-quote-horizon.cjs');
let mql = fs.readFileSync(path.join(__dirname, '..', 'mt5', 'ResearchRawQuoteHorizon.mq5'), 'utf8');
assert.doesNotMatch(mql, /\b(?:OrderSend|OrderSendAsync|WebRequest|FileDelete)\s*\(/);
mql = mql.replace(/^#property[^\n]*$/gm, '');
for (const [before, after] of [
  ['MqlRates bars[];', 'std::vector<MqlRates> bars;'],
  ['MqlTick ticks[];', 'std::vector<MqlTick> ticks;'],
]) {
  assert.equal(mql.split(before).length, 2, `Unexpected source structure: ${before}`);
  mql = mql.replace(before, after);
}

const prefix = `
#include <cmath>
#include <iomanip>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
using string=std::string;
using ulong=unsigned long;
using datetime=long;
#define input
const int TERMINAL_CONNECTED=1, ACCOUNT_SERVER=2, ACCOUNT_TRADE_MODE=3,
  ACCOUNT_TRADE_MODE_DEMO=4, SYMBOL_CHART_MODE=5, SYMBOL_DIGITS=6,
  SYMBOL_CHART_MODE_BID=0, SYMBOL_CHART_MODE_LAST=1, PERIOD_M15=7,
  COPY_TICKS_INFO=8, FILE_WRITE=1, FILE_TXT=2, FILE_ANSI=4,
  CP_UTF8=65001, INVALID_HANDLE=-1;
struct MqlRates { long time; double open; };
struct MqlTick { long time_msc; double bid; double ask; unsigned int flags; };
int scenario=0,lastError=0,copiedTicks=0,fileOpens=0,fileMoves=0,writes=0;
string content;
std::vector<string> logs;
bool TerminalInfoInteger(int) { return scenario!=1; }
string AccountInfoString(int) { return scenario==2 ? "XMGlobal-MT5 9" : "XMGlobal-MT5 5"; }
long AccountInfoInteger(int) { return scenario==3 ? 99 : ACCOUNT_TRADE_MODE_DEMO; }
bool SymbolSelect(const string&,bool) { return true; }
void ResetLastError() { lastError=0; }
int GetLastError() { return lastError; }
bool SymbolInfoInteger(const string&,int field,long& out) {
  if(scenario==4) { lastError=4301; return false; }
  out=field==SYMBOL_DIGITS ? 2 : (scenario==11 ? SYMBOL_CHART_MODE_LAST : SYMBOL_CHART_MODE_BID);
  return true;
}
bool MathIsValidNumber(double x) { return std::isfinite(x); }
long MathMax(long a,long b) { return a>b?a:b; }
long TimeTradeServer() { return 1796048100L + 86400; }
int CopyRates(const string&,int,datetime from,datetime, std::vector<MqlRates>& bars) {
  if(scenario==5) { lastError=4403; return -1; }
  for(int i=0;i<20;i++) bars.push_back({from+i*900,3600.0});
  if(scenario==17) bars[3].time += 900;
  if(scenario==18) lastError=4403;
  if(scenario==20) return 19;
  return 20;
}
int CopyTicksRange(const string&,std::vector<MqlTick>& ticks,int,ulong from,ulong through) {
  copiedTicks++;
  if(scenario==6 && copiedTicks==4) { lastError=4403; ticks={{(long)from+88,3600,3600.5,6}}; return 1; }
  if(scenario==7 && copiedTicks==4) return 25001;
  if(scenario==8 && copiedTicks==4) return 0;
  if(scenario==15 && copiedTicks==4) { ticks={{(long)from+200,3600,3600.5,6},{(long)from+88,3600,3600.5,6}}; return 2; }
  if(scenario==16 && copiedTicks==4) { ticks={{(long)from+88,NAN,3600.5,6}}; return 1; }
  if(scenario==19 && copiedTicks==4) { ticks={{(long)through+1,3600,3600.5,6}}; return 1; }
  if(scenario==22) { ticks.assign(25000,{(long)from+88,3600,3600.5,6}); return 25000; }
  ticks={{(long)from+88,3600,3600.5,6},{(long)from+200,3600.1,3600.6,2}};
  if(scenario==9 && copiedTicks==1) ticks[1].time_msc=ticks[0].time_msc;
  if(scenario==10 && copiedTicks==1) ticks[1].ask=ticks[1].bid;
  return 2;
}
long TimeLocal() { return 1800001000; }
ulong GetTickCount64() { return 12345; }
long ChartID() { return 321; }
bool FileIsExist(const string&) { return scenario==12; }
int FileOpen(const string&,int,int,int) { fileOpens++; return scenario==21 ? INVALID_HANDLE : 1; }
int StringLen(const string& s) { return (int)s.size(); }
unsigned int FileWriteString(int,const string& s) {
  writes++;
  if(scenario==13 && writes==2) return 0;
  content+=s; return (unsigned int)s.size();
}
void FileClose(int) {}
bool FileMove(const string&,int,const string&,int) { fileMoves++; return scenario!=14; }
string repr(const string& s) { return s; }
string repr(const char* s) { return s; }
template<class T> string repr(T v) { std::ostringstream out; out << v; return out.str(); }
template<class... Args> string StringFormat(const char* fmt,Args... args) {
  std::vector<string> values{repr(args)...}; string result; size_t next=0;
  for(size_t i=0;fmt[i];i++) {
    if(fmt[i]!='%') { result+=fmt[i]; continue; }
    i++;
    if(fmt[i]=='%') { result+='%'; continue; }
    if(fmt[i]=='I') i+=3;
    if(next>=values.size()) std::abort();
    result+=values[next++];
  }
  if(next!=values.size()) std::abort();
  return result;
}
string DoubleToString(double v,int precision) {
  std::ostringstream out; out<<std::fixed<<std::setprecision(precision)<<v; return out.str();
}
void Print(const char* s) { logs.push_back(s); }
template<class... Args> void PrintFormat(const char* s,Args...) { logs.push_back(s); }
`;
const suffix = `
void reset(int n) { scenario=n; lastError=0; copiedTicks=0; fileOpens=0; fileMoves=0; writes=0; content.clear(); logs.clear(); CandidateBarOpenSeconds=1796048100; }
void must(bool ok,const char* label) { if(!ok) { std::cerr<<"FAIL "<<label<<"\\n"; std::exit(1); } }
bool has(const string& value) { for(const auto& line:logs) if(line.find(value)!=string::npos) return true; return false; }
int main() {
  for(int n: {0,9,10,11}) {
    reset(n); OnStart(); must(fileOpens==1 && fileMoves==1 && copiedTicks==20,"valid capture was not finalized");
    std::cout<<"JSON "<<n<<" "<<content<<"\\n";
  }
  for(int n: {1,2,3,4,5,12,17,18,20}) {
    reset(n); OnStart(); must(fileOpens==0 && fileMoves==0 && copiedTicks==0,"unsafe preflight reached file creation");
  }
  for(int n: {6,7,8,13,15,16,19,21,22}) {
    reset(n); OnStart(); must(fileOpens==1 && fileMoves==0 && !has("RAW_HORIZON COMPLETE"),"failed capture was finalized");
  }
  reset(14); OnStart(); must(fileMoves==1 && !has("RAW_HORIZON COMPLETE"),"failed move reported completion");
  reset(0); CandidateBarOpenSeconds=1796048101; OnStart(); must(fileOpens==0,"non-M15-aligned candidate accepted");
  reset(0); CandidateBarOpenSeconds=1796048100-604800; OnStart(); must(fileOpens==0,"candidate older than seven days accepted");
  reset(0); CandidateBarOpenSeconds=1796048100+86400; OnStart(); must(fileOpens==0,"unclosed horizon accepted");
  std::cout<<"PASS mocked collector guard paths\\n";
}
`;

const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'mql-quote-horizon-'));
try {
  const cpp = path.join(temp, 'collector.cpp');
  const binary = path.join(temp, 'collector');
  fs.writeFileSync(cpp, prefix + mql + suffix);
  execFileSync('c++', ['-std=c++17', '-Wall', '-Wextra', cpp, '-o', binary], { stdio: 'pipe' });
  const output = execFileSync(binary, { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  const results = new Map();
  for (const line of output.split('\n')) {
    if (!line.startsWith('JSON ')) continue;
    const separator = line.indexOf(' ', 5);
    results.set(Number(line.slice(5, separator)), inspectQuoteHorizon(JSON.parse(line.slice(separator + 1))));
  }
  assert.equal(results.size, 4);
  assert.equal(results.get(0).ticksReturned, 40);
  assert.equal(results.get(0).firstReturnedDelayMs, 88);
  assert.equal(results.get(0).firstReturnedBidMatchesBarOpen, true);
  assert.equal(results.get(9).sameMillisecondPairs, 1);
  assert.equal(results.get(9).passesQuoteSequenceChecks, false);
  assert.equal(results.get(10).replayIneligibleQuotes, 1);
  assert.equal(results.get(11).firstReturnedBidMatchesBarOpen, null);
  process.stdout.write('PASS mocked collector, timeout and partial-file paths, and JSON inspection integration\n');
} catch (error) {
  if (error.stderr) process.stderr.write(error.stderr.toString());
  throw error;
} finally { fs.rmSync(temp, { recursive: true, force: true }); }
