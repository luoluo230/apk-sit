using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>AFK 装备成长 / 副本 / 团队战力。</summary>
    public sealed class BaasGrowthClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasGrowthClient(BaasClientContext ctx) { _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx)); }

        public IEnumerator GetEquipmentAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/growth/equipment", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator EnhanceAsync(string slot, bool useLuck, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"use_luck\":" + (useLuck ? "true" : "false") + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/growth/equipment/" + BaasJsonBody.Escape(slot) + "/enhance", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator RefineAsync(string slot, Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/growth/equipment/" + BaasJsonBody.Escape(slot) + "/refine", "{}", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator AwakenAsync(string slot, Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/growth/equipment/" + BaasJsonBody.Escape(slot) + "/awaken", "{}", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator SocketGemAsync(string slot, string gemItemId, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"gem_item_id\":\"" + BaasJsonBody.Escape(BaasJsonBody.Required(gemItemId)) + "\"}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/growth/equipment/" + BaasJsonBody.Escape(slot) + "/socket", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator ListDungeonsAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/dungeons", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator RunDungeonAsync(string dungeonId, string teamJson, Action<BaasApiResponse<string>> onComplete)
        {
            var body = string.IsNullOrEmpty(teamJson) ? "{}" : "{\"team\":" + teamJson + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/dungeons/" + BaasJsonBody.Escape(dungeonId) + "/run", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator GetTeamPowerAsync(Action<BaasApiResponse<string>> onComplete)
        {
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/growth/team-power", _ctx.PlayerHeaders(), onComplete);
        }
    }
}
