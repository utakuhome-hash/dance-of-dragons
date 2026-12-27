# -*- coding: utf-8 -*-
"""knights: سیستم شوالیه‌ها — قرارداد با خاندان‌ها، تخصص، افتخار و باف‌های ویژه."""
import json, logging
from aiohttp import web

log = logging.getLogger("knights")
KNIGHT_HOUSE = 'شوالیه‌ها'
MAX_PER_HOUSE = 3
CAP = 0.20
SPECS = {
    'sword':   {'label': 'شمشیرزن', 'icon': '⚔️', 'buffs': {'army_attack': 0.03, 'training_speed': 0.02}},
    'guard':   {'label': 'نگهبان', 'icon': '🛡️', 'buffs': {'army_defense': 0.03, 'wall_strength': 0.03}},
    'rider':   {'label': 'سوارکار', 'icon': '🐎', 'buffs': {'training_speed': 0.04, 'army_upkeep': -0.01}},
    'steward': {'label': 'مباشر', 'icon': '📜', 'buffs': {'army_upkeep': -0.03, 'build_cost': -0.03}},
    'envoy':   {'label': 'سفیر', 'icon': '🕊️', 'buffs': {'trade_profit': 0.03, 'exchange_cost': -0.03}},
}
BUFF_FA = {'army_attack': 'حمله‌ی ارتش', 'army_defense': 'دفاع ارتش', 'wall_strength': 'استحکام دیوار', 'training_speed': 'سرعت آموزش',
           'army_upkeep': 'هزینه‌ی نگهداری ارتش', 'build_cost': 'هزینه‌ی ساخت', 'trade_profit': 'سود تجارت', 'exchange_cost': 'هزینه‌ی تبادل'}
RANKS = [(0, 'اسکوایر'), (60, 'شوالیه'), (200, 'سرِ ارشد'), (500, 'فرمانده')]
MAX_LEVEL = 5
_ready = {'ok': False}

def rank_idx(honor):
    r = 0
    for i, (need, _n) in enumerate(RANKS):
        if honor >= need: r = i
    return r

def scale(level, rank): return 1.0 + 0.3 * int(level or 0) + 0.2 * int(rank or 0)

def spec_buffs(spec, level, honor):
    s = SPECS.get(spec)
    if not s: return {}
    m = scale(level, rank_idx(honor or 0))
    return {k: round(v * m, 4) for k, v in s['buffs'].items()}

import re as _re, zlib as _zlib
POOL = ['army_attack', 'army_defense', 'wall_strength', 'training_speed', 'army_upkeep', 'build_cost', 'trade_profit', 'exchange_cost']
NEG = {'army_upkeep', 'build_cost', 'exchange_cost'}
CURATED = [
 ('criston', 'سازنده‌ی پادشاه', '👑', {'army_attack': 0.04, 'army_defense': 0.02}),
 ('harwin', 'شکسته‌استخوان', '🦴', {'army_attack': 0.04, 'army_upkeep': -0.02}),
 ('lyonel', 'دستِ شاه', '✊', {'army_defense': 0.03, 'build_cost': -0.03}),
 ('gwayne', 'نیزه‌ی هایتاور', '🗼', {'army_attack': 0.04, 'trade_profit': 0.02}),
 ('hobert', 'سنگین‌وزنِ اولدتاون', '🏛️', {'army_defense': 0.03, 'wall_strength': 0.03}),
 ('erryk', 'سایه‌ی سفید', '🕊️', {'army_defense': 0.04, 'wall_strength': 0.02}),
 ('arryk', 'سایه‌ی سیاه', '🖤', {'army_attack': 0.04, 'army_defense': 0.02}),
 ('rickard thorne', 'نگهبانِ استوار', '🛡️', {'army_defense': 0.03, 'training_speed': 0.02}),
 ('luthor', 'لارجنتِ بی‌باک', '⚔️', {'army_attack': 0.03, 'army_defense': 0.03}),
 ('alfred broome', 'برومِ مکار', '🐍', {'exchange_cost': -0.03, 'trade_profit': 0.02}),
 ('lonmouth', 'خوش‌لباسِ دربار', '🎭', {'trade_profit': 0.03, 'training_speed': 0.02}),
 ('roderick', 'بلندقامتِ شمال', '❄️', {'wall_strength': 0.04, 'army_defense': 0.03}),
 ('marston', 'مارستونِ وفادار', '🏹', {'training_speed': 0.03, 'army_upkeep': -0.02}),
 ('barristan', 'بریستانِ دلاور', '🦁', {'army_defense': 0.04, 'army_upkeep': -0.02}),
 ('jaime', 'شمشیرِ طلایی', '🗡️', {'army_attack': 0.04, 'training_speed': 0.02}),
 ('dunk', 'دانکِ بلندقامت', '🛡️', {'wall_strength': 0.04, 'army_upkeep': -0.02}),
 ('duncan', 'دانکِ بلندقامت', '🛡️', {'wall_strength': 0.04, 'army_upkeep': -0.02}),
 ('dayne', 'شمشیرِ سپیده‌دم', '🌅', {'army_attack': 0.05, 'army_defense': 0.02}),
 ('brienne', 'بانوی تارث', '💪', {'army_defense': 0.04, 'wall_strength': 0.02}),
 ('loras', 'شوالیه‌ی گل‌ها', '🌹', {'training_speed': 0.04, 'trade_profit': 0.02}),
 ('beric', 'برق‌آسا', '⚡', {'army_defense': 0.03, 'training_speed': 0.03}),
 ('criston', 'سازنده‌ی پادشاه', '👑', {'army_attack': 0.03, 'training_speed': 0.03}),
 ('cargyll', 'سایه‌ی گارد شاهی', '🛡️', {'army_defense': 0.04, 'wall_strength': 0.02}),
 ('marbrand', 'شمشیرِ ماربرند', '⚔️', {'army_attack': 0.03, 'build_cost': -0.02}),
 ('royce', 'سپرِ وِیل', '🛡️', {'wall_strength': 0.04, 'army_defense': 0.02}),
 ('darklyn', 'نگهبانِ دَسکندیل', '🏰', {'wall_strength': 0.03, 'army_upkeep': -0.03}),
 ('westerling', 'نگهبانِ قدیمی', '🕯️', {'army_defense': 0.03, 'army_upkeep': -0.02}),
 ('hightower', 'شوالیه‌ی برجِ بلند', '🗼', {'army_attack': 0.03, 'trade_profit': 0.03}),
 ('redwyne', 'سردارِ رِدواین', '⚓', {'exchange_cost': -0.03, 'trade_profit': 0.03}),
 ('strong', 'دستِ نیرومند', '✊', {'army_attack': 0.03, 'build_cost': -0.03}),
 ('clegane', 'سگِ شکاری', '🐕', {'army_attack': 0.05, 'training_speed': 0.01}),
 ('white', 'سپیدِ وفادار', '⚪', {'army_upkeep': -0.03, 'army_defense': 0.03}),
]
EPI = ['نگهبانِ سوگند', 'سپرِ وفادار', 'شمشیرِ خاموش', 'سوارِ شب', 'پرچمدارِ دلیر', 'نگهبانِ دروازه', 'شکارچیِ مرزها', 'پاسدارِ راه', 'تیغِ سپیده', 'محافظِ کاروان', 'دلاورِ میدان', 'نگهبانِ شب']
ICO = ['⚔️', '🛡️', '🐎', '🗡️', '🏹', '🦅', '🐺', '🦌', '🔥', '🌙']
def _ekey(name):
    n = str(name or ''); e = n.split('|')[-1] if '|' in n else n
    return ' '.join(_re.sub(r'[^a-z ]', ' ', e.lower()).split())
def signature(name):
    key = _ekey(name) or str(name or '')
    for sub, epi, ico, b in CURATED:
        if sub in key: return {'epithet': epi, 'icon': ico, 'buffs': dict(b)}
    h = _zlib.crc32(key.encode('utf8'))
    a = POOL[h % len(POOL)]; b = POOL[(h // 8 % (len(POOL) - 1) + 1 + POOL.index(a)) % len(POOL)]
    mag = lambda x, s: -s if x in NEG else s
    return {'epithet': EPI[(h // 64) % len(EPI)], 'icon': ICO[(h // 1024) % len(ICO)],
            'buffs': {a: mag(a, 0.02 + 0.01 * ((h // 3) % 3)), b: mag(b, 0.02 + 0.01 * ((h // 7) % 2))}}
def sig_buffs(name, level, honor):
    m = scale(level, rank_idx(honor or 0))
    return {k: round(v * m, 4) for k, v in signature(name)['buffs'].items()}

MISSIONS = {
 'easy': [
  ('escort', 'اسکورتِ کاروان', 'کاروانی از بازرگانان باید از جاده‌ی پادشاه عبور کند.', 'کاروان سالم به مقصد رسید و بازرگانان تو را دعا کردند.', 'مه غلیظ بود و کاروان کند پیش رفت؛ پاداش کمی گرفتی.'),
  ('patrol', 'گشتِ جاده‌ی پادشاه', 'نگهبانانِ جاده نیاز به شمشیری آزموده دارند.', 'جاده امن شد و روستاییان نفس راحتی کشیدند.', 'جاده شلوغ بود و رد کسی را نگرفتی.'),
  ('gate', 'نگهبانیِ دروازه', 'یک شبِ طولانی پشتِ دروازه‌ی قلعه.', 'تا سپیده بیدار ماندی و نفوذی را گرفتی.', 'چشمانت سنگین شد و یک شب بی‌حاصل گذشت.'),
  ('squires', 'تمرینِ اسکوایرها', 'جوانان مشتاقِ یادگرفتنِ شمشیر هستند.', 'شاگردانت با تو بالیدند و نامت بر سر زبان‌ها افتاد.', 'اسکوایرها بی‌انضباط بودند و روز هدر رفت.'),
 ],
 'medium': [
  ('bandits', 'شکارِ راهزنان', 'گروهی راهزن در جنگل کمین کرده‌اند.', 'راهزنان را پراکنده کردی و غنیمت را بازگرداندی.', 'راهزنان در تاریکی گریختند و تو را فریب دادند.'),
  ('courier', 'نامه‌ی مُهرشده', 'نامه‌ای محرمانه باید پیش از غروب به قلعه‌ی دوردست برسد.', 'نامه به دست درست رسید و پاداشی دریافت کردی.', 'باران جاده را بست و نامه دیر رسید.'),
  ('village', 'تورنمنتِ دهکده', 'جشنواره‌ای در دهکده برگزار می‌شود و مردم قهرمانی می‌خواهند.', 'جام را بردی و مردم نامت را فریاد زدند.', 'در دور آخر یک نیزه‌دار گمنام تو را از اسب انداخت.'),
  ('towers', 'بازرسیِ برج‌های مرزی', 'برج‌های دیده‌بانیِ مرز نیاز به بازدید دارند.', 'کمبودها را گزارش کردی و مرز محکم‌تر شد.', 'طوفان راه را بست و بازرسی ناقص ماند.'),
 ],
 'hard': [
  ('beast', 'شکارِ گرازِ خون‌خوار', 'جانوری هولناک روستاها را ویران می‌کند.', 'جانور را از پا درآوردی و دندانش را غنیمت گرفتی.', 'زخمی شدی و جانور در بیشه گریخت.'),
  ('rescue', 'نجاتِ گروگان', 'خانواده‌ای از اشراف به دست یاغیان افتاده‌اند.', 'گروگان‌ها را آزاد کردی و اشراف مدیونت شدند.', 'یاغیان جا عوض کردند و رد گروگان‌ها گم شد.'),
  ('champion', 'دوئل با قهرمانِ یاغی', 'مردی خود را شکست‌ناپذیر می‌خواند و همه را به نبرد دعوت می‌کند.', 'او را به خاک انداختی و قهرمانیِ دروغینش را برچیدی.', 'او آن روز سریع‌تر بود؛ با غرور زخمی بازگشتی.'),
  ('scout', 'شناساییِ اردوگاهِ دشمن', 'باید بی‌صدا به اردوگاهِ دشمن نزدیک شوی.', 'شمار و موقعیتِ لشکر را دقیق آوردی و لرد تحسینت کرد.', 'گشتی تو را دید و ناگزیر عقب نشستی.'),
 ],
}
REWARD = {'easy': (2, 80, 0.85), 'medium': (4, 160, 0.65), 'hard': (7, 300, 0.45)}
DIFF_FA = {'easy': 'آسان', 'medium': 'متوسط', 'hard': 'دشوار'}
import random as _rnd, datetime as _dt

def todays(day):
    n = day.toordinal(); out = []
    for d in ('easy', 'medium', 'hard'):
        L = MISSIONS[d]; m = L[(n * 7 + len(out) * 3) % len(L)]
        out.append({'key': m[0], 'diff': d, 'title': m[1], 'desc': m[2], 'win': m[3], 'lose': m[4]})
    return out

def chance(diff, level, honor, power=0):
    base = REWARD[diff][2]
    return min(0.95, round(base + 0.04 * int(level or 0) + 0.03 * rank_idx(honor or 0) + 0.01 * int(power or 0), 3))

def merge(into, add):
    for k, v in add.items(): into[k] = round(into.get(k, 0) + v, 4)

SLOT_FA = {'weapon': 'سلاح', 'shield': 'سپر', 'head': 'کلاه‌خود', 'body': 'تن‌پوش', 'feet': 'چکمه و دستکش', 'cloak': 'شنل'}
ITEMS = {
    'sword':     {'name': 'شمشیر آهنیِ ساده', 'slot': 'weapon', 'price': 400, 'buffs': {'army_attack': 0.01}},
    'crossbow':  {'name': 'کمانِ پولادیِ سبک', 'slot': 'weapon', 'price': 600, 'buffs': {'army_attack': 0.015}},
    'shield':    {'name': 'سپرِ چوبیِ حلقه‌دار', 'slot': 'shield', 'price': 450, 'buffs': {'army_defense': 0.01, 'wall_strength': 0.005}},
    'helm':      {'name': 'کلاه‌خودِ آهنی', 'slot': 'head', 'price': 350, 'buffs': {'army_defense': 0.01}},
    'chainmail': {'name': 'زرهِ زنجیری', 'slot': 'body', 'price': 900, 'buffs': {'army_defense': 0.02}},
    'jerkin':    {'name': 'جلیقه‌ی چرمی', 'slot': 'body', 'price': 300, 'buffs': {'army_upkeep': -0.01, 'training_speed': 0.005}},
    'boots':     {'name': 'چکمه و دستکشِ چرمی', 'slot': 'feet', 'price': 300, 'buffs': {'training_speed': 0.015}},
    'cloak':     {'name': 'شنلِ مسافر', 'slot': 'cloak', 'price': 250, 'buffs': {'trade_profit': 0.01, 'exchange_cost': -0.01}},
}
def item_buffs(keys):
    t = {}
    for k in (keys or []):
        it = ITEMS.get(k)
        if it: merge(t, it['buffs'])
    return t

def cap(b):
    return {k: max(-CAP, min(CAP, v)) for k, v in b.items()}

def _yrs_to_weeks(d):  # DODV88: UI به «سال بازی» می‌فرستد (مضرب ۷)؛ داخل سیستم هنوز هفته است
    y = d.get('years')
    if y is not None:
        y = int(y)
        if y < 7 or y % 7: raise ValueError('years')
        return y // 7
    return int(d.get('weeks'))

DDL = ["""CREATE TABLE IF NOT EXISTS knight_offers(id BIGSERIAL PRIMARY KEY, house_id BIGINT NOT NULL, lord_player_id BIGINT NOT NULL, knight_player_id BIGINT NOT NULL,
          weeks INT NOT NULL, wage BIGINT NOT NULL, status TEXT NOT NULL DEFAULT 'pending', created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
       """CREATE TABLE IF NOT EXISTS knight_items(player_id BIGINT NOT NULL, item_key TEXT NOT NULL, equipped BOOLEAN NOT NULL DEFAULT TRUE,
          bought_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), PRIMARY KEY(player_id, item_key))""",
       """CREATE TABLE IF NOT EXISTS knight_profiles(player_id BIGINT PRIMARY KEY, specialty TEXT, spec_level INT NOT NULL DEFAULT 0,
          honor INT NOT NULL DEFAULT 0, coins BIGINT NOT NULL DEFAULT 0, ask_coins BIGINT NOT NULL DEFAULT 300,
          available BOOLEAN NOT NULL DEFAULT FALSE, blurb TEXT)""",
       """CREATE TABLE IF NOT EXISTS knight_contracts(id BIGSERIAL PRIMARY KEY, house_id BIGINT NOT NULL, lord_player_id BIGINT NOT NULL,
          knight_player_id BIGINT NOT NULL, weeks INT NOT NULL, wage BIGINT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
          started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), ends_at TIMESTAMPTZ NOT NULL)""",
       """CREATE TABLE IF NOT EXISTS knight_missions_done(player_id BIGINT NOT NULL, day DATE NOT NULL, mission_key TEXT NOT NULL,
          success BOOLEAN NOT NULL, honor INT NOT NULL DEFAULT 0, coins BIGINT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day, mission_key))""",
       "CREATE INDEX IF NOT EXISTS knight_contracts_idx ON knight_contracts(status, house_id, knight_player_id)"]

async def ensure(conn):
    if _ready['ok']: return
    for q in DDL: await conn.execute(q)
    try:  # DODV88: دستمزد درخواستی از «در هفته» به «در سال بازی» (۱ سال بازی = ۱ روز واقعی)
        await conn.execute("CREATE TABLE IF NOT EXISTS knight_migr(k TEXT PRIMARY KEY)")
        if await conn.fetchval("INSERT INTO knight_migr(k) VALUES('v88_ask_year') ON CONFLICT DO NOTHING RETURNING 1"):
            await conn.execute("UPDATE knight_profiles SET ask_coins = GREATEST(10, ROUND(ask_coins / 7.0))")
        await conn.execute("ALTER TABLE knight_profiles ALTER COLUMN ask_coins SET DEFAULT 45")
    except Exception:
        import logging; logging.exception('knights v88 migr')
    _ready['ok'] = True

async def settle(conn):  # DODV46
    try:
        await conn.execute("UPDATE knight_contracts c SET status='ended' WHERE c.status='active' AND EXISTS (SELECT 1 FROM join_requests jr WHERE jr.player_id=c.knight_player_id AND jr.status='approved' AND jr.decided_at > c.started_at)")
        await conn.execute("UPDATE knight_offers o SET status='cancelled' WHERE o.status='pending' AND EXISTS (SELECT 1 FROM join_requests jr WHERE jr.player_id=o.knight_player_id AND jr.status='approved' AND jr.decided_at > o.created_at)")
        await conn.execute("CREATE TABLE IF NOT EXISTS knight_migr(k TEXT PRIMARY KEY)")
        if await conn.fetchval("INSERT INTO knight_migr(k) VALUES('v46_cole') ON CONFLICT DO NOTHING RETURNING 1"):
            ids = [r['pid'] for r in await conn.fetch("SELECT owner_player_id AS pid FROM character_profiles WHERE owner_player_id IS NOT NULL AND house=$1 AND (character_name ILIKE '%Criston Cole%' OR character_name LIKE '%کریستن کول%')", KNIGHT_HOUSE)]
            for pid in ids:
                await conn.execute("UPDATE knight_contracts SET status='ended' WHERE knight_player_id=$1 AND status='active'", pid)
                await conn.execute("UPDATE knight_offers SET status='cancelled' WHERE knight_player_id=$1 AND status='pending'", pid)
                await conn.execute("INSERT INTO knight_profiles(player_id, available) VALUES($1, TRUE) ON CONFLICT (player_id) DO UPDATE SET available=TRUE", pid)
    except Exception:
        import logging; logging.exception('knights v46 cleanup')
    rows = await conn.fetch("UPDATE knight_contracts SET status='ended' WHERE status='active' AND ends_at <= NOW() RETURNING knight_player_id, weeks")
    for r in rows:
        await conn.execute("UPDATE knight_profiles SET honor = honor + $2, available = TRUE WHERE player_id=$1", r['knight_player_id'], 10 * int(r['weeks']))
    return len(rows)

async def house_buffs(conn, house_id):
    await ensure(conn); await settle(conn)
    rows = await conn.fetch("""SELECT kp.spec_level, kp.honor, cp.character_name,
                                      (SELECT array_agg(ki.item_key) FROM knight_items ki WHERE ki.player_id=c.knight_player_id AND ki.equipped) AS items
                               FROM knight_contracts c JOIN knight_profiles kp ON kp.player_id=c.knight_player_id
                               LEFT JOIN character_profiles cp ON cp.owner_player_id=c.knight_player_id AND cp.house='شوالیه‌ها'
                               WHERE c.status='active' AND c.ends_at > NOW() AND c.house_id=$1""", int(house_id))
    tot = {}
    for r in rows:
        merge(tot, sig_buffs(r['character_name'], r['spec_level'], r['honor'])); merge(tot, item_buffs(r['items']))
    return cap(tot)

def _sum(a, b):
    t = dict(a); merge(t, b); return t

def fa_buffs(b):
    return [{'key': k, 'label': BUFF_FA.get(k, k), 'v': round(v * 100, 1)} for k, v in b.items()]

def add_routes(app, M):
    ok = web.json_response
    err = M.json_error

    async def auth(request):
        p = await M.get_authenticated_player(request)
        if not p or not p.get('is_active'): return None
        return p

    async def knight_char(conn, pid):
        return await conn.fetchrow("SELECT id, character_name, gender FROM character_profiles WHERE owner_player_id=$1 AND house=$2 LIMIT 1", pid, KNIGHT_HOUSE)

    async def kprofile(conn, pid):
        await conn.execute("INSERT INTO knight_profiles(player_id, available) VALUES($1, FALSE) ON CONFLICT DO NOTHING", pid)
        return await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1", pid)

    def pub(kp, name, items=None):
        if items is None: items = kp['items'] if 'items' in kp.keys() else []
        h = int(kp['honor']); r = rank_idx(h); sg = signature(name)
        nxt = RANKS[r + 1][0] if r + 1 < len(RANKS) else None
        return {'player_id': int(kp['player_id']), 'name': name, 'epithet': sg['epithet'], 'icon': sg['icon'], 'level': int(kp['spec_level']), 'honor': h,
                'rank': r, 'rank_name': RANKS[r][1], 'next_honor': nxt, 'ask': int(kp['ask_coins']), 'available': bool(kp['available']), 'blurb': kp['blurb'] or '',
                'buffs': fa_buffs(_sum(sig_buffs(name, kp['spec_level'], h), item_buffs(items))), 'items': list(items or []), 'base_buffs': fa_buffs(sg['buffs'])}

    async def me(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            kc = await knight_char(conn, p['id'])
            out = {'ok': True, 'ranks': [{'honor': a, 'name': b} for a, b in RANKS], 'max_per_house': MAX_PER_HOUSE, 'max_level': MAX_LEVEL}
            if kc:
                kp = await kprofile(conn, p['id'])
                its = [r['item_key'] for r in await conn.fetch("SELECT item_key FROM knight_items WHERE player_id=$1 AND equipped", p['id'])]
                d = pub(kp, kc['character_name'], its); d['coins'] = int(kp['coins']); d['upgrade_cost'] = 300 * (int(kp['spec_level']) + 1) if kp['spec_level'] < MAX_LEVEL else None
                c = await conn.fetchrow("""SELECT c.id, c.weeks, c.wage, c.ends_at, h.name AS house FROM knight_contracts c JOIN houses h ON h.id=c.house_id
                                           WHERE c.status='active' AND c.knight_player_id=$1 AND c.ends_at > NOW() LIMIT 1""", p['id'])
                offs = await conn.fetch("""SELECT o.id, o.weeks, o.wage, o.created_at, h.name AS house, pl.username AS lord FROM knight_offers o
                    JOIN houses h ON h.id=o.house_id LEFT JOIN players pl ON pl.id=o.lord_player_id
                    WHERE o.knight_player_id=$1 AND o.status='pending' AND o.created_at > NOW() - INTERVAL '3 days' ORDER BY o.id DESC""", p['id'])
                d['offers'] = [{'id': int(o['id']), 'house': o['house'], 'lord': o['lord'], 'weeks': int(o['weeks']), 'wage': int(o['wage']), 'created_at': o['created_at'].isoformat()} for o in offs]
                d['contract'] = {'id': int(c['id']), 'house': c['house'], 'weeks': int(c['weeks']), 'wage': int(c['wage']), 'ends_at': c['ends_at'].isoformat()} if c else None
                out.update({'kind': 'knight', 'knight': d})
                return ok(out)
            out['kind'] = 'lord' if p.get('house_id') else 'none'
            if p.get('house_id'):
                rows = await conn.fetch("""SELECT c.id, c.weeks, c.wage, c.ends_at, kp.*, cp.character_name,
                    (SELECT array_agg(ki.item_key) FROM knight_items ki WHERE ki.player_id=c.knight_player_id AND ki.equipped) AS items FROM knight_contracts c
                    JOIN knight_profiles kp ON kp.player_id=c.knight_player_id
                    LEFT JOIN character_profiles cp ON cp.owner_player_id=c.knight_player_id AND cp.house=$2
                    WHERE c.status='active' AND c.ends_at > NOW() AND c.house_id=$1 ORDER BY c.ends_at""", int(p['house_id']), KNIGHT_HOUSE)
                cs = []
                for r in rows:
                    d = pub(r, r['character_name'] or 'شوالیه'); d['contract_id'] = int(r['id']); d['weeks'] = int(r['weeks']); d['wage'] = int(r['wage']); d['ends_at'] = r['ends_at'].isoformat(); cs.append(d)
                sent = [{'id': int(o['id']), 'knight_player_id': int(o['knight_player_id']), 'knight': o['character_name'] or 'شوالیه', 'weeks': int(o['weeks']), 'wage': int(o['wage']), 'created_at': o['created_at'].isoformat()} for o in await conn.fetch("""SELECT o.id, o.knight_player_id, o.weeks, o.wage, o.created_at, cp.character_name FROM knight_offers o
                    LEFT JOIN character_profiles cp ON cp.owner_player_id=o.knight_player_id AND cp.house=$2
                    WHERE o.house_id=$1 AND o.status='pending' AND o.created_at > NOW() - INTERVAL '3 days' ORDER BY o.id DESC""", int(p['house_id']), KNIGHT_HOUSE)]
                tot = {}
                for d in cs: merge(tot, {b['key']: b['v'] / 100 for b in d['buffs']})
                out.update({'house': {'name': p.get('house_name'), 'contracts': cs, 'slots_left': max(0, MAX_PER_HOUSE - len(cs)), 'buffs': fa_buffs(cap(tot)), 'sent': sent}})
        return ok(out)

    async def board(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            rows = await conn.fetch("""SELECT kp.*, cp.character_name FROM knight_profiles kp
                JOIN character_profiles cp ON cp.owner_player_id=kp.player_id AND cp.house=$1
                WHERE kp.available
                  AND NOT EXISTS (SELECT 1 FROM knight_contracts c WHERE c.knight_player_id=kp.player_id AND c.status='active' AND c.ends_at > NOW())
                ORDER BY kp.honor DESC LIMIT 60""", KNIGHT_HOUSE)
            hall = await conn.fetch("""SELECT kp.*, cp.character_name FROM knight_profiles kp
                JOIN character_profiles cp ON cp.owner_player_id=kp.player_id AND cp.house=$1 ORDER BY kp.honor DESC LIMIT 10""", KNIGHT_HOUSE)
        return ok({'ok': True, 'knights': [pub(r, r['character_name']) for r in rows], 'hall': [pub(r, r['character_name']) for r in hall]})

    async def setprofile(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: d = await request.json()
        except Exception: return err('invalid_request', 400)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            kp = await kprofile(conn, p['id'])
            try: ask = int(d.get('ask_coins', kp['ask_coins']))
            except Exception: return err('invalid_request', 400)
            ask = max(10, min(1000, ask)); blurb = str(d.get('blurb', kp['blurb'] or ''))[:160]
            av = bool(d.get('available', kp['available']))
            busy = await conn.fetchval("SELECT 1 FROM knight_contracts WHERE knight_player_id=$1 AND status='active' AND ends_at > NOW()", p['id'])
            await conn.execute("UPDATE knight_profiles SET ask_coins=$2, blurb=$3, available=$4 WHERE player_id=$1", p['id'], ask, blurb, (av and not busy))
        return ok({'ok': True})

    async def upgrade(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            async with conn.transaction():
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", p['id'])
                if not kp: return err('not_a_knight', 403)
                if kp['spec_level'] >= MAX_LEVEL: return err('max_level', 409)
                cost = 300 * (int(kp['spec_level']) + 1)
                if int(kp['coins']) < cost: return err('not_enough_coins', 409)
                await conn.execute("UPDATE knight_profiles SET coins=coins-$2, spec_level=spec_level+1 WHERE player_id=$1", p['id'], cost)
        return ok({'ok': True})

    async def debit(conn, house_id, amount):
        r = await conn.fetchrow("SELECT game_state, resources FROM houses WHERE id=$1 FOR UPDATE", int(house_id))
        if not r: return 'house_not_found'
        st = M._json_object(r['game_state']); stored = M._json_object(r['resources'])
        res = M._canonical_house_resources(stored, st.get('resources'))
        have = max(0, int(res.get('coins', 0) or 0))
        if have < amount: return 'not_enough_coins'
        res['coins'] = have - amount
        st['resources'] = res; stored['coins'] = res['coins']
        await conn.execute("UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
                           json.dumps(st, ensure_ascii=False), json.dumps(stored, ensure_ascii=False), int(house_id))
        return None

    async def hire(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        if not p.get('house_id'): return err('house_not_assigned', 409)
        try:
            d = await request.json(); kid = int(d.get('knight_player_id')); weeks = _yrs_to_weeks(d)
        except Exception: return err('invalid_request', 400)
        if weeks < 1 or weeks > 8: return err('invalid_weeks', 400)
        tgt = None
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            if await knight_char(conn, p['id']): return err('knights_cannot_hire', 403)
            async with conn.transaction():
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", kid)
                if not kp or not kp['available']: return err('knight_unavailable', 409)
                if await conn.fetchval("SELECT 1 FROM knight_contracts WHERE knight_player_id=$1 AND status='active' AND ends_at > NOW()", kid):
                    return err('knight_busy', 409)
                n = await conn.fetchval("SELECT COUNT(*) FROM knight_contracts WHERE house_id=$1 AND status='active' AND ends_at > NOW()", int(p['house_id']))
                if int(n) >= MAX_PER_HOUSE: return err('house_full', 409)
                if await conn.fetchval("SELECT 1 FROM knight_offers WHERE house_id=$1 AND knight_player_id=$2 AND status='pending' AND created_at > NOW() - INTERVAL '3 days'", int(p['house_id']), kid):
                    return err('already_offered', 409)
                wage = int(kp['ask_coins']) * weeks * 7
                await conn.execute("INSERT INTO knight_offers(house_id, lord_player_id, knight_player_id, weeks, wage) VALUES($1,$2,$3,$4,$5)", int(p['house_id']), p['id'], kid, weeks, wage)
                tgt = await conn.fetchval("SELECT telegram_id FROM players WHERE id=$1", kid)
        try:
            bot = getattr(M, 'bot', None)
            if bot and tgt: await bot.send_message(int(tgt), '📨 خاندان %s برایت پیشنهاد قرارداد %d ساله (زمان بازی) با دستمزد %d سکه فرستاد. وارد بخش «شوالیه‌ها» شو و تصمیم بگیر (تا ۳ روز اعتبار دارد).' % (p.get('house_name') or '', weeks * 7, wage))
        except Exception as ex: log.info('notify: %r', ex)
        return ok({'ok': True})

    async def offer_respond(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try:
            d = await request.json(); oid = int(d.get('offer_id')); acc = bool(d.get('accept'))
        except Exception: return err('invalid_request', 400)
        lord_tg = None; hname = ''; msg = None
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            async with conn.transaction():
                o = await conn.fetchrow("SELECT * FROM knight_offers WHERE id=$1 AND knight_player_id=$2 AND status='pending' AND created_at > NOW() - INTERVAL '3 days' FOR UPDATE", oid, p['id'])
                if not o: return err('offer_not_found', 404)
                hname = await conn.fetchval("SELECT name FROM houses WHERE id=$1", int(o['house_id'])) or ''
                lord_tg = await conn.fetchval("SELECT telegram_id FROM players WHERE id=$1", int(o['lord_player_id']))
                if not acc:
                    await conn.execute("UPDATE knight_offers SET status='declined' WHERE id=$1", oid)
                    msg = '🛡️ شوالیه پیشنهاد قرارداد تو را رد کرد.'
                else:
                    kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", p['id'])
                    if not kp: kp = await kprofile(conn, p['id'])
                    if await conn.fetchval("SELECT 1 FROM knight_contracts WHERE knight_player_id=$1 AND status='active' AND ends_at > NOW()", p['id']): return err('knight_busy', 409)
                    n = await conn.fetchval("SELECT COUNT(*) FROM knight_contracts WHERE house_id=$1 AND status='active' AND ends_at > NOW()", int(o['house_id']))
                    if int(n) >= MAX_PER_HOUSE: return err('house_full', 409)
                    e = await debit(conn, int(o['house_id']), int(o['wage']))
                    if e: return err('lord_cannot_pay' if e == 'not_enough_coins' else e, 409)
                    await conn.execute("UPDATE knight_profiles SET coins=coins+$2, available=FALSE WHERE player_id=$1", p['id'], int(o['wage']))
                    await conn.execute("INSERT INTO knight_contracts(house_id, lord_player_id, knight_player_id, weeks, wage, ends_at) VALUES($1,$2,$3,$4,$5, NOW() + make_interval(days => $6))",
                                       int(o['house_id']), int(o['lord_player_id']), p['id'], int(o['weeks']), int(o['wage']), 7 * int(o['weeks']))
                    await conn.execute("UPDATE knight_offers SET status='accepted' WHERE id=$1", oid)
                    await conn.execute("UPDATE knight_offers SET status='cancelled' WHERE knight_player_id=$1 AND status='pending' AND id<>$2", p['id'], oid)
                    msg = '🛡️ شوالیه پیشنهاد تو را پذیرفت! قرارداد %d ساله (زمان بازی) بسته شد و دستمزد از خزانه‌ی %s پرداخت شد.' % (7 * int(o['weeks']), hname)
        try:
            bot = getattr(M, 'bot', None)
            if bot and lord_tg and msg: await bot.send_message(int(lord_tg), msg)
        except Exception as ex: log.info('notify: %r', ex)
        return ok({'ok': True})

    async def offer_cancel(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: oid = int((await request.json()).get('offer_id'))
        except Exception: return err('invalid_request', 400)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            await conn.execute("UPDATE knight_offers SET status='cancelled' WHERE id=$1 AND status='pending' AND house_id=$2", oid, int(p.get('house_id') or 0))
        return ok({'ok': True})

    async def end(request, by):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: cid = int((await request.json()).get('contract_id'))
        except Exception: return err('invalid_request', 400)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            c = await conn.fetchrow("SELECT * FROM knight_contracts WHERE id=$1 AND status='active'", cid)
            if not c: return err('contract_not_found', 404)
            if by == 'lord' and int(c['house_id']) != int(p.get('house_id') or 0): return err('forbidden', 403)
            if by == 'knight' and int(c['knight_player_id']) != int(p['id']): return err('forbidden', 403)
            await conn.execute("UPDATE knight_contracts SET status=$2 WHERE id=$1", cid, 'dismissed' if by == 'lord' else 'left')
            if by == 'knight': await conn.execute("UPDATE knight_profiles SET honor=GREATEST(0, honor-10), available=TRUE WHERE player_id=$1", c['knight_player_id'])
            else: await conn.execute("UPDATE knight_profiles SET available=TRUE WHERE player_id=$1", c['knight_player_id'])
        return ok({'ok': True})

    async def tehran_day(conn):
        return await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")

    async def missions_list(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            kp = await kprofile(conn, p['id']); day = await tehran_day(conn)
            pw = await conn.fetchval("SELECT COUNT(*) FROM knight_items WHERE player_id=$1 AND equipped", p['id'])
            done = {r['mission_key']: r for r in await conn.fetch("SELECT * FROM knight_missions_done WHERE player_id=$1 AND day=$2", p['id'], day)}
        out = []
        for m in todays(day):
            h, c, _b = REWARD[m['diff']]; d = done.get(m['key'])
            out.append({'key': m['key'], 'title': m['title'], 'desc': m['desc'], 'diff': DIFF_FA[m['diff']], 'diff_key': m['diff'], 'honor': h, 'coins': c,
                        'chance': int(round(100 * chance(m['diff'], kp['spec_level'], kp['honor'], pw))),
                        'done': bool(d), 'success': (bool(d['success']) if d else None), 'text': ((m['win'] if d['success'] else m['lose']) if d else None)})
        return ok({'ok': True, 'missions': out})

    async def mission_go(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: key = str((await request.json()).get('key'))
        except Exception: return err('invalid_request', 400)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            day = await tehran_day(conn)
            m = next((x for x in todays(day) if x['key'] == key), None)
            if not m: return err('mission_not_today', 404)
            async with conn.transaction():
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", p['id'])
                if not kp: kp = await kprofile(conn, p['id'])
                if await conn.fetchval("SELECT 1 FROM knight_missions_done WHERE player_id=$1 AND day=$2 AND mission_key=$3", p['id'], day, key):
                    return err('already_done', 409)
                h, c, _b = REWARD[m['diff']]
                pw = await conn.fetchval("SELECT COUNT(*) FROM knight_items WHERE player_id=$1 AND equipped", p['id'])
                win = _rnd.random() < chance(m['diff'], kp['spec_level'], kp['honor'], pw)
                serving = await conn.fetchval("SELECT 1 FROM knight_contracts WHERE knight_player_id=$1 AND status='active' AND ends_at > NOW()", p['id'])
                gh = h if win else 0
                gc = (int(c * (1.2 if serving else 1.0)) if win else 20)
                await conn.execute("INSERT INTO knight_missions_done(player_id, day, mission_key, success, honor, coins) VALUES($1,$2,$3,$4,$5,$6)", p['id'], day, key, win, gh, gc)
                await conn.execute("UPDATE knight_profiles SET honor=honor+$2, coins=coins+$3 WHERE player_id=$1", p['id'], gh, gc)
        return ok({'ok': True, 'success': win, 'text': m['win'] if win else m['lose'], 'honor': gh, 'coins': gc})

    async def renew(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try:
            d = await request.json(); cid = int(d.get('contract_id')); weeks = _yrs_to_weeks(d)
        except Exception: return err('invalid_request', 400)
        if weeks < 1 or weeks > 8: return err('invalid_weeks', 400)
        tgt = None
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            async with conn.transaction():
                c = await conn.fetchrow("SELECT * FROM knight_contracts WHERE id=$1 AND status='active' AND ends_at > NOW() FOR UPDATE", cid)
                if not c: return err('contract_not_found', 404)
                if int(c['house_id']) != int(p.get('house_id') or 0): return err('forbidden', 403)
                if int(c['weeks']) + weeks > 16: return err('contract_too_long', 409)
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", c['knight_player_id'])
                cost = int(round(int(kp['ask_coins']) * weeks * 7 * 0.9))
                e = await debit(conn, p['house_id'], cost)
                if e: return err(e, 409)
                await conn.execute("UPDATE knight_profiles SET coins=coins+$2, honor=honor+$3 WHERE player_id=$1", c['knight_player_id'], cost, 5 * weeks)
                await conn.execute("UPDATE knight_contracts SET weeks=weeks+$2, wage=wage+$3, ends_at=ends_at + make_interval(days => $4) WHERE id=$1", cid, weeks, cost, 7 * weeks)
                tgt = await conn.fetchval("SELECT telegram_id FROM players WHERE id=$1", c['knight_player_id'])
        try:
            bot = getattr(M, 'bot', None)
            if bot and tgt: await bot.send_message(int(tgt), '🔁 خاندان %s قرارداد تو را %d سال بازی تمدید کرد (+%d افتخار وفاداری).' % (p.get('house_name') or '', weeks * 7, 5 * weeks))
        except Exception as ex: log.info('notify: %r', ex)
        return ok({'ok': True, 'cost': cost})

    async def dismiss(request): return await end(request, 'lord')
    async def leave(request): return await end(request, 'knight')

    async def shop_list(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            kp = await kprofile(conn, p['id'])
            own = {r['item_key']: bool(r['equipped']) for r in await conn.fetch("SELECT item_key, equipped FROM knight_items WHERE player_id=$1", p['id'])}
        out = []
        for k, it in ITEMS.items():
            out.append({'key': k, 'name': it['name'], 'slot': it['slot'], 'slot_fa': SLOT_FA[it['slot']], 'price': it['price'], 'img': '/assets/kshop-%s-v1.webp' % k,
                        'buffs': fa_buffs(it['buffs']), 'owned': k in own, 'equipped': bool(own.get(k))})
        return ok({'ok': True, 'coins': int(kp['coins']), 'items': out})

    async def shop_buy(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: key = str((await request.json()).get('key'))
        except Exception: return err('invalid_request', 400)
        it = ITEMS.get(key)
        if not it: return err('bad_item', 404)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            async with conn.transaction():
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", p['id'])
                if not kp: kp = await kprofile(conn, p['id'])
                if await conn.fetchval("SELECT 1 FROM knight_items WHERE player_id=$1 AND item_key=$2", p['id'], key): return err('already_owned', 409)
                if int(kp['coins']) < it['price']: return err('not_enough_coins', 409)
                await conn.execute("UPDATE knight_profiles SET coins=coins-$2 WHERE player_id=$1", p['id'], it['price'])
                same = [k for k, v in ITEMS.items() if v['slot'] == it['slot']]
                await conn.execute("UPDATE knight_items SET equipped=FALSE WHERE player_id=$1 AND item_key = ANY($2::text[])", p['id'], same)
                await conn.execute("INSERT INTO knight_items(player_id, item_key, equipped) VALUES($1,$2,TRUE)", p['id'], key)
        return ok({'ok': True})

    async def shop_equip(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try:
            d = await request.json(); key = str(d.get('key')); on = bool(d.get('on'))
        except Exception: return err('invalid_request', 400)
        it = ITEMS.get(key)
        if not it: return err('bad_item', 404)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            async with conn.transaction():
                if not await conn.fetchval("SELECT 1 FROM knight_items WHERE player_id=$1 AND item_key=$2", p['id'], key): return err('not_owned', 409)
                if on:
                    same = [k for k, v in ITEMS.items() if v['slot'] == it['slot']]
                    await conn.execute("UPDATE knight_items SET equipped=FALSE WHERE player_id=$1 AND item_key = ANY($2::text[])", p['id'], same)
                await conn.execute("UPDATE knight_items SET equipped=$3 WHERE player_id=$1 AND item_key=$2", p['id'], key, on)
        return ok({'ok': True})

    app.router.add_get('/api/knights/me', me)
    app.router.add_get('/api/knights/shop', shop_list)
    app.router.add_post('/api/knights/buy', shop_buy)
    app.router.add_post('/api/knights/equip', shop_equip)
    app.router.add_get('/api/knights/board', board)
    app.router.add_post('/api/knights/profile', setprofile)
    app.router.add_post('/api/knights/upgrade', upgrade)
    app.router.add_post('/api/knights/hire', hire)
    app.router.add_post('/api/knights/offer/respond', offer_respond)
    app.router.add_post('/api/knights/offer/cancel', offer_cancel)
    app.router.add_post('/api/knights/dismiss', dismiss)
    app.router.add_post('/api/knights/leave', leave)
    app.router.add_get('/api/knights/missions', missions_list)
    app.router.add_post('/api/knights/mission', mission_go)
    app.router.add_post('/api/knights/renew', renew)
