/**
 * 版本工作台 — Scope / 表单上下文 / 页签。
 */
(function (global) {
  "use strict";

  function create(ctx) {
    var projectId = ctx.projectId;
    var canEdit = !!ctx.canEdit;
    var esc = ctx.esc;
    var envLabels = ctx.envLabels || {};
    var lockEnvKey = ctx.lockEnvKey || "";
    var lockChannelId = ctx.lockChannelId || "";
    var lockPlatform = ctx.lockPlatform || "";
    var lockDeliveryLine = !!ctx.lockDeliveryLine;
    var toast = ctx.toast || function () {};
    var syncScopeUrl = ctx.syncScopeUrl || function () {};
    var scopeSummaryText = ctx.scopeSummaryText || function () { return ""; };
    var activeEnvKey = ctx.activeEnvKey;
    var activePlatform = ctx.activePlatform;
    var activeChannelId = ctx.activeChannelId;
    var platformTabsVisible = ctx.platformTabsVisible || function () { return false; };
    var useAllEnvChannels = ctx.useAllEnvChannels || function () { return false; };
    var getChannels = ctx.getChannels || function () { return []; };
    var setChannels = ctx.setChannels || function () {};
    var getPlatforms = ctx.getPlatforms || function () { return []; };
    var setPlatforms = ctx.setPlatforms || function () {};
    var getVersionGroups = ctx.getVersionGroups || function () { return []; };
    var getSelectedChannelId = ctx.getSelectedChannelId || function () { return ""; };
    var setSelectedChannelId = ctx.setSelectedChannelId || function () {};
    var getActivePlatformKey = ctx.getActivePlatformKey || function () { return ""; };
    var setActivePlatformKey = ctx.setActivePlatformKey || function () {};
    var setSuppressChannelChange = ctx.setSuppressChannelChange || function () {};
    var getRoot = ctx.getRoot || function () { return document.querySelector(".version-workspace"); };
    var load = ctx.load || function () { return Promise.resolve(); };
    var getForm = ctx.getForm || function () { return document.getElementById("versionForm"); };

      const contextOptionsUrl = (env) => {
        const query = env ? `?env_key=${encodeURIComponent(env)}` : "";
        return `/api/projects/${projectId}/context-options${query}`;
      };

      const ensureEnvSelectOption = (select, envKey, label) => {
        if (!select || !envKey) return;
        if (![...select.options].some((option) => option.value === envKey)) {
          const option = document.createElement("option");
          option.value = envKey;
          option.textContent = label || envLabels[envKey] || envKey;
          select.appendChild(option);
        }
        select.value = envKey;
      };

      const applyEnvironmentOptions = (environments) => {
        const envs = environments || [];
        const formEnv = document.getElementById("versionFormEnv");
        if (!formEnv) return;
        const current = formEnv.value;
        formEnv.innerHTML = envs.map((item) => `<option value="${esc(item.env_key)}">${esc(item.label || envLabels[item.env_key] || item.env_key)}</option>`).join("");
        if (current && [...formEnv.options].some((option) => option.value === current)) formEnv.value = current;
        else if (lockEnvKey) formEnv.value = lockEnvKey;
      };

      const applyContextOptions = (contextPayload, { env, channelSelect, platformSelect, filterPlatformSelect } = {}) => {
        const payload = contextPayload && contextPayload.data ? contextPayload.data : contextPayload;
        setChannels(payload.channels || []);
        setPlatforms(payload.platforms || []);
        if (payload.environments?.length) applyEnvironmentOptions(payload.environments);
        if (channelSelect) {
          const current = channelSelect.value;
          channelSelect.innerHTML = getChannels().map((x) => `<option value="${esc(x.channel_id)}">${esc(x.channel_name)}</option>`).join("");
          if (getChannels().some((x) => x.channel_id === current)) channelSelect.value = current;
          else if (getChannels().length) channelSelect.value = getChannels()[0].channel_id;
        }
        if (platformSelect) {
          const current = platformSelect.value;
          platformSelect.innerHTML = getPlatforms().map((x) => `<option value="${esc(x.value)}">${esc(x.label)}</option>`).join("");
          if (getPlatforms().some((x) => x.value === current)) platformSelect.value = current;
          else if (getPlatforms().length) platformSelect.value = getPlatforms()[0].value;
        }
        if (filterPlatformSelect) {
          const current = filterPlatformSelect.value;
          filterPlatformSelect.innerHTML =
            '<option value="">全部平台</option>' + getPlatforms().map((x) => `<option value="${esc(x.value)}">${esc(x.label)}</option>`).join("");
          if (current && getPlatforms().some((x) => x.value === current)) filterPlatformSelect.value = current;
        }
        const filterChannel = document.getElementById("versionChannel");
        if (filterChannel && env) {
          const current = getSelectedChannelId() || filterChannel.value;
          setSuppressChannelChange(true);
          filterChannel.innerHTML = '<option value="">全部渠道</option>' + getChannels().map((x) => `<option value="${esc(x.channel_id)}">${esc(x.channel_name)}</option>`).join("");
          if (current && getChannels().some((x) => String(x.channel_id) === String(current))) filterChannel.value = current;
          else filterChannel.value = "";
          setSelectedChannelId(filterChannel.value || "");
          filterChannel.disabled = Boolean(lockDeliveryLine);
          setSuppressChannelChange(false);
        }
      };

      const refreshVersionNameSelect = (selected = "") => {
        const select = document.getElementById("versionNameSelect");
        if (!select) return;
        const names = getVersionGroups().map((group) => group.version_name).filter(Boolean);
        select.innerHTML =
          names.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`).join("") +
          (canEdit ? `<option value="__new__">+ 新建版本组…</option>` : "");
        if (selected && names.includes(selected)) select.value = selected;
        else if (names.length) select.value = names[0];
      };

      const renderPlatformTabs = () => {
        const host = document.getElementById("versionPlatformTabs");
        if (!host) return;
        if (!platformTabsVisible()) {
          host.classList.add("is-hidden");
          host.innerHTML = "";
          return;
        }
        if (!getActivePlatformKey() && getPlatforms().length) setActivePlatformKey(getPlatforms()[0].value);
        host.classList.remove("is-hidden");
        host.innerHTML = getPlatforms()
          .map((item) => {
            const active = getActivePlatformKey() === item.value;
            return `<button type="button" class="version-platform-tab${active ? " active" : ""}" data-platform="${esc(item.value)}" role="tab" aria-selected="${active ? "true" : "false"}">${esc(item.label)}</button>`;
          })
          .join("");
        host.querySelectorAll(".version-platform-tab").forEach((button) => {
          button.onclick = async () => {
            setActivePlatformKey(button.dataset.platform || "");
            renderPlatformTabs();
            syncScopeUrl();
            try {
              await load();
            } catch (error) {
              toast(error.message, "error");
            }
          };
        });
      };

      const applyLineSelection = ({ channel_id = "", platform = "" } = {}) => {
        setSelectedChannelId(channel_id || "");
        setActivePlatformKey(platform || "");
        const channelSelect = document.getElementById("versionChannel");
        if (channelSelect) channelSelect.value = getSelectedChannelId();
        getRoot().classList.toggle("is-channel-scoped", Boolean(getSelectedChannelId() && getActivePlatformKey()));
      };

      const applyEnvScopedUi = () => {
        if (lockEnvKey) getRoot().classList.add("is-env-scoped");
        const envSelect = document.getElementById("versionEnv");
        if (envSelect && lockEnvKey) envSelect.value = lockEnvKey;
        const channelSelect = document.getElementById("versionChannel");
        if (lockDeliveryLine) {
          getRoot().classList.add("is-channel-scoped");
          if (channelSelect) {
            channelSelect.value = lockChannelId;
            channelSelect.disabled = true;
            channelSelect.classList.add("is-locked");
          }
          setActivePlatformKey(lockPlatform || getActivePlatformKey());
          return;
        }
        applyLineSelection({ channel_id: lockChannelId, platform: lockPlatform });
      };

      const versionGroupsUrl = () => {
        const env = activeEnvKey();
        const platform = activePlatform();
        const params = new URLSearchParams();
        if (env) params.set("env_key", env);
        if (platform) params.set("platform", platform);
        const qs = params.toString();
        return `/admin/projects/${projectId}/version-groups${qs ? `?${qs}` : ""}`;
      };

      const scopedPayload = (payload = {}) => {
        const env = activeEnvKey();
        const platform = activePlatform();
        if (env) payload.env_key = env;
        if (platform) payload.platform = platform;
        return payload;
      };

      const buildVersionFormPayload = () => {
        const payload = Object.fromEntries(new FormData(getForm()).entries());
        const env = activeEnvKey();
        const platform = activePlatform();
        if (env) payload.env_key = env;
        if (platform) payload.platform = platform;
        if (useAllEnvChannels()) {
          payload.apply_all_channels = true;
          delete payload.channel_id;
        } else {
          const channel = activeChannelId();
          if (channel) payload.channel_id = getForm().channel_id?.value || channel;
        }
        return payload;
      };

      const updateScopeFormUi = () => {
        const scoped = Boolean(activeEnvKey());
        const allChannels = useAllEnvChannels();
        const scopeBox = document.getElementById("versionFormScope");
        const scopeText = document.getElementById("versionFormScopeText");
        const channelField = document.getElementById("versionFormChannelField");
        const submitBtn = document.getElementById("btnSubmitVersionCode");
        document.querySelectorAll("#versionForm .js-scope-field").forEach((node) => {
          node.classList.toggle("is-hidden", scoped);
        });
        if (channelField) channelField.classList.toggle("is-hidden", scoped || allChannels);
        if (scopeBox) scopeBox.classList.toggle("is-hidden", !scoped);
        if (scopeText) scopeText.textContent = scopeSummaryText();
        if (submitBtn) {
          submitBtn.textContent = allChannels && getChannels().length > 1
            ? `为 ${getChannels().length} 个渠道创建`
            : "创建 VersionCode";
        }
        const hint = document.getElementById("versionDialogHint");
        if (hint) {
          hint.textContent = allChannels
            ? "将为当前平台下全部可用渠道各创建一条 VersionCode（已存在的渠道将自动跳过）。"
            : scoped
              ? "平台由页签决定，本交付线渠道已锁定。"
              : "选择已有版本组后创建精确构建号。";
        }
        const groupHint = document.getElementById("versionGroupDialogHint");
        if (groupHint) {
          groupHint.textContent = scoped
            ? `将创建到：${scopeSummaryText()}。版本组归属当前环境与平台页签。`
            : "版本组可独立创建，用于组织多个 VersionCode。";
        }
      };


    return {
      contextOptionsUrl: contextOptionsUrl,
      ensureEnvSelectOption: ensureEnvSelectOption,
      applyEnvironmentOptions: applyEnvironmentOptions,
      applyContextOptions: applyContextOptions,
      refreshVersionNameSelect: refreshVersionNameSelect,
      renderPlatformTabs: renderPlatformTabs,
      applyLineSelection: applyLineSelection,
      applyEnvScopedUi: applyEnvScopedUi,
      versionGroupsUrl: versionGroupsUrl,
      scopedPayload: scopedPayload,
      buildVersionFormPayload: buildVersionFormPayload,
      updateScopeFormUi: updateScopeFormUi,
    };
  }

  global.ProjectVersionsWorkspaceScope = { create: create };
})(window);
