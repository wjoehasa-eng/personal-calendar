"""
내 캘린더 — v2.3.2 버그 수정 신규 회귀 검증 (Playwright)
===============================================================================
v2.3.2(제미나이 수정안 교차검증·병합)에서 고친 핵심 버그를 실제 화면/동작으로 확인합니다.

  A. 주 시작=월요일(weekStart=1)일 때 매주 반복(BYDAY)이 하루씩 밀리지 않는다
  B. 음력 반복 '이 일정만' 수정 → 새 단일 일정에 lunar 필드가 남지 않아 다음 해에 중복이 안 생긴다
  C. 반복 일정에서 #mSend(구글 캘린더로 보내기)를 눌러도 이전 회차(시리즈 시작일)가 보존된다
  D. 캘린더 삭제 → 그 캘린더의 고정 공지는 지워지지 않고 calId=''로 보존된다
  E. 월간 드래그(moveOccurrence): WEEKLY+BYDAY 요일 시프트 + 빈 end 폴백
  F. 육아 여러 날 시간 일정 저장 가능 + 반복 회차 저장 뒤 Esc는 범위 창만 닫는다

실행:  python3 test/v232_regression.py
       PCAL_BASE=... python3 test/v232_regression.py  (배포본 확인 시, 쓰기 동작이 있는 테스트라 권장하지 않음)
결과·스크린샷: verification/2026-12-24-v232-regression/ , PCAL_OUT 로 위치 변경
"""
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8791"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-v232-regression"))
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PCAL_BASE") or f"http://127.0.0.1:{PORT}/index.html"   # 배포본 검증: PCAL_BASE=https://.../index.html

CALS = [
    {"id": "personal", "name": "개인", "color": "#039be5", "visible": True, "order": 0},
    {"id": "family", "name": "가족", "color": "#33b679", "visible": True, "order": 1},
]
KIDS = [
    {"id": "kid1", "name": "아이 1", "color": "#3B82F6", "updatedAt": ""},
]

report, errors, failures = {}, [], []


def step(name, fn):
    try:
        fn()
        report[name] = "ok"
        print("  ✓", name)
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {type(exc).__name__}: {str(exc)[:500]}")
        report[name] = "FAIL"
        print("  ✗", name, "→", type(exc).__name__, str(exc)[:400])


def wire(page, tag):
    page.on("console", lambda m: errors.append(f"[{tag}.console.{m.type}] {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"[{tag}.pageerror] {e}"))
    page.on("crash", lambda: errors.append(f"[{tag}.crash]"))


def seed_ctx(browser, events, prefs=None, kids_events=None, tab=None):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul")
    js = """
    try{
      localStorage.setItem('pcal.events.v1', %s);
      localStorage.setItem('pcal.cals.v1', %s);
      localStorage.setItem('pcal.prefs.v1', %s);
      localStorage.setItem('pcal.kids.kids.v1', %s);
      localStorage.setItem('pcal.kids.events.v1', %s);
      %s
      localStorage.setItem('pcal_demo_purged_v1','1');
    }catch(e){}
    """ % (json.dumps(json.dumps(events, ensure_ascii=False)),
           json.dumps(json.dumps(CALS, ensure_ascii=False)),
           json.dumps(json.dumps(prefs or {})),
           json.dumps(json.dumps(KIDS, ensure_ascii=False)),
           json.dumps(json.dumps(kids_events or [], ensure_ascii=False)),
           ("localStorage.setItem('pcal.tab.v1', %s);" % json.dumps(tab)) if tab else "")
    ctx.add_init_script(js)
    return ctx


def cal_event(eid, title, start, end, allday=True, repeat="none", rrule="", **kw):
    d = {"id": eid, "title": title, "start": start, "end": end, "allDay": allday,
         "repeat": repeat, "rrule": rrule, "exdates": [], "calId": "personal", "location": "",
         "memo": "", "color": "", "done": False, "doneDates": [], "googleId": "", "googleSentAt": "",
         "updatedAt": "2026-12-01T00:00:00.000Z"}
    d.update(kw)
    return d


def ev_state(page):
    return json.loads(page.evaluate("localStorage.getItem('pcal.events.v1')||'[]'"))


def chips_for(page, eid, month="2026-12"):
    return page.evaluate("""([id,month])=>Array.from(document.querySelectorAll('#monthBody .chip'))
        .map(el=>(el.dataset.key||'')).filter(k=>k.indexOf(id+'@')===0 && k.split('@')[1].indexOf(month)===0).map(k=>k.split('@')[1]).sort()""", [eid, month])


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])

    # ================================================================ A. weekStart=1 · 주간 BYDAY
    ctx = seed_ctx(browser, [cal_event("wk1", "월요일 반복", "2026-11-30", "2026-11-30", repeat="weekly",
                                       rrule="FREQ=WEEKLY;BYDAY=MO")],
                   prefs={"weekStart": 1})
    page = ctx.new_page(); wire(page, "A")
    page.goto(BASE + "?d=2026-12-01", wait_until="load"); page.wait_for_timeout(900)

    def a_weekstart():
        dates = chips_for(page, "wk1")
        report["A_chip_dates"] = dates
        assert dates == ["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"], dates
        assert page.evaluate("JSON.parse(localStorage.getItem('pcal.prefs.v1')).weekStart") == 1
        page.screenshot(path=str(OUT / "A-weekstart1-weekly.png"))
    step("A. weekStart=1 매주(BYDAY=MO) 월요일 유지", a_weekstart)
    ctx.close()

    # ================================================================ B. 음력 반복 '이 일정만'
    lunar_ev = cal_event("lu1", "음력 생신", "2026-03-03", "2026-03-03", repeat="yearly", rrule="",
                         lunar=True, lunarMonth=1, lunarDay=15, lunarFrom="")
    ctx = seed_ctx(browser, [lunar_ev])
    page = ctx.new_page(); wire(page, "B")
    page.goto(BASE + "?d=2026-03-01", wait_until="load"); page.wait_for_timeout(900)

    def b_one():
        keys = page.evaluate("""()=>Array.from(document.querySelectorAll('#monthBody .chip'))
            .map(el=>el.dataset.key||'').filter(k=>k.indexOf('lu1@')===0 && k.split('@')[1].indexOf('2026-03')===0)""")
        assert len(keys) == 1, keys
        occ = keys[0].split("@")[1]
        report["B_occ"] = occ
        page.click('#monthBody .chip[data-key="lu1@%s"]' % occ); page.wait_for_timeout(300)
        page.click("#popEdit"); page.wait_for_timeout(400)
        page.click("#mSave"); page.wait_for_timeout(400)
        assert page.is_visible("#scope"), "범위 창이 뜨지 않음"
        page.click('#scopeFoot [data-scope="one"]'); page.wait_for_timeout(700)
        evs = ev_state(page)
        base = [e for e in evs if e["id"] == "lu1"][0]
        others = [e for e in evs if e["id"] != "lu1"]
        assert occ in (base.get("exdates") or []), base.get("exdates")
        assert len(others) == 1, evs
        single = others[0]
        report["B_new_single"] = {k: single.get(k) for k in ("id", "start", "end", "repeat", "rrule", "lunar", "lunarMonth", "lunarDay", "lunarFrom")}
        assert not single.get("lunar") and not single.get("lunarMonth") and not single.get("lunarDay"), single
        assert not single.get("lunarFrom"), single.get("lunarFrom")
        assert single.get("repeat") == "none" and not single.get("rrule"), single
        assert single.get("start") == occ, (single.get("start"), occ)
        # 같은 달 같은 날에 회차가 하나만 (시리즈 회차 + 새 단일 일정 중복 없음)
        cnt = page.evaluate("""(occ)=>Array.from(document.querySelectorAll('#monthBody .chip'))
            .map(el=>el.dataset.key||'').filter(k=>k.split('@')[1]===occ).length""", occ)
        report["B_chips_on_occ"] = cnt
        assert cnt == 1, cnt
        page.screenshot(path=str(OUT / "B-lunar-one-after.png"))
        # 다음 해 같은 음력 날짜(2027-03)에 새 단일 일정이 또 생기지 않아야 한다
        page.goto(BASE + "?d=2027-03-01", wait_until="load"); page.wait_for_timeout(900)
        sid = single["id"]
        later = chips_for(page, sid)
        report["B_single_2027_03_chips"] = later
        assert later == [], later
    step("B. 음력 '이 일정만' → lunar 초기화·다음 해 중복 없음", b_one)
    ctx.close()

    # ================================================================ C. #mSend 반복 일정 회차 보존
    ctx = seed_ctx(browser, [cal_event("snd1", "매일 보내기", "2026-12-02T09:00", "2026-12-02T10:00",
                                       allday=False, repeat="daily", rrule="FREQ=DAILY")])
    page = ctx.new_page(); wire(page, "C")
    page.goto(BASE + "?d=2026-12-01", wait_until="load"); page.wait_for_timeout(900)

    def c_msend():
        before = chips_for(page, "snd1")
        assert before[0] == "2026-12-02" and len(before) == 30, (before[:3], len(before))
        page.click('#monthBody .chip[data-key="snd1@2026-12-04"]'); page.wait_for_timeout(300)
        page.click("#popEdit"); page.wait_for_timeout(400)
        assert page.input_value("#mStartDate") == "2026-12-04"
        page.click("#mSend"); page.wait_for_timeout(400)
        if page.is_visible("#confirm"):
            page.click("#cbOk"); page.wait_for_timeout(600)
        e = [x for x in ev_state(page) if x["id"] == "snd1"][0]
        report["C_after_send"] = {"start": e["start"], "end": e["end"], "googleId": bool(e.get("googleId"))}
        assert e["start"] == "2026-12-02T09:00", e["start"]
        assert e["end"] == "2026-12-02T10:00", e["end"]
        after = chips_for(page, "snd1")
        assert "2026-12-02" in after and "2026-12-04" in after and len(after) == 30, (len(after), after[:3])
        page.screenshot(path=str(OUT / "C-msend-keeps-series.png"))
    step("C. #mSend 반복 일정 → 이전 회차 보존", c_msend)
    ctx.close()

    # ================================================================ D. 캘린더 삭제 → 고정 공지 보존
    notice = {"id": "nt1", "title": "고정 공지", "start": "", "end": "", "allDay": True, "repeat": "none",
              "rrule": "", "exdates": [], "calId": "family", "location": "", "memo": "공지 메모", "color": "#33b679",
              "done": False, "notice": True, "updatedAt": "2026-12-01T00:00:00.000Z"}
    fam_ev = cal_event("fam1", "가족 일정", "2026-12-10", "2026-12-10", calId="family")
    ctx = seed_ctx(browser, [notice, fam_ev])
    page = ctx.new_page(); wire(page, "D")
    page.goto(BASE + "?d=2026-12-01", wait_until="load"); page.wait_for_timeout(900)

    def d_delete_cal():
        assert page.is_visible('#calList [data-editcal="family"]')
        page.locator('#calList [data-editcal="family"]').first.click(); page.wait_for_timeout(400)
        assert page.is_visible("#calModal")
        page.click("#cDelete"); page.wait_for_timeout(300)
        assert page.is_visible("#confirm")
        body = page.inner_text("#cbBody")
        report["D_confirm_body"] = body
        assert "일정 1개" in body, body
        page.click("#cbOk"); page.wait_for_timeout(700)
        evs = ev_state(page)
        ids = sorted(e["id"] for e in evs)
        report["D_ids"] = ids
        assert ids == ["nt1"], ids
        n = [e for e in evs if e["id"] == "nt1"][0]
        assert n.get("calId") == "", n.get("calId")
        assert n.get("color") == "#33b679", n.get("color")
        cals = json.loads(page.evaluate("localStorage.getItem('pcal.cals.v1')"))
        assert [c["id"] for c in cals] == ["personal"], cals
        assert "고정 공지" in page.inner_text("#noticeBar"), page.inner_text("#noticeBar")
        page.screenshot(path=str(OUT / "D-delete-cal-notice-kept.png"))
    step("D. 캘린더 삭제 → 공지 보존(calId='')", d_delete_cal)
    ctx.close()

    # ================================================================ E. 월간 드래그 WEEKLY+BYDAY + 빈 end
    mv = cal_event("mv1", "화요일로 이동", "2026-12-07", "", repeat="weekly", rrule="FREQ=WEEKLY;BYDAY=MO")
    ctx = seed_ctx(browser, [mv])
    page = ctx.new_page(); wire(page, "E")
    page.goto(BASE + "?d=2026-12-01", wait_until="load"); page.wait_for_timeout(900)

    def e_drag():
        assert chips_for(page, "mv1") == ["2026-12-07", "2026-12-14", "2026-12-21", "2026-12-28"], chips_for(page, "mv1")
        chip = page.locator('#monthBody .chip[data-key="mv1@2026-12-07"]')
        cell = page.locator('#monthBody .cell[data-date="2026-12-08"]')
        cbox = chip.bounding_box(); dbox = cell.bounding_box()
        page.mouse.move(cbox["x"] + 20, cbox["y"] + 9)
        page.mouse.down()
        page.mouse.move(cbox["x"] + 60, cbox["y"] + 26, steps=5)
        page.mouse.move(dbox["x"] + 30, dbox["y"] + dbox["height"] - 24, steps=12)
        page.mouse.up(); page.wait_for_timeout(500)
        if page.is_visible("#confirm"):
            page.click("#cbOk"); page.wait_for_timeout(600)
        e = [x for x in ev_state(page) if x["id"] == "mv1"][0]
        report["E_after_drag"] = {"start": e["start"], "end": e["end"], "rrule": e["rrule"]}
        assert e["start"] == "2026-12-08", e["start"]
        assert e["end"] == "2026-12-08", e["end"]  # 빈 end → start로 폴백
        assert e["rrule"] == "FREQ=WEEKLY;BYDAY=TU", e["rrule"]
        assert chips_for(page, "mv1") == ["2026-12-08", "2026-12-15", "2026-12-22", "2026-12-29"], chips_for(page, "mv1")
        page.screenshot(path=str(OUT / "E-drag-weekly-byday.png"))
    step("E. 월간 드래그 → BYDAY 요일 시프트·빈 end 폴백", e_drag)
    ctx.close()

    # ================================================================ F. 육아: 여러 날 시간 일정 · Esc 범위 창
    krep = {"id": "krep", "title": "반복 육아", "childIds": ["kid1"], "cat": "academy", "color": "", "done": False,
            "doneDates": [], "date": "2026-12-21", "endDate": "", "allDay": True, "start": "", "end": "",
            "place": "", "memo": "", "supplies": [], "rrule": "FREQ=DAILY", "exdates": [],
            "createdAt": "2026-12-01T00:00:00.000Z", "updatedAt": "2026-12-01T00:00:00.000Z"}
    ctx = seed_ctx(browser, [], kids_events=[krep], tab="kidWeek")
    page = ctx.new_page(); wire(page, "F")
    page.goto(BASE, wait_until="load"); page.wait_for_timeout(900)

    def f_kid_multiday_and_esc():
        # ① 여러 날 시간 일정 저장 (끝 시간 < 시작 시간이어도 종료일이 다르면 허용)
        page.click("#kidAddBtn"); page.wait_for_timeout(400)
        assert page.is_visible("#kModal")
        page.fill("#kTitle", "여행 가는 날")
        page.fill("#kDate", "2026-12-21")
        page.fill("#kEndDate", "2026-12-23")
        page.set_checked("#kAllDay", False); page.wait_for_timeout(150)
        page.fill("#kStart", "16:00")
        page.fill("#kEnd", "10:00")
        page.click("#kSave"); page.wait_for_timeout(600)
        assert not page.is_visible("#kModal"), "여러 날 시간 일정이 저장되지 않았습니다(검증 메시지: %s)" % page.inner_text("#toast")
        kevs = json.loads(page.evaluate("localStorage.getItem('pcal.kids.events.v1')"))
        saved = [e for e in kevs if e.get("title") == "여행 가는 날"]
        assert len(saved) == 1, kevs
        report["F_multiday"] = {k: saved[0].get(k) for k in ("date", "endDate", "allDay", "start", "end")}
        assert saved[0]["date"] == "2026-12-21" and saved[0]["endDate"] == "2026-12-23", saved[0]
        assert saved[0]["start"] == "16:00" and saved[0]["end"] == "10:00", saved[0]
        page.screenshot(path=str(OUT / "F-kid-multiday-saved.png"))

        # ② 반복 회차 저장 → 범위 창 → Esc는 범위 창만 닫고 편집 창은 남는다
        page.click('#kidWeek [data-kev="krep"][data-kdate="2026-12-23"]'); page.wait_for_timeout(300)
        assert page.is_visible("#pop")
        page.click("#popEdit"); page.wait_for_timeout(400)
        assert page.is_visible("#kModal")
        page.click("#kSave"); page.wait_for_timeout(400)
        assert page.is_visible("#scope"), "육아 반복 범위 창이 뜨지 않음"
        page.screenshot(path=str(OUT / "F-kid-scope-open.png"))
        page.keyboard.press("Escape"); page.wait_for_timeout(350)
        sc = page.is_visible("#scope"); km = page.is_visible("#kModal")
        report["F_after_esc"] = {"scope": sc, "kModal": km}
        assert (not sc) and km, (sc, km)
        page.keyboard.press("Escape"); page.wait_for_timeout(300)
        assert not page.is_visible("#kModal"), "Esc로 편집 창이 닫히지 않음"
        page.screenshot(path=str(OUT / "F-kid-after-esc.png"))
    step("F. 육아 여러 날 시간 일정 + Esc 범위 창만 닫힘", f_kid_multiday_and_esc)
    ctx.close()

    browser.close()

# ------------------------------------------------------------------ 결과
if errors:
    failures.extend(errors)
report["console_errors"] = errors
report["failures"] = failures
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print()
print("콘솔 오류:", len(errors))
for e in errors[:10]:
    print("  !", e[:300])
if failures:
    print("\n실패:")
    for f in failures:
        print("  ✗", f[:500])
    raise SystemExit(1)
print("\n전부 통과 — 스크린샷:", OUT)
