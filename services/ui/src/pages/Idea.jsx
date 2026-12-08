import { useCallback, useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '../api.js';
import LiveRun from '../components/LiveRun.jsx';
import { SkVerdict } from '../components/Skeleton.jsx';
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
    <main className="wide">
      <header className="page-head idea-head">
        <div>
          <p className="eyebrow">Verdict</p>
          <h1>{current && current.verdict ? current.verdict.title : 'Idea'}</h1>
        </div>
        {versions.length > 1 && <VersionRail versions={versions} shown={shown} onShow={setShown} />}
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
      {!current && !error && <SkVerdict />}
      {current && current.verdict && (
        <>
          <blockquote className="pitch idea-text">{current.text}</blockquote>
          <VerdictCard card={current.verdict} onChallenge={challenge} onWhatIf={whatif} busy={busy} />
        </>
      )}
    </main>
  );
}

// Every version of the idea on one line, coloured by its verdict. A version
// made by a what-if or a challenge carries the change that created it.
function VersionRail({ versions, shown, onShow }) {
  return (
    <nav className="vrail" aria-label="versions">
      {versions.map((v, i) => {
        const verdict = v.verdict ? v.verdict.verdict.verdict : null;
        return (
          <div key={v.version} className="vr-item">
            {i > 0 && <span className="vr-wire" aria-hidden="true" />}
            <button
              type="button"
              className={`vr-dot v-${verdict || 'none'}${shown === v.version ? ' on' : ''}`}
              disabled={!verdict}
              aria-pressed={shown === v.version}
              aria-label={`Version ${v.version}${verdict ? `, ${verdict.replace('_', ' ')}` : ', no verdict yet'}${v.change ? `: ${v.change}` : ''}`}
              title={v.change || 'First version'}
              onClick={() => onShow(v.version)}
            >
              v{v.version}
            </button>
          </div>
        );
      })}
    </nav>
  );
}
