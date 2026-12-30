# -*- coding: utf-8 -*-
# DODV117: میدان تیراندازی؛ جایزه = تجربهٔ سربازان کماندار خاندان (به‌جای منابع)
import math, random, secrets, json, datetime
import drill as _dr
from aiohttp import web

N = 8
LIMIT_MS = 7000
MIN_MS = 150
WEIGHTS = [1, 1, 2, 1, 1, 1, 1, 2]   # تیرهای طلایی دو برابر؛ حداکثر امتیاز ۱۰۰
MAXS = 100
RANGES = {
    'easy': {'title': 'برد نزدیک', 'ring': 0.06, 'w': (0.7, 1.2), 'ay': 0.25, 'sway': 0.0, 'kinds': ['sin'], 'decoy': False,
             'reward': {'coins': 28, 'wood': 18}},
    'mid': {'title': 'برد میانه', 'ring': 0.05, 'w': (1.1, 1.7), 'ay': 0.40, 'sway': 0.05, 'kinds': ['sin', 'tri'], 'decoy': False,
            'reward': {'coins': 55, 'wood': 28, 'iron': 7}},
    'hard': {'title': 'برد دور', 'ring': 0.045, 'w': (1.5, 2.4), 'ay': 0.55, 'sway': 0.10, 'kinds': ['sin', 'tri', 'jump'], 'decoy': True,
             'reward': {'coins': 95, 'wood': 36, 'iron': 13}},
    'master': {'title': 'برد استادان', 'ring': 0.04, 'w': (1.8, 2.8), 'ay': 0.60, 'sway': 0.13, 'kinds': ['tri', 'jump', 'jump', 'sin'], 'decoy': True,
               'reward': {'coins': 140, 'wood': 45, 'iron': 22}, 'unlock': 'hard'},
}
MEDALS = [(0.85, 'gold', 1.5), (0.65, 'silver', 1.0), (0.45, 'bronze', 0.5)]
RANKS = [(0, 'تازه‌کار'), (60, 'تیرانداز'), (160, 'کماندار ماهر'), (320, 'چشم عقاب'), (560, 'استاد کمان'), (900, 'کماندار سلطنتی')]
XP_BASE = {'gold': 40, 'silver': 25, 'bronze': 12, None: 4}
XP_DAY_CAP = 120
HX = {'gold': 60, 'silver': 40, 'bronze': 20}                    # تجربهٔ سربازان کماندار خاندان
RMUL = {'easy': 0.6, 'mid': 1.0, 'hard': 1.4, 'master': 1.8}
# سقف جایزهٔ منابع برای هر خاندان (همهٔ اعضا روی هم) تا بازی راهی برای ماین کردن نشود
DAY_CAP = {'coins': 400, 'wood': 220, 'iron': 70}
WEEK_CAP = {'coins': 1800, 'wood': 1000, 'iron': 300}


def tri(x):
    return (2.0 / math.pi) * math.asin(math.sin(x))


def smooth(u):
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def gen_params(rng, key):
    c = RANGES[key]
    out = []
    for i in range(N):
        kind = rng.choice(c['kinds'])
        p = {'k': kind, 'ax': round(rng.uniform(0.55, 0.8), 3), 'wx': round(rng.uniform(*c['w']), 3), 'px': round(rng.uniform(0, 6.28), 3),
             'ay': round(c['ay'] * rng.uniform(0.6, 1.0), 3), 'wy': round(rng.uniform(*c['w']) * 0.8, 3), 'py': round(rng.uniform(0, 6.28), 3),
             'cx': round(rng.uniform(-0.35, 0.35), 3), 'cy': round(rng.uniform(-0.2, 0.2), 3),
             'sa': c['sway'], 'sf': round(rng.uniform(1.2, 2.0), 3), 'sp': round(rng.uniform(0, 6.28), 3)}
        if kind == 'jump':
            p['seg'] = round(rng.uniform(0.7, 1.1) if key != 'master' else rng.uniform(0.55, 0.85), 3)
            p['pts'] = [[round(rng.uniform(-0.75, 0.75), 3), round(rng.uniform(-0.5, 0.5), 3)] for _ in range(8)]
        if c['decoy']:
            p['dec'] = {'ax': round(rng.uniform(0.5, 0.8), 3), 'wx': round(rng.uniform(*c['w']) * 0.9, 3), 'px': round(rng.uniform(0, 6.28), 3),
                        'ay': round(c['ay'] * rng.uniform(0.5, 1.0), 3), 'wy': round(rng.uniform(*c['w']) * 0.7, 3), 'py': round(rng.uniform(0, 6.28), 3)}
        out.append(p)
    return out


def target_at(p, t):
    k = p.get('k', 'sin')
    if k == 'tri':
        return p['ax'] * tri(p['wx'] * t + p['px']), p['ay'] * tri(p['wy'] * t + p['py'])
    if k == 'jump':
        s = t / p['seg']; i = int(math.floor(s)); f = s - i
        pts = p['pts']; a = pts[i % len(pts)]; b = pts[(i + 1) % len(pts)]
        u = smooth((f - 0.65) / 0.35)
        return a[0] * (1 - u) + b[0] * u, a[1] * (1 - u) + b[1] * u
    return p['ax'] * math.sin(p['wx'] * t + p['px']), p['ay'] * math.sin(p['wy'] * t + p['py'])


def cross_at(p, t):
    return p['cx'] + p['sa'] * math.sin(p['sf'] * t + p['sp']), p['cy'] + 0.7 * p['sa'] * math.cos(p['sf'] * t + p['sp'])


def points(p, d_ms, ring):
    if d_ms >= LIMIT_MS: return 0
    t = d_ms / 1000.0
    tx, ty = target_at(p, t); cx, cy = cross_at(p, t)
    return max(0, 10 - int(math.hypot(tx - cx, ty - cy) / ring))


def medal_of(score):
    r = score / float(MAXS)
    for th, name, mul in MEDALS:
        if r >= th: return name, mul
    return None, 0


def rank_of(xp):
    idx = 0
    for i, (th, _) in enumerate(RANKS):
        if xp >= th: idx = i
    return idx


def rank_info(xp):
    i = rank_of(xp)
    nxt = RANKS[i + 1][0] if i + 1 < len(RANKS) else None
    return {'xp': xp, 'idx': i, 'title': RANKS[i][1], 'from': RANKS[i][0], 'next': nxt, 'perk': round(0.03 * i * 100)}


def streak_of(days, today):
    ds = sorted(set(days), reverse=True)
    cur = today - datetime.timedelta(days=1); n = 0
    for d in ds:
        if d >= today: continue
        if d == cur: n += 1; cur -= datetime.timedelta(days=1)
        else: break
    return n


def apply_caps(want, used_day, used_week):
    got = {}; capped = False
    for r, a in want.items():
        room = min(DAY_CAP.get(r, 0) - used_day.get(r, 0), WEEK_CAP.get(r, 0) - used_week.get(r, 0))
        v = max(0, min(a, room))
        if v < a: capped = True
        if v > 0: got[r] = v
    return got, capped


def _sum(rows):
    t = {}
    for r in rows:
        v = r['reward']
        if isinstance(v, str): v = json.loads(v)
        for k, a in (v or {}).items(): t[k] = t.get(k, 0) + int(a)
    return t


def add_routes(app, M):
    ok = web.json_response; err = M.json_error
    DDL = ["""CREATE TABLE IF NOT EXISTS archery2_run(player_id BIGINT NOT NULL, day DATE NOT NULL, rng TEXT NOT NULL, house_id BIGINT,
             params JSONB NOT NULL, ring REAL NOT NULL, started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), done BOOLEAN NOT NULL DEFAULT FALSE,
             score INT NOT NULL DEFAULT 0, medal TEXT, reward JSONB, xp INT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day, rng))""",
           "CREATE TABLE IF NOT EXISTS archery2_prof(player_id BIGINT PRIMARY KEY, xp INT NOT NULL DEFAULT 0)"]
    pr_last = {}

    async def ctx(request, conn):
        p, e = await M._khan_player(request)
        if e: return None, None, e
        for q in DDL: await conn.execute(q)
        day = await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")
        return p, day, None

    async def xp_of(conn, pid):
        return int(await conn.fetchval("SELECT xp FROM archery2_prof WHERE player_id=$1", pid) or 0)

    async def caps_used(conn, hid, day):
        d = _sum(await conn.fetch("SELECT reward FROM archery2_run WHERE house_id=$1 AND day=$2 AND done AND reward IS NOT NULL", hid, day))
        w = _sum(await conn.fetch("SELECT reward FROM archery2_run WHERE house_id=$1 AND day>=$2::date-6 AND day<=$2 AND done AND reward IS NOT NULL", hid, day))
        return d, w

    async def streak(conn, pid, day):
        rows = await conn.fetch("SELECT DISTINCT day FROM archery2_run WHERE player_id=$1 AND done AND day>=$2::date-12", pid, day)
        return streak_of([r['day'] for r in rows], day)

    async def state(request):
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            rows = await conn.fetch("SELECT rng, done, score, medal, reward, xp FROM archery2_run WHERE player_id=$1 AND day=$2", p['id'], day)
            xp = await xp_of(conn, p['id'])
            sk = await streak(conn, p['id'], day)
            cats = await _dr.cats_state(conn, p['house_id'], day)
            board = await conn.fetch("SELECT player_id, SUM(score) AS s, COUNT(*) AS c FROM archery2_run WHERE done AND day>=$1::date-6 GROUP BY player_id ORDER BY s DESC LIMIT 10", day)
            mine = await conn.fetchrow("SELECT COALESCE(SUM(score),0) AS s FROM archery2_run WHERE done AND player_id=$1 AND day>=$2::date-6", p['id'], day)
            names = {}
            try:
                ids = [int(b['player_id']) for b in board]
                for r in await conn.fetch("SELECT id, username FROM players WHERE id = ANY($1::bigint[])", ids): names[int(r['id'])] = r['username']
            except Exception:
                pass
        got = {r['rng']: r for r in rows}
        out = []
        for k, c in RANGES.items():
            r = got.get(k)
            rw = r['reward'] if r else None
            if isinstance(rw, str): rw = json.loads(rw)
            lock = False
            if c.get('unlock'):
                u = got.get(c['unlock'])
                lock = not (u and u['done'] and u['medal'])
            out.append({'key': k, 'title': c['title'], 'reward': {'xp': int(round(HX['gold'] * RMUL[k]))}, 'started': bool(r), 'done': bool(r and r['done']),
                        'score': r['score'] if r else 0, 'medal': r['medal'] if r else None, 'got': rw, 'locked': lock,
                        'unlock': RANGES[c['unlock']]['title'] if c.get('unlock') else None})
        xpd = sum(int(r['xp']) for r in rows if r['done'])
        return ok({'ok': True, 'ranges': out, 'max': MAXS, 'weights': WEIGHTS, 'rank': rank_info(xp), 'streak': sk,
                   'house': [c for c in cats if c['key'] == 'archer'][0],
                   'xp_today': [xpd, XP_DAY_CAP],
                   'board': [{'name': names.get(int(b['player_id'])) or 'تیرانداز', 'score': int(b['s']), 'runs': int(b['c']), 'me': int(b['player_id']) == p['id']} for b in board],
                   'my_week': int(mine['s'])})

    async def start(request):
        try:
            data = await request.json()
            key = str(data.get('range') or ''); practice = bool(data.get('practice'))
        except Exception:
            return err('invalid_request')
        if key not in RANGES: return err('invalid_range')
        c = RANGES[key]
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            xp = await xp_of(conn, p['id'])
            ring = round(c['ring'] * (1 + 0.03 * rank_of(xp)), 4)
            params = gen_params(random.Random(secrets.randbits(64)), key)
            if practice:
                import time
                now = time.time()
                if now - pr_last.get(p['id'], 0) < 1.0: return err('too_fast', 429)
                pr_last[p['id']] = now
                return ok({'ok': True, 'practice': True, 'range': key, 'title': c['title'], 'ring': ring, 'params': params, 'limit': LIMIT_MS, 'min': MIN_MS, 'n': N, 'weights': WEIGHTS})
            if c.get('unlock'):
                u = await conn.fetchrow("SELECT done, medal FROM archery2_run WHERE player_id=$1 AND day=$2 AND rng=$3", p['id'], day, c['unlock'])
                if not (u and u['done'] and u['medal']): return err('locked', 409)
            got = await conn.fetchval("INSERT INTO archery2_run(player_id, day, rng, house_id, params, ring) VALUES($1,$2,$3,$4,$5::jsonb,$6) ON CONFLICT DO NOTHING RETURNING 1",
                                      p['id'], day, key, p['house_id'], json.dumps(params), ring)
            if not got: return err('already_started', 409)
        return ok({'ok': True, 'range': key, 'title': c['title'], 'ring': ring, 'params': params, 'limit': LIMIT_MS, 'min': MIN_MS, 'n': N, 'weights': WEIGHTS})

    async def finish(request):
        try:
            data = await request.json()
            key = str(data.get('range') or '')
            shots = [int(x) for x in data.get('shots') or []]
        except Exception:
            return err('invalid_request')
        if key not in RANGES or len(shots) != N or any(s < MIN_MS or s > LIMIT_MS for s in shots): return err('invalid_shots')
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            async with conn.transaction():
                row = await conn.fetchrow("SELECT params, ring, done, EXTRACT(EPOCH FROM (NOW()-started_at)) AS el FROM archery2_run WHERE player_id=$1 AND day=$2 AND rng=$3 FOR UPDATE", p['id'], day, key)
                if not row: return err('not_started', 409)
                if row['done']: return err('already_done', 409)
                el = float(row['el'])
                # مجموع زمان تیرها نمی‌تواند از زمان واقعی سپری‌شده بیشتر باشد؛ و بازی بیش از ۱۰ دقیقه اعتبار ندارد
                if sum(shots) / 1000.0 > el + 3 or el > 600:
                    await conn.execute("UPDATE archery2_run SET done=TRUE, score=0, reward='{}'::jsonb WHERE player_id=$1 AND day=$2 AND rng=$3", p['id'], day, key)
                    return err('invalid_time', 409)
                params = row['params']
                if isinstance(params, str): params = json.loads(params)
                ring = float(row['ring'])
                pts = [points(params[i], shots[i], ring) for i in range(N)]
                wpts = [pts[i] * WEIGHTS[i] for i in range(N)]
                score = sum(wpts)
                medal, mul = medal_of(score)
                sk = await streak(conn, p['id'], day)
                smul = 1 + min(0.5, 0.1 * sk)
                hx = int(round(HX[medal] * RMUL[key] * smul)) if medal else 0
                hres = await _dr.add_xp(conn, p['house_id'], 'archer', hx, day) if hx else None
                rw = {'xp': hres['granted']} if hres else {}
                capped = bool(hres and hres['capped']); want = {'xp': hx}
                xp0 = await xp_of(conn, p['id'])
                used = int(await conn.fetchval("SELECT COALESCE(SUM(xp),0) FROM archery2_run WHERE player_id=$1 AND day=$2 AND done", p['id'], day) or 0)
                gain = max(0, min(XP_DAY_CAP - used, XP_BASE[medal] + score // 10))
                await conn.execute("INSERT INTO archery2_prof(player_id, xp) VALUES($1,$2) ON CONFLICT (player_id) DO UPDATE SET xp=archery2_prof.xp+$2", p['id'], gain)
                await conn.execute("UPDATE archery2_run SET done=TRUE, score=$4, medal=$5, reward=$6::jsonb, xp=$7 WHERE player_id=$1 AND day=$2 AND rng=$3",
                                   p['id'], day, key, score, medal, json.dumps(rw), gain)
        r0 = rank_info(xp0); r1 = rank_info(xp0 + gain)
        return ok({'ok': True, 'points': pts, 'weighted': wpts, 'weights': WEIGHTS, 'score': score, 'max': MAXS, 'medal': medal, 'reward': rw, 'want': want,
                   'capped': capped, 'house': hres, 'streak': sk, 'streak_mul': smul, 'xp': gain, 'rank': r1, 'rank_up': r1['idx'] > r0['idx']})

    app.router.add_get('/api/archery/state', state)
    app.router.add_post('/api/archery/start', start)
    app.router.add_post('/api/archery/finish', finish)
