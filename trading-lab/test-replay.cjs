'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync,existsSync} = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
require('./engine.js');
const raw = readFileSync(path.join(__dirname,'TradingAnalyzer.html'),'utf8');
const json = raw.match(/id="payload">([^<]*)<\/script>/)[1];
const {cases,cut} = JSON.parse(json);
const pkg = path.join(__dirname,'EURUSD_recall');
const study = existsSync(pkg) ? pkg : path.join(__dirname,'../work/EURUSD_recall');
const report = JSON.parse(readFileSync(path.join(study,'results/followthrough.json'),'utf8'));
const approx = (a,b)=>assert.ok(Math.abs(a-b)<1e-9, String(a)+' differs from '+String(b));
test('the 46 matched MT5 summaries reproduce Python metrics, marks, denominators and cost sensitivity',()=>{
  assert.equal(cases.length,46);
  assert.equal(cases.reduce((n,r)=>n+r.ticks,0),1060083);
  assert.ok(cases.every(r=>r.bars.length===32 && r.take===(r.score>=cut.half)));
  for(const [key] of Replay.rules){
    const ref=report.quotes[key==='take'?'followthrough':key];
    for(const [exit,prefix] of [['move','move'],['1.50','baseline']]){
      const base=Replay.replay(cases,key,exit,'nominal',0);
      assert.equal(base.n,ref.selected);
      assert.equal(base.correct,ref.targets);
      assert.equal(base.wins,ref[prefix+'_hits']);
      assert.equal(base.possible,14);
      approx(base.precision,ref.precision);
      approx(base.recall,ref.recall);
      approx(base.total,ref[prefix+'_R']);
      approx(Replay.replay(cases,key,exit,'nominal',.05).total,ref[prefix+'_extra_005R']);
      approx(Replay.replay(cases,key,exit,'quote',0).total,ref[prefix+'_stop_quotes_R']);
    }
  }
});
test('all 400 settings keep labels, skips and cumulative R consistent',()=>{
  let count=0;
  for(const [key] of Replay.rules) for(const exit of Object.keys(Replay.exits))
    for(const stop of ['nominal','quote']) for(const cost of [0,.025,.05,.1,.2]){
      const s=Replay.replay(cases,key,exit,stop,cost);
      assert.equal(s.wins+s.losses+s.timeouts,s.n);
      assert.equal(s.correct,report.quotes[key==='take'?'followthrough':key].targets);
      const totals=[0];
      for(const r of s.rows){
        totals.push(totals.at(-1)+(r.kept?r.net:0));
        approx(r.total,totals.at(-1));
        assert.ok(Number.isFinite(r.total));
      }
      approx(s.total,totals.at(-1));
      approx(s.maxDD,Math.max(...totals.map((v,i)=>Math.max(...totals.slice(0,i+1))-v)));
      count++;
    }
  assert.equal(count,400);
});
test('timeout, exact equality, bad costs, input order and adverse jumps',()=>{
  const x={...cases[0],peak:.3,stopTime:0,endR:.25,original:'timeout'};
  const run=r=>Replay.replay([r],'rf2','1.50','quote',0);
  assert.equal(run(x).timeouts,1);
  approx(run(x).total,.25);
  assert.equal(run({...x,peak:1.50}).wins,1);
  approx(run({...x,stopTime:1,endR:-1.37}).total,-1.37);
  assert.throws(()=>Replay.replay(cases,'rf2','1.50','nominal',NaN));
  assert.throws(()=>Replay.replay([...cases].reverse(),'rf2','1.50','quote',0));
});

// A minimal DOM double for testing the packed UI and local update logic with Node alone.
function page(local=false){
  const elements={}, calls=[];
  class Element{
    constructor(){this.clientWidth=590;this.clientHeight=190;this.dataset={};this.style={};this.children=[];this.value='';this.hidden=false}
    setAttribute(k,v){this[k]=v}
    appendChild(c){this.children.push(c)}
    replaceChildren(){this.children=[]}
    showModal(){this.open=true}
    close(){this.open=false}
    querySelectorAll(){return []}
    click(){}
    remove(){}
  }
  for(const match of raw.split('<script>')[0].matchAll(/\bid="([^"]+)"/g)){
    assert.ok(!elements[match[1]],'duplicate id');
    elements[match[1]]=new Element();
  }
  for(const e of ['hoverTip','cursor'])elements[e]=new Element();
  for(const [id,value] of Object.entries({side:'all',asset:'all',stop:'nominal',cost:'0'}))elements[id].value=value;
  elements.payload.textContent=json;elements.demo.hidden=true;
  const context={document:{getElementById:k=>elements[k],createElement:()=>new Element(),body:new Element()},
    window:{addEventListener(){}},location:local?{hostname:'127.0.0.1',protocol:'http:'}:{hostname:'',protocol:'file:'},
    URL,Blob,TextDecoder,setTimeout,clearTimeout,AbortController,setInterval:()=>{},
    fetch:async(url,opts)=>{calls.push([url,opts]);return {ok:true,json:async()=>({
      warnings:['Combined'],health:true,checkedAt:'2026-12-01T18:00:00Z',
      coverage:[{symbol:'GOLD',timeframe:'H1',count:120,first:1767625200,last:1767705300}],coverageScope:'all-sources',csv:[]})}}
  };
  vm.runInNewContext(raw.match(/<script>([\s\S]*)<\/script>/)[1],context);
  return {ui:elements,calls};
}
test('standalone UI opens without network, changes filters, draws past bars and shows saved examples',async()=>{
  const {ui,calls}=page();
  assert.equal(ui.return.textContent,'+3.00R');
  assert.ok(!/NaN|undefined|Infinity/.test(ui.plot.innerHTML));
  assert.equal((ui.ledger.innerHTML.match(/<tr /g)||[]).length,8);
  ui.comparison.onclick({detail:1,target:{closest:()=>({value:'take'})}});
  assert.equal(ui.return.textContent,'+0.75R');
  ui.cost.value='0.05';ui.cost.onchange();assert.equal(ui.return.textContent,'0.00R');
  ui.stop.value='quote';ui.stop.onchange();assert.equal(ui.return.textContent,'−0.09R');
  ui.view.onclick({target:{closest:()=>({value:'skipped'})}});
  assert.equal(+ui.count.textContent,31);
  ui.ledger.onclick({target:{closest:()=>({dataset:{id:'4'}})}});
  assert.ok(ui.dialog.open);assert.equal(ui.detail.innerHTML.match(/<rect /g).length,32);
  assert.ok(!/NaN|undefined/.test(ui.detail.innerHTML));
  ui.close.onclick();ui.method.onclick();assert.match(ui.detail.innerHTML,/268 clear/);
  ui.demoNav.onclick();ui.example.onclick();
  assert.equal(ui.logs.children.length,6);
  assert.match(ui.logs.children[4].children.at(-1).textContent,/Risk too small/);
  ui.clear.onclick();assert.equal(ui.logs.children.length,0);
  assert.equal(calls.length,0);
});
test('local view uses only the read-only endpoint and displays database scope',async()=>{
  const {ui,calls}=page(true);
  assert.equal(calls.length,0);
  await ui.sync.onclick();
  assert.equal(calls.length,1);assert.equal(calls[0][0],'/snapshot');
  assert.equal(calls[0][1].credentials,'omit');
  assert.equal(ui.dbRows.children.length,1);assert.match(ui.dbNote.textContent,/combined/);
});
require('./coverage.js');
test('skipped-case reader accepts checked batches, keeps failed entries unknown and rejects conflicts',()=>{
  const {missed}=JSON.parse(json);
  const {read,header}=QuoteCoverage;
  assert.equal(missed.length,107);
  const csv=rows=>[header,...rows].join('\r\n')+'\r\n';
  const lines=missed.map((r,i)=>{
    const bid=r.open,ask=+(bid+.00001).toFixed(5), t=r.time*1000+50;
    const risk=1e4*Math.max(.75*r.atr,r.sign*((r.sign>0?ask:bid)-r.boundary));
    return [i+1,r.time,r.sign,'checked',20,0,3200,bid,ask,t,risk.toFixed(10),0,0,
      3,0,1.3,'target',t+2000,r.move,'target',r.payoff,'target','target',r.move].join(',');
  });
  const failed=lines[1].split(',');failed[3]='history_unavailable';failed[4]=1;failed[5]=4403;
  for(const j of [7,8,9,10,13,14,15,16,17,19,21,22,23])failed[j]='';
  const partial=read([csv([lines[0],failed.join(',')])],missed);
  assert.equal(partial.checked,1);assert.equal(partial.failed,1);assert.equal(partial.missing.length,106);
  const all=read([csv([lines[0],failed.join(',')]),csv(lines.slice(0,53)),csv(lines.slice(53))],missed);
  assert.equal(all.hits,107);assert.equal(all.missing.length,0);
  assert.throws(()=>read([csv([lines[0],lines[0]])],missed));
  assert.throws(()=>read([csv(lines),csv([lines[0].replace(',3200,',',3201,')])],missed));
  assert.throws(()=>read([csv([lines[0].replace(',checked,20,0,',',checked,20,4403,')])],missed));
  assert.throws(()=>read([csv([lines[2].replace(',target,',',stop,')])],missed));
  assert.throws(()=>read([csv(lines)],missed.slice().reverse()));
});
test('the 107 skipped case IDs, OHLC opens and targets match the MT5 script',()=>{
  const {missed}=JSON.parse(json);
  const src=readFileSync(path.join(study,'CheckEURUSDSkipped107.mq5'),'utf8');
  const arr=k=>src.split(k+'[')[1].split('={')[1].split('}')[0].split(',').map(Number);
  for(const [k,v] of [['EntryTime','time'],['Side','sign'],['MoveTP','move'],['PayoffTP','payoff'],['Boundary','boundary']])
    assert.deepEqual(arr(k),missed.map(x=>x[v]));
  const ohlc=arr('ExpectedOHLC');
  missed.forEach((row,i)=>{approx(row.open,ohlc[80*i]/1e5);approx(row.atr,arr('AtrAtSignal')[i])});
});
