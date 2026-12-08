"""
验证状态 API

为什么要在应用里暴露验证信息
────────────────────────────
工程软件的可信度不能靠"宣传"，而要靠可查证。
用户（尤其是评审专家）会问：
    · 你的计算和什么对照过？
    · 精度多少？
    · 哪些工况不能算？

本 API 把验证体系直接呈现给用户：
    · 验证脚本清单与检查项数
    · 各模块的验证方法与精度
    · 已知局限（诚实列出）

这些数据来自代码中的静态声明 + 可选的运行时自检。
"""

from fastapi import APIRouter, HTTPException, Query
from typing import Dict, Any, List

router = APIRouter()


# ══════════════════════════════════════════════════════════════
# 验证清单（与 run_ci.py 的 SCRIPTS 保持同步）
# ══════════════════════════════════════════════════════════════

MODULE_INFO: List[Dict[str, Any]] = [
    {
        "module": "core",
        "name": "核心力学",
        "checks": 141,
        "scripts": [
            {"file": "verify_benchmarks.py", "checks": 24,
             "desc": "8 个基准算例（手算对照）",
             "method": "与手算逐步对照，含完整计算过程",
             "accuracy": "平均偏差 0.055%"},
            {"file": "verify_combination.py", "checks": 0,
             "desc": "荷载组合",
             "method": "按 JTG D60-2015 组合系数核对",
             "accuracy": "—"},
            {"file": "verify_deflection_consistency.py", "checks": 0,
             "desc": "挠度一致性（跨模块）",
             "method": "承载力模块与静力模块的挠度互相印证",
             "accuracy": "全部一致"},
            {"file": "verify_transverse.py", "checks": 17,
             "desc": "横向分布系数",
             "method": "偏心压力法，系数和必须严格 = 1.000",
             "accuracy": "守恒误差 < 0.001"},
            {"file": "verify_transverse_manual.py", "checks": 13,
             "desc": "横向分布手算对照",
             "method": "与手算刚性横梁法对照",
             "accuracy": "逐项吻合"},
            {"file": "verify_arch_bridge.py", "checks": 33,
             "desc": "拱桥分析",
             "method": "三铰拱静力平衡（铰点弯矩=0、M=M梁-Hy）+ 半跨活载",
             "accuracy": "33/33 通过，核心公式偏差 0.0000"},
            {"file": "verify_fem_element.py", "checks": 16,
             "desc": "三维梁单元",
             "method": "对称性、刚体位移、与二维单元、坐标变换正交性",
             "accuracy": "16/16 通过，零偏差"},
            {"file": "verify_frame_solver.py", "checks": 13,
             "desc": "杆系求解器",
             "method": "简支梁 5qL⁴/384EI、悬臂 PL³/3EI、门式刚架、两铰拱",
             "accuracy": "13/13 通过，挠度偏差 0.000%"},
            {"file": "verify_rigid_frame.py", "checks": 10,
             "desc": "刚构桥框架分析",
             "method": "墩梁固结框架 + 温度效应，与梁模型对比",
             "accuracy": "10/10 通过"},
            {"file": "verify_pipeline.py", "checks": 15,
             "desc": "全链路管线",
             "method": "拱桥偏压承载力、可靠度、活载增量口径、三桥型全流程",
             "accuracy": "15/15 通过"},
        ],
    },
    {
        "module": "reliability",
        "name": "可靠度",
        "checks": 28,
        "scripts": [
            {"file": "verify_reliability.py", "checks": 12,
             "desc": "可靠度指标",
             "method": "FORM 与蒙特卡洛 100 万次抽样对照",
             "accuracy": "β 偏差 1.80%"},
            {"file": "verify_form_solver.py", "checks": 7,
             "desc": "FORM 求解器",
             "method": "与 β↔Pf 解析关系对照",
             "accuracy": "收敛稳定"},
            {"file": "verify_rel_optimize.py", "checks": 9,
             "desc": "可靠度优化",
             "method": "验证优化过程单调性与收敛",
             "accuracy": "—"},
        ],
    },
    {
        "module": "construction",
        "name": "施工阶段",
        "checks": 66,
        "scripts": [
            {"file": "verify_creep.py", "checks": 20,
             "desc": "徐变收缩",
             "method": "与 CEB-FIP MC90 算例对照",
             "accuracy": "偏差 0.6%"},
            {"file": "verify_prestress.py", "checks": 20,
             "desc": "预应力损失",
             "method": "六项损失逐项与规范公式对照",
             "accuracy": "全项吻合"},
            {"file": "verify_staged.py", "checks": 17,
             "desc": "分阶段施工",
             "method": "与简支梁/悬臂梁闭式解对照",
             "accuracy": "17/17 通过"},
            {"file": "verify_construction_stage.py", "checks": 9,
             "desc": "施工阶段方法判定与内力",
             "method": "验证方法判定逻辑与内力合理性",
             "accuracy": "—"},
        ],
    },
    {
        "module": "cost",
        "name": "经济性",
        "checks": 48,
        "scripts": [
            {"file": "verify_lifecycle.py", "checks": 10,
             "desc": "全寿命成本",
             "method": "现值法与年金公式手工核对",
             "accuracy": "—"},
            {"file": "verify_economic_beta.py", "checks": 16,
             "desc": "经济最优可靠度",
             "method": "验证成本-可靠度曲线的最优解",
             "accuracy": "—"},
            {"file": "verify_pareto.py", "checks": 7,
             "desc": "帕累托前沿",
             "method": "验证前沿的非支配性与单调性",
             "accuracy": "—"},
            {"file": "verify_scheme_compare.py", "checks": 15,
             "desc": "方案对比",
             "method": "与单方案独立计算结果对照",
             "accuracy": "—"},
        ],
    },
    {
        "module": "drawing",
        "name": "施工图",
        "checks": 187,
        "scripts": [
            {"file": "verify_drafting.py", "checks": 12,
             "desc": "纵剖面图",
             "method": "验证图元完整性与标注正确性",
             "accuracy": "—"},
            {"file": "verify_cross_section.py", "checks": 9,
             "desc": "横剖面图",
             "method": "验证尺寸链闭合与梁片数",
             "accuracy": "—"},
            {"file": "verify_rebar_drawing.py", "checks": 10,
             "desc": "配筋图与钢筋表",
             "method": "配筋率与钢筋重量的合理性区间检查",
             "accuracy": "—"},
            {"file": "verify_details.py", "checks": 22,
             "desc": "构造详图",
             "method": "验证三张详图完整性与尺寸合理性",
             "accuracy": "—"},
            {"file": "verify_svg_pdf.py", "checks": 32,
             "desc": "SVG→PDF 转换",
             "method": "图元数与坐标范围检查",
             "accuracy": "转换耗时 0~33ms"},
            {"file": "verify_drawing_set.py", "checks": 9,
             "desc": "图纸集 PDF",
             "method": "页数与页面尺寸检查",
             "accuracy": "—"},
            {"file": "verify_dxf.py", "checks": 20,
             "desc": "DXF 导出",
             "method": "用 ezdxf 解析验证 DXF 格式合法性",
             "accuracy": "522 图元，0 越界"},
            {"file": "verify_params.py", "checks": 16,
             "desc": "图纸参数化",
             "method": "验证参数覆盖与来源标记",
             "accuracy": "—"},
            {"file": "verify_substructure_drawings.py", "checks": 27,
             "desc": "下部结构施工图",
             "method": "三张图完整性 + 与计算参数一致性",
             "accuracy": "27/27 通过"},
            {"file": "verify_arch_drawing.py", "checks": 15,
             "desc": "拱桥图纸",
             "method": "曲线顶点数、几何要素、图幅边界、元数据一致性",
             "accuracy": "15/15，162 顶点 vs 梁桥 4 顶点"},
            {"file": "verify_rigid_frame_drawing.py", "checks": 15,
             "desc": "刚构桥图纸",
             "method": "墩梁固结特征、无支座符号、与连续梁图对比",
             "accuracy": "15/15 通过"},
        ],
    },
    {
        "module": "substructure",
        "name": "下部结构",
        "checks": 100,
        "scripts": [
            {"file": "verify_substructure.py", "checks": 41,
             "desc": "桥墩/桩基/承台/沉井",
             "method": "各项与手算对照：欧拉临界力、群桩效率、承载力系数",
             "accuracy": "41/41 通过"},
            {"file": "verify_pile_lateral.py", "checks": 17,
             "desc": "桩基水平承载（m 法）",
             "method": "Winkler 梁有限元，与半无限长桩理论解对照",
             "accuracy": "桩顶位移偏差 1.3%"},
            {"file": "verify_seismic_ductility.py", "checks": 12,
             "desc": "墩身抗震延性",
             "method": "Mander 约束混凝土模型 + 位移延性比",
             "accuracy": "12/12 通过"},
            {"file": "verify_bridge_type_thrust.py", "checks": 30,
             "desc": "桥型特有水平推力",
             "method": "拱桥 H=qL²/8f、力法温度推力、索塔索力分解",
             "accuracy": "30/30 通过，与手算零偏差"},
        ],
    },
    {
        "module": "quality",
        "name": "质量保证",
        "checks": 11,
        "scripts": [
            {"file": "verify_no_mutation.py", "checks": 11,
             "desc": "副作用泄漏回归",
             "method": "静态 AST 扫描 + 运行时快照对比（19 个服务）",
             "accuracy": "0 处高风险"},
        ],
    },
    {
        "module": "report",
        "name": "计算书",
        "checks": 24,
        "scripts": [
            {"file": "verify_calc_substructure.py", "checks": 24,
             "desc": "下部结构章节",
             "method": "章节完整性、编号连续性、数据一致性、缺失容错",
             "accuracy": "24/24 通过"},
        ],
    },
    {
        "module": "e2e",
        "name": "端到端",
        "checks": 27,
        "scripts": [
            {"file": "verify_real_project.py", "checks": 27,
             "desc": "真实项目全链路",
             "method": "3×30m 先简支后连续 T 梁桥完整跑通",
             "accuracy": "27/27 通过"},
            {"file": "scan_boundary.py", "checks": 0,
             "desc": "边界工况扫描",
             "method": "27 个极端/反常工况，检出崩溃与荒谬值",
             "accuracy": "0 硬化缺陷"},
        ],
    },
]


KNOWN_LIMITATIONS: List[Dict[str, str]] = [
    {
        "title": "施工阶段的简支状态误差",
        "severity": "medium",
        "detail": (
            "先简支后连续的阶段 1 按连续梁受力计算，"
            "跨中弯矩低估 36%、挠度低估 47%。"
            "原因是有限元相邻单元共享节点转角。"
            "已在结果中提供 simpleSupportCheck 理论对照，"
            "简支状态验算应参考承载力模块的独立结果。"
        ),
    },
    {
        "title": "基本周期的多方法离散",
        "severity": "low",
        "detail": (
            "30m 简支梁的 T1 在不同方法下为 0.137~0.360s，"
            "差异达 2.6 倍。这是经验公式本身的离散性，"
            "软件值（0.196~0.235s）落在区间内。"
        ),
    },
    {
        "title": "索支承结构的预应力模型",
        "severity": "info",
        "detail": (
            "斜拉桥/悬索桥采用体外索，不存在管道摩擦损失。"
            "本系统的预应力筋损失模型对这类结构返回「不适用」，"
            "而非给出无意义的数值。"
        ),
    },
    {
        "title": "分析精度定位",
        "severity": "high",
        "detail": (
            "本系统定位为概念设计、方案比选、初步设计工具，"
            "采用简化梁格模型与经验公式，"
            "不能替代施工图阶段的详细有限元分析。"
            "施工图设计应采用 Midas Civil、桥梁博士等专业软件复核。"
        ),
    },
]


# ══════════════════════════════════════════════════════════════
# 端点
# ══════════════════════════════════════════════════════════════

@router.get("/status")
async def verification_status():
    """
    验证体系总览

    返回各模块的验证方法与精度、已知局限。
    这是本系统「可信度」的公开声明。
    """
    total_checks = sum(m["checks"] for m in MODULE_INFO)
    total_scripts = sum(len(m["scripts"]) for m in MODULE_INFO)

    return {
        "summary": {
            "modules": len(MODULE_INFO),
            "scripts": total_scripts,
            "checks": total_checks,
            "runCommand": "python run_ci.py --jobs 4",
            "quickCommand": "python run_ci.py --quick",
        },
        "modules": MODULE_INFO,
        "limitations": KNOWN_LIMITATIONS,
        "philosophy": (
            "每项验证都必须有外部基准——闭式解、规范公式、"
            "商业软件结果或手算。不能用「程序自己算出来是这么多」"
            "来验证程序。"
        ),
        "note": (
            "验证脚本位于 backend/ 目录，"
            "运行 python run_ci.py 可完整回归（约 55 秒）。"
            "详见 backend/VERIFICATION.md。"
        ),
    }


@router.get("/limitations")
async def get_limitations():
    """已知局限清单"""
    return {
        "limitations": KNOWN_LIMITATIONS,
        "count": len(KNOWN_LIMITATIONS),
    }


@router.get("/modules")
async def get_modules():
    """各模块验证详情"""
    return {
        "modules": MODULE_INFO,
        "count": len(MODULE_INFO),
    }
