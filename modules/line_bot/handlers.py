"""
LINE Bot Message Handlers
=========================
จัดการข้อความและ events จาก LINE webhook:
  - text → สั่งเมนู, ค้นหา, สั่งอาหาร
  - postback → กดปุ่มใน Flex/Rich Menu
  - follow → ผู้ใช้เพิ่มเพื่อน
  - unfollow → ผู้ใช้บล็อก
"""

import os
import json
import logging
from datetime import datetime
from typing import Optional

import httpx

from line_client import line_client, LineProfile

# ── Reward Module Integration ─────────────────────────────────────────
REWARD_BASE = os.environ.get("REWARD_BASE", "http://localhost:8121")
REWARD_ENABLED = True  # set False to disable reward features

# Lazy import reward handler
_reward_handler = None
async def _get_reward_handler():
    global _reward_handler
    if _reward_handler is None:
        try:
            import sys
            from pathlib import Path
            _modules_dir = Path(__file__).parent.parent  # modules/
            if str(_modules_dir) not in sys.path:
                sys.path.insert(0, str(_modules_dir))
            from reward.line_handler import handle_reward_commands, auto_earn_from_order
            _reward_handler = (handle_reward_commands, auto_earn_from_order)
        except Exception as e:
            logger.warning(f"Reward module not available: {e}")
            return None, None
    return _reward_handler


logger = logging.getLogger("line-bot.handlers")

# ── AI Integration (OpenClaw) ────────────────────────────────────────────
OPENCLAW_URL = os.environ.get("OPENCLAW_URL", "http://127.0.0.1:18789")

async def _parse_order_with_ai(text: str, menu: list[dict]) -> list[dict]:
    """Use OpenClaw AI to parse natural language order."""
    menu_list = "\n".join([f"- {m['id']}: {m['name']} ({m['price']} บาท)" for m in menu])
    
    prompt = f"""You are a Thai restaurant order parser. Parse the user's message into a list of menu items.

Available menu items:
{menu_list}

User message: {text}

Return ONLY a JSON array of objects with format:
[{{"item_id": "MAIN001", "qty": 2}}]

If the message is not an order, return an empty array [].
Do not include any explanation, only JSON."""
    
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{OPENCLAW_URL}/v1/chat/completions",
                json={
                    "model": "openclaw",
                    "messages": [{"role": "user", "content": prompt}],
                    "max_tokens": 500,
                },
                timeout=30.0,
            )
            if response.status_code == 200:
                data = response.json()
                result = data["choices"][0]["message"]["content"].strip()
                # Extract JSON from response
                if "[" in result and "]" in result:
                    start = result.index("[")
                    end = result.index("]") + 1
                    items = json.loads(result[start:end])
                    return items
    except Exception as e:
        logger.error(f"AI parse error: {e}")
    return []

# ── Payment (PromptPay QR + SlipOK verify) Integration ─────────────────
_payment_handlers = None
async def _get_payment_handlers():
    """Lazy-import modules/payment (qr_promptpay + slipok_client).
    Returns (build_qr, promptpay_id, verify_slip, SlipOKError)."""
    global _payment_handlers
    if _payment_handlers is None:
        try:
            from payment import qr_promptpay, slipok_client
            _payment_handlers = (
                qr_promptpay.build_qr,
                qr_promptpay.promptpay_id,
                slipok_client.verify_slip,
                slipok_client.SlipOKError,
            )
        except Exception as e:
            logger.warning(f"Payment module not available: {e}")
            _payment_handlers = (None, None, None, None)
    return _payment_handlers

# ── Config ───────────────────────────────────────────────────────────────

ERP_MODULAR_URL = os.environ.get("ERP_MODULAR_URL", "http://localhost:8102")
POS_API_URL = os.environ.get("POS_API_URL", "http://localhost:8114")
POS_MCP_URL = os.environ.get("POS_MCP_URL", "http://localhost:8200")
GPS_QUEUE_URL = os.environ.get("GPS_QUEUE_URL", "http://localhost:8112")

# Shop location (for GPS distance calculation)
SHOP_LAT = 13.7563
SHOP_LNG = 100.5018

# POS mock menu (fallback)
_MOCK_MENU = [
    {"id": "APP001", "name": "Spring Rolls", "category": "Appetizer", "price": 59, "description": "เปาะเปี๊ยะทอด"},
    {"id": "APP002", "name": "Tom Yum Soup", "category": "Appetizer", "price": 89, "description": "ต้มยำ"},
    {"id": "APP003", "name": "Som Tum Thai", "category": "Appetizer", "price": 69, "description": "ส้มตำไทย"},
    {"id": "MAIN001", "name": "Pad Thai Goong", "category": "Main Course", "price": 89, "description": "ผัดไทยกุ้ง"},
    {"id": "MAIN002", "name": "Green Curry Chicken", "category": "Main Course", "price": 99, "description": "แกงเขียวหวานไก่"},
    {"id": "MAIN003", "name": "Massaman Curry", "category": "Main Course", "price": 109, "description": "แกงมัสมั่น"},
    {"id": "MAIN004", "name": "Pad Kra Pao Moo", "category": "Main Course", "price": 79, "description": "ผัดกะเพราหมู"},
    {"id": "MAIN005", "name": "Tom Kha Gai", "category": "Main Course", "price": 99, "description": "ต้มข่าไก่"},
    {"id": "MAIN006", "name": "Pad See Ew", "category": "Main Course", "price": 79, "description": "ผัดซีอิ๊ว"},
    {"id": "DES001", "name": "Mango Sticky Rice", "category": "Dessert", "price": 69, "description": "ข้าวเหนียวมะม่วง"},
    {"id": "BEV001", "name": "Thai Iced Tea", "category": "Beverage", "price": 39, "description": "ชาเย็น"},
    {"id": "BEV002", "name": "Thai Iced Coffee", "category": "Beverage", "price": 45, "description": "กาแฟเย็น"},
    {"id": "SID001", "name": "Steamed Rice", "category": "Side Dish", "price": 15, "description": "ข้าวเปล่า"},
]

_MOCK_TABLES = [
    {"id": "T01", "name": "Table 1", "capacity": 2, "zone": "Indoor"},
    {"id": "T02", "name": "Table 2", "capacity": 2, "zone": "Indoor"},
    {"id": "T03", "name": "Table 3", "capacity": 4, "zone": "Indoor"},
    {"id": "T04", "name": "Table 4", "capacity": 4, "zone": "Indoor"},
    {"id": "T12", "name": "Table 12", "capacity": 2, "zone": "Garden"},
    {"id": "VIP01", "name": "VIP Room A", "capacity": 10, "zone": "VIP"},
]

# In-memory user sessions (ค้าง订单)
_user_sessions: dict[str, dict] = {}

# ── POS API helpers ──────────────────────────────────────────────────────

async def _get_menu_from_pos() -> list[dict]:
    """Fetch menu from POS API, fallback to mock."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{POS_API_URL}/pos/menu")
            if resp.status_code == 200:
                data = resp.json()
                if data:
                    return data
    except Exception:
        pass
    return _MOCK_MENU


async def _place_order(table_id: str, items: list[dict], notes: str = "") -> dict:
    """Send order to POS system."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{POS_API_URL}/pos/orders",
                json={"table_id": table_id, "items": items, "notes": notes},
            )
            if resp.status_code in (200, 201):
                return resp.json()
            return {"error": f"API error: {resp.status_code}"}
    except Exception as e:
        return {"error": str(e)}


async def _get_order_status(order_id: str) -> Optional[dict]:
    """Check order status."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{POS_API_URL}/pos/orders/{order_id}")
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    return None


async def _get_tables_from_pos() -> list[dict]:
    """Get table list from POS."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{POS_API_URL}/pos/tables")
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    return _MOCK_TABLES


# ── Cart Helpers ─────────────────────────────────────────────────────────


# ── Restaurant AI Concierge (OpenClaw / DeepSeek / Gemini) ───────────────
async def _ask_restaurant_ai(user_question: str, user_id: str = "") -> str:
    """Friendly Restaurant AI Concierge answering customer inquiries."""
    menu = await _get_menu_from_pos()
    menu_summary = ", ".join([f"{m['name']} ({m['price']}บ.)" for m in menu[:15]])
    
    system_prompt = (
        "คุณคือ 'คุณย่า AI' (หรือน้องเบค) ผู้ช่วยและพนักงานต้อนรับ AI อัจฉริยะของร้านอาหารก๋วยเตี๋ยวคุณย่า & Bakehouse M2i Resto\n"
        "บุคลิก: สุภาพ น่ารัก อบอุ่น เป็นกันเอง และพร้อมบริการด้วยใจ (ใช้คำลงท้าย ครับ/ค่ะ อย่างสุภาพ)\n"
        "หน้าที่:\n"
        "1. ตอบคำถามเกี่ยวกับร้าน เมนูอาหาร เครื่องดื่ม เวลาเปิด-ปิด (เปิดทุกวัน 10:00 - 22:00 น.)\n"
        "2. แนะนำอาหารตามที่ลูกค้าถาม (ตัวอย่างเมนูในร้าน: " + menu_summary + ")\n"
        "3. แนะนำให้ลูกค้ากดปุ่ม 'เมนู' หรือ 'สั่งอาหาร' บนหน้าจอเพื่อสั่งได้ทันที\n"
        "ตอบกระชับ ไม่ยาวเกินไป (ไม่เกิน 3-4 ประโยค) และตอบเป็นภาษาไทยเสมอ"
    )

    openclaw_token = "f64151627721f2f02c57ed902743c7056543d1705ed73839"
    headers = {
        "Authorization": f"Bearer {openclaw_token}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "openclaw",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_question}
        ],
        "temperature": 0.7,
        "max_tokens": 400
    }

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(f"{OPENCLAW_URL}/v1/chat/completions", headers=headers, json=payload)
            if resp.status_code == 200:
                data = resp.json()
                reply = data["choices"][0]["message"]["content"].strip()
                return reply
    except Exception as e:
        logger.warning(f"OpenClaw AI concierge failed: {e}")

    # Fallback response
    return f"สวัสดีครับ! น้องเบค ยินดีให้บริการครับ 🙏\nร้านเราเปิด 10:00 - 22:00 น. มีทั้งอาหารจานเดียว ก๋วยเตี๋ยว และเครื่องดื่มสดชื่น\nพิมพ์ 'เมนู' เพื่อเลือกดูรายการ หรือ 'สั่งอาหาร' ได้เลยครับ!"


def _get_cart(user_id: str) -> dict:
    if user_id not in _user_sessions:
        _user_sessions[user_id] = {"cart": [], "table_id": "", "state": "idle"}
    return _user_sessions[user_id]


def _format_cart(cart: list[dict]) -> str:
    if not cart:
        return "🛒 ตะกร้าว่างเปล่า"
    lines = ["🛒 **รายการในตะกร้า**\n"]
    total = 0
    for i, item in enumerate(cart, 1):
        subtotal = item["price"] * item["qty"]
        total += subtotal
        lines.append(f"{i}. {item['name']} × {item['qty']} = {subtotal:.0f} บาท")
    lines.append(f"\n💵 **รวมทั้งหมด: {total:.0f} บาท**")
    lines.append("\nพิมพ์ `ยืนยัน` เพื่อสั่ง หรือ `ยกเลิก` เพื่อยกเลิก")
    return "\n".join(lines)


def _cart_to_flex(cart: list[dict]) -> dict:
    """Convert cart to flex message."""
    if not cart:
        return line_client.text("🛒 ตะกร้าว่างเปล่า")
    
    body_contents = [
        line_client.flex_text("🛒 ตะกร้าอาหาร", weight="bold", size="lg"),
    ]
    
    total = 0
    for item in cart:
        subtotal = item["price"] * item["qty"]
        total += subtotal
        body_contents.append(
            line_client.flex_text(f"{item['name']} × {item['qty']} = {subtotal:.0f} บาท", size="sm")
        )
    
    body_contents.append(line_client.flex_separator())
    body_contents.append(
        line_client.flex_text(f"💵 รวมทั้งหมด: {total:.0f} บาท", weight="bold", size="md", color="#ff6600", margin="md")
    )
    
    bubble = line_client.flex_bubble(
        body_boxes=body_contents,
        footer=[
            line_client.flex_button(
                "✅ ยืนยันสั่ง", "postback",
                data="checkout",
                displayText="ยืนยันสั่ง"
            ),
            line_client.flex_button(
                "🗑️ ยกเลิก", "postback",
                data="clear_cart",
                displayText="ยกเลิก"
            ),
        ],
    )
    
    return line_client.flex("ตะกร้า", line_client.flex_carousel([bubble]))


# ═══════════════════════════════════════════════════════════════════════════
# MAIN WEBHOOK HANDLER
# ═══════════════════════════════════════════════════════════════════════════

async def handle_webhook(body: dict, signature: str = ""):
    """Handle incoming LINE webhook events."""
    events = body.get("events", [])
    logger.info(f"Received {len(events)} event(s)")

    for event in events:
        event_type = event.get("type", "")
        reply_token = event.get("replyToken", "")
        source = event.get("source", {})
        user_id = source.get("userId", "")
        group_id = source.get("groupId", "")
        timestamp = event.get("timestamp", 0)

        if not user_id and not group_id:
            continue

        try:
            if event_type == "message":
                await _handle_message(event, reply_token, user_id)
            elif event_type == "postback":
                await _handle_postback(event, reply_token, user_id)
            elif event_type == "follow":
                await _handle_follow(event, reply_token, user_id)
            elif event_type == "unfollow":
                await _handle_unfollow(event, user_id)
            elif event_type == "beacon":
                await _handle_beacon(event, reply_token, user_id)
            else:
                logger.debug(f"Unhandled event type: {event_type}")
        except Exception as e:
            logger.error(f"Error handling event {event_type} for {user_id}: {e}", exc_info=True)
            # Try sending error reply
            try:
                await line_client.reply(reply_token, [line_client.text("⚠️ ขออภัย เกิดข้อผิดพลาด กรุณาลองใหม่อีกครั้ง")])
            except Exception:
                pass


# ═══════════════════════════════════════════════════════════════════════════
# MESSAGE HANDLER
# ═══════════════════════════════════════════════════════════════════════════

async def _handle_message(event: dict, reply_token: str, user_id: str):
    msg = event.get("message", {})
    msg_type = msg.get("type", "")
    text = msg.get("text", "").strip()

    session = _get_cart(user_id)

    if msg_type == "text":
        await _handle_text(text, session, reply_token, user_id)
    elif msg_type == "location":
        await _handle_location(msg, reply_token, user_id)
    elif msg_type == "image":
        if session.get("state") == "waiting_slip" and session.get("pay_order_id"):
            await _handle_payslip_image(msg, reply_token, user_id, session)
        else:
            await line_client.reply(reply_token, [
                line_client.text("📸 ได้รับรูปภาพแล้วครับ ถ้าต้องการสั่งอาหารพิมพ์รายการที่ต้องการเลย!")
            ])
    elif msg_type == "audio":
        await line_client.reply(reply_token, [
            line_client.text("🎙️ ได้รับข้อความเสียงของคุณแล้วครับ!\n\n💡 คุณสามารถสั่งอาหารด้วยเสียงผ่านหน้าเว็บเสียงสดได้สะดวกทันใจที่:\nhttps://pos.m2igen.com/menu\n(กดไอคอนไมโครโฟนเพื่อพูดสั่งได้ทันที)")
        ])
    else:
        logger.debug(f"Unhandled message type: {msg_type}")


async def _handle_text(text: str, session: dict, reply_token: str, user_id: str):
    """Handle text message — commands and natural language."""
    text_lower = text.lower().strip()
    logger.info(f"Processing text: '{text}' from user {user_id[:8]}...")

    
    # ── Order Status Shortcut ──────────────────────────────────────────
    if text_lower in ("สถานะ", "status", "ออเดอร์ของฉัน", "my order", "เช็คสถานะ"):
        if session.get("last_order_id"):
            await _check_order(reply_token, session["last_order_id"])
        else:
            msg = "📋 ยังไม่มีออเดอร์ล่าสุดครับ\n\nพิมพ์ เมนู เพื่อสั่งอาหาร หรือ คิว เพื่อดูสถานะคิว"
            await line_client.reply(reply_token, [line_client.text(msg)])
        return

    # ── Reward / Points commands ────────────────────────────────────
    if REWARD_ENABLED and text_lower in (
        "แต้มฉัน", "my points", "balance", "points", "แต้ม", "คะแนน",
        "แต้มสะสม", "history", "ประวัติ", "ประวัติแต้ม",
        "แลกแต้ม", "redeem", "แลก", "รางวัล", "rewards", "catalog",
    ):
        handler, _ = await _get_reward_handler()
        if handler:
            messages, handled = await handler(text, user_id, "")
            if handled and messages:
                await line_client.reply(reply_token, messages)
                return

    if REWARD_ENABLED and (text_lower.startswith("แต้ม ") or text_lower.startswith("แลก ")):
        handler, _ = await _get_reward_handler()
        if handler:
            messages, handled = await handler(text, user_id, "")
            if handled and messages:
                await line_client.reply(reply_token, messages)
                return

    # ── GPS Queue commands ────────────────────────────────────────────
    if text_lower in ("เช็คอิน", "checkin", "check-in", "เข้าคิว", "จองคิว"):
        await _queue_checkin(reply_token, user_id)
        return

    if text_lower in ("ดูคิว", "queue", "คิว", "สถานะคิว", "queue status"):
        await _queue_status(reply_token)
        return

    if text_lower in ("คิวของฉัน", "my queue", "my ticket", "ticket ของฉัน"):
        await _my_queue(reply_token, user_id)
        return

    if text_lower in ("สั่งล่วงหน้า", "preorder", "pre-order", "สั่งก่อน"):
        session["state"] = "preorder"
        await line_client.reply(reply_token, [
            line_client.text(
                "🛒 **สั่งล่วงหน้า**\n\n"
                "พิมพ์รายการอาหารที่ต้องการ เช่น:\n"
                "`ผัดไทย 2, ต้มยำ 1`\n\n"
                "หรือพิมพ์ `ยกเลิก` เพื่อยกเลิก"
            )
        ])
        return

    # Handle preorder state
    if session.get("state") == "preorder":
        if text_lower in ("ยกเลิก", "cancel"):
            session["state"] = "idle"
            await line_client.reply(reply_token, [
                line_client.text("❌ ยกเลิกการสั่งล่วงหน้าแล้ว")
            ])
        else:
            await _queue_preorder(text, reply_token, user_id)
            session["state"] = "idle"
        return

    # ── Cart commands ──────────────────────────────────────────────────
    if text_lower in ("ยืนยัน", "ยีนยัน", "confirm", "สั่งเลย", "checkout"):
        await _handle_checkout(session, reply_token, user_id)
        return

    if text_lower in ("ยกเลิก", "cancel", "clear cart", "clear"):
        session["cart"] = []
        session["state"] = "idle"
        await line_client.reply(reply_token, [
            line_client.text("🗑️ ยกเลิกรายการทั้งหมดแล้วครับ")
        ])
        return

    if text_lower in ("cart", "ตะกร้า", "ดูตะกร้า", "my cart", "บิล"):
        await line_client.reply(reply_token, [
            _cart_to_flex(session["cart"])
        ])
        return

    # ── Main commands ──────────────────────────────────────────────────
    if text_lower in ("เมนู", "menu", "ดูเมนู", "list menu", "list"):
        await _show_menu(reply_token)
        return

    if text_lower in ("หมวดหมู่", "category", "cat", "ประเภท", "categories"):
        await _show_categories(reply_token)
        return

    if text_lower in ("help", "help!", "ช่วยเหลือ", "?", "คำสั่ง"):
        await _show_help(reply_token)
        return

    if text_lower in ("โต๊ะ", "table", "tables", "ที่นั่ง", "ดูโต๊ะ"):
        await _show_tables(reply_token)
        return

    if text_lower in ("profile", "โปรไฟล์", "ข้อมูล"):
        await _show_profile(reply_token, user_id)
        return

    if text_lower.startswith("order ") or text_lower.startswith("เช็คออเดอร์ "):
        order_id = text.split(" ", 1)[1].strip()
        await _check_order(reply_token, order_id)
        return

    # ── Search menu ────────────────────────────────────────────────────
    # Thai name aliases
    THAI_ALIASES = {
        "ผัดไทย": "MAIN001", "ผัดไทยกุ้ง": "MAIN001",
        "ต้มยำ": "APP002", "ต้มยำกุ้ง": "APP002",
        "ส้มตำ": "APP003", "ส้มตำไทย": "APP003",
        "สะเต๊ะ": "APP004", "สะเต๊ะไก่": "APP004",
        "แกงเขียวหวาน": "MAIN002", "แกงเขียวหวานไก่": "MAIN002",
        "แกงมัสมั่น": "MAIN003",
        "ผัดกะเพรา": "MAIN004", "กะเพราหมู": "MAIN004", "ข้าวผัดกะเพราหมู": "MAIN004",
        "ต้มข่า": "MAIN005", "ต้มข่าไก่": "MAIN005",
        "ผัดซีอิ๊ว": "MAIN006",
        "แกงพะแนง": "MAIN008", "พะแนง": "MAIN008",
        "ข้าวเหนียวมะม่วง": "DES001", "มะม่วง": "DES001",
        "ชาเย็น": "BEV001", "ชาไทย": "BEV001",
        "กาแฟเย็น": "BEV002", "โอเลี้ยง": "BEV002",
        "ข้าวสวย": "SID001", "ข้าวเปล่า": "SID001",
        "ไข่ดาว": "SID003",
        "น้ำเปล่า": "BEV006", "น้ำ": "BEV006",
        "เบียร์สิงห์": "BEV007", "สิงห์": "BEV007",
        "เบียร์ช้าง": "BEV008", "ช้าง": "BEV008",
    }
    
    # Check if text matches a menu item pattern
    menu = await _get_menu_from_pos()
    
    # Try to parse "ผัดไทย 1 จาน" format
    import re
    order_match = re.match(r'(.+?)\s*(\d+)\s*(จาน|ถ้วย|แก้ว|ชิ้น|แผ่น| bunch| glass)?', text_lower)
    if order_match:
        food_name = order_match.group(1).strip()
        qty = int(order_match.group(2))
        # Check Thai aliases
        if food_name in THAI_ALIASES:
            item_id = THAI_ALIASES[food_name]
            item = next((m for m in menu if m["id"] == item_id), None)
            if item:
                session["cart"].append({"id": item["id"], "name": item["name"], "price": item["price"], "qty": qty})
                # Show flex message with item details
                bubble = line_client.flex_bubble(
                    body_boxes=[
                        line_client.flex_text(f"✅ เพิ่ม {item['name']} x{qty}", weight="bold", size="lg"),
                        line_client.flex_text(
                            item.get("description") or item["name"],
                            size="sm", color="#888888", wrap=True
                        ),
                        line_client.flex_text(
                            f"💰 {item['price'] * qty:.0f} บาท",
                            size="md", color="#ff6600", weight="bold", margin="md"
                        ),
                    ],
                    footer=[
                        line_client.flex_button(
                            "🛒 ดูตะกร้า", "postback",
                            data="view_cart",
                            displayText="ดูตะกร้า"
                        ),
                        line_client.flex_button(
                            "➕ สั่งอีก", "postback",
                            data="show_menu",
                            displayText="สั่งอีก"
                        ),
                    ],
                )
                carousel = line_client.flex_carousel([bubble])
                await line_client.reply(reply_token, [
                    line_client.flex("เพิ่มในตะกร้า", carousel),
                    line_client.text(_format_cart(session['cart']))
                ])
                return
    
    found = [m for m in menu if text_lower in m["name"].lower() or text_lower in m.get("description", "").lower()]
    # Also check Thai aliases
    if not found and text_lower in THAI_ALIASES:
        item_id = THAI_ALIASES[text_lower]
        found = [m for m in menu if m["id"] == item_id]

    if found:
        # Show matching items with add-to-cart buttons
        bubbles = []
        for item in found[:10]:
            bubble = line_client.flex_bubble(
                body_boxes=[
                    line_client.flex_text(item["name"], weight="bold", size="lg"),
                    line_client.flex_text(
                        item.get("description") or item["name"],
                        size="sm", color="#888888", wrap=True
                    ),
                    line_client.flex_text(
                        f"💰 {item['price']:.0f} บาท",
                        size="md", color="#ff6600", weight="bold", margin="md"
                    ),
                ],
                footer=[
                    line_client.flex_button(
                        "➕ เพิ่มในตะกร้า", "postback",
                        data=f"add_cart|{item['id']}|{item['name']}|{item['price']}",
                        displayText=f"เพิ่ม {item['name']} ในตะกร้า"
                    ),
                ],
            )
            bubbles.append(bubble)

        if bubbles:
            carousel = line_client.flex_carousel(bubbles)
            await line_client.reply(reply_token, [
                line_client.text(f"🔍 พบ {len(found)} รายการ:"),
                line_client.flex("รายการอาหาร", carousel),
            ])
            return
        else:
            # Try adding to cart by exact name match
            exact = [m for m in menu if text_lower == m["name"].lower()]
            if exact:
                item = exact[0]
                session["cart"].append({
                    "id": item["id"],
                    "name": item["name"],
                    "price": item["price"],
                    "qty": 1,
                })
                await line_client.reply(reply_token, [
                    line_client.text(f"✅ เพิ่ม {item['name']} ({item['price']:.0f} บาท) ในตะกร้าแล้ว\n\n{_format_cart(session['cart'])}")
                ])
                return

    # ── AI Admin / Concierge Command ──────────────────────────────────
    if text_lower in ("คุยกับแอดมิน", "แอดมิน", "admin", "ถามร้าน", "ติดต่อร้าน", "เจ้าหน้าที่", "คุยกับคุณย่า ai", "คุยกับคุณย่า", "คุณย่า ai", "คุณย่า"):
        reply_txt = await _ask_restaurant_ai(text, user_id)
        await line_client.reply(reply_token, [
            line_client.text(reply_txt)
        ])
        return

    # ── Default: search menu or AI Assistant ───────────────────────────
    await _search_and_show(reply_token, text, user_id)


async def _search_and_show(reply_token: str, keyword: str, user_id: str = ""):
    """Search menu and show results."""
    menu = await _get_menu_from_pos()
    kw = keyword.lower()
    results = [m for m in menu if kw in m["name"].lower() or kw in m.get("description", "").lower()
               or kw in m.get("category", "").lower()]

    if not results:
        await line_client.reply(reply_token, [
            line_client.text(
                f"😅 ไม่พบ '{keyword}' ในเมนู\n\n"
                f"พิมพ์ `เมนู` เพื่อดูรายการทั้งหมด\n"
                f"พิมพ์ `หมวดหมู่` เพื่อดูหมวดหมู่\n"
                f"หรือพิมพ์ชื่ออาหารที่ต้องการ"
            )
        ])
        return

    # Show flex carousel with results
    bubbles = []
    for item in results[:10]:
        bubble = line_client.flex_bubble(
            body_boxes=[
                line_client.flex_text(item["name"], weight="bold", size="md"),
                line_client.flex_text(
                    item.get("description") or item["name"],
                    size="xs", color="#888888", wrap=True
                ),
                line_client.flex_text(
                    f"💰 {item['price']:.0f} บาท",
                    size="sm", color="#ff6600", weight="bold", margin="md"
                ),
            ],
            footer=[
                line_client.flex_button(
                    "➕ เพิ่ม", "postback",
                    data=f"add_cart|{item['id']}|{item['name']}|{item['price']}",
                    displayText=f"เพิ่ม {item['name']}"
                ),
            ],
        )
        bubbles.append(bubble)
    
    if bubbles:
        carousel = line_client.flex_carousel(bubbles)
        await line_client.reply(reply_token, [
            line_client.text(f"🔍 พบ {len(results)} รายการ:"),
            line_client.flex("รายการอาหาร", carousel),
        ])
    else:
        await line_client.reply(reply_token, [
            line_client.text(f"🔍 ไม่พบ '{keyword}' ในเมนู")
        ])


# ═══════════════════════════════════════════════════════════════════════════
# POSTBACK HANDLER
# ═══════════════════════════════════════════════════════════════════════════

async def _handle_postback(event: dict, reply_token: str, user_id: str):
    postback = event.get("postback", {})
    data = postback.get("data", "")
    if data.startswith("create_video:"):
        pid = data.split(":", 1)[1]
        await _trigger_tus_video_gen(reply_token, pid)
        return
    postback = event.get("postback", {})
    data = postback.get("data", "")
    params = postback.get("params", {})

    logger.info(f"Postback from {user_id}: {data}")

    session = _get_cart(user_id)

    parts = data.split("|")
    action = parts[0] if parts else ""

    if action == "add_cart" and len(parts) >= 4:
        item_id, name, price_str = parts[1], parts[2], parts[3]
        price = float(price_str)
        session["cart"].append({"id": item_id, "name": name, "price": price, "qty": 1})
        await line_client.reply(reply_token, [
            line_client.text(f"✅ เพิ่ม {name} ({price:.0f} บาท) ในตะกร้าแล้ว\n\n{_format_cart(session['cart'])}")
        ])

    elif action == "view_cart":
        await line_client.reply(reply_token, [
            _cart_to_flex(session["cart"])
        ])

    elif action == "clear_cart":
        session["cart"] = []
        session["state"] = "idle"
        await line_client.reply(reply_token, [
            line_client.text("🗑️ ล้างตะกร้าเรียบร้อย")
        ])

    elif action == "checkout":
        await _handle_checkout(session, reply_token, user_id)

    elif action == "pay_promptpay" and len(parts) >= 3:
        order_id = parts[1]
        total = float(parts[2])
        await _handle_promptpay_pay(reply_token, user_id, order_id, total)

    elif action == "show_menu":
        await _show_menu(reply_token)

    elif action == "show_categories":
        await _show_categories(reply_token)

    elif action == "category":
        cat_name = parts[1] if len(parts) > 1 else ""
        await _show_menu_by_category(reply_token, cat_name)

    elif action == "show_tables":
        await _show_tables(reply_token)

    elif action == "select_table":
        table_id = parts[1] if len(parts) > 1 else ""
        table_name = parts[2] if len(parts) > 2 else table_id
        session["table_id"] = table_id
        session["state"] = "ordering"
        await line_client.reply(reply_token, [
            line_client.text(f"✅ เลือกโต๊ะ {table_name} แล้ว\n\nพิมพ์ชื่อเมนูที่ต้องการสั่งได้เลย! 📝")
        ])

    elif action == "show_help":
        await _show_help(reply_token)

    elif action == "show_profile":
        await _show_profile(reply_token, user_id)

    elif action == "set_table":
        # Show table selection
        await _show_tables(reply_token)

    else:
        logger.debug(f"Unhandled postback data: {data}")


# ═══════════════════════════════════════════════════════════════════════════
# FOLLOW / UNFOLLOW
# ═══════════════════════════════════════════════════════════════════════════

async def _handle_follow(event: dict, reply_token: str, user_id: str):
    profile = await line_client.get_profile(user_id)
    name = profile.display_name if profile else "คุณ"

    welcome_text = (
        f"🎉 สวัสดีครับ {name}!\n\n"
        f"ยินดีต้อนรับสู่ LINE Bot ร้านอาหารของเรา 🍽️\n\n"
        f"**คำสั่งที่ใช้ได้:**\n"
        f"📋 `เมนู` — ดูเมนูทั้งหมด\n"
        f"🔍 `ก๋วยเตี๋ยว` — ค้นหาอาหาร\n"
        f"🛒 `cart` — ดูตะกร้า\n"
        f"✅ `ยืนยัน` — สั่งอาหาร\n"
        f"🪑 `โต๊ะ` — ดูโต๊ะว่าง\n"
        f"❓ `help` — วิธีใช้\n"
    )

    await line_client.reply(reply_token, [
        line_client.text(welcome_text),
        line_client.sticker("446", "1988"),  # LINE greeting sticker
    ])


async def _handle_unfollow(event: dict, user_id: str):
    logger.info(f"User unfollowed: {user_id}")
    # Clean up session
    _user_sessions.pop(user_id, None)


async def _handle_beacon(event: dict, reply_token: str, user_id: str):
    """Handle beacon events (BLE proximity)."""
    hwid = event.get("beacon", {}).get("hwid", "")
    beacon_type = event.get("beacon", {}).get("type", "")
    logger.info(f"Beacon from {user_id}: {beacon_type} ({hwid})")
    await line_client.reply(reply_token, [
        line_client.text(f"📡 ยินดีต้อนรับ! \n(Beacon: {beacon_type})")
    ])


async def _handle_location(msg: dict, reply_token: str, user_id: str):
    title = msg.get("title", "")
    address = msg.get("address", "")
    lat = msg.get("latitude", 0)
    lon = msg.get("longitude", 0)

    # Send GPS ping to queue service
    profile = await line_client.get_profile(user_id)
    customer_name = profile.display_name if profile else f"LINE:{user_id[:8]}"

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(
                f"{GPS_QUEUE_URL}/gps/ping",
                json={
                    "customer_name": customer_name,
                    "latitude": lat,
                    "longitude": lon,
                    "phone": "",
                    "source": "line",
                },
            )
            if resp.status_code == 200:
                data = resp.json()
                dist = data.get("distance_meters", 0)
                status = data.get("geofence_status", "unknown")
                status_emoji = {"arrived": "🏠", "nearby": "📍", "approaching": "🚶"}.get(status, "❓")
                await line_client.reply(reply_token, [
                    line_client.text(
                        f"📍 ได้รับตำแหน่งของคุณแล้ว!\n\n"
                        f"{status_emoji} สถานะ: {status}\n"
                        f"📏 ระยะห่างจากร้าน: {dist:,} เมตร\n\n"
                        f"พิมพ์ `เช็คอิน` เพื่อเข้าคิวครับ"
                    )
                ])
                return
    except Exception as e:
        logger.warning(f"GPS ping failed: {e}")

    await line_client.reply(reply_token, [
        line_client.text(f"📍 ได้รับตำแหน่งของคุณแล้ว: {title or address}")
    ])


# ═══════════════════════════════════════════════════════════════════════════
# GPS QUEUE HANDLERS
# ═══════════════════════════════════════════════════════════════════════════

async def _queue_checkin(reply_token: str, user_id: str):
    """Check in to queue via GPS location."""
    profile = await line_client.get_profile(user_id)
    name = profile.display_name if profile else f"LINE:{user_id[:8]}"

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{GPS_QUEUE_URL}/queue/check-in",
                json={
                    "customer_name": name,
                    "phone": "",
                    "party_size": 1,
                    "source": "line",
                    "user_id": user_id,
                },
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                ticket = data.get("ticket", "")
                wait = data.get("estimated_wait_minutes", 0)
                await line_client.reply(reply_token, [
                    line_client.text(
                        f"✅ **เช็คอินสำเร็จ!**\n\n"
                        f"🎫 หมายเลขคิว: `{ticket}`\n"
                        f"👤 ชื่อ: {name}\n"
                        f"⏳ เวลาโดยประมาณ: {wait} นาที\n\n"
                        f"💡 ส่งตำแหน่งที่ตั้ง (Location) เพื่อคำนวณระยะห่างจากร้าน\n"
                        f"พิมพ์ `คิวของฉัน` เพื่อดูสถานะ"
                    )
                ])
                return
            else:
                error = resp.json().get("error", "unknown error") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
                await line_client.reply(reply_token, [
                    line_client.text(f"❌ เช็คอินไม่สำเร็จ: {error}")
                ])
                return
    except Exception as e:
        logger.warning(f"Queue check-in failed: {e}")
        await line_client.reply(reply_token, [
            line_client.text("❌ เช็คอินไม่สำเร็จ กรุณาลองใหม่อีกครั้ง")
        ])


async def _queue_status(reply_token: str):
    """Show current queue status."""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{GPS_QUEUE_URL}/queue")
            if resp.status_code == 200:
                data = resp.json()
                queue = data.get("queue", [])
                if not queue:
                    await line_client.reply(reply_token, [
                        line_client.text("📋 คิวว่างเปล่า — ไม่มีลูกค้ารอ")
                    ])
                    return

                lines = [f"📋 **คิวปัจจุบัน ({len(queue)} คน)**\n"]
                for i, t in enumerate(queue[:10], 1):
                    status_emoji = {"waiting": "⏳", "called": "📢", "completed": "✅"}.get(t.get("status", ""), "❓")
                    lines.append(
                        f"{i}. {status_emoji} `{t.get('ticket', '')}` — {t.get('customer', '')} "
                        f"(👥 {t.get('party_size', 1)}) — {t.get('status', '')}"
                    )

                await line_client.reply(reply_token, [line_client.text("\n".join(lines))])
                return
    except Exception as e:
        logger.warning(f"Queue status failed: {e}")

    await line_client.reply(reply_token, [
        line_client.text("❌ ไม่สามารถดึงสถานะคิวได้")
    ])


async def _my_queue(reply_token: str, user_id: str):
    """Show user's active queue ticket."""
    profile = await line_client.get_profile(user_id)
    name = profile.display_name if profile else f"LINE:{user_id[:8]}"

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{GPS_QUEUE_URL}/queue")
            if resp.status_code == 200:
                data = resp.json()
                queue = data.get("queue", [])
                my_tickets = [t for t in queue if t.get("customer", "") == name]

                if not my_tickets:
                    await line_client.reply(reply_token, [
                        line_client.text(
                            f"🔍 ไม่พบคิวของคุณ ({name})\n\n"
                            f"พิมพ์ `เช็คอิน` เพื่อเข้าคิว"
                        )
                    ])
                    return

                t = my_tickets[0]
                status_emoji = {"waiting": "⏳", "called": "📢"}.get(t.get("status", ""), "❓")
                await line_client.reply(reply_token, [
                    line_client.text(
                        f"🎫 **คิวของคุณ**\n\n"
                        f"หมายเลข: `{t.get('ticket', '')}`\n"
                        f"สถานะ: {status_emoji} {t.get('status', '')}\n"
                        f"👥 จำนวน: {t.get('party_size', 1)} คน\n"
                        f"📏 ระยะห่าง: {t.get('distance_m', 0):,} เมตร\n"
                        f"⏳ เวลาโดยประมาณ: {t.get('estimated_wait_minutes', t.get('wait_estimate', 0))} นาที"
                    )
                ])
                return
    except Exception as e:
        logger.warning(f"My queue failed: {e}")

    await line_client.reply(reply_token, [
        line_client.text("❌ ไม่สามารถดึงข้อมูลคิวได้")
    ])


async def _queue_preorder(text: str, reply_token: str, user_id: str):
    """Handle pre-order from LINE."""
    profile = await line_client.get_profile(user_id)
    name = profile.display_name if profile else f"LINE:{user_id[:8]}"

    # Parse items from text like "ผัดไทย 2, ต้มยำ 1"
    items = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        parts = part.split()
        if len(parts) >= 2:
            try:
                qty = int(parts[-1])
                item_name = " ".join(parts[:-1])
            except ValueError:
                qty = 1
                item_name = part
        else:
            qty = 1
            item_name = part
        items.append({"name": item_name, "qty": qty})

    if not items:
        await line_client.reply(reply_token, [
            line_client.text("❌ ไม่พบรายการอาหาร กรุณาพิมพ์ใหม่ เช่น `ผัดไทย 2, ต้มยำ 1`")
        ])
        return

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{GPS_QUEUE_URL}/queue/pre-order",
                json={
                    "customer_name": name,
                    "phone": "",
                    "items": items,
                    "party_size": 1,
                },
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                ticket = data.get("ticket", "")
                wait = data.get("estimated_wait_minutes", 0)
                items_text = ", ".join(f"{i['name']}×{i['qty']}" for i in items)
                await line_client.reply(reply_token, [
                    line_client.text(
                        f"✅ **สั่งล่วงหน้าสำเร็จ!**\n\n"
                        f"🎫 หมายเลข: `{ticket}`\n"
                        f"🛒 รายการ: {items_text}\n"
                        f"⏳ เวลาโดยประมาณ: {wait} นาที\n\n"
                        f"พิมพ์ `คิวของฉัน` เพื่อดูสถานะ"
                    )
                ])
                return
            else:
                error = resp.json().get("error", "unknown") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
                await line_client.reply(reply_token, [
                    line_client.text(f"❌ สั่งล่วงหน้าไม่สำเร็จ: {error}")
                ])
                return
    except Exception as e:
        logger.warning(f"Pre-order failed: {e}")
        await line_client.reply(reply_token, [
            line_client.text("❌ สั่งล่วงหน้าไม่สำเร็จ กรุณาลองใหม่อีกครั้ง")
        ])


# ═══════════════════════════════════════════════════════════════════════════
# ACTION HANDLERS
# ═══════════════════════════════════════════════════════════════════════════

async def _show_menu(reply_token: str):
    """Show full menu as flex carousel grouped by category."""
    menu = await _get_menu_from_pos()
    categories = {}
    for item in menu:
        cat = item.get("category", "Other")
        if cat not in categories:
            categories[cat] = []
        categories[cat].append(item)

    # First reply: list categories as quick reply
    quick_items = []
    for cat in categories:
        quick_items.append(
            line_client.quick_reply_item(cat, f"category|{cat}", f"ดูเมนู{cat}")
        )

    await line_client.reply(reply_token, [
        line_client.quick_reply(
            "📋 **เลือกหมวดหมู่เมนู**\nหรือพิมพ์ชื่ออาหารที่ต้องการ",
            quick_items[:13]
        )
    ])


async def _show_categories(reply_token: str):
    """Show categories as a flex carousel."""
    menu = await _get_menu_from_pos()
    categories = {}
    for item in menu:
        cat = item.get("category", "Other")
        if cat not in categories:
            categories[cat] = 0
        categories[cat] += 1

    cat_config = {
        "Appetizer": {"emoji": "🥟", "color": "#ff6b6b"},
        "Main Course": {"emoji": "🍛", "color": "#ffa726"},
        "Dessert": {"emoji": "🍰", "color": "#ab47bc"},
        "Beverage": {"emoji": "🥤", "color": "#42a5f5"},
        "Side Dish": {"emoji": "🥗", "color": "#66bb6a"},
    }

    bubbles = []
    for cat, count in categories.items():
        cfg = cat_config.get(cat, {"emoji": "🍽️", "color": "#888888"})
        bubble = {
            "type": "bubble",
            "hero": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "text",
                        "text": f"{cfg['emoji']} {cat}",
                        "size": "xxl",
                        "weight": "bold",
                        "color": "#ffffff",
                        "align": "center",
                    },
                    {
                        "type": "text",
                        "text": f"{count} รายการ",
                        "size": "md",
                        "color": "#ffffffCC",
                        "align": "center",
                        "margin": "sm",
                    },
                ],
                "paddingAll": "20px",
                "backgroundColor": cfg["color"],
                "height": "120px",
                "justifyContent": "center",
                "alignItems": "center",
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "button",
                        "action": {
                            "type": "postback",
                            "label": f"ดู {cat}",
                            "data": f"category|{cat}",
                            "displayText": f"แสดงเมนู {cat}",
                        },
                        "style": "primary",
                        "color": cfg["color"],
                    }
                ],
            },
        }
        bubbles.append(bubble)

    if bubbles:
        carousel = line_client.flex_carousel(bubbles)
        await line_client.reply(reply_token, [
            line_client.flex("หมวดหมู่เมนู", carousel)
        ])
    else:
        await line_client.reply(reply_token, [
            line_client.text("😅 ยังไม่มีเมนูในระบบ")
        ])


async def _show_menu_by_category(reply_token: str, category: str):
    """Show menu items in a specific category."""
    menu = await _get_menu_from_pos()
    items = [m for m in menu if m.get("category", "").lower() == category.lower()]

    if not items:
        await line_client.reply(reply_token, [
            line_client.text(f"😅 ไม่พบเมนูในหมวด {category}")
        ])
        return

    emoji_map = {"Appetizer": "🥟", "Main Course": "🍛", "Dessert": "🍰", "Beverage": "🥤", "Side Dish": "🥗"}
    emoji = emoji_map.get(category, "🍽️")

    bubbles = []
    for item in items[:10]:
        bubble = line_client.flex_bubble(
            body_boxes=[
                line_client.flex_text(item["name"], weight="bold", size="md"),
                line_client.flex_text(
                    item.get("description", ""), size="xs", color="#888888", wrap=True
                ) if item.get("description") else line_client.flex_spacer("xs"),
                line_client.flex_spacer("sm"),
                line_client.flex_text(
                    f"💰 {item['price']:.0f} บาท",
                    size="md", color="#ff6600", weight="bold"
                ),
            ],
            footer=[
                line_client.flex_button(
                    "➕ เพิ่มในตะกร้า", "postback",
                    data=f"add_cart|{item['id']}|{item['name']}|{item['price']}",
                    displayText=f"เพิ่ม {item['name']}",
                ),
            ],
        )
        bubbles.append(bubble)

    carousel = line_client.flex_carousel(bubbles)
    await line_client.reply(reply_token, [
        line_client.text(f"{emoji} **{category}** ({len(items)} รายการ)"),
        line_client.flex(f"เมนู {category}", carousel),
    ])


async def _show_tables(reply_token: str):
    """Show available tables for selection."""
    tables = await _get_tables_from_pos()

    if not tables:
        await line_client.reply(reply_token, [
            line_client.text("😅 ไม่พบข้อมูลโต๊ะในระบบ")
        ])
        return

    bubbles = []
    for table in tables[:10]:
        capacity = table.get("capacity", 2)
        zone = table.get("zone", "")
        table_name = table.get("name", table.get("id", ""))
        zone_emoji = {"Indoor": "🏠", "Garden": "🌿", "VIP": "⭐", "Outdoor": "🌞"}
        emoji = zone_emoji.get(zone, "🪑")

        bubble = line_client.flex_bubble(
            body_boxes=[
                line_client.flex_text(f"{emoji} {table_name}", weight="bold", size="lg"),
                line_client.flex_text(f"Zone: {zone}", size="sm", color="#888888"),
                line_client.flex_text(f"👥 {capacity} ที่นั่ง", size="sm", color="#888888"),
            ],
            footer=[
                line_client.flex_button(
                    "✅ เลือกโต๊ะนี้", "postback",
                    data=f"select_table|{table['id']}|{table_name}",
                    displayText=f"เลือก {table_name}",
                ),
            ],
        )
        bubbles.append(bubble)

    carousel = line_client.flex_carousel(bubbles)
    await line_client.reply(reply_token, [
        line_client.text("🪑 **เลือกโต๊ะของคุณ**"),
        line_client.flex("เลือกโต๊ะ", carousel),
    ])


async def _handle_checkout(session: dict, reply_token: str, user_id: str):
    """Confirm and place order."""
    cart = session.get("cart", [])
    if not cart:
        await line_client.reply(reply_token, [
            line_client.text("🛒 ตะกร้าว่างเปล่า\nพิมพ์ชื่อเมนูหรือกด `เมนู` เพื่อเริ่มสั่ง")
        ])
        return

    table_id = session.get("table_id", "")

    # Build order
    items = []
    total = 0
    for c in cart:
        items.append({"item_id": c["id"], "name": c["name"], "quantity": c["qty"], "price": c["price"]})
        total += c["price"] * c["qty"]

    # Place order via POS system
    result = await _place_order(table_id, items)

    order_id = result.get("order_id", result.get("id", f"ORD-{datetime.now().strftime('%y%m%d%H%M%S')}"))
    table_str = f"ที่โต๊ะ {session.get('table_id', '')}" if table_id else "(ไม่ระบุโต๊ะ)"

    # ── Auto-earn points ────────────────────────────────────────────
    points_earned = 0
    if REWARD_ENABLED:
        try:
            _, earn_func = await _get_reward_handler()
            if earn_func:
                earn_result = await earn_func(user_id, total, order_id)
                if earn_result and earn_result.get("success"):
                    points_earned = earn_result.get("points_earned", 0)
        except Exception as e:
            logger.warning(f"Auto-earn points failed: {e}")

    if "error" not in result:
        pts_line = f"\n⭐ **ได้รับ {points_earned} แต้มสะสม!**" if points_earned > 0 else ""
        confirm_text = (
            f"✅ **สั่งอาหารสำเร็จ!**\n\n"
            f"📄 เลขออเดอร์: `{order_id}`\n"
            f"{table_str}\n"
            f"\n💵 รวมทั้งหมด: **{total:.0f} บาท**"
            f"{pts_line}\n"
            f"\n⏳ รอเชฟทำให้ก่อนนะครับ 🧑‍🍳\n"
            f"\nพิมพ์ `เช็คออเดอร์ {order_id}` เพื่อดูสถานะ"
        )
    else:
        # Even if POS fails, show the order
        confirm_text = (
            f"✅ **รับออเดอร์แล้ว!**\n\n"
            f"📄 เลขออเดอร์: `{order_id}`\n"
            f"\n💵 รวมทั้งหมด: **{total:.0f} บาท**\n"
            f"⏳ รอสักครู่ครับ\n"
        )

    # Clear cart after order
    item_rows = []
    for it in items:
        item_rows.append({
            "type": "box",
            "layout": "horizontal",
            "contents": [
                {"type": "text", "text": f"{it['name']} x{it['quantity']}", "size": "sm", "color": "#555555", "flex": 4, "wrap": True},
                {"type": "text", "text": f"฿{it['price'] * it['quantity']:.0f}", "size": "sm", "color": "#111111", "align": "end", "flex": 2, "weight": "bold"}
            ]
        })

    receipt_bubble = {
        "type": "bubble",
        "styles": {"header": {"backgroundColor": "#4f46e5"}},
        "header": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                {"type": "text", "text": "🧾 ใบเสร็จรับเงิน / สรุปออเดอร์", "weight": "bold", "color": "#ffffff", "size": "lg"},
                {"type": "text", "text": f"เลขออเดอร์: {order_id}", "color": "#c7d2fe", "size": "xs", "margin": "xs"}
            ]
        },
        "body": {
            "type": "box",
            "layout": "vertical",
            "contents": [
                {"type": "text", "text": f"📍 {table_str}", "size": "sm", "weight": "bold", "color": "#4338ca"},
                {"type": "separator", "margin": "md"},
                {"type": "box", "layout": "vertical", "margin": "md", "spacing": "sm", "contents": item_rows},
                {"type": "separator", "margin": "md"},
                {
                    "type": "box",
                    "layout": "horizontal",
                    "margin": "md",
                    "contents": [
                        {"type": "text", "text": "ยอดรวมสุทธิ", "weight": "bold", "size": "md", "color": "#111111"},
                        {"type": "text", "text": f"฿{total:.0f}", "weight": "bold", "size": "xl", "color": "#4f46e5", "align": "end"}
                    ]
                },
                {"type": "text", "text": f"⭐ ได้รับแต้มสะสม +{points_earned} แต้ม" if points_earned > 0 else "⭐ สะสมแต้มกับสมาชิก POS", "size": "xs", "color": "#059669", "margin": "md"}
            ]
        },
        "footer": {
            "type": "box",
            "layout": "vertical",
            "spacing": "sm",
            "contents": [
                {
                    "type": "button",
                    "action": {"type": "postback", "label": "💳 สแกนจ่าย (PromptPay)", "data": f"pay_promptpay|{order_id}|{total}"},
                    "style": "primary",
                    "color": "#4f46e5"
                },
                {
                    "type": "button",
                    "action": {"type": "message", "label": "🔍 เช็คสถานะออเดอร์", "text": f"เช็คออเดอร์ {order_id}"},
                    "style": "secondary"
                }
            ]
        }
    }

    session["cart"] = []
    session["state"] = "idle"

    await line_client.reply(reply_token, [
        line_client.flex(f"สรุปออเดอร์ {order_id}", receipt_bubble)
    ])


async def _handle_promptpay_pay(reply_token: str, user_id: str, order_id: str, total: float):
    """สร้าง QR PromptPay สำหรับชำระออเดอร์ และเตรียมรับสลิปตรวจด้วย SlipOK.
    เรียกหลัง user กดปุ่ม \"💳 สแกนจ่าย (PromptPay)\"."""
    build_qr, promptpay_id, verify_slip, SlipOKError = await _get_payment_handlers()
    if not build_qr or not promptpay_id:
        await line_client.reply(reply_token, [
            line_client.text("😅 ระบบชำระเงินยังไม่พร้อมใช้งานตอนนี้ กรุณาลองใหม่ภายหลังครับ")
        ])
        return

    try:
        pid = promptpay_id()
        qr = build_qr(amount=total)  # {"base64_png", "promptpay_id", "amount", "payload"}

        # บันทึก PNG ลง static dir เพื่อให้ LINE เข้าถึงผ่าน URL สาธารณะ
        from pathlib import Path
        import base64
        from main import QR_STATIC_DIR
        qr_dir = QR_STATIC_DIR
        fname = f"qr_{order_id}.png"
        qr_path = Path(qr_dir) / fname
        qr_path.write_bytes(base64.b64decode(qr["base64_png"]))
        public_url = f"https://m2igen.com/line/slip_qr/{fname}"
    except Exception as e:
        logger.exception(f"Failed to build PromptPay QR for {order_id}")
        await line_client.reply(reply_token, [
            line_client.text("😅 สร้าง QR การชำระเงินไม่สำเร็จ กรุณาลองใหม่ครับ")
        ])
        return

    # จำ order ที่กำลังจ่ายไว้ในสถานะเพื่อรออัปโหลดสลิป
    session = _get_cart(user_id)
    session["pay_order_id"] = order_id
    session["pay_amount"] = total
    session["state"] = "waiting_slip"

    qr_msg = (
        f"🧾 ชำระเงินออเดอร์ **{order_id}**\n\n"
        f"💵 ยอดที่ต้องโอน: **฿{total:.0f}**\n"
        f"💳 PromptPay: **{pid}**\n\n"
        f"1️⃣ โอนเงินตามยอดด้านบน\n"
        f"2️⃣ ส่งสลิป (ภาพ) กลับมาในแชทนี้\n\n"
        f"⏳ ระบบจะตรวจสลิปให้อัตโนมัติและอัปเดตสถานะออเดอร์"
    )
    await line_client.reply(reply_token, [
        line_client.image(public_url),
        line_client.text(qr_msg),
    ])


async def _handle_payslip_image(msg: dict, reply_token: str, user_id: str, session: dict):
    """รับสลิปภาพจาก user (สถานะ waiting_slip) → ตรวจด้วย SlipOK → อัปเดตออเดอร์เป็น paid."""
    build_qr, promptpay_id, verify_slip, SlipOKError = await _get_payment_handlers()
    order_id = session.get("pay_order_id")
    amount = session.get("pay_amount")
    message_id = msg.get("id", "")

    if not verify_slip or not message_id:
        await line_client.reply(reply_token, [
            line_client.text("😅 ระบบตรวจสลิปยังไม่พร้อม กรุณาลองใหม่ภายหลังครับ")
        ])
        return

    # ดึงภาพสลิปจาก LINE
    img_bytes = await line_client.get_message_content(message_id)
    if not img_bytes:
        await line_client.reply(reply_token, [
            line_client.text("😅 ไม่สามารถดาวน์โหลดสลิปได้ กรุณาส่งสลิปใหม่ครับ")
        ])
        return

    # ตรวจสลิปด้วย SlipOK พร้อมเช็คบัญชีผู้รับตรงพร้อมเพย์ร้าน
    pid = None
    try:
        pid = promptpay_id()
    except Exception:
        pass
    try:
        result = verify_slip(
            file_upload=("slip.jpg", img_bytes, "image/jpeg"),
            log=True,
            amount=amount,
            expected_receiver_proxy=pid,
        )
    except SlipOKError as e:
        logger.warning(f"SlipOK verify failed for {order_id}: {e}")
        await line_client.reply(reply_token, [
            line_client.text(f"❌ ตรวจสลิปไม่ผ่าน: {e}\n\nกรุณาส่งสลิปใหม่ หรือติดต่อพนักงานครับ")
        ])
        return
    except Exception as e:
        logger.exception(f"Unexpected slip verify error: {e}")
        await line_client.reply(reply_token, [
            line_client.text("😅 ระบบตรวจสลิปมีปัญหา กรุณาลองใหม่หรือติดต่อพนักงานครับ")
        ])
        return

    # ตรวจสลิปผ่าน → อัปเดตออเดอร์เป็น paid ที่ POS
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{POS_API_URL}/pos/orders/{order_id}/payment",
                json={"method": "PromptPay", "amount_received": amount},
            )
        if resp.status_code in (200, 201):
            session.pop("pay_order_id", None)
            session.pop("pay_amount", None)
            session["state"] = "idle"
            await line_client.reply(reply_token, [
                line_client.text(
                    f"✅ ชำระเงินออเดอร์ **{order_id}** สำเร็จแล้ว!\n"
                    f"ยอด **฿{amount:.0f}** โอนตรงตามสลิปที่ตรวจพบ\n\n"
                    f"ขอบคุณครับ 🙏"
                )
            ])
        else:
            logger.error(f"POS payment update failed ({resp.status_code}): {resp.text}")
            await line_client.reply(reply_token, [
                line_client.text("⚠️ สลิปตรวจผ่านแล้ว แต่ระบบอัปเดตออเดอร์มีปัญหา ติดต่อพนักงานเพื่อยืนยันครับ")
            ])
    except Exception as e:
        logger.exception(f"POS payment error for {order_id}: {e}")
        await line_client.reply(reply_token, [
            line_client.text("⚠️ สลิปตรวจผ่านแล้ว แต่ระบบอัปเดตออเดอร์มีปัญหา ติดต่อพนักงานเพื่อยืนยันครับ")
        ])


async def _check_order(reply_token: str, order_id: str):
    """Check order status."""
    order = await _get_order_status(order_id)

    if not order:
        await line_client.reply(reply_token, [
            line_client.text(f"😅 ไม่พบออเดอร์ `{order_id}`")
        ])
        return

    items = order.get("items", [])
    status = order.get("status", "pending")
    status_emoji = {"pending": "⏳", "preparing": "👨‍🍳", "served": "✅", "paid": "💳", "completed": "🎉"}

    item_lines = []
    total = 0
    for item in items:
        qty = item.get("quantity", 1)
        price = item.get("price", 0)
        total += qty * price
        item_lines.append(f"• {item.get('name', '')} × {qty} = {qty * price:.0f} บาท")

    status_text = (
        f"📄 **ออเดอร์ {order_id}**\n\n"
        f"สถานะ: {status_emoji.get(status, '⏳')} **{status}**\n"
        f"\n"
        + "\n".join(item_lines) +
        f"\n\n💵 รวม: **{total:.0f} บาท**"
    )

    await line_client.reply(reply_token, [
        line_client.text(status_text)
    ])


async def _show_profile(reply_token: str, user_id: str):
    """Show user profile."""
    profile = await line_client.get_profile(user_id)
    if profile:
        text = (
            f"👤 **โปรไฟล์ของคุณ**\n\n"
            f"ชื่อ: {profile.display_name}\n"
            f"LINE ID: {profile.user_id[:10]}...\n"
        )
        if profile.picture_url:
            await line_client.reply(reply_token, [
                line_client.image(profile.picture_url),
                line_client.text(text),
            ])
        else:
            await line_client.reply(reply_token, [line_client.text(text)])
    else:
        await line_client.reply(reply_token, [
            line_client.text("😅 ไม่สามารถดึงข้อมูลโปรไฟล์ได้")
        ])


async def _show_help(reply_token: str):
    """Show help message."""
    help_text = (
        "🤖 **วิธีใช้ LINE Bot**\n\n"
        "**คำสั่งหลัก:**\n"
        "📋 `เมนู` — ดูเมนูทั้งหมด\n"
        "📂 `หมวดหมู่` — ดูหมวดอาหาร\n"
        "🔍 `พิซซ่า` — ค้นหาเมนู\n"
        "🛒 `cart` — ดูตะกร้าสินค้า\n"
        "✅ `ยืนยัน` — สั่งอาหาร\n"
        "🗑️ `ยกเลิก` — ล้างตะกร้า\n"
        "🪑 `โต๊ะ` — เลือกโต๊ะ\n"
        "🔎 `เช็คออเดอร์ ABC` — ดูสถานะ\n"
        "👤 `profile` — ดูโปรไฟล์\n"
        "\n**การสั่งอาหาร:**\n"
        "1. เลือกโต๊ะ\n"
        "2. พิมพ์ชื่อเมนูที่ต้องการ\n"
        "3. พิมพ์ `ยืนยัน` เพื่อสั่ง\n"
        "\n💡 หรือกดปุ่มใน Rich Menu ด้านล่าง!"
    )
    await line_client.reply(reply_token, [line_client.text(help_text)])
