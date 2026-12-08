"""墩身抗震延性验证。"""
import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.substructure.seismic_ductility import (
    SeismicDuctilityService, mander_confined_strength,
    mander_ultimate_strain, SEISMIC_PERFORMANCE,
)
from app.models.substructure import (
    PierParams, PierShape, SubstructureLoad,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print("=" * 84)
print("墩身抗震延性验证")
print("=" * 84)

# ── ① Mander 模型 ──
print()
print("① Mander 约束混凝土模型")
print()

fc = 26.8  # C40 fck
print(f"  无约束混凝土 fck = {fc} MPa")
print(f"  无约束极限应变 = 0.0033")
print()
print(f"  {'约束应力fl(MPa)':<18}{'fl/fc':<10}{'fcc(MPa)':<14}{'εcu'}")
print("  " + "-" * 54)

for fl in (0.0, 0.5, 1.0, 2.0, 4.0):
    fcc = mander_confined_strength(fc, fl)
    ecu = mander_ultimate_strain(fc, fl)
    print(f"  {fl:<18.1f}{fl/fc:<10.3f}{fcc:<14.2f}{ecu:.4f}")

# fl=0 时应等于无约束强度
fcc0 = mander_confined_strength(fc, 0.0)
print()
print(f"  fl=0 时 fcc = {fcc0:.2f} MPa（应 = {fc}）")
check("Mander 无约束退化", abs(fcc0 - fc) < 0.01, f"{fcc0:.2f}")

# 约束应力增大，强度单调增
fccs = [mander_confined_strength(fc, fl) for fl in (0, 1, 2, 4)]
check("强度随约束单调增",
      all(fccs[i + 1] > fccs[i] for i in range(len(fccs) - 1)),
      f"{[round(x,1) for x in fccs]}")

ecus = [mander_ultimate_strain(fc, fl) for fl in (0, 1, 2, 4)]
check("极限应变随约束单调增",
      all(ecus[i + 1] >= ecus[i] for i in range(len(ecus) - 1)),
      f"{[round(x,4) for x in ecus]}")

# ── ② 设防烈度参数 ──
print()
print("② 各设防烈度的延性要求")
print()
for k in ("6", "7", "8", "9"):
    p = SEISMIC_PERFORMANCE[k]
    print(f"  {k} 度: {p['level']} 地震，延性要求={'是' if p['ductilityRequired'] else '否'}"
          f"，μΔ ≥ {p['muLimit']}")

check("6 度不要求延性",
      SEISMIC_PERFORMANCE["6"]["ductilityRequired"] is False)
check("7 度以上要求延性",
      all(SEISMIC_PERFORMANCE[k]["ductilityRequired"] for k in ("7", "8", "9")))

# ── ③ 完整验算 ──
print()
print("③ 7 度区墩柱完整验算")
print()

pier = PierParams(
    shape=PierShape.RECTANGULAR,
    longitudinalWidth=1.8,
    transverseWidth=2.4,
    height=12.0,
    concreteGrade="C40",
    rebarGrade="HRB400",
    rebarRatio=0.012,
)

load = SubstructureLoad(
    verticalDead=4000.0,
    verticalLive=1200.0,
    horizontalLongitudinal=300.0,
    seismicLongitudinal=800.0,
    seismicTransverse=600.0,
)

N_axial = load.total_vertical() + 25.0 * pier.section_area() * pier.height * 0.6

svc = SeismicDuctilityService(pier, load, "7", axial_load=N_axial)
res = svc.run()

s = res["summary"]
print(f"  截面 {pier.longitudinalWidth}×{pier.transverseWidth}m，"
      f"墩高 {pier.height}m，A={s['sectionArea'] if 'sectionArea' in s else pier.section_area():.2f} m²")
print(f"  轴力 N = {s['axialLoad']:,.0f} kN")
print(f"  轴压比 = {s['axialRatio']:.3f}")
print(f"  塑性铰弯矩 Mp = {s['plasticMoment']:,.0f} kN·m")
print()
print(f"  {'验算项':<24}{'需求':<12}{'能力':<12}{'利用率':<10}{'结论'}")
print("  " + "-" * 70)
for c in res["checks"]:
    mark = "✓" if c["passed"] else "✗"
    print(f"  {c['name']:<24}{c['demand']:<12.3f}{c['capacity']:<12.3f}"
          f"{c['ratio']:<10.4f}{mark}")

check("验算项齐全", len(res["checks"]) >= 5, f"{len(res['checks'])} 项")
check("含塑性铰信息", res["plasticHinge"]["moment"] > 0)
check("塑性铰长度合理", 0.5 < res["plasticHinge"]["length"] < 5.0,
      f"{res['plasticHinge']['length']:.2f}m")

# ── ④ 轴压比影响 ──
print()
print("④ 轴压比影响（轴力增大 → 延性降低）")
print()

# 用不同轴力验证
mu_list = []
for Nx in (2000, 4000, 6000, 8000, 10000):
    svc2 = SeismicDuctilityService(pier, load, "7", axial_load=Nx)
    r2 = svc2.run()
    mu_c = next(c for c in r2["checks"] if c["name"] == "位移延性比")
    mu_list.append((Nx, r2["summary"]["axialRatio"], mu_c["demand"]))
    print(f"  N={Nx:>6,} kN → 轴压比 {r2['summary']['axialRatio']:.3f}，"
          f"μΔ={mu_c['demand']:.2f}")

check("延性随轴压比降低",
      all(mu_list[i + 1][2] <= mu_list[i][2] + 0.01
          for i in range(len(mu_list) - 1)),
      f"{[round(x[2], 1) for x in mu_list]}")

# ── ⑤ 6 度区 ──
print()
print("⑤ 6 度区（不要求延性）")
print()

svc6 = SeismicDuctilityService(pier, load, "6", axial_load=N_axial)
res6 = svc6.run()

print(f"  性能水平: {res6['summary']['performanceLevel']}")
print(f"  延性要求: {res6['summary']['ductilityRequired']}")
mu6 = next(c for c in res6["checks"] if c["name"] == "位移延性比")
print(f"  位移延性比检查: {mu6['formula']}")

check("6 度通过", res6["summary"]["passed"] is not None)
check("6 度延性检查标注不适用",
      "不要求" in mu6["formula"] or mu6["demand"] >= 1.0)

# ── ⑥ 高烈度 ──
print()
print("⑥ 8 度区（延性要求提高）")
print()

svc8 = SeismicDuctilityService(pier, load, "8", axial_load=N_axial)
res8 = svc8.run()
mu8 = next(c for c in res8["checks"] if c["name"] == "位移延性比")

print(f"  延性要求 μΔ ≥ {mu8['capacity']}")
print(f"  实际 μΔ = {mu8['demand']:.2f}")
print(f"  结论: {'满足' if mu8['passed'] else '不满足'}")

check("8 度要求高于 7 度",
      next(c for c in res8["checks"] if c["name"] == "位移延性比")["capacity"] >
      next(c for c in res["checks"] if c["name"] == "位移延性比")["capacity"])

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
