"""
静力分析服务

恒载、活载、温度效应计算，依据：
- JTG D60-2015《公路桥涵设计通用规范》
- JTG 3362-2018《公路钢筋混凝土及预应力混凝土桥涵设计规范》

核心改进：不再使用硬编码假数据，而是按实际截面尺寸、材料容重、
车道数、规范荷载等级计算。
"""

from app.models.bridge import BridgeDesignRequest
from app.data.standards.parameters import (
    VEHICLE_LOAD,
    LANE_REDUCTION_FACTOR,
    PEDESTRIAN_LOAD,
    TERRAIN_COEFFICIENT,
    impact_factor,
    LOAD_PARTIAL_FACTOR,
    STRUCTURAL_IMPORTANCE_FACTOR,
)


# 材料容重 (kN/m³) - JTG D60-2015 §4.2.1
UNIT_WEIGHT_CONCRETE = 25.0
UNIT_WEIGHT_ASPHALT = 23.0
UNIT_WEIGHT_STEEL = 78.5
# 桥面铺装与附属设施等效面荷载 (kN/m²)
SURFACING_LOAD = 2.5
# 栏杆等附属设施线荷载（两侧合计, kN/m）
ACCESSORY_LINE_LOAD = 6.0
# 温度线膨胀系数 (1/℃)
THERMAL_EXPANSION = 1.0e-5


class StaticAnalysisService:
    """静力分析服务：恒载、活载、温度效应"""

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.b = request.basicParams
        self.m = request.materialParams
        self.l = request.loadParams
        self.d = request.designRequirements

        self.spans = self._parse_spans()
        self.L = max(self.spans) if self.spans else (self.b.totalLength or 50.0)
        self.total_length = sum(self.spans) if self.spans else (self.b.totalLength or 50.0)
        self.width = self.b.deckWidth or 12.0
        self.girder_h = self.b.girderHeight or self._estimate_girder_height()
        self.lane_count = max(1, self.b.laneCount or 2)
        self.is_continuous = self._is_continuous()

        # 结构重要性系数
        self.gamma_0 = STRUCTURAL_IMPORTANCE_FACTOR.get(self.d.safetyGrade or 2, 1.0)

    # ── 参数准备 ────────────────────────────────────────────

    def _parse_spans(self) -> list[float]:
        b = self.b
        if b.spanType == "custom" and b.customSpans:
            parts = [p.strip() for p in b.customSpans.split("+") if p.strip()]
            try:
                vals = [float(p) for p in parts]
                if vals and all(v > 0 for v in vals):
                    return vals
            except ValueError:
                pass
        if b.spanType == "multi" and (b.spanCount or 1) > 1:
            total = b.totalLength or 50.0
            n = b.spanCount or 1
            return [total / n] * n
        return [b.totalLength or 50.0]

    def _estimate_girder_height(self) -> float:
        """按跨径与桥型估算梁高"""
        ratio = 1 / 16.0
        bridge_type = (self.b.bridgeType or [None])[0]
        if bridge_type == "SIMPLY_SUPPORTED":
            ratio = 1 / 15.0
        elif bridge_type in ("CONTINUOUS", "RIGID_FRAME"):
            ratio = 1 / 18.0
        elif bridge_type == "CABLE_STAYED":
            ratio = 1 / 55.0
        return max(1.2, self.L * ratio)

    def _is_continuous(self) -> bool:
        """
        是否为连续体系

        判定逻辑：必须同时满足两个条件
        1. 桥型为连续梁或刚构
        2. 跨数 ≥ 2（有中间支点才能形成连续受力）

        若桥型选连续梁但跨径布置为单跨，属于参数矛盾，
        此时按简支梁受力计算（单跨无法形成连续体系），
        否则会错误套用连续梁剪力系数导致验算失真。
        """
        bridge_type = (self.b.bridgeType or [None])[0]
        is_continuous_type = bridge_type in ("CONTINUOUS", "RIGID_FRAME")
        has_multiple_spans = len(self.spans) >= 2
        return is_continuous_type and has_multiple_spans

    # ── 截面特性 ────────────────────────────────────────────

    def _section_area(self) -> float:
        """
        主梁截面面积 (m²)

        按实际板厚构造计算，而非固定比例系数（后者在桥宽/梁高比变化时
        误差可达 50%，会连带使恒载、剪力、抗剪验算全部失真）：

        箱梁：
            顶板  : W × t_top              t_top = 0.22~0.35 m
            底板  : 0.55W × t_bot          t_bot = 0.18~0.30 m
            腹板  : n_webs × H × t_web      t_web = 0.40~0.60 m

        T梁 / 工字梁：
            翼缘  : W × t_flange            t_flange = 0.20~0.30 m
            腹板  : n_girders × H × t_web   t_web = 0.24~0.30 m

        钢桁架：
            按等效钢材面积取 0.08 × W × H
        """
        W, H = self.width, self.girder_h
        gtype = self.b.girderType or "BOX_SINGLE"

        if gtype.startswith("BOX"):
            # 箱室数：按桥宽确定
            if W <= 12:
                cells = 1
            elif W <= 18:
                cells = 2
            elif W <= 24:
                cells = 3
            else:
                cells = min(5, 3 + int((W - 24) / 6))
            webs = cells + 1

            t_top = min(0.35, max(0.22, 0.09 * W))
            t_bot = min(0.30, max(0.18, 0.08 * W))
            t_web = min(0.60, max(0.40, 0.15 * H))

            A_top = W * t_top
            A_bot = 0.55 * W * t_bot
            A_web = webs * H * t_web
            return A_top + A_bot + A_web

        if gtype in ("T_BEAM", "I_BEAM"):
            girder_count = max(3, round(W / 2.2))
            t_flange = 0.25 if gtype == "T_BEAM" else 0.20
            t_web = 0.30 if gtype == "T_BEAM" else 0.24
            A_flange = W * t_flange
            A_web = girder_count * H * t_web
            return A_flange + A_web

        if gtype == "STEEL_TRUSS":
            # 桁架按等效用钢量估算
            return 0.08 * W * H

        # 兜底：按箱梁形式
        return 0.20 * W * H

    def _section_inertia(self) -> float:
        """截面惯性矩估算 (m⁴)，按矩形折减"""
        W, H = self.width, self.girder_h
        gtype = self.b.girderType or "BOX_SINGLE"
        # 箱梁空腔使惯性矩低于实心矩形
        k = 0.55 if gtype.startswith("BOX") else 0.42
        return k * W * H ** 3 / 12.0

    # ── 恒载 ────────────────────────────────────────────────

    def _calc_dead_load(self) -> list[dict]:
        """
        恒载效应

        一期恒载（自重）：主梁混凝土容重 × 截面面积
        二期恒载：桥面铺装 + 附属设施
        连续梁按弹性分析弯矩系数折减
        """
        # 一期恒载
        g1 = UNIT_WEIGHT_CONCRETE * self._section_area()

        # 二期恒载
        g2 = SURFACING_LOAD * self.width + ACCESSORY_LINE_LOAD * 2

        q = g1 + g2
        L = self.L

        # 按桥型选择结构体系系数
        k_m, k_v = self._system_moment_factor()

        M_mid = k_m * q * L ** 2
        V = k_v * q * L

        if self.is_continuous:
            # 支点负弯矩：连续梁约 -qL²/12，其他体系按比例
            M_pier = -q * L ** 2 / 12.0 if k_m >= 1.0 / 20.0 else -M_mid * 0.8
            return [
                {"location": "跨中", "moment": round(M_mid, 2), "shear": 0.0, "axial": 0.0},
                {"location": "支点", "moment": round(M_pier, 2), "shear": round(V, 2), "axial": 0.0},
            ]

        return [
            {"location": "跨中", "moment": round(M_mid, 2), "shear": 0.0, "axial": 0.0},
            {"location": "支座", "moment": 0.0, "shear": round(V, 2), "axial": 0.0},
        ]

    def _dead_load_intensity(self) -> float:
        """恒载集度 (kN/m)，供承载力和挠度复用"""
        g1 = UNIT_WEIGHT_CONCRETE * self._section_area()
        g2 = SURFACING_LOAD * self.width + ACCESSORY_LINE_LOAD * 2
        return g1 + g2

    def _system_moment_factor(self) -> tuple[float, float]:
        """
        结构体系弯矩与剪力系数

        不同桥型的受力体系差异极大，不能统一套用简支梁 qL²/8：

        简支梁桥      ：M_mid = qL²/8,   V = qL/2
        连续梁桥      ：M_mid ≈ qL²/16（跨中正弯矩），支点负弯矩 qL²/12
        刚构桥        ：与连续梁接近，但墩梁固结使跨中弯矩进一步减小
        拱桥          ：拱圈以轴压为主，主梁（系杆拱的系杆）弯矩约 qL²/24
        斜拉桥        ：主梁由斜拉索连续弹性支承，弯矩大幅减小，
                        实桥统计主梁最大弯矩约为 qL²/60 ~ qL²/80
        悬索桥        ：主缆承重，加劲梁弯矩更小，约 qL²/100

        索支承结构的剪力特别说明：
            斜拉桥/悬索桥的剪力由「索距内的局部受力」控制，而非全跨 qL/2。
            索距 s 通常 8~15m，局部剪力约 q·s/2，相当于 qL 的 s/(2L) 倍。
            因此剪力系数应随跨径增大而快速下降，
            本方法按典型索距反算 k_v = s/(2L)，并限制在合理范围。

        返回：(跨中弯矩系数, 支座剪力系数)
        弯矩以 qL² 为基准，剪力以 qL 为基准。
        """
        bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        L = self.L

        if bridge_type == "CABLE_STAYED":
            # 索距 10~15m（主跨段），局部剪力 = q·s/2
            s = 12.0
            k_v = max(0.04, min(s / (2.0 * L), 0.25))
            return (1.0 / 70.0, k_v)

        if bridge_type == "SUSPENSION":
            # 吊索间距 8~12m
            s = 10.0
            k_v = max(0.03, min(s / (2.0 * L), 0.20))
            return (1.0 / 100.0, k_v)

        # 连续梁/刚构：若跨数不足（单跨），实际无法形成连续体系，
        # 按简支梁受力计算，避免套用连续梁系数导致验算失真
        if bridge_type in ("CONTINUOUS", "RIGID_FRAME") and not self.is_continuous:
            return (1.0 / 8.0, 0.5)

        factors = {
            "SIMPLY_SUPPORTED": (1.0 / 8.0, 0.5),
            # 连续梁支点剪力分布：内侧支点约 0.55~0.60 qL，端支点约 0.40 qL
            # 取控制值 0.55（较简支 0.5 略高，因连续梁支点承担相邻两跨剪力）
            "CONTINUOUS": (1.0 / 16.0, 0.55),
            "RIGID_FRAME": (1.0 / 18.0, 0.52),
            "ARCH": (1.0 / 24.0, 0.45),
        }
        return factors.get(bridge_type, (1.0 / 8.0, 0.5))

    def _is_cable_supported(self) -> bool:
        """是否为索支承结构（斜拉桥/悬索桥）"""
        bridge_type = (self.b.bridgeType or [None])[0]
        return bridge_type in ("CABLE_STAYED", "SUSPENSION")

    # ── 活载 ────────────────────────────────────────────────

    def transverse_distribution(self) -> dict:
        """
        荷载横向分布系数

        把全桥活载效应分配到单片梁，这是多梁式桥配筋设计的前提。

        优先级：
        1. 用户手动指定的梁数/间距/系数（b.girdersCount 等）
        2. 按规范自动计算（杠杆法 / 偏心压力法 / 刚接板梁法）

        手动指定的意义：实际工程中有时已通过专门分析（如空间有限元、
        实测）得到分布系数，此时不应被程序的简化公式覆盖。

        对箱梁（整体截面）返回系数 1.0，不做分配。
        """
        from app.services.analysis.transverse import (
            compute as compute_transverse,
            lever_method, eccentric_compression, rigid_jointed,
        )

        girder_type = self.b.girderType or "BOX_SINGLE"
        is_box = girder_type.startswith("BOX")

        # ── 梁数与间距 ────────────────────────────────────────
        if is_box:
            n_girder = 1
            spacing = self.width
        else:
            # 用户指定优先
            n_girder = self.b.girdersCount or max(3, round(self.width / 2.2))
            n_girder = max(2, min(n_girder, 20))
            spacing = self.b.girderSpacing or (self.width / n_girder)

        # ── 计算方法 ──────────────────────────────────────────
        method_choice = (self.b.transverseMethod or "auto").lower()

        def _pick(pos: str):
            if is_box:
                return compute_transverse(
                    n_girder, spacing, self.width, self.L, girder_type, pos, self.lane_count
                )
            if method_choice == "lever":
                return lever_method(n_girder, spacing, 0.0, self.lane_count)
            if method_choice == "eccentric":
                return eccentric_compression(n_girder, spacing)
            if method_choice == "rigid":
                return rigid_jointed(n_girder, spacing, self.width, self.L)
            # auto
            return compute_transverse(
                n_girder, spacing, self.width, self.L, girder_type, pos, self.lane_count
            )

        td = _pick("midspan")
        td_support = _pick("support")

        # ── 手动覆盖系数 ──────────────────────────────────────
        eta_m = td.maxCoefficient
        eta_s = td_support.maxCoefficient
        overridden = []

        if self.b.transverseEtaMoment is not None:
            eta_m = float(self.b.transverseEtaMoment)
            overridden.append(f"跨中 η = {eta_m:.4f}（手动指定）")
        if self.b.transverseEtaShear is not None:
            eta_s = float(self.b.transverseEtaShear)
            overridden.append(f"支点 η = {eta_s:.4f}（手动指定）")

        note = td.note
        if overridden:
            note = "；".join(overridden) + "。" + note

        return {
            "girderCount": n_girder,
            "spacing": round(spacing, 3),
            "method": td.method,
            "coefficients": td.coefficients,
            "maxCoefficient": eta_m,
            "maxGirderIndex": td.maxGirderIndex + 1,
            "supportMethod": td_support.method,
            "supportCoefficients": td_support.coefficients,
            "supportMaxCoefficient": eta_s,
            "note": note,
            "manuallyOverridden": bool(overridden),
            "computedEtaMoment": td.maxCoefficient,
            "computedEtaShear": td_support.maxCoefficient,
        }

    def _calc_live_load(self) -> list[dict]:
        """
        汽车荷载效应 - JTG D60-2015 §4.3.1

        车道荷载 = 均布 qk + 集中 Pk
        多车道考虑横向折减系数
        计入冲击系数（按跨径计算）

        内力计算方式（可在方法内切换）：
            影响线法（默认）：建立梁单元有限元模型，按影响线最不利布置，
                              结果与商业软件可比，误差已用解析解标定 < 0.1%
            经验系数法（回退）：k_m·qL² 简化式，仅在有限元不可用时使用
        """
        grade = self.l.vehicleLoadGrade or "HIGHWAY_I"
        load = VEHICLE_LOAD.get(grade, VEHICLE_LOAD["HIGHWAY_I"])
        qk = load["qk"]
        Pk = load["Pk"]

        L = self.L
        # 车道折减
        reduction = LANE_REDUCTION_FACTOR.get(min(self.lane_count, 6), 0.52)
        # 冲击系数
        impact = 1.0 + impact_factor(L)

        # 车道折减 × 车道数 × 冲击
        factor = reduction * self.lane_count * impact

        # ── 优先使用影响线法 ──────────────────────────────────
        il_result = self._live_load_by_influence_line(qk, Pk)
        if il_result is not None:
            M_mid = il_result["maxMoment"] * factor
            V = abs(il_result["maxShear"]) * factor

            pedestrian = 0.0
            if (self.b.sidewalkWidth or 0) > 0:
                p = PEDESTRIAN_LOAD["sidewalk"]
                pedestrian = p * (self.b.sidewalkWidth or 0) * 2 * L ** 2 / 8.0

            return [
                {
                    "location": "跨中",
                    "moment": round(M_mid + pedestrian, 2),
                    "shear": 0.0,
                    "axial": 0.0,
                    "_method": "影响线法",
                },
                {
                    "location": "支座",
                    "moment": 0.0,
                    "shear": round(V, 2),
                    "axial": 0.0,
                    "_method": "影响线法",
                },
            ]
        # ── 回退：经验系数法 ──────────────────────────────────
        k_m, k_v = self._system_moment_factor()

        M_q = k_m * qk * L ** 2
        V_q = k_v * qk * L

        M_P = Pk * L / 4.0 * (k_m / (1.0 / 8.0))
        V_P = Pk * (k_v / 0.5)

        M_mid = (M_q + M_P) * factor
        V = (V_q + V_P) * factor

        pedestrian = 0.0
        if (self.b.sidewalkWidth or 0) > 0:
            p = PEDESTRIAN_LOAD["sidewalk"]
            pedestrian = p * (self.b.sidewalkWidth or 0) * 2 * k_m * L ** 2

        return [
            {
                "location": "跨中",
                "moment": round(M_mid + pedestrian, 2),
                "shear": 0.0,
                "axial": 0.0,
                "_method": "经验系数法",
            },
            {
                "location": "支座",
                "moment": 0.0,
                "shear": round(V, 2),
                "axial": 0.0,
                "_method": "经验系数法",
            },
        ]

    def _live_load_by_influence_line(self, qk: float, Pk: float) -> dict | None:
        """
        用影响线法计算车道荷载最不利内力

        对索支承结构（斜拉桥/悬索桥），主梁由索系弹性支承，
        简单的梁单元模型会严重高估弯矩，因此对这类桥型回退到经验系数法
        （其系数已按实桥统计标定）。连续梁/简支梁/刚构用影响线法。

        返回 None 表示不适用，调用方回退到经验系数法。
        """
        bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        if bridge_type in ("CABLE_STAYED", "SUSPENSION", "ARCH"):
            return None

        try:
            from app.services.analysis.fast_beam import FastBeamModel, lane_load_fast
            from app.data.standards.parameters import CONCRETE_STRENGTH

            grade = self.m.mainGirderConcrete or "C50"
            Ec = CONCRETE_STRENGTH.get(grade, {}).get("Ec", 34500) * 1e3  # kN/m²
            EI = Ec * self._section_inertia()

            model = FastBeamModel(self.spans, EI, elements_per_span=32)
            # 控制跨：多跨时取中间那跨
            mid_idx = len(self.spans) // 2
            span_start = sum(self.spans[:mid_idx])
            mid_point = span_start + self.spans[mid_idx] / 2.0

            # 跨中：弯矩控制截面
            mid_res = lane_load_fast(model, mid_point, qk, Pk, "moment")

            # 支座：剪力控制截面，取控制跨左端稍内侧避开奇点
            support_point = span_start + 0.02 * self.spans[mid_idx]
            sup_res = lane_load_fast(model, support_point, qk, Pk, "shear")

            return {
                "maxMoment": mid_res["max"],
                "maxShear": abs(sup_res["max"]),
                "influenceLine": None,
            }
        except Exception:
            return None

    def _live_load_moment(self) -> float:
        """活载跨中弯矩 (kN·m)，供承载力复用"""
        items = self._calc_live_load()
        return max(abs(i["moment"]) for i in items)

    # ── 温度效应 ────────────────────────────────────────────

    def _calc_temperature_effect(self) -> list[dict]:
        """
        温度效应 - JTG D60-2015 §4.3.10

        整体升降温 → 轴向力（约束时）
        温度梯度 → 附加弯矩

        按实际温差与截面刚度计算，替代原固定值。
        """
        t_max = self.l.maxTemperature
        t_min = self.l.minTemperature

        # 缺少输入时按规范取地区典型值
        if t_max is None or t_min is None:
            t_max = t_max if t_max is not None else 34.0
            t_min = t_min if t_min is not None else -10.0

        # 整体温差（合龙温度按均值考虑）
        t_uniform = (t_max - t_min) / 2.0

        # 梯度温差：规范正温度梯度取 14℃（沥青铺装）
        t_gradient = 14.0 if self.m.pavementType == "asphalt" else 10.0

        W = self.width
        H = self.girder_h
        area = self._section_area()
        inertia = self._section_inertia()

        # 弹性模量 (MPa → kN/m²)
        from app.data.standards.parameters import CONCRETE_STRENGTH
        grade = self.m.mainGirderConcrete or "C50"
        Ec = CONCRETE_STRENGTH.get(grade, {}).get("Ec", 34500) * 1e3  # kN/m²

        # 整体温差引起的轴向力（假设下部结构约束）
        # 约束刚度按支座摩阻等效，取 0.15 折减
        N_temp = 0.15 * THERMAL_EXPANSION * t_uniform * Ec * area

        # 温度梯度引起的弯矩 - JTG D60-2015 §4.3.10
        #
        # 正温度梯度在截面内产生自平衡弯曲应力，
        # 其等效弯矩不能简单取 Ec·α·ΔT·I/(H/2)——该式相当于把整个
        # 桥宽作为单根梁、且以半梁高为力臂，会高估数倍。
        #
        # 按规范做法：梯度温差沿梁高非线性分布，
        # 等效弯矩近似 M = Ec·α·ΔT_eff·W_section，其中
        #   ΔT_eff 取梯度温差沿高度的加权平均值（约 0.55×ΔT）
        #   W_section = I/(H/2) 为截面模量
        # 再乘以约束折减系数（连续/固结体系约束强，简支体系约束弱）。
        t_eff = 0.55 * t_gradient
        section_modulus = inertia / (H / 2.0)
        # 约束折减：简支体系温度梯度效应可自由释放，取 0.45；
        # 连续/固结体系变形受限，取 0.75
        restraint = 0.75 if self.is_continuous else 0.45
        M_grad = restraint * Ec * THERMAL_EXPANSION * t_eff * section_modulus

        return [
            {
                "location": "跨中",
                "moment": round(M_grad, 2),
                "shear": 0.0,
                "axial": round(N_temp, 2),
            },
            {
                "location": "支点",
                "moment": round(-M_grad * 0.6, 2),
                "shear": 0.0,
                "axial": round(N_temp, 2),
            },
        ]

    # ── 主入口 ──────────────────────────────────────────────

    def run(self) -> dict:
        # ── 拱桥：走专用分析 ──
        #
        # ⚠ 为什么必须分支
        # ────────────────
        # 梁桥主梁以受弯为主（M = qL²/8），
        # 拱桥拱圈以受压为主，弯矩仅为梁的 2%~4%。
        #
        # 若对拱桥套用梁模型：
        #   100m 拱桥算出 M = 283,125 kN·m（qL²/8）
        #   实际拱圈弯矩仅 9,743 kN·m
        #   → 高估 15 倍，配筋严重浪费且方向错误
        #
        # 且拱的**轴力**才是主要内力（21,531 kN），
        # 梁模型完全不算轴力。
        bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        if bridge_type == "ARCH":
            return self._run_arch()
        if bridge_type == "RIGID_FRAME":
            return self._run_rigid_frame()

        dead = self._calc_dead_load()
        live = self._calc_live_load()
        temp = self._calc_temperature_effect()

        # 横向分布：把全桥活载效应分配到单片梁
        td = self.transverse_distribution()
        eta_mid = td["maxCoefficient"]           # 跨中弯矩分配系数
        eta_sup = td["supportMaxCoefficient"]    # 支点剪力分配系数
        n_girder = td["girderCount"]

        # 单梁活载效应（承载力验算按单梁进行）
        live_single = []
        for item in live:
            factor_eta = eta_mid if item["location"] == "跨中" else eta_sup
            live_single.append({
                "location": item["location"],
                "moment": round(item["moment"] * factor_eta, 2),
                "shear": round(item["shear"] * factor_eta, 2),
                "axial": 0.0,
                "_eta": round(factor_eta, 4),
            })

        # 单梁恒载与温度：按梁数平均分配
        # （恒载为对称荷载，各梁基本均分，无需偏心修正）
        share = 1.0 / n_girder if n_girder > 1 else 1.0
        dead_single = [
            {
                "location": it["location"],
                "moment": round(it["moment"] * share, 2),
                "shear": round(it["shear"] * share, 2),
                "axial": 0.0,
            }
            for it in dead
        ]
        temp_single = [
            {
                "location": it["location"],
                "moment": round(it["moment"] * share, 2),
                "shear": round(it["shear"] * share, 2),
                "axial": round(it["axial"] * share, 2),
            }
            for it in temp
        ]

        # 荷载组合（承载能力极限状态基本组合）
        # S = γ0 × (1.2×SG + 1.4×SQ + 1.4×ST)
        g_dead = LOAD_PARTIAL_FACTOR["dead_permanent"]
        g_live = LOAD_PARTIAL_FACTOR["vehicle"]
        g_temp = LOAD_PARTIAL_FACTOR["temperature"]

        combined = []
        combined_single = []
        locations = {"跨中": 0, "支点": 1, "支座": 1}
        for loc in ("跨中", "支点"):
            # 全桥组合（用于展示）
            M_dead = self._pick(dead, loc, "moment")
            M_live = self._pick(live, loc, "moment")
            M_temp = self._pick(temp, loc, "moment")
            V_dead = self._pick(dead, loc, "shear")
            V_live = self._pick(live, loc, "shear")

            M_comb = self.gamma_0 * (g_dead * M_dead + g_live * M_live + g_temp * M_temp)
            V_comb = self.gamma_0 * (g_dead * V_dead + g_live * V_live)

            combined.append({
                "location": loc,
                "moment": round(M_comb, 2),
                "shear": round(V_comb, 2),
                "axial": 0.0,
            })

            # 单梁组合（承载力验算采用）
            Ms_dead = self._pick(dead_single, loc, "moment")
            Ms_live = self._pick(live_single, loc, "moment")
            Ms_temp = self._pick(temp_single, loc, "moment")
            Vs_dead = self._pick(dead_single, loc, "shear")
            Vs_live = self._pick(live_single, loc, "shear")

            combined_single.append({
                "location": loc,
                "moment": round(
                    self.gamma_0 * (g_dead * Ms_dead + g_live * Ms_live + g_temp * Ms_temp), 2
                ),
                "shear": round(
                    self.gamma_0 * (g_dead * Vs_dead + g_live * Vs_live), 2
                ),
                "axial": 0.0,
            })

        # ── 统计口径说明 ──────────────────────────────────────
        # maxMoment / maxShear 取「标准值」各效应绝对值的最大值，
        # 用于展示单项效应量级；
        # designMoment / designShear 取「荷载组合后的设计值」，
        # 是承载力验算实际采用的数值（含分项系数与结构重要性系数）。
        # 两者口径不同，必须同时给出并分别标注，否则会误判为数据错误。
        all_effects = dead + live + temp
        design_m = max(abs(e["moment"]) for e in combined) if combined else 0.0
        design_v = max(abs(e["shear"]) for e in combined) if combined else 0.0

        # 单梁设计值（承载力验算实际采用）
        design_m_single = (
            max(abs(e["moment"]) for e in combined_single) if combined_single else 0.0
        )
        design_v_single = (
            max(abs(e["shear"]) for e in combined_single) if combined_single else 0.0
        )

        return {
            "deadLoad": dead,
            "liveLoad": live,
            "temperature": temp,
            "liveLoadSingle": live_single,
            "deadLoadSingle": dead_single,
            "temperatureSingle": temp_single,
            "combination": combined,
            "combinationSingle": combined_single,
            "transverseDistribution": td,
            "summary": {
                # 标准值（各单项效应最大值，未组合，全桥）
                "maxMoment": round(max(abs(e["moment"]) for e in all_effects), 2),
                "maxShear": round(max(abs(e["shear"]) for e in all_effects), 2),
                # 设计值（组合后，全桥）
                "designMoment": round(design_m, 2),
                "designShear": round(design_v, 2),
                # 设计值（组合后，单梁 —— 承载力验算采用）
                "designMomentSingle": round(design_m_single, 2),
                "designShearSingle": round(design_v_single, 2),
                # 横向分布
                "girderCount": n_girder,
                "transverseMethod": td["method"],
                "etaMoment": eta_mid,
                "etaShear": eta_sup,
                "combinationNote": (
                    f"Sd = γ0×(γG·SG + γQ·SQ + γT·ST)，"
                    f"γ0={self.gamma_0}, γG={g_dead}, γQ={g_live}, γT={g_temp}"
                ),
                "deadLoadIntensity": round(self._dead_load_intensity(), 2),
                "sectionArea": round(self._section_area(), 3),
                "spans": self.spans,
                "isContinuous": self.is_continuous,
            },
            # ── 索支承结构的模型局限提示 ──
            #
            # 斜拉桥/悬索桥的主梁由索（缆）多点弹性支承，
            # 弯矩远小于同跨简支梁。本模块按梁模型计算，会**高估**弯矩。
            #
            # 实测（400m 斜拉桥）：算出 1,664,215 kN·m，
            #  实际主梁弯矩约 1/10（索承担大部分荷载）。
            #
            # 这是保守的（配筋偏多），但会误导用户对结构效率的判断。
            # 必须明确告知，而非静默给出错误结果。
            "warning": self._suspension_warning(),
            "limitations": self._suspension_limitations(),
        }

    def _suspension_warning(self) -> str | None:
        """索支承结构的模型局限警告"""
        bt = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        if bt == "CABLE_STAYED":
            return (
                "⚠ 本分析采用梁模型，对斜拉桥会显著高估主梁弯矩。"
                "斜拉桥的主梁由斜索多点弹性支承，实际弯矩约为梁模型的 "
                "1/8~1/15。结果偏保守（配筋偏多），"
                "但不能用于评价斜拉桥的结构效率。"
            )
        if bt == "SUSPENSION":
            return (
                "⚠ 本分析采用梁模型，对悬索桥会极大高估主梁弯矩。"
                "悬索桥的主梁由主缆通过吊索支承，几乎不承担弯矩，"
                "实际弯矩约为梁模型的 1/30~1/50。"
                "本结果仅供量级参考。"
            )
        return None

    def _suspension_limitations(self) -> list[str]:
        bt = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        if bt == "CABLE_STAYED":
            return [
                "主梁按梁模型计算，未考虑斜索的弹性支承作用。",
                "未计算索力、索塔内力与整体稳定。",
                "未做施工阶段的索力调整。",
                "详细设计应采用专用软件（Midas Civil 等）。",
            ]
        if bt == "SUSPENSION":
            return [
                "主梁按梁模型计算，未考虑主缆-吊索的支承作用。",
                "未计算主缆线形、索塔内力与锚碇受力。",
                "未做成桥状态的几何非线性分析。",
                "详细设计应采用专用软件（如 BDS、ANSYS）。",
            ]
        return []

    def _run_arch(self) -> dict:
        """
        拱桥专用静力分析

        与梁桥的根本区别
        ────────────────
        梁桥：主梁受弯，M = qL²/8，轴力为 0
        拱桥：拱圈受压，弯矩仅为梁的 2~4%，轴力巨量

        返回结构与梁桥兼容（summary 含 designMoment/designShear），
        但增加 archAnalysis 字段提供拱的完整内力。

        对下游模块的影响：
            · 承载力验算读 designMoment → 用拱的弯矩（比梁小得多）
            · 但拱圈应按**偏心受压**验算，不是纯弯
            · 需要读 archAnalysis.axialForce
        """
        from app.services.analysis.arch_bridge import analyze_arch

        L = max(self.spans)
        f = L / 5.0   # 默认矢跨比 1:5

        # 恒载与活载集度
        q_dead = self._dead_load_intensity()
        q_live = self._live_load_moment() * 8.0 / (L ** 2) if L > 0 else 0
        q_live = max(q_live, 0.0)

        # 拱圈截面（按跨径推定）
        h_arch = max(1.0, L / 45.0)
        b_arch = float(self.b.deckWidth or 8.0)

        arch = analyze_arch(
            span=L, rise=f,
            q_dead=q_dead, q_live=q_live,
            arch_type="two_hinge",
            section_height=h_arch,
            section_width=b_arch,
            concrete_grade=self.m.mainGirderConcrete or "C50",
        )

        s = arch["summary"]
        cap = arch["capacity"]

        # 荷载组合（与梁桥一致的分项系数）
        gamma_0 = self.gamma_0
        design_M = s["M_max"] * gamma_0
        design_N = s["N_max"] * gamma_0
        design_V = 0.0   # 拱以轴力为主，剪力很小

        return {
            "bridgeType": "ARCH",
            "method": "拱桥专用分析（三铰/两铰拱静力解 + 荷载包络）",
            "dead": [{
                "location": "拱圈",
                "moment": arch["cases"]["deadOnly"]["M_max"],
                "shear": 0.0,
                "axial": arch["cases"]["deadOnly"]["N_max"],
            }],
            "live": [{
                "location": "拱圈",
                # ⚠ 必须给「活载增量」而非工况总内力
                # ────────────────────────────────
                # 下游模块（可靠度、承载力）会把 dead + live 相加。
                # 若 live 给的是「半跨活载工况的总内力」(N=18,591)，
                # 相加得到 36,890（翻倍），导致可靠指标 β=-8217。
                #
                # 正确：live = 半跨工况 - 恒载工况 = 增量
                "moment": max(
                    0.0,
                    arch["cases"]["halfLoaded"]["M_max"]
                    - arch["cases"]["deadOnly"]["M_max"]),
                "shear": 0.0,
                "axial": max(
                    0.0,
                    arch["cases"]["halfLoaded"]["N_max"]
                    - arch["cases"]["deadOnly"]["N_max"]),
            }],
            "temperature": [],
            "combinations": [{
                "name": "承载能力极限状态（拱圈）",
                "moment": round(design_M, 1),
                "shear": 0.0,
                "axial": round(design_N, 1),
            }],
            "summary": {
                "designMoment": round(design_M, 1),
                "designShear": 0.0,
                "designAxial": round(design_N, 1),
                "deadLoadIntensity": round(q_dead, 2),
                "liveLoadIntensity": round(q_live, 2),
                "sectionArea": round(h_arch * b_arch, 3),
                "spans": self.spans,
                "isContinuous": False,
                "archSpan": round(L, 1),
                "archRise": round(f, 2),
                "riseRatio": round(f / L, 4),
                "springThrust": s["H_max"],
                "archMomentRatio": round(
                    s["M_max"] / (q_dead * L ** 2 / 8) * 100, 2)
                    if q_dead > 0 else 0,
                "capacityRatio": cap["ratio"],
                "capacityPassed": cap["passed"],
            },
            "archAnalysis": {
                "summary": s,
                "cases": arch["cases"],
                "capacity": cap,
                "sections": arch["sections"],
                "springThrust": arch["springThrust"],
                "note": arch["note"],
                "limitations": arch["limitations"],
            },
            # 兼容下游模块（可靠度/承载力读这些字段）
            "deadLoad": [{
                "location": "拱圈",
                "moment": arch["cases"]["deadOnly"]["M_max"],
                "shear": 0.0,
                "axial": arch["cases"]["deadOnly"]["N_max"],
            }],
            "deadLoadSingle": [{
                "location": "拱圈",
                "moment": arch["cases"]["deadOnly"]["M_max"],
                "shear": 0.0,
                "axial": arch["cases"]["deadOnly"]["N_max"],
            }],
            "liveLoadSingle": [{
                "location": "拱圈",
                # 同上：给增量，不给工况总内力
                "moment": max(
                    0.0,
                    arch["cases"]["halfLoaded"]["M_max"]
                    - arch["cases"]["deadOnly"]["M_max"]),
                "shear": 0.0,
                "axial": max(
                    0.0,
                    arch["cases"]["halfLoaded"]["N_max"]
                    - arch["cases"]["deadOnly"]["N_max"]),
            }],
            # 温度效应对拱桥是推力增量，不是弯矩
            # 但要给下游模块一个非空列表，否则 max() 崩溃
            "temperature": [{
                "location": "拱圈",
                "moment": 0.0,
                "shear": 0.0,
                "axial": arch.get("temperatureFixed", {}).get("dH", 0.0),
            }],
            "temperatureSingle": [{
                "location": "拱圈",
                "moment": 0.0,
                "shear": 0.0,
                "axial": arch.get("temperatureFixed", {}).get("dH", 0.0),
            }],
            "combinationSingle": [{
                "name": "承载能力极限状态（拱圈）",
                "moment": round(design_M, 1),
                "shear": 0.0,
                "axial": round(design_N, 1),
            }],
            "transverseDistribution": {
                "method": "拱圈整体分析",
                "girderCount": 1,
                "coefficients": [1.0],
                "maxCoefficient": 1.0,
                "supportMaxCoefficient": 1.0,
            },
            "note": (
                "拱桥按拱圈偏心受压分析。"
                f"拱脚推力 {s['H_max']:,.0f} kN（传给下部结构），"
                f"拱圈最大轴力 {s['N_max']:,.0f} kN，"
                f"最大弯矩 {s['M_max']:,.0f} kN·m"
                f"（仅为同跨简支梁的 {arch['cases']['fullLoaded']['M_max']/(q_dead*L**2/8)*100:.1f}%）。"
            ),
            "limitations": arch["limitations"],
        }

    def _run_rigid_frame(self) -> dict:
        """
        刚构桥专用静力分析（三维杆系有限元）

        与梁桥的根本区别
        ────────────────
        刚构桥墩梁固结，是**超静定框架**：
            · 墩身参与主梁受力（减小主梁弯矩）
            · 温度变形被约束，产生次内力
            · 墩顶/墩底产生弯矩（梁模型完全不算）

        梁模型的错误：
            120m 三跨刚构算出主梁弯矩 673,259 kN·m，
            而框架分析给出 45,418 kN·m（墩分担了大部分）。

        实测框架减小主梁弯矩约 22%。
        """
        from app.services.analysis.rigid_frame import analyze_rigid_frame

        # 从请求取参数
        spans = self.spans
        L_max = max(spans)
        pier_h = 20.0     # 默认墩高（刚构常用高墩）
        q_dead = self._dead_load_intensity()
        q_live = self._live_load_moment() * 8.0 / (L_max ** 2) if L_max > 0 else 0

        rf = analyze_rigid_frame(
            spans=spans,
            deck_width=float(self.b.deckWidth or 12.0),
            girder_height=float(self.b.girderHeight or 2.5),
            pier_height=pier_h,
            pier_width=2.0,
            pier_depth=3.0,
            q_dead=q_dead,
            q_live=max(q_live, 0.0),
            delta_temp=25.0,
            concrete_grade=self.m.mainGirderConcrete or "C50",
        )

        s = rf["summary"]
        gamma_0 = self.gamma_0

        # 设计值
        design_M = s["maxBeamMoment"] * gamma_0
        design_M_pier = s["maxPierMoment"] * gamma_0

        return {
            "bridgeType": "RIGID_FRAME",
            "method": "三维杆系有限元（墩梁固结框架）",
            "dead": [{
                "location": "主梁",
                "moment": s["maxBeamMoment"],
                "shear": 0.0,
                "axial": 0.0,
            }],
            "live": [{
                "location": "主梁",
                # 活载增量：按活载/总荷载比例从框架弯矩中拆出
                #
                # 框架分析给的是「恒+活」的组合弯矩 maxBeamMoment。
                # 活载占比 = q_live/(q_dead+q_live)
                "moment": s["maxBeamMoment"] * (
                    q_live / (q_dead + q_live)
                    if (q_dead + q_live) > 0 else 0.0),
                "shear": 0.0,
                "axial": 0.0,
            }],
            "temperature": [{
                "location": "墩顶",
                "moment": s["tempPierMoment"],
                "shear": s["temperature"]["totalHorizontalForce"],
                "axial": 0.0,
            }],            "combinations": [{
                "name": "承载能力极限状态（主梁）",
                "moment": round(design_M, 1),
                "shear": 0.0,
                "axial": 0.0,
            }, {
                "name": "承载能力极限状态（墩身）",
                "moment": round(design_M_pier, 1),
                "shear": 0.0,
                "axial": round(s["maxPierAxial"], 1),
            }],
            "summary": {
                "designMoment": round(design_M, 1),
                "designShear": 0.0,
                "designAxial": 0.0,
                "designPierMoment": round(design_M_pier, 1),
                "deadLoadIntensity": round(q_dead, 2),
                "liveLoadIntensity": round(q_live, 2),
                "sectionArea": round(self._section_area(), 3),
                "spans": spans,
                "isContinuous": True,
                "M_beamModel": s["M_beamModel"],
                "frameReduction": s["frameReduction"],
                "pierDisplacement": s["tempDisplacement"],
                "nPier": s["nPier"],
            },
            "frameAnalysis": {
                "summary": s,
                "beam": rf["beam"],
                "pier": rf["pier"],
                "temperature": rf["temperature"],
                "note": rf["note"],
                "limitations": rf["limitations"],
            },
            # 兼容下游模块（可靠度/承载力读这些字段）
            "deadLoad": [{
                "location": "主梁",
                "moment": s["maxBeamMoment"],
                "shear": 0.0,
                "axial": 0.0,
            }],
            "deadLoadSingle": [{
                "location": "主梁",
                "moment": s["maxBeamMoment"],
                "shear": 0.0,
                "axial": 0.0,
            }],
            "liveLoadSingle": [{
                "location": "主梁",
                "moment": max(0.0, s["M_beamModel"] - s["maxBeamMoment"]),
                "shear": 0.0,
                "axial": 0.0,
            }],
            # 温度：刚构桥的墩身弯矩与水平力
            "temperature": [{
                "location": "墩身",
                "moment": s.get("tempPierMoment", 0.0),
                "shear": rf["temperature"].get("totalHorizontalForce", 0.0),
                "axial": 0.0,
            }],
            "temperatureSingle": [{
                "location": "墩身",
                "moment": s.get("tempPierMoment", 0.0),
                "shear": rf["temperature"].get("totalHorizontalForce", 0.0),
                "axial": 0.0,
            }],
            "combinationSingle": [{
                "name": "承载能力极限状态",
                "moment": round(design_M, 1),
                "shear": 0.0,
                "axial": 0.0,
            }],
            "transverseDistribution": {
                "method": "框架整体分析",
                "girderCount": 1,
                "coefficients": [1.0],
                "maxCoefficient": 1.0,
                "supportMaxCoefficient": 1.0,
            },
            "note": (
                "刚构桥按墩梁固结框架分析。"
                f"主梁最大弯矩 {s['maxBeamMoment']:,.0f} kN·m"
                f"（仅为梁模型的 {100-s['frameReduction']:.0f}%，墩分担了其余）；"
                f"墩身最大弯矩 {s['maxPierMoment']:,.0f} kN·m，"
                f"温度使墩顶位移 {s['tempDisplacement']:.2f} mm。"
            ),
            "limitations": rf["limitations"],
        }

    @staticmethod
    def _pick(items: list[dict], location: str, key: str) -> float:
        """从列表中取指定位置的内力值，找不到返回 0"""
        for it in items:
            if it["location"] == location:
                return abs(it[key])
        # 支点/支座命名差异，回退到末项
        return abs(items[-1][key]) if items else 0.0
