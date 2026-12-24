/* Reads the NYT session only when a Crosscheck page asks for it, and only when NYT says a player is signed in.
   Nothing is stored or sent anywhere else. */
const NYT = 'https://www.nytimes.com';
const SIGN_IN = 'https://myaccount.nytimes.com/auth/login?response_type=cookie&client_id=vi&redirect_uri=' +
  encodeURIComponent(NYT + '/crosswords');

async function currentSession() {
  const cookie = await chrome.cookies.get({ url: NYT, name: 'NYT-S' });
  if (!cookie?.value) return null;
  // Signed-out visitors have this cookie too, so ask NYT whether a player is behind it.
  try {
    const response = await fetch(NYT + '/svc/games/player', { credentials: 'include', cache: 'no-store' });
    return response.ok && (await response.json()).player?.user_id ? cookie.value : null;
  } catch (_) { return null; }
}

async function answer({ action }, sender) {
  const session = await currentSession();
  if (session || action === 'session') return { session };
  const tab = await chrome.tabs.create({ url: SIGN_IN, openerTabId: sender.tab.id });
  // Kept in session storage because the browser can stop this script while the person signs in.
  await chrome.storage.session.set({ waiting: { page: sender.tab.id, signIn: tab.id } });
  return { pending: true };
}

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.id !== chrome.runtime.id || !sender.tab) return false;
  answer(message, sender).then(respond, () => respond({ session: null }));
  return true;
});

chrome.cookies.onChanged.addListener(async ({ cookie, removed }) => {
  if (removed || cookie.name !== 'NYT-S' || !(await chrome.storage.session.get('waiting')).waiting) return;
  const session = await currentSession();
  // Look again after the check: only one of several quick cookie changes may finish the sign-in.
  const { waiting } = await chrome.storage.session.get('waiting');
  if (!session || !waiting) return;
  await chrome.storage.session.remove('waiting');
  await chrome.tabs.sendMessage(waiting.page, { session }).catch(() => {});
  await chrome.tabs.update(waiting.page, { active: true }).catch(() => {});
  await chrome.tabs.remove(waiting.signIn).catch(() => {});
});

chrome.tabs.onRemoved.addListener(async tabId => {
  const { waiting } = await chrome.storage.session.get('waiting');
  if (waiting?.signIn !== tabId) return;
  await chrome.storage.session.remove('waiting');
  await chrome.tabs.sendMessage(waiting.page, { session: null }).catch(() => {});
});
