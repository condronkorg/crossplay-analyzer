const {timingSafeEqual} = require('node:crypto');
const {createServer} = require('node:http');
const {availableParallelism} = require('node:os');
const {join} = require('node:path');
const {Worker} = require('node:worker_threads');
const QuackleWorkerPool = require('../quackle-pool.js');
const {engineFingerprint} = require('./assets.cjs');
const {createJobQueue} = require('./jobs.cjs');

const operations = new Set([
  'init', 'kibitz', 'planBagEmptying', 'planReviewSimulation',
  'simulateCandidateBatch', 'simulateReviewBatch', 'finishShortReview', 'simulateReview', 'simulateDraw',
  'simulateDrawBatch', 'simulateOpening', 'evaluateKnownStateBatch',
  'evaluatePolicyStateBatch', 'simulateKnownCandidateBatch', 'simulateKibitz',
  'planWider', 'finishShortCandidates',
]);

class RequestError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function startWorker() {
  const thread = new Worker(join(__dirname, 'engine-worker.cjs'));
  let stopped = false;
  return {
    addEventListener(type, listener) {
      if (type === 'message') thread.on(type, data => listener({data}));
      else thread.on(type, listener);
      if (type === 'error') {
        thread.on('exit', () => {
          if (!stopped) listener(Error('Quackle worker exited.'));
        });
      }
    },
    postMessage(message) {
      thread.postMessage(message);
    },
    terminate() {
      stopped = true;
      void thread.terminate();
    },
  };
}

function authorized(header, token) {
  const expected = Buffer.from('Bearer ' + token);
  const received = Buffer.from(header || '');
  return received.length === expected.length && timingSafeEqual(received, expected);
}

async function readJson(request, limit) {
  const chunks = [];
  let length = 0;
  for await (const chunk of request.iterator({destroyOnReturn: false})) {
    length += chunk.length;
    if (length > limit) throw new RequestError(413, 'Request is too large.');
    chunks.push(chunk);
  }
  try {
    const data = JSON.parse(Buffer.concat(chunks));
    if (data && typeof data === 'object' && !Array.isArray(data)) return data;
  } catch (_) { /* A malformed body is a bad request. */ }
  throw new RequestError(400, 'Request must be a JSON object.');
}

function send(response, status, body) {
  if (response.destroyed) return;
  response.writeHead(status, {'Content-Type': 'application/json', 'Cache-Control': 'no-store'});
  response.end(JSON.stringify(body));
}

function createService({token, workers = Math.min(availableParallelism(), 8), callbackOrigin} = {}) {
  if (!token) throw Error('Set CROSSCHECK_ENGINE_TOKEN.');
  if (!Number.isInteger(workers) || workers < 1 || workers > 64) {
    throw Error('Worker count must be an integer from 1 to 64.');
  }
  const engine = engineFingerprint();
  const pool = new QuackleWorkerPool({createWorker: startWorker, size: workers});
  const warmup = Promise.allSettled(Array.from({length: workers}, () => pool.runSingle('init')));

  const localEngine = () => {
    const {address, port} = server.address();
    const host = address === '0.0.0.0' ? '127.0.0.1' : address === '::' ? '::1' : address;
    return 'http://' + (host.includes(':') ? '[' + host + ']' : host) + ':' + port;
  };
  const jobs = createJobQueue({callbackOrigin, localEngine, token, workers, engine});
  const server = createServer(async (request, response) => {
    if (!authorized(request.headers.authorization, token)) return send(response, 401, {error: 'Unauthorized.'});
    if (request.method === 'GET' && request.url === '/health') {
      return send(response, 200, {engine, workers, readyWorkers: pool.slots.filter(slot => slot.ready).length});
    }
    if (request.method === 'POST' && request.url === '/jobs') {
      try {
        const job = jobs.submit(await readJson(request, 8 * 1024 * 1024));
        send(response, job.status, job.body);
      } catch (error) {
        send(response, error.status || 500, {error: error.status ? error.message : 'Could not queue hosted review.'});
      }
      return;
    }
    if (request.method !== 'POST' || request.url !== '/compute') return send(response, 404, {error: 'Unknown endpoint.'});

    const controller = new AbortController();
    response.on('close', () => controller.abort());
    try {
      const {type, payload = {}, profile, engine: expectedEngine} = await readJson(request, 1024 * 1024);
      if (!operations.has(type) || !payload || typeof payload !== 'object' || Array.isArray(payload) ||
          (profile !== undefined && ![1, 2, 3].includes(profile))) {
        throw new RequestError(400, 'Invalid Quackle operation, payload or client profile.');
      }
      if (expectedEngine !== undefined && expectedEngine !== engine) {
        throw new RequestError(409, 'Quackle engine version does not match.');
      }
      if (pool.queue.length >= workers * 8) throw new RequestError(503, 'Quackle compute queue is full.');
      const result = await pool.runSingle(type, payload, {signal: controller.signal});
      send(response, 200, {result});
    } catch (error) {
      if (!controller.signal.aborted) send(response, error.status || 422, {error: error.message});
    }
  });

  return {
    server, engine, warmup,
    close() {
      jobs.close();
      pool.stop();
      return new Promise((resolve, reject) => {
        server.close(error => error ? reject(error) : resolve());
        // Some clients retain idle HTTP connections after their last result.
        server.closeIdleConnections();
      });
    },
  };
}

if (require.main === module) {
  const token = process.env.CROSSCHECK_ENGINE_TOKEN;
  const port = Number(process.env.CROSSCHECK_ENGINE_PORT || 8170);
  const host = process.env.CROSSCHECK_ENGINE_HOST || '127.0.0.1';
  const workers = process.env.CROSSCHECK_ENGINE_WORKERS;
  const service = createService({
    token, workers: workers === undefined ? undefined : Number(workers),
    callbackOrigin: process.env.CROSSCHECK_CALLBACK_ORIGIN,
  });
  service.server.listen(port, host, () => {
    console.log(`Quackle engine service listening at ${host}:${service.server.address().port}`);
  });
  for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, () => void service.close());
}

module.exports = {createService};
