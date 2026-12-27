# Checks every skin and mode in palettes.py: WCAG contrast for text and marks, and that the grade colors
# stay apart for normal, deuteranopic and protanopic vision. Prints one line per check; anything not 'ok' needs a fix.
import sys, math, itertools
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
from palettes import SKINS
def rgb(h):
    h = h.lstrip('#')
    if len(h) == 3: h = ''.join(c*2 for c in h)
    return tuple(int(h[i:i+2], 16)/255 for i in (0, 2, 4))
def lin(c): return c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4
def lum(h): r, g, b = map(lin, rgb(h)); return .2126*r + .7152*g + .0722*b
def cr(a, b): la, lb = sorted((lum(a), lum(b)), reverse=True); return (la+.05)/(lb+.05)
def lab_from_lin(r, g, b):
    x = (.4124*r + .3576*g + .1805*b)/.95047; y = .2126*r + .7152*g + .0722*b; z = (.0193*r + .1192*g + .9505*b)/1.08883
    f = lambda t: t**(1/3) if t > .008856 else 7.787*t + 16/116
    return 116*f(y)-16, 500*(f(x)-f(y)), 200*(f(y)-f(z))
def lab(h): return lab_from_lin(*map(lin, rgb(h)))
MAT = {'deutan': [[0.367322,0.860646,-0.227968],[0.280085,0.672501,0.047413],[-0.011820,0.042940,0.968881]],
       'protan': [[0.152286,1.052583,-0.204868],[0.114503,0.786281,0.099216],[-0.003882,-0.048116,1.051998]]}
def sim(h, kind):
    r, g, b = map(lin, rgb(h)); m = MAT[kind]
    out = [max(0, min(1, m[i][0]*r + m[i][1]*g + m[i][2]*b)) for i in range(3)]
    return lab_from_lin(*out)
def de(a, b): return math.dist(a, b)
def over(a, b, part): return '#' + ''.join(f'{round(255 * (x * part + y * (1 - part))):02x}' for x, y in zip(rgb(a), rgb(b)))
TEXT = [('ink','paper'),('ink','surface'),('ink','surface-2'),('muted','surface'),('muted','surface-2'),('muted','paper'),
        ('on-ink','ink'),('up-ink','up-soft'),('down-ink','down-soft'),('up-ink','surface'),('down-ink','surface'),
        ('g-best-ink','surface'),('g-inaccuracy-ink','surface'),('g-mistake-ink','surface'),('g-blunder-ink','surface'),
        ('g-inaccuracy-ink','g-inaccuracy-soft'),('g-mistake-ink','g-mistake-soft'),('g-blunder-ink','g-blunder-soft'),
        ('you-ink','you-fill'),('opp-ink','opp-fill'),('cp-badge-ink','cp-badge-bg'),('on-accent','green'),('on-alert','alert'),('alert','surface'),('green','surface'),
        ('cp-3l-ink','cp-3l-bg'),('cp-2l-ink','cp-2l-bg'),('cp-2w-ink','cp-2w-bg'),('cp-3w-ink','cp-3w-bg'),('cp-empty-ink','cp-square'),
        ('cp-theirs-letter','cp-best'),('cp-theirs-letter','cp-top'),('cp-theirs-letter','cp-inaccuracy'),('cp-theirs-letter','cp-mistake'),('cp-theirs-letter','cp-blunder'),('cp-theirs-letter','cp-gray'),('ink','heat-soft')]
GR = ['cp-top', 'cp-best','cp-inaccuracy','cp-mistake','cp-blunder','cp-gray']
PREM = ['cp-3l-bg','cp-2l-bg','cp-2w-bg','cp-3w-bg','cp-square']
bad = 0
for (s, m), p in SKINS.items():
    issues = []
    for fg, bg in TEXT:
        c = cr(p[fg], p[bg]); need = 3.0 if fg.startswith('cp-') and fg.endswith('-ink') or fg in ('cp-theirs-letter',) else 4.5
        if fg in ('cp-empty-ink',): need = 3.0
        if c < need: issues.append(f'{fg}/{bg} {c:.2f}<{need}')
    for a, b in itertools.combinations(GR, 2):
        d = de(lab(p[a]), lab(p[b])); dd = min(de(sim(p[a], k), sim(p[b], k)) for k in MAT)
        if d < 20 or dd < 10: issues.append(f'{a}~{b} dE {d:.0f} cvd {dd:.0f}')
    for a in GR[:4]:
        for b in PREM:
            d = de(lab(p[a]), lab(p[b])); dd = min(de(sim(p[a], k), sim(p[b], k)) for k in MAT)
            if d < 15 or dd < 8: issues.append(f'{a}~{b} dE {d:.0f} cvd {dd:.0f}')
    # The heat map has to show on every kind of square, and its line on the page.
    for sq in PREM:
        d = min(de(lab(over(p['heat'], p[sq], .5)), lab(p[sq])), *(de(sim(over(p['heat'], p[sq], .5), k), sim(p[sq], k)) for k in MAT))
        if d < 12: issues.append(f'heat on {sq} dE {d:.0f}')
    c = cr(p['heat-line'], p['surface'])
    if c < 3: issues.append(f'heat-line/surface {c:.2f}<3')
    # Skill and luck bars show on the page and tell apart from each other and from the rating line.
    skill, luck = p['swing-skill'], p['swing-luck']
    for name, color in (('swing-skill', skill), ('swing-luck', luck)):
        c = cr(color, p['surface']); d = de(lab(color), lab(p['green']))
        if c < 3: issues.append(f'{name}/surface {c:.2f}<3')
        if d < 20: issues.append(f'{name}~green dE {d:.0f}')
    d = min(de(lab(skill), lab(luck)), *(de(sim(skill, k), sim(luck, k)) for k in MAT))
    if d < 20: issues.append(f'swing-skill~swing-luck dE {d:.0f}')
    # The party hat and confetti show on the page, and the hat on the tile it sits on.
    party = [p[f'party-{n}'] for n in range(1, 5)]
    for n, color in enumerate(party, 1):
        if s == 'times' and n not in (1, 3): continue  # throws ticker tape, so only the hat's own edges count
        d = de(lab(color), lab(p['paper']))
        if d < 22: issues.append(f'party-{n}/paper dE {d:.0f}')
    # The Times tile is ink, and the hat's trim parts it from that.
    on_tile = ('party-3', party[2], 'ink', p['ink']) if s == 'times' else ('party-1', party[0], 'rack-tile', p['rack-tile'])
    for one, color, name, other in (on_tile, ('party-1', party[0], 'party-2', party[1]), ('party-1', party[0], 'party-3', party[2])):
        d = de(lab(color), lab(other))
        if d < 22: issues.append(f'{one}~{name} dE {d:.0f}')
    # The tuning diamond shows on the page and never looks like a grade.
    c = cr(p['points'], p['surface'])
    if c < 4.5: issues.append(f'points/surface {c:.2f}<4.5')
    for g in GR[:5]:
        d = min(de(lab(p['points']), lab(p[g])), *(de(sim(p['points'], k), sim(p[g], k)) for k in MAT))
        if d < 12: issues.append(f'points~{g} dE {d:.0f}')
    # The heart shows on a game card and on the Summary.
    for name in ('heart', 'heart-trim'):
        c = cr(p[name], p['surface'])
        if c < 3: issues.append(f'{name}/surface {c:.2f}<3')
    if m == 'dark':
        for g in GR:
            c = cr(p['on-grade'], p[g])
            if c < 3: issues.append(f'dark glyph on {g} {c:.2f}<3')
    # mistake vs blunder detail
    mb = (de(lab(p['cp-mistake']), lab(p['cp-blunder'])), *(de(sim(p['cp-mistake'], k), sim(p['cp-blunder'], k)) for k in MAT))
    print(f'{s:7s} {m:5s} mistake/blunder dE {mb[0]:.0f} deutan {mb[1]:.0f} protan {mb[2]:.0f} | ' + ('; '.join(issues) or 'ok'))
    bad += len(issues)
