"""
影响线有限元模型标定 —— 与解析解对照

这是判断实现是否正确的唯一可靠办法：
任何看起来"合理"的结果，都必须先通过解析解验证。
"""

import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.influence_line import (
    BeamModel, influence_line, lane_load_effects, dead_load_effects,
)

E = 3.45e7          # C50 弹性模量 (kN/m²)
b_girder = 0.5      # 等效梁宽 (m)
h_girder = 2.5      # 梁高 (m)
I = b_girder * h_girder ** 3 / 12.0
EI = E * I

print("=" * 78)
print("标定 1：简支梁跨中挠度 —— 与 5wL⁴/(384EI) 对照")
print("=" * 78)

L = 30.0
w = 50.0  # kN/m
model = BeamModel([L], EI, elements_per_span=32)
res = dead_load_effects(model, w, L / 2.0)
# 支座剪力：支座在 x=0，其右侧截面剪力为 -wL/2
res_end = dead_load_effects(model, w, 1e-6)

d_analytic = 5 * w * L ** 4 / (384 * EI) * 1000.0  # mm
print(f"  解析解 5wL⁴/(384EI) = {d_analytic:.4f} mm")
print(f"  有限元               = {res['deflection']:.4f} mm")
err = abs(res["deflection"] - d_analytic) / abs(d_analytic) * 100
print(f"  相对误差             = {err:.4f}%  [{'PASS' if err < 0.5 else 'FAIL'}]")

print()
print("=" * 78)
print("标定 2：简支梁跨中弯矩 —— 与 wL²/8 对照")
print("=" * 78)
M_analytic = w * L ** 2 / 8.0
print(f"  解析解 wL²/8 = {M_analytic:.2f} kN·m")
print(f"  有限元       = {res['moment']:.2f} kN·m")
err2 = abs(abs(res["moment"]) - M_analytic) / M_analytic * 100
print(f"  相对误差     = {err2:.4f}%  [{'PASS' if err2 < 0.5 else 'FAIL'}]")

print()
print("=" * 78)
print("标定 3：简支梁支座剪力 —— 与 wL/2 对照")
print("=" * 78)
V_analytic = w * L / 2.0
print(f"  解析解 wL/2 = {V_analytic:.2f} kN")
print(f"  有限元      = {abs(res_end['shear']):.2f} kN")
err3 = abs(abs(res_end["shear"]) - V_analytic) / V_analytic * 100
print(f"  相对误差    = {err3:.4f}%  [{'PASS' if err3 < 0.5 else 'FAIL'}]")

print()
print("=" * 78)
print("标定 4：两跨连续梁中支座弯矩 —— 与 -wL²/8 对照")
print("=" * 78)
# 等跨连续梁：中支座负弯矩 M_B = -wL²/8
L2 = 20.0
model2 = BeamModel([L2, L2], EI, elements_per_span=8)
res2 = dead_load_effects(model2, w, L2)  # 中支座位置
M_B_analytic = -w * L2 ** 2 / 8.0
print(f"  解析解 -wL²/8 = {M_B_analytic:.2f} kN·m")
print(f"  有限元        = {res2['moment']:.2f} kN·m")
err4 = abs(abs(res2["moment"]) - abs(M_B_analytic)) / abs(M_B_analytic) * 100
print(f"  相对误差      = {err4:.4f}%  [{'PASS' if err4 < 2.0 else 'FAIL'}]")

print()
print("=" * 78)
print("标定 5：网格无关性 —— 单元数增加结果应收敛")
print("=" * 78)
for eps in (2, 4, 8, 16, 32):
    m = BeamModel([L], EI, elements_per_span=eps)
    r = dead_load_effects(m, w, L / 2.0)
    print(f"  {eps:>2} 单元/跨: 挠度 {r['deflection']:.6f} mm  弯矩 {r['moment']:.3f}")

print()
print("=" * 78)
print("标定 6：影响线基本性质")
print("=" * 78)
il = influence_line(BeamModel([L], EI, 32), L / 2.0, steps=60)
# 单位力作用在跨中时，跨中弯矩影响线值应为 L/4
peak = max(il["moment"])
print(f"  单位力作用于跨中，跨中弯矩影响线峰值 = {peak:.4f}")
print(f"  理论值 L/4 = {L/4:.4f}")
err5 = abs(peak - L / 4) / (L / 4) * 100
print(f"  相对误差 = {err5:.3f}%  [{'PASS' if err5 < 1.0 else 'FAIL'}]")
# 两端应为零
print(f"  端部影响线值: 左={il['moment'][0]:.6f} 右={il['moment'][-1]:.6f}  [应为 0]")

print()
print("=" * 78)
print("标定 7：车道荷载 vs 经验系数（30m 简支梁）")
print("=" * 78)
qk, Pk = 10.5, 300.0   # 公路-I 级，跨径 30m
lane = lane_load_effects(model, L / 2.0, qk, Pk)
M_il = lane["maxMoment"]
M_empirical = qk * L ** 2 / 8.0 + Pk * L / 4.0
print(f"  影响线法最大值   = {M_il:.1f} kN·m")
print(f"  简化式 qL²/8+PL/4 = {M_empirical:.1f} kN·m")
print(f"  比值             = {M_il/M_empirical:.3f}")
print(f"  均布区段正面积   = {lane['udlAreaPositive']:.3f}")
print(f"  弯矩影响线峰值   = {lane['momentPeak']:.3f} (= L/4 = {L/4:.3f})")
