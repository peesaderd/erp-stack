"""
SmartBack Cashback & Loyalty Module for calm-noether ERP
"""
from .router import router
from .link_engine import convert_shopping_link, STORE_CATALOG
from .claim_engine import claim_order_id, detect_store_from_order_id
from .rewards_engine import get_active_rewards, redeem_reward, play_lucky_spin, redeem_custom_wishlist, get_user_wishlist_redemptions
from .coupon_engine import list_e_coupons, issue_e_coupon, get_user_issued_coupons, verify_and_use_coupon
from .database import get_db, init_db
from .line_handler import handle_line_event, verify_signature

__all__ = [
    "router",
    "convert_shopping_link",
    "STORE_CATALOG",
    "claim_order_id",
    "detect_store_from_order_id",
    "get_active_rewards",
    "redeem_reward",
    "play_lucky_spin",
    "redeem_custom_wishlist",
    "get_user_wishlist_redemptions",
    "list_e_coupons",
    "issue_e_coupon",
    "get_user_issued_coupons",
    "verify_and_use_coupon",
    "get_db",
    "init_db",
    "handle_line_event",
    "verify_signature"
]
