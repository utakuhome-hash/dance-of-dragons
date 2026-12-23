# -*- coding: utf-8 -*-
"""بازار v51: آگهی فروش/خرید با امانت‌گذاری (escrow) و خرید جزئی."""
import json, logging
from aiohttp import web
log = logging.getLogger('market2')
GOODS = {"چوب": "wood", "سنگ": "stone", "آهن": "iron", "غذا": "food", "اسب جنگی": "warhorses",
         "خز": "fur", "پشم": "wool", "شراب": "wine", "ادویه": "spice", "گیاه دارویی": "herbs",
         "نمک": "salt", "آهن سیاه": "blackIron", "ابریشم": "silk", "شیشه": "glass", "چرم": "leather",
         "فولاد": "steel", "عاج": "ivory", "روغن زیتون": "oil", "رنگ‌دانه": "dye"}
SPECIAL = {"fur", "wool", "wine", "spice", "herbs", "salt", "blackIron", "silk", "glass", "leather", "steel", "ivory", "oil", "dye"}
STORED_MAP = (("fur", "fur"), ("wool", "wool"), ("wine", "wine"), ("spice", "spice"), ("herbs", "herbs"), ("salt", "salt"), ("blackIron", "black_iron"))
BASIC = ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses")
_ready = {'v': False}

def nk(s):
    return ''.join(ch for ch in str(s or '').replace('ي', 'ی').replace('ك', 'ک') if not ch.isspace() and ord(ch) != 8204)
_NK = {nk(k): k for k in GOODS}

async def ensure(conn):
    if _ready['v']: return
    await conn.execute("ALTER TABLE market_listings ADD COLUMN IF NOT EXISTS kind VARCHAR(8) NOT NULL DEFAULT 'sell'")
    await conn.execute("ALTER TABLE market_listings ADD COLUMN IF NOT EXISTS remaining BIGINT")
    await conn.execute("ALTER TABLE market_listings ADD COLUMN IF NOT EXISTS escrow BOOLEAN NOT NULL DEFAULT FALSE")
    await conn.execute("""CREATE TABLE IF NOT EXISTS market_trades (
        id BIGSERIAL PRIMARY KEY, listing_id BIGINT, kind VARCHAR(8), item_name VARCHAR(100),
        quantity BIGINT, unit_price BIGINT, seller_house_id BIGINT, buyer_house_id BIGINT,
        actor_player_id BIGINT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
    _ready['v'] = True

async def load_house(M, conn, hid):
    row = await conn.fetchrow("SELECT id, name, game_state, resources FROM houses WHERE id=$1 FOR UPDATE", int(hid))
    if not row: return None
    state = M._json_object(row['game_state']); stored = M._json_object(row['resources'])
    res = M._canonical_house_resources(stored, state.get('resources'))
    state['resources'] = res
    return {'id': int(hid), 'name': row['name'], 'state': state, 'stored': stored, 'res': res}

def stock(h, key):
    if key in SPECIAL: return max(0, int((h['res'].get('specialGoods') or {}).get(key, 0) or 0))
    return max(0, int(h['res'].get(key, 0) or 0))

def add(h, key, d):
    if key in SPECIAL:
        sp = h['res'].setdefault('specialGoods', {}); sp[key] = stock(h, key) + d
    else:
        h['res'][key] = stock(h, key) + d

async def save(conn, h):
    res, stored, state = h['res'], h['stored'], h['state']
    state['resources'] = res
    for k in BASIC:
        if k in res: stored[k] = res[k]
    sp = res.get('specialGoods') or {}
    for s, t in STORED_MAP:
        if s in sp: stored[t] = sp[s]
    await conn.execute("UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
                       json.dumps(state, ensure_ascii=False), json.dumps(stored, ensure_ascii=False), h['id'])

def add_routes(app, M):
    err = M.json_error

    async def boot(a):
        import asyncio
        async def run():
            for _ in range(90):
                if a.get('db'): break
                await asyncio.sleep(1)
            try:
                async with a['db'].acquire() as c: await ensure(c)
            except Exception: log.exception('market ensure failed')
        asyncio.create_task(run())
    app.on_startup.append(boot)

    async def auth(request):
        p = await M.get_authenticated_player(request)
        return p if p and p.get('is_active') else None

    async def mk_list(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            rows = await conn.fetch("""SELECT l.id, l.kind, l.item_name, l.quantity, COALESCE(l.remaining, l.quantity) AS remaining,
                l.unit_price, l.seller_house_id, l.seller_player_id, h.name AS house_name
                FROM market_listings l JOIN houses h ON h.id = l.seller_house_id
                WHERE l.status='active' AND COALESCE(l.remaining, l.quantity) > 0
                ORDER BY l.created_at DESC LIMIT 300""")
            me = {'coins': 0, 'goods': {}}
            if p.get('house_id'):
                hr = await conn.fetchrow("SELECT game_state, resources FROM houses WHERE id=$1", int(p['house_id']))
                if hr:
                    st = M._json_object(hr['game_state']); res = M._canonical_house_resources(M._json_object(hr['resources']), st.get('resources'))
                    h = {'res': res}
                    me['coins'] = int(res.get('coins', 0) or 0)
                    me['goods'] = {fa: stock(h, k) for fa, k in GOODS.items()}
        out = []
        for r in rows:
            out.append({'id': int(r['id']), 'kind': r['kind'] or 'sell', 'item_name': r['item_name'], 'quantity': int(r['quantity']),
                        'remaining': int(r['remaining']), 'unit_price': int(r['unit_price']), 'house_id': int(r['seller_house_id']),
                        'house_name': r['house_name'], 'own_house': int(r['seller_house_id']) == int(p.get('house_id') or 0),
                        'is_mine': int(r['seller_player_id']) == int(p['id'])})
        return web.json_response({'ok': True, 'listings': out, 'me': me, 'house_id': p.get('house_id')})

    async def mk_create(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        if not p.get('house_id'): return err('player_has_no_house', 403)
        try:
            d = await request.json()
            kind = str(d.get('kind') or 'sell'); item = _NK.get(nk(d.get('item_name')))
            qty = int(d.get('quantity', 0)); price = int(d.get('unit_price', 0))
        except Exception:
            return err('invalid_listing')
        if kind not in ('sell', 'buy'): return err('invalid_listing')
        if not item: return err('invalid_item_name')
        if not (1 <= qty <= 1000000000 and 1 <= price <= 1000000000): return err('invalid_quantity_or_price')
        key = GOODS[item]
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            async with conn.transaction():
                n = await conn.fetchval("SELECT COUNT(*) FROM market_listings WHERE seller_player_id=$1 AND status='active'", p['id'])
                if int(n or 0) >= 20: return err('too_many_listings', 409)
                h = await load_house(M, conn, p['house_id'])
                if not h: return err('house_not_found', 404)
                if kind == 'sell':
                    if stock(h, key) < qty: return err('not_enough_stock', 409)
                    add(h, key, -qty)
                else:
                    tot = qty * price
                    if stock(h, 'coins') < tot: return err('not_enough_coins', 409)
                    add(h, 'coins', -tot)
                await save(conn, h)
                row = await conn.fetchrow("""INSERT INTO market_listings (seller_player_id, seller_house_id, item_name, quantity, unit_price,
                    currency, note, status, kind, remaining, escrow) VALUES ($1,$2,$3,$4,$5,'سکه','','active',$6,$4,TRUE) RETURNING id""",
                    p['id'], p['house_id'], item, qty, price, kind)
        return web.json_response({'ok': True, 'listing_id': int(row['id'])})

    async def mk_cancel(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        try: lid = int(request.match_info['lid'])
        except Exception: return err('invalid_listing_id')
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            async with conn.transaction():
                l = await conn.fetchrow("SELECT * FROM market_listings WHERE id=$1 FOR UPDATE", lid)
                if not l or l['status'] != 'active' or int(l['seller_player_id']) != int(p['id']):
                    return err('listing_not_found_or_not_owned', 404)
                rem = int(l['remaining'] if l['remaining'] is not None else l['quantity'])
                if l['escrow'] and rem > 0:
                    h = await load_house(M, conn, l['seller_house_id'])
                    if h:
                        if (l['kind'] or 'sell') == 'sell': add(h, GOODS[l['item_name']], rem)
                        else: add(h, 'coins', rem * int(l['unit_price']))
                        await save(conn, h)
                await conn.execute("UPDATE market_listings SET status='cancelled', updated_at=NOW() WHERE id=$1", lid)
        return web.json_response({'ok': True})

    async def mk_trade(request):
        p = await auth(request)
        if not p: return err('unauthorized', 401)
        if not p.get('house_id'): return err('player_has_no_house', 403)
        try:
            lid = int(request.match_info['lid']); d = await request.json(); qty = int(d.get('qty', 0))
        except Exception:
            return err('invalid_trade')
        if qty < 1: return err('invalid_quantity')
        async with request.app['db'].acquire() as conn:
            await ensure(conn)
            async with conn.transaction():
                l = await conn.fetchrow("SELECT * FROM market_listings WHERE id=$1 FOR UPDATE", lid)
                if not l or l['status'] != 'active': return err('listing_not_active', 409)
                rem = int(l['remaining'] if l['remaining'] is not None else l['quantity'])
                if qty > rem: return err('quantity_exceeds_remaining', 409)
                lh, ah = int(l['seller_house_id']), int(p['house_id'])
                if lh == ah: return err('own_listing', 403)
                kind = l['kind'] or 'sell'; key = GOODS.get(l['item_name'])
                if not key: return err('invalid_item_name')
                price = int(l['unit_price']); total = qty * price
                houses = {}
                for hid in sorted({lh, ah}):
                    houses[hid] = await load_house(M, conn, hid)
                if not houses.get(lh) or not houses.get(ah): return err('house_not_found', 404)
                L, A = houses[lh], houses[ah]
                if kind == 'sell':      # آگهی فروش: بازیکن فعلی می‌خرد
                    if stock(A, 'coins') < total: return err('not_enough_coins', 409)
                    if not l['escrow']:
                        if stock(L, key) < qty: return err('seller_out_of_stock', 409)
                        add(L, key, -qty)
                    add(A, 'coins', -total); add(A, key, qty); add(L, 'coins', total)
                    buyer, seller = ah, lh
                else:                   # آگهی خرید: بازیکن فعلی می‌فروشد
                    if stock(A, key) < qty: return err('not_enough_stock', 409)
                    add(A, key, -qty); add(A, 'coins', total); add(L, key, qty)
                    buyer, seller = lh, ah
                for h in houses.values(): await save(conn, h)
                left = rem - qty
                await conn.execute("UPDATE market_listings SET remaining=$1, status=$2, updated_at=NOW() WHERE id=$3",
                                   left, 'active' if left > 0 else 'completed', lid)
                await conn.execute("""INSERT INTO market_trades (listing_id, kind, item_name, quantity, unit_price, seller_house_id, buyer_house_id, actor_player_id)
                    VALUES ($1,$2,$3,$4,$5,$6,$7,$8)""", lid, kind, l['item_name'], qty, price, seller, buyer, p['id'])
        return web.json_response({'ok': True, 'remaining': left, 'total': total})

    app.router.add_get('/api/mk/list', mk_list)
    app.router.add_post('/api/mk/create', mk_create)
    app.router.add_post('/api/mk/{lid}/cancel', mk_cancel)
    app.router.add_post('/api/mk/{lid}/trade', mk_trade)
