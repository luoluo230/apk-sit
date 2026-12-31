using System.Threading.Tasks;
using Newtonsoft.Json.Linq;

namespace MAClient.Network.Baas
{
    // Feature-specific response data is kept separate from the cross-backend contract.
    public sealed partial class BaasGameServices
    {
        public Task<JToken> AfkHomeAsync() => Call("/afk/home");
        public Task<JToken> UnlocksAsync() => Call("/progression/unlocks");
        public Task<JToken> ArtifactsAsync() => Call("/artifacts");
        public Task<JToken> UpgradeArtifactAsync(string artifact) => Call("/artifacts/" + Id(artifact) + "/upgrade", new { });
        public Task<JToken> RunesAsync() => Call("/runes");
        public Task<JToken> InscribeAsync(string slot, int socket, string rune, int quality) =>
            Call("/runes/inscribe", new { slot, socket_index = socket, rune_id = rune, rune_quality = quality });
        public Task<JToken> EconomyItemsAsync() => Call("/economy/items");
        public Task<JToken> ConfigGroupAsync() => Call("/config-group");
        public Task<JToken> ActiveActivitiesAsync() => Call("/activities/active");
        public Task<JToken> SavesAsync() => Call("/cloudsave");
        public Task<JToken> ReforgeAsync(string slot) => Call("/growth/equipment/" + Id(slot) + "/reforge", new { });
        public Task<JToken> PoolsAsync() => Call("/gacha/pools");
        public Task<JToken> PityAsync(string pool) => Call("/gacha/" + Id(pool) + "/pity");
        public Task<JToken> PullAsync(string pool, int count) => Call("/gacha/" + Id(pool) + "/pull", new { count });
        public Task<JToken> IdleStatusAsync() => Call("/idle/status");
        public Task<JToken> ServerTimeAsync() => Call("/time");
        public Task<JToken> TelemetryAsync(JArray events) => Call("/telemetry/events", new { events, realm_id = RealmId });
        public Task<JToken> RealmsAsync() => Call("/realms");
        public Task<JToken> PresenceAsync() => Call("/realms/presence", new { realm_id = RealmId });
        public Task<JToken> RoomsAsync() => Call("/rooms");
        public Task<JToken> CreateRoomAsync(int maxPlayers, string visibility, string mode, string password = "") =>
            Call("/rooms", new { max_players = maxPlayers, visibility, battle_mode = mode, password });
        public Task<JToken> JoinRoomAsync(string room, string invite = "", string password = "", bool spectator = false) =>
            Call("/rooms/join", new { room_id = room, invite_code = invite, password, as_spectator = spectator });
        public Task<JToken> RejoinRoomAsync(string room) => Call("/rooms/" + Id(room) + "/rejoin", new { });
        public Task<JToken> DisconnectRoomAsync(string room) => Call("/rooms/" + Id(room) + "/disconnect", new { });
        public Task<JToken> KickAsync(string room, string target) => Call("/rooms/" + Id(room) + "/kick", new { target_id = target });
        public Task<JToken> ReplayAsync(string replay) => Call("/replays/" + Id(replay));
        public Task<JToken> LeavePvpAsync(string room) => Call("/pvp/rooms/" + Id(room) + "/leave", new { });
        public Task<JToken> LeaderboardsAsync() => Call("/leaderboards");
        public Task<JToken> WarSeasonAsync() => Call("/guilds/war/season");
        public Task<JToken> RegisterWarAsync(string guild) => Call("/guilds/" + Id(guild) + "/war/register", new { });
        public Task<JToken> SubmitWarAsync(string guild, bool win, int score) =>
            Call("/guilds/" + Id(guild) + "/war/submit", new { win, score_delta = score });
        public Task<JToken> GuildTechAsync(string tech) => Call("/guild/tech/upgrade", new { tech_id = tech });
        public Task<JToken> GuildBuyAsync(string goods) => Call("/guild/shop/purchase", new { goods_id = goods });
    }
}
