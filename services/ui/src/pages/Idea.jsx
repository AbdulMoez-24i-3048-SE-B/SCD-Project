import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api.js';
import LiveRun from '../components/LiveRun.jsx';
import VerdictCard from '../components/VerdictCard.jsx';

export default function Idea() {
  const { ideaId } = useParams();
  const [versions, setVersions] = useState([]);
  const [shown, setShown] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [runId, setRunId] = useState(null);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    const vs = await api(`/ideas/${ideaId}/versions`);
    setVersions(vs);
    const withVerdict = vs.filter((v) => v.verdict);
    setShown(withVerdict.length ? withVerdict[withVerdict.length - 1].version : null);
  }, [ideaId]);

  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [load]);

  async function challenge(dimension, claim) {
    setBusy(true);
    setNotice(null);
    try {
      const r = await api(`/ideas/${ideaId}/challenge`, { method: 'POST', body: { dimension, claim } });
      setNotice(r.outcome === 'defended'
        ? `The critic defended the ${dimension} claim: ${r.reason}`
        : `The critic removed the ${dimension} claim: ${r.reason}. The verdict was recomputed.`);
      await load();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function whatif(index) {
    setBusy(true);
    setNotice(null);
    try {
      const r = await api(`/ideas/${ideaId}/whatif`, { method: 'POST', body: { change_index: index } });
      setNotice(`Applying: ${r.change}`);
      setRunId(r.run_id);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  const current = versions.find((v) => v.version === shown);
  return (
    <main>
      <header className="page-head row between">
        <div>
          <p className="eyebrow">Verdict</p>
          <h1>Idea</h1>
        </div>
        {versions.length > 1 && (
          <label className="inline">
            Version
            <select value={shown || ''} onChange={(e) => setShown(Number(e.target.value))}>
              {versions.filter((v) => v.verdict).map((v) => (
                <option key={v.version} value={v.version}>v{v.version}{v.change ? `: ${v.change.slice(0, 40)}` : ''}</option>
              ))}
            </select>
          </label>
        )}
      </header>
      {notice && <p className="notice ok">{notice}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {runId && (
        <LiveRun
          runId={runId}
          onDone={() => {
            setRunId(null);
            setBusy(false);
            load();
          }}
        />
      )}
      {!current && !error && <div className="card skeleton" aria-label="Loading idea" />}
      {current && current.verdict && (
        <>
          <blockquote className="pitch idea-text">{current.text}</blockquote>
          <VerdictCard card={current.verdict} onChallenge={challenge} onWhatIf={whatif} busy={busy} />
        </>
      )}
    </main>
  );
}
