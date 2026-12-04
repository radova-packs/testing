from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from packers.utils import normalize_dest_path, normalize_pkg_rel_path


class MetadataValidationError(ValueError):
    """Raised when metadata.json fails validation."""


@dataclass
class PackageOptions:
    strip: bool = False
    backup: list[str] = field(default_factory=list)
    retain_old_versions: int = 1
    sha256: Optional[str] = None


@dataclass
class PackageMetadata:
    name: str
    arch: list[str]
    pkgdesc: str
    package: str
    license: list[str]
    provides: list[str] = field(default_factory=list)
    upstream: Optional[str] = None
    conflicts: list[str] = field(default_factory=list)
    replaces: list[str] = field(default_factory=list)
    depends: list[str] = field(default_factory=list)
    optdepends: list[str] = field(default_factory=list)
    binary_renames: dict[str, str] = field(default_factory=dict)
    binary_mappings: dict[str, str] = field(default_factory=dict)
    service_renames: dict[str, str] = field(default_factory=dict)
    service_mappings: dict[str, str] = field(default_factory=dict)
    asset_mappings: dict[str, str] = field(default_factory=dict)
    config_mappings: dict[str, str] = field(default_factory=dict)
    options: PackageOptions = field(default_factory=PackageOptions)
    source_dir: Optional[Path] = None

    @property
    def upstream_pkg(self) -> str:
        return self.upstream or self.name


_PKGNAME_RE = re.compile(r"^[a-z0-9@._+-]+$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")

REQUIRED_FIELDS = {"name", "arch", "pkgdesc", "package", "license"}
ALLOWED_FIELDS = REQUIRED_FIELDS | {
    "provides",
    "upstream",
    "conflicts",
    "replaces",
    "depends",
    "optdepends",
    "binary_renames",
    "binary_mappings",
    "service_renames",
    "service_mappings",
    "asset_mappings",
    "config_mappings",
    "options",
}


def validate_url(url: str) -> str:
    if not isinstance(url, str) or not url.strip():
        raise MetadataValidationError("'package' must be a non-empty URL")
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise MetadataValidationError(f"Invalid 'package' URL: {url!r}")
    return url.strip()


def _str_list(data: dict[str, Any], key: str, required: bool = False, non_empty: bool = False) -> list[str]:
    if key not in data or data[key] is None:
        if required:
            raise MetadataValidationError(f"Missing required field '{key}'")
        return []
    val = data[key]
    if not isinstance(val, list) or not all(isinstance(x, str) for x in val):
        raise MetadataValidationError(f"Field '{key}' must be a list of strings")
    if non_empty and not val:
        raise MetadataValidationError(f"Field '{key}' must not be empty")
    return list(val)


def _mapping(
    data: dict[str, Any],
    key: str,
    src_is_pkg_rel: bool,
    source_dir: Optional[Path] = None,
    check_source_exists: bool = False,
) -> dict[str, str]:
    if key not in data or data[key] is None:
        return {}
    raw = data[key]
    if not isinstance(raw, dict):
        raise MetadataValidationError(f"Field '{key}' must be an object")
    out: dict[str, str] = {}
    for k, v in raw.items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise MetadataValidationError(f"Field '{key}' keys and values must be strings")
        try:
            nk = normalize_pkg_rel_path(k) if src_is_pkg_rel else normalize_dest_path(k)
            nv = normalize_dest_path(v)
        except ValueError as exc:
            raise MetadataValidationError(f"Invalid mapping path in '{key}': {exc}") from exc
        if check_source_exists and src_is_pkg_rel and source_dir is not None:
            if not (source_dir / Path(nk)).exists():
                raise MetadataValidationError(f"Missing source '{nk}' for '{key}' in {source_dir}")
        out[nk] = nv
    return out


def validate_metadata_dict(
    data: Any,
    source_dir: Optional[Path] = None,
    check_source_exists: bool = False,
) -> PackageMetadata:
    if not isinstance(data, dict):
        raise MetadataValidationError("metadata.json must be a JSON object")

    unknown = set(data.keys()) - ALLOWED_FIELDS
    if unknown:
        raise MetadataValidationError(f"Unknown fields in metadata.json: {sorted(unknown)}")

    name = data.get("name")
    if not isinstance(name, str) or not _PKGNAME_RE.match(name):
        raise MetadataValidationError(f"Invalid 'name': {name!r}")

    pkgdesc = data.get("pkgdesc")
    if not isinstance(pkgdesc, str) or not pkgdesc.strip():
        raise MetadataValidationError("'pkgdesc' must be a non-empty string")

    pkg_url = validate_url(data.get("package", ""))
    arch = _str_list(data, "arch", required=True, non_empty=True)
    lic = _str_list(data, "license", required=True, non_empty=True)

    upstream: Optional[str] = None
    if data.get("upstream") is not None:
        if not isinstance(data["upstream"], str) or not _PKGNAME_RE.match(data["upstream"]):
            raise MetadataValidationError(f"Invalid 'upstream': {data['upstream']!r}")
        upstream = data["upstream"]

    opts = PackageOptions()
    if data.get("options") is not None:
        raw_opts = data["options"]
        if not isinstance(raw_opts, dict):
            raise MetadataValidationError("'options' must be an object")
        extra = set(raw_opts.keys()) - {"strip", "backup", "retain_old_versions", "sha256"}
        if extra:
            raise MetadataValidationError(f"Unknown options: {sorted(extra)}")
        if "strip" in raw_opts:
            if not isinstance(raw_opts["strip"], bool):
                raise MetadataValidationError("'options.strip' must be boolean")
            opts.strip = raw_opts["strip"]
        if "backup" in raw_opts:
            opts.backup = [normalize_dest_path(b) for b in _str_list(raw_opts, "backup")]
        if "retain_old_versions" in raw_opts:
            ret = raw_opts["retain_old_versions"]
            if isinstance(ret, bool) or not isinstance(ret, int) or ret < 0:
                raise MetadataValidationError("'options.retain_old_versions' must be a non-negative integer")
            opts.retain_old_versions = ret
        if raw_opts.get("sha256") is not None:
            sha = raw_opts["sha256"]
            if not isinstance(sha, str) or not _SHA256_RE.match(sha):
                raise MetadataValidationError("'options.sha256' must be 64-char hex")
            opts.sha256 = sha.lower()

    meta = PackageMetadata(
        name=name,
        arch=arch,
        pkgdesc=pkgdesc,
        package=pkg_url,
        license=lic,
        provides=_str_list(data, "provides"),
        upstream=upstream,
        conflicts=_str_list(data, "conflicts"),
        replaces=_str_list(data, "replaces"),
        depends=_str_list(data, "depends"),
        optdepends=_str_list(data, "optdepends"),
        binary_renames=_mapping(data, "binary_renames", False, source_dir, check_source_exists),
        binary_mappings=_mapping(data, "binary_mappings", True, source_dir, check_source_exists),
        service_renames=_mapping(data, "service_renames", False, source_dir, check_source_exists),
        service_mappings=_mapping(data, "service_mappings", True, source_dir, check_source_exists),
        asset_mappings=_mapping(data, "asset_mappings", True, source_dir, check_source_exists),
        config_mappings=_mapping(data, "config_mappings", True, source_dir, check_source_exists),
        options=opts,
        source_dir=source_dir,
    )

    seen_dest: dict[str, str] = {}
    for section, mp in [
        ("binary_renames", meta.binary_renames),
        ("binary_mappings", meta.binary_mappings),
        ("service_renames", meta.service_renames),
        ("service_mappings", meta.service_mappings),
        ("asset_mappings", meta.asset_mappings),
        ("config_mappings", meta.config_mappings),
    ]:
        for _, dst in mp.items():
            if dst in seen_dest:
                raise MetadataValidationError(f"Collision on '{dst}' between {seen_dest[dst]} and {section}")
            seen_dest[dst] = section

    return meta


def load_metadata(metadata_path: Path, check_source_exists: bool = False) -> PackageMetadata:
    if not metadata_path.is_file():
        raise MetadataValidationError(f"metadata.json not found: {metadata_path}")
    try:
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise MetadataValidationError(f"Invalid JSON in {metadata_path}: {exc}") from exc
    return validate_metadata_dict(data, source_dir=metadata_path.parent, check_source_exists=check_source_exists)