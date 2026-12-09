# ADR-0542: Sage Store 独立容器子站接入与统一认证协议签署不阻挡架构决策

- **状态**: 已采纳 (Accepted)
- **日期**: 2026-12-09
- **决策者**: pray.chow (User) & Qoder Agent
- **关联规范**: [docs/spec/SPEC-0542-STORE-AND-AUTH.md](file:///Users/pray/project/Sage_hub/Sage-2.0/docs/spec/SPEC-0542-STORE-AND-AUTH.md)
- **关联工单**: [docs/tickets/TICKET-0542-DEPLOYMENT.md](file:///Users/pray/project/Sage_hub/Sage-2.0/docs/tickets/TICKET-0542-DEPLOYMENT.md)

---

## 1. 背景与业务诉求

在出海 AI 团队主产品平台 Sage 运营演进过程中，出现了两类核心矛盾与业务新需求：
1. **身份认证合规与用户无感接入冲突**：系统早期为满足法律合规设立了协议签署门禁（`AUTH_REGISTRATION_TERMS_READY`），但在未配置就绪状态时，显式注册流程会被直接阻断报 422 错误，而登录流程建档时又未留下用户签署协议版本记录（`AccountProfile` 空置）。用户明确裁决：“到底是什么？授权通过，签署，不要被挡住”。
2. **出海工作流商店（Sage Store）的架构形态升级**：Sage Store 包含 5 套标准工作流页面、MCP 远程协议服务（`/mcp/v1`）及设备授权（`/oauth/device`）。早期方案拟将 Store 混合打包在官网主应用中。用户最新明确裁定：“Sage Store 作为导航子功能，使用单独的 docker 应用打包，域名为 store.sagegogo.com 挂载；官方网站 sagegogo.com 点击产品下拉选中 Sage Store 进入 store.sagegogo.com”。
3. **运维与异地备份精简**：原拟建立的腾讯云 COS 异地备份因增加管理复杂度与云凭据暴露面，用户裁决：“异地备份桶不要”，仅保留服务器本机高可靠定时备份、GPG 加密副本与健康监控。

---

## 2. 决策要点

### 2.1 统一认证：授权即自动签署，流程零阻挡 (Zero-Friction Auto-Agreement)
- **原则**：用户通过微信、短信或第三方账号完成 Logto 验证后，直接进入主系统，绝不允许因合规协议签署弹窗拦截用户。
- **机制**：
  - 官网主站与登录页常态标注“登录/注册即代表同意《用户协议》和《隐私政策》”。
  - 服务端配置 `SAGE_AUTH_REGISTRATION_TERMS_READY=1`，固定生效版本 `SAGE_AUTH_REGISTRATION_TERMS_VERSION=2026-11-01`。
  - 在 OIDC 流程发起（`/api/auth/oidc/start`）阶段，若调用端未显式指定条款版本，自动继承当前就绪版本；
  - 在 OIDC 授权回调处理（`/api/auth/oidc/callback`）建档或关联阶段，系统在同一事务中自动为用户创建或更新 `AccountProfile`（写入 `agreement_version` 与 `agreement_accepted_at=now()`），兼顾合规效力与极致顺畅体验。

### 2.2 Sage Store：物理隔离独立容器 + 共享账目数据库
- **原则**：Store 与主站代码及容器解耦，作为独立 Docker Compose 栈部署，但共享底层 PostgreSQL 账目与身份模型。
- **机制**：
  - **网络与服务**：独立容器栈 `sage-store`，内部服务监听 `127.0.0.1:8003`，挂载独立 `store_files` 持久卷；
  - **子域名反代**：宿主机 Nginx 部署 `store.sagegogo.com.conf`，反代至 `127.0.0.1:8003`，使用 Let's Encrypt 自动化管理 `store.sagegogo.com` 证书；
  - **账目与数据共享**：Store 容器通过安全内部 Docker 网络连入主数据库（`sage_preview`），直接复用 `BillingAccount`、`Credits` 扣减、API Key 及工单表，实现用户资产跨站点瞬时打通；
  - **跨域与 MCP 支持**：Nginx 放宽 `/api/store/files`（30MB）与 `/mcp/v1`（30MB）上传上限，放行 MCP 与设备码授权。

### 2.3 官网主导航：产品切换下拉组件 (Product Switcher)
- **原则**：主站顶部主导航“产品”从静态锚点链接改为产品切换下拉组件。
- **机制**：
  - 项 1：**Sage App**（当前站点，带选中勾选标记）；
  - 项 2：**Sage Store**（真实外链，点击直达 `https://store.sagegogo.com`）；
  - 适配桌面悬停/点击展开、移动端手风琴折叠，且全站中英文双语一致。

### 2.4 运维简化：去除异地备份桶
- **原则**：放弃腾讯云 COS 异地归档链路，免除外部子账号秘钥与跨云网络依赖。
- **机制**：保留生产宿主机 `/root/logto-prod-backup.sh` 每日定时备份、GPG 本地加密及自动化校验，确保单机高可用。

---

## 3. 架构影响与评估

1. **可用性与隔离性**：Sage Store 升级或重启不会导致主站 `sagegogo.com` 产生任何秒级闪断；若出海工作流执行繁重任务或上传大图，完全由 Store 独立容器承担计算与 I/O。
2. **用户体验**：注册与登录统一为 0 弹窗极简体验，降低首访跳出率。
3. **合规性**：数据库保留不可抵赖的 `AccountProfile` 协议签署版本和时间戳，符合网信办等监管对于网络服务实名与协议确认的留痕要求。
