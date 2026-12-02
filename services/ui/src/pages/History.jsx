import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';

const DIMS = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];

export default function History() {
  const [ideas, setIdeas] = useState([]);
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
      <h1>History</h1>
      {error && <p className="error" role="alert">{error}</p>}
      <table className="history card">
        <thead><tr><th /><th>Idea</th><th>Source</th><th>Versions</th><th>Latest verdict</th><th>Score</th></tr></thead>
        <tbody>
          {ideas.map((i) => (
            <tr key={i.idea_id}>
              <td><input type="checkbox" aria-label={`select ${i.title}`} checked={pick.includes(i.idea_id)} onChange={() => toggle(i.idea_id)} /></td>
              <td><Link to={`/ideas/${i.idea_id}`}>{i.title}</Link></td>
              <td>{i.source}</td>
              <td>{i.versions}</td>
              <td>{i.latest_verdict ? i.latest_verdict.replace('_', ' ') : '-'}</td>
              <td>{i.latest_score ?? '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <button type="button" disabled={pick.length !== 2} onClick={compare}>Compare the two selected ideas</button>
      {cmp && (
        <table className="compare card" aria-label="comparison">
          <thead>
            <tr><th>Dimension</th>{pick.map((id) => <th key={id}>{cmp.ideas[id].title}</th>)}</tr>
          </thead>
          <tbody>
            {DIMS.map((d) => (
              <tr key={d}>
                <td>{d.replace('_', ' ')}</td>
                {pick.map((id) => {
                  const a = cmp.ideas[id].scores[d];
                  const other = cmp.ideas[pick.find((x) => x !== id)].scores[d];
                  return <td key={id} className={a !== null && other !== null && a > other ? 'better' : ''}>{a ?? '-'}</td>;
                })}
              </tr>
            ))}
            <tr><td>Verdict</td>{pick.map((id) => <td key={id}>{cmp.ideas[id].verdict || '-'}</td>)}</tr>
            <tr><td>Score</td>{pick.map((id) => <td key={id}>{cmp.ideas[id].score ?? '-'}</td>)}</tr>
          </tbody>
        </table>
      )}
    </main>
  );
}
