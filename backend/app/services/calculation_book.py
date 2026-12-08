"""
设计计算书生成

与设计报告的区别
────────────────
报告（ReportService.generate_html）面向汇报：突出结论与关键指标，便于阅读。
计算书（本模块）面向审查：逐项列出依据、公式、代入值与结果，便于复核。

计算书假定读者需要独立验证每一个数字，因此：
    · 保留全部中间量与符号定义
    · 逐条标注规范条文号
    · 给出参数取值来源
    · 不做结论性简化
    · 附校核清单，便于审查人逐项打勾

结构依据《公路工程设计文件编制办法》与常见设计院计算书格式。
"""

from datetime import datetime
from typing import Any, Dict, List

from app.models.bridge import BridgeDesignRequest
from app.data.standards.parameters import (
    CONCRETE_STRENGTH, REBAR_STRENGTH, VEHICLE_LOAD,
    LANE_REDUCTION_FACTOR, CRACK_WIDTH_LIMIT, COVER_THICKNESS,
)
from app.services.reliability.bridge_reliability import (
    TARGET_BETA, TARGET_BETA_SERVICEABILITY,
)
from app.services.lifecycle import (
    INSPECTION_RATE, MAINTENANCE_RATE, OVERHAUL_RATE, DEMOLITION_RATE,
    FAILURE_COST_RATIO, TRAFFIC_DELAY_COST,
)


class CalculationBookService:
    """
    设计计算书生成服务

    输出自包含的 HTML，可直接打印为 PDF 归档。
    """

    def __init__(self, request: BridgeDesignRequest, results: Dict[str, Any]):
        self.req = request
        self.r = results
        self.b = request.basicParams
        self.m = request.materialParams
        self.l = request.loadParams
        self.d = request.designRequirements

    # ── 工具方法 ────────────────────────────────────────────

    @staticmethod
    def _tbl(headers: List[str], rows: List[List[str]], widths: List[str] = None) -> str:
        """生成表格"""
        w = widths or [""] * len(headers)
        th = "".join(
            f"<th style='width:{w[i]}'>{h}</th>" if w[i] else f"<th>{h}</th>"
            for i, h in enumerate(headers)
        )
        tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
        return f"<table><tr>{th}</tr>{tr}</table>"

    @staticmethod
    def _num(v: Any, digits: int = 2, unit: str = "") -> str:
        """格式化数值"""
        if v is None or v == "" or v == "—":
            return "—"
        try:
            return f"{float(v):,.{digits}f}{(' ' + unit) if unit else ''}"
        except (TypeError, ValueError):
            return str(v)

    def _check(self, ok: bool) -> str:
        return "<span class='pass'>✓ 满足</span>" if ok else "<span class='fail'>✗ 不满足</span>"

    def _sub_title(self, text: str) -> str:
        return f"<p class='sub-title'>{text}</p>"

    # ── 主入口 ──────────────────────────────────────────────

    def generate(self) -> str:
        p = self.req.projectInfo
        now = datetime.now().strftime("%Y-%m-%d")

        return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{p.projectName} 设计计算书</title>
<style>
  @page {{ size: A4; margin: 22mm 18mm; }}
  body {{ font-family: "SimSun", "Microsoft YaHei", serif; color: #1a1a2e;
         line-height: 1.75; font-size: 13px; max-width: 900px; margin: 0 auto; padding: 20px; }}
  h1 {{ text-align: center; font-size: 24px; letter-spacing: 2px; margin-bottom: 4px; }}
  .cover-meta {{ text-align: center; color: #555; font-size: 12px; margin-bottom: 28px;
                 padding-bottom: 16px; border-bottom: 2px solid #1890ff; }}
  h2 {{ font-size: 17px; color: #0d47a1; border-left: 4px solid #1890ff;
        padding-left: 10px; margin-top: 30px; margin-bottom: 12px; }}
  h3 {{ font-size: 14px; color: #333; margin-top: 20px; margin-bottom: 8px; }}
  h4 {{ font-size: 13px; color: #555; margin-top: 14px; margin-bottom: 6px; font-weight: 600; }}
  table {{ width: 100%; border-collapse: collapse; margin: 10px 0 16px; font-size: 12.5px; }}
  th, td {{ border: 1px solid #ccd; padding: 6px 9px; text-align: left; vertical-align: top; }}
  th {{ background: #eef5ff; font-weight: 600; color: #0d47a1; }}
  .formula {{ font-family: Consolas, "Courier New", monospace; background: #f7f9fc;
              padding: 8px 12px; border-left: 3px solid #91caff; margin: 8px 0;
              font-size: 12.5px; white-space: pre-wrap; }}
  .param {{ font-family: Consolas, monospace; }}
  .pass {{ color: #237804; font-weight: 600; }}
  .fail {{ color: #cf1322; font-weight: 600; }}
  .warn {{ color: #d46b08; font-weight: 600; }}
  .note {{ font-size: 11.5px; color: #777; margin: 6px 0 14px; padding-left: 10px;
           border-left: 2px solid #e0e0e0; }}
  .sub-title {{ font-size: 12px; color: #666; margin: 4px 0 10px; }}
  .box {{ background: #f7faff; border: 1px solid #cfe3ff; border-radius: 4px;
          padding: 12px 16px; margin: 12px 0; }}
  .toc {{ background: #fafafa; border: 1px solid #e8e8e8; padding: 14px 22px; margin: 20px 0; }}
  .toc ol {{ margin: 0; padding-left: 20px; }}
  .toc li {{ font-size: 12.5px; line-height: 2; }}
  .footer {{ margin-top: 40px; padding-top: 14px; border-top: 1px solid #ddd;
             text-align: center; color: #999; font-size: 11.5px; }}
  .checklist td:first-child {{ width: 60%; }}
  @media print {{ .no-print {{ display: none; }} body {{ padding: 0; }} }}
</style>
</head>
<body>

<h1>桥梁设计计算书</h1>
<div class="cover-meta">
  {p.projectName}<br>
  {p.location} &nbsp;|&nbsp; {p.designCompany or "设计单位未填写"}<br>
  编制日期：{now}
</div>

<div class="toc">
  <b>目　录</b>
  <ol>
    <li>设计依据与基本资料</li>
    <li>结构尺寸与材料参数</li>
    <li>荷载及其组合</li>
    <li>荷载横向分布计算</li>
    <li>承载能力极限状态验算</li>
    <li>正常使用极限状态验算</li>
    <li>抗风设计验算</li>
    <li>抗震设计验算</li>
    <li>施工阶段受力分析</li>
    <li>结构可靠度分析</li>
    <li>全寿命周期成本分析</li>
    <li>计算结论与校核清单</li>
  </ol>
</div>

{self._sec_basic()}
{self._sec_geometry()}
{self._sec_loads()}
{self._sec_transverse()}
{self._sec_ultimate()}
{self._sec_serviceability()}
{self._sec_wind()}
{self._sec_seismic()}
{self._sec_construction()}
{self._sec_substructure()}
{self._sec_reliability()}
{self._sec_lifecycle()}
{self._sec_conclusion()}

<div class="footer">
  本计算书由 AI 桥梁智能设计助手自动生成<br>
  计算模型为简化杆系模型，详细设计应采用有限元分析并考虑施工阶段影响<br>
  生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
</div>

</body>
</html>"""

    # ── 1. 设计依据 ─────────────────────────────────────────

    def _sec_basic(self) -> str:
        p = self.req.projectInfo
        d = self.d
        codes = {
            "JTG_D60": "JTG D60-2015　公路桥涵设计通用规范",
            "JTG_3362": "JTG 3362-2018　公路钢筋混凝土及预应力混凝土桥涵设计规范",
            "JTG_3360": "JTG/T 3360-01-2018　公路桥梁抗风设计规范",
            "JTG_2231": "JTG/T 2231-01-2020　公路桥梁抗震设计规范",
            "JTG_2120": "JTG 2120-2020　公路工程结构可靠性设计统一标准",
        }
        used = [codes.get(c, c) for c in (d.designCodes or [])]
        used.append("GB 50153-2008　工程结构可靠性设计统一标准")

        rows = [
            ["项目名称", p.projectName or "—"],
            ["项目位置", p.location or "—"],
            ["设计单位", p.designCompany or "—"],
            ["设计使用年限", f"{d.designLife} 年"],
            ["结构安全等级", f"{d.safetyGrade} 级"],
            ["环境类别", f"{d.environmentCategory} 类"],
        ]
        return f"""
<h2>一、设计依据与基本资料</h2>
<h3>1.1 工程概况</h3>
{self._tbl(["项目", "内容"], rows, ["30%", "70%"])}

<h3>1.2 采用规范</h3>
<ul style="font-size:12.5px;line-height:2">
{"".join(f"<li>{c}</li>" for c in used)}
</ul>
<div class="note">
  符号约定：M 为弯矩（kN·m），V 为剪力（kN），σ 为应力（MPa），
  f 为强度设计值（MPa），下标 k 表示标准值，d 表示设计值。
</div>
"""

    # ── 2. 结构尺寸与材料 ───────────────────────────────────

    def _sec_geometry(self) -> str:
        b, m = self.b, self.m
        grade = m.mainGirderConcrete or "C50"
        conc = CONCRETE_STRENGTH.get(grade, CONCRETE_STRENGTH["C50"])
        rebar = REBAR_STRENGTH.get(m.rebarGrade or "HRB400", REBAR_STRENGTH["HRB400"])

        static = self.r.get("staticAnalysis", {})
        sm = static.get("summary", {})
        cap = self.r.get("capacityCheck", {})
        csm = cap.get("summary", {})

        span_desc = (
            b.customSpans if b.spanType == "custom" and b.customSpans
            else (f"{b.spanCount} × {b.totalLength / b.spanCount:.1f} m"
                  if b.spanType == "multi" and b.spanCount
                  else f"{b.totalLength or '—'} m（单跨）")
        )
        btype_map = {
            "SIMPLY_SUPPORTED": "简支梁桥", "CONTINUOUS": "连续梁桥",
            "RIGID_FRAME": "刚构桥", "CABLE_STAYED": "斜拉桥",
            "SUSPENSION": "悬索桥", "ARCH": "拱桥",
        }
        gtype_map = {
            "T_BEAM": "T 梁", "I_BEAM": "工字梁",
            "BOX_SINGLE": "单箱单室", "BOX_DOUBLE": "单箱双室",
            "BOX_TRIPLE": "单箱三室", "STEEL_TRUSS": "钢桁架",
        }

        geom_rows = [
            ["桥梁类型", btype_map.get((b.bridgeType or [""])[0], "—")],
            ["跨径布置", span_desc],
            ["桥面宽度", f"{self._num(b.deckWidth, 2, 'm')}"],
            ["主梁梁型", gtype_map.get(b.girderType or "", "—")],
            ["梁高", f"{self._num(b.girderHeight, 3, 'm')}"],
            ["车道数", f"{b.laneCount or '—'} 道"],
            ["单侧人行道宽", f"{self._num(b.sidewalkWidth, 2, 'm')}"],
            ["主梁截面面积", f"{self._num(sm.get('sectionArea'), 3, 'm²')}"],
            ["主梁片数", f"{sm.get('girderCount', '—')} 片"],
        ]

        mat_rows = [
            ["主梁混凝土", f"{grade}",
             f"f_c={conc['fc']} MPa，f_t={conc['ft']} MPa",
             f"f_ck={conc['fck']} MPa，E_c={conc['Ec']} MPa"],
            ["普通钢筋", m.rebarGrade,
             f"f_y={rebar['fy']} MPa", f"f_yk={rebar['fyk']} MPa，E_s={rebar['Es']} MPa"],
            ["桥面铺装", f"{'沥青混凝土' if m.pavementType == 'asphalt' else '水泥混凝土'}",
             f"{self._num(m.pavementThickness, 1, 'cm')}", "—"],
            ["预应力", "使用" if m.usePrestress else "不使用",
             m.prestressGrade or "—", "—"],
            ["保护层", f"{COVER_THICKNESS.get(self.d.environmentCategory or 'I', 25)} mm",
             "按环境类别取值", "—"],
        ]

        return f"""
<h2>二、结构尺寸与材料参数</h2>
<h3>2.1 结构尺寸</h3>
{self._tbl(["项目", "取值"], geom_rows, ["35%", "65%"])}

<h3>2.2 材料参数</h3>
{self._tbl(
    ["材料", "等级/规格", "设计值", "标准值"],
    mat_rows, ["18%", "22%", "30%", "30%"]
)}
<div class="note">
  混凝土强度设计值依据 JTG 3362-2018 表 4.1.4，
  钢筋强度设计值依据表 4.2.2-1。可靠性分析中采用标准值（f_ck、f_yk）作为均值。
</div>
"""

    # ── 3. 荷载与组合 ───────────────────────────────────────

    def _sec_loads(self) -> str:
        l, b = self.l, self.b
        static = self.r.get("staticAnalysis", {})
        sm = static.get("summary", {})

        load_map = {
            "HIGHWAY_I": "公路-Ⅰ级", "HIGHWAY_II": "公路-Ⅱ级",
            "URBAN_A": "城-A 级", "URBAN_B": "城-B 级",
        }
        grade = l.vehicleLoadGrade or "HIGHWAY_I"
        veh = VEHICLE_LOAD.get(grade, VEHICLE_LOAD["HIGHWAY_I"])
        lane = b.laneCount or 2
        reduction = LANE_REDUCTION_FACTOR.get(min(lane, 6), 0.52)

        # 恒载明细
        dead_rows = []
        for it in static.get("deadLoad", []):
            dead_rows.append([
                it.get("location", "—"),
                self._num(it.get("moment"), 1),
                self._num(it.get("shear"), 1),
            ])

        live_rows = []
        for it in static.get("liveLoad", []):
            live_rows.append([
                it.get("location", "—"),
                self._num(it.get("moment"), 1),
                self._num(it.get("shear"), 1),
            ])

        temp_rows = []
        for it in static.get("temperature", []):
            temp_rows.append([
                it.get("location", "—"),
                self._num(it.get("moment"), 1),
                self._num(it.get("shear"), 1),
                self._num(it.get("axial"), 1),
            ])

        comb_rows = []
        for it in static.get("combinationSingle") or static.get("combination", []):
            comb_rows.append([
                it.get("location", "—"),
                self._num(it.get("moment"), 1),
                self._num(it.get("shear"), 1),
            ])

        return f"""
<h2>三、荷载及其组合</h2>

<h3>3.1 汽车荷载</h3>
{self._tbl(
    ["项目", "取值", "依据"],
    [
        ["荷载等级", load_map.get(grade, grade), "JTG D60-2015 §4.3.1"],
        ["车道均布荷载 q_k", f"{veh['qk']} kN/m", "同上"],
        ["车道集中荷载 P_k", f"{veh['Pk']} kN", "同上"],
        ["车道数", f"{lane} 道", "设计参数"],
        ["多车道横向折减系数", f"{reduction}", f"JTG D60-2015 表 4.3.1-4（{lane} 车道）"],
        ["冲击系数 μ", "按跨径计算", "JTG D60-2015 §4.3.2"],
    ],
    ["32%", "30%", "38%"]
)}

<h3>3.2 恒载效应</h3>
{self._t_div(dead_rows)}

<h3>3.3 活载效应（全桥）</h3>
{self._t_div(live_rows)}

<h3>3.4 温度效应</h3>
{self._t_t(temp_rows)}

<h3>3.5 荷载组合</h3>
<div class="formula">承载能力极限状态基本组合：
S_d = γ₀ · (γ_G · S_G + γ_Q · S_Q + γ_T · S_T)
    = γ₀ · (1.2 · S_G + 1.4 · S_Q + 1.4 · S_T)

正常使用极限状态短期组合：
S_s = S_G + 0.7 · S_Q + 1.0 · S_T</div>
<p class="sub-title">组合结果（按单梁口径，用于承载力验算）</p>
{self._t_div(comb_rows)}
<div class="note">
  γ₀ 为结构重要性系数：一级 1.1、二级 1.0、三级 0.9。
  本桥安全等级 {self.d.safetyGrade} 级，故 γ₀ = {self._importance()}。
  恒载集度 {self._num(sm.get('deadLoadIntensity'), 1, 'kN/m')}。
</div>
"""

    def _importance(self) -> str:
        return {1: "1.1", 2: "1.0", 3: "0.9"}.get(self.d.safetyGrade or 2, "1.0")

    def _t_div(self, rows: List[List[str]]) -> str:
        if not rows:
            return "<p class='note'>无数据</p>"
        return self._tbl(["位置", "弯矩 M (kN·m)", "剪力 V (kN)"], rows, ["30%", "35%", "35%"])

    def _t_t(self, rows: List[List[str]]) -> str:
        if not rows:
            return "<p class='note'>无数据</p>"
        return self._tbl(
            ["位置", "弯矩 M (kN·m)", "剪力 V (kN)", "轴力 N (kN)"],
            rows, ["25%", "25%", "25%", "25%"],
        )

    # ── 4. 横向分布 ─────────────────────────────────────────

    def _sec_transverse(self) -> str:
        static = self.r.get("staticAnalysis", {})
        td = static.get("transverseDistribution", {})
        if not td or td.get("girderCount", 1) <= 1:
            return """
<h2>四、荷载横向分布计算</h2>
<p class="note">本桥为整体箱梁，荷载由全截面共同承担，无需进行梁间横向分配，
取横向分布系数 η = 1.0。</p>
"""

        coefs = td.get("coefficients", [])
        coef_rows = [[f"{i+1} 号梁", f"{c:.4f}"] for i, c in enumerate(coefs)]

        override = ""
        if td.get("manuallyOverridden"):
            override = f"""
<div class="box">
  <b class="warn">本计算采用手动指定的横向分布系数</b><br>
  <span style="font-size:12px">
  程序自动计算值：跨中 η_M = {td.get('computedEtaMoment', '—')}，
  支点 η_V = {td.get('computedEtaShear', '—')}。<br>
  手动指定值：跨中 η_M = {td.get('maxCoefficient', '—')}，
  支点 η_V = {td.get('supportMaxCoefficient', '—')}。<br>
  见 2.2 节参数表的 transverseEtaMoment / transverseEtaShear 字段。
  </span>
</div>"""

        return f"""
<h2>四、荷载横向分布计算</h2>

<h3>4.1 计算方法</h3>
{self._tbl(
    ["项目", "内容"],
    [
        ["采用方法", td.get("method", "—")],
        ["主梁片数", f"{td.get('girderCount', '—')} 片"],
        ["主梁间距", f"{td.get('spacing', '—')} m"],
        ["支点截面方法", td.get("supportMethod", "—")],
    ],
    ["32%", "68%"]
)}

<h3>4.2 各梁分配系数（跨中）</h3>
{self._tbl(["主梁编号", "横向分布系数 η"], coef_rows, ["50%", "50%"])}

<h3>4.3 控制梁与内力分配</h3>
<div class="formula">跨中弯矩：M_单梁 = M_全桥 × η_M = M_全桥 × {td.get('maxCoefficient', '—')}
支点剪力：V_单梁 = V_全桥 × η_V = V_全桥 × {td.get('supportMaxCoefficient', '—')}
恒载与温度效应：按 {td.get('girderCount', '—')} 片梁均分（对称荷载）</div>
<p>
控制梁为 <b>{td.get('maxGirderIndex', '—')} 号梁</b>
（η 最大者），承载能力验算按该梁进行。
</p>
{override}
<div class="note">
  {td.get('note', '')}
  横向分布系数计算方法依据：
  杠杆原理法（支点截面、铰接板梁）、
  偏心压力法（宽跨比 ≤ 0.5 的刚接梁桥，JTG D60-2015 §4.3.1）、
  刚接板梁法（宽跨比较大时考虑横隔板变形）。
</div>
"""

    # ── 5. 承载能力极限状态 ─────────────────────────────────

    def _sec_ultimate(self) -> str:
        cap = self.r.get("capacityCheck", {})
        csm = cap.get("summary", {})
        m = self.m

        grade = m.mainGirderConcrete or "C50"
        conc = CONCRETE_STRENGTH.get(grade, CONCRETE_STRENGTH["C50"])
        rebar = REBAR_STRENGTH.get(m.rebarGrade or "HRB400", REBAR_STRENGTH["HRB400"])

        # 抗弯
        # 注意：配筋面积在 summary.rebarArea 中（所有验算共用同一配筋），
        # 不在 flexure[0] 项里，需从 summary 取
        rebar_area = csm.get("rebarArea")
        flex_rows = []
        for it in cap.get("flexure", []):
            flex_rows.append([
                f"{self._num(rebar_area, 0)}",
                self._num(it.get("demand"), 1),
                self._num(it.get("capacity"), 1),
                f"{it.get('ratio', 0):.3f}",
                self._check(it.get("passed", False)),
            ])

        # 抗剪
        shear_rows = []
        for it in cap.get("shear", []):
            shear_rows.append([
                f"{self._num(it.get('webWidth'), 0)}",
                f"{it.get('girderCount', 1)}",
                self._num(it.get("demand"), 1),
                self._num(it.get("capacity"), 1),
                f"{it.get('ratio', 0):.3f}",
                self._check(it.get("passed", False)),
            ])

        return f"""
<h2>五、承载能力极限状态验算</h2>

<h3>5.1 正截面抗弯承载力</h3>
<div class="formula">依据：JTG 3362-2018 §5.2.2
基本方程：
  f_sd · A_s = f_cd · b · x
  M_u = f_cd · b · x · (h₀ - x/2)
其中：f_cd = {conc['fc']} MPa，f_sd = {rebar['fy']} MPa
      h₀ = h - a_s（有效高度）
界限条件：x ≤ ξ_b · h₀，ξ_b = 0.53</div>
{self._tbl(
    ["配筋面积 A_s (mm²)", "设计弯矩 M_d (kN·m)", "抗弯承载力 M_u (kN·m)",
     "利用率 M_d/M_u", "结论"],
    flex_rows, ["18%", "22%", "22%", "18%", "20%"]
)}
<p class="note">
  配筋面积按 M_u = 1.1 · M_d（预留 10% 抗力余量）反算，
  即满足设计弯矩并留有合理裕度。
  配筋率 {self._num(csm.get('rebarRatio'), 3)}%。
</p>

<h3>5.2 斜截面抗剪承载力</h3>
<div class="formula">依据：JTG 3362-2018 §5.2.7
V_R = V_c + V_s
  V_c = 0.7 · f_t · b_w · h₀                （混凝土项）
  V_s = f_yv · (A_sv / s) · c               （箍筋项）
其中：f_t = {conc['ft']} MPa，c 为斜裂缝水平投影长度（取 0.9h₀）
      A_sv/s 为配箍率，按剪应力水平分档取值</div>
{self._tbl(
    ["单片腹板宽 (mm)", "梁数", "设计剪力 V_d (kN)", "抗剪承载力 V_R (kN)",
     "利用率", "结论"],
    shear_rows, ["18%", "10%", "20%", "20%", "14%", "18%"]
)}
<p class="note">
  多梁式桥的抗剪验算按单梁进行：剪力先按横向分布系数分配至单梁，
  单梁抗力与单梁剪力比较。若直接用全桥剪力与全桥腹板宽度比较，
  会使抗力虚高 N 倍（N 为梁数），导致不安全的结论。
</p>
"""

    # ── 6. 正常使用极限状态 ─────────────────────────────────

    def _sec_serviceability(self) -> str:
        cap = self.r.get("capacityCheck", {})
        conc = CONCRETE_STRENGTH.get(
            self.m.mainGirderConcrete or "C50", CONCRETE_STRENGTH["C50"]
        )
        env = self.d.environmentCategory or "I"
        limit = CRACK_WIDTH_LIMIT.get(env, 0.20)

        crack_rows = []
        for it in cap.get("crack", []):
            crack_rows.append([
                self._num(it.get("demand"), 4),
                self._num(it.get("capacity"), 2),
                f"{it.get('ratio', 0):.3f}",
                self._check(it.get("passed", False)),
            ])

        defl_rows = []
        for it in cap.get("deflection", []):
            defl_rows.append([
                self._num(it.get("demand"), 2),
                self._num(it.get("capacity"), 2),
                f"{it.get('ratio', 0):.3f}",
                self._check(it.get("passed", False)),
            ])

        return f"""
<h2>六、正常使用极限状态验算</h2>

<h3>6.1 裂缝宽度</h3>
<div class="formula">依据：JTG 3362-2018 §6.4.3
W_max = C₁ · C₂ · C₃ · (σ_ss / E_s) · (30 + d) / (0.28 + 10·ρ_te)
其中：σ_ss = M_s / (0.87 · h₀ · A_s)    （受拉钢筋应力）
      ρ_te 为按有效受拉混凝土截面计算的配筋率
      E_s = 2.0×10⁵ MPa
裂缝宽度限值：环境类别 {env} 类，[W] = {limit} mm</div>
{self._tbl(
    ["最大裂缝 W_max (mm)", "限值 [W] (mm)", "利用率", "结论"],
    crack_rows, ["28%", "26%", "22%", "24%"]
)}

<h3>6.2 挠度</h3>
<div class="formula">依据：JTG 3362-2018 §6.5.3
δ = 5 · M_s · L² / (48 · B_s) · θ
其中：B_s = 0.85 · E_c · I₀    （短期刚度，考虑开裂折减）
      θ = 2.0                  （长期增长系数，考虑徐变收缩）
      E_c = {conc['Ec']} MPa
挠度限值：L/600</div>
{self._tbl(
    ["长期挠度 δ (mm)", "限值 L/600 (mm)", "利用率", "结论"],
    defl_rows, ["28%", "26%", "22%", "24%"]
)}
"""

    # ── 7. 抗风 ─────────────────────────────────────────────

    def _sec_wind(self) -> str:
        wind = self.r.get("windAnalysis", {})
        if not wind:
            return ""
        sw = wind.get("staticWind", {})
        fl = wind.get("flutter", {})
        vt = wind.get("vortex", {})
        bf = wind.get("buffeting", {})

        rows = []
        if sw:
            rows.append([
                "静力抗风",
                f"V_d = {sw.get('designWindSpeed', '—')} m/s",
                f"阻力 {self._num(sw.get('dragForce'), 1)} kN<br>"
                f"升力 {self._num(sw.get('liftForce'), 1)} kN",
                self._check(sw.get("passed", True)),
            ])
        if fl:
            rows.append([
                "颤振稳定性",
                "V_cr = η·b·ω_θ·√[(1-(ω_h/ω_θ)²)·μ_r]",
                f"V_cr = {self._num(fl.get('criticalWindSpeed'), 1)} m/s<br>"
                f"安全系数 {self._num(fl.get('safetyFactor'), 2)}",
                self._check(fl.get("passed", True)),
            ])
        if vt:
            rows.append([
                "涡激共振",
                "V_cr = f·D/St",
                f"共振风速 {', '.join(f'{v:.1f}' for v in (vt.get('vortexWindSpeed') or []))} m/s<br>"
                f"振幅 {', '.join(f'{a*1000:.2f}' for a in (vt.get('amplitude') or []))} mm",
                self._check(vt.get("passed", True)),
            ])
        if bf:
            rows.append([
                "抖振响应",
                "按准定常理论与脉动风谱计算",
                f"峰值位移 {self._num((bf.get('peakDisplacement') or 0) * 1000, 2)} mm<br>"
                f"限值 {self._num((bf.get('limit') or 0) * 1000, 1)} mm",
                self._check(bf.get("passed", True)),
            ])

        return f"""
<h2>七、抗风设计验算</h2>
<div class="formula">依据：JTG/T 3360-01-2018
设计基准风速：V_d = {self.l.basicWindSpeed or '—'} m/s（地貌 {self.l.terrainCategory} 类）
颤振临界风速按 Selberg 公式估算：
  V_cr = η · b · ω_θ · √[(1 - (ω_h/ω_θ)²) · μ_r]
其中 μ_r 为折减质量比，b 为半桥宽，ω_θ/ω_h 为扭转/竖弯圆频率</div>
{self._tbl(["验算项目", "计算方法", "结果", "结论"], rows, ["16%", "34%", "32%", "18%"])}
<div class="note">
  抗风验算采用简化气动模型，颤振临界风速为大跨桥梁的关键控制因素。
  初步设计阶段可用本方法筛选断面形式；施工图阶段应进行风洞试验验证。
</div>
"""

    # ── 8. 抗震 ─────────────────────────────────────────────

    def _sec_seismic(self) -> str:
        seis = self.r.get("seismicAnalysis", {})
        if not seis:
            return ""
        rs = seis.get("responseSpectrum", {})
        dc = seis.get("dynamicCharacteristics", {})
        th = seis.get("timeHistory", {})

        rows = []
        if rs:
            rows.append([
                "反应谱法",
                f"T = {rs.get('period', '—')} s，α = {rs.get('seismicCoeff', '—')}",
                f"位移 {self._num(rs.get('maxDisplacement'), 2)} mm<br>"
                f"地震力 {self._num(rs.get('maxForce'), 0)} kN",
                self._check(rs.get("passed", True)),
            ])
        if th:
            rows.append([
                "时程分析",
                f"{th.get('motionsUsed', '—')} 组地震波，Newmark-β 积分",
                f"包络位移 {self._num(th.get('maxDisplacement'), 2)} mm<br>"
                f"限值 {self._num(th.get('displacementLimit'), 2)} mm",
                self._check(th.get("passed", True)),
            ])

        mode_rows = []
        for m in (dc.get("modes") or [])[:5]:
            mode_rows.append([
                str(m.get("mode", "—")),
                self._num(m.get("frequency"), 4),
                self._num(m.get("period"), 4),
                f"{(m.get('participationRatio') or 0) * 100:.1f}%",
                m.get("description", "—"),
            ])

        return f"""
<h2>八、抗震设计验算</h2>
<div class="formula">依据：JTG/T 2231-01-2020
设防烈度 {self.l.seismicIntensity} 度，场地类别 {self.l.siteCategory} 类，
设计地震分组 {self.l.seismicGroup} 组。
水平地震影响系数：
  T < 0.1 s：      α = (0.45 + 5.5T) · α_max
  0.1 ≤ T ≤ T_g：  α = α_max
  T_g < T ≤ 10T_g：α = α_max · (T_g/T)^0.9
其中 α_max = 2.25 · C_i · C_s · A</div>

<h3>8.1 地震响应</h3>
{self._tbl(["分析方法", "参数", "结果", "结论"], rows, ["16%", "30%", "36%", "18%"])}

<h3>8.2 结构动力特性</h3>
{self._tbl(
    ["阶次", "频率 (Hz)", "周期 (s)", "质量参与系数", "振型描述"],
    mode_rows, ["10%", "18%", "18%", "20%", "34%"]
)}
<div class="note">
  时程分析按规范要求采用 3 组地震波（含人工模拟波），
  各波按结构基本周期 T1 处谱值缩放至设计谱。
</div>
"""

    # ── 9. 施工阶段受力 ─────────────────────────────────────

    def _sec_construction(self) -> str:
        """
        施工阶段受力分析章节

        包含三部分：
            9.1 施工阶段内力（分阶段求解 + 体系转换）
            9.2 徐变收缩时变效应（长期挠度）
            9.3 预应力张拉与损失
        """
        cs = self.r.get("constructionStages", {})
        if not cs or not cs.get("stages"):
            return ""

        stages = cs["stages"]
        s = cs.get("summary", {})

        # ── 阶段表 ──
        stage_rows = []
        for st in stages:
            stage_rows.append([
                st["name"],
                f"{st['progress']:.0f}%",
                f"{st['supportMoment']:,.0f}",
                f"{st['maxMoment']:,.0f}",
                f"{st['minMoment']:,.0f}",
                f"{st['maxDeflection']:.2f}",
            ])

        ctrl = s.get("controlStage", "—")
        ratio = (s.get("maxStageMoment", 0) / s["finalMoment"]) if s.get("finalMoment") else 0

        # ── 徐变收缩 ──
        creep_html = ""
        cr = cs.get("creep")
        if cr:
            cp = cr["params"]
            csm = cr["summary"]
            contrib_rows = []
            for k in cr["contributions"][:8]:
                contrib_rows.append([
                    f"{k['loadTime']:.0f}",
                    f"{k['ratio']:.3f}",
                    f"{k['creepMultiplier']:.3f}",
                    f"{k['totalMultiplier']:.3f}",
                ])

            lt = cs.get("longTermDeflection")
            lt_html = ""
            if lt:
                lt_html = f"""
<div class="box">
  <b>长期挠度预测：</b>
  施工阶段最大瞬时挠度 {lt['instant']:.2f} mm，
  按徐变系数 φ={csm['phiInfinity']:.3f} 计，
  长期挠度约 <b>{lt['longTerm']:.2f} mm</b>（{lt['growthFactor']:.2f} 倍）。<br>
  <span style="font-size:12px;color:#888">
  预拱度应按长期挠度设置，而非瞬时挠度。
  若按瞬时挠度设预拱度，成桥后将出现明显的下挠。
  </span>
</div>"""

            creep_html = f"""
<h3>9.2 徐变收缩时变效应</h3>
<div class="formula">依据：JTG 3362-2018 附录 F（CEB-FIP MC90 框架）
徐变系数：φ(t,t₀) = φ₀ · β_c(t-t₀)
  φ₀ = φ_RH · β(f_cm) · β(t₀)
  φ_RH = 1 + (1 - RH/100)/(0.1·∛h₀)
  β(f_cm) = 5.3/√(f_cm/f_cm0)，β(t₀) = 1/(0.1 + t₀^0.2)
  β_c(Δt) = [Δt/(β_H + Δt)]^0.3

收缩应变：ε_sh(t,t_s) = ε_sh,∞ · β_s(t-t_s)
有效模量：E_eff = E_c / (1 + χ·φ)，χ = {0.85}</div>

{self._tbl(
    ["参数", "取值", "说明"],
    [
        ["28 天平均抗压强度 f_cm", f"{cp['f_cm']} MPa", "f_ck + 8（EC2 关系）"],
        ["名义厚度 h₀", f"{cp['h0']} mm", f"按壁厚 {cp['wallThickness']:.0f} mm"],
        ["相对湿度 RH", f"{cp['humidity']}%", "按环境类别"],
        ["加载龄期 t₀", f"{cp['t0']} d", "按施工进度"],
        ["徐变系数终值 φ(∞)", f"{csm['phiInfinity']:.3f}", "—"],
        ["收缩应变终值 ε_sh,∞", f"{csm['shrinkInfinityMicro']:.1f} με", "负值表示收缩"],
    ],
    ["34%", "24%", "42%"]
)}

<p class="sub-title">各施工阶段荷载的徐变贡献</p>
{self._tbl(
    ["加载时刻 (d)", "荷载比例", "徐变倍数 φ", "总倍数 1+φ"],
    contrib_rows, ["25%", "25%", "25%", "25%"]
)}
<p class="note">
  早期加载的荷载经历更长的徐变发展，贡献更大。
  这正是分阶段计算徐变的原因——不能简单地用「总荷载 × 总徐变系数」。
</p>

{lt_html}
"""

        # ── 预应力 ──
        prestress_html = ""
        ps = cs.get("prestress")
        # 索支承结构返回 notApplicable（预应力筋模型不适用），无 summary
        if ps and ps.get("notApplicable"):
            prestress_html = f"""
            <p class="note">
              <b>本节不适用：</b>{ps.get('reason', '')}
            </p>
            <p class="note">{ps.get('note', '')}</p>
            """
        elif ps:
            psm = ps["summary"]
            loss_rows = []
            for t in ps["tendons"][:3]:
                for l in t["losses"]:
                    loss_rows.append([
                        t["name"],
                        l["name"],
                        f"{l['value']:.1f}",
                        f"{l['value'] / t['conStress'] * 100:.2f}%",
                        l["formula"],
                    ])
                # 每束只显示一次（避免表格过长）
                break

            all_loss_rows = []
            for l in ps["tendons"][0]["losses"]:
                all_loss_rows.append([
                    l["name"],
                    f"{l['value']:.1f}",
                    f"{l['value'] / ps['tendons'][0]['conStress'] * 100:.2f}%",
                    l["formula"],
                    l["note"],
                ])

            eq = ps["equivalentLoad"]
            db = ps["designBasis"]

            prestress_html = f"""
<h3>9.3 预应力张拉与损失</h3>
<div class="formula">依据：JTG 3362-2018 §6.1、§6.2
张拉控制应力：σ_con ≤ 0.75 f_pk（钢绞线）
预应力损失（六项）：
  σ_l1 = E_p·Δl/l                    锚具变形与回缩
  σ_l2 = σ_con(1 - e^-(μθ+kx))       管道摩擦
  σ_l4 = α_EP·σ_pc                   混凝土弹性压缩
  σ_l5 = ψ·σ_con                     钢筋应力松弛
  σ_l6 = σ_pc·φ + E_p·ε_sh           混凝土收缩徐变
有效预应力：σ_pe = σ_con - Σσ_li
等效荷载：q = 8·P·e/L²（抛物线束，向上）</div>

{self._tbl(
    ["项目", "取值", "项目", "取值"],
    [
        ["钢束数量", f"{db['tendonCount']} 束", "每束根数", f"{db['strandPerTendon']}-φ15.2"],
        ["钢束总面积", f"{psm['totalArea']:.0f} mm²", "偏心距", f"{db['eccentricity']:.3f} m"],
        ["总张拉力", f"{psm['totalConForce']:,.0f} kN", "总有效力", f"{psm['totalEffectiveForce']:,.0f} kN"],
        ["平均损失率", f"{psm['averageLossRatio']:.1f}%", "弯曲角", f"{db['curvatureDeg']:.1f}°"],
    ],
    ["22%", "28%", "22%", "28%"]
)}

<p class="sub-title">各项预应力损失（{ps['tendons'][0]['name']} 束）</p>
{self._tbl(
    ["损失项", "数值 (MPa)", "占比", "计算公式"],
    all_loss_rows, ["20%", "13%", "10%", "57%"]
)}
<div class="box">
  <b>总损失 {ps['tendons'][0]['totalLoss']:.1f} MPa
  （{ps['tendons'][0]['lossRatio']:.1f}%），
  有效预应力 {ps['tendons'][0]['effectiveStress']:.1f} MPa</b><br>
  <span style="font-size:12px;color:#888">
  预应力损失通常占张拉控制应力的 15~25%。低估损失会导致有效预应力不足、
  抗裂与挠度不满足；高估损失则钢束用量过多。
  </span>
</div>

<p class="sub-title">等效荷载</p>
{self._tbl(
    ["项目", "取值"],
    [
        ["有效预加力 P", f"{eq['axialForce']:,.0f} kN"],
        ["偏心距 e", f"{eq['eccentricity']:.3f} m"],
        ["等效竖向荷载 q", f"{eq['equivalentLoad']:.2f} kN/m（{eq['equivalentLoadDirection']}）"],
        ["端部偏心弯矩 M", f"{eq['endMoment']:,.0f} kN·m"],
    ],
    ["45%", "55%"]
)}
<div class="note">
  {ps.get('note', '')}
</div>
"""

        return f"""
<h2>九、施工阶段受力分析</h2>
<div class="formula">依据：JTG/T 3650-2020（施工技术规范）
分析方法：单元激活法（分阶段有限元）
  1. 建立全桥模型，每个阶段只激活已建成的单元
  2. 荷载（自重）按施工顺序逐阶段施加
  3. 每个阶段在当前结构体系下求解内力
  4. 各阶段内力累加得到施工期实际内力状态

关键概念——体系转换：
  已浇混凝土的内力由它浇筑时刻的体系决定，后续体系改变不会重分布
  这部分内力（结构力学基本结论）。故必须逐阶段求解再累加，
  不能用成桥体系一次计算。</div>

<h3>9.1 施工阶段内力</h3>
{self._tbl(
    ["项目", "内容"],
    [
        ["施工方法", cs.get("methodName", "—")],
        ["阶段数", f"{s.get('stageCount', '—')} 个"],
        ["跨径布置", " + ".join(f"{x:.1f}m" for x in cs.get("spans", []))],
        ["恒载集度", f"{cs.get('deadLoadIntensity', 0):.1f} kN/m"],
        ["抗弯刚度 EI", f"{cs.get('EI', 0):.4e} kN·m²"],
        ["控制阶段", ctrl],
    ],
    ["32%", "68%"]
)}

<p class="sub-title">各阶段内力与变形</p>
{self._tbl(
    ["施工阶段", "进度", "墩顶弯矩 (kN·m)", "最大弯矩", "最小弯矩", "挠度 (mm)"],
    stage_rows, ["28%", "9%", "17%", "15%", "15%", "16%"]
)}

<div class="box" style="background:#fffbe6;border-color:#ffe58f">
  <b>施工阶段最大弯矩 {s.get('maxStageMoment', 0):,.0f} kN·m</b>
  （控制阶段：{ctrl}），
  成桥状态弯矩 {s.get('finalMoment', 0):,.0f} kN·m，
  <b>施工期是成桥状态的 {ratio:.2f} 倍</b>。<br>
  <span style="font-size:12px;color:#888">
  {s.get('redistributionNote', '')}
  </span>
</div>

<div class="note">
  <b>为什么必须做施工阶段验算：</b>
  成桥状态的内力分布与施工过程完全不同。悬臂浇筑时墩顶负弯矩在施工期达到峰值，
  该值可能是成桥跨中正弯矩的数倍。若只做成桥验算，将遗漏真正的控制工况。
</div>

{creep_html}
{prestress_html}
"""

    # ── 10. 下部结构 ─────────────────────────────────────────

    def _sec_substructure(self) -> str:
        """
        十、下部结构设计

        为什么需要这一章
        ────────────────
        计算书原本只覆盖上部结构（主梁），而下部结构（桥墩、基础）
        占造价 30~40%，且往往是方案可行性的控制因素。

        本章覆盖：
            10.1 荷载传递
            10.2 桥墩验算
            10.3 基础验算
            10.4 桩基水平承载（m 法）
            10.5 抗震延性
            10.6 验算汇总与造价
        """
        sub = self.r.get("substructure", {})
        if not sub or not sub.get("summary"):
            return ""

        s = sub["summary"]
        loads = sub.get("loads", {})
        pier = sub.get("pier", {})
        found = sub.get("foundation", {})
        lateral = sub.get("pileLateral")
        duct = sub.get("ductility")
        cost = sub.get("cost", {})
        rec = s.get("recommendedFoundation", {})

        # ── 10.1 荷载传递 ──
        load_rows = [
            ["恒载支反力", f"{loads.get('deadReaction', 0):,.0f}", "kN",
             "上部结构自重"],
            ["活载支反力", f"{loads.get('liveReaction', 0):,.0f}", "kN",
             "公路-Ⅰ级车道荷载"],
            ["制动力", f"{loads.get('longitudinalForce', 0):,.0f}", "kN",
             "JTG D60 §4.3.6"],
            ["地震力（顺桥向）",
             f"{loads.get('seismicLongitudinal', 0):,.0f}", "kN",
             "反应谱法"],
            ["地震力（横桥向）",
             f"{loads.get('seismicTransverse', 0):,.0f}", "kN",
             "反应谱法"],
        ]
        load_html = self._tbl(
            ["项目", "数值", "单位", "来源"], load_rows)

        sources = "、".join(sub.get("loadSources", []))

        # ── 10.2 桥墩 ──
        pier_rows = []
        for c in pier.get("checks", []):
            pier_rows.append([
                c["name"],
                f"{c['demand']:,.1f}",
                f"{c['capacity']:,.1f}",
                c["unit"],
                f"{c['ratio']*100:.1f}%",
                self._check(c["passed"]),
            ])
        pier_html = self._tbl(
            ["验算项", "需求", "能力/限值", "单位", "利用率", "结论"],
            pier_rows)

        so = pier.get("secondOrder", {})
        pier_extra = f"""
<table>
  <tr><th>墩身几何</th><td>墩高 {pier.get('summary', {}).get('pierHeight', 0):.2f} m，
      截面积 {pier.get('summary', {}).get('sectionArea', 0):.3f} m²</td></tr>
  <tr><th>长细比 λ</th><td>{so.get('slenderness', 0):.2f}</td></tr>
  <tr><th>欧拉临界力</th><td>{so.get('criticalLoad', 0):,.0f} kN</td></tr>
  <tr><th>二阶效应放大 η</th><td>{so.get('amplificationFactor', 0):.4f}</td></tr>
  <tr><th>墩顶一阶位移</th><td>{so.get('firstOrderDisplacement', 0):.2f} mm</td></tr>
</table>
"""

        # ── 10.3 基础 ──
        fs = found.get("summary", {})
        found_rows = []
        for c in found.get("checks", []):
            found_rows.append([
                c["name"],
                f"{c['demand']:,.1f}",
                f"{c['capacity']:,.1f}",
                c["unit"],
                f"{c['ratio']*100:.1f}%",
                self._check(c["passed"]),
            ])
        found_html = self._tbl(
            ["验算项", "需求", "能力/限值", "单位", "利用率", "结论"],
            found_rows)

        # 桩侧阻力分层明细
        side_html = ""
        side = found.get("sideDetail", [])
        if side:
            side_rows = [
                [x["layer"], f"{x['depth']:.2f}", f"{x['thickness']:.2f}",
                 str(x["qsik"]), f"{x['resistance']:,.0f}"]
                for x in side
            ]
            side_html = f"""
<h3>10.3.1 桩侧摩阻力分层计算</h3>
<p>按 JTG 3363-2019 §5.3.3，单桩侧阻力 Q<sub>sk</sub> = u·Σ(q<sub>sik</sub>·l<sub>i</sub>)：</p>
{self._tbl(["土层", "层顶深度(m)", "计入厚度(m)", "q_sik(kPa)", "侧阻力(kN)"], side_rows)}
"""

        found_dim = ""
        if fs.get("type") == "pile":
            found_dim = f"""
<div class="box">
  <b>桩基参数</b>：桩径 {fs.get('pileDiameter', 0):.1f} m，
  桩长 {fs.get('pileLength', 0):.1f} m，共 {fs.get('pileCount', 0)} 根，
  桩间距 {fs.get('pileSpacing', 0):.2f} m。<br>
  单桩承载力 Q<sub>uk</sub> = {fs.get('singleCapacity', 0):,.0f} kN
  （侧阻 {fs.get('singleSideResistance', 0):,.0f} +
  端阻 {fs.get('singleTipResistance', 0):,.0f}）；
  群桩效率 η = {fs.get('groupEfficiency', 0):.3f}；
  群桩承载力 {fs.get('groupCapacity', 0):,.0f} kN。<br>
  最大桩反力 {fs.get('maxPileReaction', 0):,.0f} kN，
  最小桩反力 {fs.get('minPileReaction', 0):,.0f} kN。
</div>"""
        elif fs.get("type") == "spread":
            found_dim = f"""
<div class="box">
  <b>扩大基础</b>：{fs.get('length', 0):.1f} × {fs.get('width', 0):.1f} ×
  {fs.get('thickness', 0):.1f} m，埋深 {fs.get('embedmentDepth', 0):.1f} m。<br>
  基底压力 p<sub>max</sub> = {fs.get('basePressureMax', 0):.1f} kPa，
  p<sub>min</sub> = {fs.get('basePressureMin', 0):.1f} kPa；
  地基承载力 f<sub>a</sub> = {fs.get('bearingCapacity', 0):.1f} kPa。<br>
  计算沉降 {fs.get('settlement', 0):.1f} mm。
</div>"""
        elif fs.get("type") == "caisson":
            found_dim = f"""
<div class="box">
  <b>沉井基础</b>：外径 {fs.get('outerDiameter', 0):.1f} m，
  壁厚 {fs.get('wallThickness', 0):.2f} m，
  入土深度 {fs.get('embeddedDepth', 0):.1f} m。<br>
  竖向承载力 {fs.get('capacity', 0):,.0f} kN。
</div>"""

        # 承台
        cap_html = ""
        if found.get("pileCap"):
            pc = found["pileCap"]
            cap_rows = []
            for c in pc.get("checks", []):
                cap_rows.append([
                    c["name"],
                    f"{c['demand']:,.1f}",
                    f"{c['capacity']:,.1f}",
                    c["unit"],
                    f"{c['ratio']*100:.1f}%",
                    self._check(c["passed"]),
                ])
            pcs = pc.get("summary", {})
            cap_html = f"""
<h3>10.3.2 承台验算</h3>
<div class="box">
  尺寸 {pcs.get('length', 0):.1f} × {pcs.get('width', 0):.1f} ×
  {pcs.get('thickness', 0):.1f} m，有效高度 {pcs.get('effectiveDepth', 0):.2f} m，
  自重 {pcs.get('selfWeight', 0):,.0f} kN。
</div>
{self._tbl(["验算项", "需求", "能力/限值", "单位", "利用率", "结论"], cap_rows)}
"""

        # ── 10.4 桩基水平承载 ──
        lateral_html = ""
        if lateral:
            ls = lateral["summary"]
            lat_rows = []
            for c in lateral.get("checks", []):
                lat_rows.append([
                    c["name"],
                    f"{c['demand']:,.1f}",
                    f"{c['capacity']:,.1f}",
                    c["unit"],
                    f"{c['ratio']*100:.1f}%",
                    self._check(c["passed"]),
                ])
            lateral_html = f"""
<h3>10.5 桩基水平承载（m 法）</h3>
<p>{lateral.get('method', '')}</p>
<div class="box">
  地基比例系数 m = {ls.get('equivalentM', 0):,.0f} kN/m⁴，
  特征系数 α = {ls.get('alpha', 0):.4f} 1/m，
  特征长度 1/α = {ls.get('characteristicLength', 0):.2f} m。<br>
  桩顶水平位移 {ls.get('topDisplacement', 0):.2f} mm；
  桩身最大弯矩 {ls.get('maxMoment', 0):,.1f} kN·m，
  位于桩顶以下 {ls.get('maxMomentDepth', 0):.1f} m。
</div>
{self._tbl(["验算项", "需求", "能力/限值", "单位", "利用率", "结论"], lat_rows)}
"""

        # ── 10.5 抗震延性 ──
        duct_html = ""
        if duct:
            ds = duct["summary"]
            mu_check = next(
                (c for c in duct.get("checks", [])
                 if c["name"] == "位移延性比"), None)
            ab_rows = []
            for c in duct.get("checks", []):
                ab_rows.append([
                    c["name"],
                    f"{c['demand']:.4f}" if c["name"] in
                    ("墩柱轴压比", "塑性铰区约束箍筋", "纵筋配筋率")
                    else f"{c['demand']:,.1f}",
                    f"{c['capacity']:.4f}" if c["name"] in
                    ("墩柱轴压比", "塑性铰区约束箍筋", "纵筋配筋率")
                    else f"{c['capacity']:,.1f}",
                    c["unit"],
                    f"{c['ratio']*100:.1f}%",
                    self._check(c["passed"]),
                ])
            duct_html = f"""
<h3>10.6 墩身抗震延性</h3>
<p>按 JTG/T 2231-01-2020 验算，设防烈度 {ds.get('seismicIntensity', '')} 度，
{ds.get('performanceLevel', '')} 地震作用。</p>
<div class="box">
  地震组合轴力 N = {ds.get('axialLoad', 0):,.0f} kN，
  轴压比 μ<sub>N</sub> = {ds.get('axialRatio', 0):.3f}。<br>
  塑性铰弯矩 M<sub>p</sub> = {ds.get('plasticMoment', 0):,.0f} kN·m。
</div>
{self._tbl(["验算项", "需求", "能力/限值", "单位", "利用率", "结论"], ab_rows)}
"""
            if mu_check and not mu_check["passed"]:
                duct_html += f"""
<div class="box warn">
  <b>⚠ 位移延性比不满足要求</b><br>
  {mu_check['formula']}<br>
  {mu_check['note']}<br>
  建议：加大墩身截面、提高配箍率，或改用其他墩型。
</div>
"""

        # ── 10.6 造价 ──
        cost_html = ""
        if cost.get("items"):
            cost_rows = [
                [it["item"], f"{it['volume']:,.1f}", f"{it['unitPrice']:,.0f}",
                 f"{it['cost']/10000:.1f}"]
                for it in cost["items"]
            ]
            cost_html = f"""
<h3>10.7 下部结构造价</h3>
{self._tbl(["项目", "工程量(m³)", "单价(元/m³)", "金额(万元)"], cost_rows)}
<div class="box">
  <b>下部结构造价合计 {cost.get('totalWan', 0):,.1f} 万元</b><br>
  <span style="font-size:12px">{cost.get('note', '')}</span>
</div>
"""

        return f"""
<h2>十、下部结构设计</h2>

<h3>10.1 基础形式选择</h3>
<div class="box">
  推荐基础形式：<b>{rec.get('typeName', '—')}</b>
  {'（持力层 ' + rec.get('bearingLayer', '') + '，埋深 ' + str(rec.get('bearingDepth', '')) + ' m）' if rec.get('bearingLayer') else ''}<br>
  <span style="font-size:12px">判据：{rec.get('reason', '')}</span>
</div>

<h3>10.2 荷载传递</h3>
<p>上部结构荷载经支座传至桥墩，再经基础传至地基。荷载来源：{sources}。</p>
{load_html}

<h3>10.3 桥墩验算</h3>
<p>桥墩按偏心受压构件验算，考虑二阶效应（P-Δ）与稳定性。依据 JTG 3362-2018 §5.3。</p>
{pier_html}
{pier_extra}

<h3>10.4 基础验算</h3>
{found_dim}
{found_html}
{side_html}
{cap_html}

{lateral_html}
{duct_html}
{cost_html}

<div class="note">
  下部结构按 JTG 3363-2019《公路桥涵地基与基础设计规范》与
  JTG/T 2231-01-2020《公路桥梁抗震设计规范》验算。<br>
  地质参数应取自本工程地质勘察报告；若未提供，程序采用典型剖面估算，
  仅供方案阶段参考。<br>
  施工图阶段应补充：桩基水平荷载试验、墩柱 pushover 分析、
  基础沉降长期观测。
</div>
"""

    # ── 11. 可靠度 ───────────────────────────────────────────

    def _sec_reliability(self) -> str:
        rel = self.r.get("reliability", {})
        if not rel or not rel.get("limitStates"):
            return ""

        s = rel.get("summary", {})
        states = rel["limitStates"]

        state_rows = []
        for ls in states:
            pf = ls.get("pf", 0)
            pf_str = "&lt;1e-16" if pf <= 0 else f"{pf:.2e}"
            kind = "承载能力" if ls.get("kind") == "ultimate" else "正常使用"
            state_rows.append([
                ls["name"], kind,
                f"{ls['beta']:.2f}",
                str(ls["betaTarget"]),
                pf_str,
                f"{ls['margin']:+.2f}",
                self._check(ls["passed"]),
            ])

        # 灵敏度（控制工况）
        ctrl_name = s.get("controllingCase", "")
        ctrl_state = next((x for x in states if x["name"] == ctrl_name), states[0])
        sens_rows = []
        for item in ctrl_state.get("sensitivity", []):
            meaning = "增大有利" if item["alpha"] < 0 else "增大不利"
            sens_rows.append([
                item["label"],
                f"{item['alpha']:+.4f}",
                f"{abs(item['alpha']):.4f}",
                meaning,
            ])

        var_rows = []
        for v in rel.get("variables", []):
            dist_map = {"normal": "正态", "lognormal": "对数正态", "gumbel": "极值Ⅰ型"}
            var_rows.append([
                v["label"],
                f"{v['mean']:.3f}",
                v.get("unit", "—"),
                f"{v['cov']*100:.1f}%",
                dist_map.get(v["dist"], v["dist"]),
            ])

        target_note = (
            f"承载能力极限状态目标 β = {TARGET_BETA.get(self.d.safetyGrade or 2, (3.7, 4.2))[0]}"
            f"（安全等级 {self.d.safetyGrade} 级，延性破坏）；"
            f"正常使用极限状态目标 β = {TARGET_BETA_SERVICEABILITY.get(self.d.safetyGrade or 2, 1.0)}"
        )

        return f"""
<h2>十一、结构可靠度分析</h2>
<div class="formula">依据：GB 50153-2008、JTG 2120-2020
可靠指标定义：β = ‖u*‖，其中 u* 为设计点（标准正态空间）
失效概率：P_f = Φ(-β)
功能函数：g(X) = R(X) - S(X)
设计点由改进 HL-RF 迭代求解：
  α_k = -∇g(u_k)/‖∇g(u_k)‖
  β_k = α_kᵀu_k + g(u_k)/‖∇g(u_k)‖
  u_(k+1) = u_k + λ(β_k·α_k - u_k)</div>

<p>{target_note}。</p>

<h3>11.1 各极限状态可靠指标</h3>
{self._tbl(
    ["极限状态", "类型", "可靠指标 β", "目标 β", "失效概率 P_f", "裕度", "结论"],
    state_rows, ["16%", "12%", "14%", "10%", "18%", "10%", "20%"]
)}
<div class="box">
  <b>分析结论：</b>
  {f"各极限状态均满足目标可靠指标，最小 β = {s.get('minBeta', 0):.2f}"
    f"（控制工况：{s.get('controllingCase', '—')}）。"
    if s.get("allPassed") else
    f"存在 {sum(1 for x in states if not x['passed'])} 项极限状态可靠指标低于目标值，"
    f"最小 β = {s.get('minBeta', 0):.2f}（{s.get('controllingCase', '—')}）。"}
</div>

<h3>11.2 参数灵敏度（{ctrl_state['name']}）</h3>
{self._tbl(
    ["随机变量", "灵敏度 α", "|α|", "工程含义"],
    sens_rows, ["32%", "20%", "16%", "32%"]
)}
<div class="note">
  灵敏度 α 为功能函数梯度在标准正态空间的单位方向余弦。
  |α| 越接近 1，表示该参数几乎独自控制失效模式；
  α 为负表示该参数增大会提高可靠度（如材料强度），
  α 为正表示增大会降低可靠度（如荷载）。
</div>

<h3>11.3 随机变量模型</h3>
{self._tbl(
    ["随机变量", "均值", "单位", "变异系数", "分布类型"],
    var_rows, ["28%", "18%", "14%", "18%", "22%"]
)}
<div class="note">
  变异系数取自 GB 50153-2008 附录 C 与工程实测统计。
  等概率变换采用：正态分布直接线性变换，对数正态分布取对数变换，
  极值Ⅰ型按 Gumbel 逆变换。
</div>
"""

    # ── 10. 全寿命成本 ──────────────────────────────────────

    def _sec_lifecycle(self) -> str:
        lcc = self.r.get("lifecycle", {})
        if not lcc or not lcc.get("summary"):
            return ""

        s = lcc["summary"]
        items = lcc.get("items", [])
        basis = lcc.get("basis", {})
        warning = lcc.get("warning")

        item_rows = []
        for it in items:
            period_map = {"once": "一次性", "annual": "每年",
                          "interval": f"每 {it['intervalYears']} 年"}
            item_rows.append([
                it["name"],
                period_map.get(it["period"], it["period"]),
                f"{it['amount']:,.1f}",
                str(it["count"]),
                f"{it['presentValue']:,.1f}",
                f"{it['share']:.1f}%",
            ])

        warn_html = ""
        if warning:
            warn_html = f'<div class="box" style="background:#fff2f0;border-color:#ffccc7">' \
                        f'<b class="fail">⚠ 注意：</b>{warning}</div>'

        return f"""
<h2>十二、全寿命周期成本分析</h2>
<div class="formula">依据：ISO 15686、FHWA Life-Cycle Cost Analysis Primer
现值法：PV = Σ C_t / (1 + r)^t
其中：r 为社会折现率 = {s['discountRate']*100:.0f}%
      C_t 为第 t 年发生的费用
      t 为费用发生年份（设计使用年限 {s['designLife']} 年）

年等额成本：A = PV · r(1+r)^n / ((1+r)^n - 1)</div>

<h3>12.1 成本参数</h3>
{self._tbl(
    ["费用项", "取值方式", "费率/单价"],
    [
        ["初期建设费", "单位面积综合造价", f"{basis.get('unitCost', '—')} 万元/m²"],
        ["定期检查费", "按初始造价比例（每年）", f"{INSPECTION_RATE*100:.2f}%"],
        ["预防性养护费", "按初始造价比例（每 10 年）", f"{MAINTENANCE_RATE*100:.1f}%"],
        ["大修费", "按初始造价比例（每 25 年）", f"{OVERHAUL_RATE*100:.0f}%"],
        ["拆除费", "按初始造价比例（寿命末期）", f"{DEMOLITION_RATE*100:.0f}%"],
        ["失效损失", "初始造价的倍数", f"{FAILURE_COST_RATIO:.0f} 倍"],
        ["交通延误成本", "按 AADT 与占道天数", f"{TRAFFIC_DELAY_COST:.0f} 元/车·小时"],
    ],
    ["24%", "42%", "34%"]
)}

<h3>12.2 费用构成（现值）</h3>
{self._tbl(
    ["费用项", "发生周期", "单次金额（万元）", "次数", "现值（万元）", "占比"],
    item_rows, ["22%", "14%", "18%", "8%", "20%", "10%"]
)}

<div class="box">
  <table style="margin:0">
    <tr><th style="width:38%">初始造价</th>
        <td>{s['initialCost']:,.1f} 万元</td></tr>
    <tr><th>全寿命周期总现值</th>
        <td><b style="color:#0d47a1;font-size:15px">{s['totalPV']:,.1f} 万元</b></td></tr>
    <tr><th>全寿命成本系数</th>
        <td>{s['lifeCycleFactor']:.3f} 倍初始造价</td></tr>
    <tr><th>年等额成本</th>
        <td>{s['annualAnnuity']:,.1f} 万元/年</td></tr>
    <tr><th>养护类费用占比</th>
        <td>{s['maintenanceRatio']:.1f}%</td></tr>
  </table>
</div>
{warn_html}

<div class="note">
  失效损失期望 = 年失效概率 × 失效后果。年失效概率由可靠度分析的
  最小可靠指标 β = {basis.get('minBeta', '—')} 换算得到
  （{basis.get('annualFailureProb', 0):.3e}）。
  该项将可靠度水平转化为经济量，是可靠度分析与造价决策的连接点。
  养护费率依据《公路桥梁养护管理工作制度》常见水平，具体项目应按当地养护定额调整。
</div>
"""

    # ── 11. 结论与校核清单 ──────────────────────────────────

    def _sec_conclusion(self) -> str:
        cap = self.r.get("capacityCheck", {})
        wind = self.r.get("windAnalysis", {})
        seis = self.r.get("seismicAnalysis", {})
        rel = self.r.get("reliability", {})
        lcc = self.r.get("lifecycle", {})

        rel_sum = rel.get("summary", {})
        lcc_sum = lcc.get("summary", {})

        items = [
            ("承载能力极限状态（抗弯、抗剪）", cap.get("passed", False)),
            ("正常使用极限状态（裂缝、挠度）", cap.get("passed", False)),
            ("抗风设计（静风、颤振、涡振、抖振）", wind.get("passed", True)),
            ("抗震设计（反应谱、时程）", seis.get("passed", True)),
            ("结构可靠度（目标可靠指标）", rel_sum.get("allPassed", True)),
            ("全寿命周期成本（设计可行性）", lcc_sum.get("feasible", True)),
        ]

        checklist = "".join(
            f"<tr><td>{name}</td><td>{self._check(ok)}</td></tr>"
            for name, ok in items
        )

        all_ok = all(ok for _, ok in items)

        verdict = (
            f"<b class='pass'>经计算，本桥设计方案各项验算均满足规范要求，方案可行。</b>"
            if all_ok else
            f"<b class='fail'>经计算，本桥设计方案有 "
            f"{sum(1 for _, ok in items if not ok)} 项验算不满足规范要求，需调整设计后重新验算。</b>"
        )

        econ = ""
        if lcc_sum:
            econ = (
                f"<p>经济指标：初始造价 {lcc_sum.get('initialCost', 0):,.1f} 万元，"
                f"全寿命周期总现值 {lcc_sum.get('totalPV', 0):,.1f} 万元"
                f"（{lcc_sum.get('lifeCycleFactor', 0):.2f} 倍），"
                f"年等额成本 {lcc_sum.get('annualAnnuity', 0):,.1f} 万元。</p>"
            )

        rel_note = ""
        if rel_sum:
            rel_note = (
                f"<p>可靠度指标：最小 β = {rel_sum.get('minBeta', 0):.2f}"
                f"（控制工况：{rel_sum.get('controllingCase', '—')}）。</p>"
            )

        return f"""
<h2>十三、计算结论与校核清单</h2>

<h3>13.1 验算结论</h3>
<div class="box">
  {verdict}
  {rel_note}
  {econ}
</div>

<h3>13.2 校核清单</h3>
{self._tbl(["验算项目", "结论"], [
    [n, c] for n, c in [
        (name, self._check(ok)) for name, ok in items
    ]
], ["68%", "32%"])}

<h3>13.3 使用说明与限制</h3>
<div class="note" style="border-left-color:#91caff">
  <b>计算模型说明：</b><br>
  · 结构分析采用杆系有限元模型，内力按影响线最不利布置计算<br>
  · 荷载横向分布按规范推荐方法（杠杆法/偏心压力法/刚接板梁法）计算<br>
  · 可靠度分析基于解析极限状态函数，随机变量按规范统计参数建模<br>
  · 全寿命成本采用现值法，费率按工程常见水平取值<br><br>
  <b>适用阶段：</b>概念设计、方案比选、初步设计。<br>
  <b>不适用于：</b>施工图设计、工程竣工验收。<br><br>
  <b>施工图阶段应补充：</b><br>
  · 空间有限元分析（梁格法或实体单元）<br>
  · 施工阶段分析（体系转换、徐变收缩、预拱度）<br>
  · 预应力损失逐项计算与钢束布置设计<br>
  · 风洞试验（大跨径桥梁）<br>
  · 非线性地震时程分析（重要桥梁）<br>
  · 基础沉降与墩台稳定性验算
</div>

<p style="margin-top:28px;font-size:12px">
<table style="border:none">
  <tr>
    <td style="border:none;width:33%">计算：_____________</td>
    <td style="border:none;width:33%">校核：_____________</td>
    <td style="border:none;width:34%">审核：_____________</td>
  </tr>
  <tr>
    <td style="border:none;padding-top:20px">日期：_____________</td>
    <td style="border:none;padding-top:20px">日期：_____________</td>
    <td style="border:none;padding-top:20px">日期：_____________</td>
  </tr>
</table>
</p>
"""
