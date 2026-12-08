"""
轻量 SVG → PDF 转换器

为什么不用 svglib
─────────────────
实测 svglib 2.0.2 转换本系统的 SVG 时会卡死：
    · 15.7 KB 的横剖面图，`svg2rlg()` 超过 90 秒未返回
    · 原因是 `<pattern>` 填充（剖面线）触发 svglib 的路径裁剪算法，
      复杂度随图元数量指数增长

本系统的 SVG 是自己生成的，元素类型可控（只有 line/rect/
circle/polygon/text/path），因此写一个专用转换器更可靠：
    · 直接遍历 XML 元素，映射为 reportlab 绘图命令
    · 不支持 pattern 填充（用纯色替代）
    · 速度是 svglib 的百倍以上

坐标系
──────
SVG 与 PDF 的 y 轴方向相反：
    SVG: 原点左上，y 向下
    PDF: 原点左下，y 向上
转换时需翻转：pdf_y = page_height - svg_y
"""

import io
import re
import xml.etree.ElementTree as ET
from typing import List, Optional, Tuple

from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, Color
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont


# ══════════════════════════════════════════════════════════════
# 字体注册（中文）
# ══════════════════════════════════════════════════════════════

_FONT_REGISTERED = False
FONT_NAME = "STSong-Light"


def _ensure_font() -> str:
    """注册中文 CID 字体（reportlab 内置，无需外部字体文件）"""
    global _FONT_REGISTERED
    if not _FONT_REGISTERED:
        try:
            pdfmetrics.registerFont(UnicodeCIDFont(FONT_NAME))
            _FONT_REGISTERED = True
        except Exception:
            return "Helvetica"
    return FONT_NAME


# ══════════════════════════════════════════════════════════════
# 工具
# ══════════════════════════════════════════════════════════════

def _parse_length(s: Optional[str], default: float = 0.0) -> float:
    """
    解析 SVG 长度值

    单位处理规则（关键）：
        · 带 mm/cm/pt/in 后缀 → 换算成 mm
        · 无后缀 → 视为「用户单位」，直接返回数值

    为什么无后缀不能按 px 处理
    ─────────────────────────
    我们的 SVG 是 width="594mm" viewBox="0 0 594 420"，
    元素坐标（如 rect x="100"）无后缀，属于「用户单位」，
    与 viewBox 坐标系一致（1 用户单位 = 1mm）。

    若把无单位值当 px（×25.4/96 = ×0.2646），
    所有坐标会缩小到 1/3.78，导致图形只占页面一角
    （实测：A4 页面上的矩形只画到宽度的 26%）。
    """
    if s is None:
        return default
    s = str(s).strip()
    if not s:
        return default

    m = re.match(r"^(-?[\d.]+)\s*(mm|px|pt|cm|in|%)?$", s)
    if not m:
        try:
            return float(s)
        except ValueError:
            return default

    val = float(m.group(1))
    unit = m.group(2)

    if unit is None:
        # 用户单位：与 viewBox 一致，直接返回
        return val
    if unit == "mm":
        return val
    if unit == "cm":
        return val * 10.0
    if unit == "in":
        return val * 25.4
    if unit == "pt":
        return val * 25.4 / 72.0
    if unit == "px":
        return val * 25.4 / 96.0
    return val


def _parse_color(s: Optional[str], default: Optional[Color] = None) -> Optional[Color]:
    """解析颜色（#rrggbb / #rgb / none / 具名色）"""
    if not s or s == "none" or s == "transparent":
        return None
    s = s.strip()
    if s.startswith("#"):
        hexpart = s[1:]
        if len(hexpart) == 3:
            hexpart = "".join(c * 2 for c in hexpart)
        try:
            return HexColor("#" + hexpart)
        except Exception:
            return default
    named = {
        "black": "#000000", "white": "#ffffff", "red": "#ff0000",
        "blue": "#0000ff", "green": "#008000", "gray": "#808080",
        "grey": "#808080",
    }
    if s.lower() in named:
        return HexColor(named[s.lower()])
    # rgb(r,g,b)
    m = re.match(r"rgb\((\d+),\s*(\d+),\s*(\d+)\)", s)
    if m:
        r, g, b = (int(m.group(i)) / 255.0 for i in (1, 2, 3))
        return Color(r, g, b)
    return default


def _parse_points(s: str) -> List[Tuple[float, float]]:
    """解析 points="x1,y1 x2,y2 ..." """
    pts = []
    for pair in re.split(r"\s+", s.strip()):
        if not pair:
            continue
        parts = pair.split(",")
        if len(parts) == 2:
            try:
                pts.append((float(parts[0]), float(parts[1])))
            except ValueError:
                pass
    return pts


def _parse_dash(s: Optional[str]) -> Optional[Tuple[float, List[float]]]:
    """解析 stroke-dasharray"""
    if not s or s == "none":
        return None
    try:
        vals = [float(x) for x in re.split(r"[,\s]+", s.strip()) if x]
        if vals and sum(vals) > 0:
            return (sum(vals), vals)
    except ValueError:
        pass
    return None


# ══════════════════════════════════════════════════════════════
# 转换器
# ══════════════════════════════════════════════════════════════

class SvgToPdf:
    """
    SVG → PDF 转换器（专用，针对本系统生成的图纸）

    只支持本系统生成的 SVG 元素：
        line / rect / circle / ellipse / polygon / polyline
        path（仅 M/L/Z 直线命令）/ text / tspan
    """

    def __init__(self, svg_text: str):
        self.root = ET.fromstring(svg_text)
        self.ns = ""
        # 处理命名空间
        if self.root.tag.startswith("{"):
            self.ns = self.root.tag.split("}")[0] + "}"

        # 页面尺寸（mm）
        self.width_mm = _parse_length(
            self.root.get("width"), 420.0
        )
        self.height_mm = _parse_length(
            self.root.get("height"), 297.0
        )

        # viewBox（若与 width/height 不同，需缩放）
        self.vb_x = 0.0
        self.vb_y = 0.0
        self.vb_w = self.width_mm
        self.vb_h = self.height_mm
        vb = self.root.get("viewBox")
        if vb:
            parts = [float(x) for x in re.split(r"[,\s]+", vb.strip()) if x]
            if len(parts) == 4:
                self.vb_x, self.vb_y, self.vb_w, self.vb_h = parts

        # 缩放因子（SVG 单位 → mm）
        self.sx = self.width_mm / self.vb_w if self.vb_w else 1.0
        self.sy = self.height_mm / self.vb_h if self.vb_h else 1.0

        self.font = _ensure_font()
        self.stats = {"line": 0, "rect": 0, "circle": 0, "poly": 0,
                      "path": 0, "text": 0, "skipped": 0}

    # ── 坐标变换 ────────────────────────────────────────────
    #
    # 关键：统一返回「毫米」，后续所有绘制直接使用，不再乘 mm。
    #
    # 我们的 SVG 是 width="594mm" height="420mm" viewBox="0 0 594 420"，
    # 即 SVG 用户单位 = mm。若再乘 mm（=2.8346pt），尺寸会放大 2.83 倍，
    # 导致内容超出页面被裁切（实测：图纸被拆成两半）。

    def _tx(self, x: float) -> float:
        """SVG x → PDF x（mm）"""
        return (x - self.vb_x) * self.sx

    def _ty(self, y: float) -> float:
        """SVG y → PDF y（mm），翻转 y 轴"""
        return self.height_mm - (y - self.vb_y) * self.sy

    # ── 主转换 ──────────────────────────────────────────────

    def convert(self, out) -> dict:
        """
        执行转换

        参数：
            out: 输出路径（str）或文件对象（如 io.BytesIO）
        """
        W = self.width_mm * mm
        H = self.height_mm * mm

        c = pdfcanvas.Canvas(out, pagesize=(W, H))
        c.setLineJoin(1)
        c.setLineCap(1)

        # 白色背景
        c.setFillColor(HexColor("#ffffff"))
        c.rect(0, 0, W, H, stroke=0, fill=1)

        # 遍历所有元素（含 defs 内的 pattern 跳过）
        self._walk(c, self.root, in_defs=False)

        c.showPage()
        c.save()
        return self.stats

    def _walk(self, c, node, in_defs: bool = False) -> None:
        """递归遍历 XML"""
        tag = node.tag.replace(self.ns, "") if self.ns else node.tag

        if tag == "defs":
            # defs 内的 pattern/gradient 不支持，跳过
            return

        if tag == "svg":
            for child in node:
                self._walk(c, child, in_defs)
            return

        handler = getattr(self, f"_draw_{tag}", None)
        if handler:
            try:
                handler(c, node)
                self.stats[tag if tag in self.stats else "skipped"] = \
                    self.stats.get(tag if tag in self.stats else "skipped", 0) + 1
            except Exception:
                self.stats["skipped"] += 1

        # 处理子元素（如 g、tspan）
        if tag in ("g", "a"):
            for child in node:
                self._walk(c, child, in_defs)

    # ── 图元绘制 ────────────────────────────────────────────

    def _apply_stroke(self, c, node, default_w: float = 0.2) -> Tuple[bool, bool]:
        """应用描边/填充属性，返回 (hasStroke, hasFill)"""
        stroke = node.get("stroke", "#000000")
        fill = node.get("fill", "none")

        sw = _parse_length(node.get("stroke-width"), default_w)

        sc = _parse_color(stroke)
        fc = _parse_color(fill)

        has_stroke = sc is not None and sw > 0
        has_fill = fc is not None

        if has_stroke:
            c.setStrokeColor(sc)
            c.setLineWidth(sw * mm)
            dash = _parse_dash(node.get("stroke-dasharray"))
            if dash:
                c.setDash([d * mm for d in dash[1]])
            else:
                c.setDash([])
        if has_fill:
            c.setFillColor(fc)

        return has_stroke, has_fill

    def _draw_line(self, c, node) -> None:
        x1 = _parse_length(node.get("x1"))
        y1 = _parse_length(node.get("y1"))
        x2 = _parse_length(node.get("x2"))
        y2 = _parse_length(node.get("y2"))
        has_stroke, _ = self._apply_stroke(c, node)
        if has_stroke:
            c.line(self._tx(x1) * mm, self._ty(y1) * mm,
                   self._tx(x2) * mm, self._ty(y2) * mm)

    def _draw_rect(self, c, node) -> None:
        x = _parse_length(node.get("x"))
        y = _parse_length(node.get("y"))
        w = _parse_length(node.get("width"))
        h = _parse_length(node.get("height"))
        has_stroke, has_fill = self._apply_stroke(c, node)

        # SVG 的 y 是上边，PDF 需要下边
        pdf_y_top = self._ty(y)
        pdf_y_bot = self._ty(y + h)
        pdf_x = self._tx(x)
        pdf_w = w * self.sx
        pdf_h = abs(pdf_y_top - pdf_y_bot)

        if has_stroke or has_fill:
            c.rect(pdf_x * mm, pdf_y_bot * mm, pdf_w * mm, pdf_h * mm,
                   stroke=1 if has_stroke else 0,
                   fill=1 if has_fill else 0)

    def _draw_circle(self, c, node) -> None:
        cx = _parse_length(node.get("cx"))
        cy = _parse_length(node.get("cy"))
        r = _parse_length(node.get("r"))
        has_stroke, has_fill = self._apply_stroke(c, node)
        if not (has_stroke or has_fill):
            return
        c.circle(self._tx(cx) * mm, self._ty(cy) * mm, r * self.sx * mm,
                 stroke=1 if has_stroke else 0,
                 fill=1 if has_fill else 0)

    def _draw_ellipse(self, c, node) -> None:
        cx = _parse_length(node.get("cx"))
        cy = _parse_length(node.get("cy"))
        rx = _parse_length(node.get("rx"))
        ry = _parse_length(node.get("ry"))
        has_stroke, has_fill = self._apply_stroke(c, node)
        if not (has_stroke or has_fill):
            return
        c.ellipse(
            self._tx(cx - rx) * mm, self._ty(cy - ry) * mm,
            self._tx(cx + rx) * mm, self._ty(cy + ry) * mm,
            stroke=1 if has_stroke else 0,
            fill=1 if has_fill else 0,
        )

    def _draw_polygon(self, c, node) -> None:
        self._draw_poly(c, node, close=True)

    def _draw_polyline(self, c, node) -> None:
        self._draw_poly(c, node, close=False)

    def _draw_poly(self, c, node, close: bool) -> None:
        pts = _parse_points(node.get("points", ""))
        if len(pts) < 2:
            return
        has_stroke, has_fill = self._apply_stroke(c, node)
        if not (has_stroke or has_fill):
            return

        p = c.beginPath()
        p.moveTo(self._tx(pts[0][0]) * mm, self._ty(pts[0][1]) * mm)
        for (x, y) in pts[1:]:
            p.lineTo(self._tx(x) * mm, self._ty(y) * mm)
        if close:
            p.close()
        c.drawPath(p, stroke=1 if has_stroke else 0,
                   fill=1 if has_fill else 0)

    def _draw_path(self, c, node) -> None:
        """
        解析 path 的 d 属性

        只支持绝对命令 M/L/Z（本系统生成的 SVG 只用这三种）。
        曲线命令（C/Q/A）跳过——本系统不用曲线。
        """
        d = node.get("d", "")
        if not d:
            return

        has_stroke, has_fill = self._apply_stroke(c, node)
        if not (has_stroke or has_fill):
            return

        # 解析命令
        tokens = re.findall(r"[MLZmlz]|-?[\d.]+", d)
        if not tokens:
            return

        p = c.beginPath()
        i = 0
        cur = (0.0, 0.0)
        started = False

        while i < len(tokens):
            tok = tokens[i]
            if tok in ("M", "m"):
                i += 1
                if i + 1 < len(tokens):
                    x, y = float(tokens[i]), float(tokens[i + 1])
                    i += 2
                    cur = (x, y)
                    p.moveTo(self._tx(x) * mm, self._ty(y) * mm)
                    started = True
            elif tok in ("L", "l"):
                i += 1
                if i + 1 < len(tokens):
                    x, y = float(tokens[i]), float(tokens[i + 1])
                    i += 2
                    cur = (x, y)
                    if started:
                        p.lineTo(self._tx(x) * mm, self._ty(y) * mm)
            elif tok in ("Z", "z"):
                i += 1
                if started:
                    p.close()
            else:
                # 数字（隐式 L 命令）或曲线命令，跳过
                try:
                    float(tok)
                    # 隐式 lineto
                    if i + 1 < len(tokens):
                        x, y = float(tokens[i]), float(tokens[i + 1])
                        i += 2
                        if started:
                            p.lineTo(self._tx(x) * mm, self._ty(y) * mm)
                    else:
                        i += 1
                except ValueError:
                    i += 1

        if started:
            c.drawPath(p, stroke=1 if has_stroke else 0,
                       fill=1 if has_fill else 0)

    def _draw_text(self, c, node) -> None:
        """绘制文字（含 tspan 子元素）"""
        x = _parse_length(node.get("x"))
        y = _parse_length(node.get("y"))
        size = _parse_length(node.get("font-size"), 2.5)
        anchor = node.get("text-anchor", "start")
        fill = _parse_color(node.get("fill", "#000000"))
        weight = node.get("font-weight", "normal")

        if fill:
            c.setFillColor(fill)

        # 收集文本（含 tspan）
        parts: List[Tuple[str, Optional[Color], float]] = []
        if node.text and node.text.strip():
            parts.append((node.text, fill, size))

        for child in node:
            ctag = child.tag.replace(self.ns, "") if self.ns else child.tag
            if ctag == "tspan":
                cfill = _parse_color(child.get("fill"), fill)
                csize = _parse_length(child.get("font-size"), size)
                if child.text:
                    parts.append((child.text, cfill, csize))

        if not parts:
            return

        # 计算总宽（用于锚点对齐）
        total_w = 0.0
        for txt, _, sz in parts:
            total_w += pdfmetrics.stringWidth(txt, self.font, sz * mm)

        pdf_x = self._tx(x) * mm
        pdf_y = self._ty(y) * mm

        if anchor == "middle":
            pdf_x -= total_w / 2
        elif anchor == "end":
            pdf_x -= total_w

        # 逐段绘制
        cx = pdf_x
        for txt, cfill, sz in parts:
            if cfill:
                c.setFillColor(cfill)
            else:
                c.setFillColor(HexColor("#000000"))
            c.setFont(self.font, sz * mm)
            c.drawString(cx, pdf_y, txt)
            cx += pdfmetrics.stringWidth(txt, self.font, sz * mm)


# ══════════════════════════════════════════════════════════════
# 便捷函数
# ══════════════════════════════════════════════════════════════

def svg_to_pdf(svg_text: str, out_path: str) -> dict:
    """SVG 字符串 → PDF 文件"""
    conv = SvgToPdf(svg_text)
    return conv.convert(out_path)


def svg_to_pdf_bytes(svg_text: str) -> bytes:
    """SVG 字符串 → PDF 字节流"""
    buf = io.BytesIO()
    conv = SvgToPdf(svg_text)
    # 临时文件方式（reportlab 需要路径或 file-like）
    conv.convert(buf)
    return buf.getvalue()
