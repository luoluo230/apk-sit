/**
 * Agent 详情页 — 实时指标折线图。
 * 由 ops_platform_agent_detail.js 注入 esc / getDetail。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var esc = ctx.esc || function (v) { return String(v == null ? "" : v); };
    var getDetail = ctx.getDetail || function () { return {}; };

    function formatClock(value) {
      if (!value) return "--";
      var ms = Date.parse(value);
      if (!Number.isFinite(ms)) return "--";
      var date = new Date(ms);
      var pad = function (num) { return String(num).padStart(2, "0"); };
      return [pad(date.getHours()), pad(date.getMinutes()), pad(date.getSeconds())].join(":");
    }

    function lineChartData() {
      var detail = getDetail() || {};
      var history = detail.metrics_history || {};
      var points = Array.isArray(history.points) ? history.points : [];
      var livePoints = points.filter(function (point) {
        return point && Number.isFinite(Date.parse(point.time || ""));
      }).slice(-24);
      function tickLabels(series) {
        if (series.length < 2) return ["--", "--", "--"];
        var midIndex = Math.floor((series.length - 1) / 2);
        return [
          formatClock(series[0].time),
          formatClock(series[midIndex].time),
          formatClock(series[series.length - 1].time)
        ];
      }
      function build(key) {
        var series = livePoints.filter(function (point) {
          return point[key] != null && point[key] !== '' && Number.isFinite(Number(point[key]));
        });
        if (series.length < 2) {
          return { values: [], labels: ["--", "--", "--"], live: false };
        }
        return {
          values: series.map(function (point) { return Number(point[key]); }),
          labels: tickLabels(series),
          live: true
        };
      }
      return {
        cpu: build("cpu_percent"),
        mem: build("mem_percent"),
        disk: build("disk_percent")
      };
    }

    function chartYScale(values) {
      var nums = (values || []).map(function (v) { return Number(v); }).filter(function (v) {
        return Number.isFinite(v);
      });
      if (!nums.length) return { min: 0, max: 100, adaptive: false };
      var min = Math.min.apply(null, nums);
      var max = Math.max.apply(null, nums);
      if (max - min < 0.01) {
        var center = min;
        var pad = Math.max(0.5, center * 0.05);
        return { min: Math.max(0, center - pad), max: Math.min(100, center + pad), adaptive: true };
      }
      if (max - min < 15) {
        var pad2 = Math.max((max - min) * 0.2, 0.3);
        return { min: Math.max(0, min - pad2), max: Math.min(100, max + pad2), adaptive: true };
      }
      return { min: 0, max: 100, adaptive: false };
    }

    function formatChartTick(value) {
      var num = Number(value);
      if (!Number.isFinite(num)) return "--";
      return String(Math.round(num * 10) / 10);
    }

    function chartMarkup(title, color, chart, shownValue) {
      var values = chart && Array.isArray(chart.values) ? chart.values : [];
      var labels = chart && Array.isArray(chart.labels) ? chart.labels : ["--", "--", "--"];
      var valueText = shownValue === "--" ? "--" : String(shownValue) + "%";
      if (values.length < 2) {
        return "" +
          '<div class="agent-chart">' +
            '<div class="agent-chart-head"><span>' + esc(title) + "</span><strong>" + esc(valueText) + "</strong></div>" +
            '<div class="agent-chart-scale"><span>100</span><span>50</span><span>0</span></div>' +
            '<div class="agent-chart-empty">暂无实时采样</div>' +
            '<div class="agent-chart-scale"><span>' + esc(labels[0]) + "</span><span>" + esc(labels[1]) + "</span><span>" + esc(labels[2]) + "</span></div>" +
          "</div>";
      }
      var scale = chartYScale(values);
      var span = Math.max(0.001, scale.max - scale.min);
      var points = values.map(function (value, index) {
        var x = values.length === 1 ? 0 : (index / (values.length - 1)) * 240;
        var clamped = Math.max(scale.min, Math.min(scale.max, Number(value) || scale.min));
        var y = 90 - ((clamped - scale.min) / span) * 72;
        return x + "," + y;
      }).join(" ");
      var yTop = formatChartTick(scale.max);
      var yMid = formatChartTick((scale.min + scale.max) / 2);
      var yBot = formatChartTick(scale.min);
      var adaptiveNote = scale.adaptive ? '<span class="agent-chart-adaptive">自适应刻度</span>' : "";
      return "" +
        '<div class="agent-chart">' +
          '<div class="agent-chart-head"><span>' + esc(title) + adaptiveNote + "</span><strong>" + esc(valueText) + "</strong></div>" +
          '<div class="agent-chart-scale"><span>' + esc(yTop) + '</span><span>' + esc(yMid) + '</span><span>' + esc(yBot) + '</span></div>' +
          '<svg viewBox="0 0 240 100" preserveAspectRatio="none">' +
            '<polyline points="' + esc(points) + '" fill="none" stroke="' + esc(color) + '" stroke-width="3" stroke-linecap="round"></polyline>' +
          "</svg>" +
          '<div class="agent-chart-scale"><span>' + esc(labels[0]) + "</span><span>" + esc(labels[1]) + "</span><span>" + esc(labels[2]) + "</span></div>" +
        "</div>";
    }

    return {
      lineChartData: lineChartData,
      chartMarkup: chartMarkup,
      formatClock: formatClock
    };
  }

  global.OpsPlatformAgentCharts = { create: create };
})(window);
