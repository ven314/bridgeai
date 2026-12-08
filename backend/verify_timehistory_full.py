"""时程分析完整回归 + 报告集成验证"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8133
BASE = f"http://127.0.0.1:{PORT}"


def post(path, body):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    return urllib.request.urlopen(req, timeout=120)


def make(span, btype, width=12, height=None, n=1, intensity="8", site="II"):
    return {
        "projectInfo": {"projectName": "回归", "location": "x"},
        "basicParams": {
            "totalLength": span,
            "spanType": "single" if n == 1 else "multi",
            "spanCount": None if n == 1 else n,
            "bridgeType": [btype], "girderType": "BOX_SINGLE",
            "deckWidth": width, "laneCount": 2, "girderHeight": height,
        },
        "materialParams": {},
        "loadParams": {
            "seismicIntensity": intensity, "siteCategory": site,
            "seismicGroup": "FIRST", "enableResponseSpectrum": True,
            "enableTimeHistory": True, "basicWindSpeed": 27.5,
            "enableDynamicWind": True,
        },
        "designRequirements": {},
    }


cases = [
    ("30m 简支", make(30, "SIMPLY_SUPPORTED", height=2.5)),
    ("60m 连续", make(60, "CONTINUOUS", height=3.5)),
    ("120m 斜拉", make(120, "CABLE_STAYED", width=16, height=2.5)),
    ("高烈度9度", make(40, "SIMPLY_SUPPORTED", height=3.0, intensity="9", site="III")),
]

print("时程分析回归（真实逐步积分）")
print("=" * 108)
print(f"{'工况':<14}{'T1(s)':<9}{'反应谱mm':<11}{'时程mm':<10}{'比值':<8}{'波数':<7}{'T1偏差':<10}{'频谱偏差':<10}{'通过'}")
print("-" * 108)

all_ok = True
for label, body in cases:
    resp = json.loads(post("/api/analysis/full", body).read())
    seis = resp["seismicAnalysis"]
    rs = seis.get("responseSpectrum", {})
    th = seis.get("timeHistory", {})

    ratio = (th.get("maxDisplacement", 0) / rs.get("maxDisplacement", 1)) if rs.get("maxDisplacement") else 0
    ok = th.get("passed") and 0.7 <= ratio <= 1.4
    if not ok:
        all_ok = False

    print(
        f"{label:<14}{rs.get('period', 0):<9.3f}"
        f"{rs.get('maxDisplacement', 0):<11.2f}"
        f"{th.get('maxDisplacement', 0):<10.2f}"
        f"{ratio:<8.2f}"
        f"{th.get('motionsUsed', 0):<7}"
        f"{th.get('maxT1Deviation', 0)*100:<10.1f}"
        f"{th.get('maxSpectrumDeviation', 0)*100:<10.0f}"
        f"{th.get('passed')}"
    )

print("-" * 108)
print(f"总体: {'全部通过' if all_ok else '存在异常'}")

# 报告集成
print()
print("报告集成（时程分析章节）")
print("-" * 60)
rep = post("/api/report/generate", cases[2][1]).read().decode("utf-8")
for kw in ["时程分析", "地震波", "Newmark", "逐步积分", "计算过程说明"]:
    print(f"  [{'OK' if kw in rep else 'MISS'}] {kw}")
print(f"  报告长度: {len(rep)} 字符")

sys.exit(0 if all_ok else 1)
