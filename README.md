# ProfileConf

Lightweight, environment-aware configuration for Python. Define common settings in YAML, select a
profile at startup, and inject environment-specific values without changing application code.

- Shared YAML defaults and profile-specific overlays.
- Environment variables, optional `.env`, and `${VAR:default}` placeholders.
- Typed accessors and optional Pydantic v2 or dataclass binding.
- Strict missing-variable errors; no environment mutation by default.

## Install

Python 3.10+. Not yet published to PyPI.

```bash
pip install git+https://github.com/alonsovndev/profile-config.git
# Optional Pydantic support (from a checkout):
pip install -e ".[pydantic]"
```

Once published, the distribution name will be `profileconf`.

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
values. Missing keys inherit the base value. Interpolation takes place only after the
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

Placeholder precedence: **process environment > .env > inline default**.
An explicitly empty variable counts as set. With `strict=False`, an unresolved whole-value
placeholder becomes `None`; embedded unresolved placeholders become empty strings.

Dotenv files are read without modifying `os.environ`. Set `export_env=True` only when
another component needs those variables exported (existing variables are not overwritten).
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
comma-separated strings. `as_dict` returns raw resolved
values, including secrets.

## Application lifecycle and tests

Load once at startup and pass the configuration or typed settings to components. An optional
process-wide configuration holder is available with `configure()`, `current()`, and `reset()`.

```python
from profileconf import Config

test_config = Config.from_dict({"database": {"host": "test-db"}}, profile="test")
```

## Secret handling

Use a gitignored local dotenv file or inject production credentials using your deployment
platform. Do not commit real secrets or put production secret defaults in YAML. The library
does not store, encrypt or rotate secrets. Required variables must be present; use application
validation to reject empty secrets when required. The representation masks common secret key
names, but raw getters, dictionaries, validation errors and bound models can contain sensitive
values. Do not log them unconditionally.

## Errors

All library-defined errors derive from `ProfileconfError`:
`ProfileNotFoundError`, `MissingVariableError`, `MissingKeyError`,
`ConfigTypeError`, and `ConfigParseError`.

## Migrating from manual configuration

Existing complete profile files continue to work. To retain profile-only behavior even when
a config.yml exists, set `base_filename=None`. The package name and public loading API are
unchanged. Legacy `pyaml_env` users can retain `!ENV` placeholders but should use typed
getters instead of legacy type tags and handle missing variables explicitly instead of
relying on sentinel strings.

## Development

```bash
pip install -e ".[pydantic]" pytest pytest-cov ruff mypy types-PyYAML
ruff check . && ruff format --check . && mypy src && pytest --cov=profileconf
```

See [examples/basic](examples/basic) for a runnable example and [CHANGELOG.md](CHANGELOG.md)
for changes.

## License

MIT
