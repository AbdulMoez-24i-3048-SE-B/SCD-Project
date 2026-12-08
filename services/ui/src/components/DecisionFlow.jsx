import Icon from './Icon.jsx';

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

function Step({ step }) {
  if (step.outcome) {
    return (
      <li className={`flow-out v-${step.outcome}`} data-testid="flow-outcome">
        <strong>{OUTCOME_TEXT[step.outcome]}{step.borderline ? ', BORDERLINE' : ''}</strong>
        <span>{step.why}</span>
      </li>
    );
  }
  const label = step.state === 'pass' ? (step.yes || 'yes') : ['fail', 'warn'].includes(step.state) ? (step.no || 'no') : null;
  return (
    <li className={`flow-step s-${step.state}`}>
      <span className="flow-icon"><Icon name={step.state === 'fail' ? 'cross' : step.state === 'pass' ? 'check' : 'dot'} size={13} /></span>
      <div className="grow">
        <strong>{step.title}</strong>
        <span className="muted">{step.detail}</span>
      </div>
      {label && <em className="flow-answer">{label}</em>}
    </li>
  );
}

function WeightedWorking({ v }) {
  const rows = DIMS.map((d) => {
    const s = v.scores.find((x) => x.dimension === d);
    const w = v.weights[d];
    return { d, w, s: s ? s.score : null, ws: s && s.score !== null ? w * s.score : null };
  });
  const total = rows.reduce((a, r) => a + (r.ws || 0), 0);
  return (
    <div className="working" data-testid="weighted-working">
      <h4>Weighted score</h4>
      <table className="mini">
        <thead><tr><th>Dimension</th><th>Weight</th><th>Score</th><th>Weight x score</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.d}><td>{SHORT[r.d]}</td><td>{r.w}</td><td>{r.s ?? '-'}</td><td>{r.ws === null ? '-' : fmt(r.ws, 1)}</td></tr>
          ))}
          <tr className="total"><td>Sum</td><td>{rows.reduce((a, r) => a + r.w, 0)}</td><td /><td>{fmt(total, 1)}</td></tr>
        </tbody>
      </table>
      <p className="formula">{fmt(total, 1)} / 5 = <strong>{fmt(total / 5, 1)}</strong> out of 100</p>
    </div>
  );
}

function ConfidenceWorking({ v, g }) {
  const mean = v.scores.reduce((a, s) => a + s.confidence, 0) / v.scores.length;
  const n = g.n_sources ?? 0;
  const srcTerm = Math.min(1, n / 5);
  const min = (v.rules || {}).min_confidence ?? 0.5;
  return (
    <div className="working" data-testid="confidence-working">
      <h4>Confidence</h4>
      <p className="formula">0.7 x mean dimension confidence + 0.3 x min(1, sources / 5)</p>
      <p className="formula">
        0.7 x {fmt(mean)} + 0.3 x min(1, {n} / 5) = {fmt(0.7 * mean)} + {fmt(0.3 * srcTerm)} = <strong>{fmt(0.7 * mean + 0.3 * srcTerm)}</strong>
      </p>
      <p className="muted">Below {min} the verdict is INSUFFICIENT EVIDENCE.</p>
    </div>
  );
}

function ThresholdWorking({ v }) {
  const t = v.thresholds;
  return (
    <div className="working" data-testid="threshold-working">
      <h4>Thresholds and floor</h4>
      <p className="formula">GO at {t.T_go} or more with no score below {t.floor} on the first five dimensions; PIVOT from {t.T_no}; NO-GO below {t.T_no}.</p>
      <ul className="floor">
        {FLOOR_DIMS.map((d) => {
          const s = v.scores.find((x) => x.dimension === d);
          const ok = s && s.score !== null && s.score >= t.floor;
          return <li key={d} className={ok ? 'floor-ok' : 'floor-bad'}>{SHORT[d]} {s && s.score !== null ? s.score : '-'} {ok ? '>=' : '<'} {t.floor}</li>;
        })}
      </ul>
    </div>
  );
}

function ChallengeWorking({ card }) {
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

function RunFacts({ card }) {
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
        {card.run_id && <div><dt>Run</dt><dd><a href={`/runs/${card.run_id}/trace`}>{card.run_id}: trace and cost</a></dd></div>}
      </dl>
    </div>
  );
}

export default function DecisionFlow({ card }) {
  const v = card.verdict;
  const steps = decisionPath(card);
  const scored = v.score !== null && v.scores.every((s) => !isAbstained(s));
  return (
    <section className="vsec how" aria-label="how this verdict was decided">
      <h3>How this verdict was decided</h3>
      <p className="muted">The path through the decision flow (Description Figure 4). Gates come first; only an idea that passes every gate is scored.</p>
      <ol className="flow" data-testid="decision-flow">
        <li className="flow-start">Idea + profile + six scored dimensions</li>
        {steps.map((s) => <Step key={s.key} step={s} />)}
      </ol>
      <div className="workings">
        {scored && <WeightedWorking v={v} />}
        {scored && <ConfidenceWorking v={v} g={card.gate_inputs || {}} />}
        {scored && <ThresholdWorking v={v} />}
        <ChallengeWorking card={card} />
        <RunFacts card={card} />
      </div>
    </section>
  );
}
