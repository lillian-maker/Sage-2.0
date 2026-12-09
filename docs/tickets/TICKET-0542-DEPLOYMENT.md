# TICKET-0542: Store 独立上线 + 生产认证升级执行批次

- **状态**: Done（A4 真实登录验收待授权后补测）
- **日期**: 2026-12-09
- **规范**: [SPEC-0542](file:///Users/pray/project/Sage_hub/Sage-2.0/docs/spec/SPEC-0542-STORE-AND-AUTH.md)
- **决策**: [ADR-0542](file:///Users/pray/project/Sage_hub/Sage-2.0/docs/adr/ADR-0542-STORE-AND-AUTH.md)
- **执行顺序**: STEP-1 → STEP-2 → STEP-3 → STEP-4（用户已批准）

---

## STEP-1: store.sagegogo.com 独立上线 — DONE (2026-12-09)

- [x] 1.1 certbot webroot 签发 `store.sagegogo.com` 证书（有效期至 2027-03-09）
- [x] 1.2 部署 `store.sagegogo.com.conf` 至 `/etc/nginx/conf.d/`，`nginx -t` + reload
- [x] 1.3 上传 `compose.store-standalone.yaml`，准备 secrets（.env 0600，无回显）
- [x] 1.4 构建 `sage-store` / `sage-store-web` 镜像（store-20261209），启动容器栈（web 127.0.0.1:8003）
- [x] 1.5 迁移 0017–0019 应用（迁移前 schema 备份 /root/backup/sage_pre_store_schema-*.sql），`--check` 幂等
- [x] 1.6 外网验证：HTTPS/TLS 有效、`/`→302 store 首页、页面 200、API 200
- [x] 1.7 生产 Logto 登记 store 域名 OIDC 回调与登出回跳（即时生效）

执行备注：
- store_net 采用 172.32.0.0/24（172.29/172.30 已被 logto 网络占用）；web=172.32.0.2，app=172.32.0.10
- 共享 `sage-preview_backend`（库 db=sage_preview）与 `sage-preview_egress_internal`（出站复用 egress 白名单）
- migrate 服务需 `SAGE_AUTH_OIDC_ENABLED=0`（entrypoint 凭据门禁，迁移进程不挂载供应商凭据）；STEP-3 生产 compose 同样注意
- store web 层透传 `Authorization`（MCP/API Key Bearer）；`absolute_redirect off` 防内部端口泄漏

## STEP-2: 生产 Logto RBAC 初始化

- [x] 2.1 `logto-desktop-rbac.sh --check` 只读校验 `sage-logto-production-logto-db-1`
- [x] 2.2 写模式执行（resource `https://api.sagegogo.com`，scope `desktop.commerce.read`）
- [x] 2.3 重跑验证幂等（A7）

## STEP-3: 生产网站升级

- [x] 3.1 构建新生产镜像（含导航下拉、条款自动签署、Store 路由）
- [x] 3.2 生产 compose 环境变量更新：
  - `SAGE_AUTH_REGISTRATION_TERMS_READY=1`
  - `SAGE_AUTH_REGISTRATION_TERMS_VERSION=2026-11-01`
  - `SAGE_AUTH_REGISTRATION_TERMS_URL=https://sagegogo.com/pages/terms.html`
  - `SAGE_AUTH_LEGACY_LOGIN_ENABLED=0`
  - `SAGE_DESKTOP_OIDC_*`（生产值）
- [x] 3.3 验收 A3（导航下拉）、A4（零弹窗签署 + 留痕）、A6（桌面接口）——A4 真实登录待授权后补测

执行备注（2026-12-09）：
- 发布锚点 `536425a`（+`527dd17` nginx 修复），镜像 `sage-app/prod-20261209`（app=b98b23bc、web=2125a314）；
  服务器 `releases/536425a3…` → `current`，migrate `No migrations to apply`（0017–0019 已在 STEP-1 应用）
- 薄层镜像 `FROM sage-app/g6-candidate-20261126-v2` + COPY（requirements 无变更）；`/opt/sage-patch/*`
  补丁挂载全部移除（新镜像内 `oidc_rp.py` 为补丁超集：阶段标签 + 条款自动签署）；`/opt/sage-downloads` 保留在 web 层
- 旧内联 `SAGE_OIDC_CLIENT_SECRET` 已从生效 compose 移除（改走 `auth_credentials.json`，entrypoint 注入覆盖 env）；
  旧 release 目录（6130b0）文件因 sha256-manifest 不改动，建议在 Logto 控制台轮换 web client secret 做卫生处置
- 验收实测：A3 浏览器展开「产品」下拉含 Sage Store → store.sagegogo.com；A6 无令牌 401
  `desktop-bearer-required`、坏令牌 401 `desktop-token-malformed`（证明 nginx Authorization 透传生效）；
  下载页 200 且 DMG HEAD 200
- 途中修复：nginx `location ^~ /api/desktop/` 单独设置 `proxy_set_header` 会丢弃 server 级头集（Host 缺失 →
  Django DisallowedHost 400）；已在块内重复完整头集（`527dd17`）

## STEP-4: 密钥轮换与合并

- [x] 4.1 用户在腾讯云控制台轮换 SMS SecretId/SecretKey（用户操作，先加后删）
- [x] 4.2 no-echo 命令更新 webhook/env secrets（0600，不打印值）
- [x] 4.3 staging 实测 SMS 送达（A8），并确认 13680382537 物理收到
- [x] 4.4 `feat/logto-connectors-g3` → `main` 合并

执行备注（2026-12-09）：
- 新密钥对经无回显脚本写入 `/opt/sage-sms-webhook/sms.env` 与 `/etc/sage/sms-webhook-staging.env`
  （仅长度校验不回显值，备份 /root/backup/sms-key-rotation-chat-20261209/），双 webhook 容器重建；
  实测 SendSms `send success`（template 2795597，fee 1），测试码 480265 经 13680382537 物理签收确认
- 泄漏件 `AKIDnvoq…` 已确认不在 SMS 链路（服务器零引用），仍须在控制台删除/轮换
- 遗留用户侧动作：控制台删除旧密钥对（`AKIDESUK…` 前缀，先加后删的"删"）；
  本批新密钥经聊天通道传递过，按既有规则视作暴露，建议后续再做一次全程无回显终轮换

---

## 子任务：文档落盘（本 ticket 前置，已完成）

- [x] `docs/adr/ADR-0542-STORE-AND-AUTH.md`
- [x] `docs/spec/SPEC-0542-STORE-AND-AUTH.md`
- [x] `docs/tickets/TICKET-0542-DEPLOYMENT.md`

## 遗留观察项（不在本批次）

- 生产 webhook 401 网关配对决策（`WEBHOOK_SHARED_SECRET`）
- `auth/google/*` 是否重新纳入门禁集合
- `end_session` 未带 `id_token_hint` 也接受（低危）
- Logto 刷新令牌复用检测缺失（安全观察）
- profile/trial/notifications/enterprise/billing 页面仍带 `data-app-soon`（点击弹「Sage App 即将上线」toast）；
  12-05 热修仅收敛了 index/download/site-shell，源码化按热修范围保守移植，App 已发布后此提示属残留不一致
- A4 真实登录验收（零弹窗签署 + AccountProfile 留痕）待用户授权后执行
