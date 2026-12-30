using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>
    /// 账号模块：游客登录、密码注册/登录。
    /// Bootstrap 阶段可直接 new 本类；业务期建议通过 <see cref="BaasFeatureHub.Auth"/> 获取。
    /// </summary>
    public sealed class BaasAuthClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasAuthClient(BaasClientContext ctx) { _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx)); }

        public IEnumerator GuestLoginAsync(string displayName, Action<BaasApiResponse<string>> onComplete)
        {
            yield return GuestLoginAsync(displayName, BaasGuestIdentity.GetOrCreate(_ctx.ServiceId), onComplete);
        }

        /// <summary>Uses an opaque per-installation ID so a guest resume does not create a new player.</summary>
        public IEnumerator GuestLoginAsync(string displayName, string guestId, Action<BaasApiResponse<string>> onComplete)
        {
            string url = _ctx.ApiPrefix + "/auth/guest";
            var body = "{\"display_name\":\"" + EscapeJson(displayName) + "\",\"guest_id\":\"" + EscapeJson(guestId) + "\"}";
            yield return BaasHttp.PostJson(url, body, _ctx.ServiceHeaders(), resp =>
            {
                if (resp.ok)
                {
                    var token = BaasApiResponse<string>.ExtractString(resp.data ?? string.Empty, "token");
                    var pid = BaasApiResponse<string>.ExtractString(resp.data ?? string.Empty, "player_id");
                    if (!string.IsNullOrEmpty(token) && !string.IsNullOrEmpty(pid))
                    {
                        _ctx.SetSession(token, pid);
                        _ctx.RealmId = BaasApiResponse<string>.ExtractString(resp.data, "realm_id");
                    }
                }
                onComplete?.Invoke(resp);
            });
        }

        public IEnumerator RegisterAsync(string username, string password, string displayName, Action<BaasApiResponse<string>> onComplete)
        {
            string url = _ctx.ApiPrefix + "/auth/register";
            var body = "{\"username\":\"" + EscapeJson(username) + "\",\"password\":\"" + EscapeJson(password) + "\",\"display_name\":\"" + EscapeJson(displayName) + "\"}";
            yield return BaasHttp.PostJson(url, body, _ctx.ServiceHeaders(), onComplete);
        }

        /// <summary>Upgrades the current guest without replacing its player-owned progression or inventory.</summary>
        public IEnumerator BindPasswordAsync(string username, string password, string displayName, Action<BaasApiResponse<string>> onComplete)
        {
            string url = _ctx.ApiPrefix + "/auth/bind-password";
            var body = "{\"username\":\"" + EscapeJson(username) + "\",\"password\":\"" + EscapeJson(password) +
                "\",\"display_name\":\"" + EscapeJson(displayName) + "\"}";
            yield return BaasHttp.PostJson(url, body, _ctx.PlayerHeaders(), resp =>
            {
                if (resp.ok)
                {
                    var token = BaasApiResponse<string>.ExtractString(resp.data ?? string.Empty, "token");
                    var pid = BaasApiResponse<string>.ExtractString(resp.data ?? string.Empty, "player_id");
                    if (!string.IsNullOrEmpty(token) && !string.IsNullOrEmpty(pid)) _ctx.SetSession(token, pid);
                }
                onComplete?.Invoke(resp);
            });
        }

        public IEnumerator LoginAsync(string username, string password, Action<BaasApiResponse<string>> onComplete)
        {
            string url = _ctx.ApiPrefix + "/auth/login";
            var body = "{\"username\":\"" + EscapeJson(username) + "\",\"password\":\"" + EscapeJson(password) + "\"}";
            yield return BaasHttp.PostJson(url, body, _ctx.ServiceHeaders(), resp =>
            {
                if (resp.ok)
                {
                    var token = BaasApiResponse<string>.ExtractString(resp.data ?? string.Empty, "token");
                    var pid = BaasApiResponse<string>.ExtractString(resp.data ?? string.Empty, "player_id");
                    if (!string.IsNullOrEmpty(token) && !string.IsNullOrEmpty(pid))
                    {
                        _ctx.SetSession(token, pid);
                        _ctx.RealmId = BaasApiResponse<string>.ExtractString(resp.data, "realm_id");
                    }
                }
                onComplete?.Invoke(resp);
            });
        }

        static string EscapeJson(string value) => (value ?? string.Empty).Replace("\\", "\\\\").Replace("\"", "\\\"");
    }
}
