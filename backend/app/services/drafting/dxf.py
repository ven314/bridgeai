"""
DXF 导出

为什么需要 DXF
──────────────
SVG 和 PDF 只能「看」，不能「改」。工程界实际用 AutoCAD，
施工图必须能导入 CAD 继续编辑（改标注、加详图、套图框）。

DXF 是 AutoCAD 的交换格式，文本结构，可手写生成。

格式选择：DXF R12 (AC1009)
──────────────────────────
R12 是最兼容的版本：
    · AutoCAD 2000 之后所有版本都能打开
    · 结构简单（只有 ENTITIES 段必需）
    · 手写容易，不易出错

更高版本（R2000+）需要 OBJECTS、CLASSES 等段，手写易出错。

坐标系
──────
DXF 用「世界坐标」（WCS），y 轴向上，单位通常为 mm。
与我们的图纸坐标一致（原点左下角，y 向上），无需翻转。

图层
────
按制图规范分图层（便于 CAD 中控制线宽与颜色）：
    0-OUTLINE   轮廓线（粗）
    0-DIM       尺寸标注
    0-TEXT      文字
    0-HATCH     剖面线
    0-CENTER    中心线
    0-REBAR     钢筋
"""

import io
import math
from typing import List, Dict, Any, Optional, Tuple


# ══════════════════════════════════════════════════════════════
# DXF 元素
# ══════════════════════════════════════════════════════════════

class DxfWriter:
    """
    DXF R12 写入器

    用法：
        w = DxfWriter(width=594, height=420)
        w.line(10, 10, 100, 100, layer="0-OUTLINE")
        w.text(50, 50, "标注", height=3.5)
        dxf = w.output()
    """

    def __init__(self, width: float = 594.0, height: float = 420.0):
        self.width = width
        self.height = height
        self.entities: List[str] = []

        # 图层定义（名, 颜色号）
        self.layers = [
            ("0", 7),            # 默认
            ("0-OUTLINE", 7),    # 轮廓（白/黑）
            ("0-DIM", 3),        # 尺寸（绿）
            ("0-TEXT", 2),       # 文字（黄）
            ("0-HATCH", 8),      # 剖面线（灰）
            ("0-CENTER", 1),     # 中心线（红）
            ("0-REBAR", 30),     # 钢筋（橙）
            ("0-TITLE", 4),      # 标题栏（青）
        ]

    # ── 图元 ────────────────────────────────────────────────
    #
    # DXF 结构说明（关键）
    # ───────────────────
    # DXF 是「组码-值」成对出现的文本格式，每行一个：
    #     0        ← 组码 0：实体类型
    #     LINE     ← 实体名
    #     8        ← 组码 8：图层
    #     0-OUTLINE
    #     10       ← 组码 10：起点 x
    #     100.0
    #     ...
    #
    # 踩过的坑：初版写成 "LINE\n8\n图层..."，漏了开头的组码 0，
    # ezdxf 报 "Invalid group code LINE"。每个实体必须以 "0" 开头。

    def _ent(self, etype: str, **kv) -> str:
        """
        构造一个 DXF 实体

        etype: 实体类型（LINE/CIRCLE/TEXT/...）
        kv:    组码 → 值（键为组码字符串，值为内容）
        """
        lines = ["0", etype]
        for code, val in kv.items():
            lines.append(str(code))
            lines.append(str(val))
        return "\n".join(lines)

    def line(
        self, x1: float, y1: float, x2: float, y2: float,
        layer: str = "0-OUTLINE",
        color: Optional[int] = None,
    ) -> None:
        """直线"""
        kv = {
            "8": layer,
            "10": f"{x1:.4f}", "20": f"{y1:.4f}", "30": "0.0",
            "11": f"{x2:.4f}", "21": f"{y2:.4f}", "31": "0.0",
        }
        if color is not None:
            kv = {"8": layer, "62": color, **{k: v for k, v in kv.items() if k != "8"}}
        self.entities.append(self._ent("LINE", **kv))

    def polyline(
        self, points: List[Tuple[float, float]],
        closed: bool = False,
        layer: str = "0-OUTLINE",
    ) -> None:
        """多段线（R12 用 POLYLINE + VERTEX + SEQEND）"""
        if len(points) < 2:
            return

        self.entities.append(self._ent(
            "POLYLINE",
            **{"8": layer, "66": "1",
               "10": "0.0", "20": "0.0", "30": "0.0",
               "70": "1" if closed else "0"}
        ))

        for (x, y) in points:
            self.entities.append(self._ent(
                "VERTEX",
                **{"8": layer,
                   "10": f"{x:.4f}", "20": f"{y:.4f}", "30": "0.0"}
            ))

        self.entities.append(self._ent("SEQEND", **{"8": layer}))

    def rect(
        self, x: float, y: float, w: float, h: float,
        layer: str = "0-OUTLINE",
    ) -> None:
        """矩形（左下角 + 宽高，y 向上）"""
        self.polyline([
            (x, y), (x + w, y), (x + w, y + h), (x, y + h)
        ], closed=True, layer=layer)

    def circle(
        self, cx: float, cy: float, r: float,
        layer: str = "0-OUTLINE",
    ) -> None:
        """圆"""
        self.entities.append(self._ent(
            "CIRCLE",
            **{"8": layer,
               "10": f"{cx:.4f}", "20": f"{cy:.4f}", "30": "0.0",
               "40": f"{r:.4f}"}
        ))

    def arc(
        self, cx: float, cy: float, r: float,
        start_deg: float, end_deg: float,
        layer: str = "0-OUTLINE",
    ) -> None:
        """圆弧（角度从 X 轴逆时针起算）"""
        self.entities.append(self._ent(
            "ARC",
            **{"8": layer,
               "10": f"{cx:.4f}", "20": f"{cy:.4f}", "30": "0.0",
               "40": f"{r:.4f}",
               "50": f"{start_deg:.4f}", "51": f"{end_deg:.4f}"}
        ))

    def text(
        self, x: float, y: float, content: str,
        height: float = 2.5,
        rotation: float = 0.0,
        layer: str = "0-TEXT",
        alignment: str = "left",   # left / center / right
    ) -> None:
        """
        单行文字

        DXF TEXT 实体：
            10/20 = 插入点
            11/21 = 对齐点（72/73 非 0 时生效）
            72    = 水平对齐（0=左 1=中 2=右）
            73    = 垂直对齐（0=基线 2=中点）
        """
        align_code = {"left": 0, "center": 1, "right": 2}.get(alignment, 0)

        # 避免 XML 实体残留
        safe = (content.replace("&amp;", "&")
                       .replace("&lt;", "<")
                       .replace("&gt;", ">")
                       .replace("&quot;", '"'))

        kv = {
            "8": layer,
            "10": f"{x:.4f}", "20": f"{y:.4f}", "30": "0.0",
            "40": f"{height:.4f}",
            "1": safe,
            "50": f"{rotation:.4f}",
            "7": "STANDARD",
        }
        if align_code != 0:
            kv["72"] = str(align_code)
            kv["11"] = f"{x:.4f}"
            kv["21"] = f"{y:.4f}"
            kv["31"] = "0.0"

        self.entities.append(self._ent("TEXT", **kv))

    def solid(
        self, points: List[Tuple[float, float]],
        layer: str = "0-OUTLINE",
        color: Optional[int] = None,
    ) -> None:
        """实心填充（SOLID，3 或 4 点）"""
        if len(points) < 3:
            return
        pts = list(points[:4])
        if len(pts) == 3:
            pts.append(pts[2])

        kv: Dict[str, Any] = {"8": layer}
        if color is not None:
            kv["62"] = str(color)
        for i, (x, y) in enumerate(pts):
            kv[f"{10 + i}"] = f"{x:.4f}"
            kv[f"{20 + i}"] = f"{y:.4f}"
            kv[f"{30 + i}"] = "0.0"

        self.entities.append(self._ent("SOLID", **kv))

    # ── 输出 ────────────────────────────────────────────────

    def output(self) -> str:
        """生成完整 DXF 文本"""
        parts: List[str] = []

        # ── HEADER 段 ──
        parts.append("0\nSECTION\n2\nHEADER")
        parts.append("9\n$ACADVER\n1\nAC1009")      # R12
        parts.append("9\n$INSBASE\n10\n0.0\n20\n0.0\n30\n0.0")
        parts.append("9\n$EXTMIN\n10\n0.0\n20\n0.0\n30\n0.0")
        parts.append(f"9\n$EXTMAX\n10\n{self.width:.4f}\n20\n"
                     f"{self.height:.4f}\n30\n0.0")
        parts.append("0\nENDSEC")

        # ── TABLES 段 ──
        parts.append("0\nSECTION\n2\nTABLES")

        # 文字样式表
        parts.append("0\nTABLE\n2\nSTYLE\n70\n1")
        parts.append(
            "0\nSTYLE\n2\nSTANDARD\n70\n0\n40\n0.0\n41\n1.0\n"
            "50\n0.0\n71\n0\n42\n2.5\n3\ntxt\n4\n"
        )
        parts.append("0\nENDTAB")

        # 图层表
        parts.append(f"0\nTABLE\n2\nLAYER\n70\n{len(self.layers)}")
        for name, color in self.layers:
            parts.append(
                f"0\nLAYER\n2\n{name}\n70\n0\n62\n{color}\n6\nCONTINUOUS"
            )
        parts.append("0\nENDTAB")

        parts.append("0\nENDSEC")

        # ── ENTITIES 段 ──
        parts.append("0\nSECTION\n2\nENTITIES")
        parts.extend(self.entities)
        parts.append("0\nENDSEC")

        # ── EOF ──
        parts.append("0\nEOF")

        return "\n".join(parts) + "\n"


# ══════════════════════════════════════════════════════════════
# Drawing → DXF 转换
# ══════════════════════════════════════════════════════════════

class DrawingToDxf:
    """
    把 Drafting.Drawing 的绘图操作录制并输出为 DXF

    原理：Drawing 的每个原语（line/rect/circle/text/polygon）
    都对应 DXF 实体，按顺序转录即可。

    注意坐标系：
        Drawing 内部用「图纸坐标」（原点左下，y 向上）
        DXF 也用同样坐标 → 无需翻转
        但 Drawing 在渲染时才做 _flip，所以这里直接取原始坐标。
    """

    def __init__(self, width: float, height: float):
        self.dxf = DxfWriter(width, height)

    def from_drawing(self, drawing) -> str:
        """
        从 Drawing 对象生成 DXF

        通过解析 Drawing 记录的 SVG 元素反推几何。
        这是权宜方案——更好的做法是让 Drawing 直接记录结构化命令，
        但那需要重构 base.py。当前方案可从 SVG 精确还原。
        """
        import re
        import xml.etree.ElementTree as ET

        svg = drawing.render(background=False)
        root = ET.fromstring(svg)

        H = drawing.sheet.height

        def fy(y: float) -> float:
            """SVG y（向下）→ DXF y（向上）"""
            return H - y

        def num(v, default=0.0):
            try:
                return float(v)
            except (TypeError, ValueError):
                return default

        for el in root.iter():
            tag = el.tag.split("}")[-1] if "}" in el.tag else el.tag

            if tag == "line":
                x1 = num(el.get("x1"))
                y1 = fy(num(el.get("y1")))
                x2 = num(el.get("x2"))
                y2 = fy(num(el.get("y2")))
                layer = self._layer_of(el)
                self.dxf.line(x1, y1, x2, y2, layer)

            elif tag == "rect":
                x = num(el.get("x"))
                y = fy(num(el.get("y")) + num(el.get("height")))
                w = num(el.get("width"))
                h = num(el.get("height"))
                layer = self._layer_of(el)
                # 有填充色时用 SOLID，否则用矩形线框
                fill = el.get("fill", "none")
                if fill not in ("none", "transparent"):
                    color = self._color_of(fill)
                    self.dxf.rect(x, y, w, h, layer)
                    if color is not None and w > 0.5 and h > 0.5:
                        # 实心填充
                        self.dxf.solid([
                            (x, y), (x + w, y), (x, y + h), (x + w, y + h)
                        ], layer, color)
                        # 轮廓线
                        self.dxf.rect(x, y, w, h, layer)
                else:
                    self.dxf.rect(x, y, w, h, layer)

            elif tag == "circle":
                cx = num(el.get("cx"))
                cy = fy(num(el.get("cy")))
                r = num(el.get("r"))
                layer = self._layer_of(el)
                if r > 0.05:
                    self.dxf.circle(cx, cy, r, layer)
                    fill = el.get("fill", "none")
                    if fill not in ("none", "transparent"):
                        color = self._color_of(fill)
                        if color is not None:
                            self.dxf.solid([
                                (cx - r * 0.7, cy - r * 0.7),
                                (cx + r * 0.7, cy - r * 0.7),
                                (cx - r * 0.7, cy + r * 0.7),
                                (cx + r * 0.7, cy + r * 0.7),
                            ], layer, color)

            elif tag == "polygon":
                pts_str = el.get("points", "")
                pts = []
                for pair in re.split(r"\s+", pts_str.strip()):
                    if not pair:
                        continue
                    xy = pair.split(",")
                    if len(xy) == 2:
                        pts.append((num(xy[0]), fy(num(xy[1]))))
                layer = self._layer_of(el)
                if len(pts) >= 2:
                    self.dxf.polyline(pts, closed=True, layer=layer)

            elif tag == "text":
                x = num(el.get("x"))
                y = fy(num(el.get("y")))
                size = num(el.get("font-size"), 2.5)
                anchor = el.get("text-anchor", "start")
                txt = (el.text or "").strip()

                # 拼接 tspan 子元素
                for child in el:
                    ctag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                    if ctag == "tspan" and child.text:
                        txt += child.text

                if txt:
                    align = {"start": "left", "middle": "center",
                             "end": "right"}.get(anchor, "left")
                    self.dxf.text(x, y, txt, size, layer="0-TEXT",
                                  alignment=align)

        return self.dxf.output()

    @staticmethod
    def _layer_of(el) -> str:
        """根据元素属性推断图层"""
        stroke = el.get("stroke", "#000000")
        fill = el.get("fill", "none")
        dash = el.get("stroke-dasharray", "")
        sw = el.get("stroke-width", "0.18")

        # 虚线 → 中心线图层
        if dash and ("12" in dash or "4 2" in dash):
            return "0-CENTER"

        # 细线（尺寸线）→ 尺寸图层
        try:
            if float(sw) <= 0.2:
                return "0-DIM"
        except ValueError:
            pass

        # 橙色系 → 钢筋
        if stroke and stroke.startswith("#"):
            try:
                hexv = stroke[1:]
                r = int(hexv[0:2], 16)
                g = int(hexv[2:4], 16)
                b = int(hexv[4:6], 16)
                if r > 150 and g < 150 and b < 100:
                    return "0-REBAR"
            except (ValueError, IndexError):
                pass

        return "0-OUTLINE"

    @staticmethod
    def _color_of(fill: str) -> Optional[int]:
        """把 SVG 颜色映射为 DXF 颜色号（ACI）"""
        if not fill or fill in ("none", "transparent"):
            return None
        if fill.startswith("#") and len(fill) >= 7:
            try:
                r = int(fill[1:3], 16)
                g = int(fill[3:5], 16)
                b = int(fill[5:7], 16)
            except ValueError:
                return None
        elif fill.startswith("#") and len(fill) == 4:
            try:
                r = int(fill[1] * 2, 16)
                g = int(fill[2] * 2, 16)
                b = int(fill[3] * 2, 16)
            except ValueError:
                return None
        else:
            return None

        # 映射到 ACI 近似色
        # 灰系
        if abs(r - g) < 30 and abs(g - b) < 30:
            return 8 if r > 150 else 9 if r > 80 else 250
        # 红系
        if r > g and r > b:
            if r > 200 and g < 120:
                return 1
            return 30 if g > 120 else 1
        # 绿系
        if g > r and g > b:
            return 3
        # 蓝系
        if b > r and b > g:
            return 5
        # 黄系
        if r > 180 and g > 180 and b < 150:
            return 2
        return 7
