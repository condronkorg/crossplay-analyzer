# Skin palettes: every color slot per skin and mode. Sage light is the default look. After editing, run
# check.py, then gen.py to rewrite review-skins.css.
# A new graphic gets slots here too, in shades that vary with each skin, rather than colors of its own in the CSS.
BASE_KEYS = None
SAGE_LIGHT = dict(
 paper='#f5f7f3', surface='#fff', **{'surface-2': '#f2f5ef', 'surface-3': '#eef1ec'}, hover='#f3f6f1', selected='#e8efe3',
 line='#dfe6df', **{'line-soft': '#eef1ec', 'line-strong': '#a3b99c'}, ink='#20332d', muted='#64736c', **{'on-ink': '#f5f7f3'},
 green='#237653', **{'accent-soft': '#edf3e8', 'accent-strong': '#205b3e', 'on-accent': '#fff'}, focus='#358563', shadow='#20332d',
 **{'up-ink': '#226444', 'up-soft': '#dbead7', 'down-ink': '#9c5548', 'down-soft': '#f6e6df',
    'g-best-ink': '#2f7a4a', 'g-inaccuracy-ink': '#836308', 'g-mistake-ink': '#9a5216', 'g-blunder-ink': '#a8403c',
    'g-best-soft': '#e2efdf', 'g-inaccuracy-soft': '#f6eed3', 'g-mistake-soft': '#f8e6d6', 'g-blunder-soft': '#f6dfdd', 'on-grade': '#fff', 'on-grade-edge': '0 0 1px rgba(13, 21, 18, .75), 0 0 2px rgba(13, 21, 18, .45)',
    'you-fill': '#f1efe7', 'you-ink': '#302f2b', 'you-border': '#d3d9d0', 'you-ring': '#fff', 'you-outline': '#75837a',
    'opp-fill': '#141413', 'opp-ink': '#f3f1e9', 'opp-border': '#88877e', 'opp-ring': '#18221e', 'opp-halo': 'rgba(255, 255, 255, .9)'},
 winner='#97c95b', crown='#6f9e36', **{'band-up': '#eef4fb', 'band-down': '#fbf1ee', 'chart-mid': '#b4beb6'}, sweep='#b98200',
 **{'sweep-soft': '#fbf0d2', 'mark-empty': '#c8cfc8', 'highlight': '#fff4d4', 'highlight-strong': '#f0dfaa',
    'winbar-you': '#fff', 'winbar-opp': '#1b1f1d', 'winbar-edge': '#1b1f1d', 'winbar-mid': '#8d958e', 'winbar-stripe': '#bfc6c0',
    'winbar-up': '#4fa35a', 'winbar-up-edge': '#2f7a3c', 'winbar-down': '#e0615b', 'winbar-down-edge': '#a93a35', 'cp-gray-edge': '#6f776f',
    'cp-square': '#eef0e9', 'cp-3l-bg': '#caddc2', 'cp-3l-ink': '#3e633c', 'cp-2l-bg': '#f2e6bf', 'cp-2l-ink': '#7b642d',
    'cp-2w-bg': '#cedfe5', 'cp-2w-ink': '#496e79', 'cp-3w-bg': '#e2d5e8', 'cp-3w-ink': '#775985', 'cp-gray': '#8d958e',
    'cp-mine-letter': '#fff', 'cp-theirs-letter': '#101814',
    'cp-mine-edge': '0 0 1px #0d1512, 0 0 2px #0d1512, 0 1px 1px rgba(0, 0, 0, .45)', 'cp-theirs-edge': '0 0 2px rgba(255, 255, 255, .5)',
    'cp-best': '#3d8a57', 'cp-top': '#7d58d2', 'cp-inaccuracy': '#d3a92b', 'cp-mistake': '#cf7330', 'cp-blunder': '#c4534f',
    'cp-preview': '#dce8c9', 'cp-preview-line': '#34805a', 'cp-preview-ink': '#20332d', 'cp-empty-ink': '#64735e', 'cp-coord': '#6b7e6a',
    'cp-shade': 'rgba(0, 0, 0, .25)', 'cp-lift': 'rgba(16, 32, 24, .5)', 'cp-badge-bg': '#20332d', 'cp-badge-ink': '#fff',
    'rack-tile': '#f3ecd8', 'rack-tile-ink': '#2b2a24', 'rack-tile-edge': '#cdbf98', 'board-frame': 'transparent', 'board-frame-pad': '0px', 'board-under': 'transparent'})

def skin(base, **kw):
    d = dict(base); d.update({k.replace('_', '-'): v for k, v in kw.items()})
    assert set(d) == set(base), set(d) ^ set(base)
    return d

SAGE_DARK = skin(SAGE_LIGHT,
 paper='#0f1613', surface='#17201c', surface_2='#1d2924', surface_3='#24312b', hover='#1f2b26', selected='#28382f',
 line='#2d3c35', line_soft='#22302a', line_strong='#4c6455', ink='#e4ede7', muted='#9db0a5', on_ink='#0f1613',
 green='#5fb487', accent_soft='#1c2f26', accent_strong='#7cc79f', on_accent='#0b130f', focus='#6cc596', shadow='#000',
 up_ink='#7fd0a0', up_soft='#1d3628', down_ink='#f0a08f', down_soft='#3a2420',
 g_best_ink='#79c993', g_inaccuracy_ink='#e6c45a', g_mistake_ink='#f2a466', g_blunder_ink='#f2918b',
 g_best_soft='#1d3427', g_inaccuracy_soft='#3a321a', g_mistake_soft='#3d2a1a', g_blunder_soft='#3e2221', on_grade='#0f1613', on_grade_edge='none',
 you_fill='#ebe8de', you_ink='#262521', you_border='#66766d', you_ring='#fff', you_outline='#9fb0a6',
 opp_fill='#050807', opp_ink='#e9e6dc', opp_border='#7f8f86', opp_ring='#050807', opp_halo='rgba(228, 237, 231, .85)',
 winner='#97c95b', crown='#a3d668', band_up='#16223a', band_down='#2e1b1b', chart_mid='#4d5f55', sweep='#f2c14e',
 sweep_soft='#3a3018', mark_empty='#46564d', highlight='#3a331c', highlight_strong='#5a4c22',
 winbar_you='#f4f6f2', winbar_opp='#050807', winbar_edge='#6d7d74', winbar_mid='#8d958e', winbar_stripe='#9aa59e',
 winbar_up='#4fb064', winbar_up_edge='#8fe0a0', winbar_down='#e0615b', winbar_down_edge='#ff9f99', cp_gray_edge='#56625b',
 cp_square='#212c27', cp_3l_bg='#2d4733', cp_3l_ink='#a9d6a0', cp_2l_bg='#4a4126', cp_2l_ink='#ead08a',
 cp_2w_bg='#23404a', cp_2w_ink='#9fd0df', cp_3w_bg='#3e2f48', cp_3w_ink='#d6b6e6', cp_gray='#6e7a73',
 cp_theirs_letter='#0b0f0d', cp_best='#41985e', cp_top='#8659d9', cp_inaccuracy='#d8b032', cp_mistake='#d8783a', cp_blunder='#d65e58',
 cp_preview='#2d4228', cp_preview_line='#7cc79f', cp_preview_ink='#e4ede7', cp_empty_ink='#7d8f84', cp_coord='#7f9287',
 cp_shade='rgba(0, 0, 0, .35)', cp_lift='rgba(0, 0, 0, .6)', cp_badge_bg='#e4ede7', cp_badge_ink='#0f1613')

PASTEL_LIGHT = skin(SAGE_LIGHT,
 paper='#fbf8f4', surface='#fff', surface_2='#f6f2f8', surface_3='#efeaf3', hover='#f7f3fa', selected='#efe7f6',
 line='#ebe4ef', line_soft='#f2edf5', line_strong='#c9b9d6', ink='#2e2a3b', muted='#6b6580', on_ink='#fbf8f4',
 green='#357a5d', accent_soft='#e9f4ef', accent_strong='#2f7458', on_accent='#fff', focus='#8a6fc0', shadow='#3b3150',
 up_ink='#2a6e52', up_soft='#dcf1e6', down_ink='#a1435a', down_soft='#fae3e8',
 g_best_ink='#2a7350', g_inaccuracy_ink='#836410', g_mistake_ink='#9f5318', g_blunder_ink='#a3364d',
 g_best_soft='#ddf2e5', g_inaccuracy_soft='#fbefc9', g_mistake_soft='#fde3cf', g_blunder_soft='#fadbe2', on_grade='#fff', on_grade_edge='0 0 1px #2e2a3b, 0 0 1.5px #2e2a3b, 0 0 3px rgba(46, 42, 59, .5)',
 you_fill='#fff7ec', you_ink='#3b3346', you_border='#e2d6ea', you_ring='#fff', you_outline='#8d84a0',
 opp_fill='#3b3346', opp_ink='#fbf8f4', opp_border='#8d84a0', opp_ring='#3b3346', opp_halo='rgba(255, 255, 255, .9)',
 winner='#7fcf9c', crown='#4f9e68', band_up='#edf3fd', band_down='#fdf0f2', chart_mid='#cfc6da', sweep='#b98200',
 sweep_soft='#fbf0d2', mark_empty='#dcd6e3', highlight='#fff3cf', highlight_strong='#f8e3a6',
 winbar_you='#fff', winbar_opp='#3b3346', winbar_edge='#3b3346', winbar_mid='#a59cb3', winbar_stripe='#dcd6e3',
 winbar_up='#6cc08a', winbar_up_edge='#3f9461', winbar_down='#ef8a96', winbar_down_edge='#c45a6a', cp_gray_edge='#9d95ab',
 cp_square='#f3eff6', cp_3l_bg='#cdeedd', cp_3l_ink='#2f6b52', cp_2l_bg='#fdf0c8', cp_2l_ink='#7f631a',
 cp_2w_bg='#d6e7fa', cp_2w_ink='#3d6590', cp_3w_bg='#f7d7e6', cp_3w_ink='#8e3f66', cp_gray='#beb7c9',
 cp_mine_edge='0 0 1px #2e2a3b, 0 0 1.5px #2e2a3b, 0 1px 1px rgba(0, 0, 0, .5)',
 cp_theirs_letter='#231f2e', cp_best='#7fcf9c', cp_top='#b79cf0', cp_inaccuracy='#f3cf63', cp_mistake='#f7a868', cp_blunder='#e46f86',
 cp_preview='#e6f4dc', cp_preview_line='#3f8a6a', cp_preview_ink='#2e2a3b', cp_empty_ink='#7d7690', cp_coord='#857e9a',
 cp_shade='rgba(60, 40, 90, .18)', cp_lift='rgba(60, 40, 90, .35)', cp_badge_bg='#3b3346', cp_badge_ink='#fff')

PASTEL_DARK = skin(PASTEL_LIGHT,
 paper='#17151d', surface='#211e29', surface_2='#2a2634', surface_3='#322d3d', hover='#2c2837', selected='#382f47',
 line='#3a3447', line_soft='#2d2838', line_strong='#5e5272', ink='#ede8f5', muted='#aaa2bb', on_ink='#17151d',
 green='#8fd1b0', accent_soft='#213129', accent_strong='#a8e0c4', on_accent='#10241a', focus='#b59cf0', shadow='#000',
 up_ink='#96dcb5', up_soft='#1f3329', down_ink='#f4a3b2', down_soft='#3d2229',
 g_best_ink='#93dcae', g_inaccuracy_ink='#f3d27a', g_mistake_ink='#f7b487', g_blunder_ink='#f29aaa',
 g_best_soft='#203528', g_inaccuracy_soft='#3a331c', g_mistake_soft='#3d2b1e', g_blunder_soft='#3e2129', on_grade='#17151d', on_grade_edge='none',
 you_fill='#f4eefb', you_ink='#2e2a3b', you_border='#6e6383', you_ring='#fff', you_outline='#a59cb8',
 opp_fill='#0d0b12', opp_ink='#ede8f5', opp_border='#8d84a0', opp_ring='#0d0b12', opp_halo='rgba(237, 232, 245, .85)',
 winner='#8fd19e', crown='#9ee0ad', band_up='#1b2235', band_down='#2f1c25', chart_mid='#514866', sweep='#f2c14e',
 sweep_soft='#3a3018', mark_empty='#4d465c', highlight='#3b331d', highlight_strong='#5a4b24',
 winbar_you='#f4eefb', winbar_opp='#0d0b12', winbar_edge='#8d84a0', winbar_mid='#8d84a0', winbar_stripe='#a59cb8',
 winbar_up='#6cc08a', winbar_up_edge='#a6ecbf', winbar_down='#ef8a96', winbar_down_edge='#ffc0c8', cp_gray_edge='#6e6383',
 cp_square='#2a2633', cp_3l_bg='#24443a', cp_3l_ink='#a6e3c8', cp_2l_bg='#4a4128', cp_2l_ink='#f6dc96',
 cp_2w_bg='#253a52', cp_2w_ink='#a9cdf5', cp_3w_bg='#4a2b3d', cp_3w_ink='#f3b6d2', cp_gray='#6f6880',
 cp_preview='#2c3d2b', cp_preview_line='#8fd1b0', cp_preview_ink='#ede8f5', cp_empty_ink='#827a95', cp_coord='#8f87a3',
 cp_shade='rgba(0, 0, 0, .3)', cp_lift='rgba(0, 0, 0, .55)', cp_badge_bg='#ede8f5', cp_badge_ink='#17151d')

WOOD_LIGHT = skin(SAGE_LIGHT,
 paper='#f4eee3', surface='#fffcf6', surface_2='#f7f0e4', surface_3='#efe6d6', hover='#f8f1e5', selected='#f0e3cd',
 line='#e4d8c4', line_soft='#efe6d6', line_strong='#c9b293', ink='#33261a', muted='#73604b', on_ink='#fffcf6',
 green='#2f6b4f', accent_soft='#eaf0e2', accent_strong='#24563f', on_accent='#fff', focus='#a86d2c', shadow='#3b2a18',
 up_ink='#2f6b3a', up_soft='#e2eed8', down_ink='#9c3d2c', down_soft='#f7e1d8',
 g_best_ink='#2f6e3c', g_inaccuracy_ink='#83600f', g_mistake_ink='#9e4f19', g_blunder_ink='#9e2f2f',
 g_best_soft='#e3efda', g_inaccuracy_soft='#f6ebc8', g_mistake_soft='#f8e2cf', g_blunder_soft='#f6d9d6', on_grade='#fff', on_grade_edge='0 0 1px rgba(36, 24, 14, .75), 0 0 2px rgba(36, 24, 14, .45)',
 you_fill='#fbf3e3', you_ink='#3a2a1c', you_border='#dccbb0', you_ring='#fff', you_outline='#8a755c',
 opp_fill='#2a1d13', opp_ink='#f6ead6', opp_border='#8a755c', opp_ring='#2a1d13', opp_halo='rgba(255, 252, 246, .9)',
 winner='#9fbf4f', crown='#b8891c', band_up='#ecf1f6', band_down='#f9ece6', chart_mid='#c9b99f', sweep='#b98200',
 sweep_soft='#fbf0d2', mark_empty='#d7cbb7', highlight='#fbefc8', highlight_strong='#efd890',
 winbar_you='#fffcf6', winbar_opp='#2a1d13', winbar_edge='#2a1d13', winbar_mid='#a08c70', winbar_stripe='#d7cbb7',
 winbar_up='#5aa05c', winbar_up_edge='#3a7a3c', winbar_down='#d9634f', winbar_down_edge='#a2402f', cp_gray_edge='#7d6a55',
 cp_square='#e8dcc4', cp_3l_bg='#9ec3d9', cp_3l_ink='#1f4e6a', cp_2l_bg='#cfe2ec', cp_2l_ink='#35596b',
 cp_2w_bg='#f0cdbf', cp_2w_ink='#83402f', cp_3w_bg='#e5a493', cp_3w_ink='#6e2416', cp_gray='#9a8e7d',
 cp_mine_edge='0 0 1px #24180e, 0 0 2px #24180e, 0 1px 1px rgba(0, 0, 0, .45)',
 cp_theirs_letter='#1c130b', cp_best='#4a8c52', cp_top='#7d5cbc', cp_inaccuracy='#d4a828', cp_mistake='#cf6f26', cp_blunder='#b23a36',
 cp_preview='#e5ecd2', cp_preview_line='#2f6b4f', cp_preview_ink='#33261a', cp_empty_ink='#86745a', cp_coord='#86705a',
 cp_shade='rgba(60, 35, 10, .3)', cp_lift='rgba(40, 25, 10, .45)', cp_badge_bg='#33261a', cp_badge_ink='#fffcf6')

WOOD_DARK = skin(WOOD_LIGHT,
 paper='#15100c', surface='#1f1812', surface_2='#271f17', surface_3='#30261c', hover='#2a2119', selected='#3a2d1f',
 line='#3a2e22', line_soft='#2c231a', line_strong='#6b5641', ink='#f3e8d8', muted='#b8a48b', on_ink='#15100c',
 green='#7cc09a', accent_soft='#1f2c22', accent_strong='#9bd4b3', on_accent='#10241a', focus='#e0a458', shadow='#000',
 up_ink='#8fd19a', up_soft='#1f3122', down_ink='#f2a08a', down_soft='#3b231a',
 g_best_ink='#8fd39d', g_inaccuracy_ink='#ecc75c', g_mistake_ink='#f3a468', g_blunder_ink='#f2918a',
 g_best_soft='#1f3324', g_inaccuracy_soft='#3a3017', g_mistake_soft='#3d2816', g_blunder_soft='#3e201c', on_grade='#15100c', on_grade_edge='none',
 you_fill='#f6ead6', you_ink='#2a1d13', you_border='#6b5641', you_ring='#fff6e8', you_outline='#b8a48b',
 opp_fill='#0a0705', opp_ink='#f3e8d8', opp_border='#8a755c', opp_ring='#0a0705', opp_halo='rgba(243, 232, 216, .85)',
 winner='#a3c255', crown='#e0b84a', band_up='#172230', band_down='#2e1b16', chart_mid='#5a4a39', sweep='#f2c14e',
 sweep_soft='#3a3018', mark_empty='#4d3f31', highlight='#3d3218', highlight_strong='#5c4a22',
 winbar_you='#f6ead6', winbar_opp='#0a0705', winbar_edge='#8a755c', winbar_mid='#8a755c', winbar_stripe='#b8a48b',
 winbar_up='#5fb468', winbar_up_edge='#a3e6aa', winbar_down='#e06a55', winbar_down_edge='#ffb3a3', cp_gray_edge='#5a4a39',
 cp_square='#33281d', cp_3l_bg='#1f4357', cp_3l_ink='#a9d3ec', cp_2l_bg='#2c4450', cp_2l_ink='#bcdcea',
 cp_2w_bg='#573a30', cp_2w_ink='#efc5b6', cp_3w_bg='#6e2f24', cp_3w_ink='#f4b3a3', cp_gray='#7d7062',
 cp_theirs_letter='#0f0a06', cp_best='#4f9a58', cp_top='#8462c4', cp_inaccuracy='#d9b136', cp_mistake='#d8772f', cp_blunder='#c8483f',
 cp_preview='#2c3a26', cp_preview_line='#9bd4b3', cp_preview_ink='#f3e8d8', cp_empty_ink='#9c8768', cp_coord='#9c8768',
 cp_shade='rgba(0, 0, 0, .4)', cp_lift='rgba(0, 0, 0, .6)', cp_badge_bg='#f3e8d8', cp_badge_ink='#15100c')

MONO_LIGHT = skin(SAGE_LIGHT,
 paper='#f4f4f4', surface='#fff', surface_2='#f2f2f2', surface_3='#ebebeb', hover='#f5f5f5', selected='#e6e6e6',
 line='#e0e0e0', line_soft='#ededed', line_strong='#b5b5b5', ink='#141414', muted='#5c5c5c', on_ink='#fff',
 green='#141414', accent_soft='#ececec', accent_strong='#000', on_accent='#fff', focus='#2563eb', shadow='#000',
 up_ink='#0f7a3d', up_soft='#e1f3e8', down_ink='#b42318', down_soft='#fbe4e1',
 g_best_ink='#0f7a3d', g_inaccuracy_ink='#845700', g_mistake_ink='#a84600', g_blunder_ink='#b0152c',
 g_best_soft='#e1f3e8', g_inaccuracy_soft='#fdf0c4', g_mistake_soft='#fde3cc', g_blunder_soft='#fbdbe0', on_grade='#fff', on_grade_edge='0 0 1px rgba(0, 0, 0, .75), 0 0 2px rgba(0, 0, 0, .45)',
 you_fill='#fff', you_ink='#141414', you_border='#c4c4c4', you_ring='#fff', you_outline='#6b6b6b',
 opp_fill='#141414', opp_ink='#fff', opp_border='#6b6b6b', opp_ring='#141414', opp_halo='rgba(255, 255, 255, .9)',
 winner='#1f9d55', crown='#1f9d55', band_up='#f7f7f7', band_down='#e8e8e8', chart_mid='#bdbdbd', sweep='#b98200',
 sweep_soft='#fbf0d2', mark_empty='#d4d4d4', highlight='#f0f0f0', highlight_strong='#dcdcdc',
 winbar_you='#fff', winbar_opp='#141414', winbar_edge='#141414', winbar_mid='#8a8a8a', winbar_stripe='#cfcfcf',
 winbar_up='#1f9d55', winbar_up_edge='#0f7a3d', winbar_down='#e5484d', winbar_down_edge='#b42318', cp_gray_edge='#7a7a7a',
 cp_square='#ececec', cp_3l_bg='#cfcfcf', cp_3l_ink='#1f1f1f', cp_2l_bg='#e2e2e2', cp_2l_ink='#3d3d3d',
 cp_2w_bg='#d9d9d9', cp_2w_ink='#262626', cp_3w_bg='#bdbdbd', cp_3w_ink='#111', cp_gray='#a3a3a3',
 cp_mine_edge='0 0 1px #000, 0 0 2px #000, 0 1px 1px rgba(0, 0, 0, .5)',
 cp_theirs_letter='#000', cp_best='#2db36a', cp_top='#7c3aed', cp_inaccuracy='#f0b400', cp_mistake='#f07018', cp_blunder='#b3163c',
 cp_preview='#e6e6e6', cp_preview_line='#141414', cp_preview_ink='#141414', cp_empty_ink='#7a7a7a', cp_coord='#7a7a7a',
 cp_shade='rgba(0, 0, 0, .25)', cp_lift='rgba(0, 0, 0, .45)', cp_badge_bg='#141414', cp_badge_ink='#fff')

MONO_DARK = skin(MONO_LIGHT,
 paper='#0b0b0b', surface='#161616', surface_2='#1d1d1d', surface_3='#252525', hover='#1f1f1f', selected='#2b2b2b',
 line='#2a2a2a', line_soft='#202020', line_strong='#4d4d4d', ink='#f2f2f2', muted='#a6a6a6', on_ink='#0b0b0b',
 green='#f2f2f2', accent_soft='#222', accent_strong='#fff', on_accent='#0b0b0b', focus='#60a5fa', shadow='#000',
 up_ink='#4ade80', up_soft='#12301e', down_ink='#ff8a8a', down_soft='#3a1515',
 g_best_ink='#4ade80', g_inaccuracy_ink='#fbbf24', g_mistake_ink='#fb923c', g_blunder_ink='#fb7185',
 g_best_soft='#12301e', g_inaccuracy_soft='#3a2d08', g_mistake_soft='#3d220c', g_blunder_soft='#3d1420', on_grade='#0b0b0b', on_grade_edge='none',
 you_fill='#f2f2f2', you_ink='#0b0b0b', you_border='#5c5c5c', you_ring='#fff', you_outline='#a6a6a6',
 opp_fill='#000', opp_ink='#f2f2f2', opp_border='#8a8a8a', opp_ring='#000', opp_halo='rgba(242, 242, 242, .85)',
 winner='#22c55e', crown='#22c55e', band_up='#1b1b1b', band_down='#262626', chart_mid='#4d4d4d', sweep='#f2c14e',
 sweep_soft='#3a3018', mark_empty='#3d3d3d', highlight='#262626', highlight_strong='#333',
 winbar_you='#f2f2f2', winbar_opp='#000', winbar_edge='#8a8a8a', winbar_mid='#8a8a8a', winbar_stripe='#a6a6a6',
 winbar_up='#22c55e', winbar_up_edge='#86efac', winbar_down='#ef4444', winbar_down_edge='#fca5a5', cp_gray_edge='#5c5c5c',
 cp_square='#1e1e1e', cp_3l_bg='#404040', cp_3l_ink='#e5e5e5', cp_2l_bg='#2d2d2d', cp_2l_ink='#bdbdbd',
 cp_2w_bg='#363636', cp_2w_ink='#d4d4d4', cp_3w_bg='#4a4a4a', cp_3w_ink='#f2f2f2', cp_gray='#6b6b6b', cp_blunder='#e0304f', cp_best='#35be72', cp_top='#9a6cf2',
 cp_preview='#2a2a2a', cp_preview_line='#f2f2f2', cp_preview_ink='#f2f2f2', cp_empty_ink='#6b6b6b', cp_coord='#7a7a7a',
 cp_shade='rgba(0, 0, 0, .4)', cp_lift='rgba(0, 0, 0, .6)', cp_badge_bg='#f2f2f2', cp_badge_ink='#0b0b0b')

CLASSIC_LIGHT = skin(WOOD_LIGHT,
 paper='#f3e8d6', surface='#fffaf1', surface_2='#f7ecdb', surface_3='#efe0c9', hover='#f8eedf', selected='#f1dcc6',
 line='#e5d2b6', line_soft='#efe0c9', line_strong='#b98e6c', ink='#4a1420', muted='#765446', on_ink='#fffaf1',
 focus='#8c2234', shadow='#3d0f18',
 you_fill='#f1dcae', you_ink='#3d1a0e', you_border='#cfae78', you_ring='#fff8ea', you_outline='#8a6a45',
 opp_fill='#6e1a28', opp_ink='#fdf0dc', opp_border='#a8606b', opp_ring='#6e1a28', opp_halo='rgba(255, 250, 241, .9)',
 winner='#c9a032', crown='#b8861a', band_up='#eef1f6', band_down='#f8ebe6', chart_mid='#c6ae95', mark_empty='#dccbb4',
 winbar_you='#fffaf1', winbar_opp='#6e1a28', winbar_edge='#4a1420', winbar_mid='#a2836a', winbar_stripe='#dccbb4',
 cp_square='#ead9b8', cp_3l_bg='#94aec6', cp_3l_ink='#213b5a', cp_2l_bg='#ccdbdc', cp_2l_ink='#396178',
 cp_2w_bg='#efc2b0', cp_2w_ink='#813a30', cp_3w_bg='#eaa58d', cp_3w_ink='#572019', cp_gray='#9a8a78',
 cp_empty_ink='#7c6142', cp_coord='#6e1a28', board_under='#dfc9a3', cp_badge_bg='#6e1a28', cp_badge_ink='#fffaf1',
 rack_tile='#ecc98d', rack_tile_ink='#2e1a0a', rack_tile_edge='#b98d4f', board_frame='#6e1a28', board_frame_pad='5px')

CLASSIC_DARK = skin(WOOD_DARK,
 paper='#180a0d', surface='#251116', surface_2='#2f171d', surface_3='#3a1e25', hover='#33191f', selected='#4a2129',
 line='#4a2830', line_soft='#351c22', line_strong='#82505a', ink='#f7e6d0', muted='#cfab98', on_ink='#180a0d',
 focus='#e7a46a', shadow='#000',
 you_fill='#e8cb94', you_ink='#2e1a0a', you_border='#8a6a45', you_ring='#fff3dc', you_outline='#c4a27a',
 opp_fill='#5c0f1d', opp_ink='#f7e6d0', opp_border='#b0707a', opp_ring='#5c0f1d', opp_halo='rgba(247, 230, 208, .85)',
 winner='#d6b04a', crown='#e8c25a', band_up='#172231', band_down='#331a1c', chart_mid='#6a4a4f', mark_empty='#56383d',
 winbar_you='#f7e6d0', winbar_opp='#5c0f1d', winbar_edge='#b0707a', winbar_mid='#9a7a70', winbar_stripe='#c4a27a',
 cp_square='#3c2b1e', cp_3l_bg='#2e455e', cp_3l_ink='#aec9e3', cp_2l_bg='#32424a', cp_2l_ink='#b0ccd9',
 cp_2w_bg='#5c352e', cp_2w_ink='#e0b4ac', cp_3w_bg='#7a3127', cp_3w_ink='#ebc6bd', cp_gray='#7d6e60',
 cp_empty_ink='#b39a7c', cp_coord='#d9b9a0', board_under='#2a1d14', cp_badge_bg='#f7e6d0', cp_badge_ink='#180a0d',
 rack_tile='#d7b072', rack_tile_ink='#24140a', rack_tile_edge='#9a733e', board_frame='#4d0c18', board_frame_pad='5px')

# Deluxe: a modern deluxe board. Walnut frame, navy board, gold premiums and trim, maple tiles.
DELUXE_LIGHT = skin(CLASSIC_LIGHT,
 paper='#ece6dc', surface='#fffdf8', surface_2='#f5f1e8', surface_3='#ebe4d6', hover='#f6f1e6', selected='#e7e0cf',
 line='#ddd4c2', line_soft='#ebe4d6', line_strong='#a39272', ink='#14233f', muted='#55607a', on_ink='#fffdf8',
 focus='#2f5fa8', shadow='#0b1426',
 you_fill='#f0dfb4', you_ink='#2a1c08', you_border='#c6a65e', you_ring='#fffaf0', you_outline='#8a7448',
 opp_fill='#14233f', opp_ink='#f3e7c8', opp_border='#5d6c8c', opp_ring='#14233f', opp_halo='rgba(255, 253, 248, .9)',
 winner='#c39a3a', crown='#a87f22', band_up='#eaf0f8', band_down='#f6ece6', chart_mid='#a8acb8', mark_empty='#d6d2c8',
 winbar_you='#fffdf8', winbar_opp='#14233f', winbar_edge='#14233f', winbar_mid='#8a8f9e', winbar_stripe='#cfd3dc',
 cp_square='#1f3359', cp_3l_bg='#2d5480', cp_3l_ink='#c9dbef', cp_2l_bg='#283f66', cp_2l_ink='#9fb8db',
 cp_2w_bg='#4a4433', cp_2w_ink='#d9c591', cp_3w_bg='#5e4a20', cp_3w_ink='#ead08a', cp_gray='#7d8597',
 cp_empty_ink='#8ea2c6', cp_coord='#d4b46a', board_under='#16264a', cp_badge_bg='#14233f', cp_badge_ink='#f3e7c8',
 rack_tile='#f1dcaa', rack_tile_ink='#22180a', rack_tile_edge='#bf9c58', board_frame='#5a3a22', board_frame_pad='6px')

DELUXE_DARK = skin(CLASSIC_DARK,
 paper='#0b1222', surface='#121b2f', surface_2='#18233b', surface_3='#1f2c48', hover='#1a2640', selected='#24335a',
 line='#26355a', line_soft='#1a2640', line_strong='#53648f', ink='#f1e8d4', muted='#aab4c9', on_ink='#0b1222',
 focus='#e2bd62', shadow='#000',
 you_fill='#ecd6a2', you_ink='#22180a', you_border='#8a7448', you_ring='#fff6e0', you_outline='#c8ad74',
 opp_fill='#0e1a33', opp_ink='#f1e8d4', opp_border='#6c7ca0', opp_ring='#0e1a33', opp_halo='rgba(241, 232, 212, .85)',
 winner='#d9b45a', crown='#e6c46a', band_up='#16233a', band_down='#2c1d22', chart_mid='#4c5a78', mark_empty='#34415e',
 winbar_you='#f1e8d4', winbar_opp='#0e1a33', winbar_edge='#6c7ca0', winbar_mid='#7a849a', winbar_stripe='#c8ad74',
 cp_square='#172743', cp_3l_bg='#24466c', cp_3l_ink='#bcd2ea', cp_2l_bg='#20365a', cp_2l_ink='#93acd0',
 cp_2w_bg='#3e3a2d', cp_2w_ink='#cfbb86', cp_3w_bg='#4f3f1b', cp_3w_ink='#e2c77f', cp_gray='#6c7488',
 cp_empty_ink='#7e92b6', cp_coord='#d4b46a', board_under='#0f1b33', cp_badge_bg='#f1e8d4', cp_badge_ink='#0b1222',
 rack_tile='#dcc08a', rack_tile_ink='#1f160a', rack_tile_edge='#9c7d44', board_frame='#3f2816', board_frame_pad='6px')

# Holiday: a snowy pine board in a candy-cane frame, snow-white and cranberry tiles, gingerbread racks.
HOLIDAY_LIGHT = skin(CLASSIC_LIGHT,
 paper='#eef4f6', surface='#fffefb', surface_2='#f3f7f6', surface_3='#e7efed', hover='#f1f6f4', selected='#e3eee8',
 line='#d6e2dd', line_soft='#e7efed', line_strong='#8fb3a2', ink='#13372a', muted='#4f6b5f', on_ink='#fffefb',
 green='#1d6b45', accent_soft='#e4f1e8', accent_strong='#165537', on_accent='#fff', focus='#c0392b', shadow='#0f2a20',
 you_fill='#fffaf0', you_ink='#13372a', you_border='#cfdcd5', you_ring='#fff', you_outline='#5f7f71',
 opp_fill='#a61d2d', opp_ink='#fff4ea', opp_border='#d27782', opp_ring='#a61d2d', opp_halo='rgba(255, 254, 251, .9)',
 winner='#d4a72c', crown='#c62f3a', band_up='#e9f3ee', band_down='#f8e9ea', chart_mid='#a9bdb4', mark_empty='#cddbd4',
 highlight='#fff1c9', highlight_strong='#f3d987',
 winbar_you='#fffefb', winbar_opp='#a61d2d', winbar_edge='#13372a', winbar_mid='#8aa398', winbar_stripe='#cddbd4',
 cp_square='#1f4f3a', cp_3l_bg='#2b6283', cp_3l_ink='#d8eefa', cp_2l_bg='#2e6a52', cp_2l_ink='#d3efdd',
 cp_2w_bg='#7a5f17', cp_2w_ink='#fbe6a6', cp_3w_bg='#8e1b2a', cp_3w_ink='#ffd9d6', cp_gray='#8fa59b',
 cp_mine_letter='#fff', cp_theirs_letter='#0e1a14',
 cp_best='#4aae6b', cp_top='#8b63e0', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#c4534f',
 cp_empty_ink='#9cc3b0', cp_coord='#f3d987', board_under='#173f2e', cp_badge_bg='#a61d2d', cp_badge_ink='#fff8ee',
 cp_preview='#2f6a4b', cp_preview_line='#f3d987', cp_preview_ink='#fffefb',
 rack_tile='#e2b47c', rack_tile_ink='#3a1f0c', rack_tile_edge='#a8733d', board_frame='#c62f3a', board_frame_pad='6px')

HOLIDAY_DARK = skin(CLASSIC_DARK,
 paper='#08121c', surface='#0f1c28', surface_2='#152532', surface_3='#1c2e3d', hover='#172836', selected='#1f3644',
 line='#22384a', line_soft='#172836', line_strong='#4b6b7f', ink='#eef5f1', muted='#a3bcb2', on_ink='#08121c',
 green='#6fd096', accent_soft='#13291f', accent_strong='#8fe0b0', on_accent='#08180f', focus='#ff8a80', shadow='#000',
 you_fill='#f4f1e6', you_ink='#10241b', you_border='#5c7468', you_ring='#fff', you_outline='#a3bcb2',
 opp_fill='#8e1525', opp_ink='#fff1e6', opp_border='#d27782', opp_ring='#8e1525', opp_halo='rgba(238, 245, 241, .85)',
 winner='#f0c64e', crown='#ff5a64', band_up='#10251c', band_down='#2c1519', chart_mid='#3e5666', mark_empty='#2e4352',
 highlight='#33301a', highlight_strong='#55491f',
 winbar_you='#f4f1e6', winbar_opp='#8e1525', winbar_edge='#7d93a0', winbar_mid='#7d93a0', winbar_stripe='#a3bcb2',
 cp_square='#123222', cp_3l_bg='#1d4a66', cp_3l_ink='#bfe3f7', cp_2l_bg='#1e4a37', cp_2l_ink='#b8e6c9',
 cp_2w_bg='#5a4510', cp_2w_ink='#f6dc8e', cp_3w_bg='#6e1220', cp_3w_ink='#ffc9c4', cp_gray='#6f8579',
 cp_theirs_letter='#08120d', cp_best='#4aae6b', cp_top='#9a72ec', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#c4534f',
 cp_empty_ink='#79a892', cp_coord='#e8c66a', board_under='#0c2418', cp_badge_bg='#eef5f1', cp_badge_ink='#08121c',
 cp_preview='#1f4a33', cp_preview_line='#f0c64e', cp_preview_ink='#eef5f1',
 rack_tile='#d4a66c', rack_tile_ink='#2a1608', rack_tile_edge='#8e5f2e', board_frame='#a61d2d', board_frame_pad='6px')

# Fourth of July: a denim-blue board with red and white piping, enamelware racks (white with a navy rim), cream and
# navy players. The players are blue and white, never red, so red on a mark always means a Blunder.
FOURTH_LIGHT = skin(CLASSIC_LIGHT,
 paper='#f1f4fa', surface='#fffefa', surface_2='#f3f6fb', surface_3='#e6ecf6', hover='#f0f4fb', selected='#e0e9f7',
 line='#d5deec', line_soft='#e6ecf6', line_strong='#8ea4c8', ink='#152a52', muted='#53648a', on_ink='#fffefa',
 green='#28508f', accent_soft='#e5edf9', accent_strong='#1c3d73', on_accent='#fff', focus='#c0293a', shadow='#0c1a36',
 you_fill='#fffaf0', you_ink='#152a52', you_border='#cfd9ea', you_ring='#fff', you_outline='#6479a3',
 opp_fill='#1b3564', opp_ink='#f6f9ff', opp_border='#7f95bf', opp_ring='#1b3564', opp_halo='rgba(255, 254, 250, .9)',
 winner='#d4a72c', crown='#c4283a', band_up='#ebf1fb', band_down='#f9ebea', chart_mid='#a8b5cd', mark_empty='#cbd5e6',
 highlight='#fff1c9', highlight_strong='#f3d987',
 winbar_you='#fffefa', winbar_opp='#1b3564', winbar_edge='#152a52', winbar_mid='#8495b5', winbar_stripe='#cbd5e6',
 cp_square='#2a4c86', cp_3l_bg='#3f74b5', cp_3l_ink='#f0f6ff', cp_2l_bg='#36609f', cp_2l_ink='#d3e4fb',
 cp_2w_bg='#9db2d6', cp_2w_ink='#12264b', cp_3w_bg='#8a1f35', cp_3w_ink='#ffe3e0', cp_gray='#92a0b8',
 cp_mine_letter='#fff', cp_theirs_letter='#0b1428',
 cp_best='#4aae6b', cp_top='#9a72ec', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#a5bde4', cp_coord='#f4f7fd', board_under='#213f72', cp_badge_bg='#fffaf0', cp_badge_ink='#152a52',
 cp_preview='#4a6ea8', cp_preview_line='#fff', cp_preview_ink='#fff',
 rack_tile='#fffdf6', rack_tile_ink='#152a52', rack_tile_edge='#7f95bf', board_frame='#c4283a', board_frame_pad='8px')

FOURTH_DARK = skin(CLASSIC_DARK,
 paper='#070d1c', surface='#0e172b', surface_2='#141f38', surface_3='#1b2945', hover='#16233e', selected='#20325a',
 line='#22325a', line_soft='#16233e', line_strong='#4f659a', ink='#f1f4fc', muted='#a5b4d4', on_ink='#070d1c',
 green='#8db8f5', accent_soft='#15264a', accent_strong='#b3d0fa', on_accent='#08142b', focus='#ff8a8f', shadow='#000',
 you_fill='#f6f2e7', you_ink='#101f3f', you_border='#5b6d96', you_ring='#fff', you_outline='#a5b4d4',
 opp_fill='#25457f', opp_ink='#f1f4fc', opp_border='#7f98cc', opp_ring='#25457f', opp_halo='rgba(241, 244, 252, .85)',
 winner='#f0c64e', crown='#e5404f', band_up='#13213f', band_down='#2c1722', chart_mid='#42537c', mark_empty='#2d3c60',
 highlight='#33301a', highlight_strong='#55491f',
 winbar_you='#f6f2e7', winbar_opp='#25457f', winbar_edge='#7f98cc', winbar_mid='#7f8fb4', winbar_stripe='#a5b4d4',
 cp_square='#152750', cp_3l_bg='#2a5a98', cp_3l_ink='#dcebff', cp_2l_bg='#20417a', cp_2l_ink='#b7d0f5',
 cp_2w_bg='#7388b3', cp_2w_ink='#0a142b', cp_3w_bg='#6d162a', cp_3w_ink='#ffd0cc', cp_gray='#71809f',
 cp_theirs_letter='#080f20', cp_best='#4aae6b', cp_top='#9a72ec', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#8097c8', cp_coord='#e4ebfa', board_under='#0e1c3c', cp_badge_bg='#f1f4fc', cp_badge_ink='#070d1c',
 cp_preview='#33538f', cp_preview_line='#fff', cp_preview_ink='#fff',
 rack_tile='#f3f0e6', rack_tile_ink='#101f3f', rack_tile_edge='#6b80ad', board_frame='#b02234', board_frame_pad='8px')

# Valentine's: a box of chocolates. A blush board (chocolate in dark mode) in a smooth chocolate frame of pink hearts.
# The players are cream and chocolate, and the pinks stay pale or berry, so red on a mark always means a Blunder.
VALENTINE_LIGHT = skin(CLASSIC_LIGHT,
 paper='#fdf3f4', surface='#fffdfb', surface_2='#fcf3f4', surface_3='#f8e7ea', hover='#fbeff1', selected='#f8e1e7',
 line='#f0d8dd', line_soft='#f8e7ea', line_strong='#cf9dab', ink='#432326', muted='#7d5a60', on_ink='#fffdfb',
 green='#93355c', accent_soft='#fbe9ef', accent_strong='#7a2549', on_accent='#fff', focus='#b03a6b', shadow='#3d1a22',
 you_fill='#fff8ee', you_ink='#432326', you_border='#ecd3d3', you_ring='#fff', you_outline='#a47a80',
 opp_fill='#54302a', opp_ink='#fff4ec', opp_border='#b08a7e', opp_ring='#54302a', opp_halo='rgba(255, 253, 251, .9)',
 winner='#d99aac', crown='#d94f82', band_up='#f3f1ec', band_down='#fbe9ea', chart_mid='#d5bcc0', mark_empty='#e6d0d4',
 highlight='#fff1cf', highlight_strong='#f5dc98',
 winbar_you='#fffdfb', winbar_opp='#54302a', winbar_edge='#432326', winbar_mid='#b3979b', winbar_stripe='#e6d0d4',
 cp_square='#fbe8ea', cp_3l_bg='#e3c9e0', cp_3l_ink='#6d4169', cp_2l_bg='#f6d0d9', cp_2l_ink='#8a4259',
 cp_2w_bg='#dfc3ad', cp_2w_ink='#5f3b28', cp_3w_bg='#7b4a3c', cp_3w_ink='#ffe9df', cp_gray='#9c8f92',
 cp_mine_letter='#fff', cp_theirs_letter='#1d0d10',
 cp_best='#419a5e', cp_top='#8259d8', cp_inaccuracy='#e2b22c', cp_mistake='#de7a2e', cp_blunder='#c8403f',
 cp_empty_ink='#9a6b75', cp_coord='#8a4259', board_under='#f3d3d9', cp_badge_bg='#54302a', cp_badge_ink='#fff4ec',
 cp_preview='#f4bccb', cp_preview_line='#93355c', cp_preview_ink='#432326',
 rack_tile='#7a4a3a', rack_tile_ink='#fff1e6', rack_tile_edge='#4a271e', board_frame='#5f362c', board_frame_pad='11px')

VALENTINE_DARK = skin(CLASSIC_DARK,
 paper='#170b0d', surface='#231316', surface_2='#2d1a1e', surface_3='#3a2328', hover='#321e22', selected='#4a2933',
 line='#472c32', line_soft='#321e22', line_strong='#8a5d68', ink='#fbeeec', muted='#d0adb0', on_ink='#170b0d',
 green='#f2a0ba', accent_soft='#3d1f29', accent_strong='#f8bccd', on_accent='#2b0f18', focus='#ff9dbb', shadow='#000',
 you_fill='#fbeee2', you_ink='#3a1c1c', you_border='#8a6a68', you_ring='#fff', you_outline='#d0adb0',
 opp_fill='#6a3d33', opp_ink='#fff1e8', opp_border='#c39a8c', opp_ring='#6a3d33', opp_halo='rgba(251, 238, 236, .85)',
 winner='#f2a0ba', crown='#ff86ab', band_up='#2a201c', band_down='#3a1a1f', chart_mid='#6d4c52', mark_empty='#54383e',
 highlight='#3d301a', highlight_strong='#5f4a20',
 winbar_you='#fbeee2', winbar_opp='#6a3d33', winbar_edge='#c39a8c', winbar_mid='#a58084', winbar_stripe='#d0adb0',
 cp_square='#3a2019', cp_3l_bg='#5e3f63', cp_3l_ink='#f3d6f3', cp_2l_bg='#6b3a47', cp_2l_ink='#fbd3dc',
 cp_2w_bg='#cdae96', cp_2w_ink='#24120b', cp_3w_bg='#e7b7c1', cp_3w_ink='#5a2033', cp_gray='#8d7a7c',
 cp_theirs_letter='#160a0b', cp_best='#4aae6b', cp_top='#9a72ec', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#b98d80', cp_coord='#fff1ef', board_under='#26130e', cp_badge_bg='#fbeeec', cp_badge_ink='#3a1c1c',
 cp_preview='#7a4152', cp_preview_line='#ffc4d4', cp_preview_ink='#fff',
 rack_tile='#8a5a48', rack_tile_ink='#fff3ea', rack_tile_edge='#4a271e', board_frame='#754739', board_frame_pad='11px')

# St. Patrick's: a deep emerald board in a gold braid. The board stays far darker than the green Excellent tiles, and the
# gold trim stays off the squares, so neither reads as a grade.
STPATRICK_LIGHT = skin(CLASSIC_LIGHT,
 paper='#f2f7ef', surface='#fffef9', surface_2='#f3f8f0', surface_3='#e6f0e2', hover='#f0f6ec', selected='#dfeedb',
 line='#d5e4d0', line_soft='#e6f0e2', line_strong='#8db48c', ink='#0f3324', muted='#4d6b5a', on_ink='#fffef9',
 green='#0f6b43', accent_soft='#e2f2e4', accent_strong='#0b5333', on_accent='#fff', focus='#a87a12', shadow='#0a2418',
 you_fill='#fff9ea', you_ink='#0f3324', you_border='#d6e0c8', you_ring='#fff', you_outline='#64826f',
 opp_fill='#0c4a31', opp_ink='#f6f7e4', opp_border='#b99a4a', opp_ring='#0c4a31', opp_halo='rgba(255, 254, 249, .9)',
 winner='#d4a72c', crown='#0f8a52', band_up='#eaf4ea', band_down='#f8ecea', chart_mid='#a9c0ae', mark_empty='#cbdccb',
 highlight='#fff1c4', highlight_strong='#f1d680',
 winbar_you='#fffef9', winbar_opp='#0c4a31', winbar_edge='#0f3324', winbar_mid='#86a391', winbar_stripe='#cbdccb',
 cp_square='#0a4d33', cp_3l_bg='#1f6377', cp_3l_ink='#d9f1f7', cp_2l_bg='#17664a', cp_2l_ink='#c9efd6',
 cp_2w_bg='#d9d8b4', cp_2w_ink='#2c3a1c', cp_3w_bg='#6b4a16', cp_3w_ink='#fbe6a6', cp_gray='#93a899',
 cp_mine_letter='#fff', cp_theirs_letter='#07170f',
 cp_best='#52b96f', cp_top='#8b63e0', cp_inaccuracy='#f3c93f', cp_mistake='#ef8a3a', cp_blunder='#d0504c',
 cp_empty_ink='#8fc2a4', cp_coord='#f7e3a0', board_under='#073b27', cp_badge_bg='#fff9ea', cp_badge_ink='#0f3324',
 cp_preview='#1f7a54', cp_preview_line='#f7e3a0', cp_preview_ink='#fffef9',
 rack_tile='#eedfb2', rack_tile_ink='#0f3324', rack_tile_edge='#b8923a', board_frame='#083b27', board_frame_pad='9px')

STPATRICK_DARK = skin(CLASSIC_DARK,
 paper='#04110b', surface='#0b1d14', surface_2='#10281c', surface_3='#173425', hover='#132d20', selected='#1b4130',
 line='#1e4230', line_soft='#132d20', line_strong='#4d8066', ink='#eff6e9', muted='#a3c2ae', on_ink='#04110b',
 green='#e6c35c', accent_soft='#2a2810', accent_strong='#f1d583', on_accent='#1c1604', focus='#f0cf6e', shadow='#000',
 you_fill='#f6f1df', you_ink='#0c2a1d', you_border='#5f7f6b', you_ring='#fff', you_outline='#a3c2ae',
 opp_fill='#146043', opp_ink='#f4f7e4', opp_border='#c2a552', opp_ring='#146043', opp_halo='rgba(239, 246, 233, .85)',
 winner='#f0c64e', crown='#2fbf7a', band_up='#0f2a1c', band_down='#2c1a18', chart_mid='#3f6450', mark_empty='#2a4a39',
 highlight='#33301a', highlight_strong='#55491f',
 winbar_you='#f6f1df', winbar_opp='#146043', winbar_edge='#7fa38e', winbar_mid='#7fa38e', winbar_stripe='#a3c2ae',
 cp_square='#06301f', cp_3l_bg='#154c5e', cp_3l_ink='#c4e8f1', cp_2l_bg='#0f4a34', cp_2l_ink='#b0e3c4',
 cp_2w_bg='#c4c5a4', cp_2w_ink='#172010', cp_3w_bg='#553a10', cp_3w_ink='#f8dd94', cp_gray='#73897b',
 cp_theirs_letter='#06120c', cp_best='#52b96f', cp_top='#9a72ec', cp_inaccuracy='#f3c93f', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#6fa486', cp_coord='#f1dc96', board_under='#042016', cp_badge_bg='#f6f1df', cp_badge_ink='#0c2a1d',
 cp_preview='#175c40', cp_preview_line='#f1dc96', cp_preview_ink='#fff',
 rack_tile='#e6d6a6', rack_tile_ink='#0c2a1d', rack_tile_edge='#a5822f', board_frame='#052517', board_frame_pad='9px')

# Halloween: a midnight-plum board, tombstone rack tiles, bone and black-plum players. Pumpkin orange is only in the
# decoration, and the plum stays far darker than the purple Best tiles.
HALLOWEEN_LIGHT = skin(CLASSIC_LIGHT,
 paper='#f6f0ea', surface='#fffcf7', surface_2='#f7f1ec', surface_3='#ece3e6', hover='#f5eef0', selected='#e9deee',
 line='#e2d6da', line_soft='#ece3e6', line_strong='#a892b0', ink='#2a1a3a', muted='#665673', on_ink='#fffcf7',
 green='#4a2d6e', accent_soft='#efe7f5', accent_strong='#382056', on_accent='#fff', focus='#c25a10', shadow='#1a0e28',
 you_fill='#fbf5e6', you_ink='#2a1a3a', you_border='#ddd0cf', you_ring='#fff', you_outline='#83728f',
 opp_fill='#24152f', opp_ink='#f6eede', opp_border='#8a7499', opp_ring='#24152f', opp_halo='rgba(255, 252, 247, .9)',
 winner='#e08a2c', crown='#7a4fb0', band_up='#eef0ea', band_down='#f8eae6', chart_mid='#bbaebf', mark_empty='#d8ccd6',
 highlight='#ffedc6', highlight_strong='#f3d28a',
 winbar_you='#fffcf7', winbar_opp='#24152f', winbar_edge='#2a1a3a', winbar_mid='#9a8ba2', winbar_stripe='#d8ccd6',
 cp_square='#2f1d42', cp_3l_bg='#2f4d78', cp_3l_ink='#d6e6fb', cp_2l_bg='#4a3166', cp_2l_ink='#e3d3f5',
 cp_2w_bg='#b9b0a0', cp_2w_ink='#271a30', cp_3w_bg='#701a30', cp_3w_ink='#ffd9d4', cp_gray='#978c9f',
 cp_mine_letter='#fff', cp_theirs_letter='#120a1a',
 cp_best='#4aae6b', cp_top='#a07af2', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#a78fc0', cp_coord='#f6c98a', board_under='#1f122e', cp_badge_bg='#fbf5e6', cp_badge_ink='#2a1a3a',
 cp_preview='#5a4078', cp_preview_line='#f6c98a', cp_preview_ink='#fff',
 rack_tile='#d3d0cb', rack_tile_ink='#241a2c', rack_tile_edge='#8a8590', board_frame='#170d22', board_frame_pad='8px')

HALLOWEEN_DARK = skin(CLASSIC_DARK,
 paper='#0b0612', surface='#170e22', surface_2='#1f142d', surface_3='#2a1c3b', hover='#241833', selected='#38254d',
 line='#33244a', line_soft='#241833', line_strong='#6f5690', ink='#f5eee3', muted='#b9a8c8', on_ink='#0b0612',
 green='#f2a35c', accent_soft='#33200f', accent_strong='#f8bd86', on_accent='#1f0f03', focus='#ffb066', shadow='#000',
 you_fill='#f4ecd9', you_ink='#22142f', you_border='#75638a', you_ring='#fff', you_outline='#b9a8c8',
 opp_fill='#3b2556', opp_ink='#f6eede', opp_border='#9c82bb', opp_ring='#3b2556', opp_halo='rgba(245, 238, 227, .85)',
 winner='#f2a35c', crown='#b48bf0', band_up='#1c1f22', band_down='#311820', chart_mid='#584670', mark_empty='#3d2d52',
 highlight='#36301a', highlight_strong='#584a1f',
 winbar_you='#f4ecd9', winbar_opp='#3b2556', winbar_edge='#9c82bb', winbar_mid='#8b7a9f', winbar_stripe='#b9a8c8',
 cp_square='#1d112b', cp_3l_bg='#223b60', cp_3l_ink='#c5dbf7', cp_2l_bg='#36224d', cp_2l_ink='#d6c3ee',
 cp_2w_bg='#8f8778', cp_2w_ink='#150c1c', cp_3w_bg='#5a1226', cp_3w_ink='#ffc9c4', cp_gray='#7a6e86',
 cp_theirs_letter='#0c0612', cp_best='#4aae6b', cp_top='#a07af2', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#8a72a6', cp_coord='#f3bd78', board_under='#120a1c', cp_badge_bg='#f5eee3', cp_badge_ink='#170e22',
 cp_preview='#4a3268', cp_preview_line='#f3bd78', cp_preview_ink='#fff',
 rack_tile='#bdb9b8', rack_tile_ink='#1c1226', rack_tile_edge='#77717f', board_frame='#07030c', board_frame_pad='8px')

# New Year's: a black-tie board in a gold art deco frame. The players are champagne and black. The gold stays in the trim,
# and the squares are charcoal, smoke and midnight blue, so a yellow tile always means an Inaccuracy.
NEWYEAR_LIGHT = skin(CLASSIC_LIGHT,
 paper='#f7f4ec', surface='#fffefa', surface_2='#f6f3ea', surface_3='#ece7d9', hover='#f4f0e5', selected='#ebe4d0',
 line='#e2dbc8', line_soft='#ece7d9', line_strong='#b5a77f', ink='#17181f', muted='#625e54', on_ink='#fffefa',
 green='#2a2c3a', accent_soft='#f1ebd8', accent_strong='#17181f', on_accent='#fff', focus='#9a7412', shadow='#101118',
 you_fill='#fdf6e2', you_ink='#1b1c24', you_border='#dccfa6', you_ring='#fff', you_outline='#857a5d',
 opp_fill='#17181f', opp_ink='#f8f1dc', opp_border='#a98f4c', opp_ring='#17181f', opp_halo='rgba(255, 254, 250, .9)',
 winner='#d4a72c', crown='#c9982a', band_up='#edf2ec', band_down='#f8ebe8', chart_mid='#bdb7a8', mark_empty='#d9d3c3',
 highlight='#fff1c4', highlight_strong='#f1d680',
 winbar_you='#fffefa', winbar_opp='#17181f', winbar_edge='#17181f', winbar_mid='#98938a', winbar_stripe='#d9d3c3',
 cp_square='#22242e', cp_3l_bg='#2c4a74', cp_3l_ink='#d8e7fb', cp_2l_bg='#3b3f4e', cp_2l_ink='#dfe3ee',
 cp_2w_bg='#b9bcc6', cp_2w_ink='#1b1c24', cp_3w_bg='#5e4a1a', cp_3w_ink='#fbe6a6', cp_gray='#8f919b',
 cp_mine_letter='#fff', cp_theirs_letter='#0c0d12',
 cp_best='#4aae6b', cp_top='#9a72ec', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#9a9eae', cp_coord='#f0d898', board_under='#15161c', cp_badge_bg='#fdf6e2', cp_badge_ink='#17181f',
 cp_preview='#454a60', cp_preview_line='#f0d898', cp_preview_ink='#fff',
 rack_tile='#e9d8a6', rack_tile_ink='#1b1c24', rack_tile_edge='#a98f4c', board_frame='#101116', board_frame_pad='11px')

NEWYEAR_DARK = skin(CLASSIC_DARK,
 paper='#08090d', surface='#12131a', surface_2='#1a1c25', surface_3='#252833', hover='#1f212b', selected='#30333f',
 line='#2d303c', line_soft='#1f212b', line_strong='#6b6754', ink='#f6f1e2', muted='#b3ae9f', on_ink='#08090d',
 green='#e8c869', accent_soft='#2b2613', accent_strong='#f3da90', on_accent='#1a1504', focus='#f3da90', shadow='#000',
 you_fill='#f7eed3', you_ink='#1b1c24', you_border='#7b7359', you_ring='#fff', you_outline='#b3ae9f',
 opp_fill='#2b2e3b', opp_ink='#f8f1dc', opp_border='#b39a58', opp_ring='#2b2e3b', opp_halo='rgba(246, 241, 226, .85)',
 winner='#f0c64e', crown='#e8c869', band_up='#16211b', band_down='#2b1919', chart_mid='#50525f', mark_empty='#383b48',
 highlight='#33301a', highlight_strong='#55491f',
 winbar_you='#f7eed3', winbar_opp='#2b2e3b', winbar_edge='#8d8874', winbar_mid='#85837c', winbar_stripe='#b3ae9f',
 cp_square='#17181f', cp_3l_bg='#223c61', cp_3l_ink='#c6dcf8', cp_2l_bg='#2c2f3c', cp_2l_ink='#c9cedd',
 cp_2w_bg='#9da1ad', cp_2w_ink='#101117', cp_3w_bg='#4d3c13', cp_3w_ink='#f8dd94', cp_gray='#767985',
 cp_theirs_letter='#08090d', cp_best='#4aae6b', cp_top='#9a72ec', cp_inaccuracy='#f0c53c', cp_mistake='#ef8a3a', cp_blunder='#d6524f',
 cp_empty_ink='#858999', cp_coord='#ecd28c', board_under='#0c0d12', cp_badge_bg='#f6f1e2', cp_badge_ink='#12131a',
 cp_preview='#3a3e52', cp_preview_line='#f0d898', cp_preview_ink='#fff',
 rack_tile='#dcc98f', rack_tile_ink='#17181f', rack_tile_edge='#8f7738', board_frame='#050609', board_frame_pad='11px')

# Times: an old newspaper. Black ink on aged newsprint, a crossword-grid board whose darkest squares are worth the most,
# and grades in dulled spot inks, the only color on the page. Dark mode is the same paper on microfilm: a warm negative.
TIMES_LIGHT = skin(MONO_LIGHT,
 paper='#f1ebda', surface='#f6f1e3', surface_2='#efe8d6', surface_3='#e6dec9', hover='#ede6d3', selected='#e3dac3',
 line='#c9bfa8', line_soft='#dcd3be', line_strong='#8c826e', ink='#191612', muted='#5e564a', on_ink='#f6f1e3',
 green='#191612', accent_soft='#e8e0cc', accent_strong='#000', on_accent='#f6f1e3', focus='#7a4a1e', shadow='#2b2417',
 up_ink='#2a6239', up_soft='#dde5cd', down_ink='#99312a', down_soft='#f0d9cb',
 g_best_ink='#2a6239', g_inaccuracy_ink='#775508', g_mistake_ink='#904713', g_blunder_ink='#962a2a',
 g_best_soft='#dde5cd', g_inaccuracy_soft='#f0e2b8', g_mistake_soft='#f2dcc2', g_blunder_soft='#f0d5cc', on_grade='#fff',
 on_grade_edge='0 0 1px rgba(25, 22, 18, .8), 0 0 2px rgba(25, 22, 18, .5)',
 you_fill='#fbf7ec', you_ink='#191612', you_border='#8c826e', you_ring='#fbf7ec', you_outline='#7d7363',
 opp_fill='#191612', opp_ink='#f6f1e3', opp_border='#6f6656', opp_ring='#191612', opp_halo='rgba(246, 241, 227, .9)',
 winner='#191612', crown='#191612', band_up='#f3eddd', band_down='#e5dcc7', chart_mid='#a89d87', sweep='#a87708',
 sweep_soft='#f0e2b8', mark_empty='#cfc5af', highlight='#ece0bd', highlight_strong='#d9c993',
 winbar_you='#fbf7ec', winbar_opp='#191612', winbar_edge='#191612', winbar_mid='#8c826e', winbar_stripe='#bdb29b',
 winbar_up='#4f8f5a', winbar_up_edge='#2a6239', winbar_down='#c4574c', winbar_down_edge='#8c2a24', cp_gray_edge='#6f6656',
 cp_square='#f8f3e6', cp_3l_bg='#c9c0ad', cp_3l_ink='#191612', cp_2l_bg='#e3dbc8', cp_2l_ink='#4b4438',
 cp_2w_bg='#857b6b', cp_2w_ink='#fbf7ec', cp_3w_bg='#191612', cp_3w_ink='#f6f1e3', cp_gray='#a1978a',
 cp_mine_letter='#fff', cp_theirs_letter='#120f0b',
 cp_mine_edge='0 0 1px #120f0b, 0 0 2px #120f0b, 0 1px 1px rgba(0, 0, 0, .45)',
 cp_best='#4a9860', cp_top='#8a6cca', cp_inaccuracy='#d6a72b', cp_mistake='#cf6f2a', cp_blunder='#c2433e',
 cp_preview='#e9dfc4', cp_preview_line='#191612', cp_preview_ink='#191612', cp_empty_ink='#7a705f', cp_coord='#5e564a',
 cp_shade='rgba(25, 22, 18, .28)', cp_lift='rgba(25, 22, 18, .5)', cp_badge_bg='#191612', cp_badge_ink='#f6f1e3',
 rack_tile='#fbf7ec', rack_tile_ink='#191612', rack_tile_edge='#8c826e', board_frame='#f6f1e3', board_frame_pad='5px', board_under='#191612')

TIMES_DARK = skin(MONO_DARK,
 paper='#13110d', surface='#1a1712', surface_2='#221e18', surface_3='#2b2620', hover='#26221b', selected='#352f26',
 line='#423b30', line_soft='#2e2921', line_strong='#74695a', ink='#ece4d2', muted='#b0a592', on_ink='#13110d',
 green='#ece4d2', accent_soft='#2b2620', accent_strong='#fff8e6', on_accent='#13110d', focus='#d9a566', shadow='#000',
 up_ink='#8fcb98', up_soft='#1f3022', down_ink='#f09a8a', down_soft='#3b211b',
 g_best_ink='#8fcb98', g_inaccuracy_ink='#e6c260', g_mistake_ink='#eda068', g_blunder_ink='#f0918a',
 g_best_soft='#1f3022', g_inaccuracy_soft='#383016', g_mistake_soft='#3b2716', g_blunder_soft='#3d201c', on_grade='#13110d',
 you_fill='#ece4d2', you_ink='#191612', you_border='#74695a', you_ring='#fff8e6', you_outline='#b0a592',
 opp_fill='#0a0907', opp_ink='#ece4d2', opp_border='#8f8472', opp_ring='#0a0907', opp_halo='rgba(236, 228, 210, .85)',
 winner='#ece4d2', crown='#ece4d2', band_up='#1f1b15', band_down='#2c2720', chart_mid='#5d5446', sweep='#e0b24a',
 sweep_soft='#383016', mark_empty='#494236', highlight='#383018', highlight_strong='#54491f',
 winbar_you='#ece4d2', winbar_opp='#0a0907', winbar_edge='#8f8472', winbar_mid='#8f8472', winbar_stripe='#b0a592',
 winbar_up='#5aa567', winbar_up_edge='#a5dcab', winbar_down='#dc6a5c', winbar_down_edge='#f7b0a4', cp_gray_edge='#5d5446',
 cp_square='#1f1b15', cp_3l_bg='#4a4337', cp_3l_ink='#f0e8d6', cp_2l_bg='#322c23', cp_2l_ink='#c4b9a4',
 cp_2w_bg='#857b6b', cp_2w_ink='#13110d', cp_3w_bg='#ece4d2', cp_3w_ink='#191612', cp_gray='#6d6455',
 cp_theirs_letter='#0c0a07', cp_best='#47995f', cp_top='#9474d8', cp_inaccuracy='#d9ac35', cp_mistake='#d97a34', cp_blunder='#d2504a',
 cp_preview='#3a3327', cp_preview_line='#ece4d2', cp_preview_ink='#ece4d2', cp_empty_ink='#8f8472', cp_coord='#a09582',
 cp_badge_bg='#ece4d2', cp_badge_ink='#13110d',
 rack_tile='#ddd3bd', rack_tile_ink='#191612', rack_tile_edge='#8f8472', board_frame='#1a1712', board_frame_pad='5px', board_under='#74695a')

SKINS = {('sage', 'light'): SAGE_LIGHT, ('sage', 'dark'): SAGE_DARK, ('pastel', 'light'): PASTEL_LIGHT, ('pastel', 'dark'): PASTEL_DARK,
         ('wood', 'light'): WOOD_LIGHT, ('wood', 'dark'): WOOD_DARK, ('mono', 'light'): MONO_LIGHT, ('mono', 'dark'): MONO_DARK,
         ('classic', 'light'): CLASSIC_LIGHT, ('classic', 'dark'): CLASSIC_DARK,
         ('deluxe', 'light'): DELUXE_LIGHT, ('deluxe', 'dark'): DELUXE_DARK,
         ('times', 'light'): TIMES_LIGHT, ('times', 'dark'): TIMES_DARK,
         ('holiday', 'light'): HOLIDAY_LIGHT, ('holiday', 'dark'): HOLIDAY_DARK,
         ('fourth', 'light'): FOURTH_LIGHT, ('fourth', 'dark'): FOURTH_DARK,
         ('valentine', 'light'): VALENTINE_LIGHT, ('valentine', 'dark'): VALENTINE_DARK,
         ('stpatrick', 'light'): STPATRICK_LIGHT, ('stpatrick', 'dark'): STPATRICK_DARK,
         ('halloween', 'light'): HALLOWEEN_LIGHT, ('halloween', 'dark'): HALLOWEEN_DARK,
         ('newyear', 'light'): NEWYEAR_LIGHT, ('newyear', 'dark'): NEWYEAR_DARK}
for (_s, _m), _p in SKINS.items():
    if _m == 'dark' and _s not in ('classic', 'deluxe', 'holiday', 'fourth', 'valentine', 'stpatrick', 'halloween', 'newyear'):
        _p.update({'rack-tile': '#d8cfb6', 'rack-tile-ink': '#1d1b15', 'rack-tile-edge': '#9f957a'})

# The heat map in Play it out: the glow on the board's empty squares, and the darker line that marks the same
# play on the page around it. Away from the grade colors, so a likely square never looks like a graded tile.
HEAT = {'sage': (('#0f8f8a', '#0f8f8a'), ('#3cc9bd', '#3cc9bd')),        # teal
        'pastel': (('#e5539c', '#d23f8a'), ('#ff8fca', '#ff8fca')),      # bubblegum
        'wood': (('#a86a00', '#a86a00'), ('#f2b544', '#f2b544')),        # honey
        'mono': (('#141414', '#141414'), ('#ffffff', '#ffffff')),        # ink, or white
        'classic': (('#7a1730', '#7a1730'), ('#ffc861', '#ffc861')),     # maroon, or lamplight
        'deluxe': (('#ffc22e', '#a07a1c'), ('#ffc22e', '#ffc22e')),      # gold leaf
        'times': (('#ff5a36', '#b03420'), ('#ff5a36', '#ff8a70')),       # proofreader's red pencil
        'holiday': (('#cdeeff', '#3885aa'), ('#cdeeff', '#cdeeff')),     # frost
        'fourth': (('#ffffff', '#5a7dbb'), ('#ffffff', '#ffffff')),      # white stars
        'valentine': (('#e6209a', '#e6209a'), ('#ff2ea6', '#ff2ea6')),   # rose
        'stpatrick': (('#ffd54a', '#a07a10'), ('#ffd54a', '#ffd54a')),   # pot of gold
        'halloween': (('#9dff4f', '#4c8a14'), ('#9dff4f', '#9dff4f')),   # witch's brew
        'newyear': (('#ffd27a', '#94793a'), ('#ffd27a', '#ffd27a'))}     # champagne
def _mix(a, b, part):
    a, b = (h.lstrip('#') if len(h) == 7 else ''.join(c * 2 for c in h.lstrip('#')) for h in (a, b))
    return '#' + ''.join(f'{round(int(a[i:i+2], 16) * part + int(b[i:i+2], 16) * (1 - part)):02x}' for i in (0, 2, 4))
for (_s, _m), _p in SKINS.items():
    _heat, _line = HEAT[_s][_m == 'dark']
    _p.update({'heat': _heat, 'heat-line': _line, 'heat-soft': _mix(_line, _p['surface'], .18)})

# Skill and luck on Stats, light then dark. Always a purple and a gold (clover green on St. Patrick's), in shades that suit the skin and stand
# apart from its accent, which draws the rating line above them.
SWING = {'sage': (('#7d58d2', '#b98200'), ('#9a7be6', '#bd8d24')),
         'pastel': (('#9678d8', '#bf8526'), ('#b9a2ee', '#e0b466')),     # lilac and honey
         'wood': (('#7d5cbc', '#b5701c'), ('#a085d8', '#d69a45')),       # violet and amber
         'mono': (('#7c3aed', '#a87f00'), ('#a37cf5', '#d9a400')),       # full strength
         'classic': (('#81508f', '#ad7a1e'), ('#b48ac4', '#cf9d4c')),    # plum and brass
         'deluxe': (('#5d5cb8', '#a07a1c'), ('#8f93e0', '#d3ad4e')),     # indigo and gold leaf
         'times': (('#6b569c', '#a06f12'), ('#a292d0', '#c99a45')),      # violet and ochre printing inks
         'holiday': (('#6a62c8', '#b87a14'), ('#9aa0f0', '#e2b04a')),    # frosty violet and candlelight
         'fourth': (('#7a4fb8', '#b5820f'), ('#a98af0', '#e0b24a')),     # violet and brass band
         'valentine': (('#8a55c0', '#b87434'), ('#b894ea', '#dfa266')),  # orchid and rose gold
         'stpatrick': (('#7560c4', '#3f9b2f'), ('#a394ec', '#5fc25a')),  # heather and lucky clover
         'halloween': (('#8a55cf', '#c2670c'), ('#a47fee', '#d6c04a')),  # witch's purple and pumpkin, or moonlight beside the orange line
         'newyear': (('#6f62b4', '#9a7a2c'), ('#a49ae2', '#cf8e52'))}    # dusk and champagne, or bronze beside the gold line
for (_s, _m), _p in SKINS.items():
    _p['swing-skill'], _p['swing-luck'] = SWING[_s][_m == 'dark']

# New Year's loading screen: the party hat's cone, its stripes, its pom-pom and trim, and one more confetti color.
PARTY = {'sage': (('#2f8a60', '#e9b93c', '#e2704a', '#7d58d2'), ('#4fb583', '#f2c14e', '#f08a63', '#9a7be6')),
         'pastel': (('#e06fa6', '#efc24e', '#5bb5d6', '#8f7ad6'), ('#ff8fca', '#f9dc86', '#86d3ee', '#b9a2ee')),
         'wood': (('#b5432f', '#e3a62c', '#3f8a58', '#3f6f9a'), ('#d65f48', '#f2b544', '#63b07a', '#6f9fcb')),
         'mono': (('#141414', '#f0b400', '#8a8a8a', '#b5b5b5'), ('#f0b400', '#ffffff', '#9a9a9a', '#6a6a6a')),      # grays and one gold
         'classic': (('#7a1730', '#d6a430', '#3a7a5a', '#b8653a'), ('#c23a55', '#ffc861', '#5fae84', '#e08a58')),
         'deluxe': (('#1f3f78', '#cf9a2c', '#7a4a2c', '#5f8fcf'), ('#4f7fd0', '#ffc22e', '#b98050', '#9ec0e6')),
         'times': (('#3a3a3a', '#f6f6f6', '#969696', '#b4b4b4'), ('#d9d9d9', '#2e2e2e', '#8c8c8c', '#b4b4b4')),      # grays; ticker tape for confetti
         'holiday': (('#c62f3a', '#e6b52e', '#1d6b45', '#4fa3cf'), ('#e0444f', '#f6d35a', '#4fb583', '#bfe6fa')),
         'fourth': (('#2a4c86', '#e6b52e', '#c4283a', '#6fa3e8'), ('#5f8fe0', '#f6d35a', '#e8485a', '#ffffff')),
         'valentine': (('#d6457f', '#eda24e', '#7a4a3a', '#e88fb0'), ('#f2689c', '#f7c98a', '#c08a70', '#ffc4d6')),
         'stpatrick': (('#17804f', '#e0b23e', '#7cc04a', '#e08a3c'), ('#3fb57a', '#ffd54a', '#a6dc6a', '#f2a35c')),
         'halloween': (('#6a3fa8', '#f08a2c', '#3a2450', '#7cbf3a'), ('#9a6ae0', '#ff9a3c', '#d3d0cb', '#9dff4f')),
         'newyear': (('#22242e', '#dcae3c', '#9297a6', '#2c4a74'), ('#4a6ea8', '#f2cf66', '#c9ccd6', '#fdf6e2'))}    # black tie and gold
for (_s, _m), _p in SKINS.items():
    _p.update({f'party-{_n}': _c for _n, _c in enumerate(PARTY[_s][_m == 'dark'], 1)})

# The diamond beside a grade the custom tuning counted in (Analysis tuning), the Custom tuning button and the line of
# Performance over time on Stats: a color each skin already wears, apart from every grade.
POINTS = {'sage': ('#0b7773', '#3cc9bd'),        # the heat map's teal
          'pastel': ('#b8307a', '#ff8fca'),      # rose
          'wood': ('#4f3421', '#ecd3ae'),        # walnut and maple
          'mono': ('#141414', '#f2f2f2'),        # ink
          'classic': ('#7a1730', '#e8cb94'),     # maroon and brass
          'deluxe': ('#14233f', '#ecd6a2'),      # navy and gold
          'times': ('#191612', '#ece4d2'),       # ink on newsprint
          'holiday': ('#2b6f91', '#cdeeff'),     # frost
          'fourth': ('#28508f', '#8db8f5'),      # denim
          'valentine': ('#93355c', '#f2a0ba'),   # rose
          'stpatrick': ('#0c4a31', '#f8dd94'),   # deep clover and pot of gold
          'halloween': ('#4a2d6e', '#c7b3dc'),   # midnight plum
          'newyear': ('#5e4a1a', '#f8dd94')}     # bronze and champagne
for (_s, _m), _p in SKINS.items():
    _p['points'] = POINTS[_s][_m == 'dark']

# The heart on a favorite game, light then dark: a shade of its own in every skin.
HEART = {'sage': ('#d6456b', '#f0839c'),         # raspberry
         'pastel': ('#d94f8c', '#ff9cc8'),       # bubblegum
         'wood': ('#a83a3a', '#e8907c'),         # red felt
         'mono': ('#141414', '#ffffff'),         # ink, or white
         'classic': ('#7a1730', '#e88a9c'),      # maroon
         'deluxe': ('#9c2f45', '#f0949c'),       # garnet
         'times': ('#b03420', '#ff8a70'),        # the proofreader's red pencil
         'holiday': ('#c62f3a', '#ff9098'),      # cranberry
         'fourth': ('#c4283a', '#ff8f9b'),       # firecracker
         'valentine': ('#d6246e', '#ff7fb4'),    # rose
         'stpatrick': ('#2f8a3f', '#7ad672'),    # a clover's leaf
         'halloween': ('#c2560c', '#ff9a3c'),    # pumpkin
         'newyear': ('#94793a', '#ffd27a')}      # champagne
# The second color of a special theme's own mark; the others have one color.
HEART_TRIM = {'holiday': ('#b07d14', '#f6d35a'),     # the ornament's gold cap
              'fourth': ('#28508f', '#8db8f5'),      # the rocket's blue nose
              'valentine': ('#7a3b2e', '#ffd3df'),   # a chocolate heart before the rose one, or a pale one
              'halloween': ('#4f7a1e', '#9dcf5a')}   # the pumpkin's stem
for (_s, _m), _p in SKINS.items():
    _p['heart'] = HEART[_s][_m == 'dark']
    _p['heart-trim'] = HEART_TRIM.get(_s, HEART[_s])[_m == 'dark']

# The Recalculate button and its note when analysis fails: the skin's own Blunder red, deeper on light pages and
# brighter on dark ones so that its words read.
for (_s, _m), _p in SKINS.items():
    _p['alert'] = _mix(_p['cp-blunder'], '#fff', .84) if _m == 'dark' else _mix(_p['cp-blunder'], '#000', .78)
    _p['on-alert'] = _p['on-grade'] if _m == 'dark' else '#fff'
