"""
施工图 API

端点
────
    GET  /api/drawings/list         图纸清单（不含 SVG 内容）
    POST /api/drawings/elevation    纵剖面图 SVG
    POST /api/drawings/cross        横剖面图 SVG
    POST /api/drawings/rebar        配筋图 SVG
    POST /api/drawings/all          全部图纸（含清单）

设计考虑
────────
SVG 内容较大（10~20KB/张），故：
    · list 端点只返回元数据，便于前端快速展示图纸目录
    · 单张端点返回完整 SVG，前端按需加载
    · all 端点一次性返回全部（适合"导出整套图纸"）
"""

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from typing import Optional

from app.models.bridge import BridgeDesignRequest
from app.services.drafting.elevation import ElevationDrawing
from app.services.drafting.cross_section import CrossSectionDrawing
from app.services.drafting.rebar_drawing import RebarDrawing

router = APIRouter()


@router.post("/params")
async def get_drawing_params(request: BridgeDesignRequest):
    """
    图纸可调参数说明

    返回所有可调参数的元信息（名称、单位、取值范围、影响的图纸、
    调参提示），供前端渲染参数表单。
    """
    try:
        from app.services.drafting.params import get_param_docs

        docs = get_param_docs()
        return {
            "params": docs,
            "count": len(docs),
            "note": (
                "所有参数均为可选。未指定时采用自动推定值，"
                "指定后会在图纸说明中标注「按设计指定」。"
            ),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def _elevation_for(request: BridgeDesignRequest):
    """
    按桥型选择立面图实现

    ⚠ 为什么必须分派
    ────────────────
    ElevationDrawing 是按梁桥写的（水平主梁 + 竖向桥墩 + 支座）。
    对拱桥套用会画出「一条水平直线梁」，图上没有拱——
    用户看到的是一张与实际结构完全不符的图。

    实测 v3.10.0：
        拱桥立面图 10,743 字符，与简支梁几乎相同，
        仅标题文字改成"拱桥"。

    本函数在桥型为 ARCH 时改用 ArchElevationDrawing。
    """
    bt = (request.basicParams.bridgeType or ["SIMPLY_SUPPORTED"])[0]
    if bt == "ARCH":
        from app.services.drafting.arch_elevation import ArchElevationDrawing
        return ArchElevationDrawing(request)
    if bt == "RIGID_FRAME":
        from app.services.drafting.rigid_frame_elevation import (
            RigidFrameElevationDrawing,
        )
        return RigidFrameElevationDrawing(request)
    return ElevationDrawing(request)


def _build(request: BridgeDesignRequest, sheet: str = "A2"):
    return (
        _elevation_for(request),
        CrossSectionDrawing(request),
        RebarDrawing(request),
    )


@router.post("/list")
async def list_drawings(
    request: BridgeDesignRequest,
    sheet: str = Query("A2", description="图幅：A0~A4"),
):
    """
    图纸清单

    返回各图纸的元数据（编号、名称、图幅、关键参数），
    不含 SVG 内容，便于前端快速构建图纸目录。
    """
    try:
        el, cs, rb = _build(request, sheet)
        return {
            "sheet": sheet,
            "drawings": [
                el.metadata(),
                cs.metadata(),
                rb.metadata(),
            ],
            "count": 3,
            "note": (
                "施工图按 GB/T 14689（图幅）、GB/T 10609.1（标题栏）、"
                "GB/T 4458.4（尺寸标注）绘制。"
                "本套图纸为方案设计阶段，施工图阶段需补充构造详图与配筋计算书。"
            ),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/elevation")
async def get_elevation(
    request: BridgeDesignRequest,
    sheet: str = Query("A2"),
):
    """纵剖面图（桥梁总体布置图）"""
    try:
        # ⚠ 必须走桥型分派
        # ────────────────
        # 初版这里直接写 ElevationDrawing(request)，
        # 导致拱桥/刚构的专用图纸虽然实现了、_build() 也接入了，
        # 但实际出图端点仍返回梁桥图。
        #
        # 症状：拱桥 API 返回 10,743 字符的梁桥图（图号 B-01），
        # 而源码里明明有 ArchElevationDrawing（16,703 字符）。
        d = _elevation_for(request)
        svg = d.render(sheet=sheet)
        meta = d.metadata()
        return Response(
            content=svg,
            media_type="image/svg+xml",
            headers={
                "Content-Disposition": (
                    f'inline; filename="{meta.get("code", "B-01")}-elevation.svg"'),
                "X-Drawing-Code": meta.get("code", "B-01"),
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/cross")
async def get_cross_section(
    request: BridgeDesignRequest,
    sheet: str = Query("A2"),
):
    """横剖面图（标准横断面）"""
    try:
        d = CrossSectionDrawing(request)
        svg = d.render(sheet=sheet)
        return Response(
            content=svg,
            media_type="image/svg+xml",
            headers={
                "Content-Disposition": 'inline; filename="B-02-cross.svg"',
                "X-Drawing-Code": "B-02",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/rebar")
async def get_rebar_drawing(
    request: BridgeDesignRequest,
    sheet: str = Query("A2"),
):
    """配筋图与钢筋表"""
    try:
        d = RebarDrawing(request)
        svg = d.render(sheet=sheet)
        return Response(
            content=svg,
            media_type="image/svg+xml",
            headers={
                "Content-Disposition": 'inline; filename="B-03-rebar.svg"',
                "X-Drawing-Code": "B-03",
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/all")
async def get_all_drawings(
    request: BridgeDesignRequest,
    sheet: str = Query("A2"),
):
    """
    全套图纸

    包含上部结构（B 系列）与下部结构（S 系列）。
    下部结构图纸依赖基础形式：桩基才有 S-02/S-03。
    """
    try:
        from app.services.drafting.substructure_drawings import (
            PierDrawing, PileDrawing, PileCapDrawing,
        )
        from app.models.substructure import FoundationType

        el, cs, rb = _build(request, sheet)

        drawings = [
            {
                "code": "B-01",
                "name": "桥梁总体布置图",
                "category": "上部结构",
                "meta": el.metadata(),
                "svg": el.render(sheet=sheet),
            },
            {
                "code": "B-02",
                "name": "桥梁标准横断面图",
                "category": "上部结构",
                "meta": cs.metadata(),
                "svg": cs.render(sheet=sheet),
            },
            {
                "code": "B-03",
                "name": "主梁配筋图及钢筋表",
                "category": "上部结构",
                "meta": rb.metadata(),
                "svg": rb.render(sheet=sheet),
            },
        ]

        # 下部结构
        try:
            pd = PierDrawing(request)
            drawings.append({
                "code": "S-01",
                "name": "桥墩配筋图",
                "category": "下部结构",
                "meta": pd.metadata(),
                "svg": pd.render(sheet=sheet),
            })
        except Exception as e:
            drawings.append({
                "code": "S-01", "name": "桥墩配筋图",
                "category": "下部结构",
                "error": str(e), "svg": "",
            })

        # 桩基与承台：仅桩基适用
        try:
            pld = PileDrawing(request)
            if pld.is_applicable:
                drawings.append({
                    "code": "S-02",
                    "name": "桩基大样图",
                    "category": "下部结构",
                    "meta": pld.metadata(),
                    "svg": pld.render(sheet=sheet),
                })

                pcd = PileCapDrawing(request)
                drawings.append({
                    "code": "S-03",
                    "name": "承台配筋图",
                    "category": "下部结构",
                    "meta": pcd.metadata(),
                    "svg": pcd.render(sheet=sheet),
                })
        except Exception as e:
            drawings.append({
                "code": "S-02", "name": "桩基大样图",
                "category": "下部结构", "error": str(e), "svg": "",
            })

        return {
            "sheet": sheet,
            "drawings": drawings,
            "count": len(drawings),
            "categories": ["上部结构", "下部结构"],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/dxf")
async def get_drawings_dxf(
    request: BridgeDesignRequest,
    sheet: str = Query("A2"),
    which: str = Query("all", description="all / elevation / cross / rebar / details"),
):
    """
    导出 DXF（AutoCAD 可编辑格式）

    与 SVG/PDF 的区别：
        SVG/PDF 只能看，DXF 能在 AutoCAD 里继续编辑
        （改标注、加详图、套图框），这是施工图交付的实际需求。

    格式：DXF R12 (AC1009)，兼容 AutoCAD 2000 及以上所有版本。
    """
    try:
        from app.services.drafting.dxf import DrawingToDxf
        from app.services.drafting.details import DetailDrawing
        from fastapi.responses import Response
        from urllib.parse import quote

        el, cs, rb = _build(request, sheet)
        dd = DetailDrawing(request)

        # 图幅宽度（mm）
        from app.services.drafting.base import SHEETS
        sheet_w = SHEETS.get(sheet.upper(), SHEETS["A2"]).width
        sheet_h = SHEETS.get(sheet.upper(), SHEETS["A2"]).height

        mapping = {
            "elevation": ("B-01-总体布置图", el.render(sheet=sheet)),
            "cross": ("B-02-标准横断面", cs.render(sheet=sheet)),
            "rebar": ("B-03-配筋图", rb.render(sheet=sheet)),
            "details": ("D-01-构造详图", dd.render_all(sheet=sheet)),
        }

        # 下部结构图纸（可选）
        try:
            from app.services.drafting.substructure_drawings import (
                PierDrawing, PileDrawing, PileCapDrawing,
            )
            mapping["pier"] = ("S-01-桥墩配筋",
                               PierDrawing(request).render(sheet=sheet))
            pld = PileDrawing(request)
            if pld.is_applicable:
                mapping["pile"] = ("S-02-桩基大样",
                                   pld.render(sheet=sheet))
                mapping["pilecap"] = ("S-03-承台配筋",
                                      PileCapDrawing(request).render(sheet=sheet))
        except Exception:
            pass

        # 单张或多张
        targets = list(mapping.keys()) if which == "all" else [which]
        if which != "all" and which not in mapping:
            raise HTTPException(status_code=400, detail=f"未知图纸类型: {which}")

        if len(targets) == 1:
            name, svg = mapping[targets[0]]
            dxf_text = _svg_to_dxf(svg, sheet_w, sheet_h)
            filename = f"{name}.dxf"
            return Response(
                content=dxf_text.encode("utf-8"),
                media_type="application/dxf",
                headers={
                    "Content-Disposition":
                        f"attachment; filename=\"drawing.dxf\"; "
                        f"filename*=UTF-8''{quote(filename)}",
                },
            )

        # 全部：合并为单个 DXF（按图纸纵向堆叠）
        from app.services.drafting.dxf import DxfWriter
        writer = DxfWriter(sheet_w, sheet_h)
        current_y = 0.0

        for key in targets:
            name, svg = mapping[key]
            _append_svg_to_dxf(writer, svg, sheet_w, sheet_h, offset_y=current_y)
            current_y -= (sheet_h + 40.0)  # 每张间隔 40mm

        dxf_text = writer.output()
        project = (request.projectInfo.projectName or "bridge").replace("/", "_")
        ascii_name = "".join(c for c in project if ord(c) < 128).strip() or "bridge"
        utf8_name = f"{project}-施工图.dxf"

        return Response(
            content=dxf_text.encode("utf-8"),
            media_type="application/dxf",
            headers={
                "Content-Disposition":
                    f"attachment; filename=\"{ascii_name}-drawings.dxf\"; "
                    f"filename*=UTF-8''{quote(utf8_name)}",
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")


def _svg_to_dxf(svg: str, width: float, height: float, offset_y: float = 0.0) -> str:
    """把单张 SVG 转为 DXF"""
    from app.services.drafting.dxf import DxfWriter
    w = DxfWriter(width, height)
    _append_svg_to_dxf(w, svg, width, height, offset_y)
    return w.output()


def _append_svg_to_dxf(
    writer, svg: str, width: float, height: float, offset_y: float = 0.0
) -> None:
    """
    把 SVG 的图元追加到已有 DXF writer

    注意坐标：SVG y 向下，DXF y 向上，需翻转并加偏移。
    """
    import re
    import xml.etree.ElementTree as ET

    root = ET.fromstring(svg)

    def fy(y: float) -> float:
        return height - y + offset_y

    def num(v, d=0.0):
        try:
            return float(v)
        except (TypeError, ValueError):
            return d

    for el in root.iter():
        tag = el.tag.split("}")[-1] if "}" in el.tag else el.tag

        if tag == "line":
            writer.line(num(el.get("x1")), fy(num(el.get("y1"))),
                        num(el.get("x2")), fy(num(el.get("y2"))))
        elif tag == "rect":
            x = num(el.get("x"))
            y = fy(num(el.get("y")) + num(el.get("height")))
            writer.rect(x, y, num(el.get("width")), num(el.get("height")))
        elif tag == "circle":
            writer.circle(num(el.get("cx")), fy(num(el.get("cy"))),
                          num(el.get("r")))
        elif tag == "polygon":
            pts = []
            for pair in re.split(r"\s+", el.get("points", "").strip()):
                if not pair:
                    continue
                xy = pair.split(",")
                if len(xy) == 2:
                    pts.append((num(xy[0]), fy(num(xy[1]))))
            if len(pts) >= 2:
                writer.polyline(pts, closed=True)
        elif tag == "text":
            txt = (el.text or "").strip()
            for child in el:
                ctag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                if ctag == "tspan" and child.text:
                    txt += child.text
            if txt:
                anchor = el.get("text-anchor", "start")
                align = {"start": "left", "middle": "center",
                         "end": "right"}.get(anchor, "left")
                writer.text(num(el.get("x")), fy(num(el.get("y"))),
                            txt, num(el.get("font-size"), 2.5),
                            alignment=align)


@router.post("/pdf")
async def get_drawing_set_pdf(
    request: BridgeDesignRequest,
    sheet: str = Query("A2"),
):
    """
    图纸集 PDF（可直接打印交付）

    包含：封面 + 图纸目录 + 三张施工图，共 5 页，A2 横向。

    技术说明：
        用自研的 SVG→PDF 转换器（services/drafting/svg_pdf.py），
        而非 svglib——后者处理含 pattern 填充的 SVG 会卡死
        （实测 15KB 文件超 90 秒未返回），
        自研转换器同样文件仅需 0~33ms。
    """
    try:
        from app.services.drafting.drawing_set import DrawingSetPdf
        from app.services.drafting.substructure_drawings import (
            PierDrawing, PileDrawing, PileCapDrawing,
        )
        from fastapi.responses import Response

        el, cs, rb = _build(request, sheet)
        drawings = [
            {"code": "B-01", "name": "桥梁总体布置图",
             "meta": el.metadata(), "svg": el.render(sheet=sheet)},
            {"code": "B-02", "name": "桥梁标准横断面图",
             "meta": cs.metadata(), "svg": cs.render(sheet=sheet)},
            {"code": "B-03", "name": "主梁配筋图及钢筋表",
             "meta": rb.metadata(), "svg": rb.render(sheet=sheet)},
        ]

        # 下部结构（自动跳过不适用的图）
        try:
            pd = PierDrawing(request)
            drawings.append({
                "code": "S-01", "name": "桥墩配筋图",
                "meta": pd.metadata(), "svg": pd.render(sheet=sheet),
            })
        except Exception:
            pass

        try:
            pld = PileDrawing(request)
            if pld.is_applicable:
                drawings.append({
                    "code": "S-02", "name": "桩基大样图",
                    "meta": pld.metadata(), "svg": pld.render(sheet=sheet),
                })
                pcd = PileCapDrawing(request)
                drawings.append({
                    "code": "S-03", "name": "承台配筋图",
                    "meta": pcd.metadata(), "svg": pcd.render(sheet=sheet),
                })
        except Exception:
            pass

        builder = DrawingSetPdf(request, drawings)
        pdf_bytes = builder.build()

        # 文件名处理
        #
        # HTTP 头只能用 latin-1 编码，中文文件名会抛
        # UnicodeEncodeError（实测：filename="xxx-施工图.pdf" 直接 500）。
        #
        # 按 RFC 5987 用 filename*=UTF-8''<percent-encoded> 传递中文名，
        # 同时提供 ASCII 的 filename 作为旧客户端回退。
        from urllib.parse import quote

        project = (request.projectInfo.projectName or "bridge").replace("/", "_")
        # ASCII 回退名（去掉非 ASCII 字符）
        ascii_name = "".join(
            c for c in project if ord(c) < 128
        ).strip() or "bridge"
        ascii_filename = f"{ascii_name}-drawings.pdf"
        utf8_filename = f"{project}-施工图.pdf"

        disposition = (
            f"attachment; filename=\"{ascii_filename}\"; "
            f"filename*=UTF-8''{quote(utf8_filename)}"
        )

        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": disposition,
                "X-Page-Count": str(2 + len(drawings)),
            },
        )
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"{type(e).__name__}: {e}")
