"""G6 KF RGB Control Centre — Online Bootstrapper Installer (G6KF_RGB_Setup.exe).

Two-stage online installer workflow:
  Stage 1: Queries GitHub Releases API for the latest verified stable release,
           downloads G6KF_RGB_Offline_Setup.exe and SHA256SUMS.txt into a temporary
           directory while displaying progress and status, and verifies SHA-256.
  Stage 2: Launches the verified offline installer automatically, forwards supported
           installation arguments, waits for completion, reports success/cancel/failure,
           and deletes temporary installer/checksum files without touching user data.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

APP_NAME = 'G6 KF RGB Control Centre'
BOOTSTRAPPER_VERSION = '3.0.0'
GITHUB_OWNER = 'Krishkumarsaw'
GITHUB_REPO = 'G6-KF-RGB-Control-Centre'
OFFLINE_INSTALLER_ASSET = 'G6KF_RGB_Offline_Setup.exe'
CHECKSUM_ASSET = 'SHA256SUMS.txt'
UNINSTALL_SUBKEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B8E4D12-5F3A-4C9E-9A1D-8E2C4F6B1029}_is1'

TRUSTED_GITHUB_HOSTS = frozenset({
    'api.github.com',
    'github.com',
    'objects.githubusercontent.com',
    'release-assets.githubusercontent.com',
    'github-releases.githubusercontent.com',
})

SUPPORTED_INNO_EXACT_FLAGS = frozenset({
    '/SILENT',
    '/VERYSILENT',
    '/SUPPRESSMSGBOXES',
    '/NORESTART',
    '/ALLUSERS',
    '/CURRENTUSER',
    '/CLOSEAPPLICATIONS',
    '/NOCLOSEAPPLICATIONS',
    '/ALLOWDOWNGRADE',
    '/NOICONS',
})
SUPPORTED_INNO_PREFIXES = (
    '/DIR=',
    '/TASKS=',
    '/LOG=',
    '/GROUP=',
)

INNO_EXIT_CANCELLED = frozenset({2, 5})
SHA256_LINE_RE = re.compile(r'^\s*([0-9a-fA-F]{64})\s+[\*\s]?\s*(.+?)\s*$')


class BootstrapperError(RuntimeError):
    """Structured error raised when preflight, network, release, or checksum checks fail."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class BootstrapperConfig:
    owner: str = GITHUB_OWNER
    repo: str = GITHUB_REPO
    api_base: str = 'https://api.github.com'
    allowed_hosts: frozenset[str] = TRUSTED_GITHUB_HOSTS
    allow_http_local: bool = False
    include_prereleases: bool = False
    timeout_seconds: float = 30.0
    max_retries: int = 2
    chunk_size: int = 65536
    min_free_bytes: int = 120 * 1024 * 1024


@dataclass(frozen=True)
class ReleaseAsset:
    name: str
    url: str
    size: int


@dataclass(frozen=True)
class ReleaseInfo:
    tag_name: str
    version: str
    name: str
    html_url: str
    published_at: str
    body: str
    prerelease: bool
    installer_asset: ReleaseAsset
    checksum_asset: ReleaseAsset
    expected_sha256: str = ''


@dataclass(frozen=True)
class ProgressSnapshot:
    downloaded_bytes: int
    total_bytes: int
    percent: float
    speed_mbps: float
    stage: str


def parse_semver(raw: str) -> tuple[int, ...]:
    text = (raw or '').strip()
    if text.startswith(('v', 'V')):
        text = text[1:]
    core = text.split('-', 1)[0].split('+', 1)[0]
    parts = [int(p) for p in re.findall(r'\d+', core)]
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:4])


def compare_versions(left: str, right: str) -> int:
    a = parse_semver(left)
    b = parse_semver(right)
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def check_system_compatibility(
    os_name: str | None = None,
    machine: str | None = None,
    win_major: int | None = None,
    win_build: int | None = None,
) -> tuple[bool, str]:
    actual_os = os_name if os_name is not None else os.name
    actual_machine = (machine if machine is not None else platform.machine()).upper()
    if actual_os != 'nt':
        return False, 'G6 KF RGB Control Centre requires Windows 10/11 (64-bit).'
    if actual_machine not in ('AMD64', 'X86_64', 'ARM64'):
        return False, f'Unsupported CPU architecture: {actual_machine or "unknown"} (64-bit Windows required).'
    if win_major is None or win_build is None:
        if hasattr(sys, 'getwindowsversion'):
            ver = sys.getwindowsversion()
            win_major = ver.major if win_major is None else win_major
            win_build = ver.build if win_build is None else win_build
        else:
            win_major = 10
            win_build = 19041
    if win_major < 10 or (win_major == 10 and win_build < 17763):
        return False, f'Windows 10 version 1809+ (build 17763+) or Windows 11 is required (detected build {win_build}).'
    return True, f'Windows {win_major} (build {win_build}, {actual_machine})'


def detect_installed_version() -> tuple[str | None, str | None]:
    """Return (version, install_location) from Windows Uninstall registry if installed."""
    if os.name != 'nt':
        return None, None
    try:
        import winreg
    except ImportError:
        return None, None
    roots = (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE)
    for root in roots:
        for sam in (winreg.KEY_READ | getattr(winreg, 'KEY_WOW64_64KEY', 0), winreg.KEY_READ):
            try:
                key = winreg.OpenKey(root, UNINSTALL_SUBKEY, 0, sam)
            except OSError:
                continue
            try:
                ver, _ = winreg.QueryValueEx(key, 'DisplayVersion')
                try:
                    loc, _ = winreg.QueryValueEx(key, 'InstallLocation')
                except OSError:
                    loc = None
                return str(ver).strip(), (str(loc).strip() if loc else None)
            except OSError:
                continue
            finally:
                winreg.CloseKey(key)
    return None, None


def validate_download_url(url: str, config: BootstrapperConfig) -> str:
    parsed = urllib.parse.urlparse(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or '').lower()
    if not host:
        raise BootstrapperError('untrusted_url', f'URL has no hostname: {url}')
    if scheme == 'https':
        if host not in config.allowed_hosts:
            raise BootstrapperError('untrusted_host', f'Untrusted download host blocked: {host}')
        return url
    if scheme == 'http' and config.allow_http_local and host in ('127.0.0.1', 'localhost'):
        return url
    raise BootstrapperError('insecure_scheme', f'Blocked non-HTTPS or disallowed URL: {url}')


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, config: BootstrapperConfig):
        super().__init__()
        self.config = config

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        abs_url = urllib.parse.urljoin(req.full_url, newurl)
        validate_download_url(abs_url, self.config)
        return super().redirect_request(req, fp, code, msg, headers, abs_url)


def _build_opener(config: BootstrapperConfig) -> urllib.request.OpenerDirector:
    ctx = ssl.create_default_context()
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    if hasattr(ssl, 'TLSVersion'):
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    return urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=ctx),
        _SafeRedirectHandler(config),
    )


def _open_url(url: str, config: BootstrapperConfig, accept: str = '*/*', cancel_event: threading.Event | None = None):
    validate_download_url(url, config)
    opener = _build_opener(config)
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': f'G6KF-RGB-Setup/{BOOTSTRAPPER_VERSION}',
            'Accept': accept,
        },
    )
    last_exc: Exception | None = None
    for attempt in range(config.max_retries + 1):
        if cancel_event is not None and cancel_event.is_set():
            raise BootstrapperError('cancelled', 'Operation cancelled by user.')
        try:
            return opener.open(req, timeout=config.timeout_seconds)
        except urllib.error.HTTPError as exc:
            if exc.code == 403:
                raise BootstrapperError('rate_limited', f'GitHub API returned HTTP 403 ({exc.reason}). Please retry later or download manually from GitHub Releases.') from exc
            if exc.code == 404:
                raise BootstrapperError('not_found', f'Release endpoint or asset not found (HTTP 404): {url}') from exc
            if 500 <= exc.code < 600 and attempt < config.max_retries:
                last_exc = exc
                time.sleep(0.5 * (attempt + 1))
                continue
            raise BootstrapperError('http_error', f'Server returned HTTP {exc.code}: {exc.reason}') from exc
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError) as exc:
            last_exc = exc
            if attempt < config.max_retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise BootstrapperError('network_error', f'Unable to reach GitHub Releases: {exc}') from exc
    raise BootstrapperError('network_error', f'Request failed: {last_exc}')


def select_latest_stable_release(
    releases: list[dict],
    config: BootstrapperConfig,
) -> ReleaseInfo:
    if not isinstance(releases, list) or not releases:
        raise BootstrapperError('no_releases', 'No published releases found on GitHub.')

    candidates = []
    for rel in releases:
        if rel.get('draft'):
            continue
        if rel.get('prerelease') and not config.include_prereleases:
            continue
        candidates.append(rel)

    if not candidates:
        raise BootstrapperError('no_stable_release', 'No stable (non-draft, non-prerelease) release was found.')

    candidates.sort(key=lambda r: (parse_semver(str(r.get('tag_name', '0.0.0'))), str(r.get('published_at', ''))), reverse=True)
    selected = candidates[0]
    assets_raw = selected.get('assets') or []
    by_name: dict[str, ReleaseAsset] = {}
    for item in assets_raw:
        name = str(item.get('name') or '')
        url = str(item.get('browser_download_url') or '')
        size = int(item.get('size') or 0)
        if name and url:
            validate_download_url(url, config)
            by_name[name] = ReleaseAsset(name=name, url=url, size=size)

    tag = str(selected.get('tag_name') or '')
    installer = by_name.get(OFFLINE_INSTALLER_ASSET)
    checksums = by_name.get(CHECKSUM_ASSET)
    if installer is None or checksums is None:
        missing = [n for n in (OFFLINE_INSTALLER_ASSET, CHECKSUM_ASSET) if n not in by_name]
        raise BootstrapperError(
            'missing_assets',
            f'Latest stable release ({tag}) does not include required installer asset(s): {", ".join(missing)}. '
            f'Visit https://github.com/{config.owner}/{config.repo}/releases to check manual downloads.',
        )

    clean_version = tag.lstrip('vV')
    return ReleaseInfo(
        tag_name=tag,
        version=clean_version,
        name=str(selected.get('name') or tag),
        html_url=str(selected.get('html_url') or f'https://github.com/{config.owner}/{config.repo}/releases/tag/{tag}'),
        published_at=str(selected.get('published_at') or ''),
        body=str(selected.get('body') or ''),
        prerelease=bool(selected.get('prerelease')),
        installer_asset=installer,
        checksum_asset=checksums,
    )


def parse_sha256sums(manifest_text: str, target_filename: str = OFFLINE_INSTALLER_ASSET) -> str:
    for line in manifest_text.splitlines():
        m = SHA256_LINE_RE.match(line)
        if not m:
            continue
        digest, fname = m.group(1).lower(), Path(m.group(2).strip()).name
        if fname == target_filename:
            return digest
    raise BootstrapperError(
        'missing_checksum',
        f'Checksum manifest {CHECKSUM_ASSET} does not contain an entry for {target_filename}.',
    )


def fetch_latest_release(
    config: BootstrapperConfig,
    cancel_event: threading.Event | None = None,
    resolve_checksum: bool = True,
) -> ReleaseInfo:
    base = config.api_base.rstrip('/')
    releases_url = f'{base}/repos/{config.owner}/{config.repo}/releases?per_page=15'
    with _open_url(releases_url, config, accept='application/vnd.github+json', cancel_event=cancel_event) as resp:
        raw = resp.read().decode('utf-8')
    try:
        releases = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BootstrapperError('invalid_json', f'GitHub API returned invalid JSON: {exc}') from exc

    info = select_latest_stable_release(releases, config)
    if not resolve_checksum:
        return info

    with _open_url(info.checksum_asset.url, config, accept='text/plain', cancel_event=cancel_event) as resp:
        manifest_text = resp.read().decode('utf-8', errors='replace')
    expected = parse_sha256sums(manifest_text, info.installer_asset.name)
    return ReleaseInfo(
        tag_name=info.tag_name,
        version=info.version,
        name=info.name,
        html_url=info.html_url,
        published_at=info.published_at,
        body=info.body,
        prerelease=info.prerelease,
        installer_asset=info.installer_asset,
        checksum_asset=info.checksum_asset,
        expected_sha256=expected,
    )


def verify_file_sha256(path: Path, expected_hex: str) -> str:
    expected = expected_hex.strip().lower()
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise BootstrapperError('invalid_checksum_format', 'Expected SHA-256 hash is malformed.')
    h = hashlib.sha256()
    with path.open('rb') as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    actual = h.hexdigest().lower()
    if actual != expected:
        raise BootstrapperError(
            'checksum_mismatch',
            f'SHA-256 verification failed for downloaded installer (expected {expected[:16]}..., got {actual[:16]}...).',
        )
    return actual


def _download_asset_to_file(
    asset: ReleaseAsset,
    dest_path: Path,
    config: BootstrapperConfig,
    stage: str = 'downloading',
    accept: str = '*/*',
    on_progress=None,
    cancel_event: threading.Event | None = None,
) -> Path:
    part_path = dest_path.with_name(f'{dest_path.name}.part')
    last_err: Exception | None = None
    for attempt in range(config.max_retries + 1):
        if cancel_event is not None and cancel_event.is_set():
            raise BootstrapperError('cancelled', 'Download cancelled by user.')
        part_path.unlink(missing_ok=True)
        try:
            with _open_url(asset.url, config, accept=accept, cancel_event=cancel_event) as resp:
                hdr_len = resp.headers.get('Content-Length')
                total = int(hdr_len) if hdr_len and hdr_len.isdigit() else int(asset.size or 0)
                downloaded = 0
                started = time.monotonic()
                with part_path.open('wb') as out:
                    while True:
                        if cancel_event is not None and cancel_event.is_set():
                            raise BootstrapperError('cancelled', 'Download cancelled by user.')
                        buf = resp.read(config.chunk_size)
                        if not buf:
                            break
                        out.write(buf)
                        downloaded += len(buf)
                        elapsed = max(0.05, time.monotonic() - started)
                        speed_mbps = (downloaded / (1024.0 * 1024.0)) / elapsed
                        pct = (downloaded * 100.0 / total) if total > 0 else 0.0
                        if on_progress is not None:
                            on_progress(ProgressSnapshot(downloaded, total, min(100.0, pct), speed_mbps, stage))

                if total > 0 and downloaded != total:
                    raise BootstrapperError(
                        'incomplete_download',
                        f'Download was interrupted ({downloaded} of {total} bytes received).',
                    )
            if dest_path.exists():
                dest_path.unlink()
            part_path.replace(dest_path)
            return dest_path
        except BootstrapperError as exc:
            part_path.unlink(missing_ok=True)
            last_err = exc
            if exc.code in ('cancelled', 'rate_limited', 'not_found', 'untrusted_host', 'insecure_scheme') or attempt >= config.max_retries:
                raise
            time.sleep(0.5 * (attempt + 1))
        except (OSError, TimeoutError) as exc:
            part_path.unlink(missing_ok=True)
            last_err = exc
            if attempt >= config.max_retries:
                raise BootstrapperError('network_error', f'Download interrupted: {exc}') from exc
            time.sleep(0.5 * (attempt + 1))
    raise BootstrapperError('network_error', f'Download failed: {last_err}')


def download_verified_installer(
    release: ReleaseInfo,
    dest_dir: Path,
    config: BootstrapperConfig,
    on_progress=None,
    cancel_event: threading.Event | None = None,
) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    disk_usage = shutil.disk_usage(dest_dir)
    needed = max(config.min_free_bytes, int(release.installer_asset.size * 2.5))
    if disk_usage.free < needed:
        raise BootstrapperError('low_disk_space', f'Insufficient temporary disk space ({disk_usage.free // (1024 * 1024)} MB free).')

    # Stage 1A: Download SHA256SUMS.txt into temporary directory and parse expected digest.
    checksum_path = dest_dir / release.checksum_asset.name
    _download_asset_to_file(
        release.checksum_asset,
        checksum_path,
        config,
        stage='manifest',
        accept='text/plain',
        on_progress=None,
        cancel_event=cancel_event,
    )
    expected_sha256 = parse_sha256sums(
        checksum_path.read_text(encoding='utf-8', errors='replace'),
        release.installer_asset.name,
    )

    # Stage 1B: Download G6KF_RGB_Offline_Setup.exe with progress & retry.
    final_path = dest_dir / release.installer_asset.name
    _download_asset_to_file(
        release.installer_asset,
        final_path,
        config,
        stage='downloading',
        on_progress=on_progress,
        cancel_event=cancel_event,
    )

    # Stage 1C: Verify SHA-256 against downloaded SHA256SUMS.txt before Stage 2 launch.
    if on_progress is not None:
        size_now = final_path.stat().st_size
        on_progress(ProgressSnapshot(size_now, size_now, 100.0, 0.0, 'verifying'))

    try:
        verify_file_sha256(final_path, expected_sha256)
    except Exception:
        final_path.unlink(missing_ok=True)
        raise

    return final_path


def filter_supported_installer_args(raw_args: list[str] | None) -> list[str]:
    """Allowlist Inno Setup flags safely passed through Setup.exe to Offline Setup."""
    forwarded: list[str] = []
    for arg in raw_args or []:
        text = str(arg).strip()
        if not text:
            continue
        upper = text.upper()
        if upper in SUPPORTED_INNO_EXACT_FLAGS or any(upper.startswith(p) for p in SUPPORTED_INNO_PREFIXES):
            forwarded.append(text)
    return forwarded


def classify_installer_exit_code(returncode: int) -> str:
    if returncode == 0:
        return 'succeeded'
    if returncode in INNO_EXIT_CANCELLED:
        return 'cancelled'
    return 'failed'


def build_offline_installer_command(
    installer_path: Path,
    silent: bool = False,
    install_dir: str | None = None,
    forwarded_args: list[str] | None = None,
) -> list[str]:
    cmd = [str(installer_path)]
    extra = filter_supported_installer_args(forwarded_args)
    if silent:
        for flag in ('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'):
            if not any(a.upper() == flag for a in extra):
                cmd.append(flag)
    cmd.extend(extra)
    if install_dir and not any(a.upper().startswith('/DIR=') for a in extra):
        cmd.append(f'/DIR={install_dir}')
    return cmd


def launch_offline_installer(
    installer_path: Path,
    silent: bool = False,
    install_dir: str | None = None,
    forwarded_args: list[str] | None = None,
) -> int:
    cmd = build_offline_installer_command(
        installer_path,
        silent=silent,
        install_dir=install_dir,
        forwarded_args=forwarded_args,
    )
    proc = subprocess.run(cmd, check=False)
    return int(proc.returncode)


class BootstrapperApp:
    """Two-stage GUI bootstrapper: automatically downloads & verifies, then launches installer."""

    def __init__(self, config: BootstrapperConfig, args: argparse.Namespace):
        import tkinter as tk
        from tkinter import ttk

        self.tk = tk
        self.ttk = ttk
        self.config = config
        self.args = args
        self.cancel_event = threading.Event()
        self.release: ReleaseInfo | None = None
        self.installed_version: str | None = None
        self.temp_dir = Path(tempfile.mkdtemp(prefix='g6kf_setup_'))

        self.root = tk.Tk()
        self.root.title(f'{APP_NAME} — Online Setup')
        self.root.geometry('560x420')
        self.root.resizable(False, False)
        self.root.configure(bg='#0D1017')
        self._apply_icon()
        self._build_styles()
        self._build_layout()
        self.root.protocol('WM_DELETE_WINDOW', self._on_close)
        self.root.after(100, self._start_preflight)

    def _apply_icon(self):
        base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
        ico = base / 'assets' / 'g6kf_icon.ico'
        if ico.exists():
            try:
                self.root.iconbitmap(str(ico))
            except Exception:
                pass

    def _build_styles(self):
        style = self.ttk.Style(self.root)
        try:
            style.theme_use('clam')
        except Exception:
            pass
        style.configure('TProgressbar', troughcolor='#1A202C', background='#7C5CFF', thickness=12, borderwidth=0)

    def _build_layout(self):
        tk = self.tk
        ttk = self.ttk

        hdr = tk.Frame(self.root, bg='#131823', padx=24, pady=18)
        hdr.pack(fill='x')
        tk.Label(hdr, text=APP_NAME, fg='#F4F6FA', bg='#131823', font=('Segoe UI', 15, 'bold')).pack(anchor='w')
        tk.Label(hdr, text='Online Setup Bootstrapper  •  Stage 1: Download & Verify  →  Stage 2: Install', fg='#9AA4B8', bg='#131823', font=('Segoe UI', 9)).pack(anchor='w', pady=(2, 0))

        body = tk.Frame(self.root, bg='#0D1017', padx=24, pady=18)
        body.pack(fill='both', expand=True)

        self.status_var = tk.StringVar(value='Checking Windows compatibility and querying GitHub Releases...')
        self.detail_var = tk.StringVar(value=f'Source: https://github.com/{self.config.owner}/{self.config.repo}/releases')
        self.progress_var = tk.DoubleVar(value=0.0)
        self.metrics_var = tk.StringVar(value='')

        tk.Label(body, textvariable=self.status_var, fg='#F4F6FA', bg='#0D1017', font=('Segoe UI', 11, 'bold'), anchor='w', wraplength=500, justify='left').pack(fill='x')
        tk.Label(body, textvariable=self.detail_var, fg='#9AA4B8', bg='#0D1017', font=('Segoe UI', 9), anchor='w', wraplength=500, justify='left').pack(fill='x', pady=(8, 16))

        self.info_box = tk.Text(body, height=8, bg='#131823', fg='#CBD5E1', relief='flat', bd=0, padx=12, pady=10, font=('Consolas', 9), wrap='word')
        self.info_box.pack(fill='both', expand=True)
        self.info_box.configure(state='disabled')

        self.pbar = ttk.Progressbar(body, mode='determinate', maximum=100.0, variable=self.progress_var)
        self.pbar.pack(fill='x', pady=(14, 4))
        tk.Label(body, textvariable=self.metrics_var, fg='#9AA4B8', bg='#0D1017', font=('Segoe UI', 9), anchor='w').pack(fill='x')

        ftr = tk.Frame(self.root, bg='#131823', padx=24, pady=12)
        ftr.pack(fill='x')
        self.cancel_btn = tk.Button(
            ftr, text='Cancel', command=self._on_close,
            bg='#222A3A', fg='#E2E8F0', activebackground='#2D374B', activeforeground='#FFFFFF',
            relief='flat', padx=14, pady=6, font=('Segoe UI', 9), cursor='hand2',
        )
        self.cancel_btn.pack(side='right')

    def _set_info(self, text: str):
        self.info_box.configure(state='normal')
        self.info_box.delete('1.0', 'end')
        self.info_box.insert('1.0', text)
        self.info_box.configure(state='disabled')

    def _start_preflight(self):
        ok, compat_msg = check_system_compatibility()
        if not ok:
            self.status_var.set('System compatibility check failed')
            self.detail_var.set(compat_msg)
            self._set_info(compat_msg)
            self.cancel_btn.configure(text='Close')
            return
        self.installed_version, _ = detect_installed_version()
        threading.Thread(target=self._worker_fetch, args=(compat_msg,), daemon=True).start()

    def _worker_fetch(self, compat_msg: str):
        try:
            rel = fetch_latest_release(self.config, self.cancel_event)
            self.root.after(0, lambda: self._on_release_ready(rel, compat_msg))
        except BootstrapperError as exc:
            self.root.after(0, lambda e=exc: self._on_error(e.message))

    def _on_release_ready(self, rel: ReleaseInfo, compat_msg: str):
        self.release = rel
        size_mb = rel.installer_asset.size / (1024.0 * 1024.0)
        installed_line = self.installed_version or 'Not installed (fresh install)'
        mode_note = 'Installing'
        if self.installed_version:
            cmp = compare_versions(self.installed_version, rel.version)
            if cmp < 0:
                mode_note = f'Upgrading from v{self.installed_version}'
            elif cmp == 0:
                mode_note = f'Reinstalling v{rel.version}'

        self.status_var.set(f'Stage 1: Downloading {rel.installer_asset.name} ({rel.tag_name})...')
        self.detail_var.set(f'System: {compat_msg}  •  Installed: {installed_line}  •  Action: {mode_note}')
        self._set_info(
            f'Release Tag : {rel.tag_name}\n'
            f'Package     : {rel.installer_asset.name} ({size_mb:.2f} MB)\n'
            f'SHA-256     : {rel.expected_sha256}\n'
            f'Source URL  : {rel.html_url}\n\n'
            f'Downloading installer and SHA256SUMS.txt into temporary storage...'
        )
        threading.Thread(target=self._worker_download, daemon=True).start()

    def _worker_download(self):
        assert self.release is not None
        try:
            def on_prog(snap: ProgressSnapshot):
                self.root.after(0, lambda s=snap: self._update_progress(s))

            installer = download_verified_installer(
                self.release,
                self.temp_dir,
                self.config,
                on_progress=on_prog,
                cancel_event=self.cancel_event,
            )
            self.root.after(0, lambda p=installer: self._on_download_verified(p))
        except BootstrapperError as exc:
            self.root.after(0, lambda e=exc: self._on_error(e.message))

    def _update_progress(self, snap: ProgressSnapshot):
        self.progress_var.set(snap.percent)
        if snap.stage == 'verifying':
            self.status_var.set('Verifying SHA-256 checksum...')
            self.metrics_var.set('100.0%  •  Verifying offline installer against SHA256SUMS.txt')
        else:
            dl_mb = snap.downloaded_bytes / (1024.0 * 1024.0)
            tot_mb = snap.total_bytes / (1024.0 * 1024.0) if snap.total_bytes > 0 else 0.0
            self.metrics_var.set(f'{snap.percent:5.1f}%  •  {dl_mb:.2f} / {tot_mb:.2f} MB  •  {snap.speed_mbps:.2f} MB/s')

    def _on_download_verified(self, installer_path: Path):
        self.status_var.set('Stage 2: SHA-256 verified! Running offline installer...')
        self.metrics_var.set('Waiting for G6KF_RGB_Offline_Setup.exe to finish...')
        self.cancel_btn.configure(state='disabled')
        if self.args.no_launch:
            self._cleanup_temp()
            self.cancel_btn.configure(text='Close', state='normal')
            return
        threading.Thread(target=self._worker_launch, args=(installer_path,), daemon=True).start()

    def _worker_launch(self, installer_path: Path):
        try:
            rc = launch_offline_installer(
                installer_path,
                silent=False,
                install_dir=self.args.install_dir,
                forwarded_args=getattr(self.args, 'forwarded_args', None),
            )
        finally:
            self._cleanup_temp()
        self.root.after(0, lambda code=rc: self._on_installer_finished(code))

    def _on_installer_finished(self, returncode: int):
        self._cleanup_temp()
        outcome = classify_installer_exit_code(returncode)
        if outcome == 'succeeded':
            self.status_var.set('Installation succeeded!')
            self.metrics_var.set('Temporary setup files cleaned up. User settings preserved.')
        elif outcome == 'cancelled':
            self.status_var.set('Installation was cancelled')
            self.metrics_var.set('Temporary setup files cleaned up. No changes completed.')
        else:
            self.status_var.set(f'Installation failed (exit code {returncode})')
            self.metrics_var.set('Temporary setup files cleaned up. Check Windows setup log for details.')
        self.cancel_btn.configure(text='Finish', state='normal')

    def _on_error(self, message: str):
        self._cleanup_temp()
        self.status_var.set('Setup could not continue')
        self.detail_var.set(message)
        self.metrics_var.set('Temporary download files cleaned up.')
        self.cancel_btn.configure(text='Close', state='normal')

    def _cleanup_temp(self):
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _on_close(self):
        self.cancel_event.set()
        self._cleanup_temp()
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def run_headless(config: BootstrapperConfig, args: argparse.Namespace) -> int:
    ok, compat_msg = check_system_compatibility()
    if not ok:
        if args.json:
            print(json.dumps({'ok': False, 'status': 'failed', 'error': compat_msg}))
        else:
            print(f'ERROR: {compat_msg}', file=sys.stderr)
        return 2

    installed_ver, install_loc = detect_installed_version()
    temp_dir = Path(tempfile.mkdtemp(prefix='g6kf_setup_'))
    try:
        release = fetch_latest_release(config)
        if args.check_only:
            payload = {
                'ok': True,
                'tag': release.tag_name,
                'version': release.version,
                'installed_version': installed_ver,
                'install_location': install_loc,
                'asset': release.installer_asset.name,
                'expected_sha256': release.expected_sha256,
            }
            print(json.dumps(payload, indent=2) if args.json else f'Latest stable: {release.tag_name} ({release.installer_asset.name})')
            return 0

        installer_path = download_verified_installer(release, temp_dir, config)
        if args.no_launch:
            if args.json:
                print(json.dumps({'ok': True, 'status': 'verified', 'tag': release.tag_name, 'expected_sha256': release.expected_sha256}))
            else:
                print(f'Downloaded and verified: {installer_path.name}')
            return 0

        rc = launch_offline_installer(
            installer_path,
            silent=bool(args.silent),
            install_dir=args.install_dir,
            forwarded_args=getattr(args, 'forwarded_args', None),
        )
        outcome = classify_installer_exit_code(rc)
        if args.json:
            print(json.dumps({'ok': rc == 0, 'status': outcome, 'tag': release.tag_name, 'installer_exit_code': rc}))
        else:
            print(f'Installation {outcome} (exit code {rc}).')
        return rc
    except BootstrapperError as exc:
        status = 'cancelled' if exc.code == 'cancelled' else 'failed'
        if args.json:
            print(json.dumps({'ok': False, 'status': status, 'code': exc.code, 'error': exc.message}))
        else:
            print(f'ERROR [{exc.code}]: {exc.message}', file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def build_config_from_args(args: argparse.Namespace) -> BootstrapperConfig:
    if args.test_localhost_port:
        port = int(args.test_localhost_port)
        return BootstrapperConfig(
            api_base=f'http://127.0.0.1:{port}',
            allowed_hosts=frozenset({'127.0.0.1', 'localhost'}),
            allow_http_local=True,
            include_prereleases=bool(args.include_prerelease),
        )
    return BootstrapperConfig(include_prereleases=bool(args.include_prerelease))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f'{APP_NAME} Online Setup Bootstrapper')
    parser.add_argument('--check-only', action='store_true', help='Query latest stable release without downloading')
    parser.add_argument('--silent', action='store_true', help='Run bootstrapper silently without GUI')
    parser.add_argument('--no-launch', action='store_true', help='Download and verify only; clean temp without launching installer')
    parser.add_argument('--include-prerelease', action='store_true', help='Allow pre-release builds when selecting latest release')
    parser.add_argument('--install-dir', default=None, help='Optional custom target installation folder')
    parser.add_argument('--json', action='store_true', help='Emit machine-readable JSON output in CLI modes')
    parser.add_argument('--test-localhost-port', type=int, default=None, help=argparse.SUPPRESS)
    args, unknown = parser.parse_known_args(argv)
    args.forwarded_args = filter_supported_installer_args(unknown)
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config = build_config_from_args(args)
    if args.silent or args.check_only or args.json:
        return run_headless(config, args)
    app = BootstrapperApp(config, args)
    app.run()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
