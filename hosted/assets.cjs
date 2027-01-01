const {createHash} = require('node:crypto');
const {readFileSync} = require('node:fs');
const {resolve} = require('node:path');

const root = resolve(__dirname, '..');
const scripts = [
  'quackle-worker.js',
  'quackle.js',
  'bag-emptying-analysis.js',
  'luck-analysis.js',
  'review-analysis.js',
  'opening-draw.js',
  'hindsight-timeline.js',
  'perfect-info-analysis.js',
  'policy-timeline.js',
  'move-continuation.js',
  'wider-search.js',
];
const binaries = {'quackle.wasm': 'application/wasm', 'quackle.data': 'application/octet-stream'};

function engineFingerprint() {
  const hash = createHash('sha256');
  for (const file of [...scripts, ...Object.keys(binaries)]) {
    hash.update(file);
    hash.update('\0');
    hash.update(createHash('sha256').update(readFileSync(resolve(root, file))).digest());
  }
  return hash.digest('hex');
}

module.exports = {root, scripts, binaries, engineFingerprint};
