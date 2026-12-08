import sys, json

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements
)

req = BridgeDesignRequest(
    projectInfo=ProjectInfo(projectName="广州南沙大桥", location="广东广州"),
    basicParams=BridgeBasicParams(
        totalLength=120, spanType="multi", spanCount=3,
        bridgeType=["CONTINUOUS"], girderType="BOX_SINGLE",
        girderHeightMode="auto", deckWidth=14.5, laneCount=4
    ),
    materialParams=MaterialParams(
        mainGirderConcrete="C50", pierConcrete="C35",
        rebarGrade="HRB400", usePrestress=True,
        prestressType="strand", prestressGrade="STRAND_1860", prestressSpec="Fs15.2"
    ),
    loadParams=LoadParams(
        vehicleLoadGrade="HIGHWAY_I", basicWindSpeed=28.0,
        terrainCategory="B", seismicIntensity="7",
        siteCategory="II", seismicGroup="FIRST",
        enableDynamicWind=True
    ),
    designRequirements=DesignRequirements(
        designCodes=["JTG_D60","JTG_3362","JTG_3360","JTG_2231"],
        designLife=100, safetyGrade=1,
        optimizationGoals=["cost","safety"],
        environmentCategory="I"
    )
)

print("=" * 60)
print("OK: request model built")
print("  project:", req.projectInfo.projectName)
print("  span:", req.basicParams.totalLength, "m  width:", req.basicParams.deckWidth, "m")

from app.services.ai.recommender import BridgeRecommender
recs = BridgeRecommender().recommend(req)
print("=" * 60)
print("OK: AI recommend  count:", len(recs))
for r in recs:
    print(f"  [{r.score:5.1f}] {r.bridgeType}  cost~{r.estimatedCost:.0f}  diff:{r.constructionDifficulty}  aes:{r.aesthetics}")

from app.services.analysis.static_analysis import StaticAnalysisService
static = StaticAnalysisService(req).run()
print("=" * 60)
print("OK: static analysis  maxM:", static['summary']['maxMoment'], "kN.m  maxV:", static['summary']['maxShear'], "kN")

from app.services.analysis.capacity_check import CapacityCheckService
cap = CapacityCheckService(req).run()
print("=" * 60)
print("OK: capacity check  total:", cap['summary']['totalChecks'],
      " passed:", cap['summary']['passedChecks'],
      " all_ok:", cap['passed'])
for section in ('flexure','shear','crack','deflection'):
    for item in cap[section]:
        flag = "PASS" if item["passed"] else "FAIL"
        print(f"  {flag}  {item['location']}  ratio={item['ratio']:.3f}")

from app.services.analysis.wind_analysis import WindAnalysisService
wind = WindAnalysisService(req).run()
sw = wind["staticWind"]
print("=" * 60)
print("OK: wind analysis  overall_pass:", wind['passed'])
print("  design_speed:", sw['designWindSpeed'], "m/s  drag:", sw['dragForce'], "kN")
if "flutter" in wind:
    fl = wind["flutter"]
    print("  flutter Vcr:", fl['criticalWindSpeed'], "m/s  SF:", fl['safetyFactor'])

from app.services.analysis.seismic_analysis import SeismicAnalysisService
seis = SeismicAnalysisService(req).run()
rs = seis["responseSpectrum"]
modes = seis["dynamicCharacteristics"]["modes"]
print("=" * 60)
print("OK: seismic analysis  pass:", seis['passed'])
print("  max_force:", rs['maxForce'], "kN  max_moment:", rs['maxMoment'], "kN.m")
print("  mode1 T:", modes[0]['period'], "s  f:", modes[0]['frequency'], "Hz")

print("=" * 60)
print("ALL MODULES VERIFIED")
