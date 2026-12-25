(() => {
  'use strict';
  const $=key=>document.getElementById(key);
  const D=JSON.parse($('payload').textContent);
  const {cases,cut}=D, {rules,replay,exits}=Replay;
  const names=Object.fromEntries(rules);
  const local=location.hostname==='127.0.0.1' && location.protocol==='http:';
  const pct=v=>v===null?'—':(v*100).toFixed(1)+'%';
  const num=(r,d=2)=> (Math.abs(r)<0.5*(10**(-d))?0:r).toFixed(d);
  const signed=r=> (r>=.005?'+':'')+num(r).replace('-','−')+'R';
  const tone=v=>v>=.005?'pos':v<=-.005?'neg':'muted';
  const money=v=>`<b class="${tone(v)}">${signed(v)}</b>`;
  const tag=(s,c='')=>`<span class="tag ${c}">${s}</span>`;
  const side=v=>`<b class="${v==='BUY'?'buy':'sell'}">${v==='BUY'?'↗ Buy':'↘ Sell'}</b>`;
  const month=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
  const timeLabel=x=>month[+x.slice(5,7)-1]+' '+x.slice(8,10)+' · '+x.slice(11);
  const lab=sec=>new Date(sec*1000).toISOString().slice(0,16).replace('T',' ');
  let rule='expanded',view='all',page=0,reverse=true,displayed=[],current,reference,hover=-1;
  const pageSize=8;
  const format={target:'Target',stop:'Stop',timeout:'Timeout'};
  const reasons={
    rf2:'The two-feature Random Forest kept 46 of the 153 EMA breakouts. These 46 form the quote sample.',
    agreement:'Both the forest and the logistic model must agree. This kept 5 original hits and skipped the other 9.',
    expanded:'Allow agreement or a very high forest score. This kept 6 more original hits and 12 more stops than agreement alone.',
    take:'The new filter predicts a +0.50R move before a stop. It kept 5 of 14 original hits, below the 70% recall goal.'
  };
  $('exit').innerHTML=Object.entries(exits).map(([key,name])=>`<option value="${key}">${name}</option>`).join('');
  $('exit').value='move';
  function showDemo(open) {
    $('demo').hidden=!open; $('research').hidden=open;
    $('researchNav').setAttribute('aria-pressed',String(!open));
    $('demoNav').setAttribute('aria-pressed',String(open));
    if(!open)plot();
    if(open && local && demoMode==='none' && !busy)sync();
  }
  $('researchNav').onclick=()=>showDemo(false);
  $('demoNav').onclick=()=>showDemo(true);
  function render(){
    const results=rules.map(([key])=>replay(cases,key,$('exit').value,$('stop').value,Number($('cost').value)));
    reference=results[0]; current=results.find(v=>v.rule===rule);
    const s=current;
    $('return').textContent=signed(s.total);
    $('showRule').textContent=names[rule]; $('otherKey').hidden=rule==='rf2';
    $('stats').innerHTML=`<span>Exit targets<b>${s.wins} / ${s.n}</b></span><span>Max drawdown<b>${num(s.maxDD)}R</b></span><span>Mean per trade<b>${signed(s.mean)}</b></span>`;
    function bar(v,cls){return `<span>${pct(v)}<span class="bar ${cls}" style="--v:${pct(v)}"></span></span>`}
    $('comparison').innerHTML=results.map(v=>`<button class="gridRow" value="${v.rule}" aria-pressed="${v.rule===rule}"><span><i></i>${names[v.rule]}</span><span>${v.n}</span>${bar(v.precision,'')}${bar(v.recall,'recall')}<span>${money(v.total)}</span></button>`).join('');
    $('filterNote').textContent=reasons[rule];
    hover=-1; plot(); page=0; ledger();
  }
  $('comparison').onclick=e=>{
    const b=e.target.closest('button'); if(!b)return;
    rule=b.value; render(); if(e.detail===0)$('comparison').querySelector('[aria-pressed=true]').focus();
  };
  for(const id of ['exit','stop','cost'])$(id).onchange=render;
  // Values are accumulated at each broker entry label. Skipped entries keep the path flat.
  function plot(){
    if(!current || $('research').hidden)return;
    const el=$('plot'), w=Math.max(255,el.clientWidth), h=Math.max(160,el.clientHeight);
    const left=37,right=w-9,top=12,bottom=h-26, span=right-left;
    const points=s=>[0,...s.rows.map(v=>v.total)];
    const line=points(current),baseline=points(reference),all=[...line,...baseline];
    const spanR=Math.max(...all)-Math.min(...all);
    const step=[1,2,3,4,5,6,8,10,15,20,30].find(s=>spanR/s<=4.4)||40;
    const lo=Math.floor(Math.min(...all)/step)*step, hi=Math.ceil(Math.max(...all)/step)*step;
    const start=Date.UTC(2026,0,1)/1000, end=Date.UTC(2026,11,1)/1000;
    const at=t=>left+span*(t-start)/(end-start);
    const X=[left,...cases.map(r=>at(r.time))];
    const Y=v=>bottom-(bottom-top)*(v-lo)/(hi-lo||1);
    let grid='',ticks='';
    for(let v=lo;v<=hi;v+=step) grid+=`<path d="M${left} ${Y(v)}H${right}" stroke="#daeae1" stroke-opacity="${v===0?.36:.12}" stroke-dasharray="${v===0?'4 3':'none'}"/><text x="${left-8}" y="${Y(v)+4}" text-anchor="end">${v}R</text>`;
    for(let i=0;i<11;i+=w<390?3:2)ticks+=`<text x="${at(Date.UTC(2026,i,1)/1000)}" y="${h-5}" text-anchor="middle">${month[i]}</text>`;
    const path=values=>`M${left},${Y(0)}`+values.slice(1).map((v,i)=>`H${X[i+1]}V${Y(v)}`).join('')+`H${right}`;
    el.innerHTML=`<svg viewBox="0 0 ${w} ${h}" aria-hidden="true" fill="none">
      <defs><linearGradient id="wash" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#a2f7b0" stop-opacity=".22"/><stop offset="1" stop-color="#a2f7b0" stop-opacity="0"/></linearGradient></defs>
      <g fill="#b6d2c7" font-size="11">${grid}${ticks}</g>
      <path d="${path(line)}V${bottom}H${left}Z" fill="url(#wash)"/>
      ${rule==='rf2'?'':`<path d="${path(baseline)}" stroke="#f3bd88" stroke-width="1.6" stroke-dasharray="5 4"/>`}
      <path d="${path(line)}" stroke="#a4efb2" stroke-width="2.6" stroke-linejoin="round"/>
      <circle cx="${right}" cy="${Y(line.at(-1))}" r="4" fill="#a4efb2" stroke="#143d32"/>
      <g id="cursor"></g></svg><div class="tip" id="hoverTip" hidden></div>`;
    function inspect(i){
      hover=i;
      const tip=$('hoverTip');
      if(i<0){tip.hidden=true;$('cursor').innerHTML='';return}
      const x=X[i+1];
      $('cursor').innerHTML=`<path d="M${x} ${top} V${bottom}" stroke="#d0e6da" opacity=".7"/><circle cx="${x}" cy="${Y(line[i+1])}" r="4" fill="#a4efb2"/>`;
      tip.innerHTML=`<b>${timeLabel(cases[i].when)}</b><br>${names[rule]} &nbsp; ${signed(line[i+1])}${rule==='rf2'?'':'<br>Forest &nbsp; '+signed(baseline[i+1])}`;
      tip.hidden=false; tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x>w/2?x-tip.offsetWidth-9:x+9))+'px';
    }
    el.onpointermove=e=>{
      const x=e.clientX-el.getBoundingClientRect().left;
      let k=1;
      for(let j=2;j<X.length;j++)if(Math.abs(X[j]-x)<Math.abs(X[k]-x))k=j;
      inspect(k-1);
    };
    el.onblur=el.onpointerleave=()=>inspect(-1);
    el.onkeydown=e=>{
      if(e.key==='Escape')inspect(-1);
      if(e.key==='ArrowRight'||e.key==='ArrowLeft'){
        e.preventDefault();inspect(Math.max(0,Math.min(cases.length-1,hover+(e.key==='ArrowRight'?1:-1))));
      }
    };
  }
  window.addEventListener('resize',plot);
  if(typeof ResizeObserver!=='undefined')new ResizeObserver(plot).observe($('plot'));
  function paginate(id,total,i,onPage){
    let pages=Math.max(1,Math.ceil(total/pageSize));
    $(id).innerHTML=`<button aria-label="Previous page" ${i===0?'disabled':''} value="-1">‹</button>${i+1} / ${pages}<button aria-label="Next page" ${i+1>=pages?'disabled':''} value="1">›</button>`;
    $(id).onclick=e=>{const b=e.target.closest('button');if(b&&!b.disabled)onPage(i+Number(b.value))};
  }
  function ledger(){
    displayed=current.rows.filter(r=>(view==='all'||r.kept===(view==='kept'))&&($('side').value==='all'||r.side===$('side').value));
    if(reverse)displayed.reverse();
    $('count').textContent=displayed.length;
    $('download').disabled=!displayed.length;
    $('sort').textContent='Broker time '+(reverse?'↓':'↑');
    $('ledger').innerHTML=displayed.slice(page*pageSize,(page+1)*pageSize).map(r=>`<tr data-id="${r.id}">
      <td><button aria-label="View ${r.when}">${timeLabel(r.when)}</button></td><td>${side(r.side)}</td>
      <td>${num(r.rf,4)}</td><td>${num(r.score,4)}</td><td>${r.kept?tag('Kept','mint'):tag('Skipped')}</td>
      <td>${format[r.original]}</td><td>${num(r.tp)}R</td><td>${format[r.outcome]}</td>
      <td>${r.kept?money(r.net):'<span class="ghost">—</span>'}</td><td class="muted">›</td></tr>`).join('')||'<tr><td colspan="10" class="empty">No entries for this combination.</td></tr>';
    paginate('pager',displayed.length,page,n=>{page=n;ledger()});
  }
  $('view').onclick=e=>{
    const b=e.target.closest('button');if(!b)return;
    view=b.value;for(const a of $('view').querySelectorAll('button'))a.setAttribute('aria-pressed',String(a.value===view));
    page=0;ledger();
  };
  $('sort').onclick=()=>{reverse=!reverse;page=0;ledger()};
  $('side').onchange=()=>{page=0;ledger()};
  $('ledger').onclick=e=>{const tr=e.target.closest('tr[data-id]');if(tr)inspectCase(current.rows.find(v=>v.id===Number(tr.dataset.id)))};
  $('download').onclick=()=>{
    const head='time_broker,side,selection,kept,rf2_score,agreement_score,half_r_score,original_1_5R,exit_rule,target_R,stop_pricing,hypothetical_exit,gross_if_kept_R,extra_cost_if_kept_R,contribution_R';
    const rows=displayed.map(r=>[r.when,r.side,names[rule],+r.kept,r.rf,r.lr,r.score,r.original,exits[$('exit').value],r.tp,$('stop').value,r.outcome,num(r.gross,8),$('cost').value,r.kept?num(r.net,8):0].join(','));
    const a=document.createElement('a');
    const url=URL.createObjectURL(new Blob([[head,...rows].join('\r\n')+'\r\n'],{type:'text/csv;charset=utf-8'}));
    a.href=url; a.download='EURUSD-'+rule+'-'+view+'-'+$('side').value+'.csv';
    document.body.appendChild(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1200);
  };
  function dialog(title,content){
    $('dTitle').textContent=title;$('detail').innerHTML=content;$('dialog').showModal();$('dialog').scrollTop=0;
  }
  $('close').onclick=()=>$('dialog').close();
  const pairs=items=>'<div class="pairs">'+items.map(([a,b])=>`<span>${a}<b>${b}</b></span>`).join('')+'</div>';
  function inspectCase(r){
    const high=Math.max(...r.bars.map(v=>v[1]),1e5*r.boundary), low=Math.min(...r.bars.map(v=>v[2]),1e5*r.boundary);
    const y=v=>17+(high-v)*159/(high-low||1);
    const graph=r.bars.map(([o,h,l,c],j)=>{
      const x=18+15*j, color=c>=o?'#0f8365':'#c16a55';
      return `<g stroke="${color}" fill="${color}"><path d="M${x} ${y(h)}V${y(l)}"/><rect x="${x-4.2}" y="${y(Math.max(o,c))}" width="8.4" height="${Math.max(.8,Math.abs(y(o)-y(c)))}"/></g>`;
    }).join('');
    const coords=[low,(high+low)/2,high].map(a=>`<path d="M10 ${y(a)}H494" stroke="#dce7e0"/><text x="501" y="${y(a)+4}">${num(a/1e5,5)}</text>`).join('');
    const clock=[0,8,16,24,31].map(j=>`<text x="${j===31?463:12+15*j}" y="198">${lab(r.time-(32-j)*900).slice(-5)}</text>`).join('');
    const f=(r.ask-r.bid)*1e4;
    dialog(r.when+' · '+r.side,`<h3>32 closed M15 candles before entry</h3>
    <svg viewBox="0 0 560 210" role="img" aria-label="Bid candles ending before entry and dashed breakout boundary" font-size="11" fill="#547268">
    ${coords}${clock}${graph}<path stroke="#5666a2" stroke-width="1.8" stroke-dasharray="6 3" d="M10 ${y(r.boundary*1e5)}H494"/></svg>
    <p>Dashed line at the breakout boundary of ${num(r.boundary,5)}. The last candle closed at the entry bar’s open time.</p>
    <h3>${names[rule]} · ${r.kept?'Kept':'Skipped'}</h3>
    ${pairs([['Forest score / cutoff',num(r.rf,5)+' / '+num(cut.rf2_cut,5)],['Agreement model / cutoff',num(r.lr,5)+' / '+num(cut.logistic_cut,5)],['+0.50R score / cutoff',num(r.score,5)+' / '+num(cut.half,5)],['Expanded score exception','Forest ≥ '+num(cut.rf2_top_decile,5)]])}
    <h3>What happened next</h3>
    ${pairs([['Entry bid / ask',num(r.bid,5)+' / '+num(r.ask,5)],['Spread / initial stop distance',num(f)+' / '+num(r.risk)+' pips'],['Best move before stop or deadline',num(r.peak)+'R'],['Original 1.5R result',format[r.original]],['Chosen target / hypothetical exit',num(r.tp)+'R / '+format[r.outcome]],['After cost if kept',signed(r.net)]])}
    <p>The MT5 summary covers ${r.ticks.toLocaleString('en-US')} quotes. The best move is known only after entry. It never enters the model as an input for this signal.</p>`);
  }
  function methodology(){
    if(!$('demo').hidden){
      dialog('Reading the demo monitor',`<h3>Import a log</h3><p>Choose one or both decision files in MQL5 → Files for the same account. Each import replaces the previous view. Use Clear to discard the data. The app stores no history after you close the page.</p>
      <h3>Optional automatic updates</h3><p>Run monitor.py from the extracted project on the Mac. Open Demo monitor. It reads your local GOLD and EURUSD decision logs and checks the Trading Analyzer health and coverage endpoints on port 3001. Enable refresh to update while this tab is active.</p>
      <h3>How to interpret a decision</h3><p>An EA can skip a setup even when the model score exceeds its cutoff. Check the risk rule in the last column. A quiet log cannot establish whether MT5 is currently scanning. Check the Experts tab and broker connection separately.</p>`);
      return;
    }
    const ticks=cases.reduce((n,r)=>n+r.ticks,0);
    dialog('How this replay works',`<h3>Same entries, same starting risk</h3>
      <p>One R is the initial distance to the stop. All four rules start with 46 forest picks from 153 EMA breakouts on XMGlobal-MT5 5. Two MT5 summaries matched on entries and original triggers. They cover ${ticks.toLocaleString('en-US')} returned quotes in the newer export. Broker labels preserve the time on the chart.</p>
      <h3>Four entry rules</h3>
      <p><b>Forest</b> uses breakout size and distance from the completed H1 EMA50. <b>Agreement</b> also requires a logistic score above its cutoff. <b>Expanded</b> adds forest scores in the prior year’s highest tenth.</p>
      <p><b>Follow-through</b> starts from forest picks. A separate logistic regression predicts whether price will move 0.50R in our favor before a stop. It uses the previous spread relative to risk, breakout and hourly EMA distances, candle close position, four-bar movement and volatility compared with the same 15-minute slot on 20 previous trading days.</p>
      <p>Training used 268 clear 2023–24 examples. The 2025 calibration selected a score of ${num(cut.half,5)} with a 70% recall goal. The filter kept just 5 of 14 original hits in 2026. These dates were already explored. A fresh test is still needed.</p>
      <h3>Changing exits</h3>
      <p>Move-scaled adjusts 1.5R according to a forecast of favorable movement relative to the previous year’s median forecast. Payoff model chooses the target with the highest predicted return. Both choose in 0.25R steps from 0.75R to 2.50R. Changing the target never changes the entry filter or the 1.5R precision and recall denominators.</p>
      <p>Longs enter at ask and exit at bid. Shorts use the opposite sides. A fixed stop uses −1R. Trigger quote uses the first observed stop crossing, including overshoot. Target gains are capped at the chosen level. After 20 bars we use the last mark if neither barrier was reached.</p>
      <p>Net R subtracts the selected extra cost for every kept entry. Bid/ask spread is already reflected. Drawdown measures the largest decline from a running peak in cumulative replay returns, starting at zero. The replay omits actual fills, financing, margin and position sizing. Historical totals are hypothetical.</p>`);
  }
  $('help').onclick=$('method').onclick=methodology;
  const noMove=cases.filter(r=>r.original==='stop'&&r.peak===0).length;
  const quick=cases.filter(r=>r.original==='stop' && r.trigger<(r.time+900)*1000).length;
  $('scopeBody').innerHTML=`<p>Of ${D.universe} EMA signals, ${D.universe-cases.length} fell outside the forest. M15 candles suggest ${D.otherClear} clear target hits and ${D.otherAmbiguous} possible additional hits among those skipped. We have quote checks only for the 46 selected signals, so the table’s recall is limited to this group.</p><br>
  <p>Of 32 original stops, ${quick} happened within the entry bar and ${noMove} never moved into positive territory on the exit quote before stopping. Adjusting a positive target alone cannot rescue those ${noMove} entries.</p>`;
  // Synthetic decisions for the offline example.
  const savedExamples=[
    {kind:'GOLD',time:'2024-01-03 12:00',side:'BUY',score:.22,cutoff:.40,decision:'SKIP',reason:''},
    {kind:'EURUSD',time:'2024-01-03 11:45',side:'SELL',score:.31,cutoff:.50,decision:'SKIP',reason:'BELOW_CUTOFF'},
    {kind:'GOLD',time:'2024-01-03 11:30',side:'SELL',score:.30,cutoff:.40,decision:'SKIP',reason:''},
    {kind:'EURUSD',time:'2024-01-03 11:15',side:'BUY',score:.24,cutoff:.50,decision:'SKIP',reason:'BELOW_CUTOFF'},
    {kind:'EURUSD',time:'2024-01-03 11:00',side:'SELL',score:.64,cutoff:.50,decision:'SKIP',reason:'RISK_PIPS_LOW(3.00<4.00)'},
    {kind:'GOLD',time:'2024-01-03 10:45',side:'BUY',score:.12,cutoff:.40,decision:'SKIP',reason:''}
  ];
  let logs=[],logPage=0,demoMode='none',busy=false,generation=0;
  function showStatus(message,error=false){
    $('status').textContent=message;$('status').dataset.error=String(error);
  }
  function showLogs(){
    const filtered=logs.filter(r=>$('asset').value==='all'||r.kind===$('asset').value);
    logPage=Math.min(logPage,Math.max(0,Math.ceil(filtered.length/pageSize)-1));
    const holder=$('logs');holder.replaceChildren();
    for(const r of filtered.slice(logPage*pageSize,(logPage+1)*pageSize)){
      const row=document.createElement('tr');
      const title=r.reason==='BELOW_CUTOFF'?'Below cutoff':r.reason==='DETAIL_HIDDEN'?'See MT5 log':r.reason.startsWith('RISK_PIPS_LOW(')?'Risk too small · '+r.reason.slice(14,-1)+' pips':r.reason || (r.score<r.cutoff?'Score below cutoff':'—');
      for(const value of [r.time,r.kind,r.side,num(r.score,6),num(r.cutoff,6),r.decision,title]){
        const td=document.createElement('td');td.textContent=value;row.appendChild(td);
      }
      holder.appendChild(row);
    }
    if(!filtered.length)holder.innerHTML='<tr><td colspan="7" class="empty">No decisions to show for this selection.</td></tr>';
    paginate('logPager',filtered.length,logPage,n=>{logPage=n;showLogs()});
  }
  function renderDemo(keepPage=false){
    $('summary').innerHTML=['GOLD','EURUSD'].map(k=>{
      const a=logs.filter(r=>r.kind===k);
      const skips=a.filter(r=>r.decision==='SKIP').length;
      return `<article class="card"><div class="row"><h3>${k} · ${k==='GOLD'?'Forest EMA':'Fade RF2'}</h3>${tag(demoMode==='example'?'Saved example':a.length?'Log loaded':'No rows',a.length && demoMode!=='example'?'mint':'')}</div>
      <div class="big">${a.length?a.length+' decision'+(a.length===1?'':'s'):'—'}</div>
      <p>${a.length?(a.length-skips)+' TAKE &nbsp; · &nbsp; '+skips+' SKIP &nbsp; · &nbsp; Latest '+a[0].time:'Load this EA’s decision CSV to inspect its scores.'}</p></article>`;
    }).join('');
    if(!keepPage)logPage=0;showLogs();
  }
  function manual(mode){
    ++generation;demoMode=mode;$('automatic').checked=false;$('db').hidden=true;$('asset').value='all';
    logs=[];renderDemo();
  }
  $('asset').onchange=()=>{logPage=0;showLogs()};
  $('clear').onclick=()=>{manual('cleared');showStatus('Cleared. Automatic refresh is off.')};
  $('example').onclick=()=>{
    manual('example');logs=savedExamples;renderDemo();
    showStatus('Synthetic example. Five scores were below cutoff. One passed the model and failed the minimum risk check.');
  };
  $('choose').onclick=()=>$('file').click();
  $('file').onchange=async e=>{
    const files=Array.from(e.target.files);e.target.value=''; if(!files.length)return;
    manual('import'); const mark=generation;
    try{
      if(files.length>8||files.some(f=>f.size>8*1024*1024))throw Error('Choose up to eight files of 8 MiB or less each.');
      const ids=new Set(files.map(f=>f.name.match(/_(\d+)_decisions\.csv$/i)?.[1]).filter(Boolean));
      if(ids.size>1)throw Error('Select logs from a single account.');
      const data=DemoCSV.combine(await Promise.all(files.map(async f=>{
        const b=new Uint8Array(await f.arrayBuffer());
        const enc=b[0]===255 && b[1]===254?'utf-16le':b[0]===254 && b[1]===255?'utf-16be':'utf-8';
        return DemoCSV.parse(new TextDecoder(enc,{fatal:true}).decode(b));
      })));
      if(mark!==generation)return;
      logs=data.rows;renderDemo();showStatus(`Local import · ${logs.length} decisions · ${data.duplicates} duplicates removed. Times use broker labels.`);
    }catch(err){if(mark===generation)showStatus('Import stopped. '+err.message,true)}
  };
  // Only the optional local runner serves /snapshot. Never send files to it.
  async function sync(){
    if(!local||busy)return;
    const mark=++generation;busy=true;$('sync').disabled=true;
    showStatus('Reading MT5 decision logs and local database status…');
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),7500);
    try{
      const response=await fetch('/snapshot',{cache:'no-store',credentials:'omit',redirect:'error',signal:controller.signal});
      if(!response.ok)throw Error('No local response.');
      const snap=await response.json();
      if(mark!==generation)return;
      const notes=[...snap.warnings], sets=[];
      for(const file of snap.csv){
        try{
          const item=DemoCSV.parse(file.text);
          if(item.kind!==file.kind)throw Error('Header does not match the instrument.');
          sets.push(item);
        }catch(err){notes.push(file.kind+' skipped. '+err.message)}
      }
      const data=DemoCSV.combine(sets);
      const preserve=demoMode==='local';logs=data.rows;demoMode='local';renderDemo(preserve);
      $('db').hidden=false;
      $('dbStatus').textContent=snap.health?'Database connected':'Connection unconfirmed';
      $('dbNote').textContent=[snap.error,snap.coverageScope==='all-sources'?'All sources and servers combined.':snap.coverageScope,'Times use broker labels.'].filter(Boolean).join(' ');
      $('dbRows').replaceChildren();
      for(const x of snap.coverage){
        const tr=document.createElement('tr');
        for(const v of [x.symbol,x.timeframe,x.count.toLocaleString('en-US'),lab(x.first),lab(x.last)]){
          const td=document.createElement('td');td.textContent=v;tr.appendChild(td);
        }
        $('dbRows').appendChild(tr);
      }
      if(!snap.coverage.length)$('dbRows').innerHTML='<tr><td colspan="5" class="empty">No coverage records available.</td></tr>';
      showStatus(['Local check at '+new Date(snap.checkedAt).toLocaleString()+' · '+data.rows.length+' decisions · '+data.duplicates+' duplicates removed.',...notes].join('\n'));
    }catch(err){
      if(mark!==generation)return;
      demoMode='failed';logs=[];renderDemo();$('db').hidden=true;
      showStatus('Could not refresh the local snapshot. Check that monitor.py is running, or import the files manually.',true);
    }finally{clearTimeout(timer);busy=false;$('sync').disabled=false}
  }
  if(local){
    $('localTag').textContent='Local monitor'; $('syncTools').hidden=false;
    $('hint').textContent='Automatic refresh reads the two decision CSVs on this Mac. A manual import pauses it.';
    $('sync').onclick=sync;
    $('automatic').onchange=()=>{if($('automatic').checked)sync()};
    setInterval(()=>{if($('automatic').checked&&!document.hidden&&!$('demo').hidden)sync()},30000);
  }
  $('goScope').onclick=()=>{$('scope').open=true;$('scope').scrollIntoView({block:'start'})};
  let coverageVersion=0;
  function coverage(info=null){
    const totalOriginal=cases.filter(r=>r.original==='target').length;
    const clear=totalOriginal+(info ? info.hits : D.otherClear);
    const uncertain=info ? info.missing.length : D.otherAmbiguous;
    $('resetCoverage').hidden=!info;
    $('checkStatus').dataset.error='false';
    $('checkStatus').textContent=info?
      info.checked+' of 107 additional entries checked · '+info.hits+' extra target hits · '+uncertain+' unknown. '+(info.failed?info.failed+' cases have a failed attempt in the files. ':'')+(uncertain?'Bounds count each unknown as a possible hit.':'All 153 entries have quote summaries.'):
      'Candle estimate only · '+clear+' to '+(clear+uncertain)+' possible hits. Import quote summaries to replace this estimate.';
    $('recallRows').innerHTML=rules.map(([id,name])=>{
      const n=cases.filter(r=>r[id]&&r.original==='target').length;
      const range=uncertain?pct(n/(clear+uncertain))+' – '+pct(n/clear):pct(n/clear);
      return '<tr><td>'+name+'</td><td>'+n+'</td><td>'+range+'</td></tr>';
    }).join('');
    $('missingCases').textContent=info && uncertain?'Missing case IDs · '+info.missing.join(', '):'';
  }
  $('resetCoverage').onclick=()=>{coverageVersion++;coverage()};
  $('loadSkipped').onclick=()=>$('skippedFile').click();
  $('skippedFile').onchange=async e=>{
    const files=Array.from(e.target.files);e.target.value='';if(!files.length)return;
    const version=++coverageVersion;
    try{
      if(files.length>120 || files.some(f=>f.size>262144))throw Error('Choose only exports from CheckEURUSDSkipped107.');
      const texts=await Promise.all(files.map(f=>f.text()));
      if(version===coverageVersion)coverage(QuoteCoverage.read(texts,D.missed));
    }catch(err){
      if(version!==coverageVersion)return;
      coverage();$('checkStatus').dataset.error='true';
      $('checkStatus').textContent='Import stopped. '+err.message+' Showing candle estimates only.';
    }
  };
  coverage();

  renderDemo();render();
})();
