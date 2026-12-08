// Remembers the run a page started, so leaving the page and coming back
// reconnects to it; the orchestrator replays the events that were missed.
const key = (page) => `active-run:${page}`;

export function loadRun(page) {
  try {
    return JSON.parse(sessionStorage.getItem(key(page)) || 'null');
  } catch {
    return null;
  }
}

export function saveRun(page, value) {
  try {
    if (value) sessionStorage.setItem(key(page), JSON.stringify(value));
    else sessionStorage.removeItem(key(page));
  } catch {
    // Storage can be unavailable (private mode); the run then lasts only while the page is open.
  }
}
