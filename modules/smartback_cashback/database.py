import sqlite3
import os
import uuid
import time
from datetime import datetime

DB_PATH = os.environ.get(
    "SMARTBACK_DB_PATH",
    "/home/openhands/erp-stack/modules/smartback_cashback/smartback.db"
    if os.path.exists("/home/openhands/erp-stack")
    else os.path.join(os.path.dirname(__file__), "smartback.db")
)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    conn = get_db()
    cursor = conn.cursor()

    # 1. Users table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_code TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        phone TEXT,
        email TEXT,
        promptpay_id TEXT,
        provider TEXT DEFAULT 'guest', -- 'line', 'google', 'guest'
        provider_id TEXT,
        avatar_url TEXT,
        token TEXT,
        vip_tier TEXT DEFAULT 'VIP Gold',
        bonus_multiplier REAL DEFAULT 1.2,
        points_balance INTEGER DEFAULT 1450,
        pending_points INTEGER DEFAULT 725,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Upgrade check for users
    cursor.execute("PRAGMA table_info(users)")
    existing_cols = [col[1] for col in cursor.fetchall()]
    for col_name, col_type in [
        ("email", "TEXT"),
        ("provider", "TEXT DEFAULT 'guest'"),
        ("provider_id", "TEXT"),
        ("avatar_url", "TEXT"),
        ("token", "TEXT"),
        ("last_login", "TEXT"),
        ("points_balance", "INTEGER DEFAULT 1450"),
        ("pending_points", "INTEGER DEFAULT 725")
    ]:
        if col_name not in existing_cols:
            try:
                cursor.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")
            except Exception:
                pass

    # 2. Clicks table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS clicks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        click_id TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        store_key TEXT NOT NULL,
        original_url TEXT NOT NULL,
        tracking_url TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 3. Cashback Orders table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS cashback_orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        store_name TEXT NOT NULL,
        order_amount REAL NOT NULL,
        commission_total REAL NOT NULL,
        cashback_rate REAL NOT NULL,
        cashback_amount REAL NOT NULL,
        points_awarded INTEGER DEFAULT 0,
        our_profit REAL NOT NULL,
        status TEXT NOT NULL, -- 'pending', 'approved', 'rejected'
        network TEXT DEFAULT 'priceza',
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # Upgrade check for cashback_orders
    cursor.execute("PRAGMA table_info(cashback_orders)")
    order_cols = [col[1] for col in cursor.fetchall()]
    if "points_awarded" not in order_cols:
        try:
            cursor.execute("ALTER TABLE cashback_orders ADD COLUMN points_awarded INTEGER DEFAULT 0")
        except Exception:
            pass

    # 4. Withdrawals / Cash Redemptions
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS withdrawals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ref_code TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        promptpay_id TEXT NOT NULL,
        amount REAL NOT NULL,
        points_deducted INTEGER DEFAULT 0,
        status TEXT NOT NULL, -- 'completed', 'pending'
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 5. Order Claims (LINE Bot & Web Order ID Claim)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS order_claims (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        claim_id TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        channel TEXT DEFAULT 'line', -- 'line', 'web', 'pwa'
        channel_user_id TEXT,
        store_key TEXT NOT NULL, -- 'shopee', 'tiktok', 'makro', 'lotus', 'lazada'
        order_id TEXT NOT NULL,
        estimated_amount REAL DEFAULT 0.0,
        estimated_points INTEGER DEFAULT 0,
        status TEXT DEFAULT 'pending', -- 'pending', 'approved', 'rejected'
        approved_at TIMESTAMP,
        notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 6. Rewards Catalog (Goods, Vouchers, Bundles)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rewards_catalog (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reward_code TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        category TEXT NOT NULL, -- 'gadget', 'kitchen', 'voucher', 'daily'
        points_cost INTEGER NOT NULL,
        market_value REAL NOT NULL,
        cost_price REAL NOT NULL,
        stock_qty INTEGER DEFAULT 100,
        image_url TEXT,
        description TEXT,
        is_active INTEGER DEFAULT 1
    );
    """)

    # 7. Redemptions (Order of goods/vouchers using SmartPoints)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS redemptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        redeem_id TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        reward_code TEXT NOT NULL,
        points_spent INTEGER NOT NULL,
        shipping_name TEXT,
        shipping_phone TEXT,
        shipping_address TEXT,
        tracking_no TEXT,
        status TEXT DEFAULT 'pending_delivery', -- 'pending_delivery', 'shipped', 'completed'
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 8. Lucky Spins (Burn small points & Gamification)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS lucky_spins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        spin_id TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        points_spent INTEGER DEFAULT 10,
        prize_title TEXT NOT NULL,
        prize_type TEXT NOT NULL, -- 'points', 'voucher', 'goods', 'try_again'
        prize_value REAL DEFAULT 0.0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 9. Custom Wishlist Redemptions (User pastes Shopee/TikTok product link to redeem)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS custom_wishlist_redemptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        wishlist_id TEXT UNIQUE NOT NULL,
        user_code TEXT NOT NULL,
        product_url TEXT NOT NULL,
        product_name TEXT,
        store_key TEXT DEFAULT 'shopee',
        price_thb REAL NOT NULL,
        points_cost INTEGER NOT NULL,
        shipping_name TEXT NOT NULL,
        shipping_phone TEXT NOT NULL,
        shipping_address TEXT NOT NULL,
        tracking_no TEXT,
        status TEXT DEFAULT 'pending_purchase', -- 'pending_purchase', 'ordered', 'shipped', 'cancelled'
        admin_notes TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    """)

    # 10. E-Coupons Catalog (Digital Vouchers)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS e_coupons_catalog (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        coupon_id TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        brand TEXT NOT NULL, -- 'shopee', 'lotus', 'bakehouse', '7eleven', 'lazada'
        discount_thb REAL NOT NULL,
        points_cost INTEGER NOT NULL,
        image_url TEXT,
        description TEXT,
        terms TEXT,
        is_active INTEGER DEFAULT 1
    );
    """)

    # 11. User Issued Coupons (Personalized E-Vouchers with Recipient Name)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_issued_coupons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        serial_code TEXT UNIQUE NOT NULL,
        coupon_id TEXT NOT NULL,
        user_code TEXT NOT NULL,
        recipient_name TEXT NOT NULL,
        recipient_phone TEXT,
        recipient_line_id TEXT,
        brand TEXT NOT NULL,
        title TEXT NOT NULL,
        discount_thb REAL NOT NULL,
        points_spent INTEGER NOT NULL,
        secret_code TEXT NOT NULL,
        status TEXT DEFAULT 'active', -- 'active', 'used', 'expired'
        expires_at TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        used_at TIMESTAMP
    );
    """)

    # Seed Default User
    cursor.execute("SELECT id FROM users WHERE user_code = 'user_pw_9821'")
    if not cursor.fetchone():
        cursor.execute("""
        INSERT INTO users (user_code, name, phone, email, promptpay_id, provider, vip_tier, bonus_multiplier, points_balance, pending_points)
        VALUES ('user_pw_9821', 'คุณพีรวัฒน์ (Admin VIP)', '089-123-4567', 'somchai.line@smartback.me', '089-123-4567', 'line', 'VIP Platinum (1.5x)', 1.5, 1450, 725)
        """)

    # Seed Sample Rewards Catalog
    cursor.execute("SELECT COUNT(*) as cnt FROM rewards_catalog")
    if cursor.fetchone()["cnt"] == 0:
        sample_rewards = [
            ("REW_MOKA", "ชุดหม้อต้มกาแฟ Moka Pot สไตล์อิตาลี (3 ถ้วย)", "kitchen", 450, 389.0, 75.0, 50, "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?w=300", "หม้อต้มกาแฟอลูมิเนียมเกรดพรีเมียม กาแฟหอมกรุ่นทุกเช้า"),
            ("REW_TYESO", "แก้วเก็บความเย็น Tyeso สแตนเลส 304 (710ml)", "daily", 320, 250.0, 48.0, 100, "https://images.unsplash.com/photo-1577937927133-66ef06acdf18?w=300", "เก็บความเย็นได้นาน 18 ชม. สีมินิมอล มีหูหิ้วพกพา"),
            ("REW_UMBRELLA", "ร่มพับกัน UV อัตโนมัติ ป้องกันลมแรง 8 ก้าน", "daily", 180, 159.0, 32.0, 80, "https://images.unsplash.com/photo-1517457373958-b7bdd4587205?w=300", "เปิด-ปิดอัตโนมัติด้วยปุ่มเดียว พกพาสะดวก กันแดดกันฝน"),
            ("REW_BAKEHOUSE_100", "คูปองส่วนลด 100 บาท (ร้าน Bakehouse & Café)", "voucher", 120, 100.0, 60.0, 999, "https://images.unsplash.com/photo-1509440159596-0249088772ff?w=300", "ใช้เป็นส่วนลดเบเกอรี่และเครื่องดื่มได้ทุกสาขาในเครือ"),
            ("REW_FASTCHARGE", "สายชาร์จไว 65W Nylon Braided 3-in-1", "gadget", 150, 129.0, 25.0, 120, "https://images.unsplash.com/photo-1583863788434-e58a36330cf0?w=300", "รองรับ Type-C, Lightning, Micro USB ชาร์จพร้อมกัน 3 เครื่อง")
        ]
        cursor.executemany("""
        INSERT INTO rewards_catalog (reward_code, title, category, points_cost, market_value, cost_price, stock_qty, image_url, description)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_rewards)

    # Seed Sample E-Coupons Catalog
    cursor.execute("SELECT COUNT(*) as cnt FROM e_coupons_catalog")
    if cursor.fetchone()["cnt"] == 0:
        sample_coupons = [
            ("CPN_SP_30", "คูปองส่วนลด Shopee 30 บาท", "shopee", 30.0, 300, "https://images.unsplash.com/photo-1556742049-0a67c5574f73?w=300", "ใช้เป็นส่วนลดคำสั่งซื้อสินค้าในแอป Shopee ทุกหมวดหมู่", "ขั้นต่ำ 100 บาท ใช้ได้ 30 วัน"),
            ("CPN_SP_50", "คูปองส่วนลด Shopee 50 บาท", "shopee", 50.0, 500, "https://images.unsplash.com/photo-1556742049-0a67c5574f73?w=300", "ใช้เป็นส่วนลดคำสั่งซื้อสินค้าในแอป Shopee ยอดนิยม", "ขั้นต่ำ 200 บาท ใช้ได้ 30 วัน"),
            ("CPN_LOTUS_100", "บัตรกำนัลเงินสด Lotus's 100 บาท", "lotus", 100.0, 1000, "https://images.unsplash.com/photo-1578916171728-46686eac8d58?w=300", "ใช้ซื้อของกินของสดและของใช้ในห้างโลตัสทุกสาขา", "ไม่มีขั้นต่ำ สแกนบาร์โค้ดหน้าร้าน"),
            ("CPN_BAKE_50", "คูปองเงินสด Bakehouse & Café 50 บาท", "bakehouse", 50.0, 350, "https://images.unsplash.com/photo-1509440159596-0249088772ff?w=300", "ใช้แลกเครื่องดื่มและเบเกอรี่ในเครือได้ทันที", "ไม่มีขั้นต่ำ แสดงโค้ดหน้าร้าน"),
            ("CPN_711_50", "คูปองเงินสด 7-Eleven 50 บาท", "7eleven", 50.0, 500, "https://images.unsplash.com/photo-1534723452862-4c874018d66d?w=300", "ใช้ซื้อสินค้าได้ที่ 7-Eleven ทุกสาขาทั่วประเทศ", "ไม่มีขั้นต่ำ สแกนบาร์โค้ด")
        ]
        cursor.executemany("""
        INSERT INTO e_coupons_catalog (coupon_id, title, brand, discount_thb, points_cost, image_url, description, terms)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, sample_coupons)

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("SmartBack Cashback Database initialized successfully.")
