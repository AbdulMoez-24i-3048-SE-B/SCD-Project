import { useEffect, useState } from 'react';
import { api } from '../api.js';
import AiAnswer, { agentLabel } from './AiAnswer.jsx';
import { StatStrip } from './viz.jsx';

const money = (n) => `$${(n || 0).toFixed(5)}`;
const KINDS = [['decision', 'Decisions'], ['tool_call', 'Tool calls'], ['llm_call', 'Model calls']];
const LABEL_W = 210;
const ROW = 28;

// Trace records carry the time they finished and how long they took, so each
// bar runs from ts - latency to ts. Decisions take no time and show as marks.
function Waterfall({ records, open, onOpen }) {
  if (records.length === 0) return <p className="muted">No records of this kind.</p>;
  const spans = records.map((r) => {
    const end = Date.parse(r.ts);
    return { r, start: end - (r.latency_ms || 0), end };
  });
  const t0 = Math.min(...spans.map((x) => x.start));
  const t1 = Math.max(...spans.map((x) => x.end), t0 + 1000);
  const W = 780;
  const plot = W - LABEL_W - 16;
  const X = (t) => LABEL_W + ((t - t0) / (t1 - t0)) * plot;
  const H = spans.length * ROW + 30;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => t0 + f * (t1 - t0));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="waterfall" data-testid="waterfall" aria-label="timeline of trace records">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={X(t)} x2={X(t)} y1={0} y2={H - 22} className="grid-line" />
          <text x={X(t)} y={H - 6} className="wf-tick">{Math.round((t - t0) / 1000)} s</text>
        </g>
      ))}
      {spans.map(({ r, start, end }, i) => {
        const y = i * ROW + 4;
        const x = X(start);
        const w = Math.max(X(end) - x, 0);
        const cls = `wf-bar k-${r.kind}${r.error ? ' err' : ''}${open === r.step_id ? ' sel' : ''}`;
        return (
          <g
            key={`${r.step_id}-${r.ts}`}
            className={cls}
            role="button"
            tabIndex={0}
            aria-label={`Step ${r.step_id}, ${r.agent}, ${r.kind.replace('_', ' ')}, ${r.latency_ms || 0} ms${r.error ? ', error' : ''}`}
            onClick={() => onOpen(r.step_id)}
            onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), onOpen(r.step_id))}
            style={{ animationDelay: `${i * 0.06}s` }}
          >
            <rect x={0} y={y - 2} width={W} height={ROW} className="wf-hit" />
            <text x={8} y={y + 15} className="wf-agent">{r.step_id}. {r.agent}</text>
            {w < 3
              ? <path d={`M${x} ${y + 3} l7 7 l-7 7 l-7 -7 z`} className="wf-mark" />
              : <rect x={x} y={y + 3} width={w} height={ROW - 10} rx="4" className="wf-span" />}
            <text
              x={x + w > W - 220 ? x - 12 : x + Math.max(w, 6) + 8}
              y={y + 15}
              className="wf-note"
              textAnchor={x + w > W - 220 ? 'end' : 'start'}
            >
              {r.error ? 'error' : r.tool || r.model || r.output.slice(0, 28)}{r.latency_ms ? `  ${(r.latency_ms / 1000).toFixed(1)} s` : ''}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function AgentBars({ byAgent }) {
  const rows = Object.entries(byAgent).sort((x, y) => y[1].latency_ms - x[1].latency_ms);
  const maxLat = Math.max(...rows.map(([, v]) => v.latency_ms), 1);
  const totalCost = rows.reduce((a, [, v]) => a + v.cost_usd, 0) || 1;
  return (
    <div className="agent-bars">
      {rows.map(([a, v]) => (
        <div key={a} className="ab-row">
          <div className="ab-top"><code>{a}</code><span className="muted ab-meta">{v.steps} records, {v.tokens} tokens</span></div>
          <span className="ab-track" title={`${Math.round(v.latency_ms)} ms`}><i style={{ width: `${(v.latency_ms / maxLat) * 100}%` }} /></span>
          <span className="ab-val">{(v.latency_ms / 1000).toFixed(1)} s</span>
          <span className="ab-share" title={money(v.cost_usd)}><i style={{ width: `${(v.cost_usd / totalCost) * 100}%` }} /></span>
          <span className="ab-val">{money(v.cost_usd)}</span>
        </div>
      ))}
      <p className="muted small"><span className="key k-time" />time spent by the agent <span className="key k-cost" />its share of the run's cost</p>
    </div>
  );
}

const DONE = ['done', 'failed', 'stopped'];
const isLive = (r) => Boolean(r && r.status && !DONE.includes(r.status));

// The trace of one run: a timeline of every record on the left, the record
// you select on the right. Used on the trace page and in the trace drawer.
export default function TraceView({ runId, embedded = false }) {
  const [trace, setTrace] = useState(null);
  const [run, setRun] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);
  const [kind, setKind] = useState('all');
  const [view, setView] = useState('timeline');

  useEffect(() => {
    let stop = false;
    let timer;
    async function load() {
      try {
        const [t, r] = await Promise.all([
          api(`/runs/${runId}/trace`),
          api(`/runs/${runId}`).catch(() => null),
        ]);
        if (stop) return;
        setTrace(t);
        setRun(r);
        // Keep the trace moving while the run is still going
        if (isLive(r)) timer = setTimeout(() => { void load(); }, 3000);
      } catch (e) {
        if (!stop) setError(e.message);
      }
    }
    void load();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [runId]);

  if (error) return <p className="error" role="alert">{error}</p>;
  if (!trace) return <TraceSkeleton />;

  const s = trace.summary;
  const records = trace.records.filter((r) => kind === 'all' || r.kind === kind);
  const picked = open !== null ? trace.records.find((r) => r.step_id === open) : null;
  const live = isLive(run);

  const answers = trace.records.filter((r) => r.kind === 'llm_call' || r.kind === 'decision');
  return (
    <div className={`trace-view${embedded ? ' embedded' : ''}`}>
      <StatStrip
        items={[
          { label: 'Records', value: s.steps, testid: 'trace-steps' },
          { label: 'Cost', value: s.cost_usd, format: money },
          { label: 'Tokens', value: s.tokens },
          { label: 'Errors', value: s.errors, tone: s.errors > 0 ? 'bad' : '' },
          ...(run ? [{ label: 'Status', value: null, text: live ? `${run.status}…` : run.status, tone: live ? 'live' : '' }] : []),
        ]}
      />
      <div className="tv-grid">
        <div className="tv-main">
          <div className="seg tv-tabs" role="tablist" aria-label="trace view">
            <button type="button" role="tab" aria-selected={view === 'timeline'} className={view === 'timeline' ? 'on' : ''} onClick={() => setView('timeline')}>Timeline</button>
            <button type="button" role="tab" aria-selected={view === 'answers'} className={view === 'answers' ? 'on' : ''} onClick={() => setView('answers')}>
              AI answers ({trace.records.filter((r) => r.kind === 'llm_call').length})
            </button>
            {live && <span className="tv-live"><span className="live-dot" aria-hidden="true" />updating</span>}
          </div>
          {view === 'timeline' ? (
            <div className="tab-panel" key="timeline">
              <section className="card">
                <div className="row between">
                  <h2>Timeline</h2>
                  <fieldset className="legend">
                    <legend className="sr-only">Filter by kind</legend>
                    {KINDS.map(([k, label]) => (
                      <button key={k} type="button" className={`lg lg-${k}${kind === k ? ' on' : ''}`} aria-pressed={kind === k} onClick={() => setKind(kind === k ? 'all' : k)}>
                        <i />{label}
                      </button>
                    ))}
                  </fieldset>
                </div>
                <Waterfall records={records} open={open} onOpen={(id) => setOpen(open === id ? null : id)} />
              </section>
              <section className="card">
                <h2>By agent</h2>
                <AgentBars byAgent={s.by_agent} />
              </section>
            </div>
          ) : (
            <div className="tab-panel" key="answers">
              <ol className="convo" data-testid="ai-answers">
                {answers.length === 0 && <li className="muted">No model calls in this run yet.</li>}
                {answers.map((r) => (
                  <li key={`${r.step_id}-${r.ts}`} className={`cv cv-${r.kind}${open === r.step_id ? ' on' : ''}`}>
                    {r.kind === 'decision' ? (
                      <p className="cv-note"><span>{agentLabel(r.agent)}</span>{r.output}</p>
                    ) : (
                      <button type="button" className="cv-msg" onClick={() => setOpen(r.step_id)} aria-pressed={open === r.step_id}>
                        <span className="cv-who"><b>{agentLabel(r.agent)}</b><span className="muted">{r.model || 'model'}, step {r.step_id}</span></span>
                        <AiAnswer record={r} compact />
                      </button>
                    )}
                  </li>
                ))}
              </ol>
            </div>
          )}
        </div>
        <aside className="inspector" aria-label="record detail">
          {picked ? (
            <div className="tr-detail" data-testid="trace-detail" key={picked.step_id}>
              <p className="eyebrow">Step {picked.step_id}</p>
              <h3 className="insp-title"><code>{picked.agent}</code> {picked.kind.replace('_', ' ')}</h3>
              <dl className="kv2">
                <div><dt>Tool or model</dt><dd>{picked.tool || picked.model || '-'}</dd></div>
                <div><dt>Tokens</dt><dd>{(picked.tokens_in || 0) + (picked.tokens_out || 0)}</dd></div>
                <div><dt>Cost</dt><dd>{money(picked.cost_usd)}</dd></div>
                <div><dt>Latency</dt><dd>{picked.latency_ms || 0} ms</dd></div>
                {picked.retries > 0 && <div><dt>Retries</dt><dd>{picked.retries}</dd></div>}
                {picked.cache_hit && <div><dt>Cache</dt><dd>hit</dd></div>}
              </dl>
              {picked.error && <p className="error">error: {picked.error}</p>}
              {picked.kind === 'llm_call' && (
                <>
                  <p className="kv-h">What the model answered</p>
                  <AiAnswer record={picked} />
                </>
              )}
              <p className="kv-h">Input</p><pre>{picked.input || '-'}</pre>
              <p className="kv-h">Output</p><pre>{picked.output || '-'}</pre>
            </div>
          ) : (
            <div className="insp-empty">
              <svg viewBox="0 0 120 60" aria-hidden="true"><rect x="8" y="10" width="44" height="8" rx="4" /><rect x="30" y="26" width="70" height="8" rx="4" className="hl" /><rect x="58" y="42" width="30" height="8" rx="4" /></svg>
              <p>Select a bar in the timeline, or an answer, to read its full input and output here.</p>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

function TraceSkeleton() {
  return (
    <div className="trace-view" aria-label="Loading trace">
      <div className="statstrip">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="stat2 sk-block" style={{ height: 66 }} />)}</div>
      <div className="tv-grid">
        <div className="tv-main">
          <div className="sk-block" style={{ height: 36, width: 240, borderRadius: 999 }} />
          <div className="card sk-card">{[90, 70, 82, 55, 64, 40].map((w, i) => <div key={i} className="sk-line" style={{ width: `${w}%`, marginLeft: `${i * 4}%` }} />)}</div>
        </div>
        <div className="inspector sk-card"><div className="sk-line" style={{ width: '40%' }} /><div className="sk-line" style={{ width: '80%' }} /><div className="sk-block" style={{ height: 160 }} /></div>
      </div>
    </div>
  );
}
