from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml
from dotenv import dotenv_values

from profileconf.config import Config
from profileconf.errors import ConfigParseError, ProfileNotFoundError
from profileconf.interpolation import interpolate, referenced_variables
from profileconf.secrets import read_secrets

if TYPE_CHECKING:
    from collections.abc import Mapping

logger = logging.getLogger(__name__)

_PROFILE_PLACEHOLDER = "{profile}"
_VALID_PROFILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_TYPE_TAG_PREFIX = re.compile(r"^tag:\S+\s+")


@dataclass(frozen=True)
class LoadOptions:
    """How to locate and resolve a configuration.

    Profile precedence: ``profile`` argument, process env var ``profile_env_var``, the same
    variable in the ``.env`` file, then ``default_profile``. Placeholder values come from the
    process environment first, then mounted secret files, the ``.env`` file, then the inline default.
    Optional base YAML is merged before resolving placeholders. Set base_filename=None to
    disable it. With env_prefix="APP", process variables named APP__SECTION__KEY can
    override existing scalar properties. Dotenv reading can be disabled for deployments.
    Set allow_empty_yaml=False to reject empty/null profile and base documents.
    """

    config_dir: Path | str | None = None
    env_file: Path | str | None = None
    profile: str | None = None
    profile_env_var: str = "APP_ENV"
    default_profile: str = "dev"
    filename_template: str = "config_{profile}.yml"
    strict: bool = True
    export_env: bool = False
    base_filename: str | None = "config.yml"
    env_prefix: str | None = None
    load_dotenv: bool = True
    secrets_dir: Path | str | None = None
    required_keys: tuple[str, ...] = ()
    secret_keys: tuple[str, ...] = ()
    allow_empty_yaml: bool = True

    def __post_init__(self) -> None:
        if _PROFILE_PLACEHOLDER not in self.filename_template:
            raise ValueError(f"filename_template must contain '{_PROFILE_PLACEHOLDER}': {self.filename_template!r}")
        if self.env_prefix is not None and not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)*", self.env_prefix):
            raise ValueError("env_prefix must be an environment variable prefix without a trailing separator")


class _ConfigLoader(yaml.SafeLoader):
    """Private loader so the global ``yaml.SafeLoader`` is never modified."""


def _construct_env_scalar(loader: yaml.SafeLoader, node: yaml.ScalarNode) -> str:
    text = loader.construct_scalar(node)
    # Legacy pyaml_env form: `!ENV tag:yaml.org,2002:bool ${VAR:false}`. The type tag is ignored.
    return _TYPE_TAG_PREFIX.sub("", str(text))


_ConfigLoader.add_constructor("!ENV", _construct_env_scalar)


def load(options: LoadOptions | None = None, *, environ: Mapping[str, str] | None = None) -> Config:
    """Resolve the profile, merge YAML, apply overrides and resolve placeholders.

    An explicit environment replaces the process environment entirely. Disable dotenv
    loading and exporting when providing a mapping to keep the load isolated.
    """
    options = options or LoadOptions()
    if environ is not None and (options.load_dotenv or options.export_env):
        raise ValueError("An explicit environ requires load_dotenv=False and export_env=False")
    config_dir = Path(options.config_dir) if options.config_dir is not None else Path.cwd()
    env_file = Path(options.env_file) if options.env_file is not None else Path.cwd() / ".env"

    process_variables = dict(os.environ if environ is None else environ)
    dotenv_variables = _read_dotenv(env_file) if options.load_dotenv else {}
    profile = _resolve_profile(options, dotenv_variables, process_variables)
    config_path = _config_path(config_dir, profile, options.filename_template)

    raw_tree = _read_yaml(config_path, allow_empty=options.allow_empty_yaml)
    if options.base_filename is not None:
        base_path = config_dir / options.base_filename
        if base_path != config_path and base_path.exists():
            raw_tree = _merge(_read_yaml(base_path, allow_empty=options.allow_empty_yaml), raw_tree)

    if options.env_prefix is not None:
        _apply_env_overrides(raw_tree, process_variables, options.env_prefix)

    secrets = (
        read_secrets(Path(options.secrets_dir), referenced_variables(raw_tree) - process_variables.keys())
        if options.secrets_dir is not None
        else {}
    )
    variables = {**dotenv_variables, **secrets, **process_variables}
    secret_keys = set(options.secret_keys)
    resolved_tree = interpolate(raw_tree, variables, options.strict, redacted_paths=secret_keys)
    config = Config(resolved_tree, profile, secret_keys=secret_keys)
    config.validate_required(*options.required_keys)

    if options.export_env:
        for name, value in dotenv_variables.items():
            if name not in secrets:
                os.environ.setdefault(name, value)

    logger.debug("Loaded profile '%s' from %s", profile, config_path)
    return config


def _merge(base: dict[str, Any], overlay: dict[str, Any]) -> dict[str, Any]:
    """Merge mappings recursively; all other overlay values replace the base."""
    result = dict(base)
    for key, value in overlay.items():
        previous = result.get(key)
        result[key] = _merge(previous, value) if isinstance(previous, dict) and isinstance(value, dict) else value
    return result


def _apply_env_overrides(tree: dict[str, Any], variables: Mapping[str, str], prefix: str) -> None:
    """Map opted-in process variables to existing scalar YAML paths."""
    namespace = prefix.upper() + "__"
    for name in sorted(variables):
        if not name.startswith(namespace):
            continue
        segments = name[len(namespace) :].split("__")
        node: Any = tree
        for index, segment in enumerate(segments):
            if not re.fullmatch(r"[A-Z0-9_]+", segment) or not isinstance(node, dict):
                raise ConfigParseError(f"Invalid environment override '{name}': expected an existing scalar path")
            matches = [key for key in node if isinstance(key, str) and key.upper() == segment]
            if len(matches) != 1:
                raise ConfigParseError(f"Invalid environment override '{name}': missing or ambiguous key")
            key = matches[0]
            if index == len(segments) - 1:
                if isinstance(node[key], (dict, list)):
                    raise ConfigParseError(f"Invalid environment override '{name}': expected a scalar value")
                # The interpolator substitutes the process value literally, even if it contains
                # placeholder syntax. Replacing the YAML expression first avoids resolving unused defaults.
                node[key] = "${" + name + "}"
            else:
                node = node[key]


def _read_dotenv(env_file: Path) -> dict[str, str]:
    if not env_file.is_file():
        return {}
    try:
        return {name: value for name, value in dotenv_values(env_file).items() if value is not None}
    except (OSError, UnicodeError):
        raise ConfigParseError(f"Cannot read dotenv file {env_file}") from None


def _resolve_profile(
    options: LoadOptions, dotenv_variables: Mapping[str, str], process_variables: Mapping[str, str]
) -> str:
    candidates = (
        options.profile,
        process_variables.get(options.profile_env_var),
        dotenv_variables.get(options.profile_env_var),
        options.default_profile,
    )
    profile = next((candidate.strip() for candidate in candidates if candidate and candidate.strip()), None)
    if profile is None:
        raise ProfileNotFoundError("No profile could be resolved: profile, env var and default_profile are all empty")
    return profile.lower()


def _config_path(config_dir: Path, profile: str, filename_template: str) -> Path:
    if not _VALID_PROFILE.fullmatch(profile) or ".." in profile:
        raise ProfileNotFoundError(f"Invalid profile name: {profile!r}")
    path = config_dir / filename_template.format(profile=profile)
    if not path.is_file():
        available = ", ".join(_available_profiles(config_dir, filename_template)) or "none"
        raise ProfileNotFoundError(
            f"No configuration file for profile '{profile}': expected {path}. Available profiles: {available}"
        )
    return path


def _available_profiles(config_dir: Path, filename_template: str) -> list[str]:
    prefix, suffix = filename_template.split(_PROFILE_PLACEHOLDER, 1)
    pattern = re.compile(f"{re.escape(prefix)}(?P<profile>.+){re.escape(suffix)}")
    if not config_dir.is_dir():
        return []
    matches = (pattern.fullmatch(entry.name) for entry in config_dir.iterdir() if entry.is_file())
    return sorted(match.group("profile") for match in matches if match)


def _read_yaml(path: Path, *, allow_empty: bool = True) -> dict[str, Any]:
    try:
        with path.open(encoding="utf-8") as stream:
            tree = yaml.load(stream, Loader=_ConfigLoader)  # noqa: S506 - _ConfigLoader extends SafeLoader
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        location = f" (line {mark.line + 1}, column {mark.column + 1})" if mark is not None else ""
        raise ConfigParseError(f"Invalid YAML in {path}{location}") from None
    except (OSError, UnicodeError):
        raise ConfigParseError(f"Cannot read YAML in {path}") from None
    if tree is None:
        if not allow_empty:
            raise ConfigParseError(f"{path} must contain a YAML mapping, not an empty or null document")
        return {}
    if not isinstance(tree, dict):
        raise ConfigParseError(f"{path} must contain a mapping at the top level, got {type(tree).__name__}")
    return tree
