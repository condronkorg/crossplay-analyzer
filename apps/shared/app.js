/* Runs the review page inside the phone apps. The page keeps calling /api/crossplay/...; this file answers
   those calls on the device, or through the website when the person syncs their website account.
   The NYT session stays in the app's own cookie store: the native side attaches it, and no script sees it. */
(() => {
  'use strict';
  const config = window.CROSSCHECK_APP_CONFIG;
  const Data = window.CrosscheckGameData;
  const API = '/api/crossplay/';
  const RESUME_REFRESH_MS = 10 * 60 * 1000;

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
      if (document.body.classList.contains('game-open')) { window.closeGame(); return true; }
      if (!/\/(index\.html)?$/.test(location.pathname)) { location.href = './'; return true; }
      return false;
    }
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
    remove: key => transact('readwrite', data => data.delete(key))
  };
  let writes = Promise.resolve();
  // Read-then-write updates run one at a time so that parallel saves cannot drop each other's turns.
  function update(key, change) {
    const next = writes.then(async () => {
      const value = change(await store.get(key));
      await store.set(key, value);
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
    const me = { user_id: player.user_id, username: player.username };
    await store.set('nyt/me', me);
    return me;
  }
  const currentMe = async () => await store.get('nyt/me') || fetchMe();

  // ── The API, answered on the device ────────────────────────────────────
  let servedSavedGames = false;
  async function importGames(me) {
    const recent = Data.recentGames(await nyt('/svc/games/mp/subscribe/fallback'));
    const prefix = 'nyt/' + me.user_id + '/';
    for (const game of recent) {
      if (game.game_status !== 'completed' || !Data.hasPlays(game)) continue;
      try { await store.set(prefix + 'review/' + game.id, Data.review(game, me.user_id)); }
      catch (_) { /* opening the game fetches it again and reports the reason */ }
    }
    const summaries = recent.map(game => Data.summarize(game, me.user_id));
    // NYT only lists recent games. Keep the older ones that this phone has already imported.
    return update(prefix + 'games', saved => {
      const fresh = new Set(summaries.map(game => game.id));
      return [...summaries, ...(saved || []).filter(game => !fresh.has(game.id) && game.status === 'completed')];
    });
  }
  async function deviceApi(method, route, body) {
    if (route === 'status') return { configured: await nytConnected() };
    if (route === 'token' && method === 'PUT') {
      await nytSignIn();
      return { configured: true, remembered: true, ...await fetchMe() };
    }
    if (route === 'token' && method === 'DELETE') {
      await native('nyt.signOut');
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
      return { games: saved || await importGames(me) };
    }
    const match = route.match(/^games\/([a-z0-9]{6,32})\/(review|analysis)$/);
    if (!match) throw Data.fail('Unknown endpoint', 404);
    const [, id, kind] = match, analysisKey = prefix + 'analysis/' + id;
    if (kind === 'analysis') {
      if (method === 'DELETE') { await update(analysisKey, () => null); return { cleared: true }; }
      await update(analysisKey, saved => mergeAnalysis(saved, body));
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
  async function sendWaitingAnalysis(user, headers) {
    const key = 'web/' + user.id + '/waiting';
    for (const [id, body] of Object.entries(await store.get(key) || {})) {
      await web('PUT', 'games/' + id + '/analysis', headers, body);
      await update(key, saved => { const { [id]: sent, ...rest } = saved || {}; return rest; });
    }
  }
  async function webApi(user, method, route, headers, body) {
    const prefix = 'web/' + user.id + '/';
    if (route === 'token') {
      if (method === 'PUT') { await nytSignIn(); return shareNytSession(headers); }
      const result = await web(method, route, headers);
      await native('nyt.signOut');
      return result;
    }
    const match = route.match(/^games\/([a-z0-9]{6,32})\/(review|analysis)$/);
    const analysisKey = match && prefix + 'analysis/' + match[1];
    if (match?.[2] === 'analysis' && method === 'PUT') {
      await update(analysisKey, saved => mergeAnalysis(saved, body));
      try { return await web(method, route, headers, body); }
      catch (error) {
        if (!offline(error)) throw error;
        await update(prefix + 'waiting', saved => {
          const earlier = saved?.[match[1]];
          return { ...saved, [match[1]]: { ...earlier, ...body, turn_analyses: { ...earlier?.turn_analyses, ...body.turn_analyses } } };
        });
        return { saved: true };
      }
    }
    if (match?.[2] === 'analysis') {
      const result = await web(method, route, headers);
      await update(analysisKey, () => null);
      return result;
    }
    const cacheKey = prefix + 'response/' + route;
    if (match) {
      // A finished game never changes, so a fully analyzed one opens from storage.
      const [saved, analysis] = [await store.get(cacheKey), await store.get(analysisKey)];
      if (saved && analysisDone(analysis)) return { ...saved, stored_analysis: analysis };
    }
    try {
      let result;
      try { result = await web(method, route, headers, body); }
      catch (error) {
        if (![401, 409].includes(error.status) || !/NYT/.test(error.message) || !await nytConnected()) throw error;
        await shareNytSession(headers);
        result = await web(method, route, headers, body);
      }
      if (route === 'status' && result.authenticated && !result.configured && await nytConnected()) {
        await shareNytSession(headers);
        result.configured = true;
      }
      if (match) {
        const analysis = await update(analysisKey, saved => {
          const remote = result.stored_analysis;
          return remote ? { ...saved, ...remote, turn_analyses: { ...saved?.turn_analyses, ...remote.turn_analyses } } : saved || null;
        });
        await store.set(cacheKey, { ...result, stored_analysis: null });
        return { ...result, stored_analysis: analysis };
      }
      if (method === 'GET') await store.set(cacheKey, result);
      void sendWaitingAnalysis(user, headers).catch(() => {});
      return result;
    } catch (error) {
      if (!offline(error) || method !== 'GET') throw error;
      const saved = await store.get(cacheKey);
      if (!saved) throw error;
      return match ? { ...saved, stored_analysis: await store.get(analysisKey) || null } : saved;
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
      return respond(user ? await webApi(user, method, route, headers, body) : await deviceApi(method, route, body));
    } catch (error) {
      return respond({ error: offline(error) ? 'You are offline. Saved games still work.' : error.message }, error.status || 503);
    }
  };

  // ── Fit the page to the app ────────────────────────────────────────────
  const wording = text => String(text)
    .replace(/Not connected\. Paste your NYT-S cookie to load games\./, 'Sign in to NYT to load your games.')
    .replace(/Connect your NYT cookie/g, 'Sign in to NYT').replace(/NYT cookie connected/g, 'NYT connected')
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
  style.textContent = '#cookieForm, .app-device-only .share-details { display: none !important; }';
  document.head.append(style);
  document.addEventListener('DOMContentLoaded', () => { setUpAuth(); setUpEngine(); setUpAccount(); shareAppearance(); });

  // Asking for a retry is also asking to sign in again if the NYT session has ended.
  document.addEventListener('click', event => {
    if (event.target.closest?.('#retryBackground')) promptedForSignIn = false;
  }, true);

  let refreshedAt = Date.now();
  document.addEventListener('visibilitychange', () => {
    if (document.hidden || Date.now() - refreshedAt < RESUME_REFRESH_MS || !document.getElementById('cookieForm')) return;
    refreshedAt = Date.now();
    if (nytConfigured && !manualRefreshState) void loadGames({ refresh: true, background: true });
  });
  // While the phone charges, stay on until every game is analyzed and refined.
  setInterval(() => {
    const busy = typeof reviewQueue !== 'undefined' && Boolean(reviewQueue?.running || finishingGames);
    void native('app.keepAwake', { on: busy }).catch(() => {});
  }, 20000);
})();
