import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../api.js';
import Icon from '../components/Icon.jsx';
import { DIMS, Donut, SHORT, VERDICT_TEXT, useMounted } from '../components/viz.jsx';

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
  const pickKey = pick.join(',');

  // Two selected ideas are compared straight away in the side panel
  useEffect(() => {
    if (pick.length === 2) void compare();
  }, [pickKey]);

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
    const [a, b] = pick;
    setComparing(true);
    setCmpError(null);
    try {
      const r = await api(`/compare?a=${encodeURIComponent(a)}&b=${encodeURIComponent(b)}`);
      setCmp({ ...r, pair: [a, b] });
    } catch (e) {
      setCmpError(`Could not compare: ${e.message}`);
    } finally {
      setComparing(false);
    }
  }

  const byId = Object.fromEntries((ideas || []).map((i) => [i.idea_id, i]));
  const showCmp = cmp && pick.length === 2 && cmp.pair.join(',') === pickKey;

  return (
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">History</p>
        <h1>History</h1>
        <p className="muted">Every idea you checked or discovered, with its latest verdict. Select one to preview it, two to compare them, or several to delete them.</p>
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
        <div className="workspace">
          <div className="ws-main">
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
                    <th>Idea</th><th>Latest verdict</th><th>Score</th>
                  </tr>
                </thead>
                <tbody>
                  {shown.length === 0 && (
                    <tr><td colSpan={4} className="muted">No ideas match this filter.</td></tr>
                  )}
                  {shown.map((i) => (
                    <tr key={i.idea_id} className={pick.includes(i.idea_id) ? 'picked' : ''}>
                      <td><input type="checkbox" aria-label={`select ${i.title}`} checked={pick.includes(i.idea_id)} onChange={() => toggle(i.idea_id)} /></td>
                      <td>
                        <Link to={`/ideas/${i.idea_id}`} className="idea-link">{i.title}</Link>
                        <span className="row-meta">{i.source}, {i.versions} version{i.versions === 1 ? '' : 's'}</span>
                      </td>
                      <td>
                        {i.latest_verdict
                          ? <span className={`verdict-badge small v-${i.latest_verdict}`}>{i.latest_verdict.replace('_', ' ')}</span>
                          : <span className="muted">-</span>}
                      </td>
                      <td className="score-cell">
                        {i.latest_score ?? '-'}
                        {i.latest_score !== null && i.latest_score !== undefined && <span className={`mini-bar c-${i.latest_verdict}`}><i style={{ width: `${i.latest_score}%` }} /></span>}
                      </td>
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
                <button type="button" disabled={pick.length !== 2} aria-busy={comparing} onClick={compare}>
                  Compare the two selected ideas
                </button>
              )}
            </div>
          </div>
          <aside className="inspector" aria-label="selection">
            {pick.length === 0 && <Overview ideas={ideas} />}
            {pick.length === 1 && byId[pick[0]] && <Preview idea={byId[pick[0]]} />}
            {pick.length === 2 && (
              <>
                {cmpError && <p className="error" role="alert">{cmpError}</p>}
                {!showCmp && !cmpError && <div className="skeleton tall" aria-label="Comparing" />}
                {showCmp && <Comparison cmp={cmp} pick={pick} />}
              </>
            )}
            {pick.length > 2 && (
              <div className="insp-empty">
                <b className="big-n">{pick.length}</b>
                <p>ideas selected. Delete them below, or keep exactly two to compare them.</p>
              </div>
            )}
          </aside>
        </div>
      )}
    </main>
  );

}

function Overview({ ideas }) {
  const counts = VORDER.map((v) => ({ label: VERDICT_TEXT[v], value: ideas.filter((i) => i.latest_verdict === v).length, cls: `c-${v}` })).filter((p) => p.value > 0);
  return (
    <div className="hist-overview">
      <p className="eyebrow">All ideas</p>
      <Donut label="ideas" parts={counts} size={180} />
      <p className="muted small">Select one idea to preview it, or two to compare them here.</p>
    </div>
  );
}

function Preview({ idea }) {
  return (
    <div className="dpreview" key={idea.idea_id}>
      <p className="eyebrow">Selected</p>
      <h3 className="insp-title">{idea.title}</h3>
      {idea.latest_verdict ? (
        <div className={`verdict-node v-${idea.latest_verdict} small-node`}><span>{VERDICT_TEXT[idea.latest_verdict]}</span></div>
      ) : <p className="muted">No verdict yet.</p>}
      {idea.latest_score !== null && idea.latest_score !== undefined && (
        <div className="big-score"><b>{idea.latest_score}</b><span>/ 100</span><span className="meter"><i style={{ width: `${idea.latest_score}%` }} /></span></div>
      )}
      <dl className="kv2">
        <div><dt>Source</dt><dd>{idea.source}</dd></div>
        <div><dt>Versions</dt><dd>{idea.versions}</dd></div>
      </dl>
      <Link to={`/ideas/${idea.idea_id}`} className="btn-link">Open the verdict card</Link>
    </div>
  );
}

function Comparison({ cmp, pick }) {
  return (
    <div className="compare" data-testid="comparison">
      <p className="eyebrow">Comparison</p>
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
          <table aria-label="comparison" className="cmp-table">
            <thead>
              <tr><th>Dimension</th><th className="rd-a-t">A</th><th className="rd-b-t">B</th></tr>
            </thead>
            <tbody>
              {DIMS.map((d) => (
                <tr key={d}>
                  <td className="dim-name">{SHORT[d]}</td>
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
  );
}
