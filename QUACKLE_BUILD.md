# Quackle WebAssembly provenance

The checked-in Quackle artifacts were built from
`condronkyle/quackle@0facea429741d32de1f2bc854ba5b875e1bde2ff`, with
[the review simulation patch](tools/quackle-review-simulation.patch), using
Emscripten `6.0.13-git`. From a checkout at that commit:

```sh
git apply /path/to/crossplay-analyzer/tools/quackle-review-simulation.patch
./wasm/build.sh
```

The build used the optional `nwl23.gaddag` documented in the source
repository (SHA-256
`07d12c5142110f47564196f917b4324a995c0c6782d89ddc6793272d6b828cd4`).
Artifact SHA-256 values:

```text
quackle.js   4f0dd34a45f78b8ff0857f2f6405ae7015d219691928f4d73d239f14e1a5a882
quackle.wasm 6198a5773e52e7ea6c2e2a12474eab496494f15122e86b9b60c1a8a4e3d1e472
quackle.data 0f7b4e8cdcf4cb743c5423d6befe23ea77691c588f7c7dfb603bf475c1fbf8f3
```

The worker passes the observed bag count and explicit empty-bag final-turn
state to the engine. The engine rejects positions that do not conserve the
100 physical Crossplay tiles.

`simulateReviewMove` accepts the recorded placement, pass, or exchange. It
includes that move beside at most 15 static candidates, then compares their win
estimates with the same initial hidden rack and bag order in each trial. The seed
is stable for a position and independent of the candidate count. Later draws can
differ because different plays consume different tiles and random numbers.

Review results include `samplingVersion: "paired-review-v1"`, the seed, actual
and best moves, static equity, and sample counts. Best means the greatest sampled
win estimate among the candidates. For bags of 21 tiles or fewer, samples play to
the Crossplay finish; otherwise they use two future moves and Quackle's Bogowin
model. Ties at the finish count as half a win. These are estimates under Quackle's
play model, not measured human win rates.

`simulateReviewDraw` accepts the same position, recorded move, settings, and seed,
plus the mover's recorded rack after the draw. It simulates only the recorded
move. `beforeWin` repeats that move's existing unconditional estimate at the same
horizon. `afterWin` uses the same move with its actual first draw fixed. The
engine removes those physical tiles from the unseen pool before it samples the
hidden opponent rack, then returns them to the bag and forces the first refill.
Later moves use the existing play model. Both estimates use the mover's
perspective; their difference in percentage points is the draw-luck estimate.

The engine checks retained tiles, physical blanks, the number of drawn tiles,
and tile availability. An exchange draws before the discarded tiles return to
the bag. Passes and empty-bag moves have no draw and return exactly equal before
and after estimates. Results include `samplingVersion: "rack-draw-v1"`, the seed,
`rackAfter`, `drawCount`, and the same horizon and sample-count metadata as review
results. These two sampled estimates can include sampling noise.

The patch enables C++ exception handling so invalid moves return an error without
stopping the worker. Existing `simulateKibitz` callers retain the same sample
counts and result contract. Run `python3 -m unittest -v test_review_simulation` for real browser/WASM
checks of candidate inclusion, determinism, blanks, exchanges, and final turns.
Run `python3 -m unittest -v test_rack_draw_simulation` for real WASM checks of
draw conditioning, retained tiles, partial bags, and exact zero-draw deltas.

## Low-bag swaps

Crossplay exchanges require one available bag tile for each tile returned. A
recorded game accepted a four-tile swap with six tiles left in the bag; the
previous seven-tile minimum came from Scrabble. Crossplay's minimum is now one,
and both move validation and move generation reject exchanges larger than the
current bag. Scrabble parameters retain their seven-tile minimum.

The patch includes these changes in `gameparameters.cpp`, `game.cpp`, and
`generator.cpp`. Recorded swap failures now distinguish unavailable rack tiles
from insufficient bag tiles instead of reporting a dictionary error. The data file remains byte-identical to the prior build. The loader and WASM
also include the opening-deal API below.

## Endgame policy

Low-bag results include `endgamePolicy: "crossplay-endgame-v3"`. The existing
64-sample previews and the full sample profiles and terminal-result metadata remain in use. A100% result
means every sampled continuation won; it is not a proof under hidden tiles.

When the root bag is empty, candidate selection uses an exact Crossplay win-utility search:
all legal first actions, including pass, followed by the opponent's maximum
score on the last turn. A proved winning action can stop the search. The solver first checks the static best move and the bound from an opponent
pass before it records all legal actions. It does not promise the largest
winning margin. Empty-bag root candidate lists
include that winning action even when it falls outside the static shortlist.
The existing two-final-turn countdown and no-rack-penalty rule are unchanged.

For an occupied Crossplay board with one through seven bag tiles, the main
`CatchallEvaluator::equity` returns
`effective score + 0.5 * rack-leave value + drain term`.
The drain term is10 for a placement that empties the bag and zero otherwise. Physical tiles placed are the
rack size minus the remaining physical rack, so board overlaps do not count
and assigned blanks remain physical tiles. This is the ordinary engine equity:
raw `kibitz`, previews, root shortlists, and future move selection all use it.
There is no separate candidate-equity formula or union of two rankings.
The coefficients are a heuristic, not an exact value of playing last.
Empty-board evaluation, bags above seven, non-Crossplay parameters, and the
empty-bag score-only rule retain their earlier behavior.

If a legal placement exists, the future policy uses a placement so the bag
count falls. Otherwise it uses ordinary pass/exchange evaluation. Recorded
root passes and exchanges remain legal. Selection uses only the acting
player's board, rack, and bag count; it does not inspect the sampled hidden
rack or consume the outer paired random stream.

In sampled future play, both empty-bag turns retain the exact solver described
above. The bounded first-final-turn experiment did not meet the latency goal
and is not used. Version v3 makes low-bag equity authoritative. A generator
caches the authoritative evaluator's rack adjustment directly by action and
remaining physical rack, then uses the same score-plus-adjustment grouping.
The cache is cleared at every generation and position change. It cannot retain
strategy values across separate generations. Its seven-tile input bounds the
number of rack/action keys. No second scoring formula is implemented there.
Ordinary native tie order is used throughout.

During play-to-end future moves with more than seven bag tiles, the generator
also caches the authoritative player-consideration component by the remaining
physical rack. The shared evaluator helper keeps the original arithmetic
order `(player + shared + effective score) + timing`; the cache does not
subtract a score or combine the timing term with the rack value. It clears on
every generation and position change, with at most 128 physical subsets for a
seven-tile rack. Both static helper caches require the exact CatchallEvaluator
type; custom evaluator subclasses keep ordinary virtual evaluation. The
play-to-end flag is captured before the negative-ply request becomes a bound
of 1,000 moves. Ordinary root generation and normal two-ply future calls do not
enable this new cache. Generic pass defaults (score 0 and equity -999) are unchanged.
There are no profiling timers, diagnostic exports, or model-policy changes.
Version v3 invalidates prior
terminal move, preview, and draw results through their cache
identities. The paired seed excludes policy suffixes, so the sampled physical
worlds remain comparable. All reported terminal candidates must still finish
all requested samples; partial batches cannot become full results.

Run `python3 -m unittest -v test_endgame_simulation` for the synthetic winning-block,
root shortlist, blank identity, and paired-sample cache regressions.

## Opening deal

`simulateInitialDeal(firstRack, secondRack, iterations, seed)` estimates the
opening deal before any recorded move. Both inputs must contain seven physical
uppercase letters or `?` blanks and fit the 100-tile Crossplay distribution.
The native API accepts 1 to 277 samples and an explicit unsigned 32-bit seed.
The worker request `simulateOpening` accepts the 64- and 277-sample profiles.

The method computes four means from the first mover's view: both racks random
(B), first rack fixed (A), second rack fixed (C), and both racks fixed (J).
Each trial starts with a full bag, removes all fixed rack tiles, and then draws
unknown racks. The result must contain seven tiles on each rack and 86 in the
bag. The opener uses the best static move with the opponent rack hidden. Each
trial then plays two future static moves and uses the same residual and Bogowin
calculation as `simulate(2)`. It never uses the recorded first move or selects
among noisy simulated candidates.

All four scenarios use the same trial seed sequence. The trial seed depends on
the input seed and trial index, so the first 64 trials of a 277-sample run match
the preview. The page uses seed 806877465 for every rack pair and both profiles.
B thus retains the model's first-move advantage. The method does not assume a
50 percent baseline. First-player WPA is `100*((A-B)+(J-C))/2`; second-player
WPA in that player's view is `-100*((C-B)+(J-A))/2`.

Results include canonical sorted racks, `samplingVersion: "initial-deal-v1"`,
`policy: "static-best-v1"`, the four means, both signed WPA values, the seed,
sample counts, and `plies: 2`, `playToEnd: false`, `simulationMode: "2-ply"`,
`winModel: "bogowin"`. These are short-horizon play-model estimates and can
contain sampling noise. They are not calibrated human win probabilities.

Run `python3 -m unittest -v test_initial_deal_simulation` for real browser/WASM
checks of determinism, rack order, conditional independence, physical limits,
WPA identities, the full 277-sample result, exact preview-prefix identity, and
worker dispatch. Run `node --test test_initial_deal_worker.js` for request and
raw-result rejection checks. The source patch preserves the earlier review,
draw, exception, low-bag exchange, and 1000-ply finish-bound changes.

## Bag-emptying candidate coverage

The worker pool uses the legacy-named `planBagEmptying` export for full
recorded/custom comparisons and continuation alternatives with one through
seven bag tiles. The plan is the ordinary authoritative-equity top15 plus the
supplied recorded action, with physical duplicates removed (at most16 moves).
Early64-sample previews use the ordinary top5 under the same evaluator.
Existing board letters do not count as newly placed tiles. Exchanges do not
empty the bag. This search does not assess every legal bag-emptying move.

The worker pool submits the plan through `simulateReviewBatch`. It retains
completed sums across transient failures, yields between requests, and
coalesces matching jobs. The 120-second worker deadline still applies.

Full results retain the top15 sampled alternatives, the recorded action, and
the highest static-equity action, with duplicates removed (at most16 moves).
`candidateCount` is the retained count; `searchedCandidateCount` is the number
of selected candidates assessed. `generatedCandidateCount` counts all generated
legal actions, and `totalBagEmptyingCount` counts all legal placements that
empty the bag. `requiredBagEmptyingCount` and `evaluatedBagEmptyingCount` count
the selected bag-emptying placements and must match before completion. These
counts do not claim exhaustive coverage. `totalPlayaheads` counts all selected
candidates times their completed samples.
`equityMoves` contains the current authoritative-equity shortlist plus the recorded action
for word-commonness and adjusted-performance calculations. These metrics do
not use the compact win-ranked display list. Results and affected cache identities carry `candidatePolicy: crossplay-low-bag-equity-v2`.
The cache policy does not change the paired seed. The legacy
`simulateCandidateBatch` export still accepts explicit candidates for bags
with one through seven tiles.

Run `node --test test_bag_emptying_analysis.js test_quackle_pool.js` for compact
results, coverage, coalescing and resume checks, and
`python3 -m unittest -v test_bag_emptying_simulation` for real browser/WASM
coverage and sample-offset checks. The data artifact is unchanged.

## Bounded review and draw batches

`planReviewSimulation` returns the ordinary authoritative-equity shortlist and
includes the recorded action when supplied. At zero tiles, the shortlist
includes the exact final winner from the native search. Both plan exports
include the native tie order as an array of candidate indices, starting with
the highest-ranked candidate when win and equity tie.

`simulateReviewBatch` accepts one through eight explicit candidates, a
zero-based sample offset, and one through 16 samples. The offset plus the
requested count cannot exceed 277. The engine shifts the base seed by the
sample offset and uses the same paired sample schedule as the original review.
Each result includes raw win and residual sums, terminal counts, and per-level,
per-player score sums and sample counts. Combining these values preserves
equity across variable-length games. Above 21 bag tiles, the batch plays two
future moves and also returns each trial's win and leave residual. Pass the
complete, offset-ordered batches per candidate to `finishShortReview`. It
combines the original values in native precision and returns the monolithic
review result, including its metadata and tie order.

`simulateDrawBatch` uses the same offset and sample limits for one recorded
action. A supplied win estimate in the range zero through one reuses a
matching completed review. Pass `-1` to compute the unconditional estimate.
The engine checks physical draws in both cases. It returns before and after
sums plus the draw metadata. The estimates are exactly equal for a move with
no draw.

Both batch APIs return the offset and the number of complete samples. They
check the eight-second budget between trials. The draw call completes both
estimates for the current sample before checking the budget. One trial can
exceed the budget. Legacy synchronous review and draw exports remain available.
`simulateReviewDrawWithBaseline` also accepts a completed matching unconditional
estimate as its last argument. Use it when the position, recorded move, seed and
sample count match. The conditioned draw retains the same trial schedule.

Run `python3 -m unittest -v test_terminal_batches` to check split and monolithic
results, the native tie order, conditioned draws, batch limits, and the
cooperative budget in real browser WASM.

## Exact final-reply optimization

The final solver keeps a bounded maximum-score move cache keyed by the physical board, blank flags, and the acting rack. The cache is used only for empty-bag Crossplay positions, where static equity equals move score. Score-dependent two-turn choices keep their separate full-information key.

After the existing reply bound, an alternative cannot improve the current result if any legal final reply reaches `next.spread(actor) - bestSpread`. The generator can stop at that witness. If no witness exists, it completes the normal search and supplies the exact maximum-score move with the original tie order. Witnesses are never stored as exact maxima. These reply bounds preserve the score returned for a searched reply. Earlier future choices use the approximate policy described above.

Focused real-WASM checks include score changes, wins, ties, physical blank identity, and partitioned equity. A cold subset comparison preserved every result and sufficient statistic. Full user-workload timings are recorded in the work-item report.

The final, preempty, and maximum-score caches use bounded LRU eviction with the existing 32,768-entry limits. A shared utility owns keys once in stable list nodes and uses string views for lookup. This preserves a new working set after earlier game positions fill the cache; arbitrary unordered-map iteration is not an eviction policy. A native C++ regression compiles the exact header from the source patch and checks working-set retention, hit promotion, bounded capacity, and physical binary keys.

## Wider look

The review compares the 15 best plays by static equity and the move played. Static equity can rank a good play far down, and with blanks one play spelled many ways can fill all 15 places. `wider-search.js` adds a second stage for every turn with tiles in the bag:

- It takes the top 70 plays (250 with 7 or fewer bag tiles) and the 10 highest scores. Spellings of one blank play count once.
- All of them get 16 samples. Those within 12 points of win chance of the best option go to 48, together with up to 16 other spellings of each of the three best plays. Those within 4 points, at most 8, get the full count. The three highest scores always do.
- Every sample uses the review's seed and trial offsets, so values compare directly with the first options.

The result is saved beside the review result under its own key (`wider-search-v1`), and `AnalysisCache.get(turn, 'review')` returns both as one list. The saved review result does not change, so older app versions keep working. Games analyzed before this stage get it in the background, and their grades change together when every turn has been looked at.

## Late-game sample profile

Full analysis selects a fixed paired-sample profile from the starting bag and
existing browser worker budget. With1–7 bag tiles, all devices use192
samples. With8–21 bag tiles, one-worker
devices use128 and devices with two or more workers use192. Empty bags and bags above21
retain277. Previews retain64 on all devices. Every chosen move and its draw
comparison uses the actual profile count and must reach the official terminal
state in every terminal trial. A smaller full result is complete for its
profile, not an incomplete277-sample result. Its sampling uncertainty is larger.

Cache identities contain the actual count. Review-seed hashing normalizes
public full profiles for bags1–21 back to277 to preserve the prior sample-world
prefix. Explicit configured sample overrides and native diagnostic requests
remain available. Saved full results must use one of the supported counts for
their bag range. The server does not infer the user's device budget.

## Hindsight position values

`evaluateKnownStateBatch(stateJson, iterations, seed, offset, count)` evaluates
one canonical position under the existing continuation policy. Its
`informationModel` is `hindsight-state-v1`; its `policyVersion` is
`hindsight-state-v1/crossplay-endgame-v3/known-drain-v1`. It is separate from player-information
move grades and draw-luck estimates.

The JSON state contains `grid`, two owner-oriented `racks` and `scores`,
`toMove` (0 for owner or 1 for opponent), `bagCount`, and `finalTurnsRemaining`.
An optional `pendingDraw` has `player`, `count`, and physical `returnedTiles`.
The move is already applied: the pending refill consumes no new turn or score.
Exchange returns stay outside the bag until the draw completes. All physical
tiles, including board blanks and short final racks, must conserve the known
Crossplay distribution. Missing hands are errors, not sampled substitutes.

Each seeded trial keeps both current racks fixed and samples only future bag
order. The root first checks for a guaranteed winning placement that empties a bag
of1–7 tiles. That move draws all remaining tiles, so the resulting racks
are known without future-order information. The existing exact two-final-turn
solver proves the win. A separate cache includes both racks. If no such win
is proved, the root uses the existing actor-visible policy. Future turns keep
that policy; no recorded move is forced. This is a bounded improvement to the
policy, not a complete optimal-play solver. Pending draws resolve before the horizon
starts. Settled bags of21 or fewer play to the official finish; larger bags use
the existing three-action horizon (policy root plus two future actions) and
Bogowin estimate. Reaching a final empty bag by refill sets two final turns.
Known-state advancement bypasses legacy history-based unknown-rack repairs;
those repairs must never redistribute these complete physical hands.

The result returns owner-oriented `winSum`, `win`, actual `samples`/`completed`,
`terminalSamples`, sample `offset`, `seed`, `iterationsRequested`, input
`bagCount`, resolved `settledBagCount`, and horizon/model metadata. Batches
contain1–16 samples, with offsets bounded by the requested1–277 sample total.
The existing private-information review/draw APIs retain their behavior.

Run `python3 -m pytest -q test_hindsight_simulation.py` for root-policy,
owner-orientation, empty/short-rack, pending-refill, exchange, split-offset,
physical-inventory, malformed-JSON and same-module private-analysis checks.


## Perfect Info move values

`simulateKnownCandidateBatch(beforeStateJson, candidates, iterations, seed,
offset, count)` evaluates each supplied legal action with both current racks
fixed. It uses the same physical-state parser as `evaluateKnownStateBatch`.
The input must be a settled owner-oriented state with no `pendingDraw` field.
The mover is `toMove`; an empty bag requires one or two final turns remaining.
Each candidate contains `action`, `position`, `tiles`, and its integer `score`.
The engine validates the action and score. It does not generate candidates.
Returned move identities preserve the supplied fields, including assigned blanks.

The information model is `perfect-info-move-v1` and the policy version is
`crossplay-endgame-v3`. Wins use the mover's view for either owner orientation.
Each trial forces the supplied root action, then uses the existing actor-visible
continuation policy. Only the remaining known bag is shuffled. The trial seed
depends on the supplied seed and sample offset, independently of candidate order
or sample profile. Exchanges retain draw-before-return behavior. Complete known
hands bypass history-based rack repair.

The starting bag selects the horizon, as it does for private review: at most21
tiles plays to the official finish; more than21 plays the candidate and two
future actions, then uses Bogowin. It does not evaluate a post-move H position,
which would add an action and can change the bag cutoff.

The API accepts1–8 candidates,1–277 requested samples, and1–16 samples per
batch. The offset plus count must fit the requested total. Every candidate
returns the exact batch count, raw `winSum`, mean `win`, and `terminalSamples`.
Terminal batches must finish every trial. Errors return no partial move list.
The result also returns actor, seed, starting bag/countdown, requested and
completed counts, sample offset, candidate count, total playaheads, and horizon
metadata. The existing private review/draw and H APIs retain their behavior.

Run `python3 -m unittest -v test_perfect_info_simulation` for forced winning and
losing actions, both actor views, blank/pass/exchange identities, fixed current
hands, future-input independence, bag0/1/7/8/21/22 horizons, paired offsets and
candidate order, sample-profile prefixes, invalid inputs, and same-module legacy
result checks.


## Fixed private Best policy state values

`evaluatePolicyStateBatch(stateJson, policyJson, iterations, seed, offset, count)`
adds a separate state evaluator. The information model is
`private-best-state-v1`; the policy version is
`private-best-state-v1/crossplay-endgame-v3/terminal-v1`. The existing H, Perfect
Info, private review, and private draw APIs keep their previous behavior.

`stateJson` uses the known physical state schema above, including pending
refills and draw-before-return exchanges. Both current racks stay fixed. Each
trial samples only future bag order. All starting bag sizes play to the official
finish. Results use the existing owner-oriented H fields, with `plies: -1`,
`playToEnd: true`, `simulationMode: "play-to-end"`, and one terminal sample for
each completed trial. The API accepts 1–277 requested samples and batches of
1–16, with the same deterministic seed and offset schedule as the known-state
API. A trial that does not finish within the existing 1,000-action bound returns
an error; it never becomes a short-horizon estimate.

`policyJson` is a JSON array of `{state, move}` entries. Each state must be a
complete, settled known physical state. Each move has `action`, `position`,
`tiles`, and integer `score`; the engine validates legality and score. It builds
one immutable action table keyed by the board and physical blank flags, acting
player's physical rack and identity, both public scores, bag count, and final
turns remaining. The key excludes the opponent rack and future bag order.
Identical entries are allowed; conflicting actions for the same private
information return an error. The engine validates every entry before a trial
starts.

The same table applies at the root and at every future decision. An unmatched
state uses `crossplayFutureMove`, including its existing exact empty-bag solver.
The new evaluator does not use the H API's known-rack draining override. Table
actions come from private simulation outside this API. It does not run nested
simulations or choose actions from hindsight move values.

With one fixed policy and a terminal horizon, a state that follows the policy's
chosen action and its pre-draw successor have the same conditional value. The
page can reuse that one sampled value when the recorded action is Best.
Conditioning the pending refill on the observed rack then measures draw luck.
Separate Monte Carlo calls can still differ through sampling noise.

Run `python3 -m unittest -v test_policy_state_simulation` for real-WASM checks
of root and future actions, hidden-rack-independent activation, owner
orientation, pending placement and exchange refills, duplicate conflicts,
validation, deterministic offsets, terminal full-bag play, and legacy parity.
A focused run of the policy, H, Perfect Info, private draw, and terminal batch
suites passed 40 tests. Fourteen complete legacy API result objects also matched
the preceding artifact exactly across bags 0/1/7/8/21/22, private draw, and opening
deal calls.

On the synthetic empty-board fixture (`AEIRST?` versus `BCDLNOU`, seed
123456789), Chromium engine times were 224 ms for 8 samples, 425 ms for 16,
and 1,597 ms for 64. The preceding three-action H evaluator took 70, 141,
and 579 ms. All new samples reached the finish. These are local fixture timings,
not a bound for all boards. The scratch build used the source worktree at
`/Users/kyle.condron/.codex/worktrees/quackle-endgame-speed`; only the tested
loader and WASM were copied to the app. The data artifact stayed byte-identical.
