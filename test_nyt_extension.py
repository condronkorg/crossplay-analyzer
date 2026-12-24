"""The browser extension connects NYT without a pasted cookie. All accounts and cookies are synthetic."""

import json
import subprocess
import unittest
from pathlib import Path

from playwright.sync_api import expect

import test_review_browser as review_browser
from tools.mock_nyt import EXPIRED_COOKIE, MOCK_COOKIE

ROOT = Path(__file__).resolve().parent
CONTENT = (ROOT / 'extension' / 'content.js').read_text()

# Stands in for the browser's extension API and the background script.
FAKE_CHROME = '''window.asked = [];
window.chrome = {runtime: {
  sendMessage: async ({action}) => { asked.push(action); return window.extensionAnswer(action); },
  onMessage: {addListener: listener => { window.extensionReply = listener; }}}};'''
# Content scripts start when the document element exists; Playwright's init scripts start before that.
WHEN_READY = 'new MutationObserver((_, watch) => { watch.disconnect();\n%s\n}).observe(document, {childList: true});'


class ExtensionPageTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request

    def install(self, answer):
        self.page.add_init_script(FAKE_CHROME + f'window.extensionAnswer = {answer};\n' + WHEN_READY % CONTENT)
        self.page.reload()

    def test_signed_in_browser_connects_without_any_click(self):
        self.install(f"() => ({{session: '{MOCK_COOKIE}'}})")
        expect(self.page.locator('.game-card')).to_have_count(2)
        expect(self.page.locator('#nytConnectButton')).to_be_hidden()
        self.assertEqual(self.page.evaluate('asked'), ['session'])

    def test_button_opens_sign_in_and_connects_when_it_finishes(self):
        self.install("action => action === 'session' ? {session: null} : {pending: true}")
        self.page.get_by_role('button', name='Connect NYT').click()
        expect(self.page.locator('#connectionState')).to_contain_text('Finish signing in to NYT')
        self.page.evaluate('session => extensionReply({session})', MOCK_COOKIE)
        expect(self.page.locator('.game-card')).to_have_count(2)

    def test_rejected_session_is_tried_once_and_forgetting_stays_forgotten(self):
        self.install(f"() => ({{session: '{EXPIRED_COOKIE}'}})")
        expect(self.page.locator('#connectionState')).to_contain_text('rejected')
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.evaluate('asked.length'), 1)
        self.page.evaluate(f"extensionAnswer = () => ({{session: '{MOCK_COOKIE}'}})")
        self.page.get_by_role('button', name='Connect NYT').click()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.page.evaluate("document.getElementById('forgetButton').click()")
        expect(self.page.locator('.game-card')).to_have_count(0)
        self.page.reload()
        expect(self.page.get_by_role('button', name='Connect NYT')).to_be_visible()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.evaluate('asked.length'), 0)

    def test_page_is_unchanged_without_the_extension(self):
        expect(self.page.locator('#nytConnectButton')).to_have_count(0)
        expect(self.page.locator('#cookieInput')).to_be_visible()


class ExtensionBackgroundTest(unittest.TestCase):
    def test_only_the_website_that_the_apps_use_can_ask(self):
        manifest = json.loads((ROOT / 'extension' / 'manifest.json').read_text())
        website = json.loads((ROOT / 'apps' / 'config.json').read_text())['webOrigin']
        self.assertEqual(manifest['content_scripts'][0]['matches'],
                         [website + '/*', 'http://localhost/*', 'http://127.0.0.1/*'])

    def run_background(self, steps):
        script = '''const vm = require('vm'), fs = require('fs');
          const listeners = {}, log = [], kept = {};
          const on = name => ({addListener: listener => { listeners[name] = listener; }});
          const state = {cookie: null, player: null};
          const chrome = {
            runtime: {id: 'me', onMessage: on('message')},
            cookies: {get: async () => state.cookie && {value: state.cookie}, onChanged: on('cookie')},
            storage: {session: {get: async key => ({[key]: kept[key]}), set: async value => { Object.assign(kept, value); },
              remove: async key => { delete kept[key]; }}},
            tabs: {create: async ({url}) => { log.push(['open', new URL(url).host]); return {id: 9}; },
              sendMessage: async (id, message) => { log.push(['answer', id, message.session]); },
              update: async id => { log.push(['show', id]); }, remove: async id => { log.push(['close', id]); }, onRemoved: on('closed')}};
          const fetch = async () => ({ok: true, json: async () => ({player: state.player})});
          vm.runInNewContext(fs.readFileSync('extension/background.js', 'utf8'), {chrome, fetch, URL, encodeURIComponent});
          const ask = action => new Promise(done => listeners.message({action}, {id: 'me', tab: {id: 1}}, done));
          const cookie = () => listeners.cookie({cookie: {name: 'NYT-S'}, removed: false});
          (async () => { const answers = []; ''' + steps + ''' console.log(JSON.stringify({answers, log})); })();'''
        run = subprocess.run(['node', '-e', script], cwd=ROOT, text=True, capture_output=True, check=True)
        return json.loads(run.stdout)

    def test_signed_out_session_is_not_shared_and_sign_in_returns_to_the_page(self):
        result = self.run_background('''state.cookie = 'visitor';
          answers.push(await ask('session'), await ask('sign-in'));
          await cookie();
          state.cookie = 'member'; state.player = {user_id: 5};
          await Promise.all([cookie(), cookie()]);''')
        self.assertEqual(result['answers'], [{'session': None}, {'pending': True}])
        self.assertEqual(result['log'][:2], [['open', 'myaccount.nytimes.com'], ['answer', 1, 'member']])
        self.assertIn(['close', 9], result['log'])

    def test_closing_the_sign_in_tab_tells_the_page(self):
        result = self.run_background("await ask('sign-in'); await listeners.closed(9);")
        self.assertEqual(result['log'][-1], ['answer', 1, None])


if __name__ == '__main__':
    unittest.main()
