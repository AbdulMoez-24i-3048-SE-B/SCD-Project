import { useEffect, useState } from 'react';
import Select from '../components/Select.jsx';
import { SkCard, SkStrip } from '../components/Skeleton.jsx';
import { api } from '../api.js';
import { Donut, HBars, StatStrip } from '../components/viz.jsx';

const EN_WORDS = new Set(['the', 'and', 'to', 'of', 'a', 'is', 'in', 'for', 'it', 'that', 'with', 'on', 'this', 'i', 'you', 'we', 'are', 'my', 'not', 'how', 'what', 'can', 'be', 'or', 'an']);

// A rough check, good enough to decide whether to offer a translation:
// mostly non-Latin letters, or Latin words with almost no common English ones.
export function looksForeign(text) {
  const letters = (text || '').match(/\p{L}/gu) || [];
  if (letters.length < 12) return false;
  const latin = letters.filter((c) => /[a-z]/i.test(c)).length / letters.length;
  if (latin < 0.6) return true;
  const words = (text.toLowerCase().match(/[a-z']+/g) || []);
  return words.length >= 8 && words.filter((w) => EN_WORDS.has(w)).length / words.length < 0.06;
}

const SRC_CLS = { github: 'c-0', hackernews: 'c-1', producthunt: 'c-2' };
const TREND_CLS = { rising: 'c-2', steady: 'c-0', saturated: 'c-1', falling: 'c-4' };

// Launches and mentions per month for one niche, as two lines that draw in
function MonthChart({ monthly }) {
  const months = Object.keys(monthly || {}).sort((a, b) => a.localeCompare(b));
  if (months.length < 2) return <p className="muted small">Not enough months for a trend yet.</p>;
  const w = 300;
  const h = 110;
  const pad = 14;
  const series = ['mentions', 'launches'].map((k) => months.map((m) => monthly[m][k] || 0));
  const max = Math.max(...series.flat(), 1);
  const x = (i) => pad + (i / (months.length - 1)) * (w - pad * 2);
  const y = (v) => h - 22 - (v / max) * (h - 40);
  return (
    <figure className="month-chart">
      <svg viewBox={`0 0 ${w} ${h}`} role="img" aria-label={`monthly launches and mentions, ${months[0]} to ${months[months.length - 1]}`}>
        <line x1={pad} x2={w - pad} y1={h - 22} y2={h - 22} className="mc-axis" />
        {series.map((vals, k) => {
          const d = vals.map((v, i) => `${i ? 'L' : 'M'}${x(i)} ${y(v)}`).join(' ');
          return (
            <g key={k} className={k === 0 ? 'mc-a' : 'mc-b'}>
              <path d={`${d} L${x(vals.length - 1)} ${h - 22} L${x(0)} ${h - 22} Z`} className="mc-area" />
              <path d={d} pathLength="1" className="mc-line" />
              {vals.map((v, i) => <circle key={i} cx={x(i)} cy={y(v)} r="3" className="mc-dot" />)}
            </g>
          );
        })}
        {months.map((m, i) => <text key={m} x={x(i)} y={h - 6} className="mc-month">{m.slice(5)}</text>)}
      </svg>
      <figcaption className="d-legend inline-legend"><span className="c-0"><i />mentions</span><span className="c-1"><i />launches</span></figcaption>
    </figure>
  );
}

function Stats({ s }) {
  const sources = Object.entries(s.cards_by_source || {});
  const thin = (s.coverage && s.coverage.thin_tags) || [];
  const runs = s.recent_ingestion_runs || [];
  return (
    <>
      <span className="sr-only" data-testid="kb-cards">{s.cards}</span>
      <StatStrip
        items={[
          { label: 'Cards', value: s.cards },
          { label: 'Sources', value: sources.length },
          { label: 'Stale share', value: s.stale_share ?? null, format: (v) => `${Math.round(v * 1000) / 10}%`, text: '-' },
          { label: 'Thin tags', value: thin.length, tone: thin.length > 0 ? 'warn' : '' },
          { label: 'Added last ingestion', value: runs.length ? runs[0].added : null },
        ]}
      />
      <div className="bento four">
        <section className="card" aria-label="knowledge base stats">
          <div className="card-head"><h2>Cards by source</h2></div>
          <Donut label="cards" size={140} parts={sources.map(([src, n]) => ({ label: src, value: n, cls: SRC_CLS[src] || 'c-4' }))} />
        </section>
        <section className="card">
          <div className="card-head"><h2>Freshness</h2><span className="muted">days since fetch</span></div>
          <HBars rows={Object.entries(s.freshness || {}).map(([src, f]) => ({
            label: src,
            value: Math.max(f.days_since_fetch ?? 0, 0.05),
            display: `${f.days_since_fetch ?? '-'} d`,
            cls: (f.days_since_fetch ?? 0) > 3 ? 'stale' : '',
          }))}
          />
          <ul className="fresh-list">
            {Object.entries(s.freshness || {}).map(([src, f]) => (
              <li key={src}><span>{src}</span><span className="muted">newest {(f.newest_published || '-').slice(5, 10)}</span></li>
            ))}
          </ul>
        </section>
        <section className="card">
          <div className="card-head"><h2>Ingestion runs</h2><span className="muted">added vs duplicates</span></div>
          <div className="ingest">
            {runs.length === 0 && <p className="muted">No ingestion runs yet.</p>}
            {runs.map((r) => {
              const total = r.added + r.dropped || 1;
              return (
                <div key={r.run_id} className="ing-row2">
                  <div className="ing-top"><b>{r.started_at.slice(5, 16).replace('T', ' ')}</b><span className="muted">{r.source}</span></div>
                  <span className="ing-bar" title={`${r.added} added, ${r.dropped} dropped as duplicates`}>
                    <i className="ing-add" style={{ width: `${(r.added / total) * 100}%` }} />
                    <i className="ing-drop" style={{ width: `${(r.dropped / total) * 100}%` }} />
                  </span>
                  <span className="ing-num"><b>{r.added}</b> added, {r.dropped} duplicates</span>
                </div>
              );
            })}
          </div>
        </section>
        <Coverage s={s} />
      </div>
    </>
  );
}

function Coverage({ s }) {
  const tags = Object.entries((s.coverage && s.coverage.tags) || {}).sort((a, b) => b[1] - a[1]).slice(0, 10);
  const thin = (s.coverage && s.coverage.thin_tags) || [];
  if (tags.length === 0) return null;
  return (
    <section className="card">
      <div className="card-head"><h2>Coverage by tag</h2><span className="muted">top {tags.length}</span></div>
      <HBars rows={tags.map(([t, n]) => ({ label: t, value: n, display: String(n), cls: thin.includes(t) ? 'stale' : '' }))} />
      {thin.length > 0 && <p className="muted small">Amber tags have too few cards to back a verdict on their own.</p>}
    </section>
  );
}

// Each niche is a bubble: further right is a steeper trend, bigger means more
// cards. The selected niche's series, keywords and gaps sit beside the map.
function Niches({ niches }) {
  const [sel, setSel] = useState(niches.length ? niches[0].id : null);
  const W = 560;
  const H = 260;
  const slopes = niches.map((n) => n.trend_slope || 0);
  const lo = Math.min(...slopes, -0.1);
  const hi = Math.max(...slopes, 0.1);
  const maxSize = Math.max(...niches.map((n) => n.size || 0), 1);
  const X = (v) => 70 + ((v - lo) / (hi - lo)) * (W - 140);
  const picked = niches.find((n) => n.id === sel);
  return (
    <section className="card span-6 niche-card" aria-label="niches">
      <div className="card-head"><h2>Niches and trends (M7)</h2><span className="muted">{niches.length} niche(s)</span></div>
      {niches.length === 0 ? <p className="muted">No niche map yet. The analyst writes it after an analysis run.</p> : (
        <div className="niche-split">
          <div>
            <svg viewBox={`0 0 ${W} ${H}`} className="bubbles" data-testid="niches-table" aria-label="niche map: trend left to right, size by card count">
              <rect x="0" y="0" width={X(0)} height={H - 30} className="zone-down" />
              <rect x={X(0)} y="0" width={W - X(0)} height={H - 30} className="zone-up" />
              <line x1={X(0)} x2={X(0)} y1={6} y2={H - 30} className="grid-line" />
              <text x={X(0)} y={H - 10} className="wf-tick">flat</text>
              <text x={8} y={H - 10} className="wf-tick" style={{ textAnchor: 'start' }}>shrinking</text>
              <text x={W - 8} y={H - 10} className="wf-tick" style={{ textAnchor: 'end' }}>growing</text>
              {niches.map((n, i) => {
                const r = 16 + 34 * Math.sqrt((n.size || 0) / maxSize);
                const cy = Math.min(Math.max(H / 2 - 14 + (i % 2 ? 1 : -1) * ((i * 23) % 44), r + 24), H - 36 - r);
                const cx = Math.min(Math.max(X(n.trend_slope || 0), r + 4), W - r - 4);
                return (
                  <g
                    key={n.id}
                    className={`bubble ${TREND_CLS[n.trend] || 'c-4'}${sel === n.id ? ' sel' : ''}`}
                    role="button"
                    tabIndex={0}
                    aria-label={`${n.name}, ${n.size} cards, ${n.trend}`}
                    onClick={() => setSel(n.id)}
                    onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && (e.preventDefault(), setSel(n.id))}
                    style={{ animationDelay: `${i * 0.08}s` }}
                  >
                    {sel === n.id && <circle cx={cx} cy={cy} r={r + 7} className="b-halo" />}
                    <circle cx={cx} cy={cy} r={r} />
                    <text x={cx} y={cy - r - 7} className="b-name">{n.name}</text>
                    <text x={cx} y={cy + 5} className="b-size">{n.size}</text>
                  </g>
                );
              })}
            </svg>
            <div className="d-legend inline-legend">
              {['rising', 'steady', 'saturated', 'falling'].map((t) => <span key={t} className={TREND_CLS[t]}><i />{t}</span>)}
            </div>
          </div>
          {picked && (
            <div className="niche-detail" data-testid="niche-detail" key={picked.id}>
              <p className="eyebrow">{picked.trend}, slope {picked.trend_slope}</p>
              <h3 className="insp-title">{picked.name}</h3>
              <MonthChart monthly={picked.monthly} />
              <p className="kv-h">Keywords</p>
              <div className="chips">{(picked.keywords || []).slice(0, 8).map((k) => <span key={k} className="chip">{k}</span>)}</div>
              <p className="kv-h">Gaps the scorers can cite</p>
              {(picked.gaps || []).length === 0 ? <p className="muted small">None found yet.</p> : (
                <ul className="gaps">{picked.gaps.map((g) => <li key={g.text}>{g.text}</li>)}</ul>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}

const NODES = [
  ['q', 'Query', 16, 48, 100],
  ['bm', 'Keyword (BM25)', 160, 26, 150],
  ['vec', 'Vectors', 160, 70, 150],
  ['fuse', 'Fuse', 356, 48, 100],
  ['rr', 'Rerank', 500, 48, 100],
  ['ev', 'Evidence ids', 644, 48, 140],
];
const WIRES = [
  ['M116 48 C138 48 138 26 160 26', 0],
  ['M116 48 C138 48 138 70 160 70', 0],
  ['M310 26 C333 26 333 48 356 48', 0.35],
  ['M310 70 C333 70 333 48 356 48', 0.35],
  ['M456 48 H500', 0.7],
  ['M600 48 H644', 1.05],
];

// The hybrid search path. While a search runs the wires flow; when results
// arrive a pulse travels each stage in order and the last node shows the count.
function nodeText(k, label, state, count) {
  if (k !== 'ev' || state !== 'done') return label;
  return `${count} evidence id${count === 1 ? '' : 's'}`;
}

function pathState(busy, items) {
  if (busy) return 'busy';
  return items ? 'done' : 'idle';
}

function HybridPath({ state, count, run }) {
  return (
    <svg viewBox="0 0 800 96" className={`hybrid ${state}`} role="img" aria-label="query, keyword and vector search, fusion, rerank, evidence ids">
      {WIRES.map(([d, delay]) => (
        <path key={d} d={d} pathLength="1" className="hy-wire" style={{ animationDelay: `${delay}s` }} />
      ))}
      {state === 'done' && WIRES.map(([d, delay]) => (
        <path key={`${run}${d}`} d={d} pathLength={1} className="glow-run v-info" style={{ animationDelay: `${delay}s`, animationDuration: '0.45s' }} />
      ))}
      {NODES.map(([k, label, x, y, w], i) => (
        <g key={k} className={`hy-node hy-${k}`} style={{ animationDelay: `${i * 0.18}s` }}>
          <rect x={x} y={y - 14} width={w} height="28" rx="14" />
          <text x={x + w / 2} y={y + 4}>{nodeText(k, label, state, count)}</text>
        </g>
      ))}
    </svg>
  );
}

function Translatable({ text }) {
  const [state, setState] = useState({ status: 'idle' });
  const [showOriginal, setShowOriginal] = useState(false);
  const foreign = looksForeign(text);

  async function translate() {
    setState({ status: 'busy' });
    try {
      const r = await api('/kb/translate', { method: 'POST', body: { text } });
      setState({ status: 'done', ...r });
      setShowOriginal(false);
    } catch (e) {
      setState({ status: 'error', message: e.message });
    }
  }

  const translated = state.status === 'done' && !showOriginal;
  return (
    <div className="translatable">
      <blockquote className={`quote${translated ? ' translated' : ''}`} key={translated ? 't' : 'o'}>
        {translated ? state.translation : text}
      </blockquote>
      {foreign && state.status !== 'done' && (
        <button type="button" className="secondary small-btn" onClick={translate} disabled={state.status === 'busy'}>
          {state.status === 'busy' ? 'Translating…' : 'Translate to English'}
        </button>
      )}
      {state.status === 'done' && (
        <p className="muted small tr-note">
          {showOriginal ? 'Original text.' : `Translated from ${state.language}.`}{' '}
          <button type="button" className="link" onClick={() => setShowOriginal(!showOriginal)}>{showOriginal ? 'Show the translation' : 'Show the original'}</button>
        </p>
      )}
      {state.status === 'error' && <p className="error small">{state.message}</p>}
    </div>
  );
}

function Search() {
  const [query, setQuery] = useState('');
  const [source, setSource] = useState('');
  const [items, setItems] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [runs, setRuns] = useState(0);
  const [sel, setSel] = useState(0);

  async function run(e) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const body = { query, k: 8, ...(source ? { sources: [source] } : {}) };
      setItems((await api('/kb/search', { method: 'POST', body })).items);
      setSel(0);
      setRuns((n) => n + 1);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const top = items && items.length ? Math.max(...items.map((x) => x.score), 1e-9) : 1;
  const picked = items && items[sel];
  return (
    <section className="card search-card" aria-label="retrieval">
      <div className="card-head"><h2>Search the knowledge base</h2><span className="muted">hybrid search, then rerank</span></div>
      <form className="row" onSubmit={run}>
        <input aria-label="Search query" placeholder="for example: flaky tests in CI" value={query} minLength={2} required onChange={(e) => setQuery(e.target.value)} />
        <Select aria-label="Source" value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">All sources</option>
          <option value="github">GitHub</option>
          <option value="hackernews">Hacker News</option>
          <option value="producthunt">Product Hunt</option>
        </Select>
        <button type="submit" disabled={busy}>Search</button>
      </form>
      <HybridPath state={pathState(busy, items)} count={items ? items.length : 0} run={runs} />
      {error && <p className="error" role="alert">{error}</p>}
      {items && (
        <div className="search-split">
          <ol className="results2" data-testid="search-results">
            {items.length === 0 && <li className="muted">No results.</li>}
            {items.map((it, n) => (
              <li key={it.evidence_id} style={{ animationDelay: `${n * 0.05}s` }}>
                <button
                  type="button"
                  className={`res ${SRC_CLS[it.source] || 'c-4'}${sel === n ? ' on' : ''}`}
                  aria-pressed={sel === n}
                  onClick={() => setSel(n)}
                >
                  <span className="res-rank">{n + 1}</span>
                  <span className="res-main">
                    <strong>{it.name}{looksForeign(`${it.name} ${it.quote}`) && <span className="lang-chip">not English</span>}</strong>
                    <span className="res-bar"><i style={{ width: `${Math.max(6, (it.score / top) * 100)}%` }} /></span>
                  </span>
                  <span className="res-score">{it.score}</span>
                </button>
              </li>
            ))}
          </ol>
          {picked && (
            <div className="res-detail" key={picked.evidence_id}>
              <p className="eyebrow">{picked.source}, {picked.kind}</p>
              <h3 className="insp-title"><a href={picked.url} target="_blank" rel="noreferrer">{picked.name}</a></h3>
              <Translatable key={picked.evidence_id} text={picked.quote} />
              <dl className="kv2">
                <div><dt>Evidence id</dt><dd><code>{picked.evidence_id}</code></dd></div>
                <div><dt>Rerank score</dt><dd>{picked.score}</dd></div>
              </dl>
              <p className="muted small">Scorers cite this id when they use the quote, so every score can be traced back here.</p>
            </div>
          )}
        </div>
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
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">Knowledge base (M6, M7)</p>
        <h1>Knowledge base</h1>
        <p className="muted">The searchable memory of ideas and the source of every piece of evidence: sources, card counts, freshness, coverage, niches and retrieval.</p>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      {stats ? <Stats s={stats} /> : !error && (
        <div aria-label="Loading knowledge base">
          <SkStrip n={5} />
          <div className="bento four">{[0, 1, 2, 3].map((i) => <SkCard key={i} height={300} lines={i ? [40, 85, 70, 90, 60] : undefined} />)}</div>
        </div>
      )}
      <div className="bento kb-lower">
        {niches ? <Niches niches={niches} /> : !error && <SkCard className="span-6" height={400} />}
      </div>
      <Search />
    </main>
  );
}
