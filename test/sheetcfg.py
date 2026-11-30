"""
내 캘린더 — 「피클」 시트 Inbox 동기화 검증 (Playwright)
================================================================
실제 Firebase·Apps Script 없이 앱 코드를 그대로 돌려 봅니다.
· Firebase Web SDK(gstatic CDN)는 모의 SDK로, Firestore는 이 파일의 모의 서버로 대체합니다.
· Apps Script `/exec` 도 모의 응답(JSONP)으로 대체합니다(`load`·`ping`·`deleteEvent`).

확인 항목
  1. Firebase 모드에서 시트 주소를 넣으면 클라우드 설정(users/{uid}/meta/config)에 남는다
  2. #s= 없이 열린 새 기기(폰 홈 화면 앱)가 그 설정에서 시트 주소를 이어받고
     `pickle-` 일정을 즉시 당겨온다
  3. Firebase 모드에서도 설정의 시트 주소 칸·연결 단추가 열려 있고, 넣으면 바로 반영된다
  4. 동기화 단추(수동)를 누르면 45초 제한을 기다리지 않고 바로 당겨온다
  5. 콘솔 오류 0건

실행: python3 test/sheetcfg.py
결과·스크린샷: verification/sheetcfg/ (PCAL_SC_OUT 으로 위치 변경)
"""
import datetime as dt
import functools
import http.server
import json
import os
import pathlib
import socketserver
import threading
import time
import urllib.parse

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_SC_PORT", "8797"))
OUT = pathlib.Path(os.environ.get("PCAL_SC_OUT") or (ROOT / "verification" / "sheetcfg"))
OUT.mkdir(parents=True, exist_ok=True)

TODAY = dt.date.today()


def ymd(days):
    return (TODAY + dt.timedelta(days=days)).isoformat()


# ---------------------------------------------------------------- 모의 Firestore
class Store:
    def __init__(self):
        self.docs = {}
        self.lock = threading.Lock()

    def snapshot(self):
        with self.lock:
            return {k: json.loads(json.dumps(v)) for k, v in self.docs.items()}

    def put(self, path, data):
        with self.lock:
            self.docs[path] = data

    def drop(self, path):
        with self.lock:
            self.docs.pop(path, None)


STORE = Store()


class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:  # noqa: BLE001
            return {}

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/__fb/dump":
            return self._json({"docs": STORE.snapshot(), "denied": False})
        if u.path == "/__fb/stats":
            return self._json({"paths": sorted(STORE.snapshot().keys())})
        return super().do_GET()

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/__fb/doc":
            q = urllib.parse.parse_qs(u.query)
            path = (q.get("path") or [""])[0]
            STORE.put(path, self._body().get("data") or {})
            return self._json({"ok": True})
        if u.path == "/__fb/reset":
            with STORE.lock:
                STORE.docs.clear()
            return self._json({"ok": True})
        return self._json({"ok": False, "error": "unknown"}, 404)

    def do_DELETE(self):
        u = urllib.parse.urlparse(self.path)
        if u.path == "/__fb/doc":
            q = urllib.parse.parse_qs(u.query)
            STORE.drop((q.get("path") or [""])[0])
            return self._json({"ok": True})
        return self._json({"ok": False, "error": "unknown"}, 404)


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Handler, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

BASE = f"http://127.0.0.1:{PORT}/index.html"

# ---------------------------------------------------------------- 모의 Apps Script 시트
SHEET_A = "https://script.google.com/macros/s/MOCK_DEPLOY_A/exec"
SHEET_B = "https://script.google.com/macros/s/MOCK_DEPLOY_B/exec"


class Sheet:
    def __init__(self, rows):
        self.rows = rows
        self.loads = 0
        self.deletes = []

    def rows_of(self):
        return list(self.rows)


SHEETS = {}


def pickle_row(i, title, start):
    return {"id": i, "title": title, "start": start, "end": start, "allDay": "Y",
            "repeat": "none", "rrule": "", "calId": "피클", "location": "", "memo": ""}


SHEETS[SHEET_A] = Sheet([pickle_row("pickle-chef-20261130", "🍳 [집밥] 바지락미역국", "2026-11-30")])
SHEETS[SHEET_B] = Sheet([pickle_row("pickle-outing-20261205", "🎪 [주말 나들이 후보] 서울숲", "2026-12-05")])

# ---------------------------------------------------------------- 모의 Firebase SDK
MOCK_APP = r"""
const apps=[];
export function initializeApp(cfg){ const a={options:cfg,name:'[DEFAULT]'}; apps.push(a); return a; }
export function getApps(){ return apps.slice(); }
export function getApp(){ return apps[0]; }
export function deleteApp(app){ const i=apps.indexOf(app); if(i>=0) apps.splice(i,1); return Promise.resolve(); }
"""

MOCK_AUTH = r"""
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
export function signInWithRedirect(){ return signInWithPopup(); }
export function getRedirectResult(){ return Promise.resolve(null); }
export function signOut(){ localStorage.removeItem('__fbmock_user'); emit(); return Promise.resolve(); }
"""

MOCK_FS = r"""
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
    return {exists:function(){ return cur!==undefined; }, data:function(){ return cur; },
            metadata:{fromCache:false}};
  });
}
export function setDoc(ref,data){
  return fetch(BASE+'/doc?path='+encodeURIComponent(ref.path),
    {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data:data})})
    .then(function(r){ return r.json(); });
}
export function deleteDoc(ref){
  return fetch(BASE+'/doc?path='+encodeURIComponent(ref.path),{method:'DELETE'})
    .then(function(r){ return r.json(); });
}
export function onSnapshot(ref,opts,cb,errCb){
  let prev=null, stopped=false, timer=null, sent=false;
  function build(all){
    const prefix=ref.path+'/';
    const ids=Object.keys(all).filter(function(p){
      return p.indexOf(prefix)===0 && p.slice(prefix.length).indexOf('/')<0;
    }).map(function(p){ return p.slice(prefix.length); });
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
      docChanges:function(){ return changes.map(function(c){ return {type:c.type,doc:{id:c.id,data:function(){ return c.data; }}}; }); },
      docs:[]};
  }
  function tick(){
    if(stopped) return;
    fetch(BASE+'/dump').then(function(r){ return r.json(); }).then(function(res){
      if(stopped) return;
      const all=(res&&res.docs)||{};
      if(ref.kind==='col'){
        const snap=build(all);
        if(snap.docChanges().length||!sent){ sent=true; cb(snap); }
      }else{
        const cur=all[ref.path];
        const was=prev;
        prev=(cur===undefined)?null:cur;
        if(JSON.stringify(was)!==JSON.stringify(prev)||!sent){
          sent=true;
          cb({metadata:{fromCache:false,hasPendingWrites:false},
              exists:function(){ return cur!==undefined; },
              data:function(){ return cur; }});
        }
      }
      timer=setTimeout(tick,120);
    }).catch(function(){ timer=setTimeout(tick,250); });
  }
  tick();
  return function(){ stopped=true; if(timer) clearTimeout(timer); };
}
"""

MOCK_JS = {"firebase-app.js": MOCK_APP, "firebase-auth.js": MOCK_AUTH, "firebase-firestore.js": MOCK_FS}

CFG = {
    "apiKey": "MOCK-API-KEY-FOR-TEST",
    "authDomain": "mock-project.firebaseapp.com",
    "projectId": "mock-project",
    "storageBucket": "mock-project.appspot.com",
    "messagingSenderId": "1234567890",
    "appId": "1:1234567890:web:abcdef",
}

from playwright.sync_api import sync_playwright  # noqa: E402

CALS = [
    {"id": "personal", "name": "개인", "color": "#039be5", "visible": True, "order": 0},
    {"id": "family", "name": "가족", "color": "#33b679", "visible": True, "order": 1},
]

report, errors, failures = {}, [], []


def step(name, fn):
    try:
        fn()
        report[name] = "ok"
        print(f"  ✓ {name}", flush=True)
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {type(exc).__name__}: {str(exc)[:400]}")
        report[name] = "FAIL"
        print(f"  ✗ {name}: {type(exc).__name__}: {str(exc)[:300]}", flush=True)


def mount(ctx):
    def fb_route(route):
        url = route.request.url
        for name, body in MOCK_JS.items():
            if url.endswith(name):
                route.fulfill(status=200, body=body,
                              headers={"Content-Type": "application/javascript; charset=utf-8",
                                       "Access-Control-Allow-Origin": "*"})
                return
        route.abort()

    def sheet_route(route):
        url = route.request.url
        q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        cb = (q.get("callback") or [""])[0]
        action = (q.get("action") or [""])[0]
        base = url.split("?")[0]
        sheet = SHEETS.get(base)
        if sheet is None:
            route.fulfill(status=404, body="")
            return
        payload = {"ok": False, "error": "unknown"}
        if action == "load":
            sheet.loads += 1
            payload = {"ok": True, "backend": "mock", "events": sheet.rows_of(), "calendars": []}
        elif action == "ping":
            payload = {"ok": True, "version": "mock-sheet"}
        elif action == "deleteEvent":
            d = json.loads((q.get("d") or ["{}"])[0])
            sheet.deletes.append(d.get("id"))
            sheet.rows = [r for r in sheet.rows if r.get("id") != d.get("id")]
            payload = {"ok": True}
        body = f'window[{json.dumps(cb)}]({json.dumps(payload, ensure_ascii=False)});'
        route.fulfill(status=200, body=body,
                      headers={"Content-Type": "application/javascript; charset=utf-8"})

    ctx.route("https://www.gstatic.com/firebasejs/**", fb_route)
    ctx.route("https://script.google.com/**", sheet_route)


def seed(ctx, url=None):
    js = """
    try {
      if(!localStorage.getItem('__scseeded')){
        localStorage.setItem('pcal.cals.v1', %s);
        localStorage.setItem('__scseeded','1');
      }
      localStorage.setItem('pcal_demo_purged_v1','1');
      localStorage.setItem('pcal.fb.v1', %s);
      %s
      localStorage.removeItem('pcal.inbox.done');
    } catch(e) {}
    localStorage.setItem('__fbmock_user', JSON.stringify({uid:'uid-test-user',email:'tester@example.com'}));
    """ % (json.dumps(json.dumps(CALS)), json.dumps(json.dumps(CFG)),
           ("localStorage.setItem('pcal.url', %s);" % json.dumps(url)) if url else "")
    ctx.add_init_script(js)


def local_events(page):
    return page.evaluate("JSON.parse(localStorage.getItem('pcal.events.v1')||'[]')")


def meta_doc():
    return STORE.snapshot().get("users/uid-test-user/meta/config")


with sync_playwright() as pw:
    browser = pw.chromium.launch()

    # ============================================================ 1) 시트 주소를 아는 기기 → 클라우드 설정 저장 + 흡수
    c1 = browser.new_context(viewport={"width": 1280, "height": 800}, locale="ko-KR", service_workers="block")
    mount(c1)
    seed(c1, SHEET_A)
    p1 = c1.new_page()
    p1.on("pageerror", lambda e: errors.append(f"[pc.pageerror] {e}"))
    p1.on("console", lambda m: errors.append(f"[pc.console] {m.text}") if m.type == "error" else None)
    p1.goto(BASE, wait_until="load")
    p1.wait_for_timeout(2200)

    def pc_saves_meta():
        md = meta_doc()
        report["meta_after_pc"] = md
        assert md and md.get("sheetUrl") == SHEET_A, md
        assert md.get("updatedAt")
        ids = [e["id"] for e in local_events(p1)]
        report["pc_events"] = ids
        assert "pickle-chef-20261130" in ids, ids
        assert SHEETS[SHEET_A].loads >= 1
        ev = [e for e in local_events(p1) if e["id"] == "pickle-chef-20261130"][0]
        report["pc_event_cal"] = ev.get("calId")
        assert ev.get("calId") == "pickle", ev
        p1.screenshot(path=str(OUT / "01-pc-imported.png"))
    step("pc_saves_meta", pc_saves_meta)

    # ============================================================ 2) #s= 없이 연 새 기기(폰) → 설정에서 주소 이어받기
    c2 = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True,
                             locale="ko-KR", timezone_id="Asia/Seoul", service_workers="block")
    mount(c2)
    seed(c2, None)                    # pcal.url 없음 — 폰 홈 화면 아이콘과 같은 상태
    p2 = c2.new_page()
    p2.on("pageerror", lambda e: errors.append(f"[phone.pageerror] {e}"))
    p2.on("console", lambda m: errors.append(f"[phone.console] {m.text}") if m.type == "error" else None)
    p2.goto(BASE, wait_until="load")
    p2.wait_for_timeout(2500)

    def phone_inherits():
        url = p2.evaluate("localStorage.getItem('pcal.url')")
        report["phone_url"] = url
        assert url == SHEET_A, url
        ids = [e["id"] for e in local_events(p2)]
        report["phone_events"] = ids
        assert "pickle-chef-20261130" in ids, ids
        p2.screenshot(path=str(OUT / "02-phone-inherited.png"))
    step("phone_inherits", phone_inherits)

    # ============================================================ 3) 동기화 단추 → 45초 기다리지 않고 바로 당겨오기
    def manual_force_pull():
        SHEETS[SHEET_A].rows.append(pickle_row("pickle-chef-20261201", "🍳 [집밥] 김치찌개", "2026-12-01"))
        before = SHEETS[SHEET_A].loads
        assert before >= 1
        p2.evaluate("document.getElementById('settingsBtn').click()")
        p2.wait_for_timeout(300)
        p2.click("#setRefresh")
        got = None
        for _ in range(60):
            if "pickle-chef-20261201" in [e["id"] for e in local_events(p2)]:
                got = True
                break
            p2.wait_for_timeout(100)
        sheet_loads = SHEETS[SHEET_A].loads - before
        report["manual_pull"] = {"imported": bool(got), "sheet_loads": sheet_loads}
        assert got, "동기화 단추로 새 피클 일정을 받지 못했습니다"
        assert sheet_loads >= 1, "시트를 읽지 않았습니다"
        p2.screenshot(path=str(OUT / "03-phone-manual.png"))
    step("manual_force_pull", manual_force_pull)

    # ============================================================ 4) Firebase 모드에서 시트 주소 칸·연결
    def pc_connect_in_fb_mode():
        p1.evaluate("document.getElementById('settingsBtn').click()")
        p1.wait_for_timeout(300)
        assert p1.is_visible("#setUrl"), "Firebase 모드에서 시트 주소 칸이 숨겨져 있습니다"
        assert p1.is_enabled("#setUrl"), "Firebase 모드에서 시트 주소 칸이 잠겨 있습니다"
        assert p1.is_enabled("#setConnect"), "Firebase 모드에서 연결 단추가 잠겨 있습니다"
        report["set_url_value"] = p1.input_value("#setUrl")
        assert p1.input_value("#setUrl") == SHEET_A
        report["fb_info"] = p1.inner_text("#fbInfo")
        assert "피클 시트 연결됨" in report["fb_info"], report["fb_info"]
        before = SHEETS[SHEET_B].loads
        p1.fill("#setUrl", SHEET_B)
        p1.click("#setConnect")
        got = None
        for _ in range(60):
            if "pickle-outing-20261205" in [e["id"] for e in local_events(p1)]:
                got = True
                break
            p1.wait_for_timeout(100)
        md = meta_doc()
        report["connect_branch"] = {"meta": md, "sheet_b_loads": SHEETS[SHEET_B].loads - before,
                                    "msg": p1.inner_text("#setMsg")}
        assert got, "연결 후 새 시트의 피클 일정을 받지 못했습니다"
        assert md and md.get("sheetUrl") == SHEET_B, md
        assert p1.evaluate("localStorage.getItem('pcal.url')") == SHEET_B
        p1.screenshot(path=str(OUT / "04-pc-connect.png"))
    step("pc_connect_in_fb_mode", pc_connect_in_fb_mode)

    # ============================================================ 5) 화면 복귀 자동 확인은 45초 제한 유지
    def throttled_auto_pull():
        before = SHEETS[SHEET_B].loads
        for _ in range(3):
            p1.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            p1.wait_for_timeout(150)
        report["auto_pull_loads"] = SHEETS[SHEET_B].loads - before
        assert SHEETS[SHEET_B].loads - before <= 1, "화면 복귀마다 시트를 읽고 있습니다"
    step("throttled_auto_pull", throttled_auto_pull)

    browser.close()

report["errors"] = errors
report["failures"] = failures
report["sheets"] = {k: {"loads": v.loads, "deletes": v.deletes} for k, v in SHEETS.items()}
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({k: report[k] for k in ("failures", "errors", "sheets")}, ensure_ascii=False, indent=2))
if failures or errors:
    raise SystemExit(1)
print("ALL OK")
