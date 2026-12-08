import { useParams } from 'react-router-dom';
import TraceView from '../components/TraceView.jsx';

export default function Trace() {
  const { runId } = useParams();
  return (
    <main className="wide">
      <header className="page-head">
        <p className="eyebrow">AgenticOps: trace</p>
        <h1>Run {runId}</h1>
        <p className="muted">Every agent step, tool call and model call of this run writes a trace record under one run id (Guide section 2.3).</p>
      </header>
      <TraceView runId={runId} />
    </main>
  );
}
