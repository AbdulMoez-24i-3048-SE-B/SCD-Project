import { useEffect, useState } from 'react';
import { api } from '../api.js';

function Spark({ monthly }) {
  const months = Object.keys(monthly || {}).sort();
  if (months.length < 2) return <span className="muted">-</span>;
  const values = months.map((m) => (monthly[m].launches || 0) + (monthly[m].mentions || 0));
  const max = Math.max(...values, 1);
  const w = 120;
  const h = 28;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * w},${h - (v / max) * (h - 2) - 1}`).join(' ');
  return (
    <svg className="spark" width={w} height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`monthly activity ${months[0]} to ${months[months.length - 1]}`}>
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}

function Stats({ s }) {
  return (
    <section className="card" aria-label="knowledge base stats">
      <h2>Cards and sources</h2>
      <div className="tiles">
        <div className="tile"><span>Cards</span><strong data-testid="kb-cards">{s.cards}</strong></div>
        {Object.entries(s.cards_by_source || {}).map(([src, n]) => (
          <div className="tile" key={src}><span>{src}</span><strong>{n}</strong></div>
        ))}
        <div className="tile"><span>Stale share</span><strong>{Math.round((s.stale_share || 0) * 1000) / 10}%</strong></div>
      </div>
      <div className="split">
        <div>
          <h3>Freshness</h3>
          <table className="mini">
            <thead><tr><th>Source</th><th>Newest fetch</th><th>Newest published</th><th>Days since fetch</th></tr></thead>
            <tbody>
              {Object.entries(s.freshness || {}).map(([src, f]) => (
                <tr key={src}><td>{src}</td><td>{(f.newest_fetched || '-').slice(0, 10)}</td><td>{(f.newest_published || '-').slice(0, 10)}</td><td>{f.days_since_fetch ?? '-'}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <h3>Recent ingestion runs</h3>
          <table className="mini">
            <thead><tr><th>When</th><th>Source</th><th>Added</th><th>Dropped (duplicates)</th></tr></thead>
            <tbody>
              {(s.recent_ingestion_runs || []).map((r) => (
                <tr key={r.run_id}><td>{r.started_at.slice(0, 16).replace('T', ' ')}</td><td>{r.source}</td><td>{r.added}</td><td>{r.dropped}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      {s.coverage && (
        <>
          <h3>Coverage by niche tag</h3>
          <p className="tags">
            {Object.entries(s.coverage.tags || {}).slice(0, 40).map(([t, n]) => (
              <span key={t} className={`chip ${(s.coverage.thin_tags || []).includes(t) ? 'thin' : ''}`}>{t} <em>{n}</em></span>
            ))}
          </p>
          {(s.coverage.thin_tags || []).length > 0 && <p className="muted">Thin tags (few cards): {s.coverage.thin_tags.join(', ')}</p>}
        </>
      )}
    </section>
  );
}

function Niches({ niches }) {
  return (
    <section className="card" aria-label="niches">
      <h2>Niches and trends (M7)</h2>
      <p className="muted">Cards clustered into named niches with a monthly time series, a trend and the gaps that feed the idea generator and the scorers.</p>
      {niches.length === 0 ? <p className="muted">No niche map yet. The analyst writes it after an analysis run.</p> : (
        <div className="table-wrap">
          <table className="mini" data-testid="niches-table">
            <thead><tr><th>Niche</th><th>Cards</th><th>Trend</th><th>Monthly</th><th>Keywords</th><th>Gaps</th></tr></thead>
            <tbody>
              {niches.map((n) => (
                <tr key={n.id}>
                  <td>{n.name}</td>
                  <td>{n.size}</td>
                  <td><span className={`trend t-${n.trend}`}>{n.trend}</span> <span className="muted">{n.trend_slope}</span></td>
                  <td><Spark monthly={n.monthly} /></td>
                  <td className="cut">{(n.keywords || []).slice(0, 6).join(', ')}</td>
                  <td className="cut">{(n.gaps || []).slice(0, 3).map((g) => g.text).join('; ') || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
