# 桌面端资源服务器契约（staging 实测）

本文的每一项都在 2026-12-08 的 staging 上真实跑通过，不是设计稿。
证据命令与返回体在最后一节。

## 1. 地址事实

| 名称 | 值 | 说明 |
| --- | --- | --- |
| API 基址（staging，可用） | `https://staging.sagegogo.com` | 桌面端点挂在同一域名下的 `/api/desktop/*` |
| 桌面 audience | `https://api.staging.sagegogo.com` | **仅** JWT `aud` 字符串，无 DNS、无 nginx server block |
| 生产 audience | `https://api.sagegogo.com` | 同上，`backend/desktop_auth.py` 的默认值 |
| 生产 API 基址 | 尚无 | 生产只部署了官网+IdP，`/api/desktop/*` 代码未上线 |

`api.sagegogo.com` 连接被重置是预期结果：它从来不是一个服务地址，只是
RFC 8707 resource indicator。任何把它当 base URL 去 GET 的代码都必须改掉。

## 2. IdP 端点

```
issuer      https://auth.staging.sagegogo.com/oidc
authorize   /oidc/auth
token       /oidc/token
jwks        /oidc/jwks
end_session /oidc/session/end
revocation  /oidc/token/revocation
native client_id   h3z9wxgeo56lpp5wz389l      # 名称是 sage-desktop-staging，校验用的是 id
redirect_uri       http://127.0.0.1:3000/callback
post_logout_uri    http://127.0.0.1:3000/
```

## 3. 授权请求：三个参数缺一不可

```
GET https://auth.staging.sagegogo.com/oidc/auth
    ?client_id=h3z9wxgeo56lpp5wz389l
    &response_type=code
    &redirect_uri=http://127.0.0.1:3000/callback
    &scope=openid profile desktop.commerce.read offline_access
    &state=<随机>
    &nonce=<随机>
    &code_challenge=<S256>
    &code_challenge_method=S256
    &resource=https://api.staging.sagegogo.com
    &prompt=consent
```

- `resource` 缺失 → Logto 发**不透明** access token，Django 无法本地验签。
- `offline_access` 缺失 → token 响应里**没有** `refresh_token`（实测）。
- `prompt=consent` 缺失 → 即使 `scope` 里写了 `offline_access` 也拿不到
  `refresh_token`（实测：返回体只有 `access_token/id_token/expires_in/scope`）。
- `scope` 里的业务 scope 只有在用户被绑定了对应 Logto role 时才会进 token；
  否则 `scope` 为空，Django 返回 `403 desktop-token-scope-denied`。

## 4. Token 响应与生命周期

access token 是 ES384 JWT。实测 payload：

```json
{"acr":"urn:logto:acr:1fa","amr":["sms"],"auth_time":1796721329,
 "jti":"...","sub":"36d4eb034eb8a","iat":1796721927,"exp":1796725527,
 "scope":"desktop.commerce.read","client_id":"h3z9wxgeo56lpp5wz389l",
 "iss":"https://auth.staging.sagegogo.com/oidc",
 "aud":"https://api.staging.sagegogo.com"}
```

| 项 | 值 |
| --- | --- |
| access token TTL | 3600 s（API resource `access_token_ttl`） |
| refresh token TTL | 14 天（app `refreshTokenTtlInDays`） |
| refresh 旋转 | 开启（`rotateRefreshToken: true`），每次刷新换新 RT |
| 复用旧 RT | **仍然成功**，Logto 未做链式失效 → RT 泄露后在 TTL 内一直可用 |
| `POST /oidc/token/revocation` | 200 空体；此后 RT 刷新报 `400 oidc.invalid_grant` |
| 撤销后的 access token | **继续有效到 `exp`**，最长 1 小时 |
| grant 绝对上限 | 180 天（Logto 默认 grant TTL） |

推论给桌面端：RT 必须放系统 keychain（不能放 renderer / 明文文件）；
`GET /oidc/me` 之外没有服务端会话可查，Django 侧也无状态吊销，
“立即踢下线”做不到，只能等 `exp` 或走账号停用（`403 desktop-account-disabled`）。

## 5. 端点

全部 `GET`，全部要求 `Authorization: Bearer <access_token>`，不读 cookie/session。

| 路径 | 200 载荷键 |
| --- | --- |
| `/api/desktop/account` | `account{id, displayName, email}` |
| `/api/desktop/billing` | `account`, `credits`, `capabilities`, `subscriptions` |
| `/api/desktop/orders` | `account_id`, `items[]`, `next_offset` |
| `/api/desktop/orders/{uuid}` | `order`, `payments[]`, `delivery`, `payment_attempt`, `refunds[]`, `invoice`, `needs_review`, `review_reasons[]` |
| `/api/desktop/subscriptions` | `items[]` |
| `/api/desktop/usage` | `account_id`, `items[]`, `offset`, `next_offset`, `total` |

成功信封：`{"state":"read", "source":"django-commerce", "currency":"CNY", ...}`。
`/api/desktop/account` 例外，只有 `state` + `account`（无 source/currency）。

金额一律**整数分**字符串 + `CNY`；时间一律 ISO-8601；分页只有 `offset`，
每页 50，`next_offset` 为 `null` 表示到底。`/orders` 和 `/usage` 只接受
`offset`，带任何其他 query 直接 `400`。`/orders/{uuid}` 的 uuid 必须是合法
UUID 格式，否则落到网站 catch-all 返回 `401 AUTH_REQUIRED`。

`order` 对象（`backend/commerce/billing.py:207`）：

```
id, account_id, status, amount_minor, currency, snapshot{...},
created_at, paid_at|null, plan_code, billing_cycle, seat_quantity
```

`payments[]`：`id, status, amount_minor, currency, paid_at`。
`status` 只可能是 `accepted` 或四个 review 态
（`duplicate_payment_review` / `identity_mismatch_review` /
`amount_mismatch_review` / `late_payment_review`），未知一律收敛为
`payment_review_required`。

`usage.items[]`：`id, kind(grant|reserve|settle|release|freeze|unfreeze|refund|unknown),
quantity, batch_id, source(subscription|purchased|unknown), order_id, reservation_id,
seat_id, occurred_at`。

`subscriptions.items[]`：`id, plan_code, billing_cycle, status(active|scheduled|expired),
period_start, period_end, next_credit_grant_at, prepaid_through, auto_renew,
cancellation_state, can_cancel, renewal_setup, renewal, capabilities`。

`billing.capabilities` 固定为 `{subscription:true, invoices:false,
payment_methods:false, refunds:false}` —— 发票/支付方式/退款接口**未开**，
UI 不要放入口。

## 6. 拒绝码

失败信封：`{"state":"refused","code":"..."}`。

| code | HTTP | 触发 |
| --- | --- | --- |
| `desktop-bearer-required` | 401 | 无 `Authorization: Bearer` |
| `desktop-token-malformed` | 401 | 段数≠3、base64url 坏、`sub`/`exp` 非法、token 含空白或 >16 KB |
| `desktop-token-unsupported-algorithm` | 401 | `alg` 不在 RS256/384/512、ES256/384/512 |
| `desktop-token-unknown-key` | 401 | `kid` 不在 JWKS，或 key 类型与 `alg` 不符 |
| `desktop-token-signature-invalid` | 401 | 验签失败 |
| `desktop-token-issuer-mismatch` | 401 | `iss` 不等 |
| `desktop-token-audience-mismatch` | 401 | `aud` 不含配置 audience |
| `desktop-token-client-mismatch` | 401 | `client_id` claim ≠ 配置的 application id |
| `desktop-token-expired` | 401 | `exp` 过期（容许 60 s 偏移） |
| `desktop-token-not-yet-valid` | 401 | `nbf` 在未来（容许 60 s 偏移） |
| `desktop-token-scope-denied` | 403 | `scope` 不含 `desktop.commerce.read` |
| `desktop-account-not-linked` | 403 | `(iss, sub)` 无 `ExternalIdentity`，**服务端不会自动建档** |
| `desktop-account-ambiguous` | 403 | 同 `(iss, sub)` 多条映射 |
| `desktop-account-disabled` | 403 | Django 用户停用 |
| `desktop-account-not-provisioned` | 403 | 已认证但无 personal `BillingAccount` |
| `desktop-method-not-allowed` | 405 | 非 GET |
| `desktop-request-invalid` | 400 | query 不合法（鉴权之后才校验） |
| `desktop-order-not-found` | 404 | 订单不属于该账户 |
| `desktop-auth-unconfigured` | 503 | 服务端缺 `SAGE_DESKTOP_OIDC_ISSUER/_JWKS_URI` |
| `desktop-jwks-unavailable` | 503 | JWKS 拉取失败/超限/无可用 key |

注意顺序：`method → 鉴权 → 账户存在 → query 校验`。所以 offset 写错在
未鉴权时只会得到 401，调试时不要误判成“query 校验坏了”。

### 已实测的拒绝（2026-12-08，staging）

| code | 验证方法 |
| --- | --- |
| `desktop-bearer-required` | 不带 `Authorization` 直接请求 |
| `desktop-token-malformed` | `Bearer abc.def.ghi` |
| `desktop-token-signature-invalid` | 改动真实 token 签名片段 |
| `desktop-token-expired` | 用真实签发、已过期 2 小时的 Logto token（签名仍有效） |
| `desktop-token-audience-mismatch` | 临时建一个探针 API resource，签发 `aud` 指向它的真实 token 再请求 |
| `desktop-token-issuer-mismatch` | 临时起一个 `SAGE_DESKTOP_OIDC_ISSUER` 指向生产 issuer 的实例，送签名有效的 token |
| `desktop-method-not-allowed` | `POST /api/desktop/orders` |
| `desktop-request-invalid` | `?offset=abc` |
| `desktop-order-not-found` | 合法格式但不存在的 UUID |

探针 resource 与临时实例用完即删，不留残留行（验证前后 `scope_carriers` 保持 2）。
`iss → aud → client_id → sub → exp → nbf → scope` 是这个顺序，所以过期 token 也能用来验
前面的检查项，反之不成立。

未实测：`desktop-jwks-unavailable`（需要切断 egress）、`desktop-account-ambiguous`
（需要制造重复映射，会破坏唯一索引，暂不做）。


## 7. 邮箱：没有客户端可调用的中继

设计上不存在。发信只在服务端经腾讯云 SES（`SesClient`），按用途分模板 ID，
`SAGE_AUTH_EMAIL_TRANSPORT=ses`；`/api/auth/email/*` 类接口不接受自由正文。
如果桌面端需要邮件，走既有服务端流程，不要要求开开放中继。

## 8. 账号打通（必须有一步网站登录）

Django 只在**网站 OIDC 回调**里写 `ExternalIdentity(issuer, subject, user)`，
桌面 bearer 侧只读、绝不建档。所以桌面首登遇到全新 IdP 主体必然
`403 desktop-account-not-linked`。当前 staging 的可用路径是：
先在浏览器完成一次网站登录（同 issuer / 同 sub），再让桌面端取 token。
这条限制是否与“login 意图静默建档”一起放宽，等服务端裁决。

## 9. 生产上线还缺的四件事

生产 `/api/desktop/*` 可用前需要，且目前**一件都没做**：

1. 部署含 `backend/desktop_*.py` 与 `api/desktop` 路由的镜像（线上仍是 11-26 构建）。
2. 生产 compose 配 `SAGE_DESKTOP_OIDC_*`，audience 用 `https://api.sagegogo.com`，
   client id 用生产 native application id。
3. 生产 Logto 建 API resource（indicator `https://api.sagegogo.com`）
   + scope `desktop.commerce.read` + reader role，并把 role 绑到目标用户。
   这一步用同目录的 `logto-desktop-rbac.sh`（已在 staging 验证幂等：二次执行全部
   `INSERT 0 0`；`--check` 只读不落库）。不要手改库——staging 这次的绑定就是手改的，
   属于环境漂移，脚本是它的替代品。
4. 决定生产 website↔desktop 映射打通方式（见第 8 节）。

## 10. 复现证据

```
# 200 读接口
AT=$(cat access_token)
curl -H "Authorization: Bearer $AT" https://staging.sagegogo.com/api/desktop/account
# {"state": "read", "account": {"id": "2", "displayName": "sms_e2e_staging", "email": ""}}
curl -H "Authorization: Bearer $AT" https://staging.sagegogo.com/api/desktop/billing
# {"state": "read", "source": "django-commerce", "currency": "CNY", "account": {...},
#  "credits": {"available": "0", "reserved": "0", "consumed": "0", "expired": "0",
#              "frozen": "0", "refunded": "0", "batches": [], "refunds_available": false},
#  "capabilities": {"subscription": true, "invoices": false, "payment_methods": false, "refunds": false}, "subscriptions": []}

# 拒绝面
curl https://staging.sagegogo.com/api/desktop/account                     # 401 desktop-bearer-required
curl -H "Authorization: Bearer abc.def.ghi" .../account                   # 401 desktop-token-malformed
curl -X POST -H "Authorization: Bearer $AT" .../orders                    # 405 desktop-method-not-allowed
curl -H "Authorization: Bearer $AT" ".../orders?offset=abc"               # 400 desktop-request-invalid
curl -H "Authorization: Bearer $AT" .../orders/00000000-0000-4000-8000-000000000000  # 404 desktop-order-not-found

# 撤销
curl -X POST -d "token=$RT&client_id=h3z9wxgeo56lpp5wz389l&token_type_hint=refresh_token" \
     https://auth.staging.sagegogo.com/oidc/token/revocation              # 200 空体；后续 refresh 400 oidc.invalid_grant
curl -H "Authorization: Bearer $AT" .../account                           # 仍 200，直到 exp
```
