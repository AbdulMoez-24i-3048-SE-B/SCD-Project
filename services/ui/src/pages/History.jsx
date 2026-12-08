import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import Icon from '../components/Icon.jsx';

const DIMS = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];

const FILTERS = {
  all: { label: 'All verdicts', keep: () => true },
  hide_insufficient: { label: 'Hide insufficient evidence', keep: (v) => v !== 'INSUFFICIENT_EVIDENCE' },
  GO: { label: 'GO only', keep: (v) => v === 'GO' },
  PIVOT: { label: 'PIVOT only', keep: (v) => v === 'PIVOT' },
  'NO-GO': { label: 'NO-GO only', keep: (v) => v === 'NO-GO' },
  INSUFFICIENT_EVIDENCE: { label: 'Insufficient evidence only', keep: (v) => v === 'INSUFFICIENT_EVIDENCE' },
  none: { label: 'No verdict yet', keep: (v) => !v },
};

export default function History() {
  const [ideas, setIdeas] = useState(null);
  const [pick, setPick] = useState([]);
  const [cmp, setCmp] = useState(null);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState('all');
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    api('/ideas').then(setIdeas).catch((e) => setError(e.message));
  }, []);

  const shown = (ideas || []).filter((i) => FILTERS[filter].keep(i.latest_verdict));
  const insufficient = (ideas || []).filter((i) => i.latest_verdict === 'INSUFFICIENT_EVIDENCE').map((i) => i.idea_id);
  const allShownPicked = shown.length > 0 && shown.every((i) => pick.includes(i.idea_id));

  function toggle(id) {
    setCmp(null);
    setConfirming(false);
    setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  }

  function toggleShown() {
    setCmp(null);
    setConfirming(false);
    const ids = shown.map((i) => i.idea_id);
    setPick((p) => (allShownPicked ? p.filter((x) => !ids.includes(x)) : [...new Set([...p, ...ids])]));
  }

  function pickInsufficient() {
    setCmp(null);
    setConfirming(false);
    setPick(insufficient);
  }

  function changeFilter(value) {
    setFilter(value);
    setCmp(null);
    setConfirming(false);
    setPick((p) => p.filter((id) => (ideas || []).some((i) => i.idea_id === id && FILTERS[value].keep(i.latest_verdict))));
  }

  async function removePicked() {
    setDeleting(true);
    setError(null);
    try {
      await api('/ideas/delete', { method: 'POST', body: { idea_ids: pick } });
      setIdeas((list) => list.filter((i) => !pick.includes(i.idea_id)));
      setPick([]);
      setCmp(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setDeleting(false);
      setConfirming(false);
    }
  }

  async function compare() {
    try {
      setCmp(await api(`/compare?a=${pick[0]}&b=${pick[1]}`));
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <main>
      <header className="page-head">
        <p className="eyebrow">History</p>
        <h1>History</h1>
        <p className="muted">Every idea you checked or discovered, with its latest verdict. Pick two to compare them side by side, or select ideas to delete them.</p>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {ideas === null && !error && <div className="card skeleton" aria-label="Loading history" />}
      {ideas !== null && ideas.length === 0 && (
        <div className="empty">
          <Icon name="history" size={28} />
          <p>No ideas yet. Run Discover or Validate and they will show up here.</p>
        </div>
      )}
      {ideas !== null && ideas.length > 0 && (
        <>
          <div className="toolbar history-tools">
            <label className="inline filter">
              <span className="muted">Show</span>
              <select aria-label="Filter by verdict" value={filter} onChange={(e) => changeFilter(e.target.value)}>
                {Object.entries(FILTERS).map(([k, f]) => <option key={k} value={k}>{f.label}</option>)}
              </select>
            </label>
            <button type="button" className="secondary" disabled={insufficient.length === 0} onClick={pickInsufficient}>
              Select all insufficient evidence ({insufficient.length})
            </button>
          </div>
          <div className="card table-wrap">
            <table className="history">
              <thead>
                <tr>
                  <th><input type="checkbox" aria-label="select all shown" checked={allShownPicked} disabled={shown.length === 0} onChange={toggleShown} /></th>
                  <th>Idea</th><th>Source</th><th>Versions</th><th>Latest verdict</th><th>Score</th>
                </tr>
              </thead>
              <tbody>
                {shown.length === 0 && (
                  <tr><td colSpan={6} className="muted">No ideas match this filter.</td></tr>
                )}
                {shown.map((i) => (
                  <tr key={i.idea_id} className={pick.includes(i.idea_id) ? 'picked' : ''}>
                    <td><input type="checkbox" aria-label={`select ${i.title}`} checked={pick.includes(i.idea_id)} onChange={() => toggle(i.idea_id)} /></td>
                    <td><Link to={`/ideas/${i.idea_id}`} className="idea-link">{i.title}</Link></td>
                    <td><span className="chip">{i.source}</span></td>
                    <td>{i.versions}</td>
                    <td>
                      {i.latest_verdict
                        ? <span className={`verdict-badge small v-${i.latest_verdict}`}>{i.latest_verdict.replace('_', ' ')}</span>
                        : <span className="muted">-</span>}
                    </td>
                    <td>{i.latest_score ?? '-'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="toolbar">
            <span className="muted" data-testid="picked">{pick.length} selected</span>
            {confirming ? (
              <>
                <span>Delete {pick.length} idea{pick.length === 1 ? '' : 's'} and all their versions and verdicts? This cannot be undone.</span>
                <button type="button" className="secondary" onClick={() => setConfirming(false)} disabled={deleting}>Cancel</button>
                <button type="button" className="danger" onClick={removePicked} disabled={deleting}>
                  {deleting ? 'Deleting...' : `Yes, delete ${pick.length}`}
                </button>
              </>
            ) : (
              <button type="button" className="secondary" disabled={pick.length === 0} onClick={() => setConfirming(true)}>
                Delete selected
              </button>
            )}
            {!confirming && (
              <button type="button" disabled={pick.length !== 2} onClick={compare}>Compare the two selected ideas</button>
            )}
          </div>
        </>
      )}
      {cmp && (
        <div className="card table-wrap compare">
          <table aria-label="comparison">
            <thead>
              <tr><th>Dimension</th>{pick.map((id) => <th key={id}>{cmp.ideas[id].title}</th>)}</tr>
            </thead>
            <tbody>
              {DIMS.map((d) => (
                <tr key={d}>
                  <td className="dim-name">{d.replace('_', ' ')}</td>
                  {pick.map((id) => {
                    const a = cmp.ideas[id].scores[d];
                    const other = cmp.ideas[pick.find((x) => x !== id)].scores[d];
                    return <td key={id} className={a !== null && other !== null && a > other ? 'better' : ''}>{a ?? '-'}</td>;
                  })}
                </tr>
              ))}
              <tr className="total">
                <td>Verdict</td>
                {pick.map((id) => (
                  <td key={id}>
                    {cmp.ideas[id].verdict
                      ? <span className={`verdict-badge small v-${cmp.ideas[id].verdict}`}>{cmp.ideas[id].verdict.replace('_', ' ')}</span>
                      : '-'}
                  </td>
                ))}
              </tr>
              <tr className="total"><td>Score</td>{pick.map((id) => <td key={id}>{cmp.ideas[id].score ?? '-'}</td>)}</tr>
            </tbody>
          </table>
        </div>
      )}
    </main>
  );
}
