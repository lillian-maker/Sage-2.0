# G4/G5/G6 生产门禁实测与待办 · 2026-12-08

- 基线：Sage-2.0 `feat/logto-connectors-g3` @ `c14c0c2`（含本次未提交的显示名修复，8 个提交未进 `main`）
- 契约：Sage 仓 `docs/specs/2026-11-25-account-identity-contract.md` §11；决策 `ADR-0541` D9
- 本文只记录**实际命令输出**与**未闭合门禁**。未运行的项标「未运行」，不得当作通过。

## 1. 线上只读实测（2026-12-08，本机 curl）

| 探针 | `auth.staging.sagegogo.com` | `auth.sagegogo.com` |
| --- | --- | --- |
| discovery 可达 | 200 | 200 |
| `issuer` | `https://auth.staging.sagegogo.com/oidc` | `https://auth.sagegogo.com/oidc` |
| `/oidc/jwks` key 数 | 1 | 1 |
| `/console` 公网 | 404 | 404 |
| 根路径 | 302 → `/unknown-session` | 302 → `/unknown-session` |
| `/api/status` | 未运行 | 204 |

官网能力位（`GET /api/auth/session` → `capabilities`）：

| 站点 | `oidc_login` | `legacy_login` | 注册类 | `registration_terms_version` |
| --- | --- | --- | --- | --- |
| `voc.sagegogo.com`（staging） | true | false | 全 false | null |
| `www.sagegogo.com` / 顶点域（生产） | true | **true** | 全 false | null |

**勘误**：`drafts/restricted-deploy/README.md` 记载「生产官网/App 未切换」与实测不符——生产官网已启用统一登录（OIDC），旧密码登录同时保留，属双轨窗口；生产登录页 `/pages/auth.html` 与 `/pages/auth-oidc.js` 均已发布。生产 App 未切换：未运行验证。

## 2. 后端测试实测与基线对照

同一环境（`SAGE_ENV=test`、SQLite 隔离设置、无网络、无生产凭据）跑 `backend/*_tests.py` 全部 24 个模块：

```text
Ran 652 tests in 56.600s
FAILED (failures=18, skipped=51)
```

按原因分类：

| 类别 | 数量 | 判定 |
| --- | --- | --- |
| 缺 `PLAYWRIGHT_MODULE`／浏览器模块目录 | 11 | 环境门禁。`main` 基线同样 11 项全失败，非本分支引入 |
| `invitation_tests` 4 项、`sms_tests` 3 项返回 503 `LEGACY_AUTH_DISABLED` | 7 | **真实回归**。`main`（`11e8d3f`）同环境跑这两个模块：`Ran 44 tests ... OK (skipped=3)` |
| 显示名兜底新增断言 | +2 项 | 修复前 Red（`'' != 'logto-uname'`、`'' != 'logto-pref'`），修复后 Green；`backend/oidc_rp_tests.py` |

## 3. 阻塞生产切换的三项

### A. 旧登录开关的范围过宽（P0，需裁决）

`backend/views.py:37-44` 的 `LEGACY_LOGIN_PATHS` 把 18 条路径一起纳入开关，`backend/views.py:552` 在 `AUTH_LEGACY_LOGIN_ENABLED=0`（`backend/settings.py:121` 默认即 0）时统一返回 503。除真正的登录入口外，还包含：

- `auth/recovery/start|verify|complete`：找回密码
- `auth/cancel`：账号注销申请
- `auth/invitation-check`、`auth/challenges`、`auth/verify`：商务邀请校验与改密挑战

结果：staging（`voc`）当前 `legacy_login=false`，找回密码、注销、邀请校验、改密一并 503——上面 7 个失败测试就是证据。这与契约 §11 的 G6 判据（账号删除端到端通过）直接冲突。

需要裁决：每条路径归「随旧登录一起关闭」还是「独立开关」。不建议用放宽判据换绿。

### B. 登录意图可静默建档且不记条款（P0，需裁决）

- `backend/oidc_rp.py:236`：只有 `intent='register'` 要求条款版本，`intent='login'` 不要求。
- `backend/identity_link.py:107`：`agreement_version` 为空时直接返回，不落 `AccountProfile.agreement_version`。
- 生产 `registration_terms_version` 实测为 null、注册位全 false → 新主体只能走 login。

即：IdP 上任一新 subject 通过「登录」即可建立 Django 账号与个人 `BillingAccount`，且没有条款同意记录，违反契约 §8「条款同意版本与时间由 Django 记录」。需要裁决：login 遇新主体时是要求条款、还是进入「待补条款」状态且不建商务账户。

### C. 生产 IdP 侧证据缺失（P0，运维动作）

- 生产 Logto 连接器：从公网无法判定（`/api/sign-in-exp` 需管理令牌，实测 401）。**未运行**管理台回读，因此「生产已具备可用登录方式」不成立。
- 备份与 `SECRET_VAULT_KEK` 恢复演练：无记录。D9 明确「生产切换前必须完成备份与回滚演练」。
- G5 六项（App 登录／刷新／登出撤销／token 过期／audience 错／issuer 错）：仅在 staging tenant 验过 scope 签发与撤销，生产 native client、`https://api.sagegogo.com` audience 未建。
- G3 短信：缺 SecretId/SecretKey/SDKAppID/签名/四类单占位符模板，未配置。

## 4. 待执行验收单（命令，尚无输出即未运行）

管理台一律经 SSH 隧道，公网不开 3202：

```bash
ssh -L 3202:127.0.0.1:3202 <user>@<prod-host>
```

生产 IdP 只读回读（在隧道内或主机上执行，输出脱敏）：

```bash
curl -fsS https://auth.sagegogo.com/oidc/.well-known/openid-configuration | jq -r .issuer
curl -fsS https://auth.sagegogo.com/oidc/jwks | jq '.keys | length'
ss -ltnp | grep -E ':(3201|3202)\b'      # 必须仅 127.0.0.1
docker logs sage-logto-production-logto-1 2>&1 | grep -ciE 'secret|password|token'
```

G4 四路径（在 `voc` + staging tenant，逐条留真实输出）：新用户建档、存量已验证邮箱关联、歧义（同邮箱两账号）、未验证邮箱不关联；每条记录 HTTP 码、`ExternalIdentity` 计数、`AuditEvent.action`。

G5 六项（冻结 App 指向 staging issuer）：登录、刷新、登出撤销、token 过期、错误 audience、错误 issuer。

G6 备份与恢复演练：

```bash
docker compose --env-file <prod-env> -f compose.logto.prod.yaml \
  exec -T logto-db pg_dump -U logto -d logto | gzip > /secure/backup/logto-$(date -u +%Y%m%dT%H%M%SZ).sql.gz
# 独立 scratch 库导入 → 临时实例指向该库 → discovery 与一次真实登录可用
```

缺 KEK 时连接器 secret 不可恢复；未做恢复演练不得声称备份可用。

## 5. 本轮之后仍不得声称的事

- 不得声明「账号已统一」或「生产已切换」：A/B 两项未裁决、C 类证据未运行。
- 不得为通过测试而把 `SAGE_AUTH_LEGACY_LOGIN_ENABLED` 设 1，或从 `LEGACY_LOGIN_PATHS` 删项求绿。
- G7 前保留旧登录入口、`LoginIdentity` 与密码哈希。
- 任何生产写入（浏览器端到端、真实验证码发送、账号建档）需单独授权。
