import uuid
import random
import time
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional

try:
    from .database import get_db
except (ImportError, ValueError):
    from database import get_db

def list_e_coupons() -> List[Dict[str, Any]]:
    """
    Returns available E-Coupons for redemption/purchase.
    """
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT coupon_id, title, brand, discount_thb, points_cost, image_url, description, terms
    FROM e_coupons_catalog
    WHERE is_active = 1
    ORDER BY points_cost ASC
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def issue_e_coupon(
    user_code: str,
    coupon_id: str,
    recipient_name: str,
    recipient_phone: Optional[str] = None,
    recipient_line_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Issues a personalized E-Voucher with the recipient's name, unique serial code, and secret promo code.
    Deducts user SmartPoints and logs issuance.
    """
    conn = get_db()
    cursor = conn.cursor()

    # 1. Check coupon definition
    cursor.execute("SELECT * FROM e_coupons_catalog WHERE coupon_id = ? AND is_active = 1", (coupon_id,))
    coupon = cursor.fetchone()
    if not coupon:
        conn.close()
        return {"status": "error", "message": "ไม่พบคูปองที่ต้องการแลก"}

    # 2. Check user points
    cursor.execute("SELECT points_balance, name, phone FROM users WHERE user_code = ?", (user_code,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return {"status": "error", "message": "ไม่พบข้อมูลผู้ใช้งาน"}

    points_cost = coupon["points_cost"]
    if user["points_balance"] < points_cost:
        conn.close()
        return {
            "status": "error",
            "message": f"แต้มสะสมไม่เพียงพอ (ต้องการ {points_cost:,} แต้ม, คุณมี {user['points_balance']:,} แต้ม)"
        }

    # 3. Generate Unique Serial & Promo Code
    brand_prefix = coupon["brand"].upper()[:2]
    serial_code = f"SB-{brand_prefix}-{uuid.uuid4().hex[:6].upper()}"
    secret_code = f"SMART{int(coupon['discount_thb'])}-{uuid.uuid4().hex[:4].upper()}"

    # Expiry 30 days
    expires_at = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")

    clean_recipient = recipient_name.strip() if recipient_name else user["name"]
    clean_phone = recipient_phone.strip() if recipient_phone else user["phone"]

    # 4. Deduct points
    cursor.execute("""
    UPDATE users SET points_balance = points_balance - ? WHERE user_code = ?
    """, (points_cost, user_code))

    # 5. Insert issued coupon
    cursor.execute("""
    INSERT INTO user_issued_coupons (
        serial_code, coupon_id, user_code, recipient_name, recipient_phone, recipient_line_id,
        brand, title, discount_thb, points_spent, secret_code, status, expires_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?)
    """, (
        serial_code, coupon_id, user_code, clean_recipient, clean_phone, recipient_line_id,
        coupon["brand"], coupon["title"], coupon["discount_thb"], points_cost, secret_code, expires_at
    ))

    cursor.execute("SELECT points_balance FROM users WHERE user_code = ?", (user_code,))
    updated_bal = cursor.fetchone()["points_balance"]

    conn.commit()
    conn.close()

    return {
        "status": "success",
        "serial_code": serial_code,
        "coupon_id": coupon_id,
        "title": coupon["title"],
        "brand": coupon["brand"],
        "discount_thb": coupon["discount_thb"],
        "recipient_name": clean_recipient,
        "secret_code": secret_code,
        "expires_at": expires_at,
        "points_spent": points_cost,
        "remaining_points": updated_bal,
        "message": f"ออกคูปองส่วนลด {coupon['discount_thb']:.0f} บาท ให้แก่ '{clean_recipient}' สำเร็จเรียบร้อยแล้ว!"
    }

def get_user_issued_coupons(user_code: str) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT serial_code, coupon_id, user_code, recipient_name, recipient_phone,
           brand, title, discount_thb, points_spent, secret_code, status, expires_at, created_at, used_at
    FROM user_issued_coupons
    WHERE user_code = ?
    ORDER BY created_at DESC
    """, (user_code,))
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return rows

def verify_and_use_coupon(serial_code: str) -> Dict[str, Any]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM user_issued_coupons WHERE serial_code = ?", (serial_code,))
    cpn = cursor.fetchone()
    if not cpn:
        conn.close()
        return {"status": "error", "message": "ไม่พบรหัสคูปองนี้"}

    if cpn["status"] == "used":
        conn.close()
        return {"status": "error", "message": f"คูปองนี้ถูกใช้ไปแล้วเมื่อ {cpn['used_at']}"}

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cursor.execute("UPDATE user_issued_coupons SET status = 'used', used_at = ? WHERE serial_code = ?", (now_str, serial_code))
    conn.commit()
    conn.close()

    return {
        "status": "success",
        "serial_code": serial_code,
        "recipient_name": cpn["recipient_name"],
        "discount_thb": cpn["discount_thb"],
        "message": f"ยืนยันการใช้คูปองส่วนลด {cpn['discount_thb']} บาท ของ '{cpn['recipient_name']}' สำเร็จ!"
    }
