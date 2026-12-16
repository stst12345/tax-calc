# 연말정산 환급·카드 황금비율 계산기 (`work/tax-calc/`)

서버비 0원 정적 웹서비스. 배포 예정 주소: **https://tax.1yeol.com** (배포·GitHub 푸시·애드센스 슬롯 발급은 사용자 승인 후 진행)

## 구성

| 파일 | 역할 |
|---|---|
| `index.html` | 계산기 본체 + 2026 기준표 + 절세 체크리스트 + FAQ + JSON-LD(SoftwareApplication·FAQPage) |
| `app.js` | 계산 엔진(`window.TaxCalc`) + UI. DOM과 분리돼 있어 단위 테스트가 quickjs로 직접 호출 |
| `data/rules-2026.js` | 2026년 귀속 세법 기준 데이터(`window.TAX_RULES`) — 조문 출처 주석 포함 |
| `style.css` | 반응형 스타일 |
| `privacy.html` | 개인정보처리방침 (`/privacy`로 서빙) |
| `og-image.png` | 1200×630 OG 이미지 (`tools/make_og.py`로 생성) |
| `robots.txt`, `sitemap.xml`, `_headers`, `ads.txt` | SEO·캐시·애드센스 설정 |
| `tests/test_calc.py` | 계산 엔진 단위 테스트 110건 (quickjs) |
| `tests/test_ui.py` | Playwright(Chromium) UI 테스트 76건 + 스크린샷 → `screenshots/`, `attachments/2026-12-16/tax-calc-preview*.png` |

## 2026년 귀속 세법 기준 (2026-12-16 확인)

- **신용카드 등 소득공제** — 조세특례제한법 제126조의2 (시행 2026.9.18, 2025.12.23 개정)
  - 문턱: 총급여의 25% (최저사용금액) 초과분부터
  - 공제율: 신용카드 15% · 체크카드(직불·선불)·현금영수증 30% · 문화체육 30%(총급여 7천만원 이하만 별도) · 전통시장 40% · 대중교통 40%
  - 기본 한도(2026.1.1 사용분부터): 7천만원 이하 300 / 자녀 1명 350 / 자녀 2명 이상 400만원, 7천만원 초과 250 / 275 / 300만원
  - 추가 한도(제11항): 한도 초과액과 전통시장·대중교통(+문화체육) 공제액 합계 중 작은 금액 — 7천만원 이하 300만원, 초과 200만원
- **월세 세액공제** — 조특법 제95조의2: 총급여 8천만원 이하, 월세 연 1,000만원 한도, 17%(5,500만원 이하)/15%
- **연금저축·IRP** — 소득세법 제59조의3: 연금저축 600만원, 합산 900만원 한도, 소득세 15%/12% (지방소득세 포함 16.5%/13.2%)
- **고향사랑기부** — 조특법 제58조: 10만원까지 전액, 10~20만원 44%(2026년 기부금부터), 20만원 초과 16.5%(특별재난지역 33%), 연간 2,000만원 한도, 답례품 30%
- 지방소득세 = 소득세의 10% (지방세법 제103조의13)

## 애드센스 슬롯 (위치·형식별 3개 분리 — 2026-12-16 사용자 지침)

`index.html`에 `ca-pub-3132562341790872` 게시자 ID와 함께 **서로 다른 placeholder 슬롯 3개**를 주석 처리된 실제 `<ins>` 스니펫 + 화면용 자리 표시 박스로 넣어 두었습니다.
배포 승인 후 애드센스 > 광고에서 이 사이트 전용 슬롯 3개를 발급받아 **주석을 풀고 `data-ad-slot` 값만 교체**하면 됩니다.

| 위치 | `data-ad-position` | 형식 | placeholder | 주요 속성 |
|---|---|---|---|---|
| ① 상단 디스플레이 | `top-display` | 디스플레이(가로형) | `0000000001` | `data-ad-format="horizontal"` |
| ② 중간 인아티클 | `mid-inarticle` | 인아티클 | `0000000002` | `data-ad-layout="in-article"` `data-ad-format="fluid"` |
| ③ 하단 멀티플렉스 | `bottom-multiplex` | 멀티플렉스 | `0000000003` | `data-ad-format="autorelaxed"` |

로더 스크립트(`adsbygoogle.js`)는 `<head>`에 1회만 들어 있고, 각 슬롯의 `push({})`는 주석 안 스니펫에 있습니다.

## 실행·검증

```bash
cd work/tax-calc
python3 tests/test_calc.py                                   # 단위 테스트
LD_LIBRARY_PATH=/workspace/.libs/usr/lib/x86_64-linux-gnu python3 tests/test_ui.py   # UI + 스크린샷
python3 tools/make_og.py                                     # og-image.png 재생성
python3 -m http.server 8000                                  # 로컬 미리보기
```

## 참고 연결 (01.1yeol.com 기존 글)

- 카드소득공제 한도 2026: https://01.1yeol.com/2026/12/2026-card-deduction-limit.html
- 월세 세액공제: https://01.1yeol.com/2026/12/12-31-170-2026-100017.html
- 연말정산·연금저축/IRP: https://01.1yeol.com/2026/12/2026-12-31-irp-900-148.html
- 고향사랑기부제: https://01.1yeol.com/2026/12/2026-gohyang-tax-deduction.html
