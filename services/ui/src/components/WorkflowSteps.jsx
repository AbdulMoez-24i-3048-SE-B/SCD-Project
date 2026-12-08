import { GlowRun, reducedMotion } from './viz.jsx';

const VALIDATE = [
  { n: 1, title: 'Intake', what: 'Idea + profile; clarify if needed', mods: 'M1, M3', long: 'You describe the idea and your profile goes with it. If the customer or the scope is unclear, the run stops and asks you one short question instead of guessing. A verdict already made for the same idea, profile and rubrics is reused from the cache.', states: ['cache', 'intake', 'clarify'] },
  { n: 2, title: 'Evidence', what: 'Retrieve cards; scout on demand', mods: 'M6, M4, M5', long: 'The knowledge base is searched by keywords and by meaning, and the best cards come back with evidence ids. If there are fewer than 3 sources on 2 platforms, scouts search GitHub, Hacker News and Product Hunt live, once.', states: ['evidence', 'deep_search'] },
  { n: 3, title: 'Scorers', what: '4 scorers in parallel, each with its own rubric', mods: 'M9 + M10', long: 'Demand, competition, feasibility and risk are scored at the same time, each by its own rubric. Every score must cite evidence ids; a scorer with nothing to cite abstains rather than guess.', states: ['score'] },
  { n: 4, title: 'Features', what: 'Computed numbers from the evidence', mods: 'M6, M7', long: 'Plain numbers are worked out from the cards, such as how many people complain, how many products already exist and how fast the niche is growing. The scorers see these next to the quotes.', states: ['score'] },
  { n: 5, title: 'Verdict', what: 'Gates, weights, thresholds, confidence', mods: 'M11', long: 'A rule engine, not a language model, decides. Four gates come first; then the scores are weighted by your profile, checked for confidence and compared with the GO and NO-GO thresholds.', states: ['verdict'] },
  { n: 6, title: 'Challenge', what: 'Skeptic objects; critic checks claims', mods: 'M8, M12', long: 'The Skeptic argues against the scores using evidence. The critic keeps only objections whose evidence really says so, and the verdict is worked out again with the ones that hold.', states: ['challenge'] },
  { n: 7, title: 'Stability', what: 'Sensitivity check and what-would-make-GO', mods: 'M11', long: 'For a GO, the weights are nudged a few times to see whether the verdict flips. For any verdict, the engine looks for the smallest change that would make it a stable GO.', states: ['challenge'] },
  { n: 8, title: 'Card', what: 'Verdict card; trace and cost recorded', mods: 'M1, M13', long: 'You get the verdict card with the reasons and the evidence behind each score. Every step, model call, token and cent of the run is in the trace.', states: ['save', 'done'] },
];

const DISCOVER = [
  { n: 1, title: 'Request', what: 'Student sends profile and niche wish', mods: 'M1, M2', long: 'You ask for ideas, optionally naming a niche. Your skills, hours, team and goal decide what counts as a good fit.', states: [] },
  { n: 2, title: 'Niches', what: 'Pick niches and trends that fit', mods: 'M7 + M6', long: 'Niches are clusters of cards with a trend over time. The ones that match your interests and are growing or steady are picked to work in.', states: ['niches'] },
  { n: 3, title: 'Ideator', what: 'Proposes ideas citing gap evidence', mods: 'M8', long: 'The Ideator suggests project ideas for those niches. Each idea has to point at evidence of a gap: a complaint, a missing feature or an unanswered request.', states: ['ideate'] },
  { n: 4, title: 'Gap Analyst', what: 'Adds complaints and missing features', mods: 'M8 + M6', long: 'The Gap Analyst looks for more of what users say is missing in the niche and attaches it to the ideas, with evidence ids.', states: ['gaps'] },
  { n: 5, title: 'Skeptic', what: 'Argues against each idea with evidence', mods: 'M8', long: 'The Skeptic tries to knock each idea down: an existing free product, no real demand, too big for your hours. Every objection must cite evidence.', states: ['skeptic'] },
  { n: 6, title: 'Critic', what: 'Keeps only objections backed by evidence', mods: 'M12', long: 'The critic checks each objection against the cards it cites and drops the ones the evidence does not support. Ideas with a fatal objection that holds are dropped. The debate repeats up to 3 rounds.', states: ['critic'] },
  { n: 7, title: 'Validate', what: 'Survivors go through the Validate workflow', mods: 'M9 to M11', long: 'Every idea that survives the debate is scored and judged exactly like an idea you typed in yourself.', states: ['validate'] },
  { n: 8, title: 'Result', what: 'Ranked ideas with verdict cards', mods: 'M1, M13', long: 'The survivors are ranked by verdict and score, each with its card. The dropped ideas are listed with the evidence that sank them.', states: ['rank', 'done'] },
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

function walkStatus(i, picked) {
  if (i === picked) return 'active';
  return i < picked ? 'done' : 'todo';
}

// The validators service runs these four scorers in parallel inside one call
const SCORER_GROUPS = [['demand', 'D'], ['competition', 'C'], ['feasibility', 'F'], ['risk', 'R']];

const GAP = 108;
const X0 = 54;
const Y = 76;
const R = 22;

// Figure 3 / Figure 2 drawn as a wired pipeline. Each tool call sends a pulse
// along the wire into the step that is running. In demo mode (before a run)
// a pulse loops along the whole line to show the order of the steps.
export default function WorkflowSteps({ kind = 'validate', seen = [], current = null, finished = false, calls = [], rounds = 0, picked = null, onPick, demo = false, walk = false, cachedScorers = [] }) {
  const steps = WORKFLOWS[kind] || VALIDATE;
  let status = demo ? steps.map(() => 'todo') : stepStatus(kind, seen, current, finished);
  if (walk && picked !== null) status = steps.map((_, i) => walkStatus(i, picked));
  const activeIdx = status.indexOf('active');
  const doneUpTo = finished ? steps.length - 1 : Math.max(activeIdx, status.lastIndexOf('done'));
  const W = X0 * 2 + GAP * (steps.length - 1);
  const cx = (i) => X0 + GAP * i;
  const target = activeIdx >= 0 ? activeIdx : null;
  const scorerIdx = kind === 'validate' ? 2 : -1;
  const motion = !reducedMotion();
  const HEIGHT = { validate: 172, discover: 166 };
  const H = HEIGHT[kind] || 136;
  const SCORER_STATE = { done: 'all four reported', active: 'running in parallel' };
  const pick = (i) => onPick && onPick(i);

  return (
    <div className={`workflow pipe${demo ? ' demo' : ''}`} aria-label={`${kind} workflow`}>
      <p className="pipe-title">{kind === 'discover' ? 'Discover workflow, Figure 2' : 'Validate workflow, Figure 3'}</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="pipe-svg" aria-label={`${steps.length} workflow steps`}>
        <defs>
          <marker id="p-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M0 0 L10 5 L0 10 z" className="p-arrow" />
          </marker>
        </defs>
        <line x1={cx(0)} y1={Y} x2={cx(steps.length - 1)} y2={Y} className="p-wire" />
        {doneUpTo > 0 && <line x1={cx(0)} y1={Y} x2={cx(doneUpTo)} y2={Y} className="p-wire lit" />}
        {kind === 'discover' && (
          <g className={`p-loop${rounds > 0 ? ' on' : ''}`}>
            <path d={`M${cx(5)} ${Y + R + 4} C${cx(5)} ${Y + 64}, ${cx(2)} ${Y + 64}, ${cx(2)} ${Y + R + 4}`} className="p-loop-path" markerEnd="url(#p-arrow)" />
            <text x={(cx(2) + cx(5)) / 2} y={Y + 74} className="p-loop-text" data-testid="debate-rounds">
              {demo ? 'debate repeats up to 3 rounds' : `debate round ${Math.min(Math.max(rounds, 1), 3)} of up to 3`}
            </text>
          </g>
        )}
        {scorerIdx >= 0 && (
          <g className={`p-scorers s-${status[scorerIdx]}`} aria-label={`scorers: ${SCORER_STATE[status[scorerIdx]] || 'not started'}`}>
            {SCORER_GROUPS.map(([g, label], k) => {
              const sx = cx(scorerIdx) - 39 + k * 26;
              const on = status[scorerIdx] === 'done' || cachedScorers.includes(g);
              return (
                <g key={g} className={`p-scorer${on ? ' on' : ''}`} style={{ animationDelay: `${k * 0.3}s` }}>
                  <line x1={cx(scorerIdx)} y1={Y + R} x2={sx} y2={134} className="p-branch" />
                  <circle cx={sx} cy={141} r="7" className="p-sub" />
                  <text x={sx} y={162} className="p-sub-label">{label}</text>
                  <title>{`${g} scorer${cachedScorers.includes(g) ? ', from cache' : ''}`}</title>
                </g>
              );
            })}
          </g>
        )}
        {motion && demo && (
          <GlowRun d={`M${cx(0)} ${Y} L${cx(steps.length - 1)} ${Y}`} loop calm duration="8s" />
        )}
        {motion && walk && picked > 0 && (
          <GlowRun key={`w${picked}`} d={`M${cx(picked - 1)} ${Y} L${cx(picked)} ${Y}`} duration="1.2s" />
        )}
        {motion && !demo && target !== null && calls.length > 0 && (
          <GlowRun key={calls.length} d={`M${cx(Math.max(target - 1, 0))} ${Y} L${cx(target)} ${Y}`} duration="0.9s" />
        )}
        {steps.map((s, i) => (
          <g
            key={s.n}
            className={`p-node p-${status[i]}${picked === i ? ' sel' : ''}`}
            data-testid={`wf-${s.n}`}
            transform={`translate(${cx(i)} ${Y})`}
            role="button"
            tabIndex={0}
            aria-label={`Step ${s.n}, ${s.title}, ${status[i]}`}
            onClick={() => pick(i)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), pick(i))}
          >
            {status[i] === 'active' && <circle r={R + 6} className="p-halo" />}
            <circle r={R} className="p-dot" />
            <text y="5" className="p-num">{status[i] === 'done' ? '\u2713' : s.n}</text>
            <text y={-R - 10} className="p-label">{s.title}</text>
            <title>{`${s.title}: ${s.what} (${s.mods})`}</title>
          </g>
        ))}
      </svg>
    </div>
  );
}
