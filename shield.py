# -*- coding: utf-8 -*-
# DODV118: دیوار سپر؛ بازی مهارتی روزانهٔ سربازان پیاده (تجربهٔ پیاده‌های خاندان)
import math, random, secrets, json, datetime, statistics
import drill as _dr
from aiohttp import web

N = 20
KW = {'n': 4, 'h': 8, 'f': 5}          # وزن هر رویداد؛ مجموع = ۱۰۰ (۱۲ عادی + ۴ سنگین + ۴ فریب)
MAXS = 100
GRADE = [(1.0, 'perfect'), (0.7, 'good'), (0.4, 'block')]
PEN = 2                                  # جریمهٔ هر ضربهٔ اضافه (ضربهٔ بی‌هدف)
MODES = {
    'easy': {'title': 'صف تازه‌کارها', 'gap': (1050, 1450), 'lead': 1100, 'p': 80},
    'mid': {'title': 'صف نگهبانان', 'gap': (900, 1250), 'lead': 900, 'p': 62},
    'hard': {'title': 'صف شوالیه‌ها', 'gap': (800, 1100), 'lead': 760, 'p': 50},
    'master': {'title': 'صف فرماندهان', 'gap': (720, 980), 'lead': 640, 'p': 40, 'unlock': 'hard'},
}
MEDALS = [(0.85, 'gold', 1.5), (0.65, 'silver', 1.0), (0.45, 'bronze', 0.5)]
RANKS = [(0, 'نوسرباز'), (60, 'سپرگیر'), (160, 'نگهبان دیوار'), (320, 'سپر پولادین'), (560, 'فرمانده صف'), (900, 'قهرمان دیوار سپر')]
XP_BASE = {'gold': 40, 'silver': 25, 'bronze': 12, None: 4}
XP_DAY_CAP = 120
HX = {'gold': 60, 'silver': 40, 'bronze': 20}
RMUL = {'easy': 0.6, 'mid': 1.0, 'hard': 1.4, 'master': 1.8}
T0 = 2000


def gen_events(rng, key):
    c = MODES[key]
    kinds = ['n'] * 12 + ['h'] * 4 + ['f'] * 4
    while True:
        rng.shuffle(kinds)
        if kinds[0] != 'f' and not any(kinds[i] == 'f' and kinds[i + 1] == 'f' for i in range(N - 1)): break
    t = T0; out = []; lane = rng.randrange(3)
    for k in kinds:
        if rng.random() < 0.8: lane = (lane + rng.choice([1, 2])) % 3
        out.append({'t': t, 'd': lane, 'k': k})
        t += rng.randint(*c['gap'])
    return out


def win(key, k, perk=0):
    p = MODES[key]['p'] * (1 + 0.03 * perk) * (0.75 if k == 'h' else 1.0)
    return round(p, 1), round(p * 1.8, 1), round(p * 2.8, 1)


def judge(events, taps, key, perk=0):
    """taps: [[lane, t_ms], ...] ؛ خروجی: (امتیازها، امتیاز نهایی، ضربهٔ اضافه، آیا مشکوک)"""
    taps = sorted(([int(a), int(b)] for a, b in taps), key=lambda x: x[1])
    used = [False] * len(taps); pts = []; dts = []
    for e in events:
        p, g, b = win(key, e['k'], perk)
        if e['k'] == 'f':
            hit = False
            for i, (ln, t) in enumerate(taps):
                if not used[i] and abs(t - e['t']) <= b:
                    used[i] = True; hit = True; break
            pts.append(0 if hit else KW['f']); continue
        best = -1; bd = 10 ** 9
        for i, (ln, t) in enumerate(taps):
            if used[i] or ln != e['d']: continue
            d = abs(t - e['t'])
            if d <= b and d < bd: best, bd = i, d
        if best < 0: pts.append(0); continue
        used[best] = True; dts.append(taps[best][1] - e['t'])
        m = 1.0 if bd <= p else 0.7 if bd <= g else 0.4
        pts.append(int(round(KW[e['k']] * m * 100)) / 100.0)
    extra = sum(1 for u in used if not u)
    total = max(0, int(round(sum(pts) - PEN * extra)))
    sus = len(dts) >= 10 and statistics.pstdev(dts) < 4.0
    return pts, total, extra, sus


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
    return {'xp': xp, 'idx': i, 'title': RANKS[i][1], 'from': RANKS[i][0], 'next': nxt, 'perk': 3 * i}


def streak_of(days, today):
    ds = sorted(set(days), reverse=True)
    cur = today - datetime.timedelta(days=1); n = 0
    for d in ds:
        if d >= today: continue
        if d == cur: n += 1; cur -= datetime.timedelta(days=1)
        else: break
    return n


def add_routes(app, M):
    ok = web.json_response; err = M.json_error
    DDL = ["""CREATE TABLE IF NOT EXISTS shield_run(player_id BIGINT NOT NULL, day DATE NOT NULL, mode TEXT NOT NULL, house_id BIGINT,
             events JSONB NOT NULL, perk INT NOT NULL DEFAULT 0, started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), done BOOLEAN NOT NULL DEFAULT FALSE,
             score INT NOT NULL DEFAULT 0, medal TEXT, hx INT NOT NULL DEFAULT 0, xp INT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day, mode))""",
           "CREATE TABLE IF NOT EXISTS shield_prof(player_id BIGINT PRIMARY KEY, xp INT NOT NULL DEFAULT 0)"]
    pr_last = {}

    async def ctx(request, conn):
        p, e = await M._khan_player(request)
        if e: return None, None, e
        for q in DDL: await conn.execute(q)
        day = await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")
        return p, day, None

    async def xp_of(conn, pid):
        return int(await conn.fetchval("SELECT xp FROM shield_prof WHERE player_id=$1", pid) or 0)

    async def streak(conn, pid, day):
        rows = await conn.fetch("SELECT DISTINCT day FROM shield_run WHERE player_id=$1 AND done AND day>=$2::date-12", pid, day)
        return streak_of([r['day'] for r in rows], day)

    def cfg(key, perk):
        c = MODES[key]
        return {'lead': c['lead'], 'win': {k: list(win(key, k, perk)) for k in ('n', 'h', 'f')}, 'kw': KW, 'pen': PEN}

    async def state(request):
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            rows = await conn.fetch("SELECT mode, done, score, medal, hx, xp FROM shield_run WHERE player_id=$1 AND day=$2", p['id'], day)
            xp = await xp_of(conn, p['id']); sk = await streak(conn, p['id'], day)
            cats = await _dr.cats_state(conn, p['house_id'], day)
            board = await conn.fetch("SELECT player_id, SUM(score) AS s, COUNT(*) AS c FROM shield_run WHERE done AND day>=$1::date-6 GROUP BY player_id ORDER BY s DESC LIMIT 10", day)
            mine = await conn.fetchrow("SELECT COALESCE(SUM(score),0) AS s FROM shield_run WHERE done AND player_id=$1 AND day>=$2::date-6", p['id'], day)
            names = {}
            try:
                ids = [int(b['player_id']) for b in board]
                for r in await conn.fetch("SELECT id, username FROM players WHERE id = ANY($1::bigint[])", ids): names[int(r['id'])] = r['username']
            except Exception:
                pass
        got = {r['mode']: r for r in rows}; out = []
        for k, c in MODES.items():
            r = got.get(k); lock = False
            if c.get('unlock'):
                u = got.get(c['unlock']); lock = not (u and u['done'] and u['medal'])
            out.append({'key': k, 'title': c['title'], 'reward': {'xp': int(round(HX['gold'] * RMUL[k]))}, 'started': bool(r), 'done': bool(r and r['done']),
                        'score': r['score'] if r else 0, 'medal': r['medal'] if r else None, 'got': int(r['hx']) if r and r['done'] else None, 'locked': lock,
                        'unlock': MODES[c['unlock']]['title'] if c.get('unlock') else None})
        xpd = sum(int(r['xp']) for r in rows if r['done'])
        return ok({'ok': True, 'modes': out, 'max': MAXS, 'rank': rank_info(xp), 'streak': sk,
                   'house': [c for c in cats if c['key'] == 'infantry'][0], 'xp_today': [xpd, XP_DAY_CAP],
                   'board': [{'name': names.get(int(b['player_id'])) or 'سپردار', 'score': int(b['s']), 'runs': int(b['c']), 'me': int(b['player_id']) == p['id']} for b in board],
                   'my_week': int(mine['s'])})

    async def start(request):
        try:
            data = await request.json()
            key = str(data.get('mode') or ''); practice = bool(data.get('practice'))
        except Exception:
            return err('invalid_request')
        if key not in MODES: return err('invalid_mode')
        c = MODES[key]
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            perk = rank_of(await xp_of(conn, p['id']))
            ev = gen_events(random.Random(secrets.randbits(64)), key)
            base = {'ok': True, 'mode': key, 'title': c['title'], 'events': ev, 'cfg': cfg(key, perk), 'perk': perk}
            if practice:
                import time
                now = time.time()
                if now - pr_last.get(p['id'], 0) < 1.0: return err('too_fast', 429)
                pr_last[p['id']] = now
                base['practice'] = True
                return ok(base)
            if c.get('unlock'):
                u = await conn.fetchrow("SELECT done, medal FROM shield_run WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, c['unlock'])
                if not (u and u['done'] and u['medal']): return err('locked', 409)
            got = await conn.fetchval("INSERT INTO shield_run(player_id, day, mode, house_id, events, perk) VALUES($1,$2,$3,$4,$5::jsonb,$6) ON CONFLICT DO NOTHING RETURNING 1",
                                      p['id'], day, key, p['house_id'], json.dumps(ev), perk)
            if not got: return err('already_started', 409)
        return ok(base)

    async def finish(request):
        try:
            data = await request.json()
            key = str(data.get('mode') or '')
            taps = [[int(a), int(b)] for a, b in (data.get('taps') or [])]
        except Exception:
            return err('invalid_request')
        if key not in MODES or len(taps) > 120 or any(a not in (0, 1, 2) or b < -500 or b > 90000 for a, b in taps): return err('invalid_taps')
        async with request.app['db'].acquire() as conn:
            p, day, e = await ctx(request, conn)
            if e: return e
            async with conn.transaction():
                row = await conn.fetchrow("SELECT events, perk, done, EXTRACT(EPOCH FROM (NOW()-started_at)) AS el FROM shield_run WHERE player_id=$1 AND day=$2 AND mode=$3 FOR UPDATE", p['id'], day, key)
                if not row: return err('not_started', 409)
                if row['done']: return err('already_done', 409)
                events = row['events']
                if isinstance(events, str): events = json.loads(events)
                el = float(row['el']); tend = events[-1]['t'] / 1000.0
                # بازی نمی‌تواند زودتر از مدت واقعی‌اش تمام شود (۳ ثانیه شمارش معکوس − ۲ ثانیه مجاز)
                bad = el < tend + 1.0 or el > 900 or (taps and max(t for _, t in taps) / 1000.0 > el)
                pts, score, extra, sus = judge(events, taps, key, int(row['perk']))
                if bad or sus:
                    await conn.execute("UPDATE shield_run SET done=TRUE, score=0 WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, key)
                    return err('invalid_time', 409)
                medal, mul = medal_of(score)
                sk = await streak(conn, p['id'], day); smul = 1 + min(0.5, 0.1 * sk)
                hx = int(round(HX[medal] * RMUL[key] * smul)) if medal else 0
                hres = await _dr.add_xp(conn, p['house_id'], 'infantry', hx, day) if hx else None
                granted = hres['granted'] if hres else 0
                xp0 = await xp_of(conn, p['id'])
                used = int(await conn.fetchval("SELECT COALESCE(SUM(xp),0) FROM shield_run WHERE player_id=$1 AND day=$2 AND done", p['id'], day) or 0)
                gain = max(0, min(XP_DAY_CAP - used, XP_BASE[medal] + score // 10))
                await conn.execute("INSERT INTO shield_prof(player_id, xp) VALUES($1,$2) ON CONFLICT (player_id) DO UPDATE SET xp=shield_prof.xp+$2", p['id'], gain)
                await conn.execute("UPDATE shield_run SET done=TRUE, score=$4, medal=$5, hx=$6, xp=$7 WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, key, score, medal, granted, gain)
        r0 = rank_info(xp0); r1 = rank_info(xp0 + gain)
        return ok({'ok': True, 'pts': pts, 'extra': extra, 'score': score, 'max': MAXS, 'medal': medal, 'house': hres, 'capped': bool(hres and hres['capped']),
                   'streak': sk, 'streak_mul': smul, 'xp': gain, 'rank': r1, 'rank_up': r1['idx'] > r0['idx']})

    app.router.add_get('/api/shield/state', state)
    app.router.add_post('/api/shield/start', start)
    app.router.add_post('/api/shield/finish', finish)
