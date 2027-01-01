/* The grading calculator: grading.html on its own, and Analysis tuning inside the review. The grading itself is
   in move-grading.js.
   mount(root) is the page: sample games or yours, nothing changes in the review.
   mount(root, app) is the review's screen: app.games() gives the analyzed games, app.current() the open one's id,
   app.changed(settings) hears every change, app.simulate(payload) runs the engine and app.worked() hears that new
   exact points are in. Returns { set(settings), refresh() }.

   margins(turn, moves) gives the average final margins worked out here for a turn whose saved analysis has none,
   in the order of moves, or null. They are kept in this browser; the draws are the review's own. */
window.GradingLab = { ...(() => {
  'use strict';
  const KEY = 'crosscheck.margins', seeds = new WeakMap();
  let known = null;
  const all = () => { try { return known ||= JSON.parse(localStorage.getItem(KEY)) || {}; } catch (_) { return known = {}; } };
  const id = turn => { if (!seeds.has(turn)) seeds.set(turn, new AnalysisCache().seed(turn).toString(36)); return seeds.get(turn); };
  const name = move => (move.position || move.action) + (move.real || move).tiles;
  return {
    margins(turn, moves) {
      const bag = Number(turn.bag_count);
      if (!(bag >= 1 && bag <= 21)) return null;
      let own;
      try { own = all()[id(turn)]; } catch (_) { return null; /* unreadable turn */ }
      const values = own && moves.map(move => own[name(move)]);
      return values?.every(Number.isFinite) ? values : null;
    },
    // False when the engine lists other options now than the saved analysis has.
    keepMargins(turn, moves, fresh) {
      const values = Object.fromEntries(fresh.filter(move => Number.isFinite(move.margin)).map(move => [name(move), Math.round(move.margin * 100) / 100]));
      // The plays the wider look added come with their own.
      for (const move of moves) if (Number.isFinite(move.margin)) values[name(move)] ??= Math.round(move.margin * 100) / 100;
      if (!moves.every(move => name(move) in values)) return false;
      all()[id(turn)] = values;
      try { localStorage.setItem(KEY, JSON.stringify(known)); } catch (_) { /* this visit only */ }
      return true;
    }
  };
})(), mount(root, app) {
  'use strict';
  const G = window.CrosscheckGrading, $ = id => root.querySelector('#' + id);
  const sources = app ? [['game', 'This game'], ['every', 'All games']] : [['samples', 'Sample games'], ['mine', 'My games']];
  root.innerHTML = `
  <div class="tabs" role="tablist" aria-label="Page">
    <button type="button" role="tab" id="tabTune" aria-controls="tune" aria-selected="true">Calculator</button>
    <button type="button" role="tab" id="tabMethod" aria-controls="method" aria-selected="false">How it works</button>
  </div>

  <div id="tune" role="tabpanel" aria-labelledby="tabTune">
    <section class="panel source" aria-label="Games">
      <div class="seg" role="group" aria-label="Which games">
        ${sources.map(([id, name], at) => `<button type="button" data-source="${id}" aria-pressed="${!at}">${name}</button>`).join('')}
      </div>
      <p id="sourceNote" class="note" role="status"></p>
      <button type="button" id="moreGames" class="button" hidden>Load more</button>
      <button type="button" id="exactPoints" class="button" hidden></button>
    </section>

    <div class="tuner">
      <section class="panel summary" aria-label="Grades now and with these settings">
        <table id="counts"></table>
        <p id="decidedLine" class="note"></p>
        <svg id="curve" role="img" aria-label="Loss for giving up 15 points at each win chance, and the loss of each move"></svg>
        <div class="curve-foot">
          <p id="curveNote" class="note"></p>
          <button type="button" id="compare" class="button" aria-pressed="false">Show current</button>
        </div>
      </section>
      <section class="panel">
          <h2>Settings</h2>
          <div class="chips" id="presets" role="group" aria-label="Starting points"></div>
          <div id="fieldsMain"></div>
          <details class="more"><summary>More settings</summary><div id="fieldsMore"></div></details>
        </section>
    </div>

    <div class="columns">
      <div>
        <section class="panel">
          <h2>Save or share settings</h2>
          <label class="field-text" for="settingsName">Name</label>
          <input id="settingsName" type="text" maxlength="60" placeholder="Such as Ed’s pick" autocomplete="off">
          <div class="actions">
            <button type="button" id="copySettings" class="button primary">Copy JSON</button>
            <button type="button" id="downloadSettings" class="button">Download</button>
            <button type="button" id="openImport" class="button" aria-expanded="false" aria-controls="importBox">Load</button>
          </div>
          <div id="importBox" hidden>
            <label class="field-text" for="importText">Paste settings, or choose a file</label>
            <textarea id="importText" rows="4" spellcheck="false" placeholder='{ "format": "crosscheck-grading", … }'></textarea>
            <div class="actions"><button type="button" id="importSettings" class="button primary">Use these</button><input id="importFile" type="file" accept=".json,application/json" aria-label="Settings file"></div>
          </div>
          <p id="shareNote" class="note" role="status"></p>
          <pre id="json" tabindex="0" aria-label="Settings as JSON"></pre>
        </section>
        <section class="panel">
          <h2>Try a position</h2>
          <div class="trio">
            <label for="tryBest">Best win %<input id="tryBest" type="number" inputmode="decimal" min="0" max="100" step="0.1" value="97"></label>
            <label for="tryPlayed">Played win %<input id="tryPlayed" type="number" inputmode="decimal" min="0" max="100" step="0.1" value="96.5"></label>
            <label for="tryPoints">Points behind Best<input id="tryPoints" type="number" inputmode="decimal" min="0" max="150" step="1" value="18"></label>
            <label for="tryBag">Tiles in bag<select id="tryBag"><option value="40">Over 21</option><option value="14">8 to 21</option><option value="4">1 to 7</option><option value="0">Empty</option></select></label>
          </div>
          <div id="tryResult"></div>
        </section>
      </div>
      <div>
        <section class="panel">
          <h2>Moves</h2>
          <div class="filters">
            <div class="seg" role="group" aria-label="Which moves">
              <button type="button" data-show="changed" aria-pressed="true">Changed</button>
              <button type="button" data-show="decided" aria-pressed="false">Decided</button>
              <button type="button" data-show="all" aria-pressed="false">All</button>
            </div>
            <div class="seg" role="group" aria-label="Whose moves">
              <button type="button" data-who="both" aria-pressed="true">Both</button>
              <button type="button" data-who="you" aria-pressed="false">You</button>
            </div>
          </div>
          <div id="moves"></div>
        </section>
      </div>
    </div>
  </div>

  <article id="method" class="panel method" role="tabpanel" aria-labelledby="tabMethod" hidden>
    <h2>The short version</h2>
    <p>Today a grade is only the win chance a move gave up. At 98% or 2% there is almost none left to give up, so nearly every move passes. The new way adds points as the game gets decided: play on as if the margin still mattered.</p>

    <h2>1. Which moves are compared</h2>
    <p>Quackle lists every legal play and scores each one without simulating:</p>
    <p class="eq">static equity = score + value of the tiles kept</p>
    <ul>
      <li><b>1 to 7 tiles in the bag:</b> score + ½ × tiles kept + 10 if the play empties the bag.</li>
      <li><b>Bag empty:</b> score only. Crossplay has no penalty for leftover tiles.</li>
    </ul>
    <p>The top 15, plus the move played, go on. So do plays further down, or with a top score, that keep up with them in a quick look. The early estimate uses the top 5.</p>

    <h2>2. Win chance</h2>
    <p>Each move is played out many times, with the opponent’s rack and the bag drawn at random from the unseen tiles. Every move faces the same draws, so the comparison is fair.</p>
    <p class="eq">W = (wins + ½ × ties) ÷ n</p>
    <div class="scroll"><table>
      <thead><tr><th>Tiles in bag</th><th>Games, n</th><th>Played out</th></tr></thead>
      <tbody>
        <tr><td>Over 21</td><td>277</td><td>2 turns, then Quackle’s win table</td></tr>
        <tr><td>8 to 21</td><td>192 (128 on slow devices)</td><td>To the end</td></tr>
        <tr><td>1 to 7</td><td>192</td><td>To the end</td></tr>
        <tr><td>0</td><td>277</td><td>To the end, solved for the win</td></tr>
      </tbody>
    </table></div>
    <p>Sampling error on one win chance is about √(W(1−W) ÷ n): 3 points at 50%, 1 point at 97%. Gaps between moves are steadier, because the draws are shared.</p>

    <h2>3. Grades today</h2>
    <p><b>Order of options.</b> Highest win chance first, then equity, then score. In a blowout, immediate score determines the order and equal scores share Best. The default requires a 100% pre-move win chance for the player leading by more than 80 points.</p>
    <p class="eq">L = 100 × (W<sub>best</sub> − W<sub>played</sub>)</p>
    <p><b>Grade.</b> Under 2 is Excellent, or Best if it is the top option. 2 to 5 is an Inaccuracy, 5 to 10 a Mistake, 10 and up a Blunder.</p>

    <h2>4. The new grade</h2>
    <p>Win chance always comes first. Points decide only what it can’t. The numbers are the current settings.</p>
    <ol>
      <li><b>Which moves are as likely to win?</b> Those with W within <i data-set="tie"></i> of the top one when ahead, <i data-set="tieBehind"></i> when behind. A gap that small is mostly luck of the draw, so they count as tied. A risky high scorer outside it can never be Best.</li>
      <li><b>What is each move worth in points?</b> P depends on the tiles left in the bag:
        <div class="scroll"><table>
          <thead><tr><th>Tiles in bag</th><th>P</th><th>Changes by*</th><th>A tie up to</th></tr></thead>
          <tbody>
            <tr><td>Over 21</td><td>Simulated equity, two turns ahead</td><td>1</td><td><i data-set="gapEarly"></i></td></tr>
            <tr><td>8 to 21</td><td>Average final margin</td><td>3</td><td><i data-set="gapMiddle"></i></td></tr>
            <tr><td>1 to 7</td><td>Average final margin</td><td>1</td><td><i data-set="gapLate"></i></td></tr>
            <tr><td>0</td><td>Exact final margin</td><td>0</td><td>0</td></tr>
          </tbody>
        </table></div>
        <small>* How much the gap between two moves typically changed when 15 positions were each run 6 times. The starting limits are twice that.</small></li>
      <li><b>Which move is Best?</b> Of the moves tied on win chance, the one worth the most points, and every one within that limit of it: they share Best, because the difference between them could be chance.</li>
      <li><b>How decided is the game?</b> With S the larger of W<sub>top</sub> and 1 − W<sub>top</sub>, in %:
        <span class="eq">x = (S − <i data-set="pointsStart"></i>) ÷ (<i data-set="pointsFull"></i> − <i data-set="pointsStart"></i>), kept between 0 and 1<br>u = <i data-set="pointsWeight"></i>% ahead, <i data-set="weightBehind"></i>% behind, × x²(3 − 2x)</span>
        The curve has no jumps, so a grade never flips at a cutoff.</li>
      <li><b>Ahead or behind?</b> W<sub>top</sub> over 50% is ahead. Below that, the settings for behind take over smoothly and apply in full from 25% down. A leader can still throw the win away, so win chance says most there. Someone far behind has almost none left to lose, so points say more.</li>
      <li><b>What did the move give up?</b> With g the limit from step 2:
        <span class="eq">L<sub>win</sub> = 100 × (W<sub>best</sub> − W<sub>played</sub>), at least 0<br>L<sub>pts</sub> = u × (P<sub>best</sub> − P<sub>played</sub> − g) ÷ <i data-set="pointsPerPp"></i>, at least 0</span></li>
      <li><b>Add them up.</b>
        <span class="eq">L = max(L<sub>win</sub>, min(cap, L<sub>win</sub> + L<sub>pts</sub>))</span>
        The cap sits just under the next grade, so points alone can’t go past <i data-set="pointsCap"></i>. Win chance still can.</li>
    </ol>
    <p>L then uses the grade limits: <i data-set="inaccuracy"></i>, <i data-set="mistake"></i> and <i data-set="blunder"></i>. In a blowout, divide the difference in move scores by the points-per-percentage-point setting and apply the same grade limits.</p>
    <p><b>Why 2.5 points to 1%?</b> In the close positions of the sample games, 1% of win chance was worth about 2 points. 2.5 is a little kinder, since the game is not at stake.</p>

    <h2>5. The other idea: share of chances</h2>
    <p>Going from 4% to 2% loses half your chances, though only 2 points of W. This measures the change in odds, scaled so it matches plain win chance at 50%:</p>
    <p class="eq">L<sub>share</sub> = 25 × (ln(W<sub>best</sub> ÷ (1 − W<sub>best</sub>)) − ln(W<sub>played</sub> ÷ (1 − W<sub>played</sub>)))</p>
    <p class="eq">L<sub>win</sub> = plain + s × (L<sub>share</sub> − plain), with s = <i data-set="share"></i>% ahead and <i data-set="shareBehind"></i>% behind</p>
    <p>The part of a drop inside the tie of step 1 adds nothing extra, because it could be chance. At 3%, one lucky sample in 192 moves W by half a point, so these grades can be partly noise. W is held at least <i data-set="shareFloor"></i>% from 0 and 100 to limit that. It also does nothing when every move wins, or every move loses.</p>

    <h2>6. Other scores built on these</h2>
    <dl>
      <dt>Decision quality</dt><dd>The sum, and average, of −L over your rated moves.</dd>
      <dt>Execution</dt><dd>100 ÷ (1 + E ÷ 10), averaged, where E is the static equity given up. It already uses points, not win chance.</dd>
      <dt>Adjusted performance</dt><dd>Execution, except options with rarer words are marked down by 2 × (4 − word frequency), up to 6 points, before comparing. Tough racks count up to twice as much.</dd>
      <dt>Most strategic play</dt><dd>The turn where Best scored at least 5 less than the top scorer and gained the most win chance, at least 1.</dd>
      <dt>Takeaway</dt><dd>Your costliest moves with L of 5 or more, up to two. The turning play needs L of 2 or more and a swing of 10.</dd>
      <dt>Win chance shown on the chart</dt><dd>Uses both real racks. Grades don’t: they judge what the player could know.</dd>
    </dl>

    <h2>7. Limits</h2>
    <ul>
      <li>Reviews saved before this page existed have no average final margin for 1 to 21 tiles. Static equity stands in, marked ≈, until you tap “Work out exact points”. It is off by about 10 points, so it only counts past <b>20</b>.</li>
      <li>Simulated equity isn’t used there. It averages later turns over only the games that reached them, so it can be off by a whole turn’s score.</li>
      <li>The limits for ties come from a small test, so treat them as a starting point.</li>
      <li>About 70 plays are looked at for each turn, the highest scores among them, and up to 250 with 7 tiles or fewer in the bag. A better play beyond those would be missed.</li>
    </ul>
  </article>
`;
  const el = (tag, cls, text) => { const node = document.createElement(tag); if (cls) node.className = cls; if (text !== undefined) node.textContent = text; return node; };
  const load = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (_) { return fallback; } };
  const store = (key, value) => { try { localStorage.setItem(key, JSON.stringify(value)); } catch (_) { /* this visit only */ } };
  const STATE = 'crosscheck.gradingLab', PAGE = 5;
  const GRADES = ['Best', 'Excellent', 'Inaccuracy', 'Mistake', 'Blunder'];
  const CLASSES = { Best: 'g-top', Excellent: 'g-best', Inaccuracy: 'g-inaccuracy', Mistake: 'g-mistake', Blunder: 'g-blunder' };
  const DECIDED = .95;  // the summary line and the Decided filter
  const pct = value => value + '%', plain = String;
  const pts = value => value + (value === 1 ? ' point' : ' points');
  const CHOICES = { points: 'Win chance, then points', current: 'Highest win chance', on: 'On', off: 'Off',
    inaccuracy: 'Inaccuracy', mistake: 'Mistake', blunder: 'Blunder' };
  // In the order the rules work.
  const SECTIONS = [
    ['Blowouts', [
      ['blowout', 'Grade blowouts by move score', null, 'Compare immediate points scored by each move when the pre-move leader meets both thresholds. This applies to both players.'],
      ['blowoutWin', 'Minimum win chance', pct, 'The leader’s exact pre-move win chance must be at least this high.'],
      ['blowoutLead', 'Lead must exceed', pts, 'Compare the lead before the move. A lead equal to this limit still uses win chance.']]],
    ['Which move is Best', [
      ['order', 'Pick Best by', null, 'For other positions, use the highest win chance or let points decide when the win chances are close.'],
      ['gapEarly', 'Points tie, over 21 tiles left', pts, 'Moves this close in points share Best, and the gap costs nothing. With this many tiles in the bag, points look two turns ahead and are good to about 1.'],
      ['gapMiddle', 'Points tie, 8 to 21 left', pts, 'Points are the average final margin here. This is where they swing the most, by about 3, so a gap has to be bigger to be real.'],
      ['gapLate', 'Points tie, 1 to 7 left', pts, 'With this few tiles left the final margin is good to about 1. Once the bag is empty it is exact, so every point counts.']]],
    ['When ahead', [
      ['tie', 'Win chance ties within', pct, 'Moves this close to the best win chance count as equally likely to win, and points choose between them. A drop this small is mostly luck of the draw, so it gets nothing extra from the share of chances.', 'when ahead'],
      ['share', 'Judge by share of chances', pct, 'Dropping from 98% to 96% doubles the chance to lose. Higher values grade by that instead of the plain 2%.', 'when ahead'],
      ['pointsWeight', 'Points count', pct, 'How much points add to the loss once the game is nearly won. At 0%, only win chance does.', 'when ahead']]],
    ['When behind', [
      ['tieBehind', 'Win chance ties within', pct, 'As above, for the player who is behind. Keep it small: 4% against 3% is a quarter of the chances left, so a gamble with better odds should stay Best even if it scores less.', 'when behind'],
      ['shareBehind', 'Judge by share of chances', pct, 'Dropping from 4% to 2% loses half the chances left. Higher values grade by that instead of the plain 2%.', 'when behind'],
      ['weightBehind', 'Points count', pct, 'How much points add to the loss once the game is nearly lost. There is little win chance left to lose, so points say more here.', 'when behind']]],
    ['What giving up points costs', [
      ['pointsStart', 'Start counting at', v => v + '% / ' + (100 - v) + '%', 'Points begin to matter when the best move’s win chance is above the first number or below the second.'],
      ['pointsFull', 'Count in full at', v => v + '% / ' + (100 - v) + '%', 'From here on points count fully. In between, they phase in smoothly.'],
      ['pointsPerPp', 'Points per 1% win chance', plain, 'How many points weigh the same as 1% of win chance. Higher is kinder. With the usual limits, 2.5 makes 5 points past the tie an Inaccuracy and 12.5 a Mistake.'],
      ['pointsCap', 'Worst grade from points', null, 'Points alone can’t grade a move lower than this. Losing win chance still can.']]],
    ['', [
      ['shareFloor', 'Smallest chance to trust', pct, 'Win chances closer than this to 0% or 100% are treated as this much, because they are mostly noise. Only used by the share of chances.'],
      ['inaccuracy', 'Inaccuracy from', pct, 'Loss where a move stops being Excellent.'],
      ['mistake', 'Mistake from', pct, 'Loss where a move becomes a Mistake.'],
      ['blunder', 'Blunder from', pct, 'Loss where a move becomes a Blunder.']]]
  ];

  const saved = app ? { settings: app.settings, name: app.name } : load(STATE, {});
  let settings = G.normalize(saved.settings), show = 'changed', who = 'both', source = sources[0][0];
  let samples = [], mine = [], listed = [], next = 0, busy = false, run = 0, pool = null;
  const openMoves = new Set();
  const games = () => !app ? source === 'mine' ? mine : samples
    : app.games().filter(game => source === 'every' || game.id === app.current());
  const TRY = ['tryBest', 'tryPlayed', 'tryPoints', 'tryBag'];
  const save = () => app ? app.changed(settings, $('settingsName').value) : store(STATE, { settings, name: $('settingsName').value, position: TRY.map(id => $(id).value) });

  // ---- Settings ----
  const inputs = {};
  function fieldRow(key, text, format, help, side = '') {
    const rule = G.FIELDS[key], row = el('div', 'field'), head = el('div', 'field-head'), label = el('label', '', text);
    const info = el('button', 'info'), note = el('p', 'info-text', help), input = el(rule.options ? 'select' : 'input');
    input.id = 'set-' + key; label.htmlFor = input.id;
    note.id = input.id + '-help'; note.hidden = true;
    info.type = 'button'; info.setAttribute('aria-label', 'About ' + text + (side && ' ' + side));
    if (side) input.setAttribute('aria-label', text + ' ' + side); info.setAttribute('aria-expanded', 'false'); info.setAttribute('aria-controls', note.id);
    info.addEventListener('click', () => { note.hidden = !note.hidden; info.setAttribute('aria-expanded', String(!note.hidden)); });
    head.append(label, info);
    if (rule.options) for (const option of rule.options) input.append(new Option(CHOICES[option], option));
    else {
      Object.assign(input, { type: 'range', min: rule.min, max: rule.max, step: rule.step });
      head.append(el('output'));
    }
    input.addEventListener('input', () => change({ ...settings, [key]: rule.options ? input.value : Number(input.value) }));
    row.append(head, note, rule.options ? input : slideTrack(input));
    inputs[key] = { input, output: head.querySelector('output'), format };
    return row;
  }
  // A slider that a swipe up or down the page can't move. A finger has to go sideways first, and then the knob goes
  // as far as the finger does, from wherever it was touched; a tap changes nothing. A mouse works as usual, and so
  // do the keys. The cover takes the presses, so the browser's own slider never sees them.
  function slideTrack(input) {
    const box = el('div', 'slide'), cover = el('span', 'slide-cover'), KNOB = 16, SIDEWAYS = 8;
    let press = null;
    const put = value => {
      const step = Number(input.step), min = Number(input.min), max = Number(input.max);
      const next = String(Number((min + Math.round((Math.min(max, Math.max(min, value)) - min) / step) * step).toFixed(4)));
      if (next === input.value) return;
      input.value = next;
      input.dispatchEvent(new Event('input', { bubbles: true }));
    };
    const perPixel = () => (input.max - input.min) / Math.max(1, input.clientWidth - KNOB);
    const under = x => Number(input.min) + (x - input.getBoundingClientRect().left - KNOB / 2) * perPixel();
    cover.addEventListener('pointerdown', event => {
      if (press || event.button) return;
      press = { id: event.pointerId, x: event.clientX, y: event.clientY, from: Number(input.value), sliding: event.pointerType !== 'touch', mouse: event.pointerType !== 'touch' };
      cover.setPointerCapture(event.pointerId);
      if (press.mouse) { event.preventDefault(); input.focus({ preventScroll: true }); put(under(event.clientX)); }
    });
    cover.addEventListener('pointermove', event => {
      if (event.pointerId !== press?.id) return;
      const across = event.clientX - press.x, down = event.clientY - press.y;
      if (!press.sliding) {
        if (Math.abs(across) < SIDEWAYS || Math.abs(across) < Math.abs(down) * 1.5) return;
        press.sliding = true; press.x = event.clientX;  // from here, so that the knob doesn't jump
        box.classList.add('sliding');
        return;
      }
      put(press.mouse ? under(event.clientX) : press.from + across * perPixel());
    });
    for (const type of ['pointerup', 'pointercancel']) cover.addEventListener(type, event => {
      if (event.pointerId !== press?.id) return;
      // The browser took the finger to scroll the page after all.
      if (type === 'pointercancel' && press.sliding && !press.mouse) put(press.from);
      press = null;
      box.classList.remove('sliding');
    });
    box.append(input, cover);
    return box;
  }
  function buildFields() {
    for (const [title, fields] of SECTIONS) {
      const home = $(title ? 'fieldsMain' : 'fieldsMore');
      if (title) home.append(el('h3', '', title));
      for (const field of fields) home.append(fieldRow(...field));
    }
    for (const [id, item] of Object.entries(G.PRESETS)) {
      if (app && id === 'today') continue;  // Reset to defaults does this there
      const button = el('button', '', item.name);
      button.type = 'button'; button.dataset.preset = id;
      button.addEventListener('click', () => change(G.preset(id)));
      $('presets').append(button);
    }
  }
  function change(value) { settings = G.normalize(value); save(); queue(); }
  function showSettings() {
    for (const [key, { input, output, format }] of Object.entries(inputs)) {
      if (input.value !== String(settings[key])) input.value = settings[key];
      if (output) { output.textContent = format(settings[key]); input.setAttribute('aria-valuetext', output.textContent); }
    }
    const same = id => JSON.stringify(G.preset(id)) === JSON.stringify(settings);
    root.querySelectorAll('[data-preset]').forEach(button => button.setAttribute('aria-pressed', String(same(button.dataset.preset))));
    root.querySelectorAll('[data-set]').forEach(node => {
      const key = node.dataset.set;
      node.textContent = key === 'pointsCap' ? { inaccuracy: 'an Inaccuracy', mistake: 'a Mistake', blunder: 'a Blunder' }[settings.pointsCap] : settings[key];
    });
    $('json').textContent = G.exportSettings(settings, $('settingsName').value);
  }

  // ---- Results ----
  const chip = name => el('span', 'grade ' + CLASSES[name], name);
  const nowNew = (now, fresh) => {
    const box = el('span', 'now-new');
    if (now === fresh) box.append(chip(fresh));
    else box.append(chip(now), el('span', '', '→'), chip(fresh));
    return box;
  };
  const top = turn => Math.max(...turn.moves.map(move => move.win));
  const isDecided = turn => Math.max(top(turn), 1 - top(turn)) >= DECIDED;
  const one = value => (Math.round(value * 10) / 10).toFixed(1);
  const winText = win => one(win * 100) + '%';
  function rate() {
    const rows = [];
    for (const game of games()) game.turns.forEach((turn, at) => {
      if (!turn || (who === 'you' && !turn.mine)) return;
      const now = turn.now ||= G.gradeToday(turn.moves, turn.played, turn.bag, turn.position);
      const fresh = G.grade(turn.moves, turn.played, settings, turn.bag, turn.position);
      rows.push({ game, turn, at, id: game.id + ':' + at, result: fresh, before: now, now: G.label(now), fresh: G.label(fresh) });
    });
    return rows;
  }
  function showCounts(rows) {
    const table = $('counts'), head = el('tr'), body = el('tbody'), thead = el('thead');
    head.append(el('th'));
    for (const name of GRADES) { const cell = el('th', CLASSES[name]); cell.append(el('span', 'swatch'), name); head.append(cell); }
    thead.append(head);
    const count = (key, name) => rows.filter(row => row[key] === name).length;
    for (const [key, text] of [['now', app ? 'Default' : 'Now'], ['fresh', app ? 'Tuned' : 'New']]) {
      const line = el('tr');
      line.append(el('th', '', text));
      for (const name of GRADES) line.append(el('td', '', count(key, name)));
      body.append(line);
    }
    table.replaceChildren(thead, body);
    const decided = rows.filter(row => isDecided(row.turn)), marked = key => decided.filter(row => GRADES.indexOf(row[key]) > 1).length;
    $('decidedLine').textContent = !rows.length ? '' : !decided.length ? 'No decided positions (95%+ or 5%−) here.'
      : 'Decided positions marked down: ' + marked('now') + (app ? ' by default, ' : ' now, ') + marked('fresh') + (app ? ' tuned, of ' : ' new, of ') + decided.length;
  }
  // The graph answers to every setting: the bands are the grade limits, the line is what giving up LINE points
  // costs with no win chance lost, and each dot is a move at its new loss. "Show current" lays the default grading
  // over it, whatever the sliders say: its line and limits dashed, and a ring where each moved dot was.
  const LINE = 15;
  let comparing = false, fading = 0;
  function showCurve(rows) {
    const svg = $('curve'), width = svg.clientWidth, height = svg.clientHeight;
    if (!width) return;
    const left = 68, right = width - 8, topY = 6, base = height - 20, most = Math.max(15, settings.blunder * 1.3);
    const x = win => left + win * (right - left), y = loss => base - Math.min(loss, most) / most * (base - topY);
    const ns = (tag, attrs, text) => { const node = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value); if (text) node.textContent = text; return node; };
    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    const limits = [0, settings.inaccuracy, settings.mistake, settings.blunder, most], parts = [];
    let below = Infinity;
    GRADES.slice(1).forEach((name, at) => {
      const from = y(limits[at]), to = y(limits[at + 1]), middle = (from + to) / 2 + 4;
      parts.push(ns('rect', { x: left, y: to, width: right - left, height: from - to, class: CLASSES[name], fill: 'var(--grade)', 'fill-opacity': .16 }));
      if (below - middle >= 11) { parts.push(ns('text', { x: left - 6, y: middle, 'text-anchor': 'end' }, name)); below = middle; }
    });
    const cost = (win, settings) => G.grade([{ win, points: LINE, score: LINE, equity: LINE }, { win, points: 0, score: 0, equity: 0 }], 1, settings, 30).loss;
    const line = settings => Array.from({ length: 101 }, (_, i) => x(i / 100).toFixed(1) + ',' + y(cost(i / 100, settings)).toFixed(1)).join(' ');
    for (const [win, anchor, name] of [[0, 'start'], [.25, 'middle', 'Behind'], [.5, 'middle'], [.75, 'middle', 'Ahead'], [1, 'end']])
      parts.push(ns('text', { x: x(win), y: height - 4, 'text-anchor': anchor }, name || win * 100 + '%'));
    const moved = new Set();
    if (comparing || fading) {
      const was = ns('g', { class: 'was' }), lossOf = result => result.isBest ? 0 : result.loss;
      for (const key of ['inaccuracy', 'mistake', 'blunder']) if (settings[key] !== G.REVIEW[key])
        was.append(ns('line', { x1: left, x2: right, y1: y(G.REVIEW[key]), y2: y(G.REVIEW[key]), stroke: 'var(--muted)', 'stroke-dasharray': '2 4' }));
      const rings = [];
      for (const row of rows) {
        const from = y(lossOf(row.before)), to = y(lossOf(row.result)), at = x(top(row.turn)).toFixed(1);
        if (Math.abs(from - to) < 1.5 && row.now === row.fresh) continue;
        moved.add(row);
        was.append(ns('line', { x1: at, x2: at, y1: from, y2: to, stroke: 'var(--muted)', 'stroke-opacity': .7 }));
        rings.push(ns('circle', { cx: at, cy: from.toFixed(1), r: 3.5, class: 'ring ' + CLASSES[row.now], fill: 'var(--surface)', stroke: 'var(--grade)', 'stroke-width': 1.8 }));
      }
      was.append(ns('polyline', { points: line(G.REVIEW), fill: 'none', stroke: 'var(--ink)', 'stroke-width': 2, 'stroke-dasharray': '5 4' }), ...rings);
      parts.push(was);
    }
    for (const row of rows) if (!row.result.isBest || moved.has(row))
      parts.push(ns('circle', { cx: x(top(row.turn)).toFixed(1), cy: y(row.result.isBest ? 0 : row.result.loss).toFixed(1), r: 4, class: CLASSES[row.fresh], fill: 'var(--grade)', stroke: 'var(--surface)', 'stroke-width': 1.2 }));
    parts.push(ns('polyline', { points: line(settings), fill: 'none', stroke: 'var(--ink)', 'stroke-width': 2.5, 'stroke-linejoin': 'round' }));
    svg.replaceChildren(...parts);
    $('curveNote').textContent = comparing ? 'Dashed line and rings: current (default) grades' : 'Line: giving up ' + LINE + ' points · Dots: moves';
  }
  function compare() {
    comparing = !comparing;
    $('compare').setAttribute('aria-pressed', String(comparing));
    $('compare').textContent = comparing ? 'Hide current' : 'Show current';
    // The old grades fade in and out. Only a tap does that, not the redraws while a slider moves.
    clearTimeout(fading);
    const svg = $('curve');
    svg.classList.toggle('fade-in', comparing); svg.classList.toggle('fade-out', !comparing);
    fading = setTimeout(() => { fading = 0; svg.classList.remove('fade-in', 'fade-out'); queue(); }, 220);
    queue();
  }

  // The sum behind one grade, a line per step.
  function steps(result, moves, played, exact = true) {
    const table = el('table', 'steps'), body = el('tbody'), best = result.best[0];
    const line = (text, detail, value) => {
      const row = el('tr'), name = el('td', '', text);
      if (detail) name.append(el('small', '', detail));
      row.append(name, el('td', '', value)); body.append(row);
    };
    if (result.scoreBased) line('Move score given up', moves[best].score + ' − ' + moves[played].score + ' points', pts(result.scoreLoss));
    else if (result.isBest) line('Best move', result.best.length > 1 ? 'Shared by ' + result.best.length + ' moves too close to call' : '', '0');
    else {
      line('Win chance given up', winText(moves[best].win) + ' − ' + winText(moves[played].win) + (result.side.share ? ', ' + Math.round(result.side.share) + '% by share' : ''), one(result.win));
      line('Points given up', (result.gap ? '(' : '') + (exact ? '' : '≈ ') + one(result.given) + ' points' + (result.gap ? ' − ' + result.gap + ' for a tie)' : '') +
        ' × ' + Math.round(result.weight * 100) + '% ÷ ' + settings.pointsPerPp, one(result.points));
      line('Loss', result.loss < result.win + result.points - 1e-6 ? 'Held to the worst grade points can give' : '', one(result.loss));
    }
    table.append(body);
    return table;
  }
  function moveBody({ turn, result }) {
    const box = el('div', 'move-body'), exact = turn.moves.every(move => move.exact);
    box.append(steps(result, turn.moves, turn.played, exact));
    const list = result.order.slice(0, 6);
    if (!list.includes(turn.played)) list.push(turn.played);
    const scroll = el('div', 'scroll'), table = el('table', 'options'), thead = el('thead'), head = el('tr'), body = el('tbody');
    for (const text of ['Move', 'Score', 'Win', ...(result.scoreBased ? ['Score loss'] : [exact ? 'Points' : 'Points ≈', 'Loss'])]) head.append(el('th', '', text));
    thead.append(head);
    for (const at of list) {
      const move = turn.moves[at], row = el('tr', at === turn.played ? 'played' : '');
      const cells = [move.name + (move.position ? ' ' + move.position : '') + (at === turn.played ? ' (played)' : '') + (result.best.length > 1 && result.best.includes(at) ? ' · Best' : ''), move.score, winText(move.win),
        ...(result.scoreBased ? [pts(result.losses[at].scoreLoss)] : [one(move.points), one(result.losses[at].loss)])];
      cells.forEach(text => row.append(el('td', '', text)));
      body.append(row);
    }
    table.append(thead, body); scroll.append(table); box.append(scroll);
    return box;
  }
  function showMoves(rows) {
    const kept = rows.filter(row => show === 'all' || (show === 'decided' ? isDecided(row.turn) : row.now !== row.fresh));
    const out = [];
    let game = null;
    for (const row of kept) {
      if (row.game !== game) { game = row.game; out.push(el('p', 'game-name', 'vs ' + game.opponent + ' · ' + game.mine + '–' + game.theirs)); }
      const item = el('details', 'move'), summary = el('summary'), text = el('span'), move = row.turn.moves[row.turn.played];
      text.append(el('b', '', move.name + ' ' + move.score), el('small', '', 'Turn ' + (row.at + 1) + ' · ' + (row.turn.mine ? 'You' : game.opponent) + ' · best ' + winText(top(row.turn))));
      summary.append(text, nowNew(row.now, row.fresh));
      item.append(summary);
      const fill = () => { if (item.children.length === 1) item.append(moveBody(row)); };
      if (openMoves.has(row.id)) { item.open = true; fill(); }
      item.addEventListener('toggle', () => { if (item.open) { fill(); openMoves.add(row.id); } else openMoves.delete(row.id); });
      out.push(item);
    }
    if (!out.length) out.push(el('p', 'empty', !rows.length ? 'No games loaded yet.' : show === 'changed' ? 'No grades change with these settings.' : 'No moves here.'));
    $('moves').replaceChildren(...out);
  }
  function showTry() {
    const number = (id, high) => Math.min(high, Math.max(0, Number($(id).value) || 0));
    const best = number('tryBest', 100) / 100, played = Math.min(best, number('tryPlayed', 100) / 100), points = number('tryPoints', 150);
    const bag = Number($('tryBag').value), moves = [{ win: best, points, score: points, equity: points }, { win: played, points: 0, score: 0, equity: 0 }];
    const result = G.grade(moves, 1, settings, bag), now = G.gradeToday(moves, 1, bag);
    $('tryResult').replaceChildren(steps(result, moves, 1), nowNew(G.label(now), G.label(result)));
  }
  let queued = 0, listing = 0;
  function queue() { queued ||= requestAnimationFrame(render); }
  function render() {
    queued = 0;
    const rows = rate();
    showSettings(); showCounts(rows); showCurve(rows); showTry();
    // The move list waits for the slider to pause, so the graph keeps up with the finger.
    clearTimeout(listing);
    listing = setTimeout(() => { showMoves(rows); showSource(); }, 120);
  }

  // ---- Games ----
  // Turns on estimates where points could matter: to the loss, or to which of the likeliest moves is Best.
  const waiting = () => games().flatMap(game => game.turns.map((turn, at) => ({ game, turn, at }))
    .filter(({ turn, at }) => turn && game.source?.[at] && turn.moves.some(move => !move.exact) && (G.decided(top(turn), settings) * G.sideOf(top(turn), settings).weight > 0 ||
      settings.order === 'points' && turn.moves.filter(move => (top(turn) - move.win) * 100 <= G.sideOf(top(turn), settings).tie).length > 1)));
  let notice = '';
  function showSource() {
    root.querySelectorAll('[data-source]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.source === source)));
    const loaded = mine.length, left = listed.length - next, todo = app || source === 'mine' ? waiting().length : 0;
    $('exactPoints').hidden = busy || !todo;
    $('exactPoints').textContent = 'Work out exact points · ' + todo + (todo === 1 ? ' move' : ' moves');
    if (app) {
      root.querySelector('.source').hidden = !app.current() && !todo && !notice;
      root.querySelector('.source .seg').hidden = !app.current();
      $('sourceNote').textContent = notice || (todo ? 'Late turns analyzed before exact points were saved use estimates (≈).' : '');
      return;
    }
    $('sourceNote').textContent = source === 'samples' ? (samples.length ? samples.length + ' games the engine played against itself.' : notice || 'Loading…')
      : notice || loaded + ' of your finished games' + (left ? ', ' + left + ' more to load' : '') + '. Only you see them.';
    $('moreGames').hidden = source !== 'mine' || busy || !left;
    $('moreGames').textContent = 'Load ' + Math.min(PAGE, left) + ' more';
  }
  async function api(path) {
    const token = await window.CrossplayAuth.accessToken();
    const response = await fetch('/api/crossplay/' + path, { cache: 'no-store', headers: token ? { Authorization: 'Bearer ' + token } : {} });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw Object.assign(new Error(data.error || 'Request failed (' + response.status + ').'), { status: response.status });
    return data;
  }
  const cache = app ? null : new AnalysisCache();
  function fromReview(summary, review) {
    const results = review.stored_analysis?.turn_analyses || {};
    const game = { id: review.id || summary.id, opponent: summary.opponent, mine: summary.my_score, theirs: summary.opponent_score, source: [] };
    game.turns = (review.turns || []).map((turn, at) => {
      let result = null;
      try { result = CrosscheckWider.merge(results[cache.key(turn, 'review')], results[cache.widerKey(turn)]); } catch (_) { /* unreadable turn */ }
      if (!result) return null;
      game.source[at] = { turn, result };
      return G.fromReview(turn, result, GradingLab.margins(turn, result.moves), review.stored_analysis?.win_trend?.turns?.[at]?.before);
    });
    return game;
  }
  async function loadMine() {
    if (busy) return;
    busy = true; notice = 'Loading your games…'; showSource();
    try {
      if (!listed.length) {
        const signedIn = await window.CrossplayAuth.initialize().catch(() => null);
        const status = await api('status');
        if (status.auth_required && !signedIn) throw Object.assign(new Error(), { signIn: true });
        listed = ((await api('games')).games || []).filter(game => game.status === 'completed')
          .sort((a, b) => Number(b.timestamp) - Number(a.timestamp));
      }
      const until = Math.min(listed.length, next + PAGE);
      let skipped = 0;
      while (next < until) {
        notice = 'Loading game ' + (next + 1) + ' of ' + listed.length + '…'; showSource();
        const summary = listed[next], game = fromReview(summary, await api('games/' + encodeURIComponent(summary.id) + '/review'));
        next++;
        if (game.turns.some(Boolean)) { mine.push(game); queue(); } else skipped++;
      }
      notice = !listed.length ? 'No finished games yet.' : skipped ? skipped + (skipped === 1 ? ' game isn’t' : ' games aren’t') + ' analyzed yet. Open Game review to analyze ' + (skipped === 1 ? 'it' : 'them') + ', then come back.' : '';
    } catch (error) {
      notice = error.signIn || [401, 409].includes(error.status) ? 'Sign in on Game review first, then come back to this page.' : 'Couldn’t load your games. ' + error.message;
    }
    busy = false; queue();
  }
  // Runs the engine again on the turns whose saved results have no average final margin, and keeps the answers
  // in this browser. The draws are the same as in the review, so the win chances are too.
  async function workOutPoints() {
    const todo = waiting(), mark = ++run;
    busy = true;
    let worked = 0;
    try {
      if (!app) pool ||= QuackleWorkerPool.forBrowser();
      const simulate = app ? app.simulate : payload => pool.run('simulateReview', payload, {});
      for (const [done, { game, at }] of todo.entries()) {
        notice = 'Working out points: ' + (done + 1) + ' of ' + todo.length + '…'; showSource();
        const { turn, result } = game.source[at];
        const fresh = await simulate({
          gridJson: JSON.stringify(turn.grid), rack: String(turn.rack), playerScore: Number(turn.mover_score) || 0, opponentScore: Number(turn.other_score) || 0,
          numMoves: 15, iterations: CrossplayBagEmptying.fullIterations(Number(turn.bag_count)), bagCount: Number(turn.bag_count), finalTurnsRemaining: 0,
          played: CrossplayReview.playedMove(turn), seed: new AnalysisCache().seed(turn)
        });
        if (mark !== run) return;
        if (GradingLab.keepMargins(turn, result.moves, fresh.moves)) {
          game.turns[at] = { ...G.fromReview(turn, result, GradingLab.margins(turn, result.moves)), position: game.turns[at]?.position };
          worked++;
        }
        else game.source[at] = null;  // the engine lists different options now: keep the estimates
        queue();
      }
      notice = '';
    } catch (error) { notice = 'Couldn’t work out the points. ' + error.message; }
    if (worked) app?.worked();
    busy = false; queue();
  }

  // ---- Page ----
  function pressed(attribute, value) { root.querySelectorAll('[data-' + attribute + ']').forEach(button => button.setAttribute('aria-pressed', String(button.dataset[attribute] === value))); }
  function tab(name) {
    const method = name === 'method';
    $('tune').hidden = method; $('method').hidden = !method;
    $('tabTune').setAttribute('aria-selected', String(!method)); $('tabMethod').setAttribute('aria-selected', String(method));
    if (!method) queue();
  }
  const say = text => { $('shareNote').textContent = text; };
  function takeSettings(text) {
    try {
      const file = G.importSettings(text);
      $('settingsName').value = file.name;
      change(file.settings);
      say(file.name ? 'Now using “' + file.name + '”.' : 'Settings loaded.');
      $('importBox').hidden = true; $('openImport').setAttribute('aria-expanded', 'false');
    } catch (error) { say(error.message); }
  }

  buildFields();
  $('settingsName').value = typeof saved.name === 'string' ? saved.name : '';
  $('settingsName').addEventListener('input', () => { save(); showSettings(); });
  $('copySettings').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('json').textContent); say('Copied. Paste it in a message or a file.'); }
    catch (_) { getSelection().selectAllChildren($('json')); say('Couldn’t copy by itself. The text below is selected, so copy it from there.'); }
  });
  $('downloadSettings').hidden = Boolean(window.CROSSCHECK_LAB_PREVIEW);
  $('downloadSettings').addEventListener('click', () => {
    const link = el('a'), name = $('settingsName').value.trim().toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    link.href = URL.createObjectURL(new Blob([$('json').textContent + '\n'], { type: 'application/json' }));
    link.download = 'crosscheck-grading' + (name ? '-' + name : '') + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    say('Downloaded ' + link.download + '.');
  });
  $('openImport').addEventListener('click', () => { $('importBox').hidden = !$('importBox').hidden; $('openImport').setAttribute('aria-expanded', String(!$('importBox').hidden)); });
  $('importSettings').addEventListener('click', () => takeSettings($('importText').value));
  $('importFile').addEventListener('change', async event => { const file = event.target.files[0]; if (file) takeSettings(await file.text()); event.target.value = ''; });
  root.querySelectorAll('[data-source]').forEach(button => button.addEventListener('click', () => {
    source = button.dataset.source;
    if (source === 'mine' && window.CROSSCHECK_LAB_PREVIEW) notice = 'Your own games load here once this page is on the website. This preview can’t reach them.';
    else if (source === 'mine' && !mine.length) void loadMine();
    queue();
  }));
  root.querySelectorAll('[data-show]').forEach(button => button.addEventListener('click', () => { show = button.dataset.show; pressed('show', show); queue(); }));
  root.querySelectorAll('[data-who]').forEach(button => button.addEventListener('click', () => { who = button.dataset.who; pressed('who', who); queue(); }));
  $('compare').addEventListener('click', compare);
  $('moreGames').addEventListener('click', () => void loadMine());
  $('exactPoints').addEventListener('click', () => void workOutPoints());
  TRY.forEach((id, at) => {
    if (typeof saved.position?.[at] === 'string') $(id).value = saved.position[at];
    $(id).addEventListener('input', () => { save(); showTry(); });
  });
  $('tabTune').addEventListener('click', () => { if (!app) history.replaceState(null, '', '#calculator'); tab('tune'); });
  $('tabMethod').addEventListener('click', () => { if (!app) history.replaceState(null, '', '#method'); tab('method'); });
  if (!app) {
    addEventListener('hashchange', () => tab(location.hash === '#method' ? 'method' : 'tune'));
    if (location.hash === '#method') tab('method');
  }
  new ResizeObserver(queue).observe($('curve'));

  if (app) {
    render();
    return {
      // Opening it again: the game that is open comes first.
      refresh() { source = app.current() ? 'game' : 'every'; tab('tune'); queue(); },
      set(value, name = '') { settings = G.normalize(value); $('settingsName').value = name; queue(); }
    };
  }
  const expand = list => list.map(game => ({ ...game, turns: game.turns.map(turn => ({ ...turn,
    moves: turn.moves.map(([name, score, win, equity, points, position]) => ({ name, position, score, win, equity, points, exact: true })) })) }));
  (window.CROSSCHECK_LAB_PREVIEW ? Promise.resolve(window.CROSSCHECK_LAB_PREVIEW) : fetch('grading-samples.json').then(response => {
    if (!response.ok) throw new Error();
    return response.json();
  })).then(list => { samples = expand(list); }).catch(() => { notice = 'The sample games didn’t load. Reload to try again.'; }).finally(queue);
  render();
} };
