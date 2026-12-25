// This format is emitted by the bundled read-only MT5 script. No text fields contain commas.
(() => {
  'use strict';
  const header='case_id,entry_seconds,side,status,bars_attempted,history_error,ticks_seen,bid,ask,entry_ms,risk_pips,agreement,expanded,before_stop_mfe_R,stop_ms,stop_or_final_R,baseline_result,baseline_trigger_ms,move_target_R,move_result,payoff_target_R,payoff_result,fixed225_result,move_nominal_R';
  function check(x,msg){if(!x)throw Error(msg)}
  function read(texts,expected){
    const rows=new Map(), failed=new Set();
    check(texts.length>0 && texts.length<=120,'Choose one export or a group of up to 120 exports.');
    for(const text of texts){
      check(text.length<=256*1024,'Export too large.');
      const lines=text.replace(/^\ufeff/,'').trimEnd().split(/\r?\n/);
      check(lines.shift()===header && lines.length>0 && lines.length<=expected.length,'Expected the Skipped107 CSV header and at least one row.');
      const seen=new Set();
      for(const line of lines){
        const data=line.split(',');
        check(data.length===24,'Incomplete record. Retry after the export finishes.');
        const v=Object.fromEntries(header.split(',').map((k,i)=>[k,data[i]]));
        function n(k){
          check(/^-?\d+(\.\d+)?$/.test(v[k]) && Number.isFinite(Number(v[k])),'Missing or invalid '+k);
          return Number(v[k]);
        }
        const id=n('case_id'), r=expected[id-1];
        check(Number.isInteger(id)&&r&&!seen.has(id),'Unknown or repeated case ID.');
        seen.add(id);
        const reason='Check the export for skipped case '+id+'.';
        check(n('entry_seconds')===r.time && n('side')===r.sign && n('agreement')===0 && n('expanded')===0 &&
          n('move_target_R')===r.move && n('payoff_target_R')===r.payoff,reason);
        if(v.status!=='checked'){
          check(['history_unavailable','first_quote_late','bid_bar_mismatch','interrupted','invalid_quote','unordered_or_tied_quote'].includes(v.status),reason);
          failed.add(id);continue;
        }
        const start=r.time*1000, end=start+18000000, t=n('entry_ms'), stop=n('stop_ms'), trig=n('baseline_trigger_ms');
        const peak=n('before_stop_mfe_R'), mark=n('stop_or_final_R'), ask=n('ask'), bid=n('bid');
        const risk=Math.max(.75*r.atr,r.sign*((r.sign>0?ask:bid)-r.boundary));
        check(n('history_error')===0 && n('bars_attempted')===20 && Number.isInteger(n('ticks_seen')) &&
          n('ticks_seen')>=20 && n('ticks_seen')<=4000000 && Number.isSafeInteger(t) && t>=start && t<start+30000 &&
          bid===r.open && ask>bid && Math.abs(n('risk_pips')-risk*10000)<1e-7 && n('risk_pips')>0,reason);
        check(Number.isSafeInteger(stop)&&(!stop||(stop>=t&&stop<end))&&peak>=0&&mark<=peak+1e-9 &&
          Boolean(stop)===(mark<=-1+1e-10),reason);
        const outcome=tp=>peak>=tp-1e-10?'target':stop?'stop':'timeout';
        const base=outcome(1.5),move=outcome(r.move);
        check(v.baseline_result===base && v.move_result===move && v.payoff_result===outcome(r.payoff) && v.fixed225_result===outcome(2.25),reason);
        check(Number.isSafeInteger(trig) && (base==='timeout'?trig===0:base==='stop'?trig===stop:
          trig>=t && trig<end && (!stop||trig<stop)),reason);
        check(Math.abs(n('move_nominal_R')-(move==='target'?r.move:move==='stop'?-1:mark))<1e-8,reason);
        check(!rows.has(id)||rows.get(id).raw===line,'Conflicting checked exports for case '+id+'.');
        rows.set(id,{raw:line,outcome:base});
      }
    }
    const missing=expected.map((_,i)=>i+1).filter(id=>!rows.has(id));
    return {checked:rows.size,hits:[...rows.values()].filter(x=>x.outcome==='target').length,
            missing,failed:failed.size};
  }
  globalThis.QuoteCoverage=Object.freeze({read,header});
})();
