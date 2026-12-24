"""
내 캘린더 — 일정 상세 팝오버 긴 메모 내부 스크롤·완료 버튼 고정 검증 (Playwright) · v2.3.5 (SW v56)
====================================================================================================
증상(사용자 버그 리포트): 긴 메모 일정을 눌러 상세 팝오버(#pop)를 열면 팝오버가 화면 높이를 넘어 자라고
내부 스크롤이 안 돼 맨 아래 '✓ 완료' 버튼(과 메모 하단)을 못 누른다.

수정: #pop 을 flex 세로 배치 + max-height: min(90dvh, calc(100dvh - 24px))(fallback 90vh)로 묶고
      .pop-head / .pop-foot 는 flex:0 0 auto, .pop-body 만 flex:1 1 auto·min-height:0·overflow-y:auto
      ·overscroll-behavior:contain 으로 안쪽 스크롤. positionAt() 도 화면 안(8px 여백)으로 가둡니다.

검증(PC 1440×900 · 폰 390×844 · 412×915):
  A. 100줄 긴 메모 일정 → 상세 팝오버 열기
     ① #pop 카드가 화면 안(위아래·좌우)에 들어오고 높이가 min(90dvh, 100dvh-24px) 이하
     ② #popDone('✓ 완료') 버튼이 뷰포트 안에 보이고 elementFromPoint 로 바로 탭 가능
     ③ #popBody 는 scrollHeight > clientHeight 이고 wheel 스크롤로 scrollTop 증가,
        끝까지 스크롤하면 마지막 줄(END-MARKER-100)이 본문 안에 보임
     ④ 아래로 스크롤한 상태에서도 #popDone 이 뷰포트 안에 그대로 보임
     ⑤ '✓ 완료' 클릭 → localStorage 일정 done=true · 팝오버 제목 .done · 버튼 '↺ 완료 취소'
        다시 클릭 → done=false 로 원복
  B. 짧은 메모 일정 → 팝오버 높이 < 90dvh · 본문 스크롤 없음 · '✓ 완료' 보임·클릭·토글
  C. 콘솔 오류 0건 · 문서 넘침 0 · 스크린샷(맨 위 / 맨 아래 스크롤)

실행:  python3 test/pop_scroll.py
       배포본 검증: PCAL_BASE=https://wjoehasa-eng.github.io/personal-calendar/index.html python3 test/pop_scroll.py
결과·스크린샷: 기본 verification/2026-12-24-v235-pop-scroll/ , PCAL_OUT 로 위치 변경
"""
import datetime as dt
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8795"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-v235-pop-scroll"))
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

TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()

SEED_JS = """(()=>{
try{
  if(!localStorage.getItem('__pcal_pop_seeded')){
    const lines=[];
    for(let i=1;i<=99;i++) lines.push('테스트 메모 '+i+' — 긴 설명을 확인하기 위한 더미 문장입니다.');
    lines.push('테스트 메모 100 — 마지막 줄 END-MARKER-100');
    const longMemo=lines.join('\\n');
    const d='__DATE__';
    const mk=(id,title,memo)=>({id:id,title:title,calId:'personal',allDay:true,start:d,end:d,repeat:'none',rrule:'',exdates:[],
      location:'',memo:memo,color:'',done:false,googleId:'',googleSentAt:'',updatedAt:'2026-12-24T00:00:00.000Z'});
    localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
    localStorage.setItem('pcal.kids.events.v1','[]');
    localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
    localStorage.setItem('pcal.events.v1', JSON.stringify([
      mk('long1','긴 메모 일정 테스트',longMemo),
      mk('short1','짧은 메모 일정 테스트','짧은 메모입니다.')
    ]));
    localStorage.setItem('pcal.prefs', JSON.stringify({weekStart:0}));
    localStorage.setItem('pcal.tab.v1','cal');
    localStorage.setItem('__pcal_pop_seeded','1');
  }
  localStorage.setItem('pcal_demo_purged_v1','1');
  try{ localStorage.removeItem('pcal.fb.v1'); localStorage.removeItem('pcal.url'); }catch(e){}
}catch(e){}
})();""".replace("__DATE__", TODAY)


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)[:280]))


METRICS_JS = """()=>{
  const pop=document.querySelector('#pop');
  const pr=pop.getBoundingClientRect();
  const body=document.querySelector('#popBody');
  const foot=document.querySelector('#popFoot');
  const head=document.querySelector('.pop-head');
  const btn=document.querySelector('#popDone');
  const br=btn?btn.getBoundingClientRect():null;
  const cs=getComputedStyle(body), ps=getComputedStyle(pop), hs=getComputedStyle(head), fs=getComputedStyle(foot);
  let hit=null;
  if(br){ const el=document.elementFromPoint(Math.round(br.left+br.width/2), Math.round(br.top+br.height/2)); hit=!!(el&&(el===btn||btn.contains(el))); }
  return {vw:innerWidth, vh:innerHeight,
    pop:{top:pr.top,bottom:pr.bottom,left:pr.left,right:pr.right,height:pr.height,width:pr.width},
    btn:br?{top:br.top,bottom:br.bottom,left:br.left,right:br.right,width:br.width,height:br.height,text:btn.textContent.trim(),hit:hit}:null,
    body:{scrollHeight:body.scrollHeight,clientHeight:body.clientHeight,scrollTop:body.scrollTop,
      overflowY:cs.overflowY,overscroll:cs.overscrollBehavior,minHeight:cs.minHeight,flexGrow:cs.flexGrow},
    headShrink:hs.flexShrink, footShrink:fs.flexShrink,
    display:ps.display, dir:ps.flexDirection, overflow:ps.overflow,
    docOver:document.documentElement.scrollHeight-innerHeight,
    titleDone:document.querySelector('#popTitle').classList.contains('done')};
}"""

LAST_LINE_JS = """()=>{
  const body=document.querySelector('#popBody');
  const vs=[...body.querySelectorAll('.pop-line .v')];
  const v=vs[vs.length-1]; if(!v) return {found:false};
  let tn=null;
  for(const n of v.childNodes){ if(n.nodeType===3 && n.textContent.trim()) tn=n; }
  if(!tn) return {found:false};
  const i=tn.textContent.lastIndexOf('END-MARKER-100');
  if(i<0) return {found:false};
  const r=document.createRange();
  r.setStart(tn,i); r.setEnd(tn,i+'END-MARKER-100'.length);
  const rr=r.getBoundingClientRect(), br=body.getBoundingClientRect();
  return {found:true, top:rr.top, bottom:rr.bottom, bodyTop:br.top, bodyBottom:br.bottom,
    visible:rr.bottom<=br.bottom+1 && rr.top>=br.top-1};
}"""


def event_done(page, eid):
    return page.evaluate("(id)=>{const a=JSON.parse(localStorage.getItem('pcal.events.v1')||'[]'); const e=a.find(x=>x.id===id); return e?!!e.done:null;}", eid)


def run_viewport(browser, label, vw, vh, is_phone):
    print(f"\n== {label} ({vw}×{vh}) ==")
    ctx = browser.new_context(viewport={"width": vw, "height": vh}, locale="ko-KR",
                              timezone_id="Asia/Seoul", device_scale_factor=(2 if is_phone else 1),
                              service_workers="block")
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    # ---------- A. 긴 메모 일정 ----------
    chip = page.locator(f'[data-key="long1@{TODAY}"]').first
    check(f"{label} 긴 메모 일정 칩 표시", chip.count() == 1 and chip.is_visible())
    chip.click()
    page.wait_for_timeout(350)
    check(f"{label} 상세 팝오버 열림", page.locator("#pop").is_visible())

    m = page.evaluate(METRICS_JS)
    cap = min(0.9 * vh, vh - 24)
    check(f"{label} 팝오버 카드 화면 안(위·아래·좌·우) · 높이 ≤ min(90dvh, 100dvh-24px)",
          m["pop"]["top"] >= 0 and m["pop"]["bottom"] <= vh + 0.5 and m["pop"]["left"] >= 0
          and m["pop"]["right"] <= vw + 0.5 and m["pop"]["height"] <= cap + 1.5,
          {"pop": m["pop"], "cap": cap, "vh": vh, "vw": vw})
    check(f"{label} flex 세로 배치 · 헤더/푸터 고정 · 본문만 스크롤",
          m["display"] == "flex" and m["dir"] == "column" and m["headShrink"] == "0"
          and m["footShrink"] == "0" and m["body"]["overflowY"] == "auto"
          and m["body"]["overscroll"] == "contain" and m["body"]["flexGrow"] == "1",
          {"display": m["display"], "dir": m["dir"], "headShrink": m["headShrink"], "footShrink": m["footShrink"],
           "body": m["body"]})
    check(f"{label} 본문 실제 스크롤 가능(scrollHeight > clientHeight, 차이 큼)",
          m["body"]["scrollHeight"] > m["body"]["clientHeight"] + 300,
          {"scrollHeight": m["body"]["scrollHeight"], "clientHeight": m["body"]["clientHeight"]})
    b = m["btn"]
    check(f"{label} '✓ 완료' 버튼 뷰포트 안 · elementFromPoint 로 바로 탭 가능",
          bool(b) and b["width"] > 0 and b["height"] > 0 and b["top"] >= 0 and b["bottom"] <= vh + 0.5
          and b["left"] >= 0 and b["right"] <= vw + 0.5 and b["hit"] and b["text"].startswith("✓ 완료"),
          b)
    check(f"{label} 문서(페이지) 넘침 0", m["docOver"] == 0, m["docOver"])
    page.screenshot(path=str(OUT / f"{label}-01-long-top.png"))

    # 휠 스크롤로 실제 스크롤 확인 (본문 위에서)
    body_box = page.locator("#popBody").bounding_box()
    page.mouse.move(body_box["x"] + body_box["width"] / 2, body_box["y"] + min(body_box["height"] / 2, 200))
    page.mouse.wheel(0, 1200)
    page.wait_for_timeout(250)
    st1 = page.evaluate("()=>document.querySelector('#popBody').scrollTop")
    check(f"{label} 휠 스크롤 → 본문 scrollTop 증가", st1 > 0, st1)

    # 끝까지 스크롤 → 마지막 줄 보임 · 완료 버튼 여전히 고정
    page.evaluate("()=>{const b=document.querySelector('#popBody'); b.scrollTop=b.scrollHeight;}")
    page.wait_for_timeout(200)
    m2 = page.evaluate(METRICS_JS)
    last = page.evaluate(LAST_LINE_JS)
    check(f"{label} 끝까지 스크롤 → 마지막 줄(END-MARKER-100)이 본문 안에 보임",
          last.get("found") and last.get("visible") and m2["body"]["scrollTop"] > 0,
          {"last": last, "scrollTop": m2["body"]["scrollTop"]})
    b2 = m2["btn"]
    check(f"{label} 맨 아래 스크롤 상태에서도 '✓ 완료' 버튼 뷰포트 안 고정 · 탭 가능",
          bool(b2) and b2["top"] >= 0 and b2["bottom"] <= vh + 0.5 and b2["hit"], b2)
    page.screenshot(path=str(OUT / f"{label}-02-long-bottom.png"))

    # 완료 토글 — 맨 아래 스크롤 상태에서 클릭
    page.locator("#popDone").click()
    page.wait_for_timeout(400)
    m3 = page.evaluate(METRICS_JS)
    check(f"{label} '✓ 완료' 클릭 → done=true 저장 · 제목 .done · 버튼 '↺ 완료 취소'",
          event_done(page, "long1") is True and m3["titleDone"] and (m3["btn"] or {}).get("text") == "↺ 완료 취소",
          {"done": event_done(page, "long1"), "titleDone": m3["titleDone"], "btn": m3["btn"]})
    check(f"{label} 완료 후 다시 열린 팝오버도 카드 화면 안 · 버튼 보임",
          m3["pop"]["top"] >= 0 and m3["pop"]["bottom"] <= vh + 0.5 and m3["btn"] and m3["btn"]["bottom"] <= vh + 0.5
          and m3["btn"]["hit"], {"pop": m3["pop"], "btn": m3["btn"]})
    page.locator("#popDone").click()
    page.wait_for_timeout(400)
    check(f"{label} '↺ 완료 취소' 클릭 → done=false 원복",
          event_done(page, "long1") is False and event_done(page, "short1") is False, event_done(page, "long1"))
    page.locator("#popClose").click()
    page.wait_for_timeout(200)
    check(f"{label} 닫기 → 팝오버 숨김", page.locator("#pop").is_hidden())

    # ---------- B. 짧은 메모 일정 ----------
    chip2 = page.locator(f'[data-key="short1@{TODAY}"]').first
    chip2.click()
    page.wait_for_timeout(350)
    ms = page.evaluate(METRICS_JS)
    check(f"{label} 짧은 메모 팝오버: 화면 안 · 높이 < 90dvh · 본문 스크롤 없음",
          ms["pop"]["top"] >= 0 and ms["pop"]["bottom"] <= vh + 0.5 and ms["pop"]["height"] < 0.9 * vh
          and ms["body"]["scrollHeight"] <= ms["body"]["clientHeight"] + 1,
          {"pop": ms["pop"], "body": ms["body"]})
    bs = ms["btn"]
    check(f"{label} 짧은 메모: '✓ 완료' 보임 · 바로 탭 가능",
          bool(bs) and bs["top"] >= 0 and bs["bottom"] <= vh + 0.5 and bs["hit"], bs)
    page.screenshot(path=str(OUT / f"{label}-03-short.png"))
    page.locator("#popDone").click()
    page.wait_for_timeout(400)
    check(f"{label} 짧은 메모 '✓ 완료' 클릭 → done=true",
          event_done(page, "short1") is True, event_done(page, "short1"))
    page.locator("#popDone").click()
    page.wait_for_timeout(400)
    check(f"{label} 짧은 메모 원복 → done=false", event_done(page, "short1") is False, event_done(page, "short1"))
    page.locator("#popClose").click()

    check(f"{label} 콘솔 오류 0건", len(errors) == 0, errors[:4])
    report[f"errors-{label}"] = errors[:4]
    ctx.close()


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    run_viewport(browser, "PC-1440x900", 1440, 900, False)
    run_viewport(browser, "M390x844", 390, 844, True)
    run_viewport(browser, "M412x915", 412, 915, True)
    browser.close()

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
raise SystemExit(1 if FAILS else 0)
