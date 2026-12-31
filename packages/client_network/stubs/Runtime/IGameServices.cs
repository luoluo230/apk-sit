using System;
using System.Threading.Tasks;

namespace MAClient.Network.Abstractions
{
    [Flags]
    public enum GameCapabilities { Password = 1, Guest = 2, Save = 4, Rankings = 8, Characters = 16 }

    // An adapter represents one connection/account. Keep instances scoped to the game session.
    public interface IGameServices
    {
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

    public sealed class SaveConflictException : InvalidOperationException
    {
        public SaveConflictException() : base("存档已更新，请重新读取后再保存。") { }
    }

    public sealed class GameRank
    {
        public string PlayerId, Name;
        public int Rank;
        public double Score;
    }
}
