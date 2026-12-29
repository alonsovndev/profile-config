from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import httpx
import pytest
from examples.fastapi.app import HERE, create_app, deployment_options

from profileconf import ConfigTypeError, LoadOptions, MissingVariableError

if TYPE_CHECKING:
    from pathlib import Path

    from fastapi import FastAPI


@pytest.fixture(autouse=True)
def clean_example_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APP_ENV", "APP_SECRETS_DIR", "DB_HOST", "DB_PORT", "DB_PASSWORD"):
        monkeypatch.delenv(name, raising=False)


async def check_health(app: FastAPI, profile: str) -> httpx.Response:
    # ASGITransport does not run lifespan itself; exercise startup explicitly.
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "profile": profile}
        return response


def test_local_startup_with_dotenv(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("DB_PASSWORD=local-example-only\n", encoding="utf-8")
    opts = LoadOptions(config_dir=HERE / "config", profile="local", env_file=env_file)
    response = asyncio.run(check_health(create_app(opts), "local"))
    assert "local-example-only" not in response.text


def test_production_mount_and_process_configuration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "DB_PASSWORD").write_text("mounted-example-only\n", encoding="utf-8")
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("APP_SECRETS_DIR", str(tmp_path))
    monkeypatch.setenv("DB_HOST", "example-db")
    assert not deployment_options().load_dotenv
    app = create_app()
    asyncio.run(check_health(app, "prod"))
    assert app.state.settings.database.password.get_secret_value() == "mounted-example-only"


def test_missing_production_secret_fails_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DB_HOST", "example-db")
    with pytest.raises(MissingVariableError, match="DB_PASSWORD"):
        asyncio.run(check_health(create_app(), "prod"))


def test_invalid_port_fails_startup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("DB_HOST", "example-db")
    monkeypatch.setenv("DB_PASSWORD", "example-only")
    monkeypatch.setenv("DB_PORT", "99999")
    with pytest.raises(ConfigTypeError, match="Settings"):
        asyncio.run(check_health(create_app(), "prod"))


def test_deployment_configuration_uses_same_secret_name() -> None:
    import yaml

    compose = yaml.safe_load((HERE / "compose.yml").read_text(encoding="utf-8"))
    config_map, deployment, service = list(yaml.safe_load_all((HERE / "kubernetes.yml").read_text(encoding="utf-8")))
    container = deployment["spec"]["template"]["spec"]["containers"][0]
    volume = deployment["spec"]["template"]["spec"]["volumes"][0]
    assert compose["services"]["api"]["environment"] == config_map["data"]
    assert compose["services"]["api"]["secrets"] == ["DB_PASSWORD"]
    assert volume["secret"]["items"] == [{"key": "DB_PASSWORD", "path": "DB_PASSWORD"}]
    assert container["volumeMounts"][0]["mountPath"] == config_map["data"]["APP_SECRETS_DIR"]
    assert container["volumeMounts"][0]["readOnly"] is True
    assert service["spec"]["selector"] == deployment["spec"]["selector"]["matchLabels"]
