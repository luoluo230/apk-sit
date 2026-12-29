/**
 * 服务器管理 — 部署合格（联调 / 压测 / 汇总）结构化渲染。
 */
(function (global) {
  "use strict";

  function esc(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/"/g, "&quot;");
  }

  function pillClass(ok, tested) {
    if (!tested) return "sm-pill sm-pill--neutral";
    return ok ? "sm-pill sm-pill--ok" : "sm-pill sm-pill--bad";
  }

  function pillText(ok, tested, okLabel, badLabel) {
    if (!tested) return "未测";
    return ok ? (okLabel || "PASS") : (badLabel || "FAIL");
  }

  function badgeClass(zh) {
    var t = String(zh || "");
    if (t.indexOf("合格") >= 0 && t.indexOf("不") < 0) return "sm-pill sm-pill--ok";
    if (t.indexOf("不合格") >= 0 || t.indexOf("FAIL") >= 0) return "sm-pill sm-pill--bad";
    if (t.indexOf("待") >= 0) return "sm-pill sm-pill--warn";
    return "sm-pill sm-pill--neutral";
  }

  function checkCard(title, block, extrasHtml) {
    block = block || {};
    var tested = !!(block.saved_at || block.status || block.ok === true || block.ok === false || (block.failed_steps && block.failed_steps.length));
    if (typeof block.tested === "boolean") tested = block.tested;
    var ok = !!block.ok;
    var meta = [];
    if (block.saved_at) meta.push("更新 " + block.saved_at);
    if (block.status) meta.push("状态 " + block.status);
    if (block.mode) meta.push("模式 " + block.mode);
    if (block.success_rps != null && block.success_rps !== "") meta.push("成功 RPS " + block.success_rps);
    if (block.hint_zh) meta.push(block.hint_zh);
    var fails = block.failed_steps || [];
    return (
      '<article class="sm-qualify-check">' +
      '<div class="chk-head"><span class="chk-title">' + esc(title) + "</span>" +
      '<span class="' + pillClass(ok, tested) + '">' + esc(pillText(ok, tested)) + "</span></div>" +
      '<div class="chk-meta">' + esc(meta.join(" · ") || "暂无报告") + "</div>" +
      (fails.length
        ? '<ul class="chk-fail">' + fails.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>"
        : "") +
      (extrasHtml || "") +
      "</article>"
    );
  }

  function create(ctx) {
    var api = ctx.api;
    var getRuntime = ctx.getRuntime || function () { return null; };
    var getProjectId = ctx.getProjectId || function () { return ""; };

    function renderQualify(data, lastRaw) {
      var q = (data && data.qualify) || data || {};
      if (data && data.qualify) q = data.qualify;
      var badge = document.getElementById("smQualifyBadge");
      var hint = document.getElementById("smQualifyTierHint");
      var body = document.getElementById("smQualifyBody");
      var badgeZh = q.badge_zh || "未测";
      if (badge) {
        badge.textContent = badgeZh;
        badge.className = badgeClass(badgeZh);
      }
      var profile = (data && data.capacity_profile) || q.profile || {};
      if (hint) {
        hint.textContent =
          "档位 " + (data.capacity_tier || q.capacity_tier || "—") +
          " · CCU≤" + (profile.ccu_target || "—") +
          " · " + ((profile.recommend && profile.recommend.api) || "") +
          " · 规则: " + (q.rule_zh || "联调 ∧ 压测 ∧ 基建");
      }
      if (!body) return;

      var contract = q.contract || {};
      var load = q.load || {};
      var infra = q.infra || {};
      var infraBlock = {
        ok: infra.ok,
        tested: typeof infra.ok === "boolean",
        saved_at: "",
        hint_zh: infra.hint_zh ||
          (infra.redis_required && infra.redis && infra.redis.ok === false ? "Redis 不可用" : "") ||
          (infra.database_url_set === false ? "未配置 DATABASE_URL" : ""),
        status: infra.ok == null ? "暂无探测结果" : (infra.ok ? "基建正常" : "基建异常")
      };
      if (infra.ok !== undefined) infraBlock.ok = !!infra.ok;

      var html =
        '<div class="sm-qualify-checks">' +
        checkCard("联调合同", contract) +
        checkCard("压测", load) +
        checkCard("基建探针", infraBlock) +
        "</div>";

      var raw = lastRaw || {
        deployment_qualified: q.deployment_qualified,
        badge: q.badge_zh,
        contract: contract,
        load: load,
        infra: infra
      };
      html +=
        '<details class="sm-raw-details"><summary>原始报告（开发者）</summary><pre>' +
        esc(JSON.stringify(raw, null, 2)) +
        "</pre></details>";
      body.innerHTML = html;
    }

    function apiKey() {
      var input = document.getElementById("smQualifyApiKey");
      return input ? String(input.value || "").trim() : "";
    }

    function runQualify(kind) {
      var runtime = getRuntime();
      if (!runtime || !runtime.service_id) {
        alert("无服务 ID");
        return;
      }
      var key = apiKey();
      if (!key) {
        alert("请填写服务密钥（创建服务时下发的 api_secret）");
        return;
      }
      var projectId = getProjectId();
      var sid = runtime.service_id;
      var path =
        "/api/projects/" + encodeURIComponent(projectId) +
        "/baas/services/" + encodeURIComponent(sid) + "/qualify/" + kind;
      var payload = { api_key: key, use_local_app: true, smoke: kind === "load" };
      var out = document.getElementById("smQualifyBody");
      if (out) out.innerHTML = '<div class="sm-mon-empty">运行中…</div>';
      api(path, { method: "POST", body: JSON.stringify(payload) })
        .then(function (data) {
          return api(
            "/api/projects/" + encodeURIComponent(projectId) +
            "/baas/services/" + encodeURIComponent(sid) + "/qualify/status"
          ).then(function (status) {
            if (runtime !== getRuntime()) return;
            renderQualify({
              capacity_tier: runtime.capacity_tier,
              capacity_profile: runtime.capacity_profile,
              qualify: status
            }, data);
          });
        })
        .catch(function (e) {
          if (out) out.innerHTML = '<div class="sm-mon-empty" style="color:#cf1322">失败: ' + esc(e.message || e) + "</div>";
        });
    }

    function refreshStatus() {
      var runtime = getRuntime();
      if (!runtime || !runtime.service_id) return;
      var projectId = getProjectId();
      api(
        "/api/projects/" + encodeURIComponent(projectId) +
        "/baas/services/" + encodeURIComponent(runtime.service_id) + "/qualify/status"
      )
        .then(function (status) {
          if (runtime !== getRuntime()) return;
          renderQualify({
            capacity_tier: runtime.capacity_tier,
            capacity_profile: runtime.capacity_profile,
            qualify: status
          });
        })
        .catch(function (e) { alert(e.message || e); });
    }

    function bind() {
      var qContract = document.getElementById("smQualifyContractBtn");
      if (qContract) qContract.onclick = function () { runQualify("contract"); };
      var qLoad = document.getElementById("smQualifyLoadBtn");
      if (qLoad) qLoad.onclick = function () { runQualify("load"); };
      var qStatus = document.getElementById("smQualifyStatusBtn");
      if (qStatus) qStatus.onclick = refreshStatus;
    }

    return { renderQualify: renderQualify, bind: bind, runQualify: runQualify };
  }

  global.ServerManagementQualify = { create: create };
})(window);
