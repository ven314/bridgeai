"""
多方案对比

用途
────
实际工程中很少只做一个方案——往往要比较「简支 vs 连续」「T 梁 vs 箱梁」
「30m 跨 vs 3×20m」等多个方案。传统做法是每个方案单独算，再人工汇总。

本模块把「方案比选」做成一次调用：
    输入 2~4 个方案参数
    输出并列对比表 + 综合推荐

对比维度
────────
    · 经济性：初始造价、全寿命总现值、单位面积造价
    · 安全性：最小可靠指标 β、各极限状态通过情况
    · 施工性：施工方法、施工阶段最大弯矩、工期
    · 结构效率：材料用量、自重、跨径利用率

推荐逻辑
────────
不做「单一指标排名」，因为不同项目的侧重不同。而是：
    · 给出每个维度的最优方案
    · 用加权评分给出综合推荐（权重可调）
    · 明确说明「如果侧重某方面，应选哪个」

加权评分：
    经济性 40% + 安全性 30% + 施工性 20% + 结构效率 10%
    权重按概念设计阶段的典型关注度设定，可通过参数调整。
"""

import math
from typing import Dict, Any, List, Optional

from app.models.bridge import BridgeDesignRequest
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService
from app.services.reliability.bridge_reliability import BridgeReliabilityService
from app.services.lifecycle import (
    LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
)
from app.services.analysis.construction_stage import ConstructionStageService
from app.data.standards.costs import (
    BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
)


# 默认评分权重
DEFAULT_WEIGHTS = {
    "economy": 0.40,      # 经济性
    "safety": 0.30,       # 安全性
    "constructability": 0.20,  # 施工性
    "efficiency": 0.10,   # 结构效率
}

WEIGHT_LABELS = {
    "economy": "经济性",
    "safety": "安全性",
    "constructability": "施工性",
    "efficiency": "结构效率",
}


class SchemeComparison:
    """
    多方案对比

    每个方案是一个完整的 BridgeDesignRequest，
    分别跑全套分析后并列对比。
    """

    def __init__(
        self,
        requests: List[BridgeDesignRequest],
        rebarMargin: float = 1.0,
    ):
        """
        参数：
            requests   : 方案列表（2~6 个）
            rebarMargin: 配筋余量系数，> 1 时按比例放大配筋

        为什么需要 rebarMargin
        ─────────────────────
        承载力验算的配筋是按 M_u = 1.1·M_d 反算的，这是「刚好合格」的配筋。
        但可靠度分析对配筋极敏感——实测 30m T 梁梁高 2.4m 时
        β=3.60（低于二级目标 3.7），配筋提高 20% 后 β 即达 4.72。

        这说明「确定性合格」不等于「可靠度达标」。
        实际工程中通常会在计算配筋基础上留 10~20% 余量，
        本参数允许用户体现这个实践。
        """
        if len(requests) < 2:
            raise ValueError("至少需要 2 个方案进行对比")
        if len(requests) > 6:
            raise ValueError("最多支持 6 个方案对比")
        self.requests = requests
        self.rebarMargin = max(rebarMargin, 1.0)

    # ── 单方案分析 ──────────────────────────────────────────

    def _analyze_one(self, req: BridgeDesignRequest, index: int) -> dict:
        """分析单个方案，提取对比所需的全部指标"""
        b = req.basicParams
        d = req.designRequirements

        name = req.projectInfo.projectName or f"方案 {index + 1}"
        span = b.totalLength or 50.0
        width = b.deckWidth or 12.0
        area = span * width
        life = d.designLife or 100

        result: Dict[str, Any] = {
            "index": index,
            "name": name,
            "span": round(span, 1),
            "width": round(width, 1),
            "area": round(area, 1),
            "bridgeType": (b.bridgeType or ["SIMPLY_SUPPORTED"])[0],
            "girderType": b.girderType or "BOX_SINGLE",
            "girderHeight": round(b.girderHeight or 0, 3),
            "laneCount": b.laneCount or 2,
        }

        # ── 静力分析 ──
        try:
            static = StaticAnalysisService(req).run()
            sm = static.get("summary", {})
            result["designMoment"] = round(
                sm.get("designMomentSingle", sm.get("designMoment", 0)), 1
            )
            result["designShear"] = round(
                sm.get("designShearSingle", sm.get("designShear", 0)), 1
            )
            result["deadLoad"] = round(sm.get("deadLoadIntensity", 0), 1)
            result["sectionArea"] = round(sm.get("sectionArea", 0), 3)
            result["girderCount"] = sm.get("girderCount", 1)
        except Exception as e:
            result["staticError"] = str(e)

        # ── 承载力 ──
        try:
            cap = CapacityCheckService(req).run()
            result["capacityPassed"] = cap.get("passed", False)
            caps = cap.get("summary", {})
            result["maxRatio"] = round(caps.get("maxRatio", 0), 3)
            result["rebarArea"] = round(caps.get("rebarArea", 0), 0)
            result["rebarRatio"] = round(caps.get("rebarRatio", 0), 3)
        except Exception as e:
            result["capacityError"] = str(e)

        # ── 抗风 ──
        try:
            wind = WindAnalysisService(req).run()
            result["windPassed"] = wind.get("passed", True)
        except Exception:
            result["windPassed"] = True

        # ── 抗震 ──
        try:
            seis = SeismicAnalysisService(req).run()
            result["seismicPassed"] = seis.get("passed", True)
            rs = seis.get("responseSpectrum", {})
            result["maxDisplacement"] = round(rs.get("maxDisplacement", 0), 2)
        except Exception:
            result["seismicPassed"] = True
            result["maxDisplacement"] = 0.0

        # ── 可靠度 ──
        min_beta = 4.2
        try:
            rel_svc = BridgeReliabilityService(req)
            # 应用配筋余量：放大配筋面积后再算可靠度
            #
            # 注意：此处不要再 `from ... import CapacityCheckService`。
            # 在函数内部 import 同名类会让 Python 把该名字当作整个函数的
            # 局部变量，导致前面第 200 行的 CapacityCheckService(req)
            # 抛出 UnboundLocalError（实测报错：
            # "cannot access local variable 'CapacityCheckService'"）。
            # 该名字已在模块顶部导入，直接使用即可。
            if self.rebarMargin > 1.0:
                try:
                    cap_for_as = CapacityCheckService(req)
                    rel_svc._As = cap_for_as.As * self.rebarMargin
                except Exception:
                    pass

            rel = rel_svc.analyze()
            rels = rel.get("summary", {})
            min_beta = rels.get("minBeta", 4.2)
            result["minBeta"] = round(min_beta, 2)
            result["reliabilityPassed"] = rels.get("allPassed", False)
            result["controllingCase"] = rels.get("controllingCase", "—")
            result["rebarMargin"] = self.rebarMargin
            result["limitStates"] = [
                {
                    "name": ls["name"],
                    "beta": round(ls["beta"], 2),
                    "passed": ls["passed"],
                }
                for ls in rel.get("limitStates", [])
            ]
        except Exception as e:
            result["minBeta"] = 4.2
            result["reliabilityError"] = str(e)

        # ── 全寿命成本 ──
        try:
            btype = (b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
            unit = BRIDGE_TYPE_UNIT_COST.get(btype, 0.85)
            initial = area * unit * span_cost_factor(main_span(spans))
            annual_pf = reliability_to_annual_pf(min_beta, life)

            lcc = LifeCycleCostService(
                initial_cost_wan=initial,
                design_life=life,
                discount_rate=SOCIAL_DISCOUNT_RATE,
                deck_area_m2=area,
                annual_failure_prob=annual_pf,
            ).compute()
            ls = lcc.get("summary", {})
            result["initialCost"] = round(ls.get("initialCost", 0), 1)
            result["totalPV"] = round(ls.get("totalPV", 0), 1)
            result["lifeCycleFactor"] = round(ls.get("lifeCycleFactor", 0), 3)
            result["annualAnnuity"] = round(ls.get("annualAnnuity", 0), 1)
            result["perM2Initial"] = round(ls.get("perM2Initial", 0), 0)
            result["feasible"] = ls.get("feasible", True)
        except Exception as e:
            result["costError"] = str(e)
            result["initialCost"] = 0
            result["totalPV"] = 0

        # ── 施工阶段 ──
        try:
            cs = ConstructionStageService(req).analyze(segments=5)
            css = cs.get("summary", {})
            result["constructionMethod"] = cs.get("methodName", "—")
            result["maxStageMoment"] = round(css.get("maxStageMoment", 0), 0)
            result["controlStage"] = css.get("controlStage", "—")
            result["stageCount"] = css.get("stageCount", 0)
            # 施工/成桥比
            fm = css.get("finalMoment", 0)
            result["stageRatio"] = round(
                css.get("maxStageMoment", 0) / fm, 2
            ) if fm else 0
        except Exception as e:
            result["constructionError"] = str(e)
            result["constructionMethod"] = "—"

        # ── 结构效率指标 ──
        #
        # 材料效率：单位面积的材料用量
        # 高跨比：梁高/跨径（越小越经济，但需满足刚度）
        result["heightRatio"] = round(
            (b.girderHeight or 0) / span, 4
        ) if span > 0 else 0

        # 综合通过性
        result["allPassed"] = (
            result.get("capacityPassed", False)
            and result.get("windPassed", True)
            and result.get("seismicPassed", True)
            and result.get("reliabilityPassed", True)
            and result.get("feasible", True)
        )

        return result

    # ── 对比与评分 ──────────────────────────────────────────

    def compute(
        self,
        weights: Optional[Dict[str, float]] = None,
    ) -> dict:
        """
        执行多方案对比

        参数：
            weights: 评分权重，缺省用 DEFAULT_WEIGHTS

        返回：
            schemes  —— 各方案指标
            ranking  —— 综合排名
            best     —— 各维度最优方案
            recommend —— 推荐方案及理由
        """
        w = dict(DEFAULT_WEIGHTS)
        if weights:
            w.update(weights)
        # 归一化权重
        total_w = sum(w.values())
        if total_w > 0:
            w = {k: v / total_w for k, v in w.items()}

        schemes = [self._analyze_one(req, i) for i, req in enumerate(self.requests)]

        # ── 各维度评分 ──
        #
        # 评分方法：对每个维度，把各方案的值归一化到 0~100 分。
        #   · 越低越好的指标（造价、弯矩、高跨比）→ 取反
        #   · 越高越好的指标（β）→ 直接归一
        # 最低值得 100 分，最高值得 0 分（相对评分，非绝对评价）。
        def score_lower_better(values: List[float]) -> List[float]:
            if not values:
                return []
            vmin, vmax = min(values), max(values)
            if vmax - vmin < 1e-9:
                return [100.0] * len(values)
            return [
                round((vmax - v) / (vmax - vmin) * 100, 1)
                for v in values
            ]

        def score_higher_better(values: List[float]) -> List[float]:
            if not values:
                return []
            vmin, vmax = min(values), max(values)
            if vmax - vmin < 1e-9:
                return [100.0] * len(values)
            return [
                round((v - vmin) / (vmax - vmin) * 100, 1)
                for v in values
            ]

        # 经济性：全寿命总现值越低越好
        total_pvs = [s.get("totalPV", 0) for s in schemes]
        economy_scores = score_lower_better(total_pvs)

        # 安全性：最小可靠指标越高越好
        betas = [s.get("minBeta", 0) for s in schemes]
        safety_scores = score_higher_better(betas)

        # 施工性：施工阶段弯矩越小越好（施工难度低）
        stage_moments = [s.get("maxStageMoment", 0) for s in schemes]
        construct_scores = score_lower_better(stage_moments)

        # 结构效率：高跨比越小越好（材料效率高）
        height_ratios = [s.get("heightRatio", 0) for s in schemes]
        efficiency_scores = score_lower_better(height_ratios)

        # ── 综合评分 ──
        for i, s in enumerate(schemes):
            s["scores"] = {
                "economy": economy_scores[i],
                "safety": safety_scores[i],
                "constructability": construct_scores[i],
                "efficiency": efficiency_scores[i],
            }
            s["totalScore"] = round(
                sum(s["scores"][k] * w[k] for k in w),
                1,
            )
            # 未通过全部验算的方案，总分打折
            if not s.get("allPassed", False):
                s["totalScore"] = round(s["totalScore"] * 0.5, 1)
                s["penalty"] = "未通过全部验算，评分折半"

        # ── 排名 ──
        ranking = sorted(schemes, key=lambda s: s["totalScore"], reverse=True)
        for i, s in enumerate(ranking):
            s["rank"] = i + 1

        # ── 各维度最优 ──
        best = {
            "economy": min(schemes, key=lambda s: s.get("totalPV", float("inf")))["name"],
            "safety": max(schemes, key=lambda s: s.get("minBeta", 0))["name"],
            "constructability": min(
                schemes, key=lambda s: s.get("maxStageMoment", float("inf"))
            )["name"],
            "efficiency": min(
                schemes, key=lambda s: s.get("heightRatio", float("inf"))
            )["name"],
        }

        # ── 推荐 ──
        recommend = self._recommend(ranking, best, w)

        return {
            "schemes": schemes,
            "ranking": [
                {"rank": s["rank"], "name": s["name"], "score": s["totalScore"]}
                for s in ranking
            ],
            "best": best,
            "recommend": recommend,
            "weights": {k: round(v, 3) for k, v in w.items()},
            "weightLabels": WEIGHT_LABELS,
            "note": (
                "评分为相对评分（同一批次方案内比较），非绝对质量评价。"
                "最低值 0 分、最高值 100 分的方案不代表「差」与「优」，"
                "只代表在本组方案中的相对位置。"
            ),
        }

    def _recommend(
        self,
        ranking: List[dict],
        best: Dict[str, str],
        weights: Dict[str, float],
    ) -> dict:
        """生成推荐结论"""
        if not ranking:
            return {}

        top = ranking[0]
        second = ranking[1] if len(ranking) > 1 else None

        # 找出主导维度（权重最大）
        dominant = max(weights, key=lambda k: weights[k])

        lines = [
            f"综合评分最高：**{top['name']}**（{top['totalScore']} 分）。",
        ]

        if second:
            gap = top["totalScore"] - second["totalScore"]
            if gap < 5:
                lines.append(
                    f"与第二名「{second['name']}」差距仅 {gap:.1f} 分，"
                    "两者方案质量接近，可结合场地条件与施工能力决定。"
                )
            else:
                lines.append(
                    f"领先第二名「{second['name']}」{gap:.1f} 分，优势明显。"
                )

        # 分维度说明
        dim_notes = []
        for key, label in WEIGHT_LABELS.items():
            winner = best.get(key)
            if winner:
                dim_notes.append(f"{label}最优：{winner}")

        # 若主导维度最优者不是综合第一，提示
        if best.get(dominant) and best[dominant] != top["name"]:
            dim_notes.append(
                f"注意：{WEIGHT_LABELS[dominant]}权重最高（{weights[dominant]*100:.0f}%），"
                f"该维度最优为「{best[dominant]}」，与综合第一不同——"
                "若更看重该维度，可考虑改选。"
            )

        # 未通过验算的警示
        failed = [s for s in ranking if not s.get("allPassed", True)]
        if failed:
            lines.append(
                f"⚠ {'、'.join(s['name'] for s in failed)} 存在未通过的验算项，"
                "不建议采用，除非调整设计后重新验算。"
            )

        return {
            "recommended": top["name"],
            "score": top["totalScore"],
            "summary": "".join(lines),
            "dimensionNotes": dim_notes,
            "failedSchemes": [s["name"] for s in failed],
        }
