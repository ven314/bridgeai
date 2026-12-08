"""验证基准算例库：手算 vs 软件。"""
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.benchmark_runner import run_all

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


res = run_all()
cases = res["cases"]
summary = res["summary"]

print("=" * 108)
print("基准算例：手算 vs 软件")
print("=" * 108)
print()
print(f"  {'编号':<8}{'算例':<26}{'类别':<14}{'手算值':<14}{'软件值':<14}{'误差':<10}{'判定'}")
print("  " + "-" * 100)

for c in cases:
    manual = f"{c['manualResult']:.4f}" if c["manualResult"] is not None else "—"
    software = f"{c['softwareResult']:.4f}" if c["softwareResult"] is not None else "—"
    err = f"{c['error']:.3f}%" if c["error"] is not None else "—"
    mark = "✓" if c["passed"] else "✗"
    print(f"  {c['code']:<8}{c['name']:<26}{c['category']:<14}"
          f"{manual:<14}{software:<14}{err:<10}{mark}")

print()
print("=" * 108)
print("汇总")
print("=" * 108)
print(f"  通过: {summary['passed']}/{summary['total']}")
print(f"  最大误差: {summary['maxError']:.4f}%")
print(f"  平均误差: {summary['avgError']:.4f}%")
print()
print("  分类统计:")
for cat, st in summary["byCategory"].items():
    print(f"    {cat:<16} {st['passed']}/{st['total']}")

# ── 逐项检查 ──
print()
print("=" * 108)
print("逐项验证")
print("=" * 108)

for c in cases:
    check(
        f"{c['code']} {c['name']}（误差 {c['error']:.3f}% ≤ {c['tolerance']}%）"
        if c["error"] is not None else f"{c['code']} 无误差数据",
        c["passed"],
        f"手算 {c['manualResult']:.4f} → 软件 {c['softwareResult']:.4f}"
        if c["manualResult"] is not None else "",
    )

print()
print("=" * 108)
print("手算过程可复核性检查")
print("=" * 108)

# 每个算例必须含至少有 1 个计算步骤（BC-01 应有 7 步）
for c in cases:
    n_steps = len(c["steps"])
    check(f"{c['code']} 含计算步骤", n_steps >= 1, f"{n_steps} 步")
    # 每步必须有公式与数值
    all_have = all(
        s.get("formula") and s.get("value") for s in c["steps"]
    )
    check(f"{c['code']} 每步含公式与数值", all_have)

print()
print("=" * 108)
print("关键算例的手算过程展示（BC-01）")
print("=" * 108)
bc01 = next(c for c in cases if c["code"] == "BC-01")
print(f"  {bc01['name']}：{bc01['description']}")
print()
print(f"  {'步骤':<14}{'公式':<32}{'代入计算'}")
print("  " + "-" * 96)
for s in bc01["steps"]:
    print(f"  {s['step']:<14}{s['formula']:<32}{s['value']}")

print()
print("=" * 108)
print("关键算例的手算过程展示（BC-07 徐变）")
print("=" * 108)
bc07 = next(c for c in cases if c["code"] == "BC-07")
print(f"  {bc07['name']}：{bc07['description']}")
print()
print(f"  {'步骤':<16}{'公式':<34}{'代入计算'}")
print("  " + "-" * 100)
for s in bc07["steps"]:
    print(f"  {s['step']:<16}{s['formula']:<34}{s['value']}")

print()
print("=" * 108)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 108)
sys.exit(0 if all(results) and summary["allPassed"] else 1)
