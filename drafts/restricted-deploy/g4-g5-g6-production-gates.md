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
| `staging.sagegogo.com`（staging，原名 voc） | true | false | 全 false | null |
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

结果：staging（原 `voc`，现 `staging.sagegogo.com`）当前 `legacy_login=false`，找回密码、注销、邀请校验、改密一并 503——上面 7 个失败测试就是证据。这与契约 §11 的 G6 判据（账号删除端到端通过）直接冲突。

需要裁决：每条路径归「随旧登录一起关闭」还是「独立开关」。不建议用放宽判据换绿。

### B. 登录意图可静默建档且不记条款（P0，需裁决）

- `backend/oidc_rp.py:236`：只有 `intent='register'` 要求条款版本，`intent='login'` 不要求。
- `backend/identity_link.py:107`：`agreement_version` 为空时直接返回，不落 `AccountProfile.agreement_version`。
- 生产 `registration_terms_version` 实测为 null、注册位全 false → 新主体只能走 login。

即：IdP 上任一新 subject 通过「登录」即可建立 Django 账号与个人 `BillingAccount`，且没有条款同意记录，违反契约 §8「条款同意版本与时间由 Django 记录」。需要裁决：login 遇新主体时是要求条款、还是进入「待补条款」状态且不建商务账户。

### C. 生产 IdP 侧证据缺失（P0，运维动作）

- 生产 IdP 连接器：**未做管理台回读**，但已通过备份恢复演练回读 `connectors` 行数与内容指纹；配置项是否可用（真实发信/发短信）仍未验证。
- 备份与 `SECRET_VAULT_KEK` 恢复演练：**已完成并通过**，见第 6 节。D9 的这条硬门禁不再是「无记录」。注意演练暴露了门禁措辞本身的问题：KEK 目前不参与任何凭据保护。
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

G4 四路径（在 `staging.sagegogo.com` + staging tenant，逐条留真实输出）：新用户建档、存量已验证邮箱关联、歧义（同邮箱两账号）、未验证邮箱不关联；每条记录 HTTP 码、`ExternalIdentity` 计数、`AuditEvent.action`。

G5 六项（冻结 App 指向 staging issuer）：登录、刷新、登出撤销、token 过期、错误 audience、错误 issuer。

G6 备份与恢复演练：**已执行，见第 5 节**。原计划的命令形态有问题——`pg_dump -U logto -d logto | gzip` 单文件不够用，详见下节测量。

```bash
# 实际落地（主机 /root/logto-prod-backup.sh，仓库 drafts/restricted-deploy/logto-prod-backup.sh）
/root/logto-prod-backup.sh                       # dump + globals + KEK，写入两个不同目录并回读校验
# 实际落地（主机 /root/logto-prod-restore-drill.sh）
/root/logto-prod-restore-drill.sh                # scratch 集群 + 仅用备份 env 启动 Logto + 指纹比对
```

## 5. G6 生产备份与恢复演练实测（2026-12-08，DRILL PASSED）

三条测量结论，全部推翻原先写在门禁里的假设：

1. **`pg_dump` 不足以恢复 Logto。** Logto 1.46 每个 tenant 用独立 PostgreSQL 角色运行（`logto_tenant_logto` 为 NOLOGIN 组、`_admin`、`_default` 才是应用实际连接的账号）。`pg_dump` 不含角色定义，只恢复 dump 的库启动后所有路由 500：`password authentication failed for user "logto_tenant_logto_default"`。必须另外产出 `pg_dumpall --globals-only`。
2. **`--no-privileges` / `--no-owner` 会把 tenant 库变成不可用。** 早期草稿用这两个参数，导入后 `permission denied for table logto_configs`（`aclcheck_error`）。改成 `pg_dump -Fc` + `pg_restore -U logto --exit-on-error` 后 GRANT 原样保留。另外 `GRANTED BY` 子句在 PG16 会被拒（`The grantor must have the ADMIN option on role "logto_tenant_logto"`），需在导入前剥掉，剥的时候必须连分号一起替换，否则留下语法错误。
3. **`SECRET_VAULT_KEK` 当前不保护任何东西。** 全 tenant 扫描 `encryptedDek` 信封计数为 **0**；连接器凭据以明文 JSON 存在 `connectors.config`（SES 的 `auth` 82 字符、SMS webhook 的 `authorization` 39 字符）。结论：**备份文件本身就是凭据库**。门禁原句「缺 KEK 时连接器 secret 不可恢复」描述的是一个还不存在的机制。因此备份的去向必须先加密，`/root/backup` 原先把 env 与 dump 放同一目录等于没有隔离，现已拆成 `DEST` 与 `KEK_DEST` 两个目录（脚本在两者相等时直接拒绝运行）。

实测输出（`/root/backup/logto-prod/drill-20261208T040308Z.log`）：

```text
kek copy ok length=44 sha256[:16]=5855a1124f117f0d (live matches backup)
roles restored logto_roles=4 role_memberships=2 (prod baseline: 2)
pg_restore completed without errors (owners and grants preserved)
tenant role can read logto_configs / applications / users / connectors
parity ok users rows=4 fingerprint=998b76f398f81bc6
parity ok applications rows=6 / connectors rows=2 / oidc_model_instances rows=114
parity ok passcodes rows=13 / resources rows=6 / scopes rows=13
kek NOT EXERCISED: 0 envelope-encrypted values in the whole tenant
credential exposure: connectors with plaintext credential keys = 2 (the dump IS the credential store)
scratch logto started using only the backed-up env file (DB_URL unmodified)
endpoint ok :3001/sign-in -> 302 (redirect to public ENDPOINT, not followed)
DRILL PASSED
```

恢复方式上没有 hack：scratch 集群用 `--network-alias logto-db` 顶替原 DSN 主机名，Logto 只吃备份出来的 env 文件，`DB_URL` 未改写——证明「只靠备份集」即可起一个可用的 IdP。内容一致性用整表指纹（`md5(string_agg(t::text ...))`）而非行数比对。演练全程在 `--internal` 网络上，出不了主机。

仍未覆盖：真实登录一次（需要发验证码，属生产写入，未授权）；异地副本（`OFFHOST` 未配置，脚本会显式打印 `offhost SKIPPED`）；cron 定时（写 `/etc/cron.d/` 需要单独授权，未装）。

## 6. 生产 SMS 验证码明文日志已修复（2026-12-08，已上线）

旧 `/opt/sage-sms-webhook/app.py` 把 `to`（完整手机号）和 `body`（含 Logto 传来的明文验证码）整条写进 `requests.jsonl`，并把腾讯云回包含 `PhoneNumber` 的结果原样落盘。实测该文件 15 行，**15 行全部带 PII 字段**。

修复已部署（不是提案）：

```text
pre  app.py sha256 74dc0b845012fccb…   post app.py sha256 8bd4104327b58ef9…（与仓库 sms-webhook/app.py 一致）
容器内对「已部署字节」跑 12 条断言：Ran 12 tests ... OK
生产 IdP 容器发起的真实 POST → status=200 {"ok": true, "skipped": true}
新日志首行：{"at": …, "type": "", "recipient": "redacted", "body_keys": [], "result": {"skipped": "missing phone or code"}}
requests.jsonl 权限 -rw-------（写入用 O_CREAT 0o600 + 事后 chmod，防止既有 0644 文件继续裸奔）
```

字段白名单 `("at","type","recipient","body_keys","template","result")` 在 `record()` 里强制执行，验证码／手机号／错误详情里的连续数字一律 `<redacted>`；只与手机号或验证码同现的腾讯云 `SerialNo` 才丢弃（工单要用的纯 UUID SerialNo 保留）。行为变化只有两处：500 响应体里的错误文本被脱敏，日志里查不到手机号了。

`WEBHOOK_SHARED_SECRET` 默认不设 → 401 网关处于关闭状态，本次部署零行为变更。要开启只需两端同时配：连接器 `authorization` 已有 39 字符值，把它写进 webhook 容器 env 即可，缺一侧就全站短信登录失效。旧文件与旧日志的备份：`/root/backup/sms-webhook/app.py.pre-redaction-20261208T040757Z`、`requests-leaked-20261208T040757Z.jsonl.gz`（均 0600，仍含历史明文验证码，销毁需要决定）。

## 7. staging 域名改名 voc → staging（2026-12-08，已完成）

`staging.sagegogo.com` 证书、nginx vhost、staging Logto 回调、`SAGE_ALLOWED_HOSTS`、healthcheck `Host` 五处一起换；`voc.sagegogo.com` 保留为 301。证据见 `README.md` 的「2026-12-08 域名改名」小节。改名前的 staging 浏览器 OIDC 验收属 `voc`，已失效，需在新域名重跑（会发真实验证码，需授权）。

## 8. 本轮之后仍不得声称的事

- 不得声明「账号已统一」或「生产已切换」：A/B 两项未裁决；生产 IdP 未做过一次真实登录。
- 不得把「DRILL PASSED」读成「备份安全」：备份集内含明文 SES／SMS 凭据，且副本只在这台机器上（`OFFHOST` 未配、cron 未装）。主机被毁 = IdP 与凭据同时丢失。
- 不得为通过测试而把 `SAGE_AUTH_LEGACY_LOGIN_ENABLED` 设 1，或从 `LEGACY_LOGIN_PATHS` 删项求绿。
- G7 前保留旧登录入口、`LoginIdentity` 与密码哈希。
- 任何生产写入（浏览器端到端、真实验证码发送、账号建档、装 cron、开 401 网关）需单独授权。
- `TENCENTCLOUD_SECRET_ID` 曾泄露在对话中，且 `docker inspect sage-sms-webhook` 会以明文回显该对密钥——轮换前不得声称腾讯云凭据安全。
