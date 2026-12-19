# -*- coding: utf-8 -*-
"""More fun commands for the chats."""
import random
import charvoice
import groupchats as g

ROLL_LINES = {1: 'خدایان رو برگرداندند… شکستی تلخ! 💀', 20: 'ضربهٔ افسانه‌ای! کلاغ‌ها تا مدت‌ها از آن سخن می‌گویند. ✨'}
GOSSIPS = ['می‌گویند یکی از لردهای شمال شب‌ها با گرگ‌ها حرف می‌زند… و گرگ‌ها جواب می‌دهند.', 'شنیده‌ام خزانه‌دار تاج دفتر حساب را دو بار نوشته؛ یکی برای تاج، یکی برای خودش.',
           'کلاغی می‌گفت فلان لرد ریچ دیشب شرابِ دشمن را بی‌خبر سر کشیده و هنوز هم زنده است. عجیب نیست؟', 'می‌گویند یک اژدها در دراگون‌استون جوجه دارد و کسی جرأت نمی‌کند بپرسد پدرش کیست.',
           'در بازار گفته می‌شد هفت سپتونِ اعظم همین هفته هفت شمع را در یک شب خاموش دیده.', 'یکی از شوالیه‌های سپید قسم خورده دیگر هرگز نخندد؛ دو ساعت بعد خندید.',
           'دیدبان‌ها از دور مشعل‌هایی دیده‌اند که ظاهراً از هیچ قلعه‌ای نیستند.', 'گفته‌اند فلان پیمانِ ازدواج را کسی نوشته که خودش هم عاشق است؛ ولی عاشقِ دیگری!']
OATHS = ['سوگند می‌خورم به هفت چهره، که نانِ مهمان را نخورم و شمشیرم را بر دوست نکشم. ⚔️', 'به نام پدر و مادر و جنگجو، قولم از سنگِ دیوار محکم‌تر است. 🛡', 'به خونِ اژدها و به آهنِ شمشیر، تا پای جان.',
         'به شرفم و به کلاغ‌ها، تا هر وقت که زمستان بخواهد.', 'قسم به سه‌پایهٔ آتش و به گرمای جام: نه ترسم، نه خم می‌شوم.']
ROASTS = ['«{b}» آن‌قدر کند است که اژدها دیرتر از او به تخت می‌رسد. 🐌', '«{b}» اگر شجاعتش به اندازهٔ دهانش بود، همین حالا نیمی از وستروس را فتح کرده بود.',
          '«{b}» با شمشیر چنان ماهر است که دشمنانش از خنده می‌میرند. 😄', '«{b}» را آن‌قدر در جنگ دیدند که دیگر شمشیر هم به او رحم کرد… و در نیام ماند.',
          '«{b}» تدبیرش مثل تدبیرِ لرد کم‌حوصله است: سه روز بعد از جنگ می‌رسد!']
TRIAL = ['⚖️ بی‌گناه! هفت خدا گواه‌اند.', '⚖️ مجرم! طناب را آماده کنید… البته شوخی بود. 😄', '⚖️ دادگاه نتوانست رأی بدهد؛ نیمی خندید، نیمی گریست.', '⚖️ محکوم به شستن ظرف‌های سفرهٔ لرد به مدت یک ماه!']
TITLES = ['«شوالیهٔ شمشیر نشکسته»', '«لُردِ جام‌های پر»', '«بانوی کلاغ‌های سپید»', '«ارباب ناودان‌های قلعه»', '«نگهبانِ اسب‌های بی‌سوار»', '«فرمانده‌ی پشه‌های شمال»', '«قهرمان نان و پنیر»']
HOUSES = [('استارک', 'زمستان در راه است'), ('لنیستر', 'یک لنیستر همیشه وامش را می‌پردازد'), ('تارگرین', 'آتش و خون'), ('مارتل', 'نشکسته، خم‌نشده، نیفتاده'), ('تایرل', 'بزرگ‌تر شدن، قوی‌تر شدن'),
          ('گریجوی', 'ما نمی‌کاریم'), ('تالی', 'خانواده، وظیفه، شرف'), ('آرین', 'به اوج، به شرف'), ('باراتیون', 'ما خشمیم')]

EXTRA_QUIPS = ['یکی بگوید امشب چه کسی نگهبانی می‌دهد؟ من که اسبم خسته است. 🐎', 'همیشه می‌گویند وستروس سرزمین دلاوران است؛ هیچ‌کس نمی‌گوید سرزمین گرسنگان نیز هست.', 'اگر قرار است دعوا شود، لطفاً دور از ظروف نقره‌ای.',
               'این‌جا بوی دسیسه می‌آید… یا بوی خوک بریان؟ 🥩', 'به‌به! تالار امشب پر از قصه است. من فقط گوش می‌دهم و شمشیرم را صیقل می‌دهم.', 'در وستروس هر قولی یک تله است؛ فقط تلهٔ شما بهتر چیده شده.',
               'شنیده‌ام زمستان نزدیک‌تر از آن است که فکر می‌کنید. ❄️', 'کسی می‌داند آخرین بار کِی آفتاب دیده شد؟ ☀️', 'چه حرف‌های بزرگی! کاش کارهای بزرگ هم می‌کردید.',
               'پادشاهان می‌آیند و می‌روند؛ شوالیه‌ها همچنان گرسنه‌اند.', 'کلاغ‌ها می‌گویند نیمی از شما دروغ می‌گویید؛ نمی‌گویند کدام نیم.', 'من دستور دارم همه‌چیز را گزارش کنم… به خودم!',
               'یک جام به سلامتی همین گفتگو! 🍷', 'گاهی بهتر است سکوت کرد؛ ولی آن وقت من چه کنم؟', 'هیچ‌کس به شوالیه نمی‌گوید چه فکر می‌کند. ولی خب، می‌پرسم: چه خبر؟']

def register(r):
    import groupchats2 as _g2
    _g2.QUIPS.extend(EXTRA_QUIPS)
    from aiogram.filters import Command
    from aiogram.types import Message
    def cd(m, k, s=15): return charvoice.cooldown_ok((m.chat.id, k), s)

    @r.message(Command('roll'))
    async def roll(m: Message):
        if not cd(m, 'roll', 8): return
        n = random.randint(1, 20)
        await m.reply('🎲 %d از ۲۰ — %s' % (n, ROLL_LINES.get(n, 'بد نیست، جنگجو!' if n > 10 else 'چندان خوب نیامد… دوباره امتحان کن.')))

    @r.message(Command('coin'))
    async def coin(m: Message):
        if cd(m, 'coin', 8): await m.reply('🪙 ' + random.choice(['شیر! (طلا)', 'خط! (آهن)']))

    @r.message(Command('gossip'))
    async def gossip(m: Message):
        if cd(m, 'gossip', 20): await m.reply('🗣 ' + random.choice(GOSSIPS))

    @r.message(Command('oath_old'))
    async def oath(m: Message):
        if cd(m, 'oath', 20): await m.reply('📜 ' + random.choice(OATHS))

    @r.message(Command('roast'))
    async def roast(m: Message):
        if not m.reply_to_message or not m.reply_to_message.from_user: return await m.reply('روی پیامِ کسی ریپلای کن و /roast بفرست. (شوخی نرم است!)')
        if cd(m, 'roast', 25): await m.reply('🔥 ' + random.choice(ROASTS).format(b=m.reply_to_message.from_user.first_name))

    @r.message(Command('trial_old'))
    async def trial(m: Message):
        who = m.reply_to_message.from_user.first_name if (m.reply_to_message and m.reply_to_message.from_user) else m.from_user.first_name
        if cd(m, 'trial', 20): await m.reply('⚖️ محاکمهٔ «%s»:\n%s' % (who, random.choice(TRIAL)))

    @r.message(Command('knight'))
    async def knight(m: Message):
        who = m.reply_to_message.from_user.first_name if (m.reply_to_message and m.reply_to_message.from_user) else m.from_user.first_name
        if cd(m, 'knight', 20): await m.reply('⚔️ به فرمان شوالیهٔ پیام‌رسان، «%s» را %s خطاب می‌کنیم!' % (who, random.choice(TITLES)))

    @r.message(Command('house'))
    async def house(m: Message):
        who = m.from_user.first_name
        h = random.choice(HOUSES)
        if cd(m, 'house' + str(m.from_user.id), 20): await m.reply('🏰 اگر تو در وستروس زاده می‌شدی، «%s» از خاندان %s می‌بودی.\n«%s.»' % (who, h[0], h[1]))

    @r.message(Command('raven'))
    async def raven(m: Message):
        if not m.reply_to_message or not m.reply_to_message.from_user: return await m.reply('روی پیامِ کسی ریپلای کن و /raven بفرست تا کلاغ برایش سلام ببرد. 🐦‍⬛')
        if cd(m, 'raven', 20): await m.reply('🐦‍⬛ کلاغی با سلام از طرف %s به سوی %s پرواز کرد!' % (m.from_user.first_name, m.reply_to_message.from_user.first_name))

    @r.message(Command('commands'))
    async def commands(m: Message):
        await m.reply('🎭 دستورهای سرگرمی:\n/fortune پیشگویی\n/toast نوشیدن\n/duel دوئل (ریپلای)\n/roll تاس ۲۰تایی\n/coin شیر یا خط\n/gossip شایعهٔ بازار\n/oath سوگند\n/roast شوخی نرم (ریپلای)\n/trial محاکمه (ریپلای)\n/knight لقب‌دهی (ریپلای)\n/house تو کدام خاندانی؟\n/raven سلام با کلاغ (ریپلای)')
