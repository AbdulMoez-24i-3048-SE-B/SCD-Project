import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import TraceView from './TraceView.jsx';

const OpenTrace = createContext(null);
const CLOSE_MS = 260;

// Lets any screen open a run's trace in a panel over the current page, so the
// user keeps their place (and their login, which lives in this tab only).
export function TraceProvider({ children }) {
  const [runId, setRunId] = useState(null);
  return (
    <OpenTrace.Provider value={setRunId}>
      {children}
      {runId && <Drawer runId={runId} onClosed={() => setRunId(null)} />}
    </OpenTrace.Provider>
  );
}

export function TraceLink({ runId, children = 'Open the trace', className = '' }) {
  const open = useContext(OpenTrace);
  if (!open) return <a href={`/runs/${runId}/trace`} className={className}>{children}</a>;
  return (
    <button type="button" className={`link ${className}`} onClick={() => open(runId)} aria-haspopup="dialog">
      {children}
    </button>
  );
}

// A tab opened with window.open gets a copy of this tab's session storage,
// which holds the login, so the trace page opens without asking to sign in.
function openInNewTab(path) {
  window.open(path, '_blank');
}

function Drawer({ runId, onClosed }) {
  const [closing, setClosing] = useState(false);
  const closeBtn = useRef(null);
  const before = useRef(typeof document === 'undefined' ? null : document.activeElement);

  const close = useCallback(() => {
    setClosing(true);
    setTimeout(onClosed, CLOSE_MS);
  }, [onClosed]);

  useEffect(() => {
    const was = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    closeBtn.current?.focus();
    const onKey = (e) => e.key === 'Escape' && close();
    window.addEventListener('keydown', onKey);
    const back = before.current;
    return () => {
      document.body.style.overflow = was;
      window.removeEventListener('keydown', onKey);
      back?.focus?.();
    };
  }, [close]);

  return (
    <div className={`drawer-layer${closing ? ' closing' : ''}`}>
      <button type="button" className="drawer-scrim" onClick={close} aria-label="Close the trace" tabIndex={-1} />
      <section className="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
        <header className="drawer-head">
          <div>
            <p className="eyebrow">Trace</p>
            <h2 id="drawer-title">Run <code>{runId}</code></h2>
          </div>
          <div className="row">
            <button type="button" className="secondary small-btn" onClick={() => openInNewTab(`/runs/${runId}/trace`)}>Open in a new tab</button>
            <button type="button" className="x-btn" ref={closeBtn} onClick={close} aria-label="Close the trace">
              <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" /></svg>
            </button>
          </div>
        </header>
        <div className="drawer-body">
          <TraceView runId={runId} embedded />
        </div>
      </section>
    </div>
  );
}
