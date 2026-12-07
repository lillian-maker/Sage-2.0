# Sage Store 目录版 + M4（外部智能体接入）+ 交易版 服务器更新操作单

沿用 `phase-a-procedure.md` 的目录结构、维护窗口和禁止动作（不 prune、不 down -v、只操作 `-p sage-preview`）。下文只写与那份操作单不同的地方。`<SHA>` 为合并后的锚点提交，打包前由 LL 侧研发填入。三部分一起上线，服务器此前没有部署过任何一部分。

## 0. 前置（本地完成，未完成不得上传）

- `tests/docker-audit.py` 全过；`makemigrations --check` 无漂移。
- 后端全部测试模块（`backend` 下全部 `*_tests.py`，含 `backend.store_tests`、`backend.store_key_tests`、`backend.store_run_tests`）：失败项只能是与基线相同的已知项（`invitation_tests` 4 项、`sms_tests` 3 项，旧登录入口关闭导致），多出任何一项不得上传。
- Store 相关浏览器测试全过（`tests/store-ui.cjs`、`tests/store-keys-ui.cjs`、`tests/rules-ui-audit.cjs`、`tests/bilingual-content-ui.cjs` 及原有账户区测试；交易版真服务器场景 14 个）。
- `package-deployment.sh <SHA> <输出目录>` 打包；记录外层包 SHA256。
- 服务器 `pg_dump` 备份并在独立卷恢复核验。

## 1. 迁移计划审阅（不落库）

按 `phase-a-procedure.md` 第 3 步执行 `migrate --plan`。本次预期只出现下面三项；多出任何一项（例如 0014–0016 尚未在服务器执行）就暂停，报 LL。

| 迁移 | 内容 | 说明 |
|---|---|---|
| `backend.0017_store_workflows` | 新建 4 张表（工作流、需求登记、上架通知、状态变更记录）+ 1 个唯一约束 + **RunPython** | RunPython 只写入 5 行工作流种子，全部为“筹备中”；`ignore_conflicts=True`，重复执行不报错；回滚为空操作（保留数据，不删行） |
| `backend.0018_store_keys` | 新建 4 张表（API Key、账户总预算、设备码授权、Key 调用记录） | 纯建表，没有数据操作 |
| `backend.0019_store_runs` | 新建 9 张表（报价、运行、运行单元、文件、申诉、补充材料、首次试用、内测名单、内测变更记录）及约束 | 纯建表，没有数据操作；不改已有表 |

- `phase-a-procedure.md` 规定出现 RunPython 要暂停上报。0017 的 RunPython 是预期内的，**须 LL 书面同意后**再进入第 2 步。
- 三项都不改已有表。站内通知新增类型 `store_appeal_decided`、Store 补偿 credits 批次都写进已有表，数据库层没有约束变化（`makemigrations --check` 无漂移）。

## 2. 维护窗口

同 `phase-a-procedure.md` 第 4 步（日志归档 → 停 app/web → migrate → 起 app/web → 切 current）。与以往不同的地方：

- **新卷**：app 挂载 `store_files:/app/store-files`（上传图片、申诉附图、报告图片，30 天后由 `store_cleanup` 删除）。`compose up` 时自动创建，镜像里该目录属 10001、权限 700。回滚和以后的更新都不要删这个卷；`pg_dump` 备份不含它，文件只保留 30 天，丢失时运行记录与账目仍在，只是图片打不开。
- **web 容器**：`/tmp` 由 32 MB 改为 128 MB、内存上限由 128 MB 改为 256 MB（nginx 先把上传请求体收进 `/tmp`，再交给应用，避免慢速上传占住应用 worker）。
- **web 容器 nginx**（`docker-nginx.conf`，随镜像发布）：`/api/store/files` 请求体上限 21 MB（一张图最多 20 MB）、`/mcp/v1` 29 MB（`sage_upload` 最多 28 MB），其他路径仍是 3 MB；放行 `/oauth/device`、`/oauth/token`；`/mcp/v1` 透传 `Authorization`；`/install/market.md` 以 `text/markdown; charset=utf-8` 提供。
- **宿主 nginx**（`prod-20261107/nginx-sagegogo.conf`）**要改**：新增 `location = /api/store/files`（21 MB）与 `location = /mcp/v1`（29 MB），反代设置与 `location /` 相同。同一文件新增 `store.sagegogo.com` 的 80 / 443 两个 server 块：只放行 `/mcp/v1`（29 MB）、`/oauth/device`、`/oauth/token`、`/install/market.md`，反代到 `127.0.0.1:9444` 时把 `Host` 改写为 `sagegogo.com`（容器网关和应用只认主域名，镜像与 `SAGE_ALLOWED_HOSTS` 都不用改），其他路径 301 回 `https://sagegogo.com`。在维护窗口内替换 `/etc/nginx/conf.d/sagegogo.com.conf`，`nginx -t` 通过后 `systemctl reload nginx`；替换前备份原文件。
- **store.sagegogo.com 证书**（新增，替换 nginx 文件之前完成）：DNS 已指向本机。新签一张 SAN 为 `store.sagegogo.com` 的证书，放到 `/etc/sage/tls/store.sagegogo.com.fullchain.pem` 与 `/etc/sage/tls/store.sagegogo.com.key`（权限同现有证书）。证书没到位时 `nginx -t` 会失败，不要 reload。
- **环境变量**：设备授权页、Key 管理页、充值页等网页链接取已有的 `SITE_URL`，没配时为 `https://sagegogo.com`；AI 工具调用的地址（MCP、设备码授权、接入说明）取 `SAGE_STORE_PUBLIC_URL`，没配时为 `https://store.sagegogo.com`，生产不用另配。`SAGE_STORE_FILE_ROOT` 已写进 `compose.yaml`，不用另配。
- **内容审核工作台**（生产地址 `https://ca.luteos.com/mcp`；拿到服务 Key 后才接）：
  1. 服务 Key（`key_id.secret`，必须是 `auth_mode=hmac` 的 Key；只认 `Authorization` 的静态 Key 会让每个客户账户都被拒）写进 `SAGE_DOCKER_SECRETS_DIR/auth_credentials.json` 的 `SAGE_STORE_REVIEW_KEY`（文件属 10001:10001、权限 0400，同 `compose.auth.yaml` 说明）；
  2. `deployment.env` 取消注释 `SAGE_STORE_REVIEW_MCP_URL=https://ca.luteos.com/mcp`、`SAGE_STORE_EGRESS_HOSTS=ca.luteos.com`（公网 HTTPS 443；出网代理不放行内网地址）；
  3. `deployment.env` 的 `SAGE_COMPOSE_OVERLAYS` 加 `store`（`sage-compose.sh` 会把 `compose.store.yaml` 放在最后；cron 包装同样经它执行）。
  - 没接之前：网页和 AI 工具发起的运行在提交时失败，预留的 credits 全部退回，页面显示“运行失败 · 未扣 credits”；目录、报价、API Key、设备授权都正常。工作流仍是“筹备中”，只有内测名单（`store_beta`）里的账户能报价。
- **申诉结论短信 / 邮件**：模板 ID 由 `compose.store.yaml` 传入，审批标记保持 `"0"`；审批前只发站内通知。短信与邮件的实际发送依赖 `process_notifications`，它在 `/etc/cron.d/sage-prod` 里仍是注释（阶段 E 接通通知渠道后启用）。
- **定时任务**：在 `/etc/cron.d/sage-prod` 追加两行（经 `sage-prod-cron.sh`，自带 flock 防重入）：

```
* * * * * root /opt/sage-docker-preview/releases/current/drafts/restricted-deploy/prod-20261107/sage-prod-cron.sh store_runs_sync
37 3 * * * root /opt/sage-docker-preview/releases/current/drafts/restricted-deploy/prod-20261107/sage-prod-cron.sh store_cleanup
```

  - 两个脚本须有执行位（`acceptance-report-phase-0AB.md` 第 4 条：切换 release 后执行位会丢，切换后先 `chmod 0755`，再看 `/var/log/sage-cron.log` 出现 `DONE store_runs_sync rc=0`）。
  - `store_runs_sync` 每分钟一次，推进提交、排队重试、进度、取结果与结算；页面刷新也会推进，两者可以重叠。它每分钟在 `/var/log/sage-cron.log` 写 3 行，按现有日志归档处理。

## 3. 回环验证（在 `phase-a-procedure.md` 第 5 步基础上追加）

| 检查 | 预期 |
|---|---|
| `GET /install/market.md` | 200，`Content-Type: text/markdown; charset=utf-8`；文中 MCP 与授权地址都是 `https://store.sagegogo.com/...` |
| `GET /pages/store.html`、`/pages/store-developers.html`、`/pages/store-device.html`、`/pages/store-run.html`、`/pages/store-confirm.html` 及英文页 | 200 |
| `POST /oauth/device`（JSON：`{"client_name":"验收"}`） | 200，返回 8 位 `user_code`、`verification_uri` 指向 `https://sagegogo.com/pages/store-device.html`、`expires_in` 900、`interval` 5 |
| `POST /oauth/token`（上一步的 `device_code`，未确认） | 400，`authorization_pending` |
| `POST /mcp/v1` 不带 Key、或带无效 Key | 401，`KEY_INVALID`，附 Key 管理页（`https://sagegogo.com/pages/profile.html#api-keys`）与安装说明地址（`https://store.sagegogo.com/install/market.md`） |
| 宿主上 `curl --resolve store.sagegogo.com:443:127.0.0.1` 依次请求 `GET /install/market.md`、`POST /oauth/device`、`POST /mcp/v1`（无 Key） | 证书校验通过；结果分别与上面三行相同 |
| 同上请求 `GET https://store.sagegogo.com/pages/store.html` | 301 到 `https://sagegogo.com/pages/store.html` |
| `curl -I http://store.sagegogo.com/install/market.md` | 301 到 `https://store.sagegogo.com/install/market.md` |
| `POST /api/store/files` 未登录、请求体 4 MB | 401 或 403（不是 413：说明两层 nginx 的上限都已放宽） |
| `POST /api/store/files` 请求体 22 MB | 413 |
| 登录后打开 个人设置 › API Key、运行记录、待验收与申诉 | 页面正常，未建 Key 时显示空状态，运行记录为空 |
| app 容器内 `ls -ld /app/store-files` | 属 10001，权限 `drwx------` |
| `/var/log/sage-cron.log` | 每分钟一行 `DONE store_runs_sync rc=0`，输出 `{"advanced": 0}` |
| `django_migrations` | 比更新前多 3 行（0017、0018、0019）；`backend_storeworkflow` 5 行，全部 `preparing` |
| 旧应用保护 | 同 `phase-a-procedure.md` 第 5 步 |

外网验收（真实设备码授权 → AI 工具取得 Key → 调 `sage_search`/`sage_balance`；接通工作台后内测账户网页跑一次 5 张免费试用、一次付费运行、一次申诉与判定）由 LL 按 PRD 15.4 做，服务器侧检查通过不等于验收通过。

## 4. 回滚

- 换回上一版 `SAGE_IMAGE_TAG` 重建 app/web 容器即可；新增 17 张表留在库里，旧版本不读，不影响运行。
- 回滚时先注释掉 `/etc/cron.d/sage-prod` 里两条 Store 定时任务（旧版本没有这两个命令，会每分钟报错）；宿主 nginx 可保留新文件（只放宽两个路径的上限、新增 store 子域名入口，旧版本照常可用），也可换回备份。
- 不要回滚迁移删表，不要删 `store_files` 卷；已发出的 Key 在旧版本下自然不可用。
- 回滚前若有运行处于“运行中”，预留的 credits 会留在预留状态，重新上线后 `store_runs_sync` 会继续处理；需要立即释放时报 LL。
- 数据库有新写入后，不得用更新前的备份直接覆盖。
