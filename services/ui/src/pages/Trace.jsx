import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api.js';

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
  const W = 900;
  const plot = W - LABEL_W - 16;
  const X = (t) => LABEL_W + ((t - t0) / (t1 - t0)) * plot;
  const H = spans.length * ROW + 30;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((f) => t0 + f * (t1 - t0));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="waterfall" data-testid="waterfall">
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
  const rows = Object.entries(byAgent);
  const maxLat = Math.max(...rows.map(([, v]) => v.latency_ms), 1);
  const totalCost = rows.reduce((a, [, v]) => a + v.cost_usd, 0) || 1;
  return (
    <div className="agent-bars">
      {rows.map(([a, v]) => (
        <div key={a} className="ab-row">
          <code>{a}</code>
          <span className="ab-track" title={`${Math.round(v.latency_ms)} ms`}><i style={{ width: `${(v.latency_ms / maxLat) * 100}%` }} /></span>
          <span className="ab-val">{(v.latency_ms / 1000).toFixed(1)} s</span>
          <span className="ab-share" title={money(v.cost_usd)}><i style={{ width: `${(v.cost_usd / totalCost) * 100}%` }} /></span>
          <span className="ab-val">{money(v.cost_usd)}</span>
          <span className="muted ab-meta">{v.steps} records, {v.tokens} tokens</span>
        </div>
      ))}
      <p className="muted small">Blue: total time spent by the agent. Amber: its share of the run's cost.</p>
    </div>
  );
}

export default function Trace() {
  const { runId } = useParams();
  const [trace, setTrace] = useState(null);
  const [run, setRun] = useState(null);
  const [error, setError] = useState(null);
  const [open, setOpen] = useState(null);
  const [kind, setKind] = useState('all');

  useEffect(() => {
    api(`/runs/${runId}/trace`).then(setTrace).catch((e) => setError(e.message));
    api(`/runs/${runId}`).then(setRun).catch(() => setRun(null));
  }, [runId]);

  const records = trace ? trace.records.filter((r) => kind === 'all' || r.kind === kind) : [];
  const s = trace && trace.summary;
  const picked = trace && open !== null ? trace.records.find((r) => r.step_id === open) : null;

  return (
    <main>
      <header className="page-head">
        <p className="eyebrow">AgenticOps: trace</p>
        <h1>Run {runId}</h1>
        <p className="muted">Every agent step, tool call and model call of this run writes a trace record under one run id (Guide section 2.3).</p>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {!trace && !error && <div className="card skeleton" aria-label="Loading trace" />}
      {s && (
        <>
          <div className="tiles">
            <div className="tile"><span>Records</span><strong data-testid="trace-steps">{s.steps}</strong></div>
            <div className="tile"><span>Cost</span><strong>{money(s.cost_usd)}</strong></div>
            <div className="tile"><span>Tokens</span><strong>{s.tokens}</strong></div>
            <div className="tile"><span>Errors</span><strong>{s.errors}</strong></div>
            {run && <div className="tile"><span>Status</span><strong>{run.status}</strong></div>}
          </div>
          <section className="card">
            <div className="row between">
              <h2>Timeline</h2>
              <div className="legend" role="group" aria-label="Filter by kind">
                {KINDS.map(([k, label]) => (
                  <button key={k} type="button" className={`lg lg-${k}${kind === k ? ' on' : ''}`} aria-pressed={kind === k} onClick={() => setKind(kind === k ? 'all' : k)}>
                    <i />{label}
                  </button>
                ))}
              </div>
            </div>
            <Waterfall records={records} open={open} onOpen={(id) => setOpen(open === id ? null : id)} />
            {picked && (
              <div className="tr-detail" data-testid="trace-detail">
                <strong>Step {picked.step_id}: <code>{picked.agent}</code> {picked.kind.replace('_', ' ')} {picked.tool || picked.model || ''}</strong>
                <span className="muted">
                  {(picked.tokens_in || 0) + (picked.tokens_out || 0)} tokens, {money(picked.cost_usd)}, {picked.latency_ms || 0} ms
                  {picked.retries > 0 ? `, ${picked.retries} retr${picked.retries === 1 ? 'y' : 'ies'}` : ''}{picked.cache_hit ? ', cache hit' : ''}
                </span>
                {picked.error && <p className="error">error: {picked.error}</p>}
                <p><strong>Input</strong></p><pre>{picked.input || '-'}</pre>
                <p><strong>Output</strong></p><pre>{picked.output || '-'}</pre>
              </div>
            )}
            {!picked && <p className="muted small">Select a bar to see its full input and output.</p>}
          </section>
          <section className="card">
            <h2>By agent</h2>
            <AgentBars byAgent={s.by_agent} />
          </section>
        </>
      )}
    </main>
  );
}
