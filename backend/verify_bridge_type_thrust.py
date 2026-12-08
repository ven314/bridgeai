"""
桥型特有水平推力验证

验证方法
────────
拱桥推力有精确公式，必须逐项手算对照：

    H = k · qL² / (8f)

这是三铰拱的静力平衡解，可以严格验证。

刚构桥温度力也有解析解：
    Δ = α·ΔT·L/2
    H = 12EIΔ/h³
"""

import sys
import io
import math

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.substructure.bridge_type_thrust import (
    arch_thrust, arch_temperature_thrust, cable_stayed_tower_force,
    suspension_tower_force, rigid_frame_thrust,
    BridgeTypeThrustService, ARCH_TYPE_FACTOR,
)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def close(a, b, tol_pct=1.0):
    if b == 0:
        return abs(a) < 1e-6
    return abs(a - b) / abs(b) * 100 <= tol_pct


print("=" * 88)
print("桥型特有水平推力验证")
print("=" * 88)

# ══════════════════════════════════════════════════════════════
# ① 拱桥推力
# ══════════════════════════════════════════════════════════════

print()
print("① 拱脚水平推力 H = k·qL²/(8f)")
print("-" * 88)
print()

# 手算：L=100, f=20, q=250, 两铰拱 k=1.03
L, f, q, k = 100.0, 20.0, 250.0, 1.03
H_hand = k * q * L ** 2 / (8 * f)

r = arch_thrust(L, f, q, "two_hinge")
print(f"  手算: H = {k} × {q} × {L}² / (8 × {f})")
print(f"        = {k} × {q*L**2/(8*f):,.0f}")
print(f"        = {H_hand:,.0f} kN")
print(f"  程序: {r['H']:,.0f} kN")
print(f"  公式: {r['formula']}")

check("拱推力与手算一致", close(r["H"], H_hand, 0.5),
      f"{r['H']:,.0f} vs {H_hand:,.0f}")

# 矢跨比影响：矢高减半，推力翻倍
r2 = arch_thrust(L, 10.0, q, "two_hinge")
H_double = k * q * L ** 2 / (8 * 10.0)
print()
print(f"  矢高减半 (f=10m): H = {r2['H']:,.0f} kN（应翻倍）")
check("矢高减半推力翻倍", close(r2["H"], H_double, 0.5),
      f"{r2['H']:,.0f} vs {H_double:,.0f}")
check("推力随矢高反比", r2["H"] > r["H"] * 1.9)

# 拱型系数
print()
print(f"  {'拱型':<16}{'系数':<10}{'推力(kN)'}")
print("  " + "-" * 36)
for at, kk in ARCH_TYPE_FACTOR.items():
    rr = arch_thrust(L, f, q, at)
    print(f"  {at:<16}{kk:<10}{rr['H']:,.0f}")

r3 = arch_thrust(L, f, q, "three_hinge")
r4 = arch_thrust(L, f, q, "fixed")
check("三铰拱推力最小", r3["H"] < r4["H"])
check("无铰拱推力最大", r4["H"] > r["H"])

# 与典型工程对照
print()
print("  与工程实际对照：")
print("    100m 拱桥，矢跨比 1/5，q≈250 kN/m")
print(f"    拱脚推力 ≈ {r['H']:,.0f} kN")
print(f"    竖向反力 ≈ {q*L/2:,.0f} kN")
print(f"    H/V = {r['H']/(q*L/2):.2f}（工程实际 0.5~2.0）")
check("H/V 在合理范围",
      0.5 <= r["H"] / (q * L / 2) <= 2.0,
      f"{r['H']/(q*L/2):.2f}")

# ══════════════════════════════════════════════════════════════
# ② 温度推力
# ══════════════════════════════════════════════════════════════

print()
print("② 温度引起的推力变化（力法精确解）")
print("-" * 88)

# 修正：用合理的拱圈截面刚度
#
# 初版取 I=2.5 m⁴，对应 1.4m 实心板拱，对 100m 跨径偏小。
# 实际 100m 拱桥用箱形拱：h≈L/45=2.2m，I≈5~6 m⁴
h_arch = 100.0 / 45.0
b_arch = 8.0
t = 0.35
webs = 3 * t
I_arch = (b_arch * h_arch**3 - (b_arch - webs) * (h_arch - 2*t)**3) / 12
A_arch = b_arch * h_arch - (b_arch - webs) * (h_arch - 2*t)

EI = 34500e3 * I_arch
EA = 34500e3 * A_arch

print(f"  拱圈截面：h={h_arch:.2f}m, b={b_arch}m（箱形双室）")
print(f"  I = {I_arch:.2f} m⁴, A = {A_arch:.2f} m²")
print(f"  EI = {EI:,.0f} kN·m², EA = {EA:,.0f} kN")
print()

dH = arch_temperature_thrust(L, f, EI, EA, 25.0, arch_type="two_hinge")

print(f"  拱轴线长 S = {dH['archLength']:.2f} m")
print(f"  自由伸长 ΔL = {dH['elongation']:.2f} mm")
print(f"  弯曲柔度 = {dH['bendingFlexibility']}")
print(f"  轴向柔度 = {dH['axialFlexibility']}")
print(f"  柔度比 = {dH['flexRatio']}:1")
print(f"  ΔH = {dH['dH']:,.1f} kN")
print()

# 手算（精确积分系数，注意都要乘 S）
Y2 = 0.5068       # ∫y²ds / (S·f²)
COS2 = 0.8339     # ∫cos²φds / S
COS = 1.0000      # ∫cosφds / S
S_hand = L * (1 + (8/3)*(f/L)**2 - (32/5)*(f/L)**4)

f_bend_hand = Y2 * S_hand * f**2 / EI     # ← 乘 S
f_axial_hand = COS2 * S_hand / EA         # ← 乘 S
d1T_hand = 1e-5 * 25 * COS * S_hand
dH_hand = d1T_hand / (f_bend_hand + f_axial_hand)

print(f"  手算 S = {S_hand:.2f} m")
print(f"  手算弯曲柔度 = {Y2}×{S_hand:.1f}×{f}²/{EI:,.0f} = {f_bend_hand:.3e}")
print(f"  手算 ΔH = {dH_hand:,.1f} kN")
check("拱长", close(dH["archLength"], S_hand, 0.5))
check("温度推力（力法）", close(dH["dH"], dH_hand, 1.0),
      f"{dH['dH']:,.1f} vs {dH_hand:,.1f}")

# 关键：温度推力应远小于恒载推力
ratio_temp = dH["dH"] / r["H"]
print()
print(f"  温度推力 / 恒载推力 = {ratio_temp*100:.2f}%")
print(f"  工程经验（两铰拱）：1% ~ 5%")
check("温度推力占比合理", 0.005 <= ratio_temp <= 0.06,
      f"{ratio_temp*100:.2f}%")

# 拱型对比
print()
print(f"  {'拱型':<14}{'ΔH(kN)':<14}{'说明'}")
print("  " + "-" * 58)
for at, desc in (("three_hinge", "静定，无温度推力"),
                 ("two_hinge", "力法解"),
                 ("fixed", "固结，约束弯矩等效")):
    rr = arch_temperature_thrust(L, f, EI, EA, 25.0, arch_type=at)
    print(f"  {at:<14}{rr['dH']:<14,.1f}{desc}")

r3h = arch_temperature_thrust(L, f, EI, EA, 25.0, arch_type="three_hinge")
r2h = arch_temperature_thrust(L, f, EI, EA, 25.0, arch_type="two_hinge")
rfx = arch_temperature_thrust(L, f, EI, EA, 25.0, arch_type="fixed")

check("三铰拱温度推力为0", abs(r3h["dH"]) < 1.0, f"{r3h['dH']}")
check("无铰拱大于两铰拱", rfx["dH"] > r2h["dH"])

# 弯曲主导
check("弯曲柔度主导", dH["bendingDominates"] is True)

# 温度升高推力为正
check("温度升高推力为正", dH["dH"] > 0)

# ══════════════════════════════════════════════════════════════
# ③ 斜拉桥索塔
# ══════════════════════════════════════════════════════════════

print()
print("③ 斜拉桥索塔力")
print("-" * 88)

L_cs, q_cs, n_cs, ang = 400.0, 200.0, 16, 25.0
cs = cable_stayed_tower_force(L_cs, q_cs, n_cs, ang)

theta = math.radians(ang)
V_half = q_cs * L_cs / 2
T_hand = V_half / (n_cs * math.sin(theta))
H_hand_cs = n_cs * T_hand * math.cos(theta)

print(f"  半跨竖向力 V = {V_half:,.0f} kN")
print(f"  手算单索力 T = V/(n·sinθ) = {T_hand:,.0f} kN")
print(f"  程序单索力: {cs['cableForce']:,.0f} kN")
check("单索力", close(cs["cableForce"], T_hand, 1.0))

print(f"  手算半跨水平分量 = {H_hand_cs:,.0f} kN")
check("索力水平分量", close(cs["H_cable"], H_hand_cs, 1.0),
      f"{cs['H_cable']:,.0f} vs {H_hand_cs:,.0f}")

print(f"  不平衡水平力（40%活载）: {cs['H_unbalanced']:,.0f} kN")
check("不平衡力小于总水平分量",
      cs["H_unbalanced"] < cs["H_cable"])

# ══════════════════════════════════════════════════════════════
# ④ 悬索桥
# ══════════════════════════════════════════════════════════════

print()
print("④ 悬索桥主缆")
print("-" * 88)

L_su, q_su, sag = 800.0, 250.0, 0.1
su = suspension_tower_force(L_su, q_su, sag)

f_su = sag * L_su
H_hand_su = q_su * L_su ** 2 / (8 * f_su)

print(f"  垂度 f = {f_su:.1f} m")
print(f"  手算主缆水平力 = qL²/(8f) = {H_hand_su:,.0f} kN")
print(f"  程序: {su['H_mainCable']:,.0f} kN")
check("主缆水平力", close(su["H_mainCable"], H_hand_su, 1.0))

print(f"  塔顶净水平力: {su['H_tower']:,.0f} kN")
check("塔顶力远小于主缆力",
      su["H_tower"] < su["H_mainCable"] * 0.2,
      f"{su['H_tower']/su['H_mainCable']*100:.1f}%")

# ══════════════════════════════════════════════════════════════
# ⑤ 刚构桥温度力
# ══════════════════════════════════════════════════════════════

print()
print("⑤ 刚构桥温度水平力")
print("-" * 88)

L_rf, h_rf = 120.0, 15.0
EI_rf = 34500e3 * (2.0 * 3.0 ** 3 / 12)

rf = rigid_frame_thrust(L_rf, h_rf, EI_rf, 25.0)

delta_hand = 1e-5 * 25 * L_rf / 2
H_hand_rf = 12 * EI_rf * delta_hand / h_rf ** 3
M_hand_rf = 6 * EI_rf * delta_hand / h_rf ** 2

print(f"  EI = {EI_rf:,.0f} kN·m²")
print(f"  手算 Δ = {delta_hand*1000:.2f} mm")
print(f"  程序 Δ = {rf['displacement']:.2f} mm")
check("温度位移", close(rf["displacement"], delta_hand * 1000, 1.0))

print(f"  手算 H = 12EIΔ/h³ = {H_hand_rf:,.0f} kN")
print(f"  程序 H: {rf['H']:,.0f} kN")
check("温度水平力", close(rf["H"], H_hand_rf, 1.0),
      f"{rf['H']:,.0f} vs {H_hand_rf:,.0f}")

print(f"  手算 M = 6EIΔ/h² = {M_hand_rf:,.0f} kN·m")
check("墩底弯矩", close(rf["M"], M_hand_rf, 1.0))

# ══════════════════════════════════════════════════════════════
# ⑥ 统一入口
# ══════════════════════════════════════════════════════════════

print()
print("⑥ 统一入口（按桥型分派）")
print("-" * 88)
print()
print(f"  {'桥型':<14}{'适用':<8}{'水平力(kN)':<14}{'附加弯矩(kN·m)'}")
print("  " + "-" * 56)

for bt, span, qq in (
    ("SIMPLY_SUPPORTED", 30, 200),
    ("CONTINUOUS", 90, 200),
    ("RIGID_FRAME", 120, 250),
    ("ARCH", 100, 250),
    ("CABLE_STAYED", 400, 200),
    ("SUSPENSION", 800, 250),
):
    svc = BridgeTypeThrustService(bt, span, qq, 12.0)
    rr = svc.run()
    print(f"  {bt:<14}{str(rr['applicable']):<8}"
          f"{rr['horizontalForce']:<14,.0f}{rr['additionalMoment']:,.0f}")

# 梁桥不适用
beam = BridgeTypeThrustService("SIMPLY_SUPPORTED", 30, 200, 8.0).run()
check("梁桥标记为不适用", beam["applicable"] is False)
check("梁桥水平力为0", beam["horizontalForce"] == 0)

# 拱桥适用且水平力显著
arch = BridgeTypeThrustService("ARCH", 100, 250, 12.0).run()
check("拱桥适用", arch["applicable"] is True)
check("拱桥水平力 > 5000 kN", arch["horizontalForce"] > 5000,
      f"{arch['horizontalForce']:,.0f} kN")

# 各桥型都有说明
for bt in ("ARCH", "CABLE_STAYED", "SUSPENSION", "RIGID_FRAME", "SIMPLY_SUPPORTED"):
    rr = BridgeTypeThrustService(bt, 100, 250, 12.0).run()
    check(f"{bt} 含说明", len(rr.get("explanation", "")) > 10)

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
