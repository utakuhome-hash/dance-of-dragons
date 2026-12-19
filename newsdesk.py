# -*- coding: utf-8 -*-
"""News desk: war / battle / obituary drafts -> super-admin approval -> Westeros + house chats."""
import asyncio, logging, re
import charvoice, banwords
import groupchats as g

log = logging.getLogger("newsdesk")
HOUSE_EN = {'استارک': 'stark', 'لنیستر': 'lannister', 'تارگرین': 'targaryen', 'تالی': 'tully', 'آرین': 'arryn', 'باراتیون': 'baratheon', 'گریجوی': 'greyjoy',
            'مارتل': 'martell', 'تایرل': 'tyrell', 'هایتاور': 'hightower', 'ولاریون': 'velaryon', 'ولاریان': 'velaryon'}
_edit = {}   # admin telegram_id -> news id
DDL = ["""CREATE TABLE IF NOT EXISTS chat_news(id SERIAL PRIMARY KEY, kind TEXT, text TEXT, status TEXT DEFAULT 'draft', house_ids INT[] DEFAULT '{}', created_at TIMESTAMPTZ DEFAULT NOW())"""]
_ready = {'ok': False}

def motto_of(house_name):
    k = HOUSE_EN.get(str(house_name or '').strip().replace('خاندان ', ''))
    return charvoice.MOTTO.get(k, '')

# ---------- pure text builders ----------
def text_declared(house, target, commander):
    m = motto_of(house)
    t = '⚔️ سپاهِ خاندان %s به‌سوی «%s» به راه افتاد!' % (house, target)
    if commander: t += '\nفرماندهٔ لشکر: %s.' % commander
    if m: t += '\n«%s.»' % m
    return t

def text_result(house, target, winner, note):
    if winner == 'attacker': head = '🏆 در نبرد «%s»، سپاهِ خاندان %s پیروز شد.' % (target, house)
    elif winner == 'defender': head = '🛡 در نبرد «%s»، مدافعان ایستادند و سپاهِ خاندان %s عقب نشست.' % (target, house)
    else: head = '⚖️ نبرد «%s» با خاندان %s بی‌برنده پایان یافت؛ هر دو سو زخمی ماندند.' % (target, house)
    if note: head += '\n\n' + str(note).strip()[:400]
    return head

def text_death(character_name, cause):
    p = charvoice.profile_for(character_name)
    t = '🕯 %s %s از میان ما رفت' % (p['hon'], p['name'])
    if cause: t += ': ' + cause.strip()[:200]
    else: t += '.'
    return t + '\n«%s.» ' % p['motto'] + 'شمع‌ها روشن؛ یادش گرامی.'

# ---------- db ----------
async def ensure():
    if _ready['ok']: return
    p = await g.pool()
    async with p.acquire() as c:
        for q in DDL: await c.execute(q)
    _ready['ok'] = True

async def house_ids_for(c, names):
    ids = []
    for n in names:
        if not n: continue
        r = await c.fetchrow("SELECT id FROM houses WHERE name=$1", n)
        if r: ids.append(r['id'])
    return ids

async def draft(kind, text, house_ids):
    await ensure(); bot = g.S['bot']; p = await g.pool()
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    async with p.acquire() as c:
        nid = await c.fetchval("INSERT INTO chat_news(kind,text,house_ids) VALUES($1,$2,$3) RETURNING id", kind, text, list(set(house_ids)))
        admins = [r['telegram_id'] for r in await c.fetch("SELECT telegram_id FROM players WHERE is_super_admin=TRUE AND is_active AND telegram_id IS NOT NULL")]
    await send_draft(nid, text, admins)

async def send_draft(nid, text, admins):
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    kb.button(text='✅ انتشار', callback_data='gcn:ok:%s' % nid)
    kb.button(text='✏️ ویرایش', callback_data='gcn:ed:%s' % nid)
    kb.button(text='❌ رد', callback_data='gcn:no:%s' % nid)
    kb.adjust(3)
    for a in admins:
        try: await g.S['bot'].send_message(a, '📰 پیش‌نویس خبر (#%s):\n\n%s' % (nid, text), reply_markup=kb.as_markup())
        except Exception as e: log.warning('draft dm: %r', e)

async def publish(nid):
    await ensure(); bot = g.S['bot']; p = await g.pool()
    async with p.acquire() as c:
        row = await c.fetchrow("UPDATE chat_news SET status='published' WHERE id=$1 AND status='draft' RETURNING text, house_ids", nid)
        if not row: return False
        keys = ['westeros'] + ['house:%s' % h for h in (row['house_ids'] or [])]
        chats = [r['chat_id'] for r in await c.fetch("SELECT chat_id FROM chat_groups WHERE key = ANY($1::text[]) AND chat_id IS NOT NULL", keys)]
    for ch in chats:
        try: await bot.send_message(ch, row['text'])
        except Exception as e: log.warning('publish: %r', e)
    return True

# ---------- hooks from main.py ----------
async def on_campaign(campaign_id, kind):
    try:
        p = await g.pool()
        async with p.acquire() as c:
            r = await c.fetchrow("""SELECT m.target, m.mission, m.commander_name, sh.name AS house, r.winner, r.result_note
                                    FROM military_campaigns m LEFT JOIN houses sh ON sh.id=m.sender_house_id
                                    LEFT JOIN military_campaign_results r ON r.campaign_id=m.id WHERE m.id=$1""", campaign_id)
            if not r or not r['target']: return
            canon = g.S['canon'](r['target'])
            th = None
            if canon:
                for h in await c.fetch("SELECT id, name, castle FROM houses"):
                    if h['castle'] and g.S['canon'](h['castle']) == canon: th = h; break
            ids = await house_ids_for(c, [r['house']]) + ([th['id']] if th else [])
        house = r['house'] or 'ناشناس'
        if kind == 'declared':
            if r['mission'] != 'attack': return
            await draft('war', text_declared(house, r['target'], r['commander_name']), ids)
        else:
            await draft('battle', text_result(house, r['target'], r['winner'], r['result_note']), ids)
    except Exception as e:
        log.warning('on_campaign: %r', e)

def fire_campaign(campaign_id, kind):
    try: asyncio.create_task(on_campaign(int(campaign_id), kind))
    except Exception: pass

# ---------- handlers ----------
async def try_edit(m):
    nid = _edit.get(m.from_user.id)
    if not nid or not m.text: return False
    _edit.pop(m.from_user.id, None)
    if m.text.strip() in ('لغو', 'cancel'):
        await m.reply('ویرایش لغو شد.'); return True
    if banwords.find_bad(m.text):
        await m.reply('🚫 متن نامناسب است؛ دوباره از دکمهٔ ✏️ شروع کن.'); return True
    p = await g.pool()
    async with p.acquire() as c:
        ok = await c.fetchval("UPDATE chat_news SET text=$2 WHERE id=$1 AND status='draft' RETURNING id", nid, m.text.strip()[:1500])
    if not ok:
        await m.reply('این خبر دیگر پیش‌نویس نیست.'); return True
    await send_draft(nid, m.text.strip()[:1500], [m.from_user.id])
    return True

def register(r):
    from aiogram import F
    from aiogram.filters import Command
    from aiogram.types import Message, CallbackQuery

    @r.callback_query(F.data.startswith('gcn:'))
    async def decide(q: CallbackQuery):
        _, act, sid = q.data.split(':'); nid = int(sid)
        p = await g.pool()
        async with p.acquire() as c:
            if not await g.is_admin(c, q.from_user.id): return await q.answer('دسترسی نداری.', show_alert=True)
            st = await c.fetchval("SELECT status FROM chat_news WHERE id=$1", nid)
        if st != 'draft': return await q.answer('این خبر پیش‌تر تعیین تکلیف شده.', show_alert=True)
        if act == 'ok':
            ok = await publish(nid)
            try: await q.message.edit_text(q.message.text + ('\n\n✅ منتشر شد.' if ok else '\n\n(پیشتر منتشر شد)'))
            except Exception: pass
            return await q.answer('منتشر شد')
        if act == 'no':
            async with p.acquire() as c: await c.execute("UPDATE chat_news SET status='rejected' WHERE id=$1 AND status='draft'", nid)
            try: await q.message.edit_text(q.message.text + '\n\n❌ رد شد.')
            except Exception: pass
            return await q.answer('رد شد')
        _edit[q.from_user.id] = nid
        await q.answer()
        await g.S['bot'].send_message(q.from_user.id, '✏️ متن جدید خبر را بفرست (یا بنویس «لغو»).')

    @r.message(Command('death'))
    async def death(m: Message):
        if m.chat.type != 'private': return
        p = await g.pool()
        async with p.acquire() as c:
            if not await g.is_admin(c, m.from_user.id): return
            parts = (m.text or '').split(None, 1)
            if len(parts) < 2: return await m.reply('بنویس: /death نام کرکتر | علت (اختیاری)\nمثلاً: /death Daemon | در نبرد پیشانی‌سنگ')
            nm, _, cause = parts[1].partition('|')
            nm = nm.strip().lower()
            rows = await c.fetch("SELECT character_name, house FROM character_profiles WHERE LOWER(character_name) LIKE $1 LIMIT 5", '%' + nm + '%')
            if not rows: return await m.reply('کرکتری با این نام پیدا نشد.')
            if len(rows) > 1: return await m.reply('چند کرکتر پیدا شد؛ دقیق‌تر بنویس:\n' + '\n'.join(x['character_name'] for x in rows))
            ids = await house_ids_for(c, [rows[0]['house']])
        await draft('death', text_death(rows[0]['character_name'], cause), ids)
