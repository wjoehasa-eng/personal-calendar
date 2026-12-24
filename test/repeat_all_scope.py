"""
내 캘린더 — 반복 일정 '모든 일정' 수정 버그 E2E 검증 (Playwright)
================================================================
버그: 반복 일정(12월 2일 시작)의 12월 4일 회차를 열어 메모만 고치고 '모든 일정'을 고르면
      모달의 날짜(12월 4일)가 시리즈 시작일을 덮어써 12월 2일 회차가 사라졌습니다.
검증: 캘린더 탭·육아 탭에서 ① 12월 2일·12월 4일 회차가 모두 남아 있고
      ② 두 회차 모두 새 메모가 보이며 ③ 시작일·시간·다일 기간이 지켜지는지 확인합니다.
      날짜를 직접 바꾼 경우에는 바뀐 일수만큼만 시리즈가 이동하는지도 확인합니다.

실행:  python3 test/repeat_all_scope.py
스크린샷·결과: 기본 verification/2026-12-02-repeat-all/ , PCAL_OUT 로 위치 변경
"""
import datetime as dt
import functools, http.server, json, os, pathlib, socketserver, sys, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8793"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-02-repeat-all"))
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
    {"id": "kid2", "name": "아이 2", "color": "#F59E0B", "updatedAt": ""},
]
# 완료 표시(doneDates)가 수정할 때 지워지지 않는지 보는 씨앗 일정
KDONE = {
    "id": "kdone", "title": "준비물 확인", "childIds": ["kid1"], "cat": "etc", "color": "",
    "done": False, "doneDates": ["2026-12-04"], "date": "2026-12-02", "endDate": "",
    "allDay": False, "start": "13:00", "end": "13:30", "place": "", "memo": "", "supplies": [],
    "rrule": "FREQ=DAILY", "exdates": [], "createdAt": "2026-12-01T00:00:00.000Z",
    "updatedAt": "2026-12-01T00:00:00.000Z",
}


def seed_cal(ctx):
    js = """
    try{
      if(!localStorage.getItem('__seeded')){
        localStorage.setItem('pcal.events.v1', %s);
        localStorage.setItem('pcal.cals.v1', %s);
        localStorage.setItem('__seeded','1');
      }
      localStorage.setItem('pcal_demo_purged_v1','1');
    }catch(e){}
    """ % (json.dumps(json.dumps([])), json.dumps(json.dumps(CALS)))
    ctx.add_init_script(js)


def seed_kids(ctx):
    js = """
    try{
      if(!localStorage.getItem('__kseeded')){
        localStorage.setItem('pcal.kids.kids.v1', %s);
        localStorage.setItem('pcal.kids.events.v1', %s);
        localStorage.setItem('pcal.tab.v1','kidWeek');
        localStorage.setItem('__kseeded','1');
      }
      localStorage.setItem('pcal_demo_purged_v1','1');
    }catch(e){}
    """ % (json.dumps(json.dumps(KIDS, ensure_ascii=False)),
           json.dumps(json.dumps([KDONE], ensure_ascii=False)))
    ctx.add_init_script(js)


report, errors, failures = {}, [], []


def step(name, fn):
    try:
        fn()
        report[name] = "ok"
        print("  ✓", name)
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {type(exc).__name__}: {str(exc)[:400]}")
        report[name] = "FAIL"
        print("  ✗", name, "→", type(exc).__name__, str(exc)[:300])


def wire(page, tag):
    page.on("console", lambda m: errors.append(f"[{tag}.console.{m.type}] {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"[{tag}.pageerror] {e}"))
    page.on("crash", lambda: errors.append(f"[{tag}.crash]"))


def choose_all(page):
    assert page.is_visible("#scope"), "범위 선택 창(scope)이 뜨지 않았습니다"
    page.click('#scopeFoot [data-scope="all"]')
    page.wait_for_timeout(700)


def open_cal_occ(page, eid, occ):
    page.click('#monthBody .chip[data-key="%s@%s"]' % (eid, occ))
    page.wait_for_timeout(300)
    page.click("#popEdit")
    page.wait_for_timeout(400)


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])

    # ================================================================ 캘린더 탭
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                              timezone_id="Asia/Seoul")
    seed_cal(ctx)
    page = ctx.new_page()
    wire(page, "cal")
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    def cal_state():
        return json.loads(page.evaluate("localStorage.getItem('pcal.events.v1')"))

    def cal_by_id(eid):
        hit = [e for e in cal_state() if e.get("id") == eid]
        assert hit, "일정을 찾지 못했습니다: " + eid
        return hit[0]

    def chips(eid):
        return page.evaluate("""(id)=>Array.from(document.querySelectorAll('#monthBody .chip'))
            .filter(el=>{ const k=el.dataset.key||''; return k.indexOf(id+'@')===0 && /^2026-12-/.test(k.split('@')[1]||''); }).length""", eid)

    def pop_text(eid, occ):
        page.click('#monthBody .chip[data-key="%s@%s"]' % (eid, occ))
        page.wait_for_timeout(300)
        txt = page.inner_text("#popBody")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        return txt

    def create_cal(title, sd, repeat="daily", st="09:00", en="10:00", allday=False, ed=None):
        page.click("#createBtn")
        page.wait_for_timeout(400)
        page.fill("#mTitle", title)
        page.fill("#mStartDate", sd)
        page.fill("#mEndDate", ed or sd)   # 실행 날짜와 무관하게 하루짜리 기본 종료일 = 시작일 (폼 기본값이 '오늘'이라 명시)
        if allday:
            page.set_checked("#mAllDay", True)
            page.wait_for_timeout(150)
        else:
            page.set_checked("#mAllDay", False)
            page.wait_for_timeout(150)
            page.fill("#mStartTime", st)
            page.fill("#mEndTime", en)
        if repeat == "MWF":
            page.select_option("#mRepeat", "custom")
            page.wait_for_timeout(250)
            for wd in ("SU", "MO", "TU", "WE", "TH", "FR", "SA"):
                btn = page.locator('#mDow [data-kd="%s"]' % wd)
                on = "on" in (btn.get_attribute("class") or "")
                if on != (wd in ("MO", "WE", "FR")):
                    btn.click()
        elif repeat == "weekly":
            page.select_option("#mRepeat", "weekly")
            page.wait_for_timeout(200)
            # 매주 반복의 기본 요일은 '오늘' 요일로 채워지므로, 시작일 요일로 맞춥니다(실행 날짜 무관).
            import datetime as _dt
            want = "MO TU WE TH FR SA SU".split()[_dt.date.fromisoformat(sd).weekday()]
            for wd in ("SU", "MO", "TU", "WE", "TH", "FR", "SA"):
                btn = page.locator('#mDow [data-kd="%s"]' % wd)
                on = "on" in (btn.get_attribute("class") or "")
                if on != (wd == want):
                    btn.click()
        else:
            page.select_option("#mRepeat", repeat)
            page.wait_for_timeout(200)
        page.click("#mSave")
        page.wait_for_timeout(700)
        evs = [e for e in cal_state() if e.get("title") == title]
        assert len(evs) == 1, evs
        return evs[0]

    # ---------------------------------------------------------------- C1 매일 반복: 12/4 회차 메모만 수정 → 모든 일정
    C1 = {}

    def c1_create():
        e = create_cal("반복 확인(매일)", "2026-12-02")
        C1["id"] = e["id"]
        report["c1_created"] = {"start": e["start"], "end": e["end"], "rrule": e["rrule"]}
        assert e["start"] == "2026-12-02T09:00", e["start"]
        assert e["end"] == "2026-12-02T10:00", e["end"]
        assert e["rrule"] == "FREQ=DAILY", e["rrule"]
        assert chips(e["id"]) == 30, "12월 데일리 회차 수: %d" % chips(e["id"])   # 12/2~12/31
        page.screenshot(path=str(OUT / "01-cal-daily-created.png"))
    step("c1_create_daily", c1_create)

    def c1_edit_all():
        eid = C1["id"]
        open_cal_occ(page, eid, "2026-12-04")
        assert page.input_value("#mStartDate") == "2026-12-04", page.input_value("#mStartDate")
        assert page.input_value("#mTitle") == "반복 확인(매일)", page.input_value("#mTitle")
        page.fill("#mMemo", "새 메모 (모든 일정)")
        page.screenshot(path=str(OUT / "02-cal-open-1204.png"))
        page.click("#mSave")
        page.wait_for_timeout(400)
        choose_all(page)
        e = cal_by_id(eid)
        report["c1_series"] = {"start": e["start"], "end": e["end"], "memo": e["memo"], "rrule": e["rrule"],
                               "chips": chips(eid)}
        assert e["start"] == "2026-12-02T09:00", "시작일이 밀렸습니다: " + e["start"]
        assert e["end"] == "2026-12-02T10:00", "종료일이 밀렸습니다: " + e["end"]
        assert e["memo"] == "새 메모 (모든 일정)", e["memo"]
        assert e["rrule"] == "FREQ=DAILY", e["rrule"]
        assert page.locator('#monthBody .chip[data-key="%s@2026-12-02"]' % eid).count() == 1, "12/2 회차 사라짐"
        assert page.locator('#monthBody .chip[data-key="%s@2026-12-04"]' % eid).count() == 1, "12/4 회차 사라짐"
        assert chips(eid) == 30, "회차 수 변화: %d" % chips(eid)
        page.screenshot(path=str(OUT / "03-cal-daily-after-all.png"))
    step("c1_edit_all", c1_edit_all)

    def c1_both_memos():
        eid = C1["id"]
        t2 = pop_text(eid, "2026-12-02")
        t4 = pop_text(eid, "2026-12-04")
        report["c1_pop"] = {"1202": "새 메모" in t2, "1204": "새 메모" in t4}
        assert "새 메모 (모든 일정)" in t2, "12/2 회차에 새 메모 없음: " + t2
        assert "새 메모 (모든 일정)" in t4, "12/4 회차에 새 메모 없음: " + t4
    step("c1_both_occurrences_show_memo", c1_both_memos)

    # ---------------------------------------------------------------- C2 주간(월·수·금): 12/4 회차 메모+시간 수정 → 모든 일정
    C2 = {}

    def c2_create():
        e = create_cal("반복 확인(월수금)", "2026-12-02", repeat="MWF", st="14:00", en="15:00")
        C2["id"] = e["id"]
        report["c2_created"] = {"start": e["start"], "rrule": e["rrule"]}
        assert e["rrule"] == "FREQ=WEEKLY;BYDAY=MO,WE,FR", e["rrule"]
    step("c2_create_weekly", c2_create)

    def c2_edit_all():
        eid = C2["id"]
        open_cal_occ(page, eid, "2026-12-04")
        assert page.input_value("#mStartDate") == "2026-12-04", page.input_value("#mStartDate")
        page.fill("#mMemo", "월수금 새 메모")
        page.fill("#mStartTime", "16:00")
        page.fill("#mEndTime", "17:00")
        page.click("#mSave")
        page.wait_for_timeout(400)
        choose_all(page)
        e = cal_by_id(eid)
        report["c2_series"] = {"start": e["start"], "end": e["end"], "memo": e["memo"], "rrule": e["rrule"]}
        assert e["start"] == "2026-12-02T16:00", e["start"]
        assert e["end"] == "2026-12-02T17:00", e["end"]
        assert e["memo"] == "월수금 새 메모", e["memo"]
        assert e["rrule"] == "FREQ=WEEKLY;BYDAY=MO,WE,FR", e["rrule"]
        assert page.locator('#monthBody .chip[data-key="%s@2026-12-02"]' % eid).count() == 1
        assert page.locator('#monthBody .chip[data-key="%s@2026-12-04"]' % eid).count() == 1
        page.screenshot(path=str(OUT / "04-cal-weekly-after-all.png"))
    step("c2_edit_all_with_time", c2_edit_all)

    # ---------------------------------------------------------------- C3 날짜를 직접 바꾼 경우: 12/4 → 12/5 = 하루 이동
    C3 = {}

    def c3_shift():
        e = create_cal("반복 확인(이동)", "2026-12-02", repeat="daily", st="11:00", en="12:00")
        eid = e["id"]
        C3["id"] = eid
        assert chips(eid) == 30, chips(eid)
        open_cal_occ(page, eid, "2026-12-04")
        assert page.input_value("#mStartDate") == "2026-12-04"
        page.fill("#mStartDate", "2026-12-05")
        page.click("#mSave")
        page.wait_for_timeout(400)
        choose_all(page)
        e = cal_by_id(eid)
        report["c3_shifted"] = {"start": e["start"], "end": e["end"], "memo": e["memo"]}
        assert e["start"] == "2026-12-03T11:00", "하루만 이동해야 합니다: " + e["start"]
        assert e["end"] == "2026-12-03T12:00", e["end"]
        n1202 = page.locator('#monthBody .chip[data-key="%s@2026-12-02"]' % eid).count()
        n1203 = page.locator('#monthBody .chip[data-key="%s@2026-12-03"]' % eid).count()
        n1204 = page.locator('#monthBody .chip[data-key="%s@2026-12-04"]' % eid).count()
        report["c3_chips"] = {"1202": n1202, "1203": n1203, "1204": n1204, "total": chips(eid)}
        assert n1202 == 0, "12/2 회차가 남았습니다: %d" % n1202
        assert n1203 == 1, "12/3 회차가 없습니다: %d" % n1203
        assert n1204 == 1, "12/4 회차가 없습니다: %d" % n1204
        assert chips(eid) == 29, "회차 수: %d" % chips(eid)
        page.screenshot(path=str(OUT / "05-cal-date-shift.png"))
    step("c3_date_changed_shifts_series", c3_shift)

    # ---------------------------------------------------------------- C4 종일 다일(12/2~12/3) 주간: 기간 유지
    C4 = {}

    def c4_create():
        e = create_cal("반복 확인(다일)", "2026-12-02", repeat="weekly", allday=True, ed="2026-12-03")
        C4["id"] = e["id"]
        report["c4_created"] = {"start": e["start"], "end": e["end"], "rrule": e["rrule"]}
        assert e["start"] == "2026-12-02" and e["end"] == "2026-12-03", (e["start"], e["end"])
    step("c4_create_multiday", c4_create)

    def c4_edit_all():
        eid = C4["id"]
        open_cal_occ(page, eid, "2026-12-09")
        assert page.input_value("#mStartDate") == "2026-12-09", page.input_value("#mStartDate")
        page.fill("#mMemo", "다일 새 메모")
        page.click("#mSave")
        page.wait_for_timeout(400)
        choose_all(page)
        e = cal_by_id(eid)
        report["c4_series"] = {"start": e["start"], "end": e["end"], "memo": e["memo"]}
        assert e["start"] == "2026-12-02" and e["end"] == "2026-12-03", (e["start"], e["end"])
        assert e["memo"] == "다일 새 메모", e["memo"]
        assert page.locator('#monthBody .chip[data-key="%s@2026-12-02"]' % eid).count() == 1
        assert page.locator('#monthBody .chip[data-key="%s@2026-12-09"]' % eid).count() == 1
        page.screenshot(path=str(OUT / "06-cal-multiday-after-all.png"))
    step("c4_multiday_span_kept", c4_edit_all)

    ctx.close()

    # ================================================================ 육아 탭
    kctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                               timezone_id="Asia/Seoul")
    seed_kids(kctx)
    kp = kctx.new_page()
    wire(kp, "kid")
    kp.goto(BASE, wait_until="load")
    kp.wait_for_timeout(900)
    kp.click('#tabBar [data-tab="kidWeek"]')
    kp.wait_for_timeout(700)

    def k_goto_week_of(date_str):
        """date_str 이 든 주(월요일 시작)로 이동합니다 — 실행 날짜와 무관하게 같은 주를 보도록."""
        import datetime as _dt
        cur = kp.get_attribute("#kidWeek .kwbody", "data-week")
        tgt = _dt.date.fromisoformat(date_str)
        tgt_mon = tgt - _dt.timedelta(days=tgt.weekday())
        delta = (tgt_mon - _dt.date.fromisoformat(cur)).days // 7
        step = 1 if delta > 0 else -1
        for _ in range(abs(delta)):
            kp.click('#kidWeek [data-kweek="%d"]' % step)
            kp.wait_for_timeout(120)
        kp.wait_for_timeout(400)

    k_goto_week_of("2026-12-02")

    def k_state():
        return json.loads(kp.evaluate("localStorage.getItem('pcal.kids.events.v1')"))

    def k_by_id(eid):
        hit = [e for e in k_state() if e.get("id") == eid]
        assert hit, "육아 일정을 찾지 못했습니다: " + eid
        return hit[0]

    def k_open(eid, date):
        kp.click('#kidWeek .kblk[data-kev="%s"][data-kdate="%s"]' % (eid, date))
        kp.wait_for_timeout(400)
        assert kp.is_visible("#pop"), "육아 팝오버가 열리지 않았습니다"
        kp.click("#popEdit")
        kp.wait_for_timeout(500)
        assert kp.locator("#kModal").is_visible(), "육아 편집기가 열리지 않았습니다"

    def k_blocks(eid, date):
        return kp.locator('#kidWeek .kblk[data-kev="%s"][data-kdate="%s"]' % (eid, date)).count()

    K1 = {}

    def k1_create():
        kp.click("#kidAddBtn")
        kp.wait_for_timeout(500)
        assert kp.locator("#kModal").is_visible()
        kp.fill("#kTitle", "육아 반복(매일)")
        kp.fill("#kDate", "2026-12-02")
        kp.select_option("#kRep", "daily")
        kp.wait_for_timeout(250)
        kp.fill("#kStart", "15:00")
        kp.fill("#kEnd", "16:00")
        kp.click("#kSave")
        kp.wait_for_timeout(800)
        evs = [e for e in k_state() if e.get("title") == "육아 반복(매일)"]
        assert len(evs) == 1, evs
        e = evs[0]
        K1["id"] = e["id"]
        report["k1_created"] = {"date": e["date"], "start": e["start"], "end": e["end"], "rrule": e["rrule"]}
        assert e["date"] == "2026-12-02", e["date"]
        assert e["rrule"] == "FREQ=DAILY", e["rrule"]
        assert k_blocks(e["id"], "2026-12-02") == 1
        assert k_blocks(e["id"], "2026-12-04") == 1
        kp.screenshot(path=str(OUT / "07-kid-daily-created.png"))
    step("k1_create_daily", k1_create)

    def k1_edit_all():
        eid = K1["id"]
        k_open(eid, "2026-12-04")
        assert kp.input_value("#kDate") == "2026-12-04", kp.input_value("#kDate")
        kp.fill("#kMemo", "육아 새 메모 (모든 일정)")
        kp.screenshot(path=str(OUT / "08-kid-open-1204.png"))
        kp.click("#kSave")
        kp.wait_for_timeout(400)
        choose_all(kp)
        e = k_by_id(eid)
        report["k1_series"] = {"date": e["date"], "endDate": e.get("endDate"), "memo": e["memo"],
                               "start": e["start"], "end": e["end"], "rrule": e["rrule"]}
        assert e["date"] == "2026-12-02", "육아 시작일이 밀렸습니다: " + e["date"]
        assert e["memo"] == "육아 새 메모 (모든 일정)", e["memo"]
        assert e["start"] == "15:00" and e["end"] == "16:00", (e["start"], e["end"])
        assert e["rrule"] == "FREQ=DAILY", e["rrule"]
        assert k_blocks(eid, "2026-12-02") == 1, "12/2 블록 사라짐"
        assert k_blocks(eid, "2026-12-04") == 1, "12/4 블록 사라짐"
        kp.screenshot(path=str(OUT / "09-kid-daily-after-all.png"))
    step("k1_edit_all", k1_edit_all)

    def k1_both_memos():
        eid = K1["id"]
        k_open(eid, "2026-12-02")
        m2 = kp.input_value("#kMemo")
        d2 = kp.input_value("#kDate")
        kp.click("#kCancel")
        kp.wait_for_timeout(300)
        k_open(eid, "2026-12-04")
        m4 = kp.input_value("#kMemo")
        d4 = kp.input_value("#kDate")
        kp.click("#kCancel")
        kp.wait_for_timeout(300)
        report["k1_modals"] = {"1202": [d2, m2], "1204": [d4, m4]}
        assert d2 == "2026-12-02" and m2 == "육아 새 메모 (모든 일정)", (d2, m2)
        assert d4 == "2026-12-04" and m4 == "육아 새 메모 (모든 일정)", (d4, m4)
    step("k1_both_occurrences_show_memo", k1_both_memos)

    # ---------------------------------------------------------------- K2 육아 다일(12/2~12/3) 주간: 기간 유지
    K2 = {}

    def k2_create_and_edit():
        kp.click("#kidAddBtn")
        kp.wait_for_timeout(500)
        kp.fill("#kTitle", "육아 반복(다일)")
        kp.fill("#kDate", "2026-12-02")
        kp.fill("#kEndDate", "2026-12-03")
        kp.select_option("#kRep", "weekly")
        kp.wait_for_timeout(300)
        # 육아 반복은 '요일 최소 1개' 규칙이라, 수(WE)를 먼저 켠 뒤 월(MO)을 끕니다.
        we = kp.locator('#kDow [data-kd="WE"]')
        if "on" not in (we.get_attribute("class") or ""):
            we.click()
        mo = kp.locator('#kDow [data-kd="MO"]')
        if "on" in (mo.get_attribute("class") or ""):
            mo.click()
        kp.wait_for_timeout(250)
        kp.fill("#kStart", "17:00")
        kp.fill("#kEnd", "18:00")
        kp.click("#kSave")
        kp.wait_for_timeout(800)
        e = [x for x in k_state() if x.get("title") == "육아 반복(다일)"][0]
        K2["id"] = e["id"]
        assert e["date"] == "2026-12-02" and e["endDate"] == "2026-12-03", (e["date"], e.get("endDate"))
        assert e["rrule"] == "FREQ=WEEKLY;BYDAY=WE", e["rrule"]
        kp.click('#kidWeek [data-kweek="1"]')
        kp.wait_for_timeout(600)
        k_open(e["id"], "2026-12-09")
        assert kp.input_value("#kDate") == "2026-12-09", kp.input_value("#kDate")
        kp.fill("#kMemo", "육아 다일 새 메모")
        kp.click("#kSave")
        kp.wait_for_timeout(400)
        choose_all(kp)
        e = k_by_id(K2["id"])
        report["k2_series"] = {"date": e["date"], "endDate": e.get("endDate"), "memo": e["memo"]}
        assert e["date"] == "2026-12-02" and e["endDate"] == "2026-12-03", (e["date"], e.get("endDate"))
        assert e["memo"] == "육아 다일 새 메모", e["memo"]
        kp.screenshot(path=str(OUT / "10-kid-multiday-after-all.png"))
    step("k2_multiday_span_kept", k2_create_and_edit)

    # ---------------------------------------------------------------- K3 완료 표시(doneDates) 보존
    def k3_done_kept():
        k_goto_week_of("2026-12-04")
        k_open("kdone", "2026-12-04")
        kp.fill("#kMemo", "완료 유지 확인")
        kp.click("#kSave")
        kp.wait_for_timeout(400)
        choose_all(kp)
        e = k_by_id("kdone")
        report["k3"] = {"date": e["date"], "doneDates": e.get("doneDates"), "memo": e["memo"]}
        assert e["date"] == "2026-12-02", e["date"]
        assert e.get("doneDates") == ["2026-12-04"], e.get("doneDates")
        assert e["memo"] == "완료 유지 확인", e["memo"]
    step("k3_done_dates_kept", k3_done_kept)

    kctx.close()
    browser.close()

report["console_errors"] = errors
report["failures"] = failures
(OUT / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
print("\n콘솔 오류:", len(errors))
for e in errors:
    print("  ", e)
if failures:
    print("\n실패 %d건" % len(failures))
    sys.exit(1)
print("\n전부 통과 — 스크린샷:", OUT)
