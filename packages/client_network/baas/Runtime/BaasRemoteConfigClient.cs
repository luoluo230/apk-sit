using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    public sealed class BaasRemoteConfigClient : IBaasFeatureClient
    {
        public BaasClientContext Context { get; }
        public BaasRemoteConfigClient(BaasClientContext context)
        {
            Context = context ?? throw new ArgumentNullException(nameof(context));
        }

        public IEnumerator GetAsync(int sinceVersion, Action<BaasApiResponse<string>> done)
        {
            var url = Context.ResolveEndpoint("remote_config", "/remote-config");
            yield return BaasHttp.Get(url + "?since_version=" + Math.Max(0, sinceVersion),
                Context.ServiceHeaders(), done);
        }
    }
}
