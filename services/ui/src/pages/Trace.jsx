import { Fragment, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api.js';

const money = (n) => `$${(n || 0).toFixed(5)}`;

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
            <h2>By agent</h2>
            <div className="table-wrap">
              <table className="mini">
                <thead><tr><th>Agent</th><th>Records</th><th>Tokens</th><th>Cost</th><th>Total latency</th></tr></thead>
                <tbody>
                  {Object.entries(s.by_agent).map(([a, v]) => (
                    <tr key={a}><td><code>{a}</code></td><td>{v.steps}</td><td>{v.tokens}</td><td>{money(v.cost_usd)}</td><td>{Math.round(v.latency_ms)} ms</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
          <section className="card">
            <div className="row between">
              <h2>Records</h2>
              <label className="inline">
                <span className="muted">Kind</span>
                <select aria-label="Filter by kind" value={kind} onChange={(e) => setKind(e.target.value)}>
                  <option value="all">All</option>
                  <option value="decision">Decisions</option>
                  <option value="tool_call">Tool calls</option>
                  <option value="llm_call">Model calls</option>
                </select>
              </label>
            </div>
            <div className="table-wrap">
              <table className="mini trace">
                <thead>
                  <tr><th>Step</th><th>Time</th><th>Agent</th><th>Kind</th><th>Tool / model</th><th>Tokens</th><th>Cost</th><th>Latency</th><th>Result</th></tr>
                </thead>
                <tbody>
                  {records.map((r) => (
                    <Fragment key={`${r.step_id}-${r.ts}`}>
                      <tr className={r.error ? 'err' : ''} onClick={() => setOpen(open === r.step_id ? null : r.step_id)}>
                        <td>{r.step_id}</td>
                        <td>{(r.ts || '').slice(11, 19)}</td>
                        <td><code>{r.agent}</code></td>
                        <td>{r.kind.replace('_', ' ')}</td>
                        <td>{r.tool || r.model || '-'}{r.cache_hit ? ' (cache hit)' : ''}</td>
                        <td>{(r.tokens_in || 0) + (r.tokens_out || 0) || '-'}</td>
                        <td>{r.cost_usd ? money(r.cost_usd) : '-'}</td>
                        <td>{r.latency_ms ? `${r.latency_ms} ms` : '-'}</td>
                        <td className="cut">{r.error ? `error: ${r.error}` : r.output}</td>
                      </tr>
                      {open === r.step_id && (
                        <tr className="detail">
                          <td colSpan={9}>
                            <p><strong>Input</strong></p><pre>{r.input || '-'}</pre>
                            <p><strong>Output</strong></p><pre>{r.output || '-'}</pre>
                            {r.retries > 0 && <p className="muted">Retries: {r.retries}</p>}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="muted">Select a row to see its full input and output.</p>
          </section>
        </>
      )}
    </main>
  );
}
