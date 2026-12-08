import { useEffect, useRef, useState } from 'react';
import { api, streamRun } from '../api.js';
import { agentLabel, describeAnswer, describeDecision } from './AiAnswer.jsx';
import { useClickOutside } from './autoplay.jsx';
import { TraceLink } from './TraceDrawer.jsx';
import { CountUp } from './viz.jsx';
import WorkflowSteps, { WORKFLOWS } from './WorkflowSteps.jsx';

// What each orchestrator state means, in the words shown in the activity feed
const NOTE = {
  cache: 'Looked for a cached verdict for this idea and profile',
  intake: 'Read the idea and your profile',
  clarify: 'Asked a question whose answer changes the result',
  evidence: 'Retrieved evidence cards from the knowledge base',
  deep_search: 'Scouted the sources live for more evidence',
  score: 'Four scorers rated the idea, each citing evidence; features computed from the cards',
  verdict: 'The verdict engine applied the gates, weights and thresholds',
  challenge: 'The Skeptic objected, the critic checked the claims, sensitivity was tested',
  save: 'Saved the verdict card with its trace and cost',
  niches: 'Picked niches and trends that fit your profile',
  ideate: 'The Ideator proposed ideas citing gap evidence',
  gaps: 'The Gap Analyst added complaints and missing features',
  skeptic: 'The Skeptic argued against each idea with evidence',
  critic: 'The critic kept only objections backed by evidence',
  validate: 'Surviving ideas went through the Validate workflow',
  rank: 'Ranked the ideas by verdict and score',
};

const clock = (ms) => {
  const s = Math.max(0, Math.floor(ms / 1000));
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
};
const secs = (ms) => `${(ms / 1000).toFixed(1)} s`;

// One entry per step the orchestrator entered, with the tool calls made while it ran
function activity(events, steps) {
  const entries = [];
  const rounds = {};
  let cur = null;
  for (const e of events) {
    if (e.type === 'step') {
      rounds[e.agent] = (rounds[e.agent] || 0) + 1;
      cur = { key: entries.length, agent: e.agent, idx: steps.findIndex((s) => s.states.includes(e.agent)), round: rounds[e.agent], t: e._t, calls: [] };
      entries.push(cur);
    } else if (e.type === 'tool_call') {
      if (!cur) {
        cur = { key: 0, agent: e.agent, idx: -1, round: 1, t: e._t, calls: [] };
        entries.push(cur);
      }
      cur.calls.push(e);
    }
  }
  return entries;
}

// Shows the running agent, its tool calls and its spend as they happen (U3),
// and handles clarifying questions (U5) and approval prompts (U4).
export default function LiveRun({ runId, onDone, kind = 'validate', stream = streamRun }) {
  const [events, setEvents] = useState([]);
  const [question, setQuestion] = useState(null);
  const [approval, setApproval] = useState(null);
  const [answers, setAnswers] = useState({});
  const [spend, setSpend] = useState({ cost_usd: 0, tokens: 0, steps: 0 });
  const [error, setError] = useState(null);
  const [mounted] = useState(() => Date.now());
  const [now, setNow] = useState(() => Date.now());
  const [ended, setEnded] = useState(null);
  const [focus, setFocus] = useState(null);
  const doneRef = useRef(onDone);
  const cardRefs = useRef({});
  doneRef.current = onDone;

  useEffect(() => {
    const ctrl = new AbortController();
    setEvents([]);
    stream(
      runId,
      (raw) => {
        const ev = { ...raw, _t: raw.ts ? raw.ts * 1000 : Date.now() };
        setEvents((list) => [...list, ev]);
        if (ev.type === 'spend') setSpend({ cost_usd: ev.cost_usd, tokens: ev.tokens, steps: ev.steps });
        if (ev.type === 'question') setQuestion(ev.questions);
        if (ev.type === 'approval_needed') setApproval(ev);
        if (ev.type === 'approval_result') setApproval(null);
        if (ev.type === 'done') {
          setEnded(ev._t);
          doneRef.current && doneRef.current(ev);
        }
      },
      ctrl.signal,
    ).catch((e) => {
      if (e.name !== 'AbortError') setError(e.message);
    });
    return () => ctrl.abort();
  }, [runId, stream]);

  useEffect(() => {
    if (ended) return undefined;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [ended]);

  const steps = WORKFLOWS[kind] || WORKFLOWS.validate;
  const current = [...events].reverse().find((e) => e.type === 'step');
  const entries = activity(events, steps);
  const calls = entries.flatMap((en) => en.calls.map((c) => ({ ...c, step: en.agent })));
  const seen = events.filter((e) => e.type === 'step').map((e) => e.agent);
  const rounds = seen.filter((a) => a === 'ideate').length;
  const cacheHit = events.find((e) => e.type === 'cache' && e.hit);
  const cachedScorers = events.filter((e) => e.type === 'cache' && e.hit && (e.what || '').startsWith('scorers ')).flatMap((e) => e.what.slice(8).split(','));
  const finished = Boolean(ended);
  const started = events.length ? events[0]._t : mounted;

  function pickStep(i) {
    const hit = [...entries].reverse().find((en) => en.idx === i);
    if (!hit) return;
    setFocus(hit.key);
    const el = cardRefs.current[hit.key];
    if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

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
    <div className="live-grid">
    <section className={`card live${finished ? ' finished' : ''}`} aria-label="live run">
      <div className="live-head">
        <span className="pulse" aria-hidden="true" />
        <div className="live-agent">
          <span className="eyebrow">{finished ? 'Finished' : 'Running'}</span>
          <strong data-testid="current-agent">{current ? current.agent.replaceAll('_', ' ') : 'starting'}</strong>
        </div>
        <span className="live-clock" aria-label="elapsed time">{clock(Math.max(0, (ended || now) - started))}</span>
        <div className="meters" aria-hidden="true">
          <span className="meter-tile" key={`c${spend.cost_usd}`}><b><CountUp value={spend.cost_usd} format={(v) => `$${v.toFixed(4)}`} /></b>spent</span>
          <span className="meter-tile" key={`t${spend.tokens}`}><b><CountUp value={spend.tokens} /></b>tokens</span>
          <span className="meter-tile" key={`s${spend.steps}`}><b><CountUp value={spend.steps} /></b>steps</span>
        </div>
        <span className="sr-only" data-testid="spend">
          ${spend.cost_usd.toFixed(4)} spent, {spend.tokens} tokens, {spend.steps} steps
        </span>
      </div>
      {!finished && <div className="live-bar" aria-hidden="true"><i /></div>}
      <WorkflowSteps
        kind={kind}
        seen={seen}
        current={current ? current.agent : null}
        finished={finished}
        calls={calls}
        rounds={rounds}
        picked={focus !== null && entries[focus] ? entries[focus].idx : null}
        onPick={pickStep}
        cachedScorers={cachedScorers}
      />
      {cacheHit && (
        <p className="chip cache" data-testid="cache-hit">
          Cache hit{cacheHit.what ? `: ${cacheHit.what}` : ': verdict served from cache'}
        </p>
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

      <div className="activity">
        <div className="act-head">
          <h3>Activity</h3>
          <span className="muted small">Every step is traced under <code>{runId}</code>. <TraceLink runId={runId} /></span>
        </div>
        {entries.length === 0 && <p className="muted small act-wait">Waiting for the first step…</p>}
        <ol className="stack" data-testid="activity">
          {entries.map((en) => {
            const s = steps[en.idx];
            const next = entries[en.key + 1];
            const running = !next && !finished;
            const took = Math.max(0, (next ? next.t : (ended || now)) - en.t);
            return (
              <li
                key={en.key}
                ref={(el) => { cardRefs.current[en.key] = el; }}
                className={`act${running ? ' run' : ' done'}${focus === en.key ? ' focus' : ''}`}
                data-testid={`act-${en.agent}`}
              >
                <span className="act-n" aria-hidden="true">{s ? s.n : '·'}</span>
                <div className="act-body">
                  <div className="act-title">
                    <strong>{s ? s.title : en.agent.replaceAll('_', ' ')}</strong>
                    {en.round > 1 && <span className="chip small-chip">round {en.round}</span>}
                    <span className="act-state">{en.agent.replaceAll('_', ' ')}</span>
                  </div>
                  <p className="act-what">{NOTE[en.agent] || (s ? s.what : '')}</p>
                  {s && <p className="act-mods">Modules {s.mods}</p>}
                  {en.calls.length > 0 && (
                    <ul className="act-calls">
                      {en.calls.map((c, k) => (
                        <li key={k} style={{ animationDelay: `${Math.min(k, 6) * 0.05}s` }}>
                          <code>{c.agent}</code><span className="arrow" aria-hidden="true" /><code>{c.tool}</code>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <span className="act-time">{running ? <><i className="spin" aria-hidden="true" />{secs(took)}</> : secs(took)}</span>
              </li>
            );
          })}
        </ol>
      </div>
      {error && <p className="error">{error}</p>}
    </section>
    <LivePanel runId={runId} finished={finished} step={current ? current.agent : null} />
    </div>
  );
}

// What the models are saying while the run is going, read from the run's trace.
// Newest first; orchestrator decisions sit between the answers as short notes.
function LivePanel({ runId, finished, step }) {
  const [records, setRecords] = useState(null);

  useEffect(() => {
    let stop = false;
    let timer;
    async function load() {
      try {
        const t = await api(`/runs/${runId}/trace`);
        if (!stop) setRecords(t.records.filter((r) => r.kind === 'llm_call' || r.kind === 'decision'));
      } catch {
        if (!stop) setRecords((r) => r || []);
      }
      if (!stop && !finished) timer = setTimeout(() => { void load(); }, 2500);
    }
    void load();
    return () => {
      stop = true;
      clearTimeout(timer);
    };
  }, [runId, finished]);

  const [open, setOpen] = useState(null);
  const feed = useRef(null);
  useClickOutside(feed, () => setOpen(null));
  const answers = (records || []).filter((r) => r.kind === 'llm_call').length;
  return (
    <aside className="inspector live-panel" aria-label="what the agents are saying">
      <p className="eyebrow">Now</p>
      <h3 className="insp-title now-step" key={step || 'start'}>{step ? (NOTE[step] || agentLabel(step)) : 'Starting the run'}</h3>
      <div className="lp-head">
        <h3>What the agents are saying</h3>
        <span className="muted small">{answers} answer{answers === 1 ? '' : 's'}</span>
      </div>
      {records === null && <div className="sk-card">{[80, 60, 90].map((w) => <div key={w} className="sk-line" style={{ width: `${w}%` }} />)}</div>}
      {records !== null && records.length === 0 && <p className="muted small">No model has answered yet. Answers appear here as each agent replies.</p>}
      <ol className="convo lp-feed" data-testid="live-answers" ref={feed}>
        {[...(records || [])].reverse().slice(0, 40).map((r) => {
          const id = `${r.step_id}-${r.ts}`;
          const isOpen = open === id;
          if (r.kind === 'decision') {
            return (
              <li key={id} className="cv cv-decision">
                <p className="cv-note"><span>{agentLabel(r.agent)}</span>{describeDecision(r.output)}</p>
              </li>
            );
          }
          const said = describeAnswer(r);
          return (
            <li key={id} className="cv cv-llm_call">
              <button type="button" className={`cv-msg lp-msg${isOpen ? ' open' : ''}${r.error ? ' err' : ''}`} aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : id)}>
                <span className="cv-who"><b>{agentLabel(r.agent)}</b><span className="muted">{r.model || 'model'}</span></span>
                <span className="lp-said">{said.summary}</span>
                {isOpen
                  ? said.detail.map((line) => <span key={line} className="lp-line">{line}</span>)
                  : said.detail.length > 0 && <span className="lp-more">{said.detail[0]}</span>}
              </button>
            </li>
          );
        })}
      </ol>
    </aside>
  );
}
