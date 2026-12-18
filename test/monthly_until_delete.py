"""
내 캘린더 — 매월 반복 UNTIL 경계 버그 · '이 일정부터' 삭제 검증 (Playwright)
========================================================================
버그: 매월 반복(예: 21일 시작)을 2027-01-21 회차에서 '이 일정 및 향후'로 삭제하면
      UNTIL=20270120 이 붙지만, ruleDates() 의 MONTHLY 분기가 mStart(1일)만 보고
      d(21일)>=hard 를 확인하지 않아 2027-01-21 회차가 달력에 그대로 남았습니다.
검증:
  A. 2026-10-21 시작 · UNTIL=20270120 매월 반복은 2026-12-21 에는 보이고
     2027-01-21 에는 보이지 않는다(그리고 팝오버 규칙 문구는 2027-01-20까지).
  B. 계속(UNTIL 없음) 매월 반복을 2027-01-21 회차에서 삭제 → '이 일정 및 향후 일정':
     ① 2027-01-21 칩이 즉시 사라지고 ② 저장된 rrule 이 FREQ=MONTHLY;UNTIL=20270120 이 되며
     ③ 새로 열어(재렌더)도 사라진 상태가 유지되고 2026-12-21 회차는 남는다.
  C. 육아 반복(kExpand)도 UNTIL 경계를 지킨다: UNTIL 있는 monthly 는 1월에 없음, 계속은 1월에 있음.
  D. 휴대폰 390x844: 월간 보기 정상 렌더·가로 넘침 없음·콘솔 오류 0건.

실행:  python3 test/monthly_until_delete.py
       배포본 검증: PCAL_BASE=https://.../index.html python3 test/monthly_until_delete.py
       PCAL_SHOT=/path/shot.png 를 주면 ①~② 뒤 2027-01 화면을 그 경로에 저장합니다.
스크린샷·결과: 기본 verification/2026-12-18-monthly-until/ , PCAL_OUT 로 위치 변경
"""
import functools, http.server, json, os, pathlib, socketserver, sys, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8794"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-18-monthly-until"))
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PCAL_BASE") or f"http://127.0.0.1:{PORT}/index.html"   # 배포본 검증: PCAL_BASE=...
SHOT = os.environ.get("PCAL_SHOT") or ""


def url_for(day):
    """?d=YYYY-MM-DD 로 그 날이 속한 달을 바로 엽니다."""
    root = BASE.split("?")[0].split("#")[0]
    return root + "?d=" + day


CALS = [
    {"id": "personal", "name": "개인", "color": "#039be5", "visible": True, "order": 0},
    {"id": "family", "name": "가족", "color": "#33b679", "visible": True, "order": 1},
]
KIDS = [
    {"id": "kid1", "name": "아이 1", "color": "#3B82F6", "updatedAt": ""},
]


def cal_ev(eid, title, start, rrule, repeat="monthly"):
    return {
        "id": eid, "title": title, "start": start, "end": start, "allDay": True,
        "repeat": repeat, "rrule": rrule, "calId": "personal", "location": "", "memo": "",
        "color": "", "done": False, "doneDates": [], "exdates": [],
        "googleId": "", "googleSentAt": "", "updatedAt": "2026-10-01T00:00:00.000Z",
    }


def kid_ev(eid, title, date, rrule):
    return {
        "id": eid, "title": title, "childIds": ["kid1"], "cat": "etc", "date": date,
        "endDate": "", "allDay": True, "start": "", "end": "", "place": "", "memo": "",
        "supplies": [], "rrule": rrule, "exdates": [],
        "createdAt": "2026-10-01T00:00:00.000Z", "updatedAt": "2026-10-01T00:00:00.000Z",
    }


SEED_CAL = [
    # A. 종료일(UNTIL=2027-01-20)이 있는 매월 반복 — 2027-01-21 이 나오면 안 됩니다.
    cal_ev("muntil", "매월 반복(종료일)", "2026-10-21", "FREQ=MONTHLY;UNTIL=20270120"),
]
SEED_KIDS = [
    # C. 육아 반복(kExpand) UNTIL 경계 대조군
    kid_ev("km_until", "육아 매월(종료일)", "2026-10-21", "FREQ=MONTHLY;UNTIL=20270120"),
    kid_ev("km_open", "육아 매월(계속)", "2026-10-21", "FREQ=MONTHLY"),
]


def seed(ctx, events):
    js = """
    try{
      if(!localStorage.getItem('__seeded')){
        localStorage.setItem('pcal.events.v1', %s);
        localStorage.setItem('pcal.cals.v1', %s);
        localStorage.setItem('pcal.kids.kids.v1', %s);
        localStorage.setItem('pcal.kids.events.v1', %s);
        localStorage.setItem('__seeded','1');
      }
      localStorage.setItem('pcal_demo_purged_v1','1');
    }catch(e){}
    """ % (
        json.dumps(json.dumps(events, ensure_ascii=False)),
        json.dumps(json.dumps(CALS, ensure_ascii=False)),
        json.dumps(json.dumps(KIDS, ensure_ascii=False)),
        json.dumps(json.dumps(SEED_KIDS, ensure_ascii=False)),
    )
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


with sync_playwright() as p:
    browser = p.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])

    # ================================================================ 데스크톱
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                              timezone_id="Asia/Seoul")
    seed(ctx, SEED_CAL)
    page = ctx.new_page()
    wire(page, "pc")
    page.goto(url_for("2026-12-15"), wait_until="load")
    page.wait_for_timeout(900)

    def cal_state():
        return json.loads(page.evaluate("localStorage.getItem('pcal.events.v1')"))

    def cal_by_id(eid):
        hit = [e for e in cal_state() if e.get("id") == eid]
        assert hit, "일정을 찾지 못했습니다: " + eid
        return hit[0]

    def chip_count(eid, day):
        return page.locator('#monthBody .chip[data-key="%s@%s"]' % (eid, day)).count()

    def month_header():
        return page.inner_text("#htitle").strip()

    def a_dec_visible():
        assert "2026" in month_header() and "12" in month_header(), month_header()
        assert chip_count("muntil", "2026-12-21") == 1, "2026-12-21 회차가 보이지 않습니다"
        page.screenshot(path=str(OUT / "01-until-dec-visible.png"))
    step("A1_until_dec_2026_21_visible", a_dec_visible)

    def a_pop_ruletext():
        page.click('#monthBody .chip[data-key="muntil@2026-12-21"]')
        page.wait_for_timeout(300)
        txt = page.inner_text("#popBody")
        report["a_pop_text"] = txt.replace("\n", " | ")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        assert "2027-01-20까지" in txt or "2027-01-20" in txt, "팝오버에 종료일이 없습니다: " + txt
    step("A2_until_popover_rule_text", a_pop_ruletext)

    def a_jan_hidden():
        page.click("#nextBtn")
        page.wait_for_timeout(600)
        assert "2027" in month_header() and "1" in month_header(), month_header()
        n = chip_count("muntil", "2027-01-21")
        total = page.locator('#monthBody .chip[data-key^="muntil@"]').count()
        report["a_jan"] = {"header": month_header(), "muntil_2027_01_21": n, "muntil_chips_in_view": total}
        page.screenshot(path=str(OUT / "02-until-jan-hidden.png"))
        assert n == 0, "UNTIL=20270120 인데 2027-01-21 회차가 달력에 남아 있습니다 (%d개)" % n
        assert total == 0, "2027-01 화면에 muntil 회차가 남아 있습니다: %d개" % total
    step("A3_until_jan_2027_21_hidden", a_jan_hidden)

    # ---------------------------------------------------------------- B. 계속 매월 → 1/21 에서 '이 일정부터' 삭제
    B = {}

    def b_create_unbounded():
        page.click("#prevBtn")          # 2026-12
        page.wait_for_timeout(500)
        assert "2026" in month_header() and "12" in month_header(), month_header()
        page.click("#createBtn")
        page.wait_for_timeout(400)
        page.fill("#mTitle", "매월 반복 일정")
        page.fill("#mStartDate", "2026-12-21")
        page.wait_for_timeout(150)
        page.select_option("#mRepeat", "monthly")
        page.wait_for_timeout(300)
        hint = page.inner_text("#mRepeatHint")
        report["b_create_hint"] = hint
        assert "매월" in hint and "FREQ=MONTHLY" in hint, "매월 반복 힌트가 이상합니다: " + hint
        page.click("#mSave")
        page.wait_for_timeout(700)
        hits = [e for e in cal_state() if e.get("title") == "매월 반복 일정"]
        assert len(hits) == 1, hits
        e = hits[0]
        B["id"] = e["id"]
        report["b_created"] = {"id": e["id"], "start": e["start"], "rrule": e["rrule"], "repeat": e["repeat"]}
        assert e["start"].startswith("2026-12-21"), e["start"]
        assert e["rrule"] == "FREQ=MONTHLY", e["rrule"]
        assert chip_count(e["id"], "2026-12-21") == 1, "계속 매월 12/21 회차가 없습니다"
        assert chip_count("muntil", "2026-12-21") == 1, "종료일 있는 반복의 12/21 회차가 없습니다"
    step("B1_create_unbounded_monthly", b_create_unbounded)

    def b_delete_following():
        eid = B["id"]
        page.click("#nextBtn")          # 2027-01
        page.wait_for_timeout(600)
        assert "2027" in month_header() and "1" in month_header(), month_header()
        assert chip_count(eid, "2027-01-21") == 1, "삭제 전 2027-01-21 회차가 보이지 않습니다"
        page.click('#monthBody .chip[data-key="%s@2027-01-21"]' % eid)
        page.wait_for_timeout(300)
        assert page.is_visible("#pop"), "상세 팝오버가 열리지 않았습니다"
        assert "매월" in page.inner_text("#popBody"), page.inner_text("#popBody")
        page.click("#popDel")
        page.wait_for_timeout(350)
        assert page.is_visible("#scope"), "삭제 범위 창이 뜨지 않았습니다"
        page.click('#scopeFoot [data-scope="following"]')
        page.wait_for_timeout(700)
        e = cal_by_id(eid)
        report["b_after_delete"] = {"rrule": e["rrule"], "repeat": e["repeat"],
                                    "chip_2027_01_21": chip_count(eid, "2027-01-21")}
        assert e["rrule"] == "FREQ=MONTHLY;UNTIL=20270120", e["rrule"]
        assert chip_count(eid, "2027-01-21") == 0, "삭제 직후 2027-01-21 회차가 그대로 남아 있습니다"
        page.screenshot(path=str(OUT / "03-after-delete-jan.png"))
        if SHOT:
            pathlib.Path(SHOT).parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=SHOT)
            report["shot"] = SHOT
    step("B2_delete_following_removes_2027_01_21", b_delete_following)

    def b_feb_gone():
        eid = B["id"]
        page.click("#nextBtn")          # 2027-02
        page.wait_for_timeout(600)
        assert "2027" in month_header() and "2" in month_header(), month_header()
        assert chip_count(eid, "2027-02-21") == 0, "UNTIL 이후인 2027-02-21 회차가 남아 있습니다"
    step("B3_after_until_feb_2027_absent", b_feb_gone)

    def b_persist_after_reload():
        eid = B["id"]
        page.goto(url_for("2027-01-15"), wait_until="load")
        page.wait_for_timeout(900)
        assert "2027" in month_header() and "1" in month_header(), month_header()
        assert chip_count(eid, "2027-01-21") == 0, "재렌더 후 2027-01-21 회차가 되살아났습니다"
        assert chip_count("muntil", "2027-01-21") == 0, "재렌더 후 UNTIL 반복의 2027-01-21 이 나타났습니다"
        page.screenshot(path=str(OUT / "04-reloaded-jan.png"))
        page.goto(url_for("2026-12-15"), wait_until="load")
        page.wait_for_timeout(900)
        assert chip_count(eid, "2026-12-21") == 1, "삭제 후 2026-12-21 회차가 사라졌습니다"
        assert chip_count("muntil", "2026-12-21") == 1, "2026-12-21 회차가 사라졌습니다"
        page.click('#monthBody .chip[data-key="%s@2026-12-21"]' % eid)
        page.wait_for_timeout(300)
        txt = page.inner_text("#popBody")
        report["b_kept_pop"] = txt.replace("\n", " | ")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        assert "2027-01-20까지" in txt or "2027-01-20" in txt, "남은 시리즈 규칙 문구에 종료일이 없습니다: " + txt
    step("B4_persists_after_reload_and_dec_kept", b_persist_after_reload)

    # ---------------------------------------------------------------- C. 육아 kExpand UNTIL 경계
    def c_kids_expand():
        page.click('.cal-check[data-togglekids="1"]')   # 달력에 육아 일정 함께 보기
        page.wait_for_timeout(500)
        dec_until = page.locator('#monthBody .chip[data-key="kid:km_until@2026-12-21"]').count()
        assert dec_until == 1, "육아 UNTIL 반복의 2026-12-21 이 달력에 보이지 않습니다"
        page.goto(url_for("2027-01-15"), wait_until="load")
        page.wait_for_timeout(900)
        res = {
            "until_dec": dec_until,
            "until_jan": page.locator('#monthBody .chip[data-key="kid:km_until@2027-01-21"]').count(),
            "open_jan": page.locator('#monthBody .chip[data-key="kid:km_open@2027-01-21"]').count(),
        }
        report["c_kids_expand"] = res
        assert res["until_jan"] == 0, "kExpand UNTIL 있는 monthly 가 1월에 나왔습니다"
        assert res["open_jan"] == 1, "kExpand 계속 monthly 가 1월에 나오지 않았습니다"
    step("C_kids_kExpand_until_boundary", c_kids_expand)

    ctx.close()

    # ================================================================ 휴대폰 390x844
    mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                               is_mobile=True, has_touch=True, locale="ko-KR", timezone_id="Asia/Seoul")
    seed(mctx, SEED_CAL + [cal_ev("mopen", "매월 반복(계속)", "2026-10-21", "FREQ=MONTHLY")])
    mp = mctx.new_page()
    wire(mp, "mobile")
    mp.goto(url_for("2027-01-15"), wait_until="load")
    mp.wait_for_timeout(900)

    def mobile_render():
        assert mp.locator("#monthBody").is_visible(), "휴대폰 월간 보기가 보이지 않습니다"
        hdr = mp.inner_text("#htitle").strip()
        n_until = mp.locator('#monthBody .chip[data-key="muntil@2027-01-21"]').count()
        n_open = mp.locator('#monthBody .chip[data-key="mopen@2027-01-21"]').count()
        sw = mp.evaluate("document.documentElement.scrollWidth")
        iw = mp.evaluate("window.innerWidth")
        report["mobile"] = {"header": hdr, "muntil_2027_01_21": n_until, "mopen_2027_01_21": n_open,
                            "scrollWidth": sw, "innerWidth": iw}
        mp.screenshot(path=str(OUT / "05-mobile-jan-2027.png"))
        assert "2027" in hdr and "1" in hdr, hdr
        assert n_until == 0, "휴대폰에서 UNTIL 지난 2027-01-21 회차가 보입니다"
        assert n_open == 1, "휴대폰에서 계속 매월 2027-01-21 회차가 보이지 않습니다"
        assert sw <= iw + 1, "휴대폰 가로 넘침: scrollWidth %s > innerWidth %s" % (sw, iw)
    step("D_mobile_390x844_render", mobile_render)
    mctx.close()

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
