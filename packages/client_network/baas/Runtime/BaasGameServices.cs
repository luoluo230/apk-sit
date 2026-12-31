using System;
using System.Collections;
using System.Linq;
using System.Threading.Tasks;
using MAClient.Network.Abstractions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;

namespace MAClient.Network.Baas
{
    public sealed partial class BaasGameServices : IGameServices
    {
        private readonly BaasBootstrapService bootstrap;
        private readonly Action<IEnumerator> start;
        private BaasClientContext Context => bootstrap.Context ?? throw new InvalidOperationException("Bootstrap required.");

        public BaasGameServices(BaasBootstrapService bootstrap, Action<IEnumerator> start)
        {
            this.bootstrap = bootstrap ?? throw new ArgumentNullException(nameof(bootstrap));
            this.start = start ?? throw new ArgumentNullException(nameof(start));
        }

        public string DataScope => Context.DataScope;
        public GameCapabilities Capabilities =>
            (Context.FeatureFlags.IsEnabled("password_login_enabled") ? GameCapabilities.Password : 0) |
            (Context.FeatureFlags.IsEnabled("guest_login_enabled") ? GameCapabilities.Guest : 0) |
            (Context.FeatureFlags.IsEnabled("cloudsave") ? GameCapabilities.Save : 0) |
            (Context.FeatureFlags.IsEnabled("leaderboard") ? GameCapabilities.Rankings : 0);
        public string RealmId => Context.RealmId;
        public RealmInfo[] Realms => (bootstrap.Discovery?.realms ?? Array.Empty<BaasRealm>())
            .Select(r => new RealmInfo { Id = r.realm_id, Name = r.name, Status = r.status, Selectable = r.CanSelect }).ToArray();

        private async Task<JToken> Send(Func<Action<BaasApiResponse<string>>, IEnumerator> request)
        {
            var promise = new TaskCompletionSource<BaasApiResponse<string>>();
            start(request(r => promise.TrySetResult(r)));
            using (var timeout = new System.Threading.CancellationTokenSource(TimeSpan.FromSeconds(35)))
            using (timeout.Token.Register(() => promise.TrySetCanceled()))
            {
                var response = await promise.Task;
                if (response.ResolvedErrorCode == "BAAS_CLOUDSAVE_VERSION_CONFLICT") throw new SaveConflictException();
                if (!response.ok) throw new GameServiceException(ServiceFailure.Rejected, response.UserMessage);
                return JObject.Parse(response.raw_body)["data"];
            }
        }

        public async Task LoginAsync(string username, string password)
        {
            var guest = string.IsNullOrEmpty(username) && string.IsNullOrEmpty(password);
            if ((Capabilities & (guest ? GameCapabilities.Guest : GameCapabilities.Password)) == 0)
                throw new GameServiceException(ServiceFailure.Disabled, "登录方式未启用");
            var auth = new BaasAuthClient(Context);
            if (string.IsNullOrEmpty(username) && string.IsNullOrEmpty(password))
                await Send(done => auth.GuestLoginAsync("Player", done));
            else
                await Send(done => auth.LoginAsync(username, password, done));
        }

        public async Task SelectRealmAsync(string realmId)
        {
            GameServiceException.CheckId(realmId);
            var body = JsonConvert.SerializeObject(new { realm_id = realmId });
            var result = await Send(done => BaasHttp.PostJson(Context.ApiPrefix + "/realms/enter", body, Context.PlayerHeaders(), done));
            Context.RealmId = (string)result["realm_id"];
        }

        private void Check(GameCapabilities capability, string key)
        {
            GameServiceException.CheckId(key);
            if ((Capabilities & capability) == 0)
                throw new GameServiceException(ServiceFailure.Disabled, "功能未启用");
        }

        public async Task<GameSave> LoadAsync(string key)
        {
            Check(GameCapabilities.Save, key);
            return ParseSave(await Send(done => new BaasCloudSaveClient(Context).GetAsync(key, done)));
        }

        public async Task<GameSave> SaveAsync(string key, string json, int expectedVersion)
        {
            Check(GameCapabilities.Save, key);
            if (expectedVersion < 0) throw new ArgumentOutOfRangeException(nameof(expectedVersion));
            string value = JToken.Parse(json).ToString(Formatting.None);
            return ParseSave(await Send(done => new BaasCloudSaveClient(Context).PutAsync(key, value, expectedVersion, done)));
        }

        private static GameSave ParseSave(JToken data)
        {
            int version = (int)data["version"];
            return new GameSave { Version = version, Json = version == 0 ? null : data["value"].ToString(Formatting.None) };
        }

        public async Task<GameRank[]> RankingsAsync(string board, int limit = 20)
        {
            Check(GameCapabilities.Rankings, board);
            var rows = await Send(done => new BaasLeaderboardClient(Context).GetTopAsync(board, Math.Min(100, Math.Max(1, limit)), done));
            return rows.Select((r, i) => new GameRank {
                Name = (string)r["display_name"], PlayerId = (string)r["player_id"], Rank = i + 1, Score = (double)r["score"]
            }).ToArray();
        }

        public async Task LogoutAsync()
        {
            var context = Context;
            var token = context.PlayerToken;
            try
            {
                await Send(done => BaasHttp.PostJson(context.ApiPrefix + "/auth/logout", "{}", context.PlayerHeaders(), done));
            }
            finally
            {
                if (context.PlayerToken == token)
                {
                    context.SetSession(null, null);
                    context.RealmId = "";
                }
            }
        }
    }
}
