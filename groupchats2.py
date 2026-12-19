# -*- coding: utf-8 -*-
"""Part 2: letters->chats with reply buttons, moderation, anonymous Westeros chat, /who, /news, events."""
import asyncio, hashlib, logging, re, time
import charvoice, banwords
import groupchats as g

log = logging.getLogger("groupchats2")
CAT_FA = {'personal': '✉️ شخصی', 'diplomacy': '🤝 دیپلماسی', 'marriage': '💍 ازدواج', 'trade': '⚖️ تجارت', 'military': '⚔️ نظامی', 'warning': '⚠️ هشدار'}
EPITHETS = ['مسافرِ نقاب‌دار', 'شوالیهٔ گمنام', 'سوارِ شبانه', 'کلاغِ خاکستری', 'بازرگانِ دورگرد', 'زائرِ هفت‌خدایی', 'نگهبانِ تنها', 'خنیاگرِ کوچ‌نشین',
            'سربازِ بی‌نام', 'مرد کوهستان', 'بانوی نقابدار', 'پیکِ بی‌پرچم', 'ملوانِ نمک‌خورده', 'رهگذرِ ریچ', 'پناهندهٔ شمال', 'نجیب‌زادهٔ گمشده']
WS = 'westeros'
_strikes = {}
_bound_cache = {'t': 0, 'm': {}}
_ident_cache = {}

# ---------- pure helpers ----------
def alias_for(pid, salt):
    h = int(hashlib.sha256(('%s:%s' % (pid, salt)).encode()).hexdigest(), 16)
    return '🎭 %s %02d' % (EPITHETS[h % len(EPITHETS)], (h // 97) % 100)

def letter_text(sender_char, rec_char, subject, body, category, anonymous, private):
    rp = charvoice.profile_for(rec_char) if rec_char else dict(hon='مهمان', name='')
    if anonymous: frm = 'ناشناس 🕊'
    else:
        sp = charvoice.profile_for(sender_char) if sender_char else dict(hon='', name='نامعلوم')
        frm = ('%s %s' % (sp['hon'], sp['name'])).strip()
    return ('📨 نامهٔ تازه برای %s %s\n%s · از: %s\nموضوع: %s\n\n%s%s' % (
        rp['hon'], rp['name'], CAT_FA.get(category, category), frm, subject, str(body)[:900],
        '' if private else '\n\n(این نامه شخصی نبود و در گپ خاندان گذاشته شد.)'))

def identity_terms(char_name, house_name, castle_name):
    terms = set()
    for part in str(char_name or '').split('|'):
        t = banwords.squash(part).replace(' ', '')
        if len(t) >= 3: terms.add(t)
    if char_name:
        for w in (charvoice.profile_for(char_name)['name'],):
            t = banwords.squash(w).replace(' ', '')
            if len(t) >= 3: terms.add(t)
        en = charvoice.english_key(char_name)
        if en and ' ' in en:
            t = banwords.squash(en.split(' ')[0]).replace(' ', '')
            if len(t) >= 3: terms.add(t)
    for w in (house_name, castle_name):
        t = banwords.squash(w or '').replace(' ', '')
        if len(t) >= 3: terms.add(t)
    return terms

def leaks_identity(text, terms):
    t = banwords.squash(text).replace(' ', '')
    return any(x in t for x in terms)

LINK_RE = re.compile(r'(t\.me/|telegram\.me/|@[A-Za-z0-9_]{4,}|https?://)', re.I)

# ---------- db helpers ----------
DDL2 = [
 "CREATE TABLE IF NOT EXISTS chat_letters(letter_id BIGINT PRIMARY KEY, is_private BOOLEAN DEFAULT TRUE)",
 "CREATE TABLE IF NOT EXISTS chat_pending(telegram_id BIGINT PRIMARY KEY, letter_id BIGINT, created_at TIMESTAMPTZ DEFAULT NOW())",
]
_ready = {'ok': False}
async def ensure2():
    if _ready['ok']: return
    p = await g.pool()
    async with p.acquire() as c:
        for q in g.DDL + DDL2: await c.execute(q)
    _ready['ok'] = True

async def bound_map(c):
    if time.time() - _bound_cache['t'] > 60:
        rows = await c.fetch("SELECT key, chat_id FROM chat_groups WHERE chat_id IS NOT NULL")
        _bound_cache['m'] = {r['chat_id']: r['key'] for r in rows}; _bound_cache['t'] = time.time()
    return _bound_cache['m']

async def player_by_tg(c, tg):
    return await c.fetchrow("""SELECT p.id, p.username, p.telegram_id, p.is_super_admin, p.role, p.house_id, p.castle_name, h.name AS house_name
                               FROM players p LEFT JOIN houses h ON h.id=p.house_id WHERE p.telegram_id=$1 AND p.is_active""", tg)

async def target_chat_for(c, pid):
    """house chat -> castle chat -> region chat for this player; None if none bound"""
    pl = await c.fetchrow("SELECT p.house_id, p.castle_name, h.name AS hn FROM players p LEFT JOIN houses h ON h.id=p.house_id WHERE p.id=$1", pid)
    if not pl: return None
    keys = []
    if pl['house_id']: keys.append('house:%s' % pl['house_id'])
    cc = g.S['canon'](pl['castle_name']) if pl['castle_name'] else None
    if cc: keys.append('castle:%s' % cc)
    rg = g.S['region'](pl['hn']) if pl['hn'] else None
    if rg and not str(rg).startswith('essos'): keys.append('region:%s' % rg)
    for k in keys:
        r = await c.fetchrow("SELECT chat_id FROM chat_groups WHERE key=$1 AND chat_id IS NOT NULL", k)
        if r: return r['chat_id']
    return None

# ---------- letters ----------
async def on_letter(letter_id, sender_pid, recipient_pid, subject, body, category, anonymous, private):
    try:
        await ensure2(); bot = g.S['bot']; p = await g.pool()
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        async with p.acquire() as c:
            await c.execute("INSERT INTO chat_letters(letter_id,is_private) VALUES($1,$2) ON CONFLICT DO NOTHING", letter_id, private)
            rec = await c.fetchrow("SELECT id, telegram_id, username FROM players WHERE id=$1 AND telegram_id IS NOT NULL", recipient_pid)
            if not rec: return
            sch = await g.char_name(c, sender_pid)
            rch = await g.char_name(c, recipient_pid, rec['username'])
            text = letter_text(sch, rch, subject, body, category, anonymous, private)
            chat = None if private else await target_chat_for(c, recipient_pid)
        kb = None
        if not anonymous:
            b = InlineKeyboardBuilder(); b.button(text='✍️ پاسخ', callback_data='gc:rp:%s' % letter_id); kb = b.as_markup()
        if chat:
            rp = charvoice.profile_for(rch) if rch else dict(name='گیرنده')
            try:
                await bot.send_message(chat, text.replace('نامهٔ تازه برای', 'نامهٔ تازه برای (به نام)', 1) if False else text, reply_markup=kb)
                try: await bot.send_message(rec['telegram_id'], '📨 نامه‌ای برایت آمد و در گپ خاندان گذاشته شد؛ از همان‌جا می‌توانی پاسخ بدهی.')
                except Exception: pass
                return
            except Exception as e:
                log.warning('letter to chat failed: %r', e)
        await bot.send_message(rec['telegram_id'], text, reply_markup=kb)
    except Exception as e:
        log.warning('on_letter: %r', e)

def fire_letter(letter_id, sender_pid, recipient_pid, subject, body, category, anonymous, private):
    try: asyncio.create_task(on_letter(letter_id, sender_pid, recipient_pid, subject, body, category, anonymous, private))
    except Exception: pass

async def try_pending_reply(m):
    """private chat: if this user pressed ✍️ پاسخ, turn the message into a letter."""
    try:
        await ensure2(); p = await g.pool(); bot = g.S['bot']
        async with p.acquire() as c:
            pend = await c.fetchrow("SELECT letter_id, created_at FROM chat_pending WHERE telegram_id=$1 AND created_at > NOW() - INTERVAL '30 minutes'", m.from_user.id)
            if not pend: return False
            txt = (m.text or '').strip()
            if txt in ('لغو', 'cancel'):
                await c.execute("DELETE FROM chat_pending WHERE telegram_id=$1", m.from_user.id)
                await m.reply('پاسخ لغو شد.'); return True
            me = await player_by_tg(c, m.from_user.id)
            lt = await c.fetchrow("SELECT id, sender_player_id, recipient_player_id, subject FROM game_letters WHERE id=$1", pend['letter_id'])
            if not me or not lt or lt['recipient_player_id'] != me['id']:
                await c.execute("DELETE FROM chat_pending WHERE telegram_id=$1", m.from_user.id); return False
            extra = [x['word'] for x in await c.fetch("SELECT word FROM chat_badwords")] if await c.fetchval("SELECT to_regclass('chat_badwords')") else []
            if banwords.find_bad(txt, extra):
                await m.reply('🚫 این پاسخ در شأن دربار نیست. مهذب‌تر بنویس یا بنویس «لغو».'); return True
            if not txt or len(txt) > 4000:
                await m.reply('متن پاسخ خالی یا بیش‌ازحد بلند است.'); return True
            was_private = await c.fetchval("SELECT is_private FROM chat_letters WHERE letter_id=$1", lt['id'])
            subj = ('Re: ' + str(lt['subject']))[:160]
            row = await c.fetchrow("""INSERT INTO game_letters(sender_player_id,recipient_player_id,subject,body,category,is_anonymous,created_at)
                                      VALUES($1,$2,$3,$4,'personal',FALSE,NOW()) RETURNING id""", me['id'], lt['sender_player_id'], subj, txt)
            await c.execute("DELETE FROM chat_pending WHERE telegram_id=$1", m.from_user.id)
        await m.reply('🕊 پاسخ نوشته شد و کلاغ به راه افتاد.')
        fire_letter(row['id'], me['id'], lt['sender_player_id'], subj, txt, 'personal', False, True if was_private is None else bool(was_private))
        return True
    except Exception as e:
        log.warning('pending reply: %r', e); return False

# ---------- moderation ----------
async def warn(bot, tg, text):
    try: await bot.send_message(tg, text)
    except Exception: pass

async def strike(bot, chat_id, user_id):
    from aiogram.types import ChatPermissions
    k = (chat_id, user_id); n = _strikes.get(k, 0) + 1; _strikes[k] = n
    if n >= 3:
        _strikes[k] = 0
        try:
            await bot.restrict_chat_member(chat_id, user_id, permissions=ChatPermissions(can_send_messages=False), until_date=int(time.time()) + 1800)
            await warn(bot, user_id, '🔇 به‌خاطر تکرار تخلف، ۳۰ دقیقه در این گپ ساکت شدی.')
        except Exception: pass

async def moderate(handler, m, data):
    """outer middleware for messages. returns None to stop the event."""
    try:
        if m.chat.type not in ('group', 'supergroup') or m.from_user is None:
            return await handler(m, data)
        bot = g.S['bot']; p = await g.pool()
        async with p.acquire() as c:
            bm = await bound_map(c)
            key = bm.get(m.chat.id)
            if not key: return await handler(m, data)
            is_ws = key == WS
            if m.new_chat_members or m.left_chat_member:
                if is_ws:
                    try: await m.delete()
                    except Exception: pass
                return None
            if m.from_user.is_bot: return await handler(m, data)
            me = await player_by_tg(c, m.from_user.id)
            if await g.is_admin(c, m.from_user.id):
                return await handler(m, data)
            text = m.text or m.caption or ''
            extra = []
            try:
                if await c.fetchval("SELECT to_regclass('chat_badwords')"):
                    extra = [x['word'] for x in await c.fetch("SELECT word FROM chat_badwords")]
            except Exception: pass
            bad = banwords.find_bad(text, extra) if text else None
            if bad:
                try: await m.delete()
                except Exception: pass
                await warn(bot, m.from_user.id, '🚫 پیامت به‌خاطر الفاظ نامناسب پاک شد. در تالار دربار مؤدب باش.')
                await strike(bot, m.chat.id, m.from_user.id)
                return None
            if not is_ws:
                return await handler(m, data)
            # ---------- Westeros: anonymous ----------
            ch = await g.char_name(c, me['id'], me['username']) if me else None
            terms = identity_terms(ch, me['house_name'] if me else None, me['castle_name'] if me else None) if me else set()
            reason = None
            if getattr(m, 'forward_origin', None) or getattr(m, 'forward_date', None): reason = 'فوروارد کردن'
            elif LINK_RE.search(text): reason = 'گذاشتن لینک یا آیدی'
            elif text and leaks_identity(text, terms): reason = 'فاش‌کردن هویت شخصیتت (نام کرکتر، خاندان یا قلعه‌ات)'
            elif not (m.text or m.photo or m.sticker or m.animation): reason = 'این نوع پیام'
            if reason:
                try: await m.delete()
                except Exception: pass
                await warn(bot, m.from_user.id, '🎭 در تالار وستروس همه ناشناس‌اند؛ پیامت به‌خاطر «%s» پاک شد.' % reason)
                if reason.startswith('فاش'): await strike(bot, m.chat.id, m.from_user.id)
                return None
            salt = hashlib.sha256(str(bot.token).encode()).hexdigest()[:12]
            alias = alias_for(me['id'] if me else m.from_user.id, salt)
            reply_to = m.reply_to_message.message_id if m.reply_to_message else None
            try:
                if m.text:
                    await bot.send_message(m.chat.id, '%s\n%s' % (alias, m.text), reply_to_message_id=reply_to)
                elif m.photo or m.animation:
                    await bot.copy_message(m.chat.id, m.chat.id, m.message_id, caption='%s\n%s' % (alias, m.caption or ''), reply_to_message_id=reply_to)
                else:
                    await bot.send_message(m.chat.id, alias, reply_to_message_id=reply_to)
                    await bot.copy_message(m.chat.id, m.chat.id, m.message_id)
                await m.delete()
            except Exception as e:
                log.warning('anon repost: %r', e)
            return None
    except Exception as e:
        log.warning('moderate: %r', e)
        try: return await handler(m, data)
        except Exception: return None

# ---------- events ----------
async def announce_ws(text):
    try:
        p = await g.pool()
        async with p.acquire() as c:
            r = await c.fetchrow("SELECT chat_id FROM chat_groups WHERE key=$1 AND chat_id IS NOT NULL", WS)
        if r: await g.S['bot'].send_message(r['chat_id'], text)
    except Exception as e: log.warning('announce_ws: %r', e)

async def on_marriage(gname, bname, gpid, bpid):
    try:
        await ensure2(); bot = g.S['bot']; p = await g.pool()
        gp = charvoice.profile_for(gname); bp = charvoice.profile_for(bname)
        gtxt = '💍 %s %s و %s %s پیمان زناشویی بستند. مبارک باشد!' % (gp['hon'], gp['name'], bp['hon'], bp['name'])
        await announce_ws(gtxt + '\nتاج و دربار بر این پیوند گواهی می‌دهند.')
        async with p.acquire() as c:
            chats = {x for x in [await target_chat_for(c, gpid), await target_chat_for(c, bpid)] if x}
        for ch in chats:
            try: await bot.send_message(ch, gtxt + '\n«%s.»' % charvoice.profile_for(gname)['motto'])
            except Exception: pass
    except Exception as e: log.warning('on_marriage: %r', e)

def fire_marriage(gname, bname, gpid, bpid):
    try: asyncio.create_task(on_marriage(gname, bname, gpid, bpid))
    except Exception: pass

def fire_start_announce():
    try: asyncio.create_task(announce_ws('🔔 شیپورها نواخته شد؛ بازی آغاز گشت! تاج‌ها بر سرها، شمشیرها در نیام. زمستان، آتش و خون در راه است.'))
    except Exception: pass

# ---------- handlers ----------
def register(r):
    from aiogram import F
    from aiogram.filters import Command
    from aiogram.types import Message, CallbackQuery, ChatMemberUpdated
    r.message.outer_middleware(moderate)

    @r.callback_query(F.data.startswith('gc:rp:'))
    async def reply_btn(q: CallbackQuery):
        lid = int(q.data.split(':')[2]); p = await g.pool()
        await ensure2()
        async with p.acquire() as c:
            lt = await c.fetchrow("SELECT l.id, l.recipient_player_id, l.subject, pl.telegram_id AS rtg FROM game_letters l JOIN players pl ON pl.id=l.recipient_player_id WHERE l.id=$1", lid)
            if not lt: return await q.answer('نامه پیدا نشد.', show_alert=True)
            if lt['rtg'] != q.from_user.id: return await q.answer('این نامه برای تو نیست.', show_alert=True)
            await c.execute("INSERT INTO chat_pending(telegram_id, letter_id, created_at) VALUES($1,$2,NOW()) ON CONFLICT(telegram_id) DO UPDATE SET letter_id=$2, created_at=NOW()", q.from_user.id, lid)
        await q.answer('پاسخت را در پیوی ربات بنویس.')
        try:
            await g.S['bot'].send_message(q.from_user.id, '✍️ پاسخ به نامهٔ «%s» را همین‌جا بنویس و بفرست. (برای انصراف بنویس: لغو)' % str(lt['subject'])[:80])
        except Exception:
            await q.answer('اول ربات را در پیوی استارت کن.', show_alert=True)

    @r.chat_member()
    async def cm(u: ChatMemberUpdated):
        if u.new_chat_member.status in ('left', 'kicked'):
            p = await g.pool()
            async with p.acquire() as c:
                key = (await bound_map(c)).get(u.chat.id)
                if key:
                    await c.execute("UPDATE chat_members SET status='left' WHERE group_key=$1 AND telegram_id=$2 AND status='joined'", key, u.new_chat_member.user.id)

    @r.message(Command('who'))
    async def who(m: Message):
        p = await g.pool()
        async with p.acquire() as c:
            bm = await bound_map(c)
            if bm.get(m.chat.id) == WS:
                return await m.reply('🎭 اینجا همه ناشناس‌اند.')
            if not await player_by_tg(c, m.from_user.id): return
            target = m.reply_to_message.from_user if (m.reply_to_message and m.reply_to_message.from_user) else m.from_user
            t = await player_by_tg(c, target.id)
            if not t: return await m.reply('این فرد بازیکن ثبت‌شده نیست.')
            ch = await g.char_name(c, t['id'], t['username'])
        pr = charvoice.profile_for(ch) if ch else None
        await m.reply('🎭 %s%s' % ((('%s %s' % (pr['hon'], pr['name'])) if pr else 'کرکتر ثبت نشده'), ('، خاندان ' + t['house_name']) if t['house_name'] else ''))

    @r.message(Command('news'))
    async def news(m: Message):
        p = await g.pool()
        async with p.acquire() as c:
            if not await g.is_admin(c, m.from_user.id): return
        txt = (m.text or '').split(None, 1)
        if len(txt) < 2: return await m.reply('/news متن خبر')
        await announce_ws('📣 ' + txt[1])
        await m.reply('خبر در تالار وستروس منتشر شد.')

    @r.message(Command('status'))
    async def status(m: Message):
        if m.chat.type != 'private': return
        p = await g.pool()
        async with p.acquire() as c:
            if not await g.is_admin(c, m.from_user.id): return
            await ensure2()
            rows = await c.fetch("""SELECT g.key, g.title, COUNT(*) FILTER (WHERE m.status='joined') j, COUNT(*) FILTER (WHERE m.status='invited') i,
                                           COUNT(*) FILTER (WHERE m.status='left') l FROM chat_groups g LEFT JOIN chat_members m ON m.group_key=g.key GROUP BY g.key, g.title ORDER BY g.key""")
        await m.answer('\n'.join('%s — عضو %s | منتظر %s | رفته %s' % (x['title'] or x['key'], x['j'], x['i'], x['l']) for x in rows) or 'گروهی بسته نشده.')
