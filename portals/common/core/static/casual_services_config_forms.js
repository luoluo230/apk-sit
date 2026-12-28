/**
 * 休闲服务控制台 — 各 Feature 结构化配置表单（P4-03）。
 */
(function (global) {
  "use strict";

  function esc(text) {
    return String(text == null ? "" : text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/"/g, "&quot;");
  }

  function disabledAttr(canEdit) {
    return canEdit ? "" : " disabled";
  }

  function field(label, html) {
    return "<label><span>" + esc(label) + "</span>" + html + "</label>";
  }

  function num(name, value, canEdit) {
    return '<input type="number" data-cfg="' + esc(name) + '" value="' + esc(value) + '"' + disabledAttr(canEdit) + ">";
  }

  function text(name, value, canEdit) {
    return '<input type="text" data-cfg="' + esc(name) + '" value="' + esc(value) + '"' + disabledAttr(canEdit) + ">";
  }

  function check(name, on, label, canEdit) {
    return (
      '<label class="baas-toggle"><input type="checkbox" data-cfg="' +
      esc(name) +
      '"' +
      (on ? " checked" : "") +
      disabledAttr(canEdit) +
      "> " +
      esc(label) +
      "</label>"
    );
  }

  function select(name, value, options, canEdit) {
    var html = '<select data-cfg="' + esc(name) + '"' + disabledAttr(canEdit) + ">";
    options.forEach(function (opt) {
      var v = opt.value != null ? opt.value : opt;
      var lab = opt.label != null ? opt.label : opt;
      html +=
        '<option value="' +
        esc(v) +
        '"' +
        (String(v) === String(value) ? " selected" : "") +
        ">" +
        esc(lab) +
        "</option>";
    });
    return html + "</select>";
  }

  function listEditor(listKey, rows, columns, canEdit) {
    rows = Array.isArray(rows) ? rows : [];
    var head = columns.map(function (c) { return "<th>" + esc(c.label) + "</th>"; }).join("") + (canEdit ? "<th></th>" : "");
    var body = rows.map(function (row, idx) {
      var cells = columns.map(function (c) {
        var val = row[c.key];
        if (c.type === "checkbox") {
          return (
            '<td><input type="checkbox" data-list="' +
            esc(listKey) +
            '" data-row="' +
            idx +
            '" data-col="' +
            esc(c.key) +
            '"' +
            (val ? " checked" : "") +
            disabledAttr(canEdit) +
            "></td>"
          );
        }
        if (c.type === "select") {
          return (
            "<td>" +
            select("", val, c.options || [], canEdit)
              .replace('data-cfg=""', 'data-list="' + esc(listKey) + '" data-row="' + idx + '" data-col="' + esc(c.key) + '"') +
            "</td>"
          );
        }
        var inputType = c.type === "number" ? "number" : "text";
        return (
          '<td><input type="' +
          inputType +
          '" data-list="' +
          esc(listKey) +
          '" data-row="' +
          idx +
          '" data-col="' +
          esc(c.key) +
          '" value="' +
          esc(val != null ? val : "") +
          '"' +
          disabledAttr(canEdit) +
          "></td>"
        );
      }).join("");
      var del = canEdit
        ? '<td><button type="button" class="baas-link-btn" data-list-remove="' +
          esc(listKey) +
          '" data-row="' +
          idx +
          '">删除</button></td>'
        : "";
      return "<tr>" + cells + del + "</tr>";
    }).join("");
    var add = canEdit
      ? '<button type="button" class="baas-link-btn" data-list-add="' + esc(listKey) + '">+ 添加一行</button>'
      : "";
    return (
      '<div class="baas-list-editor wide" data-list-key="' +
      esc(listKey) +
      '"><table class="baas-cfg-table"><thead><tr>' +
      head +
      "</tr></thead><tbody>" +
      body +
      "</tbody></table>" +
      add +
      "</div>"
    );
  }

  function advancedJson(cfg, canEdit) {
    return (
      '<details class="wide baas-advanced-json"><summary>高级 JSON（一般无需编辑）</summary>' +
      '<textarea data-cfg-json data-json-field data-json-empty="object" data-json-type="object" data-json-label="配置 JSON" rows="6"' +
      disabledAttr(canEdit) +
      ">" +
      esc(JSON.stringify(cfg || {}, null, 2)) +
      "</textarea></details>"
    );
  }

  function renderLogin(cfg, canEdit) {
    return (
      check("guest_login_enabled", cfg.guest_login_enabled !== false, "游客登录", canEdit) +
      check("password_login_enabled", cfg.password_login_enabled !== false, "账号密码登录", canEdit) +
      field("Token TTL（小时）", num("token_ttl_hours", cfg.token_ttl_hours != null ? cfg.token_ttl_hours : 168, canEdit))
    );
  }

  function renderAnnounce(cfg, canEdit) {
    return field("受众", text("audience", cfg.audience || "all", canEdit));
  }

  function renderMail(cfg, canEdit) {
    return (
      field("收件箱上限", num("max_inbox", cfg.max_inbox != null ? cfg.max_inbox : 100, canEdit)) +
      field("过期天数", num("expire_days", cfg.expire_days != null ? cfg.expire_days : 30, canEdit))
    );
  }

  function renderCloudsave(cfg, canEdit) {
    return (
      field("每玩家 Key 上限", num("max_keys_per_player", cfg.max_keys_per_player != null ? cfg.max_keys_per_player : 32, canEdit)) +
      field("单值最大字节", num("max_value_bytes", cfg.max_value_bytes != null ? cfg.max_value_bytes : 65536, canEdit))
    );
  }

  function renderLeaderboard(cfg, canEdit) {
    var boards = Array.isArray(cfg.boards) ? cfg.boards : [];
    return (
      "<h3 class=\"wide\">榜单列表</h3>" +
      listEditor(
        "boards",
        boards,
        [
          { key: "id", label: "ID" },
          { key: "name", label: "名称" },
          {
            key: "metric",
            label: "指标",
            type: "select",
            options: [
              { value: "score", label: "score 积分" },
              { value: "gold", label: "gold 金币" },
              { value: "level", label: "level 等级" },
              { value: "power", label: "power 战力" },
              { value: "custom", label: "custom 自定义" },
            ],
          },
          {
            key: "sort",
            label: "排序",
            type: "select",
            options: [
              { value: "desc", label: "降序" },
              { value: "asc", label: "升序" },
            ],
          },
          {
            key: "update_policy",
            label: "更新策略",
            type: "select",
            options: [
              { value: "best", label: "历史最优" },
              { value: "latest", label: "当前值" },
              { value: "sum", label: "累加" },
            ],
          },
          {
            key: "period",
            label: "周期",
            type: "select",
            options: [
              { value: "none", label: "永久" },
              { value: "daily", label: "日榜" },
              { value: "weekly", label: "周榜" },
              { value: "season", label: "赛季" },
            ],
          },
          { key: "season_id", label: "赛季ID" },
          { key: "limit", label: "条数", type: "number" },
          {
            key: "scope",
            label: "范围",
            type: "select",
            options: [
              { value: "service", label: "本服" },
              { value: "cross_server", label: "跨服" },
            ],
          },
        ],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderEconomy(cfg, canEdit) {
    return (
      "<h3 class=\"wide\">货币</h3>" +
      listEditor(
        "currencies",
        cfg.currencies || [],
        [
          { key: "id", label: "ID" },
          { key: "name", label: "名称" },
          { key: "initial", label: "初始值", type: "number" },
        ],
        canEdit
      ) +
      "<h3 class=\"wide\">商品</h3>" +
      listEditor(
        "products",
        cfg.products || [],
        [
          { key: "id", label: "ID" },
          { key: "name", label: "名称" },
          { key: "price", label: "价格", type: "number" },
          { key: "currency_id", label: "货币" },
          { key: "limit_per_player", label: "限购(0不限)", type: "number" },
        ],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderAchievement(cfg, canEdit) {
    return (
      listEditor(
        "definitions",
        cfg.definitions || [],
        [
          { key: "id", label: "ID" },
          { key: "name", label: "名称" },
          { key: "target", label: "目标进度", type: "number" },
        ],
        canEdit
      ) + advancedJson(cfg, canEdit)
    );
  }

  function renderGift(cfg, canEdit) {
    return (
      "<h3 class=\"wide\">礼包包体</h3>" +
      listEditor(
        "packs",
        cfg.packs || [],
        [
          { key: "id", label: "ID" },
          { key: "name", label: "名称" },
        ],
        canEdit
      ) +
      "<h3 class=\"wide\">兑换码（配置内）</h3>" +
      listEditor(
        "codes",
        cfg.codes || [],
        [
          { key: "code", label: "兑换码" },
          { key: "pack_id", label: "礼包ID" },
          { key: "max_redemptions", label: "最大次数", type: "number" },
        ],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderGuild(cfg, canEdit) {
    var season = cfg.active_season || {};
    return (
      field("人数上限", num("max_members", cfg.max_members != null ? cfg.max_members : 50, canEdit)) +
      field("创建费用", num("create_cost", cfg.create_cost != null ? cfg.create_cost : 0, canEdit)) +
      field("赛季 ID", text("active_season.season_id", season.season_id || "gw_s1", canEdit)) +
      field("赛季名称", text("active_season.name", season.name || "公会战", canEdit)) +
      field("赛季公会上限", num("active_season.max_guilds", season.max_guilds != null ? season.max_guilds : 64, canEdit)) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderBattlepass(cfg, canEdit) {
    return (
      field("赛季 ID", text("season_id", cfg.season_id || "s1", canEdit)) +
      field("层数", num("levels", cfg.levels != null ? cfg.levels : 30, canEdit)) +
      check("premium_enabled", !!cfg.premium_enabled, "启用付费线", canEdit) +
      listEditor(
        "level_rewards",
        cfg.level_rewards || [],
        [{ key: "level", label: "等级", type: "number" }],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderPeriodicTask(cfg, canEdit) {
    var cols = [
      { key: "id", label: "ID" },
      { key: "name", label: "名称" },
      { key: "target", label: "目标", type: "number" },
    ];
    return (
      "<h3 class=\"wide\">日常任务</h3>" +
      listEditor("daily_tasks", cfg.daily_tasks || [], cols, canEdit) +
      "<h3 class=\"wide\">周常任务</h3>" +
      listEditor("weekly_tasks", cfg.weekly_tasks || [], cols, canEdit) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderCompliance(cfg, canEdit) {
    return (
      check("enabled", !!cfg.enabled, "启用防沉迷", canEdit) +
      field("每日时长(分)", num("daily_limit_minutes", cfg.daily_limit_minutes != null ? cfg.daily_limit_minutes : 120, canEdit)) +
      field("宵禁开始", text("curfew_start", cfg.curfew_start || "22:00", canEdit)) +
      field("宵禁结束", text("curfew_end", cfg.curfew_end || "08:00", canEdit)) +
      check("require_real_name", !!cfg.require_real_name, "要求实名", canEdit)
    );
  }

  function renderTelemetry(cfg, canEdit) {
    return (
      field("批量上限", num("max_batch", cfg.max_batch != null ? cfg.max_batch : 50, canEdit)) +
      field("漏斗首关 ID", text("funnel_stage_id", cfg.funnel_stage_id || "1-1", canEdit)) +
      "<h3 class=\"wide\">目标 goals</h3>" +
      listEditor(
        "goals",
        cfg.goals || [],
        [
          { key: "metric_key", label: "指标" },
          { key: "target", label: "目标值", type: "number" },
          { key: "warn_ratio", label: "预警比例", type: "number" },
        ],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderRemoteConfig(cfg, canEdit) {
    var entries = Array.isArray(cfg.entries) ? cfg.entries : [];
    if (!entries.length && cfg && typeof cfg === "object") {
      Object.keys(cfg).forEach(function (k) {
        if (k === "entries") return;
        entries.push({ key: k, value: typeof cfg[k] === "string" ? cfg[k] : JSON.stringify(cfg[k]), value_type: "auto" });
      });
    }
    return (
      listEditor(
        "entries",
        entries,
        [
          { key: "key", label: "Key" },
          { key: "value", label: "Value" },
          {
            key: "value_type",
            label: "类型",
            type: "select",
            options: [
              { value: "string", label: "string" },
              { value: "number", label: "number" },
              { value: "bool", label: "bool" },
              { value: "json", label: "json" },
              { value: "auto", label: "auto" },
            ],
          },
        ],
        canEdit
      ) + advancedJson({ entries: entries }, canEdit)
    );
  }

  function renderPve(cfg, canEdit) {
    return (
      field("体力上限", num("stamina_max", cfg.stamina_max != null ? cfg.stamina_max : 120, canEdit)) +
      field("体力恢复秒", num("stamina_recover_seconds", cfg.stamina_recover_seconds != null ? cfg.stamina_recover_seconds : 360, canEdit)) +
      listEditor(
        "stages",
        cfg.stages || [],
        [
          { key: "id", label: "关卡ID" },
          { key: "name", label: "名称" },
          { key: "chapter", label: "章", type: "number" },
          { key: "stage", label: "节", type: "number" },
          { key: "power_required", label: "战力", type: "number" },
          { key: "stamina_cost", label: "体力", type: "number" },
        ],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderArena(cfg, canEdit) {
    return (
      field("赛季 ID", text("season_id", cfg.season_id || "arena_s1", canEdit)) +
      field("赛季名", text("season_name", cfg.season_name || "", canEdit)) +
      field("每日次数", num("daily_attempts", cfg.daily_attempts != null ? cfg.daily_attempts : 5, canEdit)) +
      field("关联榜 ID", text("rating_board_id", cfg.rating_board_id || "arena", canEdit)) +
      field("胜分差", num("win_rating_delta", cfg.win_rating_delta != null ? cfg.win_rating_delta : 15, canEdit)) +
      field("负分差", num("lose_rating_delta", cfg.lose_rating_delta != null ? cfg.lose_rating_delta : -10, canEdit)) +
      field("对手数", num("opponent_count", cfg.opponent_count != null ? cfg.opponent_count : 3, canEdit)) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderGacha(cfg, canEdit) {
    return (
      listEditor(
        "pools",
        cfg.pools || [],
        [
          { key: "id", label: "池ID" },
          { key: "name", label: "名称" },
          { key: "pity_max", label: "保底", type: "number" },
          { key: "cost_amount", label: "单抽消耗", type: "number" },
          { key: "cost_currency", label: "货币" },
        ],
        canEdit
      ) + advancedJson(cfg, canEdit)
    );
  }

  function renderIdle(cfg, canEdit) {
    return (
      field("最大挂机小时", num("max_hours", cfg.max_hours != null ? cfg.max_hours : 12, canEdit)) +
      field("金币/小时", num("gold_per_hour", cfg.gold_per_hour != null ? cfg.gold_per_hour : 100, canEdit)) +
      field("经验/小时", num("exp_per_hour", cfg.exp_per_hour != null ? cfg.exp_per_hour : 50, canEdit)) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderTower(cfg, canEdit) {
    return (
      listEditor(
        "towers",
        cfg.towers || [{ id: "main", name: "主塔" }],
        [
          { key: "id", label: "塔ID" },
          { key: "name", label: "名称" },
        ],
        canEdit
      ) + advancedJson(cfg, canEdit)
    );
  }

  function renderHero(cfg, canEdit) {
    return (
      field("等级上限", num("max_level", cfg.max_level != null ? cfg.max_level : 100, canEdit)) +
      field("星级上限", num("star_max", cfg.star_max != null ? cfg.star_max : 5, canEdit)) +
      field("升级金币", num("level_cost_gold", cfg.level_cost_gold != null ? cfg.level_cost_gold : 100, canEdit)) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderInventory(cfg, canEdit) {
    return (
      field("背包格数", num("max_slots", cfg.max_slots != null ? cfg.max_slots : 200, canEdit)) +
      field("默认堆叠", num("stack_default", cfg.stack_default != null ? cfg.stack_default : 99, canEdit)) +
      listEditor(
        "item_defs",
        cfg.item_defs || [],
        [
          { key: "id", label: "物品ID" },
          { key: "name", label: "名称" },
          { key: "type", label: "类型" },
          { key: "slot", label: "槽位" },
          { key: "stack_limit", label: "堆叠", type: "number" },
        ],
        canEdit
      ) +
      advancedJson(cfg, canEdit)
    );
  }

  function renderIap(cfg, canEdit) {
    return (
      check("dev_verify_always_ok", !!cfg.dev_verify_always_ok, "开发环境校验放行", canEdit) +
      listEditor(
        "products",
        cfg.products || [],
        [
          { key: "id", label: "商品ID" },
          { key: "name", label: "名称" },
          { key: "diamond", label: "钻石", type: "number" },
          { key: "price_display", label: "展示价" },
        ],
        canEdit
      ) + advancedJson(cfg, canEdit)
    );
  }

  function renderPvp(cfg, canEdit) {
    return (
      field("模式", text("mode", cfg.mode || "state_sync", canEdit)) +
      field("房间 TTL 秒", num("room_ttl_seconds", cfg.room_ttl_seconds != null ? cfg.room_ttl_seconds : 600, canEdit)) +
      field("人数上限", num("max_players", cfg.max_players != null ? cfg.max_players : 2, canEdit)) +
      advancedJson(cfg, canEdit)
    );
  }

  var RENDERERS = {
    login: renderLogin,
    announce: renderAnnounce,
    mail: renderMail,
    cloudsave: renderCloudsave,
    leaderboard: renderLeaderboard,
    economy: renderEconomy,
    achievement: renderAchievement,
    gift: renderGift,
    guild: renderGuild,
    battlepass: renderBattlepass,
    periodic_task: renderPeriodicTask,
    compliance: renderCompliance,
    telemetry: renderTelemetry,
    remote_config: renderRemoteConfig,
    pve: renderPve,
    arena: renderArena,
    gacha: renderGacha,
    idle: renderIdle,
    tower: renderTower,
    hero: renderHero,
    inventory: renderInventory,
    iap: renderIap,
    pvp: renderPvp,
  };

  var EMPTY_ROW = {
    boards: {
      id: "",
      name: "",
      metric: "score",
      sort: "desc",
      update_policy: "best",
      period: "none",
      season_id: "",
      limit: 100,
      scope: "service",
    },
    currencies: { id: "", name: "", initial: 0 },
    products: { id: "", name: "", price: 0, currency_id: "gold", limit_per_player: 0 },
    definitions: { id: "", name: "", target: 1 },
    packs: { id: "", name: "" },
    codes: { code: "", pack_id: "", max_redemptions: 1 },
    level_rewards: { level: 1 },
    daily_tasks: { id: "", name: "", target: 1 },
    weekly_tasks: { id: "", name: "", target: 1 },
    entries: { key: "", value: "", value_type: "string" },
    stages: { id: "", name: "", chapter: 1, stage: 1, power_required: 100, stamina_cost: 6 },
    pools: { id: "", name: "", pity_max: 90, cost_amount: 100, cost_currency: "diamond" },
    towers: { id: "", name: "", floors: [] },
    item_defs: { id: "", name: "", type: "consumable", slot: "", stack_limit: 99 },
    goals: { metric_key: "d1_retention", target: 0.35, warn_ratio: 0.85 },
  };

  function render(key, cfg, canEdit) {
    var fn = RENDERERS[key];
    if (fn) return fn(cfg || {}, !!canEdit);
    return (
      '<label class="wide"><span>配置 JSON</span><textarea data-cfg-json data-json-field data-json-empty="object" data-json-type="object" data-json-label="配置 JSON" rows="8"' +
      disabledAttr(canEdit) +
      ">" +
      esc(JSON.stringify(cfg || {}, null, 2)) +
      "</textarea></label>"
    );
  }

  function setNested(target, path, value) {
    var parts = String(path || "").split(".");
    var cur = target;
    for (var i = 0; i < parts.length - 1; i++) {
      var p = parts[i];
      if (!cur[p] || typeof cur[p] !== "object") cur[p] = {};
      cur = cur[p];
    }
    cur[parts[parts.length - 1]] = value;
  }

  function readListState(form) {
    var lists = {};
    form.querySelectorAll("[data-list]").forEach(function (el) {
      var key = el.getAttribute("data-list");
      var row = Number(el.getAttribute("data-row") || 0);
      var col = el.getAttribute("data-col");
      if (!lists[key]) lists[key] = [];
      if (!lists[key][row]) lists[key][row] = {};
      if (el.type === "checkbox") lists[key][row][col] = el.checked;
      else if (el.type === "number") lists[key][row][col] = Number(el.value);
      else lists[key][row][col] = el.value;
    });
    Object.keys(lists).forEach(function (k) {
      lists[k] = lists[k].filter(Boolean);
    });
    return lists;
  }

  function read(form, key, jsonField) {
    if (!form) return {};
    var jsonArea = form.querySelector("[data-cfg-json]");
    var hasStructured = form.querySelector("[data-cfg], [data-list]");
    var cfg = {};
    if (jsonArea) {
      if (jsonField) cfg = jsonField.parse(jsonArea) || {};
      else {
        try {
          cfg = JSON.parse(jsonArea.value || "{}");
        } catch (e) {
          throw new Error("配置 JSON 无效");
        }
      }
      if (!cfg || typeof cfg !== "object" || Array.isArray(cfg)) cfg = {};
    }
    if (!hasStructured) return cfg;
    form.querySelectorAll("[data-cfg]").forEach(function (el) {
      var k = el.getAttribute("data-cfg");
      var val;
      if (el.type === "checkbox") val = el.checked;
      else if (el.type === "number") val = Number(el.value);
      else val = el.value;
      if (k.indexOf(".") >= 0) setNested(cfg, k, val);
      else cfg[k] = val;
    });
    var lists = readListState(form);
    Object.keys(lists).forEach(function (lk) {
      cfg[lk] = lists[lk];
    });
    return cfg;
  }

  function bindListActions(form, key, cfg, canEdit, rerender) {
    if (!form || !canEdit) return;
    form.querySelectorAll("[data-list-add]").forEach(function (btn) {
      btn.onclick = function () {
        var listKey = btn.getAttribute("data-list-add");
        var next = read(form, key, null);
        if (!Array.isArray(next[listKey])) next[listKey] = [];
        var blank = Object.assign({}, EMPTY_ROW[listKey] || { id: "" });
        next[listKey].push(blank);
        rerender(next);
      };
    });
    form.querySelectorAll("[data-list-remove]").forEach(function (btn) {
      btn.onclick = function () {
        var listKey = btn.getAttribute("data-list-remove");
        var row = Number(btn.getAttribute("data-row") || 0);
        var next = read(form, key, null);
        if (!Array.isArray(next[listKey])) return;
        next[listKey].splice(row, 1);
        rerender(next);
      };
    });
  }

  global.CasualServicesConfigForms = {
    render: render,
    read: read,
    bindListActions: bindListActions,
  };
})(window);
