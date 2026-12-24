"""
내 캘린더 — v2.3.2 Firebase 쓰기/삭제 시퀀스·설정 재저장 회귀 검증 (Playwright + 모의 SDK)
===============================================================================
  G. fbSaveFromInput(같은 설정): 앱을 파괴하지 않고 다시 연결돼 동기화가 이어진다
  H. fbSaveFromInput(바뀐 설정): fbDestroyApp(deleteApp) 뒤 새로 초기화되고 로그인·동기화가 된다
  I. FB.dirty/opGen 시퀀스: 느린 쓰기 중 연달아 두 번 고쳐도 마지막 값이 클라우드에 남고 화면이 되돌아가지 않는다
  J. 삭제 → 실행 취소(fbRevive): 지운 문서가 클라우드에도 다시 생긴다 (pendingDel·opGen 정합성)

실행:  python3 test/v232_fb_seq.py
결과·스크린샷: verification/2026-12-24-v232-fb-seq/ , PCAL_FB_OUT 로 위치 변경
"""
import functools, http.server, json, os, pathlib, socketserver, threading, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_FB_PORT", "8786"))
OUT = pathlib.Path(os.environ.get("PCAL_FB_OUT") or (ROOT / "verification" / "2026-12-24-v232-fb-seq"))
OUT.mkdir(parents=True, exist_ok=True)


class Store:
    def __init__(self):
        self.docs = {}
        self.lock = threading.Lock()
        self.mode = {"write_delay": 0}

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
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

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
        if self.path.split("?")[0] == "/__fb/dump":
            return self._json({"docs": STORE.snapshot()})
        return super().do_GET()

    def do_POST(self):
        if self.path.split("?")[0] == "/__fb/mode":
            b = self._body()
            with STORE.lock:
                STORE.mode.update(b)
            return self._json({"ok": True, "mode": STORE.mode})
        if self.path.split("?")[0] == "/__fb/reset":
            with STORE.lock:
                STORE.docs.clear(); STORE.mode = {"write_delay": 0}
            return self._json({"ok": True})
        if self.path.split("?")[0] == "/__fb/doc":
            import urllib.parse
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            path = (q.get("path") or [""])[0]
            b = self._body()
            d = STORE.mode.get("write_delay") or 0
            if d:
                time.sleep(d / 1000.0)
            STORE.put(path, b.get("data") or {})
            return self._json({"ok": True})
        return self._json({"ok": False}, 404)

    def do_DELETE(self):
        if self.path.split("?")[0] == "/__fb/doc":
            import urllib.parse
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            path = (q.get("path") or [""])[0]
            d = STORE.mode.get("write_delay") or 0
            if d:
                time.sleep(d / 1000.0)
            STORE.drop(path)
            return self._json({"ok": True})
        return self._json({"ok": False}, 404)


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), Handler)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{PORT}/index.html"

MOCK_APP = r"""
const apps=[]; window.__initApps=window.__initApps||0; window.__delApps=window.__delApps||0;
export function initializeApp(cfg){ const a={options:cfg,name:'[DEFAULT]'}; apps.push(a); window.__initApps++; return a; }
export function getApps(){ return apps.slice(); }
export function getApp(){ return apps[0]; }
export function deleteApp(app){ const i=apps.indexOf(app); if(i>=0) apps.splice(i,1); window.__delApps++; return Promise.resolve(); }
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
  const u={uid:'uid-test-user',email:'tester@example.com',displayName:'테스터'};
  localStorage.setItem('__fbmock_user',JSON.stringify(u)); emit(); return Promise.resolve({user:u});
}
export function signOut(){ localStorage.removeItem('__fbmock_user'); emit(); return Promise.resolve(); }
export function getRedirectResult(){ return Promise.resolve(null); }
"""

MOCK_FS = r"""
const BASE='/__fb';
export function initializeFirestore(app){ return {app:app}; }
export function getFirestore(app){ return {app:app}; }
export function persistentLocalCache(){ return {}; }
export function persistentMultipleTabManager(){ return {}; }
export function collection(db,...p){ return {kind:'col',path:p.join('/')}; }
export function doc(db,...p){ return {kind:'doc',path:p.join('/')}; }
export function getDoc(ref){
  return fetch(BASE+'/dump').then(r=>r.json()).then(res=>{
    const all=(res&&res.docs)||{}, cur=all[ref.path];
    return {exists:function(){ return cur!==undefined; }, data:function(){ return cur; }};
  });
}
export function setDoc(ref,data){
  return fetch(BASE+'/doc?path='+encodeURIComponent(ref.path),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data:data})})
    .then(r=>r.json()).then(r=>{ if(r&&r.denied) throw Object.assign(new Error('permission-denied'),{code:'permission-denied'}); return r; });
}
export function deleteDoc(ref){
  return fetch(BASE+'/doc?path='+encodeURIComponent(ref.path),{method:'DELETE'})
    .then(r=>r.json()).then(r=>{ if(r&&r.denied) throw Object.assign(new Error('permission-denied'),{code:'permission-denied'}); return r; });
}
export function onSnapshot(ref,opts,cb,errCb){
  let prev=null, stopped=false, timer=null, sent=false;
  function build(all){
    const prefix=ref.path+'/';
    const ids=Object.keys(all).filter(p=>p.indexOf(prefix)===0 && p.slice(prefix.length).indexOf('/')<0).map(p=>p.slice(prefix.length));
    const cur={}; ids.forEach(id=>{ cur[id]=all[prefix+id]; });
    const changes=[];
    if(prev===null) ids.forEach(id=>changes.push({type:'added',id:id,data:cur[id]}));
    else{
      ids.forEach(id=>{
        if(!(id in prev)) changes.push({type:'added',id:id,data:cur[id]});
        else if(JSON.stringify(prev[id])!==JSON.stringify(cur[id])) changes.push({type:'modified',id:id,data:cur[id]});
      });
      Object.keys(prev).forEach(id=>{ if(!(id in cur)) changes.push({type:'removed',id:id,data:null}); });
    }
    prev=cur;
    return {metadata:{fromCache:false,hasPendingWrites:false},
      docChanges:()=>changes.map(c=>({type:c.type,doc:{id:c.id,data:()=>c.data}}))};
  }
  function tick(){
    if(stopped) return;
    fetch(BASE+'/dump').then(r=>r.json()).then(res=>{
      if(stopped) return;
      const all=(res&&res.docs)||{};
      if(ref.kind==='col'){
        const snap=build(all), n=snap.docChanges().length;
        if(n||!sent){ sent=true; cb(snap); }
      }else{
        const cur=all[ref.path], was=prev;
        prev=(cur===undefined)?null:cur;
        if(JSON.stringify(was)!==JSON.stringify(prev)||!sent){ sent=true;
          cb({metadata:{fromCache:false,hasPendingWrites:false}, exists:()=>cur!==undefined, data:()=>cur});
        }
      }
      timer=setTimeout(tick,100);
    }).catch(()=>{ timer=setTimeout(tick,250); });
  }
  tick();
  return function(){ stopped=true; if(timer) clearTimeout(timer); };
}
"""

MOCK_JS = {"firebase-app.js": MOCK_APP, "firebase-auth.js": MOCK_AUTH, "firebase-firestore.js": MOCK_FS}
CFG = {"apiKey": "MOCK-API-KEY-FOR-TEST", "authDomain": "mock-project.firebaseapp.com", "projectId": "mock-project",
       "storageBucket": "mock-project.appspot.com", "messagingSenderId": "1234567890", "appId": "1:1234567890:web:abcdef"}
CALS = [{"id": "personal", "name": "개인", "color": "#039be5", "visible": True, "order": 0},
        {"id": "family", "name": "가족", "color": "#33b679", "visible": True, "order": 1}]
EV1 = {"id": "e1", "title": "테스트 회의", "start": "2026-12-10T10:00", "end": "2026-12-10T11:00", "allDay": False,
       "repeat": "none", "calId": "personal", "location": "", "memo": "", "googleId": "", "updatedAt": "2026-12-01T00:00:00.000Z"}
EV2 = {"id": "e2", "title": "가족 외식", "start": "2026-12-12", "end": "2026-12-12", "allDay": True,
       "repeat": "none", "calId": "family", "location": "", "memo": "", "googleId": "", "updatedAt": "2026-12-01T00:00:00.000Z"}

report, errors, failures = {}, [], []


def step(name, fn):
    try:
        fn(); report[name] = "ok"; print("  ✓", name)
    except Exception as exc:  # noqa: BLE001
        failures.append(f"{name}: {type(exc).__name__}: {str(exc)[:500]}")
        report[name] = "FAIL"; print("  ✗", name, "→", type(exc).__name__, str(exc)[:400])


def dump():
    import urllib.request
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/__fb/dump") as r:
        return json.loads(r.read().decode())["docs"]


def set_mode(**kw):
    import urllib.request
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/__fb/mode", data=json.dumps(kw).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read().decode())


def wire(page, tag):
    page.on("console", lambda m: errors.append(f"[{tag}.console.{m.type}] {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(f"[{tag}.pageerror] {e}"))


from playwright.sync_api import sync_playwright

with sync_playwright() as p:
    browser = p.chromium.launch(args=["--lang=ko-KR", "--disable-gpu"])
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR", timezone_id="Asia/Seoul")
    ctx.route("https://www.gstatic.com/firebasejs/**", lambda route: route.fulfill(
        status=200, body=MOCK_JS[next((n for n in MOCK_JS if route.request.url.endswith(n)), "firebase-app.js")],
        headers={"Content-Type": "application/javascript; charset=utf-8", "Access-Control-Allow-Origin": "*"}))
    ctx.add_init_script("""
    try{
      if(!localStorage.getItem('__seeded')){
        localStorage.setItem('pcal.events.v1', %s);
        localStorage.setItem('pcal.cals.v1', %s);
        localStorage.setItem('pcal.fb.v1', %s);
        localStorage.setItem('__seeded','1');
      }
      localStorage.setItem('pcal_demo_purged_v1','1');
    }catch(e){}
    """ % (json.dumps(json.dumps([EV1, EV2], ensure_ascii=False)), json.dumps(json.dumps(CALS)),
           json.dumps(json.dumps(CFG))))
    page = ctx.new_page(); wire(page, "fb")
    page.goto(BASE + "?d=2026-12-01", wait_until="load"); page.wait_for_timeout(600)
    page.click("#fbgLogin"); page.wait_for_timeout(1600)
    assert page.locator("#fbGate").is_hidden(), "초기 로그인 실패"

    def g_same_cfg():
        before = page.evaluate("[window.__initApps||0, window.__delApps||0]")
        page.click("#settingsBtn"); page.wait_for_timeout(300)
        page.fill("#fbConfig", json.dumps(CFG, ensure_ascii=False))
        page.click("#fbSave"); page.wait_for_timeout(1500)
        after = page.evaluate("[window.__initApps||0, window.__delApps||0]")
        report["G_app_counts"] = {"before": before, "after": after}
        assert after[1] == before[1], "같은 설정인데 deleteApp을 호출했습니다: %s" % (after,)
        assert page.locator("#fbGate").is_hidden(), "같은 설정 저장 뒤 잠금이 남았습니다"
        chip = page.inner_text("#syncText")
        report["G_chip"] = chip
        assert "실시간" in chip or "연결" in chip, chip
        page.click("#setClose"); page.wait_for_timeout(400)
        d = dump()
        assert "users/uid-test-user/events/e1" in d and "users/uid-test-user/events/e2" in d, sorted(d.keys())
        page.screenshot(path=str(OUT / "G-same-config-resaved.png"))
    step("G. fbSaveFromInput(같은 설정) → 앱 유지·동기화 계속", g_same_cfg)

    def h_changed_cfg():
        before = page.evaluate("[window.__initApps||0, window.__delApps||0]")
        cfg2 = dict(CFG); cfg2["apiKey"] = "MOCK-API-KEY-CHANGED"
        page.click("#settingsBtn"); page.wait_for_timeout(300)
        page.fill("#fbConfig", json.dumps(cfg2, ensure_ascii=False))
        page.click("#fbSave"); page.wait_for_timeout(1800)
        after = page.evaluate("[window.__initApps||0, window.__delApps||0]")
        report["H_app_counts"] = {"before": before, "after": after}
        assert after[1] > before[1], "설정 변경 시 deleteApp이 호출되지 않았습니다: %s" % (after,)
        assert after[0] > before[0], "설정 변경 뒤 initializeApp이 다시 호출되지 않았습니다: %s" % (after,)
        stored = json.loads(page.evaluate("localStorage.getItem('pcal.fb.v1')"))
        assert stored.get("apiKey") == "MOCK-API-KEY-CHANGED", stored
        page.click("#setClose"); page.wait_for_timeout(700)
        assert page.locator("#fbGate").is_hidden(), "설정 변경 뒤 자동 재연결되지 않았습니다"
        chip = page.inner_text("#syncText")
        report["H_chip"] = chip
        assert "실시간" in chip or "연결" in chip, chip
        d = dump()
        assert "users/uid-test-user/events/e1" in d, sorted(d.keys())
        page.screenshot(path=str(OUT / "H-changed-config-reconnected.png"))
    step("H. fbSaveFromInput(바뀐 설정) → deleteApp·재초기화·재연결", h_changed_cfg)

    def i_dirty_sequence():
        # 느린 쓰기(700ms) 상태에서 회의 일정 제목을 연달아 두 번 바꾼다.
        set_mode(write_delay=700)
        page.reload(wait_until="load"); page.wait_for_timeout(1800)
        assert page.locator("#fbGate").is_hidden()
        def edit_title(new_title):
            page.click('#monthBody .chip[data-key="e1@2026-12-10"]'); page.wait_for_timeout(250)
            page.click("#popEdit"); page.wait_for_timeout(350)
            page.fill("#mTitle", new_title)
            page.click("#mSave"); page.wait_for_timeout(250)
        edit_title("첫 번째 제목")
        edit_title("두 번째 제목")
        page.wait_for_timeout(2200)
        d = dump()
        doc = d.get("users/uid-test-user/events/e1") or {}
        report["I_cloud_title"] = doc.get("title")
        assert doc.get("title") == "두 번째 제목", doc.get("title")
        local = json.loads(page.evaluate("localStorage.getItem('pcal.events.v1')"))
        t = [e for e in local if e["id"] == "e1"][0]["title"]
        chip = page.locator('#monthBody .chip[data-key="e1@2026-12-10"] .ti').inner_text()
        report["I_local_title"] = t
        assert t == "두 번째 제목", t
        assert "두 번째 제목" in chip, chip
        set_mode(write_delay=0)
        page.screenshot(path=str(OUT / "I-rapid-edits.png"))
    step("I. 느린 쓰기 중 연속 수정 → 마지막 값이 클라우드·화면에 유지", i_dirty_sequence)

    def j_delete_undo_revive():
        page.click('#monthBody .chip[data-key="e2@2026-12-12"]'); page.wait_for_timeout(250)
        page.click("#popDel"); page.wait_for_timeout(300)
        assert page.is_visible("#confirm")
        page.click("#cbOk"); page.wait_for_timeout(300)
        assert page.is_visible("#taBtn"), "실행 취소 버튼이 없습니다"
        page.click("#taBtn"); page.wait_for_timeout(1800)
        d = dump()
        doc = d.get("users/uid-test-user/events/e2")
        report["J_cloud_e2"] = bool(doc)
        assert doc and doc.get("title") == "가족 외식", doc
        local = json.loads(page.evaluate("localStorage.getItem('pcal.events.v1')"))
        assert any(e["id"] == "e2" for e in local), "화면(로컬)에 e2가 되살아나지 않음"
        assert page.locator('#monthBody .chip[data-key="e2@2026-12-12"]').count() == 1
        page.screenshot(path=str(OUT / "J-delete-undo-revived.png"))
    step("J. 삭제 → 실행 취소(fbRevive) → 클라우드에 다시 생김", j_delete_undo_revive)

    browser.close()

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
