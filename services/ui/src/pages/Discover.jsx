import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import { loadRun, saveRun } from '../activeRun.js';
import Icon from '../components/Icon.jsx';
import LiveRun from '../components/LiveRun.jsx';
import { StepPanel, useAutoPlay, useClickOutside } from '../components/autoplay.jsx';
import WorkflowSteps, { WORKFLOWS } from '../components/WorkflowSteps.jsx';
import { VERDICT_TEXT } from '../components/viz.jsx';

const ORDER = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];

// The debate as a funnel: every proposed idea, the ones the Skeptic dropped
// with evidence, and how the survivors came out of the Validate workflow.
function Funnel({ result }) {
  const proposed = result.ideas.length + result.dropped.length;
  const survived = result.ideas.length;
  const go = result.ideas.filter((i) => i.verdict === 'GO').length;
  const stages = [
    { label: 'Proposed by the Ideator', n: proposed },
    { label: 'Survived the Skeptic', n: survived },
    { label: 'Validated as GO', n: go },
  ];
  const W = 640;
  const H = 54;
  const max = Math.max(proposed, 1);
  const width = (n) => Math.max(260, (n / max) * (W - 20));
  const counts = ORDER.map((v) => [v, result.ideas.filter((i) => i.verdict === v).length]).filter(([, n]) => n > 0);
  let x = 0;
  return (
    <figure className="funnel" data-testid="funnel">
      <svg viewBox={`0 0 ${W} ${stages.length * (H + 8)}`} role="img" aria-label={stages.map((st) => `${st.label}: ${st.n}`).join(', ')}>
        {stages.map((st, i) => {
          const w = width(st.n);
          const nw = i + 1 < stages.length ? width(stages[i + 1].n) : w;
          const y = i * (H + 8);
          const l = (W - w) / 2;
          const nl = (W - nw) / 2;
          return (
            <g key={st.label} className={`f-stage f-${i}`} style={{ animationDelay: `${i * 0.25}s` }}>
              <path d={`M${l} ${y} H${l + w} L${nl + nw} ${y + H} H${nl} Z`} className="f-shape" />
              <text x={W / 2} y={y + H / 2 + 6} className="f-text"><tspan className="f-n">{st.n}</tspan>  {st.label}</text>
            </g>
          );
        })}
      </svg>
      {survived > 0 && (
        <div className="f-ribbon" aria-label="verdicts of the surviving ideas">
          {counts.map(([v, n]) => {
            const el = <span key={v} className={`v-${v}`} style={{ left: `${(x / survived) * 100}%`, width: `${(n / survived) * 100}%` }}>{n} {VERDICT_TEXT[v]}</span>;
            x += n;
            return el;
          })}
        </div>
      )}
      <figcaption className="muted small">Ideas the Skeptic defeats with evidence are dropped before validation.</figcaption>
    </figure>
  );
}

// Figure 2 walked step by step before a run, with each step in plain words
function DiscoverWalk() {
  const steps = WORKFLOWS.discover;
  const ap = useAutoPlay(steps.length, 3600);
  const box = useRef(null);
  useClickOutside(box, ap.release);
  const seen = steps.slice(0, ap.idx + 1).flatMap((st) => st.states.slice(0, 1));
  return (
    <div className="journey-split" ref={box}>
      <WorkflowSteps kind="discover" seen={seen} current={steps[ap.idx].states[0] || null} rounds={ap.idx >= 2 ? 1 : 0} picked={ap.idx} onPick={ap.pick} walk />
      <StepPanel step={steps[ap.idx]} index={ap.idx} total={steps.length} ms={3600} ap={ap} />
    </div>
  );
}

export default function Discover() {
  const [niche, setNiche] = useState('');
  const [runId, setRunId] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [sel, setSel] = useState(0);

  // Coming back to the page: reconnect to a running job, or show the last
  // results again. Both are read from the run record on the server.
  useEffect(() => {
    const id = loadRun('discover');
    if (!id) return undefined;
    let stop = false;
    api(`/runs/${id}`).then((run) => {
      if (stop) return;
      setNiche(run.request?.niche || '');
      if (run.status === 'done') setResult(run.result?.result || null);
      else if (run.status === 'queued' || run.status === 'running') setRunId(id);
      else saveRun('discover', null);
    }).catch(() => {
      if (!stop) saveRun('discover', null);
    });
    return () => { stop = true; };
  }, []);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setResult(null);
    try {
      const r = await api('/discover', { method: 'POST', body: { niche: niche || null, max_ideas: 5 } });
      saveRun('discover', r.run_id);
      setRunId(r.run_id);
    } catch (err) {
      setError(err.message);
    }
  }

  function done(ev) {
    if (ev.status === 'done') {
      setResult(ev.result);
      setSel(0);
      // The run id stays saved, so coming back to this page shows these results again
    } else {
      setError(ev.error || `Run ${ev.status}`);
      saveRun('discover', null);
    }
    setRunId(null);
  }

  return (
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">Discover</p>
        <h1>Discover ideas</h1>
        <p className="muted">The agents read fresh signals, debate the candidates and rank the ones that fit your profile.</p>
      </header>
      <form className="card search" onSubmit={submit}>
        <label className="grow">
          <span>Niche (optional)</span>
          <input placeholder="for example: education, developer tools" value={niche} onChange={(e) => setNiche(e.target.value)} />
        </label>
        <button type="submit" disabled={Boolean(runId)}>
          <Icon name="spark" size={16} />
          Find ideas
        </button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {runId && <LiveRun runId={runId} onDone={done} kind="discover" />}
      {result && <Results result={result} sel={sel} onSel={setSel} />}
      {!runId && !result && (
        <section className="card preview" aria-label="what happens next">
          <h2>How ideas are found</h2>
          <DiscoverWalk />
          <div className="rules">
            <div className="rule"><b>3 rounds</b>at most of Ideator, Gap Analyst, Skeptic and critic</div>
            <div className="rule"><b>Evidence</b>backs every objection; the critic drops the rest</div>
            <div className="rule"><b>Validated</b>survivors go through the full Validate workflow</div>
          </div>
        </section>
      )}
    </main>
  );
}

function Results({ result, sel, onSel }) {
  const picked = result.ideas[sel];
  return (
    <section aria-label="discover results" className="workspace">
      <div className="ws-main">
        <div className="card">
          <div className="card-head"><h2>The debate</h2><span className="muted">{result.rounds} round(s)</span></div>
          <Funnel result={result} />
        </div>
        <div className="card">
          <div className="card-head"><h2>Ranked ideas</h2><span className="muted">Select one to preview it</span></div>
          <ol className="ranked2">
            {result.ideas.map((i, n) => (
              <li key={i.idea_id} style={{ animationDelay: `${n * 0.06}s` }}>
                <button
                  type="button"
                  className={`rk v-${i.verdict}${sel === n ? ' on' : ''}`}
                  aria-pressed={sel === n}
                  onClick={() => onSel(n)}
                >
                  <span className="rank">{n + 1}</span>
                  <span className="rk-main">
                    <span className="idea-row-head">
                      <span className={`verdict-badge small v-${i.verdict}`}>{i.verdict.replace('_', ' ')}</span>
                      {i.stability === 'BORDERLINE' && <span className="borderline">BORDERLINE</span>}
                      <strong className="rk-title">{i.title}</strong>
                    </span>
                    <span className="reason">{i.reason}</span>
                  </span>
                  <span className="rk-score">
                    <strong>{i.score ?? '-'}</strong>
                    {i.score !== null && <span className="meter"><i style={{ width: `${i.score}%` }} /></span>}
                  </span>
                </button>
              </li>
            ))}
          </ol>
        </div>
        {result.dropped.length > 0 && (
          <div className="card">
            <div className="card-head"><h2>Dropped by the Skeptic</h2><span className="muted">{result.dropped.length} idea(s), each with evidence</span></div>
            <ul className="dropped2">
              {result.dropped.map((d) => (
                <li key={d.title}><s>{d.title}</s><span>{d.reason}</span></li>
              ))}
            </ul>
          </div>
        )}
      </div>
      <aside className="inspector" aria-label="idea preview">
        {picked ? (
          <div key={picked.idea_id} className="dpreview">
            <p className="eyebrow">Rank {sel + 1} of {result.ideas.length}</p>
            <h3 className="insp-title">{picked.title}</h3>
            <div className={`verdict-node v-${picked.verdict} small-node`}>
              <span>{VERDICT_TEXT[picked.verdict]}</span>
              {picked.stability === 'BORDERLINE' && <em className="borderline">BORDERLINE</em>}
            </div>
            {picked.score !== null && (
              <div className="big-score"><b>{picked.score}</b><span>/ 100</span><span className="meter"><i style={{ width: `${picked.score}%` }} /></span></div>
            )}
            <p className="dp-reason">{picked.reason}</p>
            <Link to={`/ideas/${picked.idea_id}`} className="btn-link">Open the verdict card</Link>
          </div>
        ) : <p className="muted">No ideas survived the debate.</p>}
        {result.niches.length > 0 && (
          <div className="dp-niches">
            <p className="kv-h">Niches used</p>
            {result.niches.map((n) => (
              <span key={n.name} className={`chip trend-${n.trend}`}><i aria-hidden="true" />{n.name} <em>{n.trend}</em></span>
            ))}
          </div>
        )}
      </aside>
    </section>
  );
}
