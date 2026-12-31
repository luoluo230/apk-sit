using System;
using System.Collections.Generic;
using System.Threading.Tasks;

namespace MAClient.Network.Abstractions
{
    public sealed class ResourceAction
    {
        public Dictionary<string, long> Cost = new Dictionary<string, long>();
        public Dictionary<string, long> Grant = new Dictionary<string, long>();
        public int Limit;
        // Opaque project catalog IDs. A weighted pool exposes its price, never its private roll table.
        public string Shop, Pool, Name;
    }

    public sealed class ResourceState
    {
        public Dictionary<string, long> Balances = new Dictionary<string, long>();
        public Dictionary<string, ResourceAction> Actions = new Dictionary<string, ResourceAction>();
        public Dictionary<string, long> Spent = new Dictionary<string, long>();
        public Dictionary<string, long> Awarded = new Dictionary<string, long>();
        public bool Replayed;
    }

    // Project-defined resource keys. Only an action ID and an idempotency key cross the write boundary.
    public interface IResourceEconomy
    {
        Task<ResourceState> ReadResourcesAsync();
        Task<ResourceState> SettleAsync(string action, string requestId);
    }

    [Flags]
    public enum BusinessFeature
    {
        None = 0, Wallet = 1, Bag = 2, Mail = 4, Tasks = 8, Achievements = 16,
        Orders = 32, ChannelLogin = 64, RewardedAds = 128, UseItem = 256
    }

    public sealed class BagEntry { public string Id, Name; public int Quantity; }
    public sealed class PlayerMail { public string Id, Title; }
    public sealed class PurchaseOrder { public string Id, Product, Channel, Status; }

    // Identifiers are opaque and scoped to the selected backend and account.
    public interface IGameBusiness : IResourceEconomy
    {
        Task<BusinessFeature> FeaturesAsync();
        Task<BagEntry[]> BagAsync();
        Task UseAsync(string itemId, int count);
        Task<PlayerMail[]> InboxAsync();
        Task ClaimMailAsync(string id);
        Task ClaimTaskAsync(string id);
        Task ClaimAchievementAsync(string id);
    }

    public interface IChannelServices
    {
        Task<BusinessFeature> ChannelFeaturesAsync();
        Task LoginProviderAsync(string channel, string proof);
        Task ClaimAdAsync(string channel, string placement, string proof);
        Task<string[]> ProductsAsync();
        Task<PurchaseOrder[]> OrdersAsync();
        Task<PurchaseOrder> CreateOrderAsync(string channel, string product);
        Task<PurchaseOrder> VerifyOrderAsync(PurchaseOrder order, string proof, string transactionId = null);
    }
}
