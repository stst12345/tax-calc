#!/usr/bin/env python3
"""계산 엔진 단위 테스트 — app.js를 quickjs로 실제 실행해 2026년 귀속 법정 기준값과 대조한다.

원칙: 기대값은 app.js/data 파일에서 읽어 오지 않고, 이 테스트에 법령 숫자를 직접 적어 둔다.

  · 신용카드 등 소득공제 — 조세특례제한법 제126조의2 (시행 2026.9.18, 2025.12.23 개정)
        문턱: 총급여 25% / 신용 15% · 직불·현금 30% · 문화체육 30% · 전통시장·대중교통 40%
        기본 한도(2026.1.1 사용분부터): 7천만 이하 300/350/400만, 초과 250/275/300만 (자녀 0/1/2+)
        추가 한도: 7천만 이하 300만, 초과 200만 (전통시장+대중교통[+문화체육] 공제액, 한도 초과액 이내)
  · 월세액 세액공제 — 조특법 제95조의2 : 총급여 8천만 이하, 월세 1,000만 한도, 17%(≤5,500만)/15%
  · 연금계좌 세액공제 — 소득세법 제59조의3 : 연금저축 600만, 합산 900만, 15%(≤5,500만)/12%
  · 고향사랑기부금 — 조특법 제58조 : 10만 전액, 10~20만 40%, 20만 초과 15%(특별재난 30%) + 지방세 10%
  · 지방소득세 = 소득세의 10%

실행: python3 tests/test_calc.py
"""
import json
import pathlib
import sys

import quickjs

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_JS = ROOT / "data" / "rules-2026.js"
APP_JS = ROOT / "app.js"

fails = []


def check(name, got, want, tol=0):
    ok = abs(got - want) <= tol if isinstance(got, (int, float)) and isinstance(want, (int, float)) else got == want
    print(("  PASS " if ok else "  FAIL ") + f"{name}: {got}" + ("" if ok else f" (기대 {want})"))
    if not ok:
        fails.append(name)


def check_true(name, cond, detail=""):
    print(("  PASS " if cond else "  FAIL ") + name + ("" if cond else f" ({detail})"))
    if not cond:
        fails.append(name)


def load():
    ctx = quickjs.Context()
    ctx.eval("var window = {};")
    ctx.eval(DATA_JS.read_text(encoding="utf-8"))
    ctx.eval(APP_JS.read_text(encoding="utf-8"))
    ctx.eval("var RULES = window.TAX_RULES, TaxCalc = window.TaxCalc;")
    return ctx


def js(ctx, expr):
    return json.loads(ctx.eval(f"JSON.stringify({expr})"))


def main():
    ctx = load()

    print("\n[1] 카드 소득공제 한도 (조특법 제126조의2 제10항·제11항)")
    lim = js(ctx, "TaxCalc.cardLimit(50000000, 0)")
    check("총급여 5천만·자녀 0 → 기본 한도", lim["baseLimit"], 3_000_000)
    check("총급여 5천만·자녀 0 → 추가 한도", lim["extraCap"], 3_000_000)
    check("총급여 5천만·자녀 1 → 350만", js(ctx, "TaxCalc.cardLimit(50000000, 1).baseLimit"), 3_500_000)
    check("총급여 5천만·자녀 2 → 400만", js(ctx, "TaxCalc.cardLimit(50000000, 2).baseLimit"), 4_000_000)
    check("총급여 7,000만 경계 → 7천만 이하", js(ctx, "TaxCalc.cardLimit(70000000, 2).baseLimit"), 4_000_000)
    check("총급여 7,000만 경계 → 추가 300만", js(ctx, "TaxCalc.cardLimit(70000000, 0).extraCap"), 3_000_000)
    check("총급여 7,000만 1원 초과·자녀 0 → 250만", js(ctx, "TaxCalc.cardLimit(70000001, 0).baseLimit"), 2_500_000)
    check("총급여 7,000만 초과·자녀 1 → 275만", js(ctx, "TaxCalc.cardLimit(90000000, 1).baseLimit"), 2_750_000)
    check("총급여 7,000만 초과·자녀 2 → 300만", js(ctx, "TaxCalc.cardLimit(90000000, 2).baseLimit"), 3_000_000)
    check("총급여 7,000만 초과 → 추가 200만", js(ctx, "TaxCalc.cardLimit(90000000, 0).extraCap"), 2_000_000)

    print("\n[2] 카드 소득공제 계산 — 문턱·공제율·차감")
    # 총급여 5천만 → 문턱 1,250만. 딱 문턱이면 공제 0
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:12500000})")
    check("딱 문턱(1,250만) → 공제 0", r["deduction"], 0)
    check("문턱 미달 플래그", r["thresholdMet"], False)
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:15000000})")
    # 1,500만×15% = 225만 − 문턱 1,250만×15% = 187.5만 → 37.5만
    check("신용 1,500만 → 375,000", r["deduction"], 375_000)
    check("문턱 차감액", r["offset"], 1_875_000)
    check("공제율 합계", r["rateSum"], 2_250_000)

    # 신용 1,000만 + 체크 500만 (문턱 구성: 신용 1,000만 + 체크 250만)
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:10000000, debit:5000000})")
    # 1,500,000 + 1,500,000 = 3,000,000 − (1,500,000 + 750,000) = 750,000
    check("신용 1천만 + 체크 500만 → 750,000", r["deduction"], 750_000)
    check("차감액", r["offset"], 2_250_000)

    # 신용 1,000만 + 체크 1,000만
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:10000000, debit:10000000})")
    # 150 + 300 = 450만 − (150 + 75) = 225만
    check("신용 1천만 + 체크 1천만 → 2,250,000", r["deduction"], 2_250_000)

    # 현금영수증도 체크카드와 같은 30%
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:10000000, cash:5000000})")
    check("현금영수증 = 체크카드 공제율 30%", r["deduction"], 750_000)

    # 문턱을 전통시장(40%) 등으로 채우는 경우: 신용 500만+체크 500만+문화 100만=1,100만 < 문턱 1,250만
    # → 차감 = 500만×15% + (500+100만)×30% + 150만×40% = 75+180+60 = 315만
    # 공제율합계 = 75 + 150 + 30 + 400(전통 1,000만×40%) + 80(대중교통 200만×40%) = 735만 → raw 420만
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:5000000, debit:5000000, culture:1000000, traditional:10000000, transit:2000000})")
    check("혼합 사용 문턱 차감", r["offset"], 3_150_000)
    check("혼합 사용 한도 전 공제", r["raw"], 4_200_000)
    check("추가한도 풀(전통 400+대중 80+문화 30)", r["extraPool"], 5_100_000)
    check("추가한도 가능액 = min(풀, 300만)", r["extraAvail"], 3_000_000)
    check("최대 한도 = 기본 300 + 추가 300", r["maxCap"], 6_000_000)
    check("최종 공제 = min(420만, 600만)", r["deduction"], 4_200_000)

    # 추가 한도 300만 상한: 전통시장 3,000만 → 공제율합계 1,200만, 차감 500만 → raw 700만
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, traditional:30000000})")
    check("전통시장 3천만 → 한도 전 700만", r["raw"], 7_000_000)
    check("추가 한도 300만 상한 → 최종 600만", r["deduction"], 6_000_000)
    check("한도 최대 플래그", r["capped"], True)

    # 기사 검증 사례: 총급여 9,000만·자녀 1명·신용 3,000만·체크 500만·대중교통 100만 → 302.5만
    r = js(ctx, "TaxCalc.cardDeduct({salary:90000000, children:1, credit:30000000, debit:5000000, transit:1000000})")
    check("기사 사례(9천만·자녀1) → 3,025,000", r["deduction"], 3_025_000)
    check("같은 사례 자녀 0명 → 250+40=290만", js(ctx, "TaxCalc.cardDeduct({salary:90000000, children:0, credit:30000000, debit:5000000, transit:1000000}).deduction"), 2_900_000)

    # 자녀 한도: 총급여 5천만·신용 4,000만 → 한도 전 450만
    check("자녀 0명 한도 300만 적용", js(ctx, "TaxCalc.cardDeduct({salary:50000000, children:0, credit:40000000}).deduction"), 3_000_000)
    check("자녀 2명 한도 400만 적용", js(ctx, "TaxCalc.cardDeduct({salary:50000000, children:2, credit:40000000}).deduction"), 4_000_000)
    check("총급여 5천만·신용 4천만 raw", js(ctx, "TaxCalc.cardDeduct({salary:50000000, credit:40000000}).raw"), 4_125_000)

    # 7천만 초과자의 문화비는 별도 30%가 아니라 신용카드(15%)로 합산
    r = js(ctx, "TaxCalc.cardDeduct({salary:90000000, credit:20000000, culture:2000000})")
    check("7천만 초과 문화비 → 신용 합산", r["credit"], 22_000_000)
    check("7천만 초과 문화비 → culture 0", r["culture"], 0)
    check("cultureAsCredit 플래그", r["cultureAsCredit"], True)
    # 22,000,000×15% = 330만 − 문턱 2,250만×15% = 337.5만 → 0
    check("7천만 초과 문화비 합산 결과", r["deduction"], 0)
    r = js(ctx, "TaxCalc.cardDeduct({salary:50000000, culture:2000000})")
    check("7천만 이하 문화비 30% 별도 유지", r["culture"], 2_000_000)
    check("7천만 이하 cultureAsCredit 아님", r["cultureAsCredit"], False)

    print("\n[3] 12월 추가 지출 최적 배분")
    # 문턱 미달 상태에서 1,500만 추가 → 신용 1,250만으로 문턱(관례상 순서) + 나머지 250만 체크 → 75만 공제
    # (수식상 문턱 안쪽은 신용·체크 어느 쪽이든 공제액이 같으므로 전액 체크도 75만으로 동점이다)
    opt = js(ctx, "TaxCalc.cardOptimize({salary:50000000, credit:0, debit:0}, 15000000)")
    check("문턱 채우기 신용카드 배분", opt["credit"], 12_500_000)
    check("나머지 체크카드 배분", opt["check"], 2_500_000)
    check("최적 공제액 750,000", opt["deduction"], 750_000)
    check("전액 신용카드일 때 375,000", opt["allCredit"], 375_000)
    check("전액 체크카드도 동점 750,000 (문턱은 낮은 공제율부터 차감)", opt["allCheck"], 750_000)
    check("증가액", opt["increase"], 750_000)

    # 이미 문턱을 넘겼고 신용카드가 문턱 이상이면 추가분은 전부 체크카드
    opt = js(ctx, "TaxCalc.cardOptimize({salary:50000000, credit:15000000}, 1000000)")
    check("문턱 초과 후 추가 100만 → 신용 0", opt["credit"], 0)
    check("문턱 초과 후 추가 100만 → 체크 100만", opt["check"], 1_000_000)
    check("증가액 300,000 (30%)", opt["increase"], 300_000)

    # 문턱 아래 신용카드가 있으면: 신용으로 문턱 채우는 만큼은 30% 한계효과
    opt = js(ctx, "TaxCalc.cardOptimize({salary:50000000, credit:10000000, debit:10000000}, 1000000)")
    check("문턱 전 구간 배분 시 공제 2,550,000", opt["deduction"], 2_550_000)
    check("증가액 300,000", opt["increase"], 300_000)
    check("배분 합 = 추가액", opt["credit"] + opt["check"], 1_000_000)

    # 추가액이 문턱보다 작으면 공제 증가 0
    opt = js(ctx, "TaxCalc.cardOptimize({salary:50000000, credit:0, debit:0}, 5000000)")
    check("문턱 미달 500만 추가 → 공제 0", opt["deduction"], 0)
    check("증가 0", opt["increase"], 0)

    # 한도까지 필요한 추가 지출: 신용 1,500만(공제 375,000) → 최대 300만까지 체크 875만
    need = js(ctx, "TaxCalc.neededExtraForMax({salary:50000000, credit:15000000})")
    check("한도까지 필요한 추가액 8,750,000", need, 8_750_000)
    # 문턱 미달(사용 0) → 신용 1,250만 + 체크 1,000만 = 2,250만
    need = js(ctx, "TaxCalc.neededExtraForMax({salary:50000000, credit:0})")
    check("사용 0에서 한도까지 22,500,000", need, 22_500_000)
    # 이미 한도면 0
    check("이미 한도면 0", js(ctx, "TaxCalc.neededExtraForMax({salary:50000000, traditional:30000000})"), 0)

    print("\n[4] 월세 세액공제 (조특법 제95조의2)")
    r = js(ctx, "TaxCalc.rentCredit({salary:40000000, annual:7200000})")
    check("총급여 4천만·월세 720만 → 공제율 17%", r["rate"], 0.17)
    check("소득세 1,224,000", r["incomeTax"], 1_224_000)
    check("지방소득세 122,400", r["localTax"], 122_400)
    check("합계 1,346,400", r["total"], 1_346_400)
    r = js(ctx, "TaxCalc.rentCredit({salary:50000000, annual:10000000})")
    check("총급여 5천만·월세 1,000만 → 1,700,000", r["incomeTax"], 1_700_000)
    check("지방세 포함 1,870,000", r["total"], 1_870_000)
    check("총급여 5,500만 경계 → 17%", js(ctx, "TaxCalc.rentCredit({salary:55000000, annual:10000000}).rate"), 0.17)
    r = js(ctx, "TaxCalc.rentCredit({salary:55000001, annual:10000000})")
    check("총급여 5,500만 초과 → 15%", r["rate"], 0.15)
    check("소득세 1,500,000", r["incomeTax"], 1_500_000)
    check("지방세 포함 1,650,000", r["total"], 1_650_000)
    check("총급여 8,000만 경계 → 15%", js(ctx, "TaxCalc.rentCredit({salary:80000000, annual:10000000}).rate"), 0.15)
    check("총급여 8,000만 초과 → 0", js(ctx, "TaxCalc.rentCredit({salary:80000001, annual:10000000}).total"), 0)
    r = js(ctx, "TaxCalc.rentCredit({salary:40000000, annual:12000000})")
    check("월세 1,000만 한도 적용", r["base"], 10_000_000)
    check("한도 적용 공제세액 1,700,000", r["incomeTax"], 1_700_000)
    check("요건 미충족 → 0", js(ctx, "TaxCalc.rentCredit({salary:40000000, annual:7200000, eligible:false}).total"), 0)
    check("월세 0 → 0", js(ctx, "TaxCalc.rentCredit({salary:40000000, annual:0}).total"), 0)

    print("\n[5] 연금저축·IRP 세액공제 (소득세법 제59조의3)")
    r = js(ctx, "TaxCalc.pensionCredit({salary:50000000, savings:6000000, irp:3000000})")
    check("연금 600 + IRP 300 = 900만 공제대상", r["base"], 9_000_000)
    check("총급여 5천만 → 15%", r["rate"], 0.15)
    check("소득세 1,350,000", r["incomeTax"], 1_350_000)
    check("지방세 포함 1,485,000", r["total"], 1_485_000)
    check("남은 한도 0", r["remaining"], 0)
    r = js(ctx, "TaxCalc.pensionCredit({salary:55000001, savings:6000000, irp:3000000})")
    check("총급여 5,500만 초과 → 12%", r["rate"], 0.12)
    check("소득세 1,080,000", r["incomeTax"], 1_080_000)
    check("지방세 포함 1,188,000", r["total"], 1_188_000)
    check("총급여 5,500만 경계 → 15%", js(ctx, "TaxCalc.pensionCredit({salary:55000000, savings:1000000}).rate"), 0.15)
    r = js(ctx, "TaxCalc.pensionCredit({salary:50000000, savings:9000000, irp:0})")
    check("연금저축 단독 900만 → 600만까지만", r["base"], 6_000_000)
    check("초과 납입 300만", r["savingsExcess"], 3_000_000)
    check("소득세 900,000", r["incomeTax"], 900_000)
    check("지방세 포함 990,000", r["total"], 990_000)
    r = js(ctx, "TaxCalc.pensionCredit({salary:50000000, savings:4000000, irp:3000000})")
    check("연금 400 + IRP 300 = 700만", r["base"], 7_000_000)
    check("소득세 1,050,000", r["incomeTax"], 1_050_000)
    check("지방세 포함 1,155,000", r["total"], 1_155_000)
    check("남은 한도 200만", r["remaining"], 2_000_000)
    r = js(ctx, "TaxCalc.pensionCredit({salary:50000000, savings:8000000, irp:8000000})")
    check("합산 900만 한도", r["base"], 9_000_000)
    check("IRP만 900만 → 전액 인정", js(ctx, "TaxCalc.pensionCredit({salary:50000000, savings:0, irp:9000000}).base"), 9_000_000)

    print("\n[6] 고향사랑기부금 세액공제 (조특법 제58조, 2026년 기부금부터)")
    r = js(ctx, "TaxCalc.hometownCredit({amount:100000})")
    check("10만원 → 세액공제 합계 100,000", r["total"], 100_000)
    check("답례품 30,000", r["reward"], 30_000)
    r = js(ctx, "TaxCalc.hometownCredit({amount:200000})")
    check("20만원 → 144,000 (10만 + 4만, 지방세 포함)", r["total"], 144_000)
    check("답례품 60,000", r["reward"], 60_000)
    r = js(ctx, "TaxCalc.hometownCredit({amount:300000})")
    check("30만원 → 160,500", r["total"], 160_500)
    r = js(ctx, "TaxCalc.hometownCredit({amount:1000000})")
    check("100만원 → 276,000", r["total"], 276_000)
    r = js(ctx, "TaxCalc.hometownCredit({amount:20000000})")
    check("2,000만원 → 3,411,000", r["total"], 3_411_000)
    r = js(ctx, "TaxCalc.hometownCredit({amount:25000000})")
    check("연간 한도 2,000만원 캡", r["amount"], 20_000_000)
    check("한도 초과 캡 결과 동일", r["total"], 3_411_000)
    check("capped 플래그", r["capped"], True)
    r = js(ctx, "TaxCalc.hometownCredit({amount:1000000, disaster:true})")
    check("특별재난지역 100만원 → 408,000 (33% 구간)", r["total"], 408_000)
    check("10만원 특별재난도 100,000", js(ctx, "TaxCalc.hometownCredit({amount:100000, disaster:true}).total"), 100_000)
    check("기부 0 → 0", js(ctx, "TaxCalc.hometownCredit({amount:0}).total"), 0)
    check("기부 0 → 답례품 0", js(ctx, "TaxCalc.hometownCredit({amount:0}).reward"), 0)

    print("\n[7] 규칙 데이터 기준값")
    check("기준일", js(ctx, "RULES.asOf"), "2026-12-16")
    check("문턱 25%", js(ctx, "RULES.card.thresholdPct"), 0.25)
    check("월세 한도 1,000만", js(ctx, "RULES.rent.limit"), 10_000_000)
    check("연금 합산 한도 900만", js(ctx, "RULES.pension.totalLimit"), 9_000_000)
    check("고향사랑 연간 한도 2,000만", js(ctx, "RULES.hometown.annualLimit"), 20_000_000)

    print("\n" + ("단위 테스트 통과 ✅" if not fails else f"실패 {len(fails)}건: {fails}"))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
