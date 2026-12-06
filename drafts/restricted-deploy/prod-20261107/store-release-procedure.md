# Sage Store 目录版 + M4（外部智能体接入）服务器更新操作单

沿用 `phase-a-procedure.md` 的目录结构、维护窗口和禁止动作（不 prune、不 down -v、只操作 `-p sage-preview`）。下文只写与那份操作单不同的地方。`<SHA>` 为合并后的锚点提交，打包前由 LL 侧研发填入。

## 0. 前置（本地完成，未完成不得上传）

- `tests/docker-audit.py` 全过；`manage.py test backend backend.store_tests backend.store_key_tests` 全过；`makemigrations --check` 无漂移。
- Store 相关浏览器测试全过（`tests/store-ui.cjs`、`tests/store-keys-ui.cjs` 及原有账户区测试）。
- `package-deployment.sh <SHA> <输出目录>` 打包；记录外层包 SHA256。
- 服务器 `pg_dump` 备份并在独立卷恢复核验。

## 1. 迁移计划审阅（不落库）

按 `phase-a-procedure.md` 第 3 步执行 `migrate --plan`。本次预期只出现下面两项；多出任何一项（例如 0014–0016 尚未在服务器执行）就暂停，报 LL。

| 迁移 | 内容 | 说明 |
|---|---|---|
| `backend.0017_store_workflows` | 新建 4 张表（工作流、需求登记、上架通知、状态变更记录）+ 1 个唯一约束 + **RunPython** | RunPython 只写入 5 行工作流种子，全部为“筹备中”；`ignore_conflicts=True`，重复执行不报错；回滚为空操作（保留数据，不删行） |
| `backend.0018_store_keys` | 新建 4 张表（API Key、账户总预算、设备码授权、Key 调用记录） | 纯建表，没有数据操作 |

- `phase-a-procedure.md` 规定出现 RunPython 要暂停上报。0017 的 RunPython 是预期内的，**须 LL 书面同意后**再进入第 2 步。
- 两项都不改已有表，不影响现有账户、计费数据。

## 2. 维护窗口

同 `phase-a-procedure.md` 第 4 步（日志归档 → 停 app/web → migrate → 起 app/web → 切 current）。

- 环境变量不新增。设备授权页链接与 MCP 地址取已有的 `SITE_URL`，没配时为 `https://sagegogo.com`。
- `STORE_LAUNCH_SES_TEMPLATE_ID` 等上架通知模板未配置时，邮件通道自动关闭，不影响上线；模板审批由周健团队完成后另行配置。
- 宿主 nginx（`nginx-sagegogo.conf`）不用改：默认透传 `Authorization` 头；MCP 请求体远小于 `client_max_body_size 3m`。
- web 容器 nginx（`docker-nginx.conf`，随镜像发布）新增：放行 `/oauth/device`、`/oauth/token`；`/mcp/v1` 透传 `Authorization`；`/install/market.md` 以 `text/markdown; charset=utf-8` 提供。

## 3. 回环验证（在 `phase-a-procedure.md` 第 5 步基础上追加）

| 检查 | 预期 |
|---|---|
| `GET /install/market.md` | 200，`Content-Type: text/markdown; charset=utf-8` |
| `GET /pages/store.html`、`/pages/store-developers.html`、`/pages/store-device.html` 及英文页 | 200 |
| `POST /oauth/device`（JSON：`{"client_name":"验收"}`） | 200，返回 8 位 `user_code`、`verification_uri` 指向 `https://sagegogo.com/pages/store-device.html`、`expires_in` 900、`interval` 5 |
| `POST /oauth/token`（上一步的 `device_code`，未确认） | 400，`authorization_pending` |
| `POST /mcp/v1` 不带 Key、或带无效 Key | 401，`KEY_INVALID`，附 Key 管理页与安装说明地址 |
| 登录后打开 个人设置 › API Key | 页面正常，未建 Key 时显示空状态 |
| `django_migrations` | 比更新前多 2 行（0017、0018）；`backend_storeworkflow` 5 行，全部 `preparing` |
| 旧应用保护 | 同 `phase-a-procedure.md` 第 5 步 |

外网验收（真实设备码授权 → AI 工具取得 Key → 调 `sage_search`/`sage_balance`）由 LL 按 PRD 15.4 做，服务器侧检查通过不等于验收通过。

## 4. 回滚

- 换回上一版 `SAGE_IMAGE_TAG` 重建 app/web 容器即可；新增 8 张表留在库里，旧版本不读，不影响运行。
- 不要回滚迁移删表；已发出的 Key 在旧版本下自然不可用。
- 数据库有新写入后，不得用更新前的备份直接覆盖。
