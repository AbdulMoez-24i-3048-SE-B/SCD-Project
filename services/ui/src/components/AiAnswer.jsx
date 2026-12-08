// Turns what a model returned into something readable. Scorer replies are
// JSON with a score, a reason and cited evidence; anything else is shown as text.
// Trace outputs are cut at 500 characters, so JSON that no longer parses falls
// back to the raw text.
export function parseAnswer(text) {
  if (!text) return null;
  const start = text.indexOf('{');
  if (start < 0) return null;
  try {
    const data = JSON.parse(text.slice(start, text.lastIndexOf('}') + 1));
    return data && typeof data === 'object' ? data : null;
  } catch {
    return null;
  }
}

const AGENT_NAME = (a) => (a || 'agent').replaceAll('_', ' ');

export function agentLabel(agent) {
  return AGENT_NAME(agent);
}

export default function AiAnswer({ record, compact = false }) {
  const data = parseAnswer(record.output);
  const relevant = data && data.relevant && typeof data.relevant === 'object' ? Object.values(data.relevant) : null;
  return (
    <div className={`ai-answer${record.error ? ' err' : ''}${compact ? ' compact' : ''}`}>
      {data && (data.score !== undefined || data.reason) ? (
        <>
          <div className="aa-facts">
            {data.score !== undefined && (
              <span className={`aa-score${data.score === null ? ' abst' : ''}`}>
                {data.score === null ? 'abstained' : <>score <b>{data.score}</b></>}
              </span>
            )}
            {typeof data.confidence === 'number' && <span className="aa-chip">confidence {data.confidence}</span>}
            {Array.isArray(data.evidence_ids) && <span className="aa-chip">{data.evidence_ids.length} cited</span>}
            {relevant && <span className="aa-chip">{relevant.filter((v) => v === true).length} of {relevant.length} cards relevant</span>}
          </div>
          {data.reason && <p className="aa-reason">{String(data.reason)}</p>}
          {!compact && Array.isArray(data.evidence_ids) && data.evidence_ids.length > 0 && (
            <p className="aa-ids">{data.evidence_ids.map((id) => <code key={id}>{id}</code>)}</p>
          )}
        </>
      ) : (
        <p className="aa-text">{record.output || '(no text returned)'}</p>
      )}
      {record.error && <p className="aa-error">Rejected: {record.error}</p>}
    </div>
  );
}

// ---- plain words for the live side panel ------------------------------------

// Trace outputs are cut at 500-800 characters. When the JSON no longer parses,
// the simple "key": value pairs that are still whole are read one by one.
function looseFields(text) {
  const out = {};
  const re = /"(\w+)"\s*:\s*("(?:[^"\\]|\\.)*"|[-\w.]+)/g;
  let m = re.exec(text);
  while (m) {
    if (!(m[1] in out)) {
      try {
        out[m[1]] = JSON.parse(m[2]);
      } catch {
        out[m[1]] = m[2];
      }
    }
    m = re.exec(text);
  }
  return out;
}

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const listOf = (items) => items.filter(Boolean).slice(0, 4).join('; ');
const pct = (x) => `${Math.round(x * 100)}%`;

function describeScore(d) {
  const cited = Array.isArray(d.evidence_ids) ? d.evidence_ids.length : null;
  const rel = d.relevant && typeof d.relevant === 'object' ? Object.values(d.relevant) : null;
  if (d.score === null) {
    return { summary: 'Abstained: it found no evidence it could cite for this dimension.', detail: [d.reason, rel && `${rel.filter(Boolean).length} of ${rel.length} cards were relevant.`] };
  }
  const conf = typeof d.confidence === 'number' ? ` at ${pct(d.confidence)} confidence` : '';
  const cites = cited === null ? '' : `, citing ${plural(cited, 'card')}`;
  return { summary: `Gave ${d.score} out of 5${conf}${cites}.`, detail: [d.reason, rel && `${rel.filter(Boolean).length} of ${rel.length} cards were relevant.`] };
}

function claimLine(r) {
  const verdict = r.supported ? 'supported' : 'not supported';
  const why = r.reason ? ', ' + r.reason : '';
  return `Claim ${r.index ?? ''}: ${verdict}${why}`;
}

function describeChecks(results) {
  const ok = results.filter((r) => r.supported).length;
  return {
    summary: `Checked ${plural(results.length, 'claim')}: ${ok} supported by the evidence, ${results.length - ok} not.`,
    detail: results.map(claimLine),
  };
}

function describeObjections(list) {
  const fatal = list.filter((o) => o.fatal).length;
  const tail = fatal ? ', ' + fatal + ' fatal' : '';
  return {
    summary: `Raised ${plural(list.length, 'objection')}${tail}.`,
    detail: list.map((o) => `${(o.dimension || '').replaceAll('_', ' ')}: ${o.claim}`),
  };
}

function describeData(d) {
  if ('score' in d) return describeScore(d);
  if (Array.isArray(d.results)) return describeChecks(d.results);
  if (Array.isArray(d.objections)) return describeObjections(d.objections);
  if (Array.isArray(d.ideas)) {
    return { summary: `Proposed ${plural(d.ideas.length, 'idea')}: ${listOf(d.ideas.map((i) => i.title))}.`, detail: d.ideas.map((i) => `${i.title}: ${i.reason || i.text || ''}`) };
  }
  if (Array.isArray(d.missing_features)) {
    return { summary: `Found ${plural(d.missing_features.length, 'missing feature')}.`, detail: d.missing_features.map((f) => f.text) };
  }
  if ('estimated_hours' in d || 'core_features' in d) {
    const feats = Array.isArray(d.core_features) ? d.core_features : [];
    const unclear = Array.isArray(d.unclear) ? d.unclear : [];
    return {
      summary: `Read the idea: for ${d.customer || 'a customer it could not name'}, about ${d.estimated_hours ?? '?'} hours to build, ${plural(feats.length, 'core feature')}.`,
      detail: [feats.length ? `Features: ${feats.join(', ')}.` : null, unclear.length ? `Unclear: ${unclear.join(' and ')}.` : null],
    };
  }
  if ('translation' in d) return { summary: `Translated from ${d.language || 'another language'}.`, detail: [d.translation] };
  const words = Object.entries(d).filter(([, v]) => typeof v === 'string' && v.length > 3).map(([, v]) => v);
  return { summary: words[0] || 'Answered.', detail: words.slice(1) };
}

// { summary, detail[] } in plain sentences, never raw JSON
export function describeAnswer(record) {
  const text = record.output || '';
  let res;
  if (!text.trim()) res = { summary: 'No text came back from the model.', detail: [] };
  else {
    const data = parseAnswer(text);
    if (data) res = describeData(data);
    else if (text.trim().startsWith('{')) {
      res = describeData(looseFields(text));
      res.detail = [...res.detail, 'The rest of this answer was cut short in the trace.'];
    } else res = { summary: text, detail: [] };
  }
  if (record.error) res.detail = [...res.detail, `The answer was rejected: ${record.error}.`];
  res.detail = res.detail.filter(Boolean);
  return res;
}

const stateName = (s) => s.trim().toLowerCase().replaceAll('_', ' ');

// Orchestrator decisions such as "CACHE -> INTAKE" or
// 'evidence retrieved {"cards": 13, "platforms": 3}' as a sentence
export function describeDecision(text) {
  const t = (text || '').trim();
  const move = t.split('->').map((x) => x.trim());
  if (move.length === 2 && move.every((x) => x && x === x.toUpperCase() && !x.includes(' '))) {
    return `Moved on from ${stateName(move[0])} to ${stateName(move[1])}.`;
  }
  const brace = t.indexOf('{');
  if (brace >= 0) {
    const fields = parseAnswer(t.slice(brace)) || looseFields(t.slice(brace));
    const parts = Object.entries(fields).map(([k, v]) => `${v} ${k.replaceAll('_', ' ')}`);
    const head = t.slice(0, brace).trim();
    const list = parts.length ? ': ' + parts.join(', ') : '';
    return `${head.charAt(0).toUpperCase()}${head.slice(1)}${list}.`;
  }
  const pairs = t.split(' ').map((tok) => (tok.includes('=') ? tok.replace('=', ' ').replaceAll('_', ' ') : tok)).join(' ');
  return `${pairs.charAt(0).toUpperCase()}${pairs.slice(1)}${/[.!?]$/.test(pairs) ? '' : '.'}`;
}
