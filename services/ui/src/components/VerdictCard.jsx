import { useState } from 'react';

const LABELS = {
  demand_pain: 'Demand and pain',
  competition: 'Competition',
  differentiation: 'Differentiation',
  feasibility: 'Feasibility for you',
  risk: 'Risk',
  learning: 'Learning and portfolio value',
};

const VERDICT_TEXT = {
  GO: 'GO',
  PIVOT: 'PIVOT',
  'NO-GO': 'NO-GO',
  INSUFFICIENT_EVIDENCE: 'INSUFFICIENT EVIDENCE',
};

function EvidenceLinks({ ids, index }) {
  if (!ids || ids.length === 0) return <span className="muted">no evidence</span>;
  return (
    <span className="evidence">
      {ids.map((id) => {
        const ev = index && index[id];
        return ev ? (
          <a key={id} href={ev.url} target="_blank" rel="noreferrer" title={ev.quote}>
            {ev.source}: {ev.name}
          </a>
        ) : (
          <span key={id} className="muted">{id}</span>
        );
      })}
    </span>
  );
}

export default function VerdictCard({ card, onChallenge, onWhatIf, busy }) {
  const [openDim, setOpenDim] = useState(null);
  const v = card.verdict;
  const gatesFailed = Object.values(v.gates).some((g) => g === 'fail');
  return (
    <article className="card verdict-card" aria-label="verdict card">
      <header className="verdict-head">
        <div>
          <h2>{card.title}</h2>
          <p className="muted">Version {card.version}</p>
        </div>
        <div className={`verdict-badge v-${v.verdict}`} data-testid="verdict">
          {VERDICT_TEXT[v.verdict]}
          {v.stability === 'BORDERLINE' && <span className="borderline">BORDERLINE</span>}
        </div>
      </header>

      <dl className="facts">
        <div><dt>Score</dt><dd>{v.score === null ? '-' : `${v.score} / 100`}</dd></div>
        <div><dt>Confidence</dt><dd>{Math.round(v.confidence * 100)}%</dd></div>
        <div><dt>Thresholds</dt><dd>GO at {v.thresholds.T_go}, NO-GO below {v.thresholds.T_no}</dd></div>
      </dl>

      <section>
        <h3>Gates</h3>
        <ul className="gates">
          {Object.entries(v.gates).map(([name, state]) => (
            <li key={name} className={`gate g-${state}`}>{name}: {state.replace('_', ' ')}</li>
          ))}
        </ul>
        {v.gate_messages.length > 0 && (
          <ul className="messages">{v.gate_messages.map((m) => <li key={m}>{m}</li>)}</ul>
        )}
      </section>

      {v.verdict === 'INSUFFICIENT_EVIDENCE' && (
        <section className="missing" data-testid="missing">
          <h3>What was missing</h3>
          <p>The system does not guess. It needs:</p>
          <ul>{v.missing.map((m) => <li key={m}>{m}</li>)}</ul>
        </section>
      )}

      <section>
        <h3>Six dimensions</h3>
        <table className="scores">
          <thead>
            <tr><th>Dimension</th><th>Score (0-5)</th><th>Weight</th><th>Confidence</th><th>Evidence</th><th /></tr>
          </thead>
          <tbody>
            {v.scores.map((s) => (
              <tr key={s.dimension}>
                <td>{LABELS[s.dimension]}</td>
                <td>{s.score === null ? 'abstained' : s.score}</td>
                <td>{v.weights[s.dimension]}</td>
                <td>{Math.round(s.confidence * 100)}%</td>
                <td>
                  <EvidenceLinks ids={s.evidence_ids} index={card.evidence_index} />
                  {s.reason && <p className="reason">{s.reason}</p>}
                </td>
                <td>
                  {onChallenge && s.score !== null && s.reason && !gatesFailed && (
                    <button
                      type="button"
                      className="link"
                      disabled={busy}
                      onClick={() => {
                        setOpenDim(s.dimension);
                        onChallenge(s.dimension, s.reason);
                      }}
                    >
                      Challenge
                    </button>
                  )}
                  {openDim === s.dimension && busy && <span className="muted"> checking</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {v.sensitivity.runs > 0 && (
        <section>
          <h3>Stability</h3>
          <p>
            {v.sensitivity.flipped === 0
              ? `Stable: the verdict held in all ${v.sensitivity.runs} sensitivity runs.`
              : `Borderline: ${v.sensitivity.flipped} of ${v.sensitivity.runs} runs changed the verdict.`}
          </p>
          {v.sensitivity.flips.length > 0 && <ul>{v.sensitivity.flips.map((f) => <li key={f}>{f}</li>)}</ul>}
        </section>
      )}

      {card.objections && card.objections.length > 0 && (
        <section>
          <h3>Skeptic objections</h3>
          <ul className="objections">
            {card.objections.map((o, i) => (
              <li key={i} className={o.accepted ? 'accepted' : 'rejected'}>
                <strong>{o.accepted ? 'Accepted' : 'Discarded'}</strong> ({LABELS[o.dimension] || o.dimension}): {o.claim}
              </li>
            ))}
          </ul>
        </section>
      )}

      {v.what_would_make_go.length > 0 && (
        <section>
          <h3>What would make this GO?</h3>
          <ol className="whatif">
            {v.what_would_make_go.map((w, i) => (
              <li key={w.change}>
                {w.change}
                {w.new_score !== null && w.new_score !== undefined && ` (score ${w.new_score}, ${w.new_verdict}${w.new_stability ? ', ' + w.new_stability.toLowerCase() : ''})`}
                {onWhatIf && (
                  <button type="button" className="secondary" disabled={busy} onClick={() => onWhatIf(i)}>
                    Apply as version {card.version + 1}
                  </button>
                )}
              </li>
            ))}
          </ol>
        </section>
      )}
    </article>
  );
}
