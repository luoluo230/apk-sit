using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>召唤 / 抽卡。</summary>
    public sealed class BaasGachaClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasGachaClient(BaasClientContext ctx) { _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx)); }

        public IEnumerator PullAsync(string pool, int count, Action<BaasApiResponse<string>> onComplete)
        {
            if (count < 1) throw new ArgumentOutOfRangeException(nameof(count));
            var body = "{\"count\":" + count + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/gacha/" + BaasJsonBody.Segment(pool) + "/pull", body, _ctx.PlayerHeaders(), onComplete);
        }
    }
}
