"""
내 캘린더 — 하교 가로선 주간 규칙 범위(기간 지정 / 이 주간만 / 이 주간 및 향후 / 모든 주 / 취소) 검증 (Playwright)
==========================================================================================
v2.3.4: 적용 범위는 시간 설정 창(#ttModal) 안에서 고릅니다(기본 '기간 지정', 기간 자체는 test/tt_ranges.py).
기본은 매주 이어지는 반복 규칙(base)이고, 주간마다 예외(overrides)·향후 변경(fromWeeks)을 둡니다.
표시 값: overrides[weekKey] → ranges(덮는 것 중 최신) → fromWeeks 중 from<=weekKey 가장 최근 → base

A. A주에서 '이 주간만' 수정 → A주만 바뀌고 A-1주·A+1주는 그대로
B. B주에서 '이 주간 및 향후 일정' 수정 → B주·B+1주는 바뀌고 B-1주는 그대로(앞선 A주 예외도 유지)
C. C주에서 '모든 일정' 수정 → 모든 주간(이전 주 포함)에 반영, 예외·향후 변경은 비워짐
   취소 → 아무 변화 없음(저장 시각·규칙 그대로)
D. 삭제(비우기 저장): '이 주간만'은 그 주만 숨김 · '이 주간 및 향후'는 그 주부터 숨김 · '모든 일정'은 전부 숨김
E. 새로고침 뒤 유지 · 1학기 기본값으로 되살리기 · 콘솔 오류 0건

실행:  python3 test/tt_scope.py
       배포본 검증: PCAL_BASE=https://.../index.html python3 test/tt_scope.py
결과·스크린샷: 기본 verification/2026-12-24-tt-scope/ , PCAL_OUT 로 위치 변경
"""
import datetime as dt
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8795"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-tt-scope"))
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PCAL_BASE") or f"http://127.0.0.1:{PORT}/index.html"   # 배포본 검증: PCAL_BASE=...
FAILS = []
report = {}

SEED_JS = """
try{
  if(!localStorage.getItem('__pcal_scope_seeded')){
    localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
    localStorage.setItem('pcal.kids.events.v1', '[]');
    localStorage.setItem('pcal.tab.v1','kidWeek');
    localStorage.setItem('__pcal_scope_seeded','1');
  }
  localStorage.setItem('pcal_demo_purged_v1','1');
}catch(e){}
"""


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)[:260]))


def go_week(page, off):
    """현재 주(0)에서 off주만큼 이동해 그 주 월요일 키를 돌려줍니다."""
    page.click('#kidWeek [data-kweek="0"]')
    page.wait_for_timeout(200)
    step = 1 if off > 0 else -1
    for _ in range(abs(off)):
        page.click('#kidWeek [data-kweek="%d"]' % step)
        page.wait_for_timeout(130)
    page.wait_for_timeout(200)
    return page.get_attribute("#kidWeek .kwbody", "data-week")


def labels(page, day):
    return page.evaluate(
        """(day)=>{const d=document.querySelector('#kidWeek .ktto-d[data-ttd="'+day+'"]');
            return d?[...d.querySelectorAll('.ktto-hd')].map(x=>x.textContent.trim()):null;}""",
        day,
    )


def line_count(page):
    return page.locator("#kidWeek .ktto-h").count()


def rules(page):
    return page.evaluate("()=>JSON.parse(localStorage.getItem('pcal.prefs')||'{}').ttRules||null")


def open_modal(page):
    page.click("#ttCompare [data-ttsettings]")
    page.wait_for_timeout(350)
    assert page.locator("#ttModal").is_visible(), "시간 설정 창이 열리지 않았습니다"


def fill(page, changes):
    for (day, who), val in changes.items():
        page.fill('#ttmRows input[data-ttday="%s"][data-ttwho="%s"]' % (day, who), val)


def save_with_scope(page, scope):
    page.click('#ttmScopes [data-ttmscope="%s"]' % scope)
    page.wait_for_timeout(150)
    page.click("#ttmSave")
    page.wait_for_timeout(500)


def scope_label(page):
    return page.evaluate(
        """()=>{const b=document.querySelector('#ttmScopes [aria-pressed=\"true\"]'); return b?b.textContent.trim():null;}""")


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                              timezone_id="Asia/Seoul")
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    # 하교 가로선 ON
    if page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") != "true":
        page.click("#ttCompare .ttc-toggle")
        page.wait_for_timeout(500)
    assert page.locator("#kidWeek .ktto").count() == 1

    W0 = go_week(page, 0)
    check("기본 규칙: 모든 주가 확정 시각(월 12:40/13:40)", labels(page, "mon") == ["12:40", "13:40"], labels(page, "mon"))
    check("기본 규칙: 화 13:40/14:30 · 수 13:40/13:40",
          labels(page, "tue") == ["13:40", "14:30"] and labels(page, "wed") == ["13:40", "13:40"],
          (labels(page, "tue"), labels(page, "wed")))
    r0 = rules(page)
    check("처음 규칙 구조(base/fromWeeks/overrides)",
          isinstance(r0, dict) and r0.get("base") and r0.get("fromWeeks") == [] and r0.get("overrides") == {}, r0)

    # ================================================================ A. A주 = W0 - 1 : '이 주간만'
    keyA = go_week(page, -1)
    check("A주 기준값 월 12:40/13:40", labels(page, "mon") == ["12:40", "13:40"], labels(page, "mon"))
    open_modal(page)
    friA = (dt.date.fromisoformat(keyA) + dt.timedelta(days=4)).isoformat()
    check("모달 기본 적용 범위는 '기간 지정' · 날짜는 이 주 월~금",
          scope_label(page) == "기간 지정" and page.input_value("#ttmStart") == keyA
          and page.input_value("#ttmEnd") == friA,
          (scope_label(page), page.input_value("#ttmStart"), page.input_value("#ttmEnd")))
    fill(page, {("mon", "h"): "12:30", ("mon", "d"): "13:30"})
    page.screenshot(path=str(OUT / "01-A-edit-modal.png"))
    labels_scope = [b.inner_text().strip() for b in page.locator("#ttmScopes button").all()]
    check("적용 범위 선택 4개(기간 지정·이 주간만·이 주간 및 향후·모든 주)",
          labels_scope == ["기간 지정", "이 주간만", "이 주간 및 향후", "모든 주"], labels_scope)
    page.click('#ttmScopes [data-ttmscope="week"]')
    page.wait_for_timeout(150)
    page.screenshot(path=str(OUT / "02-scope-week.png"))
    page.click("#ttmSave")
    page.wait_for_timeout(500)
    check("A주: 이 주간만 → A주 월 12:30/13:30", labels(page, "mon") == ["12:30", "13:30"], labels(page, "mon"))
    rA = rules(page)
    check("A주: overrides[A]에만 저장", keyA in rA["overrides"] and rA["overrides"][keyA].get("days", {}).get("mon") == {"h": "12:30", "d": "13:30"}
          and rA["base"]["mon"] == {"h": "12:40", "d": "13:40"} and rA["fromWeeks"] == [], rA)
    page.screenshot(path=str(OUT / "03-A-week-only.png"))
    keyAprev = go_week(page, -2)
    check("A-1주는 그대로(월 12:40/13:40)", labels(page, "mon") == ["12:40", "13:40"], labels(page, "mon"))
    go_week(page, 0)
    check("A+1주(W0)도 그대로(월 12:40/13:40)", labels(page, "mon") == ["12:40", "13:40"], labels(page, "mon"))
    go_week(page, -1)
    check("다시 A주 가면 예외 유지(12:30/13:30)", labels(page, "mon") == ["12:30", "13:30"], labels(page, "mon"))

    # ================================================================ B. B주 = W0 + 1 : '이 주간 및 향후 일정'
    keyB = go_week(page, 1)
    check("B주 기준 화 13:40/14:30", labels(page, "tue") == ["13:40", "14:30"], labels(page, "tue"))
    open_modal(page)
    fill(page, {("tue", "d"): "14:00"})
    save_with_scope(page, "future")
    check("B주: 이 주간 및 향후 → B주 화 13:40/14:00", labels(page, "tue") == ["13:40", "14:00"], labels(page, "tue"))
    rB = rules(page)
    check("B주: fromWeeks에 from=B 저장",
          any(f.get("from") == keyB and f.get("days", {}).get("tue", {}).get("d") == "14:00" for f in rB["fromWeeks"]), rB)
    keyBnext = go_week(page, 2)
    check("B+1주도 바뀜(화 13:40/14:00)", labels(page, "tue") == ["13:40", "14:00"], labels(page, "tue"))
    go_week(page, 0)
    check("B-1주(W0)는 그대로(화 14:30)", labels(page, "tue") == ["13:40", "14:30"], labels(page, "tue"))
    go_week(page, -1)
    check("B보다 앞선 A주도 그대로(화 14:30·월 예외 12:30 유지)",
          labels(page, "tue") == ["13:40", "14:30"] and labels(page, "mon") == ["12:30", "13:30"],
          (labels(page, "tue"), labels(page, "mon")))
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    go_week(page, 1)
    check("새로고침 뒤에도 B주·B+1주 향후 규칙 유지", labels(page, "tue") == ["13:40", "14:00"], labels(page, "tue"))
    go_week(page, 2)
    check("새로고침 뒤 B+1주도 유지", labels(page, "tue") == ["13:40", "14:00"], labels(page, "tue"))

    # ================================================================ C. C주 = W0 + 2 : '모든 일정'
    keyC = go_week(page, 2)
    check("C주 기준 수 13:40/13:40", labels(page, "wed") == ["13:40", "13:40"], labels(page, "wed"))
    open_modal(page)
    fill(page, {("wed", "h"): "13:00"})
    save_with_scope(page, "all")
    check("C주: 모든 일정 → C주 수 13:00/13:40", labels(page, "wed") == ["13:00", "13:40"], labels(page, "wed"))
    rC = rules(page)
    check("모든 일정: base 교체·fromWeeks/overrides 비움 (C주에 보이던 값 그대로 화 14:00 포함)",
          rC["base"]["wed"] == {"h": "13:00", "d": "13:40"} and rC["base"]["tue"] == {"h": "13:40", "d": "14:00"}
          and rC["fromWeeks"] == [] and rC["overrides"] == {}, rC)
    go_week(page, 1)
    check("모든 일정 → B주도 C주에 입력한 값 그대로(수 13:00/13:40·화 13:40/14:00)",
          labels(page, "wed") == ["13:00", "13:40"] and labels(page, "tue") == ["13:40", "14:00"],
          (labels(page, "wed"), labels(page, "tue")))
    go_week(page, -1)
    check("모든 일정 → A주도 수 13:00 · 월 예외 사라져 12:40/13:40",
          labels(page, "wed") == ["13:00", "13:40"] and labels(page, "mon") == ["12:40", "13:40"],
          (labels(page, "wed"), labels(page, "mon")))
    go_week(page, -2)
    check("모든 일정 → A-1주까지 수 13:00", labels(page, "wed") == ["13:00", "13:40"], labels(page, "wed"))
    page.screenshot(path=str(OUT / "04-C-all-weeks.png"))

    # ================================================================ 취소 — 아무 변화 없음
    go_week(page, 2)
    before = page.evaluate("()=>localStorage.getItem('pcal.prefs')")
    open_modal(page)
    fill(page, {("fri", "h"): "11:11"})
    page.click('#ttmScopes [data-ttmscope="week"]')
    page.wait_for_timeout(150)
    page.click("#ttmCancel")
    page.wait_for_timeout(300)
    check("취소 → 설정 창 닫힘·규칙 그대로",
          page.locator("#ttModal").is_hidden()
          and page.evaluate("()=>localStorage.getItem('pcal.prefs')") == before)
    check("취소 뒤 금요일 그대로 12:40/13:40", labels(page, "fri") == ["12:40", "13:40"], labels(page, "fri"))

    # ================================================================ D. 삭제(비우기 저장) 범위
    # ① 이 주간만 삭제 — C주만 숨김
    open_modal(page)
    page.click("#ttmClear")
    save_with_scope(page, "week")
    check("비우고 저장 → 안내 토스트", "지웠" in page.inner_text("#toast"), page.inner_text("#toast"))
    check("C주만 삭제 → C주 가로선 0", line_count(page) == 0, line_count(page))
    check("C주 삭제는 {deleted:true} 마스킹", rules(page)["overrides"].get(keyC) == {"deleted": True}, rules(page)["overrides"])
    go_week(page, 1)
    check("B주는 남아 있음(수 13:00/13:40)", labels(page, "wed") == ["13:00", "13:40"], labels(page, "wed"))
    # ② 이 주간 및 향후 삭제 — D주(W0+3)부터 숨김
    keyD = go_week(page, 3)
    check("D주는 아직 보임", line_count(page) > 0, line_count(page))
    open_modal(page)
    page.click("#ttmClear")
    save_with_scope(page, "future")
    check("D주: 이 주간 및 향후 삭제 → D주 가로선 0", line_count(page) == 0, line_count(page))
    rD = rules(page)
    check("fromWeeks에 deleted:true from=D",
          any(f.get("from") == keyD and f.get("deleted") is True for f in rD["fromWeeks"]), rD["fromWeeks"])
    go_week(page, 4)
    check("D+1주도 숨김", line_count(page) == 0, line_count(page))
    go_week(page, 2)
    check("앞서 '이 주간만' 삭제한 C주도 숨김 유지", line_count(page) == 0, line_count(page))
    go_week(page, 1)
    check("D보다 앞선 B주는 보임", line_count(page) > 0, line_count(page))
    go_week(page, 0)
    check("W0도 보임", line_count(page) > 0, line_count(page))
    # ③ 모든 주 삭제 — 전 주간 숨김
    go_week(page, 4)
    open_modal(page)
    check("D+1주 모달은 비어 있음", page.evaluate("()=>[...document.querySelectorAll('#ttmRows input')].every(i=>i.value==='')"))
    save_with_scope(page, "all")
    check("모든 주 삭제 → D+1주 가로선 0", line_count(page) == 0, line_count(page))
    rE = rules(page)
    check("모든 주 삭제 → base null·fromWeeks/overrides/ranges 비움",
          rE["base"] is None and rE["fromWeeks"] == [] and rE["overrides"] == {} and rE.get("ranges") == [], rE)
    for off in (0, 1, -1, -2):
        go_week(page, off)
        check(f"모든 주 삭제 → {off:+d}주도 숨김", line_count(page) == 0, line_count(page))
    page.screenshot(path=str(OUT / "06-all-deleted.png"))

    # ================================================================ E. 새로고침 유지 + 되살리기
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    check("새로고침 뒤에도 전부 숨김 유지(ON 상태)", page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "true"
          and line_count(page) == 0, line_count(page))
    open_modal(page)
    check("모두 지운 뒤 모달 칸 비어 있음", page.evaluate("()=>[...document.querySelectorAll('#ttmRows input')].every(i=>i.value==='')"))
    page.click('#ttModal [data-ttpreset="1"]')
    page.wait_for_timeout(150)
    save_with_scope(page, "all")
    check("1학기 기본값 + 모든 주 → 되살아남(월 12:40/13:40)", labels(page, "mon") == ["12:40", "13:40"], labels(page, "mon"))
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    check("새로고침 뒤 되살린 규칙 유지", labels(page, "mon") == ["12:40", "13:40"] and labels(page, "tue") == ["13:40", "14:30"],
          (labels(page, "mon"), labels(page, "tue")))
    page.screenshot(path=str(OUT / "07-restored.png"))

    check("콘솔 오류 0건", len(errors) == 0, errors[:4])
    report["errors"] = errors[:4]
    ctx.close()
    browser.close()

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
raise SystemExit(1 if FAILS else 0)
