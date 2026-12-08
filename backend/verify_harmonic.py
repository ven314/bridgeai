"""验证谐波幅值迭代法生成谱匹配人工波"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.data.standards.ground_motions import (
    PRESET_MAP, generate_matched_wave, compute_spectrum,
)


def target(p):
    if p <= 0.1:
        return 0.45 * (0.45 + 5.5 * p)
    if p <= 0.5:
        return 0.45
    return 0.45 * (0.5 / p) ** 0.9


# 控制周期：对数间隔覆盖 0.1~5s
control = [0.10, 0.15, 0.22, 0.32, 0.47, 0.68, 1.00, 1.47, 2.15, 3.16, 4.64]

print("谐波幅值迭代法 —— 多预设验证")
print("=" * 70)

for key in ("artificial_1", "artificial_2", "artificial_3", "el_centro_type", "taft_type", "near_fault_pulse"):
    preset = PRESET_MAP[key]
    sig, dt, rep = generate_matched_wave(
        preset, target, control, seed=42, pga_override=0.20,
        iterations=10, tolerance=0.20,
    )
    hist = " ".join(f"{h['maxDeviation']*100:.0f}" for h in rep.get("history", []))
    pga = max(abs(v) for v in sig) / 9.81
    print(f"\n[{preset.name}] PGA={pga:.3f}g  {rep['iterations']} 轮  偏差={rep['maxDeviation']*100:.1f}%  收敛={rep['converged']}")
    print(f"  轨迹: {hist}")

print()
print("=" * 70)
print("最终谱对照（人工波 A）")
print("=" * 70)
preset = PRESET_MAP["artificial_1"]
sig, dt, rep = generate_matched_wave(preset, target, control, seed=42, pga_override=0.20, iterations=10, tolerance=0.20)
spec = compute_spectrum(sig, dt, control)
print(f"{'周期':<8}{'目标Sa':<11}{'实际Sa':<11}{'比值':<9}{'判定'}")
ok = 0
for s in spec:
    t = target(s["period"])
    r = s["sa"] / t if t > 1e-6 else 0
    mark = "OK" if abs(r - 1) <= 0.20 else "偏差"
    if mark == "OK":
        ok += 1
    print(f"{s['period']:<8.2f}{t:<11.4f}{s['sa']:<11.4f}{r:<9.2f}{mark}")
print(f"\n合格 {ok}/{len(spec)} 个控制周期（容差 ±20%，符合规范「相差不宜大于20%」）")
