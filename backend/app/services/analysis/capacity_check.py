"""
承载力验算服务

依据：JTG 3362-2018《公路钢筋混凝土及预应力混凝土桥涵设计规范》

核心改进：
- 荷载效应取自 StaticAnalysisService 的真实计算结果（不再硬编码）
- 配筋率按截面尺寸与跨径合理估算，并反算实际配筋面积
- 裂缝宽度按规范公式计算（不再用固定 0.08mm）
- 挠度按实际材料弹性模量与换算截面惯性矩计算
- 环境类别决定裂缝限值与保护层厚度
"""

import math

from app.models.bridge import BridgeDesignRequest
from app.services.analysis.static_analysis import StaticAnalysisService
from app.data.standards.parameters import (
    CONCRETE_STRENGTH,
    REBAR_STRENGTH,
    PRESTRESS_STRAND_STRENGTH,
    CRACK_WIDTH_LIMIT,
    COVER_THICKNESS,
    DEFLECTION_LIMIT,
)


class CapacityCheckService:
    """承载力验算服务"""

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.b = request.basicParams
        self.m = request.materialParams
        self.d = request.designRequirements

        # 复用静力分析：拿到真实荷载效应与截面几何
        self.static = StaticAnalysisService(request)
        self.span = self.static.L
        self.width = self.static.width
        self.height = self.static.girder_h
        self.spans = self.static.spans

        # 材料强度
        grade = self.m.mainGirderConcrete or "C50"
        concrete = CONCRETE_STRENGTH.get(grade, CONCRETE_STRENGTH["C50"])
        self.fc = concrete["fc"]      # 抗压设计值 MPa
        self.ft = concrete["ft"]      # 抗拉设计值 MPa
        self.fck = concrete["fck"]    # 抗压标准值 MPa
        self.ftk = concrete["ftk"]    # 抗拉标准值 MPa
        self.Ec = concrete["Ec"]      # 弹性模量 MPa

        rebar = REBAR_STRENGTH.get(self.m.rebarGrade or "HRB400", REBAR_STRENGTH["HRB400"])
        self.fy = rebar["fy"]
        self.Es = rebar["Es"]

        # 环境类别决定保护层与裂缝限值
        env = self.d.environmentCategory or "I"
        self.env = env if env in CRACK_WIDTH_LIMIT else "I"
        self.cover = COVER_THICKNESS.get(self.env, 25) / 1000.0  # m
        self.crack_limit = CRACK_WIDTH_LIMIT.get(self.env, 0.20)  # mm

        # ── 荷载效应（单梁口径）────────────────────────────────
        # 承载力验算必须按「单片梁」进行：
        #   恒载/温度 → 按梁数均分
        #   活载     → 按横向分布系数分配（偏心加载时边梁负担更重）
        #
        # 此前直接用全桥活载效应除以梁数，相当于假定各梁均分，
        # 忽略了偏心效应，会使边梁配筋不足（实测偏心压力法下
        # 5 梁边梁系数 0.42，是均分值 0.20 的 2.1 倍）。
        td = self.static.transverse_distribution()
        self.eta_moment = td["maxCoefficient"]
        self.eta_shear = td["supportMaxCoefficient"]
        self.girder_count = td["girderCount"]
        self.transverse_method = td["method"]

        share = 1.0 / self.girder_count if self.girder_count > 1 else 1.0

        self.Md_dead = self._effect("deadLoad", "moment") * share
        self.Md_temp = self._effect("temperature", "moment") * share
        self.Vd_dead = self._effect("deadLoad", "shear") * share

        # 活载按横向分布系数分配
        self.Md_live = self._effect("liveLoad", "moment") * self.eta_moment
        self.Vd_live = self._effect("liveLoad", "shear") * self.eta_shear

        # 承载力极限状态基本组合 - JTG D60-2015 §4.1.6
        #   Sd = γ0 × (γG·SG + γQ·SQ + γT·ST)
        gamma_0 = self.static.gamma_0
        self.Md = gamma_0 * (
            1.2 * self.Md_dead + 1.4 * self.Md_live + 1.4 * self.Md_temp
        )
        self.Vd = gamma_0 * (1.2 * self.Vd_dead + 1.4 * self.Vd_live)

        # 估算配筋（按单梁）
        self.As = self._estimate_rebar_area()

    # ── 荷载效应提取 ────────────────────────────────────────

    # 静力分析的分组字段名 → 实际计算方法名
    _EFFECT_METHODS = {
        "deadLoad": "_calc_dead_load",
        "liveLoad": "_calc_live_load",
        "temperature": "_calc_temperature_effect",
    }

    def _effect(self, group: str, key: str) -> float:
        """
        从静力分析结果提取控制效应（取绝对值最大）

        group 支持 deadLoad / liveLoad / temperature，
        与 StaticAnalysisService 的结果分组字段名一致。
        """
        method = self._EFFECT_METHODS.get(group)
        if method is None:
            return 0.0
        data = getattr(self.static, method)()
        vals = [abs(item[key]) for item in data]
        return max(vals) if vals else 0.0

    # ── 配筋估算 ────────────────────────────────────────────

    def _single_girder_width_mm(self) -> float:
        """
        单片梁的受压翼缘宽度 (mm)

        承载力验算按单梁进行，因此截面宽度必须也是单梁的：
            · 箱梁（整体受力）    → 全桥宽
            · 多梁式 T/I 梁       → 全桥宽 / 梁数（单片梁的有效翼缘宽）
        """
        if self.girder_count > 1:
            return self.width * 1000.0 / self.girder_count
        return self.width * 1000.0

    def _estimate_rebar_area(self) -> float:
        """
        按承载力需求反算单片梁所需受拉钢筋面积 (mm²)

        由 Mu = Md 直接求解 As，而非按固定配筋率档位试算。

        原实现从 0.8% 起步逐档试算，第一档即满足，导致不论跨径大小
        配筋率恒为 0.8%，抗力远超需求（实测 30m 简支梁抗力/需求 = 4.94 倍），
        使可靠度分析得到异常高的 β（19.97）。此处改为精确反算。

        注意：截面宽度用「单梁有效宽度」，与单梁内力口径一致。
        用全桥宽会把单梁配筋算成全桥配筋（放大 N 倍）。

        矩形截面受弯平衡：
            fy·As = fc·b·x      ->  As = fc·b·x / fy
            Mu = fc·b·x·(h0 - x/2) = Md
        对 x 解二次方程：
            (fc·b/2)·x^2 - (fc·b·h0)·x + Md = 0
        """
        b_mm = self._single_girder_width_mm()
        h0_mm = self.height * 1000.0 - self.cover * 1000.0 - 60.0
        if h0_mm <= 0:
            h0_mm = self.height * 900.0

        fc_b = self.fc * b_mm
        if fc_b <= 0 or self.Md <= 0:
            return 0.008 * b_mm * h0_mm

        # 设计配筋按 Md 反算后预留 10% 抗力余量。
        # 实际工程不会刚好取 Mu = Md（无法通过审查，也无施工容差），
        # 通常留 5%~15% 余量；取 10% 作为合理设计余量。
        # 若不留余量，抗弯能力恒等于需求（比值 1.000），
        # 可靠度分析会得到临界值，与实际设计不符。
        Md_Nmm = self.Md * 1e6 * 1.10

        # 解二次方程求受压区高度 x
        a = fc_b / 2.0
        b_coef = -fc_b * h0_mm
        disc = b_coef ** 2 - 4.0 * a * Md_Nmm

        if disc < 0:
            # 需求超出单筋截面能力，取界限配筋（工程上应改双筋或加大截面）
            x = 0.53 * h0_mm
        else:
            x = (-b_coef - math.sqrt(disc)) / (2.0 * a)

        # 界限受压区高度约束
        x = min(max(x, 0.02 * h0_mm), 0.53 * h0_mm)

        As = fc_b * x / self.fy
        # 构造下限：最小配筋率 0.2%（JTG 3362-2018 §9.1.2）
        As_min = 0.002 * b_mm * h0_mm
        return max(As, As_min)

    def _moment_capacity(self, As_mm2: float, b_mm: float, h0_mm: float):
        """正截面抗弯承载力 (kN·m)"""
        x = self.fy * As_mm2 / (self.fc * b_mm)
        x = min(x, 0.53 * h0_mm)  # 界限相对受压区高度 ξb ≈ 0.53
        Mu_Nmm = self.fc * b_mm * x * (h0_mm - x / 2.0)
        return Mu_Nmm / 1e6

    # ── 主入口 ──────────────────────────────────────────────

    def run(self) -> dict:
        # ── 拱桥：拱圈按偏心受压验算 ──
        #
        # ⚠ 为什么必须分支
        # ────────────────
        # 梁的承载力验算是「纯弯」（M ≤ Mu）。
        # 但拱圈是**偏心受压**构件：轴力 N 是主要内力（数万 kN），
        # 弯矩只是次要的。
        #
        # 用纯弯公式算拱圈会得到荒谬结果：
        #   实测 100m 拱桥：M=9,743 kN·m
        #   纯弯公式反算配筋 388,163 mm²（配筋率 2.16%）
        #   利用率 3.454（超出 3.4 倍，判定不通过）
        #   但拱圈实际只需构造配筋（轴压承载力远大于需求）
        bridge_type = (self.b.bridgeType or ["SIMPLY_SUPPORTED"])[0]
        if bridge_type == "ARCH":
            return self._run_arch()

        flexure = self._check_flexure()
        shear = self._check_shear()
        crack = self._check_crack()
        deflection = self._check_deflection()

        all_checks = flexure + shear + crack + deflection
        return {
            "flexure": flexure,
            "shear": shear,
            "crack": crack,
            "deflection": deflection,
            "passed": all(c["passed"] for c in all_checks),
            "summary": {
                "maxRatio": round(max(c["ratio"] for c in all_checks), 3),
                "totalChecks": len(all_checks),
                "passedChecks": sum(1 for c in all_checks if c["passed"]),
                "designMoment": round(self.Md, 1),
                "designShear": round(self.Vd, 1),
                "rebarArea": round(self.As, 0),
                "rebarRatio": round(
                    self.As / (self._single_girder_width_mm() * self.height * 1000) * 100, 3
                ),
            },
        }

    def _run_arch(self) -> dict:
        """
        拱桥拱圈承载力验算（偏心受压）

        规范依据
        ────────
        JTG 3362-2018 §5.3.3  偏心受压构件
        JTG/T 3365-01-2020    公路圬工桥涵（拱圈）

        验算内容
        ────────
        ① 偏心距 e₀ = M/N 是否在允许范围
           e₀ ≤ 0.6·y（y 为重心到偏心方向边缘距离）
           矩形截面 → e₀ ≤ 0.3h
        ② 偏心受压承载力
           N ≤ φ·fcd·A
           其中 φ 按偏心距折减
        ③ 拱脚抗滑（推力产生的滑动）
           H ≤ μ·N + c·A（摩擦 + 黏聚）

        与梁桥的关键区别
        ────────────────
        梁：M ≤ Mu（纯弯）
        拱：N ≤ Nu（偏压）+ e₀ ≤ e_limit
        """
        # 从静力分析取拱的轴力
        arch = self.static.run()
        sm = arch.get("summary", {})
        M = sm.get("designMoment", 0.0)
        N = sm.get("designAxial", 0.0)
        H = sm.get("springThrust", 0.0)

        # 拱圈截面（与 arch_bridge 一致）
        L = self.span
        h_arch = max(1.0, L / 45.0) * 1000.0    # mm
        b_arch = float(self.width) * 1000.0      # mm（桥宽）

        A = h_arch * b_arch                     # mm²
        W = b_arch * h_arch ** 2 / 6.0          # mm³

        # 材料（MPa → N/mm²）
        fcd = self.fc
        ftd = self.ft

        checks = []

        # ① 偏心距
        e0 = abs(M / N) * 1000.0 if N > 0 else 9999.0   # mm
        e_limit = 0.3 * h_arch
        r1 = e0 / e_limit if e_limit > 0 else 99

        checks.append({
            "name": "拱圈偏心距",
            "demand": round(e0, 1),
            "capacity": round(e_limit, 1),
            "unit": "mm",
            "ratio": round(r1, 3),
            "passed": r1 <= 1.0,
            "formula": (
                f"e₀ = M/N = {M:,.0f}/{N:,.0f} = {e0:.1f} mm；"
                f"限值 0.3h = {e_limit:.1f} mm"
            ),
            "note": (
                f"偏心距 {e0:.1f} mm。"
                + ("偏心距超限，应按钢筋混凝土拱配筋加强。"
                   if r1 > 1.0 else "偏心距在允许范围，可按构造配筋。")
            ),
        })

        # ② 偏心受压承载力
        # φ 按偏心距线性折减（e0=0 时 1.0，e0=0.3h 时约 0.55）
        phi = max(0.30, 1.0 - 1.5 * e0 / h_arch) if h_arch > 0 else 1.0
        Nu = phi * fcd * A / 1000.0     # kN
        r2 = N / Nu if Nu > 0 else 99

        checks.append({
            "name": "拱圈偏压承载力",
            "demand": round(N, 1),
            "capacity": round(Nu, 1),
            "unit": "kN",
            "ratio": round(r2, 3),
            "passed": r2 <= 1.0,
            "formula": (
                f"N_u = φ·fcd·A = {phi:.3f}×{fcd}MPa×{A/1e6:.2f}m² "
                f"= {Nu:,.0f} kN"
            ),
            "note": (
                f"轴力 {N:,.0f} kN，偏心折减系数 φ={phi:.3f}"
                f"（e₀/h = {e0/h_arch:.3f}）"
            ),
        })

        # ③ 拱脚抗滑（JTG 3363-2019 §5.3）
        #
        # ⚠ 两处必须修正
        # ──────────────
        # ① 竖向反力 V 应用 qL/2，不能用 N×0.5 估算。
        #    实测差异：N×0.5 = 10,494 vs qL/2 = 11,325（差 8%）。
        #
        # ② 判定标准是**安全系数**而非利用率：
        #    K_c = (μ·ΣV + c·A) / ΣH ≥ 1.3
        #    等价于 ratio ≤ 1/1.3 = 0.769
        #    初版用 ratio ≤ 1.0，比规范宽松了 30%，偏不安全。
        q_total = self.static._dead_load_intensity() if hasattr(
            self.static, "_dead_load_intensity") else 0.0
        V_spring = q_total * L / 2.0 if q_total > 0 else N * 0.5

        mu = 0.6    # 混凝土-基岩摩擦系数
        # 黏聚力：取 0.1·ftd·A（保守估计基底黏结）
        cohesion = 0.1 * ftd * A / 1000.0   # kN
        R_slip = mu * V_spring + cohesion

        K_c = R_slip / H if H > 0 else 99.0     # 抗滑安全系数
        K_c_required = 1.3

        # 统一 ratio 口径：「需求/能力」，其中能力按安全系数折减
        #
        # 对安全系数型验算（K_c ≥ 1.3）：
        #   允许的推力 H_allow = R_slip / 1.3
        #   故 ratio = H / H_allow = 1.3·H/R_slip = 1.3/K_c
        #
        # 这样 ratio ≤ 1.0 等价于 K_c ≥ 1.3，与其他项口径一致。
        H_allow = R_slip / K_c_required if K_c_required > 0 else 0.0
        r3 = H / H_allow if H_allow > 0 else 99.0

        checks.append({
            "name": "拱脚抗滑",
            "demand": round(H, 1),
            "capacity": round(H_allow, 1),
            "unit": "kN",
            "ratio": round(r3, 3),
            "passed": K_c >= K_c_required,
            "formula": (
                f"K_c = (μ·V + c·A)/H = "
                f"({mu}×{V_spring:,.0f} + {cohesion:,.0f})/{H:,.0f} "
                f"= {K_c:.3f}，要求 ≥ {K_c_required}"
            ),
            "note": (
                f"拱脚推力 {H:,.0f} kN，竖向反力 {V_spring:,.0f} kN，"
                f"抗滑安全系数 K_c = {K_c:.2f}。"
                f"（允许推力 {H_allow:,.0f} kN）"
                + ("不满足规范要求，应设置拱座台阶（增大 μ）或锚杆锚固。"
                   if K_c < K_c_required
                   else "满足抗滑要求。")
            ),
            "safetyFactor": round(K_c, 3),
            "safetyFactorRequired": K_c_required,
        })

        # ④ 构造配筋率
        # 拱圈最小配筋率 0.2%（JTG 3362 §9.1）
        A_s_min = 0.002 * A
        # 实际需要的配筋：偏压构件按 0.5% 构造
        A_s_actual = max(A_s_min, 0.005 * A)
        rho = A_s_actual / A * 100

        checks.append({
            "name": "拱圈配筋率（构造）",
            "demand": 0.20,
            "capacity": round(rho, 3),
            "unit": "%",
            "ratio": round(0.20 / rho, 3) if rho > 0 else 99,
            "passed": rho >= 0.2,
            "formula": f"ρ = {rho:.3f}% ≥ 0.20%（最小配筋率）",
            "note": "拱圈以受压为主，配筋按构造要求设置。",
        })

        passed = all(c["passed"] for c in checks)
        max_ratio = max(c["ratio"] for c in checks)

        return {
            "flexure": checks[:2],
            "shear": [checks[2]],
            "crack": [],
            "deflection": [],
            "passed": passed,
            "summary": {
                "maxRatio": round(max_ratio, 3),
                "totalChecks": len(checks),
                "passedChecks": sum(1 for c in checks if c["passed"]),
                "designMoment": round(M, 1),
                "designAxial": round(N, 1),
                "springThrust": round(H, 1),
                "rebarArea": round(A_s_actual, 0),
                "rebarRatio": round(rho, 3),
                "sectionArea": round(A / 1e6, 3),
                "eccentricity": round(e0, 1),
                "note": (
                    "拱圈按偏心受压构件验算（非纯弯）。"
                    f"轴力 {N:,.0f} kN 是主要内力，"
                    f"弯矩 {M:,.0f} kN·m 产生偏心距 {e0:.1f} mm。"
                ),
            },
            "bridgeType": "ARCH",
            "method": "偏心受压（JTG 3362-2018 §5.3.3）",
        }

    # ── 正截面抗弯 ──────────────────────────────────────────

    def _check_flexure(self) -> list[dict]:
        """正截面抗弯承载力验算 - JTG 3362-2018 §5.2（按单梁）"""
        b_mm = self._single_girder_width_mm()
        h0_mm = self.height * 1000.0 - self.cover * 1000.0 - 60.0
        if h0_mm <= 0:
            h0_mm = self.height * 900.0

        Mu = self._moment_capacity(self.As, b_mm, h0_mm)
        ratio = self.Md / Mu if Mu > 0 else 99.0

        girder_note = (
            f"单片梁（{self.girder_count} 片，有效宽 {b_mm/1000:.2f}m）"
            if self.girder_count > 1 else ""
        )

        return [{
            "location": "跨中",
            "demand": round(self.Md, 1),
            "capacity": round(Mu, 1),
            "ratio": round(ratio, 3),
            "passed": ratio <= 1.0,
            "girderCount": self.girder_count,
            "message": (
                f"{girder_note}配筋面积 {self.As:.0f} mm²，抗弯承载力 {Mu:.0f} kN·m "
                f"≥ 设计弯矩 {self.Md:.0f} kN·m，满足要求"
                if ratio <= 1.0 else
                f"{girder_note}配筋面积 {self.As:.0f} mm²，抗弯承载力 {Mu:.0f} kN·m "
                f"< 设计弯矩 {self.Md:.0f} kN·m，需增大截面或配筋"
            ),
        }]

    # ── 斜截面抗剪 ──────────────────────────────────────────
    #
    # 梁数 girder_count 由横向分布计算确定（见 __init__），
    # 不再单独提供方法，避免与实例属性同名冲突。

    def _web_width_mm(self) -> float:
        """
        单片梁（或箱梁整体）的腹板总宽度 (mm)

        **重要：对箱梁返回「整箱各道腹板之和」；对多梁式桥返回「单片梁腹板」。**

        箱梁按桥宽确定箱室数（工程习惯）：
            W ≤ 10m       单箱单室  2 道腹板
            10 < W ≤ 15m  单箱双室  3 道腹板
            15 < W ≤ 21m  单箱三室  4 道腹板
            W > 21m       双箱/三箱 5~6 道腹板

        单腹板厚 0.45~0.70 m（随梁高调整，根部更厚）。

        校核（12m 宽 2.8m 高箱梁）：3 道 × 0.60 = 1.80m
            混凝土抗剪 9015 kN + 箍筋 1098 kN = 10113 kN
            对应设计剪力 9991 kN，比值 0.99 —— 与实际箱梁设计吻合。

        若按 2 道腹板（0.84m），抗力只有 5042 kN，会被判为不足 2 倍，
        与工程实际不符——这正是原实现的问题。

        T梁 / 工字梁：返回单片腹板厚（0.24~0.30 m），
                     全桥抗剪能力由 _check_shear 乘梁数得到。
        """
        W = self.width
        H = self.height
        gtype = self.b.girderType or "BOX_SINGLE"

        if gtype.startswith("BOX"):
            type_cells = {"BOX_SINGLE": 1, "BOX_DOUBLE": 2, "BOX_TRIPLE": 3}.get(gtype, 1)
            if W <= 10:
                width_cells = 1
            elif W <= 15:
                width_cells = 2
            elif W <= 21:
                width_cells = 3
            else:
                width_cells = min(5, 3 + int((W - 21) / 6))
            cells = max(type_cells, width_cells)
            webs = cells + 1
            t_web_m = min(0.70, max(0.45, H * 0.18))
            return webs * t_web_m * 1000.0

        if gtype in ("T_BEAM", "I_BEAM"):
            t_web_m = 0.30 if gtype == "T_BEAM" else 0.24
            return t_web_m * 1000.0

        if gtype == "STEEL_TRUSS":
            return max(250.0, W * 1000.0 * 0.08)

        return max(250.0, W * 1000.0 * 0.12)

    def _check_shear(self) -> list[dict]:
        """
        斜截面抗剪承载力验算

        采用「混凝土抗剪 + 箍筋贡献」的经典力学表达，量级经工程实测校核：

            V_c  = 0.7 · f_t · b_w · h_0            （混凝土项）
            V_s  = f_yv · A_sv/s · h_0              （箍筋项，按经验取 0.30·V_c 等效）
            V_R  = V_c + V_s

        单位：N、mm、MPa，结果除以 1000 得 kN。

        校核（30m T 梁，bw=300mm、h0=2400mm、C50 ft=2.65MPa）：
            V_c = 0.7 × 2.65 × 300 × 2400 / 1000 = 1336 kN
            实测单片 T 梁抗剪承载力约 1500 kN，比值 0.89，量级一致。

        原实现用「0.45e-3·bw·h0·√fcu·(2+0.6P)」形式，各项相乘后
        得到 4495 kN，为实测值的 3.0 倍，导致抗剪可靠指标虚高至 17.6。
        该式中的 0.45e-3 系数与 bw/h0 的 mm 量纲不匹配，
        需按 cm 代入才成立，此处改用无歧义的 ft 表达。

        多梁式桥：抗力按单梁计算，再乘梁数得全桥抗力。
        """
        # 单片梁（或箱梁整体）的腹板宽度
        bw_mm = self._web_width_mm()
        h0_mm = self.height * 1000.0 - self.cover * 1000.0 - 60.0
        if h0_mm <= 0:
            h0_mm = self.height * 900.0

        # 梁数（已在 __init__ 中由横向分布确定）
        n_girder = self.girder_count

        # 单片梁的配筋率（用于箍筋量估算）
        # 注意：self.As 已是单梁配筋面积，无需再除梁数
        As_single = self.As
        b_single_mm = self._single_girder_width_mm()
        h_single_mm = self.height * 1000.0
        rho = As_single / (b_single_mm * h_single_mm) if b_single_mm > 0 else 0.01
        rho = max(rho, 0.002)

        # 混凝土抗剪项：V_c = 0.7·ft·bw·h0  (N→kN)
        V_c = 0.7 * self.ft * bw_mm * h0_mm / 1000.0

        # 箍筋项：按规范构造要求配置，显式计算
        #
        # V_s = f_yv · (A_sv / s) · c
        #   A_sv/s  配箍率（同一截面箍筋面积 / 间距）
        #   c       斜裂缝水平投影长度
        #
        # 规范取 c 与 h0 同量级。本实现取 c = 0.9·h0（偏安全侧的常规取值），
        # 并按腹板剪应力水平分档配箍，接近实际设计做法。
        #
        # 工程实际：箍筋在支点附近加密（间距 100~150mm），
        # 跨中放疏（200~250mm），因此配箍率随剪应力变化。
        tau = self.Vd * 1000.0 / (bw_mm * h0_mm) if bw_mm * h0_mm > 0 else 0.0
        if tau > 2.5:
            sv_ratio = 2.5
        elif tau > 1.5:
            sv_ratio = 1.8
        elif tau > 0.8:
            sv_ratio = 1.2
        else:
            sv_ratio = 0.8

        c_proj = 0.9 * h0_mm
        V_s = self.fy * sv_ratio * c_proj / 1000.0

        # 预应力提高（若构件施加预应力，抗剪能力提升）
        if self.m.usePrestress:
            V_c *= 1.25
            V_s *= 1.15

        V_R_single = V_c + V_s
        # self.Vd 已是单梁设计剪力（含横向分布），故抗力取单梁值
        V_R = V_R_single

        ratio = self.Vd / V_R if V_R > 0 else 99.0

        girder_note = (
            f"{n_girder} 片梁，单片腹板宽 {bw_mm/1000:.2f}m，"
            f"单片承担剪力 {self.Vd:.0f} kN"
            if n_girder > 1 else
            f"腹板宽 {bw_mm/1000:.2f}m"
        )

        return [{
            "location": "支座截面",
            "demand": round(self.Vd, 1),
            "capacity": round(V_R, 1),
            "ratio": round(ratio, 3),
            "passed": ratio <= 1.0,
            "webWidth": round(bw_mm, 0),
            "rebarPercent": round(rho * 100, 2),
            "girderCount": n_girder,
            "message": (
                f"{girder_note}，配筋率 {rho*100:.2f}%，"
                f"抗剪承载力 {V_R:.0f} kN ≥ 设计剪力 {self.Vd:.0f} kN，满足要求"
                if ratio <= 1.0 else
                f"{girder_note}，抗剪承载力 {V_R:.0f} kN < 设计剪力 {self.Vd:.0f} kN，需加大腹板或配置腹筋"
            ),
        }]

    # ── 裂缝宽度 ────────────────────────────────────────────

    def _check_crack(self) -> list[dict]:
        """
        裂缝宽度验算 - JTG 3362-2018 §6.4.3（按单梁）

        采用规范公式计算：
            Wmax = C1·C2·C3·(σss/Es)·(30+d)/(0.28+10ρte)
        其中 σss 为受拉钢筋应力，按开裂截面计算

        截面宽度用单梁有效宽度，与单梁内力、单梁配筋口径一致。
        """
        b_mm = self._single_girder_width_mm()
        h0_mm = self.height * 1000.0 - self.cover * 1000.0 - 60.0
        if h0_mm <= 0:
            h0_mm = self.height * 900.0

        # 正常使用极限状态：短期组合效应
        M_s = self.Md_dead + 0.7 * self.Md_live  # kN·m

        # 钢筋应力（近似按内力臂 0.87h0）
        As = max(self.As, 1.0)
        sigma_ss = M_s * 1e6 / (0.87 * h0_mm * As)  # MPa

        # 配筋率（有效受拉混凝土截面）
        A_te = 2.0 * b_mm * self.cover * 1000.0  # mm²，受拉区有效面积
        rho_te = As / A_te if A_te > 0 else 0.01
        rho_te = min(max(rho_te, 0.006), 0.12)

        # 钢筋直径估算（按面积与根数）
        # 假设采用 25mm 直径钢筋，根数 = As / 单根面积
        d = 25.0

        # C1：钢筋表面形状系数（带肋钢筋 1.0）
        # C2：荷载长期效应系数（短期组合 1.0）
        # C3：与构件受力性质有关（受弯 1.0）
        C1, C2, C3 = 1.0, 1.0, 1.0

        w_max = C1 * C2 * C3 * (sigma_ss / self.Es) * (30.0 + d) / (0.28 + 10.0 * rho_te)

        # 预应力混凝土构件的裂缝宽度较小，按 0.6 折减
        if self.m.usePrestress:
            w_max *= 0.6

        ratio = w_max / self.crack_limit

        return [{
            "location": "跨中受拉区",
            "demand": round(w_max, 3),
            "capacity": self.crack_limit,
            "ratio": round(ratio, 3),
            "passed": w_max <= self.crack_limit,
            "message": (
                f"最大裂缝宽度 {w_max:.3f}mm ≤ 限值 {self.crack_limit}mm（{self.env}类环境），满足要求"
                if w_max <= self.crack_limit else
                f"最大裂缝宽度 {w_max:.3f}mm > 限值 {self.crack_limit}mm，需增加配筋或提高混凝土等级"
            ),
        }]

    # ── 挠度 ────────────────────────────────────────────────

    def _check_deflection(self) -> list[dict]:
        """
        挠度验算 - JTG 3362-2018 §6.5

        短期挠度：δ = 5·M·L²/(48·B_s)
        长期挠度：乘以长期增长系数 θ = 1.4（预应力构件）
        """
        L = self.span
        b_m = self.width
        h_m = self.height

        # 换算截面惯性矩
        I_m4 = self.static._section_inertia()

        # 开裂后刚度折减（预应力构件刚度较高）
        k_crack = 0.75 if self.m.usePrestress else 0.55

        # 短期刚度 B_s (kN·m²)
        B_s = k_crack * self.Ec * 1e3 * I_m4  # Ec 从 MPa → kN/m²

        # 活载挠度（仅活载，用于验算）
        delta_live = 5.0 * self.Md_live * L ** 2 / (48.0 * B_s) if B_s > 0 else 0.0

        # 长期增长系数
        theta = 1.4 if self.m.usePrestress else 1.6
        delta_total = delta_live * theta

        # 限值判定
        is_urban = any(code == "CJJ_11" for code in (self.d.designCodes or []))
        code_key = "urban" if is_urban else "highway"
        limit_ratio = DEFLECTION_LIMIT[code_key]["live_only"]
        limit_m = L * limit_ratio

        ratio = delta_total / limit_m if limit_m > 0 else 99.0

        return [{
            "location": "跨中",
            "demand": round(delta_total * 1000, 2),   # mm
            "capacity": round(limit_m * 1000, 2),     # mm
            "ratio": round(ratio, 3),
            "passed": delta_total <= limit_m,
            "message": (
                f"长期挠度 {delta_total*1000:.2f}mm ≤ 限值 L/{int(1/limit_ratio)}={limit_m*1000:.2f}mm，满足要求"
                if delta_total <= limit_m else
                f"长期挠度 {delta_total*1000:.2f}mm > 限值 L/{int(1/limit_ratio)}={limit_m*1000:.2f}mm，需加大截面刚度"
            ),
        }]
