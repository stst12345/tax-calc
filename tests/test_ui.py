#!/usr/bin/env python3
"""실제 브라우저(Chromium) 검증 + 스크린샷.

실행: LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py
"""
import functools
import http.server
import json
import pathlib
import re
import socketserver
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
SHOTS = ROOT / "screenshots"
ATTACH_DIR = ROOT.parent.parent / "attachments" / "2026-12-16"
PORT = 0
fails = []


def check(name, got, want):
    ok = got == want
    print(("  PASS " if ok else "  FAIL ") + f"{name}: {got}" + ("" if ok else f" (기대 {want})"))
    if not ok:
        fails.append(name)


def check_true(name, cond, detail=""):
    print(("  PASS " if cond else "  FAIL ") + name + ("" if cond else f" ({detail})"))
    if not cond:
        fails.append(name)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    SHOTS.mkdir(parents=True, exist_ok=True)
    httpd = serve()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    raw_html = (ROOT / "index.html").read_text(encoding="utf-8")

    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        ctx = b.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("console", lambda m: errors.append(m.text)
              if m.type == "error" and "googlesyndication" not in m.text and "pagead" not in m.text else None)
        pg.goto(url, wait_until="load")
        pg.wait_for_timeout(700)

        print("\n[UI] 01 카드 황금비율 — 초기값 (총급여 5천만·자녀 0·신용 1천만·체크 3백만·현금 1백만·대중교통 60만·추가 1백만)")
        check("예상 카드 소득공제", pg.inner_text("#c-total"), "690,000원")
        check("최종 소득공제", pg.inner_text("#c-final"), "690,000원")
        check("한도 전 공제액", pg.inner_text("#c-d-raw"), "690,000원")
        check("총급여 25% 문턱", pg.inner_text("#c-threshold"), "12,500,000원")
        check("사용액 합계", pg.inner_text("#c-sum"), "14,600,000원")
        check("문턱 도달 여부", pg.inner_text("#c-threshold-state"), "도달 (문턱 초과 +2,100,000원)")
        check("기본 한도", pg.inner_text("#c-d-baselimit"), "3,000,000원 (자녀 없음)")
        check("추가 한도", pg.inner_text("#c-d-extra"), "0원 / 가능 240,000원")
        check("최대 한도", pg.inner_text("#c-cap"), "3,240,000원")
        check("한도 사용률", pg.inner_text("#c-used-pct"), "21.3%")
        check("문턱 진행 문구", pg.inner_text("#c-bar-label"), "문턱 12,500,000원 돌파 · 사용액이 문턱의 116.8%입니다")
        check("배지", pg.inner_text("#c-badge"), "공제 진행 중")
        check("공제율별 내역 행 수", pg.eval_on_selector_all("#c-breakdown tr", "els => els.length"), 6)
        pg.click(".calc-detail summary")
        pg.wait_for_timeout(150)
        check("신용카드 공제액", pg.inner_text("#c-breakdown tr:nth-child(1) td:nth-child(4)"), "1,500,000원")
        check("체크·현금 공제액", pg.inner_text("#c-breakdown tr:nth-child(2) td:nth-child(4)"), "1,200,000원")
        check("대중교통 40% 공제액", pg.inner_text("#c-breakdown tr:nth-child(5) td:nth-child(4)"), "240,000원")
        check("문턱 차감 행", pg.inner_text("#c-breakdown tr:nth-child(6) td:nth-child(4)"), "−2,250,000원")
        advice = pg.inner_text("#c-advice-list")
        check_true("조언: 추가 100만 배분", "체크카드 1,000,000원" in advice and "990,000원" in advice, advice)
        check_true("조언: 300,000원 증가", "+300,000원" in advice, advice)
        check_true("조언: 한도까지 필요한 금액", "8,500,000원" in advice, advice)

        print("\n[UI] 01 문턱 미달 → 0원, 배지 변경")
        pg.fill("#c-credit", "0")
        pg.fill("#c-debit", "0")
        pg.fill("#c-cash", "0")
        pg.fill("#c-transit", "0")
        pg.wait_for_timeout(250)
        check("사용 0 → 공제 0원", pg.inner_text("#c-total"), "0원")
        check("배지", pg.inner_text("#c-badge"), "문턱 미달")
        check("문턱 미달 문구", pg.inner_text("#c-threshold-state"), "미달 (12,500,000원 부족)")
        check("문턱 진행률 0%", pg.inner_text("#c-bar-label"), "문턱 12,500,000원 중 0% 채움 · 12,500,000원 남음")
        check_true("조언: 문턱 1,250만", "12,500,000원" in pg.inner_text("#c-advice-list"), pg.inner_text("#c-advice-list"))

        print("\n[UI] 01 총급여 변경 → 한도·문턱 재계산 + 02 총급여 동기화")
        pg.fill("#c-salary", "80000000")
        pg.wait_for_timeout(250)
        check("02 총급여 동기화", pg.input_value("#r-salary"), "80,000,000")
        check("문턱 2,000만", pg.inner_text("#c-threshold"), "20,000,000원")
        check("기본 한도 250만 (7천만 초과)", pg.inner_text("#c-d-baselimit"), "2,500,000원 (자녀 없음)")

        print("\n[UI] 01 자녀 2명 → 한도 400만")
        pg.click('input[name="c-child"][value="2"]')
        pg.fill("#c-credit", "50000000")
        pg.fill("#c-extra", "0")
        pg.wait_for_timeout(250)
        check("자녀 2명 기본 한도 (8천만 초과 → 300만)", pg.inner_text("#c-d-baselimit"), "3,000,000원 (자녀 2명 이상)")
        # 총급여 8천만(>7천만): 자녀 2명 한도 300만. 문턱 2,000만. 신용 5,000만 → 750만 − 300만 = 450만 → 한도 300만
        check("총급여 8천만·자녀 2명 → 한도 300만", pg.inner_text("#c-total"), "3,000,000원")

        print("\n[UI] 01 총급여 5천만·자녀 없음으로 원복 후 02 초기값")
        pg.fill("#c-salary", "50000000")
        pg.click('input[name="c-child"][value="0"]')
        pg.fill("#c-credit", "10000000")
        pg.fill("#c-debit", "3000000")
        pg.fill("#c-cash", "1000000")
        pg.fill("#c-transit", "600000")
        pg.fill("#c-extra", "1000000")
        pg.wait_for_timeout(250)
        check("원복 공제액", pg.inner_text("#c-total"), "690,000원")

        print("\n[UI] 02 세액공제 환급 — 초기값 (월세 60만×12, 연금 400만, 고향 10만)")
        check("합계", pg.inner_text("#r-total"), "2,106,400원")
        check("소득세 합계", pg.inner_text("#r-tax-total"), "1,914,909원")
        check("지방소득세 합계", pg.inner_text("#r-local-total"), "191,491원")
        check("월세 공제율", pg.inner_text("#r-rent-rate"), "17%")
        check("월세 합계", pg.inner_text("#r-rent-total"), "1,346,400원")
        check("연금 공제율", pg.inner_text("#r-pen-rate"), "15%")
        check("연금 합계", pg.inner_text("#r-pen-total"), "660,000원")
        check("고향사랑기부 라벨", pg.inner_text("#r-hom-rate"), "전액 공제")
        check("고향사랑기부 합계", pg.inner_text("#r-hom-total"), "100,000원")
        check_true("월세 상세", "7,200,000원" in pg.inner_text("#r-rent-detail") and "1,224,000원" in pg.inner_text("#r-rent-detail"),
                   pg.inner_text("#r-rent-detail"))
        check_true("연금 상세: 한도까지 500만", "5,000,000원" in pg.inner_text("#r-pen-detail"), pg.inner_text("#r-pen-detail"))
        check_true("고향사랑기부 상세: 답례품", "30,000원" in pg.inner_text("#r-hom-detail"), pg.inner_text("#r-hom-detail"))
        check_true("조언: 연금 500만 더 넣으면 825,000원", "825,000원" in pg.inner_text("#r-advice"), pg.inner_text("#r-advice"))

        print("\n[UI] 02 총급여 6,000만 → 구간 변경(17%→15%, 15%→12%)")
        pg.fill("#r-salary", "60000000")
        pg.wait_for_timeout(250)
        check("01 총급여 동기화", pg.input_value("#c-salary"), "60,000,000")
        check("월세 15%", pg.inner_text("#r-rent-rate"), "15%")
        check("월세 합계 1,188,000원", pg.inner_text("#r-rent-total"), "1,188,000원")
        check("연금 12%", pg.inner_text("#r-pen-rate"), "12%")
        check("연금 합계 528,000원", pg.inner_text("#r-pen-total"), "528,000원")
        check("합계 1,816,000원", pg.inner_text("#r-total"), "1,816,000원")
        # 총급여 6천만이면 01 문턱 1,500만 > 사용 1,460만 → 0원
        check("01 문턱 미달로 변경", pg.inner_text("#c-total"), "0원")

        print("\n[UI] 02 월세 요건 해제 · 고향사랑 20만원 · 특별재난지역")
        pg.fill("#r-salary", "50000000")
        pg.uncheck("#r-rent-ok")
        pg.fill("#r-hometown", "200000")
        pg.wait_for_timeout(250)
        check("월세 요건 해제 → 0원", pg.inner_text("#r-rent-total"), "0원")
        check("월세 공제율 라벨", pg.inner_text("#r-rent-rate"), "대상 아님")
        check("고향사랑 20만원 → 144,000원", pg.inner_text("#r-hom-total"), "144,000원")
        check("고향사랑 라벨", pg.inner_text("#r-hom-rate"), "최대 44%")
        check("합계 (연금 660,000 + 고향 144,000)", pg.inner_text("#r-total"), "804,000원")
        pg.select_option("#r-disaster", "1")
        pg.fill("#r-hometown", "1000000")
        pg.wait_for_timeout(250)
        check("특별재난지역 100만원 → 408,000원", pg.inner_text("#r-hom-total"), "408,000원")
        check("특별재난지역 라벨", pg.inner_text("#r-hom-rate"), "33% 구간")
        pg.check("#r-rent-ok")
        pg.select_option("#r-disaster", "0")
        pg.fill("#r-hometown", "100000")
        pg.wait_for_timeout(250)

        print("\n[UI] 문서·SEO·광고 슬롯 구조")
        check("JSON-LD SoftwareApplication",
              pg.eval_on_selector('script[type="application/ld+json"]',
                                  "el => JSON.parse(el.textContent)['@graph'].some(x => x['@type'] === 'SoftwareApplication')"), True)
        check("JSON-LD FAQPage",
              pg.eval_on_selector('script[type="application/ld+json"]',
                                  "el => JSON.parse(el.textContent)['@graph'].some(x => x['@type'] === 'FAQPage')"), True)
        check("광고 자리 3개", pg.eval_on_selector_all("[data-ad-position]", "els => els.length"), 3)
        positions = pg.eval_on_selector_all("[data-ad-position]", "els => els.map(e => e.getAttribute('data-ad-position'))")
        check("광고 위치 구분", positions, ["top-display", "mid-inarticle", "bottom-multiplex"])
        for slot in ("0000000001", "0000000002", "0000000003"):
            check_true(f"placeholder 슬롯 {slot}", f'data-ad-slot="{slot}"' in raw_html)
        check_true("인아티클 속성", 'data-ad-layout="in-article"' in raw_html and 'data-ad-format="fluid"' in raw_html)
        check_true("멀티플렉스 속성", 'data-ad-format="autorelaxed"' in raw_html)
        check_true("게시자 ID", raw_html.count("ca-pub-3132562341790872") >= 4)
        check_true("SoftwareApplication 이름", "연말정산 환급·카드 황금비율 계산기" in raw_html)
        check("첫 화면에 계산기 본체 배치",
              pg.eval_on_selector("#card .form-card", "el => el.getBoundingClientRect().top < 900"), True)
        check("문의·안내 문구", "저장·전송되지 않습니다" in pg.text_content("#faq"), True)
        check("콘솔·페이지 오류 없음", errors, [])

        print("\n[UI] 개인정보처리방침 페이지")
        pg2 = ctx.new_page()
        err2 = []
        pg2.on("pageerror", lambda e: err2.append(str(e)))
        pg2.goto(url + "privacy.html", wait_until="load")
        pg2.wait_for_timeout(300)
        check("privacy 제목", pg2.title(), "개인정보처리방침 | 연말정산 환급·카드 황금비율 계산기")
        check("시행일", pg2.inner_text(".policy-date"), "시행일 2026년 12월 16일")
        check("privacy 오류 없음", err2, [])
        pg2.close()
        ctx.close()

        print("\n[SHOT]")
        ctx2 = b.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        pg3 = ctx2.new_page()
        pg3.goto(url, wait_until="load")
        pg3.wait_for_timeout(900)
        pg3.screenshot(path=str(SHOTS / "01-desktop-first-screen.png"),
                       clip={"x": 0, "y": 0, "width": 1440, "height": 1000})
        print("  saved 01-desktop-first-screen.png")
        pg3.add_style_tag(content=".site-head,.tabbar{position:static!important}.result-card{position:static!important}")
        pg3.locator("#card").screenshot(path=str(SHOTS / "02-desktop-card.png"))
        print("  saved 02-desktop-card.png")
        pg3.locator("#refund").screenshot(path=str(SHOTS / "03-desktop-refund.png"))
        print("  saved 03-desktop-refund.png")
        pg3.locator("#rates").screenshot(path=str(SHOTS / "04-desktop-rates.png"))
        print("  saved 04-desktop-rates.png")
        pg3.locator("#tips").screenshot(path=str(SHOTS / "05-desktop-tips.png"))
        print("  saved 05-desktop-tips.png")
        pg3.locator("#faq").screenshot(path=str(SHOTS / "06-desktop-faq.png"))
        print("  saved 06-desktop-faq.png")
        pg3.screenshot(path=str(SHOTS / "07-desktop-full.png"), full_page=True)
        print("  saved 07-desktop-full.png")
        ctx2.close()

        ctx3 = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                             is_mobile=True, has_touch=True)
        pg4 = ctx3.new_page()
        pg4.goto(url, wait_until="load")
        pg4.wait_for_timeout(900)
        pg4.screenshot(path=str(SHOTS / "08-mobile-top.png"), clip={"x": 0, "y": 0, "width": 390, "height": 844})
        print("  saved 08-mobile-top.png")
        pg4.screenshot(path=str(SHOTS / "09-mobile-full.png"), full_page=True)
        print("  saved 09-mobile-full.png")
        overflow = pg4.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        check_true("모바일 가로 넘침 없음", overflow <= 1, f"overflow={overflow}")
        ctx3.close()
        b.close()

        # 대표 스크린샷을 attachments 로 복사
        ATTACH_DIR.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copyfile(SHOTS / "01-desktop-first-screen.png", ATTACH_DIR / "tax-calc-preview.png")
        shutil.copyfile(SHOTS / "02-desktop-card.png", ATTACH_DIR / "tax-calc-preview-card.png")
        print("  copied attachments/2026-12-16/tax-calc-preview.png, tax-calc-preview-card.png")

    httpd.shutdown()
    print("\n" + ("UI 테스트 통과 ✅" if not fails else f"실패 {len(fails)}건: {fails}"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
