# Release and adoption guide

The repository is `profile-config`; the Python distribution and import are
`profileconf`. Initial testing uses GitHub Releases, not PyPI. The first pre-release is `v0.4.0`; the next patch release is planned as `v0.4.1`.

## Release

1. Merge the release preparation PR and confirm that main CI is green.
   Do not push a release tag before the GitHub-only workflow is merged.
2. Confirm `pyproject.toml` and the changelog describe the intended version.
   Protect creation and modification of version tags (`v*`) with a repository
   ruleset; enable immutable releases if available. The workflow uses the built-in
   GitHub token, with contents write access limited to the release job. No PyPI
   account, OIDC configuration or personal access token is required.
3. From a clean, current main checkout, explicitly create and push the tag:

   ```bash
   git switch main
   git pull --ff-only
   git tag -a v0.4.1 -m "ProfileConf 0.4.1"
   git push origin v0.4.1
   ```

4. The GitHub Release workflow checks the tag/version match and main ancestry,
   runs the full reusable CI, then creates a GitHub pre-release with generated
   notes and the exact wheel and source archive that passed installation tests.
   It attaches a `SHA256SUMS` file and does not mark the release as latest.
5. Review the workflow result and verify the assets on the
   [releases page](https://github.com/alonsovndev/profile-config/releases).

   ```text
   profileconf-0.4.1-py3-none-any.whl
   profileconf-0.4.1.tar.gz
   SHA256SUMS
   ```

   Download all three assets into an empty directory and verify checksums
   (`sha256sum -c SHA256SUMS` on Linux or `shasum -a 256 -c SHA256SUMS`
   on macOS). The checksum detects mismatched or corrupted files; it is not
   an independent signature.

6. Install the verified local wheel in a clean virtual environment:

   ```bash
   python -m venv .venv-release
   # Activate the environment for your shell first.
   python -m pip install ./profileconf-0.4.1-py3-none-any.whl
   python -c "from profileconf import __version__; assert __version__ == '0.4.1'"
   ```

   Or install directly by the release asset URL:

   ```bash
   python -m pip install "https://github.com/alonsovndev/profile-config/releases/download/v0.4.1/profileconf-0.4.1-py3-none-any.whl"
   ```

If CI fails, fix the problem before distributing. A failed release upload may
leave a draft release: inspect it before retrying. The creation command never
overwrites an existing release. Do not move a distributed tag or replace
distributed assets; use a new version for fixes.

## First downstream adoption: template-api-python

After the v0.4.1 GitHub release assets and installation are verified, migrate the template
in a separate PR. Pin the release wheel in the application's dependencies:

```toml
dependencies = [
    "profileconf @ https://github.com/alonsovndev/profile-config/releases/download/v0.4.1/profileconf-0.4.1-py3-none-any.whl",
]
```

A Git-tag direct reference is an alternative, but a built wheel avoids requiring
Git and a local build. Lock the resolved dependencies and hashes where practical.
Direct URL dependencies are intended for applications/internal testing; before
publishing a downstream package to PyPI, replace them with appropriate
index-based dependencies.

Preserve the application's existing public settings API, profile allowlist,
production dotenv exclusion, AWS Secrets Manager calls and Pydantic models.
Replace only shared YAML parsing and interpolation with
`load(LoadOptions(config_dir=..., profile=..., base_filename=None,
load_dotenv=False, allow_empty_yaml=False), environ=resolved_environment)`. The application-owned
mapping retains dotenv policy and credential precedence without process
environment mutation.

Run the existing configuration, settings validation, packaged YAML,
FastAPI startup, PostgreSQL, Alembic and Docker tests before merging. Check
error contract compatibility, particularly malformed placeholders and
invalid settings fields, and ensure credentials never appear in diagnostics.
Do not migrate production applications until template parity is demonstrated.

## Future PyPI publication (deferred)

Compare real-world usability and maintenance cost against existing libraries
before deciding whether public index distribution adds value. When justified,
verify the name is available, configure PyPI Trusted Publishing, and add an
explicitly authorized, CI-gated PyPI workflow. No workflow currently uploads
to PyPI; GitHub pre-releases do not reserve the distribution name on PyPI.
