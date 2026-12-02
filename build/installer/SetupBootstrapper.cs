// G6 KF RGB Control Centre — Lightweight Single-Window Automatic Setup & Uninstaller
// Compiled with Windows .NET Framework x64 C# 5 compiler (csc.exe) -> < 350 KB, zero Python/Tcl/Tk payload.

using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("G6 KF RGB Control Centre Setup")]
[assembly: AssemblyProduct("G6 KF RGB Control Centre")]
[assembly: AssemblyCompany("Krish Kumar Saw (@krishkumarsaw)")]
[assembly: AssemblyVersion("3.0.0.0")]
[assembly: AssemblyFileVersion("3.0.0.0")]

namespace G6KfSetup
{
    internal static class ThemeTokens
    {
        // Exact palette from src/theme.py (DARK)
        public static readonly Color Bg = ColorTranslator.FromHtml("#080C14");
        public static readonly Color Header = ColorTranslator.FromHtml("#060910");
        public static readonly Color Card = ColorTranslator.FromHtml("#101114");
        public static readonly Color CardSub = ColorTranslator.FromHtml("#0C0E12");
        public static readonly Color Field = ColorTranslator.FromHtml("#171A23");
        public static readonly Color Border = ColorTranslator.FromHtml("#31394A");
        public static readonly Color BorderHi = ColorTranslator.FromHtml("#4D5F82");
        public static readonly Color Track = ColorTranslator.FromHtml("#344468");
        public static readonly Color Text = ColorTranslator.FromHtml("#F1F5FD");
        public static readonly Color Text2 = ColorTranslator.FromHtml("#B2C1DC");
        public static readonly Color Text3 = ColorTranslator.FromHtml("#8899BA");
        public static readonly Color Accent = ColorTranslator.FromHtml("#6092FF");
        public static readonly Color AccentText = ColorTranslator.FromHtml("#070B12");
        public static readonly Color Violet = ColorTranslator.FromHtml("#9B8CFF");
        public static readonly Color Ok = ColorTranslator.FromHtml("#46CF92");
        public static readonly Color OkSoft = ColorTranslator.FromHtml("#153228");
        public static readonly Color Error = ColorTranslator.FromHtml("#F0717E");
        public static readonly Color ErrorSoft = ColorTranslator.FromHtml("#361E24");
        public static readonly Color DisabledBg = ColorTranslator.FromHtml("#13161E");
        public static readonly Color DisabledFg = ColorTranslator.FromHtml("#647491");
    }

    internal sealed class SetupException : Exception
    {
        public string Code { get; private set; }

        public SetupException(string code, string message) : base(message)
        {
            Code = code;
        }

        public SetupException(string code, string message, Exception inner) : base(message, inner)
        {
            Code = code;
        }
    }

    internal sealed class SetupConfig
    {
        public string Owner = "Krishkumarsaw";
        public string Repo = "G6-KF-RGB-Control-Centre";
        public string ApiBase = "https://api.github.com";
        public bool AllowHttpLocal = false;
        public bool IncludePrereleases = false;
        public int TimeoutMs = 30000;
        public int MaxRetries = 2;
        public int ChunkSize = 65536;
        public long MinFreeBytes = 120L * 1024L * 1024L;
        public int ThrottleMs = 0;

        public readonly HashSet<string> AllowedHosts = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            "api.github.com",
            "github.com",
            "objects.githubusercontent.com",
            "release-assets.githubusercontent.com",
            "github-releases.githubusercontent.com",
        };
    }

    internal sealed class SetupOptions
    {
        public bool CheckOnly;
        public bool Silent;
        public bool Json;
        public bool IncludePrerelease;
        public bool AllUsers;
        public bool CurrentUser;
        public bool NoIcons;
        public bool CreateDesktopShortcut = true;
        public bool AllowDowngrade;
        public bool PurgeUserData;
        public bool Uninstall;
        public bool RelaunchApp;
        public string InstallDir;
        public string ScreenshotDir;
        public int TestLocalhostPort;
    }

    internal sealed class ReleaseAssetInfo
    {
        public string Name;
        public string DownloadUrl;
        public long Size;
    }

    internal sealed class ReleaseMetadata
    {
        public string TagName;
        public string Version;
        public string Title;
        public string HtmlUrl;
        public string PublishedAt;
        public bool Prerelease;
        public ReleaseAssetInfo PayloadAsset;
        public ReleaseAssetInfo ChecksumAsset;
        public string ExpectedSha256;
    }

    internal sealed class ProgressReport
    {
        public string StageTitle;
        public string Subtitle;
        public string MetricText;
        public string DetailText;
        public double Percent;
        public bool IsError;
        public bool IsSuccess;
    }

    internal static class InstallConstants
    {
        public const string AppName = "G6 KF RGB Control Centre";
        public const string AppPublisher = "Krish Kumar Saw (@krishkumarsaw)";
        public const string AppUrl = "https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre";
        public const string AppExeName = "G6 KF RGB Control Centre.exe";
        public const string UninstallerExeName = "Uninstall.exe";
        public const string UninstallSubkey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B8E4D12-5F3A-4C9E-9A1D-8E2C4F6B1029}_is1";
        public const string RunSubkey = @"Software\Microsoft\Windows\CurrentVersion\Run";
        public const string RunValueName = "G6KF RGB";
        public const string AppUserModelId = "G6KF.RGB.ControlCenter";
        public const string ChecksumAssetName = "SHA256SUMS.txt";
        public static readonly Regex PayloadAssetRegex = new Regex(@"^G6KF_RGB_AppPayload(?:_v?[0-9A-Za-z._-]+)?\.zip$", RegexOptions.IgnoreCase);
        public static readonly Regex ShaLineRegex = new Regex(@"^\s*([0-9a-fA-F]{64})\s+[\*\s]?\s*(.+?)\s*$");
    }

    internal static class NativeWin32
    {
        [DllImport("user32.dll")]
        public static extern bool SetProcessDPIAware();

        [DllImport("user32.dll")]
        private static extern bool SetProcessDpiAwarenessContext(IntPtr dpiContext);

        [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
        public static extern int SetCurrentProcessExplicitAppUserModelID(string appId);

        public static void InitUiIdentity()
        {
            try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }
            catch
            {
                try { SetProcessDPIAware(); }
                catch { }
            }
            try { SetCurrentProcessExplicitAppUserModelID(InstallConstants.AppUserModelId); }
            catch { }
        }
    }

    internal static class VersionHelper
    {
        public static int[] ParseSemver(string raw)
        {
            string s = (raw ?? "").Trim();
            if (s.StartsWith("v", StringComparison.OrdinalIgnoreCase))
                s = s.Substring(1);
            int dash = s.IndexOf('-');
            if (dash >= 0) s = s.Substring(0, dash);
            int plus = s.IndexOf('+');
            if (plus >= 0) s = s.Substring(0, plus);

            MatchCollection mc = Regex.Matches(s, @"\d+");
            int[] parts = new int[4];
            for (int i = 0; i < 4 && i < mc.Count; i++)
            {
                int val;
                if (int.TryParse(mc[i].Value, out val))
                    parts[i] = val;
            }
            return parts;
        }

        public static int Compare(string left, string right)
        {
            int[] a = ParseSemver(left);
            int[] b = ParseSemver(right);
            for (int i = 0; i < 4; i++)
            {
                if (a[i] < b[i]) return -1;
                if (a[i] > b[i]) return 1;
            }
            return 0;
        }
    }

    internal static class CompatibilityChecker
    {
        public static bool IsAdmin()
        {
            try
            {
                WindowsIdentity id = WindowsIdentity.GetCurrent();
                WindowsPrincipal pr = new WindowsPrincipal(id);
                return pr.IsInRole(WindowsBuiltInRole.Administrator);
            }
            catch
            {
                return false;
            }
        }

        public static void EnsureCompatibleOrThrow()
        {
            if (Environment.OSVersion.Platform != PlatformID.Win32NT)
                throw new SetupException("unsupported_os", InstallConstants.AppName + " requires Windows 10/11 (64-bit).");

            if (!Environment.Is64BitOperatingSystem)
                throw new SetupException("unsupported_arch", "64-bit Windows 10/11 is required.");

            Version v = Environment.OSVersion.Version;
            // Read true Windows build number from CurrentVersion registry in case manifest compat kicks in
            int build = v.Build;
            int major = v.Major;
            try
            {
                using (RegistryKey cv = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion"))
                {
                    if (cv != null)
                    {
                        object bObj = cv.GetValue("CurrentBuildNumber") ?? cv.GetValue("CurrentBuild");
                        int parsed;
                        if (bObj != null && int.TryParse(Convert.ToString(bObj), out parsed))
                            build = parsed;
                        object mObj = cv.GetValue("CurrentMajorVersionNumber");
                        if (mObj != null)
                            major = Convert.ToInt32(mObj);
                    }
                }
            }
            catch { }

            if (major < 10 || (major == 10 && build < 17763))
                throw new SetupException("unsupported_windows_build", "Windows 10 build 17763+ or Windows 11 (64-bit) is required (detected build " + build + ").");
        }
    }

    internal static class RegistryState
    {
        public static void DetectInstalled(out string version, out string installLocation, out bool isAllUsers)
        {
            version = null;
            installLocation = null;
            isAllUsers = false;

            RegistryHive[] hives = new RegistryHive[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine };
            for (int i = 0; i < hives.Length; i++)
            {
                RegistryView[] views = new RegistryView[] { RegistryView.Registry64, RegistryView.Default };
                for (int v = 0; v < views.Length; v++)
                {
                    try
                    {
                        using (RegistryKey baseKey = RegistryKey.OpenBaseKey(hives[i], views[v]))
                        using (RegistryKey sub = baseKey.OpenSubKey(InstallConstants.UninstallSubkey, false))
                        {
                            if (sub == null) continue;
                            object verObj = sub.GetValue("DisplayVersion");
                            if (verObj == null) continue;
                            version = Convert.ToString(verObj).Trim();
                            object locObj = sub.GetValue("InstallLocation");
                            installLocation = locObj != null ? Convert.ToString(locObj).Trim() : null;
                            isAllUsers = (hives[i] == RegistryHive.LocalMachine);
                            return;
                        }
                    }
                    catch { }
                }
            }
        }

        public static void WriteInstallRegistration(string targetDir, string version, bool allUsers, long estimatedBytes)
        {
            RegistryHive hive = allUsers ? RegistryHive.LocalMachine : RegistryHive.CurrentUser;
            string uninstallerPath = Path.Combine(targetDir, InstallConstants.UninstallerExeName);
            string exePath = Path.Combine(targetDir, InstallConstants.AppExeName);

            using (RegistryKey baseKey = RegistryKey.OpenBaseKey(hive, RegistryView.Registry64))
            using (RegistryKey sub = baseKey.CreateSubKey(InstallConstants.UninstallSubkey))
            {
                if (sub == null)
                    throw new SetupException("registry_error", "Failed to create Windows Uninstall registration key.");

                sub.SetValue("DisplayName", InstallConstants.AppName, RegistryValueKind.String);
                sub.SetValue("DisplayVersion", version, RegistryValueKind.String);
                sub.SetValue("Publisher", InstallConstants.AppPublisher, RegistryValueKind.String);
                sub.SetValue("URLInfoAbout", InstallConstants.AppUrl, RegistryValueKind.String);
                sub.SetValue("HelpLink", InstallConstants.AppUrl + "/issues", RegistryValueKind.String);
                sub.SetValue("InstallLocation", targetDir, RegistryValueKind.String);
                sub.SetValue("DisplayIcon", exePath, RegistryValueKind.String);
                sub.SetValue("UninstallString", "\"" + uninstallerPath + "\" --uninstall", RegistryValueKind.String);
                sub.SetValue("QuietUninstallString", "\"" + uninstallerPath + "\" --uninstall --silent", RegistryValueKind.String);
                sub.SetValue("InstallDate", DateTime.Now.ToString("yyyyMMdd"), RegistryValueKind.String);
                sub.SetValue("EstimatedSize", (int)Math.Max(1024, estimatedBytes / 1024), RegistryValueKind.DWord);
                sub.SetValue("NoModify", 1, RegistryValueKind.DWord);
                sub.SetValue("NoRepair", 1, RegistryValueKind.DWord);
            }
        }

        public static void RemoveRegistration(bool removeStartupRunKey)
        {
            if (removeStartupRunKey)
            {
                try
                {
                    using (RegistryKey runKey = Registry.CurrentUser.OpenSubKey(InstallConstants.RunSubkey, true))
                    {
                        if (runKey != null)
                            runKey.DeleteValue(InstallConstants.RunValueName, false);
                    }
                }
                catch { }
            }

            RegistryHive[] hives = new RegistryHive[] { RegistryHive.CurrentUser, RegistryHive.LocalMachine };
            for (int i = 0; i < hives.Length; i++)
            {
                try
                {
                    using (RegistryKey baseKey = RegistryKey.OpenBaseKey(hives[i], RegistryView.Registry64))
                    {
                        baseKey.DeleteSubKeyTree(InstallConstants.UninstallSubkey, false);
                    }
                }
                catch { }
            }
        }
    }

    internal static class SecurityUrlHelper
    {
        public static void ConfigureTls()
        {
            try
            {
                // TLS 1.2 (3072) + TLS 1.3 (12288) on Windows 11/.NET 4.8+
                ServicePointManager.SecurityProtocol = (SecurityProtocolType)(3072 | 12288);
            }
            catch
            {
                try { ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; }
                catch { }
            }
        }

        public static Uri ValidateUrl(string rawUrl, SetupConfig config)
        {
            Uri uri;
            if (!Uri.TryCreate(rawUrl, UriKind.Absolute, out uri) || string.IsNullOrEmpty(uri.Host))
                throw new SetupException("untrusted_url", "Invalid URL: " + rawUrl);

            string scheme = uri.Scheme.ToLowerInvariant();
            string host = uri.Host.ToLowerInvariant();

            if (scheme == "https")
            {
                if (!config.AllowedHosts.Contains(host))
                    throw new SetupException("untrusted_host", "Blocked untrusted download host: " + host);
                return uri;
            }

            if (scheme == "http" && config.AllowHttpLocal && (host == "127.0.0.1" || host == "localhost"))
                return uri;

            throw new SetupException("insecure_scheme", "Blocked insecure or disallowed URL: " + rawUrl);
        }

        public static HttpWebResponse OpenValidatedGet(string rawUrl, SetupConfig config, string accept, ManualResetEvent cancelEvent)
        {
            ConfigureTls();
            Uri current = ValidateUrl(rawUrl, config);
            for (int hop = 0; hop < 6; hop++)
            {
                if (cancelEvent != null && cancelEvent.WaitOne(0))
                    throw new SetupException("cancelled", "Download cancelled by user.");

                HttpWebRequest req = (HttpWebRequest)WebRequest.Create(current);
                req.Method = "GET";
                req.AllowAutoRedirect = false;
                req.Timeout = config.TimeoutMs;
                req.ReadWriteTimeout = config.TimeoutMs;
                req.UserAgent = "G6KF-RGB-Setup/3.0.0";
                req.Accept = accept;

                HttpWebResponse resp = null;
                try
                {
                    resp = (HttpWebResponse)req.GetResponse();
                }
                catch (WebException wex)
                {
                    HttpWebResponse errResp = wex.Response as HttpWebResponse;
                    if (errResp != null)
                    {
                        int code = (int)errResp.StatusCode;
                        errResp.Close();
                        if (code == 403)
                            throw new SetupException("rate_limited", "GitHub API returned HTTP 403 (rate limited). Please try again shortly.");
                        if (code == 404)
                            throw new SetupException("not_found", "Release endpoint or asset not found (HTTP 404).");
                        throw new SetupException("http_error", "HTTP error " + code + " from server.");
                    }
                    throw new SetupException("network_error", "Unable to connect to GitHub Releases: " + wex.Message, wex);
                }

                int status = (int)resp.StatusCode;
                if (status == 301 || status == 302 || status == 303 || status == 307 || status == 308)
                {
                    string loc = resp.Headers["Location"];
                    resp.Close();
                    if (string.IsNullOrEmpty(loc))
                        throw new SetupException("redirect_error", "Server sent redirect without Location header.");
                    Uri nextUri = new Uri(current, loc);
                    current = ValidateUrl(nextUri.AbsoluteUri, config);
                    continue;
                }

                if (status >= 200 && status < 300)
                    return resp;

                resp.Close();
                throw new SetupException("http_error", "Unexpected HTTP status " + status + ".");
            }
            throw new SetupException("redirect_loop", "Too many HTTP redirects while contacting GitHub.");
        }
    }

    internal static class GitHubReleaseClient
    {
        public static ReleaseMetadata FetchLatestStable(SetupConfig config, ManualResetEvent cancelEvent)
        {
            string baseUrl = config.ApiBase.TrimEnd('/');
            string apiUrl = baseUrl + "/repos/" + config.Owner + "/" + config.Repo + "/releases?per_page=15";

            string jsonText;
            using (HttpWebResponse resp = SecurityUrlHelper.OpenValidatedGet(apiUrl, config, "application/vnd.github+json", cancelEvent))
            using (Stream st = resp.GetResponseStream())
            using (StreamReader sr = new StreamReader(st, Encoding.UTF8))
            {
                jsonText = sr.ReadToEnd();
            }

            JavaScriptSerializer js = new JavaScriptSerializer();
            ArrayList releases;
            try
            {
                releases = js.Deserialize<ArrayList>(jsonText);
            }
            catch (Exception ex)
            {
                throw new SetupException("invalid_json", "Invalid release metadata received from GitHub: " + ex.Message, ex);
            }

            if (releases == null || releases.Count == 0)
                throw new SetupException("no_releases", "No published releases found on GitHub.");

            List<Dictionary<string, object>> candidates = new List<Dictionary<string, object>>();
            for (int i = 0; i < releases.Count; i++)
            {
                Dictionary<string, object> rel = releases[i] as Dictionary<string, object>;
                if (rel == null) continue;
                bool draft = rel.ContainsKey("draft") && Convert.ToBoolean(rel["draft"]);
                bool pre = rel.ContainsKey("prerelease") && Convert.ToBoolean(rel["prerelease"]);
                if (draft) continue;
                if (pre && !config.IncludePrereleases) continue;
                candidates.Add(rel);
            }

            if (candidates.Count == 0)
                throw new SetupException("no_stable_release", "No stable non-prerelease release was found on GitHub.");

            candidates.Sort(delegate(Dictionary<string, object> a, Dictionary<string, object> b)
            {
                string ta = a.ContainsKey("tag_name") ? Convert.ToString(a["tag_name"]) : "0.0.0";
                string tb = b.ContainsKey("tag_name") ? Convert.ToString(b["tag_name"]) : "0.0.0";
                return VersionHelper.Compare(tb, ta);
            });

            Dictionary<string, object> selected = candidates[0];
            string tag = selected.ContainsKey("tag_name") ? Convert.ToString(selected["tag_name"]) : "";
            string title = selected.ContainsKey("name") ? Convert.ToString(selected["name"]) : tag;
            string htmlUrl = selected.ContainsKey("html_url") ? Convert.ToString(selected["html_url"]) : (InstallConstants.AppUrl + "/releases/tag/" + tag);
            string publishedAt = selected.ContainsKey("published_at") ? Convert.ToString(selected["published_at"]) : "";
            bool isPre = selected.ContainsKey("prerelease") && Convert.ToBoolean(selected["prerelease"]);

            ArrayList assets = selected.ContainsKey("assets") ? selected["assets"] as ArrayList : null;
            ReleaseAssetInfo exactPayloadAsset = null;
            ReleaseAssetInfo fallbackPayloadAsset = null;
            ReleaseAssetInfo checksumAsset = null;
            string expectedPayloadName = "G6KF_RGB_AppPayload_v" + tag.TrimStart('v', 'V') + ".zip";

            if (assets != null)
            {
                for (int i = 0; i < assets.Count; i++)
                {
                    Dictionary<string, object> item = assets[i] as Dictionary<string, object>;
                    if (item == null) continue;
                    string name = item.ContainsKey("name") ? Convert.ToString(item["name"]) : "";
                    string url = item.ContainsKey("browser_download_url") ? Convert.ToString(item["browser_download_url"]) : "";
                    long size = item.ContainsKey("size") ? Convert.ToInt64(item["size"]) : 0L;
                    if (string.IsNullOrEmpty(name) || string.IsNullOrEmpty(url)) continue;

                    SecurityUrlHelper.ValidateUrl(url, config);
                    ReleaseAssetInfo info = new ReleaseAssetInfo { Name = name, DownloadUrl = url, Size = size };
                    if (string.Equals(name, InstallConstants.ChecksumAssetName, StringComparison.OrdinalIgnoreCase))
                        checksumAsset = info;
                    else if (string.Equals(name, expectedPayloadName, StringComparison.OrdinalIgnoreCase))
                        exactPayloadAsset = info;
                    else if (InstallConstants.PayloadAssetRegex.IsMatch(name))
                        fallbackPayloadAsset = info;
                }
            }
            ReleaseAssetInfo payloadAsset = exactPayloadAsset ?? fallbackPayloadAsset;

            if (payloadAsset == null || checksumAsset == null)
            {
                List<string> missing = new List<string>();
                if (payloadAsset == null) missing.Add("G6KF_RGB_AppPayload_*.zip");
                if (checksumAsset == null) missing.Add(InstallConstants.ChecksumAssetName);
                throw new SetupException("missing_assets", "Release " + tag + " is missing required asset(s): " + string.Join(", ", missing.ToArray()));
            }

            ReleaseMetadata meta = new ReleaseMetadata();
            meta.TagName = tag;
            meta.Version = tag.TrimStart('v', 'V');
            meta.Title = title;
            meta.HtmlUrl = htmlUrl;
            meta.PublishedAt = publishedAt;
            meta.Prerelease = isPre;
            meta.PayloadAsset = payloadAsset;
            meta.ChecksumAsset = checksumAsset;
            return meta;
        }

        public static string ParseSha256Sums(string manifestText, string targetAssetName)
        {
            string[] lines = (manifestText ?? "").Split(new char[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < lines.Length; i++)
            {
                Match m = InstallConstants.ShaLineRegex.Match(lines[i]);
                if (!m.Success) continue;
                string digest = m.Groups[1].Value.ToLowerInvariant();
                string fname = Path.GetFileName(m.Groups[2].Value.Trim());
                if (string.Equals(fname, targetAssetName, StringComparison.OrdinalIgnoreCase))
                    return digest;
            }
            throw new SetupException("missing_checksum", InstallConstants.ChecksumAssetName + " does not include an entry for " + targetAssetName + ".");
        }
    }

    internal static class VerifiedDownloader
    {
        public delegate void DownloadProgressHandler(long downloaded, long total, double speedMbPerSec);

        public static string ComputeFileSha256(string path)
        {
            using (SHA256 sha = SHA256.Create())
            using (FileStream fs = File.OpenRead(path))
            {
                byte[] hash = sha.ComputeHash(fs);
                StringBuilder sb = new StringBuilder(64);
                for (int i = 0; i < hash.Length; i++)
                    sb.Append(hash[i].ToString("x2"));
                return sb.ToString();
            }
        }

        public static string DownloadFileWithRetry(
            ReleaseAssetInfo asset,
            string destPath,
            SetupConfig config,
            string accept,
            DownloadProgressHandler onProgress,
            ManualResetEvent cancelEvent)
        {
            string partPath = destPath + ".part";
            Exception lastErr = null;

            for (int attempt = 0; attempt <= config.MaxRetries; attempt++)
            {
                if (cancelEvent != null && cancelEvent.WaitOne(0))
                    throw new SetupException("cancelled", "Installation cancelled by user.");

                try { if (File.Exists(partPath)) File.Delete(partPath); } catch { }

                try
                {
                    using (HttpWebResponse resp = SecurityUrlHelper.OpenValidatedGet(asset.DownloadUrl, config, accept, cancelEvent))
                    using (Stream stream = resp.GetResponseStream())
                    {
                        long total = resp.ContentLength > 0 ? resp.ContentLength : asset.Size;
                        long downloaded = 0;
                        Stopwatch sw = Stopwatch.StartNew();
                        byte[] buf = new byte[config.ChunkSize];

                        using (FileStream fs = new FileStream(partPath, FileMode.Create, FileAccess.Write, FileShare.None))
                        {
                            while (true)
                            {
                                if (cancelEvent != null && cancelEvent.WaitOne(0))
                                    throw new SetupException("cancelled", "Installation cancelled by user.");

                                int read = stream.Read(buf, 0, buf.Length);
                                if (read <= 0) break;
                                fs.Write(buf, 0, read);
                                downloaded += read;
                                if (config.ThrottleMs > 0) Thread.Sleep(config.ThrottleMs);

                                if (onProgress != null)
                                {
                                    double secs = Math.Max(0.05, sw.Elapsed.TotalSeconds);
                                    double mbps = (downloaded / (1024.0 * 1024.0)) / secs;
                                    onProgress(downloaded, total, mbps);
                                }
                            }
                        }

                        if (total > 0 && downloaded != total)
                            throw new SetupException("incomplete_download", "Download was interrupted (" + downloaded + " of " + total + " bytes received).");
                    }

                    if (File.Exists(destPath)) File.Delete(destPath);
                    File.Move(partPath, destPath);
                    return destPath;
                }
                catch (SetupException ex)
                {
                    try { if (File.Exists(partPath)) File.Delete(partPath); } catch { }
                    lastErr = ex;
                    if (ex.Code == "cancelled" || ex.Code == "rate_limited" || ex.Code == "not_found" || ex.Code == "untrusted_host" || ex.Code == "insecure_scheme" || attempt >= config.MaxRetries)
                        throw;
                    Thread.Sleep(400 * (attempt + 1));
                }
                catch (Exception ex)
                {
                    try { if (File.Exists(partPath)) File.Delete(partPath); } catch { }
                    lastErr = ex;
                    if (attempt >= config.MaxRetries)
                        throw new SetupException("network_error", "Download failed: " + ex.Message, ex);
                    Thread.Sleep(400 * (attempt + 1));
                }
            }

            throw new SetupException("network_error", "Download failed: " + (lastErr != null ? lastErr.Message : "unknown error"));
        }
    }

    internal static class SafeZipExtractor
    {
        public delegate void ExtractProgressHandler(int current, int total, string currentEntry);

        public static long ExtractArchiveSafely(string zipPath, string extractDir, ExtractProgressHandler onProgress, ManualResetEvent cancelEvent)
        {
            if (Directory.Exists(extractDir))
                Directory.Delete(extractDir, true);
            Directory.CreateDirectory(extractDir);

            string canonicalRoot = Path.GetFullPath(extractDir);
            if (!canonicalRoot.EndsWith(Path.DirectorySeparatorChar.ToString()))
                canonicalRoot += Path.DirectorySeparatorChar;

            long totalBytes = 0;
            using (ZipArchive archive = ZipFile.OpenRead(zipPath))
            {
                int totalCount = archive.Entries.Count;
                for (int i = 0; i < totalCount; i++)
                {
                    if (cancelEvent != null && cancelEvent.WaitOne(0))
                        throw new SetupException("cancelled", "Installation cancelled by user.");

                    ZipArchiveEntry entry = archive.Entries[i];
                    string rel = entry.FullName.Replace('/', Path.DirectorySeparatorChar);
                    if (Path.IsPathRooted(rel))
                        throw new SetupException("unsafe_archive_path", "Blocked rooted archive path: " + entry.FullName);

                    string destFull = Path.GetFullPath(Path.Combine(canonicalRoot, rel));
                    if (!destFull.StartsWith(canonicalRoot, StringComparison.OrdinalIgnoreCase) &&
                        !string.Equals(destFull, canonicalRoot.TrimEnd(Path.DirectorySeparatorChar), StringComparison.OrdinalIgnoreCase))
                    {
                        throw new SetupException("unsafe_archive_path", "Blocked archive path traversal attempt: " + entry.FullName);
                    }

                    if (string.IsNullOrEmpty(entry.Name))
                    {
                        Directory.CreateDirectory(destFull);
                    }
                    else
                    {
                        string parent = Path.GetDirectoryName(destFull);
                        if (!string.IsNullOrEmpty(parent))
                            Directory.CreateDirectory(parent);
                        entry.ExtractToFile(destFull, true);
                        totalBytes += entry.Length;
                    }

                    if (onProgress != null)
                        onProgress(i + 1, totalCount, entry.FullName);
                }
            }
            return totalBytes;
        }
    }

    internal static class WindowsShortcutHelper
    {
        private static void CreateLnk(string lnkPath, string targetPath, string workingDir, string description, string iconLocation)
        {
            string dir = Path.GetDirectoryName(lnkPath);
            if (!string.IsNullOrEmpty(dir))
                Directory.CreateDirectory(dir);

            Type shellType = Type.GetTypeFromProgID("WScript.Shell");
            if (shellType == null)
                throw new SetupException("shortcut_error", "WScript.Shell COM automation is unavailable.");

            object shell = null;
            object sc = null;
            try
            {
                shell = Activator.CreateInstance(shellType);
                sc = shellType.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, shell, new object[] { lnkPath });
                Type scType = sc.GetType();
                scType.InvokeMember("TargetPath", BindingFlags.SetProperty, null, sc, new object[] { targetPath });
                scType.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, sc, new object[] { workingDir });
                scType.InvokeMember("Description", BindingFlags.SetProperty, null, sc, new object[] { description });
                scType.InvokeMember("IconLocation", BindingFlags.SetProperty, null, sc, new object[] { iconLocation });
                scType.InvokeMember("Save", BindingFlags.InvokeMethod, null, sc, null);
            }
            finally
            {
                if (sc != null && Marshal.IsComObject(sc)) Marshal.ReleaseComObject(sc);
                if (shell != null && Marshal.IsComObject(shell)) Marshal.ReleaseComObject(shell);
            }
        }

        public static void CreateShortcuts(string targetDir, bool allUsers, bool desktopShortcut)
        {
            string exePath = Path.Combine(targetDir, InstallConstants.AppExeName);
            string uninstPath = Path.Combine(targetDir, InstallConstants.UninstallerExeName);
            string programsRoot = Environment.GetFolderPath(
                allUsers ? Environment.SpecialFolder.CommonPrograms : Environment.SpecialFolder.Programs);
            string startDir = Path.Combine(programsRoot, InstallConstants.AppName);

            CreateLnk(
                Path.Combine(startDir, InstallConstants.AppName + ".lnk"),
                exePath,
                targetDir,
                "Control compatible laptop and keyboard RGB lighting",
                exePath + ",0");

            CreateLnk(
                Path.Combine(startDir, "Uninstall " + InstallConstants.AppName + ".lnk"),
                uninstPath,
                targetDir,
                "Uninstall " + InstallConstants.AppName,
                uninstPath + ",0");

            if (desktopShortcut)
            {
                string desktopRoot = Environment.GetFolderPath(
                    allUsers ? Environment.SpecialFolder.CommonDesktopDirectory : Environment.SpecialFolder.DesktopDirectory);
                CreateLnk(
                    Path.Combine(desktopRoot, InstallConstants.AppName + ".lnk"),
                    exePath,
                    targetDir,
                    InstallConstants.AppName,
                    exePath + ",0");
            }
        }

        public static void RemoveShortcuts()
        {
            Environment.SpecialFolder[] progFolders = new Environment.SpecialFolder[]
            {
                Environment.SpecialFolder.Programs,
                Environment.SpecialFolder.CommonPrograms
            };
            for (int i = 0; i < progFolders.Length; i++)
            {
                try
                {
                    string dir = Path.Combine(Environment.GetFolderPath(progFolders[i]), InstallConstants.AppName);
                    if (Directory.Exists(dir)) Directory.Delete(dir, true);
                }
                catch { }
            }

            Environment.SpecialFolder[] deskFolders = new Environment.SpecialFolder[]
            {
                Environment.SpecialFolder.DesktopDirectory,
                Environment.SpecialFolder.CommonDesktopDirectory
            };
            for (int i = 0; i < deskFolders.Length; i++)
            {
                try
                {
                    string lnk = Path.Combine(Environment.GetFolderPath(deskFolders[i]), InstallConstants.AppName + ".lnk");
                    if (File.Exists(lnk)) File.Delete(lnk);
                }
                catch { }
            }
        }
    }

    internal static class InstallOrchestrator
    {
        public delegate void StageReporter(ProgressReport report);
        public delegate bool InteractiveQuestion(string title, string message, bool defaultYes);

        public static void CleanupDirectoryWithRetry(string path)
        {
            if (string.IsNullOrEmpty(path)) return;
            for (int i = 0; i < 5; i++)
            {
                try
                {
                    if (!Directory.Exists(path)) return;
                    Directory.Delete(path, true);
                    return;
                }
                catch
                {
                    Thread.Sleep(60);
                }
            }
        }

        public static void StopRunningApplication()
        {
            Process[] procs = Process.GetProcessesByName("G6 KF RGB Control Centre");
            for (int i = 0; i < procs.Length; i++)
            {
                try
                {
                    procs[i].CloseMainWindow();
                    if (!procs[i].WaitForExit(1500))
                    {
                        procs[i].Kill();
                        procs[i].WaitForExit(3000);
                    }
                }
                catch { }
                finally { procs[i].Dispose(); }
            }
        }

        public static string ResolveTargetDir(SetupOptions opts, string existingLocation)
        {
            if (!string.IsNullOrEmpty(opts.InstallDir))
                return Path.GetFullPath(opts.InstallDir);
            if (!string.IsNullOrEmpty(existingLocation))
                return existingLocation;
            if (opts.AllUsers)
                return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), InstallConstants.AppName);
            return Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "Programs",
                InstallConstants.AppName);
        }

        private static void CopyDirectoryRecursive(string sourceDir, string destDir)
        {
            Directory.CreateDirectory(destDir);
            string[] files = Directory.GetFiles(sourceDir);
            for (int i = 0; i < files.Length; i++)
            {
                string destFile = Path.Combine(destDir, Path.GetFileName(files[i]));
                File.Copy(files[i], destFile, true);
            }
            string[] subdirs = Directory.GetDirectories(sourceDir);
            for (int i = 0; i < subdirs.Length; i++)
            {
                string subDest = Path.Combine(destDir, Path.GetFileName(subdirs[i]));
                CopyDirectoryRecursive(subdirs[i], subDest);
            }
        }

        public static string RunInstallPipeline(
            SetupConfig config,
            SetupOptions opts,
            StageReporter report,
            InteractiveQuestion askConfirm,
            ManualResetEvent cancelEvent,
            string tempDir)
        {
            CompatibilityChecker.EnsureCompatibleOrThrow();

            string installedVer;
            string existingLoc;
            bool installedAllUsers;
            RegistryState.DetectInstalled(out installedVer, out existingLoc, out installedAllUsers);

            bool targetAllUsers = opts.AllUsers || (!opts.CurrentUser && installedAllUsers);
            if (targetAllUsers && !CompatibilityChecker.IsAdmin())
                throw new SetupException("elevation_required", "Administrator permission is required for All-Users installation in Program Files.");

            string targetDir = ResolveTargetDir(opts, existingLoc);

            report(new ProgressReport
            {
                StageTitle = "Connecting to GitHub...",
                Subtitle = "Checking latest stable release for " + InstallConstants.AppName + "...",
                MetricText = "Querying github.com/" + config.Owner + "/" + config.Repo,
                DetailText = "Source: https://github.com/" + config.Owner + "/" + config.Repo + "/releases\r\n" +
                             "Destination: " + targetDir,
                Percent = 5
            });

            ReleaseMetadata release = GitHubReleaseClient.FetchLatestStable(config, cancelEvent);

            // Check upgrade/downgrade protection before downloading full payload
            if (!string.IsNullOrEmpty(installedVer))
            {
                int cmp = VersionHelper.Compare(installedVer, release.Version);
                if (cmp > 0 && !opts.AllowDowngrade)
                {
                    if (opts.Silent)
                        throw new SetupException("downgrade_blocked", "Blocked silent downgrade from v" + installedVer + " to v" + release.Version + " (pass /ALLOWDOWNGRADE to override).");
                    if (askConfirm == null || !askConfirm("Confirm Downgrade", "A newer version (v" + installedVer + ") is already installed.\r\n\r\nDo you want to downgrade to v" + release.Version + "?", false))
                        throw new SetupException("cancelled", "Downgrade cancelled by user.");
                }
            }

            Directory.CreateDirectory(tempDir);
            DriveInfo drv = new DriveInfo(Path.GetPathRoot(Path.GetFullPath(tempDir)));
            long needed = Math.Max(config.MinFreeBytes, release.PayloadAsset.Size * 3);
            if (drv.AvailableFreeSpace < needed)
                throw new SetupException("low_disk_space", "Insufficient disk space (" + (drv.AvailableFreeSpace / (1024 * 1024)) + " MB free).");

            // Download SHA256SUMS.txt into temporary directory
            string checksumPath = Path.Combine(tempDir, InstallConstants.ChecksumAssetName);
            VerifiedDownloader.DownloadFileWithRetry(release.ChecksumAsset, checksumPath, config, "text/plain", null, cancelEvent);
            string expectedSha = GitHubReleaseClient.ParseSha256Sums(File.ReadAllText(checksumPath, Encoding.UTF8), release.PayloadAsset.Name);
            release.ExpectedSha256 = expectedSha;

            // Download payload ZIP with real-time progress
            string zipPath = Path.Combine(tempDir, release.PayloadAsset.Name);
            double totalMb = release.PayloadAsset.Size > 0 ? (release.PayloadAsset.Size / (1024.0 * 1024.0)) : 0.0;
            string installAction = string.IsNullOrEmpty(installedVer)
                ? "Fresh install"
                : (VersionHelper.Compare(installedVer, release.Version) < 0
                    ? ("Upgrading v" + installedVer + " -> v" + release.Version)
                    : ("Updating v" + release.Version));

            VerifiedDownloader.DownloadFileWithRetry(
                release.PayloadAsset,
                zipPath,
                config,
                "application/octet-stream",
                delegate(long dl, long tot, double speed)
                {
                    double pct = tot > 0 ? Math.Min(100.0, (dl * 100.0) / tot) : 0.0;
                    double dlMb = dl / (1024.0 * 1024.0);
                    double totMbNow = tot > 0 ? (tot / (1024.0 * 1024.0)) : totalMb;
                    report(new ProgressReport
                    {
                        StageTitle = "Downloading application files...",
                        Subtitle = installAction + "  •  " + release.TagName + "  •  " + release.PayloadAsset.Name,
                        MetricText = string.Format("{0:0.0} MB / {1:0.0} MB   •   {2:0}%   •   {3:0.00} MB/s", dlMb, totMbNow, pct, speed),
                        DetailText = "Release Tag : " + release.TagName + "\r\n" +
                                     "Package     : " + release.PayloadAsset.Name + "\r\n" +
                                     "Destination : " + targetDir + "\r\n" +
                                     "User Data   : Preserved cleanly in %APPDATA%\\G6KF_RGB\\",
                        Percent = pct
                    });
                },
                cancelEvent);

            // Verify downloaded files (before extracting or executing anything)
            report(new ProgressReport
            {
                StageTitle = "Verifying downloaded files...",
                Subtitle = "Checking SHA-256 cryptographic signature against SHA256SUMS.txt...",
                MetricText = "100%   •   Computing SHA-256",
                DetailText = "Expected SHA-256 : " + expectedSha + "\r\n" +
                             "Package          : " + release.PayloadAsset.Name,
                Percent = 100
            });

            string actualSha = VerifiedDownloader.ComputeFileSha256(zipPath);
            if (!string.Equals(actualSha, expectedSha, StringComparison.OrdinalIgnoreCase))
            {
                try { if (File.Exists(zipPath)) File.Delete(zipPath); } catch { }
                throw new SetupException("checksum_mismatch", "SHA-256 verification failed! Expected " + expectedSha.Substring(0, 16) + "..., got " + actualSha.Substring(0, 16) + "...");
            }

            // Extract payload safely into staged temp subdir
            string extractDir = Path.Combine(tempDir, "extracted");
            long extractedBytes = SafeZipExtractor.ExtractArchiveSafely(
                zipPath,
                extractDir,
                delegate(int cur, int totalEntries, string entryName)
                {
                    double pct = totalEntries > 0 ? (cur * 100.0 / totalEntries) : 100.0;
                    report(new ProgressReport
                    {
                        StageTitle = "Extracting application files...",
                        Subtitle = "SHA-256 verified  •  Unpacking " + totalEntries + " verified files...",
                        MetricText = string.Format("{0:0}%   •   {1} / {2} items", pct, cur, totalEntries),
                        DetailText = "Extracting: " + entryName,
                        Percent = pct
                    });
                },
                cancelEvent);

            // Close any running app cleanly before overwriting files
            report(new ProgressReport
            {
                StageTitle = "Installing application...",
                Subtitle = "Installing " + InstallConstants.AppName + " v" + release.Version + "...",
                MetricText = "Closing running instances & copying files...",
                DetailText = "Installing into: " + targetDir + "\r\nExisting settings in %APPDATA%\\G6KF_RGB\\ remain untouched.",
                Percent = 70
            });

            StopRunningApplication();
            CopyDirectoryRecursive(extractDir, targetDir);

            // Remove legacy Inno uninstaller artifacts if upgrading from an older layout
            string oldUninsExe = Path.Combine(targetDir, "unins000.exe");
            string oldUninsDat = Path.Combine(targetDir, "unins000.dat");
            try { if (File.Exists(oldUninsExe)) File.Delete(oldUninsExe); } catch { }
            try { if (File.Exists(oldUninsDat)) File.Delete(oldUninsDat); } catch { }

            // Copy lightweight Setup EXE (< 300 KB) as built-in Uninstaller (no second installer needed)
            string selfExe = Assembly.GetExecutingAssembly().Location;
            string uninstDest = Path.Combine(targetDir, InstallConstants.UninstallerExeName);
            if (!string.Equals(Path.GetFullPath(selfExe), Path.GetFullPath(uninstDest), StringComparison.OrdinalIgnoreCase))
                File.Copy(selfExe, uninstDest, true);

            // Create Start Menu & optional Desktop shortcuts
            if (!opts.NoIcons)
            {
                report(new ProgressReport
                {
                    StageTitle = "Creating shortcuts...",
                    Subtitle = "Registering Start Menu" + (opts.CreateDesktopShortcut ? " and Desktop shortcuts..." : " shortcuts..."),
                    MetricText = "85%   •   Updating Windows shortcuts",
                    DetailText = "Executable: " + Path.Combine(targetDir, InstallConstants.AppExeName),
                    Percent = 85
                });
                WindowsShortcutHelper.CreateShortcuts(targetDir, targetAllUsers, opts.CreateDesktopShortcut);
            }

            // Finalize Uninstall registration & remove temporary files
            report(new ProgressReport
            {
                StageTitle = "Finalizing installation...",
                Subtitle = "Registering application with Windows & cleaning temporary files...",
                MetricText = "95%   •   Updating Installed Apps registry",
                DetailText = "Uninstall Key: " + InstallConstants.UninstallSubkey,
                Percent = 95
            });

            RegistryState.WriteInstallRegistration(targetDir, release.Version, targetAllUsers, extractedBytes);
            return targetDir;
        }

        public static bool RunUninstall(SetupOptions opts, InteractiveQuestion askConfirm, out string message)
        {
            string ver, loc;
            bool allUsers;
            RegistryState.DetectInstalled(out ver, out loc, out allUsers);

            if (string.IsNullOrEmpty(loc))
            {
                if (!string.IsNullOrEmpty(Assembly.GetExecutingAssembly().Location))
                    loc = Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location);
            }

            if (allUsers && !CompatibilityChecker.IsAdmin())
                throw new SetupException("elevation_required", "Administrator privileges are required to uninstall an All-Users installation.");

            if (!opts.Silent && askConfirm != null)
            {
                if (!askConfirm("Uninstall " + InstallConstants.AppName, "Remove " + InstallConstants.AppName + (ver != null ? (" v" + ver) : "") + " from this computer?\r\n\r\nSaved RGB presets and settings in %APPDATA%\\G6KF_RGB\\ are preserved by default.", true))
                {
                    message = "Uninstallation cancelled by user.";
                    return false;
                }
            }

            StopRunningApplication();
            WindowsShortcutHelper.RemoveShortcuts();
            RegistryState.RemoveRegistration(true);

            bool purgeData = opts.PurgeUserData;
            string appDataDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "G6KF_RGB");
            if (!purgeData && !opts.Silent && Directory.Exists(appDataDir) && askConfirm != null)
            {
                purgeData = askConfirm(
                    "Remove User Settings?",
                    "Do you also want to delete your saved RGB presets, schedules, and configuration in:\r\n" + appDataDir + "\r\n\r\nChoose No (recommended) to keep your settings.",
                    false);
            }
            if (purgeData && Directory.Exists(appDataDir))
            {
                try { Directory.Delete(appDataDir, true); } catch { }
            }

            string selfExe = Path.GetFullPath(Assembly.GetExecutingAssembly().Location);
            if (!string.IsNullOrEmpty(loc) && Directory.Exists(loc))
            {
                string[] files = Directory.GetFiles(loc, "*", SearchOption.AllDirectories);
                for (int i = 0; i < files.Length; i++)
                {
                    if (string.Equals(Path.GetFullPath(files[i]), selfExe, StringComparison.OrdinalIgnoreCase))
                        continue;
                    try { File.Delete(files[i]); } catch { }
                }
                string[] dirs = Directory.GetDirectories(loc);
                for (int i = 0; i < dirs.Length; i++)
                {
                    try { Directory.Delete(dirs[i], true); } catch { }
                }

                // Clean up Uninstall.exe and containing folder immediately after process exits
                try
                {
                    ProcessStartInfo psi = new ProcessStartInfo("cmd.exe", "/c ping -n 2 127.0.0.1 >nul & rmdir /s /q \"" + loc + "\"");
                    psi.CreateNoWindow = true;
                    psi.UseShellExecute = false;
                    psi.WindowStyle = ProcessWindowStyle.Hidden;
                    Process.Start(psi);
                }
                catch { }
            }

            message = InstallConstants.AppName + " was uninstalled cleanly.";
            return true;
        }
    }

    internal sealed class ModernProgressBar : Control
    {
        private double _value;

        public ModernProgressBar()
        {
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.UserPaint | ControlStyles.OptimizedDoubleBuffer, true);
            Height = 12;
        }

        public double Value
        {
            get { return _value; }
            set
            {
                double clamped = Math.Max(0.0, Math.Min(100.0, value));
                if (Math.Abs(_value - clamped) > 0.05)
                {
                    _value = clamped;
                    Invalidate();
                }
            }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            e.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle rect = new Rectangle(0, 0, Width - 1, Height - 1);
            using (SolidBrush trackBrush = new SolidBrush(ThemeTokens.Track))
            {
                e.Graphics.FillRectangle(trackBrush, rect);
            }

            int fillW = (int)Math.Round((Width - 1) * (_value / 100.0));
            if (fillW > 2)
            {
                Rectangle fillRect = new Rectangle(0, 0, fillW, Height - 1);
                using (LinearGradientBrush grad = new LinearGradientBrush(
                    new Point(0, 0),
                    new Point(Math.Max(fillW, 2), 0),
                    ThemeTokens.Accent,
                    ThemeTokens.Violet))
                {
                    e.Graphics.FillRectangle(grad, fillRect);
                }
            }
        }
    }

    internal sealed class InstallerForm : Form
    {
        private readonly SetupConfig _config;
        private readonly SetupOptions _opts;
        private readonly ManualResetEvent _cancelEvent = new ManualResetEvent(false);
        private readonly string _tempDir;
        private string _installedTargetDir;
        private bool _completed;
        private bool _capturedDownloading;
        private bool _capturedInstalling;

        private readonly Label _titleLbl;
        private readonly Label _taglineLbl;
        private readonly Label _stageLbl;
        private readonly Label _subtitleLbl;
        private readonly ModernProgressBar _progress;
        private readonly Label _metricsLbl;
        private readonly TextBox _detailsBox;
        private readonly Button _launchBtn;
        private readonly Button _actionBtn;

        public int ExitCode { get; private set; }

        public InstallerForm(SetupConfig config, SetupOptions opts)
        {
            _config = config;
            _opts = opts;
            _tempDir = Path.Combine(Path.GetTempPath(), "g6kf_setup_" + Guid.NewGuid().ToString("N").Substring(0, 8));
            ExitCode = 0;

            Text = InstallConstants.AppName + " — Setup";
            ClientSize = new Size(580, 412);
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            BackColor = ThemeTokens.Bg;
            ForeColor = ThemeTokens.Text;
            StartPosition = FormStartPosition.CenterScreen;
            Font = new Font("Segoe UI", 9.5f, FontStyle.Regular);
            try { Icon = Icon.ExtractAssociatedIcon(Assembly.GetExecutingAssembly().Location); } catch { }

            Panel header = new Panel { Dock = DockStyle.Top, Height = 78, BackColor = ThemeTokens.Header };
            Panel headerRule = new Panel { Dock = DockStyle.Bottom, Height = 1, BackColor = ThemeTokens.Border };
            header.Controls.Add(headerRule);

            _titleLbl = new Label
            {
                Text = InstallConstants.AppName,
                Font = new Font("Segoe UI", 15f, FontStyle.Bold),
                ForeColor = ThemeTokens.Text,
                AutoSize = true,
                UseMnemonic = false,
                Location = new Point(24, 14)
            };
            _taglineLbl = new Label
            {
                Text = "Automatic Windows Installer  •  Verified GitHub Release",
                Font = new Font("Segoe UI", 9f, FontStyle.Regular),
                ForeColor = ThemeTokens.Text3,
                AutoSize = true,
                UseMnemonic = false,
                Location = new Point(26, 46)
            };
            header.Controls.Add(_titleLbl);
            header.Controls.Add(_taglineLbl);

            Panel card = new Panel
            {
                Location = new Point(22, 96),
                Size = new Size(536, 240),
                BackColor = ThemeTokens.Card
            };
            card.Paint += delegate(object s, PaintEventArgs pe)
            {
                using (Pen p = new Pen(ThemeTokens.Border, 1))
                    pe.Graphics.DrawRectangle(p, 0, 0, card.Width - 1, card.Height - 1);
            };

            _stageLbl = new Label
            {
                Text = "Connecting to GitHub...",
                Font = new Font("Segoe UI", 11.5f, FontStyle.Bold),
                ForeColor = ThemeTokens.Text,
                UseMnemonic = false,
                Location = new Point(20, 16),
                Size = new Size(496, 30)
            };
            _subtitleLbl = new Label
            {
                Text = "Preparing installation...",
                Font = new Font("Segoe UI", 9f, FontStyle.Regular),
                ForeColor = ThemeTokens.Text2,
                UseMnemonic = false,
                Location = new Point(20, 48),
                Size = new Size(496, 22)
            };

            _progress = new ModernProgressBar { Location = new Point(20, 78), Size = new Size(496, 12), Value = 0 };
            _metricsLbl = new Label
            {
                Text = "",
                Font = new Font("Segoe UI", 9f, FontStyle.Bold),
                ForeColor = ThemeTokens.Accent,
                UseMnemonic = false,
                Location = new Point(20, 98),
                Size = new Size(496, 22)
            };

            Panel detailFrame = new Panel { Location = new Point(20, 126), Size = new Size(496, 94), BackColor = ThemeTokens.CardSub, Padding = new Padding(10, 8, 10, 8) };
            detailFrame.Paint += delegate(object s, PaintEventArgs pe)
            {
                using (Pen p = new Pen(ThemeTokens.Border, 1))
                    pe.Graphics.DrawRectangle(p, 0, 0, detailFrame.Width - 1, detailFrame.Height - 1);
            };
            _detailsBox = new TextBox
            {
                Dock = DockStyle.Fill,
                Multiline = true,
                ReadOnly = true,
                WordWrap = true,
                BorderStyle = BorderStyle.None,
                BackColor = ThemeTokens.CardSub,
                ForeColor = ThemeTokens.Text2,
                Font = new Font("Consolas", 8.5f, FontStyle.Regular),
                Text = "Source: https://github.com/" + _config.Owner + "/" + _config.Repo + "/releases"
            };
            detailFrame.Controls.Add(_detailsBox);

            card.Controls.Add(_stageLbl);
            card.Controls.Add(_subtitleLbl);
            card.Controls.Add(_progress);
            card.Controls.Add(_metricsLbl);
            card.Controls.Add(detailFrame);

            Panel footer = new Panel { Dock = DockStyle.Bottom, Height = 58, BackColor = ThemeTokens.Header };
            Panel footerRule = new Panel { Dock = DockStyle.Top, Height = 1, BackColor = ThemeTokens.Border };
            footer.Controls.Add(footerRule);

            _launchBtn = new Button
            {
                Text = "Launch application",
                Visible = false,
                UseMnemonic = false,
                Size = new Size(172, 34),
                Location = new Point(276, 13),
                FlatStyle = FlatStyle.Flat,
                BackColor = ThemeTokens.Accent,
                ForeColor = ThemeTokens.AccentText,
                Font = new Font("Segoe UI", 9f, FontStyle.Bold),
                Cursor = Cursors.Hand
            };
            _launchBtn.FlatAppearance.BorderSize = 0;
            _launchBtn.Click += delegate { OnLaunchClicked(); };

            _actionBtn = new Button
            {
                Text = "Cancel",
                UseMnemonic = false,
                Size = new Size(100, 34),
                Location = new Point(458, 13),
                FlatStyle = FlatStyle.Flat,
                BackColor = ThemeTokens.Field,
                ForeColor = ThemeTokens.Text,
                Font = new Font("Segoe UI", 9f, FontStyle.Regular),
                Cursor = Cursors.Hand
            };
            _actionBtn.FlatAppearance.BorderColor = ThemeTokens.Border;
            _actionBtn.FlatAppearance.BorderSize = 1;
            _actionBtn.Click += delegate { OnActionClicked(); };

            footer.Controls.Add(_launchBtn);
            footer.Controls.Add(_actionBtn);

            Controls.Add(card);
            Controls.Add(header);
            Controls.Add(footer);

            FormClosing += delegate { _cancelEvent.Set(); CleanupTemp(); };
            Shown += delegate { StartBackgroundInstall(); };
        }

        private void CaptureScreenshotIfRequested(string filename)
        {
            if (string.IsNullOrEmpty(_opts.ScreenshotDir)) return;
            try
            {
                Directory.CreateDirectory(_opts.ScreenshotDir);
                Application.DoEvents();
                using (Bitmap bmp = new Bitmap(Width, Height))
                {
                    DrawToBitmap(bmp, new Rectangle(0, 0, Width, Height));
                    bmp.Save(Path.Combine(_opts.ScreenshotDir, filename), System.Drawing.Imaging.ImageFormat.Png);
                }
            }
            catch { }
        }

        private void ApplyReport(ProgressReport r)
        {
            if (IsDisposed) return;
            if (InvokeRequired)
            {
                try { BeginInvoke((MethodInvoker)delegate { ApplyReport(r); }); } catch { }
                return;
            }

            _stageLbl.Text = r.StageTitle;
            _stageLbl.ForeColor = r.IsError ? ThemeTokens.Error : (r.IsSuccess ? ThemeTokens.Ok : ThemeTokens.Text);
            _subtitleLbl.Text = r.Subtitle;
            _metricsLbl.Text = r.MetricText;
            _metricsLbl.ForeColor = r.IsError ? ThemeTokens.Error : (r.IsSuccess ? ThemeTokens.Ok : ThemeTokens.Accent);
            _detailsBox.Text = r.DetailText;
            _progress.Value = r.Percent;

            if (r.StageTitle.StartsWith("Downloading") && !_capturedDownloading && r.Percent >= 45.0)
            {
                _capturedDownloading = true;
                CaptureScreenshotIfRequested("setup_downloading.png");
            }
            else if (r.StageTitle.StartsWith("Installing") && !_capturedInstalling)
            {
                _capturedInstalling = true;
                CaptureScreenshotIfRequested("setup_installing.png");
            }
        }

        private bool AskOnUiThread(string title, string message, bool defaultYes)
        {
            bool res = false;
            Invoke((MethodInvoker)delegate
            {
                DialogResult dr = MessageBox.Show(
                    this,
                    message,
                    title,
                    MessageBoxButtons.YesNo,
                    MessageBoxIcon.Question,
                    defaultYes ? MessageBoxDefaultButton.Button1 : MessageBoxDefaultButton.Button2);
                res = (dr == DialogResult.Yes);
            });
            return res;
        }

        private void StartBackgroundInstall()
        {
            Thread worker = new Thread(delegate()
            {
                try
                {
                    string targetDir = InstallOrchestrator.RunInstallPipeline(
                        _config,
                        _opts,
                        ApplyReport,
                        AskOnUiThread,
                        _cancelEvent,
                        _tempDir);

                    CleanupTemp();
                    _installedTargetDir = targetDir;
                    _completed = true;
                    ExitCode = 0;

                    if (!IsDisposed)
                    {
                        Invoke((MethodInvoker)delegate
                        {
                            ApplyReport(new ProgressReport
                            {
                                StageTitle = "Installation completed",
                                Subtitle = InstallConstants.AppName + " is ready to use.",
                                MetricText = "100%   •   Installed cleanly",
                                DetailText = "Installed Folder : " + targetDir + "\r\n" +
                                                   "Temporary Files  : Cleaned up automatically\r\n" +
                                                   "User Data        : Preserved safely",
                                Percent = 100,
                                IsSuccess = true
                            });
                            _launchBtn.Visible = true;
                            _actionBtn.Text = "Close";
                            _actionBtn.Enabled = true;
                            CaptureScreenshotIfRequested("setup_completed.png");
                            if (!string.IsNullOrEmpty(_opts.ScreenshotDir))
                                Close();
                        });
                    }
                }
                catch (SetupException sx)
                {
                    CleanupTemp();
                    ExitCode = sx.Code == "cancelled" ? 2 : 1;
                    ApplyReport(new ProgressReport
                    {
                        StageTitle = sx.Code == "cancelled" ? "Installation cancelled" : "Installation failed",
                        Subtitle = sx.Message,
                        MetricText = "Temporary files cleaned up.",
                        DetailText = "Error Code : " + sx.Code + "\r\nDetails    : " + sx.Message,
                        Percent = _progress.Value,
                        IsError = true
                    });
                    if (!IsDisposed)
                    {
                        try
                        {
                            Invoke((MethodInvoker)delegate
                            {
                                _completed = true;
                                _actionBtn.Text = "Close";
                                _actionBtn.Enabled = true;
                            });
                        }
                        catch { }
                    }
                }
                catch (Exception ex)
                {
                    CleanupTemp();
                    ExitCode = 1;
                    ApplyReport(new ProgressReport
                    {
                        StageTitle = "Installation failed",
                        Subtitle = ex.Message,
                        MetricText = "Temporary files cleaned up.",
                        DetailText = ex.ToString(),
                        Percent = _progress.Value,
                        IsError = true
                    });
                    if (!IsDisposed)
                    {
                        try
                        {
                            Invoke((MethodInvoker)delegate
                            {
                                _completed = true;
                                _actionBtn.Text = "Close";
                                _actionBtn.Enabled = true;
                            });
                        }
                        catch { }
                    }
                }
            });
            worker.IsBackground = true;
            worker.Start();
        }

        private void OnLaunchClicked()
        {
            if (!string.IsNullOrEmpty(_installedTargetDir))
            {
                string appExe = Path.Combine(_installedTargetDir, InstallConstants.AppExeName);
                if (File.Exists(appExe))
                {
                    try
                    {
                        ProcessStartInfo psi = new ProcessStartInfo(appExe);
                        psi.WorkingDirectory = _installedTargetDir;
                        psi.UseShellExecute = true;
                        Process.Start(psi);
                    }
                    catch { }
                }
            }
            Close();
        }

        private void OnActionClicked()
        {
            if (_completed)
            {
                Close();
                return;
            }
            _cancelEvent.Set();
            _actionBtn.Enabled = false;
            _subtitleLbl.Text = "Cancelling and cleaning up temporary files...";
        }

        private void CleanupTemp()
        {
            InstallOrchestrator.CleanupDirectoryWithRetry(_tempDir);
        }
    }

    internal static class Program
    {
        private static SetupOptions ParseArgs(string[] args)
        {
            SetupOptions o = new SetupOptions();
            for (int i = 0; i < args.Length; i++)
            {
                string a = args[i] ?? "";
                string up = a.ToUpperInvariant();
                if (a == "--check-only") o.CheckOnly = true;
                else if (a == "--silent" || up == "/SILENT" || up == "/VERYSILENT") o.Silent = true;
                else if (a == "--json") o.Json = true;
                else if (a == "--include-prerelease") o.IncludePrerelease = true;
                else if (up == "/ALLUSERS") o.AllUsers = true;
                else if (up == "/CURRENTUSER") o.CurrentUser = true;
                else if (up == "/NOICONS") o.NoIcons = true;
                else if (up == "/ALLOWDOWNGRADE" || a == "--allow-downgrade") o.AllowDowngrade = true;
                else if (up == "/PURGEUSERDATA" || a == "--purge-user-data") o.PurgeUserData = true;
                else if (a == "--uninstall") o.Uninstall = true;
                else if (a == "--launch") o.RelaunchApp = true;
                else if (up.StartsWith("/TASKS=")) o.CreateDesktopShortcut = a.IndexOf("desktopicon", StringComparison.OrdinalIgnoreCase) >= 0;
                else if (up.StartsWith("/DIR=")) o.InstallDir = a.Substring(5).Trim('"');
                else if (a == "--install-dir" && i + 1 < args.Length) o.InstallDir = args[++i];
                else if (a == "--capture-screenshots" && i + 1 < args.Length) o.ScreenshotDir = args[++i];
                else if (a == "--test-localhost-port" && i + 1 < args.Length) int.TryParse(args[++i], out o.TestLocalhostPort);
            }
            return o;
        }

        private static SetupConfig BuildConfig(SetupOptions opts)
        {
            SetupConfig cfg = new SetupConfig();
            cfg.IncludePrereleases = opts.IncludePrerelease;
            if (!string.IsNullOrEmpty(opts.ScreenshotDir))
                cfg.ThrottleMs = 2; // smooth capture on loopback without delaying 50+ MB payload
            if (opts.TestLocalhostPort > 0)
            {
                cfg.ApiBase = "http://127.0.0.1:" + opts.TestLocalhostPort;
                cfg.AllowHttpLocal = true;
                cfg.AllowedHosts.Clear();
                cfg.AllowedHosts.Add("127.0.0.1");
                cfg.AllowedHosts.Add("localhost");
            }
            return cfg;
        }

        private static void EmitJson(Dictionary<string, object> payload)
        {
            JavaScriptSerializer js = new JavaScriptSerializer();
            Console.WriteLine(js.Serialize(payload));
        }

        private static int RunCheckOnly(SetupConfig config, SetupOptions opts)
        {
            try
            {
                CompatibilityChecker.EnsureCompatibleOrThrow();
                string installedVer, installLoc;
                bool isAllUsers;
                RegistryState.DetectInstalled(out installedVer, out installLoc, out isAllUsers);

                ReleaseMetadata rel = GitHubReleaseClient.FetchLatestStable(config, null);
                using (WebClient wc = new WebClient()) { }
                string tmpSums = Path.Combine(Path.GetTempPath(), "g6kf_chk_" + Guid.NewGuid().ToString("N") + ".txt");
                try
                {
                    VerifiedDownloader.DownloadFileWithRetry(rel.ChecksumAsset, tmpSums, config, "text/plain", null, null);
                    rel.ExpectedSha256 = GitHubReleaseClient.ParseSha256Sums(File.ReadAllText(tmpSums, Encoding.UTF8), rel.PayloadAsset.Name);
                }
                finally
                {
                    try { if (File.Exists(tmpSums)) File.Delete(tmpSums); } catch { }
                }

                if (opts.Json)
                {
                    Dictionary<string, object> obj = new Dictionary<string, object>();
                    obj["ok"] = true;
                    obj["tag"] = rel.TagName;
                    obj["version"] = rel.Version;
                    obj["installed_version"] = installedVer;
                    obj["install_location"] = installLoc;
                    obj["asset"] = rel.PayloadAsset.Name;
                    obj["asset_size"] = rel.PayloadAsset.Size;
                    obj["expected_sha256"] = rel.ExpectedSha256;
                    EmitJson(obj);
                }
                else
                {
                    Console.WriteLine("Latest stable: " + rel.TagName + " (" + rel.PayloadAsset.Name + ")");
                }
                return 0;
            }
            catch (SetupException sx)
            {
                if (opts.Json)
                {
                    Dictionary<string, object> err = new Dictionary<string, object>();
                    err["ok"] = false;
                    err["code"] = sx.Code;
                    err["error"] = sx.Message;
                    EmitJson(err);
                }
                else
                {
                    Console.Error.WriteLine("ERROR [" + sx.Code + "]: " + sx.Message);
                }
                return 1;
            }
        }

        private static int RunHeadlessInstall(SetupConfig config, SetupOptions opts)
        {
            string tempDir = Path.Combine(Path.GetTempPath(), "g6kf_setup_" + Guid.NewGuid().ToString("N").Substring(0, 8));
            try
            {
                string installedDir = InstallOrchestrator.RunInstallPipeline(
                    config,
                    opts,
                    delegate { },
                    null,
                    null,
                    tempDir);

                if (opts.RelaunchApp)
                {
                    string exe = Path.Combine(installedDir, InstallConstants.AppExeName);
                    if (File.Exists(exe))
                        Process.Start(new ProcessStartInfo(exe) { WorkingDirectory = installedDir, UseShellExecute = true });
                }

                if (opts.Json)
                {
                    Dictionary<string, object> ok = new Dictionary<string, object>();
                    ok["ok"] = true;
                    ok["status"] = "succeeded";
                    ok["install_dir"] = installedDir;
                    EmitJson(ok);
                }
                return 0;
            }
            catch (SetupException sx)
            {
                if (opts.Json)
                {
                    Dictionary<string, object> err = new Dictionary<string, object>();
                    err["ok"] = false;
                    err["status"] = sx.Code == "cancelled" ? "cancelled" : "failed";
                    err["code"] = sx.Code;
                    err["error"] = sx.Message;
                    EmitJson(err);
                }
                else
                {
                    Console.Error.WriteLine("ERROR [" + sx.Code + "]: " + sx.Message);
                }
                return sx.Code == "cancelled" ? 2 : 1;
            }
            catch (Exception ex)
            {
                if (opts.Json)
                {
                    Dictionary<string, object> err = new Dictionary<string, object>();
                    err["ok"] = false;
                    err["status"] = "failed";
                    err["error"] = ex.Message;
                    EmitJson(err);
                }
                return 1;
            }
            finally
            {
                InstallOrchestrator.CleanupDirectoryWithRetry(tempDir);
            }
        }

        private static int RunUninstallFlow(SetupOptions opts)
        {
            try
            {
                string msg;
                bool ok = InstallOrchestrator.RunUninstall(
                    opts,
                    delegate(string title, string text, bool defYes)
                    {
                        DialogResult dr = MessageBox.Show(
                            text,
                            title,
                            MessageBoxButtons.YesNo,
                            MessageBoxIcon.Question,
                            defYes ? MessageBoxDefaultButton.Button1 : MessageBoxDefaultButton.Button2);
                        return dr == DialogResult.Yes;
                    },
                    out msg);

                if (opts.Json)
                {
                    Dictionary<string, object> res = new Dictionary<string, object>();
                    res["ok"] = ok;
                    res["message"] = msg;
                    EmitJson(res);
                }
                else if (!opts.Silent && ok)
                {
                    MessageBox.Show(msg, InstallConstants.AppName + " Uninstall", MessageBoxButtons.OK, MessageBoxIcon.Information);
                }
                return ok ? 0 : 2;
            }
            catch (SetupException sx)
            {
                if (opts.Json)
                {
                    Dictionary<string, object> err = new Dictionary<string, object>();
                    err["ok"] = false;
                    err["code"] = sx.Code;
                    err["error"] = sx.Message;
                    EmitJson(err);
                }
                else if (!opts.Silent)
                {
                    MessageBox.Show(sx.Message, InstallConstants.AppName + " Uninstall", MessageBoxButtons.OK, MessageBoxIcon.Error);
                }
                return 1;
            }
        }

        [STAThread]
        public static int Main(string[] args)
        {
            NativeWin32.InitUiIdentity();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            SetupOptions opts = ParseArgs(args);
            if (opts.Uninstall)
                return RunUninstallFlow(opts);

            // Elevate proactively only if /ALLUSERS was explicitly requested without Administrator token
            if (opts.AllUsers && !CompatibilityChecker.IsAdmin())
            {
                try
                {
                    string joined = string.Join(" ", args);
                    ProcessStartInfo psi = new ProcessStartInfo(Assembly.GetExecutingAssembly().Location, joined);
                    psi.Verb = "runas";
                    psi.UseShellExecute = true;
                    Process child = Process.Start(psi);
                    child.WaitForExit();
                    return child.ExitCode;
                }
                catch
                {
                    return 2;
                }
            }

            SetupConfig cfg = BuildConfig(opts);
            if (opts.CheckOnly)
                return RunCheckOnly(cfg, opts);
            if (opts.Silent)
                return RunHeadlessInstall(cfg, opts);

            using (InstallerForm form = new InstallerForm(cfg, opts))
            {
                Application.Run(form);
                return form.ExitCode;
            }
        }
    }
}
