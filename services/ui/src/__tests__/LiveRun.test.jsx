import { act, fireEvent, render, screen } from '@testing-library/react';
import LiveRun from '../components/LiveRun.jsx';

function fakeStream(events) {
  let push;
  const stream = (runId, onEvent) => {
    push = onEvent;
    events.forEach(onEvent);
    return new Promise(() => {});
  };
  return { stream, push: (ev) => act(() => push(ev)) };
}

beforeEach(() => {
  window.__CONFIG__ = { API_URL: 'http://api.test' };
  global.fetch = vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ status: 'ok' }) }));
});

test('shows the running agent, its tool calls and spend', () => {
  const { stream } = fakeStream([
    { type: 'step', agent: 'score' },
    { type: 'tool_call', agent: 'validators', tool: 'validators/validate' },
    { type: 'spend', cost_usd: 0.0123, tokens: 900, steps: 4 },
  ]);
  render(<LiveRun runId="run_1" stream={stream} />);
  expect(screen.getByTestId('current-agent')).toHaveTextContent('score');
  expect(screen.getAllByText('validators/validate').length).toBeGreaterThan(0);
  expect(screen.getByTestId('spend')).toHaveTextContent('$0.0123 spent, 900 tokens, 4 steps');
});

test('approval prompt waits and sends the decision', async () => {
  const { stream } = fakeStream([{ type: 'approval_needed', action: 'Deep search on all sources', cost_usd: 0.03, spent_usd: 0.02 }]);
  render(<LiveRun runId="run_1" stream={stream} />);
  expect(screen.getByRole('alertdialog')).toHaveTextContent('Deep search on all sources');
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Decline' })));
  const [url, opts] = global.fetch.mock.calls[0];
  expect(url).toBe('http://api.test/runs/run_1/approve');
  expect(JSON.parse(opts.body)).toEqual({ approve: false });
});

test('clarifying question is answered', async () => {
  const { stream } = fakeStream([{ type: 'question', questions: [{ id: 'customer', text: 'Who exactly will use it?' }] }]);
  render(<LiveRun runId="run_1" stream={stream} />);
  fireEvent.change(screen.getByLabelText('Who exactly will use it?'), { target: { value: 'A-level students' } });
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Send answer' })));
  expect(JSON.parse(global.fetch.mock.calls[0][1].body)).toEqual({ answers: { customer: 'A-level students' } });
});

test('calls onDone when the run finishes', () => {
  const onDone = vi.fn();
  const { stream } = fakeStream([{ type: 'done', status: 'done', result: { idea_id: 'idea_1' } }]);
  render(<LiveRun runId="run_1" stream={stream} onDone={onDone} />);
  expect(onDone).toHaveBeenCalledWith(expect.objectContaining({ status: 'done' }));
});
