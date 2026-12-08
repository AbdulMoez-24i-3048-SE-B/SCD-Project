import { useEffect, useRef, useState } from 'react';
import { reducedMotion } from './viz.jsx';

// Steps through `count` items every `ms`, looping. Picking an item holds it;
// a click outside the section lets the walkthrough carry on.
export function useAutoPlay(count, ms) {
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(() => !reducedMotion());
  const [held, setHeld] = useState(false);

  useEffect(() => {
    if (!playing || count < 2) return undefined;
    const t = setTimeout(() => setIdx((i) => (i + 1) % count), ms);
    return () => clearTimeout(t);
  }, [playing, idx, count, ms]);

  return {
    idx,
    playing,
    held,
    pick(i) {
      setPlaying(false);
      setHeld(true);
      setIdx(Math.max(0, Math.min(count - 1, i)));
    },
    release() {
      if (!held) return;
      setHeld(false);
      setPlaying(!reducedMotion());
    },
    toggle() {
      setHeld(false);
      setPlaying((p) => !p);
    },
    restart() {
      setIdx(0);
      setHeld(false);
      setPlaying(!reducedMotion());
    },
  };
}

export function useClickOutside(ref, onOutside) {
  const cb = useRef(onOutside);
  cb.current = onOutside;
  useEffect(() => {
    const handle = (e) => {
      if (ref.current && !ref.current.contains(e.target)) cb.current();
    };
    document.addEventListener('pointerdown', handle);
    return () => document.removeEventListener('pointerdown', handle);
  }, [ref]);
}

// Fills over `ms` while the walkthrough plays; keyed by the step so it restarts.
export function TimerBar({ ms, running }) {
  return (
    <span className={`timer-bar${running ? '' : ' paused'}`} aria-hidden="true">
      <i style={{ animationDuration: `${ms}ms` }} />
    </span>
  );
}

// The step being walked through, in plain words, with its timer.
export function StepPanel({ step, index, total, ms, ap }) {
  return (
    <aside className="journey-text" aria-live="polite">
      <div key={step.n} className="jt">
        <p className="eyebrow">Step {index + 1} of {total}, modules {step.mods}</p>
        <h3>{step.title}</h3>
        <p>{step.long}</p>
      </div>
      <TimerBar key={`t${index}`} ms={ms} running={ap.playing} />
      <p className="muted small jt-hint">{ap.held ? 'Held on this step. Click outside to carry on.' : 'Select a step to hold it.'}</p>
    </aside>
  );
}
