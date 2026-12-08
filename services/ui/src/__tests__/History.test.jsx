import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import History from '../pages/History.jsx';

const IDEAS = [
  { idea_id: 'idea_go', title: 'Go idea', source: 'own', versions: 1, latest_verdict: 'GO', latest_score: 75 },
  { idea_id: 'idea_ie1', title: 'Thin idea one', source: 'own', versions: 1, latest_verdict: 'INSUFFICIENT_EVIDENCE', latest_score: null },
  { idea_id: 'idea_ie2', title: 'Thin idea two', source: 'own', versions: 2, latest_verdict: 'INSUFFICIENT_EVIDENCE', latest_score: null },
  { idea_id: 'idea_pv', title: 'Pivot idea', source: 'generated', versions: 1, latest_verdict: 'PIVOT', latest_score: 62 },
];

let calls;

beforeEach(() => {
  window.__CONFIG__ = { API_URL: 'http://api.test' };
  calls = [];
  global.fetch = vi.fn(async (url, opts = {}) => {
    calls.push({ url, method: opts.method || 'GET', body: opts.body ? JSON.parse(opts.body) : null });
    const data = url.endsWith('/ideas/delete') ? { deleted: JSON.parse(opts.body).idea_ids.length } : IDEAS;
    return { ok: true, status: 200, json: async () => data };
  });
});

async function renderHistory() {
  render(<MemoryRouter><History /></MemoryRouter>);
  await screen.findByText('Go idea');
}

const titles = () => screen.getAllByRole('link').map((a) => a.textContent);

test('filter hides insufficient evidence and shows one verdict only', async () => {
  await renderHistory();
  fireEvent.change(screen.getByLabelText('Filter by verdict'), { target: { value: 'hide_insufficient' } });
  expect(titles()).toEqual(['Go idea', 'Pivot idea']);
  fireEvent.change(screen.getByLabelText('Filter by verdict'), { target: { value: 'INSUFFICIENT_EVIDENCE' } });
  expect(titles()).toEqual(['Thin idea one', 'Thin idea two']);
});

test('select all insufficient evidence, confirm, and delete them', async () => {
  await renderHistory();
  fireEvent.click(screen.getByRole('button', { name: /Select all insufficient evidence \(2\)/ }));
  expect(screen.getByTestId('picked')).toHaveTextContent('2 selected');
  fireEvent.click(screen.getByRole('button', { name: 'Delete selected' }));
  expect(calls.some((c) => c.method === 'POST')).toBe(false);
  fireEvent.click(screen.getByRole('button', { name: 'Yes, delete 2' }));
  await waitFor(() => expect(titles()).toEqual(['Go idea', 'Pivot idea']));
  const del = calls.find((c) => c.url.endsWith('/ideas/delete'));
  expect(del.method).toBe('POST');
  expect(del.body.idea_ids.sort()).toEqual(['idea_ie1', 'idea_ie2']);
  expect(screen.getByTestId('picked')).toHaveTextContent('0 selected');
});

test('select all shown follows the filter, and cancel keeps the ideas', async () => {
  await renderHistory();
  fireEvent.change(screen.getByLabelText('Filter by verdict'), { target: { value: 'hide_insufficient' } });
  fireEvent.click(screen.getByLabelText('select all shown'));
  expect(screen.getByTestId('picked')).toHaveTextContent('2 selected');
  fireEvent.click(screen.getByRole('button', { name: 'Delete selected' }));
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  expect(calls.some((c) => c.url.endsWith('/ideas/delete'))).toBe(false);
  expect(titles()).toEqual(['Go idea', 'Pivot idea']);
});

test('compare still needs exactly two selected ideas', async () => {
  await renderHistory();
  const compare = screen.getByRole('button', { name: 'Compare the two selected ideas' });
  const rows = screen.getAllByRole('row');
  fireEvent.click(within(rows[1]).getByRole('checkbox'));
  expect(compare).toBeDisabled();
  fireEvent.click(within(rows[4]).getByRole('checkbox'));
  expect(compare).toBeEnabled();
  fireEvent.click(within(rows[2]).getByRole('checkbox'));
  expect(compare).toBeDisabled();
});
