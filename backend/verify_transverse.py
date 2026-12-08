"""
横向分布系数标定 —— 用解析解与力学恒等式验证

验证项：
1. 系数之和守恒（Ση = 1 + 偏心项抵零）
2. 对称性（偏心为 0 时各梁均分）
3. 偏心压力法公式与手算一致
4. 边界退化（B/L→0 时刚接板梁法退化为偏心压力法）
5. 单调性（偏心增大，边梁系数增大）
"""

import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.transverse import (
    lever_method, eccentric_compression, rigid_jointed, compute, _girder_positions,
)

results = []


def check(label, cond, detail=""):
    results.append(cond)
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print("=" * 84)
print("标定 1：偏心压力法公式与手算对照")
print("=" * 84)
# 5 片梁，间距 2.2m，偏心 e = 2.0m
n, d, e = 5, 2.2, 2.0
pos = _girder_positions(n, d)
sum_a2 = sum(a * a for a in pos)
print(f"  梁位置 a = {[round(p, 2) for p in pos]}")
print(f"  Σa² = {sum_a2:.3f}")

r = eccentric_compression(n, d, load_eccentricity=e)
print(f"  {'梁号':<8}{'程序 η':<12}{'手算 η':<12}{'误差'}")
max_err = 0.0
for i in range(n):
    manual = 1.0 / n + e * pos[i] / sum_a2
    err = abs(r.coefficients[i] - manual)
    max_err = max(max_err, err)
    print(f"  {i+1:<8}{r.coefficients[i]:<12.4f}{manual:<12.4f}{err:.2e}")
check("偏心压力法与手算一致", max_err < 1e-3, f"最大误差 {max_err:.2e}")

print()
print("=" * 84)
print("标定 2：系数之和守恒")
print("=" * 84)
# Σ(1/n) = 1；Σ(e·a_i/Σa²) = e·Σa_i/Σa²
# 对称布置时 Σa_i = 0，故偏心项总和为零，Ση = 1
total = sum(r.coefficients)
print(f"  Ση = {total:.6f}  （应为 1.000）")
check("系数总和为 1", abs(total - 1.0) < 1e-3, f"实际 {total:.6f}")

# 偶数梁
r6 = eccentric_compression(6, 2.0, 1.5)
print(f"  6 片梁 Ση = {sum(r6.coefficients):.6f}")
check("偶数梁系数和也为 1", abs(sum(r6.coefficients) - 1.0) < 1e-3)

print()
print("=" * 84)
print("标定 3：无偏心时应各梁均分")
print("=" * 84)
r0 = eccentric_compression(5, 2.2, load_eccentricity=0.0)
print(f"  各梁系数: {r0.coefficients}")
ok0 = all(abs(c - 0.2) < 1e-6 for c in r0.coefficients)
check("无偏心时均分 1/n", ok0, f"应为 0.2，实际 {r0.coefficients[0]}")

print()
print("=" * 84)
print("标定 4：单调性（偏心增大，边梁系数增大）")
print("=" * 84)
prev = 0.0
mono = True
for ecc in (0.0, 1.0, 2.0, 3.0):
    rr = eccentric_compression(5, 2.2, load_eccentricity=ecc)
    print(f"  e={ecc:.1f}: ηmax = {rr.maxCoefficient:.4f}")
    if rr.maxCoefficient < prev - 1e-9:
        mono = False
    prev = rr.maxCoefficient
check("ηmax 随偏心单调递增", mono)

print()
print("=" * 84)
print("标定 5：刚接板梁法在窄桥时退化为偏心压力法")
print("=" * 84)
# B/L → 0（窄桥/长跨）时 ζ → 1
narrow = rigid_jointed(5, 2.2, deck_width=8.8, span=100.0)
wide = rigid_jointed(5, 2.2, deck_width=22.0, span=30.0)
ecc_ref = eccentric_compression(5, 2.2)
print(f"  窄桥 B/L=0.088: ηmax = {narrow.maxCoefficient:.4f}")
print(f"  宽桥 B/L=0.733: ηmax = {wide.maxCoefficient:.4f}")
print(f"  偏心压力法参照: ηmax = {ecc_ref.maxCoefficient:.4f}")
check("窄桥接近偏心压力法", abs(narrow.maxCoefficient - ecc_ref.maxCoefficient) < 0.02,
      f"差 {abs(narrow.maxCoefficient - ecc_ref.maxCoefficient):.4f}")
check("宽桥分配更均匀（ηmax 更小）", wide.maxCoefficient < narrow.maxCoefficient,
      f"{wide.maxCoefficient:.4f} < {narrow.maxCoefficient:.4f}")

print()
print("=" * 84)
print("标定 6：工程合理性")
print("=" * 84)
cases = [
    ("5 梁 @2.2m, B/L=0.37", 5, 2.2, 11.0, 30.0, "T_BEAM"),
    ("6 梁 @2.4m, B/L=0.48", 6, 2.4, 14.4, 30.0, "T_BEAM"),
    ("7 梁 @2.0m, B/L=0.28", 7, 2.0, 14.0, 50.0, "T_BEAM"),
]
for label, gn, gs, dw, sp, gt in cases:
    rr = compute(gn, gs, dw, sp, gt, "midspan")
    lo, hi = min(rr.coefficients), max(rr.coefficients)
    total = sum(rr.coefficients)
    print(f"  {label:<26} η = {lo:.3f} ~ {hi:.3f}  Ση={total:.4f}  ({rr.method})")
    # 判据：系数非负、总和为1、最大值在 1/n~0.85 之间
    check(f"{label} 系数非负", lo >= -1e-9, f"min={lo:.4f}")
    check(f"{label} 总和为1", abs(total - 1.0) < 1e-3, f"Σ={total:.4f}")
    check(f"{label} 最大值合理", 1.0 / gn - 1e-6 <= hi <= 0.85,
          f"ηmax={hi:.3f}，均值={1.0/gn:.3f}")

print()
print("=" * 84)
print("标定 7：箱梁不走梁间分配")
print("=" * 84)
box = compute(1, 12.0, 12.0, 50.0, "BOX_SINGLE", "midspan")
print(f"  箱梁: {box.method}, η = {box.coefficients}")
check("箱梁分布系数为 1.0", box.coefficients == [1.0] and box.maxCoefficient == 1.0)

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
