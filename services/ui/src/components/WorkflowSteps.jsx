const VALIDATE = [
  { n: 1, title: 'Intake', what: 'Idea + profile; clarify if needed', mods: 'M1, M3', states: ['cache', 'intake', 'clarify'] },
  { n: 2, title: 'Evidence', what: 'Retrieve cards; scout on demand', mods: 'M6, M4, M5', states: ['evidence', 'deep_search'] },
  { n: 3, title: 'Scorers', what: '4 scorers in parallel, each with its own rubric', mods: 'M9 + M10', states: ['score'] },
  { n: 4, title: 'Features', what: 'Computed numbers from the evidence', mods: 'M6, M7', states: ['score'] },
  { n: 5, title: 'Verdict', what: 'Gates, weights, thresholds, confidence', mods: 'M11', states: ['verdict'] },
  { n: 6, title: 'Challenge', what: 'Skeptic objects; critic checks claims', mods: 'M8, M12', states: ['challenge'] },
  { n: 7, title: 'Stability', what: 'Sensitivity check and what-would-make-GO', mods: 'M11', states: ['challenge'] },
  { n: 8, title: 'Card', what: 'Verdict card; trace and cost recorded', mods: 'M1, M13', states: ['save', 'done'] },
];

const DISCOVER = [
  { n: 1, title: 'Request', what: 'Student sends profile and niche wish', mods: 'M1, M2', states: [] },
  { n: 2, title: 'Niches', what: 'Pick niches and trends that fit', mods: 'M7 + M6', states: ['niches'] },
  { n: 3, title: 'Ideator', what: 'Proposes ideas citing gap evidence', mods: 'M8', states: ['ideate'] },
  { n: 4, title: 'Gap Analyst', what: 'Adds complaints and missing features', mods: 'M8 + M6', states: ['gaps'] },
  { n: 5, title: 'Skeptic', what: 'Argues against each idea with evidence', mods: 'M8', states: ['skeptic'] },
  { n: 6, title: 'Critic', what: 'Keeps only objections backed by evidence', mods: 'M12', states: ['critic'] },
  { n: 7, title: 'Validate', what: 'Survivors go through the Validate workflow', mods: 'M9 to M11', states: ['validate'] },
  { n: 8, title: 'Result', what: 'Ranked ideas with verdict cards', mods: 'M1, M13', states: ['rank', 'done'] },
];

export const WORKFLOWS = { validate: VALIDATE, discover: DISCOVER };

export function stepStatus(kind, seen, current, finished) {
  const steps = WORKFLOWS[kind] || VALIDATE;
  const lastSeen = steps.reduce((idx, s, i) => (s.states.some((st) => seen.includes(st)) ? i : idx), finished ? steps.length - 1 : 0);
  return steps.map((s, i) => {
    if (finished) return 'done';
    if (s.states.includes(current)) return 'active';
    if (i < lastSeen || (i === 0 && kind === 'discover' && seen.length > 0)) return 'done';
    return 'todo';
  });
}

export default function WorkflowSteps({ kind = 'validate', seen = [], current = null, finished = false }) {
  const steps = WORKFLOWS[kind] || VALIDATE;
  const status = stepStatus(kind, seen, current, finished);
  return (
    <div className="workflow" aria-label={`${kind} workflow`}>
      <p className="eyebrow">{kind === 'discover' ? 'Discover workflow (Figure 2)' : 'Validate workflow (Figure 3)'}</p>
      <ol className="wf-steps">
        {steps.map((s, i) => (
          <li key={s.n} className={`wf-step wf-${status[i]}`} data-testid={`wf-${s.n}`}>
            <span className="wf-n">{s.n}</span>
            <strong>{s.title}</strong>
            <span className="wf-what">{s.what}</span>
            <span className="wf-mods">{s.mods}</span>
          </li>
        ))}
      </ol>
      <p className="muted wf-note">
        {kind === 'discover'
          ? 'Debate loop: steps 3 to 6 repeat up to 3 rounds; ideas the Skeptic defeats with evidence are dropped.'
          : 'The language model gives scores with evidence; only the Verdict Engine decides the verdict.'}
      </p>
    </div>
  );
}
