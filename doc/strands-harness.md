# Strands Harness 工具调用验证

## 目标

验证 claudecodeproxy 能否作为 Strands Agent 的模型后端，完成标准客户端工具循环：

```mermaid
sequenceDiagram
    participant A as Strands Agent
    participant P as claudecodeproxy
    participant M as Model
    participant T as Python Tool

    A->>P: messages + tools 定义
    P->>M: 模型请求
    M-->>P: tool_use
    P-->>A: tool_use
    A->>T: 执行 add_numbers
    T-->>A: 42
    A->>P: tool_result
    P->>M: 继续生成
    M-->>A: 最终回答
```

实验代码位于 [`examples/strands_tool_agent.py`](../examples/strands_tool_agent.py)。

## 最小 Agent

脚本使用 Strands Anthropic Provider，并把 `base_url` 指向 claudecodeproxy：

```python
@tool
def add_numbers(left: int, right: int) -> int:
    return left + right

model = AnthropicModel(
    client_args={
        "api_key": "local-proxy-placeholder",
        "base_url": "http://127.0.0.1:3456",
    },
    model_id="claude-sonnet-5-5",
    max_tokens=256,
)

agent = Agent(model=model, tools=[add_numbers])
agent("必须调用 add_numbers 计算 19 + 23")
```

运行：

```bash
uv run --with 'strands-agents[anthropic]' \
  python examples/strands_tool_agent.py
```

## 实际结果

### 无工具 Agent

Strands 即使没有注册工具，也会发送空的 `tools: []`。代理允许空工具列表后，文本 Agent 成功返回：

```text
STRANDS_TEXT_OK
exit_code=0
```

这证明 Strands Anthropic Provider、流式响应和 claudecodeproxy 的基本模型调用链可以工作。

### 带工具 Agent

Strands 正确发送了非空 Anthropic `tools` 定义。代理立即返回：

```json
{
  "type": "error",
  "error": {
    "type": "invalid_request_error",
    "message": "tools is not supported by the Claude CLI backend"
  }
}
```

Strands 探针结果：

```json
{
  "status": "provider_error",
  "tool_calls": 0,
  "error_type": "BadRequestError"
}
```

这证明 Strands 与代理的网络和 Anthropic 请求格式能够连接，但客户端工具循环无法完成。

## 原因

Claude CLI 的 `--tools` 与 Anthropic Messages API 的 `tools` 不是同一层能力：

| 能力 | Claude CLI `--tools` | Anthropic API `tools` |
|---|---|---|
| 工具由谁定义 | 服务端 / Claude Code | HTTP 客户端 / Harness |
| 工具由谁执行 | Claude CLI | Strands 等客户端 |
| 是否返回 `tool_use` 给客户端 | 否，通常只返回最终结果 | 是 |
| 是否接收客户端 `tool_result` | 否 | 是 |
| 适合 Strands Agent Loop | 否 | 是 |

当前代理还会把多轮 Messages 内容压成一个提示词，无法保持 `tool_use` 和 `tool_result` 的结构化往返状态。

## 结论

claudecodeproxy 可以作为：

- 普通文本模型后端；
- 图片和文档问答后端；
- Claude Code 自主执行内置工具的任务后端；
- 只需要最终文本结果的本地自动化后端。

它目前不适合作为：

- Strands、LangChain、OpenAI Agents 等客户端工具循环的完整模型后端；
- 需要标准 `tool_use` / `tool_result` 的 Harness；
- 依赖原生 thinking blocks 或精确 cache_control 的 API 替代品。

要支持完整 Harness 工具调用，需要增加真正的 Anthropic API Backend，或实现一个能够保留结构化消息、工具定义和多轮工具结果的独立模型协议。LiteLLM 只能转换协议，不能让 Claude CLI 获得它本身没有的客户端工具往返能力。

官方参考：

- [Strands Python Quickstart](https://strandsagents.com/latest/documentation/docs/user-guide/quickstart/python/)
- [Strands Anthropic Provider](https://strandsagents.com/latest/documentation/docs/user-guide/concepts/model-providers/anthropic/)
- [Anthropic Tool Use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview)
