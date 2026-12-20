# -*- coding: utf-8 -*-
"""Separate admin panel: serves /admin and a few chat-control APIs. Added to main.py by royal_chats.py."""
import logging
from pathlib import Path
from aiohttp import web
import groupchats as g

log = logging.getLogger("adminpanel")

def add_routes(app, require_super_admin, base_dir):
    page_file = Path(base_dir) / 'static' / 'admin.html'

    async def page(request):
        return web.FileResponse(page_file, headers={'Cache-Control': 'no-cache, max-age=0', 'Content-Type': 'text/html; charset=utf-8'})

    async def chats(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        async with request.app['db'].acquire() as c:
            await g.ensure_tables()
            players = await g.load_players(c)
            guests = [dict(x) for x in await c.fetch("SELECT player_id, house_id FROM chat_guests")]
            desired = g.compute_desired(players, guests)
            houses = {str(h['id']): h['name'] for h in await c.fetch("SELECT id, name FROM houses")}
            bound = {x['key']: dict(x) for x in await c.fetch("SELECT key, title, chat_id FROM chat_groups")}
            stat = {}
            for r in await c.fetch("SELECT group_key, status, COUNT(*) n FROM chat_members GROUP BY group_key, status"):
                stat.setdefault(r['group_key'], {})[r['status']] = r['n']
        out = []
        for k in sorted(set(desired) | set(bound)):
            kind, _, ref = k.partition(':')
            title = 'تالار وستروس' if k == 'westeros' else (houses.get(ref, ref) if kind == 'house' else g.REGION_FA.get(ref, ref) if kind == 'region' else ref)
            st = stat.get(k, {})
            out.append({'key': k, 'kind': {'house': '🏠 خاندان', 'region': '🗺 اقلیم', 'castle': '🏰 قلعه', 'westeros': '🌍 همگانی'}.get(kind or k, kind),
                        'title': title, 'eligible': len(desired.get(k, ())), 'bound': bool(k in bound and bound[k]['chat_id']),
                        'joined': st.get('joined', 0), 'invited': st.get('invited', 0), 'left': st.get('left', 0)})
        return web.json_response({'ok': True, 'groups': out})

    async def news(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        try: text = str((await request.json()).get('text', '')).strip()[:800]
        except Exception: text = ''
        if not text: return web.json_response({'ok': False, 'error': 'empty'}, status=400)
        import groupchats2 as g2
        await g2.announce_ws('📣 ' + text)
        return web.json_response({'ok': True})

    async def reconcile(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        import asyncio
        asyncio.create_task(g.reconcile(force=True))
        return web.json_response({'ok': True})

    try:
        import adminrelease as _ar  # DODV7
        _ar.add_routes(app, require_super_admin)
    except Exception:
        log.exception('adminrelease failed')
    try:
        import extras as _ex  # DODV27
        _ex.add_routes(app, require_super_admin)
    except Exception:
        log.exception('extras routes failed')
    try:
        import joinpm as _jp  # DODV30
        _jp.add_routes(app, require_super_admin)
    except Exception:
        log.exception('joinpm failed')
    app.router.add_get('/admin', page)
    app.router.add_get('/admin.html', page)
    app.router.add_get('/api/admin/chats', chats)
    app.router.add_post('/api/admin/news', news)
    app.router.add_post('/api/admin/chats/reconcile', reconcile)
