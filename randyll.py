# -*- coding: utf-8 -*-
"""Running joke: Khajeh Randyll (Randyll Tarly, defeated by Tywin and made a eunuch in a game). Keyword quips, /randyll, /khajeh."""
import random
import banwords
import charvoice
import groupchats as g

KEYS = ('رندیل', 'خواجه', 'randyll', 'هورنهیل')
LINES = ['خواجه رندیل؟ همان لُرد تارلی که تایوین لنیستر او را شکست داد و به دربار «خواجه» بازگرداند! 🎖 از آن روز، فقط سبک‌تر و آرام‌تر سفر می‌کند.',
         'می‌گویند تایوین فقط از ریچ وام نگرفت؛ رندیل را هم با لقبِ تازه فرستاد خانه: «خواجهٔ هایگاردن». 😅',
         'رندیل تارلی در جنگ شمشیر را گم نکرد؛ فقط یک چیز دیگر را گم کرد… و لنیسترها همیشه آنچه را می‌گیرند پس نمی‌دهند. 🦁',
         'اگر خواجه رندیل را دیدید، از او نپرسید «چطوری؟»؛ فقط سر خم کنید و با احترام بگذرید. 🙇',
         'تاریخ‌نگاران دربار: «آن روز در ریچ، تنها کسی که واقعاً چیزی را از دست داد، رندیل بود.» 📜',
         'خواجه رندیل هنوز سرِ پاست! بالاخره مردی که شمشیر و شرف را نگه داشت، همه‌چیز را از دست نداده. ⚔️',
         'کلاغ‌ها خبر آوردند: خواجه رندیل ریاستِ «انجمن اندوه‌گینان نگهبانِ حرمسرا» را پذیرفت. 🐦',
         'لنیسترها آهنگ تازه‌ای ساخته‌اند به نام «تارلیِ سبک‌بار». خواندنش در هورن‌هیل ممنوع است. 🎶']
SAGA = ('📜 افسانهٔ خواجه رندیل\n\nتایوین لنیستر با لشکر زرین به ریچ حمله کرد و رندیل تارلی را شکست داد. '
        'پیروز، شکست‌خورده را به «خواجهٔ دربار» بدل کرد و رندیل از آن روز در تاریخ با همین لقب ماند. '
        'گفته‌اند اگر شب‌ها در هورن‌هیل گوش بدهی، هنوز صدای آه یک پدر و ناله‌ی یک شمشیر می‌آید. 😄 (تاریخ بازی ما!)')
DECREES = ['📜 به فرمان تایوین لنیستر، %s به لقب «خواجهٔ افتخاری دربار» منصوب شد! (فقط لقب است؛ نگران نباش 😅)',
           '📜 دیوان سلطنتی اعلام کرد: %s از امروز «خواجه‌باشی» تالار است و کلیدِ حرمسرای خیالی به او سپرده شد. 🗝',
           '📜 کلاغِ سپید خبر آورد: %s لقب «خواجهٔ شب‌های بی‌ماه» را دریافت کرد. مبارک است!']

def match(text):
    t = banwords.squash(text or '')
    if any(banwords.squash(k) in t for k in KEYS): return LINES
    return None

def register(r):
    from aiogram.filters import Command
    from aiogram.types import Message
    import groupchats2 as _g2
    _g2.THEMES.insert(0, (KEYS, LINES))

    @r.message(Command('randyll'))
    async def randyll(m: Message):
        if charvoice.cooldown_ok((m.chat.id, 'randyll'), 20): await m.reply(SAGA)

    @r.message(Command('khajeh_old'))
    async def khajeh(m: Message):
        tgt = m.reply_to_message.from_user if (m.reply_to_message and m.reply_to_message.from_user) else None
        if not tgt or tgt.is_bot: return await m.reply('روی پیامِ کسی ریپلای بزن و /khajeh بفرست. 😄')
        if not charvoice.cooldown_ok((m.chat.id, 'khajeh'), 30): return
        import html
        p = await g.pool()
        async with p.acquire() as c:
            r_ = await c.fetchrow("SELECT id, username FROM players WHERE telegram_id=$1 AND is_active", tgt.id)
            nm = tgt.first_name or 'مهمان'
            if r_:
                ch = await g.char_name(c, r_['id'], r_['username'])
                if ch:
                    pr = charvoice.profile_for(ch); nm = '%s %s' % (pr['hon'], pr['name'])
        await m.reply(random.choice(DECREES) % html.escape(nm), parse_mode='HTML')
