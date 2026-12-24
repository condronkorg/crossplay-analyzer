// Used by the app checks in CI: proves that storage, the engine and secure sign-in work inside the phone's web view.
const until = async test => { for (let i = 0; i < 600 && !test(); i++) await new Promise(done => setTimeout(done, 100)); if (!test()) throw new Error('Timed out: ' + test); };
await until(() => document.readyState === 'complete' && window.CrosscheckBridge && window.CrossplaySkins);
await until(() => /Sign in to NYT/.test(document.getElementById('connectionState').textContent));
await crypto.subtle.digest('SHA-256', new Uint8Array(8));
await new Promise((resolve, reject) => { const open = indexedDB.open('check', 1); open.onsuccess = resolve; open.onerror = () => reject(open.error); });
const pool = QuackleWorkerPool.forBrowser();
const started = performance.now();
const result = await pool.run('kibitz', { gridJson: JSON.stringify(Array(15).fill('.'.repeat(15))), rack: 'RETINAS', playerScore: 0, opponentScore: 0, numMoves: 5 });
return JSON.stringify({ origin: location.origin, engines: pool.maxSize, firstMoveMs: Math.round(performance.now() - started), result }).slice(0, 700);
