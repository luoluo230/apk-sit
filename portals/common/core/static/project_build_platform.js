"use strict";
window.createBuildPlatform = function ({
  projectId, groupVersionName, groupPlatform, groupEnvKey, getVersion, esc, toast,
  normalizePlatform, renderBuildIdentity, deriveVersionContext
}) {
  const iosSigningPanel = document.getElementById("iosSigningPanel");
  const iosSigningChecklist = document.getElementById("iosSigningChecklist");
  const iosSigningGuideSteps = document.getElementById("iosSigningGuideSteps");
  const iosSigningStatusBadge = document.getElementById("iosSigningStatusBadge");
  const btnValidateIosSigning = document.getElementById("btnValidateIosSigning");
  const iosSecretModeSelect = document.getElementById("iosSecretModeSelect");
  const iosJenkinsCredFields = document.getElementById("iosJenkinsCredFields");
  const iosPathCredFields = document.getElementById("iosPathCredFields");

  const iosSigningScope = (version) => ({
    version_name: String(groupVersionName || version?.version_name || "").trim(),
    env_key: String(groupEnvKey || version?.env_key || "").trim(),
    platform: normalizePlatform(groupPlatform || version?.platform || "android"),
    release_environment: deriveVersionContext(version || getVersion() || {}).releaseEnv || "",
  });

  const syncIosSecretModeFields = () => {
    const mode = iosSecretModeSelect?.value || "jenkins";
    if (iosJenkinsCredFields) iosJenkinsCredFields.hidden = mode !== "jenkins";
    if (iosPathCredFields) iosPathCredFields.hidden = mode !== "path";
  };

  const togglePlatformPanels = (version) => {
    const plat = normalizePlatform(version?.platform || groupPlatform);
    if (iosSigningPanel) iosSigningPanel.hidden = plat !== "ios";
    const wxPanel = document.getElementById("wxMinigamePanel");
    if (wxPanel) wxPanel.hidden = plat !== "wechat_minigame";
    const androidOnly = plat === "android";
    const formatWrap = document.getElementById("packageFormatWrap");
    const pathWrap = document.getElementById("apkPathWrap");
    const toggleWrap = document.getElementById("apkBuildToggleWrap");
    if (formatWrap) formatWrap.hidden = !androidOnly;
    if (pathWrap) pathWrap.hidden = !androidOnly;
    if (toggleWrap) toggleWrap.hidden = plat === "wechat_minigame";
    if (plat === "ios") syncIosSecretModeFields();
    renderBuildIdentity(version);
  };

  const renderIosSigningGuide = (steps) => {
    if (!iosSigningGuideSteps) return;
    iosSigningGuideSteps.innerHTML = (steps || [])
      .map(
        (row) =>
          `<li><strong>步骤 ${esc(row.step)} · ${esc(row.title)}</strong> — ${esc(row.body || "")}</li>`,
      )
      .join("");
  };

  const renderIosSigningChecklist = (assessment) => {
    if (!iosSigningChecklist) return;
    const checklist = assessment?.checklist || [];
    iosSigningChecklist.innerHTML = checklist
      .map((item) => {
        const icon = item.status === "pass" ? "✓" : item.status === "warn" ? "!" : "✕";
        const action = item.action_url
          ? `<a class="check-action" href="${esc(item.action_url)}" target="_blank" rel="noopener noreferrer">${esc(item.action_label || "去处理")}</a>`
          : "";
        return `<li data-status="${esc(item.status || "fail")}"><span class="check-icon">${icon}</span><div class="check-body"><div class="check-title">${esc(item.title || "")}</div><div class="check-detail">${esc(item.detail || "")}</div></div>${action}</li>`;
      })
      .join("");
    if (iosSigningStatusBadge) {
      const ready = Boolean(assessment?.ready);
      const hasFail = checklist.some((item) => item.status === "fail");
      iosSigningStatusBadge.dataset.state = ready ? "pass" : hasFail ? "fail" : "warn";
      iosSigningStatusBadge.textContent = ready ? "校验通过" : hasFail ? "存在阻断项" : "部分就绪";
    }
    renderIosSigningGuide(assessment?.guide_steps);
  };

  const fillIosSigningForm = (signing) => {
    const cfg = signing && typeof signing === "object" ? signing : {};
    const setVal = (id, value) => {
      const el = document.getElementById(id);
      if (el) el.value = value ?? "";
    };
    const setCheck = (id, value) => {
      const el = document.getElementById(id);
      if (el) el.checked = Boolean(value);
    };
    if (iosSecretModeSelect) iosSecretModeSelect.value = cfg.secret_mode === "path" ? "path" : "jenkins";
    setVal("iosTeamIdInput", cfg.team_id || "");
    setVal("iosBundleIdInput", cfg.bundle_id || "");
    setVal("iosExportMethodSelect", cfg.export_method || "app-store");
    setVal("iosProfileNameInput", cfg.provisioning_profile_name || "");
    setCheck("iosAutoUploadTestflight", cfg.auto_upload_testflight !== false);
    setVal("iosAscCredInput", cfg.jenkins_asc_credential_id || "");
    setVal("iosCertCredInput", cfg.jenkins_cert_credential_id || "");
    setVal("iosProfileCredInput", cfg.jenkins_profile_credential_id || "");
    setVal("iosCertPathInput", cfg.cert_p12_path || "");
    setVal("iosProfilePathInput", cfg.provisioning_profile_path || "");
    setVal("iosAscKeyIdInput", cfg.asc_api_key_id || "");
    setVal("iosAscIssuerInput", cfg.asc_api_issuer || "");
    setVal("iosAscKeyPathInput", cfg.asc_api_key_path || "");
    syncIosSecretModeFields();
  };

  const collectIosSigningFromForm = () => {
    const secretMode = iosSecretModeSelect?.value || "jenkins";
    return {
      secret_mode: secretMode,
      team_id: document.getElementById("iosTeamIdInput")?.value.trim() || "",
      bundle_id: document.getElementById("iosBundleIdInput")?.value.trim() || "",
      export_method: document.getElementById("iosExportMethodSelect")?.value.trim() || "app-store",
      provisioning_profile_name: document.getElementById("iosProfileNameInput")?.value.trim() || "",
      auto_upload_testflight: Boolean(document.getElementById("iosAutoUploadTestflight")?.checked),
      jenkins_asc_credential_id: document.getElementById("iosAscCredInput")?.value.trim() || "",
      jenkins_cert_credential_id: document.getElementById("iosCertCredInput")?.value.trim() || "",
      jenkins_profile_credential_id: document.getElementById("iosProfileCredInput")?.value.trim() || "",
      cert_p12_path: document.getElementById("iosCertPathInput")?.value.trim() || "",
      provisioning_profile_path: document.getElementById("iosProfilePathInput")?.value.trim() || "",
      asc_api_key_id: document.getElementById("iosAscKeyIdInput")?.value.trim() || "",
      asc_api_issuer: document.getElementById("iosAscIssuerInput")?.value.trim() || "",
      asc_api_key_path: document.getElementById("iosAscKeyPathInput")?.value.trim() || "",
    };
  };

  const loadIosSigningConfig = async (version) => {
    if (normalizePlatform(version?.platform || groupPlatform) !== "ios") return;
    const scope = iosSigningScope(version);
    if (!scope.version_name) return;
    const params = new URLSearchParams({
      version_name: scope.version_name,
      env_key: scope.env_key,
      platform: scope.platform,
      release_environment: scope.release_environment,
    });
    try {
      const response = await fetch(
        `/api/admin/projects/${projectId}/version-groups/platform-config?${params.toString()}`,
        { credentials: "same-origin" },
      );
      const data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || "加载 iOS 签名配置失败");
      fillIosSigningForm(data.ios_signing || {});
      if (data.ios_signing_assessment) renderIosSigningChecklist(data.ios_signing_assessment);
    } catch (error) {
      toast(error.message || "加载 iOS 签名配置失败", "error");
    }
  };

  const saveIosSigningConfig = async (version) => {
    if (normalizePlatform(version?.platform || groupPlatform) !== "ios") return;
    const scope = iosSigningScope(version);
    if (!scope.version_name) return;
    const response = await fetch(`/api/admin/projects/${projectId}/version-groups/platform-config`, {
      method: "PUT",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        version_name: scope.version_name,
        env_key: scope.env_key,
        platform: scope.platform,
        ios_signing: collectIosSigningFromForm(),
      }),
    });
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "保存 iOS 签名配置失败");
    fillIosSigningForm(data.ios_signing || collectIosSigningFromForm());
  };

  const fillWxForm = (cfg) => {
    const wx = cfg && typeof cfg === "object" ? cfg : {};
    const appId = document.getElementById("wxAppIdInput");
    const name = document.getElementById("wxProjectNameInput");
    if (appId) appId.value = wx.wx_app_id || "";
    if (name) name.value = wx.wx_project_name || "";
  };

  const loadWxConfig = async (version) => {
    if (normalizePlatform(version?.platform || groupPlatform) !== "wechat_minigame") return;
    const scope = iosSigningScope(version);
    if (!scope.version_name) return;
    const params = new URLSearchParams({
      version_name: scope.version_name,
      env_key: scope.env_key,
      platform: scope.platform,
    });
    try {
      const response = await fetch(
        `/api/admin/projects/${projectId}/version-groups/platform-config?${params.toString()}`,
        { credentials: "same-origin" },
      );
      const data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || "加载微信配置失败");
      fillWxForm(data.wx_minigame || {});
    } catch (error) {
      toast(error.message || "加载微信配置失败", "error");
    }
  };

  const saveWxConfig = async (version) => {
    if (normalizePlatform(version?.platform || groupPlatform) !== "wechat_minigame") return;
    const scope = iosSigningScope(version);
    if (!scope.version_name) return;
    const response = await fetch(`/api/admin/projects/${projectId}/version-groups/platform-config`, {
      method: "PUT",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        version_name: scope.version_name,
        env_key: scope.env_key,
        platform: scope.platform,
        wx_minigame: {
          wx_app_id: document.getElementById("wxAppIdInput")?.value.trim() || "",
          wx_project_name: document.getElementById("wxProjectNameInput")?.value.trim() || "",
        },
      }),
    });
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "保存微信配置失败");
    fillWxForm((data.meta && data.meta.wx_minigame) || {});
  };

  const validateIosSigning = async (version) => {
    if (normalizePlatform(version?.platform || groupPlatform) !== "ios") return null;
    const scope = iosSigningScope(version);
    const response = await fetch(`/api/admin/projects/${projectId}/version-groups/ios-signing/validate`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        version_name: scope.version_name,
        env_key: scope.env_key,
        platform: scope.platform,
        release_environment: scope.release_environment,
        ios_signing: collectIosSigningFromForm(),
      }),
    });
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "校验失败");
    renderIosSigningChecklist(data);
    return data;
  };

  return {
    btnValidateIosSigning, iosSecretModeSelect, syncIosSecretModeFields, togglePlatformPanels,
    fillIosSigningForm, collectIosSigningFromForm, loadIosSigningConfig, saveIosSigningConfig,
    loadWxConfig, saveWxConfig, validateIosSigning
  };
};
