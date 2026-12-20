# -*- coding: utf-8 -*-
"""Trial: /trial (reply) -> accuser picks the charge -> members vote guilty/innocent for 3 minutes -> verdict."""
import asyncio, html, logging, random, time
import charvoice
import groupchats as g

log = logging.getLogger("trial")
CHARGES = ['🗡 خیانت به تاج', '💰 دزدی از خزانه', '🍷 مستی در تالار', '💔 پیمان‌شکنی', '🕷 توطئه و دسیسه', '🐓 لافِ بی‌جا', '🍖 خوردنِ سهمِ دیگران']
PUNISH = ['سه روز ممنوع‌الشراب در تالار.', 'شستنِ همهٔ ظرف‌های سفرهٔ لُرد به مدت یک هفته.', 'بلند خواندنِ سرودِ خاندان در میدان شهر.', 'نگهبانیِ شب بر بالای برجِ باد.',
          'جریمهٔ یک جام شراب برای همهٔ حاضران!', 'بوسیدنِ اسبِ پیر لُرد، پیش چشم همه.']
CLEAR = ['بی‌گناه! هفت خدا گواه‌اند و تالار سر خم می‌کند.', 'دادگاه او را بی‌گناه می‌داند؛ متهم با سربلندی بیرون رفت.', 'اتهام در هم شکست؛ شاکی باید معذرت بخواهد!']
DURATION = 180
MIN_VOTES = 3
_trials = {}
_seq = [0]

def tally(votes):
    gl = sum(1 for v in votes.values() if v == 'g'); iv = sum(1 for v in votes.values() if v == 'i')
    return gl, iv

def verdict(votes):
    gl, iv = tally(votes)
    if gl + iv < MIN_VOTES: return 'quorum', gl, iv
    if gl > iv: return 'guilty', gl, iv
    if iv > gl: return 'innocent', gl, iv
    return 'tie', gl, iv

def body(t, final=None):
    gl, iv = tally(t['votes'])
    s = '⚖️ دادگاهِ تالار\nمتهم: %s\nاتهام: %s\nشاکی: %s\n\n🟥 مجرم: %d    🟩 بی‌گناه: %d' % (html.escape(t['accused']), t['charge'], html.escape(t['accuser']), gl, iv)
    if final: s += '\n\n' + final
    else: s += '\n\n(رأی‌گیری تا چند دقیقهٔ دیگر؛ شاکی و متهم رأی نمی‌دهند)'
    return s

async def display(c, tg, fb):
    try:
        import westeros as _w  # DODV24
        _x = await _w.ws_name(c, tg)
        if _x: return _x
    except Exception: pass
    r = await c.fetchrow("SELECT id, username FROM players WHERE telegram_id=$1 AND is_active", tg)
    if not r: return (fb or 'مهمان')
    ch = await g.char_name(c, r['id'], r['username'])
    if ch:
        p = charvoice.profile_for(ch); return '%s %s' % (p['hon'], p['name'])
    return fb

def kb_vote(tid):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder(); kb.button(text='🟥 مجرم', callback_data='gct:v:%s:g' % tid); kb.button(text='🟩 بی‌گناه', callback_data='gct:v:%s:i' % tid); kb.adjust(2)
    return kb.as_markup()

async def close(tid):
    await asyncio.sleep(DURATION)
    t = _trials.get(tid)
    if not t or t['closed']: return
    t['closed'] = True
    v, gl, iv = verdict(t['votes'])
    if v == 'guilty': fin = '⚖️ حکم: مجرم! مجازات: ' + random.choice(PUNISH)
    elif v == 'innocent': fin = '⚖️ حکم: ' + random.choice(CLEAR)
    elif v == 'tie': fin = '⚖️ آرا مساوی شد؛ دادگاه رأی نداد و متهم آزاد است… فعلاً.'
    else: fin = '⚖️ حدنصاب رأی (%d نفر) نرسید؛ دادگاه تعطیل شد.' % MIN_VOTES
    try: await g.S['bot'].edit_message_text(body(t, fin), chat_id=t['chat'], message_id=t['mid'], parse_mode='HTML')
    except Exception as e: log.warning('close edit: %r', e)

def register(r):
    from aiogram import F
    from aiogram.filters import Command
    from aiogram.types import Message, CallbackQuery
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    @r.message(Command('trial'))
    async def trial(m: Message):
        if m.chat.type == 'private': return await m.reply('دادگاه فقط در تالار برگزار می‌شود.')
        tgt = m.reply_to_message.from_user if (m.reply_to_message and m.reply_to_message.from_user) else None
        if not tgt or tgt.is_bot or tgt.id == m.from_user.id: return await m.reply('روی پیامِ متهم ریپلای بزن و /trial بفرست. ⚖️')
        if not charvoice.cooldown_ok((m.chat.id, 'trial'), 30): return
        p = await g.pool()
        async with p.acquire() as c:
            an = await display(c, m.from_user.id, m.from_user.first_name); bn = await display(c, tgt.id, tgt.first_name)
        if not an or not bn: return await m.reply('هر دو طرف باید بازیکنِ ثبت‌شده باشند.')
        _seq[0] += 1; tid = _seq[0]
        _trials[tid] = dict(chat=m.chat.id, mid=None, a_tg=m.from_user.id, b_tg=tgt.id, accuser=an, accused=bn, charge=None, votes={}, closed=False, started=False)
        kb = InlineKeyboardBuilder()
        for i, ch in enumerate(CHARGES): kb.button(text=ch, callback_data='gct:c:%s:%s' % (tid, i))
        kb.adjust(2)
        msg = await m.reply('⚖️ %s، اتهامِ %s را انتخاب کن:' % (html.escape(an), html.escape(bn)), reply_markup=kb.as_markup(), parse_mode='HTML')
        _trials[tid]['mid'] = msg.message_id

    @r.callback_query(F.data.startswith('gct:'))
    async def cb(q: CallbackQuery):
        _, act, stid, arg = q.data.split(':'); tid = int(stid)
        t = _trials.get(tid)
        if not t: return await q.answer('این دادگاه تمام شده یا ربات از نو راه افتاده.', show_alert=True)
        if act == 'c':
            if q.from_user.id != t['a_tg']: return await q.answer('فقط شاکی می‌تواند اتهام را برگزیند.', show_alert=True)
            if t['started']: return await q.answer()
            t['started'] = True; t['charge'] = CHARGES[int(arg)]
            await q.message.edit_text(body(t), reply_markup=kb_vote(tid), parse_mode='HTML')
            asyncio.create_task(close(tid)); return await q.answer('دادگاه آغاز شد')
        if t['closed'] or not t['started']: return await q.answer('رأی‌گیری بسته است.', show_alert=True)
        if q.from_user.id in (t['a_tg'], t['b_tg']): return await q.answer('شاکی و متهم رأی نمی‌دهند.', show_alert=True)
        p = await g.pool()
        async with p.acquire() as c:
            ok = await c.fetchval("SELECT 1 FROM players WHERE telegram_id=$1 AND is_active", q.from_user.id)
        if False: return await q.answer('فقط بازیکنان رأی می‌دهند.', show_alert=True)
        t['votes'][q.from_user.id] = arg
        try: await q.message.edit_text(body(t), reply_markup=kb_vote(tid), parse_mode='HTML')
        except Exception: pass
        await q.answer('رأی ثبت شد')
