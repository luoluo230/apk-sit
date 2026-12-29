function bindDeploymentHistory() {
    const dialog = $("nodeDeploymentHistory");
    const list = $("deploymentHistoryList");
    const retry = $("retryDeploymentHistory");
    let generation = 0;
    async function loadHistory() {
      const node = selectedNodeId();
      if (!node) return;
      const request = ++generation;
      const scope = currentScope();
      $("deploymentHistoryScope").textContent = envLabel(scope.env_key) + " · " + node + " · 最近 20 条部署任务";
      retry.hidden = true;
      list.classList.remove("is-error");
      list.textContent = "正在加载部署历史…";
      if (!dialog.open) dialog.showModal();
      const result = await OpsApi.nodeDeployments(scope, node);
      if (request !== generation || !dialog.open) return;
      if (node !== selectedNodeId() || queryStringForScope(scope) !== queryStringForScope()) {
        dialog.close();
        return;
      }
      if (!result.ok || !Array.isArray(result.entries)) {
        list.classList.add("is-error");
        list.textContent = result.message || "部署历史加载失败";
        retry.hidden = ["topology_mismatch", "node_not_found", "forbidden"].includes(result.error);
        return;
      }
      if (!result.entries.length) {
        list.textContent = "该节点暂无部署记录";
        return;
      }
      list.innerHTML = '<div class="deploy-row deploy-labels"><span>提交时间</span><span>版本</span><span>发布单</span><span>状态</span></div>'
        + result.entries.map(deploymentRow).join("");
    }
    $("btnInsDeployHistory").onclick = loadHistory;
    $("closeDeploymentHistory").onclick = () => dialog.close();
    retry.onclick = loadHistory;
    dialog.addEventListener("keydown", event => event.stopPropagation());
    dialog.onclose = () => {
      if (dialog.open) return;
      generation++;
      list.replaceChildren();
    };
  }

  function deploymentRow(entry) {
    const statuses = new Map([
      ["LEASED", ["已领取", "active"]], ["PENDING", ["排队中", "waiting"]], ["RUNNING", ["部署中", "active"]],
      ["SUCCESS", ["成功", "ok"]], ["FAILED", ["失败", "error"]],
      ["TIMEOUT", ["超时", "error"]], ["CANCELED", ["已取消", "muted"]],
    ]);
    const [label, tone] = statuses.get(entry.status) || ["未知", "muted"];
    return '<div class="deploy-row"><span>' + esc(formatTime(entry.created_at, true))
      + '</span><span>' + esc(entry.version || "未标注") + '</span><span>'
      + esc(entry.release_id || "—") + '</span><span class="deploy-' + tone + '">'
      + label + '</span></div>';
  }
