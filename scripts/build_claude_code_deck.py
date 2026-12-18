#!/usr/bin/env python3
"""Build the Chinese Claude Code architecture/cost presentation."""

from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "doc/claude-code-cli-architecture-cost.pptx"

FONT = "PingFang SC"
BG = RGBColor(8, 15, 30)
PANEL = RGBColor(18, 29, 49)
PANEL_2 = RGBColor(24, 39, 64)
TEXT = RGBColor(235, 242, 255)
MUTED = RGBColor(151, 168, 197)
CYAN = RGBColor(61, 214, 221)
BLUE = RGBColor(86, 147, 255)
PURPLE = RGBColor(171, 119, 255)
GREEN = RGBColor(80, 211, 142)
AMBER = RGBColor(255, 190, 92)
RED = RGBColor(255, 105, 120)

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def set_text_style(run, size=18, color=TEXT, bold=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    properties = run._r.get_or_add_rPr()
    east_asian = properties.find(qn("a:ea"))
    if east_asian is None:
        east_asian = OxmlElement("a:ea")
        properties.append(east_asian)
    east_asian.set("typeface", FONT)


def fill_shape(shape, color, line=None, radius=False):
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.color.rgb = line or color
    shape.line.width = Pt(1.2)


def add_text(slide, text, x, y, w, h, size=18, color=TEXT, bold=False,
             align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, margin=0.08):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.margin_left = Inches(margin)
    frame.margin_right = Inches(margin)
    frame.margin_top = Inches(margin)
    frame.margin_bottom = Inches(margin)
    frame.vertical_anchor = valign
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    set_text_style(run, size, color, bold)
    return box


def add_bullets(slide, items, x, y, w, h, size=15, color=TEXT, bullet_color=CYAN,
                spacing=7):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.margin_left = Inches(0.08)
    frame.margin_right = Inches(0.04)
    frame.margin_top = Inches(0.04)
    frame.word_wrap = True
    for index, item in enumerate(items):
        p = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        p.space_after = Pt(spacing)
        p.level = 0
        bullet = p.add_run()
        bullet.text = "●  "
        set_text_style(bullet, size - 2, bullet_color, True)
        body = p.add_run()
        body.text = item
        set_text_style(body, size, color, False)
    return box


def add_box(slide, x, y, w, h, title, body="", accent=CYAN, title_size=17,
            body_size=12):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    fill_shape(shape, PANEL, accent)
    add_text(slide, title, x + 0.16, y + 0.12, w - 0.32, 0.38,
             title_size, accent, True)
    if body:
        add_text(slide, body, x + 0.16, y + 0.56, w - 0.32, h - 0.68,
                 body_size, TEXT)
    return shape


def add_header(slide, number, title, subtitle=None):
    add_text(slide, f"{number:02d}", 0.45, 0.3, 0.6, 0.38, 13, CYAN, True)
    add_text(slide, title, 1.0, 0.22, 11.7, 0.55, 26, TEXT, True)
    if subtitle:
        add_text(slide, subtitle, 1.02, 0.72, 11.5, 0.34, 11, MUTED)
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.45), Inches(1.08), Inches(12.4), Inches(0.02))
    fill_shape(line, RGBColor(49, 68, 96))


def add_footer(slide, number, source=""):
    add_text(slide, source, 0.48, 7.12, 11.7, 0.2, 8, MUTED)
    add_text(slide, str(number), 12.2, 7.08, 0.6, 0.24, 9, MUTED, True, PP_ALIGN.RIGHT)


def add_connector(slide, x1, y1, x2, y2, color=CYAN, width=2.0):
    line = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    line.line.color.rgb = color
    line.line.width = Pt(width)
    line.line.end_arrowhead = True
    return line


def new_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = BG
    return slide


def slide_1(prs):
    slide = new_slide(prs)
    glow = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(9.4), Inches(-1.2), Inches(5.2), Inches(5.2))
    glow.fill.solid(); glow.fill.fore_color.rgb = RGBColor(20, 61, 90); glow.line.fill.background()
    add_text(slide, "CLAUDE CODE CLI", 0.72, 0.62, 6.6, 0.45, 15, CYAN, True)
    add_text(slide, "Agent 架构、应用场景\n与成本模型", 0.68, 1.25, 8.5, 1.75, 36, TEXT, True)
    add_text(slide, "从模型推理到工具执行，从上下文治理到团队成本", 0.72, 3.25, 8.5, 0.5, 18, MUTED)
    for idx, (label, color) in enumerate([
        ("Agentic Loop", CYAN), ("Tools & MCP", PURPLE), ("Cost & Cache", GREEN)
    ]):
        x = 0.72 + idx * 2.35
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(4.28), Inches(2.05), Inches(0.55))
        fill_shape(shape, PANEL, color)
        add_text(slide, label, x, 4.38, 2.05, 0.25, 12, color, True, PP_ALIGN.CENTER)
    add_box(slide, 9.25, 2.0, 3.15, 2.55, "一句话定位",
            "模型负责理解与决策；\nClaude Code Harness 负责上下文、工具、权限、执行与验证闭环。",
            CYAN, 18, 15)
    add_text(slide, "2026 · 技术决策版", 0.72, 6.55, 4, 0.35, 12, MUTED)
    add_footer(slide, 1, "资料：Claude Code 官方文档 · 2026-12-18")


def slide_2(prs):
    slide = new_slide(prs); add_header(slide, 2, "执行摘要", "六个结论定义 Claude Code 的价值边界")
    cards = [
        ("01  Agent 循环", "收集上下文 → 行动 → 验证，而非一次性补全", CYAN),
        ("02  工具即行动力", "文件、Shell、Web、MCP 把推理变成执行", BLUE),
        ("03  上下文决定成本", "历史、文件、日志和工具定义持续占用 Token", PURPLE),
        ("04  权限决定风险", "规则、模式、Sandbox 和 Hooks 限制影响范围", RED),
        ("05  适合可验证任务", "编码、修复、迁移、审查、文档和研究", GREEN),
        ("06  分层而非万能", "CLI Agent 与直接 API 服务解决不同问题", AMBER),
    ]
    for idx, (title, body, color) in enumerate(cards):
        col, row = idx % 2, idx // 2
        add_box(slide, 0.65 + col * 6.15, 1.35 + row * 1.72, 5.72, 1.38, title, body, color, 17, 13)
    add_footer(slide, 2, "核心判断：模型 + Harness + 工具 + 安全边界")


def slide_3(prs):
    slide = new_slide(prs); add_header(slide, 3, "整体架构", "Claude Code 是模型外部的 Agent Harness")
    add_box(slide, 0.55, 2.25, 1.6, 1.0, "交互层", "Terminal / IDE\nDesktop / CI", CYAN, 16, 11)
    add_box(slide, 2.55, 1.55, 2.0, 2.38, "Harness", "Agent Loop\n会话管理\n流式事件\n结果验证", BLUE, 18, 12)
    add_box(slide, 5.05, 1.35, 2.05, 1.35, "上下文", "历史 / 文件\nCLAUDE.md / Memory", PURPLE, 16, 11)
    add_box(slide, 5.05, 3.15, 2.05, 1.35, "Claude 模型", "理解 · 计划\n选择工具 · 判断结果", GREEN, 16, 11)
    add_box(slide, 7.65, 1.35, 2.1, 1.35, "安全层", "权限模式\n规则 / Sandbox / Hooks", RED, 16, 11)
    add_box(slide, 7.65, 3.15, 2.1, 1.35, "工具层", "Files / Shell / Web\nMCP / Subagents", AMBER, 16, 11)
    add_box(slide, 10.35, 2.25, 2.35, 1.0, "执行环境", "Local / Cloud\nRemote Control", CYAN, 16, 11)
    for points in [(2.15,2.75,2.55,2.75),(4.55,2.25,5.05,2.05),(4.55,3.3,5.05,3.82),(7.1,2.05,7.65,2.05),(7.1,3.82,7.65,3.82),(9.75,2.05,10.35,2.75),(9.75,3.82,10.35,2.75)]:
        add_connector(slide,*points)
    add_text(slide, "模型负责‘想什么’，Harness 决定‘能看到什么、能做什么、做到哪一步必须停’。",
             1.0, 5.45, 11.3, 0.55, 18, TEXT, True, PP_ALIGN.CENTER)
    add_footer(slide, 3, "来源：[1] How Claude Code works")


def slide_4(prs):
    slide = new_slide(prs); add_header(slide, 4, "Agentic Loop", "每次工具结果都会改变下一步决策")
    boxes = [
        (0.75, 2.25, "1  收集上下文", "搜索文件、读取代码\n查看 Git 与测试状态", CYAN),
        (3.75, 2.25, "2  模型决策", "拆分步骤、选择工具\n评估新证据", PURPLE),
        (6.75, 2.25, "3  执行动作", "编辑文件、运行命令\n调用 Web / MCP", AMBER),
        (9.75, 2.25, "4  验证结果", "测试、静态检查、构建\n判断是否继续", GREEN),
    ]
    for x, y, title, body, color in boxes:
        add_box(slide, x, y, 2.55, 1.55, title, body, color, 16, 12)
    for x1, x2 in [(3.3,3.75),(6.3,6.75),(9.3,9.75)]:
        add_connector(slide,x1,3.02,x2,3.02)
    add_connector(slide,11.0,3.8,11.0,5.1,GREEN)
    add_connector(slide,11.0,5.1,2.0,5.1,GREEN)
    add_connector(slide,2.0,5.1,2.0,3.8,GREEN)
    add_text(slide, "失败或证据不足：返回上下文收集", 4.0, 4.88, 5.0, 0.36, 13, GREEN, True, PP_ALIGN.CENTER)
    add_box(slide, 1.1, 5.65, 11.15, 0.78, "用户始终在循环中",
            "可随时中断、补充事实、限制范围、拒绝高风险动作或要求换一种方案。", BLUE, 15, 12)
    add_footer(slide, 4, "来源：[1] 官方三阶段模型：gather context · take action · verify results")


def slide_5(prs):
    slide = new_slide(prs); add_header(slide, 5, "工具与扩展体系", "把模型能力连接到真实工作环境")
    rows = [
        ("文件与搜索", "Read / Edit / Glob / Grep", "跨文件开发、代码理解"),
        ("执行", "Bash / Git / Test / Build", "验证、发布、自动化"),
        ("Web", "Search / Fetch", "官方文档、错误调研"),
        ("MCP", "数据库 / 工单 / 监控", "企业外部系统集成"),
        ("Skills / Hooks", "流程知识 / 确定性门禁", "复用与治理"),
        ("Subagents", "独立上下文并行", "大规模搜索和评审"),
    ]
    table = slide.shapes.add_table(len(rows)+1, 3, Inches(0.75), Inches(1.4), Inches(11.85), Inches(4.65)).table
    widths=[2.3,4.1,5.45]
    for i,w in enumerate(widths): table.columns[i].width=Inches(w)
    headers=["类别","能力","最适合的任务"]
    for c,header in enumerate(headers):
        cell=table.cell(0,c); cell.text=header; cell.fill.solid(); cell.fill.fore_color.rgb=RGBColor(34,61,84)
    for r,row in enumerate(rows,1):
        for c,value in enumerate(row):
            cell=table.cell(r,c); cell.text=value; cell.fill.solid(); cell.fill.fore_color.rgb=PANEL if r%2 else PANEL_2
    for r in range(len(rows)+1):
        for c in range(3):
            cell=table.cell(r,c); cell.margin_left=Inches(.1); cell.margin_right=Inches(.06)
            cell.vertical_anchor=MSO_ANCHOR.MIDDLE
            for p in cell.text_frame.paragraphs:
                for run in p.runs: set_text_style(run, 12 if r else 13, TEXT if r else CYAN, r==0)
    add_text(slide, "选择原则：CLI 优先于大规模 MCP；Skills 承载流程；Hooks 承载必须执行的规则；Subagents 只用于真正并行。",
             0.85, 6.3, 11.65, 0.46, 14, MUTED, True, PP_ALIGN.CENTER)
    add_footer(slide, 5, "来源：[1] Tools · Skills · MCP · Hooks · Subagents")


def slide_6(prs):
    slide = new_slide(prs); add_header(slide, 6, "权限与安全架构", "Agent 能力越强，边界越要前置")
    stages=[("模型提出动作",CYAN),("权限模式",BLUE),("Allow / Ask / Deny",PURPLE),("Sandbox",RED),("执行与检查点",GREEN)]
    for i,(label,color) in enumerate(stages):
        x=0.65+i*2.55
        add_box(slide,x,1.55,2.1,0.9,label,"",color,15,11)
        if i<len(stages)-1: add_connector(slide,x+2.1,2.0,x+2.55,2.0,color)
    risks=[
        ("Prompt Injection","恶意文本诱导读取或上传数据"),
        ("Shell Blast Radius","命令可影响数据库、云和远程系统"),
        ("MCP Supply Chain","第三方服务器可能执行不受信任代码"),
        ("Bypass Permissions","跳过确认会移除关键人工门禁"),
    ]
    for idx,(title,body) in enumerate(risks):
        col,row=idx%2,idx//2
        add_box(slide,0.85+col*6.1,3.05+row*1.45,5.6,1.12,title,body,RED if idx<2 else AMBER,15,12)
    add_text(slide,"最小权限 · 隔离环境 · 明确拒绝规则 · Git/检查点 · 网络与凭据审计",
             1.0,6.22,11.3,.45,16,GREEN,True,PP_ALIGN.CENTER)
    add_footer(slide, 6, "来源：[2] Claude Code Security")


def slide_7(prs):
    slide = new_slide(prs); add_header(slide, 7, "适用场景矩阵", "优先选择可验证、可回滚、可用 CLI 完成的任务")
    scenarios=[
        ("跨文件功能开发","高","理解仓库并执行测试闭环",GREEN),
        ("Bug 定位与修复","高","观察 → 修改 → 复测",GREEN),
        ("重构与迁移","高","计划、分阶段执行、子 Agent",GREEN),
        ("PR / 安全审查","高","结合差异、代码和测试证据",GREEN),
        ("文档与研究","高","检索资料并生成交付物",CYAN),
        ("数据与脚本自动化","中高","适合结果可验证的 CLI 任务",CYAN),
        ("低延迟聊天 API","低","Harness 启动和上下文开销较大",AMBER),
        ("公共多租户执行","高风险","权限、凭据和额度难隔离",RED),
    ]
    for idx,(name,rating,reason,color) in enumerate(scenarios):
        col,row=idx%2,idx//2; x=.62+col*6.25; y=1.32+row*1.32
        shape=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(x),Inches(y),Inches(5.9),Inches(1.02)); fill_shape(shape,PANEL,color)
        add_text(slide,name,x+.16,y+.1,2.15,.3,14,TEXT,True)
        add_text(slide,rating,x+2.35,y+.1,.72,.3,13,color,True,PP_ALIGN.CENTER)
        add_text(slide,reason,x+3.15,y+.08,2.55,.55,11,MUTED)
    add_footer(slide, 7, "判断标准：是否需要行动、是否能验证、是否可回滚、权限是否可控")


def slide_8(prs):
    slide = new_slide(prs); add_header(slide, 8, "上下文、缓存与性能", "真正昂贵的是不断增长的上下文，而不是消息计数")
    layers=[("用户提示",CYAN),("会话历史",BLUE),("文件与日志",PURPLE),("工具定义/结果",AMBER),("CLAUDE.md / Memory",GREEN)]
    for idx,(label,color) in enumerate(layers):
        y=1.35+idx*.82; w=4.6-idx*.35; x=.75+idx*.17
        shape=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(.62)); fill_shape(shape,color,color)
        add_text(slide,label,x,y+.12,w,.25,12,BG,True,PP_ALIGN.CENTER)
    add_text(slide,"每一轮都会重新携带有效上下文",.7,5.72,4.7,.35,14,TEXT,True,PP_ALIGN.CENTER)
    add_box(slide,5.65,1.35,3.15,1.35,"缓存命中","重复前缀按更低价格读取；长系统提示和稳定上下文收益最大。",GREEN,17,12)
    add_box(slide,9.15,1.35,3.15,1.35,"缓存失效","工具定义变化、Compaction 和上下文重写会触发重新写入。",RED,17,12)
    add_box(slide,5.65,3.1,3.15,1.35,"性能驱动","模型、输出长度、工具次数、并发 Agent、网络和缓存状态。",CYAN,17,12)
    add_box(slide,9.15,3.1,3.15,1.35,"优化动作","/clear、/compact、裁剪日志、精简规则、关闭无用 MCP。",BLUE,17,12)
    add_text(slide,"多 Agent 各自拥有上下文，Token 用量大致随活跃 Agent 数和运行时长增长。",
             5.8,5.35,6.35,.6,15,AMBER,True,PP_ALIGN.CENTER)
    add_footer(slide, 8, "来源：[3] Manage costs · Prompt cache statistics")


def slide_9(prs):
    slide = new_slide(prs); add_header(slide, 9, "成本模型", "模型价格只是起点；缓存、上下文和并发决定实际账单")
    chart_data=CategoryChartData(); chart_data.categories=["Haiku 5.5","Sonnet 5.5","Opus 5.5","Fable 5.2"]
    chart_data.add_series("输入 $/MTok",(0.1,2,4,8)); chart_data.add_series("输出 $/MTok",(0.5,10,20,40))
    chart=slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Inches(.65),Inches(1.35),Inches(6.35),Inches(4.55),chart_data).chart
    chart.has_legend=True; chart.legend.position=XL_LEGEND_POSITION.BOTTOM; chart.legend.include_in_layout=False
    chart.value_axis.has_major_gridlines=True; chart.value_axis.maximum_scale=45
    chart.category_axis.tick_labels.font.name=FONT; chart.category_axis.tick_labels.font.size=Pt(10); chart.category_axis.tick_labels.font.color.rgb=TEXT
    chart.value_axis.tick_labels.font.name=FONT; chart.value_axis.tick_labels.font.size=Pt(9); chart.value_axis.tick_labels.font.color.rgb=MUTED
    colors=[CYAN,PURPLE]
    for idx,series in enumerate(chart.series):
        series.format.fill.solid(); series.format.fill.fore_color.rgb=colors[idx]
    add_box(slide,7.45,1.35,2.35,1.42,"$13 / 活跃日","官方企业部署观察均值",CYAN,22,12)
    add_box(slide,10.15,1.35,2.35,1.42,"$150–250 / 月","每位开发者参考区间",PURPLE,20,12)
    add_box(slide,7.45,3.05,5.05,1.45,"90% 用户 < $30 / 活跃日","统计参考，不是价格承诺；订阅 Estimated cost 也不是实际账单。",GREEN,20,12)
    add_text(slide,"总成本 = 输入 + 输出 + Cache Write + Cache Read + 工具 + 数据驻留 + 并发 Agent",
             7.55,5.05,4.85,.72,14,AMBER,True,PP_ALIGN.CENTER)
    add_footer(slide, 9, "来源：[3] Claude Code costs · [4] Claude model pricing")


def slide_10(prs):
    slide = new_slide(prs); add_header(slide, 10, "选型与落地建议", "CLI Agent 与直接 API 分层使用")
    add_box(slide,.65,1.28,5.9,2.3,"选择 Claude Code", "• 需要访问项目文件和终端\n• 需要多轮执行与验证\n• 任务可审查、可中断、可回滚\n• Git、测试、构建和工具是核心",CYAN,20,14)
    add_box(slide,6.78,1.28,5.9,2.3,"选择直接 API", "• 高吞吐、低延迟、无状态\n• 标准 tool_use / tool_result\n• 精确缓存、thinking 和 API 参数\n• 多租户隔离与服务端扩缩容",PURPLE,20,14)
    steps=["小范围试点","权限与 Sandbox","真实任务基线","沉淀 Skills / Hooks","预算、监控与审计"]
    for idx,step in enumerate(steps):
        x=.75+idx*2.5
        shape=slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE,Inches(x),Inches(4.28),Inches(2.1),Inches(.82)); fill_shape(shape,PANEL,GREEN if idx==4 else BLUE)
        add_text(slide,f"{idx+1}. {step}",x,4.5,2.1,.25,12,TEXT,True,PP_ALIGN.CENTER)
        if idx<4: add_connector(slide,x+2.1,4.69,x+2.5,4.69,BLUE,1.5)
    add_text(slide,"不要强求一种接口覆盖所有场景：复杂 Agent 工作交给 Harness，高并发标准调用交给 API。",
             1.0,5.65,11.3,.55,17,AMBER,True,PP_ALIGN.CENTER)
    add_text(slide,"资料：[1] How Claude Code works  [2] Security  [3] Costs  [4] Model pricing  [5] Usage limits",
             .75,6.52,11.85,.32,9,MUTED,False,PP_ALIGN.CENTER)
    add_footer(slide, 10, "结论：能力来自 Harness，效率来自上下文治理，安全来自明确边界")


def build_deck(output: Path):
    prs=Presentation(); prs.slide_width=SLIDE_W; prs.slide_height=SLIDE_H
    for builder in (slide_1,slide_2,slide_3,slide_4,slide_5,slide_6,slide_7,slide_8,slide_9,slide_10):
        builder(prs)
    if len(prs.slides)!=10:
        raise RuntimeError(f"expected 10 slides, got {len(prs.slides)}")
    output.parent.mkdir(parents=True,exist_ok=True)
    prs.save(output)
    with zipfile.ZipFile(output) as archive:
        bad=archive.testzip()
        if bad:
            raise RuntimeError(f"corrupt PPTX member: {bad}")
        slide_xml=[name for name in archive.namelist() if name.startswith('ppt/slides/slide') and name.endswith('.xml')]
        if len(slide_xml)!=10:
            raise RuntimeError(f"expected 10 slide XML files, got {len(slide_xml)}")
    print(f"created={output}")
    print("slides=10")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    args=parser.parse_args()
    build_deck(args.output)


if __name__=='__main__':
    main()
