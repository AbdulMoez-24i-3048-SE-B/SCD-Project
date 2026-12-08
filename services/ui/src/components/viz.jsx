import { useEffect, useRef, useState } from 'react';

export const DIMS = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];
export const FLOOR_DIMS = DIMS.slice(0, 5);
export const SHORT = {
  demand_pain: 'Demand',
  competition: 'Competition',
  differentiation: 'Differentiation',
  feasibility: 'Feasibility',
  risk: 'Risk',
  learning: 'Learning',
};
export const LONG = {
  demand_pain: 'Demand and pain',
  competition: 'Competition',
  differentiation: 'Differentiation',
  feasibility: 'Feasibility for you',
  risk: 'Risk',
  learning: 'Learning and portfolio value',
};
export const VERDICT_TEXT = { GO: 'GO', PIVOT: 'PIVOT', 'NO-GO': 'NO-GO', INSUFFICIENT_EVIDENCE: 'INSUFFICIENT EVIDENCE' };

export function reducedMotion() {
  try {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  } catch {
    return true;
  }
}

// A light that travels along an SVG path. Three strokes of different length
// and blur share one centre, so the light fades out at both ends.
export function GlowRun({ d, tone = 'info', duration = '1s', delay = '0s', loop = false, calm = false }) {
  if (reducedMotion()) return null;
  const cls = `glow v-${tone}${loop ? ' loop' : ''}${calm ? ' calm' : ''}`;
  return (
    <g className={cls} style={{ animationDuration: duration, animationDelay: delay }} aria-hidden="true">
      <path d={d} pathLength={1} className="g-halo" />
      <path d={d} pathLength={1} className="g-body" />
      <path d={d} pathLength={1} className="g-core" />
    </g>
  );
}

export function useMounted(delay = 30) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setOn(true), delay);
    return () => clearTimeout(t);
  }, [delay]);
  return on;
}

const polar = (cx, cy, r, deg) => {
  const a = ((deg - 90) * Math.PI) / 180;
  return [cx + r * Math.cos(a), cy + r * Math.sin(a)];
};

function sector(cx, cy, r0, r1, a0, a1) {
  const large = a1 - a0 > 180 ? 1 : 0;
  const [x0, y0] = polar(cx, cy, r1, a0);
  const [x1, y1] = polar(cx, cy, r1, a1);
  const [x2, y2] = polar(cx, cy, r0, a1);
  const [x3, y3] = polar(cx, cy, r0, a0);
  return `M${x0} ${y0} A${r1} ${r1} 0 ${large} 1 ${x1} ${y1} L${x2} ${y2} A${r0} ${r0} 0 ${large} 0 ${x3} ${y3} Z`;
}

export function Gauge({ value, threshold = 0.5, label = 'Confidence' }) {
  const on = useMounted();
  const v = Math.max(0, Math.min(1, value || 0));
  const r = 70;
  const len = Math.PI * r;
  const [tx, ty] = polar(90, 90, r, -90 + threshold * 180);
  const [tx2, ty2] = polar(90, 90, r + 12, -90 + threshold * 180);
  const ok = v >= threshold;
  return (
    <figure className="gauge" aria-label={`${label} ${Math.round(v * 100)}%`}>
      <svg viewBox="0 0 180 104" role="img" aria-hidden="true">
        <path d={`M20 90 A${r} ${r} 0 0 1 160 90`} className="g-track" />
        <path
          d={`M20 90 A${r} ${r} 0 0 1 160 90`}
          className={`g-fill ${ok ? 'ok' : 'low'}`}
          style={{ strokeDasharray: len, strokeDashoffset: on ? len * (1 - v) : len }}
        />
        <line x1={tx} y1={ty} x2={tx2} y2={ty2} className="g-tick" />
      </svg>
      <figcaption>
        <strong>{Math.round(v * 100)}%</strong>
        <span>{label}, needs {Math.round(threshold * 100)}%</span>
      </figcaption>
    </figure>
  );
}

export function ScoreBar({ score, tGo, tNo }) {
  const on = useMounted();
  const pos = score === null || score === undefined ? null : Math.max(0, Math.min(100, score));
  return (
    <div className="scorebar" aria-hidden="true">
      <div className="sb-zones">
        <span className="z-no" style={{ width: `${tNo}%` }}>NO-GO</span>
        <span className="z-pivot" style={{ width: `${tGo - tNo}%` }}>PIVOT</span>
        <span className="z-go" style={{ width: `${100 - tGo}%` }}>GO</span>
      </div>
      {pos !== null && <span className="sb-marker" style={{ left: `${on ? pos : 0}%` }} />}
      <div className="sb-ticks">
        <span style={{ left: 0 }}>0</span>
        <span style={{ left: `${tNo}%` }}>{tNo}</span>
        <span style={{ left: `${tGo}%` }}>{tGo}</span>
        <span style={{ left: '100%' }}>100</span>
      </div>
    </div>
  );
}

export function WeightedRose({ scores, weights, floor = 1.5, selected, onSelect, size = 300, compare }) {
  const on = useMounted();
  const cx = size / 2;
  const cy = size / 2;
  const r0 = size * 0.06;
  const R = size * 0.36;
  const radius = (s) => r0 + ((R - r0) * s) / 5;
  let angle = 0;
  const petals = DIMS.map((d) => {
    const s = scores.find((x) => x.dimension === d) || { score: null };
    const span = ((weights[d] || 0) / 100) * 360;
    const a0 = angle + 1.2;
    const a1 = angle + span - 1.2;
    angle += span;
    return { d, s, a0, a1, mid: (a0 + a1) / 2 };
  });
  return (
    <svg className="rose" viewBox={`0 0 ${size} ${size}`} role="img" aria-label="six dimensions: petal length is the score, petal width is the weight">
      {[1, 2, 3, 4, 5].map((k) => <circle key={k} cx={cx} cy={cy} r={radius(k)} className="r-ring" />)}
      <circle cx={cx} cy={cy} r={radius(floor)} className="r-floor" />
      {petals.map((p, i) => {
        const abst = p.s.score === null || p.s.score === undefined;
        const low = !abst && FLOOR_DIMS.includes(p.d) && p.s.score < floor;
        const cls = `r-petal ${abst ? 'abst' : low ? 'low' : ''} ${selected === p.d ? 'sel' : ''}`;
        const [lx, ly] = polar(cx, cy, R + size * 0.075, p.mid);
        const anchor = lx < cx - 4 ? 'end' : lx > cx + 4 ? 'start' : 'middle';
        return (
          <g key={p.d} className="r-g" data-testid={`petal-${p.d}`} onClick={() => onSelect && onSelect(p.d)}
            role={onSelect ? 'button' : undefined} tabIndex={onSelect ? 0 : undefined}
            aria-label={`${LONG[p.d]}: ${abst ? 'abstained' : p.s.score}, weight ${weights[p.d]}`}
            onKeyDown={(e) => { if (onSelect && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onSelect(p.d); } }}>
            <path d={sector(cx, cy, r0, R, p.a0, p.a1)} className="r-slot" />
            <path
              d={sector(cx, cy, r0, abst ? R : radius(p.s.score), p.a0, p.a1)}
              className={cls}
              style={{ transform: on ? 'scale(1)' : 'scale(0.2)', transitionDelay: `${i * 70}ms`, transformOrigin: `${cx}px ${cy}px` }}
            />
            {compare && (() => {
              const c = compare.find((x) => x.dimension === p.d);
              return c && c.score !== null ? <path d={sector(cx, cy, r0, radius(c.score), p.a0, p.a1)} className="r-compare" /> : null;
            })()}
            <text x={lx} y={ly} textAnchor={anchor} className="r-label">
              <tspan x={lx} dy="-0.2em">{SHORT[p.d]}</tspan>
              <tspan x={lx} dy="1.15em" className="r-val">{abst ? 'no evidence' : `${p.s.score}/5`}, weight {weights[p.d]}</tspan>
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export function StackedScore({ scores, weights }) {
  const on = useMounted();
  const parts = DIMS.map((d) => {
    const s = scores.find((x) => x.dimension === d);
    const w = weights[d] || 0;
    const score = s && s.score !== null ? s.score : null;
    return { d, w, score, got: score === null ? 0 : (w * score) / 5 };
  });
  const maxW = Math.max(...parts.map((p) => p.w), 1);
  const total = parts.reduce((a, p) => a + p.got, 0);
  return (
    <div className="st-wrap" data-testid="stacked-score">
      <ul className="st-rows">
        {parts.map((p, i) => (
          <li key={p.d} style={{ animationDelay: `${i * 0.06}s` }}>
            <span className="st-name">{SHORT[p.d]}</span>
            <span className="st-calc">{p.score === null ? 'no score' : `${p.score} × ${p.w} ÷ 5`}</span>
            <span className="st-track" style={{ width: `${(p.w / maxW) * 100}%` }}>
              <i style={{ width: on && p.w ? `${(p.got / p.w) * 100}%` : 0 }} />
            </span>
            <span className="st-got"><b>{p.got.toFixed(1)}</b> of {p.w}</span>
          </li>
        ))}
      </ul>
      <p className="st-sum">
        {parts.map((p, i) => <span key={p.d}>{i ? ' + ' : ''}{p.got.toFixed(1)}</span>)} = <strong>{total.toFixed(1)}</strong> out of 100
      </p>
      <p className="muted st-note">Each bar is as long as the dimension's weight; the filled part is what its score earned.</p>
    </div>
  );
}

export function Slots({ have, need, label }) {
  const n = Math.max(have, need);
  return (
    <div className="slots" aria-label={`${label}: ${have} of ${need}`}>
      {Array.from({ length: n }).map((_, i) => (
        <span key={i} className={`slot ${i < have ? 'full' : ''} ${i < need ? 'need' : 'extra'}`} />
      ))}
      <span className="slots-label">{have} / {need} {label}</span>
    </div>
  );
}

export function Pair({ a, b, aLabel, bLabel, unit = '' }) {
  const max = Math.max(a, b, 1);
  return (
    <div className="pair">
      <div className="pair-row"><span>{aLabel}</span><i style={{ width: `${(a / max) * 100}%` }} className={a > b ? 'over' : ''} /><b>{a}{unit}</b></div>
      <div className="pair-row"><span>{bLabel}</span><i style={{ width: `${(b / max) * 100}%` }} className="base" /><b>{b}{unit}</b></div>
    </div>
  );
}

export function Meter({ value, max = 1, mark, className = '' }) {
  return (
    <span className={`meter2 ${className}`} aria-hidden="true">
      <i style={{ width: `${Math.max(0, Math.min(1, value / max)) * 100}%` }} />
      {mark !== undefined && <b style={{ left: `${(mark / max) * 100}%` }} />}
    </span>
  );
}

const atTurn = (c, r, f) => {
  const a = f * 2 * Math.PI - Math.PI / 2;
  return [c + r * Math.cos(a), c + r * Math.sin(a)];
};

// An arc from fraction f0 to f1 of the full turn, starting at 12 o'clock
function arcPath(c, r, f0, f1) {
  if (f1 - f0 >= 0.9999) return `M${c} ${c - r} A${r} ${r} 0 1 1 ${c - 0.01} ${c - r}`;
  const [x0, y0] = atTurn(c, r, f0);
  const [x1, y1] = atTurn(c, r, f1);
  return `M${x0} ${y0} A${r} ${r} 0 ${f1 - f0 > 0.5 ? 1 : 0} 1 ${x1} ${y1}`;
}

// Ring split into exact arcs, one per part; thin dividers are drawn on top so
// no slice is shortened. Each arc draws in after the one before it.
export function Donut({ parts, size = 170, label }) {
  const total = parts.reduce((a, p) => a + p.value, 0);
  const c = size / 2;
  const r = size / 2 - 14;
  const shown = parts.filter((p) => p.value > 0);
  let at = 0;
  const arcs = shown.map((p) => {
    const f0 = at / total;
    at += p.value;
    return { ...p, f0, f1: at / total };
  });
  return (
    <figure className="donut">
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} role="img" aria-label={parts.map((p) => `${p.label}: ${p.value}`).join(', ')}>
        <circle cx={c} cy={c} r={r} className="d-track" />
        {total > 0 && arcs.map((a, i) => (
          <path key={a.label} d={arcPath(c, r, a.f0, a.f1)} pathLength={1} className={`d-arc ${a.cls || ''}`} style={{ animationDelay: `${0.1 + a.f0 * 0.7}s`, animationDuration: `${Math.max(0.2, (a.f1 - a.f0) * 0.8)}s` }}>
            <title>{`${a.label}: ${a.value} of ${total} (${Math.round(((a.f1 - a.f0) * 1000)) / 10}%)`}</title>
          </path>
        ))}
        {arcs.length > 1 && arcs.map((a) => {
          const [x0, y0] = atTurn(c, r - 9, a.f0);
          const [x1, y1] = atTurn(c, r + 9, a.f0);
          return <line key={`d${a.label}`} x1={x0} y1={y0} x2={x1} y2={y1} className="d-divider" />;
        })}
        <text x={c} y={c + 2} className="d-total"><CountUp value={total} /></text>
        <text x={c} y={c + 22} className="d-label">{label}</text>
      </svg>
      <figcaption className="d-legend">
        {parts.map((p) => (
          <span key={p.label} className={p.cls}><i />{p.label} <b>{p.value}</b></span>
        ))}
      </figcaption>
    </figure>
  );
}

// A share between 0 and 1 drawn as a closed ring.
export function Ring({ value, label, size = 112, good = true }) {
  const on = useMounted();
  const v = Math.max(0, Math.min(1, value || 0));
  const r = size / 2 - 10;
  return (
    <figure className={`ring ${good ? 'r-good' : 'r-bad'}`}>
      <svg viewBox={`0 0 ${size} ${size}`} width={size} height={size} aria-hidden="true">
        <circle cx={size / 2} cy={size / 2} r={r} className="d-track" />
        {v > 0 && <path d={arcPath(size / 2, r, 0, v)} pathLength={1} className="ring-arc" style={{ strokeDasharray: `${on ? 1 : 0} 1` }} />}
        <text x={size / 2} y={size / 2 + 6} className="ring-val"><CountUp value={v * 100} format={(x) => `${Math.round(x * 10) / 10}%`} /></text>
      </svg>
      <figcaption>{label}</figcaption>
    </figure>
  );
}

// Horizontal bars, longest value fills the track.
export function HBars({ rows, cls = '' }) {
  const max = Math.max(...rows.map((r) => r.value), 1e-9);
  return (
    <div className={`hbars ${cls}`}>
      {rows.map((r) => (
        <div key={r.label} className="hb-row">
          <span className="hb-label">{r.label}</span>
          <span className="hb-track"><i className={r.cls} style={{ width: `${(r.value / max) * 100}%` }} /></span>
          <span className="hb-val">{r.display ?? r.value}</span>
        </div>
      ))}
    </div>
  );
}

// Eases a number from its previous value to the new one. Shows the final
// value at once when the viewer prefers reduced motion.
export function useCountUp(value, ms = 900) {
  const target = typeof value === 'number' && Number.isFinite(value) ? value : null;
  const [shown, setShown] = useState(target === null || reducedMotion() ? target : 0);
  const prev = useRef(shown ?? 0);
  useEffect(() => {
    if (target === null || reducedMotion() || typeof requestAnimationFrame !== 'function') {
      setShown(target);
      prev.current = target ?? 0;
      return undefined;
    }
    const from = prev.current;
    let raf;
    let t0;
    const step = (t) => {
      if (t0 === undefined) t0 = t;
      const k = Math.min(1, (t - t0) / ms);
      const eased = 1 - (1 - k) ** 3;
      const v = from + (target - from) * eased;
      setShown(v);
      prev.current = v;
      if (k < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [target, ms]);
  return shown;
}

export function CountUp({ value, format = (v) => Math.round(v), fallback = '-' }) {
  const v = useCountUp(value);
  return <>{v === null ? fallback : format(v)}</>;
}

// A row of headline numbers that count up when they arrive.
export function StatStrip({ items }) {
  return (
    <div className="statstrip">
      {items.map((it) => (
        <div key={it.label} className={`stat2 ${it.tone || ''}`}>
          <span>{it.label}</span>
          <b data-testid={it.testid}><CountUp value={it.value} format={it.format} fallback={it.text ?? '-'} /></b>
        </div>
      ))}
    </div>
  );
}
