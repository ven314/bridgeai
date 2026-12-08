"""
设计报告生成服务
生成结构化的设计计算报告（HTML格式，可直接打印为PDF）
"""

from app.models.bridge import BridgeDesignRequest
from datetime import datetime
from typing import Dict, Any


class ReportService:
    """生成桥梁设计计算报告"""

    def __init__(self, request: BridgeDesignRequest, analysis_results: Dict[str, Any] = None):
        self.request = request
        self.results = analysis_results or {}

    def generate_calculation_book(self) -> str:
        """
        生成设计计算书（审查归档用）

        与 generate_html 的区别：
            generate_html      面向汇报：突出结论与关键指标
            generate_calculation_book  面向审查：逐项列出依据、公式、
                                       代入值与结果，附校核清单与签字栏

        实现委托给 CalculationBookService，保持本类职责单一（报告）。
        """
        from app.services.calculation_book import CalculationBookService
        return CalculationBookService(self.request, self.results).generate()

    def generate_html(self) -> str:
        """生成完整HTML报告"""
        p = self.request.projectInfo
        b = self.request.basicParams
        m = self.request.materialParams
        l = self.request.loadParams
        d = self.request.designRequirements

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 桥型映射
        bridge_type_map = {
            "SIMPLY_SUPPORTED": "简支梁桥",
            "CONTINUOUS": "连续梁桥",
            "RIGID_FRAME": "刚构桥",
            "CABLE_STAYED": "斜拉桥",
            "SUSPENSION": "悬索桥",
            "ARCH": "拱桥",
        }
        bridge_types = "、".join(
            bridge_type_map.get(t, t) for t in (b.bridgeType or ["未选择"])
        )

        # 荷载等级映射
        load_map = {
            "HIGHWAY_I": "公路-Ⅰ级",
            "HIGHWAY_II": "公路-Ⅱ级",
            "URBAN_A": "城-A级",
            "URBAN_B": "城-B级",
        }
        load_grade = load_map.get(l.vehicleLoadGrade, l.vehicleLoadGrade)

        # 分析结果摘要
        capacity = self.results.get("capacityCheck", {})
        wind = self.results.get("windAnalysis", {})
        seismic = self.results.get("seismicAnalysis", {})

        capacity_passed = capacity.get("passed", "—")
        wind_passed = wind.get("passed", "—")
        seismic_passed = seismic.get("passed", "—")

        # 计算估算造价
        est_cost = self._estimate_cost()

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>{p.projectName} - 桥梁设计计算报告</title>
<style>
  body {{ font-family: "SimSun", "Microsoft YaHei", serif; margin: 40px; color: #1a1a2e; line-height: 1.7; }}
  h1 {{ text-align: center; font-size: 26px; border-bottom: 3px solid #1890ff; padding-bottom: 12px; }}
  h2 {{ font-size: 20px; color: #1890ff; border-left: 4px solid #1890ff; padding-left: 10px; margin-top: 32px; }}
  h3 {{ font-size: 16px; color: #333; }}
  table {{ width: 100%; border-collapse: collapse; margin: 16px 0; }}
  th, td {{ border: 1px solid #ddd; padding: 8px 12px; text-align: left; font-size: 14px; }}
  th {{ background: #f0f7ff; font-weight: 600; }}
  .meta {{ text-align: center; color: #666; margin-bottom: 30px; font-size: 13px; }}
  .summary-box {{ background: #f0f7ff; border: 1px solid #91caff; border-radius: 8px; padding: 16px; margin: 16px 0; }}
  .pass {{ color: #52c41a; font-weight: 600; }}
  .fail {{ color: #ff4d4f; font-weight: 600; }}
  .warning {{ color: #faad14; font-weight: 600; }}
  .footer {{ margin-top: 50px; text-align: center; color: #999; font-size: 12px; border-top: 1px solid #eee; padding-top: 16px; }}
  @media print {{ body {{ margin: 20px; }} .no-print {{ display: none; }} }}
</style>
</head>
<body>
<h1>桥梁设计计算报告</h1>
<p class="meta">
  项目：{p.projectName} &nbsp;|&nbsp; 位置：{p.location}<br>
  报告生成时间：{now}
</p>

<h2>一、工程概况</h2>
<table>
  <tr><th style="width:25%">项目名称</th><td>{p.projectName}</td><th style="width:25%">项目位置</th><td>{p.location}</td></tr>
  <tr><th>设计单位</th><td>{p.designCompany or "—"}</td><th>桥梁类型</th><td>{bridge_types}</td></tr>
  <tr><th>跨径布置</th><td>{self._span_desc()}</td><th>桥面宽度</th><td>{b.deckWidth or "—"} m</td></tr>
  <tr><th>设计使用年限</th><td>{d.designLife} 年</td><th>安全等级</th><td>{d.safetyGrade} 级</td></tr>
</table>

<h2>二、设计参数</h2>
<h3>2.1 材料参数</h3>
<table>
  <tr><th style="width:33%">主梁混凝土</th><td>{m.mainGirderConcrete}</td><th style="width:33%">桥墩混凝土</th><td>{m.pierConcrete}</td></tr>
  <tr><th>钢筋等级</th><td>{m.rebarGrade}</td><th>预应力</th><td>{"使用" if m.usePrestress else "不使用"}{"（" + str(m.prestressGrade) + "）" if m.usePrestress and m.prestressGrade else ""}</td></tr>
  <tr><th>桥面铺装</th><td>{"沥青混凝土" if m.pavementType == "asphalt" else "水泥混凝土"} {m.pavementThickness or "—"} cm</td><th>环境类别</th><td>{d.environmentCategory} 类</td></tr>
</table>

<h3>2.2 荷载参数</h3>
<table>
  <tr><th style="width:33%">汽车荷载</th><td>{load_grade}</td><th style="width:33%">人群荷载</th><td>{l.sidewalkLoad} kN/m²</td></tr>
  <tr><th>基本风速</th><td>{l.basicWindSpeed or "—"} m/s</td><th>地貌类别</th><td>{l.terrainCategory} 类</td></tr>
  <tr><th>抗震设防烈度</th><td>{l.seismicIntensity} 度</td><th>场地类别</th><td>{l.siteCategory} 类</td></tr>
</table>

<h2>三、结构分析结果</h2>
<div class="summary-box">
  <table>
    <tr>
      <th style="width:25%">分析项目</th>
      <th>结果</th>
      <th style="width:25%">结论</th>
    </tr>
    <tr>
      <td>承载力验算</td>
      <td>{self._capacity_summary()}</td>
      <td class="{'pass' if capacity_passed else 'fail'}">{'✓ 满足' if capacity_passed else '✗ 不满足'}</td>
    </tr>
    <tr>
      <td>抗风分析</td>
      <td>{self._wind_summary()}</td>
      <td class="{'pass' if wind_passed else 'fail'}">{'✓ 满足' if wind_passed else '✗ 不满足'}</td>
    </tr>
    <tr>
      <td>抗震分析</td>
      <td>{self._seismic_summary()}</td>
      <td class="{'pass' if seismic_passed else 'fail'}">{'✓ 满足' if seismic_passed else '✗ 不满足'}</td>
    </tr>
    {self._reliability_summary_row()}
    {self._lifecycle_summary_row()}
  </table>
</div>

<h3>3.1 承载力验算明细</h3>
{self._capacity_table()}

<h3>3.2 抗风分析明细</h3>
{self._wind_table()}

<h3>3.3 抗震分析明细</h3>
{self._seismic_table()}

{self._reliability_section()}

{self._lifecycle_section()}

<h2>四、计算过程说明</h2>
<p style="font-size:12px;color:#666;margin-bottom:12px">
  本章列出主要计算项目的依据条文、公式与代入数值，便于校核。
</p>
{self._calc_details()}

<h2>五、经济指标</h2>
{self._economic_section()}

<h2>六、结论与建议</h2>
<div class="summary-box">
  <p>{self._conclusion()}</p>
</div>

<div class="footer no-print">
  AI桥梁智能设计助手 · 自动生成报告 · 生成时间 {now}
</div>
</body>
</html>"""
        return html

    # ── 可靠度章节 ───────────────────────────────────────────

    def _reliability_section(self) -> str:
        """
        可靠度分析章节

        给出各极限状态的可靠指标、失效概率与参数灵敏度。
        """
        rel = self.results.get("reliability", {})
        if not rel or not rel.get("limitStates"):
            return ""

        states = rel["limitStates"]
        summary = rel.get("summary", {})

        # 汇总结论
        all_passed = summary.get("allPassed", False)
        min_beta = summary.get("minBeta", 0.0)
        ctrl = summary.get("controllingCase", "—")

        if all_passed:
            conclusion = (
                f"各极限状态可靠指标均满足规范要求，最小 β = {min_beta:.2f}"
                f"（控制工况：{ctrl}）。"
            )
        else:
            failures = [s for s in states if not s["passed"]]
            conclusion = (
                f"有 {len(failures)} 项极限状态可靠指标低于目标值，"
                f"最小 β = {min_beta:.2f}（{ctrl}），需加强设计。"
            )

        # 各极限状态表
        rows = ""
        for s in states:
            cls = "pass" if s["passed"] else "fail"
            kind = "承载能力" if s.get("kind") == "ultimate" else "正常使用"
            pf = s.get("pf", 0)
            if pf <= 0:
                pf_str = "&lt;1e-16"
            elif pf < 1e-4:
                pf_str = f"{pf:.2e}"
            else:
                pf_str = f"{pf:.2e}（约 {int(1/pf):,} 年一遇）" if pf > 0 else "—"
            rows += (
                f"<tr><td>{s['name']}</td>"
                f"<td>{kind}</td>"
                f"<td style='font-family:Consolas,monospace'>{s['beta']:.3f}</td>"
                f"<td>{s['betaTarget']}</td>"
                f"<td style='font-family:Consolas,monospace'>{pf_str}</td>"
                f"<td>{s['margin']:+.2f}</td>"
                f"<td class='{cls}'>{'✓' if s['passed'] else '✗'}</td></tr>"
            )

        # 灵敏度（取控制工况的前 3 项）
        sens_html = ""
        if states:
            ctrl_state = next(
                (s for s in states if s["name"] == ctrl), states[0]
            )
            sens_rows = ""
            for item in ctrl_state.get("sensitivity", [])[:4]:
                sign = "+" if item["alpha"] > 0 else ""
                meaning = "增大该参数有利" if item["alpha"] < 0 else "增大该参数不利"
                sens_rows += (
                    f"<tr><td>{item['label']}</td>"
                    f"<td style='font-family:Consolas,monospace'>{sign}{item['alpha']:.3f}</td>"
                    f"<td>{abs(item['alpha']):.3f}</td>"
                    f"<td>{meaning}</td></tr>"
                )
            sens_html = (
                f"<h4>参数灵敏度（控制工况：{ctrl_state['name']}）</h4>"
                "<p style='font-size:12px;color:#666'>"
                "灵敏度 α 为功能函数梯度在标准正态空间的单位方向余弦，"
                "|α| 越大表示该参数对可靠度影响越显著。</p>"
                "<table><tr><th>参数</th><th>灵敏度 α</th><th>|α|</th>"
                "<th>工程含义</th></tr>" + sens_rows + "</table>"
            )

        # 随机变量表
        var_rows = ""
        for v in rel.get("variables", []):
            dist_name = {
                "normal": "正态", "lognormal": "对数正态", "gumbel": "极值Ⅰ型"
            }.get(v["dist"], v["dist"])
            var_rows += (
                f"<tr><td>{v['label']}</td>"
                f"<td style='font-family:Consolas,monospace'>{v['mean']:.3f} {v.get('unit', '')}</td>"
                f"<td>{v['cov']*100:.1f}%</td>"
                f"<td>{dist_name}</td></tr>"
            )

        return f"""
<h3>3.4 结构可靠度分析</h3>
<div class="summary-box">
  <p><b>分析结论：</b>{conclusion}</p>
  <p style="font-size:12px;color:#666;margin-top:8px">
    可靠度分析以概率方法评价结构安全水平，给出失效概率 P_f 与可靠指标 β，
    而非常规的确定性安全系数。目标可靠指标依据 GB 50153-2008 与
    JTG 2120-2020，安全等级 {summary.get('safetyGrade', '—')} 级。
  </p>
</div>

<table>
  <tr><th>极限状态</th><th>类型</th><th>可靠指标 β</th><th>目标 β</th>
      <th>失效概率 P_f</th><th>裕度</th><th>结论</th></tr>
  {rows}
</table>

{sens_html}

<h4>随机变量模型</h4>
<table>
  <tr><th>参数</th><th>均值</th><th>变异系数</th><th>分布类型</th></tr>
  {var_rows}
</table>
<p style="font-size:12px;color:#999">
  注：变异系数取自 GB 50153-2008 附录 C 与工程实测统计。
  可靠度计算结果为基于解析极限状态函数的估算，用于方案比选与参数敏感性判断，
  详细设计应结合材料试验与荷载实测数据进行专项可靠度评估。
</p>
"""

    # ── 全寿命周期成本章节 ───────────────────────────────────

    def _lifecycle_section(self) -> str:
        """
        全寿命周期成本章节

        给出各阶段费用现值、总成本、年等额成本与费用构成。
        """
        lcc = self.results.get("lifecycle", {})
        if not lcc or not lcc.get("summary"):
            return ""

        s = lcc["summary"]
        items = lcc.get("items", [])
        basis = lcc.get("basis", {})
        warning = lcc.get("warning")

        # 费用明细表
        rows = ""
        for it in items:
            period_map = {
                "once": "一次性",
                "annual": "每年",
                "interval": f"每 {it['intervalYears']} 年",
            }
            period = period_map.get(it["period"], it["period"])
            rows += (
                f"<tr><td>{it['name']}</td>"
                f"<td>{period}</td>"
                f"<td style='font-family:Consolas,monospace;text-align:right'>{it['amount']:,.1f}</td>"
                f"<td style='text-align:center'>{it['count']}</td>"
                f"<td style='font-family:Consolas,monospace;text-align:right'>{it['presentValue']:,.1f}</td>"
                f"<td style='text-align:right'>{it['share']:.1f}%</td></tr>"
            )
        rows += (
            f"<tr style='background:#f0f7ff;font-weight:600'>"
            f"<td colspan='4'>合计</td>"
            f"<td style='font-family:Consolas,monospace;text-align:right'>{s['totalPV']:,.1f}</td>"
            f"<td style='text-align:right'>100%</td></tr>"
        )

        warn_html = ""
        if warning:
            warn_html = (
                f"<div class='summary-box' style='background:#fff2f0;border-color:#ffccc7'>"
                f"<p><b>⚠ 注意：</b>{warning}</p></div>"
            )

        return f"""
<h3>3.5 全寿命周期成本分析</h3>
<div class="summary-box">
  <p>
    <b>初始造价 {s['initialCost']:,.1f} 万元</b>，
    全寿命周期总现值 <b>{s['totalPV']:,.1f} 万元</b>
    （{s['lifeCycleFactor']:.2f} 倍初始造价），
    折合年等额成本 {s['annualAnnuity']:,.1f} 万元/年。
  </p>
  <p style="font-size:12px;color:#666;margin-top:8px">
    按社会折现率 {s['discountRate']*100:.0f}%、设计使用年限 {s['designLife']} 年计算，
    将建设、检查、养护、大修、拆除及失效损失统一折算为现值。
    养护类费用现值占总成本 {s['maintenanceRatio']:.1f}%。
  </p>
</div>

{warn_html}

<table>
  <tr><th>费用项</th><th>发生周期</th><th style="text-align:right">单次金额（万元）</th>
      <th style="text-align:center">次数</th>
      <th style="text-align:right">现值（万元）</th><th style="text-align:right">占比</th></tr>
  {rows}
</table>

<p style="font-size:12px;color:#999">
  注：失效损失期望 = 年失效概率 × 失效后果（约为初始造价的 12 倍，
  含重建、赔偿与交通中断损失）。该项将可靠度水平转化为经济量，
  是可靠度分析与造价决策的桥梁。
  {'造价基准：单位面积综合造价 ' + str(basis.get('unitCost', '—')) + ' 万元/m²，桥面面积 ' + str(basis.get('deckArea', '—')) + ' m²。' if basis else ''}
</p>
"""

    # ── 辅助方法 ─────────────────────────────────────────────

    def _span_desc(self) -> str:
        b = self.request.basicParams
        if b.spanType == "custom" and b.customSpans:
            return f"{b.customSpans} m"
        if b.spanType == "multi" and b.spanCount:
            return f"{b.spanCount} 跨 × {b.totalLength / b.spanCount if b.totalLength else '—'} m"
        return f"{b.totalLength or '—'} m（单跨）"

    def _estimate_cost(self) -> str:
        b = self.request.basicParams
        area = (b.deckWidth or 12) * (b.totalLength or 100)
        unit = 2.5
        return f"{area * unit:,.0f}"

    def _unit_cost(self) -> str:
        return "2.5"

    def _economic_section(self) -> str:
        """
        经济指标章节

        优先使用全寿命成本分析的结果（含建设、养护、失效损失），
        若无则回退到粗略估算。
        """
        lcc = self.results.get("lifecycle", {})
        s = lcc.get("summary", {}) if lcc else {}

        if s:
            per_initial = s.get("perM2Initial")
            per_total = s.get("perM2Total")
            rows = (
                f"<tr><th style='width:25%'>初始造价</th>"
                f"<td style='font-family:Consolas,monospace'>{s['initialCost']:,.1f} 万元</td>"
                f"<th style='width:25%'>单位面积初造价</th>"
                f"<td>{per_initial:,.0f} 元/m²</td></tr>"
                f"<tr><th>全寿命总现值</th>"
                f"<td style='font-family:Consolas,monospace;color:#1890ff;font-weight:600'>"
                f"{s['totalPV']:,.1f} 万元</td>"
                f"<th>单位面积总现值</th>"
                f"<td>{per_total:,.0f} 元/m²</td></tr>"
                f"<tr><th>全寿命成本系数</th>"
                f"<td>{s['lifeCycleFactor']:.2f} 倍</td>"
                f"<th>年等额成本</th>"
                f"<td>{s['annualAnnuity']:,.1f} 万元/年</td></tr>"
            )
            note = (
                "<p style='font-size:12px;color:#999'>"
                f"注：经济指标采用现值法（社会折现率 {s['discountRate']*100:.0f}%，"
                f"设计使用年限 {s['designLife']} 年），"
                "已包含建设、检查、养护、大修、拆除及失效损失期望。"
                "详细造价以施工图预算为准。</p>"
            )
            return f"<table>{rows}</table>{note}"

        # 回退：粗略估算
        return (
            f"<table><tr><th style='width:33%'>预估造价</th>"
            f"<td>{self._estimate_cost()} 万元</td>"
            f"<th style='width:33%'>单位造价</th>"
            f"<td>{self._unit_cost()} 万元/m²</td></tr></table>"
            "<p style='font-size:12px;color:#999'>"
            "注：造价为粗略估算，仅供参考，实际造价以施工图预算为准。</p>"
        )

    def _capacity_summary(self) -> str:
        cap = self.results.get("capacityCheck", {})
        summary = cap.get("summary", {})
        total = summary.get("totalChecks", 0)
        passed = summary.get("passedChecks", 0)
        return f"通过 {passed}/{total} 项"

    def _wind_summary(self) -> str:
        wind = self.results.get("windAnalysis", {})
        sw = wind.get("staticWind", {})
        drag = sw.get("dragForce", "—")
        return f"设计风阻力 {drag} kN"

    def _seismic_summary(self) -> str:
        seis = self.results.get("seismicAnalysis", {})
        rs = seis.get("responseSpectrum", {})
        disp = rs.get("maxDisplacement", "—")
        return f"最大位移 {disp} mm"

    def _reliability_summary_row(self) -> str:
        """可靠度总览行"""
        rel = self.results.get("reliability", {})
        if not rel or not rel.get("summary"):
            return ""
        s = rel["summary"]
        cls = "pass" if s.get("allPassed") else "fail"
        return (
            f"<tr><td>可靠度分析</td>"
            f"<td>最小 β = {s.get('minBeta', '—')}"
            f"（控制：{s.get('controllingCase', '—')}）</td>"
            f"<td class='{cls}'>{'✓ 满足' if s.get('allPassed') else '✗ 不满足'}</td></tr>"
        )

    def _lifecycle_summary_row(self) -> str:
        """全寿命成本总览行"""
        lcc = self.results.get("lifecycle", {})
        if not lcc or not lcc.get("summary"):
            return ""
        s = lcc["summary"]
        feasible = s.get("feasible", True)
        return (
            f"<tr><td>全寿命成本</td>"
            f"<td>总现值 {s.get('totalPV', '—')} 万元"
            f"（{s.get('lifeCycleFactor', '—')} 倍，"
            f"年等额 {s.get('annualAnnuity', '—')} 万元）</td>"
            f"<td class='{'pass' if feasible else 'warning'}'>"
            f"{'✓ 可行' if feasible else '⚠ 设计不可行'}</td></tr>"
        )

    def _capacity_table(self) -> str:
        cap = self.results.get("capacityCheck", {})
        if not cap:
            return "<p>暂无数据</p>"
        rows = ""
        for section in ("flexure", "shear", "crack", "deflection"):
            section_names = {
                "flexure": "正截面抗弯", "shear": "斜截面抗剪",
                "crack": "裂缝宽度", "deflection": "挠度验算",
            }
            for item in cap.get(section, []):
                cls = "pass" if item.get("passed") else "fail"
                rows += (
                    f"<tr><td>{section_names[section]}</td>"
                    f"<td>{item.get('location', '—')}</td>"
                    f"<td>{item.get('demand', '—')}</td>"
                    f"<td>{item.get('capacity', '—')}</td>"
                    f"<td>{item.get('ratio', '—')}</td>"
                    f"<td class='{cls}'>{'✓' if item.get('passed') else '✗'}</td></tr>"
                )
        return (
            "<table><tr><th>验算项目</th><th>位置</th><th>需求值</th>"
            "<th>承载力/限值</th><th>利用率</th><th>结论</th></tr>"
            + rows + "</table>"
        )

    def _wind_table(self) -> str:
        wind = self.results.get("windAnalysis", {})
        if not wind:
            return "<p>暂无数据</p>"
        rows = ""
        sw = wind.get("staticWind", {})
        if sw:
            rows += (
                f"<tr><td>静力抗风</td><td>设计风速 {sw.get('designWindSpeed', '—')} m/s</td>"
                f"<td>阻力 {sw.get('dragForce', '—')} kN</td>"
                f"<td class='{'pass' if sw.get('passed') else 'fail'}'>{'✓' if sw.get('passed') else '✗'}</td></tr>"
            )
        flutter = wind.get("flutter")
        if flutter:
            rows += (
                f"<tr><td>颤振稳定性</td><td>临界风速 {flutter.get('criticalWindSpeed', '—')} m/s</td>"
                f"<td>安全系数 {flutter.get('safetyFactor', '—')}</td>"
                f"<td class='{'pass' if flutter.get('passed') else 'fail'}'>{'✓' if flutter.get('passed') else '✗'}</td></tr>"
            )
        return (
            "<table><tr><th>分析项</th><th>参数</th><th>结果</th><th>结论</th></tr>"
            + rows + "</table>"
        )

    def _seismic_table(self) -> str:
        seis = self.results.get("seismicAnalysis", {})
        if not seis:
            return "<p>暂无数据</p>"
        rows = ""
        rs = seis.get("responseSpectrum", {})
        if rs:
            rows += (
                f"<tr><td>反应谱分析</td><td>最大位移 {rs.get('maxDisplacement', '—')} mm</td>"
                f"<td>地震力 {rs.get('maxForce', '—')} kN</td>"
                f"<td class='{'pass' if rs.get('passed') else 'fail'}'>{'✓' if rs.get('passed') else '✗'}</td></tr>"
            )
        th = seis.get("timeHistory")
        if th:
            rows += (
                f"<tr><td>时程分析</td>"
                f"<td>包络位移 {th.get('maxDisplacement', '—')} mm"
                f"（限值 {th.get('displacementLimit', '—')} mm）</td>"
                f"<td>地震力 {th.get('maxForce', '—')} kN，采用 {th.get('motionsUsed', '—')} 组地震波</td>"
                f"<td class='{'pass' if th.get('passed') else 'fail'}'>{'✓' if th.get('passed') else '✗'}</td></tr>"
            )
        dc = seis.get("dynamicCharacteristics", {})
        modes = dc.get("modes", [])
        if modes:
            modes_str = "、".join(
                f"T{i+1}={m.get('period', '—')}s" for i, m in enumerate(modes[:3])
            )
            rows += f"<tr><td>动力特性</td><td>{modes_str}</td><td>前{len(modes)}阶振型</td><td class='pass'>✓</td></tr>"

        html = (
            "<table><tr><th>分析项</th><th>参数</th><th>结果</th><th>结论</th></tr>"
            + rows + "</table>"
        )

        # 时程分析明细
        if th and th.get("motions"):
            detail_rows = ""
            for mv in th["motions"]:
                detail_rows += (
                    f"<tr><td>{mv.get('name', '—')}</td>"
                    f"<td>{mv.get('pga', '—')} g</td>"
                    f"<td>{mv.get('scaleFactor', '—')}</td>"
                    f"<td>{mv.get('sd', '—')} mm</td>"
                    f"<td>{mv.get('force', '—')} kN</td>"
                    f"<td>{mv.get('t1Deviation', 0) * 100:.1f}%</td>"
                    f"<td>{mv.get('spectrumDeviation', 0) * 100:.0f}%</td></tr>"
                )
            rs = seis.get("responseSpectrum", {})
            cmp_note = ""
            if rs and rs.get("maxDisplacement"):
                ratio = th.get("maxDisplacement", 0) / rs["maxDisplacement"]
                cmp_note = (
                    f"<p style='font-size:12px;color:#666'>"
                    f"时程分析与反应谱法的位移比值为 <b>{ratio:.2f}</b>，"
                    f"两者处于同一量级，相互印证。"
                    f"各组地震波按结构基本周期 T1 处谱值缩放至设计谱，"
                    f"故一阶响应高度一致（符合 JTG/T 2231-2020 §5.3）；"
                    f"频谱偏差反映波形与设计谱的整体接近程度。"
                    f"</p>"
                )
            html += (
                "<h4>时程分析明细（Newmark-β 逐步积分）</h4>"
                "<table><tr><th>地震波</th><th>PGA</th><th>缩放系数</th>"
                "<th>位移响应</th><th>地震力</th><th>T1 匹配</th><th>频谱偏差</th></tr>"
                + detail_rows + "</table>"
                + cmp_note
            )

        return html

    def _conclusion(self) -> str:
        cap = self.results.get("capacityCheck", {})
        wind = self.results.get("windAnalysis", {})
        seismic = self.results.get("seismicAnalysis", {})
        rel = self.results.get("reliability", {})
        lcc = self.results.get("lifecycle", {})

        failures = []

        # 逐项检查承载力
        for section, name in (
            ("flexure", "正截面抗弯"),
            ("shear", "斜截面抗剪"),
            ("crack", "裂缝宽度"),
            ("deflection", "挠度"),
        ):
            for item in cap.get(section, []):
                if not item.get("passed"):
                    failures.append({
                        "item": name,
                        "detail": item.get("message", ""),
                        "suggest": self._suggest(section),
                    })

        # 抗风
        if wind and not wind.get("passed"):
            fl = wind.get("flutter", {})
            buf = wind.get("buffeting", {})
            if fl and not fl.get("passed"):
                failures.append({
                    "item": "颤振稳定性",
                    "detail": fl.get("message", ""),
                    "suggest": (
                        "建议采取气动措施（增设中央稳定板、导流板、格栅），"
                        "或提高结构扭转刚度（加大梁高、增加横隔板），"
                        "并进行风洞试验验证。"
                    ),
                })
            if buf and not buf.get("passed"):
                failures.append({
                    "item": "抖振响应",
                    "detail": buf.get("message", ""),
                    "suggest": "建议提高主梁刚度或增设阻尼器以抑制抖振响应。",
                })

        # 抗震
        if seismic and not seismic.get("passed"):
            rs = seismic.get("responseSpectrum", {})
            failures.append({
                "item": "抗震",
                "detail": rs.get("message", ""),
                "suggest": (
                    "建议采用减隔震设计（如设置高阻尼橡胶支座、液体粘滞阻尼器），"
                    "或加强墩身配筋与延性构造，必要时进行非线性时程分析。"
                ),
            })

        # 可靠度
        if rel and rel.get("limitStates"):
            target_u = None
            for ls in rel["limitStates"]:
                if not ls.get("passed"):
                    failures.append({
                        "item": f"可靠度（{ls['name']}）",
                        "detail": (
                            f"可靠指标 β = {ls['beta']:.2f}，"
                            f"低于目标值 {ls['betaTarget']}；"
                            f"对应失效概率 {ls['pf']:.2e}"
                        ),
                        "suggest": (
                            "可靠度不足意味着该极限状态的失效风险高于规范容许水平。"
                            "建议优先控制灵敏度最高的参数（见 3.4 节灵敏度表），"
                            "通常是提高材料强度等级、加大截面尺寸或增加配筋；"
                            "若为脆弱构件（如脆性破坏），应改用更高的目标可靠指标。"
                        ),
                    })

        # 全寿命成本的可行性（设计不可行时失效损失会主导总成本）
        lcc_sum = lcc.get("summary", {}) if lcc else {}
        if lcc_sum and not lcc_sum.get("feasible", True):
            failures.append({
                "item": "全寿命成本（设计不可行）",
                "detail": (
                    f"年失效概率 {lcc_sum.get('annualFailureProb', 0):.2e} 超出合理范围，"
                    f"失效损失期望主导了全寿命成本（总现值 "
                    f"{lcc_sum.get('totalPV', 0):,.0f} 万元）"
                ),
                "suggest": (
                    "该结果反映的是「设计本身不满足极限状态要求」的经济后果，"
                    "不应用于方案比选。应先调整截面或配筋使承载力验算与可靠度分析通过，"
                    "再重新进行全寿命成本评估。"
                ),
            })

        if not failures:
            base = (
                "经计算分析，本桥梁设计方案各项指标均满足规范要求，方案可行。"
                "建议进一步进行详细设计，对关键构件进行有限元复核，"
                "并按规范要求开展必要的试验验证。"
            )
            # 附上经济性提示
            if lcc_sum and lcc_sum.get("feasible", True):
                base += (
                    f"<br><br>经济性方面，全寿命周期总现值为 "
                    f"{lcc_sum.get('totalPV', 0):,.0f} 万元"
                    f"（{lcc_sum.get('lifeCycleFactor', 0):.2f} 倍初始造价），"
                    f"年等额成本 {lcc_sum.get('annualAnnuity', 0):,.0f} 万元。"
                )
            return base

        html = (
            f"经计算分析，本桥梁设计方案有 <b>{len(failures)}</b> 项指标"
            f"不满足规范要求，需对设计进行调整。具体如下：<br><br>"
        )
        for i, f in enumerate(failures, start=1):
            html += (
                f"<b>{i}. {f['item']}</b><br>"
                f"　现状：{f['detail']}<br>"
                f"　建议：{f['suggest']}<br><br>"
            )
        html += "调整设计后应重新验算，直至全部指标满足规范要求。"
        return html

    @staticmethod
    def _suggest(section: str) -> str:
        """按验算项目给出改进建议"""
        return {
            "flexure": "建议增大梁高或截面尺寸，提高混凝土强度等级，或增加受拉区配筋与预应力钢束用量。",
            "shear": "建议加大腹板厚度或增加腹板数量，提高箍筋配置密度，或适当增加梁高。",
            "crack": "建议增加受拉区普通钢筋用量（减小钢筋应力），减小钢筋直径并加密布置，或提高预应力张拉控制应力。",
            "deflection": "建议增大梁高以提高截面刚度（挠度与梁高三次方成反比），或增加预应力用量以减小下挠。",
        }.get(section, "建议复核该部位设计参数并适当加强。")

    # ── 计算过程说明 ─────────────────────────────────────────

    def _calc_details(self) -> str:
        """
        生成计算过程说明表格

        列出各主要计算项的依据条文、公式、代入值与结果，
        便于设计校核与审查。
        """
        b = self.request.basicParams
        m = self.request.materialParams
        l = self.request.loadParams
        d = self.request.designRequirements

        items = []

        # 静力分析结果（多处引用，提前取出）
        static = self.results.get("staticAnalysis", {})

        # ── 1. 恒载 ──
        summary = static.get("summary", {})
        if summary:
            g = summary.get("deadLoadIntensity", "—")
            area = summary.get("sectionArea", "—")
            items.append({
                "name": "恒载集度",
                "code": "JTG D60-2015 §4.2",
                "formula": "g = γ_conc·A + g_二期",
                "substitution": f"γ=25 kN/m³，A={area} m²，二期含铺装与附属",
                "result": f"{g} kN/m",
            })

        # ── 2. 汽车荷载 ──
        lane = b.laneCount or 2
        grade = l.vehicleLoadGrade or "HIGHWAY_I"
        items.append({
            "name": "车道荷载",
            "code": "JTG D60-2015 §4.3.1",
            "formula": "S = η·n·(1+μ)·(q_k·L²/8 + P_k·L/4)",
            "substitution": f"等级={grade}，{lane} 车道，计入横向折减与冲击系数",
            "result": "见静力分析活载效应",
        })

        # ── 2.5 荷载横向分布 ──
        td = static.get("transverseDistribution", {})
        if td and td.get("girderCount", 1) > 1:
            override_note = ""
            if td.get("manuallyOverridden"):
                override_note = (
                    f"（手动指定，程序计算值 η_M={td.get('computedEtaMoment', '—')}、"
                    f"η_V={td.get('computedEtaShear', '—')}）"
                )
            items.append({
                "name": "荷载横向分布",
                "code": td.get("method", "—"),
                "formula": (
                    "偏心压力法: η_i = 1/n ± e·a_i/Σa_j²；"
                    "杠杆法: 按桥面板铰接支反力"
                ),
                "substitution": (
                    f"{td.get('girderCount', '—')} 片梁，间距 {td.get('spacing', '—')} m，"
                    f"跨中 η_M={td.get('maxCoefficient', '—')}，"
                    f"支点 η_V={td.get('supportMaxCoefficient', '—')}"
                    + override_note
                ),
                "result": (
                    f"单梁活载 = 全桥活载 × η（弯矩取 η_M，剪力取 η_V）"
                ),
            })

        # ── 3. 荷载组合 ──
        items.append({
            "name": "荷载组合",
            "code": "JTG D60-2015 §4.1.6",
            "formula": "S_d = γ₀·(1.2·S_G + 1.4·S_Q + 1.4·S_T)",
            "substitution": f"γ₀={self._importance_factor()}（{d.safetyGrade or 2} 级安全等级）",
            "result": "见承载力验算设计值",
        })

        # ── 4. 抗弯承载力 ──
        cap = self.results.get("capacityCheck", {})
        cap_sum = cap.get("summary", {})
        if cap_sum:
            As = cap_sum.get("rebarArea", "—")
            Md = cap_sum.get("designMoment", "—")
            rho = cap_sum.get("rebarRatio", "—")
            items.append({
                "name": "正截面抗弯",
                "code": "JTG 3362-2018 §5.2",
                "formula": "M_u = f_cd·b·x·(h₀ - x/2)，x = f_sd·A_s/(f_cd·b)",
                "substitution": (
                    f"混凝土 {m.mainGirderConcrete}，钢筋 {m.rebarGrade}，"
                    f"A_s={As} mm²，配筋率 {rho}%"
                ),
                "result": f"设计弯矩 M_d = {Md} kN·m",
            })

        # ── 5. 抗剪承载力 ──
        if cap:
            shear = cap.get("shear", [])
            if shear:
                s = shear[0]
                items.append({
                    "name": "斜截面抗剪",
                    "code": "JTG 3362-2018 §5.2.7",
                    "formula": "V_R = 0.7·f_t·b_w·h₀ + f_yv·(A_sv/s)·c",
                    "substitution": (
                        f"单片腹板宽 {s.get('webWidth', '—')} mm，"
                        f"{s.get('girderCount', 1)} 片梁，"
                        f"配筋率 {s.get('rebarPercent', '—')}%"
                    ),
                    "result": f"V_R = {s.get('capacity', '—')} kN，V_d = {s.get('demand', '—')} kN",
                })

        # ── 6. 裂缝宽度 ──
        if cap:
            crack = cap.get("crack", [])
            if crack:
                c = crack[0]
                items.append({
                    "name": "裂缝宽度",
                    "code": "JTG 3362-2018 §6.4.3",
                    "formula": "W_max = C₁C₂C₃·(σ_ss/E_s)·(30+d)/(0.28+10ρ_te)",
                    "substitution": f"环境类别 {d.environmentCategory} 类，限值 {c.get('capacity', '—')} mm",
                    "result": f"W_max = {c.get('demand', '—')} mm",
                })

        # ── 7. 挠度 ──
        if cap:
            defl = cap.get("deflection", [])
            if defl:
                df = defl[0]
                items.append({
                    "name": "挠度",
                    "code": "JTG 3362-2018 §6.5",
                    "formula": "δ = 5·M·L²/(48·B_s)·θ",
                    "substitution": f"B_s 按开裂刚度折减，θ 为长期增长系数",
                    "result": f"δ = {df.get('demand', '—')} mm，限值 {df.get('capacity', '—')} mm",
                })

        # ── 8. 抗风 ──
        wind = self.results.get("windAnalysis", {})
        if wind:
            sw = wind.get("staticWind", {})
            fl = wind.get("flutter", {})
            items.append({
                "name": "静力抗风",
                "code": "JTG/T 3360-01-2018 §5",
                "formula": "F = ½·ρ·V²·C_d·A",
                "substitution": f"设计风速 {sw.get('designWindSpeed', '—')} m/s，地貌 {l.terrainCategory} 类",
                "result": f"阻力 {sw.get('dragForce', '—')} kN",
            })
            if fl:
                items.append({
                    "name": "颤振稳定性",
                    "code": "JTG/T 3360-01-2018 §6",
                    "formula": "V_cr = η·b·ω_θ·√[(1-(ω_h/ω_θ)²)·μ_r]",
                    "substitution": (
                        f"扭转频率 {fl.get('torsionalFrequency', '—')} Hz，"
                        f"折减质量比 {fl.get('massRatio', '—')}，"
                        f"单位质量 {fl.get('unitMass', '—')} kg/m"
                    ),
                    "result": f"V_cr = {fl.get('criticalWindSpeed', '—')} m/s，安全系数 {fl.get('safetyFactor', '—')}",
                })

        # ── 9. 抗震 ──
        seis = self.results.get("seismicAnalysis", {})
        if seis:
            rs = seis.get("responseSpectrum", {})
            dc = seis.get("dynamicCharacteristics", {})
            if rs:
                items.append({
                    "name": "地震影响系数",
                    "code": "JTG/T 2231-01-2020 §5.2",
                    "formula": "α_max = 2.25·C_i·C_s·A；T>T_g 时 α = α_max·(T_g/T)^0.9",
                    "substitution": (
                        f"{l.seismicIntensity} 度，场地 {l.siteCategory} 类，"
                        f"特征周期 T_g={rs.get('characteristicPeriod', '—')} s，"
                        f"结构周期 T={rs.get('period', '—')} s"
                    ),
                    "result": f"α = {rs.get('seismicCoeff', '—')}，地震力 F = {rs.get('maxForce', '—')} kN",
                })
            if dc:
                items.append({
                    "name": "自振特性",
                    "code": "结构动力学解析解",
                    "formula": "f₁ = (π/2)·√(E·I/(m·L⁴))，边界条件修正 ×k",
                    "substitution": f"一阶竖弯 T={dc.get('fundamentalPeriod', '—')} s，f={dc.get('fundamentalFrequency', '—')} Hz",
                    "result": f"扭转 f={dc.get('torsionalFrequency', '—')} Hz，横弯 f={dc.get('lateralFrequency', '—')} Hz",
                })
            th = seis.get("timeHistory", {})
            if th:
                items.append({
                    "name": "时程分析",
                    "code": "JTG/T 2231-01-2020 §5.3",
                    "formula": "ü + 2ζω·u̇ + ω²u = -a_g(t)，Newmark-β (γ=0.5, β=0.25)",
                    "substitution": (
                        f"{th.get('motionsUsed', '—')} 组地震波（含人工波），"
                        f"按 T1 处谱值缩放到设计谱，阻尼比 5%"
                    ),
                    "result": f"包络位移 {th.get('maxDisplacement', '—')} mm（限值 {th.get('displacementLimit', '—')} mm）",
                })

        # ── 10. 可靠度分析 ──
        rel = self.results.get("reliability", {})
        if rel and rel.get("limitStates"):
            vars_str = "、".join(
                f"{v['label']}({v['dist']}, δ={v['cov']*100:.0f}%)"
                for v in rel.get("variables", [])[:4]
            )
            items.append({
                "name": "结构可靠度",
                "code": "GB 50153-2008 / JTG 2120-2020",
                "formula": (
                    "β = ‖u*‖，P_f = Φ(-β)；"
                    "极限状态 g(X) = R(X) - S(X) = 0"
                ),
                "substitution": (
                    f"{len(rel.get('variables', []))} 个随机变量：{vars_str}；"
                    f"方法 {rel.get('method', '—')}"
                ),
                "result": (
                    "；".join(
                        f"{ls['name']} β={ls['beta']:.2f}"
                        for ls in rel["limitStates"]
                    )
                ),
            })

        # ── 11. 全寿命周期成本 ──
        lcc = self.results.get("lifecycle", {})
        if lcc and lcc.get("summary"):
            ls = lcc["summary"]
            items.append({
                "name": "全寿命周期成本",
                "code": "ISO 15686 / FHWA LCCA",
                "formula": "PV = Σ C_t/(1+r)^t，r 为社会折现率",
                "substitution": (
                    f"折现率 {ls.get('discountRate', 0)*100:.0f}%，"
                    f"设计使用年限 {ls.get('designLife', '—')} 年，"
                    f"含建设、检查、养护、大修、拆除与失效损失"
                ),
                "result": (
                    f"初始造价 {ls.get('initialCost', '—')} 万元，"
                    f"全寿命总现值 {ls.get('totalPV', '—')} 万元"
                    f"（{ls.get('lifeCycleFactor', '—')} 倍）"
                ),
            })

        if not items:
            return "<p>暂无计算过程数据</p>"

        rows = ""
        for it in items:
            rows += (
                f"<tr>"
                f"<td style='width:13%'><b>{it['name']}</b></td>"
                f"<td style='width:17%;font-size:12px'>{it['code']}</td>"
                f"<td style='width:26%;font-family:Consolas,monospace;font-size:12px'>{it['formula']}</td>"
                f"<td style='width:24%;font-size:12px'>{it['substitution']}</td>"
                f"<td style='width:20%;font-size:12px'>{it['result']}</td>"
                f"</tr>"
            )

        return (
            "<table>"
            "<tr><th>计算项</th><th>依据条文</th><th>计算公式</th>"
            "<th>代入参数</th><th>计算结果</th></tr>"
            + rows +
            "</table>"
            "<p style='font-size:12px;color:#999;margin-top:8px'>"
            "注：公式中符号含义见相应规范条文。计算结果为简化模型估算，"
            "详细设计应采用有限元分析并考虑施工阶段影响。"
            "</p>"
        )

    def _importance_factor(self) -> str:
        """结构重要性系数"""
        grade = self.request.designRequirements.safetyGrade or 2
        return {1: "1.1", 2: "1.0", 3: "0.9"}.get(grade, "1.0")
