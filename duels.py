# -*- coding: utf-8 -*-
"""Duels: /duel (reply) -> pick kind -> target accepts -> both send scenarios via bot -> admin judges -> result posted."""
import asyncio, html, logging, random
import charvoice
import groupchats as g

log = logging.getLogger("duels")
KINDS = {'sword': '⚔️ شمشیر', 'bow': '🏹 تیراندازی', 'joust': '🐎 نیزه‌بازی', 'wit': '🗣 مناظره', 'wine': '🍷 شرب‌خوری', 'dice': '🎲 شانس'}
_pend = {}   # telegram_id -> duel id (waiting for scenario text)
_ready = {'ok': False}
DDL = ["""CREATE TABLE IF NOT EXISTS chat_duels(id SERIAL PRIMARY KEY, chat_id BIGINT, a_tg BIGINT, b_tg BIGINT, a_name TEXT, b_name TEXT, kind TEXT,
        status TEXT DEFAULT 'choosing', sc_a TEXT, sc_b TEXT, created_at TIMESTAMPTZ DEFAULT NOW())"""]
WIN_LINES = ['🏆 %s از میدان سربلند بیرون آمد و %s سر خم کرد! (دوئل %s)', '🏆 تماشاگران هلهله کردند: %s پیروز شد! %s با شرافت شکست را پذیرفت. (دوئل %s)',
             '🏆 کلاغ‌ها خبر را پراکندند: %s برنده‌ی دوئل %s شد؛ %s به خاک افتاد، اما شرف از دست نرفت.']

def mention(tg, name): return '<a href="tg://user?id=%s">%s</a>' % (tg, html.escape(str(name)))

def result_text(winner, loser, kind, draw=False):
    k = KINDS.get(kind, kind)
    if draw: return '⚖️ دوئل %s میان %s و %s با تساوی پایان یافت؛ هر دو سرافراز.' % (k, html.escape(winner), html.escape(loser))
    t = random.choice(WIN_LINES)
    if t.count('%s') == 3 and 'برنده‌ی دوئل' in t: return t % (html.escape(winner), k, html.escape(loser))
    return t % (html.escape(winner), html.escape(loser), k)

async def ensure():
    if _ready['ok']: return
    p = await g.pool()
    async with p.acquire() as c:
        for q in DDL: await c.execute(q)
    _ready['ok'] = True

async def display(c, tg, fallback):
    try:
        import westeros as _w  # DODV24
        _x = await _w.ws_name(c, tg)
        if _x: return _x
    except Exception: pass
    r = await c.fetchrow("SELECT id, username FROM players WHERE telegram_id=$1 AND is_active", tg)
    if not r: return (fallback or 'مهمان')  # DODV11
    ch = await g.char_name(c, r['id'], r['username'])
    if ch:
        p = charvoice.profile_for(ch); return '%s %s' % (p['hon'], p['name'])
    return fallback

async def admins(c):
    return [x['telegram_id'] for x in await c.fetch("SELECT telegram_id FROM players WHERE is_super_admin=TRUE AND is_active AND telegram_id IS NOT NULL")]

async def try_scenario(m):
    did = _pend.get(m.from_user.id)
    if not did or not m.text: return False
    txt = m.text.strip()
    if txt in ('لغو', 'cancel'):
        _pend.pop(m.from_user.id, None); await m.reply('ارسال سناریو لغو شد.'); return True
    if len(txt) > 1500: await m.reply('سناریو حداکثر ۱۵۰۰ حرف است.'); return True
    await ensure(); p = await g.pool(); bot = g.S['bot']
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    async with p.acquire() as c:
        d = await c.fetchrow("SELECT * FROM chat_duels WHERE id=$1", did)
        if not d or d['status'] != 'accepted':
            _pend.pop(m.from_user.id, None); await m.reply('این دوئل دیگر باز نیست.'); return True
        col = 'sc_a' if m.from_user.id == d['a_tg'] else 'sc_b' if m.from_user.id == d['b_tg'] else None
        if not col: return False
        await c.execute("UPDATE chat_duels SET %s=$2 WHERE id=$1" % col, did, txt)
        d = await c.fetchrow("SELECT * FROM chat_duels WHERE id=$1", did)
        adm = await admins(c)
    _pend.pop(m.from_user.id, None)
    me = d['a_name'] if col == 'sc_a' else d['b_name']
    await m.reply('📜 سناریویت به راوی رسید.')
    for a in adm:
        try: await bot.send_message(a, '📜 سناریوی دوئل #%s (%s)\nاز: %s\n\n%s' % (did, KINDS.get(d['kind'], d['kind']), me, txt))
        except Exception as e: log.warning('sc to admin: %r', e)
    if d['sc_a'] and d['sc_b']:
        kb = InlineKeyboardBuilder()
        kb.button(text='🏆 ' + d['a_name'], callback_data='gcd:w:%s:a' % did)
        kb.button(text='🏆 ' + d['b_name'], callback_data='gcd:w:%s:b' % did)
        kb.button(text='⚖️ مساوی', callback_data='gcd:w:%s:d' % did)
        kb.adjust(1)
        for a in adm:
            try: await bot.send_message(a, '⚖️ هر دو سناریو رسید. نتیجهٔ دوئل #%s (%s) چیست؟\n%s ⚔️ %s' % (did, KINDS.get(d['kind'], d['kind']), d['a_name'], d['b_name']), reply_markup=kb.as_markup())
            except Exception: pass
    return True

def register(r):
    from aiogram import F
    from aiogram.filters import Command
    from aiogram.types import Message, CallbackQuery
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    @r.message(Command('duel'))
    async def duel(m: Message):
        if m.chat.type == 'private': return await m.reply('دوئل را در تالار بخوان! روی پیامِ حریفت ریپلای بزن و /duel بفرست. ⚔️')
        tgt = m.reply_to_message.from_user if (m.reply_to_message and m.reply_to_message.from_user) else None
        if not tgt or tgt.is_bot or tgt.id == m.from_user.id: return await m.reply('روی پیامِ حریفت ریپلای بزن و /duel بفرست. ⚔️')
        if not charvoice.cooldown_ok((m.chat.id, m.from_user.id, 'duel'), 20): return
        await ensure(); p = await g.pool()
        async with p.acquire() as c:
            an = await display(c, m.from_user.id, m.from_user.first_name); bn = await display(c, tgt.id, tgt.first_name)
            if not an or not bn: return await m.reply('هر دو طرف باید بازیکنِ ثبت‌شده باشند.')
            did = await c.fetchval("INSERT INTO chat_duels(chat_id,a_tg,b_tg,a_name,b_name) VALUES($1,$2,$3,$4,$5) RETURNING id", m.chat.id, m.from_user.id, tgt.id, an, bn)
        kb = InlineKeyboardBuilder()
        for k, v in KINDS.items(): kb.button(text=v, callback_data='gcd:k:%s:%s' % (did, k))
        kb.adjust(2)
        await m.reply('⚔️ %s، حریف را به دوئل می‌خوانی؛ نوع دوئل را انتخاب کن:' % html.escape(an), reply_markup=kb.as_markup(), parse_mode='HTML')

    @r.callback_query(F.data.startswith('gcd:'))
    async def cb(q: CallbackQuery):
        parts = q.data.split(':'); act, did = parts[1], int(parts[2])
        await ensure(); p = await g.pool(); bot = g.S['bot']
        async with p.acquire() as c:
            d = await c.fetchrow("SELECT * FROM chat_duels WHERE id=$1", did)
            if not d: return await q.answer('دوئل پیدا نشد.', show_alert=True)
            if act == 'k':
                if q.from_user.id != d['a_tg']: return await q.answer('فقط دوئل‌کننده می‌تواند انتخاب کند.', show_alert=True)
                if d['status'] != 'choosing': return await q.answer('پیش‌تر انتخاب شده.', show_alert=True)
                kind = parts[3]
                if kind not in KINDS: return await q.answer()
                await c.execute("UPDATE chat_duels SET kind=$2, status='pending' WHERE id=$1", did, kind)
                kb = InlineKeyboardBuilder(); kb.button(text='✅ می‌پذیرم', callback_data='gcd:ok:%s' % did); kb.button(text='❌ رد می‌کنم', callback_data='gcd:no:%s' % did); kb.adjust(2)
                await q.message.edit_text('⚔️ %s تو را به دوئل «%s» می‌خواند، %s!\nمی‌پذیری؟' % (html.escape(d['a_name']), KINDS[kind], mention(d['b_tg'], d['b_name'])), reply_markup=kb.as_markup(), parse_mode='HTML')
                return await q.answer()
            if act in ('ok', 'no'):
                if q.from_user.id != d['b_tg']: return await q.answer('این دعوت برای تو نیست.', show_alert=True)
                if d['status'] != 'pending': return await q.answer('پیش‌تر پاسخ داده شده.', show_alert=True)
                if act == 'no':
                    await c.execute("UPDATE chat_duels SET status='declined' WHERE id=$1", did)
                    await q.message.edit_text('🛡 %s دوئل را نپذیرفت. گاهی صبر هم شجاعت است.' % html.escape(d['b_name']), parse_mode='HTML')
                    return await q.answer()
                await c.execute("UPDATE chat_duels SET status='accepted' WHERE id=$1", did)
                if d['kind'] in ('dice', 'wine'):  # DODV15
                    await _alter(c)
                    st0 = auto_init(d)
                    await c.execute("UPDATE chat_duels SET choices=$2 WHERE id=$1", did, json.dumps(st0))
                    await q.message.edit_text(auto_text(d, st0), reply_markup=auto_kb(d, st0), parse_mode='HTML')
                    return await q.answer()
                if d['kind'] == 'joust':  # DODV14
                    await _alter(c)
                    await q.message.edit_text(joust_text(d, {}), reply_markup=joust_kb(did), parse_mode='HTML')
                    return await q.answer()
                kb = InlineKeyboardBuilder(); kb.button(text='📜 ارسال سناریو', callback_data='gcd:sc:%s' % did)
                await q.message.edit_text('✅ دوئل «%s» پذیرفته شد: %s ⚔️ %s\nهر دو سناریوی خود را از طریق دکمهٔ زیر به ربات بسپارید؛ ربات آن را به راوی می‌رساند.' % (KINDS[d['kind']], html.escape(d['a_name']), html.escape(d['b_name'])), reply_markup=kb.as_markup(), parse_mode='HTML')
                return await q.answer()
            if act in ('dc', 'wn'):  # DODV15
                return await auto_cb(q, c, d, did, parts)
            if act == 'js':  # DODV14
                return await joust_cb(q, c, d, did, parts)
            if act == 'sc':
                if q.from_user.id not in (d['a_tg'], d['b_tg']): return await q.answer('این دوئل مال تو نیست.', show_alert=True)
                if d['status'] != 'accepted': return await q.answer('دوئل بسته شده.', show_alert=True)
                _pend[q.from_user.id] = did
                try: await bot.send_message(q.from_user.id, '📜 سناریوی خودت را برای دوئل «%s» بنویس و بفرست (حداکثر ۱۵۰۰ حرف). برای انصراف بنویس: لغو' % KINDS[d['kind']])
                except Exception: return await q.answer('اول ربات را در پیوی استارت کن.', show_alert=True)
                return await q.answer('پیامت را در پیوی ربات بنویس.')
            if act == 'w':
                if not await g.is_admin(c, q.from_user.id): return await q.answer('فقط راوی.', show_alert=True)
                row = await c.fetchrow("UPDATE chat_duels SET status='done' WHERE id=$1 AND status='accepted' RETURNING *", did)
                if not row: return await q.answer('پیش‌تر نتیجه اعلام شده.', show_alert=True)
                w = parts[3]
                if w == 'a': txt = result_text(row['a_name'], row['b_name'], row['kind'])
                elif w == 'b': txt = result_text(row['b_name'], row['a_name'], row['kind'])
                else: txt = result_text(row['a_name'], row['b_name'], row['kind'], draw=True)
                try: await bot.send_message(row['chat_id'], txt, parse_mode='HTML')
                except Exception as e: log.warning('result post: %r', e)
                try: await q.message.edit_text(q.message.text + '\n\n✅ اعلام شد.')
                except Exception: pass
                return await q.answer('اعلام شد')


# ---------- DODV14: joust ----------
ZONES = {'head': ('سر', 3), 'chest': ('سینه', 2), 'flank': ('پهلو', 1)}
_alt = {'ok': False}

async def _alter(c):
    if _alt['ok']: return
    await c.execute("ALTER TABLE chat_duels ADD COLUMN IF NOT EXISTS choices TEXT DEFAULT '{}'")
    _alt['ok'] = True

def joust_kb(did):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    for k, (n, _) in ZONES.items(): b.button(text='🛡 سپر: ' + n, callback_data='gcd:js:%s:s:%s' % (did, k))
    for k, (n, _) in ZONES.items(): b.button(text='🗡 نیزه: ' + n, callback_data='gcd:js:%s:l:%s' % (did, k))
    b.adjust(3, 3)
    return b.as_markup()

def joust_text(d, ch):
    def mark(tg): return '✅ آماده' if ch.get(str(tg), {}).get('s') and ch.get(str(tg), {}).get('l') else '⏳ در انتخاب'
    return ('🐎 نیزه‌بازی: %s ⚔️ %s\n\nهر دو نفر پنهانی انتخاب کنید:\n🛡 سپر را کدام سمت بگیرید؟ (سر / سینه / پهلو)\n🗡 نیزه را به کجا هدف بگیرید؟\n'
            '(هر دو انتخاب لازم است؛ حریف نمی‌بیند. ضربه به سر ۳، سینه ۲، پهلو ۱ امتیاز؛ اگر حریف همان‌جا سپر گرفته باشد ضربه گرفته می‌شود.)\n\n%s: %s\n%s: %s'
            % (html.escape(d['a_name']), html.escape(d['b_name']), html.escape(d['a_name']), mark(d['a_tg']), html.escape(d['b_name']), mark(d['b_tg'])))

def joust_resolve(d, ch):
    a, b = ch[str(d['a_tg'])], ch[str(d['b_tg'])]
    def hit(att, de): return 0 if att['l'] == de['s'] else ZONES[att['l']][1]
    pa, pb = hit(a, b), hit(b, a)
    return pa, pb

def joust_story(d, ch, pa, pb):
    a, b = ch[str(d['a_tg'])], ch[str(d['b_tg'])]
    A, B = html.escape(d['a_name']), html.escape(d['b_name'])
    def line(n, att, de, p, o):
        if p == 0: return '🛡 سپرِ %s ضربهٔ نیزه به %s را گرفت.' % (o, ZONES[att['l']][0])
        return '💥 نیزهٔ %s به %s %s نشست (%d امتیاز).' % (n, o, ZONES[att['l']][0], p)
    s = '🐎 نیزه‌بازی %s ⚔️ %s\n\n' % (A, B)
    s += '%s: سپر %s، نیزه به %s\n%s: سپر %s، نیزه به %s\n\n' % (A, ZONES[a['s']][0], ZONES[a['l']][0], B, ZONES[b['s']][0], ZONES[b['l']][0])
    s += line(A, a, b, pa, B) + '\n' + line(B, b, a, pb, A) + '\n\n'
    if pa > pb: s += '🏆 %s پیروزِ میدان شد و %s از اسب فرو افتاد!' % (A, B)
    elif pb > pa: s += '🏆 %s پیروزِ میدان شد و %s از اسب فرو افتاد!' % (B, A)
    else: s += '⚖️ نیزه‌ها در هم شکست؛ مساوی! هر دو سرافراز از میدان بیرون رفتند.'
    return s

async def joust_cb(q, c, d, did, parts):
    import json
    if d['kind'] != 'joust': return await q.answer()
    if q.from_user.id not in (d['a_tg'], d['b_tg']): return await q.answer('فقط دو نیزه‌دار انتخاب می‌کنند.', show_alert=True)
    if d['status'] != 'accepted': return await q.answer('نیزه‌بازی بسته شده.', show_alert=True)
    what, zone = parts[3], parts[4]
    if what not in ('s', 'l') or zone not in ZONES: return await q.answer()
    await _alter(c)
    done = None
    async with c.transaction():
        row = await c.fetchrow("SELECT * FROM chat_duels WHERE id=$1 FOR UPDATE", did)
        if row['status'] != 'accepted': return await q.answer('نیزه‌بازی بسته شده.', show_alert=True)
        ch = json.loads(row['choices'] or '{}')
        ch.setdefault(str(q.from_user.id), {})[what] = zone
        await c.execute("UPDATE chat_duels SET choices=$2 WHERE id=$1", did, json.dumps(ch))
        ready = all(ch.get(str(t), {}).get('s') and ch.get(str(t), {}).get('l') for t in (row['a_tg'], row['b_tg']))
        if ready:
            await c.execute("UPDATE chat_duels SET status='done' WHERE id=$1", did)
            done = (row, ch)
    if done:
        row, ch = done; pa, pb = joust_resolve(row, ch)
        try: await q.message.edit_text(joust_story(row, ch, pa, pb), parse_mode='HTML')
        except Exception as e: log.warning('joust edit: %r', e)
        return await q.answer('نبرد آغاز شد!')
    try: await q.message.edit_text(joust_text(row, ch), reply_markup=joust_kb(did), parse_mode='HTML')
    except Exception: pass
    mine = ch.get(str(q.from_user.id), {})
    return await q.answer('انتخاب تو — سپر: %s | نیزه: %s' % (ZONES[mine['s']][0] if 's' in mine else '…', ZONES[mine['l']][0] if 'l' in mine else '…'))


# ---------- DODV15: dice + wine ----------
import json, random as _rnd
WINE_BAD = ['%s زیر میز رفت و آواز بلبل خواند! 🥴', '%s با صورت در جام افتاد و تالار از خنده ترکید! 🍷', '%s چنان مست شد که لُرد را «بابا» صدا کرد! 😵']

def auto_init(d):
    a, b = str(d['a_tg']), str(d['b_tg'])
    if d['kind'] == 'dice': return {'r': {}}
    return {'tol': {a: _rnd.randint(8, 14), b: _rnd.randint(8, 14)}, 'lv': {a: 0, b: 0}, 'cups': {a: 0, b: 0}, 'bread': {a: 2, b: 2}, 'turn': a}

def auto_kb(d, st):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    b = InlineKeyboardBuilder()
    if d['kind'] == 'dice':
        b.button(text='🎲 تاس بینداز', callback_data='gcd:dc:%s:r' % d['id'])
    else:
        b.button(text='🍷 بنوش', callback_data='gcd:wn:%s:d' % d['id']); b.button(text='🍞 نان بخور', callback_data='gcd:wn:%s:b' % d['id']); b.button(text='🏳️ تسلیم', callback_data='gcd:wn:%s:q' % d['id'])
        b.adjust(2, 1)
    return b.as_markup()

def _name(d, tg): return d['a_name'] if str(tg) == str(d['a_tg']) else d['b_name']

def auto_text(d, st):
    A, B = html.escape(d['a_name']), html.escape(d['b_name'])
    if d['kind'] == 'dice':
        def s(tg, n): return ('🎲 %s' % st['r'][str(tg)]) if str(tg) in st['r'] else '⏳ منتظر'
        return '🎲 دوئل شانس: %s ⚔️ %s\n\nهرکس تاسِ بیست‌وجهیِ خود را بیندازد؛ عدد بزرگ‌تر برنده است.\n\n%s: %s\n%s: %s' % (A, B, A, s(d['a_tg'], 0), B, s(d['b_tg'], 0))
    def hint(tg):
        k = str(tg); r = st['lv'][k] / float(st['tol'][k])
        return '😐 هشیار' if r < 0.4 else '🙂 سرخوش' if r < 0.7 else '🥴 تلوتلو'
    return ('🍷 دوئل شرب‌خوری: %s ⚔️ %s\n\nنوبتی بنوشید؛ هر جام کمی مستت می‌کند. «نان» از مستی می‌کاهد (هرکس ۲ نان دارد). هر که تاب نیاورد زیر میز می‌رود و می‌بازد.\n\n'
            '%s: %d جام، %s، نان %d\n%s: %d جام، %s، نان %d\n\nنوبتِ %s'
            % (A, B, A, st['cups'][str(d['a_tg'])], hint(d['a_tg']), st['bread'][str(d['a_tg'])], B, st['cups'][str(d['b_tg'])], hint(d['b_tg']), st['bread'][str(d['b_tg'])], html.escape(_name(d, st['turn']))))

async def auto_cb(q, c, d, did, parts):
    kind = 'dice' if parts[1] == 'dc' else 'wine'
    if d['kind'] != kind: return await q.answer()
    if q.from_user.id not in (d['a_tg'], d['b_tg']): return await q.answer('این دوئل مال تو نیست.', show_alert=True)
    act = parts[3]; me = str(q.from_user.id); other = str(d['b_tg'] if q.from_user.id == d['a_tg'] else d['a_tg'])
    await _alter(c); end = None; note = None
    async with c.transaction():
        row = await c.fetchrow("SELECT * FROM chat_duels WHERE id=$1 FOR UPDATE", did)
        if row['status'] != 'accepted': return await q.answer('دوئل بسته شده.', show_alert=True)
        st = json.loads(row['choices'] or '{}')
        if not st: st = auto_init(row)
        if kind == 'dice':
            if me in st['r']: return await q.answer('تاس خودت را انداخته‌ای.', show_alert=True)
            st['r'][me] = _rnd.randint(1, 20)
            if len(st['r']) == 2:
                ra, rb = st['r'][str(row['a_tg'])], st['r'][str(row['b_tg'])]
                if ra == rb: st['r'] = {}; note = 'هر دو %d آوردید! تاس‌ها دوباره باید بیفتند.' % ra
                else: end = (row['a_name'], row['b_name'], ra, rb) if ra > rb else (row['b_name'], row['a_name'], rb, ra)
            else: note = 'تاس تو: %d' % st['r'][me]
        else:
            if st['turn'] != me: return await q.answer('نوبت تو نیست.', show_alert=True)
            if act == 'q': end = (_name(row, other), _name(row, me), None, 'تسلیم')
            elif act == 'b':
                if st['bread'][me] <= 0: return await q.answer('نانت تمام شد!', show_alert=True)
                st['bread'][me] -= 1; st['lv'][me] = max(0, st['lv'][me] - _rnd.randint(1, 3)); st['turn'] = other; note = 'نان خوردی؛ سبک‌تر شدی.'
            else:
                st['cups'][me] += 1; st['lv'][me] += _rnd.randint(1, 3); st['turn'] = other
                if st['lv'][me] > st['tol'][me]: end = (_name(row, other), _name(row, me), None, 'مست')
                else: note = 'جام %d را سر کشیدی.' % st['cups'][me]
        if end: await c.execute("UPDATE chat_duels SET status='done', choices=$2 WHERE id=$1", did, json.dumps(st))
        else: await c.execute("UPDATE chat_duels SET choices=$2 WHERE id=$1", did, json.dumps(st))
    if end:
        w, l, x, y = end; W, L = html.escape(w), html.escape(l)
        if kind == 'dice': s = '🎲 دوئل شانس: %s ⚔️ %s\n\n%s: %s | %s: %s\n\n🏆 %s برندهٔ تاس‌هاست و بخت با او یار بود!' % (html.escape(row['a_name']), html.escape(row['b_name']), W, x, L, y, W)
        elif y == 'تسلیم': s = '🍷 دوئل شرب‌خوری\n\n🏳️ %s تسلیم شد؛ 🏆 %s برنده است و جامش هنوز پر است!' % (L, W)
        else: s = '🍷 دوئل شرب‌خوری\n\n%s\n\n🏆 %s برنده است؛ او هنوز سرِ پاست!' % (_rnd.choice(WINE_BAD) % L, W)
        try: await q.message.edit_text(s, parse_mode='HTML')
        except Exception as e: log.warning('auto edit: %r', e)
        return await q.answer('پایان!')
    try: await q.message.edit_text(auto_text(row, st), reply_markup=auto_kb(row, st), parse_mode='HTML')
    except Exception: pass
    return await q.answer(note or 'ثبت شد')
