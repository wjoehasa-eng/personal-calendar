"""
내 캘린더 — 시간표 탭 「하교 가로선」 검증 (Playwright) · v2.3.0 (SW v50)
========================================================================
· 4학년·1학년 시정표 비교 가로 바 카드 판은 완전히 사라졌는지(요소 0개)
· 스위치 OFF: 가로선 없음 · ON: 주간 시간표 월~금 5칸에 빨강(첫째)·파랑(아빠) 계단식 두 줄
· 초기 기본값 = 확정한 실제 하교 시각
    월·금 첫째 12:40 / 아빠 13:40 · 화 13:40 / 14:30 · 수·목 13:40 / 13:40(겹침 오프셋)
· 선은 pointer-events:none · 일정 블록 아래(z-index 1 < 2) → 빈 시간 클릭(일정 추가)·일정 클릭(팝오버) 정상
· 08:00~12:00 접기/펼치기: 기본 12:00~ · 오전 일정이 있으면 배지 → 누르면 펼침 · localStorage 유지
· 시간 설정 창: 1학기/2학기 기본값·비우기·직접 입력 → 저장 시 범위 선택 4개(이 주간만/이 주간 및 향후/모든 일정/취소)
· 새로고침 유지 · PC 1440·휴대폰 390 가로 넘침·라벨 겹침·콘솔 오류 0건

실행:  python3 test/timetable_compare.py
       배포본 검증: PCAL_BASE=https://.../index.html python3 test/timetable_compare.py
결과·스크린샷: 기본 verification/2026-12-24-tt-lines/ , PCAL_OUT 로 위치 변경
"""
import functools, http.server, json, os, pathlib, socketserver, threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8793"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-tt-lines"))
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

# 확정한 실제 기본 하교 시각
CONFIRMED = {
    "mon": ("12:40", "13:40"), "tue": ("13:40", "14:30"), "wed": ("13:40", "13:40"),
    "thu": ("13:40", "13:40"), "fri": ("12:40", "13:40"),
}

# 이번 주(월요일 기준)에 오전 일정 1개·오후 일정 1개를 심습니다.
SEED_JS = """
try{
  if(!localStorage.getItem('__pcal_seeded')){
    const now=new Date();
    const mon=new Date(now.getFullYear(),now.getMonth(),now.getDate()-((now.getDay()+6)%7));
    const ymd=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0');
    const add=n=>{const x=new Date(mon); x.setDate(x.getDate()+n); return ymd(x);};
    const kids=[{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}];
    const mk=(id,title,off,st,en)=>({id:id,title:title,childIds:['kid1'],cat:'academy',color:'',done:false,doneDates:[],
      date:add(off),endDate:'',allDay:false,start:st,end:en,place:'',memo:'',supplies:[],rrule:'',exdates:[],
      createdAt:'2026-12-01T00:00:00.000Z',updatedAt:'2026-12-01T00:00:00.000Z'});
    localStorage.setItem('pcal.kids.kids.v1', JSON.stringify(kids));
    localStorage.setItem('pcal.kids.events.v1', JSON.stringify([mk('kmon','오전 학원',0,'09:00','10:00'),mk('kwed','오후 학원',2,'14:10','15:10')]));
    localStorage.setItem('pcal.tab.v1','kidWeek');
    localStorage.setItem('__pcal_seeded','1');
  }
  localStorage.setItem('pcal_demo_purged_v1','1');
}catch(e){}
"""


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)[:240]))


def tt_state(page):
    """지금 보이는 가로선 상태 — 요일별 라벨과 선의 위치·배경색"""
    return page.evaluate(
        """()=>{
            const days={};
            document.querySelectorAll('#kidWeek .ktto-d').forEach(d=>{
              days[d.dataset.ttd]={
                labels:[...d.querySelectorAll('.ktto-hd')].map(x=>x.textContent.trim()),
                lines:[...d.querySelectorAll('.ktto-h')].map(x=>({who:x.dataset.ttwho, top:parseFloat(x.style.top),
                  bg:getComputedStyle(x).backgroundColor, h:getComputedStyle(x).height, pe:getComputedStyle(x).pointerEvents})),
                v:[...d.querySelectorAll('.ktto-v')].length,
                band:!!d.querySelector('.ktto-band')
              };
            });
            const ov=document.querySelector('#kidWeek .ktto');
            const body=document.querySelector('#kidWeek .kwbody');
            const blk=document.querySelector('#kidWeek .kblk');
            const af=document.querySelector('#kidWeek .kaftb');
            return {days:days, has:!!ov, ovPE:ov?getComputedStyle(ov).pointerEvents:null, ovZ:ov?getComputedStyle(ov).zIndex:null,
              blkZ:blk?getComputedStyle(blk).zIndex:null, kaftZ:af?getComputedStyle(af).zIndex:null, week:body?body.dataset.week:null,
              minh:body?body.dataset.minh:null, kh:body?body.dataset.kh:null};
        }"""
    )


def label_overlaps(page):
    return page.evaluate(
        """()=>{
            const ls=[...document.querySelectorAll('#kidWeek .ktto-hd')];
            let n=0;
            for(let i=0;i<ls.length;i++)for(let j=i+1;j<ls.length;j++){
              const a=ls[i].getBoundingClientRect(), b=ls[j].getBoundingClientRect();
              if(a.left<b.right-0.5 && b.left<a.right-0.5 && a.top<b.bottom-0.5 && b.top<a.bottom-0.5) n++;
            }
            return n;
        }"""
    )


def run_viewport(pw, label, width, height, deep):
    print(f"\n== {label} {width}x{height} ==")
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    ctx = browser.new_context(viewport={"width": width, "height": height}, locale="ko-KR",
                              timezone_id="Asia/Seoul", device_scale_factor=2 if width < 500 else 1)
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    # ---- OFF 상태
    sw = page.locator("#ttCompare .ttc-toggle")
    check(f"{label}·스위치 있음", sw.count() == 1)
    check(f"{label}·처음엔 OFF", sw.get_attribute("aria-checked") == "false", sw.get_attribute("aria-checked"))
    check(f"{label}·토글 이름 '하교 가로선'", "하교 가로선" in sw.inner_text(), sw.inner_text())
    check(f"{label}·예전 가로 바 카드 판 완전히 없음",
          page.locator("#ttCompare .ttc-body, #ttCompare .ttc-card, #ttCompare .ttc-cards, #ttCompare .ttc-sum, #ttCompare .ttc-seg").count() == 0)
    check(f"{label}·범례 첫째·아빠", "첫째" in page.inner_text("#ttCompare .ttc-bar") and "아빠" in page.inner_text("#ttCompare .ttc-bar"),
          page.inner_text("#ttCompare .ttc-bar"))
    check(f"{label}·시간 설정 버튼 있음", page.locator("#ttCompare [data-ttsettings]").count() == 1)
    check(f"{label}·OFF면 가로선 없음", page.locator("#kidWeek .ktto").count() == 0)
    check(f"{label}·기존 시간표 7칸 그대로", page.locator("#kidWeek .kwbody .kcol").count() == 7)

    # ---- 기본 08:00~12:00 접힘 + 오전 일정 배지
    mbtn = page.locator("#kidWeek .kmorn-btn")
    check(f"{label}·기본은 12:00~만(접힘)", page.get_attribute("#kidWeek .kwbody", "data-minh") == "12",
          page.get_attribute("#kidWeek .kwbody", "data-minh"))
    check(f"{label}·'08:00~12:00 펼치기' 버튼", mbtn.count() == 1 and "08:00~12:00 펼치기" in mbtn.inner_text(), mbtn.inner_text())
    check(f"{label}·오전 일정 배지 1건", "오전 일정 1건" in mbtn.inner_text(), mbtn.inner_text())
    check(f"{label}·접힌 채로 08:00 눈금 없음", page.locator("#kidWeek .khl", has_text="08:00").count() == 0)

    # ---- ON
    sw.click()
    page.wait_for_timeout(600)
    check(f"{label}·켜면 ON", page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "true")
    st = tt_state(page)
    check(f"{label}·가로선 레이어 그려짐", st["has"] is True)
    check(f"{label}·월~금 5칸", list(st["days"].keys()) == ["mon", "tue", "wed", "thu", "fri"], list(st["days"].keys()))
    for k, (h, d) in CONFIRMED.items():
        lab = st["days"].get(k, {}).get("labels", [])
        check(f"{label}·{k} 라벨 {h}/{d}", lab == [h, d], lab)
        bgs = [x["bg"] for x in st["days"].get(k, {}).get("lines", [])]
        check(f"{label}·{k} 빨강·파랑 색", bgs == ["rgb(239, 68, 68)", "rgb(37, 99, 235)"], bgs)
    # 화: 첫째 13:40 < 아빠 14:30 → 첫째 선이 위
    tue = {x["who"]: x for x in st["days"]["tue"]["lines"]}
    check(f"{label}·화요일 계단: 첫째이 위·아빠가 아래", tue["h"]["top"] < tue["d"]["top"] - 20,
          (tue["h"]["top"], tue["d"]["top"]))
    # 수: 같은 13:40 → 오프셋으로 두 선 분리(중심 간격 ≥ 4px)
    wed = {x["who"]: x for x in st["days"]["wed"]["lines"]}
    check(f"{label}·수요일 같은 시각 오프셋 분리", abs(wed["d"]["top"] - wed["h"]["top"]) >= 4.0,
          (wed["h"]["top"], wed["d"]["top"]))
    check(f"{label}·수요일 첫째(빨강)이 위", wed["h"]["top"] < wed["d"]["top"])
    check(f"{label}·선 굵기 2.5px", wed["h"]["h"] == "2.5px", wed["h"]["h"])
    # 인접 요일 시각이 다르면 경계에 세로 연결선
    vtotal = sum(st["days"][k]["v"] for k in st["days"])
    check(f"{label}·계단 세로 연결선 있음", vtotal >= 4, vtotal)
    check(f"{label}·가로선 레이어 pointer-events:none", st["ovPE"] == "none", st["ovPE"])
    check(f"{label}·가로선 레이어(z-index 1)가 일정 블록(2)보다 아래", st["ovZ"] == "1" and st["blkZ"] == "2",
          (st["ovZ"], st["blkZ"]))
    check(f"{label}·시각 라벨 겹침 없음", label_overlaps(page) == 0, label_overlaps(page))
    socks = page.evaluate(
        """()=>{const de=document.documentElement;
            const out=[...document.querySelectorAll('#kidWeek .ktto-h, #kidWeek .ktto-hd, #ttCompare *')]
              .filter(e=>e.getBoundingClientRect().right > de.clientWidth + 1).length;
            return {out:out, sw:de.scrollWidth, cw:de.clientWidth};}"""
    )
    check(f"{label}·가로 넘침 없음", socks["sw"] <= socks["cw"] + 1 and socks["out"] == 0, socks)
    page.screenshot(path=str(OUT / f"{label}-01-default-on.png"))

    # ---- 방과후·맞춤형·돌봄 드롭다운과 시뮬레이션 블록
    sels = page.locator("#kidWeek select[data-kaftday]")
    check(f"{label}·요일별 방과후 드롭다운 5개", sels.count() == 5, sels.count())
    check(f"{label}·기본값은 '선택 안 함'",
          page.evaluate("()=>[...document.querySelectorAll('#kidWeek select[data-kaftday]')].every(s=>s.value==='')"))
    opts = page.evaluate(
        """()=>{const o={}; document.querySelectorAll('#kidWeek select[data-kaftday]').forEach(s=>{
            o[s.dataset.kaftday]=[...s.options].map(x=>x.textContent.trim());}); return o;}"""
    )
    EXPECT_N = {"mon": 4, "tue": 7, "wed": 4, "thu": 8, "fri": 8}
    for d, n in EXPECT_N.items():
        courses = [x for x in opts[d] if "(" in x and "~" in x and not x.startswith(("초1,2 맞춤형", "돌봄교실"))]
        check(f"{label}·{d} 방과후 {n}개 (맞춤형·돌봄·구분 포함 {n+4})",
              len(opts[d]) == n + 4 and len(courses) == n, opts[d])
        check(f"{label}·{d} 상단에 맞춤형·돌봄 (선택 안 함 바로 아래)",
              opts[d][0] == "선택 안 함" and opts[d][1].startswith("초1,2 맞춤형") and opts[d][2].startswith("돌봄교실"), opts[d][:4])
    check(f"{label}·월 목록: 컴퓨터A(13:00)·멘사보드게임(13:50)·창의과학A(13:50)·가야금(14:00)",
          "컴퓨터A(기초1) (13:00~14:10)" in opts["mon"] and "멘사보드게임 (13:50~15:00)" in opts["mon"]
          and "창의과학A (13:50~15:00)" in opts["mon"] and "가야금 (14:00~15:10)" in opts["mon"], opts["mon"])
    check(f"{label}·화 목록: 놀이교실·논술·마술·바둑·창의과학C·컴퓨터B·클레이아트",
          all(any(x.startswith(n) for x in opts["tue"]) for n in ["놀이교실", "논술", "마술", "바둑", "창의과학C", "컴퓨터B", "클레이아트"]), opts["tue"])
    check(f"{label}·금 목록: 놀이영어 초급/중급(14:20~15:30)·로봇과학·비즈공예·주산·창의과학C·창의미술·컴퓨터A(기본2)",
          "놀이영어(초급) (13:00~14:10)" in opts["fri"] and "놀이영어(중급) (14:20~15:30)" in opts["fri"]
          and all(any(x.startswith(n) for x in opts["fri"]) for n in ["로봇과학", "비즈공예&레진아트", "브레인 업! 주산(심산)랩", "창의과학C", "창의미술", "컴퓨터A(기본2)"]), opts["fri"])
    check(f"{label}·3학년 전용 제외(월 역사교실·수 바이올린/로봇과학·목 창의미술/글레이아트)",
          not any("역사교실" in x for x in opts["mon"]) and not any("바이올린" in x or "로봇과학" in x for x in opts["wed"])
          and not any("창의미술" in x or "글레이아트" in x for x in opts["thu"]))
    check(f"{label}·수 목록: 방송댄스·음악줄넘기·창의과학B·플루트",
          all(any(x.startswith(n) for x in opts["wed"]) for n in ["방송댄스", "음악줄넘기", "창의과학B", "플루트"]), opts["wed"])

    # v2.3.3: 방과후 드롭다운은 주간 범위(이 주간만/이 주간 및 향후/모든 일정/취소)를 묻습니다 — 여기서는 '모든 일정'으로 기본 규칙(base)에 답습니다.
    def pick_aft(day, val, scope="all"):
        page.locator('#kidWeek select[data-kaftday="%s"]' % day).select_option(val)
        page.wait_for_timeout(350)
        assert page.locator("#scope").is_visible(), "방과후 선택 범위 창이 뜨지 않았습니다"
        page.click('#scopeFoot [data-ttscope="%s"]' % scope)
        page.wait_for_timeout(450)

    pick_aft("mon", "mon-mensa")
    pick_aft("tue", "care")
    pick_aft("wed", "dol")
    blocks = page.evaluate(
        """()=>[...document.querySelectorAll('#kidWeek .kaftb')].map(x=>{
            const col=x.closest('.kcol[data-kcol]');
            return {cls:x.className, name:x.querySelector('b').textContent, time:x.querySelector('span').textContent,
              top:parseFloat(x.style.top), h:parseFloat(x.style.height), pe:getComputedStyle(x).pointerEvents,
              z:getComputedStyle(x).zIndex, title:x.getAttribute('title'), col:col?col.dataset.kcol:null};
        })"""
    )
    check(f"{label}·시뮬레이션 블록 3개(월·화·수)", len(blocks) == 3, blocks)
    bycol = {b["col"]: b for b in blocks}
    mons = [b for b in blocks if "kaf" in b["cls"].split()][0]
    check(f"{label}·월 멘사보드게임 13:50~15:00 블록", mons["name"] == "멘사보드게임" and mons["time"] == "13:50~15:00", mons)
    check(f"{label}·블록 title에 대상·수강료·재료", "1~2학년" in (mons["title"] or "") and "수강료" in (mons["title"] or "") and "136,080원" in (mons["title"] or ""), mons["title"])
    kfm = [b for b in blocks if "kfm" in b["cls"]][0]
    check(f"{label}·화 초1,2 맞춤형 블록(하교 13:40부터 80분 → 15:00)",
          kfm["name"] == "초1,2 맞춤형" and kfm["time"] == "13:40~15:00", kfm)
    kdc = [b for b in blocks if "kdc" in b["cls"]][0]
    check(f"{label}·수 돌봄교실 블록(13:40~17:00)", kdc["name"] == "돌봄교실" and kdc["time"] == "13:40~17:00", kdc)
    # 높이 비율 확인: 80분 블록 ≈ 80/60*kh, 돌봄 200분 ≈ 200/60*kh
    st = tt_state(page)        # 방과후 요약 칩 줄이 생기면 폰 자동 맞춤 높이가 다시 계산되므로 이후 값을 읽습니다
    kh = float(st["kh"])
    check(f"{label}·맞춤형 블록 높이 80분 비례", abs(kfm["h"] - (80 / 60 * kh - 2)) <= 6, (kfm["h"], kh))
    check(f"{label}·돌봄 블록 높이 13:40~17:00 비례", abs(kdc["h"] - (200 / 60 * kh - 2)) <= 6, (kdc["h"], kh))
    check(f"{label}·시뮬레이션 블록 pointer-events:none · 빈 배경 위(z-index 1)·일정 아래(2), 가로선은 블록 위에 그려짐",
          all(b["pe"] == "none" for b in blocks) and all(b["z"] == "1" for b in blocks)
          and page.evaluate("()=>{const k=document.querySelector('#kidWeek .kaftb'), o=document.querySelector('#kidWeek .ktto'); return !!(k&&o&&(k.compareDocumentPosition(o)&Node.DOCUMENT_POSITION_FOLLOWING));}"),
          [(b["pe"], b["z"]) for b in blocks])
    # 월: 13:50~15:00 → 12:00 기준 top = 110/60*kh
    check(f"{label}·월 블록 위치 13:50", abs(mons["top"] - (110 / 60 * kh)) <= 2, (mons["top"], kh))
    chips = page.inner_text("#kidWeek .kw-aftsum")
    check(f"{label}·요약 칩에 수강료·맞춤형 무료·돌봄 시간",
          "136,080원" in chips and "초1,2 맞춤형" in chips and "무료" in chips and "돌봄교실" in chips and "13:40~17:00" in chips, chips)
    page.screenshot(path=str(OUT / f"{label}-06-afterschool.png"))

    # 새로고침 유지 (선택 → 블록 → 저장)
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    kept_aft = page.evaluate(
        """()=>({sel:[...document.querySelectorAll('#kidWeek select[data-kaftday]')].map(s=>s.value),
            blocks:[...document.querySelectorAll('#kidWeek .kaftb')].map(x=>x.querySelector('b').textContent)})"""
    )
    check(f"{label}·새로 고쳐도 방과후 선택 유지", kept_aft["sel"][:3] == ["mon-mensa", "care", "dol"], kept_aft["sel"])
    check(f"{label}·새로 고쳐도 블록 유지", kept_aft["blocks"] == ["멘사보드게임", "초1,2 맞춤형", "돌봄교실"], kept_aft["blocks"])

    # ---- 08:00~12:00 펼치기
    mbtn.click()
    page.wait_for_timeout(500)
    check(f"{label}·펼치면 08:00부터", page.get_attribute("#kidWeek .kwbody", "data-minh") == "8",
          page.get_attribute("#kidWeek .kwbody", "data-minh"))
    check(f"{label}·펼침 버튼이 '접기'로", "08:00~12:00 접기" in page.inner_text("#kidWeek .kmorn-btn"),
          page.inner_text("#kidWeek .kmorn-btn"))
    check(f"{label}·08:00 눈금 보임", page.locator("#kidWeek .khl", has_text="08:00").count() == 1)
    check(f"{label}·오전 일정 블록 보임", page.locator('#kidWeek .kblk[data-kev="kmon"]').count() == 1)
    st2 = tt_state(page)
    check(f"{label}·펼쳐도 가로선 그대로", st2["has"] and len(st2["days"]) == 5)
    check(f"{label}·펼친 뒤에도 라벨 겹침 없음", label_overlaps(page) == 0, label_overlaps(page))
    page.screenshot(path=str(OUT / f"{label}-02-morning-open.png"))
    mbtn.click()
    page.wait_for_timeout(500)
    check(f"{label}·다시 접으면 12:00~ · 배지 유지",
          page.get_attribute("#kidWeek .kwbody", "data-minh") == "12" and "오전 일정 1건" in page.inner_text("#kidWeek .kmorn-btn"),
          page.inner_text("#kidWeek .kmorn-btn"))
    # 펼침 상태를 새로 고쳐도 유지되는지(잠깐 펼쳤다 새로고침)
    mbtn.click()
    page.wait_for_timeout(300)
    page.reload(wait_until="load")
    page.wait_for_timeout(900)
    check(f"{label}·새로 고쳐도 펼침 유지", page.get_attribute("#kidWeek .kwbody", "data-minh") == "8",
          page.get_attribute("#kidWeek .kwbody", "data-minh"))
    page.locator("#kidWeek .kmorn-btn").click()
    page.wait_for_timeout(400)

    # ---- 클릭이 가로선에 막히지 않는지 (가로선 ON 상태)
    geo = page.evaluate(
        """()=>{const c=document.querySelectorAll('#kidWeek .kwbody .kcol')[1];   // 화요일 칸
            const body=document.querySelector('#kidWeek .kwbody');
            const rect=c.getBoundingClientRect();
            const kh=Number(body.dataset.kh), minh=Number(body.dataset.minh);
            return {x:Math.round(rect.left+rect.width*0.5), y:Math.round(rect.top+((16*60-minh*60)/60*kh))};}"""
    )
    # 화요일 16:00 빈 시간 — 가로선이 지나지 않는 빈칸
    page.mouse.click(geo["x"], geo["y"])
    page.wait_for_timeout(500)
    check(f"{label}·빈 시간 클릭 → 일정 추가 창", page.locator("#kModal").is_visible())
    if page.locator("#kModal").is_visible():
        page.click("#kCancel")
        page.wait_for_timeout(300)
    page.click('#kidWeek .kblk[data-kev="kwed"]')
    page.wait_for_timeout(500)
    check(f"{label}·일정 블록 클릭 → 팝오버", page.locator("#pop").is_visible())
    if page.locator("#pop").is_visible():
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)

    # ---- 시간 설정 창
    page.click("#ttCompare [data-ttsettings]")
    page.wait_for_timeout(400)
    check(f"{label}·시간 설정 창 열림", page.locator("#ttModal").is_visible())
    vals = page.evaluate(
        """()=>{const o={}; document.querySelectorAll('#ttmRows input[type=time]').forEach(i=>{
            o[i.dataset.ttday+'.'+i.dataset.ttwho]=i.value;}); return o;}"""
    )
    for k, (h, d) in CONFIRMED.items():
        check(f"{label}·모달 기본값 {k} {h}/{d}", vals.get(k + ".h") == h and vals.get(k + ".d") == d,
              (vals.get(k + ".h"), vals.get(k + ".d")))
    check(f"{label}·프리셋 1학기·2학기 기본값 버튼",
          page.locator("#ttModal [data-ttpreset]").count() == 2 and
          "1학기 기본값" in page.inner_text("#ttModal .ttm-presets") and "2학기 기본값" in page.inner_text("#ttModal .ttm-presets"))
    page.screenshot(path=str(OUT / f"{label}-03-settings-modal.png"))
    page.click("#ttmClear")
    page.wait_for_timeout(150)
    check(f"{label}·비우기 → 칸 비움", page.evaluate("()=>[...document.querySelectorAll('#ttmRows input')].every(i=>i.value==='')"))
    page.click('#ttModal [data-ttpreset="1"]')
    page.wait_for_timeout(150)
    check(f"{label}·1학기 기본값 → 확정 시각 채움", page.input_value('#ttmRows input[data-ttday="mon"][data-ttwho="h"]') == "12:40" and
          page.input_value('#ttmRows input[data-ttday="tue"][data-ttwho="d"]') == "14:30")
    page.click("#ttmClear")
    page.click('#ttModal [data-ttpreset="2"]')
    page.wait_for_timeout(150)
    check(f"{label}·2학기 기본값 → 확정 시각 채움", page.input_value('#ttmRows input[data-ttday="mon"][data-ttwho="h"]') == "12:40" and
          page.input_value('#ttmRows input[data-ttday="tue"][data-ttwho="d"]') == "14:30")

    if not deep:
        page.click("#ttmCancel")
        page.wait_for_timeout(300)
        check(f"{label}·취소로 설정 창 닫힘", page.locator("#ttModal").is_hidden())

    if deep:
        # 직접 입력 → 범위 선택(취소는 변화 없음 / 이 주간만 반영) → 새로고침 유지
        before = page.evaluate("()=>localStorage.getItem('pcal.prefs')")
        page.fill('#ttmRows input[data-ttday="mon"][data-ttwho="h"]', "12:30")
        labels = [b.inner_text().strip() for b in page.locator("#ttmScopes button").all()]
        check(f"{label}·적용 범위 4개(기간 지정·이 주간만·이 주간 및 향후·모든 주)",
              labels == ["기간 지정", "이 주간만", "이 주간 및 향후", "모든 주"], labels)
        page.screenshot(path=str(OUT / f"{label}-04-scope.png"))
        page.click("#ttmCancel")
        page.wait_for_timeout(300)
        check(f"{label}·취소 → 변화 없음(설정 창 닫힘)", page.locator("#ttModal").is_hidden()
              and page.evaluate("()=>localStorage.getItem('pcal.prefs')") == before)
        page.click("#ttCompare [data-ttsettings]")
        page.wait_for_timeout(350)
        page.fill('#ttmRows input[data-ttday="mon"][data-ttwho="h"]', "12:30")
        page.click('#ttmScopes [data-ttmscope="week"]')
        page.wait_for_timeout(150)
        page.click("#ttmSave")
        page.wait_for_timeout(600)
        st3 = tt_state(page)
        check(f"{label}·이 주간만 저장 → 월 첫째 12:30", st3["days"]["mon"]["labels"] == ["12:30", "13:40"],
              st3["days"]["mon"]["labels"])
        check(f"{label}·저장 뒤 설정 창 닫힘", page.locator("#ttModal").is_hidden())
        page.reload(wait_until="load")
        page.wait_for_timeout(900)
        st4 = tt_state(page)
        check(f"{label}·새로 고침 뒤 ON·가로선 유지", st4["has"] and page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "true")
        check(f"{label}·새로 고침 뒤 입력 유지(월 12:30)", st4["days"]["mon"]["labels"] == ["12:30", "13:40"],
              st4["days"]["mon"]["labels"])

    # ---- OFF
    page.click("#ttCompare .ttc-toggle")
    page.wait_for_timeout(500)
    check(f"{label}·끄면 OFF", page.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") == "false")
    check(f"{label}·끄면 가로선 사라짐", page.locator("#kidWeek .ktto").count() == 0)
    check(f"{label}·끄면 방과후 선택 줄·블록도 숨김", page.locator("#kidWeek .kw-aft, #kidWeek .kaftb, #kidWeek .kw-aftsum").count() == 0)
    check(f"{label}·끈 뒤 시간표 복귀", page.locator("#kidWeek .kwbody .kcol").count() == 7)
    page.screenshot(path=str(OUT / f"{label}-05-toggle-off.png"))

    # ---- 캘린더 탭 정상
    page.click('#tabBar [data-tab="cal"]')
    page.wait_for_timeout(600)
    check(f"{label}·캘린더 탭 정상", page.locator("#monthBody").is_visible())

    check(f"{label}·콘솔 오류 0건", len(errors) == 0, errors[:4])
    report[f"{label}·errors"] = errors[:4]
    ctx.close()
    browser.close()


with sync_playwright() as pw:
    run_viewport(pw, "PC", 1440, 900, True)
    run_viewport(pw, "MOBILE", 390, 844, False)

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
raise SystemExit(1 if FAILS else 0)
