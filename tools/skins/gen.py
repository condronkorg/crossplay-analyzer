# Writes review-skins.css from palettes.py. Run after changing a palette: python3 tools/skins/gen.py
# (SKINS_CSS=<path> writes somewhere else). Run check.py first.
import sys
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
from palettes import SKINS, SAGE_LIGHT
def block(sel, tokens, extra=''):
    items = [f'--{k}: {v};' for k, v in tokens.items()]
    lines, cur = [], ''
    for it in items:
        if len(cur) + len(it) > 118: lines.append(cur.rstrip()); cur = ''
        cur += it + ' '
    if cur: lines.append(cur.rstrip())
    return sel + ' {\n' + (('  ' + extra + '\n') if extra else '') + '\n'.join('  ' + l for l in lines) + '\n}\n'
out = ['''/* Skins: every color in the review comes from these slots, so a skin is one set of values per mode.
   The page's <html> carries data-skin (sage, pastel, wood, mono, classic, deluxe, times, holiday, fourth,
   valentine, stpatrick, halloween, newyear) and data-theme (light or dark); see
   review-skins.js. Sage light is the default look. The classic layout always keeps the default. */
''']
out.append(block(':root', SAGE_LIGHT))
names = {'sage': 'Sage: the original tool', 'pastel': 'Pastel: soft tile tints', 'wood': 'Wood: a warm tournament board',
         'mono': 'Mono: grays, with only the grades in color', 'classic': 'Classic: maroon and wood, like an old-school board',
         'deluxe': 'Deluxe: walnut, navy and gold, like a modern deluxe board',
         'times': 'Times: an old newspaper, black ink on newsprint',
         'holiday': 'Holiday: a snowy pine board in a candy-cane frame',
         'fourth': 'Fourth of July: a denim-blue board with red and white piping',
         'valentine': "Valentine's: a blush board in a chocolate frame",
         'stpatrick': "St. Patrick's: an emerald board in a gold braid",
         'halloween': 'Halloween: a midnight-plum board with cobwebs',
         'newyear': "New Year's: a black-tie board in a gold art deco frame"}
for (s, m), p in SKINS.items():
    if (s, m) == ('sage', 'light'): continue
    diff = {k: v for k, v in p.items() if SAGE_LIGHT[k] != v}
    sel = f':root[data-skin="{s}"]' + (f'[data-theme="dark"]' if m == 'dark' else ':not([data-theme="dark"])') + ' body:not([data-review-layout="classic"])'
    out.append(f'/* {names[s]}, {m} */\n' + block(sel, diff, 'color-scheme: dark;' if m == 'dark' else ''))
out.append('''/* Dark modes: a dark square on a dark page gets a light halo, like the chart markers, so the opponent's mark still reads. */
:root[data-theme="dark"] body:not([data-review-layout="classic"]) .player-mark.theirs { box-shadow: 0 0 0 1px var(--opp-halo); }
''')
import os
default = __import__('pathlib').Path(__file__).resolve().parents[2] / 'review-skins.css'
open(os.environ.get('SKINS_CSS', default), 'w').write('\n'.join(out))
print(sum(len(x) for x in out), 'bytes')
