import { TraceLink } from './TraceDrawer.jsx';

const DIMS = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];
const FLOOR_DIMS = DIMS.slice(0, 5);
const SHORT = {
  demand_pain: 'Demand',
  competition: 'Competition',
  differentiation: 'Differentiation',
  feasibility: 'Feasibility',
  risk: 'Risk',
  learning: 'Learning',
};
const OUTCOME_TEXT = { GO: 'GO', PIVOT: 'PIVOT', 'NO-GO': 'NO-GO', INSUFFICIENT_EVIDENCE: 'INSUFFICIENT EVIDENCE' };

const fmt = (n, d = 2) => (n === null || n === undefined ? '-' : Number(n.toFixed(d)).toString());
const isAbstained = (s) => s.score === null || !s.evidence_ids || s.evidence_ids.length === 0;

export function decisionPath(card) {
  const v = card.verdict;
  const g = card.gate_inputs || {};
  const r = v.rules || {};
  const minS = r.min_sources ?? 3;
  const minP = r.min_platforms ?? 2;
  const minC = r.min_confidence ?? 0.5;
  const override = r.differentiation_override ?? 3;
  const diff = (v.scores.find((s) => s.dimension === 'differentiation') || {}).score;
  const blockers = g.risk_blockers || [];
  const steps = [];
  const gates = [
    ['evidence', 'Evidence gate: 3+ sources, 2+ platforms?',
      `${g.n_sources ?? '?'} cited sources on ${g.n_platforms ?? '?'} platforms (needs ${minS} on ${minP})`,
      'INSUFFICIENT_EVIDENCE', 'says so, does not guess'],
    ['feasibility', "Feasibility gate: fits student's hours?",
      `about ${g.estimated_hours ?? '?'} h needed, ${card.available_hours ?? '?'} h available`,
      'NO-GO', 'too big for this student'],
    ['risk', 'Risk gate: no legal or safety blocker?',
      blockers.length ? blockers.join('; ') : 'no blocker found', 'NO-GO', 'blocker is named'],
    ['duplicate', 'Duplicate gate: no same-user clone?',
      g.duplicate_product
        ? `${g.duplicate_product} covers the same core features; differentiation ${diff ?? '-'} (passes at ${override}+)`
        : 'no same-user clone found',
      'NO-GO', 'existing product named'],
  ];
  for (const [key, title, detail, outcome, why] of gates) {
    const state = v.gates[key] || 'not_checked';
    steps.push({ key, title, detail, state });
    if (state === 'fail') {
      steps.push({ key: `${key}-out`, outcome, why });
      return steps;
    }
  }
  const abstained = v.scores.filter(isAbstained).map((s) => s.dimension);
  steps.push({
    key: 'six',
    title: 'Six scored dimensions?',
    detail: abstained.length
      ? `no evidence to cite for ${abstained.map((d) => SHORT[d]).join(', ')}`
      : 'all six dimensions scored with evidence ids',
    state: abstained.length ? 'fail' : 'pass',
  });
  if (abstained.length) {
    steps.push({ key: 'six-out', outcome: 'INSUFFICIENT_EVIDENCE', why: 'says so, does not guess' });
    return steps;
  }
  steps.push({ key: 'score', title: 'Weighted score (0 to 100) from profile weights', detail: `${fmt(v.score, 1)} out of 100`, state: 'info' });
  const confOk = v.confidence >= minC - 1e-9;
  steps.push({ key: 'conf', title: 'Overall confidence high enough?', detail: `${fmt(v.confidence)} (needs ${minC})`, state: confOk ? 'pass' : 'fail' });
  if (!confOk) {
    steps.push({ key: 'conf-out', outcome: 'INSUFFICIENT_EVIDENCE', why: 'confidence too low' });
    return steps;
  }
  const t = v.thresholds;
  const breaches = FLOOR_DIMS.filter((d) => {
    const s = v.scores.find((x) => x.dimension === d);
    return s && s.score < t.floor;
  });
  const goOk = v.verdict === 'GO';
  steps.push({
    key: 'go',
    title: 'Score >= T_go and no dimension below floor?',
    detail: `${fmt(v.score, 1)} vs T_go ${t.T_go}; ${breaches.length ? `below floor ${t.floor}: ${breaches.map((d) => SHORT[d]).join(', ')}` : `no score below floor ${t.floor}`}`,
    state: goOk ? 'pass' : 'fail',
  });
  if (!goOk) {
    const pivot = v.verdict === 'PIVOT';
    steps.push({ key: 'tno', title: 'Score >= T_no?', detail: `${fmt(v.score, 1)} vs T_no ${t.T_no}`, state: v.score >= t.T_no ? 'pass' : 'fail' });
    steps.push({
      key: 'tno-out',
      outcome: v.verdict,
      why: pivot ? `name the weakest dimension: ${SHORT[v.weakest_dimension] || v.weakest_dimension}` : 'score too low',
    });
    return steps;
  }
  const flipped = v.sensitivity.flipped > 0;
  steps.push({
    key: 'sens',
    title: 'Sensitivity check',
    detail: `weights +/- ${Math.round((r.weight_shift ?? 0.2) * 100)}%, least confident score +/- ${r.score_shift ?? 1}: ${v.sensitivity.flipped} of ${v.sensitivity.runs} runs flip`,
    state: flipped ? 'warn' : 'pass',
    yes: 'holds',
    no: 'flips',
  });
  steps.push({ key: 'sens-out', outcome: 'GO', why: flipped ? 'BORDERLINE: show what flips it' : 'stable verdict', borderline: flipped });
  return steps;
}

export function ChallengeWorking({ card }) {
  const before = card.verdict_before_challenge;
  if (!before) return null;
  const v = card.verdict;
  const changed = DIMS.map((d) => {
    const a = before.scores.find((x) => x.dimension === d);
    const b = v.scores.find((x) => x.dimension === d);
    return { d, a, b };
  }).filter(({ a, b }) => a && b && (a.score !== b.score || a.confidence !== b.confidence));
  return (
    <div className="working" data-testid="challenge-working">
      <h4>Challenge</h4>
      <p className="formula">
        Before: {OUTCOME_TEXT[before.verdict]} {before.score ?? '-'}; after: {OUTCOME_TEXT[v.verdict]} {v.score ?? '-'}
      </p>
      {changed.length > 0 ? (
        <ul className="plain">
          {changed.map(({ d, a, b }) => (
            <li key={d}>{SHORT[d]}: score {a.score} to {b.score}, confidence {fmt(a.confidence)} to {fmt(b.confidence)}</li>
          ))}
        </ul>
      ) : <p className="muted">No objection was accepted, so no score changed.</p>}
      <p className="muted">Each accepted objection lowers its score by {(v.rules || {}).score_penalty ?? 0.5} (at most {(v.rules || {}).max_penalty ?? 1}) and its confidence by 0.1.</p>
    </div>
  );
}

export function RunFacts({ card }) {
  const v = card.verdict;
  const p = card.profile;
  const intake = card.intake || {};
  const ev = card.evidence_retrieved;
  return (
    <div className="working" data-testid="run-facts">
      <h4>Inputs and versions</h4>
      <dl className="kv">
        {p && <div><dt>Profile</dt><dd>{p.goal}, {p.hours_per_week} h/week x {p.weeks_available} weeks x team {p.team_size} = {card.available_hours} h; compute {p.compute}</dd></div>}
        {intake.customer && <div><dt>Customer (intake)</dt><dd>{intake.customer}</dd></div>}
        {intake.core_features && intake.core_features.length > 0 && <div><dt>Core features</dt><dd>{intake.core_features.join('; ')}</dd></div>}
        {ev && <div><dt>Evidence retrieved</dt><dd>{ev.cards} cards from {ev.platforms.join(', ') || '-'}{card.deep_searched ? '; live search ran' : ''}</dd></div>}
        {Object.entries(v.versions || {}).map(([k, val]) => <div key={k}><dt>{k.replace('_', ' ')}</dt><dd><code>{val}</code></dd></div>)}
        {card.run_id && <div><dt>Run</dt><dd><TraceLink runId={card.run_id}>{card.run_id}: trace and cost</TraceLink></dd></div>}
      </dl>
    </div>
  );
}
