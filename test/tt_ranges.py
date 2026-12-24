"""
내 캘린더 — 하교 가로선·방과후 기간 설정(시작일~종료일) 검증 (Playwright) · v2.3.4 (SW v55)
===========================================================================================
ranges: [{ id, start:'YYYY-MM-DD', end:'YYYY-MM-DD', data, createdAt }] (양끝 포함)
특정 날짜의 유효 값: ① 그 주 overrides ② start<=날짜<=end 인 ranges 중 최신 createdAt ③ fromWeeks ④ base

A. 모달 기본 '기간 지정'(이 주 월~금) · 저장된 기간 목록 '전체 기본값 (모든 날짜)' [비우기] → base 비움(모든 주 0선)
B. 1학기/2학기 기본값 프리셋 → 시각 + 2027 학기 기간 자동 채움
C. 기간 저장 2027-03-02 ~ 2027-07-23 (기존 전체 기본값 비우기 체크) →
   2026-12 주(오늘)·2027-02-22 주(02-28 포함)·2027-07-26 주(07-24 이후) 0선 · 2027-03-01 주는 월 0선/화~금 2선(주중 시작 경계)
D. 저장된 기간 [수정] → 같은 id로 바뀌고 그 기간에만 적용 · [삭제] → 기간 안도 0선
E. 끝 경계: 기간 2027-05-05(수)~2027-05-07(금) 저장 → 2027-05-03 주 월·화 0선 / 수·목·금 2선
F. 방과후 기간 지정: 범위 창 버튼 5개·날짜 입력 기본값(이 주 월~금)·잘못된 기간 거부·취소 시 드롭다운 원복
   → 2027-03-02~2027-07-23 저장: 범위 밖 주 블록 0 · 범위 안 화요일 돌봄교실 · '선택 안 함'+기간 지정으로 그 기간만 비우기
G. 날짜 단위 경계(복원된 ranges, 주 중간 시작·종료): 2027-04-07~04-13 하교선 / 2027-04-07~04-13 방과후가 날짜별로 정확히 그려짐
H. Firebase(모의 Firestore) 동기화: 기기 A에서 기간 저장 → meta/config.ttRules.ranges → 새 기기 B 복원 → 같은 기간만 그려짐
I. 폰 390×844 · 412×915: 모달·범위 창 넘침 0px · 콘솔 오류 0건

실행:  python3 test/tt_ranges.py
       배포본 검증: PCAL_BASE=https://.../index.html python3 test/tt_ranges.py
결과·스크린샷: 기본 verification/2026-12-24-tt-ranges/ , PCAL_OUT 로 위치 변경
"""
import datetime as dt
import functools, http.server, json, os, pathlib, socketserver, threading, urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_PORT", "8796"))
OUT = pathlib.Path(os.environ.get("PCAL_OUT") or (ROOT / "verification" / "2026-12-24-tt-ranges"))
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

PRESET = {
    "mon": {"h": "12:40", "d": "13:40"}, "tue": {"h": "13:40", "d": "14:30"},
    "wed": {"h": "13:40", "d": "13:40"}, "thu": {"h": "13:40", "d": "13:40"},
    "fri": {"h": "12:40", "d": "13:40"},
}

SEED_JS = """(()=>{
try{
  if(!localStorage.getItem('__pcal_ranges_seeded')){
    localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
    localStorage.setItem('pcal.kids.events.v1', '[]');
    localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
    localStorage.setItem('pcal.events.v1', '[]');
    localStorage.setItem('pcal.prefs', JSON.stringify({weekStart:0, ttCompare:true, ttTerm:'1',
      ttUpdatedAt:'2026-12-20T00:00:00.000Z', ttRules:null, ttRulesUpdatedAt:'', ttAft:null}));
    localStorage.setItem('pcal.tab.v1','kidWeek');
    localStorage.setItem('__pcal_ranges_seeded','1');
  }
  localStorage.setItem('pcal_demo_purged_v1','1');
  try{ localStorage.removeItem('pcal.fb.v1'); localStorage.removeItem('pcal.url'); }catch(e){}
}catch(e){}
})();"""

# 날짜 단위 경계 — 복원된 ranges 를 그대로 심습니다.
SEED_DAY_JS = """(()=>{
try{
  localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
  localStorage.setItem('pcal.kids.events.v1', '[]');
  localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
  localStorage.setItem('pcal.events.v1', '[]');
  localStorage.setItem('pcal.prefs', JSON.stringify({
    weekStart:0, ttCompare:true, ttTerm:'1',
    ttUpdatedAt:'2026-12-24T00:00:00.000Z',
    ttRulesUpdatedAt:'2026-12-24T00:00:00.000Z',
    ttRules:{base:null, fromWeeks:[], overrides:{}, ranges:[
      {id:'r1', start:'2027-04-07', end:'2027-04-13', data:__PRESET__, createdAt:'2026-12-24T00:00:00.000Z'}]},
    ttAftRulesUpdatedAt:'2026-12-24T00:00:00.000Z',
    ttAftRules:{base:null, fromWeeks:[], overrides:{}, ranges:[
      {id:'a1', start:'2027-04-07', end:'2027-04-13',
       data:{mon:'dol', tue:'care', wed:'dol', thu:'care', fri:'dol'}, createdAt:'2026-12-24T00:00:00.000Z'}]},
    ttAft:null
  }));
  localStorage.setItem('pcal.tab.v1','kidWeek');
  localStorage.setItem('pcal_demo_purged_v1','1');
  try{ localStorage.removeItem('pcal.fb.v1'); localStorage.removeItem('pcal.url'); }catch(e){}
}catch(e){}
})();""".replace("__PRESET__", json.dumps(PRESET))

# ---------------------------------------------------------------- 모의 Firebase SDK (test/firebase.py 와 같음)
CFG = {
    "apiKey": "MOCK-API-KEY-FOR-TEST",
    "authDomain": "mock-project.firebaseapp.com",
    "projectId": "mock-project",
    "storageBucket": "mock-project.appspot.com",
    "messagingSenderId": "1234567890",
    "appId": "1:1234567890:web:abcdef",
}
MOCK_APP = """
const apps=[];
export function initializeApp(cfg){ const a={options:cfg,name:'[DEFAULT]'}; apps.push(a); return a; }
export function getApps(){ return apps.slice(); }
export function getApp(){ return apps[0]; }
export function deleteApp(app){ const i=apps.indexOf(app); if(i>=0) apps.splice(i,1); return Promise.resolve(); }
"""
MOCK_AUTH = """
const listeners=[];
function session(){ try{ return JSON.parse(localStorage.getItem('__fbmock_user')||'null'); }catch(e){ return null; } }
function emit(){ const u=session(); listeners.slice().forEach(function(cb){ setTimeout(function(){ cb(u); },0); }); }
export function getAuth(app){ return {app:app}; }
export function setPersistence(){ return Promise.resolve(); }
export const browserLocalPersistence='local';
export function onAuthStateChanged(auth,cb){ listeners.push(cb); setTimeout(function(){ cb(session()); },0); return function(){ const i=listeners.indexOf(cb); if(i>=0) listeners.splice(i,1); }; }
export class GoogleAuthProvider{ constructor(){ this.params={}; } setCustomParameters(p){ this.params=p||{}; } }
export function signInWithPopup(){
  const u={uid:'uid-test-user',email:'tester@example.com',displayName:'테스터',emailVerified:true};
  localStorage.setItem('__fbmock_user',JSON.stringify(u));
  emit();
  return Promise.resolve({user:u});
}
export function signInWithRedirect(){ const u={uid:'uid-test-user',email:'tester@example.com'}; localStorage.setItem('__fbmock_user',JSON.stringify(u)); emit(); return Promise.resolve(); }
export function getRedirectResult(){ return Promise.resolve(null); }
export function signOut(){ localStorage.removeItem('__fbmock_user'); emit(); return Promise.resolve(); }
"""
MOCK_FS = """
const BASE='/__fb';
export function initializeFirestore(app){ return {app:app,persistent:true}; }
export function getFirestore(app){ return {app:app}; }
export function persistentLocalCache(){ return {}; }
export function persistentMultipleTabManager(){ return {}; }
export function collection(db,...p){ return {kind:'col',path:p.join('/')}; }
export function doc(db,...p){ return {kind:'doc',path:p.join('/')}; }
export function getDoc(ref){
  return fetch(BASE+'/dump').then(function(r){ return r.json(); }).then(function(res){
    const all=(res&&res.docs)||{};
    const cur=all[ref.path];
    return {exists:function(){ return cur!==undefined; }, data:function(){ return cur; }, metadata:{fromCache:false}};
  });
}
export function setDoc(ref,data){
  return fetch(BASE+'/doc?path='+encodeURIComponent(ref.path),
    {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data:data})})
    .then(function(r){ return r.json(); })
    .then(function(r){ if(r&&r.denied) throw Object.assign(new Error('permission-denied'),{code:'permission-denied'}); return r; });
}
export function deleteDoc(ref){
  return fetch(BASE+'/doc?path='+encodeURIComponent(ref.path),{method:'DELETE'})
    .then(function(r){ return r.json(); })
    .then(function(r){ if(r&&r.denied) throw Object.assign(new Error('permission-denied'),{code:'permission-denied'}); return r; });
}
export function onSnapshot(ref,opts,cb,errCb){
  let prev=null, stopped=false, timer=null, sent=false;
  function build(all){
    const prefix=ref.path+'/';
    const ids=Object.keys(all).filter(function(p){ return p.indexOf(prefix)===0 && p.slice(prefix.length).indexOf('/')<0; }).map(function(p){ return p.slice(prefix.length); });
    const cur={}; ids.forEach(function(id){ cur[id]=all[prefix+id]; });
    const changes=[];
    if(prev===null){ ids.forEach(function(id){ changes.push({type:'added',id:id,data:cur[id]}); }); }
    else{
      ids.forEach(function(id){
        if(!(id in prev)) changes.push({type:'added',id:id,data:cur[id]});
        else if(JSON.stringify(prev[id])!==JSON.stringify(cur[id])) changes.push({type:'modified',id:id,data:cur[id]});
      });
      Object.keys(prev).forEach(function(id){ if(!(id in cur)) changes.push({type:'removed',id:id,data:null}); });
    }
    prev=cur;
    return {metadata:{fromCache:false,hasPendingWrites:false},
      docChanges:function(){ return changes.map(function(c){ return {type:c.type,doc:{id:c.id,data:function(){ return c.data; }}}; }); }, docs:[]};
  }
  function tick(){
    if(stopped) return;
    fetch(BASE+'/dump').then(function(r){ return r.json(); }).then(function(res){
      if(stopped) return;
      if(res&&res.denied){ if(errCb) errCb(Object.assign(new Error('permission-denied'),{code:'permission-denied'})); stopped=true; return; }
      const all=(res&&res.docs)||{};
      if(ref.kind==='col'){
        const snap=build(all); const n=snap.docChanges().length;
        if(n||!sent){ sent=true; cb(snap); }
      }else{
        const cur=all[ref.path]; const was=prev; prev=(cur===undefined)?null:cur;
        const changed=(JSON.stringify(was)!==JSON.stringify(prev));
        if(changed||!sent){ sent=true; cb({metadata:{fromCache:false,hasPendingWrites:false}, exists:function(){ return cur!==undefined; }, data:function(){ return cur; }}); }
      }
      timer=setTimeout(tick,120);
    }).catch(function(){ timer=setTimeout(tick,250); });
  }
  tick();
  return function(){ stopped=true; if(timer) clearTimeout(timer); };
}
"""
MOCK_JS = {"firebase-app.js": MOCK_APP, "firebase-auth.js": MOCK_AUTH, "firebase-firestore.js": MOCK_FS}


class MockStore:
    """모의 Firestore — setDoc(merge:true)는 기존 문서에 얕게 합칩니다."""
    def __init__(self):
        self.docs = {}

    def mount(self, ctx):
        def handle_sdk(route):
            url = route.request.url
            for name, body in MOCK_JS.items():
                if url.endswith(name):
                    route.fulfill(status=200, body=body,
                                  headers={"Content-Type": "application/javascript; charset=utf-8",
                                           "Access-Control-Allow-Origin": "*"})
                    return
            route.abort()

        def handle_fb(route):
            req = route.request
            u = urllib.parse.urlparse(req.url)
            if u.path.endswith("/__fb/dump"):
                route.fulfill(status=200, content_type="application/json", body=json.dumps({"docs": self.docs}))
                return
            if "/__fb/doc" in u.path:
                path = urllib.parse.parse_qs(u.query).get("path", [""])[0]
                if req.method == "POST":
                    data = (json.loads(req.post_data or "{}") or {}).get("data") or {}
                    cur = dict(self.docs.get(path) or {})
                    cur.update(data)
                    self.docs[path] = cur
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
                    return
                if req.method == "DELETE":
                    self.docs.pop(path, None)
                    route.fulfill(status=200, content_type="application/json", body=json.dumps({"ok": True}))
                    return
            route.fulfill(status=404, content_type="application/json", body="{}")

        ctx.route("https://www.gstatic.com/firebasejs/**", handle_sdk)
        ctx.route("**/__fb/**", handle_fb)


def sync_seed(tab=True):
    return """(()=>{
try{
  localStorage.setItem('pcal.events.v1','[]');
  localStorage.setItem('pcal.cals.v1', JSON.stringify([{id:'personal',name:'개인',color:'#039be5',visible:true,order:0}]));
  localStorage.setItem('pcal.kids.kids.v1', JSON.stringify([{id:'kid1',name:'아이 1',color:'#3B82F6',updatedAt:''}]));
  localStorage.setItem('pcal.kids.events.v1','[]');
  localStorage.setItem('pcal.fb.v1', %s);
  localStorage.setItem('pcal_demo_purged_v1','1');
  if(%s) localStorage.setItem('pcal.tab.v1','kidWeek');
  try{ localStorage.removeItem('__fbmock_user'); }catch(e){}
}catch(e){}
})();""" % (json.dumps(json.dumps(CFG)), "true" if tab else "false")


def check(name, ok, detail=""):
    report[name] = {"ok": bool(ok), "detail": detail}
    if not ok:
        FAILS.append(f"{name}: {detail}")
    print(("  OK   " if ok else "  FAIL ") + name + ("" if ok else "  ← " + str(detail)[:280]))


def cur_week(page):
    return page.get_attribute("#kidWeek .kwbody", "data-week")


def go_week_abs(page, monday):
    """그 주가 지금 보고 있는 주와 같아질 때까지 ‹ › 로 이동해 data-week 를 확인합니다."""
    page.click('#kidWeek [data-kweek="0"]')
    page.wait_for_timeout(150)
    cur = cur_week(page)
    delta = (dt.date.fromisoformat(monday) - dt.date.fromisoformat(cur)).days // 7
    step = 1 if delta > 0 else -1
    for _ in range(abs(delta)):
        page.click('#kidWeek [data-kweek="%d"]' % step)
        page.wait_for_timeout(70)
    page.wait_for_timeout(220)
    got = cur_week(page)
    assert got == monday, f"주 이동 실패: {got} ≠ {monday}"
    return got


def lines(page):
    return page.evaluate(
        """()=>{const o={}; document.querySelectorAll('#kidWeek .ktto-d[data-ttd]').forEach(d=>{
            o[d.dataset.ttd]=[...d.querySelectorAll('.ktto-hd')].map(x=>x.textContent.trim()); }); return o;}""")


def line_count(page):
    return page.locator("#kidWeek .ktto-h").count()


def selects(page):
    return page.evaluate(
        "()=>{const o={}; document.querySelectorAll('#kidWeek select[data-kaftday]').forEach(s=>{o[s.dataset.kaftday]=s.value;}); return o;}")


def blocks(page):
    return page.evaluate(
        """()=>[...document.querySelectorAll('#kidWeek .kaftb')].map(x=>{
            const col=x.closest('.kcol[data-kcol]');
            return {name:x.querySelector('b').textContent, time:x.querySelector('span').textContent.trim(),
              col:col?col.dataset.kcol:null, cls:x.className};})""")


def rules(page):
    return page.evaluate(
        "()=>{const p=JSON.parse(localStorage.getItem('pcal.prefs')||'{}'); return {r:p.ttRules||null, a:p.ttAftRules||null, ts:p.ttRulesUpdatedAt||'', ats:p.ttAftRulesUpdatedAt||''};}")


def open_modal(page):
    page.click("#ttCompare [data-ttsettings]")
    page.wait_for_timeout(350)
    assert page.locator("#ttModal").is_visible(), "시간 설정 창이 열리지 않았습니다"


def scope_on(page):
    return page.evaluate("()=>{const b=document.querySelector('#ttmScopes [aria-pressed=\"true\"]'); return b?b.textContent.trim():null;}")


def fill(page, changes):
    for (day, who), val in changes.items():
        page.fill('#ttmRows input[data-ttday="%s"][data-ttwho="%s"]' % (day, who), val)


def choose_scope(page, scope):
    page.click('#ttmScopes [data-ttmscope="%s"]' % scope)
    page.wait_for_timeout(120)


def save(page):
    page.click("#ttmSave")
    page.wait_for_timeout(500)


with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])

    # ================================================================ A~D. PC 1440×900 — 기간 목록·저장·수정·삭제
    print("\n== A~D. 기간 설정 (PC 1440×900) ==")
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                              timezone_id="Asia/Seoul", service_workers="block")
    ctx.add_init_script(SEED_JS)
    page = ctx.new_page()
    errors = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(BASE, wait_until="load")
    page.wait_for_timeout(900)

    W0 = go_week_abs(page, (dt.date.today() - dt.timedelta(days=dt.date.today().weekday())).isoformat())
    check("처음엔 전체 기본값(base)으로 이번 주 10선", line_count(page) == 10 and rules(page)["r"]["base"] is not None, line_count(page))

    # ---- A. 기본 '기간 지정' · 저장된 기간 목록 · 전체 기본값 [비우기]
    open_modal(page)
    fri0 = (dt.date.fromisoformat(W0) + dt.timedelta(days=4)).isoformat()
    check("모달 기본 적용 범위 '기간 지정' · 시작/종료=이 주 월~금",
          scope_on(page) == "기간 지정" and page.input_value("#ttmStart") == W0 and page.input_value("#ttmEnd") == fri0,
          (scope_on(page), page.input_value("#ttmStart"), page.input_value("#ttmEnd")))
    sl = page.inner_text("#ttmSavedList")
    check("저장된 기간 목록에 '전체 기본값 (모든 날짜)' 행 + [비우기]", "전체 기본값 (모든 날짜)" in sl
          and page.locator("#ttmSavedList [data-ttclearold]").count() == 1, sl)
    check("기본값이 있으니 '기간 밖 기존 기본값 비우기' 체크가 보이고 켜져 있음",
          page.locator("#ttmOldWrap").is_visible() and page.is_checked("#ttmClearOld"))
    page.screenshot(path=str(OUT / "01-modal-default.png"))
    page.click("#ttmSavedList [data-ttclearold]")
    page.wait_for_timeout(450)
    r = rules(page)["r"]
    check("[비우기] → base null · ranges [] · 목록 비어 있음",
          r["base"] is None and r["ranges"] == [] and "저장된 기간이 없어요" in page.inner_text("#ttmSavedList"), r)
    check("[비우기] → 모달 유지·'기간 밖…비우기' 체크 숨김", page.locator("#ttModal").is_visible()
          and page.locator("#ttmOldWrap").is_hidden())
    page.click("#ttmCancel")
    page.wait_for_timeout(300)
    check("[비우기] 뒤 이번 주·지난 주 모두 0선", line_count(page) == 0, line_count(page))
    go_week_abs(page, (dt.date.fromisoformat(W0) - dt.timedelta(days=7)).isoformat())
    check("지난 주도 0선", line_count(page) == 0, line_count(page))

    # ---- B. 프리셋 → 시각 + 기간 자동 채움
    go_week_abs(page, W0)
    open_modal(page)
    page.click('#ttModal [data-ttpreset="1"]')
    page.wait_for_timeout(200)
    check("1학기 기본값 → 시각·기간(2027-03-01~2027-07-23) 채움",
          page.input_value('#ttmRows input[data-ttday="mon"][data-ttwho="h"]') == "12:40"
          and page.input_value('#ttmRows input[data-ttday="tue"][data-ttwho="d"]') == "14:30"
          and page.input_value("#ttmStart") == "2027-03-01" and page.input_value("#ttmEnd") == "2027-07-23"
          and scope_on(page) == "기간 지정",
          (page.input_value("#ttmStart"), page.input_value("#ttmEnd"), scope_on(page)))
    page.click('#ttModal [data-ttpreset="2"]')
    page.wait_for_timeout(200)
    check("2학기 기본값 → 기간(2027-08-23~2027-12-31) 채움",
          page.input_value("#ttmStart") == "2027-08-23" and page.input_value("#ttmEnd") == "2027-12-31",
          (page.input_value("#ttmStart"), page.input_value("#ttmEnd")))
    page.click("#ttmCancel")
    page.wait_for_timeout(250)

    # ---- C. 전체 기본값을 먼저 다시 세우고(모든 주) → 기간 저장(기존 기본값 비우기 체크)
    open_modal(page)
    page.click('#ttModal [data-ttpreset="1"]')
    choose_scope(page, "all")
    save(page)
    check("모든 주 + 1학기 기본값 → base로 모든 주에 10선", line_count(page) == 10 and rules(page)["r"]["base"] is not None, line_count(page))
    open_modal(page)
    page.click('#ttModal [data-ttpreset="1"]')
    page.fill("#ttmStart", "2027-03-02")
    page.fill("#ttmEnd", "2027-07-23")
    check("기존 기본값이 있으면 비우기 체크가 보이고 켜짐", page.locator("#ttmOldWrap").is_visible() and page.is_checked("#ttmClearOld"))
    page.screenshot(path=str(OUT / "02-modal-range.png"))
    save(page)
    r = rules(page)["r"]
    rng = r["ranges"][0] if r["ranges"] else {}
    check("기간 저장 → ranges 1개(2027-03-02~2027-07-23) · 기존 기본값 비워짐(base null·fromWeeks []·overrides {})",
          len(r["ranges"]) == 1 and rng.get("start") == "2027-03-02" and rng.get("end") == "2027-07-23"
          and r["base"] is None and r["fromWeeks"] == [] and r["overrides"] == {}, r)
    check("기간 데이터는 넣은 시각(1학기 기본값) 그대로", rng.get("data", {}).get("tue") == {"h": "13:40", "d": "14:30"}
          and rng.get("data", {}).get("mon") == {"h": "12:40", "d": "13:40"}, rng.get("data"))
    check("저장 안내 토스트", "2027-03-02 ~ 2027-07-23" in page.inner_text("#toast"), page.inner_text("#toast"))
    check("지금 보는 2026-12 주 → 0선", line_count(page) == 0, line_count(page))
    page.screenshot(path=str(OUT / "03-range-outside-today.png"))

    go_week_abs(page, "2027-02-22")
    check("2027-02-22 주(02-28 포함, 이전) → 0선", line_count(page) == 0 and all(v == [] for v in lines(page).values()), lines(page))
    page.screenshot(path=str(OUT / "04-range-outside-feb.png"))

    go_week_abs(page, "2027-03-01")
    lg = lines(page)
    check("2027-03-01 주: 월(03-01, 기간 밖) 0선", lg.get("mon") == [], lg)
    check("2027-03-01 주: 화~금(03-02~03-05) 각 2선 (주중 시작 경계)",
          lg.get("tue") == ["13:40", "14:30"] and lg.get("wed") == ["13:40", "13:40"]
          and lg.get("thu") == ["13:40", "13:40"] and lg.get("fri") == ["12:40", "13:40"], lg)
    check("2027-03-01 주 선은 8개", line_count(page) == 8, line_count(page))
    page.screenshot(path=str(OUT / "05-range-start-boundary.png"))

    go_week_abs(page, "2027-07-19")
    check("2027-07-19 주: 월~금 모두 2선(07-23 금 포함)", line_count(page) == 10
          and all(len(v) == 2 for v in lines(page).values()), lines(page))
    go_week_abs(page, "2027-07-26")
    check("2027-07-26 주(07-24 이후) → 0선", line_count(page) == 0, line_count(page))
    page.screenshot(path=str(OUT / "06-range-after-end.png"))

    # ---- D. 저장된 기간 [수정] · [삭제]
    go_week_abs(page, "2027-03-01")
    open_modal(page)
    sl = page.inner_text("#ttmSavedList")
    check("저장된 기간 목록에 '2027-03-02 ~ 2027-07-23' + [수정][삭제]", "2027-03-02 ~ 2027-07-23" in sl
          and page.locator("#ttmSavedList [data-ttedit]").count() == 1 and page.locator("#ttmSavedList [data-ttdel]").count() == 1, sl)
    page.screenshot(path=str(OUT / "07-modal-saved-list.png"))
    page.click("#ttmSavedList [data-ttedit]")
    page.wait_for_timeout(300)
    check("[수정] → 그 기간 데이터·날짜 불러옴 · 저장 버튼 '기간 수정' · 안내 표시",
          page.input_value('#ttmRows input[data-ttday="mon"][data-ttwho="h"]') == "12:40"
          and page.input_value("#ttmStart") == "2027-03-02" and page.input_value("#ttmEnd") == "2027-07-23"
          and page.inner_text("#ttmSave").strip() == "기간 수정" and page.locator("#ttmEditNote").is_visible(),
          (page.input_value("#ttmStart"), page.inner_text("#ttmSave")))
    fill(page, {("mon", "h"): "12:20"})
    save(page)
    r = rules(page)["r"]
    check("[수정] 저장 → ranges 여전히 1개 · 같은 id · 월 첫째 12:20",
          len(r["ranges"]) == 1 and r["ranges"][0]["id"] == rng.get("id") and r["ranges"][0]["start"] == "2027-03-02"
          and r["ranges"][0]["data"]["mon"]["h"] == "12:20", r["ranges"])
    go_week_abs(page, "2027-03-08")
    check("[수정] 기간 안(2027-03-08 주) 월 12:20/13:40 반영", lines(page).get("mon") == ["12:20", "13:40"], lines(page))
    go_week_abs(page, "2027-02-22")
    check("[수정] 기간 밖은 여전히 0선", line_count(page) == 0, line_count(page))

    go_week_abs(page, "2027-03-08")
    open_modal(page)
    page.click("#ttmSavedList [data-ttdel]")
    page.wait_for_timeout(450)
    r = rules(page)["r"]
    check("[삭제] → ranges [] · 목록 비어 있음", r["ranges"] == [] and "저장된 기간이 없어요" in page.inner_text("#ttmSavedList"), r)
    page.click("#ttmCancel")
    page.wait_for_timeout(300)
    check("[삭제] → 그 기간(2027-03-08 주)도 0선", line_count(page) == 0, line_count(page))

    # ================================================================ F. 방과후·돌봄 기간 지정 (같은 PC 문맥)
    print("\n== F. 방과후·돌봄 기간 지정 ==")
    go_week_abs(page, "2027-03-01")
    page.locator('#kidWeek select[data-kaftday="tue"]').select_option("dol")
    page.wait_for_timeout(350)
    assert page.locator("#scope").is_visible(), "방과후 범위 창이 뜨지 않았습니다"
    labs = [b.inner_text().strip() for b in page.locator("#scopeFoot button").all()]
    check("방과후 범위 창 버튼 5개(기간 지정/이 주간만/이 주간 및 향후 일정/모든 일정/취소)",
          labs == ["기간 지정", "이 주간만", "이 주간 및 향후 일정", "모든 일정", "취소"], labs)
    check("범위 창 인라인 날짜 입력 기본값 = 보고 있는 주 월~금(2027-03-01~2027-03-05)",
          page.locator("#ttsRange").is_visible() and page.input_value("#ttsStart") == "2027-03-01"
          and page.input_value("#ttsEnd") == "2027-03-05",
          (page.input_value("#ttsStart"), page.input_value("#ttsEnd")))
    page.screenshot(path=str(OUT / "08-aft-scope-dialog.png"))
    # 잘못된 기간(시작>종료)은 거부하고 창을 유지
    page.fill("#ttsStart", "2027-03-05")
    page.fill("#ttsEnd", "2027-03-01")
    page.click('#scopeFoot [data-ttscope="range"]')
    page.wait_for_timeout(300)
    check("시작일이 종료일보다 늦으면 거부 — 창 유지·안내", page.locator("#scope").is_visible()
          and "늦어요" in page.inner_text("#toast"), page.inner_text("#toast"))
    # 취소 → 드롭다운 원래 값으로 · 저장값 그대로
    before = page.evaluate("()=>localStorage.getItem('pcal.prefs')")
    page.click('#scopeFoot [data-ttscope="cancel"]')
    page.wait_for_timeout(300)
    check("범위 창 취소 → 창 닫힘 · 화요일 드롭다운 원복('') · 저장값 그대로",
          page.locator("#scope").is_hidden() and selects(page).get("tue") == ""
          and page.evaluate("()=>localStorage.getItem('pcal.prefs')") == before, selects(page))
    # 다시 기간 지정 2027-03-02 ~ 2027-07-23
    page.locator('#kidWeek select[data-kaftday="tue"]').select_option("dol")
    page.wait_for_timeout(320)
    page.fill("#ttsStart", "2027-03-02")
    page.fill("#ttsEnd", "2027-07-23")
    page.click('#scopeFoot [data-ttscope="range"]')
    page.wait_for_timeout(520)
    a = rules(page)["a"]
    arng = a["ranges"][0] if a["ranges"] else {}
    check("방과후 기간 지정 저장 → ttAftRules.ranges 1개(2027-03-02~2027-07-23 · data.tue=dol)",
          len(a["ranges"]) == 1 and arng.get("start") == "2027-03-02" and arng.get("end") == "2027-07-23"
          and arng.get("data", {}).get("tue") == "dol"
          and (a["base"] is None or all(v == "" for v in a["base"].values())), a)
    bl = blocks(page)
    check("2027-03-01 주: 화(03-02)에만 돌봄교실 블록(13:40~17:00)", len(bl) == 1
          and bl[0]["col"] == "2027-03-02" and bl[0]["name"] == "돌봄교실" and bl[0]["time"] == "13:40~17:00", bl)
    check("2027-03-01 주 드롭다운: 화요일만 돌봄교실", selects(page).get("tue") == "dol"
          and all(v == "" for k, v in selects(page).items() if k != "tue"), selects(page))
    page.screenshot(path=str(OUT / "09-aft-range-week.png"))

    go_week_abs(page, "2027-02-22")
    check("2027-02-22 주: 방과후 블록 0 · 드롭다운 모두 비어 있음", blocks(page) == [] and all(v == "" for v in selects(page).values()),
          (blocks(page), selects(page)))
    go_week_abs(page, "2027-07-19")
    bl = blocks(page)
    check("2027-07-19 주: 화(07-20) 돌봄교실 블록 1개", len(bl) == 1 and bl[0]["col"] == "2027-07-20" and bl[0]["name"] == "돌봄교실", bl)
    page.screenshot(path=str(OUT / "10-aft-range-jul.png"))
    go_week_abs(page, "2027-07-26")
    check("2027-07-26 주(07-24 이후): 방과후 블록 0", blocks(page) == [] and all(v == "" for v in selects(page).values()), (blocks(page), selects(page)))

    # '선택 안 함' + 기간 지정 → 그 기간만 깔끔하게 비우기
    go_week_abs(page, "2027-07-19")
    page.locator('#kidWeek select[data-kaftday="tue"]').select_option("")
    page.wait_for_timeout(320)
    assert page.locator("#scope").is_visible()
    check("삭제 범위 창 제목 '방과후·돌봄 지우기'", "지우기" in page.inner_text("#scopeTitle"), page.inner_text("#scopeTitle"))
    page.fill("#ttsStart", "2027-03-02")
    page.fill("#ttsEnd", "2027-07-23")
    page.click('#scopeFoot [data-ttscope="range"]')
    page.wait_for_timeout(520)
    a = rules(page)["a"]
    check("선택 안 함 + 기간 지정 → 새 범위(빈 데이터)가 그 기간 방과후를 지움(ranges 2개)",
          len(a["ranges"]) == 2 and a["ranges"][-1]["data"] == {"mon": "", "tue": "", "wed": "", "thu": "", "fri": ""}, a["ranges"])
    check("2027-07-19 주: 방과후 블록 0", blocks(page) == [] and selects(page).get("tue") == "", (blocks(page), selects(page)))
    go_week_abs(page, "2027-03-01")
    check("2027-03-01 주도 방과후 블록 0", blocks(page) == [], blocks(page))
    check("PC 콘솔 오류 0건", len(errors) == 0, errors[:4])
    report["errors-desktop"] = errors[:4]
    ctx.close()

    # ================================================================ E. 끝 경계(주중 종료) — 새 문맥
    print("\n== E. 기간 끝이 주 중간(수~금) ==")
    ctxE = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                               timezone_id="Asia/Seoul", service_workers="block")
    ctxE.add_init_script(SEED_JS.replace("__pcal_ranges_seeded", "__pcal_ranges_seededE"))
    pgE = ctxE.new_page()
    errE = []
    pgE.on("console", lambda m: errE.append(m.text) if m.type == "error" else None)
    pgE.on("pageerror", lambda e: errE.append(str(e)))
    pgE.goto(BASE, wait_until="load")
    pgE.wait_for_timeout(900)
    open_modal(pgE)
    pgE.fill("#ttmStart", "2027-05-05")
    pgE.fill("#ttmEnd", "2027-05-07")
    check("E: 기본값이 있으면 비우기 체크 보임", pgE.locator("#ttmOldWrap").is_visible() and pgE.is_checked("#ttmClearOld"))
    save(pgE)
    go_week_abs(pgE, "2027-05-03")
    lg = lines(pgE)
    check("2027-05-03 주: 월·화(기간 전) 0선", lg.get("mon") == [] and lg.get("tue") == [], lg)
    check("2027-05-03 주: 수~금(05-05~05-07) 각 2선", lg.get("wed") == ["13:40", "13:40"] and lg.get("thu") == ["13:40", "13:40"]
          and lg.get("fri") == ["12:40", "13:40"], lg)
    check("2027-05-03 주 선 6개", line_count(pgE) == 6, line_count(pgE))
    pgE.screenshot(path=str(OUT / "11-end-boundary-midweek.png"))
    go_week_abs(pgE, "2027-04-26")
    check("2027-04-26 주 0선", line_count(pgE) == 0, line_count(pgE))
    go_week_abs(pgE, "2027-05-10")
    check("2027-05-10 주 0선", line_count(pgE) == 0, line_count(pgE))
    check("E: 콘솔 오류 0건", len(errE) == 0, errE[:4])
    ctxE.close()

    # ================================================================ G. 날짜 단위 경계(복원된 ranges)
    print("\n== G. 날짜 단위 경계 (주 중간 시작·종료) ==")
    ctxG = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                               timezone_id="Asia/Seoul", service_workers="block")
    ctxG.add_init_script(SEED_DAY_JS)
    pgG = ctxG.new_page()
    errG = []
    pgG.on("console", lambda m: errG.append(m.text) if m.type == "error" else None)
    pgG.on("pageerror", lambda e: errG.append(str(e)))
    pgG.goto(BASE, wait_until="load")
    pgG.wait_for_timeout(900)
    check("G: 복원된 ranges 유지(하교 1개·방과후 1개)",
          len(rules(pgG)["r"]["ranges"]) == 1 and len(rules(pgG)["a"]["ranges"]) == 1, rules(pgG))
    go_week_abs(pgG, "2027-04-05")
    lg = lines(pgG)
    check("2027-04-05 주: 월·화(04-05·04-06, 기간 전) 0선", lg.get("mon") == [] and lg.get("tue") == [], lg)
    check("2027-04-05 주: 수·목·금(04-07~04-09) 각 2선", lg.get("wed") == ["13:40", "13:40"] and lg.get("thu") == ["13:40", "13:40"]
          and lg.get("fri") == ["12:40", "13:40"], lg)
    bl = blocks(pgG)
    check("2027-04-05 주 방과후: 수(04-07) 돌봄·목(04-08) 맞춤형·금(04-09) 돌봄 — 월·화 없음",
          [(b["col"], b["name"]) for b in bl] == [("2027-04-07", "돌봄교실"), ("2027-04-08", "초1,2 맞춤형"), ("2027-04-09", "돌봄교실")],
          [(b["col"], b["name"]) for b in bl])
    check("2027-04-05 주 방과후 드롭다운도 수·목·금만", selects(pgG).get("mon") == "" and selects(pgG).get("tue") == ""
          and selects(pgG).get("wed") == "dol" and selects(pgG).get("thu") == "care" and selects(pgG).get("fri") == "dol", selects(pgG))
    pgG.screenshot(path=str(OUT / "12-day-boundary-week1.png"))

    go_week_abs(pgG, "2027-04-12")
    lg = lines(pgG)
    check("2027-04-12 주: 월·화(04-12·04-13, 기간 끝) 2선 · 수~금 0선",
          lg.get("mon") == ["12:40", "13:40"] and lg.get("tue") == ["13:40", "14:30"]
          and lg.get("wed") == [] and lg.get("thu") == [] and lg.get("fri") == [], lg)
    bl = blocks(pgG)
    check("2027-04-12 주 방과후: 월(04-12) 돌봄·화(04-13) 맞춤형 2개 · 수~금(기간 끝 뒤) 블록 0",
          [(b["col"], b["name"]) for b in bl] == [("2027-04-12", "돌봄교실"), ("2027-04-13", "초1,2 맞춤형")],
          [(b["col"], b["name"]) for b in bl])
    pgG.screenshot(path=str(OUT / "13-day-boundary-week2.png"))

    go_week_abs(pgG, "2027-04-19")
    check("2027-04-19 주: 하교선 0 · 방과후 블록 0 · 드롭다운 모두 빔",
          line_count(pgG) == 0 and blocks(pgG) == [] and all(v == "" for v in selects(pgG).values()),
          (line_count(pgG), blocks(pgG), selects(pgG)))
    check("G: 콘솔 오류 0건", len(errG) == 0, errG[:4])
    ctxG.close()

    # ================================================================ H. Firebase 동기화(모의 Firestore)
    print("\n== H. Firebase 동기화 — 기간 저장 → 다른 기기 복원 ==")
    store = MockStore()
    ctxA = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                               timezone_id="Asia/Seoul", service_workers="block")
    store.mount(ctxA)
    ctxA.add_init_script(sync_seed(tab=True))
    pgA = ctxA.new_page()
    errA = []
    pgA.on("console", lambda m: errA.append(m.text) if m.type == "error" and "__fb/" not in m.text and "Failed to fetch" not in m.text else None)
    pgA.on("pageerror", lambda e: errA.append(str(e)))
    pgA.goto(BASE, wait_until="load")
    pgA.wait_for_timeout(900)
    assert pgA.locator("#fbGate").is_visible(), "모의 Firebase 잠금 화면이 없습니다"
    pgA.click("#fbgLogin")
    pgA.wait_for_timeout(2200)
    check("기기 A: 모의 로그인 → 잠금 해제", pgA.locator("#fbGate").is_hidden())
    if pgA.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") != "true":
        pgA.click("#ttCompare .ttc-toggle")
        pgA.wait_for_timeout(600)
    open_modal(pgA)
    pgA.click('#ttModal [data-ttpreset="1"]')
    pgA.fill("#ttmStart", "2027-03-02")
    pgA.fill("#ttmEnd", "2027-07-23")
    save(pgA)
    pgA.wait_for_timeout(900)
    doc = store.docs.get("users/uid-test-user/meta/config") or {}
    tr = doc.get("ttRules") or {}
    rr = (tr.get("ranges") or [{}])[0]
    check("기기 A 저장 → meta/config.ttRules.ranges에 2027-03-02~2027-07-23",
          rr.get("start") == "2027-03-02" and rr.get("end") == "2027-07-23"
          and (rr.get("data") or {}).get("tue") == {"h": "13:40", "d": "14:30"}, rr)
    check("meta/config.ttRulesUpdatedAt 비어 있지 않음 · ttCompare true",
          bool(doc.get("ttRulesUpdatedAt")) and doc.get("ttCompare") is True, (doc.get("ttRulesUpdatedAt"), doc.get("ttCompare")))
    check("기기 A 콘솔 오류 0건", len(errA) == 0, errA[:4])
    pgA.screenshot(path=str(OUT / "14-sync-device-a.png"))
    ctxA.close()

    ctxB = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                               timezone_id="Asia/Seoul", service_workers="block")
    store.mount(ctxB)
    ctxB.add_init_script(sync_seed(tab=False))
    pgB = ctxB.new_page()
    errB = []
    pgB.on("console", lambda m: errB.append(m.text) if m.type == "error" and "__fb/" not in m.text and "Failed to fetch" not in m.text else None)
    pgB.on("pageerror", lambda e: errB.append(str(e)))
    pgB.goto(BASE, wait_until="load")
    pgB.wait_for_timeout(900)
    pgB.click("#fbgLogin")
    pgB.wait_for_timeout(3200)
    rb = rules(pgB)
    check("기기 B: 클라우드에서 ttRules(ranges) 복원", len((rb["r"] or {}).get("ranges") or []) == 1
          and rb["r"]["ranges"][0]["start"] == "2027-03-02" and rb["r"]["base"] is None, rb["r"])
    pgB.click('#tabBar [data-tab="kidWeek"]')
    pgB.wait_for_timeout(700)
    if pgB.locator("#ttCompare .ttc-toggle").get_attribute("aria-checked") != "true":
        pgB.click("#ttCompare .ttc-toggle")
        pgB.wait_for_timeout(500)
    go_week_abs(pgB, "2027-03-01")
    check("기기 B 2027-03-01 주: 월 0선 · 화~금 2선(8선)", line_count(pgB) == 8 and lines(pgB).get("mon") == [], lines(pgB))
    go_week_abs(pgB, "2027-02-22")
    check("기기 B 2027-02-22 주: 0선", line_count(pgB) == 0, line_count(pgB))
    go_week_abs(pgB, "2027-07-26")
    check("기기 B 2027-07-26 주: 0선", line_count(pgB) == 0, line_count(pgB))
    check("기기 B 콘솔 오류 0건", len(errB) == 0, errB[:4])
    report["errors-sync"] = (errA + errB)[:4]
    pgB.screenshot(path=str(OUT / "15-sync-device-b.png"))
    ctxB.close()

    # ================================================================ I. 폰 390×844 · 412×915 — 모달·범위 창 넘침 0px
    print("\n== I. 폰 모달·범위 창 넘침 ==")
    for vlabel, vw, vh in (("390x844", 390, 844), ("412x915", 412, 915)):
        ctxM = browser.new_context(viewport={"width": vw, "height": vh}, locale="ko-KR",
                                   timezone_id="Asia/Seoul", device_scale_factor=2, service_workers="block")
        ctxM.add_init_script(SEED_JS.replace("__pcal_ranges_seeded", "__pcal_ranges_seeded_" + vlabel))
        pgM = ctxM.new_page()
        errM = []
        pgM.on("console", lambda m: errM.append(m.text) if m.type == "error" else None)
        pgM.on("pageerror", lambda e: errM.append(str(e)))
        pgM.goto(BASE, wait_until="load")
        pgM.wait_for_timeout(1000)
        open_modal(pgM)
        pgM.evaluate("()=>{try{localStorage.setItem('__x','1');}catch(e){}}")
        met = pgM.evaluate(
            """()=>{const de=document.documentElement;
                const card=document.querySelector('#ttModal .ttm-card').getBoundingClientRect();
                const body=document.querySelector('#ttModal .ttm-body');
                const out=[...document.querySelectorAll('#ttModal *')].filter(e=>{if(e.closest('[hidden]'))return false;
                  const r=e.getBoundingClientRect(); if(!r.width&&!r.height)return false; return r.right>de.clientWidth+1||r.left<-1;});
                const clipped=[...document.querySelectorAll('#ttModal .ttm-sbtn, #ttModal .ttm-d, #ttModal .ttm-scope, #ttmSave, #ttmCancel')]
                  .filter(e=>{if(e.closest('[hidden]'))return false; const r=e.getBoundingClientRect(); return r.right>card.right+1||r.left<card.left-1;});
                return {cardH:Math.round(card.height), vh:innerHeight, cardW:Math.round(card.width), vw:de.clientWidth,
                  docOver:de.scrollHeight-innerHeight, outX:out.length, clipped:clipped.length,
                  bodyScroll:body.scrollHeight>body.clientHeight+1, footVisible:(()=>{const r=document.querySelector('#ttmSave').getBoundingClientRect(); return r.bottom<=innerHeight+1&&r.top>=0;})()};}"""
        )
        check(f"폰 {vlabel} 모달: 카드가 화면 안에 들어옴 · 가로 넘침 0 · 버튼 잘림 0 · 저장 버튼 보임",
              met["cardH"] <= met["vh"] and met["cardW"] <= met["vw"] and met["outX"] == 0 and met["clipped"] == 0
              and met["footVisible"] and met["docOver"] == 0, met)
        pgM.screenshot(path=str(OUT / f"16-mobile-modal-{vlabel}.png"))
        pgM.click("#ttModal [data-ttpreset='1']")
        pgM.wait_for_timeout(200)
        pgM.fill("#ttmStart", "2027-03-02")
        pgM.fill("#ttmEnd", "2027-07-23")
        pgM.click("#ttmSave")
        pgM.wait_for_timeout(500)
        check(f"폰 {vlabel}: 기간 저장 → 이번 주 0선", line_count(pgM) == 0 and len(rules(pgM)["r"]["ranges"]) == 1,
              (line_count(pgM), rules(pgM)["r"]))
        pgM.locator('#kidWeek select[data-kaftday="tue"]').select_option("dol")
        pgM.wait_for_timeout(350)
        met2 = pgM.evaluate(
            """()=>{const de=document.documentElement;
                const card=document.querySelector('#scope .modal-card').getBoundingClientRect();
                const out=[...document.querySelectorAll('#scope *')].filter(e=>{if(e.closest('[hidden]'))return false;
                  const r=e.getBoundingClientRect(); if(!r.width&&!r.height)return false; return r.right>de.clientWidth+1||r.left<-1;});
                return {cardH:Math.round(card.height), vh:innerHeight, cardW:Math.round(card.width), vw:de.clientWidth, outX:out.length};}"""
        )
        check(f"폰 {vlabel} 범위 창: 화면 안 · 가로 넘침 0", met2["cardH"] <= met2["vh"] and met2["cardW"] <= met2["vw"]
              and met2["outX"] == 0, met2)
        pgM.screenshot(path=str(OUT / f"17-mobile-scope-{vlabel}.png"))
        pgM.click('#scopeFoot [data-ttscope="cancel"]')
        pgM.wait_for_timeout(250)
        check(f"폰 {vlabel} 콘솔 오류 0건", len(errM) == 0, errM[:4])
        report[f"errors-mobile-{vlabel}"] = errM[:4]
        ctxM.close()

    browser.close()

(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("\n결과:", "전부 통과" if not FAILS else f"{len(FAILS)}건 실패")
for f in FAILS:
    print(" -", f)
print("스크린샷·리포트:", OUT)
raise SystemExit(1 if FAILS else 0)
