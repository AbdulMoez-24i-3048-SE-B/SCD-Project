import { api, setToken, streamRun } from '../api.js';

beforeEach(() => {
  window.__CONFIG__ = { API_URL: 'http://runtime.example' };
});

test('uses the runtime API address and sends the token', async () => {
  global.fetch = vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ ok: 1 }) }));
  setToken('abc');
  await api('/profile');
  const [url, opts] = global.fetch.mock.calls[0];
  expect(url).toBe('http://runtime.example/profile');
  expect(opts.headers.Authorization).toBe('Bearer abc');
});

test('throws with the server detail on errors', async () => {
  global.fetch = vi.fn(async () => ({ ok: false, status: 422, statusText: 'x', json: async () => ({ detail: 'bad input' }) }));
  await expect(api('/validate', { method: 'POST', body: {} })).rejects.toThrow('bad input');
});

test('parses server-sent events until done', async () => {
  const text = 'event: step\ndata: {"type":"step","agent":"intake"}\n\n: keep-alive\n\nevent: done\ndata: {"type":"done","status":"done"}\n\n';
  const bytes = new TextEncoder().encode(text);
  let sent = false;
  global.fetch = vi.fn(async () => ({
    ok: true,
    body: { getReader: () => ({ read: async () => (sent ? { done: true } : ((sent = true), { value: bytes, done: false })) }) },
  }));
  const seen = [];
  await streamRun('run_1', (ev) => seen.push(ev.type));
  expect(seen).toEqual(['step', 'done']);
});
