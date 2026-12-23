"""全校批次媒合的效能與可重現性。

A. 正式流程（Docker 壓力測試環境、300 位學生）：重置資料 → 啟動正式媒合 → 計時到「待公布」，重複 3 次並比對分配結果。
B. 媒合引擎放大規模（純函式庫）：300～4800 人的合成資料，各執行 3 次計時並比對結果。

用法（專案根目錄）：python loadtest/batch_matching.py
"""
import hashlib
import json
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "e2e"))
from common import BASE, COMPOSE, OUT, ROOT, reset  # noqa: E402

ENGINE_BENCH = r'''
import json, random, time, hashlib
from datetime import datetime, timedelta
from app.services.matching.engine import MatchingEngine, MatchingUnit, RoomSlot
from app.services.matching.engine.types import PRIORITY_INTEREST, PRIORITY_LIFESTYLE
from app.services.matching.validator import ResultValidator

def build(n):
    rnd = random.Random(20261212)                      # 固定種子：每次產生同一份資料
    units, sid, uid, base = [], 0, 0, datetime(2026, 9, 1)
    for gender, dorms in (("男", (1, 2, 3)), ("女", (4, 5, 6))):
        left = n // 2
        while left:
            size = min(left, rnd.choices((1, 2, 3, 4), (70, 18, 7, 5))[0])
            uid += 1
            ids = tuple(f"{gender}{sid + i:05d}" for i in range(size))
            sid, left = sid + size, left - size
            units.append(MatchingUnit(uid, ids, gender, frozenset(rnd.sample(range(1, 12), rnd.randint(1, 4))),
                                      tuple(rnd.choice("abc") for _ in range(7)),
                                      rnd.choice((PRIORITY_INTEREST, PRIORITY_LIFESTYLE)),
                                      tuple(rnd.sample(dorms, 3)), base + timedelta(seconds=uid)))
    rooms, rid, bed = [], 0, 1
    for gender, dorms in (("男", (1, 2, 3)), ("女", (4, 5, 6))):
        beds = 0
        while beds < n // 2 * 1.15:                    # 床位約為人數的 1.15 倍
            cap = (4, 4, 4, 4, 4, 4, 2, 2, 1)[rid % 9]
            rid += 1
            rooms.append(RoomSlot(rid, dorms[rid % 3], f"{rid:04d}", gender, cap, tuple(range(bed, bed + cap))))
            bed += cap
            beds += cap
    return units, rooms

for n in (300, 600, 1200, 2400, 4800):
    units, rooms = build(n)
    times, digests = [], []
    for _ in range(3):
        t = time.perf_counter()
        out = MatchingEngine().run(units, rooms)
        bad = ResultValidator().validate(out.assignments, units, rooms)
        times.append(time.perf_counter() - t)
        digests.append(hashlib.sha256(json.dumps(sorted((a.student_id, a.room_id, a.bed_id) for a in out.assignments)).encode()).hexdigest()[:12])
    print(json.dumps({"students": n, "rooms": len(rooms), "assigned": len(out.assignments), "violations": len(bad),
                      "seconds": [round(x, 2) for x in times], "same_result": len(set(digests)) == 1,
                      "first_choice_rate": out.report.first_choice_rate,
                      "avg_compatibility": out.report.avg_compatibility}, ensure_ascii=False), flush=True)
'''


def call(method, path, token=None, body=None):
    req = urllib.request.Request(f"{BASE}/api{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def run(*args, **kw):
    return subprocess.run([*COMPOSE, *args], cwd=ROOT, check=True, capture_output=True, text=True,
                          encoding="utf8", **kw).stdout


def formal():
    rows = []
    for i in (1, 2, 3):
        reset("matching")
        token = call("POST", "/auth/login", body={"account": "admin", "password": "admin123"})["access_token"]
        start = time.time()
        batch = call("POST", "/admin/matching", token)["batch_id"]
        while True:
            info = call("GET", f"/admin/matching/{batch}", token)
            if info["execution_status"] in ("待公布", "失敗"):
                break
            time.sleep(0.2)
        seconds = round(time.time() - start, 2)
        result = run("exec", "-T", "db", "psql", "-U", "dorm", "-d", "dorm", "-At", "-c",
                     "SELECT * FROM (SELECT a.student_id, b.room_id, a.bed_id FROM matching_result a "
                     "JOIN bed b ON b.bed_id = a.bed_id) x ORDER BY 1")
        report = info["quality_report"] or {}
        rows.append({"run": i, "status": info["execution_status"], "seconds": seconds,
                     "students": report.get("total_students"), "first_choice_rate": report.get("first_choice_rate"),
                     "avg_compatibility": report.get("avg_compatibility"),
                     "digest": hashlib.sha256(result.encode()).hexdigest()[:12]})
        print(rows[-1], flush=True)
    return rows


if __name__ == "__main__":
    a = formal()
    b = [json.loads(x) for x in run("exec", "-T", "api", "python", "-c", ENGINE_BENCH).splitlines() if x.startswith("{")]
    for row in b:
        print(row, flush=True)
    (OUT / "results" / "batch_matching.json").write_text(json.dumps(
        {"formal": a, "engine": b, "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False, indent=1), "utf8")
