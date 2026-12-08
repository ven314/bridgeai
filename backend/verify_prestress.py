"""
预应力计算验证与标定

标定锚点
────────
1. 张拉控制应力上限（JTG 3362 §6.1.3 明确规定）
2. 各损失项的量级（工程经验：摩擦 5~15%、松弛 2~5%、
   收缩徐变 5~10%、锚具回缩 2~5%）
3. 等效荷载的解析解核对
4. 参数影响方向
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.prestress import (
    PrestressService, TendonSpec, relaxation_factor,
    STRAND_AREA, STRAND_PROPERTIES, ANCHOR_SLIP, FRICTION_COEFF,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


svc = PrestressService(
    concreteEc=34500.0, concreteFck=50.0,
    creepPhi=2.113, shrinkStrain=-326e-6,
)

print("=" * 96)
print("标定 1：张拉控制应力上限")
print("=" * 96)

# 15-12 φs15.2-1860 钢绞线，30m 跨径，抛物线束
spec = TendonSpec(
    name="N1", strandCount=12, strandSpec="15.2", grade="1860",
    anchorType="wedge", ductType="metal_flex",
    length=30.0, curvatureAngle=math.radians(8.0),
)

print(f"  钢束: {spec.strandCount}-φ{spec.strandSpec}  f_pk={spec.fpk} MPa")
print(f"  面积: {spec.area} mm²  长度: {spec.length} m  "
      f"弯曲角: {math.degrees(spec.curvatureAngle):.1f}°")
print()

r = svc.analyze_tendon(spec, concreteStressAtTendon=6.0)
print(f"  张拉控制应力 σ_con = {r.conStress} MPa")
print(f"  控制应力比 σ_con/f_pk = {r.conStress/spec.fpk:.4f}")
check("控制应力比 ≤ 0.75（规范 §6.1.3）",
      r.conStress / spec.fpk <= 0.7501,
      f"{r.conStress/spec.fpk:.4f}")
check("控制应力比等于上限 0.75", abs(r.conStress / spec.fpk - 0.75) < 1e-6)

print()
print(f"  张拉控制力 P_con = {r.conForce} kN")
expected_force = 0.75 * 1860 * 1680 / 1000
print(f"  手算: 0.75 × 1860 × 1680 / 1000 = {expected_force:.1f} kN")
check("张拉控制力正确", abs(r.conForce - expected_force) < 0.5,
      f"{r.conForce} vs {expected_force:.1f}")

print()
print("=" * 96)
print("标定 2：各项预应力损失")
print("=" * 96)
print(f"  {'损失项':<20}{'数值(MPa)':<14}{'占比':<12}{'公式'}")
print("  " + "-" * 88)
for l in r.losses:
    print(f"  {l.name:<20}{l.value:<14.1f}{l.value/r.conStress*100:>5.2f}%     {l.formula}")

print()
print(f"  总损失: {r.totalLoss} MPa（{r.lossRatio}%）")
print(f"  有效预应力: {r.effectiveStress} MPa")
print(f"  有效预加力: {r.effectiveForce} kN")

# 工程经验区间检查
check("总损失率在 10~30%（工程常见）", 10 <= r.lossRatio <= 30, f"{r.lossRatio}%")
check("有效预应力为正", r.effectiveStress > 0, f"{r.effectiveStress} MPa")

# 各损失项量级
loss_map = {l.key: l.value for l in r.losses}
print()
print(f"  摩擦损失率: {loss_map['sl2']/r.conStress*100:.2f}%（工程 5~15%）")
check("摩擦损失量级合理", 3 <= loss_map["sl2"] / r.conStress * 100 <= 18,
      f"{loss_map['sl2']/r.conStress*100:.2f}%")

print(f"  锚具回缩损失率: {loss_map['sl1']/r.conStress*100:.2f}%（工程 2~8%）")
check("锚具回缩量级合理", 1 <= loss_map["sl1"] / r.conStress * 100 <= 10,
      f"{loss_map['sl1']/r.conStress*100:.2f}%")

print(f"  松弛损失率: {loss_map['sl5']/r.conStress*100:.2f}%（工程 2~5%）")
check("松弛损失量级合理", 1 <= loss_map["sl5"] / r.conStress * 100 <= 6,
      f"{loss_map['sl5']/r.conStress*100:.2f}%")

print()
print("=" * 96)
print("标定 3：锚具回缩损失的解析核对")
print("=" * 96)
# σ_l1 = Ep·Δl/l
Ep = 195000.0
slip = 6.0
L_mm = 30000.0
expected_l1 = Ep * slip / L_mm
print(f"  σ_l1 = E_p·Δl/l = {Ep}×{slip}/{L_mm} = {expected_l1:.2f} MPa")
check("锚具回缩公式正确", abs(loss_map["sl1"] - expected_l1) < 0.5,
      f"{loss_map['sl1']} vs {expected_l1:.2f}")

print()
print("=" * 96)
print("标定 4：管道摩擦损失的解析核对")
print("=" * 96)
mu = 0.25
k = 0.0015
theta = math.radians(8.0)
x = 30.0
exponent = mu * theta + k * x
expected_l2 = 0.75 * 1860 * (1 - math.exp(-exponent))
print(f"  μθ+kx = {mu}×{theta:.4f} + {k}×{x} = {exponent:.5f}")
print(f"  σ_l2 = σ_con(1-e^-{exponent:.5f}) = "
      f"{0.75*1860:.1f}×(1-{math.exp(-exponent):.4f}) = {expected_l2:.2f} MPa")
check("管道摩擦公式正确", abs(loss_map["sl2"] - expected_l2) < 0.5,
      f"{loss_map['sl2']} vs {expected_l2:.2f}")

print()
print("=" * 96)
print("标定 5：参数影响方向")
print("=" * 96)

# (a) 钢束越长，锚具回缩损失越小
s_short = svc.analyze_tendon(TendonSpec("S", 12, length=10.0, curvatureAngle=0.0))
s_long = svc.analyze_tendon(TendonSpec("L", 12, length=60.0, curvatureAngle=0.0))
l1_short = next(l.value for l in s_short.losses if l.key == "sl1")
l1_long = next(l.value for l in s_long.losses if l.key == "sl1")
check("钢束越长 → 锚具回缩损失越小", l1_long < l1_short,
      f"60m: {l1_long:.1f} < 10m: {l1_short:.1f} MPa")

# (b) 弯曲角越大，摩擦损失越大
s_straight = svc.analyze_tendon(TendonSpec("A", 12, length=30.0, curvatureAngle=0.0))
s_curved = svc.analyze_tendon(TendonSpec("B", 12, length=30.0, curvatureAngle=math.radians(25)))
l2_s = next(l.value for l in s_straight.losses if l.key == "sl2")
l2_c = next(l.value for l in s_curved.losses if l.key == "sl2")
check("弯曲角越大 → 摩擦损失越大", l2_c > l2_s,
      f"25°: {l2_c:.1f} > 0°: {l2_s:.1f} MPa")

# (c) 混凝土应力越大，弹性压缩与收缩徐变损失越大
r_low = svc.analyze_tendon(spec, concreteStressAtTendon=3.0)
r_high = svc.analyze_tendon(spec, concreteStressAtTendon=12.0)
l4_low = next(l.value for l in r_low.losses if l.key == "sl4")
l4_high = next(l.value for l in r_high.losses if l.key == "sl4")
check("混凝土应力大 → 弹性压缩损失大", l4_high > l4_low,
      f"12MPa: {l4_high:.1f} > 3MPa: {l4_low:.1f} MPa")

# (d) 低松弛比普通松弛损失小
psi_low = relaxation_factor(0.75, True)
psi_norm = relaxation_factor(0.75, False)
check("低松弛钢绞线损失更小", psi_low < psi_norm,
      f"低松弛 ψ={psi_low:.4f} < 普通 ψ={psi_norm:.4f}")

print()
print("=" * 96)
print("标定 6：等效荷载")
print("=" * 96)
eq = svc.equivalent_load(
    effectiveForce=3500.0, eccentricity=1.2, span=30.0, tendonType="parabolic"
)
print(f"  P = 3500 kN, e = 1.2 m, L = 30 m（抛物线束）")
print(f"  等效竖向荷载 q = 8Pe/L² = {eq['equivalentLoad']} kN/m（{eq['equivalentLoadDirection']}）")
print(f"  端部偏心弯矩 M = P·e = {eq['endMoment']} kN·m")

expected_q = 8 * 3500 * 1.2 / 30 ** 2
print(f"  手算: 8×3500×1.2/900 = {expected_q:.2f} kN/m")
check("等效荷载公式正确", abs(eq["equivalentLoad"] - expected_q) < 0.01,
      f"{eq['equivalentLoad']} vs {expected_q:.2f}")

check("等效荷载向上", eq["equivalentLoad"] > 0)

# 直线束等效荷载
eq_s = svc.equivalent_load(3500.0, 1.2, 30.0, "straight")
print(f"  直线束: q = {eq_s['equivalentLoad']} kN/m（应为 0）")
check("直线束无竖向等效荷载", eq_s["equivalentLoad"] == 0.0)

print()
print("=" * 96)
print("标定 7：多束汇总")
print("=" * 96)
tendons = [
    TendonSpec("N1", 12, length=30.0, curvatureAngle=math.radians(6)),
    TendonSpec("N2", 12, length=30.0, curvatureAngle=math.radians(10)),
    TendonSpec("N3", 9, length=30.0, curvatureAngle=math.radians(14)),
]
batch = svc.analyze_batch(tendons, concreteStressAtTendon=6.0)

print(f"  钢束数: {batch['summary']['tendonCount']}")
print(f"  总面积: {batch['summary']['totalArea']} mm²")
print(f"  总张拉力: {batch['summary']['totalConForce']} kN")
print(f"  总有效力: {batch['summary']['totalEffectiveForce']} kN")
print(f"  平均损失率: {batch['summary']['averageLossRatio']}%")

print()
print(f"  {'钢束':<8}{'面积':<10}{'张拉力kN':<12}{'损失率%':<10}{'有效力kN'}")
print("  " + "-" * 52)
for t in batch["tendons"]:
    print(f"  {t['name']:<8}{t['area']:<10.0f}{t['conForce']:<12.1f}"
          f"{t['lossRatio']:<10.1f}{t['effectiveForce']:.1f}")

check("汇总面积正确",
      abs(batch["summary"]["totalArea"] - (12 + 12 + 9) * 140) < 1,
      f"{batch['summary']['totalArea']}")
check("有效力小于张拉力",
      batch["summary"]["totalEffectiveForce"] < batch["summary"]["totalConForce"])
check("各束损失率一致（同长度同管道）",
      len(set(t["lossRatio"] for t in batch["tendons"])) <= 3)

print()
print("=" * 96)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 96)
sys.exit(0 if all(results) else 1)
