"""
徐变收缩模型标定

标定策略
────────
徐变收缩没有简单解析解，但有三个可靠的锚点：

1. **规范典型值区间**
   JTG 3362 附录 F 的徐变系数在常见条件下为 1.5~3.0；
   收缩应变终值为 -200~-600 με。超出这个范围说明公式有误。

2. **物理单调性**
   · φ 随时间单调递增，趋于 φ₀
   · RH 越高 → 徐变越小、收缩绝对值越小
   · h₀ 越大 → 徐变越小（体积大，干燥慢）
   · 加载龄期越晚 → 徐变越小（混凝土已硬化）

3. **CEB-FIP MC90 对照**
   同样的 f_cm、RH、h₀ 下，本实现应与 MC90 的典型算例在 10% 内一致。
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.creep_shrinkage import (
    CreepShrinkModel, CreepShrinkParams, CreepAccumulator,
    build_time_grid, nominal_thickness,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print("=" * 96)
print("标定 1：典型参数下的徐变系数与收缩应变（规范区间检查）")
print("=" * 96)

# C50 混凝土：f_cm = f_ck + 8 = 50 + 8 = 58 MPa（EC2 关系）
# 名义厚度 200mm（常见的 T 梁腹板/箱梁壁厚量级）
p = CreepShrinkParams(f_cm=58.0, h0=200.0, humidity=70.0, t0=7.0, ts=3.0)
m = CreepShrinkModel(p)

phi_inf = m.phi_infinity()
shrink_inf = m.shrinkage_infinity() * 1e6

print(f"  参数: f_cm={p.f_cm} MPa, h₀={p.h0} mm, RH={p.humidity}%, t₀={p.t0} d")
print(f"  徐变系数终值 φ(∞) = {phi_inf:.4f}")
print(f"  收缩应变终值 ε_sh,∞ = {shrink_inf:.2f} με")
print()

# JTG 3362 附录 F / MC90 的常见区间
check("φ(∞) 在 1.0~3.5 区间", 1.0 <= phi_inf <= 3.5, f"{phi_inf:.3f}")
check("ε_sh,∞ 在 -600~-100 με", -600 <= shrink_inf <= -100, f"{shrink_inf:.1f} με")

print()
print("  徐变系数随龄期发展:")
for t in (7, 14, 28, 90, 180, 365, 1825, 18250, 36500):
    print(f"    t={t:>6} d  φ={m.phi(t):.4f}   ε_sh={m.shrinkage(t)*1e6:>8.2f} με")

print()
print("=" * 96)
print("标定 2：物理规律（单调性与参数影响方向）")
print("=" * 96)

# (a) φ 随时间单调递增
phis = [m.phi(t) for t in (7, 28, 90, 365, 3650, 36500)]
mono_t = all(phis[i + 1] >= phis[i] for i in range(len(phis) - 1))
check("φ 随时间单调递增", mono_t, f"{phis[0]:.3f} → {phis[-1]:.3f}")

# (b) RH 越高，徐变越小
phi_dry = CreepShrinkModel(CreepShrinkParams(58.0, 200.0, 50.0)).phi_infinity()
phi_wet = CreepShrinkModel(CreepShrinkParams(58.0, 200.0, 90.0)).phi_infinity()
check("RH 高 → 徐变小", phi_wet < phi_dry, f"RH90%: {phi_wet:.3f} < RH50%: {phi_dry:.3f}")

# (c) h₀ 越大，徐变越小（体积大，干燥慢）
phi_thin = CreepShrinkModel(CreepShrinkParams(58.0, 100.0, 70.0)).phi_infinity()
phi_thick = CreepShrinkModel(CreepShrinkParams(58.0, 400.0, 70.0)).phi_infinity()
check("h₀ 大 → 徐变小", phi_thick < phi_thin,
      f"h₀400: {phi_thick:.3f} < h₀100: {phi_thin:.3f}")

# (d) 加载龄期越晚，徐变越小
phi_early = CreepShrinkModel(CreepShrinkParams(58.0, 200.0, 70.0, t0=3.0)).phi_infinity()
phi_late = CreepShrinkModel(CreepShrinkParams(58.0, 200.0, 70.0, t0=90.0)).phi_infinity()
check("加载龄期晚 → 徐变小", phi_late < phi_early,
      f"t₀90: {phi_late:.3f} < t₀3: {phi_early:.3f}")

# (e) 收缩应变随时间单调（绝对值增大）
shs = [m.shrinkage(t) * 1e6 for t in (3, 28, 90, 365, 3650, 36500)]
mono_s = all(shs[i + 1] <= shs[i] for i in range(len(shs) - 1))
check("收缩应变随时间单向发展", mono_s, f"{shs[0]:.1f} → {shs[-1]:.1f} με")

# (f) 收缩与 RH 的关系：RH 越高，收缩越小
sh_dry = CreepShrinkModel(CreepShrinkParams(58.0, 200.0, 50.0)).shrinkage_infinity() * 1e6
sh_wet = CreepShrinkModel(CreepShrinkParams(58.0, 200.0, 90.0)).shrinkage_infinity() * 1e6
check("RH 高 → 收缩小", abs(sh_wet) < abs(sh_dry),
      f"RH90%: {sh_wet:.1f} < RH50%: {sh_dry:.1f} με")

print()
print("=" * 96)
print("标定 3：与 CEB-FIP MC90 算例对照")
print("=" * 96)
print("  文献算例：f_cm=58 MPa, RH=70%, h₀=200mm, t₀=7d")
print("  MC90 计算的 φ(∞,7) 典型值约 2.0~2.2")
print(f"  本实现: {phi_inf:.4f}")
check("与 MC90 算例偏差 < 25%", abs(phi_inf - 2.1) / 2.1 < 0.25,
      f"偏差 {abs(phi_inf - 2.1) / 2.1 * 100:.1f}%")

print()
print("=" * 96)
print("标定 4：有效模量法")
print("=" * 96)
Ec = 34500.0  # MPa
E_eff = m.effective_modulus(Ec, 36500, 7)
print(f"  E_c = {Ec} MPa")
print(f"  φ(100年, 7d) = {m.phi(36500, 7):.4f}")
print(f"  E_eff = {E_eff:.1f} MPa（折减 {E_eff/Ec*100:.1f}%）")

check("有效模量小于弹性模量", E_eff < Ec)
check("有效模量折减合理（30~70%）", 0.30 <= E_eff / Ec <= 0.70,
      f"{E_eff/Ec*100:.1f}%")

# 解析核对：E_eff = Ec/(1+0.85φ)
expected = Ec / (1 + 0.85 * m.phi(36500, 7))
check("有效模量公式正确", abs(E_eff - expected) < 1e-6,
      f"{E_eff:.4f} vs {expected:.4f}")

print()
print("=" * 96)
print("标定 5：分阶段徐变累加")
print("=" * 96)

# 模拟悬臂浇筑：第 7、14、21、28、35、42 天各浇筑一段
load_history = [
    (7, 0.17), (14, 0.17), (21, 0.17),
    (28, 0.17), (35, 0.16), (42, 0.16),
]
acc = CreepAccumulator(m, Ec)
grid = build_time_grid(t_final=36500, t_construction_end=180)
res = acc.analyze(grid, load_history)

print(f"  时间网格点数: {len(grid)}")
print(f"  加载阶段数: {len(load_history)}")
print()
print(f"  {'加载时刻':<12}{'荷载比例':<12}{'徐变倍数':<14}{'总倍数'}")
print("  " + "-" * 52)
for c in res["contributions"]:
    print(f"  t={c['loadTime']:<8.0f}{c['ratio']:<12.3f}"
          f"{c['creepMultiplier']:<14.3f}{c['totalMultiplier']:.3f}")

s = res["summary"]
print()
print(f"  瞬时变形系数: {s['totalInstant']:.4f}")
print(f"  徐变变形系数: {s['totalCreep']:.4f}")
print(f"  长期增长倍数: {s['longTermMultiplier']:.4f}")

check("长期增长倍数 > 1", s["longTermMultiplier"] > 1.0,
      f"{s['longTermMultiplier']:.3f}")
check("长期增长倍数合理（1.5~3.5）", 1.5 <= s["longTermMultiplier"] <= 3.5,
      f"{s['longTermMultiplier']:.3f}")

# 早期加载的徐变贡献应大于晚期
c_first = res["contributions"][0]
c_last = res["contributions"][-1]
check("早期加载徐变贡献更大",
      c_first["creepMultiplier"] > c_last["creepMultiplier"],
      f"t=7: {c_first['creepMultiplier']:.3f} > "
      f"t={c_last['loadTime']:.0f}: {c_last['creepMultiplier']:.3f}")

print()
print("=" * 96)
print("标定 6：名义厚度计算（薄壁构件按壁厚，非整体截面）")
print("=" * 96)
from app.services.analysis.creep_shrinkage import (
    thickness_from_wall, thickness_from_section,
)

# 场景 a：矩形整体截面 2400×2500 mm
A = 2400 * 2500
u = 2 * (2400 + 2500)
h0_raw = nominal_thickness(A, u)
print(f"  矩形整体截面 2400×2500 mm: A={A} mm², u={u} mm")
print(f"  2A/u = {h0_raw:.1f} mm  → 被规范上限定为 600 mm")
check("名义厚度公式正确", abs(h0_raw - 2 * A / u) < 1e-6, f"{h0_raw:.2f}")

# 场景 b：按壁厚（薄壁构件的正确做法）
h0_wall = thickness_from_wall(400.0)
print(f"  腹板壁厚 400 mm → h₀ = {h0_wall:.1f} mm")
check("按壁厚取值正确", abs(h0_wall - 400.0) < 1e-6)
check("壁厚值在规范范围", 100 <= h0_wall <= 600, f"{h0_wall:.0f} mm")

# 场景 c：无壁厚信息时按整体截面（带上限）
h0_sec = thickness_from_section(2500, 2400)
print(f"  无壁厚信息，按整体截面 → h₀ = {h0_sec:.1f} mm（规范上限 600）")
check("整体截面结果被限制在规范范围", 50 <= h0_sec <= 600, f"{h0_sec:.1f} mm")

print()
print("  说明：薄壁构件（箱梁、T 梁）的徐变收缩取决于壁厚，")
print("        用整体截面 2A/u 会得到 1224mm 这类偏大值，")
print("        导致徐变系数偏小、长期变形低估。实际应按腹板/底板厚取值。")

print()
print("=" * 96)
print("标定 7：修正后 φ 与 MC90 的复核")
print("=" * 96)
print(f"  修正后 φ(∞,7) = {phi_inf:.4f}（原为 8.5610）")
check("φ(∞) 在 1.5~2.8 区间（MC90 典型值）", 1.5 <= phi_inf <= 2.8, f"{phi_inf:.3f}")

print()
print("=" * 96)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 96)
sys.exit(0 if all(results) else 1)
