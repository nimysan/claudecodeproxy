# LiteLLM 接入 claudecodeproxy

LiteLLM 位于客户端和 claudecodeproxy 之间，提供统一路由、下游鉴权、预算和 OpenAI / Anthropic 兼容入口。

```mermaid
flowchart LR
    OpenAI["OpenAI 客户端<br/>/v1/chat/completions"]
    Anthropic["Anthropic 客户端<br/>/v1/messages"]
    LiteLLM["LiteLLM :4000<br/>鉴权、路由、预算"]
    Proxy["claudecodeproxy :3456<br/>Anthropic Messages"]
    CLI["Claude CLI"]

    OpenAI --> LiteLLM
    Anthropic --> LiteLLM
    LiteLLM -->|"Anthropic Provider"| Proxy
    Proxy --> CLI
```

## 1. LiteLLM 配置

```yaml
model_list:
  - model_name: claude-haiku-5-5
    litellm_params:
      model: anthropic/claude-haiku-5-5
      api_base: http://127.0.0.1:3456
      api_key: local-proxy-placeholder

  - model_name: claude-sonnet-5-5
    litellm_params:
      model: anthropic/claude-sonnet-5-5
      api_base: http://127.0.0.1:3456
      api_key: local-proxy-placeholder

  - model_name: claude-opus-5-5
    litellm_params:
      model: anthropic/claude-opus-5-5
      api_base: http://127.0.0.1:3456
      api_key: local-proxy-placeholder

litellm_settings:
  num_retries: 0
  request_timeout: 300
  drop_params: true

general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```

claudecodeproxy 当前不校验 `api_key`，所以这里使用占位值。真正面向客户端的 Key 由 LiteLLM 的 `master_key` 提供。

不要在配置文件中写真实密钥。使用环境变量：

```bash
export LITELLM_MASTER_KEY='设置一个随机密钥'
litellm --config /absolute/path/litellm-config.yaml --port 4000
```

## 2. 模型切换

LiteLLM 根据每次请求的 `model` 字段切换路由，不需要重启：

```json
{"model":"claude-haiku-5-5"}
```

```json
{"model":"claude-sonnet-5-5"}
```

```json
{"model":"claude-opus-5-5"}
```

只有修改 LiteLLM YAML 或 claudecodeproxy 模型 JSON 时才需要重新加载对应服务。

## 3. OpenAI 兼容入口

```bash
curl http://127.0.0.1:4000/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "claude-sonnet-5-5",
    "messages": [
      {"role": "user", "content": "你好"}
    ]
  }'
```

LiteLLM 会把 OpenAI 消息格式转换为 Anthropic Messages 格式，然后调用 claudecodeproxy。

## 4. Anthropic 原生入口

```bash
curl http://127.0.0.1:4000/v1/messages \
  -H "x-api-key: $LITELLM_MASTER_KEY" \
  -H 'anthropic-version: 2023-06-01' \
  -H 'Content-Type: application/json' \
  -d '{
    "model": "claude-sonnet-5-5",
    "max_tokens": 256,
    "messages": [
      {"role": "user", "content": "你好"}
    ]
  }'
```

Anthropic SDK 可以设置：

```bash
export ANTHROPIC_BASE_URL=http://127.0.0.1:4000
export ANTHROPIC_API_KEY="$LITELLM_MASTER_KEY"
```

## 5. Docker 网络

LiteLLM 在 Docker 中运行时，`127.0.0.1` 指向容器自身。macOS 和 Windows Docker Desktop 应改用：

```yaml
api_base: http://host.docker.internal:3456
```

Linux 容器需要显式配置宿主机网关或使用合适的容器网络。

## 6. 限流与重试

Claude 订阅存在五小时和每周额度。上游额度耗尽时会返回 429。建议：

- LiteLLM 不自动重试额度类 429；
- 为每个调用者设置 RPM、TPM 和预算；
- 避免多个重试层叠加；
- 记录模型、延迟和上游错误；
- 不把订阅代理当作有固定 SLA 的公共 API。

当前 claudecodeproxy 尚未实现客户端 `tools`、原生 thinking blocks 和显式 `cache_control`。第一阶段实现会对这些参数返回明确的 400，而不是静默忽略。LiteLLM 可以转换请求格式，但不能补齐 Claude CLI 缺少的客户端工具往返协议；详见 [Strands Harness 验证](./strands-harness.md)。

官方参考：[LiteLLM Anthropic Provider](https://docs.litellm.ai/docs/providers/anthropic)
