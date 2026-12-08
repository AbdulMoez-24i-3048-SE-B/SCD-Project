import { useState } from 'react';
import { reducedMotion } from './viz.jsx';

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
  const activeIdx = steps.findIndex((s) => s.states.includes(current));
  return steps.map((s, i) => {
    if (finished) return 'done';
    if (s.states.includes(current)) return 'active';
    if (activeIdx >= 0 && i > activeIdx) return 'todo';
    if (i < lastSeen || (i === 0 && kind === 'discover' && seen.length > 0)) return 'done';
    return 'todo';
  });
}

const GAP = 108;
const X0 = 54;
const Y = 76;
const R = 22;

// Figure 3 / Figure 2 drawn as a wired pipeline. Each tool call sends a pulse
// along the wire into the step that is running, so progress is visible without
// reading the call log. Selecting a step shows what it does and its calls.
export default function WorkflowSteps({ kind = 'validate', seen = [], current = null, finished = false, calls = [], rounds = 0 }) {
  const steps = WORKFLOWS[kind] || VALIDATE;
  const status = stepStatus(kind, seen, current, finished);
  const activeIdx = status.indexOf('active');
  const [picked, setPicked] = useState(null);
  const shown = picked ?? (activeIdx >= 0 ? activeIdx : null);
  const doneUpTo = finished ? steps.length - 1 : Math.max(activeIdx, status.lastIndexOf('done'));
  const W = X0 * 2 + GAP * (steps.length - 1);
  const cx = (i) => X0 + GAP * i;
  const target = activeIdx >= 0 ? activeIdx : null;
  const scorerIdx = kind === 'validate' ? 2 : -1;
  const scorerCalls = calls.filter((c) => c.step === 'score').length;
  const stepCalls = (i) => calls.filter((c) => steps[i].states.includes(c.step));
  const motion = !reducedMotion();

  function choose(i) {
    setPicked(picked === i ? null : i);
  }

  return (
    <div className="workflow pipe" aria-label={`${kind} workflow`}>
      <p className="pipe-title">{kind === 'discover' ? 'Discover workflow, Figure 2' : 'Validate workflow, Figure 3'}</p>
      <svg viewBox={`0 0 ${W} ${scorerIdx >= 0 ? 162 : (kind === 'discover' ? 166 : 136)}`} className="pipe-svg" role="group">
        <line x1={cx(0)} y1={Y} x2={cx(steps.length - 1)} y2={Y} className="p-wire" />
        {doneUpTo > 0 && (
          <line x1={cx(0)} y1={Y} x2={cx(doneUpTo)} y2={Y} className="p-wire lit" />
        )}
        {kind === 'discover' && (
          <g className={`p-loop${rounds > 0 ? ' on' : ''}`}>
            <path d={`M${cx(5)} ${Y + R + 4} C${cx(5)} ${Y + 64}, ${cx(2)} ${Y + 64}, ${cx(2)} ${Y + R + 4}`} className="p-loop-path" markerEnd="url(#p-arrow)" />
            <text x={(cx(2) + cx(5)) / 2} y={Y + 74} className="p-loop-text" data-testid="debate-rounds">
              debate round {Math.min(Math.max(rounds, 1), 3)} of up to 3
            </text>
          </g>
        )}
        <defs>
          <marker id="p-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" className="p-arrow" />
          </marker>
        </defs>
        {scorerIdx >= 0 && (
          <g className="p-scorers" aria-label={`${Math.min(scorerCalls, 4)} of 4 scorers reported`}>
            {[0, 1, 2, 3].map((k) => {
              const sx = cx(scorerIdx) - 39 + k * 26;
              const on = scorerCalls > k || status[scorerIdx] === 'done';
              return (
                <g key={k}>
                  <line x1={cx(scorerIdx)} y1={Y + R} x2={sx} y2={136} className={`p-branch${on ? ' lit' : ''}`} />
                  <circle cx={sx} cy={141} r="7" className={`p-sub${on ? ' on' : ''}`} />
                </g>
              );
            })}
          </g>
        )}
        {motion && target !== null && calls.length > 0 && (
          <circle key={calls.length} r="5" className="pulse">
            <animateMotion dur="0.7s" fill="freeze" path={`M${cx(Math.max(target - 1, 0))} ${Y} L${cx(target)} ${Y}`} />
            <animate attributeName="opacity" values="1;1;0" keyTimes="0;0.8;1" dur="0.7s" fill="freeze" />
          </circle>
        )}
        {steps.map((s, i) => (
          <g
            key={s.n}
            className={`p-node p-${status[i]}${shown === i ? ' sel' : ''}`}
            data-testid={`wf-${s.n}`}
            transform={`translate(${cx(i)} ${Y})`}
            role="button"
            tabIndex={0}
            aria-label={`Step ${s.n}, ${s.title}, ${status[i]}`}
            onClick={() => choose(i)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), choose(i))}
          >
            {status[i] === 'active' && <circle r={R + 6} className="p-halo" />}
            <circle r={R} className="p-dot" />
            <text y="5" className="p-num">{status[i] === 'done' ? '\u2713' : s.n}</text>
            <text y={-R - 10} className="p-label">{s.title}</text>
          </g>
        ))}
      </svg>
      {shown !== null && (
        <div className="pipe-detail" data-testid="wf-detail" key={shown}>
          <strong>{steps[shown].n}. {steps[shown].title}</strong>
          <span>{steps[shown].what}</span>
          <span className="muted">Modules {steps[shown].mods}</span>
          {stepCalls(shown).length > 0 && (
            <ul className="calls">
              {stepCalls(shown).slice(-6).map((c, k) => (
                <li key={k}><code>{c.agent}</code> called <code>{c.tool}</code></li>
              ))}
            </ul>
          )}
        </div>
      )}
      <p className="muted wf-note">
        {kind === 'discover'
          ? 'Steps 3 to 6 repeat for up to 3 rounds; ideas the Skeptic defeats with evidence are dropped.'
          : 'The language model gives scores with evidence; only the Verdict Engine decides the verdict.'}
      </p>
    </div>
  );
}
