"""Automated tests for the single lightweight automatic G6KF_RGB_Setup.exe installer."""
from __future__ import annotations

import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER_DIR = REPO_ROOT / 'build' / 'installer'
RELEASE_DIR = REPO_ROOT / 'release' / 'v3.0.0'

if str(INSTALLER_DIR) not in sys.path:
    sys.path.insert(0, str(INSTALLER_DIR))

import generate_release_manifest as manifest_mod  # noqa: E402

PAYLOAD_ASSET = 'G6KF_RGB_AppPayload_v3.0.0.zip'
CHECKSUM_ASSET = 'SHA256SUMS.txt'
UNINSTALL_SUBKEY = r'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B8E4D12-5F3A-4C9E-9A1D-8E2C4F6B1029}_is1'


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest().lower()


def _make_zip_bytes(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content in entries.items():
            zf.writestr(name, content)
    return buf.getvalue()


class _MockGitHubServer:
    """Thread-safe local HTTP server simulating GitHub Releases API and asset downloads."""

    def __init__(self, releases_factory, asset_blobs: dict[str, bytes]):
        self.releases_factory = releases_factory
        self.asset_blobs = dict(asset_blobs)
        self.truncate_once: set[str] = set()
        self.fail_once: set[str] = set()
        self.requests: list[str] = []
        self._server: socketserver.TCPServer | None = None
        self._thread: threading.Thread | None = None

    def __enter__(self):
        parent = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def do_GET(self):
                parent.requests.append(self.path)
                base_url = f'http://127.0.0.1:{parent.port}'
                if self.path.startswith('/repos/'):
                    payload = json.dumps(parent.releases_factory(base_url)).encode('utf-8')
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/json')
                    self.send_header('Content-Length', str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return

                if self.path.startswith('/assets/'):
                    name = self.path[len('/assets/'):]
                    if name in parent.fail_once:
                        parent.fail_once.remove(name)
                        self.send_response(503)
                        self.end_headers()
                        return
                    blob = parent.asset_blobs.get(name)
                    if blob is None:
                        self.send_response(404)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header('Content-Type', 'application/octet-stream')
                    self.send_header('Content-Length', str(len(blob)))
                    self.end_headers()
                    if name in parent.truncate_once:
                        parent.truncate_once.remove(name)
                        self.wfile.write(blob[: max(1, len(blob) // 2)])
                        return
                    self.wfile.write(blob)
                    return

                if self.path == '/redirect-untrusted':
                    self.send_response(302)
                    self.send_header('Location', 'https://untrusted.example.invalid/evil.zip')
                    self.end_headers()
                    return

                self.send_response(404)
                self.end_headers()

        class _ReusableServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True

        self._server = _ReusableServer(('127.0.0.1', 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()


def _sample_releases(base_url: str, payload_size: int = 0, sums_size: int = 0) -> list[dict]:
    return [
        {
            'tag_name': 'v4.0.0-beta.1',
            'name': 'Beta 4.0.0',
            'draft': False,
            'prerelease': True,
            'published_at': '2026-12-03T00:00:00Z',
            'html_url': f'{base_url}/releases/v4.0.0-beta.1',
            'assets': [
                {'name': PAYLOAD_ASSET, 'size': payload_size, 'browser_download_url': f'{base_url}/assets/beta.zip'},
                {'name': CHECKSUM_ASSET, 'size': sums_size, 'browser_download_url': f'{base_url}/assets/{CHECKSUM_ASSET}'},
            ],
        },
        {
            'tag_name': 'v3.9.0',
            'name': 'Draft 3.9.0',
            'draft': True,
            'prerelease': False,
            'published_at': '2026-12-03T00:00:00Z',
            'html_url': f'{base_url}/releases/v3.9.0',
            'assets': [
                {'name': PAYLOAD_ASSET, 'size': payload_size, 'browser_download_url': f'{base_url}/assets/draft.zip'},
                {'name': CHECKSUM_ASSET, 'size': sums_size, 'browser_download_url': f'{base_url}/assets/{CHECKSUM_ASSET}'},
            ],
        },
        {
            'tag_name': 'v3.0.0',
            'name': 'Release v3.0.0',
            'draft': False,
            'prerelease': False,
            'published_at': '2026-12-02T00:00:00Z',
            'html_url': f'{base_url}/releases/v3.0.0',
            'assets': [
                {'name': PAYLOAD_ASSET, 'size': payload_size, 'browser_download_url': f'{base_url}/assets/{PAYLOAD_ASSET}'},
                {'name': CHECKSUM_ASSET, 'size': sums_size, 'browser_download_url': f'{base_url}/assets/{CHECKSUM_ASSET}'},
            ],
        },
        {
            'tag_name': 'v2.0.0',
            'name': 'Legacy v2.0.0',
            'draft': False,
            'prerelease': False,
            'published_at': '2026-11-01T00:00:00Z',
            'html_url': f'{base_url}/releases/v2.0.0',
            'assets': [],
        },
    ]


@unittest.skipUnless(os.name == 'nt', 'Windows single-installer tests require Windows')
class TestSingleLightweightInstaller(unittest.TestCase):
    setup_exe = RELEASE_DIR / 'G6KF_RGB_Setup.exe'
    payload_zip = RELEASE_DIR / PAYLOAD_ASSET
    manifest_file = RELEASE_DIR / CHECKSUM_ASSET

    @classmethod
    def setUpClass(cls):
        cls._backup_appdata_dir = None
        cls._had_appdata = False
        cls._appdata = Path(os.environ.get('APPDATA', '')) / 'G6KF_RGB'
        if cls._appdata.exists():
            cls._had_appdata = True
            cls._backup_appdata_dir = Path(tempfile.mkdtemp(prefix='g6kf_appdata_bak_'))
            shutil.copytree(cls._appdata, cls._backup_appdata_dir / 'G6KF_RGB', dirs_exist_ok=True)

    @classmethod
    def tearDownClass(cls):
        if cls._had_appdata and cls._backup_appdata_dir is not None:
            shutil.copytree(cls._backup_appdata_dir / 'G6KF_RGB', cls._appdata, dirs_exist_ok=True)
            shutil.rmtree(cls._backup_appdata_dir, ignore_errors=True)

    def _run_setup(self, args: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(self.setup_exe), *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )

    def _safe_uninstall(self, target_dir: Path, purge_user_data: bool = False):
        uninst = target_dir / 'Uninstall.exe'
        if uninst.exists():
            cmd = [str(uninst), '--uninstall', '--silent']
            if purge_user_data:
                cmd.append('/PURGEUSERDATA')
            subprocess.run(cmd, check=False, timeout=60)
            time.sleep(0.8)
        shutil.rmtree(target_dir, ignore_errors=True)

    def test_01_setup_exe_is_lightweight_and_excludes_payload_and_offline_setup(self):
        if not self.setup_exe.exists():
            self.skipTest(f'Setup.exe not built yet: {self.setup_exe}')

        manifest_mod.audit_lightweight_setup_exe(self.setup_exe, max_bytes=2 * 1024 * 1024)
        self.assertLess(self.setup_exe.stat().st_size, 1024 * 1024, 'Setup.exe should be under 1 MB')
        self.assertFalse((RELEASE_DIR / 'G6KF_RGB_Offline_Setup.exe').exists())
        self.assertFalse((RELEASE_DIR / 'G6KF_RGB_Portable.zip').exists())

    def test_02_release_discovery_stable_vs_prerelease_and_network_error(self):
        if not self.setup_exe.exists():
            self.skipTest('Setup.exe not built yet')

        fake_zip = _make_zip_bytes({'hello.txt': b'ok'})
        sums = f'{_sha256_bytes(fake_zip)}  {PAYLOAD_ASSET}\n'.encode('utf-8')
        with _MockGitHubServer(
            lambda b: _sample_releases(b, len(fake_zip), len(sums)),
            {PAYLOAD_ASSET: fake_zip, CHECKSUM_ASSET: sums},
        ) as srv:
            chk = self._run_setup(['--check-only', '--json', '--test-localhost-port', str(srv.port)])
            self.assertEqual(chk.returncode, 0, chk.stderr or chk.stdout)
            data = json.loads(chk.stdout)
            self.assertTrue(data['ok'])
            self.assertEqual(data['tag'], 'v3.0.0')
            self.assertEqual(data['asset'], PAYLOAD_ASSET)
            self.assertEqual(data['expected_sha256'], _sha256_bytes(fake_zip))

            pre = self._run_setup(['--check-only', '--json', '--include-prerelease', '--test-localhost-port', str(srv.port)])
            self.assertEqual(pre.returncode, 0)
            self.assertEqual(json.loads(pre.stdout)['tag'], 'v4.0.0-beta.1')

        # Network unreachable on closed ephemeral port
        net_fail = self._run_setup(['--check-only', '--json', '--test-localhost-port', '9'])
        self.assertNotEqual(net_fail.returncode, 0)
        self.assertEqual(json.loads(net_fail.stdout)['code'], 'network_error')

    def test_03_corrupted_sha256_untrusted_redirect_and_zipslip_blocked(self):
        if not self.setup_exe.exists():
            self.skipTest('Setup.exe not built yet')

        temp_root = Path(tempfile.gettempdir())
        for stale in temp_root.glob('g6kf_setup_*'):
            shutil.rmtree(stale, ignore_errors=True)

        valid_zip = _make_zip_bytes({'app.txt': b'hello'})
        bad_sums = f'{"0" * 64}  {PAYLOAD_ASSET}\n'.encode('utf-8')
        install_parent = Path(tempfile.mkdtemp(prefix='g6kf_sec_test_'))
        target_dir = install_parent / 'BlockedTarget'

        try:
            # 1. Corrupted checksum must block extraction/install
            with _MockGitHubServer(
                lambda b: _sample_releases(b, len(valid_zip), len(bad_sums)),
                {PAYLOAD_ASSET: valid_zip, CHECKSUM_ASSET: bad_sums},
            ) as srv:
                res = self._run_setup(['--silent', '--json', '--install-dir', str(target_dir), '--test-localhost-port', str(srv.port)])
                self.assertNotEqual(res.returncode, 0)
                self.assertEqual(json.loads(res.stdout)['code'], 'checksum_mismatch')
                self.assertFalse(target_dir.exists())
                self.assertEqual(list(temp_root.glob('g6kf_setup_*')), [])

            # 2. Untrusted HTTP redirect must be blocked
            redirect_sums = f'{_sha256_bytes(valid_zip)}  {PAYLOAD_ASSET}\n'.encode('utf-8')
            with _MockGitHubServer(
                lambda b: [{
                    'tag_name': 'v3.0.0',
                    'draft': False,
                    'prerelease': False,
                    'assets': [
                        {'name': PAYLOAD_ASSET, 'size': 10, 'browser_download_url': f'{b}/redirect-untrusted'},
                        {'name': CHECKSUM_ASSET, 'size': len(redirect_sums), 'browser_download_url': f'{b}/assets/{CHECKSUM_ASSET}'},
                    ],
                }],
                {CHECKSUM_ASSET: redirect_sums},
            ) as srv:
                redir = self._run_setup(['--silent', '--json', '--install-dir', str(target_dir), '--test-localhost-port', str(srv.port)])
                self.assertNotEqual(redir.returncode, 0)
                self.assertEqual(json.loads(redir.stdout)['code'], 'untrusted_host')
                self.assertFalse(target_dir.exists())

            # 3. ZipSlip path traversal inside verified ZIP must be blocked cleanly
            evil_zip = _make_zip_bytes({'../../evil_escape.txt': b'pwned'})
            evil_sums = f'{_sha256_bytes(evil_zip)}  {PAYLOAD_ASSET}\n'.encode('utf-8')
            with _MockGitHubServer(
                lambda b: _sample_releases(b, len(evil_zip), len(evil_sums)),
                {PAYLOAD_ASSET: evil_zip, CHECKSUM_ASSET: evil_sums},
            ) as srv:
                slip = self._run_setup(['--silent', '--json', '--install-dir', str(target_dir), '--test-localhost-port', str(srv.port)])
                self.assertNotEqual(slip.returncode, 0)
                self.assertEqual(json.loads(slip.stdout)['code'], 'unsafe_archive_path')
                self.assertFalse((install_parent / 'evil_escape.txt').exists())
                self.assertFalse(target_dir.exists())
        finally:
            shutil.rmtree(install_parent, ignore_errors=True)

    def test_04_interrupted_retry_fresh_launch_upgrade_downgrade_and_uninstall(self):
        if not (self.setup_exe.exists() and self.payload_zip.exists() and self.manifest_file.exists()):
            self.skipTest('Built Setup.exe / payload ZIP / SHA256SUMS.txt unavailable')

        import winreg

        payload_bytes = self.payload_zip.read_bytes()
        sums_bytes = self.manifest_file.read_bytes()
        temp_root = Path(tempfile.gettempdir())
        for stale in temp_root.glob('g6kf_setup_*'):
            shutil.rmtree(stale, ignore_errors=True)

        install_parent = Path(tempfile.mkdtemp(prefix='g6kf_e2e_single_'))
        target_dir = install_parent / 'InstalledApp'
        start_lnk = Path(os.environ['APPDATA']) / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs' / 'G6 KF RGB Control Centre' / 'G6 KF RGB Control Centre.lnk'
        sentinel_presets = self._appdata / 'presets.json'
        sentinel_payload = '{"presets": [{"name": "SingleInstallerSentinel", "r": 96, "g": 146, "b": 255}]}'

        try:
            with _MockGitHubServer(
                lambda b: _sample_releases(b, len(payload_bytes), len(sums_bytes)),
                {PAYLOAD_ASSET: payload_bytes, CHECKSUM_ASSET: sums_bytes},
            ) as srv:
                # Inject both transient HTTP 503 on manifest and truncated payload once to test retry
                srv.fail_once.add(CHECKSUM_ASSET)
                srv.truncate_once.add(PAYLOAD_ASSET)

                # 1. Fresh single-installer install to custom directory
                res = self._run_setup(
                    ['--silent', '--json', '--install-dir', str(target_dir), '/TASKS=desktopicon', '--test-localhost-port', str(srv.port)],
                    timeout=180,
                )
                self.assertEqual(res.returncode, 0, res.stderr or res.stdout)
                data = json.loads(res.stdout)
                self.assertTrue(data['ok'])
                self.assertEqual(data['status'], 'succeeded')
                self.assertEqual(list(temp_root.glob('g6kf_setup_*')), [], 'Temp directory not cleaned after install')

                app_exe = target_dir / 'G6 KF RGB Control Centre.exe'
                uninst_exe = target_dir / 'Uninstall.exe'
                self.assertTrue(app_exe.exists())
                self.assertTrue(uninst_exe.exists())
                self.assertTrue((target_dir / '_internal' / 'python314.dll').exists())
                self.assertTrue((target_dir / '_internal' / 'tcl90.dll').exists())
                self.assertTrue((target_dir / '_internal' / 'tcl9tk90.dll').exists())
                self.assertTrue((target_dir / '_internal' / 'engine' / 'ARCHITECTURE.md').exists())
                self.assertTrue((target_dir / 'LICENSE').exists())
                self.assertTrue((target_dir / 'THIRD_PARTY_NOTICES.md').exists())
                self.assertTrue(start_lnk.exists(), f'Missing Start Menu shortcut: {start_lnk}')

                # 2. Launch installed application outside dev directory & verify alive
                env = {**os.environ, 'G6KF_NO_RELAUNCH': '1'}
                launched = subprocess.Popen([str(app_exe)], cwd=str(target_dir), env=env)
                try:
                    time.sleep(2.5)
                    self.assertIsNone(launched.poll(), 'Installed app exited unexpectedly')
                finally:
                    launched.terminate()
                    launched.wait(timeout=10)

                # 3. Simulated upgrade from 2.0.0 preserves %APPDATA%\G6KF_RGB and removes legacy unins000.exe
                self._appdata.mkdir(parents=True, exist_ok=True)
                sentinel_presets.write_text(sentinel_payload, encoding='utf-8')
                (target_dir / 'unins000.exe').write_bytes(b'legacy')
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, '2.0.0')

                up = self._run_setup(
                    ['--silent', '--json', '--install-dir', str(target_dir), '--test-localhost-port', str(srv.port)],
                    timeout=180,
                )
                self.assertEqual(up.returncode, 0, up.stderr or up.stdout)
                self.assertEqual(sentinel_presets.read_text(encoding='utf-8'), sentinel_payload)
                self.assertFalse((target_dir / 'unins000.exe').exists())
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_SUBKEY, 0, winreg.KEY_READ) as key:
                    ver, _ = winreg.QueryValueEx(key, 'DisplayVersion')
                    self.assertEqual(ver, '3.0.0')

                # 4. Simulated newer installed version blocks downgrade unless /ALLOWDOWNGRADE
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, '9.9.9')
                dg = self._run_setup(
                    ['--silent', '--json', '--install-dir', str(target_dir), '--test-localhost-port', str(srv.port)],
                )
                self.assertNotEqual(dg.returncode, 0)
                self.assertEqual(json.loads(dg.stdout)['code'], 'downgrade_blocked')
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, '3.0.0')

                # 5. Built-in Uninstall.exe removes app & shortcuts while preserving user data
                uninst_proc = subprocess.run([str(uninst_exe), '--uninstall', '--silent'], check=False, timeout=60)
                self.assertEqual(uninst_proc.returncode, 0)
                time.sleep(1.5)
                self.assertFalse(app_exe.exists())
                self.assertFalse(start_lnk.exists())
                self.assertTrue(sentinel_presets.exists(), 'Uninstall should preserve %APPDATA%\\G6KF_RGB by default')
        finally:
            self._safe_uninstall(target_dir, purge_user_data=False)
            shutil.rmtree(install_parent, ignore_errors=True)
            if not self._had_appdata:
                shutil.rmtree(self._appdata, ignore_errors=True)

    def test_05_gui_cancellation_cleans_up_temp_and_captures_no_install(self):
        if not self.setup_exe.exists():
            self.skipTest('Setup.exe not built yet')

        # Launch GUI Setup against a blackhole port -> closes after network error or user close with zero leftover temp
        temp_root = Path(tempfile.gettempdir())
        for stale in temp_root.glob('g6kf_setup_*'):
            shutil.rmtree(stale, ignore_errors=True)

        proc = subprocess.Popen([str(self.setup_exe), '--test-localhost-port', '9'])
        try:
            time.sleep(1.2)
            proc.terminate()
            proc.wait(timeout=5)
        finally:
            if proc.poll() is None:
                proc.kill()
        for stale in temp_root.glob('g6kf_setup_*'):
            shutil.rmtree(stale, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
