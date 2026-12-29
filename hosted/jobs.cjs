const {spawn} = require('node:child_process');
const {join} = require('node:path');

const generationPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

function configOrigin(value) {
  if (!value) return null;
  const url = new URL(value);
  const local = ['127.0.0.1', '[::1]', 'localhost'].includes(url.hostname);
  if (!(url.protocol === 'https:' || (local && url.protocol === 'http:')) ||
      url.username || url.password || url.pathname !== '/' || url.search || url.hash) {
    throw Error('Set CROSSCHECK_CALLBACK_ORIGIN to a trusted HTTPS origin.');
  }
  return url.origin;
}

function createJobQueue({callbackOrigin, localEngine, token, workers, engine}) {
  const origin = configOrigin(callbackOrigin);
  const pending = new Map();
  let running = null;
  let child = null;
  let closed = false;

  function read(input) {
    const {review, generation, callbackUrl, callbackToken, profile, sequence = 0} = input;
    if (!review || review.status !== 'completed' || !Array.isArray(review.turns) ||
        typeof review.id !== 'string' || typeof generation !== 'string' || !generationPattern.test(generation) ||
        ![1, 2, 3].includes(profile) || !Number.isSafeInteger(sequence) || sequence < 0 ||
        typeof callbackToken !== 'string' || !callbackToken || callbackToken.length > 1024) return null;
    if (callbackUrl !== origin + '/api/crossplay/internal/analysis/' + generation) return null;
    return {review, generation, callbackUrl, callbackToken, profile, sequence};
  }

  function startNext() {
    if (closed || running || !pending.size) return;
    const job = pending.values().next().value;
    pending.delete(job.generation);
    running = job;
    child = spawn(process.env.CROSSCHECK_ENGINE_PYTHON || 'python3', [join(__dirname, 'run_review.py')], {
      stdio: ['pipe', 'ignore', 'inherit'],
    });
    child.on('error', () => console.error('Could not start the hosted review runner.'));
    child.once('close', () => {
      child = null;
      running = null;
      startNext();
    });
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify({...job, localEngine: localEngine(), token, workers, engine}));
  }

  return {
    submit(input) {
      if (!origin || closed) return {status: 503, body: {error: 'Hosted reviews are unavailable.'}};
      const job = read(input);
      if (!job) return {status: 400, body: {error: 'Invalid completed review, generation, profile or callback.'}};
      const {generation} = job;
      if (running?.generation !== generation && !pending.has(generation)) {
        if (pending.size >= 8) return {status: 503, body: {error: 'Hosted review queue is full.'}};
        pending.set(generation, job);
        startNext();
      }
      return {status: 202, body: {generation, accepted: true}};
    },
    close() {
      closed = true;
      pending.clear();
      if (child) child.kill('SIGTERM');
    },
  };
}

module.exports = {createJobQueue};
