# ProfileConf

Lightweight, environment-aware configuration for Python. Define common settings in YAML, select a
profile at startup, and inject environment-specific values without changing application code.

- Shared YAML defaults and profile-specific overlays.
- Environment variables, optional `.env`, mounted secret files, and `${VAR:default}` placeholders.
- Typed accessors and optional Pydantic v2 or dataclass binding.
- Strict missing-variable errors; no environment mutation by default.

## Install

Python 3.10+. ProfileConf is initially distributed through
[GitHub Releases](https://github.com/alonsovndev/profile-config/releases),
not PyPI. The distribution and import name is `profileconf`.

Install the verified `v0.4.0` pre-release wheel directly (recommended):

```bash
python -m pip install "https://github.com/alonsovndev/profile-config/releases/download/v0.4.0/profileconf-0.4.0-py3-none-any.whl"
# Optional Pydantic support:
python -m pip install "profileconf[pydantic] @ https://github.com/alonsovndev/profile-config/releases/download/v0.4.0/profileconf-0.4.0-py3-none-any.whl"
```

Alternatively, install from the version tag (requires Git), or from main for
development before the first release:

```bash
python -m pip install git+https://github.com/alonsovndev/profile-config.git@v0.4.0
python -m pip install git+https://github.com/alonsovndev/profile-config.git@main
```

See the [release guide](docs/releasing.md) for checksums and versioned dependency
examples. Do not install by bare distribution name from PyPI while this project
is unpublished there.

## Quick start

```text
config/
  config.yml
  config_local.yml
  config_prod.yml
.env
.env.example
```

```yaml
# config/config.yml
app:
  name: demo-api
  debug: false
database:
  port: ${DB_PORT:5432}
  password: ${DB_PASSWORD}
```

```yaml
# config/config_local.yml
app:
  debug: true
database:
  host: localhost
```

```yaml
# config/config_prod.yml
database:
  host: ${DB_HOST}
```

```dotenv
# .env (local development only; keep out of Git)
APP_ENV=local
DB_PASSWORD=local-dev-placeholder
```

```python
from profileconf import LoadOptions, load

config = load(LoadOptions(config_dir="config"))

config.profile  # "local"
config.get("app.name")  # "demo-api"
config.get_bool("app.debug")  # True
config.get_int("database.port")  # 5432
config.require("database.host")  # "localhost"
```

Use `APP_ENV=prod` and inject the required variables in production. Explicitly disable
dotenv loading there with `LoadOptions(config_dir="config", load_dotenv=False)`.
Containers should use the deployment profile (for example, prod) and inject their own
runtime-specific values; a custom container profile is also supported.

## Configuration resolution

### Profile selection

First nonblank match wins:

1. `LoadOptions(profile=...)`
2. Process environment variable `APP_ENV` (customizable via `profile_env_var`)
3. `APP_ENV` in the enabled `.env` file
4. `default_profile` (defaults to `"dev"`)

Profile names are lowercased. A matching profile file is always required; an unknown
profile raises `ProfileNotFoundError` even if the base exists. Names are not restricted
to local, dev, and prod, but cannot contain path traversal segments.

### YAML layers and overrides

1. Optional `config.yml` in `config_dir`.
2. Required `config_{profile}.yml` (profile overrides base).
3. Optional process environment property overrides (see below).
4. Placeholder interpolation, then application-level typed access or model validation.

Mappings merge recursively. Lists, scalars and explicit null values replace inherited
values. Missing keys inherit the base value. Empty or null YAML documents are treated as empty mappings by
default; set `allow_empty_yaml=False` to reject them (explicit `{}` remains valid).
Interpolation takes place only after the
effective configuration is assembled, so overwritten placeholders need not be defined.

Set `base_filename="shared.yaml"` to customize the optional base file or
`base_filename=None` to disable merging. Customize profile filenames with
`filename_template="application-{profile}.yml"`. Existing profile-only layouts still work
without a base file. Paths default to the current working directory unless configured.

### Direct process environment overrides (opt-in)

```python
config = load(LoadOptions(config_dir="config", env_prefix="APP"))
```

```bash
APP_ENV=local APP__DATABASE__HOST=db APP__DATABASE__PORT=5433 python main.py
```

The configured prefix plus double underscores maps uppercase environment segments to
existing YAML mapping keys, case-insensitively. Only existing scalar leaves can be
overridden. Unknown, ambiguous or non-scalar paths raise `ConfigParseError`.
Overrides are literal strings (use typed getters or binding for conversion).

Direct property overrides take precedence over the YAML value, including its placeholder.
Only process environment variables participate in this mechanism; dotenv variables are
used for profile selection and placeholder resolution. With no prefix configured,
no direct property overrides are applied.

## Placeholders

| Syntax | Result |
|---|---|
| `${VAR}` | Required variable; raises `MissingVariableError` if unset |
| `${VAR:default}` | Variable or fallback |
| `${VAR:}` | Variable or empty string |
| `a-${X}-b` | Embedded placeholder |
| `$${VAR}` | Literal placeholder |

Placeholder precedence: **process environment > mounted secret file > .env > inline default**.
An explicitly empty variable counts as set. With `strict=False`, an unresolved whole-value
placeholder becomes `None`; embedded unresolved placeholders become empty strings.
In strict mode, malformed openings (such as `${BROKEN`) and nested substitutions
raise `ConfigParseError`. Use `$${` to escape a literal opening. Injected values
are not interpolated a second time.

Dotenv files are read without modifying `os.environ`. Set `export_env=True` only when
another component needs those variables exported (existing variables are not overwritten,
and dotenv values shadowed by mounted secrets are not exported).
Set `load_dotenv=False` to disable reading and exporting dotenv values entirely.
Legacy `!ENV` tags remain supported.

## Typed configuration

```python
from dataclasses import dataclass


@dataclass
class Database:
    host: str
    port: int
    password: str


database = config.bind(Database, prefix="database")
```

For nested models, complex types and stricter validation, use Pydantic v2 models with
`config.bind(Model)`. Dataclass binding converts simple int, float and bool fields;
it is not a general schema validator.

Other accessors: `get`, `require`, `get_str`, `get_int`, `get_float`, `get_bool`,
`get_list`, and `as_dict`. Keys use dotted paths (including list indexes).
`require` raises for absent or null keys, not empty strings. `get_list` also splits
comma-separated strings. `as_dict` returns raw resolved values, including secrets.
Use `redacted_dict()` for diagnostics instead.

## Application lifecycle and tests

Load once at startup and pass the configuration or typed settings to components. An optional
process-wide configuration holder is available with `configure()`, `current()`, and `reset()`.

```python
from profileconf import Config

test_config = Config.from_dict({"database": {"host": "test-db"}}, profile="test")
```

### Isolated environment injection

Pass a mapping to replace the process environment when testing or integrating with
an application-owned secret provider. Explicit mappings require dotenv loading and
exporting to be disabled, so ambient variables cannot affect the result.

```python
config = load(
    LoadOptions(config_dir="config", load_dotenv=False),
    environ={"APP_ENV": "prod", "DB_HOST": "database", "DB_PASSWORD": "example-only"},
)
```

The mapping is copied, never modified or exported. Mounted secrets and inline
defaults still work, as do opt-in direct property overrides.

## Secret handling

Use a gitignored local dotenv file or inject production credentials using your deployment
platform. Do not commit real secrets or put production secret defaults in YAML. The library
does not store, encrypt or rotate secrets.

### Mounted secret files

A production deployment can mount a trusted, read-only directory such as
`/run/secrets`. A UTF-8 file named `DB_PASSWORD` supplies `${DB_PASSWORD}` in YAML
without changing the application's configuration code.

```python
config = load(
    LoadOptions(
        config_dir="config",
        profile="prod",
        load_dotenv=False,
        secrets_dir="/run/secrets",
        required_keys=("database.host", "database.password"),
    )
)
```

A process environment value wins over a mounted file. Missing files fall back to dotenv
(if enabled) or an inline default. Only effective placeholder names matching
`[A-Za-z_][A-Za-z0-9_]*` are looked up; other files are not read. A configured directory
must exist. Files must be regular UTF-8 files of at most 1 MiB, and symlinks must resolve
inside the configured directory (including Kubernetes-style internal symlinks). One
trailing LF or CRLF is removed; other whitespace and literal placeholder text are preserved.
Mounted values are never exported to the process environment.

### Fail-fast validation

`required_keys` rejects absent, null and blank strings before returning configuration
or exporting dotenv values. False and zero are valid. Call
`config.validate_required("database.password")` for the same check after loading.
The existing `require()` method still only checks missing or null values.

For application-specific constraints, bind a Pydantic model during startup:

```python
from pydantic import BaseModel, Field, SecretStr


class DatabaseSettings(BaseModel):
    host: str
    port: int = Field(ge=1, le=65535)
    password: SecretStr


database = config.bind(DatabaseSettings, prefix="database")
```

Model validation failures are reported using `ConfigTypeError` without including
the original input or validation error text. Use typed model fields and explicit
application validators for additional constraints.

### Diagnostics

`repr(config)` and `config.redacted_dict()` mask interpolated values (including
defaults and embedded substitutions), common secret-like keys, and any explicit
dotted paths passed in `LoadOptions(secret_keys=("service.credential",))` or
`Config.from_dict(..., secret_keys=...)`. Non-sensitive literal configuration remains
visible. YAML parse diagnostics omit source content; conversion errors omit values.

Redaction is defense in depth, not a secret manager: literal sensitive values under
unrecognized keys should be explicitly marked. Raw getters, `as_dict()`, bound
models and arbitrary custom application exceptions can expose sensitive data; do
not log raw values or tracebacks with local variables.

## Errors

All library-defined errors derive from `ProfileconfError`:
`ProfileNotFoundError`, `MissingVariableError`, `MissingKeyError`,
`ConfigTypeError`, `ConfigParseError`, and `SecretSourceError`.

## Migrating from manual configuration

Existing complete profile files continue to work. To retain profile-only behavior even when
a config.yml exists, set `base_filename=None`. The package name and public loading API are
unchanged. In 0.3.0, Pydantic validation failures become `ConfigTypeError` and
configuration representations mask all interpolated values. Legacy `pyaml_env` users can retain `!ENV` placeholders but should use typed
getters instead of legacy type tags and handle missing variables explicitly instead of
relying on sentinel strings.

## Development

```bash
pip install -e ".[pydantic]" pytest pytest-cov ruff mypy types-PyYAML
ruff check . && ruff format --check . && mypy src && pytest --cov=profileconf
```

### Deployment examples

- [Basic Python application](examples/basic): profile overlays and typed getters.
- [FastAPI, Docker Compose and Kubernetes](examples/fastapi): startup validation,
  local dotenv, injected environment variables and mounted secret files.

### Compatibility and package checks

CI targets Python 3.10–3.14 on Linux and Python 3.12 on macOS and Windows,
with a 95% statement coverage floor. The library does not require FastAPI or Pydantic
unless you opt into Pydantic model binding. FastAPI example dependencies are separate.
The CI also builds the wheel and source distribution, checks metadata, and tests
clean installs without Pydantic before publication.

```bash
pip install build twine
python -m build
twine check --strict dist/*
```

See [CHANGELOG.md](CHANGELOG.md) for changes.

## License

MIT
