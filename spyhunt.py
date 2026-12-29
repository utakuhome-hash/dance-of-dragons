# -*- coding: utf-8 -*-
# DODV114: شکار جاسوس؛ معمای روزانهٔ تالار نجواها (کاهش سطح نفوذ بیگانگان در قلعهٔ خودی)
import random, itertools, json, hashlib
from aiohttp import web

POOL = [('دنا ریور', 'آشپز', '🍖'), ('تورن استون', 'نگهبان دروازه', '🛡️'), ('میلا هیل', 'ندیمه', '🧵'), ('گرت وود', 'مهتر', '🐎'),
        ('السا مور', 'کتابدار', '📜'), ('رولف کریک', 'آهنگر', '🔨'), ('لیزا برایر', 'ساقی', '🍷'), ('برت فلد', 'باغبان', '🌿'),
        ('ادریک گلن', 'پیک', '✉️'), ('نایلا دل', 'خیاط', '🪡'), ('هالی وی', 'نانوا', '🍞'), ('وارن کراگ', 'نگهبان برج', '🏹'),
        ('جانا فورد', 'پرستار', '🕯️'), ('کیل مارش', 'شکارچی', '🦌')]
TRIES = 3
REDUCE = [25, 18, 10]
PENALTY = 8  # به‌ازای هر بی‌گناهِ متهم‌شده، درصد نفوذ بیگانگان بالا می‌رود


def _val(st, a):
    t = st[0]
    if t == 'spy': return a[st[1]]
    if t == 'loyal': return not a[st[1]]
    if t == 'any': return a[st[1]] or a[st[2]]
    if t == 'same': return a[st[1]] == a[st[2]]
    return a[st[1]] != a[st[2]]  # diff


def _text(st, nm):
    t = st[0]
    j = '«%s»' % nm[st[1]]
    if t in ('any', 'same', 'diff'): l = '«%s»' % nm[st[2]]
    if t == 'spy': return '%s جاسوس است؛ با چشم خودم دیدم.' % j
    if t == 'loyal': return '%s را خوب می‌شناسم؛ وفادار است.' % j
    if t == 'any': return 'دست‌کم یکی از %s و %s جاسوس است.' % (j, l)
    if t == 'same': return '%s و %s از یک جنس‌اند؛ هر دو جاسوس یا هر دو وفادار.' % (j, l)
    return 'از %s و %s یکی جاسوس است و آن دیگری وفادار.' % (j, l)


def level_k(level):
    level = int(level or 0)
    k = 1 + (1 if level >= 35 else 0) + (1 if level >= 70 else 0)
    return k, 6 + k


def make(seed, k, n=None):
    """معمای یکتا: n مظنون، دقیقاً k جاسوس (دروغ‌گو)؛ وفادارها راست می‌گویند. خروجی: (suspects, spies:set)"""
    n = n or (6 + k)
    h = int(hashlib.sha256(str(seed).encode('utf8')).hexdigest()[:16], 16)
    rng = random.Random(h)
    people = rng.sample(POOL, n)
    combos = list(itertools.combinations(range(n), k))
    for _ in range(3000):
        spies = set(rng.choice(combos))
        a = [i in spies for i in range(n)]
        sts = []
        for i in range(n):
            others = [x for x in range(n) if x != i]
            for _ in range(60):
                t = rng.choice(['spy', 'loyal', 'any', 'same', 'diff', 'any', 'same'])
                if t in ('spy', 'loyal'): st = (t, rng.choice(others))
                else:
                    j, l = rng.sample(others, 2); st = (t, j, l)
                if _val(st, a) == (not a[i]): break
            else:
                st = None; break
            sts.append(st)
        if len(sts) != n: continue
        cnt = 0
        for c in combos:
            b = [x in c for x in range(n)]
            if all(_val(sts[i], b) == (not b[i]) for i in range(n)):
                cnt += 1
                if cnt > 1: break
        if cnt != 1: continue
        if len(set(s[0] for s in sts)) < 3: continue
        nm = [p[0] for p in people]
        sus = [{'i': i, 'name': people[i][0], 'role': people[i][1], 'emoji': people[i][2], 'text': _text(sts[i], nm)} for i in range(n)]
        return sus, spies
    raise RuntimeError('no puzzle')


def add_routes(app, M):
    ok = web.json_response; err = M.json_error
    DDL = """CREATE TABLE IF NOT EXISTS spy_hunt(player_id BIGINT NOT NULL, day DATE NOT NULL, castle TEXT NOT NULL DEFAULT '',
             k INT NOT NULL, tries INT NOT NULL DEFAULT 0, solved BOOLEAN NOT NULL DEFAULT FALSE,
             reduced INT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day))"""

    async def ctx(request, conn):
        p = await M.get_authenticated_player(request)
        if not p or not p.get('is_active'): return None, None, None, err('unauthorized', 401)
        if not await M.player_spy_rank(conn, p): return None, None, None, err('forbidden', 403)
        own = (p.get('castle_name') or '').strip()
        if not own and p.get('house_id'):
            own = (await conn.fetchval("SELECT castle FROM houses WHERE id=$1", p['house_id']) or '').strip()
        if not own: return None, None, None, err('no_own_castle', 409)
        await conn.execute(DDL)
        day = await conn.fetchval("SELECT (NOW() AT TIME ZONE 'Asia/Tehran')::date")
        return p, own, day, None

    async def level_of(conn, castle):
        return int(await conn.fetchval("SELECT level FROM spy_infiltration WHERE lower(castle_name)=lower($1)", castle) or 0)

    def view(row, level, castle, day, sus, spies):
        over = bool(row['solved']) or row['tries'] >= TRIES
        d = {'ok': True, 'castle': castle, 'level': level, 'k': row['k'], 'n': len(sus), 'tries': row['tries'], 'max': TRIES,
             'solved': bool(row['solved']), 'over': over, 'reduced': row['reduced'], 'reward': REDUCE,
             'suspects': sus}
        if over: d['spies'] = sorted(spies)
        return d

    async def h_state(request):
        async with request.app['db'].acquire() as conn:
            p, own, day, e = await ctx(request, conn)
            if e: return e
            level = await level_of(conn, own)
            row = await conn.fetchrow("SELECT * FROM spy_hunt WHERE player_id=$1 AND day=$2", p['id'], day)
            if not row:
                k, n = level_k(level)
                await conn.execute("INSERT INTO spy_hunt(player_id,day,castle,k) VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING", p['id'], day, own, k)
                row = await conn.fetchrow("SELECT * FROM spy_hunt WHERE player_id=$1 AND day=$2", p['id'], day)
            sus, spies = make('%s|%s|%d' % (own.lower(), day, row['k']), row['k'])
            return ok(view(row, level, own, day, sus, spies))

    async def h_accuse(request):
        try:
            data = await request.json()
            pick = [int(x) for x in (data.get('accuse') or [])]
        except Exception:
            return err('invalid_request')
        async with request.app['db'].acquire() as conn:
            p, own, day, e = await ctx(request, conn)
            if e: return e
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM spy_hunt WHERE player_id=$1 AND day=$2 FOR UPDATE", p['id'], day)
                if not row: return err('not_started', 409)
                if row['solved'] or row['tries'] >= TRIES: return err('game_over', 409)
                sus, spies = make('%s|%s|%d' % (own.lower(), day, row['k']), row['k'])
                if len(set(pick)) != row['k'] or len(pick) != row['k'] or any(x < 0 or x >= len(sus) for x in pick):
                    return err('bad_pick', 400)
                tries = row['tries'] + 1
                hits = len(set(pick) & spies)
                good = hits == row['k']
                level = await level_of(conn, own)
                red = 0
                if good:
                    new = max(0, level - REDUCE[tries - 1]); red = level - new
                    await conn.execute("UPDATE spy_infiltration SET level=$2, updated_at=NOW() WHERE lower(castle_name)=lower($1)", own, new)
                    level = new
                    try:
                        await M._spy_tables(conn)
                        lines = ['جاسوس‌ها لو رفتند و بازداشت شدند.'] + (['سطح نفوذ بیگانگان %d٪ کم شد.' % red] if red else ['قلعه‌ات امن‌تر شد.'])
                        await conn.execute("INSERT INTO spy_dossiers (player_id, op, castle, title, lines) VALUES ($1,$2,$3,$4,$5::jsonb)",
                                           p['id'], 'hunt', own, 'شکار جاسوس', json.dumps(lines, ensure_ascii=False))
                    except Exception:
                        pass
                pen = 0
                if not good:
                    pen = PENALTY * (row['k'] - hits)
                    newl = min(100, level + pen); pen = newl - level
                    if pen > 0:
                        st = await conn.execute("UPDATE spy_infiltration SET level=$2, updated_at=NOW() WHERE lower(castle_name)=lower($1)", own, newl)
                        if st.endswith(' 0'):
                            await conn.execute("INSERT INTO spy_infiltration (castle_name, level) VALUES ($1,$2) ON CONFLICT (castle_name) DO UPDATE SET level=EXCLUDED.level", own, newl)
                        level = newl
                await conn.execute("UPDATE spy_hunt SET tries=$3, solved=$4, reduced=$5 WHERE player_id=$1 AND day=$2", p['id'], day, tries, good, red)
                row = await conn.fetchrow("SELECT * FROM spy_hunt WHERE player_id=$1 AND day=$2", p['id'], day)
            d = view(row, level, own, day, sus, spies)
            d['penalty'] = pen; d['correct'] = good
            return ok(d)

    app.router.add_get('/api/spyhunt/state', h_state)
    app.router.add_post('/api/spyhunt/accuse', h_accuse)
