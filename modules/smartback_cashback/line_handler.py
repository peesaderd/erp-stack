import os
import hmac
import hashlib
import base64
import json
import re
import requests
from typing import Dict, Any, Optional

try:
    from .link_engine import convert_shopping_link
    from .claim_engine import claim_order_id
    from .rewards_engine import get_active_rewards
    from .database import get_db
except (ImportError, ValueError):
    from link_engine import convert_shopping_link
    from claim_engine import claim_order_id
    from rewards_engine import get_active_rewards
    from database import get_db

LINE_CHANNEL_SECRET = os.environ.get("SMARTBACK_LINE_CHANNEL_SECRET", "")
LINE_CHANNEL_ID = os.environ.get("SMARTBACK_LINE_CHANNEL_ID", "")

# Cached access token
_cached_token = None

def get_channel_access_token() -> str:
    global _cached_token
    if _cached_token:
        return _cached_token
    url = "https://api.line.me/v2/oauth/accessToken"
    data = {
        "grant_type": "client_credentials",
        "client_id": LINE_CHANNEL_ID,
        "client_secret": LINE_CHANNEL_SECRET
    }
    r = requests.post(url, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=10)
    if r.status_code == 200:
        _cached_token = r.json().get("access_token")
        return _cached_token
    # Fallback to known active token if issue fails
    return os.environ.get("SMARTBACK_LINE_FALLBACK_TOKEN", "")

def verify_signature(body_bytes: bytes, signature: str) -> bool:
    if not signature:
        return False
    hash_val = hmac.new(LINE_CHANNEL_SECRET.encode('utf-8'), body_bytes, hashlib.sha256).digest()
    expected_sig = base64.b64encode(hash_val).decode('utf-8')
    return hmac.compare_digest(expected_sig, signature)

def reply_line_messages(reply_token: str, messages: list):
    token = get_channel_access_token()
    url = "https://api.line.me/v2/bot/message/reply"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}"
    }
    payload = {
        "replyToken": reply_token,
        "messages": messages
    }
    try:
        r = requests.post(url, json=payload, headers=headers, timeout=10)
        return r.status_code, r.text
    except Exception as e:
        return 500, str(e)

def build_welcome_flex(display_name: str = "คุณลูกค้า") -> dict:
    return {
        "type": "flex",
        "altText": "ยินดีต้อนรับสู่ SmartBack ช้อปได้เงินคืน!",
        "contents": {
            "type": "bubble",
            "hero": {
                "type": "image",
                "url": "https://images.unsplash.com/photo-1607082348824-0a96f2a4b9da?w=800",
                "size": "full",
                "aspectRatio": "20:13",
                "aspectMode": "cover"
            },
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "text",
                        "text": f"สวัสดีครับ {display_name} 🎉",
                        "weight": "bold",
                        "size": "xl",
                        "color": "#111827"
                    },
                    {
                        "type": "text",
                        "text": "ยินดีต้อนรับสู่ SmartBack ผู้ช่วยช้อปได้เงินคืน & สะสมแต้มแลกของรางวัลฟรี!",
                        "size": "sm",
                        "color": "#4B5563",
                        "wrap": True,
                        "margin": "md"
                    },
                    {
                        "type": "separator",
                        "margin": "lg"
                    },
                    {
                        "type": "box",
                        "layout": "vertical",
                        "margin": "lg",
                        "spacing": "sm",
                        "contents": [
                            {
                                "type": "text",
                                "text": "💡 วิธีรับแต้มง่ายๆ ใน 2 ขั้นตอน:",
                                "weight": "bold",
                                "size": "sm",
                                "color": "#059669"
                            },
                            {
                                "type": "text",
                                "text": "1. ส่งลิงก์สินค้า (Shopee/TikTok/Lazada) มาที่นี่เพื่อรับลิงก์ช้อป",
                                "size": "xs",
                                "color": "#374151"
                            },
                            {
                                "type": "text",
                                "text": "2. ช้อปเสร็จแล้ว นำ 'เลขออเดอร์' มาแปะรับแต้ม SmartPoints ทันที!",
                                "size": "xs",
                                "color": "#374151"
                            }
                        ]
                    }
                ]
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "spacing": "sm",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "sm",
                        "color": "#059669",
                        "action": {
                            "type": "uri",
                            "label": "🚀 เปิด SmartBack Web App",
                            "uri": "https://smartback.m2igen.com/"
                        }
                    }
                ]
            }
        }
    }

def build_converted_link_flex(result: dict) -> dict:
    store_name = result.get("store_name", "ร้านค้าออนไลน์")
    cashback_rate = result.get("cashback_rate", "สูงสุด 10%")
    tracking_url = result.get("tracking_url", "")
    sub_id = result.get("sub_id", "")

    return {
        "type": "flex",
        "altText": f"แปลงลิงก์สำเร็จ! ช้อป {store_name} รับแต้มคืน {cashback_rate}",
        "contents": {
            "type": "bubble",
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "text",
                        "text": f"🛒 ลิงก์ช้อปรับแต้มคืน: {store_name}",
                        "weight": "bold",
                        "size": "lg",
                        "color": "#059669"
                    },
                    {
                        "type": "text",
                        "text": f"อัตราผลตอบแทน: {cashback_rate} SmartPoints",
                        "size": "sm",
                        "color": "#D97706",
                        "weight": "bold",
                        "margin": "xs"
                    },
                    {
                        "type": "separator",
                        "margin": "md"
                    },
                    {
                        "type": "box",
                        "layout": "vertical",
                        "margin": "md",
                        "spacing": "xs",
                        "contents": [
                            {
                                "type": "text",
                                "text": "📌 กดปุ่ม 'ไปที่หน้าร้านค้า' ด้านล่างเพื่อสั่งซื้อตามปกติ",
                                "size": "xs",
                                "color": "#4B5563"
                            },
                            {
                                "type": "text",
                                "text": "📌 สั่งซื้อเสร็จ นำเลขคำสั่งซื้อ (Order ID) มาพิมพ์ส่งในนี้เพื่อสะสมแต้มได้ทันทีครับ!",
                                "size": "xs",
                                "color": "#4B5563"
                            }
                        ]
                    }
                ]
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "spacing": "sm",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "sm",
                        "color": "#059669",
                        "action": {
                            "type": "uri",
                            "label": f"🛍️ ไปที่ {store_name}",
                            "uri": tracking_url
                        }
                    }
                ]
            }
        }
    }

def build_order_claim_flex(claim_res: dict) -> dict:
    if claim_res.get("status") != "success":
        return {
            "type": "text",
            "text": f"⚠️ ขออภัยครับ: {claim_res.get('message', 'ไม่สามารถบันทึกเลขออเดอร์ได้')}"
        }

    points = claim_res.get("points_awarded", 0)
    store = claim_res.get("store_name", "ร้านค้าออนไลน์")
    order_id = claim_res.get("order_id", "")
    rule = claim_res.get("rule_applied", "")

    return {
        "type": "flex",
        "altText": f"✅ บันทึกเลขออเดอร์สำเร็จ รับ +{points} SmartPoints!",
        "contents": {
            "type": "bubble",
            "body": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "text",
                        "text": "🎉 บันทึกเลขออเดอร์สำเร็จ!",
                        "weight": "bold",
                        "size": "xl",
                        "color": "#059669"
                    },
                    {
                        "type": "text",
                        "text": f"ระบบได้รับเลขออเดอร์ {order_id} จาก {store} เรียบร้อยแล้ว",
                        "size": "sm",
                        "color": "#4B5563",
                        "wrap": True,
                        "margin": "xs"
                    },
                    {
                        "type": "separator",
                        "margin": "md"
                    },
                    {
                        "type": "box",
                        "layout": "vertical",
                        "margin": "md",
                        "backgroundColor": "#ECFDF5",
                        "cornerRadius": "8px",
                        "paddingAll": "12px",
                        "contents": [
                            {
                                "type": "text",
                                "text": "แต้มที่ได้รับ (สถานะ: รอดำเนินการ):",
                                "size": "xs",
                                "color": "#065F46"
                            },
                            {
                                "type": "text",
                                "text": f"+{points:,} SmartPoints",
                                "size": "xxl",
                                "weight": "bold",
                                "color": "#059669"
                            },
                            {
                                "type": "text",
                                "text": f"เกณฑ์: {rule}",
                                "size": "xxs",
                                "color": "#047857"
                            }
                        ]
                    },
                    {
                        "type": "text",
                        "text": "⏳ แต้มจะเปลี่ยนเป็นแต้มพร้อมใช้ เมื่อคำสั่งซื้อเสร็จสมบูรณ์และพ้นระยะคืนสินค้า (ประมาณ 15-30 วัน)",
                        "size": "xxs",
                        "color": "#6B7280",
                        "wrap": True,
                        "margin": "md"
                    }
                ]
            },
            "footer": {
                "type": "box",
                "layout": "horizontal",
                "spacing": "sm",
                "contents": [
                    {
                        "type": "button",
                        "style": "secondary",
                        "height": "sm",
                        "action": {
                            "type": "uri",
                            "label": "🎁 แลกของรางวัล",
                            "uri": "https://smartback.m2igen.com/#rewards"
                        }
                    },
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "sm",
                        "color": "#059669",
                        "action": {
                            "type": "uri",
                            "label": "👛 เช็คแต้ม",
                            "uri": "https://smartback.m2igen.com/"
                        }
                    }
                ]
            }
        }
    }

def build_coupon_voucher_flex(coupon_data: dict) -> dict:
    title = coupon_data.get("title", "คูปองส่วนลดพิเศษ")
    discount = coupon_data.get("discount_thb", 50.0)
    recipient = coupon_data.get("recipient_name", "คุณลูกค้าคนพิเศษ")
    secret_code = coupon_data.get("secret_code", "SMART-VOUCHER")
    serial_code = coupon_data.get("serial_code", "SB-VOUCHER")
    expires = coupon_data.get("expires_at", "30 วัน")

    return {
        "type": "flex",
        "altText": f"🎫 คุณได้รับคูปองส่วนลด ฿{discount:.0f} บาท (มอบแด่: {recipient})",
        "contents": {
            "type": "bubble",
            "body": {
                "type": "box",
                "layout": "vertical",
                "backgroundColor": "#1E1E2E",
                "paddingAll": "20px",
                "contents": [
                    {
                        "type": "box",
                        "layout": "horizontal",
                        "contents": [
                            {
                                "type": "text",
                                "text": "🎫 E-VOUCHER PASS",
                                "weight": "bold",
                                "size": "xxs",
                                "color": "#F59E0B"
                            },
                            {
                                "type": "text",
                                "text": serial_code,
                                "align": "end",
                                "size": "xxs",
                                "color": "#9CA3AF"
                            }
                        ]
                    },
                    {
                        "type": "text",
                        "text": f"฿{discount:.0f}",
                        "weight": "bold",
                        "size": "3xl",
                        "color": "#10B981",
                        "margin": "md"
                    },
                    {
                        "type": "text",
                        "text": title,
                        "weight": "bold",
                        "size": "sm",
                        "color": "#FFFFFF",
                        "margin": "xs"
                    },
                    {
                        "type": "separator",
                        "margin": "lg",
                        "color": "#374151"
                    },
                    {
                        "type": "box",
                        "layout": "vertical",
                        "margin": "lg",
                        "backgroundColor": "#2A2D3D",
                        "cornerRadius": "10px",
                        "paddingAll": "12px",
                        "contents": [
                            {
                                "type": "text",
                                "text": "👤 สิทธิพิเศษมอบแด่:",
                                "size": "xxs",
                                "color": "#9CA3AF"
                            },
                            {
                                "type": "text",
                                "text": recipient,
                                "weight": "bold",
                                "size": "md",
                                "color": "#FCD34D"
                            },
                            {
                                "type": "separator",
                                "margin": "sm",
                                "color": "#374151"
                            },
                            {
                                "type": "text",
                                "text": "🔑 รหัสคูปองส่วนลด:",
                                "size": "xxs",
                                "color": "#9CA3AF",
                                "margin": "sm"
                            },
                            {
                                "type": "text",
                                "text": secret_code,
                                "weight": "bold",
                                "size": "lg",
                                "color": "#38BDF8"
                            }
                        ]
                    },
                    {
                        "type": "text",
                        "text": f"📅 ใช้ได้ถึง: {expires}",
                        "size": "xxs",
                        "color": "#9CA3AF",
                        "margin": "md"
                    }
                ]
            },
            "footer": {
                "type": "box",
                "layout": "vertical",
                "contents": [
                    {
                        "type": "button",
                        "style": "primary",
                        "height": "sm",
                        "color": "#059669",
                        "action": {
                            "type": "uri",
                            "label": "🛍️ ไปที่หน้าช้อปปิ้งเพื่อใช้โค้ด",
                            "uri": "https://smartback.m2igen.com/"
                        }
                    }
                ]
            }
        }
    }

def handle_line_event(event: dict):
    event_type = event.get("type")
    reply_token = event.get("replyToken")
    source = event.get("source", {})
    user_id = source.get("userId", "unknown")

    if event_type == "follow":
        # Welcome message
        flex = build_welcome_flex()
        reply_line_messages(reply_token, [flex])
        return

    if event_type == "message":
        message = event.get("message", {})
        msg_type = message.get("type")
        if msg_type != "text":
            reply_line_messages(reply_token, [{
                "type": "text",
                "text": "สามารถส่งลิงก์สินค้า (Shopee/TikTok/Lazada) หรือพิมพ์เลขออเดอร์มาเพื่อรับแต้ม SmartPoints ได้เลยครับ!"
            }])
            return

        text = message.get("text", "").strip()

        # 1. Check if input is a shopping URL
        url_match = re.search(r'(https?://[^\s]+)', text)
        if url_match:
            raw_url = url_match.group(1)
            # Check if shopping domain
            is_shop = any(domain in raw_url.lower() for domain in [
                'shopee', 'lazada', 'tiktok', 'makro', 'lotuss', 'lotus', 'agoda', 'trip.com', '7eleven'
            ])
            if is_shop:
                res = convert_shopping_link(user_code=f"line_{user_id[-6:]}", original_url=raw_url)
                flex = build_converted_link_flex(res)
                reply_line_messages(reply_token, [flex])
                return

        # 2. Check if input is an Order ID or Order Claim
        # Check patterns: 24xxxxxx, 19 digits, or text starting with order/เลขออเดอร์/เคลม
        is_order_claim = False
        potential_order_id = text

        if re.search(r'\b(24[0-9]{2}[0-9A-Z]{6,})\b', text, re.IGNORECASE):
            is_order_claim = True
            potential_order_id = re.search(r'\b(24[0-9]{2}[0-9A-Z]{6,})\b', text, re.IGNORECASE).group(1)
        elif re.search(r'\b(57[0-9]{17,19})\b', text):
            is_order_claim = True
            potential_order_id = re.search(r'\b(57[0-9]{17,19})\b', text).group(1)
        elif any(k in text.lower() for k in ['order', 'ออเดอร์', 'เลขออเดอร์', 'เคลม', 'claim']):
            is_order_claim = True
            # Extract alphanumeric id
            parts = re.findall(r'[A-Za-z0-9_-]{8,}', text)
            if parts:
                potential_order_id = parts[0]

        if is_order_claim and len(potential_order_id) >= 6:
            claim_res = claim_order_id(
                user_code=f"line_{user_id[-6:]}",
                order_id=potential_order_id,
                channel="line",
                channel_user_id=user_id
            )
            flex = build_order_claim_flex(claim_res)
            reply_line_messages(reply_token, [flex])
            return

        # 3. Check keywords: แต้ม, wallet, เช็คแต้ม
        if any(w in text.lower() for w in ['แต้ม', 'point', 'points', 'wallet', 'กระเป๋า', 'เงิน']):
            reply_line_messages(reply_token, [{
                "type": "text",
                "text": "👛 สามารถตรวจสอบยอดแต้ม SmartPoints และประวัติการรับเงินคืนได้ที่ SmartBack Web App:\n👉 https://smartback.m2igen.com/"
            }])
            return

        # 4. Check keywords: แลกของ, รางวัล, wishlist, สั่งของ
        if any(w in text.lower() for w in ['แลกของ', 'ของรางวัล', 'รางวัล', 'reward', 'wishlist', 'สั่งของ']):
            reply_line_messages(reply_token, [{
                "type": "flex",
                "altText": "🎁 สั่งของรางวัลตามใจคุณด้วย SmartPoints!",
                "contents": {
                    "type": "bubble",
                    "hero": {
                        "type": "image",
                        "url": "https://images.unsplash.com/photo-1549465220-1a8b9238cd48?w=800",
                        "size": "full",
                        "aspectRatio": "20:13",
                        "aspectMode": "cover"
                    },
                    "body": {
                        "type": "box",
                        "layout": "vertical",
                        "contents": [
                            {
                                "type": "text",
                                "text": "🎁 สั่งของรางวัลตามใจคุณ!",
                                "weight": "bold",
                                "size": "xl",
                                "color": "#059669"
                            },
                            {
                                "type": "text",
                                "text": "อยากได้อะไรใน Shopee / TikTok แค่นำลิงก์มาแลกด้วยแต้ม SmartPoints ทีมงานจะสั่งซื้อและจัดส่งให้ถึงบ้านฟรี!",
                                "size": "xs",
                                "color": "#4B5563",
                                "wrap": True,
                                "margin": "sm"
                            },
                            {
                                "type": "separator",
                                "margin": "md"
                            },
                            {
                                "type": "text",
                                "text": "💡 อัตราแลก: 10 แต้ม = 1 บาท\n(เช่น เคสมือถือ 150 บ. ใช้ 1,500 แต้ม)",
                                "size": "xs",
                                "color": "#D97706",
                                "weight": "bold",
                                "wrap": True,
                                "margin": "md"
                            }
                        ]
                    },
                    "footer": {
                        "type": "box",
                        "layout": "vertical",
                        "spacing": "sm",
                        "contents": [
                            {
                                "type": "button",
                                "style": "primary",
                                "height": "sm",
                                "color": "#059669",
                                "action": {
                                    "type": "uri",
                                    "label": "🎁 ไปที่หน้าสั่งของตามใจคุณ",
                                    "uri": "https://smartback.m2igen.com/#wishlist"
                                }
                            }
                        ]
                    }
                }
            }])
            return

        # 5. Check keywords: คูปอง, voucher, ส่วนลด
        if any(w in text.lower() for w in ['คูปอง', 'coupon', 'voucher', 'ส่วนลด']):
            reply_line_messages(reply_token, [{
                "type": "flex",
                "altText": "🎫 แลกคูปองส่วนลด E-Voucher ระบุชื่อผู้รับ!",
                "contents": {
                    "type": "bubble",
                    "hero": {
                        "type": "image",
                        "url": "https://images.unsplash.com/photo-1556742049-0a67c5574f73?w=800",
                        "size": "full",
                        "aspectRatio": "20:13",
                        "aspectMode": "cover"
                    },
                    "body": {
                        "type": "box",
                        "layout": "vertical",
                        "contents": [
                            {
                                "type": "text",
                                "text": "🎫 E-Coupon ส่วนลดเงินสด!",
                                "weight": "bold",
                                "size": "xl",
                                "color": "#059669"
                            },
                            {
                                "type": "text",
                                "text": "ใช้แต้มสะสมแลกคูปองส่วนลด Shopee, Lotus's, Bakehouse ระบุชื่อผู้รับเป็นของขวัญให้เพื่อนได้ทันที!",
                                "size": "xs",
                                "color": "#4B5563",
                                "wrap": True,
                                "margin": "sm"
                            },
                            {
                                "type": "separator",
                                "margin": "md"
                            },
                            {
                                "type": "text",
                                "text": "🏷️ Shopee ลด 30 บ. (300 แต้ม)\n🏷️ Shopee ลด 50 บ. (500 แต้ม)\n🏷️ Lotus's 100 บ. (1,000 แต้ม)",
                                "size": "xs",
                                "color": "#D97706",
                                "weight": "bold",
                                "wrap": True,
                                "margin": "md"
                            }
                        ]
                    },
                    "footer": {
                        "type": "box",
                        "layout": "vertical",
                        "spacing": "sm",
                        "contents": [
                            {
                                "type": "button",
                                "style": "primary",
                                "height": "sm",
                                "color": "#059669",
                                "action": {
                                    "type": "uri",
                                    "label": "🎫 ไปเลือกแลก E-Coupon",
                                    "uri": "https://smartback.m2igen.com/#coupons"
                                }
                            }
                        ]
                    }
                }
            }])
            return

        # 6. Default fallback guidance
        reply_line_messages(reply_token, [{
            "type": "text",
            "text": "ยินดีให้บริการครับ! 😊\n\n📌 วิธีใช้งาน:\n1. แปะลิงก์สินค้า Shopee / TikTok / Lazada เพื่อรับลิงก์ช้อปพร้อมเงินคืน\n2. ส่งเลขคำสั่งซื้อ (Order ID) มาเพื่อรับแต้ม SmartPoints\n\nหรือเข้าใช้งานได้ที่ https://smartback.m2igen.com/"
        }])
