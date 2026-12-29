# P7-00 页面与操作盘点

2026-12-28 · 代码回退点 `4ccbc15b` · 仅登记入口和静态线索。**未做浏览器验收、角色授权验证或业务调用。** 不据此判断页面可用、操作成功或具备上线条件。

## 重跑与隔离

在仓库根目录、已安装项目依赖的 Python 环境中运行 `py -3 -B -X utf8 tools/p7_inventory.py`。逐条记录在本地忽略的 `docs/evidence/2026-12-28/p7-inventory.json`，重跑会覆盖该文件。日期和回退点固定指向本批；扫描的是运行时的工作树，不会检出历史代码。语法检查：`py -3 -m py_compile tools/p7_inventory.py`。

脚本按入口创建四个独立子进程和临时根目录，只复制 `portals/common/core` 下的启动用 Python 源码，不复制站点数据、`.env`、实例设置或 Jenkins 目录。配置模块按源码位置推导 `data`，因此不能只设置环境变量。子进程限制继承的环境，使用开发配置、临时 SQLite 和日志，禁用调度与下载服务。导入前安装 Python 审计钩子，阻止网络连接、启动外部进程及临时根以外的常规文件写入与 SQLite 连接；导入后检查实际数据目录。只读 Flask 注册表，在本地请求上下文中单独调用门户路径守卫，不启动监听、不分发请求、不执行视图。原目录的模板和 JS 只作为文本读取。

## 这次实际采到什么

- 注册规则 **942** 条，跨入口按 URL 字面量去重 **673** 个。`admin_wsgi` 681、`player_wsgi` 35、`forum_wsgi` 30、独立 `app_baas` 196。每条保留入口、URL、方法（不计 HEAD/OPTIONS）、参数、endpoint、源码位置；同路由在不同入口分别保留。
- 其中 `/api/` 与 `/internal/` 前缀规则 637 条，其他非页面类 140 条。余下 **165 条 GET 页面或跳转候选**（136 个不同 URL）：admin 131、player 15、forum 10、baas 9。含媒体、返回 JSON 或跳转的可能性，不是已确认的页面总数。
- 按规则路径单独检查 `services/portal.py`：候选中未被该守卫拦截 137 条，404 拦截 12 条，302 跳转 7 条；独立 BaaS 9 条不走该守卫。例：`/forum` 在 admin、player、forum 都注册，前两者守卫给出 404，后者未拦截。这里没有实测域名、登录、权限、参数或最终 HTTP 响应。
- 静态来源 **206** 个：60 份 HTML 模板、95 份 JS、51 份含内联页面、导航、模板或布局线索的 Python 文件。提取 **1,210** 个文件内去重的操作标记（模板 578、JS 334、Python 298），其中 51 份 JS 含操作线索。标记含文字、事件、导航项和选择器；同一按钮可能产生多个标记，也可能因图标、变量或嵌套标签漏计。
- **186** 个不同的 API 路径字符串中，**108** 个与至少一个入口的注册路径字面相等；其余 78 个含动态拼接、模板变量、路径前缀或未匹配项，不能据此判为失效。非 `/api/`、`/internal/` 的表单与请求另查 `requests`、`links` 和路由表。

## 如何查一条记录

1. 在 `routes` 按 `mode + url + methods + endpoint` 定位。`source` 相对 `portals/common/core`。`role_hints` 是视图中的装饰器和检查函数，空数组不表示允许匿名访问；`roles_to_test` 是建议测试身份。`context`、`arguments` 标出项目、环境、服务、拓扑和服务器模式等参数线索，不代表已解析具体项目或写入目标。集成项目还须分别验证 topology、casual_baas 与两个环境，独立 baas 单列。
2. 查 `shell_hint`、`templates`、`resources`、`source_candidates` 及可选 `layout_source`。壳线索：`ops_shell.html` 56 条、`baas_shell.html` 5 条、门户布局 12 条、内联 5 条、独立或待定位 87 条。模板引用、渲染函数同名、同名 JS、布局文件和导航会带入条件分支或共享操作；不是实际加载清单。资源名不保留版本串。
3. 用来源路径查 `static_candidates`，复核 `inline_pages`、`renderers`、`links`、`states`、`actions`、`requests`、`api_candidates`。页面层汇总中 93 条含操作、62 条含 API、61 条含状态标记；未命中不能推断没有相应功能。`exact_registered_modes` 仅按路径匹配，需回到 `routes` 核对方法和入口；不得把同文件内的操作与接口直接配成已验证链路。
4. `batch`、`owner` 为按路径推定的批次和建议责任组，尚未认领。页面候选分为 P7-04A 工作台与接入 8 条、04B 构建与交付 29 条、04C 运营与运维 18 条、04D 平台治理 75 条（含未分类项）、04E 玩家与公共页 35 条。`rollback` 只指代码基线，未做回退演练。所有页面候选和静态来源的 `screenshot` 均为「待验」。

## 抽查入口与未验证边界

- 工作台：`/admin/projects` → `project_list.html`、`project_list_cards.js` 的 `data-card-menu`；`project_list_channels.js` 有「编辑」「删除」及 `/admin/channels/…` 请求表达式。`/admin/projects/new/wizard` → `project_onboarding.js` → `/api/admin/projects/onboard` 候选。未点击或提交。
- 交付与治理：`/admin/projects/<project_id>/overview` 关联 `routes/delivery/helpers.py` 和 `project_overview.js`；`/admin/approval` 关联 `routes/admin/views/approval.py` 的内联操作。导航从 `services/ops/shell_nav.py` 和侧栏模板另查，非菜单页不排除。
- 双壳：`/admin/projects/<project_id>/baas-gm` 在 admin、baas 入口分别关联管理壳和独立壳。独立 `/admin/baas` 模板有「创建并生成 API Key」等标记，`/api/baas/projects` 在独立入口确实注册 GET、POST，未发起请求。
- 公共面：player `/` 有 `player_home.html`、`public_home.html` 两个模板线索；forum `/forum` 关联 `forum_circle.html`。另查 `routes/auth.py` 的登录与资料模板、`routes/home.py` 的下载页，以及 `app_new.py` 的 403、404、500 内联错误页。错误处理器不虚构成 GET 路由。

该清单没有执行 JS 或渲染 Jinja。拼接 URL、按角色显隐、动态弹层、参数化主态和第三方脚本均可能误报或漏报。逐页截图、可见性、跨环境目标、真实请求与结果、性能和用户任务数据需另行取证；本次没有把这些项计为通过。

## 04C 与 04D 复扫 · 2026-12-30

在已推送 cc063c3 上用相同隔离采集器另存快照，原始基线字段仍指向 4ccbc15b。四入口合计 947 条注册（管理 684、玩家 36、社区 30、独立 BaaS 197），167 条 GET 候选。04C、04D 的 94 条中，管理入口矩阵 50，JSON 9，CSV 3，GM 及休闲服务 9，画布及脚本 2，契约下载 1。余下社区 9、敏感操作 2、文件资源 8、同路径后注册的处理函数 1 不计访问。浏览器只采集管理端及隔离 BaaS。文件、请求或脚本不作为独立页面验收。

仓库根目录复核本机证据，路径指向本地忽略目录，生成新证据后可替换参数。采集脚本只扫描注册，不会生成浏览器日志。各日志来自 platform_browser_gate.py --matrix、--roles、gm_browser_gate.py 默认及 --standalone 和 topology_browser_gate.py，对应输出须分别保留。

```powershell
$c = "docs/evidence/2026-12-29/04C"
$d = "docs/evidence/2026-12-30/04D"
py -3 -X utf8 tools/p7_surface_audit.py --inventory "$d/inventory-cc063c3.json" --matrix "$c/../04D/matrix39/matrix.json" --log "$c/matrix39.log" --roles "$c/roleD12.log" --gm "$c/gm24.log" --standalone "$c/gmstandalone24.log" --canvas "$c/canvas68.log"
```
