# -*- coding: utf-8 -*-
# DODV117: تجربهٔ سربازان خاندان؛ بازی‌های تمرین، تجربه می‌دهند و تجربه روی نبرد و سرعت آموزش اثر دارد
import json
from aiohttp import web

CATS = {'infantry': 'پیاده', 'archer': 'کماندار', 'cavalry': 'سواره', 'siege': 'محاصره'}
ICON = {'infantry': '🛡️', 'archer': '🏹', 'cavalry': '🐎', 'siege': '☄️'}
LEVELS = [0, 120, 300, 550, 880, 1300, 1800, 2400, 3100, 3900, 4800]   # سطح ۱۰ = ۴۸۰۰ تجربه؛ با سقف ۱۵۰ در روز حداقل ۳۲ روز بازی کامل
DAY_CAP = 150          # سقف تجربهٔ روزانهٔ هر نوع سرباز برای کل خاندان (همهٔ اعضا روی هم)
ATK_PER_LEVEL = 0.012  # بونوس حمله و دفاع به‌ازای هر سطح (وزن‌دار با سهم آن نوع در سپاه)
SIEGE_ATK_PER_LEVEL = 0.005
TRAIN_PER_LEVEL = 0.003
_ready = False


def level_of(xp):
    lv = 0
    for i, th in enumerate(LEVELS):
        if xp >= th: lv = i
    return lv


def info(cat, xp, used=0):
    lv = level_of(xp)
    nxt = LEVELS[lv + 1] if lv + 1 < len(LEVELS) else None
    return {'key': cat, 'title': CATS[cat], 'icon': ICON[cat], 'xp': xp, 'level': lv, 'from': LEVELS[lv], 'next': nxt,
            'today': [used, DAY_CAP]}


async def ensure(conn):
    global _ready
    if _ready: return
    await conn.execute("CREATE TABLE IF NOT EXISTS house_soldier_xp(house_id BIGINT NOT NULL, cat TEXT NOT NULL, xp INT NOT NULL DEFAULT 0, PRIMARY KEY(house_id, cat))")
    await conn.execute("CREATE TABLE IF NOT EXISTS house_soldier_xp_day(house_id BIGINT NOT NULL, day DATE NOT NULL, cat TEXT NOT NULL, xp INT NOT NULL DEFAULT 0, PRIMARY KEY(house_id, day, cat))")
    _ready = True


async def add_xp(conn, house_id, cat, amount, day):
    """افزودن تجربه به نوع سرباز خاندان با سقف روزانه. خروجی: dict اطلاعات پرداخت."""
    await ensure(conn)
    amount = max(0, int(amount))
    used = int(await conn.fetchval("SELECT xp FROM house_soldier_xp_day WHERE house_id=$1 AND day=$2 AND cat=$3", house_id, day, cat) or 0)
    before = int(await conn.fetchval("SELECT xp FROM house_soldier_xp WHERE house_id=$1 AND cat=$2", house_id, cat) or 0)
    granted = max(0, min(amount, DAY_CAP - used))
    if granted:
        await conn.execute("INSERT INTO house_soldier_xp_day(house_id,day,cat,xp) VALUES($1,$2,$3,$4) ON CONFLICT (house_id,day,cat) DO UPDATE SET xp=house_soldier_xp_day.xp+$4", house_id, day, cat, granted)
        await conn.execute("INSERT INTO house_soldier_xp(house_id,cat,xp) VALUES($1,$2,$3) ON CONFLICT (house_id,cat) DO UPDATE SET xp=house_soldier_xp.xp+$3", house_id, cat, granted)
    after = before + granted
    return {'cat': cat, 'want': amount, 'granted': granted, 'capped': granted < amount, 'xp': after,
            'level': level_of(after), 'level_up': level_of(after) > level_of(before), 'today': [used + granted, DAY_CAP]}


async def levels(conn, house_id):
    await ensure(conn)
    rows = await conn.fetch("SELECT cat, xp FROM house_soldier_xp WHERE house_id=$1", house_id)
    return {r['cat']: int(r['xp']) for r in rows}


async def cats_state(conn, house_id, day):
    await ensure(conn)
    xs = await levels(conn, house_id)
    used = {r['cat']: int(r['xp']) for r in await conn.fetch("SELECT cat, xp FROM house_soldier_xp_day WHERE house_id=$1 AND day=$2", house_id, day)}
    return [info(c, xs.get(c, 0), used.get(c, 0)) for c in CATS]


def buffs_from(xs, shares):
    lv = {c: level_of(xs.get(c, 0)) for c in CATS}
    atk = sum(shares.get(c, 0.0) * lv[c] * ATK_PER_LEVEL for c in ('infantry', 'archer', 'cavalry'))
    atk_s = lv['siege'] * SIEGE_ATK_PER_LEVEL
    return {'army_defense': round(atk, 4), 'army_attack': round(atk + atk_s, 4), 'training_speed': round(sum(lv.values()) * TRAIN_PER_LEVEL, 4)}


async def soldier_buffs(conn, house_id):
    """بونوس‌های ناشی از تجربهٔ سربازان؛ به بافِ کل خاندان (قهرمان‌ها و ...) اضافه می‌شود."""
    xs = await levels(conn, house_id)
    if not any(xs.values()): return {}
    snap = await conn.fetchval("SELECT snapshot FROM house_army_snapshots WHERE house_id=$1", house_id)
    if isinstance(snap, str):
        try: snap = json.loads(snap)
        except Exception: snap = None
    cnt = {'infantry': 0, 'archer': 0, 'cavalry': 0}
    for t in ((snap or {}).get('troops') or []):
        c = str(t.get('category') or '')
        if c in cnt: cnt[c] += max(0, int(t.get('count') or 0))
    tot = sum(cnt.values())
    shares = {c: (n / tot if tot else 1.0 / 3) for c, n in cnt.items()}
    return buffs_from(xs, shares)


def add_routes(app, M):
    async def state(request):
        p, e = await M._khan_player(request)
        if e: return e
        async with request.app['db'].acquire() as conn:
            day = await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")
            cats = await cats_state(conn, p['house_id'], day)
            b = await soldier_buffs(conn, p['house_id'])
        return web.json_response({'ok': True, 'cats': cats, 'levels': LEVELS, 'buffs': b, 'cap': DAY_CAP})
    app.router.add_get('/api/drill/state', state)
