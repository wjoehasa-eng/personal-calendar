"""
내 캘린더 — 휴대폰 시간표 '한 화면' 최적화 검증 (Playwright) · v2.3.1 (SW 캐시 v51)
===============================================================================
폰(≤640px) 시간표 화면에서 기본 12:00~18:00이 미세 넘침·스크롤 바운스 없이 한 화면에
들어오는지 검증합니다. 검증 조건은 사용자 실제 화면과 같게 맞춥니다 —
  · 하교 가로선 ON(방과후 줄 보임) + 종일 일정 3줄(수요일) + 16:00/17:00 일정
  · 오전 일정 1건(배지 '오전 일정 1건') + 공지 1건(가장 빽빽한 상단)

  A. 390×780 · 390×844 · 412×860 · 412×915
     - 문서(scrollHeight-innerHeight) 0 · .kw-scroll 넘침 0
     - 1시간 칸 높이 40~96px — 남는 높이를 그대로 배분해 화면 꽉 채움(v2.3.3)
     - 시간표 아래 남는 높이 ≤ 16px (탭 바 바로 위까지) · 시간축·16:00/17:00 블록이 잘리지 않음
     - 상단 줄 압축(상단바·공지·필터·하교 가로선·날짜 줄) · 08:00~12:00 버튼이 날짜 줄에 합쳐짐(별도 줄 없음)
     - 가로 넘침 0 · 콘솔 오류 0
  B. 08:00~12:00 펼치기 → 08:00 눈금·오전 일정 블록이 보이고 펼침 상태는 정상 스크롤(넘치면 스크롤로 끝까지)
  C. '이번 주 펼치기' → 08:00~21:00 정상 스크롤 · 가로 넘침 0
  D. 다음 주(달을 넘는 주: 12.28 – 1.3) 날짜 줄이 넘치지 않음
  E. PC 1440×900 회귀 없음 — 예전처럼 08:00~12:00 줄이 따로 있고 날짜는 전체 형식, 시간축 자동 맞춤 그대로

실행:  python3 test/mobile_fit.py
       배포본 검증: PCAL_BASE=https://wjoehasa-eng.github.io/personal-calendar/index.html python3 test/mobile_fit.py
결과·스크린샷: 기본 verification/2026-12-24-mobile-fit/ , PCAL_OUT 로 위치 변경
"""
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8797"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-mobile-fit"))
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

# 이번 주(월요일 기준): 종일 3줄(수요일)·2줄(월요일)·1줄(목·금·토)·2줄(일요일) + 16:00/17:00 일정 + 오전 일정 1건 + 공지 1건
SEED_JS = """
try{
  if(!localStorage.getItem('__pcal_fit_seeded')){
    const now=new Date();
    const mon=new Date(now.getFullYear(),now.getMonth(),now.getDate()-((now.getDay()+6)%7));
    const ymd=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
    const add=n=>{const x=new Date(mon); x.setDate(x.getDate()+n); return ymd(x);};
    localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([
      {id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''},
      {id:'kid2',name:'아이 2',color:'#F59E0B',updatedAt:''}]));
    const mk=(id,title,off,st,en,allDay)=>({id:id,title:title,childIds:['kid1'],cat:'academy',color:'',done:false,doneDates:[],
      date:add(off),endDate:'',allDay:!!allDay,start:st||'',end:en||'',place:'',memo:'',supplies:[],rrule:'',exdates:[],
      createdAt:'2026-12-01T00:00:00.000Z',updatedAt:'2026-12-01T00:00:00.000Z'});
    const evs=[
      mk('ad1','어린이집 행사',0,'','',true),
      mk('ad2','준비물 챙기기',0,'','',true),
      mk('ad3','수영 가방',2,'','',true),
      mk('ad4','시험 공지',2,'','',true),
      mk('ad5','드레스 코드',2,'','',true),
      mk('ad6','학원 선생님',3,'','',true),
      mk('ad7','오후 2시 병원',4,'','',true),
      mk('ad8','영월 여행',6,'','',true),
      mk('ad9','반값여행',6,'','',true),
      mk('em','오전 학원',1,'09:00','10:00'),
      mk('e1','태권도',0,'16:00','17:00'),
      mk('e2','수영',0,'17:00','18:00'),
      mk('e3','스케이트',2,'16:00','17:00'),
      mk('e4','태권도',2,'17:00','18:00'),
      mk('e5','체육관',3,'16:00','17:00'),
      mk('e6','태권도',1,'17:00','18:00'),
    ];
    localStorage.setItem('pcal.kids.events.v1', JSON.stringify(evs));
    localStorage.setItem('pcal.kids.expand.v1', JSON.stringify({months:{},weeks:{},morning:false}));
    localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
    localStorage.setItem('pcal.events.v1', JSON.stringify([{id:'nt1',title:'12월 25일 수업 없음 안내',calId:'personal',color:'',
      allDay:true,date:add(4),endDate:'',start:'',end:'',memo:'',notice:true,done:false,doneDates:[],rrule:'',exdates:[],
      updatedAt:'2026-12-20T00:00:00.000Z'}]));
    localStorage.setItem('pcal.prefs', JSON.stringify({weekStart:0, ttCompare:true, ttTerm:'1',
      ttUpdatedAt:'2026-12-20T00:00:00.000Z', ttRules:null, ttRulesUpdatedAt:'', ttAft:null}));
    localStorage.setItem('pcal.tab.v1','kidWeek');
    localStorage.setItem('__pcal_fit_seeded','1');
  }
  localStorage.setItem('pcal_demo_purged_v1','1');
  try{ localStorage.removeItem('pcal.fb.v1'); localStorage.removeItem('pcal.url'); }catch(e){}
}catch(e){}
"""

MEASURE = """
()=>{
  const q=s=>document.querySelector(s);
  const R=e=>{ if(!e) return null; const r=e.getBoundingClientRect();
    return {w:Math.round(r.width*10)/10,h:Math.round(r.height*10)/10,top:Math.round(r.top*10)/10,bottom:Math.round(r.bottom*10)/10,left:Math.round(r.left),right:Math.round(r.right)}; };
  const scr=q('#kidWeek .kw-scroll'), de=document.documentElement, body=q('#kidWeek .kwbody');
  const head=q('#kidWeek .kw-head'), mbtn=q('#kidWeek .kmorn-btn');
  const blocks=[...document.querySelectorAll('#kidWeek .kblk')].map(b=>{
    const r=b.getBoundingClientRect();
    return {t:b.querySelector('b').textContent, tm:b.querySelector('span')?b.querySelector('span').textContent:'',
      top:Math.round(r.top), bottom:Math.round(r.bottom), h:Math.round(r.height)};
  });
  const outRight=[...document.querySelectorAll('#app *')].filter(e=>{
    if(e.closest('[hidden]')) return false;
    const r=e.getBoundingClientRect(); if(!r.width&&!r.height) return false;
    return r.right>de.clientWidth+1;
  }).map(e=>(e.className&&e.className.baseVal!==undefined?e.className.baseVal:e.className)+':'+Math.round(e.getBoundingClientRect().right)).slice(0,6);
  return {
    vw:innerWidth, vh:innerHeight,
    doc:{sh:de.scrollHeight, ch:de.clientHeight, sw:de.scrollWidth, cw:de.clientWidth, bodySh:document.body.scrollHeight},
    rows:{topbar:R(q('.topbar')),notices:R(q('#noticeBar')),kidsbar:R(q('#kidsBar')),ttc:R(q('#ttCompare')),kwhead:R(head),kwmorn:R(q('#kidWeek .kw-morn'))},
    scr:R(scr), scr_sh:scr?scr.scrollHeight:null, scr_ch:scr?scr.clientHeight:null,
    scr_top:scr?scr.scrollTop:null,
    headrow:R(q('#kidWeek .kw-headrow')), aft:R(q('#kidWeek .kw-aft')), aftsum:R(q('#kidWeek .kw-aftsum')),
    allday:R(q('#kidWeek .kwallday')), alldayChips:[...document.querySelectorAll('#kidWeek .kwallday .kacell')].map(c=>c.querySelectorAll('.kachip').length),
    body:R(body), kh:body?body.dataset.kh:null, minh:body?body.dataset.minh:null,
    tabbar:R(q('.tabbar')), fab:R(q('.fab')),
    blocks:blocks,
    clip:blocks.filter(b=>b.bottom>Math.round(scr.getBoundingClientRect().bottom)+0.5).map(b=>b.t+':'+(b.bottom-Math.round(scr.getBoundingClientRect().bottom))),
    mbtn:mbtn?{text:mbtn.textContent.trim(), inHead:!!mbtn.closest('.kw-head'), rect:R(mbtn)}:null,
    rangeFull:(()=>{const e=q('#kidWeek .kw-rfull'); return e?getComputedStyle(e).display:null;})(),
    rangeMob:(()=>{const e=q('#kidWeek .kw-rmob'); return e?{d:getComputedStyle(e).display,t:e.textContent}:null;})(),
    rangeText:q('#kidWeek .kw-range')?q('#kidWeek .kw-range').innerText.trim():null,
    headKids:head?[...head.children].map(e=>({c:e.className,r:R(e),t:e.textContent.trim().slice(0,26)})):[],
    outRight:outRight,
    errGate:!!q('#fbGate:not([hidden])')
  };
}
"""


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)[:260]))


def run_mobile(pw, label, width, height, deep):
    print(f"\n== {label} {width}x{height} ==")
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    ctx = browser.new_context(viewport={"width": width, "height": height}, locale="ko-KR",
                              timezone_id="Asia/Seoul", device_scale_factor=2)
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(1100)

    m = page.evaluate(MEASURE)
    report[f"{label}·measure"] = m
    page.screenshot(path=str(OUT / f"{label}-01-collapsed.png"))

    # ---- 기본 접힘: 한 화면에 넘침 0
    check(f"{label}·문서 넘침 0 (scrollHeight-innerHeight)", m["doc"]["sh"] - m["vh"] == 0,
          (m["doc"]["sh"], m["vh"]))
    check(f"{label}·시간표 스크롤 넘침 0px", m["scr_sh"] - m["scr_ch"] == 0, (m["scr_sh"], m["scr_ch"]))
    check(f"{label}·1시간 칸 40~96px(남는 높이 꽉 채움)", m["kh"] is not None and 40 <= int(m["kh"]) <= 96, m["kh"])
    gap = m["tabbar"]["top"] - m["body"]["bottom"]
    check(f"{label}·하단 여백 없음(시간표 아래 남는 높이 ≤ 16px)", -0.5 <= gap <= 16, gap)
    check(f"{label}·12:00~18:00(접힘) 상태", m["minh"] == "12", m["minh"])
    check(f"{label}·가로 넘침 없음", m["doc"]["sw"] <= m["doc"]["cw"] + 1 and m["outRight"] == [],
          (m["doc"]["sw"], m["doc"]["cw"], m["outRight"]))
    # 시간표가 탭바 위에서 끝나고 블록이 잘리지 않음
    check(f"{label}·시간축 아래가 탭바 안에 들어옴", m["body"]["bottom"] <= m["tabbar"]["top"] + 0.5,
          (m["body"]["bottom"], m["tabbar"]["top"]))
    check(f"{label}·잘린 일정 블록 0개", m["clip"] == [], m["clip"])
    ts = [b for b in m["blocks"]]
    check(f"{label}·16:00 일정 3개(태권도·스케이트·체육관) 보임",
          sum(1 for b in ts if b["tm"].startswith("16:00")) == 3, [b["t"] for b in ts])
    check(f"{label}·17:00 일정 3개(수영·태권도) 보임",
          sum(1 for b in ts if b["tm"].startswith("17:00")) == 3, [b["tm"] for b in ts])
    check(f"{label}·16:00/17:00 블록 높이 30px 이상(제목·시각 두 줄)", all(b["h"] >= 30 for b in ts if b["tm"][:2] in ("16", "17")),
          [b["h"] for b in ts if b["tm"][:2] in ("16", "17")])
    # 상단 줄 압축 · 08:00~12:00 버튼이 날짜 줄에 합쳐짐
    check(f"{label}·종일 일정 3줄(수요일)", max(m["alldayChips"]) == 3, m["alldayChips"])
    check(f"{label}·방과후 줄 있음", m["aft"] is not None and 20 <= m["aft"]["h"] <= 28, m["aft"])
    check(f"{label}·08:00~12:00 버튼이 날짜 줄 안에", m["mbtn"] and m["mbtn"]["inHead"], m["mbtn"])
    check(f"{label}·08:00~12:00 배지 '오전 일정 1건'", m["mbtn"] and "08:00~12:00 펼치기" in m["mbtn"]["text"] and "오전 일정 1건" in m["mbtn"]["text"], m["mbtn"])
    check(f"{label}·별도 08:00~12:00 줄 없음(.kw-morn 0개)", m["rows"]["kwmorn"] is None, m["rows"]["kwmorn"])
    check(f"{label}·날짜 줄 한 줄(높이 ≤ 44)", m["rows"]["kwhead"]["h"] <= 44, m["rows"]["kwhead"])
    check(f"{label}·상단 줄 압축(상단바≤54·공지≤36·필터≤40·하교≤36)",
          m["rows"]["topbar"]["h"] <= 54 and m["rows"]["notices"]["h"] <= 36 and m["rows"]["kidsbar"]["h"] <= 40
          and m["rows"]["ttc"]["h"] <= 36,
          (m["rows"]["topbar"]["h"], m["rows"]["notices"]["h"], m["rows"]["kidsbar"]["h"], m["rows"]["ttc"]["h"]))
    check(f"{label}·폰 날짜 표기(짧은 형식)", m["rangeFull"] == "none" and m["rangeMob"] and m["rangeMob"]["d"] != "none",
          (m["rangeFull"], m["rangeMob"]))
    # 날짜 줄 항목이 한 줄에 (세로 중심이 같음)
    ks = m["headKids"]
    centers = [round((k["r"]["top"] + k["r"]["bottom"]) / 2) for k in ks if k["r"]["h"] > 20]
    check(f"{label}·날짜 줄 항목 한 줄 배치", len(centers) >= 4 and max(centers) - min(centers) <= 4, centers)

    # ---- 08:00~12:00 펼치기
    page.locator("#kidWeek .kmorn-btn").click()
    page.wait_for_timeout(500)
    m2 = page.evaluate(MEASURE)
    report[f"{label}·measure-morning"] = m2
    page.screenshot(path=str(OUT / f"{label}-02-morning-open.png"))
    check(f"{label}·펼치면 08:00부터", m2["minh"] == "8", m2["minh"])
    check(f"{label}·08:00 눈금·오전 일정 블록 있음",
          page.locator("#kidWeek .khl", has_text="08:00").count() == 1 and page.locator('#kidWeek .kblk[data-kev="em"]').count() == 1)
    check(f"{label}·펼침 버튼 '접기'로 바뀜", "08:00~12:00 접기" in (m2["mbtn"]["text"] if m2["mbtn"] else ""), m2["mbtn"])
    scrollable = m2["scr_sh"] > m2["scr_ch"] + 1
    if scrollable:
        page.evaluate("()=>{const s=document.querySelector('#kidWeek .kw-scroll'); s.scrollTop=s.scrollHeight;}")
        page.wait_for_timeout(250)
        moved = page.evaluate("()=>document.querySelector('#kidWeek .kw-scroll').scrollTop")
        check(f"{label}·펼침 상태 정상 스크롤", moved > 10, moved)
        page.screenshot(path=str(OUT / f"{label}-03-morning-scrolled.png"))
        page.evaluate("()=>{const s=document.querySelector('#kidWeek .kw-scroll'); s.scrollTop=0;}")
        page.wait_for_timeout(150)
    else:
        check(f"{label}·펼침 상태 정상 표시(한 화면에 다 들어옴)", m2["scr_sh"] >= m2["scr_ch"] - 1, (m2["scr_sh"], m2["scr_ch"]))
    check(f"{label}·펼침 가로 넘침 없음", m2["doc"]["sw"] <= m2["doc"]["cw"] + 1 and m2["outRight"] == [], m2["outRight"])
    page.locator("#kidWeek .kmorn-btn").click()
    page.wait_for_timeout(450)
    m3 = page.evaluate(MEASURE)
    check(f"{label}·다시 접으면 12:00~ · 넘침 0", m3["minh"] == "12" and m3["scr_sh"] - m3["scr_ch"] == 0, (m3["minh"], m3["scr_sh"], m3["scr_ch"]))

    if deep:
        # ---- 이번 주 펼치기(08:00~21:00) — 정상 스크롤
        page.locator("#kwExpWeek").check()
        page.wait_for_timeout(500)
        m4 = page.evaluate(MEASURE)
        page.screenshot(path=str(OUT / f"{label}-04-week-expanded.png"))
        check(f"{label}·이번 주 펼치면 08:00~21:00 스크롤", m4["minh"] == "8" and m4["scr_sh"] > m4["scr_ch"] + 10,
              (m4["minh"], m4["scr_sh"], m4["scr_ch"]))
        check(f"{label}·주 펼침 가로 넘침 없음", m4["doc"]["sw"] <= m4["doc"]["cw"] + 1 and m4["outRight"] == [], m4["outRight"])
        page.locator("#kwExpWeek").uncheck()
        page.wait_for_timeout(450)

        # ---- 다음 주(달을 넘는 주) 날짜 줄
        page.locator('#kidWeek [data-kweek="1"]').click()
        page.wait_for_timeout(500)
        m5 = page.evaluate(MEASURE)
        page.screenshot(path=str(OUT / f"{label}-05-next-week.png"))
        check(f"{label}·다음 주(달 넘는 주) 날짜 줄도 한 줄에 들어옴",
              m5["rows"]["kwhead"]["h"] <= 44 and m5["doc"]["sw"] <= m5["doc"]["cw"] + 1 and m5["outRight"] == [],
              (m5["rangeText"], m5["rows"]["kwhead"], m5["outRight"]))
        page.locator('#kidWeek [data-kweek="0"]').click()
        page.wait_for_timeout(450)

    check(f"{label}·콘솔 오류 0건", len(errors) == 0, errors[:4])
    report[f"{label}·errors"] = errors[:4]
    ctx.close()
    browser.close()


def run_pc(pw, label, width, height):
    print(f"\n== {label} {width}x{height} ==")
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    ctx = browser.new_context(viewport={"width": width, "height": height}, locale="ko-KR",
                              timezone_id="Asia/Seoul", device_scale_factor=1)
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(1100)
    m = page.evaluate(MEASURE)
    report[f"{label}·measure"] = m
    page.screenshot(path=str(OUT / f"{label}-01-default.png"))
    check(f"{label}·PC는 08:00~12:00 줄이 따로 있음(.kw-morn)", m["rows"]["kwmorn"] is not None and m["rows"]["kwmorn"]["h"] > 20, m["rows"]["kwmorn"])
    check(f"{label}·PC는 08:00~12:00 버튼이 날짜 줄 밖", m["mbtn"] and not m["mbtn"]["inHead"], m["mbtn"])
    check(f"{label}·PC 날짜는 전체 형식", m["rangeFull"] != "none" and m["rangeMob"]["d"] == "none", (m["rangeFull"], m["rangeMob"]))
    check(f"{label}·PC 시간축 자동 맞춤 그대로(≥60px)", int(m["kh"]) >= 60, m["kh"])
    check(f"{label}·PC 상단바 64px 그대로", m["rows"]["topbar"]["h"] == 64, m["rows"]["topbar"])
    check(f"{label}·PC 가로 넘침 없음", m["doc"]["sw"] <= m["doc"]["cw"] + 1, (m["doc"]["sw"], m["doc"]["cw"]))
    check(f"{label}·콘솔 오류 0건", len(errors) == 0, errors[:4])
    ctx.close()
    browser.close()


with sync_playwright() as pw:
    run_pc(pw, "PC", 1440, 900)
    run_mobile(pw, "M390x780", 390, 780, True)
    run_mobile(pw, "M390x844", 390, 844, False)
    run_mobile(pw, "M412x860", 412, 860, False)
    run_mobile(pw, "M412x915", 412, 915, False)

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
raise SystemExit(1 if FAILS else 0)
