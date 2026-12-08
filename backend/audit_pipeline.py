"""全链路管线审计：非梁桥走完整流程是否正确。"""
import sys, io, traceback
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)


def build(bt, L, g, h, sc=None, w=12.0):
    bp = dict(
        totalLength=L, spanType="multi" if sc else "single",
        bridgeType=[bt], girderType=g, deckWidth=w,
        girderHeight=h, girderHeightMode="manual", laneCount=2,
    )
    if sc:
        bp["spanCount"] = sc
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="管线审计", location="x"),
        basicParams=BridgeBasicParams(**bp),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I",
                              seismicIntensity="7"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


CASES = [
    ("简支梁", "SIMPLY_SUPPORTED", 30, "T_BEAM", 2.0, None),
    ("刚构", "RIGID_FRAME", 120, "BOX_SINGLE", 2.5, 3),
    ("拱桥", "ARCH", 100, "BOX_SINGLE", 1.5, None),
]

print("=" * 88)
print("全链路管线审计")
print("=" * 88)

for name, bt, L, g, h, sc in CASES:
    print()
    print(f"【{name}】L={L}m")
    print("-" * 88)

    req = build(bt, L, g, h, sc)

    # ① 静力
    try:
        from app.services.analysis.static_analysis import StaticAnalysisService
        st = StaticAnalysisService(req).run()
        sm = st["summary"]
        print(f"  ① 静力    M={sm.get('designMoment', 0):>10,.0f}  "
              f"V={sm.get('designShear', 0):>8,.0f}  "
              f"N={sm.get('designAxial', 0):>8,.0f}")
    except Exception as e:
        print(f"  ① 静力    失败: {e}")
        continue

    # ② 承载力
    try:
        from app.services.analysis.capacity_check import CapacityCheckService
        cap = CapacityCheckService(req)
        cr = cap.run()
        csm = cr["summary"]
        print(f"  ② 承载力  As={cap.As:>8,.0f} mm²  "
              f"ρ={csm.get('rebarRatio', 0):.3f}%  "
              f"利用率={csm.get('maxRatio', 0):.3f}  "
              f"通过={cr.get('passed')}")
        # 检查是否用了轴力
        has_axial = any("ax" in k.lower() for k in csm)
        print(f"     使用轴力? {'是' if has_axial else '否 ← 拱桥应为偏心受压'}")
    except Exception as e:
        print(f"  ② 承载力  失败: {type(e).__name__}: {e}")

    # ③ 可靠度
    try:
        from app.services.reliability.bridge_reliability import (
            BridgeReliabilityService,
        )
        rel = BridgeReliabilityService(req).analyze()
        rs = rel["summary"]
        print(f"  ③ 可靠度  βmin={rs.get('minBeta', 0):>6.2f}  "
              f"通过={rs.get('allPassed')}")
    except Exception as e:
        print(f"  ③ 可靠度  失败: {type(e).__name__}: {e}")

    # ④ 全寿命
    try:
        from app.services.lifecycle import (
            LifeCycleCostService, reliability_to_annual_pf, SOCIAL_DISCOUNT_RATE,
        )
        from app.data.standards.costs import (
            BRIDGE_TYPE_UNIT_COST, span_cost_factor, main_span,
        )
        spans = [L] if not sc else [L/sc]*sc
        area = L * 12.0
        unit = BRIDGE_TYPE_UNIT_COST.get(bt, 0.68)
        initial = area * unit * span_cost_factor(main_span(spans))
        beta = rel["summary"]["minBeta"]
        lcc = LifeCycleCostService(
            initial_cost_wan=initial, design_life=100,
            discount_rate=SOCIAL_DISCOUNT_RATE, deck_area_m2=area,
            annual_failure_prob=reliability_to_annual_pf(beta, 100),
        ).compute()
        print(f"  ④ 全寿命  初造价={initial:>8,.0f}万  "
              f"总现值={lcc['summary']['totalPV']:>8,.0f}万")
    except Exception as e:
        print(f"  ④ 全寿命  失败: {type(e).__name__}: {e}")

    # ⑤ 施工阶段
    try:
        from app.services.analysis.construction_stage import (
            ConstructionStageService,
        )
        cs = ConstructionStageService(req).analyze(segments=4)
        print(f"  ⑤ 施工    {cs['methodName']}，{cs['summary']['stageCount']} 阶段")
    except Exception as e:
        print(f"  ⑤ 施工    失败: {type(e).__name__}: {e}")

    # ⑥ 施工图
    try:
        from app.services.drafting.elevation import ElevationDrawing
        from app.services.drafting.cross_section import CrossSectionDrawing
        from app.services.drafting.rebar_drawing import RebarDrawing

        el = ElevationDrawing(req)
        cs_d = CrossSectionDrawing(req)
        rb = RebarDrawing(req)
        s1 = el.render()
        s2 = cs_d.render()
        s3 = rb.render()
        print(f"  ⑥ 图纸    B-01={len(s1):,}  B-02={len(s2):,}  B-03={len(s3):,}")
    except Exception as e:
        print(f"  ⑥ 图纸    失败: {type(e).__name__}: {e}")

    # ⑦ 计算书
    try:
        from app.services.calculation_book import CalculationBookService
        import re
        book = CalculationBookService(req, {
            "staticAnalysis": st,
            "capacityCheck": cr if 'cr' in dir() else {},
        })
        html = book.generate()
        chaps = re.findall(r"<h2>(.*?)</h2>", html)
        print(f"  ⑦ 计算书  {len(chaps)} 章，{len(html):,} 字符")
    except Exception as e:
        print(f"  ⑦ 计算书  失败: {type(e).__name__}: {e}")

print()
print("=" * 88)
print("关键发现")
print("=" * 88)
print("""
拱桥的承载力验算如果只读 moment（不用 axial），
说明它按「纯弯」配筋，而拱圈实际是「偏心受压」构件。

后果：
  · 配筋位置错误（拱圈应沿周边配筋，不是只配受拉侧）
  · 配筋量错误（轴压会提高抗弯能力，也可能导致脆性）
  · 安全系数失真
""")
