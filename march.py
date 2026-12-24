# -*- coding: utf-8 -*-
"""march: مسیر لشکرکشی روی نقشه (گراف قلعه‌به‌قلعه)، زمان حرکت بر اساس نوع نیرو و فاصله، و فید حرکت لشکرها."""
import asyncio, json, logging, math, os, heapq
from aiohttp import web

log = logging.getLogger('march')

CASTLES = {"وینترفل": [395, 296], "کارهولد": [592, 233], "باروتون": [296, 404], "لست هرت": [483, 196], "ایری": [521, 613], "رانستون": [619, 634], "هارتس هوم": [549, 588], "پایک": [215, 637], "ده برج": [248, 619], "گریت ویک": [182, 621], "بلک‌تاید": [223, 580], "ریوران": [344, 681], "تویینز": [370, 580], "استون هِج": [371, 747], "ریون‌تری هال": [358, 639], "کسترلی راک": [218, 773], "کراکهال": [184, 827], "گلدن توث": [282, 719], "کینگزلندینگ": [470, 801], "دراگون‌استون": [600, 738], "کلاو آیل": [637, 699], "دریفت‌مارک": [575, 756], "دانسکندیل": [524, 767], "استورمزاند": [566, 901], "نایت‌سانگ": [347, 967], "فل‌وود هال": [516, 880], "استون‌هلم": [506, 966], "های‌گاردن": [286, 953], "آربور": [160, 1099], "اولدتاون": [211, 1025], "هورن هیل": [268, 976], "تامبلتون": [420, 835], "سان‌اسپیر": [618, 1092], "استارفال": [291, 1061], "یرونوود": [431, 1041], "گادزگریس": [528, 1084], "اسکای‌ریچ": [360, 1035], "بیر آیلند": [286, 154], "آیرون‌اوکس": [561, 624], "لانگ‌بو هال": [619, 582], "اولد ویک": [192, 573], "سی‌گارد": [358, 608], "اشمارک": [300, 790], "تارباک هال": [232, 814], "بلک‌هیون": [455, 1000]}

# (قلعه‌ی الف، قلعه‌ی ب، دریایی؟)
EDGES = [
 ("وینترفل","باروتون",0),("وینترفل","لست هرت",0),("لست هرت","کارهولد",0),("وینترفل","تویینز",0),("وینترفل","بیر آیلند",1),
 ("تویینز","سی‌گارد",0),("تویینز","ریوران",0),("سی‌گارد","ریوران",0),("ریوران","ریون‌تری هال",0),("ریوران","استون هِج",0),
 ("ریوران","گلدن توث",0),("گلدن توث","کسترلی راک",0),("کسترلی راک","کراکهال",0),("کسترلی راک","تارباک هال",0),
 ("گلدن توث","اشمارک",0),("تارباک هال","کراکهال",0),("ریوران","کینگزلندینگ",0),("کینگزلندینگ","اشمارک",0),
 ("ایری","ریوران",0),("ایری","رانستون",0),("ایری","هارتس هوم",0),("رانستون","هارتس هوم",0),("رانستون","لانگ‌بو هال",0),
 ("هارتس هوم","لانگ‌بو هال",0),("ایری","آیرون‌اوکس",0),("آیرون‌اوکس","لانگ‌بو هال",0),
 ("کینگزلندینگ","دانسکندیل",0),("کینگزلندینگ","دراگون‌استون",1),("کینگزلندینگ","دریفت‌مارک",1),("کینگزلندینگ","کلاو آیل",1),
 ("دراگون‌استون","دریفت‌مارک",1),("دراگون‌استون","کلاو آیل",1),("دانسکندیل","دریفت‌مارک",1),
 ("کینگزلندینگ","استورمزاند",0),("استورمزاند","نایت‌سانگ",0),("استورمزاند","استون‌هلم",0),("استورمزاند","فل‌وود هال",0),
 ("کینگزلندینگ","فل‌وود هال",0),("فل‌وود هال","نایت‌سانگ",0),("نایت‌سانگ","بلک‌هیون",0),("بلک‌هیون","استون‌هلم",0),
 ("کینگزلندینگ","تامبلتون",0),("تامبلتون","های‌گاردن",0),("تامبلتون","نایت‌سانگ",0),("های‌گاردن","هورن هیل",0),
 ("های‌گاردن","اولدتاون",0),("اولدتاون","هورن هیل",0),("اولدتاون","آربور",1),("های‌گاردن","نایت‌سانگ",0),
 ("های‌گاردن","اسکای‌ریچ",0),("اسکای‌ریچ","استارفال",0),("اسکای‌ریچ","یرونوود",0),("استارفال","هورن هیل",0),
 ("سان‌اسپیر","گادزگریس",0),("گادزگریس","اسکای‌ریچ",0),("سان‌اسپیر","یرونوود",0),("یرونوود","بلک‌هیون",0),
 ("سان‌اسپیر","استورمزاند",0),
 ("پایک","ده برج",1),("پایک","گریت ویک",1),("پایک","بلک‌تاید",1),("ده برج","گریت ویک",1),("پایک","اولد ویک",1),
 ("اولد ویک","گریت ویک",1),("بلک‌تاید","اولد ویک",1),("پایک","سی‌گارد",1),("ده برج","سی‌گارد",1),
]

SPEED = {'infantry': 45.0, 'archer': 45.0, 'cavalry': 90.0}   # واحد نقشه در ساعت
SEA_SPEED = 60.0
ROAD_FACTOR = 1.25
SEA_PENALTY = 3.0   # برای انتخاب مسیر، دریا گران‌تر از خشکی حساب می‌شود
SPEED_SCALE = float(os.environ.get('MARCH_SPEED_SCALE', '1') or 1)
LABEL = {'infantry': 'پیاده', 'archer': 'کماندار', 'cavalry': 'سواره'}
MIN_SECS = 60

_extra = {
    'سیگارد': 'سی‌گارد', 'کلاو آیل': 'کلاو آیل', 'سلتگار': 'کلاو آیل', 'کراکهال': 'کراکهال', 'دارکلین': 'دانسکندیل',
    'گریت‌ویک': 'گریت ویک', 'گلدن‌توث': 'گلدن توث', 'قلعه سوان': 'استون‌هلم', 'قلعه فل': 'فل‌وود هال',
    'ایریه': 'ایری', 'ران‌استون': 'رانستون', 'هارتس‌هوم': 'هارتس هوم', 'استون‌هج': 'استون هِج', 'استونهج': 'استون هِج',
    'موت کیلین': 'تویینز', 'moatcailin': 'تویینز', 'winterfell': 'وینترفل', 'kingslanding': 'کینگزلندینگ',
    'casterlyrock': 'کسترلی راک', 'riverrun': 'ریوران', 'thetwins': 'تویینز', 'twins': 'تویینز', 'highgarden': 'های‌گاردن',
    'oldtown': 'اولدتاون', 'dragonstone': 'دراگون‌استون', 'stormsend': 'استورمزاند', 'sunspear': 'سان‌اسپیر',
    'eyrie': 'ایری', 'theeyrie': 'ایری', 'pyke': 'پایک', 'seagard': 'سی‌گارد', 'lasthearth': 'لست هرت',
}

def nk(v):
    s = str(v or '').strip().lower()
    for ch in ('\u200c', ' ', '\u064e', '\u064f', '\u0650', '\u0651', "'", '’', '-'):
        s = s.replace(ch, '')
    return s.replace('ي', 'ی').replace('ك', 'ک')

_IDX = {}
def _index(M=None):
    if not _IDX:
        for n in CASTLES: _IDX[nk(n)] = n
        for k, v in _extra.items():
            if v in CASTLES: _IDX.setdefault(nk(k), v)
    if M is not None and not _IDX.get('__m'):
        _IDX['__m'] = 1
        try:
            for canon, al in getattr(M, 'TRAVEL_CASTLE_ALIASES', {}).items():
                tgt = _IDX.get(nk(canon))
                if not tgt:
                    for a in al:
                        if nk(a) in _IDX: tgt = _IDX[nk(a)]; break
                if tgt:
                    for a in [canon] + [x for x in al if isinstance(x, str) and '|' not in x]:
                        _IDX.setdefault(nk(a), tgt)
        except Exception: log.exception('alias merge failed')
    return _IDX

def resolve(name, M=None):
    return _index(M).get(nk(name))

_G = {}
def graph():
    if not _G:
        for a, b, sea in EDGES:
            if a not in CASTLES or b not in CASTLES:
                raise RuntimeError('edge node missing: %s-%s' % (a, b))
            x1, y1 = CASTLES[a]; x2, y2 = CASTLES[b]
            d = math.hypot(x1 - x2, y1 - y2) * (1.0 if sea else ROAD_FACTOR)
            _G.setdefault(a, []).append((b, d, bool(sea)))
            _G.setdefault(b, []).append((a, d, bool(sea)))
    return _G

def shortest(src, dst):
    """کوتاه‌ترین مسیر بر اساس فاصله؛ برمی‌گرداند [(node, dist, sea)] به‌صورت لِگ‌ها."""
    g = graph()
    if src not in g or dst not in g: return None
    dist = {src: 0.0}; prev = {}; pq = [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if u == dst: break
        if d > dist.get(u, 1e18): continue
        for v, w, sea in g[u]:
            nd = d + w * (SEA_PENALTY if sea else 1.0)
            if nd < dist.get(v, 1e18):
                dist[v] = nd; prev[v] = (u, w, sea); heapq.heappush(pq, (nd, v))
    if dst not in dist: return None
    path = [dst]; legs = []
    while path[-1] != src:
        u, w, sea = prev[path[-1]]; legs.append((u, path[-1], w, sea)); path.append(u)
    legs.reverse(); path.reverse()
    return path, legs

def clean_comp(data, count):
    c = data.get('composition') if isinstance(data, dict) else None
    out = {}
    if isinstance(c, dict):
        for k in SPEED:
            try: v = int(c.get(k, 0) or 0)
            except Exception: v = 0
            if v < 0: raise ValueError('invalid_composition')
            if v: out[k] = v
    if not out:
        out = {'infantry': int(count)}
    if sum(out.values()) != int(count): raise ValueError('composition_mismatch')
    return out

def plan(origin, target, comp, M=None, via=None):  # DODV55
    """برنامه‌ی حرکت. خطا: ValueError(کد)"""
    o = resolve(origin, M); t = resolve(target, M)
    if not o: raise ValueError('origin_unknown')
    if not t: raise ValueError('target_unknown')
    if o == t: raise ValueError('same_castle')
    if via:
        names = []
        for v in via:
            nm = resolve(v, M)
            if not nm: raise ValueError('via_unknown')
            names.append(nm)
        seq = [o] + names + [t]
        if len(set(seq)) != len(seq): raise ValueError('via_repeat')
        g = graph(); path = [o]; legs = []
        for a, b in zip(seq, seq[1:]):
            es = [x for x in g.get(a, []) if x[0] == b]
            if not es: raise ValueError('via_not_adjacent')
            e = min(es, key=lambda x: x[1])
            legs.append((a, b, e[1], e[2])); path.append(b)
    else:
        r = shortest(o, t)
        if not r: raise ValueError('no_route')
        path, legs = r
    total = sum(comp.values()) or 1
    size = 1.0 / (1.0 + total / 3000.0)
    kinds = [k for k in comp if comp[k] > 0]
    land = min(SPEED[k] for k in kinds) * size * SPEED_SCALE
    sea = SEA_SPEED * size * SPEED_SCALE
    slow = min(kinds, key=lambda k: SPEED[k])
    out = []; tot = 0
    for a, b, d, is_sea in legs:
        s = max(1, int(round(d / (sea if is_sea else land) * 3600)))
        out.append({'from': a, 'to': b, 'dist': round(d), 'sea': bool(is_sea), 'secs': s}); tot += s
    tot = max(MIN_SECS, tot)
    return {
        'origin': o, 'target': t,
        'route': [{'n': n, 'x': CASTLES[n][0], 'y': CASTLES[n][1]} for n in path],
        'legs': out, 'total_secs': tot, 'total_dist': round(sum(l['dist'] for l in out)),
        'composition': comp, 'slowest': slow, 'slowest_label': LABEL[slow],
        'speeds': {k: round(SPEED[k] * size * SPEED_SCALE, 1) for k in kinds},
        'via_twins': 'تویینز' in path[1:-1],
        'uses_sea': any(l['sea'] for l in out),
    }

_ready = {'ok': False}
async def ensure(conn):
    if _ready['ok']: return
    for col, typ in (('composition', 'JSONB'), ('route', 'JSONB'), ('origin', 'VARCHAR(150)'),
                     ('via', 'JSONB'), ('departed_at', 'TIMESTAMPTZ'), ('arrives_at', 'TIMESTAMPTZ'), ('travel_seconds', 'INTEGER')):
        await conn.execute("ALTER TABLE military_campaigns ADD COLUMN IF NOT EXISTS %s %s" % (col, typ))
    _ready['ok'] = True

async def origin_of(conn, M, player_id, house_id):
    """قلعه‌ی مبدأ: قلعه‌ی خاندان فرستنده (در نبود آن، قلعه‌ی ثبت‌شده‌ی بازیکن)."""
    cands = []
    if house_id:
        try:
            h = await conn.fetchrow("SELECT name, castle FROM houses WHERE id=$1", house_id)
            if h:
                cands += [h['castle'], h['name']]
        except Exception: pass
    try:
        cands.append(await conn.fetchval("SELECT castle_name FROM players WHERE id=$1", player_id))
    except Exception: pass
    for c in cands:
        if c and resolve(c, M): return resolve(c, M)
    return None

async def twins_blocked(conn, house_id):
    try:
        p = await conn.fetchrow("SELECT mode, blocked_house_ids FROM twins_bridge_policy WHERE id=1")
    except Exception:
        return False
    if not p: return False
    return bool(p['mode'] == 'all' or (house_id and int(house_id) in set(int(x) for x in (p['blocked_house_ids'] or []))))

async def make_plan(conn, M, player_id, house_id, target, comp, via=None):
    o = await origin_of(conn, M, player_id, house_id)
    if not o: raise ValueError('origin_unknown')
    pl = plan(o, target, comp, M, via)
    if pl['via_twins'] and await twins_blocked(conn, house_id):
        raise ValueError('twins_bridge_closed')
    return pl

ERR_FA = {
    'origin_unknown': 'قلعه‌ی مبدأ خاندان روی نقشه شناخته نشد.',
    'target_unknown': 'مقصد روی نقشه شناخته نشد.',
    'same_castle': 'مبدأ و مقصد یکی است.',
    'no_route': 'مسیر زمینی یا دریایی به این مقصد وجود ندارد.',
    'twins_bridge_closed': 'پل تویینز برای خاندان شما بسته است؛ لشکر نمی‌تواند عبور کند.',
    'invalid_composition': 'ترکیب نیروها نامعتبر است.',
    'via_unknown': 'یکی از قلعه‌های میان‌راه روی نقشه شناخته نشد.',
    'via_repeat': 'قلعه‌ی میان‌راه تکراری است یا برابر مبدأ/مقصد است.',
    'via_not_adjacent': 'مسیر منطقی نیست؛ هر قلعه باید با قلعه‌ی قبلی راه مستقیم داشته باشد.',
    'composition_mismatch': 'مجموع ترکیب نیروها با تعداد سرباز یکی نیست.',
}

async def stamp(conn, M, cid):
    """زمان حرکت و رسیدن را برای لشکرکشیِ dispatched ثبت می‌کند (اگر مقصد روی نقشه باشد)."""
    await ensure(conn)
    r = await conn.fetchrow("SELECT id, sender_player_id, sender_house_id, target, troop_count, composition, via FROM military_campaigns WHERE id=$1", cid)
    if not r or not r['target']: return None
    comp = r['composition']
    if isinstance(comp, str): comp = json.loads(comp)
    if not comp: comp = {'infantry': int(r['troop_count'])}
    try:
        via = r['via']
        if isinstance(via, str): via = json.loads(via)
        pl = await make_plan(conn, M, r['sender_player_id'], r['sender_house_id'], r['target'], comp, via or None)
    except ValueError as e:
        log.info('march stamp skipped: %s', e); return None
    await conn.execute("""UPDATE military_campaigns SET route=$2::jsonb, origin=$3, departed_at=NOW(),
        arrives_at=NOW()+($4 * INTERVAL '1 second'), travel_seconds=$4, composition=$5::jsonb WHERE id=$1""",
        cid, json.dumps({'route': pl['route'], 'legs': pl['legs']}, ensure_ascii=False), pl['origin'],
        int(pl['total_secs']), json.dumps(comp))
    return pl

M = None
def add_routes(app, Mod):
    global M
    M = Mod
    ok = web.json_response; err = Mod.json_error

    async def boot(a):
        async def run():
            for _ in range(90):
                if a.get('db'): break
                await asyncio.sleep(1)
            try:
                async with a['db'].acquire() as c: await ensure(c)
            except Exception: log.exception('march ensure failed')
        asyncio.create_task(run())
    app.on_startup.append(boot)

    async def preview(request):
        p = await Mod.get_authenticated_player(request)
        if not p or not p.get('is_active'): return err('unauthorized', 401)
        try:
            data = await request.json()
            count = int(data.get('count') or 0)
            target = str(data.get('target') or '').strip()
            comp = clean_comp(data, count)
            via = data.get('waypoints'); via = [str(x).strip()[:150] for x in via][:25] if isinstance(via, list) else None
        except ValueError as e:
            return web.json_response({'ok': False, 'error': str(e), 'message': ERR_FA.get(str(e), 'ورودی نامعتبر است.')}, status=400)
        except Exception:
            return err('invalid_request')
        if count < 1 or not target: return err('invalid_request')
        async with request.app['db'].acquire() as conn:
            try:
                pl = await make_plan(conn, Mod, p['id'], p.get('house_id'), target, comp, via)
            except ValueError as e:
                return web.json_response({'ok': False, 'error': str(e), 'message': ERR_FA.get(str(e), 'مسیر محاسبه نشد.')}, status=400)
        pl['ok'] = True
        return ok(pl)

    async def feed(request):
        p = await Mod.get_authenticated_player(request)
        if not p or not p.get('is_active'): return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            rows = await conn.fetch("""
                SELECT m.id, m.sender_player_id, m.sender_house_id, m.commander_player_id, m.commander_name, m.mission, m.target,
                       m.troop_count, m.composition, m.route, m.origin, m.departed_at, m.arrives_at, m.travel_seconds,
                       h.name AS house_name, NOW() AS now
                FROM military_campaigns m LEFT JOIN houses h ON h.id=m.sender_house_id
                LEFT JOIN military_campaign_results r ON r.campaign_id=m.id
                WHERE m.status='dispatched' AND m.route IS NOT NULL AND r.campaign_id IS NULL
                  AND m.arrives_at > NOW() - INTERVAL '12 hours'
                ORDER BY m.departed_at DESC LIMIT 80""")
        out = []; now = None
        adm = bool(p.get('is_super_admin'))
        for r in rows:
            now = r['now']
            rt = r['route']; rt = json.loads(rt) if isinstance(rt, str) else rt
            comp = r['composition']; comp = json.loads(comp) if isinstance(comp, str) else comp
            mine = adm or int(r['sender_player_id']) == int(p['id']) or int(r['commander_player_id']) == int(p['id']) \
                   or (p.get('house_id') and r['sender_house_id'] and int(r['sender_house_id']) == int(p['house_id']))
            item = {'id': int(r['id']), 'house': r['house_name'] or '', 'mission': r['mission'], 'target': r['target'],
                    'origin': r['origin'], 'route': rt['route'], 'legs': rt['legs'], 'mine': bool(mine),
                    'departed_at': r['departed_at'].isoformat(), 'arrives_at': r['arrives_at'].isoformat(),
                    'secs': int(r['travel_seconds'] or 0)}
            if mine:
                item['troops'] = int(r['troop_count']); item['composition'] = comp; item['commander'] = r['commander_name']
            out.append(item)
        return ok({'ok': True, 'now': (now or __import__('datetime').datetime.now(__import__('datetime').timezone.utc)).isoformat(), 'marches': out})

    async def adjacency(request):
        p = await Mod.get_authenticated_player(request)
        if not p or not p.get('is_active'): return err('unauthorized', 401)
        adj = {a: [[b, 1 if s else 0] for b, d, s in v] for a, v in graph().items()}
        async with request.app['db'].acquire() as conn:
            o = await origin_of(conn, Mod, p['id'], p.get('house_id'))
        return ok({'ok': True, 'adj': adj, 'origin': o})

    app.router.add_get('/api/march/adjacency', adjacency)
    app.router.add_post('/api/military/route-preview', preview)
    app.router.add_get('/api/map/marches', feed)

# DODV55
