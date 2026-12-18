# claudecodeproxy：基于 Claude Code CLI 的模型代理评估

> 资料与实测截止：2026-12-18。本文件是 8 页演示文稿的详细文字版。

## 第 1 页：封面与结论

**主题：** claudecodeproxy：把 Claude Code 订阅包装成 Anthropic Messages API

**一句话结论：**

claudecodeproxy 适合个人、本机、可信环境中的低到中频模型调用，可以把 Claude Code 订阅能力接入 Anthropic SDK 或 LiteLLM；但它不是完整 Claude API，也不适合多租户、强 SLA、高吞吐或客户端工具调用场景。

关键判断：

- **价值：** 复用 Claude Code 登录与订阅额度，无需为每个本地程序配置真实 API Key；
- **代价：** 每次请求启动 CLI 进程，受到五小时/每周额度和 CLI 行为约束；
- **边界：** 文本、流式、图片、文档可用；标准 `tool_use/tool_result`、原生 thinking、精确 cache_control 不完整；
- **推荐：** 本地和可信自动化走 CLI Proxy；生产工具调用和高可用服务走正式 Anthropic API。

## 第 2 页：工作架构与请求链路

```mermaid
flowchart LR
    Client["Anthropic SDK / LiteLLM / 本地程序"]
    Proxy["claudecodeproxy<br/>127.0.0.1:3456"]
    Convert["请求校验与转换"]
    CLI["Claude Code CLI<br/>claude -p"]
    Login[("Claude 订阅 OAuth<br/>或 Console API")]
    Anthropic["Anthropic 服务"]

    Client -->|"/v1/messages"| Proxy
    Client -->|"/v1/models"| Proxy
    Proxy --> Convert
    Convert -->|"stdin + CLI flags"| CLI
    Login --> CLI
    CLI --> Anthropic
    Anthropic --> CLI
    CLI -->|"JSON / stream-json"| Proxy
    Proxy --> Client
```

请求步骤：

1. 接收 Anthropic Messages 风格 JSON；
2. 校验模型、消息、`max_tokens` 和支持的控制字段；
3. 把多轮消息压成一个 CLI 提示词；
4. 图片、文档等 base64 内容落盘为临时文件；
5. 启动独立 Claude CLI 进程；
6. 把 CLI 结果和 SSE 事件转换成 Anthropic 风格响应；
7. 返回 Token、缓存和错误信息并清理临时文件。

安全边界：客户端没有代理 Key；默认只监听本机；Claude CLI 使用宿主机账号和权限。

## 第 3 页：已验证能力

| 能力 | 状态 | 实测结论 |
|---|---:|---|
| 普通文本 | ✅ | Haiku、Sonnet、Opus 5.5 均返回正确结果 |
| SSE 流式 | ✅ | 完整 message/content/delta/stop 事件序列 |
| 图片 | ✅ | 测试图片正确识别为 cat |
| 文档 | ✅ | 正确读取附件中的指定 Token |
| 音频文件传递 | ⚠️ | 文件能传入 CLI，但宿主机缺少可靠语音转写能力 |
| 动态模型配置 | ✅ | JSON 模型注册表，可运行时覆盖 |
| `output_config.effort` | ✅ | 已映射到 CLI `--effort` |
| 缓存统计 | ✅ | 返回 cache creation/read Token |
| 服务端工具白名单 | ✅ | 启动参数控制 CLI 工具与 MCP |
| 客户端 `tools` | ❌ | Strands 工具 Agent 返回 400，无法完成标准工具循环 |
| thinking blocks | ❌ | CLI 不能完整模拟原生 API thinking 结构 |
| 显式 cache_control | ❌ | CLI 自行缓存，不能保证 API 缓存断点与 TTL |

模型目录可配置 21 个 ID，但代理“接受 ID”不等于订阅账号拥有对应模型权限；Mythos 等受限模型仍由上游判断。

## 第 4 页：性能与压力测试

### 单请求实测

| 场景 | 延迟 |
|---|---:|
| Haiku 5.5 简单请求 | 约 3–5 秒 |
| Sonnet 5.5 简单请求 | 约 3 秒 |
| Opus 5.5 简单请求 | 约 3 秒 |
| 图片理解 | 约 5–11 秒 |
| 中等任务 | 约 8–13 秒 |
| 复杂任务 | 约 32–46 秒 |

### 压力测试发现

- 初次 1,200 请求测试：260 成功、940 失败；
- 失败统一表现为 CLI `exit status 1`；
- 增强错误解析后确认真实原因是上游 **HTTP 429**；
- 错误正文：五小时会话额度耗尽，并给出重置时间；
- 在额度充足时，并发 10 下连续 260 次请求全部成功；
- 再持续加载 56 次后，三个模型同时进入 429。

**结论：** 并发本身不是主要故障点；真正容量上限是共享订阅额度。它不能提供固定 RPM、TPM 或服务 SLA。

## 第 5 页：成本与订阅额度

### 实测 Token 记录

第一次压力测试成功请求记录：

| 模型 | 成功请求 | 输入 Token* | 输出 Token | API 等价费用下限 |
|---|---:|---:|---:|---:|
| Haiku 5.5 | 89 | 182 | 168,508 | $0.084 |
| Sonnet 5.5 | 86 | 178 | 100,961 | $1.010 |
| Opus 5.5 | 85 | 176 | 140,296 | $2.807 |
| **合计** | **260** | **536** | **409,765** | **至少 $3.90** |

\* 早期代理没有暴露缓存字段，因此输入成本明显低估。后续真实请求观测到：

```text
普通输入：2 tokens
缓存创建：约 6,600 tokens
缓存读取：约 3,400 tokens
```

因此一个五小时窗口在本次负载下的 API 等价价值可能接近或超过 $5，但不是官方固定额度。

### 约束

- Pro/Max 存在五小时会话额度和每周额度；
- Claude 网页、Desktop、Claude Code 和此代理共享额度；
- 切换 Haiku/Sonnet/Opus 不能绕过账号级限额；
- Usage credits 可在额度耗尽后按标准 API 价格继续；
- 实际折扣取决于模型组合、输出长度、缓存命中和每月使用频率。

## 第 6 页：优势

1. **复用订阅身份**
   本地客户端不需要持有 Anthropic API Key，代理使用宿主机 Claude Code 登录。

2. **接入成本低**
   提供 `/v1/messages`、SSE 和 `/v1/models`，可接 Anthropic SDK、curl 和 LiteLLM。

3. **模型覆盖灵活**
   JSON 注册表支持 Fable、Opus、Sonnet、Haiku 等模型 ID，无需改代码即可调整。

4. **多模态桥接**
   图片和文档已实测可用，媒体文件自动落盘、授权和清理。

5. **CLI 自主能力强**
   在可信任务中，Claude Code 可以使用文件、Shell、Web 和 MCP，完成完整任务后返回最终结果。

6. **成本观测增强**
   能记录输入、输出、缓存写入、缓存读取、延迟和上游错误。

7. **本地部署简单**
   Go 单体服务，除 Claude CLI 外无运行时依赖；默认绑定回环地址。

## 第 7 页：劣势与不适用场景

### 主要劣势

- 每个请求启动新的 Claude CLI 进程，存在 2–3 秒以上基础延迟；
- 使用订阅额度，容量动态且不可预先量化；
- 多轮 Messages 会被压成提示词，不是原生服务端会话；
- `max_tokens` 只能校验，无法由 CLI 严格限制输出；
- 客户端 `tools/tool_choice`、原生 thinking、精确 cache_control 不兼容；
- 当前没有客户端鉴权、租户隔离、预算和 TLS；
- `--dangerously-skip-permissions` 在不可信环境中风险很高；
- CLI 版本和本机配置变化可能改变行为。

### 不适用场景

| 场景 | 原因 |
|---|---|
| 公网多租户 API | 无下游 Key、权限和额度隔离 |
| 有 SLA 的生产服务 | 五小时/每周额度不可预测 |
| 高频实时聊天 | 进程启动和 Agent 上下文延迟较高 |
| Strands/LangChain 工具循环 | 无标准 `tool_use/tool_result` 往返 |
| 精确成本和 Token 上限 | CLI 抽象层无法完全控制 API 参数 |
| 强审计、合规、数据驻留 | 需要正式 API 或企业网关能力 |
| 大规模并发批处理 | 订阅额度会快速耗尽 |

## 第 8 页：适用场景与推荐架构

### 适合

- 单人或小团队的本地开发辅助；
- 可信内网中的低到中频文本、图片和文档任务；
- 把 Claude 订阅接入个人脚本、Anthropic SDK 或 LiteLLM；
- 自动生成文档、报告、代码和测试结果；
- 由 Claude Code 自己完成工具执行，只要求最终文本或文件结果；
- API 原型验证和模型能力评估。

### 推荐双后端

```mermaid
flowchart LR
    Client["客户端 / LiteLLM"] --> Route{任务类型}
    Route -->|"低频、可信、最终结果"| CLIProxy["Claude CLI Proxy\n订阅额度"]
    Route -->|"tools、SLA、高吞吐"| API["Anthropic API\n按 Token 计费"]
    CLIProxy --> Claude["Claude Models"]
    API --> Claude
```

### 决策建议

- **个人开发：** 可以使用，性价比较高；
- **内部可信自动化：** 可以使用，但应增加 Key、限流和工具白名单；
- **LiteLLM 路由：** 适合作为低成本备用部署，不应作为唯一生产后端；
- **Harness 工具 Agent：** 直接走 Anthropic API；
- **正式生产服务：** 使用 API Key、预算、监控、重试和 SLA 设计。

## 资料来源

- [Claude Code 工作机制](https://code.claude.com/docs/en/how-claude-code-works)
- [Claude Code 安全说明](https://code.claude.com/docs/en/security)
- [Claude Code 成本管理](https://code.claude.com/docs/en/costs)
- [Anthropic 模型价格](https://platform.claude.com/docs/en/about-claude/pricing)
- [Claude 使用额度](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
- 项目压力测试记录：`doc/load-test-results/`（本地生成，不纳入 Git）

本文对官方资料进行了概括和转述。Content was rephrased for compliance with licensing restrictions.
