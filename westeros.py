# -*- coding: utf-8 -*-
"""Westeros chat: separate persona (Lord/Lady) per player, hides the real game character inside the Westeros chat, plus fun /title command."""
import contextvars, html, logging, random
import charvoice
import groupchats as g

log = logging.getLogger("westeros")
CTX_WS = contextvars.ContextVar('dod_ws', default=False)
WS_KEY = 'westeros'
MALE = [('Aldric', 'آلدریک'), ('Torvin', 'تورین'), ('Edric', 'ادریک'), ('Harwin', 'هاروین'), ('Gawen', 'گاوِن'), ('Rolland', 'رولند'), ('Desmond', 'دزموند'), ('Garrick', 'گاریک'),
        ('Osric', 'اُسریک'), ('Beric', 'بریک'), ('Lyonel', 'لیونل'), ('Wendel', 'وندل'), ('Cedric', 'سدریک'), ('Tristan', 'تریستان'), ('Bryce', 'برایس'), ('Alester', 'آلستر'),
        ('Dunstan', 'دانستن'), ('Ronnet', 'رونت'), ('Haldon', 'هالدون'), ('Quentyn', 'کوئنتین'), ('Willem', 'ویلم'), ('Jasper', 'جاسپر')]
FEMALE = [('Elinor', 'الینور'), ('Alysanne', 'آلیسان'), ('Maris', 'ماریس'), ('Rhoslyn', 'روزلین'), ('Lyra', 'لیرا'), ('Jocelyn', 'جوسلین'), ('Sera', 'سرا'), ('Myrielle', 'میریل'),
          ('Daena', 'دینا'), ('Tyana', 'تایانا'), ('Cassana', 'کاسانا'), ('Rowena', 'روئینا'), ('Ysolde', 'ایزولد'), ('Bethany', 'بتانی'), ('Margot', 'مارگوت'), ('Serena', 'سرنا'),
          ('Brynn', 'برین'), ('Joanna', 'جوانا'), ('Calla', 'کالا'), ('Mya', 'میا'), ('Elaena', 'الینا'), ('Alys', 'آلیس')]
HOUSES = [('Ashford', 'آشفورد'), ('Brightwater', 'برایت‌واتر'), ('Cassel', 'کسل'), ('Dustin', 'داستین'), ('Estermont', 'استرمونت'), ('Florent', 'فلورنت'), ('Grandison', 'گرندیسون'),
          ('Hornwood', 'هورن‌وود'), ('Inchfield', 'اینچفیلد'), ('Lychester', 'لایچستر'), ('Mallister', 'مالیستر'), ('Norridge', 'نوریج'), ('Oakheart', 'اوک‌هارت'), ('Peake', 'پیک'),
          ('Royce', 'رویس'), ('Selmy', 'سلمی'), ('Tarbeck', 'تاربک'), ('Upcliff', 'آپ‌کلیف'), ('Vance', 'ونس'), ('Westerling', 'وسترلینگ'), ('Yronwood', 'آیرون‌وود'), ('Wylde', 'وایلد'),
          ('Stackspear', 'استک‌اسپیر'), ('Cafferen', 'کافرن'), ('Rowan', 'روآن'), ('Swann', 'سوان'), ('Crakehall', 'کریک‌هال'), ('Penrose', 'پنروز'), ('Caswell', 'کاسول'), ('Marbrand', 'مربرند')]
MOTTOS = ['شرف بالاتر از جان', 'وفا تا آخرین نفس', 'سپرِ ما تا سپیده‌دم', 'نامِ ما پایدار', 'خونِ ما نمی‌لرزد', 'هرگز تعظیمِ بی‌دلیل', 'با آتش و آهن، با شرف',
          'در سایهٔ دیوار، در نورِ حقیقت', 'زمین به یاد می‌آورد', 'هر پیمان، یک زنجیر']
TITLES = ['«نگهبانِ آخرین جامِ شراب»', '«پیشواز‌کنندهٔ کلاغ‌ها»', '«فاتحِ بزرگِ نان و پنیر»', '«شوالیهٔ شمشیرِ زنگ‌زده»', '«بانوی هزار دسیسه»', '«لُردِ سه‌بار مست»', '«پادشاهِ بی‌تاج و تخت»',
          '«رام‌کنندهٔ اسب‌های سرکش»', '«سردارِ سپاهِ بی‌سپاه»', '«حاکمِ میزِ پایین‌تالار»', '«شکارچیِ گوزنِ نایاب»', '«نگهبانِ کلید و قفل»', '«ملکهٔ بازارِ شایعات»', '«ریش‌سفیدِ دوستدارِ زمستان»',
          '«حافظِ سرودهای فراموش‌شده»', '«بزرگِ پیک‌های دیرکرده»', '«سواره‌نظامِ پیاده»', '«مشاورِ گوش‌به‌زنگِ قلعه»', '«دلاورِ سرِ سفره»', '«ارباب جام‌های لب‌ریز»', '«مأمورِ اجرای نقشه‌های ناتمام»',
          '«پیک شبِ بی‌ستاره»', '«پاسدارِ نردبانِ برج»', '«بانوی شمعِ آخرِ شب»', '«نایب‌السلطنهٔ آشپزخانه»', '«سرکردهٔ خروس‌های سحر»', '«جادوگرِ سکه‌های گمشده»', '«دلیرِ پشتِ دیوار»', '«سرورِ سرودخوانان»',
          '«میرِ مه و مرداب»', '«خاقانِ چاله‌های جاده»', '«آهنین‌دلِ بازار»', '«سرتیپِ تدارکاتِ جنگ‌های کوچک»', '«نگهبانِ تخت (وقتی شاه نیست)»', '«رییسِ انجمنِ بی‌خوابان»', '«فرمانروای جوجه‌اژدهاها»',
          '«شاعرِ دربارِ بی‌قافیه»', '«کلیددارِ زیرزمینِ شراب»', '«خزانه‌دارِ سکه‌های خیالی»', '«میزبانِ مهمانی‌های بی‌پایان»']
LINES = ['نامت در دفتر دربار وستروس ثبت است.', 'وستروس هیچ‌چیز را فراموش نمی‌کند.']
_ready = {'ok': False}
DDL = ["""CREATE TABLE IF NOT EXISTS chat_personas(player_id BIGINT PRIMARY KEY, gender TEXT, hon TEXT, first_fa TEXT, name_fa TEXT, name_en TEXT UNIQUE,
        locked BOOLEAN DEFAULT FALSE, rerolls INT DEFAULT 0, created_at TIMESTAMPTZ DEFAULT NOW())""",
       """CREATE TABLE IF NOT EXISTS chat_personas_tg(tg BIGINT PRIMARY KEY, gender TEXT, hon TEXT, first_fa TEXT, name_fa TEXT, name_en TEXT UNIQUE,
        locked BOOLEAN DEFAULT FALSE, rerolls INT DEFAULT 0, created_at TIMESTAMPTZ DEFAULT NOW())"""]
MIG = """INSERT INTO chat_personas_tg(tg,gender,hon,first_fa,name_fa,name_en,locked,rerolls)
         SELECT p.telegram_id, pe.gender, pe.hon, pe.first_fa, pe.name_fa, pe.name_en, pe.locked, pe.rerolls FROM chat_personas pe JOIN players p ON p.id=pe.player_id
         WHERE p.telegram_id IS NOT NULL ON CONFLICT DO NOTHING"""

def make_persona(gender, taken, rnd=random):
    pool = MALE if gender == 'm' else FEMALE
    hon_fa, hon_en = ('لرد', 'Lord') if gender == 'm' else ('لیدی', 'Lady')
    for _ in range(80):
        fe, ff = rnd.choice(pool); he, hf = rnd.choice(HOUSES)
        en = '%s %s %s' % (hon_en, fe, he)
        if en in taken: continue
        return dict(hon=hon_fa, first_fa=ff, name_fa='%s %s %s' % (hon_fa, ff, hf), name_en=en, surname=he.lower(), motto=MOTTOS[sum(map(ord, he)) % len(MOTTOS)])
    return None

def register_profile(row_hon, first_fa, name_en):
    """make charvoice.profile_for work for this persona"""
    try:
        charvoice.CH[name_en] = (row_hon, first_fa, LINES[0], LINES[1])
        sn = charvoice.surname_key(name_en)
        for he, _ in HOUSES:
            if he.lower() == sn: charvoice.MOTTO.setdefault(sn, MOTTOS[sum(map(ord, he)) % len(MOTTOS)])
    except Exception as e: log.warning('reg: %r', e)

async def ensure(c):
    if _ready['ok']: return
    for q in DDL: await c.execute(q)
    try: await c.execute(MIG)
    except Exception as e: log.warning('mig: %r', e)
    _ready['ok'] = True

async def persona_row(c, tg):
    await ensure(c)
    return await c.fetchrow("SELECT * FROM chat_personas_tg WHERE tg=$1", tg)

def install_wrapper():
    if getattr(g, '_orig_char_name', None): return
    g._orig_char_name = g.char_name
    async def char_name(c, player_id, username=None):
        if CTX_WS.get():
            tg = await c.fetchval("SELECT telegram_id FROM players WHERE id=$1", player_id)
            pr = await persona_row(c, tg) if tg else None
            if not pr: return None
            register_profile(pr['hon'], pr['first_fa'], pr['name_en'])
            return '%s | %s' % (pr['name_fa'], pr['name_en'])
        return await g._orig_char_name(c, player_id, username)
    g.char_name = char_name

async def ws_name(c, tg):
    """short display name (honorific + first name) if we are in the Westeros chat and tg has a persona"""
    if not CTX_WS.get(): return None
    pr = await persona_row(c, tg)
    if not pr: return None
    register_profile(pr['hon'], pr['first_fa'], pr['name_en'])
    return '%s %s' % (pr['hon'], pr['first_fa'])

async def ws_persona(tg):
    """(in_westeros, character_name_string_or_None) for the voice handler"""
    if not CTX_WS.get(): return False, None
    p = await g.pool()
    async with p.acquire() as c:
        pr = await persona_row(c, tg)
    if not pr: return True, None
    register_profile(pr['hon'], pr['first_fa'], pr['name_en'])
    return True, '%s | %s' % (pr['name_fa'], pr['name_en'])

async def display(c, tg, fb):
    x = await ws_name(c, tg)
    if x: return x
    if CTX_WS.get(): return fb or 'مهمان'
    r = await c.fetchrow("SELECT id, username FROM players WHERE telegram_id=$1 AND is_active", tg)
    if r:
        ch = await g.char_name(c, r['id'], r['username'])
        if ch:
            p = charvoice.profile_for(ch); return '%s %s' % (p['hon'], p['name'])
    return fb or 'مهمان'

def register(r):
    from aiogram import F
    from aiogram.filters import Command
    from aiogram.types import Message, CallbackQuery
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    import groupchats2 as _g2
    install_wrapper()

    async def ctx_mw(handler, event, data):
        try:
            msg = event if hasattr(event, 'chat') and not hasattr(event, 'data') else getattr(event, 'message', None)
            cid = msg.chat.id if msg is not None and msg.chat.type in ('group', 'supergroup') else None
            if cid is not None:
                p = await g.pool()
                async with p.acquire() as c:
                    bm = await _g2.bound_map(c)
                CTX_WS.set(bm.get(cid) == WS_KEY)
            else: CTX_WS.set(False)
        except Exception as e:
            log.warning('ctx: %r', e)
        return await handler(event, data)
    r.message.outer_middleware(ctx_mw); r.callback_query.outer_middleware(ctx_mw)

    async def in_ws(m):
        p = await g.pool()
        async with p.acquire() as c:
            return (await _g2.bound_map(c)).get(m.chat.id) == WS_KEY

    def shown(pr): return '🏰 %s\n(%s)' % (html.escape(pr['name_fa']), html.escape(pr['name_en']))

    @r.message(Command('character'))
    async def character(m: Message):
        if m.chat.type == 'private' or not await in_ws(m): return await m.reply('این دستور فقط در گپ وستروس است. 🏰')
        p = await g.pool()
        async with p.acquire() as c:
            pr = await persona_row(c, m.from_user.id)
        if pr and pr['locked']: return await m.reply('🎭 تو در وستروس «%s» هستی.\n%s' % (html.escape(pr['name_fa']), html.escape(pr['name_en'])), parse_mode='HTML')
        kb = InlineKeyboardBuilder(); kb.button(text='🤴 لرد', callback_data='gcw:g:%s:m' % m.from_user.id); kb.button(text='👸 لیدی', callback_data='gcw:g:%s:f' % m.from_user.id); kb.adjust(2)
        await m.reply('🎭 در وستروس هویتی جدا از بازی داری. لرد باشی یا لیدی؟', reply_markup=kb.as_markup())

    @r.callback_query(F.data.startswith('gcw:'))
    async def cb(q: CallbackQuery):
        _, act, tg, *rest = q.data.split(':')
        if q.from_user.id != int(tg): return await q.answer('این دکمه برای تو نیست.', show_alert=True)
        p = await g.pool()
        async with p.acquire() as c:
            me = q.from_user.id
            pr = await persona_row(c, me)
            if pr and pr['locked']: return await q.answer('هویتت قبلاً قطعی شده.', show_alert=True)
            if act in ('g', 'r'):
                gender = rest[0] if act == 'g' else (pr['gender'] if pr else 'm')
                if act == 'r' and pr and pr['rerolls'] >= 5: return await q.answer('سقف تعویض نام پر شد.', show_alert=True)
                taken = {x['name_en'] for x in await c.fetch("SELECT name_en FROM chat_personas_tg")}
                np_ = make_persona(gender, taken)
                if not np_: return await q.answer('نام آزاد نمانده؛ به راوی بگو.', show_alert=True)
                await c.execute("""INSERT INTO chat_personas_tg(tg,gender,hon,first_fa,name_fa,name_en,rerolls) VALUES($1,$2,$3,$4,$5,$6,0)
                                   ON CONFLICT (tg) DO UPDATE SET gender=$2, hon=$3, first_fa=$4, name_fa=$5, name_en=$6, rerolls=chat_personas_tg.rerolls+1""",
                                  me, gender, np_['hon'], np_['first_fa'], np_['name_fa'], np_['name_en'])
                pr = await persona_row(c, me)
                kb = InlineKeyboardBuilder(); kb.button(text='✅ تأیید (قطعی)', callback_data='gcw:ok:%s' % tg); kb.button(text='🎲 نامِ دیگر', callback_data='gcw:r:%s' % tg); kb.adjust(2)
                await q.message.edit_text('🎭 هویتِ وستروسیِ تو:\n\n' + shown(pr) + '\n\nدوستش داری؟', reply_markup=kb.as_markup(), parse_mode='HTML')
                return await q.answer()
            if act == 'ok':
                if not pr: return await q.answer()
                await c.execute("UPDATE chat_personas_tg SET locked=TRUE WHERE tg=$1", me)
                await q.message.edit_text('✅ از امروز در وستروس «%s» هستی.\nهویتِ بازی‌ات (اگر داشته باشی) هرگز در این گپ آشکار نمی‌شود.' % html.escape(pr['name_fa']), parse_mode='HTML')
                return await q.answer('ثبت شد')

    @r.message(Command('resetpersona'))
    async def resetpersona(m: Message):
        if not m.reply_to_message or not m.reply_to_message.from_user: return
        p = await g.pool()
        async with p.acquire() as c:
            if not await g.is_admin(c, m.from_user.id): return
            await ensure(c); await c.execute("DELETE FROM chat_personas_tg WHERE tg=$1", m.reply_to_message.from_user.id)
        await m.reply('هویتِ وستروسی‌اش پاک شد؛ می‌تواند دوباره /character بزند.')

    @r.message(Command('title'))
    async def title(m: Message):
        tgt = m.reply_to_message.from_user if (m.reply_to_message and m.reply_to_message.from_user) else None
        if not tgt or tgt.is_bot: return await m.reply('روی پیامِ کسی ریپلای بزن و /title بفرست (یا بنویس: لقب). 👑')
        if not charvoice.cooldown_ok((m.chat.id, 'title'), 25): return
        p = await g.pool()
        async with p.acquire() as c:
            nm = await display(c, tgt.id, tgt.first_name)
        await m.reply('👑 به فرمانِ دربارِ وستروس، %s لقبِ %s را گرفت!' % (html.escape(nm), __import__('titles').pick(m.chat.id)), parse_mode='HTML')
