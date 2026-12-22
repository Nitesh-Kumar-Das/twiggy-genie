import re
from pathlib import Path

from app.config import Settings

README = Path(__file__).resolve().parents[2] / "README.md"


def test_readme_lists_every_setting() -> None:
    table = README.read_text(encoding="utf-8").split("## Environment variables", 1)[1]
    listed = re.findall(r"^\| `([A-Z_]+)` \|", table.split("\n## ", 1)[0], re.MULTILINE)
    settings = {
        str(field.validation_alias or name.upper()) for name, field in Settings.model_fields.items()
    }
    assert set(listed) == settings and len(listed) == len(settings)
