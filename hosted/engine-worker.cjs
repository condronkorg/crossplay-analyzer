const {webcrypto} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {readFile} = require('node:fs/promises');
const {resolve} = require('node:path');
const {createContext, Script} = require('node:vm');
const {parentPort} = require('node:worker_threads');
const {root, scripts, binaries} = require('./assets.cjs');

const location = new URL('https://engine.invalid/quackle-worker.js');
const binaryUrls = new Map(Object.keys(binaries).map(file => [new URL(file, location).href, file]));

// Run the production web-worker entry point with local files backing its fetches.
const environment = createContext({
  console, URL, TextDecoder, TextEncoder, setTimeout, clearTimeout, performance,
  crypto: webcrypto,
  location,
  WorkerGlobalScope: class WorkerGlobalScope {},
  async fetch(address) {
    const file = binaryUrls.get(new URL(address, location).href);
    if (!file) throw Error('The Quackle worker requested an unknown binary.');
    const body = await readFile(resolve(root, file));
    return new Response(body, {headers: {
      'Content-Type': binaries[file], 'Content-Length': String(body.length),
    }});
  },
  postMessage(value) {
    parentPort.postMessage(value);
  },
  addEventListener(type, listener) {
    if (type === 'message') parentPort.on('message', data => listener({data}));
  },
  importScripts(...names) {
    for (const file of names) {
      if (!scripts.includes(file)) throw Error('The Quackle worker requested an unknown script.');
      new Script(readFileSync(resolve(root, file), 'utf8'), {filename: file}).runInContext(environment);
    }
  },
});
environment.self = environment;
environment.importScripts('quackle-worker.js');
