"""
API 全链路回归测试（通过真实 HTTP 请求，避开 TestClient 与 httpx 版本不兼容）

用法：先启动后端，再运行本脚本。
    python -m uvicorn app.main:app --port 8123
    python verify_api.py 8123
"""
import sys
import io
import json
import urllib.request
import urllib.error

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8123
BASE = f"http://127.0.0.1:{PORT}"

BODY = {
    "projectInfo": {"projectName": "回归测试", "location": "广州"},
    "basicParams": {
        "totalLength": 50, "spanType": "single",
        "bridgeType": ["SIMPLY_SUPPORTED"], "girderType": "T_BEAM",
        "deckWidth": 12, "laneCount": 2, "girderHeight": 3.13,
    },
    "materialParams": {},
    "loadParams": {"basicWindSpeed": 27.5, "enableDynamicWind": True},
    "designRequirements": {},
}


def call(path, payload=None):
    """发起 POST/GET 请求，返回 (状态码, 响应体)"""
    url = BASE + path
    if payload is None:
        req = urllib.request.Request(url, method="GET")
    else:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return 0, str(e).encode()


endpoints = [
    ("/health", None),
    ("/api/design/validate", BODY),
    ("/api/design/recommend", BODY),
    ("/api/analysis/static", BODY),
    ("/api/analysis/capacity", BODY),
    ("/api/analysis/wind", BODY),
    ("/api/analysis/seismic", BODY),
    ("/api/analysis/full", BODY),
    ("/api/optimize/run", BODY),
    ("/api/report/generate", BODY),
]

print("接口回归")
print("-" * 58)
ok = 0
for path, payload in endpoints:
    status, body = call(path, payload)
    if status == 200:
        ok += 1
    print(f"{path:<34} HTTP {status:<4} {'OK' if status == 200 else 'FAIL'}")

print("-" * 58)
print(f"通过 {ok}/{len(endpoints)}")

# ── 关键数值合理性 ────────────────────────────────────────
status, raw = call("/api/analysis/full", BODY)
if status != 200:
    print("\n无法获取分析结果，跳过数值检查")
    sys.exit(1)

full = json.loads(raw)
s = full["staticAnalysis"]["summary"]
c = full["capacityCheck"]
w = full["windAnalysis"]

print()
print("核心数值检查")
print("-" * 58)
print(f"恒载集度      {s['deadLoadIntensity']:>10.1f} kN/m")
print(f"截面面积      {s['sectionArea']:>10.2f} m2")
print(f"最大弯矩      {s['maxMoment']:>10.0f} kN.m")
print(f"最大剪力      {s['maxShear']:>10.0f} kN")
print(f"设计弯矩      {c['summary']['designMoment']:>10.0f} kN.m")
print(f"配筋面积      {c['summary']['rebarArea']:>10.0f} mm2")
print(f"配筋率        {c['summary']['rebarRatio']:>10.3f} %")
print(f"裂缝宽度      {c['crack'][0]['demand']:>10.3f} mm")
print(f"活载挠度比    {c['deflection'][0]['ratio']:>10.3f}")
print(f"颤振临界风速  {w['flutter']['criticalWindSpeed']:>10.1f} m/s")
print(f"颤振安全系数  {w['flutter']['safetyFactor']:>10.2f}")

checks = [
    ("恒载集度在合理区间", 80 < s["deadLoadIntensity"] < 500),
    ("配筋率在规范区间", 0.3 < c["summary"]["rebarRatio"] < 4.0),
    ("裂缝宽度小于限值", 0 < c["crack"][0]["demand"] < 0.5),
    ("颤振风速为物理量级", 30 < w["flutter"]["criticalWindSpeed"] < 800),
    ("承载力验算全部通过", bool(c["passed"])),
    ("抗风分析通过", bool(w["passed"])),
    ("抗震分析通过", bool(full["seismicAnalysis"]["passed"])),
]

print()
print("合理性断言")
print("-" * 58)
all_pass = True
for name, passed in checks:
    if not passed:
        all_pass = False
    print(f"  [{'PASS' if passed else 'FAIL'}] {name}")

print()
print("总体结果:", "全部通过" if all_pass else "存在失败项")
sys.exit(0 if all_pass else 1)
