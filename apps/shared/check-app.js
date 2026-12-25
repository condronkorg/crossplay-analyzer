// Used by the app checks in CI: proves that storage, the engine and secure sign-in work inside the phone's web view.
// It never waits forever, and it names the step that failed.
const report = { origin: location.origin, secure: window.isSecureContext, steps: {} };
async function step(name, seconds, run) {
  const started = performance.now();
  let timer;
  try {
    const value = await Promise.race([run(), new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('no answer')), seconds * 1000); })]);
    report.steps[name] = { ms: Math.round(performance.now() - started), value };
  } catch (error) { throw new Error(name + ': ' + (error?.message || error) + ' after ' + JSON.stringify(report)); }
  finally { clearTimeout(timer); }
}
// Runs a few lines in a worker beside the page, the way the engine starts.
const inWorker = body => new Promise((resolve, reject) => {
  const base = JSON.stringify(new URL('./', location.href).href);
  const worker = new Worker(URL.createObjectURL(new Blob([`const base = ${base}; (async () => { ${body} })().then(postMessage, error => postMessage('failed: ' + error));`])));
  worker.onmessage = ({ data }) => { worker.terminate(); if (/^failed/.test(data)) reject(new Error(data)); else resolve(data); };
  worker.onerror = event => reject(new Error(event.message || 'the worker did not load'));
});
await step('native bridge', 20, async () => {
  while (!/Sign in to NYT/.test(document.getElementById('connectionState')?.textContent)) await new Promise(done => setTimeout(done, 100));
});
await step('secure hash', 5, async () => { await crypto.subtle.digest('SHA-256', new Uint8Array(8)); });
await step('storage', 10, () => new Promise((resolve, reject) => {
  const open = indexedDB.open('check', 1);
  open.onsuccess = () => resolve();
  open.onerror = () => reject(open.error);
}));
await step('worker files', 20, () => inWorker("const r = await fetch(base + 'quackle.wasm'); return r.status + ' ' + r.headers.get('Content-Type') + ' ' + (await r.arrayBuffer()).byteLength;"));
await step('worker scripts', 20, () => inWorker("importScripts(base + 'bag-emptying-analysis.js'); return typeof CrossplayBagEmptying;"));
await step('engine', 90, async () => {
  const pool = QuackleWorkerPool.forBrowser();
  const board = JSON.stringify(Array(15).fill('.'.repeat(15)));
  const { moves } = await pool.run('kibitz', { gridJson: board, rack: 'RETINAS', playerScore: 0, opponentScore: 0, numMoves: 1 });
  return pool.maxSize + ' engines, ' + moves[0].tiles + ' ' + moves[0].score;
});
report.passed = true;
return JSON.stringify(report);
