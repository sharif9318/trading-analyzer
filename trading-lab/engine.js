/* Historical arithmetic, independent of the DOM. All times are broker labels. */
(() => {
  'use strict';
  const rules = [
    ['rf2','Forest'], ['agreement','Agreement'], ['expanded','Expanded'], ['take','Follow-through']
  ];
  const exits = {
    move:'Move-scaled', '1.50':'Fixed 1.50R', '0.75':'Fixed 0.75R', '1.00':'Fixed 1.00R',
    '1.25':'Fixed 1.25R', '1.75':'Fixed 1.75R', '2.00':'Fixed 2.00R',
    '2.25':'Fixed 2.25R', '2.50':'Fixed 2.50R', payoff:'Payoff model'
  };
  function replay(cases,rule,exit,stop,extra) {
    if (!rules.some(a => a[0]===rule) || !Object.hasOwn(exits,exit) ||
        !['nominal','quote'].includes(stop) || !Number.isFinite(extra) || extra<0 || extra>1)
      throw Error('Check the scenario inputs.');
    const target = r => exit==='move' ? r.move : exit==='payoff' ? r.payoff : Number(exit);
    let total=0,peak=0,maxDD=0,wins=0,losses=0,gain=0,pain=0;
    let last=0;
    const rows=cases.map(r=>{
      if (r.time<=last || !Number.isFinite(r.peak) || r.peak<0 ||
          !Number.isFinite(r.endR) || !Number.isFinite(target(r)) || typeof r[rule]!=='boolean')
        throw Error('Invalid case data or order.');
      last=r.time;
      const tp=target(r), kept=r[rule];
      const outcome=r.peak>=tp-1e-10 ? 'target' : r.stopTime ? 'stop' : 'timeout';
      const gross=outcome==='target'?tp:outcome==='stop' && stop==='nominal'?-1:r.endR;
      const net=gross-extra;
      if(kept){
        total+=net; peak=Math.max(peak,total); maxDD=Math.max(maxDD,peak-total);
        gain+=Math.max(0,net); pain+=Math.max(0,-net);
        wins+=Number(outcome==='target'); losses+=Number(outcome==='stop');
      }
      return {...r,tp,kept,outcome,gross,net,total};
    });
    const selected=rows.filter(r=>r.kept), n=selected.length;
    const correct=selected.filter(r=>r.original==='target').length;
    const possible=rows.filter(r=>r.original==='target').length;
    return {rows,rule,n,total,maxDD,wins,losses,timeouts:n-wins-losses,
      pf:pain?gain/pain:null, mean:n?total/n:null, correct,possible,
      precision:n?correct/n:null, recall:possible?correct/possible:null};
  }
  globalThis.Replay=Object.freeze({rules,exits,replay});
})();
