import os
import json
import hmac
import hashlib
import time
from urllib.parse import parse_qsl

import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")
SHOP_URL = "https://sinag123.github.io/boxgem-freefire/"
WEBHOOK_URL = "https://boxgem-freefire.onrender.com/telegram-webhook"

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://sinag123.github.io"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)


async def telegram(method, data):
    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
            json=data
        )
        return response.json()


def verify_init_data(init_data):
    if not BOT_TOKEN or not init_data:
        raise HTTPException(400, "Telegram authentication required")

    values = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = values.pop("hash", None)

    if not received_hash:
        raise HTTPException(403, "Invalid Telegram data")

    data_check_string = "\n".join(
        f"{key}={value}" for key, value in sorted(values.items())
    )

    secret_key = hmac.new(
        b"WebAppData",
        BOT_TOKEN.encode(),
        hashlib.sha256
    ).digest()

    calculated_hash = hmac.new(
        secret_key,
        data_check_string.encode(),
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(calculated_hash, received_hash):
        raise HTTPException(403, "Telegram verification failed")

    auth_date = int(values.get("auth_date", "0"))
    if time.time() - auth_date > 86400:
        raise HTTPException(403, "Telegram data expired")

    user = json.loads(values.get("user", "{}"))
    chat_id = user.get("id")

    if not chat_id:
        raise HTTPException(400, "Telegram user not found")

    return str(chat_id)


@app.on_event("startup")
async def setup_webhook():
    if BOT_TOKEN:
        await telegram("setWebhook", {"url": WEBHOOK_URL})


@app.get("/")
async def home():
    return {"ok": True, "service": "BoxGem"}


@app.post("/telegram-webhook")
async def telegram_webhook(request: Request):
    update = await request.json()

    message = update.get("message", {})
    chat = message.get("chat", {})
    text = message.get("text", "")

    if text == "/start" and chat.get("id"):
        await telegram("sendMessage", {
            "chat_id": chat["id"],
            "text": "💎 به فروشگاه BoxGem FreeFire خوش آمدی!\n\nبرای خرید جم و پس فری فایر روی دکمه زیر بزن ❤️",
            "reply_markup": {
                "keyboard": [[{
                    "text": "🛍️ باز کردن فروشگاه",
                    "web_app": {"url": SHOP_URL}
                }]],
                "resize_keyboard": True
            }
        })

    callback = update.get("callback_query")

    if callback:
        callback_id = callback["id"]
        data = callback.get("data", "")
        admin_chat = str(
            callback.get("message", {}).get("chat", {}).get("id", "")
        )

        if admin_chat != ADMIN_CHAT_ID:
            await telegram("answerCallbackQuery", {
                "callback_query_id": callback_id,
                "text": "دسترسی غیرمجاز"
            })
            return {"ok": True}

        parts = data.split("|")

        if len(parts) == 3 and parts[0] in ("approve", "reject"):
            action, order_id, customer_chat_id = parts

            status = (
                "تأیید شد ✅"
                if action == "approve"
                else "رد شد ❌"
            )

            await telegram("answerCallbackQuery", {
                "callback_query_id": callback_id,
                "text": status
            })

            await telegram("sendMessage", {
                "chat_id": customer_chat_id,
                "text": (
                    f"📦 وضعیت سفارش شما\n\n"
                    f"کد سفارش: {order_id}\n"
                    f"وضعیت: {status}"
                )
            })

            await telegram("editMessageReplyMarkup", {
                "chat_id": admin_chat,
                "message_id": callback["message"]["message_id"],
                "reply_markup": {"inline_keyboard": []}
            })

    return {"ok": True}


@app.post("/receipt")
async def receipt(
    order_id: str = Form(...),
    customer_name: str = Form(...),
    ff_uid: str = Form(...),
    product: str = Form(...),
    init_data: str = Form(...),
    photo: UploadFile = File(...)
):
    if not BOT_TOKEN or not ADMIN_CHAT_ID:
        raise HTTPException(500, "Server not configured")

    customer_chat_id = verify_init_data(init_data)

    if not photo.content_type or not photo.content_type.startswith("image/"):
        raise HTTPException(400, "Only images allowed")

    content = await photo.read()

    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(413, "Image too large")

    caption = (
        f"🧾 رسید پرداخت جدید\n"
        f"کد سفارش: {order_id}\n"
        f"محصول: {product}\n"
        f"نام: {customer_name}\n"
        f"Free Fire UID: {ff_uid}"
    )

    keyboard = {
        "inline_keyboard": [[
            {
                "text": "✅ تأیید سفارش",
                "callback_data": f"approve|{order_id}|{customer_chat_id}"
            },
            {
                "text": "❌ رد سفارش",
                "callback_data": f"reject|{order_id}|{customer_chat_id}"
            }
        ]]
    }

    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            data={
                "chat_id": ADMIN_CHAT_ID,
                "caption": caption,
                "reply_markup": json.dumps(keyboard)
            },
            files={
                "photo": (
                    photo.filename or "receipt.jpg",
                    content,
                    photo.content_type
                )
            }
        )

    result = response.json()

    if not response.is_success or not result.get("ok"):
        raise HTTPException(502, "Telegram delivery failed")

    customer_result = await telegram("sendMessage", {
        "chat_id": customer_chat_id,
        "text": (
            f"💎 سفارش شما ثبت شد!\n\n"
            f"کد سفارش: {order_id}\n"
            f"وضعیت: در انتظار بررسی ⏳"
        )
    })

    if not customer_result.get("ok"):
        raise HTTPException(502, "Customer notification failed")

    return {"ok": True, "order_id": order_id}
