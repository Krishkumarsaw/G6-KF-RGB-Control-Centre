"""Generate portable archive and machine-readable SHA256SUMS.txt for release artifacts."""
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


def build_portable_zip(repo_root: Path, out_zip: Path) -> Path:
    onefile_exe = repo_root / 'dist' / 'G6 KF RGB Control Centre.exe'
    if not onefile_exe.exists():
        raise FileNotFoundError(f'Standalone EXE not found: {onefile_exe}')
    out_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(onefile_exe, arcname='G6 KF RGB Control Centre.exe')
        for doc_name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'DEVICE_COMPATIBILITY.md', 'README.md'):
            src = repo_root / doc_name
            if src.exists():
                zf.write(src, arcname=doc_name)
        guide = repo_root / 'INSTALLATION_GUIDE.md'
        if guide.exists():
            zf.write(guide, arcname='INSTALLATION_GUIDE.md')
    return out_zip


def write_sha256sums(
    release_dir: Path,
    filenames: list[str],
    extra_files: dict[str, Path] | None = None,
) -> Path:
    extra = extra_files or {}
    lines = []
    for name in filenames:
        candidate = extra.get(name) or (release_dir / name)
        if candidate.exists():
            lines.append(f'{sha256_file(candidate)}  {name}')
    out_path = release_dir / 'SHA256SUMS.txt'
    out_path.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description='Assemble portable zip and SHA256SUMS.txt')
    parser.add_argument('--repo-root', default='.', help='Repository root path')
    parser.add_argument('--release-dir', required=True, help='Target release directory')
    parser.add_argument('--offline-installer', default=None, help='Optional staged path to G6KF_RGB_Offline_Setup.exe')
    args = parser.parse_args()

    root = Path(args.repo_root).resolve()
    rel_dir = Path(args.release_dir).resolve()
    rel_dir.mkdir(parents=True, exist_ok=True)

    build_portable_zip(root, rel_dir / 'G6KF_RGB_Portable.zip')
    extra: dict[str, Path] = {}
    if args.offline_installer:
        extra['G6KF_RGB_Offline_Setup.exe'] = Path(args.offline_installer).resolve()

    manifest = write_sha256sums(
        rel_dir,
        [
            'G6KF_RGB_Offline_Setup.exe',
            'G6KF_RGB_Setup.exe',
            'G6KF_RGB_Portable.zip',
        ],
        extra_files=extra,
    )
    print(f'Generated manifest: {manifest}')
    print(manifest.read_text(encoding='utf-8'), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
