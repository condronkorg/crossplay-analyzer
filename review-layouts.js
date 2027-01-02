// Game review layouts.
//
// Phones (up to 820px wide) get two tabs, Game and Move. Swipe sideways to flip between them; each
// tab is a stack of full-screen pages, and each page slides up over the one before it.
// Wider screens get the desktop layout: move log | board | this move, with the game overview and
// the score and luck pages below, on the same stacked pages.
//
// renderReview() builds the review as before; after it runs, its sections are moved onto pages.
// They keep their classes, so the app's partial refreshes still find and replace them. Sections no
// page uses stay in a hidden holder. ?layout=classic, or CrossplayLayouts.set('classic'), keeps the
// classic single-page layout.
(() => {
  // Touch tablets (no mouse hover) use the phone design in both orientations: Game first, swipeable pages.
  const PHONE = window.matchMedia('(max-width: 820px), (hover: none) and (pointer: coarse) and (max-width: 1400px)');
  const LAYOUT_KEY = 'crossplay.reviewLayout';
  const LAYOUTS = ['auto', 'classic'];
  const PANES = {
    phone: [
      { key: 'game', label: 'Game', pages: [
        { key: 'summary', title: 'Summary', parts: ['.summary-panel'] },
        { key: 'chart', title: 'Win chance', explain: 'win-chance', parts: ['.game-chart'] },
        { key: 'moves', title: 'Moves', parts: ['.move-list-panel'] },
        { key: 'luck', title: 'Scores & luck', parts: ['.luck-page'] },
        { key: 'fun', title: 'Highlights', parts: ['.fun-panel'] }] },
      { key: 'move', label: 'Board', pages: [
        { key: 'board', title: 'Board', bare: true, parts: ['.turn-panel', '.alt-card'] },
        { key: 'detail', title: 'Move details', parts: ['.turn-meta', '.move-stats', '.walkthrough-tools'] },
        { key: 'options', title: 'All options', parts: ['.analysis-panel'] }] }
    ],
    desktop: [
      { key: 'desk', label: 'Review', pages: [
        { key: 'review', title: 'Moves', bare: true, columns: {
          log: ['.move-list-panel'], center: ['.turn-panel', '.alt-card'], side: ['.turn-meta', '.move-stats', '.analysis-panel'] } },
        { key: 'game', title: 'Game', columns: {
          left: ['.summary-panel'], right: ['.game-chart'] } },
        { key: 'fun', title: 'Highlights', columns: { left: ['.fun-panel'] } },
        { key: 'stats', title: 'Scores & luck', columns: { left: ['.luck-page'], right: ['.luck-panel'] } }] }
    ]
  };
  // Choosing a move on the Game tab, or an alternative to preview on the Board tab, shows it on the board.
  const JUMPS = [
    { from: 'game', selector: '.chart-pick-open, .key-moment, .luck-table button, .review-lesson button' },
    { from: 'move', selector: '.option-pick-open, .preview-best-move' },
    // Desktop shows the board beside the list, so a row there previews it at once.
    { from: 'desk', selector: '.previewable-move' }];

  const read = key => { try { return localStorage.getItem(key); } catch (_) { return null; } };
  const write = (key, value) => { try { localStorage.setItem(key, value); } catch (_) { /* private mode */ } };
  const pick = value => (value = String(value || '').toLowerCase()) && LAYOUTS.includes(value) ? value : null;

  let pinned = pick(new URL(window.location.href).searchParams.get('layout')) || pick(read(LAYOUT_KEY)) || 'auto';
  let tab = 'game';
  let shownReview = null;
  let pendingJump = false;
  let tabBar = null;
  const root = () => document.getElementById('reviewPanel');
  const layout = () => pinned === 'classic' ? 'classic' : PHONE.matches ? 'phone' : 'desktop';
  const panesNow = () => PANES[layout()] || [];
  const paneIndex = key => Math.max(0, panesNow().findIndex(pane => pane.key === key));
  const reviewNow = () => (typeof currentReview === 'undefined' ? null : currentReview);

  // ---------- Pages ----------
  function makePage(pane, page, index) {
    const section = document.createElement('section');
    section.className = 'reel-page' + (page.bare ? ' reel-page-bare' : '');
    section.dataset.page = page.key;
    section.setAttribute('aria-label', page.title);
    const card = document.createElement('div');
    card.className = 'reel-card';
    if (!page.bare) {
      const head = document.createElement('header');
      head.className = 'reel-page-head';
      const eyebrow = document.createElement('span');
      eyebrow.className = 'reel-eyebrow';
      eyebrow.textContent = pane.label + ' · ' + (index + 1) + ' of ' + pane.pages.length;
      const title = document.createElement('h2');
      title.textContent = page.title;
      if (page.explain && typeof window.explainable === 'function') window.explainable(title, page.explain);
      head.append(eyebrow, title);
      // On phones each page says how far the analysis is; wider screens have it in the top bar.
      if (layout() === 'phone' && typeof window.makeAnalysisChip === 'function' && reviewNow()) eyebrow.before(makeAnalysisChip());
      // On phones the favorite heart sits beside the Summary title; wider screens have it in the top bar.
      if (page.key === 'summary' && layout() === 'phone' && !viewingSharedGame && reviewNow()) title.after(makeFavoriteButton(reviewNow()));
      card.append(head);
    }
    const body = document.createElement('div');
    body.className = 'reel-body';
    card.append(body);
    const next = pane.pages[index + 1];
    if (next) {
      const hint = document.createElement('button');
      hint.type = 'button';
      hint.className = 'reel-next';
      hint.textContent = next.title;
      hint.setAttribute('aria-label', 'Next page: ' + next.title);
      hint.addEventListener('click', () => goPage(section.closest('.reel-pane'), index + 1, true));
      card.append(hint);
    }
    section.append(card);
    return section;
  }

  // The tab bar lives across re-renders, so the selected tab never redraws from scratch.
  function makeTabs(panes) {
    const bar = document.createElement('div');
    bar.className = 'reel-tabs';
    bar.setAttribute('role', 'tablist');
    bar.setAttribute('aria-label', 'Review');
    bar.dataset.layout = layout();
    // The highlight carries its own white copy of the labels, lined up with the real ones, so a label
    // is white exactly where the highlight covers it: mid-swipe, after a tap, or after a jump.
    const indicator = document.createElement('span');
    indicator.className = 'reel-tab-indicator';
    indicator.setAttribute('aria-hidden', 'true');
    const lit = document.createElement('span');
    lit.className = 'reel-tab-lit';
    for (const pane of panes) lit.append(Object.assign(document.createElement('span'), { textContent: pane.label }));
    indicator.append(lit);
    bar.append(indicator);
    for (const pane of panes) {
      const button = document.createElement('button');
      button.type = 'button';
      button.id = 'reel-tab-' + pane.key;
      button.setAttribute('role', 'tab');
      button.setAttribute('aria-controls', 'reel-pane-' + pane.key);
      button.dataset.tab = pane.key;
      button.textContent = pane.label;
      button.addEventListener('click', () => goTab(pane.key, true));
      bar.append(button);
    }
    bar.addEventListener('keydown', event => {
      const button = event.target.closest('[role="tab"]');
      if (!button || event.altKey || event.ctrlKey || event.metaKey) return;
      const index = panes.findIndex(pane => pane.key === button.dataset.tab);
      const next = event.key === 'Home' ? 0 : event.key === 'End' ? panes.length - 1
        : event.key === 'ArrowRight' ? (index + 1) % panes.length
        : event.key === 'ArrowLeft' ? (index + panes.length - 1) % panes.length : null;
      if (next === null) return;
      event.preventDefault();
      goTab(panes[next].key, true);
      bar.querySelector('[data-tab="' + panes[next].key + '"]').focus({ preventScroll: true });
    });
    return bar;
  }

  // Where each pane was, as a page and an offset into it, so a re-render puts you back.
  function capture() {
    const saved = { tab, panes: {} };
    root()?.querySelectorAll('.reel-pane').forEach(pane => {
      const offsets = pageOffsets(pane);
      const index = currentPage(pane, offsets);
      saved.panes[pane.dataset.pane] = { index, offset: Math.max(0, pane.scrollTop - offsets[index]) };
    });
    return saved;
  }

  function apply(saved = null) {
    const mode = layout();
    document.body.dataset.reviewLayout = mode;
    document.body.classList.toggle('review-unified', mode !== 'classic');
    const node = root();
    if (!node) return;
    node.classList.remove('reel-shell');
    if (mode === 'classic' || !node.querySelector(':scope > .review-body')) return;
    const review = reviewNow();
    if (review !== shownReview) { saved = null; tab = 'game'; }
    shownReview = review;
    const panes = PANES[mode];
    if (!panes.some(pane => pane.key === tab)) tab = panes[0].key;

    const holder = document.createElement('div');
    holder.className = 'reel-holder';
    holder.hidden = true;
    holder.append(...node.childNodes);
    const topbar = holder.querySelector('.review-topbar');
    const viewport = document.createElement('div');
    viewport.className = 'reel-viewport edge-fade';
    const track = document.createElement('div');
    track.className = 'reel-track';
    for (const pane of panes) {
      const element = document.createElement('div');
      element.className = 'reel-pane';
      element.id = 'reel-pane-' + pane.key;
      element.dataset.pane = pane.key;
      element.setAttribute('role', panes.length > 1 ? 'tabpanel' : 'region');
      if (panes.length > 1) element.setAttribute('aria-labelledby', 'reel-tab-' + pane.key);
      else element.setAttribute('aria-label', 'Game review pages');
      pane.pages.forEach((page, index) => {
        const section = makePage(pane, page, index);
        const body = section.querySelector('.reel-body');
        const groups = page.columns ? Object.entries(page.columns) : [[null, page.parts]];
        for (const [column, selectors] of groups) {
          let target = body;
          if (column) {
            target = document.createElement('div');
            target.className = 'reel-col reel-col-' + column;
            body.append(target);
          }
          for (const selector of selectors) {
            // A part may sit inside a section already placed (the flagged-move tools are inside the board panel).
            const part = holder.querySelector(selector) || section.querySelector(selector) || element.querySelector(selector) || track.querySelector(selector);
            if (part) target.append(part);
          }
        }
        element.append(section);
      });
      element.addEventListener('scroll', () => { markSliding(element); if (element.dataset.pane === tab) renderDots(); pageMoved(element); }, { passive: true });
      track.append(element);
    }
    track.addEventListener('scroll', onTrackScroll, { passive: true });
    track.addEventListener('scrollend', () => settled(track), { passive: true });
    const dots = document.createElement('nav');
    dots.className = 'reel-dots';
    dots.setAttribute('aria-label', 'Pages');
    viewport.append(track, dots);
    if (panes.length > 1 && tabBar?.dataset.layout !== mode) tabBar = makeTabs(panes);
    node.classList.add('reel-shell');
    node.append(...[topbar, panes.length > 1 ? tabBar : null, viewport, holder].filter(Boolean));
    setTab(tab, false);
    fitPages();
    layoutPanes();
    restore(saved);
    if (pendingJump) jump();
    // A page that grows or shrinks (analysis filling in) moves the snap anchors below it. Resize
    // observers run after layout and before paint, so the anchors move in the same frame.
    pageSizes?.disconnect();
    if (typeof ResizeObserver === 'function') {
      pageSizes = new ResizeObserver(holdPanes);
      track.querySelectorAll('.reel-page').forEach(page => pageSizes.observe(page));
    }
  }
  let pageSizes = null;

  // Re-measure the pages and keep the page you are looking at where it is. Without this, a page
  // above it that grows (the summary or the players filling in) pushes it down for a frame, and the
  // scroll snaps it back up the frame after: a shake.
  function holdPanes() {
    const held = [...(root()?.querySelectorAll('.reel-pane') || [])].map(pane => {
      const anchors = [...pane.querySelectorAll(':scope > .reel-anchor')];
      const tops = anchors.map(anchor => parseFloat(anchor.style.top) || 0);
      let index = 0;
      tops.forEach((top, at) => { if (top <= pane.scrollTop + pane.clientHeight * .4) index = at; });
      const offset = pane.scrollTop - (tops[index] || 0);
      // Scroll positions round to CSS pixels even when a snap anchor is fractional. Keep a snapped
      // page at its anchor instead of carrying that rounding error into the next size change.
      return { pane, index, offset: Math.abs(offset) < 1 ? 0 : offset, known: anchors.length > 0 };
    });
    fitPages();
    layoutPanes();
    for (const { pane, index, offset, known } of held) {
      if (!known || animating.has(pane)) continue;
      const offsets = pageOffsets(pane);
      const target = offsets[Math.min(index, offsets.length - 1)] + offset;
      if (Math.abs(pane.scrollTop - target) >= 1) pane.scrollTop = target;
    }
  }

  function restore(saved) {
    const node = root();
    const track = node.querySelector('.reel-track');
    if (saved?.tab && panesNow().some(pane => pane.key === saved.tab)) tab = saved.tab;
    node.querySelectorAll('.reel-pane').forEach(pane => {
      const position = saved?.panes?.[pane.dataset.pane];
      const offsets = pageOffsets(pane);
      const index = Math.min(position?.index || 0, offsets.length - 1);
      const height = pane.querySelectorAll(':scope > .reel-page')[index]?.offsetHeight || 0;
      pane.scrollTop = offsets[index] + Math.min(position?.offset || 0, Math.max(0, height - pane.clientHeight));
    });
    track.scrollLeft = paneIndex(tab) * track.clientWidth;
    setTab(tab);
    moveIndicator(track);
  }

  // ---------- Tabs ----------
  function setTab(key, dots = true) {
    tab = key;
    const node = root();
    node?.querySelectorAll('.reel-tabs [role="tab"]').forEach(button => {
      const selected = button.dataset.tab === key;
      if (button.getAttribute('aria-selected') !== String(selected)) button.setAttribute('aria-selected', String(selected));
      button.tabIndex = selected ? 0 : -1;
    });
    node?.querySelectorAll('.reel-pane').forEach(pane => pane.classList.toggle('active', pane.dataset.pane === key));
    if (dots) renderDots();
  }

  function goTab(key, smooth) {
    const track = root()?.querySelector('.reel-track');
    if (!track) return;
    const index = paneIndex(key);
    if (key !== tab) announce('tab-leaving');
    setTab(panesNow()[index].key);
    animate(track, 'scrollLeft', index * track.clientWidth, smooth ? TAB_SWITCH_MS : 0);
  }

  // The highlight under the tabs follows the swipe; the tab changes once its page is mostly in view.
  function moveIndicator(track) {
    const progress = track.scrollLeft / Math.max(1, track.clientWidth);
    tabBar?.style.setProperty('--tab-progress', Math.max(0, Math.min(panesNow().length - 1, progress)).toFixed(4));
    return progress;
  }

  function onTrackScroll(event) {
    const track = event.currentTarget;
    const progress = moveIndicator(track);
    const away = Math.abs(progress - Math.round(progress)) * track.clientWidth > 2;
    if (away && !trackAway && !animating.has(track) && !restoring) announce('tab-leaving');
    trackAway = away;
    const key = panesNow()[Math.round(progress)]?.key;
    if (key && key !== tab && !animating.has(track) && !restoring) setTab(key);
    // Browsers without scrollend: treat a short pause in scrolling as the swipe settling.
    clearTimeout(settleTimer);
    settleTimer = setTimeout(() => settled(track), 140);
  }
  // The review keeps the other tab's pages on the turn that is picked. It is told when a tab starts to slide away, so
  // that what slides in is up to date, and when a Game page has come to rest (Win chance opens on a turn of its own).
  let settleTimer = 0, pageTimer = 0, trackAway = false, restoring = false, restoreFrame = 0;
  const announce = name => document.dispatchEvent(new CustomEvent('crossplay:' + name));
  function settled(track) {
    clearTimeout(settleTimer);
    if (!animating.has(track) && tab === 'game') announce('page-shown');
  }
  function pageMoved(pane) {
    clearTimeout(pageTimer);
    if (pane.dataset.pane === 'game') pageTimer = setTimeout(() => announce('page-shown'), 140);
  }

  // ---------- Page positions ----------
  // Page tops in the pane's scroll space. Stacked pages are sticky, so add heights instead of reading offsetTop.
  function pageOffsets(pane) {
    const offsets = [];
    let top = 0;
    for (const page of pane.querySelectorAll(':scope > .reel-page')) {
      offsets.push(top);
      top += page.getBoundingClientRect().height;
    }
    return offsets.length ? offsets : [0];
  }

  function currentPage(pane, offsets = pageOffsets(pane)) {
    const probe = pane.scrollTop + pane.clientHeight * .4;
    let index = 0;
    offsets.forEach((top, at) => { if (top <= probe) index = at; });
    return index;
  }

  function goPage(pane, index, smooth) {
    if (!pane) return;
    const offsets = pageOffsets(pane);
    index = Math.max(0, Math.min(offsets.length - 1, index));
    animate(pane, 'scrollTop', offsets[index], smooth ? 420 : 0);
  }

  // Each page sticks to the top as the next slides over it; a page taller than the screen sticks
  // once its bottom is in view. Sticky pages make poor snap targets, so invisible anchors in the
  // pages' places do the snapping.
  function layoutPanes() {
    // Measure every page first, then write, so the browser lays the review out once instead of per page.
    const plans = [...(root()?.querySelectorAll('.reel-pane') || [])].map(pane => {
      const pages = [...pane.querySelectorAll(':scope > .reel-page')];
      return { pane, pages, heights: pages.map(page => page.getBoundingClientRect().height), height: pane.clientHeight,
        anchors: [...pane.querySelectorAll(':scope > .reel-anchor')] };
    });
    for (const { pane, pages, heights, height, anchors } of plans) {
      let top = 0;
      pages.forEach((page, index) => {
        page.style.setProperty('--stick-top', Math.min(0, height - heights[index]) + 'px');
        let anchor = anchors[index];
        if (!anchor) {
          anchor = document.createElement('div');
          anchor.className = 'reel-anchor';
          pane.append(anchor);
        }
        anchor.style.top = top + 'px';
        anchor.style.height = heights[index] + 'px';
        top += heights[index];
      });
      anchors.slice(pages.length).forEach(anchor => anchor.remove());
      markSliding(pane);
    }
  }

  // While a page slides over another, the one it covers and the bottom edge fade into the page color
  // (edge-fade in review-layouts.css). At rest there is no fade.
  function markSliding(pane) {
    const sliding = [...pane.querySelectorAll(':scope > .reel-anchor')].slice(1).some(anchor => {
      const top = parseFloat(anchor.style.top) - pane.scrollTop;
      return top > 1 && top < pane.clientHeight - 1;
    });
    if (pane.classList.contains('reel-sliding') === sliding) return;
    pane.classList.toggle('reel-sliding', sliding);
    pane.closest('.edge-fade')?.classList.toggle('edge-fade-on', Boolean(root()?.querySelector('.reel-pane.reel-sliding')));
  }

  // Whatever doesn't fit after that (a short screen, or the address bar showing) is scaled down to fit,
  // so a page never needs its own scroll. The board page first measures what sits around the board, so
  // the board shrinks before anything else does.
  // Measuring needs the page at full size, and the browser rescales the scroll position of everything
  // inside when the size changes. So whatever is scrolled goes back where it was afterwards: without
  // that, each re-measure during analysis moved a scrolled page a little further toward its top.
  let boardChrome = '';
  function fitPages(only = null) {  // only: the keys of the pages whose content changed
    if (layout() !== 'phone') return;
    root()?.querySelectorAll('.reel-page').forEach(page => {
      if (only && !only.includes(page.dataset.page)) return;
      const card = page.querySelector('.reel-card'), body = page.querySelector('.reel-body');
      if (!card || !body) return;
      // A list's header stays while the rows scroll, so they fade out under it (Cards that scroll, review-layouts.css).
      const list = body.querySelector('.moves-scroll'), header = list?.querySelector('thead')?.offsetHeight;
      if (header) list.style.setProperty('--fade-under', header + 'px');
      if (page.dataset.page === 'board') {
        const stage = body.querySelector('.board-stage');
        if (stage) {
          // Everything but the board: the other blocks with their margins, the gaps between them and the card's
          // padding. The stage is a little wider than tall (the win bar sits beside the board), so the
          // width it may take is the height left plus that difference.
          const panel = body.querySelector('.turn-panel');
          // On a landscape tablet the options sit beside the board (a grid), so only the board column counts.
          const beside = getComputedStyle(body).display === 'grid';
          const blocks = [...body.querySelectorAll(beside ? '.turn-panel > *' : '.turn-panel > *, .alt-card')].filter(node => node !== stage && node.offsetParent);
          const others = blocks.reduce((sum, node) => {
            const css = getComputedStyle(node);
            return sum + node.getBoundingClientRect().height + parseFloat(css.marginTop) + parseFloat(css.marginBottom);
          }, 0);
          const gapOf = node => node ? parseFloat(getComputedStyle(node).rowGap) || 0 : 0;
          const shown = [...body.querySelectorAll('.turn-panel > *')].filter(node => node.offsetParent).length;
          const gaps = gapOf(panel) * Math.max(0, shown - 1) + (beside ? 0 : gapOf(body) * Math.max(0, [...body.children].filter(node => node.offsetParent).length - 1));
          const style = getComputedStyle(card);
          const box = stage.getBoundingClientRect();
          const wider = Math.max(0, Math.min(40, box.width - box.height));
          // While an alternative is played out the board keeps the size it had, whatever its cards are showing.
          if (panel.classList.contains('line-open') && boardChrome) {
            card.style.setProperty('--board-chrome', boardChrome);
            return;
          }
          boardChrome = Math.ceil(others + gaps + parseFloat(style.paddingTop) + parseFloat(style.paddingBottom) - wider + 1) + 'px';
          card.style.setProperty('--board-chrome', boardChrome);
        }
      }
      // Already at the smallest size and still too long: nothing to re-measure, so leave a page someone
      // may be scrolling alone.
      if (body.classList.contains('reel-scroll') && body.scrollHeight - body.clientHeight > 1) return;
      const scrolled = [body, ...body.querySelectorAll('*')].filter(node => node.scrollTop || node.scrollLeft)
        .map(node => ({ node, top: node.scrollTop, left: node.scrollLeft }));
      body.style.zoom = '';
      body.classList.remove('reel-scroll');
      // The Summary's result goes beside or under the scores, which changes the height measured next.
      body.querySelectorAll('.score-head-row').forEach(row => window.fitScoreHead?.(row));
      // The body can clip its own content (a long Highlights list) while the card looks full but not over.
      const extra = Math.max(card.scrollHeight - card.clientHeight, body.scrollHeight - body.clientHeight);
      if (extra > 1) {
        // Shrink a little to fit; Move details and Highlights stay readable and scroll inside their page instead of shrinking further.
        const detail = ['detail', 'fun'].includes(page.dataset.page);
        const height = body.getBoundingClientRect().height;
        const want = (height - extra - 6) / height, floor = detail ? .88 : .72;
        body.style.zoom = String(Math.max(floor, want));
        if (detail && want < floor) body.classList.add('reel-scroll');
      }
      for (const { node, top, left } of scrolled) {
        if (Math.abs(node.scrollTop - top) > .5) node.scrollTop = top;
        if (Math.abs(node.scrollLeft - left) > .5) node.scrollLeft = left;
      }
    });
  }

  function renderDots() {
    const node = root();
    const dots = node?.querySelector('.reel-dots');
    const pane = node?.querySelector('.reel-pane.active') || node?.querySelector('.reel-pane');
    if (!dots || !pane) return;
    const pages = [...pane.querySelectorAll(':scope > .reel-page')];
    const index = currentPage(pane);
    if (dots.childElementCount !== pages.length || dots.dataset.pane !== pane.dataset.pane) {
      dots.replaceChildren(...pages.map((page, at) => {
        const dot = document.createElement('button');
        dot.type = 'button';
        dot.className = 'reel-dot';
        dot.setAttribute('aria-label', 'Page ' + (at + 1) + ': ' + page.getAttribute('aria-label'));
        dot.addEventListener('click', () => goPage(root().querySelector('.reel-pane.active'), at, true));
        return dot;
      }));
      dots.dataset.pane = pane.dataset.pane;
    }
    [...dots.children].forEach((dot, at) => dot.setAttribute('aria-current', at === index ? 'true' : 'false'));
  }

  // ---------- Smooth movement for taps on tabs, dots and page hints ----------
  // Every tab switch made by a tap or a jump (Open on board, Key moments) takes the
  // same time as a swipe settling.
  const TAB_SWITCH_MS = 380;
  const animating = new Map();
  function animate(element, property, target, duration) {
    animating.get(element)?.();
    const start = element[property];
    if (!duration || Math.abs(target - start) < 1) {
      element[property] = target;
      return;
    }
    let frame = 0, began = null;
    // Snap points would fight a script-driven scroll; switch them off until it lands.
    element.classList.add('reel-moving');
    const finish = () => {
      cancelAnimationFrame(frame);
      animating.delete(element);
      element.classList.remove('reel-moving');
      if (element.classList.contains('reel-track')) setTimeout(() => settled(element), 0);
    };
    animating.set(element, finish);
    // The clock starts at the first frame, so work done just before (a jump re-renders the review)
    // can't eat the start of the motion. Ease in and out.
    const step = now => {
      began ??= now;
      const progress = Math.min(1, (now - began) / duration);
      const eased = progress < .5 ? 4 * progress ** 3 : 1 - (-2 * progress + 2) ** 3 / 2;
      element[property] = start + (target - start) * eased;
      if (progress < 1) frame = requestAnimationFrame(step);
      else finish();
    };
    frame = requestAnimationFrame(step);
  }
  // A finger on the screen takes over from an animation.
  document.addEventListener('touchstart', event => {
    const track = root()?.querySelector('.reel-track');
    if (!track?.contains(event.target)) return;
    animating.get(track)?.();
    animating.get(event.target.closest('.reel-pane'))?.();
  }, { passive: true });

  // A list that scrolls inside its page (All options, a long Move details, Records on Stats) hands the swipe on: at its top or
  // bottom, a further swipe the same way goes to the previous or next page. Browsers do this themselves, and smoothly even while the page is
  // busy; the scripted move is only for one that leaves the pages where they are.
  let edgeSwipe = null;
  document.addEventListener('touchstart', event => {
    const list = event.target.closest?.('.reel-page :is(.moves-scroll, .reel-scroll), .ps-scroll'), pane = list?.closest('.reel-pane, .player-stats');
    edgeSwipe = null;
    if (!list || event.touches.length !== 1 || layout() !== 'phone') return;
    const atTop = list.scrollTop <= 1, atBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 1;
    if (atTop || atBottom) edgeSwipe = { list, y: event.touches[0].clientY, pane, from: pane.scrollTop, atTop, atBottom, done: false };
  }, { passive: true });
  document.addEventListener('touchmove', event => {
    const swipe = edgeSwipe;
    if (!swipe || swipe.done || event.touches.length !== 1) return;
    const dy = event.touches[0].clientY - swipe.y;
    const step = swipe.atBottom && dy < -36 ? 1 : swipe.atTop && dy > 36 ? -1 : 0;
    if (!step) return;
    swipe.done = true;
    const { pane } = swipe;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (Math.abs(pane.scrollTop - swipe.from) >= 1) return;
      if (pane.matches('.reel-pane')) goPage(pane, currentPage(pane) + step, true);
      else showStatsCard(Math.round(statsPlace()) + step);
    }));
  }, { passive: true });
  document.addEventListener('touchend', () => { edgeSwipe = null; }, { passive: true });

  // ---------- Keys ----------
  function onKeyDown(event) {
    const node = root();
    if (!node?.classList.contains('reel-shell') || event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.defaultPrevented || event.target.closest('input, select, textarea, [contenteditable], .continuation-panel')) return;
    if (!node.querySelector('.reel-viewport')?.contains(event.target) && event.target !== document.body) return;
    // The arrow keys step through the game, as they do on the classic page.
    const turns = { ArrowLeft: -1, ArrowRight: 1 };
    if (reviewNow() && event.key in turns && !event.shiftKey && typeof selectTurn === 'function') {
      event.preventDefault();
      selectTurn(currentTurnIndex + turns[event.key], '.turn-controls');
      return;
    }
    const pages = { PageDown: 1, PageUp: -1 };
    if (event.key in pages) {
      event.preventDefault();
      const pane = node.querySelector('.reel-pane.active') || node.querySelector('.reel-pane');
      const offsets = pageOffsets(pane);
      let index = 0;
      offsets.forEach((top, at) => { if (top <= pane.scrollTop + 1) index = at; });
      goPage(pane, index + pages[event.key], true);
    }
  }

  // ---------- Jumps from the overview to the board ----------
  function onClickCapture(event) {
    const node = root();
    const pane = event.target.closest?.('.reel-pane');
    if (!node?.classList.contains('reel-shell') || !pane) return;
    const from = layout() === 'phone' ? pane.dataset.pane : null;
    if (!JUMPS.some(rule => (!from || rule.from === from) && event.target.closest(rule.selector))) return;
    pendingJump = true;
    // If the click re-renders, apply() makes the jump; otherwise make it now.
    setTimeout(() => { if (pendingJump) jump(); }, 0);
  }

  function jump() {
    pendingJump = false;
    const target = layout() === 'phone' ? 'move' : 'desk';
    const pane = root()?.querySelector('.reel-pane[data-pane="' + target + '"]');
    if (!pane) return;
    if (target !== tab) {
      goPage(pane, 0, false);
      goTab(target, true);
    } else if (currentPage(pane) !== 0) goPage(pane, 0, true);
  }

  // ---------- Wiring ----------
  // renderReview rebuilds the review; put its sections back on their pages where they were.
  const renderReviewFirst = window.renderReview;
  if (typeof renderReviewFirst === 'function') {
    window.renderReview = function (...args) {
      const saved = capture();
      const result = renderReviewFirst.apply(this, args);
      apply(saved);
      // The rebuild can fire stray track scrolls; ignore them until it has painted.
      restoring = true;
      cancelAnimationFrame(restoreFrame);
      restoreFrame = requestAnimationFrame(() => { restoreFrame = requestAnimationFrame(() => { restoring = false; }); });
      return result;
    };
  }

  document.addEventListener('keydown', onKeyDown);
  document.addEventListener('click', onClickCapture, true);
  let resizeFrame = 0;
  const relayout = () => {
    cancelAnimationFrame(resizeFrame);
    resizeFrame = requestAnimationFrame(() => {
      const node = root();
      if (!node?.querySelector('.review-body')) {
        // The games screen has a phone and a desktop form too.
        if (document.body.dataset.reviewLayout !== layout()) apply();
        return;
      }
      // Crossing the phone width changes the pages, so rebuild; otherwise re-measure them.
      if (document.body.dataset.reviewLayout !== layout()) { reRender(); return; }
      if (!node.classList.contains('reel-shell')) return;
      const saved = capture();
      fitPages();
      layoutPanes();
      restore(saved);
    });
  };
  window.visualViewport?.addEventListener('resize', relayout);
  window.addEventListener('resize', relayout);
  PHONE.addEventListener?.('change', relayout);

  function reRender() {
    if (root()?.querySelector('.review-body') && typeof renderReview === 'function') renderReview();
    else apply();
  }

  window.CrossplayLayouts = {
    get current() { return layout(); },
    get tab() { return tab; },
    // The Game page on screen, by its key; null on the Board tab and outside the phone layout.
    get gamePage() {
      const pane = layout() === 'phone' && tab === 'game' ? root()?.querySelector('.reel-pane[data-pane="game"]') : null;
      return pane?.querySelectorAll(':scope > .reel-page')[currentPage(pane)]?.dataset.page || null;
    },
    // The page that a tab is on, or will show when it slides in, by its key.
    pageIn(key) {
      const pane = root()?.querySelector('.reel-pane[data-pane="' + key + '"]');
      return pane?.querySelectorAll(':scope > .reel-page')[currentPage(pane)]?.dataset.page || null;
    },
    get pageOnScreen() {
      const pane = root()?.querySelector('.reel-pane[data-pane="' + tab + '"]');
      return pane?.querySelectorAll(':scope > .reel-page')[currentPage(pane)] || null;
    },
    // Whether the board is the page on screen (always, outside the phone layout).
    get boardInView() {
      if (layout() !== 'phone') return true;
      const track = root()?.querySelector('.reel-track'), pane = root()?.querySelector('.reel-pane[data-pane="move"]');
      if (!track || !pane || tab !== 'move') return false;
      return Math.abs(track.scrollLeft - paneIndex('move') * track.clientWidth) <= 2 && currentPage(pane) === 0;
    },
    set(next) {
      next = pick(next);
      if (!next || next === pinned) return;
      pinned = next;
      write(LAYOUT_KEY, next);
      reRender();
    },
    showTab(key) { goTab(key, false); },
    // Content that fills in later (the rarest word) can push a page past the screen: fit it again.
    refit(pages) { fitPages(pages); },
    showPage(index, key = tab) {
      if (key !== tab) goTab(key, false);
      goPage(root()?.querySelector('.reel-pane[data-pane="' + key + '"]'), index, false);
    }
  };
  apply();
})();
