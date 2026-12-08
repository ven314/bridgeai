"""
统一验证运行器（CI）

解决的问题
──────────
项目有 57 个验证脚本，靠人工逐个跑：
    · 忘记跑某个 → 缺陷漏过（上一轮造价虚高 39% 就是这样差点漏掉）
    · 无法快速判断「改这个文件会影响哪些验证」
    · 没有统一的通过/失败报告
    · 无法在提交前做一次快速自检

本运行器提供：
    · 分类执行（快速/完整/指定模块）
    · 依赖映射（改哪个源文件 → 跑哪些验证）
    · 并行执行（可选）
    · 结构化报告（JSON + 控制台）
    · 回归基线对比（记录历史通过数）

用法
────
    python run_ci.py                  # 完整回归
    python run_ci.py --quick          # 快速（核心脚本）
    python run_ci.py --module cost    # 按模块
    python run_ci.py --changed        # 只跑受最近改动影响的
    python run_ci.py --report out.json
"""

import sys
import io
import os
import json
import time
import subprocess
import argparse
import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BACKEND = Path(__file__).resolve().parent
CACHE = BACKEND / ".ci-cache"


# ══════════════════════════════════════════════════════════════
# 验证脚本清单
# ══════════════════════════════════════════════════════════════
#
# 每个条目：
#   file     : 脚本文件名
#   module   : 所属模块（用于 --module 过滤）
#   tier     : core（快，必跑）/ full（完整）/ slow（慢）
#   covers   : 该脚本覆盖的源文件（用于 --changed 映射）
#   desc     : 简述

SCRIPTS: List[Dict[str, Any]] = [
    # ── 核心力学 ──
    {"file": "verify_benchmarks.py", "module": "core", "tier": "core",
     "covers": ["app/services/benchmarks.py", "app/services/benchmark_runner.py",
                "app/services/analysis/static_analysis.py",
                "app/services/analysis/capacity_check.py"],
     "desc": "8 个基准算例（手算对照）"},
    {"file": "verify_combination.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/load_combination.py"],
     "desc": "荷载组合"},
    {"file": "verify_deflection_consistency.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/capacity_check.py",
                "app/services/analysis/static_analysis.py"],
     "desc": "挠度一致性（跨模块）"},
    {"file": "verify_transverse.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/transverse_distribution.py"],
     "desc": "横向分布系数"},
    {"file": "verify_transverse_manual.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/transverse_distribution.py"],
     "desc": "横向分布手算对照"},

    # ── 可靠度 ──
    {"file": "verify_reliability.py", "module": "reliability", "tier": "core",
     "covers": ["app/services/reliability/bridge_reliability.py",
                "app/services/reliability/form_solver.py"],
     "desc": "可靠度指标"},
    {"file": "verify_form_solver.py", "module": "reliability", "tier": "core",
     "covers": ["app/services/reliability/form_solver.py"],
     "desc": "FORM 求解器"},
    {"file": "verify_rel_optimize.py", "module": "reliability", "tier": "full",
     "covers": ["app/services/optimization/reliability_optimizer.py"],
     "desc": "可靠度优化"},

    # ── 徐变/预应力/施工 ──
    {"file": "verify_creep.py", "module": "construction", "tier": "core",
     "covers": ["app/services/analysis/creep_shrinkage.py"],
     "desc": "徐变收缩（MC90 对照）"},
    {"file": "verify_prestress.py", "module": "construction", "tier": "core",
     "covers": ["app/services/analysis/prestress.py"],
     "desc": "预应力损失"},
    {"file": "verify_staged.py", "module": "construction", "tier": "core",
     "covers": ["app/services/analysis/staged_construction.py"],
     "desc": "分阶段施工（闭式解对照）"},
    {"file": "verify_construction_stage.py", "module": "construction", "tier": "core",
     "covers": ["app/services/analysis/construction_stage.py",
                "app/services/analysis/staged_construction.py"],
     "desc": "施工阶段方法判定与内力"},

    # ── 经济性 ──
    {"file": "verify_lifecycle.py", "module": "cost", "tier": "core",
     "covers": ["app/services/lifecycle.py",
                "app/data/standards/costs.py"],
     "desc": "全寿命成本"},
    {"file": "verify_economic_beta.py", "module": "cost", "tier": "full",
     "covers": ["app/services/optimization/economic_beta.py",
                "app/data/standards/costs.py"],
     "desc": "经济最优可靠度"},
    {"file": "verify_pareto.py", "module": "cost", "tier": "slow",
     "covers": ["app/services/optimization/pareto.py"],
     "desc": "帕累托前沿"},
    {"file": "verify_scheme_compare.py", "module": "cost", "tier": "full",
     "covers": ["app/services/scheme_compare.py",
                "app/data/standards/costs.py"],
     "desc": "方案对比"},

    # ── 施工图 ──
    {"file": "verify_drafting.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/base.py",
                "app/services/drafting/elevation.py"],
     "desc": "纵剖面图"},
    {"file": "verify_cross_section.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/cross_section.py"],
     "desc": "横剖面图"},
    {"file": "verify_rebar_drawing.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/rebar_drawing.py",
                "app/services/analysis/capacity_check.py"],
     "desc": "配筋图与钢筋表"},
    {"file": "verify_details.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/details.py"],
     "desc": "构造详图"},
    {"file": "verify_svg_pdf.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/svg_pdf.py"],
     "desc": "SVG→PDF 转换"},
    {"file": "verify_drawing_set.py", "module": "drawing", "tier": "full",
     "covers": ["app/services/drafting/drawing_set.py"],
     "desc": "图纸集 PDF"},
    {"file": "verify_dxf.py", "module": "drawing", "tier": "full",
     "covers": ["app/services/drafting/dxf.py"],
     "desc": "DXF 导出"},
    {"file": "verify_params.py", "module": "drawing", "tier": "full",
     "covers": ["app/services/drafting/params.py"],
     "desc": "图纸参数化"},

    # ── 端到端 ──
    {"file": "verify_real_project.py", "module": "e2e", "tier": "core",
     "covers": [],   # 覆盖全链路，任何改动都应跑
     "desc": "真实项目全链路（3×30m 连续 T 梁）"},

    # ── 下部结构 ──
    {"file": "verify_substructure.py", "module": "substructure", "tier": "core",
     "covers": ["app/services/substructure/pier.py",
                "app/services/substructure/foundation.py",
                "app/services/substructure/service.py",
                "app/models/substructure.py"],
     "desc": "下部结构（桥墩/桩基/承台，手算对照）"},

    {"file": "verify_pile_lateral.py", "module": "substructure", "tier": "core",
     "covers": ["app/services/substructure/pile_lateral.py"],
     "desc": "桩基水平承载 m 法（理论解对照）"},

    {"file": "verify_seismic_ductility.py", "module": "substructure", "tier": "core",
     "covers": ["app/services/substructure/seismic_ductility.py"],
     "desc": "墩身抗震延性（Mander 模型）"},

    {"file": "verify_fem_element.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/fem3d.py"],
     "desc": "三维梁单元（刚度矩阵/坐标变换）"},

    {"file": "verify_frame_solver.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/frame_solver.py"],
     "desc": "杆系求解器（简支/悬臂/刚架 vs 闭式解）"},

    {"file": "verify_rigid_frame.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/rigid_frame.py"],
     "desc": "刚构桥框架分析（墩梁固结 + 温度）"},

    {"file": "verify_arch_bridge.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/arch_bridge.py",
                "app/services/analysis/static_analysis.py"],
     "desc": "拱桥分析（三铰/两铰/半跨活载，静力平衡对照）"},

    # 注意：verify_drawings_api.py 需要运行中的后端（localhost:8118），
    # 属于端到端测试，放在 e2e 层且不纳入默认 CI。
    # 手动运行：python verify_drawings_api.py

    {"file": "verify_arch_drawing.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/arch_elevation.py"],
     "desc": "拱桥图纸（曲线几何/要素/图幅）"},

    {"file": "verify_rigid_frame_drawing.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/rigid_frame_elevation.py"],
     "desc": "刚构桥图纸（墩梁固结）"},

    {"file": "verify_bridge_type_thrust.py", "module": "substructure", "tier": "core",
     "covers": ["app/services/substructure/bridge_type_thrust.py"],
     "desc": "桥型特有水平推力（拱/斜拉/悬索/刚构）"},

    {"file": "verify_substructure_drawings.py", "module": "drawing", "tier": "core",
     "covers": ["app/services/drafting/substructure_drawings.py"],
     "desc": "下部结构施工图（桥墩/桩基/承台）"},

    # ── 质量保证 ──
    # ── 审计工具（不产生检查项，但验证管线健康度）──
    {"file": "audit_pipeline.py", "module": "quality", "tier": "full",
     "covers": [], "desc": "全链路管线审计（三桥型走完整流程）"},

    {"file": "audit_bridge_types.py", "module": "quality", "tier": "full",
     "covers": [], "desc": "桥型静力分析审计"},

    {"file": "audit_arch_foundation.py", "module": "quality", "tier": "full",
     "covers": [], "desc": "非梁桥下部结构行为审计"},

    {"file": "verify_no_mutation.py", "module": "quality", "tier": "core",
     "covers": ["app/services/substructure/service.py",
                "app/services/drafting/substructure_drawings.py"],
     "desc": "副作用泄漏回归（入参不可变）"},

    {"file": "verify_calc_substructure.py", "module": "report", "tier": "core",
     "covers": ["app/services/calculation_book.py"],
     "desc": "计算书下部结构章节"},

    # ── 边界 ──
    {"file": "verify_pipeline.py", "module": "core", "tier": "core",
     "covers": ["app/services/analysis/capacity_check.py",
                "app/services/reliability/bridge_reliability.py"],
     "desc": "全链路管线（拱桥偏压/可靠度/活载增量）"},

    {"file": "scan_boundary.py", "module": "e2e", "tier": "full",
     "covers": [],
     "desc": "边界工况扫描（27 用例）"},
]


# ══════════════════════════════════════════════════════════════
# 执行
# ══════════════════════════════════════════════════════════════

def run_one(script: Dict[str, Any], timeout: int = 900) -> Dict[str, Any]:
    """执行单个脚本，返回结果"""
    path = BACKEND / script["file"]
    if not path.exists():
        return {
            **script, "ok": False, "exitCode": -1,
            "duration": 0.0, "output": f"脚本不存在: {script['file']}",
            "passed": 0, "total": 0,
        }

    t0 = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, script["file"]],
            cwd=str(BACKEND),
            capture_output=True,
            timeout=timeout,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        code = proc.returncode
    except subprocess.TimeoutExpired:
        out = f"超时（>{timeout}s）"
        code = -2
    except Exception as e:
        out = f"{type(e).__name__}: {e}"
        code = -3

    dt = time.time() - t0

    # 解析 "总体: X/Y 通过"
    passed = total = 0
    m = re.search(r"总体[^:：]*[:：]\s*(\d+)\s*/\s*(\d+)", out)
    if m:
        passed, total = int(m.group(1)), int(m.group(2))
    else:
        m2 = re.search(r"检查通过[:：]\s*(\d+)\s*/\s*(\d+)", out)
        if m2:
            passed, total = int(m2.group(1)), int(m2.group(2))

    return {
        **script,
        "ok": code == 0,
        "exitCode": code,
        "duration": round(dt, 2),
        "output": out,
        "passed": passed,
        "total": total,
    }


def collect(args) -> List[Dict[str, Any]]:
    """按参数筛选脚本"""
    items = SCRIPTS

    if args.quick:
        items = [s for s in items if s["tier"] == "core"]

    if args.module:
        mods = [m.strip() for m in args.module.split(",")]
        items = [s for s in items if s["module"] in mods]

    if args.changed:
        changed = detect_changed()
        if changed:
            items = [
                s for s in items
                if not s["covers"] or any(
                    any(c in ch or ch in c for c in s["covers"])
                    for ch in changed
                )
            ]
            print(f"检测到 {len(changed)} 个改动文件，筛选出 {len(items)} 个脚本")
        else:
            print("未检测到改动，跳过筛选")
            items = [s for s in items if s["tier"] == "core"]

    if args.only:
        names = {n.strip() for n in args.only.split(",")}
        items = [s for s in items if s["file"] in names]

    return items


def detect_changed(max_age_min: float = 30.0) -> List[str]:
    """
    检测最近改动过的源文件

    优先用 git（精确），若不是 git 仓库则退回文件修改时间（通用）
    ─────────────────────────────────────────────────────────────
    项目不一定是 git 仓库，所以不能只依赖 git。
    时间戳方案：扫描 app/ 下所有 .py，找最近 N 分钟内修改的，
    对开发时的「改完就想验证」场景足够用。

    max_age_min: 视为「最近改动」的时间窗（分钟）
    """
    # ① 先尝试 git
    try:
        proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=str(BACKEND.parent),
            capture_output=True, text=True, timeout=15,
        )
        if proc.returncode == 0:
            files = []
            for line in proc.stdout.splitlines():
                if len(line) > 3:
                    p = line[3:].strip()
                    p = p.replace("backend/", "", 1)
                    files.append(p)
            if files:
                return files
    except Exception:
        pass

    # ② 退回文件修改时间
    now = time.time()
    cutoff = now - max_age_min * 60
    changed: List[str] = []
    app_dir = BACKEND / "app"
    if not app_dir.exists():
        return []

    for p in app_dir.rglob("*.py"):
        try:
            if p.stat().st_mtime > cutoff:
                changed.append(str(p.relative_to(BACKEND)).replace("\\", "/"))
        except OSError:
            continue

    return changed


# ══════════════════════════════════════════════════════════════
# 报告
# ══════════════════════════════════════════════════════════════

def print_report(results: List[Dict[str, Any]], total_time: float) -> int:
    n_ok = sum(1 for r in results if r["ok"])
    n_all = len(results)
    n_checks = sum(r["passed"] for r in results)
    n_checks_total = sum(r["total"] for r in results)

    print()
    print("=" * 92)
    print("验证报告")
    print("=" * 92)
    print(f"  {'脚本':<38}{'模块':<14}{'耗时':<9}{'检查':<10}{'结果'}")
    print("  " + "-" * 88)

    for r in sorted(results, key=lambda x: (x["module"], x["file"])):
        status = "✓" if r["ok"] else "✗"
        checks = (f"{r['passed']}/{r['total']}"
                  if r["total"] else "—")
        dur = f"{r['duration']:.1f}s"
        print(f"  {r['file']:<38}{r['module']:<14}{dur:<9}{checks:<10}{status}")

        if not r["ok"]:
            # 显示失败摘要
            fails = [l.strip() for l in r["output"].splitlines()
                     if "FAIL" in l or "MISS" in l]
            for f in fails[:3]:
                print(f"      {f[:80]}")
            if r["exitCode"] < 0:
                print(f"      (exit {r['exitCode']})")

    print("  " + "-" * 88)
    print(f"  脚本: {n_ok}/{n_all} 通过     "
          f"检查项: {n_checks}/{n_checks_total}     "
          f"总耗时: {total_time:.1f}s")
    print("=" * 92)

    # 基线对比
    CACHE.mkdir(exist_ok=True)
    baseline_file = CACHE / "baseline.json"
    if baseline_file.exists():
        try:
            base = json.loads(baseline_file.read_text(encoding="utf-8"))
            prev = base.get("checks", 0)
            if prev:
                delta = n_checks - prev
                mark = "（无变化）" if delta == 0 else (
                    f"（+{delta}）" if delta > 0 else f"（{delta}）")
                print(f"  基线对比: 上次 {prev} 项 → 本次 {n_checks} 项 {mark}")
        except Exception:
            pass

    if n_ok == n_all:
        baseline_file.write_text(json.dumps({
            "checks": n_checks,
            "scripts": n_all,
            "time": round(time.time()),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  ✓ 全部通过，已更新基线（{n_checks} 项）")
    else:
        print(f"  ✗ {n_all - n_ok} 个脚本失败，基线未更新")

    return 0 if n_ok == n_all else 1


# ══════════════════════════════════════════════════════════════
# 主入口
# ══════════════════════════════════════════════════════════════

def main():
    ap = argparse.ArgumentParser(description="统一验证运行器")
    ap.add_argument("--quick", action="store_true", help="快速模式（仅核心）")
    ap.add_argument("--module", type=str, help="按模块筛选，逗号分隔")
    ap.add_argument("--changed", action="store_true", help="只跑受改动影响的")
    ap.add_argument("--only", type=str, help="指定脚本，逗号分隔")
    ap.add_argument("--jobs", type=int, default=1, help="并行数（默认 1）")
    ap.add_argument("--report", type=str, help="输出 JSON 报告路径")
    ap.add_argument("--list", action="store_true", help="列出所有脚本")
    args = ap.parse_args()

    if args.list:
        print(f"{'脚本':<38}{'模块':<14}{'级别':<8}{'说明'}")
        print("-" * 92)
        for s in SCRIPTS:
            print(f"{s['file']:<38}{s['module']:<14}{s['tier']:<8}{s['desc']}")
        return 0

    items = collect(args)
    if not items:
        print("没有匹配的脚本")
        return 1

    print("=" * 92)
    print(f"运行 {len(items)} 个验证脚本"
          + (f"（并行 {args.jobs}）" if args.jobs > 1 else ""))
    print("=" * 92)

    t0 = time.time()
    results: List[Dict[str, Any]] = []

    if args.jobs > 1:
        with ThreadPoolExecutor(max_workers=args.jobs) as ex:
            futures = {ex.submit(run_one, s): s for s in items}
            for fut in as_completed(futures):
                r = fut.result()
                results.append(r)
                print(f"  {'✓' if r['ok'] else '✗'} {r['file']:<38}"
                      f"{r['duration']:.1f}s")
    else:
        for s in items:
            print(f"  运行 {s['file']} … ", end="", flush=True)
            r = run_one(s)
            results.append(r)
            status = "✓" if r["ok"] else "✗"
            extra = ""
            if r["total"]:
                extra = f" {r['passed']}/{r['total']}"
            print(f"{status}{extra}  {r['duration']:.1f}s")

    dt = time.time() - t0
    code = print_report(results, dt)

    if args.report:
        out = Path(args.report)
        out.write_text(json.dumps({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "totalTime": round(dt, 2),
            "results": [
                {
                    "file": r["file"], "module": r["module"],
                    "ok": r["ok"], "duration": r["duration"],
                    "passed": r["passed"], "total": r["total"],
                }
                for r in results
            ],
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"  报告: {out}")

    return code


if __name__ == "__main__":
    sys.exit(main())
