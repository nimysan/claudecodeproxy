# claudecodeproxy 内部评估

> 资料与实测截止：2026-12-18。本文件是 9 页内部分享 PPT 的文字版。

## 第 1 页：评估结论

### 结论

> **通过 Proxy 将 Claude 订阅转换为 API 风格接口以节省成本，技术上可行；但受额度、协议能力、安全和条款约束，只适用于特定场景。**

claudecodeproxy 已验证普通文本、流式、图片和文档请求，可以接入 Anthropic SDK 与 LiteLLM；但它不等同于完整 Claude API。

| 维度 | 结论 |
|---|---|
| 接入 | Anthropic SDK、curl、LiteLLM 可以接入 |
| 模型 | Haiku、Sonnet、Opus 5.5 已验证；其他 ID 由配置提供 |
| 能力 | 文本、流式、图片、文档可用 |
| 性能 | 简单请求约 3–5 秒；复杂任务约 30–46 秒 |
| 容量 | 受订阅五小时和每周额度约束，没有固定 SLA |
| 工具 | Claude CLI 可在服务端执行工具；客户端 `tool_use/tool_result` 不支持 |
| 安全 | 默认仅适合本机；对外使用前需要鉴权、限流和隔离 |

### 建议

- 本地开发、个人自动化、内部可信任务：可以使用；
- 标准工具调用、高吞吐、多租户和生产 SLA：使用正式 Anthropic API；
- LiteLLM 可在两种后端之间做路由。

## 第 2 页：适用场景

| 场景 | 适配度 | 使用方式 |
|---|---:|---|
| 本地开发脚本 | 高 | 直接调用 `127.0.0.1:3456` |
| 个人模型调用 | 高 | Anthropic SDK 或 curl |
| LiteLLM 低成本后端 | 中高 | 作为非生产或备用 Deployment |
| 文档、报告生成 | 高 | 由 Claude CLI 完成并返回文件结果 |
| 图片和文档问答 | 高 | 使用 base64 内容块 |
| 可信内部自动化 | 中 | 增加下游 Key、限流和工具白名单 |
| 模型能力评估 | 高 | 统一模型 ID 和压力测试脚本 |
| Claude Code 自主任务 | 中高 | 服务端工具执行，客户端只取最终结果 |

使用前提：调用方可信、任务容忍秒级延迟、允许额度重置期间不可用。

## 第 3 页：限制与控制措施

| 限制 | 影响 | 控制措施 |
|---|---|---|
| 无客户端鉴权 | 本机进程可直接消耗额度 | LiteLLM Key 或反向代理鉴权 |
| `--dangerously-skip-permissions` | 未受信任提示可能触发文件或命令操作 | 工具白名单、Sandbox、隔离目录 |
| 每请求启动 CLI | 基础延迟和进程开销 | 控制并发，避免实时高频场景 |
| 五小时/每周额度 | 服务会周期性返回 429 | 捕获重置时间，设置备用 API 后端 |
| 消息被压成提示词 | 非完整多轮 API 语义 | 限制为文本和最终结果任务 |
| 不支持客户端 tools | Harness 工具循环无法执行 | 工具任务改走 Anthropic API |
| max_tokens 不能硬限制 | 输出长度不可精确保证 | 提示词约束、代理侧超时和预算 |
| 缓存不可显式控制 | 无法复刻 cache_control 语义 | 只记录 CLI 实际缓存用量 |

不建议使用：公网多租户、强 SLA、高吞吐实时接口、标准 function calling、强合规或精确成本控制场景。

## 第 4 页：选型建议

### 双后端结构

```mermaid
flowchart LR
    Client["客户端 / LiteLLM"] --> Route{任务类型}
    Route -->|"低频、可信、最终结果"| CLIProxy["Claude CLI Proxy\n订阅额度"]
    Route -->|"tools、SLA、高吞吐"| API["Anthropic API\n按 Token 计费"]
    CLIProxy --> Models["Claude Models"]
    API --> Models
```

### 采用建议

| 使用环境 | 建议 |
|---|---|
| 个人开发 | 使用 CLI Proxy |
| 内部可信自动化 | CLI Proxy + 鉴权 + 限流 + 工具白名单 |
| LiteLLM | CLI Proxy 作为低成本或备用后端 |
| 客户端工具 Agent | 使用 Anthropic API |
| 正式生产服务 | 使用 API Key、预算、监控、重试和 SLA 设计 |

### 最终判断

claudecodeproxy 的价值是把 Claude Code 订阅能力接入本地程序，而不是替代完整 Claude API。将它限定在可信、低到中频、只需要最终结果的任务中，收益和风险最容易控制。

## 资料来源

- [Claude Code 工作机制](https://code.claude.com/docs/en/how-claude-code-works)
- [Claude Code 安全说明](https://code.claude.com/docs/en/security)
- [Claude Code 成本管理](https://code.claude.com/docs/en/costs)
- [Anthropic 模型价格](https://platform.claude.com/docs/en/about-claude/pricing)
- [Claude 使用额度](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
- 项目压力测试记录：`doc/load-test-results/`（本地生成，不纳入 Git）

本文对官方资料进行了概括和转述。Content was rephrased for compliance with licensing restrictions.
## 第 5 页：成本与额度

### 独立基准测试

| 模型 | 请求数 | 输出 Token | 缓存写入 | 缓存读取 | API 等价费用 |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | 40 | 87,296 | 71,709 | 329,731 | $0.056–$0.061 |
| Sonnet 5.5 | 40 | 59,384 | 70,799 | 328,938 | $0.804–$0.910 |
| Opus 5.5 | 40 | 60,939 | 65,077 | 82,124 | $1.561–$1.756 |
| **合计** | **120** | **207,619** | **207,585** | **740,793** | **$2.421–$2.728** |

费用区间：下限按 5 分钟 Cache Write， 上限按 1 小时 Cache Write。平均每次请求约 $0.020–$0.023。

### 与 Pro 月费比较

| 每月同等批数 | API 等价费用 | Pro $20 的结果 |
|---:|---:|---:|
| 8 批 | $19.37–$21.82 | 接近盈亏平衡 |
| 10 批 | $24.21–$27.28 | 节省约 17%–27% |
| 12 批 | $29.05–$32.73 | 节省约 31%–39% |
| 20 批 | $48.41–$54.55 | 节省约 59%–63% |

### 限制

- 本轮固定执行 120 次请求，没有跑到五小时 429；
- 因此 $2.42–$2.73 是一批任务的 API 等价费用，不是完整五小时窗口价值；
- 订阅实际价值仍受五小时和每周额度限制；
- Claude 网页、Desktop、Claude Code 和本代理共享额度。

## 第 6 页：性能与容量

### 独立测试延迟

| 任务 | Haiku 5.5 | Sonnet 5.5 | Opus 5.5 |
|---|---:|---:|---:|
| 简单 | 3.1 秒 | 4.0 秒 | 3.1 秒 |
| 中等 | 10.1 秒 | 11.3 秒 | 15.2 秒 |
| 复杂 | 32.2 秒 | 39.3 秒 | 41.7 秒 |
| 图片 | 4.9 秒 | 6.9 秒 | 8.7 秒 |

### 总体结果

| 指标 | 结果 |
|---|---:|
| 请求 | 120/120 成功 |
| 并发 | 4 |
| 总耗时 | 457.8 秒 |
| 平均延迟 | 15.04 秒 |
| P50 | 8.84 秒 |
| P95 | 41.70 秒 |
| P99 | 44.95 秒 |
| 错误 | 0 |

本轮未触发 429。此前饱和测试已经确认：达到五小时额度后，Haiku、Sonnet、Opus 会同时返回上游 429。固定基准说明额度充足时并发 4 可稳定完成，但不能据此推导五小时窗口的最大请求数。

## 第 7 页：能力验证

| 能力 | 状态 | 验证结果 |
|---|---:|---|
| 普通文本 | 通过 | Haiku、Sonnet、Opus 5.5 返回正确结果 |
| SSE 流式 | 通过 | message/content/delta/stop 事件完整 |
| 图片 | 通过 | 测试图片识别正确 |
| 文档 | 通过 | 正确读取附件中的指定内容 |
| 音频 | 部分 | 文件可传入；转写依赖宿主机工具 |
| 模型目录 | 通过 | JSON 配置，可运行时覆盖 |
| `output_config.effort` | 通过 | 映射到 CLI `--effort` |
| 缓存统计 | 通过 | 返回 cache create/read Token |
| 服务端工具和 MCP | 通过 | 启动参数固定配置 |
| 客户端 `tools` | 不支持 | Strands 工具 Agent 返回 400 |
| 原生 thinking | 不支持 | CLI 不返回完整 API thinking blocks |
| 显式 cache_control | 不支持 | CLI 自行管理缓存 |

说明：模型目录表示代理接受该 ID，不代表当前账号拥有受限模型的访问权限。

## 第 8 页：系统架构

```mermaid
flowchart LR
    Client["Anthropic SDK / LiteLLM / 本地程序"]
    Proxy["claudecodeproxy"]
    Convert["校验与消息转换"]
    CLI["Claude Code CLI"]
    Login[("订阅 OAuth / Console API")]
    Anthropic["Anthropic 服务"]

    Client -->|"/v1/messages"| Proxy
    Client -->|"/v1/models"| Proxy
    Proxy --> Convert -->|"stdin + CLI flags"| CLI
    Login --> CLI
    CLI --> Anthropic
    Anthropic --> CLI -->|"JSON / stream-json"| Proxy --> Client
```

### 请求处理

1. 校验模型、消息和支持的控制字段；
2. 多轮消息转换成一个 CLI 提示词；
3. 图片、文档等附件写入临时目录；
4. 每个请求启动一个 `claude -p` 进程；
5. 将 CLI JSON 或流式事件转换为 Anthropic 风格响应；
6. 返回 Token、缓存和上游错误信息；
7. 删除临时文件。

### 边界

- HTTP 客户端没有代理 Key；
- 所有调用共享宿主机 Claude 账号；
- 工具权限由服务启动配置控制；
- 默认监听 `127.0.0.1`。

## 第 9 页：部署依赖与设备限制

### Claude Code 官方运行要求

| 维度 | 要求 |
|---|---|
| 操作系统 | macOS 13+；Windows 10 1809+ / Server 2019+；Ubuntu 20.04+；Debian 10+；Alpine 3.19+ |
| CPU | x64 或 ARM64 |
| 内存 | 至少 4 GB RAM |
| 网络 | 可访问 Anthropic 服务的互联网连接 |
| Shell | Bash、Zsh、PowerShell 或 CMD |
| 地区 | Anthropic 支持的国家和地区 |
| 可选依赖 | Git、ripgrep、MCP 服务及各类 CLI 工具 |

### claudecodeproxy 的附加要求

- 能安装并持续运行 Claude Code CLI；
- 能完成 OAuth 或 Console API 登录；
- 支持启动和管理多个子进程；
- 有可写临时目录和文件权限；
- 具备稳定 DNS、TLS 证书和出站网络；
- 若启用工具，需要对应 Shell、Git、运行时和 MCP 程序。

### Android 电视和盒子

Android / Android TV 不是 Claude Code 官方支持平台。即使设备是 ARM64，也可能存在：

- Bionic libc 与标准 Linux 发行版环境不同；
- 缺少受支持的 Claude CLI 安装包和自动更新机制；
- OAuth 登录、Keychain/凭据存储不可靠；
- 后台服务和子进程容易被系统回收；
- RAM、存储、临时目录和 Shell 工具不足；
- Git、ripgrep、CA 证书和 MCP 依赖不完整。

建议：电视和 Android 盒子只作为调用客户端；claudecodeproxy 部署在受支持的电脑、服务器或 NAS Linux 环境。

```mermaid
flowchart LR
    TV["Android TV / 盒子\n仅客户端"] -->|"局域网 HTTP"| Host["Linux / macOS / Windows 主机\nclaudecodeproxy + Claude CLI"]
    Host --> Anthropic["Anthropic 服务"]
```

官方要求：[Claude Code setup](https://code.claude.com/docs/en/setup)
