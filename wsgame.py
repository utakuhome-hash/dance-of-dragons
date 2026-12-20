# -*- coding: utf-8 -*-
"""بازی‌های وستروس: automatic daily challenges + points + daily leaderboard, ONLY for the Westeros chat and only for players who chose a persona (/character)."""
import asyncio, datetime, html, logging, random, re, time
import charvoice
import groupchats as g

log = logging.getLogger("wsgame")
TZ = datetime.timezone(datetime.timedelta(hours=3, minutes=30))
WS_KEY = 'westeros'
S = {'cur': None, 'seq': 0, 'next': None, 'task': None, 'last': None, 'tip': {}}
DDL = ["""CREATE TABLE IF NOT EXISTS game_scores(day DATE, player_id BIGINT, points INT DEFAULT 0, PRIMARY KEY(day, player_id))""",
       """CREATE TABLE IF NOT EXISTS game_scores2(day DATE, tg BIGINT, points INT DEFAULT 0, PRIMARY KEY(day, tg))""",
       """CREATE TABLE IF NOT EXISTS game_state(k TEXT PRIMARY KEY, v TEXT)"""]
_ready = {'ok': False}
FA = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')
def fa(n): return str(n).translate(FA)
def today(): return datetime.datetime.now(TZ).date()
def norm(s):
    s = str(s or '').replace('\u200c', '').replace('ي', 'ی').replace('ك', 'ک').replace('ۀ', 'ه').replace('أ', 'ا').replace('إ', 'ا').replace('آ', 'ا')
    s = s.translate(str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')).lower()
    return re.sub(r'[\s\.\,\!\?\؟\،\:\;\-\_\(\)\"\'«»]+', '', s)

# ---------------- content ----------------
QS = [("شعارِ خاندان استارک کدام است؟", "زمستان در راه است", ["غرش ما را بشنو", "آتش و خون", "ما نمی‌کاریم"]),
      ("شعارِ خاندان تارگرین چیست؟", "آتش و خون", ["زمستان در راه است", "خانواده، وظیفه، شرف", "ما نمی‌کاریم"]),
      ("شعارِ خاندان گریجوی چیست؟", "ما نمی‌کاریم", ["آتش و خون", "غرش ما را بشنو", "به اوج، به شرف"]),
      ("شعارِ خاندان تالی چیست؟", "خانواده، وظیفه، شرف", ["ما نمی‌کاریم", "زمستان در راه است", "آتش و خون"]),
      ("شمشیرِ والیریاییِ خاندان استارک چه نام دارد؟", "یخ", ["نیش", "نورِ سپیده", "آهن‌دل"]),
      ("نمادِ خاندان استارک چیست؟", "گرگِ خاکستری", ["شیرِ زرین", "گوزنِ تاج‌دار", "کراکنِ زرد"]),
      ("نمادِ خاندان بارتیون چیست؟", "گوزنِ تاج‌دار", ["گرگِ خاکستری", "شیرِ زرین", "اژدهای سه‌سر"]),
      ("نمادِ خاندان تارگرین چیست؟", "اژدهای سه‌سر", ["شیرِ زرین", "ماهی", "عقاب"]),
      ("نمادِ خاندان گریجوی چیست؟", "کراکنِ زرد", ["گرگِ خاکستری", "رزِ طلایی", "خورشید و نیزه"]),
      ("نمادِ خاندان تایرل چیست؟", "رزِ طلایی", ["شیرِ زرین", "ماهِ هلال", "عقابِ آبی"]),
      ("نمادِ خاندان مارتل چیست؟", "خورشید و نیزه", ["رزِ طلایی", "گرگِ خاکستری", "کراکنِ زرد"]),
      ("نگهبانیِ دیوارِ شمال بر عهدهٔ کیست؟", "برادرانِ نگهبانِ شب", ["گارد سلطنتی", "شوالیه‌های ورودی", "سپاهِ زرین"]),
      ("مقرِ سلطنت در وستروس کجاست؟", "کینگزلندینگ", ["وینترفل", "کسترلی راک", "رورانگاه"]),
      ("مقرِ خاندان استارک کدام است؟", "وینترفل", ["هایگاردن", "کسترلی راک", "دراگون‌استون"]),
      ("مقرِ خاندان لنیستر کجاست؟", "کسترلی راک", ["وینترفل", "ایری", "سان‌اسپیر"]),
      ("اژدهایِ راینیرا چه نام داشت؟", "سیراکس", ["کاراکسس", "ملیس", "وِرمکس"]),
      ("اژدهایِ دیمون تارگرین چه نام داشت؟", "کاراکسس", ["سیراکس", "سان‌فایر", "ملیس"]),
      ("اژدهایِ ریناریا (ملکهٔ بی‌تاج) چه نام داشت؟", "ملیس", ["سیراکس", "سان‌فایر", "آراکس"]),
      ("اژدهایِ ایگان دوم چه نام داشت؟", "سان‌فایر", ["سیراکس", "ملیس", "کاراکسس"]),
      ("بزرگ‌ترین اژدهایِ همهٔ تاریخ کدام بود؟", "بالریونِ دهشت سیاه", ["وِهاگار", "ملیس", "کاراکسس"]),
      ("شهرِ مقرِ خاندان هایتاور کدام است؟", "اولدتاون", ["ریورران", "سان‌اسپیر", "ایری"]),
      ("مرکزِ سرزمین دورن کدام شهر است؟", "سان‌اسپیر", ["اولدتاون", "وینترفل", "پایک"]),
      ("مقرِ خاندان آرین کجاست؟", "ایری", ["ریورران", "هایگاردن", "دیپ‌وود"]),
      ("نخستین پادشاهِ تارگرین که وستروس را فتح کرد کیست؟", "ایگان فاتح", ["ایگان دوم", "ویسرس اول", "ایریس دوم"]),
      ("تختِ آهنین از چه ساخته شده است؟", "هزار شمشیرِ ذوب‌شده", ["سنگِ سیاه", "طلای ناب", "استخوانِ اژدها"]),
      ("دریای تنگ وستروس را از کدام قاره جدا می‌کند؟", "اسوس", ["سوتوریوس", "اولدتاون", "سان‌اسپیر"])]
RIDDLES = [("نام مقرِ خاندانِ هایتاور (شهر دانشمندان و مایسترها)؟", ['اولدتاون', 'الدتاون', 'oldtown'], 'نامش با «اولد» شروع می‌شود'),
           ("اژدهایِ راینیرا تارگرین چه نام داشت؟", ['سیراکس', 'سایراکس', 'syrax'], 'نامش با «سی» آغاز می‌شود'),
           ("اژدهایِ ایموند تارگرین، بزرگ‌ترین اژدهایِ زندهٔ زمانِ خود، چه نام داشت؟", ['وهاگار', 'ویگار', 'واگار', 'وگار', 'vhagar'], 'نامش با «و» شروع می‌شود'),
           ("اژدهایِ ایگان دوم چه نام داشت؟ (نامش «آتشِ خورشید» معنا می‌دهد)", ['سانفایر', 'sunfyre'], 'ترکیبِ دو واژهٔ انگلیسی است'),
           ("اژدهایِ دیمون تارگرین که لقبش «مارِ خونین» بود؟", ['کاراکسس', 'کاراکس', 'caraxes'], 'نامش با «کا» شروع می‌شود'),
           ("مقرِ سلطنتیِ تارگرین‌ها پیش از کینگزلندینگ؟ (جزیره‌ای نزدیکِ ساحل شرق)", ['دراگوناستون', 'دراگون‌استون', 'dragonstone'], 'نامش اژدها دارد'),
           ("قلعهٔ خاندان لنیستر چه نام دارد؟", ['کسترلیراک', 'کسترلی', 'casterlyrock'], 'نامش با «کس» شروع می‌شود'),
           ("پایتختِ منطقهٔ دورن چه نام دارد؟", ['سانسپیر', 'سان‌اسپیر', 'سان‌سپیر', 'sunspear'], 'نامش از «خورشید» و «نیزه» ساخته شده'),
           ("اژدهایِ ریناریا چه نام داشت؟", ['ملیس', 'ملس', 'meleys'], 'لقبش «ملکهٔ سرخ» بود'),
           ("خاندانی که شعارش «ما نمی‌کاریم» است؟", ['گریجوی', 'گریجوی‌ها', 'greyjoy'], 'خاندانِ جزایرِ آهنین')]
WORDS = ['اژدها', 'زمستان', 'شمشیر', 'کلاغ', 'دیوار', 'شراب', 'شوالیه', 'دسیسه', 'خیانت', 'پادشاه', 'قلعه', 'سپاه', 'گرگ', 'نگهبان', 'پیمان', 'سپر', 'نیزه', 'شورش', 'تاج', 'مهمانی']
PHRASES = ['آتش و خون', 'زمستان در راه است', 'کلاغ‌ها پیام مرا می‌برند', 'شمشیرم را به نام شرف می‌کشم', 'تخت آهنین بی‌صاحب نمی‌ماند', 'هفت پادشاهی یک صدا دارند',
           'شب‌ها در وینترفل سرد است', 'تاج سنگین‌تر از شمشیر است', 'هر پیمانی یک زنجیر است']
CHESTS = [('🪙 کیسهٔ زر', 8), ('🪙 کیسهٔ زر', 8), ('🥖 تکه نان', 1), ('🕳 تلهٔ مخفی', -3), ('🥚 تخمِ اژدها', 15), ('🐀 موشِ مرده', 0), ('💎 گوهر', 6)]
ARENA_LINES = ['%s با ضربتی برق‌آسا %s را از پا انداخت', '%s نیزهٔ %s را شکست و پیروز شد', '%s با کمی شانس از دست %s جان به در برد', '%s سپرِ %s را دو نیم کرد',
               'تماشاگران هلهله کردند: %s بر %s چیره شد', '%s در لحظهٔ آخر %s را زمین زد']

def make_math(rnd=random):
    t = rnd.choice(['a*b+c', '(a+b)*c', 'a*b-c', 'a*b+c*d'])
    a, b, c, d = rnd.randint(3, 19), rnd.randint(3, 19), rnd.randint(2, 15), rnd.randint(2, 9)
    e = t.replace('a', str(a)).replace('b', str(b)).replace('c', str(c)).replace('d', str(d))
    return e.replace('*', '×'), eval(e)

def scramble(w, rnd=random):
    ls = list(w)
    for _ in range(30):
        rnd.shuffle(ls)
        if ''.join(ls) != w: break
    return ' '.join(ls)

def arena_sim(players, rnd=random):
    """players: list of (pid, name). returns (rounds, order_eliminated, winner). rounds: list of lists of text lines"""
    alive = list(players); rnd.shuffle(alive); elim = []; rounds = []
    while len(alive) > 1:
        nxt = []; lines = []
        rnd.shuffle(alive)
        if len(alive) % 2: nxt.append(alive.pop())
        for i in range(0, len(alive), 2):
            a, b = alive[i], alive[i + 1]; w, l = (a, b) if rnd.random() < 0.5 else (b, a)
            nxt.append(w); elim.append(l); lines.append('⚔️ ' + rnd.choice(ARENA_LINES) % (w[1], l[1]))
        rounds.append(lines); alive = nxt
    return rounds, elim, alive[0]

# ---------------- db ----------------
async def ensure(c):
    if _ready['ok']: return
    import westeros as _we
    await _we.ensure(c)
    for q in DDL: await c.execute(q)
    try: await c.execute("INSERT INTO game_scores2(day,tg,points) SELECT s.day, p.telegram_id, s.points FROM game_scores s JOIN players p ON p.id=s.player_id WHERE p.telegram_id IS NOT NULL ON CONFLICT DO NOTHING")
    except Exception as e: log.warning('mig: %r', e)
    _ready['ok'] = True

async def ws_chat(c):
    return await c.fetchval("SELECT chat_id FROM chat_groups WHERE key=$1 AND chat_id IS NOT NULL", WS_KEY)

async def who(c, tg):
    r = await c.fetchrow("SELECT tg, name_fa FROM chat_personas_tg WHERE tg=$1", tg)
    return (r['tg'], r['name_fa']) if r else None

async def award(c, pid, pts):
    await c.execute("INSERT INTO game_scores2(day,tg,points) VALUES($1,$2,$3) ON CONFLICT (day,tg) DO UPDATE SET points=game_scores2.points+$3", today(), pid, pts)

async def board(c, total=False, limit=10):
    if total: rows = await c.fetch("SELECT s.tg, SUM(s.points) pts, pe.name_fa FROM game_scores2 s JOIN chat_personas_tg pe ON pe.tg=s.tg GROUP BY s.tg, pe.name_fa ORDER BY pts DESC LIMIT $1", limit)
    else: rows = await c.fetch("SELECT s.tg, s.points pts, pe.name_fa FROM game_scores2 s JOIN chat_personas_tg pe ON pe.tg=s.tg WHERE s.day=$1 ORDER BY s.points DESC LIMIT $2", today(), limit)
    return rows

MEDALS = ['🥇', '🥈', '🥉']
def board_text(rows, title):
    if not rows: return '%s\n\nهنوز کسی امتیازی نگرفته است.' % title
    return title + '\n\n' + '\n'.join('%s %s — %s امتیاز' % (MEDALS[i] if i < 3 else fa(i + 1) + '.', html.escape(r['name_fa']), fa(r['pts'])) for i, r in enumerate(rows))

async def bot_send(cid, text, **kw):
    return await g.S['bot'].send_message(cid, text, parse_mode='HTML', **kw)

async def pay(ch, pairs):
    """pairs: [(pid, name, pts)] -> db"""
    p = await g.pool()
    async with p.acquire() as c:
        for pid, name, pts in pairs: await award(c, pid, pts)

def names(ch, pid): return html.escape(ch['names'].get(pid, 'ناشناس'))

async def wait_ev(ch, secs):
    try: await asyncio.wait_for(ch['ev'].wait(), secs); return True
    except asyncio.TimeoutError: return False

# ---------------- challenges ----------------
async def c_trivia(ch):
    q, right, wrong = random.choice(QS); opts = [right] + wrong; random.shuffle(opts); ch['right'] = opts.index(right); ch['ans'] = {}; ch['order'] = []
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    for i, o in enumerate(opts): kb.button(text=o, callback_data='gcg:t:%s:%s' % (ch['id'], i))
    kb.adjust(2)
    m = await bot_send(ch['cid'], '🧠 <b>پرسشِ دربار</b> (۴۵ ثانیه)\n\n%s\n\nنخستین پاسخِ درست ۵ امتیاز، بقیهٔ درست‌ها ۳ امتیاز.' % html.escape(q), reply_markup=kb.as_markup())
    await asyncio.sleep(45)
    pairs = [(pid, names(ch, pid), 5 if i == 0 else 3) for i, pid in enumerate(ch['order'])]
    await pay(ch, pairs)
    res = '\n'.join('%s %s +%d' % ('🥇' if i == 0 else '✅', n, p) for i, (_, n, p) in enumerate(pairs)) or 'کسی درست پاسخ نداد!'
    try: await m.edit_text('🧠 پاسخِ درست: <b>%s</b>\n\n%s' % (html.escape(opts[ch['right']]), res), parse_mode='HTML')
    except Exception: await bot_send(ch['cid'], '🧠 پاسخِ درست: <b>%s</b>\n\n%s' % (html.escape(opts[ch['right']]), res))

async def c_race(ch):
    ch['phrase'] = random.choice(PHRASES); ch['order'] = []; ch['ev'] = asyncio.Event()
    await bot_send(ch['cid'], '⚡️ <b>تایپِ سریع</b> (۶۰ ثانیه)\n\nاین جمله را عیناً و سریع بنویسید:\n\n«%s»\n\nسه نفر اول: ۵ / ۳ / ۱ امتیاز.' % html.escape(ch['phrase']))
    await wait_ev(ch, 60)
    pairs = [(pid, names(ch, pid), [5, 3, 1][i]) for i, pid in enumerate(ch['order'])]
    await pay(ch, pairs)
    await bot_send(ch['cid'], '⚡️ پایانِ مسابقهٔ تایپ!\n\n' + ('\n'.join('%s %s +%d' % (MEDALS[i], n, p) for i, (_, n, p) in enumerate(pairs)) or 'کسی نرسید؛ کلاغ‌ها زودتر رسیدند.'))

async def c_scramble(ch):
    w = random.choice(WORDS); ch['word'] = w; ch['ev'] = asyncio.Event(); ch['order'] = []; ch['hint'] = False
    await bot_send(ch['cid'], '🔤 <b>کلمهٔ درهم‌ریخته</b> (۶۰ ثانیه)\n\nحروفِ این واژه در وستروس به هم ریخته:\n\n<b>%s</b>\n\nنخستین پاسخِ درست ۶ امتیاز.' % html.escape(scramble(w)))
    if not await wait_ev(ch, 30):
        ch['hint'] = True; await bot_send(ch['cid'], '💡 راهنما: واژه با «%s» شروع می‌شود و %s حرف دارد (از این‌جا ۴ امتیاز).' % (w[0], fa(len(w))))
        await wait_ev(ch, 30)
    await finish_single(ch, 4 if ch['hint'] else 6, '🔤 واژه: <b>%s</b>' % html.escape(w))

async def c_math(ch):
    e, ans = make_math(); ch['ans'] = ans; ch['ev'] = asyncio.Event(); ch['order'] = []
    await bot_send(ch['cid'], '🧮 <b>حسابداریِ خزانه</b> (۴۰ ثانیه)\n\nنتیجه چند می‌شود؟\n\n<b>%s</b>\n\nنخستین پاسخِ درست ۴ امتیاز.' % e)
    await wait_ev(ch, 40)
    await finish_single(ch, 4, '🧮 جواب: <b>%s</b>' % fa(ans))

async def c_riddle(ch):
    q, keys, hint = random.choice(RIDDLES); ch['keys'] = [norm(k) for k in keys]; ch['ev'] = asyncio.Event(); ch['order'] = []; ch['hint'] = False
    await bot_send(ch['cid'], '🕵️ <b>معمّای سخت</b> (۲ دقیقه)\n\n%s\n\nپاسخ را بنویسید. نخستین پاسخِ درست ۱۲ امتیاز (بعد از راهنما ۷).' % html.escape(q))
    if not await wait_ev(ch, 50):
        ch['hint'] = True; await bot_send(ch['cid'], '💡 راهنما: ' + html.escape(hint) + ' (از این‌جا ۷ امتیاز).')
        await wait_ev(ch, 70)
    await finish_single(ch, 7 if ch['hint'] else 12, '🕵️ پاسخ: <b>%s</b>' % html.escape(keys[0]))

async def finish_single(ch, pts, reveal):
    if ch['order']:
        pid = ch['order'][0]; await pay(ch, [(pid, '', pts)])
        await bot_send(ch['cid'], '%s\n\n🏆 %s برنده شد و <b>+%d</b> امتیاز گرفت!' % (reveal, names(ch, pid), pts))
    else: await bot_send(ch['cid'], '%s\n\nکسی پاسخ نداد؛ این بار دشمن برد. 😔' % reveal)

async def c_memory(ch):
    seq = ''.join(random.choice('0123456789') for _ in range(7)); ch['seq'] = seq; ch['order'] = []; ch['open'] = False; ch['tries'] = {}
    m = await bot_send(ch['cid'], '🧠 <b>حافظهٔ آهنین</b> (سخت)\n\nاین عدد را حفظ کن؛ تا ۶ ثانیه دیگر پاک می‌شود:\n\n<b>%s</b>' % ' '.join(seq))
    await asyncio.sleep(6)
    ch['open'] = True
    try: await m.edit_text('🧠 <b>حافظهٔ آهنین</b>\n\nعددِ ۷ رقمی پاک شد! همان را بنویسید (هر نفر ۲ بار فرصت دارد؛ پیام‌ها پاک می‌شوند).\nنخستین پاسخِ درست ۱۰ امتیاز، بقیه ۴ (۴۰ ثانیه).', parse_mode='HTML')
    except Exception: pass
    await asyncio.sleep(40); ch['open'] = False
    pairs = [(pid, names(ch, pid), 10 if i == 0 else 4) for i, pid in enumerate(ch['order'])]
    await pay(ch, pairs)
    await bot_send(ch['cid'], '🧠 عدد: <b>%s</b>\n\n%s' % (seq, '\n'.join('%s %s +%d' % ('🥇' if i == 0 else '✅', n, p) for i, (_, n, p) in enumerate(pairs)) or 'کسی به یاد نیاورد!'))

async def c_chests(ch):
    ch['loot'] = random.sample(CHESTS, 4); ch['pick'] = {}
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    for i in range(4): kb.button(text='📦 صندوق %s' % fa(i + 1), callback_data='gcg:c:%s:%s' % (ch['id'], i))
    kb.adjust(2)
    await bot_send(ch['cid'], '📦 <b>صندوق‌های گنج</b> (۶۰ ثانیه)\n\nدر هر صندوق چیزی هست: زر، گوهر، تخمِ اژدها… یا تله! هر نفر یک صندوق برمی‌دارد و محتوا تا آخر پنهان است.', reply_markup=kb.as_markup())
    await asyncio.sleep(60)
    pairs = [(pid, names(ch, pid), ch['loot'][i][1]) for pid, i in ch['pick'].items()]
    await pay(ch, pairs)
    lt = '\n'.join('صندوق %s: %s (%+d)' % (fa(i + 1), n, v) for i, (n, v) in enumerate(ch['loot']))
    who_ = '\n'.join('• %s ← صندوق %s: %+d' % (n, fa(ch['pick'][pid] + 1), p) for pid, n, p in pairs) or 'کسی صندوقی باز نکرد.'
    await bot_send(ch['cid'], '📦 صندوق‌ها گشوده شد!\n\n%s\n\n%s' % (lt, who_))

async def c_arena(ch):
    ch['join'] = {}
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder(); kb.button(text='⚔️ وارد میدان می‌شوم', callback_data='gcg:a:%s:0' % ch['id'])
    m = await bot_send(ch['cid'], '🏟 <b>نبردِ میدان</b>\n\nثبت‌نام تا ۶۰ ثانیه دیگر باز است (حداقل ۳ نفر). برنده ۱۲، نفر دوم ۶ و سوم ۳ امتیاز می‌گیرد.', reply_markup=kb.as_markup())
    await asyncio.sleep(60)
    pl = [(pid, n) for pid, n in ch['join'].items()]
    if len(pl) < 3:
        try: await m.edit_text('🏟 نبرد لغو شد؛ جنگجوی کافی نبود. (%s نفر)' % fa(len(pl)))
        except Exception: pass
        return
    names_ = {pid: html.escape(n) for pid, n in pl}
    rounds, elim, win = arena_sim([(pid, names_[pid]) for pid, _ in pl])
    try: await m.edit_text('🏟 میدان بسته شد! %s جنگجو وارد شدند…' % fa(len(pl)))
    except Exception: pass
    for i, ls in enumerate(rounds):
        await asyncio.sleep(4)
        await bot_send(ch['cid'], '🏟 <b>دور %s</b>\n\n%s' % (fa(i + 1), '\n'.join(ls)))
    second = elim[-1][0]; third = elim[-2][0] if len(elim) > 1 else None
    pairs = [(win[0], '', 12), (second, '', 6)] + ([(third, '', 3)] if third else [])
    await pay(ch, pairs)
    await bot_send(ch['cid'], '🏆 <b>قهرمانِ میدان: %s</b> (+۱۲)\n🥈 %s (+۶)%s' % (names_[win[0]], names_[second], ('\n🥉 %s (+۳)' % names_[third]) if third else ''))

RUN = {'trivia': c_trivia, 'race': c_race, 'scramble': c_scramble, 'math': c_math, 'riddle': c_riddle, 'memory': c_memory, 'chests': c_chests, 'arena': c_arena}
WEIGHT = {'trivia': 4, 'race': 3, 'scramble': 3, 'math': 3, 'riddle': 2, 'memory': 2, 'chests': 2, 'arena': 2}

async def run_challenge(kind, cid):
    S['seq'] += 1
    ch = dict(id=S['seq'], kind=kind, cid=cid, names={}, ev=None)
    S['cur'] = ch; S['last'] = kind
    try: await RUN[kind](ch)
    except Exception as e: log.warning('challenge %s: %r', kind, e)
    finally: S['cur'] = None

async def launch(kind=None, force=False):
    if S['cur']: return False
    p = await g.pool()
    async with p.acquire() as c:
        await ensure(c); cid = await ws_chat(c)
        n = await c.fetchval("SELECT COUNT(*) FROM chat_personas_tg")
    if not cid or (n < 2 and not force): return False
    if kind not in RUN:
        ks = [k for k in WEIGHT if k != S['last']]; kind = random.choices(ks, [WEIGHT[k] for k in ks])[0]
    asyncio.get_event_loop().create_task(run_challenge(kind, cid)); return True

# ---------------- answers ----------------
def plausible(ch, t):
    k = ch['kind']; n = norm(t)
    if k == 'race': return n == norm(ch['phrase'])
    if k == 'scramble': return n == norm(ch['word'])
    if k == 'math': return n == str(ch['ans'])
    if k == 'riddle': return any(n == x or (len(x) > 3 and x in n and len(n) < len(x) + 6) for x in ch['keys'])
    if k == 'memory': return ch.get('open') and n.isdigit() and len(n) == 7
    return False

async def on_message(m):
    ch = S['cur']
    if not ch or not m.text or m.from_user is None or m.from_user.is_bot or ch['kind'] not in ('race', 'scramble', 'math', 'riddle', 'memory'): return
    if not plausible(ch, m.text): return
    p = await g.pool()
    async with p.acquire() as c:
        w = await who(c, m.from_user.id)
    if not w:
        if time.time() - S['tip'].get(m.from_user.id, 0) > 300:
            S['tip'][m.from_user.id] = time.time()
            try: await m.reply('برای شرکت در بازی‌های وستروس اول /character بزن و هویتت را بگیر. 🏰')
            except Exception: pass
        return
    pid, name = w; ch['names'][pid] = name; k = ch['kind']
    if k == 'memory':
        try: await m.delete()
        except Exception: pass
        ch['tries'][pid] = ch['tries'].get(pid, 0) + 1
        if pid in ch['order'] or ch['tries'][pid] > 2: return
        if norm(m.text) == ch['seq']: ch['order'].append(pid)
        return
    if pid in ch['order']: return
    ch['order'].append(pid)
    if k == 'race':
        if len(ch['order']) >= 3: ch['ev'].set()
    else: ch['ev'].set()

async def on_cb(q):
    _, kind, sid, arg = q.data.split(':'); ch = S['cur']
    if not ch or ch['id'] != int(sid): return await q.answer('این چالش تمام شده.', show_alert=True)
    p = await g.pool()
    async with p.acquire() as c:
        w = await who(c, q.from_user.id)
    if not w: return await q.answer('اول در گپ /character بزن و هویتِ وستروسی بگیر.', show_alert=True)
    pid, name = w; ch['names'][pid] = name; a = int(arg)
    if kind == 't' and ch['kind'] == 'trivia':
        if pid in ch['ans']: return await q.answer('پاسخت ثبت شده است.', show_alert=True)
        ch['ans'][pid] = a
        if a == ch['right']: ch['order'].append(pid)
        return await q.answer('پاسخ ثبت شد ✅')
    if kind == 'c' and ch['kind'] == 'chests':
        if pid in ch['pick']: return await q.answer('صندوقت را برداشته‌ای.', show_alert=True)
        ch['pick'][pid] = a; return await q.answer('صندوق %s را برداشتی؛ محتوا آخر معلوم می‌شود.' % fa(a + 1))
    if kind == 'a' and ch['kind'] == 'arena':
        ch['join'][pid] = name; return await q.answer('وارد میدان شدی ⚔️ (%s نفر)' % fa(len(ch['join'])))
    await q.answer()

# ---------------- scheduler ----------------
async def post_board(cid):
    p = await g.pool()
    async with p.acquire() as c:
        t = await board(c); tot = await board(c, True, 5)
    txt = board_text(t, '🏆 <b>جدولِ امروزِ بازی‌های وستروس</b>')
    if tot: txt += '\n\n— — —\n' + board_text(tot, '📚 <b>مجموعِ کل (۵ نفر برتر)</b>')
    if t: txt += '\n\n👑 «%s» امروز بر همه چیره شد! فردا دوباره بجنگید.' % html.escape(t[0]['name_fa'])
    await bot_send(cid, txt)

async def tick():
    now = datetime.datetime.now(TZ)
    p = await g.pool()
    async with p.acquire() as c:
        await ensure(c); cid = await ws_chat(c)
        if not cid: return
        last_lb = await c.fetchval("SELECT v FROM game_state WHERE k='lb_day'")
        if now.hour >= 23 and last_lb != str(today()):
            await c.execute("INSERT INTO game_state(k,v) VALUES('lb_day',$1) ON CONFLICT (k) DO UPDATE SET v=$1", str(today()))
            post = True
        else: post = False
    if post: await post_board(cid)
    if 10 <= now.hour < 22 and not S['cur']:
        if S['next'] is None: S['next'] = now + datetime.timedelta(minutes=random.randint(30, 80))
        elif now >= S['next']:
            if await launch(): S['next'] = now + datetime.timedelta(minutes=random.randint(90, 150))

async def loop():
    while True:
        await asyncio.sleep(60)
        try: await tick()
        except Exception as e: log.warning('tick: %r', e)

def start_sched():
    if S['task'] and not S['task'].done(): return
    try: S['task'] = asyncio.get_running_loop().create_task(loop())
    except RuntimeError: S['task'] = None

RULES = ('🏟 <b>بازی‌های وستروس</b>\n\nچندین چالش در روز به‌صورت خودکار برگزار می‌شود: پرسشِ دربار، تایپِ سریع، کلمهٔ درهم، حسابداریِ خزانه، معمّای سخت، حافظهٔ آهنین، صندوق‌های گنج و نبردِ میدان. '
         'هر چالش امتیاز دارد و ساعت ۲۳ جدولِ روز اعلام می‌شود.\nشرکت فقط برای کسانی است که با /character هویتِ وستروسی گرفته‌اند.\n\n'
         '/leaderboard جدولِ امروز • /total مجموعِ کل • /points امتیازِ من • /games همین راهنما')

def register(r):
    from aiogram import F
    from aiogram.filters import Command, CommandObject
    from aiogram.types import Message, CallbackQuery
    import groupchats2 as _g2

    async def in_ws(m):
        if m.chat.type == 'private': return False
        p = await g.pool()
        async with p.acquire() as c: return (await _g2.bound_map(c)).get(m.chat.id) == WS_KEY

    async def mw(handler, m, data):
        try:
            if m.chat.type in ('group', 'supergroup') and S['cur'] and m.text and S['cur']['cid'] == m.chat.id:
                asyncio.get_running_loop().create_task(on_message(m))
            start_sched()
        except Exception as e: log.warning('mw: %r', e)
        return await handler(m, data)
    r.message.outer_middleware(mw)
    start_sched()

    @r.callback_query(F.data.startswith('gcg:'))
    async def cb(q: CallbackQuery):
        try: await on_cb(q)
        except Exception as e:
            log.warning('cb: %r', e)
            try: await q.answer()
            except Exception: pass

    @r.message(Command('games'))
    async def games(m: Message):
        if await in_ws(m): await m.reply(RULES, parse_mode='HTML')

    @r.message(Command('leaderboard'))
    async def lb(m: Message):
        if not await in_ws(m): return
        p = await g.pool()
        async with p.acquire() as c:
            await ensure(c); rows = await board(c)
        await m.reply(board_text(rows, '🏆 <b>جدولِ امروز</b>'), parse_mode='HTML')

    @r.message(Command('total'))
    async def total(m: Message):
        if not await in_ws(m): return
        p = await g.pool()
        async with p.acquire() as c:
            await ensure(c); rows = await board(c, True, 10)
        await m.reply(board_text(rows, '📚 <b>مجموعِ کلِ امتیازها</b>'), parse_mode='HTML')

    @r.message(Command('points'))
    async def points(m: Message):
        if not await in_ws(m): return
        p = await g.pool()
        async with p.acquire() as c:
            await ensure(c); w = await who(c, m.from_user.id)
            if not w: return await m.reply('اول با /character هویتِ وستروسی بگیر. 🏰')
            d = await c.fetchval("SELECT points FROM game_scores2 WHERE day=$1 AND tg=$2", today(), w[0]) or 0
            t = await c.fetchval("SELECT COALESCE(SUM(points),0) FROM game_scores2 WHERE tg=$1", w[0])
        await m.reply('🏅 %s: امروز %s امتیاز | مجموع %s امتیاز' % (html.escape(w[1]), fa(d), fa(t)), parse_mode='HTML')

    @r.message(Command('challenge'))
    async def challenge(m: Message, command: CommandObject):
        if not await in_ws(m): return
        p = await g.pool()
        async with p.acquire() as c:
            if not await g.is_admin(c, m.from_user.id): return
        if S['cur']: return await m.reply('یک چالش هم‌اکنون در جریان است.')
        k = (command.args or '').strip().lower()
        ok = await launch(k if k in RUN else None, force=True)
        if not ok: await m.reply('نشد؛ گپ وستروس هنوز /bind نشده است.')
