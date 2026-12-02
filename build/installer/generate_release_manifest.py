"""Assemble the application payload ZIP and SHA256SUMS.txt, and audit lightweight Setup.exe."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import zipfile


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def build_app_payload_zip(repo_root: Path, out_zip: Path) -> Path:
    dist_dir = repo_root / 'dist' / 'G6 KF RGB Control Centre'
    app_exe = dist_dir / 'G6 KF RGB Control Centre.exe'
    if not app_exe.exists():
        raise FileNotFoundError(f'Built --onedir application not found: {app_exe}')

    out_zip.parent.mkdir(parents=True, exist_ok=True)
    added: set[str] = set()
    with zipfile.ZipFile(out_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for item in sorted(dist_dir.rglob('*')):
            if not item.is_file():
                continue
            rel = item.relative_to(dist_dir).as_posix()
            zf.write(item, arcname=rel)
            added.add(rel.lower())

        for doc_name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'DEVICE_COMPATIBILITY.md', 'README.md', 'INSTALLATION_GUIDE.md'):
            src = repo_root / doc_name
            if src.exists() and doc_name.lower() not in added:
                zf.write(src, arcname=doc_name)
                added.add(doc_name.lower())
    return out_zip


def audit_lightweight_setup_exe(setup_exe: Path, max_bytes: int = 2 * 1024 * 1024) -> None:
    if not setup_exe.exists():
        raise FileNotFoundError(f'Setup executable not found: {setup_exe}')
    size = setup_exe.stat().st_size
    if size > max_bytes:
        raise RuntimeError(f'{setup_exe.name} is too large ({size} bytes > {max_bytes}); payload may have leaked.')
    blob = setup_exe.read_bytes()
    for forbidden in (b'python314.dll', b'tcl90.dll', b'tcl9tk90.dll', b'CLEVO_KeyboardColour.exe', b'InsydeDCHU.dll', b'MEIPASS'):
        if forbidden in blob:
            raise RuntimeError(f'{setup_exe.name} contains unexpected runtime marker: {forbidden!r}')


def write_sha256sums(release_dir: Path, filenames: list[str]) -> Path:
    lines = []
    for name in filenames:
        candidate = release_dir / name
        if candidate.exists():
            lines.append(f'{sha256_file(candidate)}  {name}')
    out_path = release_dir / 'SHA256SUMS.txt'
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description='Assemble G6 KF RGB payload archive and SHA256SUMS.txt')
    parser.add_argument('--repo-root', default='.', help='Repository root path')
    parser.add_argument('--release-dir', required=True, help='Target release directory')
    parser.add_argument('--version', default='3.0.0', help='Release semantic version')
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    rel_dir = Path(args.release_dir).resolve()
    rel_dir.mkdir(parents=True, exist_ok=True)

    payload_name = f'G6KF_RGB_AppPayload_v{args.version}.zip'
    build_app_payload_zip(root, rel_dir / payload_name)
    audit_lightweight_setup_exe(rel_dir / 'G6KF_RGB_Setup.exe')

    manifest = write_sha256sums(
        rel_dir,
        [
            'G6KF_RGB_Setup.exe',
            payload_name,
        ],
    )
    print(f'Verified lightweight Setup.exe: {(rel_dir / "G6KF_RGB_Setup.exe").stat().st_size} bytes')
    print(f'Built payload ZIP: {payload_name} ({(rel_dir / payload_name).stat().st_size} bytes)')
    print(f'Generated manifest: {manifest}')
    print(manifest.read_text(encoding='utf-8'), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
