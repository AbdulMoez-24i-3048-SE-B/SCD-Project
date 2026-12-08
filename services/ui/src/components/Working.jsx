import { DIMS, FLOOR_DIMS, SHORT } from './viz.jsx';

// The arithmetic behind a verdict, using the same formulas as the verdict
// engine (services/verdict/verdict_engine/engine.py), so each number on the
// card can be checked by hand.

const n1 = (x) => Number(x.toFixed(1));
const n2 = (x) => Number(x.toFixed(2));

export function scoreTerms(v) {
  return DIMS.map((d) => {
    const s = v.scores.find((x) => x.dimension === d) || {};
    const w = v.weights[d] ?? 0;
    const score = s.score ?? null;
    return { d, score, w, pts: score === null ? null : (score * w) / 5 };
  });
}

function stopReason(v) {
  const failed = Object.entries(v.gates).find(([, st]) => st === 'fail');
  if (failed) return `No score: the run stopped at the ${failed[0]} gate.`;
  return 'No score: a dimension had no evidence, so the engine does not add up the rest.';
}

// One line under the score in the card's header
export function ScoreLine({ v }) {
  if (v.score === null) return <p className="formula small-formula">{stopReason(v)}</p>;
  const terms = scoreTerms(v);
  return (
    <p className="formula small-formula" data-testid="score-line">
      ({terms.map((t, i) => (
        <span key={t.d} title={`${SHORT[t.d]}: score ${t.score} times weight ${t.w}`}>
          {i > 0 && ' + '}{n1(t.score)}×{n1(t.w)}
        </span>
      ))}) ÷ 5 = {v.score}
    </p>
  );
}

// Full table for the weighted-score step
export function ScoreTable({ v }) {
  if (v.score === null) return <p className="muted">{stopReason(v)}</p>;
  const terms = scoreTerms(v);
  const total = terms.reduce((a, t) => a + t.pts, 0);
  return (
    <div className="working" data-testid="score-working">
      <h4>Score × weight ÷ 5, added up</h4>
      <table className="mini">
        <thead><tr><th>Dimension</th><th>Score</th><th>Weight</th><th>Points</th></tr></thead>
        <tbody>
          {terms.map((t) => (
            <tr key={t.d} className={v.weakest_dimension === t.d ? 'weakest' : ''}>
              <td>{SHORT[t.d]}</td><td>{n1(t.score)}</td><td>{n1(t.w)}</td><td>{n2(t.pts)}</td>
            </tr>
          ))}
          <tr className="total"><td>Total</td><td /><td>100</td><td>{n1(total)}</td></tr>
        </tbody>
      </table>
      {v.weakest_dimension && <p className="muted small">Weakest: {SHORT[v.weakest_dimension]}, the lowest score (a tie goes to the heavier weight).</p>}
    </div>
  );
}

export function confParts(v, nSources) {
  const mean = v.scores.reduce((a, s) => a + (s.confidence || 0), 0) / (v.scores.length || 1);
  const src = Math.min(1, nSources / 5);
  return { mean, src, total: 0.7 * mean + 0.3 * src };
}

export function ConfLine({ v, nSources, need }) {
  const c = confParts(v, nSources);
  return (
    <p className="formula small-formula" data-testid="conf-line">
      0.7 × {n2(c.mean)} mean scorer confidence + 0.3 × min(1, {nSources} sources ÷ 5) = {c.total.toFixed(2)}, needs {need}
    </p>
  );
}

const mark = (ok) => (ok ? 'pass' : 'fail');

export function EvidenceCheck({ g, r }) {
  const s = g.n_sources ?? 0;
  const p = g.n_platforms ?? 0;
  const needS = r.min_sources ?? 3;
  const needP = r.min_platforms ?? 2;
  return (
    <ul className="checks">
      <li className={mark(s >= needS)}>{s} sources {s >= needS ? '≥' : '<'} {needS} needed</li>
      <li className={mark(p >= needP)}>{p} platforms {p >= needP ? '≥' : '<'} {needP} needed</li>
    </ul>
  );
}

export function FeasibilityCheck({ card, g }) {
  const p = card.profile;
  const have = card.available_hours ?? 0;
  const need = g.estimated_hours ?? 0;
  return (
    <ul className="checks">
      {p && <li>Available: {p.hours_per_week} h a week × {p.weeks_available} weeks × team of {p.team_size} = {have} h</li>}
      <li className={mark(need <= have)}>Needed about {need} h {need <= have ? '≤' : '>'} {have} h available{need > have ? `, short by ${need - have} h` : `, ${have - need} h to spare`}</li>
    </ul>
  );
}

export function ThresholdCheck({ v }) {
  const t = v.thresholds;
  if (v.score === null) return null;
  const floorRows = FLOOR_DIMS.map((d) => {
    const s = (v.scores.find((x) => x.dimension === d) || {}).score;
    return { d, s, ok: s !== null && s !== undefined && s >= t.floor };
  });
  const floorOk = floorRows.every((f) => f.ok);
  return (
    <ul className="checks">
      <li className={mark(v.score >= t.T_go)}>{v.score} {v.score >= t.T_go ? '≥' : '<'} T_go {t.T_go}</li>
      <li className={mark(floorOk)}>Floor {t.floor} on the first five: {floorRows.map((f) => `${SHORT[f.d]} ${f.s ?? '-'}`).join(', ')}</li>
      {(v.score < t.T_go || !floorOk) && <li className={mark(v.score >= t.T_no)}>{v.score} {v.score >= t.T_no ? '≥' : '<'} T_no {t.T_no}, so {v.score >= t.T_no ? 'PIVOT' : 'NO-GO'}</li>}
    </ul>
  );
}

// When no single change gives a GO: the best each dimension could do alone
export function ReachTable({ v }) {
  if (v.score === null) return null;
  const t = v.thresholds;
  const rows = scoreTerms(v).map((x) => ({ ...x, best: v.score + (x.w * (5 - x.score)) / 5 }));
  return (
    <div className="working" data-testid="reach-table">
      <h4>Raising one dimension to 5</h4>
      <table className="mini">
        <thead><tr><th>Dimension</th><th>Now</th><th>Score with a 5</th></tr></thead>
        <tbody>
          {rows.map((x) => (
            <tr key={x.d}><td>{SHORT[x.d]}</td><td>{n1(x.score)}</td><td className={x.best >= t.T_go ? 'ok' : ''}>{n1(x.best)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">Each row is {v.score} + weight × (5 − score) ÷ 5. GO needs {t.T_go} and every one of the first five at {t.floor} or more.</p>
    </div>
  );
}
