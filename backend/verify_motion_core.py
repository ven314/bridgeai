"""验证时程分析核心算法（Newmark-β 积分、反应谱、人工波生成）"""
import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.data.standards.ground_motions import (
    MOTION_PRESETS, PRESET_MAP, generate_wave, compute_spectrum,
    newmark_sdof, spectral_match, envelope,
)


# ══════════════════════════════════════════════════════════════
# 测试 1：SDOF 解析解对照
# ══════════════════════════════════════════════════════════════

print("=" * 74)
print("测试 1：SDOF 自由振动衰减 —— 与解析解对照")
print("=" * 74)

# 初始位移 u0=0.1，无地震输入（ag 全 0），阻尼比 5%
T_test = 1.0
zeta = 0.05
omega = 2 * math.pi / T_test
omega_d = omega * math.sqrt(1 - zeta ** 2)
n_steps = 500
dt = 0.02
ag_zero = [0.0] * n_steps

# 用 newmark 积分（初位移需特殊处理，这里改测脉冲响应峰值衰减）
# 更直接的方式：用正弦地面加速度激励，检查共振放大系数
# 共振时（T 与激励周期相同），放大系数应约为 1/(2ζ) = 10
T_exc = 1.0
amp_g = 0.05 * 9.81  # 0.05g
duration = 40.0
n = int(duration / dt)
ag_sine = [amp_g * math.sin(2 * math.pi * t * dt / T_exc) for t in range(n)]

r = newmark_sdof(T_exc, zeta, ag_sine, dt)
# 共振稳态位移幅值 ≈ a0/(ω²) * 1/(2ζ)
u_theory = (amp_g) / (omega ** 2) / (2 * zeta)
print(f"  激励: 正弦 0.05g, 周期 {T_exc}s")
print(f"  结构: T={T_exc}s, ζ={zeta}")
print(f"  理论共振位移 = {u_theory*1000:.1f} mm")
print(f"  数值积分位移 = {r['u']*1000:.1f} mm")
err = abs(r["u"] - u_theory) / u_theory * 100
print(f"  相对误差 = {err:.1f}%  [{'PASS' if err < 25 else 'FAIL'}]")


# ══════════════════════════════════════════════════════════════
# 测试 2：反应谱平台值检查
# ══════════════════════════════════════════════════════════════

print()
print("=" * 74)
print("测试 2：人工波反应谱形状")
print("=" * 74)


def target(p):
    """简化目标谱：0.1~0.5s 平台 0.45，之后按 T^-0.9 衰减"""
    if p <= 0.1:
        return 0.45 * (0.45 + 5.5 * p)
    if p <= 0.5:
        return 0.45
    return 0.45 * (0.5 / p) ** 0.9


periods = [0.05, 0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0]

for preset_key in ("artificial_1", "el_centro_type"):
    preset = PRESET_MAP[preset_key]
    ag, dt_w = generate_wave(preset, target, seed=42, pga_override=0.20)
    pga = max(abs(v) for v in ag) / 9.81
    print(f"\n  [{preset.name}] 采样点 {len(ag)}, dt={dt_w}s, PGA={pga:.3f}g")

    spec = compute_spectrum(ag, dt_w, periods, 0.05)
    print(f"  {'周期(s)':<10}{'目标Sa':<12}{'实际Sa':<12}{'比值'}")
    ratios = []
    for s in spec:
        tgt = target(s["period"])
        ratio = s["sa"] / tgt if tgt > 1e-6 else 0
        ratios.append(ratio)
        print(f"  {s['period']:<10.2f}{tgt:<12.4f}{s['sa']:<12.4f}{ratio:.2f}")
    avg = sum(ratios) / len(ratios)
    print(f"  平均比值 {avg:.2f}（未经谱匹配，允许偏差较大）")


# ══════════════════════════════════════════════════════════════
# 测试 3：谱匹配效果
# ══════════════════════════════════════════════════════════════

print()
print("=" * 74)
print("测试 3：谱匹配迭代效果")
print("=" * 74)

preset = PRESET_MAP["artificial_1"]
ag, dt_w = generate_wave(preset, target, seed=42, pga_override=0.20)

before = compute_spectrum(ag, dt_w, periods, 0.05)
dev_before = max(
    abs(s["sa"] / target(s["period"]) - 1) for s in before if target(s["period"]) > 1e-6
)

matched, report = spectral_match(ag, dt_w, target, periods, iterations=4, tolerance=0.10)

after = compute_spectrum(matched, dt_w, periods, 0.05)
dev_after = max(
    abs(s["sa"] / target(s["period"]) - 1) for s in after if target(s["period"]) > 1e-6
)

print(f"  匹配前最大偏差: {dev_before*100:.1f}%")
print(f"  匹配后最大偏差: {dev_after*100:.1f}%")
print(f"  迭代次数: {report['iterations']}")
for h in report.get("history", []):
    print(f"    第 {h['iteration']} 轮: 偏差 {h['maxDeviation']*100:.1f}%")
print(f"  改善: {(dev_before-dev_after)/dev_before*100:.0f}%")

print()
print("=" * 74)
print("测试 4：预设库清单")
print("=" * 74)
for p in MOTION_PRESETS:
    print(f"  {p.name:<14} PGA={p.pga_g:.2f}g  持时={p.duration:>5.1f}s  "
          f"主频T={p.dominant_period:.2f}s  {'近断层' if p.near_fault else ''}")
