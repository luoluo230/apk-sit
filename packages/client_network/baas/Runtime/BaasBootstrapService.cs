using System;
using System.Collections;
using UnityEngine;

namespace MAClient.Network.Baas
{
    /// <summary>
    /// BaaS 一键 Bootstrap：拉取服务配置、端点表，可选自动游客登录。
    /// 新项目接入标准流程：创建 <see cref="BaasNetworkSettings"/> → 本类 → <see cref="BaasFeatureHub"/>。
    /// </summary>
    public sealed class BaasBootstrapService : INetworkModule
    {
        public const string FrameworkIdValue = "casual_baas";

        readonly BaasNetworkSettings _settings;
        readonly BaasNetworkModule _module = new BaasNetworkModule();
        BaasClientContext _context;

        public string FrameworkId => FrameworkIdValue;
        public bool IsReady => _context != null && !string.IsNullOrEmpty(_context.ServiceId);
        public BaasClientContext Context => _context;
        /// <summary>即使维护或选服失败，仍可读取区服列表和维护提示。重新启动时清空。</summary>
        public BaasBootstrapResponse Discovery { get; private set; }
        public BaasNetworkModule Module => _module;

        public BaasBootstrapService(BaasNetworkSettings settings)
        {
            _settings = settings != null ? settings : BaasNetworkSettings.LoadOrDefault();
        }

        public IEnumerator BootstrapCoroutine(Action<bool, string> onComplete)
        {
            _context = null;
            Discovery = null;
            BaasBootstrapResponse bootstrap = null;
            string bootstrapJson = null;
            string err = null;

            yield return _module.BootstrapCoroutine(
                _settings.PortalBaseUrl,
                _settings.GameId,
                _settings.GameKey,
                _settings.EnvKey,
                _settings.ApiKey,
                _settings.ServiceIdOverride,
                (resp, error) =>
                {
                    bootstrap = resp;
                    err = error;
                },
                raw => bootstrapJson = raw);

            if (!string.IsNullOrEmpty(err) || bootstrap == null || !bootstrap.ok)
            {
                onComplete?.Invoke(false, err ?? bootstrap?.error ?? "baas bootstrap failed");
                yield break;
            }

            Discovery = bootstrap;
            if (bootstrap.maintenance?.enabled == true)
            {
                string message = bootstrap.maintenance.message;
                onComplete?.Invoke(false, string.IsNullOrWhiteSpace(message) ? "服务器维护中" : message);
                yield break;
            }

            string realmId = (_settings.RealmId ?? string.Empty).Trim();
            if (realmId.Length > 0 && (bootstrap.realms == null ||
                !Array.Exists(bootstrap.realms, r => r != null && r.realm_id == realmId && r.CanSelect)))
            {
                onComplete?.Invoke(false, "区服不可进入，请重新选择");
                yield break;
            }

            _context = new BaasClientContext
            {
                DataScope = bootstrap.data_scope,
                PortalBaseUrl = _module.PortalBaseUrl,
                ServiceId = _module.ServiceId,
                RealmId = realmId,
                ApiKey = _module.ApiKey,
                PublicApiBase = _module.PublicApiBase,
            };
            if (!string.IsNullOrEmpty(bootstrapJson))
            {
                _context.Endpoints.LoadFromBootstrapJson(bootstrapJson, _context.ServiceId);
                _context.FeatureFlags.LoadFromBootstrapJson(bootstrapJson);
            }

            if (!_settings.AutoGuestLoginAfterBootstrap || !_context.FeatureFlags.IsEnabled("guest_login_enabled"))
            {
                onComplete?.Invoke(true, null);
                yield break;
            }

            var auth = new BaasAuthClient(_context);
            BaasApiResponse<string> loginResp = null;
            var guestId = string.IsNullOrWhiteSpace(_settings.GuestInstallationId)
                ? BaasGuestIdentity.GetOrCreate(_context.ServiceId)
                : _settings.GuestInstallationId;
            yield return auth.GuestLoginAsync(_settings.GuestDisplayName, guestId, r => loginResp = r);
            if (loginResp == null || !loginResp.ok)
            {
                _context = null;
                onComplete?.Invoke(false, loginResp?.UserMessage ?? "guest login failed");
                yield break;
            }
            var token = BaasApiResponse<string>.ExtractString(loginResp.data ?? string.Empty, "token");
            var pid = BaasApiResponse<string>.ExtractString(loginResp.data ?? string.Empty, "player_id");
            if (string.IsNullOrEmpty(token) || string.IsNullOrEmpty(pid))
            {
                _context = null;
                onComplete?.Invoke(false, "Missing guest identity");
                yield break;
            }
            _context.SetSession(token, pid);
            onComplete?.Invoke(true, null);
        }

        [UnityEngine.Scripting.Preserve]
        public static IEnumerator RunFromHotUpdateConfig(
            string portalBaseUrl,
            string gameId,
            string gameKey,
            string envKey,
            string apiKey,
            Action<bool, string> onComplete,
            Action<MAClient.Network.Abstractions.IGameServices> ready,
            Action<IEnumerator> startTask)
        {
            // Use the project's optional service, realm and guest policy without editing its asset.
            var asset = Resources.Load<BaasNetworkSettings>("Protocol/BaasNetworkSettings");
            var settings = asset != null ? UnityEngine.Object.Instantiate(asset)
                : ScriptableObject.CreateInstance<BaasNetworkSettings>();
            try
            {
                settings.PortalBaseUrl = portalBaseUrl ?? settings.PortalBaseUrl;
                settings.GameId = gameId ?? settings.GameId;
                settings.GameKey = gameKey ?? settings.GameKey;
                settings.EnvKey = envKey ?? settings.EnvKey;
                if (!string.IsNullOrEmpty(apiKey)) settings.ApiKey = apiKey;
                var service = new BaasBootstrapService(settings);
                yield return service.BootstrapCoroutine((ok, error) =>
                {
                    if (ok && ready != null) ready(new BaasGameServices(service, startTask));
                    onComplete?.Invoke(ok, error);
                });
            }
            finally
            {
                if (Application.isPlaying) UnityEngine.Object.Destroy(settings);
                else UnityEngine.Object.DestroyImmediate(settings);
            }
        }
    }
}
