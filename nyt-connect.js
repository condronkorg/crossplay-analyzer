/* Connects NYT through the Crosscheck browser extension, so nobody has to copy a cookie.
   Without the extension this does nothing and the cookie box stays as it is. */
(() => {
  'use strict';
  if (document.documentElement.dataset.crosscheckExtension !== 'ready') return;
  const form = byId('cookieForm'), input = byId('cookieInput');
  const RETRY_MS = 60 * 60 * 1000;
  const FORGOTTEN = 'crossplay.nytForgotten';
  let answered = null, triedAt = -Infinity;

  window.addEventListener('message', event => {
    if (event.source !== window || event.origin !== location.origin || event.data?.crosscheck !== 'answer') return;
    answered?.(event.data.session);
    answered = null;
  });
  // 'session' only looks for a signed-in NYT session. 'sign-in' also opens NYT's sign-in page when there is none.
  function ask(action) {
    answered?.(null);
    return new Promise(resolve => {
      answered = resolve;
      window.postMessage({ crosscheck: 'request', action }, location.origin);
    });
  }
  // The normal cookie form checks, remembers and reports the session, exactly as if it had been pasted.
  function submit(session) {
    input.value = session;
    form.requestSubmit();
  }

  const button = makeElement('button', 'hidden', 'Connect NYT');
  button.type = 'button';
  button.id = 'nytConnectButton';
  button.addEventListener('click', async () => {
    button.disabled = true;
    localStorage.removeItem(FORGOTTEN);
    showConnection('Finish signing in to NYT in the new tab. This page connects by itself.');
    const session = await ask('sign-in');
    button.disabled = false;
    if (session) submit(session);
    else showConnection('NYT sign-in was closed before it finished.', 'error');
  });
  byId('googleSignInButton').before(button);

  // After "Forget cookie", wait for the person to press the button again.
  byId('forgetButton').addEventListener('click', () => localStorage.setItem(FORGOTTEN, '1'));

  async function connectQuietly() {
    if (performance.now() - triedAt < RETRY_MS || localStorage.getItem(FORGOTTEN)) return;
    triedAt = performance.now();
    const session = await ask('session');
    if (session) submit(session);
  }
  function sync() {
    const canConnect = !persistenceEnabled || Boolean(signedInUser);
    const connected = byId('connectionState').classList.contains('connected');
    button.classList.toggle('hidden', !canConnect || connected);
    return canConnect && !connected;
  }

  // Every change of the connection passes through setConnection: offer the button, and first try without asking.
  const showConnection = setConnection;
  setConnection = (message, state) => {
    showConnection(message, state);
    // The page updates its account state just after this call.
    setTimeout(() => {
      if (sync() && !/^(Checking|Saving|Signed out|NYT cookie forgotten|Cookie forgotten)/.test(message)) void connectQuietly();
    });
  };
})();
