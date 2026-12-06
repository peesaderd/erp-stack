import random
import uuid
from typing import Dict, Any, List

try:
    from .database import get_db
except (ImportError, ValueError):
    from database import get_db

def get_active_rewards() -> List[Dict[str, Any]]:
    """
    Returns available physical and voucher rewards.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT reward_code, title, category, points_cost, market_value, cost_price, stock_qty, image_url, description
    FROM rewards_catalog
    WHERE is_active = 1 AND stock_qty > 0
    ORDER BY points_cost ASC
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def redeem_reward(
    user_code: str,
    reward_code: str,
    shipping_name: str,
    shipping_phone: str,
    shipping_address: str
) -> Dict[str, Any]:
    """
    Deducts user points, reduces stock, and logs delivery order.
    """
    conn = get_db()
    cursor = conn.cursor()

    # Check user balance
    cursor.execute("SELECT points_balance, name FROM users WHERE user_code = ?", (user_code,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return {"status": "error", "message": "ไม่พบข้อมูลผู้ใช้งาน"}

    # Check reward availability
    cursor.execute("SELECT * FROM rewards_catalog WHERE reward_code = ? AND is_active = 1", (reward_code,))
    reward = cursor.fetchone()
    if not reward or reward["stock_qty"] <= 0:
        conn.close()
        return {"status": "error", "message": "สินค้าหมดหรือไม่พร้อมใช้งาน"}

    if user["points_balance"] < reward["points_cost"]:
        conn.close()
        return {
            "status": "error",
            "message": f"แต้มไม่เพียงพอ (ต้องการ {reward['points_cost']} แต้ม, คุณมี {user['points_balance']} แต้ม)"
        }

    redeem_id = f"rdm_{uuid.uuid4().hex[:8]}"

    # Deduct points
    cursor.execute("""
    UPDATE users SET points_balance = points_balance - ? WHERE user_code = ?
    """, (reward["points_cost"], user_code))

    # Reduce stock
    cursor.execute("""
    UPDATE rewards_catalog SET stock_qty = stock_qty - 1 WHERE reward_code = ?
    """, (reward_code,))

    # Log redemption
    cursor.execute("""
    INSERT INTO redemptions (redeem_id, user_code, reward_code, points_spent, shipping_name, shipping_phone, shipping_address, status)
    VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_delivery')
    """, (redeem_id, user_code, reward_code, reward["points_cost"], shipping_name, shipping_phone, shipping_address))

    cursor.execute("SELECT points_balance FROM users WHERE user_code = ?", (user_code,))
    updated_bal = cursor.fetchone()["points_balance"]

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "redeem_id": redeem_id,
        "reward_title": reward["title"],
        "points_spent": reward["points_cost"],
        "remaining_points": updated_bal,
        "message": f"แลกของรางวัล '{reward['title']}' สำเร็จ! ทีมงานจะจัดส่งไปยัง {shipping_address} โดยเร็วที่สุด"
    }

def play_lucky_spin(user_code: str) -> Dict[str, Any]:
    """
    Gamification wheel spin costing 10 SmartPoints with weighted odds.
    Burns point liability while maintaining excitement.
    """
    SPIN_COST = 10

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT points_balance FROM users WHERE user_code = ?", (user_code,))
    user = cursor.fetchone()

    if not user or user["points_balance"] < SPIN_COST:
        conn.close()
        return {"status": "error", "message": f"แต้มสะสมไม่พอสำหรับการหมุน (ต้องการ {SPIN_COST} แต้ม)"}

    # Deduct 10 points
    cursor.execute("UPDATE users SET points_balance = points_balance - ? WHERE user_code = ?", (SPIN_COST, user_code))

    # Weighted prizes
    prizes = [
        {"title": "ขอบคุณที่ร่วมสนุก (พยายามอีกนิดนะ!)", "type": "try_again", "value": 0.0, "weight": 45},
        {"title": "รับแต้มปลอบใจ +5 SmartPoints", "type": "points", "value": 5.0, "weight": 35},
        {"title": "โชคสองชั้น! รับแต้มคืน +20 SmartPoints", "type": "points", "value": 20.0, "weight": 14},
        {"title": "คูปองส่วนลด 50 บาท (Bakehouse)", "type": "voucher", "value": 50.0, "weight": 5},
        {"title": "แจ็กพอต! ชุดหม้อต้มกาแฟ Moka Pot ฟรี 1 ชุด!", "type": "goods", "value": 389.0, "weight": 1}
    ]

    selected = random.choices(prizes, weights=[p["weight"] for p in prizes])[0]

    # Award prize if points
    if selected["type"] == "points":
        cursor.execute("UPDATE users SET points_balance = points_balance + ? WHERE user_code = ?", (int(selected["value"]), user_code))

    spin_id = f"spn_{uuid.uuid4().hex[:8]}"
    cursor.execute("""
    INSERT INTO lucky_spins (spin_id, user_code, points_spent, prize_title, prize_type, prize_value)
    VALUES (?, ?, ?, ?, ?, ?)
    """, (spin_id, user_code, SPIN_COST, selected["title"], selected["type"], selected["value"]))

    cursor.execute("SELECT points_balance FROM users WHERE user_code = ?", (user_code,))
    updated_bal = cursor.fetchone()["points_balance"]

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "spin_id": spin_id,
        "prize": selected["title"],
        "prize_type": selected["type"],
        "remaining_points": updated_bal,
        "message": f"ยินดีด้วย! คุณได้รับ: {selected['title']}"
    }

def redeem_custom_wishlist(
    user_code: str,
    product_url: str,
    product_name: str,
    price_thb: float,
    shipping_name: str,
    shipping_phone: str,
    shipping_address: str
) -> Dict[str, Any]:
    """
    Allows user to paste ANY product URL from Shopee/TikTok/Lazada to redeem using SmartPoints.
    Points calculation: 1 THB = 10 SmartPoints (e.g. 150 THB = 1,500 points).
    """
    if price_thb <= 0:
        return {"status": "error", "message": "กรุณาระบุราคาสินค้าที่ถูกต้อง"}

    points_required = int(round(price_thb * 10))

    conn = get_db()
    cursor = conn.cursor()

    # Check user balance
    cursor.execute("SELECT points_balance, name FROM users WHERE user_code = ?", (user_code,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return {"status": "error", "message": "ไม่พบข้อมูลผู้ใช้งาน"}

    if user["points_balance"] < points_required:
        conn.close()
        return {
            "status": "error",
            "message": f"แต้มสะสมไม่เพียงพอ (สินค้าราคา {price_thb:,.2f} บ. ต้องใช้ {points_required:,} แต้ม, คุณมี {user['points_balance']:,} แต้ม)"
        }

    # Detect store
    store_key = "shopee"
    low_url = product_url.lower()
    if "tiktok" in low_url:
        store_key = "tiktok"
    elif "lazada" in low_url:
        store_key = "lazada"
    elif "lotus" in low_url:
        store_key = "lotus"
    elif "makro" in low_url:
        store_key = "makro"

    wishlist_id = f"wsh_{uuid.uuid4().hex[:8]}"

    # Deduct points
    cursor.execute("""
    UPDATE users SET points_balance = points_balance - ? WHERE user_code = ?
    """, (points_required, user_code))

    # Insert wishlist redemption record
    cursor.execute("""
    INSERT INTO custom_wishlist_redemptions (
        wishlist_id, user_code, product_url, product_name, store_key, price_thb, points_cost,
        shipping_name, shipping_phone, shipping_address, status
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_purchase')
    """, (wishlist_id, user_code, product_url, product_name, store_key, price_thb, points_required,
          shipping_name, shipping_phone, shipping_address))

    cursor.execute("SELECT points_balance FROM users WHERE user_code = ?", (user_code,))
    updated_bal = cursor.fetchone()["points_balance"]

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "wishlist_id": wishlist_id,
        "product_name": product_name or "สินค้าที่คุณเลือก",
        "store_key": store_key,
        "price_thb": price_thb,
        "points_cost": points_required,
        "remaining_points": updated_bal,
        "shipping_address": shipping_address,
        "message": f"รับคำขอแลกของรางวัล '{product_name or 'สินค้าที่คุณเลือก'}' เรียบร้อยแล้ว! แอดมินจะกดสั่งซื้อและจัดส่งให้ถึงบ้านครับ"
    }

def get_user_wishlist_redemptions(user_code: str) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT wishlist_id, product_url, product_name, store_key, price_thb, points_cost,
           shipping_name, shipping_phone, shipping_address, tracking_no, status, created_at
    FROM custom_wishlist_redemptions
    WHERE user_code = ?
    ORDER BY created_at DESC
    """, (user_code,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

