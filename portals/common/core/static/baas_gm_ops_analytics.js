/**
 * BaaS GM 运营分析台（P4-05/P4-06）：总览 / 整体观察 / 留存 / 漏斗 / 功能 / 广告 / 变现。
 */
(function (global) {
  "use strict";

  var Charts = global.BaasGmOpsCharts || {};
  var featureDetailKey = "pve";
  var compareState = { features: [], holistic: [] };

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function fmtRate(v, isRate) {
    var n = Number(v || 0);
    if (isRate) return (n * 100).toFixed(1) + "%";
    if (n > 0 && n <= 1.5 && String(v).indexOf(".") >= 0) return (n * 100).toFixed(1) + "%";
    return String(Math.round(n * 100) / 100);
  }

  function defaultRange() {
    var to = new Date();
    var from = new Date(to.getTime() - 6 * 86400000);
    function iso(d) {
      return d.toISOString().slice(0, 10);
    }
    return { from: iso(from), to: iso(to) };
  }

  function ensureRange(fromId, toId) {
    var range = defaultRange();
    var fromEl = document.getElementById(fromId);
    var toEl = document.getElementById(toId);
    if (fromEl && !fromEl.value) fromEl.value = range.from;
    if (toEl && !toEl.value) toEl.value = range.to;
    return {
      from: (fromEl && fromEl.value) || range.from,
      to: (toEl && toEl.value) || range.to
    };
  }

  function metaHtml(d) {
    return (
      '<span class="baas-kpi-chip">env <b>' + esc(d.env_key || "-") + "</b></span>" +
      '<span class="baas-kpi-chip">区间 <b>' + esc(d.from) + " ~ " + esc(d.to) + "</b></span>"
    );
  }

  function renderKpiGrid(hostId, rows) {
    var host = document.getElementById(hostId);
    if (!host) return;
    rows = rows || [];
    if (!rows.length) {
      host.innerHTML = '<div class="baas-tel-empty">暂无 KPI</div>';
      return;
    }
    host.innerHTML = rows.map(function (k) {
      var rate = !!k.is_rate || k.metric_key === "d1_retention" || k.metric_key === "pay_rate" ||
        String(k.metric_key || "").indexOf("retention") >= 0 || String(k.metric_key || "").indexOf("churn") >= 0 ||
        String(k.metric_key || "").indexOf("heat_") === 0 || String(k.metric_key || "").indexOf("rate") >= 0;
      var st = k.status || "";
      return (
        '<article class="baas-tel-kpi' + (st ? " is-" + esc(st) : "") + '">' +
        '<div class="baas-tel-kpi-body">' +
        '<div class="lab">' + esc(k.label) + "</div>" +
        '<div class="val">' + esc(fmtRate(k.value, rate)) + "</div>" +
        (k.target != null ? '<div class="tgt">目标 ' + esc(fmtRate(k.target, rate)) + "</div>" : "") +
        "</div></article>"
      );
    }).join("");
  }

  function renderTable(hostId, columns, rows) {
    var host = document.getElementById(hostId);
    if (!host) return;
    if (!(rows || []).length) {
      host.innerHTML = '<div class="baas-tel-empty">暂无明细</div>';
      return;
    }
    var thead = columns.map(function (c) { return "<th>" + esc(c.label) + "</th>"; }).join("");
    var body = rows.map(function (r) {
      return "<tr>" + columns.map(function (c) {
        var v = r[c.key];
        var text = c.rate ? fmtRate(v, true) : esc(v);
        return "<td>" + text + "</td>";
      }).join("") + "</tr>";
    }).join("");
    host.innerHTML = '<table class="baas-ops-table"><thead><tr>' + thead + "</tr></thead><tbody>" + body + "</tbody></table>";
  }

  function create(ctx) {
    var api = ctx.api;
    var toast = ctx.toast || function () {};
    var canEdit = !!ctx.canEdit;
    var switchPane = typeof ctx.switchPane === "function" ? ctx.switchPane : function () {};

    async function loadRaw() {
      var hoursEl = document.getElementById("gmTelHours");
      var hours = hoursEl ? Number(hoursEl.value || 24) : 24;
      var d = await api("/telemetry/summary?hours=" + encodeURIComponent(hours));
      var host = document.getElementById("gmTelCounts");
      var samples = document.getElementById("gmTelSamples");
      var rows = d.by_event || [];
      if (host) {
        host.innerHTML = rows.length
          ? rows.map(function (r) {
              return '<div class="baas-list-row"><b>' + esc(r.event_name) + "</b> <span>" + esc(r.count) + "</span></div>";
            }).join("")
          : '<div class="baas-tel-empty">暂无事件</div>';
      }
      if (samples) {
        var recent = d.recent || [];
        if (!recent.length) {
          samples.innerHTML = '<div class="baas-tel-empty">暂无样本</div>';
        } else {
          samples.innerHTML =
            '<table class="baas-ops-table"><thead><tr><th>时间</th><th>玩家</th><th>事件</th><th>摘要</th></tr></thead><tbody>' +
            recent.slice(0, 40).map(function (ev) {
              var props = ev.props || ev.props_json || {};
              if (typeof props === "string") {
                try { props = JSON.parse(props); } catch (e) { props = {}; }
              }
              var summary = Object.keys(props || {}).slice(0, 3).map(function (k) {
                return k + "=" + props[k];
              }).join(", ");
              return "<tr><td>" + esc(ev.server_ts || ev.ts || "") + "</td><td>" +
                esc(ev.player_id || "") + "</td><td>" + esc(ev.event_name || ev.name || "") +
                "</td><td>" + esc(summary || "—") + "</td></tr>";
            }).join("") +
            "</tbody></table>";
        }
      }
    }

    async function loadOverview() {
      var range = ensureRange("gmOpsOvFrom", "gmOpsOvTo");
      var d = await api(
        "/telemetry/cockpit?from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to)
      );
      var meta = document.getElementById("gmOpsOvMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      var advice = document.getElementById("gmOpsOvAdvice");
      if (advice) {
        var msgs = d.advice || [];
        advice.innerHTML = msgs.length
          ? '<div class="baas-tel-advice-card"><img src="/static/project_ui/svg/status_warning.svg" alt=""><div><strong>看板建议</strong><ul>' +
            msgs.map(function (m) { return "<li>" + esc(m) + "</li>"; }).join("") +
            "</ul></div></div>"
          : '<div class="baas-tel-advice-card is-ok"><img src="/static/project_ui/svg/status_success.svg" alt=""><div><strong>暂无建议</strong><ul><li>指标平稳或数据不足。</li></ul></div></div>';
      }
      renderKpiGrid("gmOpsOvKpis", d.kpis || []);
      var sparks = document.getElementById("gmOpsOvSparks");
      if (sparks) {
        sparks.innerHTML = (d.sparks || []).map(function (s) {
          var spark = Charts.sparkline ? Charts.sparkline(s.values || []) : "";
          return (
            '<div class="baas-ops-spark-card"><div class="lab">' + esc(s.key) + "</div>" + spark + "</div>"
          );
        }).join("") || '<div class="baas-tel-empty">暂无趋势</div>';
      }
      var mods = document.getElementById("gmOpsOvModules");
      if (mods) {
        mods.innerHTML = (d.modules || []).map(function (m) {
          return (
            '<button type="button" class="baas-ops-module-card" data-ops-jump="' + esc(m.id) + '">' +
            "<strong>" + esc(m.label) + "</strong><span>" + esc(m.hint) + "</span></button>"
          );
        }).join("");
        mods.querySelectorAll("[data-ops-jump]").forEach(function (btn) {
          btn.onclick = function () { switchPane(btn.getAttribute("data-ops-jump")); };
        });
      }
      var goalsHost = document.getElementById("gmOpsOvGoals");
      if (goalsHost) {
        goalsHost.innerHTML = (d.goals || []).map(function (g, idx) {
          return (
            '<div class="baas-tel-goal-row" data-idx="' + idx + '">' +
            '<span class="baas-status-dot ' + esc(g.status || "green") + '"></span>' +
            '<label><span>指标 key</span><input data-g-key value="' + esc(g.metric_key) + '" ' +
            (canEdit ? "" : "disabled") + "></label>" +
            '<label><span>目标值</span><input type="number" step="0.01" data-g-target value="' +
            esc(g.target) + '" ' + (canEdit ? "" : "disabled") + "></label>" +
            '<label><span>预警比例</span><input type="number" step="0.01" data-g-warn value="' +
            esc(g.warn_ratio) + '" ' + (canEdit ? "" : "disabled") + "></label></div>"
          );
        }).join("") || '<div class="baas-tel-empty">暂无目标</div>';
      }
      await loadRaw();
    }

    async function loadRetention() {
      var range = ensureRange("gmOpsRetFrom", "gmOpsRetTo");
      var d = await api(
        "/telemetry/modules/retention?from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to)
      );
      var meta = document.getElementById("gmOpsRetMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      renderKpiGrid("gmOpsRetKpis", d.kpis || []);
      var line = document.getElementById("gmOpsRetLine");
      if (line) line.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.retention_line) : "";
      var churn = document.getElementById("gmOpsRetChurn");
      if (churn) churn.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.churn_line) : "";
      var bar = document.getElementById("gmOpsRetBar");
      if (bar) bar.innerHTML = Charts.barChart ? Charts.barChart(d.charts.new_users_bar) : "";
      var note = document.getElementById("gmOpsRetNote");
      if (note) note.textContent = d.footnote || "";
      renderTable("gmOpsRetTable", [
        { key: "day", label: "日期" },
        { key: "new_users", label: "新增" },
        { key: "d1_retention", label: "D1", rate: true },
        { key: "d3_retention", label: "D3", rate: true },
        { key: "d7_retention", label: "D7", rate: true },
        { key: "churn_d1", label: "次日流失", rate: true }
      ], d.table || []);
    }

    async function loadFunnel() {
      var range = ensureRange("gmOpsFunFrom", "gmOpsFunTo");
      var d = await api(
        "/telemetry/modules/funnel?from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to)
      );
      var meta = document.getElementById("gmOpsFunMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      renderKpiGrid("gmOpsFunKpis", d.kpis || []);
      var bar = document.getElementById("gmOpsFunBar");
      if (bar) bar.innerHTML = Charts.barChart ? Charts.barChart(d.charts.funnel_bar) : "";
      var line = document.getElementById("gmOpsFunLine");
      if (line) line.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.funnel_line) : "";
      renderTable("gmOpsFunTable", [
        { key: "day", label: "日期" },
        { key: "app_open", label: "启动" },
        { key: "login", label: "登录" },
        { key: "login_rate", label: "登录转化", rate: true }
      ], d.table || []);
    }

    function renderCompare(hostId, features, selected, onChange) {
      var host = document.getElementById(hostId);
      if (!host) return;
      features = features || [];
      var sel = {};
      (selected || []).forEach(function (k) { sel[k] = true; });
      host.innerHTML =
        '<div class="baas-ops-compare-label">对照功能</div>' +
        '<div class="baas-ops-compare-list">' +
        features.map(function (f) {
          return (
            '<label class="baas-ops-compare-item">' +
            '<input type="checkbox" data-feat-key="' + esc(f.key) + '"' + (sel[f.key] ? " checked" : "") + ">" +
            esc(f.label) +
            "</label>"
          );
        }).join("") +
        "</div>";
      host.querySelectorAll("[data-feat-key]").forEach(function (inp) {
        inp.onchange = function () {
          var keys = [];
          host.querySelectorAll("[data-feat-key]:checked").forEach(function (el) {
            keys.push(el.getAttribute("data-feat-key"));
          });
          onChange(keys);
        };
      });
    }

    function selectedCompare(hostId, fallback) {
      var host = document.getElementById(hostId);
      var keys = [];
      if (host) {
        host.querySelectorAll("[data-feat-key]:checked").forEach(function (el) {
          keys.push(el.getAttribute("data-feat-key"));
        });
      }
      return keys.length ? keys : (fallback || []);
    }

    async function loadFeatures() {
      var range = ensureRange("gmOpsFeatFrom", "gmOpsFeatTo");
      var cmp = selectedCompare("gmOpsFeatCompare", compareState.features).join(",");
      var d = await api(
        "/telemetry/modules/features?from=" + encodeURIComponent(range.from) +
        "&to=" + encodeURIComponent(range.to) +
        "&compare=" + encodeURIComponent(cmp)
      );
      compareState.features = d.compare_keys || [];
      renderCompare("gmOpsFeatCompare", d.features || [], compareState.features, function (keys) {
        compareState.features = keys;
        loadFeatures().catch(function (e) { toast(e.message, "error"); });
      });
      var meta = document.getElementById("gmOpsFeatMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      var note = document.getElementById("gmOpsFeatNote");
      if (note) note.textContent = d.footnote || "";
      renderKpiGrid("gmOpsFeatKpis", d.kpis || []);
      var bar = document.getElementById("gmOpsFeatBar");
      if (bar) bar.innerHTML = Charts.barChart ? Charts.barChart(d.charts.heat_bar) : "";
      var line = document.getElementById("gmOpsFeatLine");
      if (line) line.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.heat_line) : "";
      var lift = document.getElementById("gmOpsFeatLift");
      if (lift) lift.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.lift_line) : "";
      renderTable("gmOpsFeatTable", [
        { key: "label", label: "功能" },
        { key: "value", label: "参与率", rate: true },
        { key: "lift_d1", label: "D1 lift", rate: true },
        { key: "target", label: "目标", rate: true },
        { key: "status", label: "状态" },
        { key: "feature_key", label: "详情" }
      ], (d.table || []).map(function (r) {
        return Object.assign({}, r, { feature_key: r.feature_key });
      }));
      var host = document.getElementById("gmOpsFeatTable");
      if (host) {
        host.querySelectorAll("tbody tr").forEach(function (tr, i) {
          var row = (d.table || [])[i];
          if (!row) return;
          var td = tr.lastElementChild;
          if (td) {
            td.innerHTML = '<button type="button" class="pm-btn baas-ops-link" data-open-feat="' +
              esc(row.feature_key) + '">查看</button>';
          }
        });
        host.querySelectorAll("[data-open-feat]").forEach(function (btn) {
          btn.onclick = function () {
            featureDetailKey = btn.getAttribute("data-open-feat") || "pve";
            switchPane("ops-feature-detail");
          };
        });
      }
    }

    async function loadFeatureDetail() {
      var range = ensureRange("gmOpsFdFrom", "gmOpsFdTo");
      var sel = document.getElementById("gmOpsFdFeature");
      if (sel && sel.value) featureDetailKey = sel.value;
      var d = await api(
        "/telemetry/modules/feature-detail?feature=" + encodeURIComponent(featureDetailKey) +
        "&from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to)
      );
      if (sel) {
        var opts = (d.features || []).map(function (f) {
          return '<option value="' + esc(f.key) + '"' + (f.key === featureDetailKey ? " selected" : "") + ">" +
            esc(f.label) + "</option>";
        }).join("");
        if (opts) sel.innerHTML = opts;
        sel.value = featureDetailKey;
        sel.onchange = function () {
          featureDetailKey = sel.value;
          loadFeatureDetail().catch(function (e) { toast(e.message, "error"); });
        };
      }
      var title = document.getElementById("gmOpsFdTitle");
      if (title) title.textContent = (d.label || featureDetailKey) + " · 功能详情";
      var meta = document.getElementById("gmOpsFdMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      var note = document.getElementById("gmOpsFdNote");
      if (note) note.textContent = d.footnote || "";
      renderKpiGrid("gmOpsFdKpis", d.kpis || []);
      var heat = document.getElementById("gmOpsFdHeat");
      if (heat) heat.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.heat_line) : "";
      var lift = document.getElementById("gmOpsFdLift");
      if (lift) lift.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.lift_line) : "";
      var sbar = document.getElementById("gmOpsFdStepsBar");
      if (sbar) sbar.innerHTML = Charts.barChart ? Charts.barChart(d.charts.steps_bar) : "";
      renderTable("gmOpsFdSteps", [
        { key: "label", label: "步骤" },
        { key: "value", label: "人数/均值" },
        { key: "drop_rate", label: "相对流失", rate: true },
        { key: "source", label: "来源" }
      ], (d.steps || []).map(function (s) {
        return {
          label: s.label,
          value: Math.round((s.value || 0) * 100) / 100,
          drop_rate: s.drop_rate == null ? "" : s.drop_rate,
          source: s.source
        };
      }));
      renderTable("gmOpsFdTable", [
        { key: "day", label: "日期" },
        { key: "heat", label: "参与率", rate: true },
        { key: "lift_d1", label: "D1 lift", rate: true },
        { key: "touch", label: "触达人数" }
      ], d.table || []);
    }

    async function loadHolistic() {
      var range = ensureRange("gmOpsHolFrom", "gmOpsHolTo");
      var cmp = selectedCompare("gmOpsHolCompare", compareState.holistic).join(",");
      var d = await api(
        "/telemetry/modules/holistic?from=" + encodeURIComponent(range.from) +
        "&to=" + encodeURIComponent(range.to) +
        "&compare=" + encodeURIComponent(cmp)
      );
      compareState.holistic = d.compare_keys || [];
      renderCompare("gmOpsHolCompare", d.features || [], compareState.holistic, function (keys) {
        compareState.holistic = keys;
        loadHolistic().catch(function (e) { toast(e.message, "error"); });
      });
      var meta = document.getElementById("gmOpsHolMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      var note = document.getElementById("gmOpsHolNote");
      if (note) note.textContent = d.footnote || "";
      renderKpiGrid("gmOpsHolKpis", d.kpis || []);
      var ret = document.getElementById("gmOpsHolRet");
      if (ret) ret.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.retention_line) : "";
      var fun = document.getElementById("gmOpsHolFun");
      if (fun) fun.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.funnel_line) : "";
      var heat = document.getElementById("gmOpsHolHeat");
      if (heat) heat.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.heat_line) : "";
      var lift = document.getElementById("gmOpsHolLift");
      if (lift) lift.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.lift_line) : "";
      renderTable("gmOpsHolTable", [
        { key: "label", label: "功能" },
        { key: "heat", label: "参与率", rate: true },
        { key: "lift_d1", label: "D1 lift", rate: true },
        { key: "signal", label: "信号" }
      ], d.table || []);
    }

    async function loadAds() {
      var range = ensureRange("gmOpsAdsFrom", "gmOpsAdsTo");
      var d = await api(
        "/telemetry/modules/ads?from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to)
      );
      var meta = document.getElementById("gmOpsAdsMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      var note = document.getElementById("gmOpsAdsNote");
      if (note) note.textContent = d.footnote || "";
      renderKpiGrid("gmOpsAdsKpis", d.kpis || []);
      var vol = document.getElementById("gmOpsAdsVol");
      if (vol) vol.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.volume_line) : "";
      var users = document.getElementById("gmOpsAdsUsers");
      if (users) users.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.users_line) : "";
      var typ = document.getElementById("gmOpsAdsType");
      if (typ) typ.innerHTML = Charts.barChart ? Charts.barChart(d.charts.type_bar) : "";
      var hour = document.getElementById("gmOpsAdsHour");
      if (hour) hour.innerHTML = Charts.barChart ? Charts.barChart(d.charts.hour_bar) : "";
      var fbar = document.getElementById("gmOpsAdsFeatBar");
      if (fbar) fbar.innerHTML = Charts.barChart ? Charts.barChart(d.charts.feat_bar) : "";
      renderTable("gmOpsAdsFeatTable", [
        { key: "label", label: "功能" },
        { key: "show", label: "展示" },
        { key: "complete", label: "完播" },
        { key: "skip", label: "中断" },
        { key: "click", label: "点击" },
        { key: "skip_rate", label: "中断率", rate: true },
        { key: "revenue", label: "收益指数" }
      ], d.by_feature || []);
      renderTable("gmOpsAdsTable", [
        { key: "day", label: "日期" },
        { key: "show", label: "展示" },
        { key: "users", label: "人数" },
        { key: "avg_per_user", label: "人均" },
        { key: "complete", label: "完播" },
        { key: "skip", label: "中断" },
        { key: "click", label: "点击" },
        { key: "complete_rate", label: "完播率", rate: true },
        { key: "skip_rate", label: "中断率", rate: true },
        { key: "revenue", label: "收益" }
      ], d.table || []);
    }

    async function loadMoney() {
      var range = ensureRange("gmOpsMoneyFrom", "gmOpsMoneyTo");
      var d = await api(
        "/telemetry/modules/money?from=" + encodeURIComponent(range.from) + "&to=" + encodeURIComponent(range.to)
      );
      var meta = document.getElementById("gmOpsMoneyMeta");
      if (meta) meta.innerHTML = metaHtml(d);
      renderKpiGrid("gmOpsMoneyKpis", d.kpis || []);
      var bar = document.getElementById("gmOpsMoneyBar");
      if (bar) bar.innerHTML = Charts.barChart ? Charts.barChart(d.charts.volume_bar) : "";
      var pay = document.getElementById("gmOpsMoneyPay");
      if (pay) pay.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.pay_rate_line) : "";
      var line = document.getElementById("gmOpsMoneyLine");
      if (line) line.innerHTML = Charts.lineChart ? Charts.lineChart(d.charts.money_line) : "";
      renderTable("gmOpsMoneyTable", [
        { key: "day", label: "日期" },
        { key: "iap", label: "IAP" },
        { key: "shop", label: "商城" },
        { key: "iap_fail", label: "失败" },
        { key: "payers", label: "付费人数" },
        { key: "pay_rate", label: "付费率", rate: true }
      ], d.table || []);
    }

    var loaders = {
      "ops-overview": loadOverview,
      "ops-holistic": loadHolistic,
      "ops-retention": loadRetention,
      "ops-funnel": loadFunnel,
      "ops-features": loadFeatures,
      "ops-feature-detail": loadFeatureDetail,
      "ops-ads": loadAds,
      "ops-money": loadMoney,
      telemetry: loadOverview
    };

    function onPane(paneId) {
      var fn = loaders[paneId];
      return fn ? fn() : Promise.resolve();
    }

    function bind() {
      document.querySelectorAll("[data-ops-refresh]").forEach(function (btn) {
        btn.onclick = function () {
          var m = btn.getAttribute("data-ops-refresh");
          var map = {
            overview: loadOverview,
            holistic: loadHolistic,
            retention: loadRetention,
            funnel: loadFunnel,
            features: loadFeatures,
            "feature-detail": loadFeatureDetail,
            ads: loadAds,
            money: loadMoney
          };
          var fn = map[m];
          if (fn) fn().catch(function (e) { toast(e.message, "error"); });
        };
      });
      var back = document.getElementById("gmOpsFdBack");
      if (back) {
        back.onclick = function () { switchPane("ops-features"); };
      }
      var rollup = document.querySelector("[data-ops-rollup]");
      if (rollup) {
        rollup.onclick = function () {
          if (!canEdit) return;
          api("/telemetry/rollup", { method: "POST", body: "{}" })
            .then(function () {
              toast("已重算今日", "success");
              return loadOverview();
            })
            .catch(function (e) { toast(e.message, "error"); });
        };
      }
      var rawBtn = document.getElementById("gmTelRawBtn");
      if (rawBtn) {
        rawBtn.onclick = function () {
          loadRaw().catch(function (e) { toast(e.message, "error"); });
        };
      }
      var goalsSave = document.getElementById("gmOpsOvGoalsSave");
      if (goalsSave) {
        goalsSave.onclick = function () {
          if (!canEdit) return;
          var rows = [];
          document.querySelectorAll("#gmOpsOvGoals .baas-tel-goal-row").forEach(function (row) {
            rows.push({
              metric_key: (row.querySelector("[data-g-key]") || {}).value || "",
              target: Number((row.querySelector("[data-g-target]") || {}).value || 0),
              warn_ratio: Number((row.querySelector("[data-g-warn]") || {}).value || 0.8)
            });
          });
          api("/telemetry/goals", { method: "PUT", body: JSON.stringify({ goals: rows }) })
            .then(function () {
              toast("目标已保存", "success");
              return loadOverview();
            })
            .catch(function (e) { toast(e.message, "error"); });
        };
      }
    }

    return { onPane: onPane, bind: bind };
  }

  global.BaasGmOpsAnalytics = { create: create };
})(window);
