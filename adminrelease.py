# -*- coding: utf-8 -*-
"""Release all players from houses/characters (reversible via backup tables)."""
import logging
from aiohttp import web
log = logging.getLogger("adminrelease")
DDL = ["CREATE TABLE IF NOT EXISTS admin_release_backup(batch INT, player_id INT, house_id INT, castle_name TEXT, role TEXT)",
       "CREATE TABLE IF NOT EXISTS admin_release_profiles(batch INT, profile_id INT, owner_player_id INT)"]

def add_routes(app, require_super_admin):
    async def release(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        try: ok = str((await request.json()).get('confirm', '')) == 'RESET'
        except Exception: ok = False
        if not ok: return web.json_response({'ok': False, 'error': 'confirm_required'}, status=400)
        async with request.app['db'].acquire() as c:
            for q in DDL: await c.execute(q)
            async with c.transaction():
                batch = await c.fetchval("SELECT COALESCE(MAX(batch),0)+1 FROM admin_release_backup")
                await c.execute("""INSERT INTO admin_release_backup(batch,player_id,house_id,castle_name,role)
                                   SELECT $1,id,house_id,castle_name,role FROM players WHERE NOT COALESCE(is_super_admin,FALSE) AND COALESCE(role,'player')<>'admin'""", batch)
                await c.execute("""INSERT INTO admin_release_profiles(batch,profile_id,owner_player_id)
                                   SELECT $1,id,owner_player_id FROM character_profiles WHERE owner_player_id IN (SELECT player_id FROM admin_release_backup WHERE batch=$1)""", batch)
                await c.execute("""UPDATE players SET house_id=NULL, castle_name=NULL,
                                   role=CASE WHEN role IN ('house_leader','treasurer') THEN 'player' ELSE role END
                                   WHERE id IN (SELECT player_id FROM admin_release_backup WHERE batch=$1)""", batch)
                await c.execute("UPDATE character_profiles SET owner_player_id=NULL WHERE owner_player_id IN (SELECT player_id FROM admin_release_backup WHERE batch=$1)", batch)
                n = await c.fetchval("SELECT COUNT(*) FROM admin_release_backup WHERE batch=$1", batch)
        try:
            import groupchats as g; g.kick()
        except Exception: pass
        return web.json_response({'ok': True, 'released': int(n), 'batch': int(batch)})

    async def undo(request):
        admin, err = await require_super_admin(request)
        if err is not None: return err
        try: ok = str((await request.json()).get('confirm', '')) == 'RESET'
        except Exception: ok = False
        if not ok: return web.json_response({'ok': False, 'error': 'confirm_required'}, status=400)
        async with request.app['db'].acquire() as c:
            for q in DDL: await c.execute(q)
            async with c.transaction():
                batch = await c.fetchval("SELECT MAX(batch) FROM admin_release_backup")
                if not batch: return web.json_response({'ok': False, 'error': 'nothing_to_undo'}, status=404)
                await c.execute("""UPDATE players p SET house_id=b.house_id, castle_name=b.castle_name, role=b.role
                                   FROM admin_release_backup b WHERE b.batch=$1 AND b.player_id=p.id""", batch)
                await c.execute("""UPDATE character_profiles cp SET owner_player_id=b.owner_player_id
                                   FROM admin_release_profiles b WHERE b.batch=$1 AND b.profile_id=cp.id AND cp.owner_player_id IS NULL""", batch)
                await c.execute("DELETE FROM admin_release_backup WHERE batch=$1", batch)
                await c.execute("DELETE FROM admin_release_profiles WHERE batch=$1", batch)
        return web.json_response({'ok': True, 'batch': int(batch)})

    app.router.add_post('/api/admin/players/release-all', release)
    app.router.add_post('/api/admin/players/release-undo', undo)
