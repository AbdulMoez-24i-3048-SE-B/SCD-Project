import { useEffect, useState } from 'react';
import { api } from '../api.js';
import { Donut, HBars, Ring } from '../components/viz.jsx';

function Spark({ monthly }) {
  const months = Object.keys(monthly || {}).sort();
  if (months.length < 2) return <span className="muted">-</span>;
  const values = months.map((m) => (monthly[m].launches || 0) + (monthly[m].mentions || 0));
  const max = Math.max(...values, 1);
  const w = 260;
  const h = 48;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * w},${h - (v / max) * (h - 2) - 1}`).join(' ');
  return (
    <svg className="spark" width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`monthly activity ${months[0]} to ${months[months.length - 1]}`}>
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

function Stats({ s }) {
  const sources = Object.entries(s.cards_by_source || {});
  const tags = Object.entries((s.coverage && s.coverage.tags) || {}).sort((x, y) => y[1] - x[1]).slice(0, 12);
  const thin = (s.coverage && s.coverage.thin_tags) || [];
  const runs = s.recent_ingestion_runs || [];
  return (
    <section className="card" aria-label="knowledge base stats">
      <h2>Cards and sources</h2>
      <span className="sr-only" data-testid="kb-cards">{s.cards}</span>
      <div className="viz-row">
        <Donut label="cards" parts={sources.map(([src, n], i) => ({ label: src, value: n, cls: `c-${i % 5}` }))} />
        {s.stale_share !== undefined && <Ring value={s.stale_share} label="Stale cards" good={false} />}
        <div className="grow">
          <h3>Days since last fetch</h3>
          <HBars rows={Object.entries(s.freshness || {}).map(([src, f]) => ({
            label: src,
            value: Math.max(f.days_since_fetch ?? 0, 0.05),
            display: `${f.days_since_fetch ?? '-'} d`,
            cls: (f.days_since_fetch ?? 0) > 3 ? 'stale' : '',
          }))}
          />
          <p className="muted small">Newest published: {Object.entries(s.freshness || {}).map(([src, f]) => `${src} ${(f.newest_published || '-').slice(0, 10)}`).join(', ')}</p>
        </div>
      </div>
      {runs.length > 0 && (
        <>
          <h3>Recent ingestion runs</h3>
          <div className="ingest">
            {runs.map((r) => {
              const total = r.added + r.dropped || 1;
              return (
                <div key={r.run_id} className="ing-row">
                  <span className="muted">{r.started_at.slice(0, 16).replace('T', ' ')}, {r.source}</span>
                  <span className="ing-bar" title={`${r.added} added, ${r.dropped} dropped as duplicates`}>
                    <i className="ing-add" style={{ width: `${(r.added / total) * 100}%` }} />
                    <i className="ing-drop" style={{ width: `${(r.dropped / total) * 100}%` }} />
                  </span>
                  <span className="ing-num"><b>{r.added}</b> added, {r.dropped} duplicates</span>
                </div>
              );
            })}
          </div>
        </>
      )}
      {tags.length > 0 && (
        <>
          <h3>Coverage by niche tag</h3>
          <HBars rows={tags.map(([t, n]) => ({ label: t, value: n, display: String(n), cls: thin.includes(t) ? 'stale' : '' }))} />
          {thin.length > 0 && <p className="muted small">Amber tags are thin: too few cards to back a verdict on their own ({thin.join(', ')}).</p>}
        </>
      )}
    </section>
  );
}

const TREND_CLS = { rising: 'c-2', steady: 'c-0', saturated: 'c-1', falling: 'c-4' };

// Each niche is a bubble: further right is a steeper trend, bigger means more
// cards. Selecting one shows its keywords, gaps and monthly series.
function Niches({ niches }) {
  const [sel, setSel] = useState(null);
  const W = 760;
  const H = 230;
  const slopes = niches.map((n) => n.trend_slope || 0);
  const lo = Math.min(...slopes, -0.1);
  const hi = Math.max(...slopes, 0.1);
  const maxSize = Math.max(...niches.map((n) => n.size || 0), 1);
  const X = (v) => 60 + ((v - lo) / (hi - lo)) * (W - 120);
  const picked = niches.find((n) => n.id === sel);
  return (
    <section className="card" aria-label="niches">
      <h2>Niches and trends (M7)</h2>
      <p className="muted">Cards clustered into named niches with a monthly time series, a trend and the gaps that feed the idea generator and the scorers.</p>
      {niches.length === 0 ? <p className="muted">No niche map yet. The analyst writes it after an analysis run.</p> : (
        <>
          <svg viewBox={`0 0 ${W} ${H}`} className="bubbles" data-testid="niches-table">
            <line x1={X(0)} x2={X(0)} y1={10} y2={H - 30} className="grid-line" />
            <text x={X(0)} y={H - 10} className="wf-tick">flat</text>
            <text x={60} y={H - 10} className="wf-tick" textAnchor="start">shrinking</text>
            <text x={W - 60} y={H - 10} className="wf-tick" textAnchor="end">growing</text>
            {niches.map((n, i) => {
              const r = 14 + 30 * Math.sqrt((n.size || 0) / maxSize);
              const cy = Math.min(Math.max(H / 2 - 12 + (i % 2 ? 1 : -1) * ((i * 23) % 40), r + 26), H - 36 - r);
              return (
                <g
                  key={n.id}
                  className={`bubble ${TREND_CLS[n.trend] || 'c-4'}${sel === n.id ? ' sel' : ''}`}
                  role="button"
                  tabIndex={0}
                  aria-label={`${n.name}, ${n.size} cards, ${n.trend}`}
                  onClick={() => setSel(sel === n.id ? null : n.id)}
                  onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setSel(sel === n.id ? null : n.id))}
                  style={{ animationDelay: `${i * 0.08}s` }}
                >
                  <circle cx={X(n.trend_slope || 0)} cy={cy} r={r} />
                  <text x={X(n.trend_slope || 0)} y={cy - r - 6} className="b-name">{n.name}</text>
                  <text x={X(n.trend_slope || 0)} y={cy + 5} className="b-size">{n.size}</text>
                </g>
              );
            })}
          </svg>
          <div className="d-legend inline-legend">
            {['rising', 'steady', 'saturated', 'falling'].map((t) => <span key={t} className={TREND_CLS[t]}><i />{t}</span>)}
          </div>
          {picked ? (
            <div className="tr-detail" data-testid="niche-detail">
              <strong>{picked.name}: {picked.size} cards, {picked.trend} (slope {picked.trend_slope})</strong>
              <Spark monthly={picked.monthly} />
              <span><span className="muted">Keywords:</span> {(picked.keywords || []).slice(0, 8).join(', ')}</span>
              <span><span className="muted">Gaps:</span> {(picked.gaps || []).map((g) => g.text).join('; ') || 'none found'}</span>
            </div>
          ) : <p className="muted small">Select a bubble for its keywords, gaps and monthly activity.</p>}
        </>
      )}
    </section>
  );
}

function Search() {
  const [query, setQuery] = useState('');
  const [source, setSource] = useState('');
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);

  async function run(e) {
    e.preventDefault();
    setError(null);
    try {
      const body = { query, k: 8, ...(source ? { sources: [source] } : {}) };
      setItems((await api('/kb/search', { method: 'POST', body })).items);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="card" aria-label="retrieval">
      <h2>Search the knowledge base</h2>
      <p className="muted">Hybrid search (keyword + vectors, fused, then reranked). Each result is an evidence id: the card id plus the chunk.</p>
      <form className="row" onSubmit={run}>
        <input aria-label="Search query" placeholder="for example: flaky tests in CI" value={query} minLength={2} required onChange={(e) => setQuery(e.target.value)} />
        <select aria-label="Source" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">All sources</option>
          <option value="github">GitHub</option>
          <option value="hackernews">Hacker News</option>
          <option value="producthunt">Product Hunt</option>
        </select>
        <button type="submit">Search</button>
      </form>
      <svg viewBox="0 0 760 70" className={`hybrid${items ? ' ran' : ''}`} aria-label="query, keyword and vector search, fusion, rerank, evidence ids">
        {[['Query', 20, 30, 100], ['Keyword (BM25)', 160, 12, 140], ['Vectors', 160, 48, 140], ['Fuse', 350, 30, 100], ['Rerank', 490, 30, 100], ['Evidence ids', 630, 30, 120]].map(([t, x, y, w], i) => (
          <g key={t} className="hy-node" style={{ animationDelay: `${i * 0.12}s` }}>
            <rect x={x} y={y - 13} width={w} height="26" rx="13" />
            <text x={x + w / 2} y={y + 4}>{t}</text>
          </g>
        ))}
        <path d="M120 30 L160 12 M120 30 L160 48 M300 12 L350 30 M300 48 L350 30 M450 30 L490 30 M590 30 L630 30" className="hy-wire" pathLength="1" />
      </svg>
      {error && <p className="error" role="alert">{error}</p>}
      {items && (
        <ol className="results" data-testid="search-results">
          {items.length === 0 && <li className="muted">No results.</li>}
          {items.map((it) => (
            <li key={it.evidence_id}>
              <div className="row between">
                <a href={it.url} target="_blank" rel="noreferrer"><strong>{it.name}</strong></a>
                <span className="muted">{it.source} · {it.kind} · score {it.score}</span>
              </div>
              <span className="hb-track rel"><i className={`c-${['github', 'hackernews', 'producthunt'].indexOf(it.source) % 5}`} style={{ width: `${Math.max(8, (it.score / Math.max(...items.map((x) => x.score), 1e-9)) * 100)}%` }} /></span>
              <code>{it.evidence_id}</code>
              <p className="reason">{it.quote}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

export default function Knowledge() {
  const [stats, setStats] = useState(null);
  const [niches, setNiches] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api('/kb/stats').then(setStats).catch((e) => setError(e.message));
    api('/kb/niches').then(setNiches).catch((e) => setError(e.message));
  }, []);

  return (
    <main>
      <header className="page-head">
        <p className="eyebrow">Knowledge base (M6, M7)</p>
        <h1>Knowledge base</h1>
        <p className="muted">The searchable memory of ideas and the source of every piece of evidence: sources, card counts, freshness, coverage, niches and retrieval.</p>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {stats && <Stats s={stats} />}
      {niches && <Niches niches={niches} />}
      <Search />
    </main>
  );
}
