from __future__ import annotations

import time
import urllib.request
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

from packers.utils import atomic_write_text, sha256_file


class DownloadError(RuntimeError):
    """Raised when downloading or verifying a remote package fails."""


_ARCHIVE_SUFFIXES = (
    ".pkg.tar.zst",
    ".pkg.tar.xz",
    ".pkg.tar.gz",
    ".pkg.tar.bz2",
    ".pkg.tar.lz4",
    ".pkg.tar.lzo",
    ".pkg.tar",
    ".tar.zst",
    ".tar.xz",
    ".tar.gz",
    ".tar.bz2",
)


def safe_filename_from_url(url: str, fallback: str = "upstream.pkg.tar.zst") -> str:
    path_part = unquote(urlparse(url).path)
    name = Path(path_part).name.replace("/", "_")
    if not name or name in (".", ".."):
        return fallback
    if not any(name.endswith(suf) for suf in _ARCHIVE_SUFFIXES):
        return f"{name}.pkg.tar.zst"
    return name


def download_package(
    url: str,
    dest_dir: Path,
    expected_sha256: Optional[str] = None,
    retries: int = 3,
    backoff_seconds: float = 1.5,
    timeout: int = 120,
) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = safe_filename_from_url(url)
    target = dest_dir / filename
    tmp_target = dest_dir / f".{filename}.part"

    last_err: Optional[Exception] = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "VENUSTA-Packager/0.1 (+https://github.com)"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                status = getattr(resp, "status", 200)
                if status < 200 or status >= 300:
                    raise DownloadError(f"Unexpected HTTP status {status} for {url}")
                with open(tmp_target, "wb") as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
            if not tmp_target.is_file() or tmp_target.stat().st_size == 0:
                raise DownloadError(f"Downloaded empty file from {url}")
            tmp_target.replace(target)
            break
        except Exception as exc:
            last_err = exc
            if tmp_target.exists():
                tmp_target.unlink(missing_ok=True)
            if attempt < retries:
                time.sleep(backoff_seconds * attempt)
            else:
                raise DownloadError(f"Failed to download {url} after {retries} attempts: {last_err}") from last_err

    if expected_sha256:
        actual = sha256_file(target).lower()
        if actual != expected_sha256.lower():
            target.unlink(missing_ok=True)
            raise DownloadError(f"SHA-256 mismatch for {target}: expected {expected_sha256}, got {actual}")

    atomic_write_text(target.with_suffix(target.suffix + ".sha256"), f"{sha256_file(target)}  {target.name}\n")
    return target