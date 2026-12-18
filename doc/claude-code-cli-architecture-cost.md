# Claude Code CLI：架构、场景与成本

> 资料截止：2026-12-18。本文是 10 页演示文稿的详细文字版，信息来自 Anthropic 官方 Claude Code 与 Claude Platform 文档。

## 第 1 页：封面

**主题：** Claude Code CLI：Agent 架构、适用场景与成本模型

**核心问题：**

- Claude Code 与普通聊天模型有什么不同？
- Agent 循环、工具、上下文和安全边界如何协同？
- 哪些任务适合交给 Claude Code？
- 订阅与 API 模式的成本如何理解？

## 第 2 页：执行摘要

Claude Code 是运行在终端、IDE、桌面端和云环境中的 Agent Harness。模型负责理解与决策，Harness 负责提供上下文、工具、权限、会话和验证闭环。

六个结论：

1. **不是单次补全工具**：核心是“收集上下文 → 执行动作 → 验证结果”的循环。
2. **工具决定行动能力**：文件、搜索、Shell、Web、代码智能、MCP 和子 Agent 构成执行面。
3. **上下文决定质量和成本**：长会话、文件内容、命令输出和工具定义都会持续占用 Token。
4. **权限决定风险上限**：Manual、Auto、Plan、Accept Edits、Sandbox 和规则共同限制操作。
5. **适合可验证任务**：代码修改、测试修复、迁移、文档、研究和仓库级自动化效果最好。
6. **成本高度依赖工作方式**：模型、上下文、缓存命中、并发 Agent 和任务长度比请求次数更重要。

## 第 3 页：整体架构

```mermaid
flowchart LR
    User["用户 / IDE / CI"]
    Harness["Claude Code Harness"]
    Context["上下文管理"]
    Model["Claude 模型"]
    Tools["文件 / Shell / Web / MCP"]
    Safety["权限 / Sandbox / Hooks"]
    Project["代码仓库与外部系统"]

    User --> Harness
    Harness --> Context --> Model
    Model --> Harness
    Harness --> Safety --> Tools --> Project
    Project --> Tools --> Harness
```

架构分层：

| 层 | 职责 |
|---|---|
| 交互层 | 终端、IDE、Desktop、Web、Remote Control、CI |
| Harness | Agent 循环、会话、工具调度、结果流式输出 |
| 模型层 | 任务理解、计划、代码推理、工具选择、结果判断 |
| 工具层 | Read/Edit/Bash/Glob/Grep/Web/MCP/子 Agent |
| 上下文层 | 对话、文件、命令输出、CLAUDE.md、Memory、Skills |
| 安全层 | 权限模式、允许/拒绝规则、Sandbox、Hooks、审计 |
| 执行环境 | 本机、Anthropic 云 VM、自托管环境、Remote Control |

## 第 4 页：Agent 循环

```mermaid
flowchart LR
    Prompt["任务"] --> Gather["收集上下文"]
    Gather --> Decide["模型决策"]
    Decide --> Act["调用工具"]
    Act --> Observe["读取结果"]
    Observe --> Verify{验证通过?}
    Verify -->|否| Gather
    Verify -->|是| Result["交付结果"]
    User["用户纠偏"] -.-> Gather
```

典型代码修复流程：

1. 运行测试确认失败；
2. 搜索相关代码和调用链；
3. 阅读实现、配置和历史；
4. 修改文件；
5. 重新执行测试、静态检查和构建；
6. 根据新结果继续修复；
7. 汇报变更、验证和剩余风险。

Agent 循环的价值在于每一步都根据上一步的新信息重新决策，而不是一次性生成整段答案。

## 第 5 页：工具与扩展体系

| 类别 | 能力 | 典型用途 |
|---|---|---|
| 文件工具 | 读取、编辑、新建、重构 | 跨文件功能开发 |
| 搜索工具 | 文件匹配、正则搜索、符号定位 | 理解陌生代码库 |
| 执行工具 | Shell、测试、构建、Git | 验证和自动化 |
| Web 工具 | 搜索、抓取文档 | 调研依赖和错误 |
| MCP | 连接数据库、工单、监控等外部服务 | 企业系统集成 |
| Skills | 按需加载领域流程 | 固化团队最佳实践 |
| Hooks | 工具调用前后执行确定性规则 | 安全门禁、格式化、审计 |
| Subagents | 独立上下文并行处理 | 大规模搜索、评审、分工 |

选择原则：

- 优先使用本机 CLI，通常比大量 MCP 工具定义更节省上下文；
- Skills 适合可复用工作流；
- Hooks 适合必须确定执行的规则；
- Subagents 只用于真正可并行或会淹没主上下文的任务。

## 第 6 页：权限与安全架构

```mermaid
flowchart TD
    Action["模型提出动作"] --> Mode{权限模式}
    Mode -->|Plan| ReadOnly["只分析和计划"]
    Mode -->|Manual| Ask["高风险动作询问用户"]
    Mode -->|Auto| Classifier["安全分类器判断"]
    Mode -->|Accept Edits| Edit["自动文件编辑"]
    Ask --> Rules["Allow / Ask / Deny 规则"]
    Classifier --> Rules
    Edit --> Rules
    Rules --> Sandbox["文件系统和网络 Sandbox"]
    Sandbox --> Execute["执行工具"]
    Execute --> Checkpoint["文件检查点 / Git"]
```

主要风险：

- Prompt Injection 诱导读取或上传敏感数据；
- Shell 命令影响数据库、云资源和远程系统；
- 项目 MCP 配置加载不受信任程序；
- `--dangerously-skip-permissions` 绕过人工确认；
- 公开 Gateway 放大账号权限和额度风险。

安全建议：最小权限、隔离环境、明确 deny 规则、审查网络访问、使用 Git/检查点、对第三方 MCP 做供应链审计。

## 第 7 页：典型应用场景

| 场景 | 适配度 | 原因 |
|---|---:|---|
| 跨文件功能开发 | 高 | 能理解仓库并执行测试闭环 |
| Bug 定位与修复 | 高 | 可运行、观察、修改、复测 |
| 大规模重构和迁移 | 高 | 支持计划、分阶段执行和子 Agent |
| PR 审查和安全审计 | 高 | 能结合差异、代码和测试证据 |
| 文档、报告、演示生成 | 高 | 可研究资料并生成文件 |
| 数据分析和脚本自动化 | 中高 | 适合 CLI 可完成且结果可验证的任务 |
| 纯低延迟聊天 | 低 | Harness 启动和工具上下文开销较大 |
| 高吞吐无状态 API | 低 | 更适合直接 Messages API |
| 强实时控制系统 | 低 | 推理延迟和非确定性不合适 |
| 未隔离的公共多租户执行 | 高风险 | 工具权限和凭据边界难控制 |

## 第 8 页：上下文、缓存与性能

每轮请求的输入不只是用户提示词：

```text
系统提示 + 会话历史 + CLAUDE.md + Memory + 文件内容
+ 工具定义 + 工具结果 + Skills + MCP 元数据
```

主要成本驱动：

- 会话越长，每轮携带的历史越多；
- 大文件、构建日志和命令输出会迅速填满上下文；
- 多 Agent 各自拥有上下文，成本近似随活跃 Agent 数量增长；
- MCP 工具定义和服务器说明占用上下文；
- Compaction 会压缩历史，但可能丢失早期细节；
- Prompt Cache 显著降低重复前缀成本，但缓存失效会产生重新写入费用。

优化方式：任务切换时 `/clear`，长任务 `/compact`，缩短 CLAUDE.md，按任务选模型，裁剪日志，减少无用 MCP，把确定性预处理放到 Hooks。

## 第 9 页：成本模型

### API 基础价格（每百万 Token）

| 模型 | 输入 | 输出 | Cache Read |
|---|---:|---:|---:|
| Haiku 5.5（≤100K 输入） | $0.10 | $0.50 | $0.01 |
| Sonnet 5.5 | $2 | $10 | $0.10 |
| Opus 5.5 | $4 | $20 | $0.20 |
| Fable 5.2 | $8 | $40 | $0.20 |

### Claude Code 企业用量参考

Anthropic 官方成本文档给出的企业部署观察值：

- 每位开发者每个活跃日平均约 **$13**；
- 每位开发者每月约 **$150–250**；
- 90% 用户每个活跃日低于 **$30**。

这些数字是统计参考，不是价格承诺。订阅用户看到的 Estimated cost 是按 API 列表价估算，不等于订阅账单。

成本公式：

```text
总成本 = 普通输入 + 输出 + 缓存写入 + 缓存读取
       + 服务端工具 + 数据驻留溢价 + 多 Agent 并发
```

## 第 10 页：选型与落地建议

### 选择 Claude Code

适用于任务需要：

- 访问项目文件和终端；
- 多轮执行与验证；
- Git、测试、构建和外部工具；
- 人工可中断、可审查、可恢复的 Agent 循环。

### 选择直接 API

适用于任务需要：

- 高吞吐、低延迟、无状态调用；
- 标准 `tool_use` / `tool_result` 客户端工具循环；
- 精确缓存控制、thinking blocks 和 API 参数；
- 多租户隔离和可预测的服务端扩缩容。

### 建议落地路径

1. 从单仓库、低风险任务试点；
2. 建立权限、Sandbox 和凭据边界；
3. 用真实任务测量成功率、延迟和 Token；
4. 把高频流程沉淀为 Skills 和 Hooks；
5. 对团队设置预算、并发、监控和审计；
6. CLI Agent 与直接 API 分层使用，不强求一种接口覆盖所有场景。

## 主要资料

- [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works)
- [Claude Code Security](https://code.claude.com/docs/en/security)
- [Manage Claude Code costs](https://code.claude.com/docs/en/costs)
- [Claude model pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- [Claude usage limits](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)

本文对官方资料进行了概括和转述。Content was rephrased for compliance with licensing restrictions.
