# -*- coding: utf-8 -*-
"""Region music for the mini-app. Order: admin override (/musicset) -> game region map -> extended vassal list -> default track."""
import os, re
from aiohttp import web

def nz(s): return str(s or '').replace('\u200c', '').replace(' ', '').replace('ي', 'ی').replace('ك', 'ک').lower()

_V = {
 'north': 'استارک کارستارک کارستارک‌ها داستین آمبر امبر بولتون مندرلی مانداری مورمونت گلاور ریید رید هورنوود سروین کروین تالهارت ریسول ریزول فلینت امبر اومر',
 'vale': 'آرین رویس کوربری وینوود واینوود ردفورت بلمور هانتر تمپلتون گرافتون ایری',
 'iron': 'گریجوی هارلاو گودبروتر بلک‌تاید بلکتاید دروم بوتلی ساندرلی استون‌هاوس وینچ',
 'river': 'تالی فری برکن بلک‌وود بلکوود پایپر ونس دری وینت موتون اسمال‌وود اسمالوود مالیستر',
 'west': 'لنیستر کراکهال لفورد مارباند کلیگان پین وسترلینگ براکس بنفورت راین تاربک پرستر سویفت سرت',
 'crown': 'تارگرین تارگریان سیلتیگار ولاریون دارکلین ماسی روزبی استوکورث بار‌امون هیفورد استانتون',
 'storm': 'بارثیون براثیون باراتیون کارون فل سوان دوندارین سلمی تارث استرمونت پنروز ارول گرندیسون باکلر کافرن موریگن',
 'reach': 'تایرل ردواین های‌تاور هایتاور تارلی فلورنت اوک‌هارت اوکهارت پیک رووان روآن کاسول فوتلی آمبروز بیزبری کاستین بولور کوی کرین فاسوی گریس‌فورد گریم هانت مولندور مریودر',
 'dorne': 'مارتل مارتل‌ها دین یرونوود آیرون‌وود آلیرین فاولر دین کورگیل اولر سانتاگار جوردین بلکمونت گارگالن تولند منوودی ویت',
}
EXT = {}
for _k, _v in _V.items():
    for _n in _v.split(): EXT[nz(_n)] = _k

def resolve_region(house_name, game_region_fn=None, override=None):
    if override: return override
    r = None
    try: r = game_region_fn(house_name) if game_region_fn else None
    except Exception: r = None
    if r and not str(r).startswith('essos'): return r
    return EXT.get(nz(house_name))

DDL = "CREATE TABLE IF NOT EXISTS music_map(house_id BIGINT PRIMARY KEY, region TEXT)"

def add_routes(app, get_player, base_dir):
    mdir = os.path.join(str(base_dir), 'static', 'music')

    def tracks():
        try: return {f[:-4]: f for f in os.listdir(mdir) if f.endswith('.mp3')}
        except Exception: return {}

    async def me(request):
        player = await get_player(request)
        if not player: return web.json_response({'error': 'unauthorized'}, status=401)
        t = tracks()
        if not t: return web.json_response({'url': None})
        region = None
        try:
            import groupchats as gc
            pool = request.app.get('db')
            async with pool.acquire() as c:
                await c.execute(DDL)
                row = await c.fetchrow("SELECT h.id, h.name FROM players p JOIN houses h ON h.id=p.house_id WHERE p.id=$1", player['id'])
                if row:
                    ov = await c.fetchval("SELECT region FROM music_map WHERE house_id=$1", row['id'])
                    region = resolve_region(row['name'], gc.S['region'], ov)
        except Exception: region = None
        key = region if region in t else ('crown' if 'crown' in t else sorted(t)[0])
        try: v = int(os.path.getmtime(os.path.join(mdir, t[key])))
        except Exception: v = 0
        return web.json_response({'url': '/music/%s?v=%s' % (t[key], v), 'region': key})

    async def serve(request):
        name = request.match_info['name']
        if not re.fullmatch(r'[a-z_]+\.mp3', name): raise web.HTTPNotFound()
        path = os.path.join(mdir, name)
        if not os.path.isfile(path): raise web.HTTPNotFound()
        return web.FileResponse(path, headers={'Content-Type': 'audio/mpeg', 'Cache-Control': 'public, max-age=86400'})

    app.router.add_get('/api/music/me', me)
    app.router.add_get('/music/{name}', serve)

def register(r):
    """bot commands for super admins: /musicmap, /musicset <house> = <region>"""
    from aiogram.filters import Command, CommandObject
    from aiogram.types import Message
    import groupchats as g

    async def adm(m, c): return await g.is_admin(c, m.from_user.id)

    @r.message(Command('musicmap'))
    async def musicmap(m: Message):
        p = await g.pool()
        async with p.acquire() as c:
            if not await adm(m, c): return
            await c.execute(DDL)
            rows = await c.fetch("SELECT h.id, h.name, mm.region AS ov FROM houses h LEFT JOIN music_map mm ON mm.house_id=h.id ORDER BY h.name")
        lines = []
        for h in rows:
            reg = resolve_region(h['name'], g.S['region'], h['ov'])
            lines.append('%s %s ← %s%s' % ('✅' if reg else '❓', h['name'], g.REGION_FA.get(reg, reg) if reg else 'پیش‌فرض (تاج)', ' (دستی)' if h['ov'] else ''))
        txt = 'نقشهٔ موزیک خاندان‌ها:\n' + '\n'.join(lines) + '\n\nبرای تنظیم: /musicset نام خاندان = اقلیم\nمثال: /musicset فلاور = ریچ'
        for i in range(0, len(txt), 3800): await m.answer(txt[i:i + 3800])

    @r.message(Command('musicset'))
    async def musicset(m: Message, command: CommandObject):
        a = command.args or ''
        if '=' not in a: return await m.reply('شکل درست: /musicset نام خاندان = اقلیم')
        hn, rg = [x.strip() for x in a.split('=', 1)]
        key = None
        for k, names in g.REGION_ALIAS.items():
            if nz(rg) in {nz(x) for x in names} or nz(rg) == nz(g.REGION_FA[k]): key = k; break
        p = await g.pool()
        async with p.acquire() as c:
            if not await adm(m, c): return
            await c.execute(DDL)
            if not key: return await m.reply('اقلیم را نشناختم. مثال: شمال، ریچ، دورن، جزایر آهنی، ...')
            hs = [h for h in await c.fetch("SELECT id, name FROM houses") if nz(hn) and nz(hn) in nz(h['name'])]
            if len(hs) != 1: return await m.reply('خاندان پیدا نشد یا چندمعنایی است (%d مورد). /musicmap را ببین.' % len(hs))
            await c.execute("INSERT INTO music_map(house_id, region) VALUES($1,$2) ON CONFLICT (house_id) DO UPDATE SET region=$2", hs[0]['id'], key)
        await m.reply('🎵 موزیک خاندان %s از این پس: %s' % (hs[0]['name'], g.REGION_FA.get(key, key)))
