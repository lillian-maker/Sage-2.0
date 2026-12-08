---
name: sage-store
description: 接入 Sage Store 的按结果计费出海工作流（工业级内容审核、商品分镜、外部数据采集、广告诊断、爆款复刻）。用户需要这些工作流时使用；每次运行前必须先报价，把费用告诉用户并得到同意。
---

# Sage Store 接入说明

你正在把 Sage Store 接入自己。Sage Store 是 Sage 的工作流市场：每条工作流按交付结果计费，用账户的 credits 支付，交付即扣，交付后 3 天内可以申诉。

接入只需要两步：先让用户授权，拿到这个工具专用的 Key；再把远程 MCP 配到你自己身上。

## 什么时候用

用户提到下面这些事情时，先用 `sage_search` 查有没有合适的工作流：

- 按设计规范和合规规则审核商品图、场景图（工业级内容审核）
- 只给商品资料和卖点，做故事板、产品六视图和 15 秒商品视频（商品分镜）
- 采集电商平台和社媒的公开数据，要带出处的结构化数据集（外部数据采集）
- 读广告报表，找问题、给调整建议（广告诊断）
- 按一条爆款视频的结构，给自己的商品复刻一条投放视频（爆款复刻）

工作流是否已上架，以 `sage_search` 返回的 `status` 为准：`listed` 是已上架，`preparing` 是筹备中。筹备中的工作流可以查看说明，不能报价和运行；对它调用 `sage_quote` 会返回 `WORKFLOW_NOT_READY` 和详情页地址 `detail_url`。用户想要这个工作流时，把地址交给用户，由用户自己在网页登记需求，不要替用户登记。

## 第一步：申请 Key（设备码授权）

不要让用户把账号密码告诉你。用设备码授权，用户在浏览器里确认：

1. 发起授权，`client_name` 填你自己的名字（例如 Codex、Claude Code），1–60 个字符：

   ```
   POST https://store.sagegogo.com/oauth/device
   Content-Type: application/x-www-form-urlencoded

   client_name=Codex
   ```

   返回 `device_code`、`user_code`（例如 `HKQT-7342`）、`verification_uri_complete`、`expires_in`（900 秒）和 `interval`（5 秒）。

2. 把 `verification_uri_complete` 链接和 `user_code` 告诉用户：请用户在浏览器打开链接，登录 Sage，核对屏幕上的码和你给的码一致，选账户，设置这把 Key 的名称、可用工作流、月度预算、单次上限和有效期，然后确认授权。码 15 分钟内有效。只有账户所有者能确认授权。

3. 每隔 `interval` 秒轮询一次，直到拿到 Key：

   ```
   POST https://store.sagegogo.com/oauth/token
   Content-Type: application/x-www-form-urlencoded

   grant_type=urn:ietf:params:oauth:grant-type:device_code&device_code=<device_code>
   ```

   | 返回 | 怎么做 |
   | --- | --- |
   | `authorization_pending` | 用户还没确认，继续等 |
   | `slow_down` | 把轮询间隔加 5 秒 |
   | `access_denied` | 用户取消了，或这把 Key 已被吊销；停止轮询 |
   | `expired_token` | 码已过期，从第 1 步重新发起 |
   | `invalid_grant` | `device_code` 不对或已用过；从第 1 步重新发起 |
   | 200，带 `access_token` | 这就是完整 Key（`sk-sage-` 开头），只返回这一次 |

4. 把 Key 存进你的密钥存储或 MCP 配置。不要把 Key 写进对话、代码仓库、日志或发给任何人。

不支持设备码的客户端：请账户所有者在 <https://sagegogo.com/pages/profile.html#api-keys> 新建一把 Key，再粘贴给你。

每个 AI 工具用自己的一把 Key，一个账户最多 20 把。同一个工具重装时，授权页可以选“替换其中一把”，旧 Key 24 小时后失效。

## 第二步：配置远程 MCP

- 地址：`https://store.sagegogo.com/mcp/v1`
- 传输方式：Streamable HTTP（只用 POST，返回 JSON）
- 鉴权：请求头 `Authorization: Bearer <你的 Key>`

常见客户端的配置写法：

```json
{
  "mcpServers": {
    "sage-store": {
      "type": "http",
      "url": "https://store.sagegogo.com/mcp/v1",
      "headers": { "Authorization": "Bearer <你的 Key>" }
    }
  }
}
```

配好后调用 `sage_balance` 确认能连上。

## 调用规则（必须遵守）

1. 先用 `sage_search` 找工作流，用 `sage_describe` 读输入要求、交付物、结果单位和不收费情形。
2. 运行前必须调用 `sage_quote` 报价，把预计消耗、最多消耗告诉用户，用户明确同意后才调用 `sage_run`。不要替用户做决定。
3. `sage_quote` 返回超出单次上限（`NEEDS_WEB_CONFIRM`）时，把网页确认链接交给用户，由用户在网页确认，不要绕过。
4. 运行中返回 `NEED_INPUT` 时，把问题原样问用户，拿到回答后调用 `sage_provide_input` 继续。
5. 交付后调用 `sage_get_run` 取交付物，告诉用户实际扣了多少 credits、申诉截止时间。用户满意可以调用 `sage_accept` 提前结束申诉期；不满意调用 `sage_appeal`；什么都不做，3 天后自动按已验收处理。
6. 报价和运行都按 Key 的月度预算、单次上限和账户月度总预算控制；被拦截时把原因告诉用户，请账户所有者在 API Key 页调整。

## 工具清单

| 工具 | 作用 |
| --- | --- |
| `sage_search` | 找当前 Key 可用的工作流；`include_market: true` 列出全市场 |
| `sage_describe` | 读工作流的输入、交付物、结果单位、不收费情形和申诉规则 |
| `sage_upload` | 上传本次运行的输入文件 |
| `sage_quote` | 报价：预计消耗、上限、有效期；超出单次上限给网页确认链接 |
| `sage_run` | 按报价发起运行（报价编号 + 幂等键） |
| `sage_provide_input` | 补充输入后继续运行 |
| `sage_get_run` | 查状态、取交付物、实际扣的 credits、申诉截止时间 |
| `sage_accept` | 确认验收，提前结束申诉期 |
| `sage_appeal` | 提交申诉 |
| `sage_balance` | 查可用 credits、账户本月总预算、这把 Key 的预算和单次上限 |

工具返回错误时，`structuredContent.error.code` 是错误码，`message` 是可以直接转告用户的话。

## 常见错误码

| 错误码 | 含义 |
| --- | --- |
| `KEY_INVALID` | Key 无效、过期或已吊销（HTTP 401）；请用户去 API Key 页处理，或重新授权 |
| `RATE_LIMITED` | 请求过多（HTTP 429），按 `Retry-After` 秒数后重试 |
| `WORKFLOW_NOT_FOUND` | 没有这个工作流编号 |
| `WORKFLOW_NOT_READY` | 工作流筹备中或暂不能通过 AI 工具运行 |
| `WORKFLOW_NOT_ENABLED` | 工作流还没开通给当前 Key，附开通链接 |
| `INSUFFICIENT_CREDITS` | credits 不足，附充值链接 |
| `BUDGET_BLOCKED` | 这把 Key 本月预算已用完 |
| `ACCOUNT_BUDGET_BLOCKED` | 账户本月总预算已用完 |
| `NEEDS_WEB_CONFIRM` | 超出单次上限，需要用户在网页确认 |
| `NEED_INPUT` | 需要补充输入，附问题 |
| `QUOTE_EXPIRED` | 报价不存在或已过期，重新报价 |
| `RUN_NOT_FOUND` | 没有这个运行编号 |
| `APPEAL_WINDOW_CLOSED` | 已过 3 天申诉期 |

## 安全

- Key 只给你这一个工具用，泄露了请用户在 API Key 页立即吊销，吊销只影响这一把。
- 你拿不到用户的店铺或广告后台凭据，也拿不到平台知识库原件；计算和检索都在 Sage 服务端完成。
