#!/usr/bin/env python3
"""og-image.png (1200×630) 생성 — 실행: python3 tools/make_og.py"""
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
BG = "#f4f3ee"
INK = "#14201f"
BRAND = "#0e4b52"
GOLD = "#f0c46a"
ACCENT = "#a9741f"
GRAY = "#46565a"
LINE = "#e2e4de"
CARD = "#ffffff"
FONT = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"


def f(size):
    return ImageFont.truetype(FONT, size)


img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

# 배경 장식
d.ellipse((860, -300, 1560, 400), fill="#ecede3")
d.ellipse((-300, 480, 250, 1030), fill="#e4efef")

# 브랜드
d.rounded_rectangle((80, 52, 124, 96), radius=12, fill=BRAND)
d.line((92, 62, 112, 62), fill=GOLD, width=4)
d.arc((92, 62, 112, 84), 0, 180, fill=GOLD, width=4)
d.line((102, 84, 102, 89), fill=GOLD, width=4)
d.line((96, 90, 108, 90), fill=GOLD, width=4)
d.text((138, 74), "연말정산 환급 계산기", font=f(29), fill=INK, anchor="lm")

# 아이브로우 칩
label = "2026년 귀속 · 12월 31일 마감"
lw = d.textlength(label, font=f(22))
d.rounded_rectangle((80, 128, 80 + lw + 40, 174), radius=23, fill="#fbf0dc")
d.text((100, 151), label, font=f(22), fill=ACCENT, anchor="lm")

# 헤드라인
d.text((80, 228), "카드 황금비율로", font=f(66), fill=INK, anchor="lm")
d.text((80, 304), "연말정산 환급 늘리기", font=f(62), fill=BRAND, anchor="lm")
d.rectangle((84, 340, 640, 348), fill="#f2d79f")

# 서브 카피
d.text((80, 392), "총급여 25% 문턱 · 신용 vs 체크카드 배분 계산", font=f(25), fill=GRAY, anchor="lm")
d.text((80, 434), "월세 17% · 연금저축·IRP 900만 · 고향사랑기부 44%", font=f(25), fill=GRAY, anchor="lm")

# 오른쪽 카드
cx0, cy0, cx1, cy1 = 726, 150, 1122, 492
d.rounded_rectangle((cx0, cy0, cx1, cy1), radius=26, fill=CARD, outline=LINE, width=2)
d.rectangle((cx0, cy0, cx0 + 7, cy1), fill=BRAND)
d.text((cx0 + 34, cy0 + 38), "2026 카드 소득공제 한도", font=f(21), fill=ACCENT, anchor="lm")
d.line((cx0 + 34, cy0 + 62, cx1 - 30, cy0 + 62), fill=LINE, width=2)
rows = [("총급여 7천만 이하", "300만원"), ("자녀 1명", "350만원"), ("자녀 2명 이상", "400만원")]
yy = cy0 + 94
for k, v in rows:
    d.text((cx0 + 34, yy), k, font=f(21), fill=GRAY, anchor="lm")
    d.text((cx1 - 32, yy), v, font=f(24), fill=INK, anchor="rm")
    yy += 42
d.line((cx0 + 34, yy - 8, cx1 - 30, yy - 8), fill=LINE, width=2)
d.text((cx0 + 32, yy + 34), "신용 15%", font=f(20), fill=GRAY, anchor="lm")
d.text((cx0 + 140, yy + 34), "체크 30%", font=f(20), fill=GRAY, anchor="lm")
d.text((cx0 + 244, yy + 34), "전통·교통 40%", font=f(20), fill=GRAY, anchor="lm")
d.rounded_rectangle((cx0 + 30, yy + 62, cx1 - 30, yy + 108), radius=14, fill="#e3f1f1")
d.text(((cx0 + cx1) // 2, yy + 85), "7천만원 초과 시 250 / 275 / 300만원", font=f(19), fill=BRAND, anchor="mm")

# 하단
d.text((80, 532), "조세특례제한법 제126조의2 · 제95조의2 · 제58조 · 소득세법 제59조의3", font=f(19), fill="#7f8f93", anchor="lm")
d.text((80, 572), "tax.1yeol.com", font=f(22), fill=BRAND, anchor="lm")

img.save("og-image.png", optimize=True)
print("saved og-image.png", img.size)
