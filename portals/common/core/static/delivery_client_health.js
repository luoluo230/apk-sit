window.renderDeliveryClientHealth = (host, health, esc, detailRow) => {
  if (!host) return;
  const checks = health.verify_checks || [];
  const gates = health.gate_results || [];
  const checkRows = checks.length
    ? `<ul class="precheck-checklist">${checks.map((row) => `<li><span class="mark ${row.ok ? "ok" : "fail"}">${row.ok ? "✓" : "!"}</span><span><strong>${esc(row.key || "check")}</strong><small>${esc(row.value || row.probe?.error || "")}</small></span></li>`).join("")}</ul>`
    : `<div class="ui-empty">暂无验证探针结果（发布验证后将显示 catalog/config/code HEAD 检查）</div>`;
  const gateRows = gates.length
    ? gates.map((row) => `<div class="timeline-row"><strong>${esc(row.gate || "gate")} · ${row.passed ? "PASS" : "FAIL"}</strong><span>${esc(row.at || "")}</span></div>`).join("")
    : `<div class="ui-empty">暂无 bootstrap gate 记录</div>`;
  host.innerHTML = [
    detailRow("验证探针", checks.length ? `${checks.filter((x) => x.ok).length}/${checks.length} 通过` : "未执行", health.verify_ok ? "通过" : checks.length ? "失败" : "待验证", { tone: health.verify_ok ? "success" : checks.length ? "danger" : "muted" }),
    checkRows,
    `<div class="rod-tab-section-title" style="margin-top:12px">Bootstrap Gate</div>`,
    gateRows,
  ].join("");
};
