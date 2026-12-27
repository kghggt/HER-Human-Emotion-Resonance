from pypinyin import lazy_pinyin, Style
from pypinyin.constants import PHRASES_DICT
from text import symbols
from pathlib import Path
import json, sys, os, re, numpy as np

folder = Path('model')
vocab = json.loads(
    Path('chinese-roberta-wwm-ext-large/tokenizer.json').read_text())['model']['vocab']
pron = {
    s.split()[0]: s.split()[1:]
    for s in (Path(os.environ['GSV']) / 'text/opencpop-strict.txt').read_text().splitlines()
    if s.strip()
}


def phone(s):
    if s in ',.!?-…': return [symbols.index(s)]
    if not s or s[-1] not in '12345' or s[:-1] not in pron: return []
    i, f = pron[s[:-1]]
    return [symbols.index(i), symbols.index(f + s[-1])]


def syllables(text):
    items = lazy_pinyin(text, style=Style.TONE3, neutral_tone_with_five=True)
    return [phone(s) for s in items]


def record(t, p):
    return t + '\t' + ' '.join(str(x) for row in p for x in row)


chars = {}
out = []
for c in [chr(i) for i in range(0x4e00, 0x9fa6)] + list(',.!?-…'):
    p = syllables(c)[0]
    if not p: continue
    chars[c] = p
    out.append(record(c, [[vocab.get(c, 100)], p]))
out2 = []
for phrase in list(PHRASES_DICT) + [
        '你好', '你好呀', '不过', '不用', '不对', '不是', '不去', '一天', '一起', '一个', '一切', '不会', '不到', '不少', '没关系',
        '意识', '今天', '怎么样', '觉得', '什么', '喜欢', '朋友', '早上'
]:
    if len(phrase) > 5 or len(phrase) < 2 or not all(c in chars and len(chars[c]) == 2
                                                     for c in phrase):
        continue
    p = syllables(phrase)
    if len(p) != len(phrase) or any(len(x) != 2 for x in p): continue
    if phrase == '你好':
        p = syllables('泥好')
        p[0] = phone('ni2')
    if phrase == '你好呀': p[0] = phone('ni2')
    if phrase in ('不过', '不用', '不对', '不是', '不去', '不会', '不到'): p[0] = phone('bu2')
    if phrase in ('一个', '一切'): p[0] = phone('yi2')
    if phrase in ('一天', '一起'): p[0] = phone('yi4')
    if p != [chars[c] for c in phrase]: out2.append(record(phrase, p))
(folder / 'phones.tsv').write_text('\n'.join(out + out2) + '\n', encoding='utf-8')
ref = '不过,既然现在意识到了,还不算晚.'
seq = [
    phone(s)
    for s in 'bu2 guo4 , ji4 ran2 xian4 zai4 yi4 shi2 dao4 le5 , hai2 bu2 suan4 wan3 .'.split()
]
ids = np.array([x for row in seq for x in row], dtype='<i4')
print(len(out), len(out2), len(ids), ref, ids)
ids.tofile(folder / 'reference.ids')
