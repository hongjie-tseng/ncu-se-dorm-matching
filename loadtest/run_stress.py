"""分級壓力測試：每一級跑 3 次，每次前重啟 API 並重置資料。需先啟動 -p dormtest 測試環境。

用法（專案根目錄）：python loadtest/run_stress.py [人數 ...] [--runs 3] [--seconds 90]
原始 CSV 存 docs/F測試紀錄/stress/，每次的摘要附加在 stress/runs.jsonl。
"""
import argparse
import csv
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

LEVELS = [100, 200, 300, 400, 500, 1000, 1200, 1500, 1800, 2000, 2500, 3000]
STRESS = OUT / "stress"


def sh(*cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace")
    return r.stdout + r.stderr


def wait_api():
    for _ in range(90):
        try:
            urllib.request.urlopen(f"{BASE}/api/health", timeout=3)
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError("API 沒有恢復")


def run(users, index, seconds):
    sh(*COMPOSE, "restart", "api", "web")       # 清掉上一次排隊中的請求與日誌起點
    reset("application")
    wait_api()
    name, started = f"u{users}_r{index}", datetime.now()
    since = str(int(time.time()))
    locust = subprocess.Popen(
        ["docker", "run", "--rm", "--name", "dormtest-locust", "--network", "dormtest_default",
         "--ulimit", "nofile=65535:65535", "-v", f"{HERE}:/mnt/locust:ro", "-v", f"{STRESS}:/out",
         "locustio/locust", "-f", "/mnt/locust/locustfile.py", "--headless", "--processes", "4",
         "-u", str(users), "-r", str(max(10, users // 20)), "-t", f"{seconds}s", "--stop-timeout", "5",
         "-H", "http://web", "--csv", f"/out/{name}", "--csv-full-history", "--only-summary",
         "--exit-code-on-error", "0"],
        stdout=open(STRESS / f"{name}.log", "w"), stderr=subprocess.STDOUT)
    time.sleep(seconds * 0.7)
    stats = sh("docker", "stats", "--no-stream", "--format", "{{.Name}};{{.CPUPerc}};{{.MemUsage}}")
    code = locust.wait(timeout=seconds + 180)

    api_log = sh("docker", "logs", "--since", since, "dormtest-api-1")
    web_log = sh("docker", "logs", "--since", since, "dormtest-web-1")
    rows = list(csv.DictReader(open(STRESS / f"{name}_stats.csv", encoding="utf8")))
    fails = list(csv.DictReader(open(STRESS / f"{name}_failures.csv", encoding="utf8")))
    num = lambda v: round(float(v), 1) if v not in ("", "N/A") else 0  # noqa: E731
    apis = [{"name": r["Name"], "method": r["Type"], "requests": int(r["Request Count"]),
             "failures": int(r["Failure Count"]), "avg": num(r["Average Response Time"]),
             "p95": num(r["95%"]), "max": num(r["Max Response Time"]), "rps": num(r["Requests/s"])} for r in rows]
    record = {
        "users": users, "run": index, "seconds": seconds, "exit": code,
        "started": started.strftime("%Y-%m-%d %H:%M:%S"),
        "total": next(a for a in apis if a["name"] == "Aggregated"),
        "apis": [a for a in apis if a["name"] != "Aggregated"],
        "errors": [{"name": f["Name"], "error": f["Error"][:160], "count": int(f["Occurrences"])} for f in fails],
        "pool_timeouts": api_log.count("QueuePool limit"),
        "nginx_conn_limit": web_log.count("worker_connections are not enough"),
        "docker_stats": [s for s in stats.splitlines() if s.startswith("dormtest")],
    }
    with open(STRESS / "runs.jsonl", "a", encoding="utf8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    t = record["total"]
    print(f"{name}: req={t['requests']} fail={t['failures']} rps={t['rps']} avg={t['avg']}ms p95={t['p95']}ms "
          f"pool={record['pool_timeouts']}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("levels", nargs="*", type=int)
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--seconds", type=int, default=90)
    args = ap.parse_args()
    STRESS.mkdir(parents=True, exist_ok=True)
    for users in args.levels or LEVELS:
        for i in range(1, args.runs + 1):
            run(users, i, args.seconds)
