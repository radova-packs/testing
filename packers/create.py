from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from packers.downloader import download_package
from packers.extractor import extract_package
from packers.metadata import PackageMetadata, load_metadata
from packers.pkgbuild import build_package, generate_pkgbuild
from packers.repacker import apply_repack
from packers.utils import get_logger, workspace_dir

logger = get_logger("venusta.create")


def discover_packages(sources_dir: Path, check_source_exists: bool = False) -> list[PackageMetadata]:
    if not sources_dir.is_dir():
        return []
    packages: list[PackageMetadata] = []
    for child in sorted(sources_dir.iterdir(), key=lambda p: p.name):
        if not child.is_dir() or child.name == "_template":
            continue
        meta_file = child / "metadata.json"
        if not meta_file.is_file():
            continue
        packages.append(load_metadata(meta_file, check_source_exists=check_source_exists))
    return packages


def process_package(
    meta: PackageMetadata,
    repo_root: Path,
    force: bool = False,
    dry_run: bool = False,
) -> Optional[Path]:
    source_dir = meta.source_dir or (repo_root / "sources" / meta.name)
    builder_dir = source_dir / "builder"
    builder_dir.mkdir(parents=True, exist_ok=True)
    build_out_dir = repo_root / "build"

    with workspace_dir(base_dir=repo_root / "build", prefix=f".{meta.name}_") as ws:
        archive = download_package(
            url=meta.package,
            dest_dir=ws / "dl",
            expected_sha256=meta.options.sha256,
        )
        staging = ws / "rootfs"
        _, pkginfo = extract_package(archive, staging, allowed_arches=meta.arch)
        apply_repack(meta, pkginfo, staging, archive)

        pkgbuild_path = builder_dir / "PKGBUILD"
        generate_pkgbuild(meta, pkginfo, staging, pkgbuild_path)

        if dry_run:
            logger.info("[DRY-RUN] Prepared %s (%s) and PKGBUILD at %s", meta.name, pkginfo.pkgver, pkgbuild_path)
            return None

        built_pkg = build_package(pkgbuild_path, build_out_dir, force=force)
        logger.info("[BUILT] %s -> %s", meta.name, built_pkg)
        return built_pkg


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="VENUSTA Arch Linux Package Repacker CLI")
    parser.add_argument("--list", action="store_true", help="List discovered packages")
    parser.add_argument("--all", action="store_true", help="Process all discovered packages")
    parser.add_argument("--package", type=str, default="", help="Process a single package by name")
    parser.add_argument("--force", action="store_true", help="Force rebuild")
    parser.add_argument("--dry-run", action="store_true", help="Prepare without building output package")
    parser.add_argument("--build-only", action="store_true", help="Build package without publishing")
    parser.add_argument("--clean", action="store_true", help="Clean temporary build directories")
    args = parser.parse_args(argv)

    repo_root = ROOT_DIR
    sources_dir = repo_root / "sources"

    if args.clean:
        build_dir = repo_root / "build"
        if build_dir.is_dir():
            for item in build_dir.iterdir():
                if item.name != ".gitkeep":
                    if item.is_dir():
                        shutil.rmtree(item, ignore_errors=True)
                    else:
                        item.unlink(missing_ok=True)
        return 0

    pkgs = discover_packages(sources_dir, check_source_exists=False)
    if args.list:
        for p in pkgs:
            print(p.name)
        return 0

    selected = pkgs
    if args.package:
        selected = [p for p in pkgs if p.name == args.package]
        if not selected:
            logger.error("Package not found: %s", args.package)
            return 2
    elif not args.all:
        parser.print_help()
        return 1

    for p in selected:
        process_package(p, repo_root=repo_root, force=args.force, dry_run=args.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())