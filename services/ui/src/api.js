// Talks only to the API gateway (M1). The address comes from config.js at runtime.
const base = () => (window.__CONFIG__ && window.__CONFIG__.API_URL) || '';

let token = null;
try {
  token = sessionStorage.getItem('token');
} catch {
  token = null;
}

export function setToken(t) {
  token = t;
  try {
    if (t) sessionStorage.setItem('token', t);
    else sessionStorage.removeItem('token');
  } catch {
    // Storage can be unavailable (private mode); the token then lives only in memory.
  }
}

export const isLoggedIn = () => Boolean(token);

export class ApiError extends Error {
  constructor(status, detail) {
    super(typeof detail === 'string' ? detail : JSON.stringify(detail));
    this.status = status;
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  const res = await fetch(base() + path, {
    method,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, (data && data.detail) || res.statusText);
  return data;
}

// Server-sent events over fetch, because EventSource cannot send the Authorization header.
export async function streamRun(runId, onEvent, signal) {
  const res = await fetch(`${base()}/runs/${runId}/events`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!res.ok || !res.body) throw new ApiError(res.status, 'could not open the live stream');
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf('\n\n')) !== -1) {
      const chunk = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const line = chunk.split('\n').find((l) => l.startsWith('data: '));
      if (line) {
        const ev = JSON.parse(line.slice(6));
        onEvent(ev);
        if (ev.type === 'done') return;
      }
    }
  }
}
