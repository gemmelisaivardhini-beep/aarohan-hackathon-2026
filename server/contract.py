"""Generate both the API document and a private register validator schema."""

import json
from pathlib import Path

from pydantic import TypeAdapter

from .main import Record, app

if __name__ == "__main__":
    Path("tmp").mkdir(exist_ok=True)
    Path("tmp/openapi.json").write_text(json.dumps(app.openapi()), encoding="utf8")
    Path("docs/record.schema.json").write_text(
        json.dumps(TypeAdapter(Record).json_schema(), indent=2) + "\n", encoding="utf8"
    )
