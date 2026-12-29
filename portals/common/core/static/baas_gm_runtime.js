/**
 * BaaS GM — 房间对战 + GameServer 健康/踢人/维护。
 */
(function (global) {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function create(ctx) {
    var api = ctx.api;
    var toast = ctx.toast || function () {};
    var canEdit = !!ctx.canEdit;
    var onAudit = typeof ctx.onAudit === "function" ? ctx.onAudit : function () {};

    async function loadRooms() {
      var statusEl = document.getElementById("gmRoomStatus");
      var status = statusEl ? statusEl.value : "";
      var rows = await api("/rooms?limit=50" + (status ? "&status=" + encodeURIComponent(status) : ""));
      var host = document.getElementById("gmRoomList");
      if (!host) return;
      host.innerHTML = rows.length
        ? rows.map(function (r) {
            return '<div class="baas-list-row"><div><div><b>' + esc(r.room_id) + "</b> · " + esc(r.status) + "</div>" +
              '<div class="meta">' + esc((r.players || []).join(", ")) + " · battle=" + esc(r.battle_id || "-") + " · frames=" + esc(r.frame_count || 0) + "</div></div>" +
              '<div class="actions">' +
              '<button type="button" class="pm-btn pm-btn--ghost" data-room-detail="' + esc(r.room_id) + '">详情</button>' +
              (canEdit ? '<button type="button" class="pm-btn pm-btn--ghost" data-room-close="' + esc(r.room_id) + '">解散</button>' : "") +
              "</div></div>";
          }).join("")
        : '<div class="baas-list-row"><span>暂无在线房间（请先在休闲服务配置中启用 PVP）</span></div>';
      host.querySelectorAll("[data-room-detail]").forEach(function (btn) {
        btn.onclick = function () { showRoomDetail(btn.getAttribute("data-room-detail")); };
      });
      host.querySelectorAll("[data-room-close]").forEach(function (btn) {
        btn.onclick = function () {
          if (!confirm("确认强制解散该房间？")) return;
          api("/rooms/" + encodeURIComponent(btn.getAttribute("data-room-close")) + "/close", {
            method: "POST",
            body: JSON.stringify({ reason: "gm_force_close" })
          }).then(function () { loadRooms(); toast("房间已解散", "success"); onAudit(); })
            .catch(function (e) { toast(e.message, "error"); });
        };
      });
      var replays = await api("/rooms/replays?limit=10");
      var rpHost = document.getElementById("gmReplayList");
      if (rpHost) {
        rpHost.innerHTML = (replays || []).length
          ? replays.map(function (r) {
              return '<div class="baas-list-row"><div><div>' + esc(r.replay_id) + '</div><div class="meta">' + esc(r.battle_id || "") + " · " + esc(r.created_at || "") + "</div></div></div>";
            }).join("")
          : '<div class="baas-list-row"><span>暂无回放</span></div>';
      }
    }

    async function showRoomDetail(roomId) {
      var d = await api("/rooms/" + encodeURIComponent(roomId));
      var box = document.getElementById("gmRoomDetail");
      if (!box) return;
      box.classList.remove("is-hidden");
      var actions = canEdit
        ? '<div class="baas-form-actions">' +
          '<button type="button" class="pm-btn" id="gmRoomFinishBtn">强制结束对局</button>' +
          '<input id="gmRoomKickTarget" type="text" placeholder="踢出 player_id" style="max-width:200px">' +
          '<button type="button" class="pm-btn" id="gmRoomKickBtn">踢人</button>' +
          "</div>"
        : "";
      var players = d.players || d.members || [];
      var playerRows = (Array.isArray(players) ? players : []).map(function (p) {
        var id = typeof p === "string" ? p : (p.player_id || p.id || "");
        var name = typeof p === "string" ? p : (p.display_name || p.name || id);
        return "<tr><td>" + esc(name) + "</td><td>" + esc(id) + "</td></tr>";
      }).join("");
      box.innerHTML =
        actions +
        '<div class="baas-detail-grid">' +
        '<div class="baas-detail-block"><div class="lab">房间</div><div class="val">' + esc(d.room_id || roomId) + "</div></div>" +
        '<div class="baas-detail-block"><div class="lab">状态</div><div class="val">' + esc(d.status || "—") + "</div></div>" +
        '<div class="baas-detail-block"><div class="lab">对局</div><div class="val">' + esc(d.battle_id || "—") + "</div></div>" +
        '<div class="baas-detail-block"><div class="lab">人数</div><div class="val">' +
        esc((d.player_count != null ? d.player_count : (Array.isArray(players) ? players.length : "—"))) +
        "</div></div></div>" +
        (playerRows
          ? '<table class="baas-ops-table" style="margin-top:10px"><thead><tr><th>玩家</th><th>ID</th></tr></thead><tbody>' +
            playerRows + "</tbody></table>"
          : "") +
        '<details class="baas-raw-details"><summary>原始数据</summary><pre class="baas-pre">' +
        esc(JSON.stringify(d, null, 2)) + "</pre></details>";
      var finishBtn = document.getElementById("gmRoomFinishBtn");
      if (finishBtn) {
        finishBtn.onclick = function () {
          api("/rooms/" + encodeURIComponent(roomId) + "/finish", {
            method: "POST",
            body: JSON.stringify({ result: { reason: "gm" } })
          })
            .then(function () { loadRooms(); showRoomDetail(roomId); toast("对局已结束", "success"); })
            .catch(function (e) { toast(e.message, "error"); });
        };
      }
      var kickBtn = document.getElementById("gmRoomKickBtn");
      if (kickBtn) {
        kickBtn.onclick = function () {
          var target = (document.getElementById("gmRoomKickTarget") || {}).value || "";
          if (!target.trim()) { toast("请填写 player_id", "error"); return; }
          api("/rooms/" + encodeURIComponent(roomId) + "/kick", {
            method: "POST",
            body: JSON.stringify({ player_id: target.trim() })
          })
            .then(function () { loadRooms(); showRoomDetail(roomId); toast("已踢出", "success"); })
            .catch(function (e) { toast(e.message, "error"); });
        };
      }
    }

    let gateway = null;
    let healthSequence = 0;
    function syncGatewayButtons() {
      ["gmGsMaintBtn", "gmGsStopBtn", "gmGsKickBtn"].forEach(function (id) {
        const button = document.getElementById(id);
        if (button) button.disabled = !canEdit || !gateway?.running || !!button.dataset.busy;
      });
    }

    async function loadGsHealth() {
      const host = document.getElementById("gmGsHealth");
      if (!host) return;
      const request = ++healthSequence;
      gateway = null;
      syncGatewayButtons();
      host.dataset.state = "loading";
      host.textContent = "正在核实网关状态…";
      try {
        const data = await api("/gameserver/health");
        if (request !== healthSequence) return;
        gateway = data;
        host.dataset.state = !data.running ? "offline" : data.ready ? "online" : "degraded";
        const status = data.running ? (data.ready ? "在线" : "运行中，依赖未就绪") : "未运行";
        host.innerHTML = '<span class="baas-kpi-chip">' + esc(data.target) + ' <b>' + status + "</b></span>";
      } catch (error) {
        if (request === healthSequence) {
          host.dataset.state = "error";
          host.textContent = error.message;
        }
      } finally {
        if (request === healthSequence) syncGatewayButtons();
      }
    }

    function bindGatewayAction(id, broadcast) {
      const button = document.getElementById(id);
      if (!button || !canEdit) return;
      button.onclick = async function () {
        if (button.disabled || button.dataset.busy || !gateway?.running) return;
        const selected = gateway.target;
        const message = document.getElementById("gmGsMessage").value.trim();
        if (!message || message.length > 500) return toast("请填写 1 至 500 个字符的通知", "error");
        button.dataset.busy = "1";
        try {
          const agreed = await window.PortalUI.confirmAction({
            title: broadcast ? "发送维护广播？" : "停止网关？",
            message: broadcast ? "仅通知在线玩家，不暂停写入，不停止网关。" : "在线玩家将收到断线通知。此操作会中断连接。",
            details: {"服务": ctx.serviceId, "环境": ctx.envKey, "网关": selected, "通知": message},
            action: broadcast ? "发送广播" : "停止网关",
            danger: !broadcast
          });
          if (!agreed) return;
          button.disabled = true;
          const result = await api(broadcast ? "/gameserver/maintenance" : "/gameserver/stop", {
            method: "POST", body: JSON.stringify({message, gateway_id: selected})
          });
          if (broadcast) {
            toast("网关 " + result.target + " 已向 " + result.sent + " 个在线连接发送广播", "success");
          } else {
            toast("网关 " + result.target + " 已停止", "success");
            loadGsHealth();
          }
          onAudit();
        } catch (error) {
          toast(error.message, "error");
        } finally {
          delete button.dataset.busy;
          syncGatewayButtons();
        }
      };
    }

    function bind() {
      var gsHealthBtn = document.getElementById("gmGsHealthBtn");
      if (gsHealthBtn) {
        gsHealthBtn.onclick = function () {
          loadGsHealth().catch(function (e) { toast(e.message, "error"); });
        };
      }
      var gsKickBtn = document.getElementById("gmGsKickBtn");
      if (gsKickBtn) {
        gsKickBtn.onclick = function () {
          var target = document.getElementById("gmGsKickTarget").value.trim();
          if (!target) { toast("请填写玩家 ID 或 token", "error"); return; }
          var body = target.indexOf("_") >= 0 && target.length < 64 ? { player_id: target } : { session_token: target };
          api("/gameserver/kick", { method: "POST", body: JSON.stringify(body) })
            .then(function () { toast("踢人请求已发送", "success"); onAudit(); })
            .catch(function (e) { toast(e.message, "error"); });
        };
      }
      bindGatewayAction("gmGsMaintBtn", true);
      bindGatewayAction("gmGsStopBtn", false);
      var roomRefreshBtn = document.getElementById("gmRoomRefreshBtn");
      if (roomRefreshBtn) {
        roomRefreshBtn.onclick = function () {
          loadRooms().catch(function (e) { toast(e.message, "error"); });
        };
      }
      var roomStatusEl = document.getElementById("gmRoomStatus");
      if (roomStatusEl) {
        roomStatusEl.onchange = function () {
          loadRooms().catch(function (e) { toast(e.message, "error"); });
        };
      }
    }

    function onPane(paneId) {
      if (paneId === "rooms") return loadRooms();
      if (paneId === "gameserver") return loadGsHealth();
      return Promise.resolve();
    }

    return { loadRooms: loadRooms, loadGsHealth: loadGsHealth, bind: bind, onPane: onPane };
  }

  global.BaasGmRuntime = { create: create };
})(window);
