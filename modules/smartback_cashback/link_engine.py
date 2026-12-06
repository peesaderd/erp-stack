import time
import uuid
import urllib.parse
from typing import Dict, Any, Optional

STORE_CATALOG = {
    "lotus": {
        "name": "Lotus's Online",
        "domain": "lotuss.com",
        "rate": "คืนสูงสุด 5.5%",
        "commission_rate": 0.055,
        "cashback_share": 0.70,
        "icon": "🛒",
        "network": "lotus_priceza",
        "priceza_id": "555812559",
        "ref": "aff-180617-609426",
        "publisher": "pspn-peesaderd-180617"
    },
    "makro": {
        "name": "Makro PRO",
        "domain": "makro.pro",
        "rate": "คืน 4.0% (ยกลัง)",
        "commission_rate": 0.040,
        "cashback_share": 0.75,
        "icon": "📦",
        "network": "makro_priceza",
        "priceza_id": "677914219",
        "ref": "aff-180617-609366",
        "publisher": "pspn-peesaderd-180617"
    },
    "shopee": {
        "name": "Shopee Thailand",
        "domain": "shopee.co.th",
        "rate": "คืน 5.0%",
        "commission_rate": 0.050,
        "cashback_share": 0.70,
        "icon": "🧡",
        "network": "shopee_direct",
        "publisher": "an_15354040101",
        "offer_id": "0041fn002a0a"
    },
    "tiktok": {
        "name": "TikTok Shop",
        "domain": "tiktok.com",
        "rate": "คืนสูงสุด 10.0%",
        "commission_rate": 0.100,
        "cashback_share": 0.70,
        "icon": "🎵",
        "network": "tiktok_creator",
        "publisher": "peesaderd"
    },
    "lazada": {
        "name": "Lazada Thailand",
        "domain": "lazada.co.th",
        "rate": "คืน 6.0%",
        "commission_rate": 0.060,
        "cashback_share": 0.70,
        "icon": "💙",
        "network": "lazada"
    },
    "7eleven": {
        "name": "7-Eleven (ALL ONLINE)",
        "domain": "7eleven.co.th",
        "rate": "คืน 5.0%",
        "commission_rate": 0.050,
        "cashback_share": 0.70,
        "icon": "🏪",
        "network": "accesstrade"
    },
    "agoda": {
        "name": "Agoda",
        "domain": "agoda.com",
        "rate": "คืนสูงสุด 8.5%",
        "commission_rate": 0.085,
        "cashback_share": 0.70,
        "icon": "🏨",
        "network": "involve_asia"
    },
    "trip": {
        "name": "Trip.com",
        "domain": "trip.com",
        "rate": "คืนสูงสุด 7.0%",
        "commission_rate": 0.070,
        "cashback_share": 0.70,
        "icon": "✈️",
        "network": "involve_asia"
    },
    "klook": {
        "name": "Klook Travel",
        "domain": "klook.com",
        "rate": "คืนสูงสุด 5.0%",
        "commission_rate": 0.050,
        "cashback_share": 0.70,
        "icon": "🎡",
        "network": "klook_partner"
    },
    "bigc": {
        "name": "Big C Online",
        "domain": "bigc.co.th",
        "rate": "คืน 4.0%",
        "commission_rate": 0.040,
        "cashback_share": 0.70,
        "icon": "🔴",
        "network": "accesstrade"
    },
    "homepro": {
        "name": "HomePro Online",
        "domain": "homepro.co.th",
        "rate": "คืนสูงสุด 4.5%",
        "commission_rate": 0.045,
        "cashback_share": 0.70,
        "icon": "🏠",
        "network": "accesstrade"
    },
    "central": {
        "name": "Central Online",
        "domain": "central.co.th",
        "rate": "คืนสูงสุด 6.0%",
        "commission_rate": 0.060,
        "cashback_share": 0.70,
        "icon": "🏬",
        "network": "involve_asia"
    },
    "konvy": {
        "name": "Konvy Beauty",
        "domain": "konvy.com",
        "rate": "คืนสูงสุด 7.0%",
        "commission_rate": 0.070,
        "cashback_share": 0.70,
        "icon": "💄",
        "network": "accesstrade"
    },
    "watsons": {
        "name": "Watsons Online",
        "domain": "watsons.co.th",
        "rate": "คืนสูงสุด 5.0%",
        "commission_rate": 0.050,
        "cashback_share": 0.70,
        "icon": "🧴",
        "network": "accesstrade"
    },
    "ktc": {
        "name": "KTC บัตรเครดิต & สินเชื่อ",
        "domain": "ktc.co.th",
        "rate": "รับโบนัส 15,000 แต้ม",
        "commission_rate": 0.150,
        "cashback_share": 0.80,
        "icon": "💳",
        "network": "accesstrade"
    },
    "roojai": {
        "name": "Roojai รู้ใจประกันภัย",
        "domain": "roojai.com",
        "rate": "รับโบนัส 10,000 แต้ม",
        "commission_rate": 0.120,
        "cashback_share": 0.80,
        "icon": "🚗",
        "network": "accesstrade"
    }
}

def convert_shopping_link(user_code: str, raw_url: str) -> Dict[str, Any]:
    """
    Intelligently converts standard e-commerce links into affiliate tracking links with user sub_id.
    """
    raw_url = raw_url.strip()
    if not raw_url.startswith("http"):
        raw_url = "https://" + raw_url

    matched_key = None
    if any(k in raw_url for k in ["atth.me", "s.shopee.co.th", "shope.ee", "shopee.co.th", "0041fn002a0a"]):
        matched_key = "shopee"
    elif any(k in raw_url for k in ["tiktok.com", "vt.tiktok.com"]):
        matched_key = "tiktok"
    elif any(k in raw_url for k in ["lazada.co.th", "s.lazada.co.th", "lazada"]):
        matched_key = "lazada"
    elif any(k in raw_url for k in ["7eleven", "allonline"]):
        matched_key = "7eleven"
    elif "lotus" in raw_url:
        matched_key = "lotus"
    elif "makro" in raw_url:
        matched_key = "makro"
    elif "agoda" in raw_url:
        matched_key = "agoda"
    elif "trip.com" in raw_url:
        matched_key = "trip"
    else:
        for k, info in STORE_CATALOG.items():
            if info["domain"] in raw_url:
                matched_key = k
                break

    if not matched_key:
        matched_key = "shopee"

    store = STORE_CATALOG[matched_key]
    click_id = f"sb_{user_code}_{int(time.time())}_{uuid.uuid4().hex[:6]}"
    encoded_dest = urllib.parse.quote(raw_url, safe='')
    sep = "&" if "?" in raw_url else "?"

    # 1. AccessTrade Short links
    if "atth.me" in raw_url:
        affiliate_network = "accesstrade"
        tracking_url = f"{raw_url}{sep}sub_id={click_id}"

    # 2. Shopee Direct Short links
    elif "s.shopee.co.th" in raw_url:
        affiliate_network = "shopee_direct"
        tracking_url = f"{raw_url}{sep}utm_term={click_id}"

    # 3. TikTok Shop Creator links
    elif "vt.tiktok.com" in raw_url or "tiktok.com" in raw_url:
        affiliate_network = "tiktok_creator"
        tracking_url = f"{raw_url}{sep}sub_id={click_id}"

    # 4. Lazada links
    elif "s.lazada.co.th" in raw_url or "lazada.co.th" in raw_url:
        affiliate_network = "lazada"
        tracking_url = f"{raw_url}{sep}sub_id={click_id}"

    # 5. Lotus's Short link
    elif "lotuss.link" in raw_url:
        affiliate_network = "lotus_priceza"
        tracking_url = f"{raw_url}{sep}sub_id1={click_id}"

    # 6. Makro PRO Short link
    elif "makropro.link" in raw_url:
        affiliate_network = "makro_priceza"
        tracking_url = f"{raw_url}{sep}sub_id1={click_id}"

    # 7. Lotus's Direct Product URL -> Route via Priceza Gateway
    elif matched_key == "lotus":
        affiliate_network = "lotus_priceza"
        tracking_url = (
            f"https://aff.priceza.com/r/redirect?id=555812559&delay=true"
            f"&ref=aff-180617-609426&utm_source=pspn-peesaderd-180617"
            f"&utm_medium=smartback&utm_campaign=cashback"
            f"&sub_id1={click_id}&u={encoded_dest}"
        )

    # 8. Makro PRO Direct Product URL -> Route via Priceza Gateway
    elif matched_key == "makro":
        affiliate_network = "makro_priceza"
        tracking_url = (
            f"https://aff.priceza.com/r/redirect?id=677914219&delay=true"
            f"&ref=aff-180617-609366&utm_source=pspn-peesaderd-180617"
            f"&utm_medium=smartback&utm_campaign=cashback"
            f"&sub_id1={click_id}&u={encoded_dest}"
        )

    # 9. 7-Eleven
    elif matched_key == "7eleven":
        affiliate_network = "accesstrade"
        tracking_url = f"{raw_url}{sep}utm_source=smartback&aff_sub={click_id}"

    # 10. Default Shopee or other
    else:
        affiliate_network = store.get("network", "involve_asia")
        tracking_url = f"{raw_url}{sep}utm_source=smartback&aff_sub={click_id}"

    return {
        "status": "success",
        "store_key": matched_key,
        "store_name": store["name"],
        "cashback_rate": store["rate"],
        "icon": store["icon"],
        "click_id": click_id,
        "network": affiliate_network,
        "original_url": raw_url,
        "tracking_url": tracking_url,
        "instructions": "เปิดลิงก์นี้แล้วสั่งซื้อสินค้าภายใน 24 ชม. ระบบจะบันทึกเงินคืนเข้าวอลเล็ตโดยอัตโนมัติ"
    }
