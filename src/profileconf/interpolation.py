from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from profileconf.errors import ConfigParseError, MissingVariableError

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

_PLACEHOLDER = re.compile(r"\$\$\{|\$\{(?P<name>[^}:]+)(?::(?P<default>[^}]*))?\}")
_ESCAPED_OPENING = "$${"


def interpolate(
    tree: Any, variables: Mapping[str, str], strict: bool, *, redacted_paths: set[str] | None = None
) -> Any:
    """Return a copy of ``tree`` with ``${VAR}`` / ``${VAR:default}`` placeholders in strings resolved.

    ``$${`` is an escape that yields a literal ``${``. A value that is exactly one placeholder with
    no value and no default becomes ``None`` when ``strict`` is false; otherwise it raises.
    Strict mode also rejects malformed and nested source placeholders.
    """
    return _resolve(tree, variables, strict, path="", redacted_paths=redacted_paths)


def referenced_variables(node: Any) -> set[str]:
    """Collect effective placeholder names, ignoring escaped literal openings."""
    children: Iterable[Any]
    if isinstance(node, dict):
        children = node.values()
    elif isinstance(node, list):
        children = node
    elif isinstance(node, str):
        return {match.group("name") for match in _PLACEHOLDER.finditer(node) if match.group("name") is not None}
    else:
        return set()
    return {name for child in children for name in referenced_variables(child)}


def _resolve(node: Any, variables: Mapping[str, str], strict: bool, path: str, redacted_paths: set[str] | None) -> Any:
    if isinstance(node, dict):
        return {
            key: _resolve(value, variables, strict, _join(path, str(key)), redacted_paths)
            for key, value in node.items()
        }
    if isinstance(node, list):
        return [
            _resolve(item, variables, strict, _join(path, str(index)), redacted_paths)
            for index, item in enumerate(node)
        ]
    if isinstance(node, str):
        return _resolve_string(node, variables, strict, path, redacted_paths)
    return node


def _join(path: str, segment: str) -> str:
    return f"{path}.{segment}" if path else segment


def _resolve_string(
    text: str, variables: Mapping[str, str], strict: bool, path: str, redacted_paths: set[str] | None
) -> str | None:
    # Validate the source expression, not the resolved value: injected secrets and
    # environment variables may legitimately contain literal placeholder syntax.
    if strict and "${" in _PLACEHOLDER.sub("", text):
        raise ConfigParseError(f"Malformed placeholder at config key '{path}'")
    unset_names: list[str] = []

    def substitute(match: re.Match[str]) -> str:
        if match.group(0) == _ESCAPED_OPENING:
            return "${"
        name = match.group("name")
        default = match.group("default")
        if strict and ("${" in name or (default is not None and "${" in default)):
            raise ConfigParseError(f"Nested placeholder at config key '{path}' is not supported")
        if redacted_paths is not None:
            redacted_paths.add(path)
        if name in variables:
            return variables[name]
        if default is not None:
            return default
        if strict:
            raise MissingVariableError(f"Variable '{name}' is not set and has no default (config key '{path}')")
        unset_names.append(name)
        return ""

    resolved = _PLACEHOLDER.sub(substitute, text)
    if unset_names and _PLACEHOLDER.fullmatch(text):
        return None
    return resolved
