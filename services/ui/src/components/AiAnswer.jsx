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
