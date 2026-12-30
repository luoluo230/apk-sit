(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const form = byId("approvalCreate");
  const modal = byId("approveModal");
  const cancel = byId("decisionCancel");
  const send = byId("decisionSubmit");
  const comment = byId("approveComment");
  let trigger;
  let committed = false;
  // Retain the same key when the server accepted a POST but its reply was lost.
  const submissions = new Map();

  function submissionId(payload) {
    const key = JSON.stringify(payload);
    if (!submissions.has(key)) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      submissions.set(key, Array.from(bytes, value => value.toString(16).padStart(2, "0")).join(""));
    }
    return submissions.get(key);
  }

  function feedback(message, ok = false) {
    const box = byId("approvalFeedback");
    box.classList.remove("is-hidden");
    box.classList.toggle("is-success", ok);
    box.classList.toggle("is-error", !ok);
    byId("approvalFeedbackText").textContent = message;
    box.scrollIntoView({block: "nearest"});
  }

  async function post(url, body) {
    const result = await PortalUI.request(url, {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)
    });
    if (result.ok !== true) throw new Error("提交结果未知，请刷新核对。");
    return result;
  }

  byId("newApproval").addEventListener("click", event => {
    const hidden = byId("createApprovalForm").classList.toggle("is-hidden");
    event.currentTarget.setAttribute("aria-expanded", String(!hidden));
    if (!hidden) byId("approvalType").focus();
  });

  const projectField = byId("approvalProjectId");
  function updateType() {
    const rollback = byId("approvalType").value === "version_rollback";
    byId("rollbackNotice").hidden = !rollback;
    projectField.setAttribute("aria-required", String(rollback));
  }
  byId("approvalType").addEventListener("change", updateType);
  updateType();

  function lockApplication(locked) {
    for (const control of form.elements) control.disabled = locked;
    byId("newApproval").disabled = locked;
    form.setAttribute("aria-busy", String(locked));
    document.querySelectorAll(".ap-decision button").forEach(button => { button.disabled = locked; });
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const submit = form.querySelector("[type=submit]");
    if (submit.disabled || committed) return;
    const type = byId("approvalType").value;
    const project = projectField.value;
    const target = byId("approvalTargetId").value.trim();
    if (type === "version_rollback" && !project) {
      feedback("版本回退申请需要选择所属项目");
      projectField.focus();
      return;
    }
    if (!target) {
      feedback("请填写关联对象 ID");
      byId("approvalTargetId").focus();
      return;
    }
    const reason = byId("approvalReason").value.trim();
    const payload = { type, target_type: type, target_id: target, reason, project_id: project };
    lockApplication(true);
    try {
      const result = await post("/admin/approval/create", {
        ...payload, submission_id: submissionId(payload)
      });
      committed = true;
      const url = new URL(location.href);
      url.searchParams.set("approval_id", result.id);
      if (project) url.searchParams.set("project_id", project);
      else url.searchParams.delete("project_id");
      feedback("申请已提交，正在打开详情。", true);
      location.assign(url.href);
    } catch (err) {
      feedback(err.message);
      lockApplication(false);
    }
  });

  function dismiss() {
    if (send.disabled) return;
    modal.classList.add("is-hidden");
    trigger?.focus();
  }

  cancel.addEventListener("click", dismiss);
  modal.querySelector(".pm-modal-mask").addEventListener("click", dismiss);
  modal.addEventListener("keydown", event => {
    if (event.key === "Escape") dismiss();
    if (event.key !== "Tab") return;
    if (event.shiftKey && event.target === comment) {
      event.preventDefault();
      send.focus();
    } else if (!event.shiftKey && event.target === send) {
      event.preventDefault();
      comment.focus();
    }
  });

  for (const button of document.querySelectorAll(".ap-decision button")) {
    button.addEventListener("click", () => {
      if (committed || send.disabled) return;
      trigger = button;
      const approve = button.dataset.decision === "approve";
      byId("approveId").value = button.parentElement.dataset.id;
      byId("approveAction").value = button.dataset.decision;
      comment.value = "";
      byId("decisionError").textContent = "";
      send.textContent = approve ? "确认通过" : "确认驳回";
      send.className = "pm-btn " + (approve ? "pm-btn--primary" : "pm-btn--danger");
      modal.classList.remove("is-hidden");
      comment.focus();
    });
  }

  byId("newApproval").disabled = false;
  document.querySelectorAll(".ap-decision button").forEach(button => { button.disabled = false; });

  send.addEventListener("click", async () => {
    if (send.disabled || committed) return;
    const id = encodeURIComponent(byId("approveId").value);
    const action = byId("approveAction").value;
    send.disabled = cancel.disabled = comment.readOnly = true;
    byId("decisionError").textContent = "";
    try {
      await post("/admin/approval/" + id + "/" + action, {comment: comment.value});
      committed = true;
      modal.classList.add("is-hidden");
      feedback(action === "approve" ? "审批已通过。" : "审批已驳回。", true);
      location.reload();
    } catch (err) {
      byId("decisionError").textContent = err.status ? err.message : "已保留意见，请刷新核实结果后再决定是否重试。";
      send.disabled = cancel.disabled = comment.readOnly = false;
      comment.focus();
    }
  });
})();
