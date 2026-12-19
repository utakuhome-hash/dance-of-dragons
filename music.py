# -*- coding: utf-8 -*-
"""Region music for the mini-app: /api/music/me tells the browser which track to loop; /music/<key>.mp3 serves the files."""
import os, re
from aiohttp import web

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
                hn = await c.fetchval("SELECT h.name FROM players p JOIN houses h ON h.id=p.house_id WHERE p.id=$1", player['id'])
            if hn: region = gc.S['region'](hn)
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
