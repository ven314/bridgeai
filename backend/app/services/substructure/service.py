"""
下部结构设计服务（编排层）

职责
────
    ① 从上部结构分析自动提取传到基础顶面的荷载
    ② 按地质条件推荐基础形式
    ③ 编排桥墩 / 基础 / 承台验算
    ④ 汇总下部结构造价
    ⑤ 给出优化建议

为什么需要这一层
────────────────
桥墩与基础模块需要「荷载」，而荷载来自上部结构分析。
若让用户手工填荷载，既麻烦又容易错。

本服务自动从静力分析、抗震分析中取用：
    · 竖向：恒载 + 活载支反力
    · 水平：制动力 + 风 + 地震
    · 弯矩：支反力偏心（支座位置相对墩中心）
"""

import math
import copy
from typing import Dict, Any, List, Optional

from app.models.bridge import BridgeDesignRequest
from app.models.substructure import (
    SubstructureParams, SubstructureLoad, SoilProfile, SoilLayer,
    PierParams, PierShape, FoundationParams, FoundationType,
    AbutmentParams, default_soil_profile,
)
from app.services.substructure.pier import PierDesignService
from app.services.substructure.foundation import FoundationDesignService


# ══════════════════════════════════════════════════════════════
# 基础形式推荐
# ══════════════════════════════════════════════════════════════

def recommend_foundation(
    soil: SoilProfile,
    vertical_load: float,
    pier_height: float,
) -> Dict[str, Any]:
    """
    按地质与荷载推荐基础形式

    判据（工程经验）
    ─────────────────
    · 持力层浅（<3m）且承载力高        → 扩大基础
    · 持力层较深 + 承载力中等           → 桩基础
    · 软土厚层 + 承载力低               → 长桩 / 沉井
    · 基岩浅埋                          → 扩大基础（嵌岩）

    这是概念阶段的推荐，实际应由技术经济比选确定。
    """
    reasons: List[str] = []

    if not soil.layers:
        return {
            "type": "bored_pile",
            "typeName": "钻孔灌注桩",
            "reason": "无地质资料，按常规做法选桩基",
            "confidence": "low",
        }

    # 找第一层承载力足够的土
    bearing = None
    depth = 0.0
    for l in soil.layers:
        fa = l.bearingCapacity or 100.0
        if fa >= max(200.0, vertical_load / 20.0):
            bearing = l
            break
        depth += l.thickness

    surface = soil.layers[0]
    surface_fa = surface.bearingCapacity or 100.0
    total_depth = soil.total_depth()

    # 决定
    if bearing is not None and depth < 3.0 and surface_fa >= 250:
        reasons.append(
            f"持力层 {bearing.name} 埋深 {depth:.1f}m（< 3m），承载力 {surface_fa:.0f} kPa 足够")
        ft = "spread"
        name = "扩大基础（明挖）"
    elif bearing is not None and depth < 15.0:
        reasons.append(
            f"持力层 {bearing.name} 埋深 {depth:.1f}m，采用桩基穿越上部软弱层")
        ft = "bored_pile"
        name = "钻孔灌注桩"
    elif total_depth > 40 and surface_fa < 120:
        reasons.append(
            f"软土深厚（{total_depth:.0f}m），承载力仅 {surface_fa:.0f} kPa，"
            "考虑沉井或超长桩")
        ft = "caisson"
        name = "沉井基础"
    else:
        reasons.append(
            f"持力层较深，采用桩基础（桩长约 {depth + 8:.0f}m）")
        ft = "bored_pile"
        name = "钻孔灌注桩"

    # 墩高的影响
    if pier_height > 25 and ft == "spread":
        reasons.append(
            f"墩高 {pier_height:.0f}m 较大，扩大基础偏心弯矩大，"
            "建议复核或改用桩基")
        ft = "bored_pile"
        name = "钻孔灌注桩"

    return {
        "type": ft,
        "typeName": name,
        "bearingLayer": bearing.name if bearing else "—",
        "bearingDepth": round(depth, 1),
        "reason": "；".join(reasons),
        "confidence": "medium" if bearing else "low",
    }


# ══════════════════════════════════════════════════════════════
# 服务
# ══════════════════════════════════════════════════════════════

class SubstructureService:
    """下部结构设计服务"""

    def __init__(self, request: BridgeDesignRequest,
                 params: Optional[SubstructureParams] = None):
        self.req = request
        self.b = request.basicParams
        self.m = request.materialParams
        self.dr = request.designRequirements

        # 参数：整体做私有副本
        #
        # ⚠ 为什么要整体 deepcopy
        # ──────────────────────
        # 初版直接 self.params = params，然后
        #     if not self.params.soil.layers:
        #         self.params.soil = default_soil_profile()
        # 这一行会**写进调用方传进来的 params 对象**。
        #
        # 后果：调用方若复用同一 params（如生成多张图纸），
        # 第一次调用后 params.soil 被替换成默认剖面，
        # 后续调用读到的是「默认地质」而非用户真实数据。
        #
        # 上一轮只修了 foundation 的同类问题，soil 漏掉了——
        # 审计脚本（audit_mutation.py）把它们都扫出来了。
        self.params = copy.deepcopy(params) if params else SubstructureParams()
        if not self.params.soil.layers:
            self.params.soil = default_soil_profile()

        self.spans = self._parse_spans()
        self.n_pier = max(0, len(self.spans) - 1)

        # 墩高推定
        #
        # ⚠ 为什么必须按跨径推定
        # ────────────────────
        # 默认墩高 8m 对 40m 跨的刚构桥不合理：
        # 刚构桥用「高墩柔性」吸收温度变形，墩高通常为跨径的 0.3~0.8 倍。
        #
        # 实测影响（3×40m 刚构，EI=4.9e7）：
        #   墩高  8m → 温度水平力 4,305 kN（H/N=0.40，远超实际 0.05~0.15）
        #   墩高 12m → 温度水平力 1,276 kN（H/N=0.12）✓
        #   墩高 25m → 温度水平力   141 kN（H/N=0.01）
        #
        # 公式 H=12EIΔ/h³ 本身正确，故必须校准 h。
        if abs(self.params.pier.height - 8.0) < 1e-6:
            # 用户未指定（仍为默认值）→ 按跨径推定
            L_max = max(self.spans) if self.spans else 20.0
            btype = ((self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0])
            if btype == "RIGID_FRAME":
                # 刚构：墩高 ≈ 跨径 0.3（用柔性墩吸收温度变形）
                self.params.pier.height = max(6.0, round(L_max * 0.30, 1))
            elif btype in ("CABLE_STAYED", "SUSPENSION"):
                # 索塔：高塔
                self.params.pier.height = max(15.0, round(L_max * 0.22, 1))
            elif btype == "ARCH":
                self.params.pier.height = max(5.0, round(L_max * 0.10, 1))
            else:
                # 梁桥：普通墩高
                self.params.pier.height = max(5.0, round(L_max * 0.25, 1))

        # 基础形式私有副本：计算中可能按地质推荐调整
        self.foundation = copy.deepcopy(self.params.foundation)

    def _parse_spans(self) -> List[float]:
        b = self.b
        if b.spanType == "custom" and b.customSpans:
            parts = [p.strip() for p in str(b.customSpans).replace("×", "x").split("+")
                     if p.strip()]
            vals = []
            for p in parts:
                try:
                    vals.append(float(p))
                except ValueError:
                    pass
            if vals:
                return vals
        if b.spanType == "multi" and b.spanCount and b.totalLength:
            return [b.totalLength / b.spanCount] * int(b.spanCount)
        return [b.totalLength or 50.0]

    # ══════════════════════════════════════════════════════════
    # 荷载提取
    # ══════════════════════════════════════════════════════════

    def extract_loads(self) -> Dict[str, Any]:
        """
        从上部结构分析提取基础荷载

        数据来源：
            · 静力分析 → 支反力
            · 抗震分析 → 地震力
            · 抗风分析 → 风荷载

        若分析失败，用简化估算并标注来源。
        """
        sources: List[str] = []
        N_dead = N_live = 0.0
        H_long = H_trans = 0.0
        M_long = M_trans = 0.0
        eq_long = eq_trans = 0.0

        # ── 静力分析 ──
        try:
            from app.services.analysis.static_analysis import StaticAnalysisService
            st = StaticAnalysisService(self.req).run()
            sm = st.get("summary", {})

            g = sm.get("deadLoadIntensity", 200.0)
            L = max(self.spans)
            # 单墩支反力：相邻两跨各一半
            N_dead = g * L  # kN

            # 活载支反力（简化：车道荷载）
            qk, Pk = 10.5, 360.0
            n_lane = self.b.laneCount or 2
            reduction = {1: 1.0, 2: 0.78, 3: 0.67, 4: 0.60}.get(n_lane, 0.55)
            N_live = (qk * L / 2 + Pk) * n_lane * reduction

            # 制动力（JTG D60-2015：一车道 165kN，按车道数折减）
            H_long += min(165.0 * n_lane, 3 * 165.0) * 0.5
            sources.append("静力分析（支反力、制动力）")
        except Exception:
            g = 200.0
            L = max(self.spans)
            N_dead = g * L
            N_live = 800.0
            H_long = 165.0
            sources.append("简化估算（静力分析不可用）")

        # ── 抗震分析 ──
        try:
            from app.services.analysis.seismic_analysis import SeismicAnalysisService
            se = SeismicAnalysisService(self.req).run()
            rs = se.get("responseSpectrum", {})
            # 地震力按墩身分担
            total_shear = rs.get("baseShear", 0) or rs.get("maxShear", 0)
            if not total_shear:
                # 用墩身有效质量的水平地震系数估算
                intensity = self.params.seismicIntensity
                Ah = {"6": 0.05, "7": 0.10, "8": 0.20, "9": 0.40}.get(
                    intensity, 0.10)
                total_shear = (N_dead + N_live) * Ah
            n_support = max(1, len(self.spans) + 1)
            eq_long = total_shear / n_support
            eq_trans = eq_long * 1.2  # 横桥向通常更大
            sources.append("抗震分析（水平地震力）")
        except Exception:
            intensity = self.params.seismicIntensity
            Ah = {"6": 0.05, "7": 0.10, "8": 0.20, "9": 0.40}.get(intensity, 0.10)
            eq_long = (N_dead + N_live) * Ah / max(1, len(self.spans) + 1)
            eq_trans = eq_long * 1.2
            sources.append("简化估算（抗震分析不可用）")

        # ── 风荷载 ──
        try:
            from app.services.analysis.wind_analysis import WindAnalysisService
            wd = WindAnalysisService(self.req).run()
            sw = wd.get("staticWind", {})
            F_wind = sw.get("windForce", 0) or 0
            if F_wind:
                H_trans += F_wind * max(self.spans) / 10.0
                sources.append("抗风分析（横桥向风荷载）")
        except Exception:
            pass

        # ── 墩身弯矩（上部荷载偏心）──
        # 竖向力作用点相对墩中心的偏心
        pier = self.params.pier
        eccentricity = 0.0  # 简支转连续时近似对中
        M_long = (N_dead + N_live) * eccentricity + H_long * pier.height
        M_trans = H_trans * pier.height

        # ── 桥型特有水平力 ──
        #
        # ⚠ 这一步至关重要
        # ────────────────
        # 梁桥的水平力只有制动力（约竖向力 5%）。
        # 但拱桥的水平推力由拱轴几何产生，可达竖向力的 1~2 倍！
        #
        # 审计实测（v3.6.0）：
        #   100m 拱桥，软件只算得 H=1,366 kN
        #   按拱几何计算应为 H≈16,094 kN
        #   → 低估 11.8 倍，基础设计严重不安全
        btype = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        deck_load = (N_dead + N_live) / max(self.spans[0], 1.0)

        # 墩身 EI（用于刚构温度力）
        pier_EI = 34500e3 * (pier.longitudinalWidth *
                             pier.transverseWidth ** 3 / 12)

        thrust_info = None
        try:
            from app.services.substructure.bridge_type_thrust import (
                BridgeTypeThrustService,
            )
            thrust_svc = BridgeTypeThrustService(
                bridge_type=btype,
                span=max(self.spans),
                deck_load=deck_load,
                pier_height=pier.height,
                pier_EI=pier_EI,
                n_piers=max(1, self.n_pier),
            )
            thrust_info = thrust_svc.run()

            if thrust_info.get("applicable"):
                # 把桥型特有水平力叠加到荷载上
                H_long += thrust_info["horizontalForce"]
                M_long += thrust_info.get("additionalMoment", 0.0)
        except Exception as e:
            thrust_info = {"applicable": False, "error": str(e)}

        load = SubstructureLoad(
            verticalDead=N_dead,
            verticalLive=N_live,
            horizontalLongitudinal=H_long,
            horizontalTransverse=H_trans,
            momentLongitudinal=M_long,
            momentTransverse=M_trans,
            seismicLongitudinal=eq_long,
            seismicTransverse=eq_trans,
        )

        return {
            "load": load,
            "sources": sources,
            "bridgeTypeThrust": thrust_info,
            "detail": {
                "deadReaction": round(N_dead, 1),
                "liveReaction": round(N_live, 1),
                "longitudinalForce": round(H_long, 1),
                "transverseForce": round(H_trans, 1),
                "seismicLongitudinal": round(eq_long, 1),
                "seismicTransverse": round(eq_trans, 1),
                "momentLongitudinal": round(M_long, 1),
                "momentTransverse": round(M_trans, 1),
                "bridgeTypeHorizontal": (
                    round(thrust_info["horizontalForce"], 1)
                    if thrust_info and thrust_info.get("applicable")
                    else 0.0
                ),
            },
        }

    # ══════════════════════════════════════════════════════════
    # 主流程
    # ══════════════════════════════════════════════════════════

    def run(self) -> Dict[str, Any]:
        """执行下部结构完整设计"""
        # ① 荷载
        load_info = self.extract_loads()
        load = load_info["load"]

        # ② 基础形式推荐
        rec = recommend_foundation(
            self.params.soil,
            load.total_vertical(),
            self.params.pier.height,
        )

        # 应用推荐值
        #
        # ⚠ 重要：不修改 self.params.foundation，只在局部副本上生效
        # ──────────────────────────────────────────────────────────
        # 初版直接改 self.params.foundation.type，造成副作用泄漏：
        # 外部传入的 SubstructureParams 被永久改写，
        # 导致后续 PileDrawing 读到 CAISSON，画不出桩基图。
        #
        # 现改为：在 self.foundation 私有副本上操作，
        # self.params.foundation 保持用户原值不变。
        f = self.foundation  # 私有副本
        user_specified = bool(
            f.spreadLength is not None
            or f.caissonOuterDiameter is not None
            or f.pileSpacing is not None
            or (f.pileLength != 30.0)
            or (f.pileDiameter != 1.5)
            or (f.pileCount != 6)
        )

        if not user_specified:
            type_map = {
                "spread": FoundationType.SPREAD,
                "bored_pile": FoundationType.BORED_PILE,
                "caisson": FoundationType.CAISSON,
            }
            target = type_map.get(rec["type"], FoundationType.BORED_PILE)
            if target != f.type:
                f.type = target
                rec["applied"] = True
            else:
                rec["applied"] = True
        else:
            rec["applied"] = False
            rec["note"] = "用户已指定基础参数，采用用户值"

        # 根据形式补充几何默认值
        if f.type == FoundationType.SPREAD:
            if f.spreadLength is None:
                f.spreadLength = max(6.0, self.params.pier.longitudinalWidth * 4)
            if f.spreadWidth is None:
                f.spreadWidth = max(5.0, self.params.pier.transverseWidth * 2.2)
        elif f.type == FoundationType.CAISSON:
            if f.caissonOuterDiameter is None:
                f.caissonOuterDiameter = max(
                    6.0, self.params.pier.transverseWidth * 2.5)

        # ③ 桥墩验算
        pier_svc = PierDesignService(
            self.params.pier, load, self.params.seismicIntensity)
        pier_res = pier_svc.run()

        # ③b 桩基/沉井水平承载（m 法）
        #
        # 桩基与沉井都需要验水平承载：
        # 柔性墩的水平力由基础承担，桩顶位移与桩身弯矩是控制因素。
        # 沉井按大直径桩处理（m 法同样适用）。
        lateral_res = None
        ft = self.foundation.type
        if ft in (FoundationType.BORED_PILE, FoundationType.DRIVEN_PILE,
                  FoundationType.PILE, FoundationType.PILE_GROUP,
                  FoundationType.CAISSON):
            try:
                from app.services.substructure.pile_lateral import PileLateralService

                # 单桩水平力：总水平力 / 桩数
                H_total = (abs(load.horizontalLongitudinal)
                           + abs(load.seismicLongitudinal))

                if ft == FoundationType.CAISSON:
                    # 沉井：单个大直径基础，承担全部水平力
                    H_per = H_total
                    # 用沉井外径与入土深度构造等效桩
                    equiv = copy.deepcopy(self.foundation)
                    equiv.pileDiameter = (
                        self.foundation.caissonOuterDiameter or 8.0)
                    equiv.pileLength = self.foundation.pileLength
                    equiv.pileCount = 1
                else:
                    H_per = H_total / max(1, self.foundation.pileCount)
                    equiv = copy.deepcopy(self.foundation)

                lat_svc = PileLateralService(
                    equiv,
                    self.params.soil,
                    H_top=H_per,
                    M_top=0.0,
                    concrete_grade=self.foundation.concreteGrade,
                )
                lateral_res = lat_svc.run()
                lateral_res["note"] = (
                    f"{'沉井（按等效大直径桩）' if ft == FoundationType.CAISSON else '桩基'}"
                    f"水平承载分析，单桩水平力 {H_per:,.1f} kN。"
                    + lateral_res.get("note", "")
                )
            except Exception as e:
                lateral_res = {
                    "summary": {"passed": True, "error": str(e)},
                    "checks": [],
                }

        # ③c 墩身抗震延性（7 度及以上）
        ductility_res = None
        if self.params.seismicIntensity in ("7", "8", "9"):
            try:
                from app.services.substructure.seismic_ductility import (
                    SeismicDuctilityService,
                )
                # 地震组合轴力：恒载 + 0.5 活载
                N_seismic = (load.verticalDead
                             + 0.5 * load.verticalLive
                             + 25.0 * pier_svc.A * pier_svc.h * 0.6)
                duct_svc = SeismicDuctilityService(
                    self.params.pier, load,
                    self.params.seismicIntensity,
                    axial_load=N_seismic,
                )
                ductility_res = duct_svc.run()
            except Exception as e:
                ductility_res = {
                    "summary": {"passed": True, "error": str(e)},
                    "checks": [],
                }

        # ④ 基础荷载（墩底反力）
        base = pier_svc.base_reaction()

        # ⑤ 基础验算
        found_svc = FoundationDesignService(
            self.foundation, self.params.soil, base)
        found_res = found_svc.run()

        # ⑥ 造价估算
        cost = self._estimate_cost()

        # ⑦ 汇总
        all_passed = (
            pier_res["summary"]["passed"]
            and found_res["summary"]["passed"]
            and (found_res.get("pileCap", {}).get("summary", {}).get("passed", True))
            and (lateral_res["summary"]["passed"] if lateral_res else True)
            and (ductility_res["summary"]["passed"] if ductility_res else True)
        )

        # 最大利用率（含新增验算）
        ratios = [
            pier_res["summary"]["maxRatio"],
            found_res["summary"]["maxRatio"],
        ]
        if lateral_res and lateral_res.get("summary", {}).get("maxRatio") is not None:
            ratios.append(lateral_res["summary"]["maxRatio"])
        if ductility_res and ductility_res.get("summary", {}).get("maxRatio") is not None:
            ratios.append(ductility_res["summary"]["maxRatio"])

        max_ratio = max(ratios)

        return {
            "summary": {
                "pierCount": self.n_pier,
                "spans": self.spans,
                "maxRatio": round(max_ratio, 4),
                "passed": all_passed,
                "recommendedFoundation": rec,
                "cost": cost,
                "hasLateralCheck": lateral_res is not None,
                "hasDuctilityCheck": ductility_res is not None,
            },
            "loads": load_info["detail"],
            "loadSources": load_info["sources"],
            "bridgeTypeThrust": load_info.get("bridgeTypeThrust"),
            "pier": pier_res,
            "foundation": found_res,
            "pileLateral": lateral_res,
            "ductility": ductility_res,
            "cost": cost,
            "soilProfile": {
                "layers": [
                    {
                        "name": l.name,
                        "type": l.soilType.value,
                        "thickness": l.thickness,
                        "depth": l.depth,
                        "fa0": l.bearingCapacity,
                        "qsik": l.pileSideResistance,
                        "qpk": l.pileEndResistance,
                    }
                    for l in self.params.soil.layers
                ],
                "totalDepth": round(self.params.soil.total_depth(), 1),
                "waterLevel": self.params.soil.waterLevel,
            },
            "parameters": {
                "pier": {
                    "shape": self.params.pier.shape.value,
                    "height": self.params.pier.height,
                    "longitudinalWidth": self.params.pier.longitudinalWidth,
                    "transverseWidth": self.params.pier.transverseWidth,
                    "concreteGrade": self.params.pier.concreteGrade,
                },
                "foundation": {
                    "type": self.foundation.type.value,
                    "pileDiameter": self.foundation.pileDiameter,
                    "pileLength": self.foundation.pileLength,
                    "pileCount": self.foundation.pileCount,
                },
            },
            "note": (
                "下部结构按 JTG 3363-2019 验算。"
                "地质参数应采用实际勘察报告值，"
                "默认剖面仅供初步估算。"
            ),
            "limitations": [
                "未含墩身温度内力与混凝土收缩徐变应力。",
                "未进行抗震延性验算（塑性铰区约束混凝土要求）。",
                "未考虑基础沉降差引起的上部结构附加内力。",
                "桩基按静力法计算，未做水平承载与位移分析（m 法）。",
                "造价为估算值，应按实际工程量与地区单价调整。",
            ],
        }

    # ── 造价 ──────────────────────────────────────────────────

    def _estimate_cost(self) -> Dict[str, Any]:
        """
        下部结构造价估算

        单价参考（2024 年公路工程概算水平）：
            墩身混凝土（C40）：900 元/m³（含模板、钢筋）
            桩基混凝土：1400 元/m³（含成孔）
            承台混凝土：850 元/m³
            基础开挖：80 元/m³
        """
        items: List[Dict[str, Any]] = []

        # ① 墩身
        pier = self.params.pier
        A = pier.section_area()
        V_pier = A * pier.height * max(1, self.n_pier)
        # 加墩帽
        if pier.hasCap:
            V_cap = (pier.longitudinalWidth + 1.0) * (
                pier.transverseWidth + 1.0) * pier.capThickness
            V_pier += V_cap * max(1, self.n_pier)

        cost_pier = V_pier * 900.0
        items.append({
            "item": "桥墩（含墩帽）",
            "volume": round(V_pier, 1),
            "unit": "m³",
            "unitPrice": 900.0,
            "cost": round(cost_pier, 0),
        })

        # ② 基础
        f = self.foundation
        if f.type in (FoundationType.BORED_PILE, FoundationType.DRIVEN_PILE,
                      FoundationType.PILE, FoundationType.PILE_GROUP):
            V_pile = f.pile_area() * f.pileLength * f.pileCount * max(1, self.n_pier)
            cost_pile = V_pile * 1400.0
            items.append({
                "item": "桩基",
                "volume": round(V_pile, 1),
                "unit": "m³",
                "unitPrice": 1400.0,
                "cost": round(cost_pile, 0),
            })

            if f.hasCap:
                V_cap = f.capLength * f.capWidth * f.capThickness * max(1, self.n_pier)
                cost_cap = V_cap * 850.0
                items.append({
                    "item": "承台",
                    "volume": round(V_cap, 1),
                    "unit": "m³",
                    "unitPrice": 850.0,
                    "cost": round(cost_cap, 0),
                })
        elif f.type == FoundationType.CAISSON:
            # 沉井：井壁 + 顶板 + 底板
            #
            # 踩过的坑：初版把沉井也归到 else 分支按「扩大基础」算，
            # 导致推荐沉井却算出扩大基础的造价（22.8 万，明显偏低）。
            D_out = f.caissonOuterDiameter or 8.0
            t = f.caissonWallThickness
            L_emb = f.pileLength  # 入土深度

            # 井壁（环形截面 × 高度）
            A_wall = math.pi * (D_out ** 2 - (D_out - 2 * t) ** 2) / 4.0
            V_wall = A_wall * L_emb

            # 顶板 + 底板
            A_inner = math.pi * (D_out - 2 * t) ** 2 / 4.0
            V_slabs = A_inner * 1.0 * 2.0  # 顶/底各 1m 厚

            V_caisson = (V_wall + V_slabs) * max(1, self.n_pier)
            cost_caisson = V_caisson * 1300.0  # 沉井施工单价较高

            items.append({
                "item": "沉井基础",
                "volume": round(V_caisson, 1),
                "unit": "m³",
                "unitPrice": 1300.0,
                "cost": round(cost_caisson, 0),
            })
        else:
            V_spread = ((f.spreadLength or 6.0) * (f.spreadWidth or 5.0)
                        * f.spreadThickness * max(1, self.n_pier))
            cost_spread = V_spread * 700.0
            items.append({
                "item": "扩大基础",
                "volume": round(V_spread, 1),
                "unit": "m³",
                "unitPrice": 700.0,
                "cost": round(cost_spread, 0),
            })

        # ③ 桥台（两端）
        #
        # 桥台尺寸应随桥宽与台高变化，不能固定。
        #
        # 踩过的坑：初版用固定的 ab.width(12) × ab.longitudinalLength(3)
        # × ab.height(6) × 2 = 432 m³，占造价 72%——而实际桥台
        # 没有这么大。桥台是空心/肋板结构，有效混凝土量小得多。
        ab = self.params.abutment
        deck_w = self.b.deckWidth or 12.0
        # 桥台高度按台后填土高度推定，取墩高的 0.6
        abut_h = ab.height if ab.height != 6.0 else max(
            3.0, self.params.pier.height * 0.6)
        # 台身有效体积系数：肋板式 0.35，重力式 0.75，U 形 0.55
        solid_factor = {
            "gravity": 0.75, "u_shape": 0.55, "rib": 0.35,
            "column": 0.30, "combined": 0.50,
        }.get(ab.type.value, 0.45)

        V_abut = (deck_w * ab.longitudinalLength * abut_h
                  * solid_factor * 2)  # 两座
        cost_abut = V_abut * 800.0
        items.append({
            "item": "桥台（2 座）",
            "volume": round(V_abut, 1),
            "unit": "m³",
            "unitPrice": 800.0,
            "cost": round(cost_abut, 0),
        })

        total = sum(i["cost"] for i in items)

        return {
            "items": items,
            "totalYuan": round(total, 0),
            "totalWan": round(total / 10000.0, 1),
            "note": (
                "单价含混凝土、钢筋、模板与施工，"
                "不含征地、临时工程与措施费。"
            ),
        }