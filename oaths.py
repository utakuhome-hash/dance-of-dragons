# -*- coding: utf-8 -*-
"""Oaths: /oath [text] (optionally reply to someone) -> witnesses press a button -> sealed after 2 witnesses; swearer may break it; /oaths lists."""
import html, json, logging, random
import charvoice
import groupchats as g

log = logging.getLogger("oaths")
NEED = 2
DEFAULTS = ['سوگند می‌خورم به هفت چهره، که نانِ مهمان را نخورم و شمشیرم را بر دوست نکشم. ⚔️', 'به نام پدر و مادر و جنگجو، قولم از سنگِ دیوار محکم‌تر است. 🛡',
            'به خونِ اژدها و به آهنِ شمشیر، تا پای جان.', 'به شرفم و به کلاغ‌ها، تا هر وقت که زمستان بخواهد.']
BREAK = ['💔 %s سوگندش را شکست! کلاغ‌ها خبر را تا آن سوی دریای تنگ می‌برند.', '💔 قولِ %s از سنگ نبود؛ شکست! شاهدان سر تکان دادند.', '💔 نامِ %s از امروز در دفتر پیمان‌شکنان نوشته شد.']
_ready = {'ok': False}
DDL = ["""CREATE TABLE IF NOT EXISTS chat_oaths(id SERIAL PRIMARY KEY, chat_id BIGINT, tg BIGINT, name TEXT, to_name TEXT, text TEXT,
        status TEXT DEFAULT 'pending', witnesses TEXT DEFAULT '{}', created_at TIMESTAMPTZ DEFAULT NOW())"""]
ST = {'pending': '🕯 در انتظار شاهد', 'sealed': '✅ مُهر شده', 'broken': '💔 شکسته'}

async def ensure():
    if _ready['ok']: return
    p = await g.pool()
    async with p.acquire() as c:
        for q in DDL: await c.execute(q)
    _ready['ok'] = True

async def display(c, tg, fb):
    try:
        import westeros as _w  # DODV24
        _x = await _w.ws_name(c, tg)
        if _x: return _x
    except Exception: pass
    r = await c.fetchrow("SELECT id, username FROM players WHERE telegram_id=$1 AND is_active", tg)
    if not r: return fb or 'مهمان'
    ch = await g.char_name(c, r['id'], r['username'])
    if ch:
        p = charvoice.profile_for(ch); return '%s %s' % (p['hon'], p['name'])
    return fb or 'مهمان'

def render(o):
    w = json.loads(o['witnesses'] or '{}')
    s = '📜 سوگند %s\n' % html.escape(o['name'])
    if o['to_name']: s += 'در پیشگاهِ %s\n' % html.escape(o['to_name'])
    s += '\n«%s»\n\n%s' % (html.escape(o['text']), ST.get(o['status'], o['status']))
    if o['status'] == 'pending': s += ' (%d/%d)' % (len(w), NEED)
    if w: s += '\nشاهدان: ' + '، '.join(html.escape(x) for x in w.values())
    return s

def kb(o):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    if o['status'] == 'pending': b.button(text='🕯 شهادت می‌دهم', callback_data='gco:w:%s' % o['id'])
    if o['status'] in ('pending', 'sealed'): b.button(text='💔 شکستن سوگند', callback_data='gco:b:%s' % o['id'])
    b.adjust(1)
    return b.as_markup() if o['status'] in ('pending', 'sealed') else None

def register(r):
    from aiogram import F
    from aiogram.filters import Command, CommandObject
    from aiogram.types import Message, CallbackQuery

    @r.message(Command('oath'))
    async def oath(m: Message, command: CommandObject):
        if m.chat.type == 'private': return await m.reply('سوگند را در تالار بخور تا شاهد داشته باشی. 📜')
        if not charvoice.cooldown_ok((m.chat.id, m.from_user.id, 'oath'), 20): return
        text = (command.args or '').strip() or random.choice(DEFAULTS)
        if len(text) > 300: return await m.reply('سوگند حداکثر ۳۰۰ حرف باشد.')
        try:
            import banwords
            if banwords.find_bad(text, []): return await m.reply('سوگند باید پاکیزه باشد. 🙏')
        except Exception: pass
        await ensure(); p = await g.pool()
        tgt = m.reply_to_message.from_user if (m.reply_to_message and m.reply_to_message.from_user and not m.reply_to_message.from_user.is_bot) else None
        async with p.acquire() as c:
            nm = await display(c, m.from_user.id, m.from_user.first_name)
            tn = await display(c, tgt.id, tgt.first_name) if tgt and tgt.id != m.from_user.id else None
            row = await c.fetchrow("INSERT INTO chat_oaths(chat_id,tg,name,to_name,text) VALUES($1,$2,$3,$4,$5) RETURNING *", m.chat.id, m.from_user.id, nm, tn, text)
        await m.reply(render(row), reply_markup=kb(row), parse_mode='HTML')

    @r.message(Command('oaths'))
    async def oaths(m: Message):
        await ensure(); p = await g.pool()
        async with p.acquire() as c:
            rows = await c.fetch("SELECT * FROM chat_oaths WHERE chat_id=$1 AND status IN ('sealed','broken') ORDER BY id DESC LIMIT 6", m.chat.id)
        if not rows: return await m.reply('هنوز سوگندی مُهر نشده است. با /oath شروع کن. 📜')
        await m.reply('📚 دفترِ سوگندها:\n\n' + '\n\n'.join('%s %s\n«%s»' % (ST[o['status']][:1], html.escape(o['name']), html.escape(o['text'][:120])) for o in rows), parse_mode='HTML')

    @r.callback_query(F.data.startswith('gco:'))
    async def cb(q: CallbackQuery):
        _, act, sid = q.data.split(':'); oid = int(sid)
        await ensure(); p = await g.pool()
        async with p.acquire() as c:
            o = await c.fetchrow("SELECT * FROM chat_oaths WHERE id=$1", oid)
            if not o: return await q.answer('پیدا نشد.', show_alert=True)
            if act == 'w':
                if o['status'] != 'pending': return await q.answer('این سوگند بسته است.', show_alert=True)
                if q.from_user.id == o['tg']: return await q.answer('شاهدِ سوگندِ خودت نمی‌شوی!', show_alert=True)
                w = json.loads(o['witnesses'] or '{}')
                w[str(q.from_user.id)] = await display(c, q.from_user.id, q.from_user.first_name)
                st = 'sealed' if len(w) >= NEED else 'pending'
                o = await c.fetchrow("UPDATE chat_oaths SET witnesses=$2, status=$3 WHERE id=$1 RETURNING *", oid, json.dumps(w, ensure_ascii=False), st)
                try: await q.message.edit_text(render(o), reply_markup=kb(o), parse_mode='HTML')
                except Exception: pass
                return await q.answer('شهادت ثبت شد' if st == 'pending' else 'سوگند مُهر شد ✅')
            if act == 'b':
                if q.from_user.id != o['tg']: return await q.answer('فقط سوگندخورنده.', show_alert=True)
                if o['status'] not in ('pending', 'sealed'): return await q.answer()
                was = o['status']
                o = await c.fetchrow("UPDATE chat_oaths SET status='broken' WHERE id=$1 RETURNING *", oid)
                try: await q.message.edit_text(render(o), parse_mode='HTML')
                except Exception: pass
                if was == 'sealed':
                    try: await g.S['bot'].send_message(o['chat_id'], random.choice(BREAK) % html.escape(o['name']), parse_mode='HTML')
                    except Exception as e: log.warning('break post: %r', e)
                return await q.answer('سوگند شکسته شد')
