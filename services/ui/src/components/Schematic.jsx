import { decisionPath } from './DecisionFlow.jsx';
import { GlowRun, reducedMotion, VERDICT_TEXT } from './viz.jsx';

const W = 748;
const ROW = 62;
const NODE_H = 42;
// Left lane: deep search, which the Validate workflow runs once when evidence is thin
const LANE = { x: 8, w: 92 };
const LEFT = { x: 120, w: 322 };
const RIGHT = { x: 474, w: 266 };
const rowY = (r) => 16 + r * ROW;
const STEP_S = 0.42;

const NODES = [
  { key: 'start', row: 0, col: LEFT, text: 'Idea + profile + six scored dimensions' },
  { key: 'evidence', row: 1, col: LEFT, text: 'Evidence gate: 3+ sources, 2+ platforms?', exit: { key: 'evidence-out', v: 'INSUFFICIENT_EVIDENCE', why: 'says so, does not guess' } },
  { key: 'feasibility', row: 2, col: LEFT, text: "Feasibility gate: fits student's hours?", exit: { key: 'feasibility-out', v: 'NO-GO', why: 'too big for this student' } },
  { key: 'risk', row: 3, col: LEFT, text: 'Risk gate: no legal or safety blocker?', exit: { key: 'risk-out', v: 'NO-GO', why: 'blocker is named' } },
  { key: 'duplicate', row: 4, col: LEFT, text: 'Duplicate gate: no same-user clone?', exit: { key: 'duplicate-out', v: 'NO-GO', why: 'existing product named' } },
  { key: 'six', row: 5, col: LEFT, text: 'All six dimensions scored?', exit: { key: 'six-out', v: 'INSUFFICIENT_EVIDENCE', why: 'names the missing evidence' } },
  { key: 'score', row: 6, col: LEFT, text: 'Weighted score from profile weights' },
  { key: 'conf', row: 7, col: LEFT, text: 'Overall confidence high enough?', exit: { key: 'conf-out', v: 'INSUFFICIENT_EVIDENCE', why: 'confidence too low' } },
  { key: 'go', row: 8, col: LEFT, text: 'Score >= T_go, nothing below floor?' },
  { key: 'tno', row: 8, col: RIGHT, text: 'Score >= T_no ?' },
  { key: 'sens', row: 9, col: LEFT, text: 'Sensitivity check' },
];

const OUTCOMES = [
  { key: 'tno-out-PIVOT', v: 'PIVOT', why: 'name the weakest', x: RIGHT.x, y: rowY(9.25), w: 130 },
  { key: 'tno-out-NO-GO', v: 'NO-GO', why: 'score too low', x: RIGHT.x + 140, y: rowY(9.25), w: 130 },
  { key: 'sens-out-GO', v: 'GO', why: 'stable verdict', x: LEFT.x, y: rowY(10.4), w: 160 },
  { key: 'sens-out-BORDERLINE', v: 'GO', why: 'show what flips it', x: LEFT.x + 170, y: rowY(10.4), w: 160, border: true },
];

function outcomeKey(steps) {
  const out = steps.find((s) => s.outcome);
  if (!out) return null;
  if (out.key === 'tno-out') return `tno-out-${out.outcome}`;
  if (out.key === 'sens-out') return out.borderline ? 'sens-out-BORDERLINE' : 'sens-out-GO';
  return out.key;
}

export default function Schematic({ card, selected, onSelect, showAll = false }) {
  const steps = decisionPath(card);
  const state = Object.fromEntries(steps.filter((s) => !s.outcome).map((s) => [s.key, s.state]));
  state.start = 'pass';
  const order = ['start', ...steps.filter((s) => !s.outcome).map((s) => s.key)];
  const reached = outcomeKey(steps);
  const outV = (steps.find((s) => s.outcome) || {}).outcome;
  const delay = (key) => `${Math.max(0, order.indexOf(key)) * STEP_S}s`;
  const endDelay = `${order.length * STEP_S}s`;
  const motion = !reducedMotion();
  const height = rowY(11.4);
  const spineX = LEFT.x + LEFT.w / 2;

  const pathPts = order.map((k) => {
    const n = NODES.find((x) => x.key === k);
    return [n.col.x + n.col.w / 2, rowY(n.row) + NODE_H / 2];
  });
  const pulsePath = pathPts.map((p, i) => `${i ? 'L' : 'M'}${p[0]} ${p[1]}`).join(' ');

  const pick = (key) => onSelect && onSelect(key);
  const keyProps = (key, label) => ({
    role: 'button', tabIndex: 0, 'aria-label': label,
    onClick: () => pick(key),
    onKeyDown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(key); } },
  });

  return (
    <svg className={`schematic${showAll ? ' show-all' : ''}`} viewBox={`0 0 ${W} ${height}`} aria-label="decision flow" data-testid="decision-flow">
      <defs>
        <marker id="lane-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto">
          <path d="M0 0 L10 5 L0 10 z" className="lane-arrowhead" />
        </marker>
        <pattern id="sch-grid" width="16" height="16" patternUnits="userSpaceOnUse">
          <path d="M16 0H0V16" className="grid-line" />
        </pattern>
      </defs>
      <rect width={W} height={height} fill="url(#sch-grid)" />
      <line x1={spineX} y1={rowY(0) + NODE_H} x2={spineX} y2={rowY(9)} className="wire" />
      <line x1={LEFT.x + LEFT.w} y1={rowY(8) + NODE_H / 2} x2={RIGHT.x} y2={rowY(8) + NODE_H / 2} className={`wire ${state.go === 'fail' ? 'lit' : ''}`} style={{ animationDelay: delay('tno') }} />
      <path d={`M${RIGHT.x + 65} ${rowY(8) + NODE_H} V${rowY(9.25)} M${RIGHT.x + 205} ${rowY(8) + NODE_H} V${rowY(9.25)}`} className={`wire ${state.tno ? 'lit' : ''}`} style={{ animationDelay: endDelay }} />
      <path d={`M${LEFT.x + 80} ${rowY(9) + NODE_H} V${rowY(10.4)} M${LEFT.x + 250} ${rowY(9) + NODE_H} V${rowY(10.4)}`} className={`wire ${state.sens ? 'lit' : ''}`} style={{ animationDelay: endDelay }} />
      {pathPts.length > 1 && <path d={pulsePath} pathLength={1} className="wire lit spine" style={{ animationDuration: endDelay }} />}

      {motion && pathPts.length > 1 && (
        <GlowRun d={pulsePath} tone={outV} loop calm duration={`${Math.max(4, order.length * 0.7)}s`} delay={endDelay} />
      )}

      <DeepLane deep={Boolean(card.deep_searched)} selected={selected} keyProps={keyProps} delay={delay('evidence')} motion={motion} />

      {NODES.map((n) => {
        const st = state[n.key] || 'idle';
        const y = rowY(n.row);
        const exitOn = n.exit && reached === n.exit.key;
        return (
          <g key={n.key}>
            {n.exit && (
              <g className={`exit ${exitOn ? `on v-${n.exit.v}` : ''}`} {...keyProps(n.exit.key, `${VERDICT_TEXT[n.exit.v]}: ${n.exit.why}`)} style={{ animationDelay: endDelay }}>
                <line x1={n.col.x + n.col.w} y1={y + NODE_H / 2} x2={RIGHT.x} y2={y + NODE_H / 2} className={`wire ${exitOn ? 'lit' : ''}`} />
                <text x={n.col.x + n.col.w + 12} y={y + NODE_H / 2 - 5} className="wire-label">no</text>
                <rect x={RIGHT.x} y={y} width={RIGHT.w} height={NODE_H} rx="8" className="out-box" />
                <text x={RIGHT.x + 12} y={y + 18} className="out-text">{VERDICT_TEXT[n.exit.v]}</text>
                <text x={RIGHT.x + 12} y={y + 32} className="out-why">{n.exit.why}</text>
              </g>
            )}
            <g className={`node n-${st} ${selected === n.key ? 'sel' : ''}`} style={{ animationDelay: delay(n.key) }}
              data-testid={`node-${n.key}`} {...keyProps(n.key, n.text)}>
              <rect x={n.col.x} y={y} width={n.col.w} height={NODE_H} rx="10" className="node-box" />
              <circle cx={n.col.x + 18} cy={y + NODE_H / 2} r="6" className="node-led" />
              <text x={n.col.x + 32} y={y + NODE_H / 2 + 4} className="node-text">{n.text}</text>
            </g>
          </g>
        );
      })}

      {OUTCOMES.map((o) => {
        const on = reached === o.key;
        return (
          <g key={o.key} className={`exit ${on ? `on v-${o.v}` : ''}`} style={{ animationDelay: endDelay }}
            {...keyProps(o.key, `${VERDICT_TEXT[o.v]}${o.border ? ', borderline' : ''}: ${o.why}`)}>
            <rect x={o.x} y={o.y} width={o.w} height={NODE_H} rx="8" className="out-box" />
            <text x={o.x + 10} y={o.y + 17} className="out-text">{VERDICT_TEXT[o.v]}{o.border ? ', BORDERLINE' : ''}</text>
            <text x={o.x + 10} y={o.y + 33} className="out-why">{o.why}</text>
          </g>
        );
      })}
    </svg>
  );
}

// Deep search is not a box in Figure 4: it sits beside the two gates that can
// send a run to it (thin evidence before scoring, unscored dimensions after).
function DeepLane({ deep, selected, keyProps, delay, motion }) {
  const cx = LANE.x + LANE.w / 2;
  const top = rowY(2.6);
  const yE = rowY(1) + NODE_H / 2;
  const yS = rowY(5) + NODE_H / 2;
  const loop = `M${LEFT.x} ${yE - 6} H${cx + 8} V${top} M${cx - 8} ${top} V${yE + 6} H${LEFT.x}`;
  const gaps = `M${LEFT.x} ${yS} H${cx} V${top + 76}`;
  return (
    <g className={`lane${deep ? ' ran' : ''}`}>
      <path d={loop} className="wire lane-wire" markerEnd="url(#lane-arrow)" />
      <path d={gaps} className="wire lane-wire" />
      <text x={LEFT.x - 6} y={yE - 11} className="wire-label lane-label" style={{ textAnchor: 'end' }}>thin</text>
      <text x={LEFT.x - 6} y={yS - 6} className="wire-label lane-label" style={{ textAnchor: 'end' }}>gaps</text>
      <g className={`node lane-node ${deep ? 'n-info' : 'n-idle'} ${selected === 'deep' ? 'sel' : ''}`} data-testid="node-deep" {...keyProps('deep', deep ? 'Deep search ran in this run' : 'Deep search, not needed in this run')}>
        <rect x={LANE.x} y={top} width={LANE.w} height="76" rx="10" className="node-box" />
        <text x={cx} y={top + 26} className="node-text lane-text">Deep</text>
        <text x={cx} y={top + 42} className="node-text lane-text">search</text>
        <text x={cx} y={top + 62} className="out-why lane-sub">{deep ? 'ran once' : 'not needed'}</text>
      </g>
      {deep && motion && <GlowRun d={loop} delay={delay} duration="1.4s" />}
    </g>
  );
}
