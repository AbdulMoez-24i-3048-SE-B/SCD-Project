import { useEffect, useState } from 'react';
import { api } from '../api.js';

const pct = (n) => `${Math.round((n || 0) * 1000) / 10}%`;

function useLoad(path) {
  const [state, setState] = useState({ data: undefined, error: null });
  useEffect(() => {
    api(path).then((data) => setState({ data, error: null })).catch((e) => setState({ data: null, error: e.message }));
  }, [path]);
  return state;
}

function Dashboard({ m }) {
  return (
    <section className="card" aria-label="dashboard">
      <h2>Dashboard</h2>
      <p className="muted">From the trace records of every run (Guide section 7).</p>
      <div className="tiles">
        <div className="tile"><span>Runs traced</span><strong data-testid="ops-runs">{m.runs}</strong></div>
        <div className="tile"><span>Verdicts</span><strong>{m.verdicts}</strong></div>
        <div className="tile"><span>Cost per verdict</span><strong>${(m.cost_per_verdict_usd || 0).toFixed(5)}</strong></div>
        <div className="tile"><span>Cache hit rate (tools)</span><strong>{pct(m.cache_hit_rate_tools)}</strong></div>
        <div className="tile"><span>Cache hit rate (verdicts)</span><strong>{pct(m.cache_hit_rate_verdicts)}</strong></div>
        <div className="tile"><span>Model fallbacks</span><strong>{m.fallbacks}</strong></div>
        <div className="tile"><span>Approvals asked / declined</span><strong>{m.approvals} / {m.approvals_declined}</strong></div>
        <div className="tile"><span>Blocked injections</span><strong>{m.blocked_injections}</strong></div>
      </div>
      <div className="split">
        <div>
          <h3>Latency per agent</h3>
          <table className="mini">
            <thead><tr><th>Agent</th><th>Mean latency</th></tr></thead>
            <tbody>
              {Object.entries(m.latency_ms_by_agent || {}).map(([a, v]) => <tr key={a}><td><code>{a}</code></td><td>{v} ms</td></tr>)}
            </tbody>
          </table>
        </div>
        <div>
          <h3>Verdict distribution</h3>
          <table className="mini">
            <thead><tr><th>Verdict</th><th>Count</th></tr></thead>
            <tbody>
              {Object.entries(m.verdict_distribution || {}).map(([k, v]) => <tr key={k}><td>{k.replace('_', ' ')}</td><td>{v}</td></tr>)}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}

function Drift({ d }) {
  if (!d) {
    return (
      <section className="card" aria-label="drift report">
        <h2>Drift report</h2>
        <p className="muted">No drift report yet. One is written after each ingestion run.</p>
      </section>
    );
  }
  return (
    <section className="card" aria-label="drift report">
      <h2>Drift report</h2>
      <p className="muted">Written after each ingestion: data freshness, niche coverage and a shift in the verdict distribution. Latest: {d.at}{d.previous_at ? `, compared with ${d.previous_at}` : ''}.</p>
      {d.flags && d.flags.length > 0
        ? <ul className="messages">{d.flags.map((f) => <li key={f}>{f}</li>)}</ul>
        : <p className="stability stable">No drift flagged.</p>}
      <div className="split">
        <div>
          <h3>Freshness</h3>
          <table className="mini">
            <thead><tr><th>Source</th><th>Cards</th><th>Added</th><th>Days since fetch</th></tr></thead>
            <tbody>
              {Object.entries(d.cards_by_source || {}).map(([src, n]) => (
                <tr key={src}><td>{src}</td><td>{n}</td><td>{(d.cards_added_by_source || {})[src] ?? '-'}</td><td>{(d.days_since_fetch || {})[src] ?? '-'}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="muted">Stale share: {pct(d.stale_share)}. Total cards: {d.cards}.</p>
        </div>
        <div>
          <h3>Coverage and verdicts</h3>
          <p>Niches: {(d.niches || []).length}{d.niches_added && d.niches_added.length ? `; new: ${d.niches_added.join(', ')}` : ''}{d.niches_lost && d.niches_lost.length ? `; lost: ${d.niches_lost.join(', ')}` : ''}</p>
          <p>Thin tags: {(d.thin_tags || []).length ? d.thin_tags.join(', ') : 'none'}</p>
          <p>Verdict shift: {d.verdict_shift ?? 'not enough verdicts yet'}</p>
        </div>
      </div>
    </section>
  );
}

function Registry({ r }) {
  return (
    <section className="card" aria-label="registry">
      <h2>Prompt and rubric registry</h2>
      <p className="muted">Versioned files. Each verdict records the versions it used; the hash shows a file that changed without a version bump. Rubric set: <code>{r.rubric_set}</code></p>
      <div className="split">
        <table className="mini">
          <thead><tr><th>Rubric</th><th>Version</th><th>Hash</th></tr></thead>
          <tbody>{Object.entries(r.rubrics || {}).map(([k, v]) => <tr key={k}><td>{k}</td><td><code>{v.id}</code></td><td><code>{v.sha}</code></td></tr>)}</tbody>
        </table>
        <table className="mini">
          <thead><tr><th>Prompt</th><th>Version</th><th>Hash</th></tr></thead>
          <tbody>{Object.entries(r.prompts || {}).map(([k, v]) => <tr key={k}><td>{k}</td><td><code>{v.id}</code></td><td><code>{v.sha}</code></td></tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}

function Evals({ e }) {
  const rb = e.retrieval_baseline;
  return (
    <section className="card" aria-label="evaluation">
      <h2>Evaluation</h2>
      <h3>Fine-tuning comparison (Guide section 6.3)</h3>
      {e.finetune && e.finetune.length > 0 ? (
        <div className="table-wrap">
          <table className="mini" data-testid="finetune-table">
            <thead>
              <tr><th>Model</th><th>Examples</th><th>Mean abs. error</th><th>Within 1 point</th><th>Valid JSON</th><th>Real evidence ids</th><th>Latency</th><th>Cost per score</th></tr>
            </thead>
            <tbody>
              {e.finetune.map((m) => (
                <tr key={m.model}>
                  <td>{m.model}</td><td>{m.n}</td><td>{m.mae}</td><td>{pct(m.within_1)}</td><td>{pct(m.valid_json)}</td>
                  <td>{pct(m.real_ids)}</td><td>{Math.round(m.latency_ms)} ms</td><td>${(m.cost_per_score_usd || 0).toFixed(5)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted">No fine-tuning comparison stored yet.</p>}
      <h3>Retrieval quality gate</h3>
      {rb ? (
        <p>Recall@5 <strong>{rb.recall_at_5}</strong>, MRR <strong>{rb.mrr}</strong> (tolerance {rb.tolerance}). <span className="muted">{rb.note}</span></p>
      ) : <p className="muted">No retrieval baseline stored.</p>}
    </section>
  );
}

export default function Ops() {
  const metrics = useLoad('/ops/metrics');
  const drift = useLoad('/ops/drift');
  const registry = useLoad('/ops/registry');
  const evals = useLoad('/ops/evals');
  const errors = [metrics, drift, registry, evals].map((x) => x.error).filter(Boolean);
  return (
    <main>
      <header className="page-head">
        <p className="eyebrow">AgenticOps (M13)</p>
        <h1>AgentOps</h1>
        <p className="muted">What the agents did, what they cost and whether they got worse: dashboard, drift report, registry and evaluation results.</p>
      </header>
      {errors.length > 0 && <p className="error" role="alert">{errors[0]}</p>}
      {metrics.data && <Dashboard m={metrics.data} />}
      {drift.data !== undefined && !drift.error && <Drift d={drift.data} />}
      {registry.data && <Registry r={registry.data} />}
      {evals.data && <Evals e={evals.data} />}
    </main>
  );
}
