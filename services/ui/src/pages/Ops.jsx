import { useEffect, useState } from 'react';
import { api } from '../api.js';
import Select from '../components/Select.jsx';
import { SkCard, SkStrip } from '../components/Skeleton.jsx';
import { CountUp, Donut, HBars, Ring, StatStrip, VERDICT_TEXT } from '../components/viz.jsx';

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

function modelSource(models) {
  if (models === null) return 'Asking the provider for its models…';
  return models.source === 'provider' ? 'List from the provider for the key in use.' : 'From LLM_MODELS in .env.';
}

const pctOf = (rem, lim) => (typeof rem === 'number' && typeof lim === 'number' && lim > 0 ? rem / lim : null);

// Groq writes resets like "12.487s" or "21m36.2s"; shown rounded for reading
function shortReset(r) {
  if (!r) return '';
  let total = 0;
  const unit = { ms: 0.001, s: 1, m: 60, h: 3600 };
  let num = '';
  let u = '';
  for (const ch of `${r} `) {
    if ((ch >= '0' && ch <= '9') || ch === '.') {
      if (u) { total += Number(num) * (unit[u] || 0); num = ''; u = ''; }
      num += ch;
    } else if (ch >= 'a' && ch <= 'z') u += ch;
    else if (num) { total += Number(num) * (unit[u] || 0); num = ''; u = ''; }
  }
  const t = Math.round(total);
  if (t < 60) return `${t} s`;
  if (t < 3600) return `${Math.floor(t / 60)} min ${t % 60} s`;
  return `${Math.floor(t / 3600)} h ${Math.round((t % 3600) / 60)} min`;
}

function LimitBar({ label, remaining, limit, reset }) {
  const f = pctOf(remaining, limit);
  if (f === null) return null;
  const used = limit - remaining;
  return (
    <span className="lim">
      <span className="lim-top">
        <span>{label}</span>
        <b className={f < 0.15 ? 'low' : ''}>{Math.round((1 - f) * 100)}% used</b>
      </span>
      <span className={`lim-bar${f < 0.15 ? ' low' : ''}`}><i style={{ width: `${f * 100}%` }} /></span>
      <span className="lim-sub muted">
        <span>{used.toLocaleString()} used, {remaining.toLocaleString()} of {limit.toLocaleString()} left</span>
        {reset && <span>resets in {shortReset(reset)}</span>}
      </span>
    </span>
  );
}

function ago(ts) {
  if (!ts) return null;
  const s = Math.max(0, Math.round(Date.now() / 1000 - ts));
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  return `${Math.round(s / 3600)} h ago`;
}

function KeyCard({ k, busy, onPick }) {
  const L = k.limits || {};
  const perCall = k.calls ? Math.round(k.tokens_used / k.calls) : 0;
  const last = ago(k.last_at);
  return (
    <button
      type="button"
      role="radio"
      aria-checked={k.active}
      className={`key-card${k.active ? ' on' : ''}${k.limited ? ' limited' : ''}`}
      disabled={busy}
      onClick={() => !k.active && onPick()}
    >
      <span className="kc-head">
        <b>{k.name}</b>
        {k.active && <span className="kc-badge">in use</span>}
        {k.limited && <span className="kc-badge bad">limit hit, {k.limited_for_s}s</span>}
      </span>
      <span className="kc-body">
        <span className="kc-usage">
          <span className="kc-big"><CountUp value={k.tokens_used} format={(v) => Math.round(v).toLocaleString()} /></span>
          <span className="muted small">tokens used through this key</span>
          <span className="kc-stats">
            <span><b>{k.calls}</b> calls</span>
            <span><b>{perCall.toLocaleString()}</b> tokens a call</span>
            {last && <span>last call {last}{k.last_status ? `, status ${k.last_status}` : ''}</span>}
          </span>
        </span>
        <span className="kc-limits">
          <LimitBar label="Tokens per minute" remaining={L.tokens_remaining} limit={L.tokens_limit} reset={L.tokens_reset} />
          <LimitBar label="Requests per day" remaining={L.requests_remaining} limit={L.requests_limit} reset={L.requests_reset} />
          {!L.tokens_limit && <span className="muted small">Limits show after the first call through this key.</span>}
        </span>
      </span>
    </button>
  );
}

// API keys by provider: names, usage and limits only. Switching a key or the
// model takes effect on the next call; the tools layer keeps the key values.
function Keys() {
  const [groups, setGroups] = useState(null);
  const [models, setModels] = useState(null);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let stop = false;
    let timer;
    async function load() {
      try {
        const r = await api('/ops/keys');
        if (!stop) setGroups(r.groups);
      } catch (e) {
        if (!stop) setError(e.message);
      }
      if (!stop) timer = setTimeout(() => { void load(); }, 10000);
    }
    void load();
    api('/ops/keys/models').then((r) => !stop && setModels(r)).catch(() => !stop && setModels({ models: [], source: 'none' }));
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, []);

  async function choose(group, slot) {
    setBusy(`${group}${slot}`);
    setError(null);
    try {
      setGroups((await api('/ops/keys/active', { method: 'POST', body: { group, slot } })).groups);
      if (group === 'llm') setModels((await api('/ops/keys/models')));
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  async function useModel(model) {
    setBusy('model');
    setError(null);
    try {
      setGroups((await api('/ops/keys/model', { method: 'POST', body: { model } })).groups);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  if (!groups) {
    return (
      <section className="card span-6 keys" aria-label="API keys">
        <div className="card-head"><h2>API keys</h2></div>
        {error ? <p className="error">{error}</p> : <div className="keys-grid">{[0, 1, 2].map((i) => <div key={i} className="sk-block" style={{ height: 150 }} />)}</div>}
      </section>
    );
  }
  const llm = groups.find((g) => g.group === 'llm');
  const others = groups.filter((g) => g.group !== 'llm');
  const modelList = models ? [...new Set([llm.model, ...models.models].filter(Boolean))] : [llm.model];
  return (
    <section className="card span-6 keys" aria-label="API keys">
      <div className="card-head">
        <h2>API keys</h2>
        <span className="muted">Names only: the keys stay in the tools layer. Usage and limits come from the provider.</span>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="keys-top">
        <div>
          <p className="kv-h">{llm.label}{llm.host ? `, ${llm.host}` : ''}</p>
          {llm.keys.length === 0 && <p className="muted">No key set. Add LLM_API_KEY to .env.</p>}
          <div className="keys-grid" role="radiogroup" aria-label="Language model key">
            {llm.keys.map((k) => <KeyCard key={k.slot} k={k} busy={busy !== null} onPick={() => choose('llm', k.slot)} />)}
          </div>
        </div>
        <div className="model-pick">
          <p className="kv-h">Model</p>
          <label className="sr-only" htmlFor="model-select">Model</label>
          <Select id="model-select" value={llm.model} disabled={busy !== null || modelList.length < 2} onChange={(e) => useModel(e.target.value)}>
            {modelList.map((m) => <option key={m} value={m}>{m}</option>)}
          </Select>
          <p className="muted small">{modelSource(models)}</p>
        </div>
      </div>
      <div className="keys-others">
        {others.map((g) => (
          <div key={g.group} className="ko">
            <b>{g.label}</b>
            {g.keys.length === 0 ? <span className="muted small">not set</span> : (
              <div className="seg" role="radiogroup" aria-label={`${g.label} key`}>
                {g.keys.map((k) => (
                  <button key={k.slot} type="button" role="radio" aria-checked={k.active} className={k.active ? 'on' : ''} disabled={busy !== null} onClick={() => !k.active && choose(g.group, k.slot)}>
                    {k.name}{k.calls ? ` (${k.calls})` : ''}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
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
      {metrics.data === undefined && <SkStrip n={7} />}
      <div className="bento">
        <Keys />
        {m ? <Verdicts m={m} /> : metrics.data === undefined && <SkCard className="span-2" height={260} />}
        {m ? <Cache m={m} /> : metrics.data === undefined && <SkCard className="span-2" height={260} />}
        {evals.data ? <Retrieval e={evals.data} /> : evals.data === undefined && <SkCard className="span-2" height={260} />}
        {drift.data !== undefined ? !drift.error && <Drift d={drift.data} /> : <SkCard className="span-4" height={320} lines={[30, 80, 70, 90, 60]} />}
        {m ? <Latency m={m} /> : metrics.data === undefined && <SkCard className="span-2" height={320} lines={[80, 65, 50, 40, 30]} />}
        {evals.data ? <FineTune e={evals.data} /> : evals.data === undefined && <SkCard className="span-4" height={340} />}
        {registry.data ? <Registry r={registry.data} /> : registry.data === undefined && <SkCard className="span-2" height={340} lines={[90, 90, 90, 90, 90, 90]} />}
      </div>
    </main>
  );
}
