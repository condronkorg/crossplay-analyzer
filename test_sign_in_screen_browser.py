"""The loading screen that covers the page while an account loads, and the sign-in screen without one."""
import datetime
import json
import unittest

from playwright.sync_api import expect

import test_review_browser as review_browser
from tools.mock_nyt import EXPIRED_COOKIE

USER = {'id': 'synthetic-google-user', 'email': 'synthetic@example.com'}


class SignInScreenBrowserTest(unittest.TestCase):
    setUpClass = classmethod(review_browser.ReviewBrowserTest.setUpClass.__func__)
    setUp = review_browser.ReviewBrowserTest.setUp
    tearDown = review_browser.ReviewBrowserTest.tearDown
    route_request = review_browser.ReviewBrowserTest.route_request
    connect = review_browser.ReviewBrowserTest.connect
    review_layout = 'auto'

    def entry(self, kind):
        root = self.page.locator('html')
        if kind:
            expect(root).to_have_attribute('data-entry', kind)
        else:
            expect(self.page.locator('html:not([data-entry])')).to_have_count(1)
        self.assertEqual(self.page.evaluate("document.querySelector('main').inert"), bool(kind))

    def website_account(self, signed_in, games=()):
        status = {'configured': False, 'auth_required': True, 'authenticated': signed_in, 'email': USER['email'] if signed_in else None}
        if signed_in:
            self.page.add_init_script('''localStorage.setItem('crossplay.supabase.session', JSON.stringify(
              {access_token: 'synthetic', refresh_token: 'synthetic', expires_at: 4102444800, user: %s}));''' % json.dumps(USER))
        self.page.route('**/api/crossplay/status', lambda route: route.fulfill(json=status))
        self.page.route('**/api/crossplay/games', lambda route: route.fulfill(json={'games': list(games)}))
        self.page.reload()

    def test_signed_in_visit_loads_behind_the_loading_screen(self):
        self.entry('sign-in')
        self.connect()
        self.entry(None)
        held = []
        self.page.route('**/api/crossplay/games', lambda route: held.append(route))
        self.page.reload()
        self.page.wait_for_function('gameListRequest !== null')
        self.entry('loading')
        expect(self.page.locator('.entry-sign-in')).to_be_hidden()
        held.pop().continue_()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.entry(None)
        # The account's form is back in its own place.
        self.assertTrue(self.page.evaluate("Boolean(document.querySelector('.account > #cookieForm'))"))

    def test_logo_stays_in_place_while_the_loading_screen_fades(self):
        self.connect()
        self.page.add_init_script("""addEventListener('DOMContentLoaded', () => {
          window.frames_ = [];
          const watch = () => {
            const entry = document.getElementById('entry'), style = getComputedStyle(entry);
            if (style.visibility === 'visible') frames_.push([entry.querySelector('.entry-name').getBoundingClientRect().top, Number(style.opacity)]);
            requestAnimationFrame(watch);
          };
          watch();
        })""")
        self.page.reload()
        expect(self.page.locator('.entry.leaving')).to_have_count(1)
        expect(self.page.locator('.entry.leaving')).to_have_count(0)
        self.assertGreater(self.page.evaluate('performance.now() - entrySeenAt'), 1600)
        frames = self.page.evaluate('frames_')
        self.assertEqual(len({top for top, _ in frames}), 1)
        self.assertTrue(any(0.1 < opacity < 0.9 for _, opacity in frames))
        self.assertEqual(self.page.evaluate("document.getAnimations().filter(a => a.effect.target.closest('#entry')).length"), 0)

    def test_new_year_puts_a_hat_on_the_tile_and_opens_the_games_with_confetti(self):
        hat, confetti = self.page.locator('.entry-tile .entry-hat'), self.page.locator('.entry-party.go')
        self.page.clock.set_fixed_time(datetime.datetime(2026, 12, 30, 12))
        self.connect()
        self.page.reload()
        self.entry(None)
        expect(hat).to_have_count(0)
        self.page.clock.set_fixed_time(datetime.datetime(2026, 12, 31, 12))
        # The mock clock holds performance.now() too, and the screen counts how long it has been up.
        self.page.add_init_script('performance.now = () => document.timeline.currentTime || 0')
        self.page.reload()
        expect(hat).to_have_count(1)
        expect(confetti).to_have_count(1)
        self.assertGreater(self.page.evaluate('performance.now() - entrySeenAt'), 2300)
        self.entry(None)
        # It falls over the games without catching taps, and is gone afterwards.
        self.assertEqual(self.page.evaluate("getComputedStyle(document.querySelector('.entry-party')).pointerEvents"), 'none')
        expect(confetti).to_have_count(0)
        self.assertEqual(self.page.evaluate("document.getAnimations().filter(a => a.effect.target.closest('#entry, .entry-party')).length"), 0)
        # Going back from a game shows the hat for a moment, with no show.
        self.page.evaluate("sessionStorage.setItem('crossplay.quickEntry', '1')")
        self.page.reload()
        self.entry(None)
        expect(self.page.locator('.entry.settled .entry-hat')).to_have_count(1)
        expect(confetti).to_have_count(0)

    def test_slow_load_can_be_skipped(self):
        self.connect()
        self.page.clock.install()
        held = []
        self.page.route('**/api/crossplay/games', lambda route: held.append(route))
        self.page.reload()
        self.page.wait_for_function('gameListRequest !== null')
        skip = self.page.get_by_role('button', name='Open without waiting')
        expect(skip).to_be_hidden()
        self.page.clock.run_for(8100)
        skip.click()
        self.entry(None)
        held.pop().continue_()
        expect(self.page.locator('.game-card')).to_have_count(2)
        self.entry(None)

    def test_rejected_sign_in_stays_and_says_why(self):
        self.page.locator('#cookieInput').fill(EXPIRED_COOKIE)
        self.page.get_by_role('button', name='Connect', exact=True).click()
        expect(self.page.locator('#entryMessage.error')).to_contain_text('rejected')
        self.entry('sign-in')

    def test_signing_out_returns_to_the_sign_in_screen(self):
        self.connect()
        self.page.evaluate("document.getElementById('forgetButton').click()")
        self.entry('sign-in')
        expect(self.page.locator('#entry #cookieInput')).to_be_visible()

    def test_website_asks_for_google_first_then_nyt(self):
        self.website_account(False)
        self.entry('sign-in')
        expect(self.page.locator('#entry').get_by_role('button', name='Sign in with Google')).to_be_visible()
        expect(self.page.locator('#cookieInput')).to_be_hidden()
        self.page.unroute_all()
        self.website_account(True)
        self.entry('sign-in')
        expect(self.page.locator('#entry #cookieInput')).to_be_visible()
        expect(self.page.locator('#entry #signOutButton')).to_be_visible()
        expect(self.page.locator('#googleSignInButton')).to_be_hidden()

    def test_saved_games_show_without_an_nyt_connection(self):
        self.website_account(True, [{'id': 'saved', 'status': 'completed', 'opponent': 'Demo', 'timestamp': 1, 'my_score': 1, 'opponent_score': 2}])
        expect(self.page.locator('.game-card')).to_have_count(1)
        self.entry(None)

    def test_unreachable_server_shows_the_games_screen_and_refresh(self):
        self.page.route('**/api/crossplay/status', lambda route: route.abort())
        self.page.reload()
        self.entry(None)
        expect(self.page.locator('#connectionState')).to_contain_text('unavailable')
        expect(self.page.locator('#refreshButton')).to_be_enabled()

    def shared_address(self, query='?game=' + 'x' * 43):
        return self.page.url.split('?')[0] + query

    def test_shared_game_loads_behind_the_loading_screen_without_an_account(self):
        review = self.finished_review()
        held = []
        self.page.route('**/api/crossplay/shared/**', lambda route: held.append(route))
        self.page.goto(self.shared_address())
        self.entry('loading')
        expect(self.page.locator('.entry-status')).to_contain_text('Loading the game')
        self.page.wait_for_function('typeof getSharedReview === "function"')
        while not held:
            self.page.wait_for_timeout(50)
        held.pop().fulfill(json=review)
        self.entry(None)
        expect(self.page.locator('#reviewPanel')).to_contain_text('Demo Cedar')
        expect(self.page.locator('.games-panel')).to_be_hidden()

    def test_missing_shared_game_says_so(self):
        self.page.goto(self.shared_address())
        self.entry(None)
        expect(self.page.get_by_role('alert')).to_be_visible()
        expect(self.page.get_by_role('alert')).to_contain_text('Shared game not found')
        expect(self.page.get_by_role('button', name='Try again')).to_have_count(0)
        expect(self.page.locator('.games-panel')).to_be_hidden()
        expect(self.page.locator('.account')).to_be_hidden()

    def test_shared_game_that_fails_to_load_can_be_tried_again(self):
        review = self.finished_review()
        self.page.route('**/api/crossplay/shared/**', lambda route: route.abort())
        self.page.goto(self.shared_address())
        self.entry(None)
        expect(self.page.get_by_role('alert')).to_contain_text('could not be loaded')
        self.page.unroute('**/api/crossplay/shared/**')
        self.page.route('**/api/crossplay/shared/**', lambda route: route.fulfill(json=review))
        self.page.get_by_role('button', name='Try again').click()
        expect(self.page.locator('#reviewPanel')).to_contain_text('Demo Cedar')

    def finished_review(self):
        self.connect()
        expect(self.page.locator('.game-card')).to_have_count(2)
        review = self.page.evaluate("api('games/mockgame01/review')")
        self.page.evaluate("api('token', {method: 'DELETE'})")
        return review

    def open_own_address(self, review, shared_token):
        """The address of an open game, read by a signed-in account whose copy has the token in review."""
        self.website_account(True, [{'id': review['id'], 'status': 'completed', 'opponent': 'Demo Cedar', 'my_score': 1,
                                     'opponent_score': 0, 'timestamp': 1}])
        self.page.route('**/api/crossplay/games/*/review', lambda route: route.fulfill(json=review))
        self.page.route('**/api/crossplay/shared/**', lambda route: route.fulfill(json={**review, 'share_token': shared_token}))
        self.page.goto(self.shared_address('?review=' + review['id'] + '&game=' + shared_token))
        expect(self.page.locator('#reviewPanel')).to_contain_text('Demo Cedar')
        self.entry(None)

    def test_address_of_an_open_game_opens_it_for_its_owner_and_for_others(self):
        review = self.finished_review()
        token = review['share_token']
        self.open_own_address(review, token)
        self.assertFalse(self.page.evaluate('viewingSharedGame'))
        self.assertTrue(self.page.url.endswith('?review=' + review['id'] + '&game=' + token))
        # Someone else who is signed in, with a copy of their own.
        self.open_own_address(review, 'y' * 43)
        self.assertTrue(self.page.evaluate('viewingSharedGame'))
        self.assertTrue(self.page.url.endswith('?game=' + 'y' * 43))

    def test_address_of_an_open_game_works_without_an_account(self):
        review = self.finished_review()
        self.page.route('**/api/crossplay/shared/**', lambda route: route.fulfill(json=review))
        self.page.goto(self.shared_address('?review=' + review['id'] + '&game=' + review['share_token']))
        expect(self.page.locator('#reviewPanel')).to_contain_text('Demo Cedar')
        self.entry(None)
        self.assertTrue(self.page.evaluate('viewingSharedGame'))


if __name__ == '__main__':
    unittest.main()
