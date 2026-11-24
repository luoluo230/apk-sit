using System;
using System.Collections;
using System.Text;

namespace MAClient.Network.Baas
{
    /// <summary>轻量打点批量上报（单请求最多 50 条）。关闭 feature 时服务端 no-op 200。</summary>
    public sealed class BaasTelemetryClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasTelemetryClient(BaasClientContext ctx)
        {
            _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx));
        }

        /// <summary>
        /// POST /telemetry/events。body 示例：{"events":[{"name":"tutorial_start","props":{},"client_ts":"..."}]}
        /// </summary>
        public IEnumerator TrackEventsAsync(string eventsJsonArray, Action<BaasApiResponse<string>> onComplete)
        {
            string url = _ctx.ResolveEndpoint("telemetry", "/telemetry") + "/events";
            var body = new StringBuilder();
            body.Append("{\"events\":");
            body.Append(string.IsNullOrEmpty(eventsJsonArray) ? "[]" : eventsJsonArray);
            body.Append("}");
            yield return BaasHttp.PostJson(url, body.ToString(), _ctx.ServiceHeaders(), onComplete);
        }
    }
}
