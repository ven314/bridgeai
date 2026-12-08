"""验证快速梁模型：正确性（与原算法一致）+ 性能（加速比）。"""
import sys
import io
import time

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.influence_line import (
    BeamModel, influence_line, lane_load_effects, dead_load_effects,
)
from app.services.analysis.fast_beam import FastBeamModel, lane_load_fast

E = 3.45e7
b_g, h_g = 0.5, 2.5
I = b_g * h_g ** 3 / 12.0
EI = E * I

print("=" * 78)
print("正确性：快速版 vs 原版（解析解已标定过原版）")
print("=" * 78)

CASES = [
    ("简支 30m", [30.0]),
    ("两跨 2×20m", [20.0, 20.0]),
    ("三跨 3×30m", [30.0, 30.0, 30.0]),
]

for label, spans in CASES:
    old = BeamModel(spans, EI, elements_per_span=32)
    new = FastBeamModel(spans, EI, elements_per_span=32)

    # 恒载对照
    total = sum(spans)
    mid = sum(spans[:-1]) + spans[-1] / 2.0 if len(spans) > 1 else spans[0] / 2.0
    mid = sum(spans[:len(spans) // 2]) + spans[len(spans) // 2] / 2.0

    q = 50.0
    F_old = old.distribution(q)
    u_old = old.solve(F_old)
    M_old, V_old = old.internal_forces(u_old, mid, q=q)

    F_new = new.udl_vector(q)
    u_new = new.solve(F_new)
    M_new, V_new = new.section_forces(u_new, mid, q=q)

    print(f"\n  [{label}] 恒载 M(跨中): 原 {M_old:.2f} / 快 {M_new:.2f}  "
          f"差 {abs(M_old-M_new)/max(abs(M_old),1)*100:.3f}%")
    print(f"           恒载 V:      原 {V_old:.2f} / 快 {V_new:.2f}  "
          f"差 {abs(V_old-V_new)/max(abs(V_old),1)*100:.3f}%")

print()
print("=" * 78)
print("影响线一致性")
print("=" * 78)
spans = [30.0]
old = BeamModel(spans, EI, elements_per_span=32)
new = FastBeamModel(spans, EI, elements_per_span=32)

old_il = influence_line(old, 15.0, steps=80)
old_peak = max(abs(v) for v in old_il["moment"])

new_inf = new.moment_influence_line(15.0)
new_peak = max(abs(v) for v in new_inf)

print(f"  原版影响线峰值   = {old_peak:.4f}")
print(f"  快速版影响线峰值 = {new_peak:.4f}")
print(f"  理论值 L/4       = {30.0/4:.4f}")
print(f"  原版误差 {abs(old_peak-7.5)/7.5*100:.3f}%  快速版误差 {abs(new_peak-7.5)/7.5*100:.3f}%")

print()
print("=" * 78)
print("性能对比")
print("=" * 78)

qk, Pk = 10.5, 300.0
spans = [30.0, 30.0, 30.0]
old = BeamModel(spans, EI, elements_per_span=32)
new = FastBeamModel(spans, EI, elements_per_span=32)

t0 = time.perf_counter()
r_old = lane_load_effects(old, 45.0, qk, Pk)
t_old = time.perf_counter() - t0

t0 = time.perf_counter()
r_new = lane_load_fast(new, 45.0, qk, Pk, "moment")
t_new = time.perf_counter() - t0

print(f"  原版车道荷载弯矩 = {r_old['maxMoment']:.2f}  ({t_old*1000:.1f} ms)")
print(f"  快速版           = {r_new['max']:.2f}  ({t_new*1000:.1f} ms)")
print(f"  加速比           = {t_old/t_new:.1f}×")

# 求解器性能
t0 = time.perf_counter()
for _ in range(100):
    new.solve(new.udl_vector(50.0))
t_solve = (time.perf_counter() - t0) / 100
print(f"\n  单次 solve（快速版） = {t_solve*1000:.2f} ms")
print(f"  → 1000 次求解预计 {t_solve*1000:.1f} s")
