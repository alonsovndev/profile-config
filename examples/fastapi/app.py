"""Small FastAPI service demonstrating startup configuration and validation."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request
from pydantic import BaseModel, Field, SecretStr

from profileconf import LoadOptions, load

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

HERE = Path(__file__).resolve().parent


class DatabaseSettings(BaseModel):
    host: str
    port: int = Field(ge=1, le=65535)
    password: SecretStr


class Settings(BaseModel):
    database: DatabaseSettings


def deployment_options() -> LoadOptions:
    """Read deployment selection from the process, not a production dotenv file."""
    profile = os.environ.get("APP_ENV", "local").lower()
    return LoadOptions(
        config_dir=HERE / "config",
        env_file=HERE / ".env",
        profile=profile,
        load_dotenv=profile == "local",
        secrets_dir=os.environ.get("APP_SECRETS_DIR"),
        required_keys=("database.host", "database.password"),
    )


def create_app(options: LoadOptions | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        config = load(options if options is not None else deployment_options())
        app.state.settings = config.bind(Settings)
        app.state.profile = config.profile
        yield

    app = FastAPI(title="ProfileConf example", lifespan=lifespan)

    @app.get("/health")
    async def health(request: Request) -> dict[str, str]:
        # This proves startup configuration is valid, not that a database is reachable.
        return {"status": "ok", "profile": request.app.state.profile}

    return app


app = create_app()
