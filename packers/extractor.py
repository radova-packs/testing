from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from packers.utils import resolve_safe_path, run_cmd


class ExtractionError(RuntimeError):
    """Raised when package extraction or validation fails."""


@dataclass
class PkgInfo:
    pkgname: str = ""
    pkgver: str = ""
    pkgdesc: str = ""
    arch: str = ""
    licenses: list[str] = field(default_factory=list)
    depends: list[str] = field(default_factory=list)
    provides: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    replaces: list[str] = field(default_factory=list)


def parse_pkginfo(pkginfo_path: Path) -> PkgInfo:
    if not pkginfo_path.is_file():
        raise ExtractionError(f".PKGINFO not found at {pkginfo_path}")
    info = PkgInfo()
    for line in pkginfo_path.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        k = key.strip()
        v = val.strip()
        if k == "pkgname":
            info.pkgname = v
        elif k == "pkgver":
            info.pkgver = v
        elif k == "pkgdesc":
            info.pkgdesc = v
        elif k == "arch":
            info.arch = v
        elif k == "license":
            info.licenses.append(v)
        elif k == "depend":
            info.depends.append(v)
        elif k == "provides":
            info.provides.append(v)
        elif k == "conflicts":
            info.conflicts.append(v)
        elif k == "replaces":
            info.replaces.append(v)
    if not info.pkgname or not info.pkgver:
        raise ExtractionError(".PKGINFO missing required 'pkgname' or 'pkgver'")
    return info


def validate_staging_tree(staging_dir: Path) -> None:
    root_resolved = staging_dir.resolve()
    for dirpath, dirnames, filenames in os.walk(staging_dir, followlinks=False):
        for entry in dirnames + filenames:
            p = Path(dirpath) / entry
            if p.is_symlink():
                link_target = Path(os.readlink(p))
                resolved = (p.parent / link_target).resolve() if not link_target.is_absolute() else link_target.resolve()
                try:
                    resolved.relative_to(root_resolved)
                except ValueError as exc:
                    raise ExtractionError(f"Symlink escape inside extracted package: {p} -> {link_target}") from exc


def extract_package(archive_path: Path, dest_dir: Path, allowed_arches: list[str]) -> tuple[Path, PkgInfo]:
    if not archive_path.is_file():
        raise ExtractionError(f"Package archive does not exist: {archive_path}")
    dest_dir.mkdir(parents=True, exist_ok=True)

    run_cmd(["bsdtar", "-xf", str(archive_path), "-C", str(dest_dir)])
    validate_staging_tree(dest_dir)

    # Remove upstream scriptlets so they are never executed automatically
    for scriptlet in (".INSTALL", ".CHANGELOG"):
        s_path = dest_dir / scriptlet
        if s_path.is_symlink() or s_path.exists():
            s_path.unlink()

    pkginfo = parse_pkginfo(dest_dir / ".PKGINFO")
    if allowed_arches and pkginfo.arch and pkginfo.arch not in allowed_arches and pkginfo.arch != "any":
        raise ExtractionError(f"Upstream arch '{pkginfo.arch}' not allowed for metadata arch {allowed_arches}")

    # Verify safe resolution of extracted entries
    for root, _, files in os.walk(dest_dir, followlinks=False):
        for fn in files:
            rel = os.path.relpath(Path(root) / fn, dest_dir)
            resolve_safe_path(dest_dir, rel, follow_symlinks=False)

    return dest_dir, pkginfo