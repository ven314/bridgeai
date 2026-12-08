"""验证报告中的计算过程章节"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8124
BASE = f"http://127.0.0.1:{PORT}"

body = {
    "projectInfo": {"projectName": "报告测试", "location": "广州"},
    "basicParams": {
        "totalLength": 50, "spanType": "single",
        "bridgeType": ["SIMPLY_SUPPORTED"], "girderType": "T_BEAM",
        "deckWidth": 12, "laneCount": 2, "girderHeight": 3.13,
    },
    "materialParams": {},
    "loadParams": {"basicWindSpeed": 27.5, "enableDynamicWind": True},
    "designRequirements": {},
}

req = urllib.request.Request(
    f"{BASE}/api/report/generate",
    data=json.dumps(body).encode("utf-8"),
    method="POST",
    headers={"Content-Type": "application/json; charset=utf-8"},
)
html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")

print(f"报告长度: {len(html)} 字符")
print()
print("章节与关键字检查")
print("-" * 56)
keywords = [
    "计算过程说明",
    "依据条文",
    "计算公式",
    "代入参数",
    "计算结果",
    "JTG D60-2015",
    "JTG 3362-2018",
    "JTG/T 3360-01-2018",
    "JTG/T 2231-01-2020",
    "恒载集度",
    "正截面抗弯",
    "斜截面抗剪",
    "裂缝宽度",
    "颤振稳定性",
    "地震影响系数",
    "自振特性",
]
ok = 0
for kw in keywords:
    hit = kw in html
    if hit:
        ok += 1
    print(f"  [{'OK' if hit else 'MISS'}] {kw}")

print("-" * 56)
print(f"命中 {ok}/{len(keywords)}")

# 章节序号连续性
print()
print("章节序号检查")
print("-" * 56)
for i, name in enumerate(["一、", "二、", "三、", "四、", "五、", "六、"], start=1):
    hit = name in html
    print(f"  [{'OK' if hit else 'MISS'}] {name}")

sys.exit(0 if ok >= len(keywords) - 1 else 1)
