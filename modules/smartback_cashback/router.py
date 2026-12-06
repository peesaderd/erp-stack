from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from typing import Dict, Any, Optional, List
import time
import uuid

try:
    from .database import get_db
    from .link_engine import convert_shopping_link, STORE_CATALOG
    from .claim_engine import claim_order_id
    from .rewards_engine import get_active_rewards, redeem_reward, play_lucky_spin, redeem_custom_wishlist, get_user_wishlist_redemptions
    from .coupon_engine import list_e_coupons, issue_e_coupon, get_user_issued_coupons, verify_and_use_coupon
    from .line_handler import handle_line_event, verify_signature
except (ImportError, ValueError):
    from database import get_db
    from link_engine import convert_shopping_link, STORE_CATALOG
    from claim_engine import claim_order_id
    from rewards_engine import get_active_rewards, redeem_reward, play_lucky_spin, redeem_custom_wishlist, get_user_wishlist_redemptions
    from coupon_engine import list_e_coupons, issue_e_coupon, get_user_issued_coupons, verify_and_use_coupon
    from line_handler import handle_line_event, verify_signature

router = APIRouter(prefix="", tags=["SmartBack Cashback"])

# Request Models
class ConvertLinkRequest(BaseModel):
    user_code: str = "user_pw_9821"
    original_url: str

class WithdrawRequest(BaseModel):
    user_code: str = "user_pw_9821"
    promptpay_id: str
    amount: float

class OrderClaimRequest(BaseModel):
    user_code: str = "user_pw_9821"
    order_id: str
    channel: str = "web" # 'web', 'line', 'pwa'
    channel_user_id: Optional[str] = None
    estimated_amount: float = 1000.0

class RedeemRewardRequest(BaseModel):
    user_code: str = "user_pw_9821"
    reward_code: str
    shipping_name: str
    shipping_phone: str
    shipping_address: str

class CustomWishlistRedeemRequest(BaseModel):
    user_code: str = "user_pw_9821"
    product_url: str
    product_name: str = "สินค้าที่ต้องการ"
    price_thb: float
    shipping_name: str
    shipping_phone: str
    shipping_address: str

class IssueCouponRequest(BaseModel):
    user_code: str = "user_pw_9821"
    coupon_id: str
    recipient_name: str
    recipient_phone: Optional[str] = None
    recipient_line_id: Optional[str] = None

class VerifyCouponRequest(BaseModel):
    serial_code: str

class LuckySpinRequest(BaseModel):
    user_code: str = "user_pw_9821"

class LineAuthRequest(BaseModel):
    code: Optional[str] = None
    redirect_uri: Optional[str] = None
    display_name: Optional[str] = "คุณพีรวัฒน์ (LINE)"
    picture_url: Optional[str] = "https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=150"
    line_id: Optional[str] = None

class GoogleAuthRequest(BaseModel):
    credential: Optional[str] = None
    email: Optional[str] = "peerawat.smartback@gmail.com"
    name: Optional[str] = "Peerawat (Google)"
    avatar_url: Optional[str] = "https://images.unsplash.com/photo-1570295999919-56ceb5ecca61?w=150"
    google_id: Optional[str] = None

class SimulateOrderRequest(BaseModel):
    user_code: str = "user_pw_9821"
    store_key: str = "lotus"
    order_amount: float = 1200.00
    status: str = "pending"
    notes: Optional[str] = "ทดสอบจำลองออเดอร์"

def get_user_wallet_data(user_code: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE user_code = ?", (user_code,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return None

    user_dict = dict(user)

    # Calculate sums from orders
    cursor.execute("""
    SELECT 
        COALESCE(SUM(CASE WHEN status = 'approved' THEN cashback_amount ELSE 0 END), 0) as approved_cashback,
        COALESCE(SUM(CASE WHEN status = 'pending' THEN cashback_amount ELSE 0 END), 0) as pending_cashback
    FROM cashback_orders
    WHERE user_code = ?
    """, (user_code,))
    sums = cursor.fetchone()

    cursor.execute("""
    SELECT COALESCE(SUM(amount), 0) as total_withdrawn FROM withdrawals 
    WHERE user_code = ? AND status = 'completed'
    """, (user_code,))
    withdrawn = cursor.fetchone()["total_withdrawn"]

    # Calculate Points spent on physical goods
    cursor.execute("""
    SELECT COALESCE(SUM(points_spent), 0) as points_spent FROM redemptions
    WHERE user_code = ?
    """, (user_code,))
    pts_spent = cursor.fetchone()["points_spent"]

    available = max(0.0, user_dict.get("points_balance", 1450.0) - withdrawn)
    pending = user_dict.get("pending_points", 725.0)

    # Recent transactions
    cursor.execute("""
    SELECT id, order_id, store_name, order_amount, cashback_amount, points_awarded, status, created_at
    FROM cashback_orders
    WHERE user_code = ?
    ORDER BY created_at DESC LIMIT 10
    """, (user_code,))
    transactions = [dict(row) for row in cursor.fetchall()]

    conn.close()
    return {
        "user": user_dict,
        "wallet": {
            "available_balance": available,
            "pending_balance": pending,
            "points_balance": user_dict.get("points_balance", int(available)),
            "pending_points": user_dict.get("pending_points", int(pending)),
            "total_withdrawn": withdrawn,
            "vip_tier": user_dict["vip_tier"],
            "bonus_multiplier": user_dict["bonus_multiplier"],
            "currency": "THB / SmartPoints"
        },
        "transactions": transactions
    }

# 1. Health check
@router.get("/health")
def health_check():
    return {"status": "ok", "module": "smartback_cashback", "version": "2.1.0", "timestamp": time.time()}

# 2. Convert Shopping Link
@router.post("/link/convert")
def convert_link(payload: ConvertLinkRequest):
    result = convert_shopping_link(payload.user_code, payload.original_url)
    
    # Log click to DB
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO clicks (click_id, user_code, store_key, original_url, tracking_url)
    VALUES (?, ?, ?, ?, ?)
    """, (result["click_id"], payload.user_code, result["store_key"], result["original_url"], result["tracking_url"]))
    conn.commit()
    conn.close()
    return result

# 3. Order ID Claim (LINE Bot & Web)
@router.post("/order/claim")
def submit_order_claim(payload: OrderClaimRequest):
    result = claim_order_id(
        user_code=payload.user_code,
        raw_order_text=payload.order_id,
        channel=payload.channel,
        channel_user_id=payload.channel_user_id,
        order_amount=payload.estimated_amount
    )
    return result

# 4. Wallet & Balances
@router.get("/wallet/{user_code}")
def get_wallet(user_code: str):
    data = get_user_wallet_data(user_code)
    if not data:
        raise HTTPException(status_code=404, detail="User not found")
    return {
        "status": "success",
        "user_code": user_code,
        "name": data["user"]["name"],
        "vip_tier": data["wallet"]["vip_tier"],
        "bonus_multiplier": data["wallet"]["bonus_multiplier"],
        "available_balance": data["wallet"]["available_balance"],
        "pending_balance": data["wallet"]["pending_balance"],
        "points_balance": data["wallet"]["points_balance"],
        "pending_points": data["wallet"]["pending_points"],
        "total_withdrawn": data["wallet"]["total_withdrawn"],
        "transactions": data["transactions"]
    }

# 5. Rewards Catalog (Goods, Vouchers, Bundles)
@router.get("/rewards")
def list_rewards():
    rewards = get_active_rewards()
    return {"status": "success", "rewards": rewards}

# 6. Redeem Reward with SmartPoints
@router.post("/rewards/redeem")
def process_redemption(payload: RedeemRewardRequest):
    result = redeem_reward(
        user_code=payload.user_code,
        reward_code=payload.reward_code,
        shipping_name=payload.shipping_name,
        shipping_phone=payload.shipping_phone,
        shipping_address=payload.shipping_address
    )
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

# 7. Lucky Spin Wheel (10 SmartPoints per spin)
@router.post("/rewards/lucky-spin")
def spin_wheel(payload: LuckySpinRequest):
    result = play_lucky_spin(payload.user_code)
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

# 7.1 Custom Wishlist Redemption (Paste any product URL from Shopee/TikTok)
@router.post("/rewards/custom-redeem")
def process_custom_redemption(payload: CustomWishlistRedeemRequest):
    result = redeem_custom_wishlist(
        user_code=payload.user_code,
        product_url=payload.product_url,
        product_name=payload.product_name,
        price_thb=payload.price_thb,
        shipping_name=payload.shipping_name,
        shipping_phone=payload.shipping_phone,
        shipping_address=payload.shipping_address
    )
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

# 7.2 Get user's custom wishlist redemptions
@router.get("/rewards/my-wishlists/{user_code}")
def get_user_wishlists(user_code: str):
    items = get_user_wishlist_redemptions(user_code)
    return {"status": "success", "items": items}

# 7.3 List E-Coupons Catalog
@router.get("/coupons")
def list_available_coupons():
    coupons = list_e_coupons()
    return {"status": "success", "coupons": coupons}

# 7.4 Issue Personalized E-Coupon (Deduct Points, Assign to Recipient)
@router.post("/coupons/issue")
def issue_coupon(payload: IssueCouponRequest):
    result = issue_e_coupon(
        user_code=payload.user_code,
        coupon_id=payload.coupon_id,
        recipient_name=payload.recipient_name,
        recipient_phone=payload.recipient_phone,
        recipient_line_id=payload.recipient_line_id
    )
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

# 7.5 Get My Issued Coupons
@router.get("/coupons/my-coupons/{user_code}")
def get_my_coupons(user_code: str):
    coupons = get_user_issued_coupons(user_code)
    return {"status": "success", "coupons": coupons}

# 7.6 Verify and Use Coupon
@router.post("/coupons/verify")
def verify_coupon(payload: VerifyCouponRequest):
    result = verify_and_use_coupon(payload.serial_code)
    if result["status"] == "error":
        raise HTTPException(status_code=400, detail=result["message"])
    return result

# 8. Withdrawal / Cash Transfer
@router.post("/withdraw")
def withdraw_funds(payload: WithdrawRequest):
    data = get_user_wallet_data(payload.user_code)
    if not data:
        raise HTTPException(status_code=404, detail="User not found")

    avail = data["wallet"]["available_balance"]
    if payload.amount <= 0 or payload.amount > avail:
        raise HTTPException(status_code=400, detail="ยอดเงินที่ระบุไม่ถูกต้องหรือเกินยอดคงเหลือ")

    ref_code = f"WD-{int(time.time())}-{uuid.uuid4().hex[:4].upper()}"
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO withdrawals (ref_code, user_code, promptpay_id, amount, status)
    VALUES (?, ?, ?, ?, 'completed')
    """, (ref_code, payload.user_code, payload.promptpay_id, payload.amount))

    # Deduct points accordingly
    cursor.execute("""
    UPDATE users SET points_balance = MAX(0, points_balance - ?) WHERE user_code = ?
    """, (int(payload.amount), payload.user_code))

    conn.commit()
    conn.close()

    updated = get_user_wallet_data(payload.user_code)
    return {
        "status": "success",
        "message": f"โอนเงินสำเร็จจำนวน ฿{payload.amount:,.2f} ไปยังพร้อมเพย์ {payload.promptpay_id}",
        "ref_code": ref_code,
        "remaining_balance": updated["wallet"]["available_balance"],
        "remaining_points": updated["wallet"]["points_balance"]
    }

# 9. LINE & Google Auth
@router.post("/auth/line")
def auth_line(payload: LineAuthRequest):
    conn = get_db()
    cursor = conn.cursor()
    u_code = f"user_line_{payload.line_id[-6:]}" if payload.line_id else "user_pw_9821"
    cursor.execute("SELECT * FROM users WHERE user_code = ?", (u_code,))
    user = cursor.fetchone()
    if not user:
        cursor.execute("""
        INSERT INTO users (user_code, name, provider, provider_id, avatar_url, vip_tier, bonus_multiplier, points_balance, pending_points)
        VALUES (?, ?, 'line', ?, ?, 'VIP Gold', 1.2, 1450, 725)
        """, (u_code, payload.display_name or "คุณสมชาย ช้อปเพลิน (LINE)", payload.line_id or "line_109283", payload.picture_url))
        conn.commit()
    conn.close()
    data = get_user_wallet_data(u_code)
    return {"status": "success", "user": data["user"], "wallet": data["wallet"], "token": f"token_{u_code}"}

@router.post("/auth/google")
def auth_google(payload: GoogleAuthRequest):
    conn = get_db()
    cursor = conn.cursor()
    u_code = "user_pw_9821"
    conn.close()
    data = get_user_wallet_data(u_code)
    return {"status": "success", "user": data["user"], "wallet": data["wallet"], "token": f"token_{u_code}"}

# 10. Simulate Order (For QA)
@router.post("/postback/simulate")
def simulate_order(payload: SimulateOrderRequest):
    store = STORE_CATALOG.get(payload.store_key, STORE_CATALOG["shopee"])
    cb_rate = store["commission_rate"] * store["cashback_share"]
    cb_amt = round(payload.order_amount * cb_rate, 2)
    comm_total = round(payload.order_amount * store["commission_rate"], 2)
    our_profit = round(comm_total - cb_amt, 2)
    points_awarded = int(cb_amt * 10)

    order_id = f"SIM-{int(time.time())}-{uuid.uuid4().hex[:4].upper()}"
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO cashback_orders (order_id, user_code, store_name, order_amount, commission_total, cashback_rate, cashback_amount, points_awarded, our_profit, status, network, notes)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'simulation', ?)
    """, (order_id, payload.user_code, store["name"], payload.order_amount, comm_total, cb_rate, cb_amt, points_awarded, our_profit, payload.status, payload.notes))

    if payload.status == "approved":
        cursor.execute("UPDATE users SET points_balance = points_balance + ? WHERE user_code = ?", (points_awarded, payload.user_code))
    else:
        cursor.execute("UPDATE users SET pending_points = pending_points + ? WHERE user_code = ?", (points_awarded, payload.user_code))

    conn.commit()
    conn.close()

    updated = get_user_wallet_data(payload.user_code)
    return {
        "status": "success",
        "order_id": order_id,
        "cashback_amount": cb_amt,
        "points_awarded": points_awarded,
        "store_name": store["name"],
        "wallet": updated["wallet"]
    }

# 11. LINE Webhook
@router.post("/line/webhook")
async def line_webhook(request: Request):
    signature = request.headers.get("X-Line-Signature", "")
    body_bytes = await request.body()

    # In production, check signature
    is_valid = verify_signature(body_bytes, signature)
    if not is_valid:
        # If signature fails, still log or allow during initial handshake test
        print(f"Warning: LINE signature mismatch or empty ({signature})")

    try:
        import json
        body_json = json.loads(body_bytes.decode("utf-8"))
        events = body_json.get("events", [])
        for ev in events:
            handle_line_event(ev)
    except Exception as e:
        print(f"Error handling LINE event: {e}")

    return {"status": "ok"}

