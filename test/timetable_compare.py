"""
내 캘린더 — 시간표 탭 「4학년·1학년 시정표 비교」 검증 (Playwright)
================================================================
· ON/OFF 스위치: OFF면 비교 판이 사라지고 스위치 줄만 남는지
· 1학기 / 2학기 전환: 4학년 하교·하교 공백 숫자가 바뀌는지
· 하교 공백 띠(.ttc-band)·'거의 동시/동시 하교' 표시
· 새로 고쳐도 스위치·학기 선택이 유지되는지(localStorage)
· PC(1280)·휴대폰(390)에서 가로 넘침·겹침·콘솔 오류 0건
· 기존 시간표·캘린더 탭이 그대로 동작하는지

실행:  python3 test/timetable_compare.py
결과·스크린샷: 기본 verification/timetable/ , PCAL_OUT 환경변수로 위치를 바꿀 수 있습니다.
"""
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8793"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "timetable"))
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright

BASE = f"http://127.0.0.1:{PORT}/index.html"
FAILS = []
report = {}


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)))


def card_text(page, day):
    """요일 카드 하나의 글자(요일·배지·하교 시각)를 모아 돌려줍니다."""
    return page.evaluate(
        """(day)=>{
            const cards=[...document.querySelectorAll('#ttCompare .ttc-card')];
            const c=cards.find(x=>x.querySelector('.ttc-ch b').textContent.trim().indexOf(day)===0);
            if(!c) return null;
            return {
              badge: c.querySelector('.ttc-gap').textContent.trim(),
              ends: [...c.querySelectorAll('.ttc-end')].map(e=>e.textContent.trim()),
              blocks: [...c.querySelectorAll('.ttc-blk')].map(b=>b.title),
              band: c.querySelector('.ttc-band') ? Math.round(parseFloat(c.querySelector('.ttc-band').style.width)) : null,
              today: c.classList.contains('today')
            };
        }""",
        day,
    )


def run_viewport(pw, label, width, height):
    print(f"\n== {label} {width}x{height} ==")
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": width, "height": height},
                              device_scale_factor=2 if width < 500 else 1)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    # 시간표 탭으로
    page.click('#tabBar [data-tab="kidWeek"]')
    page.wait_for_timeout(700)
    page.screenshot(path=str(OUT / f"{label}-01-timetable-off.png"), full_page=False)

    switch = page.locator("#ttCompare .ttc-toggle")
    check(f"{label}·스위치 있음", switch.count() == 1)
    check(f"{label}·처음엔 OFF", switch.get_attribute("aria-checked") == "false",
          switch.get_attribute("aria-checked"))
    check(f"{label}·OFF면 비교 판 없음", page.locator("#ttCompare .ttc-body").count() == 0)
    check(f"{label}·OFF면 학기 버튼도 숨김", page.locator("#ttCompare .ttc-seg").count() == 0)
    check(f"{label}·기존 시간표는 그대로", page.locator("#kidWeek .kwbody .kcol").count() == 7,
          page.locator("#kidWeek .kwbody .kcol").count())

    # ON
    switch.click()
    page.wait_for_timeout(600)
    check(f"{label}·켜면 ON", page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "true")
    check(f"{label}·카드 5장(월~금)", page.locator("#ttCompare .ttc-card").count() == 5,
          page.locator("#ttCompare .ttc-card").count())
    check(f"{label}·학기 버튼 2개", page.locator("#ttCompare .ttc-seg button").count() == 2)
    page.screenshot(path=str(OUT / f"{label}-02-1학기.png"))

    mon = card_text(page, "월")
    tue = card_text(page, "화")
    wed = card_text(page, "수")
    check(f"{label}·1학기 월 배지 '하교 공백 50분'", mon and "50분" in mon["badge"], mon)
    check(f"{label}·1학기 월 하교 13:50 / 13:00", mon and mon["ends"] == ["13:50", "13:00"], mon and mon["ends"])
    check(f"{label}·1학기 화 하교 14:35 / 13:45", tue and tue["ends"] == ["14:35", "13:45"], tue and tue["ends"])
    check(f"{label}·1학기 화 공백 50분", tue and "50분" in tue["badge"], tue and tue["badge"])
    check(f"{label}·1학기 수 거의 동시(5분)", wed and "5분" in wed["badge"], wed and wed["badge"])
    check(f"{label}·1학기 수 하교 13:50 / 13:45", wed and wed["ends"] == ["13:50", "13:45"], wed and wed["ends"])
    # 월 공백 50분 = 축(195분)의 약 25.6% 폭
    check(f"{label}·공백 띠 표시(월)", bool(mon and mon["band"] and 24 <= mon["band"] <= 27), mon and mon["band"])
    check(f"{label}·수업 블록 시간", bool(mon and any("5교시 12:20~13:00" in b for b in mon["blocks"])),
          mon and mon["blocks"])

    # 2학기
    page.click('#ttCompare .ttc-seg [data-ttterm="2"]')
    page.wait_for_timeout(500)
    mon2 = card_text(page, "월")
    wed2 = card_text(page, "수")
    tue2 = card_text(page, "화")
    check(f"{label}·2학기 월 하교 13:45", mon2 and mon2["ends"][0] == "13:45", mon2 and mon2["ends"])
    check(f"{label}·2학기 월 공백 45분", mon2 and "45분" in mon2["badge"], mon2 and mon2["badge"])
    check(f"{label}·2학기 월 공백 띠 23%", bool(mon2 and mon2["band"] and 22 <= mon2["band"] <= 24), mon2 and mon2["band"])
    check(f"{label}·2학기 수 동시 하교", wed2 and "동시" in wed2["badge"] and "5분" not in wed2["badge"],
          wed2 and wed2["badge"])
    check(f"{label}·2학기 수 하교 13:45 / 13:45", wed2 and wed2["ends"] == ["13:45", "13:45"], wed2 and wed2["ends"])
    check(f"{label}·2학기 화 14:35 / 13:45", tue2 and tue2["ends"] == ["14:35", "13:45"], tue2 and tue2["ends"])
    check(f"{label}·2학기 월 급식 11:30", bool(mon2 and any("점심 11:30~12:10" in b for b in mon2["blocks"])),
          mon2 and mon2["blocks"])
    check(f"{label}·2학기 수 공백 띠 없음", wed2 is not None and wed2["band"] is None, wed2 and wed2["band"])
    page.screenshot(path=str(OUT / f"{label}-03-2학기.png"))

    # 가로 넘침·겹침
    metrics = page.evaluate(
        """()=>{
            const de=document.documentElement, ov=document.querySelector('#ttCompare .ttc-over');
            const over=[...document.querySelectorAll('#ttCompare .ttc-blk,#ttCompare .ttc-band,#ttCompare .ttc-end')]
              .filter(e=>e.getBoundingClientRect().right > de.clientWidth+1).length;
            const tab=document.querySelector('#tabBar').getBoundingClientRect();
            const kw=document.querySelector('#kidWeek').getBoundingClientRect();
            return {scrollW:de.scrollWidth, clientW:de.clientWidth,
                    outside:over, kwH:Math.round(kw.height), tabTop:Math.round(tab.top),
                    kwBottom:Math.round(kw.bottom)};
        }"""
    )
    check(f"{label}·가로 넘침 없음", metrics["scrollW"] <= metrics["clientW"] + 1, metrics)
    check(f"{label}·타임라인이 화면 밖으로 안 나감", metrics["outside"] == 0, metrics)
    check(f"{label}·시간표가 탭바를 침범하지 않음", metrics["kwBottom"] <= metrics["tabTop"] + 1, metrics)
    check(f"{label}·시간표 높이 남음(>90px)", metrics["kwH"] > 90, metrics["kwH"])

    # 새로 고쳐도 유지
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    if page.locator('#tabBar [data-tab="kidWeek"]').is_visible():
        page.click('#tabBar [data-tab="kidWeek"]')
        page.wait_for_timeout(600)
    kept = page.evaluate(
        """()=>{ const t=document.querySelector('#ttCompare .ttc-toggle');
                 const on=t&&t.getAttribute('aria-checked')==='true';
                 const seg=document.querySelector('#ttCompare .ttc-seg button.on');
                 return {on:on, term:seg?seg.textContent.trim():''}; }"""
    )
    check(f"{label}·새로 고쳐도 스위치 유지", kept["on"] is True, kept)
    check(f"{label}·새로 고쳐도 학기 유지(2학기)", kept["term"] == "2학기", kept)

    # OFF → 완전히 사라짐
    page.click("#ttCompare .ttc-toggle")
    page.wait_for_timeout(500)
    check(f"{label}·끄면 ON→OFF", page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "false")
    check(f"{label}·끄면 비교 판 완전히 사라짐",
          page.locator("#ttCompare .ttc-body, #ttCompare .ttc-cards, #ttCompare .ttc-card").count() == 0)
    check(f"{label}·끈 뒤 시간표 복귀", page.locator("#kidWeek .kwbody .kcol").count() == 7)
    page.screenshot(path=str(OUT / f"{label}-04-off-again.png"))

    # 캘린더 탭 정상
    page.click('#tabBar [data-tab="cal"]')
    page.wait_for_timeout(600)
    check(f"{label}·캘린더 탭 정상", page.locator("#monthBody").is_visible())

    check(f"{label}·콘솔 오류 0건", len(errors) == 0, errors[:4])
    report[f"{label}·errors"] = errors[:4]
    ctx.close()
    browser.close()


with sync_playwright() as pw:
    run_viewport(pw, "PC", 1280, 900)
    run_viewport(pw, "MOBILE", 390, 844)

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
