import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { loadRun, saveRun } from '../activeRun.js';
import Icon from '../components/Icon.jsx';
import LiveRun from '../components/LiveRun.jsx';
import WorkflowSteps from '../components/WorkflowSteps.jsx';

export default function Validate() {
  const resumed = loadRun('validate');
  const [title, setTitle] = useState(resumed ? resumed.title : '');
  const [text, setText] = useState(resumed ? resumed.text : '');
  const [runId, setRunId] = useState(resumed ? resumed.runId : null);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    setError(null);
    try {
      const r = await api('/validate', { method: 'POST', body: { title, text } });
      saveRun('validate', { runId: r.run_id, title, text });
      setRunId(r.run_id);
    } catch (err) {
      setError(err.message);
    }
  }

  function done(ev) {
    saveRun('validate', null);
    if (ev.status === 'done' && ev.result) navigate(`/ideas/${ev.result.idea_id}`);
    else {
      setError(ev.error || `Run ${ev.status}`);
      setRunId(null);
    }
  }

  return (
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">Validate</p>
        <h1>Validate your idea</h1>
        <p className="muted">Scouts collect evidence, four scorers rate it and the verdict engine decides GO, PIVOT or NO-GO.</p>
      </header>
      {runId ? (
        <div className="run-stack">
          <aside className="idea-strip" aria-label="your idea">
            <span className="eyebrow">Checking</span>
            <strong>{title}</strong>
            <p>{text}</p>
          </aside>
          <LiveRun runId={runId} onDone={done} />
        </div>
      ) : (
        <div className="run-split">
          <form className="card idea-form" onSubmit={submit}>
            <label>Title<input required minLength={3} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
            <label>
              <span>Describe the idea: who it is for, the problem, and the main features</span>
              <textarea required minLength={20} maxLength={5000} rows={13} value={text} onChange={(e) => setText(e.target.value)} />
            </label>
            <div className="form-foot">
              <span className={`counter ${text.length > 0 && text.length < 20 ? 'warn' : ''}`}>{text.length} / 5000</span>
              <button type="submit">
                Check this idea
                <Icon name="arrow" size={16} />
              </button>
            </div>
            {error && <p className="error" role="alert">{error}</p>}
          </form>
          <section className="card preview" aria-label="what happens next">
            <h2>What happens when you check an idea</h2>
            <WorkflowSteps kind="validate" demo />
            <div className="rules">
              <div className="rule"><b>3 sources</b>on at least 2 platforms before anything is scored</div>
              <div className="rule"><b>6 dimensions</b>each score cites its evidence, or abstains</div>
              <div className="rule"><b>1 engine</b>decides the verdict; the language model only scores</div>
            </div>
          </section>
        </div>
      )}
    </main>
  );
}
