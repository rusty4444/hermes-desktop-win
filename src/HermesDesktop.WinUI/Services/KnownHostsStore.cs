using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

namespace HermesDesktop.WinUI.Services
{
    /// <summary>
    /// Remembers SSH host key fingerprints (trust on first use).
    /// The first key seen for a host and port is saved; any later connection that
    /// presents a different key is refused, which stops a man-in-the-middle from
    /// collecting the profile's password or running commands.
    /// To accept a legitimately changed key, remove its line from the file at <see cref="FilePath"/>.
    /// </summary>
    public sealed class KnownHostsStore
    {
        private static readonly Lazy<KnownHostsStore> DefaultInstance = new Lazy<KnownHostsStore>(() =>
        {
            var localAppData = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return new KnownHostsStore(Path.Combine(localAppData, "HermesDesktop.WinUI", "known_hosts"));
        });

        public static KnownHostsStore Default => DefaultInstance.Value;

        private readonly object _lock = new object();

        public KnownHostsStore(string filePath)
        {
            FilePath = filePath ?? throw new ArgumentNullException(nameof(filePath));
        }

        public string FilePath { get; }

        /// <summary>
        /// Returns true if the fingerprint matches the saved one, or if none was saved yet
        /// (in which case it is saved). Returns false for a changed or missing fingerprint.
        /// </summary>
        public bool CheckAndRemember(string host, int port, string fingerprint)
        {
            if (string.IsNullOrWhiteSpace(host) || string.IsNullOrWhiteSpace(fingerprint))
                return false;

            var key = $"[{host.Trim().ToLowerInvariant()}]:{port}";
            lock (_lock)
            {
                var entries = Load();
                if (entries.TryGetValue(key, out var saved))
                    return string.Equals(saved, fingerprint, StringComparison.Ordinal);

                var directory = Path.GetDirectoryName(FilePath);
                if (!string.IsNullOrEmpty(directory))
                    Directory.CreateDirectory(directory);
                File.AppendAllText(FilePath, key + " " + fingerprint + Environment.NewLine);
                return true;
            }
        }

        private Dictionary<string, string> Load()
        {
            var entries = new Dictionary<string, string>(StringComparer.Ordinal);
            if (!File.Exists(FilePath))
                return entries;

            foreach (var line in File.ReadAllLines(FilePath))
            {
                var parts = line.Split(' ', 2, StringSplitOptions.RemoveEmptyEntries);
                if (parts.Length == 2 && !entries.ContainsKey(parts[0]))
                    entries[parts[0]] = parts[1].Trim();
            }
            return entries;
        }
    }
}
