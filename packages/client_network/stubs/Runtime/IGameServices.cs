using System;
using System.Threading.Tasks;

namespace MAClient.Network.Abstractions
{
    [Flags]
    public enum GameCapabilities { Password = 1, Guest = 2, Save = 4, Rankings = 8, Characters = 16 }

    // An adapter represents one connection/account. Keep instances scoped to the game session.
    public interface IGameServices
    {
        // Scope for saves, balances and settlement receipts.
        string DataScope { get; }
        GameCapabilities Capabilities { get; }
        RealmInfo[] Realms { get; }
        string RealmId { get; }
        Task LoginAsync(string username, string password);
        Task SelectRealmAsync(string realmId);
        Task<GameSave> LoadAsync(string key);
        Task<GameSave> SaveAsync(string key, string json, int expectedVersion);
        Task<GameRank[]> RankingsAsync(string board, int limit = 20);
        Task LogoutAsync();
    }

    public sealed class RealmInfo
    {
        public string Id, Name, Status;
        public bool Selectable;
    }

    public sealed class GameSave
    {
        public string Json;
        public int Version;
    }

    public enum ServiceFailure { InvalidId, Disabled, Rejected, Conflict }

    public class GameServiceException : InvalidOperationException
    {
        public ServiceFailure Failure { get; }
        public GameServiceException(ServiceFailure failure, string message) : base(message) => Failure = failure;

        public static string CheckId(string value)
        {
            if (string.IsNullOrWhiteSpace(value) || value.Length > 128 || value != value.Trim() ||
                System.Array.Exists(value.ToCharArray(), char.IsControl) || value == "." || value == ".." || value.IndexOfAny(new[] { '/', '\\', '?', '#', '%', '\0' }) >= 0)
                throw new GameServiceException(ServiceFailure.InvalidId, "无效标识");
            return value;
        }
    }

    public sealed class SaveConflictException : GameServiceException
    {
        public SaveConflictException() : base(ServiceFailure.Conflict, "存档已更新，请重新读取后再保存。") { }
    }

    public sealed class GameRank
    {
        public string PlayerId, Name;
        public int Rank;
        public double Score;
    }
}
