"""
抗震分析服务

依据：JTG/T 2231-01-2020《公路桥梁抗震设计规范》

核心改进：
- 自振周期改用结构动力学解析解（与抗风分析共用 dynamics 模块），
  不再使用 T = 0.018L 的经验拟合式
- 地震力按实际质量与反应谱计算
- 位移按反应谱位移关系 Sd = Sa · (T/2π)² 计算
- 时程分析给出基于设计谱的包络估计，而非固定示例值
"""

import math

from app.models.bridge import BridgeDesignRequest
from app.services.analysis.dynamics import compute_dynamic_properties
from app.data.standards.parameters import SEISMIC_ACCELERATION, SITE_CHARACTERISTIC_PERIOD
from app.data.standards.ground_motions import (
    PRESET_MAP,
    MOTION_PRESETS,
    generate_matched_wave,
    compute_spectrum,
    scale_to_period,
    newmark_sdof,
)


# 抗震重要性系数 - JTG/T 2231-01-2020 §3.2.2
SEISMIC_IMPORTANCE = {
    1: 1.3,   # 一级（A 类桥梁）
    2: 1.0,   # 二级（B 类桥梁）
    3: 0.8,   # 三级（C 类桥梁）
}

# 阻尼调整系数（钢筋混凝土桥 0.05 阻尼比）
DAMPING_FACTOR = 1.0

# 位移限值（按抗震设防目标）
DISPLACEMENT_LIMIT_RATIO = 1.0 / 300.0   # E1 地震作用下墩顶位移限值

# 时程分析默认选取的 3 组波（规范要求不少于 3 组）
DEFAULT_MOTIONS = ["artificial_1", "artificial_2", "el_centro_type"]


class SeismicAnalysisService:
    """抗震分析服务：反应谱法 + 时程分析"""

    def __init__(self, request: BridgeDesignRequest):
        self.request = request
        self.b = request.basicParams
        self.l = request.loadParams
        self.d = request.designRequirements

        # 共享动力学特性
        self.dyn = compute_dynamic_properties(request)

        self.span = self.dyn.span
        self.width = self.dyn.width
        self.height = self.dyn.height
        self.mass = self.dyn.static_mass           # kg
        self.intensity = self.l.seismicIntensity or "7"
        self.site_cat = self.l.siteCategory or "II"
        self.seismic_group = self.l.seismicGroup or "FIRST"

        # 重要性系数
        grade = self.d.safetyGrade or 2
        self.gamma_I = SEISMIC_IMPORTANCE.get(grade, 1.0)

    # ── 反应谱参数 ──────────────────────────────────────────

    def _design_acceleration(self) -> float:
        """设计基本地震动加速度峰值 A (g)"""
        return SEISMIC_ACCELERATION.get(self.intensity, 0.10)

    def _characteristic_period(self) -> float:
        """场地特征周期 Tg (s)"""
        site = SITE_CHARACTERISTIC_PERIOD.get(self.site_cat, {})
        return site.get(self.seismic_group, 0.35)

    def _response_spectrum(self, T: float) -> float:
        """
        地震影响系数 α(T) - JTG/T 2231-01-2020 §5.2

        规范反应谱形状：
            T < 0.1s       : α = (0.45 + 5.5T) · α_max
            0.1 ≤ T ≤ Tg   : α = α_max
            Tg < T ≤ 10Tg  : α = α_max · (Tg/T)^0.9
            T > 10Tg       : α = α_max · 0.9^(...)

        其中 α_max = 2.25 · Ci · Cs · A
        """
        Tg = self._characteristic_period()
        A = self._design_acceleration()

        # 场地系数 Cs（Ⅰ类 0.9，Ⅱ类 1.0，Ⅲ类 1.1，Ⅳ类 1.2）
        Cs = {"I": 0.9, "II": 1.0, "III": 1.1, "IV": 1.2}.get(self.site_cat, 1.0)

        alpha_max = 2.25 * DAMPING_FACTOR * Cs * A

        if T <= 0.0:
            return alpha_max * 0.45
        if T < 0.1:
            return alpha_max * (0.45 + 5.5 * T)
        if T <= Tg:
            return alpha_max
        if T <= 10.0 * Tg:
            return alpha_max * (Tg / T) ** 0.9
        # 长周期段
        return alpha_max * (Tg / T) ** 0.9 * 0.6

    # ── 反应谱分析 ──────────────────────────────────────────

    def _response_spectrum_analysis(self) -> dict:
        """
        反应谱法分析

        地震力：F = α · G_eq
        其中 G_eq 为等效总重力荷载 = 结构总质量 × g

        位移：Sd = Sa · (T / 2π)²
        其中 Sa = α · g 为谱加速度
        """
        T1 = self.dyn.T_vertical
        alpha = self._response_spectrum(T1)

        # 等效总重力荷载 (kN)
        G_eq = self.mass * 9.81 / 1000.0 if self.mass > 1e5 else self.mass * 9.81
        # 统一为 kN：mass(kg) × 9.81(m/s²) / 1000 = kN
        G_eq = self.mass * 9.81 / 1000.0

        # 地震力 (kN)，计入重要性系数
        F_eq = self.gamma_I * alpha * G_eq

        # 谱加速度 (m/s²)
        Sa = alpha * 9.81

        # 谱位移 (m)
        omega = 2.0 * math.pi / T1 if T1 > 0 else 1.0
        Sd = Sa / (omega ** 2)

        # 墩顶位移放大（多自由度效应，取 1.3 倍）
        displacement = Sd * 1.3

        # 地震弯矩：按 F 作用于上部结构重心，力臂取墩高的一半估算
        pier_height = max(4.0, self.height * 2.5)
        moment = F_eq * pier_height * 0.6

        # 位移限值
        disp_limit = self.span * DISPLACEMENT_LIMIT_RATIO
        passed = displacement <= disp_limit

        return {
            "maxDisplacement": round(displacement * 1000, 2),   # mm
            "maxForce": round(F_eq, 1),
            "maxMoment": round(moment, 1),
            "period": round(T1, 3),
            "seismicCoeff": round(alpha, 4),
            "characteristicPeriod": round(self._characteristic_period(), 3),
            "designAcceleration": round(self._design_acceleration(), 3),
            "displacementLimit": round(disp_limit * 1000, 2),
            "passed": passed,
            "message": (
                f"E{self.intensity} 度地震（T={T1:.3f}s，α={alpha:.4f}）作用下，"
                f"位移 {displacement*1000:.2f}mm ≤ 限值 {disp_limit*1000:.2f}mm，满足要求"
                if passed else
                f"E{self.intensity} 度地震作用下位移 {displacement*1000:.2f}mm "
                f"超过限值 {disp_limit*1000:.2f}mm，需加强墩身刚度或采用减隔震措施"
            ),
        }

    # ── 时程分析 ────────────────────────────────────────────

    def _time_history_analysis(self) -> dict:
        """
        时程分析（真实逐步积分）

        依据 JTG/T 2231-01-2020 §5.3：
            采用不少于 3 组加速度时程曲线，其中至少一组为人工模拟波；
            各时程曲线的平均地震影响系数曲线应与振型分解反应谱法所用
            地震影响系数曲线在统计意义上相符。

        实现：
            1. 选取 3 组地震波（2 组人工波 + 1 组实测特征波）
            2. 各组按结构基本周期 T1 处的谱值缩放，与设计谱对齐
            3. 对每组波用 Newmark-β 积分求解结构响应
            4. 取 3 组响应的包络值作为设计值

        与反应谱法的关系：
            反应谱法是时程分析的统计平均，两者结果应处于同一量级。
            本实现同时给出两者比值，便于校核。
        """
        T1 = self.dyn.T_vertical
        zeta = 0.05

        # 目标谱：与反应谱法使用同一条设计谱
        def target_sa(T: float) -> float:
            return self._response_spectrum(T)

        # 控制周期：聚焦结构响应敏感的区间
        # 规范关切的是结构周期附近（0.5T1 ~ 3T1），而非全频段。
        # 若把 0.1~5s 全纳入控制目标，谐波能量被摊薄，反而哪个周期都匹配不好。
        control_periods = []
        lo = max(0.20, T1 * 0.5)
        hi = min(6.0, T1 * 3.0)
        if hi <= lo:
            hi = lo * 2.0
        p = lo
        while p <= hi * 1.001:
            control_periods.append(round(p, 3))
            p *= 1.30
        # 确保 T1 本身在控制点中
        control_periods.append(round(T1, 3))
        control_periods = sorted(set(control_periods))

        # SDOF → MDOF 位移放大系数（与反应谱法保持一致）
        mdof_factor = 1.3

        total_mass = self.dyn.static_mass       # kg

        motion_results = []

        # 参与组合的振型（前 3 阶，质量参与通常 >90%）
        mode_list = self.dyn.modes[:3]

        for key in DEFAULT_MOTIONS:
            preset = PRESET_MAP.get(key)
            if preset is None:
                continue

            # 生成谱匹配波
            sig, dt_m, rep = generate_matched_wave(
                preset, target_sa, control_periods,
                seed=hash(key) & 0xFFFF,
                pga_override=min(0.30, self._design_acceleration() * 2.0),
                iterations=8, tolerance=0.20,
            )

            # 按结构基本周期 T1 缩放至设计谱（规范标准做法）
            t1_target = target_sa(T1)
            sig, scale = scale_to_period(sig, dt_m, T1, t1_target, zeta)

            # 逐模态积分，记录各模态响应
            mode_details = []
            sa_first = 0.0
            sd_first = 0.0
            for md in mode_list:
                Tm = md.period
                if Tm <= 0:
                    continue
                rm = newmark_sdof(Tm, zeta, sig, dt_m)
                mode_details.append({
                    "order": md.order,
                    "period": Tm,
                    "sd": round(rm["u"] * 1000, 2),
                    "participation": md.participation,
                })
                if md.order == 1:
                    sd_first = rm["u"]
                    sa_first = rm["a"] / 9.81

            # 位移取第一模态 SDOF 响应 × 多自由度放大系数
            # （与反应谱法采用相同口径，便于相互校核；
            #   各模态响应在 modes 字段中单独列出供参考）
            sd = sd_first * mdof_factor

            # 地震力：F = m · Sa(T1) · g
            f_eq = total_mass * sa_first * 9.81 / 1000.0   # N → kN

            # 墩底弯矩
            pier_h = max(4.0, self.height * 2.5)
            moment = f_eq * pier_h

            # 谱匹配质量指标
            # 1) T1 处匹配精度：这是缩放目标点，应接近 0
            r_t1 = newmark_sdof(T1, zeta, sig, dt_m)
            sa_t1 = r_t1["a"] / 9.81
            t1_dev = abs(sa_t1 / t1_target - 1.0) if t1_target > 1e-6 else 0.0

            # 2) 关心区间频谱形状偏差：如实记录，供使用者判断分析质量
            judge_periods = [p for p in control_periods if p >= max(0.20, T1 * 0.5)]
            spec_after = compute_spectrum(sig, dt_m, judge_periods, zeta)
            devs = []
            for sp in spec_after:
                tgt = target_sa(sp["period"])
                if tgt > 1e-6:
                    devs.append(abs(sp["sa"] / tgt - 1.0))
            dev_after = max(devs) if devs else 0.0

            motion_results.append({
                "key": key,
                "name": preset.name,
                "pga": round(max(abs(v) for v in sig) / 9.81, 4),
                "scaleFactor": round(scale, 3),
                "sd": round(sd * 1000, 2),          # mm
                "sa": round(sa_first, 4),           # g
                "force": round(f_eq, 1),            # kN
                "moment": round(moment, 1),         # kN·m
                "modes": mode_details,
                "t1Deviation": round(t1_dev, 4),
                "spectrumDeviation": round(dev_after, 3),
            })

        if not motion_results:
            return {
                "maxDisplacement": 0.0,
                "maxForce": 0.0,
                "maxMoment": 0.0,
                "passed": False,
                "message": "未能生成有效地震波",
                "motions": [],
            }

        # 取包络（3 组波的最大值）
        max_sd = max(r["sd"] for r in motion_results)
        max_force = max(r["force"] for r in motion_results)
        max_moment = max(r["moment"] for r in motion_results)
        avg_sa = sum(r["sa"] for r in motion_results) / len(motion_results)

        # 位移限值
        disp_limit = self.span * DISPLACEMENT_LIMIT_RATIO
        passed = (max_sd / 1000.0) <= disp_limit

        # 与反应谱法对比
        rs = self._response_spectrum_analysis() if self.l.enableResponseSpectrum is not False else None
        ratio_note = ""
        if rs:
            ratio = (max_sd / 1000.0) / (rs["maxDisplacement"] / 1000.0) if rs["maxDisplacement"] > 0 else 0
            ratio_note = f"，与反应谱法比值 {ratio:.2f}"

        # 质量指标
        max_t1_dev = max(r["t1Deviation"] for r in motion_results)
        max_spec_dev = max(r["spectrumDeviation"] for r in motion_results)

        return {
            "maxDisplacement": round(max_sd, 2),      # mm
            "maxForce": round(max_force, 1),
            "maxMoment": round(max_moment, 1),
            "avgSpectralAccel": round(avg_sa, 4),
            "displacementLimit": round(disp_limit * 1000, 2),
            "motionsUsed": len(motion_results),
            "motions": motion_results,
            "maxT1Deviation": round(max_t1_dev, 4),
            "maxSpectrumDeviation": round(max_spec_dev, 3),
            "passed": passed,
            "message": (
                f"采用 {len(motion_results)} 组地震波时程分析（Newmark-β 逐步积分），"
                f"包络位移 {max_sd:.2f}mm ≤ 限值 {disp_limit*1000:.2f}mm"
                f"{ratio_note}，满足要求。"
                f"T1 处谱匹配偏差 {max_t1_dev*100:.1f}%"
                if passed else
                f"采用 {len(motion_results)} 组地震波时程分析，"
                f"包络位移 {max_sd:.2f}mm 超过限值 {disp_limit*1000:.2f}mm，"
                f"需加强墩身刚度或采用减隔震措施"
            ),
        }

    # ── 动力特性 ────────────────────────────────────────────

    def _dynamic_characteristics(self) -> dict:
        """动力特性：自振频率与振型（来自共享动力学模块）"""
        modes = []
        cumulative = 0.0
        for m in self.dyn.modes:
            cumulative += m.participation
            modes.append({
                "mode": m.order,
                "frequency": m.frequency,
                "period": m.period,
                "participationRatio": m.participation,
                "description": m.description,
            })

        return {
            "modes": modes,
            "totalParticipation": round(min(cumulative, 1.0), 3),
            "fundamentalPeriod": round(self.dyn.T_vertical, 3),
            "fundamentalFrequency": round(self.dyn.f_vertical, 3),
            "torsionalFrequency": round(self.dyn.f_torsional, 3),
            "lateralFrequency": round(self.dyn.f_lateral, 3),
            "massPerLength": round(self.dyn.mass_per_length, 0),
            "message": (
                f"一阶竖弯 T={self.dyn.T_vertical:.3f}s（f={self.dyn.f_vertical:.3f}Hz），"
                f"前 {len(modes)} 阶振型质量参与系数累计 {cumulative*100:.1f}%，"
                + ("满足规范 90% 要求" if cumulative >= 0.90 else "未达 90%，建议增加振型数")
            ),
        }

    # ── 主入口 ──────────────────────────────────────────────

    def run(self) -> dict:
        result = {}

        if self.l.enableResponseSpectrum is not False:
            result["responseSpectrum"] = self._response_spectrum_analysis()

        if self.l.enableTimeHistory:
            result["timeHistory"] = self._time_history_analysis()

        result["dynamicCharacteristics"] = self._dynamic_characteristics()

        checks = [result.get("responseSpectrum"), result.get("timeHistory")]
        result["passed"] = all(c.get("passed", True) for c in checks if c)

        return result

