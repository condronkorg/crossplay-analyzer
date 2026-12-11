"""Write wordfreq-en-rare.txt: Zipf scores for English words outside the 25,000-word list.

The Highlights page ranks played words by rarity. The bundled 25,000-word list stops at about Zipf 3.4, so
most words a strong player finds are missing from it and used to tie. This file adds every other
alphabetic 2-15 letter word in wordfreq's large English list (Zipf 1.0-3.9), one line per Zipf tenth:
"<zipf> word word ...". Data: wordfreq by Robyn Speer, CC BY-SA 4.0 (see WORD_FREQUENCY.md).

usage: pip install wordfreq && python3 tools/wordfreq_rare.py
"""
import json, math, re
from pathlib import Path
from importlib.metadata import version
from wordfreq import get_frequency_dict
WORDFREQ_VERSION = version('wordfreq')

ROOT = Path(__file__).resolve().parent.parent
top = {word for word, _ in json.load(open(ROOT / 'wordfreq-en-25000-log.json'))}
buckets = {}
for word, frequency in get_frequency_dict('en', wordlist='large').items():
    if not re.fullmatch(r'[a-z]{2,15}', word) or word in top:
        continue
    buckets.setdefault(round(math.log10(frequency) + 9, 1), []).append(word)
lines = ['# wordfreq ' + WORDFREQ_VERSION + ' large English list, words outside wordfreq-en-25000; CC BY-SA 4.0',
         '# <zipf> words...  (Zipf = log10 of uses per billion words)']
lines += [f'{zipf:.1f} ' + ' '.join(sorted(words)) for zipf, words in sorted(buckets.items(), reverse=True)]
(ROOT / 'wordfreq-en-rare.txt').write_text('\n'.join(lines) + '\n')
print(sum(len(words) for words in buckets.values()), 'words')
