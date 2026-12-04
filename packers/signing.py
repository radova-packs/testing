from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from packers.utils import run_cmd


def resolve_signing_key(key_ids_env: Optional[str] = None) -> Optional[str]:
    raw = key_ids_env if key_ids_env is not None else os.environ.get("GPG_KEY_IDS", "")
    keys = [k.strip() for k in raw.replace(",", " ").split() if k.strip()]
    return keys[0] if keys else None


def resolve_passphrase(passwd_env: Optional[str] = None) -> Optional[str]:
    val = passwd_env if passwd_env is not None else os.environ.get("GPG_PASSWD")
    return val if val else None


def detach_sign_file(
    file_path: Path,
    key_ids: Optional[str] = None,
    passphrase: Optional[str] = None,
) -> Path:
    selected_key = resolve_signing_key(key_ids)
    secret_pass = resolve_passphrase(passphrase)

    cmd = ["gpg", "--batch", "--yes", "--detach-sign"]
    if selected_key:
        cmd.extend(["--local-user", selected_key])
    if secret_pass:
        cmd.extend(["--pinentry-mode", "loopback", "--passphrase", secret_pass])
    cmd.append(str(file_path))
    run_cmd(cmd, check=True)
    return Path(f"{file_path}.sig")


def verify_signature(sig_path: Path) -> bool:
    proc = run_cmd(["gpg", "--batch", "--verify", str(sig_path)], check=False)
    return proc.returncode == 0