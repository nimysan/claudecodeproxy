# Claude 账号、订阅、API Key 与 Claude Code 计费

> 更新日期：2026-12-18
> 本文不包含账号邮箱、支付信息、完整密钥或本机截图。实际计划和价格以 Anthropic 官方页面为准。

## 1. 账号与计费体系

```mermaid
flowchart TB
    Account["Claude 账号"]

    subgraph Subscription["订阅体系"]
        Plan["Pro / Max / Ultra"]
        Apps["Claude 网页端 / Desktop"]
        CodeOAuth["Claude Code OAuth 登录"]
        Limits["五小时会话额度<br/>每周额度"]
        Plan --> Apps
        Plan --> CodeOAuth --> Limits
    end

    subgraph Console["Claude Platform / Console"]
        APIKey["ANTHROPIC_API_KEY"]
        Playground["API Playground"]
        APIBilling["按 Token 计费"]
        Credits["Console Credit / 账单"]
        APIKey --> APIBilling --> Credits
        Playground --> APIBilling
    end

    Account --> Plan
    Account --> APIKey
```

核心区别：

- Claude 订阅按会话和每周额度管理；
- Console API 按输入、输出、缓存和工具用量计费；
- 两套认证入口和账单相互独立；
- Claude Code 使用哪套额度，由它当前的登录方式决定。

## 2. Claude Code 的认证方式

Claude Code 常见三种入口：

1. **Claude account with subscription**：使用 Pro、Max、Ultra、Team 或 Enterprise 订阅额度；
2. **Anthropic Console account**：使用 Console API，按量计费；
3. **第三方平台**：通过 Bedrock、Microsoft Foundry 或 Vertex AI 计费。

检查当前状态：

```bash
claude auth status --text
```

只判断当前 Shell 是否设置 API Key，不打印内容：

```bash
[[ -n ${ANTHROPIC_API_KEY:-} ]] && echo 'API key is set' || echo 'API key is unset'
```

如果目标是使用订阅 OAuth，应避免环境中的 API Key 意外覆盖认证：

```bash
unset ANTHROPIC_API_KEY
```

## 3. 五小时与每周额度

```mermaid
flowchart LR
    First["发送窗口第一条消息"] --> Window["开启五小时会话窗口"]
    Window --> Shared["网页、Desktop、Claude Code<br/>共同消耗"]
    Shared --> Limit{额度耗尽?}
    Limit -->|否| Shared
    Limit -->|是| Wait["新请求返回 429"]
    Wait --> Reset["窗口结束后完整重置"]
```

五小时额度不是固定请求数或固定 Token 数。消耗受以下因素影响：

- 模型；
- 输入和输出长度；
- 长对话历史；
- effort 强度；
- 文件、图片和工具；
- 缓存读取与写入；
- 平台当时的容量策略。

每周额度独立存在，并在账号固定的时间重置。五小时额度恢复后，如果每周额度已经耗尽，仍然不能继续调用。

官方说明：

- [Usage and length limits](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
- [Claude Code with paid plans](https://support.claude.com/en/articles/11145838-use-claude-code-with-your-pro-max-or-ultra-plan)

## 4. Usage credits

启用 usage credits 后，计划内额度耗尽时可以切换到按量付费：

```mermaid
flowchart LR
    Included["计划内额度"] --> Exhausted["额度耗尽"]
    Exhausted --> Enabled{Usage credits 可用?}
    Enabled -->|否| Stop["等待额度重置"]
    Enabled -->|是| PAYG["标准 API 价格计费"]
    PAYG --> Cap{余额或消费上限}
    Cap -->|未达到| PAYG
    Cap -->|达到| Stop
```

Usage credits：

- 不改变五小时或每周额度的重置时间；
- 与 Console 中其他 API Credit 可能属于不同额度体系；
- 应设置明确消费上限；
- 按官方 API 标准价格计费。

官方说明：[Manage usage credits](https://support.claude.com/en/articles/12429409-manage-usage-credits-for-paid-claude-plans)

## 5. API 等价成本示例

一次 Claude Code 会话可能同时包含：

| 项目 | 含义 |
|---|---|
| 普通输入 | 本轮新增、未命中缓存的输入 |
| 输出 | 模型生成内容和部分推理用量 |
| 缓存写入 | 首次写入提示词缓存的上下文 |
| 缓存读取 | 后续轮次复用的上下文 |
| 工具附加用量 | 工具定义、调用和返回结果 |

只统计 `input_tokens` 和 `output_tokens` 会明显低估 Claude Code 的 API 等价成本。准确比较订阅和 API 时，应同时记录：

```text
input_tokens
output_tokens
cache_creation_input_tokens
cache_read_input_tokens
工具和搜索费用
```

官方价格：[Anthropic API pricing](https://platform.claude.com/docs/en/about-claude/pricing)

## 6. Claude Desktop Connection 与 Claude Code 登录

Claude Desktop 的 Connection 页面决定 Desktop 把请求发送到哪里，例如：

- Claude API；
- 自建 Gateway；
- Bedrock；
- Vertex AI；
- Microsoft Foundry。

这不是 Claude Code 的订阅登录页面。Claude Desktop 选择 API Key 后，会进入 API 计费；Claude Code 是否使用订阅仍以 `claude auth status` 为准。

## 7. claudecodeproxy 与账号的关系

```mermaid
flowchart LR
    Client["本机 API 客户端<br/>无代理 Key"]
    Proxy["claudecodeproxy"]
    CLI["Claude CLI"]
    OAuth["订阅 OAuth"]
    APIKey["Console API Key"]

    Client --> Proxy --> CLI
    CLI -->|当前登录为订阅| OAuth
    CLI -. "显式配置 API Key 时" .-> APIKey
```

claudecodeproxy 不创建新的 Anthropic API Key。它只是让 HTTP 调用者间接使用宿主机 Claude CLI 的认证和额度。

因此：

- Claude CLI 使用 Pro OAuth 时，代理消耗 Pro 额度；
- Claude CLI 使用 Console API Key 时，代理按 API Token 计费；
- 多个客户端会共享同一宿主机账号的额度；
- 切换模型不能绕过五小时或每周限制；
- LiteLLM 只能在代理前增加路由、鉴权和预算，不能改变 Anthropic 上游额度。

## 8. 安全要求

- 不把 API Key、OAuth Token、银行卡信息或账号截图提交到 Git；
- 不在日志中打印完整凭据；
- 已经公开过的 Key 应立即轮换；
- 使用 LiteLLM 等网关时，应由网关管理下游 Key；
- claudecodeproxy 仍应只监听回环地址；
- 公开部署前必须隔离 Claude CLI 的工具和文件权限。

## 9. 操作检查清单

切换环境或计费方式后检查：

```bash
claude auth status --text
```

确认：

- 当前登录方式；
- 五小时重置时间；
- 每周额度；
- usage credits 是否启用；
- 自动充值和消费上限；
- Shell 中是否存在 `ANTHROPIC_API_KEY`。

本文对官方说明进行了概括和转述，价格、计划和限额可能变化，请以 Anthropic 官方页面为准。
