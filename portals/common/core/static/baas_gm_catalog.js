window.BaasGmCatalog = (() => {
  "use strict";
  /**
   * 侧栏两级分类：section（大类）→ group（小类）→ items。
   * 大类固定：总览 / 运营 / GM / 运维 / 治理。
   */
  const NAV = [
    {
      section: "总览",
      groups: [
        { group: "", items: [{ id: "overview", label: "工作台概览" }] }
      ]
    },
    {
      section: "运营",
      groups: [
        {
          group: "分析看板",
          items: [
            { id: "ops-overview", label: "驾驶舱总览" },
            { id: "ops-holistic", label: "整体观察" },
            { id: "ops-retention", label: "留存与流失" },
            { id: "ops-funnel", label: "新手转化" },
            { id: "ops-features", label: "功能总览" },
            { id: "ops-feature-detail", label: "功能详情" },
            { id: "ops-ads", label: "广告统计" },
            { id: "ops-money", label: "变现健康" }
          ]
        }
      ]
    },
    {
      section: "GM",
      groups: [
        {
          group: "玩家与风控",
          items: [
            { id: "players", label: "玩家查询" },
            { id: "moderation", label: "封禁与禁言" }
          ]
        },
        {
          group: "触达与活动",
          items: [
            { id: "mail", label: "邮件补偿" },
            { id: "templates", label: "邮件模板" },
            { id: "announce", label: "公告跑马灯" },
            { id: "retention", label: "留存运营" },
            { id: "gifts", label: "兑换码" },
            { id: "activities", label: "活动配置" }
          ]
        },
        {
          group: "经济与养成",
          items: [
            { id: "wallet", label: "钱包调整" },
            { id: "items", label: "道具发放" },
            { id: "leaderboard", label: "排行榜" },
            { id: "cloudsave", label: "云存档" },
            { id: "afk", label: "AFK 运维" }
          ]
        }
      ]
    },
    {
      section: "运维",
      groups: [
        {
          group: "服务配置",
          items: [
            { id: "maintenance", label: "服务维护 · 所有玩家" },
            { id: "settings", label: "维护高级设置" },
            { id: "remoteconfig", label: "远程配置" }
          ]
        },
        {
          group: "在线与对战",
          items: [
            { id: "broadcast", label: "维护广播" },
            { id: "gameserver", label: "网关管理" },
            { id: "rooms", label: "房间与对战" }
          ]
        }
      ]
    },
    {
      section: "治理",
      groups: [
        {
          group: "",
          items: [
            { id: "audit", label: "审计日志" },
            { id: "coverage", label: "能力清单" }
          ]
        }
      ]
    }
  ];

  const COVERAGE = [
    { title: "玩家查询 / 详情", status: "done", note: "本页已支持搜索与 JSON 详情。" },
    { title: "账号封禁 / IP 封禁", status: "done", note: "moderation 页签；登录时校验 baas_player_bans。" },
    { title: "禁言", status: "done", note: "写入 profile.mute_until；客户端可按字段限制发言。" },
    { title: "邮件 + 链接 JSON", status: "done", note: "body_links 供客户端解析领奖。" },
    { title: "邮件模板库", status: "done", note: "templates 页签保存/复用标题、正文、附件。" },
    { title: "道具发放（邮件附件）", status: "done", note: "items 页签通过 attachments 发放道具。" },
    { title: "登录公告 / 跑马灯", status: "done", note: "display_type=login|marquee|all。" },
    { title: "兑换码（多类型）", status: "done", note: "共用 / 个人 / 补偿 + 单人上限。" },
    { title: "活动门槛配置", status: "done", note: "等级 / VIP / 充值门槛 + 客户端 active API。" },
    { title: "钱包 / 排行榜 / 云存档", status: "done", note: "经济类运维已覆盖。" },
    { title: "在线踢人 / 顶号", status: "done", note: "gameserver 页签 → Ops kick-session + NotifyKickOff。" },
    { title: "GameServer 运维停服广播", status: "done", note: "维护广播 + Gateway stop（StopAsync NotifyKickOff）。" },
    { title: "休闲服房间 / 对战运维", status: "done", note: "rooms 页签：在线房间、强制解散、踢人、结束对局、回放列表。" },
    { title: "审计日志 UI", status: "done", note: "audit 页签展示 baas_gm* 操作记录。" },
    { title: "AFK 英雄 / 体力 / 推图 / 装备 GM", status: "done", note: "afk 页签：快照、发英雄、设等级星级、体力、关卡、装备、重置副本。" },
    { title: "留存运营（赛季/战令/VIP/爬塔）", status: "done", note: "retention 页签：兑换码概览、竞技结算、战令 rollover、VIP/爬塔 GM。" },
    { title: "整服维护闸", status: "done", note: "运维基建 → 维护；公共写接口 BAAS_MAINTENANCE。" },
    { title: "远程配置 Remote Config", status: "done", note: "运维基建 → 远程配置；客户端 since_version 增量。" },
    { title: "运营分析台（P4-05）", status: "done", note: "运营分析：总览/留存流失/新手转化/功能参与/变现；本地 SVG 曲线。" }
  ];

  return Object.freeze({NAV, COVERAGE});
})();
