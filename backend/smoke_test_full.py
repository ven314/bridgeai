"""完整冒烟测试：验证所有后端模块"""
from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements
)

req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="测试桥梁", location="广州"),
    basicParams=BridgeBasicParams(
        totalLength=80, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="BOX_SINGLE",
        girderHeightMode="auto", deckWidth=13.0, laneCount=4
    ),
    materialParams=MaterialParams(
        mainGirderConcrete="C50", pierConcrete="C35",
        rebarGrade="HRB400", usePrestress=True, prestressType="strand",
        prestressGrade="STRAND_1860", prestressSpec="Fs15.2"
    ),
    loadParams=LoadParams(
        vehicleLoadGrade="HIGHWAY_I", basicWindSpeed=27.5,
        terrainCategory="B", seismicIntensity="7", siteCategory="II",
        seismicGroup="FIRST", enableDynamicWind=True, enableTimeHistory=True
    ),
    designRequirements=DesignRequirements(
        designCodes=["JTG_D60", "JTG_3362", "JTG_3360", "JTG_2231"],
        designLife=100, safetyGrade=1,
        optimizationGoals=["cost", "safety"], environmentCategory="I"
    )
)

print("--- AI Recommend ---")
from app.services.ai.recommender import BridgeRecommender
recs = BridgeRecommender().recommend(req)
print(f"  count={len(recs)}  top={recs[0].bridgeType}  score={recs[0].score}")

print("--- Static Analysis ---")
from app.services.analysis.static_analysis import StaticAnalysisService
s = StaticAnalysisService(req).run()
print(f"  maxM={s['summary']['maxMoment']}  maxV={s['summary']['maxShear']}")

print("--- Capacity Check ---")
from app.services.analysis.capacity_check import CapacityCheckService
c = CapacityCheckService(req).run()
print(f"  passed={c['passed']}  checks={c['summary']['passedChecks']}/{c['summary']['totalChecks']}")
for k in ('flexure', 'shear', 'crack', 'deflection'):
    for item in c[k]:
        print(f"    {k:10} {item['location']:12} ratio={item['ratio']:.3f} {'OK' if item['passed'] else 'FAIL'}")

print("--- Wind Analysis ---")
from app.services.analysis.wind_analysis import WindAnalysisService
w = WindAnalysisService(req).run()
sw = w['staticWind']
print(f"  static passed={sw['passed']}  drag={sw['dragForce']}kN  speed={sw['designWindSpeed']}m/s")
if 'flutter' in w:
    print(f"  flutter Vcr={w['flutter']['criticalWindSpeed']}  SF={w['flutter']['safetyFactor']}")
if 'vortex' in w:
    print(f"  vortex passed={w['vortex']['passed']}")
if 'buffeting' in w:
    print(f"  buffeting passed={w['buffeting']['passed']}")

print("--- Seismic Analysis ---")
from app.services.analysis.seismic_analysis import SeismicAnalysisService
se = SeismicAnalysisService(req).run()
rs = se['responseSpectrum']
th = se.get('timeHistory')
dc = se['dynamicCharacteristics']
print(f"  RS passed={rs['passed']}  force={rs['maxForce']:.0f}kN  disp={rs['maxDisplacement']:.2f}mm")
if th:
    print(f"  TH passed={th['passed']}  force={th['maxForce']:.0f}kN")
print(f"  modes={len(dc['modes'])}  T1={dc['modes'][0]['period']:.3f}s")

print("--- Optimizer ---")
from app.services.optimization.optimizer import BridgeOptimizer
opt = BridgeOptimizer(req).optimize(goals=["cost", "safety"])
print(f"  constraints_ok={opt.constraints_ok}  iterations={opt.iterations}")
print(f"  cost={opt.objectives['costWan']:.1f}万  safety={opt.objectives['safetyReserve']:.3f}")
print(f"  h={opt.variables.girderHeight:.3f}m  rho={opt.variables.rebarRatio*100:.2f}%")
for note in opt.improvements:
    print(f"    - {note}")

print("\n========== ALL MODULES OK ==========")
