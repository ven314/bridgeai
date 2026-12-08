"""验证报告整合与计算书生成。"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8118
BASE = f"http://127.0.0.1:{PORT}"

results = []


def check(label, cond, detail=""):
    results.append(cond)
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
    "projectInfo": {"projectName": "报告验收", "location": "广州市"},
    "basicParams": {
        "totalLength": 30, "spanType": "single",
        "bridgeType": ["SIMPLY_SUPPORTED"], "girderType": "T_BEAM",
        "deckWidth": 12, "laneCount": 2, "girderHeight": 2.5,
        "girderHeightMode": "manual",
    },
    "materialParams": {},
    "loadParams": {"basicWindSpeed": 27.5, "enableDynamicWind": True},
    "designRequirements": {"safetyGrade": 1, "designLife": 100},
}

print("=" * 88)
print("1. 设计报告（含可靠度与 LCC）")
print("=" * 88)
html = post_text("/api/report/generate", BODY)
print(f"  长度 {len(html):,} 字符")
for kw in ["可靠度分析", "全寿命周期成本", "荷载横向分布", "失效概率",
           "参数灵敏度", "随机变量模型"]:
    check(f"报告含「{kw}」", kw in html)
for kw in ["初始造价", "总现值", "折现率", "年等额成本"]:
    check(f"报告含「{kw}」", kw in html)

print()
print("=" * 88)
print("2. 设计计算书")
print("=" * 88)
book = post_text("/api/report/calculation-book", BODY)
print(f"  长度 {len(book):,} 字符")

# 检查章节完整性（章节编号随新增"施工阶段"章节而顺延）
sections = [
    "一、设计依据与基本资料", "二、结构尺寸与材料参数", "三、荷载及其组合",
    "四、荷载横向分布计算", "五、承载能力极限状态验算", "六、正常使用极限状态验算",
    "七、抗风设计验算", "八、抗震设计验算", "九、施工阶段受力分析",
    "十、结构可靠度分析", "十一、全寿命周期成本分析",
    "十二、计算结论与校核清单",
]
for sec in sections:
    check(f"含章节「{sec[:8]}…」", sec in book)

# 检查计算要素
calc_elements = [
    ("公式块", "class=\"formula\""),
    ("规范条文号", "JTG 3362-2018"),
    ("可靠度公式", "β = ‖u*‖"),
    ("HL-RF 迭代", "HL-RF"),
    ("现值法公式", "PV = Σ"),
    ("校核清单", "校核清单"),
    ("签字栏", "计算："),
    ("适用限制", "不适用于"),
]
for label, pattern in calc_elements:
    check(f"含{label}", pattern in book)

print()
print("=" * 88)
print("3. 数据一致性")
print("=" * 88)

# 直接调分析 API 对照
def post_json(path, body, timeout=300):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    return json.loads(urllib.request.urlopen(req, timeout=timeout).read())


full = post_json("/api/analysis/full", BODY)
rel = full.get("reliability", {})
lcc = full.get("lifecycle", {})

min_beta = rel.get("summary", {}).get("minBeta")
total_pv = lcc.get("summary", {}).get("totalPV")

if min_beta is not None:
    # 报告中应出现相同的 β 值（保留 2 位）
    beta_str = f"{min_beta:.2f}"
    check(f"报告 β 与计算结果一致（{beta_str}）", beta_str in html)
    check(f"计算书 β 与计算结果一致（{beta_str}）", beta_str in book)

if total_pv is not None:
    pv_str = f"{total_pv:,.1f}"
    check(f"报告总现值与计算结果一致（{pv_str}）", pv_str in html)
    check(f"计算书总现值与计算结果一致（{pv_str}）", pv_str in book)

print()
print("=" * 88)
print("4. 文本摘要（含新模块）")
print("=" * 88)
text = post_json("/api/report/text", BODY)
kv = text.get("summary", "")
print(kv)
for kw in ["可靠度分析", "全寿命成本"]:
    check(f"摘要含「{kw}」", kw in kv)

print()
print("=" * 88)
print(f"总体: {sum(results)}/{len(results)} 通过")
print("=" * 88)
sys.exit(0 if all(results) else 1)
