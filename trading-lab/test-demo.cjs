'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
require('./demo.js');
const {parse, combine} = globalThis.DemoCSV;
const gh = 'model_id,entry_bar_seconds,first_seen_quote_ms,decision_quote_ms,direction,boundary,m15_atr14,breakout_atr,h1_ema_distance_atr,forest_score,cutoff,decision';
const g = 'G5-EMA-RF2-TEST,1704283200,1704283200010,1704283200015,long,2000,2,0.1,0.5,0.22,0.40,SKIP';
const eh = 'signal_bar,entry_bar,symbol,side,ref_high,ref_low,overshoot,h1_dist,m15_atr14,prob,cutoff,decision,reason,entry_price,stop_price,tp_price,lots,order_ticket';
const e = '2024-01-03 10:45,2024-01-03 11:00,EURUSD,BUY,1.10,1.09,0.1,-0.2,0.001,0.64,0.50,SKIP,RISK_PIPS_LOW(3.00<4.00),0,0,0,0,999999';
const csv = (...lines) => '\ufeff'+lines.join('\r\n')+'\r\n';
test('broker times, quoted fields, score and side, privacy', () => {
  const gold = parse(csv(gh, g.replace(',long,', ',"long",')));
  assert.equal(gold.kind,'GOLD');
  assert.deepEqual(gold.rows, [{time:'2024-01-03 12:00',side:'BUY',score:0.22,
    cutoff:0.40,decision:'SKIP',reason:'',model:'G5-EMA-RF2-TEST'}]);
  const eur = parse(csv(eh, e));
  assert.equal(eur.kind,'EURUSD');
  assert.equal(eur.rows[0].decision,'SKIP');
  assert.equal(eur.rows[0].reason,'RISK_PIPS_LOW(3.00<4.00)');
  assert.ok(!JSON.stringify(eur).includes('999999'));
  const both = combine([eur, gold]);
  assert.deepEqual(both.rows.map(r=>r.kind),['GOLD','EURUSD']);
});
test('repeats, conflicts and header-only imports', () => {
  const gold = parse(csv(gh, g, '', g));
  const next = parse(csv(gh, g, g.replace('1704283200,','1704284100,').replace('long','short').replace('SKIP','TAKE')));
  const all = combine([gold, next, parse(eh)]);
  assert.equal(all.duplicates,2);
  assert.equal(all.rows.length,2);
  assert.equal(all.rows[0].side,'SELL');
  assert.equal(all.rows[0].decision,'TAKE');
  assert.throws(()=>combine([gold,parse(csv(gh,g.replace('long','short')))]), /Conflicting/);
  assert.throws(()=>parse(csv(eh,e,e.replace('SKIP','TAKE'))), /Conflicting/);
});
test('reject unknown decisions and malformed rows, including a late failure', () => {
  for (const row of [g.replace('SKIP','EXECUTED'), g.replace('long','other'), g.replace('0.22',''),
      g.replace('0.22','NaN'),g.replace('0.22','1.1'),
      g.replace('1704283200,','1704283201,'), g + ',', '"'+g, g.replace('long','"long"x')])
    assert.throws(()=>parse(csv(gh,g,row)));
  for (const row of [e.replace('EURUSD','GBPUSD'), e.replace('11:00','11:01'), e.replace('01-03 11:00','02-31 11:00')])
    assert.throws(()=>parse(csv(eh,row)));
  assert.throws(()=>parse(csv('wrong,header', g)));
  assert.throws(()=>parse(csv(gh,g+'\0')));
});
test('quoted commas and arbitrary reason strings cannot introduce free text', () => {
  const data = parse(csv(eh,e.replace('RISK_PIPS_LOW(3.00<4.00)','"untrusted, ""log""\nmessage"')));
  assert.equal(data.rows[0].reason, 'DETAIL_HIDDEN');
});
