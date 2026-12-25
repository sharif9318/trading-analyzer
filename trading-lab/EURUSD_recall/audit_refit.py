"""Read-only diagnostic for the 2026 refit. Report decision parity even on score drift."""
import json
import sys

import followthrough as f
from followthrough import np, pd


def main():
    d, m, h = f.inputs()
    X = f.context(d, m, h)
    path = f.targets.replay_bars(d, m)
    archived = pd.read_csv(f.OUT / 'followthrough.csv', float_precision='round_trip')
    report = json.loads((f.OUT / 'followthrough.json').read_text())
    opts, model, train, cal, ev = f.fit_and_lock(d, X, path, 2026)
    scores = f.score_models(X, train, d.iloc[train], cal)
    rf, lr = scores['RF2'][ev], scores['logistic'][ev]
    half = model.predict_proba(X.loc[ev, f.FEATURES])[:, 1]
    choices, *_ = f.targets.predict(2026, d, X, f.targets.augmented(d, m, X), path)
    move = f.targets.LEVELS[choices['move_scaled']]
    np.testing.assert_array_equal(archived.entry_seconds, d.entry.iloc[ev])
    delta = np.abs(rf - archived.rf2_score.to_numpy())
    print(f'RF2 scores outside 1e-10 tolerance: {(delta > 1e-10).sum()}/{len(ev)}. '
          f'Maximum absolute difference {delta.max():.12g}.')
    print('RF2 cutoffs, archived and refitted', report['calibration']['rf2_cut'],
          opts['calibration']['rf2_cut'])
    for label, cuts in [('Archived', report['calibration']), ('Refitted', opts['calibration'])]:
        selected = rf >= cuts['rf2_cut']
        agreement = selected & (lr >= cuts['agreement_cut'])
        frame = pd.DataFrame(dict(
            entry_seconds=d.entry.iloc[ev].to_numpy(), move_target_R=move,
            rf2=selected, agreement=agreement,
            expanded=agreement | (selected & (rf >= cuts['expanded_cut'])),
            take=selected & (half >= cuts['threshold'])))
        changed = {k: int((frame[k] != archived[k]).sum()) for k in frame}
        print(label, 'cutoffs, differences', changed)
        if any(changed.values()):
            return 'Decision or target mismatch. Keep the frozen ledger separate.'
        if f.quote_summary(frame, f.INP / 'targets46.csv') != report['quotes']:
            return 'Quote metrics differ from the archive.'
        print(label, 'cutoffs reproduce the four quote scorecards.')
    np.testing.assert_allclose(half, archived.score, rtol=0, atol=1e-10)
    if (delta > 1e-10).any():
        return 'RF2 scores differ. Exact reproduction failed.'
    return 0


if __name__ == '__main__':
    sys.exit(main())
