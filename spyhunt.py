# -*- coding: utf-8 -*-
# DODV114: شکار جاسوس؛ معمای روزانهٔ تالار نجواها (حالت عادی و پیشرفته)
import random, itertools, json, hashlib
from aiohttp import web

POOL = [('دنا ریور', 'آشپز', '🍖'), ('تورن استون', 'نگهبان دروازه', '🛡️'), ('میلا هیل', 'ندیمه', '🧵'), ('گرت وود', 'مهتر', '🐎'),
        ('السا مور', 'کتابدار', '📜'), ('رولف کریک', 'آهنگر', '🔨'), ('لیزا برایر', 'ساقی', '🍷'), ('برت فلد', 'باغبان', '🌿'),
        ('ادریک گلن', 'پیک', '✉️'), ('نایلا دل', 'خیاط', '🪡'), ('هالی وی', 'نانوا', '🍞'), ('وارن کراگ', 'نگهبان برج', '🏹'),
        ('جانا فورد', 'پرستار', '🕯️'), ('کیل مارش', 'شکارچی', '🦌')]
MODES = {
    'norm': {'tries': 3, 'reduce': [25, 18, 10], 'pen': 8},
    'adv': {'tries': 2, 'reduce': [40, 24], 'pen': 12},
}


def _val(st, a):
    t = st[0]
    if t == 'spy': return a[st[1]]
    if t == 'loyal': return not a[st[1]]
    if t == 'any': return a[st[1]] or a[st[2]]
    if t == 'same': return a[st[1]] == a[st[2]]
    if t == 'diff': return a[st[1]] != a[st[2]]
    if t == 'imp': return (not a[st[1]]) or a[st[2]]
    if t == 'bothl': return (not a[st[1]]) and (not a[st[2]])
    if t == 'ex1': return sum(1 for x in st[1:] if a[x]) == 1
    if t == 'cnt2': return sum(1 for x in st[1:] if a[x]) == 2
    return False


def _text(st, nm):
    t = st[0]
    q = ['«%s»' % nm[x] for x in st[1:]]
    if t == 'spy': return '%s جاسوس است؛ با چشم خودم دیدم.' % q[0]
    if t == 'loyal': return '%s را خوب می‌شناسم؛ وفادار است.' % q[0]
    if t == 'any': return 'دست‌کم یکی از %s و %s جاسوس است.' % (q[0], q[1])
    if t == 'same': return '%s و %s از یک جنس‌اند؛ هر دو جاسوس یا هر دو وفادار.' % (q[0], q[1])
    if t == 'diff': return 'از %s و %s یکی جاسوس است و آن دیگری وفادار.' % (q[0], q[1])
    if t == 'imp': return 'اگر %s جاسوس باشد، %s هم جاسوس است.' % (q[0], q[1])
    if t == 'bothl': return 'هر دوی %s و %s وفادارند.' % (q[0], q[1])
    if t == 'ex1': return 'از میان %s، %s و %s دقیقاً یکی جاسوس است.' % (q[0], q[1], q[2])
    return 'در میان %s، %s، %s و %s دقیقاً دو جاسوس هست.' % (q[0], q[1], q[2], q[3])


def level_k(level, adv=False):
    level = int(level or 0)
    k = 1 + (1 if level >= 35 else 0) + (1 if level >= 70 else 0)
    if adv: return min(4, k + 1), 9 + (1 if k >= 3 else 0)
    return k, 6 + k


def make(seed, k, n=None, adv=False):
    """معمای یکتا: n مظنون، دقیقاً k جاسوس (دروغ‌گو)؛ وفادارها راست می‌گویند. خروجی: (suspects, spies:set)"""
    n = n or ((9 if k < 4 else 10) if adv else 6 + k)
    h = int(hashlib.sha256(str(seed).encode('utf8')).hexdigest()[:16], 16)
    rng = random.Random(h)
    people = rng.sample(POOL, n)
    combos = list(itertools.combinations(range(n), k))
    kinds = (['spy', 'loyal', 'any', 'same', 'diff', 'any', 'same'] if not adv else
             ['any', 'same', 'diff', 'imp', 'bothl', 'ex1', 'ex1', 'cnt2', 'imp', 'same', 'spy'])
    for _ in range(6000):
        spies = set(rng.choice(combos))
        a = [i in spies for i in range(n)]
        sts = []
        for i in range(n):
            others = [x for x in range(n) if x != i]
            for _ in range(80):
                t = rng.choice(kinds)
                m = {'spy': 1, 'loyal': 1, 'any': 2, 'same': 2, 'diff': 2, 'imp': 2, 'bothl': 2, 'ex1': 3, 'cnt2': 4}[t]
                st = (t,) + tuple(rng.sample(others, m))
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
        if len(set(s[0] for s in sts)) < (5 if adv else 3): continue
        nm = [p[0] for p in people]
        sus = [{'i': i, 'name': people[i][0], 'role': people[i][1], 'emoji': people[i][2], 'text': _text(sts[i], nm)} for i in range(n)]
        return sus, spies
    raise RuntimeError('no puzzle')


def add_routes(app, M):
    ok = web.json_response; err = M.json_error
    DDL = """CREATE TABLE IF NOT EXISTS spy_hunt2(player_id BIGINT NOT NULL, day DATE NOT NULL, mode TEXT NOT NULL DEFAULT 'norm',
             castle TEXT NOT NULL DEFAULT '', k INT NOT NULL, tries INT NOT NULL DEFAULT 0, solved BOOLEAN NOT NULL DEFAULT FALSE,
             reduced INT NOT NULL DEFAULT 0, PRIMARY KEY(player_id, day, mode))"""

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

    def seed_of(own, day, mode, k):
        return '%s|%s|%s|%d' % (own.lower(), day, mode, k)

    async def status(conn, pid, day):
        rows = await conn.fetch("SELECT mode, tries, solved FROM spy_hunt2 WHERE player_id=$1 AND day=$2", pid, day)
        out = {}
        for r in rows:
            out[r['mode']] = {'tries': r['tries'], 'solved': bool(r['solved']), 'over': bool(r['solved']) or r['tries'] >= MODES[r['mode']]['tries']}
        return out

    def view(row, level, castle, sus, spies, mode, stt):
        cfg = MODES[mode]
        over = bool(row['solved']) or row['tries'] >= cfg['tries']
        d = {'ok': True, 'castle': castle, 'level': level, 'k': row['k'], 'n': len(sus), 'tries': row['tries'], 'max': cfg['tries'],
             'solved': bool(row['solved']), 'over': over, 'reduced': row['reduced'], 'reward': cfg['reduce'], 'pen': cfg['pen'],
             'mode': mode, 'suspects': sus, 'status': stt}
        if over: d['spies'] = sorted(spies)
        return d

    async def h_state(request):
        mode = request.query.get('mode', 'norm')
        if mode not in MODES: return err('invalid_mode')
        async with request.app['db'].acquire() as conn:
            p, own, day, e = await ctx(request, conn)
            if e: return e
            stt = await status(conn, p['id'], day)
            if mode == 'adv' and not stt.get('norm', {}).get('solved'):
                return ok({'ok': True, 'locked': True, 'mode': mode, 'status': stt, 'castle': own})
            level = await level_of(conn, own)
            row = await conn.fetchrow("SELECT * FROM spy_hunt2 WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, mode)
            if not row:
                k, n = level_k(level, mode == 'adv')
                await conn.execute("INSERT INTO spy_hunt2(player_id,day,mode,castle,k) VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING", p['id'], day, mode, own, k)
                row = await conn.fetchrow("SELECT * FROM spy_hunt2 WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, mode)
                stt = await status(conn, p['id'], day)
            sus, spies = make(seed_of(own, day, mode, row['k']), row['k'], adv=(mode == 'adv'))
            return ok(view(row, level, own, sus, spies, mode, stt))

    async def h_accuse(request):
        try:
            data = await request.json()
            pick = [int(x) for x in (data.get('accuse') or [])]
            mode = str(data.get('mode') or 'norm')
        except Exception:
            return err('invalid_request')
        if mode not in MODES: return err('invalid_mode')
        cfg = MODES[mode]
        async with request.app['db'].acquire() as conn:
            p, own, day, e = await ctx(request, conn)
            if e: return e
            async with conn.transaction():
                row = await conn.fetchrow("SELECT * FROM spy_hunt2 WHERE player_id=$1 AND day=$2 AND mode=$3 FOR UPDATE", p['id'], day, mode)
                if not row: return err('not_started', 409)
                if row['solved'] or row['tries'] >= cfg['tries']: return err('game_over', 409)
                sus, spies = make(seed_of(own, day, mode, row['k']), row['k'], adv=(mode == 'adv'))
                if len(set(pick)) != row['k'] or len(pick) != row['k'] or any(x < 0 or x >= len(sus) for x in pick):
                    return err('bad_pick', 400)
                tries = row['tries'] + 1
                hits = len(set(pick) & spies)
                good = hits == row['k']
                level = await level_of(conn, own)
                red = 0; pen = 0
                if good:
                    new = max(0, level - cfg['reduce'][tries - 1]); red = level - new
                    await conn.execute("UPDATE spy_infiltration SET level=$2, updated_at=NOW() WHERE lower(castle_name)=lower($1)", own, new)
                    level = new
                    try:
                        await M._spy_tables(conn)
                        lines = ['جاسوس‌ها لو رفتند و بازداشت شدند.'] + (['سطح نفوذ بیگانگان %d٪ کم شد.' % red] if red else ['قلعه‌ات امن‌تر شد.'])
                        await conn.execute("INSERT INTO spy_dossiers (player_id, op, castle, title, lines) VALUES ($1,$2,$3,$4,$5::jsonb)",
                                           p['id'], 'hunt', own, 'شکار جاسوس' + (' · پیشرفته' if mode == 'adv' else ''), json.dumps(lines, ensure_ascii=False))
                    except Exception:
                        pass
                else:
                    newl = min(100, level + cfg['pen'] * (row['k'] - hits)); pen = newl - level
                    if pen > 0:
                        st = await conn.execute("UPDATE spy_infiltration SET level=$2, updated_at=NOW() WHERE lower(castle_name)=lower($1)", own, newl)
                        if st.endswith(' 0'):
                            await conn.execute("INSERT INTO spy_infiltration (castle_name, level) VALUES ($1,$2) ON CONFLICT (castle_name) DO UPDATE SET level=EXCLUDED.level", own, newl)
                        level = newl
                await conn.execute("UPDATE spy_hunt2 SET tries=$4, solved=$5, reduced=$6 WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, mode, tries, good, red)
                row = await conn.fetchrow("SELECT * FROM spy_hunt2 WHERE player_id=$1 AND day=$2 AND mode=$3", p['id'], day, mode)
                stt = await status(conn, p['id'], day)
            d = view(row, level, own, sus, spies, mode, stt)
            d['penalty'] = pen; d['correct'] = good
            return ok(d)

    app.router.add_get('/api/spyhunt/state', h_state)
    app.router.add_post('/api/spyhunt/accuse', h_accuse)
