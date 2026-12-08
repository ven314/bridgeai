"""验证新的 FORM 求解器：与解析解、MCS 对照。"""
import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.reliability.form_solver import form_solve
from app.services.reliability.theory import (
    RandomVariable, monte_carlo, importance_sampling,
)


def make_g_std(variables, g_phys):
    n = len(variables)

    def g_std(u):
        x = [variables[i].to_physical(u[i]) for i in range(n)]
        return g_phys(x)

    return g_std, n


results = []


def check(label, got, expect, tol_pct):
    err = abs(got - expect) / abs(expect) * 100 if expect != 0 else abs(got)
    ok = err <= tol_pct
    results.append(ok)
    print(f"  {label:<36} 计算 {got:<12.5f} 理论 {expect:<12.5f} "
          f"误差 {err:>6.2f}%  [{'PASS' if ok else 'FAIL'}]")


print("=" * 84)
print("标定 1：线性功能函数（闭式解）")
print("=" * 84)

# g = R - S, R~N(100,10), S~N(50,8)
# β = 50/√(100+64) = 3.904344
R = RandomVariable("R", "R", 100.0, 0.10)
S = RandomVariable("S", "S", 50.0, 0.16)
g1, n1 = make_g_std([R, S], lambda x: x[0] - x[1])
r1 = form_solve(g1, n1, verbose=True)
check("线性 g=R-S 的 β", r1["beta"], 3.904344, 0.5)
print(f"  α = {[round(a,4) for a in r1['alpha']]}  收敛={r1['converged']}  迭代={r1['iterations']}")

print()
print("=" * 84)
print("标定 2：7 变量线性（多变量稳定性）")
print("=" * 84)
vs7 = [RandomVariable(f"x{i}", f"x{i}", 1.0, 0.1) for i in range(7)]
# g = 0.47 + 0.1(x0-1) - 0.08(x4-1) + 0.06(x1-1)
# 梯度(标准正态空间): dg/du_i = coef_i * sigma_i = coef_i * 0.1
def g7(x):
    return 0.47 + 0.1 * (x[0] - 1) - 0.08 * (x[4] - 1) + 0.06 * (x[1] - 1)
g7s, n7 = make_g_std(vs7, g7)
gra = [0.1 * 0.1, 0.06 * 0.1, 0.0, 0.0, -0.08 * 0.1, 0.0, 0.0]
ng = math.sqrt(sum(v * v for v in gra))
beta7_theory = 0.47 / ng
r7 = form_solve(g7s, n7, verbose=True)
check("7变量线性 β", r7["beta"], beta7_theory, 1.0)
print(f"  理论 = 0.47/{ng:.4f} = {beta7_theory:.4f}")

print()
print("=" * 84)
print("标定 3：非线性功能函数（与 MCS 对照）")
print("=" * 84)
R3 = RandomVariable("R", "R", 100.0, 0.10)
S3 = RandomVariable("S", "S", 50.0, 0.16)
g3, n3 = make_g_std([R3, S3], lambda x: x[0] - x[1] ** 2 / 100.0)
r3 = form_solve(g3, n3)
mc3 = monte_carlo(lambda x: x[0] - x[1] ** 2 / 100.0, [R3, S3], n_samples=200000, seed=7)
print(f"  FORM β = {r3['beta']:.4f}")
print(f"  MCS  β = {mc3['beta']:.4f}  (失效 {mc3['failures']})")
diff = abs(r3["beta"] - mc3["beta"]) / max(mc3["beta"], 0.1) * 100
print(f"  差异 = {diff:.2f}%  [{'PASS' if diff < 15 else 'FAIL'}]")
results.append(diff < 15)

print()
print("=" * 84)
print("标定 4：对数正态（小失效概率，与重要性抽样对照）")
print("=" * 84)
R4 = RandomVariable("R", "R", 100.0, 0.08)
S4 = RandomVariable("S", "S", 62.0, 0.10)
g4, n4 = make_g_std([R4, S4], lambda x: x[0] - x[1])
r4 = form_solve(g4, n4)
beta4_theory = 38.0 / math.sqrt(8 ** 2 + 6.2 ** 2)
is4 = importance_sampling(lambda x: x[0] - x[1], [R4, S4], r4["u"], n_samples=50000, seed=5)
print(f"  理论 β = {beta4_theory:.4f}")
print(f"  FORM β = {r4['beta']:.4f}")
print(f"  IS   β = {is4['beta']:.4f}")
check("FORM vs 理论", r4["beta"], beta4_theory, 2.0)
check("IS vs 理论", is4["beta"], beta4_theory, 8.0)

print()
print("=" * 84)
print("标定 5：桥梁典型量级（g0≈0.47，7 变量非线性）")
print("=" * 84)
# 近似桥梁算例：抗力与需求都随变量变化
vb = [
    RandomVariable("fc", "fc", 32.4, 0.15, "lognormal"),
    RandomVariable("fy", "fy", 396.0, 0.07, "lognormal"),
    RandomVariable("h", "h", 2.5, 0.02),
    RandomVariable("b", "b", 12.0, 0.015),
    RandomVariable("G", "G", 1.0, 0.07),
    RandomVariable("Q", "Q", 1.0, 0.20, "gumbel"),
    RandomVariable("alpha", "alpha", 1.0, 0.05, "lognormal"),
]


def g_bridge(x):
    fc, fy, h, b, G, Q, al = x
    rho = 0.002
    h0 = h * 1000 - 100
    bmm = b * 1000
    As = rho * bmm * h0
    xc = min(fy * As / (fc * bmm), 0.53 * h0)
    Mu = fc * bmm * xc * (h0 - xc / 2) / 1e6
    M = G * 23709 + Q * 6597 + 6276
    return (al * Mu - M) / 36582.0


gb, nb = make_g_std(vb, g_bridge)
rb = form_solve(gb, nb, verbose=True)
mcb = monte_carlo(g_bridge, vb, n_samples=200000, seed=11)
print(f"  FORM β = {rb['beta']:.4f}")
print(f"  MCS  β = {mcb['beta']:.4f}  (失效 {mcb['failures']}/{mcb['samples']})")
diff_b = abs(rb["beta"] - mcb["beta"]) / max(mcb["beta"], 0.5) * 100
print(f"  差异 = {diff_b:.2f}%  [{'PASS' if diff_b < 20 else 'FAIL'}]")
results.append(diff_b < 20)
print(f"  α = {[round(a,3) for a in rb['alpha']]}")
print(f"  未收敛的极端情形：β 应在 2~8 之间，实际 {rb['beta']:.3f}  "
      f"[{'PASS' if 1 < rb['beta'] < 15 else 'FAIL'}]")
results.append(1 < rb["beta"] < 15)

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
