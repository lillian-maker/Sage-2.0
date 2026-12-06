"""Reviewed English homepage copy. Run through build.py, not in the browser.

Terms: digital employees, business workflows, human authorization, credits.
Proper names retain their romanized identity; translation adds no capability claims.
"""
import re
import json
import ast
from html import escape
from hashlib import sha256
from pathlib import Path

COPY = r"""
下载	Download
播放：主责统一汇报	Play: One lead reports
每位专家在做什么、读到哪份资料、用了多久，实时可见；协作专家不在对话里刷屏，统一由主责向你汇报。	See what each specialist is doing, which material they are reading and for how long; contributors stay out of the conversation, and the lead reports to you.
主责统一汇报	One lead reports
执行图按理解、研究、分析、复核、交付分阶段；三位专家并行研究，需要授权的节点自动停下等你。	The execution graph runs through understand, research, analyze, review and deliver; three specialists research in parallel, and any node that needs authorization stops and waits for you.
播放：专家团队	Play: Specialist teams
常用的协作组合存为团队，例如“新市场进入小组”；新建任务时 @ 团队即可一次组齐，并有默认主责。	Save a regular line-up as a team, such as the new-market entry group; @ the team in a new task to bring everyone in at once, with a default lead.
专家团队	Specialist teams
播放：协作网络	Play: Collaboration network
每位专家常与谁交接、由谁复核，来自近 90 天的真实协作记录；协作关系越来越准，组队也越来越准。	Who each specialist hands off to and who reviews them comes from the last 90 days of real collaboration, so relationships, and teams, get sharper over time.
协作网络	Collaboration network
播放：专家目录	Play: Specialist directory
Sage 助手兜底担任主责；53 位数字专家按管理身份与 8 个专业域分组，每位都有职责、技能与可用工具。	Sage Assistant leads when no one else fits; 53 digital specialists are grouped by management role and 8 domains, each with responsibilities, skills and tools.
播放：越用越顺手	Play: Better every time
跑通的流程存为 Playbook，换个市场或品类直接复用，也能交给自动化按计划运行。	Save a proven flow as a Playbook to reuse for another market or category, or let an automation run it on a schedule.
越用越顺手	Better every time
播放：逐条核对验收	Play: Acceptance, item by item
验收从“凭感觉”变成“逐条核对”：每条都指向报告里的证据，全部满足才验收，退回只返工相关部分。	Acceptance stops being a gut call: every checklist item points to its evidence in the report, you accept only when all are met, and a return reworks only that part.
逐条核对验收	Acceptance, item by item
播放：IM 接入，两层过滤	Play: Chat sources, filtered twice
接入飞书或企业微信后，先按群、关键词和发送人过滤，再由专家按职责判断；默认只汇报，不在群里发言，也不外发。	Once Feishu or WeCom is connected, messages are filtered by group, keyword and sender, then judged by the responsible specialist; by default Sage only reports, never posting in the group or sending anything out.
IM 接入，两层过滤	Chat sources, filtered twice
播放：只推需要你决定的事	Play: Only what needs your decision
审批、补充信息、验收和邀请进入收件的“需要我决定”；其余进度不打扰你，批准后任务同步更新。	Approvals, information requests, acceptance and invitations go to Inbox · Needs my decision; other progress stays out of your way, and the task updates as soon as you approve.
只推需要你决定的事	Only what needs your decision
播放：多任务一屏掌握	Play: Every task on one screen
“进行中”列出每件事的进度、卡在哪里、需要你做什么；同时交办十几件事，也不用一个个点进去检查。	In Progress shows how far each task has got, where it is stuck and what it needs from you; hand off a dozen tasks without opening each one to check.
多任务一屏掌握	Every task on one screen
播放：先澄清，再开工	Play: Clarify before work starts
一句话需求常常含糊。主责先用 1–3 个选项确认关键问题，再给出可逐项修改的任务说明和验收清单；缺少的技能一键安装，照常由你确认。	A one-line request is often vague. The lead first settles the key questions with 1–3 choices, then gives you an editable task brief and acceptance checklist; missing skills install in one click, still with your confirmation.
先澄清，再开工	Clarify before work starts
Sage App 交互演示：先澄清再开工、多任务一屏掌握、只推需要你决定的事、IM 接入两层过滤、逐条核对验收、越用越顺手	Sage app walkthrough: clarify before work starts, every task on one screen, only what needs your decision, chat sources filtered twice, acceptance item by item, better every time
Sage App 交互演示：专家目录、协作网络、专家团队、多专家编排、主责统一汇报、授权把关与版本留痕	Sage app walkthrough: specialist directory, collaboration network, specialist teams, orchestration, one lead reports, authorization and versions
企业版的具体权益以正式发布为准	Business-plan entitlements follow the official release
只有企业管理员可以看到这一页	Only business admins can see this page
关键操作写入审计日志，可导出近 90 天	Key actions are written to an audit log that can be exported for 90 days
Sage App 企业管理 · 设计稿 · 示例数据	Sage app Business admin · Design prototype · Sample data
Sage App 企业管理：策略设置与审计日志	Sage app business admin: policy settings and audit log
管理员管理成员与部门、按部门分配企业额度，并设置需要审批的操作、扩展白名单和自建专家的共享范围。	Admins manage members and departments, allocate business credits by department, and set which actions need approval, the extension allowlist and how far custom specialists can be shared.
成员、额度与策略，由管理员统一管理	Members, credits and policy, managed centrally
首期为只读视图，事实写回属于二期规划	The first release is a read-only view; writing facts back is planned for phase two
AI 识别的关联单独标注，不当作已确认事实	AI-identified relations are labeled and never treated as confirmed facts
专家只使用你明确选入任务的内容	Specialists use only what you explicitly add to a task
Sage App 知识图谱 · 设计稿 · 示例数据	Sage app Knowledge graph · Design prototype · Sample data
Sage App 知识图谱：以“Amazon.de 小家电类目”为中心的实体关系，以及一条事实冲突提示	Sage app knowledge graph: entities around the Amazon.de small appliances category and a flagged fact conflict
品牌、商品、市场、渠道、竞品与法规等实体，每条事实都带出处、时间与权限；来源冲突时会明确提示。	Brands, products, markets, channels, competitors and regulations, each fact with its source, date and access; conflicting sources are flagged explicitly.
从资料里整理实体与事实，并提示矛盾	Entities and facts from your materials, with conflicts flagged
访问范围与编辑权限逐库设置	Access and edit rights are set per library
超过时效的资料标记为“已过期”，引用时提示	Stale materials are marked expired and flagged when cited
列表显示来源、索引状态与最近被引用的时间	The list shows source, indexing status and when each was last cited
Sage App 企业知识库 · 设计稿 · 示例数据	Sage app Business knowledge · Design prototype · Sample data
Sage App 知识库详情：德国市场进入资料库的资料与索引状态	Sage app knowledge library: materials and their indexing status for the Germany entry library
资料按个人、工作区或企业范围管理，完成索引后才能被引用，引用时固定资料版本。	Materials are scoped to a person, a workspace or the business; they can be cited only after indexing, and a citation pins the version.
企业资料带版本、权限与状态	Company materials with versions, access and status
企业知识库	Business knowledge
个人工作区的资料不会自动共享给企业	Personal workspace materials are never shared with the business automatically
成员的编辑权不会自动成为专家的执行权	A member’s edit rights never become a specialist’s execution rights
企业工作区默认只有创建者可以访问	A business workspace is visible only to its creator until access is granted
Sage App 成员与权限 · 设计稿 · 示例数据	Sage app Members and access · Design prototype · Sample data
Sage App 工作区成员与权限：四位成员及四种角色说明	Sage app workspace members and access: four members and the four roles
所有者、可编辑、仅查看、访客四种角色；访客只能看到被邀请的任务。	Owner, editor, viewer and guest roles; guests see only the tasks they are invited to.
按角色共享任务与资料	Share tasks and materials by role
成员与权限	Members and access
例如：价格建议不得低于成本价加 15%、合规结论必须引用法规原文	For example: never price below cost plus 15%; compliance conclusions must cite the regulation
工作区管理员编辑，成员只读	Workspace admins edit; members can only read
每次修改生成版本，记录修改人与差异，可以回滚	Every change creates a version with author and diff, and can be rolled back
Sage App 工作区规则 · 设计稿 · 示例数据	Sage app Workspace rules · Design prototype · Sample data
Sage App 工作区规则：六条团队规则与版本记录	Sage app workspace rules: six team rules and their version history
每条规则 200 字以内、最多 30 条，专家在这个工作区的每个任务里都会遵守；与本次指令冲突时，先指出冲突再执行。	Up to 30 rules of 200 characters each apply to every task in the workspace; when one conflicts with your current instruction, the specialist points it out first.
团队约定写成规则，每个任务都遵守	Team conventions become rules every task follows
通知中心只提醒一次，不重复列出	The notification center reminds you once, without repeating the queue
在收件或任务详情中处理，两处状态同步	Handle it in the Inbox or the task and both stay in sync
批准只覆盖确认卡上的对象、动作、范围和时效	An approval covers only the targets, actions, scope and time on the card
Sage App 收件 · 设计稿 · 示例数据	Sage app Inbox · Design prototype · Sample data
Sage App 收件：“需要我决定”列表与一条只读数据查询的审批详情	Sage app Inbox: the Needs my decision list and an approval for a read-only data query
审批、补充信息、验收和邀请进入“需要我决定”并始终置顶；外部消息先经规则和模型两层过滤，再进入收件。	Approvals, information requests, acceptance and invitations land in Needs my decision and stay on top; external messages pass rule and model filters before they reach the Inbox.
所有待你处理的事，只在一个地方	Everything waiting for you, in one place
画面来自 Sage App 设计稿，数据为示例；多人审批等协作规则仍在确认中，以 Sage App 正式版本为准。	Screens come from Sage app design prototypes (interface in Chinese) with sample data; collaboration rules such as multi-person approval are still being finalized, and the released app prevails.
企业版 App 功能	Business edition features
真人与数字专家在同一个工作区里协作；规则、权限、知识与审计由企业统一管理。	People and digital specialists work in one workspace, while rules, access, knowledge and audit are managed by the business.
一个团队、一套规则、一份企业知识	One team, one set of rules, one body of company knowledge
企业版 App	Business edition
53 位数字员工覆盖出海经营全链路，按任务组队、交叉复核——结论有出处，执行经你授权。	53 digital employees across the whole global-commerce chain, teaming up per task and checking each other: every conclusion sourced, every action authorized by you.
收件	Inbox
Sage App 收件页：左侧是“需要我决定”列表（待你审批、待你补充、待你验收、邀请），右侧是一条只读数据查询的审批详情，写明发起人、动作、范围、预计消耗与有效期。	Sage app Inbox (interface in Chinese): on the left, the Needs my decision list (approve, supply information, accept, invitations); on the right, the approval detail for a read-only data query naming the requester, action, scope, estimated usage and validity.
任务详情里有主对话、侧聊和进度；编排视图显示每位专家在做什么，开工确认卡与授权卡插在对话流中，需要你处理的事同步进入收件。	A task has a main conversation, side chats and progress; the orchestration view shows what each specialist is doing, kick-off and authorization cards appear in the conversation, and anything that needs you also lands in the Inbox.
复杂任务先出开工确认卡：澄清问题、任务说明、验收清单与执行计划。	Complex tasks start with a kick-off card: clarifying questions, task brief, acceptance checklist and plan.
播放：沉淀复用	Play: Reuse
验收通过的执行图存为 Playbook，换个市场或品类就能复用，也可以交给自动化按计划运行。	Save an accepted execution graph as a Playbook to reuse for another market or category, or hand it to an automation to run on a schedule.
播放：版本留痕	Play: Versions
每次修改生成新版本，可以逐处对比差异；恢复旧版本也会生成新版本，不覆盖历史。	Every change creates a new version you can compare line by line; restoring an old version creates a new one too, so history is never overwritten.
版本留痕	Versions
播放：交付验收	Play: Acceptance
验收清单逐条附证据，指向报告段落或资料；全部满足才验收，退回时写明原因，主责只返工相关部分。	Every item on the acceptance checklist links to its evidence in the report or materials; accept when all are met, or send it back with a reason and the lead reworks only that part.
播放：收件里拍板	Play: Decide in the Inbox
审批、补充信息、验收和邀请都进入“收件 · 需要我决定”；在这里批准，任务详情同步更新。	Approvals, requests for information, acceptance and invitations all arrive in Inbox · Needs my decision; approve there and the task updates too.
每位专家在做什么、读到哪份资料、用了多久，实时可见；主对话里只有主责向你汇报。	See what each specialist is doing, which material they are reading and for how long; in the main conversation only the lead reports to you.
播放：开工确认	Play: Kick-off
主责先用开工确认卡对齐：澄清问题、任务说明、验收清单与执行计划；缺少的技能或连接由你确认，点“开始执行”后才动。	The lead aligns with you on a kick-off card: clarifying questions, task brief, acceptance checklist and plan; missing skills or connections wait for your confirmation, and nothing runs until you press Start.
开工确认	Kick-off
洞察 · 决策 · 执行	Insight · Decisions · Execution
你的<span class="hero-team-emphasis">出海 AI 团队</span>	Your <span class="hero-team-emphasis">AI Team for Global Commerce</span>
下载 Sage	Download Sage
隐私政策	Privacy Policy
工作区	Workspaces
Sage App 协作页：左侧是待我处理列表（待你审批、待你补充、待你验收、邀请），右侧是一条只读数据查询的审批详情，写明发起人、动作、范围、预计消耗与有效期。	Sage app Collaboration page (interface in Chinese): on the left, the Needs my action list (approve, supply information, accept, invitations); on the right, the approval detail for a read-only data query naming the requester, action, scope, estimated usage and validity.
待我处理	Needs my action
审批与授权	Approvals and authorization
企业管理	Business admin
多人审批等协作规则仍在确认中，以 Sage App 正式版本为准。	Collaboration rules such as multi-person approval are still being finalized; the released Sage app prevails.
多位专家协作完成，	Specialists work together,
关键处由你把关	and you decide at the key moments
每个任务由一位主责专家牵头，按需组织协作与复核专家；需要判断、授权和验收的地方，交给你和你的团队。下面是 Sage App 中一个任务的完整过程。	Each task is led by one specialist who brings in contributors and reviewers as needed; judgments, authorizations and acceptance stay with you and your team. Below is one complete task in the Sage app.
Sage App 交互演示 · 设计稿 · 示例数据	Sage app walkthrough · Design prototype · Sample data
主责专家把任务拆成 8 步、交给 5 位专家，标出依赖、预计消耗和需要授权的步骤；你点“开始执行”后才动。	The lead specialist breaks the task into 8 steps for 5 specialists, with dependencies, estimated usage and the steps that need authorization; nothing runs until you press Start.
执行图按理解、研究、分析、复核、交付分阶段；三位专家并行研究，遇到需要授权的节点自动停下等你。	The execution graph runs through understand, research, analyze, review and deliver; three specialists research in parallel, and any node that needs authorization stops and waits for you.
每位专家在做什么、读到哪份资料、用了多久，实时可见；完成的部分交回主责汇总。	See what each specialist is doing, which material they are reading and for how long; finished work goes back to the lead to combine.
审批、补充信息、验收和邀请集中到“待我处理”；任务负责人或团队成员处理后，各处状态同步。	Approvals, requests for information, acceptance and invitations gather in “Needs my action”; once the task owner or a teammate handles one, every view updates.
结论逐条标注出处，可回到原始资料核对；验收后锁定为 v1，之后的修改生成新版本。	Every conclusion cites its source so you can check the original; on acceptance it is locked as v1, and later edits create a new version.
多专家编排	Multi-specialist orchestration
真人审核	Human review
授权把关	Authorization
验收成果	Accept results
播放：计划确认	Play: Confirm the plan
播放：多专家编排	Play: Multi-specialist orchestration
播放：并行协作	Play: Parallel work
播放：真人审核	Play: Human review
播放：授权把关	Play: Authorization
播放：验收成果	Play: Accept results
在 Sage App 中	In the Sage app
在 App 中	In the app
找到专家、了解专家、创建专家	Find, understand and create specialists
团队协作落在 App 的具体位置，下面四处是你最常用到的。	Team collaboration lives in specific places in the app; these are the four you will use most.
专家目录	Specialist directory
专家资料	Specialist profile
新建专家	Create a specialist
任务中的协作	Collaboration in a task
Sage 助手置顶，53 位数字专家按专业域分组；可按名称、岗位与技能搜索，选择一位作为任务主责。	Sage Assistant is pinned on top and 53 digital specialists are grouped by domain; search by name, role or skill and pick one to lead a task.
查看专家的职责、技能、可用工具与协作网络：常与谁交接、由谁复核。	See a specialist’s responsibilities, skills, available tools and collaboration network: who they hand off to and who reviews them.
从身份与职责、协作方式、专业技能、工具与连接、知识与用户背景五步，创建贴合你业务的专家，可先测试再启用。	Create a specialist for your business in five steps: identity and responsibilities, collaboration style, skills, tools and connections, knowledge and context; test before enabling.
页面内容依据 Sage App 产品设计，演示画面来自设计稿；相关能力随 App 版本逐步开放。	This page follows the Sage app product design and the demo uses design frames; capabilities open with app releases.
什么是 Sage	What is Sage
适用人群与使用边界	Who it is for and usage boundaries
提交任务与查看成果	Submit tasks and review results
注册与登录	Sign up and sign in
了解产品定位、服务范围和使用边界。	Learn the product positioning, scope and usage boundaries.
先判断问题是否适合，再准备具体任务。	Check whether a question fits before preparing a task.
验证身份后，再进入个人或企业计费账户。	Verify your identity, then enter a personal or business billing account.
让输入、结果和下一步都可以核对。	Keep inputs, results and next steps verifiable.
协作	Contributor
进行中	In progress
已完成	Done
需你授权	Needs your authorization
闭环执行	Closed loop
能力深度	Capability depth
岗位目录	Role directory
四种角色，责任从不含糊	Four roles, never an unclear owner
没有合适的细分专家时，由 Sage 助手担任主责；它与其他专家一样受可调用性与授权约束。	When no specialist fits, Sage Assistant becomes the lead, under the same availability and authorization checks as every specialist.
主责专家	Lead specialist
协作专家	Contributing specialists
复核专家	Reviewers
你	You
七步闭环，你在关键处拍板	A seven-step loop, with you deciding at the key moments
每一步都可以查看、可以干预。	Every step can be inspected and adjusted.
你确认	You confirm
你决定	You decide
你验收	You accept
组队与编排	Assemble and orchestrate
越用，越懂你的业务	The more you use it, the better it knows your business
事实沉淀	Facts that stay
协作进化	Collaboration that improves
流程复用	Workflows you reuse
50 个专业岗位，覆盖出海经营全链路	50 specialist roles across the whole global commerce chain
3 位管理者统筹方向，岗位分布在经营、产品、供应、渠道、品牌、服务、财务与数据 8 个专业域。	Three leaders set direction; roles span eight domains: business, product, supply, channels, brand, service, finance and data.
从一个经营问题开始	Start with one business question
每个任务开始前有且只有一位主责：理解目标、拆解步骤、组织协作并交付。系统自动推荐，你可以随时切换。	Each task has exactly one lead before it starts: it understands the goal, breaks down the steps, organizes collaboration and delivers. Sage recommends one and you can switch at any time.
在主责之下接受明确的子目标，并行推进；子结果由主责引用汇总，不会被当作独立完成或直接对外发布。	They take clear sub-goals under the lead and work in parallel; the lead cites and combines their results, which are never treated as finished on their own or published directly.
关键结论交叉检查：数字由清账核对，合规结论由安界把关，整体由守衡或求证独立复核。	Key conclusions are cross-checked: numbers by Qingzhang, compliance by Anjie, and the whole by Shouheng or Qiuzheng as independent reviewers.
提出目标与约束，确认计划，批准受控动作，验收成果。每次批准只覆盖确认卡上的对象、动作、范围和时效。	You set goals and constraints, confirm the plan, approve controlled actions and accept results. Each approval covers only the targets, actions, scope and time on the confirmation card.
在专家图谱上选出主责与协作专家，把步骤编排成有依赖关系的执行图。	Pick the lead and contributors on the specialist graph and orchestrate the steps into an execution graph with dependencies.
没有依赖的步骤同时推进，每一步只拿到与它相关、且有权访问的知识。	Independent steps run at the same time, and each sees only the knowledge it needs and may access.
只在失败处局部重做；连续多轮没有进展时暂停，交给你决定。	Only failed steps are redone; after several rounds without progress, Sage pauses and hands the decision to you.
专家之间的常见交接、上下游与复核关系。用于组队：简单任务不拉很多人，关键结论一定有人复核。	Common handoffs, upstream and downstream work, and review relationships between specialists. Used to assemble teams: simple tasks stay small, and key conclusions always get a reviewer.
每项技能都有前置条件与产出。执行前先编排成执行图，并检查所需连接与授权；某项技能失败时换用可替代技能。	Every skill has preconditions and outputs. Steps are orchestrated into an execution graph and checked for connections and authorizations first; a failed skill is replaced by an alternative.
品牌、商品、市场、渠道、竞品与法规等经营实体，带生效时间、出处与访问权限，为每一步提供依据并提示矛盾。	Business entities such as brands, products, markets, channels, competitors and regulations, with effective dates, sources and access rights, grounding each step and flagging conflicts.
每次合作的验收结果回写专家与技能之间的关系，组队越来越准。	The outcome of every collaboration updates the links between specialists and skills, so teams get assembled more accurately.
跑通的执行图可以存为 Playbook，下次一键复用，或交给自动化定期运行。	A proven execution graph can be saved as a Playbook, reused in one step or run on a schedule by automation.
经营场景	Business workflows
数字员工	Digital employees
企业级架构	Enterprise architecture
执行图	Execution graph
交叉复核	Cross-review
每次读取与动作都核验主体、组织与资源	Every read and action checks the person, organization and resource
资料按工作区授权，不跨工作区继承	Materials are authorized per workspace and never inherited across workspaces
专家只拿到当前任务所需的资料与动作	Specialists get only the materials and actions the current task needs
结果以权威回执为准，操作可追溯	Results are judged by authoritative receipts, and every action is traceable
成果带版本，验收后经确认回写；跑通的流程可以复用。	Results are versioned and written back only after acceptance and confirmation; proven flows can be reused.
每个外部动作先确认、以回执为准，关键决策由人把关。	Every external action is confirmed first and judged by its receipt; people make the key decisions.
主责专家牵头，把任务编译成执行图，并行执行、交叉校验。	A lead specialist compiles the task into an execution graph, runs steps in parallel and cross-checks them.
业务事实带出处、时间与权限，为每一步提供依据。	Business facts carry their source, date and access rights, giving every step its evidence.
按授权读取企业系统与外部渠道，读写分开、只读优先。	Business systems and external channels are read with authorization; reads and writes are separate, read-only first.
带版本的成果	Versioned results
验收与版本对比	Acceptance and version compare
确认后回写	Write-back after confirmation
自动化	Automation
计划确认卡	Plan card
授权确认卡	Authorization card
授权范围	Approval scope
执行回执	Execution receipts
审计记录	Audit records
知识库	Knowledge bases
工作区规则	Workspace rules
记忆	Memory
连接器	Connectors
插件	Plugins
资料导入	Material import
收件来源	Inbox sources
读写分离	Read/write separation
交付层的组成	Delivery layer components
治理层的组成	Governance layer components
编排层的组成	Orchestration layer components
知识层的组成	Knowledge layer components
连接层的组成	Connection layer components
你和你的团队	You and your team
提出目标 · 确认计划 · 审批授权 · 验收成果	Set goals · Confirm plans · Approve actions · Accept results
贯穿各层的控制	Controls across every layer
贯穿每一层	Across every layer
身份与成员权限	Identity and member permissions
工作区隔离	Workspace isolation
最小范围授权	Least-scope authorization
回执与审计留痕	Receipts and audit trail
企业业务系统与数据	Business systems and data
ERP · CRM · HR · 店铺与渠道 · 文档与报表	ERP · CRM · HR · Stores and channels · Documents and reports
各层能力按项目范围与 Sage App 版本交付；连接的系统与动作逐项评估、单独授权。	Each layer is delivered according to project scope and Sage app releases; every connected system and action is assessed and authorized on its own.
成果附带出处交你验收；跑通的流程可以存为 Playbook 复用。	Results arrive with sources for your acceptance; proven flows can be saved as Playbooks and reused.
验收后的新事实带出处写回知识图谱，下一个任务直接引用（二期规划）。	Newly accepted facts flow back to the knowledge graph with their sources, ready for the next task (planned for phase two).
批准时选择范围：仅本次、本任务内或本工作区内；写入外部系统的动作不能在整个工作区内长期允许。	When approving, choose the scope: this time only, this task or this workspace; actions that write to external systems can never be always allowed across a workspace.
五层架构，把 AI 接进真实业务	Five layers that bring AI into real operations
从数据连接到结果回写，每一层都有清楚的边界、权限与审计。	From data connections to results written back, every layer has clear boundaries, permissions and audit.
交付层	Delivery
治理层	Governance
编排层	Orchestration
知识层	Knowledge
连接层	Connection
岗位职责、方法与授权	Roles, methods and authorization
一支为出海经营而生的	An AI organization built
AI 组织	for global commerce
按岗位分工，按方法工作，按授权行动。	Organized by role, working by method, acting only with authorization.
每个任务有唯一主责，每个结论附带出处。	Every task has one lead; every conclusion comes with its sources.
位数字专家	digital specialists
个专业域	specialist domains
个经营场景	business workflows
个协作阶段	collaboration stages
组织架构	Organization
协作闭环	Closed loop
三张图	Three graphs
3 位管理者统筹，50 个岗位各司其职	Three leaders set direction; fifty roles each own their work
岗位覆盖经营、产品、供应、渠道、品牌、服务、财务与数据 8 个专业域。	Roles span eight domains: business, product, supply, channels, brand, service, finance and data.
一个任务，七步闭环	One task, a seven-step loop
一位主责专家牵头，协作专家并行推进，复核专家交叉检查。	One lead specialist owns the task, contributors work in parallel, and reviewers cross-check.
每一步都看得见、改得了，并受预算和轮次上限约束。	Every step is visible and adjustable, within budget and iteration limits.
编排架构	Orchestration
三张图，让每一次编排都有依据	Three graphs ground every orchestration
执行图中的每个节点 = 一位专家 × 一项技能 × 一组有权访问的知识	Each node in the execution graph = one specialist × one skill × the knowledge they are allowed to use
谁来做	Who
怎么做	How
凭什么	On what basis
专业性，写进每个岗位的工作方式	Expertise built into how every role works
把你的第一个经营问题交给 Sage	Bring your first business question to Sage
说清目标与约束，剩下的交给一支分工明确的团队。	State the goal and constraints; a team with clear roles takes it from there.
协作闭环与三张图为 Sage 产品架构，相关能力随 App 版本逐步开放。	The closed loop and three graphs describe Sage’s product architecture; capabilities open with app releases.
理解	Understand
组队与编译	Assemble and compile
计划确认	Confirm the plan
并行执行	Execute in parallel
交叉校验	Cross-check
修复与重新规划	Repair and replan
交付与沉淀	Deliver and retain
建立任务账本：目标、验收标准、已知事实、待查事实与约束。	Build a task ledger: goal, acceptance criteria, known facts, open questions and constraints.
在专家图谱上选出主责与协作专家，把步骤编译成有依赖关系的执行图。	Pick the lead and contributors on the specialist graph, then compile the steps into an execution graph with dependencies.
没有依赖的步骤并行推进，每一步只拿到与它相关、且有权访问的知识。	Independent steps run in parallel, and each step sees only the knowledge it needs and may access.
每一步按验收条件自检，关键结论由复核专家交叉检查。	Each step checks itself against its acceptance criteria; key conclusions are cross-checked by a reviewer.
只在失败处局部重做；没有进展或接近预算时暂停，交给你决定。	Only failed steps are redone; with no progress or near the budget, Sage pauses and hands the decision to you.
成果附带出处交你验收；验收后的事实写回知识图谱，执行图可存为 Playbook。	Results arrive with sources for your acceptance; accepted facts flow back to the knowledge graph, and the execution graph can be saved as a Playbook.
专家图谱	Specialist graph
技能图谱	Skill graph
知识图谱	Knowledge graph
53 位数字专家与自建专家，以常见交接、上下游与复核关系相连。用于组队：简单任务不拉很多人，关键结论一定有人复核。	53 digital specialists and custom specialists, linked by common handoffs, upstream and downstream work, and review relationships. Used to assemble teams: simple tasks stay small, and key conclusions always get a reviewer.
每项技能都有前置条件与产出。执行前先编译成执行图，并检查所需连接与授权；某项技能失败时换用可替代技能。	Every skill has preconditions and outputs. Steps are compiled into an execution graph and checked for required connections and authorizations before running; a failed skill is replaced by an alternative.
品牌、商品、市场、渠道、竞品与法规等经营实体，带生效时间、出处与访问权限。为每一步提供依据，并提示相互矛盾的事实。	Business entities such as brands, products, markets, channels, competitors and regulations, with effective dates, sources and access rights. They ground each step and flag conflicting facts.
职责	Responsibility
方法	Method
上下文	Context
工具	Tools
授权	Authorization
每个岗位明确要解决的决策、可用资料、必须检查的约束与交付标准。	Each role defines the decisions it owns, the materials it may use, the constraints it must check and its delivery standard.
可复用的分析步骤与判断规则，带版本、适用条件与测试样本。	Reusable analysis steps and judgment rules, with versions, conditions of use and test samples.
先理解这家企业：定位、市场、渠道、商品结构、资金约束与历史决策。	Understand this business first: positioning, markets, channels, assortment, funding constraints and past decisions.
通过 MCP 等标准连接查询与计算，读取可核对的业务依据，权限另行授予。	Query and calculate through standard connections such as MCP to read verifiable business evidence; access is granted separately.
独立核对来源、计算、遗漏条件与反例，可以退回成果或要求补证。	Independently check sources, calculations, missing conditions and counterexamples, and return work or request more evidence.
建议与执行分开授权；涉及资金、发布或外部系统变更，必须由你确认。	Advice and execution are authorized separately; anything touching funds, publishing or external systems needs your confirmation.
数字员工团队	SAGE AI TEAM
组织设计	SAGE ORGANIZATION DESIGN
专业方法	WHAT MAKES AN AI EMPLOYEE PROFESSIONAL
协作机制	COLLABORATION WITH A REASON
验收标准	JUDGE THE WORK, NOT THE PERSONA
开始合作	START WITH A REAL BUSINESS QUESTION
面向企业	SAGE FOR BUSINESS
交付内容	WHAT WE BUILD TOGETHER
实施方法	OUR APPROACH
合作方式	TWO WAYS TO WORK WITH SAGE
本页导航	On this page
组织与岗位	Organization and roles
协作 · 留痕 · 授权	Collaborate · Trace · Authorize
读取企业依据，按审批规则	Reads company evidence and, following approval rules,
把结果交付到业务系统	delivers results to business systems
在 Sage App 中使用标准经营场景与数字员工，	Use standard business workflows and digital employees in the Sage app,
无需项目实施即可开始。	with no implementation project required.
常见问题	FAQ
开始合作前，你可能想先了解	Before we start working together
数据存在哪里？会被用来训练模型吗？	Where is data stored? Is it used to train models?
实施前需要准备什么？	What do we need before implementation?
一定要建设知识图谱吗？	Do we have to build a knowledge graph?
Sage 会直接改价、采购或发布吗？	Will Sage change prices, purchase or publish on its own?
费用怎么计算？	How is pricing structured?
可以私有化部署吗？	Can Sage be deployed privately?
个人信息存储在中国境内（腾讯云上海地域），任务内容不会用于训练模型。企业另有合同约定的，按合同执行。	Personal information is stored in mainland China (Tencent Cloud, Shanghai region), and task content is never used to train models. Where a business contract says otherwise, the contract applies.
明确数据来源、访问范围、交付物、验收方式和双方责任，再从一项业务问题开始受控试点。	Agree on data sources, access scope, deliverables, acceptance and each side’s responsibilities, then start a controlled pilot with one business question.
不一定。先判断任务输入或配置能否解决；知识图谱并非所有项目的必选项。	Not necessarily. We first check whether task inputs or configuration can solve the problem; a knowledge graph is not required for every project.
只在你授权的对象、范围和预算内执行，需要人工确认的步骤不会被跳过，授权可以随时撤回。	Sage acts only within the targets, scope and budget you authorize, never skips steps that need human confirmation, and you can withdraw authorization at any time.
订阅、实施、模型与资源消耗、持续维护分别约定，具体以合同为准。	Subscriptions, implementation, model and resource usage, and ongoing maintenance are agreed separately, as set out in the contract.
企业订阅不默认包含私有化部署、无限定制或终身维护；如有需要，在专项实施中单独评估范围与费用。	Business subscriptions do not include private deployment, unlimited customization or lifetime maintenance by default; if you need them, scope and cost are assessed in a dedicated implementation.
播放演示	Play demo
播放：提出经营问题	Play: Ask a business question
播放：专业岗位接力	Play: Specialists work in relay
播放：交付可核验的成果	Play: Receive verifiable deliverables
服务条款	Terms of Service
看见 Sage 如何工作	See how Sage works
一个经营问题，从提出到交付，每一步都可以检查。	From question to delivery, every step of a business task can be checked.
53 位数字员工，各有专长	53 digital employees, each a specialist
3 位管理职能统筹方向，50 个专业岗位分布在 8 个专业域。每个岗位都有明确的职责、方法与交付标准。	Three management roles set direction. Fifty specialist roles span eight domains, each with defined responsibilities, methods and delivery standards.
 个专业岗位</span>	 specialist roles</span>
查看全部岗位与职责	See all roles and responsibilities
从一个场景开始，<br>接入你的业务。	Start with one workflow.<br>Connect it to your business.
从标准产品直接启用，到接入企业数据与系统的专项实施。<br>按你当前的阶段选择路径。	Use the standard product as it is, or bring in your data and systems through a dedicated implementation.<br>Choose the path that fits your stage.
告诉我们，<br>你最想先解决的经营问题。	Tell us the business problem you want to solve first.
留下联系方式，我们会与你联系，并按你的业务准备演示。	Leave your details and we will get in touch with a demo prepared for your business.
联系方式仅用于处理本次咨询。已完成咨询的联系方式和问题内容将在完成后90天清除。	Contact details are used only to handle this inquiry. Contact details and question content are cleared 90 days after the inquiry is completed.
首席增长官 CGO	Chief Growth Officer · CGO
首席治理官 CGOV	Chief Governance Officer · CGOV
Sage · 你的出海 AI 团队	Sage · Your AI Team for Global Commerce
正在读取通知…	Loading notifications…
跳转到正文	Skip to content
主导航	Main navigation
Sage 首页	Sage home
页脚导航	Footer navigation
产品文档	Product documentation
订阅方案	Subscription plans
>产品</a>	>Product</a>
打开导航菜单	Open navigation menu
免费体验	Try Sage
咨询和演示	Talk to us
提交预约	Submit request
AI 团队	AI Team
企业服务	Enterprise
价格	Pricing
文档	Docs
登录	Log in
账户	Account
订阅与账单	Billing
九个经营场景的协作演示	Team collaboration across nine business workflows
切换经营场景	Next business workflow
持续转动的地球，点亮全球经营目标	Rotating globe showing global business roles
持续转动的地球，展示全球经营目标	Rotating globe showing global business roles
依据可追溯，行动有边界	Traceable evidence. Controlled action.
分身资产	Reusable expertise
专业可积累	Expertise that grows
各司其职	Clear responsibilities
成果相衔接	Connected deliverables
Agent 治理	Agent governance
能力有边界	Defined boundaries
组织</span>	Organization</span>
协作</span>	Collaboration</span>
选择可信机制	Choose a trust mechanism
结论有出处	Evidence-backed decisions
执行先授权	Authorization before action
结果可核验	Verifiable outcomes
独立复核	Independent review
人的决策权	Human decision rights
版本与审计	Versioning and audit
产品采购	Product procurement
FDE 落地	FDE deployment
场景选择 → 组织与数据 → 权限 → 验收	Workflow → Organization and data → Permissions → Acceptance
问题界定 → 受控试点 → 联合验收 → 持续运行	Scope → Controlled pilot → Joint acceptance → Ongoing operation
聊聊你的业务	Tell us about your business
公司 / 品牌	Company / brand
访客手机号	Phone number
工作邮箱（选填）	Work email (optional)
想解决的经营问题	What business problem would you like to solve?
AI 团队，立足真实业务。	An AI team grounded in real business.
场景资料未加载	Workflow data failed to load
牵头	Lead
保障	Assurance
协作'	Contributor'
交接给：	Hand off to: 
汇总交付：	Final deliverable: 
'成果'	' deliverable'
每个判断，都能回到依据。	Every decision leads back to its evidence.
保留来源、对象与分析范围。将支持、反证和待验证假设分开，而不是只交付一个答案。	Preserve sources, subjects and analytical scope. Separate supporting evidence, counterevidence and untested assumptions—not just an answer.
研究产物	Research deliverable
消费者反馈 · 来源	Customer feedback · Sources
多维标签 · 分析范围	Multidimensional tags · Analytical scope
支持与反证 · 判断依据	Supporting and opposing evidence · Decision basis
可追溯的结论	Traceable conclusions
产物版本与接受标准	Deliverable versions and acceptance criteria
证据不足时，先补证	Insufficient evidence? Gather more first.
能提出建议，不等于能执行。	A recommendation is not permission to act.
明确组织、店铺与操作对象。权限和积分预算在模型之外校验，需要人确认的动作不会被自动略过。	Define the organization, store and target of each action. Permissions and credit budgets are checked outside the model. Required human approvals cannot be skipped.
待执行方案	Proposed action plan
店铺与商品 · 操作对象	Store and products · Action targets
读取或写入 · 权限范围	Read or write · Permission scope
预计与最高消耗 · 积分预算	Estimated and maximum use · Credit budget
权限校验	Permission check
有边界的行动	Bounded execution
按授权范围执行	Act only within the authorized scope
未获授权，不执行	No authorization. No execution.
有回执，才有完成的依据。	Completion needs a verified execution record.
对照实际回执判断完成、失败或未知。保留已有成果与错误位置，不把“已发起”当作“已完成”。	Use actual execution records to distinguish completed, failed and unknown states. Preserve existing work and error details. Initiated does not mean completed.
任务与产物	Tasks and deliverables
已接受产物 · 版本	Accepted deliverables · Versions
执行请求 · 具体对象	Execution requests · Specific targets
实际回执 · 对照核验	Execution records · Verification
回执核验	Execution verification
可核验的结果	Verifiable results
完成 / 失败 / 未知	Completed / Failed / Unknown
状态未知，先核查	Unknown status? Verify before proceeding.
产品机制示意	Product design illustration
存量GMV增长	Grow existing revenue
新品证据到商业验证	Validate new products
供需补货与交付	Replenishment and fulfillment
新市场与合规上架	Market entry and compliance
客户旅程与复购	Customer journey and retention
需求到数据产品与业务工具	Data products and business tools
质量与账号重大事件	Quality and account incidents
经营复盘与能力组合更新	Business review and capability renewal
Shopify运营	Shopify operations
经营行动包	Business action plan
新品命题与验证方案	Product hypothesis and validation plan
约束补货与履约计划	Constraint-based replenishment and fulfillment plan
市场进入与发布包	Market entry and launch package
客群修复与复购方案	Customer recovery and retention plan
可验收的数据/工具产品	Acceptance-ready data products and tools
事件处置与恢复证据	Incident response and recovery evidence
经营与能力组合决策	Business and capability portfolio decisions
店铺诊断与优先行动清单	Store diagnosis and prioritized actions
机会证据包	Opportunity evidence package
建单与口径	Scope and definitions
渠道与增长诊断	Channel and growth diagnosis
供需可行性	Supply and demand feasibility
行动包装配	Action plan assembly
结果复核	Outcome review
机会证据	Opportunity evidence
产品定义	Product definition
质量与供应验证	Quality and supply validation
上市实验	Launch experiments
投资组合裁决	Portfolio decision
需求基线	Demand baseline
供应与资金约束	Supply and cash constraints
计划求解	Plan development
履约执行	Fulfillment execution
经营核对	Operational reconciliation
机会与范围	Opportunity and scope
产品和内容准备	Product and content readiness
渠道发布设计	Channel launch planning
上线与核对	Launch and verification
首周期复盘	First-cycle review
事件汇聚	Event consolidation
问题诊断	Problem diagnosis
跨域修复	Cross-functional resolution
触达执行	Customer outreach
业务定义	Business requirements
数据设计	Data design
工具实现	Tool development
门禁发布	Gated release
价值复盘	Value review
信号验证	Signal verification
最小保护	Immediate safeguards
事件处置	Incident response
根因复核	Root-cause review
恢复裁决	Recovery decision
经营事实	Business facts
风险与财务复核	Risk and financial review
能力诊断	Capability assessment
变更发布	Change release
周期裁决	Cycle-end decision
范围确认	Scope confirmation
经营快照	Business snapshot
多维诊断	Multidimensional diagnosis
行动与实验	Actions and experiments
回执与复核	Execution verification and review
唯一对象、口径和快照	One defined target, shared definitions and a dated snapshot
按实际渠道选贡献岗位；排序和反证	Select specialists for the actual channels; prioritize findings and test counterevidence
库存、交付、资金约束进入方案	Account for inventory, fulfillment and cash constraints
逐对象意图、预算、停止条件	Specify each target, action, budget and stop condition
回执齐备，能区分结果与归因	Complete execution records; separate observed outcomes from attribution
可追溯、去重，反证不被隐藏	Traceable, deduplicated evidence—with counterevidence kept visible
可证伪命题和验证设计	Falsifiable hypotheses and a validation design
外部实测/制造/准入证据，不让AI代造	Use real testing, manufacturing and compliance evidence—never AI-fabricated substitutes
有边界的实验与渠道执行回执	Bounded experiments with channel execution records
继续/转向/停止理由与证据一致	Evidence supports the decision to continue, pivot or stop
需求版本和误差明确	Document the forecast version and error range
候选供应及约束有凭据	Evidence supports supply options and constraints
逐SKU/节点计划可执行	Actionable plans for each SKU and fulfillment node
各环节实际回执与异常	Actual execution records and exceptions at every stage
可售、结算、资金口径一致	Align sellable inventory, settlement and cash definitions
唯一市场/渠道/账号/产品	A clearly identified market, channel, account and product
主数据、本地化与准入证据	Master data, localized content and market-entry evidence
逐对象意图、权限与失败处置	Define target-level actions, permissions and failure handling
平台、库存、结算支持实际可售	Verify platform readiness, inventory and settlement before selling
证据支持扩大/修复/退出	Evidence supports expansion, remediation or exit
去重与分群事件可追溯	Deduplicated, segmented events with traceable sources
根因与影响区分事实/假设	Distinguish facts from hypotheses about causes and impact
修复包不超隐私与产品边界	Keep remediation within privacy and product boundaries
逐客户/客群授权与回执	Authorization and execution records for each customer or segment
关闭/复购/质量关联有证据	Evidence links case resolution, repeat purchase and quality
用户/决策/对象/验收明确	Define the user, decision, target and acceptance criteria
口径血缘与失败语义明确	Document definitions, lineage and failure states
最小候选与可验证接口	A minimal candidate with verifiable interfaces
读写边界、验收及版本回退	Read/write boundaries, acceptance checks and version rollback
采用、SLO与业务价值分开	Measure adoption, service objectives and business value separately
权威信号或明确的建单前异常	An authoritative signal or a documented pre-case exception
固定动作意图与可靠投递边界	Fixed action intent with defined delivery guarantees
处置回执、风险与未决项	Response records, risks and unresolved issues
证据化根因与整改，不事后编故事	Evidence-based root causes and corrective actions—not retrospective narratives
正常策略与恢复证据成立	Confirm the operating policy and evidence of recovery
事实与异常可比、可追溯	Comparable, traceable facts and exceptions
差距经过独立复核	Independently review performance gaps
岗位/技能/工具/运行缺口明确	Identify gaps in roles, skills, tools and operations
不可变版本与回退依据	Immutable versions with a documented rollback basis
继续/停止/纠偏/再验证	Continue, stop, correct course or revalidate
具体店铺、页面与只读范围得到确认	Confirm the store, pages and read-only scope
口径与抓取时间明确；未知不填零	Record definitions and capture time; never treat unknown values as zero
每个问题指向页面或授权数据证据	Link every finding to a page or authorized data source
优先行动有依据；写入需另行授权	Evidence-based priorities; write access requires separate authorization
按主价值流核对回执和结果，不将草稿当发布	Verify execution records against the core workflow; a draft is not a publication
经营目标与资源统筹	Business goals and resource planning
场景自主编排与异常协调	Workflow orchestration and exception handling
经营分析与决策支持	Business analysis and decision support
组织能力与人事行政	Organizational capabilities and people operations
内控审计与独立复核	Internal controls and independent review
消费者需求与 VOC 研究	Customer needs and voice-of-customer research
市场竞争与机会研究	Market, competitor and opportunity research
产品组合与新品孵化	Product portfolio and new-product incubation
产品定义与商业立项	Product definition and business cases
工业设计与用户体验	Industrial design and user experience
硬件结构与材料工程	Hardware, mechanical and materials engineering
软件算法与应用生态	Software, algorithms and application ecosystems
产品验证与研发项目	Product validation and R&D projects
OEM 供应商开发与协同	OEM sourcing and supplier collaboration
采购与合同履约	Procurement and contract fulfillment
需求预测与补货计划	Demand forecasting and replenishment planning
库存与商品生命周期	Inventory and product lifecycle management
生产协同与质量控制	Production coordination and quality control
跨境物流与关务	Cross-border logistics and customs
仓储履约与退货处置	Warehousing, fulfillment and returns
Amazon 业务经营	Amazon business operations
Amazon 商品与搜索运营	Amazon listings and search optimization
独立站经营与转化	DTC store operations and conversion
其他平台与新市场经营	New platforms and market expansion
零售渠道与 B2B 拓展	Retail channels and B2B development
定价促销与商品组合	Pricing, promotions and assortment
店铺账号健康与规则	Store account health and platform rules
本地化与市场适配	Localization and market adaptation
品牌战略与传播	Brand strategy and communications
内容与创意策划	Content and creative strategy
视觉视频与素材生产	Visual, video and creative production
效果广告投放	Performance advertising
达人与联盟合作	Creator and affiliate partnerships
CRM 留存与复购	CRM, retention and repeat purchase
增长实验与增量评估	Growth experiments and incrementality
售前服务与购买指导	Presales support and purchase guidance
售后客诉与服务补救	Customer complaints and service recovery
体验洞察与质量反馈	Experience insights and quality feedback
用户教育与会员社区	Customer education and member communities
GMV 结算与会计对账	Sales settlement and accounting reconciliation
经营财务与资金	Business finance and cash management
税务与跨境实体协作	Tax and cross-border entity coordination
法务与知识产权	Legal affairs and intellectual property
产品合规与隐私	Product compliance and privacy
业务口径与主数据	Business definitions and master data
数据工程与质量	Data engineering and quality
系统集成与业务工具	Systems integration and business tools
知识技能与 Playbook 治理	Knowledge, skills and playbook governance
Agent 平台与可靠运行	Agent platform and operational reliability
信息安全与权限	Information security and access control
衡远	Hengyuan
枢衡	Shuheng
明镜	Mingjing
知人	Zhiren
守衡	Shouheng
听澜	Tinglan
望野	Wangye
拓新	Tuoxin
定形	Dingxing
映物	Yingwu
砺器	Liqi
灵枢	Lingshu
求证	Qiuzheng
择源	Zeyuan
契约	Qiyue
知量	Zhiliang
衡仓	Hengcang
质守	Zhishou
通途	Tongtu
行舟	Xingzhou
北辰	Beichen
觅位	Miwei
自航	Zihang
拓域	Tuoyu
联商	Lianshang
衡价	Hengjia
守店	Shoudian
译境	Yijing
立言	Liyan
叙事	Xushi
绘影	Huiying
点火	Dianhuo
结伴	Jieban
续缘	Xuyuan
试真	Shizhen
安心	Anxin
解忧	Jieyou
回声	Huisheng
同行	Tongxing
清账	Qingzhang
守金	Shoujin
合账	Hezhang
律衡	Lvheng
安界	Anjie
同尺	Tongchi
清源	Qingyuan
接桥	Jieqiao
积知	Jizhi
稳行	Wenxing
门卫	Menwei
先找增长的突破口。	Find the next growth opportunity.
把增长约束，变成行动。	Turn constraints into an action plan.
从真实需求出发。	Start with real customer needs.
让新品想法，有据可依。	Build new products on evidence.
补多少，何时到？	How much stock, and when?
让补货计划接上交付。	Connect replenishment to delivery.
先看清市场的门槛。	Understand the market requirements.
准备齐了，再迈出去。	Get ready before entering.
沿着客户的脚步看。	Follow the customer journey.
找到体验中断的地方。	Find where the experience breaks.
先把业务问题说清。	Define the business problem first.
让数据成为趁手的工具。	Make data useful in daily work.
先控制影响范围。	Contain the impact first.
恢复之后，还要复核。	Verify recovery before moving on.
一起回看这一轮。	Review the cycle together.
把经验带进下一轮。	Carry the learning forward.
从这家店的现状开始。	Start with the store as it is.
先诊断，再决定怎么改。	Diagnose first. Then decide.
从经营判断到业务执行，<br>让合适的数字员工承担明确的责任。	From business decisions to execution,<br>give the right digital employees clear responsibilities.
认识 50 位数字员工	Meet 50 digital employees
四个协作平面	Four collaboration layers
团队章节	Team sections
全员名录	Employee directory
团队协作	Team collaboration
认识你的 AI 团队	Meet your AI team
搜索员工、职责或交付物	Search employees, responsibilities or deliverables
搜索姓名、职责或交付物	Search names, roles or deliverables
按专业域筛选	Filter by professional domain
管理决策层：经营方向、增长与治理	Management: direction, growth and governance
CEO / CGO / CGOv 是管理决策职能，不计入 50 个执行岗位。	CEO / CGO / CGOv are management decision-making functions, separate from the 50 execution roles.
独立复核结论直达 CEO 与真人所有者；涉及治理官自身的争议，由真人所有者裁决。	Independent reviews report directly to the CEO and human owner. The human owner resolves disputes involving the governance officer.
专长背后，是可维护的资产	Expertise built on maintainable assets
身份、方法和运行配置各自有据，不靠一句提示词定义岗位。	Identity, methods and runtime settings are documented separately. A role is more than a prompt.
知道自己负责什么	Know what to own
岗位职责 · 交付标准 · 责任边界	Responsibilities · Delivery standards · Accountability boundaries
知道工作如何完成	Know how to deliver
输入依据 · 工作方法 · 验收条件	Input evidence · Working methods · Acceptance criteria
知道能力如何运行	Know how to operate
知识与工具 · 版本 · 访问范围	Knowledge and tools · Versions · Access scope
查看资产契约与维护机制	View asset contracts and maintenance
五类契约	Five contract types
业务、技能、运行、访问与保障，分别说明责任、方法、约束、权限和验证。	Business, skill, runtime, access and assurance contracts define responsibilities, methods, constraints, permissions and verification.
四类能力供应	Four capability supply streams
岗位与场景、知识与技能、工具与连接、发布与运行持续维护。	Roles and workflows, knowledge and skills, tools and connections, releases and operations are continuously maintained.
具体岗位绑定与版本以发布契约为准；当前展示资产结构，不代表已完成生产发布。	Role bindings and versions are governed by release contracts. This illustrates the asset structure, not a completed production release.
让成果接力，而不只是对话	Hand off deliverables, not just messages
一位负责人，明确的参与者，每一步都有交接标准。	One accountable owner, defined contributors and clear handoff criteria at every step.
选择一项工作，查看五步协作	Choose a workflow to explore five collaboration stages
研究可以止于成果。涉及外部操作时，另行确认权限并核对真实回执。	Research may end with a deliverable. External actions require separate authorization and verified execution records.
能力可进化，边界不越过	Evolving capabilities. Consistent boundaries.
先验证，再开放；出现异常，保留证据并隔离影响。	Validate before release. When exceptions occur, preserve evidence and isolate the impact.
能力生命周期	Capability lifecycle
人保留决策权	People retain decision rights
按政策确认关键动作，AI 不能自行扩大授权。	Confirm critical actions under policy. AI cannot expand its own authorization.
权限在模型之外	Permissions enforced outside the model
访问对象、动作与资源范围，由运行边界约束。	Runtime controls constrain accessible objects, actions and resources.
回退有明确边界	Explicit rollback boundaries
版本回退不等于撤销业务动作，实际撤回需核对系统与回执。	Rolling back a version does not reverse business actions. Any reversal requires system checks and execution evidence.
岗位、协作与治理为产品设计范围；本页不是生产发布记录或审计报告。	Roles, collaboration and governance describe the product design scope. This page is not a production release record or audit report.
让专业协作进入你的业务	Bring specialist collaboration into your business
企业产品与 FDE 落地	Enterprise products and FDE deployment
目标与资源	Goals and resources
专业执行	Specialist execution
数据与运行	Data and operations
全部员工	All employees
 / 50 位数字员工	 / 50 digital employees
没有找到匹配的员工。试试姓名、职责或交付物。	No matching employees. Try a name, responsibility or deliverable.
清空筛选	Clear filters
从名录选择其他员工	Choose another employee from the directory
主要交付	Primary deliverable
参与场景	Workflows
按任务范围参与	Assigned by task scope
查看分身资产	View reusable expertise
了解团队协作	Explore team collaboration
五步协作	Five-stage collaboration
主责	Accountable lead
交接要求	Handoff criteria
结果负责	Outcome owner
独立站示例，按渠道指定	DTC example; assigned by channel
参与与保障	Contributors and assurance
复核'	Review'
草稿	Draft
已评估	Evaluated
影子验证	Shadow validation
有限运行	Limited operation
生产发布	Production release
异常隔离	Exception isolation
退出使用	Retired
明确职责、输入、交付与边界；尚不代表可运行。	Define responsibilities, inputs, deliverables and boundaries. This does not yet mean runnable.
岗位契约与预设蓝图	Role contracts and preset blueprints
用明确用例检查能力与风险，保留失败项。	Evaluate capabilities and risks against defined cases; retain failures.
评估记录、用例与版本	Evaluation records, test cases and versions
受限观察候选输出，不将其作为正式动作。	Observe candidate outputs within a limited scope; do not treat them as authorized actions.
观察范围与差异记录	Observation scope and discrepancy records
限定对象、动作与资源，按验证逐步扩大。	Limit targets, actions and resources; expand only as validation supports it.
停止条件、审批与回执	Stop conditions, approvals and execution records
仅发布契约允许的能力进入正式运行。	Only capabilities permitted by release contracts enter production.
固定版本、权限与保障证据	Pinned versions, permissions and assurance evidence
停止受影响能力，保留问题与恢复条件。	Suspend affected capabilities; preserve issues and recovery conditions.
隔离原因、影响范围与证据	Isolation reasons, impact scope and evidence
停止新任务调用，同时保留可追溯历史。	Stop new task invocations while preserving traceable history.
替代方案与迁移边界	Alternatives and migration boundaries
依据：	Evidence: 
经营管理	Business management
业务运营	Business operations
独立控制	Independent controls
数据与Agent平台	Data and agent platform
经营与组织	Business and organization
产品与创新	Product and innovation
供应与履约	Supply and fulfillment
渠道经营	Channel operations
品牌与增长	Brand and growth
服务与体验	Service and experience
财务与合规	Finance and compliance
数据与 AI 运行	Data and AI operations
目标与资源决策包	Goals and resource allocation decisions
装配依据与自治异常分析	Orchestration rationale and autonomous-workflow exceptions
带来源的经营分析包	Source-backed business analysis
能力矩阵与组织调整建议	Capability matrix and organizational recommendations
复核与整改清单	Review and remediation checklist
需求证据与问题地图	Customer-needs evidence and issue map
机会证据与反证	Opportunity evidence and counterevidence
新品组合及继续停止建议	New-product portfolio and continue-or-stop recommendations
产品定义与立项包	Product definition and business case
设计与体验验证计划	Design and experience validation plan
技术风险与工程验证清单	Technical risks and engineering validation checklist
软件方案与验证证据	Software proposal and validation evidence
验证报告与缺陷闭合记录	Validation report and defect-resolution records
供应商能力与风险档案	Supplier capabilities and risk profile
采购建议与交期异常	Procurement recommendations and delivery exceptions
补货方案与预测区间	Replenishment plan and forecast intervals
库存风险与处置方案	Inventory risks and resolution plan
质量事件与纠正措施包	Quality incidents and corrective actions
运输方案与异常处置	Transport plan and exception handling
履约与退货处置记录	Fulfillment and returns records
Amazon 场景行动包	Amazon workflow action plan
商品与搜索优化包	Listing and search improvement plan
独立站经营与实验包	DTC operations and experiment plan
新渠道进入与验证方案	New-channel entry and validation plan
渠道机会与合作建议	Channel opportunities and partnership recommendations
价格与促销决策包	Pricing and promotion decisions
账号健康与处置建议	Account health and remediation recommendations
本地化内容与差异清单	Localized content and market differences
品牌原则与传播方案	Brand principles and communications plan
内容方案与证据引用	Content plan and evidence references
带版本的渠道素材包	Versioned channel creative assets
广告行动与效果报告	Advertising actions and performance report
合作候选与归因包	Partner candidates and attribution evidence
用户经营计划与实验结果	Customer engagement plan and experiment results
实验协议及继续停止结论	Experiment protocol and continue-or-stop decision
有依据的售前答复与线索	Evidence-backed presales responses and leads
客诉工单与补救建议	Complaint cases and recovery recommendations
体验问题与根因假设	Experience issues and root-cause hypotheses
教育内容与服务反馈	Educational content and service feedback
对账表与差异处理	Reconciliation statement and discrepancy resolution
现金与资源约束方案	Cash and resource constraints
税务与实体事项清单	Tax and legal-entity checklist
法律风险与处理建议	Legal risks and recommended responses
合规矩阵与证据缺口	Compliance matrix and evidence gaps
数据口径与对象关系契约	Data definitions and object relationship contracts
带质量状态的数据产物	Data deliverables with quality status
工具能力与验收包	Tool capabilities and acceptance package
能力版本与评估记录	Capability versions and evaluation records
运行状态与恢复证据	Runtime status and recovery evidence
权限矩阵与访问证据	Permission matrix and access evidence
从理解产品，到完成一项经营任务。	From understanding Sage to completing a business task.
文档目录	Documentation index
快速开始	Getting started
筹备中	In preparation
九个经营场景	Nine business workflows
AI 团队与协作	AI team and collaboration
VOC 机会洞察	VOC opportunity insights
Shopify 店铺诊断	Shopify store diagnosis
积分与账户	Credits and account
权限与治理	Permissions and governance
把每一步，写得清楚。	Clear guidance for every step.
产品使用手册与操作引导正在完善。当前目录展示文档规划，尚无可供检索的正式教程。	Product manuals and guides are being developed. This index shows the documentation plan; official searchable tutorials are not yet available.
先理解	Understand
产品范围与适用任务	Product scope and suitable tasks
再操作	Put it to work
输入、成果与下一步	Inputs, deliverables and next steps
有边界	Know the boundaries
权限、积分与保存规则	Permissions, credits and retention rules
官网中的方案和流程图是产品设计说明，不代表相应能力已接入或上线。	Website plans and diagrams describe the product design. They do not imply that the corresponding capabilities are connected or live.
返回产品	Back to product
桌面客户端	Desktop app
Sage App，即将上线。	The Sage app is coming soon.
桌面客户端正在完成最后的开发与测试。上线前，你可以先观看产品交互演示，或预约一次一对一演示。	We are finishing development and testing of the desktop app. Until it ships, watch the product walkthrough or book a one-to-one demo.
即将上线	Coming soon
下载 Sage 桌面客户端	Download the Sage desktop app
Sage 0.2.3 · macOS 13 及以上 · Apple Silicon（arm64）。安装包已通过 Apple 公证。	Sage 0.2.3 · macOS 13 or later · Apple Silicon (arm64). The installer is notarized by Apple.
macOS 客户端	macOS app
v0.2.3 · 已公证	v0.2.3 · Notarized
文件 Sage-0.2.3-arm64.dmg · 611 MB · 下载后可对照 SHA-256 校验值。	Sage-0.2.3-arm64.dmg · 611 MB · Compare the SHA-256 checksum after downloading.
安装前须知	Before you install
macOS 13 及以上，Apple Silicon（arm64）。Intel 机型暂不支持。	macOS 13 or later on Apple Silicon (arm64). Intel Macs are not supported yet.
首次打开	First launch
若系统拦截，请在「系统设置 → 隐私与安全性」中选择仍要打开。	If macOS blocks the app, choose Open Anyway in System Settings → Privacy & Security.
版本说明	Release notes
0.2.3 修复打包登录配置与登录后界面停留问题。	0.2.3 fixes the packaged sign-in configuration and the screen that stayed in place after sign-in.
安装包、支持平台与文件校验信息，将在发布时一并公布。	Installers, supported platforms and file checksums will be published with the release.
尚未发布	Not released
待确认	To be confirmed
一个经营问题	One business question
一份可检查的成果	One reviewable deliverable
先看 Sage 如何工作。	See how Sage works first.
在 AI 团队页观看一个任务的完整过程：计划确认、多专家编排、真人审核、授权与验收。	Watch one complete task on the AI team page: plan confirmation, multi-specialist orchestration, human review, authorization and acceptance.
观看交互演示	Watch the walkthrough
正式发布时，一并提供。	Included with the official release.
更新说明	Release notes
版本变更与已知问题	Version changes and known issues
系统要求	System requirements
实际支持的平台与最低配置	Supported platforms and minimum specifications
安装指引	Installation guide
安装、升级与失败处理	Installation, upgrades and troubleshooting
文件校验	File verification
可核验的发布来源与完整性	Verifiable release source and file integrity
把 Sage 带进<br>你的经营流程。	Bring Sage into<br>your business operations.
启用既有产品，或围绕企业的真实问题，共同定义落地路径。	Start with the existing product, or shape a deployment around your business needs.
企业服务路径	Enterprise service paths
FDE 定制落地	Custom FDE deployment
从明确的场景开始。	Start with a defined workflow.
先确认产品、组织和数据边界，再以验收用例决定如何启用。	Confirm product, organizational and data boundaries, then use acceptance cases to guide deployment.
选择场景	Choose a workflow
确定经营问题	Define the business problem
组织与数据	Organization and data
明确使用范围	Define the scope of use
权限与积分	Permissions and credits
配置执行边界	Set execution boundaries
验收启用	Accept and launch
用例与证据核对	Verify cases and evidence
看得见的交付物。	Deliverables you can inspect.
以下为交付结构示意	Illustrative deliverable structure
开始之前，把责任分清。	Agree on responsibilities before starting.
Sage 提供	Sage provides
产品范围说明、接入方案与执行边界；按双方确认的范围交付。	Product scope, integration plans and execution boundaries. Delivery follows the mutually agreed scope.
客户准备	You provide
业务负责人、合法可用的数据、系统权限及必须核实的业务事实。	A business owner, lawfully usable data, system permissions and verified business facts.
共同确认	We agree together
目标、成本上限、权限矩阵、验收用例，以及运行中的问题接管方式。	Goals, cost limits, permission matrices, acceptance cases and operational escalation procedures.
从你的问题，<br>开始一场对话。	Start the conversation<br>with your business challenge.
无需先注册。描述当前经营问题，我们再讨论产品采购或专项落地的适合路径。	No registration required. Describe your challenge so we can discuss product procurement or a tailored deployment.
FDE 实施和持续服务单独界定，不包含在自助订阅承诺中。当前咨询接收服务尚未开放。	FDE implementation and ongoing services are scoped separately from self-service subscriptions. Inquiry submissions are not yet connected.
公司或品牌名称（选填）	Company or brand name (optional)
服务意向	Service interest
需要协助判断	Help me choose
联系手机号	Contact phone
必填	Required
电话区号	Calling code
其他区号	Other code
请填写含区号的示例号码	Enter an example number with calling code
工作邮箱	Work email
选填	Optional
希望解决的经营问题	Your business challenge
例如：希望先定位一个产品的体验问题，再形成可验证的改进任务。	For example: identify product experience issues and turn them into testable improvement tasks.
当前表单仅做本地检查，请勿填写真实联系方式或敏感业务信息。内容不会发送或保存。	This form only validates input locally. Do not enter real contact details or sensitive business information. Nothing is sent or saved.
咨询接收服务尚未开放，未发送或保存任何填写内容。当前仅完成本地格式检查；输入保留在本页，可继续修改。	The inquiry service is not connected. Nothing was sent or saved. Only local format validation was completed; you can continue editing this page.
围绕真实问题，共同落地。	Deploy together around a real problem.
从可检验的问题出发，用受控试点确认数据、系统和流程是否适合。	Start with a testable problem. Use a controlled pilot to validate the fit of data, systems and workflows.
问题界定	Problem definition
目标与验收条件	Goals and acceptance criteria
系统检查	System assessment
数据和授权现状	Current data and authorization
受控试点	Controlled pilot
有限范围验证	Limited-scope validation
产物与证据确认	Deliverable and evidence review
持续运行	Ongoing operation
责任与迭代机制	Responsibilities and iteration process
使用范围书	Statement of scope
经营目标	Business goal
一个明确的使用场景	One clearly defined workflow
交付对象	Recipients
负责人和使用团队	Accountable owner and user team
不含范围	Out of scope
另行确认的系统写入	System writes require separate agreement
权限矩阵	Permission matrix
组织、数据与任务	Organization, data and tasks
读取、生成、提交	Read, generate and submit
范围与接管规则	Scope and escalation rules
验收清单	Acceptance checklist
输入与预期产物	Inputs and expected deliverables
可复核的过程记录	Reviewable process records
负责方	Responsible parties
客户与 Sage 共同确认	Jointly agreed by the customer and Sage
试点范围书	Pilot scope
需要验证的经营判断	Business decision to validate
数据、系统与成本	Data, systems and costs
退出条件	Exit criteria
停止与恢复方式	Stop and recovery procedures
接入与权限矩阵	Integration and permission matrix
经授权的数据对象	Authorized data objects
允许的读取与执行	Permitted reads and actions
异常接管与审计	Exception escalation and audit
交付验收包	Delivery acceptance package
试点结果与已知限制	Pilot results and known limitations
复核步骤与证据	Review steps and evidence
交接与服务范围	Handoff and service scope
结构示意 · 非客户交付记录	Structure illustration · Not a customer delivery record
对象'	Target'
动作'	Action'
边界'	Boundary'
用例'	Test case'
证据'	Evidence'
问题'	Problem'
来源'	Source'
责任'	Responsibility'
产物'	Deliverable'
运行'	Operation'
关闭	Close
为下一阶段经营，<br>选择合适的方案。	Choose the right plan<br>for your next stage of growth.
从一次机会洞察，到团队协作，再到企业流程落地。	From a single insight to team collaboration and enterprise deployment.
方案类型	Plan type
个人 / 自助	Individual / Self-service
企业</button>	Business</button>
金额占位 · 正式权益待确认	Placeholder prices · Final plan details to be confirmed
请启用 JavaScript 查看候选套餐。当前没有开放支付，可前往企业服务页了解交付路径。	Enable JavaScript to view proposed plans. Payments are not available. Visit Enterprise to explore deployment paths.
讨论适合的方案	Discuss the right plan
关闭方案说明	Close plan details
收起	Collapse
0 / 20 / 60 / 200、40 / 20 均为沿用的版式占位数字，不是 Sage 有效报价。币种、计费周期、席位单位及积分规则确认后才会开放购买。	0 / 20 / 60 / 200 and 40 / 20 are layout placeholders, not valid Sage prices. Purchasing will open only after currency, billing periods, seat units and credit rules are confirmed.
任务需要更多计算，<br>按需补充积分。	Need more compute?<br>Add credits as required.
资源包只用于已授权任务的计算，不会扩大数据访问或店铺写入权限。	Credit packs fund compute for authorized tasks only. They do not expand data access or store write permissions.
查看资源包规则	View credit pack rules
积分使用说明	How credits work
剩余积分	Available credits
可用于新任务	Available for new tasks
预留积分	Reserved credits
确认任务后预留	Reserved after task confirmation
本次消耗	Credits used
按实际账本结算	Settled against the actual ledger
计费流程示意；当前未接入正式积分账本。	Illustrative billing flow. A production credit ledger is not connected.
资源包数量、单价、有效期、适用方案及退款规则尚未配置；当前不提供报价计算，不创建订单。注册或访问本页都不会追加积分。	Pack sizes, prices, validity, eligible plans and refund rules are not configured. No quotes or orders are created. Registration or visiting this page does not add credits.
把权益边界看清楚。	Understand what each plan covers.
以下为 Sage 权益讨论框架，具体分档与数量尚未确认。	This is a framework for discussing Sage plans. Tiers and quantities are not yet confirmed.
套餐权益对照，可横向滚动	Plan comparison; scroll horizontally
候选套餐权益对照，不构成正式服务承诺	Proposed plan comparison, not a service commitment
50 个 AI 岗位属于产品角色体系，不等于 50 个人类登录席位。购买方案不自动获得外部系统权限。	The 50 AI roles belong to the product role system; they are not 50 human login seats. A plan does not automatically grant external-system access.
你可能关心的问题。	Questions you may have.
积分如何消耗？	How are credits used?
计划流程是执行前展示预计及最高消耗，确认后预留积分，再按实际任务记录结算。预览示例不代表真实计价；积分数量、计算权重与有效期尚未确定。	The planned flow shows estimated and maximum usage before execution, reserves credits after confirmation, and settles against actual task records. Preview examples do not represent live pricing. Quantities, compute weights and validity are not yet defined.
失败或停止任务，如何结算？	How are failed or stopped tasks billed?
正式结算需要可验证的任务记录和积分账本。失败、部分完成、停止及退还规则仍待确认，当前不承诺统一全额扣减或全额退还。	Billing requires verifiable task records and a credit ledger. Rules for failures, partial completion, stopped tasks and refunds are not yet confirmed. No blanket full charge or full refund is promised.
注册后，成果能保留多久？	How long are deliverables retained after registration?
正式成果留存期限尚未确定。当前仅提供本地示例与当前浏览器会话状态，认证和长期保存尚未接入；注册不会追加免费积分。	Retention periods are not yet defined. The preview provides local examples and current browser-session state only. Authentication and long-term storage are not connected; registration does not add free credits.
团队订阅和 FDE 有什么不同？	How do team subscriptions and FDE differ?
团队方案讨论既有产品的组织协作与使用范围；FDE 围绕企业数据、系统和流程另行界定实施与持续服务。定制范围、费用与验收标准需独立确认。	Team plans cover collaboration and use of the existing product. FDE implementation and ongoing services are scoped separately around enterprise data, systems and workflows. Custom scope, fees and acceptance criteria require separate agreement.
选择方案后会自动继续原任务吗？	Will choosing a plan automatically resume my task?
不会。当前没有支付服务；返回原任务后，已有成果仍可查看。任何新增计算都需要重新确认范围与消耗。	No. Payments are not connected. Existing results remain viewable when you return to the task. Any new compute requires confirmation of scope and usage.
返回原任务	Return to the original task
查看方案不会追加积分或启动计算。	Viewing plans does not add credits or start compute.
返回原成果	Return to the original result
先判断一份成果是否有用。	First, see whether a deliverable is useful.
VOC 与 Shopify 有限范围示例	Limited-scope VOC and Shopify examples
查看完整示例成果	Review complete example deliverables
无需先注册	No registration required
围绕单个经营任务持续推进。	Keep a single business task moving forward.
候选：单任务分析与追问	Proposed: single-task analysis and follow-up
候选：成果保存与找回	Proposed: save and retrieve deliverables
候选：任务关联积分明细	Proposed: task-linked credit records
查看方案	View plan
把多个经营问题连成工作流。	Connect business questions into a workflow.
候选：多场景衔接	Proposed: connected workflows
候选：证据与成果版本	Proposed: evidence and deliverable versions
候选：更大的计算范围	Proposed: broader compute scope
让更复杂的业务任务有序展开。	Manage more complex business work.
候选：更高任务并发	Proposed: higher task concurrency
候选：持续经营分析	Proposed: ongoing business analysis
候选：更细的使用治理	Proposed: finer-grained usage governance
围绕共同目标，组织人类成员与 AI 岗位。	Bring people and AI roles together around shared goals.
候选：组织工作空间	Proposed: organizational workspaces
候选：成员权限与协作	Proposed: member permissions and collaboration
候选：共享计算预算与审计	Proposed: shared compute budgets and audit
讨论团队方案	Discuss a team plan
围绕企业数据、系统与流程，定义专项交付。	Define dedicated deliverables around enterprise data, systems and workflows.
候选：数据与系统接入评估	Proposed: data and systems integration assessment
候选：受控试点与交付验收	Proposed: controlled pilots and delivery acceptance
候选：持续服务范围	Proposed: ongoing service scope
讨论 FDE 落地	Discuss FDE deployment
体验'	Preview'
基础'	Basic'
专业'	Professional'
高级'	Advanced'
团队'	Team'
工作空间	Workspace
组织与项目边界待确认	Organization and project boundaries to be confirmed
人类席位	Human seats
登录人数、角色与协作范围待确认	User counts, roles and collaboration scope to be confirmed
积分'	Credits'
计算预算、共享与消耗规则待确认	Compute budgets, sharing and usage rules to be confirmed
产品范围	Product scope
场景、深度及实际开放能力待确认	Workflows, depth and available capabilities to be confirmed
数据连接	Data connections
连接数、接入类型与读写级别待确认	Connection counts, integration types and read/write levels to be confirmed
并发与任务限制	Concurrency and task limits
同时任务数与单任务上限待确认	Concurrent task counts and per-task limits to be confirmed
成果留存	Deliverable retention
保存期限、版本与导出范围待确认	Retention periods, versions and export scope to be confirmed
授权、证据与审计范围待确认	Authorization, evidence and audit scope to be confirmed
FDE 专项服务	Dedicated FDE services
实施、验收及持续服务独立确认	Implementation, acceptance and ongoing services agreed separately
金额待确认	Price to be confirmed
示例入口；正式体验积分待确认。	Example access; official trial credits to be confirmed.
权益讨论稿，不构成服务承诺。	Draft plan for discussion, not a service commitment.
权益维度	Plan dimension
VOC / Shopify 本地示例	Local VOC / Shopify examples
仅当前浏览器会话	Current browser session only
单独洽谈，不包含无限定制	Separately scoped; unlimited customization not included
权益讨论稿	Draft plan for discussion
当前未接通支付，没有创建订单或扣费。正式价格、积分和服务边界需要确认；你可以讨论需求，或返回原任务继续查看成果。	Payments are not connected. No order or charge was created. Final pricing, credits and service boundaries require confirmation. Discuss your needs or return to your task to review the results.
原任务	Original task
剩余积分与成果状态：返回任务查看。此页不改积分、不自动执行；任务页面会核对本会话记录。	Return to your task to check available credits and result status. This page does not change credits or execute tasks. The task page checks the current session record.
返回任务确认	Return to task confirmation
"""

CONTENT_COPY = r"""
咨询和演示	Contact sales
使用邮箱或手机号验证登录	Sign in with email or phone verification
管理账户与订阅	Manage your account and subscription
我的账户	My account
从专业岗位，到有序协作	From specialist roles to coordinated collaboration
让不同专业一起看清，	Different specialists look together
一项经营决策是否成立、是否值得投入。	at whether a business decision holds up and is worth the investment.
人与 AI 数字员工共同讨论业务方案，背景中的更多团队成员在不同工作位协作	People and AI digital employees discuss a business proposal, with more teams collaborating across the workspace
专业性，落实在判断的方法与标准里	Professional judgment starts with methods and standards
Agent、Skills 与 MCP 是实现手段。对业务而言，更重要的是它们支持什么判断、留下什么依据。	Agents, Skills and MCP are implementation tools. What matters to the business is the judgment they support and the evidence they preserve.
职责决定问题的问法	Responsibilities shape the questions
专业岗位不仅有角色名称，还要明确要解决的决策、允许使用的资料、必须检查的约束与交付标准。机会研究先问证据是否成立；商业判断再问成立后是否值得投入。	A specialist role needs more than a name: it defines the decision, permitted information, required constraint checks and deliverable standards. Opportunity research first tests the evidence; commercial judgment then asks whether the supported opportunity merits investment.
每个岗位的能力，都要在具体任务中接受验收，而不只靠一个角色名称。	Every role earns its place through acceptance on real tasks, not through a title alone.
方法可复用，结果才稳定	Reusable methods, reliable results
Skills 将可复用的分析步骤、判断规则和成果要求交给岗位。VOC 研究在归类情绪之外，还会核对样本、需求频次、现有替代方案与反证；经营分析在增长率之外，还会核对口径与约束。	Skills give roles reusable analytical steps, judgment rules and output requirements. VOC research checks samples, demand frequency, alternatives and contrary evidence, not just sentiment. Business analysis checks definitions and constraints, not just growth rates.
每套方法都有版本、适用条件和测试样本，改进要在相同样本上验证。	Every method has a version, conditions of use and test samples, and each improvement is verified on the same samples.
先理解这家企业，再讨论行业经验	Understand the company before applying industry knowledge
品牌定位、目标市场、渠道、商品结构、资金约束与历史决策共同构成业务上下文。通用行业知识无法替代这些条件；同一建议，对不同品牌可能有相反的结果。	Positioning, markets, channels, product mix, financial constraints and prior decisions form the business context. General industry knowledge cannot replace these conditions; the same recommendation may have opposite effects for different brands.
共享上下文要保留资料来源、时间和权限，并把事实、推断与缺失信息分开，避免把过期经验当成当前事实。	Shared context preserves sources, dates and permissions, separating facts, inferences and missing information so outdated experience is not mistaken for current evidence.
工具提供依据，权限另行授予	Tools provide evidence; authority is granted separately
MCP 用于规范工具与数据连接。查询记录、执行计算、检索资料，让判断能够接触可核对的业务依据，而不是仅依赖模型记忆。	MCP standardizes tool and data connections. Record queries, calculations and retrieval ground judgments in checkable business evidence rather than model memory alone.
数据准确性、访问权限、执行授权与真实结果分别确认；改价、采购或发布，都需要你单独授权。	Data accuracy, access, execution permission and actual results are each confirmed separately; price changes, purchases and publishing each need your explicit authorization.
交接的是可使用的成果	Handoff work that others can use
每次交接都写明下一岗位需要的信息：证据来自哪里，覆盖什么范围，哪些假设未验证，什么条件下才能继续决策。	Every handoff tells the next role what it needs: where the evidence comes from, what it covers, which assumptions remain untested and when the decision can proceed.
交接标准决定成果能否被复用。清晰的来源、约束与未决问题，比更多聊天记录更重要。	Handoff standards determine reusability. Clear sources, constraints and unresolved questions matter more than a longer chat history.
复核需要不同的检查职责	Review needs a distinct checking responsibility
复核岗位承担独立的检查职责：核对来源、计算、遗漏条件、反例和授权范围，并可以退回成果或要求补证。	Reviewers carry their own checking duties: they verify sources, calculations, missing conditions, counterexamples and authorization, and can return work or request more evidence.
重要结论还会结合外部证据、确定性校验和人工判断共同确认。	Important conclusions are also confirmed with external evidence, deterministic checks and human judgment.
建议与执行，分开授权	Advice and execution are authorized separately
提出方案、批准方案、执行动作和确认完成，分别承担不同责任。涉及资金、公开发布或外部系统变更时，应明确负责人、预算和可撤回条件。	Proposing, approving, executing and confirming completion have distinct responsibilities. Financial actions, publishing and external system changes require an owner, budget and revocation conditions.
AI 提出建议，企业做出授权；经营目标是否实现，以真实的业务结果为准。	AI proposes, the business authorizes, and real business results show whether a goal was met.
专业能力必须能被反复检验	Expertise must withstand repeated evaluation
任务验收应覆盖事实正确性、计算口径、证据充分性、约束遵守与交接可用性。版本变化后，在相同任务上重新比较，用持续的结果说明稳定性。	Acceptance checks factual accuracy, calculation definitions, sufficient evidence, constraints and usable handoffs. After each version change, the same tasks are compared again so reliability rests on sustained results.
评估结果用于持续改进方法，让每一次升级都有据可查。	Evaluation drives continuous method improvement, so every upgrade is backed by evidence.
让每个判断	Every judgment
经得起不同专业的追问	stands up to cross-disciplinary scrutiny
需要协作的，是相互影响的判断	Collaborate where judgments influence one another
当需求证据、产品可行性、利润条件与进入风险相互牵制时，分专业研究能保持各自的检查深度。汇总时不应抹平分歧，而应指出结论依赖哪些条件、缺什么证据、由谁确认。	When demand evidence, product feasibility, profitability and entry risks constrain one another, specialist research maintains depth. Synthesis should preserve disagreement, identify conditions and evidence gaps, and name the person who must confirm them.
岗位按问题组织，不是让全部员工同时运行。研究可以并行，依赖同一结论的工作则需要明确接收条件。	Organize roles around the question, not run every employee at once. Research may proceed in parallel; dependent work needs explicit acceptance conditions.
不需要团队的，保持简单	Keep simple work simple
明确的字段校验、计算、单次检索或短文案任务，可以用规则、工具或单个岗位完成。只有增加协作能够改善覆盖范围、复核质量或交接可靠性时，才值得承担额外耗时与 Sage Credits 消耗。	Field validation, calculations, a single retrieval or short copy may need only a rule, tool or one role. Extra time and Sage Credits are worthwhile only when collaboration improves coverage, review quality or handoff reliability.
Sage 按任务组建团队，用最合适的岗位组合完成工作。	Sage builds each team around the task, with the combination of roles that fits it best.
如何判断 AI 团队真的帮上了忙	How to judge whether an AI team helped
好的成果，能直接支持下一项真实决策。	Good work directly supports the next real decision.
依据可核对	Checkable evidence
关键结论能找到来源、时间、计算口径与适用范围；不能确认的信息明确保留。	Key conclusions identify sources, time, calculation definitions and applicability. Unconfirmed information remains explicitly unresolved.
取舍说得清	Clear trade-offs
不只提出一个建议，也说明备选方案、约束条件、潜在影响与尚未解决的分歧。	Explain alternatives, constraints, potential effects and unresolved disagreements, not just one recommendation.
成果能接手	Usable handoffs
下一位负责人知道需要验证什么、谁来确认、接收什么成果，而不需要重新研究全部背景。	The next owner knows what to validate, who confirms it and what to receive without researching the whole background again.
边界不混淆	Distinct boundaries
分析完成、方案批准、执行完成与经营改善，分别有证据可查。	Analysis, approval, execution and business improvement each have their own evidence.
组织有分工，职责有依据	Defined roles, grounded responsibilities
53 个数字员工的组织设计，包含 3 个管理职能与 50 个专业岗位。	The design includes 53 digital employees: 3 management functions and 50 specialist roles.
岗位配置与协作范围，随具体经营问题确定。	Role combinations and the scope of collaboration depend on the business question.
各岗位的开放范围以 Sage App 正式版本为准。	Which roles are available follows the released Sage app.
管理职能	Management functions
首席执行官 CEO	Chief Executive Officer · CEO
天时	Tianshi
地利	Dili
人和	Renhe
经营方向与资源统筹	Business direction and resource coordination
市场判断与增长策略	Market judgment and growth strategy
组织协同与责任边界	Organizational coordination and responsibility
50 个专业岗位	50 specialist roles
请启用 JavaScript 查看全部数字员工，或阅读下方岗位职责说明。	Enable JavaScript to view the full directory, or consult the documentation on role responsibilities.
从一个值得认真判断的问题开始	Start with a question worth careful judgment
查看体验入口	Explore the experience
了解企业服务 →	Explore enterprise services →
先明确需要做什么决策，再确定需要哪些专业与依据。	Define the decision first, then the expertise and evidence it requires.
数字员工目录暂未加载，请刷新重试。	The digital employee directory could not be loaded. Refresh to retry.
让 AI 读懂你的业务，而不只是一个工具	Let AI understand your business, not just act as a tool
从标准 Sage 开始。	Start with standard Sage.
把企业特有的数据、知识、流程与系统，转化为可交付的能力。	Turn company-specific data, knowledge, processes and systems into deliverable capabilities.
01 / 企业依据	01 / Business evidence
02 / 智能协作	02 / Intelligent collaboration
03 / 授权与交付	03 / Authorization and delivery
企业实施结构示意	Illustrative enterprise implementation structure
业务系统与数据	Business systems and data
打通企业现有系统与多源数据	Connect existing systems and multiple data sources
订单 · 财务 · 供应链	Orders · Finance · Supply chain
客户 · 商机 · 服务	Customers · Opportunities · Service
组织 · 人员 · 绩效	Organization · People · Performance
其他系统	Other systems
业务数据	Business data
文档资料	Documents
报表记录	Reports
企业知识	Enterprise knowledge
沉淀企业的核心业务资产	Build reusable core business assets
业务规则	Business rules
制度规范	Policies
决策规则	Decision rules
合规要求	Compliance requirements
指标口径	Metric definitions
业务指标定义	Business metric definitions
统计口径	Reporting definitions
计算逻辑	Calculation logic
流程约束	Process constraints
业务流程	Business processes
审批规则	Approval rules
角色与权限	Roles and permissions
人工授权	Human authorization
复核	Review
数据采集与治理	Data collection and governance
企业知识与知识图谱	Enterprise knowledge and knowledge graphs
数据	Data
知识	Knowledge
场景	Scenarios
系统	Systems
结果	Results
明确目标、范围	Define objectives, scope
人工审批	Human approval
关键决策，始终由人把关	People retain control of key decisions
审批意见示意，非操作按钮	Illustrative approval decision, not interactive controls
审批意见	Approval decision
驳回	Reject
通过	Approve
验证与交付	Verification and delivery
生成结果并回写到业务系统	Produce results and write back to business systems
业务执行结果	Execution results
相关文档与过程记录	Documents and process records
执行结果与数据指标	Results and data metrics
系统回写	System write-back
更新企业业务系统	Update business systems
标准产品与企业实施的关系	Standard product and enterprise implementation
01 / 标准产品	01 / Standard product
02 / 企业实施	02 / Enterprise implementation
复用共同能力	Reuse shared capabilities
经营场景 · 专业岗位 · 协作与授权	Business scenarios · Specialist roles · Collaboration and authorization
经营目标	Business goal
明确问题与指标	Define questions and metrics
方案	Proposal
基于 Sage 能力	Built on Sage capabilities
生成可行动方案	Propose actionable plans
关键决策由人把关	Human control of key decisions
结果核验与应用	Verify and apply outcomes
双方合作	Joint work
交付成果：	Deliverables:
交付成果	Deliverables
适配企业差异	Adapt to company differences
接入企业数据，统一指标口径	Connect company data and align metrics
沉淀业务知识与关键业务关系	Capture knowledge and key business relationships
适配业务流程与审批规则，确保落地	Adapt workflows and approvals for implementation
对接现有系统，先评估只读集成	Connect existing systems, assessing read-only integration first
每一项定制，都对应一份明确的成果	Every customization has a defined deliverable
基于你的业务需求，从数据、知识、场景到系统，交付可落地的成果。	Deliver usable outcomes across data, knowledge, scenarios and systems, based on your business needs.
打通经授权的多源数据，建立统一的数据标准与字段体系，形成可复用的企业数据资产。	Connect authorized sources, align standards and fields, and build reusable company data assets.
数据清单、指标字典与质量报告	Data inventory, metric dictionary and quality reports
梳理企业的业务知识与规则，构建可被 AI 理解和调用的知识库。知识图谱按实际需求评估范围。	Organize business knowledge and rules into a knowledge base AI can reference. Assess knowledge-graph scope against actual needs.
企业知识库、引用规则与关系模型	Knowledge base, citation rules and relationship model
业务场景与数字员工定制	Scenario and digital employee customization
围绕具体业务场景，设计人机协同的工作流程与数字员工，嵌入企业的实际流程与审批规则。	Design human–AI workflows and roles around specific scenarios, integrated with actual processes and approvals.
岗位分工、业务规则与成果模板	Role responsibilities, business rules and deliverable templates
产品与系统集成	Product and system integration
通过标准接口或定制开发，连接你的既有系统，在权限控制下完成数据读取与业务操作；写入另行授权。	Connect existing systems through standard interfaces or custom development. Control access and business operations with permissions; writes require separate authorization.
业务工作台、接口与验证记录	Business workspace, interfaces and verification records
从一项问题开始，逐步扩展	Start with one problem, then expand
在合适的范围内快速验证，逐步扩展到更多场景。	Validate within an appropriate scope, then extend to more scenarios.
联合实施阶段	Joint implementation phases
问题诊断	Problem diagnosis
明确目标与范围	Define goals and scope
数据准备	Data preparation
打通与整理数据	Connect and organize data
联合设计	Joint design
设计方案与评估	Design and evaluate
受控试点	Controlled pilot
小范围验证效果	Validate within limited scope
联合验收	Joint acceptance
确认成果与推广	Confirm outcomes before expansion
持续运行	Ongoing operation
迭代优化与扩展	Iterate and extend
阶段成果	Stage deliverables
进入下一阶段	Next-stage conditions
一起明确要支持的经营决策、当前做法与业务约束，确定目标、负责人及本次不包含的范围。	Define the decision to support, current practices and constraints together. Agree on objectives, ownership and exclusions.
问题说明、现状流程与基线指标	Problem statement, current workflow and baseline metrics
业务负责人确认问题、目标与范围；资料不足时先补充，不直接开始实施。	The business owner confirms the problem, goals and scope. Gather missing information before implementation.
核对合法授权、字段口径、数据质量与现有系统的访问条件，识别关键缺口及撤权路径。	Verify lawful authorization, field definitions, quality and system access. Identify critical gaps and revocation paths.
数据就绪清单、字段映射与风险说明	Data-readiness checklist, field mappings and risks
核心依据可获得，权限与口径有负责人确认；无法补齐时缩小范围或停止。	Core evidence is available and owners confirm permissions and definitions. Reduce scope or stop if gaps cannot be resolved.
用历史任务共同设计专业分工、成果格式、业务规则与人工确认点，先验证正常与边界情况。	Use historical tasks to jointly design roles, output formats, rules and human checkpoints. Validate normal and boundary cases first.
场景规格、样例成果与评测用例	Scenario specifications, sample deliverables and evaluation cases
业务负责人认可成果格式；缺失、冲突与异常用例具有明确处理路径。	The owner accepts deliverable formats. Missing, conflicting and exceptional inputs have explicit handling paths.
在限定范围内进行只读或影子运行；必要的有限动作逐项批准，记录错误、接管、成本与结果差异。	Run read-only or shadow work within a limited scope. Approve any necessary limited actions individually and record errors, takeovers, costs and outcome differences.
试点记录、问题清单与效果评估	Pilot records, issues and outcome evaluation
满足双方约定标准；关键风险消除或明确接受。试点通过不自动扩大授权。	Meet agreed criteria and eliminate or explicitly accept key risks. Pilot acceptance does not expand authorization automatically.
核验真实成果、权限、监测与异常升级，测试撤权、重复动作和失败处理，并交接运行责任。	Verify actual deliverables, permissions, monitoring and escalation. Test revocation, repeat actions and failure handling, then transfer operational responsibility.
验收报告、运行手册与移交清单	Acceptance report, operating guide and handover checklist
约定用例与接管路径通过核验，负责人签收；技术验收与经营效果分开确认。	Verify agreed cases and takeover paths with owner sign-off. Confirm technical acceptance separately from business impact.
按约定范围复查效果、版本、数据变化与费用，把验证有效的方法沉淀为可维护的资产。	Review outcomes, versions, data changes and costs within the agreed scope. Preserve validated methods as maintainable assets.
版本记录、回归用例与维护说明	Version records, regression cases and maintenance guidance
新增范围先确认预算、责任与再验收；客户专有知识不跨企业复用。	New scope needs budget, responsibility and renewed acceptance first. Customer-specific knowledge is not reused across companies.
示例场景	Illustrative scenario
补货与履约	Replenishment and fulfillment
把需求、交期与资金约束，	Bring demand, lead time and funding constraints
放进同一份候选计划。	into one candidate plan.
让正确的商品，在合适的时间，到达合适的市场。	Get the right products to the right markets at the right time.
场景规格	Scenario specification
与业务规则	and business rules
候选计划	Candidate plans
生成多套补货建议	Propose replenishment alternatives
审批记录	Approval records
人工审核与调整	Human review and adjustment
待审批	Awaiting approval
验收清单	Acceptance checklist
验证结果与推广条件	Verify outcomes and expansion criteria
选择适合你当前阶段的合作方式	Choose the right way to work together
标准 Sage 产品	Standard Sage product
专项实施与定制	Dedicated implementation and customization
基于你的业务需求、数据、知识与场景，	Based on your needs, data, knowledge and scenarios,
按范围交付，稳步推进。	delivered within agreed scope, step by step.
文档目录	Documentation contents
搜索文档	Search documentation
placeholder="搜索"	placeholder="Search"
搜索标题或正文	Search titles or content
清空搜索	Clear search
清空	Clear
章节	Chapters
正在加载产品文档…	Loading documentation…
请启用 JavaScript 查看章节。你也可以访问	Enable JavaScript to browse chapters. You can also visit
请启用 JavaScript 使用搜索和文章导航。完整正文可在上方展开阅读。	Enable JavaScript for search and article navigation. Complete articles remain readable in the expandable sections above.
</a>或<a	</a> or <a
有疑问？请先查阅帮助与平台规则。	Have a question? Start with help and platform rules.
阅读常见问题	Read common questions
本页内容	On this page
产品文档	Documentation
具体开放能力以产品内说明为准	Available capabilities follow product disclosures
企业合作	Enterprise services
订阅方案	Subscription plans
AI 团队	AI team
企业服务	Enterprise services
文档	Docs
主导航	Main navigation
个人设置导航	Personal settings navigation
正在读取账户资料…	Loading account data…
菜单	Menu
跳至内容	Skip to content
Sage 首页	Sage home
切换到英文版	Switch language
"""

STORE_COPY = r"""跳至内容	Skip to content
打开导航菜单	Open navigation menu
主导航	Main navigation
>产品</a>	>Product</a>
AI 团队	AI team
企业服务	Enterprise
>价格</a>	>Pricing</a>
>文档</a>	>Docs</a>
>登录</a>	>Sign in</a>
>下载</a>	>Download</a>
Sage · 你的出海 AI 团队	Sage · Your AI team for global commerce
深圳主体 · 人民币计价 · Sage Credits	Shenzhen company · CNY pricing · Sage Credits
按结果付费的出海工作流	Pay-per-outcome commerce workflows
复制一句提示词	Copy a one-line prompt
全部工作流	All workflows
<span aria-disabled="true">按场景</span>	<span aria-disabled="true">By scenario</span>
<span aria-disabled="true">开发者接入</span>	<span aria-disabled="true">For developers</span>
搜索工作流，例如“主图审核”	Search workflows, e.g. “main image review”
搜索工作流	Search workflows
场景：	Scenario: 
全部场景	All
计价：	Pricing: 
状态：	Status: 
>全部</option>	>All</option>
按交付物	Per deliverable
>筹备中</option>	>In preparation</option>
>已上架</option>	>Listed</option>
按场景筛选	Filter by scenario
按来源筛选	Filter by source
按计价方式筛选	Filter by pricing
按状态筛选	Filter by status
共 5 条 · 0 条已上架	5 workflows · 0 listed
没有匹配的工作流，换个条件试试。	No workflows match these filters. Try another one.
工业级内容审核	Industrial-grade content review
商品分镜	Product storyboard
外部数据采集	External data collection
广告诊断	Ad diagnosis
爆款复刻	Viral video remake
<span class="store-chip is-prep">筹备中</span>	<span class="store-chip is-prep">In preparation</span>
<span class="store-chip">可登记需求</span>	<span class="store-chip">Register interest</span>
<small>占位价</small>	<small>Placeholder price</small>
新市场进入与上架 · 商品上新	Market entry & listing · New launches
内容与社媒 · 社媒与广告素材	Content & social · Social and ad creatives
新品机会与老品改良 · 证据收集与监测	Product opportunities · Evidence and monitoring
存量增长与促销 · 广告投放监控与复盘	Growth & promotions · Ad monitoring and review
Sage Store 与 Sage 共用 credits	Sage Store and Sage share credits
1 credit = 0.1 元。订阅和 credits 包都在 Sage 价格页购买。	1 credit = CNY 0.1. Subscriptions and credit packs are sold on the Sage pricing page.
查看价格	View pricing
页面价格为占位价，内部测试完成后、对外开放前定正式价格。筹备中的工作流只展示，可以登记需求。	Prices on this page are placeholders. Final prices are set after internal testing and before public launch. Workflows in preparation are shown only; you can register interest.
按设计规范和合规规则审核商品图：测安全距离，逐项判断法务合规、措辞、平台规则、设计常识是否符合	Review product images against design specs and compliance rules: measure safety distances and check legal, wording, platform and design rules item by item
只给商品资料和卖点，交付一整套商品视频素材：故事板与参考画面、产品六视图、15 秒视频	From product details and selling points only, deliver a full video kit: storyboard with reference frames, six product views and a 15s video
按你给的来源和条件采集电商平台与社媒的公开数据，交付结构化数据集，每条带出处	Collect public e-commerce and social data from the sources and filters you set, delivered as a structured dataset with a source for every row
读取 Meta、TikTok 广告报表，按广告域知识库的诊断方法找出问题，给出调整建议	Read Meta and TikTok ad reports, find issues with the diagnosis methods in the ad knowledge base and suggest adjustments
给一条爆款视频链接和自己的商品资料，按原视频结构复刻一条自己商品的投放视频	Give a viral video link and your product details; get an ad video for your product that follows the original structure
10 credits / 图（占位价）	10 credits / image (placeholder price)
300 credits / 套（占位价）	300 credits / set (placeholder price)
1 credit / 条（占位价）	1 credit / record (placeholder price)
200 credits / 份（占位价）	200 credits / report (placeholder price)
300 credits / 条视频（占位价）	300 credits / video (placeholder price)
10 credits / 图	10 credits / image
300 credits / 套	300 credits / set
1 credit / 条	1 credit / record
200 credits / 份	200 credits / report
300 credits / 条视频	300 credits / video
/ 图 · 占位价	/ image · placeholder price
/ 套 · 占位价	/ set · placeholder price
/ 条 · 占位价	/ record · placeholder price
/ 份 · 占位价	/ report · placeholder price
/ 条视频 · 占位价	/ video · placeholder price
筹备中：	In preparation: 
暂不能试用或报价。可以先登记需求，上架时通知你。	you can't try it or get a quote yet. Register interest and we'll let you know when it's listed.
筹备中，暂不能试用、报价或接入 AI 工具。	In preparation: no trial, quotes or AI tool connection yet.
登记需求后，上架时通知你。	Register interest and we'll let you know when it's listed.
结果单位与价格	Outcome unit and price
结果单位	Outcome unit
每次消耗	Cost per run
计价类型	Pricing type
需要你提供	What you provide
交付物	Deliverables
结果定义	Outcome definition
相关工作流	Related workflow
不做什么	What it doesn't do
来源	Source
算一次	One run
不收费	Not charged
怎么申诉	How to appeal
交付后 3 天内在结果页申诉，2 个工作日内答复	Appeal on the result page within 3 days of delivery; we reply within 2 business days
上架时通知我	Notify me when it's listed
发短信到你绑定的手机号；没绑的发到注册邮箱。	By text to your bound phone, or by email to your sign-up address if no phone is bound.
你已关闭“产品动态”，上架时不会通知你。	You've turned off "Product updates", so we can't notify you when it's listed. 
去个人设置打开	Turn it on in Settings
登记需求	Register interest
未登录时先登录，登录后回到这一页完成登记。	If you're not signed in, sign in first and you'll come back here to finish.
社媒与广告素材	Social and ad creatives
<span>商品上新</span>	<span>New launches</span>
<span>证据收集与监测</span>	<span>Evidence and monitoring</span>
<span>广告投放监控与复盘</span>	<span>Ad monitoring and review</span>
给一条营销平台上的爆款视频链接和自己的商品资料，按原视频的结构，复刻一条自己商品的投放视频。	Give a viral video link from a marketing platform and your product details; get an ad video for your product that follows the original video's structure.
<dd>每条视频</dd>	<dd>One video</dd>
参考视频链接：你对它有使用权，或只借鉴结构	A reference video link: you have the right to use it, or you only borrow its structure
商品图片和资料、主卖点	Product images, details and main selling points
投放平台、语言	Ad platform and language
复刻场景（选一个）：商品直拍、品牌宣传片、网红二创、实拍素材生成、品牌 VLOG	Remake scenario (pick one): product shots, brand film, influencer remix, live-action footage, brand vlog
付款前会先检查链接能否打开、时长是否在支持范围内。	Before you pay, we check that the link opens and that its length is within the supported range.
一条按参考视频结构、画面全部重做的视频（MP4，默认 9:16），附故事板与结构说明。样例在开放试用时提供。	One video that follows the reference video's structure with every frame remade (MP4, 9:16 by default), plus a storyboard and structure notes. A sample comes with the trial.
一条复刻好的视频	One remade video
参考链接打不开或时长超出范围被退回；视频无法播放或时长不符	The reference link won't open or its length is out of range, so it's returned; or the video won't play or its length is wrong
使用权	Usage rights
你确认对参考视频有使用权，或只借鉴结构；画面全部重做	You confirm you may use the reference video, or you only borrow its structure; every frame is remade
不搬运、不剪辑原视频素材。	It doesn't copy or cut footage from the original video.
<span>商品分镜 · 筹备中</span>	<span>Product storyboard · In preparation</span>
查看商品分镜	View Product storyboard
与爆款复刻共用一个视频引擎	Shares one video engine with Viral video remake
<dd>每套</dd>	<dd>One set</dd>
可选：品牌调性指南、禁用宣称词表（没有品牌指南时，按目标投放平台的通用风格生成）	Optional: brand tone guidelines and a banned-claims list (without brand guidelines, the ad platform's general style is used)
一整套，三类：故事板 PDF（附每帧画面）与参考画面、产品六视图、15 秒视频（MP4，默认 9:16）。样例在上架时提供。	One set with three parts: a storyboard PDF (with every frame) and reference frames, six product views and a 15-second video (MP4, 9:16 by default). A sample is provided at launch.
一整套素材：故事板与参考画面、产品六视图、15 秒视频	One full kit: a storyboard with reference frames, six product views and a 15-second video
商品资料不足被退回；关键帧少于该场景最少数；视频无法播放或时长不符；整套缺任一类交付物	Returned because product materials are insufficient; fewer key frames than the scenario minimum; the video won't play or its length is wrong; or any part of the set is missing
只卖整套	Full set only
只卖整套一档，不拆“仅分镜”档	Sold as one full set only; there is no storyboard-only tier
<span>爆款复刻 · 筹备中</span>	<span>Viral video remake · In preparation</span>
给一条爆款视频链接和自己的商品资料，按原视频结构复刻一条自己商品的投放视频。	Give a viral video link and your product details; get an ad video for your product that follows the original structure.
查看爆款复刻	View Viral video remake
与商品分镜共用一个视频引擎	Shares one video engine with Product storyboard
不做实拍；不做超过 15 秒的视频。	It doesn't shoot live-action footage and doesn't make videos longer than 15 seconds.
按设计规范和合规规则审核商品或场景图片：测量物体之间的安全距离，并对法务合规、措辞、平台规则、设计常识逐项给出是否符合。	Reviews product and scene images against design specs and compliance rules: measures safety distances between objects and gives a pass or fail for each legal, wording, platform and design rule.
<dd>每张图一份审核报告</dd>	<dd>One review report per image</dd>
一组图片，最多 20 张；png、jpg、webp，单张小于 20 MB	A set of images, up to 20; png, jpg or webp, each under 20 MB
品类（选一个）：吸奶器、婴幼儿、家纺、家居、喂养、服纺、护肤、孕产、快消	Category (pick one): breast pumps, baby products, home textiles, home goods, feeding, apparel, skincare, maternity or FMCG
审核规范：平台通用规范（暂不支持上传自己的规范）	Review standard: the platform's general standard (uploading your own isn't supported yet)
缺少品类时，运行前会先问你。	If the category is missing, you'll be asked before the run starts.
每张图一份审核报告：只列出不符合和无法判断的条目，写明类别、依据说明和问题位置（文字问题引用原文，画面问题在图上标出），底部写明本次覆盖范围；一批图另附一份汇总表（CSV）。样例在上架时提供。	One review report per image: it lists only the Fail and Undetermined items, each with its category, basis and location (text issues quote the original wording; image issues are marked on the picture), and ends with what this review covered. Each batch also gets a summary sheet (CSV). A sample is provided at launch.
一张图的审核报告	The review report for one image
图片无法读取、格式不支持或超过 20 MB；图里没有可审核的内容；这张图没能完整审核	The image can't be read, its format isn't supported or it's over 20 MB; the image has nothing to review; or the image couldn't be fully reviewed
审核规范	Review standard
按平台通用规范审核；暂不支持上传自己的规范	Reviewed against the platform's general standard; uploading your own isn't supported yet
运行前先报价；交付合格才扣 credits，	Every run is quoted first; credits are charged only for qualified results, 
交付后 3 天内可申诉。	and you can appeal within 3 days of delivery.
首次免费试用	First free trial
5 张图	5 images
登录后试用	Sign in to try
接入其他 AI 工具	Connect another AI tool
复制一句话，粘贴到 ChatGPT、Claude、扣子等 AI 工具	Copy one sentence and paste it into ChatGPT, Claude, Coze or another AI tool
不修改图片；本期不识别材质；合规结论只依据平台规则库，不构成法律意见。	It doesn't edit images and doesn't recognize materials yet. Compliance results rely only on the platform rule base and are not legal advice.
按你给的来源和条件，采集电商平台和社媒的公开数据，交付结构化数据集，每条记录都带出处。	Give the sources and filters; get public e-commerce and social data as a structured dataset with a source for every record.
<dd>每条有效记录</dd>	<dd>One valid record</dd>
来源平台（首批：TikTok、Instagram、Reddit、Amazon、YouTube）	Source platform (first release: TikTok, Instagram, Reddit, Amazon, YouTube)
关键词、店铺、商品链接或账号	Keywords, a shop, a product link or an account
时间范围、需要的字段、最多条数	Time range, the fields you need and the maximum number of records
数据集（表格或 JSON），每条记录带原文出处和采集时间；附采集说明（有效、重复、缺失条数）。样例在上架时提供。	A dataset (table or JSON) with the original source and collection time for every record, plus collection notes (valid, duplicate and missing counts). A sample is provided at launch.
一条有效记录：去重、关键字段齐全、出处可追溯	One valid record: deduplicated, with complete key fields and a traceable source
重复记录；缺关键字段的记录；0 条有效记录的运行	Duplicate records; records missing key fields; or a run with 0 valid records
不收基础费	No base fee
只按有效记录计费，不收基础费	Only valid records are charged; there is no base fee
不采集需要登录才能看到的数据；不采集个人隐私信息。	It doesn't collect data that requires sign-in to see, or personal private information.
读取你的广告报表，按广告域知识库的诊断方法找出问题，并给出调整建议。	Reads your ad reports, finds issues with the diagnosis methods in the ad knowledge base and suggests adjustments.
<dd>每份诊断报告</dd>	<dd>One diagnosis report</dd>
广告报表导出文件（一期：Meta、TikTok；Amazon 后开）	Exported ad report files (first release: Meta and TikTok; Amazon comes later)
店铺和品类	Your shop and category
诊断周期、目标（例如 ROAS 或 CPA）	Diagnosis period and target (for example ROAS or CPA)
一份诊断报告：按影响排序的问题清单、每个问题的依据、调整建议与预计影响；附可执行的调整清单（只读，不直接改）。样例在上架时提供。	One diagnosis report: issues sorted by impact, the basis for each issue, suggested adjustments and expected impact, plus an actionable adjustment list (read-only; nothing is changed for you). A sample is provided at launch.
一份诊断报告（一个广告账户、一个周期）	One diagnosis report (one ad account, one period)
报表缺必需字段被退回；报告里没有任何有数据依据的问题	The report file is returned for missing required fields; or the report contains no issue backed by data
只读建议	Read-only advice
调整清单只读，不直接改你的出价和预算	The adjustment list is read-only; it doesn't change your bids or budgets
不直接改出价和预算。	It doesn't change bids or budgets directly.
设备码授权 · Sage Store	Device authorization · Sage Store
授权 AI 工具使用 Sage Store	Authorize an AI tool to use Sage Store
链接已带上码，只需核对。	The link already filled in the code; just check it.
正在读取授权信息…	Loading authorization…
请启用 JavaScript 后完成授权。	Enable JavaScript to finish authorizing.
网页运行	Run on the web
正在读取…	Loading…
请启用 JavaScript 后使用网页运行。	Enable JavaScript to run it on the web.
确认超出单次上限的费用	Confirm a charge over the per-run limit
确认一笔超出单次上限的费用	Confirm a charge over the per-run limit
正在读取报价…	Loading the quote…
请启用 JavaScript 后确认。	Enable JavaScript to confirm.
"""

def translate_store(text):
    """Store pages use their own reviewed pairs so store keys can never alter other pages."""
    pairs = dict(line.split('\t', 1) for line in STORE_COPY.strip().splitlines())
    pattern = re.compile('|'.join(re.escape(k) for k in sorted(pairs, key=len, reverse=True)))
    return pattern.sub(lambda match: pairs[match.group()], text).replace('。', '.').replace('，', ', ').replace('、', ', ').replace('：', ': ')

def write_store_page(destination, name, html):
    """Store pages carry the shared site header; English is generated and verified here."""
    (destination / (name + '.html')).write_text(html, encoding='utf-8')
    en = english_links(translate_store(html)).replace('lang="zh-CN"', 'lang="en"')
    en = re.sub(r'(?<![\w-])store(?:-[a-z]+)*(?<!-en)\.html', lambda match: match.group()[:-5] + '-en.html', en)
    # Fail closed rather than publish mixed-language content; the language link is swapped after the check.
    untranslated = re.findall(r'[\u4e00-\u9fff]+', en)
    if untranslated:
        raise ValueError(f'{name}: English content remains untranslated: {sorted(set(untranslated))}')
    en = en.replace(f'href="{name}-en.html" lang="en">English', f'href="{name}.html" lang="zh-CN">中文')
    (destination / (name + '-en.html')).write_text(en, encoding='utf-8')
def translate(text):
    pairs = dict(line.split('\t', 1) for line in COPY.strip().splitlines())
    pairs.update(line.split('\t', 1) for line in CONTENT_COPY.strip().splitlines())
    extra = Path(__file__).with_name('english-experience.json')
    if extra.exists():
        pairs.update(json.loads(extra.read_text(encoding='utf-8')))
    pattern = re.compile('|'.join(re.escape(k) for k in sorted(pairs, key=len, reverse=True)))
    return pattern.sub(lambda match: pairs[match.group()], text).replace('。', '.').replace('，', ', ').replace('、', ', ').replace('：', ': ')

def english_links(text):
    return re.sub(r'(?<![\w-])(index|team|enterprise|pricing|checkout|billing|docs|download|trial|auth|profile|notifications|privacy|terms)\.html', r'\1-en.html', text)

def language_dropdown(html, page, english=False):
    label = 'Select language' if english else '选择语言'
    control = f'''<div class="sage-language"><button class="sage-language-toggle" type="button" aria-label="{label}" aria-expanded="false" aria-controls="sage-language-menu"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><circle cx="12" cy="12" r="9"/><ellipse cx="12" cy="12" rx="4" ry="9"/><path d="M3 12h18"/></svg></button><ul class="sage-language-menu" id="sage-language-menu" aria-label="{label}" hidden><li><a href="{page}-en.html" lang="en" hreflang="en" {'aria-current="true"' if english else ''}>English</a></li><li><a href="{page}.html" lang="zh-CN" hreflang="zh-CN" {'' if english else 'aria-current="true"'}>中文</a></li></ul></div>'''
    html, count = re.subn(r'<button\b[^>]*id="language-status-button"[^>]*>.*?</button>|<a\b[^>]*class="page-language"[^>]*>.*?</a>', lambda _: control, html, count=1)
    if count != 1:
        raise ValueError(f'Missing language control: {page}')
    fragment = Path(__file__).with_name('language-switch.html').read_text(encoding='utf-8')
    return html.replace('</body>', fragment + '</body>')

def english_homepage(html):
    html = translate(html)
    html = html.replace('lang="zh-CN"', 'lang="en"')
    html = english_links(html)
    # English copy expands naturally; preserve the approved composition without clipping.
    css = '''html[lang="en"] .v1 #hero-title{font-size:clamp(32px,3.1vw,52px);line-height:1.15;white-space:normal;max-width:100%;overflow-wrap:normal}
html[lang="en"] .v1 #hero-title .hero-team-emphasis{font-size:1.08em;white-space:normal;display:inline}
html[lang="en"] .hero-body{max-width:560px;line-height:1.65}
html[lang="en"] .reference-goal span{white-space:normal}
html[lang="en"] .relay-person strong{font-size:12px}
html[lang="en"] .relay-person>span{font-size:12px;line-height:1.45;overflow-wrap:anywhere}
html[lang="en"] .orbit-text b{font-size:12px}
html[lang="en"] .nav-links{gap:22px}
html[lang="en"] .nav-tools{gap:22px}
@media(max-width:760px){html[lang="en"] .v1 #hero-title{font-size:35px}html[lang="en"] .v1 #hero-title .hero-team-emphasis{font-size:1em}}
'''
    return html.replace('</style>', css + '</style>', 1)


def static_documentation(source, english=False):
    """Render reviewed literal data, not execute browser JavaScript during the build."""
    if english:
        literal = (source / 'docs-articles-en.js').read_text(encoding='utf-8').split('window.SAGE_DOCS_EN = ', 1)[1].rsplit(';', 1)[0]
    else:
        literal = (source / 'docs-page.js').read_text(encoding='utf-8').split('window.SAGE_DOCS_EN : ', 1)[1].split('\n  ];', 1)[0] + '\n  ]'
    literal = re.sub(r'([,{])(\s*)(list|ordered):', r"\1\2'\3':", literal)
    literal = re.sub(r"('ordered':)true\b", r'\1True', literal)
    articles = ast.literal_eval(literal)
    if len(articles) != 40 or len({article[0] for article in articles}) != 40:
        raise ValueError('Expected 40 unique documentation articles')
    def body(article):
        markup = '<p>' + escape(article[3]) + '</p>'
        for section in article[4]:
            markup += '<section>' + ('<h2>' + escape(section[0]) + '</h2>' if section[0] else '')
            for block in section[1:]:
                if isinstance(block, str):
                    markup += '<p>' + escape(block) + '</p>'
                else:
                    tag = 'ol' if block.get('ordered') else 'ul'
                    markup += '<' + tag + '>' + ''.join('<li>' + escape(item) + '</li>' for item in block['list']) + '</' + tag + '>'
            markup += '</section>'
        return markup
    return '<h1>' + escape(articles[0][2]) + '</h1>' + body(articles[0]) + '<noscript>' + ''.join('<details id="doc-readable-' + article[0] + '"><summary>' + escape(article[2]) + '</summary>' + body(article) + '</details>' for article in articles) + '</noscript>'

def write_content_page(source, destination, name, html, titles, english_body=None):
    """Wrap a content fragment in the shared content-page shell and emit both languages."""
    css = {'team':'ai-team', 'enterprise':'enterprise-page', 'docs':'docs-page'}.get(name)
    dependencies = ['catalog-data', 'ai-team'] if name == 'team' else [css] if css else []
    assets = ['content-pages.css'] + ([css + '.css'] if css else []) + [item + '.js' for item in ['content-pages'] + dependencies]
    versions = {item: sha256((source / item).read_bytes()).hexdigest()[:12] for item in assets}
    styles = ''.join(f'<link rel="stylesheet" href="{item}.css?v={versions[item + ".css"]}">' for item in ['content-pages'] + ([css] if css else []))
    js = ''.join(f'<script src="{item}.js?v={versions[item + ".js"]}" defer></script>' for item in ['content-pages'] + dependencies)
    items = [('产品','../index.html#product'),('AI 团队','team.html'),('企业服务','enterprise.html'),('价格','pricing.html'),('文档','docs.html')]
    nav = ''.join(f'<a href="{url}"' + (' aria-current="page"' if url == name + '.html' else '') + f'>{label}</a>' for label,url in items)
    header = f'<a class="cp-skip" href="#main">跳至内容</a><header class="cp-nav"><a class="cp-brand" href="../index.html" aria-label="Sage 首页"><img class="sage-logo" src="../assets/brand/sage-logo-product.svg" width="112" height="49" alt="Sage"></a><button class="cp-menu" type="button" aria-expanded="false" aria-controls="cp-navigation">菜单</button><nav id="cp-navigation" class="cp-links" aria-label="主导航">{nav}</nav><div class="cp-tools"><a href="{name}-en.html" lang="en" aria-label="切换到英文版">中文 ⌄</a><a class="cp-account" href="auth.html">登录</a><a class="cp-consult" href="download.html">下载</a></div></header>'
    footer = '<footer class="cp-footer"><a href="../index.html">Sage · 你的出海 AI 团队</a><div><a href="docs.html">产品文档</a><a href="pricing.html">订阅方案</a><a href="enterprise.html#cooperation">企业合作</a></div></footer>'
    document = f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{titles[name]} · Sage</title><meta name="description" content="Sage 的{titles[name]}：了解专业岗位、企业实施与产品使用规则。"><link rel="icon" href="../assets/favicon.svg">{styles}{js}</head><body class="content-site content-{name}">{header}{html}{footer}</body></html>'
    (destination / (name + '.html')).write_text(document.replace('{{SAGE_DOCS_STATIC}}', static_documentation(source)) if name == 'docs' else document, encoding='utf-8')
    localized = english_links(translate(document.replace(html, '{{SAGE_ENGLISH_BODY}}') if english_body else document)).replace('lang="zh-CN"', 'lang="en"')
    if english_body:
        localized = localized.replace('{{SAGE_ENGLISH_BODY}}', english_body)
    localized = re.sub(r'<meta name="description" content="[^"]*">', '<meta name="description" content="Explore Sage specialist roles, enterprise implementation and product usage rules.">', localized)
    localized = localized.replace('lang="en" aria-label="Switch language">中文 ⌄', 'lang="zh-CN" aria-label="Switch language">English ⌄')
    localized = localized.replace(f'href="{name}-en.html" lang="zh-CN" aria-label="Switch language">English ⌄', f'href="{name}.html" lang="zh-CN" aria-label="Switch to Chinese">Chinese ⌄')
    for item in ['content-pages'] + dependencies:
        if item != 'docs-page':
            localized = localized.replace(f'src="{item}.js', f'src="{item}-en.js')
    if name == 'docs':
        localized = localized.replace('<script src="docs-page.js', '<script src="docs-articles-en.js" defer></script><script src="docs-page.js')
        localized = localized.replace('{{SAGE_DOCS_STATIC}}', static_documentation(source, True))
    # Fail closed rather than publish mixed-language content from an old page.
    # The operator's registered Chinese name is kept verbatim inside lang="zh-CN" spans.
    untranslated = re.findall(r'[\u4e00-\u9fff]+', re.sub(r'<span lang="zh-CN">[^<]*</span>', '', localized))
    if untranslated:
        raise ValueError(f'{name}: English content remains untranslated: {sorted(set(untranslated))}')
    (destination / (name + '-en.html')).write_text(localized, encoding='utf-8')

def build_localized_pages(root):
    """Wrap legacy page fragments and emit reviewed English routes and scripts."""
    source, destination = root / 'src/pages', root / 'pages'
    titles = {'team':'AI 团队','enterprise':'企业服务','pricing':'价格','docs':'文档','download':'下载 Sage','product':'产品方案','privacy':'隐私政策','terms':'服务条款'}
    scripts = {'team':['catalog-data','team-page'], 'enterprise':['info-pages'], 'pricing':['info-pages'], 'product':['catalog-data','catalog']}
    for path in source.glob('*.js'):
        if path.stem in {'billing', 'auth', 'profile', 'notifications', 'docs-page', 'docs-articles-en', 'store', 'store-device', 'store-run', 'store-confirm'}:
            continue  # Account, billing and store use explicit bilingual copy, not substring translation.
        if path.stem == 'catalog':
            continue  # Unreleased product-design route; not linked from English navigation.
        code = english_links(translate(path.read_text(encoding='utf-8')))
        (destination / (path.stem + '-en.js')).write_text(code, encoding='utf-8')
    store_pages = {'store', 'store-content-review', 'store-storyboard', 'store-data-collect', 'store-ad-diagnosis', 'store-viral-remake', 'store-device', 'store-run', 'store-confirm'}
    for path in source.glob('*.html'):
        html = path.read_text(encoding='utf-8')
        if path.stem in store_pages:
            write_store_page(destination, path.stem, html)
            continue
        if path.stem in {'team', 'enterprise', 'docs'}:
            write_content_page(source, destination, path.stem, html, titles)
            continue
        if path.stem == 'auth':
            (destination / path.name).write_text(html, encoding='utf-8')
            en = html.replace('lang="zh-CN"', 'lang="en"').replace('登录 · Sage', 'Sign in · Sage')
            en = en.replace('正在连接账户服务…', 'Connecting to account services…').replace('请启用 JavaScript。未验证身份前不会开通账户。', 'Enable JavaScript. Identity verification is required to access an account.')
            (destination / 'auth-en.html').write_text(en, encoding='utf-8')
            continue
        if 'data-billing-page=' in html:
            (destination / path.name).write_text(html, encoding='utf-8')
            en = html.replace('lang="zh-CN"', 'lang="en"')
            title = {'pricing': 'Pricing', 'checkout': 'Review plan', 'billing': 'Billing'}[path.stem]
            en = re.sub(r'<title>.*?</title>', f'<title>{title} · Sage</title>', en)
            en = en.replace('正在加载 Sage 方案…', 'Loading Sage plans…').replace('正在加载方案…', 'Loading plan…').replace('正在加载账单中心…', 'Loading billing…')
            en = en.replace('请启用 JavaScript 查看方案。当前未开放收款。', 'Enable JavaScript to view plans. Payments are not available.').replace('请启用 JavaScript。当前未开放收款。', 'Enable JavaScript. Payments are not available.').replace('请启用 JavaScript。未登录时不会展示账户数据。', 'Enable JavaScript. Account data requires authentication.')
            (destination / (path.stem + '-en.html')).write_text(en, encoding='utf-8')
            continue
        if '<!doctype' not in html.lower():
            styles = ''.join(f'<link rel="stylesheet" href="{name}.css">' for name in ['redesign','pages','catalog','team-page','info-pages'])
            nav = '<nav id="r-menu" class="r-links" aria-label="主导航"><a href="../index.html#product">产品</a><a href="team.html">AI 团队</a><a href="enterprise.html">企业服务</a><a href="pricing.html">价格</a><a href="docs.html">文档</a></nav>'
            header = f'<header class="r-nav"><a class="r-brand" href="../index.html"><img class="sage-logo" src="../assets/brand/sage-logo-product.svg" width="112" height="49" alt="Sage"></a><button id="r-menu-toggle" type="button" aria-expanded="false" aria-controls="r-menu" aria-label="打开导航菜单">☰</button>{nav}<div class="r-tools"><a class="page-language" href="{path.stem}-en.html">English</a><a href="auth.html">登录</a><a class="r-button small" href="download.html">下载</a></div></header>'
            footer = '<footer class="r-footer"><a href="../index.html">Sage</a><p>AI 团队，立足真实业务。</p></footer>'
            js = ''.join(f'<script src="{name}.js" defer></script>' for name in scripts.get(path.stem,[]) + ['site-shell'])
            layout = '<style>.r-links{display:flex;align-items:center;gap:24px}.r-links a,.r-tools a{white-space:nowrap}.r-tools{display:flex;align-items:center;gap:24px}.r-footer{padding:48px 0;display:flex;gap:24px;align-items:center;flex-wrap:wrap}html[lang="en"] .info-page-head h1{font-size:clamp(36px,4.5vw,64px)}html[lang="en"] .tp-person span{line-height:1.5}html[lang="en"] .tp-constellation h3{font-size:22px}@media(max-width:900px){.r-nav{flex-wrap:wrap;gap:18px}.r-links{order:3;width:100%;overflow:auto;gap:24px;padding-bottom:8px}.r-tools{margin-left:auto;gap:16px}.r-footer{display:block}.r-footer>*{margin-bottom:16px}}</style>'
            html = f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{titles.get(path.stem,"Sage")} · Sage</title>{styles}{layout}{js}</head><body>{header}{html}{footer}</body></html>'
        else:
            # Auth and trial already have their own shell; keep that layout intact.
            html = html.replace('</header>',f'<a class="page-language" href="{path.stem}-en.html">English</a></header>',1)
        (destination / path.name).write_text(language_dropdown(html, path.stem) if path.stem != 'product' else html,encoding='utf-8')
        if path.stem == 'product':
            (destination / 'product-en.html').unlink(missing_ok=True)
            (destination / 'catalog-en.js').unlink(missing_ok=True)
            continue
        en = english_links(translate(html)).replace('lang="zh-CN"','lang="en"')
        en = re.sub(r'src="([\w-]+)\.js"',r'src="\1-en.js"',en)
        if path.stem in {'profile', 'notifications'}:
            en = en.replace(f'src="{path.stem}-en.js"', f'src="{path.stem}.js"')
            for chinese, english in [('安全设置','Security'),('企业管理','Business management'),('通知','Notifications'),('正在读取通知…','Loading notifications…'),('个人设置','Personal settings'),('个人信息','Personal information'),('用量明细','Usage details'),('我的账单','My bills'),('API Key','API keys'),('运行记录','Runs'),('待验收与申诉','Acceptance & appeals'),('返回官网','Back to website'),('正在读取账户资料…','Loading account data…')]:
                en = en.replace(chinese, english)
        en = en.replace(f'href="{path.stem}-en.html">English',f'href="{path.stem}.html" lang="zh-CN">中文')
        (destination / (path.stem + '-en.html')).write_text(language_dropdown(en, path.stem, True),encoding='utf-8')
    # Legal documents keep separately reviewed Chinese and English bodies.
    for name in ('privacy', 'terms'):
        legal = root / 'src/legal'
        write_content_page(source, destination, name, (legal / f'{name}.zh.html').read_text(encoding='utf-8'), titles,
                           (legal / f'{name}.en.html').read_text(encoding='utf-8'))
