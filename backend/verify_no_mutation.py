"""
副作用泄漏回归验证

用途
────
把 audit_mutation.py 的能力固化为 CI 检查项，
防止未来改动重新引入「修改入参」的缺陷。

背景
────
v3.4.0 发现 SubstructureService 内部按地质推荐时改了
self.params.foundation.type，导致后续图纸模块读到错误基础形式。

v3.5.0 审计又发现同类问题 4 处（self.params.soil 被写入），
说明这不是孤例。

本脚本把它变成每次 CI 都跑的检查，而不是靠人记得去审计。
"""

import sys
import io
import json
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BACKEND = Path(__file__).resolve().parent

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


print("=" * 84)
print("副作用泄漏回归验证")
print("=" * 84)

# ── ① 静态扫描 ──
print()
print("① 静态扫描")
print("-" * 84)

import audit_mutation as AM

static_findings = AM.static_audit()
risk = AM.classify_risk(static_findings)

print(f"  HIGH（引用+写入）: {len(risk['high'])} 处")
print(f"  MEDIUM（写入）:    {len(risk['medium'])} 处")
print(f"  LOW（只读持有）:   {len(risk['low'])} 处")

if risk["high"]:
    print()
    for it in risk["high"]:
        print(f"    {it['file']}:{it['line']} [{it['class']}] {it['target']}")

check("无 HIGH 风险副作用", len(risk["high"]) == 0,
      f"{len(risk['high'])} 处")
check("无 MEDIUM 风险写入", len(risk["medium"]) == 0,
      f"{len(risk['medium'])} 处")

# ── ② 运行时检测 ──
print()
print("② 运行时检测（实跑服务，对比快照）")
print("-" * 84)

rt_findings, tested = AM.runtime_audit()

print(f"  已测试服务: {len(tested)} 个")

errors = [f for f in rt_findings if "error" in f]
mutations = [f for f in rt_findings if "diff" in f]

if errors:
    print(f"  ⚠ 调用异常 {len(errors)} 个:")
    for e in errors[:5]:
        print(f"    · {e['service']}: {e['error'][:70]}")

if mutations:
    print(f"  ✗ 发现 {len(mutations)} 个服务修改了入参:")
    for m in mutations:
        print(f"    【{m['service']}】")
        for d in m["diff"][:5]:
            print(f"      {d}")

check("无服务修改入参", len(mutations) == 0, f"{len(mutations)} 个")
check("服务调用无异常", len(errors) == 0, f"{len(errors)} 个")
check("测试覆盖充分", len(tested) >= 15, f"{len(tested)} 个服务")

# ── ③ 关键服务显式验证 ──
print()
print("③ 关键服务显式验证（连续两次调用应一致）")
print("-" * 84)

from app.models.bridge import (
    BridgeDesignRequest, ProjectInfo, BridgeBasicParams,
    MaterialParams, LoadParams, DesignRequirements,
)
from app.models.substructure import SubstructureParams, default_soil_profile


def build_req():
    return BridgeDesignRequest(
        projectInfo=ProjectInfo(projectName="泄漏检测", location="x"),
        basicParams=BridgeBasicParams(
            totalLength=90.0, spanType="multi", spanCount=3,
            bridgeType=["CONTINUOUS"], girderType="T_BEAM",
            deckWidth=12.0, girderHeight=2.0, girderHeightMode="manual",
            laneCount=2, girdersCount=5, girderSpacing=2.4,
        ),
        materialParams=MaterialParams(mainGirderConcrete="C50",
                                      usePrestress=True),
        loadParams=LoadParams(vehicleLoadGrade="HIGHWAY_I",
                              seismicIntensity="7"),
        designRequirements=DesignRequirements(safetyGrade=1),
    )


# 场景：同一个 params 传给多个服务，第二次必须看到原值
params = SubstructureParams(soil=default_soil_profile())
params.foundation.pileDiameter = 2.0
params.foundation.pileLength = 45.0
params.foundation.pileCount = 8

before = json.dumps(params.model_dump(), sort_keys=True, default=str)

from app.services.substructure.service import SubstructureService
from app.services.drafting.substructure_drawings import (
    PierDrawing, PileDrawing, PileCapDrawing,
)

req = build_req()
SubstructureService(req, params).run()

after1 = json.dumps(params.model_dump(), sort_keys=True, default=str)
print(f"  调用 SubstructureService 后 params 是否改变: "
      f"{'否 ✓' if before == after1 else '是 ✗'}")
check("SubstructureService 不修改 params", before == after1)

# 检查基础形式未被推荐覆盖
print(f"  params.foundation.type 仍为: {params.foundation.type.value}")
check("基础形式未被内部推荐覆盖",
      params.foundation.type.value == "bored_pile",
      params.foundation.type.value)
print(f"  params.foundation.pileDiameter 仍为: {params.foundation.pileDiameter}")
check("用户指定参数未被覆盖",
      params.foundation.pileDiameter == 2.0)

# 三张图纸连续调用
PierDrawing(req, params).render()
PileDrawing(req, params).render()
PileCapDrawing(req, params).render()

after2 = json.dumps(params.model_dump(), sort_keys=True, default=str)
print(f"  调用三张图纸后 params 是否改变: "
      f"{'否 ✓' if before == after2 else '是 ✗'}")
check("图纸模块不修改 params", before == after2)

# 桩基因未被覆盖，应仍可生成
pld = PileDrawing(req, params)
check("桩基图仍适用（未被推荐改类型）", pld.is_applicable)
check("桩基图桩径正确", pld.metadata()["pileDiameter"] == 2000,
      f"{pld.metadata()['pileDiameter']}")

print()
print("=" * 84)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 84)
sys.exit(0 if all(results) else 1)
