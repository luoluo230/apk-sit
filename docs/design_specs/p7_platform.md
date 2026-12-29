# P7 04D 开发者平台管理 · PARTIAL

沿用 p7_design_system.md、admin_console_shell.md 和既有模块规范。增量修正真实入口。04E 保留。归档位为 docs/design_assets/p7-platform-{users,members,settings,approval,tasks,editor}-reference.png。缺正式原图时仅留实测截图，不能据此签署视觉验收。

## 实施前检查

- 布局与间距沿用 Dev Portal 导航、高亮、面包屑、项目环境、标题、现有筛选区、表格及弹层。成员行分头像、姓名、角色与操作四列，负责人无移除操作。窄屏允许控件换行，表格内部滚动。
- 字体族、字重、行高、字距和标题、正文、辅助字号沿用平台样式。姓名可换行，操作对齐。保留背景、圆角、边框、阴影与 global_user.svg，主操作蓝、危险确认红、失败红、成功绿。核对所有图标和可见文字。
- 1440×900、1280、1920、768、375、390 检查键盘焦点、悬停、选中、禁用、加载、空态、失败输入保留与重试、成功回读。无新增实时值、KPI 或模拟数据。
- /admin/members → /admin/users，筛选后创建、改权限、重置密码通过 /admin/users/{create,update,reset-password}，重新登录与独立会话验权。导入导出为 CSV。
- /admin/projects/<id>/members → settings?tab=members，GET /admin/projects/get/<id> 后邀请、切换、确认移除 POST /admin/projects/update。只改所选成员，职业标签与编辑权限分离。重复邀请、无效用户、无权限、旧角色或取消均不写入。刷新与第二会话的真实读写结果对照。
- 其余五批按 04D.2–6 核对实际路由、控制器和接口，归档脱敏证据。口令不得回显到提示或日志。

## 04D.4 报表及分析增量

以 1b073ba 为基线，沿用本页十一维清单和 P7 工作室外壳。报表、数据分析和文档正式对照位分别为 docs/design_assets/p7-platform-reports-reference.png、p7-platform-analytics-reference.png、p7-platform-docs-reference.png。现有表单、指标、图表和下载操作沿用 pm 控件及原字号，表格横向滚动限制在面板内。两张表各 20 条，分页操作沿用紧凑按钮，边界禁用，选中值与页码写入地址。筛选重置页码，模板创建中禁止重复，失败红色提示保留输入，成功跳转所属项目首页。六档检查长名称、空态与回读。

报表中心 /admin/reports 和 /admin/reports/templates、/run、/dashboard，数据分析 /dashboard、/dashboard/export 与 /api/analytics 下的六条统计请求，均须先核验可见项目，再过滤、汇总、分页或写入。无权限、过期或歧义项目不能退回全量。撤权后历史导出和下载入口也要复查。统计基于下载记录和历史构建，无有效样本不得补通过率，Agent 在线数仅看当前进程 15 秒内的真实心跳。分析导出只对有数据分析权限的账号显示。

复验记录为 docs/evidence/2026-12-29/04C/knowledge5.log、suite51.log 及 04D/knowledge5/reports-page2.png、analytics.png。Chrome 两个账号、三种相近文件前缀，验证 21 条模板与 21 次导出分别翻页、切项目后重新定位、断网保留并重试、退出项目后旧下载地址 403、失效项目 404。六条分析 API 与页面发起的五次请求按项目过滤。区间下载量与分布读下载事件，累计排行读文件计数，历史文件不在磁盘时分布仍保留。点击扇区带项目及日期返回筛选页。两页六档复测无整页横向溢出。实际响应内联脚本经 node --check，227 项回归通过。正式原图未归档，严格视觉 BLOCKED。

## 04D.5 开发者站编辑器增量

沿用上述十一维检查和现有独立深色编辑器，正式对照位 p7-platform-editor-reference.png。桌面大于 1280 时恢复模板声明的 280px 模块库、中间弹性画布、360px 属性栏，间距 24px。窄屏单列，1024 及以下只用属性面板改坐标。保留头部返回、保存和原生选择控件。浅色文字配半透明深底，焦点描边，隐藏标记与不可操作状态可分辨。无 KPI 和实时数据。

开发者站模块树的上下移动保存到 home_modules 数组及 order，画布 Z 单独控制遮挡，允许 0。流式按模块顺序预览，切回画布恢复坐标。隐藏后仍可在树中恢复。复制、删除、显隐、调整尺寸与排序未保存时均不得写入。POST /admin/site-config/editor/dev/save 成功后重开核对顺序、可见性、位置、尺寸和层级。异常输入拒绝，断网保留更改，保存中追加编辑不可误报已保存。不改玩家前台。

## 截图对照

|页面|主态与交互|十一项视觉比对|
|---|---|---|
|用户、项目成员|见 04D 浏览器记录|BLOCKED · 缺正式原图|
|配置、审批、任务、编辑器|PARTIAL|BLOCKED · 缺正式原图|

## 2026-12-29 隔离 Chrome 复验

从 portals/common/core 执行 `py -3 scripts/platform_browser_gate.py <独立证据目录> --matrix`。本地 docs/evidence/2026-12-29/04D/matrix3 的 matrix.json 记录实际重定向、状态、DOM 耗时和溢出，截图按 index 命名。40 个管理和项目入口均返回 200，六档宽度无页面溢出，未捕获脚本异常或 5xx。该结果仅覆盖管理员首屏，不能推断所有操作或全部 75 个候选通过。首轮矩阵发现的 Agent 事件流 500、审计筛选、环境路径及长文档溢出已复验。Agent 变更通过事件提醒页面重新读取有权访问的列表，页面离开时关闭订阅。

|实际入口和控制器|已实测|
|---|---|
|users.py、api_users.py、project_settings.js、api_projects.py|创建、权限刷新、旧密码失效、新密码登录。普通用户在移除前后、查看、编辑、取消时读写分别为 403/403、200/403、200/200、200/200、403/403。查看者改权拒绝，旧版本拒绝，项目详情和阶段未变|
|api_projects.py、pages_project_workspace.py、api_settings.py|项目渠道添加、重复冲突、禁用再启用。测试设备错误阶段拒绝，保存后阶段可解析。设置页替换、保留、清除 Webhook，HTML 无地址，零次数被拒|
|api_approval.py、api_tasks.py|隔离发布审批通过、拒绝及再次提交 409。任务空标题拒绝、创建、改为进行中并回读列表|
|site_visual_editor.html、api_site_config.py|开发者站编辑器切换布局、显隐、层级，断网提示并保留更改，重试后刷新回读。未改玩家前台|

渠道、设备、审批与任务写入通过登录会话真实 HTTP 验证，其余列明的页面操作为 Chrome 控件操作。矩阵记录 DOM 事件耗时，未推算用户可操作时间或性能改善。

### 增量核对 · 导入、审批与资料权限

审批详情沿用审批中心外壳与项目筛选，表格对象为可聚焦文字链接，消息用 approval_id 精确定位。标题和状态分层，正文按原文换行并允许长词折行，时间与处理人同列。通过使用主色，驳回使用危险色，已处理或过期单不提供决定入口。提交时禁重，断网保留意见可重试，取消不写入。无权直达返回 403，失效单返回 404。归档位 p7-platform-approval-detail-reference.png，沿用十一维清单及六档检查。

Jenkins 编辑沿用三张通知卡、原有表单字号、间距、主按钮及响应式清单。地址框不预填，已配置时显示「已配置，留空保留」及明确的清除选项。保存时禁用重复提交，成功绿色、失败红色可读。用隔离实例验证保留、替换、清除及日志读取无写入。正式图归档位 p7-platform-jenkins-edit-reference.png。

设备 Agent 工具区沿用双行导航和深色按钮，宽度上限 580px，窄屏随容器换行。缺设备时引导输入。Jenkins 独立编辑和日志缺实例时使用可见的红色警报和返回链接，禁止复用隐藏的帮助文字。Chrome 375、390 到 1920 宽检查文字及控件可见性，归档位 p7-platform-{agent-device,jenkins-error}-reference.png。

沿用上表的外壳、双栏断点、表格间距、字号、对齐、图标、交互状态和反馈清单。CSV 按用户名与密码表头导入，重复行显示跳过。审批历史将已过有效期的待审单标为警示色「已过期」，待办移除操作，旧请求返回冲突。审计按操作和对象核对 CSV。报表项目下拉按可见范围，已失效的项目模板不能扩大到全部项目。文档邀请后只读角色仅可查看。用独立会话验证并归档，不将运行图替代设计稿。

### 2026-12-29 · Chrome 复测

- scripts/platform_browser_gate.py --matrix 在临时 SQLite、真实 Flask、Chrome 管理员与独立项目账号下走 50 个入口，1440、1280、1920、768、375、390 六档。docs/evidence/2026-12-29/04D/matrix9/matrix.json 记录实际落点、耗时、错误和溢出。50 个最终响应均为 200，未见页面异常、5xx 或整页横向溢出。逐项截图限 1440、375。不能据此认定所有子控件、角色或严格视觉通过。
- 04D.1–4 通过浏览器文件控件导入，缺表头拒绝、重复行只建一人、导出无口令。过期时间取记录已有的 expires_at，无该字段沿用原规则。过期待审不能操作、已过期通过单不可复用。审计导出核对时间、操作者、动作、对象，页面核对筛选。文档无权、邀请后阅读和禁编，报表模板创建、隐藏、非法项目拒绝、下载 CSV 均实测。审批锁只覆盖单进程。
- 04D.2、05B.2、05B.5 临时生成样本，压缩再还原到随机临时目录，逐文件检查。日志 GET 不刷新脚本。编辑通知保留、替换、清除及查询接口隐藏通知地址。仅检查已配置的通知地址，历史日志未全面脱敏。微信版本组保存刷新、iOS 测试 Team ID 保存和查看者只读、撤权 403。未运行真实 Jenkins、签名或外部发布。
- 04D.5 模块预览、复制后离页未保存、切布局、显隐、层级、保存中断、重试和刷新通过。12 月 29 日复验基线 bd483f6。Chrome 访问 /admin/site-config/editor/dev，经 routes/admin/views/site_visual_editor.py 获取页面，/admin/site-config/editor/dev/save 经 routes/admin/api_site_config.py 写入开发者站配置。未授系统设置权限的项目账号保留原预览访问，页面明确禁止保存和上传，直接保存返回 403。
- 04D.5 隔离记录见 docs/evidence/2026-12-29/04C/editor6.log、platform29.log 及 04D/editor6/editor-drag.png、editor-flow.png。鼠标拖动改 y、缩放改 h，流式顺序与层级独立，复制再删除，隐藏后树中可恢复。层级 0、排序与标题保存刷新后复读。无效模式、空列表和重复 ID 返回 400。上传断网重选同一文件，/admin/media/upload 返回本地地址，下载字节与源文件相同，保存后复读地址。保存响应等待期间再编辑保留未保存提示，第二次保存并回读成功。六档无整页溢出，桌面三栏、窄屏单列。渲染后脚本通过 node --check。编辑器正式参考图缺失，逐像素验收 BLOCKED。
- 04D.6 根据 docs/evidence/2026-12-28/p7-inventory.json 中 04C 和 04D 的 93 个页面或跳转候选按部署分别核对。50 个管理入口见矩阵，9 个 JSON 读取见 matrix9.log（项目列表与别名、详情、账号选项与校验、用户列表与详情、RBAC、任务列表），3 个 CSV 为用户、审计和报表。9 个 GM 或休闲服务入口由 gm_browser_gate.py 在两种部署下读取，含独立 /admin/baas。画布与 workbench.js 由 topology_browser_gate.py 实载。以上 73 条包括请求级验证，不能都计为逐页验收。
- 其余 20 条有明确边界。三个部署的 community 及两个门户跳转共 9 条属暂缓范围。文件系统浏览、凭据揭示共 2 条不纳入自动采集。任务文件、项目图标、文档附件、工作区文件、pub 下载、OSS 下载、二维码、上传媒体共 8 条为文件资源。项目任务 GET 另有 1 条同路径重复注册，services/application/routing.py 先挂载 admin_routes，后挂载 project_delivery。共用 render_project_tasks_page，仅按一次页面访问计。

### 04D.1、04D.4 · 任务交接与消息

沿用上方十一维清单、P7 项目外壳、主次按钮与任务风险色。项目任务按筛选结果每页 20 条，页码、边界禁用、筛选和任务编号可刷新。流转弹层保留中文校验，取消不落库，网络失败可重试。接收人经消息、我的任务或搜索按 task_id 打开对应卡片，蓝色焦点框，失效链接明确提示。任务分配和评论仅通知有效参与者。通知在当前用户范围内按类型分页、未读优先，标读失败显示可重试反馈。验收含窄屏长标题、越权和双会话读回。归档位 p7-platform-{task-handoff,notification-list}-reference.png。

### 04D.3 · 跨进程复测

pgApproval2.log 记录 sqlite 与 postgres 两次双 HTTP worker 并发审批。每次通过与驳回竞争只接受一次，另一次 409。两个进程重读相同终态、处理记录、审批结果通知和审计导出。状态与处理记录在同一事务写入，通知和审计是后续独立操作，未覆盖进程崩溃后的补偿。仅文件存储未提供跨进程保证。Chrome run22/approval-detail.png 验证项目筛选、列表打开详情、驳回取消、通过时断网保留意见并重试、结果消息回到正确单据、无权 403 与失效 404。用隔离环境验证，正式设计对照仍缺图。

### 04D.1、04D.4 任务移交复验

12 月 29 日增量，基线 a48ef85。项目任务、我的任务、消息、首页、搜索及活动流读取共享任务文档。任务每页 20 条，筛选和页码写入地址，任务编号决定所在页和蓝色焦点。历史角色只匹配仍在项目内的同角色参与者。取消、空对象及断网均不清除已保存的负责人。权限降为只读后禁止流转或改状态，移除后禁止查看或设置个人计划。消息每页 20 条，标记失败保留重试。SQLite 任务、审计和通知写入复用同一数据库连接，避免双连接互等。空拓扑允许编辑者切换工作台模式，已失效链接保持拒绝。

Chrome 实测 /admin/projects/teamqa/tasks、/admin/my-tasks、/admin/notifications 及对应 list、handoff、update-status、comment、set-plan 和 read 请求。见 docs/evidence/2026-12-29/04D/matrix11/task-focus.png、matrix.json 和 04C/matrix11.log。第 23 条任务移交后从消息第二页精确聚焦，评论、状态、个人计划、降权和移除回读通过。50 个入口六档均为 200，无整页横向溢出和脚本报错。04C/pgTask4.log 两库双进程各一次接收、一次拒绝，共同读到唯一移交和审计。仅文件模式无跨进程承诺。缺少任务焦点页正式归档图，严格视觉 PARTIAL。

### 04D.2 隔离构建节点

通过 py -3 scripts/jenkins_recovery_gate.py <临时证据目录> --war jenkins-clone/jenkins.war 在本机以全新临时目录、临时口令和回环端口运行 Jenkins 2.541.2。PortalHealth 为禁用的空任务，执行器为零。仅验证真实连接，不触发打包。Chrome 读取 /admin/jenkins 和 /api/jenkins-manage/list，/api/jenkins-manage/list-available、/api/jenkins/status 对照。失效实例 404，启动前不可达、启动可达、中断不可达、重启可达、退出不可达，页面运行态绿色与停止态一致。04C/jenkins2.log、04D/jenkins2/ 下五张截图记录结果。临时进程和目录已回收。现有实例、配置和跟踪未更改，签名打包、真机与生产验收归 06B。
