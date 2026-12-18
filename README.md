# claudecodeproxy

`claudecodeproxy` 是一个本地 HTTP 代理：对外提供 Anthropic Messages API 风格接口，对内启动已经登录的 Claude CLI 完成推理。它适合本机开发、兼容性验证和个人自动化，不应直接作为公开多人服务。

```mermaid
flowchart LR
    Client["Anthropic / LiteLLM 客户端"]
    Proxy["claudecodeproxy<br/>127.0.0.1:3456"]
    CLI["Claude CLI<br/>宿主机登录身份"]
    Anthropic["Anthropic 服务"]

    Client -->|"/v1/messages"| Proxy
    Proxy -->|"stdin / stdout"| CLI
    CLI -->|"订阅或 API 身份"| Anthropic
    Anthropic --> CLI --> Proxy --> Client
```

## 功能

- 普通与 SSE 流式 Messages 响应；
- 文本、图片和文档附件；
- 音频、视频文件桥接到 Claude CLI，实际理解能力依赖宿主机工具；
- 可配置 Claude CLI 并发数；
- `/v1/models` 模型目录；
- 内嵌默认模型配置，也可在运行时用外部 JSON 完整替换；
- 上游 CLI 错误解析，包括 HTTP 状态、`terminal_reason` 和错误正文；
- 返回缓存创建和缓存读取 Token；
- 支持 `output_config.effort`，映射到 Claude CLI `--effort`；
- 服务端固定配置 Claude CLI 工具白名单和 MCP，HTTP 调用者不能扩大权限；
- 三模型、多任务压力测试脚本。

## 安全边界

当前代理**不生成也不校验客户端 API Key**。默认绑定 `127.0.0.1`，本机任何进程均可调用，并共享宿主机 Claude 账号的额度。

不要直接绑定公网地址。当前 Claude CLI 使用 `--dangerously-skip-permissions`，未受信任的调用者可能诱导 CLI 读取文件或执行命令。对外服务前至少需要：

- 下游鉴权；
- TLS；
- 用户级限流和预算；
- 隔离工作目录；
- 限制 Claude CLI 工具权限。

## 安装

### Homebrew

```bash
brew tap simon0191/homebrew-tap
brew install claudecodeproxy
```

### Debian / Ubuntu

从 [GitHub Releases](https://github.com/simon0191/claudecodeproxy/releases/latest) 下载对应 `.deb`：

```bash
sudo dpkg -i claudecodeproxy_<version>_linux_amd64.deb
```

### 源码安装

```bash
go install github.com/simon0191/claudecodeproxy/cmd/claudecodeproxy@latest
```

## 前置条件

- 安装 [Claude Code](https://docs.anthropic.com/en/docs/claude-code)；
- 已通过 Claude 订阅 OAuth 或 Console API 登录；
- 可以用 `claude auth status --text` 确认认证方式。

本机交互登录可以直接工作。`CLAUDE_CODE_OAUTH_TOKEN` 未设置时程序只输出警告，不会阻止启动。

## 启动

```bash
# 默认监听 127.0.0.1:3456
claudecodeproxy

# 自定义端口
claudecodeproxy --port 8080

# 限制 Claude CLI 并发数
claudecodeproxy --max-concurrent 5

# 使用外部模型目录
claudecodeproxy --models-config ./models.json
```

### 配置

| 命令行参数 | 环境变量 | 默认值 | 说明 |
|---|---|---:|---|
| `--port`, `-p` | `PORT` | `3456` | 监听端口 |
| `--host` | `HOST` | `127.0.0.1` | 监听地址 |
| `--max-concurrent` | `MAX_CONCURRENT` | `10` | Claude CLI 最大并发进程数 |
| `--models-config` | `MODELS_CONFIG` | 内嵌配置 | 外部模型注册表 JSON |
| `--cli-tools` | `CLI_TOOLS` | Claude 默认工具 | 逗号分隔的服务端工具白名单；显式空值禁用工具 |
| `--mcp-config` | `MCP_CONFIG` | 空 | 服务端 MCP 配置路径，可重复 |
| `--strict-mcp-config` | `STRICT_MCP_CONFIG` | `false` | 忽略外部 MCP 配置来源 |
| — | `CLAUDE_CODE_OAUTH_TOKEN` | 空 | Claude CLI 自动化认证 Token |

命令行参数优先于环境变量。

## API

| 方法 | 路径 | 说明 |
|---|---|---|
| `POST` | `/v1/messages` | Anthropic Messages 风格推理接口 |
| `GET` | `/v1/models` | 当前代理加载的模型目录 |
| `GET` | `/health` | 健康检查 |

### 普通请求

```bash
curl http://127.0.0.1:3456/v1/messages \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "claude-sonnet-5-5",
    "max_tokens": 256,
    "messages": [
      {"role": "user", "content": "只回复 HELLO"}
    ]
  }'
```

### 流式请求

```bash
curl -N http://127.0.0.1:3456/v1/messages \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "claude-haiku-5-5",
    "max_tokens": 256,
    "stream": true,
    "messages": [
      {"role": "user", "content": "介绍一下你自己"}
    ]
  }'
```

### 图片请求

```bash
curl http://127.0.0.1:3456/v1/messages \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "claude-sonnet-5-5",
    "max_tokens": 512,
    "messages": [{
      "role": "user",
      "content": [
        {"type": "text", "text": "图片里有什么？"},
        {
          "type": "image",
          "source": {
            "type": "base64",
            "media_type": "image/png",
            "data": "iVBOR..."
          }
        }
      ]
    }]
  }'
```

媒体会保存为权限受限的临时文件，请求结束后自动清理。

## 模型配置

默认模型目录位于 [`internal/claude/models.json`](internal/claude/models.json)，编译时嵌入二进制。当前配置包含 Anthropic 官方未退役模型、尚未退役的 deprecated 模型和项目旧兼容别名。

推荐模型：

| 模型 | 适用场景 |
|---|---|
| `claude-fable-5-2` | 高难推理和长时间 Agent 任务 |
| `claude-opus-5-5` | Agent 编码和复杂知识工作 |
| `claude-sonnet-5-5` | 速度与能力平衡 |
| `claude-haiku-5-5` | 高吞吐、低延迟任务 |

Mythos 属于受限模型。代理接受模型 ID 不代表当前 Claude 账号拥有访问权，上游仍会执行权限检查。

外部配置格式：

```json
{
  "models": [
    {
      "id": "custom-api-model",
      "cli_model": "claude-opus-5-5",
      "display_name": "Custom Opus",
      "line": "opus",
      "lifecycle": "active"
    }
  ]
}
```

启动时会校验空配置、重复 ID、必填字段和生命周期。

## 兼容性边界

当前实现是 Messages API 的实用子集，并非完整 Anthropic API：

- `max_tokens` 必须为正数，但 Claude CLI 没有对应硬上限参数，代理不能保证严格截断；
- `output_config.effort` 支持 `low`、`medium`、`high`、`xhigh`、`max`；
- 响应返回普通输入、输出、缓存创建和缓存读取 Token；
- 显式 `cache_control` 无法由 CLI 精确控制，会返回 400；
- 客户端 `tools`、`tool_choice` 和原生 `thinking` 会返回 400，不再静默忽略；
- Claude Code 工具和 MCP 只能由启动参数配置，HTTP 请求不能扩大权限；
- 多轮消息会转换成单个 CLI 提示词，而不是原生 API 会话；
- `/v1/models` 返回代理配置，不保证账号实际可用；
- Claude 订阅的五小时和每周额度会限制可用性；
- 上游额度耗尽时 Claude CLI 返回 429，目前服务端仍以 Anthropic `api_error` 表达。

## 测试

```bash
# 快速测试，不调用真实模型
go test ./...

# 真实 Claude CLI 端到端测试
CLAUDE_E2E=1 go test ./internal/server/ -timeout 10m -v

# 查看压力测试计划
python3 scripts/proxy_load_test.py --dry-run

# 三个 5.5 模型 × 四类任务 × 每组 100 次
python3 scripts/proxy_load_test.py --iterations 100 --concurrency 4
```

压力测试结果写入 `doc/load-test-results/<UTC 时间戳>/`，该目录不纳入 Git。

## 文档

- [中文说明与文档关系](doc/README.md)
- [技术架构](architecture.md)
- [账号、订阅与计费](doc/claude-account-billing-guide.md)
- [LiteLLM 接入](doc/litellm.md)
- [Strands Harness 工具调用验证](doc/strands-harness.md)
- [Claude Code CLI 架构、场景与成本](doc/claude-code-cli-architecture-cost.md)
- [Claude Code CLI 10 页 PPT](doc/claude-code-cli-architecture-cost.pptx)

## License

MIT
