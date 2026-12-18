# claudecodeproxy 技术架构

## 1. 系统定位

`claudecodeproxy` 把 Anthropic Messages API 风格请求转换为 Claude CLI 的非交互调用。HTTP 客户端不直接持有 Anthropic 凭据，而是间接使用宿主机 Claude CLI 的登录身份和额度。

```mermaid
flowchart LR
    Client["Anthropic / LiteLLM 客户端"]
    Proxy["claudecodeproxy<br/>HTTP :3456"]
    Converter["消息与事件转换"]
    CLI["claude CLI<br/>print mode"]
    Anthropic["Anthropic 服务"]

    Client -->|"POST /v1/messages"| Proxy
    Proxy --> Converter
    Converter -->|"stdin"| CLI
    CLI -->|"OAuth / API 身份"| Anthropic
    Anthropic --> CLI
    CLI -->|"JSON / stream-json"| Converter
    Converter --> Proxy --> Client
```

## 2. 信任与鉴权边界

```mermaid
flowchart LR
    Remote["远程调用者"] -. "默认不可达" .-> Proxy

    subgraph Host["宿主机"]
        Local["本机客户端<br/>无需客户端 Key"]
        Proxy["claudecodeproxy<br/>127.0.0.1:3456"]
        CLI["Claude CLI 进程"]
        Login[("Claude 登录身份<br/>订阅 OAuth / API")]
        Files[("项目目录和临时媒体")]

        Local --> Proxy
        Proxy -->|"每请求启动进程"| CLI
        Login --> CLI
        CLI -. "工具与文件访问" .-> Files
    end

    CLI --> Anthropic["Anthropic 服务"]
```

当前下游没有 API Key 校验。调用者共享宿主机 Claude 账号额度。默认回环地址限制了网络访问范围，但 CLI 使用 `--dangerously-skip-permissions`，所以不能直接把端口暴露给不受信任的用户。

## 3. 非流式请求生命周期

```mermaid
sequenceDiagram
    participant C as 客户端
    participant S as HTTP Server
    participant M as ModelRegistry
    participant V as Converter
    participant F as 临时文件
    participant CLI as Claude CLI

    C->>S: POST /v1/messages
    S->>S: 校验 model 和 messages
    S->>M: API 模型 ID → CLI 模型 ID
    M-->>S: CLI 模型 ID

    alt 包含媒体内容
        S->>V: 解码 base64
        V->>F: 写入权限 0600 的临时文件
    end

    S->>V: system + messages → 单个提示词
    V-->>S: prompt + media paths
    S->>CLI: claude -p --output-format json
    CLI-->>S: CLIResult JSON
    S->>V: 转成 Anthropic 风格响应
    V-->>C: message + usage
    S->>F: 清理临时文件
```

处理步骤：

1. JSON 解码和必填字段校验；
2. 从运行时模型注册表查询 CLI 模型名；
3. 把多轮消息转换成单个提示词；
4. 把媒体写入临时目录并在提示词中引用路径；
5. 通过 stdin 调用 Claude CLI；
6. 把 CLI JSON 转成 Anthropic 风格响应；
7. 清理临时媒体文件。

## 4. 流式请求生命周期

```mermaid
sequenceDiagram
    participant C as 客户端
    participant S as claudecodeproxy
    participant CLI as Claude CLI

    C->>S: POST /v1/messages {stream:true}
    S->>CLI: --output-format stream-json<br/>--include-partial-messages

    loop CLI 每输出一行
        CLI-->>S: stream_event 包装 JSON
        S->>S: 提取内部 Anthropic 事件
        S-->>C: SSE event + data
    end

    Note over C,CLI: message_start → content_block_start<br/>→ content_block_delta* → content_block_stop<br/>→ message_delta → message_stop
```

日志中间件实现了 `http.Flusher`，使 SSE 可以逐帧发送，而不是等待整个响应结束。

## 5. 消息转换

```mermaid
flowchart TD
    Request["MessagesRequest"] --> System{存在 system?}
    System -->|是| SystemTag["包装为 system 标签"]
    System -->|否| Messages["遍历 messages"]
    SystemTag --> Messages

    Messages --> Role{role}
    Role -->|user| Content{content block}
    Role -->|assistant| Previous["包装为 previous_response 标签"]

    Content -->|text| Text["直接追加文本"]
    Content -->|媒体| Media["保存文件并追加 Attached file 路径"]

    Text --> Join["双换行拼接"]
    Media --> Join
    Previous --> Join
    Join --> Prompt["最终 stdin 提示词"]
```

例如：

```json
{
  "system": "你是助手",
  "messages": [
    {"role": "user", "content": "你好"},
    {"role": "assistant", "content": "你好，有什么可以帮你？"},
    {"role": "user", "content": "继续"}
  ]
}
```

会转换成：

```text
<system>
你是助手
</system>

你好

<previous_response>
你好，有什么可以帮你？
</previous_response>

继续
```

因此它是“提示词重建”，不是 Anthropic 服务端的原生多轮会话状态。

## 6. 媒体处理

```mermaid
flowchart LR
    Base64["base64 content block"] --> Decode["解码"]
    Decode --> Save["写入临时文件<br/>0600 权限"]
    Save --> Prompt["提示词引用文件路径"]
    Save --> AddDir["CLI --add-dir"]
    AddDir --> Read["Claude CLI 读取文件"]
    Read --> Cleanup["请求结束后删除"]
```

常见 MIME 映射：

| MIME | 后缀 |
|---|---|
| `image/png` | `.png` |
| `image/jpeg` | `.jpg` |
| `image/gif` | `.gif` |
| `audio/wav` | `.wav` |
| `audio/mpeg` | `.mp3` |
| `video/mp4` | `.mp4` |
| `application/pdf` | `.pdf` |

图片和文本文件已经完成真实验证。音频、视频虽然能传递给 CLI，但最终理解依赖宿主机可用工具和系统权限。

## 7. Claude CLI 调用

| 模式 | 主要参数 |
|---|---|
| 非流式 | `-p --output-format json --model <id> --dangerously-skip-permissions` |
| 流式 | `-p --output-format stream-json --verbose --include-partial-messages --model <id> --dangerously-skip-permissions` |

提示词通过 stdin 传入，避免命令行长度和转义问题。媒体请求额外使用 `--add-dir`。

### 上游错误解析

Claude CLI 非零退出时，具体错误可能写在 stdout，而不是 stderr。Runner 会解析并保留：

- `terminal_reason`；
- `api_error_status`；
- `subtype`；
- 上游 `result`；
- 非 JSON stdout；
- stderr。

错误详情最多保留 4096 字符，避免日志无限增长。压力测试已借此定位到订阅五小时限额：CLI 返回上游 429 和具体重置时间。

### 第一阶段兼容控制

```mermaid
flowchart LR
    Request["HTTP 请求"]
    Validate["参数校验"]
    Options["RunOptions<br/>effort"]
    ServerConfig["启动配置<br/>tools / MCP"]
    CLI["Claude CLI"]

    Request --> Validate
    Validate -->|"output_config.effort"| Options --> CLI
    Validate -->|"tools / thinking / cache_control"| Reject["400 明确拒绝"]
    ServerConfig --> CLI
```

- `output_config.effort` 映射到 `--effort`；
- 工具与 MCP 只来自启动参数，HTTP 请求不能扩大权限；
- `max_tokens` 校验为正数，但 CLI 无法提供严格输出 Token 上限；
- 响应暴露缓存创建和缓存读取 Token；
- 显式 `cache_control` 无法精确映射到 CLI，因此明确拒绝。

## 8. 模型注册表

```mermaid
flowchart LR
    Embedded["内嵌 models.json"]
    External["外部 JSON<br/>--models-config / MODELS_CONFIG"]
    Load["LoadModelRegistry"]
    Validate["校验空配置、重复 ID、必填字段、生命周期"]
    Registry["不可变 ModelRegistry"]
    ModelsAPI["GET /v1/models"]
    MessagesAPI["POST /v1/messages"]

    Embedded -->|未指定外部文件| Load
    External -->|运行时完整覆盖| Load
    Load --> Validate --> Registry
    Registry --> ModelsAPI
    Registry --> MessagesAPI
```

默认注册表位于 [`internal/claude/models.json`](internal/claude/models.json) 并嵌入二进制。外部配置可以在不重新编译的情况下替换全部模型。

`/v1/models` 只说明代理接受这些 ID。模型是否对当前账号开放，仍由 Claude CLI 和 Anthropic 上游决定。Mythos 等受限模型可能返回访问错误。

## 9. 代码模块关系

```mermaid
flowchart TD
    Main["cmd/claudecodeproxy<br/>参数和启动"]
    Server["internal/server<br/>HTTP、路由、SSE"]
    Registry["internal/claude/models.go<br/>模型配置与查询"]
    Runner["internal/claude/cli.go<br/>CLI 进程和并发"]
    Converter["internal/converter<br/>消息、响应、流式事件"]
    Media["internal/media<br/>附件与清理"]
    Types["internal/types<br/>数据结构"]

    Main --> Server
    Main --> Registry
    Server --> Registry
    Server --> Runner
    Server --> Converter
    Server --> Media
    Server --> Types
    Runner --> Types
    Converter --> Types
    Converter --> Media
```

目录结构：

```text
cmd/claudecodeproxy/
  main.go
internal/
  claude/
    cli.go
    cli_test.go
    models.go
    models.json
    models_test.go
  converter/
    messages.go
    response.go
    stream.go
  media/
    media.go
  server/
    handlers.go
    models.go
    server.go
  types/
    request.go
    cliresult.go
scripts/
  proxy_load_test.py
```

## 10. 错误处理

错误统一使用 Anthropic 风格结构：

```json
{
  "type": "error",
  "error": {
    "type": "invalid_request_error",
    "message": "model is required"
  }
}
```

| 场景 | 当前 HTTP 状态 | 错误类型 |
|---|---:|---|
| JSON 无效 | 400 | `invalid_request_error` |
| 缺少模型、消息或有效 `max_tokens` | 400 | `invalid_request_error` |
| 未配置模型 | 400 | `invalid_request_error` |
| 不支持的客户端工具、thinking、cache_control 或 temperature | 400 | `invalid_request_error` |
| CLI 执行失败 | 500 | `api_error` |
| 媒体保存失败 | 500 | `api_error` |

上游 429 目前会保留在错误正文中，但 HTTP 状态仍是 500；后续可增加状态码透传。

## 11. 配置

| 参数 | 环境变量 | 默认值 |
|---|---|---|
| `--port` | `PORT` | `3456` |
| `--host` | `HOST` | `127.0.0.1` |
| `--max-concurrent` | `MAX_CONCURRENT` | `10` |
| `--models-config` | `MODELS_CONFIG` | 内嵌模型目录 |
| `--cli-tools` | `CLI_TOOLS` | Claude 默认工具 |
| `--mcp-config` | `MCP_CONFIG` | 空 |
| `--strict-mcp-config` | `STRICT_MCP_CONFIG` | `false` |
| — | `CLAUDE_CODE_OAUTH_TOKEN` | 空 |

优先级：命令行参数 > 环境变量 > 默认值。

## 12. 测试

```mermaid
flowchart LR
    Unit["go test ./...<br/>fakeRunner"] --> Logic["模型映射、消息转换、错误和 SSE"]
    E2E["CLAUDE_E2E=1<br/>真实 CLI"] --> Real["模型、图片、文档和流式响应"]
    Load["proxy_load_test.py"] --> Metrics["成功率、P50/P95/P99、Token、字符数"]
```

```bash
go test ./...
CLAUDE_E2E=1 go test ./internal/server/ -timeout 10m -v
python3 scripts/proxy_load_test.py --dry-run
```

压力测试结果写入被 Git 忽略的 `doc/load-test-results/`。测试脚本会增量写入 JSONL，中途停止时仍保留已完成记录。
