(() => {
  "use strict";
  const byId = id => document.getElementById(id);
  const {projectId, envKey, modify} = byId("deviceIdInput").closest(".ops-page").dataset;
  const target = byId("deviceIdInput");
  const list = byId("deviceAgentList");
  const summary = byId("deviceMeta");
  let revision = 0;

  function clear(message) {
    revision++;
    summary.textContent = "";
    list.textContent = message;
    const url = new URL(location.href);
    url.searchParams.delete("device_id");
    history.replaceState(history.state, "", url);
  }

  function node(tag, cls, text) {
    const el = document.createElement(tag);
    el.className = cls;
    el.textContent = text;
    return el;
  }

  function original(agent) {
    const {device_id, display_name, port, desc} = agent;
    return {device_id, display_name, port, desc};
  }

  function card(agent, version) {
    const aid = agent.agent_id;
    const form = node("form", "card", "");
    const title = node("div", "h h-row", agent.display_name || aid);
    const state = agent.effective_status || "UNKNOWN";
    const status = ({ONLINE:"在线", READY:"就绪", RUNNING:"运行中", OFFLINE:"离线", UNKNOWN:"未知"})[state] || state;
    form.append(title, node("div", "d", "Agent 编号 " + aid + " · 状态 " + status));
    const inputs = {};
    for (const [key, name] of [["display_name", "名称"], ["port", "端口"], ["desc", "描述"]]) {
      const label = node("label", "row", name);
      const input = document.createElement("input");
      input.className = "inp";
      input.dataset.aid = aid;
      input.dataset.k = key;
      input.value = agent[key] ?? "";
      input.readOnly = modify !== "1";
      if (key === "port") input.inputMode = "numeric";
      inputs[key] = input;
      label.append(input);
      form.append(label);
    }
    if (modify !== "1") return form;
    const save = node("button", "btn primary", "保存");
    save.dataset.save = aid;
    const hint = node("span", "ops-note", "");
    hint.setAttribute("role", "status");
    form.append(save, hint);
    let expected = original(agent);

    function feedback(message, failed) {
      hint.style.color = failed ? "#b72837" : "#087157";
      hint.textContent = message;
    }

    form.oninput = () => { hint.textContent = ""; };
    form.onsubmit = async event => {
      event.preventDefault();
      if (save.disabled || version !== revision || target.value.trim() !== expected.device_id) return;
      const port = inputs.port.value.trim();
      if (!/^\d{1,5}$/.test(port) || Number(port) > 65535) {
        feedback("请输入 0 到 65535 之间的整数端口", true);
        inputs.port.focus();
        return;
      }
      save.disabled = true;
      for (const input of Object.values(inputs)) input.readOnly = true;
      hint.textContent = "";
      const result = await OpsApi.upsertAgent({
        project_id: projectId, env_key: envKey, agent_id: aid, expected_device_fields: expected,
        port: Number(port), display_name: inputs.display_name.value.trim(), desc: inputs.desc.value.trim()
      });
      if (version !== revision) return;
      const saved = result.agent;
      const stale = [403, 404, 409].includes(result._http_status);
      if (!stale) {
        save.disabled = false;
        for (const input of Object.values(inputs)) input.readOnly = false;
      }
      if (!result.ok || !saved || saved.agent_id !== aid || saved.device_id !== expected.device_id) {
        feedback(stale ? "归属、信息或权限已变更，请刷新并重新选择" : "保存未确认，请检查后重试", true);
        return;
      }
      expected = original(saved);
      title.textContent = saved.display_name;
      for (const [key, input] of Object.entries(inputs)) input.value = saved[key];
      feedback("保存成功", false);
    };
    return form;
  }

  async function load() {
    const id = target.value.trim();
    clear(id ? "正在加载设备组…" : "请输入设备编号后刷新设备组。");
    if (!id) return;
    const version = revision;
    const result = await OpsApi.agentDevices(projectId, envKey);
    if (version !== revision) return;
    if (!result.ok || !Array.isArray(result.devices)) {
      list.textContent = "设备组加载失败，请重新刷新。";
      return;
    }
    const group = result.devices.find(item => item.device_id === id);
    if (!group?.agents?.length) {
      list.textContent = "当前设备暂无 Agent，请重新选择。";
      return;
    }
    const url = new URL(location.href);
    url.searchParams.set("device_id", id);
    history.replaceState(history.state, "", url);
    summary.textContent = id + " · " + group.agents.length + " 个 Agent";
    list.replaceChildren(...group.agents.map(agent => card(agent, version)));
  }

  target.oninput = () => clear("请刷新设备组以核对设备编号。");
  target.onkeydown = event => {
    if (event.key === "Enter" && !event.isComposing) load();
  };
  byId("btnRefreshDevice").onclick = load;
  load();
})();
