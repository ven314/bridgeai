"""验证报告的改进建议输出"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8130
BASE = f"http://127.0.0.1:{PORT}"


def gen(body):
    req = urllib.request.Request(
        f"{BASE}/api/report/generate",
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8"},
    )
    return urllib.request.urlopen(req, timeout=40).read().decode("utf-8")


# 通过案例
pass_body = {
    "projectInfo": {"projectName": "通过案例", "location": "x"},
    "basicParams": {
        "totalLength": 30, "spanType": "single", "bridgeType": ["SIMPLY_SUPPORTED"],
        "girderType": "T_BEAM", "deckWidth": 12, "laneCount": 2, "girderHeight": 2.5,
    },
    "materialParams": {},
    "loadParams": {"basicWindSpeed": 27.5, "enableDynamicWind": True},
    "designRequirements": {},
}

# 不通过案例（600m 悬索桥，挠度超限 + 颤振不足）
fail_body = {
    "projectInfo": {"projectName": "不通过案例", "location": "x"},
    "basicParams": {
        "totalLength": 600, "spanType": "single", "bridgeType": ["SUSPENSION"],
        "girderType": "BOX_SINGLE", "deckWidth": 28, "laneCount": 6, "girderHeight": 3.5,
    },
    "materialParams": {},
    "loadParams": {"basicWindSpeed": 32, "enableDynamicWind": True},
    "designRequirements": {},
}

print("通过案例")
print("-" * 62)
html1 = gen(pass_body)
print(f"  报告 {len(html1)} 字符")
print(f"  含'方案可行': {'方案可行' in html1}")
print(f"  含'不满足': {'不满足' in html1}")

print()
print("不通过案例（600m 悬索桥）")
print("-" * 62)
html2 = gen(fail_body)
print(f"  报告 {len(html2)} 字符")
for kw in ["不满足规范要求", "具体如下", "建议", "缺陷", "挠度", "颤振"]:
    print(f"  [{'OK' if kw in html2 else 'MISS'}] {kw}")

# 提取建议段落
import re
m = re.search(r"具体如下：<br><br>(.{0,900})", html2, re.S)
if m:
    print()
    print("  建议摘录：")
    text = re.sub(r"<[^>]+>", " ", m.group(1))
    for line in text.split("\n")[:14]:
        line = line.strip()
        if line:
            print(f"    {line}")

print()
print("结论：验算不通过时能输出具体改进建议" if "建议" in html2 and "不满足规范要求" in html2 else "结论：建议输出不完整")
