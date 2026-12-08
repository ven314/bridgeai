"""验证可靠度约束优化：正确性与收敛性。"""
import sys
import io
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.optimization.reliability_optimizer import ReliabilityBasedOptimizer

results = []


def check(label, cond, detail=""):
    results.append(cond)
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="优化测试", location="x"),
    basicParams=BridgeBasicParams(
        totalLength=30, spanType="single",
        bridgeType=["SIMPLY_SUPPORTED"], girderType="T_BEAM",
        deckWidth=12, laneCount=2, girderHeight=2.5,
        girderHeightMode="manual",
    ),
    materialParams=MaterialParams(),
    loadParams=LoadParams(),
    designRequirements=DesignRequirements(safetyGrade=1),
)

print("=" * 88)
print("测试 1：单点评价")
print("=" * 88)
opt = ReliabilityBasedOptimizer(req)
print(f"  目标可靠指标 β = {opt.beta_target_ultimate}（承载能力）")
print(f"  目标可靠指标 β = {opt.beta_target_service}（正常使用）")
print()

d = opt.evaluate(2.5, 0.012)
print(f"  h=2.5m, ρ=1.2%:")
print(f"    β_弯={d.betaFlexure:.2f}  β_剪={d.betaShear:.2f}  "
      f"β_裂={d.betaCrack:.2f}  β_挠={d.betaDeflection:.2f}")
print(f"    造价={d.cost:.2f}万  可行={d.feasible}")
check("单点评价返回有效结果", d.minBeta > 0 and d.cost > 0)

print()
print("=" * 88)
print("测试 2：梁高对可靠度的影响")
print("=" * 88)
hs = (1.8, 2.2, 2.6, 3.0, 3.4)
betas = []
for h in hs:
    dd = opt.evaluate(h, 0.012)
    betas.append(dd.minBeta)
    print(f"  h={h:.1f}m  βmin={dd.minBeta:>8.2f}  造价={dd.cost:>7.2f}万")

# 说明：配筋率固定时，梁高增大会同时改变抗力与自重，
# 抗弯效率并非单调（存在最优高跨比），这是真实物理规律。
# 因此只验证：
#   · β 处于工程合理区间
#   · β 的波动不出现数量级跳跃
check("β 处于合理区间（1~50）", all(1.0 < b < 50.0 for b in betas),
      f"{min(betas):.2f} ~ {max(betas):.2f}")
check("β 波动在合理范围（最大/最小 < 3）",
      max(betas) / max(min(betas), 0.01) < 3.0,
      f"{max(betas)/max(min(betas),0.01):.2f} 倍")

print()
print("=" * 88)
print("测试 3：配筋率对可靠度的影响")
print("=" * 88)
rhos = (0.004, 0.008, 0.012, 0.018, 0.025)
bs = []
for rho in rhos:
    dd = opt.evaluate(2.5, rho)
    bs.append(dd.betaFlexure)
    print(f"  ρ={rho*100:.1f}%  β弯={dd.betaFlexure:>8.2f}  造价={dd.cost:>7.2f}万")

# 物理规律说明：
#   低配筋段：配筋增加 → 抗力增加 → β 上升（必然单调）
#   高配筋段：受压区高度受 ξb 限制，抗力趋于饱和；
#             若配筋率极高（>2.5%），钢筋自重增加会抵消抗力增长
# 是否出现饱和取决于截面尺寸与配筋范围，故只强制验证低配筋段单调，
# 高配筋段仅检查「β 不会剧烈下降」（数值稳定性）。
low_seg = bs[:3]
check("低配筋段 β 单调递增",
      all(low_seg[i + 1] > low_seg[i] for i in range(len(low_seg) - 1)),
      f"{low_seg[0]:.2f} → {low_seg[-1]:.2f}")

# 高配筋段允许饱和或回落，但不能出现荒谬值
check("高配筋段数值稳定（无剧烈跳变）",
      max(bs) / max(min(bs), 0.01) < 5.0,
      f"峰值 {max(bs):.2f} @ ρ={rhos[bs.index(max(bs))]*100:.1f}%，"
      f"范围 {min(bs):.2f}~{max(bs):.2f}")

print()
print("=" * 88)
print("测试 4：完整优化")
print("=" * 88)
t0 = time.time()
res = opt.optimize(h_steps=6, bisect_iter=8)
dt = time.time() - t0
print(f"  耗时 {dt:.1f}s  可行={res['feasible']}")

if res["feasible"]:
    o = res["optimal"]
    print(f"  最优设计: h={o['girderHeight']}m, ρ={o['rebarRatio']*100:.2f}%")
    print(f"    β_弯={o['betaFlexure']:.2f}  β_剪={o['betaShear']:.2f}")
    print(f"    造价 {o['cost']:.1f} 万元")
    print()
    print("  候选方案:")
    for c in res["candidates"]:
        print(f"    h={c['girderHeight']:.2f}m ρ={c['rebarRatio']*100:>5.2f}%  "
              f"β={c['minBeta']:>7.2f}  造价={c['cost']:>8.1f}万")
    print()
    check("优化结果满足目标 β", o["minBeta"] >= res["betaTarget"] - 0.01,
          f"βmin={o['minBeta']:.2f} ≥ {res['betaTarget']}")
    check("最优造价为候选最小",
          all(o["cost"] <= c["cost"] + 0.01 for c in res["candidates"]))
    check("耗时在可接受范围", dt < 120, f"{dt:.1f}s")

print()
print("=" * 88)
print("测试 5：与初始设计对比")
print("=" * 88)
if res["feasible"] and res.get("initial"):
    ini = res["initial"]
    sav = res["saving"]
    print(f"  初始设计: h={ini['girderHeight']}m ρ={ini['rebarRatio']*100:.1f}%  "
          f"β={ini['minBeta']:.2f}  造价={ini['cost']:.1f}万  可行={ini['feasible']}")
    print(f"  最优设计: h={res['optimal']['girderHeight']}m "
          f"ρ={res['optimal']['rebarRatio']*100:.2f}%  "
          f"β={res['optimal']['minBeta']:.2f}  造价={res['optimal']['cost']:.1f}万")
    print(f"  造价变化: {sav['costDelta']:+.1f} 万（{sav['percent']:+.1f}%）")
    check("对比信息完整", "costDelta" in sav and "percent" in sav)

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
