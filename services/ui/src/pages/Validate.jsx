import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import LiveRun from '../components/LiveRun.jsx';

export default function Validate() {
  const [title, setTitle] = useState('');
  const [text, setText] = useState('');
  const [runId, setRunId] = useState(null);
  const [error, setError] = useState(null);
  const navigate = useNavigate();

  async function submit(e) {
    e.preventDefault();
    setError(null);
    try {
      const r = await api('/validate', { method: 'POST', body: { title, text } });
      setRunId(r.run_id);
    } catch (err) {
      setError(err.message);
    }
  }

  function done(ev) {
    if (ev.status === 'done' && ev.result) navigate(`/ideas/${ev.result.idea_id}`);
    else setError(ev.error || `Run ${ev.status}`);
  }

  return (
    <main className="narrow">
      <h1>Validate your idea</h1>
      <form className="card" onSubmit={submit}>
        <label>Title<input required minLength={3} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
        <label>
          Describe the idea: who it is for, the problem, and the main features
          <textarea required minLength={20} maxLength={5000} rows={6} value={text} onChange={(e) => setText(e.target.value)} />
        </label>
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" disabled={Boolean(runId)}>Check this idea</button>
      </form>
      {runId && <LiveRun runId={runId} onDone={done} />}
    </main>
  );
}
