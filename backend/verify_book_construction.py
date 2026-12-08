"""验证计算书中的施工阶段章节。"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8118
BASE = f"http://127.0.0.1:{PORT}"

results = []


def check(label, cond, detail=""):
    results.append(bool(cond))
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}  {detail}")


def post_text(path, body, timeout=300):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8")


BODY = {
    "projectInfo": {"projectName": "施工阶段计算书验收", "location": "广州市"},
    "basicParams": {
        "totalLength": 40, "spanType": "single",
        "bridgeType": ["CONTINUOUS"], "girderType": "BOX_SINGLE",
        "deckWidth": 12, "laneCount": 2, "girderHeight": 2.4,
        "girderHeightMode": "manual",
    },
    "materialParams": {"usePrestress": True},
    "loadParams": {"basicWindSpeed": 27.5},
    "designRequirements": {"safetyGrade": 1, "designLife": 100},
}

print("=" * 92)
print("计算书：施工阶段章节")
print("=" * 92)
book = post_text("/api/report/calculation-book", BODY)
print(f"  长度 {len(book):,} 字符")

sections = [
    "一、设计依据与基本资料", "二、结构尺寸与材料参数", "三、荷载及其组合",
    "四、荷载横向分布计算", "五、承载能力极限状态验算", "六、正常使用极限状态验算",
    "七、抗风设计验算", "八、抗震设计验算", "九、施工阶段受力分析",
    "十、结构可靠度分析", "十一、全寿命周期成本分析", "十二、计算结论与校核清单",
]
for sec in sections:
    check(f"含章节「{sec[:10]}…」", sec in book)

print()
print("  施工阶段子章节:")
for sub in ["9.1 施工阶段内力", "9.2 徐变收缩时变效应", "9.3 预应力张拉与损失"]:
    check(f"含「{sub}」", sub in book)

print()
print("  徐变收缩内容:")
for kw in ["φ_RH", "β(f_cm)", "名义厚度", "徐变系数终值", "收缩应变终值",
           "长期挠度", "预拱度"]:
    check(f"含「{kw}」", kw in book)

print()
print("  预应力内容:")
for kw in ["σ_l1", "σ_l2", "σ_l4", "σ_l5", "σ_l6", "锚具变形",
           "管道摩擦", "应力松弛", "张拉控制应力", "有效预应力", "等效荷载"]:
    check(f"含「{kw}」", kw in book)

print()
print("=" * 92)
print("数据一致性")
print("=" * 92)
cs = post_text("/api/report/generate", BODY)
print(f"  报告长度 {len(cs):,} 字符")

# 提取施工阶段 API 数据做对照
req = urllib.request.Request(
    BASE + "/api/analysis/construction-stages?segments=6",
    data=json.dumps(BODY).encode("utf-8"),
    method="POST",
    headers={"Content-Type": "application/json; charset=utf-8"},
)
api = json.loads(urllib.request.urlopen(req, timeout=300).read())

max_m = api["summary"]["maxStageMoment"]
max_m_str = f"{max_m:,.0f}"
check(f"计算书含施工最大弯矩（{max_m_str}）", max_m_str in book)

if api.get("creep"):
    phi = api["creep"]["summary"]["phiInfinity"]
    phi_str = f"{phi:.3f}"
    check(f"计算书含徐变系数（{phi_str}）", phi_str in book)

if api.get("prestress"):
    eff = api["prestress"]["summary"]["totalEffectiveForce"]
    eff_str = f"{eff:,.0f}"
    check(f"计算书含有效预加力（{eff_str} kN）", eff_str in book)

print()
print("=" * 92)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 92)
sys.exit(0 if all(results) else 1)
