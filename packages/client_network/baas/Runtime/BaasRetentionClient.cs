using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>留存系统：VIP、公会捐献/讨伐、竞技赛季段位。</summary>
    public sealed class BaasRetentionClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasRetentionClient(BaasClientContext ctx) { _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx)); }

        public IEnumerator GetVipStateAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/vip/state", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator ClaimVipDailyAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/vip/daily-claim", "{}", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator GetGuildStatusAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/guild/status", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator DonateAsync(string currency, int amount, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"currency\":\"" + BaasJsonBody.Escape(BaasJsonBody.Required(currency)) + "\",\"amount\":" + Math.Max(0, amount) + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/guild/donate", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator RaidHitAsync(int damage, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"damage\":" + Math.Max(1, damage) + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/guild/raid/hit", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator GetArenaSeasonAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/arena/season", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator ClaimArenaTierAsync(string tierId, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"tier\":\"" + BaasJsonBody.Escape(tierId ?? string.Empty) + "\"}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/arena/season/tier-claim", body, _ctx.PlayerHeaders(), onComplete);
        }
    }
}
