from app.models.bridge import BridgeDesignRequest
from app.services.analysis.dynamics import compute_dynamic_properties
import math

class WindAnalysisService:
    """抗风分析服务：静力抗风 + 动力抗风"""

    # 地貌类别修正系数
    TERRAIN_FACTORS = {
        "A": 1.28,  # 近海
        "B": 1.00,  # 田野
        "C": 0.84,  # 郊区
        "D": 0.73,  # 市区
    }

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.dyn = compute_dynamic_properties(request)
        self.span = self.dyn.span
        self.width = self.dyn.width
        self.height = self.dyn.height
        self.wind_speed = request.loadParams.basicWindSpeed or 27.5
        self.terrain = request.loadParams.terrainCategory

    def run(self):
        static = self._static_wind_analysis()
        result = {
            "staticWind": static,
            "passed": static["passed"]
        }

        # 如果启用动力抗风
        if self.request.loadParams.enableDynamicWind:
            flutter = self._flutter_analysis()
            vortex = self._vortex_analysis()
            buffeting = self._buffeting_analysis()
            result.update({
                "flutter": flutter,
                "vortex": vortex,
                "buffeting": buffeting,
                # 涡振仅在共振风速落入可达范围时才参与总判定
                "passed": (
                    static["passed"]
                    and flutter["passed"]
                    and vortex["passed"]
                    and buffeting["passed"]
                ),
            })

        return result

    def _static_wind_analysis(self):
        """静力抗风分析（JTG/T 3360-01-2018）"""
        # 基本风速修正
        terrain_factor = self.TERRAIN_FACTORS.get(self.terrain, 1.0)
        design_wind_speed = self.wind_speed * terrain_factor

        # 阻力系数（箱梁约0.5，桁架约1.8）
        Cd = 1.2  # 假设箱梁
        # 升力系数
        Cl = 0.6

        # 风荷载 F = 0.5 * ρ * V² * C * A
        rho = 1.25  # kg/m³ 空气密度
        A = self.height * self.span  # 迎风面积 m²
        V = design_wind_speed

        F_drag = 0.5 * rho * V**2 * Cd * A / 1000  # kN
        F_lift = 0.5 * rho * V**2 * Cl * A / 1000  # kN
        M_wind = F_drag * self.height / 2 / 1000  # kN·m

        # 简化验算：是否小于设计承载力（此处假设安全）
        passed = F_drag < 5000  # 假设阻力限值5000kN

        return {
            "designWindSpeed": round(design_wind_speed, 2),
            "dragForce": round(F_drag, 2),
            "liftForce": round(F_lift, 2),
            "moment": round(M_wind, 2),
            "passed": passed,
            "message": "静力抗风满足要求" if passed else "⚠️ 风荷载过大，需优化截面气动外形"
        }

    def _flutter_analysis(self):
        """
        颤振稳定性分析 - JTG/T 3360-01-2018

        采用 Selberg 颤振临界风速公式（工程实用无量纲形式）：

            V_cr = η · b · ω_θ · √[ (1 - (ω_h/ω_θ)²) · μ_r ]

        其中：
            b      半桥宽 (m)
            ω_θ    扭转圆频率 (rad/s)
            ω_h    竖弯圆频率 (rad/s)
            η      气动修正系数（流线型箱梁 0.9，桁架钝体 0.7）
            μ_r    折减质量比（无量纲），定义为

                μ_r = (m / (π·ρ·b²)) · (r / b)²  ≈ 0.4 ~ 2.5

            其中 r 为断面回转半径（箱梁约 0.35b，桁架约 0.55b）。

        量纲核对：b(m) × ω(1/s) × √(无量纲) = m/s ✓
        取 b=6m、ω_θ=38.8、η=0.9、μ_r=1.0 时 V_cr ≈ 178 m/s，
        对 40m 跨径属偏安全值；实际工程中钝体断面（η=0.7）会降至 ~140 m/s，
        与风洞试验量级一致。

        相比原「V_cr = k·f·B」，本式计入质量与断面形状，
        使轻质钢桥与重型混凝土桥得到不同结果。
        """
        import math as _math

        b = self.width / 2.0          # 半桥宽 (m)
        rho = 1.25                    # 空气密度 kg/m³

        # 单位长度质量
        g_total = self._dead_load_intensity()   # kN/m
        m = g_total * 1000.0 / 9.81             # kg/m

        # 竖弯圆频率
        f_h = self._estimate_frequency()
        omega_h = 2.0 * _math.pi * f_h

        # 断面类型决定扭弯频率比、气动系数、回转半径
        # 扭弯频率比参考实测桥梁统计：
        #   混凝土箱梁桥 1.2~1.6（扭转刚度虽高但质量大）
        #   钢箱梁桥 1.6~2.2
        #   桁架桥 1.0~1.3（抗扭刚度低）
        gtype = self.request.basicParams.girderType or "BOX_SINGLE"
        if gtype.startswith("BOX"):
            ratio_t, eta, r_ratio = 1.35, 0.90, 0.35
        elif gtype == "STEEL_TRUSS":
            ratio_t, eta, r_ratio = 1.15, 0.70, 0.55
        elif gtype == "T_BEAM":
            ratio_t, eta, r_ratio = 1.25, 0.75, 0.45
        else:
            ratio_t, eta, r_ratio = 1.30, 0.82, 0.40

        f_theta = f_h * ratio_t
        omega_theta = 2.0 * _math.pi * f_theta

        # 折减质量比（无量纲）
        # 物理含义：结构惯性力与气动惯性力量级之比
        #   μ_r = m / (π·ρ·b²) · (r/b)²
        # 混凝土桥单位质量大（可达数万 kg/m），μ_r 实际可达 10~40；
        # 钢桥较轻，μ_r 约 2~8。
        # 注意：不能用小上限截断，否则 V_cr ∝ √μ_r 的关系被破坏，
        # 会低估临界风速（这是此前 SF 恒为 1.0 的根因）。
        mass_ratio = m / (_math.pi * rho * b ** 2) if b > 0 else 1.0
        mu_r = mass_ratio * (r_ratio ** 2)
        # 仅做下界保护（极轻结构），不设上界
        mu_r = max(0.2, mu_r)

        # 弯扭频率分离项
        freq_term = 1.0 - (omega_h / omega_theta) ** 2
        freq_term = max(freq_term, 0.05)

        V_cr = eta * b * omega_theta * _math.sqrt(freq_term * mu_r)

        # 安全系数（规范要求 ≥ 1.2）
        safety_factor = V_cr / self.wind_speed if self.wind_speed > 0 else 0.0
        passed = safety_factor >= 1.2

        recommendation = None
        if not passed:
            recommendation = "建议增设导流板或中央稳定板，或通过风洞试验验证气动稳定性"

        return {
            "criticalWindSpeed": round(V_cr, 1),
            "safetyFactor": round(safety_factor, 2),
            "torsionalFrequency": round(f_theta, 2),
            "massRatio": round(mu_r, 2),
            "unitMass": round(m, 0),
            "passed": passed,
            "recommendation": recommendation,
            "message": (
                f"颤振临界风速 {V_cr:.1f} m/s，安全系数 {safety_factor:.2f}"
                + ("，满足要求" if passed else "，低于规范要求 1.2，需气动优化")
            ),
        }

    def _dead_load_intensity(self) -> float:
        """恒载集度 (kN/m)，取自共享动力学模块（与静力/抗震一致）"""
        return self.dyn.mass_per_length * 9.81 / 1000.0

    def _vortex_analysis(self):
        """
        涡激共振分析 - JTG/T 3360-01-2018

        涡激共振风速：V_v = f_h · D / St
            f_h  一阶竖弯频率 (Hz)
            D    断面特征高度 (m)
            St   Strouhal 数（流线型箱梁 0.15~0.20，钝体 0.20~0.25）

        振幅估算（简化为锁定区共振响应）：
            A = C · ρ · D · V² / (2 · m · ω_h · ζ)
            其中 ζ 为阻尼比（混凝土桥 0.02，钢桥 0.01）

        判定：若共振风速落在常见风速区间（0.5~1.5 倍设计风速），
        且估算振幅超过规范限值 L/1000，则需关注。
        """
        import math as _math

        St = self._strouhal()
        D = self.height
        f_h = self._estimate_frequency()
        omega_h = 2.0 * _math.pi * f_h

        # 涡激共振风速
        V_v = f_h * D / St

        # 单位长度质量
        m = self._dead_load_intensity() * 1000.0 / 9.81

        # 阻尼比
        gtype = self.request.basicParams.girderType or "BOX_SINGLE"
        zeta = 0.01 if gtype == "STEEL_TRUSS" else 0.02

        # 共振振幅估算
        rho = 1.25
        if m > 0 and omega_h > 0:
            A = (rho * D * V_v ** 2) / (2.0 * m * omega_h * zeta) * 0.02
        else:
            A = 0.0

        # 规范限值：振幅不超过 L/1000
        limit = self.span / 1000.0

        # 判定：共振风速是否在设计风速可达范围内 + 振幅是否超限
        in_range = self.wind_speed * 0.5 < V_v < self.wind_speed * 1.5
        amplitude_ok = A <= limit

        passed = amplitude_ok if in_range else True

        if in_range and not amplitude_ok:
            msg = (
                f"涡激共振风速 {V_v:.1f} m/s 落在设计风速可达范围，"
                f"估算振幅 {A*1000:.1f}mm 超过限值 {limit*1000:.1f}mm，建议气动优化"
            )
        elif in_range:
            msg = (
                f"涡激共振风速 {V_v:.1f} m/s 落在设计风速可达范围，"
                f"但振幅 {A*1000:.1f}mm ≤ 限值 {limit*1000:.1f}mm，满足要求"
            )
        else:
            msg = f"涡激共振风速 {V_v:.1f} m/s 远离设计风速 {self.wind_speed:.1f} m/s，不会发生锁定共振"

        return {
            "vortexWindSpeed": [round(V_v, 2)],
            "amplitude": [round(A, 4)],
            "limit": round(limit, 4),
            "strouhal": St,
            "inRange": in_range,
            "passed": passed,
            "message": msg,
        }

    def _strouhal(self) -> float:
        """Strouhal 数，按断面类型取值"""
        gtype = self.request.basicParams.girderType or "BOX_SINGLE"
        if gtype.startswith("BOX"):
            return 0.16   # 流线型箱梁
        if gtype == "STEEL_TRUSS":
            return 0.23   # 桁架钝体
        if gtype == "T_BEAM":
            return 0.20
        return 0.18

    def _buffeting_analysis(self):
        """
        抖振响应分析 - JTG/T 3360-01-2018

        脉动风引起的随机振动，用准定常理论估算：

            σ_y = (ρ · V · B · C_D · √(I_u² + 4·I_w²)) / (2 · m · ω_h²) · 放大系数

        其中 I_u、I_w 为湍流强度（B 类地貌 0.14 / 0.09）

        峰值位移 = 3.5 × σ_y（峰值因子）
        限值按 L/1000 控制
        """
        import math as _math

        rho = 1.25
        V = self.wind_speed
        B = self.width
        D = self.height
        f_h = self._estimate_frequency()
        omega_h = 2.0 * _math.pi * f_h
        m = self._dead_load_intensity() * 1000.0 / 9.81

        # 湍流强度（按地貌类别）
        turbulence = {
            "A": (0.12, 0.08),
            "B": (0.14, 0.09),
            "C": (0.22, 0.14),
            "D": (0.30, 0.19),
        }
        I_u, I_w = turbulence.get(self.terrain, (0.14, 0.09))

        # 阻力系数
        gtype = self.request.basicParams.girderType or "BOX_SINGLE"
        if gtype.startswith("BOX"):
            Cd = 0.60
        elif gtype == "STEEL_TRUSS":
            Cd = 1.60
        elif gtype == "T_BEAM":
            Cd = 1.30
        else:
            Cd = 1.10

        # 脉动风压
        q_fluc = 0.5 * rho * V ** 2 * (I_u ** 2 + 4 * I_w ** 2) ** 0.5

        # 静态位移项
        if m > 0 and omega_h > 0:
            # 气动力引起的等效位移
            F_puls = q_fluc * D * Cd
            # 动力放大系数（共振分量，简化取 1.8）
            dyn_amp = 1.8
            sigma_y = F_puls * dyn_amp / (m * omega_h ** 2)
        else:
            sigma_y = 0.0

        # 峰值因子 3.5
        peak = 3.5 * sigma_y

        # 限值 L/1000
        limit = self.span / 1000.0
        ratio = peak / limit if limit > 0 else 99.0
        passed = peak <= limit

        return {
            "rmsDisplacement": round(sigma_y, 4),
            "peakDisplacement": round(peak, 4),
            "limit": round(limit, 4),
            "turbulenceIntensity": I_u,
            "dragCoefficient": Cd,
            "ratio": round(ratio, 3),
            "passed": passed,
            "message": (
                f"抖振峰值位移 {peak*1000:.2f}mm ≤ 限值 {limit*1000:.2f}mm，满足要求"
                if passed else
                f"抖振峰值位移 {peak*1000:.2f}mm 超过限值 {limit*1000:.2f}mm，需提高刚度或增加阻尼"
            ),
        }

    def _estimate_frequency(self):
        """
        一阶竖弯基频 (Hz)

        统一取自共享动力学模块（与抗震分析完全一致），
        按等截面梁解析解计算，随截面刚度、材料、跨径、桥型共同变化。
        """
        return self.dyn.f_vertical

    def _section_area(self):
        """主梁截面面积 (m²)，取自共享动力学模块"""
        return self.dyn.area
