import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Home from '../pages/Home.jsx';
import Validate from '../pages/Validate.jsx';
import Discover from '../pages/Discover.jsx';
import Ops from '../pages/Ops.jsx';
import Knowledge, { looksForeign } from '../pages/Knowledge.jsx';
import Schematic from '../components/Schematic.jsx';
import Select from '../components/Select.jsx';
import { SAMPLES } from '../demoCards.js';
import { loadRun, saveRun } from '../activeRun.js';

const key = (slot, name, active, extra = {}) => ({ slot, name, active, limited: false, tokens_used: 1200, calls: 3, limits: {}, ...extra });

const KEYS = {
  groups: [
    { group: 'llm', label: 'Language model', model: 'llama-3.3-70b', keys: [key(1, 'Key 1', true), key(2, 'Key 2', false)] },
    { group: 'github', label: 'GitHub', keys: [key(1, 'gh main', true), key(2, 'gh spare', false)] },
  ],
};

let DATA;
let calls;

beforeEach(() => {
  window.__CONFIG__ = { API_URL: 'http://api.test' };
  calls = [];
  DATA = {
    '/ops/metrics': { runs: 1, verdicts: 1, verdict_distribution: {}, latency_ms_by_agent: {} },
    '/ops/keys': KEYS,
    '/ops/keys/models': { models: ['llama-3.3-70b', 'llama-3.1-8b'], source: 'provider' },
    '/ops/keys/active': { groups: [{ ...KEYS.groups[0], keys: [key(1, 'Key 1', false), key(2, 'Key 2', true)] }, KEYS.groups[1]] },
    '/ops/keys/model': { groups: [{ ...KEYS.groups[0], model: 'llama-3.1-8b' }, KEYS.groups[1]] },
    '/kb/stats': { cards: 3, cards_by_source: {}, freshness: {}, coverage: { tags: {}, thin_tags: [] } },
    '/kb/niches': [],
    '/kb/search': { items: [{ evidence_id: 'c1#c0', card_id: 'c1', quote: 'Это приложение не работает на моём телефоне вообще', source: 'hackernews', url: 'https://x.test', name: 'Отзыв', kind: 'complaint', score: 1 }] },
    '/kb/translate': { language: 'Russian', translation: 'This app does not work on my phone at all' },
  };
  global.fetch = vi.fn(async (url, opts = {}) => {
    const path = url.replace('http://api.test', '');
    calls.push({ path, method: opts.method || 'GET', body: opts.body ? JSON.parse(opts.body) : null });
    return { ok: true, status: 200, json: async () => DATA[path] };
  });
  sessionStorage.clear();
});

test('switching the language model key posts the slot and never sends a key', async () => {
  render(<Ops />);
  const second = await screen.findByRole('radio', { name: /Key 2/ });
  fireEvent.click(second);
  await waitFor(() => expect(screen.getByRole('radio', { name: /Key 2/ })).toHaveAttribute('aria-checked', 'true'));
  const post = calls.find((c) => c.path === '/ops/keys/active');
  expect(post.body).toEqual({ group: 'llm', slot: 2 });
});

test('the other providers switch keys from their own row', async () => {
  render(<Ops />);
  fireEvent.click(await screen.findByRole('radio', { name: /gh spare/ }));
  await waitFor(() => expect(calls.some((c) => c.path === '/ops/keys/active')).toBe(true));
  expect(calls.find((c) => c.path === '/ops/keys/active').body).toEqual({ group: 'github', slot: 2 });
});

test('picking a model posts it', async () => {
  render(<Ops />);
  const select = await screen.findByLabelText('Model');
  await waitFor(() => expect(select).not.toBeDisabled());
  fireEvent.change(select, { target: { value: 'llama-3.1-8b' } });
  await waitFor(() => expect(calls.some((c) => c.path === '/ops/keys/model')).toBe(true));
  expect(calls.find((c) => c.path === '/ops/keys/model').body).toEqual({ model: 'llama-3.1-8b' });
});

test('foreign text is told apart from English', () => {
  expect(looksForeign('Это приложение не работает на моём телефоне')).toBe(true);
  expect(looksForeign('Esta aplicación no funciona en mi teléfono nunca jamás desde ayer')).toBe(true);
  expect(looksForeign('This app does not work on my phone and it is a pain for the team')).toBe(false);
  expect(looksForeign('short')).toBe(false);
});

test('a foreign search result can be translated and switched back', async () => {
  render(<Knowledge />);
  await screen.findByTestId('kb-cards');
  fireEvent.change(screen.getByLabelText('Search query'), { target: { value: 'illegal' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
  expect(await screen.findByText('not English')).toBeInTheDocument();
  fireEvent.click(screen.getAllByRole('button', { name: 'Translate to English' })[0]);
  expect(await screen.findAllByText('This app does not work on my phone at all')).not.toHaveLength(0);
  expect(screen.getAllByText('Translated from Russian.').length).toBeGreaterThan(0);
  fireEvent.click(screen.getAllByRole('button', { name: 'Show the original' })[0]);
  expect(screen.getAllByText('Original text.').length).toBeGreaterThan(0);
});

test('the home page walks the stages and switches the sample verdict', () => {
  vi.useFakeTimers();
  try {
    render(<MemoryRouter><Home /></MemoryRouter>);
    expect(screen.getByText('Press Play')).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole('button', { name: 'Play' })[0]);
    act(() => { vi.advanceTimersByTime(100); });
    expect(screen.getByText('You describe an idea')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Stage 3: The orchestrator starts the Validate workflow' }));
    expect(screen.getByText('Stage 3 of 10')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: 'PIVOT' }));
    expect(screen.getByRole('tab', { name: 'PIVOT' })).toHaveAttribute('aria-selected', 'true');
  } finally {
    vi.useRealTimers();
  }
});

test('the verdict flow shows the deep search lane and whether it ran', () => {
  const thin = SAMPLES.find((s) => s.key === 'thin').card;
  const go = SAMPLES.find((s) => s.key === 'go').card;
  const { unmount } = render(<Schematic card={thin} selected={null} onSelect={() => {}} />);
  expect(screen.getByTestId('node-deep')).toHaveTextContent('ran once');
  unmount();
  render(<Schematic card={go} selected={null} onSelect={() => {}} />);
  expect(screen.getByTestId('node-deep')).toHaveTextContent('not needed');
});

test('the select chevron turns while the list is open', () => {
  const onChange = vi.fn();
  const { container } = render(<Select aria-label="pick" value="a" onChange={onChange}><option value="a">a</option><option value="b">b</option></Select>);
  const wrap = container.querySelector('.select-wrap');
  fireEvent.pointerDown(screen.getByLabelText('pick'));
  expect(wrap).toHaveClass('open');
  fireEvent.change(screen.getByLabelText('pick'), { target: { value: 'b' } });
  expect(wrap).not.toHaveClass('open');
  expect(onChange).toHaveBeenCalled();
});

test('only a well-formed run id is remembered, per page, and cleared when done', () => {
  expect(loadRun('validate')).toBeNull();
  saveRun('validate', 'run_ab12cd34ef');
  expect(loadRun('validate')).toBe('run_ab12cd34ef');
  expect(loadRun('discover')).toBeNull();
  saveRun('validate', null);
  expect(loadRun('validate')).toBeNull();
  sessionStorage.setItem('active-run:validate', '<img src=x>');
  expect(loadRun('validate')).toBeNull();
});

test('coming back to Validate shows the idea from the run record', async () => {
  saveRun('validate', 'run_ab12cd34ef');
  DATA['/runs/run_ab12cd34ef'] = { run_id: 'run_ab12cd34ef', status: 'queued', request: { title: 'Cost dashboard', text: 'Teams cannot see agent costs.' } };
  render(<MemoryRouter><Validate /></MemoryRouter>);
  expect(await screen.findByText('Cost dashboard')).toBeInTheDocument();
  expect(screen.getByText('Teams cannot see agent costs.')).toBeInTheDocument();
});

test('coming back to Discover after it finished shows the last results', async () => {
  saveRun('discover', 'run_ab12cd34ef');
  DATA['/runs/run_ab12cd34ef'] = { run_id: 'run_ab12cd34ef', status: 'done', request: { niche: 'devtools' }, result: { result: { ideas: [], dropped: [], niches: [] } } };
  render(<MemoryRouter><Discover /></MemoryRouter>);
  await waitFor(() => expect(calls.some((c) => c.path === '/runs/run_ab12cd34ef')).toBe(true));
  expect(await screen.findByDisplayValue('devtools')).toBeInTheDocument();
});
