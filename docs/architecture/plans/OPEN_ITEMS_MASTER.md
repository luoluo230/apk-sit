# 未完成项总清单（进度真源）

> **创建**：2026-11-10  
> **更新于 2026-12-31**　[P7 当前进度](#p7)
> **可执行 Plan**：**[`P5-01_remaining_open_closure.md`](./P5-01_remaining_open_closure.md)**（未完成项 Step/DoD；空 DEFERRED 不算计划）  
> **规则**：`.cursor/rules/no-false-completion.mdc`（每次任务必读）  
> **状态只许**：`DONE` | `PARTIAL` | `NOT_DONE` | `BLOCKED` | `DEFERRED` | `DOC_DEBT` | `FALSE_GREEN` | `OPEN`  
> **冲突裁决**：`P5-01` + 本文件 + 禁止假完成 rule **高于** Plan 文档 `[x]` 与 `PLAN_CLOSURE_STATUS.md` 表头 DONE。  
> **复查义务**：用户要求复查时须对照本表全量扫描；新发现遗漏须立刻补行，记为事故。  
> **交付树**：`docs/evidence/` 已移出可打包交付物（gitignore）；下文历史路径仅作引用，新证据写入工单附件或本地忽略目录。

## 如何升为 DONE

每项须同时满足：

1. 下方「升 DONE 门槛」全部满足  
2. 证据写入工单附件 / 本地 `docs/evidence/`（不入库）或等价可复验路径  
3. 本表该行改为 `DONE` 并填「证据」列  
4. 禁止仅凭单测 / mock / 本机 SQLite 标 DONE（商业与运维项）

## 执行顺序（强制）

1. **Wave A — P0 生产真相**  
2. **Wave B — P1 发版正确性**  
3. **Wave C — P2 编排与入口**  
4. **Wave D — 架构/UI 债**  
5. **Wave E — 文档消歧**  
6. **BLOCKED** — iOS / 微信保持阻塞

一次只闭环 **一个 ID**；该 ID 未 DONE 前不得对用户说该项完成。

---

## P7

### 2026-12-31 客户端开发工具 P1/P2

本机范围。基线 Web aa7828a4、MAClient 245407cb。客户端提交 7cc7df76、f84c4aac、27b03cfe。复测步骤见 MAClient 的 `tools/framework/Iteration/README.md`。本地证据在 `docs/evidence/2026-12-31/framework-business/tools/`，含 gates.json、两种尺寸的编辑和运行截图及实际采样。没有对外部署或移动设备性能结论。

| ID | 状态 | 验收证据 |
| --- | --- | --- |
| DEV-01 | DONE | 32 个可解析模块、7 种预设逐包验证与依赖锁校验。12 项包管理测试通过。account 切换为仅选事件和对象池的自定义组合，主场景启动、确认、回退、重启与独立网关检查通过。 |
| DEV-02 | DONE | Unity 读取嵌套表、绑定非激活按钮、保存并重绑预制体，拒绝重复控件和异常字段。协议生成 194 个 ID，复跑零改写，受管文件 1722 个通过校验，生成的独立服 DTO 和元数据用 Roslyn 编译成功。双端 109 份生成代码与 Web 侧两个接口、40 个 BaaS 文件一致。 |
| DEV-03 | DONE | 移除重复导出和初始化窗口、无调用的过时协议入口，保留接入向导与 CLI。Unity 五页在 1440×900 和 1024×768 通过，Play Mode 数据态实测。Web /platform/frameworks 的 admin、all 两种模式均通过 Chrome 七种宽度、17 章、9 图、文档、权限、下载、复制与搜索回归。 |
| DEV-04 | DONE | BaaS 工程导入配置触发自动编译。主场景进入 Play Mode 后检查连续 600 帧、三个启动阶段、P95/P99 与超时计数、冻结、重置、继续及 JSON 导出回读。 |

### 2026-12-31 客户端热更及快速迭代复查

本机验收基线为 MAClient 05a8a7c7、Web 5ae95b79。实施前基线为 MAClient b27f0de9、Web edf563a2。框架提交 245daf62。复测说明在 MAClient 的 `docs/framework-phase1.md` 与 `tools/framework/Iteration/README.md`。本地日志摘录和工作台截图放在 `docs/evidence/2026-12-31/framework-business/iteration/`。下表只记录本机范围。

| ID | 状态 | 证据 |
| --- | --- | --- |
| ITER-01 | DONE | 同一个 IterationFeature 在 required 首包 Play Mode 和 Windows IL2CPP 热更客户端均只打印一次 PLAYER init 和一次 PLAYER enter，进入 InGameState。BaaS 实际 Main 场景进入项目并持有服务。 |
| ITER-02 | DONE | HybridCLR 启用时 MA.Project 独立加载，HotUpdate 保留在首包。Unity 6000.3.29f1 的同一 Windows x64 开发包由 V1 更新到 V2，代码、表与资源同为 V2，复用 4 个文件，下载 5783 字节。 |
| ITER-03 | DONE | 首包直接创建框架宿主，去除项目入口对 Main 和 GameManager 远端预制体的依赖。签名清单 V5 通过 HTTP 加载 AssetBundle 并实例化 Widget(Clone)，缺失名称返回 null。重启复用 7 个文件，下载对象 0 字节。 |
| ITER-04 | DONE | run_player.py 验证签名篡改、HTTP 503、错误对象拒绝、2304 字节处断点续传、回退与启动异常隔离。故障注入后重启恢复 V1。IterationStoreGate 验证未确认状态重启及无上一版拒绝回退。 |
| ITER-05 | DONE | IterationStoreGate 验证非法路径、签名清单缺表、物理缺表、JSON 损坏、独立缓存批次不完整。两类入口均在激活前拒绝异常批次。 |
| ITER-06 | DONE | FrameworkProfileChecks.ExportMatrix 导出 7 个预设，逐一运行启动探针、mapack verify、依赖校验。required 450 个托管文件，无可选 UI、音频、事件、FSM、对象池。IterationToolsGate 验证独立程序集、依赖排序、缺依赖与循环拒绝。 |
| ITER-07 | DONE | BundledBuildGate + run_web.py 构建 WebGL 纯首包，在 Chrome 各记录一次 BUNDLED init 和 BUNDLED project entered，WEBGL PASS。 |
| ITER-08 | DONE | 工作台的四页均在 Unity D3D11 下按 1440×900 与 1024×768 实际绘制。模块脚本、强类型读表、UI 预制体绑定和重复写入保护通过。导出工程独立运行协议生成和验证，跨端校验 194 条消息、109 个生成文件、2 个接口、40 个 HTTP 文件，包管理 11 项通过。 |
| ITER-09 | DONE | probe_baas.py 实测托管服两轮读写和主场景入口。framework_stability_gate.py 使用独立发布数据与实际公开接口，Unity 验证 V5 的 7 个签名对象和错版本拒绝，再连入七节点独立服，验证登录、选服、并发、重连、异常重启和持久化。Web 启动契约 11 项通过，平台指南两种门户模式的 17 章、9 图和 7 宽度均通过 Chrome 验证。 |

三端补充实测使用 Web dd27b9a4 与 MAClient 245daf62。对比隔离构建目录与 Server 的 322 份 C# 源码，忽略换行后内容一致。独立服使用原有协议，未改动其业务代码。以 networked 生成新的 Windows x64 IL2CPP 开发包，在 framework_stability_gate.py 加 --release、--public-key、--player 后，Main 从实际 /api/public/runtime-bootstrap 取得发布和网关。V1 下载 4461824 字节，验签后实例化 Widget(Clone)，记录 PLAYER portal scope, version and gateway PASS。发错渠道返回 404。设备连通和业务恢复由独立 Unity Play Mode 探针验证。

测试站点使用隔离数据库、临时密钥与本机 HTTP。签名 release.json 及文件摘要实际验证。开发包未配置另一套商业制品校验密钥，日志明确记录 ArtifactGate skipped。门户选中的版本与网关必须共同生效，直连更新可回到上一确认版本。未发布到对外环境。Android、iOS 设备及生产部署另行验收。

### 2026-12-31 客户端运行时可靠性

客户端从 5415911c 推进到 05a8a7c7，平台基线 378f081e。检查范围为新版框架的本机 Unity 运行时、工程导出与两种后端接入。具体玩法与存档冲突取舍留在项目层。参见 [Unity 实测摘录](../../evidence/2026-12-31/framework-business/runtime/checks.txt) 和 MAClient 的 `docs/framework-phase1.md`。

| ID | 状态 | 缺陷、处理与验证 |
| --- | --- | --- |
| RT-01 | DONE | 计时器补帧期间自取消不生效，旧句柄能取消新任务。验证回调内取消、令牌、重启与过期句柄。 |
| RT-02 | DONE | 一次性事件递归重复触发，回调移除自身打断遍历。验证一次性、异步优先级与队列分批。 |
| RT-03 | DONE | 协程恢复时重复推进。单任务单执行器，验证暂停恢复、工厂重启与分组终止时 finally 生效。 |
| RT-04 | DONE | 状态切换重复计算条件且执行协程重叠。验证未知目标保留原状态、单次判定与并行状态退出。 |
| RT-05 | DONE | 模块接口冲突被忽略，重复初始化与失败清理无序。验证注册原子性、逆序释放和失败回滚。 |
| RT-06 | DONE | 异步创建突破对象池上限，预热反复借还同一实例。验证容量预留、预热数量与管理器销毁。 |
| RT-07 | DONE | 旧租约误释放新资源，卸载分组清掉其他持有方。按对象管理所有权，统一加载及句柄释放。验证重绑定、跨组持有和最后释放。 |
| RT-08 | DONE | 旧音频请求污染新缓存。替换与销毁按原提供方释放，验证异步迟到结果和正常缓存释放。 |
| RT-09 | DONE | 导航失败丢页面，关闭普通面板影响排队弹窗和路由。验证失败原页保留、队列推进、清理和返回。 |
| RT-10 | DONE | 游戏暂停冻结网络计时，异常回调打断其他请求。验证暂停超时、重复 ID、空响应、回调隔离及独立服重连。 |
| RT-11 | DONE | 离线编辑被同版本覆盖，冲突静默丢失。持久化待传状态并返回冲突双方。验证离线重试、应答丢失、本机 HTTP 数组往返、过期版本冲突与跨进程读取。 |

隔离副本内 RuntimeReliabilityProbe 原始 12 项失败，修复后扩展至 43 项全部通过。StartupFlow、PresentationSequence、CloudSnapshot 三项专项检查通过。FrameworkProfileChecks.ExportMatrix 的七个预设均通过 mapack verify 和 Main 启动。test_mapack 11 项通过，check_packages 校验依赖闭包，check_contracts 校验 194 条消息、109 份生成文件、2 个接口和 40 份 HTTP 文件。独立服七节点延迟、并发、故障恢复与持久化检查通过。门户 admin 和 all 两种入口通过 7 种宽度、17 章节、9 图与角色、下载、复制和搜索测试。此处未覆盖移动设备、外部渠道或生产环境。

### 2026-12-31 客户端、独立服与托管服通用性复查

复查基线为 MAClient bf00729f 和 Web b2217af8。下表对应 MAClient d19aeada 和本次 Web 提交，覆盖本地通用框架。旧协议兼容、已有数据迁移、生产环境和渠道真账号不在本轮范围。使用隔离站点、临时数据库和测试玩家。

| ID | 状态 | 原问题及本机验证 |
| --- | --- | --- |
| GEN-01 | DONE | 任务和成就重报曾重置已领取状态。改为服务端事件或项目验证，领取和发放同事务。test_scopes_claims_and_effective_flags 对日、周和成就各并发领取两次，均仅成功一次。验证周一和时区边界、重报、下一周期及未授权上报拒绝。 |
| GEN-02 | DONE | 私聊曾只按收件人查历史，团队和公会未按成员隔离。七节点 Unity 三账号验证双向私聊和第三人隔离、不同队伍和公会、无成员身份禁止发送、退出后不能读取。 |
| GEN-03 | DONE | 切区后数据含义不明确。IGameServices.DataScope 公开 account / realm，托管默认账号、独立默认区服。ModuleProbe 和托管回归覆盖两种配置、存档及余额和回执，验证切回和重新登录。独立服网络实测使用 realm，另测断线及进程重启。 |
| GEN-04 | DONE | 取消虚构档案、场景和按品质绑定。独立服实测读取项目场景、道具分类、绑定和真实公会名，另用隔离内存仓储验证空档案、相同品质的两类物品与相反绑定状态。 |
| GEN-05 | DONE | 必选包曾包含 105 个独立服消息。ExportMatrix 七种工程和 mapack verify 均通过。required、baas、account、all 分别为 0、0、10、105 个消息文件，四种均实测 Unity 主场景启动。baas 和 baas-full 顶层运行时 C# 分别为 16 和 39 个文件。文件计数不代表最终包体。隔离 Unity 编辑器以 1440×900、1024×768 切换工作台三页，验证托管业务和独立服账号预设、依赖拒绝及按顺序移除。未进行美术逐像素比对。 |
| GEN-06 | DONE | Social、Progression 捆绑业务。现在按模块构建处理器并按路由声明依赖。ModuleProbe 分进程检查仅背包、仅邮件、仅聊天、仅关卡，断言已选入口存在、未选入口未注册。完整与精简七节点联调均通过。 |
| GEN-07 | DONE | 区分登录方式和 Bag / UseItem，托管玩法能力跟随项目适配器。禁用密码、仅经济、缺玩法包及未配置渠道的检查通过。独立服按配置验证背包入口、物品使用和无可选业务。 |
| GEN-08 | DONE | 取消通用余额对内置货币的旁路映射。两端 ResourceProbe 使用相同的混合资源商品、随机池和幂等请求验证发货、余额和重放。独立服注入拒绝交付，托管端检查堆叠溢出，均未留下部分扣款和发放。缺交付目标时拒绝启动或保存配置。 |
| GEN-09 | DONE | 九类领域枚举改项目字符串，保留通信状态及错误码。验证自定义物品类型、跳过相邻关卡并解锁两个分支、独立评分策略按区服返回结果。 |
| GEN-10 | DONE | 移除公共业务适配器中的 ID 强转。独立服支持项目别名，托管端原样使用服务端标识。验证非数字道具别名、非法路径、未知邮件、禁用入口和存档版本冲突。两端共同使用 GameServiceException.Failure。 |

本轮联测结果及复查入口

- 在 MAClient 运行 `python tools/framework/check_contracts.py <Web根目录>`，194 个消息编号、109 个共用生成文件、2 个接口及 40 个托管客户端文件一致。移除了两个多余挂机字段、固定战令等级和开发支付捷径。三个变更的 Node 文件通过 node --check。
- `dotnet build Server/GameServer.sln` 为零错误零警告。按 MAClient docs/framework-phase1.md 编译运行 ModuleProbe，Bag、Mail、Chat、Campaign、Shared、Missing 全部通过。Web 的 framework_stability_gate.py 配合 networked 运行两种配置，完整模式含 --routes --provider-fixture，81 个请求中 42 个正常响应、39 个预期业务拒绝。两种配置均通过并发、延时、进程重启、会话恢复和持久化测试。渠道只用隔离验证器。
- `FrameworkProfileChecks.ExportMatrix`、`check_packages.py`、`mapack.py verify` 全部七种预设通过，test_mapack.py 的 11 项通过。Unity 启动验证分轮执行，最后同步共用文件后复测托管端写入和二次启动回读，平台分发的两个 C# 程序集均通过 Roslyn 编译。
- 临时 Web 部署运行 test_baas*.py、test_afk*.py 和 test_project_storage_contract.py 的钱包竞争与商店事务用例，92 项及 5 个子测试通过，另有 15 项不相关的存储用例未选择。framework_browser_gate.py 在 admin 和 all 模式下验证 17 个章节、7 个宽度、9 张图、角色权限、搜索、复制和下载。未操作生产环境。

### 2026-12-31 商店与卡池统一资源结算

本次验收覆盖 MAClient bf00729f 与 Web 同轮源码，取代下方历史记录中关于价格枚举、独立卡池接口及旧路由数的说明。基线分别为 49b5dc45 和 7fb642cd。旧协议、旧接口及旧项目数据迁移不在支持范围。

| ID | 状态 | 本机验收证据 |
| --- | --- | --- |
| CAT-CLIENT | DONE | 使用 IResourceEconomy.ReadResourcesAsync 和 SettleAsync 实现商品与卡池。移除五组专用协议，105 组定义的 194 个消息 ID 在源定义及两端协议字典一致。Unity ExportMatrix 五种导出与 mapack verify 通过，11 项打包测试通过，三个保留的 Node 协议文件通过 node --check。 |
| CAT-SERVER | DONE | 独立服 dotnet build 零警告、零错误。framework_stability_gate.py 核心版和 --routes --provider-fixture 两种七节点联调通过。81 个路由探测包含 44 个响应和 37 个业务拒绝。自定义目录、缺少资格处理器拒绝、限购、跨资源回滚、重放不重复计任务、重启后随机结果一致分别验收。 |
| CAT-BAAS | DONE | 托管服仅通过 economy/resources 与 economy/settle 读写。probe_baas.py 两次启动 Unity，和独立服复用 ResourceProbe.cs 验证多资源与请求回执。隔离部署运行 test_baas*.py、test_afk*.py 及 test_project_storage_contract.py 中钱包竞争和商店原子发奖测试，共 91 项与 5 个子测试通过。另 15 项无关存储测试未选。包括公会资格、背包失败回滚、权重与无重复抽取、移除七条旧 HTTP 路由。 |
| CAT-GUIDE | DONE | 平台下载固定到 bf00729f，OpenAPI 从隔离应用导出。Web 端程序集通过 Roslyn 编译。framework_browser_gate.py 在 admin 和 all 下检查 17 章、9 张图、7 档宽度、搜索、下载、权限和复制。 |

项目自定义商店和池 ID，提供 cost 与 grant 或 outcomes。两端共同保证交易原子性、限次和同请求回执重放。资格由服务端 guard 判断，缺少处理器拒绝新交易。托管服可额外通过 outputs 交付非余额资源。本次为本机框架验收，不涉及支付渠道上线、旧数据迁移或游戏数值验收。

### 2026-12-31 可选模块与项目规则隔离

本轮以 MAClient 3fe9cd65 和 Web 同轮代码为准。验收范围为项目可选性、配置隔离、结算一致性和接入文档。项目可以单独定义玩法，未配置时不替项目生成内容。此前的接口数量和响应分布保留为历史记录。

| ID | 状态 | 证据和验收要求 |
| --- | --- | --- |
| RULE-CLIENT | DONE | 五种 Unity 工程通过导出校验，11 项打包测试通过。客户端战斗结果由项目 BattlePolicy 提供，baas-battle 解除 SkillKit 依赖。Web 的 Abstractions 和 BaaS 镜像通过 Roslyn 编译。 |
| RULE-SERVER | DONE | 独立服构建 0 错误、0 警告。framework_stability_gate.py 的核心与全模块两组七节点联调通过。TopologyServicesProbe 验证了项目角色、关卡、自定义榜单、空社交数据、缺失战斗策略拒绝、自定义资源发放去重及重启恢复。86 个路由中 47 个返回响应，39 个业务拒绝。该探针不代表 86 种正向玩法验收。 |
| RULE-BAAS | DONE | 隔离部署后运行 test_baas*.py 和 test_afk*.py，86 项及 5 个子测试通过。验证了适配器绑定、项目隔离、关闭与缺失方法拒绝、无默认角色、限购回滚和实际入账。Unity 的 probe_baas.py 两轮通过。内置 AFK 包由项目显式选择，配置型卡池与自定义适配器可替换。 |
| RULE-GUIDE | DONE | 平台框架下载固定到 3fe9cd65。framework_browser_gate.py 的 admin 与 all 两种模式通过 17 章、9 张图、7 档宽度和权限、下载、复制及搜索检查。 |

独立服使用 MA_GAME_RULES 或 MA_GAME_RULES_FILE，托管服使用 feature_configs.project.pack 与功能开关。通用资源可使用自定义 ID。强类型商店和卡池的价格字段仍遵循 ResourceType 协议，任意多币种使用 IResourceEconomy。渠道仅用本机验证器，BIZ-IAP-LIVE 和 BIZ-SDK-LIVE 的外部条件未改变。

### 2026-12-31 两套联网方案业务覆盖复查

初查使用 MAClient ae3b85e2 和 Web 8a2fabed，发现独立服扣款和发奖不一致。用户明确框架按需裁剪，取消固定玩法和数值验收。复测使用 MAClient 311d1fc0 和本轮 Web 源码。验收范围为本机通用结算、可选模块和接口契约。具体游戏的平衡性、关卡和渠道正式交易不计入本机验收。

| ID | 状态 | 证据和验收要求 |
| --- | --- | --- |
| BIZ-SHOP | DONE | 商城按项目配置读取目录，交易使用角色版本提交。通用资源操作验证了扣款、入账、余额不足、多项扣款回滚、限次、重复请求及重启。 |
| BIZ-DRAW | DONE | 独立服按需注册，抽取由 IDrawPolicy 决定，未配置时无可用池。BaaS 新项目默认关闭。验收只覆盖可选性、拒绝未配置请求和公共结算，不将固定抽数、价格或保底作为框架要求。 |
| BIZ-REWARD | DONE | 结算在服务端校验并写入，项目规则指定产出。角色交易与凭据一起提交。ResourceProbe 在两端比对配置与余额变化，失败或重放不会再次发放。 |
| BIZ-IAP | DONE | 本地开发订单发货、失败回滚、同单补发、重复凭据和订单历史。Apple 使用离线响应，微信使用本地签名与错误响应测试。 |
| BIZ-CLIENT | DONE | 86 个业务请求分四组。Unity 全部发出，52 个正常响应，28 个服务端业务拒绝，6 个业务失败响应。空参数探针识别路由和序列化错误，不代表 86 种完整玩法正向验收。BaaS 增加背包、房间、公会等调用。 |
| BIZ-CONTRACT | DONE | 两端共用 IResourceEconomy 和 ResourceProbe.cs。不同项目配置分别验证余额、限次、重放和持久化。五种导出工程、11 个打包测试、204 个协议标识和 75 项 BaaS 测试通过。 |
| BIZ-SDK | DONE | 本机验证器测试登录、错凭据拒绝、重复支付及广告事件去重。BaaS 使用离线验证响应。 |
| BIZ-IAP-LIVE | BLOCKED | 缺 Apple 与微信的授权测试应用、商户配置及真实沙箱回执。需验证实单、到账、重投和补发。 |
| BIZ-SDK-LIVE | BLOCKED | 缺目标厂商测试应用、可用账号和真实验证服务。需用厂商回执验证身份绑定、广告播放及重复领取。 |

复测入口为 MAClient 的 tools/framework/probe_baas.py、ResourceProbe.cs、TopologyServicesProbe.cs，以及 Web 的 framework_stability_gate.py（--routes --provider-fixture）。本机摘要存于 docs/evidence/2026-12-31/framework-business/regression.json。未改变 Jenkins 实例或跟踪。

### 2026-12-31 通用客户端与两套服务端联调复查

初查版本 MAClient 474f1661、Web 0f026bda。复测使用 MAClient ae3b85e2 和同轮 Web 源码。初查记录见本机 `docs/evidence/2026-12-31/framework-review/checks.json`，复测见 `docs/evidence/2026-12-31/framework-stability/checks.json`。以下以 Windows 本机隔离联调为验收范围。

| ID | 状态 | 本机验收证据 |
| --- | --- | --- |
| P7-NET-SESSION | DONE | Unity 同进程两个 Gateway 分别登录。令牌独立，刷新轮换，退出第二个账号后第一个仍能读档。 |
| P7-NET-RECONNECT | DONE | 主动断开立即报告离线且只发一次通知，重连选服成功。12 个存档槽并发读写无串包，8 个同版本写入仅 1 个成功。双向延迟 25–60 ms，强制终止七节点进程并重启，原会话自动恢复并读回存档。 |
| P7-SERVER-REALM | DONE | 使用隔离 Realms 配置，第二个账号看到首区有 1 名在线玩家。维护区的选服、建角和恢复都被拒绝，切换到繁忙区后存档隔离。真实角色进入战力榜，18 KB 中文存档分片读写一致。 |
| P7-BAAS-REALM | DONE | pytest 67 项通过，覆盖历史失效重选、全关拒绝、并发写冲突和退出后令牌失效。两轮 Unity HTTP 联调通过。 |
| P7-SERVER-EXPORT | DONE | 平台页面两种入口实测下载。Windows PowerShell 和 Git Bash 在空目录从远端检出 ae3b85e2，包含 CombatCore。NuGet 使用本地包源还原，两个解决方案均构建并启动，通过网关、Ops、Auth 和 Game 探测，结束后监听已释放。 |

复测入口为 Web 的 `scripts/framework_browser_gate.py`、`scripts/framework_stability_gate.py`、`scripts/isolated_gameserver_gate.py`（均在 portals/common/core 下），以及 MAClient 的 `tools/framework/TopologyServicesProbe.cs`、`tools/framework/probe_baas.py`、`tools/protocols/Validate-ProtocolArtifacts.ps1`。202 条协议对齐，5 个导出组合逐个验证锁文件，11 项包管理测试通过。Unity 的同一个客户端服务接口由 networked、baas 适配，业务通过能力标识选择功能。

首次从公网还原时 MongoDB.Libmongocrypt 1.11.0 下载中断，改用本机 NuGet 包源。服务端更新 SharpCompress 0.48.0、Snappier 1.3.1 和关联程序集。未验证 macOS 原生构建、生产负载、真机移动网络或多物理机切换。

### 2026-12-30 通用客户端框架

- P7-CLIENT-DISCOVERY DONE。MAClient 474f1661 与本机隔离站点两轮 Unity HTTP 联调通过。指定服务与 API 路径一致，跨环境请求被拒绝。主程序入口读取项目配置副本，实测选服、留服、无效区服提示与维护拦截。Web 的 public_api、auth、remote_config、maintenance、pve_arena 共 21 项 unittest 通过，平台分发的 BaaS 与桥接代码用 Unity Roslyn 单独编译通过。
- P7-CLIENT-NETWORK DONE。删除三种旧网络类型，主场景由 NetworkBootstrap 持有网关。五个预设的 StartupProbe 均验证默认单实例与额外两个独立实例，未使用外部游戏服。
- P7-CLIENT-LOCK DONE。Unity 6000.3.29f1，check_packages.py 验证源工程与五个导出工程的依赖锁。平台支持页 /platform/frameworks 已更新下载版本与接入说明，framework_browser_gate.py 在 admin、all 两种模式下验证七个宽度、17 章、九张图、搜索、复制与下载。
- P7-CLIENT-PROFILES DONE。required、baas 的依赖总数从 44 降至 30，保留 networked、battle、all。五份 mapack verify、11 项包管理测试、190 组本地 SDK 包依赖解析通过。Windows x64 开发包体积、启动与内存对照见 [客户端复测记录](https://github.com/luoluo230/MAClient/blob/474f1661a46d16980480d5691d301ffce10570a1/docs/framework-phase1.md)。不覆盖移动设备性能和真实厂商服务。

### 2026-12-30 开发者平台支持

- P7-FRAMEWORK-ARCH DONE。平台支持页增至 17 章，涵盖整体选型、Web、Unity、游戏服、SDK 和交付运行全流程。9 张可下载 SVG，含 5 张架构图和 4 张时序图。framework_browser_gate.py 在 admin 与 all 模式通过，核对 23 个托管开关、7 个宽度、原图访问与下载。详见 docs/design_specs/framework_guide.md。

- P7-FRAMEWORK-GUIDE DONE。独立入口 /platform/frameworks，开发者登录后无需管理模块、工作室或项目。客户端和服务端 Git 目录、获取脚本、整仓 ZIP 链接、11 章文档与 36 项 SDK 配置。framework_browser_gate.py 在 admin、all 两种部署通过。四个脚本用本机 Git 源验证检出。版本与验收边界见 docs/design_specs/framework_guide.md。

### 2026-12-30 F06–F08 直连与本机回归（优先于下方记录）

- F06-CATALOG DONE。MAClient 的 codex/sdk-template 基线 6533fc2d，提交 11cb2bdc、df5e2844、06a901c1。36 个单包全部通过 Android Player 参数下的 C# 编译，20 个含独立厂商 Java 源码的单包全部通过 javac。Adjust 5.x 在实际包上校验 API，修正 iOS 原生可用性预检。详见 [36 项检查记录](https://github.com/luoluo230/MAClient/blob/06a901c1/docs/sdk/catalog-check.md)。
- F06-ADS-DIRECT DONE（Android 单包构建与无账号路由）。PangleAds、MintegralAds、MetaAudienceNetwork、InMobiAds、LiftoffAds、ChartboostAds、MolocoAds 默认直连。七个独立 APK 离线构建与 DEX 检查通过。另有七家组合与 PangleAds+UnityLevelPlay 显式聚合组合。九包均通过编译与本地依赖解析，选 4.3，其余 29 个单包选 4.2。详见 [接入参数和验证方法](https://github.com/luoluo230/MAClient/blob/06a901c1/docs/sdk/direct-ads.md)。
- F08-ANDROID-LOCAL DONE。Unity 6000.3.29f1、IL2CPP x86_64、Android API 30 模拟器。4.3 组合开发包通过 v2 签名验证，SHA-256 为 6e2862f477ba21554e3b4397eb027a912502c05b0b67fc31cecf2574cdb99c0b。70/70 检查含撤销授权、初始化及加载、展示、取令牌的拦截和隐藏横幅。JVM 另测提前关闭、奖励与重复及失效回调。未请求真实广告。
- F07-RETRY DONE。codex/framework-phase1 基线 1e4e0473，提交 a9573b80。InteractiveWindowProbe.RunBatch 实测错误后再次预览，锁文件不变。F07/V6 实窗 BLOCKED。交互桌面拒绝输入（0x80070005），需在可交互 Windows 桌面核对三个窗口尺寸、焦点、滚动和取消，见客户端 tools/framework/InteractiveWindowProbe.cs。
- F06-BAIDU-BANNER BLOCKED。[百度 9.36 已下线横幅](https://union.baidu.com/docs/sdk/AndroidSDK.html)。9.440 的模板信息流接入通过编译，需单独申请信息流广告位，不可复用旧横幅位。F06-KUAISHOU-DIST BLOCKED。本地补充包可编译，仍缺原厂来源及分发授权确认。
- F06-AUTH、F06-PAY、F06-SHARE、F06-OTHER、F06-IOS、F08/V7 BLOCKED。分别需要已登记应用和授权账号、沙盒商户或测试商品与后端验单、分享目标客户端与回执、广告位与竞价服务及统计推送后台、macOS/Xcode 与签名设备、实际设备端成功及取消回执。用户限定本轮只做本机无账号验证。AdMob 原有测试广告回执不适用于新增七家。

### 2026-12-30 F06 无账号设备检查（更新下方记录）

- F06-ANDROID-NEG DONE。MAClient codex/sdk-template 基线 8b8c2062，提交 c02e46b2。BillingLab 与 ChannelsLab 通过 Unity 打包、签名、模拟器安装及 1275、1477 个受管文件校验。Android 11 Google APIs 环境，Google Play Billing 9.0.0 两包都返回 3，设备中只有 LicenseChecker。重试时有 SDK 内部解绑警告。PayPal 首测缺运行库，补齐 Gradle 依赖及 Kotlin JSON JVM 后，3.2-lab 的 7 条原生拒绝路径通过。Google、微信、QQ 缺登录配置，PayPal 缺商户配置，MobShare 缺应用参数以及微信和 QQ 未配置均按预期返回。13 条支付流程本地测试通过。见 SDK 分支 docs/sdk/sdk-lab.md、tools/sdk/lab/evidence/channels-32.json。
- F06-AUTH、F06-PAY、F06-SHARE BLOCKED。用户确认无测试账号，本轮只验收无账号项目。真实登录、沙盒成交和服务端验单、分享发送及回跳均需授权应用与测试账号。F06-OTHER、F06-IOS 仍按下方条件验收。

### 2026-12-30 F06 SDK 设备复测（优先于下方快照）

- F06-LAB DONE。MAClient codex/sdk-template 基线 3a1c043d，提交 c3a94723。见 docs/sdk/sdk-lab.md、sdk-lab-fields.md 和 tools/sdk/lab/evidence。Android 11 x86_64 模拟器，Unity 6000.3.29f1。36 项渠道配置预检和六类未知厂商拒绝通过。AdMob 与 MAX 实验室分别校验 1730 和 1684 个受管文件。MAX 修复 AppLovinAds 被提前判定未实现，验证了缺 AppKey 时拒绝及本地校验通过，未联网展示 MAX 广告。
- F06-ADMOB DONE。修复 Gradle 重复命名空间和首次创建横幅异常。2.8-lab 调试 APK 通过签名验证、安装和自动报告校验。通用接口收到初始化、横幅加载展示隐藏、激励视频奖励、重复展示拒绝、插屏和撤回授权回调。范围为 Google 测试位与客户端回调。
- F06-AUTH、F06-PAY、F06-SHARE BLOCKED。缺登记应用和签名、测试账号、登录回跳和后端，沙盒商户与订单或 Play 商店测试商品，分享平台参数和登录客户端。须分别取得真实授权、沙盒订单和分享回执。
- F06-OTHER、F06-IOS BLOCKED。36 项仅 AdMob 取得实际广告回执。其他广告源、统计和推送仍需测试位、项目配置、许可与设备或后台回执。iOS 需 macOS、Xcode、平台配置与设备。游戏后端发奖和生产验收另需服务端验证及真实业务环境。

### 2026-12-30 SDK 全目录复查（优先于下方原快照）

- F06 本地校验 DONE。MAClient 客户端 f20becb1，SDK eb2fff8d、7e39113d，见 SDK 分支 docs/sdk/catalog-check.md。原清单 12901 条校验通过。新版框架 local-df7400afd2741bb4 与 36 个单项包、2 个微信组合通过依赖解析及 C# 接口编译，20 个含独立 Java 桥的单项和 2 个组合通过 javac。17 项 XML 中声明的 34 个不同 Android 直接依赖均找到对应版本。未验证所有传递依赖和组合的原生打包。
- F06 Android 2.2、微信组合 2.5 本地构建 DONE。补入快手 4.4.20.1 和 MobShare 3.10.37 配套 9 个文件，修复微信单装引用、重复 AAR 和分享回跳。两组 APK 均通过签名、DEX 和清单检查。九家组合 Unity 编辑器导入通过。
- F06 生产验收 BLOCKED。快手归档来源与许可须厂商核验，百度缺独立横幅公开接口。真机需合法应用、签名、后端、测试位及设备。iOS 的 GoogleSignIn 已取回 10 个源码归档，仍需 macOS、SwiftPM、Xcode 和设备验收。未放开跨平台旧清单。

### 2026-12-30 SDK 分平台补齐（更新下方第一阶段记录）

- Android 组合 2.0 本机验收 DONE。客户端 34578a1b，SDK 18522bce，复测见 SDK 分支 docs/sdk/android-integration.md。GoogleSignIn、GdtAds、BaiduAds 从独立工程编译、配置检查到调试 APK 签名和 DEX 类检查通过。新样例 1177 文件校验通过。跨平台旧清单仍禁止完整投放。
- GoogleSignIn / GdtAds / BaiduAds 真机 BLOCKED。需签名匹配的 OAuth 应用、服务端验令牌、合法测试广告位、实际同意与取消及奖励回执。百度 Android 9.440 缺原生横幅入口。
- MobShare BLOCKED。需兼容的完整 Mob 依赖和渠道连接器。原包与补充包均未通过引用类检查。KuaishouAds BLOCKED。需来源可核验的正式 AAR 和对应横幅接口。两家适配代码已通过 Java 编译，禁止使用未核验库。
- iOS/V7 BLOCKED。已按现有厂商头文件补广告隐私和横幅回调，仍缺 Xcode 编译、完整原生依赖、签名和 iOS 设备验证。以上均未作生产签字。

### 2026-12-30 客户端与 SDK 第一阶段

- F00–F05 DONE（本地范围）。客户端 codex/framework-phase1 8e6d99e0，见该分支 docs/framework-phase1.md。五种预设分轮编译，最小工程离线进入主场景，Play Mode 战斗 70/70，版本事务 8/8，真实编译失败恢复。F03 Web 5cea5097 隔离部署 BaaS 18/18，Unity 跨进程存档复读通过。Web 该次 macOS 作业未运行，不能据此签收跨平台发布。
- F06 SDK 文件审计 DONE。codex/sdk-template f6479eb3 的 docs/sdk/incomplete-units.md 记录 31 个允许安装、5 个禁止安装的单元。BaiduAds、GdtAds 需补广告回调和隐私验证，GoogleSignIn 需 iOS 依赖与登录验证，MobShare 需平台连接器，KuaishouAds 需可核验正式包。五者完整交付 BLOCKED，文件校验不代表认证。
- F07/V6 BLOCKED。Unity 批处理与命令行预览摘要一致。仍需交互式 Unity 实窗进行窄屏、焦点、取消和重试回归。
- F08/V7 BLOCKED。GooglePlayBilling Android 调试 APK 构建和签名验证通过。Android 无已连接调试设备，iOS 缺 macOS/Xcode、签名和设备。各渠道需对应测试账号、应用及商品或广告位，真实初始化、成功、取消、失败回调均须逐端验收。无生产签字。
- 通用 SDK 接入见客户端 acfc8cf7 与 SDK c9f09324。GooglePlayBilling 1.2 两个工程通过绑定和错误路由检查，业务示例在 HotUpdate 编译通过。GdtAds 在 JVM 实测同意状态只能首次写入，已拦截写入未生效后的广告请求，仍保留禁用。

### 2026-12-30 Web 跨平台一键部署与私网访问

**P7-WEB-DEPLOY-XPLAT · DONE**　基线 `77f78a14`，实现 `b5543007`、`e30021e3`。[三系统原生 CI](https://github.com/luoluo230/apk-sit/actions/runs/52710460518) 在 macOS、Ubuntu、Windows 通过隔离安装、端口冲突、三站页面、管理员登录、进程异常重启、保留数据、停止与自启动恢复命令。macOS 和 Ubuntu 实装用户专用 Python 3.12.13，并验证 TLS 证书错配拦截、三站 HTTPS 和恢复本机 HTTP。Windows 本机离线安装、三站 HTTPS、局域网自动选择、指定私网 IP、Host 拒绝、恢复本机及清理监听通过。复测入口 `scripts/smoke_web_deploy.py`，本机日志 `docs/evidence/2026-12-30/web-upgrade/`，详见[运行手册](../../runbooks/web_one_click.md)。

范围为单机部署工具。已检查三平台启动配置和实际恢复命令，未在用户机器上注册任务或重启系统。未实测用户 Mac 跨设备 VPN、外部 DNS、无 Python 的 Windows 安装路径，未开放公网或改动生产服务。

### 2026-12-30 Web 单机一键部署

**P7-WEB-DEPLOY · DONE**　基线 `2689a2a7`。根目录 `Deploy-WebOneClick.bat` 支持管理端及可选三站，检查端口、Python、磁盘和依赖，独立安装、启动、检查实际页面、复用、停止和重启。Windows Python 3.14 下联网及离线全新安装均通过，Chrome 登录和三站页面回读通过。脚本 `scripts/smoke_web_deploy.py`，本机证据 `docs/evidence/2026-12-30/web-deploy/`，见 [运行手册](../../runbooks/web_one_click.md)。本机已有 Python，未在无 Python 的机器上实装 WinGet 分支。本轮不含生产环境部署。

### 2026-12-30 开发者平台公共组件

**P7-DEV-UI · DONE**　基线 `6e8bd46e`。统一项目、交付、运维、平台、个人工作区与权限配置的导航和常用组件。旧的重复资源引用由 60 个对照场景合计 17 次降至 0。Chrome 复查 62 个场景、四个弹层，50 条路由六宽度通过。340 项测试与 9 个子测试通过。验收按 [P7 设计系统](../../design_specs/p7_design_system.md) 本轮组件清单，保留拓扑和编辑器专用布局。证据 `docs/evidence/2026-12-30/portal-style/index.html` 仅本机。未调整玩家端或 Jenkins 实例跟踪。

### 2026-12-30 开发者平台旧入口清理

**P7-DEV-ROUTES · DONE**　基线 `21b3dc3c`。仅开发者平台。移除 16 个旧页面地址、19 条旧接口路径（20 个方法），停止无详情参数的渠道构建跳转。已登录管理员逐条验证 404，未发现当前站内调用。保留按项目审计、发布单草稿、构建详情、Jenkins 运维与拓扑绑定 API。历史书签、已存通知和外部脚本不迁移。

- `tests/test_p7_01b_project_routes.py::test_removed_portal_routes_are_absent` 对照实际路由、HTTP 状态和 OpenAPI。隔离回归 340 项与 9 个子测试通过。OpenAPI 剩余 633 条路径、702 个操作。
- Chrome 本机隔离站点运行 `platform_browser_gate.py --roles / --infra / --notifications / --matrix`、`workstation_browser_gate.py` 与 `topology_browser_gate.py --entries`。验证 5 个角色共 65 个访问场景、50 个入口各 6 档宽度，覆盖版本定位、详情切换与刷新、失效拦截、抽屉重选和写入回读。
- 本机证据在 `docs/evidence/2026-12-30/portal-cleanup/`，入口表见 [entrypoint_map](../entrypoint_map.md)。未改玩家门户、论坛、公共端、服务器框架、Agent、客户端、Jenkins 实例及跟踪。此前各阶段的独立验收状态不变。

2026-12-28 · 回退点 `4ccbc15b` 与 `aa5ce8f0` 同树，已推送 newVersion。以下是本批索引，复用旧 ID 的证据，不累加旧表数字。历史验收不覆盖当前回归。

2026-12-29 按用户要求，本轮只处理开发者平台。04E 玩家门户、论坛及公共页暂缓，不计入本轮交付。保留原计划编号和待验收条件。04B 已验收，当前先验 04C，再按 04D、05A、05B、06A 的开发者平台范围逐项复查。01C 和 06B 的外部证明单列。

### 开发者平台验收进度

**2026-12-30 本机限时复核**　范围内 14 阶段，7 DONE、3 PARTIAL、4 BLOCKED。04E 暂缓。代码 208fb7b2 已推送。仅本机证据，未签生产验收。索引位于本机 docs/evidence/2026-12-30/p7-local-review.html。

- 04C.2 PARTIAL。七副本、缺版本拒写、双库并发、真实启停与七节点回读通过。还差四态画布与弹层的间距、字形和控件状态核对。04C.3 本机联调 DONE。
- 04D.1–6 PARTIAL。roleStrict2 五角色 70 条权限检查通过，matrixStrict2 的 50 条路由六档通过。设备、任务、审批及产品写入检查已见下表。成员和账号权限列、设置和审批筛选、任务工具及编辑器状态仍有视觉差异，需逐屏核对其余角色反馈。
- 06A.1–3 PARTIAL。suite152 为 310 项与 9 子测通过，2 条外网和论坛入口弃用警告。当前代码的 54 个指定场景三档共 162 次通过，见 final208f-audit 与 06A/all-routes.html。35 组设计对照可读，平台 30 组中两组整屏零差异。未证明全部按钮、交互态、性能和严格视觉通过。五组浏览器并行时一次角色导航超时，维持原时限单独复测通过。详见两份设计规范末节。
- 01C.2、04D.2 真机部分、05A.4、05B.2、06A.4、06B.1–4 BLOCKED。外部执行机和发布配置、签名构建与真机渠道回执、生产恢复比对签字、三组真实用户试用、获批集群实测与上线决定另列。本轮没有改动 Jenkins 实例或跟踪范围。

2026-12-29 续作基线 `b83d0e7`。重新盘点得到 946 条注册规则、166 个页面或跳转候选。04C、04D 分别为 18、75 个候选，按入口核验，拓扑列表和画布在扫描中归入 04D，按实际业务计入 04C 一次。

| 计划 | 状态 | 已实测 | 还差什么 |
|---|---|---|---|
| 00、01A、01B、02、03、04A | DONE | 入口台账、建项、权限、样板与组件、最小工程真实 Android 首包及失败重试 | 证据在下方原编号表 |
| 01C | BLOCKED | [7393188 推送](https://github.com/luoluo230/apk-sit/actions/runs/52539885889) 四项通过，newVersion 已要求这四项检查，管理员保留直推权限。[PR #1](https://github.com/luoluo230/apk-sit/actions/runs/52540671775/job/162557351464) 五个无效证据用例失败时 mergeable_state 为 blocked，修复后本机 181 项及 5 子测试通过 | [同一 PR 修复后](https://github.com/luoluo230/apk-sit/actions/runs/52541178473) 四项通过且 mergeable_state 为 clean。01C.1 DONE。[27813cb 六组新增 Chrome 流程及四项必需检查通过](https://github.com/luoluo230/apk-sit/actions/runs/52582901643)。01C.2 BLOCKED。[手动集成](https://github.com/luoluo230/apk-sit/actions/runs/52540559684) 配置检查失败，仓库级执行机、变量和密钥均为零，[68970fe 常规四项通过](https://github.com/luoluo230/apk-sit/actions/runs/52542078748)，[手动任务](https://github.com/luoluo230/apk-sit/actions/runs/52542094099) 的十线程发布、三类签名通知与回滚指针均通过，缺受控 Windows release-integration、四项变量和 RELEASE_GATE_GAME_KEY |
| 04B 版本与管线 | DONE | 版本组、版本、计划、验收写回、详情及编辑和下载直达链接 | 双渠道 8 个入口、构建时间和步骤状态均已复验 |
| 04B 构建与下载 | DONE | [同一项目开发环境 Android 双渠道实测](../../design_specs/p7_pipeline.md#双渠道打包与下载) 任务 #8 和 #9 各自验签、下载和字节核对通过 | 限隔离测试包 |
| 04B 发布与回退 | DONE | 隔离环境审批、取消、发布、灰度、验证失败、回滚及历史包验证。在线发布和离线拒绝见 `01cb2f1` | 生产发布归 06B |
| 04C 运营与运维 | PARTIAL | [拓扑 Chrome 复验](../../design_specs/p7_topology.md#2026-12-29-chrome-复验)：旧链接、手动重选、拖动保存、模式锁、断网恢复、四角色。双部署 GM 暂停、恢复、拒写和审计，隔离 Agent 派单，开发环境单网关 Chrome 启停及独立探活、跨项目导入拒绝、七节点实服画布下发、Unity 编辑器握手、模板添加与端口容量、日志导出与审计保留、Agent 实测往返时间、项目及环境级查看与维护隔离、过期记录条件删除。总览、执行、诊断、治理四角色，冻结撤销与回读、审批重试、领取时过期拒绝及直连断网失败，见 canvas37、workstationN、live12 和 227 项回归 | agentReal8 再验本机在线 Agent 启停和七节点。canvas44 七档遮挡检查与手动布局重载通过。manager7 验证四套蓝图、复制、替换、追加、分页、回焦与失效来源移除及重选，canvas61、inspector12 验证属性、监控与派单。gmroles5 与 gmstandaloneRoles5 已验玩家、钱包、邮件、活动、分析和审计四角色。realm5 已验本机区服增删改、跨环境隔离及服务离线判定。canvas47 已验 GameServer 与 Agent 告警四角色，notice6 已验双部署仅广播、写入开关、停服断线通知及重启，notice7 复验双部署、真实进程和 Unity 握手，canvas51 已验四角色和断线恢复，diagnostics8 已验告警隔离、筛选导出、节点详情键盘访问与精确跳转，七行表头对齐，actions8 和 canvas55 已验默认切换、失效拒写、审批状态、换单和冻结。notice8 再验本机在线编排、公告、写入开关、重启与 Unity 握手。canvas56、inspector3 已验属性栏、失败隔离、分组备注清空及探活重试。inspector9、actions10、canvas57、suite92 已验跨环境隔离、启动重启审批、冻结及准确入队，inspector11、actions11 验证已入队回执、断网刷新和事件一致。notice10 及 restart2 另验七节点、Unity 和单节点双会话重启。maclient 19d94ca7 修正控制台误报 PID，实测 19724→37092→停服。restart3 再验 14088→22732→停服。actions14、inspector14 与 canvas63 验证变更单隔离、预检回执、冻结和六档治理卡片。canvas67 已验节点网格、缩放中心、对齐防重叠与重载，manager8 已验失效重选。restart4 本机网关 10780→364→停服，七节点保存、Unity 握手、双部署公告及写入开关复验。sampling9 修复 UTC 偏差、无上报借用门户负载、查询增点与断网仍显示在线，restart6 核对实机网关 PID、37.14 MB 进程内存与 19 条心跳记录。04C.2 已验 queue2、restart7 及 manager13 的排队与探活分离、跟踪重试、蓝图延迟与失败重试。transport6、canvas71、manager14、queue3 修正并复验标题、汇入线、撤销、行距和小地图定位。inspector18 已验节点部署队列、范围隔离、迟到响应与通信地址双向保存。pgRecords4 双库跨页通过。远端 52622575009 的删除命中失败已在 transport7 增强复验，inspector19 复现保存失败窜色，inspector20、transport8、canvas74 复验预览隔离和只读锁定，transport9 复现原生滚动后点击落到页头，transport10 修正偏移与角色图形。canvas75、queue4、restart9 验七档、状态与实机重启 37740→20388→停服，8468caa 的 52625804470 及 1b21220 的 52627057703 各四项 CI 通过，actions19、inspector22 与 canvas77 实测风险分析、目标重选、关联视图、队列故障回读及四角色。maclient 3a60b53c 与 rate2 验真实心跳，60 秒请求数独立于延迟采样上限。[7082b92b 四项常规 CI 通过](https://github.com/luoluo230/apk-sit/actions/runs/52631100975)，manager15 复现读取失败后分页重现旧记录，manager18 十档复验原地重试、跨会话删除后强制重选、项目显示与实际提交及四行表格，canvas78、transport11、inspector23、suite125 通过。[2de9dd55 四项常规 CI 通过](https://github.com/luoluo230/apk-sit/actions/runs/52658035273)，manager19→23 实测切换环境时禁止隐式创建，明确不复制后仅写入 testing，开发环境 11 条不变。canvas79、suite126 通过。[5ea70703 常规 CI 通过](https://github.com/luoluo230/apk-sit/actions/runs/52658660781)。deviceGroup1→4 复验设备组切换、旧响应及跨会话写入冲突，agentNew1、suite129 通过。deviceGroup5→7 拦截同编号覆盖、并发创建仅成功一次，列表和详情变更控制端口不改游戏端口。agentNew2、suite130 通过。deviceGroup8→11 实测控制面单选绑定、并发同名服务冲突与读者禁写。transport13 复现刷新移除点击目标，14、15 复验连线可选、拒删、撤销及保存，canvas80、suite132 通过。deviceGroup12→15 验待执行 207 条计数、断网不报零、真实零及旧响应拒写。sampling10 和 suite133 通过。rate6、7 实测启动审批前无任务、审批后真实启动，queue4 验混合结果分开计数。agentApproval1、2 通过重启和服务审批、并发同单、领取与真实状态，approval135 验 24 项。agentApproval3 验统一弹窗与领取，rate10 实测启停审批、重启、停服、七节点下发及实时读回。分段复测 gm13 验两种部署广播，unity12 验 maclient ff877963 冷启动握手。queue7→11 验探测失败不等于停止，probeLive2 验停止待批的进程与握手，批准后停服。待远端复验及四态对图 |
| 04D 平台管理 | PARTIAL | [真实管理入口](../../design_specs/p7_platform.md) 双会话改权与移除，真实 Jenkins 临时节点断连和恢复、渠道、设备、系统设置、审批、双库并发任务移交与消息分页回跳、编辑器回读，50 个入口六档，94 条候选逐条核对（matrix39、roleD12、gm24、gmstandalone24、canvas68），74 条有访问或下载等证据，20 条有明确边界 | 04D.1 已验降权拒写，api_users_transfer.py 实为 CSV 导入导出，matrix17、directory3 已验重复行、密码、导出、倒序响应、写入失败及删除，任务移交另有回读、04D.2 settingTest4 七档及 pgSettings2 验证通知开关、双进程更新与撤权，真机构建归 06B、04D.3 approval-board7 四会话与三项目，回退独立复核、延迟提交及断网重试，pgRecords3 双库并发，records11 验 57 行 CSV，auditBoard4、5 的 20 条样本场景整屏差异 0，已验无效日期与下载撤权，审批仍有差异、04D.4 task-controls5、matrix28 已验任务失败重试、筛选、批量操作、附件撤权、消息跨页标读，knowledge18、matrix31 已验文档模板、分类筛选、收藏、报表双表翻页与多项目环图，reference14 有差异、04D.5 editorBoard5 八模块对照差异 3,420 像素，editor15、edHome7 已验三栏、本地产品图文、主推回退、首页两种布局与跳转，严格对图有差异。04D.6 role7 已验五角色和导航撤权。matrix34 再验 50 个入口，roleD9 另验五角色导航与图标解码，mixedNotice2 复验消息重试，memberBoard7 和 directory6 增加七名成员与 18 个账号。roleD10、matrix36 复验导航及宽度，shellCheck9 的审批、消息页无未读时顶栏与侧栏零差异，notificationBoard1 的 17 条消息正文零差异，含身份与真实提醒整屏差异 634 像素。tasks6、task-controls6、matrix38、roleD11 和 workstationP 已验，knowledge20 已验历史分类保存与筛选、文档权限、报表与分析隔离。docDemo4 仅权限操作区存在差异。reportBoard6、7 六模板场景全屏差异 0，knowledge23 验下载回读、翻页、撤权，matrix46 再验全部 50 入口，[a5252b7a 常规 CI 通过](https://github.com/luoluo230/apk-sit/actions/runs/52659352616)，reportBoard14 实测扇区联动、小文件单位、窄屏完整排行和趋势，knowledge29 实测撤权及 5002 条导出，[fc20be67 常规四项通过](https://github.com/luoluo230/apk-sit/actions/runs/52659900906)，tc16→18 复验失焦后首次勾选、选中数量和批量操作，tasks8 实测翻页清空、流转及撤权，[9a1d0a78 常规四项 CI 通过](https://github.com/luoluo230/apk-sit/actions/runs/52656874197)，settingTest14 验存储锁定、取消与九档无横滚，pgSettings4 验双库及恢复，仍待其余场景严格对图 |
| 05A 数据与生命周期 | BLOCKED | 三入口、发布与回滚事务、双库恢复、双进程 | 双库直发与撤下已复验，待生产恢复签字及差异证明（签字册第 3 页） |
| 05B 维护 | BLOCKED | 发布模块 9 处拆分、启动及恢复手册 | 05B.2 `495e1cb` 与 workstationM 已验版本组隔离、三条历史归档、轮询、304、SSE 和 Chrome 详情。尚需实机构建回执归 06B，05B.3 已复测审批隔离、取消、冻结、过期派单及断连，开发者站编辑器见 editor6，canvas40 复验运维四角色、Agent 详情九标签与六档宽度、取消与恢复轮询。gm22、gmstandalone22 验证 GM 双部署页面恢复，matrix14、editor8 验证编辑器取消与双击只写一次。05B.3 DONE。05B.5 按用户范围 DONE，盘点及临时实例还原逐文件比对，保留实例与跟踪 |
| 06A 验收 | PARTIAL | 样板 21 组对照，工作台和发布流程六档浏览器检查 | [新增 15 屏正式图](../../design_assets/p7-platform-designs.pdf)，50 入口六档已复测。reference30 的 15 屏与 15 组补充场景中，报表六模板及操作日志 20 条场景整屏均为 0 差异，余 28 组有差异。matrix45 复验 50 个入口六档，系统设置补充图差异 78,997→18,222，动作执行预检场景整屏差异 187,916→79,085，消息正文差异 15,691→0，文档中心正文差异 20,591→2,232。七人项目成员页正文差异 93,342→2,963。18 个入口核心任务性能对照见 p7_projects.md，另 50 入口各三种环境对照见 p7_platform.md。surfaceBefore1 与 surfaceAfter1 各 150 次，出错 12→0，限速中位数增加 85ms。另测五入口各三次及账号行可见时间，acctB/C 资源 47→40，限速 2175→1863ms，接口 503→531ms。surfaceCurrent3 的 150 次重测未发现错误、溢出或重复请求，49 个可比入口限速中位数 2029→1741ms，仍有个别回退。Agent 详情单次 3640ms，agentRepeat1 复测五次 196–224ms。navTrial2 操作日志、项目文档及拓扑列表各三轮中位数均减少。待严格对图、其余页面及三组各五名实际用户任务记录 |
| 06B 上线决策 | BLOCKED | 本地演练证据已按项目存档，[六页生产签字册](../../runbooks/p7_production_signoff.pdf)及[可填写版](../../runbooks/p7_production_signoff.html)已核对分页，未签署 | 生产签字、真机及集群实测 |

以上为原阶段的分项，不重复计数。04E 按用户要求暂缓。

### 开发者平台剩余工作与外部条件

2026-12-29 追加确认。04C 与 05B 采用本机真实进程，04D 与 06A 自行制作正式稿，01C 自行推进，生产签字提供核验表及材料。04E 继续暂缓。PARTIAL 表示还有本地可执行的开发或验证。BLOCKED 指该项剩余验收需要外部记录、权限、设备、正式素材或人员。以下按实际验收条件拆分，同一证据只计一次。

| 编号 | 本地可继续做 | 需要补齐的外部条件 |
|---|---|---|
| 04C | PARTIAL。04C.2 multiCopy2 连续七次复制、修改与重载通过，topoRace5 拒绝缺失版本，topoSQLite3 和 topoPG2 双进程验证通过。transition4 本机启停重启、审批与七节点回读通过。04C.2 transition1 复现启动中切模式成功，transition2、3 两轮本机真进程拦截启停中的编辑、禁用、删除和改绑，停服后恢复编辑并回读，七节点通过。topoRace1 复现旧窗口覆盖，topoRace4 验同版本 8 个请求 1 次保存和 7 次冲突，topoSQLite1、topoPG1 各验双进程同图及独立图各 5 轮。disabled1、3 复现禁用后仍能发起审批、旧稿覆盖开关，disabled4、5 验单启、审批和全图启动拒绝，保留停止预检和恢复后重启。modeRisk1、6 复现旧窗口误写与解除锁定，modeRisk7 实测运行、测试各 16 个入口拒写，双窗口保稿和显式解锁，canvas88、suite139 通过。nodeBlock1 复现测试模式复制 500、禁用改图，nodeBlock4 复现透明提示挡保存。nodeBlock5 已验两模式拒写、复制防重、改名、禁用和恢复、源节点不变。transport24 两档说明框下余 22px，canvas87 七档和权限通过。四张参考图均在库，04C/transport16、manager25、canvas83 已核对点阵、标题、管理弹层和真实脚本。canvas61 验证上下汇入与点击命中一致、七档遮挡及四角色。三态日志跨度、管理弹层比例与四行操作已验，gridOld1 复现工具网格错位，canvas86 已验锁定 75% 的三态坐标，transport19 验运行卡分区与键盘展开。仍有字号、工具栏、属性栏与弹层间距差异。04C.3 双部署 GM、区服、GameServer、告警已验四角色，notice6 已实测仅广播不改变写入及网关状态、单网关断线通知和重启。04C.3 本机联调 DONE。sampling9 已验详情、列表、设备与环境概览同源，两次心跳仅两条历史，断网消隐 15.21 秒并恢复。restart6 实测 maclient b0f029fa 的真实进程内存、平台和重启 | DONE。用户确认本机为本轮实机。在线 Agent 启停、双会话审批、断网恢复、七节点下发与 Unity 握手见 agentReal7。多机容量归 06B |
| 04D | PARTIAL。04D.3、04D.5 recordStrict1、prodStrict1 验漏传标识拒绝，审批及产品丢失响应重试只写一次，产品缺版本修改与删除均拒绝。04D.2、04D.4 deviceStrict3、taskStrict2、controlStrict2 验设备及任务七种写入缺版本均拒绝。deviceStrictDB、taskStrictDB、strictSQLite、strictPG 复验双库并发及移交。apiStrict1 验 738 个接口定义及文档恢复。04D.5 productReceipt2 复现响应中断重试新建两条，productReceipt4 验三种保存重试、独立同名及六并发仅一条、编辑版本不变和删除冲突。04D.4 taskRace2 复现旧窗口覆盖，taskRace4 和 taskDB1 验两窗口保稿、单删和批删冲突、双库各 10 次只接受 1 次同版本修改。04D.3 lostReceipt1 复现丢响应重复申请，lostReceipt3、approval-board8、approvalDB1 已验证重试回原单、通知和审计各一次，双库各 12 次同标识并发。04D.6 apiLocal2 验证外部组件不可用时的检索、重试及压缩，apiLocal3 和 products8 已补验生成目录的素材预览和分段响应，现为 668 路径、738 操作，弱网单样本 6245→2204ms。04D.6 memberBoard11 和 headLong6 已复测当前页标题、搜索与切换器，双账号各 14 档。roleD13、matrix48 复测角色和 50 入口。04D.5 prodOld1 新建先上传后保存返回 404，products7 已复验封面、画廊、视频、重试与两窗口冲突，productsDB1 双库并发通过。04D.6 个人工作区 wsOld1 复现中文账号新增笔记重载丢失、上传 500。workarea4 复验中文双账号隔离、笔记与书签、文件下载回读、重名保护和失效链接，wsDB1 双库各保留 12 条并发新增。04D.6 searchUI2、directorySearch1 已验搜索模块及项目撤权、六类链接与六档，searchDB1 双库各 804 单。04D.1 动态模块权限已复验换人、拒绝旧响应、CSRF、写后回读及报表 403→200→403，见 rbac1、directory12。账号创建和 CSV 并发防覆盖见 accountRace1（8 轮）、directory11、accounts135（23 项）。04D.1、04D.6 已验五角色 70 次项目访问及 20 次全局访问、撤权、七档顶栏和移动端切换，导航另验 55 个目标，见 role7、matrix28、directory3、records6 和 settingTest1。api_users_transfer.py 的两个 CSV 路由与独立任务移交均已核对。94 条登记见 p7_surface_inventory.md，仍待严格对图与其余操作回归。3a66178 已归档 15 屏设计与对照工具，首轮比对存在可见差异。04D.4 knowledge24 复现 CSV 少两条，knowledge27 和 reportBoard10 实测完整 5002 条明细、构建记录去重、项目和日期隔离。taskStatsLive2 已验完成与作废分别计数、跨项目拒绝和测试环境往返，taskScope1 十条路由检查通过。已验 task-controls15 任务环境、日期、失效重选和 4 任务 10 评论，records13 复核审批列表双页码重载。reports31 和 knowledge32 复验导出后独立页码与明细、文档跨会话撤权和历史筛选。knowledge12 已验文档收藏隔离、报表双表翻页、撤权、分析图表与导出，见 p7_platform.md | BLOCKED。04D.2 真机构建归 06B。04D.3–5 视觉稿转本地 PARTIAL，不能以运行截图代替 |
| 05A | suite147 实测在线 SQLite 备份、恢复及 9 类无效归档拒绝，备份写入前也检查路径。开发者入口与归档共消除 18 条弃用警告，另两个入口在本轮范围外。双库竞争、故障回退、迁移及恢复已在隔离环境复验，见下方原编号 | BLOCKED。05A.4 等待同批生产备份、恢复比对和运维签字，关联 06B.1 |
| 05B | DONE。05B.3 已验 Agent 页面释放与重复请求、GM 双会话恢复与编辑器取消及重试。05B.5 按用户要求不变更跟踪 | BLOCKED。05B.2 真机回执归 06B.2 |
| 06A | PARTIAL。06A.3 gzip1 冷加载搜索页 24 份静态资源正文 142103→40962 字节，recheck-base、current、gzip 5 入口各 3 次限速，改前到改后就绪中位均降低，deviceStart1 复验设备列表首屏无额外 GET、读写权限与断网恢复。dev-embedded 限速三轮列表可见中位数 2049 ms，dev-compressed 为 2358 ms。06A.3 同版本入口检查 DONE，15233da3 下 joint1523-0 至 3 共 54 场景三档 162 次通过，含 2 个 JSON、48 个页面或跳转、另 4 个场景。逐项见 2026-12-30/06A/all-routes.html，未覆盖表外按钮。suite136 发现素材预览未计入接口定义，更新后 suite137 通过 301 项和 9 子测。06A.3 画布脚本压缩和重载验证见 asset1、transport20。topoLoadBefore1、topoLoadAfter1 弱网单次 3907→2940ms。06A.3 residual1 补齐原来未纳入操作检查的 7 条，含 3 个别名、2 个只读 JSON 与 2 个隔离 Jenkins 页面。50 路由和 4 个另测场景三档计 162 条检查，分两批，见 06A/all-routes.html 和 residualCheck1，不等于全按钮或视觉通过。06A.3 增补 29 个操作场景，extraAction1 及 extraFix1 发现测试设备取消、节点首次切换重复请求、拓扑绑定关闭失效。绑定已复验 drawerPass1 与 extraFix2，设备已复验 deviceDialog2 和 deviceDB1，节点切换、只读运行节点、移除与读回见 infraSwitch2。mainActions2、navActions2、extraAction3 共 47 个场景三档 141 次通过，见 06A/interactions.html，仅覆盖每入口选定操作。追加 29 项的同机对照见 extraBefore2 与 extraAfter1，三档各 10 个旧版场景未通过，新版 87 次通过。06A.1–3 已核对 reference30 的 15 屏和 15 组补充样本，运维总览正文差异 67,664→3,692，实机七节点单探针场景差异 17,248，分析补充图差 109,857→20,234 像素，任务补充图仍差 58,784 像素，已补六入口同机各 30 次操作和另 12 个入口各 60 次操作、请求、弱网、键盘和 200% 缩放实测，见 2026-12-30/06A。拓扑稳定期 24 次选中脚本中位 56.4→21.1 ms，首轮回退未重现，1,002 账号三次筛选清空中位 464→39 ms，待验其余操作及逐屏视觉 | BLOCKED。06A.4 需产品组织三组各至少 5 名真实用户，不能用自动化代替。已提供[空白记录表](../../runbooks/p7_user_trials.xlsx)和[七页打印稿](../../runbooks/p7_user_trials.pdf)，第 1 页为主持人说明、2–4 页为各组记录、5–7 页为独立任务卡。Excel 只读副本已验空值、重复编号、缺失证据、独立率及均时，真实记录仍为零 |
| 01C | DONE。01C.1 已配置 newVersion 四项必需检查。已有失败和修复后恢复记录，见 [失败](https://github.com/luoluo230/apk-sit/actions/runs/52529114254) 与 [复验](https://github.com/luoluo230/apk-sit/actions/runs/52530388541) | 01C.1 DONE，newVersion 已核实四项必需检查、PR #1 拦截与恢复。01C.2 BLOCKED，手动运行 52542094099 通过四项常规检查（PostgreSQL 在连接重置后重跑通过），外部配置检查与 release-readiness 失败。缺隔离执行机、四项变量、密钥和真实签署证据 |
| 06B | maclient 8863c965、b284d61b 与本机编排 04C/agentReal7 已联调。C-P1-2 保留生产配置和真机核验。生产验收不以本地测试抵扣 | BLOCKED。06B.1–4 需生产签字、真机签名构建及发布回执、获批多副本和十万并发实测、上线决策 |

### 原计划全表

原计划 15 个阶段中，7 个 DONE、4 个 PARTIAL、4 个 BLOCKED。排除用户暂缓的 04E，本轮有 3 个阶段可继续本地推进。旧表的 10 行 BLOCKED 分属以下两组，每行仍保留独立验收要求。

| 需要谁提供什么 | 旧表 ID | 行数 |
|---|---|---|
| 运维在同一批生产变更记录中逐项附检查结果、迁移与恢复记录及签字，见[签字队列](OPS_SIGN_OFF_QUEUE.md) | COMM-P0-1、GAP-P0-01-SEC-02、W-P0-1、W-P0-2、W-P0-3、W-P0-5、OPEN-2026-11-10-01、OPEN-2026-11-10-02、OPEN-2026-11-10-05 | 9 |
| 容量负责人提供获批的 L 档集群并实测 10 万并发达到阈值 | GAP-P4-02-L-LOAD | 1 |

GAP-P0-02-S6-01 和 OPEN-2026-11-10-04 已转 DONE。[远端 PostgreSQL 与双进程实测](https://github.com/luoluo230/apk-sit/actions/runs/52472499355/job/162327287267)已通过。运维签字和真实集群实测仍各自验收。

| ID | 范围 | 状态 | 实证 / 解除条件 |
|---|---|---|---|
| P7-00 | 基线、问题映射、依赖 | DONE | [四入口台账](../../design_specs/p7_surface_inventory.md)，`py -3 tools/p7_inventory.py`，942 注册规则、165 页面或跳转候选；用户及性能实测归 06A |
| P7-01A | 建项三入口后端 | DONE | `13323d1b` 六组合、预检、失败补偿和重试。前端 `db6fae03` 已传模式，Chrome 验证向导双模式写入与 CSV 部分成功重试。真实首包归 04A |
| P7-01B | 角色与环境路由 | DONE | `65b88c2d`，`test_p7_01b_project_routes.py` 四角色、双模式、双环境及拒绝写入；外部网关写入需 `GAME_OPS_SERVICE_ID` 明确绑定，真实执行归 04C |
| P7-01C | CI | BLOCKED | [5e44939f 远端快速与 Web 检查](https://github.com/luoluo230/apk-sit/actions/runs/52452936386) 通过。集成任务在推送时跳过，不计入生产验收。[d44d71c1](https://github.com/luoluo230/apk-sit/actions/runs/52466734183) 远端三项通过。[7755b6f 远端四项](https://github.com/luoluo230/apk-sit/actions/runs/52474897242)通过。01C.1 见 PR #1 失败拦截和修复恢复，外部任务仍需 release-integration、MACLIENT_ROOT、RELEASE_GATE_BASE_URL、UNITY_PATH、RELEASE_EVIDENCE_ROOT、RELEASE_GATE_GAME_KEY |
| P7-02 | 全站样板 | DONE | [四组 15 屏及规范](../../design_specs/p7_design_system.md) 记录产品于 2026-12-28 确认 `88239317`。批准范围限设计基准，浏览器验收归 03 |
| P7-03 | 组件与反馈 | DONE | [项目](../../design_specs/p7_projects.md)、[发布](../../design_specs/p7_pipeline.md)、[GM](../../design_specs/p7_gm.md)、[下载](../../design_specs/p7_mobile.md) 有浏览器记录。[323b75fa 远端验证](https://github.com/luoluo230/apk-sit/actions/runs/52457302387) 五组 Chrome、增量原生弹窗和样式引用检查通过。发布详情接口在 CI 耗时 6.6–7 秒。6153a6ac 管线三屏新增 27 处位置与尺寸断言，临时环境验证历史、日志及跨项目拒绝。用户允许轻微渲染差异。五组 Chrome 复核 21 对画面、23 区域，样板视觉及组件异常检查通过。版本页已接入 PortalTask，workstation_browser_gate.py 验证断网、重新查询、无采样、保留有效时间和终态刷新。555 项通过，2 项另在临时服务通过。样板报告见本地 docs/evidence/2026-12-29/P7-03-task，在线构建归 04A |
| P7-04A | 工作台和首包 | DONE | 隔离 SQLite 实建及重复 ID 恢复已验证。独立最小 Unity 6000.3.15f1 已构建 20,054,739 字节开发 APK，apksigner v2 通过。Chrome 向导经独立 Jenkins P7Smoke 实测无节点 400、恢复、任务 #5 失败及日志、同单重试 #6 运行和刷新，下载 20,055,023 字节与 Unity 输出一致，v2 验签通过。记录见本地 docs/evidence/2026-12-29/P7-04A。13768528 [工作台](../../design_specs/workstation_ui_system.md) 通过 Chrome 六档宽度、六项跳转、最近项目与收藏、权限、键盘、空态、展开收起。工作台和首包的验收限本机开发场景 |
| P7-04B | 发版主轨 | DONE | `36401bf8` 验证版本组、版本、计划、验收写回。隔离 Chrome 已验证缺回滚基线拒绝与重试、版本详情、编辑和下载深链、同名版本隔离与交付线恢复。[控制台](../../design_specs/project_release_console.md) 已验证六档宽度、保存失败拦截、跨环境批次拒绝、深链与取消审计。[发布单详情](../../design_specs/release_order_detail_p19.md) 隔离 Chrome 已验六档宽度、只读拒写、审批、发布失败、重新预检、取消、10% 扩至全量、清单缺失拒绝验证、历史包恢复与审计、恢复后文件下载验证及客户端真实查询。新增本机 WebSocket 网关和预置审批单的浏览器实测，在线允许发布，离线拒绝并保留生效包和原绑定，刷新保留节点日志。双库各 14 项、570 项回归与临时服务 2 项通过。独立 Jenkins 实测两渠道构建与下载通过。8 个入口均指向正确的渠道和版本。打包时间修复见 8a74d30。按两条 Jenkins 记录复验起止时间、APK 步骤成功、其余步骤未上报、不显示无依据的百分比。详见[管线验收](../../design_specs/p7_pipeline.md#双渠道打包与下载)。scripts/local_release_smoke.py 在临时服务验证发版详情、控制台、启动与本地资源目录，非外部实发 |
| P7-04C | 运营与运维 | PARTIAL | `c49281d` 集成与独立 GM 暂停、恢复、审计及跨服务隔离。管理员和编辑者实际停写、恢复、访客校验以及只读拒写通过，双部署各 6 条审计。真实 Agent 与四角色已验，notice7 复验同机七节点、双部署广播、停服、重启及 Unity 握手，配套 maclient 57ab93b9。04C.2 对图仍有差异。本机拓扑启停已移除按进程名、端口、磁盘 PID 终止服务的路径。仅允许当前门户进程按项目、环境和拓扑操作自身持有的本机子进程，门户重启后需原服务管理器处理遗留进程。tests/test_local_process_ownership.py 实测跨范围拒绝、旧句柄和无关监听进程保留。tests/test_server_planes_ops.py 已验证失效拓扑的启动与远端启动均返回 409，未发到默认拓扑。scripts/agent_dispatch_cases.py 实测 4 个隔离 HTTP Agent，同名服务分属两个项目和两个环境，Chrome 通过 actions/execute 派发健康检查，并发领取只有一份，实际访问 /health 返回 200，结果写回 agent/jobs。冲突注册、越界领取、未领取回传、过期批次、重复及终态回写检查通过。隔离客户端不代表生产 Agent 或集群验收。`d28b99e`、`a5d0c87` 已复验隔离画布、选择器、旧链接与手动布局，严格对图差异见 p7_topology.md。maclient 本地 d6e59134，隔离 MongoDB、Memurai、GameServer 七节点，Chrome 保存读回、七类非法下发、Unity 6000.3.29f1 解析响应与真实握手见 04C/live2.log，复测见 live4.log。canvas18.log 验证绑定 Agent 两次 HTTP 实测延迟、缺样清空、跨拓扑运行记录拒绝和非法链路段阻断，workstationD.log 验证发布、停服和四 Agent 派单。本机在线编排通过，见 agentReal7 和 maclient b284d61b。发布包及移动设备归 06B |
| P7-04D | 管理与编辑器 | PARTIAL | `92a92b7`、`d5e7436`、`5cf3e2d` 与 matrix22、role5、directory3、records6、pgRecords2、pgSettings2 已验双会话权限、配置、编辑器、CSV、过期与双库多进程审批、详情消息回跳、文档和报表，见 p7_platform.md。余项按上表 04D.1–6 |
| P7-04E | 玩家门户与公共页 | PARTIAL | `e24f638b` 合站及分站下载、失败恢复与计数。仍需论坛、跨门户、双布局、错误页及真机安装 |
| P7-05A | 应用与数据边界 | BLOCKED | `tests/test_p7_app_factory.py` 验证三入口、独立 BaaS、并发跳转、会话及同进程任务防重。`scripts/storage_rehearsal.py` 隔离 SQLite / PostgreSQL 17 六表迁移、追加事件、钱包回滚和恢复通过。发布单创建、编辑、状态流转、详情和审批已独立仓储，双库覆盖旧状态拒写、审计回滚、重复超时扫描与按审批 ID 回调。玩家会话、钱包与订单已提取仓储，80ffb018 覆盖嵌套事务、并发扣款、发货失败及堆叠上限回滚，双库各 10 项。灰度暂停和扩量改为线上包、订单、快照与审计一次事务，双库各 11 项覆盖过期、审计失败和所属交付线变化。发布单回滚由仓储校验当前线上包、目标历史包及原发布单，同一事务切换交付线并写两侧审计。双库各 12 项覆盖旧批次拒绝和审计写入失败回退。项目仓储改用应用的数据库入口，避免重复加载后并发迁移同一字段。8 线程同时初始化、558 项回归、2 项临时服务、双库各 12 项通过。发布切换已拆入 repositories/release_publication.py。SQLite 与 PostgreSQL 各 13 项，含两单争用同一前序包仅一单写入、事件失败整单回退，两个 HTTP 进程读写及六表恢复通过。Chrome 旧包确认被拒后审批状态保留。2026-12-29 直发、撤下已拆入 release_scope_changes.py。两库各 16 项，两个直发及直发与撤下竞争各仅一方写入。模拟写入、审计失败复核原状态。platform_browser_gate.py 实测越权、缺单、错误单、过期撤下、重复操作、取消和确认，版本页与下游回读均已下线。扩展回归 194 项，工作台发布与回滚、断网拒绝和只读角色通过。待生产备份恢复签字 |
| P7-05B | 维护热点 | BLOCKED | `cac94ddb` 发布模块 9 处拆分，原行数门槛通过。根目录启动说明与恢复手册已补，四入口临时检出健康检查 200。两库共享 20 个 BaaS 迁移，升级旧礼包、排行榜和身份别名并重启通过。05B.1 迁移按身份、礼包、房间、竞技场、玩法、区服、运维、排行榜拆分。scripts/storage_rehearsal.py 两库各 19 项含旧表失败、修正源数据后重试、重启复读。05B.4 `015b1b8` Python 3.11.18 独立稀疏检出，requirements-dev.txt 新装，含 packages/baas_shared，不含线上配置与实例，四个 WSGI 各两次启动、16 次 HTTP 200、重启读回通过，194 项通过，前后 Git 无变更。05B.5 基线跟踪 Jenkins 1038 项、node_modules 1583 项、.venv 12178 项、tmp/temp 路径 16 项，路径类别可能交叉。用户确认本轮保留实例和现有跟踪。未复制、删除或改写真实实例数据。05B.2 Chrome workstationJ 和 platform26 已验同名组跨环境隔离、组内同步、只读拦截与离线归档读取。`89a280c` 恢复历史详情鉴权，推送检查 52523256763 的项目、浏览器、PostgreSQL、启动检查通过。`9ebd226` 拆分平台签名与微信配置、运行环境请求和 Jenkins 渲染。Chrome 验证微信配置刷新、项目权限、两环境读取，node --test tests/environment_feed.test.js 验证重复请求、过期响应、离页与恢复。05B.3 `62246ef` 拆分 GM 房间与导航、Agent 清单、站点编辑器，隔离双模式 GM 四角色与审计、40 个入口六档、197 项回归通过。05B.3 追加 canvas40，修复 Agent 详情模块依赖、只读权限、空采样和失效日志读取，suite59 通过 253 项及 5 子测试。gm22、gmstandalone22、editor8 验证页面恢复、拖动取消与重复请求。剩 05B.2 实机打包回执，归 06B.2 |
| P7-06A | 视觉与用户验收 | PARTIAL | `scripts/p7_visual_review.py` 核对 15 张批准稿的 21 组 Chrome 截图，6153a6ac 首次逐像素比较全部仍有差异。严格检查退出码 1。按 12 月 29 日用户确认的接近度标准重测，21 组样板视觉通过。04C review57 四态沿用 Dev Portal 和真实值，画布与弹层仍有差异。04D matrix31 的 50 个入口六档无整页溢出，50 入口限速和放大另见 p7_platform.md。3a66178 新增 15 屏，06A/reference14 对照均有差异。06A.3 见 p7_projects.md 同机对照记录。QA 仍需全站逐屏实测。产品需组织新用户、发布、运营各 ≥5 人，记录前后成功率、耗时、求助、误操作，不能由开发代签 |
| P7-06B | 生产验收 | BLOCKED | 见 [运维队列](OPS_SIGN_OFF_QUEUE.md) Wave A、C-P1-2、多端真发四项及 GAP-P4-02-C-LOAD-SM/L-LOAD。需运维签字、客户端与打包负责人提供真机和发布记录、批准的多副本及 L 规模集群；未接入预约系统，未执行生产发布 |

## Wave A — P0 生产阻断

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| COMM-P0-1 | 生产 Secret + PG 多 worker 运维证据 | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| GAP-P0-01-SEC-02 | 弱凭据 / settings 扫描 | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| GAP-P0-01-DOD-01 | W-P0-1/2/5 issue 链到 Plan | DONE | — | `P0-01` §6.1 + MASTER W-P0 行；`docs/evidence/2026-11-10/GAP-P0-01-DOD-01.json` |
| W-P0-1 | 默认口令面（admin/Jenkins） | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| W-P0-2 | CSRF 豁免 webhook 生产 HMAC/IP | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| W-P0-3 | SQLite 仍为运行时 SSOT | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| W-P0-4 | 多 worker 一致性 | DONE | — | `docs/evidence/2026-11-10/W-P0-4.json`（本地 PG 双进程 release_order） |
| W-P0-5 | cluster relay 开发 token | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| GAP-P0-02-PRE-01 | 迁移前 DB/JSON 备份签字 | DONE | — | `docs/evidence/2026-11-10/GAP-P0-02-PRE-01.json` |
| GAP-P0-02-S6-01 | CI PostgreSQL compose pytest | DONE | [372e2256 Docker PG 16](https://github.com/luoluo230/apk-sit/actions/runs/52472499355/job/162327287267) 12 项通过 | ubuntu-latest，Compose 清理成功 |
| OPEN-2026-11-10-01 | 生产 PG 迁移签字 | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| OPEN-2026-11-10-02 | 双/三存储（SQLite+JSON+Ops） | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| OPEN-2026-11-10-03 | closure gate 无 `--allow-blocked` | DONE | — | `docs/architecture/plans/CLOSURE_GATE_BLOCKED_WAIVER.md`；`docs/evidence/2026-11-10/OPEN-2026-11-10-03.json` |
| OPEN-2026-11-10-04 | CI live PG/多 worker Portal | DONE | [372e2256 双进程](https://github.com/luoluo230/apk-sit/actions/runs/52472499355/job/162327287267) | 两个 HTTP 进程登录、跨进程取消回读、单条审计及拒绝重复取消。备份恢复后复测通过 |
| OPEN-2026-11-10-05 | 生产 fail-fast 运维签字 | BLOCKED | — | 等待生产运维签字：`OPS_SIGN_OFF_QUEUE.md` |
| GAP-P4-01-PROD-SCALE | P4「10万日活」仅本机 smoke | DONE | 生产容量签字 OUT | `P4-01` 产品容量声明 §；`docs/evidence/2026-11-10/GAP-P4-01-PROD-SCALE.json` |

---

## Wave B — P1 发版正确性

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| COMM-P0-2 | Capability 与可选平台强绑定 | DONE | — | 证据：`docs/evidence/2026-11-10/COMM-P0-2.json`；`test_platform_capability` API+构建拦截 |
| COMM-P1-3 | 同制品跨环境晋级 + sha256 BLOCK | DONE | 生产回放见 OPEN-2026-11-10-06 | 证据：`docs/evidence/2026-11-10/COMM-P1-3.json`（`promote_identity_e2e.py`） |
| COMM-P1-4 | 灰度观测 + 强制 rollback baseline | DONE | — | baseline 硬拦 E2E；真 scrape 见 GAP-P2-03；`docs/evidence/2026-11-10/COMM-P1-4.json` |
| COMM-P1-5 | 非 Android 真发 E2E 或产品明确不做 | DONE | 产品曾排除；2026-11-24 已解 Capability | 历史证据 `COMM-P1-5.json`；现 `can_build=true`，真发 E2E 见下方 PARTIAL 机位项 |
| GAP-P1-02-E2E-01 | Browser E2E quick-build | DONE | — | Jenkins 在线 + smoke/quick-build；证据 `GAP-P1-02-E2E-01.json` |
| GAP-P1-02-E2E-02 | 新 clone 30 分钟 smoke | DONE | — | `run_devstack_full_closure_e2e.ps1 -SkipDevStackStart` PASS duration_sec=2；`docs/evidence/2026-11-10/GAP-P1-02-E2E-02.json` |
| GAP-P0-02-DOD-02 | Registry API 跨 Plan 集成 smoke | DONE | — | `registry_integration_smoke.py`；`docs/evidence/2026-11-10/GAP-P0-02-DOD-02.json` |
| GAP-P0-02-S4-01 | ops_runtime_service 环境依赖 | DONE | — | `pytest test_ops_runtime_service.py`；`docs/evidence/2026-11-10/GAP-P0-02-S4-01.json` |
| GAP-P1-01-DOD-01 | W-P1-1 正式评审关闭 | DONE | — | Plan 单一 DoD + `2026-07-29`/`2026-11-10` GAP-P1-01-DOD-01 证据 |
| GAP-P1-05-REV-01 | Jenkins label 与 infra_nodes 对账 | DONE | — | `jenkins_sync_node_labels_gate.py`；`docs/evidence/2026-11-10/GAP-P1-05-REV-01.json` |
| GAP-P2-01-OUT-02 | Jenkins `GameServer-Build` Job | DONE | — | Job 在 `:8082`；`buildWithParameters` #1 SUCCESS；证据：`docs/evidence/2026-11-10/GAP-P2-01-OUT-02.json` |
| GAP-P2-03-E2E-03 | Prometheus/Grafana 真抓取 | DONE | — | 本机 Prometheus :9090 scrape admin+release targets up；`apk_site_*` 入 TSDB；证据 `GAP-P2-03-E2E-03.json` |
| OPEN-2026-11-10-06 | 晋级 identity 生产回放 | DONE | — | staging identity 回放 PASS；生产另见 OPS |
| OPEN-2026-11-10-07 | NOTIFY 生产 webhook | DONE | — | staging NOTIFY capture PASS；生产另见 OPS |
| OPEN-2026-11-10-08 | bootstrap_gate CI `RELEASE_GATE_BASE_URL` | DONE | — | workflow `vars.RELEASE_GATE_BASE_URL` + 本机 `bootstrap_gate_e2e.py`；`docs/evidence/2026-11-10/OPEN-2026-11-10-08.json` |
| OPEN-2026-11-10-09 | Server release CI DevStack | DONE | — | 本地 server_release_devstack_e2e PASS |
| GAP-P1-04-PLAN-DRIFT | P1-04 Plan 勾选与 evidence 漂移 | DONE | — | Plan L45 → `2026-11-09/GAP-P1-04-E2E-01.json` |
| GAP-P2-01-PLAN-DRIFT | P2-01 DoD 未勾但 evidence DONE | DONE | — | Plan L77 → `2026-11-09/GAP-P2-01-E2E-01.json` |
| OPEN-2026-11-10-10 | Portal 功能审计 HTTP 500 路由 | DONE | — | `portal_function_audit.py` `get_bad=[]`；`docs/evidence/2026-11-10/OPEN-2026-11-10-10.json` |
| W-P1-4 | 无 active runtime 时 publish 硬失败行为 | DONE | — | `deployment_topology.md` + COMM-P1-4；`docs/evidence/2026-11-10/W-P1-4.json` |
| GAP-P3-03-OUT-TYPELOAD | GameServer TypeLoadException Out 未跟踪 | DONE | Annex 永久 Out | `P3-03` Annex；`docs/evidence/2026-11-10/GAP-P3-03-OUT-TYPELOAD.json` |

---

## Wave C — P2 编排与入口

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| COMM-P2-6 | 客户端发布单 × 服务端编排/SLA | DONE | — | `docs/evidence/2026-11-10/COMM-P2-6.json` |
| COMM-P2-7 | 只保留四步主轨 + 详情 | DONE | — | P6-01 拍板 + Wave2 CTA；签字表已确认；`P6-01` / shell_nav versions 主链 |
| P1-06 | 发版流程清晰化 | DONE | — | `docs/evidence/2026-11-10/P1-06.json`；主轨签字残留见 COMM-P2-7 |
| GAP-P1-06-PLAN-DRIFT | P1-06 状态 In Progress 与 Step `[x]` 不一致 | DONE | `docs/evidence/2026-11-10/GAP-P1-06-PLAN-DRIFT.json` | Plan 状态与结案一致 |
| P3-01 | 工作台收敛（约 28 个 `[ ]`） | DONE | — | Steps1-5 代码 DoD；§7 生产→OPS；像素→P3-02；证据 P3-01.json |

---

## Wave D — 架构 / UI 债

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| W-P1-2 | `version_service.py` 巨石 | DONE | — | 全部 `version_*.py` ≤400；新增 `version_pipeline_merge`/`version_group_delete`；证据 `docs/evidence/2026-11-10/W-P1-2.json` |
| W-P2-2 | `project_delivery.js` 巨石 | DONE | — | project_delivery.js 902 行 + overview/env/order 模块；证据 W-P2-2.json |
| W-P2-1 | `admin_routes.py` 继续拆 | DONE | — | admin_routes 337 行 + pages_projects_list；证据 W-P2-1.json |
| W-P1-3 | 三套节点注册表 | DONE | — | P1-05 DoD 已勾；infra_nodes SSOT + OPT-01 调度；证据 W-P1-3.json |
| W-P1-5 | gap_analysis 35/35 与真债不符 | DONE | — | gap_analysis→MASTER；`docs/evidence/2026-11-10/W-P1-5.json` |
| C-P1-1 | 客户端 bootstrap 三路径 | DONE | — | 本仓 gate PASS；maclient Out |
| C-P1-2 | 客户端配置来源 | PARTIAL | maclient 已可访问 | 本地提交 d6e59134 与 live12.log 已验启动配置归属、快照及网关握手。8863c965 和 04C/unityConfig1.log 已实测 Unity 6000.3.29f1 在隔离项目切换开发与生产配置，网关预设隔离、发布校验恢复及错误地址拒绝。suite56.log 含商业任务参数、开发同步和清单校验。实际 Jenkins 构建后资产比对及真机回执归 06B.2 |
| C-P1-3 / GAP-P2-02-OUT-01 | WebGL/小游戏热更 | DONE | 真发仍 BLOCKED | 产品不做：`platform_capability` 关闭 hotupdate；证据 `2026-11-10/C-P1-3.json` |
| GAP-P2-01-S5-01 | 服配置热更 | DONE | Out | Portal MVP Out；`P2-01_server_release_plane.md` Step 5；证据 `docs/evidence/2026-11-10/GAP-P2-01-S5-01.json` |
| GAP-P1-05-OPT-01 | Jenkins label sync cron | DONE | — | schtasks apk-site-jenkins-label-sync + gate PASS |
| P3-02 | 商业工作台 UI 收尾 | DONE | — | scorecard 矩阵浏览器复验 PASS；证据 P3-02.json |
| OPEN-2026-11-10-11 | site-config/legacy Tailwind FAIL | DONE | — | studio 页不再引 `/static/tailwind.css`（infra_nodes/admin_build/site_visual_editor）；证据 OPEN-11.json |
| OPEN-2026-11-10-12 | release_bundles / 编码乱码面 | DONE | — | 本机无 `release_bundles/`；`encoding_gate` PASS；`docs/evidence/2026-11-10/OPEN-2026-11-10-12.json` |
| OPEN-2026-11-10-13 | 深链 server_mode 硬拦 | DONE | — | server_mode_route_guard；`docs/evidence/2026-11-10/OPEN-2026-11-10-13.json` |
| OPEN-2026-11-10-14 | 发版中心 `rh-*` 色板漂移 | DONE | — | rh-* token 对齐；视觉八维见 OPEN-30 |
| OPEN-2026-11-10-15 | 版本/发版 CTA 过密 | DONE | — | P6-01 Wave2：Hub/编辑器确认 + 一主 CTA；随 COMM-P2-7 |
| OPEN-2026-11-10-16 | 全局服务器管理 vs 项目侧栏 | DONE | — | 全局 hub show_baas_tab=false；项目侧按 server_mode |
| OPEN-2026-11-10-17 | encoding_gate 覆盖不足 | DONE | — | encoding_gate PASS 599；`docs/evidence/2026-11-10/OPEN-2026-11-10-17.json` |
| OPEN-2026-11-10-18 | version_service 仍增长 | DONE | — | 随 W-P1-2：全部 `version_*` ≤400；证据 `docs/evidence/2026-11-10/OPEN-2026-11-10-18.json` |
| OPEN-2026-11-10-19 | channel 数字/字符串双 ID | DONE | — | CHANNEL_ID_SSOT.md + resolve_channel_id；证据 OPEN-2026-11-10-19.json |
| OPEN-2026-11-10-20 | legacy `stage` vs `env_key` | DONE | — | 交付 UI 统一「环境」；API stage 兼容保留 |
| OPEN-2026-11-10-26 | P02 overview shell PARTIAL | DONE | — | P02 overview 进 ops_shell + project_overview.js |
| OPEN-2026-11-10-27 | BaaS/拓扑部署 runbook 未勾 | DONE | — | BaaS :5004 health + topology 本机项；生产 compose BLOCKED |
| OPEN-2026-11-10-29 | `product_ui_scorecard.md` 不存在 | DONE | — | `docs/design_specs/product_ui_scorecard.md` |
| OPEN-2026-11-10-30 | workstation_ui F0/W2 FAIL 未清 | DONE | — | F0/W2 随 P3-02 scorecard；证据 OPEN-30.json |
| OPEN-2026-11-24-01 | P4 拆分与 HTTP 复验 | DONE | 2026-12-29 `scripts/workstation_browser_gate.py` 的 check_split_assets 用登录会话验证项目、版本、Agent 详情页均直接 200，33/34/34 个样式及脚本均为 200、类型正确且非空。拆分行数与语法见 `docs/evidence/OPEN-2026-11-24-01-monolith-split.json` | 不含在线 Agent 操作，归 P7-04C |

---

## Wave F — P6-01 产品工作台

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| P6-01-W0 | Plan/MASTER/入口地图 | DONE | — | `P6-01_product_workbench_consolidation.md` |
| P6-01-W1 | 三分区导航 + 角色着陆 | DONE | — | shell_nav + project_landing；test_shell_nav |
| P6-01-W2 | 一页一主 CTA + 高风险确认 | DONE | — | Hub/Editor/Console；COMM-P2-7 |
| P6-01-W3 | Scope 显性化 + 端服对齐条 | DONE | — | alignment API + banner JS |
| P6-01-W4 | 发版经营四 KPI | DONE | — | release_ops_kpi + overview 卡 |

---

## Wave E — 文档消歧（防止假绿）

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| GAP-P1-01-DUP | P1-01 两套矛盾 DoD | DONE | `docs/evidence/2026-11-10/GAP-P1-01-DUP.json` | 只留一套 |
| OPEN-2026-11-10-21 | `deploy_architecture.md` 启动清单未勾 | DONE | — | 可本机项全勾；生产 env/客户端仓 BLOCKED Out |
| OPEN-2026-11-10-22 | expert review 关闭表过期 | DONE | `docs/evidence/2026-11-10/OPEN-2026-11-10-22.json` | 更新 W/C 与 P0–P4 |
| OPEN-2026-11-10-23 | REF vs P2-01 服务端发布措辞冲突 | DONE | `docs/evidence/2026-11-10/OPEN-2026-11-10-23.json` | REF 对齐 runbook |
| OPEN-2026-11-10-24 | §5 假绿行未消解 | DONE | `docs/evidence/2026-11-10/OPEN-2026-11-10-24.json` | 每行挂新证据或改正文 |
| OPEN-2026-11-10-25 | plans/README 无统一 closure 指针 | DONE | README L8–10 已指 MASTER | 证据：`plans/README.md` |
| GAP-P0-02-PLAN-PRE | P0-02 前置 `[ ]` 与 §3 不一致 | DONE | `docs/evidence/2026-11-10/GAP-P0-02-PLAN-PRE.json` | Plan 与 closure 对齐 |
| GAP-P3-03-HEADER-DRIFT | P3-03 表头「全绿」与严格债冲突 | DONE | `docs/evidence/2026-11-10/GAP-P3-03-HEADER-DRIFT.json` | 表头改为严格口径并链 MASTER |
| OPEN-2026-11-10-31 | gap_analysis 发版前 12 勾未对齐 MASTER | DONE | `docs/evidence/2026-11-10/OPEN-2026-11-10-31.json` | 勾选对齐或改链 MASTER |
| OPEN-2026-11-10-32 | `PLAN_CLOSURE` §6 与 §3 冲突 | DONE | `docs/evidence/2026-11-10/OPEN-2026-11-10-32.json` | 消歧改正文 |
| OPEN-2026-11-10-33 | §8 backup 勾选与 runbook 不一致 | DONE | `docs/evidence/2026-11-10/OPEN-2026-11-10-33.json` | 对齐勾选 |
| EVIDENCE-STALE-2026-10-28-P2-01 | 旧 evidence BLOCKED 与 11-09 DONE 并存 | DONE | `docs/evidence/2026-11-10/EVIDENCE-STALE-2026-10-28-P2-01.json` | 标注 superseded |
| DOC_DEBT-P2-02-E2E-DUAL | §3 iOS NOT_DONE vs BLOCKED 双口径 | DONE | `docs/evidence/2026-11-10/DOC_DEBT-P2-02-E2E-DUAL.json` | 统一为 BLOCKED |

---

## Wave G — P4-02 规模档与部署合格门禁

> 真源 Plan：[`P4-02_baas_scale_qualify_gates.md`](./P4-02_baas_scale_qualify_gates.md)。  
> 与 `GAP-P4-01-PROD-SCALE`（10 万**日活** smoke）消歧：本 Wave 以 **CCU** 与业务压测为准。

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| GAP-P4-02-A-PROFILES | 规模档 S/M/L + 创建必选 + 推荐配置/runbook | DONE | — | pytest `test_baas_scale_profiles`；`baas_scale_profiles.md` |
| GAP-P4-02-B-CONTRACT | 一键接口联调 runner + UI/API | DONE | — | pytest contract；`docs/evidence/p4_02_contract_*.json` |
| GAP-P4-02-C-LOAD-SM | S/M 业务压测（非 /health）PASS | PARTIAL | 本机无 Docker，未跑 scale compose full | smoke 证据已 PASS（`p4_02_load_S/M_smoke_*.json`）+ fixture pytest；升 DONE：Docker scale 栈对 M 跑 `--full` 或等价多副本证据 |
| GAP-P4-02-D-QUALIFY-UI | 部署合格汇总面板 | DONE | — | 服务器管理「部署合格」+ `qualify/status`；pytest summary 合格 |
| GAP-P4-02-L-LOAD | L=10 万 CCU 实测合格 | BLOCKED | 无达标大集群 | 对 L 画像规格环境跑通 full 阈值；禁止本机 smoke 冒充 |

---

## Wave H — P4-03 BaaS 功能可配置化

> 真源 Plan：[`P4-03_baas_feature_configurability.md`](./P4-03_baas_feature_configurability.md)；契约：`docs/design_specs/baas_feature_config_contract.md`。

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| GAP-P4-03-W0-BASE | schema/validate + Admin 校验 + forms 骨架 + 契约 | DONE | — | `baas_feature_config_contract.md`；`services/baas/config/*`；forms JS；`docs/evidence/2026-11-24/P4-03_wave_gates.json` |
| GAP-P4-03-W1-LB | 排行榜策略 + period_key + API + pytest | DONE | — | `test_baas_feature_config_p4_03`；证据同上 |
| GAP-P4-03-W2-RET | economy/achievement/gift 表单+运行时 | DONE | — | 限购/未知成就/礼包码；证据同上 |
| GAP-P4-03-W3-SOC | guild/battlepass/periodic_task | DONE | — | create_cost/levels/任务定义；证据同上 |
| GAP-P4-03-W4-BAT | pve/arena/gacha/idle/tower/hero/inventory | DONE | — | 表单+读配置；证据同上 |
| GAP-P4-03-W5-INF | remote_config/telemetry/compliance/iap + 门禁 | DONE | — | max_batch/商品校验；证据同上 |

---

## Wave I — P4-04 运营打点驾驶舱

> 真源 Plan：[`P4-04_ops_telemetry_cockpit.md`](./P4-04_ops_telemetry_cockpit.md)；字典：`docs/design_specs/baas_telemetry_event_dictionary.md`。

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| GAP-P4-04-W0-DICT | 事件字典 + emit + source 列 + telemetry goals | DONE | — | `docs/evidence/2026-11-24/P4-04_wave_gates.json` |
| GAP-P4-04-W1-HOOKS | 服务端权威埋点 | DONE | — | 同上 |
| GAP-P4-04-W2-ROLLUP | 日聚合 + cockpit API | DONE | — | 同上 |
| GAP-P4-04-W3-GOALS | 目标与建议引擎 | DONE | — | 同上 |
| GAP-P4-04-W4-UI | GM 运营驾驶舱 UI | DONE | — | 同上 |
| GAP-P4-04-W5-GATES | 客户端契约 + pytest + MASTER | DONE | — | 同上 |

---

## Wave J — P4-05 运营分析台（多模块）

> 真源 Plan：[`P4-05_ops_analytics_modules.md`](./P4-05_ops_analytics_modules.md)。

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| GAP-P4-05-W0-API | D3/D7/churn + series/modules API + SVG charts | DONE | — | `docs/evidence/2026-11-24/P4-05_wave_gates.json` |
| GAP-P4-05-W1-OV | ops-overview 瘦总览 + NAV | DONE | — | 同上 |
| GAP-P4-05-W2-RET | ops-retention | DONE | — | 同上 |
| GAP-P4-05-W3-FUN | ops-funnel | DONE | — | 同上 |
| GAP-P4-05-W4-FEAT | ops-features | DONE | — | 同上 |
| GAP-P4-05-W5-MONEY | ops-money + pytest/evidence | DONE | — | 同上 |

---

## Wave L — UI 半成品 / 原始 JSON 壳

> 真源：[`UI_RAW_DUMP_AUDIT.md`](./UI_RAW_DUMP_AUDIT.md)。截图事故：服务器管理 BaaS 监听页。

| ID | 描述 | 状态 | 升 DONE 门槛 |
|----|------|------|--------------|
| UI-RAW-SM-01 | 服务器管理 monitor/qualify 结构化 | DONE | KPI+区服表+合格卡片；浏览器 8 KPI |
| UI-RAW-GM-01 | GM 玩家/房间/云存档/AFK/样本 | DONE | 摘要卡+表；JSON 仅折叠 |
| UI-RAW-OPS-01 | Ops 执行结果结构化 | DONE | 步骤表为主；原始折叠 |
| UI-RAW-01 | 拓扑节点日志/探测 JSON | DONE | 探测摘要 + 分行日志；原始折叠 |
| UI-RAW-06 | 发版 onboarding manifestResult | DONE | 成功/失败摘要 + 原始折叠 |
| UI-RAW-07 | Casual 无 renderer 回退 JSON | DONE | fallback 说明 +「高级 JSON」标注 |
| UI-RAW-08 | Agent 配置回执 JSON | DONE | KV 表 + 原始折叠 |
| UI-RAW-04 | 远程配置非 textarea 主编辑 | DONE | KV 主编辑 + 高级 JSON 折叠 |

---

## Wave K — P4-06 功能深潜 + 广告 + 整体观察

> 真源 Plan：[`P4-06_feature_ads_analytics.md`](./P4-06_feature_ads_analytics.md)。

| ID | 描述 | 状态 | 缺口证据 | 升 DONE 门槛 |
|----|------|------|----------|--------------|
| GAP-P4-06-W0-EVT | feature_step + ad_* 字典与日 rollup | DONE | — | `docs/evidence/2026-11-24/P4-06_wave_gates.json` |
| GAP-P4-06-W1-FEAT | 功能总览对比 + 单功能详情/流失点 UI | DONE | — | 同上 |
| GAP-P4-06-W2-HOL | ops-holistic 整体观察对照 | DONE | — | 同上 |
| GAP-P4-06-W3-ADS | ops-ads 广告统计全套 | DONE | — | 同上 |
| GAP-P4-06-W4-GATE | pytest + evidence + asset bump | DONE | — | 同上；pytest 4 passed |

---

## PARTIAL — 多端真发（代码已解阻，等打包机 E2E）

> 2026-11-24：Capability 已打开 iOS / 微信小游戏；缺 Agent 时准备步红字「无在线构建节点」。  
> 接入顺序：[`packaging_agents_onboarding.md`](../../runbooks/packaging_agents_onboarding.md)。  
> **不得**在无 IPA / 微信发布证据前标 DONE。

| ID | 描述 | 状态 | 升 DONE 门槛 |
|----|------|------|--------------|
| GAP-P2-02-E2E-01 | iOS → IPA + TestFlight | PARTIAL | macOS Agent + IPA；可选 TestFlight 日志 |
| C-P1-4 / GAP-E2E-IOS-01 | iOS 生产签名 E2E | PARTIAL | 同上 + Signing wizard PASS |
| GAP-E2E-MG-01 / GAP-P0-02-S5-01 | 微信小游戏真发 | PARTIAL | `build-wxminigame` Agent + WxMinigame SUCCESS + 发布证据 |
| OPEN-2026-11-10-28 | iOS provisioning checklist | PARTIAL | [`ios_provisioning_checklist.md`](../../runbooks/ios_provisioning_checklist.md) 全勾 |

## BLOCKED（运维签字 / 环境 — 不得本仓假绿）

> 原「用户排除平台」豁免已撤销；Closure gate 不再依赖 iOS/微信 `--allow-blocked`。  
> 生产项仍见 [`OPS_SIGN_OFF_QUEUE.md`](./OPS_SIGN_OFF_QUEUE.md)、[`CLOSURE_GATE_BLOCKED_WAIVER.md`](./CLOSURE_GATE_BLOCKED_WAIVER.md)（仅残留非平台类说明时更新）。

---

## 已从「半成品汇报」中剥离的近期项

| 批次 | 说明 | 本表处理 |
|------|------|----------|
| M1–M4 UI | 代码已合；商业级表外 | 残留 Out 见 OPEN-2026-11-10-12…16；**不**因 M1–M4 把 COMM-* 标 DONE |
| P3-03 / P4-01 表头 DONE | 大量本机 evidence | 严格项仍在 Wave A/B；复查时以本表为准 |
| `PLAN_CLOSURE` 2026-11-09 表头全绿 | 与 §1.5 冲突 | 以本表 + §1.5 严格侧为准 |

---

## 计数（2026-12-29 按表行复核）

> 下表只统计旧计划行。P7 的 15 个阶段单独统计，06B 汇总旧计划的生产验收，避免重复相加。

| 状态 | 项数 | 含义 |
|------|------|------|
| DONE | **110** | 证据门禁已过（含 P4-02…P4-06 Wave K） |
| PARTIAL | **6** | iOS、微信、P4-02 C 压测及 C-P1-2 客户端配置 |
| NOT_DONE | **0** | — |
| BLOCKED | **10** | 生产运维 9 行、L 档并发实测 1 行 |
| DEFERRED | **0** | 书面延期 |


生产升 DONE 队列：[`OPS_SIGN_OFF_QUEUE.md`](./OPS_SIGN_OFF_QUEUE.md)。  
可执行闭环 Plan：[`P5-01_remaining_open_closure.md`](./P5-01_remaining_open_closure.md)、[`P6-01_product_workbench_consolidation.md`](./P6-01_product_workbench_consolidation.md)、[`P4-02_baas_scale_qualify_gates.md`](./P4-02_baas_scale_qualify_gates.md)、[`P4-03_baas_feature_configurability.md`](./P4-03_baas_feature_configurability.md)、[`P4-04_ops_telemetry_cockpit.md`](./P4-04_ops_telemetry_cockpit.md)、[`P4-05_ops_analytics_modules.md`](./P4-05_ops_analytics_modules.md)。

**说明**：禁止把「DONE=45」读成产品已上线完成；PARTIAL/BLOCKED/DEFERRED 仍在。

---

## 变更日志

| 日期 | 变更 |
|------|------|
| 2026-11-10 | 初版：禁止假完成 rule + 全量盘点入库 |
| 2026-11-10 | Step0：补漏 12 ID；`OPEN-2026-11-10-25`→DONE |
| 2026-11-10 | Wave A–E：可证项 DONE；生产项→BLOCKED(`OPS_SIGN_OFF_QUEUE`)；巨石/P3-01→DEFERRED |
| 2026-11-10 | P5-01 Wave 2 探测：5 PARTIAL + 3 BLOCKED（Jenkins）；`WAVE-2-P5-01.json` |
| 2026-11-10 | Wave2：`GAP-P2-01-OUT-02` DONE（GameServer-Build #1 SUCCESS）；Wave4：`W-P1-2`/`OPEN-18` DONE（version_*≤400） |
| 2026-11-10 | **事故更正**：底部计数假绿（PARTIAL=0）→ 按正文重算 DONE45 / PARTIAL16 / BLOCKED16 / DEFERRED9 |
| 2026-11-10 | P5-01 本地可推批次：OPT-01/06/07/09/E2E-01/C-P1-1/21/27/16/20→DONE；S6/04/Prom/E2E-02→BLOCKED；infra_nodes 去 Tailwind |
| 2026-11-10 | OPEN-11 DONE；C-P1-2/OPEN-15 BLOCKED；W-P2-1/2、P3-02、OPEN-26 从 DEFERRED 拉回 PARTIAL；build_routes 删 800 行死 HTML |
| 2026-11-10 | P5-01 本地可推收口：P3-02/OPEN-30 DONE；MASTER 无 PARTIAL；余 BLOCKED |
| 2026-11-10 | **复查纠正**：`GAP-P1-02-E2E-02`/`GAP-P2-03-E2E-03` 误标 BLOCKED→DONE；计数 DONE67 / BLOCKED19 / PARTIAL0 |
| 2026-11-10 | **P6-01**：产品工作台收敛 Wave0–4；COMM-P2-7/OPEN-15→DONE；计数 DONE74 / BLOCKED17 |
| 2026-11-24 | **P4-02** 挂载：规模档+联调/压测/合格门禁；MASTER Wave G 四 NOT_DONE + L-LOAD BLOCKED |
| 2026-11-24 | **P4-02 落地**：A/B/D DONE；C PARTIAL（smoke PASS、无 Docker 未跑 M `--full`）；L-LOAD BLOCKED |
| 2026-11-24 | **P4-03**：Wave H W0–W5 DONE（配置契约+排行榜样板+Catalog 表单/运行时）；证据 `P4-03_wave_gates.json` |
| 2026-11-24 | **P4-04**：Wave I W0–W5 DONE（事件字典+服务端埋点+日聚合驾驶舱+目标建议）；证据 `P4-04_wave_gates.json` |
| 2026-11-24 | **P4-05**：Wave J W0–W5 DONE（多模块分析台+D3/D7/流失+本地 SVG）；证据 `P4-05_wave_gates.json` |
| 2026-11-24 | **P4-06**：Wave K W0–W4 DONE（功能详情/对比/整体观察/广告统计）；证据 `P4-06_wave_gates.json` |
