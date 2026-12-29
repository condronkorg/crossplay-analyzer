const assert = require('node:assert/strict');
const {once} = require('node:events');
const {test} = require('node:test');

const {createService} = require('./service.cjs');

const token = 'test-engine-token';
const authorization = {Authorization: 'Bearer ' + token};
const post = (base, body, headers = authorization) => fetch(base + '/compute', {
  method: 'POST',
  headers: {'Content-Type': 'application/json', ...headers},
  body: JSON.stringify(body),
});

test('the hosted worker runs the browser engine and checks incoming requests', async t => {
  const service = createService({token, workers: 1});
  service.server.listen(0, '127.0.0.1');
  await once(service.server, 'listening');
  t.after(() => service.close());
  const base = 'http://127.0.0.1:' + service.server.address().port;
  const health = await fetch(base + '/health', {headers: authorization});
  assert.equal(health.status, 200);
  const healthy = await health.json();
  assert.equal(healthy.workers, 1);
  assert.match(healthy.engine, /^[a-f0-9]{64}$/);
  assert.equal((await post(base, {type: 'init'}, {})).status, 401);
  assert.equal((await post(base, {type: 'unknown'})).status, 400);
  assert.equal((await post(base, {type: 'init', profile: 4})).status, 400);
  assert.equal((await post(base, {type: 'init', engine: '0'.repeat(64)})).status, 409);

  const response = await post(base, {
    type: 'kibitz', profile: 1,
    payload: {
      gridJson: JSON.stringify(Array(15).fill('.'.repeat(15))),
      rack: 'AEIRST?', playerScore: 0, opponentScore: 0, numMoves: 3,
    },
  });
  assert.equal(response.status, 200);
  const {result} = await response.json();
  assert.equal(result.error, '');
  assert.equal(result.moves.length, 3);
  assert.ok(result.moves.every(move => move.action === 'place' && move.score > 0));
});

test('a detached review checkpoints, retries the same sequence, and refines once', async t => {
  const {createServer} = require('node:http');
  const {TILE_COUNTS} = require('../luck-analysis.js');
  const {randomUUID} = require('node:crypto');
  const generation = randomUUID();
  const callbacks = [];
  let last;
  const callbackServer = createServer(async (request, response) => {
    let body = '';
    for await (const chunk of request) body += chunk;
    callbacks.push({path: request.url, auth: request.headers.authorization, body: JSON.parse(body)});
    response.writeHead(callbacks.length === 1 ? 503 : 200).end();
    if (callbacks.at(-1).body.status) last = callbacks.at(-1).body;
  });
  callbackServer.listen(0, '127.0.0.1');
  await once(callbackServer, 'listening');
  t.after(() => new Promise(resolve => callbackServer.close(resolve)));
  const callbackOrigin = 'http://127.0.0.1:' + callbackServer.address().port;
  const service = createService({token, workers: 2, callbackOrigin});
  service.server.listen(0, '127.0.0.1');
  await once(service.server, 'listening');
  t.after(() => service.close());
  const base = 'http://127.0.0.1:' + service.server.address().port;

  const grid = [
    'CD........G....', '.......A.NOUN.Y', '.......L...TAME', '......YEAH...E.',
    '.........ab.yA.', '......LOB.OWED.', '..PROG..I.TEN.F', '....D..JOGS...I',
    '...LASSI.O..RUN', '.......V.R.MI..', '...C...E..HIPS.', '...A.BASE.A.E..',
    '...R.O..D.V....', '..RENT.LITER...', '.....H..T......',
  ];
  const remaining = {...TILE_COUNTS};
  for (const letter of grid.join('') + 'WEAFTUO') if (letter !== '.') {
    remaining[letter === letter.toLowerCase() && letter !== '?' ? '?' : letter]--;
  }
  const other = Object.keys(remaining).sort().map(letter => letter.repeat(remaining[letter])).join('');
  const job = {
    generation, sequence: 4, profile: 1, callbackToken: 'test-callback',
    callbackUrl: callbackOrigin + '/api/crossplay/internal/analysis/' + generation,
    review: {id: 'testgame01', status: 'completed', turns: [{
      grid, mine: true, rack: 'WEAFTUO', opponent_rack: other, rack_after: 'WEAFTUO',
      mover_score: 100, other_score: 110, bag_count: 0, final_turns_remaining: 1,
      action: 'PASS 0', score: 0, index: 0, turn: 1,
    }]},
  };
  const submit = body => fetch(base + '/jobs', {
    method: 'POST', headers: authorization, body: JSON.stringify(body),
  });
  assert.equal((await submit({...job, callbackUrl: 'https://example.invalid/'})).status, 400);
  const response = await submit(job);
  assert.equal(response.status, 202);
  assert.deepEqual(await response.json(), {generation, accepted: true});
  assert.equal((await submit(job)).status, 202);
  await waitFor(() => last);
  assert.equal(last.status, 'complete');
  assert.equal(last.move_quality.state, 'done');
  assert.equal(last.win_trend.state, 'done');
  assert.equal(last.move_quality.points[0].samples, 277);
  assert.deepEqual(callbacks[0], callbacks[1]);
  assert.equal(callbacks[0].body.sequence, 5);
  assert.deepEqual(callbacks.slice(1).map(x => x.body.sequence), callbacks.slice(1).map((_, index) => 5 + index));
  assert.ok(callbacks.every(x => x.auth === 'Bearer test-callback' && x.path.endsWith('/' + generation)));
  assert.ok(callbacks.some(x => Object.keys(x.body.turn_analyses).length > 0));
});

async function waitFor(condition) {
  for (let step = 0; step < 240; step++) {
    if (condition()) return;
    await new Promise(resolve => setTimeout(resolve, 125));
  }
  assert.fail('Hosted analysis did not call back within 30 seconds.');
}
