# claudecodeproxy 中文说明

`claudecodeproxy` 把 Anthropic Messages API 请求转换成 Claude CLI 调用，让本机程序通过 HTTP 使用已经登录的 Claude Code 账号。

## 文档之间的关系

```mermaid
flowchart TD
    Index["doc/README.md<br/>中文入口与关系总览"]
    Usage["README.md<br/>安装、启动、接口示例"]
    Architecture["architecture.md<br/>内部实现与请求生命周期"]
    Billing["doc/claude-account-billing-guide.md<br/>账号、认证与计费关系"]
    LiteLLM["doc/litellm.md<br/>LiteLLM 路由与模型切换"]
    Harness["doc/strands-harness.md<br/>Harness 工具调用验证"]
    Deck["Claude Code CLI 文档 + PPT<br/>架构、场景与成本"]

    Index --> Usage
    Index --> Architecture
    Index --> Billing
    Index --> LiteLLM
    Index --> Harness
    Index --> Deck
    Architecture -. "解释代理如何调用 CLI" .-> Billing
    Billing -. "解释 CLI 使用哪套账号与额度" .-> Architecture
    LiteLLM -. "在客户端与代理之间增加网关" .-> Architecture
    Harness -. "验证客户端工具循环兼容性" .-> Architecture
```

| 文档 | 主要内容 |
|---|---|
| [项目 README](../README.md) | 安装、启动参数、API 示例和安全提示 |
| [技术架构](../architecture.md) | 请求转换、流式响应、媒体文件和代码模块 |
| [账号与计费](./claude-account-billing-guide.md) | Claude 订阅、Console API Key、Claude Code 登录与计费归属 |
| [LiteLLM 接入](./litellm.md) | LiteLLM Provider 配置、模型切换和 Docker 网络 |
| [Strands Harness 验证](./strands-harness.md) | 客户端工具调用实验、结果和架构结论 |
| [Claude Code CLI 架构与成本](./claude-code-cli-architecture-cost.md) | 9 页代理模型评估 PPT 的详细文字版和资料来源 |
| [Claude Code CLI 演示文稿](./claude-code-cli-architecture-cost.pptx) | 9 页中文 PowerPoint |
| [电视盒子运行要求](./claude-code-cli-tvbox-requirements.md) | Claude Code CLI 在电视盒子类 Linux 上的系统要求和 Docker 实测 |

## 核心调用链路

```mermaid
flowchart LR
    Client["本机 API 客户端<br/>无需客户端 Key"]
    Proxy["claudecodeproxy<br/>127.0.0.1:3456"]
    CLI["Claude CLI<br/>每个请求启动一个进程"]
    Login[("本机 Claude 登录<br/>OAuth / Pro 订阅")]
    Anthropic["Anthropic 服务"]

    Client -->|"POST /v1/messages"| Proxy
    Client -->|"GET /v1/models"| Proxy
    Proxy -->|"stdin：转换后的提示词"| CLI
    CLI -->|"stdout：JSON / stream-json"| Proxy
    Login -->|"提供上游身份"| CLI
    CLI -->|"已认证请求"| Anthropic
    Proxy -->|"Anthropic 兼容 JSON / SSE"| Client
```

这里存在两条不同的认证边界：

1. **客户端 → claudecodeproxy**：当前没有 API Key 校验；默认只能从本机访问。
2. **claudecodeproxy → Claude CLI → Anthropic**：使用宿主机 Claude CLI 已登录的账号。

因此，代理并不会创建新的 Anthropic API Key。调用者只是间接使用宿主机账号的 Claude Code 权限和额度。

## 账号、Key 与计费关系

```mermaid
flowchart TB
    Account["Claude 账号"]

    subgraph Subscription["订阅体系"]
        Plan["Pro / Max / Ultra"]
        OAuth["Claude Code OAuth 登录"]
        Usage["五小时会话额度 / 每周额度"]
        Plan --> OAuth --> Usage
    end

    subgraph Console["Console API 体系"]
        ConsoleAccount["Claude Platform / Console"]
        APIKey["ANTHROPIC_API_KEY"]
        Credit["按 Token 扣除 API Credit"]
        ConsoleAccount --> APIKey --> Credit
    end

    Proxy["claudecodeproxy"] --> CLI["Claude CLI"]
    CLI --> OAuth
    CLI -. "如果显式配置 API Key" .-> APIKey
    Account --> Plan
    Account --> ConsoleAccount
```

代理最终使用哪套额度，取决于 Claude CLI 的实际认证方式，而不是 HTTP 调用者发送了什么。可以运行以下命令确认：

```bash
claude auth status --text
```

## 代码模块关系

```mermaid
flowchart TD
    Main["cmd/claudecodeproxy/main.go<br/>读取参数并启动服务"]
    Server["internal/server<br/>路由、校验、HTTP 与 SSE"]
    Models["internal/claude/models.json + models.go<br/>运行时模型注册表"]
    Runner["internal/claude/cli.go<br/>启动 Claude CLI"]
    Converter["internal/converter<br/>消息、响应和流式事件转换"]
    Media["internal/media<br/>base64 → 临时文件 → 清理"]
    Types["internal/types<br/>请求和 CLI 输出结构"]

    Main --> Server
    Server --> Models
    Server --> Converter
    Server --> Runner
    Server --> Media
    Server --> Types
    Converter --> Types
    Converter --> Media
    Runner --> Types
```

## 当前接口

| 方法 | 路径 | 作用 |
|---|---|---|
| `POST` | `/v1/messages` | 文本、流式、图片和文档请求 |
| `GET` | `/v1/models` | 列出代理接受的模型别名 |
| `GET` | `/health` | 健康检查 |

`/v1/models` 返回当前加载的模型注册表，不是从 Claude 账号动态读取的完整模型目录。默认配置位于 [`internal/claude/models.json`](../internal/claude/models.json) 并嵌入二进制；可以使用 `--models-config` 或 `MODELS_CONFIG` 在运行时完整替换，无需重新编译。当前 Claude CLI 没有可脚本化的账号模型枚举命令，因此配置中的模型最终能否调用仍由登录账号决定。

## 安全边界

默认绑定 `127.0.0.1` 时，只有本机进程能够访问。不要直接改成 `0.0.0.0` 对外开放，因为当前实现：

- 没有客户端 API Key；
- 没有 TLS、用户级限流和额度控制；
- Claude CLI 使用 `--dangerously-skip-permissions`；
- 未受信任的提示词可能触发文件读取或命令执行。

要提供给其他人使用，至少需要先增加鉴权、TLS、限流、隔离工作目录，并限制 Claude CLI 工具权限。

## 测试

```bash
# 快速测试：使用 fakeRunner，不调用真实模型
go test ./...

# 真实 CLI 端到端测试
CLAUDE_E2E=1 go test ./internal/server/ -timeout 10m -v
```

真实测试覆盖三个模型别名、普通响应、SSE 流式响应、图片和文档。音频文件能够传递给 CLI，但转写能力依赖宿主机语音工具和权限，不属于稳定的跨平台能力。
