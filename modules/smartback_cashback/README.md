# SmartBack Cashback & Loyalty Module (ERP Integration)

โมดูลบริหารจัดการระบบเงินคืนสะสมแต้ม (Cashback & SmartPoints Loyalty) สำหรับแพลตฟอร์ม calm-noether ERP

---

## 🎯 ฟังก์ชันการทำงานหลัก

1. **Universal Affiliate Deep-Link Converter**:
   - รองรับ **Shopee Direct** (`an_15354040101`, `s.shopee.co.th`)
   - รองรับ **TikTok Shop Creator** (`peesaderd`, `vt.tiktok.com`)
   - รองรับ **Makro PRO** (`pspn-peesaderd-180617`, Priceza ID: `677914219`)
   - รองรับ **Lotus's Online** (`pspn-peesaderd-180617`, Priceza ID: `555812559`)
   - รองรับ **Lazada**, **7-Eleven**, **Agoda**, และ **Trip.com**
   - แทรก `sub_id` ติดตามตัวลูกค้าทุกออเดอร์อัตโนมัติ

2. **LINE Bot & Web Order ID Claim Engine**:
   - ลูกค้าก๊อปปี้เลขออเดอร์จาก Shopee/TikTok/Makro มาแปะใน LINE หรือหน้าเว็บ
   - บอทดักจับ Regex ตรวจสอบร้านค้าและบันทึกแจกแต้มสถานะ `pending` ทันที
   - แอดมินตรวจสอบยอดในแดชบอร์ด Shopee/TikTok แล้วกดยืนยันแต้มได้รอบเดียว

3. **SmartPoints Loyalty & Gamification Engine**:
   - แคตตาล็อกของรางวัลพรีเมียม (แก้วน้ำ Tyeso, หม้อ Moka Pot, ร่มกันแดด, คูปองร้าน Bakehouse)
   - วงล้อเสี่ยงโชค (Lucky Spin Wheel - ครั้งละ 10 แต้ม) สำหรับเผาเศษแต้ม
   - นโยบายตัดแต้มหมดอายุเมื่อไม่มีการเคลื่อนไหว 365 วัน (Inactivity Forfeiture Policy)

4. **S2S Postback & Reconciliation**:
   - Webhook รองรับสัญญาณ Server-to-Server จาก Priceza / AccessTrade
   - หน้ากระทบยอดคำสั่งซื้อจากไฟล์ CSV/Excel

---

## 🔌 API Endpoints

- `POST /link/convert`: แปลง URL สินค้าเป็น Affiliate Tracking Link
- `GET /wallet/{user_code}`: ดึงยอดเงิน/แต้มสะสม และประวัติธุรกรรม
- `POST /order/claim`: แจ้งเคลมเลขออเดอร์เพื่อรับแต้ม
- `GET /rewards`: ดูรายการของรางวัลที่เปิดให้แลก
- `POST /rewards/redeem`: แลกของรางวัลโดยใช้แต้ม SmartPoints
- `POST /rewards/lucky-spin`: เล่นวงล้อสุ่มของรางวัล
- `POST /withdraw`: ขอถอนเงินสดเข้าบัญชีพร้อมเพย์
- `GET /health`: ตรวจสอบสถานะการทำงานของโมดูล
