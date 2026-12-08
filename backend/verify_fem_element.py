"""验证三维梁单元刚度矩阵。

验证原则
────────
刚度矩阵必须满足：
    ① 对称性 K[i][j] = K[j][i]
    ② 刚体位移不产生力（K·u_rigid = 0）
    ③ 与 2D 梁单元的弯曲项一致
    ④ 单位一致性
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.fem3d import (
    beam_stiffness_3d, beam_consistent_load_3d,
    transformation_matrix, mat_mul, transpose, mat_vec,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print("=" * 84)
print("三维梁单元刚度矩阵验证")
print("=" * 84)

E = 3.45e7      # kPa (C50)
A = 2.4         # m²
G = E / (2 * 1.1667)
J = 3.0
Iy = 1.5
Iz = 2.5
L = 10.0

K = beam_stiffness_3d(E, A, G, J, Iy, Iz, L)

# ── ① 对称性 ──
print()
print("① 对称性")
max_asym = 0.0
for i in range(12):
    for j in range(12):
        max_asym = max(max_asym, abs(K[i][j] - K[j][i]))

print(f"  最大不对称度: {max_asym:.3e}")
check("矩阵对称", max_asym < 1e-6, f"{max_asym:.2e}")

# ── ② 刚体位移 ──
print()
print("② 刚体位移（应不产生力）")

# 刚体平移：两端位移相同
u_trans_x = [1.0, 0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 0]
f = mat_vec(K, u_trans_x)
print(f"  沿 x 平移 1m: 端力 {[round(x, 6) for x in f if abs(x) > 1e-6] or '全零'}")
check("x 向刚体平移无内力", max(abs(x) for x in f) < 1e-6)

u_trans_z = [0, 0, 1.0, 0, 0, 0, 0, 0, 1.0, 0, 0, 0]
f = mat_vec(K, u_trans_z)
check("z 向刚体平移无内力", max(abs(x) for x in f) < 1e-6,
      f"max={max(abs(x) for x in f):.2e}")

# 刚体绕 y 轴转动（小转动）：w = -θ·x, θy = θ
# 端 1 (x=0): w1 = 0, θy1 = θ
# 端 2 (x=L): w2 = -θ·L, θy2 = θ
theta = 1e-3
u_rigid_y = [0, 0, 0, 0, theta, 0, 0, 0, -theta * L, 0, theta, 0]
f = mat_vec(K, u_rigid_y)
max_f = max(abs(x) for x in f)
print(f"  绕 y 轴刚体转动: 最大端力 {max_f:.3e}")
check("绕 y 轴刚体转动无内力", max_f < 1e-3 * max(abs(K[0][0]), 1),
      f"{max_f:.2e}")

# ── ③ 与 2D 梁单元对照 ──
print()
print("③ 与二维梁单元弯曲项对照")

# 2D 梁单元（v-θz 平面）：k = EIz/L³ · [[12, 6L, -12, 6L], ...]
EIz = E * Iz
c = EIz / L**3
k2d_hand = [
    [12*c, 6*L*c, -12*c, 6*L*c],
    [6*L*c, 4*L*L*c, -6*L*c, 2*L*L*c],
    [-12*c, -6*L*c, 12*c, -6*L*c],
    [6*L*c, 2*L*L*c, -6*L*c, 4*L*L*c],
]

# 3D 中对应自由度：[v1, θz1, v2, θz2] = [1, 5, 7, 11]
idx = [1, 5, 7, 11]
print(f"  {'':<8}{'k11':<14}{'k12':<14}{'k13':<14}{'k14'}")
print("  " + "-" * 64)

max_err = 0.0
for a in range(4):
    row3d = [K[idx[a]][idx[t]] for t in range(4)]
    row2d = k2d_hand[a]
    err = max(abs(row3d[t] - row2d[t]) for t in range(4))
    max_err = max(max_err, err)
    print(f"  行{a+1:<6}{row3d[0]:<14.4e}{row3d[1]:<14.4e}"
          f"{row3d[2]:<14.4e}{row3d[3]:<14.4e}")

print(f"\n  最大偏差: {max_err:.3e}")
check("与二维梁单元一致", max_err < 1e-3,
      f"{max_err:.2e}")

# 相对误差
scale = max(abs(x) for row in k2d_hand for x in row)
rel_err = max_err / scale
print(f"  相对误差: {rel_err:.2e}")
check("相对误差可忽略", rel_err < 1e-9, f"{rel_err:.2e}")

# ── ④ 轴向与扭转 ──
print()
print("④ 轴向与扭转刚度")

ea_hand = E * A / L
print(f"  EA/L = {E:.3e}×{A}/{L} = {ea_hand:.4e}")
print(f"  K[0][0] = {K[0][0]:.4e}")
check("轴向刚度", abs(K[0][0] - ea_hand) / ea_hand < 1e-9)

gj_hand = G * J / L
print(f"  GJ/L = {G:.4e}×{J}/{L} = {gj_hand:.4e}")
print(f"  K[3][3] = {K[3][3]:.4e}")
check("扭转刚度", abs(K[3][3] - gj_hand) / gj_hand < 1e-9)

# ── ⑤ 等效节点荷载 ──
print()
print("⑤ 均布荷载等效节点力")

qz = 20.0   # kN/m 竖向
f = beam_consistent_load_3d(0, 0, qz, L)

# 总竖向力应 = -qz·L
total_z = f[2] + f[8]
print(f"  竖向合力 = {total_z:.4e}（应 = -{qz}×{L} = {-qz*L}）")
check("等效荷载合力", abs(total_z + qz * L) < 1e-9)

# 端弯矩之和应为 0（均布荷载的固端弯矩自平衡）
total_m = f[4] + f[10]
print(f"  端弯矩之和 = {total_m:.4e}（应≈0）")
check("端弯矩自平衡", abs(total_m) < 1e-9)

# 固端弯矩值
print(f"  左端弯矩 = {f[4]:.4f}（应 = qL²/12 = {qz*L*L/12:.4f}）")
check("固端弯矩值", abs(f[4] - qz * L * L / 12) < 1e-9)

# ── ⑥ 坐标变换 ──
print()
print("⑥ 坐标变换")

# 水平杆（沿 x）
T1 = transformation_matrix((0, 0, 0), (10, 0, 0), (0, 1, 0))
print(f"  水平杆（沿 x）：")
print(f"    局部 x 轴在整体坐标 = ({T1[0][0]:.3f}, {T1[0][1]:.3f}, {T1[0][2]:.3f})")
check("水平杆 x 轴", abs(T1[0][0] - 1.0) < 1e-9 and abs(T1[0][1]) < 1e-9)

# 竖直杆（沿 z）
T2 = transformation_matrix((0, 0, 0), (0, 0, 10), (0, 1, 0))
print(f"  竖直杆（沿 z）：local x = "
      f"({T2[0][0]:.3f}, {T2[0][1]:.3f}, {T2[0][2]:.3f})")
check("竖直杆 x 轴沿 z", abs(T2[0][2] - 1.0) < 1e-9)

# 正交性：R·Rᵀ = I
R1 = [[T1[i][j] for j in range(3)] for i in range(3)]
RtR = mat_mul(R1, transpose(R1))
orth_err = 0.0
for i in range(3):
    for j in range(3):
        target = 1.0 if i == j else 0.0
        orth_err = max(orth_err, abs(RtR[i][j] - target))

print(f"  旋转矩阵正交性误差: {orth_err:.2e}")
check("旋转矩阵正交", orth_err < 1e-12)

# 斜杆
T3 = transformation_matrix((0, 0, 0), (6, 0, 8), (0, 1, 0))
# 长度 10，方向 (0.6, 0, 0.8)
print(f"  斜杆 (6,0,8)：local x = "
      f"({T3[0][0]:.3f}, {T3[0][1]:.3f}, {T3[0][2]:.3f})")
check("斜杆 x 轴方向",
      abs(T3[0][0] - 0.6) < 1e-9 and abs(T3[0][2] - 0.8) < 1e-9)

# ── ⑦ 变换后刚度仍对称 ──
print()
print("⑦ 变换后单元刚度对称性")

Kt = mat_mul(transpose(T3), mat_mul(K, T3))
max_asym2 = 0.0
for i in range(12):
    for j in range(12):
        max_asym2 = max(max_asym2, abs(Kt[i][j] - Kt[j][i]))

print(f"  变换后最大不对称度: {max_asym2:.3e}")
check("变换后仍对称", max_asym2 < 1e-3 * max(abs(Kt[0][0]), 1),
      f"{max_asym2:.2e}")

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
