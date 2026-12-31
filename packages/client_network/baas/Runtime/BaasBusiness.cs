using System;
using System.Linq;
using System.Threading.Tasks;
using MAClient.Network.Abstractions;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;

namespace MAClient.Network.Baas
{
    public sealed partial class BaasGameServices : IGameBusiness, IChannelServices
    {
        public BaasFeatureHub Modules => new BaasFeatureHub(Context);

        private BusinessFeature Flag(string key, BusinessFeature feature) =>
            Context.FeatureFlags.IsEnabled(key) ? feature : BusinessFeature.None;

        public Task<BusinessFeature> FeaturesAsync() => Task.FromResult(Features);

        private BusinessFeature Features => Flag("economy", BusinessFeature.Wallet) |
            Flag("inventory", BusinessFeature.Bag | BusinessFeature.UseItem) | Flag("mail", BusinessFeature.Mail) |
            Flag("periodic_task", BusinessFeature.Tasks) | Flag("achievement", BusinessFeature.Achievements);

        public Task<BusinessFeature> ChannelFeaturesAsync() => Task.FromResult(
            Flag("iap", BusinessFeature.Orders) | Flag("channel_login", BusinessFeature.ChannelLogin) |
            Flag("rewarded_ads", BusinessFeature.RewardedAds));

        private static string Id(string value) => Uri.EscapeDataString(GameServiceException.CheckId(value));

        private void Require(BusinessFeature feature)
        {
            if ((Features & feature) == 0)
                throw new GameServiceException(ServiceFailure.Disabled, "功能未启用");
        }

        private Task<JToken> Call(string path, object body = null, bool anonymous = false)
        {
            if (path.StartsWith("/inventory/")) Require(BusinessFeature.UseItem);
            else if (path == "/inventory") Require(BusinessFeature.Bag);
            else if (path.StartsWith("/mail/")) Require(BusinessFeature.Mail);
            else if (path.StartsWith("/tasks/")) Require(BusinessFeature.Tasks);
            else if (path.StartsWith("/achievements/")) Require(BusinessFeature.Achievements);
            else if (path.StartsWith("/economy/")) Require(BusinessFeature.Wallet);
            var url = Context.ApiPrefix + path;
            var headers = anonymous ? Context.ServiceHeaders() : Context.PlayerHeaders();
            if (body == null) return Send(done => BaasHttp.Get(url, headers, done));
            return Send(done => BaasHttp.PostJson(url, JsonConvert.SerializeObject(body), headers, done));
        }

        public async Task<ResourceState> ReadResourcesAsync() =>
            (await Call("/economy/resources")).ToObject<ResourceState>();

        public async Task<ResourceState> SettleAsync(string action, string requestId) =>
            (await Call("/economy/settle", new { action = GameServiceException.CheckId(action), request_id = GameServiceException.CheckId(requestId) })).ToObject<ResourceState>();

        public async Task<BagEntry[]> BagAsync() => (await Call("/inventory"))["items"].Select(i =>
            new BagEntry { Id = (string)i["item_uid"], Name = (string)i["item_def_id"], Quantity = (int)i["quantity"] }).ToArray();

        public Task UseAsync(string itemId, int count) => count < 1 ? throw new ArgumentOutOfRangeException(nameof(count)) : Call("/inventory/" + Id(itemId) + "/use", new { quantity = count });

        public async Task<PlayerMail[]> InboxAsync() => (await Call("/mail/inbox")).Select(m =>
            new PlayerMail { Id = (string)m["mail_id"], Title = (string)m["title"] }).ToArray();

        public Task ClaimMailAsync(string id) => Call("/mail/" + Id(id) + "/claim", new { });
        public Task ClaimTaskAsync(string id) => Call("/tasks/" + Id(id) + "/claim", new { });
        public Task ClaimAchievementAsync(string id) => Call("/achievements/" + Id(id) + "/claim", new { });

        public async Task LoginProviderAsync(string channel, string proof)
        {
            var session = await Call("/auth/provider", new { channel, proof }, true);
            Context.SetSession((string)session["token"], (string)session["player_id"]);
            Context.RealmId = (string)session["realm_id"];
        }

        public Task ClaimAdAsync(string channel, string placement, string proof) =>
            Call("/ads/claim", new { channel, placement, proof });

        private static PurchaseOrder Order(JToken o) => new PurchaseOrder {
            Id = (string)o["order_id"], Product = (string)o["product_id"],
            Channel = (string)o["platform"], Status = (string)o["status"]
        };

        public async Task<string[]> ProductsAsync() => (await Call("/iap/products"))["products"].Select(p => (string)p["id"]).ToArray();
        public async Task<PurchaseOrder[]> OrdersAsync() => (await Call("/iap/orders")).Select(Order).ToArray();
        public async Task<PurchaseOrder> CreateOrderAsync(string channel, string product) =>
            Order(await Call("/iap/orders", new { platform = channel, product_id = product }));

        public async Task<PurchaseOrder> VerifyOrderAsync(PurchaseOrder order, string proof, string transactionId = null)
        {
            var data = await Call("/iap/orders/" + Id(order.Id) + "/verify",
                new { platform = order.Channel, receipt = proof, transaction_id = transactionId });
            return new PurchaseOrder { Id = (string)data["order_id"], Status = (string)data["status"],
                Channel = order.Channel, Product = order.Product };
        }
    }
}
