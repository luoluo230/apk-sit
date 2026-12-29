/**
 * 项目列表 — 渠道 CRUD 面板。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var el = ctx.el;
    var cache = [];

    function resetForm() {
      el("channelFormEditingId").value = "";
      el("channelFormId").disabled = false;
      el("channelFormId").value = "";
      el("channelFormName").value = "";
      el("channelFormOrder").value = "0";
      el("channelFormDesc").value = "";
      if (el("channelFormApkSubdir")) el("channelFormApkSubdir").value = "";
      if (el("channelFormBuildParam")) el("channelFormBuildParam").value = "";
    }

    function renderTable() {
      var tbody = el("channelTableBody");
      var empty = el("channelEmptyTip");
      if (!tbody) return;
      if (!cache.length) {
        tbody.innerHTML = "";
        if (empty) empty.classList.remove("is-hidden");
        return;
      }
      if (empty) empty.classList.add("is-hidden");
      const columns = el("channelManageModal").querySelectorAll("thead th");
      tbody.replaceChildren(...cache.map(ch => {
        const row = document.createElement("tr");
        for (const value of [ch.id, ch.name, ch.apk_subdir, ch.build_param]) {
          const cell = row.insertCell();
          cell.dataset.label = columns[cell.cellIndex].textContent;
          cell.textContent = value || "—";
        }
        const actions = row.insertCell();
        for (const [key, label] of [["edit", "编辑"], ["delete", "删除"]]) {
          const button = document.createElement("button");
          button.type = "button";
          button.className = "channel-" + key + "-btn";
          button.dataset.channelId = ch.id;
          button.textContent = label;
          actions.append(button);
        }
        return row;
      }));
    }

    const feedback = el("channelFeedback");
    const reload = el("channelReload");
    let busy = false;

    function show(text, error = false, retry = false) {
      feedback.hidden = !text;
      feedback.dataset.tone = error ? "error" : "status";
      feedback.querySelector("span").textContent = text;
      reload.hidden = !retry;
      if (text) feedback.scrollIntoView({block: "nearest"});
    }

    function lock(value) {
      busy = value;
      el("channelManageModal").querySelectorAll("input,textarea,button:not([data-close-modal])")
        .forEach(node => { node.disabled = value; });
      el("channelFormId").disabled = value || Boolean(el("channelFormEditingId").value);
    }

    async function read(success = "") {
      try {
        const result = await PortalUI.request("/admin/channels", {cache: "no-store"});
        if (!Array.isArray(result.channels)) throw new Error("渠道列表响应无效");
        cache = result.channels;
        ctx.ALL_CHANNELS.splice(0, ctx.ALL_CHANNELS.length, ...cache);
        renderTable();
        show(success);
      } catch (error) {
        el("channelTableBody").replaceChildren();
        el("channelEmptyTip").classList.add("is-hidden");
        show([success, error.message].filter(Boolean).join("。"), true, true);
      }
    }

    async function load() {
      if (busy) return;
      lock(true);
      show("正在读取渠道…");
      try { await read(); } finally { lock(false); }
    }

    async function write(url, options, success, clear) {
      if (busy) return;
      lock(true);
      show("正在提交…");
      try {
        await PortalUI.request(url, options);
        if (clear) resetForm();
        await read(success);
      } catch (error) {
        show(error.message, true, true);
        if (error.status === 409 && options.method === "POST" && !el("channelFormEditingId").value) {
          lock(false);
          el("channelFormId").focus();
        }
      } finally {
        lock(false);
      }
    }

    function submit() {
      const value = key => el("channelForm" + key).value.trim();
      const data = {id: value("Id"), name: value("Name"), order: value("Order") || "0",
        description: value("Desc"), apk_subdir: value("ApkSubdir"), build_param: value("BuildParam")};
      const invalid = !/^[A-Za-z0-9_-]+$/.test(data.id) ? ["Id", "渠道 ID 只能包含字母、数字、下划线和中划线"]
        : !data.name ? ["Name", "请填写渠道名称"]
        : el("channelFormOrder").validity.badInput || !/^-?[0-9]{1,9}$/.test(data.order) ? ["Order", "排序需为九位以内整数"] : null;
      if (invalid) {
        show(invalid[1], true);
        el("channelForm" + invalid[0]).focus();
        return;
      }
      const action = value("EditingId") ? "update" : "create";
      return write("/admin/channels/" + action, {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify(data)}, "已保存渠道 " + data.name, true);
    }

    async function remove(id) {
      const channel = cache.find(item => item.id === id);
      if (busy || !channel) return;
      const confirmed = await PortalUI.confirmAction({title: "删除渠道", action: "删除",
        message: "删除后所有项目将无法选择此渠道。需要恢复时，请按原 ID 和配置重新创建。",
        details: {"渠道 ID": id, "渠道名称": channel.name, "范围": "全部项目"}});
      if (confirmed) await write("/admin/channels/delete/" + encodeURIComponent(id), {method: "DELETE"},
        "已删除渠道 " + channel.name, el("channelFormEditingId").value === id);
    }

    function handleClick(e) {
      if (busy) return false;
      var channelEdit = e.target.closest(".channel-edit-btn");
      if (channelEdit) {
        var cid = channelEdit.getAttribute("data-channel-id");
        var ch = cache.find(function (c) { return c.id === cid; });
        if (!ch) return true;
        show("");
        el("channelFormEditingId").value = ch.id || "";
        el("channelFormId").value = ch.id || "";
        el("channelFormId").disabled = true;
        el("channelFormName").value = ch.name || "";
        el("channelFormOrder").value = String(ch.order != null ? ch.order : 0);
        el("channelFormDesc").value = ch.description || "";
        if (el("channelFormApkSubdir")) el("channelFormApkSubdir").value = ch.apk_subdir || "";
        if (el("channelFormBuildParam")) el("channelFormBuildParam").value = ch.build_param || "";
        return true;
      }
      var channelDel = e.target.closest(".channel-delete-btn");
      if (channelDel) {
        remove(channelDel.getAttribute("data-channel-id"));
        return true;
      }
      return false;
    }

    function bind() {
      reload.onclick = load;
      el("btnResetChannelForm").onclick = () => { resetForm(); show(""); };
      if (el("btnSubmitChannelForm")) el("btnSubmitChannelForm").onclick = submit;
    }

    return {
      resetForm: resetForm,
      load: load,
      submit: submit,
      remove: remove,
      bind: bind,
      handleClick: handleClick,
      getCache: function () { return cache; }
    };
  }

  global.ProjectListChannels = { create: create };
})(window);
