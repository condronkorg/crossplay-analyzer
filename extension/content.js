// Runs only on the Crosscheck pages named in manifest.json. It passes requests between the page and background.js.
const fromPage = event => event.source === window && event.origin === location.origin &&
  event.data?.crosscheck === 'request' && ['session', 'sign-in'].includes(event.data.action);

window.addEventListener('message', event => {
  if (!fromPage(event)) return;
  chrome.runtime.sendMessage({ action: event.data.action }).then(answer => reply(answer), () => reply({ session: null }));
});
chrome.runtime.onMessage.addListener(message => reply(message));

function reply(answer) {
  // A pending answer means NYT's sign-in page is open; the session follows when it is finished.
  if (!answer?.pending) window.postMessage({ crosscheck: 'answer', session: answer?.session || null }, location.origin);
}
document.documentElement.dataset.crosscheckExtension = 'ready';
