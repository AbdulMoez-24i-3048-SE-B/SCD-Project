import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import Icon from '../components/Icon.jsx';
import { DIMS, SHORT, VERDICT_TEXT, useMounted } from '../components/viz.jsx';

const VORDER = ['GO', 'PIVOT', 'NO-GO', 'INSUFFICIENT_EVIDENCE'];

// Every idea's latest score on one 0-100 line, coloured by verdict. Ideas
// without a score (insufficient evidence, or no verdict yet) sit in a tray.
function ScoreStrip({ ideas, picked, onPick }) {
  const W = 900;
  const scored = ideas.filter((i) => i.latest_score !== null && i.latest_score !== undefined);
  const unscored = ideas.length - scored.length;
  const X = (v) => 20 + (v / 100) * (W - 40);
  const counts = VORDER.map((v) => [v, ideas.filter((i) => i.latest_verdict === v).length]).filter(([, n]) => n > 0);
  return (
    <figure className="strip card" data-testid="score-strip">
      <div className="d-legend inline-legend">
        {counts.map(([v, n]) => <span key={v} className={`c-${v}`}><i />{VERDICT_TEXT[v]} <b>{n}</b></span>)}
        {unscored > 0 && <span className="muted">{unscored} without a score</span>}
      </div>
      <svg viewBox={`0 0 ${W} 74`} role="img" aria-label="latest score of each idea">
        <line x1={X(0)} x2={X(100)} y1={36} y2={36} className="p-wire" />
        {[0, 25, 50, 75, 100].map((t) => (
          <g key={t}>
            <line x1={X(t)} x2={X(t)} y1={30} y2={42} className="p-wire" />
            <text x={X(t)} y={64} className="wf-tick">{t}</text>
          </g>
        ))}
        {scored.map((i, k) => (
          <circle
            key={i.idea_id}
            cx={X(i.latest_score)}
            cy={36 + ((k % 3) - 1) * 9}
            r={picked.includes(i.idea_id) ? 8 : 6}
            className={`s-dot c-${i.latest_verdict}${picked.includes(i.idea_id) ? ' sel' : ''}`}
            style={{ animationDelay: `${k * 0.03}s` }}
            onClick={() => onPick(i.idea_id)}
          >
            <title>{`${i.title}: ${i.latest_score}, ${VERDICT_TEXT[i.latest_verdict] || 'no verdict'}`}</title>
          </circle>
        ))}
      </svg>
      <figcaption className="muted small">Each dot is an idea at its latest score. Select a dot to select the idea below.</figcaption>
    </figure>
  );
}

// Two ideas overlaid on one hexagon, one axis per scored dimension.
function Radar({ a, b }) {
  const on = useMounted();
  const size = 340;
  const c = size / 2;
  const R = 120;
  const pt = (i, v) => {
    const ang = (Math.PI * 2 * i) / DIMS.length - Math.PI / 2;
    const r = on ? (R * (v ?? 0)) / 5 : 0;
    return [c + r * Math.cos(ang), c + r * Math.sin(ang)];
  };
  const poly = (sc) => DIMS.map((d, i) => pt(i, sc[d]).join(',')).join(' ');
  return (
    <svg viewBox={`0 0 ${size} ${size}`} className="radar" role="img" aria-label="scores of both ideas per dimension">
      {[1, 2, 3, 4, 5].map((l) => (
        <polygon key={l} points={DIMS.map((d, i) => { const ang = (Math.PI * 2 * i) / DIMS.length - Math.PI / 2; return [c + (R * l / 5) * Math.cos(ang), c + (R * l / 5) * Math.sin(ang)].join(','); }).join(' ')} className="rd-grid" />
      ))}
      <polygon points={poly(a.scores)} className="rd-a" />
      <polygon points={poly(b.scores)} className="rd-b" />
      {DIMS.map((d, i) => {
        const ang = (Math.PI * 2 * i) / DIMS.length - Math.PI / 2;
        const x = c + (R + 26) * Math.cos(ang);
        const y = c + (R + 26) * Math.sin(ang);
        return (
          <text key={d} x={x} y={y} className="rd-label">
            {SHORT[d]}
            <tspan x={x} dy="15" className="rd-a-t">{a.scores[d] ?? '-'}</tspan>
            <tspan className="rd-sep"> / </tspan>
            <tspan className="rd-b-t">{b.scores[d] ?? '-'}</tspan>
          </text>
        );
      })}
    </svg>
  );
}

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
  const [comparing, setComparing] = useState(false);
  const [cmpError, setCmpError] = useState(null);
  const cmpRef = useRef(null);

  // The comparison renders under the table, which can be off screen with a long history
  useEffect(() => {
    if (cmp && cmpRef.current && cmpRef.current.scrollIntoView) cmpRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [cmp]);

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
    setComparing(true);
    setCmpError(null);
    try {
      setCmp(await api(`/compare?a=${encodeURIComponent(pick[0])}&b=${encodeURIComponent(pick[1])}`));
    } catch (e) {
      setCmpError(`Could not compare: ${e.message}`);
    } finally {
      setComparing(false);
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
          <ScoreStrip ideas={ideas} picked={pick} onPick={toggle} />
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
              <button type="button" disabled={pick.length !== 2 || comparing} onClick={compare}>
                {comparing ? 'Comparing...' : 'Compare the two selected ideas'}
              </button>
            )}
            {!confirming && pick.length > 0 && pick.length !== 2 && <span className="muted small">Select exactly two ideas to compare.</span>}
            {cmpError && <span className="error" role="alert">{cmpError}</span>}
          </div>
        </>
      )}
      {cmp && (
        <div className="card compare" ref={cmpRef} data-testid="comparison">
          <div className="cmp-head">
            {pick.map((id, k) => {
              const it = cmp.ideas[id];
              return (
                <div key={id} className={`cmp-idea ${k === 0 ? 'rd-a-t' : 'rd-b-t'}`}>
                  <i />
                  <strong>{it.title}</strong>
                  {it.verdict ? <span className={`verdict-badge small v-${it.verdict}`}>{it.verdict.replace('_', ' ')}</span> : <span className="muted">-</span>}
                  <span className="cmp-score">{it.score ?? '-'}</span>
                </div>
              );
            })}
          </div>
          <Radar a={cmp.ideas[pick[0]]} b={cmp.ideas[pick[1]]} />
          <details>
            <summary>Show the numbers</summary>
            <div className="table-wrap">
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
                  <tr className="total"><td>Score</td>{pick.map((id) => <td key={id}>{cmp.ideas[id].score ?? '-'}</td>)}</tr>
                </tbody>
              </table>
            </div>
          </details>
        </div>
      )}
    </main>
  );
}
