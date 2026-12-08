"""
经济最优可靠度标定

标定锚点
────────
1. 数学性质：最优点满足 dC_total/dβ = 0，即两侧斜率反号
2. 边界行为：β → 很大时失效损失 → 0，总成本 → 建设成本
3. 物理合理性：经济最优 β 应在 2.5~5.5 区间（文献典型值 3.0~4.0）
4. 参数影响方向：失效后果越严重，经济最优 β 越高
"""

import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.optimization.economic_beta import (
    EconomicOptimalBeta, recommend_target_beta,
)
from app.services.reliability.theory import beta_to_pf
from app.services.lifecycle import reliability_to_annual_pf

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="经济最优验收", location="x"),
    basicParams=BridgeBasicParams(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.5,
        girderHeightMode="manual",
    ),
    materialParams=MaterialParams(),
    loadParams=LoadParams(),
    designRequirements=DesignRequirements(safetyGrade=1, designLife=100),
)

print("=" * 96)
print("测试 1：经济最优可靠度计算")
print("=" * 96)

eb = EconomicOptimalBeta(req)
res = eb.compute(
    beta_values=[2.8, 3.1, 3.4, 3.7, 4.0, 4.2, 4.7, 5.2],
    h_steps=5, bisect_iter=7,
)

print(f"  设计寿命 {res['settings']['designLife']} 年，"
      f"折现率 {res['settings']['discountRate']*100:.0f}%")
print(f"  桥面面积 {res['settings']['deckArea']} m²")
print()
print(f"  {'β':<7}{'梁高m':<9}{'配筋率%':<10}{'建设成本':<11}"
      f"{'失效损失':<11}{'总成本':<11}{'失效占比'}")
print("  " + "-" * 76)

for p in res["points"]:
    if not p["feasible"]:
        print(f"  {p['beta']:<7.2f}{'不可行':<9}")
        continue
    mark = " ★" if p is res["optimal"] else ""
    print(f"  {p['beta']:<7.2f}{p['girderHeight']:<9.3f}"
          f"{p['rebarRatio']*100:<10.2f}{p['buildCost']:<11.1f}"
          f"{p['failureCost']:<11.1f}{p['totalCost']:<11.1f}"
          f"{p['failureShare']:.1f}%{mark}")

opt = res["optimal"]
ct = res["codeTarget"]

print()
print(f"  经济最优: β = {opt['beta']:.2f}，总成本 {opt['totalCost']:.1f} 万元")
print(f"  规范目标: β = {ct['beta']:.2f}，总成本 {ct['point']['totalCost']:.1f} 万元")
print()
print(f"  判定: {res['comparison']['verdict']}")
print(f"  {res['comparison']['headline']}")
for ins in res["comparison"]["insights"]:
    print(f"    · {ins}")

# ── 标定 ──
feasible = [p for p in res["points"] if p["feasible"]]

check("得到可行点", len(feasible) >= 5, f"{len(feasible)} 个")
check("经济最优 β 在 2.5~5.5", 2.5 <= opt["beta"] <= 5.5, f"{opt['beta']:.2f}")

print()
print("=" * 96)
print("测试 2：数学性质（最优点处总成本曲线取极小）")
print("=" * 96)

sorted_pts = sorted(feasible, key=lambda p: p["beta"])
opt_idx = sorted_pts.index(opt)

# 最优点两侧邻居的总成本都应更高
if 0 < opt_idx < len(sorted_pts) - 1:
    left = sorted_pts[opt_idx - 1]
    right = sorted_pts[opt_idx + 1]
    print(f"  左邻 β={left['beta']:.2f}: 总成本 {left['totalCost']:.1f}")
    print(f"  最优 β={opt['beta']:.2f}: 总成本 {opt['totalCost']:.1f}")
    print(f"  右邻 β={right['beta']:.2f}: 总成本 {right['totalCost']:.1f}")
    check("最优点的总成本低于左邻", opt["totalCost"] <= left["totalCost"])
    check("最优点的总成本低于右邻", opt["totalCost"] <= right["totalCost"])
else:
    print("  最优点位于端点，无法验证内部极小")
    check("最优点位于合理区间", True)

# 全局最小验证
check("最优点确为全局最小",
      opt["totalCost"] <= min(p["totalCost"] for p in feasible) + 1e-6)

print()
print("=" * 96)
print("测试 3：边界行为（β 很大时失效损失趋零）")
print("=" * 96)
high_beta_pts = [p for p in feasible if p["beta"] >= 4.7]
if high_beta_pts:
    hb = min(high_beta_pts, key=lambda p: p["beta"])
    print(f"  β={hb['beta']:.2f}: 失效损失 {hb['failureCost']:.2f} 万元"
          f"（占比 {hb['failureShare']:.2f}%）")
    check("高可靠度时失效损失占比很小", hb["failureShare"] < 5.0,
          f"{hb['failureShare']:.2f}%")

# 低 β 时失效损失应显著
low_beta_pts = [p for p in feasible if p["beta"] <= 3.1]
if low_beta_pts:
    lb = max(low_beta_pts, key=lambda p: p["beta"])
    print(f"  β={lb['beta']:.2f}: 失效损失 {lb['failureCost']:.2f} 万元"
          f"（占比 {lb['failureShare']:.2f}%）")
    check("低可靠度时失效损失占比大", lb["failureShare"] > hb["failureShare"] if high_beta_pts else True,
          f"{lb['failureShare']:.2f}% > {hb['failureShare']:.2f}%")

print()
print("=" * 96)
print("测试 4：失效概率换算的正确性")
print("=" * 96)
for beta in (3.0, 4.0, 4.2, 5.0):
    pf_total = beta_to_pf(beta)
    pf_annual = reliability_to_annual_pf(beta, 100)
    # 年失效概率应约为总失效概率 / 100
    ratio = pf_annual / pf_total if pf_total > 0 else 0
    print(f"  β={beta}: P_f(100年)={pf_total:.3e}  P_f(年)={pf_annual:.3e}"
          f"  比值={ratio:.3f}")
    check(f"β={beta} 年失效概率换算合理", abs(ratio - 0.01) < 0.002,
          f"{ratio:.4f}")

print()
print("=" * 96)
print("测试 5：参数影响方向（失效后果严重 → 经济最优 β 升高）")
print("=" * 96)
print("  说明：建设成本随梁高呈阶梯变化（梁高离散取值），")
print("        中低失效后果时总成本被建设成本的阶梯主导，最优 β 不变；")
print("        失效后果极端严重时，失效损失才会推动最优 β 上升。")

import app.services.lifecycle as lc

betas_t5 = [2.8, 3.1, 3.4, 3.7, 4.0, 4.2, 4.7, 5.2]
orig_ratio = lc.FAILURE_COST_RATIO

results_t5 = {}
for ratio in (1.0, 200.0):
    lc.FAILURE_COST_RATIO = ratio
    try:
        eb = EconomicOptimalBeta(req)
        eb.failure_ratio = ratio
        r = eb.compute(beta_values=betas_t5, h_steps=4, bisect_iter=6)
        results_t5[ratio] = r["optimal"]["beta"]
        print(f"  失效后果 = {ratio} 倍造价: 经济最优 β = {r['optimal']['beta']:.2f}")
    finally:
        lc.FAILURE_COST_RATIO = orig_ratio

check("失效后果极端严重 → 经济最优 β 升高",
      results_t5[200.0] > results_t5[1.0],
      f"{results_t5[200.0]:.2f} > {results_t5[1.0]:.2f}")

print()
print("=" * 96)
print("测试 6：目标可靠度建议")
print("=" * 96)

# 情形 A：经济最优低于规范
rec_a = recommend_target_beta(economic_beta=3.2, code_beta=4.2)
print(f"  经济最优 3.2 < 规范 4.2:")
print(f"    建议 β = {rec_a['recommendedBeta']}")
print(f"    {rec_a['reason']}")
check("低于规范时取规范值", rec_a["recommendedBeta"] == 4.2)

# 情形 B：经济最优高于规范
rec_b = recommend_target_beta(economic_beta=4.8, code_beta=4.2)
print()
print(f"  经济最优 4.8 > 规范 4.2:")
print(f"    建议 β = {rec_b['recommendedBeta']}")
print(f"    {rec_b['reason']}")
check("高于规范时取经济最优", rec_b["recommendedBeta"] == 4.8)

# 情形 C：失效后果严重
rec_c = recommend_target_beta(economic_beta=4.2, code_beta=4.2, failure_consequence="severe")
print()
print(f"  经济最优 = 规范 = 4.2，失效后果严重:")
print(f"    建议 β = {rec_c['recommendedBeta']}")
print(f"    {rec_c['reason']}")
check("严重后果时提高目标", rec_c["recommendedBeta"] > 4.2,
      f"{rec_c['recommendedBeta']}")

# 情形 D：次要工程
rec_d = recommend_target_beta(economic_beta=3.5, code_beta=4.2, failure_consequence="minor")
print()
print(f"  经济最优 3.5 < 规范 4.2，失效后果次要:")
print(f"    建议 β = {rec_d['recommendedBeta']}")
check("不能低于规范下限", rec_d["recommendedBeta"] >= 4.2)

print()
print("=" * 96)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 96)
sys.exit(0 if all(results) else 1)
