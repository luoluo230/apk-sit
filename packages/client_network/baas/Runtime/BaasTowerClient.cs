using System;
using System.Collections;

namespace MAClient.Network.Baas
{
    /// <summary>爬塔客户端。</summary>
    public sealed class BaasTowerClient : IBaasFeatureClient
    {
        readonly BaasClientContext _ctx;
        public BaasClientContext Context => _ctx;

        public BaasTowerClient(BaasClientContext ctx) { _ctx = ctx ?? throw new ArgumentNullException(nameof(ctx)); }

        public IEnumerator GetProgressAsync(string towerId, Action<BaasApiResponse<string>> onComplete)
        {
            var tid = BaasJsonBody.Segment(towerId);
            yield return BaasHttp.Get(_ctx.ApiPrefix + "/tower/" + tid + "/progress", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator StartBattleAsync(string towerId, int floor, string teamJson, Action<BaasApiResponse<string>> onComplete)
        {
            var tid = BaasJsonBody.Segment(towerId);
            var body = "{\"floor\":" + floor + ",\"team\":" + (string.IsNullOrWhiteSpace(teamJson) ? "{}" : teamJson) + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/tower/" + tid + "/battle/start", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator SettleBattleAsync(string battleId, bool win, int stars, int durationMs, string checksum, string replayHash, int ticks, Action<BaasApiResponse<string>> onComplete)
        {
            var body = "{\"battle_id\":\"" + BaasJsonBody.Escape(battleId ?? string.Empty) + "\",\"win\":" + (win ? "true" : "false")
                + ",\"stars\":" + stars + ",\"duration_ms\":" + durationMs
                + ",\"checksum\":\"" + BaasJsonBody.Escape(checksum ?? string.Empty) + "\""
                + ",\"replay_hash\":\"" + BaasJsonBody.Escape(replayHash ?? string.Empty) + "\""
                + ",\"replay_ticks\":" + Math.Max(0, ticks) + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/tower/battle/settle", body, _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator ClaimDailyAsync(string towerId, Action<BaasApiResponse<string>> onComplete)
        {
            var tid = BaasJsonBody.Segment(towerId);
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/tower/" + tid + "/daily-claim", "{}", _ctx.PlayerHeaders(), onComplete);
        }

        public IEnumerator StartAssistAsync(string towerId, int floor, string teamJson, string assistFriendId, int assistHeroId, Action<BaasApiResponse<string>> onComplete)
        {
            var tid = BaasJsonBody.Segment(towerId);
            var body = "{\"floor\":" + floor + ",\"team\":" + (string.IsNullOrWhiteSpace(teamJson) ? "{}" : teamJson)
                + ",\"assist_friend_id\":\"" + BaasJsonBody.Escape(assistFriendId ?? string.Empty) + "\""
                + ",\"assist_hero_id\":" + Math.Max(0, assistHeroId) + "}";
            yield return BaasHttp.PostJson(_ctx.ApiPrefix + "/tower/" + tid + "/battle/start-assist", body, _ctx.PlayerHeaders(), onComplete);
        }
    }
}
