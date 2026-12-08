# Game review UI validation

A game opens as a full-screen review. On phones it has two tabs, **Game** (how did the game
go?) and **Board** (what happened on this turn?); swipe sideways or tap a tab to switch, and
swipe up through each tab's pages. Wider screens show the move table, board, and selected move
side by side. `?layout=classic` keeps the classic single-page review. The screenshots use the
default look (Sage, light); the ◐ menu offers Sage, Pastel, Wood, and Mono in light and dark.

These screenshots were captured with Playwright against the mock server (`npm run frontend`);
`python3 tools/capture_ui_review.py` regenerates them.
All games and players are synthetic. The grades and win chances are illustrative values set in
the page for the six synthetic turns; they are not measured Quackle results. The browser suites
separately exercise whole-game move quality and 277-sample turn analysis with the bundled real
engine.

Validation: `npm test`. `test_timeline_draws_browser.py` covers move/draw selection, canonical position odds, pending refills, opening navigation, and grade labels. `test_layouts_browser.py` covers the phone tabs and pages, swiping,
the shared win chance chart and its move card, Key moments, scrubbing the timeline, the
circle and square player marks, and the desktop layout; the
other review suites pin the classic layout.

## Phone: Game tab (390px)

The first screen is Players. The second screen is the summary: result, scoring, and Key moments (the biggest swing in your win chance, your
biggest misses, and your opponent's biggest miss). Each moment opens its move on the Board tab.

![Phone Game tab summary with Key moments](mobile-game.png)

The win chance chart has separate opening, move, and refill markers. Draws use neutral markers and dashed links. Move markers are circles with a light ring for you and squares with a
dark ring for your opponent (the same shapes as the avatars), colored by grade, with a star
badge on each sweep's marker. The card under it describes the move you tap or drag to, starting
on the biggest swing. The turn selector and Move/Draw buttons provide large selection targets. A draw card shows the actual drawn and kept tiles and its own win-chance change. Best, Mistake, and Blunder labels stay; Inaccuracy keeps its color without a text label. **Open on board** shows the selected phase on the Board tab.

![Phone win chance chart](mobile-chart.png)

## Phone: Board tab (390px)

The board with your win chance before the move, after it, and with the best move. The bar left
of the board shows your chance after the move, with the move's change in green or red. Drag
across the timeline under the board to step through the turns.

![Phone Board tab with the board and timeline](mobile.png)

## Before analysis (390px)

Tiles stay gray and estimates read "pending" until analysis finishes. The final position shows
the known result.

![Phone Board tab before analysis](before-analysis.png)

## Desktop (1440px)

The move table, board, and selected move side by side; the next page holds the game overview.

![Desktop review: move table, board, and selected move](desktop.png)

![Desktop game overview: summary, Key moments, chart, and players](desktop-game.png)
