using System;
using System.Collections;
using System.Reflection;
using UnityEngine;

namespace MAClient.Network.Abstractions
{
    /// <summary>Reflection bridge so shell Main.cs can bootstrap BaaS without hard reference.</summary>
    public static class BaasBootstrapBridge
    {
        public static bool TryRunBootstrap(
            string portalBaseUrl,
            string gameId,
            string gameKey,
            string envKey,
            string apiKey,
            MonoBehaviour host,
            Action<bool, string> onComplete, Action<IGameServices> ready = null)
        {
            if (!ClientNetworkModuleGate.HasBaasModule)
            {
                onComplete?.Invoke(false, "BaaS module not installed");
                return false;
            }
            if (host == null)
            {
                onComplete?.Invoke(false, "host required");
                return false;
            }
            host.StartCoroutine(RunCoroutine(portalBaseUrl, gameId, gameKey, envKey, apiKey, onComplete, ready, task => host.StartCoroutine(task)));
            return true;
        }

        public static IEnumerator RunCoroutine(
            string portalBaseUrl,
            string gameId,
            string gameKey,
            string envKey,
            string apiKey,
            Action<bool, string> onComplete, Action<IGameServices> ready = null, Action<IEnumerator> startTask = null)
        {
            var baasAsm = FindAssembly("MAClient.Network.Baas");
            if (baasAsm == null)
            {
                onComplete?.Invoke(false, "MAClient.Network.Baas assembly missing");
                yield break;
            }
            var svcType = baasAsm.GetType("MAClient.Network.Baas.BaasBootstrapService");
            var start = svcType?.GetMethod("RunFromHotUpdateConfig", BindingFlags.Public | BindingFlags.Static);
            if (start == null)
            {
                onComplete?.Invoke(false, "BaaS bootstrap entrypoint missing");
                yield break;
            }
            var routine = start.Invoke(null, new object[] {
                portalBaseUrl, gameId, gameKey, envKey, apiKey, onComplete, ready, startTask
            }) as IEnumerator;
            if (routine == null)
            {
                onComplete?.Invoke(false, "BaaS bootstrap coroutine missing");
                yield break;
            }
            yield return routine;
        }

        static Assembly FindAssembly(string name)
        {
            foreach (var asm in AppDomain.CurrentDomain.GetAssemblies())
            {
                if (asm.GetName().Name == name) return asm;
            }
            return null;
        }
    }
}
