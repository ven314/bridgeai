"""单元测试：LDLᵀ 分解器的正确性（与稠密求解器对照）。"""
import sys
import io
import random

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.services.analysis.fast_beam import _LDLT
from app.services.analysis.influence_line import _solve_linear


def test_small():
    """3×3 已知矩阵手算对照"""
    # A = [[4, 1, 0],
    #      [1, 3, 1],
    #      [0, 1, 2]]
    A = [[4.0, 1.0, 0.0], [1.0, 3.0, 1.0], [0.0, 1.0, 2.0]]
    b = [1.0, 2.0, 3.0]

    solver = _LDLT(3, band=1)
    # 只传下三角，避免对称元素被重复累加
    for i in range(3):
        for j in range(i + 1):
            solver.set_entry(i, j, A[i][j])
    ok = solver.factorize()

    x_fast = solver.solve(b)
    x_ref = _solve_linear(A, b)

    print("测试 1：3×3 手算矩阵")
    print(f"  分解成功: {ok}")
    print(f"  参照解: {[round(v,6) for v in x_ref]}")
    print(f"  快速解: {[round(v,6) for v in x_fast]}")
    err = max(abs(a - b_) for a, b_ in zip(x_fast, x_ref))
    print(f"  最大误差: {err:.2e}  [{'PASS' if err < 1e-9 else 'FAIL'}]")
    return err < 1e-9


def test_random(n, band):
    """随机对称正定带状矩阵"""
    random.seed(42)
    A = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for k in range(band + 1):
            if i - k < 0:
                continue
            v = random.uniform(-1, 1)
            if k == 0:
                v = abs(v) + n  # 对角占优，保证正定
            A[i][i - k] = v
            A[i - k][i] = v

    b = [random.uniform(-5, 5) for _ in range(n)]

    solver = _LDLT(n, band)
    for i in range(n):
        for j in range(max(0, i - band), i + 1):
            solver.set_entry(i, j, A[i][j])
    ok = solver.factorize()

    x_fast = solver.solve(b)
    x_ref = _solve_linear(A, b)

    err = max(abs(a - b_) for a, b_ in zip(x_fast, x_ref))
    scale = max(abs(v) for v in x_ref) or 1.0
    rel = err / scale
    print(f"  随机 {n}×{n} 带宽 {band}: 分解={ok} 绝对误差={err:.2e} 相对={rel:.2e} "
          f"[{'PASS' if rel < 1e-9 else 'FAIL'}]")
    return rel < 1e-9


print("=" * 60)
ok1 = test_small()
print()
print("测试 2：随机带状矩阵")
ok_all = True
for n, band in [(8, 3), (20, 3), (50, 3), (64, 3), (100, 3)]:
    if not test_random(n, band):
        ok_all = False

print()
print("=" * 60)
print(f"总体: {'全部通过' if (ok1 and ok_all) else '存在失败'}")
sys.exit(0 if (ok1 and ok_all) else 1)
