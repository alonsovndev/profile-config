"""Read explicitly configured mounted secret files, not arbitrary file paths."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from profileconf.errors import SecretSourceError

if TYPE_CHECKING:
    from collections.abc import Set
    from pathlib import Path

_VALID_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_MAX_SECRET_BYTES = 1024 * 1024


def read_secrets(directory: Path, names: Set[str]) -> dict[str, str]:
    """Read only referenced variables from a trusted, read-only secrets directory."""
    try:
        root = directory.resolve(strict=True)
        if not root.is_dir():
            raise SecretSourceError("Configured secrets directory is not a directory")
    except (OSError, RuntimeError):
        raise SecretSourceError("Configured secrets directory cannot be resolved") from None

    secrets: dict[str, str] = {}
    for name in sorted(names):
        if not _VALID_NAME.fullmatch(name):
            continue
        candidate = root / name
        try:
            try:
                candidate.lstat()
            except FileNotFoundError:
                continue
            path = candidate.resolve(strict=True)
            if not path.is_relative_to(root) or not path.is_file():
                raise SecretSourceError(f"Secret file '{name}' must resolve to a regular file inside secrets_dir")
            with path.open("rb") as stream:
                payload = stream.read(_MAX_SECRET_BYTES + 1)
            if len(payload) > _MAX_SECRET_BYTES:
                raise SecretSourceError(f"Secret file '{name}' exceeds the size limit")
            value = payload.decode("utf-8")
            # Text-file terminators are not part of the secret. Preserve other whitespace.
            secrets[name] = value.removesuffix("\r\n") if value.endswith("\r\n") else value.removesuffix("\n")
        except (OSError, RuntimeError, UnicodeError):
            raise SecretSourceError(f"Cannot read secret file '{name}'") from None
    return secrets
