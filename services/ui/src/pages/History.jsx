import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import Icon from '../components/Icon.jsx';

const DIMS = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];

export default function History() {
  const [ideas, setIdeas] = useState(null);
  const [pick, setPick] = useState([]);
  const [cmp, setCmp] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api('/ideas').then(setIdeas).catch((e) => setError(e.message));
  }, []);

  function toggle(id) {
    setCmp(null);
    setPick((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2)));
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
        <p className="muted">Every idea you checked or discovered, with its latest verdict. Pick two to compare them side by side.</p>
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
          <div className="card table-wrap">
            <table className="history">
              <thead><tr><th /><th>Idea</th><th>Source</th><th>Versions</th><th>Latest verdict</th><th>Score</th></tr></thead>
              <tbody>
                {ideas.map((i) => (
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
            <span className="muted">{pick.length} of 2 selected</span>
            <button type="button" disabled={pick.length !== 2} onClick={compare}>Compare the two selected ideas</button>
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
