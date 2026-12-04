from __future__ import annotations

import contextlib
import hashlib
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Iterator, Optional, Sequence


def get_logger(name: str = "venusta", level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(level)
    return logger


def normalize_pkg_rel_path(rel_path: str, allow_empty: bool = False) -> str:
    if not isinstance(rel_path, str):
        raise ValueError("Path must be a string")
    raw = rel_path.strip()
    if raw.startswith("/"):
        raise ValueError(f"Path must be relative, got absolute path: {rel_path}")
    if not raw:
        if allow_empty:
            return ""
        raise ValueError("Path cannot be empty")
    parts: list[str] = []
    for part in raw.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(f"Path traversal is forbidden: {rel_path}")
        parts.append(part)
    if not parts and not allow_empty:
        raise ValueError(f"Path resolves to empty: {rel_path}")
    return "/".join(parts)


def normalize_dest_path(dest_path: str) -> str:
    if not isinstance(dest_path, str):
        raise ValueError("Destination path must be a string")
    stripped = dest_path.strip()
    if not stripped:
        raise ValueError("Destination path cannot be empty")
    parts: list[str] = []
    for part in stripped.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(f"Destination path traversal is forbidden: {dest_path}")
        parts.append(part)
    if not parts:
        raise ValueError(f"Destination path cannot point to root: {dest_path}")
    return "/".join(parts)


def resolve_safe_path(base_dir: Path, rel_path: str, follow_symlinks: bool = False) -> Path:
    norm = normalize_pkg_rel_path(rel_path)
    base_resolved = base_dir.resolve()
    candidate = base_resolved / Path(norm)
    if not follow_symlinks:
        curr = base_resolved
        for part in Path(norm).parts:
            curr = curr / part
            if curr.is_symlink():
                target = Path(os.readlink(curr))
                resolved_target = (curr.parent / target).resolve() if not target.is_absolute() else target.resolve()
                try:
                    resolved_target.relative_to(base_resolved)
                except ValueError as exc:
                    raise ValueError(f"Symlink escape detected at {curr}: {exc}") from exc
    resolved_candidate = candidate.resolve() if follow_symlinks else (base_resolved / Path(norm))
    try:
        resolved_candidate.relative_to(base_resolved)
    except ValueError as exc:
        raise ValueError(f"Path escapes base directory: {rel_path}") from exc
    return candidate


def atomic_write_text(target_path: Path, text: str, encoding: str = "utf-8", mode: Optional[int] = None) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp_", dir=str(target_path.parent))
    try:
        with os.fdopen(fd, "w", encoding=encoding) as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if mode is not None:
            os.chmod(tmp_name, mode)
        os.replace(tmp_name, target_path)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def atomic_copy_file(src: Path, dst: Path, preserve_mode: bool = True, follow_symlinks: bool = False) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink() and not follow_symlinks:
        link_target = os.readlink(src)
        fd, tmp_name = tempfile.mkstemp(prefix=".tmplink_", dir=str(dst.parent))
        os.close(fd)
        os.unlink(tmp_name)
        os.symlink(link_target, tmp_name)
        try:
            os.replace(tmp_name, dst)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise
        return

    fd, tmp_name = tempfile.mkstemp(prefix=".tmpcopy_", dir=str(dst.parent))
    try:
        with open(src, "rb") as fsrc, os.fdopen(fd, "wb") as fdst:
            shutil.copyfileobj(fsrc, fdst, length=1024 * 1024)
            fdst.flush()
            os.fsync(fdst.fileno())
        if preserve_mode:
            st = os.stat(src, follow_symlinks=True)
            os.chmod(tmp_name, st.st_mode & 0o7777)
        os.replace(tmp_name, dst)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


@contextlib.contextmanager
def workspace_dir(base_dir: Optional[Path] = None, prefix: str = "venusta_ws_", cleanup: bool = True) -> Iterator[Path]:
    parent = str(base_dir) if base_dir else None
    if base_dir is not None:
        base_dir.mkdir(parents=True, exist_ok=True)
    path_str = tempfile.mkdtemp(prefix=prefix, dir=parent)
    ws = Path(path_str)
    try:
        yield ws
    finally:
        if cleanup:
            shutil.rmtree(ws, ignore_errors=True)


def run_cmd(
    args: Sequence[str],
    cwd: Optional[Path] = None,
    env: Optional[dict[str, str]] = None,
    timeout: Optional[int] = 600,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(
        list(args),
        cwd=str(cwd) if cwd else None,
        env=merged_env,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(
            returncode=proc.returncode,
            cmd=list(args),
            output=proc.stdout,
            stderr=proc.stderr,
        )
    return proc