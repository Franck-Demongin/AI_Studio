async function readJson(response) {
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {
      /* ignore */
    }
    throw new Error(`${response.status} ${detail}`);
  }
  return response.json();
}

export function getJson(url) {
  return fetch(url).then(readJson);
}

export function postJson(url, body) {
  return fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  }).then(readJson);
}

export function openRunStream(testId, runName, onMessage, onDone) {
  const url = `/api/runs/${encodeURIComponent(testId)}/${encodeURIComponent(runName)}/events`;
  const source = new EventSource(url);
  source.onmessage = (event) => {
    try {
      onMessage(JSON.parse(event.data));
    } catch {
      /* ignore */
    }
  };
  source.addEventListener('done', () => {
    source.close();
    onDone?.();
  });
  source.onerror = () => {
    source.close();
    onDone?.();
  };
  return () => source.close();
}
