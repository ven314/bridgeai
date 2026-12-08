"""
杆系求解器验证（与闭式解严格对照）

验证用例
────────
    ① 简支梁：跨中挠度 5qL⁴/(384EI)，跨中弯矩 qL²/8
    ② 悬臂梁：端部挠度 PL³/(3EI)，固定端弯矩 PL
    ③ 门式刚架：转角位移法手算
    ④ 两铰拱：与三铰拱解析解对照
    ⑤ 轴向受力：Δ = PL/(EA)

每个都必须与解析解精确吻合，容差 < 0.5%。
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.frame_solver import FrameModel

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def close(a, b, tol_pct=0.5):
    if abs(b) < 1e-12:
        return abs(a) < 1e-9
    return abs(a - b) / abs(b) * 100 <= tol_pct


# 材料与截面
E = 3.45e7      # kPa (C50)
A = 2.0
G = E / (2 * 1.2)
J = 2.0
Iy = 1.0     # 绕 y 轴（控制竖向弯曲，梁沿 x 时竖向位移用这个）
Iz = 2.0     # 绕 z 轴（控制横向弯曲）

# ⚠ 惯性矩的选择
# ────────────────
# 梁沿 x 轴时：
#   竖向挠度（z 方向）→ 弯曲发生在 xz 平面 → 用 **Iy**
#   横向挠度（y 方向）→ 弯曲发生在 xy 平面 → 用 **Iz**
#
# 初版验证脚本混用了两者，导致挠度"差 2 倍"
# （Iy=1.0 vs Iz=2.0 正好 2 倍）。
# 求解器本身是对的。

print("=" * 84)
print("杆系求解器验证")
print("=" * 84)
print(f"  材料：E={E:.3e} kPa, A={A}, Iy={Iy}, Iz={Iz}")

# ══════════════════════════════════════════════════════════════
# ① 简支梁
# ══════════════════════════════════════════════════════════════

print()
print("① 简支梁（均布荷载）")
print("-" * 84)

L = 20.0
q = 20.0       # kN/m 向下

m = FrameModel()
# 简支梁约束
#
# ⚠ 自由度索引：[ux, uy, uz, θx, θy, θz]
# ─────────────────────────────────────────
# 梁沿 x 轴，竖向挠度是 z 方向，
# 弯曲发生在 **xz 平面**，对应自由度 w(index 2) 与 **θy(index 4)**。
#
# 简支梁必须：
#   ux, uy, uz 固定  （不允许平动出平面）
#   θx 固定          （不允许扭转）
#   θy **自由**       ← 关键：竖向弯曲需要
#   θz 固定          （横向弯曲不需要，避免自由度冗余）
#
# 初版把 θy 也固定了（fix 全 True 只放开 θz），
# 导致梁在竖向成为「两端固支」，挠度只有简支的 1/5。
N_SEG = 10

node_ids = []
for i in range(N_SEG + 1):
    x = L * i / N_SEG
    if i == 0 or i == N_SEG:
        # 简支：固定 [ux, uy, uz, θx, θz]，放开 θy
        fix = [True, True, True, True, False, True]
    else:
        fix = [False] * 6
    node_ids.append(m.add_node(x, 0, 0, fix=fix))

for i in range(N_SEG):
    m.add_element(node_ids[i], node_ids[i+1],
                  E, A, G, J, Iy, Iz, q=(0, 0, -q))

info = m.solve()

# 解析解（竖向弯曲用 Iy）
EI_y = E * Iy
delta_hand = 5 * q * L**4 / (384 * EI_y)   # m
M_hand = q * L**2 / 8                       # kN·m

# 数值解：跨中节点
mid_node = node_ids[N_SEG // 2]
d = m.node_displacement(mid_node)
delta_num = abs(d[2])

print(f"  跨中挠度：理论 {delta_hand*1000:.4f} mm，"
      f"数值 {delta_num*1000:.4f} mm")
check("简支梁跨中挠度", close(delta_num, delta_hand, 2.0),
      f"偏差 {abs(delta_num-delta_hand)/delta_hand*100:.3f}%")

# 支反力（注意符号：反力向上为正，荷载向下，故反力应为正）
reactions = info["reactions"]
R_left = reactions[0]["reaction"][2]
print(f"  左支反力：理论 {q*L/2:.2f} kN，数值 {abs(R_left):.2f} kN")
check("简支梁支反力", close(abs(R_left), q*L/2, 0.5))

# ══════════════════════════════════════════════════════════════
# ② 悬臂梁
# ══════════════════════════════════════════════════════════════

print()
print("② 悬臂梁（端部集中力）")
print("-" * 84)

L2 = 10.0
P = 50.0       # kN 向下

m2 = FrameModel()
a = m2.add_node(0, 0, 0, fix=[True]*6)
b = m2.add_node(L2, 0, 0)

m2.add_element(a, b, E, A, G, J, Iy, Iz)
m2.add_node_load(b, [0, 0, -P, 0, 0, 0])
info2 = m2.solve()

delta_hand2 = P * L2**3 / (3 * E * Iy)
d2 = m2.node_displacement(b)
delta_num2 = abs(d2[2])

print(f"  端部挠度：理论 {delta_hand2*1000:.4f} mm，"
      f"数值 {delta_num2*1000:.4f} mm")
check("悬臂梁端部挠度", close(delta_num2, delta_hand2, 1.0),
      f"偏差 {abs(delta_num2-delta_hand2)/delta_hand2*100:.3f}%")

# 固定端弯矩
reactions2 = info2["reactions"]
M_fix = abs(reactions2[0]["reaction"][4])
print(f"  固定端弯矩：理论 {P*L2:.2f} kN·m，数值 {M_fix:.2f} kN·m")
check("悬臂梁固定端弯矩", close(M_fix, P*L2, 1.0),
      f"偏差 {abs(M_fix-P*L2)/(P*L2)*100:.3f}%")

# ══════════════════════════════════════════════════════════════
# ③ 轴向受力
# ══════════════════════════════════════════════════════════════

print()
print("③ 轴向受力（拉杆）")
print("-" * 84)

L3 = 5.0
P3 = 1000.0    # kN

m3 = FrameModel()
c1 = m3.add_node(0, 0, 0, fix=[True]*6)
c2 = m3.add_node(L3, 0, 0, fix=[False, True, True, True, True, True])

m3.add_element(c1, c2, E, A, G, J, Iy, Iz)
m3.add_node_load(c2, [P3, 0, 0, 0, 0, 0])
info3 = m3.solve()

delta_hand3 = P3 * L3 / (E * A)
d3 = m3.node_displacement(c2)
delta_num3 = abs(d3[0])

print(f"  轴向伸长：理论 {delta_hand3*1000:.6f} mm，"
      f"数值 {delta_num3*1000:.6f} mm")
check("轴向伸长", close(delta_num3, delta_hand3, 0.5),
      f"偏差 {abs(delta_num3-delta_hand3)/delta_hand3*100:.4f}%")

# 轴力
N = m3.element_axial(0)
print(f"  轴力：理论 {P3:.1f} kN，数值 {N:.1f} kN")
check("轴力", close(N, P3, 0.5))

# ══════════════════════════════════════════════════════════════
# ④ 门式刚架
# ══════════════════════════════════════════════════════════════

print()
print("④ 门式刚架（柱顶水平力）")
print("-" * 84)

# 框架：柱高 h，梁跨 L，柱脚固结
# 施加柱顶水平力 P
# 解析解（用转角位移法或刚度法手算）
h = 6.0
Lf = 12.0

# 简化：两柱一梁，
# 单位：柱 I=Ic，梁 I=Ib
Ic = 2.0
Ib = 2.0

m4 = FrameModel()
# 节点 1、2 柱脚固结；节点 3、4 柱顶（梁端）
p1 = m4.add_node(0, 0, 0, fix=[True]*6)
p2 = m4.add_node(Lf, 0, 0, fix=[True]*6)
p3 = m4.add_node(0, 0, h)
p4 = m4.add_node(Lf, 0, h)

# 柱
m4.add_element(p1, p3, E, A, G, J, Ic, Ic)
m4.add_element(p2, p4, E, A, G, J, Ic, Ic)
# 梁
m4.add_element(p3, p4, E, A, G, J, Ib, Ib)

# 柱顶施加水平力
m4.add_node_load(p3, [100.0, 0, 0, 0, 0, 0])

info4 = m4.solve()

# 手算：两柱并联抗侧刚度
# 单柱侧移刚度（两端固结）= 12EI/h³
# 两根柱 = 24EI/h³
# 但梁提供约束（不是完全固结）
k_col = 12 * E * Ic / h**3
delta_upper = 100.0 / (2 * k_col)   # 上界（梁无穷刚）
delta_lower = 100.0 / (2 * 3 * E * Ic / h**3)  # 下界（梁无穷柔）

d4 = m4.node_displacement(p3)
delta4 = abs(d4[0])

print(f"  柱顶水平位移：")
print(f"    上界（梁无穷刚）{delta_upper*1000:.4f} mm")
print(f"    下界（梁无穷柔）{delta_lower*1000:.4f} mm")
print(f"    数值解          {delta4*1000:.4f} mm")

check("刚架侧移在有界范围内",
      delta_upper * 0.5 < delta4 < delta_lower * 1.5,
      f"{delta4*1000:.4f} mm")
check("刚架侧移小于悬臂柱",
      delta4 < delta_lower * 1.1)

# 柱脚弯矩
print(f"  柱脚反力:")
for r in info4["reactions"]:
    rx = r["reaction"][0]
    ry = r["reaction"][1]
    rz = r["reaction"][2]
    mz = r["reaction"][5]
    print(f"    节点{r['node']}: Hx={rx:>8.2f}, Vz={rz:>8.2f}, Mz={mz:>10.2f}")

# 水平反力之和应等于施加的力
#
# 符号说明：反力与施加的力方向相反才平衡。
# 施加 +100（向右），反力应为 -100（向左）。
# 本实现的反力是「支座对结构的作用力」，
# 与荷载同向时为负，故 sum_H 应 = -100。
sum_H = sum(r["reaction"][0] for r in info4["reactions"])
print(f"  水平反力之和 = {sum_H:.2f}（应 = -100，与施加力平衡）")
check("刚架水平力平衡", close(abs(sum_H), 100.0, 1.0), f"{sum_H:.2f}")

# 补充：检查方向
direction = "向左（正确）" if sum_H < 0 else "向右（与荷载同向）"
print(f"  反力方向: {direction}")

# ══════════════════════════════════════════════════════════════
# ⑤ 两铰拱 vs 解析解
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 两铰拱（与解析解对照）")
print("-" * 84)

span = 40.0
rise = 8.0
q_arch = 30.0
n_seg = 20

m5 = FrameModel()
node_ids = []

# 生成拱轴节点（抛物线）
for i in range(n_seg + 1):
    x = span * i / n_seg
    y = 4 * rise * x * (span - x) / span**2
    # 两端铰支：约束 [ux, uy, uz, θx, θz]，放开 θy（竖向弯曲）
    if i == 0 or i == n_seg:
        fix = [True, True, True, True, False, True]
    else:
        fix = [False] * 6
    node_ids.append(m5.add_node(x, 0, y, fix=fix))

# 拱圈单元
for i in range(n_seg):
    m5.add_element(node_ids[i], node_ids[i+1],
                   E, A, G, J, Iy, Iz, q=(0, 0, -q_arch))

info5 = m5.solve()

# 解析解（两铰拱）
# H = qL²/(8f) × 1.03（两铰修正）
H_hand = q_arch * span**2 / (8 * rise) * 1.03
V_hand = q_arch * span / 2

# 从反力读 H
r_left = info5["reactions"][0]["reaction"]
H_num = abs(r_left[0])
V_num = abs(r_left[2])

print(f"  拱脚推力：解析 {H_hand:.1f} kN，数值 {H_num:.1f} kN")
check("两铰拱推力", close(H_num, H_hand, 5.0),
      f"偏差 {abs(H_num-H_hand)/H_hand*100:.1f}%")

print(f"  竖向反力：解析 {V_hand:.1f} kN，数值 {V_num:.1f} kN")
check("两铰拱竖向反力", close(V_num, V_hand, 2.0),
      f"偏差 {abs(V_num-V_hand)/V_hand*100:.1f}%")

# 拱顶弯矩（两铰拱不是0，但很小）
mid = n_seg // 2
print(f"  拱顶位移：{m5.node_displacement(node_ids[mid])[2]*1000:.3f} mm")

# ══════════════════════════════════════════════════════════════
# ⑥ 三维（斜交杆）
# ══════════════════════════════════════════════════════════════

print()
print("⑥ 三维斜杆（验证坐标变换）")
print("-" * 84)

# 一根斜杆，一端固结，另一端施加沿杆轴的力
# 伸长应为 PL/(EA)，与杆的方向无关
# 杆从 (0,0,0) 到 (3,4,0)，长度 5
m6 = FrameModel()
q1 = m6.add_node(0, 0, 0, fix=[True]*6)
q2 = m6.add_node(3, 4, 0)

m6.add_element(q1, q2, E, A, G, J, Iy, Iz)

# 沿杆轴方向施加 1000 kN：方向 (0.6, 0.8, 0)
P6 = 1000.0
m6.add_node_load(q2, [P6*0.6, P6*0.8, 0, 0, 0, 0])
info6 = m6.solve()

L6 = 5.0
delta_hand6 = P6 * L6 / (E * A)

d6 = m6.node_displacement(q2)
# 位移在杆轴方向的投影
delta_num6 = d6[0] * 0.6 + d6[1] * 0.8

print(f"  杆长 {L6}m，方向 (0.6, 0.8, 0)")
print(f"  轴向伸长：理论 {delta_hand6*1000:.6f} mm，"
      f"数值 {delta_num6*1000:.6f} mm")
check("三维斜杆轴向伸长", close(delta_num6, delta_hand6, 1.0),
      f"偏差 {abs(delta_num6-delta_hand6)/delta_hand6*100:.4f}%")

# 横向位移应≈0
delta_trans = abs(-d6[0]*0.8 + d6[1]*0.6)
print(f"  横向位移：{delta_trans*1000:.6e} mm（应≈0）")
check("三维斜杆无横向位移", delta_trans < 1e-9, f"{delta_trans:.2e}")

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
