"""验证经济最优可靠度 API。"""
import sys
import io
import json
import time
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8118
BASE = f"http://127.0.0.1:{PORT}"

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def post(path, body, timeout=600):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


BODY = {
    "projectInfo": {"projectName": "经济最优验收", "location": "广州市"},
    "basicParams": {
        "totalLength": 30, "spanType": "single",
        "bridgeType": ["SIMPLY_SUPPORTED"], "girderType": "T_BEAM",
        "deckWidth": 12, "laneCount": 2, "girderHeight": 2.5,
        "girderHeightMode": "manual",
    },
    "materialParams": {},
    "loadParams": {},
    "designRequirements": {"safetyGrade": 1, "designLife": 100},
}

print("=" * 92)
print("经济最优可靠度 API")
print("=" * 92)

t0 = time.time()
res = post("/api/optimize/economic-beta?hSteps=5&bisectIter=7", BODY)
dt = time.time() - t0

print(f"  耗时 {dt:.1f}s")
print(f"  可行: {res['feasible']}")
print()

pts = [p for p in res["points"] if p["feasible"]]
print(f"  {'β':<7}{'梁高m':<10}{'配筋率%':<10}{'建设成本':<11}{'失效损失':<11}{'总成本'}")
print("  " + "-" * 66)
for p in pts:
    mark = " ★" if p is res["optimal"] else ""
    print(f"  {p['beta']:<7.2f}{p['girderHeight']:<10.3f}"
          f"{p['rebarRatio']*100:<10.2f}{p['buildCost']:<11.1f}"
          f"{p['failureCost']:<11.4f}{p['totalCost']:.3f}{mark}")

print()
opt = res["optimal"]
ct = res["codeTarget"]
print(f"  经济最优 β = {opt['beta']:.2f}（总成本 {opt['totalCost']:.3f} 万元）")
print(f"  规范目标 β = {ct['beta']:.2f}（总成本 {ct['point']['totalCost']:.3f} 万元）")
print()
print(f"  判定: {res['comparison']['verdict']}")
print(f"  {res['comparison']['headline']}")
for ins in res["comparison"]["insights"]:
    print(f"    · {ins}")

print()
rec = res.get("recommendation")
if rec:
    print(f"  建议目标可靠度: β = {rec['recommendedBeta']}")
    print(f"    {rec['reason']}")

print()
check("返回可行结果", res["feasible"])
check("含前沿点", len(pts) >= 5, f"{len(pts)} 个")
check("含经济最优点", opt is not None, f"β={opt['beta']:.2f}")
check("含规范目标点", ct["point"] is not None, f"β={ct['beta']:.2f}")
check("含对比结论", len(res["comparison"]["headline"]) > 10)
check("含目标建议", rec is not None, f"β={rec['recommendedBeta'] if rec else '—'}")
check("经济最优在合理区间", 2.5 <= opt["beta"] <= 5.5, f"{opt['beta']:.2f}")
check("总成本含失效损失", all(p["failureCost"] >= 0 for p in pts))
check("耗时可接受", dt < 300, f"{dt:.1f}s")

print()
print("=" * 92)
print("不同失效后果等级的建议")
print("=" * 92)
for level in ("minor", "moderate", "severe"):
    r2 = post(
        f"/api/optimize/economic-beta?hSteps=4&bisectIter=6&failureConsequence={level}",
        BODY,
    )
    rec2 = r2.get("recommendation", {})
    print(f"  {level:<10} 建议 β = {rec2.get('recommendedBeta', '—')}")
    check(f"{level} 等级返回建议", rec2.get("recommendedBeta") is not None)

print()
print("=" * 92)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 92)
sys.exit(0 if all(results) else 1)
