# Release and adoption guide

The repository is `profile-config`; the Python distribution and import are
`profileconf`. The first planned public release is 0.4.0. Confirm the
distribution name is available in PyPI before creating the release tag.

## One-time setup

1. In GitHub repository Settings → Environments, create an environment named
   `pypi`. Limit deployments to version tags (pattern `v*`), disallow branches,
   and configure a required reviewer if available. Protect creation and
   modification of release tags with a repository ruleset.
2. Sign in to PyPI with two-factor authentication. For the first release use
   [pending Trusted Publishers](https://pypi.org/manage/account/publishing/).
   Configure the fields:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `profileconf` |
   | Owner | `alonsovndev` |
   | Repository | `profile-config` |
   | Workflow filename | `publish.yml` |
   | Environment | `pypi` |

   If the name already belongs to another owner, stop and choose a new
   distribution name. If you own an existing project, add the publisher on that
   project's publishing settings instead. Do not configure a long-lived API token.

## Release

1. Merge the release preparation PR and confirm that main CI is green.
2. Confirm `pyproject.toml` and changelog describe the intended version.
   Change the changelog's unreleased heading to the actual release date.
3. From a clean, current main checkout, explicitly create and push the tag:

   ```bash
   git switch main
   git pull --ff-only
   git tag -a v0.4.0 -m "ProfileConf 0.4.0"
   git push origin v0.4.0
   ```

4. The Publish workflow checks the tag/version match and main ancestry,
   runs the full reusable CI, then uploads the same wheel and sdist that
   passed package smoke tests. Only the publishing job has OIDC permissions.
   Approve the `pypi` deployment if required.
5. After successful publication, verify the project and install from PyPI in a
   clean virtual environment:

   ```bash
   python -m venv .venv-release
   # Activate the environment for your shell first.
   python -m pip install "profileconf==0.4.0"
   python -c "from profileconf import __version__; assert __version__ == '0.4.0'"
   ```

   Create a GitHub release with the version's changelog. Update the README
   installation guidance to prefer PyPI. PyPI distribution filenames cannot
   be reused; for a broken published release, use a new version and consider
   yanking the broken one. Never move a published tag.

## First downstream adoption: template-api-python

After PyPI publication is verified, migrate the template in a separate PR.
Pin to the tested minor release (e.g. `profileconf>=0.4,<0.5`) and preserve
its existing public settings API. Keep the application's profile allowlist,
production dotenv exclusion, AWS Secrets Manager calls and Pydantic models
in the application. Replace only shared YAML parsing and interpolation with
`load(LoadOptions(config_dir=..., profile=..., base_filename=None,
load_dotenv=False), environ=resolved_environment)`. The application-owned
mapping retains dotenv policy and credential precedence without process
environment mutation.

Run the existing configuration, settings validation, packaged YAML,
FastAPI startup, PostgreSQL, Alembic and Docker tests before merging. Check
error contract compatibility, particularly malformed placeholders and
invalid settings fields, and ensure credentials never appear in diagnostics.
Do not migrate production applications until template parity is demonstrated.
