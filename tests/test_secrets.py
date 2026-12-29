from __future__ import annotations

import os
import traceback
from typing import TYPE_CHECKING

import pytest

from profileconf import ConfigParseError, LoadOptions, MissingKeyError, MissingVariableError, SecretSourceError, load

if TYPE_CHECKING:
    from pathlib import Path


def make_config(config_dir: Path, contents: str) -> None:
    (config_dir / "config_prod.yml").write_text(contents, encoding="utf-8")


@pytest.fixture
def secrets_dir(tmp_path: Path) -> Path:
    path = tmp_path / "secrets"
    path.mkdir()
    return path


def test_secret_precedence_and_redacted_diagnostics(
    config_dir: Path, secrets_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_config(config_dir, "db: {credential: '${PC_DB}', url: 'http://${PC_DB}/', fallback: '${PC_FALLBACK:default}'}")
    (secrets_dir / "PC_DB").write_text("file-value\n", encoding="utf-8")
    dotenv = tmp_path / ".env"
    dotenv.write_text("PC_DB=local-value\nPC_FALLBACK=local-fallback\n", encoding="utf-8")
    monkeypatch.delenv("PC_DB", raising=False)
    monkeypatch.delenv("PC_FALLBACK", raising=False)
    opts = LoadOptions(config_dir=config_dir, profile="prod", env_file=dotenv, secrets_dir=secrets_dir)
    config = load(opts)
    assert config.get("db.credential") == "file-value"
    assert config.get("db.url") == "http://file-value/"
    assert config.get("db.fallback") == "local-fallback"
    assert config.redacted_dict()["db"] == {"credential": "******", "url": "******", "fallback": "******"}
    assert "file-value" not in repr(config)
    assert "PC_DB" not in os.environ
    monkeypatch.setenv("PC_DB", "process-value")
    assert load(opts).get("db.credential") == "process-value"


def test_secret_preserves_spaces_and_literal_placeholders(config_dir: Path, secrets_dir: Path) -> None:
    make_config(config_dir, "value: '${PC_LITERAL}'")
    (secrets_dir / "PC_LITERAL").write_bytes(b"  ${OTHER}  \r\n")
    assert (
        load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir)).get("value") == "  ${OTHER}  "
    )


def test_only_effective_placeholders_are_read(
    config_dir: Path, secrets_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (config_dir / "config.yml").write_text("unused: '${PC_UNUSED}'\n", encoding="utf-8")
    make_config(config_dir, "unused: fixed\nescaped: '$${PC_ESCAPED}'\nkey: '${PC_PROCESS}'")
    for name in ("PC_UNUSED", "PC_ESCAPED", "PC_PROCESS"):
        (secrets_dir / name).mkdir()
    monkeypatch.setenv("PC_PROCESS", "process")
    loaded = load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir))
    assert loaded.get("unused") == "fixed"
    assert loaded.get("escaped") == "${PC_ESCAPED}"
    assert loaded.get("key") == "process"


def test_missing_mounted_value_uses_default_or_raises(config_dir: Path, secrets_dir: Path) -> None:
    make_config(config_dir, "value: '${PC_MISSING:fallback}'")
    opts = LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir)
    assert load(opts).get("value") == "fallback"
    make_config(config_dir, "value: '${PC_MISSING}'")
    with pytest.raises(MissingVariableError, match="PC_MISSING"):
        load(opts)


def test_configured_secret_directory_must_exist(config_dir: Path, tmp_path: Path) -> None:
    make_config(config_dir, "value: fixed")
    with pytest.raises(SecretSourceError, match="directory"):
        load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=tmp_path / "missing"))
    file = tmp_path / "not-dir"
    file.write_text("value", encoding="utf-8")
    with pytest.raises(SecretSourceError, match="not a directory"):
        load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=file))


def test_secret_symlinks_confined_to_mount(config_dir: Path, secrets_dir: Path, tmp_path: Path) -> None:
    make_config(config_dir, "value: '${PC_LINK}'")
    inside = secrets_dir / "mount-data"
    inside.mkdir()
    (inside / "value").write_text("internal", encoding="utf-8")
    path = secrets_dir / "PC_LINK"
    try:
        path.symlink_to(inside / "value")
    except OSError:
        pytest.skip("Symlink creation is not permitted")
    opts = LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir)
    assert load(opts).get("value") == "internal"
    path.unlink()
    outside = tmp_path / "outside"
    outside.write_text("sensitive-outside", encoding="utf-8")
    path.symlink_to(outside)
    with pytest.raises(SecretSourceError, match="inside secrets_dir"):
        load(opts)


def test_secret_file_traversal_not_used(config_dir: Path, secrets_dir: Path, tmp_path: Path) -> None:
    (tmp_path / "outside").write_text("sensitive", encoding="utf-8")
    make_config(config_dir, "value: '${../outside:fallback}'")
    assert load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir)).get("value") == "fallback"


@pytest.mark.parametrize("payload", [b"\xff", b"x" * (1024 * 1024 + 1)])
def test_invalid_secret_content(config_dir: Path, secrets_dir: Path, payload: bytes) -> None:
    make_config(config_dir, "value: '${PC_FILE}'")
    (secrets_dir / "PC_FILE").write_bytes(payload)
    with pytest.raises(SecretSourceError, match="PC_FILE"):
        load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir))


def test_required_keys_validated_before_dotenv_export(
    config_dir: Path, secrets_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_config(config_dir, "credential: '${PC_BLANK}'\nflag: false\nport: 0")
    (secrets_dir / "PC_BLANK").write_text("  \n", encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text("PC_EXPORT_TEST=local\n")
    monkeypatch.delenv("PC_EXPORT_TEST", raising=False)
    opts = LoadOptions(
        config_dir=config_dir,
        profile="prod",
        secrets_dir=secrets_dir,
        required_keys=("credential",),
        env_file=env_file,
        export_env=True,
    )
    with pytest.raises(MissingKeyError, match="blank"):
        load(opts)
    assert "PC_EXPORT_TEST" not in os.environ
    load(LoadOptions(config_dir=config_dir, profile="prod", secrets_dir=secrets_dir, required_keys=("flag", "port")))


def test_yaml_errors_omit_raw_lines(config_dir: Path) -> None:
    make_config(config_dir, "value: [sensitive-probe\n")
    with pytest.raises(ConfigParseError, match="Invalid YAML") as exc:
        load(LoadOptions(config_dir=config_dir, profile="prod"))
    assert "sensitive-probe" not in "".join(traceback.format_exception(exc.value))


def test_nested_secret_lists_and_dotenv_export(
    config_dir: Path, secrets_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_config(config_dir, "items: ['${PC_MOUNT}', 7, '$${PC_ESCAPE}']")
    (secrets_dir / "PC_MOUNT").write_text("mounted", encoding="utf-8")
    env_file = tmp_path / ".env"
    env_file.write_text("PC_MOUNT=local\nPC_DOTENV_EXPORT=local\n", encoding="utf-8")
    monkeypatch.delenv("PC_MOUNT", raising=False)
    monkeypatch.delenv("PC_DOTENV_EXPORT", raising=False)
    try:
        config = load(
            LoadOptions(
                config_dir=config_dir, profile="prod", secrets_dir=secrets_dir, env_file=env_file, export_env=True
            )
        )
        assert config.get_list("items") == ["mounted", 7, "${PC_ESCAPE}"]
        assert config.redacted_dict()["items"] == ["******", 7, "${PC_ESCAPE}"]
        assert "PC_MOUNT" not in os.environ
        assert os.environ["PC_DOTENV_EXPORT"] == "local"
    finally:
        os.environ.pop("PC_DOTENV_EXPORT", None)


def test_invalid_config_and_dotenv_encoding(config_dir: Path, tmp_path: Path) -> None:
    make_config(config_dir, "value: fixed")
    env_file = tmp_path / ".env"
    env_file.write_bytes(b"\xff")
    with pytest.raises(ConfigParseError, match="Cannot read dotenv"):
        load(LoadOptions(config_dir=config_dir, profile="prod", env_file=env_file))
    (config_dir / "config_prod.yml").write_bytes(b"\xff")
    with pytest.raises(ConfigParseError, match="Cannot read YAML"):
        load(LoadOptions(config_dir=config_dir, profile="prod", load_dotenv=False))
