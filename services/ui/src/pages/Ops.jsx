import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { Donut, HBars, Ring, StatStrip, VERDICT_TEXT } from '../components/viz.jsx';

const pct = (n) => `${Math.round((n || 0) * 1000) / 10}%`;
const VORDER = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];
const METRICS = [
  ['mae', 'Mean absolute error', 'lower is better', (v) => (v ?? 0).toFixed(2)],
  ['within_1', 'Within 1 point', 'of the human label', pct],
  ['valid_json', 'Valid JSON', 'parsed first time', pct],
  ['real_ids', 'Real evidence ids', 'cited ids that exist', pct],
  ['latency_ms', 'Latency', 'per score, lower is better', (v) => `${((v || 0) / 1000).toFixed(1)} s`],
];

function useLoad(path) {
  const [state, setState] = useState({ data: undefined, error: null });
  useEffect(() => {
    api(path).then((data) => setState({ data, error: null })).catch((e) => setState({ data: null, error: e.message }));
  }, [path]);
  return state;
}

function Verdicts({ m }) {
  const dist = m.verdict_distribution || {};
  return (
    <section className="card span-2" aria-label="verdict split">
      <div className="card-head"><h2>Verdicts</h2><span className="muted">all runs</span></div>
      <Donut
        label="verdicts"
        size={160}
        parts={VORDER.filter((k) => dist[k] !== undefined).map((k) => ({ label: VERDICT_TEXT[k], value: dist[k], cls: `c-${k}` }))}
      />
    </section>
  );
}

function Cache({ m }) {
  return (
    <section className="card span-2" aria-label="cache">
      <div className="card-head"><h2>Cache</h2><span className="muted">share served from Redis</span></div>
      <div className="ring-pair">
        <Ring value={m.cache_hit_rate_tools} label="Tool calls" size={100} />
        <Ring value={m.cache_hit_rate_verdicts} label="Verdicts" size={100} />
      </div>
      <p className="muted small">A verdict is reused only for the same idea, profile version and rubric set, so a rubric change always triggers a new evaluation.</p>
    </section>
  );
}

function Retrieval({ e }) {
  const rb = e && e.retrieval_baseline;
  return (
    <section className="card span-2" aria-label="retrieval gate">
      <div className="card-head"><h2>Retrieval gate</h2>{rb && <span className="muted">tolerance {rb.tolerance}</span>}</div>
      {rb ? (
        <>
          <div className="ring-pair">
            <Ring value={rb.recall_at_5} label="Recall at 5" size={100} />
            <Ring value={rb.mrr} label="Mean reciprocal rank" size={100} />
          </div>
          <p className="muted small">A change that lowers either by more than {rb.tolerance} fails CI.</p>
        </>
      ) : <p className="muted">No retrieval baseline stored.</p>}
    </section>
  );
}

function Latency({ m }) {
  const lat = Object.entries(m.latency_ms_by_agent || {}).sort((x, y) => y[1] - x[1]);
  return (
    <section className="card span-2" aria-label="latency">
      <div className="card-head"><h2>Mean latency per agent</h2><span className="muted">from trace records</span></div>
      <HBars rows={lat.map(([a, v]) => ({ label: a, value: v, display: `${(v / 1000).toFixed(1)} s` }))} />
    </section>
  );
}

function Drift({ d }) {
  return (
    <section className="card span-4" aria-label="drift report">
      <div className="card-head"><h2>Drift report</h2>{d && <span className="muted">{(d.at || '').slice(0, 16).replace('T', ' ')}</span>}</div>
      {!d ? <p className="muted">No drift report yet. One is written after each ingestion run.</p> : (
        <>
          {d.flags && d.flags.length > 0
            ? <div className="flagchips">{d.flags.map((f) => <span key={f} className="flagchip">{f}</span>)}</div>
            : <p className="stability stable">No drift flagged.</p>}
          <div className="drift-row">
            <div className="grow">
              <h3>Days since last fetch</h3>
              <HBars rows={Object.entries(d.days_since_fetch || {}).map(([src, n]) => ({ label: src, value: Math.max(n, 0.05), display: `${n} d`, cls: n > 3 ? 'stale' : '' }))} />
              <h3>Cards added in the latest ingestion</h3>
              <HBars rows={Object.keys(d.cards_by_source || {}).map((src) => ({ label: src, value: Math.max((d.cards_added_by_source || {})[src] || 0, 0.01), display: String((d.cards_added_by_source || {})[src] ?? '-') }))} />
            </div>
            <Ring value={d.stale_share} label="Stale cards" good={false} size={100} />
          </div>
          <p className="muted small">
            {(d.niches || []).length} niches{d.niches_added && d.niches_added.length ? `; new: ${d.niches_added.join(', ')}` : ''}{d.niches_lost && d.niches_lost.length ? `; lost: ${d.niches_lost.join(', ')}` : ''}.
            {' '}Thin tags: {(d.thin_tags || []).length ? d.thin_tags.join(', ') : 'none'}. Verdict shift: {d.verdict_shift ?? 'not enough verdicts yet'}.
          </p>
        </>
      )}
    </section>
  );
}

// One metric at a time, every model side by side; switching tabs regrows the bars
function FineTune({ e }) {
  const [metric, setMetric] = useState('mae');
  const rows = (e && e.finetune) || [];
  const [, title, hint, fmt] = METRICS.find((x) => x[0] === metric);
  const max = Math.max(...rows.map((r) => r[metric] || 0), 1e-9);
  return (
    <section className="card span-4" aria-label="evaluation">
      <div className="card-head"><h2>Fine-tuning comparison</h2><span className="muted">Guide section 6.3</span></div>
      {rows.length === 0 ? <p className="muted">No fine-tuning comparison stored yet.</p> : (
        <div data-testid="finetune-table">
          <div className="seg" role="tablist" aria-label="metric">
            {METRICS.map(([k, t]) => (
              <button key={k} type="button" role="tab" aria-selected={metric === k} className={metric === k ? 'on' : ''} onClick={() => setMetric(k)}>{t}</button>
            ))}
          </div>
          <p className="muted small">{title}, {hint}. {rows[0].n} examples per model.</p>
          <div className="columns" key={metric}>
            {rows.map((r, i) => (
              <div key={r.model} className={`col c-${i % 5}`}>
                <span className="col-val">{fmt(r[metric])}</span>
                <span className="col-bar"><i style={{ height: `${Math.max(3, ((r[metric] || 0) / max) * 100)}%`, animationDelay: `${i * 0.08}s` }} /></span>
                <span className="col-label">{r.model}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

function Registry({ r }) {
  return (
    <section className="card span-2" aria-label="registry">
      <div className="card-head"><h2>Registry</h2><span className="muted">set <code>{r.rubric_set}</code></span></div>
      <p className="muted small">Each verdict records these versions. Hover one for its file hash: a hash that changes without a version bump shows an edited file.</p>
      <ul className="reg">
        {[['Rubric', r.rubrics], ['Prompt', r.prompts]].flatMap(([kind, group]) => Object.entries(group || {}).map(([k, v]) => (
          <li key={`${kind}${k}`}>
            <span className={`reg-kind ${kind === 'Rubric' ? 'rb' : 'pr'}`}>{kind}</span>
            <span className="reg-name">{k}</span>
            <code title={`file hash ${v.sha}`}>{v.id}</code>
          </li>
        )))}
      </ul>
    </section>
  );
}

export default function Ops() {
  const metrics = useLoad('/ops/metrics');
  const drift = useLoad('/ops/drift');
  const registry = useLoad('/ops/registry');
  const evals = useLoad('/ops/evals');
  const errors = [metrics, drift, registry, evals].map((x) => x.error).filter(Boolean);
  const m = metrics.data;
  return (
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">AgenticOps (M13)</p>
        <h1>AgentOps</h1>
        <p className="muted">What the agents did, what they cost and whether they got worse: dashboard, drift report, registry and evaluation results.</p>
      </header>
      {errors.length > 0 && <p className="error" role="alert">{errors[0]}</p>}
      {m && (
        <StatStrip
          items={[
            { label: 'Runs traced', value: m.runs, testid: 'ops-runs' },
            { label: 'Verdicts', value: m.verdicts },
            { label: 'Cost per verdict', value: m.cost_per_verdict_usd, format: (v) => `$${v.toFixed(5)}` },
            { label: 'Model fallbacks', value: m.fallbacks },
            { label: 'Approvals asked', value: m.approvals },
            { label: 'Approvals declined', value: m.approvals_declined },
            { label: 'Blocked injections', value: m.blocked_injections, tone: m.blocked_injections > 0 ? 'warn' : '' },
          ]}
        />
      )}
      <div className="bento">
        {m && <Verdicts m={m} />}
        {m && <Cache m={m} />}
        {evals.data && <Retrieval e={evals.data} />}
        {drift.data !== undefined && !drift.error && <Drift d={drift.data} />}
        {m && <Latency m={m} />}
        {evals.data && <FineTune e={evals.data} />}
        {registry.data && <Registry r={registry.data} />}
      </div>
    </main>
  );
}
