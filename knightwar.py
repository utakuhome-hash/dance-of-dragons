# -*- coding: utf-8 -*-
# DODV110: نبرد میدانی شوالیه‌ها؛ شبیه‌سازی سمت سرور (غیرقابل‌تقلب) + پاداش روزانه.
import asyncio, math, random, logging, time
from aiohttp import web
log = logging.getLogger("knightwar")
W, H = 16, 28
DEPLOY_Y0 = 19  # سطرهای 19..27 برای چینش بازیکن
DT = 0.25
MAX_T = 120.0
ARMY = {'footman': 10, 'spear': 6, 'archer': 8, 'cavalry': 4, 'hero': 1}
U = {
    'footman': dict(name='شمشیرزن', icon='⚔️', hp=100, atk=11, rng=1.2, spd=2.2, cd=1.0),
    'spear':   dict(name='نیزه‌دار', icon='🔱', hp=90, atk=9, rng=1.9, spd=2.1, cd=1.1, vs_cav=2.3),
    'archer':  dict(name='کماندار', icon='🏹', hp=45, atk=8, rng=8.5, spd=2.0, cd=1.3, ranged=True),
    'cavalry': dict(name='سوارکار', icon='🐎', hp=130, atk=15, rng=1.3, spd=4.5, cd=1.0, charge=1.9),
    'hero':    dict(name='شوالیه', icon='👑', hp=320, atk=24, rng=1.3, spd=2.6, cd=0.9),
    'brute':   dict(name='نگهبان سنگین‌زره', icon='🛡️', hp=190, atk=14, rng=1.2, spd=1.7, cd=1.2, arrow_res=0.55),
}
def _row(t, y, n, x0=1.0, x1=15.0):
    if n == 1: return [(t, (x0 + x1) / 2, y)]
    return [(t, x0 + (x1 - x0) * i / (n - 1), y) for i in range(n)]
MISSIONS = [
    dict(key='war1', diff='easy', title='راهزنان جادهٔ شاهی', desc='گروهی راهزن کاروان‌ها را غارت می‌کنند؛ پراکنده و کم‌انضباط‌اند.',
         mult=(0.8, 0.8), honor=2, coins=80,
         enemy=_row('footman', 6.5, 8, 2, 14) + _row('archer', 3.5, 3, 4, 12)),
    dict(key='war2', diff='medium', title='سپاه مرزی', desc='سپاه منظم یک لرد یاغی؛ پیاده، نیزه‌دار و کمانداران پشت صف.',
         mult=(1.9, 1.7), honor=4, coins=160,
         enemy=_row('footman', 7.5, 8, 1.5, 14.5) + _row('spear', 5.5, 5, 3, 13) + _row('archer', 2.5, 5, 2.5, 13.5)),
    dict(key='war3', diff='hard', title='سواران سیاه‌دل', desc='سواره‌نظام سنگین در جناح‌ها؛ با نیزه‌دارها آماده‌شان باش.',
         mult=(2.15, 2.0), honor=7, coins=300,
         enemy=_row('cavalry', 7.0, 6, 1.5, 14.5) + _row('footman', 5.0, 6, 3, 13) + _row('archer', 2.0, 6, 2, 14)),
    dict(key='war4', diff='brutal', title='لشکر سنگ‌سیاه', desc='لشکر کامل یک سردار جنگی با نگهبانان زره‌پوش؛ سخت‌ترین نبرد دشت.',
         mult=(1.3, 1.25), honor=11, coins=520,
         enemy=_row('brute', 8.0, 5, 2.5, 13.5) + _row('footman', 6.5, 7, 1.5, 14.5) + _row('spear', 5.0, 4, 4, 12)
               + _row('archer', 2.5, 6, 2, 14) + _row('cavalry', 4.0, 3, 2, 14) + _row('hero', 3.2, 1)),
]
TERRAIN = {
    'war1': [],
    'war2': [dict(k='forest', x0=0, y0=10, x1=5.5, y1=16), dict(k='hill', x0=10.5, y0=12, x1=16, y1=17)],
    'war3': [dict(k='hill', x0=5, y0=20, x1=11, y1=24), dict(k='forest', x0=0, y0=9, x1=4.5, y1=14)],
    'war4': [dict(k='hill', x0=1.5, y0=21, x1=6.5, y1=26), dict(k='hill', x0=9.5, y0=21, x1=14.5, y1=26), dict(k='forest', x0=6, y0=11, x1=10, y1=16)],
}
for _m in MISSIONS: _m['terrain'] = TERRAIN[_m['key']]
MKEY = {m['key']: m for m in MISSIONS}
# گزینه‌های فرمان برای هر نوع سرباز
ORDERS = {
    'footman': ['attack', 'hold', 'fa'],
    'spear':   ['attack', 'hold'],
    'archer':  ['attack', 'hold', 'fc', 'fa'],
    'cavalry': ['attack', 'hold', 'flank'],
    'hero':    ['attack', 'hold', 'fa'],
}
ORDER_FA = {'attack': '⚔️ تهاجم', 'hold': '🛡️ پایداری', 'fa': '🎯 کماندارها', 'fc': '🎯 سواران', 'flank': '↪️ جناح‌زنی'}
# ارتقاهای سپاه (کلید: عنوان، توضیح، هزینهٔ هر سطح)
UPG = {
    'drill': dict(name='تمرین شمشیر', desc='+۶٪ قدرت حمله‌ی همه‌ی سربازان در هر سطح', costs=[400, 700, 1100, 1600, 2200]),
    'armor': dict(name='زره و سپر', desc='+۶٪ جان همه‌ی سربازان در هر سطح', costs=[400, 700, 1100, 1600, 2200]),
    'levy':  dict(name='سربازگیری', desc='در هر سطح: +۲ شمشیرزن، +۱ نیزه‌دار، +۱ کماندار', costs=[500, 900, 1400, 2000]),
    'stable': dict(name='اسطبل', desc='در هر سطح: +۱ سوارکار', costs=[600, 1000, 1600, 2400]),
}
STAR_MULT = {1: 1.0, 2: 1.25, 3: 1.5}


class Un:
    __slots__ = ('id', 's', 't', 'x', 'y', 'hp', 'mx', 'atk', 'cd', 'tg', 'st', 'p', 'ch', 'pf', 'fd')


def simulate(player_units, enemy_units, hero_mult, mult, stances, seed, zones=(), buffs=(1.0, 1.0)):
    """player_units/enemy_units: [(type,x,y)]. stances: {type:'attack'|'hold'}."""
    rnd = random.Random(seed)
    units = []
    def mk(s, t, x, y, hm, am, order):
        p = U[t]; u = Un(); u.id = len(units); u.s = s; u.t = t; u.x = float(x); u.y = float(y)
        u.mx = u.hp = p['hp'] * hm; u.atk = p['atk'] * am; u.cd = rnd.random() * 0.6; u.tg = None
        u.st = 'hold' if order == 'hold' else 'flank' if order == 'flank' else 'attack'
        u.pf = 'archer' if (order == 'fa' or (t == 'cavalry' and order in ('attack', 'flank'))) else 'cavalry' if (order == 'fc' or (t == 'spear' and order == 'attack')) else None
        u.fd = False
        u.p = p; u.ch = False; units.append(u); return u
    for t, x, y in player_units:
        hm = hero_mult if t == 'hero' else 1.0
        mk(0, t, x, y, hm * buffs[1], hm * buffs[0], stances.get(t, 'attack'))
    for t, x, y in enemy_units:
        mk(1, t, x, y, mult[0], mult[1], 'hold' if t == 'archer' else 'attack')
    def zone(x, y):
        for z in zones:
            if z['x0'] <= x <= z['x1'] and z['y0'] <= y <= z['y1']: return z['k']
        return None
    meta = [[u.id, u.s, u.t, round(u.x, 2), round(u.y, 2), int(u.mx)] for u in units]
    frames = []; events = []
    alive = list(units); step = 0; t = 0.0
    def snap(ev):
        frames.append([[int(u.x * 20), int(u.y * 20), max(0, int(u.hp))] for u in units]); events.append(ev)
    snap([])
    result = None; pend = []
    while t < MAX_T:
        t += DT; step += 1
        ev = []
        side = ([u for u in alive if u.s == 0], [u for u in alive if u.s == 1])
        if not side[0]: result = 'lose'; break
        if not side[1]: result = 'win'; break
        for u in alive:
            if u.hp <= 0: continue
            foes = side[1 - u.s]
            tg = u.tg
            if tg is None or tg.hp <= 0 or step % 3 == u.id % 3:
                best = None; bd = 1e9; pref = None; pd = 1e9
                for f in foes:
                    if f.hp <= 0: continue
                    d = (f.x - u.x) ** 2 + (f.y - u.y) ** 2
                    if d < bd: bd = d; best = f
                    if u.pf and f.t == u.pf and d < pd: pd = d; pref = f
                tg = pref if (pref is not None and pd < 14 * 14) else best
                u.tg = tg
            if tg is None: continue
            dx = tg.x - u.x; dy = tg.y - u.y; d = math.hypot(dx, dy) or 1e-6
            p = u.p; rng = p['rng']
            zu = zone(u.x, u.y) if zones else None
            if zu == 'hill' and p.get('ranged'): rng += 1.5
            u.cd -= DT
            if d <= rng:
                if u.cd <= 0:
                    dmg = u.atk * rnd.uniform(0.85, 1.15)
                    if zu == 'hill': dmg *= 1.2
                    if zones and p.get('ranged') and zone(tg.x, tg.y) == 'forest': dmg *= 0.75
                    if p.get('vs_cav') and tg.t == 'cavalry': dmg *= p['vs_cav']
                    if p.get('charge') and not u.ch: dmg *= p['charge']; u.ch = True
                    if p.get('ranged') and tg.p.get('arrow_res'): dmg *= tg.p['arrow_res']
                    tg.hp -= dmg; u.cd = p['cd'] * rnd.uniform(0.95, 1.1)
                    ev.append([1 if p.get('ranged') else 0, u.id, tg.id, int(dmg), 1 if (p.get('charge') and dmg > u.atk * 1.5) else 0])
                    if tg.hp <= 0: ev.append([2, tg.id])
                continue
            if u.st == 'hold' and d > rng + 4.5:
                continue
            sp = p['spd'] * DT
            if zones and zu == 'forest': sp *= 0.6
            if u.st == 'flank' and not u.fd:
                ey = sum(f.y for f in foes) / max(1, len(foes))
                ex = (W - 0.8) if u.x > W / 2 else 0.8
                if u.y <= ey + 2.5: u.fd = True
                else:
                    gx = ex; gy = u.y - 3.0 if abs(u.x - ex) > 1.2 else ey
                    ddx = gx - u.x; ddy = gy - u.y; dd = math.hypot(ddx, ddy) or 1e-6
                    u.x += ddx / dd * sp; u.y += ddy / dd * sp
                    continue
            move = min(sp, d - rng * 0.9) if d > rng * 0.9 else 0
            if move > 0:
                u.x += dx / d * move; u.y += dy / d * move
        alive = [u for u in alive if u.hp > 0]
        # جداسازی (جلوگیری از انباشته شدن)
        n = len(alive)
        for i in range(n):
            a = alive[i]
            for j in range(i + 1, n):
                b = alive[j]
                ddx = b.x - a.x
                if ddx > 0.75 or ddx < -0.75: continue
                ddy = b.y - a.y
                if ddy > 0.75 or ddy < -0.75: continue
                dd = math.hypot(ddx, ddy) or 0.01
                if dd < 0.75:
                    push = (0.75 - dd) / 2 / dd
                    a.x -= ddx * push; a.y -= ddy * push; b.x += ddx * push; b.y += ddy * push
        for u in alive:
            if u.x < 0.3: u.x = 0.3
            elif u.x > W - 0.3: u.x = W - 0.3
            if u.y < 0.3: u.y = 0.3
            elif u.y > H - 0.3: u.y = H - 0.3
        pend.extend(ev)
        if step % 2 == 0:
            snap(pend); pend = []
    if result is None:
        result = 'lose'
    snap(pend)
    pl = [u for u in units if u.s == 0]
    surv = sum(1 for u in pl if u.hp > 0)
    return result, surv, len(pl), meta, frames, events


def validate(form, stances, army=None):
    army = army or ARMY
    if not isinstance(form, list) or len(form) > 40: return None
    cnt = {}; cells = set(); out = []
    for f in form:
        if not isinstance(f, dict): return None
        t = f.get('t')
        try: x = int(f.get('x')); y = int(f.get('y'))
        except Exception: return None
        if t not in ARMY: return None
        if not (0 <= x < W and DEPLOY_Y0 <= y < H): return None
        if (x, y) in cells: return None
        cells.add((x, y)); cnt[t] = cnt.get(t, 0) + 1
        if cnt[t] > army[t]: return None
        out.append((t, x + 0.5, y + 0.5))
    if not out: return None
    st = {}
    if isinstance(stances, dict):
        for k, v in stances.items():
            if k in ARMY and v in ORDERS.get(k, ()): st[k] = v
    return out, st


def add_routes(app, M):
    import knights as K
    ok = web.json_response; err = M.json_error
    last = {}
    DDL = """CREATE TABLE IF NOT EXISTS knight_war_done(player_id BIGINT NOT NULL, day DATE NOT NULL, mission_key TEXT NOT NULL,
             stars INT NOT NULL, honor INT NOT NULL DEFAULT 0, coins BIGINT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day, mission_key))"""
    DDL2 = """CREATE TABLE IF NOT EXISTS knight_war_up(player_id BIGINT NOT NULL, upg TEXT NOT NULL, lv INT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, upg))"""

    async def auth(request):
        p = await M.get_authenticated_player(request)
        if not p or not p.get('is_active'): return None
        return p

    async def ctx(conn, pid):
        await K.ensure(conn); await conn.execute(DDL)
        if not await conn.fetchrow("SELECT 1 FROM character_profiles WHERE owner_player_id=$1 AND house=$2 LIMIT 1", pid, K.KNIGHT_HOUSE):
            return None, None, None
        await conn.execute("INSERT INTO knight_profiles(player_id, available) VALUES($1, FALSE) ON CONFLICT DO NOTHING", pid)
        kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1", pid)
        day = await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")
        return kp, day, True

    def hero_mult(kp):
        return round(1.0 + 0.08 * K.rank_idx(kp['honor']) + 0.05 * int(kp['spec_level'] or 0), 3)

    async def levels(conn, pid):
        await conn.execute(DDL2)
        return {r['upg']: int(r['lv']) for r in await conn.fetch("SELECT upg, lv FROM knight_war_up WHERE player_id=$1", pid)}

    def army_of(lv):
        a = dict(ARMY)
        a['footman'] += 2 * lv.get('levy', 0); a['spear'] += lv.get('levy', 0); a['archer'] += lv.get('levy', 0); a['cavalry'] += lv.get('stable', 0)
        return a

    def buffs_of(lv):
        return (1.0 + 0.06 * lv.get('drill', 0), 1.0 + 0.06 * lv.get('armor', 0))

    async def state(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            kp, day, k = await ctx(conn, p['id'])
            if not k: return err('not_a_knight', 403)
            done = {r['mission_key']: r for r in await conn.fetch("SELECT * FROM knight_war_done WHERE player_id=$1 AND day=$2", p['id'], day)}
            lv = await levels(conn, p['id'])
        ms = []
        for m in MISSIONS:
            d = done.get(m['key'])
            ms.append({'key': m['key'], 'diff': m['diff'], 'title': m['title'], 'desc': m['desc'], 'honor': m['honor'], 'coins': m['coins'],
                       'enemy': [{'t': t, 'x': round(x, 2), 'y': round(y, 2)} for t, x, y in m['enemy']], 'terrain': m['terrain'],
                       'done': bool(d), 'stars': int(d['stars']) if d else 0})
        ups = [{'key': k2, 'name': v['name'], 'desc': v['desc'], 'lv': lv.get(k2, 0), 'max': len(v['costs']),
                'cost': v['costs'][lv.get(k2, 0)] if lv.get(k2, 0) < len(v['costs']) else None} for k2, v in UPG.items()]
        return ok({'ok': True, 'w': W, 'h': H, 'deploy_y0': DEPLOY_Y0, 'army': army_of(lv), 'hero_mult': hero_mult(kp),
                   'coins': int(kp['coins']), 'upgrades': ups,
                   'orders': {t2: [{'k': o, 'n': ORDER_FA[o]} for o in L] for t2, L in ORDERS.items()},
                   'units': {k2: {'name': v['name'], 'icon': v['icon'], 'hp': v['hp'], 'atk': v['atk'], 'rng': v['rng'], 'spd': v['spd']} for k2, v in U.items()},
                   'missions': ms})

    async def upgrade(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: key = str((await request.json()).get('key'))
        except Exception: return err('invalid_request', 400)
        if key not in UPG: return err('invalid_request', 400)
        async with request.app['db'].acquire() as conn:
            kp, day, k = await ctx(conn, p['id'])
            if not k: return err('not_a_knight', 403)
            async with conn.transaction():
                lv = await levels(conn, p['id'])
                cur = lv.get(key, 0); costs = UPG[key]['costs']
                if cur >= len(costs): return err('max_level', 409)
                kp = await conn.fetchrow("SELECT coins FROM knight_profiles WHERE player_id=$1 FOR UPDATE", p['id'])
                if int(kp['coins']) < costs[cur]: return err('not_enough_coins', 409)
                await conn.execute("UPDATE knight_profiles SET coins=coins-$2 WHERE player_id=$1", p['id'], costs[cur])
                await conn.execute("INSERT INTO knight_war_up(player_id, upg, lv) VALUES($1,$2,$3) ON CONFLICT (player_id, upg) DO UPDATE SET lv=EXCLUDED.lv", p['id'], key, cur + 1)
        return ok({'ok': True, 'level': cur + 1, 'coins': int(kp['coins']) - costs[cur]})

    async def battle(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: d = await request.json()
        except Exception: return err('invalid_request', 400)
        m = MKEY.get(str(d.get('mission')))
        if not m: return err('invalid_request', 400)
        now = time.time()
        if now - last.get(p['id'], 0) < 3: return err('too_fast', 429)
        async with request.app['db'].acquire() as conn:
            kp, day, k = await ctx(conn, p['id'])
            if not k: return err('not_a_knight', 403)
            hm = hero_mult(kp); lv = await levels(conn, p['id'])
        v = validate(d.get('formation'), d.get('stances'), army_of(lv))
        if not v: return err('invalid_request', 400)
        last[p['id']] = now
        pu, st = v
        seed = random.SystemRandom().randrange(1 << 30)
        loop = asyncio.get_event_loop()
        res, surv, tot, meta, frames, events = await loop.run_in_executor(None, simulate, pu, m['enemy'], hm, m['mult'], st, seed, m['terrain'], buffs_of(lv))
        win = res == 'win'
        frac = surv / max(1, tot)
        stars = (3 if frac >= 0.8 else 2 if frac >= 0.5 else 1) if win else 0
        reward = None
        if win:
            async with request.app['db'].acquire() as conn:
                async with conn.transaction():
                    kp2, day, k = await ctx(conn, p['id'])
                    if not await conn.fetchval("SELECT 1 FROM knight_war_done WHERE player_id=$1 AND day=$2 AND mission_key=$3", p['id'], day, m['key']):
                        gh = int(round(m['honor'] * STAR_MULT[stars])); gc = int(round(m['coins'] * STAR_MULT[stars]))
                        await conn.execute("INSERT INTO knight_war_done(player_id, day, mission_key, stars, honor, coins) VALUES($1,$2,$3,$4,$5,$6)", p['id'], day, m['key'], stars, gh, gc)
                        await conn.execute("UPDATE knight_profiles SET honor=honor+$2, coins=coins+$3 WHERE player_id=$1", p['id'], gh, gc)
                        reward = {'honor': gh, 'coins': gc}
        return ok({'ok': True, 'win': win, 'stars': stars, 'survivors': surv, 'total': tot, 'reward': reward,
                   'replay': {'units': meta, 'frames': frames, 'events': events, 'dt': DT * 2}})

    app.router.add_get('/api/knightwar/state', state)
    app.router.add_post('/api/knightwar/battle', battle)
    app.router.add_post('/api/knightwar/upgrade', upgrade)
