"""
边界工况扫描器

思路
────
单元测试验证「正常输入 → 正确输出」，
真实项目验证「典型输入 → 整链合理」。

但用户会输入各种不合理参数，这里系统性地扫：
    ① 极值（梁高 0.5m / 15m，跨径 5m / 800m）
    ② 缺失（只填必填项，其余留空）
    ③ 反常组合（30m 跨配 8m 高梁、1 车道配 40m 宽）
    ④ 数值陷阱（0、负数、极大、极小）

判定标准
────────
不是「能不能算」，而是「算出来的东西是否可解释」：
    · 不应崩溃（异常要捕获并给出提示）
    · 不应产生 NaN / Inf
    · 不应产生负数物理量（如负配筋面积）
    · 不应产生荒谬量级（如 30m 桥造价 1 亿）
    · 不合理输入应有 warning，而非静默给出错误结果
"""

import sys
import io
import traceback
import math
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)


# ══════════════════════════════════════════════════════════════
# 缺陷记录
# ══════════════════════════════════════════════════════════════

class Issue:
    def __init__(self, level: str, case: str, module: str, desc: str):
        self.level = level      # CRASH / NAN / NEGATIVE / ABSURD / SILENT
        self.case = case
        self.module = module
        self.desc = desc

    def __str__(self):
        icon = {
            "CRASH": "💥", "NAN": "🔢", "NEGATIVE": "➖",
            "ABSURD": "❓", "SILENT": "🔇",
        }.get(self.level, "•")
        return f"{icon} [{self.level}] {self.case} / {self.module}: {self.desc}"


ISSUES: List[Issue] = []


def issue(level: str, case: str, module: str, desc: str):
    ISSUES.append(Issue(level, case, module, desc))


def scan_numeric(obj: Any, path: str, case: str, module: str,
                 allow_negative: Tuple[str, ...] = ()) -> None:
    """
    递归扫描结果中的数值，检出 NaN / Inf / 异常量级

    负值判定需区分「物理上可为负」与「不应为负」
    ────────────────────────────────────────────
    以下为物理上合理的负值，不算缺陷：
        · 弯矩、剪力、轴力（符号取决于受拉侧约定）
        · 挠度、位移（向下/向上）
        · 收缩应变（收缩为负应变，MC90 约定）
        · 温度（低于基准）
        · 可靠指标 β（设计不满足时确实为负，这是**正确输出**）
        · 内力重分布比例（负弯矩增加时为负）
        · 应力（压/拉）
    """
    if isinstance(obj, dict):
        for k, v in obj.items():
            scan_numeric(v, f"{path}.{k}" if path else k, case, module,
                         allow_negative)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            scan_numeric(v, f"{path}[{i}]", case, module, allow_negative)
    elif isinstance(obj, float):
        if math.isnan(obj):
            issue("NAN", case, module, f"{path} = NaN")
        elif math.isinf(obj):
            issue("NAN", case, module, f"{path} = Inf")
        elif abs(obj) > 1e12:
            issue("ABSURD", case, module, f"{path} = {obj:.3e}（量级异常）")
        elif obj < 0:
            leaf = path.lower()
            # 物理上可为负的量
            ok_negative = any(t in leaf for t in (
                # 力学量与几何量（符号取决于约定）
                "moment", "shear", "force", "stress", "deflection",
                "disp", "displacement", "slope", "rotation", "reaction",
                "delta", "temperature", "curvature", "eccentricity",
                # 收缩应变（收缩为负）
                "shrink", "shrinkage", "strain", "creep",
                # 可靠指标（不满足时可为负，是正确输出）
                "beta", "pf", "probability",
                # 重分布比例
                "redistribution", "redist",
                # 差值类
                "diff", "change", "increment", "loss", "decrement",
                "reduction", "drop", "decrease",
            )) or any(t in path.lower() for t in allow_negative)
            if not ok_negative:
                issue("NEGATIVE", case, module, f"{path} = {obj:.4g}（不应为负）")


# ══════════════════════════════════════════════════════════════
# 请求构造
# ══════════════════════════════════════════════════════════════

def build(
    length: float = 30.0,
    span_type: str = "single",
    span_count: Optional[int] = None,
    btype: str = "SIMPLY_SUPPORTED",
    girder: str = "T_BEAM",
    width: float = 12.0,
    height: float = 2.0,
    lanes: int = 2,
    **kw,
) -> BridgeDesignRequest:
    bp = dict(
        totalLength=length,
        spanType=span_type,
        bridgeType=[btype],
        girderType=girder,
        deckWidth=width,
        girderHeight=height,
        girderHeightMode="manual",
        laneCount=lanes,
    )
    if span_count is not None:
        bp["spanCount"] = span_count
    bp.update(kw.get("basic", {}))

    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="边界扫描", location="×"),
        basicParams=BridgeBasicParams(**bp),
        materialParams=MaterialParams(
            mainGirderConcrete=kw.get("concrete", "C50"),
            usePrestress=kw.get("prestress", True),
        ),
        loadParams=LoadParams(
            vehicleLoadGrade=kw.get("load", "HIGHWAY_I"),
            seismicIntensity=kw.get("seismic", "7"),
        ),
        designRequirements=DesignRequirements(
            safetyGrade=kw.get("safety", 1),
            designLife=kw.get("life", 100),
        ),
    )


# ══════════════════════════════════════════════════════════════
# 扫描执行
# ══════════════════════════════════════════════════════════════

def run_case(name: str, req: BridgeDesignRequest,
             modules: Optional[List[str]] = None) -> Dict[str, Any]:
    """跑一个工况的全部模块，收集结果与异常"""
    modules = modules or ["static", "capacity", "wind", "seismic",
                          "reliability", "lifecycle", "construction", "drawing"]
    out: Dict[str, Any] = {}

    # 静力
    if "static" in modules:
        try:
            from app.services.analysis.static_analysis import StaticAnalysisService
            r = StaticAnalysisService(req).run()
            out["static"] = r
            scan_numeric(r.get("summary", {}), "", name, "static")
            g = r.get("summary", {}).get("deadLoadIntensity")
            if g is not None and (g <= 0 or g > 2000):
                issue("ABSURD", name, "static", f"恒载集度 {g:.1f} kN/m")
        except Exception as e:
            issue("CRASH", name, "static", f"{type(e).__name__}: {e}")

    # 承载力
    if "capacity" in modules:
        try:
            from app.services.analysis.capacity_check import CapacityCheckService
            c = CapacityCheckService(req)
            r = c.run()
            out["capacity"] = r
            scan_numeric(r.get("summary", {}), "", name, "capacity")
            if c.As <= 0:
                issue("NEGATIVE", name, "capacity", f"配筋面积 As = {c.As:.1f} mm²")
            rho = r.get("summary", {}).get("rebarRatio")
            if rho is not None and (rho <= 0.05 or rho > 8):
                issue("ABSURD", name, "capacity", f"配筋率 {rho:.3f}%（超出 0.05~8%）")
        except Exception as e:
            issue("CRASH", name, "capacity", f"{type(e).__name__}: {e}")

    # 抗风
    if "wind" in modules:
        try:
            from app.services.analysis.wind_analysis import WindAnalysisService
            r = WindAnalysisService(req).run()
            out["wind"] = r
            scan_numeric(r, "", name, "wind", allow_negative=("moment",))
        except Exception as e:
            issue("CRASH", name, "wind", f"{type(e).__name__}: {e}")

    # 抗震
    if "seismic" in modules:
        try:
            from app.services.analysis.seismic_analysis import SeismicAnalysisService
            r = SeismicAnalysisService(req).run()
            out["seismic"] = r
            scan_numeric(r, "", name, "seismic")
            T1 = r.get("dynamicCharacteristics", {}).get("fundamentalPeriod")
            if T1 is not None and (T1 <= 0 or T1 > 20):
                issue("ABSURD", name, "seismic", f"基本周期 {T1:.3f}s")
        except Exception as e:
            issue("CRASH", name, "seismic", f"{type(e).__name__}: {e}")

    # 可靠度
    if "reliability" in modules:
        try:
            from app.services.reliability.bridge_reliability import BridgeReliabilityService
            r = BridgeReliabilityService(req).analyze()
            out["reliability"] = r
            scan_numeric(r.get("summary", {}), "", name, "reliability")
            beta = r.get("summary", {}).get("minBeta")
            if beta is not None and (beta < -50 or beta > 100):
                issue("ABSURD", name, "reliability", f"β = {beta:.2f}")
        except Exception as e:
            issue("CRASH", name, "reliability", f"{type(e).__name__}: {e}")

    # 寿命周期
    if "lifecycle" in modules:
        try:
            from app.services.lifecycle import (
                LifeCycleCostService, reliability_to_annual_pf,
                SOCIAL_DISCOUNT_RATE,
            )
            from app.data.standards.costs import (
                BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
            )
            b = req.basicParams
            spans = ([b.totalLength / b.spanCount] * b.spanCount
                     if b.spanType == "multi" and b.spanCount
                     else [b.totalLength])
            area = (b.totalLength or 0) * (b.deckWidth or 0)
            unit = BRIDGE_TYPE_UNIT_COST.get(
                (b.bridgeType or ["SIMPLY_SUPPORTED"])[0], 0.6)
            initial = area * unit * span_cost_factor(main_span(spans))
            beta = out.get("reliability", {}).get("summary", {}).get("minBeta", 4.2)
            pf = reliability_to_annual_pf(beta, 100)
            lcc = LifeCycleCostService(
                initial_cost_wan=initial,
                design_life=100,
                discount_rate=SOCIAL_DISCOUNT_RATE,
                deck_area_m2=max(area, 1.0),
                annual_failure_prob=pf,
            ).compute()
            out["lifecycle"] = lcc
            scan_numeric(lcc.get("summary", {}), "", name, "lifecycle")
            pv = lcc.get("summary", {}).get("totalPV")
            per_m2 = lcc.get("summary", {}).get("perM2Initial")
            if per_m2 is not None and (per_m2 < 500 or per_m2 > 80000):
                issue("ABSURD", name, "lifecycle",
                      f"单位造价 {per_m2:,.0f} 元/m²")
        except Exception as e:
            issue("CRASH", name, "lifecycle", f"{type(e).__name__}: {e}")

    # 施工阶段
    if "construction" in modules:
        try:
            from app.services.analysis.construction_stage import ConstructionStageService
            r = ConstructionStageService(req).analyze(segments=4)
            out["construction"] = r
            scan_numeric(r.get("summary", {}), "", name, "construction")
            if r.get("creep"):
                scan_numeric(r["creep"].get("summary", {}), "", name, "creep")
            if r.get("prestress"):
                ps = r["prestress"]
                if ps.get("notApplicable"):
                    # 索支承结构：预应力筋模型不适用，这是正确行为
                    pass
                elif "summary" in ps:
                    scan_numeric(ps["summary"], "", name, "prestress")
                    loss = ps["summary"].get("averageLossRatio")
                    if loss is not None and (loss < 0 or loss > 60):
                        issue("ABSURD", name, "prestress", f"损失率 {loss:.1f}%")
        except Exception as e:
            issue("CRASH", name, "construction", f"{type(e).__name__}: {e}")

    # 图纸
    if "drawing" in modules:
        try:
            from app.services.drafting.elevation import ElevationDrawing
            from app.services.drafting.cross_section import CrossSectionDrawing
            from app.services.drafting.rebar_drawing import RebarDrawing
            from app.services.drafting.details import DetailDrawing

            svgs = {}
            for key, obj in (
                ("elev", ElevationDrawing(req)),
                ("cross", CrossSectionDrawing(req)),
                ("rebar", RebarDrawing(req)),
                ("details", DetailDrawing(req)),
            ):
                s = obj.render_all() if key == "details" else obj.render()
                svgs[key] = len(s)
                if len(s) < 500:
                    issue("ABSURD", name, f"drawing-{key}",
                          f"SVG 仅 {len(s)} 字符（内容过少）")
            out["drawing"] = svgs
        except Exception as e:
            issue("CRASH", name, "drawing", f"{type(e).__name__}: {e}")

    return out


# ══════════════════════════════════════════════════════════════
# 用例集
# ══════════════════════════════════════════════════════════════

CASES: List[Tuple[str, Any]] = [
    # ── ① 极值 ──
    ("极值-微型桥 5m", lambda: build(length=5, height=0.5, width=5, lanes=1)),
    ("极值-短跨 10m", lambda: build(length=10, height=0.8, width=8, lanes=1)),
    ("极值-常规 30m", lambda: build(length=30)),
    ("极值-大跨 200m", lambda: build(length=200, height=8.0, width=16, lanes=4)),
    ("极值-超大跨 800m", lambda: build(
        length=800, height=20.0, width=24, btype="CABLE_STAYED", lanes=6)),
    ("极值-薄梁 0.5m", lambda: build(length=30, height=0.5)),
    ("极值-厚梁 8m", lambda: build(length=30, height=8.0)),

    # ── ② 反常组合 ──
    ("反常-30m跨配8m高梁", lambda: build(length=30, height=8.0)),
    ("反常-200m跨配1m高梁", lambda: build(length=200, height=1.0, width=16)),
    ("反常-1车道配40m宽", lambda: build(length=40, width=40, lanes=1)),
    ("反常-6车道配6m宽", lambda: build(length=40, width=6, lanes=6)),
    ("反常-1片T梁配24m宽", lambda: build(
        length=30, width=24, lanes=6, basic={"girdersCount": 1})),
    ("反常-20片T梁配6m宽", lambda: build(
        length=30, width=6, lanes=1, basic={"girdersCount": 20})),

    # ── ③ 桥梁类型各异 ──
    ("桥型-简支T梁", lambda: build(length=30, btype="SIMPLY_SUPPORTED", girder="T_BEAM")),
    ("桥型-连续箱梁", lambda: build(
        length=90, span_type="multi", span_count=3, btype="CONTINUOUS", girder="BOX_SINGLE")),
    ("桥型-刚构", lambda: build(
        length=120, span_type="multi", span_count=3, btype="RIGID_FRAME", girder="BOX_SINGLE")),
    ("桥型-斜拉桥", lambda: build(length=400, height=3.0, btype="CABLE_STAYED", girder="BOX_SINGLE")),
    ("桥型-钢桁架", lambda: build(length=80, girder="STEEL_TRUSS", height=8.0, prestress=False)),

    # ── ④ 材料与荷载 ──
    ("材料-C30低标号", lambda: build(concrete="C30")),
    ("材料-C80高标号", lambda: build(concrete="C80")),
    ("荷载-公路II级", lambda: build(load="HIGHWAY_II")),
    ("荷载-城市A级", lambda: build(load="CITY_A")),
    ("抗震-6度", lambda: build(seismic="6")),
    ("抗震-9度", lambda: build(seismic="9")),

    # ── ⑤ 生命周期 ──
    ("寿命-50年", lambda: build(life=50)),
    ("寿命-120年", lambda: build(life=120)),
    ("安全等级-3级", lambda: build(safety=3)),
]


# ══════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════

def main():
    print("=" * 92)
    print("边界工况扫描")
    print("=" * 92)
    print(f"用例数: {len(CASES)}")
    print()

    summary = []
    for name, factory in CASES:
        print(f"--- {name} ---")
        n_before = len(ISSUES)
        try:
            req = factory()
            out = run_case(name, req)
            n_new = len(ISSUES) - n_before

            parts = []
            if "static" in out:
                g = out["static"].get("summary", {}).get("deadLoadIntensity", 0)
                parts.append(f"g={g:.0f}")
            if "capacity" in out:
                rho = out["capacity"].get("summary", {}).get("rebarRatio", 0)
                parts.append(f"ρ={rho:.2f}%")
            if "reliability" in out:
                b = out["reliability"].get("summary", {}).get("minBeta", 0)
                parts.append(f"β={b:.1f}")
            if "lifecycle" in out:
                pm = out["lifecycle"].get("summary", {}).get("perM2Initial", 0)
                parts.append(f"{pm:,.0f}元/m²")
            if "construction" in out:
                parts.append(out["construction"].get("method", "?"))

            status = "OK" if n_new == 0 else f"{n_new} 项异常"
            print(f"  {'  '.join(parts)}  →  {status}")
            summary.append((name, n_new, ", ".join(parts)))

        except Exception as e:
            issue("CRASH", name, "factory", f"{type(e).__name__}: {e}")
            print(f"  构造失败: {e}")
            summary.append((name, 1, "构造失败"))

    # ── 报告 ──
    print()
    print("=" * 92)
    print(f"缺陷汇总: {len(ISSUES)} 项")
    print("=" * 92)

    if not ISSUES:
        print("  ✓ 未发现缺陷")
    else:
        by_level: Dict[str, List[Issue]] = {}
        for it in ISSUES:
            by_level.setdefault(it.level, []).append(it)

        for level in ("CRASH", "NAN", "NEGATIVE", "ABSURD", "SILENT"):
            items = by_level.get(level, [])
            if not items:
                continue
            print()
            print(f"  【{level}】{len(items)} 项")
            for it in items[:20]:
                print(f"    {it.case} / {it.module}: {it.desc}")
            if len(items) > 20:
                print(f"    …（另 {len(items) - 20} 项）")

    # 保存
    out_dir = Path(__file__).resolve().parent / "boundary-output"
    out_dir.mkdir(exist_ok=True)
    (out_dir / "issues.json").write_text(
        json.dumps(
            [{"level": i.level, "case": i.case,
              "module": i.module, "desc": i.desc} for i in ISSUES],
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )

    print()
    print(f"  详细结果: {out_dir / 'issues.json'}")

    # 只把 CRASH / NAN / NEGATIVE 视为失败
    hard = [i for i in ISSUES if i.level in ("CRASH", "NAN", "NEGATIVE")]
    print()
    print(f"  硬化缺陷（崩溃/NaN/负值）: {len(hard)} 项")
    return 0 if not hard else 1


if __name__ == "__main__":
    sys.exit(main())
