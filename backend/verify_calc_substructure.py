"""验证计算书下部结构章节。"""
import sys
import io
import re
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.services.calculation_book import CalculationBookService
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService
from app.services.analysis.wind_analysis import WindAnalysisService
from app.services.analysis.seismic_analysis import SeismicAnalysisService
from app.services.analysis.construction_stage import ConstructionStageService
from app.services.substructure.service import SubstructureService

OUT = Path(__file__).resolve().parent / "calc-output"
OUT.mkdir(exist_ok=True)

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="计算书验收", location="河北"),
    basicParams=BridgeBasicParams(
        totalLength=90.0, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="T_BEAM",
        deckWidth=12.0, girderHeight=2.0, girderHeightMode="manual",
        laneCount=2, girdersCount=5, girderSpacing=2.4,
    ),
    materialParams=MaterialParams(mainGirderConcrete="C50", usePrestress=True),
    loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I", seismicIntensity="7"),
    designRequirements=DesignRequirements(safetyGrade=1, designLife=100),
)

print("=" * 84)
print("计算书下部结构章节验证")
print("=" * 84)

# 构造完整结果
print()
print("① 构造结果集")
print("-" * 84)

r = {}
for key, svc in (
    ("staticAnalysis", StaticAnalysisService),
    ("capacityCheck", CapacityCheckService),
    ("windAnalysis", WindAnalysisService),
    ("seismicAnalysis", SeismicAnalysisService),
):
    try:
        r[key] = svc(req).run()
        print(f"  {key}: OK")
    except Exception as e:
        print(f"  {key}: FAIL {e}")

try:
    r["constructionStages"] = ConstructionStageService(req).analyze(segments=6)
    print("  constructionStages: OK")
except Exception as e:
    print(f"  constructionStages: FAIL {e}")

try:
    r["substructure"] = SubstructureService(req).run()
    print("  substructure: OK")
except Exception as e:
    print(f"  substructure: FAIL {e}")

# 可靠度（章节十一依赖）
try:
    from app.services.reliability.bridge_reliability import (
        BridgeReliabilityService,
    )
    r["reliability"] = BridgeReliabilityService(req).analyze()
    print("  reliability: OK")
except Exception as e:
    print(f"  reliability: FAIL {e}")

# 全寿命（章节十二依赖）
try:
    from app.services.lifecycle import (
        LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
    )
    from app.data.standards.costs import (
        BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
    )
    spans = [30.0, 30.0, 30.0]
    area = 90.0 * 12.0
    unit = BRIDGE_TYPE_UNIT_COST.get("CONTINUOUS", 0.68)
    initial = area * unit * span_cost_factor(main_span(spans))
    beta = r["reliability"]["summary"]["minBeta"]
    lcc = LifeCycleCostService(
        initial_cost_wan=initial,
        design_life=100,
        discount_rate=SOCIAL_DISCOUNT_RATE,
        deck_area_m2=area,
        annual_failure_prob=reliability_to_annual_pf(beta, 100),
    ).compute()
    r["lifecycle"] = lcc
    print("  lifecycle: OK")
except Exception as e:
    print(f"  lifecycle: FAIL {e}")

check("结果集含 substructure", "substructure" in r)

# 生成计算书
print()
print("② 生成计算书")
print("-" * 84)

book = CalculationBookService(req, r)
html = book.generate()

print(f"  HTML 长度: {len(html):,} 字符")
OUT.joinpath("book-substructure.html").write_text(html, encoding="utf-8")
print(f"  已保存: calc-output/book-substructure.html")

check("计算书生成", len(html) > 20000)

# 章节完整性
print()
print("③ 章节完整性")
print("-" * 84)

chapters = re.findall(r"<h2>(.*?)</h2>", html)
print(f"  共 {len(chapters)} 章:")
for i, ch in enumerate(chapters, 1):
    print(f"    {i:>2}. {ch}")

check("章节数为 13", len(chapters) == 13, f"{len(chapters)}")
check("含下部结构章节", any("下部结构" in c for c in chapters))

# 编号连续
nums = ["一", "二", "三", "四", "五", "六", "七", "八", "九",
        "十", "十一", "十二", "十三"]
found_nums = [c.split("、")[0] for c in chapters if "、" in c]
print(f"  章节编号: {found_nums}")
check("章节编号连续", found_nums == nums, f"{found_nums}")

# 下部结构内容
print()
print("④ 下部结构章节内容")
print("-" * 84)

sub_start = html.find("<h2>十、下部结构设计</h2>")
rel_start = html.find("<h2>十一、结构可靠度分析</h2>")

check("找到下部结构章节", sub_start > 0)
check("章节边界正确", rel_start > sub_start)

if sub_start > 0 and rel_start > sub_start:
    section = html[sub_start:rel_start]
    print(f"  章节长度: {len(section):,} 字符")

    # 小节
    subs = re.findall(r"<h3>(10\.\d[^<]*)</h3>", section)
    print(f"  小节 {len(subs)} 个:")
    for s in subs:
        print(f"    {s}")

    check("含 10.1 基础形式", "10.1" in section)
    check("含 10.2 荷载传递", "10.2" in section)
    check("含 10.3 桥墩验算", "10.3" in section)
    check("含 10.4 基础验算", "10.4" in section)

    # 关键数据
    sub = r["substructure"]
    pier_max = sub["pier"]["summary"]["maxRatio"]
    print(f"  桥墩最大利用率: {pier_max:.3f}")
    check("含桥墩利用率数据",
          f"{pier_max*100:.1f}%" in section, f"{pier_max*100:.1f}%")

    # 基础形式
    rec = sub["summary"]["recommendedFoundation"]
    print(f"  推荐基础: {rec['typeName']}")
    check("含基础形式推荐", rec["typeName"] in section)

    # 造价
    cost_wan = sub["cost"]["totalWan"]
    print(f"  下部结构造价: {cost_wan:.1f} 万元")
    check("含造价信息", "造价" in section)

    # 表格
    tables = section.count("<table>")
    print(f"  表格数: {tables}")
    check("含多个表格", tables >= 3, f"{tables} 个")

    # 验算结论标记
    passes = section.count("✓ 满足")
    fails = section.count("✗ 不满足")
    print(f"  验算结论: {passes} 项满足, {fails} 项不满足")
    check("含验算结论标记", passes + fails >= 5)

    # 荷载来源
    check("含荷载来源说明", "荷载来源" in section)

# 水平承载与延性
print()
print("⑤ 水平承载与抗震延性")
print("-" * 84)

sub = r["substructure"]
if sub.get("pileLateral"):
    lat = sub["pileLateral"]["summary"]
    print(f"  桩顶位移: {lat['topDisplacement']:.2f} mm")
    print(f"  m 值: {lat['equivalentM']:,.0f} kN/m⁴")
    check("章节含 m 法内容",
          "m 法" in html or "水平承载" in html)
    check("含桩顶位移数据",
          f"{lat['topDisplacement']:.2f}" in html)

if sub.get("ductility"):
    duct = sub["ductility"]["summary"]
    print(f"  轴压比: {duct['axialRatio']:.3f}")
    print(f"  延性要求: {duct['ductilityRequired']}")
    mu = next((c for c in sub["ductility"]["checks"]
               if c["name"] == "位移延性比"), None)
    if mu:
        print(f"  位移延性比: {mu['demand']}")
        check("章节含延性内容", "延性" in html)
        if not mu["passed"]:
            check("延性不足有警示", "不满足要求" in html or "建议" in html)

# 无下部结构时的容错
print()
print("⑥ 无下部结构结果的容错")
print("-" * 84)

r2 = {k: v for k, v in r.items() if k != "substructure"}
book2 = CalculationBookService(req, r2)
html2 = book2.generate()

print(f"  HTML 长度: {len(html2):,} 字符")
check("无 substructure 仍能生成", len(html2) > 15000)

chapters2 = re.findall(r"<h2>(.*?)</h2>", html2)
print(f"  章节数: {len(chapters2)}")
check("无 substructure 时跳过该章",
      not any("下部结构" in c for c in chapters2))
check("其余章节保留", len(chapters2) == 12, f"{len(chapters2)}")

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
