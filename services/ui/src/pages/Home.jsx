import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import Icon from '../components/Icon.jsx';
import Schematic from '../components/Schematic.jsx';
import { decisionPath } from '../components/DecisionFlow.jsx';
import WorkflowSteps, { WORKFLOWS } from '../components/WorkflowSteps.jsx';
import { reducedMotion } from '../components/viz.jsx';
import { SAMPLES } from '../demoCards.js';

const NODES = {
  ui: { x: 6, y: 172, t: 'You', s: 'the web app' },
  gateway: { x: 186, y: 172, t: 'Gateway', s: 'login, limits' },
  orch: { x: 366, y: 172, t: 'Orchestrator', s: 'state machines' },
  kb: { x: 584, y: 14, t: 'Knowledge base', s: 'hybrid search, M6' },
  tools: { x: 790, y: 92, t: 'Tools layer', s: 'only way out, M5' },
  scorers: { x: 584, y: 116, t: 'Validators', s: '4 scorers, M9, M10' },
  verdict: { x: 584, y: 222, t: 'Verdict engine', s: 'rules, M11' },
  critic: { x: 584, y: 326, t: 'Skeptic + critic', s: 'M8, M12' },
  profile: { x: 790, y: 222, t: 'Verdict card', s: 'with versions' },
  agentops: { x: 790, y: 326, t: 'AgentOps', s: 'traces, cost, M13' },
};
const NW = 162;
const NH = 62;
const mid = (k) => [NODES[k].x + NW / 2, NODES[k].y + NH / 2];
const right = (k) => [NODES[k].x + NW, NODES[k].y + NH / 2];
const left = (k) => [NODES[k].x, NODES[k].y + NH / 2];

function wire(a, b) {
  const [x1, y1] = right(a);
  const [x2, y2] = left(b);
  if (Math.abs(y1 - y2) < 1) return `M${x1} ${y1} H${x2}`;
  const mx = (x1 + x2) / 2;
  return `M${x1} ${y1} C${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
}

const EDGES = {
  'ui-gateway': wire('ui', 'gateway'),
  'gateway-orch': wire('gateway', 'orch'),
  'orch-kb': wire('orch', 'kb'),
  'orch-scorers': wire('orch', 'scorers'),
  'orch-verdict': wire('orch', 'verdict'),
  'orch-critic': wire('orch', 'critic'),
  'kb-tools': wire('kb', 'tools'),
  'scorers-tools': wire('scorers', 'tools'),
  'verdict-profile': wire('verdict', 'profile'),
  'critic-agentops': wire('critic', 'agentops'),
};

// One validation, stage by stage. Each stage lights its parts and says which tab shows it.
const STAGES = [
  { nodes: ['ui'], edges: [], title: 'You describe an idea', tab: ['/validate', 'Validate'],
    text: 'Write who it is for, the problem and the main features. Your profile (skills, hours, team, goal) goes with it, because a verdict is about this idea for you.' },
  { nodes: ['gateway'], edges: ['ui-gateway'], title: 'The gateway checks the request', tab: ['/profile', 'Profile'],
    text: 'It checks your login, limits how many runs you can start a minute, and passes the request on. The browser never talks to any other service.' },
  { nodes: ['orch'], edges: ['gateway-orch'], title: 'The orchestrator starts the Validate workflow', tab: ['/validate', 'Validate'],
    text: 'A state machine runs Figure 3 step by step, keeps the run inside its budget, asks you a question when the answer would change the result, and traces every step.' },
  { nodes: ['kb'], edges: ['orch-kb'], title: 'Evidence comes from the knowledge base', tab: ['/knowledge', 'Knowledge base'],
    text: 'Keyword search and vector search run together, the results are fused and reranked, and each card comes back with an evidence id that scorers must cite.' },
  { nodes: ['tools'], edges: ['kb-tools'], title: 'Deep search when evidence is thin', tab: ['/knowledge', 'Knowledge base'],
    text: 'If fewer than 3 sources on 2 platforms turn up, scouts search GitHub, Hacker News and Product Hunt live, once, through the tools layer: the only part allowed on the internet.' },
  { nodes: ['scorers', 'tools'], edges: ['orch-scorers', 'scorers-tools'], title: 'Four scorers rate six dimensions', tab: ['/ops', 'AgentOps'],
    text: 'Demand, competition, feasibility and risk scorers each follow a versioned rubric. Every score cites evidence ids or abstains. Model calls go through the tools layer, which holds the API keys.' },
  { nodes: ['verdict'], edges: ['orch-verdict'], title: 'The verdict engine decides', tab: ['/history', 'History'],
    text: 'Plain rules, no language model: the gates first, then the weighted score from your profile, then confidence and thresholds. This is Figure 4.' },
  { nodes: ['critic'], edges: ['orch-critic'], title: 'The verdict is challenged', tab: ['/history', 'History'],
    text: 'The Skeptic argues against the scores with evidence, the critic keeps only objections that hold up, and a sensitivity check shows whether small changes would flip a GO.' },
  { nodes: ['profile'], edges: ['verdict-profile'], title: 'You get a verdict card', tab: ['/history', 'History'],
    text: 'GO, PIVOT, NO-GO or INSUFFICIENT EVIDENCE, with the reasons, the evidence behind each score and what would make it GO. Each change makes a new version.' },
  { nodes: ['agentops'], edges: ['critic-agentops'], title: 'Everything is traced', tab: ['/ops', 'AgentOps'],
    text: 'Every agent step, tool call and model call is recorded with tokens, cost and latency. AgentOps shows the dashboard, drift, the registry and the API keys in use.' },
];

const TABS = [
  { to: '/discover', icon: 'discover', name: 'Discover', what: 'Let the agents find ideas that fit your profile.', see: 'The debate funnel, ranked ideas and the ones the Skeptic dropped.' },
  { to: '/validate', icon: 'validate', name: 'Validate', what: 'Check an idea of your own.', see: 'Figure 3 running live, each step and what every agent answers.' },
  { to: '/history', icon: 'history', name: 'History', what: 'Every idea you checked, with its latest verdict.', see: 'Scores on one line, previews, side-by-side comparison and delete.' },
  { to: '/knowledge', icon: 'kb', name: 'Knowledge base', what: 'Where the evidence comes from.', see: 'Sources, freshness, coverage, niches with trends, and search.' },
  { to: '/ops', icon: 'ops', name: 'AgentOps', what: 'What the agents did and what it cost.', see: 'Metrics, drift, the registry, evaluations and the API keys.' },
  { to: '/profile', icon: 'profile', name: 'Profile', what: 'Who the verdicts are for.', see: 'Your skills, hours and goal, and the time budget they make.' },
];

const STEP_MS = 2600;

function playLabel(playing, stage) {
  if (playing) return 'Pause';
  if (stage >= STAGES.length - 1) return 'Play again';
  return stage < 0 ? 'Play' : 'Continue';
}

function dotClass(i, stage) {
  if (i === stage) return 'on';
  return i < stage ? 'done' : '';
}

function Journey() {
  const [stage, setStage] = useState(-1);
  const [playing, setPlaying] = useState(false);
  const timer = useRef(null);
  const visited = STAGES.slice(0, stage + 1);
  const litNodes = new Set(visited.flatMap((s) => s.nodes));
  const litEdges = new Set(visited.flatMap((s) => s.edges));
  const cur = STAGES[stage];

  useEffect(() => {
    if (!playing) return undefined;
    timer.current = setTimeout(() => {
      if (stage >= STAGES.length - 1) setPlaying(false);
      else setStage(stage + 1);
    }, stage < 0 ? 50 : STEP_MS);
    return () => clearTimeout(timer.current);
  }, [playing, stage]);

  function play() {
    if (stage >= STAGES.length - 1) setStage(-1);
    setPlaying(true);
  }

  function go(i) {
    setPlaying(false);
    setStage(Math.max(0, Math.min(STAGES.length - 1, i)));
  }

  const pickNode = (k) => go(STAGES.findIndex((s) => s.nodes[0] === k));
  return (
    <section className="card journey" aria-label="how a validation travels through the system">
      <div className="card-head">
        <h2>Follow one validation through the system</h2>
        <div className="row">
          <button type="button" className="secondary small-btn" onClick={() => go(stage - 1)} disabled={stage <= 0}>Back</button>
          <button type="button" className="small-btn" onClick={playing ? () => setPlaying(false) : play}>
            {playLabel(playing, stage)}
          </button>
          <button type="button" className="secondary small-btn" onClick={() => go(stage + 1)} disabled={stage >= STAGES.length - 1}>Next</button>
        </div>
      </div>
      <div className="journey-split">
        <svg viewBox="0 0 958 398" className="arch" role="group" aria-label="system parts">
          {Object.entries(EDGES).map(([k, d]) => (
            <path key={k} d={d} className={`arch-wire${litEdges.has(k) ? ' lit' : ''}`} />
          ))}
          {!reducedMotion() && cur && cur.edges.map((k) => (
            <path key={`${stage}${k}`} d={EDGES[k]} pathLength={1} className="glow-run v-info" style={{ animationDuration: '0.9s' }} />
          ))}
          {Object.entries(NODES).map(([k, n]) => {
            const on = cur && cur.nodes.includes(k);
            return (
              <g
                key={k}
                className={`arch-node${litNodes.has(k) ? ' lit' : ''}${on ? ' on' : ''}`}
                role="button"
                tabIndex={0}
                aria-label={`${n.t}: ${n.s}`}
                onClick={() => pickNode(k)}
                onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), pickNode(k))}
              >
                <rect x={n.x} y={n.y} width={NW} height={NH} rx="12" />
                <text x={n.x + 14} y={n.y + 27} className="an-t">{n.t}</text>
                <text x={n.x + 14} y={n.y + 47} className="an-s">{n.s}</text>
              </g>
            );
          })}
          {cur && cur.nodes.map((k) => {
            const [cx, cy] = mid(k);
            return <rect key={`ring${stage}${k}`} x={cx - NW / 2 - 6} y={cy - NH / 2 - 6} width={NW + 12} height={NH + 12} rx="16" className="arch-ring" />;
          })}
        </svg>
        <aside className="journey-text" aria-live="polite">
          {cur ? (
            <div key={stage} className="jt">
              <p className="eyebrow">Stage {stage + 1} of {STAGES.length}</p>
              <h3>{cur.title}</h3>
              <p>{cur.text}</p>
              <Link to={cur.tab[0]} className="small-link">See it on the {cur.tab[1]} tab</Link>
              <ol className="jt-dots" aria-label="stages">
                {STAGES.map((s, i) => (
                  <li key={s.title}>
                    <button type="button" className={dotClass(i, stage)} aria-label={`Stage ${i + 1}: ${s.title}`} onClick={() => go(i)} />
                  </li>
                ))}
              </ol>
            </div>
          ) : (
            <div className="jt">
              <h3>Press Play</h3>
              <p>The diagram walks through one validation, part by part. Select any part to jump to it.</p>
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}

// The two workflows of the brief. Play walks the pipeline the way a live run does.
function Workflows() {
  const [kind, setKind] = useState('validate');
  const [step, setStep] = useState(null);
  const [playing, setPlaying] = useState(false);
  const steps = WORKFLOWS[kind];

  useEffect(() => {
    if (!playing) return undefined;
    const t = setTimeout(() => {
      if (step === null) setStep(0);
      else if (step >= steps.length - 1) setPlaying(false);
      else setStep(step + 1);
    }, step === null ? 50 : 1400);
    return () => clearTimeout(t);
  }, [playing, step, steps.length]);

  const shown = step === null ? null : steps[step];
  const seen = step === null ? [] : steps.slice(0, step + 1).flatMap((s) => s.states.slice(0, 1));
  return (
    <section className="card" aria-label="workflows">
      <div className="card-head">
        <h2>The two workflows</h2>
        <div className="row">
          <div className="seg" role="tablist" aria-label="workflow">
            {[['validate', 'Validate, Figure 3'], ['discover', 'Discover, Figure 2']].map(([k, label]) => (
              <button key={k} type="button" role="tab" aria-selected={kind === k} className={kind === k ? 'on' : ''} onClick={() => { setKind(k); setStep(null); setPlaying(false); }}>{label}</button>
            ))}
          </div>
          <button type="button" className="small-btn" onClick={() => { setStep(null); setPlaying(true); }}>Play</button>
        </div>
      </div>
      <div className="tab-panel" key={kind}>
        <WorkflowSteps
          kind={kind}
          seen={seen}
          current={shown ? shown.states[0] : null}
          finished={!playing && step === steps.length - 1}
          rounds={kind === 'discover' && step !== null && step >= 2 ? 1 : 0}
          picked={step}
          onPick={(i) => { setPlaying(false); setStep(i); }}
        />
        <div className="wf-explain" key={`${kind}${step}`}>
          {shown
            ? <><b>{shown.n}. {shown.title}</b><span>{shown.what}</span><span className="muted">Modules {shown.mods}</span></>
            : <span className="muted">Select a step, or press Play to walk through them in order.</span>}
        </div>
      </div>
    </section>
  );
}

// Figure 4 on sample verdicts: choosing one replays the path the engine takes.
function Decision() {
  const [pick, setPick] = useState(SAMPLES[0].key);
  const [node, setNode] = useState(null);
  const sample = SAMPLES.find((s) => s.key === pick);
  const step = node ? decisionPath(sample.card).find((s) => s.key === node) : null;
  return (
    <section className="card" aria-label="decision flow">
      <div className="card-head">
        <h2>How the verdict is decided (Figure 4)</h2>
        <div className="seg" role="tablist" aria-label="sample verdict">
          {SAMPLES.map((s) => (
            <button key={s.key} type="button" role="tab" aria-selected={pick === s.key} className={pick === s.key ? 'on' : ''} onClick={() => { setPick(s.key); setNode(null); }}>{s.label}</button>
          ))}
        </div>
      </div>
      <div className="decision-split">
        <Schematic key={pick} card={sample.card} selected={node} onSelect={setNode} />
        <aside className="journey-text" aria-live="polite">
          <div className="jt" key={`${pick}${node}`}>
            {step && step.title ? (
              <>
                <h3>{step.title}</h3>
                <p>{step.detail}</p>
              </>
            ) : (
              <>
                <h3>Gates first, then the score</h3>
                <p>The engine stops at the first gate that fails. Only an idea that passes all four gates and has all six dimensions scored gets a weighted score, and only a GO gets the sensitivity check.</p>
                <p className="muted small">These are sample verdicts. Select a box to read what it checks.</p>
              </>
            )}
          </div>
        </aside>
      </div>
    </section>
  );
}

export default function Home() {
  return (
    <main className="wide home">
      <header className="page-head">
        <p className="eyebrow">How it works</p>
        <h1>From an idea to a verdict you can check</h1>
        <p className="muted">Agents gather evidence and score it; a rule engine, not a language model, decides GO, PIVOT or NO-GO. Every step is traced.</p>
      </header>
      <Journey />
      <Workflows />
      <Decision />
      <section aria-label="what each tab is for">
        <h2 className="section-title">What each tab is for</h2>
        <div className="tab-guide">
          {TABS.map((t) => (
            <Link key={t.to} to={t.to} className="tg-card">
              <span className="tg-icon"><Icon name={t.icon} size={20} /></span>
              <b>{t.name}</b>
              <span>{t.what}</span>
              <span className="muted small">{t.see}</span>
            </Link>
          ))}
        </div>
      </section>
    </main>
  );
}
