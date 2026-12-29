# -*- coding: utf-8 -*-
# DODV115: میدان تیراندازی؛ بازی مهارتی روزانهٔ پادگان (سه برد، هشت تیر، جایزه از منابع خاندان)
import math, random, secrets, json
from aiohttp import web

N = 8
LIMIT_MS = 7000
MIN_MS = 150
RANGES = {
    'easy': {'title': 'برد نزدیک', 'ring': 0.065, 'w': (0.7, 1.2), 'ay': 0.25, 'sway': 0.0,
             'reward': {'coins': 30, 'wood': 20}},
    'mid': {'title': 'برد میانه', 'ring': 0.055, 'w': (1.1, 1.8), 'ay': 0.40, 'sway': 0.05,
            'reward': {'coins': 60, 'wood': 30, 'iron': 8}},
    'hard': {'title': 'برد دور', 'ring': 0.05, 'w': (1.6, 2.6), 'ay': 0.55, 'sway': 0.10,
             'reward': {'coins': 110, 'wood': 40, 'iron': 15}},
}
MEDALS = [(0.85, 'gold', 1.5), (0.65, 'silver', 1.0), (0.45, 'bronze', 0.5)]


def gen_params(rng, key):
    c = RANGES[key]
    out = []
    for _ in range(N):
        out.append({
            'ax': round(rng.uniform(0.55, 0.8), 3), 'wx': round(rng.uniform(*c['w']), 3), 'px': round(rng.uniform(0, 6.28), 3),
            'ay': round(c['ay'] * rng.uniform(0.6, 1.0), 3), 'wy': round(rng.uniform(*c['w']) * 0.8, 3), 'py': round(rng.uniform(0, 6.28), 3),
            'cx': round(rng.uniform(-0.35, 0.35), 3), 'cy': round(rng.uniform(-0.2, 0.2), 3),
            'sa': c['sway'], 'sf': round(rng.uniform(1.2, 2.0), 3), 'sp': round(rng.uniform(0, 6.28), 3)})
    return out


def target_at(p, t):
    return p['ax'] * math.sin(p['wx'] * t + p['px']), p['ay'] * math.sin(p['wy'] * t + p['py'])


def cross_at(p, t):
    return p['cx'] + p['sa'] * math.sin(p['sf'] * t + p['sp']), p['cy'] + 0.7 * p['sa'] * math.cos(p['sf'] * t + p['sp'])


def points(p, d_ms, ring):
    if d_ms >= LIMIT_MS: return 0
    t = d_ms / 1000.0
    tx, ty = target_at(p, t); cx, cy = cross_at(p, t)
    return max(0, 10 - int(math.hypot(tx - cx, ty - cy) / ring))


def medal_of(score):
    r = score / (10.0 * N)
    for th, name, mul in MEDALS:
        if r >= th: return name, mul
    return None, 0


def add_routes(app, M):
    ok = web.json_response; err = M.json_error
    DDL = """CREATE TABLE IF NOT EXISTS archery_run(player_id BIGINT NOT NULL, day DATE NOT NULL, rng TEXT NOT NULL,
             params JSONB NOT NULL, started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), done BOOLEAN NOT NULL DEFAULT FALSE,
             score INT NOT NULL DEFAULT 0, medal TEXT, reward JSONB, PRIMARY KEY(player_id, day, rng))"""

    async def ctx(request, conn):
        p, e = await M._khan_player(request)
        if e: return None, None, e
        await conn.execute(DDL)
        day = await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")
        return p, day, None

    def reward_for(key, mul):
        return {r: int(round(a * mul)) for r, a in RANGES[key]['reward'].items() if int(round(a * mul)) > 0}

    async def state(request):
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            rows = await conn.fetch("SELECT rng, done, score, medal, reward FROM archery_run WHERE player_id=$1 AND day=$2", p['id'], day)
        got = {r['rng']: r for r in rows}
        out = []
        for k, c in RANGES.items():
            r = got.get(k)
            rw = r['reward'] if r else None
            if isinstance(rw, str): rw = json.loads(rw)
            out.append({'key': k, 'title': c['title'], 'reward': c['reward'], 'started': bool(r), 'done': bool(r and r['done']),
                        'score': r['score'] if r else 0, 'medal': r['medal'] if r else None, 'got': rw})
        return ok({'ok': True, 'ranges': out, 'arrows': N, 'max': 10 * N})

    async def start(request):
        try:
            key = str((await request.json()).get('range') or '')
        except Exception:
            return err('invalid_request')
        if key not in RANGES: return err('invalid_range')
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            params = gen_params(random.Random(secrets.randbits(64)), key)
            got = await conn.fetchval("INSERT INTO archery_run(player_id, day, rng, params) VALUES($1,$2,$3,$4::jsonb) ON CONFLICT DO NOTHING RETURNING 1",
                                      p['id'], day, key, json.dumps(params))
            if not got: return err('already_started', 409)
        c = RANGES[key]
        return ok({'ok': True, 'range': key, 'title': c['title'], 'ring': c['ring'], 'params': params, 'limit': LIMIT_MS, 'min': MIN_MS, 'n': N})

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
                row = await conn.fetchrow("SELECT params, done, EXTRACT(EPOCH FROM (NOW()-started_at)) AS el FROM archery_run WHERE player_id=$1 AND day=$2 AND rng=$3 FOR UPDATE", p['id'], day, key)
                if not row: return err('not_started', 409)
                if row['done']: return err('already_done', 409)
                el = float(row['el'])
                if sum(shots) / 1000.0 > el + 3 or el > 600:
                    await conn.execute("UPDATE archery_run SET done=TRUE, score=0 WHERE player_id=$1 AND day=$2 AND rng=$3", p['id'], day, key)
                    return err('invalid_time', 409)
                params = row['params']
                if isinstance(params, str): params = json.loads(params)
                ring = RANGES[key]['ring']
                pts = [points(params[i], shots[i], ring) for i in range(N)]
                score = sum(pts)
                medal, mul = medal_of(score)
                rw = reward_for(key, mul) if medal else {}
                if rw: await M._khan_credit(conn, p['house_id'], rw)
                await conn.execute("UPDATE archery_run SET done=TRUE, score=$4, medal=$5, reward=$6::jsonb WHERE player_id=$1 AND day=$2 AND rng=$3",
                                   p['id'], day, key, score, medal, json.dumps(rw))
        return ok({'ok': True, 'points': pts, 'score': score, 'max': 10 * N, 'medal': medal, 'reward': rw})

    app.router.add_get('/api/archery/state', state)
    app.router.add_post('/api/archery/start', start)
    app.router.add_post('/api/archery/finish', finish)
