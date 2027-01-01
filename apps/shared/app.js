/* Runs the review page inside the phone apps. The page keeps calling /api/crossplay/...; this file answers
   those calls on the device, or through the website when the person syncs their website account.
   The NYT session stays in the app's own cookie store: the native side attaches it, and no script sees it. */
(() => {
  'use strict';
  const config = window.CROSSCHECK_APP_CONFIG;
  const Data = window.CrosscheckGameData;
  const API = '/api/crossplay/';

  // ── Native bridge ──────────────────────────────────────────────────────
  const waiting = new Map();
  let nextCall = 0;
  function native(name, args = {}) {
    return new Promise((resolve, reject) => {
      const id = ++nextCall;
      waiting.set(id, { resolve, reject });
      const message = JSON.stringify({ id, name, args });
      if (window.CrosscheckNative) window.CrosscheckNative.post(message);
      else window.webkit.messageHandlers.crosscheck.postMessage(message);
    });
  }
  window.CrosscheckBridge = {
    settle(id, ok, value) {
      const call = waiting.get(id);
      waiting.delete(id);
      if (ok) call?.resolve(value);
      else call?.reject(Object.assign(new Error(value?.message || 'The app could not finish that.'), { code: value?.code }));
    },
    // The Android back button. Returns false when there is nothing left to go back to.
    back() {
      if (window.CrossplayPuzzlePage?.back()) return true;
      if (document.body.classList.contains('game-open')) { window.closeGame(); return true; }
      if (!/\/(index\.html)?$/.test(location.pathname)) { location.href = './'; return true; }
      return false;
    },
    // A tapped notification.
    async open(id) {
      if (onReviewPage()) {
        while (entryStarting) await pause(100);
        void openGameBehindEntry(id);
      } else location.href = './?review=' + encodeURIComponent(id);
    },
    check: ask => void checkForGames(ask),
    // Android is about to stop the work or this page.
    save() { if (typeof window.flushAllAnalysis === 'function') window.flushAllAnalysis(); }
  };

  // ── Storage on the device ──────────────────────────────────────────────
  const opening = new Promise((resolve, reject) => {
    const request = indexedDB.open('crosscheck', 1);
    request.onupgradeneeded = () => request.result.createObjectStore('data');
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  async function transact(mode, run) {
    const db = await opening;
    return new Promise((resolve, reject) => {
      const transaction = db.transaction('data', mode);
      const request = run(transaction.objectStore('data'));
      transaction.oncomplete = () => resolve(request?.result);
      transaction.onerror = transaction.onabort = () => reject(transaction.error);
    });
  }
  const store = {
    get: key => transact('readonly', data => data.get(key)),
    set: (key, value) => transact('readwrite', data => data.put(value, key)),
    remove: key => transact('readwrite', data => data.delete(key)),
    keys: prefix => transact('readonly', data => data.getAllKeys(IDBKeyRange.bound(prefix, prefix + '\uffff')))
  };
  let writes = Promise.resolve();
  // Read-then-write updates run one at a time so that parallel saves cannot drop each other's turns.
  function update(key, change) {
    const next = writes.then(async () => {
      const value = change(await store.get(key));
      if (value === undefined) await store.remove(key);
      else await store.set(key, value);
      return value;
    });
    writes = next.catch(() => {});
    return next;
  }
  function mergeAnalysis(saved, added) {
    const { analysis_version: version, ...fields } = added;
    return { ...saved, ...fields, version: version || saved?.version,
      turn_analyses: { ...saved?.turn_analyses, ...added.turn_analyses } };
  }
  // Two saves of one game: every turn either has, and a finished summary over an unfinished or missing one.
  function combineAnalysis(first, second) {
    if (!first || !second || first.version !== second.version) return first || second || null;
    const summary = field => second[field]?.state === 'done' && first[field]?.state !== 'done' ? second[field] : first[field] || second[field] || null;
    return { ...second, ...first, win_trend: summary('win_trend'), move_quality: summary('move_quality'),
      turn_analyses: { ...second.turn_analyses, ...first.turn_analyses } };
  }
  const analysisDone = analysis => analysis?.win_trend?.state === 'done' && analysis?.move_quality?.state === 'done';
  navigator.storage?.persist?.().catch(() => {});

  // ── NYT, straight from the phone ───────────────────────────────────────
  let promptedForSignIn = false;
  async function nytConnected() { return (await native('nyt.status')).connected; }
  async function nytSignIn() {
    if (!(await native('nyt.signIn', { url: config.nytSignInUrl })).connected) {
      throw Data.fail('NYT sign-in was closed before it finished.', 409);
    }
  }
  // A game that is still loading then fails instead of opening NYT's page again.
  async function nytSignOut() {
    promptedForSignIn = true;
    await native('nyt.signOut');
  }
  async function nyt(path) {
    const response = await native('nyt.get', { path });
    if ([401, 403].includes(response.status)) {
      // The session ran out: show NYT's own sign-in page once, then carry on where the person left off.
      if (promptedForSignIn) throw Data.fail('Your NYT session ended. Sign in to NYT again.', 401);
      promptedForSignIn = true;
      await nytSignIn();
      return nyt(path);
    }
    if (response.status === 404) throw Data.fail('Game not found', 404);
    if (response.status !== 200) throw Data.fail('NYT returned HTTP ' + response.status);
    return JSON.parse(response.body);
  }
  async function fetchMe() {
    const player = (await nyt('/svc/games/player')).player || {};
    if (!player.user_id) throw Data.fail('Your NYT session ended. Sign in to NYT again.', 401);
    const me = { user_id: player.user_id, username: player.username }, stats = Data.playerStats(player);
    if (stats) me.stats = stats;
    await store.set('nyt/me', me);
    return me;
  }
  const currentMe = async () => await store.get('nyt/me') || fetchMe();

  // ── The API, answered on the device ────────────────────────────────────
  let servedSavedGames = false;
  async function importGames(me) {
    const recent = Data.recentGames(await nyt('/svc/games/mp/subscribe/fallback'));
    // One at a time, so an ended session asks for sign-in once. The games matter more than the rating, but
    // an empty list can also mean that NYT no longer knows who is asking.
    const { stats } = await fetchMe().catch(error => { if (!recent.length) throw error; return me; });
    const prefix = 'nyt/' + me.user_id + '/';
    for (const game of recent) {
      if (game.game_status !== 'completed' || !Data.hasPlays(game)) continue;
      try { await store.set(prefix + 'review/' + game.id, Data.review(game, me.user_id)); }
      catch (_) { /* opening the game fetches it again and reports the reason */ }
    }
    const summaries = recent.map(game => Data.listGame(game, me.user_id));
    // NYT only lists recent games. Keep the older ones that this phone has already imported.
    const games = await update(prefix + 'games', saved => {
      const fresh = new Set(summaries.map(game => game.id));
      return [...Data.recordRatings(summaries, saved || [], stats), ...(saved || []).filter(game => !fresh.has(game.id) && game.status === 'completed')];
    });
    return { games, stats };
  }
  async function deviceApi(method, route, body) {
    if (route === 'status') return { configured: await nytConnected() };
    if (route === 'token' && method === 'PUT') {
      await nytSignIn();
      promptedForSignIn = false;
      return { configured: true, remembered: true, ...await fetchMe() };
    }
    if (route === 'token' && method === 'DELETE') {
      await nytSignOut();
      await store.remove('nyt/me');
      servedSavedGames = false;
      return { configured: false };
    }
    if (!await nytConnected()) throw Data.fail('Sign in to NYT first.', 409);
    const me = await currentMe();
    if (route === 'me') return me;
    const prefix = 'nyt/' + me.user_id + '/';
    if (route === 'games') {
      // The first list of a visit comes from storage, so games appear at once; the page then checks NYT.
      const saved = servedSavedGames ? null : await store.get(prefix + 'games');
      servedSavedGames = true;
      return saved ? { games: saved, stats: me.stats } : importGames(me);
    }
    const match = route.match(/^games\/([a-z0-9]{6,32})\/(review|analysis)$/);
    if (!match) throw Data.fail('Unknown endpoint', 404);
    const [, id, kind] = match, analysisKey = prefix + 'analysis/' + id;
    if (kind === 'analysis') {
      if (method === 'DELETE') { await update(analysisKey, () => null); return { cleared: true }; }
      await update(analysisKey, saved => mergeAnalysis(saved, body));
      await store.remove(prefix + 'carried/' + id);
      return { saved: true, analysis_version: body.analysis_version };
    }
    let review = await store.get(prefix + 'review/' + id);
    if (!review) {
      review = Data.review(await nyt('/svc/games/mp/game/' + id), me.user_id);
      await store.set(prefix + 'review/' + id, review);
    }
    return { ...review, stored_analysis: await store.get(analysisKey) || null };
  }

  // ── The API, through the website account ───────────────────────────────
  const offline = error => error?.code === 'offline';
  const syncedUser = () => config.webOrigin && window.CrossplayAuth.getSession()?.user;
  async function web(method, route, headers, body, nytSession = false) {
    const response = await native('web.request', {
      origin: config.webOrigin, method, path: API + route, nytSession,
      headers, body: body === undefined ? null : JSON.stringify(body)
    });
    let data = {};
    try { data = JSON.parse(response.body); } catch (_) { /* reported by status below */ }
    if (response.status >= 400) throw Data.fail(data.error || 'Request failed (' + response.status + ')', response.status);
    return data;
  }
  // The website asks for a cookie only once, here: the phone hands over the session it already has.
  const shareNytSession = headers => web('PUT', 'token', headers, { remember: true }, true);

  // Analysis that the website still needs waits here, one record per game, until it has been sent.
  const UPLOAD_CHARACTERS = 1000000, UPLOAD_TURNS = 400;  // the website accepts 2 MB and 1024 turns at a time
  const waitingKey = (user, id) => 'web/' + user.id + '/waiting/' + id;
  const waitToSend = (user, id, body) => update(waitingKey(user, id), saved => ({ ...saved, ...body,
    turn_analyses: { ...saved?.turn_analyses, ...body.turn_analyses }, stamp: Date.now() + ':' + Math.random() }));
  async function sendAnalysis(headers, id, { stamp, turn_analyses: turns = {}, ...summary }) {
    let part = {}, size = 0;
    const send = rest => web('PUT', 'games/' + id + '/analysis', headers,
      { analysis_version: summary.analysis_version, turn_analyses: part, ...rest });
    for (const [key, result] of Object.entries(turns)) {
      const length = key.length + JSON.stringify(result).length;
      if (size && (size + length > UPLOAD_CHARACTERS || Object.keys(part).length >= UPLOAD_TURNS)) {
        await send();
        part = {}; size = 0;
      }
      part[key] = result; size += length;
    }
    await send(summary);
  }
  let sending = null;
  function sendWaitingAnalysis(user, headers) {
    return sending ||= (async () => {
      // Builds up to 11 kept every game in one record.
      const old = await store.get('web/' + user.id + '/waiting');
      for (const [id, body] of Object.entries(old || {})) await waitToSend(user, id, body);
      if (old) await store.remove('web/' + user.id + '/waiting');
      const prefix = waitingKey(user, '');
      // More can arrive while a game is being sent.
      for (let keys; (keys = await store.keys(prefix)).length;) {
        for (const key of keys) {
          const body = await store.get(key);
          if (!body) continue;
          try { await sendAnalysis(headers, key.slice(prefix.length), body); }
          catch (error) {
            // The website will never take these, so they must not hold up the other games.
            if (![400, 404, 413].includes(error.status)) throw error;
          }
          await update(key, saved => saved?.stamp === body.stamp ? undefined : saved);
        }
      }
    })().finally(() => { sending = null; });
  }

  // Analysis made before the person synced is stored under their NYT account. It joins the website's copy once.
  async function deviceCopies(id) {
    return (await store.keys('nyt/')).filter(key => key.endsWith('/analysis/' + id));
  }
  const carriedKey = analysisKey => analysisKey.replace('/analysis/', '/carried/');
  const markCarried = async (user, copies) => { for (const key of copies) await store.set(carriedKey(key), user.id); };
  async function carryOver(user, id, review) {
    const remote = review.stored_analysis;
    let combined = remote;
    const copies = [];
    for (const key of await deviceCopies(id)) {
      if (await store.get(carriedKey(key)) === user.id) continue;
      const [device, copy] = [await store.get(key), await store.get(key.replace('/analysis/', '/review/'))];
      // The phone may hold the opponent's side of this game, from another NYT account.
      const sides = game => JSON.stringify((game?.turns || []).map(turn => [Boolean(turn.mine), turn.action]));
      if (sides(copy) !== sides(review)) continue;
      copies.push(key);
      if (device?.version === ANALYSIS_VERSION) combined = combineAnalysis(combined, device);
    }
    if (!copies.length) return remote;
    const body = { analysis_version: ANALYSIS_VERSION, turn_analyses: Object.fromEntries(
      Object.entries(combined?.turn_analyses || {}).filter(([key]) => !remote?.turn_analyses?.[key])) };
    for (const field of ['win_trend', 'move_quality']) {
      if (combined?.[field]?.state === 'done' && remote?.[field]?.state !== 'done') body[field] = combined[field];
    }
    if (Object.keys(body.turn_analyses).length || body.win_trend || body.move_quality) await waitToSend(user, id, body);
    await markCarried(user, copies);
    return combined;
  }
  let carrying = null;
  // The page loads games as it gets to them. This brings over every game on the phone right after a sync.
  function carryOverAll(user, headers) {
    return carrying ||= (async () => {
      const ids = new Set();
      for (const key of await store.keys('nyt/')) {
        const id = key.match(/\/analysis\/([a-z0-9]+)$/)?.[1];
        if (id && await store.get(carriedKey(key)) !== user.id && await store.get(key)) ids.add(id);
      }
      for (const id of ids) {
        try { await webReview(user, id, headers); }
        catch (error) { if (![403, 404].includes(error.status)) throw error; }
      }
    })().catch(error => { carrying = null; throw error; });
  }
  async function webWithSession(method, route, headers, body) {
    try { return await web(method, route, headers, body); }
    catch (error) {
      if (![401, 409].includes(error.status) || !/NYT/.test(error.message) || !await nytConnected()) throw error;
      await shareNytSession(headers);
      return web(method, route, headers, body);
    }
  }
  const clears = new Map();  // how often each game's analysis was cleared, so an older answer cannot bring it back
  async function webReview(user, id, headers) {
    const prefix = 'web/' + user.id + '/', route = 'games/' + id + '/review', cleared = clears.get(id);
    const result = await webWithSession('GET', route, headers);
    const known = await carryOver(user, id, result);
    const analysis = await update(prefix + 'analysis/' + id, saved =>
      clears.get(id) === cleared ? combineAnalysis(known, saved) : saved || null);
    await update(prefix + 'response/' + route, saved =>
      clears.get(id) === cleared ? {...result,stored_analysis:null} : saved);
    void sendWaitingAnalysis(user, headers).catch(() => {});
    return { ...result, stored_analysis: analysis };
  }
  // Asks the website for newer analysis of a game that was opened from storage. The game on screen goes first.
  const refreshing = new Map();
  let refreshTurn = Promise.resolve();
  function refreshAnalysis(id, load, shown) {
    const run = async () => {
      const { stored_analysis: latest } = await load();
      const known = shown?.turn_analyses || {};
      if (Object.keys(latest?.turn_analyses || {}).some(key => !known[key])) await takeOverAnalysis(id, latest);
    };
    if (refreshing.has(id)) return;
    const work = activeGameId === id ? run() : refreshTurn = refreshTurn.then(run).catch(() => {});
    refreshing.set(id, work.catch(() => {}).finally(() => refreshing.delete(id)));
  }
  async function webApi(user, method, route, headers, body) {
    const prefix = 'web/' + user.id + '/';
    if (route === 'token') {
      if (method === 'PUT') { await nytSignIn(); promptedForSignIn = false; return shareNytSession(headers); }
      const result = await web(method, route, headers);
      await nytSignOut();
      return result;
    }
    const job = route.match(/^games\/([a-z0-9]{6,32})\/analysis-job\?/);
    if (job && method === 'GET') {
      const id = job[1], cleared = clears.get(id);
      const result = await web(method,route,headers);
      if (clears.get(id) !== cleared) return {state:'idle'};
      if (result.stored_analysis) {
        await update(prefix + 'analysis/' + id, saved =>
          clears.get(id) === cleared ? combineAnalysis(result.stored_analysis,saved) : saved);
      }
      if (result.state !== 'running') {
        await update(prefix + 'response/games/' + id + '/review', saved =>
          clears.get(id) === cleared && saved ? {...saved,hosted_analysis:undefined} : saved);
      }
      return clears.get(id) === cleared ? result : {state:'idle'};
    }
    // What the website has now, for a game this phone would otherwise open from storage.
    const latest = method === 'GET' && route.match(/^games\/([a-z0-9]{6,32})\/latest$/);
    if (latest) return webReview(user, latest[1], headers);
    const match = route.match(/^games\/([a-z0-9]{6,32})\/(review|analysis)$/);
    const analysisKey = match && prefix + 'analysis/' + match[1];
    if (match?.[2] === 'analysis' && method === 'PUT') {
      await update(analysisKey, saved => mergeAnalysis(saved, body));
      try { return await web(method, route, headers, body); }
      catch (error) {
        if ([400, 404, 413].includes(error.status)) throw error;
        await waitToSend(user, match[1], body);
        if (!offline(error)) throw error;
        return { saved: true };
      }
    }
    if (match?.[2] === 'analysis') {
      // Cleared analysis must not come back from what this phone still had to send.
      await markCarried(user, await deviceCopies(match[1]));
      await store.remove(waitingKey(user, match[1]));
      await sending?.catch(() => {});
      const result = await web(method, route, headers);
      clears.set(match[1], (clears.get(match[1]) || 0) + 1);
      await update(analysisKey, () => null);
      await update(prefix + 'response/games/' + match[1] + '/review', saved =>
        saved ? {...saved,hosted_analysis:undefined} : saved);
      return result;
    }
    const cacheKey = prefix + 'response/' + route;
    if (match) {
      // A finished game never changes, so one this phone has opened before comes from storage at once.
      const [saved, analysis] = [await store.get(cacheKey), await store.get(analysisKey)];
      if (saved) {
        if (!saved.hosted_analysis && !analysisDone(analysis)) {
          const passive = {...headers};
          delete passive['X-Crosscheck-Workers'];
          void refreshAnalysis(match[1], () => webReview(user, match[1], passive), analysis);
        }
        return { ...saved, stored_analysis: analysis || null };
      }
      return webReview(user, match[1], headers);
    }
    try {
      const result = await webWithSession(method, route, headers, body);
      if (route === 'status' && result.authenticated && !result.configured && await nytConnected()) {
        await shareNytSession(headers);
        result.configured = true;
      }
      if (method === 'GET') await store.set(cacheKey, result);
      void sendWaitingAnalysis(user, headers).catch(() => {});
      if (route === 'games') void carryOverAll(user, headers).catch(() => {});
      return result;
    } catch (error) {
      if (!offline(error) || method !== 'GET') throw error;
      const saved = await store.get(cacheKey);
      if (!saved) throw error;
      return saved;
    }
  }

  const pageFetch = window.fetch.bind(window);
  window.fetch = async (resource, options = {}) => {
    if (typeof resource !== 'string' || !resource.startsWith(API)) return pageFetch(resource, options);
    const method = options.method || 'GET', route = resource.slice(API.length);
    const body = options.body ? JSON.parse(options.body) : undefined;
    const respond = (value, status = 200) => new Response(JSON.stringify(value), { status, headers: { 'Content-Type': 'application/json' } });
    try {
      const user = syncedUser();
      const headers = {};
      if (options.headers?.Authorization) headers.Authorization = options.headers.Authorization;
      if (options.headers?.['X-Crosscheck-Workers']) headers['X-Crosscheck-Workers'] = options.headers['X-Crosscheck-Workers'];
      return respond(user ? await webApi(user, method, route, headers, body) : await deviceApi(method, route, body));
    } catch (error) {
      return respond({ error: offline(error) ? 'You are offline. Saved games still work.' : error.message }, error.status || 503);
    }
  };

  // ── Fit the page to the app ────────────────────────────────────────────
  const wording = text => String(text)
    .replace(/Not connected\. Paste your NYT-S cookie to load games\./, 'Sign in to NYT to load your games.')
    .replace(/Connect your NYT cookie/g, 'Sign in to NYT')
    .replace(/(Saved )?(NYT )?cookie could not be used/g, 'NYT sign-in needs attention')
    .replace(/Cookie forgotten for this browser\./, 'Signed out of NYT. Your saved games stay on this phone.')
    .replace(/NYT cookie forgotten\./, 'Signed out of NYT.').replace(/NYT cookie/g, 'NYT session');

  function setUpAccount() {
    const form = document.getElementById('cookieForm');
    if (!form) return;
    const actions = document.querySelector('.account-actions');
    const button = (id, text, onClick) => {
      const node = Object.assign(document.createElement('button'), { id, type: 'button', textContent: text });
      node.addEventListener('click', onClick);
      actions.prepend(node);
      return node;
    };
    if (config.webOrigin) {
      const sync = button('appSyncButton', 'Sync with website', () => changeAuthAfterSaving(async () => {
        await window.CrossplayAuth.signInWithGoogle();
        location.reload();
      }, false));
      sync.classList.toggle('hidden', Boolean(syncedUser()));
      // On the sign-in screen (showEntry in index.html).
      sync.dataset.entryText = 'Continue with Google';
      sync.dataset.entryHint = 'Use Google if you already have games on the Crosscheck website.';
      window.gameShareUrl = token => { const url = new URL('/', config.webOrigin); url.searchParams.set('game', token); return url; };
    }
    const signIn = button('appNytButton', 'Sign in to NYT', () => {
      document.getElementById('cookieInput').value = 'in-app-sign-in';
      form.requestSubmit();
    });
    document.getElementById('forgetButton').textContent = 'Sign out of NYT';
    document.body.classList.toggle('app-device-only', !syncedUser());
    const showConnection = window.setConnection;
    window.setConnection = (message, state) => {
      showConnection(wording(message), state);
      signIn.classList.toggle('hidden', state === 'connected');
    };
    const state = document.getElementById('connectionState');
    state.textContent = wording(state.textContent);
    signIn.classList.toggle('hidden', state.classList.contains('connected'));
  }

  function setUpAuth() {
    const auth = window.CrossplayAuth;
    if (!auth) return;
    const accessToken = auth.accessToken, signIn = auth.signInWithGoogle;
    // Saved games must open without a connection, when the website sign-in cannot be renewed.
    auth.accessToken = async force => {
      try { return await accessToken(force); }
      catch (error) { if (auth.getSession()) return 'offline'; throw error; }
    };
    auth.signInWithGoogle = () => signIn({
      redirectTo: config.webOrigin + '/app-sign-in.html',
      open: async url => (await native('auth.open', { url })).url
    });
  }

  function setUpEngine() {
    const bag = window.CrossplayBagEmptying;
    if (!bag) return;
    // Browser tabs on phones are held to two engines. The app has more memory to work with.
    const budget = bag.browserWorkerBudget;
    bag.browserWorkerBudget = () => navigator.hardwareConcurrency >= 8 && (navigator.deviceMemory || 0) >= 8 ? 3 : budget();
  }

  // ── Finished games while the app is closed ─────────────────────────────
  // Android runs this page, on screen or not, to look for finished games and analyze them (Background.java).
  const STALLED_MS = 30 * 1000;
  const pause = time => new Promise(resolve => setTimeout(resolve, time));
  const onReviewPage = () => typeof gameAnalysisProgress === 'function';
  let checking = false, asked = false, movedAt = 0, latestAsk = 0;
  async function checkForGames(ask = 0) {
    latestAsk = ask;
    asked = true;  // also when an earlier check was frozen halfway
    if (checking) return;
    if (!onReviewPage()) { void native('app.checked', { ask, done: true, refined: true, failed: 'page' }).catch(() => {}); return; }
    checking = true;
    let listed = false, retries = 0, answering = ask;
    try {
      while (entryStarting) await pause(250);
      for (;;) {
        if (asked) {
          asked = false;
          answering = latestAsk;
          retries = 0;
          listed = Boolean(nytConfigured && !manualRefreshState && await loadGames({ refresh: true, background: true, recheck: true }));
          movedAt = Date.now();
          if (listed) await tellAboutGames();
        }
        const work = remainingWork();
        if (work.busy) movedAt = Date.now();
        else if (work.broken && retries < 2) {
          retries++;
          movedAt = Date.now();
          await recalculateFailedGames();
          await pause(3000);
          continue;
        }
        const stalled = Date.now() - movedAt > STALLED_MS;
        const done = !work.left || stalled, refined = done && !work.busy;
        // Android tries again later unless the list came from NYT and every new game is analyzed.
        const failed = !listed ? 'list' : work.unread ? 'analysis' : null;
        if (done) {
          await tellAboutGames();
          flushAllAnalysis();
          await analysisSaveQueue;
        }
        await native('app.checked', { ask: answering, done, refined, failed });
        if (refined && !asked) break;
        await pause(3000);
      }
    } catch (_) { void native('app.checked', { ask: latestAsk, done: true, refined: true, failed: 'page' }).catch(() => {}); }
    finally {
      checking = false;
      promptedForSignIn = false;  // nobody saw NYT's page if the session ended during the check
    }
  }
  function remainingWork() {
    const queue = reviewQueue, finished = games.filter(game => game.status === 'completed');
    const waiting = finished.filter(gameIsNew).map(game => gameAnalysisProgress(game.id)?.kind).filter(kind => kind !== 'done' && kind !== 'paused');
    return { unread: waiting.length > 0, broken: waiting.includes('error'), busy: Boolean(queue && (queue.running || queue.loading.size || finishingGames.size)),
      left: finished.some(game => ['queued', 'running'].includes(gameAnalysisProgress(game.id)?.kind)) };
  }
  // One notification for each new game: that it finished, and in its place that its analysis is ready. Android's own
  // check often reports a finished game first, and it leaves out what it has shown. It works the same while the app is open.
  const noticeText = game => {
    const score = game.my_score + '–' + game.opponent_score;
    return { win: 'You won ' + score, loss: 'You lost ' + score, draw: 'Draw ' + score }[gameResult(game).kind] || 'See how you played';
  };
  let telling = Promise.resolve(), reported = null, heldBack = 0;
  function tellAboutGames() {
    return telling = telling.then(async () => {
      if (viewingSharedGame) return;
      if (games !== reported && games.length) {
        const told = await store.get('told') || [], list = games;
        const listed = list.filter(game => game.status === 'completed').map(game => ({ id: game.id, opponent: game.opponent || '',
          fresh: gameIsNew(game) && !told.includes(game.id), analyzed: gameAnalysisProgress(game.id)?.kind === 'done' }));
        // The website may have analyzed the game already. On screen, give that a moment to load, so it is told once.
        const unread = listed.some(({ id, fresh }) => fresh && reviewQueue && !reviewQueue.contexts.has(id) && !reviewQueue.errors.has(id));
        if (unread && !checking && !document.hidden && heldBack++ < 2) return;
        heldBack = 0;
        await native('app.listed', { games: listed });
        reported = list;
      }
      const ready = games.filter(game => gameIsNew(game) && gameAnalysisProgress(game.id)?.kind === 'done');
      if (!ready.length) return;
      const told = await store.get('told') || [];
      for (const game of ready) {
        if (told.includes(game.id)) continue;
        told.push(game.id);
        await store.set('told', told.slice(-500));
        await native('app.notify', { id: game.id, title: 'Analysis ready' + (game.opponent ? ': ' + game.opponent : ''), text: noticeText(game) });
      }
    }).catch(() => {});
  }
  // How the last background check ended, when it wasn't simply done (Background.java).
  const NOTES = { working: 'analyzing', paused: 'Android paused the analysis', offline: 'no connection', session: 'sign in to NYT again',
    nyt: 'NYT didn’t answer', list: 'games didn’t load, will retry', analysis: 'analysis didn’t finish, will retry', page: 'didn’t finish, will retry' };
  async function setUpNotices() {
    if (!onReviewPage()) return;
    let notices;
    try { notices = await native('app.notices'); }
    catch (_) { return; }  // the iPhone app has no background checks
    const button = Object.assign(document.createElement('button'), { id: 'appNoticesButton', type: 'button' });
    const detail = Object.assign(document.createElement('span'), { id: 'appNoticesDetail', className: 'account-detail' });
    const clock = at => new Date(at).toLocaleString([], new Date(at).toDateString() === new Date().toDateString()
      ? { hour: 'numeric', minute: '2-digit' } : { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
    const count = (number, what) => number + ' ' + what + (number === 1 ? '' : 's');
    // What each of the last checks found, newest first, to see why a game was missed. And a notification to try out.
    const record = Object.assign(document.createElement('details'), { id: 'appNoticesRecord', className: 'account-detail' });
    const lines = document.createElement('ul');
    const test = Object.assign(document.createElement('button'), { id: 'appNoticesTest', type: 'button', textContent: 'Test notification' });
    test.addEventListener('click', () => void native('app.notices', { test: true }));
    record.append(Object.assign(document.createElement('summary'), { textContent: 'Recent checks' }), lines, test);
    const entry = ({ at, by, note, games: listed, fresh }) => clock(at) + ' · ' + (by === 'sent' ? 'notified about ' + count(fresh, 'game') :
      note === 'session' ? 'NYT sign-in on this phone ended' : NOTES[note] || (listed < 0 ? 'asked the website' :
        count(listed, 'finished game') + ', ' + (fresh || 'none') + ' new'));
    const show = ({ on, checked, note, restricted, log = [] }) => {
      const last = log.find(item => item.by === 'check'), found = last && !last.note && last.games >= 0;
      detail.textContent = !on ? '' : restricted ? 'Android restricts this app’s battery use, so checks can’t run' :
        !checked ? 'No background check yet' : 'Last check ' + clock(checked) +
          (NOTES[note] ? ' · ' + NOTES[note] : found ? ' · ' + (last.fresh ? count(last.fresh, 'new game') : 'no new games') : '');
      record.hidden = !on;
      lines.replaceChildren(...log.map(item => Object.assign(document.createElement('li'), { textContent: entry(item) })));
      button.textContent = 'Notifications: ' + (on ? 'on' : 'off');
      button.setAttribute('aria-pressed', String(on));
    };
    show(notices);
    button.addEventListener('click', async () => show(await native('app.notices', { on: button.getAttribute('aria-pressed') !== 'true' })));
    document.querySelector('.account-actions').append(button, detail, record);
    document.getElementById('accountSettingsButton').addEventListener('click', async () => show(await native('app.notices')));
    setInterval(() => void tellAboutGames(), 5000);
    // Once a game is open, its notification has nothing left to say.
    const markOpened = window.markGameOpened;
    window.markGameOpened = id => { markOpened(id); void native('app.opened', { id }).catch(() => {}); };
    // Android asks for permission once, when there are games to notify about.
    const first = setInterval(async () => {
      if (document.hidden || entryStarting || !games.length) return;
      clearInterval(first);
      show(await native('app.notices', { ask: true }));
    }, 1000);
  }

  function shareAppearance() {
    let last = '';
    const send = () => {
      const color = getComputedStyle(document.body).backgroundColor;
      if (color !== last) { last = color; void native('app.background', { color }).catch(() => {}); }
    };
    const watch = new MutationObserver(send);
    for (const node of [document.documentElement, document.body]) watch.observe(node, { attributes: true });
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', send);
    send();
  }

  navigator.clipboard && (navigator.clipboard.writeText = text => native('app.copy', { text }));
  const style = document.createElement('style');
  style.textContent = '#cookieForm, .app-device-only .share-details { display: none !important; }' +
    '#appNoticesRecord ul { margin: 4px 0 8px; padding: 0; list-style: none; line-height: 1.6; }';
  document.head.append(style);
  document.addEventListener('DOMContentLoaded', () => { setUpAuth(); setUpEngine(); setUpAccount(); shareAppearance(); void setUpNotices(); });

  // Pressing Refresh or Recalculate is also asking to sign in again if the NYT session has ended.
  document.addEventListener('click', event => {
    if (event.target.closest?.('#refreshButton, #refreshBubble')) promptedForSignIn = false;
  }, true);

  // While the phone charges, stay on until every game is analyzed and refined.
  setInterval(() => {
    const busy = typeof reviewQueue !== 'undefined' && Boolean(reviewQueue?.running || finishingGames.size);
    void native('app.keepAwake', { on: busy }).catch(() => {});
  }, 20000);
  if (location.hash === '#background') document.addEventListener('DOMContentLoaded', () => void checkForGames());
})();
