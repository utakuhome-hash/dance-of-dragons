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

def merge(into, add):
    for k, v in add.items(): into[k] = round(into.get(k, 0) + v, 4)

def cap(b):
    return {k: max(-CAP, min(CAP, v)) for k, v in b.items()}

DDL = ["""CREATE TABLE IF NOT EXISTS knight_profiles(player_id BIGINT PRIMARY KEY, specialty TEXT, spec_level INT NOT NULL DEFAULT 0,
          honor INT NOT NULL DEFAULT 0, coins BIGINT NOT NULL DEFAULT 0, ask_coins BIGINT NOT NULL DEFAULT 300,
          available BOOLEAN NOT NULL DEFAULT FALSE, blurb TEXT)""",
       """CREATE TABLE IF NOT EXISTS knight_contracts(id BIGSERIAL PRIMARY KEY, house_id BIGINT NOT NULL, lord_player_id BIGINT NOT NULL,
          knight_player_id BIGINT NOT NULL, weeks INT NOT NULL, wage BIGINT NOT NULL, status TEXT NOT NULL DEFAULT 'active',
          started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), ends_at TIMESTAMPTZ NOT NULL)""",
       "CREATE INDEX IF NOT EXISTS knight_contracts_idx ON knight_contracts(status, house_id, knight_player_id)"]

async def ensure(conn):
    if _ready['ok']: return
    for q in DDL: await conn.execute(q)
    _ready['ok'] = True

async def settle(conn):
    rows = await conn.fetch("UPDATE knight_contracts SET status='ended' WHERE status='active' AND ends_at <= NOW() RETURNING knight_player_id, weeks")
    for r in rows:
        await conn.execute("UPDATE knight_profiles SET honor = honor + $2, available = (specialty IS NOT NULL) WHERE player_id=$1", r['knight_player_id'], 10 * int(r['weeks']))
    return len(rows)

async def house_buffs(conn, house_id):
    await ensure(conn); await settle(conn)
    rows = await conn.fetch("""SELECT kp.specialty, kp.spec_level, kp.honor FROM knight_contracts c JOIN knight_profiles kp ON kp.player_id=c.knight_player_id
                               WHERE c.status='active' AND c.ends_at > NOW() AND c.house_id=$1""", int(house_id))
    tot = {}
    for r in rows: merge(tot, spec_buffs(r['specialty'], r['spec_level'], r['honor']))
    return cap(tot)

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
        await conn.execute("INSERT INTO knight_profiles(player_id) VALUES($1) ON CONFLICT DO NOTHING", pid)
        return await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1", pid)

    def pub(kp, name):
        h = int(kp['honor']); r = rank_idx(h)
        nxt = RANKS[r + 1][0] if r + 1 < len(RANKS) else None
        return {'player_id': int(kp['player_id']), 'name': name, 'specialty': kp['specialty'], 'spec_label': (SPECS.get(kp['specialty']) or {}).get('label'),
                'icon': (SPECS.get(kp['specialty']) or {}).get('icon', '🛡️'), 'level': int(kp['spec_level']), 'honor': h, 'rank': r, 'rank_name': RANKS[r][1],
                'next_honor': nxt, 'ask': int(kp['ask_coins']), 'available': bool(kp['available']), 'blurb': kp['blurb'] or '',
                'buffs': fa_buffs(spec_buffs(kp['specialty'], kp['spec_level'], h))}

    async def me(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            kc = await knight_char(conn, p['id'])
            out = {'ok': True, 'specs': {k: {'label': v['label'], 'icon': v['icon'], 'buffs': fa_buffs(v['buffs'])} for k, v in SPECS.items()},
                   'ranks': [{'honor': a, 'name': b} for a, b in RANKS], 'max_per_house': MAX_PER_HOUSE, 'max_level': MAX_LEVEL}
            if kc:
                kp = await kprofile(conn, p['id'])
                d = pub(kp, kc['character_name']); d['coins'] = int(kp['coins']); d['upgrade_cost'] = 300 * (int(kp['spec_level']) + 1) if kp['spec_level'] < MAX_LEVEL else None
                c = await conn.fetchrow("""SELECT c.id, c.weeks, c.wage, c.ends_at, h.name AS house FROM knight_contracts c JOIN houses h ON h.id=c.house_id
                                           WHERE c.status='active' AND c.knight_player_id=$1 AND c.ends_at > NOW() LIMIT 1""", p['id'])
                d['contract'] = {'id': int(c['id']), 'house': c['house'], 'weeks': int(c['weeks']), 'wage': int(c['wage']), 'ends_at': c['ends_at'].isoformat()} if c else None
                out.update({'kind': 'knight', 'knight': d})
                return ok(out)
            out['kind'] = 'lord' if p.get('house_id') else 'none'
            if p.get('house_id'):
                rows = await conn.fetch("""SELECT c.id, c.weeks, c.wage, c.ends_at, kp.*, cp.character_name FROM knight_contracts c
                    JOIN knight_profiles kp ON kp.player_id=c.knight_player_id
                    LEFT JOIN character_profiles cp ON cp.owner_player_id=c.knight_player_id AND cp.house=$2
                    WHERE c.status='active' AND c.ends_at > NOW() AND c.house_id=$1 ORDER BY c.ends_at""", int(p['house_id']), KNIGHT_HOUSE)
                cs = []
                for r in rows:
                    d = pub(r, r['character_name'] or 'شوالیه'); d['contract_id'] = int(r['id']); d['weeks'] = int(r['weeks']); d['wage'] = int(r['wage']); d['ends_at'] = r['ends_at'].isoformat(); cs.append(d)
                tot = {}
                for d in cs: merge(tot, {b['key']: b['v'] / 100 for b in d['buffs']})
                out.update({'house': {'name': p.get('house_name'), 'contracts': cs, 'slots_left': max(0, MAX_PER_HOUSE - len(cs)), 'buffs': fa_buffs(cap(tot))}})
        return ok(out)

    async def board(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            rows = await conn.fetch("""SELECT kp.*, cp.character_name FROM knight_profiles kp
                JOIN character_profiles cp ON cp.owner_player_id=kp.player_id AND cp.house=$1
                WHERE kp.available AND kp.specialty IS NOT NULL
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
            spec = d.get('specialty', kp['specialty'])
            if spec is not None and spec not in SPECS: return err('invalid_specialty', 400)
            try: ask = int(d.get('ask_coins', kp['ask_coins']))
            except Exception: return err('invalid_request', 400)
            ask = max(50, min(5000, ask)); blurb = str(d.get('blurb', kp['blurb'] or ''))[:160]
            av = bool(d.get('available', kp['available']))
            if av and not spec: return err('choose_specialty_first', 409)
            busy = await conn.fetchval("SELECT 1 FROM knight_contracts WHERE knight_player_id=$1 AND status='active' AND ends_at > NOW()", p['id'])
            await conn.execute("UPDATE knight_profiles SET specialty=$2, ask_coins=$3, blurb=$4, available=$5 WHERE player_id=$1", p['id'], spec, ask, blurb, (av and not busy))
        return ok({'ok': True})

    async def upgrade(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not await knight_char(conn, p['id']): return err('not_a_knight', 403)
            async with conn.transaction():
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", p['id'])
                if not kp or not kp['specialty']: return err('choose_specialty_first', 409)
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
            d = await request.json(); kid = int(d.get('knight_player_id')); weeks = int(d.get('weeks'))
        except Exception: return err('invalid_request', 400)
        if weeks < 1 or weeks > 8: return err('invalid_weeks', 400)
        tgt = None
        async with request.app['db'].acquire() as conn:
            await ensure(conn); await settle(conn)
            if await knight_char(conn, p['id']): return err('knights_cannot_hire', 403)
            async with conn.transaction():
                kp = await conn.fetchrow("SELECT * FROM knight_profiles WHERE player_id=$1 FOR UPDATE", kid)
                if not kp or not kp['available'] or not kp['specialty']: return err('knight_unavailable', 409)
                if await conn.fetchval("SELECT 1 FROM knight_contracts WHERE knight_player_id=$1 AND status='active' AND ends_at > NOW()", kid):
                    return err('knight_busy', 409)
                n = await conn.fetchval("SELECT COUNT(*) FROM knight_contracts WHERE house_id=$1 AND status='active' AND ends_at > NOW()", int(p['house_id']))
                if int(n) >= MAX_PER_HOUSE: return err('house_full', 409)
                wage = int(kp['ask_coins']) * weeks
                e = await debit(conn, p['house_id'], wage)
                if e: return err(e, 409)
                await conn.execute("UPDATE knight_profiles SET coins=coins+$2, available=FALSE WHERE player_id=$1", kid, wage)
                await conn.execute("INSERT INTO knight_contracts(house_id, lord_player_id, knight_player_id, weeks, wage, ends_at) VALUES($1,$2,$3,$4,$5, NOW() + make_interval(days => $6))",
                                   int(p['house_id']), p['id'], kid, weeks, wage, 7 * weeks)
                tgt = await conn.fetchval("SELECT telegram_id FROM players WHERE id=$1", kid)
        try:
            bot = getattr(M, 'bot', None)
            if bot and tgt: await bot.send_message(int(tgt), '🛡️ خاندان %s تو را به خدمت گرفت (%d هفته). دستمزد به کیف سکه‌ی تو واریز شد.' % (p.get('house_name') or '', weeks))
        except Exception as ex: log.info('notify: %r', ex)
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
            if by == 'knight': await conn.execute("UPDATE knight_profiles SET honor=GREATEST(0, honor-10), available=(specialty IS NOT NULL) WHERE player_id=$1", c['knight_player_id'])
            else: await conn.execute("UPDATE knight_profiles SET available=(specialty IS NOT NULL) WHERE player_id=$1", c['knight_player_id'])
        return ok({'ok': True})

    async def dismiss(request): return await end(request, 'lord')
    async def leave(request): return await end(request, 'knight')

    app.router.add_get('/api/knights/me', me)
    app.router.add_get('/api/knights/board', board)
    app.router.add_post('/api/knights/profile', setprofile)
    app.router.add_post('/api/knights/upgrade', upgrade)
    app.router.add_post('/api/knights/hire', hire)
    app.router.add_post('/api/knights/dismiss', dismiss)
    app.router.add_post('/api/knights/leave', leave)
