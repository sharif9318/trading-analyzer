/* Offline MT5 demo decision logs. The only output is a list of decisions.
   Paths, filenames, order tickets, sizes and account fields are never retained. */
(() => {
  'use strict';
  const schemas = {
    GOLD: 'model_id,entry_bar_seconds,first_seen_quote_ms,decision_quote_ms,direction,boundary,m15_atr14,breakout_atr,h1_ema_distance_atr,forest_score,cutoff,decision'.split(','),
    EURUSD: 'signal_bar,entry_bar,symbol,side,ref_high,ref_low,overshoot,h1_dist,m15_atr14,prob,cutoff,decision,reason,entry_price,stop_price,tp_price,lots,order_ticket'.split(',')
  };

  // Parse comma-separated fields with doubled quotes, CRLF or LF. Never echo
  // raw fields in an error. An invalid row rejects the whole import.
  function* records(input) {
    if (typeof input !== 'string' || !input.length || input.length > 8 * 1024 * 1024)
      throw Error('Provide a readable decision CSV of up to 8 MiB.');
    if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]/.test(input))
      throw Error('Unsupported text encoding. Save the CSV as UTF-8.');
    const s = input.replace(/^\ufeff/, '').replace(/\r\n?/g, '\n');
    let row = [], value = '', quoted = false, closed = false, count = 0;
    for (let i = 0; i <= s.length; i++) {
      const ch = i === s.length ? '\n' : s[i];
      if (value.length > 512 || row.length >= 18) throw Error('Oversized CSV record.');
      if (quoted) {
        if (ch !== '"') value += ch;
        else if (s[i + 1] === '"') { value += '"'; i++; }
        else { quoted = false; closed = true; }
      } else if (ch === ',' || ch === '\n') {
        row.push(value.trim());
        value = '';
        closed = false;
        if (ch === '\n') {
          if (row.length > 1 || row[0]) {
            if (++count > 50001) throw Error('Limit each import to 50,000 decisions.');
            yield row;
          }
          row = [];
        }
      } else if (closed || (ch === '"' && value)) {
        throw Error('Unexpected characters around CSV quotes.');
      } else if (ch === '"') quoted = true;
      else value += ch;
    }
    if (quoted) throw Error('Unclosed CSV quote.');
  }

  function normalize(kind, r, index) {
    const gold = kind === 'GOLD';
    function fail(field) { throw Error('Invalid ' + field + ' in decision record ' + index + '.'); }
    function probability(v) {
      if (!/^(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?$/i.test(v) || !(Number(v) <= 1))
        fail('score or cutoff');
      return Number(v);
    }
    function checkTime(ms) {
      if (!Number.isSafeInteger(ms) || ms < Date.UTC(2000, 0, 1) ||
          ms >= Date.UTC(2100, 0, 1) || ms % 900000 !== 0) fail('M15 timestamp');
      // Use UTC formatting to preserve broker bar labels across client time zones.
      return new Date(ms).toISOString().slice(0, 16).replace('T', ' ');
    }
    let time, side, model;
    if (gold) {
      if (!/^\d{9,10}$/.test(r.entry_bar_seconds)) fail('bar seconds');
      time = checkTime(Number(r.entry_bar_seconds) * 1000);
      const dir = r.direction.toLowerCase();
      if (dir !== 'long' && dir !== 'short') fail('direction');
      side = dir === 'long' ? 'BUY' : 'SELL';
      model = r.model_id;
      if (!/^G5-EMA-RF2-[A-Za-z0-9_-]{1,64}$/.test(model)) fail('GOLD model identifier');
    } else {
      if (r.symbol !== 'EURUSD') fail('instrument');
      time = r.entry_bar;
      if (!/^\d{4}-\d\d-\d\d \d\d:\d\d$/.test(time) ||
          checkTime(Date.parse(time.replace(' ', 'T') + ':00Z')) !== time) fail('entry bar');
      side = r.side.toUpperCase();
      if (side !== 'BUY' && side !== 'SELL') fail('side');
      model = 'EurUsdFadeRf2Demo';
    }
    const decision = r.decision.toUpperCase();
    if (decision !== 'SKIP' && decision !== 'TAKE')
      throw Error('Unsupported decision in record ' + index + '. This reader recognizes TAKE and SKIP.');
    // Only expose machine codes and numeric comparisons, never arbitrary log text.
    const raw = gold ? '' : r.reason;
    const reason = !raw || /^[A-Za-z][A-Za-z_0-9-]{0,63}(?:\([0-9.+<>= -]{1,60}\))?$/.test(raw)
      ? raw : 'DETAIL_HIDDEN';
    return {time, side, score: probability(gold ? r.forest_score : r.prob),
            cutoff: probability(r.cutoff), decision, reason, model};
  }

  function combine(results) {
    const unique = new Map();
    let duplicates = 0;
    for (const {kind, rows, duplicates: skipped} of results) {
      if (!Object.hasOwn(schemas, kind) || !Array.isArray(rows) ||
          !Number.isSafeInteger(skipped) || skipped < 0) throw Error('Invalid decision list.');
      duplicates += skipped;
      for (const r of rows) {
        const key = kind + ' ' + r.time;
        const entry = {...r, kind};
        if (!unique.has(key)) unique.set(key, entry);
        else {
          if (JSON.stringify(unique.get(key)) !== JSON.stringify(entry))
            throw Error('Conflicting decisions on the same M15 bar. Import one account and model at a time.');
          duplicates++;
        }
      }
    }
    const rows = [...unique.values()].sort((a,b) => b.time.localeCompare(a.time) || a.kind.localeCompare(b.kind));
    return {rows, duplicates};
  }

  function parse(text) {
    const source = records(text);
    const header = source.next().value;
    const kind = Object.keys(schemas).find(k => header && schemas[k].length === header.length &&
      schemas[k].every(key => header.includes(key)));
    if (!kind) throw Error('Expected a Gold5ForestEmaDemo or EurUsdFadeRf2Demo decision CSV with a header.');
    const data = [];
    for (const row of source) {
      if (row.length !== header.length) throw Error('Wrong field count in decision record ' + (data.length+1) + '.');
      data.push(normalize(kind, Object.fromEntries(header.map((k,i) => [k,row[i]])), data.length+1));
    }
    const {rows, duplicates} = combine([{kind, rows: data, duplicates: 0}]);
    return {kind, rows: rows.map(({kind: _, ...row}) => row), duplicates};
  }
  globalThis.DemoCSV = Object.freeze({parse, combine});
})();
