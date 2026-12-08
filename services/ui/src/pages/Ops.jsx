import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { Donut, HBars, Ring, VERDICT_TEXT } from '../components/viz.jsx';

const pct = (n) => `${Math.round((n || 0) * 1000) / 10}%`;
const METRICS = [
  ['mae', 'Mean absolute error (lower is better)', (v) => (v ?? 0).toFixed(2)],
  ['within_1', 'Within 1 point of the label', pct],
  ['valid_json', 'Valid JSON', pct],
  ['real_ids', 'Cites real evidence ids', pct],
  ['latency_ms', 'Latency per score (lower is better)', (v) => `${((v || 0) / 1000).toFixed(1)} s`],
];

function useLoad(path) {
  const [state, setState] = useState({ data: undefined, error: null });
  useEffect(() => {
    api(path).then((data) => setState({ data, error: null })).catch((e) => setState({ data: null, error: e.message }));
  }, [path]);
  return state;
}

const VORDER = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];

function Dashboard({ m }) {
  const dist = m.verdict_distribution || {};
  const lat = Object.entries(m.latency_ms_by_agent || {}).sort((x, y) => y[1] - x[1]);
  return (
    <section className="card" aria-label="dashboard">
      <h2>Dashboard</h2>
      <p className="muted">From the trace records of every run (Guide section 7).</p>
      <div className="viz-row">
        <Donut
          label="verdicts"
          parts={VORDER.filter((k) => dist[k] !== undefined).map((k) => ({ label: VERDICT_TEXT[k], value: dist[k], cls: `c-${k}` }))}
        />
        <Ring value={m.cache_hit_rate_tools} label="Tool calls served from cache" />
        <Ring value={m.cache_hit_rate_verdicts} label="Verdicts served from cache" />
        <div className="grow">
          <h3>Mean latency per agent</h3>
          <HBars rows={lat.map(([a, v]) => ({ label: a, value: v, display: `${(v / 1000).toFixed(1)} s` }))} />
        </div>
      </div>
      <div className="counters">
        <div className="counter"><span>Runs traced</span><b data-testid="ops-runs">{m.runs}</b></div>
        <div className="counter"><span>Cost per verdict</span><b>${(m.cost_per_verdict_usd || 0).toFixed(5)}</b></div>
        <div className="counter"><span>Model fallbacks</span><b>{m.fallbacks}</b></div>
        <div className="counter"><span>Approvals asked, declined</span><b>{m.approvals}, {m.approvals_declined}</b></div>
        <div className="counter"><span>Blocked injections</span><b>{m.blocked_injections}</b></div>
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
        ? <div className="flagchips">{d.flags.map((f) => <span key={f} className="flagchip">{f}</span>)}</div>
        : <p className="stability stable">No drift flagged.</p>}
      <div className="viz-row">
        <Donut
          label="cards"
          size={150}
          parts={Object.entries(d.cards_by_source || {}).map(([src, n], i) => ({ label: src, value: n, cls: `c-${i % 5}` }))}
        />
        <div className="grow">
          <h3>Days since last fetch</h3>
          <HBars rows={Object.entries(d.days_since_fetch || {}).map(([src, n]) => ({ label: src, value: Math.max(n, 0.05), display: `${n} day${n === 1 ? '' : 's'}`, cls: n > 3 ? 'stale' : '' }))} />
          <h3>Cards added in the latest ingestion</h3>
          <HBars rows={Object.entries(d.cards_by_source || {}).map(([src]) => ({ label: src, value: Math.max((d.cards_added_by_source || {})[src] || 0, 0.01), display: String((d.cards_added_by_source || {})[src] ?? '-') }))} />
        </div>
        <Ring value={d.stale_share} label="Stale cards" good={false} />
      </div>
      <p className="muted small">
        Niches: {(d.niches || []).length}{d.niches_added && d.niches_added.length ? `; new: ${d.niches_added.join(', ')}` : ''}{d.niches_lost && d.niches_lost.length ? `; lost: ${d.niches_lost.join(', ')}` : ''}.
        {' '}Thin tags: {(d.thin_tags || []).length ? d.thin_tags.join(', ') : 'none'}.
        {' '}Verdict shift: {d.verdict_shift ?? 'not enough verdicts yet'}.
      </p>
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
        <div data-testid="finetune-table">
          <div className="d-legend inline-legend">
            {e.finetune.map((m, i) => <span key={m.model} className={`c-${i % 5}`}><i />{m.model}, {m.n} examples</span>)}
          </div>
          <div className="viz-row">
            {METRICS.map(([key, title, fmt]) => (
              <div key={key} className="metric-group grow">
                <h4>{title}</h4>
                <HBars rows={e.finetune.map((m, i) => ({ label: m.model, value: m[key] || 0, display: fmt(m[key]), cls: `c-${i % 5}` }))} />
              </div>
            ))}
          </div>
        </div>
      ) : <p className="muted">No fine-tuning comparison stored yet.</p>}
      <h3>Retrieval quality gate</h3>
      {rb ? (
        <div className="viz-row">
          <Ring value={rb.recall_at_5} label="Recall at 5" />
          <Ring value={rb.mrr} label="Mean reciprocal rank" />
          <p className="muted small grow">A change that drops either by more than {rb.tolerance} fails the gate. {rb.note}</p>
        </div>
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
