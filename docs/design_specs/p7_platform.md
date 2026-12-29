# P7 04D 开发者平台管理 · PARTIAL

沿用 p7_design_system.md、admin_console_shell.md 和既有模块规范。增量修正真实入口。04E 保留。归档位为 docs/design_assets/p7-platform-{users,members,settings,approval,tasks,editor}-reference.png。缺正式原图时仅留实测截图，不能据此签署视觉验收。

## 实施前检查

- 布局与间距沿用 Dev Portal 导航、高亮、面包屑、项目环境、标题、现有筛选区、表格及弹层。成员行分头像、姓名、角色与操作四列，负责人无移除操作。窄屏允许控件换行，表格内部滚动。
- 字体族、字重、行高、字距和标题、正文、辅助字号沿用平台样式。姓名可换行，操作对齐。保留背景、圆角、边框、阴影与 global_user.svg，主操作蓝、危险确认红、失败红、成功绿。核对所有图标和可见文字。
- 1440×900、1280、1920、768、375、390 检查键盘焦点、悬停、选中、禁用、加载、空态、失败输入保留与重试、成功回读。无新增实时值、KPI 或模拟数据。
- /admin/members → /admin/users，筛选后创建、改权限、重置密码通过 /admin/users/{create,update,reset-password}，重新登录与独立会话验权。导入导出为 CSV。
- /admin/projects/<id>/members → settings?tab=members，GET /admin/projects/get/<id> 后邀请、切换、确认移除 POST /admin/projects/update。只改所选成员，职业标签与编辑权限分离。重复邀请、无效用户、无权限、旧角色或取消均不写入。刷新与第二会话的真实读写结果对照。
- 其余五批按 04D.2–6 核对实际路由、控制器和接口，归档脱敏证据。口令不得回显到提示或日志。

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

设备 Agent 工具区沿用双行导航和深色按钮，宽度上限 580px，窄屏随容器换行。缺设备时引导输入。Jenkins 独立编辑和日志缺实例时使用可见的红色警报和返回链接，禁止复用隐藏的帮助文字。Chrome 375、390 到 1920 宽检查文字及控件可见性，归档位 p7-platform-{agent-device,jenkins-error}-reference.png。

沿用上表的外壳、双栏断点、表格间距、字号、对齐、图标、交互状态和反馈清单。CSV 按用户名与密码表头导入，重复行显示跳过。审批历史将已过有效期的待审单标为警示色「已过期」，待办移除操作，旧请求返回冲突。审计按操作和对象核对 CSV。报表项目下拉按可见范围，已失效的项目模板不能扩大到全部项目。文档邀请后只读角色仅可查看。用独立会话验证并归档，不将运行图替代设计稿。
