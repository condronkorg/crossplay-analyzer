/* Position results are shared by grading, turn details, and the win trend. */
(function(root) {
  'use strict';
  const samples = (bag, configured) => (typeof module !== 'undefined' && module.exports
    ? require('./bag-emptying-analysis.js') : root.CrossplayBagEmptying).fullIterations(Number(bag), configured);
  const ENDGAME_POLICY = 'crossplay-endgame-v3';
  const wider = () => typeof module !== 'undefined' && module.exports ? require('./wider-search.js') : root.CrosscheckWider;
  class AnalysisCache {
    constructor(saved = {}, parameters = {}) {
      this.results = { ...saved };
      this.parameters = { moveCount: 15, iterations: 277, plies: 2, terminalBagLimit: 21,
        trendMoveCount: 1, trendIterations: 80, previewMoveCount: 5, previewIterations: 64, ...parameters };
      this.pending = new Map();
      this.errors = new Map();
    }

    // Review results include the actual action and use paired sampling. Keep
    // legacy keys intact for custom move analysis and existing saved results.
    key(turn, kind) {
      const p = this.parameters;
      if (kind === 'draw' || kind === 'draw-preview') {
        const values = ['quackle-rack-draw-v1', kind, turn.grid, turn.rack,
          Number(turn.mover_score) || 0, Number(turn.other_score) || 0,
          Number(turn.bag_count), Number(turn.bag_count) === 0 ? Number(turn.final_turns_remaining) : 0,
          kind === 'draw-preview' ? p.previewIterations : samples(turn.bag_count, p.iterations), p.plies, p.terminalBagLimit,
          String(turn.action || ''), String(turn.swapped_tiles || ''), turn.rack_after ?? null, 'rack-draw-v1'];
        if (Number(turn.bag_count) <= 21) values.push(ENDGAME_POLICY);
        return JSON.stringify(values);
      }
      const review = kind === 'review' || kind === 'preview';
      const sampled = review || kind === 'simulation' || kind === 'trend';
      const values = [review ? 'quackle-review-v1' : 'quackle-position-v1', kind, turn.grid, turn.rack,
        Number(turn.mover_score) || 0, Number(turn.other_score) || 0,
        Number(turn.bag_count), Number(turn.bag_count) === 0 ? Number(turn.final_turns_remaining) : 0,
        kind === 'preview' ? p.previewMoveCount : kind === 'trend' ? p.trendMoveCount : p.moveCount,
        kind === 'preview' ? p.previewIterations : kind === 'simulation' || kind === 'review' ? samples(turn.bag_count, p.iterations) : kind === 'trend' ? p.trendIterations : 0,
        sampled ? p.plies : 0, sampled ? p.terminalBagLimit : 0];
      if (!sampled && Number(turn.bag_count) >= 1 && Number(turn.bag_count) <= 7) values.push('crossplay-equity-v1');
      if (review) values.push(String(turn.action || ''), String(turn.swapped_tiles || ''), 'paired-review-v1');
      if (sampled && Number(turn.bag_count) <= 21) values.push(ENDGAME_POLICY);
      if (['review', 'simulation'].includes(kind) && Number(turn.bag_count) >= 1 &&
          Number(turn.bag_count) <= 7) values.push('crossplay-low-bag-equity-v2');
      return JSON.stringify(values);
    }

    // Both profiles use the full review seed, so preview samples match its prefix.
    seed(turn) {
      // Keep the same sampled worlds when the endgame policy changes.
      const identity = JSON.parse(this.key(turn, 'review'));
      if (identity.at(-1) === 'crossplay-low-bag-equity-v2') identity.pop();
      if (identity.at(-1) === ENDGAME_POLICY) identity.pop();
      if (this.parameters.iterations === 277 && Number(turn.bag_count) >= 1 && Number(turn.bag_count) <= 21) identity[9] = 277;
      let hash = 2166136261;
      for (const character of JSON.stringify(identity)) {
        hash ^= character.charCodeAt(0);
        hash = Math.imul(hash, 16777619);
      }
      return hash >>> 0;
    }

    // A review comes with the plays the wider look added, once that look is in (wider-search.js).
    get(turn, kind) {
      const result = this.results[this.key(turn, kind)] || null;
      return result && kind === 'review' ? wider().merge(result, this.results[this.widerKey(turn)]) : result;
    }

    widerKey(turn) { return wider().key(this.key(turn, 'review')); }

    // compute receives a callback to report that the engine has started the
    // work; a cancelled request that already started is still shared.
    request(turn, kind, compute, signal, options = {}) {
      return this.requestKey(this.key(turn, kind), compute, signal, options);
    }

    async requestKey(key, compute, signal, { priority = 0, onPromote } = {}) {
      if (this.results[key]) return this.results[key];
      const existing = this.pending.get(key);
      if (existing && (!existing.signal?.aborted || existing.started)) {
        if (priority > existing.priority) {
          existing.priority = priority;
          // Expanded work can still have queued batches after it has started.
          // The initial compute callback may also be waiting for its microtask.
          queueMicrotask(() => existing.onPromote?.(existing.priority));
        }
        return existing.promise;
      }
      this.errors.delete(key);
      const entry = { signal, started: false, priority, onPromote };
      entry.promise = Promise.resolve().then(() => compute(() => { entry.started = true; })).then(result => {
        this.results[key] = result;
        return result;
      }).catch(error => {
        // Cancelled work is not a failure; the position is requested again when needed.
        if (error.name !== 'AbortError') this.errors.set(key, error.message);
        throw error;
      }).finally(() => {
        if (this.pending.get(key) === entry) this.pending.delete(key);
      });
      this.pending.set(key, entry);
      return entry.promise;
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = AnalysisCache;
  else root.AnalysisCache = AnalysisCache;
})(typeof window !== 'undefined' ? window : globalThis);
