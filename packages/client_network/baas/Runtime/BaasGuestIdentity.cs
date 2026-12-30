using System;
using UnityEngine;

namespace MAClient.Network.Baas
{
    /// <summary>
    /// Opaque installation identity for a BaaS guest account.  It is intentionally
    /// random rather than a hardware identifier: clearing app data starts a new
    /// guest, while cross-device recovery must use a bound account or platform SDK.
    /// </summary>
    public static class BaasGuestIdentity
    {
        const string Prefix = "MAClient.Baas.Guest.Installation.";

        public static string GetOrCreate(string serviceId)
        {
            var key = Prefix + SanitizeServiceId(serviceId);
            var value = PlayerPrefs.GetString(key, string.Empty);
            if (!string.IsNullOrWhiteSpace(value)) return value;

            value = "g1_" + Guid.NewGuid().ToString("N");
            PlayerPrefs.SetString(key, value);
            PlayerPrefs.Save();
            return value;
        }

        static string SanitizeServiceId(string serviceId)
        {
            if (string.IsNullOrWhiteSpace(serviceId)) return "default";
            var chars = serviceId.ToCharArray();
            for (var i = 0; i < chars.Length; i++)
                if (!char.IsLetterOrDigit(chars[i]) && chars[i] != '_' && chars[i] != '-') chars[i] = '_';
            return new string(chars);
        }
    }
}
