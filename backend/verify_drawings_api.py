"""通过 HTTP API 验证桥型专用图纸。"""
import sys
import io
import json
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

BASE = "http://127.0.0.1:8118"


def post_raw(path, body):
    """POST 并返回 (字节, Content-Type, 响应头)"""
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        # HTTP 头不区分大小写，但 dict() 后 key 保留原始大小写，
        # 统一转小写便于查找
        hdrs = {k.lower(): v for k, v in r.headers.items()}
        return r.read(), r.headers.get("Content-Type", ""), hdrs


def post(path, body):
    """POST 并返回 JSON"""
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def build(bt, L, sp, sc, g, h):
    bp = dict(
        totalLength=float(L), spanType=sp, bridgeType=[bt],
        girderType=g, deckWidth=12.0, girderHeight=float(h),
        girderHeightMode="manual", laneCount=2,
    )
    if sc:
        bp["spanCount"] = sc
    return {
        "projectInfo": {"projectName": "图纸验收", "location": "x"},
        "basicParams": bp,
        "materialParams": {"mainGirderConcrete": "C50", "usePrestress": True},
        "loadParams": {"vehicleLoadGrade": "HIGHWAY_I",
                       "seismicIntensity": "7"},
        "designRequirements": {"safetyGrade": 1},
    }


CASES = [
    ("简支梁", "SIMPLY_SUPPORTED", 30, "single", 0, "T_BEAM", 2.0),
    ("连续梁", "CONTINUOUS", 90, "multi", 3, "T_BEAM", 2.0),
    ("刚构", "RIGID_FRAME", 120, "multi", 3, "BOX_SINGLE", 2.5),
    ("拱桥", "ARCH", 100, "single", 0, "BOX_SINGLE", 1.5),
]

print("=" * 80)
print("桥型专用图纸（HTTP API 验证）")
print("=" * 80)
print()
print(f"  {'桥型':<10}{'图号':<10}{'图名':<22}{'曲线':<8}{'SVG长度'}")
print("  " + "-" * 66)

for name, bt, L, sp, sc, g, h in CASES:
    try:
        raw, ctype, headers = post_raw(
            "/api/drawings/elevation?sheet=A2",
            build(bt, L, sp, sc, g, h))
        svg = raw.decode("utf-8", errors="replace")

        # 图号从 HTTP 响应头读取
        #
        # ⚠ SVG 内部不含图号
        # ────────────────────
        # _draw_title_block 没有把图号画进 SVG（只画了项目名、比例、日期），
        # 图号通过 X-Drawing-Code 响应头传递。
        code = headers.get("x-drawing-code", "?")

        # 图名：找"总体布置图"相关文字
        import re
        title_m = re.search(r">([^<>]*总体布置图[^<>]*)<", svg)
        title = title_m.group(1) if title_m else "?"

        # 检测曲线：polygon 顶点数 > 40 说明是曲线逼近
        polys = re.findall(r'<polygon points="([^"]+)"', svg)
        max_pts = max((len(p.split()) for p in polys), default=0)
        has_curve = max_pts >= 40

        print(f"  {name:<10}{code:<10}{title:<22}"
              f"{'是' if has_curve else '否':<8}{len(svg):,}")

    except Exception as e:
        print(f"  {name:<10} 失败: {e}")

print()
print("=" * 80)
print("说明")
print("=" * 80)
print("""
曲线检测：polygon 顶点数 ≥ 40 表示用折线逼近曲线。

  梁桥：主梁是矩形，最多 4 个顶点 → 否
  拱桥：拱圈用 162 顶点逼近抛物线 → 是
  刚构：主梁也是矩形 → 否（但墩梁固结无支座）

刚构的正确性不能靠"有无曲线"判断，
要看是否有"墩梁固结"标注且无支座符号。
""")
