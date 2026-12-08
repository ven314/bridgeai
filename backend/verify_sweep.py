"""谱匹配参数扫描：找出稳定收敛的配置"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.data.standards.ground_motions import (
    PRESET_MAP, generate_wave, compute_spectrum, spectral_match,
)


def target(p):
    if p <= 0.1:
        return 0.45 * (0.45 + 5.5 * p)
    if p <= 0.5:
        return 0.45
    return 0.45 * (0.5 / p) ** 0.9


# 更稀疏的控制周期（对数间隔，覆盖工程关注范围）
periods = [0.10, 0.15, 0.22, 0.32, 0.47, 0.68, 1.00, 1.47, 2.15, 3.16, 4.64]

preset = PRESET_MAP["artificial_1"]
ag0, dt = generate_wave(preset, target, seed=42, pga_override=0.20)

base = compute_spectrum(ag0, dt, periods)
base_dev = max(abs(s["sa"] / target(s["period"]) - 1) for s in base if target(s["period"]) > 1e-6)

print(f"匹配前最大偏差: {base_dev*100:.1f}%")
print(f"控制周期数: {len(periods)}")
print()
print(f"{'松弛':<8}{'上限':<8}{'轮数':<8}{'最终偏差':<12}{'收敛':<8}{'轨迹'}")
print("-" * 88)

best = None
for relax in (0.30, 0.45, 0.60):
    for mg in (1.4, 1.8, 2.5):
        for its in (15,):
            m, rep = spectral_match(
                ag0, dt, target, periods,
                iterations=its, tolerance=0.15, max_gain=mg, relaxation=relax,
            )
            dev = rep["maxDeviation"]
            hist = " ".join(f"{h['maxDeviation']*100:.0f}" for h in rep.get("history", [])[:8])
            mark = "YES" if rep["converged"] else "no"
            print(f"{relax:<8.2f}{mg:<8.1f}{its:<8}{dev*100:<12.1f}{mark:<8}{hist}")
            if best is None or dev < best[0]:
                best = (dev, relax, mg, its)

print()
print(f"最佳配置: 松弛={best[1]}, 上限={best[2]}, 轮数={best[3]} -> 偏差 {best[0]*100:.1f}%")
