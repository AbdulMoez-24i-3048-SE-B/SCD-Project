import { useState } from 'react';
import DecisionFlow from './DecisionFlow.jsx';
import Icon from './Icon.jsx';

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

const GATE_ICON = { pass: 'check', fail: 'cross', not_checked: 'dot' };

const clamp = (n) => `${Math.max(0, Math.min(100, n))}%`;

function ScoreTrack({ score, thresholds }) {
  return (
    <div className="track-wrap" aria-hidden="true">
      <div className="track">
        <span className="zone z-no" style={{ width: clamp(thresholds.T_no) }} />
        <span className="zone z-pivot" style={{ width: clamp(thresholds.T_go - thresholds.T_no) }} />
        <span className="zone z-go" />
        {score !== null && <span className="marker" style={{ left: clamp(score) }} />}
      </div>
      <div className="ticks">
        <span style={{ left: clamp(thresholds.T_no) }}>{thresholds.T_no}</span>
        <span style={{ left: clamp(thresholds.T_go) }}>{thresholds.T_go}</span>
      </div>
    </div>
  );
}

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
    <article className={`card verdict-card tone-${v.verdict}`} aria-label="verdict card">
      <header className="verdict-head">
        <div>
          <h2>{card.title}</h2>
          <p className="muted">
            Version {card.version}
            {card.served_from_cache && <span className="chip cache" data-testid="from-cache">served from cache</span>}
          </p>
        </div>
        <div className={`verdict-badge v-${v.verdict}`} data-testid="verdict">
          {VERDICT_TEXT[v.verdict]}
          {v.stability === 'BORDERLINE' && <span className="borderline">BORDERLINE</span>}
        </div>
      </header>

      <dl className="facts">
        <div className="stat">
          <dt>Score</dt>
          <dd className="big">{v.score === null ? '-' : `${v.score} / 100`}</dd>
        </div>
        <div className="stat">
          <dt>Confidence</dt>
          <dd className="big">{Math.round(v.confidence * 100)}%</dd>
          <span className="meter" aria-hidden="true"><i style={{ width: clamp(v.confidence * 100) }} /></span>
        </div>
        <div className="stat">
          <dt>Thresholds</dt>
          <dd>GO at {v.thresholds.T_go}, NO-GO below {v.thresholds.T_no}</dd>
        </div>
      </dl>
      <ScoreTrack score={v.score} thresholds={v.thresholds} />

      <section className="vsec">
        <h3>Gates</h3>
        <ul className="gates">
          {Object.entries(v.gates).map(([name, state]) => (
            <li key={name} className={`gate g-${state}`}>
              <Icon name={GATE_ICON[state] || 'dot'} size={14} />
              <span>{name}</span>
              <em>{state.replace('_', ' ')}</em>
            </li>
          ))}
        </ul>
        {v.gate_messages.length > 0 && (
          <ul className="messages">{v.gate_messages.map((m) => <li key={m}>{m}</li>)}</ul>
        )}
      </section>

      {(v.verdict === 'INSUFFICIENT_EVIDENCE' || (v.missing && v.missing.length > 0)) && (
        <section className="vsec missing callout" data-testid="missing">
          <h3>What was missing</h3>
          <p>The system does not guess. It needs:</p>
          <ul>{v.missing.map((m) => <li key={m}>{m}</li>)}</ul>
        </section>
      )}

      <section className="vsec">
        <h3>Six dimensions</h3>
        <div className="table-wrap">
          <table className="scores">
            <thead>
              <tr><th>Dimension</th><th>Score (0-5)</th><th>Weight</th><th>Confidence</th><th>Evidence</th><th /></tr>
            </thead>
            <tbody>
              {v.scores.map((s) => (
                <tr key={s.dimension}>
                  <td className="dim-name">{LABELS[s.dimension]}</td>
                  <td>
                    <div className="dimscore">
                      <span>{s.score === null ? 'abstained' : s.score}</span>
                      {s.score !== null && (
                        <span className="meter" aria-hidden="true"><i style={{ width: clamp((s.score / 5) * 100) }} /></span>
                      )}
                    </div>
                  </td>
                  <td>{v.weights[s.dimension]}</td>
                  <td>{Math.round(s.confidence * 100)}%</td>
                  <td>
                    <EvidenceLinks ids={s.evidence_ids} index={card.evidence_index} />
                    {s.reason && <p className="reason">{s.reason}</p>}
                    <p className="dim-meta" data-testid={`meta-${s.dimension}`}>
                      {s.features && Object.keys(s.features).length > 0 && (
                        <span>features: {Object.entries(s.features).map(([k, val]) => `${k} ${Number(val.toFixed(3))}`).join(', ')}</span>
                      )}
                      {s.rubric_version && <span>rubric <code>{s.rubric_version}</code></span>}
                      {s.model && <span>model <code>{s.model}</code></span>}
                    </p>
                  </td>
                  <td>
                    {onChallenge && s.score !== null && s.reason && !gatesFailed && (
                      <button
                        type="button"
                        className="secondary small"
                        disabled={busy}
                        onClick={() => {
                          setOpenDim(s.dimension);
                          onChallenge(s.dimension, s.reason);
                        }}
                      >
                        Challenge
                      </button>
                    )}
                    {openDim === s.dimension && busy && <span className="muted checking"> checking</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <DecisionFlow card={card} />

      {v.sensitivity.runs > 0 && (
        <section className="vsec">
          <h3>Stability</h3>
          <p className={`stability ${v.sensitivity.flipped === 0 ? 'stable' : 'shaky'}`}>
            {v.sensitivity.flipped === 0
              ? `Stable: the verdict held in all ${v.sensitivity.runs} sensitivity runs.`
              : `Borderline: ${v.sensitivity.flipped} of ${v.sensitivity.runs} runs changed the verdict.`}
          </p>
          {v.sensitivity.flips.length > 0 && <ul className="flips">{v.sensitivity.flips.map((f) => <li key={f}>{f}</li>)}</ul>}
        </section>
      )}

      {card.objections && card.objections.length > 0 && (
        <section className="vsec">
          <h3>Skeptic objections</h3>
          <ul className="objections">
            {card.objections.map((o, i) => (
              <li key={i} className={o.accepted ? 'accepted' : 'rejected'}>
                <strong>{o.accepted ? 'Accepted' : 'Discarded'}</strong>
                <span><span className="muted">{LABELS[o.dimension] || o.dimension}:</span> {o.claim}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {v.what_would_make_go.length > 0 && (
        <section className="vsec">
          <h3>What would make this GO?</h3>
          <ol className="whatif">
            {v.what_would_make_go.map((w, i) => (
              <li key={w.change}>
                <div className="grow">
                  <p>{w.change}</p>
                  {w.new_score !== null && w.new_score !== undefined && (
                    <p className="muted">
                      Score {w.new_score}, {w.new_verdict}{w.new_stability ? ', ' + w.new_stability.toLowerCase() : ''}
                    </p>
                  )}
                </div>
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
