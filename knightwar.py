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
         mult=(1.7, 1.56), honor=4, coins=160,
         enemy=_row('footman', 7.5, 8, 1.5, 14.5) + _row('spear', 5.5, 5, 3, 13) + _row('archer', 2.5, 5, 2.5, 13.5)),
    dict(key='war3', diff='hard', title='سواران سیاه‌دل', desc='سواره‌نظام سنگین در جناح‌ها؛ با نیزه‌دارها آماده‌شان باش.',
         mult=(1.9, 1.75), honor=7, coins=300,
         enemy=_row('cavalry', 7.0, 6, 1.5, 14.5) + _row('footman', 5.0, 6, 3, 13) + _row('archer', 2.0, 6, 2, 14)),
    dict(key='war4', diff='brutal', title='لشکر سنگ‌سیاه', desc='لشکر کامل یک سردار جنگی با نگهبانان زره‌پوش؛ سخت‌ترین نبرد دشت.',
         mult=(1.08, 1.08), honor=11, coins=520,
         enemy=_row('brute', 8.0, 5, 2.5, 13.5) + _row('footman', 6.5, 7, 1.5, 14.5) + _row('spear', 5.0, 4, 4, 12)
               + _row('archer', 2.5, 6, 2, 14) + _row('cavalry', 4.0, 3, 2, 14) + _row('hero', 3.2, 1)),
]
MKEY = {m['key']: m for m in MISSIONS}
STAR_MULT = {1: 1.0, 2: 1.25, 3: 1.5}


class Un:
    __slots__ = ('id', 's', 't', 'x', 'y', 'hp', 'mx', 'atk', 'cd', 'tg', 'st', 'p', 'ch')


def simulate(player_units, enemy_units, hero_mult, mult, stances, seed):
    """player_units/enemy_units: [(type,x,y)]. stances: {type:'attack'|'hold'}."""
    rnd = random.Random(seed)
    units = []
    def mk(s, t, x, y, hm, am, hold):
        p = U[t]; u = Un(); u.id = len(units); u.s = s; u.t = t; u.x = float(x); u.y = float(y)
        u.mx = u.hp = p['hp'] * hm; u.atk = p['atk'] * am; u.cd = rnd.random() * 0.6; u.tg = None; u.st = 'hold' if hold else 'attack'
        u.p = p; u.ch = False; units.append(u); return u
    for t, x, y in player_units:
        hm = hero_mult if t == 'hero' else 1.0
        mk(0, t, x, y, hm, hm if t == 'hero' else 1.0, stances.get(t) == 'hold')
    for t, x, y in enemy_units:
        mk(1, t, x, y, mult[0], mult[1], t == 'archer')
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
                    if u.t == 'cavalry' and f.t == 'archer' and d < pd: pd = d; pref = f
                    elif u.t == 'spear' and f.t == 'cavalry' and d < pd: pd = d; pref = f
                tg = pref if (pref is not None and pd < 14 * 14) else best
                u.tg = tg
            if tg is None: continue
            dx = tg.x - u.x; dy = tg.y - u.y; d = math.hypot(dx, dy) or 1e-6
            p = u.p; rng = p['rng']
            u.cd -= DT
            if d <= rng:
                if u.cd <= 0:
                    dmg = u.atk * rnd.uniform(0.85, 1.15)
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


def validate(form, stances):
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
        if cnt[t] > ARMY[t]: return None
        out.append((t, x + 0.5, y + 0.5))
    if not out: return None
    st = {}
    if isinstance(stances, dict):
        for k, v in stances.items():
            if k in ARMY and v in ('attack', 'hold'): st[k] = v
    return out, st


def add_routes(app, M):
    import knights as K
    ok = web.json_response; err = M.json_error
    last = {}
    DDL = """CREATE TABLE IF NOT EXISTS knight_war_done(player_id BIGINT NOT NULL, day DATE NOT NULL, mission_key TEXT NOT NULL,
             stars INT NOT NULL, honor INT NOT NULL DEFAULT 0, coins BIGINT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day, mission_key))"""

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

    async def state(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            kp, day, k = await ctx(conn, p['id'])
            if not k: return err('not_a_knight', 403)
            done = {r['mission_key']: r for r in await conn.fetch("SELECT * FROM knight_war_done WHERE player_id=$1 AND day=$2", p['id'], day)}
        ms = []
        for m in MISSIONS:
            d = done.get(m['key'])
            ms.append({'key': m['key'], 'diff': m['diff'], 'title': m['title'], 'desc': m['desc'], 'honor': m['honor'], 'coins': m['coins'],
                       'enemy': [{'t': t, 'x': round(x, 2), 'y': round(y, 2)} for t, x, y in m['enemy']],
                       'done': bool(d), 'stars': int(d['stars']) if d else 0})
        return ok({'ok': True, 'w': W, 'h': H, 'deploy_y0': DEPLOY_Y0, 'army': ARMY, 'hero_mult': hero_mult(kp),
                   'units': {k2: {'name': v['name'], 'icon': v['icon'], 'hp': v['hp'], 'atk': v['atk'], 'rng': v['rng'], 'spd': v['spd']} for k2, v in U.items()},
                   'missions': ms})

    async def battle(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: d = await request.json()
        except Exception: return err('invalid_request', 400)
        m = MKEY.get(str(d.get('mission')))
        v = validate(d.get('formation'), d.get('stances'))
        if not m or not v: return err('invalid_request', 400)
        now = time.time()
        if now - last.get(p['id'], 0) < 3: return err('too_fast', 429)
        last[p['id']] = now
        pu, st = v
        async with request.app['db'].acquire() as conn:
            kp, day, k = await ctx(conn, p['id'])
            if not k: return err('not_a_knight', 403)
            hm = hero_mult(kp)
        seed = random.SystemRandom().randrange(1 << 30)
        loop = asyncio.get_event_loop()
        res, surv, tot, meta, frames, events = await loop.run_in_executor(None, simulate, pu, m['enemy'], hm, m['mult'], st, seed)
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
