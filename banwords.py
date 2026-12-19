# -*- coding: utf-8 -*-
"""Profanity / insult filter for proclamations (normalising, evasion-resistant for spaced/dotted letters)."""
import re
BAD = """کیر کیری کون کونی کص کصکش کسکش کسخل کصخل کسننه کصننه کسمادر کسشر کسشعر جنده جندگی جنده‌زاده
قحبه مادرقحبه مادرجنده پدرسگ پدرسوخته حرومزاده حرامزاده حرومی گایید گاییدم گاییدن میگام میگایم بگایم گاییده
دیوث بیناموس عوضی کثافت آشغال لاشی گوه گه تخمی خایه خایمال ننتو ننتو‌گاییدم چاقال کونده کونکش ممه‌خور
فاک شیت بیچ کانت داک
fuck fucker shit bitch asshole dick cunt bastard motherfucker""".split()
SUF = ('', 'ی', 'ا', 'ها', 'م', 'ت', 'ش', 'تو', 'مو', 'ه', 'ان', 'ای', 'ایی')
_extra = set()

def squash(s):
    s = str(s or '').lower()
    s = s.replace('ي', 'ی').replace('ك', 'ک').replace('ۀ', 'ه').replace('ة', 'ه')
    s = re.sub('[\u064B-\u065F\u0640\u200c\u200d\u200e\u200f]', '', s)
    return s

def tokens(s):
    return [t for t in re.split(r'[^\w\u0600-\u06FF]+', squash(s)) if t]

def _norm_word(w):
    return squash(w).replace('‌', '')

def _hit(t, words):
    t2 = re.sub(r'(.)\1{2,}', r'\1', t)  # looooong
    for w in words:
        for cand in (t, t2):
            for suf in SUF:
                if cand == w + suf: return w
    return None

def find_bad(text, extra=()):
    words = {_norm_word(w) for w in BAD} | {_norm_word(w) for w in extra} | _extra
    toks = tokens(text)
    for t in toks:
        h = _hit(t, words)
        if h: return h
    for a, c in zip(toks, toks[1:]):
        h = _hit(a + c, words)
        if h: return h
    # spaced letters: "ک ی ر" / "k.i.r"
    run = []
    for t in toks + ['']:
        if len(t) == 1: run.append(t); continue
        if len(run) >= 3:
            j = ''.join(run)
            h = _hit(j, words)
            if h: return h
        run = []
    # dotted/starred inside word
    for chunk in re.findall(r'[\w\u0600-\u06FF](?:[\s\.\-_\*\u200c]+[\w\u0600-\u06FF]){2,}', squash(text)):
        j = re.sub(r'[\s\.\-_\*]+', '', chunk)
        h = _hit(j, words)
        if h: return h
    return None
