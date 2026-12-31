using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>好友 / 助战客户端。</summary>
    public sealed class BaasFriendClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasFriendClient(BaasClientContext ctx) { _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx)); }

        public IEnumerator ListAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/friends", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator AddAsync(string friendPlayerId, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"friend_player_id\":\"" + BaasJsonBody.Escape(friendPlayerId ?? string.Empty) + "\"}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/friends/add", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator AssistAsync(string friendPlayerId, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"friend_player_id\":\"" + BaasJsonBody.Escape(friendPlayerId ?? string.Empty) + "\"}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/friends/assist", body, _ctx.PlayerHeaders(), onComplete);
        }
    }
}
