(() => {
  "use strict";
  const pending = new Map();
  const element = (tag, text = "", className = "") => {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = className;
    return node;
  };

  function notify(message, tone = "success", options = {}) {
    const error = ["error", "danger", "failed"].includes(tone);
    let host = document.querySelector(".p7-notices");
    if (!host) {
      host = element("div", "", "p7-notices");
      document.body.append(host);
    }
    const item = element("div", "", "p7-notice");
    item.dataset.tone = error ? "error" : tone;
    item.setAttribute("role", error ? "alert" : "status");
    item.append(element("span", String(message)));
    if (options.retry) {
      const retry = element("button", "重试");
      retry.onclick = () => { item.remove(); options.retry(); };
      item.append(retry);
    }
    const dismiss = element("button", "关闭");
    dismiss.onclick = () => item.remove();
    item.append(dismiss);
    host.append(item);
    if (!error && !options.retry && !options.persistent) setTimeout(() => item.remove(), 4500);
    return item;
  }

  function confirmAction({title, message, details = {}, action = "确认", acknowledgement, reason = false, danger = true}) {
    const trigger = document.activeElement;
    const dialog = element("dialog", "", "p7-confirm");
    dialog.setAttribute("aria-labelledby", "p7-confirm-title");
    const form = element("form");
    const heading = element("h2", title);
    heading.id = "p7-confirm-title";
    const close = element("button", "×", "p7-close");
    close.type = "button";
    close.setAttribute("aria-label", "关闭");
    close.onclick = () => dialog.close();
    form.append(heading, close, element("p", message));
    if (Object.keys(details).length) {
      const list = element("dl");
      for (const [label, value] of Object.entries(details)) {
        list.append(element("dt", label), element("dd", String(value ?? "未指定")));
      }
      form.append(list);
    }
    const field = element("input");
    if (reason) {
      const label = element("label", "操作原因（必填，将写入审计日志）");
      field.required = true;
      field.maxLength = 240;
      field.pattern = ".*\\S.*";
      field.placeholder = "请输入操作原因";
      label.append(field);
      form.append(label);
    }
    const check = element("input");
    if (acknowledgement) {
      const label = element("label", acknowledgement, "p7-ack");
      check.type = "checkbox";
      check.required = true;
      label.prepend(check);
      form.append(label);
    }
    const footer = element("footer");
    const cancel = element("button", "取消", "p7-button");
    cancel.type = "button";
    cancel.onclick = () => dialog.close();
    const submit = element("button", action, "p7-button");
    submit.dataset.tone = danger ? "danger" : "primary";
    const validate = () => {
      submit.disabled = Boolean((reason && !field.value.trim()) || (acknowledgement && !check.checked));
    };
    form.addEventListener("input", validate);
    validate();
    footer.append(cancel, submit);
    form.append(footer);
    dialog.append(form);
    document.body.append(dialog);
    return new Promise(resolve => {
      form.onsubmit = event => {
        event.preventDefault();
        if (!submit.disabled) dialog.close("confirmed");
      };
      dialog.onclose = () => {
        dialog.remove();
        if (trigger?.isConnected) trigger.focus();
        resolve(dialog.returnValue === "confirmed" ? {reason: field.value.trim()} : null);
      };
      dialog.showModal();
      (reason ? field : cancel).focus();
    });
  }

  async function request(url, options = {}) {
    const {timeout = 30000, ...init} = options;
    const controller = new AbortController();
    const abort = () => controller.abort();
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      abort();
    }, timeout);
    if (init.signal?.aborted) abort();
    init.signal?.addEventListener("abort", abort, {once: true});
    const write = !/^(GET|HEAD)$/i.test(init.method || "GET");
    const headers = new Headers(init.headers);
    const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
    if (write && csrf && new URL(url, location.href).origin === location.origin) headers.set("X-CSRFToken", csrf);
    let response;
    try {
      response = await fetch(url, {...init, headers, credentials: "same-origin", signal: controller.signal});
      const result = await response.json();
      if (!response.ok || result?.ok === false || result?.success === false) {
        const msg = result?.error_message || result?.error?.message || result?.message ||
          (typeof result?.error === "string" && result.error) || `请求失败 (${response.status})`;
        const id = response.headers.get("X-Request-ID");
        throw Object.assign(new Error(id ? `${msg} · 请求编号 ${id}` : msg), {status: response.status, result});
      }
      return result;
    } catch (err) {
      if (init.signal?.aborted || err.status) throw err;
      const requestId = response?.headers.get("X-Request-ID");
      const reason = response?.redirected || response?.status === 401 ? "登录已过期，请重新登录"
        : response?.status === 403 ? "无操作权限，请联系项目负责人"
        : timedOut ? (write ? "请求超时，操作结果未知，请先刷新核实，避免重复提交" : "请求超时，请重试")
        : "";
      if (reason) throw Object.assign(new Error(requestId ? `${reason} · 请求编号 ${requestId}` : reason),
        {status: response?.status, timedOut});
      throw new Error(write ? "操作结果未知，请先刷新核实，避免重复提交" : "连接失败，请检查网络后重试");
    } finally {
      clearTimeout(timer);
      init.signal?.removeEventListener("abort", abort);
    }
  }

  function run(key, button, task, label = "提交中…") {
    if (pending.has(key)) return pending.get(key);
    const previous = button && {nodes: [...button.childNodes], disabled: button.disabled};
    if (button) {
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.textContent = label;
    }
    const job = Promise.resolve().then(task).finally(() => {
      pending.delete(key);
      if (button) {
        button.removeAttribute("aria-busy");
        button.disabled = previous.disabled;
        button.replaceChildren(...previous.nodes);
      }
    });
    pending.set(key, job);
    return job;
  }

  window.PortalUI = Object.freeze({notify, confirmAction, request, run});
})();
