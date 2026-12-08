"""
全生命周期成本分析（Life Cycle Cost, LCC）

为什么这是差异化的功能
────────────────────────
现有桥梁软件只给「初始造价」一个数字。而实际工程决策中，
业主真正关心的是「这座桥 100 年总共要花多少钱」：

    · 初期建设费（一次投入）
    · 定期检查费（每年）
    · 预防性养护费（每 10~15 年）
    · 大修费（每 25~30 年）
    · 拆除费（寿命末期）
    · 失效损失期望值（= 失效概率 × 失效后果）
    · 交通延误成本（施工占道导致的社会成本）

其中最后两项是把「可靠度」与「经济性」打通的关键——
安全水平不再只是"满足规范"，而变成可以用钱衡量的决策变量。

计算方法
────────
采用现值法（Present Value），把未来各年现金流折算到基准年：

    PV = Σ [ C_t / (1+r)^t ]

    r  折现率（社会折现率，中国公路项目常用 8%）
    C_t  第 t 年的费用

等额年金折算：A = P · r(1+r)^n / ((1+r)^n - 1)

依据
────
· JTG D60-2015 §1.0.6 设计使用年限
· 《公路建设项目经济评价方法与参数》（社会折现率 8%）
· ISO 15686 结构全生命周期成本
· FHWA Life-Cycle Cost Analysis Primer
"""

import math
from dataclasses import dataclass
from typing import Dict, List


# 折现率（社会折现率）
SOCIAL_DISCOUNT_RATE = 0.08

# 各费用项的默认周期与单价
#
# 费率依据国内公路桥梁养护实践（《公路桥梁养护管理工作制度》
# 与多省桥梁养护定额）：
#   · 年均养护费约为建设费的 1.5%~2.5%/年（含日常保养与检查）
#   · 预防性养护每 10~15 年一次，单价为建设费的 1.5%
#   · 大修每 25~30 年一次，单价为建设费的 20%~30%
#
# 校核：按此费率，100 年寿命的养护类费用现值约占建设费的 15%~25%，
# 符合国内桥梁实际（养护累计支出相当可观，但折现后现值占比有限）。
INSPECTION_INTERVAL = 1      # 年（每年例行检查）
MAINTENANCE_INTERVAL = 10    # 年（预防性养护）
OVERHAUL_INTERVAL = 25       # 年（大修）
MAINTENANCE_RATE = 0.015     # 预防性养护费占初始造价比例
OVERHAUL_RATE = 0.22         # 大修费占初始造价比例
INSPECTION_RATE = 0.0030     # 年检查费占初始造价比例
DEMOLITION_RATE = 0.10       # 拆除费占初始造价比例

# 失效后果（直接损失 + 间接社会成本，按初始造价倍数）
FAILURE_COST_RATIO = 12.0    # 失效总损失 ≈ 12 倍初始造价（含重建、赔偿、交通中断）

# 交通延误社会成本（元/车·小时）
TRAFFIC_DELAY_COST = 85.0
# 日均交通量（辆/日），可按项目调整
DEFAULT_AADT = 25000


@dataclass
class CostItem:
    """单项费用"""
    key: str
    name: str
    period: str          # once / annual / interval
    intervalYears: int   # 间隔年数（0 表示一次性）
    amount: float        # 单次金额（万元）
    presentValue: float  # 现值（万元）
    count: int           # 发生次数
    note: str = ""


def _pv(amount: float, rate: float, year: int) -> float:
    """第 year 年发生的 amount 折算到现值"""
    return amount / ((1.0 + rate) ** year)


def _pv_series(amount: float, rate: float, n_years: int) -> float:
    """每年等额 amount 持续 n_years 的现值（年金现值）"""
    if rate <= 0:
        return amount * n_years
    return amount * (1.0 - (1.0 + rate) ** (-n_years)) / rate


class LifeCycleCostService:
    """
    全生命周期成本分析

    输入：初始造价、设计使用年限、可靠指标
    输出：各阶段费用现值、总成本、单位面积成本、与方案对比
    """

    def __init__(
        self,
        initial_cost_wan: float,
        design_life: int = 100,
        discount_rate: float = SOCIAL_DISCOUNT_RATE,
        deck_area_m2: float = 0.0,
        annual_failure_prob: float = 0.0,
        aadt: int = DEFAULT_AADT,
    ):
        self.initial = max(initial_cost_wan, 1.0)
        self.life = max(int(design_life), 10)
        self.rate = discount_rate
        self.area = deck_area_m2
        self.pf = max(annual_failure_prob, 0.0)
        self.aadt = aadt

    # ── 各费用项 ────────────────────────────────────────────

    def compute(self) -> dict:
        items: List[CostItem] = []

        # 1. 初期建设费
        items.append(CostItem(
            key="initial", name="初期建设费", period="once",
            intervalYears=0, amount=self.initial,
            presentValue=self.initial, count=1,
            note="含主梁、墩台、基础、桥面系",
        ))

        # 2. 年度检查费
        annual_insp = self.initial * INSPECTION_RATE
        pv_insp = _pv_series(annual_insp, self.rate, self.life)
        items.append(CostItem(
            key="inspection", name="定期检查费", period="annual",
            intervalYears=INSPECTION_INTERVAL, amount=annual_insp,
            presentValue=pv_insp, count=self.life,
            note=f"每年检查，占初始造价 {INSPECTION_RATE*100:.2f}%",
        ))

        # 3. 预防性养护费
        # 发生年份：12, 24, 36, ... < 寿命
        n_maint = self.life // MAINTENANCE_INTERVAL
        maint_amount = self.initial * MAINTENANCE_RATE
        pv_maint = 0.0
        for k in range(1, n_maint + 1):
            pv_maint += _pv(maint_amount, self.rate, k * MAINTENANCE_INTERVAL)
        items.append(CostItem(
            key="maintenance", name="预防性养护费", period="interval",
            intervalYears=MAINTENANCE_INTERVAL, amount=maint_amount,
            presentValue=pv_maint, count=n_maint,
            note=f"每 {MAINTENANCE_INTERVAL} 年一次，占初始造价 {MAINTENANCE_RATE*100:.1f}%",
        ))

        # 4. 大修费
        # 寿命 100 年、间隔 30 年 → 第 30、60、90 年发生，共 3 次
        n_overhaul = self.life // OVERHAUL_INTERVAL
        overhaul_amount = self.initial * OVERHAUL_RATE
        pv_overhaul = 0.0
        for k in range(1, n_overhaul + 1):
            pv_overhaul += _pv(overhaul_amount, self.rate, k * OVERHAUL_INTERVAL)
        items.append(CostItem(
            key="overhaul", name="大修费", period="interval",
            intervalYears=OVERHAUL_INTERVAL, amount=overhaul_amount,
            presentValue=pv_overhaul, count=n_overhaul,
            note=f"每 {OVERHAUL_INTERVAL} 年一次，占初始造价 {OVERHAUL_RATE*100:.0f}%",
        ))

        # 5. 交通延误成本（养护施工占道）
        #
        # 计算口径：单次养护占道 N 天，受阻交通按 AADT 估算延误车时。
        #   延误车时 = AADT × 占道天数 × 受阻比例
        #   延误成本 = 延误车时 × 单位时间价值
        #
        # 关键：延误成本与「桥梁规模」无关，而与「交通量」有关。
        # 一座 30m 小桥与 240m 大桥的占道交通影响相近，
        # 但小桥造价低得多，因此小桥的延误占比可以很高——
        # 这正是现实中「小桥养护反而更不经济」的原因，属真实结论。
        #
        # 但需防止其超过造价量级（说明参数不合理），
        # 故对延误成本设上限。
        #
        # 上限取 35%（原为 60%）：
        # 实测 30m 小桥 AADT 20000 时，延误成本会一直顶到 60% 上限，
        # 使不同方案之间失去区分度（都变成 0.6×造价）。
        # 文献（FHWA LCCA Primer）中大修延误占总 LCC 的典型值 10~30%，
        # 故取 35% 作为上限更贴近实际，同时保留上限的防失真作用。
        delay_days_per_event = 12
        delay_cost_per_event = (
            self.aadt * TRAFFIC_DELAY_COST * 0.35 * delay_days_per_event / 10000.0
        )  # 万元
        delay_cap = self.initial * 0.35
        capped = False
        if delay_cost_per_event > delay_cap:
            delay_cost_per_event = delay_cap
            capped = True
        self._delay_capped = capped

        n_events = n_maint + n_overhaul
        pv_delay = 0.0
        total_years = sorted(
            [k * MAINTENANCE_INTERVAL for k in range(1, n_maint + 1)]
            + [k * OVERHAUL_INTERVAL for k in range(1, n_overhaul + 1)]
        )
        for y in total_years:
            pv_delay += _pv(delay_cost_per_event, self.rate, y)
        items.append(CostItem(
            key="traffic", name="交通延误成本", period="interval",
            intervalYears=MAINTENANCE_INTERVAL, amount=delay_cost_per_event,
            presentValue=pv_delay, count=n_events,
            note=(
                f"养护/大修占道 {delay_days_per_event} 天/次，"
                f"按 AADT {self.aadt:,} 辆/日估算"
                + ("（已按造价上限 35% 折算，实际可能更高）" if capped else "")
            ),
        ))

        # 6. 失效损失期望值
        #
        # 这是把可靠度转化为经济量的关键：
        #   年失效概率 Pf × 失效后果 × 寿命
        # 折现后得到期望损失现值。
        #
        # 重要约束：当可靠度分析给出 β<0（即确定性设计本身已不满足
        # 极限状态要求）时，年失效概率会接近 1，失效损失会主导整个 LCC，
        # 使总现值达到造价的数十倍。这不是计算错误，而是「设计不可行」的
        # 经济学表达。但此时 LCC 结果已无决策意义，应明确提示而非给数字。
        #
        # 因此：Pf > 0.01（年失效概率超过 1%）时标记为不可行设计，
        # 失效损失项按封顶处理，并在结果中给出警示。
        failure_amount = self.initial * FAILURE_COST_RATIO
        pf_used = self.pf
        infeasible = self.pf > 0.01
        if infeasible:
            # 设计不可行：失效损失按 1% 概率估算，避免数值失真
            pf_used = 0.01

        pv_failure = 0.0
        for y in range(1, self.life + 1):
            pv_failure += _pv(pf_used * failure_amount, self.rate, y)

        failure_note = (
            f"⚠ 年失效概率 {self.pf:.2e} 超过 1%，本设计不满足极限状态要求，"
            f"失效损失已按 1% 计入，实际风险更高"
            if infeasible else
            (f"年失效概率 {self.pf:.2e} × 损失 {failure_amount:.0f} 万元"
             if self.pf > 0 else "失效概率极低，损失可忽略")
        )

        items.append(CostItem(
            key="failure", name="失效损失期望值", period="annual",
            intervalYears=1, amount=pf_used * failure_amount,
            presentValue=pv_failure, count=self.life,
            note=failure_note,
        ))

        # 7. 拆除费（寿命末期）
        demo = self.initial * DEMOLITION_RATE
        pv_demo = _pv(demo, self.rate, self.life)
        items.append(CostItem(
            key="demolition", name="拆除费", period="once",
            intervalYears=0, amount=demo,
            presentValue=pv_demo, count=1,
            note=f"寿命末期拆除，占初始造价 {DEMOLITION_RATE*100:.0f}%",
        ))

        # ── 汇总 ──
        total_pv = sum(it.presentValue for it in items)
        # 等额年值（把总现值摊到每年）
        annuity = 0.0
        if self.rate > 0:
            f = self.rate * (1 + self.rate) ** self.life / (
                (1 + self.rate) ** self.life - 1
            )
            annuity = total_pv * f

        build_pv = items[0].presentValue
        maintain_pv = total_pv - build_pv

        return {
            "items": [
                {
                    "key": it.key,
                    "name": it.name,
                    "period": it.period,
                    "intervalYears": it.intervalYears,
                    "amount": round(it.amount, 2),
                    "presentValue": round(it.presentValue, 2),
                    "count": it.count,
                    "share": round(it.presentValue / total_pv * 100, 2) if total_pv > 0 else 0,
                    "note": it.note,
                }
                for it in items
            ],
            "summary": {
                "initialCost": round(self.initial, 2),
                "totalPV": round(total_pv, 2),
                "maintenancePV": round(maintain_pv, 2),
                "maintenanceRatio": round(maintain_pv / total_pv * 100, 2) if total_pv > 0 else 0,
                "annualAnnuity": round(annuity, 2),
                "lifeCycleFactor": round(total_pv / self.initial, 3),
                "discountRate": self.rate,
                "designLife": self.life,
                "perM2Total": round(total_pv * 10000 / self.area, 0) if self.area > 0 else None,
                "perM2Initial": round(self.initial * 10000 / self.area, 0) if self.area > 0 else None,
                "feasible": not infeasible,
                "annualFailureProb": self.pf,
                # 交通延误是否触发造价上限（触发时结果为保守值）
                "trafficDelayCapped": getattr(self, "_delay_capped", False),
            },
            "warning": (
                f"当前设计的年失效概率为 {self.pf:.2e}（β<0），"
                "说明设计本身不满足极限状态要求。全寿命成本中的失效损失是"
                "「设计不可行」的经济表达，此结果不应用于方案比选，"
                "应先调整截面或配筋使其满足规范。"
                if infeasible else None
            ),
            "note": (
                "采用现值法（社会折现率 "
                f"{self.rate*100:.0f}%）。总现值是未来所有费用的当前等价值，"
                "不等于实际支出总额。"
            ),
        }

    # ── 方案对比 ────────────────────────────────────────────

    def compare_with(self, other_initial: float, other_pf: float, label: str = "对比方案") -> dict:
        """
        与另一个方案对比全生命周期成本

        典型用途：判断「多花初期投资提高可靠度」是否值得。
        """
        base = self.compute()

        alt = LifeCycleCostService(
            initial_cost_wan=other_initial,
            design_life=self.life,
            discount_rate=self.rate,
            deck_area_m2=self.area,
            annual_failure_prob=other_pf,
            aadt=self.aadt,
        ).compute()

        delta_initial = other_initial - self.initial
        delta_total = alt["summary"]["totalPV"] - base["summary"]["totalPV"]

        return {
            "base": base["summary"],
            "alternative": alt["summary"],
            "label": label,
            "deltaInitial": round(delta_initial, 2),
            "deltaTotal": round(delta_total, 2),
            "verdict": (
                f"{label}初期多投入 {delta_initial:.0f} 万元，"
                f"全生命周期{'节省' if delta_total < 0 else '增加'} "
                f"{abs(delta_total):.0f} 万元"
            ),
        }


def reliability_to_annual_pf(beta: float, design_life: int = 100) -> float:
    """
    可靠指标 β → 年失效概率

    说明：β 通常对应「设计基准期」内的失效概率。
    若基准期为 T 年，年失效概率近似为：
        Pf_annual = Pf_total / T       （Pf 很小时成立）
    更严格：Pf_annual = 1 - (1-Pf_total)^(1/T)
    """
    from app.services.reliability.theory import beta_to_pf

    pf_total = beta_to_pf(beta)
    if pf_total <= 0:
        return 0.0
    # 精确换算
    return 1.0 - (1.0 - pf_total) ** (1.0 / max(design_life, 1))
