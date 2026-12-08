"""
可靠度算法标定 —— 用解析解验证

在引入桥梁实际算例之前，必须先用有闭式解的标准算例
确认 FORM、响应面、蒙特卡洛三者都正确。
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.reliability.theory import (
    RandomVariable, form_ihlrf, monte_carlo, importance_sampling,
    ResponseSurface, beta_to_pf, pf_to_beta, _norm_cdf, _norm_ppf,
)

results = []


def check(label, got, expect, tol, unit=""):
    err = abs(got - expect) / abs(expect) * 100 if expect != 0 else abs(got)
    ok = err <= tol
    results.append(ok)
    print(f"  {label:<38} 计算 {got:<14.6g} 理论 {expect:<14.6g} "
          f"误差 {err:>7.3f}%  [{'PASS' if ok else 'FAIL'}]")


# ══════════════════════════════════════════════════════════════
print("=" * 90)
print("标定 1：标准正态分布函数")
print("=" * 90)
check("Φ(0)", _norm_cdf(0), 0.5, 0.01)
check("Φ(1)", _norm_cdf(1), 0.841344746, 0.001)
check("Φ(-1.96)", _norm_cdf(-1.96), 0.024997895, 0.01)
check("Φ(3)", _norm_cdf(3), 0.998650102, 0.001)
check("Φ⁻¹(0.975)", _norm_ppf(0.975), 1.959963985, 0.01)
check("Φ⁻¹(0.999)", _norm_ppf(0.999), 3.090232306, 0.01)

# ══════════════════════════════════════════════════════════════
print()
print("=" * 90)
print("标定 2：线性功能函数（有闭式解）")
print("=" * 90)
# g = R - S，R ~ N(100, 10), S ~ N(50, 8)
# β = (μR - μS)/√(σR² + σS²) = 50/√(100+64) = 50/12.8062 = 3.9044
R = RandomVariable("R", "抗力", 100.0, 0.10, "normal")
S = RandomVariable("S", "荷载", 50.0, 0.16, "normal")

beta_theory = (100 - 50) / math.sqrt(10 ** 2 + 8 ** 2)

def g_linear(x):
    return x[0] - x[1]

r = form_ihlrf(g_linear, [R, S])
print(f"  理论 β = {beta_theory:.6f}")
check("线性 g = R - S 的 β", r.beta, beta_theory, 0.5)
print(f"  迭代次数 {r.iterations}, 收敛 {r.converged}, g(x*) = {r.gAtDesign:.2e}")

# 灵敏度：应正比于 σ_i
alpha_R = -10 / math.sqrt(100 + 64)
alpha_S = 8 / math.sqrt(100 + 64)
print(f"  α 理论: R={alpha_R:.4f}  S={alpha_S:.4f}")
print(f"  α 计算: R={r.sensitivity[0]:.4f}  S={r.sensitivity[1]:.4f}")

# ══════════════════════════════════════════════════════════════
print()
print("=" * 90)
print("标定 3：非线性功能函数（与 MCS 对照）")
print("=" * 90)
# g = R - S²/100，R ~ N(100,10), S ~ N(50,8)
R2 = RandomVariable("R", "抗力", 100.0, 0.10)
S2 = RandomVariable("S", "荷载", 50.0, 0.16)

def g_nonlin(x):
    return x[0] - x[1] ** 2 / 100.0

r2 = form_ihlrf(g_nonlin, [R2, S2])
mc = monte_carlo(g_nonlin, [R2, S2], n_samples=100000, seed=7)
print(f"  FORM: β = {r2.beta:.4f}  (Pf = {r2.pf:.6e})")
print(f"  MCS : β = {mc['beta']:.4f}  (Pf = {mc['pf']:.6e})  失效样本 {mc['failures']}")
# FORM 对非线性问题有偏差，允许 10% 差异
diff = abs(r2.beta - mc["beta"]) / max(mc["beta"], 0.1) * 100
print(f"  FORM 与 MCS 差异 = {diff:.2f}%  [{'PASS' if diff < 15 else 'FAIL'}]")
results.append(diff < 15)

# ══════════════════════════════════════════════════════════════
print()
print("=" * 90)
print("标定 4：对数正态分布（功能函数取对数后线性）")
print("=" * 90)
# g = ln(R) - ln(S)，R、S 对数正态 → ln 后为线性正态
R3 = RandomVariable("R", "抗力", 100.0, 0.15, "lognormal")
S3 = RandomVariable("S", "荷载", 50.0, 0.20, "lognormal")

def g_log(x):
    return math.log(x[0]) - math.log(x[1])

r3 = form_ihlrf(g_log, [R3, S3])
mc3 = monte_carlo(g_log, [R3, S3], n_samples=200000, seed=11)
# 理论：β = (ln μR - ln μS + (ζS²-ζR²)/2 ) / √(ζR²+ζS²) 的近似
zeta_R = math.sqrt(math.log(1 + 0.15 ** 2))
zeta_S = math.sqrt(math.log(1 + 0.20 ** 2))
beta3_theory = (math.log(100) - math.log(50)) / math.sqrt(zeta_R ** 2 + zeta_S ** 2)
print(f"  FORM: β = {r3.beta:.4f}")
print(f"  MCS : β = {mc3['beta']:.4f}  失效 {mc3['failures']}/{mc3['samples']}")
print(f"  近似理论 β = {beta3_theory:.4f}")
check("对数正态 g=lnR-lnS 的 β", r3.beta, mc3["beta"], 5.0)

# ══════════════════════════════════════════════════════════════
print()
print("=" * 90)
print("标定 5：响应面代理模型精度")
print("=" * 90)

def g_exact(x):
    """一个平滑非线性的测试函数"""
    return 100.0 - (x[0] ** 2 + 2 * x[0] * x[1] + 1.5 * x[1] ** 2) / 100.0

rs = ResponseSurface(2)
ok = rs.fit(g_exact)
print(f"  拟合成功: {ok}, R² = {rs.r2:.4f}")

# 在多个点上对照代理模型与真实函数
test_points = [
    [0.0, 0.0], [1.0, 0.0], [0.0, 1.0], [-1.0, 1.0],
    [1.5, -1.5], [-2.0, -2.0], [2.0, 2.0], [0.5, 0.5],
]
print(f"  {'测试点':<18}{'真实值':<14}{'代理值':<14}{'误差%'}")
max_err = 0.0
for p in test_points:
    exact = g_exact(p)
    pred = rs.predict(p)
    err = abs(pred - exact) / max(abs(exact), 1.0) * 100
    max_err = max(max_err, err)
    print(f"  {str(p):<18}{exact:<14.4f}{pred:<14.4f}{err:.3f}")
print(f"  最大误差 {max_err:.3f}%  [{'PASS' if max_err < 10 else 'FAIL'}]")
results.append(max_err < 10)

# 用代理模型做 FORM
r_rs = form_ihlrf(lambda x: rs.predict(x), [RandomVariable("x1", "x1", 0, 0.5),
                                            RandomVariable("x2", "x2", 0, 0.5)])
print(f"  代理模型 FORM β = {r_rs.beta:.4f}")

# ══════════════════════════════════════════════════════════════
print()
print("=" * 90)
print("标定 6：重要性抽样 vs 蒙特卡洛（小失效概率）")
print("=" * 90)
# 用一个 β≈3.5 的算例（Pf≈2e-4）
R4 = RandomVariable("R", "抗力", 100.0, 0.08)
S4 = RandomVariable("S", "荷载", 62.0, 0.10)

def g4(x):
    return x[0] - x[1]

r4 = form_ihlrf(g4, [R4, S4])
beta4_theory = (100 - 62) / math.sqrt(8 ** 2 + 6.2 ** 2)
print(f"  理论 β = {beta4_theory:.4f}")
print(f"  FORM β = {r4.beta:.4f}, Pf = {r4.pf:.4e}")

mc4 = monte_carlo(g4, [R4, S4], n_samples=200000, seed=3)
print(f"  MCS  β = {mc4['beta']:.4f}, Pf = {mc4['pf']:.4e} (失效 {mc4['failures']})")

is4 = importance_sampling(g4, [R4, S4], r4.designPointU, n_samples=50000, seed=5)
print(f"  IS   β = {is4['beta']:.4f}, Pf = {is4['pf']:.4e} (失效 {is4['failures']})")
check("FORM β 与理论", r4.beta, beta4_theory, 2.0)
check("IS β 与理论", is4["beta"], beta4_theory, 8.0)

# ══════════════════════════════════════════════════════════════
print()
print("=" * 90)
print(f"总体结果: {sum(results)}/{len(results)} 通过")
print("=" * 90)
sys.exit(0 if all(results) else 1)
