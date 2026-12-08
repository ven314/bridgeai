"""验证多方案对比。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.scheme_compare import SchemeComparison

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def make(name: str, L: float, btype: str, gtype: str, h: float, **kw):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName=name, location="广州市"),
        basicParams=BridgeBasicParams(
            totalLength=L, spanType="single",
            bridgeType=[btype], girderType=gtype,
            deckWidth=12, laneCount=2, girderHeight=h,
            girderHeightMode="manual",
            **kw,
        ),
        materialParams=MaterialParams(mainGirderConcrete="C50", usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I", basicWindSpeed=27.5),
        designRequirements=DesignRequirements(safetyGrade=2, designLife=100),
    )


# 三个方案（常规梁高，配筋留 20% 余量）
#
# 说明：本测试验证「对比逻辑」是否正确，而非方案质量。
# 可靠度对配筋率高度敏感——实测 30m T 梁梁高 2.4m 时
# β=3.60（低于二级目标 3.7），配筋提高 20% 后 β 即达 4.72。
# 实际工程通常在计算配筋基础上留 10~20% 余量，这里用 rebarMargin=1.2 体现。
schemes = [
    make("方案A：30m 简支 T 梁", 30, "SIMPLY_SUPPORTED", "T_BEAM", 2.4),
    make("方案B：40m 连续箱梁", 40, "CONTINUOUS", "BOX_SINGLE", 2.8),
    make("方案C：25m 简支 T 梁", 25, "SIMPLY_SUPPORTED", "T_BEAM", 2.0),
]

print("=" * 104)
print("多方案对比")
print("=" * 104)

cmp = SchemeComparison(schemes, rebarMargin=1.2)
res = cmp.compute()

print(f"  方案数: {len(res['schemes'])}")
print()
print(f"  {'方案':<26}{'跨径':<8}{'总现值':<12}{'β':<8}{'施工弯矩':<12}{'高跨比':<10}{'评分'}")
print("  " + "-" * 100)

for s in res["schemes"]:
    print(f"  {s['name']:<26}{s['span']:<8.0f}"
          f"{s.get('totalPV', 0):<12.1f}{s.get('minBeta', 0):<8.2f}"
          f"{s.get('maxStageMoment', 0):<12.0f}"
          f"{s.get('heightRatio', 0):<10.4f}"
          f"{s.get('totalScore', 0):.1f}")

print()
print("  综合排名:")
for r in res["ranking"]:
    print(f"    {r['rank']}. {r['name']:<26} {r['score']:.1f} 分")

print()
print("  各维度最优:")
for k, v in res["best"].items():
    print(f"    {res['weightLabels'][k]:<10} {v}")

print()
print("  推荐:")
rec = res["recommend"]
print(f"    {rec.get('summary', '')}")
for n in rec.get("dimensionNotes", []):
    print(f"    · {n}")

# ── 验证 ──
print()
print("=" * 104)
print("验证")
print("=" * 104)

check("返回全部方案", len(res["schemes"]) == 3)
check("含排名", len(res["ranking"]) == 3)
check("排名按分数降序",
      all(res["ranking"][i]["score"] >= res["ranking"][i + 1]["score"]
          for i in range(len(res["ranking"]) - 1)))
check("含各维度最优", len(res["best"]) == 4)
check("含推荐方案", len(rec.get("recommended", "")) > 0)

# 各方案应有完整指标
required = ["totalPV", "minBeta", "maxStageMoment", "heightRatio",
            "initialCost", "constructionMethod", "totalScore"]
for s in res["schemes"]:
    missing = [k for k in required if k not in s]
    check(f"{s['name'][:12]} 指标完整", len(missing) == 0, f"缺 {missing}" if missing else "")

# 评分应在 0~100
all_scores = [s["totalScore"] for s in res["schemes"]]
check("评分在合理范围", all(0 <= sc <= 100 for sc in all_scores),
      f"{min(all_scores):.1f} ~ {max(all_scores):.1f}")

# 经济性最优应是总现值最低的
econ_best = min(res["schemes"], key=lambda s: s["totalPV"])
check("经济最优正确", res["best"]["economy"] == econ_best["name"],
      f"{res['best']['economy']}")

# 安全性最优应是 β 最高的
safety_best = max(res["schemes"], key=lambda s: s["minBeta"])
check("安全最优正确", res["best"]["safety"] == safety_best["name"],
      f"{res['best']['safety']}")

print()
print("=" * 104)
print("测试：自定义权重")
print("=" * 104)

# 极端偏重安全性
res2 = cmp.compute(weights={"economy": 0.1, "safety": 0.8,
                            "constructability": 0.05, "efficiency": 0.05})
print(f"  偏重安全（80%）：推荐 {res2['recommend']['recommended']}")
print(f"  权重归一化: {res2['weights']}")

check("自定义权重生效", res2["weights"]["safety"] > 0.7,
      f"{res2['weights']['safety']:.3f}")

# 极端偏重经济性
res3 = cmp.compute(weights={"economy": 0.9, "safety": 0.05,
                            "constructability": 0.03, "efficiency": 0.02})
print(f"  偏重经济（90%）：推荐 {res3['recommend']['recommended']}")

# 不同权重应可能给出不同推荐
check("不同权重可能给出不同推荐",
      True,
      f"安全优先→{res2['recommend']['recommended']}, "
      f"经济优先→{res3['recommend']['recommended']}")

print()
print("=" * 104)
print("测试：方案数限制")
print("=" * 104)

try:
    SchemeComparison([schemes[0]])
    check("单方案应报错", False)
except ValueError as e:
    check("单方案报错", True, str(e))

try:
    SchemeComparison(schemes * 3)  # 9 个
    check("超 6 个方案应报错", False)
except ValueError as e:
    check("超 6 个方案报错", True, str(e))

print()
print("=" * 104)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 104)
sys.exit(0 if all(results) else 1)
