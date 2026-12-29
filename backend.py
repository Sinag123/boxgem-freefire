import os
import httpx
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://sinag123.github.io"],
    allow_methods=["POST", "GET"],
    allow_headers=["*"],
)

@app.get("/")
async def home():
    return {"ok": True, "service": "BoxGem"}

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
