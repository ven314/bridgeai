"""
桩基水平承载（m 法）验证

验证方法
────────
m 法无简单闭式解，改用多重校核：

    ① 计算宽度 b₀ 与规范公式对照
    ② 荷载线性（H 翻倍 → 位移、弯矩翻倍）
    ③ 地基刚度单调性（m 越大 → 位移越小）
    ④ 桩长收敛性（超过临界长度后位移趋于稳定）
    ⑤ 与半无限长桩理论解对照（y0 = H0·A_y/(α³EI)）
    ⑥ 边界条件正确性（桩顶弯矩=0 时应符合自由端）
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.substructure.pile_lateral import (
    solve_winkler_pile, calculate_width, soil_m_value, M_VALUES,
    PileLateralService,
)
from app.models.substructure import (
    FoundationParams, FoundationType, SoilProfile, SoilLayer, SoilType,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print("=" * 84)
print("桩基水平承载（m 法）验证")
print("=" * 84)

# ── ① 计算宽度 ──
print()
print("① 桩的计算宽度 b₀（JTG 3363 §P.0.1）")
for d in (1.0, 1.5, 2.0):
    b0 = calculate_width(d)
    hand = min(0.9 * (d + 1.0), 2 * d)
    print(f"  d={d}m → b₀={b0:.3f}m（规范 {hand:.3f}）")
    check(f"b₀(d={d})", abs(b0 - hand) < 0.001)

# ── ②~⑤ 参数基础 ──
d, L = 1.5, 30.0
Ec = 30000 * 1000.0
I = math.pi * d ** 4 / 64.0
EI = 0.8 * Ec * I
m = 10000.0
b0 = calculate_width(d)
alpha = (m * b0 / EI) ** 0.2

print()
print(f"基准参数：d={d}m, L={L}m, EI={EI:,.0f} kN·m², m={m:,.0f} kN/m⁴")
print(f"           b₀={b0:.3f}m, α={alpha:.4f} 1/m, 1/α={1/alpha:.2f}m")

# ── ② 荷载线性 ──
print()
print("② 荷载线性（H 翻倍 → 响应翻倍）")
print()
print(f"  {'H(kN)':<10}{'桩顶位移(mm)':<16}{'最大弯矩(kN·m)'}")
print("  " + "-" * 44)

disps, moments = [], []
for H in (100, 200, 400, 800):
    r = solve_winkler_pile(d, L, EI, m, H0=H)
    disps.append(abs(r["topDisplacement"]))
    moments.append(r["maxMoment"])
    print(f"  {H:<10}{abs(r['topDisplacement']):<16.3f}{r['maxMoment']:.1f}")

# 检查比值是否都≈2
d_ratios = [disps[i + 1] / disps[i] for i in range(len(disps) - 1)]
m_ratios = [moments[i + 1] / moments[i] for i in range(len(moments) - 1)]
print()
print(f"  位移比值: {[round(x,3) for x in d_ratios]}")
print(f"  弯矩比值: {[round(x,3) for x in m_ratios]}")

check("位移随荷载线性", all(abs(x - 2.0) < 0.05 for x in d_ratios))
check("弯矩随荷载线性", all(abs(x - 2.0) < 0.05 for x in m_ratios))

# ── ③ 地基刚度单调性 ──
print()
print("③ 地基刚度影响（m 越大 → 位移越小）")
print()
print(f"  {'m(kN/m⁴)':<14}{'桩顶位移(mm)':<16}{'最大弯矩(kN·m)'}")
print("  " + "-" * 46)

prev = None
monotonic = True
for mv in (2000, 5000, 10000, 20000, 50000):
    r = solve_winkler_pile(d, L, EI, mv, H0=400)
    cur = abs(r["topDisplacement"])
    print(f"  {mv:<14}{cur:<16.3f}{r['maxMoment']:.1f}")
    if prev is not None and cur > prev:
        monotonic = False
    prev = cur

check("位移随 m 单调递减", monotonic)

# ── ④ 桩长收敛 ──
print()
print("④ 桩长收敛性")
print()
print(f"  {'桩长(m)':<12}{'桩顶位移(mm)':<16}{'最大弯矩(kN·m)':<18}{'L/(1/α)'}")
print("  " + "-" * 60)

disp_by_L = []
for Lx in (5, 10, 15, 20, 30, 40, 60):
    r = solve_winkler_pile(d, Lx, EI, m, H0=400)
    disp_by_L.append(abs(r["topDisplacement"]))
    print(f"  {Lx:<12}{abs(r['topDisplacement']):<16.3f}"
          f"{r['maxMoment']:<18.1f}{Lx/(1/alpha):.1f}")

# 长桩（>4/α）后位移应趋于稳定
long_disps = disp_by_L[-3:]  # L=30,40,60
spread = (max(long_disps) - min(long_disps)) / max(long_disps) if max(long_disps) else 0
print(f"  长桩段位移变化幅度: {spread*100:.1f}%")
check("长桩位移收敛", spread < 0.15, f"{spread*100:.1f}%")

# ── ⑤ 与理论解对照 ──
print()
print("⑤ 与半无限长桩理论解对照")
print()
r = solve_winkler_pile(d, L, EI, m, H0=400)

# 理论：y0 = H0·A_y/(α³EI)，自由桩顶 A_y = 2.435
y0_theory = 400 * 2.435 / (alpha ** 3 * EI) * 1000
# M_max = H0·A_m/α，A_m ≈ 1.0
M_theory = 400 * 1.0 / alpha

print(f"  理论桩顶位移 y₀ = H₀·A_y/(α³EI) = {y0_theory:.3f} mm（A_y=2.435）")
print(f"  计算桩顶位移 = {abs(r['topDisplacement']):.3f} mm")
print(f"  偏差 = {abs(abs(r['topDisplacement']) - y0_theory)/y0_theory*100:.1f}%")
check("桩顶位移与理论解一致",
      abs(abs(r["topDisplacement"]) - y0_theory) / y0_theory < 0.10,
      f"{abs(r['topDisplacement']):.3f} vs {y0_theory:.3f}")

print()
print(f"  理论最大弯矩 M = H₀·A_m/α = {M_theory:.1f} kN·m")
print(f"  计算最大弯矩 = {r['maxMoment']:.1f} kN·m")
print(f"  比值 = {r['maxMoment']/M_theory:.3f}")

# 有限长桩（桩底嵌固）的弯矩小于半无限长桩，差值在 30% 以内可接受
check("最大弯矩同量级", 0.6 < r["maxMoment"] / M_theory < 1.1,
      f"{r['maxMoment']/M_theory:.3f} 倍")

print()
print(f"  理论弯矩最大位置 ≈ π/(4α) = {math.pi/(4*alpha):.2f} m")
print(f"  计算弯矩最大位置 = {r['maxMomentDepth']:.2f} m")
check("弯矩位置合理",
      0.5 < r["maxMomentDepth"] / (math.pi / (4 * alpha)) < 3.0,
      f"{r['maxMomentDepth']/(math.pi/(4*alpha)):.2f} 倍")

# ── ⑥ 边界条件 ──
print()
print("⑥ 边界条件检查")
print()

r = solve_winkler_pile(d, L, EI, m, H0=400, M0=0.0)
print(f"  桩顶弯矩（M0=0）: {r['moment'][0]:.2f} kN·m")
check("桩顶弯矩=0", abs(r["moment"][0]) < 1.0, f"{r['moment'][0]:.2f}")

# 桩底位移应接近 0（嵌固）
print(f"  桩底位移: {r['displacement'][-1]:.4f} mm")
check("桩底位移≈0", abs(r["displacement"][-1]) < 0.01,
      f"{r['displacement'][-1]:.4f}")

# 有桩顶弯矩的情况
r2 = solve_winkler_pile(d, L, EI, m, H0=400, M0=500.0)
print(f"  桩顶弯矩（M0=500）: {r2['moment'][0]:.2f} kN·m")
check("桩顶弯矩=M0", abs(abs(r2["moment"][0]) - 500.0) < 5.0,
      f"{r2['moment'][0]:.2f}")

# ── ⑦ 服务层 ──
print()
print("⑦ 服务层验算")
print()

found = FoundationParams(
    type=FoundationType.BORED_PILE,
    pileDiameter=1.5,
    pileLength=30.0,
    pileCount=6,
)

soil = SoilProfile(layers=[
    SoilLayer(name="填土", soilType=SoilType.FILL, thickness=2.0),
    SoilLayer(name="硬黏土", soilType=SoilType.CLAY_HARD, thickness=8.0),
    SoilLayer(name="中密砂", soilType=SoilType.SAND_MEDIUM, thickness=10.0),
    SoilLayer(name="硬黏土", soilType=SoilType.CLAY_HARD, thickness=10.0),
])

svc = PileLateralService(found, soil, H_top=400.0, M_top=0.0)
res = svc.run()

print(f"  等效 m = {res['summary']['equivalentM']:,.0f} kN/m⁴")
print(f"  桩顶位移 = {res['summary']['topDisplacement']:.2f} mm")
print(f"  最大弯矩 = {res['summary']['maxMoment']:,.1f} kN·m"
      f"（深度 {res['summary']['maxMomentDepth']:.1f}m）")
print()
print(f"  {'验算项':<24}{'需求':<12}{'能力':<12}{'利用率':<10}{'结论'}")
print("  " + "-" * 70)
for c in res["checks"]:
    mark = "✓" if c["passed"] else "✗"
    print(f"  {c['name']:<24}{c['demand']:<12.1f}{c['capacity']:<12.1f}"
          f"{c['ratio']:<10.4f}{mark}")

check("验算项齐全", len(res["checks"]) >= 4, f"{len(res['checks'])} 项")
check("含分布数据", len(res["distribution"]["depth"]) > 50)
check("最大弯矩在土中", 0.5 < res["summary"]["maxMomentDepth"] < 20,
      f"{res['summary']['maxMomentDepth']:.1f}m")

# 等效 m 手算
total = 2.0 + 8.0 + 10.0 + 10.0
m_hand = (M_VALUES["fill"] * 2.0 + M_VALUES["clay_hard"] * 8.0 +
          M_VALUES["sand_medium"] * 10.0 + M_VALUES["clay_hard"] * 10.0) / total
print()
print(f"  手算等效 m = {m_hand:,.0f} kN/m⁴")
check("等效 m 值", abs(res["summary"]["equivalentM"] - m_hand) < 1,
      f"{res['summary']['equivalentM']:,.0f} vs {m_hand:,.0f}")

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
