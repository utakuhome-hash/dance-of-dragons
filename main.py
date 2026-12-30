# DODV42
# DODV41
import asyncio
import json
import logging
import os
from dotenv import load_dotenv
import time
import hmac
import hashlib
import secrets
import random
from pathlib import Path
from urllib.parse import parse_qsl, quote_plus

import asyncpg
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramRetryAfter
from aiogram.filters import CommandStart
from aiogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo, MenuButtonWebApp
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application

load_dotenv()


BOT_TOKEN = os.environ["BOT_TOKEN"]
WEBHOOK_BASE_URL = os.environ["WEBHOOK_BASE_URL"].strip().rstrip("/")
if WEBHOOK_BASE_URL.startswith("http://"):
    WEBHOOK_BASE_URL = "https://" + WEBHOOK_BASE_URL[len("http://"): ]
elif not WEBHOOK_BASE_URL.startswith("https://"):
    WEBHOOK_BASE_URL = "https://" + WEBHOOK_BASE_URL
WEBHOOK_PATH = "/telegram-webhook"
WEBHOOK_URL = f"{WEBHOOK_BASE_URL}{WEBHOOK_PATH}"
WEB_SERVER_PORT = int(os.getenv("PORT", "10000"))

BASE_DIR = Path(__file__).resolve().parent
WEBAPP_FILE = BASE_DIR / "static" / "index.html"

TRADE_GOODS = {
    "چوب", "سنگ", "آهن", "غذا", "اسب جنگی", "خز", "پشم", "شراب",
    "ادویه", "آهن سیاه", "نمک",
    "ابریشم", "شیشه", "چرم", "فولاد", "عاج", "روغن زیتون", "رنگ‌دانه",
}
TRADE_CONTRACT_GOODS = TRADE_GOODS | {"سکه"}  # DODV66

HOUSE_SEEDS = [
    [
        "استارک",
        "وینترفل"
    ],
    [
        "کارستارک",
        "کارهولد"
    ],
    [
        "داستین",
        "باروتون"
    ],
    [
        "آمبر",
        "لست هرت"
    ],
    [
        "آرین",
        "ایری"
    ],
    [
        "رویس",
        "رانستون"
    ],
    [
        "کوربری",
        "هارتس هوم"
    ],
    [
        "گریجوی",
        "پایک"
    ],
    [
        "هارلاو",
        "ده برج"
    ],
    [
        "گودبروتر",
        "گریت ویک"
    ],
    [
        "بلک‌تاید",
        "بلک‌تاید"
    ],
    [
        "تالی",
        "ریوران"
    ],
    [
        "فری",
        "تویینز"
    ],
    [
        "برکن",
        "استون هِج"
    ],
    [
        "بلک‌وود",
        "ریون‌تری هال"
    ],
    [
        "لنیستر",
        "کسترلی راک"
    ],
    [
        "کراکهال",
        "کراکهال"
    ],
    [
        "لفورد",
        "گلدن توث"
    ],
    [
        "تارگرین",
        "کینگزلندینگ"
    ],
    [
        "سیلتیگار",
        "کلاو آیل"
    ],
    [
        "ولاریون",
        "دریفت‌مارک"
    ],
    [
        "دارکلین",
        "دانسکندیل"
    ],
    [
        "بارثیون",
        "استورمزاند"
    ],
    [
        "کارون",
        "نایت‌سانگ"
    ],
    [
        "فل",
        "فل‌وود هال"
    ],
    [
        "سوان",
        "استون‌هلم"
    ],
    [
        "تایرل",
        "های‌گاردن"
    ],
    [
        "ردواین",
        "آربور"
    ],
    [
        "های‌تاور",
        "اولدتاون"
    ],
    [
        "تارلی",
        "هورن هیل"
    ],
    [
        "مارتل",
        "سان‌اسپیر"
    ],
    [
        "دین",
        "استارفال"
    ],
    [
        "یرونوود",
        "یرونوود"
    ],
    [
        "آلیرین",
        "گادزگریس"
    ],
    [
        "فاولر",
        "اسکای‌ریچ"
    ],
    [
        "لارجنت",
        "نامشخص"
    ],
    [
        "کارگیل",
        "نامشخص"
    ],
    [
        "براووس",
        "براووس"
    ],
    [
        "پنتوس",
        "پنتوس"
    ],
    [
        "ولانتیس",
        "ولانتیس"
    ],
    [
        "لیس",
        "لیس"
    ],
    [
        "میر",
        "میر"
    ],
    [
        "تایروش",
        "تایروش"
    ],
    [
        "سنگ‌های پله",
        "سنگ‌های پله"
    ],
    [
        "دوتراکی",
        "وایس دوتراک"
    ]
]

ESSOS_HOUSES = {"براووس", "پنتوس", "ولانتیس", "لیس", "میر", "تایروش", "سنگ‌های پله", "دوتراکی"}


# Existing Telegram accounts mapped to their canonical Westerosi houses.
# Applied at startup so existing players receive their house without manual admin edits.
PLAYER_HOUSE_ASSIGNMENTS = [
    (7355922500, "لنیستر"),
    (7865635509, "لنیستر"),
    (7379737762, "لنیستر"),
    (1606528421, "لنیستر"),
    (7066209583, "کراکهال"),
    (6850075647, "لفورد"),
    (7379737762, "لنیستر"),
    (7798537474, "برکن"),
    (8925141426, "گریجوی"),
    (6478660512, "هارلاو"),
    (5429973583, "گریجوی"),
    (6989733419, "گودبروتر"),
    (5134846328, "کارون"),
    (6902712240, "بارثیون"),
    (1117348681, "بارثیون"),
    (6008315341, "داستین"),
    (8772075836, "کارستارک"),
    (8848754881, "استارک"),
    (7847392550, "استارک"),
    (6653129379, "آرین"),
    (7330786403, "کوربری"),
    (7126510685, "رویس"),
    (8852092094, "یرونوود"),
    (130805771, "مارتل"),
    (8989395676, "تالی"),
    (7492081507, "بلک‌وود"),
    (7936248304, "فری"),
    (6541635048, "ولاریون"),
    (8511148410, "های‌تاور"),
    (8345844522, "ردواین"),
    (6531093504, "تایرل"),
    (8849113201, "های‌تاور"),
    (435808866, "تایرل"),
    (1214060391, "تایرل"),
    (5269911726, "های‌تاور"),
    (8605396069, "تارلی"),
    (7650983591, "ولاریون"),
    (5632444639, "تارگرین"),
    (6751495290, "ولاریون"),
    (8897601678, "تارگرین"),
    (8845823478, "تارگرین"),
    (7551277757, "تارگرین"),
    (6915810212, "استارک"),
    (8590353980, "لارجنت"),
    (6075025172, "تارگرین"),
    (7865635509, "لنیستر"),
    (6523502457, "تارگرین"),
    (5986557687, "تالی"),
    (8128459841, "سوان"),
    (5990697440, "آرین"),
    (6283332805, "کوربری"),
    (8821942455, "آرین"),
    (8537207185, "کارگیل"),
    (82773653, "تارگرین"),
    (6552600701, "های‌تاور"),
    (1679850486, "تارگرین"),
]

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    required = ("PGHOST", "PGDATABASE", "PGUSER", "PGPASSWORD")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        raise RuntimeError("Missing database environment variables: " + ", ".join(missing))
    DATABASE_URL = (
        f"postgresql://{quote_plus(os.environ['PGUSER'])}:"
        f"{quote_plus(os.environ['PGPASSWORD'])}@{os.environ['PGHOST']}:"
        f"{os.getenv('PGPORT', '5432')}/{os.environ['PGDATABASE']}"
    )

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()
db_pool = None


def json_error(message: str, status: int = 400):
    return web.json_response({"ok": False, "error": message}, status=status)


def main_menu():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="ورود به بازی",
            web_app=WebAppInfo(url=f"{WEBHOOK_BASE_URL}/play-v5?build=20261207a")
        )]
    ])
    return keyboard


@dp.callback_query(lambda c: bool(c.data) and c.data.startswith(("joinleave:", "joinleaveyes:", "joinleaveno:")))
async def join_leave_callback(callback):
    try:
        kind, _, rest = callback.data.partition(":")
        cid = int(rest)
        if kind == "joinleave":
            await callback.message.edit_text(
                "🕯 مطمئنی می‌خواهی کنار بروی؟\n\nکرکترت آزاد می‌شود و از خاندان بیرون می‌روی. بعداً می‌توانی دوباره کرکتر انتخاب کنی، اما ممکن است کس دیگری آن را بگیرد.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                    InlineKeyboardButton(text="✅ آره، انصراف", callback_data="joinleaveyes:%d" % cid),
                    InlineKeyboardButton(text="↩️ نه، می‌مانم", callback_data="joinleaveno:%d" % cid)]]))
            await callback.answer()
            return
        if kind == "joinleaveno":
            await callback.message.edit_text("🔥 درست انتخاب کردی. بازی ادامه دارد.")
            await callback.answer()
            return
        async with _DOD_POOL.acquire() as conn:
            async with conn.transaction():
                pl = await conn.fetchrow("SELECT id, house_id FROM players WHERE telegram_id = $1 FOR UPDATE", callback.from_user.id)
                cp = None
                if pl:  # DODV41
                    cp = await conn.fetchrow("SELECT id FROM character_profiles WHERE id = $1 AND owner_player_id = $2 FOR UPDATE", cid, pl["id"])
                if not cp:
                    await callback.answer("این کرکتر دیگر به تو تعلق ندارد.", show_alert=True)
                    return
                await conn.execute("UPDATE players SET username = 'player_' || id WHERE id = $1 AND NOT COALESCE(is_super_admin, FALSE) AND username IN (SELECT character_name FROM character_profiles WHERE owner_player_id = $1)", pl["id"])
                await conn.execute("UPDATE character_profiles SET owner_player_id = NULL, updated_at = NOW() WHERE id = $1", cid)
                await conn.execute("UPDATE players SET house_id = NULL, castle_name = '' WHERE id = $1", pl["id"])
                await conn.execute("DELETE FROM join_requests WHERE player_id = $1", pl["id"])
        await callback.message.edit_text("🕯 کنار رفتی. کرکتر آزاد شد.\n\nهر وقت خواستی، دوباره وارد بازی شو و کرکتر دیگری انتخاب کن.")
        await callback.answer("انجام شد")
    except Exception as e:
        print("join leave failed:", e)
        try:
            await callback.answer("خطا در انصراف", show_alert=True)
        except Exception:
            pass


@dp.callback_query(lambda c: bool(c.data) and c.data.startswith("joincancel:"))
async def join_cancel_callback(callback):
    try:
        cid = int(callback.data.split(":", 1)[1])
        async with _DOD_POOL.acquire() as conn:
            pl = await conn.fetchrow("SELECT id FROM players WHERE telegram_id = $1", callback.from_user.id)
            done = None
            if pl:
                done = await conn.fetchval(
                    "DELETE FROM join_requests WHERE player_id = $1 AND character_id = $2 AND status = 'pending' RETURNING id", pl["id"], cid)
        if done:
            await callback.message.edit_text("❌ درخواست تو لغو شد. می‌توانی کرکتر دیگری انتخاب کنی.")
            await callback.answer("لغو شد")
        else:
            await callback.answer("این درخواست دیگر قابل لغو نیست.", show_alert=True)
    except Exception as e:
        print("join cancel failed:", e)
        try:
            await callback.answer("خطا در لغو درخواست", show_alert=True)
        except Exception:
            pass


@dp.message(CommandStart())
async def start_handler(message: Message):
    parts = (message.text or "").split(maxsplit=1)
    payload = parts[1].strip() if len(parts) > 1 else ""
    if payload.startswith("desktoplogin_"):
        code = payload[len("desktoplogin_"):]
        if not code or len(code) > 80 or not db_pool:
            await message.answer("درخواست ورود معتبر نیست یا منقضی شده است. دوباره از صفحه بازی درخواست ورود بده.")
            return
        async with db_pool.acquire() as conn:
            request_row = await conn.fetchrow(
                "SELECT code FROM desktop_login_requests WHERE code=$1 AND expires_at > NOW() AND session_token IS NULL FOR UPDATE",
                code,
            )
            if not request_row:
                await message.answer("این درخواست ورود منقضی شده یا قبلاً استفاده شده است. صفحه بازی را تازه‌سازی و دوباره درخواست بده.")
                return
            player = await conn.fetchrow(
                """SELECT p.id, p.username, p.telegram_id, p.role, p.house_id,
                          COALESCE(NULLIF(p.castle_name, ''), h.castle) AS castle_name,
                          h.name AS house_name, p.is_active, p.is_super_admin
                   FROM players p LEFT JOIN houses h ON h.id=p.house_id
                   WHERE p.telegram_id=$1""",
                message.from_user.id,
            )
            if not player or not player["is_active"]:
                await message.answer("برای این حساب تلگرام بازیکن فعال ثبت نشده است. با مدیر بازی تماس بگیر.")
                return
            token = secrets.token_urlsafe(48)
            await conn.execute(
                """INSERT INTO player_sessions
                   (player_id, session_token_hash, created_at, expires_at, revoked_at)
                   VALUES ($1,$2,NOW(),NOW()+INTERVAL '7 days',NULL)""",
                player["id"], hash_session_token(token),
            )
            await conn.execute(
                """UPDATE desktop_login_requests SET telegram_id=$1, player_id=$2,
                   session_token=$3, approved_at=NOW() WHERE code=$4""",
                message.from_user.id, player["id"], token, code,
            )
        await message.answer("ورود شما تأیید شد. به صفحه بازی در کامپیوتر برگردید؛ ورود به‌صورت خودکار تکمیل می‌شود.")
        return
    await message.answer(
        "به بازی Dance of Dragons خوش آمدی. برای ورود به بازی روی دکمه زیر بزن.",
        reply_markup=main_menu()
    )


def validate_telegram_init_data(init_data: str):
    if not init_data:
        return None

    try:
        pairs = dict(parse_qsl(init_data, keep_blank_values=True))
        received_hash = pairs.pop("hash", None)
        if not received_hash:
            return None

        auth_date = int(pairs.get("auth_date", "0"))
        now = int(time.time())
        if auth_date <= 0 or now - auth_date > 300 or auth_date > now + 30:
            return None

        data_check_string = "\n".join(
            f"{key}={value}" for key, value in sorted(pairs.items())
        )
        secret_key = hmac.new(
            b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256
        ).digest()
        calculated_hash = hmac.new(
            secret_key, data_check_string.encode(), hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            return None

        import json
        user = json.loads(pairs.get("user", "{}"))
        telegram_id = int(user.get("id", 0))
        if telegram_id <= 0:
            return None
        safe_user = {
            "id": telegram_id,
            "username": str(user.get("username", ""))[:64],
            "first_name": str(user.get("first_name", ""))[:128],
            "last_name": str(user.get("last_name", ""))[:128],
        }
        return telegram_id, auth_date, safe_user
    except (ValueError, TypeError, KeyError):
        return None


def hash_session_token(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


def get_bearer_token(request):
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    return header[7:].strip() or None


async def _dod_eff_role(pool, role, house_id, pid):  # DODV49
    if role != "player" or not house_id:
        return role
    try:
        import re as _re
        async with pool.acquire() as _c:
            _r = await _c.fetchrow(
                "SELECT cp.character_name, cp.title, COALESCE(NULLIF(p.castle_name, ''), h.castle) AS castle "
                "FROM character_profiles cp JOIN players p ON p.id = cp.owner_player_id "
                "LEFT JOIN houses h ON h.id = p.house_id WHERE cp.owner_player_id = $1 LIMIT 1", pid)
        if _r:
            if _r["title"] and _re.match(r"\s*(لرد|لیدی|Lord\b|Lady\b|King\b|Queen\b|پادشاه|ملکه|حاکم)", str(_r["title"]), _re.I):
                return "house_leader"
            _roster = TRAVEL_CHARACTER_ROSTER.get(canonical_travel_castle(_r["castle"]) or "", [])  # DODV50
            _en = lambda x: str(x or "").split("|")[-1].strip().lower()
            if _roster and _en(_roster[0]) == _en(_r["character_name"]):
                return "house_leader"
    except Exception:
        pass
    return role


async def get_authenticated_player(request):
    token = get_bearer_token(request)
    if not token:
        return None
    token_hash = hash_session_token(token)
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT p.id, p.username, p.telegram_id, p.role, p.house_id,
                   COALESCE(NULLIF(p.castle_name, ''), h.castle) AS castle_name,
                   h.name AS house_name, p.is_active, p.is_super_admin
            FROM player_sessions s
            JOIN players p ON p.id = s.player_id
            LEFT JOIN houses h ON h.id = p.house_id
            WHERE s.session_token_hash = $1
              AND s.revoked_at IS NULL
              AND s.expires_at > NOW()
            """,
            token_hash,
        )
        if row:
            await conn.execute(
                "UPDATE player_sessions SET last_seen_at=NOW() WHERE session_token_hash=$1",
                token_hash,
            )
    _d = dict(row) if row else None
    if _d and _d.get("role") == "player" and _d.get("house_id"):  # DODV49
        _d["role"] = await _dod_eff_role(request.app["db"], _d["role"], _d["house_id"], _d["id"])
    return _d


async def require_super_admin(request):
    player = await get_authenticated_player(request)
    if not player:
        return None, json_error("unauthorized", 401)
    if (
        not player["is_active"]
        or player["role"] != "admin"
        or not player["is_super_admin"]
    ):
        return None, json_error("forbidden", 403)
    return player, None


async def desktop_login_request_handler(request):
    if not db_pool:
        return json_error("service_unavailable", 503)
    code = secrets.token_urlsafe(24)
    async with request.app["db"].acquire() as conn:
        await conn.execute("DELETE FROM desktop_login_requests WHERE expires_at < NOW() OR session_token IS NOT NULL")
        await conn.execute(
            "INSERT INTO desktop_login_requests (code, expires_at) VALUES ($1, NOW()+INTERVAL '5 minutes')",
            code,
        )
    me = await bot.get_me()
    if not me.username:
        return json_error("bot_username_unavailable", 503)
    return web.json_response({
        "ok": True,
        "code": code,
        "expires_in": 300,
        "bot_url": f"https://t.me/{me.username}?start=desktoplogin_{code}",
    })


async def desktop_login_status_handler(request):
    code = request.match_info.get("code", "")
    if len(code) < 20 or len(code) > 80:
        return json_error("invalid_login_code", 400)
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                """SELECT r.player_id, r.session_token, p.username, p.telegram_id,
                          p.role, p.house_id,
                          COALESCE(NULLIF(p.castle_name, ''), h.castle) AS castle_name,
                          h.name AS house_name, p.is_active, p.is_super_admin
                   FROM desktop_login_requests r
                   LEFT JOIN players p ON p.id=r.player_id
                   LEFT JOIN houses h ON h.id=p.house_id
                   WHERE r.code=$1 AND r.expires_at > NOW()
                   FOR UPDATE OF r""",
                code,
            )
            if not row:
                return json_error("login_request_expired", 410)
            if not row["session_token"]:
                return web.json_response({"ok": True, "status": "pending"})
            if not row["is_active"]:
                await conn.execute("DELETE FROM desktop_login_requests WHERE code=$1", code)
                return json_error("account_disabled", 403)
            result = {
                "ok": True,
                "status": "approved",
                "token": row["session_token"],
                "player": {
                    "id": row["player_id"], "username": row["username"],
                    "telegram_id": row["telegram_id"], "role": row["role"],
                    "house_id": row["house_id"], "castle_name": row["castle_name"],
                    "house_name": row["house_name"], "is_active": row["is_active"],
                    "is_super_admin": row["is_super_admin"],
                },
            }
            await conn.execute("DELETE FROM desktop_login_requests WHERE code=$1", code)
    return web.json_response(result)


async def auth_handler(request):
    try:
        data = await request.json()
    except Exception:
        return json_error("invalid_json")

    init_data = data.get("init_data", "")
    validated = validate_telegram_init_data(init_data)
    if not validated:
        return json_error("telegram_auth_failed", 401)

    telegram_id, auth_date, telegram_user = validated
    async with request.app["db"].acquire() as conn:
        player = await conn.fetchrow(
            """
            SELECT p.id, p.username, p.telegram_id, p.role, p.house_id,
                   COALESCE(NULLIF(p.castle_name, ''), h.castle) AS castle_name,
                   h.name AS house_name, p.is_active, p.is_super_admin
            FROM players p
            LEFT JOIN houses h ON h.id = p.house_id
            WHERE p.telegram_id = $1
            """,
            telegram_id,
        )

        if not player:
            await conn.execute(
                """
                INSERT INTO telegram_login_requests
                    (telegram_id, telegram_username, first_name, last_name,
                     first_seen_at, last_seen_at, attempt_count)
                VALUES ($1, $2, $3, $4, NOW(), NOW(), 1)
                ON CONFLICT (telegram_id) DO UPDATE
                SET telegram_username = EXCLUDED.telegram_username,
                    first_name = EXCLUDED.first_name,
                    last_name = EXCLUDED.last_name,
                    last_seen_at = NOW(),
                    attempt_count = telegram_login_requests.attempt_count + 1
                """,
                telegram_id, telegram_user["username"],
                telegram_user["first_name"], telegram_user["last_name"],
            )
            player = await _auto_register_player(conn, telegram_id, telegram_user)
            if not player:
                return json_error("account_not_found", 404)
        if not player["is_active"]:
            return json_error("account_disabled", 403)

        await conn.execute(
            "UPDATE players SET telegram_auth_date = $1 WHERE id = $2",
            auth_date, player["id"]
        )

        token = secrets.token_urlsafe(48)
        token_hash = hash_session_token(token)
        forwarded_ip = request.headers.get("X-Real-IP") or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
        ip_address = (forwarded_ip or request.remote or "")[:64] or None
        user_agent = request.headers.get("User-Agent", "")[:1000] or None
        install_id = str(data.get("install_id") or request.headers.get("X-Game-Install-ID", "")).strip()[:80] or None
        await conn.execute(
            """
            INSERT INTO player_sessions
                (player_id, session_token_hash, created_at, expires_at, revoked_at, ip_address, user_agent, install_id, last_seen_at)
            VALUES ($1, $2, NOW(), NOW() + INTERVAL '7 days', NULL, $3, $4, $5, NOW())
            """,
            player["id"], token_hash, ip_address, user_agent, install_id
        )

    return web.json_response({
        "ok": True,
        "token": token,
        "player": {
            "id": player["id"],
            "username": player["username"],
            "telegram_id": player["telegram_id"],
            "role": await _dod_eff_role(request.app["db"], player["role"], player["house_id"], player["id"]),
            "house_id": player["house_id"],
            "castle_name": player["castle_name"],
            "house_name": player["house_name"],
            "is_active": player["is_active"],
            "is_super_admin": player["is_super_admin"],
        }
    })


KINGSLANDING_COURT_TELEGRAM_IDS = [
    6523502457,  # Aegon
    1679850486,  # Aemond
    6075025172,  # Helaena
    1057851448,  # Alicent
    8586298875,  # Erryk Cargyll
    8590353980,  # Ser Luthor
    8893096451,  # Ser Criston Cole
    8774384348,  # Ulf White
    8823771080,  # Grand Maester
]

DRAGONSTONE_COURT_TELEGRAM_IDS = [
    5632444639,  # Rhaenyra Targaryen
    7551277757,  # Daemon Targaryen
    8897601678,  # Rhaenys Targaryen
    8845823478,  # Baela Targaryen
    6751495290,  # Jacaerys Velaryon
    8082440635,  # Addam Velaryon
    7122047466,  # Hugh Hammer
    8537207185,  # Erryk Cargyll
    1183064616,  # Ser Lorent Marbrand
    8925154779,  # Ser Willam Royce
]

DRIFTMARK_COURT_TELEGRAM_IDS = [
    7650983591,  # Corlys Velaryon
    6541635048,  # Alan Velaryon
]

CLAW_ISLE_COURT_TELEGRAM_IDS = [
    8128459841,  # Bartimos Celtigar
]

DUSKENDALE_COURT_TELEGRAM_IDS = [
    6669583051,  # Reynald Darklyn
]

HIGHGARDEN_COURT_TELEGRAM_IDS = [
    435808866,   # Lionel Tyrell
    1214060391,  # Loras Tyrell
    6531093504,  # Leo Tyrell
]

OLDTOWN_COURT_TELEGRAM_IDS = [
    8511148410,  # Otto Hightower
    8849113201,  # Ormund Hightower
    5269911726,  # Gwayne Hightower
]

ARBOR_COURT_TELEGRAM_IDS = [
    8345844522,  # Garth Redwyne
]

TARLY_COURT_TELEGRAM_IDS = [
    8605396069,  # Alan Tarly
]

WINTERFELL_COURT_TELEGRAM_IDS = [
    6915810212,  # Cregan Stark
    7847392550,  # Rickon Stark
    8848754881,  # Benjen Stark
]

KARHOLD_COURT_TELEGRAM_IDS = [
    8772075836,  # Assis Karstark
]

BARROWTON_COURT_TELEGRAM_IDS = [
    6008315341,  # Roderick Dustin
]

CASTERLY_ROCK_COURT_TELEGRAM_IDS = [
    7355922500,  # Jason Lannister
    7865635509,  # Tyland Lannister
    7379737762,  # Loren Lannister
    1606528421,  # Johanna Lannister
]

CRAKEHALL_COURT_TELEGRAM_IDS = [
    7066209583,  # Karent Crakehall
]

# Telegram accounts explicitly introduced as members of the court rosters.
# Provision missing player rows so these users can pass /api/auth/telegram.
COURT_PLAYER_ACCOUNTS = [
    (7650983591, "Corlys Velaryon"),
    (6541635048, "Alan Velaryon"),
    (8128459841, "Bartimos Celtigar"),
    (6669583051, "Reynald Darklyn"),
    (435808866, "Lionel Tyrell"),
    (1214060391, "Loras Tyrell"),
    (6531093504, "Leo Tyrell"),
    (8511148410, "Otto Hightower"),
    (8849113201, "Ormund Hightower"),
    (5269911726, "Gwayne Hightower"),
    (8345844522, "Garth Redwyne"),
    (8605396069, "Alan Tarly"),
    (6915810212, "Cregan Stark"),
    (7847392550, "Rickon Stark"),
    (8848754881, "Benjen Stark"),
    (8772075836, "Assis Karstark"),
    (6008315341, "Roderick Dustin"),
    (7355922500, "Jason Lannister"),
    (7865635509, "Tyland Lannister"),
    (7379737762, "Loren Lannister"),
    (1606528421, "Johanna Lannister"),
    (7066209583, "Karent Crakehall"),
]


async def castle_members_handler(request):
    castle_name = request.match_info["castle_name"].strip()
    if not castle_name or len(castle_name) > 150:
        return json_error("invalid_castle_name")
    normalized_castle = normalize_court_name(castle_name)
    is_kings_landing = normalized_castle in (
        normalize_court_name("کینگزلندینگ"),
        normalize_court_name("King's Landing"),
    )
    is_dragonstone = normalized_castle in (
        normalize_court_name("دراگون‌استون"),
        normalize_court_name("Dragonstone"),
    )
    is_driftmark = normalized_castle in (
        normalize_court_name("دریفت‌مارک"),
        normalize_court_name("Driftmark"),
    )
    is_claw_isle = normalized_castle in (
        normalize_court_name("کلاوآیل"),
        normalize_court_name("کلاور آیل"),
        normalize_court_name("Claw Isle"),
    )
    is_duskendale = normalized_castle in (
        normalize_court_name("دانکدایل"),
        normalize_court_name("دانسکندیل"),
        normalize_court_name("Duskendale"),
    )
    is_highgarden = normalized_castle in (
        normalize_court_name("هایگاردن"),
        normalize_court_name("های‌گاردن"),
        normalize_court_name("Highgarden"),
    )
    is_oldtown = normalized_castle in (
        normalize_court_name("اولد تاون"),
        normalize_court_name("اولدتاؤن"),
        normalize_court_name("Oldtown"),
    )
    is_arbor = normalized_castle in (
        normalize_court_name("آربور"),
        normalize_court_name("The Arbor"),
        normalize_court_name("Arbor"),
    )
    is_horn_hill = normalized_castle in (
        normalize_court_name("هورن‌هیل"),
        normalize_court_name("هورن هیل"),
        normalize_court_name("Horn Hill"),
    )
    is_winterfell = normalized_castle in (
        normalize_court_name("وینترفل"),
        normalize_court_name("Winterfell"),
    )
    is_karhold = normalized_castle in (
        normalize_court_name("کارهولد"),
        normalize_court_name("Karhold"),
    )
    is_barrowton = normalized_castle in (
        normalize_court_name("باروتون"),
        normalize_court_name("Barrowton"),
    )
    is_casterly_rock = normalized_castle in (
        normalize_court_name("کسترلی‌راک"),
        normalize_court_name("کسترلی راک"),
        normalize_court_name("Casterly Rock"),
    )
    is_crakehall = normalized_castle in (
        normalize_court_name("کراکهال"),
        normalize_court_name("کرکهال"),
        normalize_court_name("Crakehall"),
    )
    async with request.app["db"].acquire() as conn:
        if is_kings_landing or is_dragonstone or is_driftmark or is_claw_isle or is_duskendale or is_highgarden or is_oldtown or is_arbor or is_horn_hill or is_winterfell or is_karhold or is_barrowton or is_casterly_rock or is_crakehall:
            approved_ids = (
                KINGSLANDING_COURT_TELEGRAM_IDS
                if is_kings_landing
                else DRAGONSTONE_COURT_TELEGRAM_IDS
                if is_dragonstone
                else DRIFTMARK_COURT_TELEGRAM_IDS
                if is_driftmark
                else CLAW_ISLE_COURT_TELEGRAM_IDS
                if is_claw_isle
                else DUSKENDALE_COURT_TELEGRAM_IDS
                if is_duskendale
                else HIGHGARDEN_COURT_TELEGRAM_IDS
                if is_highgarden
                else OLDTOWN_COURT_TELEGRAM_IDS
                if is_oldtown
                else ARBOR_COURT_TELEGRAM_IDS
                if is_arbor
                else TARLY_COURT_TELEGRAM_IDS
                if is_horn_hill
                else WINTERFELL_COURT_TELEGRAM_IDS
                if is_winterfell
                else KARHOLD_COURT_TELEGRAM_IDS
                if is_karhold
                else BARROWTON_COURT_TELEGRAM_IDS
                if is_barrowton
                else CASTERLY_ROCK_COURT_TELEGRAM_IDS
                if is_casterly_rock
                else CRAKEHALL_COURT_TELEGRAM_IDS
            )
            rows = await conn.fetch(
                """
                SELECT p.username, h.name AS house_name
                FROM players p
                LEFT JOIN houses h ON h.id = p.house_id
                WHERE p.is_active = TRUE
                  AND p.telegram_id = ANY($1::bigint[])
                ORDER BY p.username
                """,
                approved_ids,
            )
        else:
            canonical_castle = canonical_travel_castle(castle_name)
            castle_aliases = (
                [canonical_castle, *TRAVEL_CASTLE_ALIASES.get(canonical_castle, [])]
                if canonical_castle else [castle_name]
            )
            normalized_aliases = list({normalize_court_name(value) for value in castle_aliases})
            rows = await conn.fetch(
                """
                SELECT p.username, h.name AS house_name
                FROM players p
                LEFT JOIN houses h ON h.id = p.house_id
                WHERE p.is_active = TRUE
                  AND (
                    p.castle_name = ANY($1::text[])
                    OR h.castle = ANY($1::text[])
                    OR regexp_replace(
                        replace(replace(lower(COALESCE(p.castle_name, '')), 'ي', 'ی'), 'ك', 'ک'),
                        '[[:space:]‌]+', '', 'g'
                    ) = ANY($2::text[])
                    OR regexp_replace(
                        replace(replace(lower(COALESCE(h.castle, '')), 'ي', 'ی'), 'ك', 'ک'),
                        '[[:space:]‌]+', '', 'g'
                    ) = ANY($2::text[])
                  )
                ORDER BY p.username
                """,
                castle_aliases,
                normalized_aliases,
            )
    return web.json_response({
        "ok": True,
        "castle": castle_name,
        "members": [dict(row) for row in rows],
    })



def normalize_court_name(value):
    value = str(value or "").lower().replace("ي", "ی").replace("ك", "ک")
    return "".join(ch for ch in value if not ch.isspace() and ord(ch) != 8204 and ch not in "-'’_")


def court_posts_for_castle(castle_name):
    normalized = normalize_court_name(castle_name)
    if normalized in (normalize_court_name("کینگزلندینگ"), normalize_court_name("King's Landing")):
        return {
            "hand": "دست پادشاه",
            "ships": "استاد کشتی‌ها",
            "laws": "استاد قوانین",
            "coin": "استاد سکه",
            "whispers": "استاد نجواها",
            "army": "فرمانده ارتش سلطنتی",
            "kingsguard": "فرمانده گارد شاهی",
            "citywatch": "فرمانده گارد شهری",
        }
    if normalized in (normalize_court_name("دراگون‌استون"), normalize_court_name("Dragonstone")):
        return {
            "hand": "دست ملکه",
            "ships": "استاد کشتی‌ها",
            "laws": "استاد قوانین",
            "coin": "استاد سکه",
            "whispers": "استاد نجواها",
            "army": "فرمانده ارتش سلطنتی",
            "kingsguard": "فرمانده گارد شاهی",
            "citywatch": "فرمانده گارد شهری",
        }
    return {
        "spymaster": "رئیس جاسوسان قلعه",
        "commander": "فرمانده نیروهای قلعه",
        "treasurer": "خزانه‌دار قلعه",
    }


def player_court_castle(player):
    if not player:
        return None
    try:
        telegram_id = int(player.get("telegram_id") or 0)
    except (TypeError, ValueError):
        telegram_id = 0
    if telegram_id in DRAGONSTONE_COURT_TELEGRAM_IDS:
        return "دراگون‌استون"
    if telegram_id in KINGSLANDING_COURT_TELEGRAM_IDS:
        return "کینگزلندینگ"
    if telegram_id in DRIFTMARK_COURT_TELEGRAM_IDS:
        return "دریفت‌مارک"
    if telegram_id in CLAW_ISLE_COURT_TELEGRAM_IDS:
        return "کلاوآیل"
    if telegram_id in DUSKENDALE_COURT_TELEGRAM_IDS:
        return "دانکدایل"
    if telegram_id in HIGHGARDEN_COURT_TELEGRAM_IDS:
        return "هایگاردن"
    if telegram_id in OLDTOWN_COURT_TELEGRAM_IDS:
        return "اولد تاون"
    if telegram_id in ARBOR_COURT_TELEGRAM_IDS:
        return "آربور"
    if telegram_id in TARLY_COURT_TELEGRAM_IDS:
        return "هورن‌هیل"
    if telegram_id in WINTERFELL_COURT_TELEGRAM_IDS:
        return "وینترفل"
    if telegram_id in KARHOLD_COURT_TELEGRAM_IDS:
        return "کارهولد"
    if telegram_id in BARROWTON_COURT_TELEGRAM_IDS:
        return "باروتون"
    if telegram_id in CASTERLY_ROCK_COURT_TELEGRAM_IDS:
        return "کسترلی‌راک"
    if telegram_id in CRAKEHALL_COURT_TELEGRAM_IDS:
        return "کراکهال"
    return player.get("castle_name")


def can_manage_court(player, castle_name):
    if not player or not player.get("is_active"):
        return False
    try:
        telegram_id = int(player.get("telegram_id") or 0)
    except (TypeError, ValueError):
        telegram_id = 0
    castle = normalize_court_name(castle_name)
    # Royal appointments are strictly reserved for Aegon and Rhaenyra,
    # including when another account has global administrator privileges.
    if castle in (normalize_court_name("کینگزلندینگ"), normalize_court_name("King's Landing")):
        return telegram_id == 6523502457
    if castle in (normalize_court_name("دراگون‌استون"), normalize_court_name("Dragonstone")):
        return telegram_id == 5632444639
    if player.get("is_super_admin"):
        return True
    if castle in (normalize_court_name("دریفت‌مارک"), normalize_court_name("Driftmark")):
        return telegram_id == 7650983591
    if castle in (
        normalize_court_name("کلاوآیل"),
        normalize_court_name("کلاور آیل"),
        normalize_court_name("Claw Isle"),
    ):
        return telegram_id == 8128459841
    if castle in (
        normalize_court_name("دانکدایل"),
        normalize_court_name("دانسکندیل"),
        normalize_court_name("Duskendale"),
    ):
        return telegram_id == 6669583051
    if castle in (
        normalize_court_name("آربور"),
        normalize_court_name("The Arbor"),
        normalize_court_name("Arbor"),
    ):
        return telegram_id == 8345844522
    return (
        player.get("role") == "house_leader"
        and normalize_court_name(player.get("castle_name")) == castle
    )


def court_post_authority(post_key, castle_name):
    if post_key == "hand":
        return ["realm:delegated_executive", "realm:diplomacy", "realm:military", "realm:justice", "realm:treasury", "realm:intelligence"]
    if post_key == "ships":
        return ["realm:naval"]
    if post_key == "laws":
        return ["realm:justice"]
    if post_key == "coin":
        return ["realm:treasury"]
    if post_key == "whispers":
        return ["realm:intelligence"]
    if post_key == "army":
        return ["realm:military"]
    if post_key == "kingsguard":
        return ["realm:kingsguard"]
    if post_key == "citywatch":
        return ["realm:city_watch"]
    if post_key == "spymaster":
        return ["castle:intelligence"]
    if post_key == "commander":
        return ["castle:military"]
    if post_key == "treasurer":
        return ["castle:treasury"]
    return []


async def court_appointments_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    effective_castle = player_court_castle(player)
    castle_name = str(request.query.get("castle_name") or effective_castle or "").strip()
    if not castle_name or len(castle_name) > 150:
        return json_error("invalid_castle_name")
    if not player.get("is_super_admin") and normalize_court_name(castle_name) != normalize_court_name(effective_castle):
        return json_error("forbidden", 403)
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT post_key, appointee_name, updated_at
            FROM court_appointments
            WHERE castle_name = $1
            ORDER BY post_key
            """,
            castle_name,
        )
    posts = court_posts_for_castle(castle_name)
    appointments = {
        row["post_key"]: {
            "post_key": row["post_key"],
            "title": posts.get(row["post_key"], row["post_key"]),
            "appointee_name": row["appointee_name"],
            "updated_at": row["updated_at"].isoformat(),
            "authority": court_post_authority(row["post_key"], castle_name),
        }
        for row in rows
    }
    return web.json_response({
        "ok": True,
        "castle_name": castle_name,
        "appointments": appointments,
        "posts": posts,
        "can_manage": can_manage_court(player, castle_name),
        "sovereign_retains_final_authority": True,
    })


async def court_appointment_update_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
    except Exception:
        return json_error("invalid_json")
    effective_castle = player_court_castle(player)
    castle_name = str(data.get("castle_name") or effective_castle or "").strip()
    post_key = str(data.get("post_key") or "").strip()
    appointee_name = str(data.get("appointee_name") or "").strip()
    if not castle_name or len(castle_name) > 150 or len(appointee_name) > 150:
        return json_error("invalid_appointment")
    if not can_manage_court(player, castle_name):
        return json_error("forbidden", 403)
    posts = court_posts_for_castle(castle_name)
    if post_key not in posts:
        return json_error("invalid_court_post")
    if not appointee_name:
        async with request.app["db"].acquire() as conn:
            await conn.execute(
                "DELETE FROM court_appointments WHERE castle_name = $1 AND post_key = $2",
                castle_name, post_key,
            )
        return web.json_response({"ok": True, "removed": True, "post_key": post_key})
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow(
            """
            INSERT INTO court_appointments (castle_name, post_key, appointee_name, appointed_by, updated_at)
            VALUES ($1, $2, $3, $4, NOW())
            ON CONFLICT (castle_name, post_key)
            DO UPDATE SET appointee_name = EXCLUDED.appointee_name,
                          appointed_by = EXCLUDED.appointed_by,
                          updated_at = NOW()
            RETURNING post_key, appointee_name, updated_at
            """,
            castle_name, post_key, appointee_name, player["id"],
        )
    return web.json_response({
        "ok": True,
        "appointment": {
            "post_key": row["post_key"],
            "title": posts[post_key],
            "appointee_name": row["appointee_name"],
            "updated_at": row["updated_at"].isoformat(),
            "authority": court_post_authority(post_key, castle_name),
        },
    })



TRAVEL_CASTLE_ALIASES = {
    "دراگون‌استون": ["دراگون‌استون", "دراگون استون", "Dragonstone", "Dragon Stone"],
    "کینگزلندینگ": ["کینگزلندینگ", "کینگز لندینگ", "King's Landing", "King’s Landing", "Kings Landing"],
    "اولدتاون": ["اولدتاون", "اولد تاون", "Oldtown", "Old Town"],
    "دریفت‌مارک": ["دریفت‌مارک", "دریفت مارک", "Driftmark"],
    "سلتگار": ["سلتگار", "کلاو آیل", "Claw Isle"],
    "دارکلین": ["دارکلین", "دانسکندیل", "Duskendale"],
    "ریوران": ["ریوران", "ریورران", "Riverrun"],
    "استون‌هج": ["استون‌هج", "استون هج", "استون هِج", "Stone Hedge"],
    "ریون‌تری‌هال": ["ریون‌تری‌هال", "ریون تری هال", "Raventree Hall"],
    "تویینز": ["تویینز", "Twins", "The Twins"],
    "وینترفل": ["وینترفل", "Winterfell"],
    "لاست هرت": ["لاست هرت", "لست هرت", "Last Hearth"],
    "کارهولد": ["کارهولد", "Karhold"],
    "باروتون": ["باروتون", "Barrowton"],
    "کسترلی‌راک": ["کسترلی‌راک", "کسترلی راک", "Casterly Rock"],
    "کرکهال": ["کرکهال", "کراکهال", "Crakehall"],
    "گلدن‌توس": ["گلدن‌توس", "گلدن توث", "Golden Tooth"],
    "های‌گاردن": ["های‌گاردن", "های گاردن", "Highgarden"],
    "هورن‌هیل": ["هورن‌هیل", "هورن هیل", "Horn Hill"],
    "آربور": ["آربور", "Arbor", "The Arbor"],
    "استورمزاند": ["استورمزاند", "استورمز اند", "Storm's End", "Storm’s End"],
    "نایت‌سانگ": ["نایت‌سانگ", "نایت سونگ", "Nightsong"],
    "قلعه سوان": ["قلعه سوان", "استون‌هلم", "Stonehelm", "House Swann"],
    "قلعه فل": ["قلعه فل", "فل‌وود هال", "Felwood", "House Fell"],
    "ایری": ["ایری", "Eyrie", "The Eyrie"],
    "ران‌استون": ["ران‌استون", "ران استون", "رانستون", "Runestone"],
    "هارتس‌هوم": ["هارتس‌هوم", "هارتس هوم", "Harte's Home", "Harte’s Home"],
    "سان‌اسپیر": ["سان‌اسپیر", "سان اسپیر", "Sunspear"],
    "یرنوود": ["یرنوود", "Yronwood"],
    "اسکای‌ریچ": ["اسکای‌ریچ", "اسکای ریچ", "Skyreach"],
    "گادزگریس": ["گادزگریس", "Godsgrace"],
    "استارفال": ["استارفال", "Starfall"],
    "پایک": ["پایک", "Pyke"],
    "ده برج": ["ده برج", "Ten Towers"],
    "بلک‌تاید": ["بلک‌تاید", "بلک تاید", "Blacktyde"],
    "گریت‌ویک": ["گریت‌ویک", "گریت ویک", "Great Wyk"],
}


# DODV90
_DOD_V90_STATS = {
'rhaenyra targaryen':(55,40,50,82,70,72,85,80,78,55),
'daemon targaryen':(96,82,96,78,84,90,82,45,52,15),
'jacaerys velaryon':(70,60,68,78,68,72,84,72,62,55),
'baela targaryen':(78,62,74,66,60,70,76,55,48,40),
'rhaena targaryen':(40,35,35,76,50,45,72,68,62,60),
'rhaenys targaryen':(82,50,66,86,84,80,88,84,74,52),
'hugh hammer':(70,85,72,40,35,40,30,20,20,15),
'erryk cargyll':(88,84,95,55,60,70,62,45,40,70),
'arryk cargyll':(90,86,96,52,56,66,55,42,38,68),
'addam velaryon':(80,72,80,66,65,72,78,60,50,45),
'adam velaryon':(80,72,80,66,65,72,78,60,50,45),
'ser lorent marbrand':(82,80,80,55,62,78,60,50,48,60),
'ser willam royce':(76,78,76,58,60,66,58,50,52,58),
'ser steffon darklyn':(80,78,82,52,55,65,55,45,50,60),
'aegon ii targaryen':(62,70,60,45,35,48,40,30,28,32),
'helaena targaryen':(15,12,10,92,40,30,65,60,40,70),
'alicent hightower':(12,10,8,85,70,55,82,86,76,92),
'aemond targaryen':(92,78,92,76,72,76,45,35,42,18),
'criston cole':(90,84,94,48,50,72,60,38,40,55),
'ser luthor largent':(76,80,76,40,50,60,40,30,30,45),
'ulf white':(68,80,66,30,35,48,30,15,20,25),
'alf white':(68,80,66,30,35,48,30,15,20,25),
'the high septon':(10,10,5,60,50,60,70,76,68,98),
'سپتون اعظم':(10,10,5,60,50,60,70,76,68,98),
'daeron targaryen':(74,62,72,70,66,64,80,70,52,48),
'otto hightower':(28,30,25,92,90,70,62,92,94,50),
'ormund hightower':(62,60,58,72,70,78,64,74,86,70),
'ser jon roxton':(80,74,84,55,58,64,62,55,48,45),
'ser gwayne hightower':(84,76,84,56,60,70,66,56,46,70),
'corlys velaryon':(82,62,76,90,92,88,86,88,96,40),
'bartimos celtigar':(38,30,28,76,64,50,48,66,86,55),
'ynald darklyn':(58,60,56,62,55,60,50,50,58,52),
'lord reynald darklyn':(58,60,56,62,55,60,50,50,58,52),
'oscar tully':(62,60,62,56,52,54,60,58,52,48),
'edmund tully':(55,52,52,68,64,66,60,72,76,50),
'kermit tully':(40,40,38,60,56,50,52,60,58,50),
'tansy tully':(22,20,18,66,50,40,70,70,64,55),
'amos bracken':(52,56,50,50,52,52,48,40,52,40),
'benjicot blackwood':(70,68,68,55,58,66,60,48,52,50),
'forrest frey':(40,40,38,55,50,48,38,55,58,30),
'cregan stark':(90,86,90,80,86,92,86,76,82,60),
'rickon stark':(30,28,24,60,48,40,52,60,66,40),
'benjen stark':(60,60,58,60,56,58,60,55,50,50),
'sara snow':(8,8,5,66,40,30,55,50,40,40),
'harmond umber':(76,92,76,40,48,70,60,40,50,45),
'alys karstark':(34,30,28,64,50,56,66,58,64,45),
'roderick dustin':(80,78,78,56,60,68,55,52,50,50),
'jason lannister':(84,82,82,60,70,86,62,66,72,45),
'tyland lannister':(24,20,18,86,78,50,54,82,90,30),
'loreon lannister':(36,34,30,62,56,56,60,58,66,55),
'johanna lannister':(8,8,6,60,48,40,60,64,62,45),
'clarrent crakehall':(74,80,72,50,58,66,50,50,54,50),
'humphrey lefford':(56,58,54,54,52,50,48,50,52,50),
'lyonel tyrell':(62,60,60,70,72,72,66,74,84,50),
'loras tyrell':(88,76,94,55,58,78,90,56,42,45),
'leo tyrell':(78,76,80,58,66,76,64,60,62,50),
'jancia fossoway':(34,30,28,60,50,46,62,64,56,50),
'alan tarly':(78,76,76,60,66,72,56,52,56,50),
'garth redwyne':(52,54,50,56,64,62,58,62,84,40),
'borros baratheon':(80,84,78,52,60,72,58,48,52,40),
'royce baratheon':(74,76,72,50,56,62,56,50,52,40),
'cassandra baratheon':(34,30,30,68,56,56,72,64,60,40),
'royce caron':(64,66,62,50,50,54,52,50,48,45),
'byron swann':(66,70,64,48,50,56,46,44,48,40),
'willis fell':(60,62,58,46,46,50,44,40,50,42),
'jeyne arryn':(24,20,20,82,72,72,78,80,86,55),
'arnold arryn':(48,50,48,52,48,50,52,48,50,55),
'joffrey arryn':(50,50,48,52,52,50,50,52,52,55),
'yorbert royce':(74,76,72,52,56,66,52,48,50,50),
'leowyn corbray':(82,70,92,52,56,68,60,48,46,50),
'qoren martell':(64,64,60,70,70,76,66,76,82,50),
'aliandra martell':(24,22,20,66,60,52,74,76,68,50),
'coryanne martell':(28,26,24,66,58,52,76,78,62,52),
'anders yronwood':(74,76,72,56,60,68,54,44,50,45),
'franklyn fowler':(56,58,54,56,56,56,50,48,52,48),
'delonne allyrion':(22,20,18,66,54,46,66,72,68,50),
'edric dayne':(78,72,78,58,60,68,58,44,48,45),
'dalton greyjoy':(82,84,78,62,70,84,60,40,46,58),
'veron greyjoy':(70,70,68,50,54,66,54,42,48,52),
'ser harras harlaw':(76,78,74,50,56,68,50,44,52,55),
'lorren blacktyde':(64,66,60,50,56,66,52,44,52,45),
'gorold goodbrother':(68,70,64,46,50,62,50,40,48,50),
}

TRAVEL_CHARACTER_ROSTER = {
    "دراگون‌استون": [
        "رینیرا تارگرین | Rhaenyra Targaryen",
        "دیمون تارگرین | Daemon Targaryen",
        "جیسریس ولاریون | Jacaerys Velaryon",
        "بیلا تارگرین | Baela Targaryen",
        "رینا تارگرین | Rhaena Targaryen",
        "رینیس تارگرین | Rhaenys Targaryen",
        "هیو همر | Hugh Hammer",
        "اریک کارگیل | Erryk Cargyll",
        "آدام ولاریون | Addam Velaryon",
        "سر لورنت ماربریند | Ser Lorent Marbrand",
        "سر ویلیام رویس | Ser Willam Royce",
        "سر استفون دارکلین | Ser Steffon Darklyn"
    ],
    "کینگزلندینگ": [
        "اگان دوم تارگرین | Aegon II Targaryen",
        "هلینا تارگرین | Helaena Targaryen",
        "الیسنت های‌تاور | Alicent Hightower",
        "ایموند تارگرین | Aemond Targaryen",
        "کریستون کول | Criston Cole",
        "سر لوثر لارجنت | Ser Luthor Largent",
        "اریک کارگیل | Arryk Cargyll",
        "اولف وایت | Ulf White",
        "سپتون اعظم"
    ],
    "اولدتاون": [
        "دیرون تارگرین | Daeron Targaryen",
        "اتو های‌تاور | Otto Hightower",
        "اورموند های‌تاور | Ormund Hightower",
        "سر جون روکستون | Ser Jon Roxton",
        "سر گوین های‌تاور | Ser Gwayne Hightower"
    ],
    "دریفت‌مارک": [
        "کورلیس ولاریون | Corlys Velaryon",
        "آدام ولاریون | Addam Velaryon"
    ],
    "سلتگار": [
        "بارتیموس سلتگار | Bartimos Celtigar"
    ],
    "دارکلین": [
        "ینالد دارکلین | Ynald Darklyn"
    ],
    "ریوران": [
        "اسکار تالی | Oscar Tully",
        "ادموند تالی | Edmund Tully",
        "کرمیت تالی | Kermit Tully",
        "تینسا تالی | Tansy Tully"
    ],
    "استون‌هج": [
        "آموس براکن | Amos Bracken"
    ],
    "ریون‌تری‌هال": [
        "بنجیکات بلک‌وود | Benjicot Blackwood"
    ],
    "تویینز": [
        "فورست فری | Forrest Frey"
    ],
    "وینترفل": [
        "کریگان استارک | Cregan Stark",
        "ریکان استارک | Rickon Stark",
        "بنجن استارک | Benjen Stark",
        "سارا اسنو | Sara Snow"
    ],
    "لاست هرت": [
        "هارموند آمبر | Harmond Umber"
    ],
    "کارهولد": [
        "آلیس کاراستارک | Alys Karstark"
    ],
    "باروتون": [
        "رودریک داستین | Roderick Dustin"
    ],
    "کسترلی‌راک": [
        "جیسون لنیستر | Jason Lannister",
        "تایلند لنیستر | Tyland Lannister",
        "لورِن لنیستر | Loreon Lannister",
        "جُهانا لنیستر | Johanna Lannister"
    ],
    "کرکهال": [
        "کلارنت کرکهال | Clarrent Crakehall"
    ],
    "گلدن‌توس": [
        "هامفری لفورد | Humphrey Lefford"
    ],
    "های‌گاردن": [
        "لیونل تایرل | Lyonel Tyrell",
        "لوراس تایرل | Loras Tyrell",
        "لئو تایرل | Leo Tyrell",
        "جنسیا فاسوی | Jancia Fossoway"
    ],
    "هورن‌هیل": [
        "آلن تارلی | Alan Tarly"
    ],
    "آربور": [
        "گارث ردواین | Garth Redwyne"
    ],
    "استورمزاند": [
        "بوروس باراثیون | Borros Baratheon",
        "رویس باراثیون | Royce Baratheon",
        "کاساندرا باراثیون | Cassandra Baratheon"
    ],
    "نایت‌سانگ": [
        "رویس کارون | Royce Caron"
    ],
    "قلعه سوان": [
        "بایرون سوان | Byron Swann"
    ],
    "قلعه فل": [
        "ویلیس فل | Willis Fell"
    ],
    "ایری": [
        "جین آرین | Jeyne Arryn",
        "آرنولد آرین | Arnold Arryn",
        "جوفری آرین | Joffrey Arryn"
    ],
    "ران‌استون": [
        "یوربرت رویس | Yorbert Royce"
    ],
    "هارتس‌هوم": [
        "لئووین کوربری | Leowyn Corbray"
    ],
    "سان‌اسپیر": [
        "قورن مارتل | Qoren Martell",
        "آلیاندرا مارتل | Aliandra Martell",
        "کوریان مارتل | Coryanne Martell"
    ],
    "یرنوود": [
        "آندرس یرونوود | Anders Yronwood"
    ],
    "اسکای‌ریچ": [
        "فرانکلین فولر | Franklyn Fowler"
    ],
    "گادزگریس": [
        "دلون آلیرین | Delonne Allyrion"
    ],
    "استارفال": [
        "ادریک دین | Edric Dayne"
    ],
    "پایک": [
        "دالتون گریجوی | Dalton Greyjoy",
        "ورون گریجوی | Veron Greyjoy"
    ],
    "ده برج": [
        "سر هاراس هارلو | Ser Harras Harlaw"
    ],
    "بلک‌تاید": [
        "لورِن بلکتاید | Lorren Blacktyde"
    ],
    "گریت‌ویک": [
        "گورولد گودبرو | Gorold Goodbrother"
    ]
}

def canonical_travel_castle(value):
    normalized = normalize_court_name(value)
    for canonical, aliases in TRAVEL_CASTLE_ALIASES.items():
        if normalized == normalize_court_name(canonical) or any(
            normalized == normalize_court_name(alias) for alias in aliases
        ):
            return canonical
    return None


async def _my_travel_chars(request, player):  # DODV68
    try:
        async with request.app["db"].acquire() as c:
            rows = await c.fetch("SELECT character_name FROM character_profiles WHERE owner_player_id = $1", player["id"])
        return [str(r["character_name"]).split("|")[-1].strip().lower() for r in rows]
    except Exception:
        return []


async def court_knights_handler(request):  # DODV68
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    out = []
    async with request.app["db"].acquire() as conn:
        try:
            rows = await conn.fetch(
                """SELECT cp.character_name, pl.telegram_id, k.castle, k.hname
                   FROM character_profiles cp LEFT JOIN players pl ON pl.id = cp.owner_player_id
                   LEFT JOIN LATERAL (
                     SELECT COALESCE(NULLIF(lp.castle_name, ''), h.castle) AS castle, h.name AS hname
                     FROM knight_contracts c JOIN houses h ON h.id = c.house_id
                     LEFT JOIN players lp ON lp.id = c.lord_player_id
                     WHERE c.knight_player_id = cp.owner_player_id AND c.status = 'active' AND c.ends_at > NOW()
                     ORDER BY c.id DESC LIMIT 1) k ON TRUE
                   WHERE cp.house = $1""", "شوالیه‌ها")
        except Exception:
            rows = await conn.fetch(
                "SELECT cp.character_name, pl.telegram_id, NULL AS castle, NULL AS hname FROM character_profiles cp LEFT JOIN players pl ON pl.id = cp.owner_player_id WHERE cp.house = $1", "شوالیه‌ها")
    for r in rows:
        out.append({"name": r["character_name"], "telegram_id": r["telegram_id"], "castle": r["castle"], "house": r["hname"]})
    return web.json_response({"ok": True, "knights": out})


async def character_travel_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    requested_castle = str(request.query.get("castle_name") or "").strip()
    castle = canonical_travel_castle(requested_castle)
    if not castle:
        return json_error("invalid_castle_name")
    player_castle = canonical_travel_castle(player.get("castle_name"))
    can_travel = bool(player.get("is_super_admin") or player_castle == castle)
    if not can_travel:
        return json_error("forbidden", 403)
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT character_name, home_castle, current_castle, travel_type, updated_at
            FROM character_travels
            WHERE current_castle = $1 AND home_castle <> current_castle
            ORDER BY character_name
            """,
            castle,
        )
        away_rows = await conn.fetch(
            """
            SELECT character_name, home_castle, current_castle, travel_type, updated_at
            FROM character_travels
            WHERE home_castle = $1 AND current_castle <> home_castle
            ORDER BY character_name
            """,
            castle,
        )
    def travel_item(row):
        return {
            "character_name": row["character_name"],
            "home_castle": row["home_castle"],
            "current_castle": row["current_castle"],
            "destination_castle": row["current_castle"],
            "travel_type": row["travel_type"] or "temporary",
            "court_member": (row["travel_type"] or "temporary") == "permanent",
            "updated_at": row["updated_at"].isoformat(),
        }
    arrivals = [travel_item(row) for row in rows]
    return web.json_response({
        "ok": True,
        "castle_name": castle,
        "can_travel": can_travel,
        "my_characters": await _my_travel_chars(request, player),
        "destinations": list(TRAVEL_CASTLE_ALIASES.keys()),
        "court_members": [item for item in arrivals if item["court_member"]],
        "guests": [item for item in arrivals if not item["court_member"]],
        "away": [travel_item(row) for row in away_rows],
    })


async def character_travel_update_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
    except Exception:
        return json_error("invalid_json")
    character_name = str(data.get("character_name") or "").strip()
    home_castle = canonical_travel_castle(data.get("home_castle"))
    destination = canonical_travel_castle(data.get("destination_castle"))
    travel_type = str(data.get("travel_type") or "temporary").strip().lower()
    if travel_type not in ("temporary", "permanent"):
        return json_error("invalid_travel_type")
    player_castle = canonical_travel_castle(player.get("castle_name"))
    if not character_name or len(character_name) > 150 or not home_castle or not destination:
        return json_error("invalid_travel")
    allowed_names = TRAVEL_CHARACTER_ROSTER.get(home_castle, [])
    if character_name not in allowed_names:
        return json_error("unknown_character")
    if not player.get("is_super_admin") and player_castle != home_castle:
        return json_error("forbidden", 403)
    if not player.get("is_super_admin"):  # DODV50: هر کس فقط سفرِ کرکتر خودش
        _en = character_name.split("|")[-1].strip().lower()
        async with request.app["db"].acquire() as _c:
            _own = await _c.fetch("SELECT lower(character_name) AS n, owner_player_id AS o FROM character_profiles WHERE owner_player_id IS NOT NULL")
        _mine = _other = False
        for _r in _own:
            if _r["n"].split("|")[-1].strip() == _en:
                if _r["o"] == player["id"]:
                    _mine = True
                else:
                    _other = True
        if not _mine:  # DODV68: فقط ادمین دیگران را سفر می‌دهد
            return json_error("travel_own_character_only", 403)
    async with request.app["db"].acquire() as conn:
        if destination == home_castle:
            await conn.execute(
                "DELETE FROM character_travels WHERE character_name = $1 AND home_castle = $2",
                character_name, home_castle,
            )
            updated_at = None
        else:
            row = await conn.fetchrow(
                """
                INSERT INTO character_travels
                    (character_name, home_castle, current_castle, travel_type, last_travel_by, updated_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
                ON CONFLICT (character_name, home_castle)
                DO UPDATE SET current_castle = EXCLUDED.current_castle,
                              travel_type = EXCLUDED.travel_type,
                              last_travel_by = EXCLUDED.last_travel_by,
                              updated_at = NOW()
                RETURNING updated_at
                """,
                character_name, home_castle, destination, travel_type, player["id"],
            )
            updated_at = row["updated_at"].isoformat()
    try:
        globals()["_GC"].fire_travel(player, character_name, home_castle, destination)  # DODCHATS
    except Exception:
        pass
    return web.json_response({
        "ok": True,
        "character_name": character_name,
        "home_castle": home_castle,
        "current_castle": destination,
        "travel_type": travel_type if destination != home_castle else None,
        "court_member": destination != home_castle and travel_type == "permanent",
        "returned_home": destination == home_castle,
        "updated_at": updated_at,
    })




MARRIAGE_CEREMONIES = {
    "ordinary": {"name": "معمولی", "coins": 200, "food": 150, "wine": 5, "bonus": 5, "days": 3},
    "noble": {"name": "اشرافی", "coins": 600, "food": 400, "wine": 15, "bonus": 12, "days": 6},
    "royal": {"name": "سلطنتی", "coins": 1500, "food": 1000, "wine": 40, "bonus": 22, "days": 10},
}


# DODMARRTEST
def _dod_marriage_test():
    if os.getenv("MARRIAGE_TEST", "") == "1":
        return True
    return os.path.exists(os.path.join(os.path.dirname(os.path.abspath(__file__)), "MARRIAGE_TEST"))


# DODMARRFIX
_DOD_FREE_SP = ('', 'مجرد', 'نامشخص', 'ندارد', 'هنوز ازدواج نکرده', 'نیازمند تعیین', 'ثبت نشده', '-', '—', 'بدون همسر', 'ازدواج نکرده')
_DOD_FREE_SQL = "COALESCE(BTRIM(cp.spouse),'') IN (" + ",".join("'" + _x + "'" for _x in _DOD_FREE_SP) + ")"
_DOD_NOTWIN_SQL = "NOT (POSITION('|' IN cp.character_name)=0 AND EXISTS (SELECT 1 FROM character_profiles tw WHERE POSITION('|' IN tw.character_name)>0 AND LOWER(BTRIM(SPLIT_PART(tw.character_name,'|',2)))=LOWER(BTRIM(cp.character_name))))"
_DOD_NOMARR_SQL = "NOT EXISTS (SELECT 1 FROM marriages mm WHERE mm.bride_profile_id=cp.id OR mm.groom_profile_id=cp.id)"
_DOD_NAME_SQL = "CASE WHEN POSITION('|' IN cp.character_name)>0 THEN BTRIM(SPLIT_PART(cp.character_name,'|',1)) ELSE cp.character_name END"
_DOD_GENDER_SQL = "CASE WHEN LOWER(COALESCE(cp.gender,'')) IN ('male','m','مرد') THEN 'male' WHEN LOWER(COALESCE(cp.gender,'')) IN ('female','f','زن','مؤنث','مونث') THEN 'female' ELSE COALESCE(cp.gender,'') END"
_DOD_FEMALE_SQL = "LOWER(COALESCE(cp.gender,'')) IN ('female','f','زن','مؤنث','مونث')"


def _dod_pn(value):
    return str(value or "").split("|")[0].strip()


def _dod_spouse_free(value):
    return str(value or "").strip() in _DOD_FREE_SP


async def _dod_sync_twins(conn, profile_id, spouse_name):
    await conn.execute("""
        UPDATE character_profiles t SET spouse=$1, updated_at=NOW()
        FROM character_profiles p
        WHERE p.id=$2 AND t.id<>p.id AND POSITION('|' IN t.character_name)=0
          AND LOWER(BTRIM(t.character_name))=LOWER(BTRIM(SPLIT_PART(p.character_name,'|',2)))
    """, spouse_name, profile_id)


async def marriage_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        own = await conn.fetch(f"""
            SELECT cp.id, {_DOD_NAME_SQL} AS character_name, {_DOD_GENDER_SQL} AS gender, cp.spouse,
                   ({_DOD_FREE_SQL} AND {_DOD_NOMARR_SQL}) AS free
            FROM character_profiles cp
            WHERE cp.owner_player_id=$1 AND {_DOD_NOTWIN_SQL}
            ORDER BY 2
        """, player["id"])
        available = await conn.fetch(f"""
            SELECT cp.id, {_DOD_NAME_SQL} AS character_name, cp.house, p.id AS player_id,
                   p.username AS player_name, h.name AS house_name
            FROM character_profiles cp
            JOIN players p ON p.id=cp.owner_player_id AND p.is_active=TRUE
            LEFT JOIN houses h ON h.id=p.house_id
            WHERE {_DOD_FEMALE_SQL} AND p.id<>$1 AND {_DOD_FREE_SQL} AND {_DOD_NOMARR_SQL} AND {_DOD_NOTWIN_SQL}
            ORDER BY p.username, 2
        """, player["id"])
        if _dod_marriage_test():
            _og = await conn.fetch(f"""
                SELECT cp.id, {_DOD_NAME_SQL} AS character_name, 'male' AS gender, cp.spouse, TRUE AS free
                FROM character_profiles cp
                WHERE LOWER(COALESCE(cp.gender,'')) IN ('male','m','مرد')
                  AND (cp.owner_player_id IS NULL OR NOT EXISTS (SELECT 1 FROM players pp WHERE pp.id=cp.owner_player_id AND pp.is_active=TRUE))
                  AND {_DOD_FREE_SQL} AND {_DOD_NOMARR_SQL} AND {_DOD_NOTWIN_SQL}
                ORDER BY cp.house, 2
            """)
            own = list(own) + list(_og)
            _tb = await conn.fetch(f"""
                SELECT cp.id, {_DOD_NAME_SQL} AS character_name, cp.house, NULL::bigint AS player_id,
                       'آزمایشی' AS player_name, cp.house AS house_name
                FROM character_profiles cp
                WHERE {_DOD_FEMALE_SQL}
                  AND (cp.owner_player_id IS NULL OR cp.owner_player_id=$1
                       OR NOT EXISTS (SELECT 1 FROM players pp WHERE pp.id=cp.owner_player_id AND pp.is_active=TRUE))
                  AND {_DOD_FREE_SQL} AND {_DOD_NOMARR_SQL} AND {_DOD_NOTWIN_SQL}
                ORDER BY cp.house, 2
            """, player["id"])
            available = list(available) + list(_tb)
        inbox = await conn.fetch("""
            SELECT mp.id, mp.status, mp.created_at, mp.groom_profile_id,
                   BTRIM(SPLIT_PART(gp.character_name,'|',1)) AS groom_name, gp.house AS groom_house,
                   mp.groom_player_id, p.username AS groom_player_name
            FROM marriage_proposals mp
            JOIN character_profiles gp ON gp.id=mp.groom_profile_id
            JOIN players p ON p.id=mp.groom_player_id
            WHERE mp.bride_player_id=$1 AND mp.status='pending' AND mp.bride_profile_id IN (SELECT id FROM character_profiles WHERE owner_player_id=$1)  -- DODV43
            ORDER BY mp.created_at DESC
        """, player["id"])
        outbox = await conn.fetch("""
            SELECT mp.id, mp.status, mp.created_at, BTRIM(SPLIT_PART(bp.character_name,'|',1)) AS bride_name,
                   p.username AS bride_player_name
            FROM marriage_proposals mp
            JOIN character_profiles bp ON bp.id=mp.bride_profile_id
            JOIN players p ON p.id=mp.bride_player_id
            WHERE mp.groom_player_id=$1 AND mp.groom_profile_id IN (SELECT id FROM character_profiles WHERE owner_player_id=$1)
            ORDER BY mp.created_at DESC LIMIT 50
        """, player["id"])
        marriages = await conn.fetch("""
            SELECT m.*, BTRIM(SPLIT_PART(gp.character_name,'|',1)) AS groom_name, BTRIM(SPLIT_PART(bp.character_name,'|',1)) AS bride_name,
                   gh.name AS groom_house_name, bh.name AS bride_house_name
            FROM marriages m
            JOIN character_profiles gp ON gp.id=m.groom_profile_id
            JOIN character_profiles bp ON bp.id=m.bride_profile_id
            LEFT JOIN players gpl ON gpl.id=m.groom_player_id
            LEFT JOIN players bpl ON bpl.id=m.bride_player_id
            LEFT JOIN houses gh ON gh.id=gpl.house_id
            LEFT JOIN houses bh ON bh.id=bpl.house_id
            WHERE (m.groom_player_id=$1 AND m.groom_profile_id IN (SELECT id FROM character_profiles WHERE owner_player_id=$1)) OR (m.bride_player_id=$1 AND m.bride_profile_id IN (SELECT id FROM character_profiles WHERE owner_player_id=$1))
            ORDER BY m.created_at DESC
        """, player["id"])
        gifts = await conn.fetch("""
            SELECT wg.id, wg.item_name, wg.quantity, wg.created_at,
                   p.username AS sender_name, wi.marriage_id
            FROM wedding_gifts wg
            JOIN wedding_invitations wi ON wi.id=wg.invitation_id
            JOIN players p ON p.id=wg.sender_player_id
            JOIN marriages m ON m.id=wi.marriage_id
            WHERE ((m.groom_player_id=$1 AND m.groom_profile_id IN (SELECT id FROM character_profiles WHERE owner_player_id=$1)) OR (m.bride_player_id=$1 AND m.bride_profile_id IN (SELECT id FROM character_profiles WHERE owner_player_id=$1)))
            ORDER BY wg.created_at DESC LIMIT 200
        """, player["id"])
        invitations = await conn.fetch("""
            SELECT wi.id, wi.response, wi.created_at, m.id AS marriage_id,
                   BTRIM(SPLIT_PART(gp.character_name,'|',1)) AS groom_name, BTRIM(SPLIT_PART(bp.character_name,'|',1)) AS bride_name,
                   m.ceremony_level, m.ceremony_at, g.username AS groom_player_name,
                   b.username AS bride_player_name
            FROM wedding_invitations wi
            JOIN marriages m ON m.id=wi.marriage_id
            JOIN character_profiles gp ON gp.id=m.groom_profile_id
            JOIN character_profiles bp ON bp.id=m.bride_profile_id
            JOIN players g ON g.id=m.groom_player_id
            JOIN players b ON b.id=m.bride_player_id
            WHERE wi.invited_player_id=$1 AND wi.created_at >= COALESCE((SELECT jr.decided_at FROM join_requests jr WHERE jr.player_id=$1 AND jr.status='approved'),'-infinity'::timestamptz)
            ORDER BY wi.created_at DESC LIMIT 100
        """, player["id"])
    def iso(row, key):
        value=row[key]
        return value.isoformat() if value else None
    def clean(row, dates=()):
        item=dict(row)
        for key in dates:
            item[key]=iso(row,key)
        return item
    return web.json_response({
        "ok": True, "my_characters":[dict(r) for r in own],
        "available_brides":[dict(r) for r in available],
        "incoming":[clean(r,("created_at",)) for r in inbox],
        "outgoing":[clean(r,("created_at",)) for r in outbox],
        "marriages":[clean(r,("created_at","ceremony_at","satisfaction_expires_at")) for r in marriages],
        "invitations":[clean(r,("created_at","ceremony_at")) for r in invitations],
        "gifts":[clean(r,("created_at",)) for r in gifts],
        "ceremonies": MARRIAGE_CEREMONIES,
    })


async def marriage_proposal_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        data=await request.json()
        groom_id=int(data.get("groom_profile_id",0))
        bride_id=int(data.get("bride_profile_id",0))
    except (ValueError,TypeError,Exception):
        return json_error("invalid_proposal")
    if groom_id<=0 or bride_id<=0 or groom_id==bride_id:
        return json_error("invalid_proposal")
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            groom=await conn.fetchrow("""
                SELECT id,owner_player_id,character_name,gender,spouse
                FROM character_profiles WHERE id=$1 FOR UPDATE
            """,groom_id)
            bride=await conn.fetchrow("""
                SELECT id,owner_player_id,character_name,gender,spouse
                FROM character_profiles WHERE id=$1 FOR UPDATE
            """,bride_id)
            if not groom or groom["owner_player_id"]!=player["id"]:
                return json_error("groom_not_owned",403)
            if not bride or bride["gender"]!="female" or groom["gender"]!="male":
                return json_error("male_to_female_only",403)
            if bride["owner_player_id"]==player["id"]:
                return json_error("cannot_propose_to_self")
            if not bride["owner_player_id"] and _dod_marriage_test():
                if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM marriages WHERE groom_profile_id=ANY($1::bigint[]) OR bride_profile_id=ANY($1::bigint[]))",[groom_id,bride_id]):
                    return json_error("character_already_married")
                await conn.execute("CREATE TABLE IF NOT EXISTS marriage_test_log (marriage_id BIGINT, groom_profile_id BIGINT, bride_profile_id BIGINT, prev_groom_spouse TEXT, prev_bride_spouse TEXT, created_at TIMESTAMPTZ DEFAULT NOW())")
                _mid = await conn.fetchval("INSERT INTO marriages (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id) VALUES ($1,$1,$2,$3) RETURNING id", player["id"], groom_id, bride_id)
                await conn.execute("INSERT INTO marriage_test_log (marriage_id,groom_profile_id,bride_profile_id,prev_groom_spouse,prev_bride_spouse) VALUES ($1,$2,$3,$4,$5)", _mid, groom_id, bride_id, groom["spouse"], bride["spouse"])
                await conn.execute("UPDATE character_profiles SET spouse=$1,updated_at=NOW() WHERE id=$2", bride["character_name"], groom_id)
                await conn.execute("UPDATE character_profiles SET spouse=$1,updated_at=NOW() WHERE id=$2", groom["character_name"], bride_id)
                await conn.execute("INSERT INTO marriage_proposals (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id,status,responded_at) VALUES ($1,$1,$2,$3,'accepted',NOW())", player["id"], groom_id, bride_id)
                return web.json_response({"ok": True, "test": True, "status": "accepted", "marriage_id": int(_mid)})
            if not bride["owner_player_id"] or not await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM players WHERE id=$1 AND is_active=TRUE)",bride["owner_player_id"]
            ):
                return json_error("bride_unavailable")
            if str(groom["spouse"] or "") not in ("","هنوز ازدواج نکرده","نیازمند تعیین","ثبت نشده","نامشخص") or str(bride["spouse"] or "") not in ("","هنوز ازدواج نکرده","نیازمند تعیین","ثبت نشده","نامشخص"):
                return json_error("character_already_married")
            exists=await conn.fetchval("""
                SELECT EXISTS(SELECT 1 FROM marriages WHERE groom_profile_id=ANY($1::bigint[]) OR bride_profile_id=ANY($1::bigint[]))
            """,[groom_id,bride_id])
            if exists:
                return json_error("character_already_married")
            pending=await conn.fetchval("""
                SELECT EXISTS(SELECT 1 FROM marriage_proposals
                WHERE groom_profile_id=$1 AND bride_profile_id=$2 AND status='pending')
            """,groom_id,bride_id)
            if pending:
                return json_error("proposal_already_pending")
            row=await conn.fetchrow("""
                INSERT INTO marriage_proposals
                    (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id)
                VALUES ($1,$2,$3,$4) RETURNING id
            """,player["id"],bride["owner_player_id"],groom_id,bride_id)
    return web.json_response({"ok":True,"proposal_id":int(row["id"])})


async def marriage_proposal_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
        groom_id = int(data.get("groom_profile_id", 0))
        bride_id = int(data.get("bride_profile_id", 0))
    except Exception:
        return json_error("invalid_proposal")
    if groom_id <= 0 or bride_id <= 0 or groom_id == bride_id:
        return json_error("invalid_proposal")
    test = _dod_marriage_test()
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            groom = await conn.fetchrow("SELECT id,owner_player_id,character_name,gender,spouse FROM character_profiles WHERE id=$1 FOR UPDATE", groom_id)
            bride = await conn.fetchrow("SELECT id,owner_player_id,character_name,gender,spouse FROM character_profiles WHERE id=$1 FOR UPDATE", bride_id)
            if not groom or not bride:
                return json_error("character_not_found", 404)
            g_ok = str(groom["gender"] or "").lower() in ("male", "m", "مرد")
            b_ok = str(bride["gender"] or "").lower() in ("female", "f", "زن", "مؤنث", "مونث")
            if not (g_ok and b_ok):
                return json_error("male_to_female_only", 403)
            groom_free_owner = (not groom["owner_player_id"]) or (not await conn.fetchval("SELECT is_active FROM players WHERE id=$1", groom["owner_player_id"]))
            if groom["owner_player_id"] != player["id"] and not (test and groom_free_owner):
                return json_error("groom_not_owned", 403)
            b_owner = bride["owner_player_id"]
            b_active = bool(b_owner) and bool(await conn.fetchval("SELECT is_active FROM players WHERE id=$1", b_owner))
            if b_owner == player["id"] and not test:
                return json_error("cannot_propose_to_self")
            if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM marriages WHERE groom_profile_id=ANY($1::bigint[]) OR bride_profile_id=ANY($1::bigint[]))", [groom_id, bride_id]):
                return json_error("character_already_married")
            if not _dod_spouse_free(groom["spouse"]) or not _dod_spouse_free(bride["spouse"]):
                return json_error("character_already_married")
            if test and (b_owner == player["id"] or not b_active):
                await conn.execute("CREATE TABLE IF NOT EXISTS marriage_test_log (marriage_id BIGINT, groom_profile_id BIGINT, bride_profile_id BIGINT, prev_groom_spouse TEXT, prev_bride_spouse TEXT, created_at TIMESTAMPTZ DEFAULT NOW())")
                _bp = b_owner if b_active else player["id"]
                _mid = await conn.fetchval("INSERT INTO marriages (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id) VALUES ($1,$2,$3,$4) RETURNING id", player["id"], _bp, groom_id, bride_id)
                await conn.execute("INSERT INTO marriage_test_log (marriage_id,groom_profile_id,bride_profile_id,prev_groom_spouse,prev_bride_spouse) VALUES ($1,$2,$3,$4,$5)", _mid, groom_id, bride_id, groom["spouse"], bride["spouse"])
                await conn.execute("UPDATE character_profiles SET spouse=$1,updated_at=NOW() WHERE id=$2", _dod_pn(bride["character_name"]), groom_id)
                await conn.execute("UPDATE character_profiles SET spouse=$1,updated_at=NOW() WHERE id=$2", _dod_pn(groom["character_name"]), bride_id)
                await conn.execute("INSERT INTO marriage_proposals (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id,status,responded_at) VALUES ($1,$2,$3,$4,'accepted',NOW())", player["id"], _bp, groom_id, bride_id)
                return web.json_response({"ok": True, "test": True, "status": "accepted", "marriage_id": int(_mid)})
            if not b_active:
                return json_error("bride_unavailable")
            if await conn.fetchval("SELECT EXISTS(SELECT 1 FROM marriage_proposals WHERE status='pending' AND (groom_profile_id=ANY($1::bigint[]) OR bride_profile_id=ANY($1::bigint[])))", [groom_id, bride_id]):
                return json_error("proposal_already_pending")
            row = await conn.fetchrow("INSERT INTO marriage_proposals (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id) VALUES ($1,$2,$3,$4) RETURNING id", player["id"], b_owner, groom_id, bride_id)
    return web.json_response({"ok": True, "proposal_id": int(row["id"])})


async def marriage_proposal_respond_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        proposal_id = int(request.match_info["proposal_id"])
        data = await request.json()
        decision = str(data.get("decision", "")).strip()
    except Exception:
        return json_error("invalid_response")
    if decision not in ("accept", "reject"):
        return json_error("invalid_response")
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            proposal = await conn.fetchrow("SELECT * FROM marriage_proposals WHERE id=$1 FOR UPDATE", proposal_id)
            if not proposal or proposal["bride_player_id"] != player["id"] or proposal["status"] != "pending":
                return json_error("proposal_not_found_or_not_yours", 404)
            if decision == "reject":
                await conn.execute("UPDATE marriage_proposals SET status='rejected',responded_at=NOW() WHERE id=$1", proposal_id)
                return web.json_response({"ok": True, "status": "rejected"})
            groom = await conn.fetchrow("SELECT character_name,owner_player_id,spouse FROM character_profiles WHERE id=$1 FOR UPDATE", proposal["groom_profile_id"])
            bride = await conn.fetchrow("SELECT character_name,owner_player_id,spouse FROM character_profiles WHERE id=$1 FOR UPDATE", proposal["bride_profile_id"])
            if not groom or not bride:
                return json_error("character_not_found")
            if groom["owner_player_id"] != proposal["groom_player_id"] or bride["owner_player_id"] != player["id"]:
                await conn.execute("UPDATE marriage_proposals SET status='cancelled',responded_at=NOW() WHERE id=$1", proposal_id)
                return json_error("proposal_outdated")
            already = await conn.fetchval("SELECT EXISTS(SELECT 1 FROM marriages WHERE groom_profile_id=ANY($1::bigint[]) OR bride_profile_id=ANY($1::bigint[]))", [proposal["groom_profile_id"], proposal["bride_profile_id"]])
            if already or not _dod_spouse_free(groom["spouse"]) or not _dod_spouse_free(bride["spouse"]):
                return json_error("character_already_married")
            marriage = await conn.fetchrow("INSERT INTO marriages (groom_player_id,bride_player_id,groom_profile_id,bride_profile_id) VALUES ($1,$2,$3,$4) RETURNING id", proposal["groom_player_id"], proposal["bride_player_id"], proposal["groom_profile_id"], proposal["bride_profile_id"])
            gn, bn = _dod_pn(groom["character_name"]), _dod_pn(bride["character_name"])
            await conn.execute("UPDATE character_profiles SET spouse=$1,updated_at=NOW() WHERE id=$2", bn, proposal["groom_profile_id"])
            await conn.execute("UPDATE character_profiles SET spouse=$1,updated_at=NOW() WHERE id=$2", gn, proposal["bride_profile_id"])
            await _dod_sync_twins(conn, proposal["groom_profile_id"], bn)
            await _dod_sync_twins(conn, proposal["bride_profile_id"], gn)
            await conn.execute("UPDATE marriage_proposals SET status='accepted',responded_at=NOW() WHERE id=$1", proposal_id)
            await conn.execute("UPDATE marriage_proposals SET status='cancelled',responded_at=NOW() WHERE status='pending' AND id<>$1 AND (groom_profile_id=ANY($2::bigint[]) OR bride_profile_id=ANY($2::bigint[]))", proposal_id, [proposal["groom_profile_id"], proposal["bride_profile_id"]])
    try:
        import groupchats2 as _g2  # DODCHATS
        _g2.fire_marriage(gn, bn, int(proposal["groom_player_id"]), int(player["id"]))
    except Exception:
        pass
    return web.json_response({"ok": True, "status": "accepted", "marriage_id": int(marriage["id"])})


async def marriage_proposal_cancel_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        proposal_id = int(request.match_info["proposal_id"])
    except Exception:
        return json_error("invalid_response")
    async with request.app["db"].acquire() as conn:
        result = await conn.execute("UPDATE marriage_proposals SET status='cancelled',responded_at=NOW() WHERE id=$1 AND groom_player_id=$2 AND status='pending'", proposal_id, player["id"])
    if result.endswith(" 0"):
        return json_error("proposal_not_found_or_not_yours", 404)
    return web.json_response({"ok": True, "status": "cancelled"})


async def marriage_ceremony_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized",401)
    try:
        marriage_id=int(request.match_info["marriage_id"])
        data=await request.json()
        level=str(data.get("level","")).strip()
    except Exception:
        return json_error("invalid_ceremony")
    ceremony=MARRIAGE_CEREMONIES.get(level)
    if not ceremony:
        return json_error("invalid_ceremony")
    import json
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            marriage=await conn.fetchrow("""
                SELECT * FROM marriages WHERE id=$1 FOR UPDATE
            """,marriage_id)
            if not marriage or player["id"] not in (marriage["groom_player_id"],marriage["bride_player_id"]):
                return json_error("marriage_not_found_or_not_yours",404)
            if marriage["ceremony_level"]:
                return json_error("ceremony_already_chosen")
            groom_house_id=await conn.fetchval("SELECT house_id FROM players WHERE id=$1",marriage["groom_player_id"])
            bride_house_id=await conn.fetchval("SELECT house_id FROM players WHERE id=$1",marriage["bride_player_id"])
            if not groom_house_id:
                return json_error("groom_has_no_house")
            house=await conn.fetchrow("SELECT resources,game_state FROM houses WHERE id=$1 FOR UPDATE",groom_house_id)
            if not house:
                return json_error("house_not_found")
            resources=_canonical_house_resources(_json_object(house["resources"]),_json_object(house["game_state"]).get("resources"))
            special=resources.get("specialGoods") or {}
            if int(resources.get("coins",0) or 0)<ceremony["coins"] or int(resources.get("food",0) or 0)<ceremony["food"] or int(special.get("wine",0) or 0)<ceremony["wine"]:
                return json_error("insufficient_ceremony_resources")
            resources["coins"]=int(resources.get("coins",0))-ceremony["coins"]
            resources["food"]=int(resources.get("food",0))-ceremony["food"]
            special["wine"]=int(special.get("wine",0))-ceremony["wine"]
            resources["specialGoods"]=special
            house_resources={
                "wood":resources.get("wood",0),"stone":resources.get("stone",0),
                "iron":resources.get("iron",0),"coins":resources["coins"],
                "food":resources["food"],"subjects":resources.get("subjects",0),
                "warhorses":resources.get("warhorses",0),
                "fur":special.get("fur",0),"wool":special.get("wool",0),
                "wine":special["wine"],"spice":special.get("spice",0),"herbs":special.get("herbs",0),
                "salt":special.get("salt",0),"black_iron":special.get("blackIron",0),
            }
            state=_json_object(house["game_state"])
            state["resources"]=resources
            bonus_expires=await conn.fetchval(
                "SELECT (NOW()+($1::text || ' days')::interval)",str(int(ceremony["days"]))
            )
            state["publicSatisfactionBonus"]=ceremony["bonus"]
            state["publicSatisfactionBonusExpiresAt"]=bonus_expires.isoformat()
            await conn.execute("""
                UPDATE houses SET resources=$1::jsonb,game_state=$2::jsonb,game_state_updated_at=NOW()
                WHERE id=$3
            """,json.dumps(house_resources,ensure_ascii=False),json.dumps(state,ensure_ascii=False),groom_house_id)
            if bride_house_id and int(bride_house_id)!=int(groom_house_id):
                bride_state_row=await conn.fetchrow(
                    "SELECT game_state FROM houses WHERE id=$1 FOR UPDATE",bride_house_id
                )
                if bride_state_row:
                    bride_state=_json_object(bride_state_row["game_state"])
                    bride_state["publicSatisfactionBonus"]=ceremony["bonus"]
                    bride_state["publicSatisfactionBonusExpiresAt"]=bonus_expires.isoformat()
                    await conn.execute(
                        "UPDATE houses SET game_state=$1::jsonb,game_state_updated_at=NOW() WHERE id=$2",
                        json.dumps(bride_state,ensure_ascii=False),bride_house_id
                    )
            await conn.execute("""
                UPDATE marriages SET ceremony_level=$1,ceremony_at=NOW(),
                    satisfaction_bonus=$2,
                    satisfaction_expires_at=NOW()+($3::text || ' days')::interval
                WHERE id=$4
            """,level,ceremony["bonus"],str(int(ceremony["days"])),marriage_id)
    return web.json_response({"ok":True,"ceremony":ceremony,"message":"ceremony_confirmed"})


async def wedding_invite_all_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized",401)
    try:
        marriage_id=int(request.match_info["marriage_id"])
    except ValueError:
        return json_error("invalid_marriage_id")
    async with request.app["db"].acquire() as conn:
        marriage=await conn.fetchrow("SELECT * FROM marriages WHERE id=$1",marriage_id)
        if not marriage or player["id"] not in (marriage["groom_player_id"],marriage["bride_player_id"]):
            return json_error("marriage_not_found_or_not_yours",404)
        if not marriage["ceremony_level"]:
            return json_error("choose_ceremony_first")
        result=await conn.execute("""
            INSERT INTO wedding_invitations (marriage_id,invited_player_id)
            SELECT $1,id FROM players
            WHERE is_active=TRUE AND id NOT IN ($2,$3)
            ON CONFLICT (marriage_id,invited_player_id) DO NOTHING
        """,marriage_id,marriage["groom_player_id"],marriage["bride_player_id"])
    return web.json_response({"ok":True,"message":"all_players_invited","result":result})


# DODINVSEL
def _dod_inv_name(n):
    parts = [p.strip() for p in str(n or "").split("|")]
    return (parts[1] if len(parts) > 1 and parts[1] else parts[0]) or "?"


async def wedding_invite_targets_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        chars = await conn.fetch("""
            SELECT cp.id, cp.character_name, p.id AS player_id, p.house_id, h.name AS house_name
            FROM character_profiles cp
            JOIN players p ON p.id = cp.owner_player_id AND p.is_active = TRUE
            LEFT JOIN houses h ON h.id = p.house_id
            WHERE p.id <> $1
            ORDER BY h.name NULLS LAST, cp.character_name
            LIMIT 1000
        """, player["id"])
        houses = await conn.fetch("""
            SELECT h.id, h.name, COUNT(p.id) AS members
            FROM houses h JOIN players p ON p.house_id = h.id AND p.is_active = TRUE
            WHERE p.id <> $1
            GROUP BY h.id, h.name ORDER BY h.name
        """, player["id"])
    return web.json_response({
        "ok": True,
        "characters": [{"id": int(r["id"]), "name": _dod_inv_name(r["character_name"]), "player_id": int(r["player_id"]), "house_id": r["house_id"], "house_name": r["house_name"]} for r in chars],
        "houses": [{"id": int(r["id"]), "name": r["name"], "members": int(r["members"])} for r in houses],
    })


async def wedding_invite_selected_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        marriage_id = int(request.match_info["marriage_id"])
        data = await request.json()
        profile_ids = [int(x) for x in (data.get("profile_ids") or [])][:500]
        house_ids = [int(x) for x in (data.get("house_ids") or [])][:100]
    except Exception:
        return json_error("invalid_invite")
    if not profile_ids and not house_ids:
        return json_error("invalid_invite")
    async with request.app["db"].acquire() as conn:
        marriage = await conn.fetchrow("SELECT * FROM marriages WHERE id=$1", marriage_id)
        if not marriage or player["id"] not in (marriage["groom_player_id"], marriage["bride_player_id"]):
            return json_error("marriage_not_found_or_not_yours", 404)
        if not marriage["ceremony_level"]:
            return json_error("choose_ceremony_first")
        rows = await conn.fetch("""
            INSERT INTO wedding_invitations (marriage_id, invited_player_id)
            SELECT DISTINCT $1::bigint, p.id FROM players p
            WHERE p.is_active = TRUE AND p.id <> $2 AND p.id <> $3 AND (
                p.id IN (SELECT owner_player_id FROM character_profiles WHERE id = ANY($4::bigint[]) AND owner_player_id IS NOT NULL)
                OR p.house_id = ANY($5::bigint[])
            )
            ON CONFLICT (marriage_id, invited_player_id) DO NOTHING
            RETURNING id
        """, marriage_id, marriage["groom_player_id"], marriage["bride_player_id"], profile_ids, house_ids)
    return web.json_response({"ok": True, "invited": len(rows)})


async def wedding_invitation_respond_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized",401)
    try:
        invitation_id=int(request.match_info["invitation_id"])
        data=await request.json()
        response=str(data.get("response","")).strip()
    except Exception:
        return json_error("invalid_response")
    if response not in ("attending","declined"):
        return json_error("invalid_response")
    async with request.app["db"].acquire() as conn:
        result=await conn.execute("""
            UPDATE wedding_invitations SET response=$1
            WHERE id=$2 AND invited_player_id=$3
        """,response,invitation_id,player["id"])
    if result.endswith(" 0"):
        return json_error("invitation_not_found",404)
    return web.json_response({"ok":True})


async def wedding_gift_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized",401)
    if not player.get("house_id"):
        return json_error("player_has_no_house",403)
    try:
        invitation_id=int(request.match_info["invitation_id"])
        data=await request.json()
        item=str(data.get("item_name","")).strip()
        quantity=int(data.get("quantity",0))
    except Exception:
        return json_error("invalid_gift")
    if item not in (TRADE_GOODS | {"سکه"}) or quantity<1 or quantity>1000000:
        return json_error("invalid_gift")
    import json
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            invite=await conn.fetchrow("""
                SELECT wi.*,m.groom_player_id,m.bride_player_id,m.ceremony_level,
                       gp.character_name AS groom_name,bp.character_name AS bride_name
                FROM wedding_invitations wi JOIN marriages m ON m.id=wi.marriage_id
                JOIN character_profiles gp ON gp.id=m.groom_profile_id
                JOIN character_profiles bp ON bp.id=m.bride_profile_id
                WHERE wi.id=$1 AND wi.invited_player_id=$2 FOR UPDATE OF wi
            """,invitation_id,player["id"])
            if not invite:
                return json_error("invitation_not_found",404)
            if invite["response"]=="declined":
                return json_error("invitation_declined")
            if not invite["ceremony_level"]:
                return json_error("ceremony_not_selected")
            groom_house_id=await conn.fetchval("SELECT house_id FROM players WHERE id=$1",invite["groom_player_id"])
            if not groom_house_id:
                return json_error("groom_has_no_house")
            if int(player["house_id"])==int(groom_house_id):
                await conn.execute(
                    "INSERT INTO wedding_gifts (invitation_id,sender_player_id,item_name,quantity) VALUES ($1,$2,$3,$4)",
                    invitation_id,player["id"],item,quantity
                )
                return web.json_response({"ok":True,"message":"gift_recorded_within_same_house"})
            guest_house=await conn.fetchrow("SELECT resources,game_state FROM houses WHERE id=$1 FOR UPDATE",player["house_id"])
            target_house=await conn.fetchrow("SELECT resources,game_state FROM houses WHERE id=$1 FOR UPDATE",groom_house_id)
            if not guest_house or not target_house:
                return json_error("house_not_found")
            guest=_canonical_house_resources(_json_object(guest_house["resources"]),_json_object(guest_house["game_state"]).get("resources"))
            target=_canonical_house_resources(_json_object(target_house["resources"]),_json_object(target_house["game_state"]).get("resources"))
            mapping={"سکه":("coins",None),"چوب":("wood",None),"سنگ":("stone",None),"آهن":("iron",None),"غذا":("food",None),"اسب جنگی":("warhorses",None),"خز":("specialGoods","fur"),"پشم":("specialGoods","wool"),"شراب":("specialGoods","wine"),"ادویه":("specialGoods","spice"),"گیاه دارویی":("specialGoods","herbs"),"آهن سیاه":("specialGoods","blackIron"),"نمک":("specialGoods","salt")}
            key,sub=mapping[item]
            guest_bucket=guest[key] if sub else guest
            target_bucket=target[key] if sub else target
            available=int(guest_bucket.get(sub,0) if sub else guest_bucket.get(key,0) or 0)
            if available<quantity:
                return json_error("insufficient_gift_stock")
            if sub:
                guest_bucket[sub]=available-quantity
                target_bucket[sub]=int(target_bucket.get(sub,0) or 0)+quantity
            else:
                guest[key]=available-quantity
                target[key]=int(target.get(key,0) or 0)+quantity
            def storage(r):
                sp=r.get("specialGoods") or {}
                return {"wood":r.get("wood",0),"stone":r.get("stone",0),"iron":r.get("iron",0),
                    "coins":r.get("coins",0),"food":r.get("food",0),"subjects":r.get("subjects",0),
                    "warhorses":r.get("warhorses",0),"fur":sp.get("fur",0),"wool":sp.get("wool",0),
                    "wine":sp.get("wine",0),"spice":sp.get("spice",0),"herbs":sp.get("herbs",0),"salt":sp.get("salt",0),
                    "black_iron":sp.get("blackIron",0)}
            gs=_json_object(guest_house["game_state"]);ts=_json_object(target_house["game_state"])
            gs["resources"]=guest;ts["resources"]=target
            await conn.execute("UPDATE houses SET resources=$1::jsonb,game_state=$2::jsonb,game_state_updated_at=NOW() WHERE id=$3",
                json.dumps(storage(guest),ensure_ascii=False),json.dumps(gs,ensure_ascii=False),player["house_id"])
            await conn.execute("UPDATE houses SET resources=$1::jsonb,game_state=$2::jsonb,game_state_updated_at=NOW() WHERE id=$3",
                json.dumps(storage(target),ensure_ascii=False),json.dumps(ts,ensure_ascii=False),groom_house_id)
            await conn.execute("INSERT INTO wedding_gifts (invitation_id,sender_player_id,item_name,quantity) VALUES ($1,$2,$3,$4)",
                invitation_id,player["id"],item,quantity)
    return web.json_response({"ok":True,"message":"gift_sent"})




async def family_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return web.json_response({"ok": True, "house": None, "members": [], "candidates": [], "can_manage": False})
    async with request.app["db"].acquire() as conn:
        house = await conn.fetchrow("SELECT id, name, castle, sigil FROM houses WHERE id = $1", player["house_id"])
        members = await conn.fetch("""
            SELECT id, username, role FROM players
            WHERE house_id = $1 AND is_active = TRUE
            ORDER BY CASE WHEN role = 'house_leader' THEN 0 ELSE 1 END, username
        """, player["house_id"])
        candidates = await conn.fetch("""
            SELECT p.id, p.username, h.name AS house_name FROM players p
            LEFT JOIN houses h ON h.id = p.house_id
            WHERE p.is_active = TRUE AND p.house_id IS DISTINCT FROM $1
            ORDER BY p.username
        """, player["house_id"])
    can_manage = player["role"] == "house_leader" or (
        player["role"] == "admin" and player.get("is_super_admin")
    )
    return web.json_response({
        "ok": True, "house": dict(house) if house else None,
        "members": [dict(row) for row in members],
        "candidates": [dict(row) for row in candidates] if can_manage else [],
        "can_manage": can_manage, "current_player_id": player["id"],
    })


async def _fam_tables(conn):  # DODV74
    await conn.execute("""CREATE TABLE IF NOT EXISTS house_member_perms (
        player_id BIGINT PRIMARY KEY, can_use_resources BOOLEAN NOT NULL DEFAULT TRUE, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")


async def family_overview_handler(request):  # DODV74
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return web.json_response({"ok": True, "house": None, "members": [], "knights": [], "candidates": [], "can_manage": False})
    hid = player["house_id"]
    async with request.app["db"].acquire() as conn:
        await _fam_tables(conn)
        house = await conn.fetchrow("SELECT id, name, castle, sigil FROM houses WHERE id=$1", hid)
        members = await conn.fetch(
            "SELECT id, username, role FROM players WHERE house_id=$1 AND is_active=TRUE "
            "ORDER BY CASE WHEN role='house_leader' THEN 0 ELSE 1 END, username", hid)
        ids = [int(m["id"]) for m in members]
        chars = await conn.fetch("SELECT owner_player_id, character_name FROM character_profiles WHERE owner_player_id = ANY($1::bigint[]) ORDER BY id", ids)
        perms = await conn.fetch("SELECT player_id, can_use_resources FROM house_member_perms WHERE player_id = ANY($1::bigint[])", ids)
        knights = []
        try:
            knights = await conn.fetch(
                """SELECT c.knight_player_id, c.ends_at, COALESCE(cp.character_name, pl.username) AS name
                   FROM knight_contracts c JOIN players pl ON pl.id = c.knight_player_id
                   LEFT JOIN character_profiles cp ON cp.owner_player_id = c.knight_player_id
                   WHERE c.house_id=$1 AND c.status='active' AND c.ends_at > NOW() ORDER BY c.ends_at""", hid)
        except Exception:
            knights = []
        can_manage = player["role"] == "house_leader" or (player["role"] == "admin" and player.get("is_super_admin"))
        candidates = []
        if can_manage:
            candidates = await conn.fetch(
                "SELECT p.id, p.username, h.name AS house_name FROM players p LEFT JOIN houses h ON h.id=p.house_id "
                "WHERE p.is_active=TRUE AND p.house_id IS DISTINCT FROM $1 ORDER BY p.username", hid)
    cm, pm = {}, {int(p["player_id"]): bool(p["can_use_resources"]) for p in perms}
    for c in chars:
        cm.setdefault(int(c["owner_player_id"]), []).append(c["character_name"])
    return web.json_response({
        "ok": True, "house": dict(house) if house else None, "can_manage": bool(can_manage),
        "current_player_id": player["id"],
        "members": [{"id": int(m["id"]), "username": m["username"], "role": m["role"],
                     "characters": cm.get(int(m["id"]), []), "can_use": pm.get(int(m["id"]), True)} for m in members],
        "knights": [{"id": int(k["knight_player_id"]), "name": k["name"], "ends_at": k["ends_at"].isoformat()} for k in knights],
        "candidates": [dict(c) for c in candidates],
    })


async def family_permission_handler(request):  # DODV74
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    can_manage = player["role"] == "house_leader" or (player["role"] == "admin" and player.get("is_super_admin"))
    if not can_manage or not player.get("house_id"):
        return json_error("forbidden", 403)
    try:
        data = await request.json()
        pid = int(data.get("player_id"))
        allow = bool(data.get("can_use"))
    except Exception:
        return json_error("invalid_request")
    async with request.app["db"].acquire() as conn:
        await _fam_tables(conn)
        t = await conn.fetchrow("SELECT id, role, house_id FROM players WHERE id=$1", pid)
        if not t or t["house_id"] != player["house_id"]:
            return json_error("player_not_found", 404)
        if t["role"] in ("house_leader", "treasurer"):
            return json_error("protected_role", 403)
        await conn.execute(
            "INSERT INTO house_member_perms (player_id, can_use_resources, updated_at) VALUES ($1,$2,NOW()) "
            "ON CONFLICT (player_id) DO UPDATE SET can_use_resources=EXCLUDED.can_use_resources, updated_at=NOW()", pid, allow)
    return web.json_response({"ok": True, "player_id": pid, "can_use": allow})


async def _resource_denied(request, player):  # DODV74
    if player.get("role") in ("house_leader", "treasurer", "admin") or player.get("is_super_admin"):
        return False
    try:
        async with request.app["db"].acquire() as c:
            v = await c.fetchval("SELECT can_use_resources FROM house_member_perms WHERE player_id=$1", player["id"])
        return v is False
    except Exception:
        return False


async def family_add_member_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    can_manage = player["role"] == "house_leader" or (
        player["role"] == "admin" and player.get("is_super_admin")
    )
    if not can_manage or not player.get("house_id"):
        return json_error("forbidden", 403)
    try:
        target_id = int(request.match_info["player_id"])
    except (ValueError, TypeError):
        return json_error("invalid_player_id")
    async with request.app["db"].acquire() as conn:
        target = await conn.fetchrow("SELECT id, is_active, is_super_admin FROM players WHERE id = $1", target_id)
        if not target or not target["is_active"]:
            return json_error("player_not_found", 404)
        if target["is_super_admin"]:
            return json_error("protected_account", 403)
        await conn.execute("UPDATE players SET house_id = $1 WHERE id = $2", player["house_id"], target_id)
    return web.json_response({"ok": True, "message": "member_assigned"})


async def family_remove_member_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    can_manage = player["role"] == "house_leader" or (
        player["role"] == "admin" and player.get("is_super_admin")
    )
    if not can_manage or not player.get("house_id"):
        return json_error("forbidden", 403)
    try:
        target_id = int(request.match_info["player_id"])
    except (ValueError, TypeError):
        return json_error("invalid_player_id")
    if target_id == int(player["id"]):
        return json_error("cannot_remove_self", 400)
    async with request.app["db"].acquire() as conn:
        result = await conn.execute("""
            UPDATE players SET house_id = NULL
            WHERE id = $1 AND house_id = $2 AND is_super_admin = FALSE
        """, target_id, player["house_id"])
    if result.endswith(" 0"):
        return json_error("member_not_found", 404)
    return web.json_response({"ok": True, "message": "member_removed"})


async def admin_update_player_telegram_id_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        player_id = int(request.match_info["player_id"])
        data = await request.json()
        raw_id = str(data.get("telegram_id", "")).strip()
    except (ValueError, TypeError):
        return json_error("invalid_request")
    if not raw_id.isdigit():
        return json_error("invalid_telegram_id")
    telegram_id = int(raw_id)
    if telegram_id <= 0 or telegram_id > 9223372036854775807:
        return json_error("invalid_telegram_id")
    try:
        async with request.app["db"].acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(739201847)")
                target = await conn.fetchrow(
                    "SELECT id, is_super_admin FROM players WHERE id = $1 FOR UPDATE",
                    player_id,
                )
                if not target:
                    return json_error("player_not_found", 404)
                if target["is_super_admin"] and player_id != int(admin["id"]):
                    return json_error("protected_account", 403)
                updated = await conn.fetchrow(
                    "UPDATE players SET telegram_id = $1 WHERE id = $2 RETURNING id, username, telegram_id",
                    telegram_id, player_id,
                )
        return web.json_response({"ok": True, "player": dict(updated)})
    except asyncpg.UniqueViolationError:
        return json_error("telegram_id_exists", 409)


async def admin_set_player_active_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        player_id = int(request.match_info["player_id"])
        data = await request.json()
        active = data.get("is_active")
        if not isinstance(active, bool):
            return json_error("invalid_active_status")
    except (ValueError, TypeError):
        return json_error("invalid_request")
    if player_id == int(admin["id"]) and not active:
        return json_error("cannot_ban_self", 400)
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            target = await conn.fetchrow(
                "SELECT id, is_super_admin FROM players WHERE id = $1 FOR UPDATE",
                player_id,
            )
            if not target:
                return json_error("player_not_found", 404)
            if target["is_super_admin"]:
                return json_error("protected_account", 403)
            await conn.execute(
                "UPDATE players SET is_active = $1 WHERE id = $2",
                active, player_id,
            )
            if not active:
                await conn.execute(
                    "UPDATE player_sessions SET revoked_at = NOW() WHERE player_id = $1 AND revoked_at IS NULL",
                    player_id,
                )
    return web.json_response({"ok": True, "is_active": active})


async def admin_update_player_role_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        target_id = int(request.match_info["player_id"])
        data = await request.json()
    except (ValueError, TypeError):
        return json_error("invalid_request")
    role = str(data.get("role", "")).strip()
    if role not in ("player", "house_leader", "treasurer", "admin"):
        return json_error("invalid_role")
    async with request.app["db"].acquire() as conn:
        target = await conn.fetchrow("SELECT id, is_super_admin FROM players WHERE id = $1", target_id)
        if not target:
            return json_error("player_not_found", 404)
        if target["is_super_admin"] and role != "admin":
            return json_error("protected_account", 403)
        if role == "admin" and not target["is_super_admin"]:
            return json_error("admin_role_restricted", 403)
        updated = await conn.fetchrow(
            "UPDATE players SET role = $1 WHERE id = $2 RETURNING id, username, role",
            role, target_id,
        )
    return web.json_response({"ok": True, "player": dict(updated)})


async def me_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    install_id = request.headers.get("X-Game-Install-ID", "").strip()[:80] or None
    token = get_bearer_token(request)
    if token:
        ip_address = (
            request.headers.get("X-Real-IP")
            or request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            or request.remote
        )
        ip_address = str(ip_address)[:64] if ip_address else None
        user_agent = request.headers.get("User-Agent", "")[:1000] or None
        async with request.app["db"].acquire() as conn:
            await conn.execute(
                """
                UPDATE player_sessions
                SET install_id = COALESCE($1, install_id),
                    ip_address = COALESCE($2, ip_address),
                    user_agent = COALESCE($3, user_agent)
                WHERE session_token_hash = $4 AND revoked_at IS NULL
                """,
                install_id, ip_address, user_agent, hash_session_token(token),
            )
    return web.json_response({"ok": True, "player": player})



async def military_requests_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        profiles = await conn.fetch("""
            SELECT cp.id, cp.character_name, cp.title, cp.location, cp.house, cp.warfare,
                   cp.owner_player_id, COALESCE(p.house_id, h.id) AS owner_house_id
            FROM character_profiles cp
            LEFT JOIN players p ON p.id = cp.owner_player_id
            LEFT JOIN houses h ON h.name = cp.house
            WHERE cp.owner_player_id IS NOT NULL OR h.id IS NOT NULL
            ORDER BY cp.character_name
        """)
        requests = await conn.fetch("""
            SELECT m.*, s.username AS sender_name, p.username AS recipient_name,
                   br.winner AS battle_winner, br.attacker_losses, br.defender_losses, br.result_note
            FROM military_campaigns m JOIN players s ON s.id=m.sender_player_id
            LEFT JOIN players p ON p.id=m.commander_player_id
            LEFT JOIN military_campaign_results br ON br.campaign_id=m.id
            WHERE (m.sender_player_id=$1 OR m.commander_player_id=$1) AND m.created_at >= COALESCE((SELECT jr.decided_at FROM join_requests jr WHERE jr.player_id=$1 AND jr.status='approved'),'-infinity'::timestamptz)
            ORDER BY m.created_at DESC LIMIT 100
        """, player["id"])
    request_items = []
    for item in requests:
        value = dict(item)
        for field in ("created_at", "responded_at"):
            if value.get(field):
                value[field] = value[field].isoformat()
        request_items.append(value)
    return web.json_response({"ok":True,"profiles":[dict(x) for x in profiles],
        "requests":request_items,"player_id":player["id"],"username":player["username"],"house_id":player.get("house_id")})


async def military_campaign_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as _pc:
        _clock = await read_game_clock(_pc)
    if _clock and not _clock.get("campaigns_allowed", True):
        return json_error("peace_period_no_campaigns", 403)
    try:
        data=await request.json()
        count=int(data.get("count",0)); kind=str(data.get("commander_type","self"))
        mission=str(data.get("mission","attack")); target=str(data.get("target") or "").strip() or None
        target_by_commander=bool(data.get("target_by_commander",False))
        profile_id=int(data["profile_id"]) if data.get("profile_id") not in (None,"") else None
    except (ValueError,TypeError):
        return json_error("invalid_campaign")
    if count<1 or count>100000000 or kind not in {"self","member","hero","external"}:
        return json_error("invalid_campaign")
    if mission not in {"attack","travel","aid","defend","scout"}:
        return json_error("invalid_mission")
    if target_by_commander: target=None
    if target and len(target)>150: return json_error("invalid_target")
    commander_id=player["id"]; commander_name=player["username"]
    if kind!="self":
        if not profile_id: return json_error("commander_required")
        async with request.app["db"].acquire() as conn:
            profile=await conn.fetchrow("""
                SELECT cp.id,cp.character_name,cp.owner_player_id,cp.warfare,
                       COALESCE(p.house_id,h.id) AS owner_house_id
                FROM character_profiles cp
                LEFT JOIN players p ON p.id=cp.owner_player_id
                LEFT JOIN houses h ON h.name=cp.house
                WHERE cp.id=$1
            """,profile_id)
        if not profile: return json_error("commander_not_found",404)
        if kind == "external" and not profile["owner_player_id"]:
            return json_error("foreign_commander_must_be_player_owned",400)
        if kind in {"member","hero"} and profile["owner_house_id"]!=player.get("house_id"):
            return json_error("commander_not_in_house",403)
        if kind == "external" and profile["owner_house_id"] == player.get("house_id"):
            return json_error("external_commander_must_be_from_another_house",400)
        if kind=="hero" and int(profile["warfare"] or 0)<70: return json_error("commander_not_qualified")
        commander_id=profile["owner_player_id"] or player["id"]; commander_name=profile["character_name"]
    status="pending_commander" if kind=="external" else ("awaiting_destination" if not target else "dispatched")
    _mp42 = None; _comp42 = None  # DODV42
    try:
        import march as _mr42
        _comp42 = _mr42.clean_comp(data, count)
    except ValueError as _e42:
        return web.json_response({"ok": False, "error": str(_e42), "message": _mr42.ERR_FA.get(str(_e42), "")}, status=400)
    except Exception:
        logging.exception("march comp"); _mr42 = None
    _via42 = data.get("waypoints") if isinstance(data, dict) else None  # DODV55
    _via42 = [str(_x).strip()[:150] for _x in _via42][:25] if isinstance(_via42, list) else None
    if _mr42 and target:
        try:
            async with request.app["db"].acquire() as _c42:
                _mp42 = await _mr42.make_plan(_c42, __import__("sys").modules[__name__], player["id"], player.get("house_id"), target, _comp42, _via42)
        except ValueError as _e42:
            if str(_e42).startswith("via_"):
                return web.json_response({"ok": False, "error": str(_e42), "message": _mr42.ERR_FA.get(str(_e42), "")}, status=400)
            if str(_e42) == "twins_bridge_closed":
                return web.json_response({"ok": False, "error": "twins_bridge_closed", "message": _mr42.ERR_FA["twins_bridge_closed"]}, status=409)
            _mp42 = None
        except Exception:
            logging.exception("march plan"); _mp42 = None
        if _mp42 and not data.get("confirmed"):
            _mp42["ok"] = False; _mp42["error"] = "confirmation_required"
            return web.json_response(_mp42, status=409)
    async with request.app["db"].acquire() as conn:
        row=await conn.fetchrow("""
            INSERT INTO military_campaigns
            (sender_player_id,sender_house_id,commander_player_id,commander_profile_id,commander_name,
             commander_type,target,target_by_commander,mission,troop_count,status)
            VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            RETURNING id,status,target,mission,troop_count,commander_name
        """,player["id"],player.get("house_id"),commander_id,profile_id,commander_name,kind,
             target,target_by_commander,mission,count,status)
    try:  # DODV42
        if _mr42:
            async with request.app["db"].acquire() as _c42:
                await _mr42.ensure(_c42)
                await _c42.execute("UPDATE military_campaigns SET composition=$2::jsonb, via=$3::jsonb WHERE id=$1", row["id"], json.dumps(_comp42), json.dumps(_via42 or []))
                if row["status"] == "dispatched":
                    await _mr42.stamp(_c42, __import__("sys").modules[__name__], row["id"])
    except Exception:
        logging.exception("march stamp")
    try:
        import newsdesk as _nd  # DODNEWS
        if row["status"]=="dispatched": _nd.fire_campaign(row["id"], "declared")
    except Exception:
        pass
    return web.json_response({"ok":True,"campaign":dict(row)})


async def military_campaign_respond_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"): return json_error("unauthorized",401)
    try:
        campaign_id=int(request.match_info["campaign_id"]); decision=str((await request.json()).get("decision",""))
    except (ValueError,TypeError): return json_error("invalid_response")
    if decision not in {"accept","reject"}: return json_error("invalid_response")
    async with request.app["db"].acquire() as conn:
        row=await conn.fetchrow("""
            UPDATE military_campaigns SET status=CASE WHEN $1='accept'
              THEN CASE WHEN target_by_commander OR target IS NULL THEN 'awaiting_destination' ELSE 'dispatched' END
              ELSE 'rejected' END,responded_at=NOW()
            WHERE id=$2 AND commander_player_id=$3 AND status='pending_commander'
            RETURNING id,status,target,mission,troop_count
        """,decision,campaign_id,player["id"])
    if not row: return json_error("request_not_found_or_already_answered",404)
    if row["status"]=="dispatched":
        try:  # DODV42
            import march as _mr42
            async with request.app["db"].acquire() as _c42:
                await _mr42.stamp(_c42, __import__("sys").modules[__name__], row["id"])
        except Exception:
            logging.exception("march stamp")
    try:
        import newsdesk as _nd  # DODNEWS
        if row["status"]=="dispatched": _nd.fire_campaign(row["id"], "declared")
    except Exception:
        pass
    return web.json_response({"ok":True,"campaign":dict(row)})


async def military_campaign_destination_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"): return json_error("unauthorized",401)
    try:
        campaign_id=int(request.match_info["campaign_id"]); target=str((await request.json()).get("target","")).strip()
    except (ValueError,TypeError): return json_error("invalid_target")
    if not target or len(target)>150: return json_error("invalid_target")
    async with request.app["db"].acquire() as conn:
        row=await conn.fetchrow("""
            UPDATE military_campaigns SET target=$1,status='dispatched'
            WHERE id=$2 AND commander_player_id=$3 AND status='awaiting_destination'
            RETURNING id,status,target,mission,troop_count
        """,target,campaign_id,player["id"])
    if not row: return json_error("campaign_not_waiting_for_destination",404)
    try:  # DODV42
        import march as _mr42
        async with request.app["db"].acquire() as _c42:
            await _mr42.stamp(_c42, __import__("sys").modules[__name__], row["id"])
    except Exception:
        logging.exception("march stamp")
    try:
        import newsdesk as _nd  # DODNEWS
        if True: _nd.fire_campaign(row["id"], "declared")
    except Exception:
        pass
    return web.json_response({"ok":True,"campaign":dict(row)})


# --- army snapshot + battle power calculator (patch_power) ---
_ARMY_SNAP_READY = False
_STAT_W = {"sword": (6, 7, 5), "spear": (5, 5, 6), "axe": (8, 4, 4), "mace": (7, 3, 6),
           "daggers": (4, 9, 3), "bow": (5, 6, 2), "crossbow": (8, 3, 2)}
_STAT_S = {"none": (0, 0, 0), "short": (0, 0, 2), "long": (0, -2, 4), "short_e": (0, 0, 3), "long_e": (0, -2, 5)}
_STAT_H = {"none": (0, 0, 0), "horse_reg": (1, 3, 1), "horse_storm": (2, 4, 2)}


def _troop_stats(w, s, h):
    w = str(w or "")
    e = w.endswith("_e")
    ww = list(_STAT_W.get(w[:-2] if e else w, (0, 0, 0)))
    if e:
        ww[0] += 2
        ww[2] += 1
    ss = _STAT_S.get(str(s or "none"), (0, 0, 0))
    hh = _STAT_H.get(str(h or "none"), (0, 0, 0))
    return [max(0, ww[i] + ss[i] + hh[i]) for i in range(3)]


def _clean_int(v, hi=100000000):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return 0
    return max(0, min(hi, n))


def _clean_str(v, n=40):
    return str(v or "")[:n]


def _clean_army_snapshot(data):
    troops = []
    raw = data.get("troops")
    for t in (raw[:100] if isinstance(raw, list) else []):
        if isinstance(t, dict):
            troops.append({"category": _clean_str(t.get("category"), 12), "weaponId": _clean_str(t.get("weaponId")),
                           "shieldId": _clean_str(t.get("shieldId") or "none"), "horseId": _clean_str(t.get("horseId") or "none"),
                           "label": _clean_str(t.get("label"), 80), "count": _clean_int(t.get("count"))})

    def cdict(v):
        out = {}
        if isinstance(v, dict):
            for k, x in list(v.items())[:40]:
                out[_clean_str(k, 30)] = _clean_int(x)
        return out
    queue = []
    rq = data.get("trainQueue")
    for x in (rq[:3] if isinstance(rq, list) else []):
        if isinstance(x, dict):
            try:
                ends = float(x.get("ends") or 0)
            except (TypeError, ValueError):
                ends = 0.0
            queue.append({"cat": _clean_str(x.get("cat"), 12), "w": _clean_str(x.get("w")), "s": _clean_str(x.get("s") or "none"),
                          "h": _clean_str(x.get("h") or "none"), "q": _clean_int(x.get("q")), "ends": ends,
                          "label": _clean_str(x.get("label"), 80)})
    return {"troops": troops, "army": _clean_int(data.get("army")), "fleet": cdict(data.get("fleet")),
            "siegeEquipment": cdict(data.get("siegeEquipment")), "trainQueue": queue}


async def _ensure_army_snapshot_table(conn):
    global _ARMY_SNAP_READY
    if _ARMY_SNAP_READY:
        return
    await conn.execute("""CREATE TABLE IF NOT EXISTS house_army_snapshots (
        house_id BIGINT PRIMARY KEY, snapshot JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
    _ARMY_SNAP_READY = True


async def my_army_snapshot_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    if (request.content_length or 0) > 65536:
        return json_error("payload_too_large", 413)
    try:
        data = await request.json()
        if not isinstance(data, dict):
            return json_error("invalid_request")
    except (ValueError, TypeError):
        return json_error("invalid_request")
    import json
    snap = _clean_army_snapshot(data)
    async with request.app["db"].acquire() as conn:
        await _ensure_army_snapshot_table(conn)
        await conn.execute(
            "INSERT INTO house_army_snapshots (house_id, snapshot, updated_at) VALUES ($1,$2::jsonb,NOW()) "
            "ON CONFLICT (house_id) DO UPDATE SET snapshot=EXCLUDED.snapshot, updated_at=NOW()",
            player["house_id"], json.dumps(snap, ensure_ascii=False))
    return web.json_response({"ok": True})


def _fa_num(x, nd=0):
    s = f"{x:,.{nd}f}" if nd else f"{int(round(x)):,}"
    return s.translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))


def _army_profile(snap, now_ms):
    groups = {}

    def add(w, s, h, n):
        if n > 0:
            groups[(str(w or ""), str(s or "none"), str(h or "none"))] = groups.get((str(w or ""), str(s or "none"), str(h or "none")), 0) + n
    for t in (snap or {}).get("troops") or []:
        add(t.get("weaponId"), t.get("shieldId"), t.get("horseId"), int(t.get("count") or 0))
    for j in (snap or {}).get("trainQueue") or []:
        try:
            done = float(j.get("ends") or 0) <= now_ms
        except (TypeError, ValueError):
            done = False
        if done:
            add(j.get("w"), j.get("s"), j.get("h"), int(j.get("q") or 0))
    total = sum(groups.values())
    if total <= 0:
        return {"total": 0, "power": 0.0, "endurance": 0.0}
    ps = es = 0.0
    for (w, s, h), n in groups.items():
        st = _troop_stats(w, s, h)
        ps += st[0] * n
        es += st[2] * n
    return {"total": total, "power": ps / total, "endurance": es / total}


def _bclamp(v, lo=-0.5, hi=1.0):
    return max(lo, min(hi, float(v or 0)))


def _battle_report(a_name, d_name, a_prof, d_prof, a_buffs, d_buffs, a_count, d_count, a_age, d_age):
    lines = []
    warn = []
    an = a_count if a_count is not None else a_prof["total"]
    dn = d_count if d_count is not None else d_prof["total"]
    atk = _bclamp((a_buffs or {}).get("army_attack"))
    dfn = _bclamp((d_buffs or {}).get("army_defense"))
    wall = _bclamp((d_buffs or {}).get("wall_strength"))
    ra = an * (a_prof["power"] + a_prof["endurance"]) / 2 * (1 + atk)
    rd = dn * (d_prof["power"] + d_prof["endurance"]) / 2 * (1 + dfn) * (1 + wall)
    lines.append("⚔️ مهاجم: %s — %s نفر" % (a_name, _fa_num(an)))
    lines.append("میانگین قدرت %s · استقامت %s · باف حمله %s٪" % (_fa_num(a_prof["power"], 1), _fa_num(a_prof["endurance"], 1), _fa_num(atk * 100)))
    if a_prof.get("merc"):
        lines.append("شامل %s مزدور اجاره‌ای" % _fa_num(a_prof["merc"]))
    lines.append("امتیاز نبرد: %s" % _fa_num(ra))
    lines.append("")
    lines.append("🛡 مدافع: %s — %s نفر" % (d_name, _fa_num(dn)))
    lines.append("میانگین قدرت %s · استقامت %s · باف دفاع %s٪ · دیوار %s٪" % (_fa_num(d_prof["power"], 1), _fa_num(d_prof["endurance"], 1), _fa_num(dfn * 100), _fa_num(wall * 100)))
    if d_prof.get("merc"):
        lines.append("شامل %s مزدور اجاره‌ای" % _fa_num(d_prof["merc"]))
    lines.append("امتیاز نبرد: %s" % _fa_num(rd))
    if a_prof["total"] <= 0:
        warn.append("اطلاعات ارتش مهاجم (%s) ثبت نشده؛ بازیکن باید بازی را باز کند." % a_name)
    if d_prof["total"] <= 0:
        warn.append("اطلاعات ارتش مدافع (%s) ثبت نشده؛ بازیکن باید بازی را باز کند." % d_name)
    for nm_, age in ((a_name, a_age), (d_name, d_age)):
        if age is not None and age > 60:
            warn.append("آخرین بروزرسانی ارتش %s حدود %s دقیقه پیش بوده است." % (nm_, _fa_num(age)))
    suggestion = None
    if ra > 0 and rd > 0:
        r = ra / rd
        k = max(r, 1 / r)
        if r >= 1.15:
            winner = "attacker"
        elif r <= 1 / 1.15:
            winner = "defender"
        else:
            winner = "draw"
        kk = min(k, 10.0)
        wf = max(0.03, min(0.35, 0.25 / kk))
        lf = max(0.2, min(1.0, 0.35 * kk ** 0.5))
        if winner == "attacker":
            af, df = wf, lf
        elif winner == "defender":
            af, df = lf, wf
        else:
            af = df = 0.25
        al, dl = int(round(an * af)), int(round(dn * df))
        label = {"attacker": "پیروزی مهاجم", "defender": "پیروزی مدافع", "draw": "تساوی"}[winner]
        lines.append("")
        lines.append("نسبت امتیاز مهاجم به مدافع: %s" % _fa_num(r, 2))
        lines.append("پیشنهاد: %s" % label)
        lines.append("تلفات پیشنهادی: مهاجم %s · مدافع %s" % (_fa_num(al), _fa_num(dl)))
        suggestion = {"winner": winner, "attacker_losses": al, "defender_losses": dl, "ratio": round(r, 3)}
    else:
        lines.append("")
        lines.append("برای پیشنهاد نتیجه، اطلاعات ارتش هر دو طرف لازم است.")
    for w_ in warn:
        lines.append("⚠️ " + w_)
    lines.append("")
    lines.append("این عدد فقط راهنماست؛ نتیجهٔ نهایی را ادمین ثبت می‌کند.")
    return {"report": "\n".join(lines), "suggestion": suggestion}


async def admin_battle_power_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        ah = int(request.query.get("attacker_house"))
        dh = int(request.query.get("defender_house"))
        ac = request.query.get("attacker_count")
        dc = request.query.get("defender_count")
        ac = max(0, int(ac)) if ac not in (None, "") else None
        dc = max(0, int(dc)) if dc not in (None, "") else None
    except (TypeError, ValueError):
        return json_error("invalid_request")
    import time
    from datetime import datetime, timezone
    now_ms = time.time() * 1000
    async with request.app["db"].acquire() as conn:
        await _ensure_army_snapshot_table(conn)
        rows = await conn.fetch("SELECT house_id, snapshot, updated_at FROM house_army_snapshots WHERE house_id = ANY($1::bigint[])", [ah, dh])
        names = {int(r["id"]): r["name"] for r in await conn.fetch("SELECT id, name FROM houses WHERE id = ANY($1::bigint[])", [ah, dh])}
        ab = await _house_hero_buffs(conn, ah)
        db_ = await _house_hero_buffs(conn, dh)
        mercs_ = await _active_mercs(conn, [ah, dh])
    snaps = {int(r["house_id"]): (_json_object(r["snapshot"]), r["updated_at"]) for r in rows}

    def prof(hid):
        s, at = snaps.get(hid, ({}, None))
        age = None
        if at is not None:
            age = int(max(0, (datetime.now(timezone.utc) - at).total_seconds()) // 60)
        return _merge_merc_profile(_army_profile(s, now_ms), mercs_.get(hid)), age
    ap, aage = prof(ah)
    dp, dage = prof(dh)
    out = _battle_report(names.get(ah, "مهاجم"), names.get(dh, "مدافع"), ap, dp, ab, db_, ac, dc, aage, dage)
    return web.json_response({"ok": True, **out})


async def admin_military_campaigns_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("""
            SELECT m.id, m.sender_player_id, m.sender_house_id, m.commander_player_id,
                   m.commander_name, m.target, m.mission, m.troop_count, m.status,
                   m.created_at, s.username AS sender_name, sh.name AS sender_house_name,
                   r.winner, r.attacker_losses, r.defender_losses, r.result_note,
                   r.declared_at, a.username AS declared_by_name
            FROM military_campaigns m
            JOIN players s ON s.id=m.sender_player_id
            LEFT JOIN houses sh ON sh.id=m.sender_house_id
            LEFT JOIN military_campaign_results r ON r.campaign_id=m.id
            LEFT JOIN players a ON a.id=r.declared_by
            ORDER BY m.created_at DESC
            LIMIT 100
        """)
    campaigns = []
    for row in rows:
        item = dict(row)
        for field in ("created_at", "declared_at"):
            if item.get(field):
                item[field] = item[field].isoformat()
        campaigns.append(item)
    return web.json_response({"ok": True, "campaigns": campaigns})


async def admin_military_campaign_result_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        campaign_id = int(request.match_info["campaign_id"])
        data = await request.json()
        winner = str(data.get("winner", "")).strip()
        attacker_losses = int(data.get("attacker_losses", 0))
        defender_losses = int(data.get("defender_losses", 0))
        note = str(data.get("note", "") or "").strip()
    except (ValueError, TypeError):
        return json_error("invalid_battle_result")
    if winner not in {"attacker", "defender", "draw"}:
        return json_error("invalid_winner")
    if attacker_losses < 0 or defender_losses < 0 or attacker_losses > 100000000 or defender_losses > 100000000:
        return json_error("invalid_casualties")
    if len(note) > 1000:
        return json_error("result_note_too_long")
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            campaign = await conn.fetchrow("""
                SELECT id, troop_count, status
                FROM military_campaigns
                WHERE id=$1
                FOR UPDATE
            """, campaign_id)
            if not campaign:
                return json_error("campaign_not_found", 404)
            if campaign["status"] not in {"dispatched", "completed"}:
                return json_error("campaign_not_resolved", 409)
            if attacker_losses > int(campaign["troop_count"]):
                return json_error("attacker_losses_exceed_troops", 400)
            await conn.execute("""
                INSERT INTO military_campaign_results
                    (campaign_id, winner, attacker_losses, defender_losses, result_note, declared_by, declared_at)
                VALUES ($1,$2,$3,$4,$5,$6,NOW())
                ON CONFLICT (campaign_id) DO UPDATE SET
                    winner=EXCLUDED.winner,
                    attacker_losses=EXCLUDED.attacker_losses,
                    defender_losses=EXCLUDED.defender_losses,
                    result_note=EXCLUDED.result_note,
                    declared_by=EXCLUDED.declared_by,
                    declared_at=NOW()
            """, campaign_id, winner, attacker_losses, defender_losses, note, admin["id"])
            await conn.execute("""
                UPDATE military_campaigns
                SET status='completed', responded_at=COALESCE(responded_at,NOW())
                WHERE id=$1
            """, campaign_id)
    try:
        import newsdesk as _nd  # DODNEWS
        _nd.fire_campaign(campaign_id, "result")
    except Exception:
        pass
    return web.json_response({
        "ok": True, "campaign_id": campaign_id, "status": "completed",
        "winner": winner, "attacker_losses": attacker_losses,
        "defender_losses": defender_losses
    })


async def logout_handler(request):
    token = get_bearer_token(request)
    if token:
        async with request.app["db"].acquire() as conn:
            await conn.execute(
                """
                UPDATE player_sessions
                SET revoked_at = NOW()
                WHERE session_token_hash = $1 AND revoked_at IS NULL
                """,
                hash_session_token(token),
            )
    return web.json_response({"ok": True})


async def admin_player_panel_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        player_id = int(request.match_info["player_id"])
    except (ValueError, TypeError):
        return json_error("invalid_player_id")

    async with request.app["db"].acquire() as conn:
        player = await conn.fetchrow("""
            SELECT id, username, telegram_id, role, house_id, castle_name,
                   is_active, is_super_admin, created_at
            FROM players WHERE id = $1
        """, player_id)
        if not player:
            return json_error("player_not_found", 404)

        house = None
        if player["house_id"]:
            house_row = await conn.fetchrow("""
                SELECT id, name, castle, resources, game_state, game_state_updated_at
                FROM houses WHERE id = $1
            """, player["house_id"])
            if house_row:
                house = dict(house_row)
                for key in ("resources", "game_state"):
                    value = house.get(key)
                    if isinstance(value, str):
                        try:
                            house[key] = json.loads(value)
                        except (TypeError, ValueError):
                            house[key] = {}
                if house.get("game_state_updated_at"):
                    house["game_state_updated_at"] = house["game_state_updated_at"].isoformat()

        profiles = await conn.fetch("""
            SELECT id, character_name, biography, age, health, title, location,
                   spouse, gender, children, dragon, house, owner_player_id,
                   warfare, strength, skill, intelligence, strategy, command,
                   charisma, diplomacy, management, faith
            FROM character_profiles
            WHERE owner_player_id = $1
            ORDER BY character_name
        """, player_id)

    player_data = dict(player)
    if player_data.get("created_at"):
        player_data["created_at"] = player_data["created_at"].isoformat()
    return web.json_response({
        "ok": True,
        "player": player_data,
        "house": house,
        "profiles": [dict(row) for row in profiles],
        "read_only": True,
    }, dumps=lambda value: json.dumps(value, ensure_ascii=False, default=str))


async def admin_players_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error

    try:
        page = max(1, int(request.query.get("page", "1")))
        per_page = min(50, max(1, int(request.query.get("limit", "20"))))
    except ValueError:
        return json_error("invalid_pagination")

    search = request.query.get("search", "").strip()
    offset = (page - 1) * per_page

    async with request.app["db"].acquire() as conn:
        if search:
            pattern = f"%{search}%"
            total = await conn.fetchval(
                """
                SELECT COUNT(*) FROM players
                WHERE username ILIKE $1
                   OR telegram_id::text ILIKE $1
                   OR id::text ILIKE $1
                """,
                pattern,
            )
            rows = await conn.fetch(
                """
                SELECT p.id, p.username, p.telegram_id, p.role, p.house_id, p.castle_name,
                       h.name AS house_name, p.is_active, p.is_super_admin,
                       ls.ip_address AS last_ip_address, ls.user_agent AS last_user_agent,
                       ls.install_id AS last_install_id,
                       ls.created_at AS last_login_at,
                       COALESCE(ls.last_seen_at, ls.created_at) AS last_activity_at,
                       (COALESCE(ls.last_seen_at, ls.created_at) > NOW() - INTERVAL '5 minutes') AS is_online,
                       COALESCE((SELECT COUNT(DISTINCT s2.player_id)
                                 FROM player_sessions s2
                                 WHERE s2.ip_address = ls.ip_address
                                   AND s2.created_at > NOW() - INTERVAL '30 days'), 0) AS ip_account_count,
                       COALESCE((SELECT COUNT(DISTINCT s3.player_id)
                                 FROM player_sessions s3
                                 WHERE s3.install_id = ls.install_id
                                   AND s3.install_id IS NOT NULL), 0) AS install_account_count,
                       COALESCE((SELECT json_agg(json_build_object('id', linked.id, 'username', linked.username) ORDER BY linked.username)
                                 FROM (
                                   SELECT DISTINCT p2.id, p2.username
                                   FROM player_sessions s3
                                   JOIN players p2 ON p2.id = s3.player_id
                                   WHERE s3.install_id = ls.install_id
                                     AND ls.install_id IS NOT NULL
                                 ) linked), '[]'::json) AS install_accounts
                FROM players p
                LEFT JOIN houses h ON h.id = p.house_id
                LEFT JOIN LATERAL (
                    SELECT ip_address, user_agent, install_id, created_at, last_seen_at
                    FROM player_sessions s
                    WHERE s.player_id = p.id
                    ORDER BY COALESCE(s.last_seen_at, s.created_at) DESC
                    LIMIT 1
                ) ls ON TRUE
                WHERE p.username ILIKE $1
                   OR p.telegram_id::text ILIKE $1
                   OR p.id::text ILIKE $1
                ORDER BY p.id DESC
                LIMIT $2 OFFSET $3
                """,
                pattern, per_page, offset,
            )
        else:
            total = await conn.fetchval("SELECT COUNT(*) FROM players")
            rows = await conn.fetch(
                """
                SELECT p.id, p.username, p.telegram_id, p.role, p.house_id,
                       h.name AS house_name, p.is_active, p.is_super_admin,
                       ls.ip_address AS last_ip_address, ls.user_agent AS last_user_agent,
                       ls.install_id AS last_install_id,
                       ls.created_at AS last_login_at,
                       COALESCE(ls.last_seen_at, ls.created_at) AS last_activity_at,
                       (COALESCE(ls.last_seen_at, ls.created_at) > NOW() - INTERVAL '5 minutes') AS is_online,
                       COALESCE((SELECT COUNT(DISTINCT s2.player_id)
                                 FROM player_sessions s2
                                 WHERE s2.ip_address = ls.ip_address
                                   AND s2.created_at > NOW() - INTERVAL '30 days'), 0) AS ip_account_count,
                       COALESCE((SELECT COUNT(DISTINCT s3.player_id)
                                 FROM player_sessions s3
                                 WHERE s3.install_id = ls.install_id
                                   AND s3.install_id IS NOT NULL), 0) AS install_account_count,
                       COALESCE((SELECT json_agg(json_build_object('id', linked.id, 'username', linked.username) ORDER BY linked.username)
                                 FROM (
                                   SELECT DISTINCT p2.id, p2.username
                                   FROM player_sessions s3
                                   JOIN players p2 ON p2.id = s3.player_id
                                   WHERE s3.install_id = ls.install_id
                                     AND ls.install_id IS NOT NULL
                                 ) linked), '[]'::json) AS install_accounts
                FROM players p
                LEFT JOIN houses h ON h.id = p.house_id
                LEFT JOIN LATERAL (
                    SELECT ip_address, user_agent, install_id, created_at, last_seen_at
                    FROM player_sessions s
                    WHERE s.player_id = p.id
                    ORDER BY COALESCE(s.last_seen_at, s.created_at) DESC
                    LIMIT 1
                ) ls ON TRUE
                ORDER BY p.id DESC
                LIMIT $1 OFFSET $2
                """,
                per_page, offset,
            )

    pages = max(1, (total + per_page - 1) // per_page)
    players = []
    for row in rows:
        item = dict(row)
        for field in ("last_login_at", "last_activity_at"):
            if item.get(field) is not None:
                item[field] = item[field].isoformat()
        players.append(item)
    return web.json_response({
        "ok": True,
        "players": players,
        "total": total,
        "page": page,
        "pages": pages,
        "per_page": per_page,
    })


async def admin_device_groups_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("""
            WITH account_sessions AS (
                SELECT install_id, player_id,
                       COUNT(*) AS session_count,
                       MIN(created_at) AS first_login_at,
                       MAX(created_at) AS last_login_at
                FROM player_sessions
                WHERE install_id IS NOT NULL AND install_id <> ''
                GROUP BY install_id, player_id
            )
            SELECT a.install_id,
                   COUNT(*) AS account_count,
                   SUM(a.session_count) AS session_count,
                   MIN(a.first_login_at) AS first_seen_at,
                   MAX(a.last_login_at) AS last_seen_at,
                   json_agg(json_build_object(
                       'id', p.id,
                       'username', p.username,
                       'telegram_id', p.telegram_id,
                       'last_login_at', a.last_login_at,
                       'session_count', a.session_count
                   ) ORDER BY p.username) AS accounts
            FROM account_sessions a
            JOIN players p ON p.id = a.player_id
            GROUP BY a.install_id
            HAVING COUNT(*) > 1
            ORDER BY MAX(a.last_login_at) DESC
        """)
    groups = []
    for row in rows:
        item = dict(row)
        item["session_count"] = int(item["session_count"] or 0)
        item["device_key"] = str(item.pop("install_id"))[-8:]
        for field in ("first_seen_at", "last_seen_at"):
            if item.get(field) is not None:
                item[field] = item[field].isoformat()
        accounts = item.get("accounts") or []
        if isinstance(accounts, str):
            try:
                accounts = json.loads(accounts)
            except (TypeError, ValueError):
                accounts = []
        if not isinstance(accounts, list):
            accounts = []
        for account in accounts:
            if not isinstance(account, dict):
                continue
            last_login_at = account.get("last_login_at")
            if hasattr(last_login_at, "isoformat"):
                account["last_login_at"] = last_login_at.isoformat()
        item["accounts"] = [account for account in accounts if isinstance(account, dict)]
        groups.append(item)
    return web.json_response({"ok": True, "groups": groups, "device_count": len(groups),
                              "account_count": len({a["id"] for g in groups for a in g["accounts"]})})


async def admin_login_requests_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("""
            SELECT r.telegram_id, r.telegram_username, r.first_name, r.last_name,
                   r.first_seen_at, r.last_seen_at, r.attempt_count
            FROM telegram_login_requests r
            LEFT JOIN players p ON p.telegram_id = r.telegram_id
            WHERE p.id IS NULL
            ORDER BY r.last_seen_at DESC
            LIMIT 100
        """)
    requests = []
    for row in rows:
        item = dict(row)
        for field in ("first_seen_at", "last_seen_at"):
            if item.get(field) is not None:
                item[field] = item[field].isoformat()
        requests.append(item)
    return web.json_response({"ok": True, "requests": requests})


async def admin_assign_login_request_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        telegram_id = int(request.match_info["telegram_id"])
        data = await request.json()
        player_id = int(data.get("player_id", 0))
    except (ValueError, TypeError):
        return json_error("invalid_request")
    if telegram_id <= 0 or player_id <= 0:
        return json_error("invalid_request")
    try:
        async with request.app["db"].acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(739201847)")
                pending = await conn.fetchrow(
                    "SELECT telegram_id FROM telegram_login_requests WHERE telegram_id = $1 FOR UPDATE",
                    telegram_id,
                )
                if not pending:
                    return json_error("login_request_not_found", 404)
                target = await conn.fetchrow(
                    "SELECT id, username, is_active, is_super_admin FROM players WHERE id = $1 FOR UPDATE",
                    player_id,
                )
                if not target:
                    return json_error("player_not_found", 404)
                if not target["is_active"]:
                    return json_error("account_disabled", 403)
                if target["is_super_admin"] and player_id != int(admin["id"]):
                    return json_error("protected_account", 403)
                await conn.execute(
                    "UPDATE players SET telegram_id = $1 WHERE id = $2",
                    telegram_id, player_id,
                )
                await conn.execute(
                    "UPDATE player_sessions SET revoked_at = NOW() WHERE player_id = $1 AND revoked_at IS NULL",
                    player_id,
                )
                await conn.execute(
                    "DELETE FROM telegram_login_requests WHERE telegram_id = $1",
                    telegram_id,
                )
        return web.json_response({"ok": True, "message": "telegram_id_linked"})
    except asyncpg.UniqueViolationError:
        return json_error("telegram_id_exists", 409)


# DODADMINECON
_DOD_ECON_BASE = ("coins", "food", "wood", "stone", "iron", "subjects", "warhorses")
_DOD_ECON_SPECIAL = {
    "fur": "fur", "wool": "wool", "wine": "wine", "spice": "spice", "herbs": "herbs",
    "salt": "salt", "black_iron": "blackIron", "silk": "silk", "glass": "glass",
    "leather": "leather", "steel": "steel", "ivory": "ivory", "oil": "oil", "dye": "dye",
}
_DOD_ECON_STORED_SPECIAL = ("fur", "wool", "wine", "spice", "herbs", "salt", "black_iron")
_DOD_ECON_KEYS = _DOD_ECON_BASE + tuple(_DOD_ECON_SPECIAL)
_DOD_ECON_MAX = 9000000000000


def _dod_econ_read(state, stored):
    res = _canonical_house_resources(stored, state.get("resources"))
    sp = res.get("specialGoods") or {}
    out = {}
    for k in _DOD_ECON_BASE:
        try:
            out[k] = int(res.get(k, 0) or 0)
        except (TypeError, ValueError):
            out[k] = 0
    for k, t in _DOD_ECON_SPECIAL.items():
        try:
            out[k] = int(sp.get(t, 0) or 0)
        except (TypeError, ValueError):
            out[k] = 0
    return out


def _dod_econ_write(state, stored, values):
    res = _canonical_house_resources(stored, state.get("resources"))
    sp = res.setdefault("specialGoods", {})
    for k, v in values.items():
        v = max(0, min(int(v), _DOD_ECON_MAX))
        if k in _DOD_ECON_BASE:
            res[k] = v
            stored[k] = v
        elif k in _DOD_ECON_SPECIAL:
            sp[_DOD_ECON_SPECIAL[k]] = v
            if k in _DOD_ECON_STORED_SPECIAL:
                stored[k] = v
    state["resources"] = res
    return state, stored


def _dod_apply_admin_bonus(state, bonus, elapsed):
    bonus = _json_object(bonus)
    if not bonus or not elapsed:
        return state
    res = state.setdefault("resources", {})
    sp = res.setdefault("specialGoods", {})
    for k, v in bonus.items():
        try:
            amt = int(v) * int(elapsed)
        except (TypeError, ValueError):
            continue
        if not amt:
            continue
        if k in _DOD_ECON_BASE:
            res[k] = max(0, int(res.get(k, 0) or 0) + amt)
        elif k in _DOD_ECON_SPECIAL:
            t = _DOD_ECON_SPECIAL[k]
            sp[t] = max(0, int(sp.get(t, 0) or 0) + amt)
    return state


def _dod_int0(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


# DODHOUSES3
async def _dod_house_econ_payload(conn, row, state=None, stored=None, bonus=None, with_auto=True):
    import copy
    state = _json_object(row["game_state"]) if state is None else state
    stored = _json_object(row["resources"]) if stored is None else stored
    bonus = _json_object(row["annual_income"]) if bonus is None else bonus
    flat = _dod_econ_read(state, stored)
    auto = {k: 0 for k in _DOD_ECON_KEYS} if with_auto else None
    try:
        if not with_auto:
            raise StopIteration
        st = copy.deepcopy(state)
        st["resources"] = _canonical_house_resources(stored, st.get("resources"))
        before = _dod_econ_read(st, stored)
        buffs = await _house_hero_buffs(conn, row["id"])
        st = _apply_house_annual_income_raw(
            st, 1, _house_special_region(row["name"]), _house_is_warden(row["name"]), buffs=buffs)
        after = _dod_econ_read(st, {})
        auto = {k: int(after.get(k, 0)) - int(before.get(k, 0)) for k in _DOD_ECON_KEYS}
    except Exception:
        pass
    return {
        "id": row["id"], "name": row["name"], "castle": row["castle"],
        "resources": flat,
        "annual_income": {k: _dod_int0(bonus.get(k)) for k in _DOD_ECON_KEYS},
        "auto_income": auto,
    }


async def admin_houses_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch(
            "SELECT id, name, castle, game_state, resources, annual_income FROM houses ORDER BY name")
        # DODADMINFIX
        houses = []
        for r in rows:
            try:
                houses.append(await _dod_house_econ_payload(conn, r, with_auto=False))
            except Exception:
                import logging
                logging.exception("ADMIN_HOUSES_PAYLOAD house=%s", r["id"])
                zero = {k: 0 for k in _DOD_ECON_KEYS}
                houses.append({"id": r["id"], "name": r["name"], "castle": r["castle"],
                               "resources": dict(zero), "annual_income": dict(zero),
                               "auto_income": dict(zero), "broken": True})
    return web.json_response({"ok": True, "houses": houses})


def _dod_clean_econ_map(source, signed):
    if source is None:
        return {}
    if not isinstance(source, dict):
        raise ValueError("invalid_economy_data")
    out = {}
    for key, raw in source.items():
        if key not in _DOD_ECON_KEYS or isinstance(raw, bool):
            raise ValueError("invalid_resource_category")
        amount = int(raw)
        if abs(amount) > _DOD_ECON_MAX or (amount < 0 and not signed):
            raise ValueError("invalid_resource_amount")
        out[key] = amount
    return out


async def admin_update_house_economy_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    import json
    try:
        house_id = int(request.match_info["house_id"])
        data = await request.json()
        if not isinstance(data, dict):
            return json_error("invalid_economy_data")
        set_vals = _dod_clean_econ_map(data.get("resources"), False)
        delta_vals = _dod_clean_econ_map(data.get("delta"), True)
        income_vals = _dod_clean_econ_map(data.get("annual_income"), False)
        note = str(data.get("note") or "")[:200]
    except (ValueError, TypeError):
        return json_error("invalid_economy_data")
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            await conn.execute("""CREATE TABLE IF NOT EXISTS admin_economy_log (
                id BIGSERIAL PRIMARY KEY, house_id BIGINT NOT NULL, admin_id BIGINT,
                before JSONB, after JSONB, bonus_before JSONB, bonus_after JSONB,
                note TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
            row = await conn.fetchrow(
                "SELECT id, name, castle, game_state, resources, annual_income FROM houses WHERE id=$1 FOR UPDATE",
                house_id)
            if not row:
                return json_error("house_not_found", 404)
            state = _json_object(row["game_state"])
            stored = _json_object(row["resources"])
            bonus = _json_object(row["annual_income"])
            before = _dod_econ_read(state, stored)
            new = dict(before)
            for k, v in set_vals.items():
                new[k] = v
            for k, v in delta_vals.items():
                new[k] = max(0, min(new[k] + v, _DOD_ECON_MAX))
            changed = {k: new[k] for k in _DOD_ECON_KEYS if new[k] != before[k]}
            if changed:
                state, stored = _dod_econ_write(state, stored, changed)
            bonus_before = dict(bonus)
            bonus.update(income_vals)
            await conn.execute(
                """UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, annual_income=$3::jsonb,
                       treasury=COALESCE($4::bigint, treasury), food=COALESCE($5::bigint, food),
                       game_state_updated_at=NOW()
                   WHERE id=$6""",
                json.dumps(state, ensure_ascii=False), json.dumps(stored, ensure_ascii=False),
                json.dumps(bonus, ensure_ascii=False),
                new["coins"], new["food"], house_id)
            if changed or income_vals:
                await conn.execute(
                    """INSERT INTO admin_economy_log (house_id, admin_id, before, after, bonus_before, bonus_after, note)
                       VALUES ($1,$2,$3::jsonb,$4::jsonb,$5::jsonb,$6::jsonb,$7)""",
                    house_id, admin.get("id"),
                    json.dumps({k: before[k] for k in changed}, ensure_ascii=False),
                    json.dumps(changed, ensure_ascii=False),
                    json.dumps({k: bonus_before.get(k, 0) for k in income_vals}, ensure_ascii=False),
                    json.dumps(income_vals, ensure_ascii=False), note)
            payload = await _dod_house_econ_payload(conn, row, state, stored, bonus)
    return web.json_response({"ok": True, "house": payload})


async def admin_house_economy_get_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        house_id = int(request.match_info["house_id"])
    except (ValueError, TypeError):
        return json_error("invalid_economy_data")
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow(
            "SELECT id, name, castle, game_state, resources, annual_income FROM houses WHERE id=$1", house_id)
        if not row:
            return json_error("house_not_found", 404)
        payload = await _dod_house_econ_payload(conn, row)
    return web.json_response({"ok": True, "house": payload})


async def admin_house_economy_log_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        house_id = int(request.match_info["house_id"])
    except (ValueError, TypeError):
        return json_error("invalid_economy_data")
    import json
    async with request.app["db"].acquire() as conn:
        await conn.execute("""CREATE TABLE IF NOT EXISTS admin_economy_log (
            id BIGSERIAL PRIMARY KEY, house_id BIGINT NOT NULL, admin_id BIGINT,
            before JSONB, after JSONB, bonus_before JSONB, bonus_after JSONB,
            note TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
        rows = await conn.fetch(
            """SELECT before, after, bonus_before, bonus_after, note, created_at
               FROM admin_economy_log WHERE house_id=$1 ORDER BY id DESC LIMIT 20""", house_id)
    items = []
    for r in rows:
        items.append({
            "before": _json_object(r["before"]), "after": _json_object(r["after"]),
            "bonus_before": _json_object(r["bonus_before"]), "bonus_after": _json_object(r["bonus_after"]),
            "note": r["note"] or "", "at": r["created_at"].isoformat(),
        })
    return web.json_response({"ok": True, "log": items})


async def admin_assign_castle_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        player_id = int(request.match_info["player_id"])
        data = await request.json()
        raw_castle = data.get("castle_name")
        castle_name = str(raw_castle).strip() if raw_castle not in (None, "") else None
    except (ValueError, TypeError):
        return json_error("invalid_castle_assignment")
    if castle_name is not None and len(castle_name) > 150:
        return json_error("invalid_castle_name")
    async with request.app["db"].acquire() as conn:
        if castle_name is not None:
            exists = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM houses WHERE castle = $1)",
                castle_name,
            )
            if not exists:
                return json_error("castle_not_found", 404)
        row = await conn.fetchrow(
            "UPDATE players SET castle_name = $1 WHERE id = $2 RETURNING id, username, castle_name",
            castle_name, player_id,
        )
    if not row:
        return json_error("player_not_found", 404)
    return web.json_response({"ok": True, "player": dict(row)})


async def admin_assign_house_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        player_id = int(request.match_info["player_id"])
        data = await request.json()
        raw_house_id = data.get("house_id")
        house_id = int(raw_house_id) if raw_house_id not in (None, "") else None
    except (ValueError, TypeError):
        return json_error("invalid_house_assignment")

    async with request.app["db"].acquire() as conn:
        if house_id is not None:
            exists = await conn.fetchval(
                "SELECT EXISTS(SELECT 1 FROM houses WHERE id = $1)",
                house_id,
            )
            if not exists:
                return json_error("house_not_found", 404)
        row = await conn.fetchrow(
            """
            UPDATE players p
            SET house_id = $1,
                castle_name = (SELECT castle FROM houses WHERE id = $1)
            WHERE p.id = $2
            RETURNING p.id, p.username, p.house_id, p.castle_name
            """,
            house_id, player_id,
        )
    if not row:
        return json_error("player_not_found", 404)
    return web.json_response({"ok": True, "player": dict(row)})


async def admin_add_player_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error

    try:
        data = await request.json()
    except Exception:
        return json_error("invalid_json")

    raw_id = str(data.get("telegram_id", "")).strip()
    try:
        profile_id = int(data.get("profile_id", 0))
    except (TypeError, ValueError):
        return json_error("invalid_profile_id")

    if not raw_id.isdigit():
        return json_error("invalid_telegram_id")
    telegram_id = int(raw_id)
    if telegram_id <= 0 or telegram_id > 9223372036854775807:
        return json_error("invalid_telegram_id")
    if profile_id <= 0:
        return json_error("invalid_profile_id")

    try:
        async with request.app["db"].acquire() as conn:
            async with conn.transaction():
                # Serialize registrations and lock the selected character to prevent double assignment.
                await conn.execute("SELECT pg_advisory_xact_lock(739201847)")
                profile = await conn.fetchrow(
                    "SELECT id, character_name, owner_player_id FROM character_profiles WHERE id = $1 FOR UPDATE",
                    profile_id,
                )
                if not profile:
                    return json_error("profile_not_found", 404)
                if profile["owner_player_id"] is not None:
                    return json_error("profile_already_assigned", 409)
                existing = await conn.fetchval(
                    "SELECT EXISTS(SELECT 1 FROM players WHERE telegram_id = $1)",
                    telegram_id,
                )
                if existing:
                    return json_error("telegram_id_exists", 409)

                player = await conn.fetchrow(
                    """
                    INSERT INTO players
                        (username, password_hash, telegram_id, role, house_id,
                         is_active, created_at, is_super_admin)
                    VALUES ($1, '', $2, 'player', NULL, TRUE, NOW(), FALSE)
                    RETURNING id, username, telegram_id, role, house_id,
                              is_active, is_super_admin
                    """,
                    profile["character_name"], telegram_id,
                )
                await conn.execute(
                    "UPDATE character_profiles SET owner_player_id = $1, updated_at = NOW() WHERE id = $2",
                    player["id"], profile_id,
                )
        return web.json_response({"ok": True, "player": dict(player), "profile_id": profile_id}, status=201)
    except asyncpg.UniqueViolationError:
        return json_error("telegram_id_exists", 409)



# ===== JOIN: self-service house/character requests =====
async def _ensure_join_tables(conn):
    await conn.execute("""CREATE TABLE IF NOT EXISTS join_requests (
        id BIGSERIAL PRIMARY KEY,
        player_id BIGINT NOT NULL UNIQUE REFERENCES players(id) ON DELETE CASCADE,
        character_id BIGINT NOT NULL,
        status VARCHAR(12) NOT NULL DEFAULT 'pending',
        note TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        decided_at TIMESTAMPTZ)""")


async def _auto_register_player(conn, telegram_id, tu):
    import re as _re
    base = _re.sub(r"\s+", "_", str(tu.get("username") or tu.get("first_name") or "").strip())[:40] or ("tg_%d" % telegram_id)
    for name in (base, "%s_%d" % (base[:30], telegram_id % 100000), "tg_%d" % telegram_id):
        exists = await conn.fetchval("SELECT 1 FROM players WHERE telegram_id=$1", telegram_id)
        if exists:
            break
        pid = await conn.fetchval(
            "INSERT INTO players (username, password_hash, telegram_id, role, house_id, is_active, created_at, is_super_admin) "
            "VALUES ($1, '', $2, 'player', NULL, TRUE, NOW(), FALSE) ON CONFLICT DO NOTHING RETURNING id",
            name, telegram_id)
        if pid:
            break
    return await conn.fetchrow(
        """SELECT p.id, p.username, p.telegram_id, p.role, p.house_id,
                  COALESCE(NULLIF(p.castle_name, ''), h.castle) AS castle_name,
                  h.name AS house_name, p.is_active, p.is_super_admin
           FROM players p LEFT JOIN houses h ON h.id = p.house_id WHERE p.telegram_id = $1""", telegram_id)


# DODV25
import re as _re25
_T25 = ('lord', 'lady', 'ser', 'king', 'queen', 'prince', 'princess', 'maester', 'septon', 'septa', 'maegor', 'the')
def _key25(name):
    n = str(name or '')
    e = n.split('|')[-1].strip() if '|' in n else n.strip()
    if not _re25.search(r'[A-Za-z]', e) or _re25.search(r'[\u0600-\u06FF]', e): return None
    w = [x for x in _re25.sub(r'[^a-z ]', ' ', e.lower()).split() if x]
    while len(w) > 1 and w[0] in _T25: w = w[1:]
    return ' '.join(w) or None
def _dedupe25(rows):
    groups, order = {}, []
    for r in rows:
        k = _key25(r['character_name']) or ('id%s' % r['id'])
        if k not in groups: groups[k] = []; order.append(k)
        groups[k].append(r)
    out = []
    for k in order:
        g = groups[k]
        if any(x['owner_player_id'] is not None for x in g): continue
        def sc(x):
            nm = str(x['character_name'] or '')
            return ((4 if 'هنوز توسط مدیر بازی ثبت نشده' not in str(x['biography'] or '') else 0)
                    + (2 if _re25.search(r'[\u0600-\u06FF]', nm) else 0) + (1 if '|' in nm else 0) + (2 if x['exact'] else 0))
        best = max(g, key=sc)
        item = dict(best)
        if not _re25.search(r'[\u0600-\u06FF]', str(item['character_name'] or '')):
            fa = [x for x in g if _re25.search(r'[\u0600-\u06FF]', str(x['character_name'] or ''))]
            if fa: item['character_name'] = fa[0]['character_name']
        out.append(item)
    return out

async def join_options_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if player.get("house_id"):
        return json_error("already_in_house", 409)
    async with request.app["db"].acquire() as conn:
        await _ensure_join_tables(conn)
        rows = await conn.fetch(
            """SELECT DISTINCT ON (cp.id) cp.id, cp.character_name, cp.title, cp.gender, cp.age, cp.biography, cp.owner_player_id,
                      (h.name = cp.house) AS exact, h.id AS house_id, h.name AS house_name, h.castle,
                      (SELECT COUNT(*) FROM join_requests jr WHERE jr.character_id = cp.id AND jr.status = 'pending') AS pending
               FROM character_profiles cp JOIN houses h ON (h.name = cp.house OR h.castle = cp.house)
               ORDER BY cp.id, (h.name = cp.house) DESC, h.id""")
        rows = sorted(_dedupe25(rows), key=lambda x: (x["house_id"], x["id"]))  # DODV25
        krows = await conn.fetch(
            """SELECT cp.id, cp.character_name, cp.title, cp.gender, cp.age, cp.biography, cp.owner_player_id, TRUE AS exact, 0 AS house_id,
                      (SELECT COUNT(*) FROM join_requests jr WHERE jr.character_id = cp.id AND jr.status = 'pending') AS pending
               FROM character_profiles cp WHERE cp.house = 'شوالیه‌ها' ORDER BY cp.id""")
        krows = _dedupe25(krows)  # DODV26
        mine = await conn.fetchrow(
            """SELECT jr.id, jr.character_id, jr.status, jr.note, cp.character_name, cp.house
               FROM join_requests jr LEFT JOIN character_profiles cp ON cp.id = jr.character_id WHERE jr.player_id = $1""",
            player["id"])
    houses = {}
    for r in rows:
        h = houses.setdefault(int(r["house_id"]), {"id": int(r["house_id"]), "name": r["house_name"], "castle": r["castle"], "characters": []})
        h["characters"].append({"id": int(r["id"]), "name": r["character_name"], "title": r["title"] or "", "gender": r["gender"],
                                "age": r["age"] or "", "pending": int(r["pending"]),
                                "bio": ("" if "هنوز توسط مدیر بازی ثبت نشده" in str(r["biography"] or "") else " ".join(str(r["biography"] or "").split())[:700])})
    out_mine = None
    if mine:
        out_mine = {"status": mine["status"], "note": mine["note"], "character_id": int(mine["character_id"]),
                    "character_name": mine["character_name"], "house": mine["house"]}
    knights = [{"id": int(k["id"]), "name": k["character_name"], "title": k["title"] or "", "gender": k["gender"], "pending": int(k["pending"])} for k in krows]
    return web.json_response({"ok": True, "username": player["username"], "houses": list(houses.values()), "knights": knights, "mine": out_mine})


async def join_request_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if player.get("house_id"):
        return json_error("already_in_house", 409)
    try:
        data = await request.json()
        cid = int(data.get("character_id", 0))
    except Exception:
        return json_error("invalid_request")
    if cid <= 0:
        return json_error("invalid_request")
    async with request.app["db"].acquire() as conn:
        await _ensure_join_tables(conn)
        cp = await conn.fetchrow(
            "SELECT cp.id, cp.owner_player_id FROM character_profiles cp LEFT JOIN houses h ON h.name = cp.house WHERE cp.id = $1 AND (h.id IS NOT NULL OR cp.house = 'شوالیه‌ها')", cid)
        if not cp:
            return json_error("character_not_found", 404)
        if cp["owner_player_id"] is not None:
            return json_error("character_taken", 409)
        await conn.execute(
            """INSERT INTO join_requests (player_id, character_id, status, note, created_at, decided_at)
               VALUES ($1, $2, 'pending', NULL, NOW(), NULL)
               ON CONFLICT (player_id) DO UPDATE SET character_id = EXCLUDED.character_id, status = 'pending',
                   note = NULL, created_at = NOW(), decided_at = NULL""",
            player["id"], cid)
        # DODJOINNOTIFY
        globals()["_DOD_POOL"] = request.app["db"]
        try:
            _cn = await conn.fetchrow("SELECT character_name, house FROM character_profiles WHERE id = $1", cid)
            _tg = player.get("telegram_id")
            if _tg and _cn:
                await bot.send_message(
                    int(_tg),
                    "⏳ درخواست تو ثبت شد\n\nکرکتر: %s\nخاندان: %s\n\nمنتظر تأیید ادمین باش. تا قبل از تأیید می‌توانی درخواستت را لغو کنی." % (_cn["character_name"], _cn["house"] or ""),
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(text="❌ لغو درخواست", callback_data="joincancel:%d" % cid)]]))
        except Exception as _e:
            print("join notify failed:", _e)
    return web.json_response({"ok": True})


# DODHOUSELEAVE
async def house_leave_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            await conn.execute("UPDATE players SET username = 'player_' || id WHERE id = $1 AND NOT COALESCE(is_super_admin, FALSE) AND username IN (SELECT character_name FROM character_profiles WHERE owner_player_id = $1)", player["id"])
            await conn.execute("UPDATE character_profiles SET owner_player_id = NULL, updated_at = NOW() WHERE owner_player_id = $1", player["id"])
            await conn.execute("UPDATE players SET house_id = NULL, castle_name = '' WHERE id = $1", player["id"])
            await conn.execute("DELETE FROM join_requests WHERE player_id = $1", player["id"])
    return web.json_response({"ok": True})


# DODJOINTEXT
_DOD_HOUSE_LINES = {
    "آرین": "کوه‌ها و ابرها پشتیبان توست؛ ایری هرگز به دست دشمن نیفتاده و نشان ماه و شاهین، هر که را به دره بنگرد از غرور سرنگون می‌کند.",
    "آلیرین": "دورن در خون توست؛ خورشیدی که می‌سوزاند و نیزه‌ای که نمی‌شکند.",
    "آمبر": "آمبرها در برابر هیچ‌کس سر خم نکرده‌اند و زنجیر نمی‌شناسند؛ شمال به غرور تو نگاه می‌کند.",
    "استارک": "زمستان می‌آید. نام گرگ‌ها بر تو سنگین است و شمال هیچ‌گاه فراموش نمی‌کند.",
    "بارثیون": "طوفان تو را زاده است؛ استورم‌زند هرگز سقوط نکرده و تو وارث آن غرور خشمگینی.",
    "برکن": "اسب سرخ و کینه‌های کهن؛ استون‌هج بر سنگ ایستاده و سنگ هرگز فراموش نمی‌کند.",
    "بلکتاید": "با دریا پیمان بسته‌ای؛ نامت را در باد و موج خواهند خواند.",
    "بلکوود": "کلاغ‌ها بر درخت سفید می‌نشینند و رودها را می‌پایند؛ بلک‌وودها هرگز شمشیر را زمین نگذاشته‌اند.",
    "تارباک": "تارباک‌هال از قدیمی‌ترین سنگ‌های غرب است؛ نامی که حتی شیرها به آن احترام می‌گذارند.",
    "تارلی": "نیزه‌داران هورن‌هیل وفاداری را با شمشیر ثابت می‌کنند؛ تو هم چنین خواهی کرد.",
    "تارگرین": "خون اژدها در رگ‌هایت می‌جوشد؛ آتش و خون شعار توست و تقدیر تو.",
    "تالی": "رودخانه‌ها نام تو را می‌خوانند؛ ریوران بر سه‌شاخه ایستاده و تو نگهبان آنی.",
    "تایرل": "گل‌های رز می‌شکفند و بر ریچ سایه می‌افکنند؛ ثروت، زیبایی و خارهایی که هیچ‌کس نمی‌بیند.",
    "دارکلین": "داسکندیل بر دروازه‌ی پادشاهی نگهبانی می‌دهد؛ نامی که بارها آزموده شده است.",
    "داستین": "باروتون در سرمای شمال ایستاده؛ داستین‌ها نمی‌شکنند، فقط می‌ایستند.",
    "دانداریون": "رعد و طوفان در خون توست؛ ستاره‌ی بنفش را بی‌پروا بر دوش می‌کشی.",
    "دروم": "جزایر آهنین پیر و بی‌رحم‌اند؛ آنچه مرده است هرگز نمی‌میرد.",
    "دین": "ستاره‌ی صبح بر فراز دورن می‌درخشد؛ شمشیر باستانی خاندانت را با افتخار حمل کن.",
    "ردواین": "تاکستان‌های آربور و ناوگانی بی‌پایان؛ شرابی که شاهان نوشیدند و دریایی که ثروت می‌آورد.",
    "رویس": "برنز باستانی و رون‌ها؛ ران‌استون هر طوفانی را دیده و هنوز ایستاده است.",
    "سیلتیگار": "جزیره‌ی پنجه و خرچنگ‌هایش؛ از قدیمی‌ترین یاران تارگرین‌ها و در حافظه‌ی دریا جاودان.",
    "سلتیگار": "جزیره‌ی پنجه و خرچنگ‌هایش؛ از قدیمی‌ترین یاران تارگرین‌ها و در حافظه‌ی دریا جاودان.",
    "سوان": "قوها بر آب می‌رانند؛ سوان‌ها در مرز طوفان صبور و استوارند.",
    "فاولر": "اسکای‌ریچ بلند و بی‌رقیب است؛ روباهی که هر دام را پیش از افتادن می‌بیند.",
    "فری": "پل‌ها در دست توست؛ هر که بخواهد عبور کند باید با تو سخن بگوید.",
    "فل": "هلال ماه بر کاج‌های غرب؛ سکوت و سرسختی در خون فل‌هاست.",
    "لفورد": "گلدن‌توس زیر خورشید و طلا؛ ثروت و هوشیاری میراث توست.",
    "لنیستر": "یک لنیستر همیشه بدهی‌اش را می‌پردازد؛ شیر طلایی کسترلی‌راک، ثروت و غرور یک سرزمین.",
    "مارتل": "نه خم شده، نه شکسته، نه گسسته؛ خورشید و نیزه‌ی دورن بر سینه‌ی توست.",
    "مارکبراند": "اشمارک در مرز آماده‌ی هر یورش است؛ درخت شعله‌ور خاندانت هیچ‌گاه خاموش نمی‌شود.",
    "ماربراند": "اشمارک در مرز آماده‌ی هر یورش است؛ درخت شعله‌ور خاندانت هیچ‌گاه خاموش نمی‌شود.",
    "مالیستر": "عقاب بنفش سی‌گارد بر دریای غرب فرمان می‌راند؛ مرزبانی که هیچ‌گاه نمی‌خوابد.",
    "مورمونت": "خرس بر جزیره‌ی دورافتاده می‌ایستد؛ سخت‌ترین مردان شمال به پیمان تو وفادارند.",
    "هارلاو": "ده برج بر دریا؛ داس هارلاوها بر هر چه نرم است می‌برد.",
    "هانتر": "تیرها و کمان لانگ‌بو؛ در کوهستان هر نشانه‌ای شکار توست.",
    "هایتاور": "برج با شعله‌ی سبز بر بلندی اولدتاون؛ دانش، ایمان و قدرت در یک نام.",
    "ولاریون": "مار دریایی بر هر موجی سوار است؛ ثروت دریا و نیروی ناوگان در دست توست.",
    "وینوود": "بلوط آهنین دره از باد نمی‌ترسد و ریشه‌هایش در زمین سخت است.",
    "کارستارک": "خورشید سفید بر شمال؛ شاخه‌ای از گرگ‌ها که سخت‌تر از خود گرگ می‌ایستد.",
    "کارون": "نایت‌سانگ و آواز بلبل‌ها؛ نگهبان مرز دورن و طوفان.",
    "کراکهال": "گراز راه‌راه، ضیافت و شمشیر؛ کراکهال هم میزبان است و هم شکارچی.",
    "کریکهال": "گراز راه‌راه، ضیافت و شمشیر؛ کراکهال هم میزبان است و هم شکارچی.",
    "کوربری": "کلاغ‌ها و دل‌های خونین؛ هارتس‌هوم بر تیغ شمشیری نامدار ایستاده است.",
    "گریجوی": "ما نمی‌کاریم؛ هشت‌پای زرد جزایر آهنین بر دریا فرمان می‌راند.",
    "گودبروتر": "شاخ سیاه گریت‌ویک؛ دریا و طوفان تو را می‌خوانند.",
    "یرونوود": "دروازه‌ی آهنی یرنوود؛ تبار پادشاهان قدیم و غرور دورنی.",
    "یرنوود": "دروازه‌ی آهنی یرنوود؛ تبار پادشاهان قدیم و غرور دورنی.",
}
_DOD_CLOSERS = {
    ("m", "ruler"): "تاجی که بر سر می‌گذاری از آهن سنگین‌تر است و تاریخ از شمشیر بی‌رحم‌تر. نامت را بر خاک و خون بنویس. 🔥",
    ("m", "royal"): "خون شاهان در رگ‌های توست؛ تاج‌وتخت یا گور، میان این دو راه سومی نیست. 🔥",
    ("m", "rider"): "آسمان از آنِ توست و اژدهایت منتظر فرمان است. بسوزان یا بسوز. 🐉",
    ("m", "knight"): "سوگندت را با شمشیر نگه دار؛ شرافت تنها چیزی است که مرگ نمی‌برد. ⚔️",
    ("m", "member"): "در سایه‌ی نام خاندانت قدم می‌زنی؛ وقت آن است که ثابت کنی شایسته‌ی آنی. ⚔️",
    ("f", "ruler"): "تاج بر سر زنان سنگین‌تر است، چون جهان بیش‌تر از آنان انتظار دارد و کم‌تر می‌بخشد. با خرد فرمان بده و با اراده بایست؛ تاریخ نام تو را هم خواهد نوشت. 👑",
    ("f", "royal"): "خون اژدها در رگ‌های تو هم می‌جوشد. دشمن بسیار است و دروغ بسیار، اما آتش جنسیت نمی‌شناسد. 🔥",
    ("f", "rider"): "اژدها فقط از کسی اطاعت می‌کند که هم بترساند و هم دوست بدارد. آسمان خالی است؛ آن را از آنِ خود کن. 🐉",
    ("f", "knight"): "شمشیر در دست تو سخن را کوتاه می‌کند. سوگندت را نگه دار و راه خودت را برو. ⚔️",
    ("f", "member"): "پشت دیوارهای قلعه نبرد دیگری هم جریان دارد، با نجوا و نامه و لبخند. تو برای هر دو آماده‌ای؛ از هیچ‌کدام نترس. 🌹",
}
def _dod_epic_text(c, house_name, cid):
    def g(k):
        try:
            return c[k]
        except Exception:
            return None
    name = (g("character_name") or "").split("|")[0].strip()
    fem = (g("gender") or "") == "female"
    gk = "f" if fem else "m"
    title = (g("title") or "").strip()
    hnorm = (g("house") or house_name or "").replace("‌", "").replace(" ", "").replace("خاندان", "")
    if any(w in title for w in ("اژدهاسوار",)):
        role = "rider"
    elif "شوالیه" in title:
        role = "knight"
    elif any(w in title for w in ("ملکه", "پادشاه", "شاهزاده", "مدعی")):
        role = "royal"
    elif any(w in title for w in ("لرد", "بانو", "آرکون", "تریارک", "پرنس", "فرمانروا", "مگیستر", "خال", "دریاسالار", "سی‌لرد")):
        role = "ruler"
    else:
        role = "member"
    t = "🐉 ✦ ✦ ✦ 🐉\n«آتش و خون»\n\n"
    if fem:
        t += "دعوتت شنیده شد.\nنامت در طومار خاندان نوشته شد؛ و شورا، که کم‌تر زنی را پذیرفته، تو را پذیرفت.\n\n"
        t += "🌹 از این لحظه تو «%s» هستی\n" % name
    else:
        t += "دعوتت شنیده شد.\nنامت در طومار خاندان نوشته شد و مهر شورا پایش خورد.\n\n"
        t += "⚔️ از این لحظه تو «%s» هستی\n" % name
    hn = house_name or g("house") or ""
    if title and title != "بدون سمت":
        t += "🏰 %s · خاندان %s\n\n" % (title, hn)
    else:
        t += "🏰 خاندان %s\n\n" % hn
    if g("epic_line"):
        t += "❝ %s ❞\n\n" % g("epic_line")
    hl = _DOD_HOUSE_LINES.get(hnorm)
    if hl:
        t += hl + "\n\n"
    t += _DOD_CLOSERS[(gk, role)]
    return t


async def join_request_cancel_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        await _ensure_join_tables(conn)
        await conn.execute("DELETE FROM join_requests WHERE player_id = $1 AND status = 'pending'", player["id"])
    return web.json_response({"ok": True})


async def admin_join_requests_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        await _ensure_join_tables(conn)
        rows = await conn.fetch(
            """SELECT jr.id, jr.player_id, jr.character_id, jr.created_at, p.username, p.telegram_id,
                      cp.character_name, cp.house AS house_name, cp.owner_player_id,
                      (SELECT COUNT(*) FROM join_requests j2 WHERE j2.character_id = jr.character_id AND j2.status = 'pending') AS competitors
               FROM join_requests jr
               JOIN players p ON p.id = jr.player_id
               LEFT JOIN character_profiles cp ON cp.id = jr.character_id
               WHERE jr.status = 'pending' AND p.house_id IS NULL ORDER BY jr.created_at""")
        free = await conn.fetch("SELECT id, character_name, house FROM character_profiles WHERE owner_player_id IS NULL AND house IS NOT NULL ORDER BY id")
        hlist = await conn.fetch("SELECT id, name FROM houses ORDER BY id")
    alts = {}
    for f in free:
        alts.setdefault(f["house"], []).append({"id": int(f["id"]), "name": f["character_name"]})
    items = []
    for r in rows:
        items.append({"id": int(r["id"]), "player_id": int(r["player_id"]), "username": r["username"],
                      "telegram_id": r["telegram_id"], "character_id": int(r["character_id"]),
                      "character_name": r["character_name"], "house": r["house_name"],
                      "taken": r["owner_player_id"] is not None, "competitors": int(r["competitors"]), "knight": r["house_name"] == "شوالیه‌ها",
                      "at": r["created_at"].isoformat(), "alts": alts.get(r["house_name"], [])})
    return web.json_response({"ok": True, "items": items, "houses": [{"id": int(x["id"]), "name": x["name"]} for x in hlist]})


async def admin_join_approve_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        rid = int(request.match_info["req_id"])
    except (ValueError, TypeError):
        return json_error("invalid_request")
    try:
        data = await request.json()
    except Exception:
        data = {}
    override = None
    try:
        if data.get("character_id") not in (None, ""):
            override = int(data.get("character_id"))
    except (ValueError, TypeError):
        return json_error("invalid_request")
    async with request.app["db"].acquire() as conn:
        await _ensure_join_tables(conn)
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(739201847)")
            req = await conn.fetchrow("SELECT id, player_id, character_id, status FROM join_requests WHERE id = $1 FOR UPDATE", rid)
            if not req:
                return json_error("request_not_found", 404)
            if req["status"] != "pending":
                return json_error("request_not_pending", 409)
            cid = override or int(req["character_id"])
            cp = await conn.fetchrow("SELECT id, character_name, owner_player_id, house FROM character_profiles WHERE id = $1 FOR UPDATE", cid)
            if not cp:
                return json_error("character_not_found", 404)
            if cp["owner_player_id"] is not None:
                return json_error("profile_already_assigned", 409)
            is_kn36 = cp["house"] == "شوالیه‌ها"  # DODV39: شوالیه‌ها خاندان ندارند؛ لردها برایشان پیشنهاد می‌فرستند
            if is_kn36:
                h = None
            else:
                h = await conn.fetchrow("SELECT id, castle FROM houses WHERE name = $1", cp["house"])
                if not h:
                    return json_error("house_not_found", 404)
            pl = await conn.fetchrow("SELECT id, house_id FROM players WHERE id = $1 FOR UPDATE", req["player_id"])
            if not pl:
                return json_error("player_not_found", 404)
            if pl["house_id"]:
                return json_error("already_in_house", 409)
            new_name = None
            nm = str(cp["character_name"] or "")
            if 0 < len(nm) <= 50:
                await conn.execute("UPDATE players SET username = 'player_' || id WHERE username = $1 AND id <> $2 AND NOT COALESCE(is_super_admin, FALSE) AND NOT EXISTS(SELECT 1 FROM character_profiles k WHERE k.owner_player_id = players.id)", nm, pl["id"])
            if 0 < len(nm) <= 50 and not await conn.fetchval("SELECT 1 FROM players WHERE username = $1 AND id <> $2", nm, pl["id"]):
                new_name = nm
            if h:
                await conn.execute(
                    "UPDATE players SET house_id = $1, castle_name = $2, username = COALESCE($3, username) WHERE id = $4",
                    h["id"], h["castle"], new_name, pl["id"])
            else:
                await conn.execute("UPDATE players SET username = COALESCE($1, username) WHERE id = $2", new_name, pl["id"])
            await conn.execute("UPDATE character_profiles SET owner_player_id = $1, updated_at = NOW() WHERE id = $2", pl["id"], cid)
            await conn.execute("UPDATE join_requests SET status = 'approved', character_id = $1, decided_at = NOW() WHERE id = $2", cid, rid)
            try:  # DODV47: کرکتر جدید = دکمه‌ی «شروع بازی» دوباره
                async with conn.transaction():
                    await conn.execute("UPDATE players SET game_started_at = NULL WHERE id = $1", pl["id"])
            except Exception:
                pass
            await conn.execute(
                "UPDATE join_requests SET status = 'rejected', note = $1, decided_at = NOW() WHERE status = 'pending' AND character_id = $2 AND id <> $3",
                "این کرکتر به بازیکن دیگری داده شد؛ کرکتر دیگری انتخاب کن.", cid, rid)
            # DODJOINAPPR
            try:
                _tg = await conn.fetchval("SELECT telegram_id FROM players WHERE id = $1", pl["id"])
                _c = await conn.fetchrow("SELECT character_name, epic_line, gender, house, title, location FROM character_profiles WHERE id = $1", cid)
                _hn = (await conn.fetchval("SELECT name FROM houses WHERE id = $1", h["id"])) if h else "شوالیه‌ها"
                if _tg and _c:
                    _txt = _dod_epic_text(_c, _hn, cid) + "\n\n⏳ حالا مینی‌اپ را باز کن؛ وقتی آماده بودی روی «🐉 شروع بازی» بزن تا لینک گروه‌ها برایت فرستاده شود."  # DODV36
                    await bot.send_message(int(_tg), _txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
                        InlineKeyboardButton(text="🚪 انصراف از این کرکتر", callback_data="joinleave:%d" % cid)]]))
            except Exception as _e:
                print("join approve notify failed:", _e)
    return web.json_response({"ok": True})


async def admin_join_reject_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        rid = int(request.match_info["req_id"])
    except (ValueError, TypeError):
        return json_error("invalid_request")
    try:
        data = await request.json()
    except Exception:
        data = {}
    note = str(data.get("note") or "درخواست رد شد؛ کرکتر دیگری انتخاب کن.")[:300]
    async with request.app["db"].acquire() as conn:
        await _ensure_join_tables(conn)
        r = await conn.execute(
            "UPDATE join_requests SET status = 'rejected', note = $1, decided_at = NOW() WHERE id = $2 AND status = 'pending'", note, rid)
    if r.endswith(" 0"):
        return json_error("request_not_found", 404)
    return web.json_response({"ok": True})


async def mail_players_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT p.id, p.username, p.house_id, h.name AS house_name,
                   COALESCE(
                       ARRAY_AGG(DISTINCT cp.character_name ORDER BY cp.character_name)
                           FILTER (WHERE cp.character_name IS NOT NULL),
                       ARRAY[]::VARCHAR[]
                   ) AS characters
            FROM players p
            LEFT JOIN houses h ON h.id = p.house_id
            LEFT JOIN character_profiles cp
              ON cp.owner_player_id = p.id
              OR LOWER(cp.character_name) = LOWER(p.username)
            WHERE p.is_active = TRUE AND p.id <> $1
            GROUP BY p.id, p.username, p.house_id, h.name
            ORDER BY p.username, p.id
            """,
            player["id"],
        )
    return web.json_response({"ok": True, "players": [dict(row) for row in rows]})





SEPT_ADMIN_TELEGRAM_ID = 8823771080
SEPT_RESOURCE_KEYS = {"coins", "food", "wood", "stone", "iron", "wine", "salt", "fur", "wool", "spice", "herbs", "black_iron"}
SEPT_RESOURCE_LABELS = {
    "coins": "سکه", "food": "غذا", "wood": "چوب", "stone": "سنگ",
    "iron": "آهن", "wine": "شراب", "salt": "نمک", "fur": "خز",
    "wool": "پشم", "spice": "ادویه", "herbs": "گیاه دارویی", "black_iron": "آهن سیاه",
}
SEPT_EXCLUDED_HOUSES = {
    "استارک", "کارستارک", "داستین", "آمبر", "گریجوی", "هارلاو",
    "گودبروتر", "بلکتاید", "بلک‌تاید", "بلک‌وود",
}

def _sept_faith_for_house(name):
    normalized = str(name or "").replace("‌", "").replace(" ", "").replace("-", "").lower()
    excluded = {x.replace("‌", "").replace(" ", "").replace("-", "").lower() for x in SEPT_EXCLUDED_HOUSES}
    if normalized in excluded:
        return None
    if normalized == "تارگرین":
        return "ایمان هفت‌گانه / آیین والریایی"
    return "ایمان هفت‌گانه"

def _sept_resource_value(resources, key):
    if key in {"wine", "salt", "fur", "wool", "spice", "herbs", "black_iron"}:
        special = resources.get("specialGoods") if isinstance(resources.get("specialGoods"), dict) else {}
        mapped = "blackIron" if key == "black_iron" else key
        return max(0, int(special.get(mapped, 0) or 0))
    return max(0, int(resources.get(key, 0) or 0))

def _sept_set_resource(resources, key, value):
    if key in {"wine", "salt", "fur", "wool", "spice", "herbs", "black_iron"}:
        special = resources.setdefault("specialGoods", {})
        special["blackIron" if key == "black_iron" else key] = int(value)
    else:
        resources[key] = int(value)

async def sept_access_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    return web.json_response({"allowed": int(player.get("telegram_id") or 0) == SEPT_ADMIN_TELEGRAM_ID})


async def sept_overview_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if int(player.get("telegram_id") or 0) != SEPT_ADMIN_TELEGRAM_ID:
        return json_error("forbidden", 403)
    can_manage = int(player.get("telegram_id") or 0) == SEPT_ADMIN_TELEGRAM_ID
    async with request.app["db"].acquire() as conn:
        houses = await conn.fetch("SELECT id, name, castle FROM houses WHERE COALESCE(trim(castle),'') <> '' ORDER BY name")
        eligible = [h for h in houses if _sept_faith_for_house(h["name"])]
        for house in eligible:
            await conn.execute(
                "INSERT INTO sept_accounts (house_id) VALUES ($1) ON CONFLICT (house_id) DO NOTHING",
                house["id"],
            )
        accounts = await conn.fetch("""
            SELECT h.id AS house_id, h.name AS house_name, h.castle,
                   a.treasury, a.inventory, a.public_satisfaction, a.public_faith
            FROM houses h JOIN sept_accounts a ON a.house_id=h.id
            ORDER BY h.name
        """)
        donations = await conn.fetch("""
            SELECT d.id, target.name AS target_house, d.resource_key, d.amount,
                   donor.name AS donor_house, p.username AS donor_name, d.created_at
            FROM sept_donations d
            JOIN houses target ON target.id=d.target_house_id
            JOIN houses donor ON donor.id=d.donor_house_id
            JOIN players p ON p.id=d.donor_player_id
            ORDER BY d.created_at DESC LIMIT 30
        """)
        festivals = await conn.fetch("""
            SELECT f.id, h.name AS house_name, h.castle, p.username AS officiant,
                   f.cost, f.satisfaction_gain, f.faith_gain, f.created_at
            FROM sept_festivals f
            JOIN houses h ON h.id=f.house_id
            JOIN players p ON p.id=f.created_by
            ORDER BY f.created_at DESC LIMIT 30
        """)
    account_items = []
    for row in accounts:
        if not _sept_faith_for_house(row["house_name"]):
            continue
        item = dict(row)
        item["faith"] = _sept_faith_for_house(row["house_name"])
        item["treasury"] = int(item["treasury"] or 0)
        item["inventory"] = _json_object(item["inventory"])
        account_items.append(item)
    return web.json_response({
        "ok": True, "can_manage": can_manage,
        "current_house_id": int(player["house_id"]) if player.get("house_id") else None,
        "resource_labels": SEPT_RESOURCE_LABELS,
        "resource_keys": sorted(SEPT_RESOURCE_KEYS),
        "castles": account_items,
        "donations": [{
            "id": int(r["id"]), "target_house": r["target_house"],
            "resource_key": r["resource_key"], "resource_label": SEPT_RESOURCE_LABELS.get(r["resource_key"], r["resource_key"]),
            "amount": int(r["amount"]), "donor_house": r["donor_house"],
            "donor_name": r["donor_name"], "created_at": r["created_at"].isoformat(),
        } for r in donations],
        "festivals": [{
            "id": int(r["id"]), "house_name": r["house_name"], "castle": r["castle"],
            "officiant": r["officiant"], "cost": _json_object(r["cost"]),
            "satisfaction_gain": int(r["satisfaction_gain"]), "faith_gain": int(r["faith_gain"]),
            "created_at": r["created_at"].isoformat(),
        } for r in festivals],
    })

# DODV103 هشت خان: بازی کارتی روزانه (روزی یک‌بار، جایزه از منابع بازی)
_KHAN_PRIZES = [("coins", 40, 5), ("food", 40, 5), ("wood", 50, 4), ("stone", 25, 3), ("iron", 15, 2),
                ("wine", 4, 2), ("salt", 6, 2), ("fur", 4, 1), ("wool", 4, 1)]
_KHAN_CONSOLATION = {"coins": 10}


def _khan_day():
    import datetime
    return int((datetime.datetime.utcnow() + datetime.timedelta(hours=3, minutes=30)).strftime("%Y%m%d"))


def _khan_new_deck():
    import random
    rnd = random.SystemRandom()
    picks = rnd.choices(range(len(_KHAN_PRIZES)), weights=[p[2] for p in _KHAN_PRIZES], k=5)
    deck = [{"k": "demon"}, {"k": "empty"}, {"k": "empty"}]
    deck += [{"k": "prize", "r": _KHAN_PRIZES[i][0], "b": _KHAN_PRIZES[i][1]} for i in picks]
    rnd.shuffle(deck)
    return deck


def _khan_list(value):
    import json
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    return value if isinstance(value, list) else []


def _khan_total(flipped):
    total = {}
    for f in flipped:
        if f.get("k") == "prize":
            total[f["r"]] = total.get(f["r"], 0) + int(f["a"])
    return total


def _khan_flip_logic(deck, flipped, index):
    """Pure logic: returns (entry, new_status). status: playing / demon / cleared."""
    if index < 0 or index >= len(deck) or any(f["i"] == index for f in flipped):
        raise ValueError("invalid_card")
    card = deck[index]
    if card["k"] == "prize":
        n = sum(1 for f in flipped if f["k"] == "prize")
        entry = {"i": index, "k": "prize", "r": card["r"], "a": int(round(card["b"] * (1 + 0.25 * n)))}
    else:
        entry = {"i": index, "k": card["k"]}
    status = "playing"
    seen = {f["i"] for f in flipped} | {index}
    if entry["k"] == "demon":
        status = "demon"
    elif all(j in seen for j, c in enumerate(deck) if c["k"] != "demon"):
        status = "cleared"
    return entry, status


def _khan_public(row, today_key=None):
    deck = _khan_list(row["deck"]) if row else []
    flipped = _khan_list(row["flipped"]) if row else []
    status = row["status"] if row else "new"
    done = status not in ("new", "playing")
    cards = []
    for i in range(8):
        f = next((x for x in flipped if x["i"] == i), None)
        if f:
            cards.append(dict(f))
        elif done and i < len(deck):
            cards.append({"i": i, "k": deck[i]["k"], "r": deck[i].get("r"), "open": True})
        else:
            cards.append({"i": i, "k": None})
    return {"ok": True, "status": status, "cards": cards, "total": _khan_total(flipped),
            "labels": SEPT_RESOURCE_LABELS}


async def _khan_ensure(conn):
    await conn.execute("""CREATE TABLE IF NOT EXISTS dod_khan_runs (
        player_id BIGINT NOT NULL, day_key INT NOT NULL, deck JSONB NOT NULL, flipped JSONB NOT NULL DEFAULT '[]'::jsonb,
        status TEXT NOT NULL DEFAULT 'playing', created_at TIMESTAMPTZ DEFAULT NOW(), PRIMARY KEY (player_id, day_key))""")


async def _khan_credit(conn, house_id, totals):
    import json
    if not totals:
        return
    house = await conn.fetchrow("SELECT id, resources, game_state FROM houses WHERE id=$1 FOR UPDATE", house_id)
    if not house:
        return
    house_resources = _json_object(house["resources"])
    state = _json_object(house["game_state"])
    resources = _canonical_house_resources(house_resources, state.get("resources"))
    for key, amount in totals.items():
        if key not in SEPT_RESOURCE_KEYS or int(amount) <= 0:
            continue
        new_value = _sept_resource_value(resources, key) + int(amount)
        _sept_set_resource(resources, key, new_value)
        house_resources[key] = new_value
    state["resources"] = resources
    await conn.execute(
        "UPDATE houses SET resources=$1::jsonb, game_state=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
        json.dumps(house_resources, ensure_ascii=False), json.dumps(state, ensure_ascii=False), house["id"])


async def _khan_player(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return None, json_error("unauthorized", 401)
    if not player.get("house_id"):
        return None, json_error("house_not_assigned", 409)
    return player, None


async def khan_state_handler(request):
    player, err = await _khan_player(request)
    if err:
        return err
    async with request.app["db"].acquire() as conn:
        await _khan_ensure(conn)
        row = await conn.fetchrow("SELECT deck, flipped, status FROM dod_khan_runs WHERE player_id=$1 AND day_key=$2",
                                  player["id"], _khan_day())
    return web.json_response(_khan_public(row))


async def khan_flip_handler(request):
    import json
    player, err = await _khan_player(request)
    if err:
        return err
    try:
        index = int((await request.json()).get("index"))
    except (ValueError, TypeError, AttributeError):
        return json_error("invalid_card")
    day = _khan_day()
    async with request.app["db"].acquire() as conn:
        await _khan_ensure(conn)
        async with conn.transaction():
            await conn.execute(
                "INSERT INTO dod_khan_runs (player_id, day_key, deck) VALUES ($1,$2,$3::jsonb) ON CONFLICT DO NOTHING",
                player["id"], day, json.dumps(_khan_new_deck()))
            row = await conn.fetchrow(
                "SELECT deck, flipped, status FROM dod_khan_runs WHERE player_id=$1 AND day_key=$2 FOR UPDATE",
                player["id"], day)
            if row["status"] != "playing":
                return json_error("already_finished", 409)
            deck, flipped = _khan_list(row["deck"]), _khan_list(row["flipped"])
            try:
                entry, status = _khan_flip_logic(deck, flipped, index)
            except ValueError:
                return json_error("invalid_card")
            flipped.append(entry)
            credited = {}
            if status == "cleared":
                credited = {k: int(v * 1.5) for k, v in _khan_total(flipped).items()}
            elif status == "demon":
                credited = dict(_KHAN_CONSOLATION)
            await _khan_credit(conn, player["house_id"], credited)
            await conn.execute(
                "UPDATE dod_khan_runs SET flipped=$1::jsonb, status=$2 WHERE player_id=$3 AND day_key=$4",
                json.dumps(flipped), status, player["id"], day)
            row = {"deck": deck, "flipped": flipped, "status": status}
    out = _khan_public(row)
    out["credited"] = credited
    return web.json_response(out)


async def khan_cash_handler(request):
    import json
    player, err = await _khan_player(request)
    if err:
        return err
    day = _khan_day()
    async with request.app["db"].acquire() as conn:
        await _khan_ensure(conn)
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT deck, flipped, status FROM dod_khan_runs WHERE player_id=$1 AND day_key=$2 FOR UPDATE",
                player["id"], day)
            if not row or row["status"] != "playing":
                return json_error("nothing_to_cash", 409)
            flipped = _khan_list(row["flipped"])
            credited = _khan_total(flipped)
            if not credited:
                return json_error("no_prize_yet", 409)
            await _khan_credit(conn, player["house_id"], credited)
            await conn.execute("UPDATE dod_khan_runs SET status='cashed' WHERE player_id=$1 AND day_key=$2",
                               player["id"], day)
            row = {"deck": _khan_list(row["deck"]), "flipped": flipped, "status": "cashed"}
    out = _khan_public(row)
    out["credited"] = credited
    return web.json_response(out)


async def sept_donate_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if int(player.get("telegram_id") or 0) != SEPT_ADMIN_TELEGRAM_ID:
        return json_error("forbidden", 403)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    try:
        data = await request.json()
        target_house_id = int(data.get("target_house_id", 0))
        resource_key = str(data.get("resource_key", "")).strip()
        amount = int(data.get("amount", 0))
    except (ValueError, TypeError):
        return json_error("invalid_donation")
    if resource_key not in SEPT_RESOURCE_KEYS or amount < 1 or amount > 1000000:
        return json_error("invalid_donation")
    import json
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            target = await conn.fetchrow("SELECT id, name FROM houses WHERE id=$1", target_house_id)
            if not target or not _sept_faith_for_house(target["name"]):
                return json_error("sept_not_available_for_this_faith", 403)
            donor = await conn.fetchrow(
                "SELECT id, resources, game_state FROM houses WHERE id=$1 FOR UPDATE",
                player["house_id"],
            )
            if not donor:
                return json_error("donor_house_not_found", 404)
            house_resources = _json_object(donor["resources"])
            state = _json_object(donor["game_state"])
            resources = _canonical_house_resources(house_resources, state.get("resources"))
            available = _sept_resource_value(resources, resource_key)
            if available < amount:
                return json_error("not_enough_resources", 409)
            _sept_set_resource(resources, resource_key, available - amount)
            if resource_key in {"wine", "salt", "fur", "wool", "spice", "herbs", "black_iron"}:
                house_resources[resource_key] = available - amount
            else:
                house_resources[resource_key] = available - amount
            state["resources"] = resources
            await conn.execute(
                "UPDATE houses SET resources=$1::jsonb, game_state=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
                json.dumps(house_resources, ensure_ascii=False),
                json.dumps(state, ensure_ascii=False), donor["id"],
            )
            await conn.execute(
                "INSERT INTO sept_accounts (house_id) VALUES ($1) ON CONFLICT (house_id) DO NOTHING",
                target_house_id,
            )
            account = await conn.fetchrow("SELECT treasury, inventory FROM sept_accounts WHERE house_id=$1 FOR UPDATE", target_house_id)
            inventory = _json_object(account["inventory"])
            if resource_key == "coins":
                await conn.execute(
                    "UPDATE sept_accounts SET treasury=treasury+$1, updated_at=NOW() WHERE house_id=$2",
                    amount, target_house_id,
                )
            else:
                inventory[resource_key] = int(inventory.get(resource_key, 0) or 0) + amount
                await conn.execute(
                    "UPDATE sept_accounts SET inventory=$1::jsonb, updated_at=NOW() WHERE house_id=$2",
                    json.dumps(inventory, ensure_ascii=False), target_house_id,
                )
            await conn.execute("""
                INSERT INTO sept_donations
                    (target_house_id, donor_house_id, donor_player_id, resource_key, amount)
                VALUES ($1,$2,$3,$4,$5)
            """, target_house_id, donor["id"], player["id"], resource_key, amount)
    return web.json_response({"ok": True, "message": "donation_received"})

async def sept_festival_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if int(player.get("telegram_id") or 0) != SEPT_ADMIN_TELEGRAM_ID:
        return json_error("forbidden", 403)
    try:
        data = await request.json()
        target_house_id = int(data.get("target_house_id", 0))
    except (ValueError, TypeError):
        return json_error("invalid_festival")
    import json
    festival_cost = {"coins": 100, "food": 50, "wine": 2}
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            target = await conn.fetchrow(
                "SELECT id, name, castle, game_state FROM houses WHERE id=$1 FOR UPDATE",
                target_house_id,
            )
            if not target or not _sept_faith_for_house(target["name"]):
                return json_error("sept_not_available_for_this_faith", 403)
            await conn.execute(
                "INSERT INTO sept_accounts (house_id) VALUES ($1) ON CONFLICT (house_id) DO NOTHING",
                target_house_id,
            )
            account = await conn.fetchrow(
                "SELECT treasury, inventory, public_satisfaction, public_faith FROM sept_accounts WHERE house_id=$1 FOR UPDATE",
                target_house_id,
            )
            inventory = _json_object(account["inventory"])
            if int(account["treasury"] or 0) < festival_cost["coins"]:
                return json_error("sept_treasury_insufficient", 409)
            if int(inventory.get("food", 0) or 0) < festival_cost["food"] or int(inventory.get("wine", 0) or 0) < festival_cost["wine"]:
                return json_error("sept_stores_insufficient", 409)
            inventory["food"] = int(inventory.get("food", 0) or 0) - festival_cost["food"]
            inventory["wine"] = int(inventory.get("wine", 0) or 0) - festival_cost["wine"]
            satisfaction = min(100, int(account["public_satisfaction"] or 50) + 5)
            faith = min(100, int(account["public_faith"] or 50) + 5)
            await conn.execute("""
                UPDATE sept_accounts
                SET treasury=treasury-$1, inventory=$2::jsonb,
                    public_satisfaction=$3, public_faith=$4, updated_at=NOW()
                WHERE house_id=$5
            """, festival_cost["coins"], json.dumps(inventory, ensure_ascii=False),
                satisfaction, faith, target_house_id)
            house_state = _json_object(target["game_state"])
            house_state["publicSatisfaction"] = satisfaction
            house_state["publicFaith"] = faith
            await conn.execute(
                "UPDATE houses SET game_state=$1::jsonb, game_state_updated_at=NOW() WHERE id=$2",
                json.dumps(house_state, ensure_ascii=False), target_house_id,
            )
            await conn.execute("""
                INSERT INTO sept_festivals (house_id, created_by, cost, satisfaction_gain, faith_gain)
                VALUES ($1,$2,$3::jsonb,5,5)
            """, target_house_id, player["id"], json.dumps(festival_cost))
    return web.json_response({
        "ok": True, "message": "festival_held",
        "cost": festival_cost, "public_satisfaction": satisfaction, "public_faith": faith,
    })

async def rumors_list_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("""
            SELECT id, content, created_at
            FROM game_rumors
            ORDER BY created_at DESC
            LIMIT 200
        """)
        today_count = await conn.fetchval("""
            SELECT COUNT(*) FROM game_rumors
            WHERE author_player_id=$1 AND created_at::date=CURRENT_DATE
        """, player["id"])
    rumors = [{
        "id": int(row["id"]),
        "content": row["content"],
        "created_at": row["created_at"].isoformat(),
    } for row in rows]
    return web.json_response({
        "ok": True,
        "rumors": rumors,
        "today_count": int(today_count or 0),
        "daily_limit": 5,
    })


async def rumor_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
        content = str(data.get("content", "")).strip()
    except Exception:
        return json_error("invalid_json", 400)
    if not content:
        return json_error("empty_rumor", 400)
    if len(content) > 500:
        return json_error("rumor_too_long", 400)
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            await conn.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended('game-rumor:' || $1::text, 0))",
                str(player["id"]),
            )
            today_count = await conn.fetchval("""
                SELECT COUNT(*) FROM game_rumors
                WHERE author_player_id=$1 AND created_at::date=CURRENT_DATE
            """, player["id"])
            if int(today_count or 0) >= 5:
                return json_error("daily_rumor_limit_reached", 429)
            row = await conn.fetchrow("""
                INSERT INTO game_rumors (author_player_id, content)
                VALUES ($1, $2)
                RETURNING id, content, created_at
            """, player["id"], content)
    try:
        import groupchats2 as _g2  # DODCHATS
        _g2.fire_rumor(content)
    except Exception:
        pass
    return web.json_response({
        "ok": True,
        "rumor": {
            "id": int(row["id"]),
            "content": row["content"],
            "created_at": row["created_at"].isoformat(),
        },
        "today_count": int(today_count or 0) + 1,
        "daily_limit": 5,
    })


async def admin_rumors_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("""
            SELECT r.id, r.content, r.created_at, r.author_player_id,
                   p.username AS author_username, p.telegram_id AS author_telegram_id
            FROM game_rumors r
            JOIN players p ON p.id=r.author_player_id
            ORDER BY r.created_at DESC
            LIMIT 500
        """)
    return web.json_response({
        "ok": True,
        "rumors": [{
            "id": int(row["id"]),
            "content": row["content"],
            "created_at": row["created_at"].isoformat(),
            "author_player_id": int(row["author_player_id"]),
            "author_username": row["author_username"],
            "author_telegram_id": row["author_telegram_id"],
        } for row in rows],
    })


async def market_listings_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("""
            SELECT l.id, l.item_name, l.quantity, l.unit_price, l.currency,
                   l.note, l.created_at, l.status, l.seller_house_id, l.seller_player_id,
                   h.name AS house_name, p.username AS seller_name
            FROM market_listings l
            JOIN houses h ON h.id = l.seller_house_id
            JOIN players p ON p.id = l.seller_player_id
            WHERE l.status = 'active'
            ORDER BY l.created_at DESC
            LIMIT 200
        """)
    listings = []
    for row in rows:
        item = dict(row)
        item["created_at"] = item["created_at"].isoformat()
        item["quantity"] = int(item["quantity"])
        item["unit_price"] = int(item["unit_price"])
        item["total_price"] = item["quantity"] * item["unit_price"]
        item["is_mine"] = int(item["seller_player_id"]) == int(player["id"])
        listings.append(item)
    return web.json_response({"ok": True, "listings": listings})


async def market_create_listing_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("player_has_no_house", 403)
    try:
        data = await request.json()
        item_name = str(data.get("item_name", "")).strip()
        quantity = int(data.get("quantity", 0))
        unit_price = int(data.get("unit_price", 0))
        note = str(data.get("note", "")).strip()
    except (ValueError, TypeError, Exception):
        return json_error("invalid_listing")
    if item_name not in TRADE_GOODS:
        return json_error("invalid_item_name")
    if quantity < 1 or quantity > 1000000000 or unit_price < 1 or unit_price > 1000000000:
        return json_error("invalid_quantity_or_price")
    if quantity * unit_price > 9000000000000000:
        return json_error("price_overflow")
    if len(note) > 1000:
        return json_error("note_too_long")
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow("""
            INSERT INTO market_listings
                (seller_player_id, seller_house_id, item_name, quantity,
                 unit_price, currency, note, status)
            VALUES ($1, $2, $3, $4, $5, 'سکه', $6, 'active')
            RETURNING id
        """, player["id"], player["house_id"], item_name, quantity, unit_price, note)
    return web.json_response({"ok": True, "listing_id": int(row["id"])})


async def market_cancel_listing_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    try:
        listing_id = int(request.match_info["listing_id"])
    except ValueError:
        return json_error("invalid_listing_id")
    async with request.app["db"].acquire() as conn:
        result = await conn.execute("""
            UPDATE market_listings
            SET status = 'cancelled', updated_at = NOW()
            WHERE id = $1 AND seller_player_id = $2 AND status = 'active'
        """, listing_id, player["id"])
    if result.endswith(" 0"):
        return json_error("listing_not_found_or_not_owned", 404)
    return web.json_response({"ok": True})



# --- The Twins road and caravan system ---
TWINS_NORTH = "تویینز شمالی"
TWINS_SOUTH = "تویینز جنوبی"
TWINS_BRIDGE = "پل تویینز"

# Fixed, server-owned road graph. The two bridge-bank nodes are connected only
# through the bridge edge, so every route between them is detectable.
ROAD_EDGES = [
    ("وینترفل", "موت کیلین"), ("موت کیلین", TWINS_NORTH),
    (TWINS_NORTH, TWINS_SOUTH), (TWINS_SOUTH, "ریوران"),
    (TWINS_SOUTH, "سیگارد"), ("سیگارد", "ریوران"),
    ("ریوران", "هارن‌هال"), ("هارن‌هال", "کینگزلندینگ"),
    ("ریوران", "کسترلی راک"), ("کسترلی راک", "گلدن توث"),
    ("کینگزلندینگ", "دراگون‌استون"), ("کینگزلندینگ", "استورمزاند"),
    ("استورمزاند", "های‌گاردن"), ("های‌گاردن", "اولدتاون"),
    ("اولدتاون", "آربور"), ("استورمزاند", "سان‌اسپیر"),
    ("هارن‌هال", "داسکندیل"), ("ریوران", "استون‌هِج"),
    ("سیگارد", "پایک"), ("پایک", "بلک‌تاید"), ("سیگارد", "فل‌وود هال"), ("وینترفل", "گریت‌ویک"),
    ("وینترفل", "ده برج"), ("وینترفل", "لست هرت"),
    ("وینترفل", "باروتون"), ("لست هرت", "کارهولد"),
    ("کارهولد", "وینترفل"), ("گریت‌ویک", "ده برج"),
    ("هارن‌هال", "ایری"), ("ایری", "رانستون"),
    ("ایری", "هارتس هوم"), ("رانستون", "هارتس هوم"),
    ("کسترلی راک", "کراکهال"), ("ریوران", "ریون‌تری هال"),
    ("کینگزلندینگ", "کلاو آیل"), ("کینگزلندینگ", "دریفت‌مارک"),
    ("کینگزلندینگ", "دانسکندیل"), ("استورمزاند", "نایت‌سانگ"),
    ("استورمزاند", "استون‌هلم"), ("های‌گاردن", "هورن هیل"),
    ("اولدتاون", "هورن هیل"), ("سان‌اسپیر", "گادزگریس"),
    ("گادزگریس", "اسکای‌ریچ"), ("اسکای‌ریچ", "استارفال"),
    ("سان‌اسپیر", "یرونوود"), ("یرونوود", "استارفال"),
    ("آربور", "اولدتاون"), ("پایک", "ده برج"),
]
ROAD_ALIASES = {
    "winterfell":"وینترفل", "وینترفل":"وینترفل",
    "moat cailin":"موت کیلین", "موت کیلین":"موت کیلین",
    "کارهولد":"کارهولد","باروتون":"باروتون","لست هرت":"لست هرت",
    "ایری":"ایری","رانستون":"رانستون","هارتس هوم":"هارتس هوم",
    "ده برج":"ده برج","گریت ویک":"گریت‌ویک","گریت‌ویک":"گریت‌ویک",
    "بلک‌تاید":"بلک‌تاید","ریون‌تری هال":"ریون‌تری هال",
    "استون هِج":"استون‌هِج","استون‌هِج":"استون‌هِج",
    "کراکهال":"کراکهال","کلاو آیل":"کلاو آیل","دریفت‌مارک":"دریفت‌مارک",
    "دانسکندیل":"دانسکندیل","نایت‌سانگ":"نایت‌سانگ",
    "فل‌وود هال":"فل‌وود هال","استون‌هلم":"استون‌هلم",
    "آربور":"آربور","هورن هیل":"هورن هیل","استارفال":"استارفال",
    "یرونوود":"یرونوود","گادزگریس":"گادزگریس","اسکای‌ریچ":"اسکای‌ریچ",
    "the twins":"تویینز", "twins":"تویینز", "تویینز":"تویینز",
    "riverrun":"ریوران", "ریوران":"ریوران",
    "seagard":"سیگارد", "سیگارد":"سیگارد",
    "harrenhal":"هارن‌هال", "هارن‌هال":"هارن‌هال",
    "king's landing":"کینگزلندینگ", "kings landing":"کینگزلندینگ",
    "کینگزلندینگ":"کینگزلندینگ",
    "casterly rock":"کسترلی راک", "کسترلی راک":"کسترلی راک",
    "golden tooth":"گلدن توث", "گلدن توث":"گلدن توث",
    "dragonstone":"دراگون‌استون", "دراگون‌استون":"دراگون‌استون",
    "storm's end":"استورمزاند", "استورمزاند":"استورمزاند",
    "highgarden":"های‌گاردن", "های‌گاردن":"های‌گاردن",
    "oldtown":"اولدتاون", "اولدتاون":"اولدتاون",
    "sunspear":"سان‌اسپیر", "سان‌اسپیر":"سان‌اسپیر",
    "pyke":"پایک", "پایک":"پایک",
}
def _road_key(value):
    raw = str(value or "").strip().replace("‌", "").replace(" ", "").lower()
    aliases = {str(k).replace("‌", "").replace(" ", "").lower(): v for k, v in ROAD_ALIASES.items()}
    return aliases.get(raw, raw)
def _road_graph():
    graph = {}
    for left, right in ROAD_EDGES:
        graph.setdefault(left, []).append(right)
        graph.setdefault(right, []).append(left)
    return graph
def _road_find_path(origin, destination):
    start, goal = _road_key(origin), _road_key(destination)
    graph = _road_graph()
    if start not in graph or goal not in graph:
        return None
    if start == "تویینز" or goal == "تویینز":
        # The Twins is a destination on either bank; arriving at the castle
        # itself must not be mistaken for crossing the bridge.
        side_graph = {node: [n for n in neighbors if {node, n} != {TWINS_NORTH, TWINS_SOUTH}]
                      for node, neighbors in graph.items()}
        def north_side(node):
            seen, pending = {TWINS_NORTH}, [TWINS_NORTH]
            while pending:
                current = pending.pop()
                for nxt in side_graph.get(current, []):
                    if nxt not in seen:
                        seen.add(nxt)
                        pending.append(nxt)
            return node in seen
        if start == "تویینز":
            start = TWINS_NORTH if north_side(goal) else TWINS_SOUTH
        if goal == "تویینز":
            goal = TWINS_NORTH if north_side(start) else TWINS_SOUTH
    queue = [(start, [start])]
    seen = {start}
    while queue:
        node, path = queue.pop(0)
        if node == goal:
            return path
        for nxt in graph.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                queue.append((nxt, path + [nxt]))
    return None
def _road_uses_twins(path):
    return bool(path and TWINS_NORTH in path and TWINS_SOUTH in path)

async def twins_policy_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        policy = await conn.fetchrow("SELECT * FROM twins_bridge_policy WHERE id=1")
        houses = await conn.fetch("SELECT id,name,castle FROM houses ORDER BY name")
        rows = await conn.fetch("""
            SELECT c.id,c.owner_house_id,h.name AS house_name,c.origin,c.destination,
                   c.cargo,c.quantity,c.route,c.status,c.created_at,c.updated_at
            FROM trade_caravans c JOIN houses h ON h.id=c.owner_house_id
            ORDER BY c.created_at DESC LIMIT 100
        """)
    is_frey = False
    if player.get("house_id"):
        async with request.app["db"].acquire() as conn:
            is_frey = bool(await conn.fetchval(
                "SELECT lower(replace(name,'‌','')) IN ('فری','frey') FROM houses WHERE id=$1",
                player["house_id"]))
    blocked = set(int(x) for x in (policy["blocked_house_ids"] or [])) if policy else set()
    items=[]
    for row in rows:
        item=dict(row)
        item["route"] = _json_object(item["route"]) if isinstance(item["route"],str) else (item["route"] or [])
        item["created_at"]=item["created_at"].isoformat()
        item["updated_at"]=item["updated_at"].isoformat()
        item["quantity"]=int(item["quantity"])
        items.append(item)
    return web.json_response({"ok":True,"is_frey":is_frey,
        "policy":{"mode":policy["mode"] if policy else "open",
                  "blocked_house_ids":sorted(blocked),
                  "blocked_house_names":[h["name"] for h in houses if int(h["id"]) in blocked],
                  "queue_rule":policy["queue_rule"] if policy else "wait"},
        "houses":[dict(h) for h in houses],"my_house_id":player.get("house_id"),"caravans":items})

async def twins_policy_update_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"): return json_error("unauthorized",401)
    try:
        data=await request.json()
        mode=str(data.get("mode",""))
        raw=data.get("blocked_house_ids",[])
        if not isinstance(raw,list): return json_error("invalid_house_selection")
        blocked=sorted(set(int(x) for x in raw))
        queue_rule=str(data.get("queue_rule","wait"))
    except (ValueError,TypeError): return json_error("invalid_policy")
    if mode not in {"open","all","selected"} or queue_rule not in {"wait","cancel"}:
        return json_error("invalid_policy")
    async with request.app["db"].acquire() as conn:
        is_frey=await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM houses WHERE id=$1 AND lower(replace(name,'‌','')) IN ('فری','frey'))",
            player.get("house_id"))
        if not is_frey: return json_error("frey_house_only",403)
        if blocked:
            count=await conn.fetchval("SELECT COUNT(*) FROM houses WHERE id=ANY($1::bigint[])",blocked)
            if count!=len(blocked): return json_error("invalid_house_selection")
        if mode=="all":
            blocked=[int(r["id"]) for r in await conn.fetch("SELECT id FROM houses")]
        if mode=="open": blocked=[]
        await conn.execute("""
            INSERT INTO twins_bridge_policy(id,mode,blocked_house_ids,queue_rule,updated_by,updated_at)
            VALUES(1,$1,$2::bigint[],$3,$4,NOW())
            ON CONFLICT(id) DO UPDATE SET mode=EXCLUDED.mode,
              blocked_house_ids=EXCLUDED.blocked_house_ids,queue_rule=EXCLUDED.queue_rule,
              updated_by=EXCLUDED.updated_by,updated_at=NOW()
        """,mode,blocked,queue_rule,player["id"])
        await conn.execute("""
            UPDATE trade_caravans SET status=CASE
              WHEN $1='cancel' AND owner_house_id=ANY($2::bigint[]) THEN 'cancelled'
              WHEN $3='open' OR NOT(owner_house_id=ANY($2::bigint[])) THEN 'in_transit'
              WHEN crosses_twins THEN 'waiting_bridge'
              ELSE status END, updated_at=NOW()
            WHERE status='waiting_bridge' OR (status='in_transit' AND crosses_twins=TRUE)
        """,queue_rule,blocked,mode)
        await conn.execute("INSERT INTO audit_logs(actor_id,action,target_type,details) VALUES($1,'twins_bridge_policy','twins_bridge',$2::jsonb)",
            player["id"],json.dumps({"mode":mode,"blocked_house_ids":blocked,"queue_rule":queue_rule}))
    return web.json_response({"ok":True,"mode":mode,"blocked_house_ids":blocked,"queue_rule":queue_rule})

async def caravan_create_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"): return json_error("unauthorized",401)
    if not player.get("house_id"): return json_error("player_has_no_house",403)
    try:
        data=await request.json()
        origin=str(data.get("origin","")).strip()
        destination=str(data.get("destination","")).strip()
        cargo=str(data.get("cargo","")).strip()
        quantity=int(data.get("quantity",0))
    except (ValueError,TypeError): return json_error("invalid_caravan")
    if not origin or not destination or len(origin)>150 or len(destination)>150 or not cargo or len(cargo)>100 or not 1<=quantity<=1000000000:
        return json_error("invalid_caravan")
    path=_road_find_path(origin,destination)
    if not path: return json_error("route_not_found_for_castles",400)
    async with request.app["db"].acquire() as conn:
        policy=await conn.fetchrow("SELECT mode,blocked_house_ids,queue_rule FROM twins_bridge_policy WHERE id=1")
        crosses=_road_uses_twins(path)
        blocked=bool(crosses and policy and (
            policy["mode"]=="all" or int(player["house_id"]) in set(int(x) for x in (policy["blocked_house_ids"] or []))))
        status="waiting_bridge" if blocked else "in_transit"
        row=await conn.fetchrow("""
            INSERT INTO trade_caravans(owner_player_id,owner_house_id,origin,destination,cargo,quantity,route,crosses_twins,status)
            VALUES($1,$2,$3,$4,$5,$6,$7::jsonb,$8,$9)
            RETURNING id,status,crosses_twins
        """,player["id"],player["house_id"],origin,destination,cargo,quantity,
             json.dumps(path,ensure_ascii=False),crosses,status)
    return web.json_response({"ok":True,"caravan":dict(row),"route":path,"crosses_twins":crosses},status=201)

async def caravan_dispatch_handler(request):
    player=await get_authenticated_player(request)
    if not player or not player.get("is_active"): return json_error("unauthorized",401)
    try: caravan_id=int(request.match_info["caravan_id"])
    except (ValueError,TypeError): return json_error("invalid_caravan")
    async with request.app["db"].acquire() as conn:
        row=await conn.fetchrow("""
            SELECT id,owner_house_id,status FROM trade_caravans WHERE id=$1 FOR UPDATE
        """,caravan_id)
        if not row or (int(row["owner_house_id"])!=int(player.get("house_id") or 0) and not player.get("is_super_admin")):
            return json_error("caravan_not_found_or_not_owned",404)
        if row["status"]!="waiting_bridge": return json_error("caravan_not_waiting",409)
        policy=await conn.fetchrow("SELECT mode,blocked_house_ids FROM twins_bridge_policy WHERE id=1")
        blocked=bool(policy and (policy["mode"]=="all" or int(row["owner_house_id"]) in set(int(x) for x in (policy["blocked_house_ids"] or []))))
        if blocked: return json_error("bridge_still_closed",409)
        await conn.execute("UPDATE trade_caravans SET status='in_transit',updated_at=NOW() WHERE id=$1",caravan_id)
    return web.json_response({"ok":True,"status":"in_transit"})


async def trade_houses_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch("SELECT id, name FROM houses WHERE id <> COALESCE($1, 0) AND name NOT IN ('کارگیل', 'شوالیه‌ها') ORDER BY name", player.get("house_id"))  # DODV67
    return web.json_response({"ok": True, "houses": [dict(r) for r in rows]})


async def trade_contracts_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("player_has_no_house", 403)
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            clock = await read_game_clock(conn)
            if clock:
                await _settle_all_house_annual_income(conn, int(clock["game_year"]))
            rows = await conn.fetch("""
                SELECT c.*, ph.name AS proposer_house_name, rh.name AS recipient_house_name,
                       pp.username AS proposer_name, rp.username AS recipient_name,
                       (c.proposer_house_id = $1) AS is_proposer_house,
                       (c.recipient_house_id = $1) AS is_recipient_house
                FROM trade_contracts c
                JOIN houses ph ON ph.id = c.proposer_house_id
                JOIN houses rh ON rh.id = c.recipient_house_id
                JOIN players pp ON pp.id = c.proposer_player_id
                LEFT JOIN players rp ON rp.id = c.recipient_player_id
                WHERE c.proposer_house_id = $1 OR c.recipient_house_id = $1
                ORDER BY c.created_at DESC LIMIT 100
            """, player["house_id"])
    contracts = []
    for row in rows:
        item = dict(row)
        item["created_at"] = item["created_at"].isoformat()
        item["responded_at"] = item["responded_at"].isoformat() if item["responded_at"] else None
        for key in ("offered_quantity", "requested_quantity", "penalty_coins"):
            item[key] = int(item[key])
        contracts.append(item)
    return web.json_response({"ok": True, "contracts": contracts})


MERC_UNITS = {
    "stepstones_raider": {"label": "راهزن پیاده سنگ‌های پله", "seller": "سنگ‌های پله", "power": 55, "speed": 50, "endurance": 55},
    "stepstones_sea_archer": {"label": "تیرانداز دریایی سنگ‌های پله", "seller": "سنگ‌های پله", "power": 60, "speed": 45, "endurance": 45},
    "dothraki_rider": {"label": "سوارکار دوتراکی", "seller": "دوتراکی", "power": 70, "speed": 90, "endurance": 60},
    "dothraki_horse_archer": {"label": "تیرانداز سواره دوتراکی", "seller": "دوتراکی", "power": 72, "speed": 88, "endurance": 50},
}
_MERC_READY = False


async def _ensure_merc_tables(conn):
    global _MERC_READY
    if _MERC_READY:
        return
    await conn.execute("""CREATE TABLE IF NOT EXISTS merc_offers (
        id BIGSERIAL PRIMARY KEY,
        seller_house_id BIGINT NOT NULL,
        seller_player_id BIGINT,
        unit_key VARCHAR(40) NOT NULL,
        unit_count INTEGER NOT NULL CHECK (unit_count BETWEEN 1 AND 5000),
        price_coins BIGINT NOT NULL CHECK (price_coins >= 0),
        days INTEGER NOT NULL CHECK (days BETWEEN 1 AND 60),
        status VARCHAR(12) NOT NULL DEFAULT 'open',
        buyer_house_id BIGINT,
        buyer_player_id BIGINT,
        hired_at TIMESTAMPTZ,
        ends_at TIMESTAMPTZ,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
    await conn.execute("CREATE INDEX IF NOT EXISTS merc_offers_idx ON merc_offers (status, seller_house_id, buyer_house_id)")
    _MERC_READY = True


async def _merc_pay(conn, buyer_id, seller_id, amount):
    import json
    rows = {}
    for hid in sorted({int(buyer_id), int(seller_id)}):
        r = await conn.fetchrow("SELECT game_state, resources FROM houses WHERE id=$1 FOR UPDATE", hid)
        if not r:
            return "house_not_found"
        st = _json_object(r["game_state"])
        stored = _json_object(r["resources"])
        res = _canonical_house_resources(stored, st.get("resources"))
        rows[hid] = (st, stored, res)
    bres = rows[int(buyer_id)][2]
    have = max(0, int(bres.get("coins", 0) or 0))
    if have < amount:
        return "not_enough_coins"
    bres["coins"] = have - amount
    sres = rows[int(seller_id)][2]
    sres["coins"] = max(0, int(sres.get("coins", 0) or 0)) + amount
    for hid, (st, stored, res) in rows.items():
        st["resources"] = res
        stored["coins"] = res["coins"]
        await conn.execute(
            "UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
            json.dumps(st, ensure_ascii=False), json.dumps(stored, ensure_ascii=False), hid)
    return None


async def _active_mercs(conn, house_ids):
    await _ensure_merc_tables(conn)
    rows = await conn.fetch(
        "SELECT buyer_house_id AS hid, unit_key, unit_count FROM merc_offers "
        "WHERE status='hired' AND ends_at > NOW() AND buyer_house_id = ANY($1::bigint[])",
        [int(x) for x in house_ids])
    out = {}
    for r in rows:
        out.setdefault(int(r["hid"]), []).append((r["unit_key"], int(r["unit_count"])))
    return out


def _merge_merc_profile(prof, mercs):
    if not mercs:
        return prof
    tot = prof["total"]
    ps = prof["power"] * tot
    es = prof["endurance"] * tot
    extra = 0
    for k, n in mercs:
        u = MERC_UNITS.get(k)
        if not u or n <= 0:
            continue
        tot += n
        extra += n
        ps += u["power"] * n
        es += u["endurance"] * n
    if tot <= 0 or extra <= 0:
        return prof
    return {"total": tot, "power": ps / tot, "endurance": es / tot, "merc": extra}


async def merc_overview_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    hid = int(player["house_id"])
    hname = str(player.get("house_name") or "")
    async with request.app["db"].acquire() as conn:
        await _ensure_merc_tables(conn)
        rows = await conn.fetch(
            "SELECT o.id, o.seller_house_id, o.unit_key, o.unit_count, o.price_coins, o.days, o.status, "
            "o.buyer_house_id, o.ends_at, sh.name AS seller_name, bh.name AS buyer_name "
            "FROM merc_offers o JOIN houses sh ON sh.id=o.seller_house_id "
            "LEFT JOIN houses bh ON bh.id=o.buyer_house_id "
            "WHERE o.status='open' OR (o.status='hired' AND o.ends_at > NOW() AND (o.seller_house_id=$1 OR o.buyer_house_id=$1)) "
            "ORDER BY o.id DESC LIMIT 200", hid)
    import time
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    offers, mine, hires = [], [], []
    for r in rows:
        u = MERC_UNITS.get(r["unit_key"]) or {"label": r["unit_key"]}
        item = {"id": int(r["id"]), "unit_key": r["unit_key"], "label": u["label"], "count": int(r["unit_count"]),
                "price": int(r["price_coins"]), "days": int(r["days"]), "status": r["status"],
                "seller": r["seller_name"], "buyer": r["buyer_name"], "hours_left": None}
        if r["ends_at"] is not None:
            item["hours_left"] = max(0, int((r["ends_at"] - now).total_seconds() // 3600))
        if int(r["seller_house_id"]) == hid:
            mine.append(item)
        elif r["status"] == "open":
            offers.append(item)
        if r["status"] == "hired" and r["buyer_house_id"] is not None and int(r["buyer_house_id"]) == hid:
            hires.append(item)
    sell_units = [{"key": k, "label": v["label"]} for k, v in MERC_UNITS.items() if v["seller"] == hname]
    return web.json_response({"ok": True, "can_sell": bool(sell_units), "sell_units": sell_units,
                              "offers": offers, "mine": mine, "hires": hires})


async def merc_offer_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    try:
        data = await request.json()
        unit_key = str(data.get("unit_key", "")).strip()
        count = int(data.get("count", 0))
        price = int(data.get("price", -1))
        days = int(data.get("days", 0))
    except (ValueError, TypeError):
        return json_error("invalid_offer")
    unit = MERC_UNITS.get(unit_key)
    if not unit or unit["seller"] != str(player.get("house_name") or ""):
        return json_error("not_allowed_to_sell_unit", 403)
    if not (1 <= count <= 5000 and 0 <= price <= 1000000000 and 1 <= days <= 60):
        return json_error("invalid_offer")
    async with request.app["db"].acquire() as conn:
        await _ensure_merc_tables(conn)
        open_n = await conn.fetchval("SELECT COUNT(*) FROM merc_offers WHERE seller_house_id=$1 AND status='open'", player["house_id"])
        if int(open_n or 0) >= 10:
            return json_error("too_many_open_offers", 409)
        oid = await conn.fetchval(
            "INSERT INTO merc_offers (seller_house_id, seller_player_id, unit_key, unit_count, price_coins, days) "
            "VALUES ($1,$2,$3,$4,$5,$6) RETURNING id",
            player["house_id"], player["id"], unit_key, count, price, days)
    return web.json_response({"ok": True, "offer_id": int(oid)})


async def merc_hire_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    try:
        oid = int(request.match_info["offer_id"])
    except (ValueError, TypeError):
        return json_error("invalid_offer")
    async with request.app["db"].acquire() as conn:
        await _ensure_merc_tables(conn)
        async with conn.transaction():
            o = await conn.fetchrow("SELECT * FROM merc_offers WHERE id=$1 FOR UPDATE", oid)
            if not o:
                return json_error("offer_not_found", 404)
            if o["status"] != "open":
                return json_error("offer_not_open", 409)
            if int(o["seller_house_id"]) == int(player["house_id"]):
                return json_error("cannot_hire_own_offer", 409)
            err = await _merc_pay(conn, player["house_id"], o["seller_house_id"], int(o["price_coins"]))
            if err:
                return json_error(err, 409)
            await conn.execute(
                "UPDATE merc_offers SET status='hired', buyer_house_id=$1, buyer_player_id=$2, hired_at=NOW(), "
                "ends_at=NOW() + make_interval(days => $3) WHERE id=$4",
                player["house_id"], player["id"], int(o["days"]), oid)
    return web.json_response({"ok": True})


async def merc_offer_cancel_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        oid = int(request.match_info["offer_id"])
    except (ValueError, TypeError):
        return json_error("invalid_offer")
    async with request.app["db"].acquire() as conn:
        await _ensure_merc_tables(conn)
        res = await conn.execute(
            "UPDATE merc_offers SET status='cancelled' WHERE id=$1 AND seller_house_id=$2 AND status='open'",
            oid, player.get("house_id"))
    if res.endswith(" 0"):
        return json_error("offer_not_found_or_not_open", 404)
    return web.json_response({"ok": True})


SEA_PORTS = {
    'وینترفل': (26, 6),
    'کارهولد': (28, 2),
    'باروتون': (33, 4),
    'لست هرت': (34, 3),
    'ایری': (32, 30),
    'رانستون': (30, 40),
    'هارتس هوم': (34, 38),
    'پایک': (8, 22),
    'ده برج': (7, 25),
    'گریت ویک': (6, 24),
    'بلک\u200cتاید': (9, 30),
    'ریوران': (15, 36),
    'تویینز': (16, 30),
    'استون هِج': (14, 50),
    'ریون\u200cتری هال': (12, 38),
    'کسترلی راک': (10, 45),
    'کراکهال': (12, 47),
    'گلدن توث': (11, 44),
    'کینگزلندینگ': (30, 58),
    'کلاو آیل': (36, 52),
    'دریفت\u200cمارک': (40, 60),
    'دانسکندیل': (33, 62),
    'استورمزاند': (38, 68),
    'نایت\u200cسانگ': (36, 66),
    'فل\u200cوود هال': (35, 70),
    'استون\u200cهلم': (36, 64),
    'های\u200cگاردن': (12, 70),
    'آربور': (5, 78),
    'اولدتاون': (10, 80),
    'هورن هیل': (16, 75),
    'سان\u200cاسپیر': (40, 100),
    'استارفال': (30, 98),
    'یرونوود': (25, 98),
    'گادزگریس': (35, 97),
    'اسکای\u200cریچ': (28, 95),
    'براووس': (70, 18),
    'پنتوس': (68, 42),
    'تایروش': (72, 62),
    'لیس': (76, 70),
    'میر': (62, 78),
    'ولانتیس': (95, 105),
    'سنگ\u200cهای پله': (60, 55),
}

SEA_SHIPS = {
    "transport": {"label": "کشتی ترابری", "cap": 150, "speed": 1.0},
    "cog": {"label": "کوگ تجاری", "cap": 300, "speed": 0.9},
    "merchant_galley": {"label": "گالی بازرگانی", "cap": 450, "speed": 1.1},
    "great_cog": {"label": "کوگ بزرگ", "cap": 800, "speed": 0.75},
}
SEA_PLAIN = {"چوب": "wood", "سنگ": "stone", "آهن": "iron", "غذا": "food", "اسب جنگی": "warhorses"}
SEA_SPECIAL = {"خز": "fur", "پشم": "wool", "شراب": "wine", "ادویه": "spice", "نمک": "salt", "آهن سیاه": "blackIron"}
SEA_BASE = {"چوب": 4, "سنگ": 5, "آهن": 9, "غذا": 3, "اسب جنگی": 60, "خز": 25, "پشم": 14,
            "شراب": 22, "ادویه": 28, "نمک": 12, "آهن سیاه": 40}
SEA_ESSOS = {"براووس", "پنتوس", "تایروش", "لیس", "میر", "ولانتیس", "سنگ‌های پله"}
# DODESSGOODS
ESSOS_GOODS_FA = {"ابریشم": "silk", "شیشه": "glass", "چرم": "leather", "فولاد": "steel",
                  "عاج": "ivory", "روغن زیتون": "oil", "رنگ‌دانه": "dye"}
ESSOS_GOOD_KEYS = ("silk", "glass", "leather", "steel", "ivory", "oil", "dye")
_ESSOS_CITY_GOOD = {"لیس": "silk", "میر": "glass", "دوتراکی": "leather", "براووس": "steel",
                    "ولانتیس": "ivory", "پنتوس": "oil", "تایروش": "dye"}
_ESSOS_HOUSE_REGION = {}
for _c, _g in _ESSOS_CITY_GOOD.items():
    _ESSOS_HOUSE_REGION[_c] = "essos_" + _g
    _ESSOS_HOUSE_REGION["شهر" + _c] = "essos_" + _g
_ESSOS_GOOD_BY_REGION = {"essos_" + g: g for g in _ESSOS_CITY_GOOD.values()}


SEA_SPECIAL.update(ESSOS_GOODS_FA)
SEA_BASE.update({"ابریشم": 45, "شیشه": 38, "چرم": 18, "فولاد": 55, "عاج": 50, "روغن زیتون": 20, "رنگ‌دانه": 32})
SEA_DEMAND = {
    "براووس": {"آهن": 1.5, "چوب": 1.4, "غذا": 1.3},
    "پنتوس": {"غذا": 1.4, "پشم": 1.3, "اسب جنگی": 1.2},
    "ولانتیس": {"آهن": 1.3, "نمک": 1.4, "غذا": 1.2},
    "لیس": {"ادویه": 1.1, "آهن": 1.2, "نمک": 1.2},
    "میر": {"خز": 1.4, "آهن": 1.3, "چوب": 1.2},
    "تایروش": {"چوب": 1.3, "غذا": 1.2, "پشم": 1.2},
    "سنگ‌های پله": {"غذا": 1.6, "شراب": 1.5, "آهن": 1.3},
}
_SEA_READY = False


def _sea_dist(a, b):
    pa, pb = SEA_PORTS.get(a), SEA_PORTS.get(b)
    if not pa or not pb:
        return None
    return ((pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2) ** 0.5


def _sea_stock(res, item):
    if item in SEA_SPECIAL:
        return max(0, int((res.get("specialGoods") or {}).get(SEA_SPECIAL[item], 0) or 0))
    return max(0, int(res.get(SEA_PLAIN[item], 0) or 0))


async def _ensure_sea_tables(conn):
    global _SEA_READY
    if _SEA_READY:
        return
    await conn.execute("""CREATE TABLE IF NOT EXISTS house_army_snapshots (
        house_id BIGINT PRIMARY KEY, snapshot JSONB NOT NULL, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
    await conn.execute("""CREATE TABLE IF NOT EXISTS sea_voyages (
        id BIGSERIAL PRIMARY KEY,
        house_id BIGINT NOT NULL,
        player_id BIGINT,
        dest_house_id BIGINT NOT NULL,
        dest_name VARCHAR(120) NOT NULL,
        ships JSONB NOT NULL,
        cargo JSONB NOT NULL,
        distance DOUBLE PRECISION NOT NULL,
        departed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        arrive_at TIMESTAMPTZ NOT NULL,
        return_at TIMESTAMPTZ NOT NULL,
        raided BOOLEAN NOT NULL DEFAULT FALSE,
        loss_pct INTEGER NOT NULL DEFAULT 0,
        proceeds BIGINT NOT NULL DEFAULT 0,
        status VARCHAR(12) NOT NULL DEFAULT 'sailing')""")
    await conn.execute("CREATE INDEX IF NOT EXISTS sea_voyages_idx ON sea_voyages (house_id, status, return_at)")
    _SEA_READY = True


async def _sea_adjust(conn, house_id, coins_delta, goods_delta):
    import json
    r = await conn.fetchrow("SELECT game_state, resources FROM houses WHERE id=$1 FOR UPDATE", int(house_id))
    if not r:
        return "house_not_found"
    st = _json_object(r["game_state"])
    stored = _json_object(r["resources"])
    res = _canonical_house_resources(stored, st.get("resources"))
    for item, d in goods_delta.items():
        if d < 0 and _sea_stock(res, item) < -d:
            return "not_enough_" + item
    if coins_delta < 0 and int(res.get("coins", 0) or 0) < -coins_delta:
        return "not_enough_coins"
    res["coins"] = max(0, int(res.get("coins", 0) or 0)) + coins_delta
    for item, d in goods_delta.items():
        if item in SEA_SPECIAL:
            sp = res.setdefault("specialGoods", {})
            sp[SEA_SPECIAL[item]] = _sea_stock(res, item) + d
        else:
            res[SEA_PLAIN[item]] = _sea_stock(res, item) + d
    st["resources"] = res
    for key in ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses"):
        if key in res:
            stored[key] = res[key]
    sp = res.get("specialGoods") or {}
    for source, target in (("fur", "fur"), ("wool", "wool"), ("wine", "wine"), ("spice", "spice"),
                           ("salt", "salt"), ("blackIron", "black_iron")):
        if source in sp:
            stored[target] = sp[source]
    await conn.execute(
        "UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
        json.dumps(st, ensure_ascii=False), json.dumps(stored, ensure_ascii=False), int(house_id))
    return None


def _sea_view(v, now):
    if v["status"] == "claimed":
        phase = "claimed"
    elif now >= v["return_at"]:
        phase = "docked"
    elif now >= v["arrive_at"]:
        phase = "returning"
    else:
        phase = "outbound"
    secs = max(0, int((v["return_at"] - now).total_seconds()))
    return {"id": int(v["id"]), "dest": v["dest_name"], "phase": phase, "hours_left": (secs + 3599) // 3600,
            "ships": v["ships"] if isinstance(v["ships"], dict) else json.loads(v["ships"]),
            "cargo": v["cargo"] if isinstance(v["cargo"], dict) else json.loads(v["cargo"]),
            "proceeds": int(v["proceeds"]) if phase in ("docked", "claimed") else None,
            "raided": bool(v["raided"]) if phase in ("docked", "claimed") else None,
            "loss_pct": int(v["loss_pct"]) if phase in ("docked", "claimed") else None}


async def sea_overview_handler(request):
    import json
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    hid = int(player["house_id"])
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    async with request.app["db"].acquire() as conn:
        await _ensure_sea_tables(conn)
        me = await conn.fetchrow("SELECT castle, game_state, resources FROM houses WHERE id=$1", hid)
        houses = await conn.fetch("SELECT id, name, castle FROM houses WHERE id <> $1 ORDER BY id", hid)
        snap = await conn.fetchval("SELECT snapshot FROM house_army_snapshots WHERE house_id=$1", hid)
        voy = await conn.fetch("SELECT * FROM sea_voyages WHERE house_id=$1 AND status <> 'claimed' OR (house_id=$1 AND departed_at > NOW() - interval '3 days') ORDER BY id DESC LIMIT 30", hid)
        busy = await conn.fetch("SELECT ships FROM sea_voyages WHERE house_id=$1 AND status='sailing' AND return_at > NOW()", hid)
        fleet = await _house_fleet(conn, hid, snap)
    my_castle = me["castle"] if me else None
    ports = []
    for h in houses:
        d = _sea_dist(my_castle, h["castle"])
        if d is None:
            continue
        ports.append({"house_id": int(h["id"]), "name": h["name"], "castle": h["castle"], "essos": h["castle"] in SEA_ESSOS,
                      "hours": max(1, int(round(d * 0.25)))})
    used = {}
    for b in busy:
        sh = b["ships"] if isinstance(b["ships"], dict) else json.loads(b["ships"])
        for k, n in sh.items():
            used[k] = used.get(k, 0) + int(n)
    ships = [{"key": k, "label": v["label"], "cap": v["cap"], "speed": v["speed"],
              "available": max(0, int(fleet.get(k, 0) or 0) - used.get(k, 0))} for k, v in SEA_SHIPS.items()]
    st = _json_object(me["game_state"]) if me else {}
    res = _canonical_house_resources(_json_object(me["resources"]) if me else {}, st.get("resources"))
    goods = [{"name": n, "stock": _sea_stock(res, n), "price": SEA_BASE[n]} for n in SEA_BASE]
    return web.json_response({"ok": True, "can_sail": my_castle in SEA_PORTS, "ports": ports, "ships": ships, "goods": goods,
                              "voyages": [_sea_view(v, now) for v in voy]})


async def sea_voyage_create_handler(request):
    import json
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    hid = int(player["house_id"])
    try:
        data = await request.json()
        dest_id = int(data.get("dest_house_id", 0))
        ships_in = data.get("ships") or {}
        cargo_in = data.get("cargo") or {}
        ships = {str(k): int(v) for k, v in ships_in.items() if int(v) > 0}
        cargo = {str(k): int(v) for k, v in cargo_in.items() if int(v) > 0}
    except (ValueError, TypeError, AttributeError):
        return json_error("invalid_voyage")
    if not ships or not cargo or dest_id <= 0 or dest_id == hid:
        return json_error("invalid_voyage")
    if any(k not in SEA_SHIPS or n > 1000 for k, n in ships.items()) or any(k not in SEA_BASE or n > 100000000 for k, n in cargo.items()):
        return json_error("invalid_voyage")
    capacity = sum(SEA_SHIPS[k]["cap"] * n for k, n in ships.items())
    if sum(cargo.values()) > capacity:
        return json_error("cargo_exceeds_capacity", 409)
    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)
    async with request.app["db"].acquire() as conn:
        await _ensure_sea_tables(conn)
        async with conn.transaction():
            await conn.execute("SELECT pg_advisory_xact_lock(739201903, $1)", hid)
            me = await conn.fetchrow("SELECT castle FROM houses WHERE id=$1", hid)
            dest = await conn.fetchrow("SELECT id, name, castle FROM houses WHERE id=$1", dest_id)
            if not me or not dest:
                return json_error("house_not_found", 404)
            dist = _sea_dist(me["castle"], dest["castle"])
            if dist is None:
                return json_error("no_sea_route", 409)
            snap = await conn.fetchval("SELECT snapshot FROM house_army_snapshots WHERE house_id=$1", hid)
            fleet = await _house_fleet(conn, hid, snap)
            busy = await conn.fetch("SELECT ships FROM sea_voyages WHERE house_id=$1 AND status='sailing' AND return_at > NOW()", hid)
            used = {}
            for b in busy:
                sh = b["ships"] if isinstance(b["ships"], dict) else json.loads(b["ships"])
                for k, n in sh.items():
                    used[k] = used.get(k, 0) + int(n)
            for k, n in ships.items():
                if n > max(0, int(fleet.get(k, 0) or 0) - used.get(k, 0)):
                    return json_error("not_enough_ships", 409)
            err = await _sea_adjust(conn, hid, 0, {k: -n for k, n in cargo.items()})
            if err:
                return json_error(err, 409)
            slowest = min(SEA_SHIPS[k]["speed"] for k in ships)
            hours = max(1, int(round(dist * 0.25 / slowest)))
            buffs = await _house_hero_buffs(conn, hid)
            profit = max(-0.5, min(1.0, float(buffs.get("trade_profit", 0) or 0)))
            exch = max(-0.5, min(1.0, float(buffs.get("exchange_cost", 0) or 0)))
            essos = dest["castle"] in SEA_ESSOS
            dem = SEA_DEMAND.get(dest["castle"], {})
            gross = sum(n * SEA_BASE[i] * dem.get(i, 1.1 if essos else 1.0) for i, n in cargo.items())
            fee = max(0.0, 0.08 * (1 + exch))
            chance = min(0.18, 0.04 + dist * 0.001) + (0.08 if dest["castle"] == "سنگ‌های پله" else 0.0)
            raided = random.random() < chance
            loss = random.randint(30, 60) if raided else 0
            proceeds = int(gross * (1 + profit - fee) * (100 - loss) / 100)
            vid = await conn.fetchval(
                "INSERT INTO sea_voyages (house_id, player_id, dest_house_id, dest_name, ships, cargo, distance, arrive_at, return_at, raided, loss_pct, proceeds) "
                "VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,$7,$8,$9,$10,$11,$12) RETURNING id",
                hid, player["id"], dest_id, dest["name"], json.dumps(ships), json.dumps(cargo, ensure_ascii=False), dist,
                now + timedelta(hours=hours), now + timedelta(hours=2 * hours), raided, loss, max(0, proceeds))
    return web.json_response({"ok": True, "voyage_id": int(vid), "hours_one_way": hours})


async def sea_voyage_claim_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        vid = int(request.match_info["voyage_id"])
    except (ValueError, TypeError):
        return json_error("invalid_voyage")
    async with request.app["db"].acquire() as conn:
        await _ensure_sea_tables(conn)
        async with conn.transaction():
            v = await conn.fetchrow("SELECT * FROM sea_voyages WHERE id=$1 FOR UPDATE", vid)
            if not v or int(v["house_id"]) != int(player.get("house_id") or 0):
                return json_error("voyage_not_found", 404)
            if v["status"] != "sailing":
                return json_error("already_claimed", 409)
            from datetime import datetime, timezone
            if datetime.now(timezone.utc) < v["return_at"]:
                return json_error("ships_not_back_yet", 409)
            err = await _sea_adjust(conn, v["house_id"], int(v["proceeds"]), {})
            if err:
                return json_error(err, 409)
            await conn.execute("UPDATE sea_voyages SET status='claimed' WHERE id=$1", vid)
    return web.json_response({"ok": True, "proceeds": int(v["proceeds"]), "raided": bool(v["raided"]), "loss_pct": int(v["loss_pct"])})


ARMY_ENFORCE = False
SMITH_COSTS = {
    "sword": {"iron": 3, "wood": 4, "coins": 15}, "spear": {"iron": 1, "wood": 6, "coins": 8},
    "bow": {"iron": 1, "wood": 6, "coins": 10}, "short": {"iron": 1, "wood": 6, "coins": 6},
    "long": {"iron": 2, "wood": 10, "coins": 10}, "axe": {"iron": 4, "wood": 5, "coins": 18},
    "mace": {"iron": 5, "wood": 4, "coins": 20}, "daggers": {"iron": 3, "wood": 2, "coins": 14},
    "crossbow": {"iron": 2, "wood": 8, "coins": 16},
}
SHIP_COSTS = {
    "black_wind": {"blackIron": 200, "wood": 400, "iron": 60, "coins": 1500},
    "sea_bitch": {"blackIron": 300, "wood": 600, "iron": 90, "coins": 2500},
    "great_kraken": {"blackIron": 500, "wood": 1000, "iron": 150, "coins": 4500},
    "iron_victory": {"blackIron": 800, "wood": 1600, "iron": 240, "coins": 7500},
    "silence": {"blackIron": 1500, "wood": 3000, "iron": 450, "coins": 15000},
    "transport": {"wood": 200, "iron": 20, "coins": 80},
    "cog": {"wood": 400, "iron": 40, "coins": 180},
    "merchant_galley": {"wood": 600, "iron": 70, "coins": 320},
    "great_cog": {"wood": 1000, "iron": 120, "coins": 600},
}
_ARMY_AUDIT_READY = False


async def _ensure_army_audit(conn):
    global _ARMY_AUDIT_READY
    if _ARMY_AUDIT_READY:
        return
    await conn.execute("""CREATE TABLE IF NOT EXISTS army_audit (
        id BIGSERIAL PRIMARY KEY, house_id BIGINT NOT NULL, player_id BIGINT,
        issues JSONB NOT NULL, enforced BOOLEAN NOT NULL DEFAULT FALSE,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")
    _ARMY_AUDIT_READY = True


SIEGE_COSTS = {"battering_ram": {"wood": 150, "iron": 20, "coins": 50}, "ladder": {"wood": 5, "coins": 20},  # DODV52
               "catapult": {"wood": 100, "iron": 40, "coins": 120}, "siege_tower": {"wood": 450, "iron": 60, "coins": 180},
               "ballista": {"wood": 350, "iron": 80, "coins": 200}, "trebuchet": {"wood": 450, "iron": 100, "coins": 300}}


def _army_payment_issues(old_state, new_resources, new_as):
    old_as = old_state.get("army_state")
    if not isinstance(old_as, dict):
        return []

    def cnt(v):
        if isinstance(v, dict):
            v = v.get("count", 0)
        try:
            return max(0, int(v or 0))
        except (TypeError, ValueError):
            return 0

    def specs(a):
        c = {}
        for t in (a.get("troops") or []):
            if isinstance(t, dict):
                k = (t.get("category"), t.get("weaponId"), t.get("shieldId") or "none")
                c[k] = c.get(k, 0) + cnt(t.get("count"))
        for x in (a.get("trainQueue") or []):
            if isinstance(x, dict):
                k = (x.get("cat"), x.get("w"), x.get("s") or "none")
                c[k] = c.get(k, 0) + cnt(x.get("q"))
        return c
    o, n = specs(old_as), specs(new_as)
    used = {}
    for k, v in n.items():
        add = v - o.get(k, 0)
        if add > 0:
            for it in (k[1], k[2]):
                if it in SMITH_COSTS:
                    used[it] = used.get(it, 0) + add
    oe, ne = old_as.get("equipment") or {}, new_as.get("equipment") or {}
    need = {}

    def addneed(cost, times):
        for r, c in cost.items():
            need[r] = need.get(r, 0) + c * times
    for k in SMITH_COSTS:
        crafted = cnt(ne.get(k)) - cnt(oe.get(k)) + used.get(k, 0)
        if crafted > 0:
            addneed(SMITH_COSTS[k], crafted)
    of, nf = old_as.get("fleet") or {}, new_as.get("fleet") or {}
    issues = []
    for k, cost in SHIP_COSTS.items():
        built = cnt(nf.get(k)) - cnt(of.get(k))
        if built > 0:
            addneed(cost, built)
    _os, _ns = old_as.get("siegeEquipment") or {}, new_as.get("siegeEquipment") or {}
    for k, cost in SIEGE_COSTS.items():
        built = cnt(_ns.get(k)) - cnt(_os.get(k))
        if built > 0:
            addneed(cost, built)
    if cnt(nf.get("silence")) > 1:
        issues.append("بیش از یک کشتی سکوت")

    def have(res, r):
        if r == "blackIron":
            return int(((res or {}).get("specialGoods") or {}).get("blackIron", 0) or 0)
        return int((res or {}).get(r, 0) or 0)
    old_res = old_state.get("resources") or {}
    for r, req in need.items():
        spent = have(old_res, r) - have(new_resources, r)
        if spent < req:
            issues.append("%s: لازم %d، کسر‌شده %d" % (r, req, max(0, spent)))
    return issues


async def admin_army_audit_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        limit = max(1, min(200, int(request.query.get("limit", "50"))))
    except ValueError:
        limit = 50
    async with request.app["db"].acquire() as conn:
        await _ensure_army_audit(conn)
        rows = await conn.fetch(
            "SELECT a.id, a.house_id, h.name AS house_name, a.issues, a.enforced, a.created_at "
            "FROM army_audit a LEFT JOIN houses h ON h.id=a.house_id ORDER BY a.id DESC LIMIT $1", limit)
    items = [{"id": int(r["id"]), "house": r["house_name"], "issues": r["issues"] if isinstance(r["issues"], list) else json.loads(r["issues"]),
              "enforced": bool(r["enforced"]), "at": r["created_at"].isoformat()} for r in rows]
    return web.json_response({"ok": True, "mode": "enforce" if ARMY_ENFORCE else "monitor", "items": items})


async def trade_contract_create_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("player_has_no_house", 403)
    try:
        data = await request.json()
        recipient_house_id = int(data.get("recipient_house_id", 0))
        offered_item = str(data.get("offered_item", "")).strip()
        offered_quantity = int(data.get("offered_quantity", 0))
        requested_item = str(data.get("requested_item", "")).strip()
        requested_quantity = int(data.get("requested_quantity", 0))
        duration_years = int(data.get("duration_years", 0))
        penalty_coins = int(data.get("penalty_coins", 0))
    except Exception:
        return json_error("invalid_contract")
    if recipient_house_id <= 0 or recipient_house_id == int(player["house_id"]):
        return json_error("invalid_recipient_house")
    if offered_item not in TRADE_CONTRACT_GOODS or requested_item not in TRADE_CONTRACT_GOODS or offered_item == requested_item:
        return json_error("invalid_contract_item")
    if not (1 <= offered_quantity <= 1000000000 and 1 <= requested_quantity <= 1000000000):
        return json_error("invalid_contract_quantity")
    if not (1 <= duration_years <= 100 and 0 <= penalty_coins <= 1000000000000):
        return json_error("invalid_contract_terms")
    async with request.app["db"].acquire() as conn:
        exists = await conn.fetchval("SELECT EXISTS(SELECT 1 FROM houses WHERE id = $1)", recipient_house_id)
        if not exists:
            return json_error("recipient_house_not_found", 404)
        row = await conn.fetchrow("""
            INSERT INTO trade_contracts
                (proposer_player_id, proposer_house_id, recipient_house_id,
                 offered_item, offered_quantity, requested_item, requested_quantity,
                 duration_years, penalty_coins)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) RETURNING id
        """, player["id"], player["house_id"], recipient_house_id, offered_item,
             offered_quantity, requested_item, requested_quantity, duration_years, penalty_coins)
    return web.json_response({"ok": True, "contract_id": int(row["id"])})


async def trade_contract_respond_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("player_has_no_house", 403)
    try:
        contract_id = int(request.match_info["contract_id"])
        data = await request.json()
        decision = str(data.get("decision", "")).strip().lower()
    except Exception:
        return json_error("invalid_response")
    if decision not in ("accept", "reject"):
        return json_error("invalid_decision")
    status = "accepted" if decision == "accept" else "rejected"
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("""
                SELECT id, recipient_house_id, status, duration_years FROM trade_contracts
                WHERE id = $1 FOR UPDATE
            """, contract_id)
            if not row or int(row["recipient_house_id"]) != int(player["house_id"]):
                return json_error("contract_not_found_or_not_for_house", 404)
            if row["status"] != "pending":
                return json_error("contract_already_answered", 409)
            clock = await read_game_clock(conn)
            current_year = int((clock or {}).get("game_year") or 129)
            await conn.execute("""
                UPDATE trade_contracts SET status = $1, recipient_player_id = $2,
                    responded_at = NOW(),
                    start_year = CASE WHEN $1='accepted' THEN $4 ELSE start_year END,
                    end_year = CASE WHEN $1='accepted' THEN $4 + duration_years ELSE end_year END,
                    last_settled_year = CASE WHEN $1='accepted' THEN $4 ELSE last_settled_year END
                WHERE id = $3
            """, status, player["id"], contract_id, current_year)
    return web.json_response({"ok": True, "status": status})




async def player_spy_rank(conn, player):  # DODV71
    """Resolve espionage access from current court appointments, never client claims."""
    def _parts(v):
        out = set()
        for p in str(v or "").replace("\u200c", " ").split("|"):
            p = " ".join(p.lower().split())
            if p:
                out.add(p)
        return out
    mine = _parts(player["username"])
    try:
        chars = await conn.fetch("SELECT character_name FROM character_profiles WHERE owner_player_id = $1", player["id"])
    except Exception:
        chars = []
    for c in chars:
        mine |= _parts(c["character_name"])
    rows = await conn.fetch("SELECT post_key, appointee_name FROM court_appointments WHERE post_key IN ('whispers', 'spymaster')")
    keys = {r["post_key"] for r in rows if _parts(r["appointee_name"]) & mine}
    return "spymaster" if "whispers" in keys else ("house_spy" if "spymaster" in keys else None)


async def espionage_overview_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        rank = await player_spy_rank(conn, player)
        if not rank:
            return json_error("forbidden", 403)
        targets = await conn.fetch(
            """
            SELECT castle_name, level, last_attempt_date
            FROM spy_infiltration
            ORDER BY castle_name
            """
        )
        letters = await conn.fetch(
            """
            SELECT * FROM (
                SELECT DISTINCT ON (l.id)
                       l.id, l.subject, l.created_at,
                       sender.username AS sender_name,
                       recipient.username AS recipient_name
                FROM spy_tracked_letters t
                JOIN game_letters l ON l.id = t.letter_id
                JOIN players sender ON sender.id = l.sender_player_id
                JOIN players recipient ON recipient.id = l.recipient_player_id
                WHERE l.is_anonymous = FALSE
                ORDER BY l.id, t.detected_at DESC
            ) tracked
            ORDER BY created_at DESC
            LIMIT 100
            """
        )
        castles = await conn.fetch(
            """
            SELECT DISTINCT castle_name FROM (
                SELECT NULLIF(trim(castle), '') AS castle_name FROM houses
                UNION
                SELECT NULLIF(trim(castle_name), '') AS castle_name FROM players
            ) c WHERE castle_name IS NOT NULL
            ORDER BY castle_name
            """
        )
    return web.json_response({
        "ok": True,
        "rank": rank,
        "targets": [
            {"castle_name": row["castle_name"], "level": row["level"],
             "last_attempt_date": row["last_attempt_date"].isoformat() if row["last_attempt_date"] else None}
            for row in targets
        ],
        "castles": [row["castle_name"] for row in castles],
        "tracked_letters": [
            {"id": row["id"], "subject": row["subject"],
             "sender_name": row["sender_name"], "recipient_name": row["recipient_name"],
             "created_at": row["created_at"].isoformat()}
            for row in letters
        ],
    })


async def espionage_infiltrate_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
        castle_name = str(data.get("castle_name") or "").strip()
    except Exception:
        return json_error("invalid_request")
    if not castle_name or len(castle_name) > 150:
        return json_error("invalid_castle_name")
    async with request.app["db"].acquire() as conn:
        rank = await player_spy_rank(conn, player)
        if not rank:  # DODV72
            return json_error("forbidden", 403)
        async with conn.transaction():
            target = await conn.fetchrow(
                """
                SELECT castle_name FROM (
                    SELECT NULLIF(trim(castle), '') AS castle_name FROM houses
                    UNION
                    SELECT NULLIF(trim(castle_name), '') AS castle_name FROM players
                ) c WHERE lower(castle_name) = lower($1)
                LIMIT 1
                """,
                castle_name,
            )
            if not target:
                return json_error("castle_not_found", 404)
            canonical = target["castle_name"]
            row = await conn.fetchrow(
                """
                INSERT INTO spy_infiltration (castle_name, level, last_attempt_date, updated_at)
                VALUES ($1, 0, NULL, NOW())
                ON CONFLICT (castle_name) DO UPDATE SET castle_name = EXCLUDED.castle_name
                RETURNING level, last_attempt_date
                """,
                canonical,
            )
            await _spy_tables(conn)  # DODV73: روزی فقط یک نفوذ برای هر جاسوس، روی یک قلعه
            _got = await conn.fetchval(
                "INSERT INTO spy_op_log (player_id, op, castle) SELECT $1, 'infiltrate', $2 "
                "WHERE NOT EXISTS (SELECT 1 FROM spy_op_log WHERE player_id=$1 AND op='infiltrate' AND day=CURRENT_DATE) RETURNING 1",
                player["id"], canonical)
            if not _got:
                return json_error("attempt_already_used_today", 409)
            success = random.random() < 0.35
            new_level = min(100, int(row["level"]) + (10 if success else 0))
            await conn.execute(
                """
                UPDATE spy_infiltration
                SET level=$2, last_attempt_date=CURRENT_DATE, updated_at=NOW()
                WHERE castle_name=$1
                """,
                canonical, new_level,
            )
    return web.json_response({
        "ok": True, "success": success, "level": new_level,
        "message": "نفوذ افزایش یافت." if success else "تلاش امروز نتیجه نداد.",
    })


SPY_MIN = {"letters": 10, "army": 20, "fleet": 30}  # DODV69


async def _spy_tables(conn):  # DODV69
    await conn.execute("""CREATE TABLE IF NOT EXISTS spy_op_log (
        player_id BIGINT NOT NULL, op VARCHAR(20) NOT NULL, castle VARCHAR(150) NOT NULL,
        day DATE NOT NULL DEFAULT CURRENT_DATE, PRIMARY KEY (player_id, op, castle, day))""")
    await conn.execute("""CREATE TABLE IF NOT EXISTS spy_dossiers (
        id BIGSERIAL PRIMARY KEY, player_id BIGINT NOT NULL, op VARCHAR(20) NOT NULL, castle VARCHAR(150) NOT NULL,
        title VARCHAR(200) NOT NULL, lines JSONB NOT NULL DEFAULT '[]'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""")


def _spy_chance(op, level):  # DODV69
    if op == "cleanse":
        return 70
    return min(95, 50 + int(round(int(level) * 0.45)))


async def spy_ops_handler(request):  # DODV69
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        rank = await player_spy_rank(conn, player)
        if not rank:
            return json_error("forbidden", 403)
        await _spy_tables(conn)
        today = await conn.fetchval("SELECT CURRENT_DATE")
        used = await conn.fetch("SELECT op, castle FROM spy_op_log WHERE player_id=$1 AND day=CURRENT_DATE", player["id"])
        dossiers = await conn.fetch(
            "SELECT id, op, castle, title, lines, created_at FROM spy_dossiers WHERE player_id=$1 ORDER BY id DESC LIMIT 40",
            player["id"])
        own = (player.get("castle_name") or "").strip()
        if not own and player.get("house_id"):
            own = (await conn.fetchval("SELECT castle FROM houses WHERE id=$1", player["house_id"]) or "").strip()
    out = []
    for d in dossiers:
        ln = d["lines"]
        if isinstance(ln, str):
            try:
                ln = json.loads(ln)
            except Exception:
                ln = []
        out.append({"id": int(d["id"]), "op": d["op"], "castle": d["castle"], "title": d["title"],
                    "lines": ln, "created_at": d["created_at"].isoformat()})
    return web.json_response({
        "ok": True, "rank": rank, "today": today.isoformat(), "own_castle": own,
        "used": [[u["op"], u["castle"]] for u in used], "dossiers": out, "min": SPY_MIN,
    })


async def spy_run_handler(request):  # DODV69
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
        op = str(data.get("op") or "").strip()
        castle_in = str(data.get("castle_name") or "").strip()
    except Exception:
        return json_error("invalid_request")
    if op not in ("letters", "army", "fleet", "cleanse") or len(castle_in) > 150:
        return json_error("invalid_op")
    async with request.app["db"].acquire() as conn:
        rank = await player_spy_rank(conn, player)
        if not rank:
            return json_error("forbidden", 403)
        await _spy_tables(conn)
        if op == "cleanse":
            castle_in = (player.get("castle_name") or "").strip()
            if not castle_in and player.get("house_id"):
                castle_in = (await conn.fetchval("SELECT castle FROM houses WHERE id=$1", player["house_id"]) or "").strip()
            if not castle_in:
                return json_error("no_own_castle", 409)
        target = await conn.fetchrow(
            """SELECT castle_name FROM (
                   SELECT NULLIF(trim(castle), '') AS castle_name FROM houses
                   UNION SELECT NULLIF(trim(castle_name), '') AS castle_name FROM players
               ) c WHERE lower(castle_name) = lower($1) LIMIT 1""", castle_in)
        if not target:
            return json_error("castle_not_found", 404)
        castle = target["castle_name"]
        level = int(await conn.fetchval("SELECT level FROM spy_infiltration WHERE lower(castle_name)=lower($1)", castle) or 0)
        if op in SPY_MIN and level < SPY_MIN[op]:
            return web.json_response({"ok": False, "error": "need_infiltration", "need": SPY_MIN[op], "level": level}, status=409)
        if op == "cleanse" and level <= 0:
            return web.json_response({"ok": False, "error": "nothing_to_cleanse"}, status=409)
        got = await conn.fetchval(
            "INSERT INTO spy_op_log (player_id, op, castle) VALUES ($1,$2,$3) ON CONFLICT DO NOTHING RETURNING 1",
            player["id"], op, castle)
        if not got:
            return json_error("attempt_already_used_today", 409)
        success = random.random() * 100 < _spy_chance(op, level)
        lines, title, new_level = [], "", level
        if op == "cleanse":
            title = "پاکسازی دربار"
            if success:
                new_level = max(0, level - 15)
                await conn.execute("UPDATE spy_infiltration SET level=$2, updated_at=NOW() WHERE lower(castle_name)=lower($1)", castle, new_level)
                lines = ["چند خدمتکار مشکوک بازجویی شدند.", "سطح نفوذ بیگانگان در قلعه‌ی شما کاهش یافت."]
            else:
                lines = ["بازجویی‌ها به جایی نرسید؛ نفوذی‌ها هنوز در قلعه‌اند."]
        elif success:
            err = (100 - level) / 200.0
            fz = lambda n: max(0, int(round(n * random.uniform(1 - err, 1 + err) / 10.0)) * 10)
            if op == "letters":
                title = "شنود پیک‌ها"
                n = int(await conn.fetchval(
                    "SELECT COUNT(*) FROM spy_tracked_letters WHERE lower(target_castle)=lower($1) AND detected_at > NOW() - interval '7 days'", castle) or 0)
                lines = ["در هفته‌ی گذشته %d نامه از این قلعه ردگیری شده است." % n]
            elif op == "army":
                title = "شمارش سپاه"
                hid = await conn.fetchval("SELECT id FROM houses WHERE lower(trim(castle))=lower($1) ORDER BY id LIMIT 1", castle)
                snap = await conn.fetchval("SELECT snapshot FROM house_army_snapshots WHERE house_id=$1", hid) if hid else None
                if isinstance(snap, str):
                    try:
                        snap = json.loads(snap)
                    except Exception:
                        snap = None
                troops = (snap or {}).get("troops") or []
                names = {"inf": "پیاده", "cav": "سوار", "arc": "کماندار", "siege": "محاصره"}
                total, cats = 0, {}
                for t in troops:
                    c = int(t.get("count") or 0)
                    total += c
                    k = str(t.get("category") or "")
                    cats[k] = cats.get(k, 0) + c
                if total <= 0:
                    lines = ["نشانی از سپاه آماده‌ای در این قلعه نیافتید."]
                else:
                    lines = ["شمار تقریبی سپاه: حدود %d نفر" % fz(total)]
                    for k, v in cats.items():
                        if v > 0:
                            lines.append("%s: حدود %d" % (names.get(k, "سایر"), fz(v)))
            else:
                title = "ردگیری کاروان‌های دریایی"
                hid = await conn.fetchval("SELECT id FROM houses WHERE lower(trim(castle))=lower($1) ORDER BY id LIMIT 1", castle)
                n = 0
                try:
                    n = int(await conn.fetchval(
                        "SELECT COUNT(*) FROM sea_voyages WHERE house_id=$1 AND status='sailing' AND return_at > NOW()", hid) or 0) if hid else 0
                except Exception:
                    n = 0
                lines = ["%d کاروان دریایی این خاندان اکنون در راه است." % n] if n else ["کاروان دریایی فعالی دیده نشد."]
            await conn.execute("INSERT INTO spy_dossiers (player_id, op, castle, title, lines) VALUES ($1,$2,$3,$4,$5::jsonb)",
                               player["id"], op, castle, title, json.dumps(lines, ensure_ascii=False))
        else:
            title = {"letters": "شنود پیک‌ها", "army": "شمارش سپاه", "fleet": "ردگیری کاروان‌های دریایی"}[op]
            lines = ["مأمور بی‌خبر برگشت یا لو رفت؛ این بار چیزی به دست نیامد."]
    return web.json_response({"ok": True, "success": bool(success), "title": title, "lines": lines, "level": new_level, "castle": castle})


async def admin_mail_letters_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        page = max(1, int(request.query.get("page", "1")))
        limit = min(500, max(1, int(request.query.get("limit", "200"))))
    except ValueError:
        return json_error("invalid_pagination")
    offset = (page - 1) * limit
    async with request.app["db"].acquire() as conn:
        total = await conn.fetchval("SELECT COUNT(*) FROM game_letters")
        rows = await conn.fetch(
            """
            SELECT l.id, l.subject, l.body, l.category, l.is_anonymous,
                   l.created_at, l.read_at,
                   sender.id AS sender_player_id,
                   sender.username AS sender_username,
                   sender.telegram_id AS sender_telegram_id,
                   recipient.id AS recipient_player_id,
                   recipient.username AS recipient_username,
                   recipient.telegram_id AS recipient_telegram_id
            FROM game_letters l
            JOIN players sender ON sender.id = l.sender_player_id
            JOIN players recipient ON recipient.id = l.recipient_player_id
            ORDER BY l.created_at DESC, l.id DESC
            LIMIT $1 OFFSET $2
            """,
            limit, offset,
        )
    letters = []
    for row in rows:
        item = dict(row)
        for field in ("created_at", "read_at"):
            if item.get(field) is not None:
                item[field] = item[field].isoformat()
        item["id"] = int(item["id"])
        item["sender_player_id"] = int(item["sender_player_id"])
        item["recipient_player_id"] = int(item["recipient_player_id"])
        letters.append(item)
    return web.json_response({
        "ok": True, "letters": letters, "count": len(letters),
        "total": int(total or 0), "page": page,
        "pages": max(1, (int(total or 0) + limit - 1) // limit),
    })


async def mail_list_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    box = request.query.get("box", "inbox")
    if box not in ("inbox", "outbox"):
        return json_error("invalid_mailbox")
    column = "recipient_player_id" if box == "inbox" else "sender_player_id"
    async with request.app["db"].acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT l.id, l.subject, l.body, l.category, l.created_at,
                   l.read_at, l.is_anonymous,
                   CASE WHEN $1 = 'inbox' AND l.is_anonymous THEN NULL ELSE p.id END AS other_player_id,
                   CASE WHEN $1 = 'inbox' AND l.is_anonymous THEN 'ناشناس' ELSE p.username END AS other_player
            FROM game_letters l
            JOIN players p ON p.id = CASE WHEN $1 = 'inbox'
                THEN l.sender_player_id ELSE l.recipient_player_id END
            WHERE l.{column} = $2 AND l.created_at >= COALESCE((SELECT jr.decided_at FROM join_requests jr WHERE jr.player_id=$2 AND jr.status='approved'),'-infinity'::timestamptz)
            ORDER BY l.created_at DESC
            LIMIT 100
            """,
            box, player["id"],
        )
    letters = []
    for row in rows:
        letter = dict(row)
        for field in ("created_at", "read_at"):
            if letter.get(field) is not None:
                letter[field] = letter[field].isoformat()
        letters.append(letter)
    return web.json_response({"ok": True, "letters": letters})


async def mail_unread_count_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM game_letters WHERE recipient_player_id = $1 AND read_at IS NULL AND created_at >= COALESCE((SELECT jr.decided_at FROM join_requests jr WHERE jr.player_id=$1 AND jr.status='approved'),'-infinity'::timestamptz)",
            player["id"],
        )
    return web.json_response({"ok": True, "unread_count": int(count or 0)})


async def mail_send_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    try:
        data = await request.json()
    except Exception:
        return json_error("invalid_json")
    try:
        recipient_id = int(data.get("recipient_id", 0))
    except (TypeError, ValueError):
        return json_error("invalid_recipient")
    subject = str(data.get("subject", "")).strip()
    body = str(data.get("body", "")).strip()
    category = str(data.get("category", "personal")).strip()
    is_anonymous = data.get("is_anonymous", False) is True
    allowed = {"diplomacy", "marriage", "trade", "military", "warning", "personal"}
    if not subject or len(subject) > 160:
        return json_error("invalid_subject")
    if not body or len(body) > 10000:
        return json_error("invalid_body")
    if category not in allowed:
        return json_error("invalid_category")
    if recipient_id == int(player["id"]):
        return json_error("cannot_message_self")
    async with request.app["db"].acquire() as conn:
        recipient = await conn.fetchrow(
            "SELECT id, telegram_id FROM players WHERE id = $1 AND is_active = TRUE",
            recipient_id,
        )
        if not recipient:
            return json_error("recipient_not_found", 404)
        row = await conn.fetchrow(
            """
            INSERT INTO game_letters
                (sender_player_id, recipient_player_id, subject, body, category, is_anonymous, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, NOW())
            RETURNING id, created_at
            """,
            player["id"], recipient_id, subject, body, category, is_anonymous,
        )
    # Anonymous letters are deliberately excluded from all espionage checks.
    if not is_anonymous:
        async with request.app["db"].acquire() as conn:
            sender_castle, recipient_castle = await conn.fetchrow(
                """
                SELECT
                    COALESCE(NULLIF(trim(sender.castle_name), ''), sender_house.castle) AS sender_castle,
                    COALESCE(NULLIF(trim(recipient.castle_name), ''), recipient_house.castle) AS recipient_castle
                FROM players sender
                LEFT JOIN houses sender_house ON sender_house.id=sender.house_id
                JOIN players recipient ON recipient.id=$2
                LEFT JOIN houses recipient_house ON recipient_house.id=recipient.house_id
                WHERE sender.id=$1
                """,
                player["id"], recipient_id,
            )
            targets = {c for c in (sender_castle, recipient_castle) if c}
            for target_castle in targets:
                level = await conn.fetchval(
                    "SELECT level FROM spy_infiltration WHERE lower(castle_name)=lower($1)",
                    target_castle,
                )
                if level and random.random() * 100 < int(level):
                    await conn.execute(
                        """
                        INSERT INTO spy_tracked_letters (letter_id, target_castle)
                        VALUES ($1, $2) ON CONFLICT DO NOTHING
                        """,
                        row["id"], target_castle,
                    )

    try:
        import groupchats2 as _g2  # DODCHATS
        _g2.fire_letter(int(row["id"]), int(player["id"]), int(recipient_id), subject, body, category, bool(is_anonymous), data.get("is_private", True) is not False)
    except Exception:
        pass
    letter = dict(row)
    if letter.get("created_at") is not None:
        letter["created_at"] = letter["created_at"].isoformat()

    # Telegram notifications are best-effort: the letter remains delivered in-game
    # even if the recipient has not started the bot or Telegram is temporarily unavailable.
    telegram_notification_sent = False
    recipient_telegram_id = recipient["telegram_id"]
    if recipient_telegram_id:
        sender_label = "یک فرستنده ناشناس" if is_anonymous else str(player["username"])
        notification_text = (
            f"✉️ نامه تازه‌ای دریافت کردی!\n\n"
            f"از طرف «{sender_label}» برایت نامه ارسال شده است.\n"
            f"برای خواندن نامه وارد بازی شو و بخش «نامه‌ها» را باز کن."
        )
        notification_keyboard = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(
                text="📬 مشاهده نامه‌ها",
                web_app=WebAppInfo(url=f"{WEBHOOK_BASE_URL}/play-v5?build=20261207a"),
            )
        ]])
        try:
            await bot.send_message(
                chat_id=int(recipient_telegram_id),
                text=notification_text,
                reply_markup=notification_keyboard,
            )
            telegram_notification_sent = True
        except Exception:
            logging.exception(
                "Could not send Telegram new-letter notification for letter_id=%s recipient_player_id=%s",
                row["id"], recipient_id,
            )

    return web.json_response({
        "ok": True,
        "letter": letter,
        "telegram_notification_sent": telegram_notification_sent,
    }, status=201)


async def mail_read_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player["is_active"]:
        return json_error("unauthorized", 401)
    try:
        letter_id = int(request.match_info["letter_id"])
    except (TypeError, ValueError):
        return json_error("invalid_letter_id")
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE game_letters SET read_at = COALESCE(read_at, NOW())
            WHERE id = $1 AND recipient_player_id = $2
            RETURNING id
            """,
            letter_id, player["id"],
        )
    if not row:
        return json_error("letter_not_found", 404)
    return web.json_response({"ok": True})


async def read_game_clock(conn):
    row = await conn.fetchrow("""
        SELECT game_year, is_running,
               CASE WHEN is_running AND started_at IS NOT NULL
                    THEN elapsed_seconds + GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (NOW() - started_at))))::BIGINT
                    ELSE elapsed_seconds END AS total_elapsed_seconds
        FROM game_clock WHERE id = 1
    """)
    if not row:
        return None
    total_seconds = int(row["total_elapsed_seconds"] or 0)
    seasons = [("spring", "بهار", "🌱"), ("summer", "تابستان", "☀️"),
               ("autumn", "پاییز", "🍂"), ("winter", "زمستان", "❄️")]
    season_key, season_label, season_icon = seasons[int((total_seconds % 691200) // 172800)]
    game_year = int(row["game_year"]) + (total_seconds // 86400)
    is_peace_period = game_year < 136 and (__import__('os').environ.get('DOD_TEST_MODE', '').strip().lower() not in ('1', 'true', 'yes', 'on'))  # DODV44
    return {
        "game_year": game_year,
        "season": season_key, "season_label": season_label, "season_icon": season_icon,
        "is_running": bool(row["is_running"]), "total_elapsed_seconds": total_seconds,
        "seconds_until_season": 172800 - (total_seconds % 172800),
        "seconds_until_year": 86400 - (total_seconds % 86400),
        "is_peace_period": is_peace_period,
        "peace_years_remaining": max(0, 136 - game_year),
        "campaigns_allowed": not is_peace_period,
        "peace_ends_at_year": 136,
        "season_effects": _DOD_SEASON_FX.get(season_key, {}), "all_season_effects": _DOD_SEASON_FX,  # DODV96
    }



def _json_object(value):
    if isinstance(value, str):
        import json
        try: value = json.loads(value)
        except (TypeError, ValueError): value = {}
    return value if isinstance(value, dict) else {}


def _level(buildings, name):
    def norm(v):
        value = str(v or "").replace("\u200c", "").replace(" ", "").replace("ي", "ی").replace("ك", "ک")
        if value in ("پرورشاسبجنگی", "پرورشگاهاسبجنگی"):
            return "پرورشگاهاسبجنگی"
        return value
    target = norm(name)
    levels = []
    for key, value in buildings.items():
        if norm(key) == target:
            try:
                levels.append(max(0, min(5, int(value))))
            except (ValueError, TypeError):
                continue
    return max(levels, default=0)


def _house_special_region(house_name):
    _e = _ESSOS_HOUSE_REGION.get(str(house_name or "").replace("\u200c", "").replace(" ", ""))
    if _e:
        return _e
    name = str(house_name or "").replace("\u200c", "").replace(" ", "")
    regions = {
        "استارک":"north", "کارستارک":"north", "داستین":"north", "آمبر":"north",
        "آرین":"vale", "رویس":"vale", "کوربری":"vale",
        "گریجوی":"iron", "هارلاو":"iron", "گودبروتر":"iron", "بلک‌تاید":"iron", "بلکتاید":"iron",
        "تالی":"river", "فری":"river", "برکن":"river", "بلک‌وود":"river",
        "لنیستر":"west", "کراکهال":"west", "لفورد":"west",
        "تارگرین":"crown", "سیلتیگار":"crown", "ولاریون":"crown", "دارکلین":"crown",
        "بارثیون":"storm", "کارون":"storm", "فل":"storm", "سوان":"storm",
        "تایرل":"reach", "ردواین":"reach", "های‌تاور":"reach", "تارلی":"reach",
        "مارتل":"dorne", "مارتل‌ها":"dorne", "دین":"dorne", "یرونوود":"dorne", "آلیرین":"dorne", "فاولر":"dorne",
    }
    normalized_regions = {
        key.replace("\u200c", "").replace(" ", ""): value
        for key, value in regions.items()
    }
    return normalized_regions.get(name)


WARDEN_INCOME_MULT = 1.2
_WARDEN_HOUSES = {"استارک", "آرین", "گریجوی", "تالی", "لنیستر", "تارگرین", "بارثیون", "تایرل", "مارتل", "مارتلها"}


def _house_is_warden(house_name):
    name = str(house_name or "").replace("\u200c", "").replace(" ", "")
    return name in _WARDEN_HOUSES


def _settle_house_build_queue(state, now_ms):
    queue = state.get("queue")
    if not isinstance(queue, list) or not queue:
        return False
    buildings = state.setdefault("buildings", {})
    remaining = []
    changed = False
    for job in queue:
        if not isinstance(job, dict):
            changed = True
            continue
        try:
            started = float(job.get("started") or 0)
            duration = float(job.get("duration") or 0)
        except (TypeError, ValueError):
            remaining.append(job)
            continue
        if started <= 0 or duration <= 0 or now_ms < started + duration:
            remaining.append(job)
            continue
        name = str(job.get("name") or "")
        current = _level(buildings, name)
        try:
            target = int(job.get("targetLevel") or (current + 1))
        except (TypeError, ValueError):
            target = current + 1
        if name and current < 5 and current < target <= 5:
            buildings[name] = target
        changed = True
    if changed:
        state["queue"] = remaining
    return changed


def _settle_food_spoilage(state, now=None):
    """Persist real-time food aging; one salt preserves 100 food permanently."""
    from datetime import datetime, timezone, timedelta
    now = now or datetime.now(timezone.utc)
    resources = state.setdefault("resources", {})
    special = resources.setdefault("specialGoods", {})
    try:
        food = max(0, int(resources.get("food", 0) or 0))
        salt = max(0, int(special.get("salt", 0) or 0))
        protected = max(0, int(state.get("_saltedFood", 0) or 0))
    except (TypeError, ValueError):
        return False
    protected = min(protected, food)
    unprotected = max(0, food - protected)
    changed = False
    started = state.get("_foodSpoilageAt")
    if unprotected and not started:
        state["_foodSpoilageAt"] = now.isoformat()
        changed = True
        started = state["_foodSpoilageAt"]
    if not unprotected:
        if started:
            state["_foodSpoilageAt"] = None
            changed = True
        if protected != int(state.get("_saltedFood", 0) or 0):
            state["_saltedFood"] = protected
            changed = True
        return changed
    try:
        started_at = datetime.fromisoformat(str(started).replace("Z", "+00:00"))
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        started_at = now
        state["_foodSpoilageAt"] = now.isoformat()
        changed = True
    if now - started_at < timedelta(hours=48):
        if protected != int(state.get("_saltedFood", 0) or 0):
            state["_saltedFood"] = protected
            changed = True
        return changed
    preserved = min(unprotected, salt * 100)
    salt_used = (preserved + 99) // 100
    spoiled = unprotected - preserved
    if preserved:
        state["_saltedFood"] = protected + preserved
        special["salt"] = salt - salt_used
    resources["food"] = food - spoiled
    state["_foodSpoilageAt"] = None
    state["resources"] = resources
    changed = True
    return changed


# --- hero buffs (patch_heroes) ---
HERO_BUFF_LABELS = {
    "tax_income": "درآمد مالیاتی", "farm_production": "تولید مزرعه", "coin_production": "تولید طلا", "coin_income": "درآمد سکه",
    "production": "تولید ساختمان‌های تولیدی", "army_upkeep": "هزینه نگهداری ارتش",
    "treasury_capacity": "ظرفیت خزانه", "warehouse_capacity": "ظرفیت انبار", "build_cost": "هزینه ساخت و ارتقا",
    "contract_discount": "تخفیف مبلغ قرارداد", "trade_profit": "سود معاملات", "exchange_cost": "هزینه مبادلات",
    "army_defense": "دفاع ارتش", "army_attack": "قدرت حمله ارتش", "training_speed": "سرعت آموزش نیرو", "wall_strength": "مقاومت دیوارها",
}
# فقط این باف‌ها فعلاً در محاسبه‌ی درآمد سالانه اعمال می‌شوند؛ بقیه ثبت و نمایش داده می‌شوند.
HERO_APPLIED = {"army_attack", "army_defense", "army_upkeep", "build_cost", "coin_income", "coin_production", "contract_discount", "exchange_cost", "farm_production", "production", "tax_income", "trade_profit", "training_speed", "treasury_capacity", "wall_strength", "warehouse_capacity"}
HERO_REGISTRY = {
    "tywin": {"name": "تایوین لنیستر", "buffs": {"tax_income": 0.15, "army_upkeep": -0.15, "treasury_capacity": 0.10}},
    "lann": {"name": "لَن زیرک", "buffs": {"coin_production": 0.15, "treasury_capacity": 0.20, "contract_discount": 0.15}},
    "petyr": {"name": "پیتر بیلیش", "buffs": {"trade_profit": 0.15, "exchange_cost": -0.10, "coin_income": 0.10}},
    "stannis": {"name": "استنیس براتیون", "buffs": {"army_upkeep": -0.15, "army_defense": 0.10, "training_speed": 0.15}},
    "brandon": {"name": "برندون معمار", "buffs": {"build_cost": -0.20, "wall_strength": 0.15, "warehouse_capacity": 0.15, "production": 0.10}},
    "jon_ghost": {"name": "جان اسنو و گوست", "buffs": {"army_defense": 0.15, "wall_strength": 0.15, "army_upkeep": -0.1}},
    "melisandre": {"name": "ملیساندر", "buffs": {"production": 0.1, "army_defense": 0.1}},
    "dayne": {"name": "آرتور دین", "buffs": {"army_defense": 0.2, "training_speed": 0.1}},
    "oberyn": {"name": "اوبرین مارتل", "buffs": {"training_speed": 0.15, "army_defense": 0.1}},
    "barristan": {"name": "باریستان سلمی", "buffs": {"army_defense": 0.15, "army_upkeep": -0.1, "training_speed": 0.1}},
    "dunk": {"name": "سر دانکن بلند قامت", "buffs": {"army_upkeep": -0.15, "wall_strength": 0.1}},
    "jaime": {"name": "جیمی لنیستر", "buffs": {"training_speed": 0.15, "army_defense": 0.1}},
    "daemon_blackfyre": {"name": "دیمون بلک‌فایر", "buffs": {"training_speed": 0.15, "army_defense": 0.15}},
    "bloodraven": {"name": "بلادی ریون", "buffs": {"contract_discount": 0.1, "exchange_cost": -0.1}},
    "daario": {"name": "داریو ناهاریس", "buffs": {"training_speed": 0.2, "army_upkeep": -0.1}},
    "jaqen": {"name": "جیکن هاغار", "buffs": {"trade_profit": 0.1, "coin_income": 0.1}},
    "baelor": {"name": "بیلور تارگرین", "buffs": {"tax_income": 0.1, "build_cost": -0.1}},
    "robert": {"name": "رابرت براتیون", "buffs": {"army_defense": 0.15, "training_speed": 0.15}},
    "jorah": {"name": "جورا مورمونت", "buffs": {"army_defense": 0.1, "army_upkeep": -0.1}},
    "maelys": {"name": "میلیس بلک‌فایر", "buffs": {"army_defense": 0.2, "training_speed": 0.1}},
    "qhorin": {"name": "قورین نیم‌دست", "buffs": {"wall_strength": 0.15, "army_defense": 0.1}},
    "connington": {"name": "جان کانینگتون", "buffs": {"tax_income": 0.1, "contract_discount": 0.1}},
    "sandor_shadow": {"name": "سندوک سایه", "buffs": {"army_defense": 0.15, "training_speed": 0.1}},
    "varys": {"name": "لرد واریس", "buffs": {"exchange_cost": -0.15, "trade_profit": 0.1, "coin_income": 0.1}},
    "garth": {"name": "گارث سبزدست", "buffs": {"farm_production": 0.25, "warehouse_capacity": 0.10}},
    "jaehaerys": {"name": "جیهایریس اول", "buffs": {"build_cost": -0.15, "tax_income": 0.10, "contract_discount": 0.10}},
    "olenna": {"name": "اولنا تایرل", "buffs": {"coin_income": 0.10, "exchange_cost": -0.10, "treasury_capacity": 0.10}},
    "davos": {"name": "داووس سیورث", "buffs": {"trade_profit": 0.10, "army_upkeep": -0.10}},
    "aurane": {"name": "آوران واترز", "buffs": {"trade_profit": 0.12, "build_cost": -0.1}},
    "sabitha": {"name": "سبیتا فری", "buffs": {"coin_income": 0.1, "contract_discount": 0.1}},
    "patchface": {"name": "پچ‌فیس", "buffs": {"treasury_capacity": 0.1, "coin_income": 0.08}},
    "harren": {"name": "هارن سیاه", "buffs": {"build_cost": -0.15, "wall_strength": 0.15}},
    "nymeria": {"name": "نیمریا", "buffs": {"training_speed": 0.12, "army_defense": 0.1}},
    "coldhands": {"name": "دست‌سرد", "buffs": {"army_defense": 0.12, "army_upkeep": -0.1}},
    "aemon": {"name": "ایمون شوالیه اژدها", "buffs": {"army_defense": 0.15, "training_speed": 0.15}},
    "orys": {"name": "اوریس باراتیون", "buffs": {"army_defense": 0.15, "army_upkeep": -0.08}},
    "syrio": {"name": "سیریو فورل", "buffs": {"training_speed": 0.15, "army_defense": 0.08}},
    "beric": {"name": "بریک دوندریون", "buffs": {"tax_income": 0.1, "army_defense": 0.12}},
    "aegor": {"name": "ایگور ریورز", "buffs": {"training_speed": 0.12, "army_upkeep": -0.1}},
}
_HERO_TABLE_READY = False


async def _ensure_hero_table(conn):
    global _HERO_TABLE_READY
    if _HERO_TABLE_READY:
        return
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS house_heroes (
            hero_key VARCHAR(60) PRIMARY KEY,
            house_id BIGINT NOT NULL REFERENCES houses(id) ON DELETE CASCADE,
            assigned_by BIGINT,
            assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    _HERO_TABLE_READY = True


async def _house_hero_buffs(conn, house_id):
    await _ensure_hero_table(conn)
    rows = await conn.fetch("SELECT hero_key FROM house_heroes WHERE house_id=$1", house_id)
    total = {}
    for r in rows:
        info = HERO_REGISTRY.get(r["hero_key"])
        if not info:
            continue
        for k, v in info["buffs"].items():
            total[k] = round(total.get(k, 0) + v, 4)
    for akey in await _house_armor_keys(conn, house_id):
        for k, v in _armor_buff_dict(akey).items():
            total[k] = round(total.get(k, 0) + v, 4)
    return total


try:  # DODV31
    import knights as _kn31
    _hhb31 = _house_hero_buffs

    async def _house_hero_buffs(conn, house_id):
        total = dict(await _hhb31(conn, house_id))
        try:
            for _k, _v in (await _kn31.house_buffs(conn, house_id)).items():
                total[_k] = round(total.get(_k, 0) + _v, 4)
        except Exception:
            logging.exception('knight buffs failed')
        return total
except Exception:
    logging.exception('knights import failed')


try:  # DODV117
    import drill as _dr117
    _hhb117 = _house_hero_buffs

    async def _house_hero_buffs(conn, house_id):
        total = dict(await _hhb117(conn, house_id))
        try:
            for _k, _v in (await _dr117.soldier_buffs(conn, house_id)).items():
                total[_k] = round(total.get(_k, 0) + _v, 4)
        except Exception:
            logging.exception('soldier xp buffs failed')
        return total
except Exception:
    logging.exception('drill import failed')


def _hero_income_mult(buffs, key):
    b = buffs or {}
    if key == "subjects":
        return 1.0
    mult = 1.0 + float(b.get("production", 0) or 0)
    if key == "coins":
        mult += float(b.get("tax_income", 0) or 0) + float(b.get("coin_production", 0) or 0) + float(b.get("coin_income", 0) or 0)
    return mult


def _hero_upkeep_mult(buffs):
    return max(0.0, 1.0 + float((buffs or {}).get("army_upkeep", 0) or 0))


def _hero_public(key):
    info = HERO_REGISTRY[key]
    return {"key": key, "name": info["name"],
            "buffs": [{"key": k, "label": HERO_BUFF_LABELS.get(k, k), "value": v, "applied": k in HERO_APPLIED}
                      for k, v in info["buffs"].items()]}


def _hero_admin_id(admin):
    try:
        return int(admin["id"])
    except Exception:
        return None


async def admin_heroes_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_table(conn)
        rows = await conn.fetch("SELECT hh.hero_key, hh.house_id, h.name AS house_name FROM house_heroes hh JOIN houses h ON h.id=hh.house_id")
        houses = await conn.fetch("SELECT id, name FROM houses ORDER BY name")
    owned = {r["hero_key"]: r for r in rows}
    heroes = []
    for key in HERO_REGISTRY:
        item = _hero_public(key)
        item["house_id"] = owned[key]["house_id"] if key in owned else None
        item["house_name"] = owned[key]["house_name"] if key in owned else None
        heroes.append(item)
    return web.json_response({"ok": True, "heroes": heroes, "houses": [dict(r) for r in houses]})


async def admin_assign_hero_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    key = request.match_info["hero_key"]
    if key not in HERO_REGISTRY:
        return json_error("hero_not_found", 404)
    try:
        data = await request.json()
        raw = data.get("house_id")
        house_id = int(raw) if raw not in (None, "") else None
    except (ValueError, TypeError, AttributeError):
        return json_error("invalid_request")
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_table(conn)
        if house_id is None:
            await conn.execute("DELETE FROM house_heroes WHERE hero_key=$1", key)
        else:
            if not await conn.fetchval("SELECT EXISTS(SELECT 1 FROM houses WHERE id=$1)", house_id):
                return json_error("house_not_found", 404)
            await conn.execute("""
                INSERT INTO house_heroes (hero_key, house_id, assigned_by) VALUES ($1, $2, $3)
                ON CONFLICT (hero_key) DO UPDATE SET house_id=EXCLUDED.house_id,
                    assigned_by=EXCLUDED.assigned_by, assigned_at=NOW()
            """, key, house_id, _hero_admin_id(admin))
    return web.json_response({"ok": True, "hero": key, "house_id": house_id})


HERO_PRICES_TOMAN = {
    "jon_ghost": 99000, "melisandre": 100000, "dayne": 95000, "oberyn": 89000, "barristan": 85000,
    "dunk": 89000, "jaime": 95000, "daemon_blackfyre": 99000, "bloodraven": 97000, "daario": 94000,
    "jaqen": 96000, "baelor": 95000, "robert": 98000, "jorah": 88000, "maelys": 99000,
    "qhorin": 89000, "connington": 95000, "sandor_shadow": 97000, "brandon": 120000, "varys": 150000,
    "tywin": 140000, "lann": 140000, "petyr": 130000, "stannis": 125000,
    "garth": 110000, "jaehaerys": 125000, "olenna": 115000, "davos": 98000,
    "aurane": 90000,
    "sabitha": 75000,
    "patchface": 70000,
    "harren": 105000,
    "nymeria": 95000,
    "coldhands": 85000,
    "aemon": 100000,
    "orys": 95000,
    "syrio": 80000,
    "beric": 90000,
    "aegor": 100000,
}
_HERO_REQ_READY = False


async def _ensure_hero_requests_table(conn):
    global _HERO_REQ_READY
    if _HERO_REQ_READY:
        return
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS hero_purchase_requests (
            id BIGSERIAL PRIMARY KEY,
            hero_key VARCHAR(60) NOT NULL,
            house_id BIGINT NOT NULL REFERENCES houses(id) ON DELETE CASCADE,
            player_id BIGINT NOT NULL,
            price_toman BIGINT NOT NULL,
            note TEXT,
            status VARCHAR(12) NOT NULL DEFAULT 'pending',
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            decided_at TIMESTAMPTZ,
            decided_by BIGINT
        )
    """)
    await conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS hero_req_one_pending ON hero_purchase_requests (hero_key, house_id) WHERE status = 'pending'")
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS house_armors (
            armor_key VARCHAR(60) PRIMARY KEY,
            house_id BIGINT NOT NULL REFERENCES houses(id) ON DELETE CASCADE,
            assigned_by BIGINT,
            assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    _HERO_REQ_READY = True


async def heroes_shop_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    house_id = player.get("house_id")
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_table(conn)
        await _ensure_hero_requests_table(conn)
        owned = {r["hero_key"]: r["house_id"] for r in await conn.fetch("SELECT hero_key, house_id FROM house_heroes")}
        pending = set()
        if house_id:
            pending = {r["hero_key"] for r in await conn.fetch("SELECT hero_key FROM hero_purchase_requests WHERE house_id=$1 AND status='pending'", house_id)}
    heroes = []
    for key in HERO_REGISTRY:
        item = _hero_public(key)
        item["price"] = HERO_PRICES_TOMAN.get(key)
        if key in owned:
            item["status"] = "owned_by_you" if house_id and owned[key] == house_id else "taken"
        elif key in pending:
            item["status"] = "pending_you"
        else:
            item["status"] = "free"
        heroes.append(item)
    return web.json_response({"ok": True, "heroes": heroes, "payment_text": os.getenv("HERO_PAYMENT_TEXT", "").strip(), "can_request": bool(house_id)})


async def hero_request_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    house_id = player.get("house_id")
    if not house_id:
        return json_error("house_not_assigned", 409)
    key = request.match_info["hero_key"]
    if key not in HERO_REGISTRY:
        return json_error("hero_not_found", 404)
    price = HERO_PRICES_TOMAN.get(key)
    if not price:
        return json_error("price_not_set", 409)
    try:
        data = await request.json()
    except Exception:
        data = {}
    note = str((data or {}).get("note", "")).strip()[:300]
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_table(conn)
        await _ensure_hero_requests_table(conn)
        if await conn.fetchval("SELECT 1 FROM house_heroes WHERE hero_key=$1", key):
            return json_error("hero_already_owned", 409)
        if int(await conn.fetchval("SELECT COUNT(*) FROM hero_purchase_requests WHERE house_id=$1 AND status='pending'", house_id)) >= 3:
            return json_error("too_many_pending", 429)
        try:
            req_id = await conn.fetchval(
                "INSERT INTO hero_purchase_requests (hero_key, house_id, player_id, price_toman, note) VALUES ($1,$2,$3,$4,$5) RETURNING id",
                key, house_id, player["id"], price, note)
        except asyncpg.exceptions.UniqueViolationError:
            return json_error("request_already_pending", 409)
        hname = await conn.fetchval("SELECT name FROM houses WHERE id=$1", house_id)
        admins = await conn.fetch("SELECT telegram_id FROM players WHERE is_super_admin AND is_active")
    text = "🛒 درخواست خرید قهرمان\n%s ← خاندان %s\nبازیکن: %s\nقیمت: %s تومان\nیادداشت: %s\nتأیید از صفحهٔ شاپ بازی." % (HERO_REGISTRY[key]["name"], hname, player.get("username"), format(price, ","), note or "ندارد")
    for a in admins:
        try:
            await bot.send_message(int(a["telegram_id"]), text)
        except Exception:
            pass
    return web.json_response({"ok": True, "request_id": int(req_id)})


async def admin_hero_requests_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_requests_table(conn)
        rows = await conn.fetch("""
            SELECT r.id, r.hero_key, r.house_id, h.name AS house_name, r.player_id, p.username,
                   r.price_toman, r.note, r.status, r.created_at
            FROM hero_purchase_requests r
            LEFT JOIN houses h ON h.id = r.house_id
            LEFT JOIN players p ON p.id = r.player_id
            ORDER BY (r.status = 'pending') DESC, r.id DESC LIMIT 100
        """)
    out = []
    for r in rows:
        d = dict(r)
        d["hero_name"] = _item_display_name(d["hero_key"])
        d["created_at"] = d["created_at"].isoformat() if d.get("created_at") else None
        out.append(d)
    return web.json_response({"ok": True, "requests": out})


async def admin_hero_request_decide_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    action = request.match_info["action"]
    if action not in ("approve", "reject"):
        return json_error("invalid_action", 400)
    try:
        req_id = int(request.match_info["request_id"])
    except ValueError:
        return json_error("invalid_request", 400)
    notify = None
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_table(conn)
        await _ensure_hero_requests_table(conn)
        admin_id = _hero_admin_id(admin)
        async with conn.transaction():
            row = await conn.fetchrow("SELECT id, hero_key, house_id, player_id, status FROM hero_purchase_requests WHERE id=$1 FOR UPDATE", req_id)
            if not row:
                return json_error("request_not_found", 404)
            if row["status"] != "pending":
                return json_error("request_already_decided", 409)
            if action == "reject":
                await conn.execute("UPDATE hero_purchase_requests SET status='rejected', decided_at=NOW(), decided_by=$2 WHERE id=$1", req_id, admin_id)
                return web.json_response({"ok": True, "status": "rejected"})
            got = await conn.fetchval(
                ("INSERT INTO house_armors (armor_key, house_id, assigned_by) VALUES ($1,$2,$3) ON CONFLICT (armor_key) DO NOTHING RETURNING armor_key" if str(row["hero_key"]).startswith("armor_") else "INSERT INTO house_heroes (hero_key, house_id, assigned_by) VALUES ($1,$2,$3) ON CONFLICT (hero_key) DO NOTHING RETURNING hero_key"),
                row["hero_key"], row["house_id"], admin_id)
            if not got:
                await conn.execute("UPDATE hero_purchase_requests SET status='rejected', decided_at=NOW(), decided_by=$2 WHERE id=$1", req_id, admin_id)
                return json_error("hero_already_owned", 409)
            await conn.execute("UPDATE hero_purchase_requests SET status='approved', decided_at=NOW(), decided_by=$2 WHERE id=$1", req_id, admin_id)
            await conn.execute("UPDATE hero_purchase_requests SET status='rejected', decided_at=NOW(), decided_by=$3 WHERE hero_key=$1 AND status='pending' AND id<>$2", row["hero_key"], req_id, admin_id)
            tg = await conn.fetchval("SELECT telegram_id FROM players WHERE id=$1", row["player_id"])
            notify = (tg, _item_display_name(row["hero_key"]))
    if notify and notify[0]:
        try:
            await bot.send_message(int(notify[0]), "✅ %s به خاندان شما واگذار شد." % notify[1])
        except Exception:
            pass
    return web.json_response({"ok": True, "status": "approved"})


ARMOR_REGISTRY = {
    "armor_white_guard": {"name": "نگهبان سپید", "alias": "The Ivory Guard", "img": "forge-white-dragon-guard.webp", "price": 65000, "buffs": [("دفاع", 18), ("استقامت", 10)]},
    "armor_golden_lion": {"name": "شیر زرین کوه‌صخره", "alias": "The Golden Lion", "img": "forge-golden-lion.webp", "price": 95000, "buffs": [("قدرت حمله", 15), ("درآمد سکه", 8)]},
    "armor_night_stag": {"name": "گوزن شب‌دیده", "alias": "The Night Stag", "img": "forge-night-stag.webp", "price": 75000, "buffs": [("قدرت حمله", 12), ("سرعت", 10)]},
    "armor_storm_hammer": {"name": "چکش طوفان‌شاه", "alias": "The Storm Hammer", "img": "forge-storm-hammer.webp", "price": 90000, "buffs": [("قدرت حمله", 20), ("هزینه نگهداری ارتش", -8)]},
    "armor_red_dragon_knight": {"name": "شوالیه اژدهای سرخ", "alias": "Knight of the Red Dragon", "img": "forge-red-dragon-knight.webp", "price": 85000, "buffs": [("دفاع", 15), ("قدرت حمله", 10)]},
    "armor_dragon_lord": {"name": "ارباب اژدهان", "alias": "The Dragonlord", "img": "forge-dragon-lord.webp", "price": 110000, "buffs": [("قدرت حمله", 18), ("دفاع", 18), ("زمان آموزش سرباز", -10)]},
    "armor_silver_lady": {"name": "بانوی نقره‌نقش", "alias": "Lady of Silver", "img": "forge-f-silver-lady.webp", "price": 60000, "buffs": [("دفاع", 12), ("ظرفیت خزانه", 8)]},
    "armor_night_knight": {"name": "شوالیه شب‌پوش", "alias": "The Nightcloak Knight", "img": "forge-f-night-knight.webp", "price": 70000, "buffs": [("سرعت", 12), ("قدرت حمله", 10)]},
    "armor_star_guardian": {"name": "نگهبان ستاره‌ها", "alias": "Guardian of Stars", "img": "forge-f-star-guardian.webp", "price": 90000, "buffs": [("دفاع", 20), ("استقامت", 10)]},
    "armor_horned_lady": {"name": "بانوی شاخ‌سیاه", "alias": "Lady of the Black Horn", "img": "forge-f-horned-lady.webp", "price": 100000, "buffs": [("قدرت حمله", 14), ("درآمد سکه", 10)]},
}


ARMOR_BUFF_MAP = {
    "درآمد سکه": ("coin_income", 0.01), "هزینه نگهداری ارتش": ("army_upkeep", 0.01),
    "زمان آموزش سرباز": ("training_speed", -0.01), "ظرفیت خزانه": ("treasury_capacity", 0.01),
    "دفاع": ("army_defense", 0.01), "قدرت حمله": ("army_attack", 0.01),
}


def _armor_buff_dict(key):
    out = {}
    for label, num in (ARMOR_REGISTRY.get(key) or {}).get("buffs", []):
        m = ARMOR_BUFF_MAP.get(label)
        if m:
            out[m[0]] = round(out.get(m[0], 0) + num * m[1], 4)
    return out


async def _house_armor_keys(conn, house_id):
    try:
        await _ensure_hero_requests_table(conn)
        rows = await conn.fetch("SELECT armor_key FROM house_armors WHERE house_id=$1", house_id)
    except Exception:
        return []
    return [r["armor_key"] for r in rows]


def _item_display_name(key):
    if key in ARMOR_REGISTRY:
        return ARMOR_REGISTRY[key]["name"]
    return (HERO_REGISTRY.get(key) or {}).get("name", key)


async def armors_shop_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    house_id = player.get("house_id")
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_requests_table(conn)
        owned = {r["armor_key"]: r["house_id"] for r in await conn.fetch("SELECT armor_key, house_id FROM house_armors")}
        pending = set()
        if house_id:
            pending = {r["hero_key"] for r in await conn.fetch("SELECT hero_key FROM hero_purchase_requests WHERE house_id=$1 AND status='pending' AND hero_key LIKE 'armor%'", house_id)}
    items = []
    for key, a in ARMOR_REGISTRY.items():
        if key in owned:
            status = "owned_by_you" if house_id and owned[key] == house_id else "taken"
        elif key in pending:
            status = "pending_you"
        else:
            status = "free"
        items.append({"key": key, "name": a["name"], "alias": a["alias"], "img": a["img"], "price": a["price"], "status": status, "buffs": [{"label": l, "pct": p} for l, p in a["buffs"]]})
    return web.json_response({"ok": True, "armors": items, "payment_text": os.getenv("HERO_PAYMENT_TEXT", "").strip(), "can_request": bool(house_id)})


async def armor_request_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    house_id = player.get("house_id")
    if not house_id:
        return json_error("house_not_assigned", 409)
    key = request.match_info["armor_key"]
    if key not in ARMOR_REGISTRY:
        return json_error("armor_not_found", 404)
    price = ARMOR_REGISTRY[key]["price"]
    try:
        data = await request.json()
    except Exception:
        data = {}
    note = str((data or {}).get("note", "")).strip()[:300]
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_requests_table(conn)
        if await conn.fetchval("SELECT 1 FROM house_armors WHERE armor_key=$1", key):
            return json_error("hero_already_owned", 409)
        if int(await conn.fetchval("SELECT COUNT(*) FROM hero_purchase_requests WHERE house_id=$1 AND status='pending'", house_id)) >= 3:
            return json_error("too_many_pending", 429)
        try:
            req_id = await conn.fetchval(
                "INSERT INTO hero_purchase_requests (hero_key, house_id, player_id, price_toman, note) VALUES ($1,$2,$3,$4,$5) RETURNING id",
                key, house_id, player["id"], price, note)
        except asyncpg.exceptions.UniqueViolationError:
            return json_error("request_already_pending", 409)
        hname = await conn.fetchval("SELECT name FROM houses WHERE id=$1", house_id)
        admins = await conn.fetch("SELECT telegram_id FROM players WHERE is_super_admin AND is_active")
    text = "🛒 درخواست خرید زره\n%s ← خاندان %s\nبازیکن: %s\nقیمت: %s تومان\nیادداشت: %s\nتأیید از صفحهٔ شاپ بازی." % (ARMOR_REGISTRY[key]["name"], hname, player.get("username"), format(price, ","), note or "ندارد")
    for a in admins:
        try:
            await bot.send_message(int(a["telegram_id"]), text)
        except Exception:
            pass
    return web.json_response({"ok": True, "request_id": int(req_id)})


async def my_house_heroes_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    async with request.app["db"].acquire() as conn:
        await _ensure_hero_table(conn)
        rows = await conn.fetch("SELECT hero_key FROM house_heroes WHERE house_id=$1 ORDER BY assigned_at", player["house_id"])
    heroes = [_hero_public(r["hero_key"]) for r in rows if r["hero_key"] in HERO_REGISTRY]
    total = {}
    for hero in heroes:
        for b in hero["buffs"]:
            total[b["key"]] = round(total.get(b["key"], 0) + b["value"], 4)
    async with request.app["db"].acquire() as conn2:
        akeys = await _house_armor_keys(conn2, player["house_id"])
    for akey in akeys:
        for k, v in _armor_buff_dict(akey).items():
            total[k] = round(total.get(k, 0) + v, 4)
    summary = [{"key": k, "label": HERO_BUFF_LABELS.get(k, k), "value": v, "applied": k in HERO_APPLIED} for k, v in total.items()]
    return web.json_response({"ok": True, "heroes": heroes, "summary": summary})


# DODV96 season effects: each season lasts 2 game years (spring, summer, autumn, winter)
_DOD_SEASONS = ("spring", "summer", "autumn", "winter")
_DOD_SEASON_FX = {
    "spring": {"food": 1.25, "wood": 1.0, "stone": 1.0, "iron": 1.0, "coins": 1.0, "subjects": 1.2, "special": 1.0, "upkeep": 1.0},
    "summer": {"food": 1.1, "wood": 1.0, "stone": 1.0, "iron": 1.0, "coins": 1.15, "subjects": 1.0, "special": 1.0, "upkeep": 1.0},
    "autumn": {"food": 1.4, "wood": 1.1, "stone": 1.0, "iron": 1.0, "coins": 1.0, "subjects": 1.0, "special": 1.15, "upkeep": 1.0},
    "winter": {"food": 0.6, "wood": 0.85, "stone": 0.85, "iron": 0.85, "coins": 0.9, "subjects": 0.7, "special": 1.0, "upkeep": 1.25},
}


def _dod_season_of_year(year):
    return _DOD_SEASONS[((int(year) - 129) % 8) // 2]


def _dod_season_factors(end_year, elapsed):
    """Average multiplier per key over the settled years (end_year-elapsed+1 .. end_year)."""
    try:
        end_year = int(end_year); elapsed = int(elapsed)
    except (TypeError, ValueError):
        return None
    if elapsed <= 0:
        return None
    keys = _DOD_SEASON_FX["spring"].keys()
    sums = {k: 0.0 for k in keys}
    for y in range(end_year - elapsed + 1, end_year + 1):
        fx = _DOD_SEASON_FX[_dod_season_of_year(y)]
        for k in keys:
            sums[k] += fx[k]
    return {k: sums[k] / elapsed for k in keys}


def _apply_house_annual_income_raw(state, elapsed, special_region=None, is_warden=False, buffs=None, end_year=None):
    resources = state.setdefault("resources", {})
    special = resources.setdefault("specialGoods", {})
    buildings = state.setdefault("buildings", {})
    standard = [
        ("ماهیگیری", "food", 8), ("مزرعه", "food", 12),
        ("چوب‌بری", "wood", 14), ("معدن سنگ", "stone", 8),
        ("معدن آهن", "iron", 5), ("بازار", "coins", 80),
        ("شهر", "subjects", 3),
    ]
    totals = {}
    sf = _dod_season_factors(end_year, elapsed) or {}  # DODV96
    # Food is consumed only by the population and soldiers, never by buildings.
    subjects = max(0, int(resources.get("subjects", 0) or 0))
    troops = state.get("troops")
    if isinstance(troops, list):
        soldiers = sum(max(0, int(t.get("count", 0) or 0)) for t in troops if isinstance(t, dict))
    else:
        soldiers = max(0, int(state.get("army", 0) or 0))
    upkeep = ((subjects + 9) // 10 + int(((soldiers + 9) // 10) * _hero_upkeep_mult(buffs) + 1e-6)) * elapsed
    upkeep = int(upkeep * sf.get("upkeep", 1.0) + 1e-6)
    regional_bonus = {
        "west": {"coins": 1.3},
        "river": {"fishery": 1.5},
        "reach": {"farm": 1.5},
        "dorne": {"fishery": 2.0},
        "vale": {"stone": 1.5},
        "storm": {"wood": 1.5},
        "iron": {"iron": 1.5},
        "north": {"subjects": 1.5},
    }.get(special_region, {})
    warden_mult = WARDEN_INCOME_MULT if is_warden else 1.0
    for name, key, base in standard:
        level = _level(buildings, name)
        bkey = "fishery" if name == "ماهیگیری" else ("farm" if name == "مزرعه" else key)
        multiplier = regional_bonus.get(bkey, 1.0) * warden_mult * (_hero_income_mult(buffs, key) + (float((buffs or {}).get("farm_production", 0) or 0) if bkey == "farm" else 0.0))
        totals[key] = totals.get(key, 0) + int(level * base * multiplier * sf.get(key, 1.0) + 1e-6) * elapsed
    special_buildings = [
        ("north", "شکارگاه", "fur", [60,105,165,240,330]),
        ("vale", "دامداری پشمی", "wool", [90,165,255,375,525]),
        ("reach", "تاکستان", "wine", [75,135,210,300,420]),
        ("storm", "پرورشگاه اسب جنگی", "warhorses", [3,6,9,15,21]),
        ("dorne", "باغ ادویه", "spice", [60,105,165,240,345]),
        ("crown", "نمک‌زار", "salt", [90,165,255,375,510]),
        ("river", "باغ گیاهان دارویی", "herbs", [60,105,165,240,330]),
        ("iron", "معدن آهن سیاه", "blackIron", [45,90,150,225,315]),
        ("essos_silk", "کارگاه ابریشم", "silk", [60, 105, 165, 240, 330]),
        ("essos_glass", "شیشه‌گری", "glass", [45, 80, 125, 185, 255]),
        ("essos_leather", "دباغ‌خانه", "leather", [75, 135, 210, 300, 420]),
        ("essos_steel", "فولادسازی", "steel", [30, 55, 85, 125, 175]),
        ("essos_ivory", "انبار عاج", "ivory", [30, 55, 85, 125, 170]),
        ("essos_oil", "زیتون‌زار", "oil", [75, 135, 210, 300, 420]),
        ("essos_dye", "رنگرزی", "dye", [45, 80, 125, 185, 255]),
    ]
    for region, name, key, yields in special_buildings:
        if special_region != region:
            continue
        level = _level(buildings, name)
        if level:
            amount = int(yields[level-1] * warden_mult * _hero_income_mult(buffs, 'special') * sf.get('special', 1.0) + 1e-6) * elapsed
            if key == "warhorses":
                resources["warhorses"] = int(resources.get("warhorses", 0) or 0) + amount
            else:
                special[key] = int(special.get(key, 0) or 0) + amount
    for key, amount in totals.items():
        resources[key] = int(resources.get(key, 0) or 0) + amount
    resources["food"] = max(0, int(resources.get("food", 0) or 0) - upkeep)
    state["resources"] = resources
    state["buildings"] = buildings
    return state


def _canonical_house_resources(house_resources, game_resources):
    house_resources = house_resources if isinstance(house_resources, dict) else {}
    game_resources = game_resources if isinstance(game_resources, dict) else {}
    result = {
        "wood": 0, "stone": 0, "iron": 0, "coins": 0,
        "food": 0, "subjects": 0, "warhorses": 0,
    }
    result.update(game_resources)
    for key in ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses"):
        if key in house_resources:
            result[key] = house_resources[key]
    # Older versions stored warhorse-building output under specialGoods.
    # Fold that legacy stock into the canonical warehouse field.
    legacy_special = game_resources.get("specialGoods") or {}
    try:
        legacy_warhorses = max(0, int(legacy_special.get("warhorses", 0) or 0))
        result["warhorses"] = int(result.get("warhorses", 0) or 0) + legacy_warhorses
    except (TypeError, ValueError):
        pass
    special = {
        "fur": 0, "wool": 0, "wine": 0, "spice": 0, "herbs": 0, "salt": 0, "blackIron": 0, "silk": 0, "glass": 0, "leather": 0, "steel": 0, "ivory": 0, "oil": 0, "dye": 0,
    }
    special.update({k: v for k, v in legacy_special.items() if k != "warhorses"})
    for source, target in (("fur", "fur"), ("wool", "wool"), ("wine", "wine"),
                           ("spice", "spice"), ("herbs", "herbs"), ("salt", "salt"),
                           ("black_iron", "blackIron"), ("blackIron", "blackIron")):
        if source in house_resources:
            special[target] = house_resources[source]
    result["specialGoods"] = special
    return result


async def _settle_trade_contracts(conn, game_year):
    """Deliver accepted trade contracts once per game year, atomically per installment."""
    import json

    item_keys = {
        "چوب": "wood", "سنگ": "stone", "آهن": "iron", "غذا": "food",
        "اسب جنگی": "warhorses", "خز": "fur", "پشم": "wool", "سکه": "coins",
        "شراب": "wine", "ادویه": "spice", "گیاه دارویی": "herbs", "نمک": "salt", "آهن سیاه": "blackIron",
        **ESSOS_GOODS_FA,
    }
    special_keys = {"fur", "wool", "wine", "spice", "herbs", "salt", "blackIron", *ESSOS_GOOD_KEYS}
    house_cache = {}

    async def persist_house(house_id, cached):
        state = cached["state"]
        resources = cached["resources"]
        stored = cached["stored"]
        state["resources"] = resources
        for key in ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses"):
            if key in resources:
                stored[key] = resources[key]
        special = resources.get("specialGoods") or {}
        for source, target in (("fur", "fur"), ("wool", "wool"), ("wine", "wine"),
                               ("spice", "spice"), ("herbs", "herbs"), ("salt", "salt"),
                               ("blackIron", "black_iron")):
            if source in special:
                stored[target] = special[source]
        await conn.execute("""
            UPDATE houses
            SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW()
            WHERE id=$3
        """, json.dumps(state, ensure_ascii=False),
             json.dumps(stored, ensure_ascii=False), house_id)

    async def apply_breach_penalty(defaulter_id, beneficiary_id, amount):
        try:
            _disc = float((await _house_hero_buffs(conn, defaulter_id)).get("contract_discount", 0) or 0)
            amount = int(amount * (1 - max(0.0, min(0.5, _disc))))
        except Exception:
            pass
        if amount <= 0:
            return
        defaulter = house_cache.get(defaulter_id)
        beneficiary = house_cache.get(beneficiary_id)
        if not defaulter or not beneficiary:
            return
        available = max(0, int(defaulter["resources"].get("coins", 0) or 0))
        paid = min(available, amount)
        if paid <= 0:
            return
        defaulter["resources"]["coins"] = available - paid
        beneficiary["resources"]["coins"] = max(
            0, int(beneficiary["resources"].get("coins", 0) or 0)
        ) + paid
        await persist_house(defaulter_id, defaulter)
        await persist_house(beneficiary_id, beneficiary)

    contracts = await conn.fetch("""
        SELECT id, proposer_house_id, recipient_house_id,
               offered_item, offered_quantity, requested_item, requested_quantity,
               penalty_coins, start_year, end_year, last_settled_year
        FROM trade_contracts
        WHERE status='accepted' AND start_year IS NOT NULL AND end_year IS NOT NULL
          AND last_settled_year < LEAST($1, end_year)
        ORDER BY id
        FOR UPDATE
    """, int(game_year))

    for contract in contracts:
        proposer_id = int(contract["proposer_house_id"])
        recipient_id = int(contract["recipient_house_id"])
        for house_id in sorted({proposer_id, recipient_id}):
            if house_id not in house_cache:
                row = await conn.fetchrow("""
                    SELECT id, game_state, resources FROM houses
                    WHERE id=$1 FOR UPDATE
                """, house_id)
                if not row:
                    house_cache[house_id] = None
                    continue
                state = _json_object(row["game_state"])
                stored = _json_object(row["resources"])
                resources = _canonical_house_resources(stored, state.get("resources"))
                state["resources"] = resources
                house_cache[house_id] = {"state": state, "stored": stored, "resources": resources}

        proposer = house_cache.get(proposer_id)
        recipient = house_cache.get(recipient_id)
        if not proposer or not recipient:
            await conn.execute("UPDATE trade_contracts SET status='breached' WHERE id=$1", contract["id"])
            continue

        offered_key = item_keys.get(str(contract["offered_item"]))
        requested_key = item_keys.get(str(contract["requested_item"]))
        if not offered_key or not requested_key:
            await conn.execute("UPDATE trade_contracts SET status='breached' WHERE id=$1", contract["id"])
            continue

        last_year = max(int(contract["last_settled_year"] or contract["start_year"]),
                        int(contract["start_year"]))
        due_until = min(int(game_year), int(contract["end_year"]))
        for delivery_year in range(last_year + 1, due_until + 1):
            p_res = proposer["resources"]
            r_res = recipient["resources"]

            def read_stock(resources, key):
                if key in special_keys:
                    return max(0, int((resources.get("specialGoods") or {}).get(key, 0) or 0))
                return max(0, int(resources.get(key, 0) or 0))

            offered_amount = int(contract["offered_quantity"])
            requested_amount = int(contract["requested_quantity"])
            proposer_short = read_stock(p_res, offered_key) < offered_amount
            recipient_short = read_stock(r_res, requested_key) < requested_amount
            if proposer_short or recipient_short:
                await conn.execute(
                    "UPDATE trade_contracts SET status='breached' WHERE id=$1",
                    contract["id"],
                )
                # If exactly one side cannot meet its annual delivery, collect
                # the agreed penalty from that house and pay it to the other.
                # Collection is capped at the defaulter's available coin balance.
                if proposer_short != recipient_short:
                    defaulter_id = proposer_id if proposer_short else recipient_id
                    beneficiary_id = recipient_id if proposer_short else proposer_id
                    await apply_breach_penalty(
                        defaulter_id, beneficiary_id, int(contract["penalty_coins"] or 0)
                    )
                break

            def change_stock(resources, key, delta):
                if key in special_keys:
                    special = resources.setdefault("specialGoods", {})
                    special[key] = read_stock(resources, key) + delta
                else:
                    resources[key] = read_stock(resources, key) + delta

            change_stock(p_res, offered_key, -offered_amount)
            change_stock(r_res, offered_key, offered_amount)
            change_stock(r_res, requested_key, -requested_amount)
            change_stock(p_res, requested_key, requested_amount)

            for house_id, cached in ((proposer_id, proposer), (recipient_id, recipient)):
                await persist_house(house_id, cached)

            status = "completed" if delivery_year >= int(contract["end_year"]) else "accepted"
            await conn.execute("""
                UPDATE trade_contracts
                SET last_settled_year=$1, status=$2
                WHERE id=$3
            """, delivery_year, status, contract["id"])
            if status == "completed":
                break


async def _settle_all_house_annual_income(conn, game_year):
    import json
    rows = await conn.fetch(
        "SELECT id, name, game_state, resources, annual_income FROM houses ORDER BY id FOR UPDATE"
    )
    settled = 0
    for row in rows:
        state = _json_object(row["game_state"])
        house_resources = _json_object(row["resources"])
        state["resources"] = _canonical_house_resources(house_resources, state.get("resources"))
        food_changed = _settle_food_spoilage(state)
        current_year = int(game_year)
        last_year = int(state.get("_lastIncomeYear", 129) or 129)
        # A clock rollback/reset must not leave the income marker in the future.
        marker_corrected = last_year > current_year
        if marker_corrected:
            state["_lastIncomeYear"] = current_year
            last_year = current_year
        elapsed = max(0, current_year - last_year)
        if not elapsed and not food_changed and not marker_corrected:
            continue
        if elapsed:
            state = _apply_house_annual_income(
                state, elapsed, _house_special_region(row["name"]), _house_is_warden(row["name"]),
                buffs=await _house_hero_buffs(conn, row["id"]), end_year=current_year
            )
            state = _dod_apply_admin_bonus(state, row["annual_income"], elapsed)
            state["_lastIncomeYear"] = int(game_year)
        resources = state.get("resources") or {}
        special = resources.get("specialGoods") or {}
        for key in ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses"):
            if key in resources:
                house_resources[key] = resources[key]
        for key, source in (("fur", "fur"), ("wool", "wool"), ("wine", "wine"),
                            ("spice", "spice"), ("herbs", "herbs"), ("salt", "salt"), ("black_iron", "blackIron")):
            if source in special:
                house_resources[key] = special[source]
        await conn.execute(
            """
            UPDATE houses
            SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW()
            WHERE id=$3
            """,
            json.dumps(state, ensure_ascii=False),
            json.dumps(house_resources, ensure_ascii=False),
            row["id"],
        )
        settled += 1
    await _settle_trade_contracts(conn, int(game_year))
    return settled


def _storage_caps(state, buffs):
    town = _level(state.get("buildings") or {}, "شهر")
    b = buffs or {}
    tcap = float(b.get("treasury_capacity", 0) or 0)
    wcap = float(b.get("warehouse_capacity", 0) or 0)
    tcap = max(-0.5, min(2.0, tcap))
    wcap = max(-0.5, min(2.0, wcap))
    return int((20000 + 10000 * town) * (1 + tcap)), int((15000 + 8000 * town) * (1 + wcap))


def _apply_house_annual_income(state, elapsed, special_region=None, is_warden=False, buffs=None, end_year=None):
    """Annual income with storage caps: growth stops at the cap, existing stock is never removed."""
    res0 = (state.get("resources") or {})
    sp0 = (res0.get("specialGoods") or {})
    before = {k: int(res0.get(k, 0) or 0) for k in ("coins", "wood", "stone", "iron", "food", "warhorses")}
    before_sp = {k: int(v or 0) for k, v in sp0.items()}
    state = _apply_house_annual_income_raw(state, elapsed, special_region, is_warden, buffs, end_year=end_year)
    coin_cap, goods_cap = _storage_caps(state, buffs)
    res = state.setdefault("resources", {})
    for k, old in before.items():
        cap = coin_cap if k == "coins" else goods_cap
        res[k] = min(int(res.get(k, 0) or 0), max(old, cap))
    sp = res.setdefault("specialGoods", {})
    for k in list(sp.keys()):
        sp[k] = min(int(sp.get(k, 0) or 0), max(before_sp.get(k, 0), goods_cap))
    return state


def _clean_army_state(a):
    def ci(v, hi=100000000):
        try:
            n = int(v)
        except (TypeError, ValueError):
            return 0
        return max(0, min(hi, n))

    def cs(v, n=80):
        return str(v or "")[:n]

    def cdict(v):
        out = {}
        if isinstance(v, dict):
            for k, x in list(v.items())[:60]:
                out[cs(k, 40)] = {"count": ci(x.get("count"))} if isinstance(x, dict) else ci(x)
        return out
    troops = []
    raw = a.get("troops")
    for t in (raw[:100] if isinstance(raw, list) else []):
        if isinstance(t, dict):
            d = {k: cs(t.get(k)) for k in ("key", "category", "categoryLabel", "weaponId", "weaponName",
                                             "shieldId", "shieldName", "horseId", "horseName", "label")}
            d["count"] = ci(t.get("count"))
            troops.append(d)
    queue = []
    rq = a.get("trainQueue")
    for x in (rq[:10] if isinstance(rq, list) else []):
        if isinstance(x, dict):
            d = {k: cs(x.get(k)) for k in ("id", "cat", "catL", "w", "wn", "s", "sn", "h", "hn", "label")}
            d["q"] = ci(x.get("q"))
            for tk in ("started", "ends"):
                try:
                    d[tk] = float(x.get(tk) or 0)
                except (TypeError, ValueError):
                    d[tk] = 0.0
            queue.append(d)
    return {"troops": troops, "army": ci(a.get("army")), "equipment": cdict(a.get("equipment")),
            "fleet": cdict(a.get("fleet")), "siegeEquipment": cdict(a.get("siegeEquipment")), "trainQueue": queue}


def _settle_army_training(state, now_ms):
    a = state.get("army_state")
    if not isinstance(a, dict):
        return False
    q = a.get("trainQueue")
    if not isinstance(q, list) or not q:
        return False

    def ends(x):
        try:
            return float(x.get("ends") or 0)
        except (TypeError, ValueError):
            return 0.0
    done = [x for x in q if isinstance(x, dict) and ends(x) <= now_ms]
    if not done:
        return False
    a["trainQueue"] = [x for x in q if not (isinstance(x, dict) and ends(x) <= now_ms)]
    troops = a.setdefault("troops", [])
    for x in done:
        n = int(x.get("q") or 0)
        t = None
        for y in troops:
            if (y.get("category") == x.get("cat") and y.get("weaponId") == x.get("w")
                    and (y.get("shieldId") or "none") == (x.get("s") or "none")
                    and (y.get("horseId") or "none") == (x.get("h") or "none")):
                t = y
                break
        if t:
            t["count"] = int(t.get("count") or 0) + n
        else:
            troops.append({"key": "troop-%s-%s-%s-%s" % (x.get("cat"), x.get("w"), x.get("s"), x.get("h")),
                           "category": x.get("cat"), "categoryLabel": x.get("catL"), "weaponId": x.get("w"),
                           "weaponName": x.get("wn"), "shieldId": x.get("s"), "shieldName": x.get("sn"),
                           "horseId": x.get("h"), "horseName": x.get("hn"), "label": x.get("label"), "count": n})
        a["army"] = int(a.get("army") or 0) + n
    return True


async def _house_fleet(conn, hid, snap):
    gs = await conn.fetchval("SELECT game_state FROM houses WHERE id=$1", hid)
    a = _json_object(gs).get("army_state")
    if isinstance(a, dict) and isinstance(a.get("fleet"), dict):
        out = {}
        for k, v in a["fleet"].items():
            try:
                out[k] = int(v.get("count", 0)) if isinstance(v, dict) else int(v or 0)
            except (TypeError, ValueError):
                out[k] = 0
        return out
    return _json_object(snap).get("fleet") or {}


async def my_house_state_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    import json
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT game_state, resources, annual_income, game_state_updated_at FROM houses WHERE id=$1 FOR UPDATE", player["house_id"])
            if not row:
                return json_error("house_not_found", 404)
            state = _json_object(row["game_state"])
            house_resources = _json_object(row["resources"])
            state["resources"] = _canonical_house_resources(house_resources, state.get("resources"))
            updated_at = row["game_state_updated_at"]
            if not updated_at:
                updated_at = await conn.fetchval(
                    "UPDATE houses SET game_state_updated_at=NOW() WHERE id=$1 RETURNING game_state_updated_at",
                    player["house_id"],
                )
            clock = await read_game_clock(conn)
            changed = False
            changed = _settle_food_spoilage(state) or changed
            changed = _settle_army_training(state, __import__('time').time() * 1000) or changed
            if clock:
                if clock.get("is_running"):
                    import time
                    changed = _settle_house_build_queue(state, time.time() * 1000) or changed
                year = int(clock["game_year"])
                last_year = int(state.get("_lastIncomeYear", 129) or 129)
                # Keep a rolled-back game clock from blocking future annual income.
                if last_year > year:
                    state["_lastIncomeYear"] = year
                    last_year = year
                    changed = True
                elapsed = max(0, year - last_year)
                if elapsed:
                    state = _apply_house_annual_income(
                        state, elapsed, _house_special_region(player.get("house_name")), _house_is_warden(player.get("house_name")),
                        buffs=await _house_hero_buffs(conn, player["house_id"]), end_year=year
                    )
                    state = _dod_apply_admin_bonus(state, row["annual_income"], elapsed)
                    state["_lastIncomeYear"] = year
                    changed = True
            if changed:
                resources = state.get("resources") or {}
                special = resources.get("specialGoods") or {}
                for key in ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses"):
                    if key in resources:
                        house_resources[key] = resources[key]
                for key, source in (("fur", "fur"), ("wool", "wool"), ("wine", "wine"),
                                    ("spice", "spice"), ("herbs", "herbs"), ("salt", "salt"), ("black_iron", "blackIron")):
                    if source in special:
                        house_resources[key] = special[source]
                await conn.execute(
                    "UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
                    json.dumps(state, ensure_ascii=False), json.dumps(house_resources, ensure_ascii=False),
                    player["house_id"],
                )
                updated_at = await conn.fetchval("SELECT game_state_updated_at FROM houses WHERE id=$1", player["house_id"])
    return web.json_response({"ok": True, "state": state, "updated_at": updated_at.isoformat() if updated_at else None, "game_year": clock["game_year"] if clock else None})


async def my_house_state_update_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    if not player.get("house_id"):
        return json_error("house_not_assigned", 409)
    if await _resource_denied(request, player):  # DODV74
        return json_error("no_resource_permission", 403)
    import logging
    logging.warning("PUT_STATE player=%s house=%s", player.get("id"), player.get("house_id"))
    import json
    try:
        data = await request.json()
        if not isinstance(data, dict): return json_error("invalid_state")
        incoming = {}
        for key in ("resources", "buildings", "queue"):
            value = data.get(key)
            if not isinstance(value, (dict, list)): return json_error("invalid_state")
            incoming[key] = value
        for key in ("wood","stone","iron","coins","food","subjects","warhorses"):
            if key in incoming["resources"]:
                raw = incoming["resources"][key]
                if isinstance(raw, bool) or int(raw) < 0: return json_error("invalid_resource_amount")
                incoming["resources"][key] = int(raw)
        if not isinstance(incoming["resources"], dict) or not isinstance(incoming["buildings"], dict) or not isinstance(incoming["queue"], list): return json_error("invalid_state")
        _sg = incoming["resources"].get("specialGoods")
        if _sg is not None:
            if not isinstance(_sg, dict): return json_error("invalid_state")
            for _k in ("fur","wool","wine","spice","herbs","salt","blackIron","silk","glass","leather","steel","ivory","oil","dye"):
                if _k in _sg:
                    _raw = _sg[_k]
                    if isinstance(_raw, bool) or int(_raw) < 0: return json_error("invalid_resource_amount")
                    _sg[_k] = int(_raw)
        if len(incoming["queue"]) > 2: return json_error("invalid_build_queue")
        _as = data.get("army_state")
        if isinstance(_as, dict):
            incoming["army_state"] = _clean_army_state(_as)
    except (ValueError, TypeError):
        return json_error("invalid_state")
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            clock_row = await conn.fetchrow("SELECT is_running FROM game_clock WHERE id = 1")
            if not clock_row or not clock_row["is_running"]:
                logging.warning("PUT_STATE_BLOCKED game_not_running player=%s", player.get("id"))
                return json_error("game_not_running", 403)
            row = await conn.fetchrow("SELECT game_state, game_state_updated_at FROM houses WHERE id=$1 FOR UPDATE", player["house_id"])
            if not row: return json_error("house_not_found", 404)
            expected_updated_at = data.get("expected_updated_at")
            current_updated_at = row["game_state_updated_at"]
            if not current_updated_at or not expected_updated_at or expected_updated_at != current_updated_at.isoformat():
                return (__import__("logging").warning("PUT_STATE_STALE player=%s expected=%s current=%s", player.get("id"), expected_updated_at, current_updated_at.isoformat() if current_updated_at else None) or json_error("stale_house_state", 409))
            current = _json_object(row["game_state"])
            if player.get("role") not in ("house_leader", "admin"):  # DODV48: شروع ساخت‌وساز فقط رهبر
                _oq = current.get("queue") if isinstance(current.get("queue"), list) else []
                _on = [str(q.get("name")) for q in _oq if isinstance(q, dict)]
                for _q in incoming["queue"]:
                    if not isinstance(_q, dict) or str(_q.get("name")) not in _on or len(incoming["queue"]) > len(_oq):
                        return json_error("build_forbidden", 403)
            if "army_state" in incoming:
                _iss = _army_payment_issues(current, incoming["resources"], incoming["army_state"])
                if _iss:
                    logging.warning("ARMY_UNPAID player=%s house=%s %s", player.get("id"), player["house_id"], _iss)
                    try:
                        async with conn.transaction():
                            await _ensure_army_audit(conn)
                            await conn.execute(
                                "INSERT INTO army_audit (house_id, player_id, issues, enforced) VALUES ($1,$2,$3::jsonb,$4)",
                                player["house_id"], player["id"], json.dumps(_iss, ensure_ascii=False), ARMY_ENFORCE)
                    except Exception:
                        pass
                    if ARMY_ENFORCE:
                        return json_error("army_not_paid", 409)
            current.update(incoming)
            house_resources = _json_object(await conn.fetchval(
                "SELECT resources FROM houses WHERE id=$1", player["house_id"]
            ))
            resources = incoming["resources"]
            import logging
            for _k in ("wood","stone","iron","coins","food","subjects","warhorses"):
                _new = resources.get(_k)
                _old = int(house_resources.get(_k, 0) or 0)
                if isinstance(_new, int) and _new > _old:
                    logging.warning("RESOURCE_INCREASE player=%s house=%s %s %s->%s", player.get("id"), player["house_id"], _k, _old, _new)
            for key in ("wood", "stone", "iron", "coins", "food", "subjects", "warhorses"):
                if key in resources:
                    house_resources[key] = resources[key]
            special = resources.get("specialGoods") if isinstance(resources.get("specialGoods"), dict) else {}
            for source, target in (("fur", "fur"), ("wool", "wool"), ("wine", "wine"),
                                   ("spice", "spice"), ("herbs", "herbs"), ("salt", "salt"), ("blackIron", "black_iron")):
                if source in special:
                    house_resources[target] = special[source]
            await conn.execute(
                "UPDATE houses SET game_state=$1::jsonb, resources=$2::jsonb, game_state_updated_at=NOW() WHERE id=$3",
                json.dumps(current, ensure_ascii=False), json.dumps(house_resources, ensure_ascii=False),
                player["house_id"],
            )
            updated_at = await conn.fetchval("SELECT game_state_updated_at FROM houses WHERE id=$1", player["house_id"])
    return web.json_response({"ok": True, "updated_at": updated_at.isoformat() if updated_at else None})


_CLOCK_SETTLE_LOCK = None
_CLOCK_SETTLE_LAST = 0.0


async def game_clock_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    import asyncio, time as _time
    global _CLOCK_SETTLE_LOCK, _CLOCK_SETTLE_LAST
    async with request.app["db"].acquire() as conn:
        clock = await read_game_clock(conn)
    if not clock:
        return json_error("game_clock_unavailable", 503)
    # Settlement locks every house row, so never do it on each poll:
    # run it in the background at most once per 30 s, and answer immediately.
    if _CLOCK_SETTLE_LOCK is None:
        _CLOCK_SETTLE_LOCK = asyncio.Lock()
    if not _CLOCK_SETTLE_LOCK.locked() and _time.monotonic() - _CLOCK_SETTLE_LAST >= 30:
        _CLOCK_SETTLE_LAST = _time.monotonic()
        year = int(clock["game_year"])
        db = request.app["db"]

        async def _bg_settle():
            async with _CLOCK_SETTLE_LOCK:
                try:
                    async with db.acquire() as c2:
                        async with c2.transaction():
                            await _settle_all_house_annual_income(c2, year)
                except Exception as exc:
                    print("CLOCK_SETTLE_ERROR", repr(exc), flush=True)

        asyncio.get_running_loop().create_task(_bg_settle())
    return web.json_response({"ok": True, **clock})


async def admin_game_clock_start_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT is_running FROM game_clock WHERE id = 1 FOR UPDATE")
            if not row:
                return json_error("game_clock_unavailable", 503)
            if not row["is_running"]:
                await conn.execute("UPDATE game_clock SET is_running = TRUE, started_at = NOW() WHERE id = 1")
            clock = await read_game_clock(conn)
    try:
        globals()["_GC"].fire_game_start()  # DODCHATS
    except Exception:
        pass
    return web.json_response({"ok": True, **clock})


async def admin_game_clock_pause_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow("SELECT is_running, started_at FROM game_clock WHERE id = 1 FOR UPDATE")
            if not row:
                return json_error("game_clock_unavailable", 503)
            if row["is_running"] and row["started_at"]:
                await conn.execute("""
                    UPDATE game_clock
                    SET elapsed_seconds = elapsed_seconds + GREATEST(0, FLOOR(EXTRACT(EPOCH FROM (NOW() - started_at))))::BIGINT,
                        is_running = FALSE, started_at = NULL
                    WHERE id = 1
                """)
            clock = await read_game_clock(conn)
    return web.json_response({"ok": True, **clock})



async def game_state_control_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow("""
            SELECT c.reset_version, c.economy_reset_version, g.is_running
            FROM game_state_control c
            CROSS JOIN game_clock g
            WHERE c.id = 1 AND g.id = 1
        """)
    if not row:
        return json_error("game_state_control_unavailable", 503)
    return web.json_response({
        "ok": True,
        "reset_version": int(row["reset_version"]),
        "economy_reset_version": int(row["economy_reset_version"]),
        "is_running": bool(row["is_running"]),
    })


async def admin_reset_game_state_handler(request):
    player, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT reset_version FROM game_state_control WHERE id = 1 FOR UPDATE"
            )
            if not row:
                return json_error("game_state_control_unavailable", 503)
            next_version = int(row["reset_version"]) + 1
            await conn.execute(
                "UPDATE game_state_control SET reset_version = $1, updated_at = NOW() WHERE id = 1",
                next_version,
            )
            await conn.execute("UPDATE houses SET treasury = 0, food = 0")
            await conn.execute("UPDATE houses SET game_state='{}'::jsonb, game_state_updated_at=NULL")
            await conn.execute("""
                UPDATE game_clock
                SET game_year = 129, season = 'spring', is_running = FALSE,
                    started_at = NULL, elapsed_seconds = 0,
                    last_year_update = NULL, last_season_update = NULL
                WHERE id = 1
            """)
    return web.json_response({
        "ok": True,
        "reset_version": next_version,
        "game_year": 129,
        "season": "spring",
        "is_running": False,
        "message": "game_state_reset_to_defaults",
    })


async def admin_reset_economy_handler(request):
    player, error = await require_super_admin(request)
    if error is not None:
        return error
    async with request.app["db"].acquire() as conn:
        async with conn.transaction():
            row = await conn.fetchrow(
                "SELECT economy_reset_version FROM game_state_control WHERE id = 1 FOR UPDATE"
            )
            if not row:
                return json_error("game_state_control_unavailable", 503)
            next_version = int(row["economy_reset_version"]) + 1
            clock = await read_game_clock(conn)
            current_year = int((clock or {}).get("game_year") or 129)
            base_resources = {
                "wood": 1240, "stone": 680, "iron": 45, "coins": 910,
                "food": 120, "subjects": 38, "warhorses": 0,
            }
            regional_resource = {
                "west": ("coins", 1.3),
                "reach": ("food", 1.5),
                "river": ("food", 1.5),
                "storm": ("wood", 1.5),
                "vale": ("stone", 1.5),
                "iron": ("iron", 1.5),
                "north": ("subjects", 1.5),
                "dorne": ("food", 1.5),
            }
            import json
            await conn.execute(
                "UPDATE game_state_control SET economy_reset_version = $1, updated_at = NOW() WHERE id = 1",
                next_version,
            )
            houses = await conn.fetch("SELECT id, name FROM houses ORDER BY id FOR UPDATE")
            for house in houses:
                initial = dict(base_resources)
                region = _house_special_region(house["name"])
                bonus = regional_resource.get(region)
                if bonus:
                    key, factor = bonus
                    initial[key] = int(initial[key] * factor)
                default_resources = {
                    **initial,
                    "specialGoods": {
                        "fur": 0, "wool": 0, "wine": 0, "spice": 0, "herbs": 0,
                        "salt": 0, "blackIron": 0, "silk": 0, "glass": 0, "leather": 0, "steel": 0, "ivory": 0, "oil": 0, "dye": 0,
                    },
                }
                house_resources = {
                    **initial,
                    "fur": 0, "wool": 0, "wine": 0, "spice": 0, "herbs": 0,
                    "salt": 0, "black_iron": 0,
                }
                default_state = {
                    "resources": default_resources,
                    "buildings": {"مزرعه": 1, "چوب‌بری": 1, "معدن سنگ": 1, "شهر": 1},
                    "queue": [],
                    "_lastIncomeYear": current_year,
                }
                await conn.execute(
                    """
                    UPDATE houses
                    SET treasury = $1,
                        food = $2,
                        resources = $3::jsonb,
                        game_state = $4::jsonb,
                        game_state_updated_at = NOW()
                    WHERE id = $5
                    """,
                    initial["coins"], initial["food"],
                    json.dumps(house_resources, ensure_ascii=False),
                    json.dumps(default_state, ensure_ascii=False),
                    house["id"],
                )
    return web.json_response({
        "ok": True,
        "economy_reset_version": next_version,
        "game_year": current_year,
        "houses_reset": True,
        "message": "player_resources_and_buildings_reset",
    })


async def profiles_list_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    is_admin = bool(player.get("is_super_admin") and player.get("role") == "admin")
    async with request.app["db"].acquire() as conn:
        if is_admin:
            rows = await conn.fetch("""
                SELECT id, character_name, title, location, house, gender, dragon, owner_player_id
                FROM character_profiles ORDER BY character_name
            """)
        else:
            # The personal profile section lists only characters assigned to this player.
            # Public biographies remain available through /api/profiles/public (court pages).
            rows = await conn.fetch("""
                SELECT id, character_name, title, location, house, gender, dragon
                FROM character_profiles
                WHERE owner_player_id = $1
                ORDER BY character_name
            """, player["id"])
        profiles = [dict(row) for row in rows]
        players = []
        if is_admin:
            players = [dict(r) for r in await conn.fetch(
                "SELECT id, username FROM players ORDER BY username"
            )]
    return web.json_response({"ok": True, "profiles": profiles, "is_admin": is_admin, "players": players})


async def public_profiles_list_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    is_admin = bool(player.get("is_super_admin") and player.get("role") == "admin")
    async with request.app["db"].acquire() as conn:
        if is_admin:
            # Admin's new-player form must offer the full roster, including
            # characters that have not been assigned to any player yet.
            rows = await conn.fetch("""
                SELECT id, character_name, title, location, house
                FROM character_profiles
                ORDER BY character_name
            """)
        else:
            rows = await conn.fetch("""
                SELECT id, character_name, title, location, house
                FROM character_profiles
                WHERE owner_player_id IS NOT NULL AND house IS DISTINCT FROM 'شوالیه‌ها'
                ORDER BY character_name
            """)
    return web.json_response({"ok": True, "profiles": [dict(row) for row in rows]})


async def profile_detail_handler(request):
    player = await get_authenticated_player(request)
    if not player or not player.get("is_active"):
        return json_error("unauthorized", 401)
    try:
        profile_id = int(request.match_info["profile_id"])
    except (ValueError, TypeError):
        return json_error("invalid_profile_id")
    is_admin = bool(player.get("is_super_admin") and player.get("role") == "admin")
    async with request.app["db"].acquire() as conn:
        row = await conn.fetchrow("""
            SELECT id, character_name, biography, age, health, title, location,
                   spouse, gender, children, dragon, house, owner_player_id,
                   warfare, strength, skill, intelligence, strategy, command, charisma, diplomacy, management, faith,
                   sword, archery, spear, epic_line, faction, betrayal
            FROM character_profiles WHERE id = $1
        """, profile_id)
    if not row:
        return json_error("profile_not_found", 404)
    data = dict(row)
    owner_id = data.pop("owner_player_id")
    can_view_skills = is_admin or owner_id == player["id"]
    skills = None
    if can_view_skills:
        skills = {key: data.pop(key) for key in ("warfare", "strength", "skill", "intelligence", "strategy", "command", "charisma", "diplomacy", "management", "faith")}
    else:
        for key in ("warfare", "strength", "skill", "intelligence", "strategy", "command", "charisma", "diplomacy", "management", "faith"):
            data.pop(key, None)
    # فیلدهای خصوصی (جبهه، سطح خیانت، خط حماسی، مهارت سلاح‌ها): فقط صاحب شخصیت یا ادمین
    if can_view_skills:
        for key in ("sword", "archery", "spear"):
            skills[key] = data.pop(key, None)
        data["private"] = {key: data.pop(key, None) for key in ("epic_line", "faction", "betrayal")}
    else:
        for key in ("sword", "archery", "spear", "epic_line", "faction", "betrayal"):
            data.pop(key, None)
        data["private"] = None
    data["skills"] = skills
    data["is_owner"] = owner_id == player["id"]
    if is_admin:
        data["owner_player_id"] = owner_id
    return web.json_response({"ok": True, "profile": data})


async def admin_update_profile_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        profile_id = int(request.match_info["profile_id"])
        data = await request.json()
    except (ValueError, TypeError):
        return json_error("invalid_request")
    public_fields = ("biography", "age", "health", "title", "location", "spouse", "children", "dragon", "house")
    values = {}
    for key in public_fields:
        value = data.get(key)
        if value is not None:
            value = str(value).strip()
            if len(value) > (3000 if key == "biography" else 500):
                return json_error("field_too_long")
        values[key] = value or None
    gender = str(data.get("gender") or "unknown").strip().lower()
    if gender not in ("male", "female", "unknown"):
        return json_error("invalid_gender")
    owner_raw = data.get("owner_player_id")
    try:
        owner_id = int(owner_raw) if owner_raw not in (None, "") else None
    except (ValueError, TypeError):
        return json_error("invalid_owner")
    skill_data = data.get("skills") or {}
    skill_values = []
    for key in ("warfare", "strength", "skill", "intelligence", "strategy", "command", "charisma", "diplomacy", "management", "faith"):
        try:
            value = int(skill_data[key])
        except (KeyError, ValueError, TypeError):
            return json_error("invalid_skill")
        if value < 0 or value > 100:
            return json_error("invalid_skill")
        skill_values.append(value)
    async with request.app["db"].acquire() as conn:
        if owner_id is not None and not await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM players WHERE id = $1 AND is_active = TRUE)", owner_id
        ):
            return json_error("owner_not_found", 404)
        updated = await conn.fetchrow("""
            UPDATE character_profiles SET
                biography=$1, age=$2, health=$3, title=$4, location=$5,
                spouse=$6, children=$7, dragon=$8, house=$9, owner_player_id=$10,
                warfare=$11, strength=$12, skill=$13, intelligence=$14, strategy=$15, command=$16, charisma=$17,
                diplomacy=$18, management=$19, faith=$20,
                gender=$21, updated_at=NOW()
            WHERE id=$22 RETURNING id, character_name, gender
        """, *(values[k] for k in public_fields), owner_id, *skill_values, gender, profile_id)
    if not updated:
        return json_error("profile_not_found", 404)
    return web.json_response({"ok": True, "profile": dict(updated)})

async def admin_assign_profile_owner_handler(request):
    admin, error = await require_super_admin(request)
    if error is not None:
        return error
    try:
        profile_id = int(request.match_info["profile_id"])
        data = await request.json()
        owner_raw = data.get("owner_player_id")
        owner_id = int(owner_raw) if owner_raw not in (None, "") else None
    except (ValueError, TypeError):
        return json_error("invalid_request")
    async with request.app["db"].acquire() as conn:
        if owner_id is not None and not await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM players WHERE id = $1 AND is_active = TRUE)", owner_id
        ):
            return json_error("owner_not_found", 404)
        updated = await conn.fetchrow("""
            UPDATE character_profiles
            SET owner_player_id = $1, updated_at = NOW()
            WHERE id = $2
            RETURNING id, character_name, owner_player_id
        """, owner_id, profile_id)
    if not updated:
        return json_error("profile_not_found", 404)
    return web.json_response({"ok": True, "profile": dict(updated)})


_INDEX_GZ_CACHE = {"mtime": None, "raw": b"", "gz": b""}


async def asset_handler(request):
    # Static images extracted from the game shell; names are content hashes, so they can be cached forever.
    import re as _re
    name = request.match_info["name"]
    if not _re.fullmatch(r"[A-Za-z0-9._-]+", name):
        return web.Response(status=404)
    path = WEBAPP_FILE.parent / "img" / name
    if not path.is_file():
        return web.Response(status=404)
    return web.FileResponse(path, headers={"Cache-Control": "public, max-age=31536000, immutable"})


async def index_handler(request):
    # Always revalidate the game shell so embedded browsers do not keep an old menu/pages bundle.
    # The 1MB shell is gzip-compressed once per file change to keep slow tunnels usable.
    import gzip
    headers = {
        "Cache-Control": "no-cache, max-age=0, must-revalidate",
        "Pragma": "no-cache",
        "Expires": "0",
        "Content-Type": "text/html; charset=utf-8",
        "Vary": "Accept-Encoding",
    }
    mtime = WEBAPP_FILE.stat().st_mtime
    if _INDEX_GZ_CACHE["mtime"] != mtime:
        raw = WEBAPP_FILE.read_bytes()
        _INDEX_GZ_CACHE.update(mtime=mtime, raw=raw, gz=gzip.compress(raw, 6))
    etag = '"%s-%s"' % (int(mtime * 1000), len(_INDEX_GZ_CACHE["raw"]))
    headers["ETag"] = etag
    if request.headers.get("If-None-Match") == etag:
        return web.Response(status=304, headers={"ETag": etag, "Cache-Control": headers["Cache-Control"]})
    if "gzip" in request.headers.get("Accept-Encoding", "").lower():
        headers["Content-Encoding"] = "gzip"
        return web.Response(body=_INDEX_GZ_CACHE["gz"], headers=headers)
    return web.Response(body=_INDEX_GZ_CACHE["raw"], headers=headers)


async def _dod_on_startup_once(app):
    global db_pool
    app["db"] = await asyncpg.create_pool(
        DATABASE_URL,
        min_size=2,
        max_size=10,
        max_inactive_connection_lifetime=45,
        timeout=30,
        statement_cache_size=0,
        ssl=(None if os.getenv("DB_SSL","require").strip().lower() in ("disable","off","false","0","no") else "require"),
    )
    db_pool = app["db"]
    async with app["db"].acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS houses (
                id BIGSERIAL PRIMARY KEY,
                name VARCHAR(100) NOT NULL UNIQUE,
                sigil TEXT,
                castle VARCHAR(150),
                treasury BIGINT NOT NULL DEFAULT 0,
                food BIGINT NOT NULL DEFAULT 0,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("ALTER TABLE houses ADD COLUMN IF NOT EXISTS resources JSONB NOT NULL DEFAULT '{}'::jsonb")
        await conn.execute("ALTER TABLE houses ADD COLUMN IF NOT EXISTS annual_income JSONB NOT NULL DEFAULT '{}'::jsonb")
        await conn.execute("ALTER TABLE houses ADD COLUMN IF NOT EXISTS game_state JSONB NOT NULL DEFAULT '{}'::jsonb")
        await conn.execute("ALTER TABLE houses ADD COLUMN IF NOT EXISTS game_state_updated_at TIMESTAMPTZ")
        # Bootstrap the player tables on a brand-new database before any queries use them.
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS players (
                id BIGSERIAL PRIMARY KEY,
                username VARCHAR(50) NOT NULL UNIQUE,
                password_hash TEXT NOT NULL DEFAULT '',
                telegram_id BIGINT UNIQUE,
                role VARCHAR(30) NOT NULL DEFAULT 'player',
                house_id BIGINT REFERENCES houses(id),
                castle_name VARCHAR(150),
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                is_super_admin BOOLEAN NOT NULL DEFAULT FALSE,
                telegram_auth_date BIGINT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CHECK (role IN ('admin', 'player', 'house_leader', 'treasurer'))
            )
        """)
        await conn.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS castle_name VARCHAR(150)")
        await conn.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS is_super_admin BOOLEAN NOT NULL DEFAULT FALSE")
        await conn.execute("ALTER TABLE players ADD COLUMN IF NOT EXISTS telegram_auth_date BIGINT")
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS player_sessions (
                id BIGSERIAL PRIMARY KEY,
                player_id BIGINT NOT NULL REFERENCES players(id) ON DELETE CASCADE,
                session_token_hash TEXT NOT NULL UNIQUE,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                expires_at TIMESTAMPTZ NOT NULL,
                revoked_at TIMESTAMPTZ
            )
        """)
        await conn.execute("ALTER TABLE player_sessions ADD COLUMN IF NOT EXISTS ip_address VARCHAR(64)")
        await conn.execute("ALTER TABLE player_sessions ADD COLUMN IF NOT EXISTS user_agent TEXT")
        await conn.execute("ALTER TABLE player_sessions ADD COLUMN IF NOT EXISTS install_id VARCHAR(80)")
        await conn.execute("ALTER TABLE player_sessions ADD COLUMN IF NOT EXISTS last_seen_at TIMESTAMPTZ")
        await conn.execute("UPDATE player_sessions SET last_seen_at = created_at WHERE last_seen_at IS NULL")
        await conn.execute("CREATE INDEX IF NOT EXISTS player_sessions_install_created_idx ON player_sessions (install_id, created_at DESC)")
        await conn.execute("CREATE INDEX IF NOT EXISTS player_sessions_player_idx ON player_sessions (player_id)")
        await conn.execute("CREATE INDEX IF NOT EXISTS player_sessions_ip_created_idx ON player_sessions (ip_address, created_at DESC)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS desktop_login_requests (
                code VARCHAR(80) PRIMARY KEY,
                expires_at TIMESTAMPTZ NOT NULL,
                telegram_id BIGINT,
                player_id BIGINT REFERENCES players(id) ON DELETE CASCADE,
                session_token TEXT,
                approved_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS desktop_login_requests_expiry_idx ON desktop_login_requests (expires_at)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS telegram_login_requests (
                telegram_id BIGINT PRIMARY KEY,
                telegram_username VARCHAR(64) NOT NULL DEFAULT '',
                first_name VARCHAR(128) NOT NULL DEFAULT '',
                last_name VARCHAR(128) NOT NULL DEFAULT '',
                first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                attempt_count INTEGER NOT NULL DEFAULT 1
            )
        """)
        await conn.execute(
            "DELETE FROM telegram_login_requests WHERE last_seen_at < NOW() - INTERVAL '30 days'"
        )

        # Create player rows for known court members who do not yet have an account.
        # If a display name is already taken by another account, keep it unique by
        # suffixing the Telegram ID; never reassign an existing player's Telegram ID.
        for telegram_id, character_name in COURT_PLAYER_ACCOUNTS:
            await conn.execute(
                """
                INSERT INTO players
                    (username, password_hash, telegram_id, role, is_active, is_super_admin)
                SELECT
                    CASE
                        WHEN EXISTS (
                            SELECT 1 FROM players
                            WHERE LOWER(username) = LOWER($2)
                        )
                        THEN LEFT($2, 35) || '_' || $1::text
                        ELSE $2
                    END,
                    '', $1::bigint, 'player', TRUE, FALSE
                WHERE NOT EXISTS (
                    SELECT 1 FROM players WHERE telegram_id = $1::bigint
                )
                ON CONFLICT DO NOTHING
                """,
                str(telegram_id), character_name,
            )

        # Keep the existing Karhold member's display name in sync.
        await conn.execute(
            "UPDATE players SET username = $1 WHERE telegram_id = $2::bigint",
            "Assis Karstark", 8772075836,
        )
        await conn.execute(
            "UPDATE players SET username = $1 WHERE telegram_id = $2::bigint",
            "Roderick Dustin", 6008315341,
        )
        await conn.execute(
            "UPDATE players SET username = $1 WHERE telegram_id = $2::bigint",
            "Karent Crakehall", 7066209583,
        )
        for display_name, member_id in (
            ("Jason Lannister", 7355922500),
            ("Tyland Lannister", 7865635509),
            ("Loren Lannister", 7379737762),
            ("Johanna Lannister", 1606528421),
        ):
            await conn.execute(
                "UPDATE players SET username = $1 WHERE telegram_id = $2::bigint",
                display_name, member_id,
            )

        # Provision the explicitly configured owner account as super-admin.
        super_admin_telegram_id = os.getenv("SUPER_ADMIN_TELEGRAM_ID", "").strip()
        if super_admin_telegram_id.isdigit() and int(super_admin_telegram_id) > 0:
            await conn.execute(
                """
                INSERT INTO players (username, telegram_id, role, is_active, is_super_admin)
                VALUES ($1, $2, 'admin', TRUE, TRUE)
                ON CONFLICT (telegram_id) DO UPDATE
                SET role = 'admin', is_active = TRUE, is_super_admin = TRUE
                """,
                f"superadmin_{super_admin_telegram_id}", int(super_admin_telegram_id),
            )

        for house_name, castle_name in HOUSE_SEEDS:
            await conn.execute(
                """
                INSERT INTO houses (name, castle)
                VALUES ($1, $2)
                ON CONFLICT (name) DO NOTHING
                """,
                house_name, castle_name,
            )
        # Give the flagged super-admin account a default house. This uses the
        # database role flag as the source of truth rather than assuming its
        # players.id is a particular value. Existing house choices are preserved.
        await conn.execute(
            """
            UPDATE players
            SET house_id = (SELECT id FROM houses WHERE name = 'تارگرین')
            WHERE is_super_admin = TRUE AND role = 'admin' AND house_id IS NULL
            """
        )
        for telegram_id, house_name in PLAYER_HOUSE_ASSIGNMENTS:
            await conn.execute(
                """
                UPDATE players
                SET house_id = (SELECT id FROM houses WHERE name = $2)
                WHERE telegram_id = $1
                """,
                telegram_id, house_name,
            )
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS app_migrations (
                migration_key VARCHAR(150) PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        needs_castle_backfill = not await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM app_migrations WHERE migration_key = 'castle-house-defaults-v1')"
        )
        if needs_castle_backfill:
            await conn.execute("""
                UPDATE players p
                SET castle_name = h.castle
                FROM houses h
                WHERE p.house_id = h.id
            """)
            await conn.execute(
                "INSERT INTO app_migrations (migration_key) VALUES ('castle-house-defaults-v1') ON CONFLICT DO NOTHING"
            )
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS character_profiles (
                id BIGSERIAL PRIMARY KEY,
                character_name VARCHAR(180) NOT NULL UNIQUE,
                biography TEXT,
                age VARCHAR(80),
                health VARCHAR(200),
                title VARCHAR(300),
                location VARCHAR(200),
                spouse VARCHAR(300),
                gender VARCHAR(10) NOT NULL DEFAULT 'unknown' CHECK (gender IN ('male','female','unknown')),
                children TEXT,
                dragon VARCHAR(180),
                house VARCHAR(180),
                owner_player_id BIGINT REFERENCES players(id) ON DELETE SET NULL,
                warfare INTEGER NOT NULL DEFAULT 50 CHECK (warfare BETWEEN 0 AND 100),
                strength INTEGER NOT NULL DEFAULT 50 CHECK (strength BETWEEN 0 AND 100),
                skill INTEGER NOT NULL DEFAULT 50 CHECK (skill BETWEEN 0 AND 100),
                strategy INTEGER NOT NULL DEFAULT 50 CHECK (strategy BETWEEN 0 AND 100),
                command INTEGER NOT NULL DEFAULT 50 CHECK (command BETWEEN 0 AND 100),
                charisma INTEGER NOT NULL DEFAULT 50 CHECK (charisma BETWEEN 0 AND 100),
                intelligence INTEGER NOT NULL DEFAULT 50 CHECK (intelligence BETWEEN 0 AND 100),
                diplomacy INTEGER NOT NULL DEFAULT 50 CHECK (diplomacy BETWEEN 0 AND 100),
                management INTEGER NOT NULL DEFAULT 50 CHECK (management BETWEEN 0 AND 100),
                faith INTEGER NOT NULL DEFAULT 50 CHECK (faith BETWEEN 0 AND 100),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("ALTER TABLE character_profiles ADD COLUMN IF NOT EXISTS gender VARCHAR(10) NOT NULL DEFAULT 'unknown'")
        for stat in ("strength", "skill", "strategy", "command", "charisma"):
            await conn.execute(f"ALTER TABLE character_profiles ADD COLUMN IF NOT EXISTS {stat} INTEGER NOT NULL DEFAULT 50 CHECK ({stat} BETWEEN 0 AND 100)")
        # Canonical gender tags for the named characters in the current roster.
        await conn.execute("""
            UPDATE character_profiles SET gender='female', updated_at=NOW()
            WHERE gender='unknown' AND lower(character_name) = ANY($1::text[])
        """, [
            'helaena targaryen','alicent hightower','rhaenyra targaryen',
            'rhaenys targaryen','baela targaryen','rhaena targaryen',
            'mysaria','laena velaryon','jeyne arryn','alys rivers',
            'sabitha frey','black aly blackwood','netties',
            'florence fossoway','elinda massey','lady sam',
            'marilda of hull','aemma arryn','ysilla royce',
            'cassella vaith','nymeria sand','tyene sand',
            'tansy tully','sara snow','alys karstark','johanna lannister',
            'jancia fossoway','cassandra baratheon','aliandra martell',
            'coryanne martell','delonne allyrion'
        ])
        await conn.execute("""
            UPDATE character_profiles SET gender='male', updated_at=NOW()
            WHERE gender='unknown' AND lower(character_name) = ANY($1::text[])
        """, [
            'aegon ii targaryen','aemond targaryen','daeron targaryen',
            'alf white','ulf white','daemon targaryen','jacaerys velaryon',
            'hugh hammer','corlys velaryon','adam velaryon','addam velaryon',
            'alyn velaryon','bartimos celtigar','lord reynald darklyn','ynald darklyn',
            'criston cole','arryk cargyll','erryk cargyll','ser luthor largent',
            'lorent marbrand','ser lorent marbrand','willam royce','ser willam royce','steffon darklyn','ser steffon darklyn',
            'otto hightower','gwayne hightower','orwyle','tyland lannister',
            'jasper wylde','borros baratheon','cregan stark','jacaerys velaryon',
            'robert arryn','gerold royce','harrold westerling',
            'hugh of the vale','oscar tully','grover tully','edmure tully',
            'elmo tully','benjicot blackwood','samwell blackwood',
            'lorent marbrand','garmund hightower','hobert hightower',
            'lord beesbury','lyman beesbury','jason lannister',
            'tyland lannister','addam of hull','qarlo',
            'ormund hightower','jon roxton','ser jon roxton','gwayne hightower','ser gwayne hightower',
            'kermit tully','amos bracken','forrest frey','cregan stark',
            'rickon stark','benjen stark','harmond umber','roderick dustin',
            'loreon lannister','clarrent crakehall','humphrey lefford',
            'lyonel tyrell','loras tyrell','leo tyrell','alan tarly',
            'garth redwyne','royce baratheon','royce caron','byron swann',
            'willis fell','arnold arryn','joffrey arryn','yorbert royce',
            'leowyn corbray','qoren martell','anders yronwood',
            'franklyn fowler','edric dayne','dalton greyjoy','veron greyjoy',
            'harras harlaw','ser harras harlaw','lorren blacktyde','gorold goodbrother'
        ])
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS marriage_proposals (
                id BIGSERIAL PRIMARY KEY,
                groom_player_id BIGINT NOT NULL REFERENCES players(id) ON DELETE CASCADE,
                bride_player_id BIGINT NOT NULL REFERENCES players(id) ON DELETE CASCADE,
                groom_profile_id BIGINT NOT NULL REFERENCES character_profiles(id),
                bride_profile_id BIGINT NOT NULL REFERENCES character_profiles(id),
                status VARCHAR(20) NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','accepted','rejected','cancelled')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                responded_at TIMESTAMPTZ
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS marriage_proposals_inbox_idx ON marriage_proposals (bride_player_id,status,created_at DESC)")
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS marriages (
                id BIGSERIAL PRIMARY KEY,
                groom_player_id BIGINT NOT NULL REFERENCES players(id),
                bride_player_id BIGINT NOT NULL REFERENCES players(id),
                groom_profile_id BIGINT NOT NULL UNIQUE REFERENCES character_profiles(id),
                bride_profile_id BIGINT NOT NULL UNIQUE REFERENCES character_profiles(id),
                ceremony_level VARCHAR(20),
                ceremony_at TIMESTAMPTZ,
                satisfaction_bonus INTEGER NOT NULL DEFAULT 0,
                satisfaction_expires_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CHECK (ceremony_level IS NULL OR ceremony_level IN ('ordinary','noble','royal'))
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS wedding_invitations (
                id BIGSERIAL PRIMARY KEY,
                marriage_id BIGINT NOT NULL REFERENCES marriages(id) ON DELETE CASCADE,
                invited_player_id BIGINT NOT NULL REFERENCES players(id) ON DELETE CASCADE,
                response VARCHAR(20) NOT NULL DEFAULT 'pending'
                    CHECK (response IN ('pending','attending','declined')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                UNIQUE (marriage_id, invited_player_id)
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS wedding_gifts (
                id BIGSERIAL PRIMARY KEY,
                invitation_id BIGINT NOT NULL REFERENCES wedding_invitations(id) ON DELETE CASCADE,
                sender_player_id BIGINT NOT NULL REFERENCES players(id),
                item_name VARCHAR(100) NOT NULL,
                quantity BIGINT NOT NULL CHECK (quantity > 0),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("""
            INSERT INTO character_profiles
                (character_name, title, dragon, house, location, warfare, intelligence, diplomacy, management, faith)
            VALUES
                ('Aegon II Targaryen', 'پادشاه وستروس', 'Sunfyre', 'تارگرین', 'بارانداز پادشاه', 65, 58, 55, 62, 50),
                ('Aemond Targaryen', 'شاهزاده تارگرین', 'Vhagar', 'تارگرین', 'بارانداز پادشاه', 92, 76, 58, 68, 45),
                ('Helaena Targaryen', 'ملکه', 'Dreamfyre', 'تارگرین', 'بارانداز پادشاه', 25, 80, 60, 50, 65),
                ('Daeron Targaryen', 'شاهزاده تارگرین', 'Tessarion', 'تارگرین', 'آب‌دشت', 75, 70, 65, 60, 55),
                ('Alicent Hightower', 'ملکه مادر', NULL, 'های‌تاور', 'بارانداز پادشاه', 25, 85, 90, 80, 85),
                ('Alf White', 'اژدهاسوار', 'Silverwing', NULL, NULL, 70, 60, 50, 45, 40),
                ('Rhaenyra Targaryen', 'مدعی تاج‌وتخت', 'Syrax', 'تارگرین', 'دراگون‌استون', 55, 80, 88, 75, 60),
                ('Daemon Targaryen', 'شاهزاده تارگرین', 'Caraxes', 'تارگرین', 'دراگون‌استون', 95, 78, 60, 65, 30),
                ('Jacaerys Velaryon', 'شاهزاده', 'Vermax', 'ولاریون', 'دراگون‌استون', 72, 82, 85, 70, 55),
                ('Rhaenys Targaryen', 'شاهزاده‌خانم', 'Meleys', 'تارگرین', 'دراگون‌استون', 80, 85, 82, 78, 50),
                ('Baela Targaryen', 'شاهزاده‌خانم', 'Moondancer', 'تارگرین', 'دراگون‌استون', 75, 70, 65, 55, 45),
                ('Rhaena Targaryen', 'شاهزاده‌خانم', 'Sheepstealer', 'تارگرین', 'دراگون‌استون', 55, 75, 70, 60, 50),
                ('Hugh Hammer', 'اژدهاسوار سیاه‌ها', 'Vermithor', NULL, NULL, 80, 55, 45, 50, 35),
                ('Corlys Velaryon', 'فرمانده ناوگان و لرد مدرفت', NULL, 'ولاریون', 'دراگون‌استون', 78, 88, 90, 95, 50),
                ('Adam Velaryon', 'اژدهاسوار', 'Seasmoke', 'ولاریون', 'دراگون‌استون', 78, 65, 60, 55, 40),
                ('Alyn Velaryon', 'دریانورد و وارث ولاریون', NULL, 'ولاریون', 'دراگون‌استون', 60, 70, 75, 70, 45),
                ('Bartimos Celtigar', 'لرد خاندان سلتیگار', NULL, 'سلتیگار', 'جزیره پنجه', 55, 75, 70, 78, 50),
                ('Lord Reynald Darklyn', 'لرد خاندان دارکلین', NULL, 'دارکلین', 'داسکندیل', 65, 70, 75, 78, 50)
            ON CONFLICT (character_name) DO NOTHING
        """)
        ESSOS_CHARS = [
            ('شاراکو لوهار','لرد دریاسالار لیس','male','لیس','لیس',70,85,88,80),
            ('ماروسو دالیس','بدون سمت','male','لیس','لیس',78,55,50,45),
            ('لیسانا مار','بدون سمت','female','لیس','لیس',30,88,70,55),
            ('ویلاریو کوران','بدون سمت','male','لیس','لیس',25,60,62,85),
            ('بلاریو تارسکو','آرکون تایروش','male','تایروش','تایروش',55,75,82,78),
            ('فرزو ویلانی','بدون سمت','male','تایروش','تایروش',80,52,48,50),
            ('تایسا اورتان','بدون سمت','female','تایروش','تایروش',35,86,65,50),
            ('دومینو کاسالیس','بدون سمت','male','تایروش','تایروش',22,58,60,84),
            ('تاوارو کسان','مگیستر ارشد میر','male','میر','میر',60,80,78,82),
            ('بالتازار مورو','بدون سمت','male','میر','میر',82,50,45,48),
            ('سیرا اوسترین','بدون سمت','female','میر','میر',28,90,68,52),
            ('رینیتو فالکو','بدون سمت','male','میر','میر',24,62,64,86),
            ('رجیو هاراتیس','شاهزاده پنتوس','male','پنتوس','پنتوس',50,82,85,78),
            ('لوچو ساندری','بدون سمت','male','پنتوس','پنتوس',78,54,52,46),
            ('کاردو ویسانی','بدون سمت','male','پنتوس','پنتوس',32,87,66,50),
            ('تیبریو گلانتی','بدون سمت','male','پنتوس','پنتوس',22,60,64,85),
            ('وارو آنتاریون','سی\u200cلرد براووس','male','براووس','براووس',62,85,86,92),
            ('ارکو لوتان','بدون سمت','male','براووس','براووس',84,50,46,48),
            ('مارا ترالیا','بدون سمت','female','براووس','براووس',30,92,70,52),
            ('پالو کومیتیس','بدون سمت','male','براووس','براووس',20,70,66,95),
            ('دورگو فاریو','تریارک ولانتیس','male','ولانتیس','ولانتیس',58,78,84,80),
            ('گاروس تارنی','بدون سمت','male','ولانتیس','ولانتیس',88,48,45,46),
            ('ایزارو','بدون سمت','male','ولانتیس','ولانتیس',20,84,72,50),
            ('سامیرو کولانتیس','بدون سمت','male','ولانتیس','ولانتیس',24,62,66,84),
            ('راکالیو ریندون','پادشاه دزدان دریایی سنگ\u200cهای پله','male','سنگ\u200cهای پله','سنگ\u200cهای پله',85,70,55,60),
            ('ورگو سالتیر','بدون سمت','male','سنگ\u200cهای پله','سنگ\u200cهای پله',86,45,40,40),
            ('ساموس آلتیری','بدون سمت','male','سنگ\u200cهای پله','سنگ\u200cهای پله',40,84,58,45),
            ('مارتینو کراش','بدون سمت','male','سنگ\u200cهای پله','سنگ\u200cهای پله',30,55,60,80),
            ('خال موریو','خال قبیله دوتراکی','male','دوتراکی','وایس دوتراک',90,60,50,55),
            ('ریگو','بدون سمت','male','دوتراکی','وایس دوتراک',88,45,40,40),
            ('اِسا','بدون سمت','female','دوتراکی','وایس دوتراک',75,60,50,45),
            ('ماگارو','بدون سمت','male','دوتراکی','وایس دوتراک',40,55,60,78),
        ]
        for _c in ESSOS_CHARS:
            await conn.execute(
                """
                INSERT INTO character_profiles
                    (character_name, title, gender, house, location, warfare, intelligence, diplomacy, management)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)
                ON CONFLICT (character_name) DO NOTHING
                """, *_c)
        await conn.execute("""
            INSERT INTO character_profiles
                (character_name, biography, title, location, house)
            VALUES
                ('سپتون اعظم',
                 'رهبر عالی ایمان هفتگان و عالی‌ترین مقام مذهبی وستروس.',
                 'سپتون اعظم', 'کینگزلندینگ', 'ایمان هفتگان')
            ON CONFLICT (character_name) DO UPDATE SET
                title = EXCLUDED.title,
                location = EXCLUDED.location,
                house = EXCLUDED.house,
                biography = CASE
                    WHEN character_profiles.biography IS NULL
                      OR character_profiles.biography = 'شرح کامل این شخصیت هنوز توسط مدیر بازی ثبت نشده است.'
                    THEN EXCLUDED.biography
                    ELSE character_profiles.biography
                END,
                updated_at = NOW()
        """)
        # Normalize legacy English spellings to the canonical names used by the
        # selectable character roster. Run before roster seeding so ownership and
        # profile details stay attached to the canonical profile.
        for legacy_name, canonical_name in (
            ("Adam Velaryon", "Addam Velaryon"),
            ("Alf White", "Ulf White"),
            ("Lord Reynald Darklyn", "Ynald Darklyn"),
        ):
            await conn.execute("""
                UPDATE character_profiles AS legacy
                SET character_name = $2, updated_at = NOW()
                WHERE legacy.character_name = $1
                  AND NOT EXISTS (
                      SELECT 1 FROM character_profiles AS canonical
                      WHERE canonical.character_name = $2
                  )
            """, legacy_name, canonical_name)
        # DODV26
        await conn.execute("""
            UPDATE character_profiles AS a
            SET character_name = replace(replace(a.character_name, 'آلف', 'اولف'), 'Alf', 'Ulf'), updated_at = NOW()
            WHERE (a.character_name LIKE '%آلف وایت%' OR a.character_name LIKE '%Alf White%')
              AND NOT EXISTS (SELECT 1 FROM character_profiles b
                              WHERE b.character_name = replace(replace(a.character_name, 'آلف', 'اولف'), 'Alf', 'Ulf'))
        """)
        await conn.execute("""
            UPDATE character_profiles SET house = 'شوالیه‌ها', updated_at = NOW()
            WHERE (character_name ILIKE '%Steffon Darklyn%' OR character_name LIKE '%استفون دارکلین%')
              AND owner_player_id IS NULL AND house IS DISTINCT FROM 'شوالیه‌ها'
        """)
        # DODV90: ویژگی‌های شخصیت‌ها طبق کتاب «آتش و خون» و داستان (یک‌بار؛ بعد از آن ویرایش مدیر محفوظ است)
        await conn.execute("CREATE TABLE IF NOT EXISTS dod_migr(k TEXT PRIMARY KEY)")
        if await conn.fetchval("INSERT INTO dod_migr(k) VALUES('v90_char_stats') ON CONFLICT DO NOTHING RETURNING 1"):
            _V90 = {k: v for k, v in _DOD_V90_STATS.items()}
            _rows = await conn.fetch("SELECT id, character_name, warfare, strength, skill, intelligence, strategy, command, charisma, diplomacy, management, faith FROM character_profiles")
            for _r in _rows:
                _n = _r["character_name"] or ""
                _k = (_n.split("|")[-1] if "|" in _n else _n).strip().lower()
                _st = _V90.get(_k)
                if _st is None:
                    _ps = [_p.strip().lower() for _p in _n.split("|")]
                    for _p in _ps:
                        if _p in _V90: _st = _V90[_p]; break
                if _st is None:
                    # شخصیت‌های اسوس: اگر سه ویژگی تازه هنوز پیش‌فرض ۵۰ هستند از چهار ویژگی موجود محاسبه می‌شوند
                    if all(int(_r[c]) == 50 for c in ("strength", "skill", "strategy", "command", "charisma")) and int(_r["warfare"]) != 50:
                        _w, _i, _d, _m = int(_r["warfare"]), int(_r["intelligence"]), int(_r["diplomacy"]), int(_r["management"])
                        _cl = lambda x: max(5, min(98, int(x)))
                        _st = (_w, _cl(_w - 8), _cl(_w - 4), _i, _cl((_i + _w) / 2), _cl((_w + _m) / 2), _cl((_d + _i) / 2 + 2), _d, _m, int(_r["faith"]))
                    else:
                        continue
                await conn.execute(
                    "UPDATE character_profiles SET warfare=$1, strength=$2, skill=$3, intelligence=$4, strategy=$5, command=$6, charisma=$7, diplomacy=$8, management=$9, faith=$10, updated_at=NOW() WHERE id=$11",
                    *[int(x) for x in _st], _r["id"])

        # Ensure every character in the bot's registered travel rosters has a
        # ready-to-claim profile, even when no player owns the character yet.
        # Unknown lore fields are explicit placeholders, never guessed facts.
        for castle_name, roster in TRAVEL_CHARACTER_ROSTER.items():
            for roster_entry in roster:
                character_name = str(roster_entry).split("|")[-1].strip()
                if not character_name:
                    continue
                await conn.execute("""
                    INSERT INTO character_profiles
                        (character_name, biography, age, health, title, location,
                         spouse, children, dragon, house)
                    VALUES
                        ($1, 'شرح کامل این شخصیت هنوز توسط مدیر بازی ثبت نشده است.',
                         'نیازمند تعیین', 'نیازمند تعیین', 'نیازمند تعیین', $2,
                         'نیازمند تعیین', 'نیازمند تعیین', 'نیازمند تعیین',
                         'نیازمند تعیین')
                    ON CONFLICT (character_name) DO UPDATE SET
                        biography = COALESCE(character_profiles.biography, EXCLUDED.biography),
                        age = COALESCE(character_profiles.age, EXCLUDED.age),
                        health = COALESCE(character_profiles.health, EXCLUDED.health),
                        title = COALESCE(character_profiles.title, EXCLUDED.title),
                        location = COALESCE(character_profiles.location, EXCLUDED.location),
                        spouse = COALESCE(character_profiles.spouse, EXCLUDED.spouse),
                        children = COALESCE(character_profiles.children, EXCLUDED.children),
                        dragon = COALESCE(character_profiles.dragon, EXCLUDED.dragon),
                        house = COALESCE(character_profiles.house, EXCLUDED.house)
                """, character_name, castle_name)
        # Canonical gender tags for the named characters in the current roster.
        await conn.execute("""
            UPDATE character_profiles SET gender='female', updated_at=NOW()
            WHERE lower(character_name) = ANY($1::text[])
        """, [
            'helaena targaryen','alicent hightower','rhaenyra targaryen',
            'rhaenys targaryen','baela targaryen','rhaena targaryen',
            'mysaria','laena velaryon','jeyne arryn','alys rivers',
            'sabitha frey','black aly blackwood','netties',
            'florence fossoway','elinda massey','lady sam',
            'marilda of hull','aemma arryn','ysilla royce',
            'cassella vaith','nymeria sand','tyene sand',
            'tansy tully','sara snow','alys karstark','johanna lannister',
            'jancia fossoway','cassandra baratheon','aliandra martell',
            'coryanne martell','delonne allyrion'
        ])
        await conn.execute("""
            UPDATE character_profiles SET gender='male', updated_at=NOW()
            WHERE gender='unknown' AND lower(character_name) = ANY($1::text[])
        """, [
            'aegon ii targaryen','aemond targaryen','daeron targaryen',
            'alf white','ulf white','daemon targaryen','jacaerys velaryon',
            'hugh hammer','corlys velaryon','adam velaryon','addam velaryon',
            'alyn velaryon','bartimos celtigar','lord reynald darklyn','ynald darklyn',
            'criston cole','arryk cargyll','erryk cargyll','ser luthor largent',
            'lorent marbrand','willam royce','steffon darklyn',
            'otto hightower','gwayne hightower','orwyle','tyland lannister',
            'jasper wylde','borros baratheon','cregan stark','jacaerys velaryon',
            'robert arryn','gerold royce','harrold westerling',
            'hugh of the vale','oscar tully','grover tully','edmure tully',
            'elmo tully','benjicot blackwood','samwell blackwood',
            'lorent marbrand','garmund hightower','hobert hightower',
            'lord beesbury','lyman beesbury','jason lannister',
            'tyland lannister','addam of hull','qarlo',
            'ormund hightower','jon roxton','gwayne hightower',
            'kermit tully','amos bracken','forrest frey','cregan stark',
            'rickon stark','benjen stark','harmond umber','roderick dustin',
            'loreon lannister','clarrent crakehall','humphrey lefford',
            'lyonel tyrell','loras tyrell','leo tyrell','alan tarly',
            'garth redwyne','royce baratheon','royce caron','byron swann',
            'willis fell','arnold arryn','joffrey arryn','yorbert royce',
            'leowyn corbray','qoren martell','anders yronwood',
            'franklyn fowler','edric dayne','dalton greyjoy','veron greyjoy',
            'harras harlaw','lorren blacktyde','gorold goodbrother'
        ])

        # These four characters are not married in the current game timeline.
        # Keep both sides of each pair explicitly unmarried in their public profiles.
        await conn.execute("""
            UPDATE character_profiles
            SET spouse = 'هنوز ازدواج نکرده',
                updated_at = NOW()
            WHERE character_name IN (
                'Rhaenyra Targaryen',
                'Daemon Targaryen',
                'Baela Targaryen',
                'Jacaerys Velaryon'
            )
        """)
        # Daeron's canonical seat is Oldtown; correct any legacy profile location
        # so every public/profile view uses the same castle.
        await conn.execute("""
            UPDATE character_profiles
            SET location = 'اولدتاون', updated_at = NOW()
            WHERE character_name = 'Daeron Targaryen'
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS game_clock (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                game_year INTEGER NOT NULL DEFAULT 129,
                season VARCHAR(20) NOT NULL DEFAULT 'spring',
                last_year_update TIMESTAMPTZ,
                last_season_update TIMESTAMPTZ,
                is_running BOOLEAN NOT NULL DEFAULT FALSE,
                started_at TIMESTAMPTZ,
                elapsed_seconds BIGINT NOT NULL DEFAULT 0,
                CHECK (season IN ('spring', 'summer', 'autumn', 'winter'))
            )
        """)
        await conn.execute("ALTER TABLE game_clock ADD COLUMN IF NOT EXISTS is_running BOOLEAN NOT NULL DEFAULT FALSE")
        await conn.execute("ALTER TABLE game_clock ADD COLUMN IF NOT EXISTS started_at TIMESTAMPTZ")
        await conn.execute("ALTER TABLE game_clock ADD COLUMN IF NOT EXISTS elapsed_seconds BIGINT NOT NULL DEFAULT 0")
        await conn.execute("""
            INSERT INTO game_clock (id, game_year, season, is_running, started_at, elapsed_seconds)
            VALUES (1, 129, 'spring', FALSE, NULL, 0) ON CONFLICT (id) DO NOTHING
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS game_state_control (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                reset_version BIGINT NOT NULL DEFAULT 0,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("""
            INSERT INTO game_state_control (id, reset_version)
            VALUES (1, 0) ON CONFLICT (id) DO NOTHING
        """)
        await conn.execute(
            "ALTER TABLE game_state_control ADD COLUMN IF NOT EXISTS economy_reset_version BIGINT NOT NULL DEFAULT 0"
        )
        needs_clock_seed = not await conn.fetchval(
            "SELECT EXISTS(SELECT 1 FROM app_migrations WHERE migration_key = 'game-clock-canon-start-v1')"
        )
        if needs_clock_seed:
            await conn.execute("""
                UPDATE game_clock SET game_year = 129, season = 'spring', is_running = FALSE,
                    started_at = NULL, elapsed_seconds = 0 WHERE id = 1
            """)
            await conn.execute("INSERT INTO app_migrations (migration_key) VALUES ('game-clock-canon-start-v1') ON CONFLICT DO NOTHING")


        await conn.execute("""
            CREATE TABLE IF NOT EXISTS military_campaigns (
                id BIGSERIAL PRIMARY KEY,
                sender_player_id BIGINT NOT NULL REFERENCES players(id),
                sender_house_id BIGINT REFERENCES houses(id),
                commander_player_id BIGINT NOT NULL REFERENCES players(id),
                commander_profile_id BIGINT REFERENCES character_profiles(id),
                commander_name VARCHAR(180) NOT NULL,
                commander_type VARCHAR(20) NOT NULL,
                target VARCHAR(150),
                target_by_commander BOOLEAN NOT NULL DEFAULT FALSE,
                mission VARCHAR(20) NOT NULL,
                troop_count BIGINT NOT NULL CHECK (troop_count > 0),
                status VARCHAR(30) NOT NULL DEFAULT 'pending_commander',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                responded_at TIMESTAMPTZ
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS military_campaigns_parties_idx ON military_campaigns (sender_player_id, commander_player_id, status, created_at DESC)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS military_campaign_results (
                campaign_id BIGINT PRIMARY KEY REFERENCES military_campaigns(id) ON DELETE CASCADE,
                winner VARCHAR(20) NOT NULL CHECK (winner IN ('attacker','defender','draw')),
                attacker_losses BIGINT NOT NULL DEFAULT 0 CHECK (attacker_losses >= 0),
                defender_losses BIGINT NOT NULL DEFAULT 0 CHECK (defender_losses >= 0),
                result_note TEXT NOT NULL DEFAULT '',
                declared_by BIGINT NOT NULL REFERENCES players(id),
                declared_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)


        await conn.execute("""
            CREATE TABLE IF NOT EXISTS market_listings (
                id BIGSERIAL PRIMARY KEY,
                seller_player_id BIGINT NOT NULL REFERENCES players(id),
                seller_house_id BIGINT NOT NULL REFERENCES houses(id),
                item_name VARCHAR(100) NOT NULL,
                quantity BIGINT NOT NULL CHECK (quantity > 0),
                unit_price BIGINT NOT NULL CHECK (unit_price > 0),
                currency VARCHAR(20) NOT NULL DEFAULT 'سکه',
                note TEXT NOT NULL DEFAULT '',
                status VARCHAR(20) NOT NULL DEFAULT 'active'
                    CHECK (status IN ('active', 'cancelled', 'completed')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS market_listings_active_idx ON market_listings (status, created_at DESC)")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS twins_bridge_policy (
                id INTEGER PRIMARY KEY CHECK (id=1),
                mode VARCHAR(20) NOT NULL DEFAULT 'open' CHECK(mode IN ('open','all','selected')),
                blocked_house_ids BIGINT[] NOT NULL DEFAULT ARRAY[]::BIGINT[],
                queue_rule VARCHAR(20) NOT NULL DEFAULT 'wait' CHECK(queue_rule IN ('wait','cancel')),
                updated_by BIGINT REFERENCES players(id),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS trade_caravans (
                id BIGSERIAL PRIMARY KEY,
                owner_player_id BIGINT NOT NULL REFERENCES players(id),
                owner_house_id BIGINT NOT NULL REFERENCES houses(id),
                origin VARCHAR(150) NOT NULL,
                destination VARCHAR(150) NOT NULL,
                cargo VARCHAR(100) NOT NULL,
                quantity BIGINT NOT NULL CHECK(quantity>0),
                route JSONB NOT NULL DEFAULT '[]'::jsonb,
                crosses_twins BOOLEAN NOT NULL DEFAULT FALSE,
                status VARCHAR(24) NOT NULL DEFAULT 'in_transit'
                    CHECK(status IN ('in_transit','waiting_bridge','arrived','cancelled')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS trade_caravans_house_status_idx ON trade_caravans(owner_house_id,status,created_at DESC)")
        await conn.execute("INSERT INTO twins_bridge_policy(id) VALUES(1) ON CONFLICT(id) DO NOTHING")

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS trade_contracts (
                id BIGSERIAL PRIMARY KEY,
                proposer_player_id BIGINT NOT NULL REFERENCES players(id),
                proposer_house_id BIGINT NOT NULL REFERENCES houses(id),
                recipient_house_id BIGINT NOT NULL REFERENCES houses(id),
                recipient_player_id BIGINT REFERENCES players(id),
                offered_item VARCHAR(100) NOT NULL,
                offered_quantity BIGINT NOT NULL CHECK (offered_quantity > 0),
                requested_item VARCHAR(100) NOT NULL,
                requested_quantity BIGINT NOT NULL CHECK (requested_quantity > 0),
                duration_years INTEGER NOT NULL CHECK (duration_years BETWEEN 1 AND 100),
                penalty_coins BIGINT NOT NULL CHECK (penalty_coins >= 0),
                status VARCHAR(20) NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','accepted','rejected','cancelled','completed','breached')),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                responded_at TIMESTAMPTZ
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS trade_contracts_houses_idx ON trade_contracts (proposer_house_id, recipient_house_id, status, created_at DESC)")
        await conn.execute("ALTER TABLE trade_contracts ADD COLUMN IF NOT EXISTS start_year INTEGER")
        await conn.execute("ALTER TABLE trade_contracts ADD COLUMN IF NOT EXISTS end_year INTEGER")
        await conn.execute("ALTER TABLE trade_contracts ADD COLUMN IF NOT EXISTS last_settled_year INTEGER NOT NULL DEFAULT 0")
        await conn.execute("""
            UPDATE trade_contracts
            SET start_year = COALESCE(start_year, (SELECT game_year FROM game_clock WHERE id=1)),
                end_year = COALESCE(end_year,
                    COALESCE(start_year, (SELECT game_year FROM game_clock WHERE id=1)) + duration_years),
                last_settled_year = CASE
                    WHEN last_settled_year = 0
                    THEN COALESCE(start_year, (SELECT game_year FROM game_clock WHERE id=1))
                    ELSE last_settled_year
                END
            WHERE status='accepted'
        """)


        await conn.execute("""
            CREATE TABLE IF NOT EXISTS game_letters (
                id BIGSERIAL PRIMARY KEY,
                sender_player_id BIGINT NOT NULL REFERENCES players(id),
                recipient_player_id BIGINT NOT NULL REFERENCES players(id),
                subject VARCHAR(160) NOT NULL,
                body TEXT NOT NULL,
                category VARCHAR(20) NOT NULL DEFAULT 'personal',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                read_at TIMESTAMPTZ,
                is_anonymous BOOLEAN NOT NULL DEFAULT FALSE
            )
        """)
        await conn.execute("ALTER TABLE game_letters ADD COLUMN IF NOT EXISTS is_anonymous BOOLEAN NOT NULL DEFAULT FALSE")
        await conn.execute("CREATE INDEX IF NOT EXISTS game_letters_inbox_idx ON game_letters (recipient_player_id, created_at DESC)")
        await conn.execute("CREATE INDEX IF NOT EXISTS game_letters_outbox_idx ON game_letters (sender_player_id, created_at DESC)")
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS game_rumors (
                id BIGSERIAL PRIMARY KEY,
                author_player_id BIGINT NOT NULL REFERENCES players(id) ON DELETE CASCADE,
                content VARCHAR(500) NOT NULL,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS game_rumors_created_idx ON game_rumors (created_at DESC)")
        await conn.execute("CREATE INDEX IF NOT EXISTS game_rumors_author_date_idx ON game_rumors (author_player_id, created_at DESC)")
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS sept_accounts (
                house_id BIGINT PRIMARY KEY REFERENCES houses(id) ON DELETE CASCADE,
                treasury BIGINT NOT NULL DEFAULT 0 CHECK (treasury >= 0),
                inventory JSONB NOT NULL DEFAULT '{}'::jsonb,
                public_satisfaction INTEGER NOT NULL DEFAULT 50 CHECK (public_satisfaction BETWEEN 0 AND 100),
                public_faith INTEGER NOT NULL DEFAULT 50 CHECK (public_faith BETWEEN 0 AND 100),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS sept_donations (
                id BIGSERIAL PRIMARY KEY,
                target_house_id BIGINT NOT NULL REFERENCES houses(id) ON DELETE CASCADE,
                donor_house_id BIGINT NOT NULL REFERENCES houses(id),
                donor_player_id BIGINT NOT NULL REFERENCES players(id),
                resource_key VARCHAR(30) NOT NULL,
                amount BIGINT NOT NULL CHECK (amount > 0),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS sept_donations_created_idx ON sept_donations (created_at DESC)")
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS sept_festivals (
                id BIGSERIAL PRIMARY KEY,
                house_id BIGINT NOT NULL REFERENCES houses(id) ON DELETE CASCADE,
                created_by BIGINT NOT NULL REFERENCES players(id),
                cost JSONB NOT NULL DEFAULT '{}'::jsonb,
                satisfaction_gain INTEGER NOT NULL DEFAULT 5,
                faith_gain INTEGER NOT NULL DEFAULT 5,
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS spy_infiltration (
                castle_name VARCHAR(150) PRIMARY KEY,
                level INTEGER NOT NULL DEFAULT 0 CHECK (level >= 0 AND level <= 100),
                last_attempt_date DATE,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS spy_tracked_letters (
                letter_id BIGINT NOT NULL REFERENCES game_letters(id) ON DELETE CASCADE,
                target_castle VARCHAR(150) NOT NULL,
                detected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (letter_id, target_castle)
            )
        """)
        await conn.execute("CREATE INDEX IF NOT EXISTS spy_tracked_letters_detected_idx ON spy_tracked_letters (detected_at DESC)")
        # Preserve existing and future player letters; never clear the mailbox at startup.

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS court_appointments (
                castle_name VARCHAR(150) NOT NULL,
                post_key VARCHAR(50) NOT NULL,
                appointee_name VARCHAR(150) NOT NULL,
                appointed_by BIGINT REFERENCES players(id),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (castle_name, post_key)
            )
        """)

        await conn.execute("""
            CREATE TABLE IF NOT EXISTS character_travels (
                character_name VARCHAR(150) NOT NULL,
                home_castle VARCHAR(150) NOT NULL,
                current_castle VARCHAR(150) NOT NULL,
                travel_type VARCHAR(20) NOT NULL DEFAULT 'temporary'
                    CHECK (travel_type IN ('temporary', 'permanent')),
                last_travel_by BIGINT REFERENCES players(id),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                PRIMARY KEY (character_name, home_castle)
            )
        """)
        await conn.execute("ALTER TABLE character_travels ADD COLUMN IF NOT EXISTS travel_type VARCHAR(20) NOT NULL DEFAULT 'temporary'")
        await conn.execute("CREATE INDEX IF NOT EXISTS character_travels_current_idx ON character_travels (current_castle, updated_at DESC)")
    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="ورود به بازی",
                web_app=WebAppInfo(url=f"{WEBHOOK_BASE_URL}/play-v5?build=20261207a"),
            )
        )
    except Exception:
        logging.exception("Could not update Telegram app menu button")

    try:
        try:
            await bot.delete_webhook(drop_pending_updates=False)
        except Exception as exc:
            print('WARNING: delete_webhook failed (Telegram unreachable); continuing startup:', repr(exc), flush=True)
    except Exception:
        logging.exception("Could not delete Telegram webhook")
    app["polling_task"] = asyncio.create_task(
        dp.start_polling(bot, handle_signals=False)
    )


async def on_cleanup(app):
    global db_pool
    task = app.get("polling_task")
    if task:
        task.cancel()
    if app.get("db"):
        await app["db"].close()
    db_pool = None
    await bot.session.close()


async def webapp_fallback_handler(request):
    # Telegram clients may keep an older WebApp path; serve the game shell for
    # unknown browser paths while preserving real 404s for unknown API routes.
    if request.path == WEBHOOK_PATH or request.path.startswith("/api/"):
        raise web.HTTPNotFound()
    logging.warning("WebApp fallback served for path: %s", request.path)
    return await index_handler(request)


# DODSTARTRETRY
async def on_startup(app):
    import asyncio as _aio
    last = None
    for attempt in range(1, 13):
        try:
            await _dod_on_startup_once(app)
            return
        except Exception as exc:
            last = exc
            print("startup attempt %d failed: %r" % (attempt, exc), flush=True)
            try:
                pool = app.get("db")
                if pool is not None:
                    try:
                        await _aio.wait_for(pool.close(), 10)
                    except Exception:
                        pool.terminate()
            except Exception:
                pass
            await _aio.sleep(min(5 * attempt, 20))
    raise last


def create_app():
    @web.middleware
    async def _db_retry_middleware(request, handler):
        tries = 2 if request.method == "GET" else 1
        for attempt in range(tries):
            try:
                return await handler(request)
            except (asyncpg.exceptions.ConnectionDoesNotExistError, asyncpg.exceptions.InterfaceError, asyncpg.exceptions.PostgresConnectionError, ConnectionError):
                await asyncio.sleep(0.6)
        return web.json_response({"ok": False, "error": "db_temporarily_unavailable"}, status=503)

    app = web.Application(client_max_size=1024 * 1024, middlewares=[_db_retry_middleware])

    app.router.add_get("/", index_handler)
    app.router.add_get("/assets/{name}", asset_handler)
    app.router.add_get("/app", index_handler)
    app.router.add_get("/app-v2", index_handler)
    app.router.add_get("/app-v3", index_handler)
    app.router.add_get("/play-v4", index_handler)
    app.router.add_get("/play-v5", index_handler)

    app.router.add_post("/api/auth/telegram", auth_handler)
    app.router.add_post("/api/auth/desktop/request", desktop_login_request_handler)
    app.router.add_get("/api/auth/desktop/{code}", desktop_login_status_handler)
    app.router.add_get("/api/me", me_handler)
    try:  # DODV31
        import knights as _kn31r
        _kn31r.add_routes(app, __import__('sys').modules[__name__])
    except Exception:
        logging.exception("knights routes failed")
    try:  # DODV110
        import knightwar as _kw110
        _kw110.add_routes(app, __import__('sys').modules[__name__])
    except Exception:
        logging.exception("knightwar routes failed")
    try:  # DODV114
        import spyhunt as _sh114
        _sh114.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("spyhunt routes failed")
    try:  # DODV115
        import archery2 as _ar115  # DODV116
        _ar115.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("archery routes failed")
    try:  # DODV117 routes
        import drill as _dr117r
        _dr117r.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("drill routes failed")
    try:  # DODV118 routes
        import shield as _sh118
        _sh118.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("shield routes failed")
    try:  # DODV36
        import startgame as _sg36
        _sg36.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("startgame routes failed")
    try:  # DODV42
        import march as _mr42r
        _mr42r.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("march routes failed")
    try:  # DODV51
        import market as _mk51
        _mk51.add_routes(app, __import__("sys").modules[__name__])
    except Exception:
        logging.exception("market routes failed")
    app.router.add_get("/api/profiles", profiles_list_handler)
    app.router.add_get("/api/profiles/public", public_profiles_list_handler)
    app.router.add_get("/api/profiles/{profile_id}", profile_detail_handler)
    app.router.add_put("/api/admin/profiles/{profile_id}", admin_update_profile_handler)
    app.router.add_put("/api/admin/profiles/{profile_id}/owner", admin_assign_profile_owner_handler)
    app.router.add_get("/api/my-house/state", my_house_state_handler)
    app.router.add_put("/api/my-house/state", my_house_state_update_handler)
    app.router.add_get("/api/game-clock", game_clock_handler)
    app.router.add_get("/api/game-state-control", game_state_control_handler)
    app.router.add_post("/api/admin/game-state/reset", admin_reset_game_state_handler)
    app.router.add_post("/api/admin/economy/reset", admin_reset_economy_handler)
    app.router.add_post("/api/admin/game-clock/start", admin_game_clock_start_handler)
    app.router.add_post("/api/admin/game-clock/pause", admin_game_clock_pause_handler)
    app.router.add_get("/api/military/requests", military_requests_handler)
    app.router.add_post("/api/military/campaigns", military_campaign_create_handler)
    app.router.add_post("/api/military/campaigns/{campaign_id}/respond", military_campaign_respond_handler)
    app.router.add_put("/api/military/campaigns/{campaign_id}/destination", military_campaign_destination_handler)
    app.router.add_get("/api/admin/military/campaigns", admin_military_campaigns_handler)
    app.router.add_get("/api/admin/battle-power", admin_battle_power_handler)
    app.router.add_post("/api/my-house/army-snapshot", my_army_snapshot_handler)
    app.router.add_post("/api/admin/military/campaigns/{campaign_id}/result", admin_military_campaign_result_handler)
    app.router.add_get("/api/marriage", marriage_handler)
    app.router.add_post("/api/marriage/proposals", marriage_proposal_create_handler)
    app.router.add_post("/api/marriage/proposals/{proposal_id}/cancel", marriage_proposal_cancel_handler)
    app.router.add_post("/api/marriage/proposals/{proposal_id}/respond", marriage_proposal_respond_handler)
    app.router.add_post("/api/marriage/{marriage_id}/ceremony", marriage_ceremony_handler)
    app.router.add_post("/api/marriage/{marriage_id}/invite", wedding_invite_all_handler)
    app.router.add_get("/api/marriage/invite-targets", wedding_invite_targets_handler)
    app.router.add_post("/api/marriage/{marriage_id}/invite-selected", wedding_invite_selected_handler)
    app.router.add_post("/api/marriage/invitations/{invitation_id}/respond", wedding_invitation_respond_handler)
    app.router.add_post("/api/marriage/invitations/{invitation_id}/gift", wedding_gift_handler)
    app.router.add_get("/api/family", family_handler)
    app.router.add_get("/api/family/overview", family_overview_handler)
    app.router.add_post("/api/family/permissions", family_permission_handler)
    app.router.add_get("/api/castles/{castle_name}/members", castle_members_handler)
    app.router.add_get("/api/court/appointments", court_appointments_handler)
    app.router.add_put("/api/court/appointments", court_appointment_update_handler)
    app.router.add_get("/api/court/travel", character_travel_handler)
    app.router.add_get("/api/court/knights", court_knights_handler)
    app.router.add_put("/api/court/travel", character_travel_update_handler)
    app.router.add_post("/api/family/members/{player_id}", family_add_member_handler)
    app.router.add_delete("/api/family/members/{player_id}", family_remove_member_handler)
    app.router.add_put("/api/admin/players/{player_id}/role", admin_update_player_role_handler)
    app.router.add_put("/api/admin/players/{player_id}/telegram-id", admin_update_player_telegram_id_handler)
    app.router.add_put("/api/admin/players/{player_id}/active", admin_set_player_active_handler)
    app.router.add_post("/api/logout", logout_handler)
    app.router.add_get("/api/admin/players/{player_id}/panel", admin_player_panel_handler)
    app.router.add_get("/api/admin/players", admin_players_handler)
    app.router.add_get("/api/admin/device-groups", admin_device_groups_handler)
    app.router.add_get("/api/admin/login-requests", admin_login_requests_handler)
    app.router.add_post("/api/admin/login-requests/{telegram_id}/assign", admin_assign_login_request_handler)
    app.router.add_get("/api/admin/houses", admin_houses_handler)
    app.router.add_put("/api/admin/houses/{house_id}/economy", admin_update_house_economy_handler)
    app.router.add_get("/api/admin/houses/{house_id}/economy-log", admin_house_economy_log_handler)
    app.router.add_get("/api/admin/houses/{house_id}/economy", admin_house_economy_get_handler)
    app.router.add_get("/api/admin/heroes", admin_heroes_handler)
    app.router.add_get("/api/heroes", heroes_shop_handler)
    app.router.add_post("/api/heroes/{hero_key}/request", hero_request_handler)
    app.router.add_get("/api/admin/hero-requests", admin_hero_requests_handler)
    app.router.add_post("/api/admin/hero-requests/{request_id}/{action}", admin_hero_request_decide_handler)
    app.router.add_get("/api/armors", armors_shop_handler)
    app.router.add_post("/api/armors/{armor_key}/request", armor_request_handler)
    app.router.add_put("/api/admin/heroes/{hero_key}/owner", admin_assign_hero_handler)
    app.router.add_get("/api/my-house/heroes", my_house_heroes_handler)
    app.router.add_put("/api/admin/players/{player_id}/house", admin_assign_house_handler)
    app.router.add_put("/api/admin/players/{player_id}/castle", admin_assign_castle_handler)
    app.router.add_post("/api/admin/players", admin_add_player_handler)
    app.router.add_get("/api/twins/bridge", twins_policy_handler)
    app.router.add_put("/api/twins/bridge", twins_policy_update_handler)
    app.router.add_post("/api/trade/caravans", caravan_create_handler)
    app.router.add_post("/api/trade/caravans/{caravan_id}/dispatch", caravan_dispatch_handler)
    app.router.add_get("/api/trade/houses", trade_houses_handler)
    app.router.add_get("/api/join/options", join_options_handler)
    app.router.add_post("/api/join/request", join_request_create_handler)
    app.router.add_delete("/api/join/request", join_request_cancel_handler)
    app.router.add_post("/api/house/leave", house_leave_handler)
    app.router.add_get("/api/admin/join-requests", admin_join_requests_handler)
    app.router.add_post("/api/admin/join-requests/{req_id}/approve", admin_join_approve_handler)
    app.router.add_post("/api/admin/join-requests/{req_id}/reject", admin_join_reject_handler)
    app.router.add_get("/api/admin/army-audit", admin_army_audit_handler)
    app.router.add_get("/api/sea/overview", sea_overview_handler)
    app.router.add_post("/api/sea/voyages", sea_voyage_create_handler)
    app.router.add_post("/api/sea/voyages/{voyage_id}/claim", sea_voyage_claim_handler)
    app.router.add_get("/api/merc/overview", merc_overview_handler)
    app.router.add_post("/api/merc/offers", merc_offer_create_handler)
    app.router.add_post("/api/merc/offers/{offer_id}/hire", merc_hire_handler)
    app.router.add_delete("/api/merc/offers/{offer_id}", merc_offer_cancel_handler)
    app.router.add_get("/api/trade/contracts", trade_contracts_handler)
    app.router.add_post("/api/trade/contracts", trade_contract_create_handler)
    app.router.add_post("/api/trade/contracts/{contract_id}/respond", trade_contract_respond_handler)
    app.router.add_get("/api/faith/sept-access", sept_access_handler)
    app.router.add_get("/api/faith/septs", sept_overview_handler)
    app.router.add_post("/api/faith/septs/donate", sept_donate_handler)
    app.router.add_post("/api/faith/septs/festival", sept_festival_handler)
    app.router.add_get("/api/khan", khan_state_handler)  # DODV103
    app.router.add_post("/api/khan/flip", khan_flip_handler)
    app.router.add_post("/api/khan/cash", khan_cash_handler)
    app.router.add_get("/api/rumors", rumors_list_handler)
    app.router.add_post("/api/rumors", rumor_create_handler)
    app.router.add_get("/api/admin/rumors", admin_rumors_handler)
    app.router.add_get("/api/market/listings", market_listings_handler)
    app.router.add_post("/api/market/listings", market_create_listing_handler)
    app.router.add_delete("/api/market/listings/{listing_id}", market_cancel_listing_handler)
    app.router.add_get("/api/espionage", espionage_overview_handler)
    app.router.add_post("/api/espionage/infiltrate", espionage_infiltrate_handler)
    app.router.add_get("/api/spy/ops", spy_ops_handler)
    app.router.add_post("/api/spy/run", spy_run_handler)
    app.router.add_get("/api/mail/players", mail_players_handler)
    app.router.add_get("/api/admin/mail", admin_mail_letters_handler)
    app.router.add_get("/api/mail", mail_list_handler)
    app.router.add_get("/api/mail/unread-count", mail_unread_count_handler)
    app.router.add_post("/api/mail", mail_send_handler)
    app.router.add_post("/api/mail/{letter_id}/read", mail_read_handler)
    try:
        import adminpanel as _ap  # DODCHATS
        _ap.add_routes(app, require_super_admin, BASE_DIR)
    except Exception:
        logging.exception("adminpanel routes failed")
    try:  # DODMUSIC
        import music as _mu
        _mu.add_routes(app, get_authenticated_player, BASE_DIR)
    except Exception:
        logging.exception("music routes failed")
    app.router.add_get("/{tail:.*}", webapp_fallback_handler)

    # DODCHATS
    try:
        import groupchats as _gc
        _gc.setup(dp, bot, lambda: app.get("db"), canonical_travel_castle, _house_special_region, WEBHOOK_BASE_URL)
        app.on_startup.append(_gc.on_app_startup)
        app.on_cleanup.append(_gc.on_app_cleanup)
        globals()["_GC"] = _gc
    except Exception:
        logging.exception("groupchats setup failed")
    SimpleRequestHandler(dispatcher=dp, bot=bot).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)

    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


if __name__ == "__main__":
    web.run_app(create_app(), host="0.0.0.0", port=WEB_SERVER_PORT)
