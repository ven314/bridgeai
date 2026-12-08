"""参数敏感性验证：确认计算结果真正随输入变化，而非硬编码"""
import sys
import io

# Windows 控制台默认 GBK，强制 UTF-8 以便输出中文与上标符号
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements
)
from app.services.analysis.static_analysis import StaticAnalysisService
from app.services.analysis.capacity_check import CapacityCheckService


def make(span=30, width=12, height=None, lanes=2, grade="HIGHWAY_I", concrete="C50", n_spans=1):
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="t", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=span, spanType="single" if n_spans == 1 else "multi",
            spanCount=None if n_spans == 1 else n_spans,
            bridgeType=["SIMPLY_SUPPORTED"] if n_spans == 1 else ["CONTINUOUS"],
            girderType="BOX_SINGLE", deckWidth=width, laneCount=lanes,
            girderHeight=height,
        ),
        materialParams=MaterialParams(mainGirderConcrete=concrete, pierConcrete="C35",
                                      rebarGrade="HRB400", usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade=grade, basicWindSpeed=27.5,
                              seismicIntensity="7", siteCategory="II", seismicGroup="FIRST"),
        designRequirements=DesignRequirements(designCodes=["JTG_D60","JTG_3362"],
                                              designLife=100, safetyGrade=1,
                                              environmentCategory="I"),
    )


def probe(label, **kw):
    req = make(**kw)
    s = StaticAnalysisService(req).run()
    c = CapacityCheckService(req).run()
    print(f"{label:<38} 恒载q={s['summary']['deadLoadIntensity']:>7.1f} "
          f"M={s['summary']['maxMoment']:>9.0f} V={s['summary']['maxShear']:>8.0f} "
          f"配筋={c['summary']['rebarArea']:>7.0f}mm² "
          f"抗弯={c['flexure'][0]['ratio']:>5.2f} 抗剪={c['shear'][0]['ratio']:>5.2f} "
          f"裂缝={c['crack'][0]['demand']:>5.3f} 挠度={c['deflection'][0]['ratio']:>5.2f}")


print("=" * 120)
print("[1] 跨径变化 -- 弯矩应随 L^2 增长")
print("=" * 120)
for L in (20, 30, 40, 50):
    probe(f"跨径 {L}m", span=L)

print()
print("=" * 120)
print("[2]桥宽变化 -- 恒载增大、配筋增加")
print("=" * 120)
for W in (8, 12, 16, 20):
    probe(f"桥宽 {W}m", width=W)

print()
print("=" * 120)
print("[3]车道数变化 -- 活载折减，内力应增大但非线性")
print("=" * 120)
for n in (1, 2, 3, 4, 6):
    probe(f"{n} 车道", lanes=n)

print()
print("=" * 120)
print("[4]荷载等级 -- 公路Ⅰ级 vs Ⅱ级")
print("=" * 120)
for g in ("HIGHWAY_I", "HIGHWAY_II"):
    probe(f"荷载 {g}", grade=g)

print()
print("=" * 120)
print("[5]混凝土等级 -- 承载力应提高")
print("=" * 120)
for c in ("C35", "C50", "C60"):
    probe(f"混凝土 {c}", concrete=c)

print()
print("=" * 120)
print("[6]梁高变化 -- 截面刚度与承载力")
print("=" * 120)
for h in (1.5, 2.0, 2.5, 3.0):
    probe(f"梁高 {h}m", height=h)

print()
print("=" * 120)
print("[7]单跨 vs 多跨连续")
print("=" * 120)
probe("单跨 30m", span=30, n_spans=1)
probe("双跨连续 30m", span=30, n_spans=2)
probe("三跨连续 30m", span=30, n_spans=3)

