"""
내 캘린더 — 주/일 보기 「종일」 영역 잘림 검증 (Playwright)
================================================================
종일 일정이 여러 개일 때 주간·일간 보기에서 잘리지 않고 모두 보이는지 확인합니다.
· 휴대폰 390×844 · 데스크톱 1440×900
· 종일 6개 / 12개 두 경우
· 스크린샷: verification/allday/

실행: python3 test/allday.py
"""
import datetime as dt
import functools
import http.server
import json
import os
import pathlib
import socketserver
import threading

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("PCAL_AD_PORT", "8798"))
OUT = pathlib.Path(os.environ.get("PCAL_AD_OUT") or (ROOT / "verification" / "allday"))
OUT.mkdir(parents=True, exist_ok=True)

TODAY = dt.date.today()


def ymd(days=0):
    return (TODAY + dt.timedelta(days=days)).isoformat()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


socketserver.TCPServer.allow_reuse_address = True
httpd = socketserver.TCPServer(("127.0.0.1", PORT), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=httpd.serve_forever, daemon=True).start()

BASE = f"http://127.0.0.1:{PORT}/index.html"

CALS = [
    {"id": "personal", "name": "개인", "color": "#039be5", "visible": True, "order": 0},
    {"id": "family", "name": "가족", "color": "#33b679", "visible": True, "order": 1},
    {"id": "pickle", "name": "피클", "color": "#8e24aa", "visible": True, "order": 2},
]


def allday(i, title, day=0, cal="pickle"):
    return {"id": "ad%d" % i, "title": title, "start": ymd(day), "end": ymd(day), "allDay": True,
            "repeat": "none", "rrule": "", "exdates": [], "calId": cal, "location": "", "memo": "",
            "color": "", "done": False, "googleId": "", "updatedAt": "2026-11-30T00:00:00.000Z"}


def timed(i, title, day=0):
    return {"id": "tm%d" % i, "title": title, "start": ymd(day) + "T10:00", "end": ymd(day) + "T11:00",
            "allDay": False, "repeat": "none", "rrule": "", "exdates": [], "calId": "personal",
            "location": "", "memo": "", "color": "", "done": False, "googleId": "",
            "updatedAt": "2026-11-30T00:00:00.000Z"}


TITLES = ["🍳 [집밥] 바지락미역국 · 키위샐러드", "🎪 [주말 나들이 후보] 서울숲 · 어린이대공원",
          "🏫 학부모 상담 주간", "🎂 할머니 생신", "📚 도서관 책 반납", "🚗 차량 점검 예약",
          "🧺 세탁소 맡기기", "🦷 치과 예약", "🎨 미술학원 발표회", "🍊 제철 과일 사기",
          "🎵 음악회 관람", "🧦 겨울옷 정리"]


def seed(n):
    events = [allday(i, TITLES[i]) for i in range(n)] + [timed(1, "테스트 회의"), timed(2, "저녁 약속")]
    js = """
    try {
      localStorage.setItem('pcal.events.v1', %s);
      localStorage.setItem('pcal.cals.v1', %s);
      localStorage.setItem('pcal_demo_purged_v1','1');
      localStorage.removeItem('pcal.fb.v1');
      localStorage.removeItem('pcal.url');
    } catch(e) {}
    """ % (json.dumps(json.dumps(events)), json.dumps(json.dumps(CALS)))
    return js


PROBE = """
() => {
  const wrap=document.getElementById('tvAllDay');
  const w=wrap.getBoundingClientRect();
  const tv=document.querySelector('#viewTime .tv');
  const tvr=tv.getBoundingClientRect();
  const chips=[...wrap.querySelectorAll('.ad-chip')];
  const grid=document.querySelector('#viewTime .tv-scrollwrap').getBoundingClientRect();
  return {
    visible: !wrap.hidden && w.height>0,
    wrapBottom: Math.round(w.bottom*10)/10,
    gridTop: Math.round(grid.top*10)/10,
    overlap: w.bottom > grid.top + 0.6,
    tvOverflow: tv.scrollHeight > tv.clientHeight + 1,
    chips: chips.map(c=>{
      const r=c.getBoundingClientRect();
      return {t:c.textContent.trim().slice(0,24), top:Math.round(r.top), bottom:Math.round(r.bottom),
              h:Math.round(r.height),
              cut: r.height < 15 || r.bottom > w.bottom + 0.6 || r.top < w.top - 0.6,
              inView: r.top >= -0.6 && r.bottom <= innerHeight + 0.6};
    })
  };
}
"""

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


from playwright.sync_api import sync_playwright  # noqa: E402

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for tag, vp, mobile, n in (
        ("phone6", {"width": 390, "height": 844}, True, 6),
        ("pc6", {"width": 1440, "height": 900}, False, 6),
        ("phone12", {"width": 390, "height": 844}, True, 12),
        ("pc12", {"width": 1440, "height": 900}, False, 12),
    ):
        ctx = browser.new_context(viewport=vp, is_mobile=mobile, has_touch=mobile,
                                  locale="ko-KR", timezone_id="Asia/Seoul", service_workers="block")
        ctx.add_init_script(seed(n))
        page = ctx.new_page()
        page.on("pageerror", lambda e, t=tag: errors.append(f"[{t}.pageerror] {e}"))
        page.on("console", lambda m, t=tag: errors.append(f"[{t}.console] {m.text}")
                if m.type == "error" else None)

        def check(tag=tag, n=n, page=page):
            page.goto(f"{BASE}?view=week&d={ymd()}", wait_until="load")
            page.wait_for_timeout(700)
            data = page.evaluate(PROBE)
            report[tag] = data
            assert data["visible"], "종일 영역이 그려지지 않았습니다"
            assert len(data["chips"]) == n, f"종일 칩 {len(data['chips'])}개(기대 {n})"
            cut = [c for c in data["chips"] if c["cut"]]
            assert not cut, f"잘린 칩: {cut[:3]}"
            out = [c for c in data["chips"] if not c["inView"]]
            assert not out, f"화면 밖으로 밀린 칩: {out[:3]}"
            assert not data["overlap"], "종일 영역이 아래 시간표와 겹칩니다"
            page.screenshot(path=str(OUT / f"{tag}-week.png"))

            # 일간 보기도 같은 조건으로
            page.goto(f"{BASE}?view=day&d={ymd()}", wait_until="load")
            page.wait_for_timeout(600)
            d2 = page.evaluate(PROBE)
            report[tag + "_day"] = d2
            assert len(d2["chips"]) == n, f"일간 종일 칩 {len(d2['chips'])}개(기대 {n})"
            assert not [c for c in d2["chips"] if c["cut"]], f"일간 잘린 칩: {d2['chips'][:3]}"
            assert not [c for c in d2["chips"] if not c["inView"]], "일간 화면 밖 칩"
            page.screenshot(path=str(OUT / f"{tag}-view-day.png"))

        step(f"allday_{tag}", check)
        ctx.close()

    browser.close()

report["errors"] = errors
report["failures"] = failures
(OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
print(json.dumps({"failures": failures, "errors": errors}, ensure_ascii=False, indent=2))
if failures or errors:
    raise SystemExit(1)
print("ALL OK")
