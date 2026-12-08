import { useEffect, useRef, useState } from 'react';
import { api, streamRun } from '../api.js';
import WorkflowSteps from './WorkflowSteps.jsx';

// Shows the running agent, its tool calls and its spend as they happen (U3),
// and handles clarifying questions (U5) and approval prompts (U4).
export default function LiveRun({ runId, onDone, kind = 'validate', stream = streamRun }) {
  const [events, setEvents] = useState([]);
  const [question, setQuestion] = useState(null);
  const [approval, setApproval] = useState(null);
  const [answers, setAnswers] = useState({});
  const [spend, setSpend] = useState({ cost_usd: 0, tokens: 0, steps: 0 });
  const [error, setError] = useState(null);
  const doneRef = useRef(onDone);
  doneRef.current = onDone;

  useEffect(() => {
    const ctrl = new AbortController();
    setEvents([]);
    stream(
      runId,
      (ev) => {
        setEvents((list) => [...list, ev]);
        if (ev.type === 'spend') setSpend({ cost_usd: ev.cost_usd, tokens: ev.tokens, steps: ev.steps });
        if (ev.type === 'question') setQuestion(ev.questions);
        if (ev.type === 'approval_needed') setApproval(ev);
        if (ev.type === 'approval_result') setApproval(null);
        if (ev.type === 'done') doneRef.current && doneRef.current(ev);
      },
      ctrl.signal,
    ).catch((e) => {
      if (e.name !== 'AbortError') setError(e.message);
    });
    return () => ctrl.abort();
  }, [runId, stream]);

  const current = [...events].reverse().find((e) => e.type === 'step');
  // Each tool call is tagged with the step that was running when it arrived,
  // so the pipeline can show calls under the step they belong to.
  const calls = [];
  let stepNow = null;
  for (const e of events) {
    if (e.type === 'step') stepNow = e.agent;
    if (e.type === 'tool_call') calls.push({ ...e, step: stepNow });
  }
  const seen = events.filter((e) => e.type === 'step').map((e) => e.agent);
  const rounds = seen.filter((a) => a === 'ideate').length;
  const cacheHit = events.find((e) => e.type === 'cache' && e.hit);

  async function sendAnswers(e) {
    e.preventDefault();
    await api(`/runs/${runId}/answer`, { method: 'POST', body: { answers } });
    setQuestion(null);
  }

  async function decide(approve) {
    await api(`/runs/${runId}/approve`, { method: 'POST', body: { approve } });
    setApproval(null);
  }

  return (
    <section className="card live" aria-label="live run">
      <div className="live-head">
        <span className="pulse" aria-hidden="true" />
        <div className="live-agent">
          <span className="eyebrow">Running</span>
          <strong data-testid="current-agent">{current ? current.agent.replace(/_/g, ' ') : 'starting'}</strong>
        </div>
        <div className="meters" aria-hidden="true">
          <span className="meter-tile" key={`c${spend.cost_usd}`}><b>${spend.cost_usd.toFixed(4)}</b>spent</span>
          <span className="meter-tile" key={`t${spend.tokens}`}><b>{spend.tokens}</b>tokens</span>
          <span className="meter-tile" key={`s${spend.steps}`}><b>{spend.steps}</b>steps</span>
        </div>
        <span className="sr-only" data-testid="spend">
          ${spend.cost_usd.toFixed(4)} spent, {spend.tokens} tokens, {spend.steps} steps
        </span>
      </div>
      <div className="live-bar" aria-hidden="true"><i /></div>
      <WorkflowSteps kind={kind} seen={seen} current={current ? current.agent : null} calls={calls} rounds={rounds} />
      {cacheHit && (
        <p className="chip cache" data-testid="cache-hit">
          Cache hit{cacheHit.what ? `: ${cacheHit.what}` : ': verdict served from cache'}
        </p>
      )}
      <p className="muted trace-link">
        Every step is traced under run <code>{runId}</code>. <a href={`/runs/${runId}/trace`} target="_blank" rel="noreferrer">Open the trace</a>
      </p>
      {calls.length > 0 && (
        <details className="call-log">
          <summary>All tool calls ({calls.length})</summary>
          <ul className="calls">
            {calls.slice(-20).map((c, i) => (
              <li key={i}><code>{c.agent}</code> called <code>{c.tool}</code></li>
            ))}
          </ul>
        </details>
      )}

      {question && (
        <form className="question" onSubmit={sendAnswers}>
          <h3>A quick question that changes the result</h3>
          {question.map((q) => (
            <label key={q.id}>
              {q.text}
              <input
                required
                value={answers[q.id] || ''}
                onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
              />
            </label>
          ))}
          <button type="submit">Send answer</button>
        </form>
      )}

      {approval && (
        <div className="approval" role="alertdialog" aria-label="approval needed">
          <h3>Approval needed</h3>
          <p>{approval.action}</p>
          <p className="muted">Estimated cost ${approval.cost_usd.toFixed(3)}; spent so far ${approval.spent_usd.toFixed(3)}.</p>
          <div className="row">
            <button type="button" onClick={() => decide(true)}>Approve</button>
            <button type="button" className="secondary" onClick={() => decide(false)}>Decline</button>
          </div>
        </div>
      )}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
