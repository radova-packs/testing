# packers/repository.py
from __future__ import annotations

from pathlib import Path
from typing import Optional

from packers.utils import run_cmd


def vercmp(ver_a: str, ver_b: str) -> int:
    proc = run_cmd(["vercmp", ver_a, ver_b], check=True)
    return int(proc.stdout.strip())


def version_action(repo_version: Optional[str], remote_version: str) -> str:
    if not repo_version:
        return "ADD"
    diff = vercmp(repo_version, remote_version)
    return "UPDATE" if diff < 0 else "SKIP"