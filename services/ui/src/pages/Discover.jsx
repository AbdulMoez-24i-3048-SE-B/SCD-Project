import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import Icon from '../components/Icon.jsx';
import LiveRun from '../components/LiveRun.jsx';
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
      <figcaption className="muted small">{result.rounds} debate round(s). Ideas the Skeptic defeats with evidence are dropped before validation.</figcaption>
    </figure>
  );
}

export default function Discover() {
  const [niche, setNiche] = useState('');
  const [runId, setRunId] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setError(null);
    setResult(null);
    try {
      const r = await api('/discover', { method: 'POST', body: { niche: niche || null, max_ideas: 5 } });
      setRunId(r.run_id);
    } catch (err) {
      setError(err.message);
    }
  }

  function done(ev) {
    if (ev.status === 'done') setResult(ev.result);
    else setError(ev.error || `Run ${ev.status}`);
    setRunId(null);
  }

  return (
    <main>
      <header className="page-head">
        <p className="eyebrow">Discover</p>
        <h1>Discover ideas</h1>
        <p className="muted">The agents read fresh signals, debate the candidates and rank the ones that fit your profile.</p>
      </header>
      <form className="card search" onSubmit={submit}>
        <label className="grow">
          Niche (optional)
          <input placeholder="for example: education, developer tools" value={niche} onChange={(e) => setNiche(e.target.value)} />
        </label>
        <button type="submit" disabled={Boolean(runId)}>
          <Icon name="spark" size={16} />
          Find ideas
        </button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {runId && <LiveRun runId={runId} onDone={done} kind="discover" />}
      {result && (
        <section aria-label="discover results">
          <div className="section-head">
            <h2>Ranked ideas</h2>
          </div>
          <Funnel result={result} />
          <ol className="ranked">
            {result.ideas.map((i, n) => (
              <li key={i.idea_id} className="card idea-row">
                <span className="rank">{n + 1}</span>
                <div className="grow">
                  <div className="idea-row-head">
                    <span className={`verdict-badge small v-${i.verdict}`}>{i.verdict.replace('_', ' ')}</span>
                    {i.stability === 'BORDERLINE' && <span className="borderline">BORDERLINE</span>}
                    <Link to={`/ideas/${i.idea_id}`} className="idea-link">{i.title}</Link>
                  </div>
                  <p className="reason">{i.reason}</p>
                </div>
                {i.score !== null && (
                  <div className="mini-score">
                    <strong>{i.score}</strong><span className="muted">/100</span>
                    <span className="meter"><i style={{ width: `${i.score}%` }} /></span>
                  </div>
                )}
              </li>
            ))}
          </ol>
          {result.dropped.length > 0 && (
            <details className="card dropped">
              <summary>{result.dropped.length} idea(s) dropped by the Skeptic with evidence</summary>
              <ul>{result.dropped.map((d) => <li key={d.title}><strong>{d.title}</strong>: {d.reason}</li>)}</ul>
            </details>
          )}
          {result.niches.length > 0 && (
            <div className="niches">
              <span className="muted">Niches</span>
              {result.niches.map((n) => <span key={n.name} className="chip">{n.name} <em>{n.trend}</em></span>)}
            </div>
          )}
        </section>
      )}
      {!runId && !result && !error && (
        <div className="empty">
          <Icon name="discover" size={28} />
          <p>Leave the niche empty to search across everything, or narrow it to a field you care about.</p>
        </div>
      )}
    </main>
  );
}
