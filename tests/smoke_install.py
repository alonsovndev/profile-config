"""Run in a clean virtual environment after installing a built distribution."""

from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

import profileconf
from profileconf import LoadOptions, __version__, load


def main() -> None:
    assert __version__ == version("profileconf")
    assert find_spec("pydantic") is None
    assert (Path(profileconf.__file__).parent / "py.typed").is_file()
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "config.yml").write_text("service: {port: 5432, credential: '${PC_SMOKE_SECRET}'}\n", encoding="utf-8")
        (root / "config_prod.yml").write_text("service: {port: 5433}\n", encoding="utf-8")
        secrets = root / "secrets"
        secrets.mkdir()
        (secrets / "PC_SMOKE_SECRET").write_text("dummy-example-only", encoding="utf-8")
        config = load(
            LoadOptions(
                config_dir=root,
                profile="prod",
                load_dotenv=False,
                secrets_dir=secrets,
                required_keys=("service.credential",),
            )
        )
        assert config.get_int("service.port") == 5433
        assert config.require("service.credential") == "dummy-example-only"
        assert "dummy-example-only" not in repr(config)


if __name__ == "__main__":
    main()
