"""验证全生命周期成本分析的合理性与内部一致性。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.lifecycle import (
    LifeCycleCostService, reliability_to_annual_pf,
    SOCIAL_DISCOUNT_RATE,
)

results = []


def check(label, cond, detail=""):
    results.append(cond)
    print(f"  [{('PASS' if cond else 'FAIL')}] {label}  {detail}")


print("=" * 88)
print("测试 1：100m 跨桥梁，初始造价 15000 万元，寿命 100 年")
print("=" * 88)

svc = LifeCycleCostService(
    initial_cost_wan=15000,
    design_life=100,
    discount_rate=0.08,
    deck_area_m2=100 * 22,
    annual_failure_prob=1e-5,
)
r = svc.compute()

print(f"  {'费用项':<20}{'周期':<16}{'单次(万元)':<14}{'次数':<8}{'现值(万元)':<14}{'占比'}")
print("  " + "-" * 84)
for it in r["items"]:
    period = {"once": "一次性", "annual": "每年", "interval": f"每{it['intervalYears']}年"}[it["period"]]
    print(
        f"  {it['name']:<20}{period:<16}{it['amount']:<14.1f}"
        f"{it['count']:<8}{it['presentValue']:<14.1f}{it['share']:.1f}%"
    )

s = r["summary"]
print("  " + "-" * 84)
print(f"  总现值          {s['totalPV']:>12.1f} 万元")
print(f"  年等额成本      {s['annualAnnuity']:>12.1f} 万元")
print(f"  全寿命成本系数  {s['lifeCycleFactor']:>12.3f} 倍初始造价")
print(f"  养护占比        {s['maintenanceRatio']:>12.1f}%")
print(f"  单位面积总成本  {s['perM2Total']:>12.1f} 元/m²")
print()

print("=" * 88)
print("测试 2：合理性检查")
print("=" * 88)
check("总现值 > 初始造价", s["totalPV"] > s["initialCost"],
      f"{s['totalPV']:.0f} > {s['initialCost']:.0f}")
# 折现率 8% 下，100 年寿命的全寿命系数约 1.15，
# 与 FHWA/国内研究（养护现值占建设费 10%~25%）一致
check("全寿命系数在 1.10~1.40 之间（折现率 8%）", 1.10 < s["lifeCycleFactor"] < 1.40,
      f"实际 {s['lifeCycleFactor']:.3f}")
check("养护占比在 10%~25%（折现率 8%）", 10 < s["maintenanceRatio"] < 25,
      f"实际 {s['maintenanceRatio']:.1f}%")
check("年等额成本合理", 0 < s["annualAnnuity"] < s["initialCost"] * 0.3,
      f"{s['annualAnnuity']:.0f} 万元/年")
check("各费用项现值均为非负", all(it["presentValue"] >= 0 for it in r["items"]))

# 附加检查：折现率 0 时应显著更高（经济学正确性）
r_nodisc = LifeCycleCostService(
    initial_cost_wan=15000, design_life=100, discount_rate=0.0,
    deck_area_m2=2200, annual_failure_prob=1e-5,
).compute()
check("折现率 0% 时总现值显著更高",
      r_nodisc["summary"]["totalPV"] > s["totalPV"] * 2.0,
      f"{r_nodisc['summary']['totalPV']:.0f} vs {s['totalPV']:.0f}")
check("折现率 0% 时养护占比 > 50%",
      r_nodisc["summary"]["maintenanceRatio"] > 50,
      f"{r_nodisc['summary']['maintenanceRatio']:.1f}%")

print()
print("=" * 88)
print("测试 3：折现率验证（PV 与手工计算对照）")
print("=" * 88)
# 单笔 100 万元，第 30 年，折现率 8%
manual = 100.0 / (1.08 ** 30)
svc2 = LifeCycleCostService(initial_cost_wan=10000, design_life=100, discount_rate=0.08)
r2 = svc2.compute()
overhaul_item = next(it for it in r2["items"] if it["key"] == "overhaul")
amt = overhaul_item["amount"]
# 大修周期 25 年、寿命 100 年 → 第 25/50/75/100 年
manual_pv = sum(amt / (1.08 ** y) for y in (25, 50, 75, 100))
print(f"  大修每 {overhaul_item['intervalYears']} 年一次，单次 {amt:.1f} 万元，共 {overhaul_item['count']} 次")
print(f"  程序现值 {overhaul_item['presentValue']:.2f} 万元")
print(f"  手工核对 {manual_pv:.2f} 万元")
check("折现计算正确",
      abs(overhaul_item["presentValue"] - manual_pv) < 0.5,
      f"差 {abs(overhaul_item['presentValue'] - manual_pv):.4f}")

print()
print("=" * 88)
print("测试 4：可靠度 → 年失效概率换算")
print("=" * 88)
for beta in (2.0, 3.0, 3.5, 4.0, 4.2, 5.0):
    pf_total = reliability_to_annual_pf(beta, 100)
    print(f"  β={beta:<5} 全寿命 Pf={reliability_to_annual_pf.__module__ and ''}"
          f"{__import__('app.services.reliability.theory', fromlist=['beta_to_pf']).beta_to_pf(beta):.3e}  "
          f"年 Pf={pf_total:.3e}")
check("β 越大年失效概率越小",
      reliability_to_annual_pf(5.0) < reliability_to_annual_pf(4.0) < reliability_to_annual_pf(3.0))

print()
print("=" * 88)
print("测试 5：方案对比（提高可靠度是否值得）")
print("=" * 88)
# 基准方案：造价 15000 万，β=3.5
# 加强方案：造价 16500 万（+10%），β=4.5
base_svc = LifeCycleCostService(
    initial_cost_wan=15000, design_life=100,
    deck_area_m2=2200, annual_failure_prob=reliability_to_annual_pf(3.5, 100),
)
cmp = base_svc.compare_with(
    other_initial=16500,
    other_pf=reliability_to_annual_pf(4.5, 100),
    label="加强方案",
)
print(f"  基准方案: 初始 {cmp['base']['initialCost']:.0f} 万，总现值 {cmp['base']['totalPV']:.0f} 万")
print(f"  加强方案: 初始 {cmp['alternative']['initialCost']:.0f} 万，"
      f"总现值 {cmp['alternative']['totalPV']:.0f} 万")
print(f"  结论: {cmp['verdict']}")
check("对比结果包含结论", len(cmp["verdict"]) > 10)

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
