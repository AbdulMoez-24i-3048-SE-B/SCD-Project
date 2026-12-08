import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import Trace from '../pages/Trace.jsx';
import Ops from '../pages/Ops.jsx';
import Knowledge from '../pages/Knowledge.jsx';
import WorkflowSteps from '../components/WorkflowSteps.jsx';
import TraceView from '../components/TraceView.jsx';

const rec = (step_id, agent, kind, extra = {}) => ({
  run_id: 'run_1', step_id, agent, kind, tool: null, model: null, input: `in ${step_id}`, output: `out ${step_id}`,
  tokens_in: 0, tokens_out: 0, cost_usd: 0, latency_ms: 0, retries: 0, cache_hit: false, error: null,
  ts: `2026-12-08T09:12:${String(10 + step_id).padStart(2, '0')}`, ...extra,
});

const DATA = {
  '/runs/run_1/trace': {
    run_id: 'run_1',
    summary: { steps: 3, cost_usd: 0.001, tokens: 300, errors: 1, by_agent: { kb: { steps: 1, cost_usd: 0, latency_ms: 900, tokens: 0 } } },
    records: [
      rec(1, 'orchestrator', 'decision'),
      rec(2, 'kb', 'tool_call', { tool: 'search_kb', latency_ms: 900 }),
      rec(3, 'demand_pain_scorer', 'llm_call', { error: 'score was null' }),
    ],
  },
  '/runs/run_1': { run_id: 'run_1', status: 'done' },
  '/ops/metrics': {
    runs: 41, verdicts: 23, cost_per_verdict_usd: 0.002, latency_ms_by_agent: { kb: 4000 }, cache_hit_rate_tools: 0.3,
    cache_hit_rate_verdicts: 0.1, fallbacks: 0, approvals: 1, approvals_declined: 0, blocked_injections: 2,
    verdict_distribution: { GO: 3, PIVOT: 9, 'NO-GO': 5, INSUFFICIENT_EVIDENCE: 6 },
  },
  '/ops/drift': null,
  '/ops/registry': { rubric_set: 'r1', rubrics: {}, prompts: {} },
  '/ops/evals': {
    finetune: [{ model: 'base', n: 10, mae: 3, within_1: 0.2, valid_json: 0.9, real_ids: 0.8, latency_ms: 8000, cost_per_score_usd: 0 }],
    retrieval_baseline: { recall_at_5: 0.76, mrr: 0.78, tolerance: 0.02, note: '' },
  },
  '/kb/stats': { cards: 1825, cards_by_source: { github: 566, hackernews: 625 }, freshness: {}, coverage: { tags: { ai: 10, edtech: 2 }, thin_tags: ['edtech'] } },
  '/kb/search': { items: [{ evidence_id: 'card_a#c0', card_id: 'card_a', quote: 'We cannot see what each agent costs.', source: 'hackernews', url: 'https://news.ycombinator.com/item?id=1', name: 'Ask HN: agent costs', kind: 'complaint', score: 4.2 }] },
  '/kb/niches': [{ id: 'n1', name: 'AI coding agents', size: 212, trend_slope: 0.3, trend: 'rising', keywords: ['agent'], gaps: [{ text: 'no cost view' }], monthly: {} }],
};

beforeEach(() => {
  window.__CONFIG__ = { API_URL: 'http://api.test' };
  global.fetch = vi.fn(async (url) => {
    const path = url.replace('http://api.test', '');
    return { ok: true, status: 200, json: async () => DATA[path] };
  });
});

test('trace shows a waterfall and opens a record on select', async () => {
  render(
    <MemoryRouter initialEntries={['/runs/run_1/trace']}>
      <Routes><Route path="/runs/:runId/trace" element={<Trace />} /></Routes>
    </MemoryRouter>,
  );
  await screen.findByTestId('waterfall');
  fireEvent.click(screen.getByRole('button', { name: /Step 3, demand_pain_scorer, llm call, 0 ms, error/ }));
  expect(screen.getByTestId('trace-detail')).toHaveTextContent('error: score was null');
  expect(screen.getByTestId('trace-detail')).toHaveTextContent('in 3');
  fireEvent.click(screen.getByRole('button', { name: 'Tool calls' }));
  expect(screen.queryByRole('button', { name: /Step 1,/ })).not.toBeInTheDocument();
});

test('AgentOps draws the verdict split, cache rings and evaluation bars', async () => {
  render(<Ops />);
  expect(await screen.findByTestId('ops-runs')).toHaveTextContent('41');
  expect(screen.getByRole('img', { name: 'GO: 3, PIVOT: 9, NO-GO: 5, INSUFFICIENT EVIDENCE: 6' })).toBeInTheDocument();
  expect(screen.getByRole('region', { name: 'cache' })).toHaveTextContent('30%');
  expect(screen.getByTestId('finetune-table')).toHaveTextContent('3.00');
  fireEvent.click(screen.getByRole('tab', { name: 'Valid JSON' }));
  expect(screen.getByTestId('finetune-table')).toHaveTextContent('90%');
  expect(screen.getByText('Recall at 5')).toBeInTheDocument();
});

test('knowledge base niche bubbles open their gaps', async () => {
  render(<Knowledge />);
  expect(await screen.findByTestId('kb-cards')).toHaveTextContent('1825');
  fireEvent.click(await screen.findByRole('button', { name: 'AI coding agents, 212 cards, rising' }));
  expect(screen.getByTestId('niche-detail')).toHaveTextContent('no cost view');
});

test('pipeline marks finished, running and later steps and shows the debate round', () => {
  render(<WorkflowSteps kind="discover" seen={['niches', 'ideate', 'gaps', 'skeptic', 'critic', 'ideate']} current="ideate" rounds={2} />);
  expect(screen.getByTestId('wf-2')).toHaveAttribute('aria-label', 'Step 2, Niches, done');
  expect(screen.getByTestId('wf-3')).toHaveAttribute('aria-label', 'Step 3, Ideator, active');
  expect(screen.getByTestId('wf-5')).toHaveAttribute('aria-label', 'Step 5, Skeptic, todo');
  expect(screen.getByTestId('debate-rounds')).toHaveTextContent('debate round 2 of up to 3');
});

test('knowledge base search shows the result count on the search path and the quote beside the list', async () => {
  render(<Knowledge />);
  await screen.findByTestId('kb-cards');
  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'agent cost' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByText('1 evidence id')).toBeInTheDocument();
  expect(screen.getByText('We cannot see what each agent costs.')).toBeInTheDocument();
  expect(screen.getByText('card_a#c0')).toBeInTheDocument();
});

test('the AI answers tab lists what each model said, errors included', async () => {
  DATA['/runs/run_1/trace'].records.push(rec(4, 'market_scorer', 'llm_call', { output: '{"score":3,"confidence":0.7,"evidence_ids":["c1#c0"],"reason":"steady demand"}' }));
  render(<MemoryRouter><TraceView runId="run_1" embedded /></MemoryRouter>);
  fireEvent.click(await screen.findByRole('tab', { name: 'AI answers (2)' }));
  expect(await screen.findByText(/steady demand/)).toBeInTheDocument();
  expect(screen.getAllByText(/score was null/).length).toBeGreaterThan(0);
  DATA['/runs/run_1/trace'].records.pop();
});
