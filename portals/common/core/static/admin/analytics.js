(() => {
  "use strict";
  const opts = {credentials:"same-origin"};
  function setText(id, text) {
    var el = document.getElementById(id);
    if (el) el.textContent = text;
  }
  function escapeValue(value) {
    const node = document.createElement("span");
    node.textContent = String(value);
    return node.innerHTML;
  }
  function setHtml(id, html) {
    var el = document.getElementById(id);
    if (el) el.innerHTML = html;
  }
  function showLoginTip() {
    var tip = document.getElementById("dashboardTip");
    if (tip) tip.hidden = false;
  }
  const project = document.querySelector(".analytics-filter [name=project]").value;
  function fetchJson(url, interval = false) {
    const params = new URLSearchParams();
    if (project) params.set("project", project);
    if (interval) {
      const form = document.querySelector(".analytics-filter");
      params.set("from", form.elements.from.defaultValue);
      params.set("to", form.elements.to.defaultValue);
    }
    if (params.size) url += "?" + params;
    return fetch(url, opts).then(function(response) {
      if (!response.ok) throw new Error(response.status);
      return response.json();
    });
  }

  fetchJson("/api/analytics/trends").then(function(d) {
    try {
      var el = document.getElementById("trendsChart");
      var trendLabels = (d && d.labels) || [];
      var trendData = (d && d.data) || [];
      var trendMax = trendData.length ? Math.max.apply(null, trendData) : 0;
      const delta = d.week_over_week_pct;
      const comparison = Number.isFinite(delta)
        ? "环比 " + (delta > 0 ? "+" : "") + delta + "%" : "上周无下载，无法计算环比";
      setText("trendsSummary", "本周 " + d.this_week + " 次，上周 " + d.last_week + " 次。" + comparison + "。");
      if (!trendLabels.length || !trendMax) {
        setText("trendsSummary", "暂无趋势数据，后续下载记录会在此显示。");
        return;
      }
      trendLabels.forEach(function(label, i) {
        const n = Number(trendData[i]);
        const column = document.createElement("div");
        const bar = document.createElement("b");
        column.title = label + " 起一周下载 " + n + " 次";
        bar.style.height = (n * 100 / trendMax) + "px";
        column.append(String(n), bar, label.slice(5));
        el.append(column);
      });
      el.hidden = false;
    } catch (e) {
      setText("trendsSummary", "趋势加载失败");
      showLoginTip();
    }
  }).catch(function() {
    setText("trendsSummary", "趋势加载失败");
    showLoginTip();
  });

  fetchJson("/api/analytics/version-stats").then(function(d) {
    try {
      var html = (d && d.items && d.items.length)
        ? d.items.slice(0, 10).map(function(x) { return "<div>" + escapeValue(x.project) + " v" + escapeValue(x.version) + "：" + x.downloads + " 次 (" + x.pct + "%)</div>"; }).join("")
        : "<span class=\"pm-empty-dash\">暂无</span>";
      setHtml("versionStats", html);
    } catch (e) {
      setText("versionStats", "加载失败");
    }
  }).catch(function() {
    setText("versionStats", "加载失败");
    showLoginTip();
  });

  function shareLabel(item, total) {
    if (item.count > 0 && item.pct === 0) return "不足 0.1%";
    if (item.count < total && item.pct === 100) return "超过 99.9%";
    return item.pct + "%";
  }

  fetchJson("/api/analytics/source-stats", true).then(function(d) {
    try {
      var html = (d && d.items && d.items.length)
        ? d.items.map(function(x) { return "<div>" + escapeValue(x.label) + " " + x.count + " 次 (" + shareLabel(x, d.total) + ")</div>"; }).join("")
        : "<span class=\"pm-empty-dash\">暂无（按日记录后的下载会区分站内、扫码和直链）</span>";
      setHtml("sourceStats", html);
    } catch (e) {
      setText("sourceStats", "加载失败");
    }
  }).catch(function() {
    setText("sourceStats", "加载失败");
    showLoginTip();
  });

  fetchJson("/api/analytics/region-stats").then(function(d) {
    try {
      var html = (d && d.items && d.items.length)
        ? d.items.slice(0, 10).map(function(x) { return "<div>" + escapeValue(x.country) + " " + x.count + " 次</div>"; }).join("")
        : "<span class=\"pm-empty-dash\">暂无地域数据</span>";
      setHtml("regionStats", html);
    } catch (e) {
      setText("regionStats", "加载失败");
    }
  }).catch(function() {
    setText("regionStats", "加载失败");
    showLoginTip();
  });

  fetchJson("/api/analytics/retention", true).then(function(d) {
    try {
      setText("retentionStats", "累计下载 " + d.total_all_time + " 次。区间下载 " + d.total_downloads
        + " 次，其中 " + d.downloads_with_ip + " 次有 IP 记录。去重 IP " + d.distinct_ips
        + " 个。" + (Number.isFinite(d.avg_per_ip) ? "平均每个 IP 下载 " + d.avg_per_ip + " 次。" : "无有效 IP，无法计算平均值。"));
    } catch (e) {
      setText("retentionStats", "加载失败");
    }
  }).catch(function() {
    setText("retentionStats", "加载失败");
    showLoginTip();
  });
})();
