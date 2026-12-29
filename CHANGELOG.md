# Changelog

## 0.4.1 (unreleased)

- Reject malformed and nested placeholder expressions in strict mode without exposing raw values; retain the literal escape and do not reinterpret injected values.
- Add opt-in `allow_empty_yaml=False` to reject null or empty YAML documents for application startup validation, while preserving existing behavior by default.

## 0.4.0 (2026-12-29)

- Gate version-tag GitHub pre-releases on the complete CI suite, publishing verified wheel/source distributions and SHA-256 checksums. Defer PyPI publishing.
- Support isolated explicit environment mappings for deterministic tests and application-managed secret providers.

- Expand CI to Python 3.10–3.14 on Linux and Python 3.12 on macOS and Windows; enforce a coverage floor.
- Validate wheel and source distribution metadata and clean installs without the optional Pydantic dependency.
- Add a tested FastAPI example demonstrating local dotenv, startup validation, Docker Compose and Kubernetes-mounted secrets.
- Harden development secret-file ignores and document deployment, testing and compatibility.

## 0.3.0 (unreleased)

- Optional mounted secret files, with process environment > secret file > dotenv > inline default precedence.
- Validate required non-blank values at startup; false and zero are valid.
- Add redacted configuration exports and configurable sensitive paths. Mask interpolated values conservatively.
- Sanitize configuration parsing, conversion and model-binding diagnostics; validation failures now surface as ConfigTypeError.
- Fix nested list access to return independent copies.

## 0.2.0 (unreleased)

- Optional shared config.yml with recursive profile overlays; lists and scalar values are replaced.
- Opt-in process environment property overrides via a configurable prefix and double underscores.
- Disable dotenv loading explicitly for deployed applications.
- Resolve placeholders after merging and applying property overrides.
- Align project branding and repository URLs.

## 0.1.0 (unreleased)

- Per-profile YAML loading (`config_{profile}.yml`) with configurable env var, default profile and filename template.
- `.env` support without mutating `os.environ` (opt in with `export_env=True`).
- `${VAR}` / `${VAR:default}` interpolation, empty defaults, embedded placeholders, `$${` escape and legacy `!ENV` tag.
- Strict mode: unset variables without a default raise `MissingVariableError`.
- `Config` with dotted lookup (including list indexes), `require`, typed getters, `bind()` and `from_dict()`.
- Optional process-wide holder: `configure()`, `current()`, `reset()`.
