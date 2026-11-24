using System;
using System.Collections;
using UnityEngine;

namespace MAClient.Network.Baas
{
    /// <summary>
    /// 服务器时钟：bootstrap 已带 <c>server_time_unix_ms</c>；需要重新校时时调用 <see cref="SyncAsync"/>。
    /// </summary>
    public sealed class BaasClockClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public long LastServerTimeUnixMs { get; private set; }
        public string LastTimezone { get; private set; } = "";

        public BaasClockClient(BaasClientContext ctx)
        {
            _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx));
        }

        /// <summary>从 bootstrap JSON 解析时钟字段（不发请求）。</summary>
        public void ApplyFromBootstrapJson(string bootstrapJson)
        {
            if (string.IsNullOrEmpty(bootstrapJson)) return;
            try
            {
                var ms = BaasApiResponse<string>.ExtractString(bootstrapJson, "server_time_unix_ms");
                if (long.TryParse(ms, out var unixMs))
                    LastServerTimeUnixMs = unixMs;
                LastTimezone = BaasApiResponse<string>.ExtractString(bootstrapJson, "timezone") ?? LastTimezone;
            }
            catch (Exception e)
            {
                Debug.LogWarning("[BaasClock] bootstrap parse skipped: " + e.Message);
            }
        }

        /// <summary>GET /time — 登录前后均可，仅需 service key。</summary>
        public IEnumerator SyncAsync(Action<BaasApiResponse<string>> onComplete)
        {
            string url = _ctx.ResolveEndpoint("time", "/time");
            BaasApiResponse<string> resp = null;
            yield return BaasHttp.Get(url, _ctx.ServiceHeaders(), r => resp = r);
            if (resp != null && resp.ok && !string.IsNullOrEmpty(resp.data))
            {
                var ms = BaasApiResponse<string>.ExtractString(resp.data, "server_time_unix_ms");
                if (long.TryParse(ms, out var unixMs))
                    LastServerTimeUnixMs = unixMs;
                var tz = BaasApiResponse<string>.ExtractString(resp.data, "timezone");
                if (!string.IsNullOrEmpty(tz))
                    LastTimezone = tz;
            }
            onComplete?.Invoke(resp);
        }
    }
}
