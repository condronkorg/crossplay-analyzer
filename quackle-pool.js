/* Runs Quackle requests on a few workers so independent positions are analyzed in parallel. */
(function (root) {
  'use strict';
  const Bag =
    typeof module !== 'undefined' && module.exports
      ? require('./bag-emptying-analysis.js')
      : root.CrossplayBagEmptying;
  function abortError() {
    const error = new Error('Quackle request cancelled.');
    error.name = 'AbortError';
    return error;
  }

  class QuackleWorkerPool {
    static browserSize() {
      return Bag.browserWorkerBudget();
    }

    static forBrowser() {
      return new QuackleWorkerPool({
        createWorker: () => new Worker('quackle-worker.js'), size: this.browserSize()
      });
    }

    constructor({ createWorker, size = 1, timeout = 120000 } = {}) {
      this.createWorker = createWorker;
      this.maxSize = Math.max(1, size);
      this.size = this.maxSize;
      this.timeout = timeout;
      this.slots = [];
      this.queue = [];
      this.nextId = 0;
      this.sequence = 0;
      this.partial = new Map();
      this.reviewPrefixes = new Map();
      this.batchJobs = new Map();
      this.batchOptions = new Map();
      this.generation = 0;
      this.held = false;
      this.shortReviewBatch = undefined;
      this.capabilityCheck = null;
    }

    // Higher priorities run first; equal priorities run in request order.
    // Aborting a signal only cancels work that has not reached a worker yet.
    run(type, payload = {}, options = {}) {
      if (type === 'evaluateKnownState') return this.runKnownState(payload, options);
      if (type === 'evaluatePolicyState') return this.runKnownState(payload, options, true);
      if (type === 'simulatePerfectInfo') return this.runPerfectInfo(payload, options);
      if (type === 'simulateWider') return this.runBatched(type, payload, options);
      const terminal = Number.isInteger(payload.bagCount) &&
        payload.bagCount >= 0 && payload.bagCount <= 21;
      if (terminal && ['simulateReview', 'simulateKibitz', 'simulateMove', 'simulateDraw'].includes(type))
        return this.runBatched(type, payload, options);
      const coldPreview = this.size === 1 && this.shortReviewBatch === undefined && payload.iterations === 64;
      if (type === 'simulateReview' && Number.isInteger(payload.bagCount) && payload.bagCount > 21 &&
          payload.iterations > 16 && !coldPreview) return this.runShortReview(payload, options);
      return this.runSingle(type, payload, options);
    }

    async runShortReview(payload, options) {
      const generation = this.generation;
      if (options.signal?.aborted) throw abortError();
      if (this.shortReviewBatch === undefined) {
        this.capabilityCheck ||= this.runSingle('init',{}, {priority:options.priority})
          .finally(() => { if (generation === this.generation) this.capabilityCheck = null; });
        await this.capabilityCheck;
      }
      if (generation !== this.generation || options.signal?.aborted) throw abortError();
      return this.shortReviewBatch
        ? this.runBatched('simulateReview',payload,options)
        : this.runSingle('simulateReview',payload,options);
    }

    runPerfectInfo(payload, options = {}) {
      const PI = typeof module !== 'undefined' && module.exports
        ? require('./perfect-info-analysis.js') : root.CrossplayPerfectInfo;
      let state, moves, key;
      try {
        state = PI.beforeState(payload.state); moves = PI.normalizeMoves(payload.moves);
        key = 'perfect:' + PI.key(state,moves,payload.iterations);
        if (payload.seed !== undefined && payload.seed !== PI.seed(state)) throw Error('Invalid Perfect Info seed.');
      } catch (error) { return Promise.reject(error); }
      if (options.signal?.aborted) return Promise.reject(abortError());
      const generation = this.generation, existing = this.batchJobs.get(key);
      if (existing) {
        if (options.priority !== undefined && existing.options.taskKey)
          this.promote(existing.options.taskKey,options.priority);
        return existing.promise.catch(error => {
          if (error.name === 'AbortError' && !options.signal?.aborted && generation === this.generation)
            return this.runPerfectInfo(payload,options);
          throw error;
        });
      }
      const onStart = options.onStart; let started = false;
      options = {...options,onStart:() => { if (!started) { started=true; onStart?.(); } }};
      if (options.taskKey) this.batchOptions.set(options.taskKey,options);
      const active = () => { if (options.signal?.aborted || generation !== this.generation) throw abortError(); };
      const compute = async () => {
        active();
        const checkpoint = this.partial.get(key) || {chunks:new Map()};
        if (checkpoint.result) return checkpoint.result;
        const tasks = [];
        for (let start=0;start<moves.length;start+=4) {
          const group=moves.slice(start,start+4);
          for (let offset=0;offset<payload.iterations;offset+=16) {
            const id=start+':'+offset;
            if (!checkpoint.chunks.has(id)) tasks.push({id,moves:group,offset,count:Math.min(16,payload.iterations-offset)});
          }
        }
        let next=0,failure=null;
        const lane = async () => {
          while (!failure) {
            try {
              active(); const task=tasks[next++]; if (!task) return;
              const result=await this.runSingle('simulateKnownCandidateBatch',
                {state,moves:task.moves,iterations:payload.iterations,seed:PI.seed(state),offset:task.offset,count:task.count},options);
              if (generation !== this.generation) throw abortError();
              if (!PI.validResult(result,state,task.moves,payload.iterations,task.offset,task.count))
                throw Error(result?.error || 'Incomplete Perfect Info batch.');
              // A completed running batch remains useful after navigation cancels queued work.
              checkpoint.chunks.set(task.id,result); this.saveCheckpoint(key,checkpoint);
            } catch (error) { failure ||= error; }
          }
        };
        await Promise.all(Array.from({length:Math.min(this.size,tasks.length)},lane));
        if (generation !== this.generation) throw abortError();
        if (failure) throw failure;
        active();
        const result=PI.combine(state,moves,payload.iterations,[...checkpoint.chunks.values()]);
        checkpoint.result=result; this.saveCheckpoint(key,checkpoint);
        return result;
      };
      const promise=compute().finally(() => {
        if (this.batchOptions.get(options.taskKey) === options) this.batchOptions.delete(options.taskKey);
        if (this.batchJobs.get(key)?.promise === promise) this.batchJobs.delete(key);
      });
      this.batchJobs.set(key,{promise,options});
      return promise;
    }

    runKnownState(payload, options = {}, policyMode = false) {
      const node = typeof module !== 'undefined' && module.exports;
      const H = policyMode ? (node ? require('./policy-timeline.js') : root.CrossplayPolicy)
        : (node ? require('./hindsight-timeline.js') : root.CrossplayHindsight);
      let state, policy, key, seed;
      try {
        state = H.canonical(payload.state);
        if (policyMode) {
          policy = H.makePolicy(payload.policy?.entries);
          if (policy.id !== payload.policy.id) throw Error('Invalid private policy identity.');
        }
        key = (policyMode ? 'policy:' : 'known:') + H.key(state,payload.iterations,policy);
        seed = H.seed(state,policy);
        if (policyMode && payload.seed !== undefined && payload.seed !== seed) throw Error('Invalid private policy seed.');
      } catch (error) { return Promise.reject(error); }
      const valid = (result,offset=0,count=payload.iterations) => policyMode
        ? H.validResult(result,state,payload.iterations,policy,offset,count)
        : H.validResult(result,state,payload.iterations,offset,count);
      if (options.signal?.aborted) return Promise.reject(abortError());
      const generation = this.generation;
      const existing = this.batchJobs.get(key);
      if (existing) {
        if (options.priority !== undefined && existing.options.taskKey)
          this.promote(existing.options.taskKey,options.priority);
        return existing.promise.catch(error => {
          if (error.name === 'AbortError' && !options.signal?.aborted && generation === this.generation)
            return this.runKnownState(payload,options,policyMode);
          throw error;
        });
      }
      if (policyMode) {
        const onStart = options.onStart; let started = false;
        options = {...options,onStart:() => { if (!started) { started=true; onStart?.(); } }};
      }
      if (options.taskKey) this.batchOptions.set(options.taskKey, options);
      const compute = async () => {
        if (policyMode) return this.computePolicyState(key, {...payload,state,policy,seed}, options, generation, H, valid);
        const previous = this.partial.get(key);
        let sums = previous ? {samples:previous.samples, winSum:previous.winSum, terminalSamples:previous.terminalSamples}
          : {samples: 0, winSum: 0, terminalSamples: 0};
        let last = previous?.last;
        while (sums.samples < payload.iterations) {
          if (options.signal?.aborted || generation !== this.generation) throw abortError();
          const offset = sums.samples, count = Math.min(16, payload.iterations - offset);
          const result = await this.runSingle('evaluateKnownStateBatch',
            {...payload,state,seed,offset,count},options);
          if (options.signal?.aborted || generation !== this.generation) throw abortError();
          if (!valid(result,offset,count))
            throw new Error(result?.error || 'Incomplete position WP batch.');
          sums = {samples:sums.samples+count, winSum:sums.winSum+result.winSum,
            terminalSamples:sums.terminalSamples+result.terminalSamples};
          last = result; this.saveCheckpoint(key, {...sums, last});
        }
        const result = {...last, ...sums, completed:sums.samples, iterationsCompleted:sums.samples,
          offset:0, win:sums.winSum/sums.samples};
        if (!valid(result)) throw new Error('Incomplete position WP.');
        return result;
      };
      const promise = compute().finally(() => {
        if (this.batchOptions.get(options.taskKey) === options) this.batchOptions.delete(options.taskKey);
        if (this.batchJobs.get(key)?.promise === promise) this.batchJobs.delete(key);
      });
      this.batchJobs.set(key, {promise, options});
      return promise;
    }

    async computePolicyState(key, payload, options, generation, policyApi, valid) {
      const {prefix, ...request} = payload;
      const {state, policy, iterations} = request;
      const checkpoint = this.partial.get(key) || {chunks: new Map()};
      if (checkpoint.result) return checkpoint.result;
      if (iterations > 64) {
        const recent = this.partial.get('policy:' + policyApi.key(state,64,policy))?.result;
        const preview = prefix ?? recent;
        if (policyApi.validResult(preview,state,64,policy)) checkpoint.prefix = preview;
      }
      const start = checkpoint.prefix?.samples ?? 0;
      const offsets = [];
      for (let offset = start; offset < iterations; offset += 16) {
        if (!checkpoint.chunks.has(offset)) offsets.push(offset);
      }

      let next = 0, failure = null;
      const lane = async () => {
        while (!failure) {
          try {
            if (options.signal?.aborted || generation !== this.generation) throw abortError();
            const offset = offsets[next++];
            if (offset === undefined) return;
            const count = Math.min(16, iterations - offset);
            const batch = await this.runSingle('evaluatePolicyStateBatch', {...request,offset,count}, options);
            if (generation !== this.generation) throw abortError();
            if (!valid(batch,offset,count)) throw new Error(batch?.error || 'Incomplete position WP batch.');
            checkpoint.chunks.set(offset,batch);
            this.saveCheckpoint(key,checkpoint);
          } catch (error) { failure ||= error; }
        }
      };
      await Promise.all(Array.from({length: Math.min(this.size,offsets.length)}, lane));
      if (generation !== this.generation || options.signal?.aborted) throw abortError();
      if (failure) throw failure;

      let winSum = checkpoint.prefix?.winSum ?? 0;
      let terminalSamples = checkpoint.prefix?.terminalSamples ?? 0;
      let last;
      for (let offset = start; offset < iterations; offset += 16) {
        last = checkpoint.chunks.get(offset);
        winSum += last.winSum;
        terminalSamples += last.terminalSamples;
      }
      const result = {...last, winSum, terminalSamples, offset:0, samples:iterations,
        completed:iterations, iterationsCompleted:iterations, win:winSum/iterations};
      if (!valid(result)) throw new Error('Incomplete position WP.');
      checkpoint.result = result;
      this.saveCheckpoint(key,checkpoint);
      return result;
    }

    runBatched(type, payload, options) {
      const key = JSON.stringify([type, payload]);
      if (options.signal?.aborted) return Promise.reject(abortError());
      if (!Number.isInteger(payload.iterations) || payload.iterations < 1 || payload.iterations > 277)
        return Promise.reject(new Error('Simulation iterations must be between 1 and 277.'));
      const generation = this.generation;
      const existing = this.batchJobs.get(key);
      if (existing) {
        if (options.priority !== undefined && existing.options.taskKey)
          this.promote(existing.options.taskKey, options.priority);
        return existing.promise.catch((error) => {
          if (
            error.name === 'AbortError' &&
            !options.signal?.aborted &&
            generation === this.generation
          )
            return this.runBatched(type, payload, options);
          throw error;
        });
      }
      const onStart = options.onStart;
      let started = false;
      options = { ...options, onStart: onStart && (() => {
        if (started) return;
        started = true;
        onStart();
      }) };
      if (options.taskKey) this.batchOptions.set(options.taskKey, options);
      const active = () => {
        if (options.signal?.aborted || generation !== this.generation) throw abortError();
      };
      const compute = type === 'simulateWider' ? this.computeWider(key, payload, options, generation, active)
        : type === 'simulateDraw'
        ? this.computeDraw(key, payload, options, generation, active)
        : this.computeReview(key, type, payload, options, generation, active);
      const promise = compute.finally(() => {
        if (this.batchOptions.get(options.taskKey) === options)
          this.batchOptions.delete(options.taskKey);
        if (this.batchJobs.get(key)?.promise === promise) this.batchJobs.delete(key);
      });
      this.batchJobs.set(key, {promise, options});
      return promise;
    }

    saveCheckpoint(key, state) {
      this.partial.set(key, state);
      while (this.partial.size > 16) {
        const old = [...this.partial.keys()].find(id => id !== key && !this.batchJobs.has(id));
        if (!old) break;
        this.partial.delete(old);
      }
    }

    reviewPrefix(type, payload, state) {
      if (type !== 'simulateReview' || typeof payload.gridJson !== 'string') return;
      const {gridJson,rack,playerScore,opponentScore,bagCount,finalTurnsRemaining,played,seed,iterations} = payload;
      const key = JSON.stringify([gridJson,rack,playerScore,opponentScore,bagCount,finalTurnsRemaining,played,seed]);
      const grid = JSON.parse(gridJson);
      const Review = typeof module !== 'undefined' && module.exports
        ? require('./review-analysis.js') : root.CrossplayReview;
      const identity = move => {
        const placement = Review.placementKey(move,grid);
        return placement === null ? null : JSON.stringify([placement,move.score,move.leave]);
      };
      if (iterations === 64 && state.sums.every(sum=>sum.samples===64 && (sum.statistics || sum.parts))) {
        const prefix = new Map(state.plan.moves.map((move,i)=>[identity(move),state.sums[i]]));
        prefix.delete(null);
        this.reviewPrefixes.delete(key);
        this.reviewPrefixes.set(key,prefix);
        if (this.reviewPrefixes.size > 64) this.reviewPrefixes.delete(this.reviewPrefixes.keys().next().value);
      } else if (iterations > 64) {
        const prefix = this.reviewPrefixes.get(key);
        if (!prefix) return;
        state.plan.moves.forEach((move,i)=>{
          const sum = prefix.get(identity(move));
          if (sum && !state.sums[i].samples) state.sums[i] = structuredClone(sum);
        });
      }
    }

    async computeReview(key, type, payload, options, generation, active) {
      const {bagCount, iterations} = payload;
      const expanded = bagCount >= 1 && bagCount <= 7 && [192, 277].includes(iterations);
      const short = bagCount > 21;
      let state = this.partial.get(key);
      active();
      if (!state) {
        const plan = await this.runSingle(
          expanded ? 'planBagEmptying' : 'planReviewSimulation',
          { ...payload, requestType: type },
          options,
        );
        active();
        if (plan.error) throw new Error(plan.error);
        state = Bag.create(plan);
        if (short) for (const sum of state.sums) sum.parts = [];
        this.reviewPrefix(type, payload, state);
        this.saveCheckpoint(key, state);
      }
      const lanes = Math.min(this.size, state.sums.length);
      const groupSize = Math.min(8, Math.ceil(state.sums.length / lanes));
      // Groups use disjoint candidates and keep the next sample offset per candidate.
      const reserved = new Set();
      let failure = null;
      const claimGroup = () => {
        active();
        const start = state.sums.findIndex((sum, index) =>
          sum.samples < iterations && !reserved.has(index));
        if (start < 0) return null;
        const offset = state.sums[start].samples;
        let end = start + 1;
        while (end < state.sums.length && end - start < groupSize &&
            state.sums[end].samples === offset && !reserved.has(end)) end++;
        for (let index = start; index < end; index++) reserved.add(index);
        return {start, end};
      };
      const runLane = async () => {
        while (!failure) {
          let group;
          try {
            group = claimGroup();
            if (!group) return;
            const {start, end} = group;
            while (!failure && state.sums[start].samples < iterations) {
              active();
              const offset = state.sums[start].samples;
              const count = Math.min(16, iterations - offset);
              const batch = await this.runSingle(
                'simulateReviewBatch',
                {
                  ...payload,
                  finalTurnsRemaining: state.plan.finalTurnsRemaining,
                  candidates: state.plan.moves.slice(start, end),
                  seed: state.plan.seed,
                  offset,
                  count,
                },
                options,
              );
              if (generation !== this.generation) throw abortError();
              if (batch.offset !== offset || batch.completed > count || batch.moves?.length !== end - start)
                throw new Error('Invalid candidate batch coverage.');
              if (short) {
                const {completed} = batch;
                if (!Number.isInteger(completed) || completed < 1 ||
                    batch.moves.some(move => move.samples !== completed || move.shortTrials?.length !== completed))
                  throw new Error('Incomplete two-ply batch.');
                batch.moves.forEach((move,i)=>{
                  const sum=state.sums[start+i];
                  sum.parts.push({...move,offset});
                  sum.samples += completed;
                });
              } else Bag.incorporate(state, { ...batch, start });
            }
          } catch (error) {
            failure ||= error;
          } finally {
            if (group) {
              for (let index = group.start; index < group.end; index++) reserved.delete(index);
            }
          }
        }
      };
      // A failed lane must settle its siblings before a retry can reuse state.
      await Promise.all(Array.from({length: lanes}, () => runLane()));
      if (generation !== this.generation) throw abortError();
      if (failure) throw failure;
      active();
      const result = short
        ? await this.runSingle('finishShortReview',{...payload,plan:state.plan,parts:state.sums.map(sum=>sum.parts)},options)
        : Bag.finish(state, iterations, expanded);
      active();
      if (iterations === 64) this.reviewPrefix(type, payload, state);
      this.partial.delete(key);
      return result;
    }

    // A quick look at plays outside the first options, in rounds; those that keep up with the best one get the
    // full count (wider-search.js). payload.known holds the options already simulated, the best one first.
    async computeWider(key, payload, options, generation, active) {
      const Wider = typeof module !== 'undefined' && module.exports ? require('./wider-search.js') : root.CrosscheckWider;
      const {known, iterations, seed, ...position} = payload, short = position.bagCount > 21;
      const run = async (type, body) => {
        active();
        const result = await this.runSingle(type, {...position, ...body}, options);
        if (generation !== this.generation) throw abortError();
        if (!result || result.error) throw new Error(result?.error || 'The wider look failed.');
        return result;
      };
      const entry = ({move, sure = false, form, others = []}) => ({move, sure, form, others, samples: 0, wins: 0, parts: [],
        sum: short ? null : Bag.create({moves: [move], bagEmptyingIndices: [], actualIndex: -1, seed,
          bagCount: position.bagCount, finalTurnsRemaining: 0})});
      let state = this.partial.get(key);
      if (!state) {
        const {plays, best, generated} = await run('planWider', {known});
        state = {best: entry({...best, move: known[0]}), plays: plays.map(entry), generated, round: 0};
        state.checked = state.plays.length;
        this.saveCheckpoint(key, state);
      }
      const simulate = async (entries, until) => {
        const groups = [];
        for (const entry of entries.filter(item => item.samples < until)) {
          const last = groups.at(-1);
          if (last && last.length < 8 && last[0].samples === entry.samples) last.push(entry); else groups.push([entry]);
        }
        let next = 0, failure = null;
        const lane = async () => {
          try {
            for (let group; !failure && (group = groups[next++]); ) while (!failure && group[0].samples < until) {
              const offset = group[0].samples, count = Math.min(16, until - offset);
              const batch = await run('simulateReviewBatch', {candidates: group.map(item => item.move), finalTurnsRemaining: 0, seed, offset, count});
              const {completed} = batch;
              if (batch.offset !== offset || !Number.isInteger(completed) || completed < 1 || completed > count ||
                  batch.moves?.length !== group.length || batch.moves.some(move => move.samples !== completed ||
                    (short && move.shortTrials?.length !== completed))) throw new Error('Invalid candidate batch coverage.');
              batch.moves.forEach((move, at) => {
                const entry = group[at];
                if (short) entry.parts.push({...move, offset});
                else Bag.incorporate(entry.sum, {...batch, moves: [move], start: 0});
                entry.wins += short ? move.shortTrials.reduce((sum, trial) => sum + trial[0], 0) : move.winSum ?? move.win * completed;
                entry.samples += completed;
              });
              this.saveCheckpoint(key, state);
            }
          } catch (error) { failure ||= error; }
        };
        await Promise.all(Array.from({length: Math.min(this.size, groups.length)}, lane));
        if (generation !== this.generation) throw abortError();
        if (failure) throw failure;
        active();
      };
      const {rounds, most, blanks} = Wider.LOOK, win = item => item.wins / item.samples;
      for (; state.round < rounds.length && (state.plays.length || (!state.round && state.best.others.length)); state.round++) {
        const [until, margin] = rounds[state.round], last = state.round === rounds.length - 1;
        await simulate([state.best, ...state.plays], until);
        const entries = state.plays.map(item => ({win: win(item), sure: item.sure, form: item.form}));
        const ahead = [state.best, ...state.plays].sort((a, b) => win(b) - win(a));
        state.plays = Wider.goOn(entries, win(state.best), margin, last ? most : Infinity).map(at => state.plays[at]);
        if (last) state.plays = state.plays.filter(item => item.form !== state.best.form || win(item) > win(state.best));
        if (state.round) continue;
        // The other spellings of the best plays join after the first round and catch up in the next one. One of the
        // best option's own is only worth adding when it does better.
        const spellings = ahead.slice(0, blanks.plays).flatMap(({form, others}) => others.map(move => entry({move, form})));
        state.plays.push(...spellings);
        state.checked += spellings.length;
      }
      await simulate(state.plays, iterations);
      const finished = !state.plays.length ? [] : short
        ? (await run('finishShortCandidates', {moves: state.plays.map(item => item.move), parts: state.plays.map(item => item.parts), iterations, seed})).moves
        : state.plays.map(item => Bag.finish(item.sum, iterations, false).moves[0]);
      const result = {model: Wider.MODEL, simulated: true, moves: finished, checked: state.checked, generated: state.generated,
        seed, bagCount: position.bagCount, iterationsRequested: iterations, iterationsCompleted: iterations};
      this.partial.delete(key);
      return result;
    }

    async computeDraw(key, payload, options, generation, active) {
      const {iterations, seed, beforeWin} = payload;
      const knownBeforeWin = [64, 96, 128, 192, 277].includes(iterations) && beforeWin?.samples === iterations &&
        beforeWin.seed === seed && Number.isFinite(beforeWin.win) && beforeWin.win >= 0 && beforeWin.win <= 1
        ? beforeWin.win : -1;
      const state = this.partial.get(key) || {samples: 0, beforeWinSum: 0, afterWinSum: 0};
      const review = typeof module !== 'undefined' && module.exports
        ? require('./review-analysis.js') : root.CrossplayReview;
      const turn = Bag.drawTurn(payload, payload.played || {});
      while (state.samples < iterations) {
        active();
        const offset = state.samples;
        const count = Math.min(16, iterations - offset);
        const batch = await this.runSingle('simulateDrawBatch', { ...payload, offset, count, knownBeforeWin }, options);
        if (generation !== this.generation) throw abortError();
        if (!Bag.validDrawBatch(batch, offset, count, knownBeforeWin))
          throw new Error('Invalid rack draw batch coverage.');
        const {completed, offset: _, beforeWinSum, afterWinSum, ...metadata} = batch;
        if (!review.validDrawResult({...metadata, iterationsRequested: completed}, turn, seed, completed))
          throw new Error('Quackle returned incomplete rack draw batch results.');
        state.samples += completed;
        state.beforeWinSum += beforeWinSum;
        state.afterWinSum += afterWinSum;
        state.metadata = metadata;
        this.saveCheckpoint(key, state);
      }
      active();
      const result = { ...state.metadata, iterationsRequested: iterations, iterationsCompleted: state.samples,
        beforeWin: knownBeforeWin === -1 ? state.beforeWinSum / iterations : knownBeforeWin,
        afterWin: knownBeforeWin !== -1 && state.metadata.drawCount === 0
          ? knownBeforeWin : state.afterWinSum / iterations };
      if (!review.validDrawResult(result, turn, seed, iterations))
        throw new Error('Quackle returned incomplete rack draw results.');
      this.partial.delete(key);
      return result;
    }

    runSingle(type, payload = {}, { priority = 0, signal, onStart, taskKey } = {}) {
      return new Promise((resolve, reject) => {
        if (signal?.aborted) return reject(abortError());
        const task = {
          type,
          payload,
          priority,
          order: ++this.sequence,
          resolve,
          reject,
          signal,
          onStart,
          taskKey,
        };
        if (signal) {
          task.onAbort = () => {
            const index = this.queue.indexOf(task);
            if (index < 0) return;
            this.queue.splice(index, 1);
            reject(abortError());
          };
          signal.addEventListener('abort', task.onAbort, { once: true });
        }
        this.queue.push(task);
        this.schedule();
      });
    }

    // A viewed turn can join and promote an existing background request.
    promote(taskKey, priority) {
      const options = this.batchOptions.get(taskKey);
      if (options) options.priority = Math.max(options.priority || 0, priority);
      const tasks = taskKey ? this.queue.filter((task) => task.taskKey === taskKey) : [];
      if (!tasks.length) return Boolean(options);
      for (const task of tasks) task.priority = Math.max(task.priority, priority);
      this.schedule();
      return true;
    }

    // While held, running requests finish but waiting ones stay in the queue.
    hold() {
      this.held = true;
    }

    release() {
      this.held = false;
      this.schedule();
    }

    schedule() {
      if (this.held) return;
      this.queue.sort((a, b) => b.priority - a.priority || a.order - b.order);
      for (const slot of this.slots) {
        if (!this.queue.length) return;
        if (slot.ready && !slot.task) this.send(slot, this.queue.shift());
      }
      // Each worker loads its own engine and dictionary, so start them only when work is waiting.
      let starting = this.slots.filter((slot) => !slot.ready).length;
      while (this.slots.length < this.size && this.queue.length > starting) {
        this.spawn();
        starting++;
      }
    }

    spawn() {
      const slot = { worker: this.createWorker(), ready: false, task: null };
      this.slots.push(slot);
      slot.worker.addEventListener('message', (event) => this.receive(slot, event.data || {}));
      slot.worker.addEventListener('error', (event) =>
        this.fail(slot, new Error(event.message || 'Quackle worker failed.')),
      );
      slot.worker.addEventListener('messageerror', () =>
        this.fail(slot, new Error('Quackle worker returned an unreadable response.')),
      );
      this.send(slot, { type: 'init', payload: {}, init: true });
    }

    send(slot, task) {
      if (task.signal) task.signal.removeEventListener('abort', task.onAbort);
      task.id = ++this.nextId;
      slot.task = task;
      if (task.onStart) task.onStart();
      this.startTimer(slot, task);
      try {
        slot.worker.postMessage({ id: task.id, type: task.type, payload: task.payload });
      } catch (error) {
        this.fail(slot, error);
      }
    }

    // Phones freeze a page in the background, workers included. Only time in which the page was running
    // counts, so a long pause doesn't fail every request the moment the page comes back.
    startTimer(slot, task) {
      const step = Math.min(5000, this.timeout);
      let left = this.timeout;
      const tick = () => {
        left -= step;
        if (left <= 0) this.fail(slot, new Error('Quackle request timed out. Try again to restart the engine.'));
        else task.timer = setTimeout(tick, Math.min(step, left));
      };
      task.timer = setTimeout(tick, step);
    }

    receive(slot, data) {
      const task = slot.task;
      if (!task || data.id !== task.id) return;
      clearTimeout(task.timer);
      slot.task = null;
      if (task.init) {
        if (data.error) return this.fail(slot, new Error(data.error));
        this.shortReviewBatch = data.result?.shortReviewBatch === true;
        slot.ready = true;
      } else if (data.error) task.reject(new Error(data.error));
      else task.resolve(data.result);
      this.schedule();
    }

    fail(slot, error) {
      const index = this.slots.indexOf(slot);
      if (index < 0) return;
      this.slots.splice(index, 1);
      slot.worker.terminate();
      const task = slot.task;
      slot.task = null;
      if (task) clearTimeout(task.timer);
      if (task && !task.init) task.reject(error);
      if (!slot.ready) {
        // A worker that cannot start is not retried; stop growing past the ones that work.
        this.size = Math.max(1, this.slots.length);
        if (!this.slots.length) this.rejectQueue(error);
      }
      this.schedule();
    }

    rejectQueue(error) {
      const queued = this.queue;
      this.queue = [];
      for (const task of queued) {
        if (task.signal) task.signal.removeEventListener('abort', task.onAbort);
        task.reject(error);
      }
    }

    stop(error = new Error('Quackle worker stopped')) {
      this.generation++;
      this.batchJobs.clear();
      this.batchOptions.clear();
      for (const slot of this.slots) {
        slot.worker.terminate();
        if (slot.task) {
          clearTimeout(slot.task.timer);
          if (!slot.task.init) slot.task.reject(error);
        }
      }
      this.slots = [];
      this.partial.clear();
      this.reviewPrefixes.clear();
      this.shortReviewBatch = undefined;
      this.capabilityCheck = null;
      this.size = this.maxSize;
      this.rejectQueue(error);
    }
  }
  if (typeof module !== 'undefined' && module.exports) module.exports = QuackleWorkerPool;
  else root.QuackleWorkerPool = QuackleWorkerPool;
})(typeof window !== 'undefined' ? window : globalThis);
