# Sage 2.0

独立中英文官网，并承接 WorldPilot 数字员工设计素材；不替代已有 Sage 仓库。

## Sage Store 对外地址换子域名 store.sagegogo.com · 2026-12-07

- AI 工具调用的地址改为子域名：复制的提示词与 MCP `instructions` 指向 `https://store.sagegogo.com/install/market.md`；接入说明里设备码授权（`/oauth/device`、`/oauth/token`）与远程 MCP（`/mcp/v1`）写子域名；`/oauth/token` 返回的 `mcp_url`、401 的 `install_url` 同步。网页、登录、设备授权页、Key 管理页、充值页仍在 `sagegogo.com`，不做整站搬迁，不跨域共享登录（取代下方 12-05 条目中的安装地址）。
- 新增环境变量 `SAGE_STORE_PUBLIC_URL`（默认 `https://store.sagegogo.com`，只接受 https 源，配错回落默认值）；`SAGE_SITE_URL` 仍只管网页链接。设备码与 MCP 端点接受来自主站和子域名的 `Origin`，其他来源照旧拒绝。
- 宿主 nginx（`drafts/restricted-deploy/prod-20261107/nginx-sagegogo.conf`）新增 `store.sagegogo.com` 的 80 / 443 server 块，只放行上述四个路径，反代时把 `Host` 改写为 `sagegogo.com`，其他路径 301 回主站；容器镜像与 `SAGE_ALLOWED_HOSTS` 不变。上线前需给子域名签证书，步骤见 `store-release-procedure.md`。
## Sage Store 网页端 M1（目录、详情、需求登记、上架通知） · 2026-12-05

- 新增 Store 目录页 `src/pages/store.html` 与五个工作流详情页（`store-content-review`、`store-storyboard`、`store-data-collect`、`store-ad-diagnosis`、`store-viral-remake`），英文页由构建生成；脚本与样式在 `src/pages/store.js`、`src/pages/store.css`。五个工作流现在都是"筹备中"，价格全部是占位价，只能登记需求，不能试用或购买。卡片和详情不显示来源；目录筛选只有场景、计价、状态。
- Store 页全部 `noindex,nofollow`，不进 `sitemap.xml`；页面随代码合并即公开可访问。导航"产品"切换器里的 Sage Store 改为真实链接，Store 页里它是当前产品（取代下方 12-03 条目中"开发完成前不可点击"的描述）。
- "复制一句提示词"复制的安装地址是 `https://sagegogo.com/install/market.md`，该文件本期未提供。
- 登录用户可点"登记需求"，"上架时通知我"默认勾选、可取消；登记后不可修改。个人设置的通知开关改名"产品动态 / Product updates"，`profile.html#notifications` 直接定位到该开关；详情页在开关关闭时提示"去个人设置打开"并链到这里。
- 服务端：`GET /api/store/workflows`（匿名可看）、`POST /api/store/signups`（登录 + CSRF）；迁移 `0017_store_workflows` 写入五个工作流。上下架只能在服务器运行 `manage.py store_workflow_status`，上架通知用 `manage.py send_store_launch_notices`（默认干跑，`--send` 才发）。绑了手机号只发短信，没绑发注册邮箱。短信、邮件模板和真实实收都未开通，详见 `docs/BILLING_DEVELOPMENT.md` 顶部。
- 测试：`tests/store-ui.cjs`（浏览器夹具，不连真实接口）与 `backend/store_tests.py`。
## 账户区接入 Sage Store 入口 · 2026-12-04

- 个人设置左栏（`src/pages/profile.html`）和账单页左栏（`src/pages/billing.js`）在"安全设置"后加 API Key、运行记录、待验收与申诉三项，分别对应 `profile.html#api-keys`、`#runs`、`#review`。Store 服务尚未接入，三页只显示说明和"此服务尚未接入，数据暂不可查询。"，不展示示例数据。
- 用量明细加"全部明细 / 按工作流 / 按 Key"页签（复用 `.usage-tab` 样式，←→ 键切换）。"全部明细"仍读 `/api/account/usage`；另两个页签在 Store 用量接口接入前显示同一空态。
- 设计与静态演示页（含示例数据）在 sage-store 仓，不进本仓 `pages/`。
## 官网导航“产品”切换器 · 2026-12-03

- 导航“产品”改为产品切换器，由 `src/pages/site-shell.js` 在所有导航外壳（首页、内容页、简易页、计费页及移动端菜单）统一生成，样式在 `src/pages/content-pages.css`。触发器固定写“产品”；Sage App 是当前产品（打勾），点击回首页；Sage Store 标“即将上线”，开发完成前不可点击。桌面悬停或点击展开，键盘 ↓ 进入、↑↓ 切换、Esc 关闭并回到触发器；移动端菜单里是折叠项。未启用脚本时仍是指向首页 `#product` 的链接。
- 产品方案页 `pages/product.html` 下线：源文件只保留跳转首页的空页（noindex），构建不再给它套外壳。`src/pages/catalog.js` 只被该页使用，暂留未删。
- 价格页方案卡金额与“/月”之间加 8px 间距（`src/pages/billing.css` `.price small`）。

## 生产部署实态 · 2026-11-07

sagegogo.com 已于 2026-11-07 公网上线：公网入口为宿主 nginx vhost（80→301 跳主域名，443→proxy_pass https://127.0.0.1:9444），`compose.public.yaml` 直绑方案经实测与宿主 nginx 80/443 冲突、未采用；容器日志轮转 max-size=10m max-file=36（≥180 天）；维护 cron 见服务器 `/etc/cron.d/sage-prod`（`process_notifications` 以注释预留，阶段 E 接通通知渠道后启用）。当前部署实态以 [`drafts/restricted-deploy/prod-20261107/acceptance-report-phase-0AB.md`](drafts/restricted-deploy/prod-20261107/acceptance-report-phase-0AB.md) 为准。

2026-11-12 勘误：release 切换后 cron 脚本丢失执行位，11-07 01:35 起全部定时任务静默失败（每日备份中断），当日已在服务器恢复执行位并补验备份成功；根因与防复发修复见该报告的勘误节。下方 2026-11-05 条目中「宿主机仍只在 127.0.0.1:9443 发布容器…需要配置满足六个月的日志留存」描述的是当时状态，已被本条取代，仅作历史保留。

## 官网上线优化 · 2026-11-05

上线前剩余工作（状态、影响、优先级、依赖与验证方式）以 [`docs/WEBSITE_LAUNCH_READINESS.md`](docs/WEBSITE_LAUNCH_READINESS.md) 为准；演示视频的不足、补充方案与依赖见 [`tools/app-demo-video/README.md`](tools/app-demo-video/README.md)。

ICP 备案已通过（粤ICP备2026173751号，深圳市众妙之门科技有限公司），本轮把官网从"产品预览"整理为可公开上线的版本；真实支付、注册登录和 App 安装包仍在推进，相关页面的服务端状态提示保持原样。用户已确认：

- 所有静态页脚由 `build.py` 注入运营主体与 ICP 备案号（链接工信部备案系统），账单类页面在 `billing.js` 页脚同步展示；英文页保留中文法定名称与备案号。
- 去掉"本地产品预览/未接通"一类对外文案。下载按钮保留，点击（`data-app-soon`）弹出"Sage App 即将上线，敬请期待"，不跳转；未启用脚本时仍进入下载页的即将上线说明。（已作废：0.2.3 安装包开放后，所有下载入口直达下载页，不再弹提示。）
- 首屏、各节标题按方案 A 重写；两个空白录屏占位替换为"看见 Sage 如何工作"App 演示视频（三段章节可点击跳转）和按 8 个专业域聚合的员工概览（构建时由 `src/data/sage-catalog.js` 生成）。导航"产品"改为链接首页 `#product`。
- 演示视频由 `tools/app-demo-video/render-demo.cjs` 从 Sage App 设计源文件（与 Figma `dnmr3E1NLP19pX3X3ZSRxo` 一致）逐帧录制：首页 `sage-home-demo.mp4`（6 章，产品体验亮点）与 AI 团队页 `sage-team-collaboration.mp4`（7 章，专家协作）分工不同、不复用画面。只在进入视口时播放，减少动态效果时不自动播放，并提供暂停按钮。详见 `tools/app-demo-video/README.md`。
- 团队页管理职位统一为首席增长官 CGO、首席治理官 CGOV，与 App 一致。
- 主按钮由浅蓝 `#AEC8E2` 改为品牌蓝 `#396397` 白字，悬停 `#2F5585`。
- 首页、AI 团队、企业服务、文档（中英）开放收录，其余页面维持 `noindex`；首页 canonical 为站点根 `/`，补 `x-default`、`robots.txt`、`sitemap.xml` 与 `assets/og/sage-share.jpg` 分享图。
- 首页不再内嵌头像和地球贴图：HTML 由 5.78MB 降到约 0.35MB，头像/贴图改为带内容哈希的 WebP 外链，头像在页面空闲时预取。团队与企业插图改为 WebP。经确认删除的未引用素材与旧数据见对应提交说明。

- 法律文件：`src/legal/` 下的中英文隐私政策与服务条款构建为 `pages/privacy(-en).html`、`pages/terms(-en).html`，所有页脚都有入口。运营主体、联系邮箱 privacy@sagegogo.com、腾讯云与 Google 登录、大模型服务商（泛称，承诺不用于训练）由用户确认。发布前建议律师审阅。注册仍由 `SAGE_AUTH_REGISTRATION_TERMS_READY` 控制；审阅后核对部署环境三件套（版本/条款 URL/隐私 URL）与 [`drafts/restricted-deploy/compose.auth.yaml`](drafts/restricted-deploy/compose.auth.yaml) 默认值一致——版本号单一来源为该文件的 `SAGE_AUTH_REGISTRATION_TERMS_VERSION`——再打开开关。
- 网关（`drafts/restricted-deploy/docker-nginx.conf`）：全站公开，去掉预览口令；咨询接口放行到后端（后端自带按 IP 与会话的限流和幂等）；销售后台 `/sales/` 仍保留网关口令作为第二道门。缓存：带 `?v=` 内容哈希的 CSS/JS/图片/视频缓存一年（immutable），未带版本的图片缓存一天，HTML、`robots.txt`、`sitemap.xml` 每次协商（ETag）。构建同时为二级页图片加内容哈希。`tests/docker-audit.py` 已同步这些断言。

上线部署仍需另行处理：宿主机仍只在 `127.0.0.1:9443` 发布容器，公网 443 入口、安全组与证书按原部署计划另行开放。隐私政策写明服务器访问日志保存不少于六个月（《网络安全法》要求），而 Docker 日志目前按大小轮转，需要配置满足六个月的日志留存。

## App UI 设计交付 · 2026-10-22

App 界面开发先读 [统一交付入口](docs/SAGE_APP_UI_HANDOFF.md)，再读 [UI Kit 接入说明](drafts/sage-app-ui-kit-20261022/README.md)与[设计规范](drafts/sage-app-ui-kit-20261022/DESIGN_SPEC.md)。专家页按用户最新选择只保留四列。提供 16 张亮色/纯黑页面稿、38 类组件及 HTML 片段、32 个图标、53 张当前头像、设计变量及本地交互契约；[整包下载](drafts/sage-app-ui-kit-20261022.zip)。这是待验收的 UI 交付，没有升级 App 或部署官网。后续维护该目录须先读上述说明。

## 品牌资源 · 2026-10-21

Logo 后续维护先读 [`assets/brand/README.md`](assets/brand/README.md)。当前使用用户回传的曲面 S＋星芒＋完整 Sage 组合：深色首屏用官网浅字版，浅色界面及滚动白底导航用产品深字版；浏览器图标同步纯图形。修改源文件后运行 release 构建，不直接维护生成页。

## 代码整合与GitHub同步 · 2026-10-20

用户已授权将已验收成果同步至`main`与`feat/billing-accounts`。本轮整合企业管理四项操作、支付规则与渠道准备、账号通知及安全、个人权益页面，并允许1人提交合同采购咨询。两分支无分叉冲突，原数字员工素材保留。完整本地PG及浏览器1099项零跳过、16套页面检查及153个发布文件一致性核对通过；具体证据、测试修正和未完成事项见[`docs/BILLING_DEVELOPMENT.md`](docs/BILLING_DEVELOPMENT.md)最新记录。

本节取代旧记录中本轮“仅同步开发分支”的范围限制。后续部署仍须从确定提交重新构建并另行验收；不以GitHub main更新推定服务器、真实渠道或公网已发布。密钥、数据库、临时证据与dist不上传，收费开关保持关闭。

## Docker 部署与验收接续 · 2026-10-15

后续服务器部署或验收任务先读 [`drafts/restricted-deploy/docker-deployment-acceptance-plan-20261015.md`](drafts/restricted-deploy/docker-deployment-acceptance-plan-20261015.md)、[容器执行说明](drafts/restricted-deploy/README.md) 和 [`docs/BILLING_DEVELOPMENT.md`](docs/BILLING_DEVELOPMENT.md) 最新记录。上线对象为 **Sage-2.0深色首屏版本**；A独立三容器/新空库已批准，原七阶段商业目标保留。本地13组真实容器验收通过，应用镜像源码冻结于`cfb411f21edc787f7dab1e75c6d3251287d001ed`，已推送并由干净Git归档复建核对。

用户另批批准后，上海CVM已安装并启动Moby29.7.0/Compose5.4.0，均未设开机自启。Task5已完成新空库的50项准确迁移、独立三容器、真实CA/TLS入口矩阵、重启/DB故障恢复、新库备份→独立卷恢复及入口口令安全轮换；轮换后新TAT只读保护复验通过，旧Sage正常，仅发布127.0.0.1:9443。用户确认ICP备案尚未完成，下一步按[备案办理清单](drafts/restricted-deploy/docker-deployment-acceptance-plan-20261015.md#备案办理清单2026-10-15官方要求核对)准备材料，公网继续关闭并另批确认。应用源码锚点、部署配置提交和运维记录分别核验，不能用后续文档HEAD替换已测镜像来源。

## 本次代码同步核验 · 2026-10-13

用户已授权核实后提交并推送现有`feat/billing-accounts`分支；不合并`main`、不部署、不开放网站。当前实现、最新验证及未完成事项以[`docs/BILLING_DEVELOPMENT.md`](docs/BILLING_DEVELOPMENT.md)顶部本次记录为准，下方“未提交”和测试数量保留为各历史批次事实。真实认证、正式协议、支付与场景执行分别验收，不能由GitHub提交推定完成。

仓库范围为代码、根目录构建产物、测试、开发记录及明确标记的配置/协议草稿；不含密钥、环境文件、数据库、媒体、日志、`tmp/`或`dist/`。原支付PRD、支付开发计划和覆盖审查保存在独立Sage资料目录，未纳入本次代码同步；本仓库不是完整产品资料库。需部署时从确定的提交重新构建和验收，不使用本机可能陈旧的`dist/`。

## 数字员工设计素材

2026-10-22 官网头像已更新为当前 53 位原创数字员工：50 位岗位头像沿用 `AGT-001`—`AGT-050` 映射；团队页补齐天时、地利、人和三位管理头像，职位同步为 CEO、CGO、CGOV。天时沿用已确认面部身份并换正式西装，知人为女性、绘影无耳机。当前官网资源以 `assets/people/` 及其 `provenance.json` 为准；历史 `digital-employees/` 的102人素材保留追溯，不作为最新官网头像来源。

后续头像维护先核对 `assets/people/provenance.json` 的 ID、姓名、职位和原图 SHA256，再导出512px WebP；不要按文件顺序猜身份。首页与二级页图片地址均带内容哈希以更新缓存。只从 `src/` 修改并运行 release 构建，中英团队页须一起核对。App 页面本轮仍为待确认视觉稿。

完整素材保存在 [`digital-employees/`](digital-employees/README.md)，包含 102 位数字员工的深浅色头像、原始生成图、七种 WebP 尺寸、提示词、岗位数据、资源清单和展示组件。通过 `digital-employees/WorldPilot_Youth_Avatars.html` 预览。原始文件名和设计来源保持不变，不改写历史身份或岗位定义；新增 50 人的业务域与岗位配置状态以素材包说明为准。

2026-10-01 从 `lillian-maker/WorldPilot` 的 `2e676da87999c88fbc70baae9eb5dbf72c2b757e` 迁入 `digital-employees/` 全目录（1,971 个文件），逐文件 Git blob 校验一致，并核对头像清单哈希与尺寸资源字节数。后续维护素材前同时阅读该目录 README。官网现有内嵌头像和业务配置不受迁移影响。

## 开发与构建

2026-10-11当前接续：邮箱分步认证、Google三个账号分支、+86手机链及私有头像故障恢复已本地实现并独立审查；最终隔离PG550项/182.372秒/0跳过，真实本地HTTP浏览器链、迁移及完整恢复通过，准确边界见 [`docs/BILLING_DEVELOPMENT.md`](docs/BILLING_DEVELOPMENT.md) 顶部当日实测记录。营销页面原地球/员工紧凑目录及中英规范保留。所有生产/真实供应商门禁仍分项验收；七阶段详细步骤与统一材料/商业决策清单在同文档，不因下方旧“尚未开发”或旧分享URL推定当前状态。现有未提交基线保留，不自动commit/push/deploy。

基于当前官网进行前后端开发前，先阅读 [`docs/WEBSITE_IMPLEMENTATION_AUDIT.md`](docs/WEBSITE_IMPLEMENTATION_AUDIT.md) 和 [`docs/BILLING_DEVELOPMENT.md`](docs/BILLING_DEVELOPMENT.md) 的“各阶段详细执行顺序”及“执行中统一材料登记”。当前目标是七阶段完整商业上线；早期 W00–W09 和排除真实支付／录屏／场景执行器的说明仅为历史阶段范围。官网 D01–D17 已确认决策与支付 TODO 中尚未批准的 D02–D16 提案不是同一组，不得据此自动启用收费或推定商业规则获批。正式部署与真实供应商操作另行授权。

涉及 AI 团队、企业服务、文档页面前，先阅读 [`docs/WEBSITE_PAGE_DESIGN.md`](docs/WEBSITE_PAGE_DESIGN.md) 的当前实现、[`docs/ENTERPRISE_AI_RESEARCH.md`](docs/ENTERPRISE_AI_RESEARCH.md) 及 [`design-qa.md`](design-qa.md) 最新条目。英文三页及40篇文档现已同步，岗位展示和服务方案仍不等于生产执行能力。分享站未公开后端API，下方旧独立预览记录不是当前验收。源码在 `src/pages/`，通过构建生成正式页面，不直接修改生成文件。

涉及支付页面、报价接口或计费规则前，先阅读 [`docs/BILLING_DEVELOPMENT.md`](docs/BILLING_DEVELOPMENT.md)。其中区分已实现的本地开发功能、测试证据和未接通的真实支付能力。

2026-10-02 已获用户确认采用 Django 5.2 LTS + PostgreSQL，沿用现有前端，在 `feat/billing-accounts` 增量开发，保留此前改动；未 commit 或 push 到 GitHub。最新产品基线为 Sage 资料目录 `docs/Sage_支付PRD_2026-10-02.md`，并有完整计划和覆盖审查。账户、账务基础及浏览器联调的实际范围见开发记录顶部；不得将静态参考金额或内部测试付款事实当作真实收款能力。

静态官网构建使用 Python 3 标准库，无需安装构建依赖。账户后端独立使用 Python 3.12 和 `backend/requirements.txt`，启动与测试见开发记录。

```sh
python3 build.py --release
python3 -m http.server 8896 --bind 127.0.0.1
```

中文入口 `index.html`，英文入口 `index-en.html`。`src/` 是可维护源码，`pages/` 和首页由构建生成，`dist/` 是发布目录。修改源码后重新构建，不直接编辑生成页面。

## 发布边界

2026-10-10个人设置与密码接续：当前规范及证据以`docs/BILLING_DEVELOPMENT.md`、`docs/WEBSITE_IMPLEMENTATION_AUDIT.md`和`design-qa.md`最新条目为准。原官网导航与右侧资料布局、默认开启的未设置通知偏好、密码登录／原邮箱验证重置及全部会话撤销已本地实现和验证；真实邮箱送达、生产迁移与发布未完成。本地只读演示不代表真实账号服务已公开，历史默认通知关闭的说明已被最新规则覆盖。

2026-10-09个人注销与企业停权接续：先读`docs/WEBSITE_IMPLEMENTATION_AUDIT.md`及`docs/BILLING_DEVELOPMENT.md`本日记录。两项功能独立；真实注销默认关闭，保留政策、邮件送达及人工处理运营准备未完成。下方旧状态和测试数量为历史记录，不代表本轮验证或生产开放。

2026-10-06官网与账户接续状态先读 `docs/WEBSITE_IMPLEMENTATION_AUDIT.md` 与 `docs/BILLING_DEVELOPMENT.md` 顶部：个人资料、头像、会话撤销、通知偏好、咨询接收和腾讯云邮箱/短信代码已增量实现；真实发信、账号实际删除、真实任务与生产部署仍受门禁限制。后面的旧日期和测试数字为历史阶段记录，不代表本轮验证或公网能力。

当前基线请先读 `docs/BILLING_DEVELOPMENT.md` 顶部；下面按阶段保留的测试数量和“最新”条目为历史记录，不代表当前验收。2026-10-03静态分享已更新版本18；仅托管官网和客户页面，不提供公网账户API、真实验证码或收款。客户批准目录/报价/条款同意/幂等建单与恢复已在本地接通，Sage Credits加购入口复用该确认流程；正式商品参数、渠道和高风险写操作仍按PRD门禁关闭。内部账务事实统计/关联查单/异常时长为只读命令，不是收入确认或真实客户转化指标；账单新增中英站内事件、额度逐笔流水及企业配置历史。

最新W07增量：企业管理只读API及中英文页面已接通，展示脱敏成员、席位及共享额度，支持分页；132项隔离PostgreSQL通过、0跳过，迁移往返通过；账户UI夹具24组、0页面错误。管理写接口、高风险验证、到期组织D08与跨期任务D11仍未完成，真实收费关闭。详见开发记录，不把静态预览视为后端公网联通。

最新W07增量：席位成员分配／换人内部接口及不可覆盖的变更审计已实现，换人不重发额度，到期只允许解绑。125项隔离PostgreSQL测试通过、0跳过，0009迁移往返通过；管理页、共享上限与公共操作未完成，详见开发记录。

最新W07增量：企业付费席位、Teams席位独立月额度、Enterprise零内含及原席位续费已在内部交付实现；120项隔离PostgreSQL测试通过、0跳过，0008迁移往返通过。成员分配／共享上限与企业消费尚未开放，详见开发记录顶部。

最新后端增量：W06可信成本事件去重／审计已实现，成本与用户Credits消费分离；116项隔离PostgreSQL测试通过、0跳过，0007迁移往返通过。任务预算暂停恢复、实际任务接入与计费策略仍待完成，不能据此启用收费。见开发记录顶部。

2026-10-03后续增量：内部批次退款冻结／恢复／核销和真实冻结余额已落库，最终隔离PostgreSQL111项通过、0跳过，0006迁移往返通过；未开放退款申请或渠道调用。详见开发记录顶部。静态预览本轮未改。

最新静态预览：[Sage 官网与订阅页面](https://sage-billing-preview.lillian-lige.chatgpt.site)，2026-10-03新项目版本1发布成功。原官网未覆盖，无GitHub提交或推送。补缴唯一订单与新授权激活内部切片已补充，最新隔离PostgreSQL **105项全过、0跳过**，迁移往返通过；不代表真实渠道或完整支付PRD已验收。详细边界以开发记录顶部为准。

- 公开分享站点只托管静态官网，不携带 Django、数据库或真实验证码服务；登录、收款和任务执行未向公开用户开放。没有连接账户 API 时，不展示虚构账号或余额。
- 本地 Django 已实现验证码验证、账户／权限／采购存储，订单／支付尝试／资金事实／Credits 台账，个人订阅期间与逐月发放、取消处理中、唯一续费意图及失败窗口状态、一次体验资格持久化。实际邮件送达默认关闭；真实周期扣款／解约、主动补缴收费闭环、任务执行、企业席位、退款、发票和对账仍未完成，不能作为完整支付产品上线。2026-10-03隔离PostgreSQL的95项测试全部通过、0跳过，账户UI23组通过；不代表渠道联调或完整PRD已验收，详见开发记录。
- 开发入口为 `pages/auth.html`、`pages/pricing.html`、`pages/checkout.html`、`pages/billing.html`，含对应英文页面；保持白底、银灰层次与首页同款 Sage 标识。`backend/billing.py` 仅保留兼容的只读报价开发服务；新接口在 Django 中实现。两个本地服务都不能直接暴露到公网。
- 首页录屏占位已于 2026-11-05 替换为三步说明与专业域概览；下载页不会伪造安装包。
- 数字员工及协作为产品设计范围，不表示所有能力已可生产调用。
- 2026-11-05 起首页头像与地球贴图改为带内容哈希的 WebP 外链，随 `dist/` 发布包提供；首页 HTML 不再适合单文件转发。二级页的图片同样随发布包提供。
- 星空轻微错峰闪烁；系统减少动态效果设置下停止动画。
- 中英页面使用同一个地球图标语言菜单，保留当前页面、查询参数和锚点；只展示已发布语言。维护 `src/language-switch.html`，不要在各页面重复实现。
- `src/visual-draft.css` 为已确认正式视觉样式，沿用原文件名。

## 回归验证

已有 Playwright 和 Chrome 环境下：

```sh
SAGE_URL=http://127.0.0.1:8896 node tests/release-audit.cjs
```

如 Playwright 安装在其他位置，设置 `PLAYWRIGHT_MODULE`。测试覆盖中英首页45批头像、六种视口尺寸、标题与地球不重叠及导航页面。

维护前阅读本文件，保留中英文功能边界一致性；扩充词典时同步检查动态交互，不把内部状态键当作展示文案翻译。

## 全量商业上线接续 · 2026-10-10

后续上线、认证、支付或部署任务必须先读 `docs/BILLING_DEVELOPMENT.md` 末尾“全量商业上线计划与阶段1接续”及 `docs/WEBSITE_IMPLEMENTATION_AUDIT.md` 末尾同日总范围补充，再读各模块最新记录。用户已确认七阶段总计划：基线与安全 → 认证/邮箱/受限部署 → 真实支付与两个场景 → 订阅与企业管理 → 售后财务运营 → 手机号与上线素材 → 最终验收。真实支付为P0；下方阶段顺序不表示自动删减范围。上文“真实支付/录屏/执行器不在本期”仅指早期官网开发阶段，不是最终商业上线排除项。

本次只追加文档，保留现有未提交代码与历史记录。阶段1本地复建和静态/计价检查通过，未commit/push/deploy。腾讯云只读核实实例在上海五区、TencentOS Server 4、16核/64GiB、500GiB系统盘；绑定安全组IPv4 `0.0.0.0/0 → ALL → 允许`，安全组层面的公网隔离尚未完成。主机监听、防火墙、其他资源关联范围及免密管理通道仍未实测；没有修改规则。限制SSH或公网之前必须先验证管理与回退通道，不能把仅保留80/443当作尚未开放网站的访问隔离。

## 公网受控内测接续 · 2026-10-13

用户已确认停止付费Tailscale方向，改走公网受控内测；后续访问通道/上线任务必须先读 [`drafts/restricted-deploy/public-controlled-preview-plan-20261013.md`](drafts/restricted-deploy/public-controlled-preview-plan-20261013.md) 及 `docs/BILLING_DEVELOPMENT.md` 最新记录。本次仅写计划，没有放行、部署或改DNS。用户已澄清域名仅实名或SSL通过，不能当ICP通过；上海域名网站开放须先核实备案/接入。建议准确来源/32的443加HTTPS入口口令，不开放SSH/数据库/内部端口，不把共享代理IP当设备身份。仅改变七阶段计划中的访问方案，真实支付、两个真实场景及最终商业验收仍独立保留。历史全允许、安全组未隔离等文字是先前快照，不能当当前云端状态；执行前重新只读核实。

## 银行卡与钱包申请准备 · 2026-10-16

后续支付渠道咨询、选型或钱包申请前，先读[银行卡与钱包申请准备包](drafts/payment-provider-application-pack-20261016.md)，再对照原支付PRD与开发记录。准备包提供官方入口、未发送的咨询文案、能力/报价核对表和Apple Pay/Google Pay接续条件；不是机构准入、报价或支付开通证明。用户授权独立完成准备工作，不扩展为发送联系方式/内部资料、开户、签约、付费、创建凭据或开启收费。本轮只新增草案和此入口，保留其他任务的开发记录改动，不改变深圳主体、CNY和失败不自动重扣等产品规则。
