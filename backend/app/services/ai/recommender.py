from app.models.bridge import BridgeDesignRequest, AIRecommendation
from typing import List
import random

class BridgeRecommender:
    """AI桥型推荐引擎（基于规则 + 历史案例）"""

    def __init__(self):
        # 桥型适用跨径范围（粗略规则）
        self.span_rules = {
            "SIMPLY_SUPPORTED": (5, 50),
            "CONTINUOUS": (20, 200),
            "RIGID_FRAME": (40, 150),
            "CABLE_STAYED": (100, 1000),
            "SUSPENSION": (300, 2000),
            "ARCH": (50, 500),
        }

    def recommend(self, request: BridgeDesignRequest) -> List[AIRecommendation]:
        """根据设计参数推荐桥型"""
        span = request.basicParams.totalLength or 100
        candidates = []

        # 基于跨径匹配桥型
        for bridge_type, (min_span, max_span) in self.span_rules.items():
            if min_span <= span <= max_span:
                score = self._calculate_score(bridge_type, request)
                rec = self._build_recommendation(bridge_type, span, score)
                candidates.append(rec)

        # 按得分排序
        candidates.sort(key=lambda x: x.score, reverse=True)
        return candidates[:5]  # Top 5

    def _calculate_score(self, bridge_type: str, request: BridgeDesignRequest) -> float:
        """计算桥型得分（综合经济性、施工难度、适用性）"""
        score = 70.0  # 基础分

        span = request.basicParams.totalLength or 100
        budget = request.designRequirements.budgetLimit

        # 跨径适应性
        min_span, max_span = self.span_rules[bridge_type]
        mid_span = (min_span + max_span) / 2
        span_ratio = abs(span - mid_span) / mid_span
        score += (1 - span_ratio) * 20  # 越接近中间值分越高

        # 经济性
        if budget:
            estimated_cost = self._estimate_cost(bridge_type, span)
            if estimated_cost < budget:
                score += 10
            else:
                score -= 20

        # 施工难度调整（连续梁施工相对简单）
        if bridge_type == "CONTINUOUS":
            score += 5
        elif bridge_type in ("CABLE_STAYED", "SUSPENSION"):
            score -= 5

        return min(max(score, 0), 100)

    def _estimate_cost(self, bridge_type: str, span: float) -> float:
        """粗略造价估算（万元）"""
        unit_costs = {
            "SIMPLY_SUPPORTED": 2.0,
            "CONTINUOUS": 2.5,
            "RIGID_FRAME": 3.0,
            "CABLE_STAYED": 4.5,
            "SUSPENSION": 5.5,
            "ARCH": 3.5,
        }
        unit_cost = unit_costs.get(bridge_type, 2.5)
        # 假设桥面宽12m
        area = span * 12
        return area * unit_cost

    def _build_recommendation(self, bridge_type: str, span: float, score: float) -> AIRecommendation:
        """构造推荐结果"""
        type_names = {
            "SIMPLY_SUPPORTED": "简支梁桥",
            "CONTINUOUS": "连续梁桥",
            "RIGID_FRAME": "刚构桥",
            "CABLE_STAYED": "斜拉桥",
            "SUSPENSION": "悬索桥",
            "ARCH": "拱桥",
        }

        advantages_map = {
            "SIMPLY_SUPPORTED": ["结构简单", "施工便捷", "造价低"],
            "CONTINUOUS": ["受力合理", "变形小", "行车舒适", "跨越能力较大"],
            "RIGID_FRAME": ["无伸缩缝", "适应地形", "景观效果好"],
            "CABLE_STAYED": ["跨越能力大", "造型美观", "刚度大"],
            "SUSPENSION": ["超大跨径", "材料用量省", "地标性强"],
            "ARCH": ["承载力高", "跨径适应范围广", "景观效果优"],
        }

        disadvantages_map = {
            "SIMPLY_SUPPORTED": ["跨径受限", "伸缩缝多", "梁高大"],
            "CONTINUOUS": ["施工复杂度中等", "对基础变形敏感"],
            "RIGID_FRAME": ["温度应力大", "基础要求高"],
            "CABLE_STAYED": ["造价高", "施工技术要求高", "养护复杂"],
            "SUSPENSION": ["造价昂贵", "施工周期长", "风荷载敏感"],
            "ARCH": ["对地基要求高", "施工难度大"],
        }

        estimated_cost = self._estimate_cost(bridge_type, span)

        difficulty_map = {
            "SIMPLY_SUPPORTED": 2,
            "CONTINUOUS": 3,
            "RIGID_FRAME": 4,
            "CABLE_STAYED": 5,
            "SUSPENSION": 5,
            "ARCH": 4,
        }

        aesthetics_map = {
            "SIMPLY_SUPPORTED": 3,
            "CONTINUOUS": 4,
            "RIGID_FRAME": 4,
            "CABLE_STAYED": 5,
            "SUSPENSION": 5,
            "ARCH": 5,
        }

        return AIRecommendation(
            bridgeType=type_names[bridge_type],
            score=round(score, 1),
            advantages=advantages_map.get(bridge_type, []),
            disadvantages=disadvantages_map.get(bridge_type, []),
            estimatedCost=round(estimated_cost, 0),
            constructionDifficulty=difficulty_map.get(bridge_type, 3),
            aesthetics=aesthetics_map.get(bridge_type, 3),
        )
