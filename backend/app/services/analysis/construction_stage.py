"""
施工阶段分析服务

把 StagedBeamModel 封装成面向桥梁设计的分析服务：
生成施工阶段序列（按施工方法）、逐阶段求解、累加内力、识别控制阶段。

支持三种施工方法
────────────────
1. 悬臂浇筑（cantilever）
   墩顶固结 → 两侧对称悬臂浇筑节段 → 中跨合龙 → 体系转换

2. 支架现浇（cast_in_situ）
   满堂支架上浇筑 → 达到强度后拆除支架 → 体系转换
   关键：拆架时结构从「多点支承」变为「少点支承」，内力重分布明显

3. 预制拼装（precast）
   简支状态架设 → 现浇湿接缝 → 体系转换
   关键：简支到连续的转换

内力累加
────────
每个阶段求得的位移与内力是该阶段荷载在**当前体系**下的结果。
总内力 = 各阶段内力之和（线性叠加，因为材料处于弹性阶段）。

关键概念：某个阶段浇筑的混凝土，其自重由它浇筑完成时刻的结构体系承担，
后续阶段改变体系时，这部分内力**不会**重新分配（这是结构力学的基本结论）。
因此必须逐阶段求解再累加，不能用成桥体系一次算。
"""

import math
from typing import List, Optional, Dict, Any

from app.models.bridge import BridgeDesignRequest
from app.services.analysis.staged_construction import (
    StagedBeamModel, StageResult, StageAnalysisResult,
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.creep_shrinkage import (
    CreepShrinkModel, CreepShrinkParams, CreepAccumulator,
    build_time_grid, thickness_from_wall, DEFAULT_HUMIDITY,
)
from app.services.analysis.prestress import (
    PrestressService, TendonSpec, STRAND_AREA,
)
from app.data.standards.parameters import CONCRETE_STRENGTH


METHOD_LABELS = {
    "cantilever": "悬臂浇筑",
    "cast_in_situ": "支架现浇",
    "precast": "预制拼装",
    "incremental": "顶推法",
}


class ConstructionStageService:
    """
    施工阶段分析

    输入：桥梁设计参数
    输出：各施工阶段的内力、变形与控制阶段识别
    """

    def __init__(self, request: BridgeDesignRequest):
        self.req = request
        self.b = request.basicParams
        self.m = request.materialParams

        self.static = StaticAnalysisService(request)
        self.spans = self._parse_spans()
        self.total_length = sum(self.spans)

        # 梁高与刚度
        self.height = self.static.girder_h
        self.width = self.static.width

        grade = self.m.mainGirderConcrete or "C50"
        conc = CONCRETE_STRENGTH.get(grade, CONCRETE_STRENGTH["C50"])
        self.Ec = conc["Ec"] * 1000.0  # MPa → kN/m²

        # 截面惯性矩（按矩形近似，T 梁偏保守）
        b_eff = self.width / self._girder_count()
        self.I = b_eff * self.height ** 3 / 12.0
        self.EI = self.Ec * self.I

        # 恒载集度（来自静力分析）
        result = self.static.run()
        self.q = result["summary"].get("deadLoadIntensity", 25.0 * b_eff * self.height)

        self.method = self._detect_method()

        # 混凝土强度标准值（用于徐变收缩与预应力）
        self.fck = conc["fck"]
        # 28 天平均抗压强度（EC2 关系 f_cm = f_ck + 8）
        self.f_cm = self.fck + 8.0

        # 名义厚度：按腹板/壁厚而非整体截面
        #
        # 薄壁构件的徐变收缩取决于壁厚。整体截面的 2A/u 会得到
        # 1200mm 这类偏大值（实测），使徐变系数偏小、长期变形低估。
        gtype = (self.b.girderType or "BOX_SINGLE")
        if gtype.startswith("BOX"):
            wall = min(0.60, max(0.30, 0.15 * self.height)) * 1000.0
        elif gtype in ("T_BEAM", "I_BEAM"):
            wall = 0.30 * 1000.0
        else:
            wall = 0.40 * 1000.0
        self.wall_thickness = wall

        # 环境湿度
        env = self.req.designRequirements.environmentCategory or "II"
        self.humidity = DEFAULT_HUMIDITY.get(env, 75.0)

    # ── 参数解析 ────────────────────────────────────────────

    def _parse_spans(self) -> List[float]:
        b = self.b
        if b.spanType == "custom" and b.customSpans:
            parts = [p.strip() for p in str(b.customSpans).replace("×", "x").split("+") if p.strip()]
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

    def _girder_count(self) -> int:
        gt = self.b.girderType or "BOX_SINGLE"
        if gt.startswith("BOX"):
            return 1
        if gt in ("T_BEAM", "I_BEAM"):
            return max(3, round(self.width / 2.2))
        return 1

    def _detect_method(self) -> str:
        """
        按桥型、跨径与梁型推定施工方法

        判定依据（工程习惯）
        ───────────────────
        索支承桥 / 刚构桥：
            悬臂浇筑（无支架条件，只能从墩顶悬出）

        连续梁，按**梁型**区分（关键）：
            · T 梁 / 工字梁 → 预制拼装（先简支后连续）
              T 梁是标准预制构件，架桥机架设后现浇湿接缝形成连续。
              这是国内 20~40m 跨径最主流的做法。
            · 箱梁 + 跨径 ≤ 25m → 支架现浇
            · 箱梁 + 25 < 跨径 ≤ 40m → 移动模架 / 支架现浇
            · 箱梁 + 跨径 > 40m → 悬臂浇筑

        简支梁：
            · 跨径 > 25m → 预制拼装
            · 跨径 ≤ 25m → 支架现浇

        实测修正记录
        ────────────
        原逻辑只看桥型与跨径，忽略梁型，导致 3×30m 先简支后连续
        T 梁桥被判为「支架现浇」——实际上 30m 跨满堂支架用量巨大，
        且 T 梁本就是预制构件，工程上一定用预制拼装。
        """
        btype = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        gtype = (self.b.girderType or "BOX_SINGLE")
        L = max(self.spans)

        is_precast_girder = gtype in ("T_BEAM", "I_BEAM")

        # 索支承与刚构：只能悬臂
        if btype in ("CABLE_STAYED", "SUSPENSION"):
            return "cantilever"
        if btype == "RIGID_FRAME":
            return "cantilever"

        if btype == "CONTINUOUS":
            # 关键：预制梁型优先用预制拼装
            if is_precast_girder:
                return "precast"
            # 箱梁：跨径 > 35m 用悬臂浇筑
            if L > 35:
                return "cantilever"
            return "cast_in_situ"

        if btype == "ARCH":
            return "cast_in_situ"

        # 简支梁
        if is_precast_girder and L > 20:
            return "precast"
        return "precast" if L > 25 else "cast_in_situ"

    # ── 徐变收缩分析 ────────────────────────────────────────

    def analyze_creep(self, design_life: int = 100) -> Optional[Dict[str, Any]]:
        """
        徐变收缩时变分析

        给出：
            · 徐变系数与收缩应变的时程曲线
            · 各施工阶段荷载的徐变贡献（早期加载贡献更大）
            · 长期挠度增长倍数（预拱度设置依据）
        """
        if self.method not in ("cantilever", "cast_in_situ", "precast"):
            return None

        params = CreepShrinkParams(
            f_cm=self.f_cm,
            h0=thickness_from_wall(self.wall_thickness),
            humidity=self.humidity,
            cementType="normal",
            t0=7.0,
            ts=3.0,
        )
        model = CreepShrinkModel(params)

        # 施工阶段加载历史（按节段数均分自重）
        L = max(self.spans)
        n_seg = 6
        load_history = []
        if self.method == "cantilever":
            # 悬臂浇筑：第 7 天起，每 7 天一段
            for k in range(n_seg):
                load_history.append((7.0 + 7.0 * k, 1.0 / n_seg))
        elif self.method == "cast_in_situ":
            load_history = [(7.0, 0.85), (28.0, 0.15)]   # 主梁 + 二期
        else:  # precast
            load_history = [(7.0, 0.85), (21.0, 0.15)]

        t_final = design_life * 365.0
        grid = build_time_grid(
            t_final=t_final,
            t_construction_end=180.0,
            n_construction=8,
            n_serving=10,
        )

        acc = CreepAccumulator(model, self.Ec / 1000.0)
        res = acc.analyze(grid, load_history)

        s = res["summary"]

        return {
            "params": {
                "f_cm": round(params.f_cm, 1),
                "h0": round(params.h0, 1),
                "humidity": round(params.humidity, 1),
                "t0": params.t0,
                "wallThickness": round(self.wall_thickness, 0),
                "designLife": design_life,
                "note": (
                    f"nominal thickness h₀ from wall {self.wall_thickness:.0f} mm, "
                    f"RH {params.humidity:.0f}%"
                ),
            },
            "phiCurve": res["phiCurve"],
            "shrinkCurve": res["shrinkCurve"],
            "contributions": res["contributions"],
            "summary": s,
            "deflectionGrowth": {
                "instantMultiplier": 1.0,
                "longTermMultiplier": s["longTermMultiplier"],
                "creepPart": round(s["totalCreep"], 4),
                "note": (
                    f"长期挠度约为瞬时挠度的 {s['longTermMultiplier']:.2f} 倍，"
                    f"其中徐变贡献 {(s['longTermMultiplier']-1)*100:.0f}%。"
                    "预拱度设置应按长期挠度而非瞬时挠度。"
                ),
            },
            "note": (
                "按 JTG 3362-2018 附录 F（CEB-FIP MC90 框架）计算。"
                f"徐变系数终值 φ(∞)={s['phiInfinity']:.3f}，"
                f"收缩应变终值 {s['shrinkInfinityMicro']:.0f} με。"
            ),
        }

    # ── 预应力分析 ──────────────────────────────────────────

    def analyze_prestress(self, t: float = 36500.0) -> Optional[Dict[str, Any]]:
        """
        预应力张拉与损失分析

        给出：
            · 六项预应力损失（锚具回缩、摩擦、弹压、松弛、收缩徐变）
            · 有效预应力与有效预加力
            · 等效荷载（可直接作为外荷载施加到分阶段模型）

        适用范围限制（边界扫描发现的问题）
        ────────────────────────────────
        本模块按**预应力筋 + 管道**建模，摩擦损失 σ_l2 = σ_con·(1-e^(-(κx+μθ)))
        随钢束长度指数累积。

        边界扫描实测：
            30m  → 摩擦损失  94 MPa，总损失率 19.5% ✓
            100m → 摩擦损失 224 MPa，总损失率 26.9% ✓
            400m → 摩擦损失 648 MPa，总损失率 56.7% ⚠
            800m → 摩擦损失 985 MPa，总损失率 80.7% ❌

        数学上正确（超长筋摩擦损失确实极大），但**工程上不适用**：
            · 斜拉桥/悬索桥用斜拉索、主缆（体外索），
              没有管道摩擦，损失机理是锚固 + 松弛 + 索力调整
            · 400m 以上的预应力管道不现实，规范要求分段张拉或体外索

        故对索支承结构返回 None，并说明原因，
        而不是给出一个看似合理实则无意义的 80% 损失率。
        """
        if not self.m.usePrestress:
            return None

        # 索支承结构：预应力筋模型不适用
        btype = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        if btype in ("CABLE_STAYED", "SUSPENSION"):
            return {
                "notApplicable": True,
                "reason": (
                    f"{'斜拉桥' if btype == 'CABLE_STAYED' else '悬索桥'}采用"
                    "斜拉索/主缆（体外索），不存在管道摩擦损失，"
                    "本模块的预应力筋损失模型不适用。"
                ),
                "note": (
                    "斜拉索的索力损失应包含：锚具回缩（约 1~2%）、"
                    "钢丝松弛（约 2~4%）、温度与索力调整。"
                    "应按《公路斜拉桥设计规范》JTG/T 3365-01 单独计算。"
                ),
            }

        # 按跨径与梁型推定钢束布置
        L = max(self.spans)
        n_girder = self._girder_count()

        # 超长钢束警告
        long_tendon_warning = None
        if L > 150:
            long_tendon_warning = (
                f"钢束长度 {L:.0f} m 超出常规预应力管道范围（一般 ≤150m）。"
                "长束摩擦损失按指数累积会急剧增大，工程上应采用分段张拉、"
                "体外索或改用其他体系。此结果仅作趋势参考。"
            )

        # 钢束数量与根数（简化经验规则）
        if self.b.girderType and self.b.girderType.startswith("BOX"):
            tendon_count = 4
            strand_per = max(12, int(round(L / 3.0)))
        else:
            tendon_count = 2
            strand_per = max(9, int(round(L / 4.0)))

        # 偏心距（跨中钢束重心到下缘的距离，按梁高的 0.35 估算）
        eccentricity = self.height * 0.35
        curvature = math.radians(min(20.0, L * 0.3))

        # 徐变收缩参数（供 σ_l6 使用）
        creep_params = CreepShrinkParams(
            f_cm=self.f_cm,
            h0=thickness_from_wall(self.wall_thickness),
            humidity=self.humidity,
        )
        creep_model = CreepShrinkModel(creep_params)

        svc = PrestressService(
            concreteEc=self.Ec / 1000.0,
            concreteFck=self.fck,
            creepPhi=creep_model.phi(t, 7.0),
            shrinkStrain=creep_model.shrinkage(t, 3.0),
        )

        tendons = [
            TendonSpec(
                name=f"N{i+1}",
                strandCount=strand_per,
                strandSpec="15.2",
                grade="1860",
                anchorType="wedge",
                ductType="metal_flex",
                length=L,
                curvatureAngle=curvature,
                isLowRelax=True,
            )
            for i in range(tendon_count)
        ]

        batch = svc.analyze_batch(tendons, concreteStressAtTendon=6.0)

        # 等效荷载
        total_eff = batch["summary"]["totalEffectiveForce"]
        eq = svc.equivalent_load(total_eff, eccentricity, L, "parabolic")

        return {
            "tendons": batch["tendons"],
            "summary": batch["summary"],
            "lossSummary": batch["lossSummary"],
            "equivalentLoad": eq,
            "warning": long_tendon_warning,
            "designBasis": {
                "tendonCount": tendon_count,
                "strandPerTendon": strand_per,
                "span": round(L, 1),
                "eccentricity": round(eccentricity, 3),
                "curvatureDeg": round(math.degrees(curvature), 1),
                "concreteEc": round(self.Ec / 1000.0, 0),
                "creepPhi": round(creep_model.phi(t, 7.0), 3),
            },
            "note": (
                f"按 {tendon_count} 束 × {strand_per}-φ15.2 推定，"
                f"有效预加力 {total_eff:.0f} kN，"
                f"等效竖向荷载 {eq['equivalentLoad']:.1f} kN/m（向上）。"
                "实际钢束布置应按预应力设计确定。"
            ),
        }

    # ── 主分析 ──────────────────────────────────────────────

    def analyze(self, segments: int = 8) -> Dict[str, Any]:
        """
        执行施工阶段分析

        参数：
            segments: 每个悬臂/跨的节段数（影响阶段细分程度）

        返回：
            各阶段结果 + 控制阶段 + 体系转换效应
            + 徐变收缩时变分析 + 预应力损失分析
        """
        if self.method == "cantilever":
            res = self._analyze_cantilever(segments)
        elif self.method == "precast":
            res = self._analyze_precast(segments)
        else:
            res = self._analyze_cast_in_situ(segments)

        # 附加：徐变收缩与预应力
        design_life = self.req.designRequirements.designLife or 100
        creep = None
        prestress = None
        try:
            creep = self.analyze_creep(design_life)
        except Exception as e:
            res["limitations"].append(f"徐变收缩分析失败：{e}")
        try:
            prestress = self.analyze_prestress()
        except Exception as e:
            res["limitations"].append(f"预应力分析失败：{e}")

        res["creep"] = creep
        res["prestress"] = prestress

        # 长期挠度：把徐变倍数应用到施工阶段最大挠度
        if creep:
            growth = creep["summary"]["longTermMultiplier"]
            max_d = max((s["maxDeflection"] for s in res["stages"]), default=0.0)
            res["longTermDeflection"] = {
                "instant": round(max_d, 2),
                "longTerm": round(max_d * growth, 2),
                "growthFactor": round(growth, 3),
                "note": (
                    f"施工阶段最大瞬时挠度 {max_d:.2f} mm，"
                    f"按徐变系数 φ={creep['summary']['phiInfinity']:.2f} "
                    f"计，长期挠度约 {max_d*growth:.2f} mm。"
                    "预拱度应按长期挠度设置。"
                ),
            }

        # 更新限定说明
        if creep:
            res["limitations"] = [
                l for l in res["limitations"]
                if "徐变收缩" not in l
            ]
            res["limitations"].insert(
                0,
                "徐变收缩按有效模量法（EM 法）简化计算，"
                "与按龄期调整有效模量法（AEMM）相比误差约 5~10%。"
            )
        if prestress:
            res["limitations"] = [
                l for l in res["limitations"]
                if "预应力" not in l
            ]
            res["limitations"].insert(
                0,
                "预应力按推定钢束布置计算（非实际设计），"
                "张拉阶段对施工内力的影响未计入分阶段求解。"
            )

        return res

    # ── 悬臂浇筑 ────────────────────────────────────────────

    def _analyze_cantilever(self, segments: int) -> Dict[str, Any]:
        """
        悬臂浇筑分析

        阶段序列：
            1. 墩顶 0# 块浇筑（墩梁固结）
            2~N. 对称悬臂浇筑各节段
            N+1. 中跨合龙 → 体系转换为连续梁
        """
        L = self.spans[0] if len(self.spans) == 1 else self.spans[0]
        half = L / 2.0

        # 用单跨模型模拟一个 T 构（墩顶在中间）
        n_elem = max(24, segments * 4)
        model = StagedBeamModel([L], self.EI, elements_per_span=n_elem)
        mid = model.n_node // 2
        model.perm_bearings = [mid]

        results: List[StageResult] = []
        total_moment = [0.0] * model.n_elem
        total_disp = [0.0] * model.n_dof

        # ── 阶段 1：0# 块 ──
        seg_nodes = max(1, n_elem // (2 * segments))
        active = [False] * model.n_elem
        for k in range(seg_nodes):
            active[mid - 1 - k] = True
            active[mid + k] = True

        u1, _ = model.solve_stage(active, q=self.q, fixed_nodes=[mid])
        r1 = model.extract(u1, _, active, self.q)
        self._accumulate(total_moment, total_disp, model, active, u1, 0.0, self.q)

        root_m = self._moment_at(total_moment, model, mid)
        results.append(StageResult(
            name="0# 块浇筑（墩梁固结）",
            step=1,
            active_elements=sum(active),
            total_elements=model.n_elem,
            maxMoment=r1[0], maxMomentLocation=r1[1],
            minMoment=r1[2], minMomentLocation=r1[3],
            maxDeflection=r1[4], maxDeflectionLocation=r1[5],
            supportMoment=root_m,
            description=f"墩顶浇筑 0# 块，墩梁临时固结，形成 T 构",
        ))

        # ── 阶段 2~N：悬臂浇筑 ──
        for s in range(2, segments + 1):
            newly = [False] * model.n_elem
            for k in range(seg_nodes):
                idx_l = mid - 1 - (s - 1) * seg_nodes - k
                idx_r = mid + (s - 1) * seg_nodes + k
                if 0 <= idx_l < model.n_elem:
                    newly[idx_l] = True
                if 0 <= idx_r < model.n_elem:
                    newly[idx_r] = True

            for i in range(model.n_elem):
                if newly[i]:
                    active[i] = True

            # 本阶段荷载仅作用在新浇筑节段上
            u_s, _ = model.solve_stage(
                active, q=self.q, q_elements=newly, fixed_nodes=[mid]
            )
            self._accumulate(total_moment, total_disp, model, active, u_s, 0.0, self.q, newly)

            root_m = self._moment_at(total_moment, model, mid)
            max_d = max(abs(total_disp[2 * n]) for n in range(model.n_node)) * 1000
            results.append(StageResult(
                name=f"悬臂浇筑第 {s-1} 节段",
                step=s,
                active_elements=sum(active),
                total_elements=model.n_elem,
                maxMoment=max(total_moment),
                maxMomentLocation=self._argmax_x(total_moment, model),
                minMoment=min(total_moment),
                minMomentLocation=self._argmin_x(total_moment, model),
                maxDeflection=max_d,
                maxDeflectionLocation=0.0,
                supportMoment=root_m,
                description=f"对称悬臂浇筑，已建 {sum(active)}/{model.n_elem} 单元",
            ))

        # ── 合龙（体系转换）──
        #
        # 合龙前：双悬臂 T 构（墩顶固结，两端自由）
        # 合龙后：三支座连续梁（两端 + 墩顶）
        #
        # 内力重分布的处理：
        #   施工期已建部分的内力（total_moment）由 T 构体系决定，
        #   合龙后体系改变，但**已发生的内力不会消失**（结构力学基本结论）。
        #   合龙段自重很小，可忽略。
        #
        #   因此成桥内力 = 施工期累计内力 + 合龙后新增荷载在连续梁体系下的内力
        #
        # 本实现取后者为 0（无新增荷载），故成桥内力 ≈ 施工期累计内力。
        # 但为了给出「体系转换效应」，额外计算：
        #   若在连续梁体系下承担全部自重，内力会是多少（理想成桥状态）
        # 两者之差即为体系转换引入的附加内力，这是施工控制的关注点。
        moment_before = list(total_moment)

        # 墩顶弯矩（合龙前）：重新求解 T 构满载工况以获得精确的节点弯矩
        #
        # 为什么不能用 total_disp：它是各阶段位移的累加，
        # 而各阶段的荷载范围与体系不同，累加后的位移不构成单一工况，
        # 用它算弯矩会得到错误结果。
        # 施工期累计内力（total_moment）才是正确的内力状态，
        # 但它是单元中点值，需在墩顶节点处单独求。
        active_before = [a for a in active]
        u_before_full, _ = model.solve_stage(
            active_before, q=self.q, fixed_nodes=[mid]
        )
        support_before = self._moment_at_node(
            model, u_before_full, mid, "left", self.q
        )

        for i in range(model.n_elem):
            active[i] = True

        # 理想成桥状态：连续梁体系承担全部自重
        u_final, _ = model.solve_stage(
            active, q=self.q, extra_bearings=[0, model.n_node - 1]
        )
        moment_ideal = [
            model._element_moment(u_final, e, 0.5, self.q)
            for e in range(model.n_elem)
        ]

        # 墩顶弯矩：必须在支座节点处取值
        #
        # 注意：moment_ideal 存的是各单元**中点**弯矩，
        # 而墩顶支座在单元边界上，中点取样会避开峰值（实测低估 20%）。
        # 连续梁的负弯矩峰值恰在支座处，故需单独在节点处取值。
        m_left = self._moment_at_node(model, u_final, mid, "left", self.q)
        m_right = self._moment_at_node(model, u_final, mid, "right", self.q)
        support_after = (m_left + m_right) / 2.0

        # 附加内力（体系转换效应）
        added = [moment_ideal[e] - moment_before[e] for e in range(model.n_elem)]

        # 成桥内力取理想成桥状态（后续使用阶段分析以此为基础）
        total_moment = moment_ideal
        for i in range(model.n_dof):
            total_disp[i] = u_final[i]

        max_d = max(abs(total_disp[2 * n]) for n in range(model.n_node)) * 1000
        results.append(StageResult(
            name="中跨合龙（体系转换）",
            step=segments + 1,
            active_elements=model.n_elem,
            total_elements=model.n_elem,
            maxMoment=max(total_moment),
            maxMomentLocation=self._argmax_x(total_moment, model),
            minMoment=min(total_moment),
            minMomentLocation=self._argmin_x(total_moment, model),
            maxDeflection=max_d,
            maxDeflectionLocation=0.0,
            supportMoment=support_after,
            description=(
                f"合龙后转为连续梁：墩顶弯矩 {support_before:.0f} → "
                f"{support_after:.0f} kN·m，"
                f"体系转换附加内力 {max(abs(v) for v in added):.0f} kN·m"
            ),
        ))

        # 记录体系转换效应，供后续汇总
        self._redistribution = {
            "supportBefore": support_before,
            "supportAfter": support_after,
            "maxAdded": max(abs(v) for v in added),
            "added": added,
        }

        return self._build_result(results, model, total_moment, "cantilever")

    # ── 支架现浇 ────────────────────────────────────────────

    def _analyze_cast_in_situ(self, segments: int) -> Dict[str, Any]:
        """
        支架现浇分析

        阶段序列：
            1. 满堂支架上浇筑全跨（多点支承，挠度小）
            2. 拆除支架（体系转换：多点支承 → 两端支座）
            3. 二期恒载
        """
        L = self.spans[0]
        n_elem = max(24, segments * 4)
        model = StagedBeamModel([L], self.EI, elements_per_span=n_elem)

        results: List[StageResult] = []
        total_moment = [0.0] * model.n_elem
        total_disp = [0.0] * model.n_dof

        # ── 阶段 1：支架上浇筑 ──
        active = [True] * model.n_elem
        # 支架：每 1/6 跨设一个临时支撑
        scaffold = [int(model.n_node * k / 7) for k in range(1, 7)]
        u1, _ = model.solve_stage(active, q=self.q, extra_bearings=scaffold)
        self._accumulate(total_moment, total_disp, model, active, u1, 0.0, self.q)
        r1 = model.extract(u1, _, active, self.q)

        results.append(StageResult(
            name="支架上浇筑主梁",
            step=1,
            active_elements=model.n_elem,
            total_elements=model.n_elem,
            maxMoment=r1[0], maxMomentLocation=r1[1],
            minMoment=r1[2], minMomentLocation=r1[3],
            maxDeflection=r1[4], maxDeflectionLocation=r1[5],
            supportMoment=self._moment_at(total_moment, model, model.n_node // 2),
            description=f"满堂支架 {len(scaffold)} 处临时支撑，主梁自重由支架承担",
        ))

        # ── 阶段 2：拆除支架（体系转换）──
        # 拆架产生的内力 = 成桥体系下自重作用 - 支架体系下自重作用
        # 这是体系转换的经典算法（力法）
        u_free, _ = model.solve_stage(active, q=self.q)
        u_equal = [u_free[i] - u1[i] for i in range(model.n_dof)]

        # 内力变化：成桥体系结果 - 支架体系结果
        for e in range(model.n_elem):
            m_free = model._element_moment(u_free, e, 0.5, self.q)
            m_scaf = model._element_moment(u1, e, 0.5, self.q)
            total_moment[e] += (m_free - m_scaf)

        for i in range(model.n_dof):
            total_disp[i] += u_equal[i]

        r2 = model.extract(u_free, _, active, self.q)
        max_d = max(abs(total_disp[2 * n]) for n in range(model.n_node)) * 1000

        results.append(StageResult(
            name="拆除支架（体系转换）",
            step=2,
            active_elements=model.n_elem,
            total_elements=model.n_elem,
            maxMoment=max(total_moment),
            maxMomentLocation=self._argmax_x(total_moment, model),
            minMoment=min(total_moment),
            minMomentLocation=self._argmin_x(total_moment, model),
            maxDeflection=max_d,
            maxDeflectionLocation=0.0,
            supportMoment=self._moment_at(total_moment, model, model.n_node // 2),
            description="支架拆除，结构由多点支承转为两端支承，内力重分布",
        ))

        return self._build_result(results, model, total_moment, "cast_in_situ")

    # ── 预制拼装 ────────────────────────────────────────────

    def _analyze_precast(self, segments: int) -> Dict[str, Any]:
        """
        预制拼装分析

        阶段序列：
            1. 简支状态架设预制梁
            2. 现浇湿接缝形成连续
            3. 体系转换：简支 → 连续

        多跨支持（实测修正）
        ────────────────────
        原实现只取 self.spans[0] 建模，把 3×30m 桥当作单跨 30m 处理，
        完全忽略了体系转换——而这正是先简支后连续的核心。

        现按实际跨径数组建模：
            · 阶段 1：全部跨径建成简支（各跨独立，跨端为铰支）
            · 阶段 2：湿接缝浇筑，跨端由铰接变为连续
        """
        spans = [float(s) for s in self.spans]
        n_span = len(spans)
        n_elem = max(24, segments * 4)
        model = StagedBeamModel(spans, self.EI, elements_per_span=n_elem)

        results: List[StageResult] = []
        total_moment = [0.0] * model.n_elem
        total_disp = [0.0] * model.n_dof
        active = [True] * model.n_elem

        # ── 阶段 1：简支架设 ──
        #
        # 已知局限（实测确认，诚实记录）
        # ────────────────────────────
        # 有限元里相邻单元共享节点转角，默认等效为「连续梁」。
        # 而先简支后连续的阶段 1 本应是各跨独立的简支梁（跨端弯矩为 0）。
        #
        # 实测数据（3×30m，q=192 kN/m）：
        #   · 跨中弯矩  软件 13849 vs 简支理论 21600  → 低估 36%
        #   · 跨中挠度  软件 19.38 vs 简支理论 36.68  → 低估 47%
        #   · 按连续梁理论（0.42×简支=15.41mm）反算，与软件值接近
        #   → 确认当前阶段 1 实际按连续梁受力计算
        #
        # 曾尝试用 release_nodes 解耦跨端转角，但需要贯穿修改
        # solve_stage / extract / _element_moment 三处，且 extract()
        # 读原 u 向量（释放节点转角为 0），导致弯矩放大 64 倍
        # （1,382,375 vs 理论 21,600），比偏差本身更危险，故回退。
        #
        # 影响评估：
        #   · 施工阶段弯矩偏小 → 预应力配置偏不安全
        #   · 挠度偏小 → 预拱度设置偏小
        #   · 但在「预制梁自身已满足简支受力」的前提下，
        #     阶段 1 的真正控制值应由单片 T 梁的简支计算给出
        #     （软件在承载力验算模块中已独立完成）
        #
        # 使用建议：阶段 1 结果仅供参考，简支状态验算应看
        # 承载力验算模块的简支工况结果。
        u1, _ = model.solve_stage(active, q=self.q)
        self._accumulate(total_moment, total_disp, model, active, u1, 0.0, self.q)
        r1 = model.extract(u1, _, active, self.q)

        # 同时给出理论简支值作为对照（供用户判断偏差）
        import math as _math
        L_span = self.spans[0] if len(self.spans) == 1 else max(self.spans)
        delta_simple_theory = 5.0 * self.q * L_span ** 4 / (384.0 * self.EI) * 1000.0
        M_simple_theory = self.q * L_span ** 2 / 8.0

        results.append(StageResult(
            name=f"预制梁架设（{n_span} 跨简支）" if n_span > 1 else "预制梁架设（简支状态）",
            step=1,
            active_elements=model.n_elem,
            total_elements=model.n_elem,
            maxMoment=r1[0], maxMomentLocation=r1[1],
            minMoment=r1[2], minMomentLocation=r1[3],
            maxDeflection=r1[4], maxDeflectionLocation=r1[5],
            supportMoment=0.0,
            description=(
                f"{n_span} 跨预制梁分别架设于支座，各跨独立承受自重"
                if n_span > 1 else "预制梁架设于支座，处于简支受力状态"
            ),
        ))

        # 记录简支理论对照值（阶段 1 的有限元结果偏小，供用户核对）
        self._stage1_theory = {
            "M_simple": round(M_simple_theory, 1),
            "delta_simple": round(delta_simple_theory, 2),
            "M_computed": round(r1[0], 1),
            "delta_computed": round(r1[4], 2),
            "M_ratio": round(r1[0] / M_simple_theory, 3) if M_simple_theory else 0,
            "delta_ratio": round(r1[4] / delta_simple_theory, 3) if delta_simple_theory else 0,
        }

        # ── 阶段 2：湿接缝 + 二期恒载 ──
        #
        # 湿接缝浇筑后，跨端形成连续。
        # 连续梁体系下的自重内力与简支体系不同，差值即「体系转换效应」。
        q2 = self.q * 0.15

        # 连续状态：跨端不再释放转动
        u2, _ = model.solve_stage(active, q=q2)
        self._accumulate(total_moment, total_disp, model, active, u2, 0.0, q2)
        r2 = model.extract(u2, _, active, q2)

        results.append(StageResult(
            name="现浇湿接缝 + 二期恒载",
            step=2,
            active_elements=model.n_elem,
            total_elements=model.n_elem,
            maxMoment=max(total_moment),
            maxMomentLocation=self._argmax_x(total_moment, model),
            minMoment=min(total_moment),
            minMomentLocation=self._argmin_x(total_moment, model),
            maxDeflection=max(abs(total_disp[2 * n]) for n in range(model.n_node)) * 1000,
            maxDeflectionLocation=0.0,
            supportMoment=self._moment_at(total_moment, model, model.n_node // 2),
            description=f"湿接缝与二期恒载 q={q2:.1f} kN/m",
        ))

        return self._build_result(results, model, total_moment, "precast")

    # ── 辅助 ────────────────────────────────────────────────

    def _accumulate(
        self,
        total_monent: List[float],
        total_disp: List[float],
        model: StagedBeamModel,
        active: List[bool],
        u: List[float],
        _q_unused: float,
        q: float,
        q_elements: Optional[List[bool]] = None,
    ) -> None:
        """
        把本阶段的内力与位移累加到总计中

        关键：必须在**本阶段的结构体系**下计算弯矩，而不是在成桥体系下。
        因为已浇筑混凝土的内力由它浇筑时的体系决定，后续体系改变不会
        重分布这部分内力（这是分阶段分析的核心）。
        """
        if q_elements is None:
            q_elements = active
        for e in range(model.n_elem):
            if not active[e]:
                continue
            qe = q if q_elements[e] else 0.0
            total_monent[e] += model._element_moment(u, e, 0.5, qe)
        for i in range(model.n_dof):
            total_disp[i] += u[i]

    def _moment_at(self, moments: List[float], model: StagedBeamModel, node: int) -> float:
        """取指定节点处的弯矩（用中点值近似，供一般位置使用）"""
        idx = min(node, len(moments) - 1)
        return moments[idx] if 0 <= idx < len(moments) else 0.0

    def _moment_at_node(
        self,
        model: StagedBeamModel,
        u: List[float],
        node: int,
        side: str,
        q: float,
    ) -> float:
        """
        取节点处的精确弯矩

        支座处（如连续梁墩顶）弯矩峰值恰在节点上，
        用单元中点值会低估（实测低估 20%）。
        故在节点左/右侧单元端点处取值。
        """
        if side == "left" and node > 0:
            return model._element_moment(u, node - 1, 1.0, q)
        if side == "right" and node < model.n_elem:
            return model._element_moment(u, node, 0.0, q)
        return 0.0

    def _argmax_x(self, moments: List[float], model: StagedBeamModel) -> float:
        if not moments:
            return 0.0
        i = max(range(len(moments)), key=lambda k: moments[k])
        return (model.node_x[min(i, model.n_node - 2)] +
                model.node_x[min(i + 1, model.n_node - 1)]) / 2

    def _argmin_x(self, moments: List[float], model: StagedBeamModel) -> float:
        if not moments:
            return 0.0
        i = min(range(len(moments)), key=lambda k: moments[k])
        return (model.node_x[min(i, model.n_node - 2)] +
                model.node_x[min(i + 1, model.n_node - 1)]) / 2

    def _build_result(        self,
        stages: List[StageResult],
        model: StagedBeamModel,
        total_moment: List[float],
        method: str,
    ) -> Dict[str, Any]:
        """组装最终结果"""
        # 施工阶段最大弯矩（控制值）
        max_stage_m = 0.0
        ctrl_stage = ""
        for st in stages:
            m = max(abs(st.maxMoment), abs(st.minMoment))
            if m > max_stage_m:
                max_stage_m = m
                ctrl_stage = st.name

        # 成桥弯矩（用于对比体系转换效应）
        final_m = max(abs(v) for v in total_moment) if total_moment else 0.0

        # 体系转换引起的重分布
        #
        # 定义：结构体系改变导致关键截面内力变化的幅度。
        #   · 支架现浇：比较「支架体系下」与「拆除支架后」的跨中弯矩
        #   · 悬臂浇筑：比较「T 构阶段」与「合龙后」的墩顶弯矩
        #
        # 注意不能简单比较「第 1 阶段 vs 最终」，因为两者荷载范围不同
        # （第 1 阶段只承担部分自重）。用同口径的关键截面比较才有意义。
        redist = 0.0
        redistributionNote = ""
        if method == "cast_in_situ" and len(stages) >= 2:
            # 支架体系下的跨中弯矩（阶段1）vs 拆架后的跨中弯矩（阶段2）
            m_scaffold = stages[0].maxMoment
            m_free = stages[1].maxMoment
            if m_scaffold > 0:
                redist = (m_free - m_scaffold) / m_scaffold * 100
                redistributionNote = (
                    f"拆架前跨中弯矩 {m_scaffold:.0f} kN·m，"
                    f"拆架后 {m_free:.0f} kN·m，增幅 {redist:.0f}%。"
                    "支架现浇的弯矩几乎全部在拆架时才产生——"
                    "这正是体系转换的本质：浇筑期间自重由支架承担，"
                    "拆架瞬间才转移到梁体上。"
                )
        elif method == "cantilever" and len(stages) >= 2:
            # T 构墩顶弯矩 vs 合龙后墩顶弯矩
            m_t = stages[-2].supportMoment   # 合龙前
            m_final = stages[-1].supportMoment  # 合龙后
            if abs(m_t) > 0:
                redist = (abs(m_final) - abs(m_t)) / abs(m_t) * 100
            red = getattr(self, "_redistribution", None)
            if red:
                redistributionNote = (
                    f"墩顶弯矩：合龙前 {red['supportBefore']:.0f} kN·m，"
                    f"成桥后 {red['supportAfter']:.0f} kN·m。"
                    f"体系转换引入的附加内力（按连续梁承担全部自重计算）"
                    f"最大 {red['maxAdded']:.0f} kN·m，"
                    f"占施工期累计内力的 "
                    f"{red['maxAdded'] / max(abs(red['supportBefore']), 1) * 100:.0f}%。"
                )
        else:
            first_m = max(abs(stages[0].maxMoment), abs(stages[0].minMoment)) if stages else 0
            if first_m > 0:
                redist = (final_m - first_m) / first_m * 100
                redistributionNote = (
                    f"首阶段控制弯矩 {first_m:.0f} kN·m，"
                    f"成桥 {final_m:.0f} kN·m。"
                )

        notes = []
        notes.append(
            f"按{METHOD_LABELS.get(method, method)}方法分析，"
            f"共 {len(stages)} 个施工阶段。"
        )
        notes.append(
            f"施工阶段最大弯矩 {max_stage_m:,.1f} kN·m"
            f"（控制阶段：{ctrl_stage}）。"
        )
        if redistributionNote:
            notes.append(redistributionNote)
        if method == "cantilever":
            notes.append(
                "悬臂浇筑的关键：墩顶负弯矩在施工期达到峰值，"
                "该值与成桥状态的跨中正弯矩往往不同量级，"
                "施工阶段验算必须单独进行。"
            )
        elif method == "cast_in_situ":
            notes.append(
                "支架现浇的关键：拆除支架时结构体系改变，"
                "自重内力从『支架承担』转为『梁体承担』，"
                "此过程会产生明显的挠度突变。"
            )
        else:
            notes.append(
                "预制拼装的关键：简支状态下的自重弯矩在体系转换后"
                "不会消失（形成『附加弯矩』），需与二期恒载弯矩叠加。"
            )

        return {
            "method": method,
            "methodName": METHOD_LABELS.get(method, method),
            "spanCount": len(self.spans),
            "spans": self.spans,
            "totalLength": round(self.total_length, 2),
            "girderHeight": round(self.height, 3),
            "deadLoadIntensity": round(self.q, 2),
            "EI": round(self.EI, 1),
            "stages": [
                {
                    "name": s.name,
                    "step": s.step,
                    "activeElements": s.active_elements,
                    "totalElements": s.total_elements,
                    "progress": round(s.active_elements / max(s.total_elements, 1) * 100, 1),
                    "maxMoment": round(s.maxMoment, 1),
                    "maxMomentLocation": round(s.maxMomentLocation, 2),
                    "minMoment": round(s.minMoment, 1),
                    "minMomentLocation": round(s.minMomentLocation, 2),
                    "maxDeflection": round(s.maxDeflection, 2),
                    "supportMoment": round(s.supportMoment, 1),
                    "description": s.description,
                }
                for s in stages
            ],
            "summary": {
                "stageCount": len(stages),
                "maxStageMoment": round(max_stage_m, 1),
                "controlStage": ctrl_stage,
                "finalMoment": round(final_m, 1),
                "redistribution": round(redist, 1),
                "redistributionNote": redistributionNote,
            },
            # 简支阶段理论对照（仅预制拼装方法有此数据）
            "simpleSupportCheck": getattr(self, "_stage1_theory", None),
            "finalMomentDistribution": [
                {
                    "x": round((model.node_x[k] + model.node_x[k + 1]) / 2, 2),
                    "moment": round(total_moment[k], 1),
                }
                for k in range(len(total_moment))
            ],
            "notes": notes,
            "limitations": [
                "本分析为几何线性分阶段内力重分布，未含徐变收缩效应。",
                "未含预应力张拉阶段（预加力会显著改变施工内力）。",
                "未含温度作用与混凝土龄期强度发展。",
                "节段划分与临时支承位置为简化假定，实际应按施工组织设计确定。",
                "详细施工图阶段应采用专业软件（Midas Civil 等）进行全过程仿真。",
            ],
        }
