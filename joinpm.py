# -*- coding: utf-8 -*-
"""joinpm: کمک به ادمین برای رفتن به پیوی درخواست‌دهنده (از پنل درخواست‌های ورود)."""
import html, logging
from aiohttp import web
import groupchats as g

log = logging.getLogger("joinpm")
CACHE = {}

async def info(tg):
    if tg in CACHE: return CACHE[tg]
    out = {'username': None, 'name': None}
    try:
        ch = await g.S['bot'].get_chat(int(tg))
        out = {'username': getattr(ch, 'username', None), 'name': ' '.join(x for x in (getattr(ch, 'first_name', None), getattr(ch, 'last_name', None)) if x) or None}
    except Exception as e:
        log.info('get_chat %s: %r', tg, e)
    CACHE[tg] = out
    return out

def add_routes(app, require_super_admin):
    async def tginfo(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        try: tg = int(request.match_info['tg'])
        except Exception: return web.json_response({'ok': False, 'error': 'invalid_request'}, status=400)
        d = await info(tg)
        return web.json_response({'ok': True, 'username': d['username'], 'name': d['name']})

    async def tgpm(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        try: tg = int(request.match_info['tg'])
        except Exception: return web.json_response({'ok': False, 'error': 'invalid_request'}, status=400)
        d = await info(tg)
        label = d['name'] or ('@' + d['username'] if d['username'] else 'کاربر %s' % tg)
        link = 'https://t.me/%s' % d['username'] if d['username'] else 'tg://user?id=%s' % tg
        try:
            await g.S['bot'].send_message(int(admin['telegram_id']), '💬 برای رفتن به پیوی <a href="%s">%s</a> روی نامش بزن.\n(آیدی: <code>%s</code>)' % (link, html.escape(label), tg), parse_mode='HTML')
        except Exception as e:
            log.warning('pm link: %r', e); return web.json_response({'ok': False, 'error': 'send_failed'}, status=502)
        return web.json_response({'ok': True})

    app.router.add_get('/api/admin/tg-info/{tg}', tginfo)
    app.router.add_post('/api/admin/tg-pm/{tg}', tgpm)
