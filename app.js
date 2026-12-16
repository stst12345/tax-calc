/* 연말정산 환급·카드 황금비율 계산기 — 계산 엔진 + UI (2026년 귀속, 2026-12-16 기준)
 *
 * 구조
 *   1) 순수 계산 함수(TaxCalc) — DOM과 분리. tests/test_calc.py가 quickjs로 직접 호출한다.
 *   2) 화면 연결부 — 입력이 바뀔 때마다 결과 카드를 다시 그린다.
 *
 * 모든 법정 수치는 data/rules-2026.js 에서 읽는다.
 */
(function (global) {
  "use strict";

  var RULES = global.TAX_RULES || {};
  var CARD = RULES.card || {};
  var RENT = RULES.rent || {};
  var PENSION = RULES.pension || {};
  var HOMETOWN = RULES.hometown || {};
  var LOCAL = typeof RULES.localTaxRate === "number" ? RULES.localTaxRate : 0.1;

  /* ── 숫자 유틸 ─────────────────────────────────────────── */
  function num(v) {
    if (typeof v === "number") return isFinite(v) ? v : 0;
    var n = Number(String(v == null ? "" : v).replace(/[^0-9.\-]/g, ""));
    return isFinite(n) ? n : 0;
  }
  function fmt(n) {
    n = Math.round(Number(n) || 0);
    var s = String(Math.abs(n)), out = "";
    while (s.length > 3) { out = "," + s.slice(-3) + out; s = s.slice(0, -3); }
    return (n < 0 ? "-" : "") + s + out;
  }
  function pct1(x) {
    if (x == null || !isFinite(x)) return "–";
    var r = Math.round(x * 1000) / 10;
    return (r % 1 === 0 ? r.toFixed(0) : r.toFixed(1)) + "%";
  }
  function manwonText(n) {
    n = Math.round(Number(n) || 0);
    if (n === 0) return "0원";
    var eok = Math.floor(n / 100000000);
    var man = Math.round((n % 100000000) / 10000);
    if (eok && man) return fmt(eok) + "억 " + fmt(man) + "만원";
    if (eok) return fmt(eok) + "억원";
    return fmt(man) + "만원";
  }

  /* ── 1. 계산 엔진 ──────────────────────────────────────── */
  var E = {};

  /* 신용카드 등 소득공제 한도 (조특법 제126조의2 제10항·제11항) */
  E.cardLimit = function (salary, children) {
    var low = salary <= CARD.lowSalaryMax;
    var c = children >= 2 ? "twoPlus" : children === 1 ? "one" : "none";
    var baseLimit = low ? CARD.baseLimitLow[c] : CARD.baseLimitHigh[c];
    return {
      low: low,
      baseLimit: baseLimit,
      extraCap: low ? CARD.extraLimitLow : CARD.extraLimitHigh
    };
  };

  /**
   * 카드 소득공제 계산
   * 입력: { salary, children, credit, debit, cash, transit, traditional, culture }
   *   - credit      : 신용카드 사용액
   *   - debit, cash : 체크카드(직불·선불 포함), 현금영수증 사용액 (둘 다 30%)
   *   - transit     : 대중교통 (40%)
   *   - traditional : 전통시장 (40%)
   *   - culture     : 문화비(도서·신문·공연·박물관·미술관·영화·수영장·체력단련장) 30% — 총급여 7천만원 이하만
   */
  E.cardDeduct = function (o) {
    o = o || {};
    var salary = Math.max(0, num(o.salary));
    var children = Math.max(0, Math.round(num(o.children)));
    var credit = Math.max(0, num(o.credit));
    var debit = Math.max(0, num(o.debit)) + Math.max(0, num(o.cash));
    var culture = Math.max(0, num(o.culture));
    var traditional = Math.max(0, num(o.traditional));
    var transit = Math.max(0, num(o.transit));

    var lim = E.cardLimit(salary, children);
    var low = lim.low;

    // 총급여 7천만원 초과자는 문화체육 사용분이 별도 30%가 아니라 결제수단 공제율로 계산된다.
    // 결제수단을 알 수 없으므로 신용카드(15%)로 합산한다(화면에 안내).
    var cultureAsCredit = false;
    if (!low && culture > 0) { credit += culture; culture = 0; cultureAsCredit = true; }

    var rate = CARD.rate;
    var creditDed = credit * rate.credit;
    var debitDed = debit * rate.debit;
    var cultureDed = culture * rate.culture;
    var traditionalDed = traditional * rate.traditional;
    var transitDed = transit * rate.transit;
    var rateSum = creditDed + debitDed + cultureDed + traditionalDed + transitDed;

    var total = credit + debit + culture + traditional + transit;
    var threshold = salary * CARD.thresholdPct; // 최저사용금액 = 총급여의 25%
    var thresholdMet = total > threshold;
    var offset = 0, raw = 0;

    if (thresholdMet) {
      // 제2항 제6호: 최저사용금액은 공제율이 낮은 신용카드 → 체크·현금(문화비 포함) → 전통시장·대중교통 순으로 채운 것으로 본다.
      if (threshold <= credit) {
        offset = threshold * rate.credit;
      } else if (threshold <= credit + debit + culture) {
        offset = credit * rate.credit + (threshold - credit) * rate.debit;
      } else {
        offset = credit * rate.credit + (debit + culture) * rate.debit +
          (threshold - credit - debit - culture) * rate.traditional;
      }
      raw = Math.max(0, rateSum - offset);
    }

    var extraPool = traditionalDed + transitDed + (low ? cultureDed : 0);
    var extraAvail = Math.min(extraPool, lim.extraCap);
    var maxCap = lim.baseLimit + extraAvail;
    var baseUsed = Math.min(raw, lim.baseLimit);
    var extraUsed = Math.min(Math.max(0, raw - lim.baseLimit), extraAvail);
    var deduction = Math.floor(Math.min(raw, maxCap));

    return {
      salary: salary,
      children: children,
      credit: credit,
      debit: debit,
      culture: culture,
      traditional: traditional,
      transit: transit,
      cultureAsCredit: cultureAsCredit,
      low: low,
      total: total,
      threshold: threshold,
      thresholdMet: thresholdMet,
      remainingToThreshold: Math.max(0, threshold - total),
      creditDed: Math.floor(creditDed),
      debitDed: Math.floor(debitDed),
      cultureDed: Math.floor(cultureDed),
      traditionalDed: Math.floor(traditionalDed),
      transitDed: Math.floor(transitDed),
      rateSum: Math.floor(rateSum),
      offset: Math.floor(offset),
      raw: Math.floor(raw),
      baseLimit: lim.baseLimit,
      extraCap: lim.extraCap,
      extraPool: Math.floor(extraPool),
      extraAvail: Math.floor(extraAvail),
      maxCap: Math.floor(maxCap),
      baseUsed: Math.floor(baseUsed),
      extraUsed: Math.floor(extraUsed),
      deduction: deduction,
      remainingCap: Math.max(0, Math.floor(maxCap) - deduction),
      capped: raw >= maxCap
    };
  };

  /* 추가 지출 E를 신용카드 x, 체크카드 E−x로 나눴을 때의 공제액 */
  function withExtra(o, eligible, x, e) {
    return E.cardDeduct({
      salary: o.salary,
      children: o.children,
      credit: num(o.credit) + x,
      debit: num(o.debit) + num(o.cash) + (e - x),
      cash: 0,
      transit: o.transit,
      traditional: o.traditional,
      culture: o.culture
    });
  }

  function bestAllocation(o, e) {
    e = Math.max(0, num(e));
    var base = E.cardDeduct(o);
    if (e <= 0) {
      return { extra: 0, credit: 0, check: 0, deduction: base.deduction, increase: 0, base: base };
    }
    var m = base.threshold;
    var cands = [0, e];
    var fill = m - base.credit;           // 신용카드가 문턱에 닿는 지점
    if (fill > 0 && fill < e) cands.push(fill);
    for (var i = 1; i < 100; i++) cands.push(e * i / 100);

    // 문턱 안쪽에서는 신용카드·체크카드 어느 쪽으로 써도 공제액이 같으므로(조특법 제126조의2 제2항 제6호),
    // 동점이면 문턱 미달일 때는 '문턱까지 신용카드', 이미 문턱을 넘었으면 '체크카드' 쪽으로 고른다.
    var target = base.thresholdMet ? 0 : Math.min(e, Math.max(0, fill));
    var bestX = 0, bestDed = -1, bestGap = Infinity;
    for (var k = 0; k < cands.length; k++) {
      var x = cands[k];
      var d = withExtra(o, true, x, e).deduction;
      var gap = Math.abs(x - target);
      if (d > bestDed + 0.0001 || (Math.abs(d - bestDed) < 0.0001 && gap < bestGap)) {
        bestDed = d; bestX = x; bestGap = gap;
      }
    }
    var best = withExtra(o, true, bestX, e);
    var allCredit = withExtra(o, true, e, e);
    var allCheck = withExtra(o, true, 0, e);
    return {
      extra: e,
      credit: bestX,
      check: e - bestX,
      deduction: best.deduction,
      increase: Math.max(0, best.deduction - base.deduction),
      allCredit: allCredit.deduction,
      allCheck: allCheck.deduction,
      base: base
    };
  }
  E.cardOptimize = function (o, extra) { return bestAllocation(o, extra); };

  /* 최대 한도(maxCap)까지 채우는 데 필요한 최소 추가 지출액 */
  E.neededExtraForMax = function (o) {
    var base = E.cardDeduct(o);
    if (base.deduction >= base.maxCap) return 0;
    var lo = 0, hi = 1000000;
    var guard = 0;
    while (bestAllocation(o, hi).deduction < base.maxCap && guard < 40) { hi *= 2; guard++; }
    for (var i = 0; i < 60; i++) {
      var mid = Math.floor((lo + hi) / 2);
      if (bestAllocation(o, mid).deduction >= base.maxCap) hi = mid; else lo = mid + 1;
    }
    return hi;
  };

  /* 월세액 세액공제 (조특법 제95조의2) */
  E.rentCredit = function (o) {
    o = o || {};
    var salary = Math.max(0, num(o.salary));
    var annual = Math.max(0, num(o.annual));
    var eligible = o.eligible !== false;
    var out = {
      salary: salary, annual: annual, eligible: eligible,
      rate: 0, base: 0, incomeTax: 0, localTax: 0, total: 0, reason: ""
    };
    if (salary > RENT.salaryMax) { out.reason = "총급여 8,000만원 초과"; return out; }
    if (!eligible) { out.reason = "무주택 세대주·전입신고 등 요건 미충족"; return out; }
    if (annual <= 0) { out.reason = "월세 없음"; return out; }
    out.rate = salary <= RENT.lowSalaryMax ? RENT.rateLow : RENT.rateHigh;
    out.base = Math.min(annual, RENT.limit);
    out.incomeTax = Math.floor(out.base * out.rate);
    out.localTax = Math.floor(out.incomeTax * LOCAL);
    out.total = out.incomeTax + out.localTax;
    return out;
  };

  /* 연금저축·IRP 세액공제 (소득세법 제59조의3) */
  E.pensionCredit = function (o) {
    o = o || {};
    var salary = Math.max(0, num(o.salary));
    var savings = Math.max(0, num(o.savings));
    var irp = Math.max(0, num(o.irp));
    var savingsBase = Math.min(savings, PENSION.savingsLimit);
    var base = Math.min(savingsBase + irp, PENSION.totalLimit);
    var rate = salary <= PENSION.lowSalaryMax ? PENSION.rateLow : PENSION.rateHigh;
    var incomeTax = Math.floor(base * rate);
    var localTax = Math.floor(incomeTax * LOCAL);
    return {
      salary: salary, savings: savings, irp: irp,
      savingsBase: savingsBase,
      savingsExcess: Math.max(0, savings - PENSION.savingsLimit),
      base: base, rate: rate,
      remaining: Math.max(0, PENSION.totalLimit - base),
      incomeTax: incomeTax, localTax: localTax, total: incomeTax + localTax
    };
  };

  /* 고향사랑기부금 세액공제 (조특법 제58조, 2026년 기부금부터 2구간 44%) */
  E.hometownCredit = function (o) {
    o = o || {};
    var given = Math.max(0, num(o.amount));
    var disaster = !!o.disaster;
    var amount = Math.min(given, HOMETOWN.annualLimit);
    var rawIncome = 0;
    if (amount <= 0) {
      rawIncome = 0;
    } else if (amount <= HOMETOWN.firstFull) {
      rawIncome = amount * HOMETOWN.firstRatio;
    } else if (amount <= HOMETOWN.secondTop) {
      rawIncome = HOMETOWN.firstFull * HOMETOWN.firstRatio + (amount - HOMETOWN.firstFull) * HOMETOWN.secondRate;
    } else {
      rawIncome = HOMETOWN.firstFull * HOMETOWN.firstRatio +
        (HOMETOWN.secondTop - HOMETOWN.firstFull) * HOMETOWN.secondRate +
        (amount - HOMETOWN.secondTop) * (disaster ? HOMETOWN.disasterUpperRate : HOMETOWN.upperRate);
    }
    var incomeTax = Math.floor(rawIncome + 1e-9);
    var total = Math.round(rawIncome * (1 + LOCAL));
    var localTax = Math.max(0, total - incomeTax);
    return {
      given: given, amount: amount,
      capped: given > HOMETOWN.annualLimit,
      disaster: disaster,
      incomeTax: incomeTax, localTax: localTax, total: total,
      reward: Math.floor(amount * HOMETOWN.rewardRate)
    };
  };

  E.format = { comma: fmt, pct: pct1, manwon: manwonText };
  global.TaxCalc = E;

  /* ── 2. 화면 연결부 ────────────────────────────────────── */
  if (typeof document === "undefined" || !document.getElementById) return;

  function $(id) { return document.getElementById(id); }
  function setText(id, v) { var el = $(id); if (el) el.textContent = v; }
  function setClass(el, name, on) { if (el) el.classList.toggle(name, !!on); }
  function each(list, fn) { for (var i = 0; i < list.length; i++) fn(list[i], i); }
  function on(id, ev, fn) { var el = $(id); if (el) el.addEventListener(ev, fn); }
  function radioValue(name, fallback) {
    var el = document.querySelector('input[name="' + name + '"]:checked');
    return el ? el.value : fallback;
  }
  function amountInput(id, cb) {
    var el = $(id);
    if (!el) return;
    el.addEventListener("input", function () {
      var raw = el.value.replace(/[^0-9]/g, "");
      var n = raw ? Number(raw) : 0;
      el.value = raw ? fmt(n) : "";
      if (cb) cb(n);
    });
  }
  function val(id) { var el = $(id); return el ? num(el.value) : 0; }
  function won(n) { return fmt(n) + "원"; }

  var state = { ready: false };

  /* ── 01 카드 황금비율 ─────────────────────────────────── */
  function cardInputs() {
    return {
      salary: val("c-salary"),
      children: Number(radioValue("c-child", "0")),
      credit: val("c-credit"),
      debit: val("c-debit"),
      cash: val("c-cash"),
      transit: val("c-transit"),
      traditional: val("c-trad"),
      culture: val("c-culture")
    };
  }

  function childText(c) { return c >= 2 ? "2명 이상" : c === 1 ? "1명" : "없음"; }

  function renderCard() {
    var o = cardInputs();
    var extra = val("c-extra");
    var r = E.cardDeduct(o);
    var opt = E.cardOptimize(o, extra);
    var needMax = E.neededExtraForMax(o);

    setText("c-res-sub", manwonText(o.salary) + " · 자녀 " + childText(o.children) + " · 2026년 귀속");
    setText("c-total", won(r.deduction));
    setText("c-cap", won(r.maxCap));
    setText("c-used-pct", r.maxCap > 0 ? pct1(r.deduction / r.maxCap) : "0%");

    /* 배지 */
    var badge = $("c-badge");
    if (badge) {
      var label, cls = "res-badge";
      if (o.salary <= 0) { label = "총급여 입력"; cls += " is-warn"; }
      else if (!r.thresholdMet) { label = "문턱 미달"; cls += " is-danger"; }
      else if (r.capped) { label = "한도 최대"; cls += " is-good"; }
      else if (r.raw > r.baseLimit) { label = "추가공제 적용"; cls += " is-good"; }
      else { label = "공제 진행 중"; cls += " is-good"; }
      badge.className = cls;
      badge.textContent = label;
    }

    /* 문턱 진행 바 */
    var ratio = r.threshold > 0 ? r.total / r.threshold : 0;
    var pct = Math.min(100, ratio * 100);
    var bar = $("c-bar");
    if (bar) bar.style.width = pct.toFixed(1) + "%";
    if (r.threshold <= 0) {
      setText("c-bar-label", "총급여를 입력하면 문턱(총급여 25%)을 계산합니다.");
    } else if (!r.thresholdMet) {
      setText("c-bar-label", "문턱 " + won(r.threshold) + " 중 " + pct1(ratio) + " 채움 · " + won(r.remainingToThreshold) + " 남음");
    } else {
      setText("c-bar-label", "문턱 " + won(r.threshold) + " 돌파 · 사용액이 문턱의 " + pct1(ratio) + "입니다");
    }

    setText("c-threshold", won(r.threshold));
    setText("c-sum", won(r.total));
    setText("c-threshold-state", r.threshold <= 0 ? "총급여를 입력하세요" :
      r.thresholdMet ? "도달 (문턱 초과 +" + won(r.total - r.threshold) + ")" :
      "미달 (" + won(r.remainingToThreshold) + " 부족)");
    setText("c-d-credit", won(r.creditDed));
    setText("c-d-debit", won(r.debitDed));
    setText("c-d-culture", won(r.cultureDed));
    setText("c-d-trad", won(r.traditionalDed));
    setText("c-d-transit", won(r.transitDed));
    setText("c-d-offset", (r.offset > 0 ? "−" : "") + won(r.offset));
    setText("c-d-raw", won(r.raw));
    setText("c-d-baselimit", won(r.baseLimit) + " (자녀 " + childText(o.children) + ")");
    setText("c-d-extra", won(r.extraUsed) + " / 가능 " + won(r.extraAvail));
    setText("c-final", won(r.deduction));

    /* 공제율별 내역 */
    var tbody = $("c-breakdown");
    if (tbody) {
      var rows = [
        ["신용카드", r.credit, 15, r.creditDed],
        ["체크카드·현금영수증", r.debit, 30, r.debitDed],
        ["문화비", r.culture, 30, r.cultureDed],
        ["전통시장", r.traditional, 40, r.traditionalDed],
        ["대중교통", r.transit, 40, r.transitDed]
      ];
      var html = "";
      for (var i = 0; i < rows.length; i++) {
        html += "<tr><th scope=\"row\">" + rows[i][0] + "</th><td>" + won(rows[i][1]) + "</td><td>" +
          rows[i][2] + "%</td><td>" + won(rows[i][3]) + "</td></tr>";
      }
      html += "<tr><th scope=\"row\">문턱 차감</th><td>" + won(r.threshold) + "</td><td>–</td><td>−" + won(r.offset) + "</td></tr>";
      tbody.innerHTML = html;
      var note = $("c-breakdown-note");
      if (note) note.hidden = !r.cultureAsCredit;
    }

    /* 조언 */
    var tips = [];
    if (o.salary <= 0) {
      tips.push("총급여를 입력하면 계산이 시작됩니다.");
    } else if (!r.thresholdMet) {
      tips.push("총급여의 25% 문턱까지 <b>" + won(r.remainingToThreshold) + "</b> 남았습니다. 문턱을 넘어야 카드 소득공제가 시작됩니다.");
      if (extra > 0) {
        if (extra <= r.remainingToThreshold) {
          tips.push("더 쓸 수 있는 " + won(extra) + "은 문턱에 못 미쳐 예상 공제가 0원입니다. 신용카드·체크카드 어느 쪽으로 써도 결과가 같습니다.");
        } else {
          tips.push("더 쓸 수 있는 " + won(extra) + " 중 <b>신용카드 " + won(opt.credit) + "</b>으로 문턱을 채우고, 문턱을 넘는 <b>체크카드 " + won(opt.check) + "</b>가 공제를 만듭니다 → 예상 공제 <b>" + won(opt.deduction) + "</b> (+" + won(opt.increase) + ").");
        }
      }
      tips.push("문턱 안쪽에서는 신용·체크카드 공제액이 같고, 문턱을 넘는 지출부터 <b>체크카드·현금영수증(30%)</b>이 신용카드(15%)보다 유리합니다.");
    } else if (r.capped) {
      tips.push("이미 최대 한도(" + won(r.maxCap) + ")를 다 채웠습니다. 더 써도 카드 소득공제는 늘지 않습니다.");
    } else {
      if (extra > 0) {
        if (opt.increase > 0) {
          tips.push("12월에 더 쓸 <b>" + won(extra) + "</b>은 <b>신용카드 " + won(opt.credit) + " + 체크카드 " + won(opt.check) + "</b> 배분이 가장 유리합니다 → 예상 공제 <b>" + won(opt.deduction) + "</b> (+" + won(opt.increase) + ").");
        } else {
          tips.push("더 쓸 수 있는 금액을 넣어도 이번 공제액은 늘지 않습니다.");
        }
      } else {
        tips.push("이미 문턱을 넘었습니다. 추가 지출은 <b>체크카드·현금영수증(30%)</b>이 유리합니다. 신용카드 사용액을 문턱 이상으로 늘리면 그 초과분은 15%만 인정됩니다.");
      }
      if (r.remainingCap > 0 && needMax > 0) {
        tips.push("최대 한도 " + won(r.maxCap) + "까지 채우려면 지금 기준 약 <b>" + won(needMax) + "</b>을 더 쓰면 됩니다. (문턱은 신용카드, 이후는 체크카드가 유리한 배분)");
      }
      if (r.extraPool > 0) {
        tips.push("전통시장·대중교통(40%)과 문화비(30%)는 공제율이 더 높아, 같은 돈이면 이쪽 지출이 유리합니다.");
      }
    }
    if (r.cultureAsCredit) {
      tips.push("총급여 7천만원 초과라 문화비는 별도 30% 대신 결제수단 공제율에 따라 신용카드(15%)로 합산해 계산했습니다.");
    }
    var ul = $("c-advice-list");
    if (ul) {
      ul.innerHTML = "";
      for (var t = 0; t < tips.length; t++) {
        var li = document.createElement("li");
        li.innerHTML = tips[t];
        ul.appendChild(li);
      }
    }
  }

  /* ── 02 세액공제 환급 시뮬레이터 ──────────────────────── */
  function renderRefund() {
    var salary = val("r-salary");
    var monthly = val("r-rent");
    var months = Math.min(12, Math.max(0, num(val("r-months"))));
    var rentOk = $("r-rent-ok") ? $("r-rent-ok").checked : true;

    var rent = E.rentCredit({ salary: salary, annual: monthly * months, eligible: rentOk });
    var pen = E.pensionCredit({ salary: salary, savings: val("r-pension"), irp: val("r-irp") });
    var hom = E.hometownCredit({ amount: val("r-hometown"), disaster: $("r-disaster") && $("r-disaster").value === "1" });

    var totalAll = rent.total + pen.total + hom.total;
    var taxAll = rent.incomeTax + pen.incomeTax + hom.incomeTax;
    var localAll = rent.localTax + pen.localTax + hom.localTax;

    setText("r-total", won(totalAll));
    setText("r-tax-total", won(taxAll));
    setText("r-local-total", won(localAll));

    /* 월세 */
    setText("r-rent-rate", rent.rate ? (rent.rate * 100).toFixed(0) + "%" : "대상 아님");
    setText("r-rent-total", won(rent.total));
    var rentDetail;
    if (rent.rate === 0) {
      rentDetail = rent.reason + "이라 월세 세액공제가 0원입니다." +
        (salary > RENT.salaryMax ? " 총급여 8,000만원 이하면 받을 수 있습니다." : "");
    } else {
      rentDetail = "올해 월세 " + won(monthly * months) + " 중 공제대상 " + won(rent.base) +
        " × " + (rent.rate * 100).toFixed(0) + "% → 소득세 " + won(rent.incomeTax) +
        " + 지방소득세 " + won(rent.localTax);
      if (monthly * months > RENT.limit) rentDetail += " (연 1,000만원 한도 적용)";
    }
    setText("r-rent-detail", rentDetail);

    /* 연금 */
    setText("r-pen-rate", (pen.rate * 100).toFixed(0) + "%");
    setText("r-pen-total", won(pen.total));
    var penDetail = "공제대상 납입 " + won(pen.base) + " × " + (pen.rate * 100).toFixed(0) + "% → 소득세 " +
      won(pen.incomeTax) + " + 지방소득세 " + won(pen.localTax) +
      " (지방세 포함 " + pct1(pen.rate * (1 + LOCAL)) + ")";
    if (pen.savingsExcess > 0) penDetail += " · 연금저축은 600만원까지만 인정";
    if (pen.remaining > 0) penDetail += " · 한도까지 " + won(pen.remaining) + " 남음";
    setText("r-pen-detail", penDetail);

    /* 고향사랑기부 */
    var homLabel;
    if (hom.amount === 0) homLabel = "미기부";
    else if (hom.amount <= 100000) homLabel = "전액 공제";
    else if (hom.amount <= 200000) homLabel = "최대 44%";
    else homLabel = hom.disaster ? "33% 구간" : "16.5% 구간";
    setText("r-hom-rate", homLabel);
    setText("r-hom-total", won(hom.total));
    var homDetail;
    if (hom.amount === 0) {
      homDetail = "기부 금액을 입력하면 세액공제와 답례품(기부액의 30%)을 계산합니다.";
    } else {
      homDetail = "기부 " + won(hom.amount) + " → 소득세 " + won(hom.incomeTax) + " + 지방소득세 " + won(hom.localTax) +
        " · 답례품 최대 " + won(hom.reward);
      if (hom.capped) homDetail += " · 연간 한도 2,000만원 초과분은 제외";
    }
    setText("r-hom-detail", homDetail);

    /* 조언 */
    var tips = [];
    if (pen.remaining > 0) {
      var addTax = Math.floor(pen.remaining * pen.rate);
      var addLocal = Math.floor(addTax * LOCAL);
      tips.push("연금저축·IRP에 12월 31일까지 <b>" + won(pen.remaining) + "</b>을 더 넣으면 세액공제가 <b>" + won(addTax + addLocal) + "</b> 늘어납니다. (연 900만원 한도)");
    } else {
      tips.push("연금저축·IRP 900만원 한도를 다 채웠습니다. 납입은 12월 31일까지 끝내야 2026년 귀속으로 공제됩니다.");
    }
    if (rent.rate > 0 && monthly * months > RENT.limit) {
      tips.push("월세는 연 1,000만원까지만 공제됩니다. 초과분은 공제되지 않으니 1~12월 월세 합계를 확인하세요.");
    }
    if (rent.rate === 0 && salary > RENT.salaryMax) {
      tips.push("총급여 8,000만원을 넘으면 월세 세액공제 대상이 아닙니다. 대신 월세를 현금영수증으로 처리하면 카드 소득공제에 넣을 수 있습니다.");
    }
    if (hom.amount === 0) {
      tips.push("고향사랑기부는 10만원까지 전액 세액공제(지방세 포함)되고 답례품이 기부액의 30%까지 나옵니다. 12월 31일 전 10만원이면 실질 혜택이 최대 13만원입니다.");
    } else if (hom.amount < 200000) {
      tips.push("10만원 초과~20만원 이하 구간은 2026년 기부금부터 공제율이 44%로 올랐습니다. 20만원까지는 실질 부담 5만 6천원에 답례품 6만원입니다.");
    }
    tips.push("세액공제는 결정세액 한도 안에서만 반영됩니다. 실제 환급액은 기납부세액과 다른 공제·감면에 따라 달라집니다.");
    var ul = $("r-advice");
    if (ul) {
      ul.innerHTML = "";
      for (var t = 0; t < tips.length; t++) {
        var li = document.createElement("li");
        li.innerHTML = tips[t];
        ul.appendChild(li);
      }
    }
  }

  function renderAll() { renderCard(); renderRefund(); }

  /* 총급여 입력은 두 계산기가 공유한다 */
  function syncSalary(fromId, toId) {
    return function (n) {
      var other = $(toId);
      if (other) other.value = n ? fmt(n) : "";
      renderAll();
    };
  }

  function init() {
    if (state.ready) return;
    state.ready = true;

    amountInput("c-salary", syncSalary("c-salary", "r-salary"));
    amountInput("r-salary", syncSalary("r-salary", "c-salary"));
    ["c-credit", "c-debit", "c-cash", "c-transit", "c-trad", "c-culture", "c-extra"].forEach(function (id) {
      amountInput(id, renderCard);
    });
    ["r-rent", "r-pension", "r-irp", "r-hometown"].forEach(function (id) {
      amountInput(id, renderRefund);
    });
    on("r-months", "input", renderRefund);
    on("r-rent-ok", "change", renderRefund);
    on("r-disaster", "change", renderRefund);
    each(document.querySelectorAll('input[name="c-child"]'), function (el) {
      el.addEventListener("change", renderCard);
    });

    /* 빠른 선택 칩 */
    each(document.querySelectorAll(".chip[data-fill]"), function (btn) {
      btn.addEventListener("click", function () {
        var target = $(btn.getAttribute("data-fill"));
        if (!target) return;
        var v = Number(btn.getAttribute("data-value") || 0);
        target.value = v ? fmt(v) : "0";
        if (btn.getAttribute("data-fill") === "c-salary") {
          if ($("r-salary")) $("r-salary").value = fmt(v);
        }
        if (btn.getAttribute("data-fill") === "r-salary") {
          if ($("c-salary")) $("c-salary").value = fmt(v);
        }
        renderAll();
      });
    });

    renderAll();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})(typeof window !== "undefined" ? window : this);
