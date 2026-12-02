import { useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import LiveRun from '../components/LiveRun.jsx';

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
      <h1>Discover ideas</h1>
      <form className="card row" onSubmit={submit}>
        <label className="grow">
          Niche (optional)
          <input placeholder="for example: education, developer tools" value={niche} onChange={(e) => setNiche(e.target.value)} />
        </label>
        <button type="submit" disabled={Boolean(runId)}>Find ideas</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {runId && <LiveRun runId={runId} onDone={done} />}
      {result && (
        <section className="card" aria-label="discover results">
          <h2>Ranked ideas</h2>
          <ol className="ranked">
            {result.ideas.map((i) => (
              <li key={i.idea_id}>
                <span className={`verdict-badge small v-${i.verdict}`}>{i.verdict.replace('_', ' ')}</span>
                {i.stability === 'BORDERLINE' && <span className="borderline">BORDERLINE</span>}
                <Link to={`/ideas/${i.idea_id}`}>{i.title}</Link>
                <span className="muted"> {i.score !== null ? `${i.score}/100` : ''}</span>
                <p className="reason">{i.reason}</p>
              </li>
            ))}
          </ol>
          {result.dropped.length > 0 && (
            <details>
              <summary>{result.dropped.length} idea(s) dropped by the Skeptic with evidence</summary>
              <ul>{result.dropped.map((d) => <li key={d.title}><strong>{d.title}</strong>: {d.reason}</li>)}</ul>
            </details>
          )}
          <p className="muted">Debate rounds: {result.rounds}. Niches: {result.niches.map((n) => `${n.name} (${n.trend})`).join('; ')}</p>
        </section>
      )}
    </main>
  );
}
