// Remembers the run a page started, so leaving the page and coming back
// reconnects to it; the orchestrator replays the events that were missed.
// Only the run id is kept here. The idea and the result are read back from
// the server, so nothing typed by the user goes into browser storage.
const key = (page) => `active-run:${page}`;
const RUN_ID = /^run_\w{1,40}$/;

export function loadRun(page) {
  try {
    const id = sessionStorage.getItem(key(page));
    return id && RUN_ID.test(id) ? id : null;
  } catch {
    return null;
  }
}

export function saveRun(page, runId) {
  try {
    if (runId && RUN_ID.test(runId)) sessionStorage.setItem(key(page), runId);
    else sessionStorage.removeItem(key(page));
  } catch {
    // Storage can be unavailable (private mode); the run then lasts only while the page is open.
  }
}
