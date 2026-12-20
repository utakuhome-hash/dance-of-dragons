# -*- coding: utf-8 -*-
"""extras: شایعه‌ی روز، خلاصه‌ی هفتگی، یادآور غیرفعال‌ها، آزادسازی کرکتر حساب‌های مسدود، API تب کرکترها در پنل."""
import asyncio, datetime, html, logging, random, re
from aiohttp import web
import groupchats as g

log = logging.getLogger("extras")
TZ = datetime.timezone(datetime.timedelta(hours=3, minutes=30))
WS_KEY = 'westeros'
S = {'task': None, 'last_rumor': {}}
_ready = {'ok': False}
FA = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
def fa(n): return str(n).translate(FA)
def now(): return datetime.datetime.now(TZ)

DDL = ["CREATE TABLE IF NOT EXISTS game_state(k TEXT PRIMARY KEY, v TEXT)",
       "CREATE TABLE IF NOT EXISTS extras_remind(player_id BIGINT PRIMARY KEY, sent_at TIMESTAMPTZ, n INT DEFAULT 0)"]

async def ensure(c):
    if _ready['ok']: return
    for q in DDL: await c.execute(q)
    _ready['ok'] = True

async def get_state(c, k): return await c.fetchval("SELECT v FROM game_state WHERE k=$1", k)
async def set_state(c, k, v): await c.execute("INSERT INTO game_state(k,v) VALUES($1,$2) ON CONFLICT (k) DO UPDATE SET v=$2", k, v)

# ---------- rumors ----------
RUM = [
 '{a} را شبی دیده‌اند که پنهانی با {b} در کنار آتش زمزمه می‌کرد؛ می‌گویند پای یک معامله در میان است.',
 'کلاغ‌ها خبر آورده‌اند که {a} سه شب است خواب ندارد، چون {b} قرضی را پس نداده.',
 'در میخانه می‌گویند {a} جامِ شرابِ {b} را عوض کرده بود… و کسی نفهمید که چرا.',
 'شنیده‌ام {a} در دل شب نامه‌ای مُهرشده برای {b} فرستاده؛ محتوایش را فقط مرغ عشق می‌داند.',
 'می‌گویند {a} پشت سرِ {b} شرط بسته که تا آخر ماه حتی یک دوئل را نمی‌بازد.',
 'گفته‌اند {a} در انبارِ شراب با {b} گیر افتاده و تا صبح راهِ خروج را پیدا نکرده‌اند.',
 'نجوا شده که {a} تاجِ جعلی‌ای سفارش داده تا در ضیافتِ بعدی جلوی {b} خودنمایی کند.',
 'خدمتکاران قسم می‌خورند {a} را دیده‌اند که اسبِ {b} را دزدکی سوار شده و پشتِ باروها گم شده.',
 'می‌گویند {a} راز بزرگی از {b} می‌داند، اما قیمتش یک خمره شراب دورنی است.',
 'در تالار پچ‌پچ است که {a} می‌خواهد {b} را به دوئلِ نیزه بکشاند، فقط برای اینکه ثابت کند شجاع‌تر است.',
 '{a} دیشب در بیشه‌زار با شمشیری چوبی تمرین می‌کرد و {b} از پشتِ بوته‌ها می‌خندید.',
 'شایعه است که {a} و {b} پنهانی بر سرِ یک تکه نانِ عسلی قهر کرده‌اند و هنوز آشتی نکرده‌اند.',
 'پرنده‌ی کوچکی در گوشم گفت {a} می‌خواهد در جشنِ آینده لباسی بپوشد که {b} را شرمنده کند.',
 'می‌گویند {a} وصیت‌نامه‌اش را نوشته و تمام میراثش را به {b} بخشیده؛ فقط به شرطی که بخندد.',
 'کسی {a} را دیده که شب‌هنگام کنار دروازه، گنجی را دفن می‌کرد و {b} نقشه‌اش را کش رفت.',
 'ساقیِ قصر قسم می‌خورد که {a} و {b} امشب با هم در مسابقه‌ی نوشیدن شرکت می‌کنند.',
 'خبر رسیده که {a} از ترسِ ازدها زیرِ تختِ {b} پنهان شده بود. {b} هنوز نمی‌داند!',
 'گفته می‌شود {a} در خفا آواز می‌خواند و {b} تنها کسی است که صدایش را شنیده.',
]
RUM3 = [
 'سه نفر در تالار پیچ‌پیچ‌کنان دیده شدند: {a}، {b} و {c}. می‌گویند توطئه‌ای در راه است… یا شاید فقط شامِ مفصل.',
 '{a} به {b} و {c} قول داده که فردا همه‌چیز را فاش کند؛ هنوز معلوم نیست چه چیزی.',
]
async def persona_names(c, k=3):
    rows = await c.fetch("SELECT hon, first_fa FROM chat_personas_tg ORDER BY random() LIMIT $1", k)
    return ['%s %s' % (r['hon'], r['first_fa']) for r in rows]

async def make_rumor(c):
    names = await persona_names(c, 3)
    if len(names) < 2: return None
    if len(names) >= 3 and random.random() < 0.2:
        a, b, cc = [html.escape(x) for x in names]
        t = random.choice(RUM3).format(a='<b>%s</b>' % a, b='<b>%s</b>' % b, c='<b>%s</b>' % cc)
    else:
        a, b = [html.escape(x) for x in names[:2]]
        t = random.choice(RUM).format(a='<b>%s</b>' % a, b='<b>%s</b>' % b)
    return '🗣 <b>شایعه‌ی روز</b>\n\n' + t + '\n\n<i>(شایعه است؛ حقیقت ندارد… شاید.)</i>'

async def ws_chat(c):
    return await c.fetchval("SELECT chat_id FROM chat_groups WHERE key=$1 AND chat_id IS NOT NULL", WS_KEY)

async def send(cid, text):
    return await g.S['bot'].send_message(cid, text, parse_mode='HTML')

# ---------- weekly ----------
async def weekly_text(c):
    d7 = now() - datetime.timedelta(days=7)
    duels = await c.fetchval("SELECT COUNT(*) FROM chat_duels WHERE status='done' AND created_at > $1", d7) or 0
    sealed = await c.fetchval("SELECT COUNT(*) FROM chat_oaths WHERE status='sealed' AND created_at > $1", d7) or 0
    broken = await c.fetchval("SELECT COUNT(*) FROM chat_oaths WHERE status='broken' AND created_at > $1", d7) or 0
    newp = await c.fetchval("SELECT COUNT(*) FROM chat_personas_tg WHERE created_at > $1", d7) or 0
    top = await c.fetch("""SELECT pe.name_fa, SUM(s.points) pts FROM game_scores2 s JOIN chat_personas_tg pe ON pe.tg=s.tg
                           WHERE s.day > $1 GROUP BY pe.name_fa ORDER BY pts DESC LIMIT 3""", (now() - datetime.timedelta(days=7)).date())
    t = '📜 <b>تاریخ‌نگارِ هفته</b>\n\n'
    t += '⚔️ دوئل‌های برگزارشده: %s\n🕯 سوگندِ مُهرشده: %s • سوگندِ شکسته: %s\n🎭 هویت‌های تازه‌ی وستروسی: %s\n' % (fa(duels), fa(sealed), fa(broken), fa(newp))
    if top:
        M = ['🥇', '🥈', '🥉']
        t += '\n🏆 <b>برترینِ بازی‌های هفته</b>\n' + '\n'.join('%s %s — %s امتیاز' % (M[i], html.escape(r['name_fa']), fa(r['pts'])) for i, r in enumerate(top))
        t += '\n\n👑 «%s» نامش را در تاریخِ این هفته نوشت.' % html.escape(top[0]['name_fa'])
    else:
        t += '\nاین هفته کسی در بازی‌ها امتیازی نگرفت؛ هفته‌ی آینده فرصتِ تازه است!'
    return t

# ---------- inactive ----------
REM = [
 '🕯 {hon} {name}، تالارِ {house} بی‌تو سرد است. سرزمین چشم به راهِ توست؛ سری بزن.',
 '🦅 کلاغی از دانسکندیل تا دستِ تو آمد: «{hon} {name}، نقشه‌ها منتظرِ فرمانِ توست.»',
 '⚔️ {hon} {name}، دشمنان از غیبتِ تو بی‌خبر نیستند. به بازی برگرد!',
 '📜 نامه‌ای برای {hon} {name}: خزانه، لشکر و رعیت منتظرند. مدتی است که ندیده‌ایمت.',
]
async def remind_inactive(c):
    rows = await c.fetch("""
        SELECT p.id, p.telegram_id, p.username, h.name AS house_name,
               COALESCE((SELECT MAX(COALESCE(s.last_seen_at, s.created_at)) FROM player_sessions s WHERE s.player_id=p.id), TIMESTAMPTZ 'epoch') AS last_act,
               r.sent_at, COALESCE(r.n, 0) AS n
        FROM players p JOIN houses h ON h.id=p.house_id LEFT JOIN extras_remind r ON r.player_id=p.id
        WHERE p.is_active AND p.telegram_id IS NOT NULL""")
    sent = 0
    cut = now() - datetime.timedelta(days=3)
    for r in rows:
        if sent >= 20: break
        la = r['last_act']
        if la == datetime.datetime(1970, 1, 1, tzinfo=la.tzinfo) or la > cut: continue
        n = r['n']
        if r['sent_at'] and la > r['sent_at']: n = 0
        if n >= 3: continue
        if r['sent_at'] and (now() - r['sent_at']) < datetime.timedelta(days=5): continue
        ch = None
        try: ch = await g.char_name(c, r['id'], r['username'])
        except Exception: pass
        import charvoice
        hon, name = 'فرمانروا', r['username'] or ''
        if ch:
            try: pr = charvoice.profile_for(ch); hon, name = pr['hon'], pr['name']
            except Exception: pass
        try:
            await g.S['bot'].send_message(int(r['telegram_id']), random.choice(REM).format(hon=hon, name=html.escape(name), house=html.escape(r['house_name'] or '')), parse_mode='HTML')
        except Exception as e:
            log.info('remind fail %s: %r', r['id'], e)
        await c.execute("INSERT INTO extras_remind(player_id,sent_at,n) VALUES($1,NOW(),$2) ON CONFLICT (player_id) DO UPDATE SET sent_at=NOW(), n=$2",
                        r['id'], n + 1)
        sent += 1; await asyncio.sleep(0.5)
    return sent

async def free_banned(c):
    n = await c.fetchval("SELECT COUNT(*) FROM character_profiles WHERE owner_player_id IN (SELECT id FROM players WHERE NOT is_active)") or 0
    if n:
        await c.execute("UPDATE character_profiles SET owner_player_id=NULL, updated_at=NOW() WHERE owner_player_id IN (SELECT id FROM players WHERE NOT is_active)")
    try: await c.execute("DELETE FROM join_requests WHERE player_id IN (SELECT id FROM players WHERE NOT is_active) AND status='pending'")
    except Exception: pass
    return n

# ---------- scheduler ----------
async def tick():
    t = now(); p = await g.pool()
    async with p.acquire() as c:
        await ensure(c)
        if t.minute % 10 == 0 or True:
            try:
                n = await free_banned(c)
                if n: log.info('freed %s characters of banned players', n)
            except Exception as e: log.warning('free: %r', e)
        cid = await ws_chat(c)
        day = str(t.date())
        if cid and t.hour >= 20 and await get_state(c, 'rumor_day') != day:
            await set_state(c, 'rumor_day', day)
            txt = await make_rumor(c)
            if txt: await send(cid, txt)
        wk = '%s-%s' % t.isocalendar()[:2]
        if cid and t.weekday() == 4 and t.hour >= 21 and await get_state(c, 'weekly_week') != wk:
            await set_state(c, 'weekly_week', wk)
            await send(cid, await weekly_text(c))
        if 12 <= t.hour < 20 and await get_state(c, 'remind_day') != day:
            await set_state(c, 'remind_day', day)
            k = await remind_inactive(c)
            log.info('reminded %s inactive players', k)

async def loop():
    while True:
        await asyncio.sleep(60)
        try: await tick()
        except Exception as e: log.warning('extras tick: %r', e)

def start_sched():
    if S['task'] and not S['task'].done(): return
    try: S['task'] = asyncio.get_running_loop().create_task(loop())
    except RuntimeError: S['task'] = None

def register(r):
    from aiogram import F
    from aiogram.filters import Command
    import groupchats2 as _g2

    async def in_ws(m):
        if m.chat.type == 'private': return False
        p = await g.pool()
        async with p.acquire() as c: return (await _g2.bound_map(c)).get(m.chat.id) == WS_KEY

    async def mw(handler, m, data):
        start_sched()
        return await handler(m, data)
    r.message.outer_middleware(mw)
    start_sched()

    async def rumor(m):
        if not await in_ws(m): return
        k = m.chat.id; tt = datetime.datetime.now().timestamp()
        if tt - S['last_rumor'].get(k, 0) < 300: return await m.reply('کلاغ‌ها هنوز خسته‌اند؛ چند دقیقه‌ی دیگر.')
        p = await g.pool()
        async with p.acquire() as c: txt = await make_rumor(c)
        if not txt: return await m.reply('هنوز کم‌کسی هویتِ وستروسی گرفته؛ با /character شروع کنید.')
        S['last_rumor'][k] = tt
        await m.answer(txt, parse_mode='HTML')
    r.message.register(rumor, Command('rumor'))
    r.message.register(rumor, F.text == 'شایعه')
    async def weekly(m):
        if not await in_ws(m): return
        p = await g.pool()
        async with p.acquire() as c: await ensure(c); txt = await weekly_text(c)
        await m.answer(txt, parse_mode='HTML')
    r.message.register(weekly, Command('week'))
    r.message.register(weekly, F.text == 'هفته')

# ---------- admin API ----------
_T = ('lord', 'lady', 'ser', 'king', 'queen', 'prince', 'princess', 'maester', 'septon', 'septa', 'the')
def _key(name):
    n = str(name or ''); e = n.split('|')[-1].strip() if '|' in n else n.strip()
    if not re.search(r'[A-Za-z]', e) or re.search(r'[\u0600-\u06FF]', e): return None
    w = [x for x in re.sub(r'[^a-z ]', ' ', e.lower()).split() if x]
    while len(w) > 1 and w[0] in _T: w = w[1:]
    return ' '.join(w) or None

def add_routes(app, require_super_admin):
    async def chars(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        q = (request.query.get('q') or '').strip().lower(); f = request.query.get('f') or 'all'
        async with request.app['db'].acquire() as c:
            rows = await c.fetch("""SELECT cp.id, cp.character_name, cp.gender, cp.house, cp.owner_player_id, pl.username AS owner
                                    FROM character_profiles cp LEFT JOIN players pl ON pl.id=cp.owner_player_id ORDER BY cp.id""")
        cnt = {}
        for r in rows:
            k = _key(r['character_name'])
            if k: cnt[k] = cnt.get(k, 0) + 1
        out = []
        for r in rows:
            k = _key(r['character_name']); dup = bool(k and cnt.get(k, 0) > 1)
            if q and q not in str(r['character_name']).lower(): continue
            if f == 'free' and r['owner_player_id'] is not None: continue
            if f == 'owned' and r['owner_player_id'] is None: continue
            if f == 'dup' and not dup: continue
            if f == 'hidden' and r['house'] != 'مخفی': continue
            out.append({'id': r['id'], 'name': r['character_name'], 'gender': r['gender'], 'house': r['house'], 'owner': r['owner'], 'dup': dup})
        return web.json_response({'ok': True, 'total': len(out), 'chars': out[:150]})

    async def act(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        try:
            cid = int(request.match_info['cid']); d = await request.json(); a = d.get('action'); v = str(d.get('value') or '').strip()
        except Exception: return web.json_response({'ok': False, 'error': 'invalid_request'}, status=400)
        async with request.app['db'].acquire() as c:
            row = await c.fetchrow("SELECT id, owner_player_id FROM character_profiles WHERE id=$1", cid)
            if not row: return web.json_response({'ok': False, 'error': 'not_found'}, status=404)
            if a == 'free':
                await c.execute("UPDATE character_profiles SET owner_player_id=NULL, updated_at=NOW() WHERE id=$1", cid)
            elif a == 'hide':
                if row['owner_player_id'] is not None: return web.json_response({'ok': False, 'error': 'owned'}, status=409)
                await c.execute("UPDATE character_profiles SET house='مخفی', updated_at=NOW() WHERE id=$1", cid)
            elif a == 'house' and v:
                await c.execute("UPDATE character_profiles SET house=$2, updated_at=NOW() WHERE id=$1", cid, v)
            elif a == 'gender' and v in ('male', 'female'):
                await c.execute("UPDATE character_profiles SET gender=$2, updated_at=NOW() WHERE id=$1", cid, v)
            elif a == 'rename' and v:
                try: await c.execute("UPDATE character_profiles SET character_name=$2, updated_at=NOW() WHERE id=$1", cid, v)
                except Exception: return web.json_response({'ok': False, 'error': 'name_exists'}, status=409)
            else: return web.json_response({'ok': False, 'error': 'invalid_request'}, status=400)
        return web.json_response({'ok': True})

    app.router.add_get('/api/admin/chars', chars)
    app.router.add_post('/api/admin/chars/{cid}', act)
