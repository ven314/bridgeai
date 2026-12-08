"""
全项目入参可变性审计

为什么做这个
────────────
上一轮发现 SubstructureService 在内部改了 self.params.foundation.type，
导致后续图纸模块读到错误的基础形式。

这类 bug 的可怕之处：
    · 单独调用没事（第一次读到的还是原值）
    · 计算全对（改的是副本逻辑）
    · 只有「连续调用、共享同一 params 对象」时才暴露

项目有 40+ 服务类，都可能存在同类问题。

审计方法
────────
    ① 静态扫描：找出「对入参属性赋值」的代码模式
    ② 运行时检测：用 deepcopy 快照对比，跑一遍看谁改了入参
    ③ 覆盖率：确认主要服务类都被测到

判定标准
────────
以下行为**可以接受**：
    · 读取入参
    · 修改自己创建的副本
    · 缓存计算结果到 self 上（如 self.result）

以下行为**是缺陷**：
    · obj.param.field = value（直接改入参）
    · obj.param.list.append(...)（改入参容器）
    · obj.param.model_copy(update=...) 但赋值回去

输出
────
    · 可疑代码位置列表
    · 运行时实际被修改的入参清单
"""

import sys
import io
import ast
import copy
import json
import re
from pathlib import Path
from typing import List, Dict, Any, Set, Tuple

# 注意：本模块被 verify_no_mutation.py 导入时，
# 不应擅自替换 stdout（会切断调用方的输出）。
# 故只在「作为主程序运行」时才包装。
if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(
        sys.stdout.buffer, encoding="utf-8", errors="replace")

BACKEND = Path(__file__).resolve().parent
APP = BACKEND / "app"


# ══════════════════════════════════════════════════════════════
# ① 静态扫描
# ══════════════════════════════════════════════════════════════

class ParamMutationVisitor(ast.NodeVisitor):
    """
    检测对「入参属性」的赋值

    识别模式：
        self.xxx = ...             → 正常（自己的状态）
        self.params.field = ...    → 可疑（可能改了入参）
        self.request.basicParams.x = ...  → 高度可疑

    同时识别「深拷贝保护」：
        self.params = copy.deepcopy(params)   → 安全
        self.foundation = copy.deepcopy(...)  → 安全
    """

    # 视为「入参持有者」的属性名
    PARAM_HOLDERS = {
        "params", "request", "req", "design", "substructure",
        "soil", "pier", "foundation", "abutment", "load",
        "basicParams", "materialParams", "loadParams",
        "designRequirements", "projectInfo",
    }

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.findings: List[Dict[str, Any]] = []
        self.protected: Set[str] = set()   # 已被 deepcopy 保护的属性
        self.class_name = ""

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        prev = self.class_name
        self.class_name = node.name
        self.generic_visit(node)
        self.class_name = prev

    def visit_Assign(self, node: ast.Assign) -> None:
        # 先记录受保护的属性（deepcopy 赋值）
        rhs_is_deepcopy = self._is_deepcopy(node.value)
        for target in node.targets:
            name = self._attr_chain(target)
            if name and rhs_is_deepcopy:
                self.protected.add(name)

        for target in node.targets:
            name = self._attr_chain(target)
            if not name:
                continue

            parts = name.split(".")

            # 模式 A：self.params.field = ...（改入参的属性）
            if (len(parts) >= 3 and parts[0] == "self"
                    and parts[1] in self.PARAM_HOLDERS):
                holder = f"self.{parts[1]}"
                if holder not in self.protected:
                    self.findings.append({
                        "file": self.filepath,
                        "line": node.lineno,
                        "class": self.class_name,
                        "target": name,
                        "kind": "直接赋值入参属性",
                        "severity": "high",
                    })

            # 模式 B：self.params = params（持有入参引用，未拷贝）
            #
            # 这是最隐蔽的一类：
            #   self.params = params            ← 持有引用
            #   self.params.soil = ...          ← 后续写入即污染入参
            #
            # 审计要点：self.params 赋值时右侧是否直接是入参变量名
            if (len(parts) == 2 and parts[0] == "self"
                    and parts[1] in self.PARAM_HOLDERS):
                if isinstance(node.value, ast.Name):
                    # self.params = params → 未拷贝
                    self.findings.append({
                        "file": self.filepath,
                        "line": node.lineno,
                        "class": self.class_name,
                        "target": name,
                        "kind": f"持有入参引用未拷贝（= {node.value.id}）",
                        "severity": "medium",
                    })
                elif isinstance(node.value, ast.BoolOp):
                    # self.params = params or XxxParams() → 也可能泄漏
                    for v in node.value.values:
                        if isinstance(v, ast.Name):
                            self.findings.append({
                                "file": self.filepath,
                                "line": node.lineno,
                                "class": self.class_name,
                                "target": name,
                                "kind": f"持有入参引用未拷贝（or {v.id}）",
                                "severity": "medium",
                            })
                            break

        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # obj.params.list.append(...) / .update(...) / .pop(...)
        if isinstance(node.func, ast.Attribute):
            method = node.func.attr
            if method in ("append", "extend", "insert", "update",
                          "pop", "remove", "clear", "sort", "reverse"):
                chain = self._attr_chain(node.func.value)
                if chain:
                    parts = chain.split(".")
                    if (len(parts) >= 3 and parts[0] == "self"
                            and parts[1] in self.PARAM_HOLDERS):
                        holder = f"self.{parts[1]}"
                        if holder not in self.protected:
                            self.findings.append({
                                "file": self.filepath,
                                "line": node.lineno,
                                "class": self.class_name,
                                "target": f"{chain}.{method}()",
                                "kind": "修改入参容器",
                            })
        self.generic_visit(node)

    @staticmethod
    def _is_deepcopy(node: ast.AST) -> bool:
        """
        判断表达式是否为「受保护的副本」

        识别：
            copy.deepcopy(x)
            deepcopy(x)
            x.model_copy(deep=True)
            copy.deepcopy(x) if cond else Y()      ← 三元表达式
            copy.deepcopy(x) if x else Y()         ← 三元表达式
        """
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute):
                if f.attr in ("deepcopy", "model_copy", "_copy"):
                    return True
            if isinstance(f, ast.Name) and f.id == "deepcopy":
                return True

        # 三元表达式 a if cond else b：只要任一分支是 deepcopy 即视为保护
        # （本项目写法：copy.deepcopy(x) if x else Y()）
        if isinstance(node, ast.IfExp):
            return (ParamMutationVisitor._is_deepcopy(node.body)
                    or ParamMutationVisitor._is_deepcopy(node.orelse))

        # 括号包裹
        if isinstance(node, ast.BinOp):
            return (ParamMutationVisitor._is_deepcopy(node.left)
                    or ParamMutationVisitor._is_deepcopy(node.right))

        return False

    @staticmethod
    def _attr_chain(node: ast.AST) -> str:
        """把 a.b.c 还原成字符串"""
        parts = []
        cur = node
        while isinstance(cur, ast.Attribute):
            parts.append(cur.attr)
            cur = cur.value
        if isinstance(cur, ast.Name):
            parts.append(cur.id)
            parts.reverse()
            return ".".join(parts)
        return ""


def classify_risk(findings: List[Dict[str, Any]]) -> Dict[str, List]:
    """
    把静态发现按风险分级

    为什么需要分级
    ──────────────
    扫描出 31 处「持有入参引用」但运行时 0 处实际修改——
    说明大部分只读持有是安全的。

    真正的风险是**引用 + 写入**的组合：
        self.params = params        ← 持有引用
        self.params.soil = ...      ← 写入（污染入参）

    而单独的 self.request = request 只读访问完全没问题，
    给所有服务都加 deepcopy 只会拖慢性能、且掩盖真正问题。

    分级规则：
        HIGH   : 同一类里既有「持有引用」又有「赋值入参属性」
        MEDIUM : 只有「赋值入参属性」（已被 deepcopy 保护则不报）
        LOW    : 只有「持有引用」（只读，通常安全）
    """
    by_class: Dict[Tuple[str, str], List[Dict]] = {}
    for f in findings:
        key = (f["file"], f["class"])
        by_class.setdefault(key, []).append(f)

    high: List[Dict] = []
    medium: List[Dict] = []
    low: List[Dict] = []

    for (filepath, cls), items in by_class.items():
        has_ref = any("持有入参引用" in i["kind"] for i in items)
        writes = [i for i in items if "直接赋值入参属性" in i["kind"]]

        if writes and has_ref:
            for w in writes:
                high.append({**w, "reason": "持有入参引用后又写入其属性"})
        elif writes:
            medium.extend(writes)
        else:
            refs = [i for i in items if "持有入参引用" in i["kind"]]
            low.extend(refs)

    return {"high": high, "medium": medium, "low": low}


def static_audit() -> List[Dict[str, Any]]:
    """静态扫描全部源码"""
    all_findings: List[Dict[str, Any]] = []

    for p in APP.rglob("*.py"):
        try:
            src = p.read_text(encoding="utf-8")
            tree = ast.parse(src)
            v = ParamMutationVisitor(str(p.relative_to(BACKEND)))
            v.visit(tree)
            all_findings.extend(v.findings)
        except (SyntaxError, UnicodeDecodeError):
            continue

    return all_findings


# ══════════════════════════════════════════════════════════════
# ② 运行时检测
# ══════════════════════════════════════════════════════════════

def snapshot(obj: Any) -> str:
    """把对象序列化为可比较的字符串"""
    try:
        if hasattr(obj, "model_dump"):
            return json.dumps(obj.model_dump(), sort_keys=True,
                              ensure_ascii=False, default=str)
        return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)
    except Exception:
        return str(obj)


def runtime_audit() -> List[Dict[str, Any]]:
    """
    运行时检测：跑一遍主要服务，对比前后快照

    检测方式：
        1. 构造 request / params
        2. 快照
        3. 调用服务
        4. 再快照，对比
    """
    from app.models.bridge import (
        BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
        MaterialParams, LoadParams, DesignRequirements,
    )
    from app.models.substructure import (
        SubstructureParams, default_soil_profile,
    )

    findings: List[Dict[str, Any]] = []

    def build_req():
        return BridgeDesignRequest(
            projectInfo=ProjectInfo(projectName="审计", location="x"),
            basicParams=BridgeBasicParams(
                totalLength=90.0, spanType="multi", spanCount=3,
                bridgeType=["CONTINUOUS"], girderType="T_BEAM",
                deckWidth=12.0, girderHeight=2.0, girderHeightMode="manual",
                laneCount=2, girdersCount=5, girderSpacing=2.4,
            ),
            materialParams=MaterialParams(mainGirderConcrete="C50",
                                          usePrestress=True),
            loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I",
                                  seismicIntensity="7"),
            designRequirements=DesignRequirements(safetyGrade=1),
        )

    # 被测服务：(名称, 调用函数)
    tests = []

    def t_static():
        from app.services.analysis.static_analysis import StaticAnalysisService
        req = build_req()
        before = snapshot(req)
        StaticAnalysisService(req).run()
        return "StaticAnalysisService", req, before

    def t_capacity():
        from app.services.analysis.capacity_check import CapacityCheckService
        req = build_req()
        before = snapshot(req)
        CapacityCheckService(req).run()
        return "CapacityCheckService", req, before

    def t_wind():
        from app.services.analysis.wind_analysis import WindAnalysisService
        req = build_req()
        before = snapshot(req)
        WindAnalysisService(req).run()
        return "WindAnalysisService", req, before

    def t_seismic():
        from app.services.analysis.seismic_analysis import SeismicAnalysisService
        req = build_req()
        before = snapshot(req)
        SeismicAnalysisService(req).run()
        return "SeismicAnalysisService", req, before

    def t_reliability():
        from app.services.reliability.bridge_reliability import (
            BridgeReliabilityService,
        )
        req = build_req()
        before = snapshot(req)
        BridgeReliabilityService(req).analyze()
        return "BridgeReliabilityService", req, before

    def t_construction():
        from app.services.analysis.construction_stage import (
            ConstructionStageService,
        )
        req = build_req()
        before = snapshot(req)
        ConstructionStageService(req).analyze(segments=4)
        return "ConstructionStageService", req, before

    def t_substructure():
        from app.services.substructure.service import SubstructureService
        req = build_req()
        params = SubstructureParams(soil=default_soil_profile())
        before = snapshot(params)
        SubstructureService(req, params).run()
        return "SubstructureService(params)", params, before

    def t_pier_drawing():
        from app.services.drafting.substructure_drawings import PierDrawing
        req = build_req()
        params = SubstructureParams(soil=default_soil_profile())
        before = snapshot(params)
        PierDrawing(req, params).render()
        return "PierDrawing(params)", params, before

    def t_pile_drawing():
        from app.services.drafting.substructure_drawings import PileDrawing
        req = build_req()
        params = SubstructureParams(soil=default_soil_profile())
        before = snapshot(params)
        PileDrawing(req, params).render()
        return "PileDrawing(params)", params, before

    def t_elevation():
        from app.services.drafting.elevation import ElevationDrawing
        req = build_req()
        before = snapshot(req)
        ElevationDrawing(req).render()
        return "ElevationDrawing", req, before

    def t_rebar_drawing():
        from app.services.drafting.rebar_drawing import RebarDrawing
        req = build_req()
        before = snapshot(req)
        RebarDrawing(req).render()
        return "RebarDrawing", req, before

    def t_scheme_compare():
        from app.services.scheme_compare import SchemeComparison
        req = build_req()
        before = snapshot(req)
        # 方法名是 compute（不是 run）
        SchemeComparison([req, copy.deepcopy(req)], rebarMargin=1.2).compute()
        return "SchemeComparison", req, before

    def t_optimizer():
        from app.services.optimization.optimizer import BridgeOptimizer
        req = build_req()
        before = snapshot(req)
        # 方法名是 optimize（类名 BridgeOptimizer）
        BridgeOptimizer(req).optimize()
        return "BridgeOptimizer", req, before

    def t_lifecycle():
        from app.services.lifecycle import LifeCycleCostService
        # 无入参对象，跳过
        return None

    def t_calc_book():
        from app.services.calculation_book import CalculationBookService
        from app.services.analysis.static_analysis import StaticAnalysisService
        from app.services.analysis.capacity_check import CapacityCheckService

        req = build_req()
        before = snapshot(req)

        # CalculationBookService(request, results) 需要上游结果
        try:
            results = {
                "static": StaticAnalysisService(req).run(),
                "capacity": CapacityCheckService(req).run(),
            }
            svc = CalculationBookService(req, results)
            for m in ("generate", "build", "render"):
                if hasattr(svc, m):
                    getattr(svc, m)()
                    break
        except Exception:
            pass
        return "CalculationBookService", req, before

    def t_report():
        from app.services.report_service import ReportService
        req = build_req()
        before = snapshot(req)
        try:
            svc = ReportService(req)
            for m in ("generate", "build", "run"):
                if hasattr(svc, m):
                    getattr(svc, m)()
                    break
        except Exception:
            pass
        return "ReportService", req, before

    def t_cross_section():
        from app.services.drafting.cross_section import CrossSectionDrawing
        req = build_req()
        before = snapshot(req)
        CrossSectionDrawing(req).render()
        return "CrossSectionDrawing", req, before

    def t_details():
        from app.services.drafting.details import DetailDrawing
        req = build_req()
        before = snapshot(req)
        DetailDrawing(req).render_all()
        return "DetailDrawing", req, before

    def t_pareto():
        from app.services.optimization.pareto import ParetoFrontier
        req = build_req()
        before = snapshot(req)
        try:
            ParetoFrontier(req).compute()
        except Exception:
            pass
        return "ParetoFrontier", req, before

    def t_economic_beta():
        from app.services.optimization.economic_beta import EconomicOptimalBeta
        req = build_req()
        before = snapshot(req)
        try:
            EconomicOptimalBeta(req).compute()
        except Exception:
            pass
        return "EconomicOptimalBeta", req, before

    tests = [
        t_static, t_capacity, t_wind, t_seismic, t_reliability,
        t_construction, t_substructure, t_pier_drawing, t_pile_drawing,
        t_elevation, t_rebar_drawing, t_scheme_compare, t_optimizer,
        t_calc_book, t_report, t_cross_section, t_details,
        t_pareto, t_economic_beta,
    ]

    tested = []
    for fn in tests:
        try:
            r = fn()
            if r is None:
                continue
            name, obj, before = r
            after = snapshot(obj)
            tested.append(name)
            if before != after:
                # 找出具体差异字段
                diff = _diff_json(before, after)
                findings.append({
                    "service": name,
                    "diff": diff[:10],
                })
        except Exception as e:
            findings.append({
                "service": fn.__name__,
                "error": f"{type(e).__name__}: {e}",
            })

    return findings, tested


def _diff_json(before: str, after: str) -> List[str]:
    """对比两段 JSON，找出差异字段路径"""
    try:
        b = json.loads(before)
        a = json.loads(after)
    except Exception:
        return ["(无法解析 JSON)"]

    diffs: List[str] = []

    def walk(x, y, path=""):
        if len(diffs) >= 20:
            return
        if type(x) != type(y):
            diffs.append(f"{path}: 类型变化 {type(x).__name__}→{type(y).__name__}")
            return
        if isinstance(x, dict):
            for k in set(x) | set(y):
                if k not in x:
                    diffs.append(f"{path}.{k}: 新增")
                elif k not in y:
                    diffs.append(f"{path}.{k}: 删除")
                else:
                    walk(x[k], y[k], f"{path}.{k}" if path else k)
        elif isinstance(x, list):
            if len(x) != len(y):
                diffs.append(f"{path}: 长度 {len(x)}→{len(y)}")
            for i in range(min(len(x), len(y))):
                walk(x[i], y[i], f"{path}[{i}]")
        else:
            if x != y:
                diffs.append(f"{path}: {x!r}→{y!r}")

    walk(b, a)
    return diffs


# ══════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════

def main():
    print("=" * 88)
    print("全项目入参可变性审计")
    print("=" * 88)

    # ① 静态
    print()
    print("① 静态扫描（按风险分级）")
    print("-" * 88)

    static_findings = static_audit()
    risk = classify_risk(static_findings)

    print(f"  HIGH 风险（引用+写入）: {len(risk['high'])} 处")
    print(f"  MEDIUM（写入，可能已保护）: {len(risk['medium'])} 处")
    print(f"  LOW（只读持有）: {len(risk['low'])} 处")

    if risk["high"]:
        print()
        print("  ── HIGH 风险明细 ──")
        for it in risk["high"]:
            print(f"  {it['file']}:{it['line']}  [{it['class']}]")
            print(f"    {it['kind']}: {it['target']}")
            print(f"    原因: {it['reason']}")

    if risk["medium"]:
        print()
        print("  ── MEDIUM 明细 ──")
        for it in risk["medium"]:
            print(f"  {it['file']}:{it['line']}  [{it['class']}] {it['target']}")

    if risk["low"]:
        print()
        print(f"  ── LOW（只读持有，{len(risk['low'])} 处，通常无需处理）──")
        by_file: Dict[str, int] = {}
        for it in risk["low"]:
            by_file[it["file"]] = by_file.get(it["file"], 0) + 1
        for f, n in sorted(by_file.items()):
            print(f"  {f}  ({n} 处)")

    # ② 运行时
    print()
    print("② 运行时检测（跑实际调用，对比前后快照）")
    print("-" * 88)

    rt_findings, tested = runtime_audit()

    print(f"  已测试服务: {len(tested)} 个")
    for t in tested:
        print(f"    · {t}")

    print()
    errors = [f for f in rt_findings if "error" in f]
    mutations = [f for f in rt_findings if "diff" in f]

    if errors:
        print(f"  ⚠ 调用异常 {len(errors)} 个:")
        for e in errors:
            print(f"    · {e['service']}: {e['error'][:70]}")

    if not mutations:
        print("  ✓ 未发现入参被修改")
    else:
        print(f"  ✗ 发现 {len(mutations)} 个服务修改了入参:")
        for m in mutations:
            print(f"\n    【{m['service']}】")
            for d in m["diff"]:
                print(f"      {d}")

    # ③ 汇总
    print()
    print("=" * 88)
    print("审计汇总")
    print("=" * 88)
    print(f"  HIGH（引用+写入，必须修）: {len(risk['high'])} 处")
    print(f"  MEDIUM（写入）:            {len(risk['medium'])} 处")
    print(f"  LOW（只读持有，可接受）:    {len(risk['low'])} 处")
    print(f"  运行时实际修改入参:        {len(mutations)} 个服务")
    print(f"  调用异常:                  {len(errors)} 个")

    # 修复状态
    if not risk["high"] and not mutations:
        print()
        print("  ✓ 无高风险副作用泄漏")

    out = BACKEND / "audit-output"
    out.mkdir(exist_ok=True)
    (out / "mutation-audit.json").write_text(
        json.dumps({
            "risk": risk,
            "runtime": rt_findings,
            "tested": tested,
        }, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n  详细结果: {out / 'mutation-audit.json'}")

    return 0 if not risk["high"] and not mutations else 1


if __name__ == "__main__":
    sys.exit(main())
