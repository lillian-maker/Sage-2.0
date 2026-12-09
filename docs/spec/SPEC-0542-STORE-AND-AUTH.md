# SPEC-0542: Sage Store 独立子站接入 + 生产认证与合规升级

- **状态**: 已批准执行 (Approved for execution)
- **日期**: 2026-12-09
- **决策依据**: [ADR-0542](file:///Users/pray/project/Sage_hub/Sage-2.0/docs/adr/ADR-0542-STORE-AND-AUTH.md)
- **执行工单**: [TICKET-0542](file:///Users/pray/project/Sage_hub/Sage-2.0/docs/tickets/TICKET-0542-DEPLOYMENT.md)

---

## 1. 目标

1. Sage Store 以独立 Docker 应用上线 `store.sagegogo.com`，与官网主站物理隔离、共享账目数据库。
2. 官网主导航「产品」改为下拉切换组件，直达 `store.sagegogo.com`。
3. 统一认证"授权通过即签署、不被挡住"：注册/登录自动签署就绪版条款并留痕 `AccountProfile`。
4. 生产环境完成 RBAC、桌面 Bearer 接口、密钥轮换与分支合并收尾。

## 2. 范围

### 2.1 In Scope
- `store.sagegogo.com` TLS 证书签发、nginx vhost、独立容器栈（`127.0.0.1:8003`）。
- Store 迁移 0017–0019（纯新增表）在生产库执行。
- 官网产品下拉组件（桌面悬停/点击、移动端手风琴、中英双语）。
- 条款自动签署链路（`oidc_rp.py` + `auth-oidc.js`）生产配置。
- 生产 Logto RBAC（resource `https://api.sagegogo.com`，scope `desktop.commerce.read`）。
- 腾讯云 SMS 密钥轮换后的 webhook/环境变量更新。
- `feat/logto-connectors-g3` → `main` 合并。

### 2.2 Out of Scope
- 异地备份桶（COS）——用户明确不要，仅保留本机定时备份 + GPG 加密。
- Store 业务工作流内容本身的扩充（沿用既有 5 套工作流）。
- `auth/google/*` 是否重新纳入门禁集合（另行决策）。

## 3. 功能需求

### FR-1 Store 独立部署
- 独立 compose 栈 `sage-store`，监听 `127.0.0.1:8003`，挂载 `store_files` 卷。
- nginx `store.sagegogo.com.conf`：80→443 跳转（acme webroot `/var/www/letsencrypt`），443 反代，`client_max_body_size 30m`。
- 证书：Let's Encrypt webroot 签发 `store.sagegogo.com`。
- 迁移 0017–0019 幂等执行。

### FR-2 官网产品切换
- 「产品」下拉含两项：Sage App（当前站，选中标记）、Sage Store（外链 `https://store.sagegogo.com`）。
- 桌面与移动端交互完整（悬停/点击/键盘/手风琴）。

### FR-3 条款自动签署
- `SAGE_AUTH_REGISTRATION_TERMS_READY=1`、`VERSION=2026-11-01`、`URL` 指向条款页。
- OIDC start 未显式传 `agreement_acceptance` 时自动继承就绪版本；显式伪造版本仍拒绝（422）。
- 回调建档同步创建/更新 `AccountProfile`（版本 + 接受时间戳）。
- 前端 `auth-oidc.js` 在登录与注册模式均随请求提交 `agreement_acceptance`。

### FR-4 生产 RBAC 与桌面 Bearer
- `logto-desktop-rbac.sh --check` 只读校验 → 写模式幂等执行（显式 nanoid 主键）。
- 生产 `SAGE_DESKTOP_OIDC_*` 配置；`/api/desktop/*` 200 验收。

## 4. 非功能需求

- NFR-1 安全：明文密钥永不入聊天/日志；`sensitive_variables` 保留；错误响应不回传标识符。
- NFR-2 可用性：Store 栈重启不影响主站；主站升级不影响 Store。
- NFR-3 合规：`AccountProfile` 留痕不可抵赖（版本 + 时间）。
- NFR-4 缓存：内容哈希版本化资产，网关可长缓存。

## 5. 验收标准

| # | 验收项 | 方法 |
|---|--------|------|
| A1 | `https://store.sagegogo.com` 外网 HTTPS 可达，证书有效 | `curl --noproxy '*' -sI https://store.sagegogo.com` |
| A2 | Store 迁移 0017–0019 已应用且幂等 | `manage.py migrate` 二次执行无变更 |
| A3 | 官网「产品」下拉两项可达，Store 外链正确 | 浏览器/快照验证 |
| A4 | 注册/登录零弹窗通过，`AccountProfile` 有版本与时间戳 | staging/生产实测 + DB 查询 |
| A5 | 显式伪造 `agreement_acceptance` 仍 422 | `oidc_rp_tests.py` |
| A6 | 生产 `/api/desktop/*` 200 信封正确 | Bearer 实测 |
| A7 | RBAC 幂等（重跑 INSERT 0 0） | `logto-desktop-rbac.sh` 重跑 |
| A8 | 轮换后 SMS 通道实测送达 | staging 发送确认 |

## 6. 风险与缓解

| 风险 | 缓解 |
|------|------|
| 迁移影响生产表 | 0017–0019 为纯新增表，先行备份 + 事务执行 |
| 条款自动签署法律效力争议 | 留痕完整版本与时间；页面明示"登录/注册即代表同意" |
| Store 独立栈凭据管理 | 复用既有 docker secrets（django_key/db_password/auth_credentials） |
| 密钥轮换期间通道中断 | 先加新密钥验证，再删旧密钥 |

## 7. 参考

- [desktop-bearer-contract.md](file:///Users/pray/project/Sage_hub/Sage-2.0/drafts/restricted-deploy/desktop-bearer-contract.md)
- [compose.store-standalone.yaml](file:///Users/pray/project/Sage_hub/Sage-2.0/drafts/restricted-deploy/compose.store-standalone.yaml)
- [store.sagegogo.com.conf](file:///Users/pray/project/Sage_hub/Sage-2.0/drafts/restricted-deploy/store.sagegogo.com.conf)
- [logto-desktop-rbac.sh](file:///Users/pray/project/Sage_hub/Sage-2.0/drafts/restricted-deploy/logto-desktop-rbac.sh)
