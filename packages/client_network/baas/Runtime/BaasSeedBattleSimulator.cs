using System;
using System.Text;

namespace MAClient.Network.Baas
{
    /// <summary>
    /// Packages the project result for the selected BaaS protocol.
    /// Project combat formulas stay outside this framework module.
    /// </summary>
    public static class BaasSeedBattleSimulator
    {
        public sealed class SimResult
        {
            public bool Win;
            public int Stars;
            public int DurationMs;
            public int Ticks;
            public string TeamJson;
            public string Checksum;
            public string ReplayHash;
            public int AttackerPower;
            public int DefenderPower;
            public int TotalDamage;
        }

        public delegate SimResult BattlePolicy(int seed, string target, int[] attackers, int[] defenders);

        public static SimResult SimulatePve(BattlePolicy policy, int seed, int[] heroes, string stageKey)
            => Run(policy, seed, heroes, null, stageKey, false);

        public static SimResult SimulateArena(BattlePolicy policy, int seed, int[] heroes, int[] defenders, string defenderId)
            => Run(policy, seed, heroes, defenders, defenderId, true);

        private static SimResult Run(BattlePolicy policy, int seed, int[] heroes, int[] opponents, string id, bool arena)
        {
            if (policy == null) throw new ArgumentNullException(nameof(policy));
            if (string.IsNullOrWhiteSpace(id)) throw new ArgumentException(nameof(id));
            var team = HeroesTeamJson(heroes);
            var result = policy(seed, id, heroes, opponents);
            if (result == null || result.Ticks < 0 || result.DurationMs < 0 || result.Stars < 0)
                throw new InvalidOperationException("Invalid project battle result.");
            result.TeamJson = team;
            result.Checksum = arena ? BaasArenaClient.BuildChecksum(seed, id, result.Win)
                                    : BaasPveClient.BuildChecksum(seed, id, result.Win, result.Stars);
            result.ReplayHash = BaasPveClient.BuildReplayHash(seed, arena ? "arena" : "pve", team,
                result.Win, result.Ticks, arena ? id : string.Empty);
            return result;
        }

        public static string HeroesTeamJson(int[] heroes)
        {
            var sb = new StringBuilder("{\"heroes\":[");
            if (heroes != null)
            {
                for (int i = 0; i < heroes.Length; i++)
                {
                    if (i > 0) sb.Append(',');
                    sb.Append(heroes[i]);
                }
            }
            sb.Append("]}");
            return sb.ToString();
        }
    }
}
