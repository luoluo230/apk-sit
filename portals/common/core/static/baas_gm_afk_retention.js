/**
 * BaaS GM — AFK / 留存面板绑定。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var api = ctx.api;
    var toast = ctx.toast || function () {};
    var onAudit = typeof ctx.onAudit === "function" ? ctx.onAudit : function () {};
    var canEdit = !!ctx.canEdit;
    var esc = ctx.esc || function (s) {
      return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
    };

    async function loadRetention() {
      var d = await api("/retention/overview");
      var ov = document.getElementById("gmRetentionOverview");
      if (ov) {
        var arena = d.arena || {};
        var bp = d.battlepass || {};
        ov.innerHTML =
          '<div class="baas-list-row"><div><div>竞技赛季</div><div class="meta">' + esc(arena.season_name || arena.season_id || "—") + " · 截止 " + esc(arena.season_ends_at || "—") + '</div></div></div>' +
          '<div class="baas-list-row"><div><div>战令赛季</div><div class="meta">' + esc(bp.season_name || bp.season_id || "—") + " · 截止 " + esc(bp.season_ends_at || "—") + '</div></div></div>' +
          '<div class="baas-list-row"><div><div>兑换码</div><div class="meta">共 ' + esc(d.gift_code_count || 0) + " 条</div></div></div>";
      }
      var giftHost = document.getElementById("gmRetentionGiftList");
      if (giftHost) {
        var rows = d.gift_codes || [];
        giftHost.innerHTML = rows.slice(0, 20).map(function (r) {
          return '<div class="baas-list-row"><div><div>' + esc(r.code) + '</div><div class="meta">' + esc(r.code_type || "shared") + " · " + esc(r.use_count) + "/" + esc(r.max_uses || "∞") + "</div></div></div>";
        }).join("") || '<div class="baas-list-row"><span>暂无兑换码</span></div>';
      }
    }

    function bind() {
      function afkPlayerId() {
        return (document.getElementById("gmAfkPlayerId") || {}).value.trim();
      }
      var snapBtn = document.getElementById("gmAfkSnapshotBtn");
      if (snapBtn) snapBtn.onclick = function () {
        var pid = afkPlayerId();
        if (!pid) { toast("请填写玩家 ID", "error"); return; }
        api("/afk/snapshot/" + encodeURIComponent(pid)).then(function (d) {
          var el = document.getElementById("gmAfkSnapshot");
          if (!el) return;
          el.classList.remove("is-hidden");
          el.classList.remove("baas-pre");
          var stage = d.stage_id != null ? d.stage_id : (d.progress && d.progress.stage_id);
          var stamina = d.stamina != null ? d.stamina : (d.energy != null ? d.energy : "—");
          var heroes = d.heroes || d.hero_list || [];
          var heroN = Array.isArray(heroes) ? heroes.length : (d.hero_count != null ? d.hero_count : "—");
          el.innerHTML =
            '<div class="baas-detail-grid">' +
            '<div class="baas-detail-block"><div class="lab">玩家</div><div class="val">' + esc(pid) + "</div></div>" +
            '<div class="baas-detail-block"><div class="lab">推图</div><div class="val">' + esc(stage != null ? stage : "—") + "</div></div>" +
            '<div class="baas-detail-block"><div class="lab">体力</div><div class="val">' + esc(stamina) + "</div></div>" +
            '<div class="baas-detail-block"><div class="lab">英雄数</div><div class="val">' + esc(heroN) + "</div></div>" +
            "</div>" +
            '<details class="baas-raw-details"><summary>原始快照</summary><pre class="baas-pre">' +
            esc(JSON.stringify(d, null, 2)) + "</pre></details>";
        }).catch(function (e) { toast(e.message, "error"); });
      };
      var grantHeroBtn = document.getElementById("gmAfkGrantHeroBtn");
      if (grantHeroBtn) grantHeroBtn.onclick = function () {
        api("/afk/grant-hero", { method: "POST", body: JSON.stringify({ player_id: afkPlayerId(), hero_id: Number(document.getElementById("gmAfkHeroId").value) }) })
          .then(function () { toast("英雄已发放", "success"); onAudit(); }).catch(function (e) { toast(e.message, "error"); });
      };
      var setHeroBtn = document.getElementById("gmAfkSetHeroBtn");
      if (setHeroBtn) setHeroBtn.onclick = function () {
        var body = { player_id: afkPlayerId(), hero_id: Number(document.getElementById("gmAfkHeroId").value) };
        var lv = document.getElementById("gmAfkHeroLevel").value;
        var st = document.getElementById("gmAfkHeroStar").value;
        var sh = document.getElementById("gmAfkHeroShards").value;
        if (lv) body.level = Number(lv);
        if (st) body.star = Number(st);
        if (sh) body.shards = Number(sh);
        api("/afk/set-hero", { method: "POST", body: JSON.stringify(body) })
          .then(function () { toast("英雄已更新", "success"); onAudit(); }).catch(function (e) { toast(e.message, "error"); });
      };
      var setStBtn = document.getElementById("gmAfkSetStaminaBtn");
      if (setStBtn) setStBtn.onclick = function () {
        api("/afk/set-stamina", { method: "POST", body: JSON.stringify({ player_id: afkPlayerId(), value: Number(document.getElementById("gmAfkStamina").value) }) })
          .then(function () { toast("体力已设置", "success"); }).catch(function (e) { toast(e.message, "error"); });
      };
      var setStageBtn = document.getElementById("gmAfkSetStageBtn");
      if (setStageBtn) setStageBtn.onclick = function () {
        api("/afk/set-pve-stage", { method: "POST", body: JSON.stringify({ player_id: afkPlayerId(), stage_id: document.getElementById("gmAfkStageId").value.trim() }) })
          .then(function () { toast("关卡已解锁", "success"); }).catch(function (e) { toast(e.message, "error"); });
      };
      var setEquipBtn = document.getElementById("gmAfkSetEquipBtn");
      if (setEquipBtn) setEquipBtn.onclick = function () {
        var enh = document.getElementById("gmAfkEnhance").value;
        api("/afk/set-equipment", {
          method: "POST",
          body: JSON.stringify({
            player_id: afkPlayerId(),
            slot: document.getElementById("gmAfkEquipSlot").value.trim(),
            enhance_level: enh ? Number(enh) : undefined
          })
        }).then(function () { toast("装备已设置", "success"); }).catch(function (e) { toast(e.message, "error"); });
      };
      var resetDgBtn = document.getElementById("gmAfkResetDgBtn");
      if (resetDgBtn) resetDgBtn.onclick = function () {
        api("/afk/reset-dungeons", { method: "POST", body: JSON.stringify({ player_id: afkPlayerId() }) })
          .then(function () { toast("副本次数已重置", "success"); }).catch(function (e) { toast(e.message, "error"); });
      };
      var retRefreshBtn = document.getElementById("gmRetentionRefreshBtn");
      if (retRefreshBtn) retRefreshBtn.onclick = function () { loadRetention().catch(function (e) { toast(e.message, "error"); }); };
      var retArenaBtn = document.getElementById("gmRetentionArenaSettleBtn");
      if (retArenaBtn) retArenaBtn.onclick = function () {
        if (!canEdit) return;
        api("/retention/arena-settle", { method: "POST", body: "{}" })
          .then(function (d) { toast("竞技赛季已结算，邮件 " + (d.mails_sent || 0), "success"); loadRetention(); onAudit(); })
          .catch(function (e) { toast(e.message, "error"); });
      };
      var retBpBtn = document.getElementById("gmRetentionBpRolloverBtn");
      if (retBpBtn) retBpBtn.onclick = function () {
        if (!canEdit) return;
        api("/retention/battlepass-rollover", { method: "POST", body: "{}" })
          .then(function (d) { toast("战令已 rollover → " + (d.new_season_id || ""), "success"); loadRetention(); onAudit(); })
          .catch(function (e) { toast(e.message, "error"); });
      };
      var retVipBtn = document.getElementById("gmRetentionVipBtn");
      if (retVipBtn) retVipBtn.onclick = function () {
        if (!canEdit) return;
        api("/retention/vip", {
          method: "POST",
          body: JSON.stringify({
            player_id: document.getElementById("gmRetentionPlayerId").value.trim(),
            vip_level: Number(document.getElementById("gmRetentionVipLevel").value || 0),
            vip_exp: Number(document.getElementById("gmRetentionVipExp").value || 0)
          })
        }).then(function () { toast("VIP 已设置", "success"); onAudit(); }).catch(function (e) { toast(e.message, "error"); });
      };
      var retTowerBtn = document.getElementById("gmRetentionTowerBtn");
      if (retTowerBtn) retTowerBtn.onclick = function () {
        if (!canEdit) return;
        api("/retention/tower-floor", {
          method: "POST",
          body: JSON.stringify({
            player_id: document.getElementById("gmRetentionPlayerId").value.trim(),
            floor: Number(document.getElementById("gmRetentionTowerFloor").value || 0),
            tower_id: document.getElementById("gmRetentionTowerId").value.trim() || "main"
          })
        }).then(function () { toast("爬塔层数已设置", "success"); onAudit(); }).catch(function (e) { toast(e.message, "error"); });
      };
    }

    return { bind: bind, loadRetention: loadRetention };
  }

  global.BaasGmAfkRetention = { create: create };
})(window);
