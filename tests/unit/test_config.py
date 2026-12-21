from pathlib import Path

from app.config import Settings

ENV_EXAMPLE = Path(__file__).parents[2] / ".env.example"


def test_every_setting_is_listed_in_env_example() -> None:
    listed = {line.split("=")[0] for line in ENV_EXAMPLE.read_text().splitlines() if "=" in line}
    for name, field in Settings.model_fields.items():
        assert (field.validation_alias or name.upper()) in listed, name
