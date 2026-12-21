# -*- coding: utf-8 -*-
"""Telegram group chats for houses & regions + the knight messenger. Hooked into main.py by royal_chats.py."""
import asyncio, logging, time, re
import charvoice, banwords

log = logging.getLogger("groupchats")
REGION_FA = {
    'north': 'شمال', 'vale': 'دره (ویل)', 'river': 'سرزمین‌های رودخانه‌ای', 'iron': 'جزایر آهنی',
    'west': 'غرب (وسترلندز)', 'crown': 'سرزمین‌های تاج', 'storm': 'سرزمین‌های طوفان', 'reach': 'ریچ', 'dorne': 'دورن',
}
LINK_DAYS = 3
S = {}  # runtime: bot, pool_getter, canon, region, kick

def nz(s): return str(s or '').replace('\u200c', '').replace(' ', '').lower()

# ---------------- pure logic ----------------
def compute_desired(players, guests):
    """players: [{id, telegram_id, house_id, region}], guests: [{player_id, house_id}].
    returns {group_key: set(player_id)}; chat exists only if >=2 members."""
    by_house, by_region = {}, {}
    for p in players:
        if not p.get('telegram_id'): continue
        if p.get('house_id'): by_house.setdefault(p['house_id'], set()).add(p['id'])
        if p.get('region'): by_region.setdefault(p['region'], set()).add(p['id'])
    out = {}
    for h, ids in by_house.items():
        if len(ids) >= 2: out['house:%s' % h] = set(ids)
    in_house_chat = set()
    for k, ids in out.items(): in_house_chat |= ids
    for p in players:  # region chat only for those whose house has no chat of its own
        if p.get('telegram_id') and p.get('region') and p['id'] not in in_house_chat:
            by_region_free = by_region.setdefault('free:' + p['region'], set()); by_region_free.add(p['id'])
    for k, ids in by_region.items():
        if k.startswith('free:') and len(ids) >= 2: out['region:%s' % k[5:]] = set(ids)
    for p in players:
        if p.get('telegram_id') and p.get('castle'): out.setdefault('castle:%s' % p['castle'], set()).add(p['id'])
    tg = {p['id'] for p in players if p.get('telegram_id')}
    if tg: out['westeros'] = set(tg)
    for g in guests:
        k = 'house:%s' % g['house_id']
        if k in out and g['player_id'] in tg: out[k].add(g['player_id'])
        elif g['player_id'] in tg and any(p['house_id'] == g['house_id'] for p in players):
            out.setdefault(k, set()).add(g['player_id'])
    return out

def plan_actions(desired, members, bound_keys):
    """members: {(key, pid): status}. returns (to_invite[(key,pid)], to_remove[(key,pid)])."""
    inv, rem = [], []
    for key, pids in desired.items():
        if key not in bound_keys: continue
        for pid in pids:
            if members.get((key, pid)) not in ('invited', 'joined', 'left'):
                inv.append((key, pid))
    for (key, pid), st in members.items():
        if st in ('invited', 'joined') and pid not in desired.get(key, set()):
            rem.append((key, pid))
    return inv, rem

REGION_ALIAS = {
    'north': ['north', 'the north', 'نورث', 'شمال'],
    'vale': ['vale', 'the vale', 'ویل', 'دره', 'دره ویل', 'وی ل'],
    'river': ['riverlands', 'river', 'ریورلندز', 'ریورلند', 'رودخانه', 'رودخانه‌ای', 'سرزمین‌های رودخانه‌ای', 'سرزمین رودخانه‌ای'],
    'iron': ['iron', 'ironislands', 'iron islands', 'آیرن آیلندز', 'ایرن آیلندز', 'جزایر آهنی', 'جزایر آهن', 'آهنی'],
    'west': ['west', 'westerlands', 'وسترلندز', 'وسترلند', 'غرب'],
    'crown': ['crown', 'crownlands', 'کراونلند', 'کراونلندز', 'کرون لند', 'تاج', 'سرزمین‌های تاج', 'سرزمین تاج'],
    'storm': ['storm', 'stormlands', 'استورملندز', 'استورم لندز', 'طوفان', 'سرزمین‌های طوفان'],
    'reach': ['reach', 'the reach', 'ریچ'],
    'dorne': ['dorne', 'دورن'],
}

def region_names_help():
    return '\n'.join('• %s ← %s' % (REGION_FA[k], ' ، '.join(v[:2] + [x for x in v if re.search('[\u0600-\u06FF]', x)][:3])) for k, v in REGION_ALIAS.items())

def parse_bind_target(arg, houses, canon=None):
    """arg -> ('region',key,label) | ('house',id,name) | ('castle',canonical,canonical) | None"""
    a = nz(arg)
    if not a: return None
    if a in ('westeros', 'وستروس', 'همگانی', 'عمومی'):
        return ('westeros', 'all', 'وستروس')
    for k, names in REGION_ALIAS.items():
        if a in {nz(x) for x in names} or a == nz(REGION_FA[k]):
            return ('region', k, REGION_FA[k])
    for hid, name in houses:
        n = nz(name)
        if a in (n, nz('خاندان' + str(name)), nz('house' + str(name))):
            return ('house', hid, name)
    if canon:
        for cand in (arg, re.sub('^(قلعه|گپ|گروه)', '', str(arg).strip())):
            c = canon(cand)
            if c: return ('castle', c, c)
    for hid, name in houses:
        if nz(name) and (nz(name) in a or a in nz(name)):
            return ('house', hid, name)
    return None

def find_mentions(text, profiles, sender_pid=None):
    """profiles: [{player_id, character_name}] -> list of player_ids mentioned in text."""
    t = banwords.squash(text).replace(' ', '')
    t_sp = ' ' + banwords.squash(text) + ' '
    short_count = {}
    info = []
    for pr in profiles:
        parts = [x.strip() for x in str(pr['character_name']).split('|')]
        fa = next((x for x in parts if re.search('[\u0600-\u06FF]', x)), '')
        en = next((x for x in parts if x and not re.search('[\u0600-\u06FF]', x)), '')
        sh = charvoice.profile_for(pr['character_name'])['name'] if en else (fa.split(' ')[0] if fa else '')
        full = [banwords.squash(x).replace(' ', '') for x in (fa, en) if x]
        shs = [x for x in {banwords.squash(sh).replace(' ', ''), banwords.squash(en.split(' ')[0] if en else '').replace(' ', ''), banwords.squash(fa.split(' ')[0] if fa else '').replace(' ', '')} if len(x) >= 3]
        info.append((pr['player_id'], full, shs))
        for x in shs: short_count[x] = short_count.get(x, 0) + 1
    hit = []
    for pid, full, sh in info:
        if pid == sender_pid or pid in hit: continue
        if any(f and f in t for f in full) or any(short_count.get(x) == 1 and (' ' + x + ' ') in t_sp for x in sh):
            hit.append(pid)
    return hit

# ---------------- db ----------------
DDL = [
 """CREATE TABLE IF NOT EXISTS chat_groups(key TEXT PRIMARY KEY, kind TEXT, ref TEXT, title TEXT, chat_id BIGINT, bound_at TIMESTAMPTZ DEFAULT NOW())""",
 """CREATE TABLE IF NOT EXISTS chat_members(group_key TEXT, player_id INT, telegram_id BIGINT, invite_link TEXT, status TEXT, invited_at TIMESTAMPTZ DEFAULT NOW(), joined_at TIMESTAMPTZ, PRIMARY KEY(group_key, player_id))""",
 """CREATE TABLE IF NOT EXISTS chat_guests(player_id INT, house_id INT, character_name TEXT, home_castle TEXT, approved_at TIMESTAMPTZ DEFAULT NOW(), PRIMARY KEY(player_id, house_id))""",
 "CREATE TABLE IF NOT EXISTS chat_badwords(word TEXT PRIMARY KEY)",
 """CREATE TABLE IF NOT EXISTS chat_travel_requests(id SERIAL PRIMARY KEY, player_id INT, character_name TEXT, home_castle TEXT, dest_castle TEXT, host_house_id INT, status TEXT DEFAULT 'pending', created_at TIMESTAMPTZ DEFAULT NOW())""",
]

async def pool():
    return S['pool_getter']()

async def ensure_tables():
    p = await pool()
    async with p.acquire() as c:
        for q in DDL: await c.execute(q)

async def game_running(c):
    try:
        r = await c.fetchrow("SELECT is_running FROM game_clock WHERE id=1")
        return bool(r and r['is_running'])
    except Exception:
        return False

async def load_players(c):
    try:  # DODV36
        import startgame as _sg36
        await _sg36.ensure(c)
    except Exception: pass
    rows = await c.fetch("""SELECT p.id, p.username, p.telegram_id, p.role, p.house_id, p.is_super_admin, p.castle_name, h.name AS house_name
                            FROM players p LEFT JOIN houses h ON h.id=p.house_id
                            WHERE p.is_active = TRUE AND p.telegram_id IS NOT NULL AND (p.game_started_at IS NOT NULL OR p.is_super_admin)""")
    out = []
    for r in rows:
        d = dict(r)
        d['region'] = S['region'](d.get('house_name')) if d.get('house_name') else None
        if d['region'] and str(d['region']).startswith('essos'): d['region'] = None
        d['castle'] = S['canon'](d.get('castle_name')) if d.get('castle_name') else None
        out.append(d)
    return out

async def char_name(c, player_id, username=None):
    r = await c.fetchrow("SELECT character_name FROM character_profiles WHERE owner_player_id=$1 LIMIT 1", player_id)
    if not r and username:
        r = await c.fetchrow("SELECT character_name FROM character_profiles WHERE LOWER(character_name)=LOWER($1) LIMIT 1", username)
    return r['character_name'] if r else None

def group_title_of(row):
    return row['title'] or row['key']

# ---------------- reconcile ----------------
_lock = asyncio.Lock()

async def reconcile(force=False):
    if _lock.locked(): return
    async with _lock:
        bot = S['bot']; p = await pool()
        async with p.acquire() as c:
            if not force and not await game_running(c): return
            groups = {r['key']: r for r in await c.fetch("SELECT * FROM chat_groups WHERE chat_id IS NOT NULL")}
            if not groups: return
            players = await load_players(c)
            guests = [dict(r) for r in await c.fetch("SELECT player_id, house_id FROM chat_guests")]
            members = {(r['group_key'], r['player_id']): r['status'] for r in await c.fetch("SELECT group_key, player_id, status FROM chat_members")}
            names = {pl['id']: pl for pl in players}
            desired = compute_desired(players, guests)
            inv, rem = plan_actions(desired, members, set(groups))
            for key, pid in inv:
                g = groups[key]; pl = names.get(pid)
                if not pl: continue
                try:
                    link = await bot.create_chat_invite_link(g['chat_id'], name=('p%s' % pid)[:32], creates_join_request=True,
                                                             expire_date=int(time.time()) + LINK_DAYS * 86400)
                    await c.execute("""INSERT INTO chat_members(group_key,player_id,telegram_id,invite_link,status,invited_at)
                                       VALUES($1,$2,$3,$4,'invited',NOW())
                                       ON CONFLICT(group_key,player_id) DO UPDATE SET invite_link=$4,status='invited',telegram_id=$3,invited_at=NOW()""",
                                    key, pid, pl['telegram_id'], link.invite_link)
                    ch = await char_name(c, pid, pl.get('username'))
                    await bot.send_message(pl['telegram_id'], charvoice.invite_text(ch, group_title_of(g)) + '\n\n' + link.invite_link)
                except Exception as e:
                    log.warning('invite failed %s %s: %r', key, pid, e)
            for key, pid in rem:
                g = groups.get(key)
                row = await c.fetchrow("SELECT telegram_id, invite_link, status FROM chat_members WHERE group_key=$1 AND player_id=$2", key, pid)
                if not row or not g: continue
                try:
                    if row['invite_link']:
                        try: await bot.revoke_chat_invite_link(g['chat_id'], row['invite_link'])
                        except Exception: pass
                    if row['status'] == 'joined':
                        await bot.ban_chat_member(g['chat_id'], row['telegram_id'])
                        await bot.unban_chat_member(g['chat_id'], row['telegram_id'], only_if_banned=True)
                except Exception as e:
                    log.warning('remove failed %s %s: %r', key, pid, e)
                await c.execute("UPDATE chat_members SET status='removed' WHERE group_key=$1 AND player_id=$2", key, pid)

async def set_tag(chat_id, user_id, tag):
    """member tag (<=16 chars, no emoji). needs bot admin right can_manage_tags; silently skipped otherwise."""
    tag = re.sub('[^\\w\\u0600-\\u06FF \\u200c]', '', str(tag or ''))[:16].strip()
    if not tag: return False
    bot = S['bot']
    try:
        if hasattr(bot, 'set_chat_member_tag'):
            return await bot.set_chat_member_tag(chat_id, user_id, tag)
        from aiogram.methods import TelegramMethod
        class SetChatMemberTag(TelegramMethod[bool]):
            __returning__ = bool
            __api_method__ = 'setChatMemberTag'
            chat_id: int
            user_id: int
            tag: str
        return await bot(SetChatMemberTag(chat_id=chat_id, user_id=user_id, tag=tag))
    except Exception as e:
        log.warning('set_tag failed: %r', e); return False

async def loop_task():
    try:
        await asyncio.sleep(5); await ensure_tables()
    except Exception as e:
        log.warning('chat tables: %r', e)
    while True:
        try:
            await asyncio.wait_for(S['kick'].wait(), 90)
        except asyncio.TimeoutError:
            pass
        S['kick'].clear()
        try: await reconcile()
        except Exception as e: log.warning('reconcile: %r', e)

def kick():
    try: S['kick'].set()
    except Exception: pass

# ---------------- travel ----------------
async def on_travel(player, character_name, home_castle, destination):
    """called after the game's own travel update. never raises."""
    try:
        await ensure_tables()
        p = await pool(); bot = S['bot']
        async with p.acquire() as c:
            if destination == home_castle:
                await c.execute("DELETE FROM chat_guests WHERE character_name=$1 AND home_castle=$2", character_name, home_castle)
                await c.execute("UPDATE chat_travel_requests SET status='ended' WHERE character_name=$1 AND home_castle=$2 AND status IN ('pending','approved')", character_name, home_castle)
                kick(); return
            houses = await c.fetch("SELECT id, name, castle FROM houses")
            host = next((h for h in houses if S['canon'](h['castle']) == destination), None)
            if not host or host['id'] == player.get('house_id'): return
            g = await c.fetchrow("SELECT chat_id FROM chat_groups WHERE key=$1 AND chat_id IS NOT NULL", 'house:%s' % host['id'])
            if not g: return
            en = charvoice.english_key(character_name)
            owner = await c.fetchrow("SELECT owner_player_id FROM character_profiles WHERE LOWER(character_name) LIKE $1 AND owner_player_id IS NOT NULL LIMIT 1", '%' + en.lower() + '%') if en else None
            pid = owner['owner_player_id'] if owner else player['id']
            dup = await c.fetchrow("SELECT id FROM chat_travel_requests WHERE player_id=$1 AND host_house_id=$2 AND status='pending'", pid, host['id'])
            if dup: return
            rid = await c.fetchval("INSERT INTO chat_travel_requests(player_id,character_name,home_castle,dest_castle,host_house_id) VALUES($1,$2,$3,$4,$5) RETURNING id",
                                   pid, character_name, home_castle, destination, host['id'])
            leaders = await c.fetch("SELECT telegram_id FROM players WHERE house_id=$1 AND is_active AND telegram_id IS NOT NULL ORDER BY CASE WHEN role='house_leader' THEN 0 ELSE 1 END, id", host['id'])
            leaders = [l['telegram_id'] for l in leaders]
            top = leaders[:1] if any(True for _ in leaders) else []
            lead_only = await c.fetch("SELECT telegram_id FROM players WHERE house_id=$1 AND is_active AND role='house_leader' AND telegram_id IS NOT NULL", host['id'])
            targets = [l['telegram_id'] for l in lead_only] or top
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        kb = InlineKeyboardBuilder()
        kb.button(text='✅ می‌پذیرم', callback_data='gc:ok:%s' % rid)
        kb.button(text='❌ رد می‌کنم', callback_data='gc:no:%s' % rid)
        kb.adjust(2)
        who = charvoice.profile_for(character_name)
        for t in targets:
            try:
                await bot.send_message(t, '🐎 %s %s با تقاضای ورود به «%s» به سوی دژ شما آمده.\nاگر بپذیرید، لینک گپ خاندان شما فقط برای او فرستاده می‌شود.' % (who['hon'], who['name'], host['name']), reply_markup=kb.as_markup())
            except Exception as e:
                log.warning('notify leader: %r', e)
        try:
            await bot.send_message(player.get('telegram_id') or 0, '🕊 درخواست ورود به گپ «%s» برای بزرگِ آن خاندان فرستاده شد؛ پس از تأیید، لینک به تو می‌رسد.' % host['name'])
        except Exception: pass
    except Exception as e:
        log.warning('on_travel: %r', e)

def fire_travel(player, character_name, home_castle, destination):
    try: asyncio.create_task(on_travel(dict(player), character_name, home_castle, destination))
    except Exception: pass

def fire_game_start():
    kick()
    try:
        import groupchats2 as _g2; _g2.fire_start_announce()
    except Exception: pass

# ---------------- handlers ----------------
def HELP_BIND(houses):
    return ('این‌ها را می‌شناسم؛ بعد از /bind بنویسید:\n\n🗺 اقلیم‌ها:\n' + region_names_help() +
            '\n\n🏰 قلعه (گپ مخصوص بازیکنِ آن قلعه): مثل «/bind دراگون‌استون» یا «/bind کینگزلندینگ» یا «/bind ایری»\n\n🌍 گپ همگانی ناشناس: /bind وستروس\n\n🏠 خاندان: ' +
            ' ، '.join(n for _, n in houses))

async def is_admin(c, tg):
    r = await c.fetchrow("SELECT 1 FROM players WHERE telegram_id=$1 AND (is_super_admin=TRUE OR role='admin') AND is_active", tg)
    return bool(r)

def build_router():
    from aiogram import Router, F
    from aiogram.filters import Command
    from aiogram.types import Message, CallbackQuery, ChatJoinRequest
    r = Router(name='groupchats')

    @r.message(Command('bind'))
    async def bind(m: Message):
        p = await pool()
        async with p.acquire() as c:
            if not await is_admin(c, m.from_user.id): return
            if m.chat.type not in ('group', 'supergroup'):
                return await m.answer('این دستور را داخل خودِ گروه بفرستید (ربات باید ادمین گروه باشد).')
            arg = (m.text or '').split(None, 1)[1] if len((m.text or '').split(None, 1)) > 1 else ''
            houses = [(h['id'], h['name']) for h in await c.fetch("SELECT id, name FROM houses")]
            t = parse_bind_target(arg, houses, S['canon'])
            if not t: return await m.answer(HELP_BIND(houses))
            await ensure_tables()
            key = 'westeros' if t[0] == 'westeros' else '%s:%s' % (t[0], t[1])
            await c.execute("""INSERT INTO chat_groups(key,kind,ref,title,chat_id,bound_at) VALUES($1,$2,$3,$4,$5,NOW())
                               ON CONFLICT(key) DO UPDATE SET chat_id=$5,title=$4,bound_at=NOW()""", key, t[0], str(t[1]), m.chat.title or t[2], m.chat.id)
        await m.answer('🏰 این گپ به «%s» گره خورد. با شروع بازی لینک‌ها فقط برای اعضای شایسته فرستاده می‌شود.' % t[2])
        kick()

    @r.message(Command('names'))
    async def names(m: Message):
        p = await pool()
        async with p.acquire() as c:
            if not await is_admin(c, m.from_user.id): return
            houses = [(h['id'], h['name']) for h in await c.fetch("SELECT id, name FROM houses")]
        await m.answer(HELP_BIND(houses))

    @r.channel_post(Command('setchannel'))
    async def setchannel(m: Message):
        # sent inside the announcement channel (bot must be admin there with post rights)
        p = await pool()
        async with p.acquire() as c:
            await ensure_tables()
            await c.execute("""INSERT INTO chat_groups(key,kind,ref,title,chat_id,bound_at) VALUES('announce','announce','',$1,$2,NOW())
                               ON CONFLICT(key) DO UPDATE SET chat_id=$2,title=$1,bound_at=NOW()""", m.chat.title or 'بیانیه', m.chat.id)
        try: await S['bot'].send_message(m.chat.id, '📜 این کانال، کانال بیانیه‌ها شد.')
        except Exception: pass

    @r.message(Command('badword'))
    async def badword(m: Message):
        p = await pool()
        async with p.acquire() as c:
            if not await is_admin(c, m.from_user.id): return
            await c.execute("CREATE TABLE IF NOT EXISTS chat_badwords(word TEXT PRIMARY KEY)")
            parts = (m.text or '').split(None, 2)
            if len(parts) >= 3 and parts[1] in ('add', 'اضافه'):
                await c.execute("INSERT INTO chat_badwords(word) VALUES($1) ON CONFLICT DO NOTHING", parts[2].strip()); S['bw'] = None
                return await m.answer('اضافه شد.')
            if len(parts) >= 3 and parts[1] in ('del', 'حذف'):
                await c.execute("DELETE FROM chat_badwords WHERE word=$1", parts[2].strip()); S['bw'] = None
                return await m.answer('حذف شد.')
            rows = await c.fetch("SELECT word FROM chat_badwords")
        await m.answer('کلمه‌های افزوده: ' + (' ، '.join(x['word'] for x in rows) or 'هیچ') + '\n/badword add کلمه\n/badword del کلمه')

    @r.message(Command('ba'))
    async def ba(m: Message):
        bot = S['bot']
        if m.from_user is None: return
        src = m.reply_to_message
        if not src:
            return await m.reply('روی بیانیه (متن یا عکس‌دار) ریپلای بزنید و /ba بفرستید.')
        text = src.text or src.caption or ''
        p = await pool()
        async with p.acquire() as c:
            me = await c.fetchrow("SELECT id, username, castle_name FROM players WHERE telegram_id=$1 AND is_active", m.from_user.id)
            ch = await c.fetchrow("SELECT chat_id FROM chat_groups WHERE key='announce'")
            if not me: return
            if not ch: return await m.reply('کانال بیانیه هنوز بسته نشده؛ داخل کانال /setchannel بفرستید (ربات باید ادمین کانال باشد).')
            try:
                await c.execute("CREATE TABLE IF NOT EXISTS chat_badwords(word TEXT PRIMARY KEY)")
                extra = [x['word'] for x in await c.fetch("SELECT word FROM chat_badwords")]
            except Exception: extra = []
            bad = banwords.find_bad(text, extra)
            if bad:
                return await m.reply('🚫 این بیانیه در شأن دربار نیست و در کانال گذاشته نشد. زبانتان را مهذب کنید و دوباره بفرستید.')
            if not (text.strip() or src.photo or src.video or src.document or src.animation):
                return await m.reply('پیامِ بی‌محتوا را نمی‌گذارم.')
            try:
                await bot.copy_message(chat_id=ch['chat_id'], from_chat_id=m.chat.id, message_id=src.message_id)
            except Exception as e:
                log.warning('ba: %r', e)
                return await m.reply('نشد؛ مطمئن شوید ربات در کانال ادمین است و اجازهٔ ارسال پیام دارد.')
            await m.reply('📜 بیانیه عیناً در کانال گذاشته شد.')
            # who is named in it?
            try:
                profs = [dict(x) for x in await c.fetch("SELECT owner_player_id AS player_id, character_name FROM character_profiles WHERE owner_player_id IS NOT NULL")]
                hit = find_mentions(text, profs, me['id'])
                sender_ch = await char_name(c, me['id'], me['username'])
                sp = charvoice.profile_for(sender_ch) if sender_ch else dict(hon='یکی از بزرگان', name='')
                for pid in hit:
                    t = await c.fetchrow("SELECT id, telegram_id, castle_name FROM players WHERE id=$1 AND telegram_id IS NOT NULL", pid)
                    if not t: continue
                    tch = await char_name(c, pid)
                    tp = charvoice.profile_for(tch)
                    excerpt = text.strip().replace('\n', ' ')[:180]
                    msg = '📜 %s %s، %s %s بیانیه‌ای منتشر کرد و در آن از نام تو یاد شده است:\n«%s»' % (tp['hon'], tp['name'], sp['hon'], sp['name'], excerpt)
                    cc = S['canon'](t['castle_name']) if t['castle_name'] else None
                    g = await c.fetchrow("SELECT chat_id FROM chat_groups WHERE key=$1 AND chat_id IS NOT NULL", 'castle:%s' % cc) if cc else None
                    sent = False
                    if g:
                        try:
                            await bot.send_message(g['chat_id'], '<a href="tg://user?id=%s">%s</a>' % (t['telegram_id'], tp['name']) + '، ' + msg.split('، ', 1)[1], parse_mode='HTML'); sent = True
                        except Exception: pass
                    if not sent:
                        try: await bot.send_message(t['telegram_id'], msg)
                        except Exception: pass
            except Exception as e:
                log.warning('ba mentions: %r', e)

    @r.message(Command('groups'))
    async def groups(m: Message):
        if m.chat.type != 'private': return
        p = await pool()
        async with p.acquire() as c:
            if not await is_admin(c, m.from_user.id): return
            await ensure_tables()
            players = await load_players(c)
            desired = compute_desired(players, [dict(x) for x in await c.fetch("SELECT player_id, house_id FROM chat_guests")])
            houses = {str(h['id']): h['name'] for h in await c.fetch("SELECT id,name FROM houses")}
            bound = {x['key']: x for x in await c.fetch("SELECT * FROM chat_groups")}
        lines = []
        for k in sorted(desired):
            kind, ref = (k.split(':', 1) + [''])[:2]
            nm = 'وستروس' if kind == 'westeros' else houses.get(ref, ref) if kind == 'house' else (REGION_FA.get(ref, ref) if kind == 'region' else ref)
            lines.append('%s %s (%d نفر) — %s' % (('🏠' if kind == 'house' else ('🗺' if kind == 'region' else '🏰')), nm, len(desired[k]), '✅ بسته' if k in bound and bound[k]['chat_id'] else '⚠️ هنوز /bind نشده'))
        await m.answer('\n'.join(lines) or 'هنوز خاندان یا اقلیمی با دو بازیکن یا بیشتر نیست.')

    @r.message(Command('mylinks'))
    async def mylinks(m: Message):
        if m.chat.type != 'private': return
        p = await pool()
        async with p.acquire() as c:
            if not await game_running(c): return await m.answer('بازی هنوز آغاز نشده؛ لینک‌ها با آغاز بازی می‌رسند.')
            await c.execute("UPDATE chat_members SET status='removed' WHERE telegram_id=$1 AND status IN ('invited','left')", m.from_user.id)
        kick(); await reconcile()
        await m.answer('🕊 اگر گپی برای تو باز است، لینکش همین الان رسید.')

    @r.chat_join_request()
    async def join_req(jr: ChatJoinRequest):
        bot = S['bot']; p = await pool()
        link = jr.invite_link.invite_link if jr.invite_link else None
        ok = False
        async with p.acquire() as c:
            row = await c.fetchrow("""SELECT m.group_key, m.player_id, m.telegram_id, g.title FROM chat_members m
                                      JOIN chat_groups g ON g.key=m.group_key
                                      WHERE m.invite_link=$1 AND m.status='invited' AND g.chat_id=$2""", link, jr.chat.id) if link else None
            if row and row['telegram_id'] == jr.from_user.id:
                players = await load_players(c)
                guests = [dict(x) for x in await c.fetch("SELECT player_id, house_id FROM chat_guests")]
                if row['player_id'] in compute_desired(players, guests).get(row['group_key'], set()):
                    ok = True
            if ok:
                try: await bot.approve_chat_join_request(jr.chat.id, jr.from_user.id)
                except Exception as e: log.warning('approve: %r', e); ok = False
            if ok:
                await c.execute("UPDATE chat_members SET status='joined', joined_at=NOW() WHERE group_key=$1 AND player_id=$2", row['group_key'], row['player_id'])
                try: await bot.revoke_chat_invite_link(jr.chat.id, link)
                except Exception: pass
                ch = await char_name(c, row['player_id'])
                if row['group_key'] == 'westeros':
                    try: await bot.send_message(jr.from_user.id, '🌍 به تالار وستروس خوش آمدی! این گپِ همگانی است؛ مؤدب بمان، الفاظ نامناسب پیام را پاک می‌کند و سه تخلف یعنی نیم‌ساعت سکوت.')
                    except Exception: pass
                    return
                try:
                    fa = str(ch or '').split('|')[0].strip() or (jr.from_user.full_name or '')
                    await asyncio.sleep(1.5)
                    await set_tag(jr.chat.id, jr.from_user.id, fa)
                    prof = charvoice.profile_for(ch) if ch else None
                    if prof: await bot.send_message(jr.chat.id, '🏰 %s %s به تالار پیوست.' % (prof['hon'], prof['name']))
                except Exception: pass
                try: await bot.send_message(jr.from_user.id, charvoice.welcome_text(ch, row['title']))
                except Exception: pass
            else:
                try: await bot.decline_chat_join_request(jr.chat.id, jr.from_user.id)
                except Exception: pass
                admins = await c.fetch("SELECT telegram_id FROM players WHERE is_super_admin=TRUE AND telegram_id IS NOT NULL")
                for a in admins:
                    try: await bot.send_message(a['telegram_id'], '🚫 ورود غیرمجاز به گپ «%s» رد شد (کاربر %s، @%s).' % (jr.chat.title, jr.from_user.id, jr.from_user.username or '-'))
                    except Exception: pass

    @r.callback_query(F.data.startswith('gc:'))
    async def decide(q: CallbackQuery):
        _, act, rid = q.data.split(':')
        p = await pool(); bot = S['bot']
        async with p.acquire() as c:
            req = await c.fetchrow("SELECT * FROM chat_travel_requests WHERE id=$1", int(rid))
            me = await c.fetchrow("SELECT id, house_id, is_super_admin, role FROM players WHERE telegram_id=$1 AND is_active", q.from_user.id)
            if not req or not me or (me['house_id'] != req['host_house_id'] and not me['is_super_admin']):
                return await q.answer('این درخواست به تو مربوط نیست.', show_alert=True)
            if req['status'] != 'pending':
                return await q.answer('این درخواست پیش‌تر پاسخ گرفته.', show_alert=True)
            if act == 'ok':
                await c.execute("UPDATE chat_travel_requests SET status='approved' WHERE id=$1", req['id'])
                await c.execute("INSERT INTO chat_guests(player_id,house_id,character_name,home_castle) VALUES($1,$2,$3,$4) ON CONFLICT DO NOTHING",
                                req['player_id'], req['host_house_id'], req['character_name'], req['home_castle'])
            else:
                await c.execute("UPDATE chat_travel_requests SET status='rejected' WHERE id=$1", req['id'])
            tr = await c.fetchrow("SELECT telegram_id FROM players WHERE id=$1", req['player_id'])
        who = charvoice.profile_for(req['character_name'])
        try: await q.message.edit_text(q.message.text + ('\n\n✅ پذیرفته شد.' if act == 'ok' else '\n\n❌ رد شد.'))
        except Exception: pass
        await q.answer('انجام شد')
        if tr and tr['telegram_id'] and act != 'ok':
            try: await bot.send_message(tr['telegram_id'], '🚪 دروازه‌بانِ آن دژ درخواستِ %s %s را نپذیرفت.' % (who['hon'], who['name']))
            except Exception: pass
        if act == 'ok': await reconcile(force=False)

    @r.message(F.text & ~F.text.startswith('/'))
    async def voice(m: Message):
        bot = S['bot']
        if m.from_user is None or m.from_user.is_bot: return
        text = m.text or ''
        if m.chat.type != 'private':
            me = S.get('me')
            if me is None:
                me = S['me'] = await bot.get_me()
            uname = '@' + (me.username or '')
            addressed = (uname.lower() in text.lower()) or (m.reply_to_message and m.reply_to_message.from_user and m.reply_to_message.from_user.id == me.id) \
                        or any(w in text for w in ('شوالیه', 'ربات'))
            if not addressed: return
            text = text.replace(uname, '')
        if m.chat.type == 'private':
            import groupchats2 as _g2
            if await _g2.try_pending_reply(m): return
        if not charvoice.cooldown_ok((m.chat.id, m.from_user.id), 25): return
        p = await pool(); ch = None
        try:
            async with p.acquire() as c:
                pl = await c.fetchrow("SELECT id, username FROM players WHERE telegram_id=$1 AND is_active", m.from_user.id)
                if pl: ch = await char_name(c, pl['id'], pl['username'])
        except Exception: pass
        try:
            import westeros as _w  # DODV24
            _inw, _pc = await _w.ws_persona(m.from_user.id)
            if _inw: ch = _pc
        except Exception: pass
        await m.reply(charvoice.reply_for(ch, text))
    import groupchats2 as _g2
    _g2.register(r)
    return r

def setup(dp, bot, pool_getter, canon, region, base_url=None):
    S.update(bot=bot, pool_getter=pool_getter, canon=canon, region=region, kick=asyncio.Event(), base_url=base_url)
    dp.include_router(build_router())

async def on_app_startup(app):
    app['chat_task'] = asyncio.create_task(loop_task())
    try:
        import groupchats2 as _g2
        app['chat_task2'] = asyncio.create_task(_g2.set_admin_menus())
    except Exception: pass

async def on_app_cleanup(app):
    t = app.get('chat_task')
    if t: t.cancel()
