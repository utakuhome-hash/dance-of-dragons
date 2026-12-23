# DODV40
LEG_SQL = "NOT EXISTS(SELECT 1 FROM join_requests j WHERE j.player_id=p.id AND j.status='approved')"
# DODV38
# -*- coding: utf-8 -*-
"""startgame: صفحه‌ی انتظار + دکمه‌ی «شروع بازی» + ابزار ادمین برای قفل/باز کردن دسترسی بازیکن‌ها."""
import asyncio, logging
from aiohttp import web

log = logging.getLogger('startgame')
_ready = {'ok': False}

async def ensure(conn):
    if _ready['ok']: return
    has = await conn.fetchval("SELECT 1 FROM information_schema.columns WHERE table_name='players' AND column_name='game_started_at'")
    if not has:
        await conn.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS game_started_at TIMESTAMPTZ")
        # بازیکن‌های فعلی که همین الان خاندان دارند مثل قبل ادامه می‌دهند
        await conn.execute("UPDATE players SET game_started_at=NOW() WHERE house_id IS NOT NULL AND game_started_at IS NULL")
    _ready['ok'] = True

async def _safe_send(bot, tid, text):  # DODV47
    try: await asyncio.wait_for(bot.send_message(tid, text), 20)
    except Exception as ex: log.info('notify: %r', ex)

def add_routes(app, M):
    ok = web.json_response; err = M.json_error

    async def boot(a):
        async def run():
            for _ in range(90):
                if a.get('db'): break
                await asyncio.sleep(1)
            try:
                async with a['db'].acquire() as c: await ensure(c)
            except Exception: log.exception('startgame ensure failed')
        asyncio.create_task(run())
    app.on_startup.append(boot)

    async def auth(request):
        p = await M.get_authenticated_player(request)
        if not p or not p.get('is_active'): return None
        return p

    async def running(conn):
        try:
            import groupchats
            return await groupchats.game_running(conn)
        except Exception: return False

    async def ready(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            st = await conn.fetchval("SELECT game_started_at FROM players WHERE id=$1", p['id'])
            ch = await conn.fetchrow("""SELECT character_name, epic_line, gender, house, title FROM character_profiles
                                        WHERE owner_player_id=$1 ORDER BY id LIMIT 1""", p['id'])
            run = await running(conn)
            kn = bool(await conn.fetchval("SELECT 1 FROM character_profiles WHERE owner_player_id=$1 AND house='شوالیه‌ها' LIMIT 1", p['id']))
        d = {'ok': True, 'started': bool(st) or bool(p.get('is_super_admin')) or (not p.get('house_id') and not kn), 'knight': kn, 'running': run, 'house': p.get('house_name'), 'character': None}
        if ch:
            d['character'] = {'name': ch['character_name'], 'epic': ch['epic_line'] or '', 'gender': ch['gender'], 'house': ch['house'], 'title': ch['title'] or ''}
        return ok(d)

    async def start(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if not p.get('house_id') and not p.get('is_super_admin') and not await conn.fetchval("SELECT 1 FROM character_profiles WHERE owner_player_id=$1 AND house='شوالیه‌ها' LIMIT 1", p['id']): return err('house_not_assigned', 409)
            first = await conn.fetchval("UPDATE players SET game_started_at=NOW() WHERE id=$1 AND game_started_at IS NULL RETURNING 1", p['id'])
            run = await running(conn)
        if first:
            if run:
                try:
                    import groupchats
                    asyncio.create_task(groupchats.reconcile())
                except Exception: log.exception('reconcile trigger failed')
            else:
                try:
                    bot = getattr(M, 'bot', None)
                    if bot and p.get('telegram_id'):
                        asyncio.ensure_future(_safe_send(bot, int(p['telegram_id']), '🐉 فرمان شروع ثبت شد. بازی هنوز رسماً آغاز نشده؛ به‌محض آغاز، لینک گروه‌ها برایت فرستاده می‌شود.'))  # DODV47
                except Exception as ex: log.info('notify: %r', ex)
        return ok({'ok': True, 'running': run})

    # ---------- admin ----------
    async def adm(request):
        a, e = await M.require_super_admin(request)
        return (None, e) if e is not None else (a, None)

    async def acc_list(request):
        a, e = await adm(request)
        if e is not None: return e
        q = (request.query.get('q') or '').strip().lower()
        only_leg = request.query.get('legacy') == '1'
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            await M._ensure_join_tables(conn)  # DODV40
            rows = await conn.fetch("""SELECT p.id, p.username, p.telegram_id, h.name AS house, """ + LEG_SQL + """ AS lg, p.game_started_at,
                   (SELECT character_name FROM character_profiles cp WHERE cp.owner_player_id=p.id ORDER BY cp.id LIMIT 1) AS ch, EXISTS(SELECT 1 FROM character_profiles cp WHERE cp.owner_player_id=p.id AND cp.house='شوالیه‌ها') AS kn, 
                   (SELECT MAX(last_seen_at) FROM player_sessions s WHERE s.player_id=p.id) AS seen
                   FROM players p LEFT JOIN houses h ON h.id=p.house_id
                   WHERE p.is_active AND NOT COALESCE(p.is_super_admin, FALSE) AND (p.house_id IS NOT NULL OR EXISTS(SELECT 1 FROM character_profiles k WHERE k.owner_player_id=p.id AND k.house='شوالیه‌ها'))
                   ORDER BY (SELECT 1 FROM character_profiles cp WHERE cp.owner_player_id=p.id LIMIT 1) NULLS FIRST, p.id""")
        out = []
        for r in rows:
            nm = '%s %s' % (r['username'] or '', r['ch'] or '')
            if q and q not in nm.lower(): continue
            if only_leg and not r['lg']: continue
            out.append({'id': int(r['id']), 'username': r['username'], 'house': r['house'], 'character': r['ch'], 'knight': bool(r['kn']), 'legacy': bool(r['lg']), 'started': bool(r['game_started_at']),
                        'seen': r['seen'].isoformat() if r['seen'] else None})
        async with request.app['db'].acquire() as conn2:
            hs = [{'id': int(h['id']), 'name': h['name']} for h in await conn2.fetch('SELECT id, name FROM houses ORDER BY id')]
        return ok({'ok': True, 'players': out, 'houses': hs, 'nochar': sum(1 for x in out if not x['character']), 'legacy': sum(1 for x in out if x['legacy'])})

    async def lock_one(conn, pid):
        async with conn.transaction():
            await conn.execute("UPDATE players SET username = 'player_' || id WHERE id = $1 AND NOT COALESCE(is_super_admin, FALSE) AND username IN (SELECT character_name FROM character_profiles WHERE owner_player_id = $1)", pid)
            await conn.execute("UPDATE players SET house_id=NULL, castle_name='', game_started_at=NULL WHERE id=$1 AND NOT COALESCE(is_super_admin, FALSE)", pid)
            await conn.execute("UPDATE character_profiles SET owner_player_id=NULL, updated_at=NOW() WHERE owner_player_id=$1", pid)
            try:
                await M._ensure_join_tables(conn)
                await conn.execute("DELETE FROM join_requests WHERE player_id=$1 AND status='pending'", pid)
            except Exception: pass

    async def acc_act(request):
        a, e = await adm(request)
        if e is not None: return e
        try:
            pid = int(request.match_info['pid']); body = await request.json(); act = str(body.get('action'))
        except Exception: return err('invalid_request', 400)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            if act == 'lock': await lock_one(conn, pid)
            elif act == 'waiting': await conn.execute("UPDATE players SET game_started_at=NULL WHERE id=$1 AND NOT COALESCE(is_super_admin, FALSE)", pid)
            elif act == 'house':
                hid = int(body.get('house_id') or 0)
                if not await conn.fetchval('SELECT 1 FROM houses WHERE id=$1', hid): return err('house_not_found', 404)
                await conn.execute('UPDATE players SET house_id=$2, castle_name=(SELECT castle FROM houses WHERE id=$2) WHERE id=$1 AND NOT COALESCE(is_super_admin, FALSE)', pid, hid)
            elif act == 'free_knight':
                await conn.execute("UPDATE players SET house_id=NULL, castle_name='' WHERE id=$1 AND NOT COALESCE(is_super_admin, FALSE)", pid)
            elif act == 'unlock': await conn.execute("UPDATE players SET game_started_at=NOW() WHERE id=$1", pid)
            else: return err('invalid_action', 400)
        return ok({'ok': True})

    async def acc_bulk(request):
        a, e = await adm(request)
        if e is not None: return e
        try: bact = str((await request.json()).get('action'))
        except Exception: bact = ''
        if bact == 'lock_legacy':
            async with request.app['db'].acquire() as conn:
                await ensure(conn); await M._ensure_join_tables(conn)
                lr = await conn.fetch("SELECT p.id FROM players p WHERE p.is_active AND NOT COALESCE(p.is_super_admin, FALSE) AND (p.house_id IS NOT NULL OR EXISTS(SELECT 1 FROM character_profiles k WHERE k.owner_player_id=p.id)) AND " + LEG_SQL)
                for r in lr: await lock_one(conn, int(r['id']))
            return ok({'ok': True, 'count': len(lr)})
        if bact == 'free_knights':
            async with request.app['db'].acquire() as conn:
                await ensure(conn)
                fr = await conn.fetch("UPDATE players SET house_id=NULL, castle_name='' WHERE house_id IS NOT NULL AND NOT COALESCE(is_super_admin, FALSE) AND EXISTS(SELECT 1 FROM character_profiles k WHERE k.owner_player_id=players.id AND k.house='شوالیه‌ها') RETURNING id")
            return ok({'ok': True, 'count': len(fr)})
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            rows = await conn.fetch("""SELECT p.id FROM players p WHERE p.is_active AND NOT COALESCE(p.is_super_admin, FALSE) AND p.house_id IS NOT NULL
                                       AND NOT EXISTS (SELECT 1 FROM character_profiles cp WHERE cp.owner_player_id=p.id)""")
            for r in rows: await lock_one(conn, int(r['id']))
        return ok({'ok': True, 'count': len(rows)})

    app.router.add_get('/api/game/ready', ready)
    app.router.add_post('/api/game/start', start)
    app.router.add_get('/api/admin/access', acc_list)
    app.router.add_post('/api/admin/access/bulk', acc_bulk)
    app.router.add_post('/api/admin/access/{pid}', acc_act)
