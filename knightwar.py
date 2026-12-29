# -*- coding: utf-8 -*-
# DODV113: نبرد میدانی و قلعه‌گشایی شوالیه‌ها؛ شبیه‌سازی سمت سرور (غیرقابل‌تقلب) + مرحله‌های روزانهٔ تصادفی.
import asyncio, math, random, logging, time
from aiohttp import web
log = logging.getLogger("knightwar")
W, H = 16, 28
DEPLOY_Y0 = 19  # سطرهای 19..27 برای چینش بازیکن
DT = 0.25
MAX_T = 150.0
WALL_Y = 7.5
ARMY = {'footman': 10, 'spear': 6, 'archer': 8, 'cavalry': 4, 'hero': 1}
U = {
    'footman': dict(name='شمشیرزن', icon='⚔️', hp=100, atk=11, rng=1.2, spd=2.2, cd=1.0),
    'spear':   dict(name='نیزه‌دار', icon='🔱', hp=90, atk=9, rng=1.9, spd=2.1, cd=1.1, vs_cav=2.3),
    'archer':  dict(name='کماندار', icon='🏹', hp=45, atk=8, rng=8.5, spd=2.0, cd=1.3, ranged=True),
    'cavalry': dict(name='سوارکار', icon='🐎', hp=130, atk=15, rng=1.3, spd=4.5, cd=1.0, charge=1.9),
    'hero':    dict(name='شوالیه', icon='👑', hp=320, atk=24, rng=1.3, spd=2.6, cd=0.9),
    'brute':   dict(name='نگهبان سنگین‌زره', icon='🛡️', hp=190, atk=14, rng=1.2, spd=1.7, cd=1.2, arrow_res=0.55),
    'ram':      dict(name='قوچ کوب', icon='🪵', hp=380, atk=70, rng=1.6, spd=1.3, cd=1.4, arrow_res=0.4, siege=True, vs_unit=0.12),
    'catapult': dict(name='منجنیق', icon='☄️', hp=110, atk=45, rng=13.0, spd=0.9, cd=3.2, ranged=True, boulder=True, siege=True, vs_unit=0.4),
}
STATIC = {'wall': (300, .5, .45), 'gate': (450, 1.0, .5), 'tower': (520, .6, .6), 'keep': (700, 1.0, .8)}
SIEGE_UNITS = ('ram', 'catapult')
ORDERS = {
    'footman': ['attack', 'hold', 'fa'],
    'spear':   ['attack', 'hold'],
    'archer':  ['attack', 'hold', 'fc', 'fa'],
    'cavalry': ['attack', 'hold', 'flank'],
    'hero':    ['attack', 'hold', 'fa'],
    'ram':     ['attack', 'hold'],
    'catapult': ['attack', 'hold'],
}
ORDER_FA = {'attack': '⚔️ تهاجم', 'hold': '🛡️ پایداری', 'fa': '🎯 کماندارها', 'fc': '🎯 سواران', 'flank': '↪️ جناح‌زنی'}
UPG = {
    'drill': dict(name='تمرین شمشیر', desc='+۶٪ قدرت حمله‌ی همه‌ی سربازان در هر سطح', costs=[400, 700, 1100, 1600, 2200]),
    'armor': dict(name='زره و سپر', desc='+۶٪ جان همه‌ی سربازان در هر سطح', costs=[400, 700, 1100, 1600, 2200]),
    'levy':  dict(name='سربازگیری', desc='در هر سطح: +۲ شمشیرزن، +۱ نیزه‌دار، +۱ کماندار', costs=[500, 900, 1400, 2000]),
    'stable': dict(name='اسطبل', desc='در هر سطح: +۱ سوارکار', costs=[600, 1000, 1600, 2400]),
    'engineer': dict(name='مهندس محاصره', desc='در هر سطح: +۱ منجنیق (در سطح ۲ و ۴: +۱ قوچ‌کوب) برای قلعه‌گشایی', costs=[600, 1000, 1600, 2400]),
}
STAR_MULT = {1: 1.0, 2: 1.25, 3: 1.5}
TIERS = ['easy', 'medium', 'hard', 'brutal', 'siege']
REWARD = {'easy': (2, 80), 'medium': (4, 160), 'hard': (7, 300), 'brutal': (11, 520), 'siege': (15, 700)}
TIER_FA = {'easy': 'آسان', 'medium': 'متوسط', 'hard': 'دشوار', 'brutal': 'بسیار سخت', 'siege': 'قلعه‌گشایی'}


def _row(t, y, n, x0=1.0, x1=15.0):
    if n <= 0: return []
    if n == 1: return [(t, (x0 + x1) / 2, y)]
    return [(t, x0 + (x1 - x0) * i / (n - 1), y) for i in range(n)]


class Un:
    __slots__ = ('id', 's', 't', 'x', 'y', 'hp', 'mx', 'atk', 'cd', 'tg', 'st', 'p', 'ch', 'pf', 'fd', 'stc', 'hw', 'hh', 'px', 'py')


def simulate(player_units, enemy_units, hero_mult, mult, stances, seed, zones=(), buffs=(1.0, 1.0), statics=()):
    rnd = random.Random(seed)
    units = []
    def mk(s, t, x, y, hm, am, order):
        p = U[t]; u = Un(); u.id = len(units); u.s = s; u.t = t; u.x = float(x); u.y = float(y); u.px = u.x; u.py = u.y
        u.mx = u.hp = p['hp'] * hm; u.atk = p['atk'] * am; u.cd = rnd.random() * 0.6; u.tg = None
        u.st = 'hold' if order == 'hold' else 'flank' if order == 'flank' else 'attack'
        u.pf = 'archer' if (order == 'fa' or (t == 'cavalry' and order in ('attack', 'flank'))) else 'cavalry' if (order == 'fc' or (t == 'spear' and order == 'attack')) else None
        u.fd = False; u.stc = False; u.hw = u.hh = 0
        u.p = p; u.ch = False; units.append(u); return u
    for t, x, y in player_units:
        hm = hero_mult if t == 'hero' else 1.0
        mk(0, t, x, y, hm * buffs[1], hm * buffs[0], stances.get(t, 'attack'))
    for t, x, y in enemy_units:
        mk(1, t, x, y, mult[0], mult[1], 'hold' if t in ('archer',) else 'attack')
    keep = None; stl = []
    for d in statics:
        hp0, hw, hh = STATIC[d['t']]
        u = Un(); u.id = len(units); u.s = 1; u.t = d['t']; u.x = float(d['x']); u.y = float(d['y']); u.px = u.x; u.py = u.y
        u.mx = u.hp = d.get('hp', hp0); u.atk = 0; u.cd = 0; u.tg = None; u.st = 'hold'; u.p = {}; u.ch = False; u.pf = None; u.fd = False
        u.stc = True; u.hw = hw; u.hh = hh; units.append(u); stl.append(u)
        if d['t'] == 'keep': keep = u
    meta = [[u.id, u.s, u.t, round(u.x, 2), round(u.y, 2), int(u.mx)] for u in units]
    frames = []; events = []
    alive = [u for u in units if not u.stc]
    def zone(x, y):
        for z in zones:
            if z['x0'] <= x <= z['x1'] and z['y0'] <= y <= z['y1']: return z['k']
        return None
    def snap(ev):
        frames.append([[int(u.x * 20), int(u.y * 20), max(0, int(u.hp))] for u in units]); events.append(ev)
    snap([])
    result = None; pend = []; step = 0; t = 0.0
    wall_row = [s for s in stl if s.t != 'keep']
    def blocked(nx, ny, sal):
        for s in sal:
            if abs(nx - s.x) <= s.hw + 0.3 and abs(ny - s.y) <= s.hh + 0.3: return True
        return False
    while t < MAX_T:
        t += DT; step += 1
        ev = []
        side = ([u for u in alive if u.s == 0], [u for u in alive if u.s == 1])
        if not side[0]: result = 'lose'; break
        if not side[1] or (keep is not None and keep.hp <= 0): result = 'win'; break
        sal = [s for s in stl if s.hp > 0]
        wal = [s for s in sal if s.t != 'keep']
        openings = None
        if wal:
            openings = [cx + 0.5 for cx in range(W) if not any(abs(cx + 0.5 - s.x) <= s.hw + 0.05 and s.y == wal[0].y for s in wal if s.t != 'keep')]
        for u in alive:
            if u.hp <= 0: continue
            u.px = u.x; u.py = u.y
            foes = side[1 - u.s]
            p = u.p; rng = p['rng']
            zu = zone(u.x, u.y) if zones else None
            if zu == 'hill' and p.get('ranged'): rng += 1.5
            walltop = bool(wal) and u.s == 1 and p.get('ranged') and WALL_Y - 1.7 <= u.y <= WALL_Y + 0.2
            if walltop: rng += 1.5
            u.cd -= DT
            sg = p.get('siege')
            tg = u.tg
            stg = None
            if sg:
                cands = [s for s in sal] if u.s == 0 else []
                if u.t == 'ram':
                    gs = [s for s in cands if s.t == 'gate']
                    pool = gs or [s for s in cands if s.t != 'keep'] or cands
                else:
                    pool = cands
                if pool:
                    stg = min(pool, key=lambda s: (s.x - u.x) ** 2 + (s.y - u.y) ** 2)
            if stg is None and (tg is None or tg.hp <= 0 or step % 3 == u.id % 3):
                best = None; bd = 1e9; pref = None; pd = 1e9
                for f in foes:
                    if f.hp <= 0: continue
                    d2 = (f.x - u.x) ** 2 + (f.y - u.y) ** 2
                    if d2 < bd: bd = d2; best = f
                    if u.pf and f.t == u.pf and d2 < pd: pd = d2; pref = f
                tg = pref if (pref is not None and pd < 14 * 14) else best
                u.tg = tg
            tgt = stg if stg is not None else tg
            if tgt is None: continue
            tstatic = tgt.stc
            dx = tgt.x - u.x; dy = tgt.y - u.y
            if tstatic:
                ex = max(0.0, abs(dx) - tgt.hw); ey = max(0.0, abs(dy) - tgt.hh); d = math.hypot(ex, ey) or 1e-6
            else:
                d = math.hypot(dx, dy) or 1e-6
            if d <= rng:
                if u.cd <= 0:
                    dmg = u.atk * rnd.uniform(0.85, 1.15)
                    if tstatic:
                        dmg *= 1.0 if sg else (0.12 if not p.get('ranged') else 0.02)
                    else:
                        if sg: dmg *= p.get('vs_unit', 1.0)
                        if zu == 'hill': dmg *= 1.2
                        if p.get('vs_cav') and tgt.t == 'cavalry': dmg *= p['vs_cav']
                        if p.get('charge') and not u.ch: dmg *= p['charge']; u.ch = True
                        if p.get('ranged'):
                            if tgt.p.get('arrow_res'): dmg *= tgt.p['arrow_res']
                            if zones and zone(tgt.x, tgt.y) == 'forest': dmg *= 0.75
                            if wal and (u.y - WALL_Y) * (tgt.y - WALL_Y) < 0 and not p.get('boulder'): dmg *= 0.6
                            if walltop: dmg *= 1.1
                    tgt.hp -= dmg; u.cd = p['cd'] * rnd.uniform(0.95, 1.1)
                    kind = 4 if p.get('boulder') else 5 if (u.t == 'ram' and tstatic) else 1 if p.get('ranged') else 0
                    ev.append([kind, u.id, tgt.id, int(dmg), 1 if (p.get('charge') and dmg > u.atk * 1.5) else 0])
                    if p.get('boulder'):
                        for f in foes:
                            if f is not tgt and f.hp > 0 and (f.x - tgt.x) ** 2 + (f.y - tgt.y) ** 2 < 1.5:
                                f.hp -= dmg * (0.3 if tstatic else 0.5) * (p.get('vs_unit', 1.0) if tstatic else 1.0)
                                if f.hp <= 0: ev.append([2, f.id])
                    if tgt.hp <= 0: ev.append([2, tgt.id])
                continue
            if u.st == 'hold' and d > rng + 4.5:
                continue
            sp = p['spd'] * DT
            if zones and zu == 'forest': sp *= 0.6
            gx, gy = tgt.x, tgt.y
            if u.st == 'flank' and not u.fd:
                ey = sum(f.y for f in foes) / max(1, len(foes))
                fx = (W - 0.8) if u.x > W / 2 else 0.8
                if u.y <= ey + 2.5: u.fd = True
                else:
                    gx = fx; gy = u.y - 3.0 if abs(u.x - fx) > 1.2 else ey
            if wal and not sg and not tstatic and (u.y - WALL_Y) * (gy - WALL_Y) < 0 and not (u.st == 'flank' and not u.fd):
                if openings:
                    ox = min(openings, key=lambda o: abs(o - u.x) + 0.5 * abs(o - tgt.x))
                    off = 1.4 if u.y > WALL_Y else -1.4
                    if abs(u.y - WALL_Y) > 0.9 and abs(u.x - ox) > 0.7:
                        gx = ox; gy = WALL_Y + off
                else:
                    cl = min(wal, key=lambda s: (s.x - u.x) ** 2 + (s.y - u.y) ** 2)
                    ex = max(0.0, abs(cl.x - u.x) - cl.hw); ey2 = max(0.0, abs(cl.y - u.y) - cl.hh)
                    if math.hypot(ex, ey2) <= rng:
                        if u.cd <= 0 and not p.get('ranged'):
                            dmg = u.atk * rnd.uniform(0.85, 1.15) * 0.12; cl.hp -= dmg; u.cd = p['cd']
                            ev.append([0, u.id, cl.id, int(dmg), 0])
                            if cl.hp <= 0: ev.append([2, cl.id])
                        continue
                    gx, gy = cl.x, cl.y + (1.0 if u.y > WALL_Y else -1.0)
            ddx = gx - u.x; ddy = gy - u.y; dd = math.hypot(ddx, ddy) or 1e-6
            if gx == tgt.x and gy == tgt.y:
                move = min(sp, d - rng * 0.9) if d > rng * 0.9 else 0
            else:
                move = sp
            if move > 0:
                nx = u.x + ddx / dd * move; ny = u.y + ddy / dd * move
                if sal and blocked(nx, ny, sal):
                    if not blocked(nx, u.y, sal): u.x = nx
                    elif not blocked(u.x, ny, sal): u.y = ny
                else:
                    u.x = nx; u.y = ny
        alive = [u for u in alive if u.hp > 0]
        sal2 = [s for s in stl if s.hp > 0]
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
            if sal2 and blocked(u.x, u.y, sal2): u.x = u.px; u.y = u.py
        pend.extend(ev)
        if step % 2 == 0:
            snap(pend); pend = []
    if result is None:
        result = 'lose'
    snap(pend)
    pl = [u for u in units if u.s == 0]
    surv = sum(1 for u in pl if u.hp > 0)
    return result, surv, len(pl), meta, frames, events


# ---------------- تولید مرحله‌های روزانه ----------------
PLACES = ['جادهٔ شاهی', 'رودخانهٔ سرخ', 'تنگهٔ استخوان', 'نی‌زارهای شمال', 'جنگل گرگ‌ها', 'گذرگاه سنگی', 'کوهپایه‌های ماه', 'مردابِ سیاه', 'تپه‌های ابری', 'بندر خاکستری',
          'دشت طلایی', 'گدار شکسته', 'دره‌ی زمستانی', 'پل قدیمی', 'مرز غربی', 'ساحل شنی']
LORDS = ['لرد بلک‌وود', 'لرد ردوین', 'لرد فری', 'لرد مندرلی', 'لرد کاسترلی', 'لرد کریگن', 'لرد بولتون', 'لرد دارکلین', 'لرد استوکورث', 'لرد هایتاور']
CASTLES = ['برج خاکستر', 'دژ سنگ‌سیاه', 'قلعهٔ شیر خفته', 'قلعهٔ دره‌ی سرد', 'برج کلاغ‌ها', 'دژ تخته‌سنگ', 'قلعهٔ رود تیره', 'دژ باد غربی']
TERRS = [
    [],
    [dict(k='forest', x0=0, y0=10, x1=5.5, y1=16), dict(k='hill', x0=10.5, y0=12, x1=16, y1=17)],
    [dict(k='hill', x0=5, y0=20, x1=11, y1=24), dict(k='forest', x0=0, y0=9, x1=4.5, y1=14)],
    [dict(k='hill', x0=1.5, y0=21, x1=6.5, y1=26), dict(k='hill', x0=9.5, y0=21, x1=14.5, y1=26), dict(k='forest', x0=6, y0=11, x1=10, y1=16)],
    [dict(k='forest', x0=10, y0=9, x1=16, y1=15), dict(k='hill', x0=0, y0=13, x1=5, y1=18)],
    [dict(k='hill', x0=6, y0=12, x1=10, y1=17)],
    [dict(k='forest', x0=3, y0=13, x1=13, y1=18), dict(k='hill', x0=11, y0=20, x1=16, y1=25)],
    [dict(k='hill', x0=0, y0=20, x1=5, y1=25), dict(k='forest', x0=11, y0=10, x1=16, y1=15), dict(k='forest', x0=0, y0=8, x1=4, y1=12)],
]
def _tpl_bandits(r):
    return _row('footman', 6.5, r.randint(7, 9), 2, 14) + _row('archer', 3.5, r.randint(2, 4), 4, 12)
def _tpl_border(r):
    return _row('footman', 7.5, r.randint(7, 9), 1.5, 14.5) + _row('spear', 5.5, r.randint(4, 6), 3, 13) + _row('archer', 2.5, r.randint(4, 6), 2.5, 13.5)
def _tpl_cav(r):
    return _row('cavalry', 7.0, r.randint(5, 7), 1.5, 14.5) + _row('footman', 5.0, r.randint(5, 7), 3, 13) + _row('archer', 2.0, r.randint(5, 7), 2, 14)
def _tpl_pike(r):
    return _row('spear', 7.5, r.randint(5, 6), 3, 13) + _row('spear', 6.3, r.randint(4, 5), 4, 12) + _row('footman', 4.8, r.randint(3, 5), 4, 12) + _row('archer', 2.5, r.randint(5, 7), 2, 14)
def _tpl_archers(r):
    return _row('footman', 7.0, r.randint(4, 6), 3, 13) + _row('spear', 6.0, r.randint(2, 3), 5, 11) + _row('archer', 3.5, r.randint(5, 6), 2, 14) + _row('archer', 2.2, r.randint(4, 5), 3, 13)
def _tpl_guard(r):
    return _row('brute', 8.0, r.randint(4, 6), 3, 13) + _row('footman', 6.5, r.randint(5, 7), 2, 14) + _row('spear', 5.0, r.randint(2, 3), 5, 11) + _row('archer', 2.5, r.randint(4, 6), 2, 14)
def _tpl_warlord(r):
    return (_row('brute', 8.0, r.randint(4, 5), 2.5, 13.5) + _row('footman', 6.5, r.randint(6, 7), 1.5, 14.5) + _row('spear', 5.0, r.randint(3, 4), 4, 12)
            + _row('archer', 2.5, r.randint(5, 6), 2, 14) + _row('cavalry', 4.0, r.randint(2, 3), 2, 14) + _row('hero', 3.2, 1))
TPL = {
    'bandits': (_tpl_bandits, ['راهزنان', 'غارتگران', 'تبهکاران مسلح'], 'گروهی کم‌انضباط که کاروان‌ها را می‌چاپند.'),
    'border': (_tpl_border, ['سپاه مرزی', 'یاغیان مسلح', 'سپاه خشمگین'], 'سپاهی منظم از پیاده، نیزه‌دار و کماندار.'),
    'cav': (_tpl_cav, ['سواران سیاه‌دل', 'غارتگران اسب‌سوار', 'یورش سواران'], 'سواره‌نظام سنگین با کمانداران پشت صف؛ نیزه‌دار و جناح‌زنی را فراموش نکن.'),
    'pike': (_tpl_pike, ['دیوار نیزه', 'صف آهنین', 'جنگجویان نیزه‌دار'], 'دیواری از نیزه که سوارکار را خرد می‌کند؛ کمانداران پشتش هستند.'),
    'archers': (_tpl_archers, ['باران تیر', 'کمانداران ماهر', 'تیراندازان جنگل'], 'کمانداران فراوان و پیاده‌نظامی کم؛ زود به آن‌ها برس.'),
    'guard': (_tpl_guard, ['نگهبانان آهنین', 'گارد زره‌پوش', 'پاسداران سنگی'], 'نگهبانان زره‌پوشی که تیر را تقریباً حس نمی‌کنند.'),
    'warlord': (_tpl_warlord, ['لشکر سردار جنگی', 'سپاه سنگ‌سیاه', 'لشکر خون‌آشام'], 'لشکر کامل یک سردار جنگی با نگهبان، سوار و کماندار.'),
}
TIER_TPL = {'easy': ['bandits', 'border'], 'medium': ['border', 'pike', 'archers'], 'hard': ['cav', 'pike', 'archers', 'guard'], 'brutal': ['guard', 'warlord', 'cav']}
# ضریب سختی تنظیم‌شدهٔ هر (الگو، رده)؛ با شبیه‌سازی کالیبره شده
CAL = {('bandits', 'easy'): (2.59, 2.383), ('border', 'easy'): (1.63, 1.5), ('border', 'medium'): (1.81, 1.665), ('pike', 'medium'): (1.57, 1.444), ('archers', 'medium'): (1.91, 1.757), ('cav', 'hard'): (2.07, 1.904), ('pike', 'hard'): (1.68, 1.546), ('archers', 'hard'): (2.06, 1.895), ('guard', 'hard'): (1.69, 1.555), ('guard', 'brutal'): (1.95, 1.794), ('warlord', 'brutal'): (1.5, 1.38), ('cav', 'brutal'): (2.4, 2.208)}


def _siege_statics(variant):
    f = {'small': 0.8, 'castle': 1.0, 'fortress': 1.3}[variant]
    st = []
    for cx in range(W):
        if cx in (7, 8): continue
        if cx in (0, 15): st.append(dict(t='tower', x=cx + 0.5, y=WALL_Y, hp=int(520 * f)))
        else: st.append(dict(t='wall', x=cx + 0.5, y=WALL_Y, hp=int(300 * f)))
    st.append(dict(t='gate', x=8.0, y=WALL_Y, hp=int(450 * f)))
    st.append(dict(t='keep', x=8.0, y=2.0, hp=int(700 * f)))
    return st
def _siege_enemy(variant, r):
    if variant == 'small':
        return _row('footman', 5.0, 5, 4, 12) + _row('spear', 4.2, 3, 5, 11) + _row('archer', 6.4, 4, 2, 14)
    if variant == 'castle':
        return _row('footman', 5.0, 6, 4, 12) + _row('spear', 4.2, 4, 5, 11) + _row('archer', 6.4, 6, 1.5, 14.5) + _row('brute', 3.6, 2, 6, 10)
    return _row('footman', 5.0, 7, 3.5, 12.5) + _row('spear', 4.2, 4, 5, 11) + _row('archer', 6.4, 7, 1.5, 14.5) + _row('brute', 3.6, 4, 5, 11) + _row('hero', 3.0, 1)
SIEGE_MULT = {'small': (1.0, 1.0), 'castle': (1.0, 1.0), 'fortress': (1.0, 1.0)}


def gen_missions(day):
    r = random.Random(day.toordinal() * 7919 + 17)
    out = []
    for i, tier in enumerate(TIERS):
        key = 'm%d' % (i + 1)
        honor, coins = REWARD[tier]
        if tier == 'siege':
            variant = r.choice(['small', 'castle', 'fortress'])
            terr = r.choice([[], [dict(k='hill', x0=4, y0=21, x1=12, y1=26)], [dict(k='hill', x0=0, y0=20, x1=6, y1=25)]])
            name = r.choice(CASTLES)
            out.append(dict(key=key, diff=tier, siege=True, title='محاصرهٔ ' + name, honor=honor, coins=coins,
                            desc={'small': 'دژی کوچک با دیوار کوتاه؛ قوچ را به دروازه برسان.', 'castle': 'قلعه‌ای استوار با برج و نگهبان؛ دروازه یا دیوار را بشکن و دژ را بگیر.', 'fortress': 'دژی بزرگ با دیوار ضخیم و سردار؛ منجنیق‌ها را از تیر دور نگه دار.'}[variant],
                            mult=SIEGE_MULT_CAL.get(variant, (1.0, 1.0)), enemy=_siege_enemy(variant, r), statics=_siege_statics(variant), terrain=terr, variant=variant))
            continue
        tk = r.choice(TIER_TPL[tier])
        fn, kinds, d = TPL[tk]
        place = r.choice(PLACES)
        title = '%s %s' % (r.choice(kinds), place if tk != 'border' else r.choice(LORDS)) if tk in ('border', 'warlord') else '%s %s' % (r.choice(kinds), place)
        terr = r.choice(TERRS)
        out.append(dict(key=key, diff=tier, siege=False, title=title, honor=honor, coins=coins, desc=d, mult=CAL.get((tk, tier), (1.0, 1.0)),
                        enemy=fn(r), statics=[], terrain=terr, tpl=tk))
    return out


SIEGE_MULT_CAL = {'small': (2.58, 2.374), 'castle': (1.79, 1.647), 'fortress': (1.39, 1.279)}


def validate(form, stances, army=None):
    army = army or ARMY
    if not isinstance(form, list) or len(form) > 48: return None
    cnt = {}; cells = set(); out = []
    for f in form:
        if not isinstance(f, dict): return None
        t = f.get('t')
        try: x = int(f.get('x')); y = int(f.get('y'))
        except Exception: return None
        if t not in army: return None
        if not (0 <= x < W and DEPLOY_Y0 <= y < H): return None
        if (x, y) in cells: return None
        cells.add((x, y)); cnt[t] = cnt.get(t, 0) + 1
        if cnt[t] > army[t]: return None
        out.append((t, x + 0.5, y + 0.5))
    if not out: return None
    st = {}
    if isinstance(stances, dict):
        for k, v in stances.items():
            if k in army and v in ORDERS.get(k, ()): st[k] = v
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

    def army_of(lv, siege=False):
        a = dict(ARMY)
        a['footman'] += 2 * lv.get('levy', 0); a['spear'] += lv.get('levy', 0); a['archer'] += lv.get('levy', 0); a['cavalry'] += lv.get('stable', 0)
        if siege:
            e = lv.get('engineer', 0)
            a['ram'] = 1 + (1 if e >= 2 else 0) + (1 if e >= 4 else 0); a['catapult'] = 2 + e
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
        for m in gen_missions(day):
            d = done.get(m['key'])
            ms.append({'key': m['key'], 'diff': m['diff'], 'dtxt': TIER_FA[m['diff']], 'siege': m['siege'], 'title': m['title'], 'desc': m['desc'], 'honor': m['honor'], 'coins': m['coins'],
                       'enemy': [{'t': t, 'x': round(x, 2), 'y': round(y, 2)} for t, x, y in m['enemy']], 'terrain': m['terrain'],
                       'statics': [{'t': s['t'], 'x': s['x'], 'y': s['y'], 'hp': s.get('hp', STATIC[s['t']][0])} for s in m['statics']],
                       'done': bool(d), 'stars': int(d['stars']) if d else 0})
        ups = [{'key': k2, 'name': v['name'], 'desc': v['desc'], 'lv': lv.get(k2, 0), 'max': len(v['costs']),
                'cost': v['costs'][lv.get(k2, 0)] if lv.get(k2, 0) < len(v['costs']) else None} for k2, v in UPG.items()]
        return ok({'ok': True, 'w': W, 'h': H, 'deploy_y0': DEPLOY_Y0, 'army': army_of(lv), 'siege_army': army_of(lv, True), 'hero_mult': hero_mult(kp),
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
        now = time.time()
        if now - last.get(p['id'], 0) < 3: return err('too_fast', 429)
        async with request.app['db'].acquire() as conn:
            kp, day, k = await ctx(conn, p['id'])
            if not k: return err('not_a_knight', 403)
            hm = hero_mult(kp); lv = await levels(conn, p['id'])
        m = {x['key']: x for x in gen_missions(day)}.get(str(d.get('mission')))
        if not m: return err('invalid_request', 400)
        v = validate(d.get('formation'), d.get('stances'), army_of(lv, m['siege']))
        if not v: return err('invalid_request', 400)
        last[p['id']] = now
        pu, st = v
        seed = random.SystemRandom().randrange(1 << 30)
        loop = asyncio.get_event_loop()
        res, surv, tot, meta, frames, events = await loop.run_in_executor(None, simulate, pu, m['enemy'], hm, m['mult'], st, seed, m['terrain'], buffs_of(lv), m['statics'])
        win = res == 'win'
        frac = surv / max(1, tot)
        stars = (3 if frac >= 0.8 else 2 if frac >= 0.5 else 1) if win else 0
        reward = None
        if win:
            async with request.app['db'].acquire() as conn:
                async with conn.transaction():
                    kp2, day2, k = await ctx(conn, p['id'])
                    if not await conn.fetchval("SELECT 1 FROM knight_war_done WHERE player_id=$1 AND day=$2 AND mission_key=$3", p['id'], day2, m['key']):
                        gh = int(round(m['honor'] * STAR_MULT[stars])); gc = int(round(m['coins'] * STAR_MULT[stars]))
                        await conn.execute("INSERT INTO knight_war_done(player_id, day, mission_key, stars, honor, coins) VALUES($1,$2,$3,$4,$5,$6)", p['id'], day2, m['key'], stars, gh, gc)
                        await conn.execute("UPDATE knight_profiles SET honor=honor+$2, coins=coins+$3 WHERE player_id=$1", p['id'], gh, gc)
                        reward = {'honor': gh, 'coins': gc}
        return ok({'ok': True, 'win': win, 'stars': stars, 'survivors': surv, 'total': tot, 'reward': reward,
                   'replay': {'units': meta, 'frames': frames, 'events': events, 'dt': DT * 2}})

    app.router.add_get('/api/knightwar/state', state)
    app.router.add_post('/api/knightwar/battle', battle)
    app.router.add_post('/api/knightwar/upgrade', upgrade)
