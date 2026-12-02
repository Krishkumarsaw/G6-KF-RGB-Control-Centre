"""Automated unit and Windows E2E tests for the two-stage online & offline installer workflow."""
from __future__ import annotations

import hashlib
import http.server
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
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTALLER_DIR = REPO_ROOT / 'build' / 'installer'
RELEASE_DIR = REPO_ROOT / 'release' / 'v3.0.0'

if str(INSTALLER_DIR) not in sys.path:
    sys.path.insert(0, str(INSTALLER_DIR))

import online_bootstrapper as ob  # noqa: E402


def _find_iscc() -> Path | None:
    candidates = [
        Path(os.environ.get('LOCALAPPDATA', '')) / 'Programs' / 'Inno Setup 6' / 'ISCC.exe',
        Path(os.environ.get('ProgramFiles(x86)', '')) / 'Inno Setup 6' / 'ISCC.exe',
        Path(os.environ.get('ProgramFiles', '')) / 'Inno Setup 6' / 'ISCC.exe',
    ]
    for c in candidates:
        if c.is_file():
            return c
    which = shutil.which('iscc')
    return Path(which) if which else None


class _MockGitHubServer:
    """Thread-safe local HTTP mock simulating GitHub Releases API and asset downloads."""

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
                    self.send_header('Location', 'https://untrusted.example.invalid/evil.exe')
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


def _sample_releases(base_url: str) -> list[dict]:
    return [
        {
            'tag_name': 'v4.0.0-beta.1',
            'name': 'Beta 4.0.0',
            'draft': False,
            'prerelease': True,
            'published_at': '2026-12-03T00:00:00Z',
            'html_url': f'{base_url}/releases/v4.0.0-beta.1',
            'assets': [
                {'name': ob.OFFLINE_INSTALLER_ASSET, 'size': 12, 'browser_download_url': f'{base_url}/assets/beta.exe'},
                {'name': ob.CHECKSUM_ASSET, 'size': 80, 'browser_download_url': f'{base_url}/assets/SHA256SUMS.txt'},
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
                {'name': ob.OFFLINE_INSTALLER_ASSET, 'size': 12, 'browser_download_url': f'{base_url}/assets/draft.exe'},
                {'name': ob.CHECKSUM_ASSET, 'size': 80, 'browser_download_url': f'{base_url}/assets/SHA256SUMS.txt'},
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
                {'name': ob.OFFLINE_INSTALLER_ASSET, 'size': 0, 'browser_download_url': f'{base_url}/assets/{ob.OFFLINE_INSTALLER_ASSET}'},
                {'name': ob.CHECKSUM_ASSET, 'size': 0, 'browser_download_url': f'{base_url}/assets/{ob.CHECKSUM_ASSET}'},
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


class TestOnlineBootstrapperUnit(unittest.TestCase):
    def test_latest_stable_release_ignores_draft_and_prerelease(self):
        cfg = ob.BootstrapperConfig(allowed_hosts=frozenset({'127.0.0.1'}), allow_http_local=True)
        info = ob.select_latest_stable_release(_sample_releases('http://127.0.0.1:9999'), cfg)
        self.assertEqual(info.tag_name, 'v3.0.0')
        self.assertEqual(info.version, '3.0.0')
        self.assertFalse(info.prerelease)

    def test_include_prereleases_can_select_beta(self):
        cfg = ob.BootstrapperConfig(allowed_hosts=frozenset({'127.0.0.1'}), allow_http_local=True, include_prereleases=True)
        info = ob.select_latest_stable_release(_sample_releases('http://127.0.0.1:9999'), cfg)
        self.assertEqual(info.tag_name, 'v4.0.0-beta.1')

    def test_missing_assets_rejected_cleanly(self):
        cfg = ob.BootstrapperConfig(allowed_hosts=frozenset({'127.0.0.1'}), allow_http_local=True)
        releases = [{'tag_name': 'v2.0.0', 'draft': False, 'prerelease': False, 'assets': []}]
        with self.assertRaises(ob.BootstrapperError) as ctx:
            ob.select_latest_stable_release(releases, cfg)
        self.assertEqual(ctx.exception.code, 'missing_assets')

    def test_untrusted_host_and_http_downgrade_blocked(self):
        cfg = ob.BootstrapperConfig()
        with self.assertRaises(ob.BootstrapperError):
            ob.validate_download_url('http://github.com/a/b', cfg)
        with self.assertRaises(ob.BootstrapperError):
            ob.validate_download_url('https://evil.example.com/setup.exe', cfg)
        self.assertEqual(
            ob.validate_download_url('https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases', cfg),
            'https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases',
        )

    def test_system_compatibility_checks(self):
        ok, _ = ob.check_system_compatibility(os_name='nt', machine='AMD64', win_major=10, win_build=22631)
        self.assertTrue(ok)
        ok_old, msg_old = ob.check_system_compatibility(os_name='nt', machine='AMD64', win_major=10, win_build=10240)
        self.assertFalse(ok_old)
        self.assertIn('1809', msg_old)
        ok_x86, _ = ob.check_system_compatibility(os_name='nt', machine='x86', win_major=10, win_build=22631)
        self.assertFalse(ok_x86)

    def test_argument_forwarding_and_exit_code_classification(self):
        cmd = ob.build_offline_installer_command(
            Path(r'C:\Temp\G6KF_RGB_Offline_Setup.exe'),
            silent=True,
            install_dir=r'D:\Apps\G6KF',
            forwarded_args=['/ALLUSERS', '/TASKS=desktopicon', '--bogus-evil-flag'],
        )
        self.assertIn('/VERYSILENT', cmd)
        self.assertIn('/ALLUSERS', cmd)
        self.assertIn('/TASKS=desktopicon', cmd)
        self.assertIn(r'/DIR=D:\Apps\G6KF', cmd)
        self.assertNotIn('--bogus-evil-flag', cmd)

        self.assertEqual(ob.classify_installer_exit_code(0), 'succeeded')
        self.assertEqual(ob.classify_installer_exit_code(2), 'cancelled')
        self.assertEqual(ob.classify_installer_exit_code(5), 'cancelled')
        self.assertEqual(ob.classify_installer_exit_code(1), 'failed')

    def test_mock_server_downloads_both_files_retries_and_verifies_sha256(self):
        payload = b'MZ' + (b'G6KF_OFFLINE_INSTALLER_PAYLOAD_' * 4096)
        digest = hashlib.sha256(payload).hexdigest()
        sums = f'{digest}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')

        def factory(base_url: str):
            rels = _sample_releases(base_url)
            rels[2]['assets'][0]['size'] = len(payload)
            rels[2]['assets'][1]['size'] = len(sums)
            return rels

        with _MockGitHubServer(factory, {ob.OFFLINE_INSTALLER_ASSET: payload, ob.CHECKSUM_ASSET: sums}) as srv:
            srv.fail_once.add(ob.CHECKSUM_ASSET)
            srv.truncate_once.add(ob.OFFLINE_INSTALLER_ASSET)
            cfg = ob.BootstrapperConfig(
                api_base=f'http://127.0.0.1:{srv.port}',
                allowed_hosts=frozenset({'127.0.0.1', 'localhost'}),
                allow_http_local=True,
                min_free_bytes=1024,
                max_retries=2,
            )
            release = ob.fetch_latest_release(cfg)
            self.assertEqual(release.expected_sha256, digest)

            events: list[ob.ProgressSnapshot] = []
            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                out_file = ob.download_verified_installer(release, tmp_path, cfg, on_progress=events.append)
                self.assertTrue(out_file.exists())
                self.assertTrue((tmp_path / ob.CHECKSUM_ASSET).exists())
                self.assertEqual(out_file.read_bytes(), payload)
                self.assertEqual((tmp_path / ob.CHECKSUM_ASSET).read_bytes(), sums)
                self.assertTrue(any(e.stage == 'downloading' for e in events))
                self.assertTrue(any(e.stage == 'verifying' for e in events))

    def test_download_cancellation_aborts_cleanly_without_leaving_installer(self):
        payload = b'MZ' + (b'CANCELLABLE_DATA_' * 8192)
        digest = hashlib.sha256(payload).hexdigest()
        sums = f'{digest}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')

        def factory(base_url: str):
            rels = _sample_releases(base_url)
            rels[2]['assets'][0]['size'] = len(payload)
            rels[2]['assets'][1]['size'] = len(sums)
            return rels

        with _MockGitHubServer(factory, {ob.OFFLINE_INSTALLER_ASSET: payload, ob.CHECKSUM_ASSET: sums}) as srv:
            cfg = ob.BootstrapperConfig(
                api_base=f'http://127.0.0.1:{srv.port}',
                allowed_hosts=frozenset({'127.0.0.1', 'localhost'}),
                allow_http_local=True,
                chunk_size=1024,
                min_free_bytes=1024,
            )
            release = ob.fetch_latest_release(cfg, resolve_checksum=False)
            cancel_ev = threading.Event()

            def on_prog(_snap):
                cancel_ev.set()

            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                with self.assertRaises(ob.BootstrapperError) as ctx:
                    ob.download_verified_installer(release, tmp_path, cfg, on_progress=on_prog, cancel_event=cancel_ev)
                self.assertEqual(ctx.exception.code, 'cancelled')
                self.assertFalse((tmp_path / ob.OFFLINE_INSTALLER_ASSET).exists())
                self.assertFalse((tmp_path / f'{ob.OFFLINE_INSTALLER_ASSET}.part').exists())

    def test_corrupted_sha256_deleted_and_never_launches_installer(self):
        payload = b'MZ_REAL_BINARY' * 256
        wrong_digest = '0' * 64
        sums = f'{wrong_digest}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')

        with _MockGitHubServer(_sample_releases, {ob.OFFLINE_INSTALLER_ASSET: payload, ob.CHECKSUM_ASSET: sums}) as srv:
            cfg = ob.BootstrapperConfig(
                api_base=f'http://127.0.0.1:{srv.port}',
                allowed_hosts=frozenset({'127.0.0.1', 'localhost'}),
                allow_http_local=True,
                min_free_bytes=1024,
            )
            args = ob.parse_args(['--silent', '--json', '--test-localhost-port', str(srv.port)])
            with mock.patch.object(ob, 'launch_offline_installer') as launch_mock:
                rc = ob.run_headless(cfg, args)
                self.assertNotEqual(rc, 0)
                launch_mock.assert_not_called()

    def test_stage2_cleanup_and_exit_statuses_preserve_user_data(self):
        payload = b'MZ' + (b'VERIFIED_OFFLINE_' * 2048)
        digest = hashlib.sha256(payload).hexdigest()
        sums = f'{digest}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')

        def factory(base_url: str):
            rels = _sample_releases(base_url)
            rels[2]['assets'][0]['size'] = len(payload)
            rels[2]['assets'][1]['size'] = len(sums)
            return rels

        with _MockGitHubServer(factory, {ob.OFFLINE_INSTALLER_ASSET: payload, ob.CHECKSUM_ASSET: sums}) as srv:
            cfg = ob.BootstrapperConfig(
                api_base=f'http://127.0.0.1:{srv.port}',
                allowed_hosts=frozenset({'127.0.0.1', 'localhost'}),
                allow_http_local=True,
                min_free_bytes=1024,
            )
            with tempfile.TemporaryDirectory() as user_data_parent:
                user_data = Path(user_data_parent) / 'G6KF_RGB'
                user_data.mkdir()
                preset_file = user_data / 'presets.json'
                preset_file.write_text('{"keep": true}', encoding='utf-8')

                for sim_rc in (0, 2, 1):
                    seen_paths: list[Path] = []

                    def fake_launch(installer_path: Path, **_kwargs):
                        seen_paths.append(installer_path)
                        self.assertTrue(installer_path.exists())
                        self.assertTrue((installer_path.parent / ob.CHECKSUM_ASSET).exists())
                        return sim_rc

                    args = ob.parse_args(['--silent', '--install-dir', r'D:\Custom', '/ALLUSERS'])
                    with mock.patch.object(ob, 'launch_offline_installer', side_effect=fake_launch):
                        rc = ob.run_headless(cfg, args)
                    self.assertEqual(rc, sim_rc)
                    self.assertEqual(len(seen_paths), 1)
                    self.assertFalse(seen_paths[0].parent.exists(), 'Temp bootstrapper directory was not deleted after exit')
                self.assertTrue(preset_file.exists(), 'User data must never be deleted by bootstrapper cleanup')

    def test_untrusted_redirect_blocked(self):
        def redirect_factory(base_url: str):
            return [{
                'tag_name': 'v3.0.0',
                'draft': False,
                'prerelease': False,
                'assets': [
                    {'name': ob.OFFLINE_INSTALLER_ASSET, 'size': 10, 'browser_download_url': f'{base_url}/redirect-untrusted'},
                    {'name': ob.CHECKSUM_ASSET, 'size': 10, 'browser_download_url': f'{base_url}/assets/{ob.CHECKSUM_ASSET}'},
                ],
            }]

        sums = f'{"a" * 64}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')
        with _MockGitHubServer(redirect_factory, {ob.CHECKSUM_ASSET: sums}) as srv:
            cfg = ob.BootstrapperConfig(
                api_base=f'http://127.0.0.1:{srv.port}',
                allowed_hosts=frozenset({'127.0.0.1', 'localhost'}),
                allow_http_local=True,
                min_free_bytes=1024,
            )
            release = ob.fetch_latest_release(cfg)
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(ob.BootstrapperError) as ctx:
                    ob.download_verified_installer(release, Path(tmp), cfg)
                self.assertEqual(ctx.exception.code, 'untrusted_host')

    def test_network_unreachable_error(self):
        cfg = ob.BootstrapperConfig(
            api_base='http://127.0.0.1:9',
            allowed_hosts=frozenset({'127.0.0.1'}),
            allow_http_local=True,
            timeout_seconds=1.0,
            max_retries=0,
        )
        with self.assertRaises(ob.BootstrapperError) as ctx:
            ob.fetch_latest_release(cfg)
        self.assertEqual(ctx.exception.code, 'network_error')


@unittest.skipUnless(os.name == 'nt', 'Windows installer E2E requires Windows')
class TestBuiltInstallersE2E(unittest.TestCase):
    online_exe = RELEASE_DIR / 'G6KF_RGB_Setup.exe'

    @classmethod
    def setUpClass(cls):
        cls._backup_appdata_dir = None
        cls._had_appdata = False
        cls._appdata = Path(os.environ.get('APPDATA', '')) / 'G6KF_RGB'
        if cls._appdata.exists():
            cls._had_appdata = True
            cls._backup_appdata_dir = Path(tempfile.mkdtemp(prefix='g6kf_appdata_bak_'))
            shutil.copytree(cls._appdata, cls._backup_appdata_dir / 'G6KF_RGB', dirs_exist_ok=True)

        cls._temp_stage_dir = Path(tempfile.mkdtemp(prefix='g6kf_offline_stage_'))
        cls._offline_exe: Path | None = None
        cls._sums_bytes: bytes | None = None
        iscc = _find_iscc()
        iss = REPO_ROOT / 'build' / 'installer' / 'G6KF_RGB_Offline.iss'
        dist_app = REPO_ROOT / 'dist' / 'G6 KF RGB Control Centre' / 'G6 KF RGB Control Centre.exe'
        if iscc and iss.exists() and dist_app.exists():
            res = subprocess.run(
                [str(iscc), '/Q', '/DAppVersion=3.0.0', f'/O{cls._temp_stage_dir}', str(iss)],
                check=False,
                capture_output=True,
                text=True,
                timeout=120,
            )
            built = cls._temp_stage_dir / ob.OFFLINE_INSTALLER_ASSET
            if res.returncode == 0 and built.exists():
                cls._offline_exe = built
                digest = ob.verify_file_sha256(built, hashlib.sha256(built.read_bytes()).hexdigest())
                cls._sums_bytes = f'{digest}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')

    @classmethod
    def tearDownClass(cls):
        if cls._had_appdata and cls._backup_appdata_dir is not None:
            shutil.copytree(cls._backup_appdata_dir / 'G6KF_RGB', cls._appdata, dirs_exist_ok=True)
            shutil.rmtree(cls._backup_appdata_dir, ignore_errors=True)
        shutil.rmtree(cls._temp_stage_dir, ignore_errors=True)

    def _safe_uninstall(self, install_dir: Path, purge_user_data: bool = False):
        unins = install_dir / 'unins000.exe'
        if unins.exists():
            cmd = [str(unins), '/VERYSILENT', '/NORESTART']
            if purge_user_data:
                cmd.append('/PURGEUSERDATA')
            subprocess.run(cmd, check=False, timeout=90)
            time.sleep(0.5)
        shutil.rmtree(install_dir, ignore_errors=True)

    def test_release_folder_does_not_store_offline_installer_locally(self):
        self.assertFalse(
            (RELEASE_DIR / ob.OFFLINE_INSTALLER_ASSET).exists(),
            'G6KF_RGB_Offline_Setup.exe should be generated for release upload, not permanently stored locally.',
        )

    def test_offline_installer_fresh_launch_upgrade_downgrade_and_uninstall_preserve_data(self):
        if self._offline_exe is None:
            self.skipTest('Inno Setup ISCC.exe or dist/--onedir app unavailable in environment')

        import winreg

        install_dir = Path(tempfile.mkdtemp(prefix='g6kf_inst_test_'))
        target_dir = install_dir / 'Custom App Path'
        start_lnk = Path(os.environ['APPDATA']) / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs' / 'G6 KF RGB Control Centre' / 'G6 KF RGB Control Centre.lnk'
        sentinel_presets = self._appdata / 'presets.json'
        sentinel_payload = '{"presets": [{"name": "InstallerSentinel", "r": 12, "g": 34, "b": 56}]}'

        try:
            proc = subprocess.run(
                [str(self._offline_exe), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={target_dir}'],
                check=False,
                timeout=120,
            )
            self.assertEqual(proc.returncode, 0, 'Offline installer fresh install failed')

            app_exe = target_dir / 'G6 KF RGB Control Centre.exe'
            self.assertTrue(app_exe.exists())
            self.assertTrue((target_dir / '_internal' / 'python314.dll').exists())
            self.assertTrue((target_dir / '_internal' / 'tcl90.dll').exists())
            self.assertTrue((target_dir / '_internal' / 'tcl9tk90.dll').exists())
            self.assertTrue((target_dir / '_internal' / 'assets' / 'g6kf_icon.ico').exists())
            self.assertTrue((target_dir / 'LICENSE').exists())
            self.assertTrue((target_dir / 'THIRD_PARTY_NOTICES.md').exists())
            self.assertTrue((target_dir / 'unins000.exe').exists())
            self.assertTrue(start_lnk.exists(), f'Missing Start Menu shortcut: {start_lnk}')

            ver, loc = ob.detect_installed_version()
            self.assertEqual(ver, '3.0.0')
            self.assertIsNotNone(loc)

            env = {**os.environ, 'G6KF_NO_RELAUNCH': '1'}
            launched = subprocess.Popen([str(app_exe)], cwd=str(target_dir), env=env)
            try:
                time.sleep(2.5)
                self.assertIsNone(launched.poll(), 'Installed G6 KF RGB Control Centre.exe exited prematurely')
            finally:
                launched.terminate()
                launched.wait(timeout=10)

            self._appdata.mkdir(parents=True, exist_ok=True)
            sentinel_presets.write_text(sentinel_payload, encoding='utf-8')
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ob.UNINSTALL_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, '2.0.0')

            up_proc = subprocess.run(
                [str(self._offline_exe), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={target_dir}'],
                check=False,
                timeout=120,
            )
            self.assertEqual(up_proc.returncode, 0)
            self.assertEqual(sentinel_presets.read_text(encoding='utf-8'), sentinel_payload)
            ver_after, _ = ob.detect_installed_version()
            self.assertEqual(ver_after, '3.0.0')

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ob.UNINSTALL_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, '9.9.9')
            dg_blocked = subprocess.run(
                [str(self._offline_exe), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', f'/DIR={target_dir}'],
                check=False,
                timeout=60,
            )
            self.assertNotEqual(dg_blocked.returncode, 0)
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ob.UNINSTALL_SUBKEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, 'DisplayVersion', 0, winreg.REG_SZ, '3.0.0')

            self._safe_uninstall(target_dir, purge_user_data=False)
            self.assertFalse(app_exe.exists())
            self.assertFalse(start_lnk.exists())
            self.assertTrue(sentinel_presets.exists(), 'Uninstall should preserve %APPDATA%\\G6KF_RGB by default')
        finally:
            self._safe_uninstall(target_dir, purge_user_data=False)
            shutil.rmtree(install_dir, ignore_errors=True)
            if not self._had_appdata:
                shutil.rmtree(self._appdata, ignore_errors=True)

    def test_online_bootstrapper_two_stage_e2e_and_cleanup(self):
        if not self.online_exe.exists() or self._offline_exe is None or self._sums_bytes is None:
            self.skipTest('Online setup EXE or temporary offline build unavailable')

        offline_bytes = self._offline_exe.read_bytes()
        sums_bytes = self._sums_bytes

        def factory(base_url: str):
            rels = _sample_releases(base_url)
            rels[2]['assets'][0]['size'] = len(offline_bytes)
            rels[2]['assets'][1]['size'] = len(sums_bytes)
            return rels

        # Remove any pre-existing bootstrapper temp dirs so we can verify zero leftovers cleanly.
        temp_root = Path(tempfile.gettempdir())
        for stale in temp_root.glob('g6kf_setup_*'):
            shutil.rmtree(stale, ignore_errors=True)

        install_dir = Path(tempfile.mkdtemp(prefix='g6kf_online_e2e_'))
        target_dir = install_dir / 'OnlineInstalledApp'
        try:
            with _MockGitHubServer(
                factory,
                {ob.OFFLINE_INSTALLER_ASSET: offline_bytes, ob.CHECKSUM_ASSET: sums_bytes},
            ) as srv:
                chk = subprocess.run(
                    [str(self.online_exe), '--check-only', '--json', '--test-localhost-port', str(srv.port)],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                )
                self.assertEqual(chk.returncode, 0, chk.stderr)
                chk_data = json.loads(chk.stdout)
                self.assertTrue(chk_data['ok'])
                self.assertEqual(chk_data['tag'], 'v3.0.0')

                inst = subprocess.run(
                    [
                        str(self.online_exe),
                        '--silent',
                        '--json',
                        '--install-dir',
                        str(target_dir),
                        '/TASKS=desktopicon',
                        '--test-localhost-port',
                        str(srv.port),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=180,
                )
                self.assertEqual(inst.returncode, 0, inst.stderr or inst.stdout)
                inst_data = json.loads(inst.stdout)
                self.assertTrue(inst_data['ok'])
                self.assertEqual(inst_data['status'], 'succeeded')
                self.assertEqual(inst_data['installer_exit_code'], 0)
                self.assertTrue((target_dir / 'G6 KF RGB Control Centre.exe').exists())
                self.assertTrue((target_dir / '_internal' / 'tcl90.dll').exists())
                self.assertTrue((target_dir / '_internal' / 'engine' / 'ARCHITECTURE.md').exists())
                self.assertFalse((target_dir / '_internal' / 'CLEVO_KeyboardColour.exe').exists())
                self.assertFalse((target_dir / '_internal' / 'InsydeDCHU.dll').exists())
                self.assertIn(f'/assets/{ob.CHECKSUM_ASSET}', srv.requests)
                self.assertIn(f'/assets/{ob.OFFLINE_INSTALLER_ASSET}', srv.requests)
                self.assertEqual(list(temp_root.glob('g6kf_setup_*')), [], 'Stage 2 cleanup left temporary files behind')

                # Verify launched installed app works outside repository directory
                installed_app = target_dir / 'G6 KF RGB Control Centre.exe'
                launch_env = {**os.environ, 'G6KF_NO_RELAUNCH': '1'}
                proc = subprocess.Popen([str(installed_app)], cwd=str(target_dir), env=launch_env)
                try:
                    time.sleep(2.5)
                    self.assertIsNone(proc.poll(), 'Installed app launched outside dev repo exited prematurely')
                finally:
                    proc.terminate()
                    proc.wait(timeout=10)
        finally:
            self._safe_uninstall(target_dir, purge_user_data=False)
            shutil.rmtree(install_dir, ignore_errors=True)
            if not self._had_appdata:
                shutil.rmtree(self._appdata, ignore_errors=True)

    def test_online_bootstrapper_corrupted_checksum_blocks_stage2_e2e(self):
        if not self.online_exe.exists() or self._offline_exe is None:
            self.skipTest('Online setup EXE or temporary offline build unavailable')

        offline_bytes = self._offline_exe.read_bytes()
        bad_sums = f'{"f" * 64}  {ob.OFFLINE_INSTALLER_ASSET}\n'.encode('utf-8')

        def factory(base_url: str):
            rels = _sample_releases(base_url)
            rels[2]['assets'][0]['size'] = len(offline_bytes)
            rels[2]['assets'][1]['size'] = len(bad_sums)
            return rels

        install_dir = Path(tempfile.mkdtemp(prefix='g6kf_bad_sha_'))
        target_dir = install_dir / 'ShouldNotInstall'
        try:
            with _MockGitHubServer(
                factory,
                {ob.OFFLINE_INSTALLER_ASSET: offline_bytes, ob.CHECKSUM_ASSET: bad_sums},
            ) as srv:
                res = subprocess.run(
                    [
                        str(self.online_exe),
                        '--silent',
                        '--json',
                        '--install-dir',
                        str(target_dir),
                        '--test-localhost-port',
                        str(srv.port),
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=60,
                )
                self.assertNotEqual(res.returncode, 0)
                data = json.loads(res.stdout)
                self.assertFalse(data['ok'])
                self.assertEqual(data['code'], 'checksum_mismatch')
                self.assertFalse(target_dir.exists())
        finally:
            shutil.rmtree(install_dir, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
