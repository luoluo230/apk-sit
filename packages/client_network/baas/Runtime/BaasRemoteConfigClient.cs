using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>远程配置：按 since_version 拉取；未变更时服务端返回 unchanged=true。</summary>
    public sealed class BaasRemoteConfigClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;
        public int CachedVersion { get; private set; }

        public BaasRemoteConfigClient(BaasClientContext ctx)
        {
            _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx));
        }

        public IEnumerator FetchAsync(int sinceVersion, Action<BaasApiResponse<string>> onComplete)
        {
            string qs = "?since_version=" + sinceVersion;
            string url = _ctx.ResolveEndpoint("remote_config", "/remote-config") + qs;
            BaasApiResponse<string> resp = null;
            yield return BaasHttp.Get(url, _ctx.ServiceHeaders(), r => resp = r);
            if (resp != null && resp.ok && !string.IsNullOrEmpty(resp.data))
            {
                var ver = BaasApiResponse<string>.ExtractString(resp.data, "version");
                if (int.TryParse(ver, out var v))
                    CachedVersion = v;
            }
            onComplete?.Invoke(resp);
        }
    }
}
