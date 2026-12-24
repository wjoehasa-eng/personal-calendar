"""
내 캘린더 — 방과후·돌봄 선택 주간 범위(이 주간만 / 이 주간 및 향후 일정 / 모든 일정 / 취소) 검증 (Playwright)
=====================================================================================================
v2.3.3: 방과후 드롭다운(ttAftRules = base / fromWeeks / overrides)이 하교 가로선(ttRules)과 같은
범위 구조로 동작하는지 검증합니다. 표시 값: overrides[weekKey] → fromWeeks(from<=weekKey 최신) → base

A. A주(W0-1)에서 월 '돌봄교실' → '이 주간만' : A주만 바뀌고 A-1주·W0주는 그대로 · 요약 칩·블록도 그 주 기준
B. B주(W0+1)에서 화 '초1,2 맞춤형' → '이 주간 및 향후 일정' : B주·B+1주 바뀌고 B-1주(W0)는 그대로
C. C주(W0+2)에서 수 '방송댄스' → '모든 일정' : 모든 주간 반영, 예외·향후 변경 비워짐
D. 취소 : 범위 창만 닫히고 드롭다운 표시가 원래 값으로 돌아오며 저장값·저장 시각 그대로
E. 선택 안 함(삭제) : '이 주간만'(그 주만 지움) · '이 주간 및 향후'(그 주부터 지움) · '모든 일정'(전부 지움)
F. 새로고침 뒤 유지 · 예전 전역 ttAft → ttAftRules.base 마이그레이션(하위 호환)
G. 폰 412×915 · 390×844 : 좁은 칸 '돌봄교실' 시간 라벨(12:40~17:00)이 잘리지 않음(넘침 0) · 콘솔 오류 0건

실행:  python3 test/tt_aft_scope.py
       배포본 검증: PCAL_BASE=https://.../index.html python3 test/tt_aft_scope.py
결과·스크린샷: 기본 verification/2026-12-24-tt-aft-scope/ , PCAL_OUT 로 위치 변경
"""
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8794"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-tt-aft-scope"))
OUT.mkdir(parents=True, exist_ok=True)


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright

BASE = os.environ.get("PCAL_BASE") or f"http://127.0.0.1:{PORT}/index.html"
FAILS = []
report = {}

SEED_JS = """
try{
  if(!localStorage.getItem('__pcal_aft_seeded')){
    localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
    localStorage.setItem('pcal.kids.events.v1', '[]');
    localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
    localStorage.setItem('pcal.events.v1', '[]');
    localStorage.setItem('pcal.prefs', JSON.stringify({weekStart:0, ttCompare:true, ttTerm:'1',
      ttUpdatedAt:'2026-12-20T00:00:00.000Z', ttRules:null, ttRulesUpdatedAt:'', ttAft:null}));
    localStorage.setItem('pcal.tab.v1','kidWeek');
    localStorage.setItem('__pcal_aft_seeded','1');
  }
  localStorage.setItem('pcal_demo_purged_v1','1');
  try{ localStorage.removeItem('pcal.fb.v1'); localStorage.removeItem('pcal.url'); }catch(e){}
}catch(e){}
"""

# 예전 구조(전역 ttAft)만 있는 기기 — base로 안전하게 옮겨져야 합니다.
LEGACY_SEED_JS = """
try{
  localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
  localStorage.setItem('pcal.kids.events.v1', '[]');
  localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
  localStorage.setItem('pcal.events.v1', '[]');
  localStorage.setItem('pcal.prefs', JSON.stringify({weekStart:0, ttCompare:true, ttTerm:'1',
    ttUpdatedAt:'2026-12-20T00:00:00.000Z', ttRules:null, ttRulesUpdatedAt:'',
    ttAft:{mon:'dol', tue:'tue-nori', wed:'', thu:'', fri:''}}));
  localStorage.setItem('pcal.tab.v1','kidWeek');
  localStorage.setItem('pcal_demo_purged_v1','1');
  try{ localStorage.removeItem('pcal.fb.v1'); localStorage.removeItem('pcal.url'); }catch(e){}
}catch(e){}
"""


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)[:260]))


def go_week(page, off):
    page.click('#kidWeek [data-kweek="0"]')
    page.wait_for_timeout(200)
    step = 1 if off > 0 else -1
    for _ in range(abs(off)):
        page.click('#kidWeek [data-kweek="%d"]' % step)
        page.wait_for_timeout(140)
    page.wait_for_timeout(220)
    return page.get_attribute("#kidWeek .kwbody", "data-week")


def sels(page):
    return page.evaluate(
        "()=>{const o={}; document.querySelectorAll('#kidWeek select[data-kaftday]').forEach(s=>{o[s.dataset.kaftday]=s.value;}); return o;}")


def blocks(page):
    return page.evaluate(
        """()=>[...document.querySelectorAll('#kidWeek .kaftb')].map(x=>{
            const col=x.closest('.kcol[data-kcol]');
            return {cls:x.className, name:x.querySelector('b').textContent, time:x.querySelector('span').textContent.trim(),
              col:col?col.dataset.kcol:null, h:Math.round(x.getBoundingClientRect().height)};})""")


def chips(page):
    el = page.locator("#kidWeek .kw-aftsum")
    return el.inner_text().strip() if el.count() else ""


def rules(page):
    return page.evaluate("()=>{const p=JSON.parse(localStorage.getItem('pcal.prefs')||'{}'); return {r:p.ttAftRules||null, ts:p.ttAftRulesUpdatedAt||'', legacy:p.ttAft||null};}")


def pick(page, day, val, scope=None):
    """드롭다운 선택 → 범위 창 확인(버튼 4개) → scope 클릭. scope=None이면 창만 띄워 둡니다."""
    page.locator('#kidWeek select[data-kaftday="%s"]' % day).select_option(val)
    page.wait_for_timeout(320)
    assert page.locator("#scope").is_visible(), "방과후 선택 범위 창이 뜨지 않았습니다"
    labels = [b.inner_text().strip() for b in page.locator("#scopeFoot button").all()]
    if scope:
        page.click('#scopeFoot [data-ttscope="%s"]' % scope)
        page.wait_for_timeout(480)
    return labels


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    if page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") != "true":
        page.click("#ttCompare .ttc-toggle")
        page.wait_for_timeout(500)
    assert page.locator("#kidWeek .kw-aft").count() == 1

    W0 = go_week(page, 0)
    check("처음엔 방과후 선택 모두 '선택 안 함'", all(v == "" for v in sels(page).values()), sels(page))

    # ================================================================ A. A주 = W0-1 : 월 돌봄교실 · '이 주간만'
    keyA = go_week(page, -1)
    check("A주 기준값 비어 있음", sels(page).get("mon") == "" and blocks(page) == [], (sels(page), blocks(page)))
    labels4 = pick(page, "mon", "dol", "week")
    check("범위 창 버튼 5개(기간 지정/이 주간만/이 주간 및 향후 일정/모든 일정/취소)",
          labels4 == ["기간 지정", "이 주간만", "이 주간 및 향후 일정", "모든 일정", "취소"], labels4)
    check("A주: 월 돌봄교실 → 드롭다운 dol", sels(page).get("mon") == "dol", sels(page))
    bl = blocks(page)
    check("A주: 돌봄교실 블록 1개(12:40~17:00)", len(bl) == 1 and bl[0]["name"] == "돌봄교실" and bl[0]["time"] == "12:40~17:00", bl)
    check("A주: 요약 칩 '월 돌봄교실 · 12:40~17:00'", "월" in chips(page) and "돌봄교실" in chips(page) and "12:40~17:00" in chips(page), chips(page))
    rA = rules(page)
    check("A주: overrides[A].days.mon=dol · base는 비어 있음 · fromWeeks []",
          rA["r"] and keyA in rA["r"]["overrides"] and rA["r"]["overrides"][keyA].get("days", {}).get("mon") == "dol"
          and all(v == "" for v in (rA["r"]["base"] or {}).values()) and rA["r"]["fromWeeks"] == [] and rA["ts"], rA)
    page.screenshot(path=str(OUT / "01-A-week-only.png"))
    go_week(page, -2)
    check("A-1주는 그대로(선택 없음·블록 0·칩 없음)", sels(page).get("mon") == "" and blocks(page) == [] and chips(page) == "",
          (sels(page), blocks(page), chips(page)))
    go_week(page, 0)
    check("W0주도 그대로(선택 없음·블록 0)", sels(page).get("mon") == "" and blocks(page) == [], (sels(page), blocks(page)))
    go_week(page, -1)
    check("다시 A주 가면 예외 유지(월 dol)", sels(page).get("mon") == "dol" and len(blocks(page)) == 1, (sels(page), blocks(page)))
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    go_week(page, -1)
    check("새로고침 뒤 A주 예외 유지", sels(page).get("mon") == "dol" and len(blocks(page)) == 1, (sels(page), blocks(page)))

    # ================================================================ B. B주 = W0+1 : 화 맞춤형 · '이 주간 및 향후 일정'
    keyB = go_week(page, 1)
    check("B주 기준값 비어 있음", sels(page).get("tue") == "" and blocks(page) == [], (sels(page), blocks(page)))
    pick(page, "tue", "care", "future")
    check("B주: 화 초1,2 맞춤형 → 드롭다운 care", sels(page).get("tue") == "care", sels(page))
    bl = blocks(page)
    check("B주: 맞춤형 블록(하교 13:40부터 80분 → 15:00)", len(bl) == 1 and bl[0]["name"] == "초1,2 맞춤형" and bl[0]["time"] == "13:40~15:00", bl)
    check("B주: 요약 칩 '화 초1,2 맞춤형 · 80분 · 무료 · 13:40~15:00'",
          "화" in chips(page) and "초1,2 맞춤형" in chips(page) and "무료" in chips(page) and "13:40~15:00" in chips(page), chips(page))
    rB = rules(page)
    check("B주: fromWeeks에 from=B · days.tue=care 저장",
          any(f.get("from") == keyB and f.get("days", {}).get("tue") == "care" for f in rB["r"]["fromWeeks"]), rB["r"]["fromWeeks"])
    go_week(page, 2)
    check("B+1주도 화 맞춤형 유지", sels(page).get("tue") == "care" and any(b["name"] == "초1,2 맞춤형" for b in blocks(page)),
          (sels(page), blocks(page)))
    go_week(page, 0)
    check("B-1주(W0)는 그대로(화 선택 없음)", sels(page).get("tue") == "" and blocks(page) == [], (sels(page), blocks(page)))
    go_week(page, -1)
    check("B보다 앞선 A주도 그대로(월 dol만 · 화 없음)", sels(page).get("mon") == "dol" and sels(page).get("tue") == "" and len(blocks(page)) == 1,
          (sels(page), blocks(page)))

    # ================================================================ C. C주 = W0+2 : 수 방송댄스 · '모든 일정'
    keyC = go_week(page, 2)
    check("C주 기준: 화 맞춤형만 있음", sels(page).get("tue") == "care" and sels(page).get("wed") == "", sels(page))
    pick(page, "wed", "wed-dance", "all")
    check("C주: 수 방송댄스 → 드롭다운 wed-dance", sels(page).get("wed") == "wed-dance", sels(page))
    rC = rules(page)
    check("모든 일정: base에 tue=care·wed=wed-dance · fromWeeks/overrides 비움",
          rC["r"]["base"].get("tue") == "care" and rC["r"]["base"].get("wed") == "wed-dance"
          and rC["r"]["fromWeeks"] == [] and rC["r"]["overrides"] == {}, rC["r"])
    check("모든 일정: 옛 전역 ttAft에도 base가 비침(하위 호환)",
          isinstance(rC["legacy"], dict) and rC["legacy"].get("tue") == "care" and rC["legacy"].get("wed") == "wed-dance", rC["legacy"])
    go_week(page, 1)
    check("모든 일정 → B주도 화 맞춤형·수 방송댄스", sels(page).get("tue") == "care" and sels(page).get("wed") == "wed-dance", sels(page))
    go_week(page, -1)
    check("모든 일정 → A주도 수 방송댄스 · 월 예외 사라져 선택 없음",
          sels(page).get("wed") == "wed-dance" and sels(page).get("mon") == "", sels(page))
    page.screenshot(path=str(OUT / "02-C-all-weeks.png"))

    # ================================================================ D. 취소 — 드롭다운 원래 값 복원 · 저장 그대로
    before = page.evaluate("()=>localStorage.getItem('pcal.prefs')")
    labels4 = pick(page, "fri", "fri-art", None)
    check("취소 전 범위 창 버튼 5개", labels4 == ["기간 지정", "이 주간만", "이 주간 및 향후 일정", "모든 일정", "취소"], labels4)
    page.screenshot(path=str(OUT / "03-scope-dialog.png"))
    page.click('#scopeFoot [data-ttscope="cancel"]')
    page.wait_for_timeout(350)
    check("취소 → 범위 창 닫힘", page.locator("#scope").is_hidden())
    check("취소 → 드롭다운 금요일 표시가 원래 ''로 되돌아감", sels(page).get("fri") == "", sels(page))
    check("취소 → 저장값·저장 시각 그대로", page.evaluate("()=>localStorage.getItem('pcal.prefs')") == before)
    check("취소 → 금요일 블록·칩 없음", blocks(page) == [] if False else all(b["name"] != "창의미술" for b in blocks(page)), blocks(page))

    # ================================================================ E. 선택 안 함(삭제) 범위
    # ① 이 주간만: E주(W0+3)에서 수 선택 안 함 → E주만 수 사라지고 화는 남음
    keyE = go_week(page, 3)
    check("E주 기준: 화 맞춤형·수 방송댄스", sels(page).get("tue") == "care" and sels(page).get("wed") == "wed-dance", sels(page))
    labels4 = pick(page, "wed", "", "week")
    check("삭제 범위 창 버튼 5개", labels4 == ["기간 지정", "이 주간만", "이 주간 및 향후 일정", "모든 일정", "취소"], labels4)
    check("E주: 이 주간만 삭제 → 수 선택 없음·화는 남음", sels(page).get("wed") == "" and sels(page).get("tue") == "care", sels(page))
    bl = blocks(page)
    check("E주: 블록은 화 맞춤형 1개만", len(bl) == 1 and bl[0]["name"] == "초1,2 맞춤형", bl)
    rE = rules(page)
    check("E주: overrides[E].days = {tue:care} (수만 지운 것)",
          rE["r"]["overrides"].get(keyE, {}).get("days", {}).get("wed") == "" and rE["r"]["overrides"].get(keyE, {}).get("days", {}).get("tue") == "care", rE["r"])
    go_week(page, 4)
    check("E+1주는 수 방송댄스 그대로", sels(page).get("wed") == "wed-dance", sels(page))
    go_week(page, 0)
    check("W0주도 수 방송댄스 그대로", sels(page).get("wed") == "wed-dance", sels(page))
    # ② 이 주간 및 향후: E주에서 화까지 선택 안 함 → E주부터 모두 비움
    go_week(page, 3)
    pick(page, "tue", "", "future")
    check("E주: 이 주간 및 향후 삭제 → 화·수 모두 없음", sels(page).get("tue") == "" and sels(page).get("wed") == "" and blocks(page) == [],
          (sels(page), blocks(page)))
    rF = rules(page)
    check("fromWeeks에 from=E deleted:true · 이후 overrides 비움",
          any(f.get("from") == keyE and f.get("deleted") is True for f in rF["r"]["fromWeeks"])
          and all(k < keyE for k in rF["r"]["overrides"].keys()), rF["r"])
    go_week(page, 4)
    check("E+1주도 비어 있음", sels(page).get("tue") == "" and sels(page).get("wed") == "" and blocks(page) == [], (sels(page), blocks(page)))
    go_week(page, 1)
    check("E보다 앞선 B주는 그대로(화·수 유지)", sels(page).get("tue") == "care" and sels(page).get("wed") == "wed-dance", sels(page))
    # ③ 모든 일정: W0에서 화 선택 안 함 → base에 수만 남음, 그다음 수까지 지우면 base null
    go_week(page, 0)
    pick(page, "tue", "", "all")
    check("모든 일정(화 삭제) → base에 수만 남음, 모든 주 화 없음",
          rules(page)["r"]["base"].get("tue") == "" and rules(page)["r"]["base"].get("wed") == "wed-dance", rules(page)["r"])
    go_week(page, -1)
    check("모든 일정(화 삭제) → A주도 화 없음·수 있음", sels(page).get("tue") == "" and sels(page).get("wed") == "wed-dance", sels(page))
    pick(page, "wed", "", "all")
    rG = rules(page)
    check("모든 일정(수 삭제) → base null·fromWeeks/overrides 비움", rG["r"]["base"] is None and rG["r"]["fromWeeks"] == [] and rG["r"]["overrides"] == {}, rG["r"])
    for off in (0, 1, -1, 2):
        go_week(page, off)
        check(f"모든 일정 삭제 → {off:+d}주 모두 선택 없음·블록 0", all(v == "" for v in sels(page).values()) and blocks(page) == [],
              (sels(page), blocks(page)))
    page.screenshot(path=str(OUT / "04-all-cleared.png"))

    # ================================================================ F. 새로고침 유지
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    check("새로고침 뒤에도 모두 비어 있음 유지(하교 가로선 ON)",
          page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "true"
          and all(v == "" for v in sels(page).values()), sels(page))
    check("데스크톱 콘솔 오류 0건", len(errors) == 0, errors[:4])
    report["errors-desktop"] = errors[:4]
    ctx.close()

    # ================================================================ F2. 예전 전역 ttAft → base 마이그레이션
    print("\n== 예전 ttAft 마이그레이션 ==")
    ctx2 = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx2.add_init_script(LEGACY_SEED_JS)
    pg2 = ctx2.new_page()
    err2 = []
    pg2.on("console", lambda m: err2.append(m.text) if m.type == "error" else None)
    pg2.on("pageerror", lambda e: err2.append(str(e)))
    pg2.goto(BASE, wait_until="load")
    pg2.wait_for_timeout(900)
    if pg2.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") != "true":
        pg2.click("#ttCompare .ttc-toggle")
        pg2.wait_for_timeout(500)
    m0 = sels(pg2)
    check("마이그레이션: 예전 월 돌봄·화 놀이교실이 그대로 보임", m0.get("mon") == "dol" and m0.get("tue") == "tue-nori", m0)
    mb = blocks(pg2)
    check("마이그레이션: 돌봄교실·놀이교실 블록 2개",
          sorted(b["name"] for b in mb) == ["놀이교실", "돌봄교실"], mb)
    mr = rules(pg2)
    check("마이그레이션: ttAftRules.base에 옮겨짐(월 dol·화 tue-nori·나머지 빈 값)",
          mr["r"] and mr["r"]["base"] and mr["r"]["base"].get("mon") == "dol" and mr["r"]["base"].get("tue") == "tue-nori"
          and mr["r"]["fromWeeks"] == [] and mr["r"]["overrides"] == {}, mr["r"])
    # 기존 값이 base가 된 뒤 '이 주간만' 변경이 A주에만 적용되는지
    wk0 = pg2.get_attribute("#kidWeek .kwbody", "data-week")
    pg2.click('#kidWeek [data-kweek="-1"]')
    pg2.wait_for_timeout(300)
    wkA = pg2.get_attribute("#kidWeek .kwbody", "data-week")
    pg2.locator('#kidWeek select[data-kaftday="wed"]').select_option("wed-flute")
    pg2.wait_for_timeout(320)
    pg2.click('#scopeFoot [data-ttscope="week"]')
    pg2.wait_for_timeout(450)
    check("마이그레이션 뒤 '이 주간만' 변경은 그 주에만", sels(pg2).get("wed") == "wed-flute" and wkA != wk0, sels(pg2))
    # 선택 변경(다른 수업으로 바꾸기) : 창 제목·본문에 지금 값 → 새 값 · 같은 범위에 덮어쓰기
    pg2.locator('#kidWeek select[data-kaftday="wed"]').select_option("wed-dance")
    pg2.wait_for_timeout(320)
    ttl = pg2.inner_text("#scopeTitle").strip()
    body_txt = pg2.inner_text("#scopeBody").strip()
    check("변경: 범위 창 제목 '방과후·돌봄 저장'", ttl == "방과후·돌봄 저장", ttl)
    check("변경: 본문에 지금 값 → 새 값(플루트 → 방송댄스)", "플루트" in body_txt and "방송댄스" in body_txt and "→" in body_txt, body_txt)
    pg2.click('#scopeFoot [data-ttscope="week"]')
    pg2.wait_for_timeout(450)
    check("변경: 이 주간만 → 수가 방송댄스로 바뀜", sels(pg2).get("wed") == "wed-dance", sels(pg2))
    rM = rules(pg2)
    check("변경: overrides[A].days에 월 돌봄·수 방송댄스",
          rM["r"]["overrides"].get(wkA, {}).get("days", {}).get("mon") == "dol"
          and rM["r"]["overrides"].get(wkA, {}).get("days", {}).get("wed") == "wed-dance", rM["r"]["overrides"])
    pg2.click('#kidWeek [data-kweek="0"]')
    pg2.wait_for_timeout(350)
    check("마이그레이션 뒤 다음 주는 여전히 예전 값(월 돌봄·화 놀이교실·수 없음)",
          sels(pg2).get("mon") == "dol" and sels(pg2).get("tue") == "tue-nori" and sels(pg2).get("wed") == "", sels(pg2))
    check("마이그레이션 콘솔 오류 0건", len(err2) == 0, err2[:4])
    pg2.screenshot(path=str(OUT / "05-migrated.png"))
    ctx2.close()

    # ================================================================ G. 폰 412×915 · 390×844 : 좁은 칸 돌봄교실 시간 라벨 잘림 없음
    for vlabel, vw, vh in (("412x915", 412, 915), ("390x844", 390, 844)):
        print(f"\n== 폰 {vlabel} 좁은 칸 라벨 ==")
        ctx3 = browser.new_context(viewport={"width": vw, "height": vh}, locale="ko-KR", timezone_id="Asia/Seoul",
                                   device_scale_factor=2)
        ctx3.add_init_script(SEED_JS)
        pg3 = ctx3.new_page()
        err3 = []
        pg3.on("console", lambda m: err3.append(m.text) if m.type == "error" else None)
        pg3.on("pageerror", lambda e: err3.append(str(e)))
        pg3.goto(BASE, wait_until="load")
        pg3.wait_for_timeout(1000)
        pg3.locator('#kidWeek select[data-kaftday="mon"]').select_option("dol")
        pg3.wait_for_timeout(320)
        pg3.click('#scopeFoot [data-ttscope="all"]')
        pg3.wait_for_timeout(600)
        lab = pg3.evaluate(
            """()=>{const b=document.querySelector('#kidWeek .kaftb.kdc'); if(!b) return null;
                const s=b.querySelector('span'), r=s.getBoundingClientRect(), br=b.getBoundingClientRect();
                const cs=getComputedStyle(s);
                return {text:s.textContent, sw:s.scrollWidth, cw:s.clientWidth, sh:s.scrollHeight, ch:s.clientHeight,
                  w:Math.round(r.width*10)/10, bw:Math.round(br.width*10)/10, ws:cs.whiteSpace, fs:cs.fontSize,
                  overflowX:s.scrollWidth-s.clientWidth, lines:Math.round(s.scrollHeight/parseFloat(cs.lineHeight||cs.fontSize))};}"""
        )
        check(f"폰 {vlabel}: 돌봄교실 블록·시간 라벨 있음", lab is not None and lab["text"] == "12:40~17:00", lab)
        check(f"폰 {vlabel}: 시간 라벨 가로 잘림 없음(overflowX ≤ 1px)", lab is not None and lab["overflowX"] <= 1, lab)
        check(f"폰 {vlabel}: 라벨이 블록 안에 들어옴(라벨 폭 ≤ 블록 안쪽 폭)", lab is not None and lab["cw"] <= lab["bw"], lab)
        page_body = pg3.evaluate(
            """()=>{const de=document.documentElement, scr=document.querySelector('#kidWeek .kw-scroll');
                const body=document.querySelector('#kidWeek .kwbody'), tb=document.querySelector('.tabbar');
                const out=[...document.querySelectorAll('#app *')].filter(e=>{if(e.closest('[hidden]'))return false;
                  const r=e.getBoundingClientRect(); if(!r.width&&!r.height)return false; return r.right>de.clientWidth+1;}).length;
                return {docOver:de.scrollHeight-innerHeight, scrOver:scr.scrollHeight-scr.clientHeight, kh:body.dataset.kh,
                  gap:Math.round((tb.getBoundingClientRect().top-body.getBoundingClientRect().bottom)*10)/10, out:out};}"""
        )
        check(f"폰 {vlabel}: 넘침 0 · 가로 넘침 0 · 하단 여백 ≤ 16px",
              page_body["docOver"] == 0 and page_body["scrOver"] == 0 and page_body["out"] == 0 and -0.5 <= page_body["gap"] <= 16, page_body)
        pg3.screenshot(path=str(OUT / f"06-mobile-dol-label-{vlabel}.png"))
        check(f"폰 {vlabel} 콘솔 오류 0건", len(err3) == 0, err3[:4])
        report[f"errors-mobile-{vlabel}"] = err3[:4]
        ctx3.close()
    browser.close()

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
raise SystemExit(1 if FAILS else 0)
