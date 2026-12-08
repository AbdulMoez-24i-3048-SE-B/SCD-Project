import { useState } from 'react';
import { ChallengeWorking, decisionPath, RunFacts } from './DecisionFlow.jsx';
import Schematic from './Schematic.jsx';
import {
  ConfLine, EvidenceCheck, FeasibilityCheck, ReachTable, ScoreLine, ThresholdCheck,
} from './Working.jsx';
import {
  DIMS, FLOOR_DIMS, Gauge, LONG, Meter, Pair, ScoreBar, SHORT, Slots, StackedScore, VERDICT_TEXT, WeightedRose,
} from './viz.jsx';

const isAbstained = (s) => s.score === null || !s.evidence_ids || s.evidence_ids.length === 0;

function EvidenceLinks({ ids, index }) {
  if (!ids || ids.length === 0) return <span className="muted">no evidence</span>;
  return (
    <span className="evidence">
      {ids.map((id) => {
        const ev = index && index[id];
        return ev ? (
          <a key={id} href={ev.url} target="_blank" rel="noreferrer" title={ev.quote} className={`ev ev-${ev.source}`}>
            {ev.source}: {ev.name}
          </a>
        ) : (
          <code key={id}>{id}</code>
        );
      })}
    </span>
  );
}

function defaultKey(card) {
  const steps = decisionPath(card).filter((s) => !s.outcome);
  return steps.length ? steps[steps.length - 1].key : 'start';
}

function DimensionDetail({ d, card, onChallenge, busy, gatesFailed }) {
  const v = card.verdict;
  const s = v.scores.find((x) => x.dimension === d) || {};
  const abst = isAbstained(s);
  const objections = (card.objections || []).filter((o) => o.dimension === d);
  return (
    <div className="panel-body" data-testid={`detail-${d}`}>
      <h3>{LONG[d]}</h3>
      <div className="dim-head">
        <div className="dim-big"><strong>{abst ? 'no evidence' : s.score}</strong>{!abst && <span>of 5</span>}</div>
        <div className="dim-meters">
          <span>Score</span><Meter value={abst ? 0 : s.score} max={5} mark={FLOOR_DIMS.includes(d) ? v.thresholds.floor : undefined} />
          <span>Confidence {Math.round((s.confidence || 0) * 100)}%</span><Meter value={s.confidence || 0} />
          <span>Weight {v.weights[d]} of 100</span><Meter value={v.weights[d]} max={40} />
        </div>
      </div>
      <h4>Evidence</h4>
      <EvidenceLinks ids={s.evidence_ids} index={card.evidence_index} />
      {s.reason && <p className="reason">{s.reason}</p>}
      {s.features && Object.keys(s.features).length > 0 && (
        <>
          <h4>Computed features</h4>
          <div className="feat-chips">
            {Object.entries(s.features).map(([k, val]) => <span key={k} className="feat"><em>{k.replaceAll('_', ' ')}</em>{Number(val.toFixed(3))}</span>)}
          </div>
        </>
      )}
      <p className="muted small">{s.rubric_version && <>Rubric <code>{s.rubric_version}</code> </>}{s.model && <>scored by <code>{s.model}</code></>}</p>
      {objections.length > 0 && (
        <ul className="objections">
          {objections.map((o, i) => (
            <li key={i} className={o.accepted ? 'accepted' : 'rejected'}><strong>{o.accepted ? 'Accepted' : 'Discarded'}</strong><span>{o.claim}</span></li>
          ))}
        </ul>
      )}
      {onChallenge && !abst && s.reason && !gatesFailed && (
        <button type="button" className="secondary" disabled={busy} onClick={() => onChallenge(d, s.reason)}>Challenge</button>
      )}
      {busy && <span className="muted checking">checking against the evidence</span>}
    </div>
  );
}

function OutcomeDetail({ card }) {
  const v = card.verdict;
  return (
    <div className="panel-body">
      <h3>{VERDICT_TEXT[v.verdict]}{v.stability === 'BORDERLINE' ? ', borderline' : ''}</h3>
      {v.gate_messages.length > 0 && <ul className="messages">{v.gate_messages.map((m) => <li key={m}>{m}</li>)}</ul>}
      {v.missing && v.missing.length > 0 && <ul className="messages">{v.missing.map((m) => <li key={m}>Needs {m}</li>)}</ul>}
      {v.weakest_dimension && <p>Weakest dimension: {LONG[v.weakest_dimension]}</p>}
    </div>
  );
}

function StepDetail({ k, card }) {
  const v = card.verdict;
  const g = card.gate_inputs || {};
  const r = v.rules || {};
  const t = v.thresholds;
  const index = card.evidence_index || {};
  if (k === 'deep') {
    return (
      <div>
        <h3>Deep search</h3>
        <p>
          {card.deep_searched
            ? 'This run searched the sources live once, because the knowledge base was thin for this idea. Any new cards went into the knowledge base before the evidence was retrieved and scored.'
            : 'Not needed in this run: the knowledge base already had enough evidence.'}
        </p>
        <p className="muted small">The Validate workflow runs it at most once, either before scoring when the evidence gate would fail, or after a verdict that left dimensions unscored. Figure 4 then decides on the new evidence.</p>
      </div>
    );
  }
  if (k === 'evidence') {
    const bySource = {};
    Object.values(index).forEach((e) => { (bySource[e.source] = bySource[e.source] || new Set()).add(e.name); });
    return (
      <div className="panel-body">
        <h3>Evidence gate</h3>
        <Slots have={g.n_sources ?? 0} need={r.min_sources ?? 3} label="independent sources cited" />
        <Slots have={g.n_platforms ?? 0} need={r.min_platforms ?? 2} label="platforms" />
        <EvidenceCheck g={g} r={r} />
        <div className="src-groups">
          {Object.entries(bySource).map(([src, names]) => (
            <div key={src} className={`src src-${src}`}><strong>{src}</strong>{[...names].map((n) => <span key={n}>{n}</span>)}</div>
          ))}
        </div>
        {card.evidence_retrieved && <p className="muted small">Retrieval found {card.evidence_retrieved.cards} cards; only cited ones count.{card.deep_searched ? ' A live search ran.' : ''}</p>}
      </div>
    );
  }
  if (k === 'feasibility') {
    return (
      <div className="panel-body">
        <h3>Feasibility gate</h3>
        <Pair a={g.estimated_hours ?? 0} b={card.available_hours ?? 0} aLabel="Needed" bLabel="You have" unit=" h" />
        <FeasibilityCheck card={card} g={g} />
      </div>
    );
  }
  if (k === 'risk') {
    const b = g.risk_blockers || [];
    return (
      <div className="panel-body">
        <h3>Risk gate</h3>
        {b.length ? <ul className="messages">{b.map((x) => <li key={x}>{x}</li>)}</ul> : <p className="ok-line">No legal or safety blocker found</p>}
      </div>
    );
  }
  if (k === 'duplicate') {
    const diff = (v.scores.find((x) => x.dimension === 'differentiation') || {}).score;
    return (
      <div className="panel-body">
        <h3>Duplicate gate</h3>
        {g.duplicate_product ? <p>{g.duplicate_product} covers the same core features for the same user.</p> : <p className="ok-line">No same-user clone found</p>}
        <p className="muted small">Differentiation {diff ?? '-'}; a clone passes at {r.differentiation_override ?? 3} or more.</p>
        <Meter value={diff || 0} max={5} mark={r.differentiation_override ?? 3} />
      </div>
    );
  }
  if (k === 'six') {
    return (
      <div className="panel-body">
        <h3>Six scored dimensions</h3>
        <div className="six-chips">
          {DIMS.map((d) => {
            const s = v.scores.find((x) => x.dimension === d) || {};
            return <span key={d} className={`six ${isAbstained(s) ? 'off' : 'on'}`}>{SHORT[d]}</span>;
          })}
        </div>
        <p className="muted small">A dimension with no evidence to cite abstains, and the engine does not guess for it.</p>
      </div>
    );
  }
  if (k === 'score') {
    return (
      <div className="panel-body">
        <h3>Weighted score</h3>
        <StackedScore scores={v.scores} weights={v.weights} />
        {v.weakest_dimension && <p className="muted small">Weakest: {SHORT[v.weakest_dimension]}, the lowest score (a tie goes to the heavier weight).</p>}
      </div>
    );
  }
  if (k === 'conf') {
    return (
      <div className="panel-body">
        <h3>Overall confidence</h3>
        <Gauge value={v.confidence} threshold={r.min_confidence ?? 0.5} />
        <ConfLine v={v} nSources={g.n_sources ?? 0} need={r.min_confidence ?? 0.5} />
      </div>
    );
  }
  if (k === 'go' || k === 'tno') {
    return (
      <div className="panel-body">
        <h3>Thresholds and floor</h3>
        <ScoreBar score={v.score} tGo={t.T_go} tNo={t.T_no} />
        <div className="floor-row">
          {FLOOR_DIMS.map((d) => {
            const s = v.scores.find((x) => x.dimension === d) || {};
            const ok = s.score !== null && s.score >= t.floor;
            return <span key={d} className={`floorchip ${ok ? 'f-ok' : 'f-bad'}`}>{SHORT[d]} {s.score ?? '-'}</span>;
          })}
        </div>
        <ThresholdCheck v={v} />
        <p className="muted small">GO needs {t.T_go}+ and no score below {t.floor} on the first five dimensions.</p>
      </div>
    );
  }
  if (k === 'sens') {
    const s = v.sensitivity;
    return (
      <div className="panel-body">
        <h3>Sensitivity check</h3>
        <div className="runs" aria-hidden="true">
          {Array.from({ length: s.runs }).map((_, i) => <span key={i} className={i < s.flipped ? 'flip' : 'hold'} />)}
        </div>
        <p className={`stability ${s.flipped === 0 ? 'stable' : 'shaky'}`}>
          {s.flipped === 0 ? `Stable: the verdict held in all ${s.runs} runs.` : `Borderline: ${s.flipped} of ${s.runs} runs changed the verdict.`}
        </p>
        {s.flips.length > 0 && <ul className="flips">{s.flips.map((f) => <li key={f}>{f}</li>)}</ul>}
        <p className="muted small">
          {s.runs} runs: each of the six weights moved up and down by {Math.round((r.weight_shift ?? 0.1) * 100)}% (the others share the difference),
          then the least confident score moved up and down by {r.score_shift ?? 0.5}.
        </p>
      </div>
    );
  }
  return null;
}

function noChangeText(v) {
  if (v.verdict === 'GO' && v.stability !== 'BORDERLINE') return null;
  if (v.verdict === 'GO') return 'This GO is borderline, and no single score change makes it stable. The sensitivity check shows what flips it.';
  return `No single score change turns this ${v.verdict} into a GO. The table shows the best each dimension could do on its own.`;
}

function WhatIf({ card, onWhatIf, busy }) {
  const v = card.verdict;
  const t = v.thresholds;
  const none = v.what_would_make_go.length === 0 ? noChangeText(v) : null;
  return (
    <div className="panel-body">
      <h3>What would make this GO?</h3>
      {v.what_would_make_go.length === 0 && !none && <p className="ok-line">Already a stable GO</p>}
      {none && <p className="warn-line" data-testid="no-go-path">{none}</p>}
      {none && <ReachTable v={v} />}
      <ol className="whatif2">
        {v.what_would_make_go.map((w, i) => (
          <li key={w.change}>
            <p>{w.change}</p>
            {w.from_value !== undefined && w.from_value !== null && (
              <div className="move"><Meter value={w.from_value} max={5} className="from" /><Meter value={w.to_value} max={5} className="to" /></div>
            )}
            {w.new_score !== null && w.new_score !== undefined && (
              <>
                <ScoreBar score={w.new_score} tGo={t.T_go} tNo={t.T_no} />
                <p className="muted small">New score {w.new_score}: {w.new_verdict}{w.new_stability ? `, ${w.new_stability.toLowerCase()}` : ''}</p>
              </>
            )}
            {onWhatIf && (
              <button type="button" className="secondary" disabled={busy} onClick={() => onWhatIf(i)}>Apply as version {card.version + 1}</button>
            )}
          </li>
        ))}
      </ol>
    </div>
  );
}

function ChallengeDetail({ card }) {
  return (
    <div className="panel-body">
      <h3>Skeptic challenge</h3>
      <ul className="objections">
        {(card.objections || []).map((o, i) => (
          <li key={i} className={o.accepted ? 'accepted' : 'rejected'}>
            <strong>{o.accepted ? 'Accepted' : 'Discarded'}</strong>
            <span><span className="muted">{LONG[o.dimension] || o.dimension}:</span> {o.claim}</span>
          </li>
        ))}
      </ul>
      {(card.objections || []).length === 0 && <p className="muted">No objections were raised.</p>}
      <ChallengeWorking card={card} />
    </div>
  );
}

export default function VerdictCard({ card, onChallenge, onWhatIf, busy }) {
  const v = card.verdict;
  const [sel, setSel] = useState(defaultKey(card));
  const gatesFailed = Object.values(v.gates).some((g) => g === 'fail');
  const rules = v.rules || {};
  let panel;
  if (DIMS.includes(sel)) panel = <DimensionDetail d={sel} card={card} onChallenge={onChallenge} busy={busy} gatesFailed={gatesFailed} />;
  else if (sel === 'whatif') panel = <WhatIf card={card} onWhatIf={onWhatIf} busy={busy} />;
  else if (sel === 'challenge') panel = <ChallengeDetail card={card} />;
  else if (sel === 'inputs' || sel === 'start') panel = <div className="panel-body"><RunFacts card={card} /></div>;
  else if (sel.includes('-out')) panel = <OutcomeDetail card={card} />;
  else panel = <StepDetail k={sel} card={card} />;
  const tabs = [
    ['inputs', 'Inputs and versions'],
    ['challenge', `Challenge (${(card.objections || []).length})`],
    ['whatif', `What would make this GO? (${v.what_would_make_go.length})`],
  ];

  return (
    <article className={`card verdict-card tone-${v.verdict}`} aria-label="verdict card">

      <div className="vc-hero">
        <div className="vc-verdict">
          <p className="vc-version muted">
            Version {card.version}
            {card.served_from_cache && <span className="chip cache" data-testid="from-cache">served from cache</span>}
          </p>
          <div className={`verdict-node v-${v.verdict}`} data-testid="verdict">
            <span>{VERDICT_TEXT[v.verdict]}</span>
            {v.stability === 'BORDERLINE' && <em className="borderline">BORDERLINE</em>}
          </div>
          <p className="vc-score"><strong>{v.score === null ? '-' : `${v.score} / 100`}</strong></p>
          <ScoreLine v={v} />
          <ScoreBar score={v.score} tGo={v.thresholds.T_go} tNo={v.thresholds.T_no} />
          <Gauge value={v.confidence} threshold={rules.min_confidence ?? 0.5} />
          {v.score !== null && <ConfLine v={v} nSources={(card.gate_inputs || {}).n_sources ?? 0} need={rules.min_confidence ?? 0.5} />}
          {(v.verdict === 'INSUFFICIENT_EVIDENCE' || (v.missing && v.missing.length > 0)) && (
            <div className="missing-signal" data-testid="missing">
              <strong>Missing</strong>
              <ul>{v.missing.map((m) => <li key={m}>{m}</li>)}</ul>
            </div>
          )}
        </div>
        <figure className="vc-rose">
          <WeightedRose scores={v.scores} weights={v.weights} floor={v.thresholds.floor} selected={sel} onSelect={setSel} />
          <figcaption className="muted small">Petal length is the score, petal width is the weight. The dashed ring is the floor. Select a petal for its evidence.</figcaption>
        </figure>
      </div>

      <div className="vc-body">
        <div className="vc-flow">
          <h3>How the engine decided</h3>
          <Schematic card={card} selected={sel} onSelect={setSel} />
        </div>
        <aside className="vc-panel" aria-live="polite">
          <div className="vc-panel-inner">
          <div className="panel-tabs">
            {tabs.map(([k, label]) => (
              <button key={k} type="button" className={`tab ${sel === k ? 'on' : ''}`} onClick={() => setSel(k)}>{label}</button>
            ))}
          </div>
          <div className="panel-swap" key={sel}>{panel}</div>
          </div>
        </aside>
      </div>
    </article>
  );
}
