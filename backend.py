
import os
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

    return {"ok": True}

@app.post("/receipt")
async def receipt(
    order_id: str = Form(...),
    customer_name: str = Form(...),
    ff_uid: str = Form(...),
    product: str = Form(...),
    photo: UploadFile = File(...)
):
    if not BOT_TOKEN or not ADMIN_CHAT_ID:
        raise HTTPException(500, "Server not configured")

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

    async with httpx.AsyncClient(timeout=45) as client:
        response = await client.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto",
            data={"chat_id": ADMIN_CHAT_ID, "caption": caption},
            files={"photo": (
                photo.filename or "receipt.jpg",
                content,
                photo.content_type
            )}
        )

    result = response.json()
    if not response.is_success or not result.get("ok"):
        raise HTTPException(502, "Telegram delivery failed")

    return {"ok": True, "order_id": order_id}
    
