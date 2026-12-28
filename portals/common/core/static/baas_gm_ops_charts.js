/**
 * Local SVG charts for BaaS ops analytics (no Chart.js CDN).
 */
(function (global) {
  "use strict";

  var COLORS = ["#1677ff", "#52c41a", "#faad14", "#ff4d4f", "#722ed1", "#13c2c2", "#eb2f96"];

  function esc(s) {
    return String(s == null ? "" : s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
  }

  function maxOf(arr) {
    var m = 0;
    for (var i = 0; i < arr.length; i++) {
      var n = Number(arr[i] || 0);
      if (n > m) m = n;
    }
    return m;
  }

  function flattenSeries(series) {
    var out = [];
    (series || []).forEach(function (s) {
      (s.values || []).forEach(function (v) { out.push(Number(v || 0)); });
    });
    return out;
  }

  function lineChart(spec, opts) {
    opts = opts || {};
    var width = opts.width || 640;
    var height = opts.height || 220;
    var padL = 42;
    var padR = 12;
    var padT = 16;
    var padB = 36;
    var days = (spec && spec.days) || [];
    var series = (spec && spec.series) || [];
    if (!days.length || !series.length) {
      return '<div class="baas-ops-chart-empty">暂无趋势数据</div>';
    }
    var all = flattenSeries(series);
    var maxV = maxOf(all) || 1;
    var innerW = width - padL - padR;
    var innerH = height - padT - padB;
    var n = days.length;
    var grid = "";
    for (var g = 0; g <= 4; g++) {
      var gy = padT + (innerH * g) / 4;
      var gv = maxV * (1 - g / 4);
      grid +=
        '<line x1="' + padL + '" y1="' + gy.toFixed(1) + '" x2="' + (width - padR) + '" y2="' +
        gy.toFixed(1) + '" class="baas-ops-grid"/>' +
        '<text x="' + (padL - 6) + '" y="' + (gy + 3).toFixed(1) + '" class="baas-ops-axis" text-anchor="end">' +
        (gv >= 1 ? gv.toFixed(0) : gv.toFixed(2)) + "</text>";
    }
    var paths = "";
    series.forEach(function (s, si) {
      var vals = s.values || [];
      var pts = vals.map(function (v, i) {
        var x = padL + (n <= 1 ? innerW / 2 : (i / (n - 1)) * innerW);
        var y = padT + innerH - (Number(v || 0) / maxV) * innerH;
        return x.toFixed(1) + "," + y.toFixed(1);
      }).join(" ");
      var color = COLORS[si % COLORS.length];
      paths +=
        '<polyline fill="none" stroke="' + color + '" stroke-width="2" points="' + pts + '"/>';
      vals.forEach(function (v, i) {
        var x = padL + (n <= 1 ? innerW / 2 : (i / (n - 1)) * innerW);
        var y = padT + innerH - (Number(v || 0) / maxV) * innerH;
        paths +=
          '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="3" fill="' + color + '">' +
          '<title>' + esc(s.label || s.key) + " · " + esc(days[i]) + " · " + esc(v) + "</title></circle>";
      });
    });
    var xLabels = "";
    var step = Math.max(1, Math.ceil(n / 7));
    for (var i = 0; i < n; i += step) {
      var x = padL + (n <= 1 ? innerW / 2 : (i / (n - 1)) * innerW);
      xLabels +=
        '<text x="' + x.toFixed(1) + '" y="' + (height - 10) + '" class="baas-ops-axis" text-anchor="middle">' +
        esc(String(days[i]).slice(5)) + "</text>";
    }
    var legend = series.map(function (s, si) {
      return (
        '<span class="baas-ops-legend-item"><i style="background:' + COLORS[si % COLORS.length] + '"></i>' +
        esc(s.label || s.key) + "</span>"
      );
    }).join("");
    return (
      '<div class="baas-ops-chart">' +
      '<div class="baas-ops-legend">' + legend + "</div>" +
      '<svg viewBox="0 0 ' + width + " " + height + '" class="baas-ops-svg" preserveAspectRatio="xMidYMid meet">' +
      grid + paths + xLabels +
      "</svg></div>"
    );
  }

  function barChart(spec, opts) {
    opts = opts || {};
    var width = opts.width || 640;
    var height = opts.height || 220;
    var padL = 42;
    var padR = 12;
    var padT = 16;
    var padB = 48;
    var cats = (spec && spec.categories) || [];
    var values = (spec && spec.values) || [];
    if (!cats.length) {
      return '<div class="baas-ops-chart-empty">暂无柱状数据</div>';
    }
    var maxV = maxOf(values) || 1;
    var innerW = width - padL - padR;
    var innerH = height - padT - padB;
    var n = cats.length;
    var gap = 8;
    var barW = Math.max(8, (innerW - gap * (n + 1)) / n);
    var grid = "";
    for (var g = 0; g <= 4; g++) {
      var gy = padT + (innerH * g) / 4;
      var gv = maxV * (1 - g / 4);
      grid +=
        '<line x1="' + padL + '" y1="' + gy.toFixed(1) + '" x2="' + (width - padR) + '" y2="' +
        gy.toFixed(1) + '" class="baas-ops-grid"/>' +
        '<text x="' + (padL - 6) + '" y="' + (gy + 3).toFixed(1) + '" class="baas-ops-axis" text-anchor="end">' +
        (gv >= 1 ? gv.toFixed(0) : (gv * 100).toFixed(0) + "%") + "</text>";
    }
    var bars = "";
    for (var i = 0; i < n; i++) {
      var v = Number(values[i] || 0);
      var h = (v / maxV) * innerH;
      var x = padL + gap + i * (barW + gap);
      var y = padT + innerH - h;
      bars +=
        '<rect x="' + x.toFixed(1) + '" y="' + y.toFixed(1) + '" width="' + barW.toFixed(1) +
        '" height="' + Math.max(h, 1).toFixed(1) + '" rx="3" fill="' + COLORS[i % COLORS.length] + '">' +
        "<title>" + esc(cats[i]) + " · " + esc(v) + "</title></rect>";
      var label = String(cats[i] || "");
      if (label.length > 6) label = label.slice(0, 6) + "…";
      bars +=
        '<text x="' + (x + barW / 2).toFixed(1) + '" y="' + (height - 12) +
        '" class="baas-ops-axis" text-anchor="middle">' + esc(label) + "</text>";
    }
    return (
      '<div class="baas-ops-chart">' +
      (spec.label ? '<div class="baas-ops-chart-caption">' + esc(spec.label) + "</div>" : "") +
      '<svg viewBox="0 0 ' + width + " " + height + '" class="baas-ops-svg" preserveAspectRatio="xMidYMid meet">' +
      grid + bars +
      "</svg></div>"
    );
  }

  function sparkline(values, opts) {
    opts = opts || {};
    var width = opts.width || 120;
    var height = opts.height || 36;
    var vals = (values || []).map(function (v) { return Number(v || 0); });
    if (vals.length < 2) {
      return '<svg class="baas-ops-spark" viewBox="0 0 ' + width + " " + height +
        '"><text x="4" y="22" class="baas-ops-axis">—</text></svg>';
    }
    var min = Math.min.apply(null, vals);
    var max = Math.max.apply(null, vals);
    var range = max - min || 1;
    var pts = vals.map(function (v, i) {
      var x = (i / (vals.length - 1)) * width;
      var y = height - ((v - min) / range) * (height - 6) - 3;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    return (
      '<svg class="baas-ops-spark" viewBox="0 0 ' + width + " " + height +
      '" preserveAspectRatio="none"><polyline fill="none" stroke="#1677ff" stroke-width="2" points="' +
      pts + '"/></svg>'
    );
  }

  global.BaasGmOpsCharts = { lineChart: lineChart, barChart: barChart, sparkline: sparkline };
})(window);
