import { createContext, useContext, useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import TraceView from './TraceView.jsx';

const OpenTrace = createContext(null);

// Lets any screen open a run's trace in a panel over the current page, so the
// user keeps their place (and their login, which lives in this tab only).
export function TraceProvider({ children }) {
  const [runId, setRunId] = useState(null);
  return (
    <OpenTrace.Provider value={setRunId}>
      {children}
      {runId && <Drawer runId={runId} onClose={() => setRunId(null)} />}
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

function Drawer({ runId, onClose }) {
  const close = useRef(null);
  const before = useRef(typeof document !== 'undefined' ? document.activeElement : null);

  useEffect(() => {
    const was = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    close.current && close.current.focus();
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    const back = before.current;
    return () => {
      document.body.style.overflow = was;
      window.removeEventListener('keydown', onKey);
      back && back.focus && back.focus();
    };
  }, [onClose]);

  return (
    <div className="drawer-layer">
      <button type="button" className="drawer-scrim" onClick={onClose} aria-label="Close the trace" tabIndex={-1} />
      <section className="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
        <header className="drawer-head">
          <div>
            <p className="eyebrow">Trace</p>
            <h2 id="drawer-title">Run <code>{runId}</code></h2>
          </div>
          <div className="row">
            <Link to={`/runs/${runId}/trace`} className="small-link" onClick={onClose}>Open as a page</Link>
            <button type="button" className="ghost icon-btn" ref={close} onClick={onClose} aria-label="Close the trace">
              <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
            </button>
          </div>
        </header>
        <div className="drawer-body">
          <TraceView runId={runId} />
        </div>
      </section>
    </div>
  );
}
