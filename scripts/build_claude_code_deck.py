#!/usr/bin/env python3
"""Build the 8-slide claudecodeproxy evaluation deck."""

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
BG = RGBColor(7, 14, 28)
PANEL = RGBColor(18, 30, 51)
PANEL_ALT = RGBColor(25, 41, 67)
TEXT = RGBColor(238, 245, 255)
MUTED = RGBColor(154, 173, 202)
CYAN = RGBColor(57, 216, 224)
BLUE = RGBColor(86, 148, 255)
PURPLE = RGBColor(178, 124, 255)
GREEN = RGBColor(76, 211, 139)
AMBER = RGBColor(255, 191, 91)
RED = RGBColor(255, 104, 121)

SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def style_run(run, size=18, color=TEXT, bold=False):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.font.bold = bold
    props = run._r.get_or_add_rPr()
    east_asian = props.find(qn("a:ea"))
    if east_asian is None:
        east_asian = OxmlElement("a:ea")
        props.append(east_asian)
    east_asian.set("typeface", FONT)


def color_shape(shape, fill, line=None):
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    shape.line.color.rgb = line or fill
    shape.line.width = Pt(1.2)


def add_text(slide, text, x, y, w, h, size=18, color=TEXT, bold=False,
             align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.margin_left = Inches(0.07)
    frame.margin_right = Inches(0.07)
    frame.margin_top = Inches(0.05)
    frame.margin_bottom = Inches(0.04)
    frame.vertical_anchor = valign
    frame.word_wrap = True
    paragraph = frame.paragraphs[0]
    paragraph.alignment = align
    run = paragraph.add_run()
    run.text = text
    style_run(run, size, color, bold)
    return box


def add_box(slide, x, y, w, h, title, body="", accent=CYAN,
            title_size=17, body_size=12):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h)
    )
    color_shape(shape, PANEL, accent)
    add_text(slide, title, x + 0.15, y + 0.11, w - 0.3, 0.38,
             title_size, accent, True)
    if body:
        add_text(slide, body, x + 0.15, y + 0.52, w - 0.3, h - 0.6,
                 body_size, TEXT)
    return shape


def add_header(slide, number, title, subtitle=""):
    add_text(slide, f"{number:02d}", 0.45, 0.27, 0.6, 0.35, 13, CYAN, True)
    add_text(slide, title, 1.0, 0.18, 11.7, 0.55, 26, TEXT, True)
    if subtitle:
        add_text(slide, subtitle, 1.02, 0.7, 11.5, 0.3, 11, MUTED)
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0.45), Inches(1.06), Inches(12.35), Inches(0.02)
    )
    color_shape(line, RGBColor(47, 68, 98))


def add_footer(slide, number, source=""):
    add_text(slide, source, 0.48, 7.10, 11.6, 0.2, 8, MUTED)
    add_text(slide, str(number), 12.25, 7.07, 0.5, 0.22, 9, MUTED, True, PP_ALIGN.RIGHT)


def add_connector(slide, x1, y1, x2, y2, color=CYAN):
    line = slide.shapes.add_connector(
        MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2)
    )
    line.line.color.rgb = color
    line.line.width = Pt(2)
    line.line.end_arrowhead = True


def new_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG
    return slide


def apply_table_style(table, header_color=CYAN, font_size=11):
    for row in range(len(table.rows)):
        for col in range(len(table.columns)):
            cell = table.cell(row, col)
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor(34, 58, 84) if row == 0 else (PANEL if row % 2 else PANEL_ALT)
            cell.margin_left = Inches(0.08)
            cell.margin_right = Inches(0.05)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            for paragraph in cell.text_frame.paragraphs:
                paragraph.alignment = PP_ALIGN.LEFT
                for run in paragraph.runs:
                    style_run(run, font_size + 1 if row == 0 else font_size,
                              header_color if row == 0 else TEXT, row == 0)


def slide_1(prs):
    slide = new_slide(prs)
    glow = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(9.5), Inches(-1.2), Inches(5), Inches(5))
    glow.fill.solid(); glow.fill.fore_color.rgb = RGBColor(20, 67, 91); glow.line.fill.background()
    add_text(slide, "CLAUDE CODE CLI PROXY", 0.72, 0.62, 6.8, 0.4, 15, CYAN, True)
    add_text(slide, "Claude 订阅 API 化评估", 0.68, 1.28, 8.15, 0.78, 35, TEXT, True)
    add_text(slide, "技术可行 · 成本可降 · 场景受限", 0.72, 2.18, 8.2, 0.48, 20, AMBER, True)
    add_box(slide, 8.9, 1.45, 3.55, 3.05, "核心结论",
            "通过 Proxy 将 Claude 订阅转换为 API 风格接口以节省成本，技术上可行；但受额度、协议能力、安全和条款约束，只适用于特定场景。",
            CYAN, 19, 15)
    labels = [("Anthropic API 风格", BLUE), ("Claude 订阅额度", GREEN), ("Go 单体代理", PURPLE)]
    for idx, (label, color) in enumerate(labels):
        x = 0.72 + idx * 2.45
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(3.55), Inches(2.18), Inches(0.58))
        color_shape(shape, PANEL, color)
        add_text(slide, label, x, 3.70, 2.18, 0.24, 12, color, True, PP_ALIGN.CENTER)
    add_text(slide, "120/120 成功 · 单批 API 等价 $2.42–$2.73 · 每月约 8–9 批接近 Pro 盈亏平衡", 0.72, 5.25, 8.0, 0.58, 15, AMBER, True)
    add_text(slide, "2026-12 · 实测决策版", 0.72, 6.48, 4.0, 0.3, 11, MUTED)
    add_footer(slide, 1, "项目：nimysan/claudecodeproxy")


def slide_architecture(prs):
    slide = new_slide(prs)
    add_header(slide, 8, "系统架构", "HTTP 请求被转换为每请求一个 Claude CLI 进程")
    add_box(slide, 0.55, 2.05, 1.75, 1.25, "客户端", "Anthropic SDK\nLiteLLM\n本地程序", CYAN, 17, 12)
    add_box(slide, 2.75, 1.72, 2.15, 1.9, "claudecodeproxy", "路由与校验\n消息转换\nSSE / 错误解析", BLUE, 18, 12)
    add_box(slide, 5.35, 1.72, 2.15, 1.9, "Claude CLI", "claude -p\n模型 / effort\n工具白名单", PURPLE, 18, 12)
    add_box(slide, 7.95, 1.72, 2.05, 1.9, "认证", "订阅 OAuth\n或 Console API", GREEN, 18, 12)
    add_box(slide, 10.45, 2.05, 2.25, 1.25, "Anthropic", "模型推理\n额度与限流", AMBER, 17, 12)
    for x1, x2 in [(2.3, 2.75), (4.9, 5.35), (7.5, 7.95), (10.0, 10.45)]:
        add_connector(slide, x1, 2.68, x2, 2.68)
    add_box(slide, 1.05, 4.3, 3.45, 1.3, "Messages 转换",
            "多轮消息压成单个提示词；图片和文档落盘后通过 --add-dir 提供给 CLI。", CYAN, 16, 12)
    add_box(slide, 4.95, 4.3, 3.45, 1.3, "每请求新进程",
            "隔离简单，但带来 2–3 秒以上基础启动延迟和宿主机进程开销。", PURPLE, 16, 12)
    add_box(slide, 8.85, 4.3, 3.45, 1.3, "共享额度",
            "所有客户端共用宿主机 Claude 账号的五小时和每周额度。", RED, 16, 12)
    add_text(slide, "默认无客户端 Key，仅监听 127.0.0.1；公开部署必须补鉴权、TLS、限流和隔离。",
             1.0, 6.1, 11.3, 0.42, 15, RED, True, PP_ALIGN.CENTER)
    add_footer(slide, 8, "实测接口：/v1/messages · /v1/models · /health")


def slide_capabilities(prs):
    slide = new_slide(prs)
    add_header(slide, 7, "能力验证", "实测通过、部分支持和明确不支持")
    rows = [
        ("文本 / SSE", "通过", "三种 5.5 模型与完整流式事件"),
        ("图片 / 文档", "通过", "图片识别与文档 Token 读取成功"),
        ("音频", "部分", "文件可传递；转写依赖宿主机工具"),
        ("模型配置", "通过", "JSON 注册表，运行时覆盖"),
        ("effort / 缓存统计", "通过", "CLI effort；返回 cache create/read"),
        ("服务端工具 / MCP", "通过", "启动参数固定白名单"),
        ("客户端 tools", "不支持", "Strands 工具 Agent 返回 400"),
        ("thinking / cache_control", "不支持", "CLI 无法完整模拟原生结构"),
    ]
    table = slide.shapes.add_table(len(rows)+1, 3, Inches(0.65), Inches(1.34), Inches(12.0), Inches(5.25)).table
    widths = [2.65, 1.55, 7.8]
    for idx, width in enumerate(widths): table.columns[idx].width = Inches(width)
    for col, text in enumerate(("能力", "状态", "验证结果")): table.cell(0, col).text = text
    for row_idx, row in enumerate(rows, 1):
        for col_idx, value in enumerate(row): table.cell(row_idx, col_idx).text = value
    apply_table_style(table, CYAN, 11)
    for row_idx, status in enumerate([r[1] for r in rows], 1):
        color = GREEN if status == "通过" else (AMBER if status == "部分" else RED)
        for run in table.cell(row_idx, 1).text_frame.paragraphs[0].runs:
            run.font.color.rgb = color; run.font.bold = True
    add_footer(slide, 7, "模型 ID 可配置，不代表当前订阅账号拥有每个受限模型的访问权")


def slide_performance(prs):
    slide = new_slide(prs)
    add_header(slide, 6, "性能与容量", "实测延迟和订阅额度边界")
    data = CategoryChartData()
    data.categories = ["简单", "中等", "复杂", "多模态"]
    data.add_series("Haiku 5.5", (3.1, 10.1, 32.2, 4.9))
    data.add_series("Sonnet 5.5", (4.0, 11.3, 39.3, 6.9))
    data.add_series("Opus 5.5", (3.1, 15.2, 41.7, 8.7))
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.65), Inches(1.35), Inches(7.15), Inches(4.85), data).chart
    chart.has_legend = True; chart.legend.position = XL_LEGEND_POSITION.BOTTOM; chart.legend.include_in_layout = False
    chart.value_axis.has_major_gridlines = True; chart.value_axis.maximum_scale = 50
    chart.category_axis.tick_labels.font.name = FONT; chart.category_axis.tick_labels.font.size = Pt(11); chart.category_axis.tick_labels.font.color.rgb = TEXT
    chart.value_axis.tick_labels.font.name = FONT; chart.value_axis.tick_labels.font.size = Pt(9); chart.value_axis.tick_labels.font.color.rgb = MUTED
    for idx, color in enumerate((CYAN, PURPLE, AMBER)):
        chart.series[idx].format.fill.solid(); chart.series[idx].format.fill.fore_color.rgb = color
    add_text(slide, "成功请求平均延迟（秒）", 2.0, 1.2, 4.5, 0.3, 12, MUTED, True, PP_ALIGN.CENTER)
    add_box(slide, 8.25, 1.35, 4.25, 1.4, "固定基准", "并发 4，120/120 成功；总耗时 457.8 秒。", GREEN, 18, 13)
    add_box(slide, 8.25, 3.0, 4.25, 1.65, "总体延迟", "平均 15.04 秒；P50 8.84 秒；P95 41.70 秒；P99 44.95 秒。", BLUE, 18, 13)
    add_box(slide, 8.25, 4.9, 4.25, 1.3, "额度结论", "本轮未触发 429，不能据此推导完整五小时容量；饱和测试已确认额度耗尽会返回 429。", AMBER, 18, 12)
    add_footer(slide, 6, "固定规模测试用于模型、任务和成本对比；完整窗口容量需要单独跑到首次 429")


def slide_cost(prs):
    slide = new_slide(prs)
    add_header(slide, 5, "成本与额度经济性", "API 等价价值可测，但订阅不是固定 Token 包")
    data = CategoryChartData()
    data.categories = ["Haiku", "Sonnet", "Opus"]
    data.add_series("API 等价费用 $", (0.059, 0.857, 1.659))
    chart = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.65), Inches(1.45), Inches(5.7), Inches(4.45), data).chart
    chart.has_legend = False; chart.value_axis.has_major_gridlines = True; chart.value_axis.maximum_scale = 2.0
    chart.category_axis.tick_labels.font.name = FONT; chart.category_axis.tick_labels.font.size = Pt(11); chart.category_axis.tick_labels.font.color.rgb = TEXT
    chart.value_axis.tick_labels.font.name = FONT; chart.value_axis.tick_labels.font.size = Pt(9); chart.value_axis.tick_labels.font.color.rgb = MUTED
    chart.series[0].format.fill.solid(); chart.series[0].format.fill.fore_color.rgb = PURPLE
    add_box(slide, 6.75, 1.45, 2.55, 1.25, "$2.42–$2.73", "120 个成功请求的 API 等价费用", CYAN, 22, 11)
    add_box(slide, 9.65, 1.45, 2.55, 1.25, "8–9 批/月", "接近 Pro $20 的盈亏平衡点", AMBER, 22, 11)
    add_box(slide, 6.75, 3.05, 5.45, 1.4, "Token 实测", "输出 207,619；缓存写入 207,585；缓存读取 740,793；平均每请求约 $0.020–$0.023。", GREEN, 17, 12)
    add_box(slide, 6.75, 4.8, 5.45, 1.35, "结果边界", "本轮没有跑到五小时 429，因此反映单批任务成本，不代表完整订阅窗口价值。", RED, 17, 12)
    add_footer(slide, 5, "费用区间：下限按 5 分钟 Cache Write，上限按 1 小时 Cache Write")


def slide_use_cases(prs):
    slide = new_slide(prs)
    add_header(slide, 2, "适用场景", "调用方可信、任务容忍秒级延迟、允许额度重置期间不可用")
    cards = [
        ("本地开发脚本", "高", "直接调用本机代理", GREEN),
        ("个人模型调用", "高", "Anthropic SDK / curl", GREEN),
        ("LiteLLM 备用后端", "中高", "低成本、非唯一生产后端", CYAN),
        ("文档与报告生成", "高", "CLI 完成任务并返回文件", GREEN),
        ("图片与文档问答", "高", "base64 内容块", CYAN),
        ("可信内部自动化", "中", "补鉴权、限流和工具白名单", AMBER),
    ]
    for idx, (title, rating, body, color) in enumerate(cards):
        col, row = idx % 2, idx // 2
        x, y = 0.65 + col * 6.15, 1.35 + row * 1.68
        add_box(slide, x, y, 5.75, 1.35, title, body, color, 17, 12)
        add_text(slide, rating, x + 4.72, y + 0.13, 0.72, 0.28, 13, color, True, PP_ALIGN.CENTER)
    add_box(slide, 1.05, 6.15, 11.15, 0.62, "共通前提",
            "个人或小团队 · 本机或可信网络 · 只要求最终结果 · 不依赖标准客户端工具循环",
            BLUE, 14, 11)
    add_footer(slide, 2, "优先用于低到中频、可容忍额度窗口的任务")


def slide_constraints(prs):
    slide = new_slide(prs)
    add_header(slide, 3, "限制与风险", "决定哪些场景不能使用 CLI Proxy")
    add_box(slide, 0.65, 1.32, 5.95, 4.95, "主要劣势",
            "• 每请求启动 CLI，基础延迟约 2–3 秒以上\n"
            "• 五小时/每周额度动态且不可预测\n"
            "• 多轮消息被压成提示词，不是原生会话\n"
            "• max_tokens 无法由 CLI 严格限制\n"
            "• 客户端 tools / thinking / cache_control 不兼容\n"
            "• 默认无客户端鉴权、租户隔离和 TLS\n"
            "• --dangerously-skip-permissions 风险高\n"
            "• CLI 版本和本机配置会影响行为",
            RED, 20, 15)
    add_box(slide, 6.83, 1.32, 5.85, 4.95, "不适用场景",
            "• 公网多租户 API\n"
            "• 有 SLA 的生产服务\n"
            "• 高频、低延迟实时聊天\n"
            "• Strands / LangChain 客户端工具循环\n"
            "• 精确 Token 上限和成本预算\n"
            "• 强审计、数据驻留和合规场景\n"
            "• 大规模并发批处理\n"
            "• 依赖原生 tool_use / tool_result 的 Agent",
            AMBER, 20, 15)
    add_footer(slide, 3, "核心风险：权限边界不够强，容量边界不可预测，API 语义不完整")


def slide_deployment(prs):
    slide = new_slide(prs)
    add_header(slide, 9, "部署依赖与设备限制", "Claude Code CLI 对运行主机有明确要求")
    add_box(slide, 0.65, 1.28, 5.75, 2.6, "官方运行要求",
            "• macOS 13+；Windows 10 1809+ / Server 2019+\n"
            "• Ubuntu 20.04+、Debian 10+、Alpine 3.19+\n"
            "• x64 或 ARM64 处理器\n"
            "• 至少 4 GB RAM\n"
            "• 可用互联网连接和标准 Shell\n"
            "• 位于 Anthropic 支持地区",
            CYAN, 19, 13)
    add_box(slide, 6.75, 1.28, 5.9, 2.6, "代理附加依赖",
            "• 可安装并持续运行 Claude Code CLI\n"
            "• OAuth 或 Console API 登录\n"
            "• 支持多子进程和可写临时目录\n"
            "• 稳定 DNS、TLS 和出站网络\n"
            "• 工具模式需要 Git、ripgrep、Shell、MCP 等\n"
            "• 后台服务不能被系统随意回收",
            BLUE, 19, 13)
    add_box(slide, 0.65, 4.2, 5.75, 1.65, "Android TV / 盒子的限制",
            "Android 不是官方支持平台。ARM64 只满足 CPU 条件；Bionic libc、后台进程限制、OAuth、凭据存储、Shell 工具和更新机制仍可能不兼容。",
            RED, 18, 13)
    add_box(slide, 6.75, 4.2, 5.9, 1.65, "推荐部署方式",
            "电视或 Android 盒子只作为 HTTP 客户端；claudecodeproxy 和 Claude CLI 运行在受支持的 macOS、Windows、Linux 服务器或 NAS 主机。",
            GREEN, 18, 13)
    add_text(slide, "Android TV / 盒子", 0.95, 6.2, 2.1, 0.32, 13, RED, True, PP_ALIGN.CENTER)
    add_connector(slide, 3.1, 6.36, 5.0, 6.36, AMBER)
    add_text(slide, "局域网 HTTP", 3.25, 6.05, 1.55, 0.25, 10, MUTED, False, PP_ALIGN.CENTER)
    add_box(slide, 5.0, 5.92, 4.15, 0.88, "受支持的代理主机", "Claude CLI + claudecodeproxy", CYAN, 15, 11)
    add_connector(slide, 9.15, 6.36, 10.15, 6.36, GREEN)
    add_text(slide, "Anthropic", 10.25, 6.2, 1.6, 0.32, 13, GREEN, True, PP_ALIGN.CENTER)
    add_footer(slide, 9, "来源：Claude Code Setup · CPU 架构只是条件之一，操作系统和运行环境同样重要")


def slide_recommendation(prs):
    slide = new_slide(prs)
    add_header(slide, 4, "选型与推荐架构", "先确定任务边界，再选择 CLI Proxy 或正式 API")
    add_box(slide, 0.65, 1.25, 5.95, 2.05, "适合使用 CLI Proxy",
            "• 个人或小团队本地开发\n• 可信内网低到中频任务\n• 文本、图片、文档和报告生成\n• 只需要最终结果的自主任务\n• API 原型与模型评估",
            GREEN, 20, 14)
    add_box(slide, 6.8, 1.25, 5.85, 2.05, "应使用正式 API",
            "• 客户端工具调用和 Harness\n• 高吞吐、低延迟、可预测 SLA\n• 多租户鉴权、预算和审计\n• 精确 thinking / cache_control\n• 生产级扩缩容",
            PURPLE, 20, 14)
    add_text(slide, "推荐双后端", 0.75, 3.75, 2.0, 0.38, 17, CYAN, True)
    add_box(slide, 0.75, 4.25, 2.15, 1.05, "客户端 / LiteLLM", "统一模型入口", CYAN, 16, 12)
    diamond = slide.shapes.add_shape(MSO_SHAPE.DIAMOND, Inches(3.35), Inches(4.18), Inches(1.35), Inches(1.2)); color_shape(diamond, PANEL_ALT, BLUE)
    add_text(slide, "任务\n路由", 3.52, 4.45, 1.0, 0.48, 13, TEXT, True, PP_ALIGN.CENTER)
    add_box(slide, 5.25, 3.8, 3.0, 1.2, "Claude CLI Proxy", "低频 · 可信 · 最终结果", GREEN, 16, 12)
    add_box(slide, 5.25, 5.25, 3.0, 1.2, "Anthropic API", "Tools · SLA · 高吞吐", PURPLE, 16, 12)
    add_box(slide, 9.0, 4.45, 3.0, 1.25, "Claude Models", "统一模型能力\n不同认证与计费路径", AMBER, 16, 12)
    add_connector(slide, 2.9, 4.78, 3.35, 4.78)
    add_connector(slide, 4.7, 4.58, 5.25, 4.4, GREEN)
    add_connector(slide, 4.7, 4.98, 5.25, 5.85, PURPLE)
    add_connector(slide, 8.25, 4.4, 9.0, 4.95, GREEN)
    add_connector(slide, 8.25, 5.85, 9.0, 5.2, PURPLE)
    add_text(slide, "个人开发：推荐  |  内部自动化：补鉴权和限流  |  正式生产：API 优先",
             1.1, 6.62, 11.0, 0.34, 15, AMBER, True, PP_ALIGN.CENTER)
    add_footer(slide, 4, "结论：CLI Proxy 用于低频可信任务，标准 API 用于工具、SLA 和高吞吐")


def build_deck(output: Path):
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    for builder in (
        slide_1,
        slide_use_cases,
        slide_constraints,
        slide_recommendation,
        slide_cost,
        slide_performance,
        slide_capabilities,
        slide_architecture,
        slide_deployment,
    ):
        builder(prs)
    if len(prs.slides) != 9:
        raise RuntimeError(f"expected 9 slides, got {len(prs.slides)}")
    output.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output)
    with zipfile.ZipFile(output) as archive:
        if bad := archive.testzip():
            raise RuntimeError(f"corrupt PPTX member: {bad}")
        slides = [n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
        if len(slides) != 9:
            raise RuntimeError(f"expected 9 slide XML files, got {len(slides)}")
    print(f"created={output}")
    print("slides=9")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    build_deck(args.output)


if __name__ == "__main__":
    main()
