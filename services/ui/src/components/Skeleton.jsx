// Placeholders shaped like the content they stand in for, so the page does
// not jump when the data arrives.
export function SkLines({ widths = [90, 70, 80] }) {
  return widths.map((w, i) => <div key={i} className="sk-line" style={{ width: `${w}%` }} />);
}

export function SkCard({ height = 180, lines, className = '', label }) {
  return (
    <div className={`card sk-card ${className}`} style={{ minHeight: height }} aria-label={label}>
      {lines ? <SkLines widths={lines} /> : <div className="sk-block" style={{ height: height - 48 }} />}
    </div>
  );
}

export function SkStrip({ n = 5 }) {
  return <div className="statstrip">{Array.from({ length: n }).map((_, i) => <div key={i} className="stat2 sk-block" style={{ height: 66 }} />)}</div>;
}

export function SkTable({ rows = 6 }) {
  return (
    <div className="card sk-card">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="sk-row"><div className="sk-block sk-box" /><div className="sk-line" style={{ width: `${55 + ((i * 17) % 35)}%` }} /><div className="sk-line" style={{ width: 70 }} /></div>
      ))}
    </div>
  );
}

export function SkVerdict() {
  return (
    <div className="card sk-verdict" aria-label="Loading idea">
      <div className="sk-hero">
        <div><div className="sk-block" style={{ height: 70, width: 200, borderRadius: 14 }} /><SkLines widths={[60, 80, 50]} /></div>
        <div className="sk-block sk-round" />
      </div>
      <div className="sk-body">
        <div>{Array.from({ length: 8 }).map((_, i) => <div key={i} className="sk-block" style={{ height: 38, width: `${i % 2 ? 46 : 52}%`, margin: '0 0 14px' }} />)}</div>
        <div className="sk-block" style={{ height: 380 }} />
      </div>
    </div>
  );
}
