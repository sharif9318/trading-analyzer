'use strict';
// Offline input for the recovery evaluator. Quote outcomes only enter after selection.
const { readExports, skippedRows, snapshot } = require('./report-153.cjs');

function recoveryQuotes(texts, withRisk = false) {
  const { cases, missed } = snapshot();
  const { rows, missing } = skippedRows(texts, missed);
  if (missing.length || rows.length !== 107 || cases.length !== 46) {
    throw Error('Recovery requires all 107 checked skipped cases. Unresolved: ' + missing.length);
  }

  const all = [...cases, ...rows].sort((a, b) => a.time - b.time);
  // Use the engine's per-entry gross R for every case, including RF2 rejects.
  // The evaluator applies the extra per-trade cost only to selected entries.
  const fixed = Replay.replay(all, 'rf2', '1.50', 'quote', 0).rows;
  const scaled = Replay.replay(all, 'rf2', 'move', 'quote', 0).rows;
  return all.map((row, i) => {
    const { time, side, rf2, move, payoff, original } = row;
    if (fixed[i].outcome !== original) throw Error('Original 1.5R outcome mismatch.');
    if (withRisk && !(Number.isFinite(row.risk) && row.risk > 0)) throw Error('Invalid quote risk.');
    return {
      time, side, rf2, agreement: rf2 && row.agreement, expanded: rf2 && row.expanded,
      move, payoff, original, fixedR: fixed[i].gross, scaledR: scaled[i].gross,
      ...(withRisk ? { risk_pips: row.risk } : {})
    };
  });
}

if (require.main === module) {
  try {
    const withRisk = process.argv[2] === '--with-risk';
    const texts = readExports(process.argv.slice(withRisk ? 3 : 2));
    process.stdout.write(JSON.stringify(recoveryQuotes(texts, withRisk)) + '\n');
  } catch (err) {
    console.error(err.code ? 'Unable to read the dashboard or a Skipped107 export.' : err.message);
    process.exitCode = 1;
  }
}
module.exports = { recoveryQuotes };
