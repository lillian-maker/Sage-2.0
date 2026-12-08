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
| `invitation_tests` 4 项、`sms_tests` 3 项返回 503 `LEGACY_AUTH_DISABLED` | 7 | **真实回归，已闭合**（见 3A）。本分支修复前：`Ran 44 tests ... FAILED (failures=7, skipped=3)`；`main`（`11e8d3f`）同环境同两模块：`OK (skipped=3)`——说明由本分支引入。收窄开关后复跑恢复 `Ran 66 tests ... OK (skipped=3)`（含新增边界断言） |
| 显示名兜底新增断言 | +2 项 | 修复前 Red（`'' != 'logto-uname'`、`'' != 'logto-pref'`），修复后 Green；`backend/oidc_rp_tests.py` |

## 3. 阻塞生产切换的项（A 已闭合，B/C 未闭合）

### A. 旧登录开关的范围过宽（P0，已裁决并落地 2026-12-08）

原实现把 18 条路径一起纳入 `LEGACY_LOGIN_PATHS`（`backend/views.py`），`AUTH_LEGACY_LOGIN_ENABLED=0` 时统一 503。除登录入口外还连带关掉了找回密码、账号注销、邀请校验、改密挑战——与契约 §11 的 G6 判据（账号删除端到端通过）直接冲突，也正是上面那 7 个失败测试的成因。

**裁决（用户 2026-12-08）**：开关只关 `password-login`、`register/*`、`captcha`、`resend`。已落地为五项集合，其余 13 条路径脱离开关。

新增两条锚定边界的测试（`backend/oidc_rp_tests.py::OidcLegacySwitchTests`），不是放宽判据而是把裁决写死：

- `test_switch_closes_sign_in_entries_only`：五项逐条必须 503 + `LEGACY_AUTH_DISABLED`。
- `test_account_maintenance_stays_reachable_when_switch_is_off`：`cancel`、`recovery/start|verify|complete`、`invitation-check`、`challenges`、`verify`、`google/start` 逐条必须**不是** 503。全部用 POST 发，避开「方法不匹配先 405、根本没走到开关」的假绿。

全量：`SAGE_ENV=test manage.py test backend --pattern "*_tests.py"` → `Ran 942 tests ... FAILED (failures=11, skipped=79)`，11 项全在 `browser_tests`／`website_browser_tests`，与 `main` 基线同集合（缺浏览器模块），无回归。

**遗留一处需你确认**：按这条裁决，`auth/google/*` 那 8 条不再受开关约束，也就是留着一条不经统一 IdP 的登录路。生产与 staging 都没启用 Google 登录，所以今天无实害；但如果这个开关的语义是「关掉所有非统一 IdP 的登录」，Google 应该并进来，或单开一个 `AUTH_LEGACY_GOOGLE_ENABLED`。当前代码按你的字面裁决执行，未擅自加集合。

### B. 登录意图可静默建档且不记条款（P0，待裁决，附建议）

现状三条串起来就是一条通路：

- `backend/oidc_rp.py:236`：只有 `intent='register'` 要求条款版本，`intent='login'` 不要求。
- `backend/identity_link.py:107`（`_record_agreement`）：`version` 为空直接 `return None`，不落 `AccountProfile.agreement_version`。
- `pages/auth-oidc.js:66`：前端只在 `mode === 'register'` 时才带 `agreement_acceptance`。
- 生产 `registration_terms_version` 实测 null、注册能力位全 false → 新主体只能走 login。

结果：IdP 上任一新 subject 走「登录」就能拿到 Django 账号 + 个人 `BillingAccount`，且没有任何条款同意记录，违反契约 §8「条款同意版本与时间由 Django 记录」。

**建议：把条款检查从 `intent` 挪到「建档」这个真实事件上（选项 A）。** `intent` 只是 UI 措辞，法律事件是「第一次为该主体创建账号」。做法：`_provision_user` 在 `agreement_version` 为空时抛 `terms-required`，callback 映射成 422 并用既有的 `_flow_error` 跳回登录页；既有主体（含历史密码账号的关联）不受影响，不要求重新同意。前端配套改一处：**登录与注册都采集勾选并一律上送**，由服务端决定要不要用它——服务端不能告诉前端「这个主体是新的」，那等于泄露账号存在性。

代价要讲清楚：这条上线后，只要 `SAGE_AUTH_REGISTRATION_TERMS_READY` 不是 1、版本没定稿，**新客注册事实上关闭**（老用户登录不受影响）。在条款文本定稿前这多半正是你要的状态，但它得是一次有意识的决定，而不是测试红的。

另外两个选项：B「允许建档但落 `pending_terms` 状态、不建商务账户」——不阻断浏览，代价是多一个状态要覆盖 G6 注销与数据保留，而且「用了服务未同意条款」的窗口仍在；C「login 也一律要求条款」——改动最小，但老用户每次冷启动登录都要点一次，且无法区分首次。都不如 A 干净。

不建议现在做的：条款版本升级（v1→v2）时要求重签。`_record_agreement` 已具备覆盖能力，但触发点属于 G7 之后的事。

### C. 生产 IdP 侧证据缺失（P0，运维动作）

- 生产 IdP 连接器：**未做管理台回读**，但已通过备份恢复演练回读 `connectors` 行数与内容指纹；配置项是否可用（真实发信/发短信）仍未验证。
- 备份与 `SECRET_VAULT_KEK` 恢复演练：**已完成并通过**，见第 5 节。D9 的这条硬门禁不再是「无记录」。注意演练暴露了门禁措辞本身的问题：KEK 目前不参与任何凭据保护。
- G5 六项（App 登录／刷新／登出撤销／token 过期／audience 错／issuer 错）：仅在 staging tenant 验过 scope 签发与撤销，生产 native client、`https://api.sagegogo.com` audience 未建。

改名后重跑 staging 端到端的前置约束（2026-12-08 只读实测，`sage-logto-staging-logto-db-1`）：staging tenant 的 `connectors` 只有 **1 条 `simple-mail-transfer-protocol`（SES，config 2268 字符）没有任何 SMS 连接器**；`users` 2 行，`primary_email`／`primary_phone` 全为空。所以 staging 侧目前**只能走邮箱验证码**，要按手机号跑就得先给 staging 加 `http-sms` 连接器（一次写入）。web client `qm3ykssujwpv0jvt14abv` 的回调已随改名更新：`webUri=https://staging.sagegogo.com`、`redirectUris=[…/api/auth/oidc/callback]`、`postLogoutRedirectUris=[https://staging.sagegogo.com/]`（读自 `oidc_client_metadata`，secret 字段未取）。生产 tenant 对比：`users=4`、其中 `primary_phone` 非空 3 行、`with_email=0`——生产只跑通了手机号这条路。
- G3 短信：**配置已就绪**（更正 2026-12-08 的旧说法）。生产侧 `http-sms` 连接器实例 `rp1bjjwstqb1` 带 `authorization`，主机 webhook 容器 env 有 SDKAppID、签名与四个模板号。仍未验证的是「生产真的发出过一条验证码」——修复日志那轮只做了空体探测（`200 skipped`），不触碰腾讯云。
- G3 短信（staging 侧）：**2026-12-08 已补齐**，见第 9 节。staging tenant 此前只有 SES，现插入 `http-sms` 实例 `f096dd98c0ea9` 并开启 phone 登录方式；另起了独立的 staging webhook 容器，401 网关在此首次实测通过。仍未验证的还是「真的发出过一条验证码」。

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
# 实际落地（2026-12-08 追加，见第 6 节）
/root/logto-prod-backup-verify.sh                # 监控监控者：新鲜度/可解析/校验和/密钥分离/权限
/root/logto-prod-offhost.sh                      # 加密出主机的准备步骤，缺桶时 exit 2
```

仍需操作者提供才能闭合的只剩一条（第 6.3 节）：一个异地桶 + 只写子账号密钥 + 允许装哪个通道。填好 `/root/logto-prod-offhost.conf` 当晚 06:20 自动开始上传，无需再改 crontab。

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

仍未覆盖：真实登录一次（需要发验证码，属生产写入，未授权）；异地副本（见第 6.3 节：加密包已能产出并通过解密回读，**目标桶未定，尚未出主机**）。原第 4 节写的「cron 定时未装」已过期，见第 6.1 节。

## 6. 备份常态化：cron、监控监控者、异地加密副本（2026-12-08 已落地）

### 6.1 定时任务 `/etc/cron.d/sage-logto-backup`（0644）

三条，与既有 `sage-prod`（03:30 应用库）错峰；摘要进 `/var/log/sage-cron.log`（沿用既有 `RUN`/`ALERT` 格式），明细进 `/var/log/sage-logto-backup.log`，失败另写 `/var/log/sage-cron-alerts.log`：

| 时间 | 动作 | 失败处理 |
| --- | --- | --- |
| 03:40 | `/root/logto-prod-backup.sh` dump + globals + 密钥副本（分目录） | 非零 → ALERT |
| 05:55 | `/root/logto-prod-backup-verify.sh` 监控监控者 | 非零 → ALERT（自带每条明细） |
| 06:20 | `/root/logto-prod-offhost.sh` 加密出主机 | 有 conf 才执行；无 conf 只写 `skipped` 摘要，不告警 |

用 `date -Is` 而不是 `date +...%...`：crontab 里 `%` 是换行符。三个日志文件预先以 0600 建立，否则 cron 首次写入会按默认 umask 创建成 0644。cron 装载能力本轮已用一次性探针验证（15:11 落盘）。

### 6.2 监控监控者 `logto-prod-backup-verify.sh`

生产租户从 11-26 起没人备份而无人察觉，根因就是没人读退出码。这个脚本用五个独立角度判断「备份集是否真的可用」，任何一条失败都追加一条 ALERT：新鲜度（<26h）、`pg_restore --list` 能否解析且 `applications/connectors/users` 三表都有数据、`SHA256SUMS` 校验和是否与字节一致、密钥材料是否仍在独立目录（含 globals/env/db_pass 三类文件名扫描）、以及 `find -perm /077` 是否出现组/全局可读文件。

红测证据（故意破坏备份集）：一次跑出 **13 条正确检测**、`red_test_rc=1`、告警文件 `-rw-------`。本轮另补两条异地门禁，用 `touch -d 2026-11-30` 与移走 bundle 两种方式验证：

```text
FAIL: shipping is configured but no encrypted bundle exists in /root/backup/logto-prod
verify FAILED - 1 problem(s) → redA_rc=1
FAIL: encrypted bundle is 207h old: .../logto-20261208T035248Z.offhost.tar.gz.gpg
verify FAILED - 1 problem(s) → redB_rc=1
verify ok dump=logto-20261208T072629Z.dump ... dump_age_h=0 data_tables=79 → green_rc=0
```

异地检查只在 `/root/logto-prod-offhost.conf` 存在（非空）时生效——目标未定之前告警只会淹没真信号。注意 `-s`（非空）而不是 `-e`：空文件测试曾让红测假绿，已用带内容的占位文件复测。

顺带清掉一处真实问题：`/root/backup` 下历史产物有 6 个 0644（nginx 包、staging 库 dump、改名前的 vhost 备份等），已全部 `chmod 600`，复查 `find -perm /077` 计数 0。

### 6.3 异地加密副本 `logto-prod-offhost.sh`——**已就绪，缺一个桶**

顺序是：dump + globals + env + db_pass 收进临时目录 → `tar` → `gpg --symmetric --cipher-algo AES256`（口令文件在 `/root/backup-kek/logto-prod/offhost.pass`，0600，`openssl rand -base64 32` 生成，全程未回显）→ **在本机解密并回读**（`pg_restore --list` + 必须含 `TABLE DATA public connectors`）→ 记 `SHA256SUMS-OFFHOST` → 才谈上传。实测：

```text
2026-12-08T15:26:30+08:00 logto-offhost roundtrip ok bundle_bytes=105520 dump_bytes=434774
2026-12-08T15:26:30+08:00 logto-offhost ENCRYPTED BUT NOT SHIPPED - set COSCMD=1, RCLONE=1 or OFFHOST_URL
offhost_rc=2
```

密文头核对：`symkey enc packet: version 4, cipher 9, aead 0, s2k 3, hash 8 / count 65011712 (255)` —— cipher 9 = AES256，s2k 3 = 迭代加盐（约 6500 万次），口令不在 argv 也不在日志。解密后成员列表确认四个部件齐全（dump 434774 / globals 769 / env 475 / db_pass 49 字节）；对密文 `grep "CREATE ROLE logto"` 命中 0。

上传通道做成可插拔而**没有替你装任何软件**，因为主机现状是 `coscmd=none coscli=none rclone=none s3cmd=none aws=none`、`pip3=none`（`python3` 有），而 COS 域名出网正常（匿名访问 `cos.ap-guangzhou.myqcloud.com` 返回 403=可达），`/root` 剩余 463G。三个通道任选其一，配置写在 `/root/logto-prod-offhost.conf`（0600，只放开关与桶名前缀，厂商密钥交给工具自己的 0600 配置）：

| 通道 | conf 里写 | 需要装 | 备注 |
| --- | --- | --- | --- |
| `COSCMD=1` | `COS_BUCKET`、`COS_REGION` | `pip3 install coscmd`（要先装 pip） | 官方 SDK CLI，`coscmd config` 存密钥 |
| `RCLONE=1` | `RCLONE_REMOTE` | rclone 单文件静态二进制 | 走 COS 的 S3 兼容端点，通用性最好 |
| `OFFHOST_URL` | `OFFHOST_URL`、`OFFHOST_TOKEN_FILE` | 无（用系统 curl） | 适合自建对象存储/WebDAV 网关；token 从文件读进 header，不进 argv |

我**没有**手写 COS v5 签名（`q-sign-algorithm=sha1`）来避免装工具：那是一段在拿到真实桶和只写密钥之前无法验证的代码，不想把未验证的签名器放进生产链路。另外把 `logto-prod-backup.sh` 里原来那条 `OFFHOST` 递归上传分支改成**硬失败**——它会明文上传整个 `$DEST`，而按第 5 节实测 `$DEST` 就是凭据库；同时给它补上 `.offhost.tar.gz.gpg` 的保留期删除。

口令托管必须由操作者本人在自己的终端完成（值不进对话、不进日志、不进我的上下文）：

```bash
ssh root@81.68.192.59 'cat /root/backup-kek/logto-prod/offhost.pass'   # 44 字符，自己抄到本机之外
```

生成方式是 `umask 077; openssl rand -base64 32 > …/offhost.pass`（0600，45 字节含换行）。恢复时解密：`gpg --batch --decrypt --passphrase-file …/offhost.pass -o bundle.tar <bundle>.gpg && tar -xf bundle.tar`。

## 7. 证书续期后 nginx 从不重载（主机级隐患，已修）

`certbot 2.8.0` + `certbot-renew.timer` 在本机管着全部证书，但续期后没有任何动作让 nginx 重新读证书——nginx 只在加载配置时读一次。也就是说每次自动续期实际上都没生效，直到有人手工 reload。已加 `/etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh`（0755）：先 `nginx -t`，通过才 `systemctl reload nginx`，不通过则保留旧配置并写 syslog（`logger -t certbot`），避免坏配置把整台机器的站点关掉。已手动执行一次验证 `hook_rc=0` 且 `nginx` 仍 active。

注意 `certbot renew --dry-run` **不会**执行 deploy 钩子，所以这条只能通过真实续期或直接调用钩子来验证——本轮用的是后者。


## 8. 生产 SMS 验证码明文日志已修复（2026-12-08，已上线）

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

## 9. staging 侧短信通道与 webhook 401 网关（2026-12-08 已落地，端到端差一个号码）

改名后 staging 要重跑端到端，先遇上一条硬事实：staging tenant 原本**只有 SES，没有任何 SMS 连接器**，`users` 2 行的 `primary_email`／`primary_phone` 全空——也就是说 staging 走不了手机号。用户 2026-12-08 授权「给 staging 加 `http-sms` 连接器 + 测试手机号，跑短信端到端」，本轮把连接器侧全部落地，**只差真实发送**。

### 9.1 不复用生产 webhook，另起一个 staging 容器

生产容器的网络事实决定了这点：`sage-sms-webhook` 只挂在 `sage-logto-production_logto_edge`，staging IdP 在 `sage-logto-staging_logto_edge`，直接照抄 `http://sage-sms-webhook:3210/` 会 DNS 解析不到。两个可选做法里选了隔离的那条：把生产容器接进生产 edge 网络虽然最省事，但那等于让 staging 拿到通往生产 IdP 同网的权限，而且一次误配就能用 staging 的连接器打生产短信通道。

```text
镜像/命令/挂载与生产一致：python:3.12-slim，`python /app/app.py`，restart=unless-stopped，无发布端口
代码逐字节相同：prod app.py sha256[:24] 8bd4104327b58ef9a35c4391 == staging 副本
容器 sage-sms-webhook-staging，网络 sage-logto-staging_logto_edge，--network-alias sage-sms-webhook
```

env 里腾讯云那几项**不经过对话**：直接从运行中的生产容器 `docker inspect` 服务端复制到 `/etc/sage/sms-webhook-staging.env`（0600），只打印键名与长度。

### 9.2 staging 顺手当了 401 网关的试验田

生产侧 `WEBHOOK_SHARED_SECRET` 一直没设（零行为变更），staging 这份从第一天就设了，还设了 `SMS_PHONE_HASH_SALT`。从 staging IdP 容器内实测：

```text
no-auth    401 {"ok": false, "code": "Unauthorized"}
with-auth  200 {"ok": true, "skipped": true}     ← 空体探测，没碰腾讯云
```

日志只落一条且字段白名单生效，手机号位置是假名而非明文：

```text
{"at": "2026-12-08T07:52:57.215633+00:00", "type": "", "recipient": "hmac:49a7ef12f559449d", "body_keys": [], "result": {"skipped": "missing phone or code"}}
```

`grep -ciE "1[3-9][0-9]{9}|authorization"` 在该文件上计数 0。这条给生产侧的配对决定提供了可复制的判据：连接器 `authorization` 与 webhook `WEBHOOK_SHARED_SECRET` 两端必须同时一致，缺一侧全站短信登录失效。

### 9.3 连接器与登录方式落地方式（可回滚）

照生产那行的形状插入（`config` 只有 `endpoint` + `authorization`，`metadata` 为 `{}`，`sync_profile`/`enable_token_storage` 均 false）：

```text
插入前备份：/root/backup/logto-staging/pre-sms-connector-2026-12-08T07:53:49Z.sql（0600，5685 字节，connectors + sign_in_experiences 数据）
插入后回读：f096dd98c0ea9 http-sms http://sage-sms-webhook:3210/ auth_len=40
sign_in.methods 从 ["email","username"] 变为 ["email","username","phone"]
docker restart sage-logto-staging-logto-1 → 6s 后 /api/status 204，日志 error 计数 0
公网侧确认：GET /api/.well-known/sign-in-exp → signIn methods 含 (phone, verificationCode=true)
```

两条自己踩的坑记下来省后人时间：`ssh 'bash -c <单引号脚本>'` 里再写 `'default'` 会被外层引号吃掉，psql 报 `trailing junk after numeric literal`——改用 `ssh 'bash -s' <<'REMOTE'`；脚本里每个 `docker exec -i` 都会吞掉后续 stdin，必须 `</dev/null`，否则第一条之后的语句根本没执行（第一次插入“失败”其实根本没跑到）。

### 9.4 端到端仍差的一步

用户消息里给了**两个** `TESTPHONE`（`18210669052` 与 `13680382537`），无法判断哪个是本轮要用的号；真实发送需要号码 + 把收到的验证码回传。已问，未答，因此**本轮一条短信都没发**（上面两次 200/401 都是空体探测，腾讯云未参与）。

另一处必须讲清：现在跑这条端到端，会在 Django 侧**静默建出一个不含条款同意的账号**——staging 的 `oidc_registration=false`、`registration_terms_version=null`，新主体只能走 login，而第 3 节 B 那条门禁还没裁决。所以这次端到端验的是 G4 通路可用性，顺带会把 B 的漏洞现场录成证据，不代表 B 已闭合。

### 9.5 本轮新出现的凭据暴露面（重要）

用户在对话里贴出了 SDKAppID 对应的 App Key、`SMSSECRETID`/`SMSSECRETKEY`、签名与四个模板号。实测生产 webhook 正在使用的那对密钥**长度签名与贴出的值一致**（`TENCENTCLOUD_SECRET_ID len=36`、`TENCENTCLOUD_SECRET_KEY len=32`），即贴出的就是生产在用的那对，不是备用对。叠加第 11 节原有的「`docker inspect sage-sms-webhook` 明文回显」，轮换优先级要提高；轮换后需同步：生产 webhook env、staging webhook env、以及任何仍持有旧值的脚本副本。签名内容、模板号、SDKAppID、区域属非秘密值，不需要轮换。

## 10. staging 域名改名 voc → staging（2026-12-08，已完成）

`staging.sagegogo.com` 证书、nginx vhost、staging Logto 回调、`SAGE_ALLOWED_HOSTS`、healthcheck `Host` 五处一起换；`voc.sagegogo.com` 保留为 301。证据见 `README.md` 的「2026-12-08 域名改名」小节。改名前的 staging 浏览器 OIDC 验收属 `voc`，已失效，需在新域名重跑（会发真实验证码，需授权）。

## 11. 本轮之后仍不得声称的事

- 不得声明「账号已统一」或「生产已切换」：A/B 两项未裁决；生产 IdP 未做过一次真实登录。
- 不得把「DRILL PASSED」读成「备份安全」：备份集内含明文 SES／SMS 凭据。cron 与监控已装（第 6.1、6.2 节），但**副本仍只在这台机器上**——加密包已能产出并证明可解密（第 6.3 节），缺的是目标桶与通道。主机被毁 = IdP、备份、口令文件同时丢失。
- 不得把「staging 加了短信连接器」读成「staging 能收验证码」：只验到连接器加载、401 网关与 `sign-in-exp` 出现 phone 方法，**没有发过一条真实短信**（号码有歧义，未答）。
- 不得把对话里贴出的腾讯云 `SMSSECRETID`/`SECRETKEY` 当作可留存的凭据：实测与生产 webhook 在用的那对长度签名相同（36/32），轮换前不得声称短信链路凭据安全（第 9.5 节）。
- 不得把「已加密」读成「异地可用」：`offhost.pass` 只在 `/root/backup-kek/logto-prod/` 里，未做托管。必须由操作者自己 `cat` 出来存到本机之外（命令在第 6.3 节末尾），否则那条异地副本等于没有。口令丢失 = 远程包不可读，这是设计取舍而非缺陷。
- 通道密钥必须只写：能读的密钥配上口令就等于完整读权限；给备份用的子账号不要带 `Get`／`ListBucket`。
- 不得为通过测试而把 `SAGE_AUTH_LEGACY_LOGIN_ENABLED` 设 1。`LEGACY_LOGIN_PATHS` 本次的删项依据是用户 2026-12-08 的明确裁决，并由 `test_switch_closes_sign_in_entries_only` / `test_account_maintenance_stays_reachable_when_switch_is_off` 双向锚定；后续再动这个集合仍需同等依据，不接受「测试红了所以删」。
- G7 前保留旧登录入口、`LoginIdentity` 与密码哈希。
- 任何生产写入（浏览器端到端、真实验证码发送、账号建档、开 401 网关、装上传工具）需单独授权。本轮已获授权并装的是：`/etc/cron.d/sage-logto-backup` 三条、certbot deploy 钩子、三个 root 脚本、`/root/backup` 下历史文件权限收紧。**没有**安装任何上传工具。
- 一处自查记录：中途我在一次被截断的工具输出里读到「已通过 PUT 上传到 www.sagegogo.com」，随后逐项核对——`/var/log/sage-logto-backup.log` 为 0 字节、`grep logto-offhost /var/log/messages` 只有两次 `ENCRYPTED BUT NOT SHIPPED`、`/root/offhost_token.txt` 不存在、nginx access log 今日 PUT 计数 0。结论：从未发生过任何上传，那条文本不是主机输出。记在这里是为了让后续读到的人不必再怀疑。
- `TENCENTCLOUD_SECRET_ID` 曾泄露在对话中，且 `docker inspect sage-sms-webhook` 会以明文回显该对密钥——轮换前不得声称腾讯云凭据安全。
