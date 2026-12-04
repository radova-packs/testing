from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path

from packers.extractor import PkgInfo, validate_staging_tree
from packers.metadata import PackageMetadata
from packers.utils import atomic_copy_file, normalize_dest_path, normalize_pkg_rel_path, resolve_safe_path, run_cmd


class RepackError(RuntimeError):
    """Raised when repacking or custom script execution fails."""


def _move_or_rename(staging_root: Path, src_rel: str, dst_rel: str) -> None:
    src = resolve_safe_path(staging_root, normalize_dest_path(src_rel), follow_symlinks=False)
    dst = resolve_safe_path(staging_root, normalize_dest_path(dst_rel), follow_symlinks=False)
    if not src.exists() and not src.is_symlink():
        raise RepackError(f"Rename source does not exist in package rootfs: {src_rel}")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        if dst.is_dir() and not dst.is_symlink():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    shutil.move(str(src), str(dst))


def _apply_from_source(
    source_dir: Path,
    staging_root: Path,
    mapping: dict[str, str],
    executable: bool = False,
) -> None:
    for src_rel, dst_rel in mapping.items():
        norm_src = normalize_pkg_rel_path(src_rel)
        norm_dst = normalize_dest_path(dst_rel)
        src_path = source_dir / Path(norm_src)
        if not src_path.exists():
            raise RepackError(f"Source file missing: {src_path}")
        dst_path = resolve_safe_path(staging_root, norm_dst, follow_symlinks=False)
        atomic_copy_file(src_path, dst_path, preserve_mode=True, follow_symlinks=False)
        if executable and not dst_path.is_symlink():
            mode = dst_path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH
            os.chmod(dst_path, mode)


def apply_repack(
    metadata: PackageMetadata,
    pkginfo: PkgInfo,
    staging_root: Path,
    archive_path: Path,
) -> Path:
    source_dir = metadata.source_dir
    if source_dir is None:
        raise RepackError("Metadata missing source_dir")

    for src_rel, dst_rel in metadata.binary_renames.items():
        _move_or_rename(staging_root, src_rel, dst_rel)
    _apply_from_source(source_dir, staging_root, metadata.binary_mappings, executable=True)

    for src_rel, dst_rel in metadata.service_renames.items():
        _move_or_rename(staging_root, src_rel, dst_rel)
    _apply_from_source(source_dir, staging_root, metadata.service_mappings, executable=False)

    _apply_from_source(source_dir, staging_root, metadata.asset_mappings, executable=False)
    _apply_from_source(source_dir, staging_root, metadata.config_mappings, executable=False)

    custom_script = source_dir / "scripts" / "repack.py"
    if custom_script.is_file():
        env = {
            "PACKAGE_NAME": metadata.name,
            "PACKAGE_VERSION": pkginfo.pkgver,
            "PACKAGE_SOURCE": str(archive_path),
            "PACKAGE_ROOT": str(staging_root),
            "PACKAGE_SOURCE_DIR": str(source_dir),
            "PACKAGE_ARCH": metadata.arch[0],
        }
        run_cmd(["python3", str(custom_script)], cwd=staging_root, env=env, check=True)

    validate_staging_tree(staging_root)
    return staging_root