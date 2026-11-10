(function () {
  "use strict";

  var root = document.querySelector("[data-release-hub]");
  if (!root) return;

  var projectId = root.getAttribute("data-project-id") || "";
  var envSelect = document.getElementById("rhEnvSelect");
  var refreshBtn = document.getElementById("rhRefreshBtn");
  var prodWizard = document.getElementById("rhProdWizard");
  var promotionList = document.getElementById("rhPromotionList");
  var serverPromotionList = document.getElementById("rhServerPromotionList");
  var coordinatedList = document.getElementById("rhCoordinatedList");
  var pendingList = document.getElementById("rhPendingList");
  var runtimeLines = document.getElementById("rhRuntimeLines");
  var runtimeSummary = document.getElementById("rhRuntimeSummary");
  var storylineEl = document.getElementById("rhStoryline");
  var storylineDetail = document.getElementById("rhStorylineDetail");
  var storylineCta = document.getElementById("rhStorylineCta");
  var storylineDetailCta = document.getElementById("rhStorylineDetailCta");
  var storylineTitle = document.getElementById("rhStorylineTitle");
  var mainTrackHint = document.getElementById("rhMainTrackHint");
  var successRate = document.getElementById("rhSuccessRate");
  var serverSuccessRate = document.getElementById("rhServerSuccessRate");
  var mttrEl = document.getElementById("rhMttr");
  var verifiedEl = document.getElementById("rhVerified");
  var verifyFailedEl = document.getElementById("rhVerifyFailed");
  var publishFailedEl = document.getElementById("rhPublishFailed");
  var healthBreakdown = document.getElementById("rhHealthBreakdown");
  var healthTrend = document.getElementById("rhHealthTrend");
  var prodStartBtn = document.getElementById("rhProdStartBtn");

  function esc(v) {
    return String(v || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function api(path, opts) {
    opts = opts || {};
    return fetch(path, {
      method: opts.method || "GET",
      headers: Object.assign({ "Content-Type": "application/json" }, opts.headers || {}),
      body: opts.body ? JSON.stringify(opts.body) : undefined,
      credentials: "same-origin",
    }).then(function (res) {
      var ct = (res.headers.get("content-type") || "").toLowerCase();
      if (ct.indexOf("application/json") === -1) {
        var httpMsg =
          res.status >= 500
            ? "服务暂时不可用，请稍后刷新"
            : res.status === 401 || res.status === 403
              ? "登录已失效，请重新登录"
              : "请求失败（" + res.status + "）";
        throw new Error(httpMsg);
      }
      return res.json().then(function (data) {
        if (!res.ok || data.ok === false) {
          var err = data && data.error;
          var msg =
            typeof err === "string"
              ? err
              : err && typeof err === "object"
                ? err.message || err.error || "请求失败"
                : "请求失败";
          if (window.uiFriendlyError) msg = window.uiFriendlyError(new Error(msg), msg);
          throw new Error(msg || "请求失败");
        }
        return data.data;
      });
    });
  }

  function showLoadError(msg) {
    var text = msg || "加载失败";
    if (storylineDetail) storylineDetail.textContent = text;
    if (storylineEl) storylineEl.innerHTML = "";
    if (runtimeSummary) runtimeSummary.textContent = text;
    if (runtimeLines) runtimeLines.innerHTML = '<div class="rh-empty">' + esc(text) + "</div>";
    if (pendingList) pendingList.innerHTML = '<div class="rh-empty">' + esc(text) + "</div>";
    if (promotionList) promotionList.innerHTML = '<div class="rh-empty">' + esc(text) + "</div>";
    if (serverPromotionList) serverPromotionList.innerHTML = '<div class="rh-empty">' + esc(text) + "</div>";
    if (coordinatedList) coordinatedList.innerHTML = '<div class="rh-empty">' + esc(text) + "</div>";
  }

  function toast(msg) {
    var el = document.createElement("div");
    el.className = "rh-toast";
    el.textContent = msg;
    document.body.appendChild(el);
    setTimeout(function () {
      el.remove();
    }, 3600);
  }

  function selectedEnv() {
    return (envSelect && envSelect.value) || root.getAttribute("data-env-key") || "development";
  }

  function coordinatedStatusClass(state, opType) {
    if (state === "failed") return " rh-status--fail";
    if (state === "deploying") return " rh-status--deploy";
    if (state === "ok") return opType === "rollback" ? " rh-status--ok" : " rh-status--ok";
    return "";
  }

  function coordinatedOpLabel(row) {
    if (row.op_type === "rollback") {
      return row.label || "联合回滚";
    }
    return row.label || row.state || "协同发布";
  }

  function renderEnvSelect(envDefs, selected) {
    if (!envSelect) return;
    envSelect.innerHTML = (envDefs || [])
      .map(function (row) {
        var ek = row.env_key || "";
        var label = row.label || ek;
        var sel = ek === selected ? " selected" : "";
        return '<option value="' + esc(ek) + '"' + sel + ">" + esc(label) + "</option>";
      })
      .join("");
  }

  function renderRuntime(snapshot) {
    snapshot = snapshot || {};
    if (runtimeSummary) runtimeSummary.textContent = snapshot.summary || "";
    if (!runtimeLines) return;
    var rows = snapshot.lines || [];
    if (!rows.length) {
      runtimeLines.innerHTML = '<div class="rh-empty">当前环境没有交付线</div>';
      return;
    }
    runtimeLines.innerHTML = rows
      .map(function (row) {
        var live = row.bundle_id
          ? esc(row.version_name || "未命名") + " / " + esc(row.version_code || "—")
          : "尚未激活线上 Bundle";
        var meta = esc(row.channel_name || "") + " · " + esc(row.platform_label || row.platform || "");
        if (row.bundle_id) meta += " · " + esc(row.bundle_id);
        var badge = row.bundle_id
          ? '<span class="rh-status rh-status--ok">线上</span>'
          : '<span class="rh-status rh-status--warn">空</span>';
        return (
          '<div class="rh-runtime-row"><div class="rh-runtime-main"><strong>' +
          live +
          "</strong><small>" +
          meta +
          '</small></div><div class="rh-runtime-actions">' +
          badge +
          '<a class="rh-btn rh-btn--sm rh-btn--ghost" href="' +
          esc(row.href || "#") +
          '">详情</a></div></div>'
        );
      })
      .join("");
  }

  function renderStoryline(story) {
    story = story || {};
    if (storylineTitle) {
      storylineTitle.textContent = story.track_title || "当前发布单";
    }
    if (mainTrackHint) {
      mainTrackHint.textContent =
        (story.main_track && story.main_track.hint) ||
        "下方七步是单次发布单内部进度；发版主轨在「版本与管线」。";
    }
    if (storylineDetail) {
      var title = story.title || "";
      var detail = story.detail || "";
      storylineDetail.textContent =
        title && detail ? title + " — " + detail : title || detail || "当前环境暂无进行中的发布单";
    }
    var primaryCta = document.getElementById("rhPrimaryCta");
    if (primaryCta && story.primary && story.primary.href) {
      primaryCta.href = story.primary.href;
      primaryCta.textContent = story.primary.label || "去版本与管线";
    }
    if (storylineCta && story.primary) {
      storylineCta.textContent = story.primary.label || "版本与管线";
      storylineCta.href = story.primary.href || storylineCta.href;
    }
    if (storylineDetailCta) {
      var secondary = story.secondary || {};
      var detailHref =
        secondary.href ||
        story.order_detail_href ||
        (storylineDetailCta.getAttribute("href") || "#");
      storylineDetailCta.textContent = secondary.label || "查看发布单";
      storylineDetailCta.href = detailHref;
      storylineDetailCta.hidden = !detailHref || detailHref === "#";
      storylineDetailCta.classList.remove("rh-btn--primary");
      storylineDetailCta.classList.add("rh-btn--ghost");
    }
    if (!storylineEl) return;
    var steps = story.steps || [];
    if (!steps.length) {
      storylineEl.innerHTML = '<li class="rh-empty rh-empty--inline">暂无发布单进度</li>';
      return;
    }
    storylineEl.innerHTML = steps
      .map(function (step) {
        return (
          '<li class="rh-storyline__step rh-storyline__step--' +
          esc(step.state || "todo") +
          '" data-help-desc="' +
          esc(step.desc || "") +
          '"><strong>' +
          esc(step.label) +
          "</strong></li>"
        );
      })
      .join("");
  }

  function renderWizard(steps) {
    if (!prodWizard) return;
    prodWizard.innerHTML = (steps || [])
      .map(function (step) {
        return "<li><strong>" + esc(step.label) + "</strong> — " + esc(step.desc) + "</li>";
      })
      .join("");
  }

  function renderHealth(health) {
    health = health || {};
    var client = health.client || health;
    var server = health.server || {};
    function setMetric(el, text, empty) {
      if (!el) return;
      el.textContent = empty ? "暂无" : text;
      el.classList.toggle("pm-empty-dash", !!empty);
      if (empty) el.setAttribute("data-empty", "1");
      else el.removeAttribute("data-empty");
    }
    if (successRate) {
      var clientRate = client.success_rate_pct != null ? client.success_rate_pct : health.success_rate_pct;
      setMetric(successRate, clientRate != null ? clientRate + "%" : "暂无", clientRate == null);
    }
    if (serverSuccessRate) {
      setMetric(
        serverSuccessRate,
        server.success_rate_pct != null ? server.success_rate_pct + "%" : "暂无",
        server.success_rate_pct == null
      );
    }
    if (mttrEl) {
      setMetric(mttrEl, health.mttr_minutes != null ? health.mttr_minutes + " 分" : "暂无", health.mttr_minutes == null);
    }
    var verifiedVal = client.verified_count ?? health.verified_count;
    setMetric(verifiedEl, String(verifiedVal ?? "暂无"), verifiedVal == null);
    var verifyFailedVal = client.verify_failed_count ?? health.verify_failed_count;
    setMetric(verifyFailedEl, String(verifyFailedVal ?? "暂无"), verifyFailedVal == null);
    var publishFailedVal = client.publish_failed_count ?? health.publish_failed_count;
    setMetric(publishFailedEl, String(publishFailedVal ?? "暂无"), publishFailedVal == null);

    if (healthBreakdown) {
      var envRows = health.by_env || [];
      var platRows = health.by_platform || [];
      if (!envRows.length && !platRows.length) {
        healthBreakdown.innerHTML = "";
      } else {
        var envHtml = envRows.length
          ? "<div class=\"rh-health-table-wrap\"><h3>按环境</h3><table class=\"rh-health-table\"><thead><tr><th>环境</th><th>客户端</th><th>服务端</th></tr></thead><tbody>" +
            envRows.map(function (row) {
              return "<tr><td>" + esc(row.env_key) + "</td><td>" +
                esc(row.client_success_rate_pct != null ? row.client_success_rate_pct + "%" : "—") +
                "</td><td>" + esc(row.server_success_rate_pct != null ? row.server_success_rate_pct + "%" : "—") + "</td></tr>";
            }).join("") + "</tbody></table></div>"
          : "";
        var platHtml = platRows.length
          ? "<div class=\"rh-health-table-wrap\"><h3>按平台</h3><table class=\"rh-health-table\"><thead><tr><th>平台</th><th>客户端成功率</th><th>失败</th></tr></thead><tbody>" +
            platRows.map(function (row) {
              return "<tr><td>" + esc(row.platform) + "</td><td>" +
                esc(row.client_success_rate_pct != null ? row.client_success_rate_pct + "%" : "—") +
                "</td><td>" + esc(row.client_failed_count ?? 0) + "</td></tr>";
            }).join("") + "</tbody></table></div>"
          : "";
        healthBreakdown.innerHTML = envHtml + platHtml;
      }
    }

    if (healthTrend) {
      var trend = health.daily_trend || [];
      if (!trend.length) {
        healthTrend.innerHTML = "";
      } else {
        healthTrend.innerHTML =
          "<h3>日趋势</h3><div class=\"rh-trend-bars\">" +
          trend.map(function (row) {
            var total = (row.client_verified || 0) + (row.client_failed || 0) + (row.server_deployed || 0) + (row.server_failed || 0);
            var ok = (row.client_verified || 0) + (row.server_deployed || 0);
            var pct = total ? Math.round((ok / total) * 100) : 0;
            return "<div class=\"rh-trend-bar\" title=\"" + esc(row.date) + " 成功 " + ok + " / " + total + "\">" +
              "<span class=\"rh-trend-bar__fill\" style=\"height:" + Math.max(8, pct) + "%\"></span>" +
              "<small>" + esc((row.date || "").slice(5)) + "</small></div>";
          }).join("") +
          "</div>";
      }
    }
  }

  function bindClientPromotionButtons() {
    if (!promotionList) return;
    promotionList.querySelectorAll(".rh-promote-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.disabled) return;
        var bundleId = btn.getAttribute("data-bundle");
        var targetEnv = btn.getAttribute("data-target");
        btn.disabled = true;
        api("/api/projects/" + encodeURIComponent(projectId) + "/artifact-promotions", {
          method: "POST",
          body: { source_bundle_id: bundleId, target_env_key: targetEnv },
        })
          .then(function (data) {
            if (data && data.requires_promotion_approval) {
              toast("已提交 QA 审批，请至审批中心处理");
              loadHub();
              return;
            }
            if (data && data.edit_href) {
              window.location.href = data.edit_href;
            } else {
              toast("客户端制品已晋级");
              loadHub();
            }
          })
          .catch(function (err) {
            toast(err.message || "晋级失败");
            btn.disabled = false;
          });
      });
    });
  }

  function renderPromotions(candidates) {
    if (!promotionList) return;
    if (!candidates || !candidates.length) {
      promotionList.innerHTML = '<div class="rh-empty">暂无可晋级客户端制品</div>';
      return;
    }
    promotionList.innerHTML = candidates
      .map(function (row) {
        var targets = (row.target_envs || [])
          .map(function (t) {
            var disabled = t.version_ready ? "" : " disabled";
            var title = t.version_ready ? "晋级到 " + t.env_label : "目标环境缺少 VersionCode";
            if (t.version_ready && t.requires_promotion_approval) {
              title += "（需 QA 审批）";
            }
            return (
              '<button type="button" class="rh-btn rh-btn--sm rh-btn--ghost rh-promote-btn"' +
              disabled +
              ' data-bundle="' +
              esc(row.bundle_id) +
              '" data-target="' +
              esc(t.env_key) +
              '" title="' +
              esc(title) +
              '">' +
              esc(t.env_label) +
              "</button>"
            );
          })
          .join("");
        return (
          '<div class="rh-promotion-row"><div class="rh-promotion-main"><strong>' +
          esc(row.version_name) +
          " / " +
          esc(row.version_code) +
          "</strong><small>" +
          esc(row.source_env_label) +
          " · " +
          esc(row.channel_name) +
          " · " +
          esc(row.platform) +
          '</small></div><div class="rh-promotion-actions">' +
          targets +
          "</div></div>"
        );
      })
      .join("");
    bindClientPromotionButtons();
  }

  function deployServerRelease(serverReleaseId, btn) {
    if (!serverReleaseId) return;
    if (btn) btn.disabled = true;
    api(
      "/api/admin/projects/" +
        encodeURIComponent(projectId) +
        "/server-releases/" +
        encodeURIComponent(serverReleaseId) +
        "/deploy",
      { method: "POST", body: {} }
    )
      .then(function () {
        toast("服务端部署已触发");
        loadHub();
      })
      .catch(function (err) {
        toast(err.message || "部署失败");
        if (btn) btn.disabled = false;
      });
  }

  function bindServerPromotionButtons() {
    if (!serverPromotionList) return;
    serverPromotionList.querySelectorAll(".rh-server-promote-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        if (btn.disabled) return;
        var sroId = btn.getAttribute("data-sro");
        var targetEnv = btn.getAttribute("data-target");
        btn.disabled = true;
        api("/api/projects/" + encodeURIComponent(projectId) + "/server-artifact-promotions", {
          method: "POST",
          body: { source_server_release_id: sroId, target_env_key: targetEnv },
        })
          .then(function (data) {
            if (data && data.requires_promotion_approval) {
              toast("已提交 QA 审批，审批通过后可部署");
              loadHub();
              return;
            }
            var newSro = (data && data.server_release_id) || "";
            toast("服务端制品已晋级至 " + ((data && data.target_env_label) || targetEnv));
            if (newSro && window.confirm("是否立即部署到目标环境？")) {
              deployServerRelease(newSro);
            } else {
              loadHub();
            }
          })
          .catch(function (err) {
            toast(err.message || "服务端晋级失败");
            btn.disabled = false;
          });
      });
    });
    serverPromotionList.querySelectorAll(".rh-server-deploy-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        deployServerRelease(btn.getAttribute("data-sro"), btn);
      });
    });
  }

  function renderServerPromotions(candidates) {
    if (!serverPromotionList) return;
    if (!candidates || !candidates.length) {
      serverPromotionList.innerHTML = '<div class="rh-empty">暂无可晋级服务端制品</div>';
      return;
    }
    serverPromotionList.innerHTML = candidates
      .map(function (row) {
        var targets = (row.target_envs || [])
          .map(function (t) {
            if (t.already_promoted) {
              var existing = t.existing_server_release_id || "";
              return (
                '<span class="rh-tag rh-tag--server" title="已晋级">' +
                esc(t.env_label) +
                " · 已晋级</span>" +
                (existing
                  ? '<button type="button" class="rh-btn rh-btn--sm rh-btn--secondary rh-server-deploy-btn" data-sro="' +
                    esc(existing) +
                    '">部署</button>'
                  : "")
              );
            }
            return (
              '<button type="button" class="rh-btn rh-btn--sm rh-btn--ghost rh-server-promote-btn" data-sro="' +
              esc(row.server_release_id) +
              '" data-target="' +
              esc(t.env_key) +
              '" title="晋级到 ' +
              esc(t.env_label) +
              '">' +
              esc(t.env_label) +
              "</button>"
            );
          })
          .join("");
        var services = (row.target_services || []).join(", ");
        return (
          '<div class="rh-promotion-row"><div class="rh-promotion-main"><strong>' +
          esc(row.version_label || "—") +
          " · " +
          esc(row.protocol_version || "v1") +
          "</strong><small>" +
          esc(row.source_env_label) +
          " · 拓扑 " +
          esc(row.topology_id || "—") +
          (services ? " · 服务 " + esc(services) : "") +
          "</small></div><div class=\"rh-promotion-actions\">" +
          targets +
          "</div></div>"
        );
      })
      .join("");
    bindServerPromotionButtons();
  }

  function renderCoordinatedFeed(items) {
    if (!coordinatedList) return;
    if (!items || !items.length) {
      coordinatedList.innerHTML = '<div class="rh-empty">暂无协同发布记录</div>';
      return;
    }
    coordinatedList.innerHTML = items
      .map(function (row) {
        var opType = row.op_type || "deploy";
        var statusCls = coordinatedStatusClass(row.state, opType);
        var detail = row.detail
          ? '<div class="rh-coordinated-detail">' + esc(row.detail) + "</div>"
          : "";
        var opTag =
          '<span class="rh-tag rh-tag--server">' +
          (opType === "rollback" ? "联合回滚" : "协同发布") +
          "</span>";
        var meta =
          esc(row.env_label) +
          " · " +
          esc(row.channel_name || "") +
          " · " +
          esc(row.platform || "") +
          (row.server_release_id ? " · SRO " + esc(row.server_release_id) : "");
        var actions =
          '<a class="rh-btn rh-btn--sm rh-btn--ghost" href="' +
          esc(row.order_href) +
          '">详情</a>';
        if (row.server_release_id) {
          actions +=
            '<a class="rh-btn rh-btn--sm rh-btn--ghost" href="' +
            esc(row.server_href) +
            '">服务器</a>';
          if (opType === "deploy" && (row.state === "deploying" || row.state === "pending")) {
            actions +=
              '<button type="button" class="rh-btn rh-btn--sm rh-btn--secondary rh-server-deploy-btn" data-sro="' +
              esc(row.server_release_id) +
              '">重试部署</button>';
          }
        }
        return (
          '<div class="rh-coordinated-row"><div class="rh-coordinated-main">' +
          opTag +
          "<strong>" +
          esc(row.version_name) +
          " / " +
          esc(row.version_code) +
          '</strong><small>' +
          meta +
          "</small>" +
          detail +
          '</div><div class="rh-coordinated-actions"><span class="rh-status' +
          statusCls +
          '">' +
          esc(coordinatedOpLabel(row)) +
          "</span>" +
          actions +
          "</div></div>"
        );
      })
      .join("");
    coordinatedList.querySelectorAll(".rh-server-deploy-btn").forEach(function (btn) {
      btn.addEventListener("click", function () {
        deployServerRelease(btn.getAttribute("data-sro"), btn);
      });
    });
  }

  function renderPending(items) {
    if (!pendingList) return;
    if (!items || !items.length) {
      pendingList.innerHTML = '<div class="rh-empty">暂无待处理发布单</div>';
      return;
    }
    pendingList.innerHTML = items
      .map(function (row) {
        var action = row.next_action || {};
        var statusCls = row.status === "awaiting_approval" ? " rh-status--warn" : " rh-status--ok";
        var coord = row.coordinated_deploy;
        var coordBadge = "";
        if (coord && coord.label) {
          coordBadge =
            '<span class="rh-status rh-tag--server' +
            coordinatedStatusClass(coord.state) +
            '">' +
            esc(coord.label) +
            "</span>";
        }
        return (
          '<div class="rh-pending-row"><div class="rh-pending-main"><strong>' +
          esc(row.version_name) +
          " / " +
          esc(row.version_code) +
          '</strong><small>' +
          esc(row.env_label) +
          " · " +
          esc(row.channel_name || "") +
          " · " +
          esc(row.platform || "") +
          '</small></div><div class="rh-pending-badges">' +
          coordBadge +
          '<span class="rh-status' +
          statusCls +
          '">' +
          esc(row.status_label || row.status) +
          '</span><a class="rh-btn rh-btn--sm rh-btn--ghost" href="' +
          esc(row.href) +
          '">详情</a></div></div>'
        );
      })
      .join("");
  }

  function loadHub() {
    var env = selectedEnv();
    return api(
      "/api/projects/" + encodeURIComponent(projectId) + "/release-hub?env_key=" + encodeURIComponent(env)
    ).then(function (data) {
      renderEnvSelect(data.env_defs, data.selected_env);
      renderRuntime(data.runtime_snapshot);
      renderStoryline(data.storyline);
      renderWizard(data.prod_wizard_steps);
      renderHealth(data.release_health);
      renderPromotions(data.promotion_candidates);
      renderServerPromotions(data.server_promotion_candidates);
      renderCoordinatedFeed(data.coordinated_deploy_feed);
      renderPending(data.pending_actions);
      if (prodStartBtn) {
        prodStartBtn.hidden = selectedEnv() !== "production";
        if (data.quick_actions && data.quick_actions.prod_release) {
          prodStartBtn.href = data.quick_actions.prod_release;
        }
      }
    });
  }

  if (envSelect) {
    envSelect.addEventListener("change", function () {
      loadHub().catch(function (err) {
        toast(err.message || "加载失败");
      });
    });
  }
  if (refreshBtn) {
    refreshBtn.addEventListener("click", function () {
      loadHub().catch(function (err) {
        toast(err.message || "加载失败");
      });
    });
  }

  loadHub().catch(function (err) {
    showLoadError(err.message || "加载失败");
    toast(err.message || "加载失败");
  });
})();
