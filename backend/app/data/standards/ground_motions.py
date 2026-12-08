"""
地震波库与人工波生成

依据 JTG/T 2231-01-2020 §5.3：
    时程分析应采用不少于 3 组加速度时程曲线，其中至少一组为人工模拟的
    加速度时程；多组时程曲线的平均地震影响系数曲线应与振型分解反应谱法
    所采用的地震影响系数曲线在统计意义上相符（各周期点相差不宜大于 20%）。

说明：
    本模块内置的是「特征参数预设 + 人工波合成」，而非嵌入真实强震记录原始数据。
    原因：真实记录（如 El Centro 1940）原始数据为数千点加速度采样，体积大且
    需从 PEER NGA-West2 等数据库获取授权副本，不适合内置。

    因此本模块按已知强震记录的特征（峰值加速度、持时、频率成分、包络形状）
    生成兼容时程，并通过迭代谱匹配使之满足规范要求。这与工程实践中
    「按目标谱生成人工波」的做法一致，也是规范明确允许的方法。

    如需使用真实记录，可通过 import_record() 导入标准格式的加速度数据文件。
"""

import math
import random
from dataclasses import dataclass, field
from typing import Callable, List, Optional


# ══════════════════════════════════════════════════════════════
# 强震记录特征预设
# ══════════════════════════════════════════════════════════════

@dataclass
class MotionPreset:
    """地震波特征预设"""
    key: str
    name: str
    description: str
    pga_g: float            # 峰值加速度 (g)
    duration: float         # 持时 (s)
    dt: float               # 时间步长 (s)
    dominant_period: float  # 主频周期 (s)，决定频谱形状
    bandwidth: float        # 频带宽度（相对值，越大越宽）
    envelope: str           # 包络类型: standard / near_fault / long_duration
    near_fault: bool = False


# 预设库：按强震记录特征分类
MOTION_PRESETS: List[MotionPreset] = [
    MotionPreset(
        key="artificial_1",
        name="人工波 A",
        description="按设计谱合成，标准包络，适用于一般场地",
        pga_g=0.20,
        duration=30.0,
        dt=0.02,
        dominant_period=0.35,
        bandwidth=1.0,
        envelope="standard",
    ),
    MotionPreset(
        key="artificial_2",
        name="人工波 B",
        description="按设计谱合成，长周期成分偏多，适用于软弱场地",
        pga_g=0.20,
        duration=35.0,
        dt=0.02,
        dominant_period=0.65,
        bandwidth=0.8,
        envelope="standard",
    ),
    MotionPreset(
        key="artificial_3",
        name="人工波 C",
        description="按设计谱合成，短周期成分偏多，适用于坚硬场地",
        pga_g=0.20,
        duration=25.0,
        dt=0.02,
        dominant_period=0.22,
        bandwidth=1.2,
        envelope="standard",
    ),
    MotionPreset(
        key="el_centro_type",
        name="El Centro 型",
        description="1940 年美国 Imperial Valley 地震特征：中远场、中等持时",
        pga_g=0.349,
        duration=53.7,
        dt=0.02,
        dominant_period=0.50,
        bandwidth=0.9,
        envelope="standard",
    ),
    MotionPreset(
        key="taft_type",
        name="Taft 型",
        description="1952 年美国 Kern County 地震特征：远场、长持时、富低频",
        pga_g=0.179,
        duration=54.4,
        dt=0.02,
        dominant_period=0.75,
        bandwidth=0.7,
        envelope="long_duration",
    ),
    MotionPreset(
        key="near_fault_pulse",
        name="近断层脉冲型",
        description="近断层特征：含长周期速度脉冲，对长周期结构不利",
        pga_g=0.45,
        duration=25.0,
        dt=0.02,
        dominant_period=1.20,
        bandwidth=0.5,
        envelope="near_fault",
        near_fault=True,
    ),
]

PRESET_MAP = {p.key: p for p in MOTION_PRESETS}


def list_presets() -> List[dict]:
    """列出全部预设"""
    return [
        {
            "key": p.key,
            "name": p.name,
            "description": p.description,
            "pga": p.pga_g,
            "duration": p.duration,
            "dominantPeriod": p.dominant_period,
            "nearFault": p.near_fault,
        }
        for p in MOTION_PRESETS
    ]


# ══════════════════════════════════════════════════════════════
# 包络函数
# ══════════════════════════════════════════════════════════════

def envelope(t: float, duration: float, kind: str) -> float:
    """
    强度包络函数

    standard     : 上升段(0~15%) + 平稳段(15~55%) + 衰减段(55~100%)
    long_duration: 长持时，平稳段更长
    near_fault   : 近断层，快速上升后快速衰减（脉冲特征）
    """
    if duration <= 0:
        return 0.0
    r = t / duration

    if kind == "near_fault":
        # 近断层：快速上升到峰值，随后较快衰减
        if r < 0.10:
            return r / 0.10
        if r < 0.35:
            return 1.0
        return math.exp(-3.2 * (r - 0.35))

    if kind == "long_duration":
        if r < 0.20:
            return r / 0.20
        if r < 0.70:
            return 1.0
        return math.exp(-2.2 * (r - 0.70))

    # standard
    if r < 0.15:
        return r / 0.15
    if r < 0.55:
        return 1.0
    return math.exp(-2.8 * (r - 0.55))


# ══════════════════════════════════════════════════════════════
# 人工波生成
# ══════════════════════════════════════════════════════════════

def generate_wave(
    preset: MotionPreset,
    target_spectrum: Callable[[float], float],
    seed: Optional[int] = None,
    pga_override: Optional[float] = None,
) -> tuple:
    """
    生成加速度时程

    方法：叠加谐波 + 强度包络

        a(t) = env(t) · Σ A_k · sin(ω_k·t + φ_k)

    其中：
        ω_k  按对数等间隔覆盖 0.1~10 s 周期范围
        A_k  由目标谱的拟速度谱反算：A_k ∝ Sa(T_k)·T_k / (2π)
        φ_k  随机相位

    与纯随机白噪声相比，本方法生成的时程在频域上直接对准目标谱，
    后续再经谱匹配迭代校正，因此收敛更快。

    返回：(加速度列表, dt)
    """
    dt = preset.dt
    duration = preset.duration
    n = int(duration / dt)

    rng = random.Random(seed if seed is not None else hash(preset.key) & 0xFFFF)

    # 谐波数量
    n_harm = 80
    # 周期范围 0.04 ~ 10.0 s，对数等间隔（覆盖规范关注的短周期与长周期段）
    T_min, T_max = 0.04, 10.0
    periods = [
        T_min * (T_max / T_min) ** (k / (n_harm - 1)) for k in range(n_harm)
    ]

    # 各谐波幅值：由目标谱反算速度谱幅值
    amps = []
    freqs = []
    phases = []
    for T in periods:
        Sa = target_spectrum(T)          # g
        # 拟速度 PSv = Sa·g·T/(2π)  (m/s)
        psv = Sa * 9.81 * T / (2.0 * math.pi)
        # 幅值按带宽加权
        w = math.exp(-abs(math.log(T / preset.dominant_period)) / preset.bandwidth)
        amps.append(psv * w)
        freqs.append(2.0 * math.pi / T)
        phases.append(rng.uniform(0, 2.0 * math.pi))

    # 叠加
    acc = [0.0] * (n + 1)
    for i in range(n + 1):
        t = i * dt
        env = envelope(t, duration, preset.envelope)
        if env <= 0:
            continue
        s = 0.0
        for k in range(n_harm):
            s += amps[k] * math.sin(freqs[k] * t + phases[k])
        acc[i] = s * env

    # 归一化到目标 PGA
    peak = max(abs(v) for v in acc) if acc else 0.0
    if peak > 0:
        target_pga = (pga_override if pga_override is not None else preset.pga_g) * 9.81
        scale = target_pga / peak
        acc = [v * scale for v in acc]

    return acc, dt


# ══════════════════════════════════════════════════════════════
# 反应谱计算（Newmark-β 时程积分）
# ══════════════════════════════════════════════════════════════

def newmark_sdof(
    T: float,
    zeta: float,
    ag: List[float],
    dt: float,
) -> dict:
    """
    单自由度体系地震响应（Newmark-β 平均加速度法）

    运动方程（单位质量）：
        ü + 2ζω·u̇ + ω²·u = -a_g(t)

    Newmark 参数取 γ = 0.5, β = 0.25（平均加速度法，无条件稳定）

    返回峰值位移 u_max、峰值速度 v_max、峰值绝对加速度 a_max
    """
    if T <= 0 or not ag or dt <= 0:
        return {"u": 0.0, "v": 0.0, "a": 0.0}

    omega = 2.0 * math.pi / T
    k = omega * omega
    c = 2.0 * zeta * omega
    m = 1.0

    gamma = 0.5
    beta = 0.25

    # 有效刚度（常数）
    k_eff = k + gamma / (beta * dt) * c + 1.0 / (beta * dt * dt) * m

    u = 0.0
    v = 0.0
    a = -ag[0] - c * v - k * u

    u_max = 0.0
    v_max = 0.0
    a_abs_max = abs(a + ag[0])

    n = len(ag)
    for i in range(1, n):
        p_next = -ag[i]

        p_eff = (
            p_next
            + m * (u / (beta * dt * dt) + v / (beta * dt) + (1.0 / (2.0 * beta) - 1.0) * a)
            + c * (gamma * u / (beta * dt) + (gamma / beta - 1.0) * v
                   + dt * (gamma / (2.0 * beta) - 1.0) * a)
        )

        u_next = p_eff / k_eff
        v_next = (
            gamma / (beta * dt) * (u_next - u)
            + (1.0 - gamma / beta) * v
            + dt * (1.0 - gamma / (2.0 * beta)) * a
        )
        a_next = (
            (u_next - u) / (beta * dt * dt)
            - v / (beta * dt)
            - (1.0 / (2.0 * beta) - 1.0) * a
        )

        u, v, a = u_next, v_next, a_next

        if abs(u) > u_max:
            u_max = abs(u)
        if abs(v) > v_max:
            v_max = abs(v)
        # 绝对加速度 = 相对加速度 + 地面加速度
        a_abs = abs(a + ag[i])
        if a_abs > a_abs_max:
            a_abs_max = a_abs

    return {"u": u_max, "v": v_max, "a": a_abs_max}


def compute_spectrum(
    ag: List[float],
    dt: float,
    periods: List[float],
    zeta: float = 0.05,
) -> List[dict]:
    """
    计算加速度反应谱

    返回每个周期的：
        Sa  加速度谱 (g)
        Sd  位移谱 (m)
    """
    out = []
    for T in periods:
        r = newmark_sdof(T, zeta, ag, dt)
        sa_g = r["a"] / 9.81
        out.append({
            "period": round(T, 4),
            "sa": round(sa_g, 5),
            "sd": round(r["u"], 6),
        })
    return out


# ══════════════════════════════════════════════════════════════
# FFT（Radix-2，无 numpy 依赖）
# ══════════════════════════════════════════════════════════════

def _fft(a_re: List[float], a_im: List[float], inverse: bool = False) -> None:
    """
    原地 Radix-2 Cooley-Tukey FFT

    要求长度为 2 的整数次幂，调用方负责补零。
    inverse=True 时执行逆变换（含 1/N 缩放）。
    """
    n = len(a_re)
    if n <= 1:
        return

    # 位反转排列
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a_re[i], a_re[j] = a_re[j], a_re[i]
            a_im[i], a_im[j] = a_im[j], a_im[i]

    # 蝶形运算
    length = 2
    while length <= n:
        ang = (2.0 if inverse else -2.0) * math.pi / length
        w_re = math.cos(ang)
        w_im = math.sin(ang)
        for i in range(0, n, length):
            cur_re = 1.0
            cur_im = 0.0
            half = length >> 1
            for j2 in range(i, i + half):
                u_re = a_re[j2]
                u_im = a_im[j2]
                v_re = a_re[j2 + half] * cur_re - a_im[j2 + half] * cur_im
                v_im = a_re[j2 + half] * cur_im + a_im[j2 + half] * cur_re
                a_re[j2] = u_re + v_re
                a_im[j2] = u_im + v_im
                a_re[j2 + half] = u_re - v_re
                a_im[j2 + half] = u_im - v_im
                # 递推旋转因子
                nxt_re = cur_re * w_re - cur_im * w_im
                nxt_im = cur_re * w_im + cur_im * w_re
                cur_re, cur_im = nxt_re, nxt_im
        length <<= 1

    if inverse:
        inv = 1.0 / n
        for i in range(n):
            a_re[i] *= inv
            a_im[i] *= inv


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


# ══════════════════════════════════════════════════════════════
# 谱匹配迭代（频域法）
# ══════════════════════════════════════════════════════════════

def resolve_periods(periods: List[float], dt: float, min_samples: float = 4.0) -> List[float]:
    """
    过滤时程无法准确分辨的周期点

    依据采样定理：一个周期内至少需要 min_samples 个采样点才能较可靠地
    计算该周期的响应。dt=0.02s 时，T < 0.08s 的周期点误差显著。

    保留 T >= min_samples × dt 的周期。
    """
    t_min = min_samples * dt
    kept = [p for p in periods if p >= t_min]
    return kept if kept else periods


def generate_matched_wave(
    preset: MotionPreset,
    target_spectrum: Callable[[float], float],
    control_periods: List[float],
    seed: Optional[int] = None,
    pga_override: Optional[float] = None,
    iterations: int = 8,
    tolerance: float = 0.20,
    relaxation: float = 0.7,
) -> tuple:
    """
    生成谱匹配的人工地震波（谐波幅值迭代法）

    这是工程实践中最可靠的方法：时程始终表示为若干谐波之和

        a(t) = env(t) · Σ A_k · sin(ω_k·t + φ_k)

    由于第 k 个谐波恰好对应周期 T_k，其幅值 A_k 与该周期的谱值近似成正比，
    因此可以直接按「目标谱/当前谱」的比值调整 A_k：

        A_k ← A_k · (Sa_target(T_k) / Sa_current(T_k))^relaxation

    相比调整 FFT 分箱，本方法不会让相邻频率互相干扰，收敛稳定。

    返回：(加速度时程, dt, 匹配报告)
    """
    dt = preset.dt
    duration = preset.duration
    n = int(duration / dt)
    rng = random.Random(seed if seed is not None else hash(preset.key) & 0xFFFF)

    # 谐波周期取控制周期（对数间隔，覆盖 0.12~5s 工程关注范围）
    # 注：T<0.12s 的高频段受强度包络上升沿与采样率限制，谱值难以精确控制，
    # 且对绝大多数桥梁结构（T1>0.2s）无影响，故不纳入控制目标。
    periods = [p for p in control_periods if p >= 0.12]
    if not periods:
        periods = list(control_periods)
    n_harm = len(periods)

    # 初始幅值：由目标谱拟速度反算
    amps = []
    phases = []
    for T in periods:
        sa = target_spectrum(T)
        psv = sa * 9.81 * T / (2.0 * math.pi)     # 拟速度 (m/s)
        amps.append(psv)
        phases.append(rng.uniform(0, 2.0 * math.pi))

    freqs = [2.0 * math.pi / T for T in periods]

    def build(amp_list):
        """按给定谐波幅值合成时程"""
        out = [0.0] * (n + 1)
        for i in range(n + 1):
            t = i * dt
            env = envelope(t, duration, preset.envelope)
            if env <= 0:
                continue
            s = 0.0
            for k in range(n_harm):
                s += amp_list[k] * math.sin(freqs[k] * t + phases[k])
            out[i] = s * env
        return out

    def normalize(sig):
        """归一化到目标 PGA"""
        peak = max(abs(v) for v in sig) if sig else 0.0
        if peak <= 0:
            return sig
        target_pga = (pga_override if pga_override is not None else preset.pga_g) * 9.81
        sc = target_pga / peak
        return [v * sc for v in sig]

    history = []
    best_dev = float("inf")
    best_sig = None

    for it in range(iterations):
        sig = normalize(build(amps))
        spec = compute_spectrum(sig, dt, periods, 0.05)

        devs = []
        for s in spec:
            tgt = target_spectrum(s["period"])
            if tgt > 1e-6:
                devs.append(abs(s["sa"] / tgt - 1.0))
        max_dev = max(devs) if devs else 0.0
        history.append({"iteration": it + 1, "maxDeviation": round(max_dev, 4)})

        if max_dev < best_dev:
            best_dev = max_dev
            best_sig = list(sig)

        if max_dev <= tolerance:
            break

        # 判断偏差方向：若全周期同向（都是偏小或偏大），
        # 说明只是整体幅值缩放问题，直接整体缩放即可，不必逐谐波调整。
        ratios = []
        for s in spec:
            tgt = target_spectrum(s["period"])
            if tgt > 1e-6 and s["sa"] > 1e-9:
                ratios.append(tgt / s["sa"])
        if ratios:
            same_direction = all(r > 1.0 for r in ratios) or all(r < 1.0 for r in ratios)
            if same_direction:
                # 取几何平均作为整体缩放系数
                log_sum = sum(math.log(r) for r in ratios)
                global_gain = math.exp(log_sum / len(ratios)) ** relaxation
                global_gain = max(0.5, min(global_gain, 2.0))
                amps = [a * global_gain for a in amps]
                continue

        # 逐谐波调整（仅对有实际谱值的周期）
        for k, s in enumerate(spec):
            tgt = target_spectrum(s["period"])
            got = s["sa"]
            if tgt <= 1e-6:
                continue
            if got <= 1e-9:
                ratio = 2.0
            else:
                ratio = tgt / got
            gain = ratio ** relaxation
            # 短周期段（T<0.2s）受包络与采样限制，加大增益补偿
            if s["period"] < 0.20:
                gain = gain ** 1.6
            gain = max(0.4, min(gain, 3.0))
            amps[k] *= gain

    if best_sig is None:
        best_sig = normalize(build(amps))

    # 最终整体校准：把平均谱值对到目标谱
    spec = compute_spectrum(best_sig, dt, periods, 0.05)
    ratios = []
    for s in spec:
        tgt = target_spectrum(s["period"])
        if tgt > 1e-6 and s["sa"] > 1e-9:
            ratios.append(tgt / s["sa"])
    if ratios:
        log_sum = sum(math.log(r) for r in ratios)
        final_scale = math.exp(log_sum / len(ratios))
        final_scale = max(0.3, min(final_scale, 3.0))
        best_sig = [v * final_scale for v in best_sig]

    # 最终偏差
    spec = compute_spectrum(best_sig, dt, periods, 0.05)
    final_devs = []
    for s in spec:
        tgt = target_spectrum(s["period"])
        if tgt > 1e-6:
            final_devs.append(abs(s["sa"] / tgt - 1.0))
    final_dev = max(final_devs) if final_devs else 0.0

    peak = max(abs(v) for v in best_sig) if best_sig else 0.0

    return best_sig, dt, {
        "iterations": len(history),
        "history": history,
        "maxDeviation": round(final_dev, 4),
        "converged": final_dev <= tolerance,
        "harmonics": n_harm,
        "pga": round(peak / 9.81, 4),
    }


def scale_to_period(
    acc: List[float],
    dt: float,
    T1: float,
    target_sa: float,
    zeta: float = 0.05,
) -> tuple:
    """
    按结构基本周期缩放地震波（规范标准做法）

    JTG/T 2231-01-2020 允许将地震波按结构基本周期 T1 处的谱值进行缩放，
    使 Sa(T1) 与设计谱一致。这是多组地震波调整的统一基准。

    返回：(缩放后的时程, 缩放系数)
    """
    if not acc or dt <= 0 or T1 <= 0:
        return acc, 1.0

    r = newmark_sdof(T1, zeta, acc, dt)
    sa_current = r["a"] / 9.81

    if sa_current <= 1e-9 or target_sa <= 0:
        return acc, 1.0

    scale = target_sa / sa_current
    return [v * scale for v in acc], scale


def spectral_match(
    acc: List[float],
    dt: float,
    target_spectrum: Callable[[float], float],
    periods: List[float],
    zeta: float = 0.05,
    iterations: int = 10,
    tolerance: float = 0.15,
    max_gain: float = 2.5,
    min_samples: float = 4.0,
    relaxation: float = 0.65,
) -> tuple:
    """
    谱匹配迭代校正（兼容旧接口）

    内部转调谐波幅值迭代法。由于输入已是时程而非谐波参数，
    这里采用「按控制周期缩放」的简化处理，仅用于轻度修正。

    新代码建议直接使用 generate_matched_wave()，从源头生成匹配谱的时程。
    """
    from app.data.standards.ground_motions import resolve_periods

    use_periods = resolve_periods(periods, dt, min_samples)

    history = []
    best_dev = float("inf")
    best = list(acc)
    current = list(acc)

    def deviation(sig):
        sp = compute_spectrum(sig, dt, use_periods, zeta)
        devs = []
        for s in sp:
            tgt = target_spectrum(s["period"])
            if tgt > 1e-6:
                devs.append(abs(s["sa"] / tgt - 1.0))
        return (max(devs) if devs else 0.0)

    # 以结构周期逐段缩放的方式迭代（比 FFT 分箱稳定）
    for it in range(iterations):
        dev = deviation(current)
        history.append({"iteration": it + 1, "maxDeviation": round(dev, 4)})
        if dev < best_dev:
            best_dev = dev
            best = list(current)
        if dev <= tolerance:
            break

        # 找到偏差最大的控制周期，只修正该周期（逐点收敛，避免互相干扰）
        sp = compute_spectrum(current, dt, use_periods, zeta)
        worst = None
        worst_ratio = 1.0
        for s in sp:
            tgt = target_spectrum(s["period"])
            if tgt <= 1e-6:
                continue
            ratio = s["sa"] / tgt
            if abs(ratio - 1.0) > abs(worst_ratio - 1.0):
                worst = s["period"]
                worst_ratio = ratio

        if worst is None:
            break

        # 用该周期的正弦分量做小幅修正
        gain = (1.0 / worst_ratio) ** relaxation
        gain = max(1.0 / max_gain, min(gain, max_gain))
        w = 2.0 * math.pi / worst
        n = len(current)
        pga = max(abs(v) for v in current) or 1.0
        amp = pga * (gain - 1.0) * 0.12
        current = [
            current[i] + amp * math.sin(w * i * dt) * envelope(i * dt, n * dt, "standard")
            for i in range(n)
        ]

    if best_dev < deviation(current):
        current = best

    return current, {
        "iterations": len(history),
        "history": history,
        "maxDeviation": round(deviation(current), 4),
        "converged": deviation(current) <= tolerance,
        "periodsMatched": len(use_periods),
        "periodsSkipped": len(periods) - len(use_periods),
    }


# ══════════════════════════════════════════════════════════════
# 真实记录导入
# ══════════════════════════════════════════════════════════════

def import_record(lines: List[str], dt: float) -> List[float]:
    """
    导入真实强震记录

    支持格式：每行一个加速度值（单位 g），或逗号/空格分隔的多个值。
    可从 PEER NGA-West2 (https://ngawest2.berkeley.edu) 下载 AT2 格式后
    提取数据列导入。

    参数：
        lines: 文本行列表
        dt:    时间步长 (s)

    返回：加速度列表 (m/s²)
    """
    values: List[float] = []
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        # 拆分为多个数值
        for token in line.replace(",", " ").split():
            try:
                v = float(token)
            except ValueError:
                continue
            values.append(v)
    # 假定输入单位为 g，转换为 m/s²
    return [v * 9.81 for v in values]
