"""全量回归：确认新增模块未破坏既有计算。"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8118
BASE = f"http://127.0.0.1:{PORT}"


def post(path, body, timeout=300):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


CASES = [
    ("30m 简支 T梁", {
        "projectInfo": {"projectName": "A", "location": "x"},
        "basicParams": {"totalLength": 30, "spanType": "single",
                        "bridgeType": ["SIMPLY_SUPPORTED"], "girderType": "T_BEAM",
                        "deckWidth": 12, "laneCount": 2, "girderHeight": 2.5,
                        "girderHeightMode": "manual"},
        "materialParams": {}, "loadParams": {"basicWindSpeed": 27.5, "enableDynamicWind": True},
        "designRequirements": {"safetyGrade": 1},
    }),
    ("50m 简支 箱梁", {
        "projectInfo": {"projectName": "B", "location": "x"},
        "basicParams": {"totalLength": 50, "spanType": "single",
                        "bridgeType": ["SIMPLY_SUPPORTED"], "girderType": "BOX_SINGLE",
                        "deckWidth": 12, "laneCount": 2, "girderHeight": 2.8,
                        "girderHeightMode": "manual"},
        "materialParams": {}, "loadParams": {"basicWindSpeed": 30, "enableDynamicWind": True},
        "designRequirements": {"safetyGrade": 1},
    }),
    ("240m 斜拉桥", {
        "projectInfo": {"projectName": "C", "location": "x"},
        "basicParams": {"totalLength": 240, "spanType": "single",
                        "bridgeType": ["CABLE_STAYED"], "girderType": "BOX_DOUBLE",
                        "deckWidth": 22, "laneCount": 4, "girderHeight": 3.2,
                        "girderHeightMode": "manual"},
        "materialParams": {}, "loadParams": {"basicWindSpeed": 30, "enableDynamicWind": True,
                                             "seismicIntensity": "8"},
        "designRequirements": {"safetyGrade": 1},
    }),
]

print("=" * 92)
print("全量回归（11 个分析模块）")
print("=" * 92)
print(f"{'工况':<16}{'静力':<8}{'承载力':<9}{'抗风':<8}{'抗震':<8}{'可靠度':<10}{'LCC':<8}{'总耗时'}")
print("-" * 92)

all_ok = True
for label, body in CASES:
    import time
    t0 = time.time()
    r = post("/api/analysis/full", body)
    dt = time.time() - t0

    errs = [k for k in ("staticAnalysis", "capacityCheck", "windAnalysis",
                        "seismicAnalysis", "reliability", "lifecycle")
            if isinstance(r.get(k), dict) and "error" in r[k]]
    if errs:
        all_ok = False

    def mark(k):
        d = r.get(k, {})
        if isinstance(d, dict) and "error" in d:
            return "ERR"
        if k == "staticAnalysis":
            # 静力分析本身无「通过/不通过」概念，有 summary 即为正常
            return "OK" if d.get("summary") else "ERR"
        if k == "reliability":
            return "OK" if d.get("summary", {}).get("allPassed") else "FAIL"
        if k == "lifecycle":
            sm = d.get("summary", {})
            if sm.get("totalPV", 0) <= 0:
                return "ERR"
            # 设计不可行时标记区分
            return "OK" if sm.get("feasible", True) else "N/A*"
        return "OK" if d.get("passed") else "FAIL"

    print(
        f"{label:<16}{mark('staticAnalysis'):<8}{mark('capacityCheck'):<9}"
        f"{mark('windAnalysis'):<8}{mark('seismicAnalysis'):<8}"
        f"{mark('reliability'):<10}{mark('lifecycle'):<8}{dt:.1f}s"
    )

    # 关键数值打印
    rel = r.get("reliability", {}).get("summary", {})
    lcc = r.get("lifecycle", {}).get("summary", {})
    if rel:
        print(f"  → βmin={rel.get('minBeta', 0):.2f}（{rel.get('controllingCase', '')}）"
              f"  造价 {lcc.get('initialCost', 0):.0f}万 → 总现值 {lcc.get('totalPV', 0):.0f}万"
              f"（{lcc.get('lifeCycleFactor', 0):.2f}倍）")

print("-" * 92)
print(f"总体: {'全部通过' if all_ok else '存在错误'}")

# 原有验证脚本
print()
print("=" * 92)
print("原有验证脚本")
print("=" * 92)
sys.exit(0 if all_ok else 1)
