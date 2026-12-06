import re
import uuid
from typing import Dict, Any, Optional

try:
    from .database import get_db
except (ImportError, ValueError):
    from database import get_db

def detect_store_from_order_id(order_text: str) -> str:
    """
    Intelligently identifies the merchant from typical order ID formats in Thailand.
    """
    text = order_text.strip().upper()
    if re.search(r'^(24|25|26)[0-9]{2}[0-9A-Z]{6,12}$', text) or "SHOPEE" in text:
        return "shopee"
    elif re.search(r'^[0-9]{18,20}$', text) or "TIKTOK" in text:
        return "tiktok"
    elif "MKR" in text or "MAKRO" in text or re.search(r'^MK[0-9]{8,}', text):
        return "makro"
    elif "LOTUS" in text or re.search(r'^LT[0-9]{8,}', text):
        return "lotus"
    elif re.search(r'^[0-9]{15,17}$', text) or "LAZ" in text:
        return "lazada"
    return "shopee"

def claim_order_id(
    user_code: str,
    raw_order_text: str,
    channel: str = "line",
    channel_user_id: Optional[str] = None,
    order_amount: float = 1000.0
) -> Dict[str, Any]:
    """
    Submits an order claim, awards pending SmartPoints, and logs transaction.
    """
    cleaned_order_id = re.sub(r'[^A-Za-z0-9_-]', '', raw_order_text.strip())
    if not cleaned_order_id:
        return {"status": "error", "message": "หมายเลขคำสั่งซื้อไม่ถูกต้อง"}

    store_key = detect_store_from_order_id(cleaned_order_id)
    
    # Estimate points (e.g., 5% to 10% cashback converted to points: 1 point per 1 THB cashback)
    rate_map = {
        "shopee": (0.05, "Shopee Thailand"),
        "tiktok": (0.10, "TikTok Shop"),
        "makro": (0.04, "Makro PRO"),
        "lotus": (0.055, "Lotus's Online"),
        "lazada": (0.06, "Lazada Thailand")
    }
    rate, store_name = rate_map.get(store_key, (0.05, "ร้านค้าพาร์ทเนอร์"))
    
    estimated_cashback = round(order_amount * rate, 2)
    estimated_points = int(estimated_cashback * 10) # e.g. ฿50 cashback = 500 SmartPoints

    conn = get_db()
    cursor = conn.cursor()

    # Check if duplicate order_id
    cursor.execute("SELECT id, user_code, status FROM order_claims WHERE order_id = ?", (cleaned_order_id,))
    existing = cursor.fetchone()
    if existing:
        conn.close()
        return {
            "status": "duplicate",
            "message": f"หมายเลขคำสั่งซื้อ #{cleaned_order_id} ถูกบันทึกในระบบแล้ว (สถานะ: {existing['status']})",
            "order_id": cleaned_order_id,
            "claim_status": existing["status"]
        }

    claim_id = f"clm_{uuid.uuid4().hex[:8]}"

    # Insert claim record
    cursor.execute("""
    INSERT INTO order_claims (claim_id, user_code, channel, channel_user_id, store_key, order_id, estimated_amount, estimated_points, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending')
    """, (claim_id, user_code, channel, channel_user_id, store_key, cleaned_order_id, order_amount, estimated_points))

    # Also record in cashback_orders as pending
    cursor.execute("""
    INSERT OR REPLACE INTO cashback_orders (order_id, user_code, store_name, order_amount, commission_total, cashback_rate, cashback_amount, points_awarded, our_profit, status, network, notes)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
    """, (
        cleaned_order_id, user_code, store_name, order_amount,
        estimated_cashback * 1.3, rate, estimated_cashback, estimated_points,
        estimated_cashback * 0.3, store_key, f"Claimed via {channel.upper()}"
    ))

    # Update user pending points
    cursor.execute("""
    UPDATE users SET pending_points = pending_points + ? WHERE user_code = ?
    """, (estimated_points, user_code))

    # Fetch updated user wallet
    cursor.execute("SELECT points_balance, pending_points, name FROM users WHERE user_code = ?", (user_code,))
    user_row = cursor.fetchone()

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "claim_id": claim_id,
        "order_id": cleaned_order_id,
        "store_key": store_key,
        "store_name": store_name,
        "estimated_points": estimated_points,
        "estimated_cashback_thb": estimated_cashback,
        "user_name": user_row["name"] if user_row else "สมาชิก",
        "current_balance": user_row["points_balance"] if user_row else 0,
        "pending_points": user_row["pending_points"] if user_row else estimated_points,
        "message": f"บันทึกคำสั่งซื้อ #{cleaned_order_id} เรียบร้อยแล้ว! ได้รับ +{estimated_points} SmartPoints (รออนุมัติ)"
    }
