"""Pytest setup shared by every Python suite.

`slow` marks the tests that run the real Quackle engine at full production strength. They are about
half of the full run's time. `npm run test:quick` skips them; `npm test` runs everything.
"""

import pytest

SLOW_TESTS = {
    'test_review_browser.py': {
        'test_automatic_analysis_with_bundled_quackle_is_saved_and_reused',
        'test_continuation_recomputes_replies_and_can_undo_without_changing_review',
        'test_custom_move_win_simulation_and_cancellation',
        'test_custom_swap_win_simulation_and_cancellation',
        'test_frequency_failure_preserves_move_quality_and_can_be_retried',
        'test_move_quality_refreshes_summary_with_real_engine',
        'test_real_engine_produces_weighted_performance_for_a_rated_move',
    },
    'test_browser_pipeline.py': {
        'test_all_fixtures',
        'test_engine_load_retry',
        'test_manual_board_simulation',
        'test_standalone_8_to_21_bag_uses_the_device_full_profile',
    },
    'test_opening_pass_browser.py': {'test_opening_pass_repairs_saved_parser_failure_and_keeps_zero_draw'},
    'test_background_retry_browser.py': {'test_failed_win_chart_is_offered_and_retried', 'test_failed_moves_finish_after_a_retry'},
    'test_initial_deal_simulation.py': {'test_full_sample_run_uses_real_probabilities'},
}


def pytest_configure(config):
    config.addinivalue_line('markers', 'slow: runs the real engine at full strength (skipped by npm run test:quick)')


# Runs before pytest's own -m/-k deselection, so `-m "not slow"` sees these marks.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    found = set()
    for item in items:
        file = item.path.name
        if item.name in SLOW_TESTS.get(file, ()):
            item.add_marker(pytest.mark.slow)
            found.add((file, item.name))
    # A renamed slow test would silently move into the quick tier; fail loudly instead.
    collected = {item.path.name for item in items}
    missing = sorted(f'{file}::{name}' for file, names in SLOW_TESTS.items() if file in collected
                     for name in names if (file, name) not in found)
    if missing:
        raise pytest.UsageError('conftest.py SLOW_TESTS names tests that no longer exist: ' + ', '.join(missing))
